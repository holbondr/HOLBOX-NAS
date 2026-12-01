#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS: zrcadlo podepsaného repa z LXC 108 (/srv/repo/public) do Cloudflare R2 → https://repo.holbox.cz/

Běží NA LXC 108 (volá ho packaging/publish.sh). Podpisový klíč nikdy neopouští LXC 108 – nahrávají se jen hotové
podepsané soubory. Přihlašovací údaje: /root/.config/holbox-r2.ini (jen root):
    [r2]
    endpoint = https://<account>.r2.cloudflarestorage.com
    access_key_id = …
    secret_access_key = …
    bucket = holbox-repo

Pořadí: balíčky (pool) → klíč a changelog → Packages → Release/InRelease (podpis) → smazání starých balíčků.
Indexy se při chybě spojení zkoušejí znovu (krátké okno Packages ≠ InRelease nesmí zůstat viset). Staré balíčky
a indexy se mažou až 24 h poté, co zmizely lokálně – NAS, který si seznam stáhl těsně předtím, je ještě stáhne.
NAS tak nikdy neuvidí seznam s balíčkem, který ještě není nahraný. Cache: seznamy no-cache (nové verze hned),
balíčky natrvalo (název souboru = verze). Soubor se nahraje, jen když se liší obsah (MD5 = ETag) nebo hlavička cache.
ISO, kanál trixie-testing a pomocné soubory se do R2 zatím NEposílají.
Použití: r2_sync.py [--dry-run]
"""
import configparser
import hashlib
import os
import sys

import boto3
from botocore.config import Config

SRC = "/srv/repo/public"
LONG = "public, max-age=31536000, immutable"
NOC = "no-cache, max-age=0"
TYPES = {".deb": "application/vnd.debian.binary-package", ".gz": "application/gzip", ".gpg": "application/pgp-keys",
         ".md": "text/markdown; charset=utf-8"}
DRY = "--dry-run" in sys.argv

cfg = configparser.ConfigParser()
cfg.read("/root/.config/holbox-r2.ini")
c = cfg["r2"]
BUCKET = c["bucket"]
s3 = boto3.client("s3", endpoint_url=c["endpoint"], aws_access_key_id=c["access_key_id"],
                  aws_secret_access_key=c["secret_access_key"], region_name="auto",
                  config=Config(retries={"max_attempts": 6, "mode": "standard"},
                                request_checksum_calculation="when_required",
                                response_checksum_validation="when_required"))
changed = 0


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def put(local, key, cache):
    """Nahraje soubor, pokud se v R2 liší obsah nebo hlavička cache."""
    global changed
    path = os.path.join(SRC, local)
    want = md5(path)
    try:
        h = s3.head_object(Bucket=BUCKET, Key=key)
        if h["ETag"].strip('"') == want and h.get("CacheControl") == cache:
            return
    except s3.exceptions.ClientError:
        pass
    ext = os.path.splitext(key)[1]
    typ = TYPES.get(ext, "text/plain; charset=utf-8")
    print(f"↑ {key}")
    changed += 1
    if DRY:
        return
    with open(path, "rb") as f:
        s3.put_object(Bucket=BUCKET, Key=key, Body=f, CacheControl=cache, ContentType=typ, ContentMD5=__import__("base64").b64encode(bytes.fromhex(want)).decode())


def walk(sub):
    for root, _dirs, files in os.walk(os.path.join(SRC, sub)):
        for fn in sorted(files):
            yield os.path.relpath(os.path.join(root, fn), SRC)


pool = sorted(walk("pool"))
for f in pool:
    put(f, f, LONG)
put("enterprise-nas.gpg", "archa-nas.gpg", NOC)
put("changelog.md", "changelog.md", NOC)
if os.path.exists(os.path.join(SRC, "changelog-en.md")):
    put("changelog-en.md", "changelog-en.md", NOC)
dists = sorted(walk("dists/trixie"))
import time
for attempt in range(1, 4):
    try:
        for f in [x for x in dists if "/main/" in x]:    # nejdřív Packages
            put(f, f, NOC)
        for f in [x for x in dists if "/main/" not in x]:  # pak Release, Release.gpg, InRelease
            put(f, f, NOC)
        break
    except Exception as e:                               # i chyba spojení (ne jen ClientError) – indexy dotáhnout
        print(f"! indexy, pokus {attempt}: {e}")
        if attempt == 3:
            raise
        time.sleep(10 * attempt)

# úklid: balíčky a seznamy, které už lokálně nejsou (nic jiného se nemaže) – až po 24 h od zmizení
import json
PEND = "/root/.cache/archa-r2-smazat.json"
GRACE = 24 * 3600
try:
    pend = json.load(open(PEND))
except (OSError, ValueError):
    pend = {}
keep = set(pool) | set(dists) | {"archa-nas.gpg", "changelog.md", "changelog-en.md"}
now, seen = int(time.time()), {}
for page in s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET):
    for o in page.get("Contents", []):
        k = o["Key"]
        if (k.startswith("pool/") or k.startswith("dists/")) and k not in keep:
            since = int(pend.get(k, now))
            if now - since < GRACE:
                seen[k] = since
                print(f"… {k} (smaže se po {time.strftime('%d.%m. %H:%M', time.localtime(since + GRACE))})")
                continue
            print(f"✕ {k}")
            changed += 1
            if not DRY:
                s3.delete_object(Bucket=BUCKET, Key=k)
if not DRY:
    os.makedirs(os.path.dirname(PEND), exist_ok=True)
    json.dump(seen, open(PEND, "w"))
print(f"R2 {BUCKET}: {'změn by bylo' if DRY else 'změněno'} {changed}")
