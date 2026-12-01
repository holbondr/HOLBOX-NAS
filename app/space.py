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
"""
import heapq
import json
import os
import stat
import subprocess
import sys
import time

DIR = "/var/lib/archa-nas/space"
sys.setrecursionlimit(20000)   # hluboko vnořené složky
TOP_DIR_FILES = 8         # největší soubory přímo ve složce
TOP_FILES = 60            # největší soubory celé složky (datasetu)
MAX_NODES = 30000         # víc složek se do výsledku neuloží – menší se sečtou do rodiče


def fname(ds):
    return os.path.join(DIR, ds.replace("/", "%") + ".json")


def save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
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
        state["prev"] = {k: prev[k] for k in ("time", "total", "files", "dirs", "tree", "top", "mp", "dur") if k in prev}
    save(out, state)
    root_dev = os.lstat(mp).st_dev
    seen_ino = set()
    nodes = {}                                              # rel → [size, files, dirs?, topfiles(heap), children]
    top = []                                                # (size, rel path) – heap největších souborů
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
                    if rel == "" and e.name == ".zfs":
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
                        if len(top) < TOP_FILES:
                            heapq.heappush(top, (b, frel))
                        elif b > top[0][0]:
                            heapq.heapreplace(top, (b, frel))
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
    save(out, {"ds": ds, "mp": mp, "time": int(time.time()), "dur": int(time.time() - t0), "total": total,
               "files": files, "dirs": len(nodes), "tree": tree, "top": [[p, b] for b, p in sorted(top, reverse=True)]})
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "scan":
        sys.exit(scan(sys.argv[2]))
    print("použití: space.py scan <dataset>", file=sys.stderr)
    sys.exit(2)
