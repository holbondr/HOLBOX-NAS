#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – knihovna ISO pro vlastní virtuální počítače: stažení ISO z odkazu (běží jako root na pozadí,
archa-iso-fetch.service, spouští pomocník). Stahuje do skryté složky knihovny, průběžně zapisuje průběh pro web,
ověří SHA256 (když ho uživatel zadal) a že jde o obraz CD/disku, teprve pak soubor přesune do knihovny."""
import grp
import hashlib
import json
import os
import pwd
import sys
import time
import urllib.parse
import urllib.error
import urllib.request
import zlib

STATE = "/var/lib/archa-nas/vm/iso-fetch.json"
UA = {"User-Agent": "HolboxNAS"}


def save(**kw):
    try:
        st = json.load(open(STATE))
    except (OSError, ValueError):
        st = {}
    st.update(kw, t=int(time.time()))
    with open(STATE + ".tmp", "w") as f:
        json.dump(st, f)
    os.chmod(STATE + ".tmp", 0o644)
    os.replace(STATE + ".tmp", STATE)


def is_image(path):
    with open(path, "rb") as f:
        head = f.read(65536)
        f.seek(32769)
        cd = f.read(5)
        f.seek(0x9001)
        cd2 = f.read(5)
    return cd in (b"CD001", b"BEA01", b"NSR02", b"NSR03") or cd2 in (b"CD001", b"BEA01", b"NSR02") \
        or head[510:512] == b"\x55\xaa" or head[512:520] == b"EFI PART"


def why(e):
    """Srozumitelná příčina chyby stažení (rozhraní ji přeloží do angličtiny – static/i18n.js)."""
    import errno
    import socket
    if isinstance(e, RuntimeError):
        return str(e)
    if isinstance(e, urllib.error.HTTPError):
        return f"server odpověděl chybou {e.code} – zkontroluj odkaz"
    if isinstance(e, (socket.timeout, TimeoutError)) or "timed out" in str(e):
        return "server přestal odpovídat – zkus to znovu později"
    if isinstance(e, urllib.error.URLError):
        return "se serverem se nepodařilo spojit – zkontroluj odkaz a připojení NASu k internetu"
    if isinstance(e, OSError) and e.errno == errno.ENOSPC:
        return "na poolu došlo místo"
    return str(e)


def fetch(url, dst, sha):
    up = os.path.join(os.path.dirname(dst), ".nahravani")
    os.makedirs(up, mode=0o700, exist_ok=True)
    part = os.path.join(up, "stahovani-" + hashlib.sha1(dst.encode()).hexdigest()[:12] + ".part")
    h = hashlib.sha256()                      # SHA256 ze stránky výrobce platí pro stažený soubor (u .gz zabalený)
    gz = urllib.parse.urlsplit(url).path.lower().endswith(".gz")
    z = zlib.decompressobj(16 + zlib.MAX_WBITS) if gz else None
    try:
        save(state="download", done=0, total=0, msg="")
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r, open(part, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            got, last = 0, 0
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                h.update(b)
                got += len(b)                             # průběh podle staženého (u .gz zabaleného) objemu
                if z and not z.eof:
                    b = z.decompress(b)                   # data za koncem gzipu (podpis obrazu OpenWrt) se zahodí
                elif z:
                    b = b""
                f.write(b)
                if time.time() - last > 1:
                    save(state="download", done=got, total=total)
                    last = time.time()
        save(state="check", done=got, total=total or got)
        if sha and h.hexdigest() != sha:
            raise RuntimeError("kontrolní součet SHA256 nesouhlasí – soubor je poškozený nebo jiný, než čekáš")
        if z and not z.eof:
            raise RuntimeError("zabalený soubor (.gz) je neúplný")
        if not is_image(part):
            raise RuntimeError("stažený soubor není obraz CD/DVD (ISO) ani disku – odkaz asi vede na webovou stránku")
        if os.path.lexists(dst):
            raise RuntimeError("ISO s tímto názvem už v knihovně je")
        os.chown(part, pwd.getpwnam("nas").pw_uid, grp.getgrnam("archa-users").gr_gid)
        os.chmod(part, 0o664)
        os.rename(part, dst)
        save(state="done", sha256=h.hexdigest(), path=dst)
        return 0
    except Exception as e:
        save(state="error", msg=why(e)[:300])
        return 1
    finally:
        if os.path.exists(part):
            os.remove(part)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) >= 3 and a[0] == "fetch":
        sys.exit(fetch(a[1], a[2], a[3] if len(a) > 3 else ""))
    print("použití: isolib.py fetch <url> <cíl> [sha256]", file=sys.stderr)
    sys.exit(2)
