# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – web: UPS, restart/vypnutí, údržba, uspávání disků, plán zapnutí."""
import json
import os
import re
import shutil
import socket
import time
from flask import jsonify, request
from archaweb.core import (APP_DIR, CONF, CmdError, app, config, load_json, login_required, need, priv, run,
    save_json, sh)


# ---------------------------------------------------------------- UPS (NUT)
# Konfiguraci NUT skládá root (ups.py přes pomocníka) z config.json["ups"]; stav čte web sám přes upsc.

UPS_STATE = "/var/lib/archa-nas/ups.json"
UPS_TEST = "/var/lib/archa-nas/test-ups"            # existuje → režim „zkušební UPS“ (simulace výpadku); vytváří jen root
UPS_DEFAULT = {"enabled": False, "mode": "usb", "usb": {}, "snmp": {"host": "", "community": "public"},
               "remote": {"host": "", "port": 3493, "name": "ups", "user": "monuser", "password": ""},
               "minutes": 3, "charge_low": 0, "killpower": True, "share": {"enabled": False, "password": "secret"}}
# výrobci UPS na USB → ovladač NUT (usbhid-ups = standardní USB HID „Power Device“; Megatec/Voltronic = nutdrv_qx)
UPS_VENDORS = {"0463": ("Eaton", "usbhid-ups"), "051d": ("APC", "usbhid-ups"), "0764": ("CyberPower", "usbhid-ups"),
               "09ae": ("Tripp Lite", "usbhid-ups"), "0d9f": ("Powercom", "usbhid-ups"), "06da": ("Phoenixtec", "usbhid-ups"),
               "075d": ("Idowell", "usbhid-ups"), "10af": ("Liebert", "usbhid-ups"), "2e66": ("Salicru", "usbhid-ups"),
               "0665": ("Megatec / Voltronic", "nutdrv_qx"), "0001": ("Megatec / Voltronic", "nutdrv_qx"),
               "ffff": ("Megatec / Voltronic", "nutdrv_qx"), "05b8": ("Agiler", "nutdrv_qx"), "0925": ("Richcomm", "richcomm_usb")}
_ups_cache = {"t": 0, "key": "", "v": None}


def ups_conf():
    c = config().get("ups") or {}
    out = json.loads(json.dumps(UPS_DEFAULT))
    for k, v in c.items():
        if isinstance(out.get(k), dict) and isinstance(v, dict):
            out[k].update(v)
        else:
            out[k] = v
    return out


def ups_usb():
    """UPS připojené na USB (ze /sys – bez roota): známí výrobci, nebo zařízení s „UPS“ v názvu."""
    found = []
    base = "/sys/bus/usb/devices"
    try:
        names = os.listdir(base)
    except OSError:
        return found
    for n in sorted(names):
        d = os.path.join(base, n)
        rd = lambda f: (open(os.path.join(d, f)).read().strip() if os.path.exists(os.path.join(d, f)) else "")
        try:
            vid, pid = rd("idVendor").lower(), rd("idProduct").lower()
            mfr, prod = rd("manufacturer"), rd("product")
        except OSError:
            continue
        if not vid:
            continue
        known = UPS_VENDORS.get(vid)
        if not known and not re.search(r"\bups\b|ups$|^ups|ellipse|back-?ups|smart-?ups", f"{mfr} {prod}", re.I):
            continue
        if vid == "0001" and pid != "0000" or vid == "ffff" and pid != "0000":
            continue
        name = " ".join(x for x in (mfr or (known or ("", ""))[0], prod) if x) or f"USB {vid}:{pid}"
        found.append({"vid": vid, "pid": pid, "name": re.sub(r"[^\w .,()+/-]", "", name)[:60],
                      "brand": (known or ("", ""))[0], "driver": (known or ("", "usbhid-ups"))[1]})
    return found


def ups_target(c):
    if c.get("mode") == "remote":
        r = c.get("remote") or {}
        return f"{r.get('name') or 'ups'}@{r.get('host')}:{int(r.get('port') or 3493)}"
    return "ups@localhost"


def ups_status(c=None, fresh=False):
    """Údaje z UPS (upsc) → srozumitelný stav. Výsledek se drží 4 s (Přehled se obnovuje každé 2 s)."""
    c = c or ups_conf()
    if not c.get("enabled"):
        return None
    key = ups_target(c)
    if not fresh and _ups_cache["key"] == key and time.time() - _ups_cache["t"] < 4:
        return _ups_cache["v"]
    v = {}
    if shutil.which("upsc"):
        rc, out, _ = sh(["upsc", key], timeout=6)
        if rc == 0:
            for line in out.splitlines():
                k, _, val = line.partition(": ")
                v[k.strip()] = val.strip()

    def num(k):
        try:
            return float(v[k])
        except (KeyError, ValueError):
            return None
    flags = [f for f in v.get("ups.status", "").split() if f != "WAIT"]
    state = "nocomm" if not flags else "lb" if "LB" in flags or "FSD" in flags else "ob" if "OB" in flags else "ol"
    st = load_json(UPS_STATE, {})
    r = {"state": state, "flags": flags, "charge": num("battery.charge"), "runtime": num("battery.runtime"),
         "load": num("ups.load"), "in_v": num("input.voltage"), "out_v": num("output.voltage"),
         "power": num("ups.realpower.nominal"), "charge_low": num("battery.charge.low"),
         "model": " ".join(x for x in (v.get("device.mfr") or v.get("ups.mfr"), v.get("device.model") or v.get("ups.model")) if x).strip(),
         "serial": v.get("device.serial") or v.get("ups.serial") or "", "battery_date": v.get("battery.date") or v.get("battery.mfr.date") or "",
         "beeper": v.get("ups.beeper.status") or "", "test": v.get("ups.test.result") or "",
         "replace": "RB" in flags, "charging": "CHRG" in flags, "bypass": "BYPASS" in flags, "overload": "OVER" in flags,
         "onbatt_since": st.get("onbatt"), "shutdown_at": st.get("shutdown_at")}
    _ups_cache.update(t=time.time(), key=key, v=r)
    return r


def ups_public(c):
    """Nastavení pro web bez hesel."""
    out = json.loads(json.dumps(c))
    out["remote"]["has_password"] = bool(out["remote"].pop("password", ""))
    return out


@app.get("/api/ups")
@login_required
def api_ups():
    c = ups_conf()
    clients = []
    if c.get("enabled") and c.get("share", {}).get("enabled") and c.get("mode") != "remote" and shutil.which("upsc"):
        rc, out, _ = sh(["upsc", "-c", "ups@localhost"], timeout=6)
        clients = [x.strip() for x in out.splitlines() if x.strip() and x.strip() not in ("127.0.0.1", "::1")] if rc == 0 else []
    cmds = []
    if c.get("enabled") and c.get("mode") != "remote" and shutil.which("upscmd"):
        rc, out, _ = sh(["upscmd", "-l", "ups@localhost"], timeout=6)
        cmds = [l.split(" - ")[0].strip() for l in out.splitlines() if " - " in l] if rc == 0 else []
    ip = run("hostname", "-I", check=False).split()
    return jsonify({"conf": ups_public(c), "status": ups_status(c, fresh=True), "usb": ups_usb(), "cmds": cmds,
                    "installed": bool(shutil.which("upsc")), "test": os.path.exists(UPS_TEST),
                    "clients": clients, "ip": ip[0] if ip else "", "host": socket.gethostname()})


def ups_int(v, lo, hi, msg):
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise CmdError(msg)
    need(lo <= n <= hi, msg)
    return n


@app.post("/api/ups")
@login_required
def api_ups_save():
    d = request.get_json() or {}
    old = ups_conf()
    c = json.loads(json.dumps(old))
    c["enabled"] = bool(d.get("enabled"))
    if c["enabled"] or "mode" in d:
        mode = d.get("mode", old.get("mode"))
        need(mode in ("usb", "snmp", "remote") or (mode == "test" and os.path.exists(UPS_TEST)), "vyber, jak je UPS připojená")
        c["mode"] = mode
        c["minutes"] = ups_int(d.get("minutes", old["minutes"]), 0, 120, "doba na baterii: 0–120 minut")
        c["charge_low"] = ups_int(d.get("charge_low", old["charge_low"]) or 0, 0, 90, "hranice baterie: 5–90 %")
        need(c["charge_low"] == 0 or c["charge_low"] >= 5, "hranice baterie: 5–90 %")
        c["killpower"] = bool(d.get("killpower", old["killpower"]))
        if mode == "usb":
            u = d.get("usb") or {}
            if c["enabled"]:
                devs = ups_usb()
                pick = next((x for x in devs if x["vid"] == str(u.get("vid", "")).lower() and x["pid"] == str(u.get("pid", "")).lower()), None)
                if not pick and not u.get("vid") and len(devs) == 1:
                    pick = devs[0]
                need(pick or not devs, "vybraná UPS už není připojená")
                need(pick or u.get("vid") or old["usb"].get("vid") or devs, "na USB není připojená žádná UPS – připoj ji datovým USB kabelem")
                if pick:
                    drv = u.get("driver") if u.get("driver") in ("usbhid-ups", "nutdrv_qx", "blazer_usb", "tripplite_usb", "bcmxcp_usb", "riello_usb", "richcomm_usb") else pick["driver"]
                    c["usb"] = {"vid": pick["vid"], "pid": pick["pid"], "name": pick["name"], "driver": drv}
        elif mode == "snmp":
            s = d.get("snmp") or {}
            c["snmp"] = {"host": str(s.get("host", "")).strip(), "community": str(s.get("community") or "public").strip()}
        elif mode == "remote":
            r = d.get("remote") or {}
            pw = str(r.get("password", ""))
            c["remote"] = {"host": str(r.get("host", "")).strip(), "port": ups_int(r.get("port") or 3493, 1, 65535, "port 1–65535"),
                           "name": str(r.get("name") or "ups").strip(), "user": str(r.get("user", "")).strip(),
                           "password": pw if pw else old["remote"].get("password", "")}
        sh_ = d.get("share") or {}
        c["share"] = {"enabled": bool(sh_.get("enabled")) and mode != "remote",
                      "password": str(sh_.get("password") or old["share"].get("password") or "secret")}
    if c["enabled"]:                                   # stejné ověření jako root (ups.py) – chyba hned, ne tiché vypnutí
        import importlib.util
        spec = importlib.util.spec_from_file_location("archa_ups", os.path.join(APP_DIR, "ups.py"))
        um = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(um)
        try:
            um.clean(c)
        except um.Bad as e:
            raise CmdError(str(e))
    cfg = config()
    cfg["ups"] = c
    save_json(CONF, cfg)
    try:
        priv("ups_apply")
    except CmdError:
        if c["enabled"] and not old.get("enabled"):     # nové zapnutí selhalo → nechat vypnuté, nastavení zůstane
            cfg = config()
            cfg["ups"]["enabled"] = False
            save_json(CONF, cfg)
            try:
                priv("ups_apply")
            except CmdError:
                pass
        raise
    _ups_cache["t"] = 0
    return jsonify({"ok": True, "conf": ups_public(ups_conf()), "status": ups_status(fresh=True)})


@app.post("/api/ups/cmd")
@login_required
def api_ups_cmd():
    d = request.get_json() or {}
    c = ups_conf()
    need(c.get("enabled") and c.get("mode") in ("usb", "snmp", "test"), "příkazy jdou jen UPS připojené přímo k NASu")
    priv("ups_cmd", cmd=d.get("cmd"))
    return jsonify({"ok": True})


@app.post("/api/ups/sim")
@login_required
def api_ups_sim():
    need(os.path.exists(UPS_TEST) and ups_conf().get("mode") == "test", "simulace jen se zkušební UPS")
    priv("ups_sim", state=(request.get_json() or {}).get("state"))
    _ups_cache["t"] = 0
    return jsonify({"ok": True})


# ---------------------------------------------------------------- restart / vypnutí

KERNEL_STATE = "/var/lib/archa-nas/kernel.json"


# Stav jednotky přes list-units: „is-active“ na skončenou dočasnou jednotku (systemd-run --collect) zapíše do
# journalu „Failed to open /run/systemd/transient/…“ – při dotazu každé 2 s to zaplavilo Logy systému.
def unit_state(unit):
    out = run("systemctl", "list-units", "--all", "--plain", "--no-legend", "--full", unit if "." in unit else unit + ".service", check=False).split()
    return out[2] if len(out) >= 3 else "inactive"


def unit_active(unit):
    return unit_state(unit) in ("active", "activating")


@app.get("/api/power")
@login_required
def api_power_state():
    """Co brání restartu (modul ZFS, běžící aktualizace) a na co upozornit (kontrola dat, zálohy)."""
    k = load_json(KERNEL_STATE, None) or {}
    warn = []
    for p in pools():
        if p.get("health") == "SUSPENDED":
            continue
        st = pool_status(p["name"])
        if st.get("scan_kind"):
            what = "kontrola dat" if st["scan_kind"] == "scrub" else "dorovnávání dat na disk"
            warn.append(f"{p.get('label') or p['name']}: běží {what} ({st.get('scan_pct') or 0} %) – po startu bude pokračovat, ale zpomalí se.")
    b = bk()
    for j in load_json(BACKUP_JOBS, []):
        if b.is_running(j["id"]):
            warn.append(f"Běží záloha „{j.get('name', j['id'])}“ – přeruší se a dokončí se při dalším spuštění.")
    busy = "Právě běží aktualizace – počkej na její dokončení." if unit_active("archa-nas-update") else \
        "Právě se sestavuje modul ZFS – počkej na dokončení." if unit_active("archa-nas-zfsbuild") or unit_active("archa-nas-zfsretry") else ""
    sus = [p.get("label") or p["name"] for p in pools() if p.get("health") == "SUSPENDED"]
    return jsonify({"host": socket.gethostname(), "blocked": bool(k.get("blocked")), "kernel": k or None, "suspended": sus,
                    "busy": busy, "warnings": warn, "rebuilding": unit_active("archa-nas-zfsbuild") or unit_active("archa-nas-zfsretry")})


@app.post("/api/power")
@login_required
def api_power():
    d = request.get_json() or {}
    act = d.get("action")
    need(act in ("reboot", "poweroff", "force_reboot"), "neznámá akce")
    priv("power", action=act, confirm=d.get("confirm"))   # pomocník znovu ověří modul ZFS a běžící aktualizaci
    return jsonify({"ok": True})


@app.get("/api/power/progress")
@login_required
def api_power_progress():
    """Průběh vypínání virtuálních strojů před vypnutím / restartem NASu (zapisuje vm.py host-power)."""
    from archaweb.monitor import pc_titles
    st = load_json("/run/archa-nas-power.json", None) or {}
    if time.time() - (st.get("t0") or 0) > 900:
        return jsonify({"phase": None, "vms": []})
    titles = pc_titles()
    for v in st.get("vms", []):
        v["title"] = "Home Assistant" if v["name"] == "homeassistant" else "Docker aplikace" if v["name"] == "aplikace" \
            else titles.get(v["name"]) or v["name"]
    st["now"] = int(time.time())
    return jsonify(st)


KERNEL_BOOT = "/var/lib/archa-nas/kernel-boot.json"
MAINT_CONF = "/var/lib/archa-nas/maint.json"
POWER_CONF = "/var/lib/archa-nas/power.json"           # plán zapnutí a vypnutí (zapisuje power.py jako root)
MAINT_DEFAULT = {"enabled": True, "days": [6], "time": "04:00"}   # shodně s kernelcheck.py


def maint_conf():
    return dict(MAINT_DEFAULT, **load_json(MAINT_CONF, {}))


@app.post("/api/maint")
@login_required
def api_maint():
    d = request.get_json() or {}
    days = d.get("days")
    need(isinstance(days, list) and days and all(isinstance(x, int) and 0 <= x <= 6 for x in days), "vyber aspoň jeden den")
    need(re.match(r"^([01]\d|2[0-3]):[0-5]\d$", str(d.get("time", ""))), "čas ve tvaru HH:MM")
    return jsonify(priv("maint_set", enabled=bool(d.get("enabled")), days=days, time=d["time"]))


# ---------------------------------------------------------------- plán zapnutí a vypnutí (power.py přes pomocníka)
@app.get("/api/spindown")
@login_required
def api_spindown():
    return jsonify(priv("spindown_info", fresh=request.args.get("fresh") == "1"))


@app.post("/api/spindown")
@login_required
def api_spindown_save():
    m = (request.get_json() or {}).get("minutes")
    need(m in (0, 10, 30, 60), "doba: nikdy, 10, 30 nebo 60 minut")
    return jsonify(priv("spindown_set", minutes=m))


# ---------------------------------------------------------------- TRIM pro SSD (trim.py přes pomocníka)
@app.get("/api/trim")
@login_required
def api_trim():
    return jsonify(priv("trim_info", fresh=request.args.get("fresh") == "1"))


@app.post("/api/trim")
@login_required
def api_trim_save():
    m = (request.get_json() or {}).get("mode")
    need(m in ("auto", "off"), "TRIM: zapnuto nebo vypnuto")
    return jsonify(priv("trim_set", mode=m))


@app.post("/api/trim/run")
@login_required
def api_trim_run():
    p = str((request.get_json() or {}).get("pool", ""))
    need(re.match(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$", p), "pool")
    return jsonify(priv("trim_run", pool=p))


@app.post("/api/trim/usbtest")
@login_required
def api_trim_usbtest():
    d = str((request.get_json() or {}).get("dev", ""))
    need(re.match(r"^/dev/sd[a-z]+$", d), "disk")
    return jsonify(priv("trim_usbtest", dev=d))


@app.get("/api/powerplan")
@login_required
def api_powerplan():
    return jsonify(priv("powerplan_info"))


@app.post("/api/powerplan")
@login_required
def api_powerplan_save():
    d = request.get_json() or {}
    rules = d.get("rules")
    need(isinstance(rules, list), "neplatný plán")
    priv("powerplan_set", enabled=bool(d.get("enabled")), rules=rules)
    return jsonify(priv("powerplan_info"))


@app.post("/api/powerplan/test")
@login_required
def api_powerplan_test():
    return jsonify(priv("powerplan_test"))


@app.post("/api/kernel/rebuild")
@login_required
def api_kernel_rebuild():
    priv("zfs_rebuild")
    return jsonify({"ok": True})


# Odkazy na ostatní části webu (až na konci souboru – části se navzájem volají,
# import tady funguje v libovolném pořadí načtení).
from archaweb.backups import BACKUP_JOBS, bk
from archaweb.storage import pool_status, pools
