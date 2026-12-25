# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – web: průvodce prvním spuštěním a tovární nastavení."""
import hashlib
import ipaddress
import json
import os
import re
import secrets
import socket
import threading
import time
from flask import jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash
from archaweb.core import (AUDIT, CONF, CONF_DIR, CmdError, EVENTS, GROUPS, SHARES, SMB_USER, SNAPCONF, UPDATE_UNIT, UQUOTA,
    USAGE_FILE, USERS, _save_lock, app, config, friendly_err, load_json, login_required, need, priv, run,
    save_json, totp_ok)


# ---------------------------------------------------------------- průvodce prvním spuštěním

ADMIN_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_.-]{1,31}$")


def setup_state():
    """'account' = ještě není heslo správce (čerstvá instalace), 'wizard' = účet je, průvodce nedokončen."""
    c = config()
    if not c.get("admin_hash"):
        return "account"
    return "wizard" if c.get("setup_done") is False else None


def local_client():
    try:
        return ipaddress.ip_address(request.headers.get("X-Real-IP", request.remote_addr) or "").is_private
    except ValueError:
        return False


@app.post("/api/setup/account")
def api_setup_account():
    """První účet správce bez přihlášení – jen dokud žádný není a jen z domácí sítě."""
    need(request.headers.get("X-MiniNAS") == "1", "chybí hlavička")
    need(setup_state() == "account", "účet správce už je nastavený – přihlas se")
    need(local_client(), "první nastavení jde jen z domácí sítě")
    lk = config().get("reset_lock") or {}
    if lk.get("until", 0) > time.time():
        tok = request.cookies.get("archa_reset", "")
        need(tok and secrets.compare_digest(hashlib.sha256(tok.encode()).hexdigest(), str(lk.get("hash", ""))),
             f"Po obnově továrního nastavení může průvodce dokončit jen prohlížeč, ze kterého se obnova spustila. Ostatní počkají do {time.strftime('%H:%M', time.localtime(lk['until']))}.")
    d = request.get_json(silent=True) or {}
    user, pw = (d.get("user") or "").strip(), d.get("password") or ""
    need(ADMIN_RE.match(user), "jméno: 2–32 znaků, písmena bez diakritiky, čísla, _ . -, začíná písmenem")
    need(len(pw) >= 8, "heslo musí mít aspoň 8 znaků")
    with _save_lock:                                 # dva souběžné požadavky: účet založí jen první
        need(setup_state() == "account", "účet správce už je nastavený – přihlas se")
        c = config()
        c.update(admin_user=user, admin_hash=generate_password_hash(pw), setup_done=False)
        key_async(pw)
        c.pop("reset_lock", None)
        if d.get("lang") in ("en", "cs"):
            c["lang"] = d["lang"]
        save_json(CONF, c)
    try:
        os.remove(os.path.join(os.path.dirname(CONF), "initial-admin-password"))
    except OSError:
        pass
    session.clear()
    session["user"] = user
    session["gen"] = int(config().get("sess_gen") or 0)
    session["sid"] = secrets.token_hex(12)
    session["rt"] = int(time.time())
    session.permanent = True
    return jsonify({"ok": True, "user": user})


@app.post("/api/setup/hostname")
@login_required
def api_setup_hostname():
    host = ((request.get_json() or {}).get("hostname") or "").strip()
    need(HOST_RE.match(host), "název: písmena bez diakritiky, čísla a pomlčka, max. 63 znaků")
    set_hostname(host)
    return jsonify({"ok": True, "hostname": host})


@app.post("/api/setup/done")
@login_required
def api_setup_done():
    c = config()
    c["setup_done"] = True
    save_json(CONF, c)
    kick()                                           # první záloha nastavení na pooly
    return jsonify({"ok": True})


# ---------------------------------------------------------------- tovární nastavení
# Smaže nastavení NASu (účet, uživatele, sdílení, zálohy, upozornění, aplikace…), síť a název NASu nechá.
# Data v poolech zůstanou – pooly se jen odpojí a průvodce je nabídne k importu (volitelně se smažou i data).
# Průvodce prvním spuštěním pak smí 30 min dokončit jen prohlížeč, ze kterého se obnova spustila (cookie).
FACTORY_STATE = "/var/lib/mininas/factory.json"
FACTORY_TOKEN = "/run/archa-nas-factory.token"      # konzolový příkaz archa-nas-factory-reset (zapisuje root, 0640 root:archa)
FACTORY_STEPS = ["Kontrola", "Aplikace a služby", "Sdílení a uživatelé", "Úložiště", "Účet a záznamy", "Hotovo"]
FACTORY_LOCK_MIN = 30
_factory_lock = threading.Lock()


def factory_state():
    return load_json(FACTORY_STATE, {}) or {}


def factory_busy_reason():
    if unit_active(UPDATE_UNIT):
        return "Právě běží aktualizace – počkej na její dokončení."
    if any(x.split()[0].startswith("archa-backup-") for x in run("systemctl", "list-units", "--plain", "--no-legend", "--full", "archa-backup-*", check=False).splitlines() if x.strip()):
        return "Právě běží záloha – počkej na její dokončení."
    if factory_state().get("running"):
        return "Obnova továrního nastavení už běží."
    return None


def factory_run(wipe, lock_hash, who):
    """Vlastní obnova (vlákno). Každý krok je „best effort“ – chyba jednoho kroku nezastaví ostatní, ale zapíše se."""
    st = {"running": True, "step": 0, "steps": FACTORY_STEPS, "t": int(time.time()), "wipe": bool(wipe), "errors": []}

    def step(i):
        st["step"] = i
        save_json(FACTORY_STATE, st)

    def tryit(what, fn):
        try:
            fn()
        except Exception as e:  # noqa – obnova musí doběhnout co nejdál
            st["errors"].append(f"{what}: {friendly_err(e)}"[:300])
            print("factory:", what, e, flush=True)

    with _factory_lock:
        step(1)
        # aplikace a služby
        if os.path.exists(f"/etc/archa-nas/vm/{VM_NAME}.json"):
            tryit("Home Assistant", lambda: priv("vm", cmd="uninstall", name=VM_NAME, data=False))
        def _iscsi():
            c2 = iscsi_conf()
            if c2.get("disks"):
                c2["disks"] = []
                iscsi_save(c2)
        tryit("iSCSI", _iscsi)
        def _ups():
            c = config()
            if (c.get("ups") or {}).get("enabled") or c.get("ups"):
                c["ups"] = json.loads(json.dumps(UPS_DEFAULT))
                save_json(CONF, c)
                priv("ups_apply")
        tryit("UPS", _ups)
        tryit("plán zapnutí a vypnutí", lambda: priv("powerplan_set", enabled=False, rules=[]))
        tryit("okno údržby", lambda: priv("maint_set", enabled=MAINT_DEFAULT["enabled"], days=MAINT_DEFAULT["days"], time=MAINT_DEFAULT["time"]))
        tryit("klíč záloh", lambda: priv("factory_cleanup"))
        step(2)
        # sdílení a uživatelé
        def _users():
            uq = load_json(UQUOTA, {}) or {}
            for d_, qs in uq.items():
                for un in list(qs):
                    run("zfs", "set", f"userquota@{un}=none", d_, check=False)
            save_json(UQUOTA, {})
            for u in load_json(USERS, []) or []:
                n = u.get("name", "")
                if UNAME_RE.match(n) and n != SMB_USER and n not in RESERVED:
                    run("smbpasswd", "-x", n, check=False)
                    run("userdel", n, check=False)
            run("smbpasswd", "-x", SMB_USER, check=False)       # výchozí účet bez hesla jako po instalaci
            save_json(USERS, [])
            save_json(GROUPS, [])
            save_json(SHARES, [])
            apply_shares()
        tryit("sdílení a uživatelé", _users)
        step(3)
        # úložiště: plány, zálohy, pooly
        tryit("plány snapshotů", lambda: save_json(SNAPCONF, {}))
        tryit("zálohovací úlohy", lambda: save_json(BACKUP_JOBS, []))
        tryit("hlídač ransomwaru", lambda: save_json(os.path.join(CONF_DIR, "hlidac.json"), {}))
        for p in pools():
            n = p["name"]
            try:                                           # zvol používaný iSCSI / virtuálem by zpool export zasekl navždy
                need_no_vms(n, "odpojit")
                need_no_iscsi(n, "odpojit")
            except CmdError as e:
                st["errors"].append(f"pool {n}: {e}"[:300])
                continue
            if wipe:
                def _destroy(n=n):
                    devs = pool_devices(pool_status(n))
                    run("zpool", "destroy", "-f", n)
                    for dev in devs:
                        wipe_disk(dev)
                tryit(f"smazání poolu {n}", _destroy)
            else:
                tryit(f"odpojení poolu {n}", lambda n=n: run("zpool", "export", n))
        step(4)
        # účet, přizpůsobení a záznamy
        c = config()
        for k in ("admin_user", "admin_hash", "totp", "telegram", "mail", "pool_labels", "disk_pos", "disk_order", "disk_lock", "no_backup", "trash_days", "ntfy",
                  "ftp_enabled", "ftp_plain", "sftp_enabled"):
            c.pop(k, None)
        c["ups"] = json.loads(json.dumps(UPS_DEFAULT))
        c["setup_done"] = False
        c["sess_gen"] = int(c.get("sess_gen") or 0) + 1          # všechna přihlášení končí
        if lock_hash:
            c["reset_lock"] = {"hash": lock_hash, "until": int(time.time()) + FACTORY_LOCK_MIN * 60}
        else:
            c.pop("reset_lock", None)
        save_json(CONF, c)
        tryit("FTP a SFTP", lambda: priv("ftp", cmd="apply"))   # vypne server (jako po instalaci)
        for f_, empty in ((EVENTS, []), (FEEDBACK, [])):
            tryit("záznamy", lambda f_=f_, empty=empty: save_json(f_, empty))
        for f_ in (USAGE_FILE, CFG_STATE):                     # CFG_STATE: po obnově se zálohy na poolech posuzují znovu
            try:
                os.remove(f_)
            except OSError:
                pass
        try:
            with open(AUDIT, "w") as f:
                f.write(json.dumps({"t": int(time.time()), "user": who, "ip": "", "ok": True,
                                    "text": "Obnoveno tovární nastavení" + (" (i se smazáním dat na discích)" if wipe else " (data v poolech zachována, pooly odpojeny)")},
                                   ensure_ascii=False) + "\n")
        except OSError:
            pass
        st.update(running=False, step=5, done=int(time.time()))
        save_json(FACTORY_STATE, st)


_factory_start_lock = threading.Lock()


def factory_start(wipe, lock_hash, who):
    with _factory_start_lock:                        # web + konzole současně: kontrola a zápis „running“ naráz
        why = factory_busy_reason()
        need(not why, why or "")
        save_json(FACTORY_STATE, {"running": True, "step": 0, "steps": FACTORY_STEPS, "t": int(time.time()), "wipe": bool(wipe), "errors": []})
    threading.Thread(target=factory_run, args=(bool(wipe), lock_hash, who), daemon=True).start()


@app.post("/api/factory-reset")
@login_required
def api_factory_reset():
    """Tovární nastavení z webu: heslo správce (+ kód 2FA), opsané OBNOVIT, u smazání dat i název NASu."""
    d = request.get_json() or {}
    c = config()
    need(str(d.get("confirm", "")).strip().upper() in ("OBNOVIT", "RESET"), "pro potvrzení napiš OBNOVIT")
    need(c.get("admin_hash") and check_password_hash(c["admin_hash"], str(d.get("password", ""))), "Špatné heslo správce.")
    t = c.get("totp")
    if t:
        with _save_lock:                                # použitý kód podruhé neplatí (ani pro tovární nastavení)
            c = config()
            t = c.get("totp") or {}
            st = totp_ok(t.get("secret", ""), d.get("code"), int(t.get("last") or 0))
            need(st is not None, "Špatný kód z aplikace (2FA).")
            t["last"] = st
            save_json(CONF, c)
    wipe = bool(d.get("wipe"))
    if wipe:
        need(str(d.get("wipe_name", "")).strip() == socket.gethostname(), "pro smazání dat napiš přesně název NASu")
    token = secrets.token_urlsafe(32)
    factory_start(wipe, hashlib.sha256(token.encode()).hexdigest(), session.get("user") or "admin")
    resp = jsonify({"ok": True})
    resp.set_cookie("archa_reset", token, max_age=FACTORY_LOCK_MIN * 60 + 600, httponly=True, samesite="Strict",
                    secure=request.headers.get("X-Forwarded-Proto", request.scheme) == "https", path="/")
    return resp


@app.post("/api/factory-reset/console")
def api_factory_reset_console():
    """archa-nas-factory-reset z konzole: jen přímo na 127.0.0.1:8080 a s klíčem, který zapsal root (max. 5 min starým)."""
    tok = request.headers.get("X-Archa-Factory", "")
    need(tok and request.remote_addr in ("127.0.0.1", "::1") and "X-Real-IP" not in request.headers
         and "X-Forwarded-For" not in request.headers, "nepovoleno")
    try:
        stt = os.stat(FACTORY_TOKEN)
        good = open(FACTORY_TOKEN).read().strip()
    except OSError:
        raise CmdError("nepovoleno")
    need(stt.st_uid == 0 and time.time() - stt.st_mtime < 300 and secrets.compare_digest(good, tok), "nepovoleno")
    factory_start(bool((request.get_json(silent=True) or {}).get("wipe")), None, "konzole")
    return jsonify({"ok": True})


@app.get("/api/setup/factory")
def api_setup_factory():
    """Průběh obnovy pro stránku, ze které se spustila (po obnově už není nikdo přihlášený) – jen z domácí sítě."""
    need(local_client() or request.remote_addr in ("127.0.0.1", "::1"), "nepovoleno")
    s_ = factory_state()
    return jsonify({k: s_.get(k) for k in ("running", "step", "steps", "t", "done", "wipe", "errors")})


# Odkazy na ostatní části webu (až na konci souboru – části se navzájem volají,
# import tady funguje v libovolném pořadí načtení).
from archaweb.cfgsync import STATE as CFG_STATE, key_async, kick
from archaweb.apps import VM_NAME, iscsi_conf, iscsi_save, need_no_iscsi
from archaweb.backups import BACKUP_JOBS
from archaweb.cloud import FEEDBACK
from archaweb.hw import MAINT_DEFAULT, UPS_DEFAULT, unit_active
from archaweb.shares import apply_shares
from archaweb.storage import need_no_vms, pool_devices, pool_status, pools, wipe_disk
from archaweb.system import HOST_RE, set_hostname
from archaweb.users import RESERVED, UNAME_RE
