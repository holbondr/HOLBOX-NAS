#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
# Holbox NAS – sestavení modulu ZFS na konci instalace, s ukazatelem průběhu a srozumitelným textem.
# Běží v prostředí instalátoru (busybox, cdebconf) z preseed/late_command – před archa.postinst.
# Během instalace balíčků je sestavování vypnuté (/target/etc/dkms/no-autoinstall z partman/early_command):
# jinak instalátor ~10 minut stál na „Configuring linux-headers…“ a vypadal zamrzle.
# Na ISO ho přidává iso/post_iso.sh jako /simple-cdd/archa-zfs-build.sh.
. /usr/share/debconf/confmodule
cat > /tmp/archa-zfs.templates <<'T'
Template: archa/zfs-build-title
Type: text
Description: Building ZFS for this computer
Description-cs.UTF-8: Sestavuji ZFS pro tento počítač

Template: archa/zfs-build-info
Type: text
Description: Usually 5–15 minutes depending on the processor. Do not switch the computer off. (${MIN} min elapsed)
Description-cs.UTF-8: Obvykle 5–15 minut podle procesoru. Počítač nevypínejte. (uplynulo ${MIN} min)
T
debconf-loadtemplate archa /tmp/archa-zfs.templates

rm -f /target/etc/dkms/no-autoinstall
rm -f /tmp/archa-zfs.rc
LOG=/target/var/log/holbox-zfs-build.log
# chroot místo in-target: in-target by se pral o debconf s ukazatelem průběhu (běží souběžně)
( chroot /target /usr/bin/env PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C sh -c '
    rc=0
    # se zapnutým no-autoinstall balíček zdroje ani nezaregistroval (dkms add) → doplnit
    for c in /usr/src/*/dkms.conf; do
        [ -f "$c" ] && dkms add "${c%/dkms.conf}" >/dev/null 2>&1 || true
    done
    dkms status
    for k in $(ls /lib/modules); do
        ls /lib/modules/$k/updates/dkms/zfs.ko* >/dev/null 2>&1 && continue
        echo "== $(date "+%F %T") dkms autoinstall -k $k"
        dkms autoinstall -k "$k" || rc=1
    done
    echo "== $(date "+%F %T") update-initramfs"
    update-initramfs -u -k all || true
    exit $rc' > "$LOG" 2>&1; echo $? > /tmp/archa-zfs.rc ) &

db_progress START 0 100 archa/zfs-build-title
START=$(date +%s)
while [ ! -f /tmp/archa-zfs.rc ]; do
    EL=$(( $(date +%s) - START ))
    P=$(( EL * 90 / 600 ))                 # ~10 min = 90 %, pak pomalu dál (dokončení skočí na 100 %)
    [ $P -gt 90 ] && P=$(( 90 + (EL - 600) / 120 ))
    [ $P -gt 98 ] && P=98
    db_subst archa/zfs-build-info MIN $(( EL / 60 ))
    db_progress INFO archa/zfs-build-info
    db_progress SET $P
    sleep 3
done
db_progress SET 100
db_progress STOP
logger -t holbox "sestavení ZFS: kód $(cat /tmp/archa-zfs.rc) za $(( $(date +%s) - START )) s (log /var/log/holbox-zfs-build.log)"
exit 0
