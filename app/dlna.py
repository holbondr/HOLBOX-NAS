#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – sdílení do televize (DLNA / UPnP) přes MiniDLNA (ReadyMedia). Běží jako root (pomocník, systemd).

Složky se zaškrtnutým „Pro televize (DLNA)“ ve sdílení (shares.json → dlna) uvidí televize, Kodi, VLC… v domácí
síti – jen pro čtení, bez hesla. Program minidlna se nainstaluje až při prvním zapnutí (není v ISO); když žádná
složka DLNA nemá, služba se vypne. Skryté složky (.recycle koš, .zfs snapshoty) MiniDLNA sama přeskakuje.
Použití: dlna.py apply [rescan] | status"""
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request

SHARES = "/etc/mininas/shares.json"
CONFIG = "/etc/mininas/config.json"
CONF = "/etc/minidlna.conf"
STATE = "/var/lib/archa-nas/dlna.json"
DB_DIR = "/var/cache/minidlna"
PORT = 8200
GROUP = "archa-users"
ENV = dict(os.environ, DEBIAN_FRONTEND="noninteractive", LC_ALL="C")


def load_json(p, d):
    try:
        return json.load(open(p))
    except (OSError, ValueError):
        return d


def save_state(**kw):
    s = load_json(STATE, {})
    s.update(kw, t=int(time.time()))
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE + ".tmp", "w") as f:
        json.dump(s, f)
    os.chmod(STATE + ".tmp", 0o644)
    os.replace(STATE + ".tmp", STATE)


def sh(*a, check=True, timeout=120):
    p = subprocess.run(a, capture_output=True, text=True, timeout=timeout, env=ENV)
    if check and p.returncode:
        raise RuntimeError((p.stderr or p.stdout).strip()[-300:] or f"{a[0]} skončil kódem {p.returncode}")
    return p.stdout


def installed():
    return subprocess.run(["dpkg-query", "-W", "-f=${Status}", "minidlna"], capture_output=True, text=True).stdout == "install ok installed"


def apt_install():
    end = time.time() + 900
    for args in (["install", "-y", "--no-install-recommends", "minidlna"], ["update"], ["install", "-y", "--no-install-recommends", "minidlna"]):
        while True:
            p = subprocess.run(["apt-get", "-o", "DPkg::Lock::Timeout=600", *args], capture_output=True, text=True, timeout=1800, env=ENV)
            err = (p.stderr or p.stdout).strip()
            if p.returncode and "/lock" in err and time.time() < end:
                time.sleep(10)
                continue
            break
        if args[0] == "install" and p.returncode == 0:
            return
    raise RuntimeError("program minidlna se nepodařilo nainstalovat – je NAS připojený k internetu?")


def wanted():
    """Cesty sdílených složek s DLNA (jen připojené datasety datových poolů)."""
    mounts = {}
    for l in sh("zfs", "list", "-H", "-o", "name,mountpoint,mounted", "-t", "filesystem").splitlines():
        n, mp, m = l.split("\t")
        if m == "yes" and mp.startswith("/") and n.split("/")[0] not in ("rpool", "bpool"):
            mounts[n] = mp
    out = []
    for s in load_json(SHARES, []):
        if isinstance(s, dict) and s.get("dlna") and s.get("dataset") in mounts and mounts[s["dataset"]] != "/":
            out.append({"name": str(s.get("name", "")), "path": mounts[s["dataset"]]})
    return out


def friendly():
    n = str(load_json(CONFIG, {}).get("dlna_name") or "").strip()
    n = re.sub(r"[\r\n\"]", "", n)[:40]
    return n or f"Holbox ({socket.gethostname()})"


def iface():
    m = re.search(r"default via \S+ dev (\S+)", sh("ip", "-4", "route", "show", "default", check=False))
    return m.group(1) if m else ""


def apply(rescan=False):
    dirs = wanted()
    if not dirs:                                         # nic se nesdílí → vypnout (program zůstane nainstalovaný)
        if installed():
            sh("systemctl", "disable", "--now", "minidlna", check=False)
        save_state(enabled=False, error="", busy=False)
        return 0
    try:
        save_state(enabled=True, busy=True, error="")
        if not installed():
            apt_install()
        sh("usermod", "-aG", GROUP, "minidlna", check=False)     # čtení složek, které patří skupině archa-users
        ifc = iface()
        lines = ["# Generuje Holbox NAS – neupravovat ručně (Sdílené složky → Pro televize (DLNA))",
                 f"port={PORT}", "user=minidlna", f"friendly_name={friendly()}", f"db_dir={DB_DIR}", "log_dir=/var/log/minidlna",
                 "log_level=general,artwork,database,inotify,scanner,metadata,http,ssdp,tivo=warn",
                 "inotify=yes", "notify_interval=300", "enable_tivo=no", "strict_dlna=no", "wide_links=no",
                 "album_art_names=Cover.jpg/cover.jpg/AlbumArtSmall.jpg/albumartsmall.jpg/AlbumArt.jpg/albumart.jpg/Album.jpg/album.jpg/Folder.jpg/folder.jpg/Thumb.jpg/thumb.jpg",
                 *([f"network_interface={ifc}"] if ifc else []), *[f"media_dir={d['path']}" for d in dirs]]
        old = open(CONF).read() if os.path.exists(CONF) else ""
        new = "\n".join(lines) + "\n"
        changed = old != new
        if changed:
            with open(CONF + ".tmp", "w") as f:
                f.write(new)
            os.chmod(CONF + ".tmp", 0o644)
            os.replace(CONF + ".tmp", CONF)
        dirs_changed = [l for l in old.splitlines() if l.startswith("media_dir=")] != [l for l in lines if l.startswith("media_dir=")]
        if rescan or dirs_changed:                      # jiné složky → databázi postavit znovu (jinak by zůstaly staré soubory)
            sh("systemctl", "stop", "minidlna", check=False)
            for f in ("files.db", "files.db-journal"):
                if os.path.exists(os.path.join(DB_DIR, f)):
                    os.remove(os.path.join(DB_DIR, f))
        # zapínat jen vypnutou: „enable“ pokaždé znovu načte všechny služby (1–2 s) a Přehled na to čeká
        if sh("systemctl", "is-enabled", "minidlna", check=False).strip() != "enabled":
            sh("systemctl", "enable", "minidlna", check=False)
        sh("systemctl", "restart" if changed or rescan or dirs_changed else "start", "minidlna")
        save_state(enabled=True, busy=False, error="", dirs=[d["name"] for d in dirs])
        return 0
    except Exception as e:
        save_state(enabled=True, busy=False, error=str(e)[:300])
        return 1


def status():
    s = load_json(STATE, {})
    out = {"enabled": bool(s.get("enabled")), "error": s.get("error", ""), "installed": installed(), "name": friendly(),
           "dirs": s.get("dirs", []), "port": PORT}
    lu = sh("systemctl", "list-units", "--all", "--plain", "--no-legend", "--full", "archa-dlna.service", check=False).split()
    out["busy"] = len(lu) >= 3 and lu[2] in ("active", "activating")
    out["active"] = sh("systemctl", "is-active", "minidlna", check=False).strip() == "active"
    if out["active"]:                                    # počty souborů ze stavové stránky MiniDLNA
        try:
            html = urllib.request.urlopen(f"http://127.0.0.1:{PORT}/", timeout=3).read().decode(errors="replace")
            for k, w in (("audio", "Audio files"), ("video", "Video files"), ("image", "Image files")):
                m = re.search(rf"{w}</td><td>(\d+)", html)
                out[k] = int(m.group(1)) if m else None
            out["scanning"] = "Media scan in progress" in html
        except OSError:
            pass
    return out


PENDING = "/var/lib/archa-nas/dlna.pending"         # změna sdílení během běhu – zapíše pomocník


def main(a):
    if a[:1] == ["apply"]:
        rc = apply(rescan=a[1:2] == ["rescan"])
        for _ in range(5):                               # mezitím přišla další změna → nastavit znovu
            try:
                again = open(PENDING).read().strip()
                os.remove(PENDING)
            except OSError:
                break
            rc = apply(rescan=again == "rescan")
        return rc
    if a[:1] == ["status"]:
        print(json.dumps(status()))
        return 0
    print("použití: dlna.py apply [rescan] | status", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
