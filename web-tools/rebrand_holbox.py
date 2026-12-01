#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Přejmenování viditelného názvu Archa → Holbox (česky se skloňováním, anglicky) v zadaných souborech.

Interní názvy zůstávají (hlavičky X-Archa-*, User-Agent ArchaNAS/, složka záloh Archa-zaloha, balíček archa-nas,
cesty, příkazy, proměnné ARCHA_*). Použití: rebrand_holbox.py [--apply] <soubor|složka>...  (bez --apply jen ukáže změny)
"""
import os
import re
import sys

APPLY = "--apply" in sys.argv
PATHS = [a for a in sys.argv[1:] if a != "--apply"]
EXT = (".py", ".js", ".html", ".json", ".sh", ".css", ".service", ".conf", ".txt", ".md", ".cfg", ".preseed", ".postinst", ".script", "")
SKIP_DIRS = {"__pycache__", ".git", "navrhy-loga-holbox-2026-11-13", "navrhy-loga-2026-11-04"}

PROTECT = ["X-Archa-Factory", "X-Archa-Health", "ArchaNAS/", "ArchaNAS", "Archa-zaloha", "ARCHA-ZALOHA_KEEP"]

# Pořadí: nejdřív delší spojení (shoda přídavných jmen a sloves s mužským rodem), pak samotná slova.
PHRASES = [
    ("jiné Archy ukládají", "jiné Holboxy ukládají"), ("spárované Archy +", "spárované Holboxy +"),
    ("Archy, které", "Holboxy, které"), ("Archa odmítla", "Holbox odmítl"),
    ("jinou Archou", "jiným Holboxem"), ("jinou Archu", "jiný Holbox"), ("druhou Archu", "druhý Holbox"),
    ("druhé Arše", "druhém Holboxu"), ("cílové Arše", "cílovém Holboxu"), ("přijímající Arše", "přijímajícím Holboxu"),
    ("spárované Arše", "spárovanému Holboxu"), ("spárovanou Archu", "spárovaný Holbox"), ("Spárovanou Archu", "Spárovaný Holbox"),
    ("for an Archa", "for a Holbox"), ("For an Archa", "For a Holbox"), ("an Archa", "a Holbox"), ("An Archa", "A Holbox"),
    ("jiné Archy", "jiného Holboxu"), ("druhé Archy", "druhého Holboxu"), ("této Archy", "tohoto Holboxu"),
    ("spárované Archy", "spárovaného Holboxu"), ("spárovaných Arch", "spárovaných Holboxů"), ("dvou Arch", "dvou Holboxů"),
    ("Spárovaná Archa", "Spárovaný Holbox"), ("spárovaná Archa", "spárovaný Holbox"), ("jiná Archa", "jiný Holbox"),
    ("druhá Archa", "druhý Holbox"), ("Tato Archa", "Tento Holbox"), ("tato Archa", "tento Holbox"),
    ("přijímající Archa", "přijímající Holbox"), ("Přijímající Archa", "Přijímající Holbox"),
    ("ARCHA<b>NAS</b>", "HOLBOX<b>NAS</b>"), ("ARCHA <i>NAS</i>", "HOLBOX <i>NAS</i>"), ("ARCHA <span", "HOLBOX <span"),
    ("ARCHA-ZALOHA", "HOLBOX-ZALOHA"),
]
WORDS = [("Archám", "Holboxům"), ("Archách", "Holboxech"), ("Archou", "Holboxem"), ("Archas", "Holboxes"),
         ("Archy", "Holboxu"), ("Archu", "Holbox"), ("Arše", "Holboxu"), ("Arch", "Holboxů"), ("Archa", "Holbox")]


def convert(s):
    keep = {}
    for i, p in enumerate(PROTECT):
        tok = f"\x00{i}\x00"
        if p in s:
            keep[tok] = p
            s = s.replace(p, tok)
    for a, b in PHRASES:
        s = s.replace(a, b)
    for a, b in WORDS:
        s = re.sub(rf"(?<![\w-]){a}(?![\w-])", b, s)     # celé slovo, ne část identifikátoru (archa-nas, ArchaNAS…)
    for tok, p in keep.items():
        s = s.replace(tok, p)
    return s


def files():
    for p in PATHS:
        if os.path.isfile(p):
            yield p
            continue
        for d, dirs, fs in os.walk(p):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
            for f in fs:
                if os.path.splitext(f)[1] in EXT:
                    yield os.path.join(d, f)


changed = 0
for f in files():
    try:
        s = open(f, encoding="utf-8").read()
    except (UnicodeDecodeError, OSError):
        continue
    n = convert(s)
    if n != s:
        changed += 1
        diff = sum(1 for a, b in zip(s.splitlines(), n.splitlines()) if a != b)
        print(f"{f}: {diff} řádků")
        if APPLY:
            open(f, "w", encoding="utf-8").write(n)
print(("změněno" if APPLY else "změnilo by se"), changed, "souborů")
