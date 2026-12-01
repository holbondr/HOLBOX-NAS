#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – TRIM pro SSD a rozlišení typu disků (HDD / SSD / NVMe). Běží jako root (pomocník, systemd, udev).
  trim.py info               – JSON: nastavení, disky (typ, TRIM), datové pooly (autotrim, stav trimu)
  trim.py apply [sdX]        – zjistí typy disků, USB adaptérům s ověřeným TRIMem ho zapne, poolům se SSD nastaví autotrim
  trim.py set auto|off       – auto = TRIM u SSD zapnutý (výchozí), off = vypnutý u všech datových poolů
  trim.py run [pool]         – úplný TRIM teď (bez názvu = všechny datové pooly se SSD; měsíční časovač)
  trim.py usbattr sdX        – (udev, při zapojení disku – ještě před importem poolů) ověřenému USB adaptéru zapne TRIM
  trim.py usbtest sdX        – vyzkouší, jestli USB adaptér propustí TRIM; JEN na prázdném disku (zapíše a smaže 3 MiB)
Typ disku = SMART (otáčky > 0 = HDD, 0 = SSD, NVMe zvlášť). Příznak „rotational“ z jádra nestačí – USB rámečky
ho u SSD často hlásí špatně. Mechanických disků se TRIM netýká (ZFS je přeskočí)."""
import fcntl
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import time

CONF = "/var/lib/archa-nas/trim.json"          # {"mode": "auto"|"off", "usb": {"174c:55aa": {"ok": bool, "t": …, "product": …, "err": …}}, "last_run": t}
STATE = "/var/lib/archa-nas/trim-state.json"   # výsledek posledního zjištění (čte web)
SYS_POOLS = ("rpool", "bpool")
TEST_MB = 1                                    # velikost každého ze 3 testovacích úseků (MiB)


def sh(*a, timeout=60, input=None):
    try:
        p = subprocess.run(list(a), capture_output=True, text=True, timeout=timeout, input=input)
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
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.chmod(path + ".tmp", 0o644)
    os.replace(path + ".tmp", path)


def conf():
    c = load(CONF, {})
    if c.get("mode") not in ("auto", "off"):
        c["mode"] = "auto"
    c.setdefault("usb", {})
    return c


def rd(p, default=""):
    try:
        with open(p) as f:
            return f.read().strip()
    except OSError:
        return default


def usb_ids(name):
    """USB adaptér disku: ("174c:55aa", "AXAGON External Enclosure") nebo ("", "")."""
    d = os.path.realpath(f"/sys/block/{name}/device")
    while d not in ("/", "/sys"):
        if os.path.isfile(os.path.join(d, "idVendor")):
            return f"{rd(d + '/idVendor')}:{rd(d + '/idProduct')}", (rd(d + "/manufacturer") + " " + rd(d + "/product")).strip()
        d = os.path.dirname(d)
    return "", ""


def prov_files(name):
    return glob.glob(f"/sys/block/{name}/device/scsi_disk/*/provisioning_mode")


def system_disks():
    out = set()
    rc, o, _ = sh("lsblk", "-J", "-o", "NAME,MOUNTPOINTS,FSTYPE,LABEL")
    try:
        devs = json.loads(o).get("blockdevices", [])
    except ValueError:
        return out

    def walk(n, root):
        mps = [m for m in (n.get("mountpoints") or []) if m]
        if any(m in ("/", "/boot", "/boot/efi") for m in mps) or (n.get("fstype") == "zfs_member" and n.get("label") in SYS_POOLS):
            out.add(root)
        for c in n.get("children") or []:
            walk(c, root)
    for d in devs:
        walk(d, d["name"])
    return out


def base(dev):
    p = os.path.realpath(dev)
    m = re.match(r"^/dev/(sd[a-z]+|vd[a-z]+|nvme\d+n\d+)", p)
    return m.group(1) if m else os.path.basename(p)


def pools():
    rc, o, _ = sh("zpool", "list", "-H", "-o", "name")
    return [p for p in o.split() if p not in SYS_POOLS] if rc == 0 else []


def pool_leaves(pool):
    """[(cesta, disk sdX, stav trimu)] z `zpool status -P -t`."""
    rc, o, _ = sh("zpool", "status", "-P", "-t", pool)
    out = []
    for ln in o.splitlines():
        m = re.match(r"^\s+(/dev/\S+)\s+\S+\s+\S+\s+\S+\s+\S+\s*(?:\((.*)\))?", ln)
        if m:
            out.append((m.group(1), base(m.group(1)), (m.group(2) or "").strip()))
    return out


def disk_kind(name, smart):
    """hdd / ssd / nvme / virt (virtuální disk) / unknown."""
    model = (smart.get("model_name") or smart.get("scsi_model_name") or rd(f"/sys/block/{name}/device/model")).upper()
    if "QEMU" in model or "VBOX" in model or "VIRTUAL" in model or name.startswith("vd"):
        return "virt"
    if name.startswith("nvme") or (smart.get("device") or {}).get("type") == "nvme":
        return "nvme"
    rr = smart.get("rotation_rate")
    if isinstance(rr, int):
        return "hdd" if rr > 0 else "ssd"
    rot = rd(f"/sys/block/{name}/queue/rotational")
    if smart.get("_standby"):                     # spí → nejspíš HDD; USB rámečky ale „spí“ i se SSD – jádro u nich hlásí 0
        return "ssd" if rot == "0" else "hdd"
    return "hdd" if rot == "1" else "ssd" if rot == "0" else "unknown"


def disks():
    sysd = system_disks()
    out = []
    names = sorted(os.path.basename(p) for p in glob.glob("/sys/block/sd*") + glob.glob("/sys/block/nvme*n*") + glob.glob("/sys/block/vd*"))
    for name in names:
        dev = "/dev/" + name
        rc, o, _ = sh("smartctl", "-n", "standby", "-i", "-j", dev)
        try:
            j = json.loads(o or "{}")
        except ValueError:
            j = {}
        if rc & 2 and "standby" in json.dumps((j.get("smartctl") or {}).get("messages") or []).lower():
            j["_standby"] = True
        kind = disk_kind(name, j)
        dmax = int(rd(f"/sys/block/{name}/queue/discard_max_bytes", "0") or 0)
        vidpid, product = usb_ids(name)
        prov = [rd(p) for p in prov_files(name)]
        ata_trim = (j.get("trim") or {}).get("supported")
        if kind == "hdd":
            trim = "hdd"                          # mechanický disk – TRIM nepotřebuje
        elif dmax > 0:
            trim = "usb-on" if vidpid and "unmap" in prov else "ok"
        elif vidpid and ata_trim is not False and kind in ("ssd", "unknown"):
            trim = "usb-blocked"                  # SSD ho umí, USB adaptér ho (zatím) nepropouští
        else:
            trim = "no"
        out.append({"dev": dev, "name": name, "serial": j.get("serial_number") or rd(f"/sys/block/{name}/device/serial"),
                    "model": j.get("model_name") or j.get("scsi_model_name") or rd(f"/sys/block/{name}/device/model"),
                    "kind": kind, "rpm": j.get("rotation_rate") if isinstance(j.get("rotation_rate"), int) else None,
                    "trim": trim, "ata_trim": ata_trim, "usb": vidpid, "usb_name": product,
                    "system": name in sysd, "standby": bool(j.get("_standby"))})
    return out


def usb_enable(ds, c, only=None):
    """Ověřeným USB adaptérům zapne TRIM (provisioning_mode=unmap) – jen SSD, které TRIM umí.
    Vrací názvy disků, kterým se TRIM právě zapnul."""
    changed = []
    for d in ds:
        if only and d["name"] != only:
            continue
        v = c["usb"].get(d["usb"]) if d["usb"] else None
        if d["trim"] == "usb-blocked" and v and v.get("ok") and d["ata_trim"]:
            for p in prov_files(d["name"]):
                try:
                    with open(p, "w") as f:
                        f.write("unmap")
                except OSError:
                    pass
            if int(rd(f"/sys/block/{d['name']}/queue/discard_max_bytes", "0") or 0) > 0:
                d["trim"] = "usb-on"
                changed.append(d["name"])
    return changed


def usbattr(name):
    """Rychlá varianta pro udev: bez zámku a bez procházení všech disků. Pool se importuje až po udev
    (systemd-udev-settle), takže ZFS disk otevře už s TRIMem."""
    vidpid, _ = usb_ids(name)
    v = conf()["usb"].get(vidpid) if vidpid else None
    if not (v and v.get("ok")):
        return
    rc, o, _ = sh("smartctl", "-n", "standby", "-i", "-j", "/dev/" + name, timeout=20)
    try:
        j = json.loads(o or "{}")
    except ValueError:
        return
    if (j.get("trim") or {}).get("supported") and j.get("rotation_rate") == 0:
        for f in prov_files(name):
            try:
                with open(f, "w") as fh:
                    fh.write("unmap")
            except OSError:
                pass


def reopen_stale(ds):
    """ZFS zjišťuje podporu TRIMu jen při otevření disku – pool importovaný dřív, než se adaptéru zapnul TRIM
    (start NASu, ověření adaptéru), ho hlásí „trim unsupported“. `zpool reopen` disky znovu otevře za chodu."""
    by = {d["name"]: d for d in ds}
    for p in pools():
        if any("unsupported" in st and by.get(b, {}).get("trim") in ("ok", "usb-on") for _, b, st in pool_leaves(p)):
            rc, so, _ = sh("zpool", "status", p)
            if "resilver in progress" not in so:
                sh("zpool", "reopen", p, timeout=120)


def pool_info(ds):
    by = {d["name"]: d for d in ds}
    out = []
    for p in pools():
        rc, o, _ = sh("zpool", "get", "-H", "-o", "value", "autotrim", p)
        leaves = pool_leaves(p)
        kinds = [by.get(b, {}).get("kind", "unknown") for _, b, _ in leaves]
        can = [path for path, b, _ in leaves if by.get(b, {}).get("trim") in ("ok", "usb-on")]
        done = [s for _, _, s in leaves if "completed" in s]
        never = sum(1 for _, b, st in leaves if by.get(b, {}).get("trim") in ("ok", "usb-on")
                    and "completed" not in st and not re.search(r"\d+% trimmed", st))   # „untrimmed“ nebo nic
        running = [s for _, _, s in leaves if re.search(r"\d+% trimmed, started", s)]
        last = done[0].split("completed at", 1)[-1].strip() if done else ""
        try:
            last_t = int(time.mktime(time.strptime(last, "%a %b %d %H:%M:%S %Y"))) if last else None
        except ValueError:
            last_t = None
        out.append({"name": p, "autotrim": o.strip() if rc == 0 else "?", "disks": len(leaves), "last_t": last_t,
                    "ssd": sum(k in ("ssd", "nvme") for k in kinds), "hdd": kinds.count("hdd"), "virt": kinds.count("virt"),
                    "trim_ok": len(can), "trim_usb_blocked": sum(by.get(b, {}).get("trim") == "usb-blocked" for _, b, _ in leaves),
                    "running": bool(running), "last": last, "untrimmed": never,
                    "leaves": [{"path": path, "name": b, "trim": by.get(b, {}).get("trim", ""), "state": s} for path, b, s in leaves]})
    return out


def apply(only=None):
    c = conf()
    ds = disks()
    usb_enable(ds, c, only)
    reopen_stale(ds)
    ps = pool_info(ds)
    for p in ps:
        want = "on" if c["mode"] == "auto" and p["trim_ok"] else "off"
        if c["mode"] == "off" or p["trim_ok"]:     # pool bez disku s TRIMem nechat být (HDD – ZFS by stejně nic nedělal)
            if p["autotrim"] != want:
                rc, _, e = sh("zpool", "set", f"autotrim={want}", p["name"])
                if rc == 0:
                    p["autotrim"] = want
    st = {"t": int(time.time()), "mode": c["mode"], "disks": ds, "pools": ps, "last_run": c.get("last_run"), "usb": c["usb"]}
    save(STATE, st)
    return st


def run(only=None):
    """Úplný TRIM poolů se SSD (jen disky, které ho propouštějí). ZFS ho dělá na pozadí."""
    c = conf()
    if c["mode"] != "auto" and not only:
        return {"ok": True, "started": [], "note": "TRIM je vypnutý"}
    st = apply()
    started, errs = [], []
    for p in st["pools"]:
        if only and p["name"] != only:
            continue
        devs = [l["path"] for l in p["leaves"] if l["trim"] in ("ok", "usb-on")]
        if not devs or p["running"]:
            continue
        rc, so, _ = sh("zpool", "status", p["name"])
        if "resilver in progress" in so:              # nejdřív obnova disku
            continue
        r, o, e = sh("zpool", "trim", p["name"], *devs)
        (started if r == 0 else errs).append(p["name"] if r == 0 else f"{p['name']}: {(e or o).strip()[:200]}")
    if started:
        c["last_run"] = int(time.time())
        save(CONF, c)
    apply()
    return {"ok": not errs, "started": started, "errors": errs}


def dd_read(dev, off_mb, mb=1):
    p = subprocess.run(["dd", f"if={dev}", "bs=1M", f"skip={off_mb}", f"count={mb}", "iflag=direct", "status=none"],
                       capture_output=True, timeout=60)
    return p.stdout if p.returncode == 0 else None


def usbtest(name):
    """Prázdný SSD disk v USB adaptéru: zapíše náhodná data do 3 sousedních úseků po 1 MiB, nechá TRIMem smazat jen
    prostřední a zkontroluje, že krajní zůstaly beze změny a jádro nehlásí chybu. Pak adaptér (USB ID) označí jako
    ověřený – TRIM se mu zapne u všech disků (i v poolech). Při jakékoli chybě se vrátí původní stav."""
    c = conf()
    dev = "/dev/" + name
    ds = {d["name"]: d for d in disks()}
    d = ds.get(name)
    if not d:
        return {"ok": False, "error": "disk nenalezen"}
    test = not d["usb"] and os.environ.get("HOLBOX_TRIM_TEST") == "1"   # vývoj: postup i na virtuálním disku (jen root z konzole)
    if not d["usb"] and not test:
        return {"ok": False, "error": "disk není připojený přes USB"}
    if not test and (d["kind"] not in ("ssd", "unknown") or d["ata_trim"] is False):
        return {"ok": False, "error": "disk TRIM nepodporuje (není to SSD)"}
    rc, o, _ = sh("lsblk", "-J", "-b", "-o", "NAME,SIZE,FSTYPE,MOUNTPOINTS", dev)
    try:
        b = json.loads(o)["blockdevices"][0]
    except (ValueError, KeyError, IndexError):
        return {"ok": False, "error": "disk nejde přečíst"}
    if d["system"] or b.get("children") or b.get("fstype") or any(m for m in (b.get("mountpoints") or []) if m):
        return {"ok": False, "error": "zkouška jen na prázdném disku (bez oddílů a dat)"}
    if any(name == lb for p in pools() for _, lb, _ in pool_leaves(p)):
        return {"ok": False, "error": "disk patří k poolu"}
    size_mb = int(b["size"]) // (1 << 20)
    if size_mb < 64:
        return {"ok": False, "error": "disk je příliš malý"}
    off = (size_mb // 2) & ~1023                   # uprostřed disku, zarovnáno na 1 GiB
    t0 = time.time()
    data = os.urandom(3 * TEST_MB << 20)
    p = subprocess.run(["dd", f"of={dev}", "bs=1M", f"seek={off - TEST_MB}", f"count={3 * TEST_MB}", "iflag=fullblock", "oflag=direct", "conv=fsync", "status=none"],
                       input=data, capture_output=True, timeout=120)
    back = dd_read(dev, off - TEST_MB, 3 * TEST_MB)
    if p.returncode or back != data:
        return {"ok": False, "error": "zápis testovacích dat se nepodařil – disk nebo adaptér nefunguje spolehlivě"}
    h_a, h_c = hashlib.sha256(data[:TEST_MB << 20]).hexdigest(), hashlib.sha256(data[2 * TEST_MB << 20:]).hexdigest()
    files = prov_files(name)
    old = [rd(f) for f in files]
    res = {"ok": False, "error": ""}
    try:
        for f in files:
            with open(f, "w") as fh:
                fh.write("unmap")
        if int(rd(f"/sys/block/{name}/queue/discard_max_bytes", "0") or 0) <= 0:
            raise RuntimeError("jádro TRIM pro tento adaptér nezapnulo")
        r, out, err = sh("blkdiscard", "-f", "-o", str(off << 20), "-l", str(TEST_MB << 20), dev, timeout=120)
        if r != 0:
            raise RuntimeError("adaptér TRIM odmítl: " + (err or out).strip()[-160:])
        a, cc = dd_read(dev, off - TEST_MB), dd_read(dev, off + TEST_MB)
        if a is None or cc is None or hashlib.sha256(a).hexdigest() != h_a or hashlib.sha256(cc).hexdigest() != h_c:
            raise RuntimeError("TRIM smazal i data vedle – adaptér ho překládá chybně, nepoužívat")
        rc, kl, _ = sh("journalctl", "-k", "-q", "--no-pager", "-o", "cat", "--since", f"@{int(t0) - 1}")
        bad = [ln for ln in kl.splitlines() if re.search(rf"\b{name}\b|uas|usb", ln) and re.search(r"error|reset|abort|fail|timeout", ln, re.I)]
        if bad:
            raise RuntimeError("jádro hlásí chybu: " + bad[-1][:160])
        mid = dd_read(dev, off)
        res = {"ok": True, "zeroed": mid is not None and mid.count(0) == len(mid)}
    except (RuntimeError, OSError) as e:
        res = {"ok": False, "error": str(e)}
        for f, v in zip(files, old):
            m = re.search(r"\[(\w+)\]", v)
            try:
                with open(f, "w") as fh:
                    fh.write(m.group(1) if m else v or "full")
            except OSError:
                pass
    subprocess.run(["dd", "if=/dev/zero", f"of={dev}", "bs=1M", f"seek={off - TEST_MB}", f"count={3 * TEST_MB}", "oflag=direct", "status=none"],
                   capture_output=True, timeout=120)    # úklid – disk zůstane prázdný
    if test:
        return res
    c["usb"][d["usb"]] = {"ok": res["ok"], "t": int(time.time()), "product": d["usb_name"], "err": res.get("error", ""), "disk": d["model"]}
    save(CONF, c)
    apply()                                        # ověřený adaptér → TRIM i ostatním diskům v něm
    return res


def main(a):
    cmd = a[0] if a else ""
    if cmd == "usbattr":                           # udev – nečekat na zámek (apply může zrovna běžet)
        if len(a) > 1 and re.fullmatch(r"sd[a-z]+", a[1]):
            usbattr(a[1])
        return 0
    lock = open("/run/archa-trim.lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX)
    if cmd == "info":
        st = load(STATE, {}) or apply()
        st["mode"] = conf()["mode"]
        print(json.dumps(st, ensure_ascii=False))
        return 0
    if cmd == "set":
        m = a[1] if len(a) > 1 else ""
        if m not in ("auto", "off"):
            print(json.dumps({"ok": False, "error": "neplatná volba"}))
            return 1
        c = conf()
        c["mode"] = m
        save(CONF, c)
        st = apply()
        print(json.dumps(dict(st, ok=True), ensure_ascii=False))
        return 0
    if cmd == "apply":
        only = a[1] if len(a) > 1 else None
        if only and not re.fullmatch(r"sd[a-z]+", only):
            return 2
        apply(only)
        return 0
    if cmd == "run":
        only = a[1] if len(a) > 1 else None
        print(json.dumps(run(only), ensure_ascii=False))
        return 0
    if cmd == "usbtest":
        if len(a) < 2 or not re.fullmatch(r"sd[a-z]+", a[1]):
            print(json.dumps({"ok": False, "error": "disk"}))
            return 2
        print(json.dumps(usbtest(a[1]), ensure_ascii=False))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
