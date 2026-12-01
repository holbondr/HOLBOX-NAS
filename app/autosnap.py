#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""MiniNAS – automatické snapshoty (spouští mininas-autosnap.timer každou hodinu).

Pravidla v /etc/mininas/snapshots.json: {"tank/Data": {"hourly": 24, "daily": 14}}
hodinovy_<čas> každou hodinu, denni_<čas> jednou za den (první běh po půlnoci),
starší než „ponechat“ se mažou. Ruční snapshoty (rucni_*) se nemažou nikdy.
"""
import json
import subprocess
from datetime import datetime

FMT = "%Y-%m-%d_%H-%M-%S"


def zfs(*a):
    return subprocess.run(["zfs", *a], capture_output=True, text=True, check=True).stdout


try:
    policies = json.load(open("/etc/mininas/snapshots.json"))
except (OSError, ValueError):
    policies = {}
if not isinstance(policies, dict):                # soubor zapisuje web – poškozený obsah nesmí zastavit snapshoty
    policies = {}

existing = set(zfs("list", "-H", "-o", "name", "-t", "filesystem").split())
now = datetime.now()
for ds, pol in policies.items():
    if ds not in existing or not isinstance(pol, dict):
        continue
    try:
        plan = (("hodinovy", int(pol.get("hourly", 0))), ("denni", int(pol.get("daily", 0))))
    except (TypeError, ValueError):
        continue
    try:
        snaps = [l.split("@", 1)[1] for l in zfs("list", "-H", "-o", "name", "-t", "snapshot", "-s", "creation", ds).split()]
    except subprocess.CalledProcessError as e:
        print(f"{ds}: {e.stderr.strip()}"); continue
    for typ, keep in plan:
        mine = [s for s in snaps if s.startswith(typ + "_")]
        if keep <= 0:
            continue
        today = now.strftime("%Y-%m-%d")
        if typ == "hodinovy" or not any(s.startswith(f"denni_{today}") for s in mine):
            name = f"{typ}_{now.strftime(FMT)}"
            try:
                zfs("snapshot", f"{ds}@{name}")
                mine.append(name)
                print(f"vytvořen {ds}@{name}")
            except subprocess.CalledProcessError as e:
                print(f"{ds}@{name}: {e.stderr.strip()}")
        for old in mine[:-keep]:
            try:
                zfs("destroy", f"{ds}@{old}")        # snapshot držený (hold / otevřený přes .zfs) nesmí zastavit ostatní
                print(f"smazán {ds}@{old}")
            except subprocess.CalledProcessError as e:
                print(f"{ds}@{old}: {e.stderr.strip()}")

# Koš ve sdílených složkách: jednou za hodinu smazat, co je v koši déle než nastavený počet dní (výchozí 30)
try:
    subprocess.run(["/usr/bin/python3", "/opt/mininas/helper.py", "trash-purge"], capture_output=True, timeout=1800)
except subprocess.SubprocessError as e:
    print("koš:", e)
