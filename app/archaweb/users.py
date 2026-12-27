# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – web: uživatelé, skupiny, kvóty."""
import re
import time
from flask import jsonify, request
from archaweb.core import (CmdError, GROUPS, SHARES, SMB_GROUP, SMB_USER, UQUOTA, USERS, app, load_json,
    login_required, need, priv, run, save_json, sh)


# ---------------------------------------------------------------- uživatelé

UNAME_RE = re.compile(r"^[a-z][a-z0-9_-]{1,31}$")
RESERVED = {"root", "admin", "nobody", "daemon", "bin", "sys", "www-data", "sshd", "backup", "guest", "nogroup", "nikdo-archa", "anonymous"}


def ensure_group():
    if run("getent", "group", SMB_GROUP, check=False).strip() == "":
        run("groupadd", "--system", SMB_GROUP)


def set_smb_password(name, pw):
    need(len(pw) >= 6, "heslo aspoň 6 znaků")
    need("\n" not in pw and "\r" not in pw, "heslo nesmí obsahovat konec řádku")
    rc, _out, err = sh(["smbpasswd", "-s", "-a", name], input=f"{pw}\n{pw}\n")
    need(rc == 0, err.strip() or "smbpasswd selhal")


def check_user(name):
    need(name in [u["name"] for u in users()], "neznámý uživatel")


@app.get("/api/users")
@login_required
def api_users():
    smb = smb_users()
    shares = load_json(SHARES, [])
    gs = groups()
    qds = quota_datasets()
    space = {q["dataset"]: user_space(q["dataset"]) for q in qds}
    out = []
    for u in users():
        acc = []
        for s in shares:
            a, via = effective_access(s, u["name"])
            if a:
                acc.append({"share": s["name"], "access": a, "guest": bool(s.get("guest")), "via": via})
        quota = {d: space[d].get(u["name"], {"used": 0, "quota": 0}) for d in space}
        out.append(dict(u, has_password=u["name"] in smb, disabled=smb.get(u["name"], {}).get("disabled", False), shares=acc,
                        groups=[g["name"] for g in gs if u["name"] in g["members"]], quota=quota))
    gout = []
    for g in gs:
        acc = []
        for s in shares:
            v = share_access(s)["groups"].get(g["name"]) if s.get("smb") and not s.get("guest") else None
            if v:
                acc.append({"share": s["name"], "access": "ro" if s.get("readonly") else v})
        gout.append(dict(g, shares=acc))
    ds_free = {d["name"]: d.get("avail", 0) for d in datasets()}
    smeta = [{"name": x["name"], "mode": share_access(x)["mode"], "readonly": bool(x.get("readonly")),
              "users": share_access(x)["users"]} for x in shares if x.get("smb") and not x.get("guest")]
    return jsonify({"users": out, "groups": gout, "shares": smeta,
                    "quota_datasets": [dict(q, label=q["share"], avail=ds_free.get(q["dataset"], 0), owner=owner_state(q["dataset"]))
                                       for q in qds]})


def _set_groups_of(name, wanted):
    """Zařadit uživatele přesně do skupin `wanted` (ostatní skupiny ho ztratí)."""
    gl = load_json(GROUPS, [])
    names = {g.get("name") for g in gl if isinstance(g, dict)}
    need(all(w in names for w in wanted), "neznámá skupina")
    for g in gl:
        if not isinstance(g, dict):
            continue
        m = [x for x in g.get("members") or [] if x != name]
        if g.get("name") in wanted:
            m.append(name)
        g["members"] = m
    save_json(GROUPS, gl)


def _set_access_of(name, wanted):
    """Přístup uživatele ke sdíleným složkám z dialogu uživatele: {sdílení: "rw"|"ro"|""}. Sdílení pro „všechny
    uživatele“, kam uživatel nemá mít plný přístup, se převede na „jen vybraní“ – ostatní si zachovají čtení i zápis."""
    if not isinstance(wanted, dict) or not wanted:
        return
    shares = load_json(SHARES, [])
    smb = smb_users()
    everyone = [u["name"] for u in users() if u["name"] != SMB_USER or SMB_USER in smb]   # nas bez hesla se nepřihlásí
    changed = False
    for x in shares:
        if x["name"] not in wanted or not x.get("smb") or x.get("guest"):
            continue
        v = wanted[x["name"]]
        need(v in ("rw", "ro", ""), "neplatné oprávnění")
        a = share_access(x)
        if a["mode"] == "all":
            if v == "rw":
                continue
            a = {"mode": "custom", "users": {u: "rw" for u in everyone}, "groups": {}}
        if v:
            a["users"][name] = v
        else:
            a["users"].pop(name, None)
        x["access"] = a
        changed = True
    if changed:
        save_json(SHARES, shares)


def parse_size(v):
    """„100G“, „1.5T“, „500 MB“, „0“/„“ → bajty (0 = bez omezení)."""
    v = str(v or "").strip().upper().replace(",", ".").replace(" ", "").rstrip("B").rstrip("I")
    if v in ("", "0", "NONE"):
        return 0
    m = re.match(r"^(\d+(?:\.\d+)?)([KMGT]?)$", v)
    need(m, "kvóta např. 100G, 1.5T nebo 500M (prázdné = bez omezení)")
    n = int(float(m.group(1)) * 1000 ** "_KMGT".index(m.group(2) or "G"))   # číslo bez jednotky = GB
    need(n == 0 or n >= 1000 ** 2, "kvóta aspoň 1M")
    return n


def set_user_quotas(name, quotas):
    """quotas = {dataset: "100G"|""}; jen sdílené složky. Složka s první kvótou přejde na „soubory patří autorovi“."""
    allowed = {q["dataset"] for q in quota_datasets()}
    have = {x["name"] for x in datasets()}
    uq = {k: v for k, v in load_json(UQUOTA, {}).items() if k in have}   # složka smazaná / pool odpojený → pryč
    for d, v in (quotas or {}).items():
        need(d in allowed, "kvóta jde nastavit jen u složky sdílené přes SMB")
        n = parse_size(v)
        run("zfs", "set", f"userquota@{name}={n if n else 'none'}", d)
        cur = uq.setdefault(d, {})
        if n:
            cur[name] = n
        else:
            cur.pop(name, None)
        if not cur:
            uq.pop(d, None)
    save_json(UQUOTA, uq)
    for d in uq:
        try:
            priv("owner_prepare", dataset=d)       # jen poprvé (pomocník si pamatuje převedené složky)
        except CmdError:
            pass
    apply_shares()


@app.post("/api/users/<name>/quota")
@login_required
def api_user_quota(name):
    check_user(name)
    set_user_quotas(name, (request.get_json() or {}).get("quotas") or {})
    return jsonify({"ok": True})


@app.post("/api/groups")
@login_required
def api_group_save():
    d = request.get_json() or {}
    name = re.sub(r"\s+", " ", str(d.get("name", ""))).strip()
    need(GROUP_RE.match(name), "název skupiny: 1–32 znaků bez < > \" ' & / \\")
    orig = d.get("orig")
    gl = [g for g in load_json(GROUPS, []) if isinstance(g, dict)]
    need(name.lower() not in [g["name"].lower() for g in gl if g["name"] != orig], "skupina s tímto názvem už existuje")
    need(orig is None or orig in [g["name"] for g in gl], "neznámá skupina")
    known = {u["name"] for u in users()}
    members = [m for m in dict.fromkeys(d.get("members") or []) if m in known]
    g = {"name": name, "desc": re.sub(r"[<>\r\n]", "", str(d.get("desc", ""))).strip()[:60], "members": members}
    gl = [x for x in gl if x["name"] != orig] + [g]
    save_json(GROUPS, sorted(gl, key=lambda x: x["name"].lower()))
    if orig and orig != name:                       # přejmenování → oprávnění ve sdíleních pod novým názvem
        shares = load_json(SHARES, [])
        for s in shares:
            gr = (s.get("access") or {}).get("groups") or {}
            if orig in gr:
                gr[name] = gr.pop(orig)
        save_json(SHARES, shares)
    apply_shares()
    return jsonify({"ok": True})


@app.delete("/api/groups")
@login_required
def api_group_delete():
    name = (request.get_json() or {}).get("name", "")
    gl = [g for g in load_json(GROUPS, []) if isinstance(g, dict)]
    need(name in [g["name"] for g in gl], "neznámá skupina")
    save_json(GROUPS, [g for g in gl if g["name"] != name])
    shares = load_json(SHARES, [])
    for s in shares:
        ((s.get("access") or {}).get("groups") or {}).pop(name, None)
    save_json(SHARES, shares)
    apply_shares()
    return jsonify({"ok": True})


@app.post("/api/users")
@login_required
def api_user_save():
    d = request.get_json() or {}
    name = (d.get("name") or "").strip().lower()
    desc = re.sub(r"[<>:\r\n,]", "", str(d.get("desc", ""))).strip()[:60]
    us = load_json(USERS, [])
    if d.get("edit"):
        check_user(name)
        if name != SMB_USER:
            for u in us:
                if u["name"] == name:
                    u["desc"] = desc
            save_json(USERS, us)
        if d.get("password"):
            set_smb_password(name, d["password"])
        if isinstance(d.get("groups"), list):
            _set_groups_of(name, d["groups"])
        _set_access_of(name, d.get("access"))
        if isinstance(d.get("quotas"), dict):
            set_user_quotas(name, d["quotas"])
        elif isinstance(d.get("groups"), list) or d.get("access"):
            apply_shares()
        return jsonify({"ok": True})
    need(UNAME_RE.match(name), "jméno: malá písmena bez diakritiky, čísla, _ -, 2–32 znaků, začíná písmenem")
    need(name not in RESERVED and name not in [u["name"] for u in users()], "toto jméno nejde použít nebo už existuje")
    need(run("getent", "passwd", name, check=False).strip() == "", "v systému už takový účet je – zvol jiné jméno")
    need(len(d.get("password") or "") >= 6, "heslo aspoň 6 znaků")
    # skupiny a přístupy ověřit dřív, než účet vznikne (jinak by chyba nechala napůl založeného uživatele)
    wg = d.get("groups") or []
    need(isinstance(wg, list) and all(w in {g.get("name") for g in load_json(GROUPS, []) if isinstance(g, dict)} for w in wg), "neznámá skupina")
    wa = d.get("access")
    need(wa is None or (isinstance(wa, dict) and all(v in ("rw", "ro", "") for v in wa.values())), "neplatné oprávnění")
    ensure_group()
    run("useradd", "--no-create-home", "--shell", "/usr/sbin/nologin", "--gid", SMB_GROUP, "--comment", desc or name, name)
    try:
        set_smb_password(name, d["password"])
    except CmdError:
        run("userdel", name, check=False)
        raise
    us.append({"name": name, "desc": desc, "created": int(time.time())})
    save_json(USERS, us)
    if d.get("groups"):
        _set_groups_of(name, d["groups"])
    _set_access_of(name, d.get("access"))
    if isinstance(d.get("quotas"), dict) and any(v for v in d["quotas"].values()):
        set_user_quotas(name, d["quotas"])
    else:
        apply_shares()              # nový uživatel: i odkazy koše v podsložkách-datasetech (bez nich by se jeho smazání nechytala)
    return jsonify({"ok": True})


@app.post("/api/users/<name>/enable")
@login_required
def api_user_enable(name):
    check_user(name)
    en = bool((request.get_json() or {}).get("enabled"))
    need(name in smb_users(), "uživatel nemá heslo – nejdřív ho nastav")
    run("smbpasswd", "-e" if en else "-d", name)
    return jsonify({"ok": True})


@app.delete("/api/users")
@login_required
def api_user_delete():
    name = (request.get_json() or {}).get("name", "")
    check_user(name)
    need(name != SMB_USER, "výchozí účet nas nejde smazat")
    uq = load_json(UQUOTA, {})                     # kvóty zrušit dřív, než zmizí systémový účet
    have = {x["name"] for x in datasets()}
    for d in list(uq):
        if name in uq[d]:
            if d in have:                          # složka mezitím smazaná / pool odpojený → kvóta už není kde rušit
                try:                               # (pomocník by „zfs set“ u neexistující složky odmítl a uživatel by nešel smazat)
                    run("zfs", "set", f"userquota@{name}=none", d, check=False)
                except CmdError:
                    pass
            uq[d].pop(name)
            if not uq[d]:
                uq.pop(d)
    save_json(UQUOTA, uq)
    gl = load_json(GROUPS, [])
    for g in gl:
        if isinstance(g, dict):
            g["members"] = [m for m in g.get("members") or [] if m != name]
    save_json(GROUPS, gl)
    run("smbpasswd", "-x", name, check=False)
    run("userdel", name, check=False)
    save_json(USERS, [u for u in load_json(USERS, []) if u["name"] != name])
    shares = load_json(SHARES, [])
    for s in shares:                                 # odebrat z přístupů ke sdílení
        if (s.get("access") or {}).get("mode") == "custom":
            (s["access"].get("users") or {}).pop(name, None)
    save_json(SHARES, shares)
    apply_shares()
    return jsonify({"ok": True})


# Odkazy na ostatní části webu (až na konci souboru – části se navzájem volají,
# import tady funguje v libovolném pořadí načtení).
from archaweb.shares import (GROUP_RE, apply_shares, datasets, effective_access, groups, owner_state,
    quota_datasets, share_access, smb_users, user_space, users)
