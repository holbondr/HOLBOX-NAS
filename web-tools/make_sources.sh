#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
# Zdrojové kódy k instalačnímu ISO (GPL): připraví web/zdroje/ pro aktuální verzi.
#  - holbox-nas-<verze>-zdroje.tar.gz – zdroje Holbox NAS (app, packaging, iso, cloud, LICENSE, CHANGELOG)
#  - zdroje dvou UPRAVENÝCH balíčků Debianu (.dsc + .tar.xz z deb.debian.org) + skripty úprav
#  - seznam všech balíčků na ISO s verzemi (neupravené → snapshot.debian.org)
#  - SHA256SUMS
# Spouštět po každém sestavení ISO (iso/build_iso.sh), pak web-tools/deploy_web.sh.
# Použití: web-tools/make_sources.sh [verze aplikace] [verze ISO – výchozí stejná]
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
VER=${1:-$(tr -d '[:space:]' < "$ROOT/app/VERSION")}
ISOV=${2:-$VER}
[ -f ~/.config/archa-build.env ] && . ~/.config/archa-build.env
SRV=${ARCHA_REPO_HOST:?nastav ARCHA_REPO_HOST v ~/.config/archa-build.env}
ISO=$(ssh $SRV "ls /srv/repo/public/iso/holbox-nas-home-$ISOV-amd64.iso /srv/repo/public/iso/archa-nas-home-$ISOV-amd64.iso 2>/dev/null | head -1")
OUT="$ROOT/web/zdroje"
KEEP=$(mktemp); cp "$OUT/balicky-na-iso-$ISOV.txt" "$KEEP" 2>/dev/null || true
rm -rf "$OUT"; mkdir -p "$OUT"
# 1) zdroje Holbox NAS (bez interních poznámek a záznamů)
tar czf "$OUT/holbox-nas-$VER-zdroje.tar.gz" -C "$ROOT" --owner=0 --group=0 --exclude='__pycache__' --exclude='*.pyc' \
    --exclude='iso/branding/navrhy-loga-*' --transform "s,^,holbox-nas-$VER/," app packaging iso cloud LICENSE CHANGELOG.md
# 2) balíčky na ISO (z hotového ISO) → verze upravených balíčků
if [ -n "$ISO" ]; then
    ssh $SRV "xorriso -indev $ISO -find / -name '*.deb' -o -name '*.udeb' 2>/dev/null" | tr -d "'" | sed 's#.*/##' | sort -u > "$OUT/balicky-na-iso-$ISOV.txt"
else
    echo "ISO $ISOV už na serveru není – použiji dřívější seznam balíčků"   # nové sestavení ISO maže starší
    cp "$KEEP" "$OUT/balicky-na-iso-$ISOV.txt"
fi
[ -s "$OUT/balicky-na-iso-$ISOV.txt" ] || { echo "seznam balíčků z ISO je prázdný (chybí $ISO?)"; exit 1; }
US=$(grep -o '^user-setup-udeb_[^_]*' "$OUT/balicky-na-iso-$ISOV.txt" | head -1 | cut -d_ -f2)
SH=$(grep -o '^shim-signed-common_[^_]*' "$OUT/balicky-na-iso-$ISOV.txt" | head -1 | cut -d_ -f2)
SH_SRC=${SH%%+16*}                                  # binární verze má navíc +<verze shim>; zdrojový balíček ne
cd "$OUT"
for dsc in "u/user-setup/user-setup_$US.dsc" "s/shim-signed/shim-signed_$SH_SRC.dsc"; do
    curl -sf -O "https://deb.debian.org/debian/pool/main/$dsc" || curl -sf -O "https://snapshot.debian.org/package/$(basename "$dsc" .dsc | tr _ /)/$(basename "$dsc")"
    f=$(basename "$dsc")
    for t in $(awk '/^Checksums-Sha256:/{s=1;next} /^[^ ]/{s=0} s{print $3}' "$f"); do
        curl -sf -O "https://deb.debian.org/debian/pool/main/$(dirname "$dsc")/$t"
        grep -q "$(sha256sum "$t" | cut -d' ' -f1)" "$f" || { echo "kontrolní součet $t nesedí s $f"; exit 1; }
    done
done
cp "$ROOT/iso/udeb_root_text.py" "$ROOT/iso/deb_shim_quiet.py" .
cat > UPRAVY-DEBIAN.txt <<EOF
Holbox NAS Home $VER – úpravy balíčků Debianu na instalačním ISO
================================================================
Na ISO jsou dva balíčky Debianu upravené (ostatní jsou beze změny – viz balicky-na-iso-$ISOV.txt;
jejich zdroje jsou na https://snapshot.debian.org/ podle názvu a verze).

1) user-setup-udeb $US (zdroj: user-setup_$US.dsc + .tar.xz)
   Úprava: jiný text otázky na heslo uživatele root (CZ/EN) – skript udeb_root_text.py,
   mění jen soubor DEBIAN/templates v hotovém balíčku. Verze balíčku zůstává.
2) shim-signed-common $SH (zdroj: shim-signed_$SH_SRC.dsc + .tar.xz)
   Úprava: instalátor se neptá na vypnutí Secure Bootu (modul ZFS se podepisuje klíčem MOK)
   – skript deb_shim_quiet.py, mění jen DEBIAN/postinst v hotovém balíčku.

Obě úpravy i Holbox NAS jsou pod licencí GNU GPL verze 3 nebo novější (LICENSE v archivu zdrojů).
Původní balíčky Debianu mají své licence uvedené v jejich zdrojích (debian/copyright).
EOF
sha256sum $(ls | grep -v "^SHA256SUMS$") > SHA256SUMS
ls -la "$OUT"
python3 "$ROOT/web-tools/sources_page.py" "$VER" "$ISOV"
