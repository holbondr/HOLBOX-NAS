#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – správce souborů (dva panely v Prohlížeči souborů): kopírování, přesun a mazání na pozadí.

Spouští ho pomocník (helper.py) přes systemd-run jako uživatel sdílení `nas` (skupina archa-users) – nikdy jako root.
Úloha tak smí jen to, co smí sdílení: nepřečte systémové soubory a nové soubory patří uživatelům NASu.
Cesty prochází přes deskriptory složek (openat) bez následování odkazů: odkaz podstrčený během kopírování vede
nanejvýš na odkaz, ne na jeho cíl. Odkazy se kopírují jako odkazy.

Zadání: /run/archa-nas/fileops/<id>.spec.json (zapisuje pomocník), stav: <id>.json (čte web, každou ½ s),
zrušení: <id>.cancel. Použití: fileops.py run <id> | fileops.py quick '<json>'
"""
import errno
import json
import os
import stat as _st
import sys
import time

DIR = "/run/archa-nas/fileops"
SKIP = {".zfs", ".recycle"}                         # snapshoty a koš se nekopírují ani nepřesouvají
CANARY = "_holbox_hlidac"                            # návnady hlídače ransomwaru
CHUNK = 16 << 20
NOF = os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)


class Cancel(Exception):
    pass


def bad_name(n):
    return (not n or n in (".", "..") or "/" in n or "\0" in n or len(os.fsencode(n)) > 255
            or n in SKIP or n.startswith(CANARY))


def open_dir(path, parts=()):
    """Složka path (ověřený přípojný bod / kořen od pomocníka) + další jména bez následování odkazů → deskriptor."""
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_CLOEXEC", 0))
    for p in parts:
        try:
            nfd = os.open(p, os.O_RDONLY | os.O_DIRECTORY | NOF, dir_fd=fd)
        finally:
            os.close(fd)
        fd = nfd
    return fd


def split_rel(rel):
    return [x for x in rel.split("/") if x]


def free_name(dfd, name, tag="kopie"):
    """„foto.jpg“ → „foto (kopie).jpg“, „foto (kopie 2).jpg“ … – první jméno, které v cíli není."""
    base, ext = os.path.splitext(name)
    if name.startswith(".") and not ext:
        base, ext = name, ""
    i = 1
    while True:
        cand = f"{base} ({tag}){ext}" if i == 1 else f"{base} ({tag} {i}){ext}"
        if not lexists(dfd, cand):
            return cand
        i += 1


def lexists(dfd, name):
    try:
        os.stat(name, dir_fd=dfd, follow_symlinks=False)
        return True
    except FileNotFoundError:
        return False


def lst(dfd, name):
    return os.stat(name, dir_fd=dfd, follow_symlinks=False)


def is_mount(dfd, s):
    """Položka je přípojný bod jiného datasetu (jiné zařízení než nadřazená složka) – samostatné složky se nepřesouvají
    ani nemažou, to patří na stránku Složky (datasety)."""
    return _st.S_ISDIR(s.st_mode) and s.st_dev != os.fstat(dfd).st_dev


DS_MSG = "je to samostatná složka (dataset) – přesuň nebo smaž ji na stránce Složky"


class Job:
    def __init__(self, jid):
        self.id = jid
        self.spec = json.load(open(os.path.join(DIR, jid + ".spec.json")))
        self.op = self.spec["op"]
        self.conflict = self.spec.get("conflict", "skip")
        self.st = {"id": jid, "op": self.op, "state": "scanning", "started": int(time.time()), "user": self.spec.get("user", ""),
                   "src": self.spec.get("src_label", ""), "dst": self.spec.get("dst_label", ""), "count": len(self.spec["items"]),
                   "names": [i["name"] for i in self.spec["items"][:3]], "total_files": 0, "total_bytes": 0,
                   "done_files": 0, "done_bytes": 0, "skipped": 0, "cur": "", "speed": 0, "errors": [], "nerr": 0,
                   "trash": 0, "paths": self.spec.get("paths", [])}
        self.t_w = 0
        self.samples = []                               # (čas, bajty) – rychlost za posledních ~5 s

    # ---------------------------------------------------------- stav
    def write(self, force=False):
        t = time.time()
        if not force and t - self.t_w < 0.5:
            return
        self.t_w = t
        self.samples.append((t, self.st["done_bytes"]))
        self.samples = [s for s in self.samples if t - s[0] <= 5] or self.samples[-1:]
        if len(self.samples) > 1 and self.samples[-1][0] > self.samples[0][0]:
            self.st["speed"] = int((self.samples[-1][1] - self.samples[0][1]) / (self.samples[-1][0] - self.samples[0][0]))
        p = os.path.join(DIR, self.id + ".json")
        with open(p + ".tmp", "w", errors="backslashreplace") as f:     # název v jiném kódování → \\udcXX (platný JSON)
            json.dump(self.st, f, ensure_ascii=False)
        os.chmod(p + ".tmp", 0o644)
        os.replace(p + ".tmp", p)
        if os.path.exists(os.path.join(DIR, self.id + ".cancel")):
            raise Cancel()

    def err(self, path, e):
        self.st["nerr"] += 1
        msg = e.strerror if isinstance(e, OSError) and e.strerror else str(e)
        if isinstance(e, OSError) and e.errno in (errno.EACCES, errno.EPERM):
            msg = "bez oprávnění"
        elif isinstance(e, OSError) and e.errno == errno.ENOSPC:
            msg = "v cíli došlo místo"
        if len(self.st["errors"]) < 200:
            self.st["errors"].append({"path": path, "msg": msg})
        if isinstance(e, OSError) and e.errno in (errno.ENOSPC, errno.EDQUOT):
            raise e                                       # dál to nemá smysl

    # ---------------------------------------------------------- spočítat předem (průběh v %)
    def scan(self, dfd, name, rel):
        try:
            s = lst(dfd, name)
        except OSError:
            return
        if _st.S_ISDIR(s.st_mode):
            try:
                fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | NOF, dir_fd=dfd)
            except OSError:
                self.st["total_files"] += 1
                return
            try:
                with os.scandir(fd) as it:
                    kids = [e.name for e in it if not (rel == "" and e.name in SKIP)]
                for k in kids:
                    if k in SKIP or k.startswith(CANARY):
                        continue
                    self.scan(fd, k, rel + "/" + k)
            finally:
                os.close(fd)
        else:
            self.st["total_files"] += 1
            self.st["total_bytes"] += s.st_size if _st.S_ISREG(s.st_mode) else 0
        self.write()

    # ---------------------------------------------------------- kopie
    def copy_file(self, sfd, name, dfd, dname, s, rel):
        self.st["cur"] = rel
        if _st.S_ISLNK(s.st_mode):
            target = os.readlink(name, dir_fd=sfd)
            if lexists(dfd, dname):
                os.unlink(dname, dir_fd=dfd)
            os.symlink(target, dname, dir_fd=dfd)
            self.st["done_files"] += 1
            return
        if not _st.S_ISREG(s.st_mode):
            self.st["skipped"] += 1                       # zařízení, roury, sokety – na NASu nemají co dělat
            return
        src = os.open(name, os.O_RDONLY | NOF, dir_fd=sfd)
        tmp = f".holbox-{self.id}-{dname}"[:250]
        try:
            dst = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | NOF, 0o600, dir_fd=dfd)
            try:
                left, fast = s.st_size, True
                while left > 0:
                    n = 0
                    if fast:
                        try:                              # ZFS: kopie bloků bez čtení a zápisu dat, když to jde
                            n = os.copy_file_range(src, dst, min(CHUNK, left))
                        except OSError as e:
                            if e.errno in (errno.EXDEV, errno.EINVAL, errno.ENOSYS, errno.EOPNOTSUPP, errno.ETXTBSY):
                                fast = False
                                continue
                            raise
                    else:
                        b = os.read(src, min(CHUNK // 4, left))
                        mv = memoryview(b)
                        while mv:
                            w = os.write(dst, mv)
                            mv = mv[w:]
                        n = len(b)
                    if n == 0:
                        break                             # soubor se mezitím zkrátil
                    left -= n
                    self.st["done_bytes"] += n
                    self.write()
                os.fchmod(dst, (s.st_mode & 0o777) | 0o060)   # skupina uživatelů NASu zapisuje dál (bez setuid)
                os.utime(dst, ns=(s.st_atime_ns, s.st_mtime_ns))
            finally:
                os.close(dst)
            os.rename(tmp, dname, src_dir_fd=dfd, dst_dir_fd=dfd)   # až celý soubor – přepis je naráz
            tmp = None
        finally:
            os.close(src)
            if tmp:
                try:
                    os.unlink(tmp, dir_fd=dfd)
                except OSError:
                    pass
        self.st["done_files"] += 1

    def copy(self, sfd, name, dfd, dname, rel, top=False, move=False):
        """Zkopíruje položku; s move=True po úspěšné kopii smaže originál (přesun mezi datasety / pooly)."""
        try:
            s = lst(sfd, name)
        except OSError as e:
            self.err(rel, e)
            return False
        exists = lexists(dfd, dname)
        if move and is_mount(sfd, s):
            self.err(rel, OSError(errno.EBUSY, DS_MSG))
            return False
        if _st.S_ISDIR(s.st_mode):
            try:
                if exists and not _st.S_ISDIR(lst(dfd, dname).st_mode):
                    if self.conflict == "skip":
                        self.st["skipped"] += 1
                        return False
                    if self.conflict == "rename":
                        dname = free_name(dfd, dname)
                    else:
                        os.unlink(dname, dir_fd=dfd)
                    exists = False
                if not exists:
                    os.mkdir(dname, 0o775, dir_fd=dfd)
                cfd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | NOF, dir_fd=sfd)
            except OSError as e:
                self.err(rel, e)
                return False
            ok = True
            try:
                tfd = os.open(dname, os.O_RDONLY | os.O_DIRECTORY | NOF, dir_fd=dfd)
                try:
                    with os.scandir(cfd) as it:
                        kids = sorted(e.name for e in it)
                    for k in kids:
                        if k in SKIP or k.startswith(CANARY) or k.startswith(f".holbox-{self.id}-"):
                            continue
                        ok = self.copy(cfd, k, tfd, k, rel + "/" + k, move=move) and ok
                    if not exists:
                        os.fchmod(tfd, (s.st_mode & 0o777) | 0o070 | (os.fstat(tfd).st_mode & _st.S_ISGID))
                        os.utime(tfd, ns=(s.st_atime_ns, s.st_mtime_ns))
                finally:
                    os.close(tfd)
            except OSError as e:
                self.err(rel, e)
                ok = False
            finally:
                os.close(cfd)
            if move and ok:
                try:
                    os.rmdir(name, dir_fd=sfd)
                except OSError as e:
                    if e.errno != errno.ENOTEMPTY:      # zbyla v ní složka koše / snapshotů – originál zůstane
                        self.err(rel, e)
            return ok
        if exists:
            if self.conflict == "skip":
                self.st["skipped"] += 1
                self.st["done_bytes"] += s.st_size if _st.S_ISREG(s.st_mode) else 0
                return False
            if self.conflict == "rename" or (top and self.spec.get("same_dir")):
                dname = free_name(dfd, dname)
            elif _st.S_ISDIR(lst(dfd, dname).st_mode):
                self.err(rel, OSError(errno.EISDIR, "v cíli je složka se stejným jménem"))
                return False
        try:
            self.copy_file(sfd, name, dfd, dname, s, rel)
        except Cancel:
            raise
        except OSError as e:
            self.err(rel, e)
            return False
        if move:
            try:
                os.unlink(name, dir_fd=sfd)
            except OSError as e:
                self.err(rel, e)
                return False
        return True

    # ---------------------------------------------------------- přesun
    def move(self, sfd, name, dfd, rel, same_fs):
        dname = name
        if same_fs:
            try:
                s = lst(sfd, name)
                if is_mount(sfd, s):
                    self.err(rel, OSError(errno.EBUSY, DS_MSG))
                    return
                if lexists(dfd, dname):
                    d = lst(dfd, dname)
                    if self.conflict == "skip":
                        self.st["skipped"] += 1
                        self.add_done(s)
                        return
                    if self.conflict == "rename":
                        dname = free_name(dfd, dname)
                    elif _st.S_ISDIR(s.st_mode) and _st.S_ISDIR(d.st_mode):
                        self.copy(sfd, name, dfd, dname, rel, top=True, move=True)   # sloučit složky
                        return
                    elif _st.S_ISDIR(s.st_mode) != _st.S_ISDIR(d.st_mode):
                        self.err(rel, OSError(errno.EEXIST, "v cíli je jiný typ položky se stejným jménem"))
                        return
                self.st["cur"] = rel
                os.rename(name, dname, src_dir_fd=sfd, dst_dir_fd=dfd)        # stejný dataset = okamžitě
                self.add_done(s)
                return
            except OSError as e:
                if e.errno != errno.EXDEV:
                    self.err(rel, e)
                    return
        self.copy(sfd, name, dfd, dname, rel, top=True, move=True)

    def add_done(self, s):
        """Hotový přesun bez kopírování: do průběhu přičíst, co bylo v plánu (soubory a bajty)."""
        if _st.S_ISDIR(s.st_mode):
            self.st["done_files"] += self.cur_scan.get("f", 0)
            self.st["done_bytes"] += self.cur_scan.get("b", 0)
        else:
            self.st["done_files"] += 1
            self.st["done_bytes"] += s.st_size if _st.S_ISREG(s.st_mode) else 0

    # ---------------------------------------------------------- mazání
    def rmtree(self, dfd, name, rel):
        s = lst(dfd, name)
        if is_mount(dfd, s):
            raise OSError(errno.EBUSY, DS_MSG)
        if _st.S_ISDIR(s.st_mode):
            fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | NOF, dir_fd=dfd)
            try:
                with os.scandir(fd) as it:
                    kids = [e.name for e in it]
                for k in kids:
                    try:
                        self.rmtree(fd, k, rel + "/" + k)
                    except Cancel:
                        raise
                    except OSError as e:
                        self.err(rel + "/" + k, e)
            finally:
                os.close(fd)
            os.rmdir(name, dir_fd=dfd)
        else:
            os.unlink(name, dir_fd=dfd)
            self.st["done_files"] += 1
            self.st["done_bytes"] += s.st_size if _st.S_ISREG(s.st_mode) else 0
            self.st["cur"] = rel
            self.write()

    def to_trash(self, sfd, name, it):
        """Do koše složky: <dataset>/.recycle/<uživatel>/<cesta v datasetu> – stejný souborový systém, přesun okamžitě.
        Stejné jméno v koši → „Copy #1 of …“ jako u Samby (recycle:versions), stránka Koš to umí obnovit."""
        parts = [self.spec.get("trash_user") or "spravce"] + split_rel(it["trash_rel"])[:-1]
        fd = open_dir(it["ds_mp"])
        try:
            for p in [".recycle"] + parts:
                try:
                    os.mkdir(p, 0o770, dir_fd=fd)
                except FileExistsError:
                    pass
                nfd = os.open(p, os.O_RDONLY | os.O_DIRECTORY | NOF, dir_fd=fd)
                os.close(fd)
                fd = nfd
            dname, i = name, 1
            while lexists(fd, dname):
                dname, i = f"Copy #{i} of {name}", i + 1
            s = lst(sfd, name)
            if is_mount(sfd, s):
                raise OSError(errno.EBUSY, DS_MSG)
            os.rename(name, dname, src_dir_fd=sfd, dst_dir_fd=fd)
            os.utime(dname, dir_fd=fd, follow_symlinks=False) if not _st.S_ISLNK(s.st_mode) else None   # čas smazání
            self.st["trash"] += 1
            self.add_done(s)
        finally:
            os.close(fd)

    # ---------------------------------------------------------- běh
    def run(self):
        sp = self.spec
        self.write(force=True)
        sfd = dfd = None
        try:
            sfd = open_dir(sp["src_root"], split_rel(sp["src_rel"]))
            dfd = open_dir(sp["dst_root"], split_rel(sp["dst_rel"])) if self.op in ("copy", "move") else None
            per = {}
            for it in sp["items"]:                        # plán: kolik souborů a bajtů – pro průběh v procentech
                f0, b0 = self.st["total_files"], self.st["total_bytes"]
                self.scan(sfd, it["name"], it["name"])
                per[it["name"]] = {"f": self.st["total_files"] - f0, "b": self.st["total_bytes"] - b0}
            if self.op != "delete" and not sp.get("same_fs") and sp.get("dst_free") is not None \
                    and self.st["total_bytes"] > sp["dst_free"] and not sp.get("same_pool"):
                raise OSError(errno.ENOSPC, "v cíli není dost místa")
            self.st["state"] = "running"
            self.write(force=True)
            for it in sp["items"]:
                name = it["name"]
                self.cur_scan = per.get(name, {})
                if not lexists(sfd, name):
                    self.err(name, OSError(errno.ENOENT, "položka už neexistuje"))
                    continue
                if self.op == "copy":
                    self.copy(sfd, name, dfd, name, name, top=True)
                elif self.op == "move":
                    self.move(sfd, name, dfd, name, sp.get("same_fs"))
                elif it.get("trash"):
                    try:
                        self.to_trash(sfd, name, it)
                    except OSError as e:
                        self.err(name, e)
                else:
                    try:
                        self.rmtree(sfd, name, name)
                    except Cancel:
                        raise
                    except OSError as e:
                        self.err(name, e)
                self.write()
            self.st["state"] = "done" if not self.st["nerr"] else "warn"
        except Cancel:
            self.st["state"] = "cancelled"
        except OSError as e:                              # konec celé úlohy (málo místa, zdroj zmizel…) – hláška, ne pád
            full = e.errno in (errno.ENOSPC, errno.EDQUOT)
            self.st["state"] = "error"
            self.st["error"] = ("v cíli není dost místa" if self.st["state"] and not self.st["done_bytes"] else "v cíli došlo místo") \
                if full else ("bez oprávnění" if e.errno in (errno.EACCES, errno.EPERM) else (e.strerror or str(e)))
        except Exception as e:                            # noqa – cokoli jiného: stav „chyba“ s hláškou, úloha nevisí
            self.st["state"], self.st["error"] = "error", str(e)[:200]
        finally:
            for fd in (sfd, dfd):
                if fd is not None:
                    os.close(fd)
            self.st["cur"] = ""
            self.st["ended"] = int(time.time())
            self.st["speed"] = 0
            try:
                self.write(force=True)
            except Cancel:
                pass
            try:
                os.remove(os.path.join(DIR, self.id + ".cancel"))
            except OSError:
                pass


def quick(q):
    """Okamžité akce v jedné složce: přejmenovat, nová složka."""
    fd = open_dir(q["root"], split_rel(q["rel"]))
    try:
        if q["op"] == "mkdir":
            os.mkdir(q["name"], 0o775, dir_fd=fd)        # setgid nadřazené složky (skupina uživatelů) dědí sama
            return {"name": q["name"]}
        if q["op"] == "rename":
            if is_mount(fd, lst(fd, q["name"])):
                raise OSError(errno.EBUSY, DS_MSG)
            if lexists(fd, q["new"]):
                raise OSError(errno.EEXIST, "položka s tímto jménem už existuje")
            os.rename(q["name"], q["new"], src_dir_fd=fd, dst_dir_fd=fd)
            return {"name": q["new"]}
        raise ValueError("neznámá akce")
    finally:
        os.close(fd)


def main():
    if sys.argv[1:2] == ["run"] and len(sys.argv) == 3:
        os.umask(0o002)
        Job(sys.argv[2]).run()
        return 0
    if sys.argv[1:2] == ["quick"] and len(sys.argv) == 3:
        os.umask(0o002)
        try:
            print(json.dumps({"ok": quick(json.loads(sys.argv[2]))}))
        except FileExistsError:
            print(json.dumps({"err": "položka s tímto jménem už existuje"}))
        except OSError as e:
            if e.errno == errno.EBUSY:
                print(json.dumps({"err": DS_MSG}))
                return 0
            print(json.dumps({"err": "bez oprávnění" if e.errno in (errno.EACCES, errno.EPERM) else (e.strerror or str(e))}))
        return 0
    print("použití: fileops.py run <id> | quick '<json>'", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
