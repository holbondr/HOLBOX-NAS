# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – web: iSCSI disky a aplikace (Home Assistant)."""
import os
import psutil
import re
import secrets
import socket
import time
from datetime import datetime
from flask import jsonify, request
from archaweb.core import (CONF_DIR, CmdError, SHARES, SMB_GROUP, USERS, _cfg_write_lock, app, load_json, login_required,
    need, priv, run, save_json)


# ---------------------------------------------------------------- iSCSI disky (pro Windows)
# Disk = zvol <pool>/iscsi-<název> (tenké přidělení), cíl LIO s ACL na jeden počítač + CHAP. Root část: iscsi.py.

ISCSI = os.path.join(CONF_DIR, "iscsi.json")
ISCSI_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,30}$")
IQN_RE = re.compile(r"^iqn\.\d{4}-\d{2}\.[a-z0-9][a-z0-9.-]*(:[a-z0-9][a-z0-9.:_-]*)?$")
WIN_IQN = "iqn.1991-05.com.microsoft:"


def iscsi_conf():
    c = load_json(ISCSI, {})
    if not c.get("base"):
        host = re.sub(r"[^a-z0-9-]", "", socket.gethostname().lower()) or "nas"
        c["base"] = f"iqn.{datetime.now():%Y-%m}.local.holbox-nas:{host}"   # pevný – změna názvu NASu ho nemění
    c.setdefault("disks", [])
    return c


def iscsi_vols():
    vols = {}
    out = run("zfs", "list", "-Hp", "-t", "volume", "-o", "name,volsize,referenced,logicalreferenced,refreservation,org.archa:iscsi", check=False)
    for line in out.splitlines():
        f = line.split("\t")
        if len(f) == 6 and f[5] == "1":
            vols[f[0]] = {"size": int(f[1]), "used": int(f[2]), "logical": int(f[3]) if f[3].isdigit() else 0,
                          "thin": f[4] in ("0", "-", "none")}
    return vols


def iscsi_initiator(d):
    """IQN počítače: buď celý IQN, nebo jen název počítače s Windows (doplní se iqn.1991-05.com.microsoft:)."""
    iqn = str(d.get("initiator") or "").strip().lower()
    pc = str(d.get("pc") or "").strip().lower()
    if not iqn and pc:
        need(re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,62}", pc), "název počítače: písmena bez diakritiky, číslice, tečka, pomlčka")
        iqn = WIN_IQN + pc
    need(IQN_RE.match(iqn), "zadej název počítače s Windows, nebo celý IQN (iqn.…)")
    return iqn


def need_no_iscsi(pool, what):
    on = [d["name"] for d in iscsi_conf()["disks"] if d.get("pool") == pool and d.get("enabled", True)]
    need(not on, f"na poolu {pool} jsou zapnuté iSCSI disky ({', '.join(on)}) – nejdřív je ve Windows odpoj a v iSCSI discích vypni, pak jde pool {what}")



def gb_bytes(gb):
    """GB (po 1000) → bajty zaokrouhlené nahoru na 16 KiB (velikost zvolu musí být násobek volblocksize)."""
    return -(-int(gb) * 10 ** 9 // 16384) * 16384


@app.get("/api/iscsi")
@login_required
def api_iscsi():
    c = iscsi_conf()
    vols = iscsi_vols()
    sess = {}
    if c["disks"]:
        try:
            sess = priv("iscsi_status").get("disks") or {}
        except CmdError:
            pass
    pl = {p["name"]: p for p in pools()}
    avail = {}
    for n in pl:
        try:
            avail[n] = int(run("zfs", "get", "-Hpo", "value", "available", n).strip())
        except (CmdError, ValueError):
            avail[n] = 0
    disks, commit = [], {}
    for d in c["disks"]:
        v = vols.get(f"{d['pool']}/iscsi-{d['name']}")
        if v and v["thin"]:
            commit[d["pool"]] = commit.get(d["pool"], 0) + max(0, v["size"] - v["used"])
        st = sess.get(d["name"]) or {}
        disks.append({"name": d["name"], "pool": d["pool"], "initiator": d["initiator"], "chap_user": d["initiator"],
                      "chap_secret": d["chap_secret"], "enabled": d.get("enabled", True), "created": d.get("created"),
                      "target": f"{c['base']}.{d['name']}", "exists": bool(v), "pool_ok": d["pool"] in pl,
                      "active": bool(st.get("active")), "sessions": st.get("sessions") or [], **(v or {})})
    ip = run("hostname", "-I", check=False).split()
    return jsonify({"disks": disks, "ip": ip[0] if ip else "", "port": 3260, "win_iqn": WIN_IQN,
                    "installed": os.path.exists("/usr/lib/python3/dist-packages/rtslib_fb"),
                    "pools": [{"name": n, "label": p["label"], "avail": avail.get(n, 0), "thin_reserve": commit.get(n, 0),
                               "over": commit.get(n, 0) > avail.get(n, 0)} for n, p in pl.items()]})


def iscsi_save(c):
    save_json(ISCSI, c)
    return priv("iscsi_apply")


def iscsi_find(c, name):
    d = next((x for x in c["disks"] if x["name"] == name), None)
    need(d, "iSCSI disk nenalezen")
    return d


@app.post("/api/iscsi")
@login_required
def api_iscsi_create():
    d = request.get_json() or {}
    c = iscsi_conf()
    name = str(d.get("name", "")).strip().lower()
    need(ISCSI_NAME_RE.match(name), "název disku: malá písmena bez diakritiky, číslice, pomlčka (max. 31)")
    need(all(x["name"] != name for x in c["disks"]), "disk s tímto názvem už existuje")
    pool = str(d.get("pool", ""))
    need(pool in {p["name"] for p in pools()}, "vyber pool")
    size = gb_bytes(ups_int(d.get("size_gb"), 1, 1000 * 1000, "velikost: 1 GB až 1 PB"))
    thin = bool(d.get("thin", True))
    if not thin:
        avail = int(run("zfs", "get", "-Hpo", "value", "available", pool).strip() or 0)
        need(size < avail * 0.95, f"plné přidělení: v poolu je volných jen {avail / 1e9:.0f} GB – zvol menší disk nebo tenké přidělení")
    iqn = iscsi_initiator(d)
    need(all(x["initiator"] != iqn or not x.get("enabled", True) for x in c["disks"]) or d.get("same_pc_ok"),
         "tenhle počítač už jeden iSCSI disk má – další disk mu jde přidat, potvrď to (každý disk se ve Windows připojuje zvlášť)")
    priv("iscsi_create", pool=pool, name=name, size=size, thin=thin)
    c["disks"].append({"name": name, "pool": pool, "initiator": iqn, "chap_secret": secrets.token_urlsafe(24).replace("-", "").replace("_", "")[:16],
                       "enabled": True, "created": int(time.time())})
    iscsi_save(c)
    return jsonify({"ok": True})


@app.post("/api/iscsi/<name>")
@login_required
def api_iscsi_edit(name):
    d = request.get_json() or {}
    c = iscsi_conf()
    x = iscsi_find(c, name)
    if "size_gb" in d:
        size = gb_bytes(ups_int(d.get("size_gb"), 1, 1000 * 1000, "velikost: 1 GB až 1 PB"))
        priv("iscsi_resize", pool=x["pool"], name=name, size=size)
    if "initiator" in d or "pc" in d:
        x["initiator"] = iscsi_initiator(d)
    if d.get("new_secret"):
        x["chap_secret"] = secrets.token_urlsafe(24).replace("-", "").replace("_", "")[:16]
    if "enabled" in d:
        x["enabled"] = bool(d["enabled"])
    iscsi_save(c)
    return jsonify({"ok": True})


@app.delete("/api/iscsi/<name>")
@login_required
def api_iscsi_delete(name):
    d = request.get_json(silent=True) or {}
    c = iscsi_conf()
    x = iscsi_find(c, name)
    need(d.get("confirm") == name, "pro smazání napiš název disku")
    need(not x.get("enabled", True), "nejdřív disk vypni (Windows se od něj odpojí), pak jde smazat")
    c["disks"] = [y for y in c["disks"] if y["name"] != name]
    iscsi_save(c)
    if x["pool"] in {p["name"] for p in pools()}:
        try:
            priv("iscsi_destroy", pool=x["pool"], name=name)
        except CmdError as e:
            if "nenalezen" not in str(e) and "does not exist" not in str(e) and "není iSCSI" not in str(e):
                c["disks"].append(x)                    # zvol zůstal → vrátit do seznamu
                save_json(ISCSI, c)
                raise
    return jsonify({"ok": True})


# ---------------------------------------------------------------- Aplikace (virtuální stroje – Home Assistant)

VM_NAME = "homeassistant"


def usb_block_ports():
    """USB porty (např. 6-1.2), přes které je v systému vidět disk – pojistka pro řadiče, které třídu úložiště (08)
    neohlásí: disk NASu se nesmí nabídnout k předání virtuálnímu stroji, ať je za ním jakýkoli řadič."""
    ports = set()
    for b in os.listdir("/sys/block") if os.path.isdir("/sys/block") else []:
        path = os.path.realpath(f"/sys/block/{b}")
        if "/usb" not in path:
            continue
        for part in path.split("/"):
            if re.fullmatch(r"\d+-[\d.]+", part):          # 6-1, 6-1.2 … (bez rozhraní „:1.0“) – i nadřazené huby
                ports.add(part)
    return ports


def usb_devices():
    """USB zařízení pro předání do VM (bez hubů a kořenových rozbočovačů)."""
    out = []
    base = "/sys/bus/usb/devices"
    blk = usb_block_ports()
    rd = lambda d, f: (open(os.path.join(d, f)).read().strip() if os.path.exists(os.path.join(d, f)) else "")
    for n in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        d = os.path.join(base, n)
        if ":" in n or not os.path.exists(os.path.join(d, "idVendor")) or rd(d, "bDeviceClass") == "09" or rd(d, "idVendor") == "1d6b":
            continue
        name = " ".join(x for x in (rd(d, "manufacturer"), rd(d, "product")) if x) or "USB zařízení"
        # úložiště (USB rámečky, flash disky, čtečky karet): rozhraní třídy 08 – nesmí se předat (vzalo by NASu disk,
        # a protože se předává podle výrobce:modelu, i všechny stejné rámečky najednou)
        storage = rd(d, "bDeviceClass") == "08" or any(rd(os.path.join(d, i), "bInterfaceClass") == "08"
                                                        for i in os.listdir(d) if i.startswith(n + ":")) or n in blk
        out.append({"vid": rd(d, "idVendor"), "pid": rd(d, "idProduct"), "name": name[:80], "port": n, "storage": storage})
    return out


def usb_storage_ids():
    """výrobce:model připojených USB úložišť – ty se Home Assistantu předat nesmí"""
    return {f'{u["vid"]}:{u["pid"]}' for u in usb_devices() if u.get("storage")}


def hypervisor():
    """Holbox ve virtuálním stroji: "vmware" / "kvm" / "other" / "" (fyzický počítač) – pro radu, jak zapnout vnořenou virtualizaci."""
    if not re.search(r"^flags\s*:.*\bhypervisor\b", open("/proc/cpuinfo").read(), re.M):
        return ""
    try:
        vendor = (open("/sys/class/dmi/id/sys_vendor").read() + open("/sys/class/dmi/id/product_name").read()).upper()
    except OSError:
        vendor = ""
    return "vmware" if "VMWARE" in vendor else "kvm" if "QEMU" in vendor or "KVM" in vendor else "other"


def apps_checks():
    cpu = open("/proc/cpuinfo").read()
    st = net_state()
    phys = (st.get("bridge_ports") or [st["iface"]])[0]
    vm = psutil.virtual_memory()
    return {"kvm": os.path.exists("/dev/kvm"), "vt": bool(re.search(r"\b(vmx|svm)\b", cpu)), "vm": hypervisor(),
            "mem_total": vm.total, "mem_avail": vm.available, "cpus": psutil.cpu_count(),
            "bridge": os.path.isdir("/sys/class/net/br0/bridge"), "iface": phys,
            "wifi": os.path.isdir(f"/sys/class/net/{phys}/wireless"), "net_managed": st["managed_by_archa"],
            "net_pending": st["pending"], "mode": st["mode"], "address": st["address"]}


@app.get("/api/apps")
@login_required
def api_apps():
    ps = [{"name": p["name"], "label": p.get("label", p["name"]), "avail": cap_avail(p)} for p in pools() if p["health"] in ("ONLINE", "DEGRADED")]
    try:
        cat = priv("app", cmd="status")["status"]
    except CmdError as e:                            # aplikace z katalogu nesmí shodit stránku s Home Assistantem
        cat = {"error": str(e)}
    return jsonify({"now": time.time(), "checks": apps_checks(), "pools": ps, "usb": usb_devices(),
                    "ha": priv("vm", cmd="status", name=VM_NAME)["status"], "catalog": cat})


@app.post("/api/apps/app")
@login_required
def api_apps_app():
    """Aplikace z katalogu (Immich, Syncthing): install / update / start / stop / restart / remove."""
    d = request.get_json() or {}
    act, name = d.get("action"), str(d.get("app", ""))
    need(act in ("install", "update", "start", "stop", "restart", "remove"), "neznámá akce")
    kw = {}
    if act == "install":
        kw = {"pool": str(d.get("pool") or ""), "folders": [{"dataset": str(f.get("dataset", "")), "role": str(f.get("role", "")),
              "create": bool(f.get("create"))} for f in (d.get("folders") or [])[:12] if isinstance(f, dict)]}
    if act == "remove":
        need(d.get("confirm") == name, f"pro odinstalaci napiš {name}")
        kw = {"data": bool(d.get("data"))}
    r = priv("app", cmd=act, app=name, **kw)
    need(r.get("rc", 0) == 0, (r.get("err") or "akce selhala").strip()[-300:])
    return jsonify({"ok": True})


@app.post("/api/apps/env")
@login_required
def api_apps_env():
    d = request.get_json() or {}
    act = d.get("action")
    need(act in ("start", "stop", "restart", "remove"), "neznámá akce")
    if act == "remove":
        need(d.get("confirm") == "aplikace", "pro odebrání napiš aplikace")
    r = priv("app_env", cmd=act)
    need(r.get("rc", 0) == 0, (r.get("err") or "akce selhala").strip()[-300:])
    return jsonify({"ok": True})


def cap_avail(p):
    return max(0, p.get("usable", p["size"]) - p.get("usable_used", p["alloc"]))


@app.post("/api/apps/bridge")
@login_required
def api_apps_bridge():
    st = net_state()
    need(not st["pending"], "čeká se na potvrzení předchozí změny sítě")
    need(not os.path.isdir("/sys/class/net/br0"), "most už existuje")
    priv("net_bridge", iface=st["iface"], seconds=NET_ROLLBACK_SEC)
    save_json(NET_PENDING, {"deadline": int(time.time()) + NET_ROLLBACK_SEC, "new_ip": None,
                            "old_ip": st["address"].split("/")[0], "mode": "bridge"})
    os.chmod(NET_PENDING, 0o644)
    return jsonify({"ok": True, "pending": True, "seconds": NET_ROLLBACK_SEC})


@app.post("/api/apps/ha")
@login_required
def api_apps_ha():
    d = request.get_json() or {}
    act = d.get("action")
    keys = {"install": ("pool", "ram_mb", "cpus", "disk_gb", "usb", "autostart"),
            "settings": ("ram_mb", "cpus", "usb", "autostart", "snapshots"),
            "rollback": ("snap",), "snap_delete": ("snap",), "uninstall": ("data",)}
    if act in ("start", "stop", "restart", "snapshot", "snap_delete_auto", *keys):
        if act == "uninstall":
            need(d.get("confirm") == "homeassistant", "pro odinstalaci napiš homeassistant")
        if act in ("install", "settings") and d.get("usb"):
            bad = usb_storage_ids()
            need(not any(f'{u.get("vid")}:{u.get("pid")}' in bad for u in d["usb"] if isinstance(u, dict)),
                 "USB disk nebo rámeček s diskem nejde předat Home Assistantu – NAS by o disk přišel")
        r = priv("vm", cmd=act, name=VM_NAME, **{k: d.get(k) for k in keys.get(act, ())})
        need(r.get("rc", 0) == 0, (r.get("err") or "akce selhala").strip()[-300:])
        return jsonify(r)
    if act == "backup_share":
        with _cfg_write_lock:                       # zapisuje sdílení a uživatele – ne souběžně s jejich úpravou
            return jsonify(ha_backup_share(d.get("pool")))
    raise CmdError("neznámá akce")


def ha_backup_share(pool):
    """Složka HA-zalohy + uživatel homeassistant s náhodným heslem – pro „Síťové úložiště“ v Home Assistantu."""
    need(pool in [p["name"] for p in pools()], "neznámý pool")
    ds, user, share = f"{pool}/HA-zalohy", "homeassistant", "HA-zalohy"
    if ds not in [x["name"] for x in datasets()]:
        run("zfs", "create", "-o", "compression=lz4", "-o", "snapdir=visible", ds)
    pw = secrets.token_urlsafe(12).replace("-", "x").replace("_", "y")
    us = load_json(USERS, [])
    if user not in [u["name"] for u in users()]:
        need(run("getent", "passwd", user, check=False).strip() == "", "v systému už je účet homeassistant")
        ensure_group()
        run("useradd", "--no-create-home", "--shell", "/usr/sbin/nologin", "--gid", SMB_GROUP, "--comment", "Home Assistant – zálohy", user)
        us.append({"name": user, "desc": "Home Assistant – zálohy", "created": int(time.time())})
        save_json(USERS, us)
    set_smb_password(user, pw)
    run("smbpasswd", "-e", user, check=False)
    shares = [x for x in load_json(SHARES, []) if x["name"] != share]
    shares.append({"name": share, "dataset": ds, "comment": "Zálohy Home Assistantu", "smb": True, "nfs": False,
                   "readonly": False, "guest": False, "nfs_clients": lan_subnet(),
                   "access": {"mode": "custom", "users": {user: "rw"}}})
    priv("share_perms", dataset=ds)
    save_json(SHARES, sorted(shares, key=lambda x: x["name"].lower()))
    apply_shares()
    return {"ok": True, "server": net_state()["address"].split("/")[0], "share": share, "user": user, "password": pw}


# ---------------------------------------------------------------- obnova disku aplikace / iSCSI ze zálohy
@app.get("/api/vol-restore")
@login_required
def api_vol_restore():
    r = priv("vol_restore", action="list", zvol=request.args.get("zvol", ""))
    r.pop("rc", None)
    return jsonify(r)


@app.post("/api/vol-restore")
@login_required
def api_vol_restore_start():
    d = request.get_json() or {}
    r = priv("vol_restore", action="start", zvol=str(d.get("zvol", "")), snap=str(d.get("snap", "")))
    need(r.get("rc") == 0, (r.get("err") or "obnovu se nepodařilo spustit").strip())
    return jsonify({"ok": True})


@app.post("/api/vol-restore/drop")
@login_required
def api_vol_restore_drop():
    d = request.get_json() or {}
    priv("vol_restore", action="drop_old", zvol=str(d.get("zvol", "")), old=str(d.get("old", "")))
    return jsonify({"ok": True})


# Odkazy na ostatní části webu (až na konci souboru – části se navzájem volají,
# import tady funguje v libovolném pořadí načtení).
from archaweb.hw import ups_int
from archaweb.shares import apply_shares, datasets, users
from archaweb.storage import pools
from archaweb.system import NET_PENDING, NET_ROLLBACK_SEC, lan_subnet, net_state
from archaweb.users import ensure_group, set_smb_password
