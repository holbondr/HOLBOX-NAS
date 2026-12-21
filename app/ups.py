#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – UPS přes NUT (Network UPS Tools). Běží jako root.

  ups.py apply            – z /etc/mininas/config.json ("ups") sestaví /etc/nut/* a (re)startuje služby NUT
                            (volá pomocník; konfiguraci předává jako JSON na stdin, ověřenou)
  ups.py notify <zpráva>  – NOTIFYCMD upsmonu (proměnné NOTIFYTYPE, UPSNAME) → zvoneček / Telegram / e-mail,
                            při výpadku proudu naplánuje vypnutí po X minutách
  ups.py timer            – uplynula doba na baterii → řízené vypnutí (je-li UPS pořád na baterii)
  ups.py shutdown         – SHUTDOWNCMD upsmonu: upozornit, vypnout virtuální stroje, vypnout NAS
  ups.py boot             – po startu: byl NAS vypnutý kvůli výpadku proudu? → upozornění
  ups.py sim <ol|ob|lb>   – zkušební UPS (dummy-ups): simulace výpadku / návratu proudu / slabé baterie

Režimy: usb (UPS na USB – Eaton, APC, CyberPower… usbhid-ups, levné Megatec/Voltronic nutdrv_qx),
snmp (UPS se síťovou kartou), remote (UPS hlídá jiný NAS/server s NUT – Synology, TrueNAS, Proxmox…),
test (simulovaná UPS pro vývoj, jen se souborem /etc/mininas/test-ups).
"""
import json
import os
import re
import secrets
import subprocess
import sys
import time

NUT = "/etc/nut"
STATE = "/var/lib/archa-nas/ups.json"          # na baterii od, plánované vypnutí, poslední hlášky (web čte)
EVENTS_IN = "/var/lib/archa-nas/events-in.jsonl"
SECRET = "/etc/archa-nas/ups.secret"           # heslo interního účtu upsmonu (jen root)
FLAG_DOWN = "/var/lib/archa-nas/ups-shutdown.json"   # NAS vypnut kvůli výpadku (ohlásit po startu)
TIMER_UNIT = "archa-ups-shutdown"
TEST_DEV = NUT + "/archa-test.dev"
UDEV_RULE = "/etc/udev/rules.d/90-archa-ups.rules"
TEST_FLAG = "/var/lib/archa-nas/test-ups"      # zkušební NAS (dummy-ups) – jen root
UPS = "ups"                                     # název UPS v NUT (ups@localhost) – stejný jako u Synology
APP = os.path.dirname(os.path.abspath(__file__))
PY = f"/usr/bin/python3 {APP}/ups.py"


def sh(*a, timeout=60):
    try:
        p = subprocess.run(list(a), capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, "", str(e)


def load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, data, mode=0o644):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def event(level, title, text=""):
    with open(EVENTS_IN, "a") as f:
        f.write(json.dumps({"src": "ups", "level": level, "title": title, "text": text, "t": int(time.time())},
                           ensure_ascii=False) + "\n")


USB_DRIVERS = ("usbhid-ups", "nutdrv_qx", "blazer_usb", "tripplite_usb", "bcmxcp_usb", "riello_usb", "richcomm_usb")
HOST_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.:-]{0,252}\Z")
WORD_RE = re.compile(r"^[A-Za-z0-9_.-]{1,32}\Z")
PW_RE = re.compile(r"^[A-Za-z0-9._@%+=:,!-]{1,64}\Z")      # bez mezer, uvozovek a # (NUT ho bere jako komentář)
HEX4 = re.compile(r"^[0-9a-f]{4}\Z")


class Bad(Exception):
    pass


def chk(cond, msg):
    if not cond:
        raise Bad(msg)


def clean(c):
    """Ověří nastavení UPS (z webu i z config.json – soubor patří webu, root mu nevěří) → čistý slovník."""
    chk(isinstance(c, dict), "neplatné nastavení UPS")
    m = c.get("mode")
    chk(m in ("usb", "snmp", "remote", "test"), "vyber, jak je UPS připojená")
    chk(m != "test" or os.path.exists(TEST_FLAG), "zkušební UPS jen na zkušebním NASu")
    out = {"enabled": bool(c.get("enabled")), "mode": m, "killpower": bool(c.get("killpower", True))}
    mins = c.get("minutes", 3)
    chk(isinstance(mins, int) and 0 <= mins <= 120, "doba na baterii: 0–120 minut")
    low = c.get("charge_low", 0) or 0
    chk(isinstance(low, int) and (low == 0 or 5 <= low <= 90), "hranice baterie: 5–90 % (0 = podle UPS)")
    out.update(minutes=mins, charge_low=low if m != "remote" else 0)
    if m == "usb":
        u = c.get("usb") or {}
        vid, pid = str(u.get("vid", "")).lower(), str(u.get("pid", "")).lower()
        chk((HEX4.match(vid) and HEX4.match(pid)) or (not vid and not pid), "neplatné USB zařízení")
        chk(u.get("driver", "usbhid-ups") in USB_DRIVERS, "neznámý ovladač UPS")
        out["usb"] = {"vid": vid, "pid": pid, "driver": u.get("driver", "usbhid-ups"),
                      "name": re.sub(r"[^\w .,()+/-]", "", str(u.get("name", "")))[:60]}
    elif m == "snmp":
        s = c.get("snmp") or {}
        chk(HOST_RE.match(str(s.get("host", ""))), "zadej IP adresu síťové karty UPS")
        chk(WORD_RE.match(str(s.get("community") or "public")), "komunita SNMP: písmena, číslice, _ . -")
        out["snmp"] = {"host": s["host"], "community": s.get("community") or "public"}
    elif m == "remote":
        r = c.get("remote") or {}
        chk(HOST_RE.match(str(r.get("host", ""))), "zadej adresu serveru UPS")
        port = r.get("port") or 3493
        chk(isinstance(port, int) and 0 < port < 65536, "port 1–65535")
        chk(WORD_RE.match(str(r.get("name") or UPS)), "název UPS: písmena, číslice, _ . -")
        chk(WORD_RE.match(str(r.get("user", ""))), "zadej uživatele serveru UPS (Synology: monuser)")
        chk(PW_RE.match(str(r.get("password", ""))), "heslo serveru UPS: 1–64 znaků bez mezer, uvozovek a znaku #")
        out["remote"] = {"host": r["host"], "port": port, "name": r.get("name") or UPS, "user": r["user"], "password": r["password"]}
    sh_ = c.get("share") or {}
    share = bool(sh_.get("enabled")) and m != "remote"
    chk(not share or PW_RE.match(str(sh_.get("password", ""))), "heslo pro sdílení UPS: 1–64 znaků bez mezer, uvozovek a znaku #")
    out["share"] = {"enabled": share, "password": str(sh_.get("password", "")) if share else str(sh_.get("password", ""))[:64]}
    if not PW_RE.match(out["share"]["password"]):
        out["share"]["password"] = ""
    return out


def conf(strict=False):
    """Nastavení UPS z config.json (ověřené). strict=True: neplatné zapnuté nastavení → Bad (apply ohlásí chybu
    místo tichého vypnutí); jinak {} (notify/timer nesmí spadnout)."""
    c = load("/etc/mininas/config.json", {}).get("ups") or {}
    try:
        return clean(c)
    except Bad:
        if strict and isinstance(c, dict) and c.get("enabled"):
            raise
        return {}


def target(c=None):
    c = c or conf()
    if c.get("mode") == "remote":
        r = c.get("remote") or {}
        return f"{r.get('name') or UPS}@{r.get('host')}:{int(r.get('port') or 3493)}"
    return f"{UPS}@localhost"


def status(c=None):
    rc, out, _ = sh("upsc", target(c), timeout=8)
    if rc:
        return {}
    v = {}
    for line in out.splitlines():
        k, _, val = line.partition(": ")
        v[k.strip()] = val.strip()
    return v


def bat_text(v):
    parts = []
    if v.get("battery.charge"):
        parts.append(f"baterie {v['battery.charge'].split('.')[0]} %")
    try:
        rt = int(float(v.get("battery.runtime", "")))
        parts.append(f"vydrží asi {max(1, rt // 60)} min")
    except ValueError:
        pass
    return ", ".join(parts)


# ---------------------------------------------------------------- konfigurace NUT

def installed(p):
    return sh("dpkg-query", "-W", "-f=${Status}", p)[1] == "install ok installed"


def ensure_pkgs(pkgs):
    """Programy NUT se instalují až při zapnutí UPS (NAS bez UPS je nepotřebuje)."""
    missing = [p for p in pkgs if not installed(p)]
    if not missing:
        return ""
    if os.environ.get("ARCHA_NO_INSTALL"):        # z postinst (uvnitř dpkg) se nic nedoinstalovává
        return "chybí programy pro UPS: " + ", ".join(missing)
    env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
    opts = ["-y", "--no-install-recommends", "-o", "DPkg::Lock::Timeout=300", "-o", "Dpkg::Options::=--force-confold"]
    for attempt in (0, 1):
        if attempt:
            end = time.time() + 600                # zámek seznamů (/var/lib/apt/lists/lock) DPkg::Lock::Timeout nehlídá
            while (u := subprocess.run(["apt-get", "-o", "DPkg::Lock::Timeout=300", "update"], capture_output=True,
                                       text=True, env=env, timeout=300)).returncode and "lists/lock" in u.stderr \
                    and time.time() < end:
                time.sleep(10)
        p = subprocess.run(["apt-get", *opts, "install", *missing], capture_output=True, text=True, env=env, timeout=240)
        if p.returncode == 0:
            return ""
    return "nepodařilo se nainstalovat programy pro UPS (" + ", ".join(missing) + ") – je NAS připojený k internetu? " \
        + (p.stderr or p.stdout).strip()[-200:]

def nut_write(name, text, mode=0o640):
    path = f"{NUT}/{name}"
    tmp = path + ".archa-tmp"
    with open(tmp, "w") as f:
        f.write("# Spravuje Holbox NAS (stránka UPS) – ruční změny se přepíšou.\n" + text)
    try:
        import grp
        os.chown(tmp, 0, grp.getgrnam("nut").gr_gid)
    except (KeyError, OSError):
        pass
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def secret():
    s = ""
    try:
        s = open(SECRET).read().strip()
    except OSError:
        pass
    if not re.fullmatch(r"[A-Za-z0-9]{24,64}", s or ""):
        s = secrets.token_hex(16)
        os.makedirs(os.path.dirname(SECRET), exist_ok=True)
        with open(SECRET, "w") as f:
            f.write(s + "\n")
        os.chmod(SECRET, 0o600)
    return s


def ups_section(c):
    m, lines = c["mode"], [f"[{UPS}]"]
    if m == "usb":
        u = c["usb"]
        lines += [f"  driver = {u['driver']}", "  port = auto"]
        if u.get("vid"):
            lines += [f"  vendorid = {u['vid']}", f"  productid = {u['pid']}"]
        lines.append(f'  desc = "{u.get("name") or "UPS"}"')
        if u["driver"] == "usbhid-ups":
            lines.append("  pollinterval = 5")
    elif m == "snmp":
        s = c["snmp"]
        lines += ["  driver = snmp-ups", f"  port = {s['host']}", f"  community = {s.get('community') or 'public'}",
                  "  snmp_version = v1", "  pollfreq = 15", '  desc = "UPS (network card)"']
    elif m == "test":
        lines += ["  driver = dummy-ups", "  port = archa-test.dev", '  desc = "Test UPS (simulation)"']
    low = int(c.get("charge_low") or 0)
    if low:                                        # vlastní hranice slabé baterie místo hodnoty z UPS
        lines += ["  ignorelb", f"  override.battery.charge.low = {low}"]
    return "\n".join(lines) + "\n"


TMPF_COMMON = "/usr/lib/tmpfiles.d/nut-common-tmpfiles.conf"
TMPF_DROPIN = "/etc/systemd/system/nut-monitor.service.d/holbox-tmpfiles.conf"


def tmpfiles_fix():
    """Služba nut-monitor v Debianu před startem čte nut-common-tmpfiles.conf z balíku nut-server. Při vzdálené UPS
    je nainstalovaný jen nut-client → při každém startu chyba v logu. Pak stačí vlastní soubor nut-clientu (/run/nut)."""
    want = not os.path.exists(TMPF_COMMON)
    have = os.path.exists(TMPF_DROPIN)
    if want and not have:
        os.makedirs(os.path.dirname(TMPF_DROPIN), exist_ok=True)
        with open(TMPF_DROPIN, "w") as f:
            f.write("# Holbox NAS – jen nut-client (vzdálená UPS): soubor nut-common-tmpfiles.conf z nut-server tu není\n"
                    "[Service]\nExecStartPre=\nExecStartPre=-/usr/bin/systemd-tmpfiles --create /usr/lib/tmpfiles.d/nut-client.conf\n")
    elif have and not want:
        os.remove(TMPF_DROPIN)
    if want != have:
        sh("systemctl", "daemon-reload", timeout=60)


def apply():
    """Sestaví konfiguraci NUT podle config.json a nastartuje služby. Výstup JSON {ok, error?}."""
    try:
        c = conf(strict=True)
    except Bad as e:
        return {"ok": False, "error": str(e)}
    on, m = bool(c.get("enabled")), c.get("mode")
    stop = ["nut-monitor", "nut-server", "nut-driver.target", "nut-driver-enumerator.path", "nut-driver-enumerator"]
    if not on:
        sh("systemctl", "stop", f"{TIMER_UNIT}.timer", timeout=30)    # plánované vypnutí jen při vypnutí hlídání UPS
        if not os.path.isdir(NUT):                 # NUT nikdy nebyl nainstalovaný
            return {"ok": True}
        nut_write("nut.conf", "MODE=none\n", 0o644)
        sh("systemctl", "disable", "--now", *stop, timeout=120)
        sh("systemctl", "stop", "nut-driver@*", timeout=60)
        if os.path.exists(UDEV_RULE):
            os.remove(UDEV_RULE)
        save(STATE, {})
        return {"ok": True}

    local = m in ("usb", "snmp", "test")
    err = ensure_pkgs(["nut-client"] + (["nut-server"] if local else []) + (["nut-snmp"] if m == "snmp" else []))
    if err:
        return {"ok": False, "error": err}
    tmpfiles_fix()
    share = bool((c.get("share") or {}).get("enabled")) and local
    kill = bool(c.get("killpower", True)) and local
    pw = secret()
    nut_write("nut.conf", ("MODE=netserver\n" if share else "MODE=standalone\n" if local else "MODE=netclient\n")
              + ('POWEROFF_WAIT="60s"\n' if kill else ""), 0o644)
    if local:
        if m == "test" and not os.path.exists(TEST_DEV):
            sim("ol", quiet=True)
        nut_write("ups.conf", "maxretry = 3\nretrydelay = 5\n\n" + ups_section(c))
        # 0.0.0.0 zahrnuje i 127.0.0.1 – obojí najednou nejde (druhá adresa už je obsazená)
        nut_write("upsd.conf", ("LISTEN 0.0.0.0 3493\n" if share else "LISTEN 127.0.0.1 3493\n") + "LISTEN ::1 3493\n")
        users = (f"[archa]\n  password = {pw}\n  upsmon primary\n"
                 "  instcmds = test.battery.start.quick test.battery.stop beeper.enable beeper.disable beeper.mute\n")
        if share:
            users += f"\n[monuser]\n  password = {c['share']['password']}\n  upsmon secondary\n"
        nut_write("upsd.users", users)
        monitor = f"MONITOR {UPS}@localhost 1 archa {pw} primary"
    else:
        r = c["remote"]
        monitor = f"MONITOR {target(c)} 1 {r['user']} {r['password']} secondary"
    flags = "".join(f"NOTIFYFLAG {t} SYSLOG+EXEC\n" for t in
                    ("ONLINE", "ONBATT", "LOWBATT", "FSD", "COMMOK", "COMMBAD", "SHUTDOWN", "REPLBATT", "NOCOMM"))
    nut_write("upsmon.conf", f"RUN_AS_USER root\n{monitor}\nMINSUPPLIES 1\n"
              f'SHUTDOWNCMD "{PY} shutdown"\nNOTIFYCMD "{PY} notify"\n{flags}'
              "POLLFREQ 5\nPOLLFREQALERT 5\nHOSTSYNC 15\nDEADTIME 25\nFINALDELAY 5\n"
              "RBWARNTIME 43200\nNOCOMMWARNTIME 300\n" + ('POWERDOWNFLAG "/etc/killpower"\n' if kill else ""))
    if m == "usb" and c["usb"].get("vid"):        # přístup ovladače (uživatel nut) i k UPS, které NUT nezná
        u = c["usb"]
        with open(UDEV_RULE, "w") as f:
            f.write(f'# Holbox NAS – UPS na USB\nACTION=="add|change", SUBSYSTEM=="usb", ATTR{{idVendor}}=="{u["vid"]}", '
                    f'ATTR{{idProduct}}=="{u["pid"]}", MODE="0660", GROUP="nut"\n')
        sh("udevadm", "control", "--reload")
        sh("udevadm", "trigger", "--subsystem-match=usb", "--action=add")
        sh("udevadm", "settle", timeout=30)
    elif os.path.exists(UDEV_RULE):
        os.remove(UDEV_RULE)

    sh("systemctl", "stop", "nut-monitor", timeout=60)
    if local:
        sh("systemctl", "stop", "nut-server", "nut-driver.target", "nut-driver@*", timeout=90)
        sh("systemctl", "enable", "nut-driver-enumerator.path", "nut-server", "nut-monitor", timeout=60)
        sh("upsdrvsvcctl", "resync", timeout=60)
        rc, out, err = sh("systemctl", "restart", f"nut-driver@{UPS}", timeout=90)
        if rc:
            jl = sh("journalctl", "-u", f"nut-driver@{UPS}", "-n", "12", "--no-pager", "-o", "cat")[1]
            return {"ok": False, "error": driver_hint(m, jl or err)}
        sh("systemctl", "restart", "nut-server", timeout=60)
    else:
        sh("systemctl", "disable", "--now", "nut-server", "nut-driver.target", "nut-driver-enumerator.path", timeout=90)
        sh("systemctl", "stop", "nut-driver@*", timeout=60)
        sh("systemctl", "enable", "nut-monitor", timeout=60)
    rc, _, err = sh("systemctl", "restart", "nut-monitor", timeout=60)
    if rc:
        return {"ok": False, "error": "hlídač UPS (upsmon) se nespustil: " + err.strip()[-200:]}
    for _ in range(10):                            # počkat na první údaje z UPS
        if status(c).get("ups.status", "WAIT") != "WAIT":
            break
        time.sleep(1)
    v = status(c)
    if v.get("ups.status", "WAIT") == "WAIT":
        return {"ok": False, "error": "UPS zatím neposlala žádné údaje – zkontroluj připojení"
                + (" (adresu, název UPS, jméno a heslo)" if m == "remote" else "")}
    return {"ok": True}


def driver_hint(m, log):
    low = log.lower()
    if "permission" in low or "access denied" in low:
        why = "ovladač nemá přístup k USB zařízení"
    elif "no matching" in low or "no appropriate hid device" in low or "device not found" in low or "unable to find" in low:
        why = "UPS na USB nebyla nalezena – je připojený datový USB kabel?"
    elif m == "snmp" and ("timeout" in low or "no response" in low or "unknown host" in low):
        why = "síťová karta UPS neodpovídá – zkontroluj adresu a komunitu SNMP (bývá public)"
    else:
        why = "ovladač UPS se nespustil"
    tail = " | ".join(l for l in log.strip().splitlines()[-3:] if l.strip())
    return why + (f" ({tail[-300:]})" if tail else "")


# ---------------------------------------------------------------- události (upsmon NOTIFYCMD)

COMM_GRACE = 240                                   # s bez spojení, než se varuje (a NOCOMM po startu se nehlásí)


def boot_time():
    try:
        with open("/proc/uptime") as f:
            return int(time.time() - float(f.read().split()[0]))
    except (OSError, ValueError, IndexError):
        return 0


def notify(msg):
    typ, c, st = os.environ.get("NOTIFYTYPE", ""), conf(), load(STATE, {})
    v = status(c)
    now = int(time.time())
    if typ == "ONBATT":
        st["onbatt"] = now
        mins = int(c.get("minutes") or 0)
        when = ""
        if mins and c.get("enabled"):
            sh("systemctl", "stop", f"{TIMER_UNIT}.timer")
            sh("systemd-run", f"--unit={TIMER_UNIT}", "--collect", "--quiet", f"--on-active={mins * 60}",
               "/usr/bin/python3", f"{APP}/ups.py", "timer")
            st["shutdown_at"] = now + mins * 60
            when = f" Když se do {mins} min nevrátí, NAS se řádně vypne."
        else:
            when = " NAS se vypne, až UPS ohlásí slabou baterii."
        save(STATE, st)
        event("bad", "Výpadek proudu – NAS běží na baterii UPS", (bat_text(v).capitalize() + "." if bat_text(v) else "") + when)
    elif typ == "ONLINE":
        sh("systemctl", "stop", f"{TIMER_UNIT}.timer")
        since = st.pop("onbatt", None)
        st.pop("shutdown_at", None)
        st.pop("planned", None)
        save(STATE, st)
        if since:
            d = max(1, now - since)
            event("ok", "Proud obnoven – UPS opět na síti",
                  f"Na baterii {d // 60} min {d % 60} s." + (f" {bat_text(v).capitalize()}." if bat_text(v) else ""))
    elif typ == "LOWBATT":
        event("bad", "Baterie UPS je téměř vybitá", "NAS se řádně vypne.")
    elif typ == "FSD":
        event("bad", "UPS nařídila vypnutí", "NAS se řádně vypne." if c.get("mode") != "remote" else
              "Vypnutí nařídil server UPS – NAS se řádně vypne.")
    elif typ == "COMMBAD":                          # krátký výpadek (restart serveru UPS, přepojení kabelu) – zatím jen poznamenat
        if not st.get("commlost"):
            st["commlost"] = now
            save(STATE, st)
    elif typ == "NOCOMM":                           # spojení nejde obnovit NOCOMMWARNTIME (5 min) – teprve teď upozornit
        # Po startu NUT hlásí „UPS nedostupná“ hned, dřív než naběhne síť / ovladač → bez varování, dokud
        # spojení nechybí aspoň COMM_GRACE s (počítáno nejdřív od startu systému). Trvá-li výpadek dál,
        # upsmon NOCOMM opakuje každých NOCOMMWARNTIME a varování pak odejde.
        lost = max(int(st.get("commlost") or now), boot_time())
        if not st.get("commlost"):
            st["commlost"] = now
            save(STATE, st)
        if now - lost < COMM_GRACE:
            return
        if not st.get("commbad"):
            st["commbad"] = now
            save(STATE, st)
            event("warn", "Ztraceno spojení s UPS",
                  "NAS teď nepozná výpadek proudu. Zkontroluj USB kabel / síť." if c.get("mode") != "remote"
                  else "NAS teď nepozná výpadek proudu. Zkontroluj, že server UPS běží a je dostupný.")
    elif typ == "COMMOK":
        warned = st.pop("commbad", None)
        if st.pop("commlost", None) is not None or warned:
            save(STATE, st)
        if warned:                                  # „obnoveno“ jen když předtím přišlo varování
            event("ok", "Spojení s UPS obnoveno")
    elif typ == "REPLBATT":
        if now - int(st.get("replbatt", 0)) > 7 * 86400:
            st["replbatt"] = now
            save(STATE, st)
            event("warn", "Baterie UPS je opotřebovaná – vyměň ji",
                  "UPS hlásí, že baterie už neudrží potřebný výkon. Při výpadku proudu by NAS nemusel stihnout řádně vypnout.")


def timer():
    """Uplynula nastavená doba na baterii."""
    c = conf()
    v = status(c)
    if "OB" not in v.get("ups.status", "").split():
        return                                     # proud se mezitím vrátil (ONLINE timer zrušil, ale pro jistotu)
    if c.get("mode") == "remote":
        shutdown(planned=True)                     # jen klient – výstup UPS neřídíme
    else:
        st = load(STATE, {})
        st["planned"] = int(time.time())           # SHUTDOWNCMD pak pozná plánované vypnutí (ne slabou baterii)
        save(STATE, st)
        sh("upsmon", "-c", "fsd")                  # primární: FSD i klientům, pak SHUTDOWNCMD + vypnutí výstupu UPS


VM_FAST = "/run/archa-nas-vm/stop-timeout"     # vm.py stop: kratší limit řádného vypnutí VM (kritický stav)
VM_FAST_SECS = 40                              # + až ~13 s agent/ACPI ve vm.py → VM nejpozději do ~55 s


def shutdown(planned=False):
    """Řízené vypnutí kvůli výpadku proudu: upozornit, vypnout virtuální stroje, vypnout NAS.
    Kritický stav (slabá baterie, FSD od UPS/serveru UPS) = UPS má rezervu typicky 2–3 min a upsmon už čekal
    HOSTSYNC → bez čekání, VM s kratším limitem (pak natvrdo), poweroff do ~60 s. Plánované vypnutí po N minutách
    na baterii (timer) má času dost → VM se vypínají běžně (až 120 s)."""
    st = load(STATE, {})
    v = status()
    planned = planned or (time.time() - int(st.get("planned") or 0) < 300
                          and "LB" not in v.get("ups.status", "").split())
    save(FLAG_DOWN, {"t": int(time.time()), "since": st.get("onbatt"), "bat": bat_text(v)})
    event("bad", "NAS se vypíná kvůli výpadku proudu",
          (bat_text(v).capitalize() + ". " if bat_text(v) else "") + "Po návratu proudu se zapne sám, je-li v BIOSu "
          "nastavené zapnutí po obnovení napájení.")
    units = [u.split()[0] for u in sh("systemctl", "list-units", "--plain", "--no-legend", "archa-vm@*")[1].splitlines() if u.strip()]
    if planned:
        time.sleep(10)                             # web stihne upozornění převzít a odeslat
    elif not units:
        time.sleep(3)                              # kritický stav: jen krátce (s VM má web čas během jejich vypínání)
    if units:
        if not planned:
            try:
                os.makedirs(os.path.dirname(VM_FAST), exist_ok=True)
                with open(VM_FAST, "w") as f:
                    f.write(str(VM_FAST_SECS))
            except OSError:
                pass
        sh("systemctl", "stop", *units, timeout=170 if planned else VM_FAST_SECS + 25)
    if conf().get("mode") == "test":               # zkušební UPS: po startu „proud zpět“, jinak by se vypínal dokola
        sim("ol", quiet=True)
    sh("systemctl", "poweroff")


def boot():
    f = load(FLAG_DOWN, None)
    if not f:
        return
    try:
        os.remove(FLAG_DOWN)
    except FileNotFoundError:                      # souběžné volání už upozornění vydalo
        return
    t = time.strftime("%d.%m. %H:%M", time.localtime(f.get("t", 0)))
    event("info", "NAS znovu běží po výpadku proudu", f"Vypnut kvůli výpadku proudu {t}" + (f" ({f['bat']})" if f.get("bat") else "") + ".")


# ---------------------------------------------------------------- zkušební UPS (dummy-ups)

def sim(state, quiet=False):
    vals = {"ol": ("OL", 100, 2400), "ob": ("OB DISCHRG", 86, 1500), "lb": ("OB DISCHRG LB", 12, 120)}[state]
    with open(TEST_DEV + ".tmp", "w") as f:
        f.write(f"device.mfr: Holbox\ndevice.model: Test UPS 1000\ndevice.type: ups\nups.mfr: Holbox\n"
                f"ups.model: Test UPS 1000\nups.status: {vals[0]}\nbattery.charge: {vals[1]}\n"
                f"battery.charge.low: 20\nbattery.runtime: {vals[2]}\nbattery.runtime.low: 180\nups.load: 23\n"
                f"ups.realpower.nominal: 600\ninput.voltage: {0 if 'OB' in vals[0] else 231}\noutput.voltage: 230\n"
                f"ups.beeper.status: enabled\n")
    os.chmod(TEST_DEV + ".tmp", 0o644)
    os.replace(TEST_DEV + ".tmp", TEST_DEV)
    if not quiet:
        print(json.dumps({"ok": True}))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "apply":
        print(json.dumps(apply(), ensure_ascii=False))
    elif cmd == "notify":
        notify(" ".join(sys.argv[2:]))
    elif cmd == "timer":
        timer()
    elif cmd == "shutdown":
        shutdown()
    elif cmd == "boot":
        boot()
    elif cmd == "sim" and len(sys.argv) > 2 and sys.argv[2] in ("ol", "ob", "lb"):
        sim(sys.argv[2])
    else:
        sys.exit(__doc__)
