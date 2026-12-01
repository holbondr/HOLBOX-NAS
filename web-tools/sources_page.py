#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Vygeneruje web/zdroje.html (CZ) a web/en/sources.html (EN) podle obsahu web/zdroje/ (volá make_sources.sh)."""
import html
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web")
VER = sys.argv[1]
ISOV = sys.argv[2] if len(sys.argv) > 2 else VER
Z = os.path.join(ROOT, "zdroje")
sums = dict(reversed(l.split(None, 1)) for l in open(os.path.join(Z, "SHA256SUMS")).read().split("\n") if l.strip())
sums = {k.strip(): v for k, v in sums.items()}
files = sorted(os.listdir(Z), key=lambda f: (not f.startswith(("holbox-nas", "archa-nas")), f))

DESC = {
    "cs": [(r"^(?:holbox|archa)-nas-.*-zdroje\.tar\.gz$", "Zdrojové kódy Holbox NAS – webová správa, pomocník, balíčkování, instalační ISO, serverová část"),
           (r"^user-setup_.*\.(dsc|tar\.xz)$", "Debian user-setup – původní zdroj (upravený balíček na ISO)"),
           (r"^shim-signed_.*\.(dsc|tar\.xz)$", "Debian shim-signed – původní zdroj (upravený balíček na ISO)"),
           (r"^udeb_root_text\.py$", "Úprava user-setup: text otázky na heslo roota"),
           (r"^deb_shim_quiet\.py$", "Úprava shim-signed-common: bez dotazu na vypnutí Secure Bootu"),
           (r"^UPRAVY-DEBIAN\.txt$", "Popis úprav balíčků Debianu"),
           (r"^balicky-na-iso-.*\.txt$", "Seznam všech balíčků na ISO s verzemi"),
           (r"^SHA256SUMS$", "Kontrolní součty všech souborů")],
    "en": [(r"^(?:holbox|archa)-nas-.*-zdroje\.tar\.gz$", "Holbox NAS source code – web administration, helper, packaging, installation ISO, server part"),
           (r"^user-setup_.*\.(dsc|tar\.xz)$", "Debian user-setup – original source (modified package on the ISO)"),
           (r"^shim-signed_.*\.(dsc|tar\.xz)$", "Debian shim-signed – original source (modified package on the ISO)"),
           (r"^udeb_root_text\.py$", "user-setup change: root password prompt text"),
           (r"^deb_shim_quiet\.py$", "shim-signed-common change: no prompt to disable Secure Boot"),
           (r"^UPRAVY-DEBIAN\.txt$", "Description of the Debian package changes (Czech)"),
           (r"^balicky-na-iso-.*\.txt$", "List of all packages on the ISO with versions"),
           (r"^SHA256SUMS$", "Checksums of all files")],
}


def size(n):
    return f"{n / 1024 / 1024:.1f} MB" if n > 1024 * 1024 else f"{max(1, round(n / 1024))} kB"


def rows(lang, prefix):
    out = []
    for f in files:
        d = next((t for rx, t in DESC[lang] if re.match(rx, f)), "")
        h = sums.get(f, "")
        out.append(f'<tr><td><a href="{prefix}zdroje/{html.escape(f)}">{html.escape(f)}</a><div class="h">{h[:16]}…</div></td>'
                   f'<td>{html.escape(d)}</td><td>{size(os.path.getsize(os.path.join(Z, f)))}</td></tr>')
    return "\n".join(out)


def build(src_page, out, lang, prefix, title, body):
    s = open(os.path.join(ROOT, src_page)).read()
    head = s[:s.index("<main")]
    foot = s[s.index("</main>"):]
    head = re.sub(r"<title>.*?</title>", f"<title>{title}</title>", head)
    head = head.replace(".legal td:first-child { color: var(--text); font-weight: 600; width: 34%; }",
                        ".legal td:first-child { color: var(--text); font-weight: 600; width: 40%; word-break: break-all; }\n"
                        ".legal td .h { font-family: ui-monospace, monospace; font-size: 12px; color: var(--muted); font-weight: 400; }")
    head = re.sub(r'<link rel="alternate"[^>]*>', '<link rel="alternate" hreflang="%s" href="%s">' %
                  (("en", "en/sources.html") if lang == "cs" else ("cs", "../zdroje.html")), head)
    head = head.replace('href="en/privacy.html" hreflang="en"', 'href="en/sources.html" hreflang="en"') \
               .replace('href="../soukromi.html" hreflang="cs"', 'href="../zdroje.html" hreflang="cs"')
    open(os.path.join(ROOT, out), "w").write(head + '<main class="wrap legal">\n' + body + "\n" + foot)


CS = f"""<h1>Zdrojové kódy</h1>
<p class="upd">Holbox NAS Home {VER} · instalační ISO {ISOV}</p>
<div class="sum"><ul>
  <li>Holbox NAS je svobodný software pod licencí <b>GNU GPL verze 3 nebo novější</b>.</li>
  <li>Instalační ISO obsahuje Debian 13. Dva jeho balíčky jsou upravené – jejich původní zdroje i úpravy najdete níže.</li>
  <li>Ostatní balíčky Debianu jsou beze změny; jejich zdroje jsou podle názvu a verze ze seznamu na <a href="https://snapshot.debian.org/">snapshot.debian.org</a>.</li>
</ul></div>
<h2>Soubory k verzi {VER}</h2>
<table>
{rows("cs", "")}
</table>
<p>Zdroje ke starším vydaným ISO poskytneme na požádání na <a href="mailto:prodaco.servis@gmail.com">prodaco.servis@gmail.com</a> (nejméně 3 roky od vydání).</p>
<p><a href="./">← Zpět na hlavní stránku</a></p>"""

EN = f"""<h1>Source code</h1>
<p class="upd">Holbox NAS Home {VER} · installation ISO {ISOV}</p>
<div class="sum"><ul>
  <li>Holbox NAS is free software under the <b>GNU GPL version 3 or later</b>.</li>
  <li>The installation ISO contains Debian 13. Two of its packages are modified – their original sources and the changes are below.</li>
  <li>All other Debian packages are unmodified; their sources are available by name and version from the list on <a href="https://snapshot.debian.org/">snapshot.debian.org</a>.</li>
</ul></div>
<h2>Files for version {VER}</h2>
<table>
{rows("en", "../")}
</table>
<p>Sources for older released ISOs are available on request at <a href="mailto:prodaco.servis@gmail.com">prodaco.servis@gmail.com</a> (for at least 3 years after release).</p>
<p><a href="./">← Back to the main page</a></p>"""

build("soukromi.html", "zdroje.html", "cs", "", "Zdrojové kódy – Holbox NAS Home", CS)
build("en/privacy.html", "en/sources.html", "en", "../", "Source code – Holbox NAS Home", EN)
print("stránky zdrojů vygenerovány")
