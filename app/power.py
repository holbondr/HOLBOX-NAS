#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – plán zapnutí a vypnutí. Běží jako root (pomocník, systemd).
  power.py info           – JSON: nastavení, co deska umí (budík RTC), příští vypnutí/zapnutí, výsledek zkoušky
  power.py set            – nové nastavení (JSON na stdin, ověří se) → uloží a použije
  power.py apply          – podle nastavení vytvoří časovač vypnutí a nastaví budík zapnutí
  power.py shutdown [n]   – plánované vypnutí (časovač); běží-li záloha/aktualizace, odloží o 10 min (nejvýš 2 h)
  power.py test           – zkouška: budík za 3 minuty, NAS se vypne a má se sám zapnout
  power.py boot           – po startu: vyhodnotí zkoušku / zapnutí podle plánu, nastaví další budík
  power.py stop           – při každém vypnutí/restartu (ExecStop): budík na příští plánované zapnutí
  power.py scrubcheck     – 30 min po startu (plán zapnutý): zmeškaná měsíční kontrola dat (pool > 35 dní bez kontroly)
Zapnutí = budík hodin RTC na desce (rtcwake). Jestli deska naběhne z úplného vypnutí, rozhoduje BIOS
(„Auto Power On“, „Wake on RTC“, vypnutý úsporný režim ErP/Deep Sleep) – proto zkouška.
"""
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta

CONF = "/var/lib/archa-nas/power.json"          # nastavení (zapisuje root, web čte)
STATE = "/var/lib/archa-nas/power-state.json"   # zkouška, poslední vypnutí, nastavený budík
EVENTS_IN = "/var/lib/archa-nas/events-in.jsonl"
UNIT = "archa-power-off"                         # časovač plánovaného vypnutí (/etc/systemd/system)
UNIT_DIR = "/etc/systemd/system"
RETRY_UNIT = "archa-power-retry"
APP = os.path.dirname(os.path.abspath(__file__))
TEST_SECS = 180                                  # zkouška: budík za 3 minuty
MAX_RULES = 14
MIN_OFF = 10                                     # nejkratší vypnutí podle plánu (minuty)
POSTPONE_MAX = 12                                # 12 × 10 min = nejvýš 2 h odkladu
DAY_SD = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
DAYS_CS = ["po", "út", "st", "čt", "pá", "so", "ne"]
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d\Z")
DEFAULT = {"enabled": False, "rules": []}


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
        json.dump(data, f, ensure_ascii=False)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def event(level, title, text=""):
    try:
        with open(EVENTS_IN, "a") as f:
            f.write(json.dumps({"src": "power", "level": level, "title": title, "text": text, "t": int(time.time())},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass


def conf():
    c = dict(DEFAULT)
    c.update(load(CONF, {}))
    return c


def validate(d):
    """Nastavení z webu → čisté nastavení, nebo ValueError s českou hláškou."""
    rules = d.get("rules")
    if not isinstance(rules, list) or len(rules) > MAX_RULES:
        raise ValueError(f"nejvýš {MAX_RULES} položek plánu")
    out = []
    for r in rules:
        if not isinstance(r, dict) or r.get("act") not in ("on", "off"):
            raise ValueError("neznámá položka plánu")
        t = str(r.get("time", ""))
        if not TIME_RE.match(t):
            raise ValueError("čas ve tvaru HH:MM")
        days = r.get("days")
        if not isinstance(days, list) or not days or not all(isinstance(x, int) and 0 <= x <= 6 for x in days):
            raise ValueError("u každé položky vyber aspoň jeden den")
        out.append({"act": r["act"], "time": t, "days": sorted(set(days))})
    enabled = bool(d.get("enabled"))
    if enabled and not any(r["act"] == "off" for r in out):
        raise ValueError("přidej aspoň jedno vypnutí")
    if enabled:                                   # budík moc brzy po vypnutí by NAS prospal (vypínání trvá) a zůstal vypnutý do dalšího dne
        week = lambda act: [d * 1440 + int(r["time"][:2]) * 60 + int(r["time"][3:]) for r in out if r["act"] == act for d in r["days"]]
        if any((on - off) % 10080 < MIN_OFF for off in week("off") for on in week("on")):
            raise ValueError(f"mezi vypnutím a zapnutím nech aspoň {MIN_OFF} minut")
    out.sort(key=lambda r: (r["act"] != "off", r["time"]))
    return {"enabled": enabled, "rules": out}


def next_time(c, act, after=None):
    """Nejbližší čas akce (vypnutí / zapnutí) po `after` – epoch, nebo None."""
    if not c.get("enabled"):
        return None
    rules = [r for r in c.get("rules", []) if r.get("act") == act]
    if not rules:
        return None
    base = datetime.fromtimestamp(after if after is not None else time.time())
    best = None
    for day in range(0, 9):
        d = base + timedelta(days=day)
        for r in rules:
            if d.weekday() not in r["days"]:
                continue
            h, m = map(int, r["time"].split(":"))
            cand = d.replace(hour=h, minute=m, second=0, microsecond=0)
            if cand > base and (best is None or cand < best):
                best = cand
        if best is not None:
            break
    return int(best.timestamp()) if best else None


# ------------------------------------------------------------------ co deska umí

def virt():
    rc, out, _ = sh("systemd-detect-virt", "--vm")
    v = out.strip()
    return v if rc == 0 and v and v != "none" else ""


def caps():
    rtc = os.path.exists("/sys/class/rtc/rtc0")
    name = ""
    try:
        name = open("/sys/class/rtc/rtc0/name").read().strip()
    except OSError:
        pass
    wake = rtc and os.path.exists("/sys/class/rtc/rtc0/wakealarm")
    alarm = False
    try:
        alarm = "alrm_time" in open("/proc/driver/rtc").read()
    except OSError:
        pass
    rtcwake = bool(sh("rtcwake", "--version")[0] == 0)
    return {"rtc": rtc, "rtc_name": name, "wakealarm": wake, "alarm": alarm or wake, "rtcwake": rtcwake,
            "virt": virt(), "can": bool(wake and rtcwake)}


def set_alarm(epoch):
    """Budík zapnutí (epoch), nebo zrušit (None). Hodiny RTC v UTC i místním čase řeší rtcwake (/etc/adjtime)."""
    if not caps()["can"]:
        return False
    if epoch is None:
        sh("rtcwake", "-m", "disable")
        return True
    rc, _, err = sh("rtcwake", "-m", "no", "-t", str(int(epoch)))
    return rc == 0


# ------------------------------------------------------------------ časovač vypnutí

def write_units(c):
    """systemd časovač s jedním OnCalendar na každé vypnutí. Persistent=false – zmeškané vypnutí se po startu nedohání."""
    offs = [r for r in c.get("rules", []) if r["act"] == "off"] if c.get("enabled") else []
    svc, tmr = f"{UNIT_DIR}/{UNIT}.service", f"{UNIT_DIR}/{UNIT}.timer"
    if not offs:
        sh("systemctl", "disable", "--now", f"{UNIT}.timer")
        for f in (svc, tmr):
            if os.path.exists(f):
                os.remove(f)
        sh("systemctl", "daemon-reload")
        return
    cal = "\n".join(f"OnCalendar={','.join(DAY_SD[d] for d in r['days'])} *-*-* {r['time']}:00" for r in offs)
    with open(svc, "w") as f:
        f.write("[Unit]\nDescription=Holbox NAS – plánované vypnutí\n\n[Service]\nType=oneshot\n"
                f"ExecStart=/usr/bin/python3 {APP}/power.py shutdown\n")
    with open(tmr, "w") as f:
        f.write(f"[Unit]\nDescription=Holbox NAS – plán vypnutí\n\n[Timer]\n{cal}\nPersistent=false\nAccuracySec=1s\n\n"
                "[Install]\nWantedBy=timers.target\n")
    sh("systemctl", "daemon-reload")
    sh("systemctl", "enable", f"{UNIT}.timer")
    sh("systemctl", "restart", f"{UNIT}.timer")


def apply():
    c = conf()
    write_units(c)
    st = load(STATE, {})
    if not test_pending(st):
        nxt = next_time(c, "on")
        if set_alarm(nxt):
            st["alarm"] = nxt
            save(STATE, st)
    return 0


# ------------------------------------------------------------------ vypnutí

def busy():
    """Proč teď nevypínat (None = lze). Záloha a aktualizace se nepřerušují."""
    def active(u):
        out = sh("systemctl", "list-units", "--all", "--plain", "--no-legend", "--full", u)[1].split()   # ne is-active (journal)
        return len(out) >= 3 and out[2] in ("active", "activating", "reloading")
    for u, why in (("archa-nas-update.service", "běží aktualizace"), ("apt-daily-upgrade.service", "běží automatické aktualizace"),
                   ("archa-nas-zfsbuild.service", "sestavuje se modul ZFS"), ("archa-nas-zfsretry.service", "sestavuje se modul ZFS"),
                   ("archa-nas-vol-restore.service", "obnovuje se disk ze zálohy"), ("archa-nas-hlidac-obnova.service", "obnovují se soubory po poplachu")):
        if active(u):
            return why
    if sh("systemctl", "list-units", "--state=active", "--no-legend", "archa-backup-*")[1].strip():
        return "běží záloha"
    for pid in os.listdir("/proc"):                # příjem zálohy od spárovaného Holboxu (zfs recv přes archa-prijem)
        try:
            a = open(f"/proc/{pid}/cmdline", "rb").read(512).split(b"\0") if pid.isdigit() else []
        except OSError:
            continue
        if len(a) > 2 and os.path.basename(a[0]) == b"zfs" and a[1] in (b"recv", b"receive"):
            return "přijímá se záloha z jiného Holboxu"
    return None


def fmt(epoch):
    d = datetime.fromtimestamp(epoch)
    return f"{DAYS_CS[d.weekday()]} {d.day}. {d.month}. v {d.strftime('%H:%M')}"


def poweroff_now(alarm):
    """Budík, pojistka pro start (stejně jako tlačítko ⏻) a vypnutí se zpožděním (web stihne odpovědět)."""
    if alarm is not None:
        set_alarm(alarm)
    sh("/usr/bin/python3", f"{APP}/kernelcheck.py", "prepare-reboot", timeout=600)
    sh("systemd-run", "--unit=archa-nas-power", "--collect", "--quiet", "--on-active=5", "/usr/bin/systemctl", "poweroff")


def cmd_shutdown(attempt=0):
    c = conf()
    if not c.get("enabled"):
        return 0
    why = busy()
    if why:
        if attempt < POSTPONE_MAX:
            if attempt == 0:
                event("info", "Plánované vypnutí odloženo", f"Právě {why} – NAS se vypne hned po dokončení (nejvýš za 2 hodiny).")
            sh("systemd-run", f"--unit={RETRY_UNIT}", "--collect", "--quiet", "--on-active=600",
               "/usr/bin/python3", f"{APP}/power.py", "shutdown", str(attempt + 1))
            return 0
        event("warn", "Plánované vypnutí se neprovedlo", f"Ani po 2 hodinách nebyl NAS volný ({why}). Vypne se příště podle plánu.")
        return 0
    nxt = next_time(c, "on", time.time() + 120)
    st = load(STATE, {})
    st.update(last_off=int(time.time()), alarm=nxt)
    st.pop("test", None)
    save(STATE, st)
    event("info", "NAS se vypíná podle plánu",
          f"Zapne se sám {fmt(nxt)}." if nxt and caps()["can"] else "Zapnutí v plánu není – zapni ho tlačítkem.")
    poweroff_now(nxt)
    return 0


def test_pending(st):
    t = st.get("test") or {}
    return t.get("result") == "pending"


def cmd_test():
    cp = caps()
    if cp["virt"]:
        print(json.dumps({"ok": False, "error": "NAS běží ve virtuálním stroji – zapnutí řídí hypervizor"}))
        return 1
    if not cp["can"]:
        print(json.dumps({"ok": False, "error": "tento počítač nemá budík pro zapnutí"}))
        return 1
    if busy():
        print(json.dumps({"ok": False, "error": f"teď nejde – {busy()}"}))
        return 1
    alarm = int(time.time()) + TEST_SECS
    st = load(STATE, {})
    st["test"] = {"t": int(time.time()), "alarm": alarm, "result": "pending"}
    st["alarm"] = alarm
    save(STATE, st)
    if not set_alarm(alarm):
        st["test"]["result"] = "error"
        save(STATE, st)
        print(json.dumps({"ok": False, "error": "budík se nepodařilo nastavit"}))
        return 1
    event("info", "Zkouška zapnutí: NAS se vypíná", "Za 3 minuty by se měl sám zapnout. Na NAS zatím nesahej.")
    poweroff_now(None)
    print(json.dumps({"ok": True, "alarm": alarm}))
    return 0


# ------------------------------------------------------------------ start / vypnutí systému

def boot_time():
    try:
        for line in open("/proc/stat"):
            if line.startswith("btime "):
                return int(line.split()[1])
    except OSError:
        pass
    return int(time.time())


def cmd_boot():
    st = load(STATE, {})
    bt = boot_time()
    t = st.get("test") or {}
    if t.get("result") == "pending":
        a = int(t.get("alarm") or 0)
        if a - 30 <= bt <= a + 300:
            t.update(result="ok", t_result=int(time.time()))
            event("ok", "Zkouška zapnutí: NAS se zapnul sám", "Deska umí NAS zapnout podle plánu. Plán zapnutí bude fungovat.")
        elif bt < a - 30:
            t.update(result="early", t_result=int(time.time()))
            event("info", "Zkouška zapnutí nedokončena", "NAS byl zapnutý dřív, než zazvonil budík. Zkus to znovu a NAS nech 3 minuty vypnutý.")
        else:
            t.update(result="fail", t_result=int(time.time()))
            event("warn", "Zkouška zapnutí: NAS se sám nezapnul",
                  "Deska budík ignorovala. V BIOSu zapni automatické zapnutí (Auto Power On, Wake on RTC, Resume by Alarm) "
                  "a vypni úsporný režim ErP / Deep Sleep. Pak zkoušku zopakuj.")
        st["test"] = t
    elif st.get("alarm") and abs(bt - int(st["alarm"])) <= 300:
        event("info", "NAS se zapnul podle plánu", "")
    st["last_boot"] = bt
    save(STATE, st)
    c = conf()
    nxt = next_time(c, "on")
    if set_alarm(nxt):
        st["alarm"] = nxt
        save(STATE, st)
    if c.get("enabled"):                                 # zmeškaná měsíční kontrola dat – za 30 min, ať nezdrží start
        sh("systemd-run", "--unit=archa-power-scrub", "--collect", "--quiet", "--on-active=1800",
           "/usr/bin/python3", os.path.abspath(__file__), "scrubcheck")
    return 0


SCRUB_CRON = "/etc/cron.d/zfsutils-linux"
SCRUB_DAYS = 35


def scrub_check():
    """Měsíční kontrola dat (cron 2. neděli v 0:24) se při plánovaném vypnutí přes noc nikdy nespustí – cron
    zmeškané úlohy nedohání. Po startu: pool, jehož poslední kontrola je starší než 35 dní, se zkontroluje teď."""
    try:
        if not any(re.match(r"^\s*[^#].*zfs-linux/scrub", l) for l in open(SCRUB_CRON)):
            return 0                                     # automatická kontrola vypnutá
    except OSError:
        return 0
    rc, out, _ = sh("zpool", "list", "-H", "-o", "name")
    for pool in out.split():
        if pool in ("rpool", "bpool"):
            continue
        st = sh("zpool", "status", pool)[1]
        if re.search(r"(scrub|resilver) in progress", st):
            continue
        last = None
        m = re.search(r"scrub repaired.* on \w{3} (\w{3}) +(\d+) (\d\d:\d\d:\d\d) (\d{4})", st)
        if m:
            try:
                last = time.mktime(time.strptime(" ".join(m.groups()), "%b %d %H:%M:%S %Y"))
            except ValueError:
                continue
        else:                                            # ještě nikdy – počítá se od vzniku poolu
            c = sh("zfs", "get", "-Hp", "-o", "value", "creation", pool)[1].strip()
            last = int(c) if c.isdigit() else None
        if last and time.time() - last > SCRUB_DAYS * 86400:
            if sh("zpool", "scrub", pool)[0] == 0:
                event("info", f"Kontrola dat {pool} spuštěna po zapnutí",
                      "Plánovaná měsíční kontrola připadla na dobu, kdy byl NAS vypnutý – proběhne teď.")
    return 0


def cmd_stop():
    """Při vypnutí i restartu: budík na příští plánované zapnutí (ne při zkoušce – ta má vlastní)."""
    st = load(STATE, {})
    if test_pending(st):
        return 0
    nxt = next_time(conf(), "on", time.time() + 60)
    if set_alarm(nxt):
        st["alarm"] = nxt
        save(STATE, st)
    return 0


def info():
    c = conf()
    st = load(STATE, {})
    return {"conf": c, "caps": caps(), "next_off": next_time(c, "off"), "next_on": next_time(c, "on"),
            "test": st.get("test"), "last_off": st.get("last_off"), "alarm": st.get("alarm")}


def main(a):
    if os.geteuid() != 0:
        print("spusť jako root")
        return 2
    cmd = a[0] if a else ""
    if cmd == "info":
        print(json.dumps(info(), ensure_ascii=False))
        return 0
    if cmd == "set":
        try:
            c = validate(json.load(sys.stdin))
        except (ValueError, json.JSONDecodeError) as e:
            print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
            return 1
        save(CONF, c)
        apply()
        print(json.dumps({"ok": True}))
        return 0
    if cmd == "apply":
        return apply()
    if cmd == "shutdown":
        return cmd_shutdown(int(a[1]) if len(a) > 1 and a[1].isdigit() else 0)
    if cmd == "test":
        return cmd_test()
    if cmd == "boot":
        return cmd_boot()
    if cmd == "stop":
        return cmd_stop()
    if cmd == "scrubcheck":
        return scrub_check()
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
