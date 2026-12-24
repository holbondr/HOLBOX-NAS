# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – web: zálohování."""
import json
import os
import re
import secrets
import socket
import time
from datetime import datetime
from flask import jsonify, request
from archaweb.core import (APP_DIR, CONF_DIR, CmdError, DATASET_RE, app, config, load_json, login_required, need, priv,
    run, save_json)


# ---------------------------------------------------------------- zálohování

BACKUP_JOBS = os.path.join(CONF_DIR, "backup.json")
CLOUD_HIST = "/var/lib/archa-nas/cloud-usage.json"     # velikost cloudové zálohy v čase (zapisuje backup.py)
B2_PRICE = 6.95                                        # USD za TB a měsíc (výchozí odhad – uživatel ho může změnit)
B2_BUCKET_RE = re.compile(r"^[A-Za-z0-9-]{6,50}$")
B2_PREFIX_RE = re.compile(r"^holbox/[A-Za-z0-9._-]{1,64}(/[A-Za-z0-9._-]{1,64}){0,3}$")


def b2_prefix(source):
    """Výchozí místo zálohy v bucketu: holbox/<název NASu>/<složka>."""
    clean = lambda x: re.sub(r"[^A-Za-z0-9._-]", "_", x)[:64] or "nas"
    return f"holbox/{clean(socket.gethostname())}/{clean(source.replace('/', '_'))}"
HOST_ADDR_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9.-]{0,252})$")
USER_RE = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")


_BK = None


def bk():
    """Modul backup.py ze stejné složky (plánování, stav) – načte se jednou (aktualizace stejně restartuje web)."""
    global _BK
    if _BK is not None:
        return _BK
    import importlib.util
    spec = importlib.util.spec_from_file_location("archa_backup", os.path.join(APP_DIR, "backup.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    _BK = m
    return m


def backup_pubkey():
    try:
        return priv("backup_key").get("pub", "")
    except CmdError:
        return ""


def ntfs_disks():
    """Disky pro zálohu NTFS: ne systémové, ne v poolu, nepřipojené; s oddíly NTFS (nebo k naformátování)."""
    data = json.loads(run("lsblk", "-J", "-b", "-o", "NAME,PATH,SIZE,MODEL,SERIAL,TYPE,TRAN,MOUNTPOINT,FSTYPE,UUID,LABEL"))
    inpool = set()
    for p in pools():
        inpool |= {resolve(x) for x in pool_devices(pool_status(p["name"]))}
    sysd = {d["path"] for d in disk_info() if d["system"]}
    out = []
    for b in data["blockdevices"]:
        if b["type"] != "disk" or b["name"].startswith(("zd", "loop", "sr")) or b["path"] in sysd or b["path"] in inpool:
            continue
        parts = b.get("children") or []
        if b.get("mountpoint") or any(c.get("mountpoint") and not c["mountpoint"].startswith("/run/archa-nas/zaloha/") for c in parts):
            continue
        out.append({"dev": b["path"], "size": int(b["size"]), "model": (b.get("model") or "").strip(),
                    "serial": (b.get("serial") or "").strip(), "usb": (b.get("tran") or "") == "usb",
                    "zfs": any(c.get("fstype") == "zfs_member" for c in parts) or b.get("fstype") == "zfs_member",
                    "parts": [{"path": c["path"], "size": int(c["size"]), "uuid": c.get("uuid") or "", "label": c.get("label") or ""}
                              for c in parts if c.get("fstype") == "ntfs" and c.get("uuid")]})
    return out


@app.get("/api/backup")
@login_required
def api_backup():
    b = bk()
    st = load_json(b.STATE, {})
    jobs = []
    have = [p["name"] for p in pools()]
    imp = None
    hist = load_json(CLOUD_HIST, {})
    for j in load_json(BACKUP_JOBS, []):
        x = dict(j)
        x["state"] = st.get(j["id"], {})
        x["running"] = b.is_running(j["id"])
        last = x["state"].get("start") or j.get("created") or int(time.time())
        nxt = b.next_run(j, max(datetime.fromtimestamp(last), datetime.now()))
        x["next"] = int(nxt.timestamp()) if nxt else None
        if j["type"] == "ntfs":
            x["present"] = os.path.exists(f"/dev/disk/by-uuid/{j.get('ntfs_uuid', '')}")
        elif j["type"] == "b2":
            x["cloud_hist"] = (hist.get(j["id"]) if isinstance(hist, dict) else None) or []
        elif j["type"] == "local":
            if j["target_pool"] in have:
                x["present"] = True
            else:
                if not os.path.exists(f"/dev/disk/by-label/{j['target_pool']}"):
                    x["present"] = False             # disk s tímto poolem není zapojený – nesken disků (budí je)
                else:
                    imp = imp if imp is not None else [p["name"] for p in importable()]
                    x["present"] = j["target_pool"] in imp
        jobs.append(x)
    try:
        nd = ntfs_disks()
    except (CmdError, ValueError, KeyError):
        nd = []
    return jsonify({"jobs": jobs, "pools": have, "datasets": [d["name"] for d in datasets()],
                    "pubkey": backup_pubkey(), "host": socket.gethostname(), "ntfs_disks": nd, "b2_price": B2_PRICE,
                    "no_backup": [x for x in (config().get("no_backup") or []) if isinstance(x, str)]})


@app.post("/api/backup/ntfs-format")
@login_required
def api_backup_ntfs_format():
    d = request.get_json() or {}
    dev = str(d.get("dev", ""))
    need(dev in [x["dev"] for x in ntfs_disks()], "disk není k dispozici (systémový, v poolu nebo připojený)")
    r = priv("backup_ntfs_format", dev=dev, confirm=d.get("confirm"), label=d.get("label") or "HOLBOX-ZALOHA")
    return jsonify({"ok": True, "uuid": r.get("uuid"), "label": r.get("label")})


@app.post("/api/backup")
@login_required
def api_backup_save():
    d = request.get_json() or {}
    jobs = load_json(BACKUP_JOBS, [])
    old = next((j for j in jobs if j["id"] == d.get("id")), None) if d.get("id") else None
    cloud = None                                  # přístup k B2 – uloží se (přes pomocníka) až po kontrole celé úlohy
    name = re.sub(r"[<>\r\n]", "", str(d.get("name", ""))).strip()[:60]
    need(name, "zadej název úlohy")
    check_dataset(d.get("source", ""))
    typ = d.get("type")
    need(typ in ("local", "ssh", "rsync", "ntfs", "b2"), "neznámý typ cíle")
    j = {"id": old["id"] if old else secrets.token_hex(4), "name": name, "source": d["source"], "type": typ,
         "created": old.get("created") if old else int(time.time()), "enabled": bool(d.get("enabled", True)),
         "notify_ok": bool(d.get("notify_ok"))}
    if old and old["source"] != j["source"]:
        raise CmdError("zdroj existující úlohy nejde změnit – vytvoř novou úlohu")
    if typ in ("local", "ntfs"):
        j.update(detach=bool(d.get("detach")), on_connect=bool(d.get("on_connect")))
    if typ == "b2":
        bucket = str(d.get("bucket") or "").strip()
        need(B2_BUCKET_RE.match(bucket), "název bucketu: 6–50 znaků – jen malá písmena, číslice a pomlčky, bez mezer (např. holbox-zaloha-novak-2026)")
        prefix = str(d.get("prefix") or "").strip() or (old.get("prefix") if old and old.get("type") == "b2" else "") or b2_prefix(d["source"])
        need(B2_PREFIX_RE.match(prefix), "neplatné umístění zálohy v bucketu")
        dup = next((x for x in jobs if x["id"] != j["id"] and x.get("type") == "b2" and x.get("bucket") == bucket and x.get("prefix") == prefix), None)
        need(not dup, f"na toto místo v bucketu už zálohuje úloha „{dup['name'] if dup else ''}“")
        try:
            km, lim, price = int(d.get("keep_monthly") if d.get("keep_monthly") not in (None, "") else 12), float(d.get("limit_up") or 0), float(d.get("price") or B2_PRICE)
            budget = float(d.get("budget") or 0)
        except (TypeError, ValueError):
            raise CmdError("neplatné číslo v nastavení")
        need(0 <= km <= 60, "měsíčních verzí 0–60")
        need(0 <= lim <= 10000 and 0 < price <= 1000 and 0 <= budget <= 100000, "neplatný limit, cena nebo měsíční limit")
        j.update(bucket=bucket, prefix=prefix, keep_monthly=km, limit_up=int(lim * 1024), price=round(price, 2), budget=round(budget, 2))
        changed = not old or old.get("type") != "b2" or old.get("bucket") != bucket or old.get("prefix") != prefix
        if changed or d.get("key_id") or d.get("app_key") or d.get("password"):
            mode = str(d.get("mode") or ("new" if changed else "keep"))
            need(mode in ("new", "existing", "keep"), "neznámý způsob")
            cloud = dict(id=j["id"], mode=mode, key_id=str(d.get("key_id") or ""), app_key=str(d.get("app_key") or ""),
                         password=str(d.get("password") or ""), bucket=bucket, prefix=prefix)
    elif typ == "ntfs":
        uuid = str(d.get("ntfs_uuid", ""))
        parts = {x["uuid"]: (x, dd) for dd in ntfs_disks() for x in dd["parts"]}
        need(re.match(r"^[0-9A-Fa-f]{8,16}$", uuid) and (uuid in parts or (old and old.get("ntfs_uuid") == uuid)),
             "vyber disk s NTFS (nebo ho naformátuj)")
        if uuid in parts:
            x, dd = parts[uuid]
            j["ntfs_label"] = (x["label"] or dd["model"] or "disk")[:40]
            j["ntfs_size"] = x["size"]
        elif old:
            j["ntfs_label"], j["ntfs_size"] = old.get("ntfs_label", ""), old.get("ntfs_size", 0)
        j["ntfs_uuid"] = uuid
        folder = old.get("folder") if old and old.get("type") == "ntfs" else None
        if not folder:
            folder = re.sub(r'[/\\:*?"<>|\x00-\x1f]', "_", name).strip(" .")[:60] or j["id"]
        j["folder"] = folder
    elif typ == "local":
        tp = d.get("target_pool", "")
        ok_pools = [p["name"] for p in pools()] + ([old["target_pool"]] if old and old.get("target_pool") else []) \
            + ([p["name"] for p in importable()] if d.get("detach") else [])
        need(tp in ok_pools, "vyber cílový pool")
        need(tp != d["source"].split("/")[0], "cíl musí být v jiném poolu než zdroj (jiné disky)")
        td = (d.get("target_dataset") or "").strip()
        need(not td or (DATASET_RE.match(td) and td.startswith(tp + "/")), f"cílová složka musí začínat {tp}/")
        troot = td or f"{tp}/{d['source'].replace('/', '_')}"
        for o in jobs:                              # dvě úlohy do stejného (nebo vnořeného) cíle by si přepisovaly zálohy
            if o.get("id") == j.get("id") or o.get("type") != "local":
                continue
            ot = o.get("target_dataset") or f"{o.get('target_pool')}/{str(o.get('source', '')).replace('/', '_')}"
            need(not (ot == troot or ot.startswith(troot + "/") or troot.startswith(ot + "/")),
                 f"do tohoto cíle už zálohuje úloha „{o.get('name', '')}“ – zvol jiný cílový pool nebo složku")
        j.update(target_pool=tp, target_dataset=td)
    else:
        host, user = (d.get("host") or "").strip(), (d.get("user") or "root").strip()
        need(HOST_ADDR_RE.match(host), "zadej adresu cílového serveru (IP nebo název)")
        need(USER_RE.match(user), "neplatné uživatelské jméno")
        try:
            port = int(d.get("port") or 22)
        except ValueError:
            port = 0
        need(0 < port < 65536, "neplatný port")
        j.update(host=host, user=user, port=port)
        if typ == "ssh":
            td = (d.get("target_dataset") or "").strip()
            need(DATASET_RE.match(td) and "/" in td, "cílová složka na druhém NASu, např. POOL1/zaloha-" + socket.gethostname())
            j["target_dataset"] = td
            # stejná složka na stejný cíl (i spárovaný Holbox pod jinou adresou – LAN / Tailscale) = dvě úlohy by se praly
            pr = {x.get("host"): (x.get("name"), x.get("root")) for x in config().get("pairs_out", []) if x.get("root")}
            dest = lambda h: pr.get(h) or h
            dup = next((x for x in jobs if x["id"] != j["id"] and x.get("type") == "ssh" and dest(x.get("host")) == dest(host)
                        and (x.get("target_dataset") == td or x.get("source") == j["source"])), None)
            need(not dup, f"tahle složka se na tento cíl už zálohuje – úloha „{dup['name'] if dup else ''}“; uprav raději ji")
            # překryv: záloha celého poolu už obsahuje všechny jeho složky (a naopak) → data by na cíli byla dvakrát
            src = j["source"]
            over = next((x for x in jobs if x["id"] != j["id"] and x.get("type") == "ssh" and dest(x.get("host")) == dest(host)
                         and (x["source"].startswith(src + "/") or src.startswith(x["source"] + "/"))), None)
            if over:
                lab = config().get("pool_labels", {})
                nice = lambda ds: " / ".join([lab.get(ds.split("/")[0], ds.split("/")[0])] + ds.split("/")[1:])   # jak v Holboxu (POOL / Fotky)
                inner, outer = (src, over["source"]) if src.startswith(over["source"] + "/") else (over["source"], src)
                inner, outer = nice(inner), nice(outer)
                raise CmdError(f"složka {inner} je součástí zálohy {outer} (úloha „{over['name']}“) – na tento Holbox by šla dvakrát. "
                               f"Zálohuj buď celé {outer}, nebo jen jednotlivé složky.")
        else:
            path = (d.get("path") or "").strip()
            need(re.match(r"^/[A-Za-z0-9_./-]+$", path) and ".." not in path, "cílová cesta, např. /volume1/zaloha (bez mezer)")
            j["path"] = path
    sch = d.get("schedule") or {}
    kind = sch.get("kind", "manual")
    need(kind in ("manual", "daily", "weekly"), "neznámý plán")
    tm = sch.get("time") or "02:00"
    need(re.match(r"^([01]\d|2[0-3]):[0-5]\d$", tm), "čas ve tvaru HH:MM")
    dow = int(sch.get("dow") or 0)
    need(0 <= dow <= 6, "neplatný den")
    j["schedule"] = {"kind": kind, "time": tm, "dow": dow}
    keep = int(d.get("keep") or 7)
    need(1 <= keep <= 365, "počet verzí 1–365")
    j["keep"] = keep
    if cloud:
        priv("cloud_set", **cloud)
    jobs = [x for x in jobs if x["id"] != j["id"]] + [j]
    save_json(BACKUP_JOBS, sorted(jobs, key=lambda x: x["name"].lower()))
    return jsonify({"ok": True, "id": j["id"]})


def backup_job(jid):
    j = next((x for x in load_json(BACKUP_JOBS, []) if x["id"] == jid), None)
    need(j, "neznámá úloha")
    return j


@app.delete("/api/backup")
@login_required
def api_backup_delete():
    d = request.get_json() or {}
    j = backup_job(d.get("id", ""))
    need(not bk().is_running(j["id"]), "úloha právě běží")
    if j.get("type") == "b2" and d.get("purge"):
        priv("cloud_purge", id=j["id"], confirm=str(d.get("confirm", "")))   # smaže zálohu z bucketu na pozadí
    save_json(BACKUP_JOBS, [x for x in load_json(BACKUP_JOBS, []) if x["id"] != j["id"]])
    if j.get("type") == "b2":
        priv("cloud_drop", id=j["id"])               # přístup k B2 smazat z NASu – zálohy v cloudu zůstávají
    # pomocné snapshoty úlohy ve zdroji (základ přírůstku) – zálohy na cíli zůstávají
    for line in run("zfs", "list", "-H", "-o", "name", "-t", "snapshot", "-d", "1", j["source"], check=False).split():
        if f"@zaloha-{j['id']}_" in line:
            run("zfs", "destroy", "-r", line, check=False)
    return jsonify({"ok": True})


@app.post("/api/backup/<jid>/run")
@login_required
def api_backup_run(jid):
    j = backup_job(jid)
    need(not bk().is_running(jid), "úloha už běží")
    r = priv("backup_run", id=j["id"])
    need(r.get("rc") == 0 or "already loaded" not in (r.get("err") or ""), "úloha už běží")      # dvojklik
    need(r.get("rc") == 0, (r.get("err") or "spuštění selhalo").strip())
    return jsonify({"ok": True})


@app.get("/api/backup/<jid>/log")
@login_required
def api_backup_log(jid):
    backup_job(jid)
    try:
        lines = open(f"/var/log/archa-nas-backup/{jid}.log", errors="replace").read().splitlines()[-300:]
    except OSError:
        lines = []
    return jsonify({"log": "\n".join(lines)})


@app.post("/api/backup/key")
@login_required
def api_backup_key():
    return jsonify({"pubkey": priv("backup_key", create=True).get("pub", "")})


@app.post("/api/backup/test")
@login_required
def api_backup_test():
    """Zkouška spojení s cílem (SSH klíč, zfs / rsync na druhé straně)."""
    d = request.get_json() or {}
    need(backup_pubkey(), "nejdřív vytvoř klíč NASu")
    host, user = (d.get("host") or "").strip(), (d.get("user") or "root").strip()
    need(HOST_ADDR_RE.match(host) and USER_RE.match(user), "zadej adresu a uživatele")
    try:
        port = int(d.get("port") or 22)
    except ValueError:
        port = 0
    p = priv("backup_test", host=host, user=user, port=port)
    out, err = p.get("out", ""), p.get("err", "")
    need(p.get("rc") != 124, "cíl neodpovídá (časový limit)")
    need("SPOJENI-OK" in out, "spojení selhalo: " + (err.strip()[-300:] or "neznámá chyba")
         + (" – vlož veřejný klíč NASu na cíl do ~/.ssh/authorized_keys" if "Permission denied" in err else ""))
    if d.get("type") == "ssh":
        need(out.startswith("zfs-"), "spojení funguje, ale na cíli není ZFS – zvol typ rsync")
        return jsonify({"ok": True, "msg": "Spojení funguje, na cíli je " + out.splitlines()[0]})
    need("RSYNC-OK" in out, "spojení funguje, ale na cíli chybí rsync")
    return jsonify({"ok": True, "msg": "Spojení funguje, rsync na cíli je k dispozici"})


@app.post("/api/backup/cloud-check")
@login_required
def api_backup_cloud_check():
    """Ověřit klíč a bucket B2 a najít zálohy Holboxu, které tam už jsou (obnova na novém NASu)."""
    d = request.get_json() or {}
    r = priv("cloud_check", key_id=str(d.get("key_id") or ""), app_key=str(d.get("app_key") or ""), bucket=str(d.get("bucket") or ""))
    src = str(d.get("source") or "")
    return jsonify({"ok": True, "repos": r.get("repos", []), "default": b2_prefix(src) if src else ""})


@app.post("/api/backup/<jid>/cloud")
@login_required
def api_backup_cloud(jid):
    """Cloudová záloha: snapshots (verze) · open · restore · close · usage."""
    j = backup_job(jid)
    need(j.get("type") == "b2", "úloha nezálohuje do cloudu")
    d = request.get_json() or {}
    act = str(d.get("action", ""))
    need(act in ("snapshots", "open", "restore", "close", "usage"), "neznámá akce")
    return jsonify(priv("cloud_view", action=act, id=jid, snap=str(d.get("snap", "")), view=str(d.get("view", "")), path=str(d.get("path", ""))))


# ---------------------------------------------------------------- Procházet a obnovit – záloha na USB disk / jiný pool

def local_job(jid):
    j = next((x for x in load_json(BACKUP_JOBS, []) if x.get("id") == jid), None)
    need(j and j.get("type") == "local", "procházet jde jen zálohu na disk se ZFS")
    return j, j.get("target_dataset") or f"{j['target_pool']}/{j['source'].replace('/', '_')}"


@app.get("/api/backup/<jid>/versions")
@login_required
def api_backup_versions(jid):
    """Složky v záloze (kořen = zálohovaná složka, pod ní podsložky) a jejich verze, nejnovější první."""
    j, troot = local_job(jid)
    if j["target_pool"] not in [p["name"] for p in pools()]:
        present = os.path.exists(f"/dev/disk/by-label/{j['target_pool']}") and j["target_pool"] in [p["name"] for p in importable()]
        return jsonify({"attached": False, "present": present, "folders": []})
    fs = run("zfs", "list", "-Hp", "-r", "-t", "filesystem", "-o", "name,keystatus", troot, check=False).splitlines()
    snaps = run("zfs", "list", "-Hp", "-r", "-t", "snapshot", "-o", "name,creation,refer", "-s", "creation", troot, check=False).splitlines()
    have = {d["name"] for d in datasets()}
    out = []
    for line in fs:
        n, _, ks = line.partition("\t")
        vers = [{"snap": x.split("\t")[0], "t": int(x.split("\t")[1]), "size": int(x.split("\t")[2])}
                for x in snaps if x.split("@")[0] == n and x.count("\t") == 2]
        orig = j["source"] + n[len(troot):]
        if vers:
            out.append({"ds": n, "orig": orig, "orig_exists": orig in have, "locked": ks not in ("-", "available", ""),
                        "versions": vers[::-1]})
    return jsonify({"attached": True, "present": True, "folders": out})


@app.post("/api/backup/<jid>/view")
@login_required
def api_backup_view(jid):
    """attach (připojit odpojitelný disk) · open (verze jen pro čtení) · restore (do původní složky) · close."""
    local_job(jid)
    d = request.get_json() or {}
    act = str(d.get("action", ""))
    need(act in ("attach", "open", "restore", "close"), "neznámá akce")
    return jsonify(priv("backup_view", action=act, id=jid, snap=str(d.get("snap", "")), view=str(d.get("view", "")),
                        path=str(d.get("path", ""))))


# Odkazy na ostatní části webu (až na konci souboru – části se navzájem volají,
# import tady funguje v libovolném pořadí načtení).
from archaweb.shares import check_dataset, datasets
from archaweb.storage import disk_info, importable, pool_devices, pool_status, pools, resolve
