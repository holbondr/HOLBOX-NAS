# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – web: pooly, disky, SMART."""
import json
import threading
import os
import re
import time
from flask import jsonify, request
from archaweb.core import (CONF, CmdError, NAME_RE, SHARES, TEST_TOOLS, UQUOTA, app, config, gb, load_json,
    login_required, need, priv, run, save_json, sh)


# ---------------------------------------------------------------- pools & disks

def pool_labels(names):
    """Zobrazované názvy poolů (Pool 1, Pool 2… nebo vlastní). Nový pool dostane další volné číslo."""
    c = config()
    labels = c.get("pool_labels", {})
    changed = False
    for sp in SYSTEM_POOL_NAMES:                   # systémové pooly (rpool, bpool) název nedostávají
        if labels.pop(sp, None) is not None:
            changed = True
    for n in names:
        if n not in labels:
            used = {v for v in labels.values()}       # i odpojené pooly si název drží (po importu stejný)
            i = 1
            while f"Pool {i}" in used:
                i += 1
            labels[n] = f"Pool {i}"
            changed = True
    if changed:
        c["pool_labels"] = labels
        save_json(CONF, c)
    return labels


SYSTEM_POOL_NAMES = ("rpool", "bpool")
# pool se připojuje do /<název> – nesmí překrýt systémovou složku (pool „etc“ → /etc patří uživateli nas)
RESERVED_POOL_NAMES = ("bin", "boot", "dev", "etc", "home", "lib", "lib32", "lib64", "libx32", "lost+found", "media", "mnt",
                       "opt", "proc", "root", "run", "sbin", "srv", "sys", "tmp", "usr", "var", "snap", "archa-bpool", "archa-rpool")
ZFS_NAMES_RE = re.compile(r"^(mirror|raidz|draid|spare|log\Z|c\d)")      # slova, která si ZFS nechává pro sebe


def need_pool_name_free(name):
    need(name.lower() not in RESERVED_POOL_NAMES, f"název {name} patří systémové složce /{name} – zvol jiný")
    need(not ZFS_NAMES_RE.match(name), f"název {name} si ZFS nechává pro sebe – zvol jiný")


def system_pools():
    """Pooly samotného systému (systém na ZFS z ISO: rpool = /, bpool = /boot) – nejsou datové, web je neukazuje."""
    out = {"rpool", "bpool"}                        # i nepřipojené (záchranný start) – na systém web nesahá
    try:                                            # /proc/mounts čte web sám (findmnt přes pomocníka nesmí)
        for line in open("/proc/mounts"):
            f = line.split()
            if len(f) >= 3 and f[2] == "zfs" and f[1] in ("/", "/boot"):
                out.add(f[0].split("/")[0])
    except OSError:
        pass
    return out


def pools():
    out = []
    sysp = system_pools()
    for line in run("zpool", "list", "-Hp", "-o", "name,size,alloc,free,health,frag,cap,dedup,expandsize,autoexpand", check=False).splitlines():
        name, size, alloc, free, health, frag, cap, dedup, expsz, autoexp = line.split("\t")
        if name in sysp:
            continue
        num = lambda x: int(x) if str(x).isdigit() else 0    # pool UNAVAIL/FAULTED: zpool list místo čísel ukazuje „-“
        item = {"name": name, "size": num(size), "alloc": num(alloc), "free": num(free),
                "health": health, "frag": frag, "cap": num(cap),
                "expandsize": num(expsz), "autoexpand": autoexp == "on"}   # expandsize: místo na větších discích, které pool ještě nevyužívá
        try:
            pst = pool_status(name)
            item["layout"] = pool_layout(pst)
            item["expandsize"] = max(item["expandsize"], grow_unused(name, pst))
            used, avail = run("zfs", "list", "-Hp", "-o", "used,avail", name).split()
            item["usable"] = int(used) + int(avail)
            item["usable_used"] = int(used)
        except (CmdError, ValueError):
            pass
        out.append(item)
    labels = pool_labels([p["name"] for p in out])
    for p in out:
        p["label"] = labels[p["name"]]
    return sorted(out, key=lambda p: [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", p["label"])])


def part_size(dev):
    """Velikost oddílu / disku v bajtech ze sysfs (čte i neprivilegovaný web)."""
    try:
        return int(open(f"/sys/class/block/{os.path.basename(os.path.realpath(dev))}/size").read()) * 512
    except (OSError, ValueError):
        return 0


_GROW_CACHE = {}                                   # pool → (čas, výsledek): pools() se volá často, velikosti disků se mění zřídka


def grow_unused(name, st):
    c = _GROW_CACHE.get(name)
    if c and time.time() - c[0] < 60:
        return c[1]
    v = _grow_unused(name, st)
    _GROW_CACHE[name] = (time.time(), v)
    return v


def _grow_unused(name, st):
    """Místo na větších discích, které skupiny poolu nevyužívají – i když ho ZFS v expandsize neukáže
    (disky vyměněné při vypnutém autoexpand, který se zapnul až potom). Odhad: zrcadlo = nejmenší disk,
    RAIDZ = počet disků × nejmenší disk, samostatný disk = jeho velikost; proti současné velikosti skupiny."""
    if any(re.match(r"^(replacing|spare)-", c["name"]) for v in st["vdevs"] for c in v.get("children", [])):
        return 0                                       # probíhá výměna – počítá se, až doběhne
    vsize = {}
    for line in run("zpool", "list", "-vHp", "-P", name, check=False).splitlines():
        f = line.strip("\t").split("\t")
        if len(f) > 1 and f[1].isdigit():
            vsize.setdefault(f[0], int(f[1]))           # první výskyt: skupina / samostatný disk na nejvyšší úrovni
    gain = 0
    for v in st["vdevs"]:
        if v.get("group") or v["name"] not in vsize:
            continue
        leaves = [v] if v.get("dev") else [c for c in v.get("children", []) if c.get("dev")]
        sizes = [part_size(c["name"]) for c in leaves]
        if not sizes or 0 in sizes:
            continue
        k = v["name"].split("-")[0]
        expect = len(sizes) * min(sizes) if k.startswith("raidz") else min(sizes)
        if expect > vsize[v["name"]] * 1.05 and expect - vsize[v["name"]] > 1e9:
            gain += expect - vsize[v["name"]]
    return int(gain)


LAYOUTS = {
    "raidz1": ("RAIDZ1", "obdoba RAID 5", 1),
    "raidz2": ("RAIDZ2", "obdoba RAID 6", 2),
    "raidz3": ("RAIDZ3", "bez obdoby v klasickém RAIDu", 3),
    "mirror": ("Mirror", "obdoba RAID 1", None),   # odborné názvy (Mirror, Stripe, RAIDZ) se nepřekládají
    "draid": ("dRAID", "distribuovaný RAID", None),
}


def pool_layout(st):
    """Rozložení poolu pro člověka: typ, obdoba klasického RAIDu, kolik disků smí vypadnout."""
    groups, single, spares = [], 0, 0
    for v in st["vdevs"]:
        if v.get("group"):
            if v["name"] == "spares":
                spares += len(v["children"])
            continue
        if v.get("dev"):
            single += 1
            continue
        kind = re.sub(r"-\d+$", "", v["name"])
        kind = "draid" if kind.startswith("draid") else kind
        groups.append((kind, len(v["children"])))
    kinds = {k for k, _ in groups}
    if single and not groups:
        lay = {"type": "stripe", "label": "Stripe", "raid": "obdoba RAID 0", "tolerance": 0,
               "text": "bez ochrany – výpadek kteréhokoli disku = ztráta dat"}
    elif len(kinds) == 1 and not single:
        k = kinds.pop()
        label, raid, tol = LAYOUTS.get(k, (k, "", None))
        if k == "mirror":
            tol = min(n for _, n in groups) - 1
        if len(groups) > 1:
            label = f"{len(groups)}× {label}"
            raid = {"mirror": "obdoba RAID 10", "raidz1": "obdoba RAID 50", "raidz2": "obdoba RAID 60"}.get(k, raid)
        lay = {"type": k, "label": label, "raid": raid, "tolerance": tol,
               "text": f"přežije výpadek {tol} {'disku' if tol == 1 else 'disků'}"
                       + (" v každé skupině" if len(groups) > 1 else "") if tol else "bez ochrany"}
    else:                                          # např. RAIDZ1 + zrcadlo po rozšíření poolu – ochranu určuje nejslabší skupina
        tols = [0] * single + [(n - 1) if k == "mirror" else (LAYOUTS.get(k, (k, "", 0))[2] or 0) for k, n in groups]
        tol = min(tols) if tols else 0
        names = []
        for k, _ in groups + [("stripe", 1)] * bool(single):
            nm = "disk bez ochrany" if k == "stripe" else LAYOUTS.get(k, (k,))[0]
            if nm not in names:
                names.append(nm)
        lay = {"type": "mixed", "label": "Smíšené", "raid": " + ".join(names), "tolerance": tol,
               "text": (f"přežije výpadek {tol} {'disku' if tol == 1 else 'disků'} v každé skupině" if tol
                        else "část poolu je bez ochrany – výpadek disku = ztráta dat")}
    lay["disks"] = sum(n for _, n in groups) + single
    lay["groups"] = len(groups)
    lay["spares"] = spares
    return lay


def trim_refresh():
    """Po změně poolů/disků znovu zjistit typy disků a nastavit TRIM (na pozadí – smartctl u více disků trvá)."""
    def go():
        try:
            priv("trim_info", fresh=True)
        except Exception:                          # jen obnova údajů – chyba se ukáže při dalším načtení stránky
            pass
    threading.Thread(target=go, daemon=True).start()


def is_virtual_model(model):
    """Virtuální disk podle modelu: QEMU/Proxmox, VirtualBox, VMware („Virtual disk“), Hyper-V („Virtual Disk“) – stejně jako trim.py."""
    m = (model or "").upper()
    return any(x in m for x in ("QEMU", "VBOX", "VIRTUAL", "VMWARE"))


def disk_info():
    """Mapa /dev/sdX -> info (model, sériové č., velikost) + cesta by-id."""
    data = json.loads(run("lsblk", "-J", "-b", "-o", "NAME,PATH,SIZE,MODEL,SERIAL,TYPE,ROTA,TRAN,MOUNTPOINT,FSTYPE"))
    byid = {}
    d = "/dev/disk/by-id"
    if os.path.isdir(d):
        for n in sorted(os.listdir(d)):
            if n.startswith(("scsi-0QEMU", "scsi-SQEMU", "ata-", "nvme-", "usb-", "scsi-")) and "-part" not in n:
                byid.setdefault(os.path.realpath(os.path.join(d, n)), os.path.join(d, n))
    bypath = {}                                 # disk bez by-id (VMware bez disk.EnableUUID): stálé jméno podle pozice na řadiči
    d = "/dev/disk/by-path"
    if os.path.isdir(d):
        for n in sorted(os.listdir(d)):
            if "-part" not in n:
                bypath.setdefault(os.path.realpath(os.path.join(d, n)), os.path.join(d, n))
    disks = []
    for b in data["blockdevices"]:
        if b["type"] != "disk" or b["name"].startswith(("zd", "fd")):  # zd* = ZFS zvol (např. disk Home Assistantu), fd* = disketová mechanika (VM na VMware ESXi)
            continue
        parts = b.get("children") or []
        disks.append({
            "name": b["name"], "path": b["path"], "size": int(b["size"]),
            "model": (b.get("model") or "").strip(), "serial": (b.get("serial") or "").strip(),
            "byid": byid.get(b["path"]) or ("" if (b.get("tran") or "") == "usb" else bypath.get(b["path"], "")),
            "bypath": b["path"] not in byid and (b.get("tran") or "") != "usb" and b["path"] in bypath,
            "ssd": not b.get("rota"), "usb": (b.get("tran") or "") == "usb",
            "virtual": is_virtual_model(b.get("model")),
            # VMware bez disk.EnableUUID: disk nemá sériové číslo ani /dev/disk/by-id → pooly se po startu nemusí připojit
            "vmware_noserial": (b.get("model") or "").strip().lower() == "virtual disk" and not (b.get("serial") or "").strip(),
            "system": any(p.get("mountpoint") in ("/", "/boot", "/boot/efi", "[SWAP]") for p in parts),
            "fstypes": [p.get("fstype") for p in parts if p.get("fstype")] + ([b["fstype"]] if b.get("fstype") else []),
            "mounted": bool(b.get("mountpoint")) or any(p.get("mountpoint") for p in parts),
        })
    # typ disku (HDD / SSD / NVMe) podle SMART – zjišťuje trim.py (root); příznak ROTA z jádra USB rámečky hlásí špatně
    kinds = {x.get("serial"): x.get("kind") for x in load_json(TRIM_STATE, {}).get("disks", []) if x.get("serial")}
    for d in disks:
        k = kinds.get(d["serial"]) or ("virt" if d["virtual"] else "nvme" if d["name"].startswith("nvme") else "ssd" if d["ssd"] else "hdd")
        d["kind"] = k
        if k in ("ssd", "nvme", "hdd"):
            d["ssd"] = k != "hdd"
    cfg = config()
    pos = cfg.get("disk_pos", {})
    order = {k: i for i, k in enumerate(cfg.get("disk_order") or [])}
    for d in disks:
        d["key"] = disk_key(d)
        d["pos"] = pos.get(d["key"], {}).get("pos", "")
    # pořadí šuplíků (přetažení myší / šipky v Úložišti): uložené disky podle pořadí, nové na konec v pořadí lsblk
    disks.sort(key=lambda d: (0, order[d["key"]]) if d["key"] in order else (1, 0))
    n = 0
    for d in disks:
        if not d["system"]:
            n += 1
            d["slot"] = n
    prune_disk_slots(disks)
    return disks


SLOTS_KEEP = 90 * 86400                          # nepřipojený disk mimo pool si pozici pamatuje 90 dní (např. záložní USB disk)
_slots_checked = [0.0]


def prune_disk_slots(disks):
    """Úklid pořadí šuplíků (disk_order) a popisů pozic (disk_pos): zůstanou disky připojené, disky některého poolu
    (i vyjmutý disk poolu – kvůli výměně ve stejné šachtě) a disky viděné za posledních 90 dní. Nejvýš 1× za hodinu."""
    now = time.time()
    if now - _slots_checked[0] < 3600:
        return
    _slots_checked[0] = now
    try:
        c = config()
        order, pos, seen = c.get("disk_order") or [], c.get("disk_pos") or {}, dict(c.get("disk_seen") or {})
        here = {d["key"] for d in disks if d.get("key")}
        day = int(now // 86400 * 86400)                  # „viděno“ se ukládá po dnech – config se nepřepisuje při každém načtení
        changed = False
        for k in here:
            if seen.get(k) != day:
                seen[k], changed = day, True
        zst = run("zpool", "status", "-P", check=False)
        def keep(k):
            return k in here or (len(k) >= 6 and k in zst) or now - seen.get(k, 0) < SLOTS_KEEP
        new_order = [k for k in order if keep(k)]
        new_pos = {k: v for k, v in pos.items() if keep(k)}
        new_seen = {k: t for k, t in seen.items() if keep(k)}
        if new_order != order or new_pos != pos or new_seen != (c.get("disk_seen") or {}) or changed:
            c["disk_order"], c["disk_pos"], c["disk_seen"] = new_order, new_pos, new_seen
            save_json(CONF, c)
    except Exception:
        pass                                             # úklid je jen kosmetika – nikdy nesmí rozbít seznam disků


def disk_key(d):
    """Klíč pozice disku: sériové číslo (stálé), bez něj název by-id."""
    return d["serial"] or os.path.basename(d["byid"])


def disk_tag(dev):
    """Disk pro upozornění: „sdb · S5Y1NX0T123456 · horní šachta vlevo“. I pro mrtvý disk, který systém
    už nevidí – podle by-id názvu ze ZFS (obsahuje sériové číslo), k němuž se pozice pamatuje."""
    if not dev:
        return "?"
    base = re.sub(r"-part\d+$", "", dev.rsplit("/", 1)[-1])
    pos = config().get("disk_pos", {})
    real = resolve(dev) if os.path.exists(dev if dev.startswith("/") else "/dev/" + dev) else ""
    for d in (disk_info() if real else []):
        if d["path"] == real:
            return " · ".join(x for x in (d["name"], d["serial"], d["pos"]) if x)
    p = next((v.get("pos", "") for v in pos.values() if v.get("byid") == base), "")
    return base + (f" · {p}" if p else "")


def resolve(dev):
    """Cesta z zpool status (by-id nebo -part1) -> /dev/sdX."""
    p = os.path.realpath(dev if dev.startswith("/") else "/dev/" + dev)
    m = re.match(r"^(/dev/(?:sd[a-z]+|vd[a-z]+|nvme\d+n\d+))(?:p?\d+)?$", p)
    return m.group(1) if m else p


def pool_status(name):
    info = parse_status(run("zpool", "status", "-P", name))
    info["name"] = name
    return info


# Hlášky zpool status (status/action) česky – celé věty, mezery sjednocené. Neznámá věta zůstane anglicky.
ZFS_CZ = [
    ("One or more devices has experienced an error resulting in data corruption. Applications may be affected.",
     "Na některém disku došlo k chybě, která poškodila data. Některé soubory mohou být poškozené."),
    ("Restore the file in question if possible. Otherwise restore the entire pool from backup.",
     "Poškozené soubory obnov ze zálohy nebo ze snapshotu (seznam ukáže příkaz zpool status -v). Pokud to nejde, obnov ze zálohy celý pool."),
    ("One or more devices has experienced an unrecoverable error. An attempt was made to correct the error. Applications are unaffected.",
     "Na některém disku došlo k chybě čtení nebo zápisu. ZFS ji opravil z ostatních disků – data jsou v pořádku."),
    ("Determine if the device needs to be replaced, and clear the errors using 'zpool clear' or replace the device with 'zpool replace'.",
     "Zkontroluj disk (SMART). Je-li v pořádku, klikni na Vymazat chyby; když se chyby opakují, disk vyměň (Vyměnit…)."),
    ("One or more devices could not be opened. Sufficient replicas exist for the pool to continue functioning in a degraded state.",
     "Některý disk nejde otevřít (chybí nebo je odpojený). Pool běží dál díky ostatním diskům, ale bez plné ochrany."),
    ("One or more devices could not be opened. There are insufficient replicas for the pool to continue functioning.",
     "Některé disky nejdou otevřít a zbylé nestačí – pool nemůže fungovat."),
    ("Attach the missing device and online it using 'zpool online'.",
     "Připoj chybějící disk zpět (kabel, napájení) a klikni na Zpět online, nebo disk vyměň."),
    ("One or more devices could not be used because the label is missing or invalid. Sufficient replicas exist for the pool to continue functioning in a degraded state.",
     "Některý disk nejde použít (chybí nebo je poškozený jeho štítek ZFS). Pool běží dál, ale bez plné ochrany."),
    ("One or more devices could not be used because the label is missing or invalid. There are insufficient replicas for the pool to continue functioning.",
     "Některé disky nejdou použít (chybí štítek ZFS) a zbylé nestačí – pool nemůže fungovat."),
    ("Replace the device using 'zpool replace'.", "Vyměň disk (tlačítko Vyměnit…)."),
    ("One or more devices are faulted in response to persistent errors. Sufficient replicas exist for the pool to continue functioning in a degraded state.",
     "Některý disk byl kvůli opakovaným chybám označen jako vadný. Pool běží dál, ale bez plné ochrany."),
    ("One or more devices are faulted in response to persistent errors. There are insufficient replicas for the pool to continue functioning.",
     "Disky byly kvůli opakovaným chybám označeny jako vadné a zbylé nestačí – pool nemůže fungovat."),
    ("One or more devices are unavailable in response to persistent errors. There are insufficient replicas for the pool to continue functioning.",
     "Disky jsou kvůli opakovaným chybám nedostupné a zbylé nestačí – pool nemůže fungovat."),
    ("Replace the faulted device, or use 'zpool clear' to mark the device repaired.",
     "Vyměň vadný disk. Pokud šlo jen o kabel nebo napájení a disk je zdravý, klikni na Vymazat chyby."),
    ("Destroy and re-create the pool from a backup source. Manually marking the device repaired using 'zpool clear' may allow some data to be recovered.",
     "Pool bude nejspíš potřeba vytvořit znovu a obnovit ze zálohy. Vymazat chyby může zachránit část dat."),
    ("One or more devices has been taken offline by the administrator. Sufficient replicas exist for the pool to continue functioning in a degraded state.",
     "Některý disk byl ručně odpojen. Pool běží dál, ale bez plné ochrany."),
    ("One or more devices has been removed by the administrator. Sufficient replicas exist for the pool to continue functioning in a degraded state.",
     "Některý disk byl odebrán. Pool běží dál, ale bez plné ochrany."),
    ("Online the device using 'zpool online' or replace the device with 'zpool replace'.",
     "Připoj disk zpět (Zpět online), nebo ho vyměň (Vyměnit…)."),
    ("Online the device using zpool online' or replace the device with 'zpool replace'.",
     "Připoj disk zpět (Zpět online), nebo ho vyměň (Vyměnit…)."),
    ("One or more devices is currently being resilvered. The pool will continue to function, possibly in a degraded state.",
     "Na disk se právě dopočítávají data (resilver). Pool normálně funguje, ochrana bude plná po dokončení."),
    ("Wait for the resilver to complete.", "Počkej na dokončení dopočítávání."),
    ("Some supported and requested features are not enabled on the pool. The pool can still be used, but some features are unavailable.",
     "Pool nemá zapnuté některé novější funkce ZFS. Funguje normálně, jen bez nich."),
    ("Enable all features using 'zpool upgrade'. Once this is done, the pool may no longer be accessible by software that does not support the features. See zpool-features(7) for details.",
     "Funkce zapne příkaz zpool upgrade – pak ale pool nepůjde otevřít ve starších systémech. Není to nutné."),
    ("Some supported features are not enabled on the pool. The pool can still be used, but some features are unavailable.",
     "Pool nemá zapnuté některé novější funkce ZFS. Funguje normálně, jen bez nich."),
    ("One or more devices are configured to use a non-native block size. Expect reduced performance.",
     "Některý disk používá jinou velikost bloku, než pro kterou je stavěný – čekej nižší výkon."),
    ("Replace affected devices with devices that support the configured block size, or migrate data to a properly configured pool.",
     "Vyměň dotčené disky za vhodné, nebo přesuň data do nově vytvořeného poolu."),
    ("The pool metadata is corrupted and the pool cannot be opened.", "Metadata poolu jsou poškozená a pool nejde otevřít."),
    ("The pool cannot be imported due to damaged devices or data.", "Pool nejde importovat – disky nebo data jsou poškozené."),
    ("The pool was last accessed by another system.", "Pool naposledy používal jiný počítač."),
    ("The pool can be imported using its name or numeric identifier.", "Pool jde importovat."),
    ("The pool can be imported using its name or numeric identifier and the '-f' flag.", "Pool jde importovat (je potřeba vynutit, protože patřil jinému počítači)."),
    ("The pool can be imported despite missing or damaged devices. The fault tolerance of the pool may be compromised if imported.",
     "Pool jde importovat i přes chybějící nebo poškozené disky, ale nebude mít plnou ochranu."),
    ("One or more devices contains corrupted data.", "Některý disk obsahuje poškozená data."),
    ("One or more devices are faulted in response to IO failures.",
     "Disk přestal odpovídat (vytažený, uvolněný kabel nebo porucha) – pool je pozastavený, data teď nejdou číst ani zapisovat."),
    ("Make sure the affected devices are connected, then run 'zpool clear'.",
     "Zapoj disk zpět (kabel, napájení) a klikni na Vymazat chyby – pool se rozběhne. Když to nepomůže, restartuj NAS (Restart / vypnutí → Vynucený restart)."),
    ("The pool is suspended.", "Pool je pozastavený."),
    ("One or more devices is missing from the system.", "Některý disk v systému chybí."),    # doplněno 14.11.2026 podle zpool 2.3.9 (novější formulace + import, šifrování, kompatibilita)
    ("One or more devices have been removed. Sufficient replicas exist for the pool to continue functioning in a degraded state.",
     "Některý disk byl odebrán nebo odpojen. Pool běží dál díky ostatním diskům, ale bez plné ochrany."),
    ("One or more devices are missing from the system.", "Některé disky v systému chybí."),
    ("One or more devices are faulted.", "Některé disky jsou označené jako vadné."),
    ("One or more devices are offlined.", "Některé disky jsou ručně odpojené (offline)."),
    ("One or more devices were being resilvered.", "Na disky se dopočítávala data (resilver) – po importu se dokončí."),
    ("One or more devices have been sequentially resilvered, scrubbing the pool is recommended.",
     "Data na disk byla dopočítána rychlým způsobem – doporučuje se spustit Kontrolu dat."),
    ("Use 'zpool scrub' to verify all data checksums.", "Spusť Kontrolu dat (ověří kontrolní součty všech dat)."),
    ("To correct the issue run 'zpool scrub'.", "Spusť Kontrolu dat."),
    ("An intent log record could not be read. Waiting for administrator intervention to fix the faulted pool.",
     "Nejde přečíst záznam z žurnálu zápisů (log zařízení). Pool čeká na zásah."),
    ("Either restore the affected device(s) and run 'zpool online', or ignore the intent log records by running 'zpool clear'.",
     "Připoj chybějící disk zpět (Zpět online), nebo klikni na Vymazat chyby – poslední nezapsané změny se tím zahodí."),
    ("Make sure the pool's devices are connected, then reboot your system and import the pool or run 'zpool clear' to resume the pool.",
     "Zkontroluj, že jsou disky poolu zapojené, pak NAS restartuj a pool importuj, nebo klikni na Vymazat chyby."),
    ("The pool is suspended because multihost writes failed or were delayed; another system could import the pool undetected.",
     "Pool je pozastavený – nepodařilo se ověřit, že ho nepoužívá jiný počítač."),
    ("Mismatch between pool hostid and system hostid on imported pool. This pool was previously imported into a system with a different hostid, and then was verbatim imported into this system.",
     "Pool byl předtím připojený v jiném počítači a jeho identifikace nesouhlasí s tímto NASem."),
    ("Export this pool on all systems on which it is imported. Then import it to correct the mismatch.",
     "Pool odpoj na všech počítačích, kde je připojený, a pak ho tady znovu importuj."),
    ("The pool is currently imported by another system.", "Pool právě používá jiný počítač."),
    ("To correct the issue, enable the bookmark_v2 feature. No additional action is needed if there are no encrypted snapshots or bookmarks. If preserving the encrypted snapshots and bookmarks is required, use a non-raw send to backup and restore them. Alternately, they may be removed to resolve the incompatibility.",
     "Zapni funkci bookmark_v2 (zpool upgrade). Pokud šifrované snapshoty nemáš, není potřeba nic dalšího; jinak je zálohuj běžným (nešifrovaným) přenosem, nebo je smaž."),
    ("The pool has the multihost property on. It cannot be safely imported when the system hostid is not set.",
     "Pool má zapnutou ochranu proti použití ve dvou počítačích a tento NAS nemá nastavenou identifikaci – nejde bezpečně importovat."),
    ("The pool metadata is corrupted.", "Metadata poolu jsou poškozená."),
    ("The pool cannot be imported. Attach the missing devices and try again.", "Pool nejde importovat – připoj chybějící disky a zkus to znovu."),
    ("The pool can be imported using its name or numeric identifier, though some features will not be available without an explicit 'zpool upgrade'.",
     "Pool jde importovat; některé novější funkce ZFS budou dostupné až po jeho aktualizaci (není nutné)."),
    ("The pool can be imported using its name or numeric identifier, though the file(s) indicated by its 'compatibility' property cannot be parsed at this time.",
     "Pool jde importovat, jen nejde přečíst jeho nastavení kompatibility."),
    ("The pool cannot be imported. Access the pool on a system running newer software, or recreate the pool from backup.",
     "Pool nejde importovat – byl vytvořen novější verzí ZFS. Otevři ho v novějším systému, nebo ho vytvoř znovu a obnov ze zálohy."),
    ("The pool cannot be imported. Access the pool on a system that supports the required feature(s), or recreate the pool from backup.",
     "Pool nejde importovat – používá funkce ZFS, které tento systém nezná. Otevři ho v novějším systému, nebo ho vytvoř znovu a obnov ze zálohy."),
    ("The pool cannot be imported in read-write mode. Import the pool with '-o readonly=on', access the pool on a system that supports the required feature(s), or recreate the pool from backup.",
     "Pool nejde importovat pro zápis (používá neznámé funkce ZFS) – jde jen pro čtení, nebo ho otevři v novějším systému."),
    ("The pool cannot be accessed in read-write mode. Import the pool with \"-o readonly=on\", access the pool from a system that supports the required feature(s), or restore the pool from backup.",
     "Do poolu nejde zapisovat (používá neznámé funkce ZFS) – jde otevřít jen pro čtení, nebo v novějším systému."),
    ("The pool cannot be imported with this version of ZFS due to an active asynchronous destroy. Revert to an earlier version and allow the destroy to complete before updating.",
     "Pool nejde importovat, dokud se nedokončí rozpracované mazání dat – otevři ho ve starší verzi systému."),
    ("The pool has been upgraded to a newer, incompatible on-disk version. The pool cannot be accessed on this system.",
     "Pool byl aktualizován na novější verzi ZFS a v tomto systému ho nejde otevřít."),
    ("Access the pool from a system running more recent software, or restore the pool from backup.",
     "Otevři pool v novějším systému, nebo ho obnov ze zálohy."),
    ("Access the pool from a system that supports the required feature(s), or restore the pool from backup.",
     "Otevři pool v systému, který zná potřebné funkce ZFS, nebo ho obnov ze zálohy."),
    ("The pool is formatted using a legacy on-disk format. The pool can still be used, but some features are unavailable.",
     "Pool používá starý formát ZFS. Funguje normálně, jen bez některých novějších funkcí."),
    ("The pool is formatted using a legacy on-disk version.", "Pool používá starý formát ZFS."),
    ("The pool is formatted using an incompatible version.", "Pool používá nekompatibilní verzi ZFS."),
    ("Upgrade the pool using 'zpool upgrade'. Once this is done, the pool will no longer be accessible on software that does not support feature flags.",
     "Formát jde aktualizovat příkazem zpool upgrade – pak ale pool nepůjde otevřít ve starších systémech. Není to nutné."),
    ("One or more features are enabled on the pool despite not being requested by the 'compatibility' property.",
     "Pool má zapnuté funkce ZFS mimo nastavenou kompatibilitu."),
    ("Consider setting 'compatibility' to an appropriate value, or adding needed features to the relevant file in /etc/zfs/compatibility.d or /usr/share/zfs/compatibility.d.",
     "Uprav nastavení kompatibility poolu (vlastnost compatibility)."),
    ("This pool has a compatibility list specified, but it could not be read/parsed at this time. The pool can still be used, but this should be investigated.",
     "Nejde přečíst nastavení kompatibility poolu. Pool funguje, ale stojí za to to prověřit."),
    ("Existing encrypted datasets contain an on-disk incompatibility, which needs to be corrected. Backup these datasets to new encrypted datasets and destroy the old ones.",
     "Šifrované složky mají na disku nekompatibilitu – je potřeba je zkopírovat do nových šifrovaných složek a staré smazat."),
    ("To correct the issue backup existing encrypted datasets to new encrypted datasets and destroy the old ones. 'zfs mount -o ro' can be used to temporarily mount existing encrypted datasets readonly.",
     "Zkopíruj šifrované složky do nových šifrovaných složek a staré smaž (dočasně je jde připojit jen pro čtení)."),
    ("Existing encrypted snapshots and bookmarks contain an on-disk incompatibility. This may cause on-disk corruption if they are used with 'zfs recv'.",
     "Šifrované snapshoty mají na disku nekompatibilitu – při přenosu (záloze) by mohly poškodit data."),
]
ZFS_CZ_N = [(" ".join(a.split()), b) for a, b in ZFS_CZ]
_MON = {m: i for i, m in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)}


def zfs_date_cz(t):
    """„Sun Oct 11 00:28:58 2026“ → „11.10.2026 00:28“."""
    return re.sub(r"\b(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) +(\d{1,2}) (\d\d:\d\d):\d\d (\d{4})",
                  lambda m: f"{int(m.group(2))}.{_MON[m.group(1)]}.{m.group(4)} {m.group(3)}", t)


def zfs_cz(text):
    """Text ze zpool status česky (celé známé věty); data česky; neznámé části beze změny."""
    t = " ".join((text or "").split())
    if not t:
        return t
    for a, b in ZFS_CZ_N:
        t = t.replace(a, b)
    t = re.sub(r"The pool must be exported from (\S+) \(hostid=([0-9a-fA-Fx]+)\) before it can be safely imported\.",
               r"Pool je potřeba nejdřív odpojit v počítači \1, teprve pak ho jde bezpečně importovat.", t)
    t = re.sub(r"^No known data errors$", "Žádné známé chyby dat", t)
    t = re.sub(r"^(\d+) data errors?, use '-v' for a list$", r"\1 chyb dat – seznam poškozených souborů ukáže příkaz zpool status -v", t)
    t = re.sub(r"^none requested$", "zatím neproběhla", t)
    t = re.sub(r"^scrub repaired (\S+) in (\S+) with (\d+) errors? on (.+)$",
               lambda m: f"kontrola dat (scrub) {m.group(4)} – opraveno {'nic' if m.group(1) in ('0', '0B') else m.group(1)}, trvala {m.group(2)}, chyb: {m.group(3)}", t)
    t = re.sub(r"^resilvered (\S+) in (\S+) with (\d+) errors? on (.+)$",
               lambda m: f"dopočítání dat (resilver) {m.group(4)} – přeneseno {m.group(1)}, trvalo {m.group(2)}, chyb: {m.group(3)}", t)
    t = re.sub(r"^scrub canceled on (.+)$", r"kontrola dat zastavena \1", t)
    t = re.sub(r"^scrub paused since (.+)$", r"kontrola dat pozastavena od \1", t)
    t = re.sub(r"^(scrub|resilver) in progress since (.+?) (\S+) / (\S+) scanned.*?([\d.]+)% done(?:, (.+) to go)?$",
               lambda m: ("kontrola dat (scrub)" if m.group(1) == "scrub" else "dopočítávání dat (resilver)")
               + f" běží od {m.group(2)} – {m.group(5).replace('.', ',')} %" + (f", zbývá {m.group(6)}" if m.group(6) else ""), t)
    return zfs_date_cz(t)


def parse_status(txt):
    """Rozbor výpisu zpool status / zpool import (jeden pool): stav, hlášky a strom zařízení."""
    info = {"name": "", "id": "", "state": "", "scan": "", "expand": "", "remove": "", "errors": "", "status": "", "action": "", "vdevs": []}
    lines = txt.splitlines()
    key = None
    in_cfg = False
    base_indent = None
    stack = []
    for line in lines:
        m = re.match(r"^\s*(pool|id|state|scan|expand|remove|errors|status|action):\s?(.*)$", line)
        if m and not in_cfg:
            key = "name" if m.group(1) == "pool" else m.group(1)
            info[key] = m.group(2).strip()
            continue
        if line.strip().startswith("config:"):
            in_cfg = True
            key = None
            continue
        if in_cfg:
            if line.strip().startswith("errors:"):
                info["errors"] = line.split(":", 1)[1].strip()
                in_cfg = False
                continue
            if not line.strip() or line.strip().startswith("NAME"):
                continue
            indent = len(line) - len(line.lstrip("\t ").lstrip())
            raw = line.replace("\t", "        ")
            indent = len(raw) - len(raw.lstrip())
            cols = raw.split()
            if base_indent is None:
                base_indent = indent       # řádek s názvem poolu
                continue
            node = {"name": cols[0], "state": cols[1] if len(cols) > 1 else "",
                    "read": cols[2] if len(cols) > 2 else "", "write": cols[3] if len(cols) > 3 else "",
                    "cksum": cols[4] if len(cols) > 4 else "", "note": " ".join(cols[5:]), "children": []}
            if node["state"] == "INUSE":            # zapojený náhradní disk nemá počítadla chyb, jen poznámku „currently in use“
                node.update(read="", write="", cksum="", note="")
            level = (indent - base_indent) // 2
            if cols[0] in ("spares", "logs", "cache", "special", "dedup"):
                node["group"] = True
            if cols[0].startswith("/dev/"):
                node["dev"] = resolve(cols[0])
            elif re.fullmatch(r"\d{6,}", cols[0]):          # chybějící disk po restartu: GUID + „was /dev/…“
                was = re.search(r"was (/dev/\S+)", node["note"])
                if was:
                    node["dev"] = was.group(1)
                    node["guid"] = cols[0]
            while stack and stack[-1][0] >= level:
                stack.pop()
            if stack:
                stack[-1][1]["children"].append(node)
            else:
                info["vdevs"].append(node)
            stack.append((level, node))
        elif key and line.startswith("\t") or (key and line.startswith("        ")):
            info[key] += " " + line.strip()
    m = re.search(r"(scrub|resilver) in progress", info["scan"])
    info["scan_kind"] = m.group(1) if m else ""
    pct = re.search(r"([\d.]+)% done", info["scan"])
    info["scan_pct"] = float(pct.group(1)) if m and pct else None
    togo = re.search(r"(\d+ days? )?(\d\d:\d\d:\d\d) to go", info["scan"])
    info["scan_togo"] = (togo.group(1) or "") + togo.group(2) if m and togo else ""
    # konec poslední kontroly / dorovnání: „… with 0 errors on Sun Nov  1 00:24:02 2026“ → epoch (pro štítek „kontrola dat: před 3 d“)
    info["scan_done_ts"] = None
    info["scan_done_kind"] = ""
    dm = None if m else re.search(r"(scrub repaired|resilvered).* on \w{3} (\w{3}) +(\d+) (\d\d:\d\d:\d\d) (\d{4})", info["scan"])
    if dm:
        try:
            info["scan_done_ts"] = int(time.mktime(time.strptime(" ".join(dm.group(2, 3, 4, 5)), "%b %d %H:%M:%S %Y")))
            info["scan_done_kind"] = "scrub" if dm.group(1) == "scrub repaired" else "resilver"
        except ValueError:
            pass
    # rozšiřování RAIDZ o disk (ZFS 2.3): „expansion of raidz1-0 in progress … 52.56% done, 00:01:23 to go“
    e = "in progress" in info["expand"]
    pct = re.search(r"([\d.]+)% done", info["expand"])
    togo = re.search(r"(\d+ days? )?(\d\d:\d\d:\d\d) to go", info["expand"])
    info["expand_running"] = e
    info["expand_pct"] = float(pct.group(1)) if e and pct else (0.0 if e else None)
    info["expand_togo"] = (togo.group(1) or "") + togo.group(2) if e and togo else ""
    info["cs"] = {k: zfs_cz(info[k]) for k in ("status", "action", "scan", "errors")}
    # odebírání disku (zpool remove): ZFS stěhuje data na ostatní disky
    r = info["remove"]
    info["remove_running"] = "in progress" in r
    pct = re.search(r"([\d.]+)% done", r)
    info["remove_pct"] = float(pct.group(1)) if info["remove_running"] and pct else (0.0 if info["remove_running"] else None)
    return info


def pool_devices(st):
    devs = []

    def walk(n):
        if n.get("dev"):
            devs.append(n["dev"])
        for c in n["children"]:
            walk(c)
    for v in st["vdevs"]:
        walk(v)
    return devs


def overview_disks(ps=None):
    """Disky pro mini šuplíky v přehledu: pool, skupina a stav z zpool status."""
    state, owner, errs, pname, vg = {}, {}, {}, {}, {}
    for p in (pools() if ps is None else ps):
        st = pool_status(p["name"])

        def walk(n, top):
            # zapojený náhradní disk je ve stromu dvakrát: v datové skupině (ONLINE – platí) a mezi náhradními (INUSE)
            if n.get("dev") and n["dev"] not in state:
                state[n["dev"]] = n["state"]
                owner[n["dev"]] = p["label"]
                pname[n["dev"]] = p["name"]
                vg[n["dev"]] = top               # skupina (raidz2-0, mirror-1, spares) – „“ = disk bez ochrany
                errs[n["dev"]] = n["state"] not in ("ONLINE", "AVAIL", "INUSE") or any(
                    (n.get(k) or "0") not in ("0", "") for k in ("read", "write", "cksum"))
            for c in n["children"]:
                walk(c, top)
        for v in st["vdevs"]:
            walk(v, "" if v.get("dev") else v["name"])
    out = []
    for d in disk_info():
        out.append({"path": d["path"], "serial": d["serial"], "key": d["key"], "slot": d.get("slot"), "pos": d["pos"], "size": d["size"], "system": d["system"], "kind": d.get("kind", ""),
                    "pool": owner.get(d["path"], ""), "pname": pname.get(d["path"], ""), "vg": vg.get(d["path"], ""), "state": state.get(d["path"], ""), "err": errs.get(d["path"], False),
                    "free": not d["system"] and d["path"] not in owner and not d["fstypes"]})
    return out


@app.get("/api/storage")
@login_required
def api_storage():
    ps = pools()
    statuses = [pool_status(p["name"]) for p in ps]
    used = {}
    for st in statuses:
        for d in pool_devices(st):
            used[d] = st["name"]
    disks = disk_info()
    for d in disks:
        d["pool"] = used.get(d["path"], "")
        d["free"] = not d["pool"] and not d["system"] and not d["fstypes"]
    byid = {v.get("byid"): v.get("pos", "") for v in config().get("disk_pos", {}).values()}

    def gone(n):                                   # disk, který systém už nevidí (vytažený / mrtvý) → šuplík „chybí“ na jeho místě
        if n.get("dev") and not any(d["path"] == n["dev"] for d in disks):
            base = re.sub(r"-part\d+$", "", n["dev"].rsplit("/", 1)[-1])
            n["pos"] = byid.get(base, "")
            n["gone"] = True
            n["key"] = old_disk_key(n["dev"], n["name"]) or ""
            n["serial"] = n["key"] or re.sub(r"^(ata|scsi|nvme|usb|wwn)-", "", base).rsplit("_", 1)[-1]
        for c in n["children"]:
            gone(c)
    for st in statuses:
        st["raidz_expansion"] = run("zpool", "get", "-H", "-o", "value", "feature@raidz_expansion", st["name"], check=False).strip()
        for v in st["vdevs"]:
            gone(v)
        st["removable"] = {k: {"kind": v["kind"], "left": v.get("left")} for k, v in removable(st).items()}
    return jsonify({"pools": ps, "status": statuses, "disks": disks, "scrub_monthly": scrub_schedule(), "disk_order": config().get("disk_order") or [],
                    "disk_lock": bool(config().get("disk_lock")), "test_tools": os.path.exists(TEST_TOOLS)})


def check_pool(name):
    need(name in [p["name"] for p in pools()], "neznámý pool")


def running_vms_on(pool):
    """Virtuální stroje, které běží (nebo se instalují) s diskem na poolu – zvol <pool>/vm-<název>.
    Dokud je QEMU má otevřené, zpool export visí v jádře a nejde přerušit."""
    out = []
    for z in run("zfs", "list", "-H", "-t", "volume", "-o", "name", "-r", pool, check=False).split():
        m = re.match(r"^[^/]+/vm-([A-Za-z0-9_-]+)$", z)
        if m and any(unit_state(u) in ("active", "activating", "deactivating")
                     for u in (f"archa-vm@{m.group(1)}.service", f"archa-vm-install-{m.group(1)}.service")):
            out.append(m.group(1))
    return out


def zpool_busy_retry(pool, fn):
    """zpool export/destroy: nejdřív odpojit automaticky připojené snapshoty poolu; Samba po odpojení počítačů
    pouští soubory se zpožděním → při „busy“ ještě 2× zkusit."""
    for i in range(3):
        try:
            priv("snap_unmount", pool=pool)
            return fn()
        except CmdError as e:
            if i == 2 or "busy" not in str(e).lower():
                raise
            time.sleep(1.5)


def need_no_vms(pool, what):
    vms = running_vms_on(pool)
    title = {"homeassistant": "Home Assistant"}
    need(not vms, f"na poolu {pool} běží virtuální stroj {', '.join(title.get(v, v) for v in vms)} – "
                  f"nejdřív ho vypni (Aplikace), pak jde pool {what}")


def check_dev(dev):
    need(dev.startswith("/dev/") and ".." not in dev and os.path.exists(dev), "neznámé zařízení")


@app.post("/api/pool/<name>/scrub")
@login_required
def api_scrub(name):
    check_pool(name)
    stop = (request.get_json(silent=True) or {}).get("stop")
    run("zpool", "scrub", *(["-s"] if stop else []), name)
    return jsonify({"ok": True})


@app.post("/api/pool/<name>/clear")
@login_required
def api_clear(name):
    check_pool(name)
    run("zpool", "clear", name)
    return jsonify({"ok": True})


def PL_name(name):
    return pool_labels([name]).get(name, name)


def spare_done(st, dev):
    """Zapojený náhradní disk už není potřeba: disk, za který zaskočil, je zpět a v pořádku. ZFS ho sám neuvolní."""
    if st.get("scan_kind") == "resilver":
        return False
    for v in st["vdevs"]:
        for g in v["children"]:
            if g["name"].startswith("spare-") and any(c.get("dev") == dev for c in g["children"]):
                return any(c["state"] == "ONLINE" for c in g["children"] if c.get("dev") != dev)
    return False


def removable(st):
    """Které disky jde z poolu odebrat a jak: spare/aux (náhradní, log, cache) = remove; ze zrcadla = detach
    (zůstane aspoň jeden zdravý); samostatný disk ve stripe = remove s přesunem dat (ne při RAIDZ v poolu).
    Disk v RAIDZ ani poslední disk poolu odebrat nejde – jen vyměnit."""
    tops = [v for v in st["vdevs"] if not v.get("group")]
    has_raidz = any(re.match(r"^(raidz|draid)", v["name"]) for v in tops)
    out = {}
    for v in st["vdevs"]:
        if v.get("group"):
            for c in v["children"]:
                if c.get("dev") and c.get("state") != "INUSE":      # zapojený náhradní disk ZFS odebrat nedovolí
                    out[c["dev"]] = {"kind": "spare" if v["name"] == "spares" else "aux", "path": c["name"]}
                elif c.get("dev") and spare_done(st, c["dev"]):
                    out[c["dev"]] = {"kind": "release", "path": c["name"]}
        elif v.get("dev"):
            if len(tops) >= 2 and not has_raidz:
                out[v["dev"]] = {"kind": "remove", "path": v["name"]}
        elif v["name"].startswith("mirror"):
            ok = [c for c in v["children"] if c["state"] == "ONLINE"]
            for c in v["children"]:
                if c.get("dev") and len(v["children"]) >= 2 and [x for x in ok if x is not c]:
                    out[c["dev"]] = {"kind": "detach", "path": c["name"], "left": len(v["children"]) - 1}
    return out


def vdev_alloc(name):
    """{cesta disku nebo skupiny: (velikost, obsazeno)} z zpool list -v (jen nejvyšší úroveň poolu)."""
    out = {}
    for line in run("zpool", "list", "-HPpv", "-o", "name,size,alloc", name, check=False).splitlines()[1:]:
        f = line.lstrip("\t").split("\t")            # řádky disků začínají tabulátorem
        if len(f) >= 3 and f[1].isdigit() and f[2].isdigit():
            out[f[0].strip()] = (int(f[1]), int(f[2]))
    return out


@app.post("/api/pool/<name>/disk")
@login_required
def api_disk_action(name):
    """Simulace poruchy a výměna disku: offline / online / replace."""
    check_pool(name)
    d = request.get_json() or {}
    act, dev = str(d.get("action", "")), str(d.get("dev", ""))
    need(act != "offline" or os.path.exists(TEST_TOOLS), "simulace poruchy je vypnutá")
    # vytažený vadný disk už v /dev není – stačí, že ho pool zná (níže „disk není v poolu“)
    need(dev.startswith("/dev/") and ".." not in dev, "neznámé zařízení")
    st = pool_status(name)
    members = {}

    def walk(n):
        if n.get("dev"):
            members[n["dev"]] = n["name"]
        for c in n["children"]:
            walk(c)
    for v in st["vdevs"]:
        walk(v)
    need(dev in members, "disk není v poolu")
    vdev_path = members[dev]
    if act == "offline":
        run("zpool", "offline", name, vdev_path)
    elif act == "online":
        # s autoexpand=on ZFS odmítne cestu k oddílu („cannot relabel … unable to read disk capacity“) – chce celý disk;
        # když je v poolu opravdu jen oddíl (cizí pool), celý disk nezná a použije se původní cesta
        whole = re.sub(r"(/by-[^/]+/.+)-part\d+$", r"\1", vdev_path)
        if whole == vdev_path or sh(["zpool", "online", name, whole])[0] != 0:
            run("zpool", "online", name, vdev_path)
    elif act == "remove":
        st_rm = removable(st).get(dev)
        need(st_rm, "tento disk z poolu odebrat nejde (je v RAIDZ, nebo je to poslední disk poolu) – jde jen vyměnit")
        need(not st.get("remove_running"), "z poolu se už jeden disk odebírá – počkej na dokončení")
        if st_rm["kind"] == "remove":                 # data z disku se přestěhují – musí se vejít na zbytek
            va = vdev_alloc(name)
            me = va.get(st_rm["path"]) or next((v for k, v in va.items() if k.endswith(st_rm["path"].rsplit("/", 1)[-1])), None)
            need(me, "nepodařilo se zjistit, kolik dat na disku je")
            others = [v for k, v in va.items() if v is not me]
            free_rest = sum(sz - al for sz, al in others)
            need(me[1] <= free_rest * 0.9, f"data z disku ({me[1] / 1e9:.1f} GB) se na ostatní disky nevejdou – nejdřív uvolni místo")
            run("zpool", "remove", name, st_rm["path"])
        elif st_rm["kind"] == "release":              # náhradní disk zpět do zálohy
            run("zpool", "detach", name, st_rm["path"])
            notify("info", f"{PL_name(name)}: náhradní disk {disk_tag(dev)} vrácen do zálohy")
            trim_refresh()
            return jsonify({"ok": True})
        elif st_rm["kind"] == "detach":
            run("zpool", "detach", name, st_rm["path"])
        else:
            run("zpool", "remove", name, st_rm["path"])
        notify("info", f"{PL_name(name)}: disk {disk_tag(dev)} odebrán z poolu" if st_rm["kind"] != "remove"
               else f"{PL_name(name)}: odebírám disk {disk_tag(dev)} – data se stěhují na ostatní disky")
    elif act == "replace":
        new = d.get("new", "")
        check_dev(new)
        free = {x["path"]: x for x in disk_info() if not x["system"] and not x["fstypes"]}
        need(new in free and new not in members, "nový disk není volný")
        old = next((x for x in disk_info() if x["path"] == dev), None)
        if old and old.get("size"):
            need(free[new]["size"] >= old["size"],
                 f"Nový disk ({gb(free[new]['size'])}) je menší než měněný disk ({gb(old['size'])}) – ZFS ho nepřijme. Vyber disk aspoň stejně velký.")
        need(st.get("scan_kind") != "resilver", "V poolu se právě dopočítávají data – počkej, až to doběhne.")
        old_key = old_disk_key(dev, vdev_path)
        run("zpool", "replace", "-f", name, vdev_path, free[new]["byid"] or new)
        if d.get("same_bay") and old_key:
            inherit_bay(old_key, free[new])
    else:
        raise CmdError("neznámá akce")
    trim_refresh()
    return jsonify({"ok": True})


def old_disk_key(dev, vdev_path):
    """Klíč (sériové číslo) měněného disku – i mrtvého, který systém už nevidí: podle by-id názvu ze ZFS."""
    real = resolve(dev) if os.path.exists(dev) else ""
    for x in (disk_info() if real else []):
        if x["path"] == real and disk_key(x):
            return disk_key(x)
    base = re.sub(r"-part\d+$", "", (vdev_path if vdev_path.startswith("/") else dev).rsplit("/", 1)[-1])
    c = config()
    k = next((k for k, v in (c.get("disk_pos") or {}).items() if v.get("byid") == base), None)
    if k:
        return k
    return next((k for k in c.get("disk_order") or [] if len(k) >= 6 and k in base), None)


def inherit_bay(old_key, nd):
    """Nový disk je ve stejné šachtě jako starý: převezme jeho místo v pořadí šuplíků i popis pozice."""
    new_key = disk_key(nd)
    if not new_key or new_key == old_key:
        return
    c = config()
    order = [k for k in c.get("disk_order") or [] if k != new_key]
    if old_key in order:
        order[order.index(old_key)] = new_key
        c["disk_order"] = order
    pos = c.get("disk_pos") or {}
    if old_key in pos:
        pos[new_key] = {"pos": pos.pop(old_key)["pos"], "byid": os.path.basename(nd["byid"])}
        c["disk_pos"] = pos
    save_json(CONF, c)


@app.post("/api/pool/<name>/grow")
@login_required
def api_pool_grow(name):
    """Zvětšení poolu po výměně disků za větší: zapne autoexpand a každému disku řekne, ať využije celou velikost."""
    check_pool(name)
    run("zpool", "set", "autoexpand=on", name)
    st = pool_status(name)
    leaves = []
    def walk(n):
        if n.get("dev") and n.get("state") == "ONLINE":
            leaves.append(n["name"])
        for c in n.get("children", []):
            walk(c)
    for v in st["vdevs"]:
        if not v.get("group") and v["name"] not in ("spares", "logs", "cache", "special", "dedup"):
            walk(v)
    need(leaves, "v poolu není žádný připojený disk")
    errs = []
    for leaf in leaves:
        # disk přidělený poolu celý: ZFS potřebuje cestu k celému disku (u oddílu …-part1 nepřečte kapacitu disku)
        whole = re.sub(r"-part\d+$", "", leaf) if "/by-id/" in leaf or "/by-path/" in leaf else re.sub(r"^(/dev/(?:sd[a-z]+|vd[a-z]+))\d+$|^(/dev/nvme\d+n\d+)p\d+$",
                                                                               lambda m: m.group(1) or m.group(2), leaf)
        try:
            run("zpool", "online", "-e", name, whole)
        except CmdError as e:
            try:
                run("zpool", "online", "-e", name, leaf)
            except CmdError:
                errs.append(str(e))
    _GROW_CACHE.pop(name, None)
    p = next((x for x in pools() if x["name"] == name), {})
    need(len(errs) < len(leaves), "; ".join(errs)[:300] or "pool se nepodařilo zvětšit")
    return jsonify({"ok": True, "usable": p.get("usable", 0), "expandsize": p.get("expandsize", 0)})


@app.post("/api/pool/<name>/expand")
@login_required
def api_pool_expand(name):
    """Rozšíření poolu: attach = další disk do RAIDZ (ZFS 2.3, po jednom), add = nová skupina disků, spare = náhradní disk.
    Přidané disky ani skupiny už z poolu odebrat nejde – web proto hlídá slabší ochranu a menší disky."""
    check_pool(name)
    d = request.get_json() or {}
    mode, devs = d.get("mode"), list(d.get("disks") or [])
    need(devs and len(set(devs)) == len(devs), "vyber disky")
    free = {x["path"]: x for x in disk_info() if not x["system"] and not x["fstypes"]}
    for dev in devs:
        need(dev in free, f"{dev} není volný disk")
    path = lambda x: free[x]["byid"] or x
    st = pool_status(name)
    top = [v for v in st["vdevs"] if not v.get("group")]
    sizes = {x["path"]: x["size"] for x in disk_info()}
    if mode == "mirror":
        # zrcadlo: k samostatnému disku (stripe → zrcadlo) nebo další kopie do existujícího zrcadla
        vdev = str(d.get("vdev", ""))
        t = [v for v in top if v["name"] == vdev and (v.get("dev") or re.match(r"^mirror-\d+$", vdev))]
        need(t, "zrcadlo jde přidat jen k samostatnému disku nebo ke zrcadlu (ne k RAIDZ)")
        need(len(devs) == 1, "vyber jeden disk")
        t = t[0]
        leaf = t["name"] if t.get("dev") else next((c["name"] for c in t["children"] if c.get("dev")), "")
        need(leaf, "ve zrcadle není žádný disk")
        members = [sizes.get(t["dev"], 0)] if t.get("dev") else [sizes.get(c.get("dev"), 0) for c in t["children"] if c.get("dev")]
        members = [m for m in members if m]
        need(not members or sizes[devs[0]] >= min(members), "disk je menší než disk v poolu – ZFS ho nepřijme")
        need(st.get("scan_kind") != "resilver", "v poolu se právě dopočítávají data – počkej na dokončení")
        run("zpool", "attach", "-f", name, leaf, path(devs[0]), timeout=300)
    elif mode == "attach":
        vdev = str(d.get("vdev", ""))
        grp = [v for v in top if v["name"] == vdev and re.match(r"^raidz[123]-\d+$", vdev)]
        need(grp, "do poolu jde přidat disk jen ke skupině RAIDZ")
        need(len(devs) == 1, "do RAIDZ se přidává jeden disk po druhém")
        need(not st["expand_running"], "pool se právě rozšiřuje – další disk přidáš, až to doběhne")
        need(run("zpool", "get", "-H", "-o", "value", "feature@raidz_expansion", name, check=False).strip() in ("enabled", "active"),
             "pool nemá zapnutou funkci rozšíření RAIDZ (vznikl ve starší verzi ZFS)")
        members = [sizes.get(c.get("dev"), 0) for c in grp[0]["children"] if c.get("dev")]
        need(members and sizes[devs[0]] >= min(members), "disk je menší než disky v poolu – ZFS ho nepřijme")
        run("zpool", "attach", "-f", name, vdev, path(devs[0]), timeout=300)
    elif mode == "add":
        layout = d.get("layout")
        minimum = {"mirror": 2, "raidz1": 3, "raidz2": 4, "raidz3": 5, "stripe": 1}
        need(layout in minimum, "neznámé rozložení")
        need(len(devs) >= minimum[layout], f"rozložení potřebuje aspoň {minimum[layout]} disky")
        need(layout != "stripe" or all(v.get("dev") for v in top), "disk bez ochrany do chráněného poolu nepřidám – výpadek by znamenal ztrátu celého poolu")
        run("zpool", "add", "-f", name, *([] if layout == "stripe" else [layout]), *[path(x) for x in devs], timeout=300)
    elif mode == "spare":
        need(any(not v.get("dev") for v in top), "náhradní disk má smysl jen u poolu s ochranou (zrcadlo / RAIDZ)")
        run("zpool", "add", "-f", name, "spare", *[path(x) for x in devs], timeout=300)
    else:
        raise CmdError("neznámý způsob rozšíření")
    trim_refresh()
    return jsonify({"ok": True})


@app.post("/api/disk/wipe")
@login_required
def api_disk_wipe():
    """Uvolní disk se starým ZFS štítkem nebo cizími oddíly – jen když není v žádném poolu ani systémový."""
    dev = (request.get_json() or {}).get("dev", "")
    check_dev(dev)
    d = [x for x in disk_info() if x["path"] == dev]
    need(d and not d[0]["system"], "neznámý nebo systémový disk")
    for st in [pool_status(p["name"]) for p in pools()]:
        need(dev not in pool_devices(st), "disk je v poolu – nejdřív ho z poolu vyměň")
    if not set(d[0]["fstypes"]) <= {"zfs_member"}:     # cizí oddíly (Windows, starý Linux…) – jen s opsaným názvem disku
        need(not d[0]["mounted"], "disk je připojený – nemažu")
        need((request.get_json() or {}).get("confirm") == os.path.basename(dev),
             f"na disku jsou oddíly s daty – pro smazání napiš {os.path.basename(dev)}")
    imp = [p["name"] for p in importable() if dev in p["devices"]]
    need(not imp or (request.get_json() or {}).get("confirm") == imp[0],
         f"disk patří k poolu {imp[0] if imp else ''}, který jde importovat – pro smazání napiš jeho název")
    wipe_disk(dev)
    trim_refresh()
    return jsonify({"ok": True})


def wipe_disk(dev):
    for part in sorted(set(run("lsblk", "-ln", "-o", "PATH", dev, check=False).split()), reverse=True):
        # jen disk a jeho oddíly – LVM / mdraid nad nimi (/dev/mapper, /dev/md…) pomocník odmítne a nemá to smysl
        if re.match(r"^/dev/(sd[a-z]+|vd[a-z]+|nvme\d+n\d+)(p?\d+)?\Z", part):
            try:
                run("zpool", "labelclear", "-f", part, check=False)
            except CmdError:
                pass
    run("wipefs", "-a", dev, check=False)
    run("udevadm", "settle", check=False)


@app.post("/api/pool/create")
@login_required
def api_pool_create():
    d = request.get_json() or {}
    name, layout, devs = d.get("name", ""), d.get("layout", ""), list(d.get("disks") or [])
    spare = bool(d.get("spare"))
    need_pool_name_free(name)
    need(NAME_RE.match(name) and name not in [p["name"] for p in pools()] and name not in SYSTEM_POOL_NAMES,
         "neplatný nebo obsazený název poolu (rpool a bpool patří systému)")
    minimum = {"stripe": 1, "mirror": 2, "mirrors": 4, "raidz1": 3, "raidz2": 4, "raidz3": 5}
    need(layout in minimum, "neznámé rozložení")
    need(len(set(devs)) == len(devs), "disk vybrán dvakrát")
    data_devs = devs[:-1] if spare else devs
    need(len(data_devs) >= minimum[layout], f"rozložení potřebuje aspoň {minimum[layout]} datové disky")
    need(layout != "mirrors" or len(data_devs) % 2 == 0, "zrcadla po dvou potřebují sudý počet disků")
    free = {x["path"]: x for x in disk_info() if not x["system"] and not x["fstypes"]}
    for dev in devs:
        need(dev in free, f"{dev} není volný disk")
    path = lambda x: free[x]["byid"] or x
    if layout == "stripe":
        vdevs = [path(x) for x in data_devs]
    elif layout == "mirrors":
        vdevs = []
        for i in range(0, len(data_devs), 2):
            vdevs += ["mirror", path(data_devs[i]), path(data_devs[i + 1])]
    else:
        vdevs = [layout] + [path(x) for x in data_devs]
    if spare:
        vdevs += ["spare", path(devs[-1])]
    run("zpool", "create", "-f", "-o", "ashift=12", "-o", "autoexpand=on", "-O", "compression=lz4", "-O", "atime=off",
        "-O", "xattr=sa", "-O", "acltype=posixacl", "-m", f"/{name}", name, *vdevs)
    if not re.match(r"^pool\d*\Z", name, re.I):     # vlastní jméno z průvodce = i zobrazovaný název (výchozí pool1 → „Pool 1“)
        c = config()
        labels = c.get("pool_labels", {})
        if name not in labels.values():
            labels[name] = name
            c["pool_labels"] = labels
            save_json(CONF, c)
    trim_refresh()
    return jsonify({"ok": True})


def importable():
    """Pooly na připojených discích, které jde importovat (např. disky z jiného / přeinstalovaného NASu)."""
    dirs = ["/dev/disk/by-id"]
    info = [x for x in disk_info() if not x["system"]]
    if any(x["bypath"] for x in info):
        dirs.append("/dev/disk/by-path")        # disk bez sériového čísla (VMware bez disk.EnableUUID) – stálé jméno podle pozice
    if any(not x["byid"] for x in info):
        dirs.append("/dev")                     # disk bez jakéhokoli trvalého označení – jinak by pool nebyl vidět
    out, seen = [], set()
    for ddir in dirs:
        for st in _importable_in(ddir):
            if st["id"] not in seen:
                seen.add(st["id"])
                st["dir"] = ddir
                out.append(st)
    return out


def import_dir(ddir):
    """Složka pro zpool import -d – jen tyto tři (helper jiné nepovolí)."""
    return ddir if ddir in ("/dev", "/dev/disk/by-path") else "/dev/disk/by-id"


def _importable_in(ddir):
    txt = run("zpool", "import", "-d", "/dev" if ddir == "/dev" else "/dev/disk/by-path" if ddir == "/dev/disk/by-path" else "/dev/disk/by-id", check=False)
    out = []
    for block in re.split(r"(?m)^(?=\s*pool: )", txt):
        if not re.search(r"^\s*pool: ", block, re.M):
            continue
        st = parse_status(block)

        def leaf(n):                            # import vypisuje disky bez cesty (jen název z by-id)
            if not n["children"] and not n.get("group") and not n.get("dev"):
                link = import_dir(ddir) + "/" + n["name"]
                n["dev"] = resolve(link if ddir != "/dev" and os.path.exists(link) else n["name"])
            for c in n["children"]:
                leaf(c)
        for v in st["vdevs"]:
            leaf(v)
        st["devices"] = [x for x in pool_devices(st) if x.startswith("/dev/")]
        st["foreign"] = "another system" in (st["status"] + st["action"]) or "jiný systém" in st["status"]
        st["ok"] = st["state"] in ("ONLINE", "DEGRADED")
        out.append(st)
    return out


@app.get("/api/pool/importable")
@login_required
def api_pool_importable():
    return jsonify(importable())


@app.post("/api/pool/import")
@login_required
def api_pool_import():
    d = request.get_json() or {}
    pid, new = str(d.get("id", "")), (d.get("name") or "").strip()
    cand = [p for p in importable() if p["id"] == pid]
    need(pid.isdigit() and cand, "pool už není k dispozici – obnov stránku")
    p = cand[0]
    need(p["ok"], "pool nejde importovat – chybí disky nebo je poškozený")
    have = [x["name"] for x in pools()]
    target = new or p["name"]
    need(NAME_RE.match(target), "název poolu: písmena, čísla, _ . -")
    need(target not in SYSTEM_POOL_NAMES, "názvy rpool a bpool patří systému – při importu zvol jiný název")
    need(target.lower() not in RESERVED_POOL_NAMES, f"název {target} patří systémové složce /{target} – při importu zvol jiný název")
    need(target not in have, f"pool {target} už v NASu je – zvol pro importovaný jiný název")
    run("zpool", "import", "-d", "/dev" if p.get("dir") == "/dev" else "/dev/disk/by-path" if p.get("dir") == "/dev/disk/by-path" else "/dev/disk/by-id", *(["-f"] if d.get("force") or p["foreign"] else []), "-N",
        pid, *([target] if target != p["name"] else []))
    # bez připojení: cizí pool může mít složky s přípojným bodem /etc, /root… – ty by překryly systém –
    # nebo přípojný bod poolu, který už v NASu je (dva NASy s výchozím POOL1, import pod jiným názvem): připojil by
    # se přes něj, zakryl jeho data a sdílení by zapisovalo do cizího poolu
    taken = [l.split("\t")[1] for l in run("zfs", "list", "-H", "-o", "name,mountpoint", "-t", "filesystem", check=False).splitlines()
             if l.count("\t") == 1 and l.split("\t")[0].split("/")[0] in have and l.split("\t")[1].startswith("/")]
    hit = lambda mp: any(mp == t or mp.startswith(t.rstrip("/") + "/") or t.startswith(mp.rstrip("/") + "/") for t in taken)
    root_mp = run("zfs", "get", "-H", "-o", "value", "mountpoint", target, check=False).strip()
    if root_mp.startswith("/") and root_mp != f"/{target}" and hit(root_mp):
        run("zfs", "set", f"mountpoint=/{target}", target)     # pool pod novým názvem → i složka podle nového názvu
    bad = []
    for l in run("zfs", "list", "-H", "-r", "-o", "name,mountpoint,canmount", "-t", "filesystem", target, check=False).splitlines():
        f = l.split("\t")
        if len(f) == 3 and f[2] != "off" and f[1].startswith("/") and \
                (f[1] == "/" or f[1].strip("/").split("/")[0].lower() in RESERVED_POOL_NAMES or hit(f[1])):
            bad.append(f"{f[0]} → {f[1]}")
    if bad:
        run("zpool", "export", target, check=False)
        need(False, "pool má složky, které by se připojily do systémových složek (" + ", ".join(bad[:5]) +
             ") nebo přes jiný pool tohoto NASu – import zrušen. Uprav přípojné body na jiném počítači (zfs set mountpoint=…).")
    run("zfs", "mount", "-a", check=False)
    apply_shares()                                   # sdílení z obnovené zálohy začnou fungovat
    cfg = None
    try:                                             # záloha nastavení Holboxu na poolu → web nabídne obnovu
        items = [x for x in found_items() if x.get("pool") == target and not x.get("bad")]
        if items and not items[0].get("current"):
            cfg = items[0]
    except CmdError:
        pass
    kick()
    ic = iscsi_conf()
    if target != p["name"] and any(x.get("pool") == p["name"] for x in ic["disks"]):
        for x in ic["disks"]:                        # pool importovaný pod jiným názvem → iSCSI disky jdou s ním
            if x.get("pool") == p["name"]:
                x["pool"] = target
        save_json(ISCSI, ic)
    if any(x.get("pool") == target for x in ic["disks"]):
        try:
            priv("iscsi_apply")                      # iSCSI disky z tohoto poolu
        except CmdError:
            pass
    notify("info", f"Pool {target} importován", f"Disky: {', '.join(x.replace('/dev/', '') for x in p['devices'])}")
    trim_refresh()
    return jsonify({"ok": True, "name": target, "cfg": cfg})


@app.post("/api/pool/<name>/export")
@login_required
def api_pool_export(name):
    """Bezpečné odpojení poolu (přenos disků do jiného NASu, odpojení USB disku se zálohou). Data zůstanou."""
    check_pool(name)
    need((request.get_json() or {}).get("confirm") == name, "pro odpojení napiš název poolu")
    need_no_vms(name, "odpojit")
    need_no_iscsi(name, "odpojit")
    shared = [s["name"] for s in load_json(SHARES, []) if s["dataset"] == name or s["dataset"].startswith(name + "/")]
    if shared:                                      # sdílení dočasně vypnout, aby Samba nedržela soubory
        apply_shares(skip_pool=name)
    try:
        zpool_busy_retry(name, lambda: run("zpool", "export", name))
    except CmdError as e:
        apply_shares()
        if "pozastavený" in str(e) or "nereaguje" in str(e):
            raise
        raise CmdError("pool se nepodařilo odpojit – něco ho používá (otevřené soubory, Prohlížeč souborů, záloha): " + str(e))
    apply_shares()
    notify("info", f"Pool {name} odpojen", "Data na discích zůstala – pool jde znovu importovat.")
    return jsonify({"ok": True, "shares": shared})


@app.get("/api/disks/health")
@login_required
def api_disks_health():
    """Rychlá kontrola SMART (jen PASSED/FAILED) volných disků pro průvodce poolem."""
    out = {}
    used = set()
    for p in pools():
        try:
            used.update(pool_devices(pool_status(p["name"])))
        except CmdError:
            pass
    for x in disk_info():
        if x["system"] or x["path"] in used:      # disky v poolu průvodce nepotřebuje – a nebudit spící HDD
            continue
        if x["virtual"]:
            out[x["path"]] = "virtual"
            continue
        try:
            _rc, raw, _err = sh(["smartctl", "-n", "standby", "-H", "-j", x["path"]], timeout=20)
        except CmdError:                           # zařízení, které pomocník nepustí (neobvyklý typ) – nesmí shodit celou stránku
            out[x["path"]] = "unknown"
            continue
        try:
            ok = json.loads(raw).get("smart_status", {}).get("passed")
            out[x["path"]] = "ok" if ok else ("fail" if ok is False else "unknown")
        except ValueError:
            out[x["path"]] = "unknown"
    return jsonify(out)


# ---------------------------------------------------------------- SMART (stav disků, testy)

SMART_CACHE = {}                                   # klíč disku (sériové číslo) → (čas, souhrn); smartctl je pomalý a může budit disky
SMART_TTL = 600
# Nečitelné (pending) sektory: první hodinu jen „pozor“ (žlutě). Některá SSD (Crucial MX500) mívají počet na chvíli 0→1→0;
# stejně se chová upozornění smartd (archa-nas-smart-alert.sh ověří po hodině). Sériové číslo → čas, kdy se poprvé objevily.
SMART_PENDING = "/var/lib/mininas/smart-pending.json"
TRIM_STATE = "/var/lib/archa-nas/trim-state.json"   # trim.py: typy disků a stav TRIMu (zapisuje root, web čte)
PENDING_GRACE = 3600


def pending_since(serial, pending):
    """Čas prvního výskytu nečitelných sektorů na disku (None = žádné); stav přežije restart webu."""
    if not serial:
        return None
    seen = load_json(SMART_PENDING, {})
    if pending:
        if serial not in seen:
            seen[serial] = int(time.time())
            try:
                save_json(SMART_PENDING, seen)
            except OSError:
                return 0                           # čas nejde uložit → bez odkladu (radši CHYBA než věčné „ověřuje se“)
        return seen[serial]
    if serial in seen:
        seen.pop(serial)
        try:
            save_json(SMART_PENDING, seen)
        except OSError:
            pass
    return None


DISK_CLASSES = [                                   # třída HDD podle modelu → orientační životnost v hodinách
    (r"^ST\d+(NM|NE)", "CLASS SERVER (Seagate Exos)", 70000), (r"^ST\d+VN", "CLASS NAS (Seagate IronWolf)", 60000),
    (r"^ST\d+(VX|VM)", "CLASS SURVEILLANCE (Seagate SkyHawk)", 60000), (r"^ST\d+", "CLASS DESKTOP (Seagate Barracuda)", 50000),
    (r"^(WDC ?)?WD\d+EF", "CLASS NAS (WD Red)", 60000), (r"^(WDC ?)?WD\d+PUR", "CLASS SURVEILLANCE (WD Purple)", 60000),
    (r"^(WDC ?)?WD\d+(FRYZ|FYYZ|FBYZ|F9YZ)", "CLASS SERVER (WD Gold/Re)", 70000), (r"^(WDC ?)?WD\d+", "CLASS DESKTOP (WD Blue/Green)", 50000),
    (r"^(HUS|HUH|HUA|WUH)", "CLASS SERVER (HGST Ultrastar)", 70000), (r"^(TOSHIBA )?MG\d", "CLASS SERVER (Toshiba MG)", 70000),
    (r"^(TOSHIBA )?(HDWN|HDWG)", "CLASS NAS (Toshiba N300)", 60000), (r"^(SAMSUNG )?HD\d+[A-Z]{2}", "CLASS DESKTOP (Samsung SpinPoint)", 50000),
    (r"^(TOSHIBA )?(DT01|HDWD)", "CLASS DESKTOP (Toshiba)", 50000)]


def disk_class(model):
    """Výrobci životnost v hodinách neuvádějí (jen MTBF) – třídy jsou orientační odhad (převzato z panelu Node-RED)."""
    m = str(model or "").upper()
    for rx, name, hours in DISK_CLASSES:
        if re.match(rx, m):
            return name, hours
    return "CLASS ? (neznámý typ)", 50000


def smart_summary(j):
    """Souhrn SMART z `smartctl -a -j` pro HDD, SATA/SAS SSD i NVMe: stav, teplota, hodiny, důležité čítače,
    poslední test a verdikt ok / warn / bad (+ důvody česky)."""
    if not j.get("smart_support", {}).get("available", "nvme_smart_health_information_log" in j):
        return {"supported": False}
    nv = j.get("nvme_smart_health_information_log")
    attrs = {a.get("id"): a for a in j.get("ata_smart_attributes", {}).get("table", [])}
    raw = lambda i: int(attrs[i]["raw"]["value"]) if i in attrs else None
    out = {"supported": True, "type": "nvme" if nv else "ata" if attrs else "scsi",
           "rotational": (j.get("rotation_rate") or 0) > 0, "model": j.get("model_name") or j.get("scsi_model_name", ""),
           "passed": j.get("smart_status", {}).get("passed"), "temp": (j.get("temperature", {}).get("current") or None),   # 0 °C = disk teplotu nezná (virtuální/LIO) → nezobrazovat
           "hours": j.get("power_on_time", {}).get("hours"), "reallocated": raw(5), "pending": raw(197),
           "uncorrectable": raw(198), "crc": raw(199), "testing": None, "last_test": None}
    if nv:
        out.update(media_errors=nv.get("media_errors"), critical_warning=nv.get("critical_warning"),
                   wear=nv.get("percentage_used"), spare=nv.get("available_spare"))
    elif j.get("endurance_used"):
        out["wear"] = j["endurance_used"].get("current_percent")
    else:                                          # SATA SSD: zbývající životnost (normalizovaná hodnota) podle výrobce
        for i in (202, 231, 233, 177, 169, 173):   # Crucial/Micron, obecný, Intel, Samsung, WD/SanDisk, starší Micron/Samsung (průměr mazání bloků)
            if i in attrs and isinstance(attrs[i].get("value"), int) and not out["rotational"]:
                out["wear"] = max(0, 100 - attrs[i]["value"])
                break
    if out["rotational"]:                          # HDD opotřebení nehlásí → provoz vůči orientační životnosti třídy
        out["class"], life_h = disk_class(out["model"])
        out["life_hours"] = life_h
        out["life"] = min(100, round(out["hours"] / life_h * 100)) if out["hours"] is not None else None
    if j.get("scsi_grown_defect_list") is not None:
        out["reallocated"] = j["scsi_grown_defect_list"]
    # poslední test a běžící test
    st = j.get("ata_smart_data", {}).get("self_test", {}).get("status", {})
    if st.get("remaining_percent") is not None:
        out["testing"] = 100 - st["remaining_percent"]
    nlog = j.get("nvme_self_test_log", {})
    if nlog.get("current_self_test_operation", {}).get("value"):
        out["testing"] = nlog.get("current_self_test_completion_percent", 0)
    tbl = j.get("ata_smart_self_test_log", {}).get("standard", {}).get("table", [])
    if tbl:
        t = tbl[0]
        out["last_test"] = {"type": t.get("type", {}).get("string", ""), "ok": t.get("status", {}).get("passed", False),
                            "result": t.get("status", {}).get("string", ""), "hours": t.get("lifetime_hours")}
    elif nlog.get("table"):
        t = nlog["table"][0]
        res = t.get("self_test_result", {})
        out["last_test"] = {"type": t.get("self_test_code", {}).get("string", ""), "ok": res.get("value") == 0,
                            "result": res.get("string", ""), "hours": t.get("power_on_hours")}
    # verdikt
    bad, warn = [], []
    if out["passed"] is False:
        bad.append("disk sám hlásí blížící se selhání")
    if out["pending"]:
        since = pending_since(j.get("serial_number"), out["pending"])
        if since is not None and time.time() - since < PENDING_GRACE:
            warn.append(f"nečitelné sektory: {out['pending']} – ověřuje se (u některých SSD zmizí samy)")
        else:
            bad.append(f"nečitelné sektory: {out['pending']}")
    else:
        pending_since(j.get("serial_number"), 0)
    if out["uncorrectable"]:
        bad.append(f"neopravitelné sektory: {out['uncorrectable']}")
    if out["last_test"] and not out["last_test"]["ok"] and out["testing"] is None:
        bad.append("poslední SMART test selhal")
    if nv and nv.get("critical_warning"):
        bad.append("NVMe kritické varování")
    if nv and nv.get("media_errors"):
        bad.append(f"chyby média: {nv['media_errors']}")
    if out["reallocated"]:
        warn.append(f"přemapované sektory: {out['reallocated']}")
    # chyby přenosu (CRC) jen zobrazit – staré chyby kabelu nejsou problém, nový nárůst hlásí smartd
    if out["temp"] and out["temp"] >= (70 if nv else 60):
        warn.append(f"vysoká teplota: {out['temp']} °C")
    if out.get("wear") is not None and out["wear"] >= 90:
        warn.append(f"opotřebení SSD: {out['wear']} %")
    out["verdict"] = "bad" if bad else "warn" if warn else "ok"
    out["reasons"] = bad + warn
    return out


def disk_smart(path, fresh=False, key=None):
    """key = sériové číslo: jiný disk na stejném /dev/sdX (výměna) nesmí dostat údaje toho starého."""
    key = key or path
    c = SMART_CACHE.get(key)
    if c and not fresh and time.time() - c[0] < SMART_TTL:
        return c[1]
    rc, out, _err = sh(["smartctl", "-n", "standby", "-a", "-j", path], timeout=40)
    try:
        j = json.loads(out or "{}")
    except ValueError:
        j = {}
    if rc & 2 and "standby" in json.dumps(j.get("smartctl", {}).get("messages", [])).lower():
        # spí: poslední známé údaje, ale bez „běží test“ (spící disk netestuje) a bez obnovení času – po TTL se zkusí znovu
        res = dict(c[1], standby=True, testing=None) if c else {"supported": None, "standby": True}
        SMART_CACHE[key] = (c[0] if c else time.time(), res)
        return res
    elif j.get("device", {}).get("protocol") is None and not j.get("smart_support"):
        res = {"supported": False}
    else:
        res = smart_summary(j)
    SMART_CACHE[key] = (time.time(), res)
    return res


@app.get("/api/disks/smart")
@login_required
def api_disks_smart():
    fresh = request.args.get("fresh") == "1"
    return jsonify({d["path"]: disk_smart(d["path"], fresh, disk_key(d)) for d in disk_info()})


@app.post("/api/disks/smart/test")
@login_required
def api_disk_smart_test():
    d = request.get_json() or {}
    dev, kind = d.get("dev", ""), d.get("type")
    need(kind in ("short", "long"), "neznámý typ testu")
    x = next((x for x in disk_info() if x["path"] == dev), None)
    need(x, "neznámý disk")
    sm = disk_smart(dev, fresh=True, key=disk_key(x))
    need(sm.get("supported") or sm.get("standby"), "disk SMART nepodporuje")   # spící disk test probudí
    need(sm.get("testing") is None, "na disku už test běží")
    run("smartctl", "-t", kind, dev)
    SMART_CACHE.pop(disk_key(x), None)
    return jsonify({"ok": True})


@app.post("/api/disk/locate")
@login_required
def api_disk_locate():
    """Najdi disk: minutu bliká jeho LED (disk se jen čte), on=false blikání zastaví."""
    d = request.get_json() or {}
    x = next((x for x in disk_info() if x["path"] == d.get("dev")), None)
    need(x, "neznámý disk")
    dev = os.path.realpath(x["path"])
    r = priv("disk_locate", dev=dev, on=bool(d.get("on")))
    need(r.get("rc", 0) == 0, (r.get("err") or "").strip() or "blikání se nepodařilo spustit")
    return jsonify({"ok": True, "secs": 60 if d.get("on") else 0})


@app.get("/api/space/view")
@login_required
def api_space_view():
    """Co zabírá místo: jedna úroveň rozboru složky (podsložky, soubory přímo v ní, největší soubory)."""
    return jsonify(priv("space_view", ds=request.args.get("ds", ""), path=request.args.get("path", "")))


@app.post("/api/space/scan")
@login_required
def api_space_scan():
    r = priv("space_scan", ds=(request.get_json() or {}).get("ds", ""))
    need(r.get("rc", 0) == 0, (r.get("err") or "").strip() or "prohledání se nepodařilo spustit")
    return jsonify({"ok": True})


@app.get("/api/pools/labels")
@login_required
def api_pool_labels():
    return jsonify({p["name"]: p["label"] for p in pools()})


@app.post("/api/pool/<name>/label")
@login_required
def api_pool_label(name):
    check_pool(name)
    label = re.sub(r"[<>\r\n]", "", (request.get_json() or {}).get("label", "")).strip()[:40]
    need(label, "zadej název")
    c = config()
    others = {k: v for k, v in c.get("pool_labels", {}).items() if k != name}
    need(label not in others.values(), "tento název už má jiný pool")
    others[name] = label
    c["pool_labels"] = others
    save_json(CONF, c)
    return jsonify({"ok": True})


@app.post("/api/disk/position")
@login_required
def api_disk_position():
    """Kde disk ve skříni fyzicky je (vlastní popis) – ukáže se v Úložišti i v upozorněních."""
    data = request.get_json() or {}
    dev = str(data.get("dev", ""))
    check_dev(dev)
    d = next((x for x in disk_info() if x["path"] == dev), None)
    need(d, "neznámý disk")
    need(not config().get("disk_lock"), "pozice disků jsou zamčené – nejdřív odemkni zámek")
    key = disk_key(d)
    need(key, "disk nemá sériové číslo – pozici nejde uložit")
    pos = re.sub(r"[<>\r\n]", "", str(data.get("pos", ""))).strip()[:40]
    c = config()
    m = c.setdefault("disk_pos", {})
    if pos:
        m[key] = {"pos": pos, "byid": os.path.basename(d["byid"])}
    else:
        m.pop(key, None)
    save_json(CONF, c)
    return jsonify({"ok": True})


@app.post("/api/disk/order")
@login_required
def api_disk_order():
    """Pořadí šuplíků (jen zobrazení – Úložiště i Přehled). Seznam klíčů disků (sériové číslo / by-id);
    disky, které teď v NASu nejsou, si pořadí ponechají za nimi."""
    data = request.get_json() or {}
    lst = data.get("order")
    need(isinstance(lst, list) and len(lst) <= 256, "neplatné pořadí")
    need(not config().get("disk_lock"), "pozice disků jsou zamčené – nejdřív odemkni zámek")
    new = []
    for k in lst:
        k = re.sub(r"[^\w .:-]", "", str(k))[:120]
        if k and k not in new:
            new.append(k)
    c = config()
    c["disk_order"] = (new + [k for k in c.get("disk_order") or [] if k not in new])[:256]
    save_json(CONF, c)
    return jsonify({"ok": True})


@app.post("/api/disk/lock")
@login_required
def api_disk_lock():
    """Zámek šuplíků: zamčeno = disky nejde přesouvat ani měnit jejich popis pozice (ochrana před nechtěným přetažením).
    Výměna disku se zaškrtnutým „stejná šachta“ funguje i se zámkem."""
    data = request.get_json() or {}
    c = config()
    if data.get("lock"):
        c["disk_lock"] = True
    else:
        c.pop("disk_lock", None)
    save_json(CONF, c)
    return jsonify({"ok": True, "lock": bool(c.get("disk_lock"))})


@app.post("/api/pool/<name>/destroy")
@login_required
def api_pool_destroy(name):
    check_pool(name)
    d = request.get_json() or {}
    need(d.get("confirm") == name, "pro smazání poolu napiš jeho název")
    need_no_vms(name, "smazat")
    need_no_iscsi(name, "smazat")
    devs = pool_devices(pool_status(name))
    apply_shares(skip_pool=name)                  # sdílení vypnout – soubory na poolu nesmí být otevřené
    try:
        zpool_busy_retry(name, lambda: run("zpool", "destroy", "-f", name))
    except CmdError:
        apply_shares()                            # nepovedlo se – sdílení zpět, nastavení zůstává
        raise
    save_json(SHARES, [s for s in load_json(SHARES, []) if s["dataset"].split("/")[0] != name])
    apply_shares()
    uq = load_json(UQUOTA, {})
    if any(k.split("/")[0] == name for k in uq):
        save_json(UQUOTA, {k: v for k, v in uq.items() if k.split("/")[0] != name})
    c = config()
    c.get("pool_labels", {}).pop(name, None)
    save_json(CONF, c)
    for dev in devs:          # disky rovnou uvolnit, ať jdou hned znovu použít (chybějící disk přeskočit)
        if os.path.exists(dev):
            try:
                wipe_disk(dev)
            except CmdError:
                pass
    return jsonify({"ok": True})


# Odkazy na ostatní části webu (až na konci souboru – části se navzájem volají,
# import tady funguje v libovolném pořadí načtení).
from archaweb.cfgsync import found_items, kick
from archaweb.apps import ISCSI, iscsi_conf, need_no_iscsi
from archaweb.hw import unit_state
from archaweb.notify import notify, scrub_schedule
from archaweb.shares import apply_shares
