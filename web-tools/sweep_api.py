#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Kontrola před vydáním – běží NA testovacím NASu jako root (posílá ji web-tools/predvydani.sh).

Projde všechny GET cesty /api/… nainstalované verze tak, jak je volá prohlížeč: přes web
(uživatel archa → pomocník s pevným seznamem příkazů), s přihlášením správce. Parametry cest
(soubor, snapshot, úloha zálohy…) dosadí ze skutečných dat NASu. Každá odpověď kromě 2xx = chyba.
Návratový kód 1 = některá stránka nefunguje.
"""
import glob
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

APP = "/opt/mininas"
BASE = "http://127.0.0.1:8080"
CONF = "/etc/mininas/config.json"


def cookie():
    from flask import Flask
    from flask.sessions import SecureCookieSessionInterface
    c = json.load(open(CONF))
    a = Flask("sweep")
    a.secret_key = c["secret"]
    s = SecureCookieSessionInterface().get_signing_serializer(a)
    return "session=" + s.dumps({"user": c.get("admin_user", "admin"), "gen": int(c.get("sess_gen") or 0), "_permanent": True})


CK = cookie()


def get(path, raw=False):
    r = urllib.request.Request(BASE + path, headers={"Cookie": CK, "X-Requested-With": "sweep"})
    try:
        with urllib.request.urlopen(r, timeout=120) as f:
            body = f.read()
            return f.status, (body if raw else (json.loads(body) if body[:1] in (b"{", b"[") else body))
    except urllib.error.HTTPError as e:
        b = e.read()
        try:
            return e.code, json.loads(b).get("error", b[:200])
        except ValueError:
            return e.code, b[:200]


def call(method, path, body=None):
    r = urllib.request.Request(BASE + path, method=method, data=json.dumps(body or {}).encode(),
                               headers={"Cookie": CK, "Content-Type": "application/json", "X-MiniNAS": "1"})
    try:
        with urllib.request.urlopen(r, timeout=120) as f:
            return f.status, json.loads(f.read() or b"{}")
    except urllib.error.HTTPError as e:
        b = e.read()
        try:
            return e.code, json.loads(b).get("error", b[:200])
        except ValueError:
            return e.code, b[:200]


def write_test():
    """Zápisové akce na zkoušku (jen testovací NAS): složka + snapshot + uživatel – vytvořit a smazat."""
    bad = []
    st, s = get("/api/storage")
    pools = [p["name"] for p in (s.get("pools") or []) if p.get("health") == "ONLINE"] if isinstance(s, dict) else []
    if not pools:
        return ["zápis: na testovacím NASu není pool ONLINE"]
    ds = pools[0] + "/predvydani-test"

    def step(what, method, path, body):
        st, d = call(method, path, body)
        if not 200 <= st < 300:
            bad.append(f"zápis – {what}: {st} {d}")
        return st
    step("nová složka", "POST", "/api/datasets", {"parent": pools[0], "name": "predvydani-test", "compression": "lz4"})
    step("snapshot", "POST", "/api/snapshots", {"dataset": ds})
    st, sn = get("/api/snapshots")
    for x in (sn if isinstance(sn, list) else []):
        if x["name"].startswith(ds + "@"):
            step("smazání snapshotu", "DELETE", "/api/snapshots", {"name": x["name"]})
    step("smazání složky", "DELETE", "/api/datasets", {"name": ds, "confirm": "predvydani-test"})
    step("nový uživatel", "POST", "/api/users", {"name": "predtest", "password": "Predvydani-12345", "desc": "test"})
    step("smazání uživatele", "DELETE", "/api/users", {"name": "predtest"})
    step("upozornění přečtena", "POST", "/api/events/read", {})
    return bad


def routes():
    out = set()
    for f in glob.glob(APP + "/archaweb/*.py") + [APP + "/mininas.py"]:
        out |= set(re.findall(r'@app\.get\("(/api/[^"]*)"\)', open(f, encoding="utf-8").read()))
    return sorted(out)


IMG = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp")


def first_file(rel="", depth=0, img=False):
    """První soubor (img=True: obrázek) v prohlížeči souborů – pro files/raw, files/thumb, files/zip."""
    st, d = get("/api/files?path=" + urllib.parse.quote(rel))
    if st != 200 or not isinstance(d, dict):
        return None, None
    items = d.get("items") or d.get("entries") or []
    for it in items:
        if not it.get("dir") and not it.get("is_dir") and (not img or it.get("name", "").lower().endswith(IMG)):
            return rel, it.get("name")
    for it in items:
        if (it.get("dir") or it.get("is_dir")) and depth < 3:
            r = first_file((rel + "/" if rel else "") + it["name"], depth + 1, img)
            if r[1]:
                return r
    return rel, None


def params(r):
    """Cesta s parametry → konkrétní URL (nebo None = na tomhle NASu není co zkoušet)."""
    q = urllib.parse.quote
    if r in ("/api/files/raw", "/api/files/thumb"):
        d, n = first_file(img=r.endswith("thumb"))
        if not n:
            return None
        return r + "?path=" + q((d + "/" if d else "") + n)
    if r == "/api/files/zip":
        d, n = first_file()
        return r + "?path=" + q(d or "") + "&item=" + q(n) if n else None
    if r == "/api/snapshots/browse":
        st, d = get("/api/snapshots")
        snaps = d if isinstance(d, list) else (d.get("snapshots") or [] if isinstance(d, dict) else [])
        # zašifrovaná záloha (raw, bez klíče) správně hlásí „zamčená“ – vyzkoušej první snapshot, který jde otevřít
        for sn in snaps[:20]:
            if 200 <= get(r + "?name=" + q(sn["name"]), raw=True)[0] < 300:
                return r + "?name=" + q(sn["name"])
        return r + "?name=" + q(snaps[0]["name"]) if snaps else None
    if r == "/api/pair/in/versions":
        st, d = get("/api/pair")
        inc = (d.get("incoming") if isinstance(d, dict) else None) or []
        return r + "?name=" + q(inc[0]["name"]) if inc else None
    if r == "/api/vol-restore":                         # disk aplikace nebo iSCSI, je-li na NASu
        st, d = get("/api/iscsi")
        disks = (d.get("disks") if isinstance(d, dict) else None) or []
        if disks:
            return r + "?zvol=" + q(f"{disks[0]['pool']}/iscsi-{disks[0]['name']}")
        st, d = get("/api/apps")
        z = (((d.get("ha") or {}).get("conf") or {}).get("zvol") if isinstance(d, dict) else None)
        return r + "?zvol=" + q(z) if z else None
    if r in ("/api/pair/in/browse", "/api/pair/in/download"):
        return None                                   # potřebuje otevřenou verzi (POST /api/pair/in/open) – zkouší se ručně
    if r == "/api/backup/<jid>/log":
        st, d = get("/api/backup")
        jobs = (d.get("jobs") if isinstance(d, dict) else None) or []
        return f"/api/backup/{q(jobs[0]['id'])}/log" if jobs else None
    if r == "/api/space/view":                         # první složka (dataset) z Využití místa
        st, d = get("/api/usage")
        fs = [x["name"] for x in ((d.get("breakdown") if isinstance(d, dict) else None) or []) if x.get("kind") == "fs"]
        return r + "?ds=" + q(fs[0]) if fs else None
    if r == "/api/find":
        return r + "?q=test&src=snap,trash"
    if r == "/api/backup/<jid>/versions":              # jen záloha na disk se ZFS
        st, d = get("/api/backup")
        jobs = [j for j in ((d.get("jobs") if isinstance(d, dict) else None) or []) if j.get("type") == "local"]
        return f"/api/backup/{q(jobs[0]['id'])}/versions" if jobs else None
    if r == "/api/feedback/<thread>":
        st, d = get("/api/feedback")
        th = (d.get("threads") if isinstance(d, dict) else None) or []
        return f"/api/feedback/{q(th[0]['thread'])}" if th else None
    if r == "/api/update/backups/<name>":
        st, d = get("/api/update/rollback")
        b = (d.get("backups") if isinstance(d, dict) else None) or []
        return f"/api/update/backups/{q(b[0]['name'])}" if b else None
    if r == "/api/protokol/file/<name>":                # servisní protokol: když žádný není, vytvořit (ověří i generování PDF)
        st, d = get("/api/protokol")
        lst = (d.get("list") if isinstance(d, dict) else None) or []
        if not lst:
            st, c = call("POST", "/api/protokol/create", {})
            if st != 200:
                return "?"
            lst = [{"name": c["name"]}]
        return f"/api/protokol/file/{q(lst[0]['name'])}"
    if "<" in r:
        return "?"
    return r


def main():
    bad, skip, ok = [], [], 0
    for r in routes():
        u = params(r)
        if u is None:
            skip.append(r)
            continue
        if u == "?":
            bad.append(f"{r}: neznámý parametr – doplň ho do web-tools/sweep_api.py")
            continue
        st, d = get(u, raw=True)
        if 200 <= st < 300:
            ok += 1
        else:
            bad.append(f"{u}: {st} {d if isinstance(d, str) else d!r}"[:300])
    print(f"sweep: {ok} GET stránek OK" + (f", bez dat k vyzkoušení: {', '.join(skip)}" if skip else ""))
    wb = write_test()
    print("zápis: složka, snapshot, uživatel, upozornění – " + ("OK" if not wb else f"{len(wb)} chyb"))
    bad += wb
    for b in bad:
        print("  ✗ " + b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
