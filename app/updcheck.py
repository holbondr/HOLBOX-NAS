#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – kontrola nových verzí každou hodinu (archa-nas-updcheck.timer): jen apt-get update, nic neinstaluje.
Stránka Aktualizace tak ukazuje čerstvý stav (Holbox NAS i Debian) a nová verze Holbox NAS přijde jednou do zvonečku."""
import json
import os
import re
import subprocess
import time

STATE = "/var/lib/archa-nas/updcheck.json"          # {"checked": čas poslední úspěšné kontroly, "notified": verze}
EVENTS_IN = "/var/lib/archa-nas/events-in.jsonl"
PKG = "archa-nas"
ENV = dict(os.environ, DEBIAN_FRONTEND="noninteractive", LC_ALL="C")


def load():
    try:
        return json.load(open(STATE))
    except (OSError, ValueError):
        return {}


def save(st):
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f)
    os.chmod(tmp, 0o644)
    os.replace(tmp, STATE)


def apt_update():
    """apt-get update; drží-li zámek jiný apt (denní kontrola, bezpečnostní aktualizace), počkat až 10 min.
    Jiná chyba (výpadek sítě, repozitář se právě aktualizuje → nesoulad podpisu a seznamu) → ještě 2 pokusy po minutě;
    když se nepovede ani to, hláška apt jde do logu (Logy systému → Aktualizace systému)."""
    end, tries = time.time() + 600, 0
    while True:
        try:
            p = subprocess.run(["apt-get", "-q", "update"], capture_output=True, text=True, env=ENV, timeout=900)
        except subprocess.TimeoutExpired:
            print("apt-get update nedoběhl do 15 minut – zkusím to při další kontrole", flush=True)
            return False
        if p.returncode == 0:
            if tries:
                print(f"apt-get update se povedl na {tries + 1}. pokus", flush=True)
            return True
        if "/var/lib/apt/lists/lock" in p.stderr and time.time() < end:
            time.sleep(15)
            continue
        tries += 1
        err = " | ".join(l.strip() for l in (p.stderr or p.stdout).splitlines() if l.strip().startswith(("E:", "W:", "Err"))) \
            or (p.stderr or p.stdout).strip()[-400:]
        print(f"apt-get update selhal (pokus {tries}/3, kód {p.returncode}): {err[:600]}", flush=True)
        if tries >= 3:
            return False
        time.sleep(60)


def main():
    if not apt_update():
        return 1
    st = load()
    st["checked"] = int(time.time())
    out = subprocess.run(["apt-cache", "policy", PKG], capture_output=True, text=True, env=ENV).stdout
    inst = re.search(r"Installed:\s*(\S+)", out)
    cand = re.search(r"Candidate:\s*(\S+)", out)
    inst, cand = (inst.group(1) if inst else None), (cand.group(1) if cand else None)
    if inst and cand and cand not in (inst, "(none)") and st.get("notified") != cand:
        try:
            with open(EVENTS_IN, "a") as f:
                f.write(json.dumps({"src": "update", "level": "info", "title": f"Je dostupná nová verze Holbox NAS {cand}",
                                    "text": "Nainstaluješ ji na stránce Aktualizace.", "t": int(time.time())},
                                   ensure_ascii=False) + "\n")
            st["notified"] = cand
        except OSError:
            pass
    save(st)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
