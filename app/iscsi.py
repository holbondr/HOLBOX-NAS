#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – iSCSI disky (LIO v jádře + ZFS zvol). Běží jako root (pomocník, služba archa-nas-iscsi).

  iscsi.py apply                      – LIO podle /etc/mininas/iscsi.json (zapnuté disky), cizí objekty nechá být
  iscsi.py stop                       – odebere naše cíle z LIO (vypínání NASu – zvoly pustí pool)
  iscsi.py status                     – připojení (sezení) k našim cílům → JSON
  iscsi.py create <pool> <name> <bajty> <thin 0/1>
  iscsi.py resize <pool> <name> <bajty>   (jen zvětšení)
  iscsi.py destroy <pool> <name>

Disk = zvol <pool>/iscsi-<name> (tenké přidělení = sparse, místo se zabírá podle obsahu; Windows
mazání vrací přes UNMAP/TRIM). Každý disk má vlastní cíl IQN, smí se k němu připojit jen jeden počítač
(ACL na jeho IQN) s heslem CHAP – dva počítače na jednom disku s NTFS by data rozbily.
"""
import json
import os
import re
import subprocess
import sys
import time

CONF = "/etc/mininas/iscsi.json"
PREFIX = "iscsi-"
SO_PREFIX = "archa_"
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,30}\Z")
POOL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}\Z")
IQN_RE = re.compile(r"^iqn\.\d{4}-\d{2}\.[a-z0-9][a-z0-9.-]*(:[a-z0-9][a-z0-9.:_-]*)?\Z")
SECRET_RE = re.compile(r"^[A-Za-z0-9]{12,16}\Z")
BASE_RE = re.compile(r"^iqn\.\d{4}-\d{2}\.[a-z0-9.-]+:[a-z0-9-]+\Z")
PORT = 3260


class Bad(Exception):
    pass


def chk(c, msg):
    if not c:
        raise Bad(msg)


def sh(*a, timeout=120):
    p = subprocess.run(list(a), capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout, p.stderr


def conf():
    """Nastavení z webu (soubor patří uživateli archa – root ho znovu ověří)."""
    try:
        c = json.load(open(CONF))
    except (OSError, ValueError):
        c = {}
    if not isinstance(c, dict):                  # poškozený soubor nesmí shodit start ani vypnutí
        c = {}
    base = str(c.get("base", ""))
    out = []
    for d in (c.get("disks") if isinstance(c.get("disks"), list) else []):
        if not isinstance(d, dict):
            continue
        if NAME_RE.match(str(d.get("name", ""))) and POOL_RE.match(str(d.get("pool", ""))) \
                and IQN_RE.match(str(d.get("initiator", ""))) and SECRET_RE.match(str(d.get("chap_secret", ""))):
            out.append({k: d[k] for k in ("name", "pool", "initiator", "chap_secret")} | {"enabled": bool(d.get("enabled", True))})
    return {"base": base if BASE_RE.match(base) else "", "disks": out}


def zvol(pool, name):
    return f"{pool}/{PREFIX}{name}"


def ensure_pkgs():
    if sh("dpkg-query", "-W", "-f=${Status}", "python3-rtslib-fb")[1] == "install ok installed":
        return ""
    if os.environ.get("ARCHA_BOOT"):
        # při startu NASu neinstalovat (čekání na apt až 20 min by zdrželo start) – jen upozornit; nainstaluje se
        # při první úpravě iSCSI ve webu (např. po obnově nastavení na čisté instalaci)
        try:
            with open("/var/lib/archa-nas/events-in.jsonl", "a") as f:
                f.write(json.dumps({"src": "iscsi", "level": "warn", "title": "iSCSI disky se po startu nespustily",
                                    "text": "Chybí programy pro iSCSI. Otevři stránku iSCSI disky a ulož nastavení – doinstalují se (potřeba internet).",
                                    "t": int(time.time())}, ensure_ascii=False) + "\n")
        except OSError:
            pass
        return "chybí programy pro iSCSI (při startu se neinstalují)"
    env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
    opts = ["-y", "--no-install-recommends", "-o", "DPkg::Lock::Timeout=300", "-o", "Dpkg::Options::=--force-confold"]
    for attempt in (0, 1):
        if attempt:
            end = time.time() + 600                # zámek seznamů (/var/lib/apt/lists/lock) DPkg::Lock::Timeout nehlídá
            while (u := subprocess.run(["apt-get", "-o", "DPkg::Lock::Timeout=300", "update"], capture_output=True,
                                       text=True, env=env, timeout=300)).returncode and "lists/lock" in u.stderr \
                    and time.time() < end:
                time.sleep(10)
        p = subprocess.run(["apt-get", *opts, "install", "python3-rtslib-fb"], capture_output=True, text=True, env=env, timeout=240)
        if p.returncode == 0:
            # konfiguraci LIO obnovuje při startu archa-nas-iscsi.service z iscsi.json, ne targetctl ze své zálohy
            sh("systemctl", "disable", "--now", "rtslib-fb-targetctl")
            sh("systemctl", "mask", "rtslib-fb-targetctl")       # aktualizace balíčku ho nesmí spustit (ExecStop = targetctl clear)
            return ""
    return "nepodařilo se nainstalovat programy pro iSCSI – je NAS připojený k internetu? " + (p.stderr or p.stdout).strip()[-200:]


def lio():
    for m in ("target_core_mod", "target_core_iblock", "iscsi_target_mod"):
        sh("modprobe", m)
    from rtslib_fb import RTSRoot, FabricModule
    return RTSRoot(), FabricModule("iscsi")


def ours(c, t):
    """Náš cíl: IQN s naším základem, nebo cíl nad naším úložištěm (archa_*) – i se starším základem (např. po obnově)."""
    if c["base"] and t.wwn.startswith(c["base"] + "."):
        return True
    try:
        return any(l.storage_object.name.startswith(SO_PREFIX) for g in t.tpgs for l in g.luns)
    except Exception:  # noqa
        return False


def apply():
    c = conf()
    err = ensure_pkgs()
    if err:
        return {"ok": False, "error": err}
    if sh("systemctl", "is-enabled", "rtslib-fb-targetctl")[1].strip() != "masked":
        sh("systemctl", "disable", "--now", "rtslib-fb-targetctl")
        sh("systemctl", "mask", "rtslib-fb-targetctl")   # aktualizace balíčku ho nesmí spustit (ExecStop = targetctl clear)   # LIO obnovuje archa-nas-iscsi.service, ne stará záloha targetctl
    from rtslib_fb import BlockStorageObject, Target, TPG, LUN, NetworkPortal, NodeACL, MappedLUN
    root, fab = lio()
    want = {}
    missing = []
    for d in c["disks"]:
        dev = f"/dev/zvol/{zvol(d['pool'], d['name'])}"
        if not d["enabled"]:
            continue
        if not os.path.exists(dev):
            missing.append(d["name"])                  # pool není připojený / zvol chybí
            continue
        want[f"{c['base']}.{d['name']}"] = dict(d, dev=os.path.realpath(dev))
    # pryč: naše cíle a úložiště, která už nemají být
    for t in list(root.targets):
        if t.fabric_module.name == "iscsi" and ours(c, t) and t.wwn not in want:
            t.delete()
    wanted_so = {SO_PREFIX + d["name"]: d for d in want.values()}
    for so in list(root.storage_objects):
        if so.name.startswith(SO_PREFIX) and so.plugin == "block" and \
                (so.name not in wanted_so or os.path.realpath(so.udev_path) != wanted_so[so.name]["dev"]):
            for lun in list(so.attached_luns):
                lun.delete()
            so.delete()
    errors = []
    for wwn, d in want.items():
        try:
            son = SO_PREFIX + d["name"]
            so = next((s for s in root.storage_objects if s.name == son), None) or BlockStorageObject(son, dev=d["dev"])
            for a, v in (("emulate_tpu", "1"), ("emulate_tpws", "1"), ("emulate_write_cache", "1"), ("is_nonrot", "1")):
                try:
                    if so.get_attribute(a) != v:
                        so.set_attribute(a, v)
                except Exception:  # noqa – ne každé jádro / zařízení atribut dovolí
                    pass
            t = Target(fab, wwn)
            tpg = TPG(t, 1)
            for a, v in (("authentication", "1"), ("generate_node_acls", "0"), ("demo_mode_write_protect", "1"), ("cache_dynamic_acls", "0")):
                if tpg.get_attribute(a) != v:
                    tpg.set_attribute(a, v)
            if not any(p.ip_address == "0.0.0.0" and p.port == PORT for p in tpg.network_portals):
                NetworkPortal(tpg, "0.0.0.0", PORT)
            lun = next((l for l in tpg.luns if l.lun == 0), None)
            if lun and lun.storage_object.name != son:
                lun.delete()
                lun = None
            lun = lun or LUN(tpg, 0, so)
            for acl in list(tpg.node_acls):
                if acl.node_wwn != d["initiator"]:
                    acl.delete()                       # jiný počítač → pryč (jeden disk = jeden počítač)
            acl = next((a for a in tpg.node_acls if a.node_wwn == d["initiator"]), None) or NodeACL(tpg, d["initiator"])
            if acl.chap_userid != d["initiator"]:
                acl.chap_userid = d["initiator"]
            if acl.chap_password != d["chap_secret"]:
                acl.chap_password = d["chap_secret"]
            if not any(m.mapped_lun == 0 for m in acl.mapped_luns):
                MappedLUN(acl, 0, lun)
            tpg.enable = True
        except Exception as e:  # noqa – jeden vadný disk nesmí zastavit ostatní
            errors.append(f"{d['name']}: {e}")
    if errors:
        return {"ok": False, "error": "iSCSI: " + "; ".join(errors)[:400], "missing": missing}
    return {"ok": True, "missing": missing}


def stop():
    c = conf()
    try:
        root, _ = lio()
    except ImportError:
        return {"ok": True}
    for t in list(root.targets):
        if t.fabric_module.name == "iscsi" and ours(c, t):
            t.delete()
    for so in list(root.storage_objects):
        if so.name.startswith(SO_PREFIX) and not list(so.attached_luns):
            so.delete()
    return {"ok": True}


def status():
    c = conf()
    out = {}
    try:
        root, _ = lio()
    except ImportError:
        return {"ok": True, "disks": out, "running": False}
    for t in root.targets:
        if t.fabric_module.name != "iscsi" or not ours(c, t) or not t.wwn.startswith(c["base"] + "."):
            continue
        name = t.wwn[len(c["base"]) + 1:]
        conns = []
        for tpg in t.tpgs:
            for acl in tpg.node_acls:
                s = acl.session
                if s and s.get("state") == "LOGGED_IN":
                    conns += [x.get("address", "") for x in s.get("connections", [])]
        out[name] = {"active": True, "sessions": conns}
    return {"ok": True, "disks": out, "running": True}


def create(pool, name, size, thin):
    chk(POOL_RE.match(pool) and NAME_RE.match(name), "neplatný název")
    chk(size >= 10 ** 9, "velikost aspoň 1 GB")
    z = zvol(pool, name)
    rc, _, _ = sh("zfs", "list", "-H", z)
    chk(rc != 0, "disk s tímto názvem už v poolu je")
    args = ["zfs", "create"] + (["-s"] if thin else []) + ["-V", str(size), "-o", "volblocksize=16K", "-o", "compression=lz4",
                                                           "-o", "org.archa:iscsi=1", z]
    rc, _, err = sh(*args, timeout=120)
    chk(rc == 0, (err.strip() or "zfs create selhal")[-300:])
    sh("udevadm", "settle", timeout=30)
    return {"ok": True}


def resize(pool, name, size):
    z = zvol(pool, name)
    rc, out, _ = sh("zfs", "get", "-Hpo", "value", "volsize,refreservation", z)
    chk(rc == 0, "disk nenalezen")
    cur, refres = [int(x) if x.isdigit() else 0 for x in out.split()]
    chk(size > cur, "disk jde jen zvětšit (zmenšení by poškodilo data ve Windows)")
    size = (size + (16 << 10) - 1) // (16 << 10) * (16 << 10)        # násobek volblocksize
    rc, _, err = sh("zfs", "set", f"volsize={size}", z)
    chk(rc == 0, (err.strip() or "zvětšení selhalo")[-300:])
    if refres:                                    # plné přidělení: rezervace roste s diskem
        sh("zfs", "set", "refreservation=auto", z)
    return {"ok": True}


def destroy(pool, name):
    z = zvol(pool, name)
    rc, out, _ = sh("zfs", "get", "-Ho", "value", "org.archa:iscsi", z)
    chk(rc == 0 and out.strip() == "1", "to není iSCSI disk Holbox NAS")
    rc, _, err = sh("zfs", "destroy", "-r", z, timeout=300)
    chk(rc == 0, (err.strip() or "smazání selhalo")[-300:])
    return {"ok": True}


if __name__ == "__main__":
    a = sys.argv[1:]
    try:
        if a[:1] == ["apply"]:
            r = apply()
        elif a[:1] == ["stop"]:
            r = stop()
        elif a[:1] == ["status"]:
            r = status()
        elif a[:1] == ["create"] and len(a) == 5:
            r = create(a[1], a[2], int(a[3]), a[4] == "1")
        elif a[:1] == ["resize"] and len(a) == 4:
            r = resize(a[1], a[2], int(a[3]))
        elif a[:1] == ["destroy"] and len(a) == 3:
            r = destroy(a[1], a[2])
        else:
            sys.exit(__doc__)
    except Bad as e:
        r = {"ok": False, "error": str(e)}
    print(json.dumps(r, ensure_ascii=False))
    # při startu NASu služba zůstane „aktivní“ i po chybě jednoho disku – jinak by se při vypnutí neuvolnily zvoly ostatních
    if r.get("error"):
        print("iSCSI:", r["error"], file=sys.stderr)
