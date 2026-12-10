#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Sestaví stránku Návod (web/navod.html, web/en/guide.html) z obsahu web-tools/navod_cs.html / navod_en.html.
Styl, hlavička a patička se berou z web/index.html (en/index.html), aby stránky vypadaly stejně.
Spouští ho deploy_web.sh; ručně: python3 web-tools/make_navod.py"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOC_CSS = """
/* návod */
.doc-hero { padding: 56px 0 28px; background: radial-gradient(900px 380px at 50% -80px, rgba(59,130,246,.22), transparent 70%); }
.doc-hero .kicker { color: var(--accent2); font-weight: 700; letter-spacing: .14em; text-transform: uppercase; font-size: 13px; }
.doc-hero h1 { font-size: clamp(30px, 4.4vw, 46px); margin: 6px 0 10px; letter-spacing: -.01em; }
.doc-hero p { color: var(--muted); max-width: 760px; margin: 0; font-size: 17px; }
.doc { display: grid; grid-template-columns: 220px minmax(0, 1fr); gap: 48px; padding-bottom: 72px; }
.doc main { max-width: 900px; min-width: 0; }
.toc { position: sticky; top: 84px; align-self: start; display: flex; flex-direction: column; gap: 2px; padding: 18px; border: 1px solid var(--line); border-radius: var(--radius); background: var(--panel); font-size: 14.5px; }
.toc b { margin-bottom: 6px; } .toc a { color: var(--muted); padding: 4px 0; } .toc a:hover { color: var(--text); }
@media (max-width: 900px) { .doc { grid-template-columns: 1fr; gap: 20px; } .toc { position: static; flex-direction: row; flex-wrap: wrap; gap: 6px 14px; } .toc b { width: 100%; margin: 0; } }
.doc h2 { font-size: 26px; margin: 44px 0 12px; scroll-margin-top: 84px; letter-spacing: -.01em; } .doc main > h2:first-child { margin-top: 8px; }
.doc p, .doc li { color: var(--muted); } .doc b, .doc i { color: var(--text); } .doc i { font-style: normal; font-weight: 600; }
.doc ol, .doc ul { padding-left: 22px; } .doc li { margin: 6px 0; }
.doc code { background: var(--panel2); padding: 1px 6px; border-radius: 6px; font-size: 14px; color: var(--text); word-break: break-word; }
.doc pre { background: var(--panel2); border: 1px solid var(--line); border-radius: 12px; padding: 14px 16px; overflow-x: auto; font-size: 14px; color: var(--text); }
.doc .small { font-size: 14.5px; }
.grid2, .grid3 { display: grid; gap: 14px; margin: 14px 0; } .grid2 { grid-template-columns: 1fr 1fr; } .grid3 { grid-template-columns: repeat(3, 1fr); }
@media (max-width: 760px) { .grid2, .grid3 { grid-template-columns: 1fr; } }
.card { padding: 18px 20px; border-radius: var(--radius); background: var(--panel); border: 1px solid var(--line); }
.card h3 { margin: 0 0 6px; font-size: 17px; } .card p { margin: 0 0 6px; } .card ol, .card ul { margin: 0; padding-left: 20px; }
.warnbox { padding: 14px 18px; border-radius: var(--radius); background: var(--panel); border: 1px solid rgba(245,158,11,.55); }
.faq details { border: 1px solid var(--line); border-radius: 12px; background: var(--panel); margin: 8px 0; }
.faq summary { cursor: pointer; padding: 12px 16px; font-weight: 600; color: var(--text); list-style: none; }
.faq summary::-webkit-details-marker { display: none; }
.faq summary::after { content: "+"; float: right; color: var(--muted); font-weight: 400; } .faq details[open] summary::after { content: "–"; }
.faq details p { margin: 0; padding: 0 16px 14px; }
.nav nav a.on { color: var(--text); font-weight: 600; }
"""


def build(src_index, content, out, title, desc, lang_href, page_name, guide_label):
    s = open(src_index, encoding="utf-8").read()
    head = s[:s.index("</style>")] + DOC_CSS + "</style>\n</head>\n<body>\n"
    head = re.sub(r"<title>.*?</title>", f"<title>{title}</title>", head)
    head = re.sub(r'<meta name="description" content="[^"]*">', f'<meta name="description" content="{desc}">', head)
    head = re.sub(r'<link rel="alternate" hreflang="(\w+)" href="[^"]*">', lambda m: f'<link rel="alternate" hreflang="{m.group(1)}" href="{lang_href}">', head)
    hdr = s[s.index("<header>"):s.index("</header>") + len("</header>")]
    hdr = hdr.replace('class="brand" href="#"', 'class="brand" href="./"')
    hdr = re.sub(r'href="#([a-z]+)"', r'href="./#\1"', hdr)
    hdr = hdr.replace(f'<a href="{page_name}">', f'<a class="on" href="{page_name}">')
    hdr = re.sub(r'(<a class="lang" href=")[^"]*(")', lambda m: m.group(1) + lang_href + m.group(2), hdr)
    foot = s[s.index("<footer>"):s.index("</footer>") + len("</footer>")]
    foot = re.sub(r'href="#([a-z]+)"', r'href="./#\1"', foot)
    counter = re.search(r"<script>/\* anonymní počítadlo.*?</script>", s, re.S)
    js = ('<script>/* světlý/tmavý režim – jako na hlavní stránce (platí do dalšího načtení) */\n'
          'document.getElementById("theme").onclick=function(){var r=document.documentElement,'
          'd=r.dataset.theme?r.dataset.theme==="dark":!matchMedia("(prefers-color-scheme: light)").matches;r.dataset.theme=d?"light":"dark"};</script>\n'
          + (counter.group(0) + "\n" if counter else ""))
    body = open(content, encoding="utf-8").read()
    open(out, "w", encoding="utf-8").write(head + hdr + "\n\n" + body + "\n" + foot + "\n" + js + "</body>\n</html>\n")


if __name__ == "__main__":
    build(f"{ROOT}/web/index.html", f"{ROOT}/web-tools/navod_cs.html", f"{ROOT}/web/navod.html", "Návod – Holbox NAS",
          "Návod k Holbox NAS: připojení ke složkám, zálohy, výměna disku, aktualizace, co dělat při poruše, časté otázky.",
          "en/guide.html", "navod.html", "Návod")
    build(f"{ROOT}/web/en/index.html", f"{ROOT}/web-tools/navod_en.html", f"{ROOT}/web/en/guide.html", "Guide – Holbox NAS",
          "Holbox NAS guide: connecting to folders, backups, replacing a disk, updates, what to do when something breaks, FAQ.",
          "../navod.html", "guide.html", "Guide")
    print("návod: web/navod.html, web/en/guide.html")
