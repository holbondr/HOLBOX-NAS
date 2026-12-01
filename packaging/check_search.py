#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Kontrola před sestavením: rejstřík vyhledávání (static/js/11-hledani.js, SEARCH_IX) odpovídá webu.
- každá stránka z bočního menu (index.html data-page) má v rejstříku aspoň jednu položku,
- každá stránka v rejstříku existuje (pages.<název> v js/*.js),
- každé tlačítko z voleb click: / sel: (#id nebo [data-…]) se v kódu webu vyskytuje,
- každá funkce z voleb fn: v kódu webu existuje.
Nová stránka bez položky v rejstříku = balík se nesestaví."""
import re, sys, pathlib
st = pathlib.Path(sys.argv[1]) / "static"
js = "\n".join(p.read_text(encoding="utf-8") for p in sorted((st / "js").glob("*.js")))
html = (st / "index.html").read_text(encoding="utf-8")
ix = (st / "js" / "11-hledani.js").read_text(encoding="utf-8")
ix = ix[ix.index("const SEARCH_IX"):ix.index("\n];", ix.index("const SEARCH_IX"))]
rows = re.findall(r'^\s*\["[^"]+", "[^"]+", "([a-z]*)", \{(.*)\}\],\s*$', ix, re.M)
err = []
if len(rows) != len(re.findall(r'^\s*\["', ix, re.M)):
    err.append("některý řádek rejstříku nemá tvar [\"cs\", \"en\", \"stránka\", { … }],")
side = set(re.findall(r'data-page="([a-z]+)"', html))
pages = set(re.findall(r'^pages\.([a-z]+) =', js, re.M))
used = {p for p, _ in rows if p}
for p in sorted(side - used):
    err.append(f"stránka z menu „{p}“ chybí v rejstříku vyhledávání (SEARCH_IX)")
for p in sorted(used - pages):
    err.append(f"rejstřík vede na neexistující stránku „{p}“")
for _, opts in rows:
    for key in ("click", "sel"):
        m = re.search(key + r': "([^"]+)"', opts)
        if not m:
            continue
        s = m.group(1)
        mid = re.match(r"#([\w-]+)$", s)
        mdata = re.match(r"\[data-([\w-]+)(?:=([\w-]+))?\]$", s)
        mcls = re.match(r"\.([\w-]+)$", s)
        ok = (mid and (f'id="{mid.group(1)}"' in js + html)) or \
             (mdata and f"data-{mdata.group(1)}" in js + html and (not mdata.group(2) or mdata.group(2) in js)) or \
             (mcls and mcls.group(1) in html)
        if not ok:
            err.append(f"rejstřík: prvek {s} ({key}) se ve webu nenašel")
    m = re.search(r'fn: "([^"]+)"', opts)
    if m and not re.search(r"^(async )?function " + re.escape(m.group(1)) + r"\(", js, re.M):
        err.append(f"rejstřík: funkce {m.group(1)} neexistuje")
if err:
    print("CHYBA – vyhledávání:\n  " + "\n  ".join(err), file=sys.stderr)
    sys.exit(1)
print(f"vyhledávání: {len(rows)} položek, všech {len(side)} stránek z menu pokryto")
