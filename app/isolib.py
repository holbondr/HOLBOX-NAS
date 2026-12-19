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


MOVE_STATE = "/var/lib/archa-nas/vm/iso-move.json"
VM_CONF = "/etc/archa-nas/vm"
SKIP_DIRS = {".nahravani", ".zfs"}


def save_move(**kw):
    try:
        st = json.load(open(MOVE_STATE))
    except (OSError, ValueError):
        st = {}
    st.update(kw, t=int(time.time()))
    with open(MOVE_STATE + ".tmp", "w") as f:
        json.dump(st, f)
    os.chmod(MOVE_STATE + ".tmp", 0o644)
    os.replace(MOVE_STATE + ".tmp", MOVE_STATE)


def lib_dir(pool):
    """Přípojný bod datasetu <pool>/ISO (zfs get), nebo ""."""
    import subprocess
    r = subprocess.run(["zfs", "get", "-H", "-o", "value", "mountpoint,mounted", f"{pool}/ISO"], capture_output=True, text=True)
    v = r.stdout.split("\n")
    return v[0].strip() if r.returncode == 0 and len(v) > 1 and v[1].strip() == "yes" else ""


def sha_file(path, prog=None):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(4 << 20)
            if not b:
                return h.hexdigest()
            h.update(b)
            if prog:
                prog(len(b))


def move(to, srcs):
    """Přesune knihovnu ISO z poolů srcs na pool to: zkopíruje soubory (bez rozpracovaných nahrávání a návnad hlídače),
    ověří SHA256, přepojí virtuální počítače na nové cesty a teprve pak smaže staré datasety <pool>/ISO."""
    import subprocess
    dst = lib_dir(to)
    try:
        if not dst:
            raise RuntimeError("cílová knihovna se nepřipojila")
        files = []                                   # (zdroj, relativní cesta)
        for p in srcs:
            d = lib_dir(p)
            if not d:
                continue
            for dp, dn, fs in os.walk(d):
                dn[:] = [x for x in dn if x not in SKIP_DIRS]
                for x in fs:
                    sp = os.path.join(dp, x)
                    if os.path.islink(sp) or not os.path.isfile(sp) or x.startswith("_holbox_hlidac") or x.endswith(".part"):
                        continue
                    files.append((sp, os.path.relpath(sp, d)))
        total = sum(os.path.getsize(f) for f, _ in files) * 2          # kopie + ověření
        done = [0]
        last = [0.0]

        def prog(n):
            done[0] += n
            if time.time() - last[0] > 1:
                save_move(state="copy", done=done[0], total=total)
                last[0] = time.time()
        save_move(state="copy", done=0, total=total, count=len(files))
        moved = {}
        for sp, rel in files:
            tp = os.path.join(dst, rel)
            if os.path.exists(tp) and os.path.getsize(tp) == os.path.getsize(sp):
                if sha_file(tp) == sha_file(sp):     # stejný soubor už v cíli je
                    moved[sp] = tp
                    prog(2 * os.path.getsize(sp))
                    continue
                b, e = os.path.splitext(rel)
                tp = os.path.join(dst, f"{b} (přesunuto){e}")
            os.makedirs(os.path.dirname(tp), exist_ok=True)
            part = tp + ".holbox-presun.part"
            save_move(file=os.path.basename(sp))
            h = hashlib.sha256()
            with open(sp, "rb") as fi, open(part, "wb") as fo:
                while True:
                    b = fi.read(4 << 20)
                    if not b:
                        break
                    h.update(b)
                    fo.write(b)
                    prog(len(b))
                fo.flush()
                os.fsync(fo.fileno())
            if sha_file(part, prog) != h.hexdigest():
                os.remove(part)
                raise RuntimeError(f"kopie souboru {os.path.basename(sp)} nesouhlasí – nic se nesmazalo")
            st = os.stat(sp)
            os.chown(part, st.st_uid, st.st_gid)
            os.chmod(part, st.st_mode & 0o7777)
            os.utime(part, (st.st_atime, st.st_mtime))
            os.rename(part, tp)
            moved[sp] = tp
        save_move(state="vm", done=total, total=total, file="")
        for f in os.listdir(VM_CONF) if os.path.isdir(VM_CONF) else []:      # virtuální počítače → nové cesty
            cp = os.path.join(VM_CONF, f)
            if not f.endswith(".json"):
                continue
            try:
                c = json.load(open(cp))
            except (OSError, ValueError):
                continue
            if not isinstance(c, dict) or c.get("kind") != "pc" or not any(x in moved for x in (c.get("iso") or [])):
                continue
            c["iso"] = [moved.get(x, x) for x in c["iso"]]
            for k in ("disk_image",):
                if c.get(k) in moved:
                    c[k] = moved[c[k]]
            mode = os.stat(cp).st_mode & 0o7777
            with open(cp + ".tmp", "w") as fo:
                json.dump(c, fo, indent=1, ensure_ascii=False)
            os.chmod(cp + ".tmp", mode)
            os.replace(cp + ".tmp", cp)
        save_move(state="cleanup")
        left = []
        for p in srcs:                                # staré knihovny pryč (jen dataset <pool>/ISO, nic jiného)
            ok = False
            for _ in range(6):
                if subprocess.run(["zfs", "destroy", "-r", f"{p}/ISO"], capture_output=True).returncode == 0:
                    ok = True
                    break
                time.sleep(5)
            if not ok:
                left.append(f"{p}/ISO")
        save_move(state="done", count=len(files), left=left,
                  msg=("staré složky " + ", ".join(left) + " se nepodařilo smazat (někdo je má otevřené) – smaž je ve Složkách") if left else "")
        return 0
    except Exception as e:
        save_move(state="error", msg=why(e)[:300])
        return 1


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) >= 3 and a[0] == "move":
        sys.exit(move(a[1], a[2:]))
    if len(a) >= 3 and a[0] == "fetch":
        sys.exit(fetch(a[1], a[2], a[3] if len(a) > 3 else ""))
    print("použití: isolib.py fetch <url> <cíl> [sha256]", file=sys.stderr)
    sys.exit(2)
