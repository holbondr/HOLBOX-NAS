#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – „Co zabírá místo“: projde složku (dataset) a spočítá velikost podsložek a největší soubory (root).

Spouští ho pomocník (op space_scan) jako dočasnou jednotku systemd s nízkou prioritou:
  space.py scan <dataset>
Výsledek: /var/lib/archa-nas/space/<dataset>.json – strom složek (jen dost velké složky, malé se sečtou do rodiče),
u každé složky pár největších souborů přímo v ní, a největší soubory celé složky. Velikost = skutečně zabrané místo
na disku (po kompresi, jako ve Využití místa). Vnořené datasety se jen označí – mají svůj vlastní rozbor.
Symbolické odkazy se nenásledují, snapshoty (.zfs) se neprocházejí, pevné odkazy se počítají jednou.

Navíc chytré seznamy: místo podle typu souborů, staré velké soubory (≥ 1 GB, 2 roky beze změny) a duplicity.
Duplicity se hledají šetrně: jen soubory se stejnou velikostí (≥ 1 MB), mezi nimi stejný začátek a konec
(64 kB) a teprve nakonec celý kontrolní součet – disky se čtou jen tam, kde je opravdu podezření.
"""
import hashlib
import heapq
import json
import os
import pwd
import stat
import subprocess
import sys
import time

DIR = "/var/lib/archa-nas/space"
sys.setrecursionlimit(20000)   # hluboko vnořené složky
TOP_DIR_FILES = 8         # největší soubory přímo ve složce
TOP_FILES = 60            # největší soubory celé složky (datasetu)
MAX_NODES = 30000         # víc složek se do výsledku neuloží – menší se sečtou do rodiče
OLD_MIN, OLD_AGE, OLD_MAX = 10 ** 9, 2 * 365 * 86400, 300      # staré velké soubory: ≥ 1 GB, 2 roky, nejvýš 300
DUP_MIN = 1 << 20         # duplicity jen u souborů od 1 MB (menší místo neušetří)
DUP_CAND_MAX = 2_000_000  # víc kandidátů se nesbírá (paměť)
DUP_GROUPS = 300          # výsledek: nejvíc 300 skupin (podle zbytečně zabraného místa), v každé nejvýš 20 cest
SAMPLE = 64 * 1024
TYPES = {
    "video": "mp4 m4v mkv avi mov wmv mpg mpeg ts mts m2ts webm flv 3gp vob",
    "foto": "jpg jpeg png heic heif gif bmp tif tiff webp raw cr2 cr3 nef arw dng orf rw2 raf psd svg",
    "hudba": "mp3 flac wav m4a aac ogg opus wma aiff alac",
    "dokumenty": "pdf doc docx xls xlsx ppt pptx odt ods odp txt rtf csv md epub mobi pages numbers key",
    "archivy": "zip rar 7z tar gz tgz bz2 xz zst",
    "disky": "iso img vmdk vdi vhd vhdx qcow2 dmg wim",
    "zalohy": "bak tib vbk vib vbm pst ost mrimg spf",
    "programy": "exe msi apk deb rpm pkg appimage",
}
EXT_TYPE = {e: t for t, v in TYPES.items() for e in v.split()}


def fname(ds):
    return os.path.join(DIR, ds.replace("/", "%") + ".json")


def save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", errors="backslashreplace") as f:       # názvy v jiném kódování
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.chmod(tmp, 0o640)
    os.replace(tmp, path)


def zget(ds, prop):
    return subprocess.run(["zfs", "get", "-Hp", "-o", "value", prop, ds], capture_output=True, text=True).stdout.strip()


def scan(ds):
    os.makedirs(DIR, mode=0o750, exist_ok=True)
    out = fname(ds)
    mp = zget(ds, "mountpoint")
    if zget(ds, "mounted") != "yes" or not mp.startswith("/") or not os.path.isdir(mp):
        save(out, {"ds": ds, "error": "složka není připojená", "time": int(time.time())})
        return 1
    t0 = time.time()
    prev = {}
    try:
        prev = json.load(open(out))
    except (OSError, ValueError):
        pass
    state = {"ds": ds, "running": True, "started": int(t0), "files": 0, "bytes": 0}
    if prev.get("tree"):                                    # starý výsledek zůstane vidět, dokud nedoběhne nový
        state["prev"] = {k: prev[k] for k in ("time", "total", "files", "dirs", "tree", "top", "mp", "dur", "old", "types", "dups", "atime") if k in prev}
    save(out, state)
    root_dev = os.lstat(mp).st_dev
    seen_ino = set()
    nodes = {}                                              # rel → [size, files, dirs?, topfiles(heap), children]
    top = []                                                # (size, rel path, mtime, used, uid) – heap největších souborů
    old, types, by_size, n_cand = [], {}, {}, [0]
    atime_on = zget(ds, "atime") == "on"
    old_limit = time.time() - OLD_AGE
    n_files, n_bytes, last = 0, 0, time.time()

    def walk(path, rel):
        nonlocal n_files, n_bytes, last
        size, files, here = 0, 0, []
        kids = []
        try:
            it = os.scandir(path)
        except OSError:
            return 0, 0, [], []
        with it:
            for e in it:
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                if stat.S_ISDIR(st.st_mode):
                    if rel == "" and e.name in (".zfs", ".holbox"):   # .holbox = zálohy nastavení na kořeni poolu
                        continue
                    crel = e.name if not rel else rel + "/" + e.name
                    if st.st_dev != root_dev:                # vnořený dataset (nebo jiný připojený systém souborů)
                        kids.append({"n": e.name, "ds": True})
                        continue
                    s2, f2 = walk(e.path, crel)[:2]
                    size += s2 + st.st_blocks * 512
                    files += f2
                    kids.append({"n": e.name, "s": s2 + st.st_blocks * 512, "f": f2})
                else:
                    if st.st_nlink > 1 and not stat.S_ISDIR(st.st_mode):
                        k = (st.st_dev, st.st_ino)
                        if k in seen_ino:
                            continue
                        seen_ino.add(k)
                    b = st.st_blocks * 512
                    size += b
                    files += 1
                    n_files += 1
                    n_bytes += b
                    if stat.S_ISREG(st.st_mode) and b > 0 and not e.name.startswith("_holbox_hlidac"):   # bez návnad hlídače
                        frel = e.name if not rel else rel + "/" + e.name
                        if len(here) < TOP_DIR_FILES:
                            heapq.heappush(here, (b, e.name))
                        elif b > here[0][0]:
                            heapq.heapreplace(here, (b, e.name))
                        it = (b, frel, int(st.st_mtime), int(max(st.st_atime, st.st_mtime)) if atime_on else int(st.st_mtime), st.st_uid)
                        if len(top) < TOP_FILES:
                            heapq.heappush(top, it)
                        elif b > top[0][0]:
                            heapq.heapreplace(top, it)
                        ext = file_ext(e.name)
                        t = types.setdefault(EXT_TYPE.get(ext, "ostatni"), [0, 0])
                        t[0] += b
                        t[1] += 1
                        if b >= OLD_MIN and it[3] < old_limit:
                            if len(old) < OLD_MAX:
                                heapq.heappush(old, it)
                            elif b > old[0][0]:
                                heapq.heapreplace(old, it)
                        if st.st_size >= DUP_MIN and n_cand[0] < DUP_CAND_MAX:
                            by_size.setdefault(st.st_size, []).append((frel, b))
                            n_cand[0] += 1
        if time.time() - last > 2:
            last = time.time()
            state.update(files=n_files, bytes=n_bytes)
            try:
                save(out, state)
            except OSError:
                pass
        nodes[rel] = [size, files, sorted(here, reverse=True), kids]
        return size, files, here, kids

    total, files = walk(mp, "")[:2]
    # malé složky ořezat, ať výsledek nebobtná (miliony složek): drží se jen ty nad prahem
    keep = set(nodes)
    if len(nodes) > MAX_NODES:                              # největší složky (při shodě mělčí) + všechny jejich nadřazené
        keep = set(sorted(nodes, key=lambda k: (-nodes[k][0], k.count("/")))[:MAX_NODES]) | {""}
        for k in list(keep):
            while k:
                k = k.rpartition("/")[0]
                if k in keep:
                    break
                keep.add(k)
    tree = {}
    for rel in keep:
        size, f, here, kids = nodes[rel]
        tree[rel] = {"s": size, "f": f, "top": [[n, b] for b, n in here],
                     "k": [k for k in kids if k.get("ds") or (rel + "/" + k["n"] if rel else k["n"]) in keep],
                     "small": sum(k["s"] for k in kids if not k.get("ds") and (rel + "/" + k["n"] if rel else k["n"]) not in keep)}
    dups = find_dups(mp, by_size, state, out)
    users = {}

    def owner(uid):
        if uid not in users:
            try:
                users[uid] = pwd.getpwuid(uid).pw_name
            except KeyError:
                users[uid] = str(uid)
        return users[uid]

    def fmeta(lst):
        return [[p, b, mt, used, owner(uid)] for b, p, mt, used, uid in sorted(lst, reverse=True)]
    save(out, {"ds": ds, "mp": mp, "time": int(time.time()), "dur": int(time.time() - t0), "total": total,
               "files": files, "dirs": len(nodes), "tree": tree, "top": fmeta(top), "old": fmeta(old), "atime": atime_on,
               "types": {k: v for k, v in sorted(types.items(), key=lambda x: -x[1][0])}, "dups": dups})
    return 0


def file_ext(name):
    """Přípona pro typ souboru; verze a koš Nextcloudu („foto.jpg.v1786131484“, „.d1786…“) podle původní přípony."""
    parts = name.lower().split(".")
    if len(parts) > 2 and len(parts[-1]) > 6 and parts[-1][0] in "vd" and parts[-1][1:].isdigit():
        parts.pop()
    return parts[-1] if len(parts) > 1 and parts[0] != "" or len(parts) > 2 else ""


def ropen(path):
    """Soubor ke čtení (rozbor běží jako root): ne symbolický odkaz ani roura, které tam mezitím někdo podstrčil."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise OSError("není obyčejný soubor")
    return os.fdopen(fd, "rb", buffering=0)


def sample(path, size):
    """Začátek a konec souboru – rychlé síto před celým kontrolním součtem."""
    h = hashlib.blake2b(digest_size=16)
    with ropen(path) as f:
        h.update(f.read(SAMPLE))
        if size > 2 * SAMPLE:
            f.seek(size - SAMPLE)
            h.update(f.read(SAMPLE))
    return h.hexdigest()


def full(path, prog):
    h = hashlib.blake2b(digest_size=20)
    with ropen(path) as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
            prog(len(b))
    return h.hexdigest()


def find_dups(mp, by_size, state, out):
    """Stejné soubory: stejná velikost → stejný začátek a konec → stejný celý obsah (blake2b)."""
    groups = [(size, lst) for size, lst in by_size.items() if len(lst) > 1]
    by_size.clear()
    todo = sum(size * len(lst) for size, lst in groups)
    done, last = [0], [time.time()]
    state.update(phase="dup", dup_todo=todo, dup_done=0)
    save(out, state)

    def prog(n):
        done[0] += n
        if time.time() - last[0] > 2:
            last[0] = time.time()
            state["dup_done"] = done[0]
            try:
                save(out, state)
            except OSError:
                pass
    res = []
    for size, lst in sorted(groups, key=lambda g: -g[0]):
        by_s = {}
        for rel, b in lst:
            try:
                by_s.setdefault(sample(os.path.join(mp, rel), size), []).append((rel, b))
            except OSError:
                pass
        for cand in by_s.values():
            if len(cand) < 2:
                prog(size * len(cand))
                continue
            by_h = {}
            for rel, b in cand:
                try:
                    by_h.setdefault(full(os.path.join(mp, rel), prog), []).append((rel, b))
                except OSError:
                    pass
            for same in by_h.values():
                if len(same) > 1:
                    same.sort(key=lambda x: (x[0].count("/"), x[0]))
                    res.append({"size": size, "n": len(same), "waste": sum(b for _, b in same[1:]),
                                "paths": [r for r, _ in same[:20]]})
    res.sort(key=lambda g: -g["waste"])
    return {"groups": res[:DUP_GROUPS], "count": len(res), "waste": sum(g["waste"] for g in res),
            "files": sum(g["n"] for g in res)}


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "scan":
        sys.exit(scan(sys.argv[2]))
    print("použití: space.py scan <dataset>", file=sys.stderr)
    sys.exit(2)
