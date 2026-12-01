#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – jádro, modul ZFS a restarty. Cíl: NAS vždy naběhne s funkčním ZFS a pooly, i po výpadku proudu.

Zásada: výchozí jádro v GRUB (GRUB_DEFAULT=saved) je vždy OVĚŘENÉ jádro s modulem ZFS. Nové jádro se
při restartu spustí jen NA ZKOUŠKU (grub-reboot = jen jeden start); výchozím se stane, až po startu
funguje ZFS. Když nové jádro spadne (panic=10 → restart), další start použije znovu ověřené jádro
a vadné se už nezkouší.

  pre-upgrade    – před aktualizací: hlavičky jádra musí být nainstalované (jinak dkms modul nesestaví)
  post-upgrade   – po každé instalaci balíčků (apt hook 99archa-nas-zfscheck, i unattended-upgrades):
                   chybí-li modul pro nejnovější jádro → dosestavit (dkms); stav pro web, upozornění
  prepare-reboot – těsně před restartem (tlačítko ⏻, okno údržby): nové jádro nastavit na zkušební start
  boot           – při každém startu PŘED načtením modulu ZFS (archa-nas-zfsguard.service): když modul
                   nejde načíst, zkusí ho sestavit hned. Nesmí volat systemd (v té fázi se zasekne).
  after-boot     – po startu (archa-nas-zfsretry.service): vyhodnotit zkušební start, při chybějícím
                   ZFS návrat do ověřeného jádra (1× restart), potvrzení automatického restartu
  maint          – každých 15 min (archa-nas-maint.timer): v okně údržby bezpečný automatický restart,
                   když čeká nové jádro nebo systémová aktualizace a nic neběží
Stav pro web: /var/lib/archa-nas/kernel.json (+ kernel-boot.json); upozornění přes events-in.jsonl.
"""
import fcntl
import glob
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta

STATE = "/var/lib/archa-nas/kernel.json"          # root zapisuje, web jen čte
BOOTST = "/var/lib/archa-nas/kernel-boot.json"     # zkušební start, vadná jádra, automatické restarty
MAINT_CONF = "/var/lib/archa-nas/maint.json"       # okno údržby (zapisuje pomocník, web čte)
EVENTS_IN = "/var/lib/archa-nas/events-in.jsonl"
GRUB_ARCHA = "/etc/default/grub.d/zz-archa-kernel.cfg"
GRUB_CFG = "/boot/grub/grub.cfg"
TRIED = "/var/lib/archa-nas/zfsguard-tried"       # jádro, ze kterého se už jednou restartovalo do ověřeného
REBOOT_FLAG = "/run/archa-nas-zfs-missing"         # raná pojistka: modul ZFS se nenačetl
MOK_FLAG = REBOOT_FLAG + ".mok"                   # Secure Boot odmítl modul (chybí klíč MOK)
MAINT_DEFAULT = {"enabled": True, "days": [6], "time": "04:00"}   # neděle 4:00
WINDOW_H = 3                                       # okno údržby trvá 3 h (čeká se, až nic neběží)
GRUB_WANT = ("# Holbox NAS: výchozí jádro spravuje kernelcheck.py – vždy ověřené jádro s modulem ZFS,\n"
             "# nové jádro se spouští jen na zkoušku (grub-reboot). panic=10: spadlé jádro se samo restartuje.\n"
             "GRUB_DEFAULT=saved\n"
             'GRUB_CMDLINE_LINUX="$GRUB_CMDLINE_LINUX panic=10"\n')


def sh(*a, timeout=None):
    try:
        return subprocess.run(list(a), capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(a, 1, "", str(e))


def vkey(v):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", v)]


def kernels():
    return sorted((os.path.basename(p)[len("vmlinuz-"):] for p in glob.glob("/boot/vmlinuz-*")), key=vkey)


def has_zfs(k):
    if glob.glob(f"/lib/modules/{k}/updates/dkms/zfs.ko*") or glob.glob(f"/lib/modules/{k}/extra/zfs.ko*") \
            or glob.glob(f"/lib/modules/{k}/kernel/zfs/zfs.ko*"):
        return True
    return sh("modinfo", "-k", k, "zfs").returncode == 0


def booted():
    """Jádro, ze kterého NAS opravdu nastartoval (podle GRUB), jinak uname."""
    try:
        m = re.search(r"BOOT_IMAGE=\S*/vmlinuz-(\S+)", open("/proc/cmdline").read())
        if m:
            return m.group(1)
    except OSError:
        pass
    return os.uname().release


def build(k):
    if os.path.exists("/usr/sbin/dkms"):
        print(f"Holbox NAS: modul ZFS pro jádro {k} chybí – sestavuji (dkms)…", flush=True)
        sh("dkms", "autoinstall", "-k", k, timeout=3600)
        if not has_zfs(k):                             # dkms může modul vést jako nainstalovaný, i když soubor chybí
            for name_ver in sorted(set(re.findall(r"^(zfs)[/,] ?([\w.+~-]+)", sh("dkms", "status", "zfs").stdout, re.M))):
                sh("dkms", "install", "--force", "-k", k, "/".join(name_ver), timeout=3600)
    return has_zfs(k)


def event(level, title, text):
    try:
        with open(EVENTS_IN, "a") as f:
            f.write(json.dumps({"src": "kernel", "level": level, "title": title, "text": text, "t": int(time.time())},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass


def load(path, default):
    try:
        return json.load(open(path))
    except (OSError, ValueError):
        return default


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.chmod(path + ".tmp", 0o644)
    os.replace(path + ".tmp", path)


# ------------------------------------------------------------------ GRUB

def ensure_grub():
    """GRUB_DEFAULT=saved + panic=10 (nahrazuje i připnutí z verze 1.10.6)."""
    try:
        cur = open(GRUB_ARCHA).read()
    except OSError:
        cur = None
    if cur != GRUB_WANT:
        os.makedirs(os.path.dirname(GRUB_ARCHA), exist_ok=True)
        with open(GRUB_ARCHA, "w") as f:
            f.write(GRUB_WANT)
        sh("update-grub", timeout=600)
        return True
    return False


def entry_id(k):
    """Položka GRUB pro konkrétní jádro: '<id podnabídky>><id položky>' z vygenerovaného grub.cfg."""
    try:
        cfg = open(GRUB_CFG).read()
    except OSError:
        return None
    sub = re.search(r"^submenu .*?\$menuentry_id_option '([^']+)'", cfg, re.M)
    ent = re.search(r"^\s+menuentry .*?\$menuentry_id_option '(gnulinux-%s-advanced-[^']+)'" % re.escape(k), cfg, re.M)
    if not ent:
        return None
    return f"{sub.group(1)}>{ent.group(1)}" if sub else ent.group(1)


ESPENV = "/boot/efi/EFI/debian/archaenv"    # systém na ZFS: příští/výchozí start drží EFI oddíl (01_archa_env)


def zfs_boot():
    return sh("stat", "-f", "-c", "%T", "/boot").stdout.strip() == "zfs"


def espenv(k, v):
    if not os.path.exists(ESPENV):
        sh("grub-editenv", ESPENV, "create")
    return sh("grub-editenv", ESPENV, "set", f"{k}={v}")


def grub_reboot(eid):
    """Jádro jen na zkoušku (1 start). Na ZFS grub-reboot nefunguje (GRUB tam nesmaže next_entry)."""
    if zfs_boot():
        return espenv("archa_next", eid)
    return sh("grub-reboot", eid)


def fix_ids(new_id):
    """ID položek GRUB obsahují zařízení kořene (/dev/sdX na ZFS) – po přegenerování grub.cfg přepsat uložené volby
    na aktuální ID (volá /etc/grub.d/99_archa_ids). Položky stavů systému (archa-stavy>…) se nemění."""
    pat = re.compile(r"^gnulinux-advanced-(.+?)>gnulinux-(.+)-advanced-(.+)$")
    files = [("/boot/grub/grubenv", ("saved_entry", "next_entry"))]
    if os.path.exists(ESPENV):
        files.append((ESPENV, ("archa_default", "archa_next")))
    for path, keys in files:
        if not os.path.exists(path):
            continue
        env = dict(l.split("=", 1) for l in sh("grub-editenv", path, "list").stdout.splitlines() if "=" in l)
        for k in keys:
            m = pat.match(env.get(k, ""))
            if m and m.group(1) == m.group(3) and m.group(1) != new_id:
                v = f"gnulinux-advanced-{new_id}>gnulinux-{m.group(2)}-advanced-{new_id}"
                if sh("grub-editenv", path, "set", f"{k}={v}").returncode == 0:
                    print(f"Holbox NAS: {k} → {v}", file=sys.stderr)


def grub_env():
    return dict(l.split("=", 1) for l in sh("grub-editenv", "list").stdout.splitlines() if "=" in l)


def saved_kernel():
    # položka v podnabídce: '<podnabídka>><položka>' – jádro je v id položky (za posledním '>')
    m = re.match(r"gnulinux-(.+)-advanced-", grub_env().get("saved_entry", "").split(">")[-1])
    return m.group(1) if m else None


def set_default(k):
    eid = entry_id(k)
    if not eid:
        sh("update-grub", timeout=600)
        eid = entry_id(k)
    ok = bool(eid) and sh("grub-set-default", eid).returncode == 0
    if ok and zfs_boot():
        espenv("archa_default", eid)
    return ok


def kernel_pkg(k):
    r = sh("dpkg-query", "-S", f"/boot/vmlinuz-{k}")
    return r.stdout.split(":")[0].strip() if r.returncode == 0 else None


def protect(bs, k, newest):
    """Ověřené jádro nesmí smazat automatické čištění starých jader (když není nejnovější)."""
    want = kernel_pkg(k) if k != newest else None
    old = bs.get("protected")
    if old and old != want:
        sh("apt-mark", "auto", old)
    if want and old != want:
        sh("apt-mark", "manual", want)
    bs["protected"] = want


# ------------------------------------------------------------------ stav

def pre():
    """Ke každému nainstalovanému metabalíčku jádra (linux-image-<varianta>) patří hlavičky linux-headers-<varianta>."""
    inst = sh("dpkg-query", "-W", "-f", "${Package} ${Status}\n").stdout
    have = {l.split()[0] for l in inst.splitlines() if l.endswith("install ok installed")}
    missing = [p.replace("linux-image-", "linux-headers-") for p in have
               if re.match(r"^linux-image-(amd64|cloud-amd64|rt-amd64)$", p) and p.replace("linux-image-", "linux-headers-") not in have]
    if missing:
        print("Holbox NAS: doinstaluji hlavičky jádra pro modul ZFS:", " ".join(missing), flush=True)
        sh("apt-get", "install", "-y", *missing)


def post(do_build=True):
    ks = kernels()
    if not ks:
        return {}
    ensure_grub()
    newest = ks[-1]
    ok = has_zfs(newest)
    if not ok and do_build:
        ok = build(newest)
    b = booted()
    bs = load(BOOTST, {})
    bad = set(bs.get("bad", []))
    good = [k for k in ks if has_zfs(k) and os.path.exists(f"/boot/initrd.img-{k}") and k not in bad]
    dflt = saved_kernel()
    if dflt not in good:                               # výchozí musí být ověřené jádro se ZFS
        target = b if b in good else (good[-1] if good else None)
        if target and set_default(target):
            dflt = target
    nxt = good[-1] if good and good[-1] != b and good[-1] != dflt and vkey(good[-1]) > vkey(dflt or "") else None
    if dflt:
        protect(bs, dflt, newest)
    save(BOOTST, bs)
    old = load(STATE, {})
    st = {"running": b, "newest": newest, "kernels": ks, "newest_zfs": ok, "boot_kernel": dflt, "next_kernel": nxt,
          "pinned": dflt if (not ok and dflt) else None, "bad": sorted(bad),
          "reboot_needed": bool(nxt) or (dflt is not None and dflt != b) or os.path.exists("/run/reboot-required"),
          "blocked": not good, "checked": int(time.time())}
    save(STATE, st)

    m = maint_conf()
    when = f" – automaticky v okně údržby ({maint_text(m)})" if m.get("enabled") else ""
    if st["blocked"] and not old.get("blocked"):
        event("bad", "NErestartuj NAS: žádné jádro nemá modul ZFS",
              "Po restartu by se nepřipojily pooly. Modul se nepodařilo sestavit – podrobnosti v Aktualizace.")
        print("Holbox NAS: POZOR – žádné jádro nemá modul ZFS, NErestartovat!", flush=True)
    elif st["pinned"] and old.get("pinned") != st["pinned"] and newest not in bad:
        event("warn", f"Nové jádro {newest} zatím nemá modul ZFS",
              f"NAS dál startuje ověřené jádro {dflt} – pooly a data fungují, restart je bezpečný. "
              "Sestavení modulu se zkusí znovu po další aktualizaci a při každém startu.")
    elif nxt and old.get("next_kernel") != nxt:
        event("info", f"Nové jádro {nxt} připraveno", f"Modul ZFS je sestavený. Použije se při příštím restartu{when}.")
    elif ok and (old.get("blocked") or old.get("pinned")):
        event("ok", f"Modul ZFS pro jádro {newest} je sestavený", f"Nové jádro se použije při příštím restartu{when}.")
    return st


def bootenv(*a):
    return sh("/usr/bin/python3", os.path.join(os.path.dirname(os.path.abspath(__file__)), "bootenv.py"), *a)


def return_pending():
    """Návrat do stavu systému vyžádaný z webu – restart pak nesmí přenastavit GRUB."""
    r = sh("zfs", "get", "-H", "-o", "value", "org.archa:navrat", "rpool")
    return r.returncode == 0 and r.stdout.strip() not in ("", "-")


def prepare_reboot():
    """Před restartem: nové ověřitelné jádro spustit jen na zkoušku (výchozí zůstává ověřené).
    Systém na ZFS: výchozí start = poslední stav systému (před aktualizací) → když nový start
    nevyjde (pád, zatuhnutí a vypnutí), další start použije předchozí stav (bootenv.py arm)."""
    if return_pending():                               # návrat do stavu: grub-reboot už nastavil bootenv.py
        return load(STATE, {})
    st = post(do_build=False)
    nxt = st.get("next_kernel")
    bs = load(BOOTST, {})
    armed = bootenv("arm").returncode == 0
    bs["armed"] = armed
    if nxt and entry_id(nxt) and grub_reboot(entry_id(nxt)).returncode == 0:
        bs.update(trial=nxt, trial_from=booted(), trial_t=int(time.time()))
        print(f"Holbox NAS: příští start vyzkouší jádro {nxt} (výchozí zůstává {st.get('boot_kernel')})", flush=True)
    else:
        bs.pop("trial", None)
        cur = entry_id(booted())
        if armed and cur:                              # stejné jádro, ale nový stav systému → 1× na zkoušku
            grub_reboot(cur)
    save(BOOTST, bs)
    return st


def pools_health():
    r = sh("zpool", "list", "-H", "-o", "name,health")
    return [l.split("\t") for l in r.stdout.splitlines() if "\t" in l] if r.returncode == 0 else None


# ------------------------------------------------------------------ start

def boot():
    """Raná pojistka (archa-nas-zfsguard.service), běží PŘED načtením modulu ZFS a připojením poolů.
    Nesmí volat systemd (systemctl/systemd-run se v této fázi startu zaseknou) a nesmí start zablokovat:
    jen ověří modul a případně ho sestaví. Když to nejde, nechá značku pro after_boot()."""
    k = os.uname().release
    if sh("modprobe", "zfs").returncode == 0:
        return
    if mok_blocked():                                  # Secure Boot nezná klíč modulu – jádro je v pořádku
        print("Holbox NAS: Secure Boot odmítl modul ZFS – klíč není v UEFI potvrzený (návod na Přehledu)", flush=True)
        with open(MOK_FLAG, "w") as f:
            f.write(k)
        return
    print(f"Holbox NAS: modul ZFS pro běžící jádro {k} nejde načíst – zkouším ho sestavit", flush=True)
    if build(k) and sh("modprobe", "zfs").returncode == 0:
        event("ok", f"Modul ZFS pro jádro {k} sestaven při startu", "Pooly se připojily normálně.")
        return
    with open(REBOOT_FLAG, "w") as f:
        f.write(k)


def mok_blocked():
    """Secure Boot zapnutý a klíč DKMS (podpis modulu ZFS) není v UEFI zapsaný → modul nejde načíst kvůli podpisu."""
    try:
        import mok
        return mok.secure_boot() and mok.state() in ("missing", "pending", "unknown")
    except Exception:  # noqa – pojistka při startu nesmí spadnout
        return False


def after_boot():
    """Po startu (archa-nas-zfsretry.service, běžný režim systému)."""
    if os.path.exists(MOK_FLAG):                       # Secure Boot bez klíče: jádra nevyřazovat, nerestartovat
        os.remove(MOK_FLAG)
        if not os.path.exists("/etc/archa-nas/zfsroot-pending"):   # první start hlásí přesun na ZFS sám
            event("bad", "Secure Boot blokuje modul ZFS – pooly se nepřipojily",
                  "UEFI zatím nezná klíč, kterým je modul ZFS podepsaný. Na Přehledu klikni na hlášení Secure Boot – "
                  "NAS klíč připraví a po restartu ho potvrdíš na obrazovce NASu. Data na discích jsou v pořádku.")
        return
    b = booted()
    bs = load(BOOTST, {})
    trial = bs.pop("trial", None)
    bs.pop("trial_from", None)
    bs.pop("trial_t", None)
    if bs.pop("armed", False) and not trial:           # nový stav systému naběhl → výchozí start zase normální
        set_default(b)
    if os.path.exists(REBOOT_FLAG):                    # ZFS se nenačetl
        if trial == b:
            bs["bad"] = sorted(set(bs.get("bad", [])) | {b})
        save(BOOTST, bs)
        st = post(do_build=False)                      # výchozí = ověřené jádro (vadné vyřazené)
        dflt = st.get("boot_kernel")
        tried = open(TRIED).read().strip() if os.path.exists(TRIED) else ""
        if dflt and dflt != b and tried != b:
            with open(TRIED, "w") as f:
                f.write(b)
            event("warn", f"Jádro {b} nemá funkční ZFS – restart do ověřeného jádra {dflt}",
                  "NAS se automaticky restartoval do funkčního jádra, aby se připojily pooly.")
            print(f"Holbox NAS: restartuji do ověřeného jádra {dflt}", flush=True)
            sh("systemctl", "reboot")
            return
        event("bad", "Pooly se nepřipojily: modul ZFS chybí",
              f"Pro jádro {b} se modul ZFS nepodařilo sestavit a jiné funkční jádro není. Data na discích jsou v pořádku.")
        return
    if os.path.exists(TRIED):
        os.remove(TRIED)
    if trial:
        if trial == b:                                 # zkušební start vyšel → nové výchozí jádro
            set_default(b)
            event("ok", f"Nové jádro {b} úspěšně nasazeno", "NAS naběhl, modul ZFS funguje. Jádro je teď výchozí.")
        else:                                          # nové jádro nenaběhlo → zůstává ověřené
            bs["bad"] = sorted(set(bs.get("bad", [])) | {trial})
            event("warn", f"Nové jádro {trial} se nepodařilo spustit",
                  f"NAS se vrátil k ověřenému jádru {b} a vše funguje. Vadné jádro se už nebude zkoušet; "
                  "opravu přinese další aktualizace.")
    if bs.get("auto_t") and not bs.get("auto_done") and time.time() - bs["auto_t"] < 6 * 3600:
        ph = pools_health() or []
        bad_p = [n for n, h in ph if h != "ONLINE"]
        if bad_p:
            event("bad", "Po automatickém restartu nejsou všechny pooly v pořádku", "Zkontroluj: " + ", ".join(bad_p))
        else:
            event("ok", "Automatický restart dokončen", f"NAS běží na jádře {b}, pooly v pořádku ({len(ph)}).")
        bs["auto_done"] = True
    save(BOOTST, bs)
    st = post(do_build=False)                          # stav pro web
    if not st.get("newest_zfs") and st.get("newest") not in set(st.get("bad", [])):
        post()                                         # modul pro novější jádro zkusit sestavit znovu


# ------------------------------------------------------------------ okno údržby

DAYS = ["pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"]


def maint_conf():
    c = dict(MAINT_DEFAULT)
    c.update(load(MAINT_CONF, {}))
    return c


def maint_text(c):
    d = c.get("days") or []
    days = "každý den" if len(d) == 7 else ", ".join(DAYS[i] for i in sorted(d))
    return f"{days} {c.get('time')}"


def unit_active(u):
    # list-units místo is-active: dotaz na skončenou dočasnou jednotku plní journal „Failed to open /run/systemd/transient/…“
    out = sh("systemctl", "list-units", "--all", "--plain", "--no-legend", "--full", u).stdout.split()
    return len(out) >= 3 and out[2] in ("active", "activating", "reloading")


def busy_reason():
    """Proč teď NErestartovat (None = lze)."""
    try:
        if float(open("/proc/uptime").read().split()[0]) < 3600:
            return "NAS běží méně než hodinu"
    except OSError:
        pass
    st = load(STATE, {})
    if st.get("blocked"):
        return "žádné jádro nemá modul ZFS"
    ph = pools_health()
    if ph is None:
        return "nelze zjistit stav poolů"
    bad = [n for n, h in ph if h != "ONLINE"]
    if bad:
        return "pool není v pořádku: " + ", ".join(bad)
    if re.search(r"(scrub|resilver) in progress", sh("zpool", "status").stdout):
        return "běží kontrola dat nebo dorovnávání disku"
    for u, why in (("archa-nas-update.service", "běží aktualizace Holbox NAS"), ("apt-daily-upgrade.service", "běží automatické aktualizace"),
                   ("apt-daily.service", "stahují se aktualizace"), ("archa-nas-zfsbuild.service", "sestavuje se modul ZFS"),
                   ("archa-nas-zfsretry.service", "sestavuje se modul ZFS"), ("archa-net-rollback.timer", "čeká změna sítě na potvrzení"),
                   ("archa-nas-vol-restore.service", "obnovuje se disk ze zálohy"), ("archa-nas-hlidac-obnova.service", "obnovují se soubory po poplachu")):
        if unit_active(u):
            return why
    if sh("systemctl", "list-units", "--state=active", "--no-legend", "archa-backup-*").stdout.strip():
        return "běží záloha"
    try:
        with open("/var/lib/dpkg/lock-frontend", "w") as f:
            fcntl.lockf(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.lockf(f, fcntl.LOCK_UN)
    except OSError:
        return "probíhá instalace balíčků"
    r = sh("smbstatus", "-L", "--json")
    try:
        if r.returncode == 0 and json.loads(r.stdout).get("open_files"):
            return "někdo má otevřené soubory na sdílení"
    except ValueError:
        pass
    return None


def in_window(c, now):
    try:
        h, m = map(int, c["time"].split(":"))
    except (KeyError, ValueError):
        return False
    for back in (0, 1):                                # okno může přesahovat půlnoc
        day = now - timedelta(days=back)
        start = day.replace(hour=h, minute=m, second=0, microsecond=0)
        if day.weekday() in (c.get("days") or []) and start <= now < start + timedelta(hours=WINDOW_H):
            return True
    return False


def maint():
    c = maint_conf()
    now = datetime.now()
    if not c.get("enabled") or not in_window(c, now):
        return
    bs = load(BOOTST, {})
    st = post(do_build=False)
    if not st.get("reboot_needed"):
        return
    if bs.get("auto_t") and time.time() - bs["auto_t"] < 20 * 3600:
        return                                         # nejvýš jeden automatický restart za 20 h
    why = busy_reason()
    if why:
        bs["maint_last"] = {"t": int(time.time()), "msg": "restart odložen – " + why}
        save(BOOTST, bs)
        return
    st = prepare_reboot()
    bs = load(BOOTST, {})
    what = f"nové jádro {st['next_kernel']}" if st.get("next_kernel") else "systémové aktualizace"
    bs.update(auto_t=int(time.time()), auto_done=False, maint_last={"t": int(time.time()), "msg": f"restart kvůli: {what}"})
    save(BOOTST, bs)
    event("info", "Automatický restart v okně údržby", f"Důvod: {what}. NAS bude za chvíli zase dostupný.")
    print(f"Holbox NAS: automatický restart v okně údržby ({what})", flush=True)
    sh("systemctl", "reboot")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    fn = {"pre-upgrade": lambda: pre(), "post-upgrade": lambda: post(), "prepare-reboot": lambda: prepare_reboot(),
          "boot": boot, "after-boot": after_boot, "maint": maint,
          "fix-ids": lambda: fix_ids(sys.argv[2]) if len(sys.argv) > 2 else None}.get(mode)
    if not fn:
        sys.exit(__doc__)
    fn()
