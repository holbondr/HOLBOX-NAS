#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Nahraje instalační ISO z LXC 108 (/srv/repo/public/iso) do Cloudflare R2 → https://repo.holbox.cz/iso/.
Běží na LXC 108 (údaje /root/.config/holbox-r2.ini). Ponechá nejvýš 3 nejnovější ISO, uloží SHA256SUMS všech ponechaných.
Stahování z webu jde přes https://holbox.cz/download/<iso> (počítadlo) → přesměrování sem.
Použití: python3 r2_iso.py <verze>
"""
import configparser
import hashlib
import os
import re
import sys

import boto3
from boto3.s3.transfer import TransferConfig
from botocore.config import Config

VER = sys.argv[1]
SRC = "/srv/repo/public/iso"
NAME = f"holbox-nas-home-{VER}-amd64.iso"
KEEP = 3
cfg = configparser.ConfigParser()
cfg.read("/root/.config/holbox-r2.ini")
c = cfg["r2"]
B = c["bucket"]
s3 = boto3.client("s3", endpoint_url=c["endpoint"], aws_access_key_id=c["access_key_id"],
                  aws_secret_access_key=c["secret_access_key"], region_name="auto",
                  config=Config(retries={"max_attempts": 6, "mode": "standard"},
                                request_checksum_calculation="when_required", response_checksum_validation="when_required"))


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


path = os.path.join(SRC, NAME)
digest = sha(path)
print(f"nahrávám {NAME} ({os.path.getsize(path)} B, SHA256 {digest})")
s3.upload_file(path, B, "iso/" + NAME, ExtraArgs={"ContentType": "application/x-iso9660-image",
               "CacheControl": "public, max-age=31536000, immutable", "Metadata": {"sha256": digest}},
               Config=TransferConfig(multipart_threshold=64 << 20, multipart_chunksize=64 << 20, max_concurrency=4))
head = s3.head_object(Bucket=B, Key="iso/" + NAME)
assert head["ContentLength"] == os.path.getsize(path), "velikost na R2 nesedí"
ver = lambda k: tuple(int(x) for x in re.search(r"(\d+)\.(\d+)\.(\d+)", k).groups())
isos = sorted([o["Key"] for o in s3.list_objects_v2(Bucket=B, Prefix="iso/").get("Contents", []) if o["Key"].endswith(".iso")], key=ver)
for k in isos[:-KEEP]:
    s3.delete_object(Bucket=B, Key=k)
    print(f"✕ {k} (starší)")
sums = []
for k in isos[-KEEP:]:
    h = s3.head_object(Bucket=B, Key=k).get("Metadata", {}).get("sha256") or (digest if k.endswith(NAME) else "")
    if h:
        sums.append(f"{h}  {k[4:]}")
s3.put_object(Bucket=B, Key="iso/SHA256SUMS", Body=("\n".join(sums) + "\n").encode(), ContentType="text/plain; charset=utf-8",
              CacheControl="no-cache, max-age=0")
print("R2 iso/:", ", ".join(k[4:] for k in isos[-KEEP:]))
print("SHA256SUMS:\n" + "\n".join(sums))
