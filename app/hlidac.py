#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – hlídač ransomwaru (služba archa-nas-hlidac, root).

Sleduje změny ve sdílených složkách přes síť (Samba full_audit → deník archa-audit) a pozná ransomware podle
  1. návnad – skryté soubory _holbox_hlidac.* v kořeni každé sdílené složky; člověk se jich nedotkne, ransomware ano,
  2. vzkazů s výkupným – soubory jako HOW_TO_DECRYPT.txt ve víc složkách,
  3. typických koncovek – přejmenování na .locked, .encrypted …,
  4. laviny změn – stovky přepsaných / přejmenovaných (se změnou koncovky) / smazaných souborů od jednoho uživatele
     za pár minut. Nahrávání nových souborů a přesuny beze změny koncovky se nepočítají (běžné kopírování).
Při poplachu: okamžitý snapshot všech sdílených složek, zablokování uživatele i počítače (IP) na sdílení, podržení
posledního snapshotu před útokem (automatické mazání ho nesmaže) a upozornění (zvoneček, Telegram, e-mail).
Obnova: zasažené soubory se vrátí ze snapshotu před útokem; jejich zašifrovaná podoba zůstane ve snapshotu poplachu.

Navíc složky, které synchronizuje Syncthing (aplikace v prostředí s Dockerem): ten zapisuje mimo Sambu (virtiofs),
proto je hlídač sleduje přímo v souborovém systému (inotify) stejnými pravidly. Poplach u Syncthingu = Syncthing se
hned zastaví (dál nic nepřenese), snapshot, podržení stavu před útokem, upozornění; obnova jako u Samby.

Použití: hlidac.py            – služba
         hlidac.py restore    – obnova po poplachu (spouští pomocník přes systemd-run, průběh ve stavu)
"""
import collections
import ctypes
import json
import re
import select
import struct
import threading
import os
import secrets
import shutil
import subprocess
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import helper as H  # noqa: E402

CONF = H.CONF_DIR + "/hlidac.json"                 # zapisuje web: {"enabled", "sens", "exclude": [sdílení]}
STATE = H.ROOT_STATE + "/hlidac.json"              # zapisuje root: poplach, blokace, historie
CANARY = "_holbox_hlidac"
CANARY_FILES = (CANARY + ".docx", CANARY + ".xlsx", CANARY + ".pdf")
HOLD = "holbox-hlidac"
WINDOW = 300                                       # s – posuvné okno pro lavinu změn
THRESH = {"low": 600, "normal": 250, "high": 120}  # body za 5 minut (přepis starého souboru / přejmenování s jinou koncovkou = 1,
                                                   # smazání = 0,2; nahrání nového souboru = 0)
BAD_EXT = {"locked", "encrypted", "encrypt", "crypt", "crypted", "cry", "crypz", "cryp1", "enc1", "lockbit", "lockbit3",
           "ryk", "conti", "akira", "djvu", "wncry", "wcry", "wnry", "locky", "zepto", "odin", "cerber", "cerber3",
           "crysis", "dharma", "phobos", "basta", "blackcat", "hive", "royal", "play", "rhysida", "medusa",
           "babuk", "makop", "mallox", "deadbolt", "qlocker", "ech0raix", "eking", "eight", "devos", "kraken",
           "pay2key", "ransom", "rnsmwr", "lockfile", "readme_locked", "fucked", "r5a", "r4a", "rdm", "rrk", "encr"}
# Obecné koncovky starých/zaniklých ransomwarů (TeslaCrypt .xxx/.aaa/.abc/.ccc/.micro…, .stop, .pay, .good, .lol…) tu
# záměrně nejsou – mají je i běžné staré soubory (např. ANO.XXX z DOSu) a dělaly plané poplachy při kopírování.
TEMP_SUFFIX = (".part", ".crdownload", ".partial", ".download", ".tmp", "~")   # dočasné jméno během kopírování
NOTE_EXT = {"txt", "html", "htm", "hta", "url", "rtf", "png", "bmp"}
NOTE_WORDS = ("decrypt", "recover", "restore", "unlock", "ransom", "encrypt", "locked", "your_files", "yourfiles",
              "how_to", "howto", "readme", "read_me", "instruction", "!!!", "files_back", "back_files", "help_")
NOTE_EXACT = {"_readme.txt", "restore-my-files.txt", "readme_for_decrypt.txt", "!readme!.txt", "!!!readme!!!.txt",
              "how_to_back_files.html", "decrypt-files.html", "#decrypt_my_files#.txt", "restore_files.txt"}


def now():
    return int(time.time())


_CONF = [0, None]


def conf():
    if _CONF[1] is not None and time.time() - _CONF[0] < 5:    # čte se u každé události – stačí jednou za pár vteřin
        return _CONF[1]
    c = H.load_json(CONF, {})
    c = c if isinstance(c, dict) else {}
    _CONF[1] = {"enabled": c.get("enabled", True) is not False, "sens": c.get("sens") if c.get("sens") in THRESH else "normal",
                "exclude": [x for x in c.get("exclude") or [] if isinstance(x, str)]}
    _CONF[0] = time.time()
    return _CONF[1]


def state():
    s = H.load_json(STATE, {})
    return s if isinstance(s, dict) else {}


def _state_lock():
    import fcntl
    fh = open(STATE + ".lock", "a")
    fcntl.flock(fh, fcntl.LOCK_EX)
    return fh


def _write_state(s):
    # vlastní dočasný soubor pro každý proces / vlákno – služba, vlákno Syncthingu a obnova zapisují souběžně
    tmp = f"{STATE}.{os.getpid()}-{threading.get_ident()}.tmp"
    with open(tmp, "w", errors="backslashreplace") as f:
        json.dump(s, f, ensure_ascii=False)
    os.chmod(tmp, 0o644)
    os.replace(tmp, STATE)


def save_state(s):
    with _state_lock():
        _write_state(s)


def update_state(fn):
    """Načíst – upravit – zapsat pod zámkem (souběžný zápis jiného procesu se neztratí)."""
    with _state_lock():
        s = state()
        fn(s)
        _write_state(s)
        return s


def event(level, title, text):
    with open(H.EVENTS_IN, "a", errors="backslashreplace") as f:
        f.write(re.sub("[\udc80-\udcff]", lambda m: bytes([ord(m[0]) - 0xdc00]).decode("cp1250", "replace"), json.dumps({"src": "hlidac", "level": level, "title": title, "text": text, "t": now(), "force": True},
                           ensure_ascii=False)) + "\n")


def watched_shares():
    """{sdílení: (dataset, kořen)} – sdílené přes SMB, ne Time Machine, ne vyjmuté, připojené."""
    c = conf()
    ds = H.datasets()
    out = {}
    for s in H.load_json(H.SHARES, []) or []:
        if not isinstance(s, dict) or not s.get("smb") or s.get("timemachine") or s.get("name") in c["exclude"]:
            continue
        d = s.get("dataset")
        if d in ds and ds[d].startswith("/") and H.mounted_dir(ds[d]):
            out[s["name"]] = (d, ds[d])
    return out


# ---------------------------------------------------------------- návnady

def canary_bytes(name):
    head = {"docx": b"PK\x03\x04", "xlsx": b"PK\x03\x04", "pdf": b"%PDF-1.7\n"}[name.rsplit(".", 1)[1]]
    return head + ("Holbox NAS – hlídač ransomwaru. Tento soubor nech být: když ho cokoli změní, NAS spustí poplach.\n"
                   * 40).encode() + secrets.token_bytes(2048)


OWN_CANARY = {"t": 0}                             # kdy hlídač sám zakládal / mazal návnady (vlákno Syncthingu to nesmí brát jako útok)
OWN_CANARY_FILE = H.ROOT_STATE + "/hlidac-navnady.t"   # totéž mezi procesy (pomocník při ukončení poplachu návnady obnovuje)


def own_canary_mark():
    OWN_CANARY["t"] = time.time()
    try:
        with open(OWN_CANARY_FILE, "w") as f:
            f.write(str(int(time.time())))
    except OSError:
        pass


def own_canary_recent(sec=20):
    try:
        t = max(OWN_CANARY["t"], os.path.getmtime(OWN_CANARY_FILE))
    except OSError:
        t = OWN_CANARY["t"]
    return time.time() - t < sec


def place_canaries():
    """Návnady do kořene každé hlídané složky (chybějící doplní). Zakládá root lokálně – do protokolu Samby nejdou."""
    own_canary_mark()
    try:
        u, g = H.pwd.getpwnam(H.SMB_USER).pw_uid, H.grp.getgrnam(H.SMB_GROUP).gr_gid
    except KeyError:
        return
    targets = watched_shares()
    targets.update({n: v for n, v in app_folders().items() if n not in targets and v[0] not in {x[0] for x in targets.values()}})
    for name, (d, root) in targets.items():
        for fn in CANARY_FILES:
            p = os.path.join(root, fn)
            if os.path.lexists(p):
                continue
            try:
                fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o664)
                with os.fdopen(fd, "wb") as f:
                    f.write(canary_bytes(fn))
                    f.flush()
                    # práva a čas přes otevřený soubor, ne podle cesty – cestu mezitím může někdo přes síť nahradit odkazem
                    os.fchown(f.fileno(), u, g)
                    os.fchmod(f.fileno(), 0o664)
                    t = time.time() - 86400 * 400      # vypadá jako starý soubor
                    os.utime(f.fileno(), (t, t))
            except OSError:
                pass


def remove_canaries(keep=None):
    """Smazat návnady ze sdílených složek – všech, nebo kromě `keep` (hlídané). Jen naše soubory v kořeni."""
    own_canary_mark()
    ds = H.datasets()
    roots = {}
    for s in H.load_json(H.SHARES, []) or []:
        if isinstance(s, dict) and s.get("dataset") in ds and ds[s["dataset"]].startswith("/") and H.mounted_dir(ds[s["dataset"]]):
            roots[s.get("name")] = (s["dataset"], ds[s["dataset"]])
    for name, (d, root) in roots.items():
        if keep and name in keep:
            continue
        for fn in CANARY_FILES:
            p = os.path.join(root, fn)
            if os.path.isfile(p) and not os.path.islink(p):
                try:
                    os.remove(p)
                except OSError:
                    pass


# ---------------------------------------------------------------- vyhodnocení

def ext_of(p):
    b = os.path.basename(p)
    return b.rsplit(".", 1)[1].lower() if "." in b.strip(".") else ""


def is_note(p):
    b = os.path.basename(p).lower()
    if b in NOTE_EXACT:
        return True
    if ext_of(b) not in NOTE_EXT:
        return False
    return sum(w in b for w in NOTE_WORDS) >= 2


def is_finish(path, to):
    """Program dokončuje kopírování: dočasný soubor ve stejné složce dostane konečné jméno, které je částí toho dočasného
    (Dolphin/KDE „foto.jpg.part“, Firefox/Chrome „.part“/„.crdownload“, rsync „.foto.jpg.Ab12Cd“, LibreOffice „~“)."""
    if not to or os.path.dirname(path) != os.path.dirname(to):
        return False
    a, b = os.path.basename(path), os.path.basename(to)
    if b and any(a == b + x for x in TEMP_SUFFIX):     # i krátká jména bez koncovky („$H.part“ → „$H“)
        return True
    return len(a) > len(b) and len(b) >= 3 and (a.startswith(b) or a.startswith("." + b))


def is_canary(p):
    return os.path.basename(p or "").startswith(CANARY)


class Older:
    """Existoval soubor už v posledním snapshotu? Klient otevírá i nový soubor jako „přepsat, nebo vytvořit“ – podle
    snapshotu se pozná, že jde o starý soubor (ransomware), ne o právě nahraný (kopírování fotek)."""
    def __init__(self):
        self.t, self.snaps, self.mps = 0, {}, []

    def refresh(self):
        if time.time() - self.t < 60:
            return
        self.t = time.time()
        ds = H.datasets()
        self.mps = sorted(((mp, d) for d, mp in ds.items() if mp.startswith("/")), key=lambda x: -len(x[0]))
        snaps = {}
        for line in H.sh(["zfs", "list", "-Hp", "-t", "snapshot", "-o", "name,creation", "-s", "creation"], timeout=60)["out"].splitlines():
            name, _, cr = line.partition("\t")
            d, _, sn = name.partition("@")
            if sn and not sn.startswith("hlidac_") and cr.isdigit():
                snaps.setdefault(d, []).append((int(cr), sn))     # seřazené od nejstaršího
        self.snaps = snaps

    def __call__(self, root, rel, t=None):
        """t = čas změny: rozhoduje snapshot vzniklý PŘED ní. Změna se vyhodnocuje se zpožděním – snapshot pořízený
        mezitím (hodinový uprostřed velké synchronizace) už nový soubor obsahuje a nesmí z něj udělat „přepsaný starý“."""
        self.refresh()
        p = os.path.normpath(os.path.join(root, rel))
        for mp, d in self.mps:
            if p == mp or p.startswith(mp + "/"):
                lst = [sn for c, sn in self.snaps.get(d, []) if t is None or c < t]
                return None if not lst else os.path.lexists(os.path.join(mp, ".zfs", "snapshot", lst[-1], os.path.relpath(p, mp)))
        return None


OLDER = Older()


def classify(e, root="", t=None):
    """Záznam z protokolu → (body, druh) nebo None. Druhy: canary, note, badext, change. t = čas změny (pro snapshot před ní)."""
    act, path, to = e["act"], e["path"], e.get("to") or ""
    if "/.recycle/" in "/" + path + "/" or path.startswith(".recycle"):
        return None
    if is_canary(path) or (to and is_canary(to)):
        return (0, "canary")
    if act == "create" or act == "mkdir":
        return (0, "note") if is_note(path) else None
    if act == "rename":
        if is_note(to):
            return (0, "note")
        e1, e2 = ext_of(path), ext_of(to)
        if is_finish(path, to):                        # dokončení kopie (foto.jpg.part → foto.jpg) = nahrání souboru;
            old = OLDER(root, to, t) if root else None    # počítá se jen, když tím přepsal soubor, který už existoval
            if e2 in BAD_EXT:                          # nový soubor s podezřelou koncovkou = jen bod (lavina), přepis
                return (1, "change") if old is False else (1, "badext")   # starého / nejde poznat = jako dřív
            return (1, "change") if old else None
        if e2 in BAD_EXT and e1 != e2:
            return (1, "badext")
        return (1, "change") if e1 != e2 else None   # přesun / přejmenování se stejnou koncovkou = běžná práce
    if act in ("write", "overwrite"):
        if is_note(path):                              # vzkaz zapsaný do nového souboru (bez create_file v protokolu)
            return (0, "note")
        old = OLDER(root, path, t) if root else None
        return (1, "change") if old else None      # nový soubor, nebo složka bez snapshotu (nejde poznat) – nepočítá se
    if act == "delete":
        return (0.2, "change")
    return None


class Actor:
    def __init__(self):
        self.ev = collections.deque()               # (t, body, druh, share, path, to)
        self.first = None
        self.seen = {}                              # (druh, sdílení, cesta) → čas – každý soubor se v okně počítá jednou

    def add(self, t, pts, kind, e):
        k = (kind, e["share"], e["path"], e.get("to") or "")
        if t - self.seen.get(k, -1e9) < WINDOW and kind != "canary":
            return                                  # další zápis do téhož souboru (velký soubor = víc zápisů)
        self.seen[k] = t
        if len(self.seen) > 20000:
            self.seen = {a: b for a, b in self.seen.items() if t - b < WINDOW}
        if self.first is None or not self.ev or t - self.ev[-1][0] > WINDOW:   # nová série až po pauze delší než okno
            self.first = t
        self.ev.append((t, pts, kind, e["share"], e["path"], e.get("to") or ""))
        while self.ev and self.ev[0][0] < t - WINDOW:
            self.ev.popleft()

    def verdict(self, sens):
        notes = {(x[3], os.path.dirname(x[4])) for x in self.ev if x[2] == "note"}
        score = sum(x[1] for x in self.ev)
        bad = sum(1 for x in self.ev if x[2] == "badext")
        if any(x[2] == "canary" for x in self.ev):
            return "canary"
        if len(notes) >= 2 or (notes and score >= 20):
            return "note"
        if bad >= 5:
            return "badext"
        if score >= THRESH[sens]:
            return "mass"
        return None


REASON = {"canary": "někdo změnil návnadu – soubor, na který člověk nesahá",
          "note": "do složek se nahrávají vzkazy s výkupným",
          "badext": "soubory se přejmenovávají na koncovky typické pro ransomware",
          "mass": "nezvykle mnoho přepsaných nebo přejmenovaných souborů za pár minut",
          "test": "zkušební poplach (nic se neblokuje)"}


def snap_all(shares, tag):
    """Okamžitý snapshot hlídaných složek (i podsložek-datasetů) – stav v okamžiku poplachu."""
    made = []
    for name, (d, root) in shares.items():
        r = H.sh(["zfs", "snapshot", "-r", f"{d}@{tag}"], timeout=60)
        if not r["rc"]:
            made.append(f"{d}@{tag}")
    return made


def pre_attack(shares, since, first=None):
    """Pro každou hlídanou složku (a podsložky-datasety) poslední snapshot před začátkem útoku → podržet.
    since = minutu před první podezřelou změnou (rezerva); složka, která tak starý snapshot nemá (založená před chvílí),
    dostane aspoň poslední snapshot před první podezřelou změnou (first)."""
    out, near = {}, {}
    for name, (d, root) in shares.items():
        r = H.sh(["zfs", "list", "-Hp", "-r", "-t", "snapshot", "-o", "name,creation", "-s", "creation", d], timeout=60)
        for line in r["out"].splitlines():
            n, _, c = line.partition("\t")
            ds, snap = n.split("@", 1)
            if not c.isdigit() or snap.startswith("hlidac_"):
                continue
            if int(c) < since:
                out[ds] = n                         # seřazené podle vzniku → zůstane poslední před útokem
            elif first and int(c) < first:
                near[ds] = n
    for ds, n in near.items():
        out.setdefault(ds, n)
    for n in out.values():
        H.sh(["zfs", "hold", HOLD, n], timeout=30)
    return out


def block(user, ip):
    if user and "\\" in user:                      # doménový účet: zakáže ho invalid users (op_apply_shares), tady odpojit
        kick_user(user)
    elif user:
        H.sh(["smbpasswd", "-d", user], timeout=30)
    if ip:
        H.sh(["smbcontrol", "smbd", "kill-client-ip", ip], timeout=30)


def kick_user(user):
    """Doménový uživatel: odpojit všechna jeho spojení (z jakéhokoli počítače)."""
    try:
        st = json.loads(H.sh(["smbstatus", "-j", "-b"], timeout=30)["out"] or "{}")
    except ValueError:
        return
    ips = {(x.get("remote_machine") or "").strip() for x in (st.get("sessions") or {}).values()
           if str(x.get("username", "")).lower() == user.lower()}
    for ip in ips:
        if re.match(r"^[0-9a-fA-F.:]{3,45}\Z", ip):
            H.sh(["smbcontrol", "smbd", "kill-client-ip", ip], timeout=30)


def unblock(al):
    if al.get("blocked_user") and "\\" in al["blocked_user"]:
        pass                                        # doménový účet: invalid users zruší op_hlidac + op_apply_shares
    elif al.get("blocked_user"):
        H.sh(["smbpasswd", "-e", al["blocked_user"]], timeout=30)
    if al.get("blocked_app"):                       # Syncthing zastavený při poplachu → znovu spustit
        H.sh(["/usr/bin/python3", APLIKACE, "start", al["blocked_app"]], timeout=330)
    for n in al.get("pre", {}).values():
        H.sh(["zfs", "release", HOLD, n], timeout=30)


ALARM_LOCK = threading.Lock()                     # poplach vyhlašuje vlákno Samby i vlákno Syncthingu – jen jeden naráz


def alarm(actor_key, a, why, test=False):
    with ALARM_LOCK:
        return _alarm(actor_key, a, why, test)


def _alarm(actor_key, a, why, test=False):
    user, ip, machine = actor_key
    shares = watched_shares()
    app = user[4:] if user.startswith("app:") else ""
    if app:
        shares.update({n: v for n, v in app_folders().items() if n not in shares})
    tag = "hlidac_" + datetime.now().strftime(H.SNAP_FMT)
    s = state()
    cur = s.get("alarm")
    if cur and (test or not cur.get("test")):        # skutečný poplach přebije zkušební, jinak jen jeden naráz
        return
    files = list(a.ev)[-40:]
    al = {"t": now(), "since": int(a.first or now()), "why": why, "user": user, "ip": ip, "machine": machine,
          "count": len(a.ev), "shares": sorted({x[3] for x in a.ev}), "test": test,
          "files": [{"share": x[3], "path": x[4], "to": x[5]} for x in files],
          "snaps": [], "pre": {}, "blocked_user": "", "blocked_ip": "", "blocked_app": "",
          **({"app": app, "app_events": [{"share": x[3], "path": x[4], "to": x[5], "t": x[0], "act": x[6] if len(x) > 6 else ""} for x in list(a.ev)[-5000:]]} if app else {})}

    def step(what, fn):
        try:
            return fn()
        except Exception as e:  # noqa – jeden krok nesmí zastavit ostatní (blokace, upozornění)
            print("hlídač:", what, e, flush=True)
    if not test:
        # 1) nejdřív zastavit škodu: zakázat účet a odpojit počítač (každá vteřina = další zašifrované soubory)
        bu = user if user not in ("", "nobody", "guest", "anonymous", H.SMB_USER) and not app else ""
        if bu and "\\" not in bu and "D" in H.sh(["pdbedit", "-L", "-v", bu], timeout=30)["out"].split("Account Flags:")[-1].split("]")[0]:
            bu = ""                                 # už zakázaný správcem – odblokování ho nesmí povolit
        if bu and "\\" in bu:                      # doménový účet (FIRMA\\jnovak): Holbox ho nepustí na sdílení
            s.setdefault("blocked_ad_users", [])
            if bu not in s["blocked_ad_users"]:
                s["blocked_ad_users"].append(bu)
        al["blocked_user"], al["blocked_ip"] = bu, ip
        if app:                                     # Syncthing: hned zastavit – zašifrované soubory se dál nešíří
            al["blocked_app"] = app
            step("zastavení aplikace", lambda: H.sh(["/usr/bin/python3", APLIKACE, "stop", app], timeout=330))
        step("blokace", lambda: block(bu, ip))
        s.setdefault("blocked_ips", [])
        if ip and ip not in s["blocked_ips"]:
            s["blocked_ips"].append(ip)
        s["alarm"] = al
        save_state(s)
        step("hosts deny", lambda: H.op_apply_shares({}))   # počítač se nepřipojí znovu
        step("blokace 2", lambda: block("", ip))    # spojení navázaná mezitím
        # 2) stav dat: snapshot teď + podržet poslední před útokem
        al["snaps"] = step("snapshot", lambda: snap_all(shares, tag)) or []
        al["pre"] = step("snapshot před útokem", lambda: pre_attack(shares, al["since"] - 60, al["since"])) or {}
    s["alarm"] = al
    save_state(s)
    who = f"{user or 'neznámý uživatel'} ({machine or ip})" if not app else f"{machine} (synchronizace)"
    if test:
        step("upozornění", lambda: event("warn", "Hlídač ransomwaru: zkušební poplach", "Takhle by vypadal skutečný poplach. Nic se neblokovalo."))
    else:
        step("upozornění", lambda: event("bad", f"Hlídač ransomwaru: poplach – {who}",
              f"{REASON[why].capitalize()}. " + (f"{machine} je zastavený (nic dalšího nepřenese) a všechny složky mají snapshot. "
              f"Zkontroluj počítače, které se synchronizují s NASem. Otevři Holbox → Hlídač ransomwaru: tam soubory obnovíš a {machine} zase spustíš."
              if app else "Uživatel i počítač jsou na sdílených složkách i FTP zablokované a všechny složky mají "
              "snapshot. Otevři Holbox → Hlídač ransomwaru: tam soubory obnovíš, a až bude počítač vyčištěný, odblokuješ ho.")))


# ---------------------------------------------------------------- služba

def follow():
    """Nekonečné čtení nových záznamů Samba full_audit (journalctl -f) → vyhodnocení."""
    p = subprocess.Popen(["journalctl", "--namespace=archa-audit", "-t", "smbd_audit", "-f", "-n", "0", "-o", "json",
                          "--output-fields", "MESSAGE"], stdout=subprocess.PIPE, text=True, bufsize=1)
    actors = {}
    roots, roots_t, canary_t = {}, 0, 0
    st, st_t = {}, 0
    try:
        return _follow(p, actors, roots, roots_t, canary_t, st, st_t)
    finally:
        p.kill()
        p.wait()


MISS = {}                                         # sdílení mimo seznam hlídaných → kdy naposledy hledáno


def _follow(p, actors, roots, roots_t, canary_t, st, st_t):
    for line in p.stdout:
        t = now()
        if t - st_t >= 2:
            st, st_t = state(), t
        al_ = st.get("alarm")
        busy = bool(al_) and not al_.get("test")     # zkušební poplach hlídání nevypíná
        if t - roots_t > 60:
            roots = {n: r for n, (d, r) in watched_shares().items()}
            roots_t = t
        if t - canary_t > 600 and not busy:
            place_canaries()
            canary_t = t
        try:
            j = json.loads(line)
        except ValueError:
            continue
        m = j.get("MESSAGE")
        et = int(j.get("__REALTIME_TIMESTAMP", "0") or 0) / 1e6
        # během poplachu nic nesčítat; po jeho ukončení zahodit záznamy z doby před ním (dobíhající zbytek útoku)
        if busy or et < (st.get("resumed") or 0):
            actors.clear()
            continue
        if isinstance(m, list):
            m = bytes(x & 0xFF for x in m if isinstance(x, int)).decode("utf-8", "replace")
        e = H.audit_entry(str(m or ""), roots)
        if e and e["share"] not in roots and t - MISS.get(e["share"], 0) > 60:
            # neznámé sdílení (právě založené) → seznam načíst hned, ne až za minutu (nová složka by byla bez ochrany);
            # vyjmuté sdílení / Time Machine nejvýš jednou za minutu
            MISS[e["share"]] = t
            roots = {n: r for n, (d, r) in watched_shares().items()}
            roots_t = t
            e = H.audit_entry(str(m or ""), roots)
        if not e or e["share"] not in roots:
            continue
        c = classify(e, roots.get(e["share"], ""), et or None)
        if not c:
            continue
        key = (e["user"], e["ip"], e["machine"])
        a = actors.setdefault(key, Actor())
        a.add(t, c[0], c[1], e)
        why = a.verdict(conf()["sens"])
        cur = state().get("alarm")
        if why and (not cur or cur.get("test")):
            alarm(key, a, why)
            st, st_t = state(), now()
            actors.clear()                          # po poplachu začít znovu (jinak by ho stará změna spustila hned po odblokování)
        if len(actors) > 500:
            actors = {k: v for k, v in actors.items() if v.ev and v.ev[-1][0] > t - WINDOW}
    return p.wait()


# ---------------------------------------------------------------- FTP a SFTP (ProFTPD, zápisy mimo Sambu)
# ftp.py: ExtendedLog → deník (identifikátor proftpd), řádek „HOLBOX-FTP|uživatel|IP|příkaz|protokol|kód|%w|%f“;
# %w = původní cesta u přejmenování, %f = cesta (virtuální /Složka/… nebo uvnitř kořene FTP).
FTP_TAG = "HOLBOX-FTP|"
FTP_ROOT = "/var/lib/archa-nas/ftp-root"
FTP_ACTS = {"STOR": "write", "APPE": "write", "STOU": "write", "DELE": "delete", "RNTO": "rename", "MKD": "mkdir", "XMKD": "mkdir"}
FTP_MACHINES = ("FTP", "FTPS", "SFTP")
FTP_RECENT = {}                                     # skutečná cesta → kdy ji změnilo FTP (změny Syncthingu se od nich odliší)
FTP_GRACE = 6                                       # s – změnu ve složce Syncthingu vyhodnotit až po téhle době (záznam FTP přijde po dokončení)


def share_roots():
    """{název sdílení: kořen} – všechny připojené sdílené složky (i vyjmuté z hlídání; FTP promítá stejné názvy)."""
    ds = H.datasets()
    return {s["name"]: ds[s["dataset"]] for s in H.load_json(H.SHARES, []) or []
            if isinstance(s, dict) and isinstance(s.get("name"), str) and s.get("dataset") in ds
            and ds[s["dataset"]].startswith("/") and H.mounted_dir(ds[s["dataset"]])}


def _ftp_split(p):
    """Cesta z deníku ProFTPD → (sdílení, relativní cesta) nebo (None, None)."""
    while p.startswith(FTP_ROOT + "/"):
        p = p[len(FTP_ROOT):]
    parts = os.path.normpath(p).lstrip("/").split("/", 1)
    if len(parts) < 2 or not parts[0] or not parts[1] or parts[1].startswith(".."):
        return None, None
    return parts[0], parts[1]


def ftp_entries(msg):
    """Řádek deníku ProFTPD → seznam záznamů ve tvaru jako z protokolu Samby (jen úspěšné změny)."""
    if not msg.startswith(FTP_TAG):
        return []
    f = msg.split("|", 6)
    if len(f) < 7:
        return []
    _, user, ip, cmd, proto, code, rest = f
    act = FTP_ACTS.get(cmd.upper())
    if not act or not (code.startswith("2") or code == "-"):
        return []
    if act == "rename":                                 # „%w|%f“ – obě cesty začínají /, jméno souboru / neobsahuje
        i = rest.find("|/", 1)
        if i < 0:
            return []
        src, dst = rest[:i], rest[i + 1:]
    else:
        if not rest.startswith("-|"):
            return []
        src, dst = rest[2:], ""
    base = {"user": user, "ip": ip, "machine": proto.upper() if proto.upper() in FTP_MACHINES else "FTP"}
    sh1, r1 = _ftp_split(src)
    if not sh1:
        return []
    if act != "rename":
        return [dict(base, act=act, share=sh1, path=r1, to="")]
    sh2, r2 = _ftp_split(dst)
    if not sh2:
        return []
    if sh1 == sh2:
        return [dict(base, act="rename", share=sh1, path=r1, to=r2)]
    return [dict(base, act="delete", share=sh1, path=r1, to=""), dict(base, act="create", share=sh2, path=r2, to="")]


def ftp_touched(full, t_ev):
    """Změnilo tuto cestu FTP (kolem času události)? Pak to nebyl Syncthing."""
    t = FTP_RECENT.get(full)
    return t is not None and t_ev - 120 <= t <= time.time() + 1


def ftp_follow():
    """Vlákno: záznamy FTP/SFTP z deníku → stejná pravidla jako Samba (uživatel + počítač) a seznam změn pro Syncthing."""
    while True:
        p = None
        try:
            p = subprocess.Popen(["journalctl", "-t", "proftpd", "-f", "-n", "0", "-o", "json", "--output-fields", "MESSAGE"],
                                 stdout=subprocess.PIPE, text=True, bufsize=1)
            _ftp_follow(p)
        except Exception as e:  # noqa – hlídač nesmí skončit
            print("hlídač (FTP):", e, flush=True)
        finally:
            if p:
                p.kill()
                p.wait()
        time.sleep(10)


def _ftp_follow(p):
    actors, roots, all_roots, roots_t, st, st_t = {}, {}, {}, 0, {}, 0
    for line in p.stdout:
        t = now()
        try:
            j = json.loads(line)
        except ValueError:
            continue
        m = j.get("MESSAGE")
        if isinstance(m, list):
            m = bytes(x & 0xFF for x in m if isinstance(x, int)).decode("utf-8", "replace")
        if not isinstance(m, str) or FTP_TAG not in m:
            continue
        m = m[m.index(FTP_TAG):]
        if t - roots_t > 60:
            roots, all_roots, roots_t = {n: r for n, (d, r) in watched_shares().items()}, share_roots(), t
        evs = ftp_entries(m)
        for e in evs:                               # pro vlákno Syncthingu: tyhle změny udělalo FTP
            r = all_roots.get(e["share"])
            if r:
                for rel in (e["path"], e["to"]):
                    if rel:
                        FTP_RECENT[os.path.normpath(os.path.join(r, rel))] = time.time()
        if len(FTP_RECENT) > 50000:
            lim = time.time() - 600
            for k in [k for k, v in FTP_RECENT.items() if v < lim]:
                FTP_RECENT.pop(k, None)
        if not conf()["enabled"]:
            continue
        if t - st_t >= 2:
            st, st_t = state(), t
        al_ = st.get("alarm")
        et = int(j.get("__REALTIME_TIMESTAMP", "0") or 0) / 1e6
        if (bool(al_) and not al_.get("test")) or et < (st.get("resumed") or 0):
            actors.clear()
            continue
        for e in evs:
            if e["share"] not in roots:
                continue
            c = classify(e, roots[e["share"]], int(j.get("__REALTIME_TIMESTAMP", "0") or 0) / 1e6 or None)
            if not c:
                continue
            key = (e["user"], e["ip"], e["machine"])
            a = actors.setdefault(key, Actor())
            a.add(t, c[0], c[1], e)
            why = a.verdict(conf()["sens"])
            cur = state().get("alarm")
            if why and (not cur or cur.get("test")):
                alarm(key, a, why)
                st, st_t = state(), now()
                actors.clear()
                break
        if len(actors) > 500:
            actors = {k: v for k, v in actors.items() if v.ev and v.ev[-1][0] > t - WINDOW}
    return p.wait()


def ftp_attack_events(al, lo, hi, shares):
    """Změny FTP útočníka (uživatel + IP) z deníku ProFTPD v daném čase."""
    r = H.sh(["journalctl", "--no-pager", "-t", "proftpd", "-o", "json", "--output-fields", "MESSAGE",
              "--since", f"@{lo}", "--until", f"@{hi}"], timeout=300)
    out = []
    for line in r["out"].splitlines():
        try:
            m = json.loads(line).get("MESSAGE")
        except ValueError:
            continue
        if isinstance(m, list):
            m = bytes(x & 0xFF for x in m if isinstance(x, int)).decode("utf-8", "replace")
        if not isinstance(m, str) or FTP_TAG not in m:
            continue
        for e in ftp_entries(m[m.index(FTP_TAG):]):
            if e["share"] in shares and e["user"] == al["user"] and e["ip"] == al["ip"] and e["act"] != "mkdir":
                out.append(e)
    return out


def net_touched(lo):
    """{(sdílení, relativní cesta)} změněné od času lo přes síť – sdílení Windows (Samba) nebo FTP/SFTP – podle jejich protokolů.
    Hlídač Syncthingu se tím před poplachem ujistí, že změny nedělal uživatel přes síť (hlídání Samby může být pod zátěží
    pozadu a FTP zapisuje záznam až po přenosu) – jinak by zastavil Syncthing a útočníka nechal pracovat."""
    roots, out = share_roots(), set()
    for cmd, smb in ((["journalctl", "--no-pager", "--namespace=archa-audit", "-t", "smbd_audit"], True),
                     (["journalctl", "--no-pager", "-t", "proftpd"], False)):
        r = H.sh(cmd + ["-o", "json", "--output-fields", "MESSAGE", "--since", f"@{int(lo)}"], timeout=60)
        for line in (r.get("out") or "").splitlines():
            try:
                m = json.loads(line).get("MESSAGE")
            except ValueError:
                continue
            if isinstance(m, list):
                m = bytes(x & 0xFF for x in m if isinstance(x, int)).decode("utf-8", "replace")
            if not isinstance(m, str):
                continue
            ents = [H.audit_entry(m, roots)] if smb else (ftp_entries(m[m.index(FTP_TAG):]) if FTP_TAG in m else [])
            for e in ents:
                if e:
                    out.add((e["share"], e["path"]))
                    if e.get("to"):
                        out.add((e["share"], e["to"]))
    return out


# ---------------------------------------------------------------- složky Syncthingu (zápisy mimo Sambu) – inotify
APLIKACE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "aplikace.py")
APP_CONF = "/etc/archa-nas/vm/aplikace.json"
IN_CLOSE_WRITE, IN_MOVED_FROM, IN_MOVED_TO, IN_CREATE, IN_DELETE = 0x8, 0x40, 0x80, 0x100, 0x200
IN_Q_OVERFLOW, IN_IGNORED, IN_ISDIR = 0x4000, 0x8000, 0x40000000
IN_MASK = IN_CLOSE_WRITE | IN_MOVED_FROM | IN_MOVED_TO | IN_CREATE | IN_DELETE
ST_TMP = ".syncthing."                              # Syncthing zapisuje do .syncthing.<jméno>.tmp a pak přejmenuje


def app_folders():
    """{název: (dataset, kořen)} – složky, do kterých Syncthing zapisuje (role sync). Sdílené přes SMB mají název sdílení."""
    c = H.load_json(APP_CONF, {}) or {}
    ds = H.datasets()
    byds = {s.get("dataset"): s.get("name") for s in H.load_json(H.SHARES, []) or [] if isinstance(s, dict)}
    out = {}
    for f in ((c.get("apps") or {}).get("syncthing") or {}).get("folders") or []:
        d = f.get("dataset")
        if f.get("role") == "sync" and d in ds and ds[d].startswith("/") and H.mounted_dir(ds[d]):
            out[byds.get(d) or "Syncthing – " + d.split("/", 1)[-1]] = (d, ds[d])
    return out


class Inotify:
    def __init__(self):
        self.libc = ctypes.CDLL("libc.so.6", use_errno=True)
        self.fd = self.libc.inotify_init1(os.O_CLOEXEC)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), "inotify_init1")
        self.wd = {}                                    # wd → cesta adresáře

    def add_tree(self, top):
        for dp, dns, _ in os.walk(top):
            dns[:] = [x for x in dns if not x.startswith(".")]     # .zfs, .recycle, .stversions, .stfolder
            w = self.libc.inotify_add_watch(self.fd, os.fsencode(dp), IN_MASK)
            if w >= 0:
                self.wd[w] = dp
            if len(self.wd) > 400000:
                break

    def close(self):
        os.close(self.fd)

    def events(self, timeout):
        r, _, _ = select.select([self.fd], [], [], timeout)
        if not r:
            return []
        buf, out, i = os.read(self.fd, 1 << 16), [], 0
        while i + 16 <= len(buf):
            wd, mask, cookie, ln = struct.unpack_from("iIII", buf, i)
            name = buf[i + 16:i + 16 + ln].split(b"\0", 1)[0].decode("utf-8", "surrogateescape")
            i += 16 + ln
            out.append((wd, mask, cookie, name))
        return out


def canary_ok(p):
    """Návnada je naše a nezměněná (zakládá ji hlídač sám – vlastní zápis nesmí spustit poplach)."""
    try:
        with open(p, "rb") as f:
            return "hlídač ransomwaru".encode() in f.read(400)
    except OSError:
        return False


def app_watch():
    """Vlákno: složky Syncthingu → záznamy ve tvaru jako z protokolu Samby → classify / Actor / alarm."""
    key = ("app:syncthing", "", "Syncthing")
    while True:
        try:
            _app_watch(key)
        except Exception as e:  # noqa – hlídač nesmí skončit
            print("hlídač (Syncthing):", e, flush=True)
        time.sleep(30)


FILEOPS_DIR = "/run/archa-nas/fileops"
_FO = {"t": 0, "paths": []}


def fileops_paths():
    """Cesty, se kterými právě pracuje správce souborů v Prohlížeči souborů (kopie / přesun / mazání od správce NASu)
    – jeho změny nejsou útok. Platí jen pro přesně tyto položky a ještě 15 s po doběhnutí úlohy."""
    t = time.time()
    if t - _FO["t"] < 2:
        return _FO["paths"]
    out = []
    try:
        for f in os.listdir(FILEOPS_DIR):
            if f.endswith(".json") and not f.endswith(".spec.json"):
                s = H.load_json(os.path.join(FILEOPS_DIR, f), {})
                if s.get("state") in ("scanning", "running") or t - (s.get("ended") or 0) < 15:
                    out += [p for p in s.get("paths", []) if isinstance(p, str) and p.startswith("/")]
    except OSError:
        pass
    _FO.update(t=t, paths=out)
    return out


def own_fileop(full):
    if os.path.basename(full).startswith(".holbox-"):    # dočasný soubor správce souborů (přepis naráz)
        return any(os.path.dirname(full) == os.path.dirname(p) or os.path.dirname(full).startswith(p + "/") for p in fileops_paths())
    return any(full == p or full.startswith(p + "/") for p in fileops_paths())


def _app_watch(key):
    try:
        with open("/proc/sys/fs/inotify/max_user_watches") as f:
            if int(f.read()) < 524288:
                with open("/proc/sys/fs/inotify/max_user_watches", "w") as g:
                    g.write("524288")
    except (OSError, ValueError):
        pass
    folders, ino, t_conf = {}, None, 0
    actor, moved, pending = Actor(), {}, collections.deque()
    try:
        while True:
            t = now()
            if t - t_conf > 60:                         # složky se mění s instalací / odinstalací Syncthingu
                t_conf = t
                nf = app_folders() if conf()["enabled"] else {}
                if nf != folders:
                    if ino:
                        ino.close()
                    folders, ino = nf, None
                    if folders:
                        ino = Inotify()
                        for n, (d, root) in folders.items():
                            ino.add_tree(root)
            if not ino:
                time.sleep(10)
                continue
            st = state()
            al_ = st.get("alarm")
            busy = bool(al_) and not al_.get("test")
            for wd, mask, cookie, name in ino.events(5):
                if mask & IN_Q_OVERFLOW:
                    continue
                base = ino.wd.get(wd)
                if not base:
                    continue
                full = os.path.join(base, name)
                if mask & IN_ISDIR:
                    if mask & (IN_CREATE | IN_MOVED_TO) and not name.startswith("."):
                        ino.add_tree(full)
                    continue
                share, root = next(((n, r) for n, (d, r) in folders.items() if full == r or full.startswith(r + "/")), (None, None))
                if not share:
                    continue
                if own_fileop(full):
                    continue
                rel = os.path.relpath(full, root)
                if "/." in "/" + os.path.dirname(rel) + "/":
                    continue
                e = None
                if mask & IN_MOVED_FROM:
                    moved[cookie] = rel
                    if len(moved) > 5000:
                        moved.clear()
                    continue
                if mask & IN_MOVED_TO:
                    src = moved.pop(cookie, None)
                    if name.startswith(ST_TMP) or name.startswith("~syncthing~"):
                        continue
                    if src is not None and os.path.basename(src).startswith((ST_TMP, "~syncthing~")):
                        e = {"act": "overwrite", "path": rel, "to": ""}            # Syncthing dokončil soubor = zápis
                    elif src is not None:
                        e = {"act": "rename", "path": src, "to": rel}
                    else:
                        e = {"act": "create", "path": rel, "to": ""}
                elif mask & IN_DELETE:
                    if name.startswith((ST_TMP, "~syncthing~")):
                        continue
                    e = {"act": "delete", "path": rel, "to": ""}
                elif mask & IN_CREATE and not name.startswith((ST_TMP, "~syncthing~")):
                    e = {"act": "create", "path": rel, "to": ""}
                elif mask & IN_CLOSE_WRITE and not name.startswith((ST_TMP, "~syncthing~")):
                    e = {"act": "write", "path": rel, "to": ""}
                if not e:
                    continue
                pending.append((time.time(), e, full, share, root))
            # změnu vyhodnotit až za FTP_GRACE s: když ji mezitím ohlásí FTP (záznam přijde po dokončení přenosu),
            # nebyl to Syncthing – jinak by hromadné mazání přes FTP v synchronizované složce vypadalo jako útok Syncthingu
            while pending and (time.time() - pending[0][0] >= FTP_GRACE or len(pending) > 200000):
                t_ev, e, full, share, root = pending.popleft()
                if ftp_touched(full, t_ev) or (e.get("to") and ftp_touched(os.path.normpath(os.path.join(root, e["to"])), t_ev)):
                    continue
                t = now()
                if is_canary(e["path"]) or is_canary(e.get("to")):
                    if own_canary_recent() or e["act"] == "create":
                        continue                        # návnadu právě zakládá / maže hlídač sám (obsah se ověří po zápisu)
                    if e["act"] in ("write", "overwrite") and canary_ok(full):
                        continue
                if busy:                                # poplach: dobíhající změny (do 2 min) patří k útoku – obnova je vrátí
                    if al_.get("app") == "syncthing" and t - al_.get("t", 0) < 120:
                        ev_ = {"share": share, "path": e["path"], "to": e["to"], "t": t, "act": e["act"]}

                        def add(s2, ev_=ev_):
                            if s2.get("alarm") and s2["alarm"].get("t") == al_.get("t") and len(s2["alarm"].get("app_events") or []) < 20000:
                                s2["alarm"].setdefault("app_events", []).append(ev_)
                        update_state(add)
                    continue
                e.update(share=share, user=key[0], ip="", machine=key[2])
                c = classify(e, root, t_ev)
                if not c:
                    continue
                n0 = len(actor.ev)
                actor.add(t, c[0], c[1], e)
                if actor.ev and (len(actor.ev) != n0 or len(actor.ev[-1]) == 6) and len(actor.ev[-1]) == 6:
                    actor.ev[-1] = actor.ev[-1] + (e["act"],)
                why = actor.verdict(conf()["sens"])
                cur = state().get("alarm")
                if why and (not cur or cur.get("test")):
                    ev = list(actor.ev)
                    nt = net_touched(min(x[0] for x in ev) - 30)
                    if sum(1 for x in ev if (x[3], x[4]) in nt or (x[5] and (x[3], x[5]) in nt)) * 2 >= len(ev):
                        actor = Actor()                 # změny udělal uživatel přes síť – poplach vyhlásí hlídání Samby / FTP
                        continue
                    alarm(key, actor, why)
                    actor = Actor()
                    al_ = state().get("alarm")          # další změny ve frontě už patří k útoku (obnova je musí vrátit)
                    busy = bool(al_) and not al_.get("test")
    finally:
        if ino:
            ino.close()


def serve():
    threading.Thread(target=app_watch, daemon=True, name="hlidac-syncthing").start()
    threading.Thread(target=ftp_follow, daemon=True, name="hlidac-ftp").start()
    try:                                           # Samba: protokol změn na hlídaných složkách, skryté návnady, blokace
        H.op_apply_shares({})
    except Exception as e:  # noqa
        print("hlídač: nastavení Samby", e, flush=True)
    while True:
        c = conf()
        if not c["enabled"]:
            remove_canaries()
            time.sleep(30)
            continue
        remove_canaries(keep=set(watched_shares()))     # složky vyjmuté z hlídání: návnady uklidit
        place_canaries()
        try:
            follow()
        except Exception as e:  # noqa – hlídač nesmí skončit
            print("hlídač:", e, flush=True)
        time.sleep(5)


# ---------------------------------------------------------------- obnova po poplachu

def attack_events(al):
    """Změny útočníka od začátku útoku do poplachu (+2 min) z protokolu (u Syncthingu ze záznamů hlídače)."""
    shares = {n: r for n, (d, r) in watched_shares().items()}
    if al.get("app"):
        shares.update({n: r for n, (d, r) in app_folders().items() if n not in shares})
        return [{"share": x["share"], "path": x["path"], "to": x.get("to") or "", "act": x.get("act") or "write",
                 "user": al["user"], "ip": "", "machine": al.get("machine", "")}
                for x in al.get("app_events") or [] if x.get("share") in shares], shares
    lo = al["since"] - 120                          # rezerva před první podezřelou změnou, ale ne přes předchozí poplach
    for h in state().get("history") or []:
        if isinstance(h, dict) and isinstance(h.get("end"), (int, float)) and h["end"] < al["t"]:
            lo = max(lo, int(h["end"]))
    if al.get("machine") in FTP_MACHINES:          # útok přes FTP/SFTP – změny z deníku ProFTPD
        return ftp_attack_events(al, lo, al["t"] + 120, shares), shares
    r = H.sh(["journalctl", "--no-pager", "--namespace=archa-audit", "-t", "smbd_audit", "-o", "json", "--output-fields",
              "MESSAGE", "--since", f"@{lo}", "--until", f"@{al['t'] + 120}"], timeout=300)
    out = []
    for line in r["out"].splitlines():
        try:
            m = json.loads(line).get("MESSAGE")
        except ValueError:
            continue
        if isinstance(m, list):
            m = bytes(x & 0xFF for x in m if isinstance(x, int)).decode("utf-8", "replace")
        e = H.audit_entry(str(m or ""), shares)
        if e and e["share"] in shares and e["user"] == al["user"] and e["ip"] == al["ip"] and e["act"] != "mkdir":
            out.append(e)
    return out, shares


def restore():
    s = state()
    al = s.get("alarm")
    if not al or al.get("test"):
        return
    al["restore"] = {"state": "running", "t": now(), "ok": 0, "removed": 0, "missing": 0}
    save_state(s)
    try:
        tot = _restore(al)
        res = dict(tot, state="ok", t=now())
    except Exception as e:  # noqa – stav nesmí zůstat „běží“ (blokovalo by to odblokování)
        print("obnova:", e, flush=True)
        tot, res = None, {"state": "fail", "t": now(), "ok": 0, "removed": 0, "missing": 0, "err": str(e)[:200]}
    s = state()
    if s.get("alarm"):
        sh_ = res.pop("shares", None)
        if sh_:                                      # i složky zasažené těsně po poplachu (dobíhající změny)
            s["alarm"]["shares"] = sorted(set(s["alarm"].get("shares") or []) | set(sh_))
        s["alarm"]["restore"] = res
        save_state(s)
    if tot is None:
        event("bad", "Hlídač ransomwaru: obnova se nepovedla", "Zkus to znovu, případně obnov soubory ručně ze snapshotu (Snapshoty → Procházet a obnovit).")
    else:
        event("ok", "Hlídač ransomwaru: soubory obnoveny",
              f"Vráceno {tot['ok']} souborů" + (f", odstraněno {tot['removed']} souborů od útočníka" if tot["removed"] else "")
              + (f", {tot['missing']} nešlo vrátit (vznikly až po posledním snapshotu)" if tot["missing"] else "")
              + (f", {tot['kept']} nových souborů ponecháno (nahrané krátce před útokem nebo při něm – zkontroluj je)" if tot["kept"] else "") + ".")


def copy_of_restored(rel, back, gone):
    """Je soubor zašifrovaná kopie („faktura.docx.locked“, „faktura.docx.id-1.xyz“) originálu, který se vrátil (back)?
    Originál musel při útoku zmizet (gone), nebo má kopie koncovku typickou pro ransomware."""
    d, b = os.path.split(rel)
    bad = ext_of(b) in BAD_EXT
    while "." in b.strip("."):
        b = b.rsplit(".", 1)[0]
        o = os.path.join(d, b)
        if o in back and (bad or o in gone):
            return True
    return False


def drop_renamed_dir(p, src):
    """Složka přejmenovaná útočníkem (Projekt → Projekt.locked), originál (src ve snapshotu) už je zpátky: smaže jen
    soubory, které v originálu jsou; nové (ve snapshotu nebyly) a rozpracované nechá. Vrací (smazáno, ponecháno)."""
    bad, rm, kept = ext_of(p) in BAD_EXT, 0, 0
    for cur, dirs, files in os.walk(p, topdown=False):
        rd = os.path.relpath(cur, p)
        for fn in files + [x for x in dirs if os.path.islink(os.path.join(cur, x))]:
            f, so = os.path.join(cur, fn), os.path.normpath(os.path.join(src, rd, fn))
            if os.path.lexists(so):
                a, b = os.lstat(f), os.lstat(so)
                drop = bad or (a.st_size == b.st_size and int(a.st_mtime) == int(b.st_mtime))
            else:
                drop, b = is_note(fn), fn
                while not drop and "." in b.strip("."):
                    b = b.rsplit(".", 1)[0]
                    drop = bool(ext_of(b)) and os.path.isfile(os.path.normpath(os.path.join(src, rd, b)))
            if drop:
                os.remove(f)
                rm += 1
            else:
                kept += 1
        try:
            os.rmdir(cur)                                 # jen prázdná
        except OSError:
            pass
    return rm, kept


def _restore(al):
    evs, roots = attack_events(al)
    ds = H.datasets()
    pre = al.get("pre", {})
    # cesta → nejhlubší dataset, do kterého patří (podsložky-datasety mají vlastní snapshot)
    mps = sorted(((mp, d) for d, mp in ds.items() if mp.startswith("/")), key=lambda x: -len(x[0]))

    def where(share, rel):
        p = os.path.normpath(os.path.join(roots[share], rel))
        for mp, d in mps:
            if p == mp or p.startswith(mp + "/"):
                return d, mp, os.path.relpath(p, mp)
        return None, None, None
    victims, junk, written, renamed, created, gone = {}, {}, set(), {}, {}, set()
    for e in evs:
        if is_canary(e["path"]) or "/.recycle/" in "/" + e["path"]:
            continue
        if e["act"] == "rename" and e.get("to"):
            victims[(e["share"], e["path"])] = 1
            junk[(e["share"], e["to"])] = 1
            renamed[(e["share"], e["to"])] = e["path"]     # zašifrovaná kopie → původní soubor
            gone.add((e["share"], e["path"]))
        elif e["act"] in ("write", "overwrite", "delete"):
            victims[(e["share"], e["path"])] = 1
            if e["act"] != "delete":
                written.add((e["share"], e["path"]))
            else:
                gone.add((e["share"], e["path"]))
        elif e["act"] == "create":
            created[(e["share"], e["path"])] = 1
    plan = collections.defaultdict(lambda: {"restore": [], "remove": [], "new": {}, "gone": set()})

    def inside_junk(sh_, rel):
        """Soubor uvnitř přejmenované složky (Projekt → Projekt.locked/…) – vrátí se s celou složkou, zvlášť ne."""
        p_ = rel
        while "/" in p_:
            p_ = p_.rsplit("/", 1)[0]
            if (sh_, p_) in junk:
                return True
        return False
    victims = {k: v for k, v in victims.items() if not inside_junk(*k)}
    created = {k: v for k, v in created.items() if not inside_junk(*k) and k not in victims and k not in junk}
    junk = {k: v for k, v in junk.items() if not inside_junk(*k)}
    nosnap = collections.Counter()
    for (sh_, rel) in victims:
        d, mp, r = where(sh_, rel)
        if d and d not in pre:
            nosnap[d] += 1                          # složka bez snapshotu z doby před útokem – nemá z čeho vrátit
        if d and d in pre:
            plan[(d, mp)]["restore"].append(r)
            if (sh_, rel) in gone:
                plan[(d, mp)]["gone"].add(r)
            if (sh_, rel) in written:              # když ve snapshotu není: vzkaz, zašifrovaná kopie, nebo nový soubor uživatele
                src_ = renamed.get((sh_, rel))
                plan[(d, mp)]["new"][r] = where(sh_, src_)[2] if src_ else None
    for (sh_, rel) in created:
        d, mp, r = where(sh_, rel)
        if d and d in pre:
            plan[(d, mp)]["new"][r] = None
    for (sh_, rel) in junk:
        if (sh_, rel) in victims:
            continue
        d, mp, r = where(sh_, rel)
        if d and d in pre:
            src_ = renamed.get((sh_, rel))
            plan[(d, mp)]["remove"].append((r, where(sh_, src_)[2] if src_ else None))
    tot = {"ok": 0, "removed": 0, "missing": 0, "kept": 0, "nosnap": sum(nosnap.values()), "nosnap_ds": sorted(nosnap),
           "shares": sorted({k[0] for k in list(victims) + list(junk) + list(created)})}
    try:
        nu, ng = H.pwd.getpwnam(H.SMB_USER).pw_uid, H.grp.getgrnam(H.SMB_GROUP).gr_gid   # ve vězení /etc/passwd není
    except KeyError:
        nu = ng = None
    for (d, mp), job in plan.items():
        snap = pre[d].split("@", 1)[1]
        if not H.mounted_dir(mp):                     # zamčená / odpojená složka – nic nezapisovat do prázdného přípojného bodu
            tot["missing"] += len(job["restore"])
            continue

        def own(src_p, dst_p):
            """Vlastník podle snapshotu, práva bez setuid/setgid u souborů (u složek setgid smí zůstat)."""
            st = os.lstat(src_p)
            os.lchown(dst_p, st.st_uid, st.st_gid)
            if not os.path.islink(dst_p):
                os.chmod(dst_p, st.st_mode & (0o3777 if os.path.isdir(dst_p) else 0o1777))

        def copy_one(src_p, dst_p):
            shutil.copy2(src_p, dst_p, follow_symlinks=False)
            own(src_p, dst_p)
            return dst_p

        def mkparents(base, rel):
            """Chybějící nadřazené složky – vlastník a práva ze snapshotu, jinak jako sdílení (nas, skupina uživatelů)."""
            parts, cur = os.path.dirname(rel).split("/"), ""
            for part in [x for x in parts if x]:
                cur = cur + "/" + part
                if os.path.lexists(cur):
                    continue
                os.mkdir(cur)
                if os.path.isdir(base + cur) and not os.path.islink(base + cur):
                    own(base + cur, cur)
                elif nu is not None:
                    os.lchown(cur, nu, ng)
                    os.chmod(cur, 0o2775)

        def work(job=job, snap=snap):
            res = {"ok": 0, "removed": 0, "missing": 0, "kept": 0}
            base = f"/.zfs/snapshot/{snap}"
            back = set()                              # originály, které se opravdu vrátily
            for rel in job["restore"]:
                src, dst = base + "/" + rel, "/" + rel
                if not os.path.lexists(src) or os.path.islink(src):
                    up = rel.split("/")[:-1]            # nový soubor rozhodne další krok, v přejmenované složce drop_renamed_dir
                    if not (rel in job["new"] and (os.path.isfile(dst) or any("/".join(up[:i + 1]) in job["gone"] for i in range(len(up))))):
                        res["missing"] += 1
                    continue
                try:
                    mkparents(base, rel)
                    if os.path.islink(dst):
                        os.remove(dst)
                    if os.path.isdir(src):
                        shutil.copytree(src, dst, symlinks=True, dirs_exist_ok=True, copy_function=copy_one)
                        for r_, dirs, _f in os.walk(dst):
                            for x in dirs:
                                q = os.path.join(r_, x)
                                sq = base + "/" + os.path.relpath(q, "/")
                                if os.path.lexists(sq) and not os.path.islink(q):
                                    own(sq, q)
                        own(src, dst)
                    else:
                        tmp = dst + ".holbox-obnova"
                        copy_one(src, tmp)
                        os.replace(tmp, dst)
                    res["ok"] += 1
                except OSError:
                    res["missing"] += 1
                    continue
                back.add(rel)
            # smazat jen to, co je prokazatelně od útočníka: vzkazy a zašifrované kopie, jejichž originál se vrátil.
            # Nový soubor mohl těsně před útokem nahrát uživatel (stejný účet i počítač) – ve snapshotu není, zůstane.
            for rel, orig in job["new"].items():
                p = "/" + rel
                if os.path.lexists(base + p) or not os.path.isfile(p) or os.path.islink(p):
                    continue
                if is_note(rel) or (orig in back and ext_of(orig) != ext_of(rel)) or copy_of_restored(rel, back, job["gone"]):
                    try:
                        os.remove(p)
                        res["removed"] += 1
                    except OSError:
                        pass
                else:
                    res["kept"] += 1
            for rel, orig in job["remove"]:           # přejmenované – původní podoba je ve snapshotu poplachu
                p = "/" + rel
                if orig not in back:                   # originál se vrátit nepodařilo → zašifrovanou kopii nechat (jediná podoba souboru)
                    continue
                if os.path.lexists(p) and not os.path.lexists(base + p):
                    try:
                        if os.path.isdir(p) and not os.path.islink(p):
                            n, k = drop_renamed_dir(p, base + "/" + orig)
                            res["removed"] += n
                            res["kept"] += k
                        elif ext_of(rel) == ext_of(orig):   # jen jiné jméno (koncept.docx → smlouva.docx) – nechat
                            res["kept"] += 1
                        else:
                            os.remove(p)
                            res["removed"] += 1
                    except OSError:
                        pass
            return res
        try:
            r = H.in_jail(os.path.realpath(mp), work)
            for k in ("ok", "removed", "missing", "kept"):
                tot[k] += r.get(k, 0)
        except Exception as e:  # noqa
            print("obnova", d, e, flush=True)
    return tot


def scan(limit_s=90):
    """Prohledat hlídané složky: vzkazy s výkupným a soubory s koncovkami ransomwaru (nejvýš 300 nálezů, ~90 s)."""
    t0, found, files = time.time(), [], 0
    shares = {n: r for n, (d, r) in watched_shares().items()}
    for name, root in shares.items():
        for cur, dirs, fns in os.walk(root):
            dirs[:] = [d for d in dirs if d not in (".zfs", ".recycle") and not os.path.islink(os.path.join(cur, d))]
            for fn in fns:
                files += 1
                if is_canary(fn):
                    continue
                kind = "note" if is_note(fn) else "badext" if ext_of(fn) in BAD_EXT else None
                if kind and len(found) < 300:
                    found.append({"share": name, "path": os.path.relpath(os.path.join(cur, fn), root), "kind": kind})
            if time.time() - t0 > limit_s:
                return {"found": found, "files": files, "partial": True, "shares": len(shares)}
    return {"found": found, "files": files, "partial": False, "shares": len(shares)}


def attack_summary(al):
    """Zasažené složky a soubory při poplachu: {sdílení: {změněno, přejmenováno, smazáno, nové}} + ukázka souborů."""
    evs, _ = attack_events(al)
    per, sample = {}, []
    names = {"write": "changed", "overwrite": "changed", "rename": "renamed", "delete": "deleted", "create": "created"}
    for e in evs:
        if e["act"] not in names or is_canary(e["path"]):
            continue
        d = per.setdefault(e["share"], {"changed": 0, "renamed": 0, "deleted": 0, "created": 0})
        d[names[e["act"]]] += 1
        if len(sample) < 300:
            sample.append({"share": e["share"], "act": e["act"], "path": e["path"], "to": e.get("to") or ""})
    return {"shares": per, "files": sample, "total": sum(sum(v.values()) for v in per.values())}


if __name__ == "__main__":
    if sys.argv[1:2] == ["restore"]:
        restore()
    else:
        serve()
