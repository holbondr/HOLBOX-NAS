#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
# Sestaví balíček archa-nas_<verze>_all.deb (+ přechodový enterprise-nas) do MININAS/dist/
# Verze z app/VERSION. Použití: packaging/build_deb.sh
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
VER=$(tr -d '[:space:]' < "$ROOT/app/VERSION")
# Kontroly před sestavením: syntaxe všech částí webu + příkazy webu proti pojistce pomocníka (helper.py check_cmd)
python3 -c 'import sys; [compile(open(f, encoding="utf-8").read(), f, "exec") for f in sys.argv[1:]]' "$ROOT"/app/*.py "$ROOT"/app/archaweb/*.py
python3 "$ROOT/packaging/make_teal_css.py" "$ROOT/app/static/app.css" "$ROOT/app/static/teal.css"   # tyrkysový vzhled z app.css
python3 "$ROOT/packaging/check_helper_cmds.py" "$ROOT/app"
python3 "$ROOT/packaging/check_search.py" "$ROOT/app"            # rejstřík vyhledávání odpovídá stránkám a tlačítkům
B=$(mktemp -d)
trap 'rm -rf "$B"' EXIT
P="$B/archa-nas"
install -d "$P/DEBIAN" "$P/opt/mininas/static" "$P/lib/systemd/system" "$P/usr/share/archa-nas" \
    "$P/usr/share/doc/archa-nas" "$P/usr/share/keyrings" "$P/etc/apt/sources.list.d"
install -m 755 "$ROOT/app/mininas.py" "$ROOT/app/autosnap.py" "$ROOT/app/backup.py" "$ROOT/app/helper.py" "$ROOT/app/kernelcheck.py" "$ROOT/app/updcheck.py" "$ROOT/app/vm.py" "$ROOT/app/tlscert.py" "$ROOT/app/updguard.py" "$ROOT/app/bootenv.py" "$ROOT/app/ups.py" "$ROOT/app/iscsi.py" "$ROOT/app/mok.py" "$ROOT/app/power.py" "$ROOT/app/spindown.py" "$ROOT/app/trim.py" "$ROOT/app/hlidac.py" "$ROOT/app/space.py" "$ROOT/app/cloudb2.py" "$ROOT/app/aplikace.py" "$ROOT/app/dlna.py" "$ROOT/app/ftp.py" "$ROOT/app/fileops.py" "$ROOT/app/odkazy.py" "$ROOT/app/poolimport.py" "$ROOT/app/cfgpool.py" "$ROOT/app/nfsprava.py" "$ROOT/app/isolib.py" "$ROOT/app/vncws.py" "$P/opt/mininas/"
install -d "$P/opt/mininas/archaweb" && install -m 644 "$ROOT"/app/archaweb/*.py "$P/opt/mininas/archaweb/"
install -d "$P/etc/apt/apt.conf.d"
install -m 644 "$ROOT/app/99archa-nas-zfscheck" "$P/etc/apt/apt.conf.d/"
install -d "$P/etc/grub.d" && install -m 755 "$ROOT/app/01_archa_env" "$ROOT/app/41_archa_stavy" "$ROOT/app/99_archa_ids" "$P/etc/grub.d/"
install -d "$P/etc/default/grub.d" && install -m 644 "$ROOT/app/holbox-grub-ids.cfg" "$P/etc/default/grub.d/holbox-ids.cfg"
install -d "$P/usr/share/archa-nas" "$P/lib/systemd/system/smartmontools.service.d"
install -m 644 "$ROOT/app/smartd-archa.conf" "$P/usr/share/archa-nas/smartd.conf"
install -m 644 "$ROOT/app/smartmontools-archa.conf" "$P/lib/systemd/system/smartmontools.service.d/archa-nas.conf"
install -d "$P/lib/systemd/system/smbd.service.d"
install -m 644 "$ROOT/app/smbd-archa-audit.conf" "$P/lib/systemd/system/smbd.service.d/archa-nas-audit.conf"
install -d "$P/lib/systemd/system/nut-monitor.service.d"
install -m 644 "$ROOT/app/nut-monitor-archa.conf" "$P/lib/systemd/system/nut-monitor.service.d/archa-nas.conf"
install -d "$P/usr/lib/archa-nas"
install -m 755 "$ROOT/app/zed-archa-nas.sh" "$ROOT/app/archa-zfs-grow.sh" "$ROOT/app/archa-nas-smart-alert.sh" "$ROOT/app/archa-prijem" "$P/usr/lib/archa-nas/"
install -m 644 "$ROOT/packaging/tailscale-archive-keyring.gpg" "$P/usr/share/archa-nas/"
install -d "$P/usr/sbin"
install -m 755 "$ROOT/app/archa-nas-2fa-off" "$ROOT/app/archa-nas-rollback" "$ROOT/app/archa-nas-factory-reset" "$P/usr/sbin/"
for c in 2fa-off rollback factory-reset; do ln -sf "archa-nas-$c" "$P/usr/sbin/holbox-nas-$c"; done   # názvy příkazů podle značky
install -m 644 "$ROOT/app/VERSION" "$ROOT/app/about.json" "$P/opt/mininas/"
install -m 644 "$ROOT"/app/static/*.{html,css,js,svg,png} "$P/opt/mininas/static/"
install -d "$P/opt/mininas/static/js" && install -m 644 "$ROOT"/app/static/js/*.js "$P/opt/mininas/static/js/"
cp -r "$ROOT/app/static/novnc" "$P/opt/mininas/static/" && find "$P/opt/mininas/static/novnc" -type d -exec chmod 755 {} + && find "$P/opt/mininas/static/novnc" -type f -exec chmod 644 {} +   # konzole VM (noVNC, MPL-2.0)
install -m 644 "$ROOT/app/mininas.service" "$ROOT/app/mininas-autosnap.service" "$ROOT/app/mininas-autosnap.timer" \
    "$ROOT/app/archa-nas-backup.service" "$ROOT/app/archa-nas-backup.timer" "$ROOT/app/archa-nas-backup-plug.service" "$ROOT/app/archa-nas-helper.service" \
    "$ROOT/app/archa-nas-zfsguard.service" "$ROOT/app/archa-nas-zfsretry.service" "$ROOT/app/archa-nas-poolimport.service" "$ROOT/app/archa-nas-ftp.service" \
    "$ROOT/app/archa-nas-maint.service" "$ROOT/app/archa-nas-maint.timer" "$ROOT/app/archa-nas-hlidac.service" "$ROOT/app/archa-nas-odkazy.service" "$ROOT/app/archa-nas-nfsprava.service" "$ROOT/app/archa-nas-vncws.service" \
    "$ROOT/app/archa-nas-updcheck.service" "$ROOT/app/archa-nas-updcheck.timer" "$ROOT/app/archa-nas-zfsroot.service" "$ROOT/app/archa-nas-bootenv.service" \
    "$ROOT/app/archa-nas-iscsi.service" "$ROOT/app/archa-vm@.service" "$ROOT/app/archa-vm-snap.service" "$ROOT/app/archa-vm-snap.timer" "$ROOT/app/archa-power.service" "$ROOT/app/archa-nas-spindown.service" "$ROOT/app/archa-nas-spindown@.service" "$ROOT/app/archa-nas-trim.service" "$ROOT/app/archa-nas-trim@.service" "$ROOT/app/archa-nas-trim-monthly.service" "$ROOT/app/archa-nas-trim-monthly.timer" "$P/lib/systemd/system/"
install -m 644 "$ROOT/app/nginx-mininas.conf" "$P/usr/share/archa-nas/"
install -d "$P/usr/lib/sysctl.d" "$P/usr/lib/systemd/logind.conf.d"
install -m 644 "$ROOT/app/90-archa-nas-console.conf" "$P/usr/lib/sysctl.d/"
install -m 644 "$ROOT/app/90-archa-nas-logind.conf" "$P/usr/lib/systemd/logind.conf.d/"
install -d "$P/usr/lib/systemd/network" && install -m 644 "$ROOT/app/99-archa-fallback.network" "$P/usr/lib/systemd/network/"
install -d "$P/usr/lib/systemd/system/systemd-journal-flush.service.d" && install -m 644 "$ROOT/app/archa-journal-flush-zfs.conf" "$P/usr/lib/systemd/system/systemd-journal-flush.service.d/archa-zfs.conf"
install -d "$P/usr/lib/udev/rules.d" && install -m 644 "$ROOT/app/90-archa-nas-backup.rules" "$ROOT/app/91-archa-nas-spindown.rules" "$ROOT/app/92-archa-nas-trim.rules" "$P/usr/lib/udev/rules.d/"
install -m 644 "$ROOT/CHANGELOG.md" "$P/usr/share/doc/archa-nas/"
install -m 644 "$ROOT/packaging/debian/copyright" "$P/usr/share/doc/archa-nas/copyright"
install -m 644 "$ROOT/packaging/archa-nas.gpg" "$P/usr/share/keyrings/"
install -m 644 "$ROOT/packaging/archa-nas.sources" "$P/etc/apt/sources.list.d/"
install -d "$P/etc/ssh/sshd_config.d" && install -m 644 "$ROOT/app/holbox-sshd.conf" "$P/etc/ssh/sshd_config.d/00-holbox.conf"
sed "s/@VERSION@/$VER/g" "$ROOT/packaging/debian/control.in" > "$P/DEBIAN/control"
printf '%s\n' /etc/apt/sources.list.d/archa-nas.sources /etc/apt/apt.conf.d/99archa-nas-zfscheck /etc/ssh/sshd_config.d/00-holbox.conf > "$P/DEBIAN/conffiles"
install -m 755 "$ROOT/packaging/debian/postinst" "$ROOT/packaging/debian/prerm" "$P/DEBIAN/"
mkdir -p "$ROOT/dist"
dpkg-deb --root-owner-group -Zxz --build "$P" "$ROOT/dist/archa-nas_${VER}_all.deb" >/dev/null
# Přechodový balíček enterprise-nas se už nevydává: v repu zůstává poslední (1.6.3, Depends archa-nas),
# který starým instalacím přechod pořád zajistí – a u nových verzí se neplete do „aktualizací Debianu“.
echo "$ROOT/dist/archa-nas_${VER}_all.deb"
