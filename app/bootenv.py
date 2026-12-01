#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – systém na ZFS (jen root).

convert   první start po instalaci z ISO (archa-nas-zfsroot.service): přestěhuje systém z dočasného ext4
          do poolů bpool (zavaděč, jádra – funkce čitelné GRUBem) a rpool (systém), nastaví GRUB a restartuje.
          Do restartu běží systém dál z ext4 – když cokoli selže, zůstane funkční a chyba je v logu a ve zvonečku.
          V GRUBu zůstává záchranná položka „dočasný instalační systém“ (ext4) pro případ, že by ZFS nenaběhl.

Stavy systému (boot environments):
snapshot [důvod] stav systému teď (apt hook před každou instalací balíčků; nejvýš 1× za 10 min, drží se 10)
list             stavy (JSON pro web)
grub             položky GRUB „Předchozí stavy systému“ (volá /etc/grub.d/41_archa_stavy)
boot             po startu (archa-nas-bootenv.service): /boot podle běžícího stavu; běží-li předchozí stav
                 (návrat z webu nebo automatický po nepovedeném startu) → ponechat ho natrvalo
arm              před restartem po aktualizaci: výchozí start = stav před aktualizací (nový se zkusí 1×)
confirm          po úspěšném startu: výchozí start zase normální (kernelcheck after-boot)
return <stav>    návrat z webu: příští start do stavu, ten se pak ponechá

Rozložení: rpool/ROOT/<stav>   systém (/), canmount=noauto – stav systému = boot environment
           bpool/BOOT/<stav>   /boot
           rpool/var/log       logy (společné pro všechny stavy, při návratu se nevracejí)"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

LOG = "/var/log/archa-nas-zfsroot.log"
PENDING = "/etc/archa-nas/zfsroot-pending"
DONE = "/etc/archa-nas/zfsroot.json"
EVENTS_IN = "/var/lib/archa-nas/events-in.jsonl"
NEW = "/mnt/archa-root"
BE = "archa"
BPOOL, RPOOL = "bpool", "rpool"

BPOOL_UNIT = """[Unit]
Description=Holbox NAS – import poolu bpool (/boot)
DefaultDependencies=no
Before=zfs-import-scan.service
Before=zfs-import-cache.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/sbin/zpool import -N -o cachefile=none bpool
# bpool nesmí být v zpool.cache (jinak by ho zfs-import-cache importoval s chybou dřív)
ExecStartPre=-/bin/mv /etc/zfs/zpool.cache /etc/zfs/preboot_zpool.cache
ExecStartPost=-/bin/mv /etc/zfs/preboot_zpool.cache /etc/zfs/zpool.cache

[Install]
WantedBy=zfs-import.target
"""


def log(msg):
    line = f"{time.strftime('%F %T')} {msg}"
    print(line, flush=True)
    try:
        with open(LOG, "a") as f:
            f.write(line + "\n")
    except OSError:
        pass


def sh(*argv, check=True, input=None):
    p = subprocess.run(argv, capture_output=True, text=True, input=input)
    if check and p.returncode:
        raise RuntimeError(f"{' '.join(argv[:4])}: {(p.stderr or p.stdout).strip()[-400:]}")
    return p.stdout


def event(level, title, text=""):
    try:
        os.makedirs(os.path.dirname(EVENTS_IN), exist_ok=True)
        with open(EVENTS_IN, "a") as f:
            f.write(json.dumps({"src": "zfsroot", "level": level, "title": title, "text": text, "t": int(time.time())},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass


DEVS = "/etc/archa-nas/zfsroot-devs.json"     # oddíly pro bpool/rpool – zapamatované před prvním mazáním (opakování)


def fstab_dev(mp):
    """Zařízení (by-partuuid) a UUID souborového systému pro místo z /etc/fstab."""
    saved = (json.load(open(DEVS)) if os.path.exists(DEVS) else {}).get(mp)
    if saved and os.path.exists(saved[0]):
        return saved[0], os.path.realpath(saved[0])
    src = sh("findmnt", "-no", "SOURCE", mp, check=False).strip() or sh("findmnt", "-sno", "SOURCE", mp, check=False).strip()
    if src.startswith("UUID="):
        src = sh("blkid", "-U", src[5:]).strip()
    need(src.startswith("/dev/"), f"{mp}: nenalezeno zařízení")
    pu = sh("blkid", "-s", "PARTUUID", "-o", "value", src).strip()
    need(pu, f"{mp}: oddíl bez PARTUUID")
    return f"/dev/disk/by-partuuid/{pu}", src


def splash(cs, en):
    """Text pod logem úvodní obrazovky (Plymouth) – jazyk podle instalace."""
    loc = open("/etc/default/locale").read() if os.path.exists("/etc/default/locale") else ""
    subprocess.run(["plymouth", "display-message", "--text=" + (cs if "cs_" in loc else en)], capture_output=True)


def need(c, msg):
    if not c:
        raise RuntimeError(msg)


def strip_fstab(path, drop):
    lines = open(path).read().splitlines()
    keep = [l for l in lines if not (l.split() and not l.startswith("#") and len(l.split()) > 1 and l.split()[1] in drop)]
    with open(path, "w") as f:
        f.write("\n".join(keep) + "\n")


def chroot(*argv):
    return sh("chroot", NEW, *argv)


def cleanup_mounts():
    for m in ("boot/efi", "sys", "proc", "dev"):
        subprocess.run(["umount", "-R", "-l", f"{NEW}/{m}"], capture_output=True)


MOK_REBOOTED = "/etc/archa-nas/mok-rebooted"


def mok_wait():
    """Secure Boot odmítl modul ZFS (UEFI nezná klíč DKMS): připravit zápis klíče (MOK), ukázat návod a jednou
    restartovat do modré obrazovky MokManageru. Přesun na ZFS počká (zfsroot-pending zůstává) a proběhne při
    startu po potvrzení klíče. Jen jeden automatický restart – kdo obrazovku propásne, dokončí to z Přehledu."""
    import mok
    if not mok.secure_boot():
        return False
    try:
        st = mok.do_import()
    except RuntimeError as e:
        log(f"Secure Boot: klíč modulu ZFS nejde připravit: {e}")
        return False                                  # → běžná chyba přesunu (modprobe selže) s hláškou
    log(f"Secure Boot: modul ZFS čeká na potvrzení klíče (MOK, stav {st})")
    first = not os.path.exists(MOK_REBOOTED)
    event("warn", "Secure Boot: potvrď klíč modulu ZFS",
          "Při startu se objeví modrá obrazovka „Perform MOK management“: stiskni klávesu → Enroll MOK → Continue → Yes → "
          f"heslo {mok.MOK_PASSWORD} → Reboot. Pak se systém dokončí (přesun na ZFS). Návod i tlačítko jsou na Přehledu.")
    if first:
        open(MOK_REBOOTED, "w").close()
        for left in range(45, 0, -1):
            splash(f"Secure Boot: po restartu jednou potvrď klíč modulu ZFS\nNa modré obrazovce stiskni klávesu → Enroll MOK → Continue → Yes\n"
                   f"heslo: {mok.MOK_PASSWORD} → Reboot\n\nRestart za {left} s",
                   f"Secure Boot: confirm the ZFS module key once after the restart\nOn the blue screen press a key → Enroll MOK → Continue → Yes\n"
                   f"password: {mok.MOK_PASSWORD} → Reboot\n\nRestarting in {left} s")
            time.sleep(1)
        subprocess.run(["systemctl", "reboot", "--no-block"])
    else:
        splash("Secure Boot: klíč modulu ZFS není potvrzený\nDokonči to na Přehledu ve webové správě NASu",
               "Secure Boot: the ZFS module key is not confirmed\nFinish it on the Overview page of the NAS web administration")
    return True


def convert():
    if not os.path.exists(PENDING):
        print("není co dělat (systém už je na ZFS nebo nevznikl z ISO s místy pro ZFS)")
        return 0
    log("=== přesun systému na ZFS – start")
    if subprocess.run(["modprobe", "zfs"], capture_output=True).returncode and mok_wait():
        return 0
    splash("Připravuji systém na ZFS… (asi minuta, nevypínejte)", "Preparing the system on ZFS… (about a minute, do not switch off)")
    sh("modprobe", "zfs")
    if not os.path.exists("/etc/hostid"):
        sh("zgenhostid")
    bdev, braw = fstab_dev("/archa-bpool")
    rdev, rraw = fstab_dev("/archa-rpool")
    root_src = sh("findmnt", "-no", "SOURCE", "/").strip()
    root_uuid = sh("blkid", "-s", "UUID", "-o", "value", root_src).strip()
    log(f"bpool → {braw}, rpool → {rraw}, dočasný systém {root_src}")

    # opakovaný pokus po chybě: pooly z minula (jen naše, na stejných oddílech) zrušit
    for pool, dev in ((RPOOL, rdev), (BPOOL, bdev)):
        if subprocess.run(["zpool", "list", pool], capture_output=True).returncode == 0:
            st = sh("zpool", "status", "-P", pool)
            need(os.path.realpath(dev) in [os.path.realpath(x) for x in re.findall(r"(/dev/\S+)", st)]
                 or dev in st, f"pool {pool} už existuje na jiném disku – nesahám na něj")
            log(f"ruším nedokončený {pool} z minulého pokusu")
            cleanup_mounts()
            sh("zpool", "destroy", "-f", pool)

    with open(DEVS, "w") as f:
        json.dump({"/archa-bpool": [bdev], "/archa-rpool": [rdev]}, f)
    for mp in ("/archa-bpool", "/archa-rpool"):
        subprocess.run(["umount", mp], capture_output=True)
    # dočasný systém (ext4) bez míst /archa-*: po smazání oddílů by jinak jejich připojení při startu selhalo → emergency mode
    strip_fstab("/etc/fstab", {"/archa-bpool", "/archa-rpool"})
    for dev in (bdev, rdev):
        sh("wipefs", "-a", dev)
    os.makedirs(NEW, exist_ok=True)

    common = ["-f", "-o", "ashift=12", "-o", "autotrim=on", "-O", "acltype=posixacl", "-O", "xattr=sa",
              "-O", "compression=lz4", "-O", "normalization=formD", "-O", "relatime=on", "-O", "canmount=off", "-R", NEW]
    sh("zpool", "create", *common, "-o", "compatibility=grub2", "-o", "cachefile=none", "-O", "devices=off",
       "-O", "mountpoint=/boot", BPOOL, bdev)
    sh("zpool", "create", *common, "-O", "dnodesize=auto", "-O", "mountpoint=/", RPOOL, rdev)
    sh("zfs", "create", "-o", "canmount=off", "-o", "mountpoint=none", f"{RPOOL}/ROOT")
    sh("zfs", "create", "-o", "canmount=off", "-o", "mountpoint=none", f"{BPOOL}/BOOT")
    sh("zfs", "create", "-o", "canmount=noauto", "-o", "mountpoint=/", f"{RPOOL}/ROOT/{BE}")
    sh("zfs", "mount", f"{RPOOL}/ROOT/{BE}")
    sh("zfs", "create", "-o", "mountpoint=/boot", f"{BPOOL}/BOOT/{BE}")
    sh("zfs", "create", "-o", "canmount=off", f"{RPOOL}/var")
    sh("zfs", "create", f"{RPOOL}/var/log")
    sh("zpool", "set", f"bootfs={RPOOL}/ROOT/{BE}", RPOOL)
    log("pooly a datasety vytvořeny, kopíruji systém…")

    p = subprocess.run(["rsync", "-aHAXx", "--numeric-ids", "--exclude=/archa-bpool/*", "--exclude=/archa-rpool/*",
                        f"--exclude={NEW}", "--exclude=/lost+found", "/", NEW + "/"], capture_output=True, text=True)
    need(p.returncode in (0, 24), f"rsync: {(p.stderr or p.stdout).strip()[-400:]}")   # 24 = soubor zmizel (logy, apt)
    log("systém zkopírován" + (" (některé soubory během kopírování zmizely – nevadí)" if p.returncode == 24 else ""))

    # nový systém: fstab bez ext4 kořene a dočasných míst, import bpool, GRUB a initramfs pro ZFS
    strip_fstab(f"{NEW}/etc/fstab", {"/", "/archa-bpool", "/archa-rpool"})
    # EFI oddíl až po připojení ZFS: jinak ho /boot z bpool (zfs-mount) překryje a není kam zapsat zavaděč
    lines = open(f"{NEW}/etc/fstab").read().splitlines()
    for i, l in enumerate(lines):
        f = l.split()
        if len(f) >= 4 and not l.startswith("#") and f[1] == "/boot/efi" and "zfs-mount" not in f[3]:
            f[3] += ",x-systemd.after=zfs-mount.service"
            lines[i] = "\t".join(f)
    with open(f"{NEW}/etc/fstab", "w") as fh:
        fh.write("\n".join(lines) + "\n")
    for d in ("archa-bpool", "archa-rpool"):
        try:
            os.rmdir(f"{NEW}/{d}")
        except OSError:
            pass
    with open(f"{NEW}/etc/systemd/system/zfs-import-bpool.service", "w") as f:
        f.write(BPOOL_UNIT)
    os.makedirs(f"{NEW}/etc/systemd/system/zfs-import.target.wants", exist_ok=True)
    link = f"{NEW}/etc/systemd/system/zfs-import.target.wants/zfs-import-bpool.service"
    if not os.path.lexists(link):
        os.symlink("/etc/systemd/system/zfs-import-bpool.service", link)
    sh("zpool", "set", "cachefile=/etc/zfs/zpool.cache", RPOOL)
    os.makedirs(f"{NEW}/etc/zfs", exist_ok=True)
    if os.path.exists("/etc/zfs/zpool.cache"):
        shutil.copy2("/etc/zfs/zpool.cache", f"{NEW}/etc/zfs/zpool.cache")
    shutil.copy2("/etc/hostid", f"{NEW}/etc/hostid")
    os.makedirs(f"{NEW}/etc/default/grub.d", exist_ok=True)
    with open(f"{NEW}/etc/default/grub.d/archa-zfs.cfg", "w") as f:
        # kořen = aktivní stav (vlastnost bootfs); 10_linux ho bere z připojení, které je po ponechání stavu
        # (přejmenování za běhu) do restartu zastaralé – tento parametr je na příkazové řádce poslední, platí on
        f.write("# Holbox NAS – systém na ZFS (bootenv.py). Kořen = aktivní stav systému (bootfs poolu rpool).\n"
                f'GRUB_CMDLINE_LINUX="$GRUB_CMDLINE_LINUX root=ZFS=$(zpool get -H -o value bootfs {RPOOL} 2>/dev/null || echo {RPOOL}/ROOT/{BE})"\n')
    # záchrana: start z dočasného instalačního systému (ext4), kdyby ZFS nenaběhl
    with open(f"{NEW}/etc/grub.d/42_archa_zachrana", "w") as f:
        f.write(f"""#!/bin/sh
cat <<'G'
menuentry 'Holbox NAS – záchranný start (dočasný instalační systém, ext4)' --id archa-zachrana {{
    insmod part_gpt
    insmod ext2
    search --no-floppy --fs-uuid --set=root {root_uuid}
    linux /vmlinuz root=UUID={root_uuid} ro
    initrd /initrd.img
}}
G
""")
    os.chmod(f"{NEW}/etc/grub.d/42_archa_zachrana", 0o755)
    for m in ("dev", "proc", "sys"):
        sh("mount", "--rbind", f"/{m}", f"{NEW}/{m}")
        sh("mount", "--make-rslave", f"{NEW}/{m}")
    os.makedirs(f"{NEW}/boot/efi", exist_ok=True)
    sh("mount", "--bind", "/boot/efi", f"{NEW}/boot/efi")
    try:
        log("initramfs se ZFS…")
        chroot("update-initramfs", "-u", "-k", "all")
        need(chroot("grub-probe", "/boot").strip() == "zfs", "GRUB nerozpozná /boot na ZFS")
        log("zavaděč…")
        chroot("grub-install", "--target=x86_64-efi", "--efi-directory=/boot/efi", "--bootloader-id=debian", "--recheck", "--no-floppy")
        chroot("update-grub")
        cfg = open(f"{NEW}/boot/grub/grub.cfg").read()
        need(f"root=ZFS={RPOOL}/ROOT/{BE}" in cfg, "grub.cfg nemá kořen na ZFS")
    finally:
        cleanup_mounts()

    for p in (PENDING, f"{NEW}{PENDING}", DEVS, f"{NEW}{DEVS}"):
        try:
            os.remove(p)
        except OSError:
            pass
    for p in ("/etc/systemd/system/multi-user.target.wants/archa-nas-zfsroot.service",
              f"{NEW}/etc/systemd/system/multi-user.target.wants/archa-nas-zfsroot.service"):
        try:
            os.remove(p)
        except OSError:
            pass
    with open(f"{NEW}{DONE}", "w") as f:
        json.dump({"converted": int(time.time()), "be": BE, "rescue_uuid": root_uuid, "bpool": braw, "rpool": rraw}, f)
    # odpojit (nepovinné – po restartu se pooly naimportují i bez exportu, hostid je stejné)
    for ds in (f"{BPOOL}/BOOT/{BE}", f"{RPOOL}/var/log", f"{RPOOL}/ROOT/{BE}"):
        subprocess.run(["zfs", "umount", ds], capture_output=True)
    subprocess.run(["umount", "-R", NEW], capture_output=True)
    for pool in (BPOOL, RPOOL):
        if subprocess.run(["zpool", "export", pool], capture_output=True).returncode:
            log(f"{pool} se nepodařilo odpojit (nevadí – naimportuje se při startu)")
    log("=== hotovo – restartuji do systému na ZFS")
    splash("Hotovo – restartuji…", "Done – restarting…")
    return 0


# ------------------------------------------------------------------ stavy systému

PREFIX = "stav-"
KEEP = 10
MIN_GAP = 600
BPOOL_MAX = 70                     # % – bpool (1,2 GB) drží jádra a initramfs každého stavu; nad tím mazat nejstarší stavy
FLAG = "org.archa:navrat"          # vlastnost na rpool (mimo stavy): návrat vyžádaný z webu
MENU = "archa-stavy"


def zfs_root():
    """Běžící stav: (pool/ROOT/jméno, jméno) nebo (None, None), když systém není na ZFS."""
    src = sh("findmnt", "-no", "SOURCE,FSTYPE", "/", check=False).split()
    if len(src) == 2 and src[1] == "zfs" and src[0].startswith(f"{RPOOL}/ROOT/"):
        ds = src[0]
        if subprocess.run(["zfs", "list", ds], capture_output=True).returncode:   # přejmenovaný za běhu (ponechaný stav)
            ds = sh("zpool", "get", "-H", "-o", "value", "bootfs", RPOOL, check=False).strip()
        return ds, ds.split("/")[-1]
    return None, None


def zget(prop, ds):
    return sh("zfs", "get", "-H", "-o", "value", prop, ds, check=False).strip()


def states(be=None):
    """Stavy = snapshoty rpool/ROOT/<be>@stav-* (nejnovější první), které mají i kopii /boot."""
    be = be or zfs_root()[1]
    if not be:
        return []
    out = []
    # mazat stavy bez kopie /boot jen když je bpool opravdu naimportovaný a má BOOT/<be> – jinak (bpool se nenaimportoval)
    # by pouhé otevření stránky Stavy systému smazalo všechny stavy právě ve chvíli, kdy jsou potřeba
    bpool_ok = subprocess.run(["zfs", "list", f"{BPOOL}/BOOT/{be}"], capture_output=True).returncode == 0
    for line in sh("zfs", "list", "-Hp", "-t", "snapshot", "-o", "name,creation,used,org.archa:popis", "-s", "creation",
                   f"{RPOOL}/ROOT/{be}", check=False).splitlines():
        n, t, used, popis = (line.split("\t") + ["", "", "", ""])[:4]
        snap = n.split("@", 1)[1] if "@" in n else ""
        if snap.startswith(PREFIX):
            boot = subprocess.run(["zfs", "list", f"{BPOOL}/BOOT/{be}_{snap}"], capture_output=True).returncode == 0
            if not boot:          # stav, ze kterého se vrátilo (jeho /boot je teď hlavní) – už nejde spustit
                # právě vznikající stav (snapshot je, kopie /boot ještě ne) nemazat – výpis může běžet souběžně s cmd_snapshot
                if bpool_ok and time.time() - int(t or 0) > 300:
                    subprocess.run(["zfs", "destroy", f"{RPOOL}/ROOT/{be}@{snap}"], capture_output=True)   # jde, až zmizí odložený stav
                continue
            out.append({"name": snap, "t": int(t), "used": int(used) if used.isdigit() else 0,
                        "popis": "" if popis == "-" else popis, "boot": True})
    return out[::-1]


def update_grub():
    subprocess.run(["update-grub"], capture_output=True)


ESPENV = "/boot/efi/EFI/debian/archaenv"     # příští / výchozí start (GRUB zapisuje jen na FAT, ne na ZFS)


def zfs_boot():
    return sh("stat", "-f", "-c", "%T", "/boot", check=False).strip() == "zfs"


def espenv(**kv):
    if not os.path.exists(ESPENV):
        sh("grub-editenv", ESPENV, "create")
    for k, v in kv.items():
        if v:
            sh("grub-editenv", ESPENV, "set", f"{k}={v}")
        else:
            subprocess.run(["grub-editenv", ESPENV, "unset", k], capture_output=True)


def grub_next(entry):
    """Příští start jen jednou (grub-reboot neumí na ZFS smazat next_entry → smyčka)."""
    if zfs_boot():
        espenv(archa_next=entry)
    else:
        sh("grub-reboot", entry)


def grub_default(entry):
    sh("grub-set-default", entry)
    if zfs_boot():
        espenv(archa_default=entry)


def cmd_snapshot(popis="", force=False):
    ds, be = zfs_root()
    if not be:
        return 0
    st = states(be)
    if st and not force and time.time() - st[0]["t"] < MIN_GAP:
        return 0
    snap = PREFIX + time.strftime("%Y%m%d-%H%M%S")
    popis = re.sub(r"[^\w .,:()/+-]", "", popis, flags=re.U)[:60] or "ručně"
    sh("zfs", "snapshot", "-o", f"org.archa:popis={popis}", f"{RPOOL}/ROOT/{be}@{snap}")
    sh("zfs", "snapshot", f"{BPOOL}/BOOT/{be}@{snap}")
    # kopie /boot stavu jako klon (GRUB čte jádro jen z datasetu, ne ze snapshotu); sdílí data → skoro nic nezabere
    sh("zfs", "clone", "-o", "canmount=noauto", "-o", "mountpoint=/boot", f"{BPOOL}/BOOT/{be}@{snap}", f"{BPOOL}/BOOT/{be}_{snap}")
    for old in states(be)[KEEP:]:
        drop_state(be, old["name"])
    # místo na bpool: počet stavů nestačí – každý drží svoje jádra a initramfs; nechat aspoň 2 nejnovější
    st = states(be)
    while len(st) > 2 and bpool_cap() >= BPOOL_MAX:
        old = st.pop()
        drop_state(be, old["name"])
        try:                                                                  # uvolnění místa je asynchronní
            subprocess.run(["zpool", "wait", "-t", "free", BPOOL], capture_output=True, timeout=120)
        except subprocess.TimeoutExpired:
            break
        print(f"bpool zaplněný – smazán nejstarší stav {old['name']}")
    update_grub()
    print(f"stav systému {snap} ({popis})")
    return 0


def bpool_cap():
    v = sh("zpool", "list", "-Hp", "-o", "cap", BPOOL, check=False).strip()
    return int(v) if v.isdigit() else 0


def drop_state(be, snap):
    for ds in (f"{BPOOL}/BOOT/{be}_{snap}", f"{RPOOL}/ROOT/{be}_{snap}"):
        subprocess.run(["zfs", "destroy", "-r", ds], capture_output=True)
    subprocess.run(["zfs", "destroy", f"{BPOOL}/BOOT/{be}@{snap}"], capture_output=True)
    subprocess.run(["zfs", "destroy", f"{RPOOL}/ROOT/{be}@{snap}"], capture_output=True)


def cmd_grub():
    """Podnabídka GRUB se stavy (výstup pro /etc/grub.d/41_archa_stavy)."""
    ds, be = zfs_root()
    st = [x for x in states(be) if x["boot"]] if be else []
    if not st:
        return 0
    uuid = sh("grub-probe", "--target=fs_uuid", "/boot", check=False).strip()
    out = []
    for x in st:
        bds = f"{BPOOL}/BOOT/{be}_{x['name']}"
        mp = f"/run/archa-stav-{x['name']}"
        os.makedirs(mp, exist_ok=True)
        k = None
        if subprocess.run(["mount", "-t", "zfs", "-o", "ro,zfsutil", bds, mp], capture_output=True).returncode == 0:
            ks = sorted(glob.glob(f"{mp}/vmlinuz-*"), key=lambda p: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", p)])
            # nejnovější jádro stavu, které má initrd i modul ZFS v systému stavu (/.zfs/snapshot/<stav>/lib/modules)
            mods = f"/.zfs/snapshot/{x['name']}/lib/modules"
            for kp in reversed(ks):
                kv = os.path.basename(kp)[8:]
                if os.path.exists(f"{mp}/initrd.img-{kv}") and (not os.path.isdir(mods) or any(
                        glob.glob(f"{mods}/{kv}/{d}/zfs.ko*") for d in ("updates/dkms", "extra", "kernel/zfs"))):
                    k = kv
                    break
            subprocess.run(["umount", mp], capture_output=True)
        try:
            os.rmdir(mp)
        except OSError:
            pass
        if not k:
            continue
        when = time.strftime("%d.%m.%Y %H:%M", time.localtime(x["t"]))
        title = f"{when} – {x['popis']}".replace("'", "")
        path = f"/BOOT/{be}_{x['name']}@"
        out.append(f"""    menuentry '{title}' --class archa $menuentry_id_option 'archa-{x["name"]}' {{
        insmod part_gpt
        insmod zfs
        search --no-floppy --fs-uuid --set=root {uuid}
        echo 'Holbox NAS: spouštím stav systému z {when}…'
        linux {path}/vmlinuz-{k} root=ZFS={RPOOL}/ROOT/{be}@{x["name"]} ro panic=10 quiet
        initrd {path}/initrd.img-{k}
    }}""")
    if out:
        print(f"submenu 'Holbox NAS – předchozí stavy systému' $menuentry_id_option '{MENU}' {{")
        print("\n".join(out))
        print("}")
    return 0


def keep_current(ds, be):
    """Běží klon stavu (rpool/ROOT/<hlavní>_<stav>) → ponechat natrvalo: klon povýšit a přejmenovat na hlavní jméno,
    dosavadní hlavní stav odložit jako <hlavní>-odlozeny-<čas> (smaže se s dalším úklidem)."""
    main_be, snap = be.split("_", 1)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for pool, kind in ((RPOOL, "ROOT"), (BPOOL, "BOOT")):
        cur, mainds = f"{pool}/{kind}/{be}", f"{pool}/{kind}/{main_be}"
        if subprocess.run(["zfs", "list", cur], capture_output=True).returncode:
            continue
        sh("zfs", "promote", cur)
        if subprocess.run(["zfs", "list", mainds], capture_output=True).returncode == 0:
            sh("zfs", "rename", "-u", mainds, f"{pool}/{kind}/{main_be}-odlozeny-{stamp}")
            sh("zfs", "set", "canmount=noauto", f"{pool}/{kind}/{main_be}-odlozeny-{stamp}")
        sh("zfs", "rename", "-u", cur, mainds)
    # klon z initramfs má mountpoint=none; -u = jen vlastnost, nepřepojovat (běží z něj systém)
    sh("zfs", "set", "-u", "mountpoint=/", f"{RPOOL}/ROOT/{main_be}")
    sh("zfs", "set", "-u", "canmount=noauto", f"{RPOOL}/ROOT/{main_be}")
    sh("zfs", "set", "-u", "mountpoint=/boot", f"{BPOOL}/BOOT/{main_be}")
    sh("zfs", "set", "-u", "canmount=on", f"{BPOOL}/BOOT/{main_be}")
    sh("zpool", "set", f"bootfs={RPOOL}/ROOT/{main_be}", RPOOL)
    # odložené stavy: nechat jen poslední
    for pool, kind in ((RPOOL, "ROOT"), (BPOOL, "BOOT")):
        old = sorted(l for l in sh("zfs", "list", "-H", "-o", "name", "-r", "-d", "1", f"{pool}/{kind}", check=False).split()
                     if "-odlozeny-" in l)
        for o in old[:-1]:
            subprocess.run(["zfs", "destroy", "-R", o], capture_output=True)
    return main_be, snap


def cmd_boot():
    """Po startu: odstranit pevný kořen z převodu, /boot podle běžícího stavu, ponechat stav po návratu."""
    ds, be = zfs_root()
    if not be:
        return 0
    if "_" not in be:
        return 0
    main_be, snap = be.split("_", 1)
    bds = f"{BPOOL}/BOOT/{be}"
    if subprocess.run(["zfs", "list", bds], capture_output=True).returncode == 0:
        subprocess.run(["umount", "/boot/efi"], capture_output=True)     # EFI je připojený uvnitř /boot
        subprocess.run(["umount", "/boot"], capture_output=True)
        sh("zfs", "mount", bds)
        subprocess.run(["mount", "/boot/efi"], capture_output=True)
    wanted = zget(f"{FLAG}", RPOOL)
    m = re.match(rf"{PREFIX}(\d{{4}})(\d\d)(\d\d)-(\d\d)(\d\d)", snap)
    when = f"{int(m.group(3))}.{int(m.group(2))}.{m.group(1)} {m.group(4)}:{m.group(5)}" if m else snap
    keep_current(ds, be)
    subprocess.run(["zfs", "inherit", FLAG, RPOOL], capture_output=True)
    update_grub()
    grub_default("0")
    if wanted == snap:
        event("warn", "Systém vrácen do předchozího stavu", f"NAS běží ve stavu {when} (návrat z webu). Data v poolech se nemění.")
    else:
        event("bad", "Nový stav systému nenaběhl – NAS se vrátil do předchozího",
              f"Po aktualizaci systém nenaběhl, proto se spustil stav {when} a NAS v něm zůstal. Data v poolech se nemění. "
              "Aktualizace se nabídne znovu.")
    return 0


def boot_time():
    try:
        for l in open("/proc/stat"):
            if l.startswith("btime "):
                return int(l.split()[1])
    except OSError:
        pass
    return 0


def cmd_arm():
    """Před restartem: záloha pro start = stav před změnou; běžný start jen 1× (grub-reboot).
    Jen když od posledního startu vznikl stav (apt hook před instalací balíčků) – obyčejný restart bez změny systému
    pojistku nepotřebuje a starý stav by při nepovedeném startu (výpadek proudu) vrátil systém o dny zpět.
    Vrací True, když je pojistka nastavená (kernelcheck pak nastaví zkoušku nového jádra sám)."""
    ds, be = zfs_root()
    st = [x for x in states(be) if x["boot"]] if be else []
    bt = boot_time()
    if not st or not bt or st[0]["t"] < bt:
        return False                                   # výchozí start (ověřené jádro) beze změny
    grub_default(f"{MENU}>archa-{st[0]['name']}")
    return True


def cmd_return(snap):
    ds, be = zfs_root()
    if not be or snap not in [x["name"] for x in states(be) if x["boot"]]:
        print("neznámý stav")
        return 1
    update_grub()
    sh("zfs", "set", f"{FLAG}={snap}", RPOOL)
    grub_next(f"{MENU}>archa-{snap}")
    return 0


def main(a):
    if os.geteuid() != 0:
        print("spusť jako root")
        return 2
    if a[:1] == ["snapshot"]:
        apt = a[1:] == ["apt"]
        return cmd_snapshot("před instalací balíčků" if apt else " ".join(a[1:]), force=bool(a[1:]) and not apt)
    if a[:1] == ["list"]:
        ds, be = zfs_root()
        print(json.dumps({"zfs": bool(be), "be": be, "states": states(be) if be else []}, ensure_ascii=False))
        return 0
    if a[:1] == ["grub"]:
        return cmd_grub()
    if a[:1] == ["boot"]:
        return cmd_boot()
    if a[:1] == ["arm"]:
        return 0 if cmd_arm() else 1
    if a[:1] == ["return"] and len(a) == 2:
        return cmd_return(a[1])
    if a[:1] == ["convert"]:
        try:
            rc = convert()
        except Exception as e:
            log(f"!!! CHYBA: {e}")
            splash("Přesun na ZFS se nepovedl – NAS běží dál z dočasného systému", "Moving to ZFS failed – the NAS keeps running from the temporary system")
            cleanup_mounts()
            event("bad", "Přesun systému na ZFS se nepovedl",
                  f"{e}. NAS běží dál z dočasného systému (ext4). Podrobnosti: {LOG}")
            return 1
        if rc == 0 and not os.path.exists(PENDING):
            # jen zařadit restart (Popen by systemd zabil s koncem této jednotky – KillMode=control-group)
            subprocess.run(["systemctl", "reboot", "--no-block"])
        return rc
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
