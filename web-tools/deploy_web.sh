#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
# Nahraje MININAS/web/ na holbox.cz – Cloudflare Pages (projekt holbox-web).
# Odkazy na obrázky dostanou ?v=<čas> (__V__ v HTML) – Cloudflare drží obrázky v mezipaměti, nová verze se tak projeví hned.
# Token: ~/.config/holbox-cf-pages.env (viz web-tools/cf_pages.py). ISO ani repo se tím nezveřejňují.
# Použití: web-tools/deploy_web.sh
set -euo pipefail
SITE=${SITE:-holbox.cz}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
# ukázka holbox.cz/demo/ = rozhraní aktuální verze + nahraná data (web-tools/make_demo.py, data z rec_demo.py)
python3 "$ROOT/web-tools/make_demo.py"
# stránka Návod (navod.html, en/guide.html) – obsah web-tools/navod_cs.html / navod_en.html, vzhled z index.html
python3 "$ROOT/web-tools/make_navod.py"
# stránka Stav projektu (stav.html, en/status.html) – verze, testy z web-tools/testy.json, bezpečnost z web-tools/bezpecnost.json
python3 "$ROOT/web-tools/make_stav.py"
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
cp -a "$ROOT/web/." "$TMP/"
V=$(date +%Y%m%d%H%M%S)
find "$TMP" -name '*.html' -exec sed -i "s/__V__/$V/g" {} +
python3 "$ROOT/web-tools/cf_pages.py" deploy "$TMP"
for i in $(seq 1 40); do                                   # nové nasazení je venku obvykle do 1–2 minut
    curl -s https://$SITE/ | grep -q "v=$V" && break
    sleep 5
done
curl -s -o /dev/null -w "$SITE: %{http_code}\n" https://$SITE/
curl -s https://$SITE/ | grep -q "v=$V" && echo "nová verze je venku" || echo "POZOR: doména zatím ukazuje starší verzi (mezipaměť) – zkontroluj za pár minut"
