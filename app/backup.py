#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – zálohovací úlohy (volá archa-nas-backup.timer á 5 min a tlačítko „Spustit teď“).

Úlohy v /etc/mininas/backup.json, stav v /var/lib/mininas/backup-state.json, logy /var/log/archa-nas-backup/<id>.log.
Typy cíle:
  local – jiný pool v tomto NASu (např. USB disk s poolem ZALOHA): zfs send/recv, verze = snapshoty na cíli
  ssh   – jiný NAS se ZFS přes SSH (zfs recv na cíli), verze = snapshoty na cíli
  rsync – libovolný server přes SSH (rsync, zrcadlo bez verzí)
  ntfs  – externí disk s NTFS (čitelný ve Windows): rsync do složky na verzi, nezměněné soubory = pevné odkazy
          na minulou verzi; disk se připojí jen na dobu zálohy (/run/archa-nas/zaloha/<id>)
  b2    – cloud Backblaze B2: restic (šifruje už v NASu, nahraje jen změněné bloky, každá verze úplná), verze
          = snapshoty resticu (denní + měsíční), tajné údaje v /etc/archa-nas/cloud (cloudb2.py)
Odpojitelný cíl (detach): pool na USB se po záloze odpojí (zpool export) a před zálohou sám naimportuje,
disk NTFS se po záloze i „vysune“ (pak ho jde bezpečně vytáhnout). Chybí-li v čase zálohy, úloha počká,
až se disk připojí (kontrola á 5 min + udev při zapojení → `backup.py plugged`).
Zdroj se vždy nejdřív vyfotí snapshotem zaloha-<id>_<čas> → záloha je konzistentní i při zápisu.
Použití: backup.py due | backup.py plugged | backup.py run <id>
"""
import fcntl
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta

JOBS = "/etc/mininas/backup.json"
STATE = "/var/lib/archa-nas/backup-state.json"   # root zapisuje, web jen čte
LOGDIR = "/var/log/archa-nas-backup"
EVENTS_IN = "/var/lib/archa-nas/events-in.jsonl"
PAIR_RX = re.compile(r"^[^/]+/(?:archa|holbox)-zalohy(/|$)")     # zálohy ze spárovaných Holboxů (párování 1.47.0)
KEYDIR = "/etc/archa-nas/backup_ssh"
KEY = KEYDIR + "/id_ed25519"
FMT = "%Y-%m-%d_%H-%M-%S"
MNT_DIR = "/run/archa-nas/zaloha"
CLOUD_SRC = "/run/archa-nas/zaloha-cloud"                # cloud: stálá cesta zdroje pro restic (bind snapshotu)
CLOUD_HIST = "/var/lib/archa-nas/cloud-usage.json"     # cloud: velikost zálohy v B2 v čase (graf, odhad ceny)
NTFS_ROOT = "Holbox-zaloha"
NTFS_ROOT_OLD = "Archa-zaloha"                          # název složky před přejmenováním – při záloze se přejmenuje
VER_RE = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}\Z")
PARTIAL = ".nedokonceno"
WAIT_WARN = 3 * 86400            # odpojitelný disk chybí déle → jednou upozornit


def load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def set_state(jid, **kw):
    """Stav úlohy – zapisuje se pod zámkem (víc úloh může běžet zároveň)."""
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        st = load(STATE, {})
        st.setdefault(jid, {}).update(kw)
        save(STATE, st)


def event(level, title, text="", force=False):
    with open(EVENTS_IN, "a") as f:
        f.write(json.dumps({"src": "backup", "level": level, "title": title, "text": text, "t": int(time.time()), "force": force},
                           ensure_ascii=False) + "\n")



def close_views(pool):
    """Odpojí verze zálohy otevřené v „Procházet a obnovit“ (jen pro čtení) uvnitř poolu – blokovaly by export i mazání."""
    base = "/run/archa-nas/zalohy-prohlizeni/"
    for line in reversed(open("/proc/self/mounts").read().splitlines()):
        f = line.split()
        if len(f) > 2 and f[2] == "zfs" and f[1].startswith(base) and f[0].startswith(pool + "/"):
            if subprocess.run(["umount", f[1]], capture_output=True).returncode == 0:
                try:
                    os.rmdir(f[1])
                except OSError:
                    pass

class Fail(Exception):
    pass


class Job:
    def __init__(self, job, log):
        self.j, self.log = job, log
        self.snap_prefix = f"zaloha-{job['id']}_"
        self.sent = []                 # datasety, jejichž snapshot už cíl přijal (při chybě je ve zdroji nemazat)
        self.binds = []                # cloud: bind mounty snapshotu zdroje (stálá cesta pro restic)

    def say(self, msg):
        self.log.write(f"{datetime.now():%F %T} {msg}\n")
        self.log.flush()

    # ---- spouštění příkazů: lokálně nebo na cíli přes SSH
    def ssh_base(self):
        j = self.j
        return ["ssh", "-i", KEY, "-p", str(j.get("port") or 22), "-o", "BatchMode=yes", "-o", "ConnectTimeout=15",
                "-o", "StrictHostKeyChecking=accept-new", "-o", f"UserKnownHostsFile={KEYDIR}/known_hosts",
                f"{j.get('user') or 'root'}@{j['host']}"]

    def local(self, *args, check=True):
        p = subprocess.run(list(args), capture_output=True, text=True, errors="replace")
        if check and p.returncode:
            raise Fail(f"{' '.join(args[:3])}: {(p.stderr or p.stdout).strip()}")
        return p.stdout

    def remote(self, *args, check=True):
        if self.j["type"] == "local":
            return self.local(*args, check=check)
        p = subprocess.run(self.ssh_base() + [" ".join(shlex.quote(a) for a in args)], capture_output=True, text=True, errors="replace")
        if check and p.returncode:
            raise Fail(f"cíl {self.j['host']}: {(p.stderr or p.stdout).strip()}")
        return p.stdout

    # ---- ZFS
    def target_root(self):
        j = self.j
        if j["type"] == "local":
            return j.get("target_dataset") or f"{j['target_pool']}/{j['source'].replace('/', '_')}"
        return j["target_dataset"]

    def tsnaps(self, ds):
        out = self.remote("zfs", "list", "-H", "-o", "name", "-t", "snapshot", "-d", "1", "-s", "creation", ds, check=False)
        return [l.split("@", 1)[1] for l in out.split() if "@" + self.snap_prefix in l]

    def texists(self, ds):
        return self.remote("zfs", "list", "-H", "-o", "name", ds, check=False).strip() == ds

    def own_target(self, tgt, src_datasets):
        """Cíl bez společného snapshotu smí úloha přepsat, jen když je prokazatelně její nedokončená první záloha:
        úloha ještě nikdy neskončila úspěchem, v celém podstromu cíle jsou jen snapshoty této úlohy a právě
        jedna verze, každý dataset podstromu odpovídá datasetu zdroje a značka úlohy (je-li) je naše."""
        st = load(STATE, {}).get(self.j["id"]) or {}
        if st.get("last_ok") or "bytes" in st:     # „bytes“ zapisuje jen úspěšný běh (i ve verzích před last_ok)
            return False
        src, troot = self.j["source"], self.target_root()
        out = self.remote("zfs", "list", "-H", "-o", "name,archa-nas:job", "-r", "-t", "filesystem,volume,snapshot", tgt,
                          check=False)
        rows = [l.split("\t") for l in out.splitlines() if l.strip()]
        if not rows or any(len(r) != 2 for r in rows):
            return False
        names = set()
        for name, mark in rows:
            if mark not in ("-", "", self.j["id"]):
                return False                       # značka jiné úlohy
            if "@" in name:
                snap = name.split("@", 1)[1]
                if not snap.startswith(self.snap_prefix):
                    return False                   # cizí snapshot → cizí data
                names.add(snap)
            elif src + name[len(troot):] not in src_datasets or not (name == troot or name.startswith(troot + "/")):
                return False                       # dataset, který ze zdroje nepochází
        return len(names) == 1                     # bez snapshotu = třeba ručně založený dataset s daty → nesahat

    def diverged(self, tgt):
        """Cíl patří této úloze (značka úlohy, jen její snapshoty), úloha už dřív zálohovala úspěšně – jen zdroj
        mezitím ztratil společný snapshot (návrat ke staršímu snapshotu). Pak se cíl smí odložit (přejmenovat)."""
        st = load(STATE, {}).get(self.j["id"]) or {}
        if not st.get("last_ok"):
            return False
        # stejný tvar příkazu jako own_target – spárovaný Holbox (archa-prijem) jiné dotazy nepovolí
        out = self.remote("zfs", "list", "-H", "-o", "name,archa-nas:job", "-r", "-t", "filesystem,volume,snapshot", tgt,
                          check=False)
        rows = dict(l.split("\t", 1) for l in out.splitlines() if l.count("\t") == 1)
        snaps = [n for n in rows if n.startswith(tgt + "@")]
        return rows.get(tgt) == self.j["id"] and bool(snaps) and all(n.startswith(f"{tgt}@{self.snap_prefix}") for n in snaps)

    def recreated(self, ds, tsnaps):
        """Zdrojová složka vznikla až po poslední verzi na cíli → byla smazána a založena znovu (ne vrácena ke staršímu
        snapshotu). Čas verze se čte z názvu snapshotu (…_RRRR-MM-DD_HH-MM-SS) – spárovaný Holbox jiné dotazy nepovolí."""
        m = re.search(r"(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})$", (tsnaps or [""])[-1])
        cr = self.local("zfs", "get", "-Hp", "-o", "value", "creation", ds, check=False).strip()
        if not m or not cr.isdigit():
            return False
        return int(cr) > datetime.strptime(m.group(1), "%Y-%m-%d_%H-%M-%S").timestamp()

    def import_target(self):
        """Cílový pool na USB disku: není-li naimportovaný, naimportovat (bez připojení složek)."""
        pool = self.j["target_pool"]
        if pool in imported_pools():
            return
        ids = importable_ids(pool)
        if not ids:
            raise Fail(f"cílový pool {pool} není připojen – zapoj USB disk se zálohou" +
                       ("" if self.j.get("detach") else " a importuj ho (Úložiště a disky)"))
        if len(ids) > 1:
            raise Fail(f"k importu je víc poolů s názvem {pool} – připoj jen disk se zálohou")
        self.local("zpool", "import", "-d", "/dev/disk/by-id", "-N", ids[0])
        self.imported = True
        self.say(f"cílový pool {pool} naimportován")

    def zfs_backup(self, snap):
        j, src, troot = self.j, self.j["source"], self.target_root()
        if j["type"] == "local":
            self.import_target()
            close_views(self.j["target_pool"])      # otevřená verze v „Procházet a obnovit“ by blokovala mazání starých verzí
        parent = troot.rsplit("/", 1)[0] if "/" in troot else None
        if parent and not self.texists(parent):
            self.remote("zfs", "create", "-p", parent)
        # i zvoly (disky virtuálních strojů, iSCSI); zálohy, které sem uložil jiný Holbox, se dál neposílají
        rows = [l.split("\t") for l in self.local("zfs", "list", "-H", "-o", "name,type", "-r", "-t", "filesystem,volume", src).splitlines()]
        datasets = [r[0] for r in rows if len(r) == 2 and not PAIR_RX.match(r[0])]
        volumes = {r[0] for r in rows if len(r) == 2 and r[1] == "volume"}
        total = 0
        for ds in datasets:
            tgt = troot + ds[len(src):]
            have = self.tsnaps(tgt) if self.texists(tgt) else None
            srcsnaps = [l.split("@", 1)[1] for l in self.local("zfs", "list", "-H", "-o", "name", "-t", "snapshot", "-d", "1", ds).split()]
            common = [x for x in (have or []) if x in srcsnaps and x != snap]
            if have is not None and not common:
                if self.own_target(tgt, datasets):
                    # zbytek nedokončené první zálohy této úlohy (vytažený disk, plný disk…) → smazat a poslat znovu celé
                    self.say(f"cíl {tgt} je nedokončená první záloha této úlohy bez společného snapshotu – zakládám ho znovu")
                    self.remote("zfs", "destroy", "-r", tgt)
                elif self.diverged(tgt):
                    # zdroj byl vrácen ke staršímu snapshotu („Vrátit“), nebo smazán a založen znovu se stejným názvem,
                    # a základ zálohy zmizel → staré verze na cíli nemazat (mohou obsahovat i to, co návrat / smazání
                    # zahodilo), jen odložit vedle a začít znovu plnou zálohou
                    recreated = self.recreated(ds, have)
                    old = f"{tgt}-pred-navratem-{datetime.now():%Y%m%d-%H%M%S}"     # tvar názvu čte web i druhý Holbox (mazání)
                    self.remote("zfs", "rename", tgt, old)
                    where = (" (stránka Složky)." if j["type"] == "local" else
                             " (u jiného Holboxu: na něm Zálohování → Procházet a obnovit → Smazat tyto starší verze).")
                    if recreated:
                        self.say(f"{ds} byla smazána a založena znovu – záloha nemůže navázat; verze původní složky odloženy jako {old}, posílám znovu celé")
                        event("info", f"Záloha {j['name']}: složka byla založena znovu",
                              f"{ds} je nová složka se stejným názvem jako dřív smazaná – zálohuje se celá. Verze původní "
                              f"složky zůstaly v záloze jako {old} – až je nebudeš potřebovat, smaž je" + where)
                    else:
                        self.say(f"{ds} byl vrácen ke staršímu stavu – záloha nemůže navázat; předchozí verze odloženy jako {old}, posílám znovu celé")
                        event("warn", f"Záloha {j['name']}: složka byla vrácena ke staršímu stavu",
                              f"{ds} se zálohuje znovu celá. Předchozí verze zůstaly na cíli jako {old} – až je nebudeš potřebovat, smaž je" + where)
                else:
                    raise Fail(f"cíl {tgt} už existuje, ale nemá společnou zálohu se zdrojem – zvol jiný cíl nebo ho smaž")
                have = None
            send = ["zfs", "send", "-i", f"@{common[-1]}", f"{ds}@{snap}"] if common else ["zfs", "send", f"{ds}@{snap}"]
            # šifrovaná složka: posílá se zašifrovaná (raw) – cíl (USB disk, jiný Holbox) ji uloží bez možnosti ji přečíst
            if self.local("zfs", "get", "-H", "-o", "value", "encryption", ds, check=False).strip() not in ("off", "-", ""):
                send.insert(2, "-w")
                self.say(f"{ds}: šifrovaná složka – záloha se posílá zašifrovaná (bez hesla ji na cíli nikdo nepřečte)")
            est = self.local(*(send[:2] + ["-nvP"] + send[2:]), check=False)
            size = next((int(l.split()[1]) for l in est.splitlines() if l.startswith("size")), 0)
            total += size
            self.say(f"{ds} → {tgt}: {'přírůstek od ' + common[-1] if common else 'plná záloha'}, ~{size / 1e6:.1f} MB")
            vol = ["-o", "volmode=none"] if ds in volumes else []     # disk VM na cíli jen jako data, bez zařízení
            recv = ["zfs", "recv", "-u", "-F", *vol, "-o", "readonly=on", "-o", f"archa-nas:job={j['id']}", tgt] if not common \
                else ["zfs", "recv", "-u", "-F", *vol, tgt]
            if j["type"] == "local":
                recv_cmd = recv
            else:
                recv_cmd = self.ssh_base() + [" ".join(shlex.quote(a) for a in recv)]
            ps = subprocess.Popen(send, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            pr = subprocess.run(recv_cmd, stdin=ps.stdout, capture_output=True, text=True)
            ps.stdout.close()
            serr = ps.stderr.read().decode(errors="replace")
            if ps.wait() or pr.returncode:
                if vol and "nesmí" in pr.stderr:
                    raise Fail(f"přenos disku {ds} selhal: druhý Holbox je starší verze a disky virtuálních strojů zatím "
                               "nepřijímá – aktualizuj ho (Aktualizace) a spusť zálohu znovu")
                if re.search(r"out of space|no space left", pr.stderr, re.I):
                    raise Fail(f"přenos {ds} selhal: na cíli došlo místo – uvolni ho, nebo zálohuj na větší disk")
                raise Fail(f"přenos {ds} selhal: {(serr + ' ' + pr.stderr).strip()}")
            self.sent.append(ds)
        # verze na cíli: ponechat posledních N, starší smazat
        keep = max(1, int(j.get("keep") or 7))
        for ds in datasets:
            tgt = troot + ds[len(src):]
            for old in self.tsnaps(tgt)[:-keep]:
                self.remote("zfs", "destroy", f"{tgt}@{old}", check=False)
                self.say(f"cíl: smazána stará verze {tgt}@{old}")
        if j["type"] == "local":
            self.park_orphans(troot, src, datasets)
        if j["type"] == "local" and not j.get("detach"):
            bad = unsafe_mounts(j["target_pool"])
            if bad:                                   # podstrčený / divně nastavený cílový pool by se připojil přes systém
                self.say("cíl: složky se nepřipojily – přípojné body by překryly systém: " + ", ".join(bad[:5]))
            else:
                self.local("zfs", "mount", "-a", check=False)
        return total

    def park_orphans(self, troot, src, datasets):
        """Složka smazaná (nebo přejmenovaná) ve zdroji: její verze na cíli zůstávají (Procházet a obnovit → stáhnout),
        ale přípojný bod v rodiči, který je jen pro čtení, po další záloze zmizí → „zfs mount -a“ i zfs-mount.service
        při každém startu NASu hlásí chybu. Takové složky se na cíli přestanou připojovat samy (canmount=noauto);
        procházení verzí je nepotřebuje (připojuje snapshot jinam). Jen pro zálohu na pool tohoto NASu – druhý Holbox
        přijímá s canmount=off (archa-prijem)."""
        live = {troot + ds[len(src):] for ds in datasets}
        out = self.local("zfs", "list", "-H", "-o", "name,canmount,mounted", "-r", "-t", "filesystem", troot, check=False)
        for line in reversed(out.splitlines()):             # podřízené před nadřazenými (odpojení)
            name, canmount, mounted = (line.split("\t") + ["", ""])[:3]
            if name in live or canmount != "on" or not name.startswith(troot + "/"):
                continue
            self.local("zfs", "set", "canmount=noauto", name, check=False)
            if mounted == "yes":
                self.local("zfs", "unmount", name, check=False)
            self.say(f"cíl: {name} – složka už ve zdroji není; její verze zůstávají v záloze (Procházet a obnovit), "
                     "jen se už nepřipojuje sama")

    def src_rows(self, src):
        """Datasety zdroje pro zálohu po souborech (ntfs, rsync): [(název, mountpoint nebo None = přeskočit)].
        Číst jde jen připojený dataset (mountpoint/.zfs/snapshot) – nepřipojený (canmount=off/noauto, mountpoint
        none/legacy) by skončil chybou rsync 23 při každém běhu → přeskočit a zapsat do logu."""
        out, skipped = [], []
        for l in self.local("zfs", "list", "-H", "-o", "name,mountpoint,mounted,canmount", "-r", "-t", "filesystem", src).splitlines():
            ds, mp, mounted, canmount = (l.split("\t") + ["", "", ""])[:4]
            if PAIR_RX.match(ds):                    # zálohy jiných Holboxů – nepřipojené a nepatří do této zálohy
                continue
            if mp.startswith("/") and mounted == "yes":
                out.append((ds, mp))
                continue
            out.append((ds, None))
            skipped.append(ds)
            self.say(f"{ds}: přeskočen – " + ("jen kontejner pro podřízené datasety (canmount=off), sám data nemá"
                                              if canmount == "off" else
                                              f"není připojený (mounted={mounted or '?'}, canmount={canmount or '?'}, "
                                              f"mountpoint={mp or '?'}), jeho soubory se nezálohují"))
        for v in self.local("zfs", "list", "-H", "-o", "name", "-r", "-t", "volume", src, check=False).split():
            if not PAIR_RX.match(v):
                self.say(f"{v}: disk virtuálního stroje / iSCSI – po souborech zálohovat nejde, zálohuje se jen na ZFS (pool, jiný Holbox)")
        if out and len(skipped) == len(out):
            raise Fail("žádný dataset zdroje není připojený – není co zálohovat (připoj ho v Úložišti)")
        return out

    # ---- externí disk NTFS
    def ntfs_backup(self, snap):
        j, src = self.j, self.j["source"]
        link = f"/dev/disk/by-uuid/{j['ntfs_uuid']}"
        if not os.path.exists(link):
            raise Fail("disk se zálohou (NTFS) není připojený – zapoj ho")
        dev = os.path.realpath(link)
        if self.local("blkid", "-o", "value", "-s", "TYPE", dev, check=False).strip() != "ntfs":
            raise Fail(f"{dev} nemá souborový systém NTFS – vyber disk znovu v nastavení úlohy")
        if self.local("lsblk", "-no", "MOUNTPOINT", dev, check=False).strip():
            raise Fail(f"disk {dev} je připojený jinde – odpoj ho")
        self.dev = dev
        mnt = f"{MNT_DIR}/{j['id']}"
        os.makedirs(mnt, exist_ok=True)
        if os.path.ismount(mnt):
            self.local("umount", mnt, check=False)
        # windows_names: názvy, které Windows neotevře (: * ? " < > | …), ovladač odmítne → nahlásit
        p = subprocess.run(["mount", "-t", "ntfs3", "-o", "noatime,windows_names", dev, mnt], capture_output=True, text=True)
        if p.returncode:
            err = (p.stderr or p.stdout).strip()
            if "dirty" in err.lower() or "chkdsk" in err.lower() or "read-only" in err.lower():
                raise Fail("disk NTFS nebyl naposledy správně odpojen – připoj ho k Windows, nech ho opravit "
                           "(Vlastnosti disku → Nástroje → Kontrola) a zkus zálohu znovu")
            raise Fail(f"disk NTFS se nepodařilo připojit: {err[-300:]}")
        self.mnt = mnt
        if os.path.isdir(f"{mnt}/{NTFS_ROOT_OLD}") and not os.path.exists(f"{mnt}/{NTFS_ROOT}"):
            os.rename(f"{mnt}/{NTFS_ROOT_OLD}", f"{mnt}/{NTFS_ROOT}")   # stejný disk – verze i odkazy zůstanou
            self.say(f"složka {NTFS_ROOT_OLD} přejmenována na {NTFS_ROOT}")
        base = f"{mnt}/{NTFS_ROOT}/{j['folder']}"
        os.makedirs(base, exist_ok=True)
        for n in os.listdir(base):                     # nedokončená záloha z minula (vytažený disk, výpadek)
            if n.endswith(PARTIAL):
                shutil.rmtree(f"{base}/{n}", ignore_errors=True)
                self.say(f"smazána nedokončená záloha {n}")
        vers = sorted(n for n in os.listdir(base) if VER_RE.match(n))
        prev = f"{base}/{vers[-1]}" if vers else None
        ts = snap[len(self.snap_prefix):]
        work = f"{base}/{ts}{PARTIAL}"
        rows = self.src_rows(src)
        total, bad = 0, []
        for ds, mp in rows:
            if mp is None:
                continue
            rel = ds[len(src):]
            children = [d[len(ds) + 1:] for d, _ in rows if d.startswith(ds + "/") and "/" not in d[len(ds) + 1:]]
            os.makedirs(work + rel, exist_ok=True)
            # bez -a: NTFS nemá unixová práva ani vlastníky; čas + velikost stačí na poznání nezměněných souborů
            cmd = ["rsync", "-rtH", "--modify-window=2", "--stats", "--exclude=/.zfs/"] + [f"--exclude=/{c}/" for c in children]
            if prev and os.path.isdir(prev + rel):
                cmd.append(f"--link-dest={prev + rel}/")
            cmd += [f"{mp}/.zfs/snapshot/{snap}/", f"{work + rel}/"]
            self.say(f"{ds} → disk NTFS {NTFS_ROOT}/{j['folder']}/{ts}{rel}" + (" (nezměněné soubory odkazem na minulou verzi)" if prev else ""))
            p = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
            for l in p.stdout.splitlines():
                if l.startswith("Total transferred file size:"):
                    total += int("".join(ch for ch in l.split(":", 1)[1] if ch.isdigit()) or 0)
            if p.returncode in (0, 24):
                continue
            errs = [l for l in p.stderr.splitlines() if l.strip()]
            names = [l for l in errs if "Invalid argument (22)" in l]
            other = [l for l in errs if l not in names and "some files/attrs were not transferred" not in l]
            if p.returncode == 23 and names and not other:
                for l in names:
                    m = re.search(r'rename "([^"]+)" -> "([^"]+)"', l)          # dočasný soubor → konečný název
                    if m:                                                      # (konečný je relativně ke kořeni cíle)
                        x = os.path.join(work + rel, m.group(2))
                    else:
                        m = re.search(r'"([^"]+)"', l)
                        if not m:
                            continue
                        x = m.group(1)
                        d, f = os.path.split(x)
                        if "mkstemp" in l and f.startswith("."):        # dočasný název .soubor.XXXXXX
                            x = os.path.join(d, re.sub(r"\.[A-Za-z0-9]{6}$", "", f[1:]))
                    x = x[len(work):] if x.startswith(work) else x
                    bad.append(x.lstrip("/"))
                continue
            if "No space left" in p.stderr:
                raise Fail("na disku NTFS došlo místo – smaž na něm staré verze, sniž počet verzí nebo použij větší disk")
            raise Fail(f"kopírování {ds} na disk NTFS selhalo: {p.stderr.strip()[-500:]}")
        os.rename(work, f"{base}/{ts}")
        keep = max(1, int(j.get("keep") or 7))
        vers = sorted(n for n in os.listdir(base) if VER_RE.match(n))
        for old in vers[:-keep]:
            shutil.rmtree(f"{base}/{old}", ignore_errors=True)
            self.say(f"cíl: smazána stará verze {old}")
        self.bad = sorted(set(bad))
        if self.bad:
            self.say(f"POZOR: názvy, které Windows nedovolí – nezálohováno ({len(self.bad)}): " + ", ".join(self.bad[:20]))
        return total

    def finish(self, ok):
        """Po záloze: disk NTFS odpojit, odpojitelný cíl uvolnit (pak jde vytáhnout); cloud: smazat soubor s heslem."""
        j, msgs = self.j, []
        if j["type"] == "b2":
            try:
                os.remove(f"/run/archa-nas/cloud-{j['id']}.pw")   # heslo jen po dobu zálohy (příště se zapíše znovu)
            except OSError:
                pass
        if getattr(self, "mnt", None):
            self.local("sync", check=False)
            if subprocess.run(["umount", self.mnt], capture_output=True).returncode:
                time.sleep(3)
                if subprocess.run(["umount", self.mnt], capture_output=True).returncode:
                    msgs.append("disk NTFS se nepodařilo odpojit – nevytahuj ho, zkus to po restartu NASu")
                    return msgs
            # jen odpojit (data jsou zapsaná – vytažení je bezpečné); zařízení NEmazat ze systému (/sys/…/delete):
            # disk, který zůstane zapojený, by do fyzického přepojení zmizel a další záloha by na něj jen čekala
            self.say("disk NTFS odpojen" + (" – můžeš ho vytáhnout" if j.get("detach") else ""))
        # odpojit jen pool, který si úloha připojila sama, nebo který nikdo nepoužívá (žádná připojená složka –
        # např. naimportovaný po restartu z cache); pool, který si uživatel připojil kvůli obnově/sdílení, nechat
        def unused(pool):
            """Nikdo ho nepoužívá: nic z něj není sdílené a připojený je nanejvýš prázdný kořen (disk připravený pro
            zálohy ze stránky Zálohování má kořen připojený – jinak by se po první záloze neodpojil)."""
            p = subprocess.run(["zfs", "list", "-H", "-o", "name,mounted", "-r", pool], capture_output=True, text=True)
            if p.returncode:
                return False
            try:
                sh = json.load(open("/etc/mininas/shares.json"))
            except (OSError, ValueError):
                sh = []
            if any(str(x.get("dataset", "")).split("/")[0] == pool for x in sh if isinstance(x, dict)):
                return False
            for line in p.stdout.splitlines():
                n, _, m = line.partition("\t")
                if m == "yes" and n != pool:
                    return False
                if m == "yes":                             # kořen: jen prázdné složky (místa pro zálohy), žádné soubory
                    for _r, _d, files in os.walk("/" + pool):
                        if files:
                            return False
            return True
        if j["type"] == "local" and j.get("detach") and (getattr(self, "imported", False) or (ok and unused(j["target_pool"]))) \
                and j["target_pool"] in imported_pools():
            close_views(j["target_pool"])
            p = subprocess.run(["zpool", "export", j["target_pool"]], capture_output=True, text=True)
            if p.returncode:
                msgs.append(f"pool {j['target_pool']} se nepodařilo odpojit ({p.stderr.strip()[-200:]}) – "
                            "odpoj ho ručně v Úložišti, než disk vytáhneš")
            else:
                self.say(f"pool {j['target_pool']} odpojen – disk můžeš vytáhnout")
        return msgs

    # ---- rsync
    def rsync_backup(self, snap):
        j, src = self.j, self.j["source"]
        rows = self.src_rows(src)
        dest = j["path"].rstrip("/")
        ssh = " ".join(shlex.quote(a) for a in self.ssh_base()[:-1])
        total = 0
        for ds, mp in rows:
            if mp is None:
                continue
            rel = ds[len(src):]
            children = [d[len(ds) + 1:] for d, _ in rows if d.startswith(ds + "/") and "/" not in d[len(ds) + 1:]]
            self.remote("mkdir", "-p", dest + rel)
            cmd = ["rsync", "-aH", "--delete", "--numeric-ids", "--stats", "-e", ssh]
            cmd += [f"--exclude=/{c}/" for c in children] + ["--exclude=/.zfs/"]
            cmd += [f"{mp}/.zfs/snapshot/{snap}/", f"{j.get('user') or 'root'}@{j['host']}:{dest + rel}/"]
            self.say(f"{ds} → {j['host']}:{dest + rel}")
            p = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
            for l in p.stdout.splitlines():
                if l.startswith("Total transferred file size:"):
                    total += int("".join(ch for ch in l.split(":", 1)[1] if ch.isdigit()) or 0)
            if p.returncode not in (0, 24):          # 24 = soubory zmizely během přenosu (ze snapshotu nehrozí)
                raise Fail(f"rsync {ds}: {p.stderr.strip()[-500:]}")
        return total

    # ---- cloud B2 (restic)
    def b2_backup(self, snap):
        import cloudb2 as cb
        j, src, jid = self.j, self.j["source"], self.j["id"]
        cb.ensure_restic()
        sec = cb.load_secret(jid)
        env = cb.env_for(jid, j["prefix"], sec)
        # rychlé ověření internetu a klíče (do 30 s, srozumitelná chyba) – restic by při výpadku jen minuty opakoval spojení
        cb.authorize(sec.get("key_id", ""), sec.get("app_key", ""))
        if not cb.repo_exists(env):
            self.say(f"cloud: nový repozitář {j['bucket']}/{j['prefix']} (šifrovaný)")
            cb.restic(env, "init", timeout=600)
        cb.restic(env, "unlock", check=False, timeout=300)         # zámek po přerušené záloze (výpadek proudu)
        rows = [(ds, mp) for ds, mp in self.src_rows(src) if mp]
        base = f"{CLOUD_SRC}/{jid}"
        self.b2_umount(base)
        os.makedirs(base, exist_ok=True)
        extra = []
        try:
            # stálá cesta zdroje (snapshot přes bind) – restic podle ní pozná minulou zálohu a čte jen změněné soubory
            root = next((mp for ds, mp in rows if ds == src), None)
            if root:
                self.bind(f"{root}/.zfs/snapshot/{snap}", base)
            else:
                self.local("mount", "-t", "tmpfs", "-o", "size=1m,mode=0755", "holbox-cloud", base)
                self.binds.append(base)
            for ds, mp in sorted((r for r in rows if r[0] != src), key=lambda r: r[0].count("/")):
                dst = base + ds[len(src):]
                if not root:
                    os.makedirs(dst, exist_ok=True)
                if os.path.isdir(dst):
                    self.bind(f"{mp}/.zfs/snapshot/{snap}", dst)
                else:                                   # podsložka bez místa v nadřazené složce – zálohovat zvlášť
                    alt = f"{CLOUD_SRC}/{jid}-{ds[len(src) + 1:].replace('/', '_')}"
                    os.makedirs(alt, exist_ok=True)
                    self.bind(f"{mp}/.zfs/snapshot/{snap}", alt)
                    extra.append(alt)
            cmd = ["restic", "backup", base, *extra, "--host", "holbox", "--tag", "holbox", "--json", "--exclude", ".zfs", "--exclude", "_holbox_hlidac*"]   # bez návnad hlídače
            if int(j.get("limit_up") or 0) > 0:
                cmd += ["--limit-upload", str(int(j["limit_up"]))]
            self.say(f"{src} → cloud B2 {j['bucket']}/{j['prefix']} (jen změny od minulé zálohy)")
            summary, last, tail = {}, 0, []
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace", env=env)
            for line in p.stdout:
                try:
                    m = json.loads(line)
                except ValueError:
                    continue
                if m.get("message_type") == "status" and time.time() - last > 15:
                    last = time.time()
                    set_state(jid, progress={"pct": round(float(m.get("percent_done") or 0) * 100, 1), "done": int(m.get("bytes_done") or 0),
                                             "total": int(m.get("total_bytes") or 0), "t": int(last)})
                elif m.get("message_type") == "summary":
                    summary = m
                elif m.get("message_type") == "error":
                    tail.append(str((m.get("error") or {}).get("message") or m)[:200])
            err = p.stderr.read()
            p.wait()
            if p.returncode == 3:                       # některé soubory nešly přečíst – záloha je, ale neúplná
                self.say("POZOR: některé soubory se nepodařilo přečíst: " + "; ".join(tail[:5]))
            elif p.returncode:
                raise Fail(cb.restic_err(subprocess.CompletedProcess(cmd, p.returncode, "", err or "\n".join(tail))))
        finally:
            self.b2_umount(base, extra)
            set_state(jid, progress=None)
        added = int(summary.get("data_added_packed") or summary.get("data_added") or 0)
        self.say(f"cloud: {summary.get('files_new', 0)} nových, {summary.get('files_changed', 0)} změněných souborů, "
                 f"nahráno {added / 1e6:.1f} MB (zpracováno {int(summary.get('total_bytes_processed') or 0) / 1e9:.2f} GB)")
        # staré verze: denní + měsíční; všechny zálohy repozitáře dohromady (i z dřívější instalace NASu)
        keep, monthly = max(1, int(j.get("keep") or 30)), max(0, int(j.get("keep_monthly") if j.get("keep_monthly") is not None else 12))
        # + poslední 3 verze (ruční zálohy během dne by se jinak slily do jedné denní)
        args = ["forget", "--group-by", "", "--keep-last", "3", "--keep-daily", str(keep)] + (["--keep-monthly", str(monthly)] if monthly else [])
        st = load(STATE, {}).get(jid, {})
        prune = time.time() - (st.get("pruned") or 0) > 7 * 86400
        p = cb.restic(env, *args, *(["--prune", "--max-unused", "2%"] if prune else []), check=False, timeout=6 * 3600)
        if p.returncode:
            self.say("POZOR: promazání starých verzí se nepovedlo: " + cb.restic_err(p))
        elif prune:
            set_state(jid, pruned=int(time.time()))
            self.say("cloud: staré verze promazány a místo uvolněno")
        self.b2_usage()
        return added

    def bind(self, src, dst):
        self.local("mount", "--bind", src, dst)
        self.binds.append(dst)
        self.local("mount", "-o", "remount,bind,ro", dst, check=False)

    def b2_umount(self, base, extra=()):
        """Odpojit bind mounty zdroje (i po přerušeném běhu) – v opačném pořadí, než vznikly."""
        mounts = [l.split()[1] for l in open("/proc/self/mounts").read().splitlines()
                  if l.split()[1] == base or l.split()[1].startswith(base + "/") or l.split()[1] in extra
                  or l.split()[1].startswith(base + "-")]
        for m in sorted(set(mounts), key=lambda x: -x.count("/")):
            subprocess.run(["umount", "-l", m], capture_output=True)
        for d in [*extra, base]:
            try:
                os.rmdir(d)
            except OSError:
                pass
        self.binds = []

    def b2_usage(self):
        """Kolik záloha v B2 zabírá (pro odhad ceny) + bod do grafu vývoje."""
        import cloudb2 as cb
        j = self.j
        try:
            sec = cb.load_secret(j["id"])
            a, bid = cb.check(sec["key_id"], sec["app_key"], sec["bucket"])
            n, size = cb.list_files(a, bid, j["prefix"] + "/")
            lc = cb.lifecycle(a, bid, sec["bucket"])
        except Exception as e:  # noqa – velikost je jen informace, záloha je hotová
            self.say(f"cloud: velikost zálohy se nepodařilo zjistit ({e})")
            return
        if lc == "fixed":
            self.say("cloud: bucket nastaven na nejlevnější variantu – smazané soubory se v B2 neúčtují (uchovává se jen poslední verze)")
        elif lc == "missing":
            self.say("POZOR: bucket uchovává i smazané verze souborů a B2 je účtuje – nastav v Backblaze u bucketu "
                     "Lifecycle Settings → Keep only the last version of the file")
        set_state(j["id"], cloud_bytes=size, cloud_files=n, cloud_t=int(time.time()), cloud_lifecycle=lc)
        # měsíční limit útraty (odhad): upozornit jednou za měsíc, když ho záloha přesáhne
        budget, price = float(j.get("budget") or 0), float(j.get("price") or 6.95)
        cost = max(0, size - 10e9) / 1e12 * price
        month = time.strftime("%Y-%m")
        if budget > 0 and cost > budget and load(STATE, {}).get(j["id"], {}).get("budget_warned") != month:
            event("warn", f"Záloha {j['name']} do cloudu přesáhla limit", f"Odhad ceny {cost:.2f} USD měsíčně je víc než tvůj limit "
                  f"{budget:.2f} USD (v cloudu {size / 1e9:.1f} GB). Sniž počet verzí, zálohuj méně složek, nebo limit zvyš.")
            set_state(j["id"], budget_warned=month)
        hist = load(CLOUD_HIST, {})
        h = [x for x in hist.get(j["id"], []) if isinstance(x, list) and len(x) == 2][-399:]
        h.append([int(time.time()), size])
        hist[j["id"]] = h
        save(CLOUD_HIST, hist)
        self.say(f"cloud: záloha v B2 zabírá {size / 1e9:.2f} GB ({n} souborů)")

    def drop_failed_snap(self, snap):
        """Po chybě smazat nový snapshot zdroje – ale ne u datasetů, které ho už na cíli mají (přenos prošel,
        nebo cíl ho přijal a chyba přišla až potom): zůstane společným základem a příští běh pošle jen přírůstek.
        Jinak by cíl měl snapshot, který zdroj nezná → „cíl nemá společnou zálohu“ při každém dalším běhu."""
        src = self.j["source"]
        keep = set(self.sent)
        if self.j["type"] in ("local", "ssh"):
            troot = self.target_root()
            for ds in self.local("zfs", "list", "-H", "-o", "name", "-r", "-t", "filesystem,volume", src, check=False).split():
                if ds not in keep:
                    try:
                        if snap in self.tsnaps(troot + ds[len(src):]):     # cíl nedostupný → prázdný seznam
                            keep.add(ds)
                    except Exception:  # noqa – úklid po chybě nesmí zakrýt původní chybu
                        pass
        if not keep:
            self.local("zfs", "destroy", "-r", f"{src}@{snap}", check=False)
            return
        for name in self.local("zfs", "list", "-H", "-o", "name", "-r", "-t", "snapshot", src, check=False).split():
            ds, _, s = name.partition("@")
            if s != snap:
                continue
            if ds in keep:
                self.say(f"{name} ponechán – cíl ho už má (základ pro příští zálohu)")
            else:
                self.local("zfs", "destroy", name, check=False)

    def run(self):
        j, src = self.j, self.j["source"]
        snap = self.snap_prefix + datetime.now().strftime(FMT)
        while subprocess.run(["zfs", "list", f"{src}@{snap}"], capture_output=True).returncode == 0:
            time.sleep(1)                              # druhý běh v téže sekundě – název snapshotu musí být nový
            snap = self.snap_prefix + datetime.now().strftime(FMT)
        self.say(f"=== záloha {j['name']}: {src} ({j['type']}) ===")
        # snapshot celého stromu zdroje najednou (atomicky), ale bez záloh přijatých od spárovaných Holboxů – ty se
        # neposílají a cizí snapshot by se u nich ukázal jako verze navíc (a příjem by ho stejně smazal)
        dss = [d for d in self.local("zfs", "list", "-H", "-o", "name", "-r", "-t", "filesystem,volume", src).split()
               if not PAIR_RX.match(d)]
        if not dss:
            raise Fail(f"zdroj {src} neobsahuje nic k zálohování")
        self.local("zfs", "snapshot", *[f"{d}@{snap}" for d in dss])
        try:
            size = self.zfs_backup(snap) if j["type"] in ("local", "ssh") else \
                self.ntfs_backup(snap) if j["type"] == "ntfs" else self.b2_backup(snap) if j["type"] == "b2" else self.rsync_backup(snap)
        except Exception:
            self.drop_failed_snap(snap)
            raise
        # zdroj: ponechat jen poslední snapshot úlohy (základ pro příští přírůstek); u rsync žádný
        # (po celém stromu – ponechaný snapshot z nedokončeného běhu může být i jen na některých datasetech)
        mine = [l for l in self.local("zfs", "list", "-H", "-o", "name", "-t", "snapshot", "-r", src).split()
                if "@" + self.snap_prefix in l and (l.split("@", 1)[0] == src or l.startswith(src + "/"))]
        for old in (mine if j["type"] in ("rsync", "ntfs", "b2") else [m for m in mine if m.split("@", 1)[1] != snap]):
            self.local("zfs", "destroy", old, check=False)
        return size


SYSTEM_DIRS = ("bin", "boot", "dev", "etc", "home", "lib", "lib32", "lib64", "libx32", "media", "mnt", "opt", "proc",
               "root", "run", "sbin", "srv", "sys", "tmp", "usr", "var", "snap", "archa-bpool", "archa-rpool")


def unsafe_mounts(pool):
    """Datasety poolu, které by se připojily přes systém (/, /etc, /usr…) – stejná kontrola jako při importu ve webu."""
    out = subprocess.run(["zfs", "list", "-H", "-r", "-o", "name,mountpoint,canmount", "-t", "filesystem", pool],
                         capture_output=True, text=True).stdout
    bad = []
    for l in out.splitlines():
        f = l.split("\t")
        if len(f) != 3 or f[2] == "off" or not f[1].startswith("/"):
            continue
        if f[1] == "/" or f[1].strip("/").split("/")[0].lower() in SYSTEM_DIRS:
            bad.append(f"{f[0]} → {f[1]}")
    return bad


def system_pools():
    """Pooly systému na ZFS (/ a /boot) – zálohovací úlohy z nich ani do nich nesmí (web = neprivilegovaný)."""
    out = set()
    try:
        for line in open("/proc/mounts"):
            f = line.split()
            if len(f) >= 3 and f[2] == "zfs" and f[1] in ("/", "/boot"):
                out.add(f[0].split("/")[0])
    except OSError:
        pass
    return out | {"rpool", "bpool"}


def imported_pools():
    p = subprocess.run(["zpool", "list", "-H", "-o", "name"], capture_output=True, text=True)
    return p.stdout.split()


def importable_ids(name):
    """ID poolů s daným názvem, které jdou importovat (připojený USB disk s odpojeným poolem)."""
    p = subprocess.run(["zpool", "import", "-d", "/dev/disk/by-id"], capture_output=True, text=True)
    out = []
    for block in re.split(r"(?m)^(?=\s*pool: )", p.stdout):
        m, i = re.search(r"^\s*pool: (\S+)", block, re.M), re.search(r"^\s*id: (\d+)", block, re.M)
        st = re.search(r"^\s*state: (\S+)", block, re.M)
        if m and i and m.group(1) == name and st and st.group(1) in ("ONLINE", "DEGRADED"):
            out.append(i.group(1))
    return out


def target_present(j):
    """Je cíl zálohy k dispozici? (síťové cíle se poznají až při záloze → vždy ano)"""
    if j["type"] == "local":
        if j["target_pool"] in imported_pools():
            return True
        # štítek disku (udev /dev/disk/by-label/<pool>, zjištěný při zapojení) – bez něj nemá smysl skenovat všechny
        # disky přes zpool import (čte štítky a budí uspané disky; plánovač se ptá každých 5 min)
        return os.path.exists(f"/dev/disk/by-label/{j['target_pool']}") and bool(importable_ids(j["target_pool"]))
    if j["type"] == "ntfs":
        return os.path.exists(f"/dev/disk/by-uuid/{j['ntfs_uuid']}")
    return True


FOLDER_RE = re.compile(r'^[^/\\:*?"<>|\x00-\x1f.][^/\\:*?"<>|\x00-\x1f]{0,59}\Z')


def valid(j):
    """backup.json zapisuje web (neprivilegovaný) – root tu znovu ověří vše, co jde do příkazů."""
    name = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,62}"
    ds = re.compile(rf"^{name}(/{name})*\Z")
    try:
        keep_ok = isinstance(j, dict) and int(j.get("keep") or 7) in range(1, 366)
        sch = (j.get("schedule") or {}) if isinstance(j, dict) else {}
        sch_ok = isinstance(sch, dict) and bool(re.match(r"^([01]\d|2[0-3]):[0-5]\d\Z", str(sch.get("time") or "02:00"))) \
            and 0 <= int(sch.get("dow", 0)) <= 6
    except (TypeError, ValueError):
        return False                                  # poškozená úloha nesmí shodit plánovač ostatních
    sysp = system_pools()
    ok = keep_ok and sch_ok and re.match(r"^[0-9a-f]{8}\Z", str(j.get("id", ""))) and ds.match(str(j.get("source", ""))) \
        and str(j["source"]).split("/")[0] not in sysp and j.get("type") in ("local", "ssh", "rsync", "ntfs", "b2")
    if ok and j["type"] == "b2":
        try:
            ok = re.match(r"^[A-Za-z0-9-]{6,50}\Z", str(j.get("bucket", ""))) \
                and re.match(r"^holbox/[A-Za-z0-9._-]{1,64}(/[A-Za-z0-9._-]{1,64}){0,3}\Z", str(j.get("prefix", ""))) \
                and 0 <= int(j.get("keep_monthly") or 0) <= 60 and 0 <= int(j.get("limit_up") or 0) <= 10 ** 7 \
                and 0 <= float(j.get("budget") or 0) <= 100000
        except (TypeError, ValueError):
            ok = False
    elif ok and j["type"] == "ntfs":
        ok = re.match(r"^[0-9A-Fa-f]{8,16}\Z", str(j.get("ntfs_uuid", ""))) and FOLDER_RE.match(str(j.get("folder", ""))) \
            and not str(j["folder"]).endswith((" ", "."))
    elif ok and j["type"] == "local":
        ok = re.match(rf"^{name}\Z", str(j.get("target_pool", ""))) and j["target_pool"] not in sysp \
            and (not j.get("target_dataset") or (ds.match(j["target_dataset"])
                                                  and j["target_dataset"].startswith(j["target_pool"] + "/")))
    elif ok:
        ok = re.match(r"^[A-Za-z0-9][A-Za-z0-9.-]{0,252}$", str(j.get("host", ""))) \
            and re.match(r"^[a-z_][a-z0-9_-]{0,31}$", str(j.get("user") or "root")) and 0 < int(j.get("port") or 22) < 65536 \
            and (ds.match(str(j.get("target_dataset", ""))) if j["type"] == "ssh"
                 else re.match(r"^/[A-Za-z0-9_./-]+$", str(j.get("path", ""))) and ".." not in j["path"]
                 and any(x not in ("", ".") for x in j["path"].split("/")))     # ne „/“, „/.“, „//“ – rsync --delete na kořen
    return bool(ok)


def run_job(jid):
    jobs = {j.get("id"): j for j in load(JOBS, []) if isinstance(j, dict)}
    if jid not in jobs:
        sys.exit(f"neznámá úloha {jid}")
    j = jobs[jid]
    if not valid(j):
        sys.exit(f"úloha {jid} má neplatné nastavení")
    os.makedirs(LOGDIR, exist_ok=True)
    lock = open(f"/run/archa-backup-{jid}.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("úloha už běží")
        return 1
    t0 = time.time()
    set_state(jid, running=True, start=int(t0))
    with open(f"{LOGDIR}/{jid}.log", "a") as log:
        job = Job(j, log)
        try:
            size = job.run()
        except Exception as e:  # noqa – každou chybu zapsat a ohlásit
            msg = str(e)[:1000]
            job.say("CHYBA: " + msg)
            for m in job.finish(False):
                job.say("POZOR: " + m)
            set_state(jid, running=False, end=int(time.time()), result="fail", msg=msg, duration=int(time.time() - t0),
                      waiting=False, waiting_since=None, warned=False)
            event("bad", f"Záloha {j['name']} selhala", msg)
            return 1
        dur = int(time.time() - t0)
        job.say(f"hotovo za {dur} s, přeneseno ~{size / 1e6:.1f} MB")
        after = job.finish(True)
        for m in after:
            job.say("POZOR: " + m)
        bad = getattr(job, "bad", [])
        warn = (f"Na disku NTFS chybí soubory s názvem, který Windows nedovolí – znaky : * ? \" < > | nebo tečka či mezera "
                f"na konci ({len(bad)}): " + ", ".join(bad[:5]) + (" …" if len(bad) > 5 else "")) if bad else ""
        set_state(jid, running=False, end=int(time.time()), result="ok", msg=" ".join(after), warn=warn, bytes=size,
                  duration=dur, waiting=False, waiting_since=None, warned=False, last_ok=int(time.time()))
        if after:
            event("warn", f"Záloha {j['name']} dokončena, ale disk zůstal připojený", " ".join(after))
        elif j.get("detach"):
            event("ok", f"Záloha {j['name']} dokončena – disk můžeš odpojit", f"Přeneseno {size / 1e6:.1f} MB za {dur} s.", force=bool(j.get("notify_ok")))
        elif j.get("notify_ok"):
            event("ok", f"Záloha {j['name']} dokončena", f"Přeneseno {size / 1e6:.1f} MB za {dur} s.", force=True)
        if warn:
            event("warn", f"Záloha {j['name']}: některé soubory nejdou uložit na NTFS", warn +
                  ". Přejmenuj je, nebo je zálohuj na ZFS (jiný pool / NAS).")
        return 0


def next_run(j, after):
    """Příští plánované spuštění (datetime) nebo None u ručních úloh."""
    sch = j.get("schedule") or {}
    if sch.get("kind") not in ("daily", "weekly") or not j.get("enabled", True):
        return None
    h, m = (int(x) for x in (sch.get("time") or "02:00").split(":"))
    t = after.replace(hour=h, minute=m, second=0, microsecond=0)
    if t <= after:
        t += timedelta(days=1)
    if sch["kind"] == "weekly":
        while t.weekday() != int(sch.get("dow", 0)):
            t += timedelta(days=1)
    return t


def is_running(jid):
    # list-units místo is-active: dotaz na skončenou dočasnou jednotku plní journal „Failed to open /run/systemd/transient/…“
    out = subprocess.run(["systemctl", "list-units", "--all", "--plain", "--no-legend", "--full", f"archa-backup-{jid}.service"],
                         capture_output=True, text=True).stdout.split()
    return len(out) >= 3 and out[2] in ("active", "activating")


def launch(jid):
    subprocess.run(["systemd-run", f"--unit=archa-backup-{jid}", "--collect", "--quiet",
                    sys.executable, os.path.abspath(__file__), "run", jid], check=False)


def due():
    """Spustí úlohy, jejichž čas nastal od posledního běhu (zmeškané po vypnutí NASu se doženou).
    Odpojitelný disk, který v čase zálohy chybí: úloha počká a spustí se, jakmile se disk připojí."""
    st = load(STATE, {})
    now = datetime.now()
    for j in load(JOBS, []):
        if not valid(j):
            continue
        s = st.get(j["id"], {})
        last = s.get("start") or j.get("created") or int(time.time())
        nxt = next_run(j, datetime.fromtimestamp(last))
        if not (nxt and nxt <= now) or is_running(j["id"]):
            continue
        if j.get("detach") and j["type"] in ("local", "ntfs") and not target_present(j):
            since = s.get("waiting_since") or int(time.time())
            set_state(j["id"], waiting=True, waiting_since=since)
            if time.time() - since > WAIT_WARN and not s.get("warned"):
                event("warn", f"Záloha {j['name']} čeká na disk", "Disk se zálohou není připojený už přes 3 dny – zapoj ho, "
                      "záloha se pak spustí sama.")
                set_state(j["id"], warned=True)
            continue
        launch(j["id"])


def plugged():
    """Zapojení disku (udev): úlohy „zálohovat po připojení“ a úlohy čekající na disk spustit hned."""
    time.sleep(5)                                       # disk a oddíly se ještě ohlašují
    st = load(STATE, {})
    for j in load(JOBS, []):
        if not valid(j) or not j.get("enabled", True) or j["type"] not in ("local", "ntfs") or is_running(j["id"]):
            continue
        s = st.get(j["id"], {})
        if not (s.get("waiting") or j.get("on_connect")):
            continue
        if not s.get("waiting") and time.time() - (s.get("start") or 0) < 1800:
            continue                                    # zálohovalo se před chvílí (opakované ohlášení disku)
        if j["type"] == "local" and j["target_pool"] in imported_pools() and not s.get("waiting"):
            continue                                    # pool je trvale připojený – zapojení jiného disku není důvod
        if target_present(j):
            launch(j["id"])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "run":
        sys.exit(run_job(sys.argv[2]))
    elif len(sys.argv) == 2 and sys.argv[1] == "due":
        due()
    elif len(sys.argv) == 2 and sys.argv[1] == "plugged":
        plugged()
    elif len(sys.argv) == 3 and sys.argv[1] == "usage":         # cloud: znovu zjistit velikost zálohy v B2
        jobs = {j.get("id"): j for j in load(JOBS, []) if isinstance(j, dict)}
        j = jobs.get(sys.argv[2])
        if not j or j.get("type") != "b2" or not valid(j):
            sys.exit("neznámá úloha")
        with open(os.devnull, "w") as dn:
            Job(j, dn).b2_usage()
    else:
        sys.exit(__doc__)
