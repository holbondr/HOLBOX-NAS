#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
# Kontrola před vydáním na testovacím NASu (VM archa-test):
#   1. nainstaluje sestavený balíček (apt install ./deb),
#   2. updguard.py check – stejná kontrola, jakou NAS dělá sám po aktualizaci,
#   3. sweep_api.py – všechny GET stránky správy jako webový uživatel archa (přes pomocníka),
#   4. uiscan.py – všechny stránky v headless Chrome česky i anglicky (chyby JavaScriptu, HTTP, české zbytky v EN).
#   5. uzivtest.py – uživatelský test: účty, šifrování, odkazy, koš, snapshoty, FTP, iSCSI, zálohy, obnova nastavení, 2FA
#      (jen na ARCHA_TEST_HOST).
# Použití: web-tools/predvydani.sh [root@adresa-testovaciho-NASu] [cesta k .deb]
# Adresa: 1. parametr, jinak ARCHA_TEST_HOST z ~/.config/archa-build.env. Bez .deb = poslední v dist/.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
[ -f ~/.config/archa-build.env ] && . ~/.config/archa-build.env
HOST=${1:-${ARCHA_TEST_HOST:-}}
[ -n "$HOST" ] || { echo "chybí adresa testovacího NASu (parametr nebo ARCHA_TEST_HOST)"; exit 2; }
VER=$(tr -d '[:space:]' < "$ROOT/app/VERSION")
DEB=${2:-$ROOT/dist/archa-nas_${VER}_all.deb}
[ -f "$DEB" ] || { echo "chybí $DEB – nejdřív packaging/build_deb.sh"; exit 2; }
SSH="ssh -o ConnectTimeout=10 -o BatchMode=yes"
echo "== $HOST: instalace $(basename "$DEB")"
scp -q "$DEB" "$ROOT/web-tools/sweep_api.py" "$HOST:/tmp/"
$SSH "$HOST" "DEBIAN_FRONTEND=noninteractive apt-get install -y -q --reinstall --allow-downgrades /tmp/$(basename "$DEB") >/tmp/predvydani-apt.log 2>&1 || { tail -20 /tmp/predvydani-apt.log; exit 1; }
  v=\$(dpkg-query -W -f='\${Version}' archa-nas); echo \"nainstalováno: \$v\"; [ \"\$v\" = '$VER' ]"
echo "== updguard check"
$SSH "$HOST" "python3 /opt/mininas/updguard.py check"
echo "== stránky správy jako webový uživatel"
SW=$($SSH "$HOST" "python3 /tmp/sweep_api.py" | tee /dev/stderr)
echo "== rozhraní v prohlížeči (chyby JS, HTTP, české zbytky v EN)"
scp -q "$ROOT/web-tools/mkcookie.py" "$HOST:/tmp/"
CK=$(mktemp); trap 'rm -f "$CK"' EXIT
$SSH "$HOST" "python3 /tmp/mkcookie.py" > "$CK"
UI=$(python3 "$ROOT/web-tools/uiscan.py" "${HOST#*@}" "$CK" | tee /dev/stderr)
if [ "$HOST" = "${ARCHA_TEST_HOST:-}" ]; then
    echo "== uživatelský test"
    python3 "$ROOT/web-tools/uzivtest.py" | grep -v '^  ✓'
fi
# výsledek pro veřejnou stránku holbox.cz/stav (web-tools/testy.json – jen verze, datum, platforma a počty, žádné adresy)
PLAT=$($SSH "$HOST" "systemd-detect-virt 2>/dev/null || echo none")
python3 "$ROOT/web-tools/testy_zapis.py" "$VER" "$PLAT" "$SW" "$UI"
echo "== hotovo: $VER na $HOST prošla"
