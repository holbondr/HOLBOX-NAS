# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – web: hlídač ransomwaru (služba hlidac.py běží jako root, sem jen nastavení, stav a akce)."""
import os
from flask import jsonify, request
from archaweb.core import CONF_DIR, SHARES, app, load_json, login_required, need, priv, run, save_json

HL_CONF = os.path.join(CONF_DIR, "hlidac.json")
HL_STATE = "/var/lib/archa-nas/hlidac.json"
SENS = ("low", "normal", "high")


def hl_conf():
    c = load_json(HL_CONF, {})
    c = c if isinstance(c, dict) else {}
    return {"enabled": c.get("enabled", True) is not False, "sens": c.get("sens") if c.get("sens") in SENS else "normal",
            "exclude": [x for x in c.get("exclude") or [] if isinstance(x, str)]}


def hl_summary():
    """Pro Přehled: zapnutý, kolik složek hlídá, poplach."""
    c, st = hl_conf(), load_json(HL_STATE, {}) or {}
    sh = [s for s in load_json(SHARES, []) or [] if isinstance(s, dict) and s.get("smb") and not s.get("timemachine")]
    al = st.get("alarm") if isinstance(st, dict) else None
    return {"enabled": c["enabled"], "watched": len([s for s in sh if s.get("name") not in c["exclude"]]),
            "alarm": {k: al.get(k) for k in ("t", "user", "machine", "ip", "why", "test", "count")} if al else None}


@app.get("/api/hlidac")
@login_required
def api_hlidac():
    c, st = hl_conf(), load_json(HL_STATE, {}) or {}
    shares = [{"name": s["name"], "tm": bool(s.get("timemachine")), "watched": s["name"] not in c["exclude"] and not s.get("timemachine")}
              for s in load_json(SHARES, []) or [] if isinstance(s, dict) and s.get("smb")]
    return jsonify({"conf": c, "alarm": st.get("alarm"), "history": st.get("history") or [], "shares": shares,
                    "running": run("systemctl", "is-active", "archa-nas-hlidac.service", check=False).strip() == "active"})


@app.post("/api/hlidac/conf")
@login_required
def api_hlidac_conf():
    d = request.get_json() or {}
    known = {s.get("name") for s in load_json(SHARES, []) or [] if isinstance(s, dict)}
    need(d.get("sens", "normal") in SENS, "neplatná citlivost")
    c = {"enabled": bool(d.get("enabled", True)), "sens": d.get("sens", "normal"),
         "exclude": sorted({x for x in d.get("exclude") or [] if x in known})}
    save_json(HL_CONF, c)
    priv("hlidac", action="apply")
    return jsonify({"ok": True})


@app.post("/api/hlidac/akce")
@login_required
def api_hlidac_act():
    d = request.get_json() or {}
    act = d.get("action")
    need(act in ("test", "restore", "unblock", "scan", "files"), "neznámá akce")
    r = priv("hlidac", action=act, note=str(d.get("note") or "")[:40], drop_snaps=bool(d.get("drop_snaps")))
    if r.get("dropped"):
        audit(f"Hlídač ransomwaru: planý poplach – smazány snapshoty poplachu ({r['dropped']})")
    return jsonify(r)


from archaweb.audit import audit  # noqa: E402
