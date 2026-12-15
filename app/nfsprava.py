#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – práva souborů z NFS ve složkách s kvótou (služba archa-nas-nfsprava, root).

Ve složce s kvótou na uživatele patří soubory ze sdílení pro Windows a z FTP/SFTP přihlášenému uživateli a ostatní
k nim mají přístup přes společnou skupinu archa-users (práva 664 / složky 2775). NFS zapisuje jako účet nas, ale práva
nového souboru určuje počítač s NFS (obvykle umask 022 → 644 / 755) – takový soubor by pak ostatní nepřepsali
a do takové složky by nezapsali. Služba proto u souborů a složek účtu nas v těchto složkách doplní zápis pro skupinu
(jako převod složky při první kvótě) hned, jak vzniknou nebo se jim změní práva.

Které složky: /var/lib/archa-nas/nfs-skupina.json (zapisuje pomocník při uložení sdílení) = přípojné body sdílených
složek s kvótou exportovaných přes NFS pro zápis + jejich podsložek (datasetů). Každá je vlastní souborový systém ZFS
→ jedna skupina fanotify (FAN_MARK_FILESYSTEM, události se jménem souboru). Při přidání složky jednorázově projde
stávající soubory (soubory z NFS z doby před touto službou).
"""
import ctypes
import grp
import json
import os
import pwd
import select
import stat
import struct
import sys
import time

LIST = "/var/lib/archa-nas/nfs-skupina.json"
DONE = "/var/lib/archa-nas/nfs-skupina-hotovo.json"   # složky, které už prošly jednorázovou kontrolou
SMB_USER, SMB_GROUP = "nas", "archa-users"

FAN_CLOEXEC, FAN_NONBLOCK, FAN_CLASS_NOTIF = 0x1, 0x2, 0x0
FAN_REPORT_DFID_NAME = 0x00000c00                    # FAN_REPORT_DIR_FID | FAN_REPORT_NAME
FAN_MARK_ADD, FAN_MARK_FILESYSTEM = 0x1, 0x100
FAN_ATTRIB, FAN_CLOSE_WRITE, FAN_MOVED_TO, FAN_CREATE, FAN_ONDIR = 0x4, 0x8, 0x80, 0x100, 0x40000000
FAN_Q_OVERFLOW = 0x4000
MASK = FAN_ATTRIB | FAN_CLOSE_WRITE | FAN_MOVED_TO | FAN_CREATE | FAN_ONDIR
INFO_DFID_NAME, INFO_DFID = 2, 3
AT_FDCWD = -100
O_PATH = 0o10000000

libc = ctypes.CDLL(None, use_errno=True)
libc.fanotify_init.argtypes = [ctypes.c_uint, ctypes.c_uint]
libc.fanotify_mark.argtypes = [ctypes.c_int, ctypes.c_uint, ctypes.c_uint64, ctypes.c_int, ctypes.c_char_p]
libc.open_by_handle_at.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def ids():
    return pwd.getpwnam(SMB_USER).pw_uid, grp.getgrnam(SMB_GROUP).gr_gid, pwd.getpwnam(SMB_USER).pw_gid


def fix_fd(fd, uid, ugid, ngid):
    """Soubor / složka účtu nas (otevřená O_PATH, bez následování odkazů) → zápis pro skupinu archa-users."""
    st = os.fstat(fd)
    if st.st_uid != uid or not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode)):
        return False
    p = f"/proc/self/fd/{fd}"
    changed = False
    if st.st_gid == ngid:                             # z doby, kdy NFS zapisoval se skupinou nas
        os.chown(p, -1, ugid)
        changed = True
    elif st.st_gid != ugid:                           # jiná skupina = ruční úprava, nechat
        return False
    want = stat.S_IMODE(st.st_mode) | (0o2070 if stat.S_ISDIR(st.st_mode) else 0o060)
    if want != stat.S_IMODE(st.st_mode):
        os.chmod(p, want)
        changed = True
    return changed


def fix_at(dfd, name, ids_):
    try:
        fd = os.open(name, O_PATH | os.O_NOFOLLOW, dir_fd=dfd)
    except OSError:
        return False
    try:
        return fix_fd(fd, *ids_)
    except OSError:
        return False
    finally:
        os.close(fd)


def sweep(mp, ids_):
    """Jednorázová kontrola stávajících souborů ve složce (jen tento souborový systém, bez odkazů, bez .zfs)."""
    n = 0
    dev = os.stat(mp).st_dev
    for top, dirs, files, dfd in os.fwalk(mp, follow_symlinks=False):
        if os.fstat(dfd).st_dev != dev:               # podsložka-dataset má vlastní kontrolu
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if not (top == mp and d == ".zfs")]
        for name in dirs + files:
            n += fix_at(dfd, name, ids_)
    fd = os.open(mp, O_PATH | os.O_DIRECTORY)
    try:
        n += fix_fd(fd, *ids_)
    finally:
        os.close(fd)
    return n


class Watch:
    """Jedna složka (souborový systém ZFS) = jedna skupina fanotify."""

    def __init__(self, mp):
        self.mp = mp
        self.fd = libc.fanotify_init(FAN_CLASS_NOTIF | FAN_CLOEXEC | FAN_NONBLOCK | FAN_REPORT_DFID_NAME, os.O_RDONLY)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), "fanotify_init")
        if libc.fanotify_mark(self.fd, FAN_MARK_ADD | FAN_MARK_FILESYSTEM, MASK, AT_FDCWD, mp.encode()) < 0:
            e = ctypes.get_errno()
            os.close(self.fd)
            raise OSError(e, "fanotify_mark " + mp)
        self.me = os.getpid()                         # přípojný bod se otevírá jen na chvíli (jinak by složka byla
        self.mfd = -1                                 # „používaná“ – nešla by smazat, odpojit ani pool vysunout)

    def close(self):
        try:
            os.close(self.fd)
        except OSError:
            pass

    def handle(self, ids_):
        try:
            buf = os.read(self.fd, 65536)
        except BlockingIOError:
            return
        try:
            self.mfd = os.open(self.mp, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)   # O_PATH open_by_handle_at nebere
        except OSError:
            return
        try:
            self._events(buf, ids_)
        finally:
            os.close(self.mfd)
            self.mfd = -1

    def _events(self, buf, ids_):
        off = 0
        while off + 24 <= len(buf):
            ev_len, _ver, _res, meta_len, mask, _fd, pid = struct.unpack_from("=IBBHQii", buf, off)
            if ev_len < 24:
                break
            if pid == self.me:                        # vlastní úprava práv (FAN_ATTRIB) – nic nedělat
                off += ev_len
                continue
            if mask & FAN_Q_OVERFLOW:                 # ztracené události → projít složku znovu
                sweep(self.mp, ids_)
            i = off + meta_len
            while i + 4 <= off + ev_len:
                typ, _pad, ln = struct.unpack_from("=BBH", buf, i)
                if ln < 4:
                    break
                if typ == INFO_DFID_NAME:
                    hb, = struct.unpack_from("=I", buf, i + 12)          # za hlavičkou 4 B + fsid 8 B
                    fh = bytes(buf[i + 12:i + 20 + hb])                 # struct file_handle (bytes, type, f_handle)
                    name = bytes(buf[i + 20 + hb:i + ln]).split(b"\0", 1)[0]
                    self.fix(fh, name, ids_)
                i += ln
            off += ev_len

    def fix(self, fh, name, ids_):
        if not name or name == b".":
            return
        try:
            dfd = libc.open_by_handle_at(self.mfd, fh, O_PATH | os.O_DIRECTORY)
        except Exception:  # noqa
            return
        if dfd < 0:
            return
        try:
            fix_at(dfd, name.decode(errors="surrogateescape"), ids_)
        finally:
            os.close(dfd)


def wanted():
    try:
        with open(LIST) as f:
            v = json.load(f)
        return [p for p in v if isinstance(p, str) and p.startswith("/") and os.path.ismount(p)] if isinstance(v, list) else []
    except (OSError, ValueError):
        return []


def main():
    watches, failed = {}, {}                      # failed: složka → čas posledního neúspěšného pokusu
    try:
        with open(DONE) as f:
            done = set(json.load(f))
    except (OSError, ValueError):
        done = set()
    while True:
        try:
            ids_ = ids()
        except KeyError:
            time.sleep(30)
            continue
        want = set(wanted())                          # každé kolo: změněný seznam, odpojená / znovu připojená složka
        if want - {m for m, t in failed.items() if time.time() - t < 300} != set(watches):
            for m in [m for m in watches if m not in want or not os.path.ismount(m)]:
                watches.pop(m).close()
            for m in sorted(want - set(watches) - {m for m, t in failed.items() if time.time() - t < 300}):
                try:
                    watches[m] = Watch(m)
                except OSError as e:
                    if m not in failed:
                        log("nelze sledovat", m, e)
                    failed[m] = time.time()           # zkusit znovu až za 5 minut (bez zahlcení deníku)
                    continue
                failed.pop(m, None)
                if m not in done:
                    n = sweep(m, ids_)
                    log(f"{m}: zkontrolováno, upraveno {n}")
                    done.add(m)
            try:
                tmp = DONE + ".tmp"
                with open(tmp, "w") as f:
                    json.dump(sorted(done), f)
                os.replace(tmp, DONE)
            except OSError:
                pass
        if not watches:
            time.sleep(5)
            continue
        # krátký čas: seznam složek kontrolovat často (nová podsložka, odpojení)
        r, _, _ = select.select([w.fd for w in watches.values()], [], [], 2)
        for w in list(watches.values()):
            if w.fd in r:
                try:
                    w.handle(ids_)
                except Exception as e:  # noqa – jedna chyba nesmí zastavit službu
                    log("chyba", w.mp, e)


if __name__ == "__main__":
    main()
