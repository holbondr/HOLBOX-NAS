#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Sestaví ukázku Holboxu pro web: web/demo/ = rozhraní z aktuálních zdrojů (app/static) + nahraná data
(web-tools/demo-data/<jazyk>.json z rec_demo.py) + web-tools/demo.js místo serveru.

Spouští se při každém vydání (web-tools/deploy_web.sh), takže ukázka má vždy rozhraní poslední verze.
Data se nahrávají znovu jen, když je potřeba (rec_demo.py – nové stránky / jiná data).
Použití: web-tools/make_demo.py
"""
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "app", "static")
DST = os.path.join(ROOT, "web", "demo")
DATA = os.path.join(HERE, "demo-data")

NOISE = re.compile(r"predvydani|predtest|uiscan|sweep|recdemo", re.I)   # stopy automatických testů na testovacím NASu



# Velikosti: testovací VM má datové disky 20 GiB – v ukázce se všechno místo na disku jednotně přepočítá na disky 1 TB
# (kapacity, obsazení, složky, soubory, snapshoty, zálohy), aby čísla seděla i mezi sebou; každý disk (i systémový) má 1 TB.
# Paměť a rychlosti zůstávají.
DISK = 21474836480
DISK_TB = 1e12
SCALE = DISK_TB / DISK
BYTE_KEYS = {"size", "used", "avail", "free", "alloc", "usable", "usable_used", "refer", "bytes", "cloud_bytes", "data",
             "snap", "thin_reserve", "written", "quota", "refquota", "logicalused", "usedbysnapshots", "usedsnap"}
SKIP_SUB = {"mem", "history", "env", "checks", "catalog", "load"}   # paměť RAM, grafy výkonu, virtuální stroj aplikací


def scale(ep, v, key=""):
    if ep.startswith(("/api/logs", "/api/audit", "/api/events", "/api/about", "/api/update", "/api/hlidac", "/api/me")):
        return v
    if isinstance(v, dict):
        if v.get("system") is True:                      # systémový disk: jen velikost 1 TB, obsah (oddíly…) beze změny
            return dict(v, size=int(DISK_TB)) if isinstance(v.get("size"), (int, float)) else v
        if str(v.get("path") or v.get("dev") or "").startswith("/dev/") and isinstance(v.get("size"), (int, float)):
            return dict({k: scale(ep, x, k) for k, x in v.items()}, size=int(DISK_TB))   # každý datový disk přesně 1 TB
        out = {}
        for k, x in v.items():
            if ep == "/api/pc" and k in ("vms", "iso"):     # virtuální počítače a ISO: skutečné velikosti (16GB disk, 71MB ISO)
                out[k] = x
            elif k in SKIP_SUB and ep != "/api/usage":
                out[k] = x
            elif ep == "/api/usage" and k == "history":
                out[k] = [dict(h, p={pl: [round(n * SCALE) for n in vals] for pl, vals in (h.get("p") or {}).items()})
                          if isinstance(h, dict) else h for h in x]                # {"p": {pool: [obsazeno, celkem]}, "t": …}
            elif k == "cloud_hist" and isinstance(x, list):
                out[k] = [[a, round(b * SCALE)] if isinstance(b, (int, float)) else [a, b] for a, b in x]
            else:
                out[k] = scale(ep, x, k)
        return out
    if isinstance(v, list):
        return [scale(ep, x, key) for x in v]
    if key in BYTE_KEYS and isinstance(v, (int, float)) and not isinstance(v, bool):
        return round(v * SCALE)
    return v


def tidy(d):
    """Úprava nahraných dat pro veřejnou ukázku: bez stop testů a přihlášení přes SSH, současné názvy."""
    def walk(v):
        if isinstance(v, dict):
            return {k: walk(x) for k, x in v.items()}
        if isinstance(v, list):
            return [walk(x) for x in v if not (isinstance(x, dict) and NOISE.search(json.dumps(x, ensure_ascii=False)))]
        if isinstance(v, str):
            v = v.replace("Archa NAS", "Holbox NAS").replace("archanas", "holbox").replace("archa-nas@", "holbox@")
            return re.sub(r"SHA256:[A-Za-z0-9+/=]{20,}", "SHA256:…", v)
        return v
    out = {}
    for k, v in d.items():
        if k.startswith("/api/logs") and isinstance(v, dict):
            v = dict(v, items=[x for x in v.get("items", []) if not str(x.get("id", "")).startswith("sshd")])
        out[k] = scale(k.split("?")[0], walk(v))
    cfg = out.get("/api/cfgpool")
    if isinstance(cfg, dict) and not cfg.get("items"):     # testovací NAS bez klíče → ukázkový stav záloh nastavení na poolu
        now = int((out.get("/api/me") or {}).get("now") or 0)
        ver = (out.get("/api/me") or {}).get("version") or ""
        items = [{"name": f"nastaveni_{i}.hbx", "pool": "pool1", "t": now - 3600 * (2 + 26 * i), "version": ver,
                  "hostname": "holbox", "same": True, "current": i == 0} for i in range(6)]
        out["/api/cfgpool"] = dict(cfg, key=True, last_t=items[0]["t"], saved=["pool1"], items=items)
    return out


def main():
    langs = {}
    for l in ("cs", "en"):
        p = os.path.join(DATA, f"{l}.json")
        if not os.path.exists(p):
            sys.exit(f"chybí {p} – nejdřív web-tools/rec_demo.py")
        langs[l] = tidy(json.load(open(p, encoding="utf-8")))
    ver = open(os.path.join(ROOT, "app", "VERSION")).read().strip()
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, os.path.join(DST, "static"))
    # absolutní cesty /static/… → relativní (ukázka běží v /demo/)
    for dp, _, fs in os.walk(os.path.join(DST, "static")):
        for f in fs:
            if f.endswith((".js", ".css")):
                p = os.path.join(dp, f)
                s = open(p, encoding="utf-8").read()
                n = s.replace('"/static/', '"static/').replace("'/static/", "'static/").replace("url(/static/", "url(static/")
                if n != s:
                    open(p, "w", encoding="utf-8").write(n)
    shutil.copy(os.path.join(HERE, "demo.js"), os.path.join(DST, "static", "demo.js"))
    for l in ("cs", "en"):                            # ukázkový servisní protokol (PDF z testovacího NASu, maskované adresy)
        f = os.path.join(DATA, f"ukazka-protokol-{l}.pdf")
        if os.path.exists(f):
            shutil.copy(f, os.path.join(DST, f"ukazka-protokol-{l}.pdf"))
    html = open(os.path.join(SRC, "index.html"), encoding="utf-8").read()
    html = html.replace('"/static/', '"static/')
    html = html.replace("<title>Holbox NAS</title>",
                        '<title>Holbox NAS – ukázka</title>\n<meta name="robots" content="noindex">\n'
                        '<style>#demoBadge{position:fixed;left:50%;transform:translateX(-50%);bottom:12px;white-space:nowrap;z-index:9999;padding:7px 12px;border-radius:99px;'
                        'background:#f59e0b;color:#1a1300;font:600 12px/1.2 system-ui,sans-serif;text-decoration:none;'
                        'box-shadow:0 6px 20px rgba(0,0,0,.35)}#demoBadge b{margin-right:6px;letter-spacing:.06em}</style>', 1)
    first = '<script src="static/i18n.js"></script>'
    assert first in html, "index.html: chybí i18n.js"
    html = html.replace(first, f'<script>window.HOLBOX_DEMO_VER="{ver}"</script>\n<script src="static/demo.js"></script>\n' + first, 1)
    html = re.sub(r'(src|href)="static/([^"?]+)"', lambda m: f'{m.group(1)}="static/{m.group(2)}?v={ver}"', html)
    open(os.path.join(DST, "index.html"), "w", encoding="utf-8").write(html)
    for l, d in langs.items():
        if "/api/me" in d:
            d["/api/me"]["version"] = ver
        with open(os.path.join(DST, f"data-{l}.json"), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
    size = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(DST) for f in fs)
    print(f"ukázka sestavena: {DST} (verze {ver}, {size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
