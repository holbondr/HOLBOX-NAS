#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Tyrkysový vzhled: z app/static/app.css vygeneruje app/static/teal.css.

Každé pravidlo, které obsahuje modrou barvu vzhledu, se zkopíruje s omezením na :root[data-accent="teal"]
a modré hodnoty se nahradí tyrkysovými. Spouští se při sestavení balíčku (build_deb.sh), takže tyrkysová
varianta vždy odpovídá aktuálnímu app.css. Použití: make_teal_css.py <app.css> <teal.css>
"""
import re
import sys

SRC, DST = sys.argv[1:3]
SCOPE = ':root[data-accent="teal"]'
COLORS = [("#3b82f6", "#14b8a6"), ("#60a5fa", "#2dd4bf"), ("#2563eb", "#0d9488"), ("#1d4ed8", "#0f766e"),
          ("#1e40af", "#115e59"), ("#93c5fd", "#99f6e4"), ("#38bdf8", "#5eead4"), ("#1e3a8a", "#134e4a"),
          ("59,130,246", "20,184,166"), ("59, 130, 246", "20, 184, 166"), ("96,165,250", "45,212,191"),
          ("96, 165, 250", "45, 212, 191"), ("37,99,235", "13,148,136"), ("37, 99, 235", "13, 148, 136"),
          # tmavé pozadí do tyrkysového odstínu, ať je změna vzhledu na první pohled vidět (jen tmavý režim)
          ("#0f1420", "#0a1716"), ("#171e2d", "#102321"), ("#1e2739", "#152d2a"), ("#2a3550", "#1f4440")]
BLUE = re.compile("|".join(re.escape(a) for a, _ in COLORS), re.I)


def teal(v):
    for a, b in COLORS:
        v = re.sub(re.escape(a), b, v, flags=re.I)
    return v


def scope(sel):
    out = []
    for s in sel.split(","):
        s = s.strip()
        if not s:
            continue
        if s.startswith(":root"):
            out.append(SCOPE + s[len(":root"):])
        elif s == "html":
            out.append(SCOPE)
        elif s.startswith("html "):
            out.append(SCOPE + s[4:])
        else:
            out.append(f"{SCOPE} {s}")
    return ", ".join(out)


def rules(css):
    """Rozdělí CSS na (prelude, tělo) včetně vnořených bloků @media (bez komentářů)."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    i, n = 0, len(css)
    while i < n:
        j = css.find("{", i)
        if j < 0:
            break
        prelude = css[i:j].strip()
        depth, k = 1, j + 1
        while k < n and depth:
            depth += {"{": 1, "}": -1}.get(css[k], 0)
            k += 1
        yield prelude, css[j + 1:k - 1]
        i = k


def convert(css):
    out = []
    for prelude, body in rules(css):
        if prelude.startswith("@media") or prelude.startswith("@supports"):
            inner = convert(body)
            if inner:
                out.append(f"{prelude} {{\n{inner}\n}}")
        elif prelude.startswith("@"):
            continue                                   # @keyframes, @font-face… beze změny barev vzhledu
        elif BLUE.search(body):
            decls = [d.strip() for d in body.split(";") if d.strip() and BLUE.search(d)]
            out.append(f"{scope(prelude)} {{ {'; '.join(teal(d) for d in decls)}; }}")
    return "\n".join(out)


css = open(SRC, encoding="utf-8").read()
res = convert(css)
open(DST, "w", encoding="utf-8").write("/* Vygenerováno z app.css (packaging/make_teal_css.py) – neupravovat ručně */\n" + res + "\n")
print(f"teal.css: {res.count('{')} pravidel")
