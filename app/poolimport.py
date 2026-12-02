#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – pojistka připojení poolů při startu (archa-nas-poolimport.service).

zfs-import-cache importuje pooly podle cest uložených v /etc/zfs/zpool.cache. Disk bez trvalého označení
(VMware bez disk.EnableUUID: žádné sériové číslo ani /dev/disk/by-id) je v mezipaměti jako /dev/sdX – a když se
po restartu jména disků prohodí, import selže a pool zůstane odpojený. Tady se pooly z mezipaměti, které se
nenaimportovaly, zkusí naimportovat znovu podle stálých názvů (by-id, by-path); ZFS si pak uloží tyto cesty
a příští start už projde normálně.
"""
import re
import subprocess

CACHE = "/etc/zfs/zpool.cache"
SKIP = ("rpool", "bpool")


def run(*a):
    p = subprocess.run(list(a), capture_output=True, text=True, timeout=300)
    return p.returncode, p.stdout, p.stderr


def main():
    rc, out, _ = run("zpool", "import", "-c", CACHE)          # jen výpis poolů z mezipaměti, nic neimportuje
    cached = re.findall(r"(?m)^\s*pool: (\S+)\s*$", out)
    rc, out, _ = run("zpool", "list", "-H", "-o", "name")
    have = set(out.split())
    for pool in cached:
        if pool in have or pool in SKIP:
            continue
        rc, _, err = run("zpool", "import", "-d", "/dev/disk/by-id", "-d", "/dev/disk/by-path", "-N", pool)
        print(f"pool {pool}: " + ("připojen podle stálých názvů disků" if rc == 0 else "nepodařilo se – " + err.strip()[-200:]), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
