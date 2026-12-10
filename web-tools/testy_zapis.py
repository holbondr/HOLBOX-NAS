#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Zapíše výsledek kontroly před vydáním (predvydani.sh) do web-tools/testy.json pro stránku holbox.cz/stav.
Ukládá jen verzi, datum, platformu (Proxmox/KVM, VMware ESXi, skutečný hardware) a počty prošlých kontrol – žádné adresy.
Použití: testy_zapis.py <verze> <systemd-detect-virt> "<výstup sweep_api>" "<výstup uiscan>"
"""
import json
import os
import re
import sys
from datetime import date

ver, virt, sweep, ui = (sys.argv[1:5] + ["", "", "", ""])[:4]
PLAT = {"kvm": "proxmox", "qemu": "proxmox", "vmware": "esxi", "none": "hw"}.get(virt.strip(), virt.strip() or "?")
m = re.search(r"sweep: (\d+) GET", sweep)
ui_n = sum(int(x) for x in re.findall(r"rozhraní (?:cs|en): (\d+) stránek prošlo", ui))
rec = {"ver": ver, "date": date.today().isoformat(), "platform": PLAT, "api_pages": int(m.group(1)) if m else 0,
       "write_test": "zápis:" in sweep and "OK" in sweep.split("zápis:")[-1][:200], "ui_pages": ui_n, "ok": True}
p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "testy.json")
data = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else []
data = [d for d in data if not (d["ver"] == ver and d["platform"] == PLAT)] + [rec]
json.dump(data[-200:], open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"testy.json: {ver} {PLAT} zapsáno")
