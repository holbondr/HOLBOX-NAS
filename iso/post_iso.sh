#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
# Úprava hotového ISO (běží na LXC 108 po build-simple-cdd): nabídka v duchu Holbox NAS s volbou
# jazyka (čeština / English → instalátor se na jazyk, zemi a klávesnici už neptá), pruh grafického
# instalátoru, kontrolní součty; zveřejnění na http://<repo>/iso/
set -euo pipefail
VER=$1
SRC=$(ls -t /root/holbox-iso/images/*.iso | head -1)
B=/root/holbox-iso/branding
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
cd "$W"
mkdir -p t
xorriso -osirrox on -indev "$SRC" -extract /isolinux t/isolinux -extract /boot/grub/grub.cfg t/boot/grub/grub.cfg \
    -extract /boot/grub/theme t/boot/grub/theme -extract /install.amd/gtk/initrd.gz t/install.amd/gtk/initrd.gz \
    -extract /md5sum.txt t/md5sum.txt 2>/dev/null
chmod -R u+w t

# 1) Nabídka BIOS (isolinux) i UEFI (GRUB): English (výchozí, první) / čeština + textový režim
VER="$VER" python3 - <<'P'
import os, re, glob
ver = os.environ["VER"]
CS = "language=cs country=CZ locale=cs_CZ.UTF-8 keymap=cz"
EN = "language=en country=CZ locale=en_US.UTF-8 keymap=us"
T_CS, T_EN, T_TXT = "Instalovat Holbox NAS Home (česky)", "Install Holbox NAS Home (English)", "Textový režim / Text mode"

p = "t/boot/grub/grub.cfg"; s = open(p).read()
# po výběru položky GRUB kreslí do okna „Loading…“ obrázek pozadí podruhé (zmenšený) → při spuštění ho vypnout
s = s.replace("    set background_color=black\n", "    set background_color=black\n    background_image\n")
m = re.search(r"menuentry --hotkey=g '[^']*' \{\n(.*?)\n\}\n", s, re.S)
body = m.group(1)
ent = lambda t, k, a: "menuentry --hotkey=%s '%s' {\n%s\n}\n" % (k, t, body.replace("simple-cdd/profiles=archa", "simple-cdd/profiles=archa " + a))
s = s[:m.start()] + ent(T_EN, "e", EN) + ent(T_CS, "c", CS) + s[m.end():]   # první položka = výchozí
s = re.sub(r"menuentry --hotkey=i '[^']*'", "menuentry --hotkey=t '%s'" % T_TXT, s, count=1)
open(p, "w").write(s)

p = "t/isolinux/gtk.cfg"; s = open(p).read()
m = re.search(r"label installgui\n.*?(?=\nlabel |\Z)", s, re.S)
blk = m.group(0)
en = blk.replace("menu label ^Graphical install", "menu label ^" + T_EN).replace("simple-cdd/profiles=archa", "simple-cdd/profiles=archa " + EN)
cs = blk.replace("label installgui", "label installgui-cs").replace("menu label ^Graphical install", "menu label ^" + T_CS) \
        .replace("\tmenu default\n", "").replace("simple-cdd/profiles=archa", "simple-cdd/profiles=archa " + CS)
assert "menu default" in en and "menu default" not in cs
open(p, "w").write(s[:m.start()] + en + "\n" + cs + s[m.end():])
p = "t/isolinux/txt.cfg"; s = open(p).read()
open(p, "w").write(re.sub(r"menu label \^?Install\n", "menu label " + T_TXT + "\n", s, count=1))
p = "t/isolinux/menu.cfg"; s = open(p).read()
open(p, "w").write(s.replace("menu title Debian GNU/Linux installer menu (BIOS mode)", "menu title Holbox NAS Home " + ver))

# GRUB téma: nadpisy Debianu by se kreslily přes logo Holboxu
for p in glob.glob("t/boot/grub/theme/*"):
    if p.endswith(".png"):
        continue
    s = open(p).read()
    s = re.sub(r'title-text: "[^"]*"', 'title-text: ""', s)
    s = re.sub(r'\+ label \{text = "Debian GNU/Linux UEFI Installer menu"', '+ label {text = ""', s)
    # okno „Loading…“ přes celou obrazovku – jinak se do něj vykreslí logo podruhé (zmenšené)
    if "terminal-left" not in s:
        s += '\nterminal-left: "0"\nterminal-top: "0"\nterminal-width: "100%"\nterminal-height: "100%"\nterminal-border: "0"\n'
    open(p, "w").write(s)
P

# 2) Pruh a barvy grafického instalátoru: připojený cpio archiv přepíše loga v initrd (jádro bere poslední)
mkdir -p ov/usr/share/graphics
for f in logo_debian logo_debian_dark logo_installer logo_installer_dark; do cp $B/banner.png ov/usr/share/graphics/$f.png; done
# barvy instalátoru: Clearlooks přebarvený do palety Holboxu (tmavé téma pro slabozraké zůstává)
mkdir -p ov/usr/share/themes/Clearlooks/gtk-2.0 && cp $B/gtkrc ov/usr/share/themes/Clearlooks/gtk-2.0/gtkrc
(cd ov && find . | cpio -o -H newc --owner=0:0 2>/dev/null | gzip -9) >> t/install.amd/gtk/initrd.gz

# 2b) Upravené balíčky přímo v ISO + přepočet indexů (Release není podepsaný):
#     - user-setup-udeb: vlastní text u hesla roota
#     - shim-signed-common: během instalace se neptat „Zakázat UEFI Secure Boot?“ (klíč MOK řeší Holbox)
UDEB=$(xorriso -indev "$SRC" -find /pool/main/u/user-setup -name "user-setup-udeb_*.udeb" 2>/dev/null | tr -d "'" | head -1)
SHIM=$(xorriso -indev "$SRC" -find /pool/main/s/shim-signed -name "shim-signed-common_*.deb" 2>/dev/null | tr -d "'" | head -1)
[ -n "$UDEB" ] && [ -n "$SHIM" ] || { echo "v ISO chybí user-setup-udeb nebo shim-signed-common"; exit 1; }
DI=dists/trixie/main/debian-installer/binary-amd64
MA=dists/trixie/main/binary-amd64
mkdir -p t/$DI t/$MA "t$(dirname $UDEB)" "t$(dirname $SHIM)"
xorriso -osirrox on -indev "$SRC" -extract "$UDEB" orig.udeb -extract "$SHIM" orig-shim.deb -extract /dists/trixie/Release t/dists/trixie/Release \
    -extract /$DI/Packages.gz t/$DI/Packages.gz -extract /$MA/Packages.gz t/$MA/Packages.gz 2>/dev/null
chmod -R u+w t
python3 /root/holbox-iso/udeb_root_text.py orig.udeb "t$UDEB" >/dev/null
python3 /root/holbox-iso/deb_shim_quiet.py orig-shim.deb "t$SHIM" >/dev/null
PATCHED="$UDEB|$DI $SHIM|$MA" python3 - <<'PY'
import gzip, hashlib, os, re
H = lambda b, a: hashlib.new(a, b).hexdigest()
rel = "t/dists/trixie/Release"; r = open(rel).read()
for item in os.environ["PATCHED"].split():
    ud, idx = item.split("|")
    data = open("t" + ud, "rb").read()
    pk = f"t/{idx}/Packages.gz"
    st = gzip.decompress(open(pk, "rb").read()).decode().split("\n\n")
    hit = 0
    for i, s in enumerate(st):
        if re.search(r"^Filename: %s$" % re.escape(ud.lstrip("/")), s, re.M):
            s = re.sub(r"^Size: .*$", "Size: %d" % len(data), s, flags=re.M)
            s = re.sub(r"^MD5sum: .*$", "MD5sum: " + H(data, "md5"), s, flags=re.M)
            s = re.sub(r"^SHA1: .*$", "SHA1: " + H(data, "sha1"), s, flags=re.M)
            s = re.sub(r"^SHA256: .*$", "SHA256: " + H(data, "sha256"), s, flags=re.M)
            st[i] = s; hit += 1
    assert hit == 1, f"{ud}: v {idx}/Packages nenalezen"
    plain = "\n\n".join(st).encode()
    gz = gzip.compress(plain, 9, mtime=0)
    open(pk, "wb").write(gz)
    rp = idx.split("dists/trixie/", 1)[1]
    for name, b in ((rp + "/Packages.gz", gz), (rp + "/Packages", plain)):
        for alg, n in (("md5", 32), ("sha1", 40), ("sha256", 64), ("sha512", 128)):
            r = re.sub(r"^ [0-9a-f]{%d} +\d+ %s$" % (n, re.escape(name)), " %s %16d %s" % (H(b, alg), len(b), name), r, flags=re.M)
open(rel, "w").write(r)
PY

# 3) Kontrolní součty změněných souborů (kontrola média v instalátoru) + mapování do nového ISO
MAP=()
cd t
for f in isolinux/gtk.cfg isolinux/txt.cfg isolinux/menu.cfg boot/grub/grub.cfg install.amd/gtk/initrd.gz $(ls boot/grub/theme/* | grep -v png) \
         dists/trixie/Release $DI/Packages.gz $MA/Packages.gz ${UDEB#/} ${SHIM#/}; do
    sed -i "s#^[0-9a-f]\{32\}  \./$f\$#$(md5sum "$f" | cut -d" " -f1)  ./$f#" md5sum.txt
    MAP+=(-map "$W/t/$f" "/$f")
done
cd ..

# 4) Offline balíčky pro funkce, které se doinstalovávají až na přání (iSCSI, UPS) – i se závislostmi jako malé
#    lokální repo /archa-offline; instalace ho zkopíruje na disk → funguje i bez internetu.
#    Home Assistant (QEMU, OVMF) záměrně NE – stahuje se až při instalaci aplikace (uživatel 5.11.: nechce ho v ISO)
OFFPK="python3-rtslib-fb nut-client nut-server nut-snmp"
OFF=$W/t/archa-offline
mkdir -p $OFF
apt-get update -qq 2>/dev/null || true
( cd $OFF
  for p in $(apt-cache depends --recurse --no-recommends --no-suggests --no-conflicts --no-breaks --no-replaces --no-enhances $OFFPK \
             | grep -E '^[a-z0-9]' | sort -u); do
      apt-get download -qq "$p" >/dev/null 2>&1 || true          # virtuální balíčky nejdou stáhnout – nevadí
  done
  dpkg-scanpackages -m . /dev/null > Packages 2>/dev/null && gzip -9kf Packages )
for p in $OFFPK; do grep -q "^Package: $p\$" $OFF/Packages || { echo "offline repo: chybí $p"; exit 1; }; done
echo "offline repo: $(ls $OFF/*.deb | wc -l) balíčků, $(du -sh $OFF | cut -f1)"
MAP+=(-map "$OFF" /archa-offline)
# sestavení ZFS s ukazatelem průběhu na konci instalace (preseed/late_command)
MAP+=(-map /root/holbox-iso/archa-zfs-build.sh /simple-cdd/archa-zfs-build.sh)

OUT=/srv/repo/public/iso
NAME=holbox-nas-home-$VER-amd64.iso
mkdir -p $OUT
TMP=$OUT/.$NAME.part
rm -f "$TMP"
xorriso -indev "$SRC" -outdev "$TMP" -boot_image any replay -volid "HOLBOX_NAS_${VER//./_}" \
    "${MAP[@]}" -map t/md5sum.txt /md5sum.txt -commit 2>&1 | grep -iE "^xorriso : (FAILURE|SORRY)|Writing to" || true

# Kontrola nového ISO – teprve funkční nahradí staré (jinak zůstává poslední funkční)
fail() { echo "ISO NEPROŠLO KONTROLOU: $*"; rm -f "$TMP"; exit 1; }
[ -s "$TMP" ] && [ "$(stat -c %s "$TMP")" -gt 400000000 ] || fail "chybí nebo je moc malé"
LIST=$(xorriso -indev "$TMP" -find /pool -name "*.deb" 2>/dev/null)
echo "$LIST" | grep -q "archa-nas_${VER}_all.deb" || fail "chybí archa-nas $VER"
echo "$LIST" | grep -q "archa-nas-theme_" || fail "chybí archa-nas-theme"
echo "$LIST" | grep -q "/zfs-dkms_" || fail "chybí zfs-dkms"
xorriso -indev "$TMP" -find /archa-offline -name "nut-client_*.deb" 2>/dev/null | grep -q nut-client || fail "chybí offline balíčky"
xorriso -indev "$TMP" -report_el_torito plain 2>/dev/null | grep -q "UEFI" || fail "chybí UEFI zavaděč"
xorriso -osirrox on -indev "$TMP" -extract /boot/grub/grub.cfg chk.cfg 2>/dev/null
grep -q "Instalovat Holbox NAS Home (česky)" chk.cfg || fail "nabídka není upravená"

mv -f "$TMP" "$OUT/$NAME"
find $OUT -maxdepth 1 \( -name 'archa-nas-home-*.iso' -o -name 'holbox-nas-home-*.iso' \) ! -name "$NAME" -delete
rm -f /root/holbox-iso/images/*.iso                    # mezivýsledek simple-cdd už není potřeba
cd $OUT && sha256sum holbox-nas-home-*.iso > SHA256SUMS
ls -la $OUT
