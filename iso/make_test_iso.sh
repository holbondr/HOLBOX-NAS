#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
# TESTOVACÍ automatické ISO (jen pro VM 110 holbox-iso-test na Proxmoxu – NIKDY nezveřejňovat):
# z hotového ISO udělá variantu, která se po 3 s sama nainstaluje na /dev/sda BEZ PTANÍ (smaže disk),
# root heslo „archatest“ a SSH klíč tohoto PC → testy části A bez klikání v konzoli.
# Použití: iso/make_test_iso.sh [verze]   → PVE local:iso/archa-AUTOTEST-maze-disk.iso
set -euo pipefail
# adresy serverů (repozitář, Proxmox) jsou v lokálním ~/.config/archa-build.env (ARCHA_REPO_HOST, ARCHA_PVE_HOST)
[ -f ~/.config/archa-build.env ] && . ~/.config/archa-build.env
SRV=${ARCHA_REPO_HOST:?nastav ARCHA_REPO_HOST v ~/.config/archa-build.env}
PVE=${ARCHA_PVE_HOST:?nastav ARCHA_PVE_HOST v ~/.config/archa-build.env}
VER=${1:-$(cat "$(dirname "$0")/../app/VERSION")}
KEY=$(base64 -w0 < ~/.ssh/id_ed25519.pub)
ssh $SRV "VER=$VER KEY=$KEY bash -s" <<'R'
set -euo pipefail
SRC=/srv/repo/public/iso/holbox-nas-home-$VER-amd64.iso
[ -f "$SRC" ] || { echo "chybí $SRC"; exit 1; }
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT; cd "$W"
xorriso -osirrox on -indev "$SRC" -extract /boot/grub/grub.cfg grub.cfg 2>/dev/null; chmod u+w grub.cfg
python3 - <<'P'
import os, re
s = open("grub.cfg").read()
m = re.search(r"menuentry --hotkey=e '[^']*' \{\n(.*?)\n\}\n", s, re.S)   # výchozí anglická položka
body = m.group(1)
auto = ("priority=critical netcfg/dhcp_timeout=60 netcfg/dhcpv6_timeout=5 netcfg/dhcp_options=\"Retry network autoconfiguration\" passwd/root-password=archatest passwd/root-password-again=archatest "
        "archa-test-disk=HOLBOX-SYS partman/confirm=true partman/confirm_nooverwrite=true "
        "partman/confirm_write_new_label=true partman-lvm/device_remove_lvm=true partman-md/device_remove_md=true archa-test-sshkey=" + os.environ["KEY"])
body = re.sub(r"(linux\s+\S+)", r"\1 " + auto.replace("\\", "\\\\"), body, count=1)
ent = "menuentry 'AUTOTEST – instaluje bez ptani, SMAZE /dev/sda' {\n%s\n}\n" % body
# po instalaci (disk už má zavaděč) spustit nainstalovaný systém – jinak by se po restartu instalovalo dokola
disk = ("menuentry 'Nainstalovany system na disku' {\n    chainloader ($hd)/EFI/debian/grubx64.efi\n}\n")
i = s.index("menuentry")
pre = ("set default=0\nset timeout=3\nsearch --no-floppy --file --set=hd /EFI/debian/grubx64.efi\n"
       "if [ -n \"$hd\" ]; then set default=1; fi\n")
s = pre + s[:i] + ent + disk + s[i:]
s = re.sub(r"(?m)^set timeout=.*$", "set timeout=3", s)
open("grub.cfg", "w").write(s)
P
mkdir -p /root/holbox-iso/test
OUT=/root/holbox-iso/test/archa-AUTOTEST-maze-disk.iso
rm -f $OUT
xorriso -indev "$SRC" -outdev $OUT -boot_image any replay -volid "ARCHA_AUTOTEST" -map grub.cfg /boot/grub/grub.cfg -commit 2>&1 | grep -iE "FAILURE|SORRY" || true
ls -la $OUT
R
ssh $SRV "cat /root/holbox-iso/test/archa-AUTOTEST-maze-disk.iso" | ssh $PVE "cat > /var/lib/vz/template/iso/archa-AUTOTEST-maze-disk.iso"
ssh $PVE "ls -la /var/lib/vz/template/iso/archa-AUTOTEST-maze-disk.iso"
