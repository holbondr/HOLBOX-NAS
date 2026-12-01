#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
# Holbox NAS – předává události ZFS (ZED) do centra upozornění ve webu.
# Instaluje balíček archa-nas jako /etc/zfs/zed.d/all-archa-nas.sh (odkaz).
case "$ZEVENT_CLASS" in
    ereport.fs.zfs.*) ;;
    sysevent.fs.zfs.*)
        case "$ZEVENT_SUBCLASS" in
            statechange|scrub_start|scrub_finish|scrub_abort|resilver_start|resilver_finish|vdev_remove|removal|trim_finish) ;;
            *) exit 0 ;;
        esac ;;
    resource.fs.zfs.statechange) ;;
    *) exit 0 ;;
esac
# po výměně disku (resilver dokončen) vzít volné místo větších disků – pool se zvětší, až jsou větší všechny disky
# skupiny (bez toho by disky vyměněné ještě před zapnutím autoexpand zůstaly využité jen na původní velikost)
if [ "$ZEVENT_SUBCLASS" = resilver_finish ] && [ -n "$ZEVENT_POOL" ]; then
    /usr/lib/archa-nas/archa-zfs-grow.sh "$ZEVENT_POOL"
    systemd-run --on-active=30 --collect --quiet /usr/lib/archa-nas/archa-zfs-grow.sh "$ZEVENT_POOL" >/dev/null 2>&1 || true
fi
mkdir -p /var/lib/archa-nas
jq -nc --arg class "$ZEVENT_CLASS" --arg sub "$ZEVENT_SUBCLASS" --arg pool "$ZEVENT_POOL" \
    --arg vdev "$ZEVENT_VDEV_PATH" --arg vstate "$ZEVENT_VDEV_STATE_STR" --arg t "${ZEVENT_TIME_SECS:-$(date +%s)}" \
    '{src: "zed", class: $class, sub: $sub, pool: $pool, vdev: $vdev, vstate: $vstate, t: ($t | tonumber? // now | floor)}' \
    >> /var/lib/archa-nas/events-in.jsonl 2>/dev/null
exit 0
