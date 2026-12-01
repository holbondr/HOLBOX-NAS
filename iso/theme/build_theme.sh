#!/bin/bash
# Sestaví balíček archa-nas-theme (vzhled startu: téma GRUB + úvodní obrazovka Plymouth).
# Použití: iso/theme/build_theme.sh  → dist/archa-nas-theme_<VER>_all.deb
set -euo pipefail
T=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$T/../.." && pwd)
VER=1.0.5
P=$(mktemp -d)
trap 'rm -rf "$P"' EXIT
install -d "$P/DEBIAN" "$P/usr/share/plymouth/themes/archa" "$P/usr/share/grub/themes/archa" "$P/etc/default/grub.d"
install -m 644 "$T"/archa.plymouth "$T"/archa.script "$T"/boot-logo.png "$T"/dot.png "$T"/dot-dim.png "$P/usr/share/plymouth/themes/archa/"
install -m 644 "$T"/theme.txt "$T"/select_c.png "$P/usr/share/grub/themes/archa/"
install -m 644 "$T"/grub-bg.png "$P/usr/share/grub/themes/archa/background.png"
install -m 644 "$T"/archa-theme.cfg "$P/etc/default/grub.d/archa-theme.cfg"
cat > "$P/DEBIAN/control" <<C
Package: archa-nas-theme
Version: $VER
Architecture: all
Maintainer: Holbox NAS <noreply@archa.local>
Depends: plymouth, plymouth-label
Section: misc
Priority: optional
Description: Holbox NAS Home – vzhled startu
 Téma nabídky GRUB a úvodní obrazovka při startu a vypínání (Plymouth) s logem Holbox NAS.
C
echo /etc/default/grub.d/archa-theme.cfg > "$P/DEBIAN/conffiles"
cat > "$P/DEBIAN/postinst" <<'C'
#!/bin/sh
set -e
if [ "$1" = configure ]; then
    mkdir -p /boot/grub/themes/archa && cp -a /usr/share/grub/themes/archa/. /boot/grub/themes/archa/
    plymouth-set-default-theme archa || true
    update-initramfs -u >/dev/null 2>&1 || true
    update-grub >/dev/null 2>&1 || true
fi
C
cat > "$P/DEBIAN/postrm" <<'C'
#!/bin/sh
set -e
if [ "$1" = remove ] || [ "$1" = purge ]; then
    rm -rf /boot/grub/themes/archa
    command -v plymouth-set-default-theme >/dev/null && plymouth-set-default-theme --reset || true
    command -v update-initramfs >/dev/null && update-initramfs -u >/dev/null 2>&1 || true
    command -v update-grub >/dev/null && update-grub >/dev/null 2>&1 || true
fi
C
chmod 755 "$P/DEBIAN/postinst" "$P/DEBIAN/postrm"
mkdir -p "$ROOT/dist"
dpkg-deb --root-owner-group -Zxz -b "$P" "$ROOT/dist/archa-nas-theme_${VER}_all.deb" >/dev/null
echo "$ROOT/dist/archa-nas-theme_${VER}_all.deb"
