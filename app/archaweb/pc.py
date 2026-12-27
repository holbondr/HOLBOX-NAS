# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – web: vlastní virtuální počítače z ISO (Aplikace → Virtuální počítače) a knihovna ISO.
Root část: vm.py (běh, kind „pc“), helper.py (op pc, op iso), isolib.py (stažení ISO), vncws.py (konzole)."""
import base64
import os
import re
import time
from flask import Response, jsonify, request
from archaweb.core import CmdError, app, login_required, need, priv

PC_RE = re.compile(r"^pc-[a-z0-9][a-z0-9-]{0,26}$")
TOKEN_RE = re.compile(r"^[0-9a-f]{32}$")
CHUNK_MAX = 8 << 20                        # díl nahrávaného ISO (base64 se vejde do požadavku na pomocníka)

# Předvolby: správná zařízení pro daný systém hned od začátku (uživatel je může v Pokročilých změnit).
PRESETS = {
    "linux":   {"ram_mb": 2048, "cpus": 2, "disk_gb": 32, "firmware": "uefi", "tpm": False, "disk_bus": "virtio", "nic": "virtio", "net": "bridge"},
    "windows": {"ram_mb": 4096, "cpus": 2, "disk_gb": 80, "firmware": "uefi-sb", "tpm": True, "disk_bus": "sata", "nic": "e1000e", "net": "bridge"},
}


def mem_info():
    total = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // (1 << 20)
    used = 0
    d = "/etc/archa-nas/vm"
    for f in os.listdir(d) if os.path.isdir(d) else []:
        if f.endswith(".json"):
            try:
                import json
                used += int((json.load(open(os.path.join(d, f))) or {}).get("ram_mb") or 0)
            except (OSError, ValueError):
                pass
    return {"total_mb": total, "vms_mb": used, "reserve_mb": 1536, "free_mb": max(0, total - 1536 - used)}


@app.get("/api/pc")
@login_required
def api_pc():
    from archaweb.apps import apps_checks, cap_avail, usb_devices
    from archaweb.storage import pools
    ps = [{"name": p["name"], "label": p.get("label", p["name"]), "avail": cap_avail(p)} for p in pools() if p["health"] in ("ONLINE", "DEGRADED")]
    ps.sort(key=lambda x: -(x["avail"] or 0))       # nahoře (a předvybraný) pool s nejvíc místa – ne podle abecedy („Pool2“ < „pool“)
    try:
        lst = priv("pc", cmd="list")
        vms, mem, err = lst["vms"], lst.get("mem") or mem_info(), ""
    except CmdError as e:
        vms, mem, err = [], mem_info(), str(e)
    try:
        iso = priv("iso", cmd="list")
    except CmdError as e:
        iso = {"items": [], "dirs": {}, "error": str(e)}
    return jsonify({"now": time.time(), "checks": apps_checks(), "pools": ps, "usb": usb_devices(), "mem": mem,
                    "cpus": os.cpu_count() or 1, "vms": vms, "error": err, "iso": iso, "presets": PRESETS})


@app.post("/api/pc")
@login_required
def api_pc_action():
    from archaweb.apps import usb_storage_ids
    d = request.get_json() or {}
    act = str(d.get("action", ""))
    keys = {"create": ("title", "preset", "pool", "ram_mb", "cpus", "disk_gb", "net", "nic", "disk_bus", "firmware", "tpm",
                       "iso", "disk_image", "usb", "autostart", "snapshots"),
            "settings": ("title", "ram_mb", "cpus", "disk_gb", "net", "nic", "disk_bus", "tpm", "usb", "autostart", "snapshots"),
            "media": ("slot", "path"), "rollback": ("snap",), "snap_delete": ("snap",), "uninstall": ("data",)}
    need(act in ("start", "stop", "restart", "poweroff", "snapshot", *keys), "neznámá akce")
    if act != "create":
        need(PC_RE.match(str(d.get("name", ""))), "neznámý virtuální počítač")
    if act == "uninstall":
        title = priv("pc", cmd="status", name=d["name"])["status"].get("conf", {}).get("title", "")
        need(str(d.get("confirm", "")).strip() == title, f"pro odebrání napiš název {title}")
    if act in ("create", "settings") and d.get("usb"):
        bad = usb_storage_ids()
        need(not any(f'{u.get("vid")}:{u.get("pid")}' in bad for u in d["usb"] if isinstance(u, dict)),
             "USB disk nebo rámeček s diskem nejde předat virtuálnímu počítači – NAS by o disk přišel")
    kw = {k: d.get(k) for k in keys.get(act, ())}
    if act != "create":
        kw["name"] = d["name"]
    r = priv("pc", cmd=act, **kw)
    need(r.get("rc", 0) == 0, (r.get("err") or "akce selhala").strip()[-300:])
    return jsonify(r)


@app.get("/api/pc/console-auth")
@login_required
def api_pc_console_auth():
    """nginx auth_request pro /vnc/<pc-…>: jen přihlášený správce (session); WebSocket pak propojí vncws.py."""
    return Response(status=204)


# ---------------------------------------------------------------- knihovna ISO

@app.post("/api/pc/iso")
@login_required
def api_pc_iso():
    d = request.get_json() or {}
    act = str(d.get("action", ""))
    if act == "setup":                       # knihovna = složka ISO na poolu, volitelně sdílená v síti (Windows, Mac)
        from archaweb.storage import pools
        from archaweb.shares import apply_shares
        pool = str(d.get("pool", ""))
        need(pool in [p["name"] for p in pools()], "neznámý pool")
        priv("iso", cmd="setup", pool=pool)
        if d.get("share"):
            from archaweb.core import SHARES, _cfg_write_lock, config, load_json, save_json
            from archaweb.system import lan_subnet
            with _cfg_write_lock:
                sh_ = load_json(SHARES, [])
                if not any(s.get("dataset") == f"{pool}/ISO" for s in sh_):
                    nm = "ISO" if not any(s.get("name", "").lower() == "iso" for s in sh_) else f"ISO-{pool}"
                    sh_.append({"name": nm, "dataset": f"{pool}/ISO", "path": f"/{pool}/ISO", "comment": "ISO images for virtual computers" if config().get("lang", "en") == "en" else "Obrazy ISO pro virtuální počítače",
                                "smb": True, "nfs": False, "readonly": False, "guest": False, "trash": False, "audit": False,
                                "timemachine": False, "tm_max": 0, "dlna": False, "nfs_clients": lan_subnet(),
                                "access": {"mode": "all"}})
                    save_json(SHARES, sh_)
            apply_shares()
        return jsonify({"ok": True})
    if act == "move":                        # celá knihovna na jiný pool; sdílení ISO se hned přepojí na nové místo
        from archaweb.storage import pools
        from archaweb.shares import apply_shares
        from archaweb.core import SHARES, _cfg_write_lock, load_json, save_json
        pool = str(d.get("pool", ""))
        need(pool in [p["name"] for p in pools()], "neznámý pool")
        r = priv("iso", cmd="move", pool=pool)
        with _cfg_write_lock:
            sh_ = load_json(SHARES, [])
            old = [s for s in sh_ if s.get("dataset", "").endswith("/ISO") and s.get("dataset") != f"{pool}/ISO"
                   and s.get("path") == "/" + s.get("dataset", "")]
            if old:
                if any(s.get("dataset") == f"{pool}/ISO" for s in sh_):
                    sh_ = [s for s in sh_ if s not in old]
                else:
                    keep = old[0]
                    keep.update(dataset=f"{pool}/ISO", path=f"/{pool}/ISO")
                    sh_ = [s for s in sh_ if s is keep or s not in old]
                save_json(SHARES, sh_)
                apply_shares()
        return jsonify(r)
    need(act in ("delete", "fetch", "fetch_cancel"), "neznámá akce")
    kw = {"delete": ("path",), "fetch": ("pool", "url", "sha256", "name"), "fetch_cancel": ()}[act]
    return jsonify(priv("iso", cmd=act, **{k: d.get(k) for k in kw}))


@app.post("/api/pc/iso/upload-begin")
@login_required
def api_pc_iso_upload_begin():
    d = request.get_json() or {}
    name = os.path.basename(str(d.get("name", "")))
    need(name.lower().endswith((".iso", ".img")), "vyber soubor .iso nebo .img")
    r = priv("iso", cmd="upload_begin", pool=str(d.get("pool", "")), name=name, size=int(d.get("size") or 0))
    return jsonify({"token": r["token"], "chunk": CHUNK_MAX})


@app.post("/api/pc/iso/upload")
@login_required
def api_pc_iso_upload():
    """Jeden díl souboru (do 8 MB) na pozici offset – nahrávání jde po výpadku sítě navázat. Zapisuje pomocník
    (web má pooly jen ke čtení)."""
    tok = str(request.args.get("token", ""))
    need(TOKEN_RE.match(tok), "neplatné nahrávání")
    data = request.get_data(cache=False)
    need(0 < len(data) <= CHUNK_MAX, "díl souboru je moc velký")
    r = priv("iso", cmd="upload_chunk", pool=str(request.args.get("pool", "")), token=tok,
             offset=int(request.args.get("offset") or -1), data=base64.b64encode(data).decode())
    return jsonify({k: r[k] for k in ("offset", "retry") if k in r})


@app.post("/api/pc/iso/upload-finish")
@login_required
def api_pc_iso_upload_finish():
    d = request.get_json() or {}
    r = priv("iso", cmd="upload_finish", pool=str(d.get("pool", "")), token=str(d.get("token", "")), name=str(d.get("name", "")))
    return jsonify({"ok": True, "path": r.get("path")})


@app.post("/api/pc/iso/upload-cancel")
@login_required
def api_pc_iso_upload_cancel():
    d = request.get_json() or {}
    priv("iso", cmd="upload_cancel", pool=str(d.get("pool", "")), token=str(d.get("token", "")))
    return jsonify({"ok": True})
