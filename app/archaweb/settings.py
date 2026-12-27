# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – web: záloha a obnova nastavení."""
import json
import os
import re
import socket
import time
from datetime import datetime
from flask import jsonify, request
from werkzeug.security import check_password_hash
from archaweb.core import (CONF, CmdError, DATASET_RE, GROUPS, NAME_RE, SHARES, SMB_GROUP, SMB_USER, SNAPCONF,
    UQUOTA, USERS, VERSION, app, config, load_json, login_required, need, need_password, new_session_gen, priv, run, save_json,
    sh)


def qr_svg(data):
    import qrcode
    import qrcode.image.svg
    img = qrcode.make(data, image_factory=qrcode.image.svg.SvgPathImage, box_size=8, border=2)
    return img.to_string(encoding="unicode") if hasattr(img, "to_string") else img.to_string().decode()


@app.post("/api/settings/backup")
@login_required
def api_settings_backup():
    """Soubor obsahuje otisky hesel, klíče a tokeny → jen po zadání hesla správce (i s ukradenou relací ne)."""
    from flask import Response
    need_password(request.get_json(silent=True))
    data, name = settings_backup_bytes()
    return Response(data, mimetype="application/gzip", headers={
        "Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


def settings_backup_bytes():
    """Záloha nastavení (tar.gz): /etc/mininas bez tajného klíče relací a TLS klíče (vč. Telegramu),
    okno údržby, síť (systemd-networkd), účet SMB a manifest s přehledem poolů a složek. Data v poolech NE."""
    import io
    import tarfile
    host, now = socket.gethostname(), datetime.now()
    buf = io.BytesIO()

    def add(name, data, mode=0o600):
        data = data.encode() if isinstance(data, str) else data
        ti = tarfile.TarInfo(name)
        ti.size, ti.mtime, ti.mode = len(data), int(now.timestamp()), mode
        tar.addfile(ti, io.BytesIO(data))

    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        c = {k: v for k, v in config().items() if k != "secret"}
        add("etc/mininas/config.json", json.dumps(c, indent=2, ensure_ascii=False))
        for p in (SHARES, SNAPCONF, USERS, GROUPS, UQUOTA, BACKUP_JOBS, ISCSI):
            if os.path.exists(p):
                add("etc" + p[4:], open(p, "rb").read())
        import base64
        try:
            k = priv("backup_key", export=True)
            if k.get("priv"):
                add("etc/mininas/backup_ssh/id_ed25519", base64.b64decode(k["priv"]))
                add("etc/mininas/backup_ssh/id_ed25519.pub", k["pub"] + "\n", 0o644)
        except CmdError:
            pass
        add("state/maint.json", json.dumps(maint_conf()), 0o644)   # platné okno údržby (i výchozí)
        if os.path.exists(POWER_CONF):
            add("state/power.json", json.dumps(load_json(POWER_CONF, {})), 0o644)   # plán zapnutí a vypnutí
        try:                                                        # aplikace (VM): nastavení + UEFI paměť, disk je v poolu
            vms = priv("vm_backup").get("vms") or {}
            if vms:
                add("state/vm.json", json.dumps(vms))
        except CmdError:
            pass
        try:
            ca = priv("tls", action="export")                       # CA NASu: po přeinstalaci jí zařízení dál věří
            add("etc/archa-nas/ca.crt", base64.b64decode(ca["crt"]), 0o644)
            add("etc/archa-nas/ca.key", base64.b64decode(ca["key"]))
            add("etc/archa-nas/ca.json", json.dumps(ca.get("meta") or {}), 0o644)
        except CmdError:
            pass
        if os.path.isdir("/etc/systemd/network"):
            for f in sorted(os.listdir("/etc/systemd/network")):
                if f.startswith("10-archa-") and f.endswith(".network"):
                    add("etc/systemd/network/" + f, open(os.path.join("/etc/systemd/network", f), "rb").read(), 0o644)
        try:
            pdb = priv("passdb_export")
            add("samba/smbpasswd.txt", pdb["text"])
            if pdb.get("ftp"):                                      # otisky hesel pro FTP/SFTP (jen uživatelé NASu)
                add("samba/ftp-hashes.json", json.dumps(pdb["ftp"]))
        except CmdError:
            pass
        add("manifest.json", json.dumps({
            "product": "Holbox NAS Home", "version": VERSION, "hostname": host, "timezone": tz_current(),
            "created": now.isoformat(timespec="seconds"),
            "pools": [{k: p.get(k) for k in ("name", "label", "health", "size")} for p in pools()],
            "datasets": [{k: d[k] for k in ("name", "quota", "compression", "mountpoint", "snapdir")} for d in datasets()],
            "zpool_status": run("zpool", "status", "-P", check=False),
            "note": "Jen nastavení – data v poolech v záloze nejsou. Obsahuje otisky hesel, uchovávej v bezpečí.",
        }, indent=2, ensure_ascii=False), 0o644)
    return buf.getvalue(), f"holbox-nastaveni_{host}_{now.strftime('%Y-%m-%d_%H-%M')}.tar.gz"


RESTORE_PARTS = ("account", "labels", "shares", "snapshots", "smb", "backup", "telegram", "mail", "maint", "power", "tz", "ups", "iscsi", "tls", "apps", "net")


def read_backup(fileobj):
    """Načte zálohu z /api/settings/backup do paměti (nic se nerozbaluje na disk) – jen známé soubory."""
    import tarfile
    files = {}
    try:
        with tarfile.open(fileobj=fileobj, mode="r:gz") as tar:
            for m in tar.getmembers():
                ok = m.name in ("manifest.json", "etc/mininas/config.json", "etc/mininas/shares.json",
                                "etc/mininas/snapshots.json", "samba/passdb.tdb", "samba/smbpasswd.txt", "samba/ftp-hashes.json", "etc/mininas/users.json",
                                "etc/mininas/groups.json", "etc/mininas/userquota.json",
                                "etc/mininas/backup.json", "etc/mininas/backup_ssh/id_ed25519",
                                "etc/mininas/backup_ssh/id_ed25519.pub", "state/maint.json", "state/power.json",
                                "etc/archa-nas/ca.crt", "etc/archa-nas/ca.key", "etc/archa-nas/ca.json", "state/vm.json", "etc/mininas/iscsi.json") \
                    or re.match(r"^etc/systemd/network/10-archa-[A-Za-z0-9_.-]+\.network$", m.name)
                if ok and m.isfile() and m.size <= 4 * 1024 * 1024:
                    files[m.name] = tar.extractfile(m).read()
    except (tarfile.TarError, OSError, EOFError):
        raise CmdError("soubor není záloha Holbox NAS (.tar.gz)")
    try:
        man = json.loads(files["manifest.json"])
        need(man.get("product", "").startswith(("Holbox NAS", "Archa NAS")), "")
        js = lambda n, d: json.loads(files[n]) if n in files else d
        bk = {"manifest": man, "config": js("etc/mininas/config.json", {}),
              "shares": js("etc/mininas/shares.json", None), "snapshots": js("etc/mininas/snapshots.json", None),
              "users": js("etc/mininas/users.json", []), "backup": js("etc/mininas/backup.json", None),
              "groups": js("etc/mininas/groups.json", []), "userquota": js("etc/mininas/userquota.json", {}),
              "key": files.get("etc/mininas/backup_ssh/id_ed25519"), "pub": files.get("etc/mininas/backup_ssh/id_ed25519.pub"),
              "iscsi": js("etc/mininas/iscsi.json", None)}
    except (KeyError, ValueError, CmdError):
        raise CmdError("soubor není záloha Holbox NAS (chybí nebo je poškozený manifest)")
    bk["passdb"] = files.get("samba/passdb.tdb")             # do 1.8.x (pdbedit -e ho ale ukládal prázdný)
    bk["smbpasswd"] = files.get("samba/smbpasswd.txt")
    try:
        bk["ftp_hashes"] = json.loads(files["samba/ftp-hashes.json"]) if "samba/ftp-hashes.json" in files else None
    except ValueError:
        bk["ftp_hashes"] = None
    bk["ca"] = {"crt": files["etc/archa-nas/ca.crt"], "key": files["etc/archa-nas/ca.key"],
                "meta": files.get("etc/archa-nas/ca.json")} if "etc/archa-nas/ca.crt" in files and "etc/archa-nas/ca.key" in files else None
    try:
        bk["maint"] = json.loads(files["state/maint.json"]) if "state/maint.json" in files else None
    except ValueError:
        bk["maint"] = None
    try:
        bk["power"] = json.loads(files["state/power.json"]) if "state/power.json" in files else None
    except ValueError:
        bk["power"] = None
    netf = [v.decode() for k, v in files.items() if k.startswith("etc/systemd/network/")]
    try:
        bk["vms"] = json.loads(files["state/vm.json"]) if "state/vm.json" in files else None
    except ValueError:
        bk["vms"] = None
    bk["net"] = None
    if netf:                                   # síť jako hodnoty pro formulář (rozhraní se může jmenovat jinak)
        t = netf[0]
        g = lambda k: re.findall(rf"^{k}=(.+)$", t, re.M)
        bk["net"] = {"hostname": man.get("hostname", ""), "mode": "static" if g("Address") else "dhcp",
                     "address": (g("Address") or [""])[0], "gateway": (g("Gateway") or [""])[0], "dns": g("DNS")[:2]}
    return bk


@app.post("/api/settings/restore")
@login_required
def api_settings_restore():
    """Obnova ze zálohy. dry=1 → jen náhled obsahu; jinak obnoví vybrané části (parts=account,labels,…).
    Síť se tu neukládá – vrací se hodnoty, které web předvyplní do formuláře Síť (s 90s pojistkou)."""
    need((request.content_length or 0) <= 8 * 1024 * 1024, "soubor je příliš velký – to není záloha nastavení")
    pmeta = None
    if request.form.get("src_pool"):                     # záloha nastavení uložená na poolu (šifrovaná heslem správce)
        stream, pmeta = pool_backup(request.form["src_pool"], request.form.get("src_name", ""), request.form.get("bpw", ""))
        bk = read_backup(stream)
    else:
        f = request.files.get("file")
        need(f, "vyber soubor se zálohou")
        bk = read_backup(f.stream)
    man, cfg = bk["manifest"], bk["config"]
    have_pools = {p["name"] for p in pools()}
    have_ds = {d["name"] for d in datasets()}
    shares = bk["shares"] or []
    avail = {"account": bool(cfg.get("admin_hash")), "labels": "pool_labels" in cfg or "lang" in cfg or "disk_pos" in cfg or "disk_order" in cfg,
             "shares": bk["shares"] is not None, "snapshots": bk["snapshots"] is not None,
             "smb": bk["passdb"] is not None or bk["smbpasswd"] is not None, "backup": bk["backup"] is not None,
             "telegram": bool(isinstance(cfg.get("telegram"), dict) and cfg["telegram"].get("token")),
             "mail": bool(isinstance(cfg.get("mail"), dict) and cfg["mail"].get("user")),
             "maint": isinstance(bk["maint"], dict), "tls": bk["ca"] is not None,
             "power": isinstance(bk.get("power"), dict) and bool(bk["power"].get("rules")),
             "tz": isinstance(man.get("timezone"), str) and man.get("timezone") != tz_current() and man.get("timezone") in tz_list(),
             "ups": isinstance(cfg.get("ups"), dict) and bool(cfg["ups"].get("mode")),
             "iscsi": isinstance(bk.get("iscsi"), dict) and bool(bk["iscsi"].get("disks")),
             "apps": bool(isinstance(bk.get("vms"), dict) and bk["vms"]), "net": bk["net"] is not None}
    info = {"version": man.get("version"), "hostname": man.get("hostname"), "created": man.get("created"),
            "available": avail, "admin_user": cfg.get("admin_user"),
            "pools": [p.get("name") for p in man.get("pools", [])],
            "pools_missing": [p.get("name") for p in man.get("pools", []) if p.get("name") not in have_pools],
            "shares": [s.get("name") for s in shares],
            "shares_missing": [s.get("name") for s in shares if s.get("dataset") not in have_ds],
            "snapshots": sorted((bk["snapshots"] or {}).keys()), "net": bk["net"],
            "users": [SMB_USER] + [u.get("name") for u in bk["users"] if isinstance(u, dict) and u.get("name") != SMB_USER],
            "backups": [j.get("name") for j in (bk["backup"] or []) if isinstance(j, dict)],
            "telegram": {k: (cfg.get("telegram") or {}).get(k) for k in ("bot", "chat_name", "enabled")} if isinstance(cfg.get("telegram"), dict) else None,
            "mail": {k: (cfg.get("mail") or {}).get(k) for k in ("user", "to", "enabled")} if isinstance(cfg.get("mail"), dict) else None,
            "ups": {k: (cfg.get("ups") or {}).get(k) for k in ("enabled", "mode", "minutes")} if isinstance(cfg.get("ups"), dict) else None,
            "iscsi": [str(x.get("name")) for x in (bk.get("iscsi") or {}).get("disks", []) if isinstance(x, dict)] if isinstance(bk.get("iscsi"), dict) else [],
            "maint": bk["maint"], "power": bk.get("power"), "timezone": man.get("timezone"), "apps": sorted((bk.get("vms") or {}).keys()) if isinstance(bk.get("vms"), dict) else []}
    if request.form.get("dry") == "1":
        return jsonify(info)

    parts = [p for p in (request.form.get("parts") or "").split(",") if p in RESTORE_PARTS and avail.get(p)]
    need(parts, "vyber, co obnovit")
    need_password({"password": request.form.get("password", "")})   # mění účet, hesla, 2FA, klíče → jen se znalostí hesla
    done = []
    c = config()
    if "account" in parts:
        need(re.match(r"^(pbkdf2|scrypt):", cfg["admin_hash"]), "neplatný otisk hesla v záloze")
        c["admin_user"], c["admin_hash"] = str(cfg.get("admin_user") or c.get("admin_user", "admin"))[:64], cfg["admin_hash"]
        if re.fullmatch(r"[0-9a-f]{16}", str(cfg.get("nas_id", ""))):
            c["nas_id"] = cfg["nas_id"]                  # stejný Holbox – jeho zálohy na poolech jsou „vlastní“
        new_session_gen(c)
        t = cfg.get("totp")                                # 2FA patří k účtu: ze zálohy, nebo vypnuté
        if isinstance(t, dict) and re.fullmatch(r"[A-Z2-7]{32}", str(t.get("secret", ""))):
            c["totp"] = {"secret": t["secret"], "last": 0, "trust_gen": int(t.get("trust_gen", 0)) + 1, "since": t.get("since"),
                         "recovery": [h for h in t.get("recovery", []) if re.fullmatch(r"[0-9a-f]{64}", str(h))][:10]}
        else:
            c.pop("totp", None)
        done.append("account")
    if "labels" in parts:
        if isinstance(cfg.get("pool_labels"), dict):
            c["pool_labels"] = {k: re.sub(r"[<>\r\n]", "", str(v))[:40] for k, v in cfg["pool_labels"].items()}
        if cfg.get("lang") in ("en", "cs"):
            c["lang"] = cfg["lang"]
        if isinstance(cfg.get("disk_pos"), dict):
            c["disk_pos"] = {re.sub(r"[^\w .:-]", "", str(k))[:120]: {"pos": re.sub(r"[<>\r\n]", "", str(v.get("pos", "")))[:40],
                                                                   "byid": re.sub(r"[^\w.:-]", "", str(v.get("byid", "")))[:200]}
                             for k, v in cfg["disk_pos"].items() if isinstance(v, dict) and v.get("pos")}
        if isinstance(cfg.get("disk_order"), list):
            c["disk_order"] = [k for k in (re.sub(r"[^\w .:-]", "", str(x))[:120] for x in cfg["disk_order"][:256]) if k]
        if "disk_lock" in cfg:
            if cfg.get("disk_lock") is True:
                c["disk_lock"] = True
            else:
                c.pop("disk_lock", None)
        if isinstance(cfg.get("no_backup"), list):             # složky záměrně bez zálohy (Přehled je nehlásí)
            nb = [x for x in cfg["no_backup"][:500] if isinstance(x, str) and DATASET_RE.match(x)]
            if nb:
                c["no_backup"] = nb
            else:
                c.pop("no_backup", None)
        done.append("labels")
    save_json(CONF, c)
    if "shares" in parts:
        clean = []
        for s in shares:
            if not (isinstance(s, dict) and NAME_RE.match(str(s.get("name", ""))) and DATASET_RE.match(str(s.get("dataset", "")))):
                continue
            clients = str(s.get("nfs_clients") or lan_subnet())
            clean.append({"name": s["name"], "dataset": s["dataset"],
                          "comment": re.sub(r"[\r\n\[\]]", "", str(s.get("comment", "")))[:80],
                          "smb": bool(s.get("smb")), "nfs": bool(s.get("nfs")), "readonly": bool(s.get("readonly")),
                          "guest": bool(s.get("guest")), "audit": bool(s.get("audit")) and not s.get("timemachine"),
                          "trash": bool(s.get("trash")) and not s.get("timemachine"),
                          "timemachine": bool(s.get("timemachine")) and bool(s.get("smb")) and not s.get("readonly") and not s.get("guest"),
                          "tm_max": s.get("tm_max") if isinstance(s.get("tm_max"), int) and 0 <= s.get("tm_max") <= 1000000 else 0,
                          "dlna": bool(s.get("dlna")),
                          "nfs_clients": clients if re.match(r"^[0-9./*a-zA-Z-]+$", clients) else lan_subnet(),
                          "access": {"mode": "custom", "users": {u: v for u, v in ((s.get("access") or {}).get("users") or {}).items()
                                                                 if UNAME_RE.match(str(u)) and v in ("rw", "ro")},
                                     "groups": {g_: v for g_, v in ((s.get("access") or {}).get("groups") or {}).items()
                                                if GROUP_RE.match(str(g_)) and v in ("rw", "ro")},
                                     # doména: platí jen, když v ní NAS je (jinak se při použití přeskočí) – po připojení zase naskočí
                                     "ad": {a_: v for a_, v in ((s.get("access") or {}).get("ad") or {}).items()
                                            if AD_NAME_RE.match(str(a_)) and v in ("rw", "ro")}}
                          if (s.get("access") or {}).get("mode") == "custom" else {"mode": "all"}})
            if s.get("ftp_anon") in ("ro", "add", "rw"):
                clean[-1]["ftp_anon"] = s["ftp_anon"]
        have = {d["name"] for d in datasets()}
        for s in clean:
            if s["dataset"] in have:
                priv("share_perms", dataset=s["dataset"])
        save_json(SHARES, clean)
        c2 = load_json(CONF, {})                                 # FTP a SFTP patří ke sdílení
        for k in ("ftp_enabled", "ftp_plain", "sftp_enabled"):
            if isinstance(cfg.get(k), bool):
                c2[k] = cfg[k]
        if isinstance(cfg.get("sftp_port"), int) and 1024 <= cfg["sftp_port"] <= 65535:
            c2["sftp_port"] = cfg["sftp_port"]
        save_json(CONF, c2)
        apply_shares()
        done.append("shares")
    if "snapshots" in parts:
        pol = {}
        for ds, p in (bk["snapshots"] or {}).items():
            if DATASET_RE.match(ds) and isinstance(p, dict):
                h, dd = int(p.get("hourly") or 0), int(p.get("daily") or 0)
                if 0 <= h <= 168 and 0 <= dd <= 365 and (h or dd):
                    pol[ds] = {"hourly": h, "daily": dd}
        save_json(SNAPCONF, pol)
        done.append("snapshots")
    if "smb" in parts:
        # uživatelé ze zálohy: systémový účet musí existovat dřív, než se načtou hesla Samby
        us = load_json(USERS, [])
        for u in bk["users"]:
            n = str(u.get("name", "")) if isinstance(u, dict) else ""
            if not UNAME_RE.match(n) or n in RESERVED or n == SMB_USER:
                continue
            if run("getent", "passwd", n, check=False).strip() == "":
                ensure_group()
                run("useradd", "--no-create-home", "--shell", "/usr/sbin/nologin", "--gid", SMB_GROUP, "--comment", n, n, check=False)
            if n not in [x["name"] for x in us]:
                us.append({"name": n, "desc": re.sub(r"[<>:\r\n,]", "", str(u.get("desc", "")))[:60], "created": int(time.time())})
        save_json(USERS, us)
        known = {x["name"] for x in users()}             # skupiny a kvóty patří k uživatelům
        gl = [{"name": g["name"], "desc": re.sub(r"[<>\r\n]", "", str(g.get("desc", "")))[:60],
               "members": [m for m in g.get("members") or [] if m in known]}
              for g in (bk["groups"] if isinstance(bk["groups"], list) else []) if isinstance(g, dict) and GROUP_RE.match(str(g.get("name", "")))]
        save_json(GROUPS, gl)
        have_ds = {x["name"] for x in datasets()}
        uq = {}
        for ds_, qs in (bk["userquota"] if isinstance(bk["userquota"], dict) else {}).items():
            if ds_ in have_ds and isinstance(qs, dict):
                for un, n in qs.items():
                    if un in known and isinstance(n, int) and n > 0:
                        if sh(["zfs", "set", f"userquota@{un}={n}", ds_])[0] == 0:
                            uq.setdefault(ds_, {})[un] = n
        save_json(UQUOTA, uq)
        for ds_ in uq:
            priv("owner_prepare", dataset=ds_)
        if "shares" in parts or gl or uq:
            apply_shares()
        import base64
        if bk["smbpasswd"]:
            priv("passdb_import", text=bk["smbpasswd"].decode(errors="replace"),
                 ftp=bk["ftp_hashes"] if isinstance(bk["ftp_hashes"], dict) else {})
        elif bk["passdb"]:
            priv("passdb_import", data=base64.b64encode(bk["passdb"]).decode())
        done.append("smb")
    if "backup" in parts:
        jobs = []
        for j in bk["backup"] or []:
            if isinstance(j, dict) and re.match(r"^[0-9a-f]{8}$", str(j.get("id", ""))) and j.get("type") in ("local", "ssh", "rsync", "ntfs", "b2") \
                    and isinstance(j.get("name"), str) and isinstance(j.get("source"), str) \
                    and (j["type"] != "local" or isinstance(j.get("target_pool"), str)) and backup_mod().valid(j):
                jobs.append(j)
        save_json(BACKUP_JOBS, jobs)
        if bk["key"] and bk["pub"]:
            import base64
            priv("backup_key", set=True, priv=base64.b64encode(bk["key"]).decode(), pub=base64.b64encode(bk["pub"]).decode())
        done.append("backup")
    if "telegram" in parts:
        t = cfg["telegram"]
        tok, cid = str(t.get("token", "")), str(t.get("chat_id", ""))
        need(TG_TOKEN_RE.match(tok), "neplatný token bota v záloze")
        cid = cid if re.match(r"^-?\d{1,20}$", cid) else ""
        tg = dict(TG_DEFAULT, token=tok, chat_id=cid, chat_name=re.sub(r"[<>\r\n]", "", str(t.get("chat_name", "")))[:80] if cid else "",
                  bot=str(t.get("bot", "")) if re.match(r"^[A-Za-z0-9_]{1,64}$", str(t.get("bot", ""))) else "",
                  level=t.get("level") if t.get("level") in NOTIFY_LEVELS else "warn")
        tg["enabled"] = bool(t.get("enabled")) and bool(cid)
        c = config()
        c["telegram"] = tg
        c.pop("ntfy", None)
        save_json(CONF, c)
        done.append("telegram")
    if "mail" in parts:
        t = cfg["mail"]
        m = dict(MAIL_DEFAULT)
        prov = t.get("provider") if t.get("provider") in MAIL_PROVIDERS or t.get("provider") == "other" else "other"
        m["provider"] = prov
        m.update({k: MAIL_PROVIDERS[prov][k] for k in ("server", "port", "security")} if prov in MAIL_PROVIDERS else {
            "server": str(t.get("server", "")) if re.match(r"^[A-Za-z0-9.-]{1,253}$", str(t.get("server", ""))) else "",
            "port": int(t["port"]) if str(t.get("port", "")).isdigit() and 0 < int(t["port"]) < 65536 else 587,
            "security": t.get("security") if t.get("security") in ("starttls", "ssl", "none") else "starttls"})
        for k in ("user", "to"):
            m[k] = str(t.get(k, "")) if MAIL_RE.match(str(t.get(k, ""))) else ""
        pw = str(t.get("password", ""))
        m["password"] = pw if len(pw) <= 200 and "\n" not in pw else ""
        m["level"] = t.get("level") if t.get("level") in NOTIFY_LEVELS else "warn"
        m["enabled"] = bool(t.get("enabled")) and bool(m["user"] and m["server"]) and bool(m["password"] or prov == "other")
        c = config()
        c["mail"] = m
        save_json(CONF, c)
        done.append("mail")
    if "apps" in parts:
        for n, v in bk["vms"].items():
            if isinstance(v, dict):
                kw = {"tpm": v["tpm"]} if isinstance(v.get("tpm"), dict) else {}
                priv("vm_restore", name=n, conf=v.get("conf"), vars=v.get("vars") or "", **kw)
        done.append("apps")
    if "maint" in parts:
        m = bk["maint"]
        try:
            priv("maint_set", enabled=bool(m.get("enabled")), days=m.get("days"), time=m.get("time"))
            done.append("maint")
        except CmdError:
            pass                                       # poškozená hodnota v záloze – okno údržby zůstane, jak je
    if "tz" in parts:                                  # časové pásmo dřív než plány (okno údržby, zapínání) – ty se řídí místním časem
        try:
            priv("timezone", tz=man["timezone"])
            done.append("tz")
        except CmdError:
            pass
    if "power" in parts and isinstance(bk.get("power"), dict):
        pw = bk["power"]
        try:
            priv("powerplan_set", enabled=bool(pw.get("enabled")), rules=pw.get("rules") if isinstance(pw.get("rules"), list) else [])
            done.append("power")
        except CmdError:
            pass                                       # plán ze zálohy neprošel kontrolou – zůstane současný
    if "iscsi" in parts:
        src = bk["iscsi"]
        c2 = iscsi_conf()
        if re.match(r"^iqn\.\d{4}-\d{2}\.[a-z0-9.-]+:[a-z0-9-]+\Z", str(src.get("base", ""))) and not c2["disks"]:
            c2["base"] = src["base"]               # stejné IQN cílů → Windows se připojí bez nového nastavení (jen když tu disky ještě nejsou)
        have = {x["name"] for x in c2["disks"]}
        for x in src.get("disks") or []:
            if isinstance(x, dict) and ISCSI_NAME_RE.match(str(x.get("name", ""))) and x["name"] not in have \
                    and IQN_RE.match(str(x.get("initiator", ""))) and re.fullmatch(r"[A-Za-z0-9]{12,16}", str(x.get("chap_secret", ""))) \
                    and NAME_RE.match(str(x.get("pool", ""))):
                c2["disks"].append({"name": x["name"], "pool": x["pool"], "initiator": x["initiator"], "chap_secret": x["chap_secret"],
                                    "enabled": bool(x.get("enabled", True)), "created": x.get("created")})
        try:
            iscsi_save(c2)                         # disky z poolů, které tu ještě nejsou, naběhnou po importu poolu
        except CmdError:
            pass
        done.append("iscsi")
    if "ups" in parts:
        u = {k: v for k, v in cfg["ups"].items() if k in UPS_DEFAULT}
        if u.get("mode") == "test" and not os.path.exists(UPS_TEST):
            u["enabled"] = False
        c = config()
        c["ups"] = u
        save_json(CONF, c)
        try:
            priv("ups_apply")                          # ups.py nastavení znovu ověří
        except CmdError:
            if u.get("enabled"):                       # UPS tu (zatím) není připojená → uložit vypnuté
                c = config()
                c["ups"]["enabled"] = False
                save_json(CONF, c)
                try:
                    priv("ups_apply")
                except CmdError:
                    pass
        done.append("ups")
    if "tls" in parts:
        import base64
        try:
            meta = json.loads(bk["ca"]["meta"] or b"{}")
        except ValueError:
            meta = {}
        priv("tls", action="import", crt=base64.b64encode(bk["ca"]["crt"]).decode(),
             key=base64.b64encode(bk["ca"]["key"]).decode(), meta=meta if isinstance(meta, dict) else {})
        done.append("tls")
    priv("log", name="archa-nas-restore.log", line=f"{datetime.now():%F %T} obnova ze zálohy {man.get('hostname')} {man.get('created')}"
         f"{' (pool ' + request.form['src_pool'] + ')' if pmeta is not None else ''}: {','.join(done)}")
    acc_pw = request.form.get("bpw", "") if pmeta is not None and "account" in parts and check_password_hash(cfg["admin_hash"], request.form.get("bpw", "")) else None
    after_restore((pmeta or {}).get("fp"), acc_pw, "account" in parts)
    return jsonify({"ok": True, "done": done, "net": bk["net"] if "net" in parts else None,
                    "shares_missing": info["shares_missing"] if "shares" in parts else []})


# Odkazy na ostatní části webu (až na konci souboru – části se navzájem volají,
# import tady funguje v libovolném pořadí načtení).
from archaweb.apps import IQN_RE, ISCSI, ISCSI_NAME_RE, iscsi_conf, iscsi_save
from archaweb.backups import BACKUP_JOBS, bk as backup_mod
from archaweb.cfgsync import after_restore, pool_backup
from archaweb.hw import POWER_CONF, UPS_DEFAULT, UPS_TEST, maint_conf
from archaweb.notify import MAIL_DEFAULT, MAIL_PROVIDERS, MAIL_RE, NOTIFY_LEVELS, TG_DEFAULT, TG_TOKEN_RE
from archaweb.shares import AD_NAME_RE, GROUP_RE, apply_shares, datasets, users
from archaweb.storage import pools
from archaweb.system import lan_subnet, tz_current, tz_list
from archaweb.users import RESERVED, UNAME_RE, ensure_group
