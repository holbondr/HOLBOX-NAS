#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
# Sestaví offline instalační ISO Holbox NAS Home na aktualizačním serveru (LXC 108, simple-cdd)
# a zveřejní ho v /iso/ na tomto serveru. Použití: iso/build_iso.sh [dist/archa-nas_X.Y.Z_all.deb]
set -euo pipefail
# adresy serverů (repozitář, Proxmox) jsou v lokálním ~/.config/archa-build.env (ARCHA_REPO_HOST, ARCHA_PVE_HOST)
[ -f ~/.config/archa-build.env ] && . ~/.config/archa-build.env
ROOT=$(cd "$(dirname "$0")/.." && pwd)
SRV=${ARCHA_REPO_HOST:?nastav ARCHA_REPO_HOST v ~/.config/archa-build.env}
DEB=${1:-$(ls -v "$ROOT"/dist/archa-nas_*_all.deb | tail -1)}
VER=$(basename "$DEB" | sed 's/archa-nas_\(.*\)_all.deb/\1/')
echo "Holbox NAS $VER → ISO"
ssh $SRV "mkdir -p /root/holbox-iso/profiles /root/holbox-iso/local && rm -f /root/holbox-iso/local/*.deb /root/holbox-iso/local/*.udeb /root/holbox-iso/images/*.iso"
scp -q "$ROOT"/iso/profiles/* $SRV:/root/holbox-iso/profiles/
ssh $SRV "mkdir -p /root/holbox-iso/branding"; scp -q "$ROOT"/iso/branding/*.png "$ROOT"/iso/branding/gtkrc $SRV:/root/holbox-iso/branding/
THEME=$("$ROOT"/iso/theme/build_theme.sh)
scp -q "$ROOT"/iso/archa.conf "$DEB" "$ROOT"/iso/post_iso.sh $SRV:/root/holbox-iso/
scp -q "$THEME" $SRV:/root/holbox-iso/local/
ssh $SRV "mv /root/holbox-iso/$(basename "$DEB") /root/holbox-iso/local/ && chmod 755 /root/holbox-iso/profiles/archa.postinst"
scp -q "$ROOT"/iso/udeb_root_text.py "$ROOT"/iso/deb_shim_quiet.py "$ROOT"/iso/archa-zfs-build.sh $SRV:/root/holbox-iso/
# vlastní balíčky se sestavují pokaždé znovu (jiný obsah při stejné verzi) → ze zrcadla je nejdřív vyřadit
ssh $SRV '[ -d /root/holbox-iso/tmp/mirror/db ] && reprepro -b /root/holbox-iso/tmp/mirror removefilter trixie "Package (== archa-nas) | Package (== archa-nas-theme)" >/dev/null 2>&1; true'
# debian-cd potřebuje metadata dep11 (párování firmwaru s hardwarem); reprepro je nestahuje
ssh $SRV 'for c in main contrib non-free-firmware; do d=/root/holbox-iso/tmp/mirror/dists/trixie/$c/dep11; mkdir -p $d; wget -q -N -P $d http://deb.debian.org/debian/dists/trixie/$c/dep11/Components-amd64.yml.gz || true; done'
ssh $SRV "cd /root/holbox-iso && ./build-simple-cdd-archa --conf archa.conf --force-root > build.log 2>&1 || { tail -40 build.log; exit 1; }"
ssh $SRV "ls /root/holbox-iso/images/*.iso >/dev/null 2>&1" || { echo "ISO nevzniklo:"; ssh $SRV "grep ERROR /root/holbox-iso/build.log | tail -8"; exit 1; }
ssh $SRV "cd /root/holbox-iso && bash post_iso.sh $VER"
