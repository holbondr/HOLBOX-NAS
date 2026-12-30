#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – privilegovaný pomocník (root).

Web (mininas.py) běží jako neprivilegovaný uživatel `archa`; vše, co potřebuje roota, žádá tady
přes unixový socket /run/archa-nas-helper/helper.sock (přístup jen skupina archa).
Pomocník NEvykoná libovolný příkaz: přijímá jen pevný seznam operací a každý parametr ověří.
Konfiguraci Samby/NFS, sítě a návratový skript sítě skládá sám z ověřených údajů.

Protokol: jeden JSON požadavek na spojení {"op": ..., ...} → JSON odpověď {"rc", "out", "err"} nebo {"error"}.
"""
import base64
import grp
import hashlib
import ipaddress
import json
import os
import pwd
import re
import secrets
import shutil
import socket
import socketserver
import stat as _st
import struct
import subprocess
import tempfile
import sys
import threading
import time
import unicodedata
import urllib.parse

SOCK_DIR = "/run/archa-nas-helper"
SOCK = SOCK_DIR + "/helper.sock"
WEB_USER = WEB_GROUP = "archa"
APP = os.path.dirname(os.path.abspath(__file__))
CONF_DIR = "/etc/mininas"
SHARES = CONF_DIR + "/shares.json"
USERS = CONF_DIR + "/users.json"
GROUPS = CONF_DIR + "/groups.json"                # skupiny uživatelů (jen pro oprávnění sdílení – rozbalí se na jména)
UQUOTA = CONF_DIR + "/userquota.json"             # {dataset: {uživatel: bajty}} – kopie kvót ZFS, složky s kvótou = „soubory patří autorovi“
BACKUP_JOBS = CONF_DIR + "/backup.json"
SECRET_DIR = "/etc/archa-nas"                     # jen root: TLS klíč, SSH klíč záloh
ROOT_STATE = "/var/lib/archa-nas"                 # root zapisuje, web jen čte
BACKUP_KEY = SECRET_DIR + "/backup_ssh/id_ed25519"
EVENTS_IN = ROOT_STATE + "/events-in.jsonl"
SMB_INCLUDE = "/etc/samba/mininas.conf"
NFS_EXPORTS = "/etc/exports.d/mininas.exports"
NFS_FIX_LIST = "/var/lib/archa-nas/nfs-skupina.json"     # složky pro archa-nas-nfsprava (práva souborů z NFS)
NET_DIR = "/etc/systemd/network"
NET_BACKUP = "/var/lib/archa-nas/net-backup.network"
NET_SCRIPT = "/var/lib/archa-nas/net-rollback.sh"
NET_PENDING = "/var/lib/mininas/net-pending.json"
NET_UNIT = "archa-net-rollback"
UPDATE_UNIT = "archa-nas-update"
UPDATE_LOG = "/var/log/archa-nas-update.log"
UPDCHECK = f"{ROOT_STATE}/updcheck.json"          # zapisuje updcheck.py (hodinová kontrola verzí)
KERNEL_STATE = f"{ROOT_STATE}/kernel.json"          # zapisuje kernelcheck.py
ZFSBUILD_UNIT = "archa-nas-zfsbuild"
POWER_UNIT = "archa-nas-power"
PKG = "archa-nas"
SMB_USER, SMB_GROUP = "nas", "archa-users"
SNAP_FMT = "%Y-%m-%d_%H-%M-%S"

NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,62}"
DS = rf"{NAME}(/{NAME})*"
NAME_RE = re.compile(rf"^{NAME}\Z")
def mounted_dir(mp):
    """Přípojný bod je opravdu připojený dataset – ne obyčejná složka v nadřazeném sdílení (nepřipojený dataset), kterou
    by uživatel sdílení mohl vyměnit za odkaz třeba na /. Připojený přípojný bod vyměnit nejde (systém ho drží)."""
    return isinstance(mp, str) and mp.startswith("/") and mp != "/" and not os.path.islink(mp) and os.path.ismount(mp)


def unsafe_mounts():
    """Datasety datových poolů, které by se připojily přes systém (/, /etc, /usr…) – např. z podstrčeného disku."""
    data = set(pools())
    bad = []
    for l in sh(["zfs", "list", "-H", "-o", "name,mountpoint,canmount", "-t", "filesystem"])["out"].splitlines():
        f = l.split("\t")
        if len(f) != 3 or f[0].split("/")[0] not in data or f[2] == "off" or not f[1].startswith("/"):
            continue
        top = f[1].strip("/").split("/")[0]
        if f[1] == "/" or top.lower() in RESERVED_POOLS:
            bad.append(f"{f[0]} → {f[1]}")
    return bad


RESERVED_POOLS = ("bin", "boot", "dev", "etc", "home", "lib", "lib32", "lib64", "libx32", "media", "mnt", "opt", "proc",
                  "root", "run", "sbin", "srv", "sys", "tmp", "usr", "var", "snap", "archa-bpool", "archa-rpool")   # /<pool> by překryl systém
DS_RE = re.compile(rf"^{DS}\Z")
SNAP_RE = re.compile(rf"^{DS}@[A-Za-z0-9_.:-]+\Z")
DEV_RE = re.compile(r"^/dev/(disk/by-(id|path)/[A-Za-z0-9_.:-]+|sd[a-z]+|vd[a-z]+|nvme\d+n\d+)\Z")   # by-path: disk bez sériového čísla (VMware)
UNAME_RE = re.compile(r"^[a-z][a-z0-9_-]{1,31}\Z")
HOST_RE = re.compile(r"^[a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\Z")
IFACE_RE = re.compile(r"^[a-zA-Z0-9_.-]{1,15}\Z")
TZ_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_+-]{0,30}(/[A-Za-z0-9_+-]{1,30}){0,2}\Z")   # časové pásmo, např. America/New_York
ADDR_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9.-]{0,252})\Z")
RESERVED = {"root", "admin", "nobody", "daemon", "bin", "sys", "www-data", "sshd", "backup", "guest", "nogroup", "archa", "archa-vm", "anonymous"}


class Deny(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise Deny(msg)


def sh(argv, input=None, timeout=300):
    """Spustí příkaz. Po vypršení limitu ho zabije – a když nejde ukončit (zamrzlý v jádře na odpojeném disku),
    nechá ho být a vrátí chybu; subprocess.run by na něj čekal navždy a zablokoval by pomocníka i web."""
    p = subprocess.Popen(argv, stdin=subprocess.PIPE if input is not None else subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
    try:
        out, err = p.communicate(input, timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        try:
            out, err = p.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            return {"rc": 124, "out": "", "err": "příkaz nereaguje (disk nebo pool neodpovídá) – časový limit"}
        return {"rc": 124, "out": out or "", "err": (err or "") + " časový limit"}
    return {"rc": p.returncode, "out": out, "err": err}


def suspended_pools():
    """Pooly, které ZFS pozastavilo (disk zmizel) – zpool list na ně odpovídá i tak."""
    r = sh(["zpool", "list", "-H", "-o", "name,health"], timeout=20)
    return {l.split("\t")[0] for l in r["out"].splitlines() if l.endswith("\tSUSPENDED")}


SUSPENDED_MSG = ("pool {p} je pozastavený – disk se odpojil. Zapoj disk zpět (kabel, napájení) a klikni na Vymazat chyby. "
                 "Když to nepomůže, restartuj NAS (Restart / vypnutí → Vynucený restart).")


def save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def lan_subnet():
    """Domácí síť NASu (rozhraní s výchozí bránou) – výchozí klienti NFS, když u sdílení nejsou zadaní."""
    try:
        dev = json.loads(sh(["ip", "-j", "-4", "route", "show", "default"])["out"] or "[]")[0]["dev"]
        for a in json.loads(sh(["ip", "-j", "-4", "addr", "show", "dev", dev])["out"] or "[]")[0]["addr_info"]:
            if a.get("family") == "inet":
                return str(ipaddress.ip_interface(f'{a["local"]}/{a["prefixlen"]}').network)
    except (ValueError, KeyError, IndexError, TypeError):
        pass
    return "192.168.0.0/16"


def pools():
    """Datové pooly – bez poolů samotného systému (systém na ZFS: rpool = /, bpool = /boot), na ty web nesahá."""
    sysp = {"rpool", "bpool"}            # i nepřipojené (záchranný start z ext4) – na systém web nikdy nesahá
    try:
        for line in open("/proc/mounts"):
            f = line.split()
            if len(f) >= 3 and f[2] == "zfs" and f[1] in ("/", "/boot"):
                sysp.add(f[0].split("/")[0])
    except OSError:
        pass
    return [p for p in sh(["zpool", "list", "-H", "-o", "name"])["out"].split() if p not in sysp]


def datasets():
    """Datasety datových poolů (systémové rpool/bpool sem nepatří – sdílení, oprávnění ani obnova na ně nesahají)."""
    out, dp = {}, set(pools())
    for l in sh(["zfs", "list", "-H", "-o", "name,mountpoint", "-t", "filesystem"])["out"].splitlines():
        n, mp = l.split("\t")
        if n.split("/")[0] in dp:
            out[n] = mp
    return out


def data_ds(name):
    """Dataset / snapshot / zvol leží v datovém poolu (ne v systému na ZFS)."""
    return str(name).split("@")[0].split("/")[0] in pools()


def our_users():
    """Uživatelé NASu = členové skupiny archa-users (+ vestavěný nas)."""
    try:
        g = grp.getgrnam(SMB_GROUP)
    except KeyError:
        return {SMB_USER}
    names = {p.pw_name for p in pwd.getpwall() if p.pw_gid == g.gr_gid} | set(g.gr_mem)
    return names | {SMB_USER}


# ---------------------------------------------------------------- obecné příkazy (ověřený seznam)

def check_cmd(a):
    """Povolené tvary příkazů. Cokoli jiného = odmítnuto."""
    need(a and all(isinstance(x, str) and "\0" not in x for x in a), "neplatný příkaz")
    c, r = a[0], a[1:]
    if c == "zpool":
        sub, args = r[0], r[1:]
        if sub in ("list", "status", "get"):
            return
        if sub in ("scrub", "clear", "destroy", "export"):
            flags = [x for x in args if x.startswith("-")]
            need(set(flags) <= {"-s", "-f"} and len(args) - len(flags) == 1 and NAME_RE.match(args[-1]) and args[-1] in pools(), "zpool: neznámý pool")
            need(sub != "destroy" or flags == ["-f"] or not flags, "zpool destroy")
            return
        if sub == "online" and args[:1] == ["-e"]:     # zvětšení poolu: disk vyměněný za větší – využít celou velikost
            args = args[1:]
        if sub == "set" and len(args) == 2 and args[0] == "autoexpand=on":
            need(args[1] in pools(), "zpool set")
            return
        if sub in ("offline", "online"):
            need(len(args) == 2 and args[0] in pools() and (re.match(r"^/dev/(sd[a-z]+|vd[a-z]+|nvme\d+n\d+)(p?\d+)?\Z", args[1])
                                                            or re.match(r"^/dev/disk/by-(id|path)/[A-Za-z0-9_.:-]+\Z", args[1])), "zpool offline/online")
            return
        if sub in ("detach", "remove"):             # odebrání disku: ze zrcadla / náhradní / stripe (web hlídá, kdy to jde)
            need(len(args) == 2 and args[0] in pools()
                 and (re.match(r"^/dev/(sd[a-z]+|vd[a-z]+|nvme\d+n\d+)(p?\d+)?$", args[1])
                      or re.match(r"^/dev/disk/by-(id|path)/[A-Za-z0-9_.:-]+$", args[1])), f"zpool {sub}")
            return
        if sub == "replace":
            need(len(args) == 4 and args[0] == "-f" and args[1] in pools() and DEV_RE.match(args[3])
                 and base_disk(args[3]) not in system_disks(), "zpool replace")
            return
        if sub == "attach":                         # rozšíření RAIDZ o disk (ZFS 2.3) / zrcadlo k disku poolu (leaf jako v zpool status)
            need(len(args) == 4 and args[0] == "-f" and args[1] in pools()
                 and (re.match(r"^raidz[123]-\d+$", args[2]) or (re.match(r"^[A-Za-z0-9_.:/-]+$", args[2]) and not args[2].startswith("-")))
                 and DEV_RE.match(args[3]) and base_disk(args[3]) not in system_disks(), "zpool attach")
            return
        if sub == "add":                            # nová skupina disků / náhradní disk
            need(len(args) >= 3 and args[0] == "-f" and args[1] in pools(), "zpool add")
            for x in args[2:]:
                need(x in ("mirror", "raidz1", "raidz2", "raidz3", "spare") or DEV_RE.match(x), "zpool add: disky")
                if DEV_RE.match(x):
                    need(base_disk(x) not in system_disks(), "systémový disk")
            need(any(DEV_RE.match(x) for x in args[2:]), "zpool add: chybí disk")
            return
        if sub == "labelclear":
            need(len(args) == 2 and args[0] == "-f" and re.match(r"^/dev/(sd[a-z]+|vd[a-z]+|nvme\d+n\d+)(p?\d+)?$", args[1]), "zpool labelclear")
            need(base_disk(args[1]) not in system_disks(), "systémový disk")
            return
        if sub == "import":
            rest = list(args)
            need(rest[:2] in (["-d", "/dev/disk/by-id"], ["-d", "/dev/disk/by-path"], ["-d", "/dev"]), "zpool import -d")   # by-path, /dev: disky bez by-id (VMware bez disk.EnableUUID)
            rest = rest[2:]
            if rest and rest[0] == "-f":
                rest = rest[1:]
            if rest and rest[0] == "-N":                # import bez připojení (web pak zkontroluje přípojné body)
                rest = rest[1:]
            else:                                       # import s názvem jen s -N: podstrčený pool se nesmí sám připojit přes /etc apod.
                need(not rest, "zpool import: jen bez připojení složek (-N)")
            need(len(rest) <= 2 and all(re.match(r"^(\d+|" + NAME + r")\Z", x) for x in rest), "zpool import: parametry")
            need(all(x.lower() not in RESERVED_POOLS for x in rest), "zpool import: název patří systémové složce")
            return
        if sub == "create":
            i, ok_o, mp = 0, {"ashift=12", "autoexpand=on"}, None   # autoexpand: po výměně všech disků za větší se pool sám zvětší
            ok_O = {"compression=lz4", "atime=off", "xattr=sa", "acltype=posixacl"}
            name = None
            while i < len(args):
                x = args[i]
                if x == "-f":
                    i += 1
                elif x == "-o" and args[i + 1] in ok_o or x == "-O" and args[i + 1] in ok_O:
                    i += 2
                elif x == "-m":
                    mp = args[i + 1]
                    i += 2
                else:
                    name = x
                    i += 1
                    break
            need(name and NAME_RE.match(name) and name not in pools() and name not in ("rpool", "bpool")
                 and name.lower() not in RESERVED_POOLS, "zpool create: název")
            need(mp == "/" + name, "zpool create: přípojný bod jen /<název>")
            for x in args[i:]:
                need(x in ("mirror", "raidz1", "raidz2", "raidz3", "spare") or DEV_RE.match(x), "zpool create: disky")
                if DEV_RE.match(x):
                    need(base_disk(x) not in system_disks(), "systémový disk")
            return
    if c == "zfs":
        sub, args = r[0], r[1:]
        if sub in ("list", "get", "version"):
            return
        if sub == "snapshot":
            need(len(args) in (1, 2) and (args[0] == "-r" or len(args) == 1) and SNAP_RE.match(args[-1]) and data_ds(args[-1]), "zfs snapshot")
            return
        if sub == "destroy":
            t = args[-1]
            need(len(args) in (1, 2) and (len(args) == 1 or args[0] == "-r") and (SNAP_RE.match(t) or (DS_RE.match(t) and "/" in t)) and data_ds(t), "zfs destroy")
            return
        if sub == "rollback":
            need(len(args) == 2 and args[0] == "-r" and SNAP_RE.match(args[1]) and data_ds(args[1]), "zfs rollback")
            return
        if sub == "mount":
            need(args == ["-a"], "zfs mount")
            bad = unsafe_mounts()
            need(not bad, "zfs mount: složky s přípojným bodem v systému – " + ", ".join(bad[:5]))
            return
        if sub == "userspace":
            need(args[:-1] == ["-Hp", "-t", "posixuser", "-o", "name,used,quota"] and DS_RE.match(args[-1]) and data_ds(args[-1]), "zfs userspace")
            return
        if sub == "set" and len(args) == 2 and args[0].startswith("userquota@"):
            m = re.match(r"^userquota@([a-z][a-z0-9_-]{1,31})=(none|\d+[KMGT]?)$", args[0])
            need(m and m.group(1) in our_users() and DS_RE.match(args[1]) and args[1] in datasets(), "zfs userquota")
            return
        if sub == "set" and len(args) == 2 and args[0].startswith("mountpoint="):   # import pod jiným názvem: /<název poolu>
            need(args[0] == "mountpoint=/" + args[1] and NAME_RE.match(args[1]) and args[1] in pools()
                 and args[1].lower() not in RESERVED_POOLS, "zfs set mountpoint: jen /<název poolu> u kořene poolu")
            return
        if sub in ("create", "set"):
            props = [args[i + 1] for i in range(len(args) - 1) if args[i] == "-o"] if sub == "create" else args[:-1]
            for p in props:
                need(re.match(r"^(compression=(lz4|zstd|gzip|off)|quota=(none|\d+(\.\d+)?[KMGT]?)|snapdir=(visible|hidden))$", p), "zfs: nepovolená vlastnost")
            need((DS_RE.match(args[-1]) and "/" in args[-1] or sub == "set" and DS_RE.match(args[-1])) and data_ds(args[-1]), "zfs: dataset")
            need(sub == "set" or all(x == "-o" or x in props for x in args[:-1]), "zfs create")
            return
    if c == "wipefs":
        need(len(r) == 2 and r[0] == "-a" and DEV_RE.match(r[1]) and base_disk(r[1]) not in system_disks(), "wipefs: systémový disk")
        return
    if a in (["udevadm", "settle"], ["smbcontrol", "smbd", "reload-config"], ["exportfs", "-ra"], ["smbstatus", "-b", "--json"],
             ["apt-get", "update"], ["pdbedit", "-L"], ["pdbedit", "-L", "-v"], ["networkctl", "reload"]):
        return
    if c == "smbpasswd":
        need(len(r) >= 2 and r[-1] in our_users() and r[:-1] in (["-s", "-a"], ["-e"], ["-d"], ["-x"]), "smbpasswd")
        return
    if c == "userdel":
        need(len(r) == 1 and r[0] in our_users() and r[0] != SMB_USER, "userdel: jen uživatelé NASu")
        return
    if c == "useradd":
        need(r[:6] == ["--no-create-home", "--shell", "/usr/sbin/nologin", "--gid", SMB_GROUP, "--comment"] and len(r) == 8
             and UNAME_RE.match(r[7]) and r[7] not in RESERVED and re.match(r"^[^:,\n]{0,60}$", r[6]), "useradd")
        need(sh(["getent", "passwd", r[7]])["out"] == "", "účet už existuje")
        return
    if a == ["groupadd", "--system", SMB_GROUP]:
        return
    if c == "systemctl":
        need(r in (["stop", f"{NET_UNIT}.timer"],) or (len(r) == 2 and r[0] == "is-active"), "systemctl")
        return
    if c == "hostnamectl":
        need(len(r) == 2 and r[0] == "set-hostname" and HOST_RE.match(r[1]), "hostnamectl")
        return
    if c == "networkctl":
        need(len(r) == 2 and r[0] == "reconfigure" and IFACE_RE.match(r[1]), "networkctl")
        return
    if c == "arping":
        need(len(r) == 9 and r[:7] == ["-D", "-q", "-c", "2", "-w", "3", "-I"] and IFACE_RE.match(r[7]), "arping")
        ipaddress.IPv4Address(r[8])
        return
    if c == "smartctl":
        need((len(r) == 3 and r[:2] == ["-H", "-j"] and DEV_RE.match(r[2]))
             or (len(r) == 5 and r[:4] == ["-n", "standby", "-H", "-j"] and DEV_RE.match(r[4]))   # průvodce poolem – nebudit HDD
             or (len(r) == 5 and r[:4] == ["-n", "standby", "-a", "-j"] and DEV_RE.match(r[4]))
             or (len(r) == 3 and r[0] == "-t" and r[1] in ("short", "long") and DEV_RE.match(r[2])), "smartctl")
        return
    raise Deny("nepovolený příkaz: " + " ".join(a[:2]))


def base_disk(path):
    """/dev/disk/by-id/…-part1, /dev/sda1, /dev/nvme0n1p2 → celý disk (/dev/sda, /dev/nvme0n1)."""
    m = re.match(r"^(/dev/(?:sd[a-z]+|vd[a-z]+|nvme\d+n\d+))(?:p?\d+)?$", os.path.realpath(path))
    return m.group(1) if m else os.path.realpath(path)


def system_disks():
    """Disky s kořenem, /boot, EFI nebo swapem (podle rodiče připojeného oddílu)."""
    out = set()
    data = json.loads(sh(["lsblk", "-J", "-o", "PATH,PKNAME,TYPE,MOUNTPOINT"])["out"] or '{"blockdevices": []}')
    for b in data["blockdevices"]:
        if b.get("mountpoint") in ("/", "/boot", "/boot/efi", "[SWAP]"):
            out.add(b["path"] if b.get("type") == "disk" else "/dev/" + (b.get("pkname") or ""))
            out.add(base_disk(b["path"]))
    return out


def op_cmd(q):
    a = list(q.get("argv") or [])
    check_cmd(a)
    timeout = min(int(q.get("timeout") or 120), 600)
    if len(a) > 1 and a[0] in ("zfs", "zpool") and a[1] not in ("list", "status", "get", "version", "events", "import"):
        sus = suspended_pools()
        hit = sorted({x.split("@")[0].split("/")[0] for x in a[2:] if not x.startswith("-")} & sus)
        if hit and a[:2] != ["zpool", "clear"]:
            need(False, SUSPENDED_MSG.format(p=hit[0]))
        if hit:
            timeout = min(timeout, 60)                 # Vymazat chyby: když disk pořád chybí, zpool clear zamrzne
    if a == ["apt-get", "update"]:                 # jiný apt (denní kontrola, bezpečnostní aktualizace) drží zámek → počkat
        end = time.time() + 150
        while True:
            r = sh(a, timeout=timeout)
            if r["rc"] == 0 or "/var/lib/apt/lists/lock" not in r["err"] or time.time() > end:
                if r["rc"] == 0:                   # čas kontroly pro stránku Aktualizace (jako updcheck.py)
                    try:
                        st = json.load(open(UPDCHECK)) if os.path.exists(UPDCHECK) else {}
                        st["checked"] = int(time.time())
                        json.dump(st, open(UPDCHECK, "w"))
                        os.chmod(UPDCHECK, 0o644)
                    except (OSError, ValueError):
                        pass
                return r
            time.sleep(5)
    r = sh(a, input=q.get("input"), timeout=timeout)
    if a[0] == "smbpasswd" and r["rc"] == 0:
        try:
            ftp_account(a, q.get("input"))
        except Exception as e:  # noqa – FTP nesmí shodit nastavení hesla
            print("ftp_account:", e, file=sys.stderr, flush=True)
    return r


# ---------------------------------------------------------------- FTP a SFTP (ftp.py)
FTP_PY = f"{APP}/ftp.py"
FTP_HASHES = "/etc/archa-nas/ftp-hashes.json"      # jméno → otisk hesla SHA-512 (crypt) pro přihlášení přes FTP/SFTP
_FTP_HLOCK = threading.Lock()


def ftp_hashes_save(h):
    os.makedirs(os.path.dirname(FTP_HASHES), exist_ok=True)
    with open(FTP_HASHES + ".tmp", "w") as f:
        json.dump(h, f)
    os.chmod(FTP_HASHES + ".tmp", 0o600)
    os.replace(FTP_HASHES + ".tmp", FTP_HASHES)


def ftp_account(a, inp):
    """Po nastavení hesla (smbpasswd -s -a) uložit i otisk pro FTP; smazání účtu (-x) otisk zahodí; zákaz/povolení
    účtu (-d/-e) se v FTP projeví hned."""
    name = a[-1]
    with _FTP_HLOCK:
        h = load_json(FTP_HASHES, {})
        h = h if isinstance(h, dict) else {}
        if a[1:3] == ["-s", "-a"] and inp:
            pw = str(inp).split("\n")[0]
            r = sh(["openssl", "passwd", "-6", "-stdin"], input=pw + "\n")
            if r["rc"] == 0 and r["out"].strip().startswith("$6$"):
                h[name] = r["out"].strip()
        elif a[1] == "-x":
            h.pop(name, None)
        ftp_hashes_save(h)
    ftp_kick()


def ftp_wanted():
    c = load_json(CONF_DIR + "/config.json", {})
    return isinstance(c, dict) and bool(c.get("ftp_enabled") or c.get("sftp_enabled"))


def ftp_kick(force=False, restart=False):
    """FTP a SFTP: nastavení podle sdílení na pozadí (první zapnutí instaluje server – může trvat)."""
    if not (force or ftp_wanted() or load_json(f"{ROOT_STATE}/ftp.json", {}).get("enabled")):
        return
    if unit_busy("archa-ftp"):                     # právě běží – po doběhnutí se nastaví znovu (změna se neztratí)
        with open(f"{ROOT_STATE}/ftp.pending", "w") as f:
            f.write("restart" if restart else "apply")
        return
    sh(["systemd-run", "--unit=archa-ftp", "--collect", "--quiet", "/usr/bin/python3", FTP_PY, "apply", *(["--restart"] if restart else [])])


def op_ftp(q):
    cmd = q.get("cmd")
    if cmd == "status":
        r = sh(["/usr/bin/python3", FTP_PY, "status"], timeout=30)
        need(r["rc"] == 0, (r["err"] or "stav FTP").strip()[-300:])
        return {"rc": 0, "status": json.loads(r["out"])}
    if cmd == "apply":
        if owner_mode_datasets():                  # uživatelé s kvótou: i práva složek (ftp_shared_datasets)
            op_apply_shares({})                    # nastaví i FTP
        else:
            ftp_kick(force=True)
        return {"rc": 0}
    raise Deny("neznámý příkaz")


# ---------------------------------------------------------------- doména Active Directory (Holbox jako člen domény)
# Samba + winbind (oba v systému už jsou). Připojení: řadič zadá uživatel (IP), doménu a název zjistí net ads info.
# Holbox zůstává souborovým serverem: soubory dál patří účtu nas (force user), doménoví uživatelé a skupiny se jen
# objeví v oprávněních sdílení. Místní uživatelé Holboxu fungují dál.
AD_STATE = ROOT_STATE + "/ad.json"                # {"joined", "realm", "workgroup", "dc", "dc_name", "since", "prev"}
AD_SMB = "/etc/samba/holbox-ad.conf"
AD_RESOLVED = "/etc/systemd/resolved.conf.d/holbox-ad.conf"
AD_KRB = "/etc/krb5.conf"
AD_MARK = "   include = " + AD_SMB             # řádek v [global] smb.conf místo server role = standalone server
AD_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,14}\\[^\"\\\r\n,@%:*?<>|]{1,64}\Z")   # DOMÉNA\jméno
AD_USER_RE = re.compile(r"^[^\"\\\r\n,@%:*?<>|/\[\]=+;]{1,64}\Z")


def ad_admin_name(user):
    """Účet správce domény tak, jak ho lidé píšou: „Administrator“, „FIRMA\\Administrator“ i „admin@firma.cz“ → jméno účtu."""
    user = str(user or "").strip()
    if "\\" in user:
        user = user.rsplit("\\", 1)[1]
    elif "@" in user:
        user = user.split("@", 1)[0]
    return user.strip()


REALM_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9-]{0,62}\.)+[A-Za-z]{2,63}\Z")
IP4_RE = re.compile(r"^(25[0-5]|2[0-4]\d|1?\d?\d)(\.(25[0-5]|2[0-4]\d|1?\d?\d)){3}\Z")


_AD_CACHE = [None, {}]


def ad_state():
    """Stav domény (hlídač se ptá u každého řádku protokolu – soubor čte znovu jen po změně)."""
    try:
        m = os.stat(AD_STATE).st_mtime_ns
    except OSError:
        return {}
    if _AD_CACHE[0] != m:
        s = load_json(AD_STATE, {})
        _AD_CACHE[:] = [m, s if isinstance(s, dict) else {}]
    return dict(_AD_CACHE[1])


def ad_joined():
    return bool(ad_state().get("joined"))


def ad_info(dc):
    """Řadič na adrese dc → {realm, workgroup, dc_name, offset} (net ads info funguje i bez připojení)."""
    r = sh(["net", "ads", "info", "-S", dc], timeout=25)
    out = {}
    for line in r["out"].splitlines():
        k, _, v = line.partition(":")
        out[k.strip()] = v.strip()
    need(r["rc"] == 0 and out.get("Realm"), "řadič domény na této adrese neodpovídá (zkontroluj adresu a že je zapnutý)")
    try:
        off = int(out.get("Server time offset", "0"))
    except ValueError:
        off = 0
    return {"realm": out["Realm"].upper(), "workgroup": out.get("Workgroup", "").upper(),
            "dc_name": out.get("LDAP server name", "").lower(), "offset": off}


def ad_netbios():
    return socket.gethostname().split(".")[0].upper()[:15]


def ad_smb_lines(realm, wg):
    return ["# Generuje Holbox NAS – doména Active Directory", "[global]",
            f"   workgroup = {wg}", f"   realm = {realm}", "   security = ads", "   server role = member server",
            "   idmap config * : backend = tdb", "   idmap config * : range = 3000-7999",
            f"   idmap config {wg} : backend = rid", f"   idmap config {wg} : range = 100000-999999",
            "   winbind use default domain = no", "   winbind enum users = no", "   winbind enum groups = no",
            "   winbind refresh tickets = yes", "   template shell = /usr/sbin/nologin", "   template homedir = /nonexistent",
            "   dns proxy = no", ""]


def ad_write_config(realm, wg, dc):
    """Samba (include v [global] místo server role), Kerberos, DNS domény přes řadič. Vrací starý smb.conf."""
    smb = open("/etc/samba/smb.conf").read()
    new = smb
    if AD_MARK not in new:
        new, n = re.subn(r"^\s*server role\s*=\s*standalone server\s*$", AD_MARK, new, count=1, flags=re.M)
        if not n:
            new = re.sub(r"^\[global\][^\n]*\n", lambda m: m.group(0) + AD_MARK + "\n", new, count=1, flags=re.M)
    with open(AD_SMB, "w") as f:
        f.write("\n".join(ad_smb_lines(realm, wg)) + "\n")
    tmp = "/etc/samba/smb.conf.holbox-ad"
    with open(tmp, "w") as f:
        f.write(new)
    r = sh(["testparm", "-s", tmp], timeout=30)
    if r["rc"] != 0:
        os.remove(tmp)
        raise Deny("nastavení Samby pro doménu neprošlo kontrolou: " + (r["err"] or "").strip()[-200:])
    os.chmod(tmp, 0o644)
    os.replace(tmp, "/etc/samba/smb.conf")
    with open(AD_KRB, "w") as f:
        f.write(f"# Generuje Holbox NAS – doména Active Directory\n[libdefaults]\n\tdefault_realm = {realm}\n"
                "\tdns_lookup_realm = false\n\tdns_lookup_kdc = true\n\trdns = false\n")
    os.makedirs(os.path.dirname(AD_RESOLVED), exist_ok=True)
    with open(AD_RESOLVED, "w") as f:           # dotazy na doménu jdou na řadič, ostatní dál přes router
        f.write(f"# Generuje Holbox NAS – doména Active Directory\n[Resolve]\nDNS={dc}\nDomains=~{realm.lower()}\n")
    sh(["systemctl", "restart", "systemd-resolved"], timeout=30)
    return smb


def ad_remove_config(old_smb=None):
    smb = old_smb if old_smb is not None else open("/etc/samba/smb.conf").read().replace(AD_MARK, "   server role = standalone server")
    with open("/etc/samba/smb.conf", "w") as f:
        f.write(smb)
    for p in (AD_SMB, AD_RESOLVED):
        try:
            os.remove(p)
        except OSError:
            pass
    try:
        if open(AD_KRB).read().startswith("# Generuje Holbox NAS"):
            os.remove(AD_KRB)
    except OSError:
        pass
    sh(["systemctl", "restart", "systemd-resolved"], timeout=30)


def ad_net(args, user, password, timeout=90):
    """net ads … s heslem přes proměnnou PASSWD (ne na příkazové řádce – tu vidí všichni)."""
    env = dict(os.environ, PASSWD=password, LANG="C", LC_ALL="C")
    p = subprocess.run(["net", "ads", *args, "-U", user], capture_output=True, text=True, timeout=timeout, env=env,
                       stdin=subprocess.DEVNULL)
    return {"rc": p.returncode, "out": p.stdout, "err": p.stderr}


def ad_err(r):
    t = ((r.get("err") or "") + "\n" + (r.get("out") or "")).strip()
    for k, msg in (("LOGON_FAILURE", "špatné jméno nebo heslo správce domény"), ("Invalid credentials", "špatné jméno nebo heslo správce domény"),
                   ("ACCESS_DENIED", "tento účet nemá právo přidávat počítače do domény"),
                   ("Clock skew", "čas Holboxu a řadiče se liší víc než o 5 minut"),
                   ("No logon servers", "řadič domény neodpovídá"), ("Insufficient access", "tento účet nemá právo přidávat počítače do domény")):
        if k.lower() in t.lower():
            return msg
    return "připojení do domény selhalo: " + t[-200:]


AD_PKGS = ("winbind", "libnss-winbind")


def ad_packages():
    """Doplňky pro doménu (winbind) – v instalaci z ISO nejsou, doinstalují se při prvním připojení; + winbind v nsswitch."""
    def missing():
        return [p for p in AD_PKGS if subprocess.run(["dpkg-query", "-W", "-f=${Status}", p], capture_output=True,
                                                     text=True).stdout != "install ok installed"]
    if missing():
        env = dict(os.environ, DEBIAN_FRONTEND="noninteractive", LC_ALL="C")
        end = time.time() + 600
        for args in (["install", "-y", "--no-install-recommends", *AD_PKGS], ["update"],
                     ["install", "-y", "--no-install-recommends", *AD_PKGS]):
            while True:
                p = subprocess.run(["apt-get", "-o", "DPkg::Lock::Timeout=300", *args], capture_output=True, text=True,
                                   timeout=900, env=env, stdin=subprocess.DEVNULL)
                if p.returncode and "/lock" in (p.stderr or p.stdout) and time.time() < end:
                    time.sleep(10)
                    continue
                break
            if args[0] == "install" and p.returncode == 0:
                break
        need(not missing(), "doplňky pro doménu se nepodařilo nainstalovat – je Holbox připojený k internetu?")
    ns = open("/etc/nsswitch.conf").read()
    new = re.sub(r"^((?:passwd|group):[ \t]*)(.*)$", lambda m: m.group(0) if re.search(r"\bwinbind\b", m.group(2))
                 else m.group(1) + m.group(2).rstrip() + " winbind", ns, flags=re.M)
    if new != ns:
        with open("/etc/nsswitch.conf.holbox", "w") as f:
            f.write(new)
        os.chmod("/etc/nsswitch.conf.holbox", 0o644)
        os.replace("/etc/nsswitch.conf.holbox", "/etc/nsswitch.conf")


def wb(args, timeout=30):
    """wbinfo – když winbind není nainstalovaný, vrátí chybu místo výjimky."""
    if not shutil.which("wbinfo"):
        return {"rc": 127, "out": "", "err": "wbinfo chybí"}
    return sh(["wbinfo", *args], timeout=timeout)


def ad_restart():
    sh(["systemctl", "enable", "winbind"], timeout=30)
    sh(["systemctl", "restart", "winbind"], timeout=60)
    sh(["systemctl", "restart", "smbd"], timeout=60)
    sh(["net", "cache", "flush"], timeout=30)


def ad_list(kind, q="", limit=60):
    """Doménoví uživatelé / skupiny: [DOMÉNA\\jméno] (bez počítačů a vestavěných účtů Kerbera)."""
    r = wb(["-u" if kind == "users" else "-g"], timeout=60)
    wg = ad_state().get("workgroup", "")
    out = []
    for n in r["out"].splitlines():
        n = n.strip()
        if not n.upper().startswith(wg + "\\") or n.endswith("$"):
            continue
        short = n.split("\\", 1)[1]
        if short.lower() in ("krbtgt", "guest") or (q and q.lower() not in n.lower()):
            continue
        out.append(n)
    out.sort(key=str.lower)
    return out[:limit], len(out)


def op_ad(q):
    """Doména AD: status · check {dc} · join {dc, user, password, ou} · leave {user, password} · list {kind, q}."""
    cmd = q.get("cmd")
    st = ad_state()
    if cmd == "status":
        if not st.get("joined"):
            return {"rc": 0, "joined": False, "name": ad_netbios()}
        t = wb(["-t"], timeout=30)
        users, nu = ad_list("users", limit=0)
        groups, ng = ad_list("groups", limit=0)
        return {"rc": 0, "joined": True, "name": ad_netbios(), "realm": st.get("realm"), "workgroup": st.get("workgroup"),
                "dc": st.get("dc"), "dc_name": st.get("dc_name"), "since": st.get("since"), "trust": t["rc"] == 0,
                "users": nu, "groups": ng}
    if cmd == "check":
        dc = str(q.get("dc", "")).strip()
        need(IP4_RE.match(dc), "zadej IP adresu řadiče domény, např. 192.168.1.10")
        i = ad_info(dc)
        i["name"] = ad_netbios()
        i["name_ok"] = len(socket.gethostname().split(".")[0]) <= 15
        return {"rc": 0, **i}
    if cmd == "list":
        need(st.get("joined"), "Holbox není v doméně")
        kind = "groups" if q.get("kind") == "groups" else "users"
        items, n = ad_list(kind, str(q.get("q", ""))[:64])
        return {"rc": 0, "items": items, "total": n}
    if cmd == "join":
        need(not st.get("joined"), "Holbox už je v doméně")
        dc = str(q.get("dc", "")).strip()
        user, password = ad_admin_name(q.get("user", "")), str(q.get("password", ""))
        ou = str(q.get("ou", "")).strip()
        need(IP4_RE.match(dc), "zadej IP adresu řadiče domény")
        need(user and password and len(password) < 256, "vyplň jméno a heslo správce domény")
        need(AD_USER_RE.match(user), "neplatné jméno správce domény (zadej např. Administrator nebo FIRMA\\Administrator)")
        need(not ou or re.match(r"^[^\"\r\n\\]{1,200}\Z", ou), "neplatná organizační jednotka")
        need(len(socket.gethostname().split(".")[0]) <= 15, "název Holboxu je delší než 15 znaků – zkrať ho v Nastavení → Síť")
        i = ad_info(dc)
        need(REALM_RE.match(i["realm"]) and re.match(r"^[A-Z0-9][A-Z0-9-]{0,14}\Z", i["workgroup"]), "řadič vrátil neplatný název domény")
        need(abs(i["offset"]) < 240, f"čas Holboxu a řadiče se liší o {abs(i['offset'])} s – Kerberos snese nejvýš 5 minut")
        ad_packages()
        old = ad_write_config(i["realm"], i["workgroup"], dc)
        args = ["join", "-S", dc] + ([f"createcomputer={ou}"] if ou else [])
        r = ad_net(args, user, password)
        if r["rc"] != 0:
            ad_remove_config(old)
            sh(["systemctl", "restart", "smbd", "winbind"], timeout=60)
            raise Deny(ad_err(r))
        save_json(AD_STATE, {"joined": True, "realm": i["realm"], "workgroup": i["workgroup"], "dc": dc,
                             "dc_name": i["dc_name"], "since": int(time.time())})
        ad_restart()
        for _ in range(20):                         # winbind po startu chvíli navazuje spojení s řadičem
            if wb(["-t"], timeout=20)["rc"] == 0:
                break
            time.sleep(1)
        op_apply_shares({})
        return {"rc": 0}
    if cmd == "leave":
        need(st.get("joined"), "Holbox není v doméně")
        user, password = ad_admin_name(q.get("user", "")), str(q.get("password", ""))
        msg = ""
        if user and password:                        # s účtem správce se Holbox z domény i odhlásí (účet počítače se smaže)
            need(AD_USER_RE.match(user), "neplatné jméno")
            r = ad_net(["leave"], user, password)
            if r["rc"] != 0:
                msg = ad_err(r).replace("připojení do domény selhalo", "odhlášení z řadiče selhalo")
        ad_remove_config()
        try:
            os.remove(AD_STATE)
        except OSError:
            pass
        sh(["net", "cache", "flush"], timeout=30)
        sh(["systemctl", "restart", "winbind"], timeout=60)
        sh(["systemctl", "restart", "smbd"], timeout=60)
        op_apply_shares({})
        return {"rc": 0, "warning": msg}
    raise Deny("neznámý příkaz")


_LOCAL_CACHE = [None, set()]


def local_smb_users():
    """Místní uživatelé Holboxu přímo z /etc/passwd a /etc/group (bez doménových přes winbind) – s mezipamětí."""
    try:
        key = (os.stat("/etc/passwd").st_mtime_ns, os.stat("/etc/group").st_mtime_ns)
    except OSError:
        return {SMB_USER}
    if _LOCAL_CACHE[0] != key:
        gid, mem = None, set()
        for line in open("/etc/group", encoding="utf-8", errors="replace"):
            f = line.rstrip("\n").split(":")
            if len(f) >= 4 and f[0] == SMB_GROUP:
                gid, mem = f[2], {m for m in f[3].split(",") if m}
        names = {f[0] for f in (l.split(":") for l in open("/etc/passwd", encoding="utf-8", errors="replace")) if len(f) > 3 and f[3] == gid}
        _LOCAL_CACHE[:] = [key, names | mem | {SMB_USER}]
    return set(_LOCAL_CACHE[1])


def ad_qualify(user):
    """Jméno z protokolu Samby (%U = jak ho zadal počítač) → v doméně „FIRMA\\jméno“, když to není místní uživatel."""
    if "\\" in user:
        dom, _, short = user.partition("\\")
        if not dom or dom.upper() == ad_netbios() or not ad_joined():
            return short
        return dom.upper() + "\\" + short
    if not user or user in ("nobody", "guest") or not ad_joined() or user in local_smb_users():
        return user
    return ad_state().get("workgroup", "") + "\\" + user


def ad_valid(names):
    """Doménová jména a skupiny pro smb.conf (jen když je Holbox v doméně)."""
    wg = ad_state().get("workgroup", "") if ad_joined() else ""
    return [n for n in names if wg and AD_NAME_RE.match(n) and n.upper().startswith(wg + "\\")]


# ---------------------------------------------------------------- sdílení (konfiguraci skládá pomocník sám)

def group_members():
    """Skupiny → jejich členové (jen skuteční uživatelé NASu)."""
    users = our_users()
    out = {}
    for g in load_json(GROUPS, []) if isinstance(load_json(GROUPS, []), list) else []:
        if isinstance(g, dict) and isinstance(g.get("name"), str):
            out[g["name"]] = {m for m in g.get("members") or [] if m in users}
    return out


def owner_mode_datasets():
    """Složky s kvótou na uživatele: soubory patří tomu, kdo je zapsal (jinak všechny účtu nas)."""
    q = load_json(UQUOTA, {})
    return {d for d, us in q.items() if isinstance(us, dict) and any(v for v in us.values())} if isinstance(q, dict) else set()


def ftp_shared_datasets(owner):
    """Složky bez kvóty, kam přes FTP/SFTP zapisuje uživatel s kvótou jinde: přihlašuje se pod vlastním účtem (ftp.py,
    own_users), takže i tady musí mít společná skupina právo zápisu. Soubory ze sdílení dál patří účtu nas."""
    if not (ftp_wanted() and owner):
        return set()
    try:
        import ftp
        acc = ftp.access()
        paths = {p for u in ftp.own_users(acc) for p, m in acc[u].values() if m == "rw"}
        return {d for d, p in ftp.mounted().items() if p in paths} - owner
    except Exception as e:  # noqa – FTP nesmí shodit sdílení
        print("ftp_shared_datasets:", e, file=sys.stderr, flush=True)
        return set()


def op_snap_unmount(q):
    """Před odpojením / smazáním poolu: odpojit jeho automaticky připojené snapshoty (.zfs/snapshot/… – připojí je
    třeba Samba kvůli „Předchozím verzím“ ve Windows); ZFS by je pustil až po několika minutách a pool by byl „busy“."""
    pool = str(q.get("pool", ""))
    need(pool in pools(), "neznámý pool")
    done = 0
    for line in reversed(open("/proc/self/mounts").read().splitlines()):
        f = line.split()
        if len(f) > 2 and f[2] == "zfs" and f[0].split("@")[0].split("/")[0] == pool and "@" in f[0] \
                and "/.zfs/snapshot/" in f[1]:
            target = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), f[1])   # /proc/mounts: mezera = \040
            if sh(["umount", target])["rc"] == 0:
                done += 1
    return {"rc": 0, "out": str(done), "err": ""}


SMB_ACC = f"{ROOT_STATE}/smb-acc.json"           # co platilo naposled: {sdílení: {path, read, write}}


def smb_lost(old, new):
    """Sdílení, kde někomu něco ubylo (zrušené, vede na jinou složku, méně lidí smí číst nebo zapisovat). Samba nové
    nastavení použije jen pro nová připojení – otevřená by dál viděla starou složku a zapisovala se starými právy."""
    def covers(n, o):
        return "*" in n or ("@" in n and "*" not in o) or set(o) <= set(n)
    return [k for k, o in old.items() if isinstance(o, dict) and (
        k not in new or new[k]["path"] != o.get("path") or not covers(new[k]["read"], o.get("read") or [])
        or not covers(new[k]["write"], o.get("write") or []))]


def op_apply_shares(q):
    shares = load_json(SHARES, [])
    ds = datasets()
    users = our_users()
    groups = group_members()
    owner = owner_mode_datasets()
    shared = ftp_shared_datasets(owner)
    grouped = owner | shared
    uid = pwd.getpwnam(SMB_USER).pw_uid
    ugid = grp.getgrnam(SMB_GROUP).gr_gid
    smb = ["# Generuje Holbox NAS – neupravovat ručně", ""]
    smb_acc = {}
    nfs = ["# Generuje Holbox NAS – neupravovat ručně"]
    nfs_fix = []                                    # složky s kvótou exportované přes NFS (archa-nas-nfsprava)
    shares = shares if isinstance(shares, list) else []
    mnt = {l.split("\t")[0] for l in sh(["zfs", "list", "-H", "-o", "name,mounted", "-t", "filesystem"])["out"].splitlines()
           if l.endswith("\tyes")}
    tm_names = sorted(str(s.get("name", "")) for s in shares
                      if isinstance(s, dict) and s.get("smb") and s.get("timemachine") and s.get("dataset") in ds)
    fruit = bool(tm_names)          # Mac vyjedná rozšíření Apple (AAPL) na první připojené složce → podpora Macu na všech
    hst = load_json(HLIDAC_STATE, {})
    deny = [ip for ip in (hst.get("blocked_ips") or [] if isinstance(hst, dict) else []) if re.match(r"^[0-9a-fA-F.:]{3,45}\Z", str(ip))]
    adblk = ad_valid([str(u) for u in (hst.get("blocked_ad_users") or [] if isinstance(hst, dict) else [])])
    if fruit or deny or adblk:      # hlídač ransomwaru: počítač, ze kterého šel útok, se na sdílení nepřipojí (doménový účet taky ne)
        smb += ["[global]", *(FRUIT_GLOBAL if fruit else []), *([f"   hosts deny = {' '.join(deny)}"] if deny else []),
                *(["   invalid users = " + " ".join(f'"{u}"' for u in adblk)] if adblk else []), ""]
    for s in shares:
        name, d = str(s.get("name", "")), str(s.get("dataset", ""))
        if not NAME_RE.match(name) or name.lower() in ("global", "homes", "printers", "print$", "ipc$") \
                or d not in ds or not ds[d].startswith("/") or ds[d] == "/" or d not in mnt:
            continue
        if q.get("skip_pool") and d.split("/")[0] == q["skip_pool"]:
            continue
        path = ds[d]
        comment = re.sub(r"[\r\n\[\]]", "", str(s.get("comment", "")))[:80]
        ro = bool(s.get("readonly"))
        if s.get("smb"):
            acc = s.get("access") or {}
            if s.get("guest"):
                lines = ["   read only = " + ("yes" if ro else "no"), "   guest ok = yes"]
                may, wr = ["*"], ["*"]
            elif acc.get("mode") != "custom":
                lines = ["   read only = " + ("yes" if ro else "no"), "   guest ok = no", f"   valid users = @{SMB_GROUP} {SMB_USER}"]
                may, wr = ["@"], ["@"]
            else:
                sel = {u: v for u, v in (acc.get("users") or {}).items() if u in users and v in ("rw", "ro")}
                for g, v in (acc.get("groups") or {}).items():      # skupina = všichni její členové; platí vyšší oprávnění
                    for u in groups.get(g, ()) if v in ("rw", "ro") else ():
                        sel[u] = "rw" if "rw" in (sel.get(u), v) else "ro"
                rw = [u for u, v in sel.items() if v == "rw"] if not ro else []
                # doména AD: "DOMÉNA\\jméno" a @"DOMÉNA\\skupina" (v uvozovkách – názvy můžou mít mezery a diakritiku)
                adacc = {k: v for k, v in (acc.get("ad") or {}).items() if v in ("rw", "ro") and isinstance(k, str)}
                for k in ad_valid([k.lstrip("@") for k in adacc]):
                    for key in ("@" + k, k):
                        if key in adacc:
                            ent = ("@" if key.startswith("@") else "") + f'"{k}"'
                            sel[ent] = adacc[key]
                            if adacc[key] == "rw" and not ro:
                                rw.append(ent)
                lines = ["   read only = yes", "   guest ok = no", "   valid users = " + (" ".join(sorted(sel)) or "nikdo-archa"),
                         "   write list = " + " ".join(sorted(rw))]
                may, wr = sorted(sel), sorted(rw)
            smb_acc[name] = {"path": path, "read": may, "write": [] if ro else wr}
            # složka s kvótou na uživatele: soubor patří přihlášenému uživateli (kvóta ZFS počítá podle vlastníka),
            # ostatní k němu mají přístup přes společnou skupinu; jinak (a u veřejné) vše pod účtem nas
            who = [] if d in owner and not s.get("guest") else [f"   force user = {SMB_USER}"]
            if not who or d in shared:
                who += [f"   force group = {SMB_GROUP}", "   create mask = 0664", "   force create mode = 0660",
                        "   directory mask = 2775", "   force directory mode = 2770"]
            smb += [f"[{name}]", f"   path = {path}", f"   comment = {comment}", *lines, *who,
                    "   browseable = yes", *smb_vfs(s, fruit), *tm_smb(s),
                    "   shadow:snapdir = .zfs/snapshot",
                    r"   shadow:snapprefix = ^\(rucni\)\{0,1\}\(hodinovy\)\{0,1\}\(denni\)\{0,1\}$",
                    "   shadow:delimiter = _", f"   shadow:format = _{SNAP_FMT}", "   shadow:localtime = yes", "   shadow:sort = desc", ""]
        if s.get("nfs"):
            clients = str(s.get("nfs_clients") or lan_subnet())
            if not re.match(r"^[0-9./*a-zA-Z-]+\Z", clients):
                clients = lan_subnet()
            # NFS vždy jako nas se skupinou archa-users (all_squash nepřidá další skupiny): po zrušení kvóty zůstanou
            # soubory a složky uživatelů (uživatel:archa-users 664/2775) a se skupinou nas by do nich NFS nezapsal
            # crossmnt: podsložky-datasety (vlastní souborové systémy ZFS) jsou přes NFS vidět se stejnými právy;
            # bez něj klient uvnitř viděl jen prázdnou složku patřící rootovi
            nfs.append(f"{path} {clients}({'ro' if ro else 'rw'},sync,no_subtree_check,crossmnt,all_squash,anonuid={uid},anongid={ugid})")
            if not ro and d in grouped:                 # složka s kvótou: práva souborů z NFS hlídá archa-nas-nfsprava
                nfs_fix += [path] + [mp for c, mp in ds.items() if c.startswith(d + "/") and mp.startswith(path + "/")]
    try:                                            # složka bez kvót: zapomenout převod (při nové kvótě proběhne znovu)
        for f in os.listdir(OWNER_STATE):
            d = f.replace("%", "/")
            if not f.endswith(".running") and d not in grouped and (d in mnt or d not in ds):
                os.remove(os.path.join(OWNER_STATE, f))
    except OSError:
        pass
    with open(SMB_INCLUDE, "w") as f:
        f.write("\n".join(smb) + "\n")
    try:
        tmp = NFS_FIX_LIST + ".tmp"
        with open(tmp, "w") as f:
            json.dump(sorted(set(nfs_fix)), f)
        os.replace(tmp, NFS_FIX_LIST)
    except OSError as e:
        print("nfs-skupina:", e, file=sys.stderr, flush=True)
    os.makedirs(os.path.dirname(NFS_EXPORTS), exist_ok=True)
    with open(NFS_EXPORTS, "w") as f:
        f.write("\n".join(nfs) + "\n")
    # Time Machine: Samba ohlašuje zálohovací složky Macům přes mDNS (Avahi) jen při startu → při změně restart smbd
    # (připojené počítače se krátce odpojí a samy připojí znovu); jinak stačí znovu načíst nastavení
    if load_json(TM_STATE, []) != tm_names and not q.get("skip_pool"):
        sh(["systemctl", "restart", "smbd"])
        try:
            with open(TM_STATE, "w") as f:
                json.dump(tm_names, f)
        except OSError:
            pass
    else:
        sh(["smbcontrol", "smbd", "reload-config"])
        old = load_json(SMB_ACC, {})
        for n in smb_lost(old if isinstance(old, dict) else {}, smb_acc):
            if NAME_RE.match(n):                    # Windows se samy připojí znovu, už s novými právy
                sh(["smbcontrol", "smbd", "close-share", n])
    try:
        with open(SMB_ACC + ".tmp", "w") as f:
            json.dump(smb_acc, f)
        os.replace(SMB_ACC + ".tmp", SMB_ACC)
    except OSError as e:
        print("smb-acc:", e, file=sys.stderr, flush=True)
    if q.get("skip_pool"):          # akce s poolem: počítače s otevřenou složkou z poolu odpojit, jinak ho Samba drží
        for s in shares:
            if isinstance(s, dict) and s.get("smb") and NAME_RE.match(str(s.get("name", ""))) \
                    and str(s.get("dataset", "")).split("/")[0] == q["skip_pool"]:
                sh(["smbcontrol", "smbd", "close-share", str(s["name"])])
    sh(["exportfs", "-ra"])
    dlna_kick(shares)
    ftp_kick(restart=bool(q.get("skip_pool")))
    child_perms(shares, ds, grouped)
    if any(not os.path.exists(os.path.join(OWNER_STATE, d.replace("/", "%"))) for d in shared) and not unit_busy("archa-ftpperms"):
        # samostatná úloha (ne vlákno): apply_shares volá i instalace balíčku v krátkém procesu
        sh(["systemd-run", "--unit=archa-ftpperms", "--collect", "--quiet", f"--working-directory={APP}",
            "/usr/bin/python3", "-c", "import helper; helper.ftp_shared_prepare()"])
    try:
        trash_links()
    except Exception as e:  # noqa – koš nesmí shodit uložení sdílení
        print("trash_links:", e, file=sys.stderr, flush=True)
    return {"rc": 0, "out": "", "err": ""}


DLNA_PY = f"{APP}/dlna.py"


def dlna_kick(shares, rescan=False):
    """Pro televize (DLNA): nastavení MiniDLNA podle sdílení na pozadí (první zapnutí instaluje program – může trvat)."""
    want = any(isinstance(x, dict) and x.get("dlna") for x in shares)
    was = bool(load_json(f"{ROOT_STATE}/dlna.json", {}).get("enabled"))
    if not (want or was or rescan):
        return
    if unit_busy("archa-dlna"):                   # právě běží – po doběhnutí se nastaví znovu (změna se neztratí)
        with open(f"{ROOT_STATE}/dlna.pending", "w") as f:
            f.write("rescan" if rescan else "apply")
        return
    sh(["systemd-run", "--unit=archa-dlna", "--collect", "--quiet", "/usr/bin/python3", DLNA_PY, "apply", *(["rescan"] if rescan else [])])


def op_dlna(q):
    cmd = q.get("cmd")
    if cmd == "status":
        r = sh(["/usr/bin/python3", DLNA_PY, "status"], timeout=30)
        need(r["rc"] == 0, (r["err"] or "stav DLNA").strip()[-300:])
        return {"rc": 0, "status": json.loads(r["out"])}
    if cmd in ("apply", "rescan"):
        need(not unit_busy("archa-dlna"), "nastavení DLNA ještě probíhá – zkus to za chvíli")
        dlna_kick(load_json(SHARES, []), rescan=cmd == "rescan")
        return {"rc": 0}
    raise Deny("neznámý příkaz")


def child_perms(shares, ds, owner):
    """Nová Složka (dataset) uvnitř sdílené složky patří po vytvoření rootovi → přes síť do ní nešlo zapisovat.
    Dostane stejná práva jako sdílená složka – jen dokud patří rootovi (ruční úpravy práv se nepřepisují)."""
    for s in shares if isinstance(shares, list) else []:
        d = str(s.get("dataset", ""))
        if d not in ds:
            continue
        for c, mp in ds.items():
            if not c.startswith(d + "/") or not mp.startswith("/") or not os.path.isdir(mp):
                continue
            try:
                fd = os.open(mp, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)   # práva přes otevřený adresář, ne podle cesty
            except OSError:
                continue
            try:
                st = os.fstat(fd)
                if st.st_uid != 0:
                    continue
                if d in owner or c in owner:
                    os.fchown(fd, pwd.getpwnam(SMB_USER).pw_uid, grp.getgrnam(SMB_GROUP).gr_gid)
                    os.fchmod(fd, 0o2775)
                else:
                    os.fchown(fd, pwd.getpwnam(SMB_USER).pw_uid, pwd.getpwnam(SMB_USER).pw_gid)
                    os.fchmod(fd, 0o775)
            except (OSError, KeyError):
                pass
            finally:
                os.close(fd)


def op_share_perms(q):
    d = str(q.get("dataset", ""))
    ds = datasets()
    need(d in ds and ds[d].startswith("/") and ds[d] != "/" and os.path.isdir(ds[d]), "neznámá složka")
    need(mounted_dir(ds[d]), "složka není připojená")
    owner = owner_mode_datasets()
    if d in owner | ftp_shared_datasets(owner):  # skupina uživatelů + setgid: nové soubory dědí skupinu
        os.chown(ds[d], pwd.getpwnam(SMB_USER).pw_uid, grp.getgrnam(SMB_GROUP).gr_gid)
        os.chmod(ds[d], 0o2775)
    else:
        os.chown(ds[d], pwd.getpwnam(SMB_USER).pw_uid, pwd.getpwnam(SMB_USER).pw_gid)
        os.chmod(ds[d], 0o775)
    return {"rc": 0}


OWNER_STATE = ROOT_STATE + "/owner-mode"           # značka: složka už je převedená (stav převodu pro web)
_owner_lock = threading.Lock()


def in_jail(root, fn, cwd_fd=None):
    """Spustí fn() v podprocesu uzavřeném (chroot) do složky sdílení: symlink, který uživatel sdílení mezitím podstrčí
    (třeba na /etc), pak vede jen dovnitř sdílení – root zápisem ani změnou práv nemůže sáhnout mimo. Vrací výsledek fn
    (JSON) nebo vyhodí chybu se zprávou z podprocesu."""
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        try:
            os.close(r)
            os.chroot(root)
            if cwd_fd is None:
                os.chdir("/")
            else:                                  # zdroj mimo vězení (verze zálohy jen pro čtení) – relativní cesty
                os.fchdir(cwd_fd)
            out = {"ok": fn()}
        except BaseException as e:            # noqa – podproces vše hlásí rodiči
            out = {"err": str(e.args[0]) if isinstance(e, Deny) and e.args else str(e)}
        try:
            os.write(w, json.dumps(out).encode())
        finally:
            os._exit(0)
    os.close(w)
    data = b""
    while True:
        b = os.read(r, 65536)
        if not b:
            break
        data += b
    os.close(r)
    os.waitpid(pid, 0)
    res = json.loads(data) if data else {"err": "podproces skončil bez výsledku"}
    if "err" in res:
        raise Deny(res["err"])
    return res["ok"]


def owner_migrate(d, path):
    """Jednorázový převod složky na „soubory patří autorovi“: vše dostane skupinu uživatelů NASu s právem zápisu
    a složky setgid – ostatní uživatelé tak dál upravují i soubory, které dřív patřily účtu nas."""
    mark = os.path.join(OWNER_STATE, d.replace("/", "%"))
    gid = grp.getgrnam(SMB_GROUP).gr_gid
    n = 0
    with _owner_lock:
        with open(mark + ".running", "w") as f:
            f.write(str(int(time.time())))
        def walk_fix():
            n = 0
            for root, dirs, files in os.walk("/"):              # "/" = složka sdílení (chroot)
                dirs[:] = [x for x in dirs if not (root == "/" and x == ".zfs")]
                for x in [root] + [os.path.join(root, y) for y in files]:
                    try:                      # O_NOFOLLOW: soubor vyměněný mezitím za symlink se přeskočí
                        fd = os.open(x, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_NOCTTY", 0))
                    except OSError:
                        continue
                    try:
                        st = os.fstat(fd)
                        if not (_st.S_ISREG(st.st_mode) or _st.S_ISDIR(st.st_mode)):
                            continue
                        os.fchown(fd, -1, gid)
                        mode = st.st_mode & 0o1777 | 0o060 | (0o2010 if _st.S_ISDIR(st.st_mode) else 0)   # bez setuid
                        os.fchmod(fd, mode)
                        n += 1
                    except OSError:
                        pass
                    finally:
                        os.close(fd)
            return n
        try:
            n = in_jail(path, walk_fix)       # chroot do složky: symlink podstrčený během procházení nevede ven
            with open(mark, "w") as f:
                json.dump({"t": int(time.time()), "items": n}, f)
        finally:
            try:
                os.remove(mark + ".running")
            except OSError:
                pass


def ftp_shared_prepare():
    """Úloha archa-ftpperms: převede složky z ftp_shared_datasets, které ještě převedené nejsou (každou jednou)."""
    os.makedirs(OWNER_STATE, mode=0o755, exist_ok=True)
    seen = set()
    while True:
        ds = datasets()
        todo = [d for d in sorted(ftp_shared_datasets(owner_mode_datasets())) if d not in seen and d in ds
                and not os.path.exists(os.path.join(OWNER_STATE, d.replace("/", "%")))]
        if not todo:
            return
        seen.add(todo[0])
        try:
            op_share_perms({"dataset": todo[0]})
            owner_migrate(todo[0], ds[todo[0]])
        except Exception as e:  # noqa – další složky převést i tak
            print("ftp_shared_prepare:", todo[0], e, file=sys.stderr, flush=True)


def op_owner_prepare(q):
    """Složka dostala první kvótu na uživatele → převést práva (na pozadí; velká složka může trvat minuty)."""
    d = str(q.get("dataset", ""))
    ds = datasets()
    need(d in ds and ds[d].startswith("/") and ds[d] != "/" and os.path.isdir(ds[d]), "neznámá složka")
    need(mounted_dir(ds[d]), "složka není připojená")
    os.makedirs(OWNER_STATE, mode=0o755, exist_ok=True)
    mark = os.path.join(OWNER_STATE, d.replace("/", "%"))
    if os.path.exists(mark) or os.path.exists(mark + ".running"):
        return {"rc": 0, "started": False}
    op_share_perms({"dataset": d})
    threading.Thread(target=owner_migrate, args=(d, ds[d]), daemon=True).start()
    return {"rc": 0, "started": True}


# ---------------------------------------------------------------- Samba účty (export / import hesel)

def op_passdb_export(q):
    """Hesla pro sdílení ve formátu smbpasswd (jméno:uid:LM:NT:[příznaky]:…). pdbedit -e exportuje prázdnou databázi!"""
    r = sh(["pdbedit", "-L", "-w"])
    need(r["rc"] == 0, "export hesel selhal")
    users = our_users()
    h = load_json(FTP_HASHES, {})
    return {"rc": 0, "text": r["out"], "ftp": {u: v for u, v in (h if isinstance(h, dict) else {}).items() if u in users}}


def op_passdb_import(q):
    """Obnoví otisky hesel (NT hash) a zákaz účtu jen pro uživatele NASu. Starší zálohy (.tdb) se převedou."""
    text = str(q.get("text") or "")
    if q.get("data"):
        tmp = f"/run/archa-passdb-{secrets.token_hex(4)}.tdb"
        try:
            with open(tmp, "wb") as f:
                f.write(base64.b64decode(q["data"]))
            os.chmod(tmp, 0o600)
            text = sh(["pdbedit", "-L", "-w", "-b", "tdbsam:" + tmp])["out"]
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    allowed, live = our_users(), set(re.findall(r"^([^:\s]+):", sh(["pdbedit", "-L"])["out"], re.M))
    done, skipped = [], []
    for line in text.splitlines():
        f = line.split(":")
        if len(f) < 5:
            continue
        name, nt, flags = f[0], f[3].upper(), f[4]
        if name not in allowed or not re.match(r"^[0-9A-F]{32}$", nt):
            skipped.append(name)
            continue
        if name not in live:
            sh(["smbpasswd", "-a", "-n", name])
        r = sh(["pdbedit", "-u", name, "--set-nt-hash", nt])
        need(r["rc"] == 0, f"heslo pro {name} se nepodařilo obnovit")
        sh(["pdbedit", "-u", name, "-c", "[D]" if "D" in flags else "[]"])
        done.append(name)
    fh = q.get("ftp")
    if isinstance(fh, dict) and fh:                    # otisky hesel pro FTP/SFTP ze zálohy nastavení
        with _FTP_HLOCK:
            h = load_json(FTP_HASHES, {})
            h = h if isinstance(h, dict) else {}
            for name, v in fh.items():
                if name in allowed and isinstance(v, str) and re.match(r"^\$6\$[./A-Za-z0-9]{1,16}\$[./A-Za-z0-9]{86}\Z", v):
                    h[name] = v
            ftp_hashes_save(h)
        ftp_kick()
    return {"rc": 0, "done": done, "skipped": skipped}


# ---------------------------------------------------------------- síť

def tz_ok(tz):
    """Platné časové pásmo = jméno ze seznamu systému (soubor v /usr/share/zoneinfo, ne „posix/…“ ani „right/…“)."""
    if not (isinstance(tz, str) and TZ_RE.match(tz)) or tz.split("/")[0] in ("posix", "right", "Etc") and tz != "Etc/UTC":
        return False
    p = os.path.realpath(os.path.join("/usr/share/zoneinfo", tz))
    return p.startswith("/usr/share/zoneinfo/") and os.path.isfile(p)


def op_timezone(q):
    tz = str(q.get("tz", ""))
    need(tz_ok(tz), "neplatné časové pásmo")
    sh(["timedatectl", "set-timezone", tz])
    time.tzset()
    return {"rc": 0, "tz": tz}


def op_hostname(q):
    name = str(q.get("name", ""))
    need(HOST_RE.match(name), "neplatný název")
    need(not ad_joined() or name.split(".")[0].upper()[:15] == ad_netbios(), "Holbox je v doméně – název změníš až po odpojení od domény")
    sh(["hostnamectl", "set-hostname", name])
    h = open("/etc/hosts").read()
    h = re.sub(r"^127\.0\.1\.1\s.*$", f"127.0.1.1\t{name}", h, flags=re.M) if re.search(r"^127\.0\.1\.1\s", h, re.M) \
        else h + f"\n127.0.1.1\t{name}\n"
    open("/etc/hosts", "w").write(h)
    smb = open("/etc/samba/smb.conf").read()
    nb = name.upper()[:15]
    smb = re.sub(r"^(\s*netbios name\s*=).*$", r"\g<1> " + nb, smb, flags=re.M) if re.search(r"^\s*netbios name\s*=", smb, re.M) \
        else smb.replace("[global]", f"[global]\n   netbios name = {nb}", 1)
    open("/etc/samba/smb.conf", "w").write(smb)
    sh(["systemctl", "restart", "smbd", "nmbd"])
    try:
        tls().ensure()                                  # certifikát od CA NASu → hned i s novým názvem
    except Exception as e:  # noqa – název je změněný, certifikát dožene hodinová kontrola
        print("certifikát po změně názvu:", e, flush=True)
    return {"rc": 0}


def tls():
    """Modul tlscert.py (CA NASu + certifikát webu) ze stejné složky jako pomocník."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("archa_tlscert", os.path.join(os.path.dirname(os.path.abspath(__file__)), "tlscert.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def op_tls(q):
    """info → stav + certifikát CA ke stažení; switch → přepnout web na certifikát od CA NASu; reissue → vydat znovu;
    export → CA i s klíčem (záloha nastavení); import → CA ze zálohy (zařízení, která jí věří, zůstanou bez varování)."""
    t, a = tls(), q.get("action")
    if a == "info":
        return t.info()
    if a in ("switch", "reissue"):
        return t.ensure(switch=True, force=a == "reissue")
    if a == "export":
        t.ensure_ca()
        return {"crt": base64.b64encode(open(t.CA_CRT, "rb").read()).decode(),
                "key": base64.b64encode(open(t.CA_KEY, "rb").read()).decode(), "meta": t.load_meta()}
    if a == "import":
        crt, key = base64.b64decode(q["crt"]), base64.b64decode(q["key"])
        need(crt.startswith(b"-----BEGIN CERTIFICATE-----") and b"PRIVATE KEY-----" in key[:40], "neplatná certifikační autorita v záloze")
        with tempfile.TemporaryDirectory(dir=t.DIR) as td:
            open(f"{td}/c", "wb").write(crt)
            open(f"{td}/k", "wb").write(key)
            pub = lambda *a: subprocess.run(a, capture_output=True).stdout
            need(pub("openssl", "x509", "-in", f"{td}/c", "-noout", "-pubkey") == pub("openssl", "pkey", "-in", f"{td}/k", "-pubout")
                 and b"CA:TRUE" in pub("openssl", "x509", "-in", f"{td}/c", "-noout", "-ext", "basicConstraints"),
                 "certifikát a klíč autority v záloze k sobě nepatří")
            os.chmod(f"{td}/k", 0o600)
            os.replace(f"{td}/k", t.CA_KEY)
            os.replace(f"{td}/c", t.CA_CRT)
        meta = q.get("meta") if isinstance(q.get("meta"), dict) else {}
        h = str(meta.get("host", ""))
        with open(t.CA_META, "w") as f:
            json.dump({"host": h if HOST_RE.match(h) else "", "created": int(meta.get("created") or time.time())}, f)
        return t.ensure(switch=True)
    raise Deny("neznámá akce")


def net_conf(q):
    """Složí .network z ověřených hodnot (web posílá jen hodnoty, ne text souboru)."""
    iface, mode = str(q.get("iface", "")), q.get("mode")
    need(IFACE_RE.match(iface) and os.path.exists(f"/sys/class/net/{iface}"), "neznámé rozhraní")
    need(mode in ("dhcp", "static"), "neznámý režim")
    dns = [str(ipaddress.IPv4Address(x)) for x in (q.get("dns") or [])][:2]
    lines = ["# Spravuje Holbox NAS (Nastavení → Síť) – neupravovat ručně", "[Match]", f"Name={iface}", "", "[Network]"]
    if mode == "static":
        ifc = ipaddress.IPv4Interface(str(q.get("address", "")))
        gw = ipaddress.IPv4Address(str(q.get("gateway", "")))
        need(gw in ifc.network and gw != ifc.ip, "brána mimo síť")
        lines += [f"Address={ifc.with_prefixlen}", f"Gateway={gw}"]
        dns = dns or [str(gw)]                               # bez DNS by NAS nepřeložil žádné jméno (aktualizace, notifikace)
    else:
        lines += ["DHCP=ipv4"]
    lines += [f"DNS={x}" for x in dns]
    f = f"{NET_DIR}/10-archa-{iface}.network"
    iaid = re.findall(r"^IAID=\d+$", open(f).read(), re.M) if os.path.exists(f) else []   # most: stejná DHCP identita
    if mode == "dhcp" and (dns or iaid):
        lines += ["", "[DHCPv4]"] + iaid[:1] + (["UseDNS=false"] if dns else [])
    return iface, "\n".join(lines) + "\n"


def op_net_apply(q):
    """Zapíše síť. arm=True → záloha + návrat za N s, pokud web nepotvrdí (skript skládá pomocník)."""
    iface, conf = net_conf(q)
    f = f"{NET_DIR}/10-archa-{iface}.network"
    old = open(f).read() if os.path.exists(f) else None
    if old == conf:
        return {"rc": 0, "changed": False}
    os.makedirs(ROOT_STATE, exist_ok=True)
    if q.get("arm"):
        secs = int(q.get("seconds") or 90)
        need(30 <= secs <= 600, "neplatný čas návratu")
        if old is not None:
            open(NET_BACKUP, "w").write(old)
        elif os.path.exists(NET_BACKUP):
            os.remove(NET_BACKUP)
        restore = f"cp {NET_BACKUP} {f}" if old is not None else f"rm -f {f}"
        open(NET_SCRIPT, "w").write(f"#!/bin/sh\n# Holbox NAS – návrat nastavení sítě (nepotvrzeno)\n{restore}\n"
                                    f"networkctl reload; networkctl reconfigure {iface}\nrm -f {NET_PENDING} {NET_BACKUP} {NET_SCRIPT}\n"
                                    f"echo \"$(date '+%F %T') síť vrácena (nepotvrzeno)\" >> /var/log/archa-nas-net.log\n")
        os.chmod(NET_SCRIPT, 0o700)
        sh(["systemctl", "stop", f"{NET_UNIT}.timer"])
        sh(["systemd-run", f"--unit={NET_UNIT}", f"--on-active={secs}", "--collect", "/bin/sh", NET_SCRIPT])
    open(f, "w").write(conf)
    os.chmod(f, 0o644)
    if os.path.isdir("/etc/cloud/cloud.cfg.d"):          # cloud-init by po restartu vnutil DHCP
        open("/etc/cloud/cloud.cfg.d/99-archa-nas-network.cfg", "w").write("network: {config: disabled}\n")
    if q.get("arm"):                                      # přepnutí až po odeslání odpovědi webu
        subprocess.Popen(["/bin/sh", "-c", f"sleep 2; networkctl reload; networkctl reconfigure {iface}"])
    else:
        sh(["networkctl", "reload"])
        sh(["networkctl", "reconfigure", iface])
    return {"rc": 0, "changed": True}


def op_net_confirm(q):
    sh(["systemctl", "stop", f"{NET_UNIT}.timer"])
    for f in (NET_PENDING, NET_SCRIPT, NET_BACKUP):
        if os.path.exists(f):
            os.remove(f)
    with open("/var/log/archa-nas-net.log", "a") as lf:
        lf.write(f"{time.strftime('%F %T')} síť potvrzena\n")
    return {"rc": 0}


def op_net_revert(q):
    need(os.path.exists(NET_SCRIPT), "žádná změna sítě nečeká")
    sh(["systemctl", "stop", f"{NET_UNIT}.timer"])
    subprocess.Popen(["/bin/sh", "-c", f"sleep 1; /bin/sh {NET_SCRIPT}"])
    return {"rc": 0}


# ---------------------------------------------------------------- zálohy, aktualizace, snapshoty

def op_backup_run(q):
    jid = str(q.get("id", ""))
    need(re.match(r"^[0-9a-f]{8}$", jid) and jid in [j.get("id") for j in load_json(BACKUP_JOBS, [])], "neznámá úloha")
    return sh(["systemd-run", f"--unit=archa-backup-{jid}", "--collect", "--quiet", "/usr/bin/python3", f"{APP}/backup.py", "run", jid])


def op_backup_key(q):
    """create → vytvoří klíč, pokud není; export → vrátí i soukromý (pro zálohu nastavení); set → obnova ze zálohy."""
    os.makedirs(os.path.dirname(BACKUP_KEY), mode=0o700, exist_ok=True)
    if q.get("set"):
        priv, pub = base64.b64decode(q["priv"]), base64.b64decode(q["pub"])
        need(priv.startswith(b"-----BEGIN OPENSSH PRIVATE KEY-----") and pub.startswith(b"ssh-ed25519 "), "neplatný klíč")
        with open(BACKUP_KEY, "wb") as f:
            f.write(priv)
        os.chmod(BACKUP_KEY, 0o600)
        with open(BACKUP_KEY + ".pub", "wb") as f:
            f.write(pub)
    if q.get("create") and not os.path.exists(BACKUP_KEY):
        sh(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", f"holbox@{socket.gethostname()}", "-f", BACKUP_KEY])
    if os.path.exists(BACKUP_KEY + ".pub"):             # klíč z doby před přejmenováním: jen popisek „archa-nas@…“ → „holbox@…“
        pub = open(BACKUP_KEY + ".pub").read().strip()  # (klíč se nemění, na cílech v authorized_keys funguje dál)
        f = pub.split()
        if len(f) >= 3 and f[2].startswith("archa-nas@"):
            with open(BACKUP_KEY + ".pub", "w") as fh:
                fh.write(f"{f[0]} {f[1]} holbox@{f[2].split('@', 1)[1]}\n")
    out = {"rc": 0, "pub": open(BACKUP_KEY + ".pub").read().strip() if os.path.exists(BACKUP_KEY + ".pub") else ""}
    if q.get("export") and os.path.exists(BACKUP_KEY):
        out["priv"] = base64.b64encode(open(BACKUP_KEY, "rb").read()).decode()
    return out


def op_factory_cleanup(q):
    """Tovární nastavení: klíč pro zálohy přes síť, stav a záznamy záloh (soubory roota, web je smazat nemůže)."""
    import glob
    hs = load_json(HLIDAC_STATE, {})                # hlídač ransomwaru: uvolnit podržené snapshoty, zrušit blokace
    for n in ((hs.get("alarm") or {}).get("pre") or {}).values() if isinstance(hs, dict) else []:
        sh(["zfs", "release", "holbox-hlidac", str(n)], timeout=30)
    for f in [BACKUP_KEY, BACKUP_KEY + ".pub", ROOT_STATE + "/backup-state.json", HLIDAC_STATE, ROOT_STATE + "/trash.json",
              FTP_HASHES, LINKS_STATE, LINKS_EVENTS] + glob.glob("/var/log/archa-nas-backup/*.log") + glob.glob(SPACE_DIR + "/*.json") \
            + glob.glob(SECRET_DIR + "/cloud/*.json"):         # přístupy k cloudu (B2 klíče a heslo šifrování)
        try:
            os.remove(f)
        except OSError:
            pass
    try:                                            # odkazy ke sdílení: po znovupřipojení poolu by staré odkazy zase fungovaly
        links_save({"links": []})
    except (OSError, KeyError):
        pass
    return {"rc": 0}


def op_backup_test(q):
    host, user = str(q.get("host", "")), str(q.get("user") or "root")
    port = int(q.get("port") or 22)
    need(ADDR_RE.match(host) and re.match(r"^[a-z_][a-z0-9_-]{0,31}$", user) and 0 < port < 65536, "neplatný cíl")
    need(os.path.exists(BACKUP_KEY), "nejdřív vytvoř klíč NASu")
    cmd = ["ssh", "-i", BACKUP_KEY, "-p", str(port), "-o", "BatchMode=yes", "-o", "ConnectTimeout=15",
           "-o", "StrictHostKeyChecking=accept-new", "-o", f"UserKnownHostsFile={os.path.dirname(BACKUP_KEY)}/known_hosts",
           f"{user}@{host}", "zfs version 2>/dev/null | head -1 || true; command -v rsync >/dev/null && echo RSYNC-OK; echo SPOJENI-OK"]
    try:
        return sh(cmd, timeout=30)
    except subprocess.TimeoutExpired:
        return {"rc": 124, "out": "", "err": "časový limit"}


def pool_disks():
    """Celé disky ve všech poolech (i systémových) – ty se nikdy neformátují."""
    out = set()
    for line in sh(["zpool", "status", "-P"])["out"].splitlines():
        m = re.match(r"^\s+(/dev/\S+)", line)
        if m:
            out.add(base_disk(m.group(1)))
    return out


def op_backup_ntfs_format(q):
    """Externí disk pro zálohu čitelnou ve Windows: celý disk → GPT + jeden oddíl NTFS (rychlé formátování).
    Jen disk, který není systémový, není v žádném poolu ani připojený; web musí poslat opsaný název disku."""
    dev = str(q.get("dev", ""))
    need(re.match(r"^/dev/(sd[a-z]+|vd[a-z]+|nvme\d+n\d+)\Z", dev) and os.path.exists(dev), "neplatný disk")
    need(q.get("confirm") == os.path.basename(dev), f"pro naformátování napiš {os.path.basename(dev)}")
    need(dev not in system_disks() and dev not in pool_disks(), "systémový disk nebo disk v poolu – neformátuji")
    tree = json.loads(sh(["lsblk", "-J", "-o", "PATH,TYPE,MOUNTPOINT,FSTYPE", dev])["out"] or '{"blockdevices": []}')

    def walk(b):
        yield b
        for c in b.get("children") or []:
            yield from walk(c)
    nodes = [x for b in tree["blockdevices"] for x in walk(b)]
    need(nodes and nodes[0].get("type") == "disk", "není to celý disk")
    need(not any(x.get("mountpoint") for x in nodes), "disk je připojený – nejdřív ho odpoj")
    need(not any(x.get("fstype") == "zfs_member" for x in nodes), "disk má štítek ZFS (pool k importu?) – nejdřív ho vymaž v Úložišti")
    need(shutil.which("mkfs.ntfs"), "chybí program mkfs.ntfs (balíček ntfs-3g) – aktualizuj NAS")
    label = re.sub(r"[^A-Za-z0-9 _-]", "", str(q.get("label") or "HOLBOX-ZALOHA")).strip()[:32] or "HOLBOX-ZALOHA"
    for x in reversed(nodes[1:]):
        sh(["wipefs", "-a", x["path"]])
    sh(["wipefs", "-a", dev])
    r = sh(["sfdisk", "--quiet", "--wipe", "always", dev], input="label: gpt\n,,EBD0A0A2-B9E5-4433-87C0-68B6B72699C7\n")
    need(r["rc"] == 0, "rozdělení disku selhalo: " + r["err"].strip()[-200:])
    sh(["partprobe", dev]) if shutil.which("partprobe") else None
    sh(["udevadm", "settle"])
    part = dev + ("p1" if dev[-1].isdigit() else "1")
    for _ in range(10):
        if os.path.exists(part):
            break
        time.sleep(1)
    need(os.path.exists(part), "nový oddíl se neobjevil")
    r = sh(["mkfs.ntfs", "-Q", "-F", "-L", label, part], timeout=600)
    need(r["rc"] == 0, "formátování selhalo: " + (r["err"] or r["out"]).strip()[-200:])
    sh(["udevadm", "settle"])
    uuid = sh(["blkid", "-o", "value", "-s", "UUID", part])["out"].strip()
    need(uuid, "disk je naformátovaný, ale nemá UUID – zkus ho odpojit a připojit")
    return {"rc": 0, "uuid": uuid, "part": part, "label": label}


def op_update_install(q):
    if unit_busy(UPDATE_UNIT):
        raise Deny("aktualizace už běží")
    opts = "-y -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold"
    cmd = f"apt-get {opts} full-upgrade" if q.get("all") else f"apt-get {opts} install --only-upgrade {PKG}"
    pre = f"/usr/bin/python3 {APP}/kernelcheck.py pre-upgrade; " if os.path.exists(f"{APP}/kernelcheck.py") else ""
    # kontrola po aktualizaci: uložit běžící verzi; po instalaci ověřit, že nová naběhla, jinak se sama vrátí (updguard.py)
    pre += f"/usr/bin/python3 {APP}/updguard.py pre; "
    post = f"[ $rc -eq 0 ] && /usr/bin/python3 {APP}/updguard.py verify; "   # jádro a ZFS kontroluje apt hook (99archa-nas-zfscheck)
    script = (f"echo \"=== $(date '+%F %T') start: {cmd}\"; export DEBIAN_FRONTEND=noninteractive; {pre}"
              f"apt-get update && {cmd}; rc=$?; {post}echo \"=== $(date '+%F %T') konec (kód $rc)\"; exit $rc")
    open(UPDATE_LOG, "w").close()
    os.chmod(UPDATE_LOG, 0o644)
    return sh(["systemd-run", f"--unit={UPDATE_UNIT}", "--collect", "--quiet",
               "-p", f"StandardOutput=append:{UPDATE_LOG}", "-p", f"StandardError=append:{UPDATE_LOG}", "/bin/bash", "-c", script])


def op_update_rollback(q):
    """Ruční návrat na uloženou předchozí verzi Holbox NAS (stejná jednotka a log jako aktualizace)."""
    v = str(q.get("version", ""))
    need(re.match(r"^\d+(\.\d+){1,3}$", v) and os.path.exists(f"{ROOT_STATE}/versions/{PKG}_{v}_all.deb"), "verze není uložená")
    if unit_busy(UPDATE_UNIT):
        raise Deny("aktualizace už běží")
    open(UPDATE_LOG, "w").close()
    os.chmod(UPDATE_LOG, 0o644)
    script = f"/usr/bin/python3 {APP}/updguard.py rollback {v}"
    return sh(["systemd-run", f"--unit={UPDATE_UNIT}", "--collect", "--quiet",
               "-p", f"StandardOutput=append:{UPDATE_LOG}", "-p", f"StandardError=append:{UPDATE_LOG}", "/bin/bash", "-c", script])


def op_bootenv(q):
    """Stavy systému (systém na ZFS): seznam, nový stav, návrat (restart do stavu, ten se pak ponechá)."""
    act = q.get("action")
    be = [ "/usr/bin/python3", f"{APP}/bootenv.py"]
    if act == "list":
        r = sh(be + ["list"])
        try:
            return dict(json.loads(r["out"]), rc=0)
        except ValueError:
            return {"rc": 0, "zfs": False, "states": []}
    if act == "snapshot":
        popis = re.sub(r"[^\w .,:()/+-]", "", str(q.get("popis") or "ručně"), flags=re.U)[:60]
        return sh(be + ["snapshot", popis or "ručně"], timeout=300)
    if act == "return":
        name = str(q.get("name", ""))
        need(re.match(r"^stav-\d{8}-\d{6}$", name), "neznámý stav")
        need(not unit_busy(UPDATE_UNIT), "právě běží aktualizace – počkej na její dokončení")
        r = sh(be + ["return", name], timeout=300)
        need(r["rc"] == 0, (r["out"] + r["err"]).strip() or "návrat se nepodařilo připravit")
        return op_power({"action": "reboot"})
    raise Deny("neznámá akce")


def op_snap_restore(q):
    """Obnova souboru/složky ze snapshotu na původní místo (kopie s vlastníky). Cesty ověřené uvnitř datasetu."""
    n, rel = str(q.get("name", "")), str(q.get("path", ""))
    need(SNAP_RE.match(n), "neznámý snapshot")
    ds, snap = n.split("@", 1)
    mps = datasets()
    need(ds in mps and mps[ds].startswith("/"), "neznámý dataset")
    mp = mps[ds]
    need(mounted_dir(mp), "složka není připojená")
    root = os.path.realpath(os.path.join(mp, ".zfs", "snapshot", snap))
    src = os.path.realpath(os.path.join(root, rel.lstrip("/")))
    need(src.startswith(root + "/") and os.path.lexists(src), "soubor ve snapshotu neexistuje")
    dst = os.path.join(mp, os.path.relpath(src, root))
    inside = lambda p: p == os.path.realpath(mp) or p.startswith(os.path.realpath(mp) + "/")
    need(inside(os.path.realpath(os.path.dirname(dst))), "neplatná cesta")
    # dál jen uvnitř chrootu složky: cesty relativně k mp; symlink podstrčený uživatelem sdílení nevede mimo složku
    src = "/" + os.path.relpath(src, os.path.realpath(mp))
    dst = "/" + os.path.relpath(dst, mp)
    return {"rc": 0, "dst": jail_restore(mp, src, dst, snap)}


def jail_restore(mp, src, dst, tag, src_fd=None):
    """Kopie souboru/složky src → dst uvnitř chrootu složky mp (dst = cesta ve složce, nic se nepřepíše – při shodě
    jména vznikne „… (obnoveno <tag>)“). src je cesta ve vězení, nebo relativní k src_fd (verze zálohy mimo složku)."""
    u, g = pwd.getpwnam(SMB_USER).pw_uid, grp.getgrnam(SMB_GROUP).gr_gid   # skupina uživatelů – i u složek s kvótou

    def safe_copy(s_, d_):
        """Kopie souboru: nejdřív vlastník nas, pak práva BEZ setuid/setgid (soubor nikdy není root + setuid)."""
        shutil.copyfile(s_, d_, follow_symlinks=False)
        if os.path.islink(d_):
            os.lchown(d_, u, g)
            return d_
        st = os.lstat(s_)
        os.lchown(d_, u, g)
        os.chmod(d_, st.st_mode & 0o1777)
        os.utime(d_, ns=(st.st_atime_ns, st.st_mtime_ns))
        return d_
    def do_restore():
        d = dst
        if os.path.lexists(d):
            base, ext = os.path.splitext(d)
            d, i = f"{base} (obnoveno {tag}){ext}", 2
            while os.path.lexists(d):                 # obnoveno už podruhé → další číslo, nic se nepřepíše
                d, i = f"{base} (obnoveno {tag} {i}){ext}", i + 1
        miss, x = [], os.path.dirname(d)
        while x not in ("/", "") and not os.path.lexists(x):
            miss.append(x)
            x = os.path.dirname(x)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        for x in miss:                        # chybějící nadřazené složky patří uživatelům sdílení, ne rootovi
            os.lchown(x, u, g)
            os.chmod(x, 0o2775)
        _restore(d)
        return d

    def _restore(dst):
      if os.path.isdir(src) and not os.path.islink(src):
        shutil.copytree(src, dst, symlinks=True, copy_function=safe_copy)
        for r_, dirs, files in os.walk(dst):
            for x in dirs:
                p_ = os.path.join(r_, x)
                os.lchown(p_, u, g)
                if not os.path.islink(p_):
                    os.chmod(p_, os.lstat(p_).st_mode & 0o3777)
        os.lchown(dst, u, g)
        os.chmod(dst, os.lstat(dst).st_mode & 0o3777)
      else:
        safe_copy(src, dst)
    return in_jail(os.path.realpath(mp), do_restore, src_fd).lstrip("/")


_EVENTS_LOCK = threading.Lock()


def op_events_take(q):
    """Události od ZED, záloh a kontroly jádra (zapisuje root) → předá webu a soubor vyprázdní."""
    with _EVENTS_LOCK:                                # pomocník je vícevláknový – dvě volání nesmí sdílet .work
        extra = links_events()
        if not os.path.exists(EVENTS_IN):
            return {"rc": 0, "lines": extra}
        work = f"{EVENTS_IN}.work-{secrets.token_hex(4)}"
        os.replace(EVENTS_IN, work)
        time.sleep(0.05)                              # zapisovatel, který soubor otevřel těsně před přesunem, dopíše
        lines = open(work, errors="replace").read().splitlines()[-1000:]
        os.remove(work)
        return {"rc": 0, "lines": lines + extra}


def op_log(q):
    """Zápis do logů v /var/log (web do /var/log nesmí)."""
    name = q.get("name")
    need(name in ("archa-nas-restore.log",), "neznámý log")
    with open(f"/var/log/{name}", "a") as f:
        f.write(str(q.get("line", ""))[:2000].replace("\n", " ") + "\n")
    return {"rc": 0}


# Logy systému (stránka Logy) – jen čtení, pevný seznam zdrojů. Deník systemd: jednotky (i se *) nebo jádro.
LOG_JOURNAL = {
    "all": [],
    "archa": ["mininas.service", "archa-nas-helper.service", "archa-nas-maint.service", "archa-nas-updcheck.service",
              "archa-nas-bootenv.service", "archa-nas-zfsguard.service", "archa-nas-zfsretry.service",
              "archa-nas-zfsroot.service", "archa-nas-power.service", "archa-nas-zfsbuild.service",
              "archa-power.service", "archa-power-off.service", "archa-power-retry.service"],
    "update": ["archa-nas-update.service", "unattended-upgrades.service", "apt-daily.service",
               "apt-daily-upgrade.service"],
    "storage": ["zfs-zed.service", "zfs-import-cache.service", "zfs-import-scan.service", "zfs-mount.service",
                "zfs-share.service", "zfs-load-module.service", "smartmontools.service", "smartd.service",
                "mininas-autosnap.service"],
    "backup": ["archa-nas-backup.service", "archa-nas-backup-plug.service", "archa-backup-*.service",
               "archa-vm-snap.service"],
    "shares": ["smbd.service", "nmbd.service", "winbind.service", "nfs-server.service", "nfs-mountd.service",
               "rpc-statd.service", "nfsdcld.service", "nfs-idmapd.service"],
    "iscsi": ["archa-nas-iscsi.service", "rtslib-fb-targetctl.service"],
    "ups": ["nut-server.service", "nut-monitor.service", "nut-driver@*.service", "nut-driver-enumerator.service"],
    "vm": ["archa-vm@*.service", "archa-vm-install-*.service", "archa-vm-restore-*.service"],
    "access": ["ssh.service", "nginx.service", "systemd-logind.service"],
    "network": ["systemd-networkd.service", "systemd-resolved.service", "systemd-timesyncd.service",
                "archa-net-rollback.service"],
    "kernel": None,                                  # -k: disky, síť, hardware
}
# Soubory logů (posledních ~2 MB); klíč → cesta
LOG_FILES = {
    "f_update": "/var/log/archa-nas-update.log",
    "f_unattended": "/var/log/unattended-upgrades/unattended-upgrades.log",
    "f_dpkg": "/var/log/dpkg.log",
    "f_smbd": "/var/log/samba/log.smbd",
    "f_nmbd": "/var/log/samba/log.nmbd",
    "f_winbind": "/var/log/samba/log.winbindd",
    "f_nginx": "/var/log/nginx/error.log",
    "f_net": "/var/log/archa-nas-net.log",
    "f_restore": "/var/log/archa-nas-restore.log",
}
LOG_PRIO = {"all": None, "warning": "warning", "err": "err"}
# Protokol změn ve sdílení (Samba full_audit → deník, identifikátor smbd_audit). %U = přihlášený uživatel (ne force user).
# create_file zapíše i každé čtení – stránka Logy z něj ukáže jen vytvoření / přepsání / otevření pro zápis.
AUDIT_SMB = ["   full_audit:prefix = %U|%I|%m|%S",
             "   full_audit:success = mkdirat renameat unlinkat create_file", "   full_audit:failure = none",
             "   full_audit:facility = LOCAL5", "   full_audit:priority = NOTICE"]
# Jen pro hlídač ransomwaru (složka bez Protokolu změn): zápisy, přejmenování, mazání – žádné otevírání ke čtení.
# Prohlížení fotek a přehrávání tak deník nezaplňují (Protokol změn jiných složek si drží delší historii).
AUDIT_HL = ["   full_audit:prefix = %U|%I|%m|%S",
            "   full_audit:success = mkdirat renameat unlinkat pwrite_send", "   full_audit:failure = none",
            "   full_audit:facility = LOCAL5", "   full_audit:priority = NOTICE"]
# Koš (Samba recycle): smazané soubory → <složka>/.recycle/<uživatel>/<původní cesta>; klienti ho nevidí (veto),
# obnovuje správce na webu. full_audit nad recycle → v protokolu je „smazáno“, ne přesun do koše.
TRASH = ".recycle"
TRASH_SMB = ["   recycle:repository = .recycle/%U", "   recycle:keeptree = yes", "   recycle:versions = yes",
             "   recycle:touch = no", "   recycle:directory_mode = 0770",
             "   recycle:exclude = ~$*,*.tmp,*.TMP,*.temp,*.part,*.crdownload,Thumbs.db,desktop.ini,.DS_Store,._*,.~lock.*",
             "   veto files = /.recycle/"]


HLIDAC_CONF = CONF_DIR + "/hlidac.json"
HLIDAC_STATE = ROOT_STATE + "/hlidac.json"


def hlidac_on(s):
    """Hlídač ransomwaru hlídá tohle sdílení (SMB, ne Time Machine, ne výjimka) → potřebuje protokol změn Samby."""
    c = load_json(HLIDAC_CONF, {})
    c = c if isinstance(c, dict) else {}
    return c.get("enabled", True) is not False and bool(s.get("smb")) and not s.get("timemachine") \
        and s.get("name") not in (c.get("exclude") or [])


def audit_lines(lines):
    return lines


def smb_vfs(s, fruit=False):
    tm = bool(s.get("timemachine"))                 # zálohy Macu: koš ani protokol změn (tisíce dílů zálohy) se nezapínají
    full, trash = s.get("audit") and not tm, s.get("trash") and not tm
    audit = (full or hlidac_on(s)) and not tm
    mods = (["full_audit"] if audit else []) + (["catia", "fruit", "streams_xattr"] if fruit else []) \
        + (["recycle"] if trash else []) + ["shadow_copy2"]
    return ["   vfs objects = " + " ".join(mods), *(audit_lines(AUDIT_SMB if full else AUDIT_HL) if audit else []), *(TRASH_SMB if trash else []),
            *(["   hide files = /_holbox_hlidac*/"] if hlidac_on(s) else [])]


# Podpora Macu (vfs_fruit) – zapíná se jen, když má aspoň jedna složka Time Machine. Nastavení podle doporučení Samby:
# metadata Macu v rozšířených atributech, žádné změny práv z Macu (nfs_aces), úklid prázdných souborů ._
FRUIT_GLOBAL = ["   fruit:metadata = stream", "   fruit:model = MacSamba", "   fruit:posix_rename = yes",
                "   fruit:veto_appledouble = no", "   fruit:nfs_aces = no", "   fruit:wipe_intentionally_left_blank_rfork = yes",
                "   fruit:delete_empty_adfiles = yes"]
TM_STATE = ROOT_STATE + "/timemachine.json"         # složky Time Machine ohlášené při posledním startu smbd


def tm_smb(s):
    if not s.get("timemachine"):
        return []
    try:
        gbs = int(s.get("tm_max") or 0)
    except (TypeError, ValueError):
        gbs = 0
    return ["   fruit:time machine = yes", *([f"   fruit:time machine max size = {gbs}G"] if 0 < gbs <= 10 ** 6 else [])]


_W_ACCESS = 0x2 | 0x4 | 0x40000000 | 0x10000000       # zápis dat, připojení, GENERIC_WRITE, GENERIC_ALL


def audit_entry(msg, roots):
    """Řádek full_audit → záznam pro web, nebo None (čtení, pomocné kroky Samby)."""
    f = msg.split("|")
    if len(f) < 7 or f[5] != "ok":
        return None
    user, ip, machine, share, op = f[:5]
    user = ad_qualify(user)
    root = roots.get(share, "")
    rest = "|".join(f[6:])                             # cesty můžou obsahovat „|“ (NFS, Mac) – skládat zpět

    def rel(p):
        return (p[len(root):].lstrip("/") or "/") if root and (p == root or p.startswith(root + "/")) else p
    tmp = "/.::TMPNAME:"
    if op == "renameat" and len(f) >= 8:
        sep = ("|" + root) if root and ("|" + root) in rest else "|/"      # obě cesty jsou absolutní
        src, _, dst = rest.partition(sep)
        dst = (sep[1:] + dst) if dst else f[7]
        if tmp in src:
            act, path, to = "mkdir", dst, ""          # Samba tvoří složku pod dočasným jménem a pak ji přejmenuje
        else:
            act, path, to = "rename", src, dst
    elif op == "unlinkat":
        act, path, to = "delete", rest, ""
    elif op == "pwrite_send":                          # jen hlídač ransomwaru (složky bez Protokolu změn)
        act, path, to = "write", rest, ""
    elif op == "create_file" and len(f) >= 10:
        try:
            acc = int(f[6], 16)
        except ValueError:
            return None
        f[9] = "|".join(f[9:])
        if f[7] != "file" or tmp in f[9]:
            return None
        if f[8] in ("create", "overwrite", "overwrite_if", "supersede"):
            act = "create" if f[8] == "create" else "overwrite"
        elif acc & _W_ACCESS:
            act = "write"
        else:
            return None                                # jen čtení / zjištění vlastností
        path, to = f[9], ""
    else:
        return None                                    # mkdirat (dočasné jméno) a ostatní
    return {"user": user, "ip": ip, "machine": machine, "share": share, "act": act, "path": rel(path), "to": rel(to) if to else ""}


def op_logs(q):
    """Čtení logů: deník systemd (zdroj, závažnost, čas / start, hledaný text) nebo konec souboru logu."""
    src = q.get("source")
    limit = q.get("limit", 500)
    need(isinstance(limit, int) and 1 <= limit <= 5000, "neplatný počet řádků")
    text = q.get("q") or ""
    need(isinstance(text, str) and len(text) <= 200 and "\0" not in text, "neplatný hledaný text")
    if src in LOG_FILES:
        path = LOG_FILES[src]
        try:
            st = os.stat(path)
            with open(path, "rb") as f:
                f.seek(max(0, st.st_size - 2 * 1024 * 1024))
                data = f.read().decode("utf-8", "replace")
        except FileNotFoundError:
            return {"rc": 0, "file": path, "exists": False, "lines": []}
        lines = data.splitlines()
        if st.st_size > 2 * 1024 * 1024 and lines:
            lines = lines[1:]                            # první řádek může být useknutý
        if text:
            t = text.lower()
            lines = [l for l in lines if t in l.lower()]
        return {"rc": 0, "file": path, "exists": True, "size": st.st_size, "mtime": int(st.st_mtime),
                "lines": lines[-limit:], "total": len(lines)}
    if src == "smbaudit":
        return audit_log(q, limit, text)
    need(src in LOG_JOURNAL, "neznámý zdroj logu")
    prio = q.get("prio", "all")
    need(prio in LOG_PRIO, "neplatná závažnost")
    argv = ["journalctl", "--no-pager", "-o", "json", "-n", str(limit), "--output-fields",
            "MESSAGE,PRIORITY,_SYSTEMD_UNIT,UNIT,SYSLOG_IDENTIFIER,_COMM,_TRANSPORT"]
    boot = q.get("boot")
    since = q.get("since")
    if boot is not None:
        need(boot in (0, -1, -2), "neplatný start")
        argv += ["-b", str(boot)]
    if since is not None:
        need(isinstance(since, int) and 0 < since <= 400 * 86400, "neplatný čas")
        argv += ["--since", f"@{int(time.time()) - since}"]
    if LOG_JOURNAL[src] is None:
        argv.append("-k")
    for u in LOG_JOURNAL[src] or []:
        argv += ["-u", u]
    if LOG_PRIO[prio]:
        argv += ["-p", LOG_PRIO[prio]]
    if text:
        argv += ["--case-sensitive=false", "-g", re.escape(text)]    # doslovný text, žádný regulární výraz od uživatele
    r = sh(argv, timeout=60)
    items = []
    for l in r["out"].splitlines():
        try:
            e = json.loads(l)
        except ValueError:
            continue
        msg = e.get("MESSAGE", "")
        if isinstance(msg, list):                        # binární / ne-UTF-8 zpráva
            msg = bytes(x & 0xFF for x in msg if isinstance(x, int)).decode("utf-8", "replace")
        elif msg is None:
            msg = ""
        try:
            pr = int(e.get("PRIORITY", 6))
        except (TypeError, ValueError):
            pr = 6
        items.append({"t": int(e.get("__REALTIME_TIMESTAMP", 0)) / 1e6, "p": pr,
                      "u": (e.get("UNIT") if e.get("_SYSTEMD_UNIT") == "init.scope" and e.get("UNIT") else e.get("_SYSTEMD_UNIT"))
                      or ("kernel" if e.get("_TRANSPORT") == "kernel" else ""),
                      "id": e.get("SYSLOG_IDENTIFIER") or e.get("_COMM") or "", "m": str(msg)[:4000]})
    err = r["err"].strip() if r["rc"] not in (0, 1) else ""   # rc 1 = nic nenalezeno (-g)
    return {"rc": 0, "items": items, "err": err[:500]}


JOURNALD_SYS = "/etc/systemd/journald.conf.d/archa-nas.conf"
JOURNALD_AUDIT = "/etc/systemd/journald@archa-audit.conf"
LOG_KEEP = (1, 3, 6, 12)                               # měsíce


def journal_bytes(namespace=None):
    try:
        mid = open("/etc/machine-id").read().strip()
    except OSError:
        return 0
    d = f"/var/log/journal/{mid}" + (f".{namespace}" if namespace else "")
    try:
        return sum(e.stat().st_size for e in os.scandir(d) if e.is_file())
    except OSError:
        return 0


def op_log_retention(q):
    """Uchovávání logů: systémový deník max 1 GB, protokol změn ve sdílení (deník archa-audit) max 500 MB; délka v měsících."""
    if q.get("set"):
        s, a = q.get("system"), q.get("audit")
        need(s in LOG_KEEP and a in LOG_KEEP, "neplatná doba uchování")
        os.makedirs(os.path.dirname(JOURNALD_SYS), exist_ok=True)
        with open(JOURNALD_SYS, "w") as f:
            f.write(f"# Holbox NAS – uchovávání systémových logů (mění stránka Logy systému)\n[Journal]\nSystemMaxUse=1G\nMaxRetentionSec={s}month\n")
        with open(JOURNALD_AUDIT, "w") as f:
            f.write(f"# Holbox NAS – protokol změn ve sdílení (mění stránka Logy systému)\n[Journal]\nStorage=persistent\nSystemMaxUse=500M\nMaxRetentionSec={a}month\n")
        sh(["systemctl", "restart", "systemd-journald"], timeout=60)
        if unit_busy("systemd-journald@archa-audit.service"):
            sh(["systemctl", "restart", "systemd-journald@archa-audit.service"], timeout=60)
        sh(["journalctl", f"--vacuum-time={s}month"], timeout=120)           # starší soubory hned pryč
        sh(["journalctl", "--namespace=archa-audit", f"--vacuum-time={a}month"], timeout=120)
    cur = {}
    for key, path in (("system", JOURNALD_SYS), ("audit", JOURNALD_AUDIT)):
        try:
            m = re.search(r"^MaxRetentionSec=(\d+)month", open(path).read(), re.M)
            cur[key] = int(m.group(1)) if m else None
        except OSError:
            cur[key] = None
    return {"rc": 0, "system": cur["system"] or 3, "audit": cur["audit"] or 6,
            "used": {"system": journal_bytes(), "audit": journal_bytes("archa-audit")}}


def audit_log(q, limit, text):
    """Protokol změn ve sdílení: přečte víc řádků (čtení se zahodí), vrátí nejvýš limit změn."""
    shares = [s for s in load_json(SHARES, []) if isinstance(s, dict)]
    ds = datasets()
    roots = {s.get("name"): ds.get(s.get("dataset"), "") for s in shares}
    audited = {s.get("name") for s in shares if s.get("audit")}
    # --namespace=*: vlastní deník archa-audit (od 1.33.0) i starší záznamy v hlavním deníku
    argv = ["journalctl", "--no-pager", "--namespace=*", "-o", "json", "-t", "smbd_audit", "-n", str(min(limit * 20, 100000)),
            "--output-fields", "MESSAGE"]
    boot, since = q.get("boot"), q.get("since")
    if boot is not None:
        need(boot in (0, -1), "neplatný start")
        argv += ["-b", str(boot)]
    if since is not None:
        need(isinstance(since, int) and 0 < since <= 400 * 86400, "neplatný čas")
        argv += ["--since", f"@{int(time.time()) - since}"]
    if text:
        argv += ["--case-sensitive=false", "-g", re.escape(text)]
    r = sh(argv, timeout=90)
    out = []
    for l in r["out"].splitlines():
        try:
            e = json.loads(l)
        except ValueError:
            continue
        m = e.get("MESSAGE")
        if isinstance(m, list):
            m = bytes(x & 0xFF for x in m if isinstance(x, int)).decode("utf-8", "replace")
        x = audit_entry(str(m or ""), roots)
        if not x or x["share"] not in audited:        # záznamy jen pro hlídač ransomwaru do Protokolu změn nepatří
            continue
        x["t"] = int(e.get("__REALTIME_TIMESTAMP", 0)) / 1e6
        # opakovaný zápis téhož souboru stejným uživatelem do 5 s (Windows otevírá soubor několikrát) → jeden záznam
        p = next((o for o in reversed(out[-20:]) if o["path"] == x["path"] and o["user"] == x["user"]), None)
        if p and x["act"] == "write" and p["act"] in ("write", "overwrite", "create") and x["t"] - p["t"] < 5:
            continue
        out.append(x)
    return {"rc": 0, "audit": out[-limit:], "enabled": sorted(s.get("name", "") for s in shares if s.get("audit")),
            "err": r["err"].strip()[:500] if r["rc"] not in (0, 1) else ""}


def trash_roots():
    """{sdílení: kořen složky} jen pro sdílení se zapnutým košem. Složka .recycle u sdílení s vypnutým košem
    jsou běžná data uživatele (třeba po přenosu z jiného NASu) – koš na ně nesahá."""
    ds = datasets()
    out = {}
    for s in load_json(SHARES, []):
        if not isinstance(s, dict) or not s.get("trash"):
            continue
        mp = ds.get(s.get("dataset"), "")
        if mp.startswith("/") and mp != "/":
            out[s["name"]] = mp
    return out


def trash_dsets(root):
    """Datasety připojené v kořeni sdílení nebo pod ním: [(předpona cesty vůči kořeni, přípojný bod)], kořen první.
    Každý dataset je jiný souborový systém – Samba do koše v kořeni přesunout nemůže (rename přes hranici FS selže
    a soubor se smaže natrvalo), proto má každý dataset vlastní .recycle a v koši nadřazeného vede odkaz."""
    root = os.path.realpath(root)
    out = []
    for n, mp in datasets().items():
        if mp.startswith("/") and (mp == root or mp.startswith(root + "/")) and os.path.isdir(mp) and mounted_dir(mp):
            out.append(("" if mp == root else os.path.relpath(mp, root), mp))
    return sorted(out, key=lambda x: (x[0].count("/") + bool(x[0]), x[0]))


def trash_links():
    """Odkazy pro koš v datasetech: v .recycle/<uživatel> nadřazeného datasetu je na místě podsložky-datasetu odkaz
    do jejího vlastního .recycle/<uživatel>. Samba přes odkaz přesune soubor v rámci jednoho FS (i velký, bez kopírování).
    Vše v chrootu nadřazeného datasetu a bez následování cizích odkazů (uživatel by je mohl podstrčit přes NFS)."""
    users = sorted(u for u in our_users() if re.match(r"^[A-Za-z0-9_.-]{1,32}\Z", u))
    try:
        uid, gid = pwd.getpwnam(SMB_USER).pw_uid, grp.getgrnam(SMB_GROUP).gr_gid
    except KeyError:
        return
    for share, root in trash_roots().items():
        dl = trash_dsets(root)
        for pre, cmp_ in dl:
            if not pre:
                continue
            par = max((x for x in dl if x[1] != cmp_ and (x[0] == "" or pre.startswith(x[0] + "/"))), key=lambda x: len(x[0]))
            rel = os.path.relpath(cmp_, par[1])

            def work(rel=rel):
                def ensure_dir(path):
                    cur = ""
                    for part in path.strip("/").split("/"):
                        cur += "/" + part
                        try:
                            st = os.lstat(cur)
                        except FileNotFoundError:
                            os.mkdir(cur)
                            os.lchown(cur, uid, gid)
                            os.chmod(cur, 0o2770)
                            continue
                        need(_st.S_ISDIR(st.st_mode) and not _st.S_ISLNK(st.st_mode), "v cestě koše je odkaz nebo soubor")
                for u in users:
                    ensure_dir(f"/{rel}/{TRASH}/{u}")              # vlastní koš podsložky-datasetu
                    link = f"/{TRASH}/{u}/{rel}"
                    ensure_dir(os.path.dirname(link))
                    target = os.path.relpath(f"/{rel}/{TRASH}/{u}", os.path.dirname(link))
                    try:
                        st = os.lstat(link)
                        if _st.S_ISLNK(st.st_mode):
                            if os.readlink(link) == target:
                                continue
                            os.unlink(link)
                        elif _st.S_ISDIR(st.st_mode):           # prázdné složky po dřívějších nepovedených přesunech
                            for r_, ds_, fs_ in os.walk(link, topdown=False):
                                for d_ in ds_:
                                    try:
                                        os.rmdir(os.path.join(r_, d_))
                                    except OSError:
                                        pass
                            os.rmdir(link)                       # neprázdná zůstane (výjimka) – nic se nemaže
                        else:
                            continue
                    except FileNotFoundError:
                        pass
                    except OSError:
                        continue
                    os.symlink(target, link)
                return 0
            try:
                in_jail(os.path.realpath(par[1]), work)
            except Exception as e:  # noqa – jedna složka nezastaví ostatní
                print("trash_links", share, rel, e, file=sys.stderr, flush=True)


def trash_walk(base, topdown=True):
    """Procházení koše BEZ následování symbolických odkazů – ani samotné .recycle nesmí být odkaz
    (uživatel by ho přes NFS mohl přesměrovat na / nebo jinou složku). Vrací (cesta, podsložky, soubory, dir_fd)."""
    try:
        st = os.lstat(base)
    except OSError:
        return
    if not _st.S_ISDIR(st.st_mode):
        return
    yield from os.fwalk(base, topdown=topdown, follow_symlinks=False)


def trash_days():
    try:
        d = int(load_json(CONF_DIR + "/config.json", {}).get("trash_days", 30))
    except (TypeError, ValueError, AttributeError):
        d = 30
    return d if d in (7, 14, 30, 90) else 30


def _trash_rel(user, path):
    """Ověřená relativní cesta v koši: uživatel = jedna složka, cesta bez .. a bez koše samotného."""
    need(isinstance(user, str) and user and "/" not in user and user not in (".", "..") and "\0" not in user, "neplatný uživatel")
    need(isinstance(path, str) and path and "\0" not in path and len(path) < 4096, "neplatná cesta")
    parts = [p for p in path.split("/") if p not in ("", ".")]
    need(parts and ".." not in parts and parts[0] != TRASH, "neplatná cesta")
    return "/".join(parts)


def _trash_cleanup(d, stop):
    """Smaže prázdné složky v koši od d nahoru (nejvýš po stop)."""
    while d.startswith(stop + "/"):
        try:
            os.rmdir(d)
        except OSError:
            return
        d = os.path.dirname(d)


def trash_summary(write=True):
    tot = {"count": 0, "bytes": 0, "shares": {}, "t": int(time.time()), "days": trash_days()}
    for name, root in trash_roots().items():
        n = b = 0
        for _pre, mp in trash_dsets(root):
            for r, dirs, files, dfd in trash_walk(os.path.join(mp, TRASH)):
                for f in files:
                    try:
                        st = os.stat(f, dir_fd=dfd, follow_symlinks=False)
                    except OSError:
                        continue
                    if _st.S_ISLNK(st.st_mode):
                        continue                      # odkaz do koše podsložky-datasetu
                    n += 1
                    b += st.st_size
        tot["shares"][name] = {"count": n, "bytes": b}
        tot["count"] += n
        tot["bytes"] += b
    if write:
        try:
            with open(ROOT_STATE + "/trash.json.tmp", "w") as f:
                json.dump(tot, f)
            os.replace(ROOT_STATE + "/trash.json.tmp", ROOT_STATE + "/trash.json")
        except OSError:
            pass
    return tot


def gone_folder(root, path, cache):
    """Nejvyšší složka cesty, která na původním místě už neexistuje (= smazaná složka), jinak None. Bez následování odkazů."""
    parts = path.split("/")[:-1]
    for i in range(1, len(parts) + 1):
        pre = "/".join(parts[:i])
        if pre not in cache:
            try:
                cache[pre] = _st.S_ISDIR(os.lstat(os.path.join(root, pre)).st_mode)
            except OSError:
                cache[pre] = False
        if not cache[pre]:
            return pre
    return None


def op_trash_list(q):
    """Obsah košů: soubory (i ze smazaných složek) s původní cestou, kdo smazal a kdy (změna inode = přesun do koše)."""
    items = []
    for name, root in trash_roots().items():
        gone = {}
        for pre, mp in trash_dsets(root):
            base = os.path.join(mp, TRASH)
            for r, dirs, files, dfd in trash_walk(base):
                rel = os.path.relpath(r, base)
                if rel == ".":
                    continue                          # soubory přímo v .recycle nepatří žádnému uživateli
                u, _, sub = rel.partition("/")
                for f in files:
                    try:
                        st = os.stat(f, dir_fd=dfd, follow_symlinks=False)
                    except OSError:
                        continue
                    if _st.S_ISLNK(st.st_mode):
                        continue                      # odkaz do koše podsložky-datasetu
                    p_ = f"{sub}/{f}" if sub else f
                    full = f"{pre}/{p_}" if pre else p_
                    it = {"share": name, "user": u, "path": full, "size": st.st_size, "t": int(st.st_ctime)}
                    fo = gone_folder(root, full, gone)
                    if fo:
                        it["folder"] = fo                 # soubor ze smazané složky (složka na původním místě už není)
                    items.append(it)
    items.sort(key=lambda x: -x["t"])
    summ = trash_summary()
    return {"rc": 0, "items": items[:20000], "total": len(items), "summary": summ, "days": trash_days(),
            "enabled": sorted(s["name"] for s in load_json(SHARES, []) if isinstance(s, dict) and s.get("trash"))}


_COPY_RE = re.compile(r"^Copy #\d+ of (.+)$")


def op_trash_items(q):
    """Obnova (na původní místo; existuje-li, jako „… (obnoveno …)“) nebo trvalé smazání vybraných položek koše."""
    act = q.get("action")
    need(act in ("restore", "delete"), "neznámá akce")
    items = q.get("items")
    need(isinstance(items, list) and 0 < len(items) <= 20000, "nic není vybráno")
    roots = trash_roots()
    by = {}
    dsl = {}
    for it in items:
        need(isinstance(it, dict) and it.get("share") in roots, "neznámá sdílená složka")
        rel = _trash_rel(it.get("user"), it.get("path"))
        if it["share"] not in dsl:                     # jednou na sdílení (setdefault by volal zfs list u každého souboru)
            dsl[it["share"]] = trash_dsets(roots[it["share"]])
        dl = dsl[it["share"]]
        pre, mp_ = max((x for x in dl if x[0] == "" or rel.startswith(x[0] + "/")), key=lambda x: len(x[0]))
        by.setdefault((mp_, pre), []).append((it.get("user"), rel[len(pre) + 1:] if pre else rel))
    u_, g_ = pwd.getpwnam(SMB_USER).pw_uid, grp.getgrnam(SMB_GROUP).gr_gid
    stamp = time.strftime("%Y-%m-%d %H-%M")
    done, failed, dsts = 0, [], []
    for (mp_, pre_), lst in by.items():
        mp = os.path.realpath(mp_)

        def work():
            ok, bad, out = 0, [], []
            for user, rel in lst:
                ub = f"/{TRASH}/{user}"
                src = f"{ub}/{rel}"
                try:
                    need(os.path.realpath(os.path.dirname(src)).startswith(ub + "/") or os.path.realpath(os.path.dirname(src)) == ub,
                         "neplatná cesta")
                    need(os.path.lexists(src) and not os.path.isdir(src) or os.path.islink(src), "položka v koši už není")
                    if act == "delete":
                        os.unlink(src)
                    else:
                        d, name = os.path.split("/" + rel)
                        m = _COPY_RE.match(name)
                        if m:
                            name = m.group(1)              # další verze stejného souboru (recycle:versions)
                        dst = os.path.join(d, name)
                        if os.path.lexists(dst):
                            b_, e_ = os.path.splitext(name)
                            dst = os.path.join(d, f"{b_} (obnoveno {stamp}){e_}")
                            i = 2
                            while os.path.lexists(dst):
                                dst = os.path.join(d, f"{b_} (obnoveno {stamp} {i}){e_}")
                                i += 1
                        need(not os.path.realpath(os.path.dirname(dst) or "/").startswith(f"/{TRASH}"), "neplatný cíl")
                        miss, x = [], os.path.dirname(dst)
                        while x not in ("/", "") and not os.path.lexists(x):
                            miss.append(x)
                            x = os.path.dirname(x)
                        need(os.path.isdir(x) and not os.path.islink(x), "cílová složka není složka")
                        for x in reversed(miss):     # chybějící složky patří uživatelům sdílení, ne rootovi
                            os.mkdir(x)
                            os.lchown(x, u_, g_)
                            os.chmod(x, 0o2775)
                        os.rename(src, dst)
                        out.append(dst.lstrip("/"))
                    _trash_cleanup(os.path.dirname(src), ub)
                    ok += 1
                except Exception as e:                 # noqa – jedna vadná položka nezastaví ostatní
                    bad.append(f"{rel}: {e.args[0] if isinstance(e, Deny) and e.args else e}")
            return {"ok": ok, "bad": bad[:20], "out": out[:50]}
        r = in_jail(mp, work)
        done += r["ok"]
        failed += [f"{pre_}/{x}" if pre_ else x for x in r["bad"]]
        dsts += [f"{pre_}/{x}" if pre_ else x for x in r["out"]]
    trash_summary()
    try:
        trash_links()
    except Exception:  # noqa
        pass
    return {"rc": 0, "done": done, "failed": failed, "dst": dsts}


def op_trash_empty(q):
    """Vysypání koše: celé (share = None) nebo jedné sdílené složky; jen starší než days (automatické mazání).
    Prochází koš kořene sdílení i koše podsložek-datasetů; odkazy mezi nimi (trash_links) nechává."""
    roots = trash_roots()
    share, days = q.get("share"), q.get("days")
    need(share is None or share in roots, "neznámá sdílená složka")
    need(days is None or (isinstance(days, int) and 0 < days <= 3650), "neplatný počet dní")
    limit = time.time() - days * 86400 if days else None

    def work():
        c = 0
        # uvnitř chrootu složky, bez následování odkazů; mazání relativně k otevřené složce (dir_fd)
        for r, dirs, files, dfd in trash_walk("/" + TRASH, topdown=False):
            for f in files:
                try:
                    st = os.stat(f, dir_fd=dfd, follow_symlinks=False)
                    if _st.S_ISLNK(st.st_mode):
                        continue                      # odkaz do koše podsložky-datasetu (nebo cizí odkaz) – necháme
                    if limit is None or st.st_ctime < limit:
                        os.unlink(f, dir_fd=dfd)
                        c += 1
                except OSError:
                    pass
            for d in dirs:
                try:
                    os.rmdir(d, dir_fd=dfd)          # jen prázdné složky
                except OSError:
                    pass
        return c
    n = 0
    for name, root in roots.items():
        if share and name != share:
            continue
        for _pre, mp in trash_dsets(root):
            if os.path.isdir(os.path.join(mp, TRASH)) and not os.path.islink(os.path.join(mp, TRASH)):
                n += in_jail(os.path.realpath(mp), work)
    trash_summary()
    try:
        trash_links()
    except Exception:  # noqa
        pass
    return {"rc": 0, "deleted": n}


# Stav jednotky přes list-units: „is-active“ na skončenou dočasnou jednotku (systemd-run --collect) zapíše do
# journalu „Failed to open /run/systemd/transient/…“ – při dotazu každé 2 s to zaplavilo Logy systému.
def unit_state(unit):
    out = sh(["systemctl", "list-units", "--all", "--plain", "--no-legend", "--full", unit if "." in unit else unit + ".service"])["out"].split()
    return out[2] if len(out) >= 3 else "inactive"


def unit_busy(unit):
    return unit_state(unit) in ("active", "activating")


def kernel_blocked():
    try:
        return bool(json.load(open(KERNEL_STATE)).get("blocked"))
    except (OSError, ValueError):
        return False


def op_power(q):
    """Restart / vypnutí NASu. Nikdy když nové jádro nemá modul ZFS (po startu by se nepřipojily pooly)
    nebo když běží aktualizace či sestavování modulu. Spustí se se zpožděním, aby web stihl odpovědět.
    force_reboot: okamžitý restart jádra (sysrq) – když je pool pozastavený a ZFS visí, běžný restart by zamrzl."""
    act = q.get("action")
    need(act in ("reboot", "poweroff", "force_reboot"), "neznámá akce")
    if act == "force_reboot":
        need(q.get("confirm") == "restart", "pro vynucený restart napiš restart")
        need(not kernel_blocked(), "žádné jádro nemá sestavený modul ZFS – po startu by se nepřipojily pooly. Nejdřív sestav modul (Aktualizace).")
        need(not unit_busy(UPDATE_UNIT), "právě běží aktualizace – počkej na její dokončení")
        # sync na pozadí (na pozastaveném poolu by visel), pak okamžitý restart; výchozí zůstává ověřené jádro
        subprocess.Popen(["/bin/sh", "-c", "echo 1 > /proc/sys/kernel/sysrq; sleep 2; echo s > /proc/sysrq-trigger; sleep 3; "
                          "echo u > /proc/sysrq-trigger; sleep 2; echo b > /proc/sysrq-trigger"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return {"rc": 0, "out": "", "err": ""}
    need(not kernel_blocked(), "žádné jádro nemá sestavený modul ZFS – po startu by se nepřipojily pooly. Nejdřív sestav modul (Aktualizace).")
    need(not unit_busy(UPDATE_UNIT), "právě běží aktualizace – počkej na její dokončení")
    need(not unit_busy(ZFSBUILD_UNIT) and not unit_busy("archa-nas-zfsretry"), "právě se sestavuje modul ZFS – počkej na dokončení")
    need(not unit_busy(POWER_UNIT + ".timer") and not unit_busy(POWER_UNIT + ".service"), "restart nebo vypnutí už je naplánované")
    need(not unit_busy(VOLR_UNIT), "právě se obnovuje disk ze zálohy – počkej na dokončení")
    need(not unit_busy("archa-nas-hlidac-obnova"), "právě se obnovují soubory po poplachu – počkej na dokončení")
    # nové jádro jen na zkoušku (jeden start); výchozí zůstává ověřené jádro se ZFS
    sh(["/usr/bin/python3", f"{APP}/kernelcheck.py", "prepare-reboot"], timeout=600)
    # nejdřív řádně vypnout běžící virtuální stroje (průběh ukazuje vypínací stránka), pak systemctl poweroff/reboot
    return sh(["systemd-run", f"--unit={POWER_UNIT}", "--collect", "--quiet", "--on-active=3",
               "/usr/bin/python3", f"{APP}/vm.py", "host-power", act])


def op_zfs_rebuild(q):
    """Znovu se pokusí sestavit modul ZFS pro nejnovější jádro (kernelcheck.py post-upgrade) – na pozadí."""
    need(not unit_busy(ZFSBUILD_UNIT) and not unit_busy("archa-nas-zfsretry"), "modul ZFS se už sestavuje")
    need(not unit_busy(UPDATE_UNIT), "právě běží aktualizace – modul se zkontroluje po ní sám")
    return sh(["systemd-run", f"--unit={ZFSBUILD_UNIT}", "--collect", "--quiet",
               "/usr/bin/python3", f"{APP}/kernelcheck.py", "post-upgrade"])


def op_mok_state(q):
    """Secure Boot: je klíč, kterým DKMS podepisuje modul ZFS, zapsaný v UEFI (MOK)?"""
    import mok
    return {"state": mok.state(), "password": mok.password()}


def op_mok_import(q):
    """Secure Boot: připraví zápis klíče modulu ZFS do UEFI – potvrdí se na modré obrazovce při dalším startu."""
    import mok
    need(mok.secure_boot(), "Secure Boot je vypnutý – klíč není potřeba")
    try:
        return {"state": mok.do_import(), "password": mok.password()}
    except RuntimeError as e:
        raise Deny(str(e))


MAINT_CONF = f"{ROOT_STATE}/maint.json"


def op_maint_set(q):
    """Okno údržby pro automatický restart: zapnuto, dny (0 = pondělí … 6 = neděle), čas HH:MM."""
    days = q.get("days")
    need(isinstance(days, list) and days and all(isinstance(d, int) and 0 <= d <= 6 for d in days), "vyber aspoň jeden den")
    t = str(q.get("time", ""))
    need(re.match(r"^([01]\d|2[0-3]):[0-5]\d$", t), "čas ve tvaru HH:MM")
    conf = {"enabled": bool(q.get("enabled")), "days": sorted(set(days)), "time": t}
    with open(MAINT_CONF + ".tmp", "w") as f:
        json.dump(conf, f)
    os.chmod(MAINT_CONF + ".tmp", 0o644)
    os.replace(MAINT_CONF + ".tmp", MAINT_CONF)
    return {"ok": True, "maint": conf}


# ---------------------------------------------------------------- plán zapnutí a vypnutí (power.py)

POWER_PY = f"{APP}/power.py"


def power_py(*a, input=None, timeout=120):
    r = sh(["/usr/bin/python3", POWER_PY, *a], input=input, timeout=timeout)
    try:
        return json.loads(r["out"].strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise Deny("plán zapnutí a vypnutí: " + (r["err"] or r["out"]).strip()[-300:])


SPINDOWN_PY = "/opt/mininas/spindown.py"


def spindown_py(*a):
    r = sh(["/usr/bin/python3", SPINDOWN_PY, *a], timeout=300)
    try:
        return json.loads(r["out"].strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise Deny("uspávání disků: " + (r["err"] or r["out"]).strip()[-300:])


def op_spindown_info(q):
    """Uspávání pevných disků: nastavení + seznam mechanických disků (při fresh znovu zjistí a použije)."""
    if q.get("fresh"):                             # znovu zjistit disky – spící nebudit
        sh(["/usr/bin/python3", SPINDOWN_PY, "apply"], timeout=300)
    return dict(spindown_py("info"), rc=0)


def op_spindown_set(q):
    m = q.get("minutes")
    need(type(m) is int and m in (0, 10, 30, 60), "doba: nikdy, 10, 30 nebo 60 minut")
    res = spindown_py("set", str(m))
    need(res.get("ok"), res.get("error") or "nastavení se nepodařilo uložit")
    return dict(res, rc=0)


TRIM_PY = "/opt/mininas/trim.py"


def trim_py(*a, timeout=300):
    r = sh(["/usr/bin/python3", TRIM_PY, *a], timeout=timeout)
    try:
        return json.loads(r["out"].strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise Deny("TRIM: " + (r["err"] or r["out"]).strip()[-300:])


def op_trim_info(q):
    """TRIM pro SSD: nastavení, typy disků, pooly (při fresh znovu zjistí a použije)."""
    if q.get("fresh"):
        sh(["/usr/bin/python3", TRIM_PY, "apply"], timeout=300)
    return dict(trim_py("info"), rc=0)


def op_trim_set(q):
    m = q.get("mode")
    need(m in ("auto", "off"), "TRIM: zapnuto nebo vypnuto")
    res = trim_py("set", m)
    need(res.get("ok"), res.get("error") or "nastavení se nepodařilo uložit")
    return dict(res, rc=0)


def op_trim_run(q):
    p = q.get("pool")
    need(isinstance(p, str) and NAME_RE.match(p) and p in pools() and p not in ("rpool", "bpool"), "pool")
    res = trim_py("run", p)
    need(res.get("ok"), "; ".join(res.get("errors") or []) or "TRIM se nepodařilo spustit")
    return dict(res, rc=0)


def op_trim_usbtest(q):
    d = str(q.get("dev", ""))
    m = re.fullmatch(r"/dev/(sd[a-z]+)", d)
    need(m and base_disk(d) not in system_disks(), "disk")
    res = trim_py("usbtest", m.group(1), timeout=600)
    return dict(res, rc=0)


# „Najdi disk“: minutu čte disk po vteřinách (1 s čtení, 1 s pauza), aby LED ve skříni blikala jinak než ostatní.
# Jen čtení (O_DIRECT, mimo cache) – data ani pool to neohrozí.
LOCATE_SECS = 60
LOCATE_CODE = r"""
import mmap, os, sys, time
fd = os.open(sys.argv[1], os.O_RDONLY | os.O_DIRECT)
size, blk = os.lseek(fd, 0, 2), 1 << 20
buf, off, end = mmap.mmap(-1, blk), 0, time.time() + int(sys.argv[2])
while time.time() < end:
    t = time.time() + 1
    while time.time() < t:
        if off + blk > size:
            off = 0
        os.preadv(fd, [buf], off)
        off += blk
    time.sleep(1)
"""


def op_disk_locate(q):
    d = str(q.get("dev", ""))
    need(re.fullmatch(r"/dev/(sd[a-z]+|vd[a-z]+|nvme\d+n\d+)", d) and os.path.exists(d) and _st.S_ISBLK(os.stat(d).st_mode), "disk")
    unit = "archa-locate-" + d.rsplit("/", 1)[1]
    if unit_busy(unit):
        sh(["systemctl", "stop", unit + ".service"])
    if not q.get("on"):
        return {"rc": 0}
    return sh(["systemd-run", f"--unit={unit}", "--collect", "--quiet", "-p", "Nice=10", "-p", "IOSchedulingPriority=7",
               "/usr/bin/python3", "-c", LOCATE_CODE, d, str(LOCATE_SECS)])


# „Co zabírá místo“: rozbor složky (datasetu) na pozadí – space.py; web dostane jen jednu úroveň stromu
SPACE_PY, SPACE_DIR = APP + "/space.py", "/var/lib/archa-nas/space"
_SPACE_CACHE = {}


def space_unit(ds):
    return "archa-space-" + hashlib.sha1(ds.encode()).hexdigest()[:12]


def op_space_scan(q):
    ds = str(q.get("ds", ""))
    dss = datasets()
    need(ds in dss, "neznámá složka")
    need(mounted_dir(dss[ds]), "složka není připojená")
    unit = space_unit(ds)
    if unit_busy(unit):
        return {"rc": 0, "running": True}
    f = SPACE_DIR + "/" + ds.replace("/", "%") + ".json"
    try:
        mt0 = os.stat(f).st_mtime
    except OSError:
        mt0 = 0
    r = sh(["systemd-run", f"--unit={unit}", "--collect", "--quiet", "-p", "Nice=15", "-p", "IOSchedulingClass=idle",
            "/usr/bin/python3", SPACE_PY, "scan", ds])
    for _ in range(50):                                 # počkat, až space.py zapíše „běží“ – web hned potom čte stav
        try:
            if os.stat(f).st_mtime != mt0:
                break
        except OSError:
            pass
        time.sleep(0.1)
    return r


def op_space_view(q):
    ds, path = str(q.get("ds", "")), str(q.get("path", "")).strip("/")
    dss = datasets()
    need(ds in dss, "neznámá složka")
    need(".." not in path.split("/"), "cesta")
    f = SPACE_DIR + "/" + ds.replace("/", "%") + ".json"
    try:
        mt = os.stat(f).st_mtime
        c = _SPACE_CACHE.get(f)
        if not c or c[0] != mt:
            c = (mt, json.load(open(f)))
            _SPACE_CACHE.clear()
            _SPACE_CACHE[f] = c
        r = c[1]
    except (OSError, ValueError):
        return {"rc": 0, "state": "none"}
    running = bool(r.get("running")) and unit_busy(space_unit(ds))
    res = {"rc": 0, "state": "running" if running else "error" if r.get("error") else "done" if r.get("tree") else "none"}
    if running:
        res.update(files=r.get("files", 0), bytes=r.get("bytes", 0), started=r.get("started"), phase=r.get("phase", "scan"),
                   dup_todo=r.get("dup_todo", 0), dup_done=r.get("dup_done", 0))
        r = r.get("prev") or {}
    if r.get("error"):
        res["error"] = r["error"]
    tree = r.get("tree")
    if not tree:
        return res
    while path and path not in tree:                       # složka mezitím zmizela / je moc malá → nejbližší nadřazená
        path = path.rpartition("/")[0]
    n = tree.get(path) or {}
    base = r.get("mp", dss[ds]).rstrip("/")
    by_mp = {mp: name for name, mp in dss.items()}
    kids = []
    for k in n.get("k", []):
        if k.get("ds"):
            sub = by_mp.get(base + "/" + (path + "/" if path else "") + k["n"])
            kids.append({"n": k["n"], "ds": sub or ""})
        else:
            kids.append({"n": k["n"], "s": k["s"], "f": k["f"]})
    kids.sort(key=lambda k: -k.get("s", 0))
    own = n.get("s", 0) - sum(k.get("s", 0) for k in kids) - n.get("small", 0)
    res.update(time=r.get("time"), dur=r.get("dur"), total=r.get("total"), all_files=r.get("files"), path=path,
               node={"s": n.get("s", 0), "f": n.get("f", 0), "kids": kids, "small": n.get("small", 0), "own": max(0, own), "top": n.get("top", [])})
    if not path:
        res["top"] = [x if len(x) > 2 else x + [0, 0, ""] for x in r.get("top", [])[:60]]   # starší rozbor: jen [cesta, velikost]
        res.update(old=r.get("old"), types=r.get("types"), dups=r.get("dups"), atime=r.get("atime"),
                   fm=space_fm_base(ds, dss), free=space_free_info(ds, dss))
    return res


def space_fm_base(ds, dss):
    """Cesta složky (datasetu) ve Správci souborů: „Pool2/FOTKY“ – jen když leží pod kořenem poolu."""
    pool = ds.split("/")[0]
    if pool not in dss or not dss[pool].startswith("/") or not dss[ds].startswith("/"):
        return ""
    root, mp = os.path.realpath(dss[pool]), os.path.realpath(dss[ds])
    if mp != root and not mp.startswith(root + "/"):
        return ""
    return pool + ("/" + os.path.relpath(mp, root) if mp != root else "")


def space_free_info(ds, dss):
    """Kdy se místo po smazání opravdu uvolní: koš (dní) + nejdelší držení automatických snapshotů; ruční se nemažou."""
    pol = load_json("/etc/mininas/snapshots.json", {})
    pol = pol.get(ds) if isinstance(pol, dict) else None
    pol = pol if isinstance(pol, dict) else {}
    try:
        snap_days = max(int(pol.get("daily") or 0), -(-int(pol.get("hourly") or 0) // 24))
    except (TypeError, ValueError):
        snap_days = 0
    p = sh(["zfs", "list", "-H", "-o", "name", "-t", "snapshot", "-d", "1", ds], timeout=60)
    names = [x.split("@", 1)[1] for x in (p["out"] or "").split() if "@" in x]
    manual = sum(1 for n in names if not n.startswith(("hodinovy_", "denni_")))
    trash = os.path.realpath(dss[ds]) in fo_trash_ds() if dss.get(ds, "").startswith("/") else False
    return {"trash": trash, "trash_days": trash_days() if trash else 0, "snap_days": snap_days if names else 0,
            "snaps": len(names), "manual": manual}


def op_powerplan_info(q):
    """Nastavení plánu, co deska umí (budík RTC), příští vypnutí / zapnutí, výsledek zkoušky."""
    return dict(power_py("info"), rc=0)


def op_powerplan_set(q):
    """Uloží plán (power.py ho znovu ověří) → časovač vypnutí a budík zapnutí."""
    need(not unit_busy(UPDATE_UNIT), "právě běží aktualizace – počkej na její dokončení")
    res = power_py("set", input=json.dumps({"enabled": bool(q.get("enabled")), "rules": q.get("rules") or []}))
    need(res.get("ok"), res.get("error") or "plán se nepodařilo uložit")
    return {"rc": 0}


def op_powerplan_test(q):
    """Zkouška zapnutí: budík za 3 minuty a vypnutí NASu (stejné pojistky jako tlačítko ⏻)."""
    need(not kernel_blocked(), "žádné jádro nemá sestavený modul ZFS – po startu by se nepřipojily pooly")
    need(not unit_busy(UPDATE_UNIT), "právě běží aktualizace – počkej na její dokončení")
    need(not unit_busy(POWER_UNIT + ".timer"), "restart nebo vypnutí už je naplánované")
    res = power_py("test", timeout=600)
    need(res.get("ok"), res.get("error") or "zkoušku se nepodařilo spustit")
    return {"rc": 0, "alarm": res.get("alarm")}


# ---------------------------------------------------------------- virtuální stroje (stránka Aplikace)

VM_APPS = {"homeassistant": "Home Assistant"}
VM_PY = f"{APP}/vm.py"
VM_CONF = "/etc/archa-nas/vm"
BRIDGE = "br0"


def vm_py(*a, timeout=60):
    return sh(["/usr/bin/python3", VM_PY, *a], timeout=timeout)


def mem_total_mb():
    for line in open("/proc/meminfo"):
        if line.startswith("MemTotal:"):
            return int(line.split()[1]) // 1024
    return 0


def vm_usb(v):
    out = []
    for u in v or []:
        vid, pid = str(u.get("vid", "")).lower(), str(u.get("pid", "")).lower()
        need(re.match(r"^[0-9a-f]{4}$", vid) and re.match(r"^[0-9a-f]{4}$", pid), "neplatné USB zařízení")
        out.append({"vid": vid, "pid": pid, "name": re.sub(r"[^\w .,()+/-]", "", str(u.get("name", "")))[:80]})
    return out[:8]


def vm_res(q, c=None, name=""):
    ram, cpus = int(q.get("ram_mb") or 0), int(q.get("cpus") or 0)
    other = 0                                     # paměť ostatních virtuálních strojů (Home Assistant, prostředí pro aplikace)
    for f in os.listdir(VM_CONF) if os.path.isdir(VM_CONF) else []:
        if f.endswith(".json") and f[:-5] != name:
            other += int((load_json(f"{VM_CONF}/{f}", {}) or {}).get("ram_mb") or 0)
    need(1024 <= ram <= max(1024, mem_total_mb() - 1536 - other),
         "paměť VM: aspoň 1 GB a NAS si musí nechat aspoň 1,5 GB" + (f" (ostatní virtuální stroje mají {other / 1024:.1f} GB)" if other else ""))
    need(1 <= cpus <= (os.cpu_count() or 1), "počet jader mimo rozsah")
    return ram, cpus


def op_vm(q):
    n, cmd = str(q.get("name", "")), q.get("cmd")
    need(n in VM_APPS, "neznámá aplikace")
    conf, unit = f"{VM_CONF}/{n}.json", f"archa-vm@{n}.service"
    if cmd == "status":
        r = vm_py("status", n, timeout=40)
        need(r["rc"] == 0, (r["err"] or "stav virtuálního stroje").strip()[-300:])
        return {"rc": 0, "status": json.loads(r["out"])}
    if cmd == "install":
        need(not os.path.exists(conf), "aplikace už je nainstalovaná")
        need(not unit_busy(f"archa-vm-install-{n}"), "instalace už běží")
        need(os.path.exists("/dev/kvm"), "procesor nemá zapnutou virtualizaci (VT-x / AMD-V v BIOSu)")
        need(os.path.isdir(f"/sys/class/net/{BRIDGE}/bridge"), "nejdřív připrav síť (most)")
        pool = str(q.get("pool", ""))
        need(pool in pools(), "neznámý pool")
        ram, cpus = vm_res(q, name=n)
        disk = int(q.get("disk_gb") or 0)
        need(32 <= disk <= 2048, "disk 32–2048 GB")
        c = {"name": n, "title": VM_APPS[n], "pool": pool, "zvol": f"{pool}/vm-{n}", "ram_mb": ram, "cpus": cpus,
             "disk_gb": disk, "usb": vm_usb(q.get("usb")), "mac": "52:54:00:%02x:%02x:%02x" % tuple(os.urandom(3)),
             "autostart": bool(q.get("autostart", True)), "snapshots": True, "created": int(time.time())}
        os.makedirs(VM_CONF, exist_ok=True)
        with open(conf, "w") as f:
            json.dump(c, f, indent=1, ensure_ascii=False)
        os.chmod(conf, 0o644)
        st = f"{ROOT_STATE}/vm/{n}-install.json"
        os.makedirs(os.path.dirname(st), exist_ok=True)
        with open(st, "w") as f:
            json.dump({"step": 1, "pct": None, "msg": "Začínám…", "t": int(time.time())}, f)
        os.chmod(st, 0o644)
        return sh(["systemd-run", f"--unit=archa-vm-install-{n}", "--collect", "--quiet", "/usr/bin/python3", VM_PY, "install", n])
    need(os.path.exists(conf), "aplikace není nainstalovaná")
    if not load_json(conf, {}).get("installed"):
        need(cmd == "uninstall" and not unit_busy(f"archa-vm-install-{n}"),
             "instalace ještě běží – počkej, až doběhne")
    if cmd in ("start", "stop", "restart"):
        st = f"{ROOT_STATE}/vm/{n}-action.json"                # web podle toho ukazuje průběh
        with open(st, "w") as f:
            json.dump({"action": cmd, "t": int(time.time())}, f)
        os.chmod(st, 0o644)
        if cmd != "stop":           # po opakovaných pádech systemd další start na pár minut odmítá – ruční start z webu ho smí
            sh(["systemctl", "reset-failed", unit])
        return sh(["systemctl", "--no-block", cmd, unit])
    if cmd == "settings":
        c = load_json(conf, {})
        ram, cpus = vm_res(q, name=n)
        c.update(ram_mb=ram, cpus=cpus, usb=vm_usb(q.get("usb")), autostart=bool(q.get("autostart")), snapshots=bool(q.get("snapshots")))
        with open(conf + ".tmp", "w") as f:
            json.dump(c, f, indent=1, ensure_ascii=False)
        os.chmod(conf + ".tmp", 0o644)
        os.replace(conf + ".tmp", conf)
        sh(["systemctl", "enable" if c["autostart"] else "disable", unit])
        return {"rc": 0}
    if cmd == "snapshot":
        r = vm_py("snap", n, timeout=90)
        need(r["rc"] == 0, (r["err"] or "snapshot selhal").strip()[-300:])
        return {"rc": 0, "snap": r["out"].strip()}
    if cmd == "rollback":
        s = str(q.get("snap", ""))
        need(re.match(r"^[A-Za-z0-9_.:-]+$", s), "neplatný snapshot")
        need(not unit_busy(f"archa-vm-rollback-{n}"), "návrat ke snapshotu už běží")
        st = f"{ROOT_STATE}/vm/{n}-action.json"                # průběh hned (vm.py ho pak průběžně přepisuje)
        with open(st, "w") as f:
            json.dump({"action": "rollback", "t": int(time.time()), "phase": "stop", "pt": int(time.time())}, f)
        os.chmod(st, 0o644)
        return sh(["systemd-run", f"--unit=archa-vm-rollback-{n}", "--collect", "--quiet", "/usr/bin/python3", VM_PY, "rollback", n, s])
    if cmd == "snap_delete":
        s = str(q.get("snap", ""))
        need(re.match(r"^archa-vm-[A-Za-z0-9_.:-]+\Z", s), "tento snapshot smazat nejde")
        r = vm_py("snap-del", n, s, timeout=120)
        need(r["rc"] == 0, (r["err"] or "smazání selhalo").strip()[-300:])
        return {"rc": 0}
    if cmd == "snap_delete_auto":
        r = vm_py("snap-del-auto", n, timeout=300)
        need(r["rc"] == 0, (r["err"] or "smazání selhalo").strip()[-300:])
        return {"rc": 0}
    if cmd == "uninstall":
        r = vm_py("uninstall", n, "data" if q.get("data") else "keep", timeout=400)
        need(r["rc"] == 0, (r["err"] or "odinstalace selhala").strip()[-300:])
        return {"rc": 0}
    raise Deny("neznámý příkaz")


# ---------------------------------------------------------------- vlastní virtuální počítače z ISO (vm.py, kind „pc“)
PC_RE = re.compile(r"^pc-[a-z0-9][a-z0-9-]{0,26}\Z")
PC_PRESETS = ("linux", "windows", "pbs", "pfsense", "openwrt", "other")   # nové jen linux/windows; ostatní kvůli starším VM a obnově
ISO_DS = "ISO"                                     # knihovna ISO = dataset <pool>/ISO (sdílet v síti jde jako jinou složku)
ISO_UP = ".nahravani"                               # rozpracovaná nahrávání / stahování (skrytá složka v knihovně)
ISO_EXT = (".iso", ".img")
ISO_FETCH = f"{ROOT_STATE}/vm/iso-fetch.json"
ISO_MOVE = f"{ROOT_STATE}/vm/iso-move.json"         # přesun knihovny na jiný pool (isolib.py move, archa-iso-move)


def iso_dirs():
    """{pool: přípojný bod knihovny} – jen připojené datasety <pool>/ISO v datových poolech."""
    ds = datasets()
    return {p: ds[f"{p}/{ISO_DS}"] for p in pools() if mounted_dir(ds.get(f"{p}/{ISO_DS}"))}


def iso_setup(pool):
    """Založí knihovnu = dataset <pool>/ISO (obrazy se nekomprimují, velké bloky), zápis i přes sdílenou složku."""
    if f"{pool}/{ISO_DS}" not in datasets():
        r = sh(["zfs", "create", "-o", "compression=off", "-o", "recordsize=1M", f"{pool}/{ISO_DS}"])
        need(r["rc"] == 0, (r["err"] or "složku ISO se nepodařilo vytvořit").strip()[-300:])
    d = iso_dirs().get(pool)
    need(d, "složka ISO se nepřipojila")
    os.chown(d, pwd.getpwnam(SMB_USER).pw_uid, grp.getgrnam(SMB_GROUP).gr_gid)   # zápis přes sdílenou složku (force user nas)
    os.chmod(d, 0o2775)
    return d


def iso_ok(path):
    """Cesta k ISO z webu: obyčejný soubor přímo v knihovně některého poolu (žádné odkazy, podsložky, čárky)."""
    path = str(path or "")
    if not path:
        return ""
    d = os.path.dirname(path)
    need(d in iso_dirs().values() and os.path.basename(path).lower().endswith(ISO_EXT) and "," not in path
         and os.path.realpath(path) == path and os.path.isfile(path), "ISO v knihovně neexistuje")
    return path


def iso_name(name):
    name = re.sub(r"[^\w .()+-]", "_", os.path.basename(str(name or ""))).strip(" .")[:120]
    need(name and name.lower().endswith(ISO_EXT), "název musí končit .iso nebo .img")
    return name


def pc_conf(n):
    need(PC_RE.match(n), "neznámý virtuální počítač")
    c = load_json(f"{VM_CONF}/{n}.json", None)
    need(isinstance(c, dict) and c.get("kind") == "pc", "neznámý virtuální počítač")
    return c


def pc_save(n, c):
    conf = f"{VM_CONF}/{n}.json"
    with open(conf + ".tmp", "w") as f:
        json.dump(c, f, indent=1, ensure_ascii=False)
    os.chmod(conf + ".tmp", 0o644)
    os.replace(conf + ".tmp", conf)


def pc_hw(q):
    """Zařízení VM z webu – jen známé hodnoty (jdou do příkazu QEMU)."""
    v = {"net": str(q.get("net") or "bridge"), "nic": str(q.get("nic") or "virtio"), "disk_bus": str(q.get("disk_bus") or "virtio"),
         "firmware": str(q.get("firmware") or "uefi"), "tpm": bool(q.get("tpm"))}
    need(v["net"] in ("bridge", "nat", "none") and v["nic"] in ("virtio", "e1000e") and v["disk_bus"] in ("virtio", "sata")
         and v["firmware"] in ("uefi", "uefi-sb", "bios"), "neplatné nastavení zařízení")
    need(not v["tpm"] or v["firmware"] != "bios", "TPM jde jen s UEFI")
    if v["net"] == "bridge":
        need(os.path.isdir(f"/sys/class/net/{BRIDGE}/bridge"), "pro síť v domácí síti nejdřív připrav síť (most) na stránce Aplikace")
    return v


def pc_title(t):
    t = re.sub(r"[<>\r\n\"'`]", "", str(t or "")).strip()[:40]
    need(t, "zadej název virtuálního počítače")
    return t


def op_pc(q):
    cmd = q.get("cmd")
    if cmd == "titles":                          # jen názvy pro Přehled (z nastavení, bez dotazu na stav strojů)
        out = {}
        for f in os.listdir(VM_CONF) if os.path.isdir(VM_CONF) else []:
            if PC_RE.match(f[:-5]) and f.endswith(".json"):
                c = load_json(f"{VM_CONF}/{f}", {})
                out[f[:-5]] = str((c.get("title") if isinstance(c, dict) else "") or f[:-5])
        return {"rc": 0, "titles": out}
    if cmd == "list":
        out = []
        for f in sorted(os.listdir(VM_CONF)) if os.path.isdir(VM_CONF) else []:
            if PC_RE.match(f[:-5]) and f.endswith(".json"):
                r = vm_py("status", f[:-5], timeout=40)
                if r["rc"] == 0:
                    out.append(dict(json.loads(r["out"]), name=f[:-5]))
        used = 0                                  # paměť všech virtuálních strojů (web nastavení VM číst nesmí)
        for f in os.listdir(VM_CONF) if os.path.isdir(VM_CONF) else []:
            if f.endswith(".json"):
                used += int((load_json(f"{VM_CONF}/{f}", {}) or {}).get("ram_mb") or 0)
        total = mem_total_mb()
        return {"rc": 0, "vms": out, "mem": {"total_mb": total, "vms_mb": used, "reserve_mb": 1536, "free_mb": max(0, total - 1536 - used)}}
    if cmd == "create":
        need(os.path.exists("/dev/kvm"), "procesor nemá zapnutou virtualizaci (VT-x / AMD-V v BIOSu)")
        title = pc_title(q.get("title"))
        preset = str(q.get("preset") or "other")
        need(preset in PC_PRESETS, "neznámá předvolba")
        base = re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower())).strip("-")[:20] or "pc"
        n, i = f"pc-{base}", 2
        while os.path.exists(f"{VM_CONF}/{n}.json") or unit_busy(f"archa-vm-install-{n}"):
            n, i = f"pc-{base}-{i}", i + 1
        need(PC_RE.match(n), "neplatný název")
        pool = str(q.get("pool", ""))
        need(pool in pools(), "neznámý pool")
        zv = f"{pool}/vm-{n}"
        need(sh(["zfs", "list", "-H", "-o", "name", zv])["rc"] != 0, f"disk {zv} už v poolu je – smaž ho nebo zvol jiný název")
        disk = int(q.get("disk_gb") or 0)
        need(1 <= disk <= 16384, "disk 1–16384 GB")
        avail = int(sh(["zfs", "get", "-Hp", "-o", "value", "available", pool])["out"].strip() or 0)
        need(disk * 10 ** 9 <= avail, f"disk {disk} GB se do poolu nevejde (volné {avail / 1e9:.0f} GB)")
        ram, cpus = vm_res(q, name=n)
        c = {"name": n, "kind": "pc", "title": title, "preset": preset, "pool": pool, "zvol": zv, "ram_mb": ram, "cpus": cpus,
             "disk_gb": disk, "usb": vm_usb(q.get("usb")), "mac": "52:54:00:%02x:%02x:%02x" % tuple(os.urandom(3)),
             "autostart": bool(q.get("autostart")), "snapshots": bool(q.get("snapshots", True)), "created": int(time.time()),
             "iso": [iso_ok(x) for x in (list(q.get("iso") or []) + ["", ""])[:2]], **pc_hw(q)}
        img = iso_ok(q.get("disk_image"))         # hotový obraz disku (.img) se zkopíruje na disk VM
        if img:
            need(img.lower().endswith(".img"), "obraz disku musí být soubor .img")
            c["disk_image"] = img
            c["disk_gb"] = max(disk, -(-os.path.getsize(img) // 10 ** 9))
        os.makedirs(VM_CONF, exist_ok=True)
        pc_save(n, c)
        st = f"{ROOT_STATE}/vm/{n}-install.json"
        os.makedirs(os.path.dirname(st), exist_ok=True)
        with open(st, "w") as f:
            json.dump({"step": 1, "pct": None, "msg": "Začínám…", "t": int(time.time())}, f)
        os.chmod(st, 0o644)
        r = sh(["systemd-run", f"--unit=archa-vm-install-{n}", "--collect", "--quiet", "/usr/bin/python3", VM_PY, "install", n])
        need(r["rc"] == 0, (r["err"] or "spuštění vytvoření selhalo").strip()[-300:])
        return {"rc": 0, "name": n}
    n = str(q.get("name", ""))
    c = pc_conf(n)
    unit = f"archa-vm@{n}.service"
    if not c.get("installed"):
        need(cmd in ("status", "uninstall") and not unit_busy(f"archa-vm-install-{n}"), "virtuální počítač se ještě vytváří – počkej")
    if cmd == "status":
        r = vm_py("status", n, timeout=40)
        need(r["rc"] == 0, (r["err"] or "stav virtuálního počítače").strip()[-300:])
        return {"rc": 0, "status": json.loads(r["out"])}
    if cmd in ("start", "stop", "restart"):
        st = f"{ROOT_STATE}/vm/{n}-action.json"
        with open(st, "w") as f:
            json.dump({"action": cmd, "t": int(time.time())}, f)
        os.chmod(st, 0o644)
        if cmd != "stop":
            need(str(c["zvol"]).split("/")[0] in pools(), "pool s diskem virtuálního počítače není připojený")
            sh(["systemctl", "reset-failed", unit])
        return sh(["systemctl", "--no-block", cmd, unit])
    if cmd == "poweroff":
        r = vm_py("poweroff", n, timeout=30)
        return {"rc": 0}
    if cmd == "media":
        slot = int(q.get("slot") or 0)
        need(slot in (0, 1), "neplatná mechanika")
        r = vm_py("media", n, str(slot), iso_ok(q.get("path")), timeout=40)
        need(r["rc"] == 0, (r["err"] or "výměna ISO selhala").strip()[-300:])
        return {"rc": 0}
    if cmd == "settings":
        ram, cpus = vm_res(q, name=n)
        hw = pc_hw(dict(c, **{k: q[k] for k in ("net", "nic", "disk_bus", "tpm") if k in q}))
        need(hw["firmware"] == c.get("firmware"), "firmware po vytvoření měnit nejde")
        if hw["tpm"] and not c.get("tpm"):
            os.makedirs(f"{ROOT_STATE}/vm/{n}-tpm", mode=0o700, exist_ok=True)
        disk = int(q.get("disk_gb") or c["disk_gb"])
        need(disk >= int(c["disk_gb"]), "disk jde jen zvětšit (zmenšení by poškodilo data ve VM)")
        if disk > int(c["disk_gb"]):
            avail = int(sh(["zfs", "get", "-Hp", "-o", "value", "available", c["pool"]])["out"].strip() or 0)
            need((disk - int(c["disk_gb"])) * 10 ** 9 <= avail, "o tolik se disk do poolu nevejde")
            size = disk * 10 ** 9
            r = sh(["zfs", "set", f"volsize={-(-size // 16384) * 16384}", c["zvol"]])
            need(r["rc"] == 0, (r["err"] or "zvětšení disku selhalo").strip()[-300:])
        c.update(title=pc_title(q.get("title") or c["title"]), ram_mb=ram, cpus=cpus, usb=vm_usb(q.get("usb")),
                 autostart=bool(q.get("autostart")), snapshots=bool(q.get("snapshots")), disk_gb=disk, **hw)
        pc_save(n, c)
        sh(["systemctl", "enable" if c["autostart"] else "disable", unit])
        return {"rc": 0}
    if cmd == "snapshot":
        r = vm_py("snap", n, timeout=90)
        need(r["rc"] == 0, (r["err"] or "snapshot selhal").strip()[-300:])
        return {"rc": 0, "snap": r["out"].strip()}
    if cmd == "rollback":
        s_ = str(q.get("snap", ""))
        need(re.match(r"^[A-Za-z0-9_.:-]+$", s_), "neplatný snapshot")
        need(not unit_busy(f"archa-vm-rollback-{n}"), "návrat ke snapshotu už běží")
        st = f"{ROOT_STATE}/vm/{n}-action.json"
        with open(st, "w") as f:
            json.dump({"action": "rollback", "t": int(time.time()), "phase": "stop", "pt": int(time.time())}, f)
        os.chmod(st, 0o644)
        return sh(["systemd-run", f"--unit=archa-vm-rollback-{n}", "--collect", "--quiet", "/usr/bin/python3", VM_PY, "rollback", n, s_])
    if cmd == "snap_delete":
        s_ = str(q.get("snap", ""))
        need(re.match(r"^archa-vm-[A-Za-z0-9_.:-]+\Z", s_), "tento snapshot smazat nejde")
        r = vm_py("snap-del", n, s_, timeout=120)
        need(r["rc"] == 0, (r["err"] or "smazání selhalo").strip()[-300:])
        return {"rc": 0}
    if cmd == "uninstall":
        r = vm_py("uninstall", n, "data" if q.get("data") else "keep", timeout=400)
        need(r["rc"] == 0, (r["err"] or "odebrání selhalo").strip()[-300:])
        return {"rc": 0}
    raise Deny("neznámý příkaz")


def op_iso(q):
    """Knihovna ISO: seznam, smazání, nahrání z prohlížeče (web píše do skryté složky, kterou mu pomocník založí)
    a stažení z odkazu (isolib.py na pozadí)."""
    cmd = q.get("cmd")
    dirs = iso_dirs()
    if cmd == "list":
        used = {}
        for f in os.listdir(VM_CONF) if os.path.isdir(VM_CONF) else []:
            c = load_json(f"{VM_CONF}/{f}", {}) if f.endswith(".json") else {}
            for x in (c.get("iso") or []) if isinstance(c, dict) and c.get("kind") == "pc" else []:
                if x:
                    used.setdefault(x, []).append(c.get("title", f[:-5]))
        items = []
        for pool, d in dirs.items():
            for e in os.scandir(d):
                if e.is_file(follow_symlinks=False) and e.name.lower().endswith(ISO_EXT):
                    st = e.stat(follow_symlinks=False)
                    items.append({"pool": pool, "name": e.name, "path": e.path, "size": st.st_size, "mtime": int(st.st_mtime),
                                  "used_by": used.get(e.path, [])})
        return {"rc": 0, "dirs": dirs, "items": sorted(items, key=lambda x: x["name"].lower()),
                "fetch": load_json(ISO_FETCH, None), "fetching": unit_busy("archa-iso-fetch"),
                "move": load_json(ISO_MOVE, None), "moving": unit_busy("archa-iso-move"),
                "shares": {p: x.get("name") for x in (load_json(SHARES, []) or []) if isinstance(x, dict) and x.get("smb")
                           for p in dirs if x.get("dataset") == f"{p}/{ISO_DS}"}}
    if cmd == "delete":
        need(not unit_busy("archa-iso-move"), "knihovna se právě přesouvá na jiný pool – počkej, až přesun doběhne")
        path = iso_ok(q.get("path"))
        for f in os.listdir(VM_CONF) if os.path.isdir(VM_CONF) else []:
            c = load_json(f"{VM_CONF}/{f}", {}) if f.endswith(".json") else {}
            need(path not in ((c.get("iso") or []) if isinstance(c, dict) else []),
                 f"ISO je vložené ve virtuálním počítači {c.get('title', f[:-5])} – nejdřív ho vysuň")
        os.remove(path)
        return {"rc": 0}
    pool = str(q.get("pool", ""))
    if cmd == "setup":
        need(not dirs or pool in dirs, "knihovna ISO už je na jiném poolu – přesuň ji tlačítkem Změnit pool")
        iso_setup(pool)
        return {"rc": 0}
    if cmd == "move":                             # celá knihovna na jiný pool (kopie → ověření → přepojení VM → smazání staré)
        need(pool in pools(), "neznámý pool")
        src = [p for p in dirs if p != pool]
        need(src, "knihovna už na tomto poolu je")
        need(not unit_busy("archa-iso-move"), "knihovna se už přesouvá")
        need(not unit_busy("archa-iso-fetch"), "právě se stahuje ISO – počkej, až doběhne, nebo ho zruš")
        for p in src:
            up = os.path.join(dirs[p], ISO_UP)
            if os.path.isdir(up):
                need(not any(f.endswith(".part") and time.time() - os.lstat(os.path.join(up, f)).st_mtime < 3600
                             for f in os.listdir(up)), "právě se nahrává ISO – počkej, až doběhne, nebo ho zruš")
        for f in os.listdir(VM_CONF) if os.path.isdir(VM_CONF) else []:
            c = load_json(f"{VM_CONF}/{f}", {}) if f.endswith(".json") else {}
            vs = unit_state(f"archa-vm@{f[:-5]}.service") if isinstance(c, dict) and c.get("kind") == "pc" else ""
            if vs in ("active", "activating", "deactivating", "reloading"):     # i vypínající se – QEMU má ISO ještě otevřené
                need(not any(x and os.path.dirname(x) in [dirs[p] for p in src] for x in (c.get("iso") or [])),
                     f"virtuální počítač {c.get('title', f[:-5])} běží s ISO z knihovny – vysuň ho, nebo počítač vypni"
                     + (" (právě se vypíná – zkus to za chvíli)" if vs == "deactivating" else ""))
        total = 0
        for p in src:
            for dp, dn, fs in os.walk(dirs[p]):
                dn[:] = [d for d in dn if d != ISO_UP]
                total += sum(os.lstat(os.path.join(dp, x)).st_size for x in fs if not os.path.islink(os.path.join(dp, x)))
        iso_setup(pool)
        st = os.statvfs(iso_dirs()[pool])
        need(st.f_bavail * st.f_frsize > total + (1 << 30), f"na poolu {pool} není dost místa ({total / 1e9:.1f} GB + 1 GB rezerva)")
        with open(ISO_MOVE, "w") as f:
            json.dump({"to": pool, "from": src, "done": 0, "total": total, "t": int(time.time()), "state": "start"}, f)
        os.chmod(ISO_MOVE, 0o644)
        return sh(["systemd-run", "--unit=archa-iso-move", "--collect", "--quiet", "-p", "Nice=10", "-p", "IOSchedulingClass=idle",
                   "/usr/bin/python3", f"{APP}/isolib.py", "move", pool, *src])
    need(pool in dirs, "na tomto poolu není knihovna ISO")
    if cmd in ("upload_begin", "fetch"):
        need(not unit_busy("archa-iso-move"), "knihovna se právě přesouvá na jiný pool – počkej, až přesun doběhne")
    up = os.path.join(dirs[pool], ISO_UP)
    # nahrání z prohlížeče: web pooly zapisovat nesmí (sandbox), díly souboru (do 8 MB, base64) zapisuje pomocník
    # do skryté složky knihovny; hotový soubor se ověří a přesune (upload_finish)
    if cmd in ("upload_begin", "upload_chunk", "upload_cancel", "upload_finish"):
        if not os.path.isdir(up) or os.path.islink(up):
            if os.path.lexists(up):
                os.remove(up)
            os.mkdir(up, 0o700)
        os.chown(up, 0, 0)
        os.chmod(up, 0o700)
    if cmd == "upload_begin":
        size = int(q.get("size") or 0)
        need(0 < size <= 64 << 30, "soubor je prázdný nebo větší než 64 GB")
        iso_name(q.get("name"))
        for f in os.listdir(up):                  # zapomenutá nahrávání (zavřený prohlížeč) – po dni pryč
            p = os.path.join(up, f)
            if f.endswith(".part") and time.time() - os.lstat(p).st_mtime > 24 * 3600:
                os.remove(p)
        st = os.statvfs(up)
        need(st.f_bavail * st.f_frsize > size + (1 << 30), "na poolu není dost místa pro tento soubor")
        tok = secrets.token_hex(16)
        os.close(os.open(os.path.join(up, tok + ".part"), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        return {"rc": 0, "token": tok}
    if cmd in ("upload_chunk", "upload_cancel"):
        tok = str(q.get("token", ""))
        need(re.match(r"^[0-9a-f]{32}\Z", tok), "neplatné nahrávání")
        p = os.path.join(up, tok + ".part")
        if cmd == "upload_cancel":
            if os.path.isfile(p) and not os.path.islink(p):
                os.remove(p)
            return {"rc": 0}
        need(os.path.isfile(p) and not os.path.islink(p), "nahrávání vypršelo – začni znovu")
        have = os.path.getsize(p)
        if int(q.get("offset", -1)) != have:      # díl už dorazil / chybí předchozí – prohlížeč pokračuje odsud
            return {"rc": 0, "offset": have, "retry": True}
        data = base64.b64decode(str(q.get("data", "")), validate=True)
        need(0 < len(data) <= 8 << 20 and have + len(data) <= 64 << 30, "díl souboru je moc velký")
        fd = os.open(p, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW)
        try:
            os.write(fd, data)
        finally:
            os.close(fd)
        return {"rc": 0, "offset": have + len(data)}
    if cmd == "upload_finish":                    # hotový soubor z rozpracovaných → do knihovny (ověřený obraz CD/disku)
        tok = str(q.get("token", ""))
        need(re.match(r"^[0-9a-f]{32}\Z", tok), "neplatné nahrávání")
        src, dst = os.path.join(up, tok + ".part"), os.path.join(dirs[pool], iso_name(q.get("name")))
        need(os.path.isfile(src) and not os.path.islink(src), "nahraný soubor chybí")
        need(not os.path.lexists(dst), "ISO s tímto názvem už v knihovně je")
        iso_check(src)
        os.chown(src, pwd.getpwnam(SMB_USER).pw_uid, grp.getgrnam(SMB_GROUP).gr_gid)
        os.chmod(src, 0o664)
        os.rename(src, dst)
        return {"rc": 0, "path": dst}
    if cmd == "fetch":
        need(not unit_busy("archa-iso-fetch"), "už se jedno ISO stahuje – počkej, až doběhne")
        url = str(q.get("url", "")).strip()
        need(re.match(r"^https?://[A-Za-z0-9.-]+(:\d+)?/[^\s\"'<>]*\Z", url) and len(url) < 2000, "neplatný odkaz (http/https)")
        sha = str(q.get("sha256", "")).strip().lower()
        need(not sha or re.match(r"^[0-9a-f]{64}\Z", sha), "SHA256 má 64 znaků 0–9 a–f")
        raw = urllib.parse.unquote(url.split("?")[0].rsplit("/", 1)[-1])
        raw = raw[:-3] if raw.lower().endswith(".gz") else raw                # .iso.gz / .img.gz se při stažení rozbalí
        name = iso_name(re.sub(r"\.gz\Z", "", str(q.get("name") or ""), flags=re.I) or raw)
        need(not os.path.lexists(os.path.join(dirs[pool], name)), "ISO s tímto názvem už v knihovně je")
        with open(ISO_FETCH, "w") as f:
            json.dump({"name": name, "pool": pool, "done": 0, "total": 0, "t": int(time.time()), "state": "start"}, f)
        os.chmod(ISO_FETCH, 0o644)
        return sh(["systemd-run", "--unit=archa-iso-fetch", "--collect", "--quiet", "-p", "Nice=10", "/usr/bin/python3",
                   f"{APP}/isolib.py", "fetch", url, os.path.join(dirs[pool], name), sha])
    if cmd == "fetch_cancel":
        sh(["systemctl", "stop", "archa-iso-fetch"])
        return {"rc": 0}
    raise Deny("neznámý příkaz")


def iso_check(path):
    """Obraz CD (ISO 9660 / UDF) nebo disku (MBR/GPT podpis) – ne libovolný soubor."""
    with open(path, "rb") as f:
        head = f.read(65536)
        f.seek(32769)
        cd = f.read(5)
        f.seek(0x9001)
        cd2 = f.read(5)
    need(cd in (b"CD001", b"BEA01", b"NSR02", b"NSR03") or cd2 in (b"CD001", b"BEA01", b"NSR02") or head[510:512] == b"\x55\xaa"
         or head[512:520] == b"EFI PART", "soubor není obraz CD/DVD (ISO) ani disku")


# ---------------------------------------------------------------- aplikace z katalogu (Immich, Syncthing) – aplikace.py
APLIKACE_PY = f"{APP}/aplikace.py"
APP_CATALOG = {"immich": ("Immich", 3072), "syncthing": ("Syncthing", 256)}
APP_ENV = "aplikace"


def op_app(q):
    """Instalace / ovládání aplikací v prostředí s Dockerem (VM „aplikace“). Dlouhé akce běží na pozadí
    (archa-app-<aplikace>.service) a průběh píšou do /var/lib/archa-nas/vm/app-<aplikace>-install.json."""
    cmd, app = q.get("cmd"), str(q.get("app", ""))
    if cmd == "status":
        cache = f"{ROOT_STATE}/vm/apps-latest.json"
        try:
            old = time.time() - os.path.getmtime(cache) > 12 * 3600
        except OSError:
            old = True
        if old and not unit_busy("archa-app-latest"):            # nové verze aplikací (GitHub) – nejvýš 2× denně
            sh(["systemd-run", "--unit=archa-app-latest", "--collect", "--quiet", "/usr/bin/python3", APLIKACE_PY, "check-latest"])
        r = sh(["/usr/bin/python3", APLIKACE_PY, "status"], timeout=60)
        need(r["rc"] == 0, (r["err"] or "stav aplikací").strip()[-300:])
        return {"rc": 0, "status": json.loads(r["out"])}
    need(app in APP_CATALOG, "neznámá aplikace")
    u = f"archa-app-{app}"
    need(not unit_busy(u), "u této aplikace už něco probíhá – počkej, až doběhne")
    if cmd in ("install", "update", "remove"):    # aplikace sdílejí jedno prostředí – instalace / odebrání nesmí běžet souběžně
        other = next((APP_CATALOG[a][0] for a in APP_CATALOG if a != app and unit_busy(f"archa-app-{a}")), None)
        need(not other, f"právě se instaluje nebo mění {other} – počkej, až doběhne")
    env = load_json(f"{VM_CONF}/{APP_ENV}.json", {}) or {}
    installed = app in (env.get("apps") or {})
    if cmd == "install":
        need(not installed, "aplikace už je nainstalovaná")
        need(os.path.exists("/dev/kvm"), "procesor nemá zapnutou virtualizaci (VT-x / AMD-V v BIOSu)")
        need(os.path.isdir(f"/sys/class/net/{BRIDGE}/bridge"), "nejdřív připrav síť (most)")
        dss = datasets()
        folders = []
        for f in q.get("folders") or []:
            ds, role = str(f.get("dataset", "")), str(f.get("role", ""))
            need(role in ("upload", "library", "sync"), "neplatná role složky")
            need(re.match(r"^[A-Za-z0-9_.:-]+(/[A-Za-z0-9 _.:+-]+)+$", ds) and data_ds(ds), "neplatná složka")
            create = bool(f.get("create"))
            need(ds in dss or (create and role == "upload" and ds.count("/") == 1), f"složka {ds} neexistuje")
            folders.append({"dataset": ds, "role": role, "ro": role == "library", **({"create": True} if create and ds not in dss else {})})
        need(len(folders) <= 12 and len({x["dataset"] for x in folders}) == len(folders), "složka je vybraná dvakrát")
        if app == "immich":
            need(sum(x["role"] == "upload" for x in folders) == 1, "vyber složku, kam Immich ukládá fotky")
        if app == "syncthing":
            need(folders and all(x["role"] == "sync" for x in folders), "vyber aspoň jednu složku k synchronizaci")
        pool = str(q.get("pool", "")) or env.get("pool", "")
        if not env.get("installed"):
            need(pool in pools(), "vyber pool pro prostředí aplikací")
        other = sum((load_json(f"{VM_CONF}/{f}", {}) or {}).get("ram_mb", 0) for f in (os.listdir(VM_CONF) if os.path.isdir(VM_CONF) else [])
                    if f.endswith(".json") and f[:-5] != APP_ENV)     # Home Assistant a vlastní virtuální počítače
        need_ram = 1024 + sum(APP_CATALOG[a][1] for a in (env.get("apps") or {}) if a in APP_CATALOG) + APP_CATALOG[app][1]
        free = mem_total_mb() - 1536 - other
        need(need_ram <= free, f"{APP_CATALOG[app][0]} se do paměti nevejde – prostředí by potřebovalo {need_ram / 1024:.1f} GB, volné je {max(0, free) / 1024:.1f} GB (NAS si nechá 1,5 GB, Home Assistant má svou)")
        st = f"{ROOT_STATE}/vm/app-{app}-req.json"
        os.makedirs(os.path.dirname(st), exist_ok=True)
        with open(st, "w") as fh:
            json.dump({"pool": pool, "folders": folders}, fh)
        os.chmod(st, 0o600)
        with open(f"{ROOT_STATE}/vm/app-{app}-install.json", "w") as fh:
            json.dump({"step": 1, "pct": None, "msg": "Začínám…", "t": int(time.time()), **({"steps": None} if env.get("installed") else {})}, fh)
        os.chmod(f"{ROOT_STATE}/vm/app-{app}-install.json", 0o644)
        return sh(["systemd-run", f"--unit={u}", "--collect", "--quiet", "/usr/bin/python3", APLIKACE_PY, "install", app])
    need(installed, "aplikace není nainstalovaná")
    if cmd == "update":
        with open(f"{ROOT_STATE}/vm/app-{app}-install.json", "w") as fh:
            json.dump({"step": 1, "pct": None, "msg": "Začínám…", "t": int(time.time()), "mode": "update",
                       "steps": ["Snapshot prostředí", "Stažení nové verze", "Spuštění", "Hotovo"]}, fh)
        return sh(["systemd-run", f"--unit={u}", "--collect", "--quiet", "/usr/bin/python3", APLIKACE_PY, "update", app])
    if cmd in ("start", "stop", "restart"):
        r = sh(["/usr/bin/python3", APLIKACE_PY, cmd, app], timeout=330)
        need(r["rc"] == 0, (r["err"] or "akce selhala").strip()[-300:])
        return {"rc": 0}
    if cmd == "remove":
        return sh(["systemd-run", f"--unit={u}", "--collect", "--quiet", "/usr/bin/python3", APLIKACE_PY, "remove", app,
                   "data" if q.get("data") else "keep"])
    raise Deny("neznámý příkaz")


def op_app_env(q):
    """Prostředí pro aplikace: start / restart / odebrání celého prostředí (jen když v něm nic není)."""
    cmd = q.get("cmd")
    conf = f"{VM_CONF}/{APP_ENV}.json"
    need(os.path.exists(conf), "prostředí pro aplikace není nainstalované")
    env = load_json(conf, {}) or {}
    unit = f"archa-vm@{APP_ENV}.service"
    if cmd in ("start", "restart", "stop"):
        if cmd != "stop":
            sh(["systemctl", "reset-failed", unit])
        return sh(["systemctl", "--no-block", cmd, unit])
    if cmd == "remove":
        need(not env.get("apps"), "nejdřív odinstaluj aplikace")
        need(not any(unit_busy(f"archa-app-{a}") for a in APP_CATALOG), "u aplikace ještě něco probíhá")
        r = vm_py("uninstall", APP_ENV, "data", timeout=400)
        need(r["rc"] == 0, (r["err"] or "odebrání selhalo").strip()[-300:])
        return {"rc": 0}
    raise Deny("neznámý příkaz")


def op_vm_backup(q):
    """Nastavení virtuálních strojů do zálohy nastavení (web soubory s UEFI pamětí číst nesmí)."""
    out = {}
    pcs = [f[:-5] for f in os.listdir(VM_CONF) if f.endswith(".json") and PC_RE.match(f[:-5])] if os.path.isdir(VM_CONF) else []
    for n in (*VM_APPS, APP_ENV, *sorted(pcs)):   # i prostředí pro aplikace a vlastní virtuální počítače – disky jsou v poolu
        conf = f"{VM_CONF}/{n}.json"
        c = load_json(conf, None)
        if isinstance(c, dict) and c.get("installed"):
            vars_ = f"{ROOT_STATE}/vm/{n}_VARS.fd"
            out[n] = {"conf": c, "vars": base64.b64encode(open(vars_, "rb").read()).decode() if os.path.exists(vars_) else ""}
            tpm = f"{ROOT_STATE}/vm/{n}-tpm"          # stav TPM (Windows: aktivace, BitLocker, Windows Hello) – malé soubory
            if c.get("kind") == "pc" and os.path.isdir(tpm):
                out[n]["tpm"] = {f: base64.b64encode(open(os.path.join(tpm, f), "rb").read()).decode() for f in os.listdir(tpm)
                                 if re.match(r"^[\w.-]{1,64}\Z", f) and os.path.isfile(os.path.join(tpm, f)) and os.path.getsize(os.path.join(tpm, f)) < 1 << 20}
    return {"rc": 0, "vms": out}


def pc_restore(n, c, vars_b64, tpm):
    """Vlastní virtuální počítač ze zálohy nastavení: disk <pool>/vm-<název> musí být v naimportovaném poolu.
    Do příkazu QEMU jen ověřené hodnoty (záloha může být poškozená / podvržená)."""
    zv = str(c.get("zvol", ""))
    need(re.match(rf"^{NAME}/vm-{re.escape(n)}\Z", zv) and zv.split("/")[0] in pools(), "pool s diskem virtuálního počítače není připojený – nejdřív ho naimportuj")
    need(sh(["zfs", "list", "-H", "-o", "type", zv])["out"].strip() == "volume", f"disk {zv} v poolu chybí")
    need(not os.path.exists(f"{VM_CONF}/{n}.json"), "virtuální počítač už na NASu je")
    need(re.match(r"^52:54:00(:[0-9a-f]{2}){3}\Z", str(c.get("mac", ""))), "neplatná MAC")
    hw = {"net": str(c.get("net") or "bridge"), "nic": str(c.get("nic") or "virtio"), "disk_bus": str(c.get("disk_bus") or "virtio"),
          "firmware": str(c.get("firmware") or "uefi"), "tpm": bool(c.get("tpm"))}
    need(hw["net"] in ("bridge", "nat", "none") and hw["nic"] in ("virtio", "e1000e") and hw["disk_bus"] in ("virtio", "sata")
         and hw["firmware"] in ("uefi", "uefi-sb", "bios"), "neplatné nastavení zařízení v záloze")
    isos = []
    for x in (list(c.get("iso") or []) + ["", ""])[:2]:   # ISO z knihovny, jen pokud na novém NASu je
        try:
            isos.append(iso_ok(x))
        except Deny:
            isos.append("")
    try:
        ram, cpus = vm_res({"ram_mb": int(c.get("ram_mb") or 2048), "cpus": int(c.get("cpus") or 2)}, name=n)
        disk = int(c.get("disk_gb") or 32)
    except (TypeError, ValueError):
        raise Deny("neplatné nastavení virtuálního počítače v záloze")
    out = {"name": n, "kind": "pc", "title": pc_title(c.get("title") or n), "preset": c.get("preset") if c.get("preset") in PC_PRESETS else "other",
           "pool": zv.split("/")[0], "zvol": zv, "ram_mb": ram, "cpus": cpus, "disk_gb": disk, "usb": [], "mac": c["mac"],
           "autostart": bool(c.get("autostart")), "snapshots": bool(c.get("snapshots", True)), "iso": isos,
           "created": int(c.get("created") or time.time()), "installed": int(c.get("installed") or time.time()), **hw}
    os.makedirs(VM_CONF, exist_ok=True)
    pc_save(n, out)
    os.makedirs(f"{ROOT_STATE}/vm", exist_ok=True)
    if vars_b64:
        with open(f"{ROOT_STATE}/vm/{n}_VARS.fd", "wb") as f:
            f.write(base64.b64decode(vars_b64))
    if hw["tpm"] and isinstance(tpm, dict):
        d = f"{ROOT_STATE}/vm/{n}-tpm"
        os.makedirs(d, mode=0o700, exist_ok=True)
        for fn, b in tpm.items():
            if re.match(r"^[\w.-]{1,64}\Z", str(fn)) and not fn.startswith("."):
                with open(os.path.join(d, fn), "wb") as f:
                    f.write(base64.b64decode(str(b)))
    return sh(["systemd-run", f"--unit=archa-vm-restore-{n}", "--collect", "--quiet", "/usr/bin/python3", VM_PY, "restore", n])


def app_env_restore(c, vars_b64):
    """Prostředí pro aplikace ze zálohy nastavení: disk <pool>/vm-aplikace musí být v naimportovaném poolu.
    Aplikace a jejich složky jen z katalogu a z datových poolů; hesla aplikací (databáze Immiche, web Syncthingu) se vrátí s nimi."""
    zv = str(c.get("zvol", ""))
    need(re.match(rf"^{NAME}/vm-{APP_ENV}$", zv) and zv.split("/")[0] in pools(), "pool s diskem aplikací není připojený – nejdřív ho naimportuj")
    need(sh(["zfs", "list", "-H", "-o", "type", zv])["out"].strip() == "volume", f"disk {zv} v poolu chybí")
    need(not os.path.exists(f"{VM_CONF}/{APP_ENV}.json"), "prostředí pro aplikace už je nainstalované")
    need(re.match(r"^52:54:00(:[0-9a-f]{2}){3}\Z", str(c.get("mac", ""))), "neplatná MAC")
    apps = {}
    for a, v in (c.get("apps") or {}).items():
        if a not in APP_CATALOG or not isinstance(v, dict) or v.get("installing"):
            continue
        fl = [{"dataset": str(f.get("dataset", "")), "role": str(f.get("role", "")), "ro": bool(f.get("ro"))}
              for f in v.get("folders") or [] if isinstance(f, dict) and data_ds(f.get("dataset", "")) and f.get("role") in ("upload", "library", "sync")]
        apps[a] = {"version": re.sub(r"[^\w.+-]", "", str(v.get("version", "")))[:40], "folders": fl, "installed": int(v.get("installed") or time.time()),
                   **{k: re.sub(r"[^\w-]", "", str(v[k]))[:80] for k in ("db_password", "gui_password") if v.get(k)}}
    shares = []
    for x in c.get("shares") or []:
        ds = str(x.get("dataset", "")) if isinstance(x, dict) else ""
        if data_ds(ds) and re.match(r"^nas[0-9a-f]{10}\Z", str(x.get("tag", ""))):
            shares.append({"dataset": ds, "tag": x["tag"], "ro": bool(x.get("ro"))})
    try:
        ram, cpus = vm_res({"ram_mb": int(c.get("ram_mb") or 1024), "cpus": int(c.get("cpus") or 2)})
    except (TypeError, ValueError):
        raise Deny("neplatné nastavení prostředí v záloze")
    out = {"name": APP_ENV, "title": "Prostředí pro aplikace", "kind": "docker", "pool": zv.split("/")[0], "zvol": zv, "ram_mb": ram,
           "cpus": cpus, "disk_gb": int(c.get("disk_gb") or 64), "usb": [], "mac": c["mac"], "autostart": True, "snapshots": True,
           "created": int(c.get("created") or time.time()), "installed": int(c.get("installed") or time.time()), "apps": apps, "shares": shares}
    os.makedirs(VM_CONF, exist_ok=True)
    with open(f"{VM_CONF}/{APP_ENV}.json", "w") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    os.chmod(f"{VM_CONF}/{APP_ENV}.json", 0o600)            # hesla aplikací
    os.makedirs(f"{ROOT_STATE}/vm", exist_ok=True)
    if vars_b64:
        with open(f"{ROOT_STATE}/vm/{APP_ENV}_VARS.fd", "wb") as f:
            f.write(base64.b64decode(vars_b64))
    return sh(["systemd-run", f"--unit=archa-vm-restore-{APP_ENV}", "--collect", "--quiet", "/usr/bin/python3", VM_PY, "restore", APP_ENV])


def op_vm_restore(q):
    """Obnova VM ze zálohy nastavení: disk (zvol) musí být v naimportovaném poolu; nastavení a UEFI paměť zapsat,
    virtualizaci doinstalovat a VM spustit na pozadí (vm.py restore)."""
    n = str(q.get("name", ""))
    need(n in VM_APPS or n == APP_ENV or PC_RE.match(n), "neznámá aplikace")
    c = q.get("conf")
    need(isinstance(c, dict), "chybí nastavení")
    if PC_RE.match(n):
        return pc_restore(n, c, q.get("vars"), q.get("tpm"))
    if n == APP_ENV:
        return app_env_restore(c, q.get("vars"))
    zv = str(c.get("zvol", ""))
    need(re.match(rf"^{NAME}/vm-{re.escape(n)}$", zv) and zv.split("/")[0] in pools(), "pool s diskem aplikace není připojený – nejdřív ho naimportuj")
    need(sh(["zfs", "list", "-H", "-o", "type", zv])["out"].strip() == "volume", f"disk {zv} v poolu chybí")
    need(not os.path.exists(f"{VM_CONF}/{n}.json"), "aplikace už je nainstalovaná")
    keys = ("name", "title", "pool", "zvol", "ram_mb", "cpus", "disk_gb", "usb", "mac", "autostart", "snapshots", "created",
            "version", "installed", "ha_port")
    c = {k: c[k] for k in keys if k in c}
    need(re.match(r"^52:54:00(:[0-9a-f]{2}){3}\Z", str(c.get("mac", ""))), "neplatná MAC")
    try:                                          # do argv QEMU jen ověřená čísla (záloha může být poškozená / podvržená)
        c["ram_mb"], c["cpus"] = vm_res({"ram_mb": int(c.get("ram_mb") or 2048), "cpus": int(c.get("cpus") or 2)})
        c["disk_gb"] = int(c.get("disk_gb") or 64)
        if "ha_port" in c:
            c["ha_port"] = int(c["ha_port"])
            need(0 < c["ha_port"] < 65536, "neplatný port")
    except (TypeError, ValueError):
        raise Deny("neplatné nastavení virtuálního stroje v záloze")
    c.update(name=n, title=VM_APPS[n], pool=zv.split("/")[0], zvol=zv, usb=[], installed=c.get("installed") or int(time.time()))
    os.makedirs(VM_CONF, exist_ok=True)
    with open(f"{VM_CONF}/{n}.json", "w") as f:
        json.dump(c, f, indent=1, ensure_ascii=False)
    os.chmod(f"{VM_CONF}/{n}.json", 0o644)
    os.makedirs(f"{ROOT_STATE}/vm", exist_ok=True)
    if q.get("vars"):
        with open(f"{ROOT_STATE}/vm/{n}_VARS.fd", "wb") as f:
            f.write(base64.b64decode(q["vars"]))
    return sh(["systemd-run", f"--unit=archa-vm-restore-{n}", "--collect", "--quiet", "/usr/bin/python3", VM_PY, "restore", n])


def op_net_bridge(q):
    """Síťový most pro virtuální stroje: nastavení IP se přesune z rozhraní na most br0 se stejnou MAC i DHCP
    identitou (IAID) → NAS si nechá adresu. Bez potvrzení do N s se vše vrátí (jako změna sítě)."""
    iface = str(q.get("iface", ""))
    need(IFACE_RE.match(iface) and os.path.exists(f"/sys/class/net/{iface}/device"), "neznámé rozhraní")
    need(not os.path.isdir(f"/sys/class/net/{iface}/wireless"), "přes Wi-Fi most nejde – připoj NAS kabelem")
    need(not os.path.exists(f"/sys/class/net/{BRIDGE}"), "most už existuje")
    f = f"{NET_DIR}/10-archa-{iface}.network"
    need(os.path.exists(f), "síť zatím nespravuje Holbox NAS – nejdřív ulož nastavení na stránce Nastavení → Síť")
    secs = int(q.get("seconds") or 90)
    need(30 <= secs <= 600, "neplatný čas návratu")
    old = open(f).read()
    mac = open(f"/sys/class/net/{iface}/address").read().strip()
    br = re.sub(r"^# .*$", "# Spravuje Holbox NAS (Nastavení → Síť) – most pro virtuální stroje, neupravovat ručně", old, count=1, flags=re.M)
    br = br.replace(f"Name={iface}", f"Name={BRIDGE}", 1)
    iaid = re.search(r"IAID:0x([0-9a-f]+)", sh(["networkctl", "status", iface, "--no-pager"])["out"])
    if "DHCP=" in br and iaid:                               # stejná DHCP identita jako dosud → stejná adresa
        line = f"IAID={int(iaid.group(1), 16)}"
        br = br.replace("[DHCPv4]\n", f"[DHCPv4]\n{line}\n") if "[DHCPv4]" in br else br.rstrip("\n") + f"\n\n[DHCPv4]\n{line}\n"
    netdev = f"# Spravuje Holbox NAS – most pro virtuální stroje\n[NetDev]\nName={BRIDGE}\nKind=bridge\nMACAddress={mac}\n"
    port = f"# Spravuje Holbox NAS – rozhraní je zapojené do mostu {BRIDGE}\n[Match]\nName={iface}\n\n[Network]\nBridge={BRIDGE}\n"
    os.makedirs(ROOT_STATE, exist_ok=True)
    open(NET_BACKUP, "w").write(old)
    bf, bn = f"{NET_DIR}/10-archa-{BRIDGE}.netdev", f"{NET_DIR}/10-archa-{BRIDGE}.network"
    open(NET_SCRIPT, "w").write(f"#!/bin/sh\n# Holbox NAS – návrat sítě bez mostu (nepotvrzeno)\ncp {NET_BACKUP} {f}\nrm -f {bf} {bn}\n"
                                f"networkctl delete {BRIDGE} 2>/dev/null\nnetworkctl reload; networkctl reconfigure {iface}\n"
                                f"rm -f {NET_PENDING} {NET_BACKUP} {NET_SCRIPT}\n"
                                f"echo \"$(date '+%F %T') most zrušen (nepotvrzeno)\" >> /var/log/archa-nas-net.log\n")
    os.chmod(NET_SCRIPT, 0o700)
    sh(["systemctl", "stop", f"{NET_UNIT}.timer"])
    sh(["systemd-run", f"--unit={NET_UNIT}", f"--on-active={secs}", "--collect", "/bin/sh", NET_SCRIPT])
    for path, txt in ((bf, netdev), (bn, br), (f, port)):
        with open(path, "w") as fh:
            fh.write(txt)
        os.chmod(path, 0o644)
    subprocess.Popen(["/bin/sh", "-c", f"sleep 2; networkctl reload; networkctl reconfigure {iface}; sleep 1; networkctl reconfigure {BRIDGE}"])
    return {"rc": 0}


# ---------------------------------------------------------------- UPS (NUT) – konfiguraci skládá a ověřuje ups.py

UPS_PY = f"{APP}/ups.py"
UPS_TEST_FLAG = ROOT_STATE + "/test-ups"          # zkušební NAS – značku smí vytvořit jen root (web do /var/lib/archa-nas nezapíše)
UPS_CMDS = ("test.battery.start.quick", "test.battery.stop", "beeper.enable", "beeper.disable", "beeper.mute")


def op_ups_apply(q):
    """Nastavení UPS z config.json (ups.py ho znovu ověří) → /etc/nut, služby NUT; případně doinstaluje NUT."""
    r = sh(["/usr/bin/python3", UPS_PY, "apply"], timeout=640)
    try:
        res = json.loads(r["out"].strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise Deny("nastavení UPS selhalo: " + (r["err"] or r["out"]).strip()[-300:])
    need(res.get("ok"), res.get("error") or "nastavení UPS selhalo")
    return {"rc": 0}


def op_ups_cmd(q):
    """Příkaz pro UPS na USB / síťové kartě: rychlý test baterie, pípání."""
    cmd = q.get("cmd")
    need(cmd in UPS_CMDS, "neznámý příkaz UPS")
    try:
        pw = open("/etc/archa-nas/ups.secret").read().strip()
    except OSError:
        raise Deny("UPS není nastavená")
    r = sh(["upscmd", "-u", "archa", "-p", pw, "ups@localhost", cmd], timeout=30)
    need(r["rc"] == 0, "UPS příkaz nepřijala: " + (r["err"] or r["out"]).strip()[-200:])
    return {"rc": 0}


def op_ups_sim(q):
    """Zkušební UPS (jen se souborem /etc/mininas/test-ups): ol = na síti, ob = výpadek, lb = slabá baterie."""
    need(os.path.exists(UPS_TEST_FLAG), "zkušební UPS jen na zkušebním NASu")
    need(q.get("state") in ("ol", "ob", "lb"), "neznámý stav")
    return sh(["/usr/bin/python3", UPS_PY, "sim", q["state"]], timeout=30)


# ---------------------------------------------------------------- iSCSI (LIO + zvol) – iscsi.py

ISCSI_PY = f"{APP}/iscsi.py"
ISCSI_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,30}$")


def iscsi_py(*a, timeout=300):
    r = sh(["/usr/bin/python3", ISCSI_PY, *a], timeout=timeout)
    try:
        res = json.loads(r["out"].strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise Deny("iSCSI: " + (r["err"] or r["out"]).strip()[-300:])
    need(res.get("ok"), res.get("error") or "iSCSI selhalo")
    return dict(res, rc=0)


def iscsi_args(q):
    pool, name = str(q.get("pool", "")), str(q.get("name", ""))
    need(pool in pools(), "neznámý pool")
    need(ISCSI_NAME.match(name), "název disku: malá písmena bez diakritiky, číslice, pomlčka")
    return pool, name


def op_iscsi_apply(q):
    try:
        return iscsi_py("apply", timeout=600)
    finally:
        # služba je „aktivní“ → při vypínání NASu pustí zvoly (ExecStop) a při startu LIO obnoví – i po chybě jednoho disku
        if os.path.isdir("/usr/lib/python3/dist-packages/rtslib_fb"):
            sh(["systemctl", "start", "archa-nas-iscsi.service"], timeout=60)


def op_iscsi_status(q):
    return iscsi_py("status", timeout=30)


def op_iscsi_create(q):
    pool, name = iscsi_args(q)
    size = q.get("size")
    need(isinstance(size, int) and 10 ** 9 <= size <= (1 << 50), "velikost 1 GB – 1 PB")   # GB po 1000 (web: gb_bytes)
    return iscsi_py("create", pool, name, str(size), "1" if q.get("thin", True) else "0")


def op_iscsi_resize(q):
    pool, name = iscsi_args(q)
    size = q.get("size")
    need(isinstance(size, int) and 10 ** 9 <= size <= (1 << 50), "velikost 1 GB – 1 PB")   # GB po 1000 (web: gb_bytes)
    return iscsi_py("resize", pool, name, str(size))


def op_iscsi_destroy(q):
    pool, name = iscsi_args(q)
    return iscsi_py("destroy", pool, name)


# ---------------------------------------------------------------- Tailscale (vzdálený přístup) a párování dvou Holboxů
TS_KEY_SRC = "/usr/share/archa-nas/tailscale-archive-keyring.gpg"   # klíč repozitáře Tailscale je v balíčku (bez stahování)
TS_KEY = "/usr/share/keyrings/tailscale-archive-keyring.gpg"
TS_LIST = "/etc/apt/sources.list.d/tailscale.list"
TS_INSTALL_UNIT, TS_UP_UNIT = "archa-tailscale-install", "archa-tailscale-up"
TS_LOG = "/var/log/archa-nas-tailscale.log"
PAIRS_IN = ROOT_STATE + "/pairs-in.json"            # Holboxy, které sem smějí zálohovat: [{name, root, key, t}]
AUTH_KEYS = "/root/.ssh/authorized_keys"
PRIJEM = "/usr/lib/archa-nas/archa-prijem"
PUBKEY_RE = re.compile(r"^(ssh-ed25519) ([A-Za-z0-9+/]{68}={0,2})(?: .*)?\Z")
PAIRNAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}\Z")


_TS_CERT = {"t": 0, "key": None}


def ts_cert_sync(state, ips):
    """Adresa NASu v Tailscale patří do HTTPS certifikátu (CA NASu ji smí – 100.64.0.0/10): po připojení / odpojení
    vydat certifikát znovu hned, ne až při hodinové kontrole. tlscert.py sám pozná, jestli je změna potřeba."""
    key = (state == "Running", tuple(sorted(i for i in ips if "." in i)))
    if key == _TS_CERT["key"] and time.time() - _TS_CERT["t"] < 600:
        return
    _TS_CERT.update(key=key, t=time.time())
    sh(["/usr/bin/python3", f"{APP}/tlscert.py", "ensure"], timeout=60)


def ts_status():
    p = sh(["tailscale", "status", "--json"], timeout=15)
    try:
        return json.loads(p["out"] or "{}")
    except ValueError:
        return {}


VT_UNIT, VT_LOG = "archa-nas-videothumbs", "/var/log/archa-nas-videothumbs.log"
THUMBS_DIR = "/var/cache/archa-nas/thumbs"


def vt_progress(log):
    """Průběh z výstupu apt (LC_ALL=C): krok + procenta pro ukazatel v okně Náhledy videí."""
    rem = log.split("\n", 1)[0].strip() == "purge"
    if rem:
        n = re.search(r"(\d+) to remove", log)
        total = int(n.group(1)) if n else 0
        done = log.count("\nRemoving ")
        return {"kind": "remove", "step": 2 if total else 1, "done": done * 2, "total": total * 2,
                "pct": min(99, 5 + int(done * 94 / total)) if total else 3}
    n = re.search(r"(\d+) newly installed", log)
    total = int(n.group(1)) if n else 0
    got = len(re.findall(r"\nGet:\d+ ", log))
    setup = log.count("\nUnpacking ") + log.count("\nSetting up ")
    if not total:
        return {"kind": "install", "step": 1, "done": 0, "total": 0, "pct": 3}
    if setup == 0 and "Fetched " not in log:
        return {"kind": "install", "step": 2, "done": got, "total": total, "pct": 5 + int(got * 55 / total)}
    return {"kind": "install", "step": 3, "done": min(setup, total * 2), "total": total * 2, "pct": min(99, 60 + int(setup * 39 / (total * 2)))}


def op_videothumbs(q):
    """Náhledy videí v Prohlížeči souborů – jen na přání uživatele (ffmpegthumbnailer ~175 MB, doinstaluje se na pozadí)."""
    a = q.get("action")
    installed, busy = bool(shutil.which("ffmpegthumbnailer")), unit_busy(VT_UNIT)
    if a == "state":
        try:
            full = open(VT_LOG).read() if os.path.exists(VT_LOG) else ""
        except OSError:
            full = ""
        return {"rc": 0, "installed": installed, "busy": busy, "log": "" if busy else full[-1200:],
                "progress": vt_progress(full) if busy else None}
    need(a in ("install", "remove"), "neznámá akce")
    need(not busy, "instalace nebo odebrání už běží")
    need(not unit_busy(UPDATE_UNIT), "právě běží aktualizace – zkus to po ní")
    if a == "install":
        need(not installed, "náhledy videí už jsou zapnuté")
        script = (f"set -e; exec >{VT_LOG} 2>&1; export LC_ALL=C; echo install; apt-get -o DPkg::Lock::Timeout=300 update; "
                  "DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=300 install -y --no-install-recommends ffmpegthumbnailer; echo HOTOVO")
    else:
        need(installed, "náhledy videí nejsou zapnuté")
        script = (f"set -e; exec >{VT_LOG} 2>&1; export LC_ALL=C; echo purge; DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=300 purge -y --autoremove ffmpegthumbnailer; "
                  f"rm -f {THUMBS_DIR}/v-*.jpg; echo HOTOVO")
    return sh(["systemd-run", f"--unit={VT_UNIT}", "--collect", "--quiet", "/bin/sh", "-c", script])


def op_tailscale(q):
    a = q.get("action")
    installed = bool(shutil.which("tailscale"))
    if a == "state":
        out = {"rc": 0, "installed": installed, "installing": unit_busy(TS_INSTALL_UNIT), "connecting": unit_busy(TS_UP_UNIT)}
        if not installed:
            try:
                out["log"] = open(TS_LOG).read()[-1500:] if os.path.exists(TS_LOG) and not out["installing"] else ""
            except OSError:
                out["log"] = ""
            return out
        st = ts_status()
        me = st.get("Self") or {}
        ts_cert_sync(st.get("BackendState", ""), me.get("TailscaleIPs") or [])
        # odkaz pro přihlášení jen když Tailscale opravdu čeká na přihlášení – po „Zrušit“ (Stopped) zůstává
        # v tailscaled starý AuthURL, ale démon je pozastavený a odkaz by nic neudělal → karta ukáže „Zapnout“
        out.update(state=st.get("BackendState", ""), host=me.get("HostName", ""),
                   auth_url=st.get("AuthURL", "") if st.get("BackendState") == "NeedsLogin" else "",
                   dns=(me.get("DNSName") or "").rstrip("."), ips=me.get("TailscaleIPs") or [],
                   tailnet=(st.get("CurrentTailnet") or {}).get("Name", ""),
                   peers=sorted([{"name": x.get("HostName", ""), "dns": (x.get("DNSName") or "").rstrip("."), "os": x.get("OS", ""),
                                  "ip": next((i for i in x.get("TailscaleIPs") or [] if "." in i), ""), "online": bool(x.get("Online"))}
                                 for x in (st.get("Peer") or {}).values()
                                 if "tag:ingress" not in (x.get("Tags") or []) and x.get("HostName") != "funnel-ingress-node"],
                                key=lambda x: (not x["online"], x["name"])))   # vstupní uzly Funnelu (odkazy z internetu) nejsou zařízení
        return out
    if a == "install":
        need(not installed, "Tailscale už je nainstalovaný")
        need(not unit_busy(TS_INSTALL_UNIT), "instalace už běží")
        need(os.path.exists(TS_KEY_SRC), "chybí klíč repozitáře Tailscale – přeinstaluj balíček archa-nas")
        script = (f"set -e; exec >{TS_LOG} 2>&1; install -m 644 {TS_KEY_SRC} {TS_KEY}; "
                  f"echo 'deb [signed-by={TS_KEY}] https://pkgs.tailscale.com/stable/debian trixie main' > {TS_LIST}; "
                  "apt-get -o DPkg::Lock::Timeout=300 update; "
                  "DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=300 install -y tailscale; "
                  "systemctl enable --now tailscaled; echo HOTOVO")
        return sh(["systemd-run", f"--unit={TS_INSTALL_UNIT}", "--collect", "--quiet", "/bin/sh", "-c", script])
    need(installed, "Tailscale není nainstalovaný")
    if a == "up":
        name = re.sub(r"[^a-z0-9-]", "-", socket.gethostname().lower()).strip("-")[:40] or "archa-nas"
        if unit_busy(TS_UP_UNIT):
            sh(["systemctl", "stop", TS_UP_UNIT])
        # „up“ čeká, než se NAS přihlásí přes odkaz (AuthURL) – proto na pozadí; web odkaz čte ze stavu.
        # DNS a trasy z Tailscale se nepřebírají (NAS dál používá DNS z domácí sítě).
        r = sh(["systemd-run", f"--unit={TS_UP_UNIT}", "--collect", "--quiet", "tailscale", "up", f"--hostname={name}",
                "--accept-dns=false", "--accept-routes=false", "--reset"])
        for _ in range(16):                         # odkaz pro přihlášení bývá do pár vteřin
            st = ts_status()
            if st.get("AuthURL") or st.get("BackendState") == "Running":
                break
            time.sleep(0.5)
        return r
    if a == "down":
        if unit_busy(TS_UP_UNIT):
            sh(["systemctl", "stop", TS_UP_UNIT])
        r = sh(["tailscale", "down"], timeout=30)
        _TS_CERT["key"] = None                      # při příštím stavu certifikát bez adresy Tailscale
        return r
    if a == "logout":
        if unit_busy(TS_UP_UNIT):
            sh(["systemctl", "stop", TS_UP_UNIT])
        return sh(["tailscale", "logout"], timeout=30)
    raise Deny("neznámá akce Tailscale")


def ssh_host_key():
    try:
        t, k = open("/etc/ssh/ssh_host_ed25519_key.pub").read().split()[:2]
        return f"{t} {k}"
    except (OSError, ValueError):
        return ""


def auth_keys_edit(fn):
    """Úprava /root/.ssh/authorized_keys: řádky Holboxu (archa-pair:…) mění fn, ostatní klíče zůstávají."""
    os.makedirs("/root/.ssh", mode=0o700, exist_ok=True)
    try:
        lines = open(AUTH_KEYS).read().splitlines()
    except FileNotFoundError:
        lines = []
    new = fn(lines)
    fd = os.open(AUTH_KEYS + ".archa", os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("\n".join(new) + ("\n" if new else ""))
    os.replace(AUTH_KEYS + ".archa", AUTH_KEYS)


def op_pair_accept(q):
    """Přijímající Holbox: povolí spárovanému Holboxu zálohy do <pool>/holbox-zalohy/<název> (jen přes archa-prijem)."""
    name, pool = str(q.get("name", "")), str(q.get("pool", ""))
    m = PUBKEY_RE.match(str(q.get("pubkey", "")).strip())
    need(PAIRNAME_RE.match(name), "neplatný název Holboxu")
    need(m, "neplatný klíč Holboxu")
    need(pool in pools() and pool not in ("rpool", "bpool"), "neznámý pool")
    need("active" in sh(["systemctl", "is-active", "ssh.service", "ssh.socket"])["out"].split(),
         "na tomto NASu neběží SSH server (balíček openssh-server)")
    hk = ssh_host_key()
    need(hk, "chybí klíč SSH serveru tohoto NASu")
    root = f"{pool}/archa-zalohy/{name}"           # Holbox spárovaný už před přejmenováním: zálohy dál do stejné složky
    if sh(["zfs", "list", "-H", "-o", "name", root])["rc"]:
        root = f"{pool}/holbox-zalohy/{name}"
    for ds in (root.rsplit("/", 1)[0], root):
        if sh(["zfs", "list", "-H", "-o", "name", ds])["rc"]:
            r = sh(["zfs", "create", "-o", "canmount=off", "-o", "mountpoint=none", ds])
            need(not r["rc"], "nepodařilo se vytvořit složku pro zálohy: " + r["err"].strip()[-200:])
    line = f'restrict,command="{PRIJEM} {root}" {m.group(1)} {m.group(2)} archa-pair:{name}'
    auth_keys_edit(lambda ls: [x for x in ls if not x.endswith(f" archa-pair:{name}")] + [line])
    pairs = [p for p in load_json(PAIRS_IN, []) if p.get("name") != name]
    pairs.append({"name": name, "root": root, "key": m.group(2)[-12:], "t": int(time.time())})
    with open(PAIRS_IN, "w") as f:
        json.dump(pairs, f)
    os.chmod(PAIRS_IN, 0o644)
    return {"rc": 0, "root": root, "hostkey": hk, "host": socket.gethostname()}


def op_pair_in_remove(q):
    name = str(q.get("name", ""))
    need(PAIRNAME_RE.match(name), "neplatný název")
    auth_keys_edit(lambda ls: [x for x in ls if not x.endswith(f" archa-pair:{name}")])
    rec = next((p for p in load_json(PAIRS_IN, []) if p.get("name") == name), None)
    if rec and rec.get("root"):
        pair_view_umount(rec["root"])
    if q.get("purge") and rec and re.match(rf"^{NAME}/(?:archa|holbox)-zalohy/{re.escape(name)}\Z", str(rec.get("root", ""))):
        r = sh(["zfs", "destroy", "-r", rec["root"]])        # i uložené zálohy tohoto Holboxu (jen její přidělená složka)
        need(not r["rc"] or "does not exist" in r["err"], "zálohy se nepodařilo smazat: " + r["err"].strip()[-200:])
    pairs = [p for p in load_json(PAIRS_IN, []) if p.get("name") != name]
    with open(PAIRS_IN, "w") as f:
        json.dump(pairs, f)
    return {"rc": 0}


VIEW_BASE = "/run/archa-nas/zalohy-prohlizeni"     # verze přijatých záloh připojené jen pro čtení (Procházet a obnovit)


def pair_view_umount(root=None):
    """Odpojí prohlížené verze přijatých záloh (všechny, nebo jen uvnitř složky `root`) – jinak by šly smazat."""
    n = 0
    for line in reversed(open("/proc/self/mounts").read().splitlines()):
        f = line.split()
        if len(f) > 2 and f[2] == "zfs" and f[1].startswith(VIEW_BASE + "/") and \
                (root is None or f[0].startswith(root + "/") or f[0].startswith(root + "@")):
            target = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), f[1])
            if sh(["umount", target])["rc"] == 0:
                n += 1
                try:
                    os.rmdir(target)
                except OSError:
                    pass
    return n


def op_pair_view(q):
    """Přijímající Holbox: připojí verzi (snapshot) zálohy spárovaného Holboxu jen pro čtení, aby šla procházet a stáhnout.
    Přijatá data se jinak nikdy nepřipojují (canmount=off) – tady jen snapshot, ro + nosuid/nodev/noexec, mimo pooly."""
    if q.get("action") == "close":
        return {"rc": 0, "n": pair_view_umount()}
    name, full = str(q.get("name", "")), str(q.get("snap", ""))
    rec = next((p for p in load_json(PAIRS_IN, []) if p.get("name") == name), None)
    need(rec, "neznámý spárovaný Holbox")
    m = re.match(rf"^({NAME}(?:/[A-Za-z0-9][A-Za-z0-9_.:-]*)+)@([A-Za-z0-9][A-Za-z0-9_.:-]*)\Z", full)
    need(m and m.group(1).startswith(rec["root"] + "/"), "neznámá záloha")
    need(not sh(["zfs", "list", "-H", "-o", "name", "-t", "snapshot", full])["rc"], "tato verze zálohy už neexistuje")
    ks = sh(["zfs", "get", "-H", "-o", "value", "keystatus", m.group(1)])["out"].strip()
    need(ks in ("", "-", "available"), "šifrovaná složka – bez hesla druhého Holboxu ji tady nikdo nepřečte")
    mp = VIEW_BASE + "/" + hashlib.sha1(full.encode()).hexdigest()[:16]
    if not os.path.ismount(mp):
        os.makedirs(mp, exist_ok=True)
        os.chmod(os.path.dirname(VIEW_BASE), 0o755)
        os.chmod(VIEW_BASE, 0o755)
        r = sh(["mount", "-t", "zfs", "-o", "ro,nosuid,nodev,noexec", full, mp])
        need(not r["rc"], "zálohu se nepodařilo otevřít: " + r["err"].strip()[-200:])
    return {"rc": 0, "id": os.path.basename(mp)}


def backup_job_target(jid):
    """Místní záloha (USB disk / jiný pool): úloha a kořen její kopie na cíli."""
    j = next((x for x in load_json(BACKUP_JOBS, []) if x.get("id") == jid), None)
    need(re.match(r"^[0-9a-f]{8}\Z", jid) and local_job_ok(j), "neznámá úloha")
    return j, j.get("target_dataset") or f"{j['target_pool']}/{j['source'].replace('/', '_')}"


def local_job_ok(j):
    """backup.json zapisuje web (neprivilegovaný) – cíl místní zálohy znovu ověřit stejně jako plánovač záloh
    (žádný systémový pool, kořen kopie uvnitř cílového poolu), než ho root připojí nebo z něj kopíruje."""
    import backup
    try:
        return isinstance(j, dict) and j.get("type") == "local" and backup.valid(j)
    except Exception:
        return False


def view_source(vid):
    """Připojená verze (VIEW_BASE/<id>) → (mountpoint, snapshot), jen naše připojení jen pro čtení."""
    need(re.match(r"^[0-9a-f]{16}\Z", vid), "neplatná záloha")
    mp = VIEW_BASE + "/" + vid
    for line in open("/proc/self/mounts").read().splitlines():
        f = line.split()
        if len(f) > 3 and f[1] == mp and f[2] == "zfs" and "@" in f[0] and "ro" in f[3].split(","):
            return mp, f[0]
    need(False, "záloha už není otevřená – otevři ji znovu")


def op_backup_view(q):
    act, jid = str(q.get("action", "")), str(q.get("id", ""))
    j, troot = backup_job_target(jid)
    pool = j["target_pool"]
    if act == "attach":                            # odpojitelný disk (po záloze se odpojuje) – naimportovat bez připojení
        if pool not in pools():
            r = sh(["zpool", "import", "-d", "/dev/disk/by-id", "-N", pool])
            need(not r["rc"], "disk se zálohou se nepodařilo připojit – je zapojený? " + r["err"].strip()[-160:])
        return {"rc": 0}
    if act == "close":
        n = pair_view_umount(troot)
        if j.get("detach") and pool in pools() and not os.path.exists(f"/run/systemd/transient/archa-backup-{jid}.service"):
            r = sh(["zfs", "list", "-H", "-o", "mounted", "-r", pool])
            if not r["rc"] and "yes" not in r["out"].split():
                sh(["zpool", "export", pool])      # disk zase jde bezpečně vytáhnout
        return {"rc": 0, "n": n}
    if act == "open":
        full = str(q.get("snap", ""))
        m = re.match(rf"^({NAME}(?:/[A-Za-z0-9][A-Za-z0-9_.:-]*)+)@([A-Za-z0-9][A-Za-z0-9_.:-]*)\Z", full)
        need(m and (m.group(1) == troot or m.group(1).startswith(troot + "/")), "neznámá záloha")
        need(not sh(["zfs", "list", "-H", "-o", "name", "-t", "snapshot", full])["rc"], "tato verze zálohy už neexistuje")
        ks = sh(["zfs", "get", "-H", "-o", "value", "keystatus", m.group(1)])["out"].strip()
        need(ks in ("", "-", "available"), "šifrovaná složka – nejdřív ji odemkni (stránka Složky)")
        mp = VIEW_BASE + "/" + hashlib.sha1(full.encode()).hexdigest()[:16]
        if not os.path.ismount(mp):
            os.makedirs(mp, exist_ok=True)
            os.chmod(os.path.dirname(VIEW_BASE), 0o755)
            os.chmod(VIEW_BASE, 0o755)
            r = sh(["mount", "-t", "zfs", "-o", "ro,nosuid,nodev,noexec", full, mp])
            need(not r["rc"], "zálohu se nepodařilo otevřít: " + r["err"].strip()[-200:])
        return {"rc": 0, "id": os.path.basename(mp)}
    if act == "restore":
        vroot, full = view_source(str(q.get("view", "")))
        ds, snap = full.split("@", 1)
        need(ds == troot or ds.startswith(troot + "/"), "neznámá záloha")
        orig = j["source"] + ds[len(troot):]
        mps = datasets()
        need(orig in mps and data_ds(orig) and mps[orig].startswith("/") and mounted_dir(mps[orig]),
             "původní složka už neexistuje nebo není připojená – soubory si stáhni")
        src = os.path.realpath(os.path.join(vroot, str(q.get("path", "")).lstrip("/")))
        need(src.startswith(vroot + "/") and os.path.lexists(src), "soubor v záloze neexistuje")
        rel = os.path.relpath(src, vroot)
        m = re.search(r"(\d{4})-(\d{2})-(\d{2})", snap)
        tag = f"ze zálohy {m.group(3)}.{m.group(2)}.{m.group(1)}" if m else "ze zálohy"
        fd = os.open(vroot, os.O_RDONLY | os.O_DIRECTORY)
        try:
            dst = jail_restore(mps[orig], "./" + rel, "/" + rel, tag, fd)
        finally:
            os.close(fd)
        return {"rc": 0, "dst": orig.split("/", 1)[-1] + "/" + dst}
    need(False, "neznámá akce")


# ---------------------------------------------------------------- záloha do cloudu B2 (cloudb2.py + backup.py)

CLOUD_VIEWS = "/run/archa-nas/cloud-views.json"         # otevřené verze cloudové zálohy: {vid: {jid, snap, t}}
SNAPID_RE = re.compile(r"^[0-9a-f]{8,64}\Z")


def cloud_job(jid):
    import backup
    j = next((x for x in load_json(BACKUP_JOBS, []) if isinstance(x, dict) and x.get("id") == jid), None)
    need(re.match(r"^[0-9a-f]{8}\Z", str(jid)) and j and j.get("type") == "b2" and backup.valid(j), "neznámá úloha")
    return j


def op_cloud_check(q):
    """Ověřit klíč a bucket (před uložením) + najít zálohy Holboxu, které už v bucketu jsou."""
    import cloudb2 as cb
    try:
        a, bid = cb.check(str(q.get("key_id", "")).strip(), str(q.get("app_key", "")).strip(), str(q.get("bucket", "")).strip())
        repos = cb.find_repos(a, bid)
    except cb.B2Error as e:
        need(False, str(e))
    return {"rc": 0, "repos": repos, "restricted": a.get("bucket") or ""}


def op_cloud_set(q):
    """Uložit přístup úlohy k B2 (jen root čte). mode new = nová záloha (předpona nesmí obsahovat zálohu),
    existing = navázat na zálohu v bucketu (heslo se ověří). Prázdný klíč / heslo = ponechat uložené."""
    import cloudb2 as cb
    jid, mode = str(q.get("id", "")), str(q.get("mode", "new"))
    need(re.match(r"^[0-9a-f]{8}\Z", jid) and mode in ("new", "existing", "keep"), "neplatná úloha")
    old = cb.load_secret(jid) or {}
    key_id = str(q.get("key_id") or "").strip() or old.get("key_id", "")
    app_key = str(q.get("app_key") or "").strip() or old.get("app_key", "")
    bucket, prefix = str(q.get("bucket", "")).strip(), str(q.get("prefix", "")).strip()
    pw = str(q.get("password") or "") or old.get("password", "")
    need(cb.PREFIX_RE.match(prefix), "neplatné umístění zálohy v bucketu")
    need(key_id and app_key, "zadej Key ID a Application Key")
    need(len(pw) >= 12, "heslo k šifrování: aspoň 12 znaků")
    try:
        a, bid = cb.check(key_id, app_key, bucket)
        cb.ensure_restic()
        sec = {"key_id": key_id, "app_key": app_key, "bucket": bucket, "s3": a.get("s3", ""), "password": pw}
        env = cb.env_for(jid, prefix, sec)
        exists = cb.repo_exists(env)
        if mode == "new":
            need(not exists, "na tomto místě v bucketu už záloha je – zvol „navázat na existující zálohu“ a zadej její heslo")
        elif mode == "existing":
            need(exists, "na tomto místě v bucketu žádná záloha není")
        if exists:
            cb.restic(env, "snapshots", "--latest", "1", "--json", timeout=300)     # ověří heslo
    except cb.B2Error as e:
        need(False, str(e))
    finally:
        try:
            os.remove(f"/run/archa-nas/cloud-{jid}.pw")     # heslo pro ověření jen dočasně
        except OSError:
            pass
    cb.save_secret(jid, sec)
    return {"rc": 0, "exists": exists, "lifecycle": cb.lifecycle(a, bid, bucket)}


def op_cloud_purge(q):
    """Smazat celou zálohu úlohy z bucketu (na pozadí) – před smazáním úlohy; přístup se zkopíruje jen pro mazání."""
    import cloudb2 as cb
    jid = str(q.get("id", ""))
    j = cloud_job(jid)
    need(str(q.get("confirm", "")) == j["name"], "pro potvrzení napiš přesně název úlohy")
    sec = cb.load_secret(jid)
    need(sec, "chybí přístup k B2 – zálohu smaž v Backblaze (Browse Files)")
    cloud_close(jid)
    p = cb.PURGE.format(jid)
    os.makedirs("/run/archa-nas", exist_ok=True)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({**sec, "prefix": j["prefix"], "name": j["name"]}, f)
    r = sh(["systemd-run", f"--unit=archa-cloud-purge-{jid}", "--collect", "--quiet", "/usr/bin/python3", f"{APP}/cloudb2.py", "purge", jid])
    need(not r["rc"], "mazání z cloudu se nepodařilo spustit: " + r["err"].strip()[-200:])
    return {"rc": 0}


def op_cloud_drop(q):
    import cloudb2 as cb
    jid = str(q.get("id", ""))
    need(re.match(r"^[0-9a-f]{8}\Z", jid) and jid not in [j.get("id") for j in load_json(BACKUP_JOBS, [])], "úloha ještě existuje")
    cloud_close(jid)
    cb.drop_secret(jid)
    hist = load_json("/var/lib/archa-nas/cloud-usage.json", {})
    if isinstance(hist, dict) and hist.pop(jid, None) is not None:
        save_json("/var/lib/archa-nas/cloud-usage.json", hist)
    return {"rc": 0}


def cloud_mp(jid):
    return f"{VIEW_BASE}/.cloud-{jid}"


def cloud_close(jid):
    views = load_json(CLOUD_VIEWS, {})
    views = views if isinstance(views, dict) else {}
    for vid in [v for v, x in views.items() if x.get("jid") == jid]:
        mp = f"{VIEW_BASE}/{vid}"
        sh(["umount", "-l", mp])
        try:
            os.rmdir(mp)
        except OSError:
            pass
        views.pop(vid, None)
    save_json(CLOUD_VIEWS, views)
    sh(["systemctl", "stop", f"archa-cloudview-{jid}.service"])
    sh(["umount", "-l", cloud_mp(jid)])
    try:
        os.rmdir(cloud_mp(jid))
    except OSError:
        pass
    for f in (f"/run/archa-nas/cloud-{jid}.env",):
        try:
            os.remove(f)
        except OSError:
            pass


def op_cloud_view(q):
    """snapshots (verze) · open (verze jen pro čtení – restic mount + bind do VIEW_BASE/<vid>) · restore (do původní
    složky) · close · usage (znovu zjistit, kolik záloha v B2 zabírá)."""
    import cloudb2 as cb
    act, jid = str(q.get("action", "")), str(q.get("id", ""))
    j = cloud_job(jid)
    if act == "close":
        cloud_close(jid)
        return {"rc": 0}
    if act == "usage":
        r = sh(["/usr/bin/python3", f"{APP}/backup.py", "usage", jid], timeout=600)
        need(not r["rc"], (r["err"] or r["out"]).strip()[-300:] or "velikost se nepodařilo zjistit")
        return {"rc": 0}
    try:
        env = cb.env_for(jid, j["prefix"])
        need(cb.restic_ok(), "restic zatím není nainstalovaný – spusť první zálohu")
        if act == "snapshots":
            snaps = json.loads(cb.restic(env, "snapshots", "--json", timeout=300).stdout or "[]") or []
            out = [{"id": x.get("short_id") or x.get("id", "")[:8], "time": x.get("time", ""), "paths": x.get("paths") or [],
                    "size": int((x.get("summary") or {}).get("total_bytes_processed") or 0)} for x in snaps]
            return {"rc": 0, "snapshots": sorted(out, key=lambda x: x["time"], reverse=True)}
    except cb.B2Error as e:
        need(False, str(e))
    if act == "open":
        sid = str(q.get("snap", ""))
        need(SNAPID_RE.match(sid), "neplatná verze")
        mp = cloud_mp(jid)
        mounted = lambda: any(l.split()[1] == mp for l in open("/proc/self/mounts").read().splitlines())
        if not mounted():
            cloud_close(jid)                       # zbytky po minulém otevření (vypršelo / okno se nezavřelo)
            os.makedirs(mp, exist_ok=True)
            os.chmod(os.path.dirname(VIEW_BASE), 0o755)
            os.chmod(VIEW_BASE, 0o755)
            envf = f"/run/archa-nas/cloud-{jid}.env"
            fd = os.open(envf, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write("".join(f"{k}={v}\n" for k, v in env.items() if k != "PATH"))
            sh(["systemctl", "stop", f"archa-cloudview-{jid}.service"])
            r = sh(["systemd-run", f"--unit=archa-cloudview-{jid}", "--collect", "--quiet", "-p", f"EnvironmentFile={envf}",
                    "-p", "RuntimeMaxSec=4h", "/usr/bin/restic", "mount", "--allow-other", "--no-default-permissions", mp])
            need(not r["rc"], "zálohu z cloudu se nepodařilo otevřít: " + r["err"].strip()[-200:])
            for _ in range(120):
                if mounted() and os.path.isdir(mp + "/ids"):
                    break
                time.sleep(0.5)
            need(mounted(), "otevírání zálohy z cloudu trvá moc dlouho – zkus to znovu")
        snaps = {x: x for x in os.listdir(mp + "/ids")} if os.path.isdir(mp + "/ids") else {}
        hit = next((x for x in snaps if x.startswith(sid[:8])), None)
        need(hit, "tato verze v cloudu není")
        # verze obsahuje celou cestu zdroje z doby zálohy – kořen = nejhlubší složka zaloha-cloud/<úloha>
        root = os.path.join(mp, "ids", hit)
        cand = os.path.join(root, "run/archa-nas/zaloha-cloud")
        if os.path.isdir(cand):
            subs = sorted(d for d in os.listdir(cand) if re.match(r"^[0-9a-f]{8}\Z", d))
            if subs:
                root = os.path.join(cand, subs[0])
        vid = hashlib.sha1(f"{jid}:{hit}".encode()).hexdigest()[:16]
        vm = f"{VIEW_BASE}/{vid}"
        if not os.path.ismount(vm):
            os.makedirs(vm, exist_ok=True)
            r = sh(["mount", "--bind", root, vm])
            need(not r["rc"], "verzi se nepodařilo otevřít: " + r["err"].strip()[-200:])
            sh(["mount", "-o", "remount,bind,ro,nosuid,nodev,noexec", vm])
        views = load_json(CLOUD_VIEWS, {})
        views = views if isinstance(views, dict) else {}
        views[vid] = {"jid": jid, "snap": hit, "t": int(time.time())}
        save_json(CLOUD_VIEWS, views)
        return {"rc": 0, "id": vid}
    if act == "restore":
        vid = str(q.get("view", ""))
        x = (load_json(CLOUD_VIEWS, {}) or {}).get(vid) if re.match(r"^[0-9a-f]{16}\Z", vid) else None
        need(x and x.get("jid") == jid and os.path.ismount(f"{VIEW_BASE}/{vid}"), "záloha už není otevřená – otevři ji znovu")
        vroot = f"{VIEW_BASE}/{vid}"
        mps = datasets()
        orig = j["source"]
        need(orig in mps and data_ds(orig) and mps[orig].startswith("/") and mounted_dir(mps[orig]),
             "původní složka neexistuje nebo není připojená – soubory si stáhni")
        src = os.path.normpath(os.path.join(vroot, str(q.get("path", "")).lstrip("/")))
        need(src.startswith(vroot + "/") and os.path.lexists(src), "soubor v záloze neexistuje")
        rel = os.path.relpath(src, vroot)
        tag = f"z cloudu {time.strftime('%d.%m.%Y')}"
        fd = os.open(vroot, os.O_RDONLY | os.O_DIRECTORY)
        try:
            dst = jail_restore(mps[orig], "./" + rel, "/" + rel, tag, fd)
        finally:
            os.close(fd)
        return {"rc": 0, "dst": orig.split("/", 1)[-1] + "/" + dst}
    need(False, "neznámá akce")


def op_hlidac(q):
    """Hlídač ransomwaru: restore (obnova po poplachu na pozadí) · unblock (konec poplachu, odblokovat) · test · apply."""
    import hlidac
    hlidac._CONF[1] = None                          # nastavení číst vždy čerstvé (pomocník běží dlouho)
    act = q.get("action")
    s = hlidac.state()
    al = s.get("alarm")
    running = sh(["systemctl", "is-active", "archa-nas-hlidac-obnova.service"])["out"].strip() in ("active", "activating")
    if act == "apply":                              # změna nastavení: Samba (protokol, skryté návnady) + návnady
        op_apply_shares({})
        if hlidac.conf()["enabled"]:
            hlidac.remove_canaries(keep=set(hlidac.watched_shares()))   # vyjmuté složky: návnady pryč (už nejsou skryté)
            hlidac.place_canaries()
        else:
            hlidac.remove_canaries()
        sh(["systemctl", "restart", "archa-nas-hlidac.service"])
        return {"rc": 0}
    if act == "scan":
        return dict(hlidac.scan(), rc=0)
    if act == "files":
        need(al and not al.get("test"), "žádný poplach")
        return dict(hlidac.attack_summary(al), rc=0)
    if act == "test":
        need(not al, "poplach už probíhá")
        a = hlidac.Actor()
        a.first = int(time.time())
        hlidac.alarm(("zkouska", "", "zkušební poplach"), a, "test", test=True)
        return {"rc": 0}
    need(al, "žádný poplach")
    if act == "restore":
        need(not al.get("test"), "zkušební poplach – není co obnovovat")
        need(not running, "obnova už běží")
        need((al.get("restore") or {}).get("state") != "ok", "soubory už jsou obnovené – další obnova by přepsala pozdější změny")
        r = sh(["systemd-run", "--unit=archa-nas-hlidac-obnova", "--collect", "--quiet", "/usr/bin/python3", f"{APP}/hlidac.py", "restore"])
        need(not r["rc"], "obnovu se nepodařilo spustit: " + r["err"].strip()[-200:])
        return {"rc": 0}
    if act == "unblock":
        need(not running, "počkej, až obnova doběhne")
        hlidac.unblock(al)
        s["blocked_ips"] = [ip for ip in s.get("blocked_ips") or [] if ip != al.get("blocked_ip")]
        s["blocked_ad_users"] = [u for u in s.get("blocked_ad_users") or [] if u != al.get("blocked_user")]
        al["end"] = int(time.time())
        s["resumed"] = time.time()                  # hlídač zahodí záznamy z doby poplachu
        al["resolution"] = str(q.get("note") or "")[:40]
        s["history"] = ([al] + (s.get("history") or []))[:30]
        s["alarm"] = None
        hlidac.save_state(s)
        dropped = 0
        if not al.get("test"):
            op_apply_shares({})
            hlidac.remove_canaries()                # návnady mohl útok přepsat → založit znovu
            hlidac.place_canaries()
            if q.get("drop_snaps"):                 # planý poplach: snapshoty poplachu (i podsložek) nejsou k ničemu
                for n in al.get("snaps") or []:
                    if re.fullmatch(r"[A-Za-z0-9_.:/-]+@hlidac_[0-9_-]+", n) and not sh(["zfs", "destroy", "-r", n], timeout=120)["rc"]:
                        dropped += 1
        return {"rc": 0, "dropped": dropped}
    need(False, "neznámá akce")


# ---------------------------------------------------------------- hledání souboru (snapshoty, koš, zálohy na USB)
FIND_BASE = "/run/archa-nas/hledani"                  # verze záloh připojené jen na dobu hledání (jen pro čtení)


_FIND_LOCK = threading.Lock()


def op_find(q):
    """Jen jedno hledání naráz: dvě souběžná procházení .zfs/snapshot (automatické připojení stejného snapshotu
    ze dvou vláken) shodí OpenZFS 2.3 (PANIC avl_add v zfsctl_snapshot_mount) a snapshoty pak visí až do restartu."""
    need(_FIND_LOCK.acquire(blocking=False), "hledání už běží (třeba v jiném okně) – zkus to za chvíli znovu")
    try:
        return _op_find(q)
    finally:
        _FIND_LOCK.release()


def _op_find(q):
    """Najdi soubor nebo složku podle části jména ve snapshotech, koši a zálohách na připojeném disku (USB).
    Vrací skupiny podle cesty: současný stav + rozdílné verze (zdroj, čas, velikost) – jen čtení, nic nemění.
    Časový limit ~40 s (velké složky × mnoho snapshotů) → partial."""
    text = str(q.get("q", "")).strip().casefold()
    need(2 <= len(text) <= 100 and "/" not in text and "\0" not in text, "zadej aspoň 2 znaky jména")
    srcs = set(q.get("src") or ["snap", "trash", "usb"])
    only = str(q.get("ds") or "")
    t0, LIMIT, MAXHIT = time.time(), 40, 300
    ds = datasets()
    data = {d: mp for d, mp in ds.items() if data_ds(d) and mp.startswith("/") and not re.match(r"^[^/]+/(archa|holbox)-zalohy(/|$)", d)}
    jobs = [j for j in load_json(BACKUP_JOBS, []) if local_job_ok(j)]
    targets = {}
    for j in jobs:
        troot = j.get("target_dataset") or f"{j.get('target_pool')}/{str(j.get('source', '')).replace('/', '_')}"
        targets[troot] = j
    data = {d: mp for d, mp in data.items() if not any(d == t or d.startswith(t + "/") for t in targets)}
    if only:
        need(only in data, "neznámá složka")
        data = {d: mp for d, mp in data.items() if d == only or d.startswith(only + "/")}
    groups, partial = {}, False

    def hit(abspath, ds_, rel, ver):
        g = groups.get(abspath)
        if g is None:
            if len(groups) >= MAXHIT:
                return
            g = groups[abspath] = {"ds": ds_, "rel": rel, "dir": ver.pop("dir"), "versions": []}
        else:
            ver.pop("dir")
        # stejná verze (velikost + čas změny) z víc snapshotů = jedna verze (nejnovější zdroj stačí)
        if not any(v["src"] == ver["src"] and v.get("size") == ver.get("size") and v.get("mtime") == ver.get("mtime")
                   for v in g["versions"]):
            g["versions"].append(ver)

    def walk(root, cb):
        nonlocal partial
        for cur, dirs, files in os.walk(root, followlinks=False):
            if time.time() - t0 > LIMIT:
                partial = True
                return
            dirs[:] = [x for x in dirs if x not in (".zfs", ".recycle") and not (x == ".holbox" and cur == root)
                       and not os.path.islink(os.path.join(cur, x))]
            for name in dirs + files:
                if text in name.casefold() and not name.startswith("_holbox_hlidac"):
                    p = os.path.join(cur, name)
                    try:
                        st = os.lstat(p)
                    except OSError:
                        continue
                    if _st.S_ISLNK(st.st_mode):
                        continue
                    cb(os.path.relpath(p, root), st)

    if "snap" in srcs:
        snaps = {}
        for line in sh(["zfs", "list", "-Hp", "-t", "snapshot", "-o", "name,creation", "-s", "creation"], timeout=60)["out"].splitlines():
            n, _, c = line.partition("\t")
            d, _, sn = n.partition("@")
            if d in data and c.isdigit():
                snaps.setdefault(d, []).append((sn, int(c)))
        for d, mp in sorted(data.items()):
            if not mounted_dir(mp):
                continue
            for sn, c in reversed(snaps.get(d, [])):        # nejnovější první
                if time.time() - t0 > LIMIT:
                    partial = True
                    break
                root = os.path.join(mp, ".zfs", "snapshot", sn)
                walk(root, lambda rel, st, d=d, mp=mp, sn=sn, c=c: hit(os.path.join(mp, rel), d, rel, {
                    "src": "snap", "snap": f"{d}@{sn}", "t": c, "size": st.st_size, "mtime": int(st.st_mtime),
                    "dir": _st.S_ISDIR(st.st_mode)}))
    if "trash" in srcs:
        shares = {s.get("name"): s.get("dataset") for s in load_json(SHARES, []) if isinstance(s, dict)}
        for it in op_trash_list({}).get("items", []):
            if text not in os.path.basename(it["path"]).casefold():
                continue
            d = shares.get(it["share"])
            if d not in data:
                continue
            hit(os.path.join(data[d], it["path"]), d, it["path"], {"src": "trash", "share": it["share"], "user": it["user"],
                "path": it["path"], "t": it["t"], "size": it["size"], "mtime": it["t"], "dir": False})
    detached = []
    if "usb" in srcs:
        os.makedirs(FIND_BASE, exist_ok=True)
        have = set(pools())
        for troot, j in targets.items():
            if j.get("target_pool") not in have:
                detached.append({"id": j.get("id"), "name": j.get("name", "")})
                continue
            src = str(j.get("source", ""))
            if only and not (only == src or only.startswith(src + "/") or src.startswith(only + "/")):
                continue
            r = sh(["zfs", "list", "-Hp", "-r", "-t", "snapshot", "-o", "name,creation", "-s", "creation", troot], timeout=60)
            for line in reversed(r["out"].splitlines()):
                if time.time() - t0 > LIMIT:
                    partial = True
                    break
                n, _, c = line.partition("\t")
                tds, _, sn = n.partition("@")
                orig = src + tds[len(troot):]
                if orig not in data or (only and not (orig == only or orig.startswith(only + "/"))):
                    continue
                ks = sh(["zfs", "get", "-H", "-o", "value", "keystatus", tds])["out"].strip()
                if ks not in ("", "-", "available"):
                    continue                              # šifrovaná záloha – bez klíče ji nepřečteme
                mp = os.path.join(FIND_BASE, hashlib.sha1(n.encode()).hexdigest()[:16])
                os.makedirs(mp, exist_ok=True)
                if sh(["mount", "-t", "zfs", "-o", "ro,nosuid,nodev,noexec", n, mp])["rc"]:
                    continue
                try:
                    walk(mp, lambda rel, st, orig=orig, n=n, c=c, j=j: hit(os.path.join(data[orig], rel), orig, rel, {
                        "src": "usb", "job": j.get("id"), "job_name": j.get("name", ""), "snap": n, "t": int(c),
                        "size": st.st_size, "mtime": int(st.st_mtime), "dir": _st.S_ISDIR(st.st_mode)}))
                finally:
                    sh(["umount", mp])
                    try:
                        os.rmdir(mp)
                    except OSError:
                        pass
    out = []
    for ab, g in groups.items():
        try:
            st = os.lstat(ab)
            g["now"] = {"size": st.st_size, "mtime": int(st.st_mtime)} if not _st.S_ISLNK(st.st_mode) else None
        except OSError:
            g["now"] = None
        g["versions"].sort(key=lambda v: -v["t"])
        g["latest"] = g["versions"][0]["t"] if g["versions"] else 0
        out.append(g)
    out.sort(key=lambda g: (g["now"] is not None, -g["latest"]))      # smazané nahoře, pak nejnovější
    return {"rc": 0, "files": out, "partial": partial, "detached": detached, "secs": round(time.time() - t0, 1)}


def op_pair_pin(q):
    """Odesílající Holbox: připne klíč SSH serveru spárovaného Holboxu (záloha pak jinému serveru na stejné adrese nevěří)."""
    host, hk = str(q.get("host", "")), str(q.get("hostkey", "")).strip()
    need(ADDR_RE.match(host), "neplatná adresa")
    need(re.match(r"^ssh-ed25519 [A-Za-z0-9+/]{68}={0,2}\Z", hk), "neplatný klíč cíle")
    kh = os.path.dirname(BACKUP_KEY) + "/known_hosts"
    os.makedirs(os.path.dirname(kh), mode=0o700, exist_ok=True)
    if os.path.exists(kh):
        sh(["ssh-keygen", "-R", host, "-f", kh])
        for old in (kh + ".old",):
            if os.path.exists(old):
                os.remove(old)
    with open(kh, "a") as f:
        f.write(f"{host} {hk}\n")
    os.chmod(kh, 0o600)
    return {"rc": 0}


# ---------------------------------------------------------------- šifrované složky (nativní šifrování ZFS)
# Heslo = klíč (keyformat=passphrase, keylocation=prompt). Automatické odemykání po startu: heslo v souboru
# /etc/archa-nas/enc/<guid>.key (jen root) → při startu pomocníka `zfs load-key -L file://…`. Prázdná složka
# zamčeného datasetu v nadřazené složce je nezměnitelná (chattr +i) – zápis do ní by skončil v nadřazené složce.
ENC_DIR = SECRET_DIR + "/enc"


def ds_props(name, props="encryption,keystatus,encryptionroot,mounted,guid,mountpoint,canmount"):
    r = sh(["zfs", "get", "-H", "-p", "-o", "property,value", props, name])
    need(not r["rc"], "neznámá složka")
    return dict(l.split("\t", 1) for l in r["out"].splitlines() if "\t" in l)


def enc_root(name):
    """Kořen šifrování (šifrovaná složka, kterou jde zamknout / odemknout) – jinak chyba."""
    need(name in datasets() and data_ds(name) and "/" in name, "neznámá složka")
    p = ds_props(name)
    need(p.get("encryption", "off") != "off", "složka není šifrovaná")
    need(p.get("encryptionroot") == name, "zamyká / odemyká se celá šifrovaná složka " + p.get("encryptionroot", ""))
    return p


def enc_pass(q, key="passphrase"):
    pw = str(q.get(key) or "")
    need(8 <= len(pw) <= 512 and "\n" not in pw and "\r" not in pw and "\0" not in pw, "heslo: 8 až 512 znaků, bez odřádkování")
    return pw


def enc_keyfile(guid):
    return f"{ENC_DIR}/{guid}.key"


def enc_write_key(guid, pw):
    os.makedirs(ENC_DIR, mode=0o700, exist_ok=True)
    os.chmod(ENC_DIR, 0o700)
    fd = os.open(enc_keyfile(guid) + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(pw)
    os.replace(enc_keyfile(guid) + ".tmp", enc_keyfile(guid))


def enc_guard_dir(name):
    """Zamčený (nepřipojený) dataset: jeho prázdná složka v nadřazené složce → nezměnitelná."""
    mp = ds_props(name).get("mountpoint", "")
    if mp.startswith("/") and mp != "/" and os.path.isdir(mp) and not os.path.ismount(mp) and not os.path.islink(mp) and not os.listdir(mp):
        sh(["chattr", "+i", mp])


def enc_mount(name):
    """Připojit odemčenou složku i její podsložky (shora dolů)."""
    kids = [l for l in sh(["zfs", "list", "-H", "-o", "name", "-r", "-t", "filesystem", name])["out"].split() if l]
    for k in kids:
        p = ds_props(k, "mounted,canmount,mountpoint,keystatus")
        if p.get("mounted") != "yes" and p.get("canmount") == "on" and p.get("keystatus") in ("available", "-"):
            enc_guard_dir(k)
            r = sh(["zfs", "mount", k])
            need(not r["rc"], f"složku {k} se nepodařilo připojit: " + r["err"].strip()[-200:])


def enc_after():
    try:
        op_apply_shares({})
    except Exception as e:  # noqa – sdílení nesmí shodit odemčení
        print("apply_shares:", e, file=sys.stderr, flush=True)


def op_enc_create(q):
    parent, name = str(q.get("parent", "")), str(q.get("name", ""))
    need(parent in datasets() and data_ds(parent), "neznámé umístění")
    need(re.match(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}\Z", name), "název: písmena, čísla, _ . -")
    need(ds_props(parent).get("encryption", "off") == "off", "nadřazená složka už je šifrovaná – nová složka v ní je šifrovaná sama")
    comp = str(q.get("compression") or "lz4")
    need(comp in ("lz4", "zstd", "gzip", "off"), "neznámá komprese")
    quota = str(q.get("quota") or "none")
    need(re.match(r"^(none|\d+(\.\d+)?[KMGT]?)\Z", quota), "neplatná kvóta")
    pw = enc_pass(q)
    ds = f"{parent}/{name}"
    r = sh(["zfs", "create", "-o", "encryption=on", "-o", "keyformat=passphrase", "-o", "keylocation=prompt",
            "-o", f"compression={comp}", "-o", f"quota={quota}", "-o", "snapdir=visible", ds], input=pw)
    need(not r["rc"], "šifrovanou složku se nepodařilo vytvořit: " + r["err"].strip()[-200:])
    # prázdná složka pod datasetem → nezměnitelná (když bude zamčený, nic se do ní nezapíše)
    if not sh(["zfs", "unmount", ds])["rc"]:
        enc_guard_dir(ds)
        sh(["zfs", "mount", ds])
    if q.get("auto"):
        enc_write_key(ds_props(ds)["guid"], pw)
    return {"rc": 0, "dataset": ds}


def op_enc_unlock(q):
    name = str(q.get("name", ""))
    p = enc_root(name)
    if p.get("keystatus") != "available":
        r = sh(["zfs", "load-key", name], input=enc_pass(q, "password"))
        need(not r["rc"], "nesprávné heslo" if "incorrect" in r["err"].lower() or "invalid" in r["err"].lower() else "odemčení se nepovedlo: " + r["err"].strip()[-200:])
    enc_mount(name)
    enc_after()
    return {"rc": 0}


def op_enc_lock(q):
    name = str(q.get("name", ""))
    p = enc_root(name)
    if p.get("keystatus") == "available":
        kids = [l for l in sh(["zfs", "list", "-H", "-o", "name", "-r", "-t", "filesystem", name])["out"].split() if l]
        for k in reversed(kids):                    # podsložky nejdřív
            if ds_props(k, "mounted").get("mounted") == "yes":
                r = sh(["zfs", "unmount", k])
                if r["rc"]:
                    enc_mount(name)                 # vrátit, co se už odpojilo
                    raise Deny("složka se právě používá (otevřené soubory přes síť nebo v prohlížeči) – zavři je a zkus to znovu")
        r = sh(["zfs", "unload-key", name])
        need(not r["rc"], "zamčení se nepovedlo: " + r["err"].strip()[-200:])
        for k in kids:
            enc_guard_dir(k)
    enc_after()
    return {"rc": 0}


def op_enc_password(q):
    name = str(q.get("name", ""))
    p = enc_root(name)
    old, new = enc_pass(q, "old"), enc_pass(q, "new")
    need(not sh(["zfs", "load-key", "-n", name], input=old)["rc"], "současné heslo nesedí")
    if p.get("keystatus") != "available":
        need(not sh(["zfs", "load-key", name], input=old)["rc"], "odemčení se nepovedlo")
    r = sh(["zfs", "change-key", "-o", "keyformat=passphrase", "-o", "keylocation=prompt", name], input=new)
    need(not r["rc"], "změna hesla se nepovedla: " + r["err"].strip()[-200:])
    if os.path.exists(enc_keyfile(p["guid"])):
        enc_write_key(p["guid"], new)
    if p.get("keystatus") != "available":           # byla zamčená → zase zamknout
        sh(["zfs", "unload-key", name])
    return {"rc": 0}


def op_enc_auto(q):
    name = str(q.get("name", ""))
    p = enc_root(name)
    if q.get("on"):
        pw = enc_pass(q, "password")
        need(not sh(["zfs", "load-key", "-n", name], input=pw)["rc"], "nesprávné heslo")
        enc_write_key(p["guid"], pw)
    else:
        try:
            os.remove(enc_keyfile(p["guid"]))
        except FileNotFoundError:
            pass
    return {"rc": 0}


def op_enc_unguard(q):
    """Po smazání (šifrované) složky: sundat ochranu proti zápisu z její prázdné složky a smazat ji.
    Jen prázdné, nepřipojené složky uvnitř připojeného datového datasetu."""
    roots = [mp for mp in datasets().values() if mp.startswith("/") and mp != "/" and os.path.ismount(mp)]
    done = 0
    for p in sorted({str(x) for x in (q.get("paths") or [])}, key=len, reverse=True):   # vnořené nejdřív
        if not p.startswith("/") or os.path.realpath(p) != p or not os.path.isdir(p) or os.path.ismount(p) or os.path.islink(p):
            continue
        if not any(p.startswith(r + "/") for r in roots) or os.listdir(p):
            continue
        sh(["chattr", "-i", p])
        try:
            os.rmdir(p)
            done += 1
        except OSError:
            pass
    return {"rc": 0, "removed": done}


def op_rescue(q):
    """Záchranný list: info = co na list patří + otisk (bez tajemství) · export = i tajemství (web jen po heslu správce).
    Otisk se změní s každou změnou, kvůli které by vytištěný list přestal platit (nový klíč B2, heslo, šifrovaná složka…)."""
    import backup
    import cloudb2 as cb
    act = str(q.get("action", "info"))
    need(act in ("info", "export"), "neplatná akce")
    fp, cloud, enc = hashlib.sha256(), [], []
    for j in load_json(BACKUP_JOBS, []):
        if not (isinstance(j, dict) and j.get("type") == "b2" and backup.valid(j)):
            continue
        sec = cb.load_secret(j["id"]) or {}
        x = {"id": j["id"], "name": str(j.get("name") or ""), "source": str(j.get("source") or ""),
             "bucket": sec.get("bucket", ""), "prefix": str(j.get("prefix") or ""), "ok": bool(sec.get("password"))}
        for k in ("key_id", "app_key", "s3", "password"):
            fp.update(f"{j['id']}\0{k}\0{sec.get(k, '')}\n".encode())
            if act == "export":
                x[k] = sec.get(k, "")
        fp.update(f"{j['id']}\0{x['bucket']}\0{x['prefix']}\n".encode())
        cloud.append(x)
    for l in sh(["zfs", "list", "-H", "-p", "-o", "name,encryption,encryptionroot,guid,pbkdf2salt", "-t", "filesystem"])["out"].splitlines():
        n, e, root, guid, salt = (l.split("\t") + [""] * 5)[:5]
        if e == "off" or root != n or not data_ds(n):
            continue
        x = {"name": n, "auto": os.path.exists(enc_keyfile(guid))}
        fp.update(f"enc\0{n}\0{guid}\0{salt}\0{x['auto']}\n".encode())    # nové heslo = nová sůl
        if act == "export" and x["auto"]:
            try:
                with open(enc_keyfile(guid)) as f:
                    x["password"] = f.read()
            except OSError:
                pass
        enc.append(x)
    names = {x["name"] for x in enc}
    enc = [x for x in enc if not any(x["name"].endswith("/" + o) for o in names if o != x["name"])]   # kopie v záloze: stejné heslo
    return {"rc": 0, "fp": fp.hexdigest()[:24], "cloud": cloud, "enc": sorted(enc, key=lambda x: x["name"])}


def op_enc_info(q):
    """Šifrované složky: zamčená / automatické odemykání (soubory s klíči čte jen root)."""
    out = {}
    for l in sh(["zfs", "list", "-H", "-p", "-o", "name,encryption,encryptionroot,keystatus,guid", "-t", "filesystem"])["out"].splitlines():
        n, enc, root, ks, guid = (l.split("\t") + [""] * 5)[:5]
        if enc != "off" and root == n and data_ds(n):
            out[n] = {"locked": ks != "available", "auto": os.path.exists(enc_keyfile(guid))}
    return {"rc": 0, "enc": out}


def enc_startup():
    """Po startu pomocníka: odemknout složky s automatickým odemykáním, ostatní zamčené ohlásit."""
    try:
        info = op_enc_info({})["enc"]
        locked = []
        for n, x in info.items():
            if not x["locked"]:
                continue
            guid = ds_props(n, "guid").get("guid", "")
            if x["auto"] and not sh(["zfs", "load-key", "-L", f"file://{enc_keyfile(guid)}", n])["rc"]:
                try:
                    enc_mount(n)
                except Deny:
                    locked.append(n)
            else:
                locked.append(n)
                enc_guard_dir(n)
        if info:
            enc_after()
        if locked:
            with open(EVENTS_IN, "a") as f:
                f.write(json.dumps({"src": "enc", "level": "warn", "title": "Šifrované složky čekají na odemčení",
                                    "text": "Zamčené: " + ", ".join(locked) + ". Odemkni je na stránce Složky – do té doby nejsou sdílené.",
                                    "t": int(time.time())}, ensure_ascii=False) + "\n")
    except Exception as e:  # noqa – start pomocníka nesmí spadnout
        print("enc_startup:", e, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- obnova disku virtuálu / iSCSI ze zálohy
# Záloha typu ZFS (pool / USB disk) ukládá i zvoly (disky VM a iSCSI, na cíli volmode=none). Obnova: zastavit VM / iSCSI,
# současný disk NEsmazat – odložit jako <zvol>-pred-obnovou-<čas>, vybranou verzi nakopírovat zpět, spustit. Snapshot z obnovy
# se přejmenuje (obnoveno-…) → další záloha nenaváže a začne znovu: novější verze na záložním disku se nepřepíšou.
VOLR_STATE = ROOT_STATE + "/vol-restore.json"
VOLR_UNIT = "archa-nas-vol-restore"
ISCSI_JSON = CONF_DIR + "/iscsi.json"
OLD_SUFFIX_RE = r"-pred-obnovou-\d{8}-\d{6}"


def vol_targets():
    """Disky, které jde obnovit: {zvol: (druh, název)} – disky aplikací (VM) a iSCSI disky z jejich nastavení."""
    out = {}
    pcs = [f[:-5] for f in os.listdir(VM_CONF) if f.endswith(".json") and PC_RE.match(f[:-5])] if os.path.isdir(VM_CONF) else []
    for n in (*VM_APPS, *pcs):
        c = load_json(f"{VM_CONF}/{n}.json", None)
        if isinstance(c, dict) and re.match(rf"^{NAME}/vm-{re.escape(n)}\Z", str(c.get("zvol", ""))):
            out[c["zvol"]] = ("vm", n)
    ic = load_json(ISCSI_JSON, {})
    for d in (ic.get("disks") or []) if isinstance(ic, dict) and isinstance(ic.get("disks"), list) else []:
        if isinstance(d, dict) and ISCSI_NAME.match(str(d.get("name", ""))) and NAME_RE.match(str(d.get("pool", ""))):
            out[f"{d['pool']}/iscsi-{d['name']}"] = ("iscsi", d["name"])
    return {z: v for z, v in out.items() if data_ds(z)}


def vol_backups(zvol):
    """Verze disku v zálohách na připojených poolech (zvol se stejným názvem, značka úlohy zálohy), nejnovější první."""
    base = zvol.rsplit("/", 1)[1]
    vols = []
    for l in sh(["zfs", "list", "-H", "-o", "name,archa-nas:job", "-t", "volume"])["out"].splitlines():
        n, job = (l.split("\t") + [""])[:2]
        last = n.rsplit("/", 1)[-1]
        if n != zvol and (last == base or re.match(rf"^{re.escape(base)}-pred-navratem-\d{{8}}-\d{{6}}\Z", last)) \
                and job not in ("-", "") and data_ds(n) \
                and not re.search(r"/(archa|holbox)-zalohy(/|$)", n):
            vols.append(n)
    out = []
    for v in vols:
        for l in sh(["zfs", "list", "-H", "-p", "-t", "snapshot", "-o", "name,creation,referenced", "-d", "1", v])["out"].splitlines():
            f = l.split("\t")
            if len(f) == 3 and f[1].isdigit():
                out.append({"snap": f[0], "t": int(f[1]), "size": int(f[2]) if f[2].isdigit() else 0, "pool": v.split("/")[0],
                            "older": "-pred-navratem-" in v.rsplit("/", 1)[-1]})
    return sorted(out, key=lambda x: -x["t"])


def vol_olds(zvol):
    return [{"name": l.split("\t")[0], "used": int(l.split("\t")[1]) if l.split("\t")[1].isdigit() else 0}
            for l in sh(["zfs", "list", "-H", "-p", "-o", "name,used", "-t", "volume"])["out"].splitlines()
            if "\t" in l and re.match(rf"^{re.escape(zvol)}{OLD_SUFFIX_RE}\Z", l.split("\t")[0])]


def volr_recover():
    """Obnova disku přerušená (restart, pád) – stav „running“, ale jednotka neběží: vrátit odložený původní disk."""
    st = load_json(VOLR_STATE, None)
    if not isinstance(st, dict) or st.get("state") != "running" or unit_busy(VOLR_UNIT):
        return
    zvol, old = str(st.get("zvol", "")), str(st.get("old", ""))
    msg = "Obnova byla přerušena (restart NASu?) – nic se nezměnilo."
    if old and re.match(rf"^{re.escape(zvol)}{OLD_SUFFIX_RE}\Z", old) and not sh(["zfs", "list", "-H", old])["rc"]:
        if not sh(["zfs", "list", "-H", zvol])["rc"]:
            sh(["zfs", "destroy", "-r", zvol])          # nedokončená kopie ze zálohy
        r = sh(["zfs", "rename", old, zvol])
        msg = ("Obnova byla přerušena (restart NASu?) – původní disk je vrácený." if not r["rc"]
               else "Obnova byla přerušena a původní disk se nepodařilo vrátit – zůstal jako " + old.rsplit("/", 1)[-1])
    st.update(state="fail", step=msg)
    with open(VOLR_STATE + ".tmp", "w") as f:
        json.dump(st, f, ensure_ascii=False)
    os.chmod(VOLR_STATE + ".tmp", 0o644)
    os.replace(VOLR_STATE + ".tmp", VOLR_STATE)


def op_vol_restore(q):
    act, zvol = q.get("action"), str(q.get("zvol", ""))
    volr_recover()
    if act == "state":
        return {"rc": 0, "state": load_json(VOLR_STATE, None), "busy": unit_busy(VOLR_UNIT)}
    need(zvol in vol_targets(), "neznámý disk")
    if act == "list":
        st = load_json(VOLR_STATE, None)
        return {"rc": 0, "backups": vol_backups(zvol), "olds": vol_olds(zvol), "busy": unit_busy(VOLR_UNIT),
                "state": st if isinstance(st, dict) and st.get("zvol") == zvol else None}
    if act == "drop_old":
        old = str(q.get("old", ""))
        need(old in [x["name"] for x in vol_olds(zvol)], "neznámý původní disk")
        r = sh(["zfs", "destroy", "-r", old])
        need(not r["rc"], "smazání selhalo: " + r["err"].strip()[-200:])
        return {"rc": 0}
    if act == "start":
        snap = str(q.get("snap", ""))
        b = next((x for x in vol_backups(zvol) if x["snap"] == snap), None)
        need(b, "tato verze v zálohách není (připojený disk se zálohou?)")
        need(not unit_busy(VOLR_UNIT), "obnova už běží")
        need(not unit_busy(UPDATE_UNIT), "právě běží aktualizace – počkej na její dokončení")
        pool = zvol.split("/")[0]
        avail = sh(["zfs", "get", "-Hp", "-o", "value", "available", pool])["out"].strip()
        need(avail.isdigit() and int(avail) > b["size"] * 1.05 + (256 << 20),
             "v poolu není dost místa pro obnovenou kopii – původní disk zůstává do potvrzení, uvolni místo")
        st = {"state": "running", "zvol": zvol, "snap": snap, "t": int(time.time()), "step": "Začínám…"}
        with open(VOLR_STATE, "w") as f:
            json.dump(st, f)
        os.chmod(VOLR_STATE, 0o644)
        return sh(["systemd-run", f"--unit={VOLR_UNIT}", "--collect", "--quiet", "/usr/bin/python3", os.path.abspath(__file__),
                   "vol-restore", zvol, snap])
    raise Deny("neznámá akce")


def vol_restore_run(zvol, snap):
    st = load_json(VOLR_STATE, {}) if isinstance(load_json(VOLR_STATE, {}), dict) else {}
    st.update(zvol=zvol, snap=snap, state="running")

    def step(msg, **kw):
        st.update(step=msg, **kw)
        with open(VOLR_STATE + ".tmp", "w") as f:
            json.dump(st, f, ensure_ascii=False)
        os.chmod(VOLR_STATE + ".tmp", 0o644)
        os.replace(VOLR_STATE + ".tmp", VOLR_STATE)

    def event(level, title, text):
        try:
            with open(EVENTS_IN, "a") as f:
                f.write(json.dumps({"src": "restore", "level": level, "title": title, "text": text, "t": int(time.time())},
                                   ensure_ascii=False) + "\n")
        except OSError:
            pass
    tg = vol_targets().get(zvol)
    if not tg or snap not in [x["snap"] for x in vol_backups(zvol)]:
        return step("Disk nebo verze zálohy už neexistuje.", state="fail")
    kind, n = tg
    what = f"Home Assistant ({n})" if kind == "vm" and n == "homeassistant" else \
        f"virtuální počítač {(load_json(f'{VM_CONF}/{n}.json', {}) or {}).get('title', n)}" if kind == "vm" and PC_RE.match(n) else \
        (f"aplikace {n}" if kind == "vm" else f"iSCSI disk {n}")
    unit = f"archa-vm@{n}.service" if kind == "vm" else "archa-nas-iscsi.service"
    was = unit_state(unit) in ("active", "activating")

    def start_again():
        if was:
            sh(["systemctl", "start", unit], timeout=300)
    step(f"Vypínám {what}…")
    if was:
        sh(["systemctl", "stop", unit], timeout=300)
    old = f"{zvol}-pred-obnovou-{time.strftime('%Y%m%d-%H%M%S')}"
    r = sh(["zfs", "rename", zvol, old])
    if r["rc"]:
        start_again()
        return step("Disk se nepodařilo odložit: " + r["err"].strip()[-200:], state="fail")
    refres = sh(["zfs", "get", "-H", "-o", "value", "refreservation", old])["out"].strip()
    size = next((x["size"] for x in vol_backups(zvol) if x["snap"] == snap), 0)
    step(f"Kopíruji disk ze zálohy (asi {size / 1e9:.1f} GB)…", old=old)
    ps = subprocess.Popen(["zfs", "send", snap], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    pr = subprocess.run(["zfs", "recv", "-o", "volmode=default", zvol], stdin=ps.stdout, capture_output=True, text=True)
    ps.stdout.close()
    err = ps.stderr.read().decode(errors="replace")
    if ps.wait() or pr.returncode:
        sh(["zfs", "destroy", "-r", zvol])
        sh(["zfs", "rename", old, zvol])
        start_again()
        event("bad", f"Obnova disku ({what}) se nepovedla", (err + " " + pr.stderr).strip()[-300:])
        return step("Kopírování ze zálohy selhalo – původní disk je vrácený: " + (err + " " + pr.stderr).strip()[-200:], state="fail")
    s = snap.split("@", 1)[1]
    sh(["zfs", "rename", f"{zvol}@{s}", f"{zvol}@obnoveno-{time.strftime('%Y%m%d-%H%M%S')}"])
    sh(["zfs", "set", f"refreservation={'none' if refres in ('none', '0', '-', '') else 'auto'}", zvol])
    # vlastní značky (org.archa:iscsi – podle ní web pozná iSCSI disk) a komprese z původního disku; prostá záloha je nenese
    for l in sh(["zfs", "get", "-H", "-s", "local", "-o", "property,value", "all", old])["out"].splitlines():
        prop, _, val = l.partition("\t")
        if (":" in prop and not prop.startswith("archa-nas:job")) or prop == "compression":
            sh(["zfs", "set", f"{prop}={val}", zvol])
    sh(["udevadm", "settle"])
    step(f"Spouštím {what}…")
    start_again()
    event("ok", f"Disk obnoven ze zálohy – {what}",
          f"Verze ze zálohy {s.split('_', 1)[-1].replace('_', ' ')}. Původní disk zůstal jako {old.rsplit('/', 1)[1]} – až obnovu "
          "ověříš, smaž ho (tlačítko u obnovy). Další záloha disku začne znovu celá.")
    step("Hotovo", state="ok", done=int(time.time()))


# ---------------------------------------------------------------- správce souborů (dva panely v Prohlížeči souborů)
# Kopírování / přesun / mazání běží jako uživatel sdílení nas (fileops.py přes systemd-run), ne jako root: smí jen to,
# co smí sdílení. Pomocník ověří cesty (jen uvnitř připojených datasetů datových poolů, ne snapshoty, ne cíle záloh,
# ne samotné datasety) a připraví zadání.
FILEOPS_DIR = "/run/archa-nas/fileops"
FILEOPS_PY = f"{APP}/fileops.py"
FILEOPS_ID_RE = re.compile(r"^[0-9a-f]{12}\Z")
FO_SKIP = {".zfs", ".recycle"}


def fo_dir():
    os.makedirs(FILEOPS_DIR, exist_ok=True)
    os.chown(FILEOPS_DIR, pwd.getpwnam(SMB_USER).pw_uid, 0)   # úloha (nas) zapisuje stav, web (archa) jen čte
    os.chmod(FILEOPS_DIR, 0o755)
    return FILEOPS_DIR


def fo_protected():
    """Datasety, kam správce souborů nesmí: cíle místních záloh a přijaté zálohy z jiných Holboxů (jen pro čtení)."""
    out = set()
    for j in load_json(BACKUP_JOBS, []) or []:
        if isinstance(j, dict) and j.get("type") == "local" and j.get("target_pool") and j.get("source"):
            out.add(j.get("target_dataset") or f"{j['target_pool']}/{str(j['source']).replace('/', '_')}")
    for pr in load_json(PAIRS_IN, []) or []:
        if isinstance(pr, dict) and pr.get("root"):
            out.add(str(pr["root"]))
    return out


def fo_resolve(rel, write=False):
    """„Pool2/FOTKY/2024“ → (kořen poolu, cesta v něm, absolutní cesta, dataset, jeho přípojný bod). Jen připojené
    datasety datových poolů; snapshoty (.zfs) a koš (.recycle) ne; zápis ne do cílů záloh."""
    rel = str(rel or "").strip("/")
    parts = rel.split("/")
    need(rel and "\0" not in rel and not any(x in ("", ".", "..") for x in parts), "neplatná cesta")
    need(not any(x in FO_SKIP for x in parts), "snapshoty a koš se tady neupravují")
    ds = datasets()
    roots = {n: mp for n, mp in ds.items() if "/" not in n and mp.startswith("/") and mounted_dir(mp)}
    need(parts[0] in roots, "neznámý nebo nepřipojený pool")
    root = os.path.realpath(roots[parts[0]])
    p = os.path.realpath(os.path.join(root, *parts[1:]))
    need((p == root or p.startswith(root + "/")) and os.path.isdir(p), "složka neexistuje")
    own = max(((n, os.path.realpath(mp)) for n, mp in ds.items() if mp.startswith("/") and n.split("/")[0] == parts[0]
               and (p == os.path.realpath(mp) or p.startswith(os.path.realpath(mp) + "/"))), key=lambda x: len(x[1]))
    need(mounted_dir(own[1]), "složka není připojená (zamčená šifrovaná složka?)")
    if write:
        prot = fo_protected()
        need(not any(own[0] == x or own[0].startswith(x + "/") for x in prot),
             "do zálohy se nezapisuje – je jen pro čtení, soubory z ní obnovíš stažením")
    return root, os.path.relpath(p, root) if p != root else "", p, own[0], own[1]


def fo_names(items):
    need(isinstance(items, list) and 0 < len(items) <= 5000, "nic není vybráno")
    out = []
    for n in items:
        n = str(n)
        need(n and n not in (".", "..") and "/" not in n and "\0" not in n and len(os.fsencode(n)) <= 255, "neplatné jméno")
        need(n not in FO_SKIP and not n.startswith("_holbox_hlidac"), f"„{n}“ se tady neupravuje")
        out.append(n)
    need(len(set(out)) == len(out), "položka je vybraná dvakrát")
    return out


def fo_ds_mounts(ds):
    return {os.path.realpath(mp) for mp in ds.values() if mp.startswith("/")}


def fo_trash_ds():
    """Přípojné body datasetů, které leží ve sdílení se zapnutým košem → smazání jde do koše."""
    out = set()
    for root in trash_roots().values():
        for _pre, mp in trash_dsets(root):
            out.add(os.path.realpath(mp))
    return out


def op_fileops_start(q):
    op = q.get("action")
    need(op in ("copy", "move", "delete"), "neznámá akce")
    conflict = q.get("conflict", "skip")
    need(conflict in ("skip", "overwrite", "rename"), "neznámá volba")
    names = fo_names(q.get("items"))
    sroot, srel, sabs, sds, smp = fo_resolve(q.get("src"), write=op != "copy")
    ds = datasets()
    mounts = fo_ds_mounts(ds)
    for n in names:
        a = os.path.join(sabs, n)
        need(os.path.lexists(a), f"„{n}“ už neexistuje")
        if op != "copy":
            need(a not in mounts, f"„{n}“ je samostatná složka (dataset) – přesuň nebo smaž ji na stránce Složky")
    spec = {"op": op, "conflict": conflict, "src_root": sroot, "src_rel": srel, "items": [{"name": n} for n in names],
            "src_label": q.get("src"), "user": str(q.get("user", ""))[:40]}
    paths = [os.path.join(sabs, n) for n in names]
    if op in ("copy", "move"):
        droot, drel, dabs, dds, dmp = fo_resolve(q.get("dst"), write=True)
        for n in names:
            a = os.path.join(sabs, n)
            need(not (dabs == a or dabs.startswith(a + "/")), f"složku „{n}“ nejde {'zkopírovat' if op == 'copy' else 'přesunout'} do ní samé")
            need(not (os.path.join(dabs, n) in mounts and not os.path.ismount(os.path.join(dabs, n))),
                 f"v cíli je nepřipojená složka „{n}“")
        same_dir = dabs == sabs
        need(not (same_dir and op == "move"), "zdroj a cíl je stejná složka")
        if same_dir:
            spec["conflict"] = conflict = "rename"         # kopie ve stejné složce = „… (kopie)“
        st = os.statvfs(dabs)
        spec.update(dst_root=droot, dst_rel=drel, dst_label=q.get("dst"), same_dir=same_dir,
                    same_fs=os.stat(sabs).st_dev == os.stat(dabs).st_dev, same_pool=sds.split("/")[0] == dds.split("/")[0],
                    dst_free=st.f_bavail * st.f_frsize)
        paths += [os.path.join(dabs, n) for n in names]
    else:
        tr = fo_trash_ds()
        u = str(q.get("user", ""))
        spec["trash_user"] = u if re.match(r"^[A-Za-z0-9_.-]{1,32}\Z", u) and u not in (".", "..") else "spravce"
        for it in spec["items"]:
            if smp in tr and not q.get("permanent"):
                it.update(trash=True, ds_mp=smp, trash_rel=os.path.relpath(os.path.join(sabs, it["name"]), smp))
    spec["paths"] = paths                                  # hlídač ransomwaru tyto cesty po dobu úlohy nepočítá
    d = fo_dir()
    running = [f for f in os.listdir(d) if f.endswith(".json") and not f.endswith(".spec.json")
               and unit_busy("archa-fileops-" + f[:-5])]
    need(len(running) < 4, "běží už 4 úlohy – počkej, až některá doběhne")
    jid = secrets.token_hex(6)
    with open(os.path.join(d, jid + ".spec.json"), "w", errors="backslashreplace") as f:
        json.dump(spec, f, ensure_ascii=False)
    os.chmod(os.path.join(d, jid + ".spec.json"), 0o644)
    r = sh(["systemd-run", f"--unit=archa-fileops-{jid}", "--collect", "--quiet", "-p", f"User={SMB_USER}",
            "-p", f"Group={SMB_GROUP}", "-p", f"SupplementaryGroups={SMB_USER}", "-p", "Nice=5",
            "-p", "IOSchedulingClass=best-effort", "-p", "IOSchedulingPriority=5", "-p", "NoNewPrivileges=yes",
            "-p", "ProtectSystem=strict", "-p", "ReadWritePaths=" + " ".join(sorted({sroot, d} | ({spec['dst_root']} if op != 'delete' else set()))),
            "/usr/bin/python3", FILEOPS_PY, "run", jid])
    need(r["rc"] == 0, "úlohu nejde spustit: " + (r["err"] or r["out"]).strip()[-200:])
    for _ in range(30):                                    # web hned potom čte stav
        if os.path.exists(os.path.join(d, jid + ".json")):
            break
        time.sleep(0.1)
    return {"rc": 0, "id": jid}


def op_fileops_list(q):
    d = FILEOPS_DIR
    out = []
    try:
        files = [f for f in os.listdir(d) if f.endswith(".json") and not f.endswith(".spec.json")]
    except OSError:
        files = []
    now_ = time.time()
    for f in files:
        jid = f[:-5]
        if not FILEOPS_ID_RE.match(jid):
            continue
        s = load_json(os.path.join(d, f), None)
        if not isinstance(s, dict):
            continue
        if s.get("state") in ("scanning", "running") and not unit_busy("archa-fileops-" + jid):
            s = load_json(os.path.join(d, f), s)            # úloha mohla mezitím zapsat konec a skončit – přečíst znovu
            if s.get("state") in ("scanning", "running"):
                s["state"], s["error"] = "error", s.get("error") or "úloha se nečekaně ukončila"
        if s.get("ended") and now_ - s["ended"] > 86400:
            continue
        s.pop("paths", None)
        out.append(s)
    out.sort(key=lambda x: -x.get("started", 0))
    return {"rc": 0, "jobs": out[:30]}


def op_fileops_cancel(q):
    jid = str(q.get("id", ""))
    need(FILEOPS_ID_RE.match(jid), "neznámá úloha")
    open(os.path.join(fo_dir(), jid + ".cancel"), "w").close()
    return {"rc": 0}


def op_fileops_clear(q):
    """Odebrat doběhlé úlohy ze seznamu (jedna, nebo všechny hotové)."""
    jid = str(q.get("id", ""))
    need(not jid or FILEOPS_ID_RE.match(jid), "neznámá úloha")
    n = 0
    try:
        files = os.listdir(FILEOPS_DIR)
    except OSError:
        return {"rc": 0, "removed": 0}
    for f in files:
        k = f.split(".")[0]
        if not FILEOPS_ID_RE.match(k) or (jid and k != jid) or unit_busy("archa-fileops-" + k):
            continue
        try:
            os.remove(os.path.join(FILEOPS_DIR, f))
            n += 1
        except OSError:
            pass
    return {"rc": 0, "removed": n}


def op_fileops_quick(q):
    """Přejmenovat / nová složka – hned, jako uživatel sdílení nas."""
    act = q.get("action")
    need(act in ("rename", "mkdir"), "neznámá akce")
    root, rel, absd, _ds, _mp = fo_resolve(q.get("path"), write=True)
    new = str(q.get("new") if act == "rename" else q.get("name") or "").strip()
    need(new and new not in (".", "..") and "/" not in new and "\0" not in new and len(os.fsencode(new)) <= 255
         and not new.startswith("_holbox_hlidac") and new not in FO_SKIP and not new.startswith(".holbox-"), "neplatné jméno")
    arg = {"op": act, "root": root, "rel": rel}
    if act == "rename":
        old = fo_names([q.get("name")])[0]
        need(os.path.join(absd, old) not in fo_ds_mounts(datasets()),
             "je to samostatná složka (dataset) – přejmenuj ji na stránce Složky")
        arg.update(name=old, new=new)
    else:
        arg["name"] = new
    nas = pwd.getpwnam(SMB_USER)
    p = subprocess.run(["/usr/bin/python3", FILEOPS_PY, "quick", json.dumps(arg)], capture_output=True, text=True, timeout=60,
                       user=nas.pw_uid, group=grp.getgrnam(SMB_GROUP).gr_gid, extra_groups=[nas.pw_gid], cwd="/")
    try:
        r = json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise Deny((p.stderr or "akce se nepovedla").strip()[-200:])
    need("ok" in r, r.get("err") or "akce se nepovedla")
    return {"rc": 0, "name": r["ok"]["name"]}


# ---------------------------------------------------------------- odkazy ke sdílení (server odkazy.py běží jako `nas`)
LINKS_DIR = ROOT_STATE + "/odkazy"
LINKS_CONF = LINKS_DIR + "/odkazy.json"            # root:nas 0640 – server odkazů jen čte
LINKS_SDIR = "/var/lib/archa-nas-odkazy"           # počitadla a upozornění zapisuje server
LINKS_STATE, LINKS_EVENTS = LINKS_SDIR + "/stav.json", LINKS_SDIR + "/udalosti.jsonl"
LINKS_ID_RE = re.compile(r"^[A-Za-z0-9_-]{20,40}\Z")
LINKS_PORT, FUNNEL_PORT = 8091, 8443
LINKS_DAYS = (0, 1, 3, 7, 14, 30, 90, 365)


def links_load():
    d = load_json(LINKS_CONF, {})
    return d if isinstance(d, dict) and isinstance(d.get("links"), list) else {"links": []}


def links_save(d):
    gid = grp.getgrnam(SMB_USER).gr_gid
    os.makedirs(LINKS_DIR, exist_ok=True)
    os.chown(LINKS_DIR, 0, gid)
    os.chmod(LINKS_DIR, 0o750)
    tmp = LINKS_CONF + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o640)
    with os.fdopen(fd, "w", errors="backslashreplace") as f:
        json.dump(d, f, ensure_ascii=False)
    os.chown(tmp, 0, gid)
    os.chmod(tmp, 0o640)
    os.replace(tmp, LINKS_CONF)


def links_target(path, kind):
    """Sdílená položka → (kořen poolu, absolutní cesta, zobrazovaná cesta). Schránka jen do složky, kam se smí psát."""
    path = str(path or "").strip("/")
    if kind == "up":
        root, rel, p, _ds, _mp = fo_resolve(path, write=True)
        return root, p, path
    try:
        root, rel, p, _ds, _mp = fo_resolve(path)
        return root, p, path
    except Deny:
        parent, _, name = path.rpartition("/")
        need(parent and name and name not in FO_SKIP and not name.startswith(("_holbox_hlidac", ".")), "soubor nebo složka neexistuje")
        root, rel, d, _ds, _mp = fo_resolve(parent)
        p = os.path.join(d, name)
        need(os.path.isfile(p) and not os.path.islink(p), "soubor nebo složka neexistuje")
        return root, p, path


def links_mnt(p, ds):
    """Přípojný bod složky (datasetu), ve které cíl odkazu leží – "" = neznámý."""
    p = os.path.realpath(p) if p else ""
    return max((os.path.realpath(mp) for mp in ds.values() if mp.startswith("/") and mp != "/"
                and (p == os.path.realpath(mp) or p.startswith(os.path.realpath(mp) + "/"))), key=len, default="")


def links_locked(x):
    """Složka odkazu teď není připojená (zamčená šifrovaná složka) – odkaz platí, ale soubory nejsou dostupné."""
    return bool(x.get("mnt")) and os.path.isdir(x["mnt"]) and not os.path.ismount(x["mnt"])


def links_pw(pw):
    salt = secrets.token_bytes(16)
    return "pbkdf2$200000$" + salt.hex() + "$" + hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 200000).hex()


def funnel_state():
    if not shutil.which("tailscale"):
        return {"installed": False, "running": False, "on": False}
    st = ts_status()
    run = st.get("BackendState") == "Running"
    dns = str((st.get("Self") or {}).get("DNSName") or "").rstrip(".")
    on = False
    if run:
        p = sh(["tailscale", "funnel", "status", "--json"], timeout=15)
        try:
            cfg = json.loads(p["out"] or "{}")
        except ValueError:
            cfg = {}
        on = any(k.endswith(f":{FUNNEL_PORT}") and v for k, v in (cfg.get("AllowFunnel") or {}).items())
    return {"installed": True, "running": run, "on": on, "dns": dns,
            "base": f"https://{dns}:{FUNNEL_PORT}" if dns and on else ""}


def op_links(q):
    a = q.get("action")
    if a == "list":
        d, st, now = links_load(), load_json(LINKS_STATE, {}), time.time()
        out, ds = [], datasets()
        old = [x for x in d["links"] if "mnt" not in x]           # odkazy z verzí do 1.72.5: doplnit přípojný bod jejich složky
        for x in old:
            x["mnt"] = links_mnt(x.get("abs", ""), ds)
        if old:
            links_save(d)
        for x in d["links"]:
            c = st.get(x["id"], {}) if isinstance(st, dict) else {}
            y = {k: v for k, v in x.items() if k not in ("pw", "abs", "root", "mnt")}
            y.update(has_pw=bool(x.get("pw")), dl=c.get("dl", 0), up_files=c.get("up_files", 0), up_bytes=c.get("up_bytes", 0),
                     av_hits=c.get("av_hits", 0), av_skip=c.get("av_skip", 0),
                     last=c.get("last"), exists=os.path.lexists(x.get("abs", "")) or links_locked(x),
                     locked=links_locked(x),
                     expired=bool(x.get("exp") and now > x["exp"]),
                     used_up=bool(x["kind"] == "down" and x.get("max_dl") and c.get("dl", 0) >= x["max_dl"]))
            out.append(y)
        return {"rc": 0, "links": out, "funnel": funnel_state(), "server": unit_busy("archa-nas-odkazy"), "av": av_state(d)}
    if a == "create":
        kind = q.get("kind")
        need(kind in ("down", "up"), "neznámý druh odkazu")
        root, p, shown = links_target(q.get("path"), kind)
        name = str(q.get("name") or "").strip()[:80] or os.path.basename(p)
        days = int(q.get("days") or 0)
        need(days in LINKS_DAYS, "neplatná platnost")
        pw = str(q.get("pw") or "")
        need(not pw or 4 <= len(pw) <= 128, "heslo musí mít aspoň 4 znaky")
        def num(k, hi):
            try:
                v = int(q.get(k) or 0)
            except (TypeError, ValueError):
                raise Deny("neplatné číslo")
            need(0 <= v <= hi, "neplatné číslo")
            return v
        d = links_load()
        need(len(d["links"]) < 300, "odkazů je moc – smaž nepotřebné")
        x = {"id": secrets.token_urlsafe(18), "kind": kind, "name": name, "path": shown, "root": root, "abs": p, "mnt": links_mnt(p, datasets()),
             "dir": os.path.isdir(p), "created": int(time.time()), "by": str(q.get("user") or "")[:64],
             "exp": int(time.time()) + days * 86400 if days else 0, "pw": links_pw(pw) if pw else "", "enabled": True}
        if kind == "down":
            x["max_dl"] = num("max_dl", 100000)
        else:
            x["max_total"] = num("max_total_gb", 100000) * 10 ** 9
            x["max_file"] = num("max_file_gb", 100000) * 10 ** 9
        d["links"].append(x)
        links_save(d)
        sh(["systemctl", "start", "archa-nas-odkazy"], timeout=30)
        return {"rc": 0, "id": x["id"]}
    if a in ("set", "delete"):
        lid = str(q.get("id") or "")
        need(LINKS_ID_RE.match(lid), "neplatný odkaz")
        d = links_load()
        x = next((y for y in d["links"] if y["id"] == lid), None)
        need(x, "odkaz neexistuje")
        if a == "delete":
            d["links"] = [y for y in d["links"] if y["id"] != lid]
        else:
            x["enabled"] = bool(q.get("enabled"))
        links_save(d)
        return {"rc": 0}
    if a in ("av_on", "av_off"):
        d = links_load()
        d["av"] = a == "av_on"
        links_save(d)
        if a == "av_off":                             # paměť zpátky – balíčky zůstanou, zapnutí je pak hned
            sh(["systemctl", "disable", "--now", "clamav-daemon.service", "clamav-freshclam.service"], timeout=60)
            sh(["systemctl", "disable", "--now", "clamav-freshclam-once.timer", "clamav-freshclam-once.service"], timeout=30)   # jinak by stahoval dál
            return {"rc": 0, "av": av_state(d)}
        if not unit_busy(AV_INSTALL_UNIT):
            sh(["systemd-run", f"--unit={AV_INSTALL_UNIT}", "--collect", "--quiet", "/bin/sh", "-c", AV_SCRIPT], timeout=30)
        return {"rc": 0, "av": av_state(d)}
    if a in ("funnel_on", "funnel_off"):
        f = funnel_state()
        need(f["installed"] and f["running"], "nejdřív zapni vzdálený přístup (Tailscale)")
        if a == "funnel_off":
            sh(["tailscale", "funnel", f"--https={FUNNEL_PORT}", "off"], timeout=30)
            return {"rc": 0, **funnel_state()}
        p = sh(["tailscale", "funnel", "--bg", "--yes", f"--https={FUNNEL_PORT}", f"http://127.0.0.1:{LINKS_PORT}"], timeout=40)
        txt = (p.get("out") or "") + (p.get("err") or "")
        m = re.search(r"https://login\.tailscale\.com/\S+", txt)
        f = funnel_state()
        if not f["on"]:
            return {"rc": 0, **f, "enable_url": m.group(0) if m else "", "msg": txt.strip()[-400:]}
        return {"rc": 0, **f}
    raise Deny("neznámá akce")


# antivirus pro schránky (ClamAV): instaluje se až po zapnutí; server odkazů posílá clamd obsah souboru (INSTREAM),
# clamd tak nepotřebuje práva ke sdíleným složkám
AV_INSTALL_UNIT = "archa-nas-av-install"
AV_LOG = "/var/log/archa-nas-av-install.log"
AV_CONF = "/etc/clamav/clamd.conf"
AV_SET = (("MaxFileSize", "2000M"), ("MaxScanSize", "2000M"), ("StreamMaxLength", "2000M"), ("ConcurrentDatabaseReload", "no"))
AV_SCRIPT = (f"exec >{AV_LOG} 2>&1; set -e; "
             "if ! command -v clamd >/dev/null; then "
             "apt-get -o DPkg::Lock::Timeout=300 update; "
             "DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=300 install -y --no-install-recommends clamav-daemon clamav-freshclam; fi; "
             + "".join(f"if grep -q '^{k} ' {AV_CONF}; then sed -i 's/^{k} .*/{k} {v}/' {AV_CONF}; else echo '{k} {v}' >> {AV_CONF}; fi; " for k, v in AV_SET)
             + "systemctl stop clamav-freshclam.service || true; "
             "ls /var/lib/clamav/daily.c[lv]d >/dev/null 2>&1 || freshclam --stdout; "
             "systemctl enable clamav-freshclam.service clamav-daemon.service; "
             # Debian zapíná i clamav-freshclam-once.timer – souběh se službou freshclam končí chybou zámku logu
             "systemctl disable --now clamav-freshclam-once.timer 2>/dev/null || true; "
             "systemctl disable clamav-freshclam-once.service 2>/dev/null || true; "     # Debian ji zapíná i pro start systému
             "systemctl reset-failed clamav-freshclam-once.service 2>/dev/null || true; "
             "systemctl restart clamav-freshclam.service; systemctl restart clamav-daemon.service; "
             "for i in $(seq 120); do [ -S /run/clamav/clamd.ctl ] && break; sleep 2; done; echo HOTOVO")


def av_state(d=None):
    d = d if d is not None else links_load()
    inst = bool(shutil.which("clamd"))
    db = [f"/var/lib/clamav/{n}" for n in ("daily.cld", "daily.cvd") if os.path.exists(f"/var/lib/clamav/{n}")]
    out = {"on": bool(d.get("av")), "installed": inst, "installing": unit_busy(AV_INSTALL_UNIT),
           "running": unit_busy("clamav-daemon"), "ready": os.path.exists("/run/clamav/clamd.ctl") and unit_busy("clamav-daemon"),
           "db": int(max(os.path.getmtime(x) for x in db)) if db else 0}
    if out["on"] and not out["installing"] and not out["ready"] and os.path.exists(AV_LOG):
        out["log"] = open(AV_LOG, errors="replace").read()[-800:]
    return out


def links_events():
    """Upozornění serveru odkazů (přijaté soubory, stažení) – předá je op_events_take."""
    if not os.path.exists(LINKS_EVENTS):
        return []
    work = f"{LINKS_EVENTS}.work-{secrets.token_hex(4)}"
    try:
        os.replace(LINKS_EVENTS, work)
        time.sleep(0.05)
        lines = open(work, errors="replace").read().splitlines()[-200:]
        os.remove(work)
    except OSError:
        return []
    return lines


# ---------------------------------------------------------------- záloha nastavení na poolech (cfgpool.py)

def cfg_mounts(writable=True):
    """{pool: přípojný bod kořene} – připojené datové pooly. writable: jen ty, kam se zálohy nastavení ukládají
    (ne cíle místních záloh – ty přijímají zfs receive a bývají odpojené –, ne pooly jen pro čtení)."""
    tgt = set()
    if writable:
        tgt = {j.get("target_pool") for j in load_json(BACKUP_JOBS, []) if isinstance(j, dict) and j.get("type") == "local"}
    out = {}
    for p in pools():
        if p in tgt:
            continue
        v = sh(["zfs", "get", "-H", "-o", "value", "mountpoint,mounted,readonly", p])["out"].split("\n")
        if len(v) >= 3 and v[1] == "yes" and (v[2] == "off" or not writable) and mounted_dir(v[0]):
            out[p] = v[0]
    return out


def op_cfgpool(q):
    """Záloha nastavení na poolech: key (heslo správce → zabalit klíč) · state · save · list · open."""
    import cfgpool as CP
    a = q.get("action")
    try:
        if a == "key":
            return {"rc": 0, "changed": CP.set_password(str(q.get("password") or ""))}
        if a == "state":
            return {"rc": 0, "key": CP.has_key(), "targets": sorted(cfg_mounts())}
        if a == "save":
            data = base64.b64decode(str(q.get("data") or ""))
            need(0 < len(data) <= 16 * 1024 * 1024, "neplatná záloha")
            m = q.get("meta") if isinstance(q.get("meta"), dict) else {}
            strl = lambda v: [str(x)[:80] for x in v[:200]] if isinstance(v, list) else []
            meta = {"t": float(m.get("t") or time.time()), "created": str(m.get("created", ""))[:40],
                    "version": str(m.get("version", ""))[:20], "hostname": str(m.get("hostname", ""))[:64],
                    "nas_id": str(m.get("nas_id", ""))[:40], "fp": str(m.get("fp", ""))[:64],
                    "pools": strl(m.get("pools")), "shares": strl(m.get("shares")), "users": strl(m.get("users"))}
            if not CP.has_key():
                return {"rc": 0, "saved": [], "errors": {}, "nokey": True}
            only = q.get("pools") if isinstance(q.get("pools"), list) else None
            saved, errs = [], {}
            for p, mp in cfg_mounts().items():
                if only is not None and p not in only:
                    continue
                try:
                    CP.save(mp, data, meta)
                    saved.append(p)
                except (CP.Bad, OSError) as e:
                    errs[p] = str(e)
            return {"rc": 0, "saved": saved, "errors": errs}
        if a == "list":
            items = []
            for p, mp in cfg_mounts(writable=False).items():
                for x in CP.listing(mp):
                    items.append(dict(x, pool=p))
            return {"rc": 0, "items": items}
        if a == "open":
            mps = cfg_mounts(writable=False)
            need(q.get("pool") in mps, "pool se zálohou není připojený")
            data, meta = CP.open_backup(mps[q["pool"]], str(q.get("name") or ""), str(q.get("password") or ""))
            return {"rc": 0, "data": base64.b64encode(data).decode(), "meta": meta}
    except CP.Bad as e:
        raise Deny(str(e))
    need(False, "neznámá akce")


OPS = {"cmd": op_cmd, "apply_shares": op_apply_shares, "snap_unmount": op_snap_unmount, "videothumbs": op_videothumbs, "share_perms": op_share_perms, "passdb_export": op_passdb_export,
       "passdb_import": op_passdb_import, "hostname": op_hostname, "timezone": op_timezone, "tls": op_tls, "net_apply": op_net_apply,
       "net_confirm": op_net_confirm, "net_revert": op_net_revert, "backup_run": op_backup_run, "backup_key": op_backup_key, "factory_cleanup": op_factory_cleanup,
       "backup_test": op_backup_test, "backup_ntfs_format": op_backup_ntfs_format, "update_install": op_update_install, "snap_restore": op_snap_restore, "log": op_log, "logs": op_logs, "log_retention": op_log_retention,
       "trash_list": op_trash_list, "trash_items": op_trash_items, "trash_empty": op_trash_empty, "events_take": op_events_take,
       "power": op_power, "zfs_rebuild": op_zfs_rebuild, "mok_state": op_mok_state, "mok_import": op_mok_import, "maint_set": op_maint_set, "spindown_info": op_spindown_info, "spindown_set": op_spindown_set, "trim_info": op_trim_info, "trim_set": op_trim_set, "trim_run": op_trim_run, "trim_usbtest": op_trim_usbtest, "disk_locate": op_disk_locate, "space_scan": op_space_scan, "space_view": op_space_view,
       "powerplan_info": op_powerplan_info, "powerplan_set": op_powerplan_set, "powerplan_test": op_powerplan_test,
       "vm": op_vm, "pc": op_pc, "iso": op_iso, "net_bridge": op_net_bridge, "owner_prepare": op_owner_prepare,
       "update_rollback": op_update_rollback, "bootenv": op_bootenv,
       "vm_backup": op_vm_backup, "vm_restore": op_vm_restore, "app": op_app, "app_env": op_app_env, "dlna": op_dlna,
       "ups_apply": op_ups_apply, "ups_cmd": op_ups_cmd, "ups_sim": op_ups_sim,
       "iscsi_apply": op_iscsi_apply, "iscsi_status": op_iscsi_status, "iscsi_create": op_iscsi_create,
       "iscsi_resize": op_iscsi_resize, "iscsi_destroy": op_iscsi_destroy,
       "tailscale": op_tailscale, "pair_accept": op_pair_accept, "pair_in_remove": op_pair_in_remove, "pair_pin": op_pair_pin, "pair_view": op_pair_view, "hlidac": op_hlidac, "find": op_find, "ftp": op_ftp, "ad": op_ad, "backup_view": op_backup_view,
       "enc_create": op_enc_create, "enc_unlock": op_enc_unlock, "enc_lock": op_enc_lock, "enc_password": op_enc_password,
       "enc_auto": op_enc_auto, "enc_info": op_enc_info, "rescue": op_rescue, "enc_unguard": op_enc_unguard, "vol_restore": op_vol_restore,
       "fileops_start": op_fileops_start, "fileops_list": op_fileops_list, "fileops_cancel": op_fileops_cancel,
       "fileops_clear": op_fileops_clear, "fileops_quick": op_fileops_quick,
       "cloud_check": op_cloud_check, "cloud_set": op_cloud_set, "cloud_drop": op_cloud_drop, "cloud_purge": op_cloud_purge, "cloud_view": op_cloud_view, "links": op_links, "cfgpool": op_cfgpool}


def handle(q):
    op = OPS.get(q.get("op"))
    need(op, "neznámá operace")
    return op(q)


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            # jen web (uživatel archa) nebo root – ověřeno jádrem přes SO_PEERCRED
            _pid, uid, _gid = struct.unpack("3i", self.request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            if uid != 0 and pwd.getpwuid(uid).pw_name != WEB_USER:
                raise Deny("nepovolený volající")
            q = json.loads(self.rfile.readline(16 * 1024 * 1024) or b"{}")
            res = handle(q)
        except Deny as e:
            res = {"error": str(e)}
            print("odmítnuto:", e, flush=True)
        except Exception as e:  # noqa – chyba operace, ne pádu pomocníka
            res = {"error": f"{type(e).__name__}: {e}"}
        self.wfile.write(json.dumps(res).encode() + b"\n")


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


SNAP_EXPIRE_CONF = "/etc/modprobe.d/zz-archa-nas-snapshot.conf"


def snap_expire_off():
    """Připojené snapshoty (.zfs/snapshot/…) ZFS sám neodpojuje. Automatické odpojení po 5 min (zfs_expire_snapshot)
    se v ZFS 2.3 při souběžném odpojení více snapshotů zablokuje (umount ↔ zámek snapshotů) – zamrzne NFS i restart.
    Snapshot se odpojí při smazání (plán snapshotů) nebo vypnutí NASu."""
    try:
        if not os.path.exists(SNAP_EXPIRE_CONF):
            with open(SNAP_EXPIRE_CONF, "w") as f:
                f.write("# Holbox NAS: snapshoty se automaticky neodpojují (zablokování ZFS při souběžném odpojení)\noptions zfs zfs_expire_snapshot=0\n")
        with open("/sys/module/zfs/parameters/zfs_expire_snapshot", "w") as f:
            f.write("0")
    except OSError as e:
        print("snap_expire_off:", e, file=sys.stderr, flush=True)


def main():
    if sys.argv[1:2] == ["vol-restore"] and len(sys.argv) == 4:   # na pozadí z op_vol_restore (systemd-run)
        vol_restore_run(sys.argv[2], sys.argv[3])
        return
    if sys.argv[1:2] == ["trash-purge"]:              # z hodinového časovače snapshotů: smazat z košů starší než N dní
        print(json.dumps(op_trash_empty({"days": trash_days()})))
        return
    path = sys.argv[1] if len(sys.argv) > 1 else SOCK
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        os.remove(path)
    srv = Server(path, Handler)
    try:
        gid = grp.getgrnam(WEB_GROUP).gr_gid
        os.chown(os.path.dirname(path), 0, gid)
        os.chmod(os.path.dirname(path), 0o750)
        os.chown(path, 0, gid)
    except KeyError:
        pass
    os.chmod(path, 0o660)
    snap_expire_off()
    threading.Thread(target=enc_startup, daemon=True).start()   # šifrované složky po startu (auto odemčení / upozornění)
    srv.serve_forever()


if __name__ == "__main__":
    main()
