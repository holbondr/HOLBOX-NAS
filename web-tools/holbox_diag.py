#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Stáhne diagnostiku přiloženou ke zprávě autorovi (💬) z holbox.cz – pro autora (ADMIN_TOKEN).
Použití: holbox_diag.py               → seznam vláken s diagnostikou
         holbox_diag.py <vlákno|id>    → text diagnostiky (nejnovější k vláknu, nebo podle čísla)
Klíč: HOLBOX_ADMIN_TOKEN v ~/.config/holbox-cf-pages.env."""
import json, os, sys, time, urllib.request

def token():
    for ln in open(os.path.expanduser("~/.config/holbox-cf-pages.env")):
        if ln.startswith("HOLBOX_ADMIN_TOKEN="):
            return ln.split("=", 1)[1].strip().strip('"')
    sys.exit("chybí HOLBOX_ADMIN_TOKEN")

def get(path):
    r = urllib.request.Request("https://holbox.cz/api/admin/" + path, headers={"Authorization": "Bearer " + token(), "User-Agent": "holbox-tool"})
    with urllib.request.urlopen(r, timeout=30) as f:
        return f.read().decode()

th = json.loads(get("threads"))["threads"]
arg = sys.argv[1] if len(sys.argv) > 1 else ""
if not arg:
    for t in th:
        for d in t.get("diag") or []:
            first = (t["messages"][0]["text"] if t["messages"] else "")[:70].replace("\n", " ")
            print(f"{d['id']:>5}  vlákno {t['id']}  {time.strftime('%d.%m. %H:%M', time.localtime(d['t'] / 1000))}  {d['size'] // 1024} kB  „{first}“")
    sys.exit(0)
if arg.isdigit():
    print(get("diag?id=" + arg))
else:
    t = next((t for t in th if t["id"] == arg), None)
    if not t or not t.get("diag"):
        sys.exit("vlákno nemá diagnostiku")
    print(get(f"diag?id={t['diag'][-1]['id']}"))
