#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Web Holbox NAS → Cloudflare Pages (projekt holbox-web) přes API, bez Node.js / wrangleru.

Údaje: ~/.config/holbox-cf-pages.env (chmod 600, mimo Desktop – nesynchronizuje se):
    CF_API_TOKEN=…        (Account → Cloudflare Pages: Edit; Zone holbox.cz → DNS: Edit)
    CF_ACCOUNT_ID=…       (nepovinné – jinak se zjistí z tokenu)

Použití:
    cf_pages.py deploy <složka>        nahraje složku jako produkční nasazení (jen chybějící soubory)
    cf_pages.py domain holbox.cz            připojí doménu k projektu a přepne DNS záznam na Pages
    cf_pages.py status                 projekt, poslední nasazení, domény
Postup nahrání = Pages Direct Upload (stejný jako wrangler pages deploy): upload-token → check-missing →
upload → upsert-hashes → deployments s manifestem {"/cesta": hash}.
"""
import base64
import hashlib
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.request
import uuid

API = "https://api.cloudflare.com/client/v4"
PROJECT = "holbox-web"
ENV = os.path.expanduser("~/.config/holbox-cf-pages.env")
UA = "HolboxNAS-web-deploy/1.0"


def env():
    e = {}
    try:
        for line in open(ENV):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                e[k.strip()] = v.strip().strip('"')
    except OSError:
        sys.exit(f"chybí {ENV} (CF_API_TOKEN=…)")
    if not e.get("CF_API_TOKEN"):
        sys.exit(f"v {ENV} chybí CF_API_TOKEN")
    return e


def call(method, path, token, body=None, ctype="application/json", raw=False):
    url = path if path.startswith("http") else API + path
    data = None
    if body is not None:
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Authorization": f"Bearer {token}", "User-Agent": UA,
                                          **({"Content-Type": ctype} if data is not None else {})})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            out = r.read()
    except urllib.error.HTTPError as ex:
        out = ex.read()
        try:
            j = json.loads(out)
        except ValueError:
            sys.exit(f"{method} {path}: HTTP {ex.code} {out[:300]!r}")
        if raw:
            return j
        sys.exit(f"{method} {path}: HTTP {ex.code} {json.dumps(j.get('errors') or j)[:600]}")
    j = json.loads(out)
    if raw:
        return j
    if not j.get("success", True):
        sys.exit(f"{method} {path}: {json.dumps(j.get('errors'))[:600]}")
    return j.get("result")


def account(e):
    if e.get("CF_ACCOUNT_ID"):
        return e["CF_ACCOUNT_ID"]
    acc = call("GET", "/accounts", e["CF_API_TOKEN"])
    if not acc:                                   # token jen s Pages + DNS seznam účtů nevidí → účet podle zóny
        z = call("GET", "/zones?name=holbox.cz", e["CF_API_TOKEN"])
        if z:
            return z[0]["account"]["id"]
        sys.exit("token nevidí žádný účet – doplň CF_ACCOUNT_ID")
    if len(acc) > 1:
        sys.exit("token vidí víc účtů – doplň CF_ACCOUNT_ID: " + ", ".join(f"{a['name']}={a['id']}" for a in acc))
    return acc[0]["id"]


def project(e, acc, create=True):
    t = e["CF_API_TOKEN"]
    r = call("GET", f"/accounts/{acc}/pages/projects/{PROJECT}", t, raw=True)
    if r.get("success"):
        return r["result"]
    if not create:
        sys.exit(f"projekt {PROJECT} neexistuje")
    print(f"zakládám projekt Pages {PROJECT}")
    return call("POST", f"/accounts/{acc}/pages/projects", t, {"name": PROJECT, "production_branch": "main"})


WORKER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cloud", "holbox-api", "worker.js")
ROUTES = json.dumps({"version": 1, "include": ["/*"], "exclude": []})   # worker vidí i stránky (přesměrování staré adresy a www)


def bindings(e, acc):
    """D1 + tajné hodnoty pro funkce (/api/*) – nastaví se v projektu, platí pro další nasazení."""
    t = e["CF_API_TOKEN"]
    if not (e.get("HOLBOX_ADMIN_TOKEN") and e.get("HOLBOX_SALT")):
        return
    dbs = call("GET", f"/accounts/{acc}/d1/database?name=holbox", t) or []
    db = next((d for d in dbs if d["name"] == "holbox"), None) or call("POST", f"/accounts/{acc}/d1/database", t, {"name": "holbox"})
    conf = {"d1_databases": {"DB": {"id": db["uuid"]}},
            "env_vars": {"ADMIN_TOKEN": {"type": "secret_text", "value": e["HOLBOX_ADMIN_TOKEN"]},
                         "SALT": {"type": "secret_text", "value": e["HOLBOX_SALT"]}},
            "compatibility_date": "2026-11-01"}
    call("PATCH", f"/accounts/{acc}/pages/projects/{PROJECT}", t, {"deployment_configs": {"production": conf, "preview": conf}})


def deploy(folder):
    e = env()
    t, acc = e["CF_API_TOKEN"], account(e)
    project(e, acc)
    bindings(e, acc)
    files = {}
    for root, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for n in names:
            if n.startswith("."):
                continue
            p = os.path.join(root, n)
            data = open(p, "rb").read()
            b64 = base64.b64encode(data).decode()
            ext = os.path.splitext(n)[1].lstrip(".")
            h = hashlib.sha256((b64 + ext).encode()).hexdigest()[:32]      # klíč obsahu (32 hex jako u wrangleru)
            files["/" + os.path.relpath(p, folder).replace(os.sep, "/")] = (h, b64, mimetypes.guess_type(n)[0] or "application/octet-stream")
    if "/index.html" not in files:
        sys.exit("ve složce chybí index.html")
    jwt = call("GET", f"/accounts/{acc}/pages/projects/{PROJECT}/upload-token", t)["jwt"]
    hashes = sorted({v[0] for v in files.values()})
    missing = set(call("POST", "/pages/assets/check-missing", jwt, {"hashes": hashes}) or [])
    todo = [v for v in {v[0]: v for v in files.values()}.values() if v[0] in missing]
    def send(batch):
        call("POST", "/pages/assets/upload", jwt,
             [{"key": k, "value": v, "metadata": {"contentType": c}, "base64": True} for k, v, c in batch])
    batch, size = [], 0
    for h, b64, ct in todo:                        # dávky do ~40 MB / 500 souborů
        if batch and (size + len(b64) > 40 * 1024 * 1024 or len(batch) >= 500):
            send(batch)
            batch, size = [], 0
        batch.append((h, b64, ct))
        size += len(b64)
    if batch:
        send(batch)
    call("POST", "/pages/assets/upsert-hashes", jwt, {"hashes": hashes})
    manifest = json.dumps({k: v[0] for k, v in files.items()})
    bnd = uuid.uuid4().hex
    parts = [("manifest", manifest, None), ("branch", "main", None)]
    if os.path.exists(WORKER):                    # serverová část /api/* (Pages Functions, advanced mode)
        parts += [("_worker.js", open(WORKER).read(), "application/javascript"), ("_routes.json", ROUTES, "application/json")]
    body = b""
    for name, val, ct in parts:
        fn_ = f'; filename="{name}"' if ct else ""
        body += (f"--{bnd}\r\nContent-Disposition: form-data; name=\"{name}\"{fn_}\r\n"
                 + (f"Content-Type: {ct}\r\n" if ct else "") + f"\r\n{val}\r\n").encode()
    body += f"--{bnd}--\r\n".encode()
    d = call("POST", f"/accounts/{acc}/pages/projects/{PROJECT}/deployments", t, body,
             ctype=f"multipart/form-data; boundary={bnd}")
    print(f"nasazeno: {len(files)} souborů ({len(todo)} nových) → {d.get('url')}  [{d.get('id')}]")


def domain(name):
    e = env()
    t, acc = e["CF_API_TOKEN"], account(e)
    pr = project(e, acc, create=False)
    have = [x["name"] for x in call("GET", f"/accounts/{acc}/pages/projects/{PROJECT}/domains", t) or []]
    if name not in have:
        call("POST", f"/accounts/{acc}/pages/projects/{PROJECT}/domains", t, {"name": name})
        print(f"doména {name} přidána k projektu")
    target = pr.get("subdomain") or f"{PROJECT}.pages.dev"
    zone_name = ".".join(name.split(".")[-2:])
    zones = call("GET", f"/zones?name={zone_name}", t)
    if not zones:
        sys.exit(f"zóna {zone_name} není dostupná (token potřebuje Zone → DNS: Edit)")
    zid = zones[0]["id"]
    recs = call("GET", f"/zones/{zid}/dns_records?name={name}", t) or []
    for r in recs:
        if r["type"] == "CNAME" and r["content"] == target:
            print(f"DNS {name} už míří na {target}")
            break
        print(f"DNS {name}: {r['type']} {r['content']} → CNAME {target}")
        call("PUT", f"/zones/{zid}/dns_records/{r['id']}", t,
             {"type": "CNAME", "name": name, "content": target, "proxied": True, "ttl": 1,
              "comment": "Holbox NAS web – Cloudflare Pages"})
        break
    else:
        call("POST", f"/zones/{zid}/dns_records", t, {"type": "CNAME", "name": name, "content": target, "proxied": True, "ttl": 1})
        print(f"DNS {name}: nový CNAME {target}")


def undomain(name):
    """Odpojí doménu od projektu a smaže její CNAME na Pages."""
    e = env()
    t, acc = e["CF_API_TOKEN"], account(e)
    pr = project(e, acc, create=False)
    have = [x["name"] for x in call("GET", f"/accounts/{acc}/pages/projects/{PROJECT}/domains", t) or []]
    if name in have:
        call("DELETE", f"/accounts/{acc}/pages/projects/{PROJECT}/domains/{name}", t)
        print(f"doména {name} odebrána z projektu")
    target = pr.get("subdomain") or f"{PROJECT}.pages.dev"
    zones = call("GET", f"/zones?name={'.'.join(name.split('.')[-2:])}", t)
    if not zones:
        sys.exit("zóna není dostupná")
    zid = zones[0]["id"]
    for r in call("GET", f"/zones/{zid}/dns_records?name={name}", t) or []:
        if r["type"] == "CNAME" and r["content"] == target:
            call("DELETE", f"/zones/{zid}/dns_records/{r['id']}", t)
            print(f"DNS {name}: CNAME {target} smazán")
        else:
            print(f"DNS {name}: {r['type']} {r['content']} ponechán (nemíří na Pages)")


def status():
    e = env()
    t, acc = e["CF_API_TOKEN"], account(e)
    pr = project(e, acc, create=False)
    dep = pr.get("latest_deployment") or {}
    print(f"projekt {pr['name']} · {pr.get('subdomain')} · poslední nasazení {dep.get('created_on')} {dep.get('url')}")
    for x in call("GET", f"/accounts/{acc}/pages/projects/{PROJECT}/domains", t) or []:
        print(f"  doména {x['name']}: {x.get('status')}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["deploy"] and len(a) == 2:
        deploy(a[1])
    elif a[:1] == ["domain"] and len(a) == 2:
        domain(a[1])
    elif a[:1] == ["undomain"] and len(a) == 2:
        undomain(a[1])
    elif a[:1] == ["status"]:
        status()
    else:
        sys.exit(__doc__)
