#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
# Holbox NAS – po výměně disku za větší: každému disku poolu řekne, ať využije celou velikost (zpool online -e).
# Volá zed-archa-nas.sh po dokončení resilveru (hned a znovu za 30 s – starý disk se ze skupiny odpojí až po chvíli).
# Cesta k celému disku, ne k oddílu …-part1: u disku přiděleného celého ZFS jinak nepřečte kapacitu a nezvětší ho.
pool="$1"
[ -n "$pool" ] && [ "$pool" != rpool ] && [ "$pool" != bpool ] || exit 0
timeout 60 zpool status -P "$pool" 2>/dev/null | awk '$1 ~ /^\/dev\// && $2 == "ONLINE" {print $1}' |
    sed -E 's/-part[0-9]+$//; s#^(/dev/(sd|vd)[a-z]+)[0-9]+$#\1#; s#^(/dev/nvme[0-9]+n[0-9]+)p[0-9]+$#\1#' |
    while read -r d; do
        timeout 30 zpool online -e "$pool" "$d" </dev/null >/dev/null 2>&1 || true
    done
exit 0
