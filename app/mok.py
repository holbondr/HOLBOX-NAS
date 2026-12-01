#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – Secure Boot a modul ZFS (klíč MOK).

DKMS podepisuje modul ZFS vlastním klíčem tohoto NASu (/var/lib/dkms/mok.key). Se zapnutým Secure Bootem
se modul načte, až když UEFI klíč zná – klíč se zapíše do seznamu MOK: Linux zápis jen připraví
(mokutil --import), potvrdit ho musí člověk u NASu na modré obrazovce MokManageru při dalším startu
(Enroll MOK → Continue → Yes → heslo → Reboot). Heslo je jednorázové a slouží jen k tomuto potvrzení.

Použití: mok.py state | import      (import jen jako root)
"""
import json
import os
import subprocess
import sys
import tempfile

MOK_PUB = "/var/lib/dkms/mok.pub"
MOK_PASSWORD = "holbox"         # jen pro potvrzení na obrazovce MokManageru (klávesnice tam je vždy anglická)
MOK_PW_FILE = "/var/lib/archa-nas/mok-password"   # heslo připraveného zápisu (žádost ze starší verze měla heslo „archa“)
SB_VAR = "/sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c"


def secure_boot():
    """Zapnutý UEFI Secure Boot (poslední bajt proměnné SecureBoot = 1)."""
    try:
        with open(SB_VAR, "rb") as f:
            return f.read()[-1:] == b"\x01"
    except OSError:
        return False


def _run(argv, timeout=60):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, str(e)


def state():
    """off = Secure Boot vypnutý; enrolled = klíč zapsaný; pending = zápis připravený, čeká na potvrzení
    při startu; missing = klíč v UEFI chybí; nokey = DKMS klíč neexistuje; unknown = nejde zjistit."""
    if not secure_boot():
        return "off"
    if not os.path.exists(MOK_PUB):
        return "nokey"
    rc, out = _run(["mokutil", "--test-key", MOK_PUB])
    low = out.lower()
    if "already enrolled" in low:
        return "enrolled"
    if "enrollment request" in low:
        return "pending"
    if "not enrolled" in low:
        return "missing"
    return "unknown"


def password():
    """Heslo, které MokManager chce u připraveného zápisu klíče (u nového zápisu MOK_PASSWORD)."""
    try:
        return open(MOK_PW_FILE).read().strip() or MOK_PASSWORD
    except OSError:
        return "archa" if state() == "pending" else MOK_PASSWORD   # zápis připravený verzí před přejmenováním


def no_timeout():
    """Modrá obrazovka MokManageru čeká na klávesu jen 10 s – kdo od NASu na chvíli odejde, propásne ji a ZFS
    nenaběhne. -1 = čekat, dokud člověk klávesu nestiskne (platí jen pro tuto obrazovku, start se jinak nezdrží)."""
    _run(["mokutil", "--timeout", "-1"])


def do_import():
    """Připraví zápis klíče DKMS do MOK (potvrzení při dalším startu). Vrací nový stav."""
    st = state()
    if st == "pending":
        no_timeout()
    if st in ("off", "enrolled", "pending"):
        return st
    if st == "nokey":
        raise RuntimeError("chybí podpisový klíč DKMS (/var/lib/dkms/mok.pub) – sestav modul ZFS znovu (Aktualizace → Jádro a ZFS)")
    rc, h = _run(["mokutil", f"--generate-hash={MOK_PASSWORD}"])
    try:
        with open(MOK_PW_FILE, "w") as f:
            f.write(MOK_PASSWORD + "\n")
    except OSError:
        pass
    if rc or not h.strip():
        raise RuntimeError(f"mokutil --generate-hash: {h.strip()[-300:]}")
    with tempfile.NamedTemporaryFile("w", delete=False) as f:
        f.write(h.strip() + "\n")
        hf = f.name
    try:
        rc, out = _run(["mokutil", "--import", MOK_PUB, "--hash-file", hf])
    finally:
        os.unlink(hf)
    st = state()
    if st != "pending":
        raise RuntimeError(f"zápis klíče se nepodařilo připravit: {out.strip()[-300:]}")
    no_timeout()
    return st


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["state"]:
        print(json.dumps({"state": state(), "password": password()}))
    elif a == ["import"]:
        try:
            print(json.dumps({"state": do_import()}))
        except RuntimeError as e:
            print(json.dumps({"error": str(e)}))
            sys.exit(1)
    else:
        print(__doc__)
        sys.exit(2)
