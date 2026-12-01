#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Nasadí Worker holbox-api (zprávy autorovi, později statistika) na Cloudflare.

- databáze D1 „holbox“ (založí, když chybí),
- tajné hodnoty ADMIN_TOKEN (pro Node-RED) a SALT – vygenerují se jednou a uloží do ~/.config/holbox-cf-pages.env,
- nahraje worker.js jako ES modul s vazbou DB + tajnými hodnotami,
- trasa holbox.cz/api/* → holbox-api (potřebuje oprávnění Zone → Workers Routes → Edit).
Použití: cloud/holbox-api/deploy.py [--route-only]
"""
import json
import os
import secrets
import sys
import urllib.error
import urllib.request
import uuid

API = "https://api.cloudflare.com/client/v4"
ENV = os.path.expanduser("~/.config/holbox-cf-pages.env")
NAME, DB_NAME, HOST = "holbox-api", "holbox", "holbox.cz"
HERE = os.path.dirname(os.path.abspath(__file__))


def env_load():
    e = {}
    for line in open(ENV):
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            e[k.strip()] = v.strip()
    return e


def env_add(k, v):
    with open(ENV, "a") as f:
        f.write(f"{k}={v}\n")
    os.chmod(ENV, 0o600)


def call(method, path, tok, body=None, ctype="application/json", ok404=False):
    data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    req = urllib.request.Request(API + path, data=data, method=method,
                                 headers={"Authorization": "Bearer " + tok, "User-Agent": "HolboxNAS-deploy/1.0",
                                          **({"Content-Type": ctype} if data is not None else {})})
    try:
        return json.load(urllib.request.urlopen(req, timeout=120)).get("result")
    except urllib.error.HTTPError as ex:
        txt = ex.read().decode(errors="replace")
        if ok404 and ex.code == 404:
            return None
        sys.exit(f"{method} {path}: HTTP {ex.code} {txt[:500]}")


def main():
    e = env_load()
    tok = e["CF_API_TOKEN"]
    zone = call("GET", f"/zones?name={HOST.split('.', 1)[1]}", tok)[0]
    acc, zid = zone["account"]["id"], zone["id"]
    for k in ("HOLBOX_ADMIN_TOKEN", "HOLBOX_SALT"):
        if not e.get(k):
            e[k] = secrets.token_hex(32)
            env_add(k, e[k])
            print(f"vygenerováno {k} (uloženo v {ENV})")
    if "--route-only" not in sys.argv:
        dbs = call("GET", f"/accounts/{acc}/d1/database?name={DB_NAME}", tok) or []
        db = next((d for d in dbs if d["name"] == DB_NAME), None) or call("POST", f"/accounts/{acc}/d1/database", tok, {"name": DB_NAME})
        print(f"D1 {DB_NAME}: {db['uuid']}")
        meta = {"main_module": "worker.js", "compatibility_date": "2026-11-01",
                "bindings": [{"type": "d1", "name": "DB", "id": db["uuid"]},
                             {"type": "secret_text", "name": "ADMIN_TOKEN", "text": e["HOLBOX_ADMIN_TOKEN"]},
                             {"type": "secret_text", "name": "SALT", "text": e["HOLBOX_SALT"]}]}
        code = open(os.path.join(HERE, "worker.js"), "rb").read()
        b = uuid.uuid4().hex
        body = (f"--{b}\r\nContent-Disposition: form-data; name=\"metadata\"\r\nContent-Type: application/json\r\n\r\n"
                f"{json.dumps(meta)}\r\n--{b}\r\nContent-Disposition: form-data; name=\"worker.js\"; filename=\"worker.js\"\r\n"
                f"Content-Type: application/javascript+module\r\n\r\n").encode() + code + f"\r\n--{b}--\r\n".encode()
        call("PUT", f"/accounts/{acc}/workers/scripts/{NAME}", tok, body, ctype=f"multipart/form-data; boundary={b}")
        print(f"Worker {NAME} nahrán")
    pattern = f"{HOST}/api/*"
    routes = call("GET", f"/zones/{zid}/workers/routes", tok) or []
    if any(r["pattern"] == pattern for r in routes):
        print(f"trasa {pattern} už existuje")
    else:
        call("POST", f"/zones/{zid}/workers/routes", tok, {"pattern": pattern, "script": NAME})
        print(f"trasa {pattern} → {NAME}")


if __name__ == "__main__":
    main()
