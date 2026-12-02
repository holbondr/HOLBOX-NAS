#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – uspávání pevných disků (HDD). Běží jako root (pomocník, systemd, udev).
  spindown.py info           – JSON: nastavení + seznam mechanických disků (a jestli uspávání podporují)
  spindown.py set <minuty>   – uloží nastavení (0 = nikdy, 10, 30, 60) a použije ho
  spindown.py apply [sdX]    – nastaví dobu nečinnosti mechanickým diskům (po startu; s názvem jen zapojenému disku).
                               Spící disky se nebudí (příkaz pro časovač by je roztočil) – jen při změně nastavení (set).
Mechanický disk = SMART hlásí otáčky (rotation_rate > 0). Příznak „rotational“ z jádra nestačí – USB rámečky
ho hlásí i u SSD a flashek. SSD, NVMe, flash a virtuální disky se nastavení netýká."""
import fcntl
import glob
import json
import os
import re
import subprocess
import sys
import time

CONF = "/var/lib/archa-nas/spindown.json"          # {"minutes": 0|10|30|60}
STATE = "/var/lib/archa-nas/spindown-state.json"   # výsledek posledního použití (pro web)
CHOICES = (0, 10, 30, 60)
HDPARM_S = {0: 0, 10: 120, 30: 241, 60: 242}       # hdparm -S: 1–240 = ×5 s, 241–251 = (n−240)×30 min
HDIDLE_CONF = "/etc/default/hd-idle"               # záloha pro disky, kde hdparm -S nejde (USB rámečky, SAS/SCSI)


def sh(*a, timeout=30):
    try:
        p = subprocess.run(list(a), capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, "", str(e)


def load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, data):
    with open(path + ".tmp", "w") as f:
        json.dump(data, f, indent=1)
    os.chmod(path + ".tmp", 0o644)
    os.replace(path + ".tmp", path)


def minutes():
    m = load(CONF, {}).get("minutes", 0)
    return m if m in CHOICES else 0


def system_disks():
    """Disky, na kterých je systém (/, /boot, rpool/bpool) – ty se neuspávají."""
    out = set()
    rc, o, _ = sh("lsblk", "-J", "-o", "NAME,PKNAME,MOUNTPOINTS,FSTYPE,LABEL")
    try:
        devs = json.loads(o).get("blockdevices", [])
    except ValueError:
        return out

    def walk(n, root):
        mps = [m for m in (n.get("mountpoints") or []) if m]
        if any(m in ("/", "/boot", "/boot/efi") for m in mps) or (n.get("fstype") == "zfs_member" and n.get("label") in ("rpool", "bpool")):
            out.add(root)
        for c in n.get("children") or []:
            walk(c, root)
    for d in devs:
        walk(d, d["name"])
    return out


def hdds():
    """Mechanické datové disky: [{dev, model, serial, size}]. smartctl -n standby spící disk nebudí."""
    sysd = system_disks()
    res = []
    for p in sorted(glob.glob("/sys/block/sd*")):
        name = os.path.basename(p)
        if name in sysd:
            continue
        dev = "/dev/" + name
        rc, o, _ = sh("smartctl", "-n", "standby", "-i", "-j", dev)
        try:
            j = json.loads(o or "{}")
        except ValueError:
            j = {}
        # spí? – jen ze zpráv smartctl (celý JSON obsahuje i argv „-n standby“, to by sedělo na každý disk)
        asleep = bool(rc & 2) and "standby" in json.dumps((j.get("smartctl") or {}).get("messages") or []).lower()
        if (j.get("rotation_rate") or 0) <= 0 and not asleep:   # SSD / flash / čtečka karet bez média → ne
            continue
        model = " ".join(str(x) for x in (j.get("model_name"), j.get("scsi_vendor"), j.get("scsi_model_name"), j.get("scsi_product")) if x).upper()
        if any(x in model for x in ("QEMU", "VBOX", "VIRTUAL", "VMWARE")):   # virtuální disk (VMware hlásí 15000 ot./min) – nemá co uspat
            continue
        rot = open(f"/sys/block/{name}/queue/rotational").read().strip() if os.path.exists(f"/sys/block/{name}/queue/rotational") else ""
        if asleep and rot == "0":                  # USB rámeček hlásí „spí“ i u SSD – jádro ví, že se netočí
            continue
        res.append({"dev": dev, "model": j.get("model_name") or j.get("scsi_model_name") or "",
                    "serial": j.get("serial_number") or "", "rpm": j.get("rotation_rate") or 0,
                    "size": (j.get("user_capacity") or {}).get("bytes") or 0, "standby": asleep})
    return res


def byid(dev):
    """Stálé jméno disku pro hd-idle (sdX se po přepojení mění)."""
    name = os.path.basename(dev)
    links = [p for p in glob.glob("/dev/disk/by-id/*") if not re.search(r"-part\d+$", p) and os.path.basename(os.path.realpath(p)) == name]
    for pre in ("ata-", "scsi-", "usb-", "nvme-", "wwn-"):
        for p in sorted(links):
            if os.path.basename(p).startswith(pre):
                return p
    return dev


def hd_idle(devs, secs):
    """Disky, kterým časovač nejde nastavit přímo (hdparm), uspává služba hd-idle: sleduje nečinnost a disk zastaví
    příkazem SCSI/ATA, který projde i USB převodníkem. Bez takových disků (nebo „nikdy“) je služba vypnutá."""
    if not os.path.exists("/usr/sbin/hd-idle"):
        return False
    if devs and secs:
        opts = "-i 0 -s 1 " + " ".join(f"-a {b} -i {secs}" for b in sorted({byid(d) for d in devs}))   # pevné pořadí = beze změny bez restartu   # -s 1 = jméno přeložit při každé kontrole
        conf = f'# Spravuje Holbox NAS (spindown.py) – neupravovat ručně\nSTART_HD_IDLE=true\nHD_IDLE_OPTS="{opts}"\n'
    else:
        conf = "# Spravuje Holbox NAS (spindown.py) – neupravovat ručně\nSTART_HD_IDLE=false\nHD_IDLE_OPTS=\"-i 0\"\n"
    old = open(HDIDLE_CONF).read() if os.path.exists(HDIDLE_CONF) else ""
    changed = old != conf
    if changed:
        with open(HDIDLE_CONF + ".tmp", "w") as f:
            f.write(conf)
        os.replace(HDIDLE_CONF + ".tmp", HDIDLE_CONF)
    active = sh("systemctl", "is-active", "--quiet", "hd-idle.service")[0] == 0
    if devs and secs:
        if changed or not active:                 # restart jen při změně – vynuluje počítadla nečinnosti
            sh("systemctl", "enable", "hd-idle.service")
            sh("systemctl", "restart", "hd-idle.service")
    elif active or changed:
        sh("systemctl", "disable", "--now", "hd-idle.service")
    return True


def apply(only=None, wake=False):
    """only = jen tento disk (sdX, po zapojení); wake = i spící disky (uživatel změnil dobu)."""
    m = minutes()
    val = HDPARM_S[m]
    prev = load(STATE, {})
    prev_d = {x.get("dev"): x for x in prev.get("disks", [])} if prev.get("minutes") == m else {}
    st = {"minutes": m, "t": int(time.time()), "disks": []}
    found = hdds()
    if only:                                       # ostatní disky beze změny (jen pokud ještě existují)
        here = {d["dev"] for d in found}
        st["disks"] = [x for x in prev.get("disks", []) if x.get("dev") != "/dev/" + only and x.get("dev") in here]
        found = [d for d in found if d["dev"] == "/dev/" + only]
    for d in found:
        old = prev_d.get(d["dev"])
        if d["standby"] and not wake and old and old.get("serial") == d["serial"]:
            st["disks"].append(dict(old, standby=True))     # spí → nebudit, platí poslední nastavení
            continue
        rc, o, e = sh("hdparm", "-S", str(val), d["dev"])
        ok = rc == 0 and "bad/missing sense" not in (o + e) and "not supported" not in (o + e).lower()
        st["disks"].append(dict(d, ok=ok, method="hdparm" if ok else "",
                                err="" if ok else (e or o).strip().splitlines()[-1][:160] if (e or o).strip() else "nepodporuje"))
    fallback = [x["dev"] for x in st["disks"] if x.get("method") != "hdparm"]
    if hd_idle(fallback if m else [], m * 60):
        for x in st["disks"]:
            if x.get("method") != "hdparm":
                x.update(ok=True, method="hd-idle" if m else "", err="")
    if not m:                                      # „nikdy“ – není co nastavovat, žádné varování
        for x in st["disks"]:
            x.update(ok=True, err="")
    save(STATE, st)
    return st


def main(a):
    cmd = a[0] if a else ""
    lock = open("/run/archa-spindown.lock", "w")       # souběh: start + zapojení disku + web
    fcntl.flock(lock, fcntl.LOCK_EX)
    if cmd == "info":
        st = load(STATE, {})
        print(json.dumps({"minutes": minutes(), "choices": list(CHOICES), "disks": st.get("disks", []), "t": st.get("t")}, ensure_ascii=False))
        return 0
    if cmd == "set":
        try:
            m = int(a[1])
        except (IndexError, ValueError):
            m = -1
        if m not in CHOICES:
            print(json.dumps({"ok": False, "error": "neplatná doba"}))
            return 1
        save(CONF, {"minutes": m})
        st = apply(wake=True)
        print(json.dumps({"ok": True, "minutes": m, "disks": st["disks"]}, ensure_ascii=False))
        return 0
    if cmd == "apply":
        only = a[1] if len(a) > 1 else None
        if only and not re.fullmatch(r"sd[a-z]+", only):
            return 2
        apply(only)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
