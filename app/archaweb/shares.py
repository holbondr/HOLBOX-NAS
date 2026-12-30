# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – web: složky, sdílení, koš, snapshoty, prohlížeč souborů."""
import ipaddress
import json
import os
import re
from datetime import datetime
from flask import jsonify, request, session
from archaweb.core import (CONF, DATASET_RE, GROUPS, NAME_RE, OWNER_STATE, SHARES, SMB_USER, SNAPCONF, SNAP_FMT,
    SNAP_RE, SNAP_TYPES, USERS, CmdError, _cfg_write_lock, app, config, load_json, login_required, need, priv, run, save_json, sh)


# ---------------------------------------------------------------- koš ve sdílených složkách
@app.get("/api/trash")
@login_required
def api_trash():
    r = priv("trash_list")
    r.pop("rc", None)
    return jsonify(r)


@app.get("/api/find")
@login_required
def api_find():
    """Najít soubor podle jména ve snapshotech, koši a zálohách na USB disku (Snapshoty → hledání, průvodce Obnovit…)."""
    src = [x for x in str(request.args.get("src") or "snap,trash,usb").split(",") if x in ("snap", "trash", "usb")]
    r = priv("find", q=request.args.get("q", ""), ds=request.args.get("ds", ""), src=src)
    r.pop("rc", None)
    return jsonify(r)


@app.post("/api/trash/items")
@login_required
def api_trash_items():
    d = request.get_json() or {}
    need(d.get("action") in ("restore", "delete"), "neznámá akce")
    items = d.get("items")
    need(isinstance(items, list) and items, "nic není vybráno")
    r = priv("trash_items", action=d["action"], items=[{k: str(i.get(k, "")) for k in ("share", "user", "path")}
                                                       for i in items[:20000] if isinstance(i, dict)])
    need(r.get("done") or not r.get("failed"), "; ".join(r.get("failed", []))[:400] or "nic se neprovedlo")
    r.pop("rc", None)
    return jsonify(r)


@app.post("/api/trash/empty")
@login_required
def api_trash_empty():
    d = request.get_json() or {}
    r = priv("trash_empty", share=d.get("share") or None)
    r.pop("rc", None)
    return jsonify(r)


@app.post("/api/trash/settings")
@login_required
def api_trash_settings():
    days = (request.get_json() or {}).get("days")
    need(days in (7, 14, 30, 90), "neplatný počet dní")
    c = config()
    c["trash_days"] = days
    save_json(CONF, c)
    return jsonify({"ok": True, "days": days})


# ---------------------------------------------------------------- datasets

PAIR_RX = re.compile(r"^[^/]+/(?:archa|holbox)-zalohy(/|$)")


def datasets():
    out = []
    sysp = system_pools()
    for line in run("zfs", "list", "-Hp", "-t", "filesystem",
                    "-o", "name,used,avail,refer,quota,compression,compressratio,mountpoint,snapdir,encryption,encryptionroot,keystatus,mounted",
                    check=False).splitlines():
        n, used, avail, refer, quota, comp, ratio, mp, snapdir, enc, eroot, ks, mounted = (line.split("\t") + [""] * 13)[:13]
        if n.split("/")[0] in sysp:                     # systém na ZFS (rpool, bpool) – nejsou to složky s daty
            continue
        if PAIR_RX.match(n):                            # zálohy ze spárovaných Holboxů (nepřipojené) – ukazuje je Zálohování
            continue
        out.append({"name": n, "used": int(used), "avail": int(avail), "refer": int(refer),
                    "quota": int(quota) if quota.isdigit() else 0, "compression": comp,
                    "ratio": ratio, "mountpoint": mp, "snapdir": snapdir, "root": "/" not in n,
                    "enc": enc not in ("", "off", "-"), "enc_root": enc not in ("", "off", "-") and eroot == n,
                    "locked": enc not in ("", "off", "-") and ks != "available", "mounted": mounted == "yes"})
    return out


def check_dataset(name):
    need(DATASET_RE.match(name) and name in [d["name"] for d in datasets()], "neznámý dataset")


@app.get("/api/datasets")
@login_required
def api_datasets():
    roots = backup_roots()
    ds = datasets()
    auto = priv("enc_info").get("enc", {}) if any(d["enc_root"] for d in ds) else {}
    return jsonify([dict(d, backup=backup_of(d["name"], roots), auto=(auto.get(d["name"]) or {}).get("auto", False)) for d in ds])


def enc_root_of(name):
    d = next((x for x in datasets() if x["name"] == name), None)
    need(d and d["enc_root"], "složka není šifrovaná")
    return d


@app.post("/api/datasets/unlock")
@login_required
def api_dataset_unlock():
    d = request.get_json() or {}
    enc_root_of(d.get("name", ""))
    priv("enc_unlock", name=d["name"], password=str(d.get("password") or ""))
    return jsonify({"ok": True})


@app.post("/api/datasets/lock")
@login_required
def api_dataset_lock():
    d = request.get_json() or {}
    enc_root_of(d.get("name", ""))
    priv("enc_lock", name=d["name"])
    return jsonify({"ok": True})


@app.post("/api/datasets/password")
@login_required
def api_dataset_password():
    d = request.get_json() or {}
    enc_root_of(d.get("name", ""))
    priv("enc_password", name=d["name"], old=str(d.get("old") or ""), new=str(d.get("new") or ""))
    return jsonify({"ok": True})


@app.post("/api/datasets/autounlock")
@login_required
def api_dataset_autounlock():
    d = request.get_json() or {}
    enc_root_of(d.get("name", ""))
    priv("enc_auto", name=d["name"], on=bool(d.get("on")), password=str(d.get("password") or ""))
    return jsonify({"ok": True})


def quota_arg(v):
    v = str(v or "").strip().upper().replace(" ", "").replace(",", ".").rstrip("B").rstrip("I")
    if v in ("", "0", "NONE"):
        return "none"
    need(re.match(r"^\d+(\.\d+)?[KMGT]?$", v), "kvóta např. 10 GB")
    return v if v[-1] in "KMGT" else v + "G"                  # číslo bez jednotky = GB (dřív bajty)


@app.post("/api/datasets")
@login_required
def api_dataset_create():
    d = request.get_json() or {}
    parent, name = d.get("parent", ""), d.get("name", "")
    check_dataset(parent)
    need(NAME_RE.match(name), "název: písmena, čísla, _ . -")
    comp = d.get("compression", "lz4")
    need(comp in ("lz4", "zstd", "gzip", "off"), "neznámá komprese")
    # nový dataset se připojí přes adresář stejného jména – soubory v něm by zmizely z očí (zůstaly by pod ním)
    have = datasets()
    need(f"{parent}/{name}" not in {x["name"] for x in have}, "složka s tímto názvem už existuje")
    pd = next((x for x in have if x["name"] == parent), {})
    path = os.path.join(pd.get("mountpoint") or "", name)
    if pd.get("mounted") and os.path.lexists(path) and not os.path.ismount(path):
        try:
            busy = not os.path.isdir(path) or os.path.islink(path) or bool(os.listdir(path))
        except OSError:
            busy = True                                 # nejde přečíst → raději odmítnout
        need(not busy, f"uvnitř už je adresář nebo soubor „{name}“ – zvol jiný název")
    if d.get("encrypt"):
        pw = str(d.get("password") or "")
        need(len(pw) >= 8, "heslo k šifrované složce: aspoň 8 znaků")
        priv("enc_create", parent=parent, name=name, passphrase=pw, auto=bool(d.get("auto")),
             compression=comp, quota=quota_arg(d.get("quota")))
    else:
        run("zfs", "create", "-o", f"compression={comp}", "-o", f"quota={quota_arg(d.get('quota'))}",
            "-o", "snapdir=visible", f"{parent}/{name}")
    new = f"{parent}/{name}"
    try:                                            # ať do nové složky jde zapisovat ze Správce souborů i bez sdílení
        priv("share_perms", dataset=new)
    except CmdError:
        pass                                        # nepřipojená složka – práva nastaví sdílení
    if any(new.startswith(sh_["dataset"] + "/") for sh_ in load_json(SHARES, []) if isinstance(sh_, dict) and sh_.get("dataset")):
        apply_shares()                              # podsložka sdílení: práva pro zápis přes síť + koš (odkazy)
    return jsonify({"ok": True})


@app.patch("/api/datasets")
@login_required
def api_dataset_edit():
    d = request.get_json() or {}
    name = d.get("name", "")
    check_dataset(name)
    if "quota" in d:
        run("zfs", "set", f"quota={quota_arg(d['quota'])}", name)
    if "compression" in d:
        need(d["compression"] in ("lz4", "zstd", "gzip", "off"), "neznámá komprese")
        run("zfs", "set", f"compression={d['compression']}", name)
    return jsonify({"ok": True})


@app.delete("/api/datasets")
@login_required
def api_dataset_delete():
    d = request.get_json() or {}
    name = d.get("name", "")
    check_dataset(name)
    need("/" in name, "kořenový dataset poolu se maže smazáním poolu")
    need(d.get("confirm") == name.split("/")[-1], "pro smazání napiš název složky")
    shared = [s for s in load_json(SHARES, []) if s["dataset"] == name or s["dataset"].startswith(name + "/")]
    need(not shared or d.get("drop_shares"), "složka je sdílená – nejdřív zruš sdílení")
    job = next((j for j in load_json(BACKUP_JOBS, []) if isinstance(j, dict)
                and (j.get("source") == name or str(j.get("source", "")).startswith(name + "/"))), None)
    need(not job, f"složku zálohuje úloha „{(job or {}).get('name', '')}“ – nejdřív ji smaž nebo změň na stránce Zálohování")
    all_ds = datasets()
    dd = next((x for x in all_ds if x["name"] == name), {})
    if dd.get("enc_root"):
        priv("enc_auto", name=name, on=False)       # smazat i uložený klíč automatického odemykání
    gone = [x["mountpoint"] for x in all_ds if (x["name"] == name or x["name"].startswith(name + "/")) and x.get("enc")]
    if shared:                                      # sdílení složky zrušit s ní (uživatel to v okně potvrdil)
        drop = {x["name"] for x in shared}
        save_json(SHARES, [x for x in load_json(SHARES, []) if x["name"] not in drop])
        apply_shares()
    run("zfs", "destroy", "-r", name)
    if gone:                                        # prázdné složky zamčených datasetů jsou chráněné proti zápisu → uklidit
        priv("enc_unguard", paths=gone)
    pol = load_json(SNAPCONF, {})
    pol.pop(name, None)
    save_json(SNAPCONF, pol)
    return jsonify({"ok": True})


# ---------------------------------------------------------------- shares

def apply_shares(skip_pool=None):
    """Konfiguraci Samby a NFS skládá pomocník sám ze shares.json (web nemůže vnutit vlastní text)."""
    priv("apply_shares", skip_pool=skip_pool)


AD_STATE = "/var/lib/archa-nas/ad.json"            # doména AD – zapisuje pomocník (op "ad")
AD_NAME_RE = re.compile(r"^@?[A-Za-z0-9][A-Za-z0-9-]{0,14}\\[^\"\\\r\n,@%:*?<>|]{1,64}$")   # [@]DOMÉNA\\jméno


def ad_domain():
    """Krátký název domény (FIRMA), když je Holbox v doméně, jinak ""."""
    st = load_json(AD_STATE, {})
    return str(st.get("workgroup") or "").upper() if isinstance(st, dict) and st.get("joined") else ""


def ad_access(a):
    """Doménoví uživatelé a skupiny (@) ve sdílení – jen v doméně, ve které Holbox je."""
    wg = ad_domain()
    return {k: v for k, v in (a.get("ad") or {}).items()
            if wg and isinstance(k, str) and AD_NAME_RE.match(k) and k.lstrip("@").upper().startswith(wg + "\\") and v in ("rw", "ro")}


def share_access(s):
    """Přístup ke sdílení: {"mode": "all"} = všichni uživatelé NASu, nebo
    {"mode": "custom", "users": {jméno: "rw"|"ro"}, "groups": {skupina: "rw"|"ro"}, "ad": {"[@]DOMÉNA\\jméno": "rw"|"ro"}}."""
    a = s.get("access") or {"mode": "all"}
    if a.get("mode") != "custom":
        return {"mode": "all", "users": {}, "groups": {}, "ad": {}}
    known = {u["name"] for u in users()}
    gk = {g["name"] for g in groups()}
    return {"mode": "custom", "users": {u: v for u, v in (a.get("users") or {}).items() if u in known and v in ("rw", "ro")},
            "groups": {g: v for g, v in (a.get("groups") or {}).items() if g in gk and v in ("rw", "ro")}, "ad": ad_access(a)}


def effective_access(s, user):
    """Co smí uživatel ve sdílení (SMB): "rw" / "ro" / None – vlastní nastavení nebo přes skupinu, platí vyšší."""
    if not s.get("smb"):
        return None, None
    if s.get("guest") or share_access(s)["mode"] == "all":
        return ("ro" if s.get("readonly") else "rw"), None
    a = share_access(s)
    best, via = a["users"].get(user), None
    for g in groups():
        v = a["groups"].get(g["name"])
        if v and user in g["members"] and (best is None or (best == "ro" and v == "rw")):
            best, via = v, g["name"]
    return (("ro" if s.get("readonly") else best) if best else None), via


def users():
    """Uživatelé NASu pro sdílení (SMB). Vestavěný „nas“ je vždy první."""
    us = [u for u in load_json(USERS, []) if u.get("name") != SMB_USER]
    return [{"name": SMB_USER, "desc": "Výchozí účet pro sdílení", "builtin": True}] + us


GROUP_RE = re.compile(r"^[^<>\"'&/\\\r\n]{1,32}$")


def groups():
    """Skupiny uživatelů: [{"name", "desc", "members": [...]}] – členové jen existující uživatelé."""
    known = {u["name"] for u in users()}
    out = []
    for g in load_json(GROUPS, []):
        if isinstance(g, dict) and GROUP_RE.match(str(g.get("name", ""))):
            out.append({"name": g["name"], "desc": str(g.get("desc", ""))[:60], "members": [m for m in g.get("members") or [] if m in known]})
    return out


def quota_datasets():
    """Složky, kde má smysl kvóta na uživatele = sdílené přes SMB s heslem (veřejné ne)."""
    ds = {d["name"]: d for d in datasets()}
    out = []
    for s in load_json(SHARES, []):
        if s.get("smb") and not s.get("guest") and s["dataset"] in ds and s["dataset"] not in [x["dataset"] for x in out]:
            out.append({"dataset": s["dataset"], "share": s["name"]})
    return out


def user_space(dataset):
    """{uživatel: {"used": bajty, "quota": bajty|0}} ze ZFS (podle vlastníka souborů)."""
    out = {}
    for line in run("zfs", "userspace", "-Hp", "-t", "posixuser", "-o", "name,used,quota", dataset, check=False).splitlines():
        p = line.split("\t")
        if len(p) == 3:
            out[p[0]] = {"used": int(p[1]) if p[1].isdigit() else 0, "quota": int(p[2]) if p[2].isdigit() else 0}
    return out


def owner_state(dataset):
    m = os.path.join(OWNER_STATE, dataset.replace("/", "%"))
    return "running" if os.path.exists(m + ".running") else "done" if os.path.exists(m) else None


def smb_users():
    out = {}
    for line in run("pdbedit", "-L", "-v", check=False).split("---------------"):
        n = re.search(r"^Unix username:\s*(\S+)", line, re.M)
        f = re.search(r"^Account Flags:\s*\[([^\]]*)\]", line, re.M)
        if n:
            out[n.group(1)] = {"disabled": "D" in (f.group(1) if f else "")}
    return out


def gid():
    import pwd
    return pwd.getpwnam(SMB_USER).pw_gid


@app.get("/api/shares")
@login_required
def api_shares():
    ds = {d["name"]: d for d in datasets()}
    out = []
    for s in load_json(SHARES, []):
        s = dict(s)
        s["path"] = ds.get(s["dataset"], {}).get("mountpoint", "?")
        s["missing"] = s["dataset"] not in ds                          # pool je odpojený (nebo složka smazaná mimo web)
        s["locked"] = bool(ds.get(s["dataset"], {}).get("locked"))    # zamčená šifrovaná složka = sdílení teď nefunguje
        out.append(s)
    smbstatus = run("smbstatus", "-b", "--json", check=False)
    try:
        sessions = len(json.loads(smbstatus).get("sessions", {}))
    except ValueError:
        sessions = 0
    return jsonify({"shares": out, "smb_user": SMB_USER, "sessions": sessions, "nfs_default": lan_subnet(),
                    "smb_password_set": SMB_USER in smb_users(), "users": [u["name"] for u in users()],
                    "groups": [{"name": g["name"], "members": g["members"]} for g in groups()], "ad_domain": ad_domain()})


def tm_gb(v):
    """Limit záloh Time Machine v GB (prázdné / 0 = bez limitu, Mac pak vidí celé volné místo poolu)."""
    if v in (None, ""):
        return 0
    try:
        n = int(float(str(v).replace(",", ".")))
    except ValueError:
        n = -1
    need(0 <= n <= 1000000, "velikost pro zálohy Time Machine: celé číslo v GB (prázdné = bez limitu)")
    return n


def check_nfs_clients(c):
    """Adresa, síť, * nebo název počítače. Neplatnou adresu exportfs přeskočí a sdílení by tiše nefungovalo."""
    msg = "NFS klienti např. 192.168.1.0/24"
    need(re.fullmatch(r"[0-9./*a-zA-Z-]+", c), msg)
    if c != "*" and ("/" in c or re.fullmatch(r"[0-9.*]+", c)):
        try:
            ipaddress.IPv4Network(c, strict=False)
        except ValueError:
            need(False, msg)


FTP_ANON = ("ro", "add", "rw")        # anonymní FTP: stahovat | + nahrávat bez mazání a přepsání | vše (ftp.py)


@app.post("/api/shares")
@login_required
def api_share_save():
    d = request.get_json() or {}
    name = d.get("name", "")
    need(NAME_RE.fullmatch(name), "název sdílení: písmena, čísla, _ . -")
    need(name.lower() not in ("global", "homes", "printers"), f"název {name} má v Sambě zvláštní význam – zvol jiný")
    check_dataset(d.get("dataset", ""))
    need(d.get("smb") or d.get("nfs"), "zapni aspoň SMB nebo NFS")
    clients = (d.get("nfs_clients") or lan_subnet()).strip()
    if d.get("nfs"):
        check_nfs_clients(clients)
    elif not re.fullmatch(r"[0-9./*a-zA-Z-]+", clients):
        clients = lan_subnet()
    comment = re.sub(r"[\r\n\[\]]", "", d.get("comment", ""))[:80]
    shares = [s for s in load_json(SHARES, []) if s["name"] != d.get("orig", name)]
    # Samba nerozlišuje velikost písmen – „Data“ a „data“ by se slily do jednoho sdílení
    need(name.lower() not in [s["name"].lower() for s in shares], "sdílení s tímto názvem už existuje (na velikosti písmen nezáleží)")
    tm = bool(d.get("timemachine")) and bool(d.get("smb"))
    need(not tm or not d.get("readonly"), "Time Machine do složky zapisuje – vypni „Jen pro čtení“")
    need(not tm or not d.get("guest"), "Time Machine nejde na veřejné sdílení – Mac se přihlásí jako uživatel NASu")
    tm_max = tm_gb(d.get("tm_max")) if tm else 0
    acc = d.get("access") or {"mode": "all"}
    if acc.get("mode") == "custom":
        known = {u["name"] for u in users()}
        gk = {g["name"] for g in groups()}
        acc = {"mode": "custom", "users": {u: v for u, v in (acc.get("users") or {}).items() if u in known and v in ("rw", "ro")},
               "groups": {g: v for g, v in (acc.get("groups") or {}).items() if g in gk and v in ("rw", "ro")},
               "ad": ad_access(acc)}
        need(acc["users"] or acc["groups"] or acc["ad"] or d.get("guest"), "vyber aspoň jednoho uživatele nebo skupinu s přístupem")
    else:
        acc = {"mode": "all"}
    shares.append({"name": name, "dataset": d["dataset"], "comment": comment,
                   "smb": bool(d.get("smb")), "nfs": bool(d.get("nfs")),
                   "readonly": bool(d.get("readonly")), "guest": bool(d.get("guest")),
                   "audit": bool(d.get("audit")) and bool(d.get("smb")) and not tm,
                   "trash": bool(d.get("trash")) and bool(d.get("smb")) and not tm,
                   "timemachine": tm, "tm_max": tm_max, "dlna": bool(d.get("dlna")),
                   "nfs_clients": clients, "access": acc})
    anon = d.get("ftp_anon") or ""
    need(anon in ("", *FTP_ANON), "anonymní FTP: neznámá volba")
    if anon:                                                    # klíč jen u složek, kde je povolené (výchozí = vypnuto)
        need("anonymous" not in {u["name"] for u in users()}, "uživatel „anonymous“ už na NASu existuje – anonymní FTP s ním nejde zapnout")
        shares[-1]["ftp_anon"] = "ro" if d.get("readonly") else anon
    priv("share_perms", dataset=d["dataset"])
    save_json(SHARES, sorted(shares, key=lambda s: s["name"].lower()))
    apply_shares()
    return jsonify({"ok": True})


@app.post("/api/shares/check-nfs")
@login_required
def api_share_check_nfs():
    """Ověření adresy dřív, než okno sdílení založí novou složku."""
    check_nfs_clients(str((request.get_json() or {}).get("nfs_clients") or lan_subnet()).strip())
    return jsonify({"ok": True})


@app.delete("/api/shares")
@login_required
def api_share_delete():
    name = (request.get_json() or {}).get("name")
    save_json(SHARES, [s for s in load_json(SHARES, []) if s["name"] != name])
    apply_shares()
    return jsonify({"ok": True})


@app.post("/api/shares/password")
@login_required
def api_smb_password():
    pw = str((request.get_json() or {}).get("password", ""))
    need(len(pw) >= 6, "heslo aspoň 6 znaků")
    need("\n" not in pw and "\r" not in pw, "heslo nesmí obsahovat konec řádku")
    rc, _out, err = sh(["smbpasswd", "-s", "-a", SMB_USER], input=f"{pw}\n{pw}\n")
    need(rc == 0, err.strip() or "smbpasswd selhal")
    run("smbpasswd", "-e", SMB_USER, check=False)
    return jsonify({"ok": True})


# ---------------------------------------------------------------- snapshots

def snapshots():
    """Snapshoty složek (souborových systémů). Snapshoty zvolů (disky VM) spravuje stránka Aplikace (vm.py) –
    nejdou procházet a rollback se smí jen u zastavené VM."""
    fs = {d["name"] for d in datasets()}
    out = []
    for line in run("zfs", "list", "-Hp", "-t", "snapshot", "-o", "name,used,refer,creation", "-s", "creation",
                    check=False).splitlines():
        n, used, refer, creation = line.split("\t")
        ds, snap = n.split("@", 1)
        if ds not in fs:
            continue
        typ = "zaloha" if snap.startswith("zaloha-") else snap.split("_", 1)[0]
        out.append({"name": n, "dataset": ds, "snap": snap, "used": int(used), "refer": int(refer),
                    "created": int(creation), "type": typ if typ in SNAP_TYPES + ("zaloha", "hlidac") else "jiny"})
    return out


@app.get("/api/snapshots")
@login_required
def api_snapshots():
    return jsonify({"snapshots": snapshots()[::-1], "policies": load_json(SNAPCONF, {}),
                    "datasets": [d["name"] for d in datasets()]})


@app.post("/api/snapshots")
@login_required
def api_snapshot_create():
    _TTL.pop("snapcount", None)                 # dlaždice Snapshoty v Přehledu hned aktuální
    _TTL.pop("protection", None)
    ds = (request.get_json() or {}).get("dataset", "")
    check_dataset(ds)
    name = f"{ds}@rucni_{datetime.now().strftime(SNAP_FMT)}"
    try:
        run("zfs", "snapshot", name)
    except CmdError as e:
        if "already exists" not in str(e):          # dvojklik: snapshot z téže vteřiny už je
            raise
    return jsonify({"ok": True})


@app.delete("/api/snapshots")
@login_required
def api_snapshot_delete():
    _TTL.pop("snapcount", None)                 # dlaždice Snapshoty v Přehledu hned aktuální
    _TTL.pop("protection", None)
    n = (request.get_json() or {}).get("name", "")
    need(SNAP_RE.match(n) and n in [s["name"] for s in snapshots()], "neznámý snapshot")
    need("@zaloha-" not in n, "tento snapshot je základ zálohy (navazuje na něj další záloha) – smaže ho zálohování samo")
    run("zfs", "destroy", n)
    return jsonify({"ok": True})


@app.post("/api/snapshots/rollback")
@login_required
def api_snapshot_rollback():
    n = (request.get_json() or {}).get("name", "")
    need(SNAP_RE.match(n) and n in [s["name"] for s in snapshots()], "neznámý snapshot")
    run("zfs", "rollback", "-r", n)
    return jsonify({"ok": True})


@app.post("/api/snapshots/policy")
@login_required
def api_snapshot_policy():
    d = request.get_json() or {}
    ds = d.get("dataset", "")
    check_dataset(ds)
    pol = load_json(SNAPCONF, {})
    h, dd = int(d.get("hourly") or 0), int(d.get("daily") or 0)
    need(0 <= h <= 168 and 0 <= dd <= 365, "počet ponechaných: hodinové 0–168, denní 0–365")
    if h or dd:
        pol[ds] = {"hourly": h, "daily": dd}
    else:
        pol.pop(ds, None)
    save_json(SNAPCONF, pol)
    return jsonify({"ok": True})


def snap_path(name, rel):
    ds, snap = name.split("@", 1)
    dd = [d for d in datasets() if d["name"] == ds][0]
    need(not dd.get("locked") and dd.get("mounted"), "šifrovaná složka je zamčená – nejdřív ji odemkni na stránce Složky")
    mp = dd["mountpoint"]
    root = os.path.realpath(os.path.join(mp, ".zfs", "snapshot", snap))
    p = os.path.realpath(os.path.join(root, rel.lstrip("/")))
    need(p == root or p.startswith(root + "/"), "neplatná cesta")
    return mp, root, p


CANARY = "_holbox_hlidac"                         # návnady hlídače ransomwaru (hlidac.py) – v prohlížení a ZIPech skryté


def scan_dir(p):
    """Obsah složky; složka bez oprávnění pro správu = srozumitelná hláška místo chyby 500."""
    try:
        with os.scandir(p) as it:
            return [e for e in it if not e.name.startswith(CANARY)]    # návnady hlídače ransomwaru se nikde neukazují
    except PermissionError:
        need(False, "do této složky nemá správa NASu přístup (omezená oprávnění)")


@app.get("/api/snapshots/browse")
@login_required
def api_snapshot_browse():
    n, rel = qarg("name"), qarg("path")
    need(SNAP_RE.match(n) and n in [s["name"] for s in snapshots()], "neznámý snapshot")
    mp, root, p = snap_path(n, rel)
    need(os.path.isdir(p), "složka neexistuje")
    items = []
    for e in sorted(scan_dir(p), key=lambda e: (not e.is_dir(follow_symlinks=False), e.name.lower())):
        try:
            st = e.stat(follow_symlinks=False)
        except OSError:
            continue
        items.append({"name": e.name, "dir": e.is_dir(follow_symlinks=False), "size": st.st_size,
                      "mtime": int(st.st_mtime)})
    return jsonify({"path": os.path.relpath(p, root) if p != root else "", "items": items[:2000]})


@app.post("/api/snapshots/restore")
@login_required
def api_snapshot_restore():
    d = request.get_json() or {}
    n, rel = d.get("name", ""), d.get("path", "")
    need(SNAP_RE.match(n) and n in [s["name"] for s in snapshots()], "neznámý snapshot")
    _mp, root, src = snap_path(n, rel)
    need(src != root and os.path.lexists(src), "soubor ve snapshotu neexistuje")
    r = priv("snap_restore", name=n, path=os.path.relpath(src, root))
    return jsonify({"ok": True, "restored": r["dst"]})


# ---------------------------------------------------------------- File Station (jen čtení)

THUMB_DIR = "/var/cache/archa-nas/thumbs"
IMG_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}
HEIF_EXT = {".heic", ".heif"}                       # fotky z iPhonu – náhled přes heif-thumbnailer (libheif)
TEXT_EXT = {".txt", ".md", ".log", ".csv", ".json", ".xml", ".yaml", ".yml", ".ini", ".conf", ".sh", ".py", ".js", ".css", ".html"}


def file_roots():
    """Kořeny, kam smí File Station: mountpointy kořenových datasetů poolů."""
    roots = {}
    for d in datasets():
        if d["root"] and d["mountpoint"].startswith("/"):
            roots[d["name"]] = os.path.realpath(d["mountpoint"])
    return roots


def qarg(name, default="", many=False):
    """Cesta z adresy: název souboru v jiném kódování (nahraný starým programem) se zachová po bajtech."""
    from urllib.parse import parse_qs
    v = parse_qs(request.query_string.decode("latin-1"), keep_blank_values=True, errors="surrogateescape").get(name) or []
    return v if many else (v[0] if v else default)


def file_path(rel):
    """„POOL1/Data/x.jpg“ → bezpečná absolutní cesta uvnitř poolu (jinak chyba)."""
    rel = (rel or "").strip("/")
    need(rel and "\0" not in rel, "neplatná cesta")
    pool, _, rest = rel.partition("/")
    roots = file_roots()
    need(pool in roots, "neznámý pool")
    root = roots[pool]
    p = os.path.realpath(os.path.join(root, rest))
    need(p == root or p.startswith(root + "/"), "neplatná cesta")
    need("/.zfs" not in p[len(root):] + "/", "snapshoty procházej na stránce Snapshoty")
    return root, p


def kind_of(name, is_dir):
    if is_dir:
        return "dir"
    ext = os.path.splitext(name)[1].lower()
    if ext in IMG_EXT:
        return "image"
    if ext in HEIF_EXT:
        return "heic"
    if ext in (".tif", ".tiff", ".raw", ".cr2", ".nef", ".dng"):
        return "photo"
    if ext == ".pdf":
        return "pdf"
    if ext in (".mp4", ".webm", ".mov", ".mkv", ".avi", ".m4v"):
        return "video"
    if ext in (".mp3", ".flac", ".wav", ".ogg", ".m4a", ".aac"):
        return "audio"
    if ext in TEXT_EXT:
        return "text"
    if ext in (".zip", ".7z", ".rar", ".tar", ".gz", ".xz", ".bz2", ".zst"):
        return "archive"
    if ext in (".doc", ".docx", ".odt", ".xls", ".xlsx", ".ods", ".ppt", ".pptx", ".odp"):
        return "office"
    return "file"


def mtime0(p):
    """Čas změny – nepřipojený pool / chybějící přípojný bod nesmí shodit celý Prohlížeč souborů."""
    try:
        return int(os.path.getmtime(p))
    except OSError:
        return 0


@app.get("/api/files")
@login_required
def api_files():
    rel = qarg("path")
    if not rel.strip("/"):
        pools_ = {p["name"]: p for p in pools()}
        return jsonify({"path": "", "items": [
            {"name": n, "dir": True, "kind": "pool", "label": pools_.get(n, {}).get("label", n),
             "size": pools_.get(n, {}).get("usable_used", 0), "mtime": mtime0(r)}
            for n, r in sorted(file_roots().items())]})
    root, p = file_path(rel)
    need(os.path.isdir(p), "složka neexistuje")
    # cíle místních záloh podle přípojného bodu → štítek u složky a pruh „Záloha …“ uvnitř
    bt = backup_targets()
    bmount = {}
    if bt:
        for d in datasets():
            if d["name"] in bt and d["mountpoint"].startswith("/"):
                bmount[os.path.realpath(d["mountpoint"])] = bt[d["name"]]
    here = next((v for m, v in bmount.items() if p == m or p.startswith(m + "/")), None)
    dss = datasets()
    dmounts = {os.path.realpath(d["mountpoint"]) for d in dss if d["mountpoint"].startswith("/")}
    own = max((d for d in dss if d["mountpoint"].startswith("/") and (p == os.path.realpath(d["mountpoint"])
               or p.startswith(os.path.realpath(d["mountpoint"]) + "/"))), key=lambda d: len(d["mountpoint"]), default=None)
    trash_ds = {s.get("dataset") for s in load_json(SHARES, []) if isinstance(s, dict) and s.get("trash")}
    in_trash = bool(own) and any(own["name"] == x or own["name"].startswith(x + "/") for x in trash_ds if x)
    try:
        sv = os.statvfs(p)
        free = sv.f_bavail * sv.f_frsize
    except OSError:
        free = None
    items = []
    for e in scan_dir(p):
        if e.name == ".zfs" or e.name.startswith("_holbox_hlidac"):     # návnady hlídače ransomwaru
            continue
        if e.name == ".holbox" and p == root:            # zálohy nastavení na kořeni poolu (jen root)
            continue
        try:
            st = e.stat(follow_symlinks=False)
            is_dir = e.is_dir(follow_symlinks=False)
        except OSError:
            continue
        it_ = {"name": e.name, "dir": is_dir, "kind": kind_of(e.name, is_dir),
               "size": 0 if is_dir else st.st_size, "mtime": int(st.st_mtime),
               "hidden": e.name.startswith(".")}
        if is_dir and os.path.join(p, e.name) in dmounts:
            it_["ds"] = True                            # samostatná složka (dataset) – přesun / smazání jen na stránce Složky
        if is_dir and bmount and not here:
            b = bmount.get(os.path.join(p, e.name))
            if b:
                it_["backup"] = b["name"]
        items.append(it_)
    items.sort(key=lambda x: (not x["dir"], x["name"].lower()))
    return jsonify({"path": rel.strip("/"), "items": items[:5000], "truncated": len(items) > 5000, "backup": here,
                    "vthumbs": os.path.exists(VT_BIN), "free": free, "trash": in_trash,
                    "dataset": own["name"] if own else "", "locked": bool(own and own.get("locked"))})



# ---------------------------------------------------------------- správce souborů (dva panely)
@app.post("/api/files/op")
@login_required
def api_files_op():
    """Kopírovat / přesunout / smazat vybrané položky – úloha na pozadí (průběh: GET /api/files/jobs)."""
    d = request.get_json() or {}
    need(d.get("op") in ("copy", "move", "delete"), "neznámá akce")
    items = d.get("items")
    need(isinstance(items, list) and 0 < len(items) <= 5000, "nic není vybráno")
    r = priv("fileops_start", action=d["op"], src=str(d.get("src") or ""), dst=str(d.get("dst") or ""),
             items=[str(x) for x in items], conflict=str(d.get("conflict") or "skip"), permanent=bool(d.get("permanent")),
             user=str(session.get("user") or ""))
    return jsonify({"id": r.get("id")})


@app.get("/api/files/jobs")
@login_required
def api_files_jobs():
    r = priv("fileops_list")
    return jsonify({"jobs": r.get("jobs", [])})


@app.post("/api/files/jobs/cancel")
@login_required
def api_files_job_cancel():
    priv("fileops_cancel", id=str((request.get_json() or {}).get("id") or ""))
    return jsonify({"ok": True})


@app.post("/api/files/jobs/clear")
@login_required
def api_files_job_clear():
    r = priv("fileops_clear", id=str((request.get_json() or {}).get("id") or ""))
    return jsonify({"removed": r.get("removed", 0)})


@app.post("/api/files/rename")
@login_required
def api_files_rename():
    d = request.get_json() or {}
    r = priv("fileops_quick", action="rename", path=str(d.get("path") or ""), name=str(d.get("name") or ""), new=str(d.get("new") or ""))
    return jsonify({"name": r.get("name")})


@app.post("/api/files/mkdir")
@login_required
def api_files_mkdir():
    d = request.get_json() or {}
    r = priv("fileops_quick", action="mkdir", path=str(d.get("path") or ""), name=str(d.get("name") or ""))
    return jsonify({"name": r.get("name")})

@app.get("/api/files/raw")
@login_required
def api_files_raw():
    """Soubor k náhledu (inline) nebo ke stažení (?download=1)."""
    from flask import send_file
    root, p = file_path(qarg("path"))
    need(os.path.isfile(p), "soubor neexistuje")
    dl = request.args.get("download") == "1"
    kind = kind_of(p, False)
    st = os.stat(p)
    tag = f"{st.st_mtime_ns:x}-{st.st_size:x}"           # vlastní značka: Flask ji počítá i z názvu a na jiném kódování by spadl
    if not dl and kind == "text":
        return send_file(p, mimetype="text/plain; charset=utf-8", max_age=0, etag=tag, download_name=zip_name(os.path.basename(p)))
    r = send_file(p, as_attachment=dl, etag=tag, download_name=zip_name(os.path.basename(p)), conditional=True, max_age=0)
    if dl or kind not in ("image", "video", "audio", "pdf"):
        r.headers["Content-Security-Policy"] = "sandbox"     # HTML/SVG z disku se nespustí jako stránka
    return r


class _ZipPipe:
    """Nehledatelný výstup pro zipfile – data se průběžně odebírají a posílají klientovi."""
    def __init__(self):
        self.buf = bytearray()
        self.pos = 0

    def write(self, b):
        self.buf += b
        self.pos += len(b)
        return len(b)

    def tell(self):
        return self.pos

    def flush(self):
        pass

    def take(self):
        b = bytes(self.buf)
        self.buf.clear()
        return b


def zip_name(name):
    """Název do ZIPu; název v jiném kódování (soubor ze starého programu ve Windows) by jinak shodil celý ZIP."""
    return re.sub("[\udc80-\udcff]", lambda m: bytes([ord(m[0]) - 0xdc00]).decode("cp1250", "replace"), name)


def zip_stream(root, folder, names=None):
    """Generátor ZIPu (bez komprese, ZIP64, bez .zfs a odkazů mimo pool).
    names=None → celá složka `folder` (v ZIPu pod svým jménem); jinak jen vybrané položky ze `folder`."""
    import zipfile
    pipe = _ZipPipe()
    if names is None:
        base, tops = os.path.dirname(folder), [folder]
    else:
        base, tops = folder, [os.path.join(folder, n) for n in names]
    with zipfile.ZipFile(pipe, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
        walks = []
        for top in tops:
            if os.path.isdir(top) and not os.path.islink(top):
                walks.append(os.walk(top))
            else:                                    # vybraný soubor = „složka“ jen s ním
                walks.append([(os.path.dirname(top), [], [os.path.basename(top)])])
        for dirpath, dirnames, filenames in (w for walk in walks for w in walk):
            dirnames[:] = sorted(d for d in dirnames if d != ".zfs")
            rel_dir = os.path.relpath(dirpath, base)
            if not filenames and not dirnames:
                zf.writestr(zip_name(rel_dir) + "/", b"")
            for fn in sorted(f for f in filenames if not f.startswith(CANARY)):
                fp = os.path.join(dirpath, fn)
                real = os.path.realpath(fp)
                if not (real.startswith(root + "/") and os.path.isfile(real)):
                    continue
                try:
                    zinfo = zipfile.ZipInfo.from_file(real, zip_name(os.path.join(rel_dir, fn)), strict_timestamps=False)   # i s datem před rokem 1980
                    zinfo.compress_type = zipfile.ZIP_STORED
                    with open(real, "rb") as src, zf.open(zinfo, "w", force_zip64=True) as dst:
                        while True:
                            chunk = src.read(1024 * 1024)
                            if not chunk:
                                break
                            dst.write(chunk)
                            if len(pipe.buf) >= 1024 * 1024:
                                yield pipe.take()
                except OSError:
                    continue
                yield pipe.take()
    yield pipe.take()


@app.get("/api/files/zip")
@login_required
def api_files_zip():
    """Celá složka jako ZIP – posílá se průběžně, na disk NASu se nic neukládá."""
    from flask import Response
    from urllib.parse import quote
    root, p = file_path(qarg("path"))
    need(os.path.isdir(p), "složka neexistuje")
    names = qarg("item", many=True)
    if names:
        for n in names:                             # jen přímé položky této složky
            need(n and "/" not in n and n not in (".", "..", ".zfs") and os.path.lexists(os.path.join(p, n)), f"neplatná položka {n}")
        name = (names[0] if len(names) == 1 else (os.path.basename(p) or "pool") + f" ({len(names)} položek)") + ".zip"
    else:
        name = (os.path.basename(p) or "pool") + ".zip"
    return Response(zip_stream(root, p, names or None), mimetype="application/zip", headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(zip_name(name))}",
        "X-Accel-Buffering": "no", "Cache-Control": "no-store"})


VT_BIN = "/usr/bin/ffmpegthumbnailer"


def video_thumb(p):
    """Snímek z videa (240 px) – jen když si uživatel náhledy videí zapnul (ffmpegthumbnailer)."""
    from flask import send_file
    import hashlib, subprocess
    need(os.path.exists(VT_BIN), "náhledy videí nejsou zapnuté")
    st = os.stat(p)
    os.makedirs(THUMB_DIR, exist_ok=True)
    tp = os.path.join(THUMB_DIR, "v-" + hashlib.sha1(f"{p}|{st.st_mtime_ns}|{st.st_size}".encode(errors="surrogateescape")).hexdigest() + ".jpg")
    if not os.path.exists(tp):
        try:
            r = subprocess.run([VT_BIN, "-i", p, "-o", tp + ".tmp.jpg", "-s", "240", "-t", "10%", "-q", "7", "-c", "jpeg"],
                               capture_output=True, timeout=60)
        except subprocess.TimeoutExpired:
            raise CmdError("náhled videa trval příliš dlouho")
        need(r.returncode == 0 and os.path.exists(tp + ".tmp.jpg"), "náhled videa se nepodařilo vytvořit")
        os.replace(tp + ".tmp.jpg", tp)
    return send_file(tp, mimetype="image/jpeg", max_age=86400)


@app.get("/api/files/videothumbs")
@login_required
def api_videothumbs_state():
    return jsonify(priv("videothumbs", action="state"))


@app.post("/api/files/videothumbs")
@login_required
def api_videothumbs():
    act = (request.get_json() or {}).get("action")
    need(act in ("install", "remove"), "neznámá akce")
    r = priv("videothumbs", action=act)
    need(r.get("rc", 0) == 0, (r.get("err") or "akce selhala").strip()[-300:])
    return jsonify({"ok": True})


def heif_jpeg(p, size, tp):
    """HEIC/HEIF → JPEG (delší strana size px) přes heif-thumbnailer; otočení podle fotky řeší libheif."""
    import subprocess, tempfile
    from PIL import Image
    need(os.path.exists("/usr/bin/heif-thumbnailer"), "náhledy fotek HEIC nejsou k dispozici (chybí balíček heif-thumbnailer)")
    with tempfile.TemporaryDirectory(dir=THUMB_DIR) as td:
        png = os.path.join(td, "n.png")
        try:
            # velký náhled z plného snímku (-p) – miniatura uložená ve fotce má jen 320 px
            r = subprocess.run(["/usr/bin/heif-thumbnailer", "-s", str(size), *(["-p"] if size > 320 else []), p, png],
                               capture_output=True, timeout=60)
        except subprocess.TimeoutExpired:
            raise CmdError("převod fotky HEIC trval příliš dlouho")
        need(r.returncode == 0 and os.path.exists(png), "fotku HEIC se nepodařilo převést")
        with Image.open(png) as im:
            im.thumbnail((size, size))
            im.convert("RGB").save(tp + ".tmp", "JPEG", quality=82 if size > 300 else 80)
        os.replace(tp + ".tmp", tp)


@app.get("/api/files/thumb")
@login_required
def api_files_thumb():
    """Miniatura obrázku 240 px (cache), bez Pillow vrátí originál. HEIC: ?big=1 = velký náhled 1920 px."""
    from flask import send_file
    import hashlib
    root, p = file_path(qarg("path"))
    k = kind_of(p, False)
    need(os.path.isfile(p) and k in ("image", "heic", "video"), "není obrázek")
    if k == "video":
        return video_thumb(p)
    try:
        from PIL import Image, ImageOps
    except ImportError:
        need(k == "image", "náhledy nejsou k dispozici")
        return send_file(p, max_age=3600, etag=False, download_name=zip_name(os.path.basename(p)))
    size = 1920 if k == "heic" and request.args.get("big") else 240
    st = os.stat(p)
    key = hashlib.sha1(f"{p}|{st.st_mtime_ns}|{st.st_size}|{size}".encode(errors="surrogateescape")).hexdigest()
    os.makedirs(THUMB_DIR, exist_ok=True)
    tp = os.path.join(THUMB_DIR, key + ".jpg")
    if not os.path.exists(tp):
        try:
            if k != "heic":
                raise CmdError("")
            heif_jpeg(p, size, tp)
        except CmdError:                              # i „HEIC“, který je ve skutečnosti JPEG (export z Fotek Google)
            try:
                with Image.open(p) as im:
                    im = ImageOps.exif_transpose(im)
                    im.thumbnail((size, size))
                    im.convert("RGB").save(tp, "JPEG", quality=82 if size > 300 else 80)
            except (OSError, ValueError):
                need(False, "náhled tohoto souboru nejde vytvořit")
    return send_file(tp, mimetype="image/jpeg", max_age=86400)


# Odkazy na ostatní části webu (až na konci souboru – části se navzájem volají,
# import tady funguje v libovolném pořadí načtení).
from archaweb.monitor import _TTL, backup_of, backup_roots, backup_targets
from archaweb.backups import BACKUP_JOBS  # noqa: E402
from archaweb.storage import pools, system_pools
from archaweb.system import lan_subnet


# ---------------------------------------------------------------- Pro televize (DLNA) – dlna.py přes pomocníka
@app.get("/api/dlna")
@login_required
def api_dlna():
    return jsonify(priv("dlna", cmd="status")["status"])


@app.post("/api/dlna")
@login_required
def api_dlna_set():
    d = request.get_json() or {}
    act = d.get("action")
    need(act in ("rescan", "name"), "neznámá akce")
    if act == "name":
        name = re.sub(r"[\r\n\"<>]", "", str(d.get("name", ""))).strip()[:40]
        with _cfg_write_lock:
            c = config()
            c["dlna_name"] = name
            save_json(CONF, c)
        priv("dlna", cmd="apply")
    else:
        priv("dlna", cmd="rescan")
    return jsonify({"ok": True})


# ---------------------------------------------------------------- FTP a SFTP – ftp.py přes pomocníka
# porty služeb NASu, které nemusí zrovna běžet (NFS, web, iSCSI, UPS, DLNA, aplikace, Syncthing, LLMNR)
FTP_RESERVED_PORTS = {2049, 8080, 3260, 3493, 8200, 2283, 8384, 22000, 21027, 5355, 5357}


def listening_ports():
    """TCP porty, na kterých NAS právě poslouchá (/proc/net/tcp a tcp6, stav LISTEN)."""
    out = set()
    for f in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            for line in open(f).read().splitlines()[1:]:
                p = line.split()
                if len(p) > 3 and p[3] == "0A":
                    out.add(int(p[1].rsplit(":", 1)[1], 16))
        except (OSError, ValueError):
            pass
    return out


@app.get("/api/ftp")
@login_required
def api_ftp():
    return jsonify(priv("ftp", cmd="status")["status"])


@app.post("/api/ftp")
@login_required
def api_ftp_set():
    d = request.get_json() or {}
    port = d.get("sftp_port", 2222)
    need(isinstance(port, int) and 1024 <= port <= 65535 and not 50000 <= port <= 50100,
         "port SFTP: 1024–65535 (kromě 50000–50100, ty patří pasivnímu FTP)")
    need(not d.get("sftp") or port not in FTP_RESERVED_PORTS, f"port {port} patří jiné službě NASu – zvol jiný, např. 2222")
    with _cfg_write_lock:
        c = config()
        mine = c.get("sftp_port") if c.get("sftp_enabled") else None    # port, na kterém SFTP běží už teď, je náš
        need(not d.get("sftp") or port == mine or port not in listening_ports(), f"port {port} už na NASu používá jiný program – zvol jiný, např. 2222")
        c["ftp_enabled"], c["ftp_plain"], c["sftp_enabled"] = bool(d.get("ftp")), bool(d.get("ftp")) and bool(d.get("plain")), bool(d.get("sftp"))
        c["sftp_port"] = port
        save_json(CONF, c)
    priv("ftp", cmd="apply")
    return jsonify({"ok": True})
