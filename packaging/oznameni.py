#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS: oznámení od autora → repozitář (podepsané klíčem repozitáře) → https://repo.holbox.cz/oznameni.json

Běží NA LXC 108 (podpisový klíč nikdy neopouští server). Volá ho dlaždice Holbox v Node-RED přes SSH s omezeným
klíčem (authorized_keys: restrict,command="/usr/bin/python3 /root/oznameni.py") – příkaz se bere z SSH_ORIGINAL_COMMAND:
  stav                 → seznam oznámení (JSON)
  vydat                → ze vstupu JSON {"level": info|warn|bad, "cs", "en", "min", "max", "days"} → nové oznámení navrch
  schovat <id>|vse     → oznámení se přestane zobrazovat (zůstane v seznamu)
  smazat <id>|vse      → oznámení zmizí úplně (NASy ho odeberou i ze zvonečku) – oprava omylu
  s příponou „ test“ totéž ve zkušebním kanálu oznameni-test.json – čte ho jen NAS s "ann_test": true (VM 107).
Soubor drží nejvýš 10 oznámení (nejnovější první); NAS ukáže všechna aktivní, která uživatel ještě nepotvrdil.
Ručně: echo '{"cs":"…","en":"…"}' | python3 /root/oznameni.py vydat test
"""
import configparser
import json
import os
import re
import subprocess
import sys
import time

PUB = "/srv/repo/public"
KEY = "6FBD1A0AAB3E123A0A45CCE4AD4D088F4BDC9766"
LOG = "/root/oznameni-historie.jsonl"
VER = re.compile(r"^(\d+(\.\d+){0,3})?\Z")
ID = re.compile(r"^[A-Za-z0-9_-]{1,40}\Z")
MAX = 10
NAME = "oznameni"                                  # „oznameni-test“ ve zkušebním kanálu


def out(d, code=0):
    print(json.dumps(d, ensure_ascii=False))
    sys.exit(code)


def paths():
    return f"{PUB}/{NAME}.json", f"{PUB}/{NAME}.json.sig"


def items():
    try:
        d = json.load(open(paths()[0]))
    except (OSError, ValueError):
        return []
    if isinstance(d, dict) and isinstance(d.get("items"), list):
        return [x for x in d["items"] if isinstance(x, dict) and ID.match(str(x.get("id", "")))]
    if isinstance(d, dict) and d.get("id"):        # starší tvar (jedno oznámení)
        return [d]
    return []


def publish(lst, what):
    FILE, SIG = paths()
    data = {"v": 2, "t": int(time.time()), "items": lst[:MAX]}
    tmp = FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    p = subprocess.run(["gpg", "--batch", "--yes", "--local-user", KEY, "--detach-sign", "-o", SIG + ".tmp", tmp],
                       capture_output=True, text=True)
    if p.returncode:
        out({"ok": False, "error": "podpis selhal: " + p.stderr.strip()[-300:]}, 1)
    os.replace(tmp, FILE)
    os.replace(SIG + ".tmp", SIG)
    import boto3
    from botocore.config import Config
    cfg = configparser.ConfigParser()
    cfg.read("/root/.config/holbox-r2.ini")
    c = cfg["r2"]
    s3 = boto3.client("s3", endpoint_url=c["endpoint"], aws_access_key_id=c["access_key_id"],
                      aws_secret_access_key=c["secret_access_key"], region_name="auto",
                      config=Config(retries={"max_attempts": 6, "mode": "standard"},
                                    request_checksum_calculation="when_required",
                                    response_checksum_validation="when_required"))
    for path, key, typ in ((FILE, f"{NAME}.json", "application/json; charset=utf-8"),
                           (SIG, f"{NAME}.json.sig", "application/pgp-signature")):
        with open(path, "rb") as f:
            s3.put_object(Bucket=c["bucket"], Key=key, Body=f.read(), CacheControl="no-cache, max-age=0", ContentType=typ)
    with open(LOG, "a") as f:
        f.write(json.dumps({"t": int(time.time()), "kanal": NAME, "akce": what, "items": lst[:MAX]}, ensure_ascii=False) + "\n")
    out({"ok": True, "items": lst[:MAX]})


def main():
    global NAME
    a = (os.environ.get("SSH_ORIGINAL_COMMAND") or " ".join(sys.argv[1:])).split()
    if a and a[-1] == "test":
        a, NAME = a[:-1], "oznameni-test"
    cmd, arg = (a[0] if a else ""), (a[1] if len(a) > 1 else "")
    lst = items()
    if cmd == "stav":
        out({"ok": True, "items": lst})
    if cmd == "vydat":
        try:
            d = json.loads(sys.stdin.read(20000) or "{}")
        except ValueError:
            out({"ok": False, "error": "neplatný JSON"}, 1)
        cs, en = str(d.get("cs") or "").strip()[:1500], str(d.get("en") or "").strip()[:1500]
        if not (cs and en):
            out({"ok": False, "error": "oznámení potřebuje český i anglický text"}, 1)
        mn, mx = str(d.get("min") or "").strip(), str(d.get("max") or "").strip()
        if not (VER.match(mn) and VER.match(mx)):
            out({"ok": False, "error": "verze ve tvaru 1.52.15"}, 1)
        try:
            days = int(d.get("days") or 0)
        except (TypeError, ValueError):
            days = 0
        now = int(time.time())
        it = {"id": time.strftime("%Y%m%d-%H%M%S"), "active": True,
              "level": d.get("level") if d.get("level") in ("info", "warn", "bad") else "info",
              "cs": cs, "en": en, "min": mn, "max": mx, "t": now, "exp": now + days * 86400 if 0 < days <= 365 else 0}
        while any(x.get("id") == it["id"] for x in lst):
            time.sleep(1)
            it["id"] = time.strftime("%Y%m%d-%H%M%S")
        # nad 10: nejdřív pryč nejstarší neaktivní, pak nejstarší vůbec
        lst = [it] + lst
        while len(lst) > MAX:
            old = [x for x in lst[1:] if not x.get("active")]
            lst.remove(old[-1] if old else lst[-1])
        publish(lst, "vydat")
    if cmd in ("schovat", "smazat"):
        if not (arg == "vse" or ID.match(arg)):
            out({"ok": False, "error": "chybí id oznámení"}, 1)
        if arg != "vse" and not any(x.get("id") == arg for x in lst):
            out({"ok": False, "error": "takové oznámení v seznamu není"}, 1)
        if cmd == "smazat":
            lst = [] if arg == "vse" else [x for x in lst if x.get("id") != arg]
        else:
            for x in lst:
                if (arg == "vse" or x.get("id") == arg) and x.get("active"):
                    x["active"], x["hidden"] = False, int(time.time())
        publish(lst, f"{cmd} {arg}")
    out({"ok": False, "error": "neznámý příkaz (stav / vydat / schovat <id|vse> / smazat <id|vse>)"}, 1)


if __name__ == "__main__":
    main()
