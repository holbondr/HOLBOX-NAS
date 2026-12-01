#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
# Nahraje balíčky na aktualizační server (LXC 108) a zrcadlí repo do Cloudflare R2 (repo.holbox.cz). Od 1.15.0 jediný kanál: trixie.
# Kopie i do trixie-testing jen kvůli NASům, které byly dřív přepnuté na testovací kanál (postinst je vrátí na trixie).
# Použití: packaging/publish.sh dist/archa-nas_X.Y.Z_all.deb
set -euo pipefail
# adresy serverů (repozitář, Proxmox) jsou v lokálním ~/.config/archa-build.env (ARCHA_REPO_HOST, ARCHA_PVE_HOST)
[ -f ~/.config/archa-build.env ] && . ~/.config/archa-build.env
ROOT=$(cd "$(dirname "$0")/.." && pwd)
REPO=${ARCHA_REPO_HOST:?nastav ARCHA_REPO_HOST v ~/.config/archa-build.env}
scp -q "$@" "$REPO:/tmp/"
scp -q "$ROOT/CHANGELOG.md" "$REPO:/srv/repo/public/changelog.md"
[ -f "$ROOT/CHANGELOG.en.md" ] && scp -q "$ROOT/CHANGELOG.en.md" "$REPO:/srv/repo/public/changelog-en.md"
ssh "$REPO" "cp /srv/repo/public/changelog.md /srv/repo/public/changelog-testing.md"
for d in "$@"; do
    for s in trixie trixie-testing; do
        ssh "$REPO" "reprepro -b /srv/repo includedeb $s /tmp/$(basename "$d")"
    done
    ssh "$REPO" "rm /tmp/$(basename "$d")"
done
# Indexy znovu o vteřinu později: při více balících v jedné vteřině by NAS, který si seznam stáhl mezi nimi,
# dostal na dotaz „změnilo se?“ odpověď „ne“ (stejný čas souboru) a novější balík by neviděl
sleep 1.2; ssh "$REPO" "touch /srv/repo/public/dists/*/InRelease /srv/repo/public/dists/*/Release /srv/repo/public/dists/*/main/binary-amd64/Packages*"
ssh "$REPO" "reprepro -b /srv/repo list trixie-testing; reprepro -b /srv/repo list trixie"
# Zrcadlo do Cloudflare R2 → https://repo.holbox.cz/ (jen podepsané soubory, bez ISO; údaje v /root/.config/holbox-r2.ini)
scp -q "$ROOT/packaging/r2_sync.py" "$REPO:/root/r2_sync.py"
ssh "$REPO" "python3 /root/r2_sync.py" || echo "POZOR: zrcadlení do R2 selhalo – LAN repo je aktuální, R2 ne (spusť znovu: ssh $REPO python3 /root/r2_sync.py)"
