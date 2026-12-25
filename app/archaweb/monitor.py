# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – web: monitoring a Přehled."""
import os
import re
import psutil
import shutil
import socket
import threading
import time
from collections import deque
from flask import jsonify, request
from archaweb.core import (CONF, EVENTS, SHARES, SNAPCONF, USAGE_EVERY, USAGE_FILE, USAGE_KEEP, app, config, load_json,
    login_required, priv, run, save_json)


# ---------------------------------------------------------------- monitoring

HIST = deque(maxlen=150)   # ~5 min po 2 s
DISK_ACT = {}              # /dev/sdX → {"r": B/s, "w": B/s} za poslední sekundu (LED aktivity)


def disk_act_sampler():
    """Aktivita jednotlivých disků á 1 s – pro blikající LED v přehledu a úložišti."""
    def whole():
        try:
            return {d for d in os.listdir("/sys/block") if not d.startswith(("loop", "ram", "zd", "sr", "dm-"))}
        except OSError:
            return set()
    last, lt = psutil.disk_io_counters(perdisk=True), time.time()
    while True:
        time.sleep(1)
        now, cur = time.time(), psutil.disk_io_counters(perdisk=True)
        dt_ = max(now - lt, 0.001)
        act = {}
        for d in whole():
            if d in cur and d in last:
                act["/dev/" + d] = {"r": (cur[d].read_bytes - last[d].read_bytes) / dt_,
                                    "w": (cur[d].write_bytes - last[d].write_bytes) / dt_}
        DISK_ACT.clear()
        DISK_ACT.update(act)
        last, lt = cur, now


@app.get("/api/disks/activity")
@login_required
def api_disk_activity():
    return jsonify(DISK_ACT)


def sampler():
    psutil.cpu_percent(None)
    last = psutil.net_io_counters()
    lastd = psutil.disk_io_counters()
    lt = time.time()
    while True:
        time.sleep(2)
        now = time.time()
        n = psutil.net_io_counters()
        dk = psutil.disk_io_counters()
        dt = now - lt
        vm = psutil.virtual_memory()
        HIST.append({
            "t": int(now),
            "cpu": psutil.cpu_percent(None),
            "mem": vm.percent,
            "arc": round(arc_bytes() / vm.total * 100, 2) if vm.total else 0,   # cache ZFS – v „mem“ je započtená
            "rx": (n.bytes_recv - last.bytes_recv) / dt,
            "tx": (n.bytes_sent - last.bytes_sent) / dt,
            "dr": (dk.read_bytes - lastd.read_bytes) / dt,
            "dw": (dk.write_bytes - lastd.write_bytes) / dt,
        })
        last, lastd, lt = n, dk, now


def arc_bytes():
    """Velikost cache ZFS (ARC) – paměť, kterou ZFS při nedostatku sám uvolní."""
    try:
        for line in open("/proc/spl/kstat/zfs/arcstats"):
            if line.startswith("size "):
                return int(line.split()[2])
    except OSError:
        pass
    return 0


_usage_lock = threading.Lock()


def usage_sampler():
    """Historie obsazení poolů (využitelné místo) – přežije restart, drží 30 dní."""
    os.makedirs(os.path.dirname(USAGE_FILE), exist_ok=True)
    while True:
        try:
            pts = {p["name"]: [p.get("usable_used", p["alloc"]), p.get("usable", p["size"])] for p in pools()}
            with _usage_lock:
                hist = load_json(USAGE_FILE, [])
                hist.append({"t": int(time.time()), "p": pts})
                save_json(USAGE_FILE, hist[-USAGE_KEEP:])
        except Exception as e:  # noqa – sampler nesmí spadnout
            print("usage sampler:", e, flush=True)
        time.sleep(USAGE_EVERY)


def backup_targets():
    """Místní zálohy: cílový dataset (pool2/pool1 …) → úloha (název, zdroj, poslední úspěšná záloha)."""
    out = {}
    st = load_json("/var/lib/archa-nas/backup-state.json", {}) or {}
    for j in load_json(BACKUP_JOBS, []) or []:
        if j.get("type") == "local" and j.get("target_pool") and j.get("source"):
            ds = j.get("target_dataset") or f"{j['target_pool']}/{j['source'].replace('/', '_')}"
            out[ds] = {"name": j.get("name") or j["source"], "source": j["source"], "last": (st.get(j.get("id")) or {}).get("last_ok")}
    return out


def backup_roots():
    """Cíle místních záloh → název úlohy; stránky pak ukážou „záloha Dokumenty“ místo holého názvu."""
    return {ds: t["name"] for ds, t in backup_targets().items()}


def backup_of(name, roots):
    r = next((r for r in roots if name == r or name.startswith(r + "/")), None)
    return roots[r] if r else None


@app.get("/api/usage")
@login_required
def api_usage():
    with _usage_lock:
        hist = load_json(USAGE_FILE, [])
    bk_roots = backup_roots()
    pin = [x for x in load_json("/var/lib/archa-nas/pairs-in.json", []) if isinstance(x, dict) and x.get("root")]
    seen = load_json("/var/lib/archa-nas/pairs-in-seen.json", {})
    seen = seen if isinstance(seen, dict) else {}
    breakdown = []
    for line in run("zfs", "list", "-Hp", "-t", "filesystem,volume",
                    "-o", "name,type,usedbydataset,usedbysnapshots,used,avail", check=False).splitlines():
        n, typ, byds, bysnap, used, avail = line.split("\t")
        if n.split("/")[0] in system_pools():
            continue
        d = {"name": n, "kind": "zvol" if typ == "volume" else "fs", "data": int(byds), "snap": int(bysnap), "used": int(used), "avail": int(avail)}
        if backup_of(n, bk_roots):
            d["backup"] = backup_of(n, bk_roots)
        pr = next((x for x in pin if n.startswith(x["root"] + "/")), None)
        if pr:                                       # záloha, kterou sem posílá spárovaný Holbox
            d["pair"], d["from"] = pr.get("name", ""), (seen.get(pr["root"]) or {}).get("ip", "")
        breakdown.append(d)
    return jsonify({"history": hist, "breakdown": breakdown, "pools": pools()})


def service_states(*names):
    """Stav služeb jedním dotazem – {jméno: "active"/…}."""
    out = run("systemctl", "is-active", *names, check=False).split()
    return dict(zip(names, out + ["unknown"] * (len(names) - len(out))))


def secure_boot():
    """Zapnutý UEFI Secure Boot (stejná funkce jako v mok.py – jedna definice proměnné UEFI)."""
    from mok import secure_boot as sb
    return sb()


def mok_state():
    """Secure Boot bez načteného modulu ZFS: stav klíče MOK (enrolled/pending/missing/nokey/unknown) a heslo k potvrzení."""
    try:
        r = priv("mok_state")
        return {"state": r.get("state"), "password": r.get("password", "")}
    except Exception:  # noqa – Přehled se kvůli tomu nesmí rozbít
        return {"state": "unknown", "password": ""}


@app.post("/api/mok")
@login_required
def api_mok():
    """Secure Boot: připravit zápis klíče modulu ZFS do UEFI (potvrzení na obrazovce NASu při dalším startu)."""
    return jsonify(priv("mok_import"))


_TTL = {}


def cached(key, sec, fn):
    """Výsledek pomalého volání na pár sekund – Přehled se obnovuje každé 2 s a tyhle údaje se mění zřídka."""
    now = time.monotonic()
    c = _TTL.get(key)
    if c and now - c[0] < sec:
        return c[1]
    v = fn()
    _TTL[key] = (now, v)
    return v


def protection():
    """Stav ochrany dat po složkách pro Přehled: poslední snapshot (+ jestli běží automatické) a zálohy mimo pool.
    Záloha složku pokrývá, když je zdroj úlohy ta složka nebo její nadřazená (zálohuje se celý podstrom).
    Úroveň: bad = poslední záloha selhala, warn = žádná záloha mimo tento pool / stará, info = bez snapshotů."""
    roots = backup_roots()
    tpools = {j.get("target_pool") for j in load_json(BACKUP_JOBS, []) or [] if j.get("type") == "local"}   # disky se zálohou
    ds = [d for d in datasets() if not backup_of(d["name"], roots) and d["name"].split("/")[0] not in tpools]
    names = {d["name"] for d in ds}
    ds = [d for d in ds if not (d["root"] and any(n.startswith(d["name"] + "/") for n in names))]   # kořen poolu s podsložkami
    newest = {}
    for x in snapshots():
        newest[x["dataset"]] = max(newest.get(x["dataset"], 0), x["created"])
    pol = load_json(SNAPCONF, {}) or {}
    jobs = [j for j in load_json(BACKUP_JOBS, []) or [] if j.get("enabled", True)]
    st = load_json(bk().STATE, {}) if jobs else {}
    now = int(time.time())
    out = []
    for d in ds:
        n = d["name"]
        p = pol.get(n) or {}
        auto = bool(int(p.get("hourly", 0) or 0) or int(p.get("daily", 0) or 0))
        bks = []
        for j in jobs:
            src = j.get("source", "")
            if not (n == src or n.startswith(src + "/")):
                continue
            if j.get("type") == "local" and str(j.get("target_pool", "")) == n.split("/")[0]:
                continue                                  # na stejný pool – neochrání při poruše poolu
            s2 = st.get(j["id"]) or {}
            bks.append({"id": j["id"], "name": j.get("name") or src, "type": j.get("type"), "last_ok": s2.get("last_ok"),
                        "fail": s2.get("result") == "fail", "running": False})
        last_ok = max([b["last_ok"] or 0 for b in bks], default=0)
        if bks and all(b["fail"] for b in bks):
            lv, why = "bad", "fail"
        elif not bks:
            lv, why = "warn", "nobackup"
        elif not last_ok:
            lv, why = "warn", "notyet"
        elif now - last_ok > 8 * 86400:
            lv, why = "warn", "old"
        elif any(b["fail"] for b in bks):
            lv, why = "warn", "somefail"
        elif not auto and not newest.get(n):
            lv, why = "info", "nosnap"
        else:
            lv, why = "ok", ""
        out.append({"name": n, "level": lv, "why": why, "snap": newest.get(n), "auto": auto, "backups": bks,
                    "last_ok": last_ok or None, "locked": d["locked"]})
    rank = {"bad": 0, "warn": 1, "info": 2, "ok": 3}
    out.sort(key=lambda x: (rank[x["level"]], x["name"]))
    return out


@app.get("/api/protection")
@login_required
def api_protection():
    jobs = sum(1 for j in load_json(BACKUP_JOBS, []) or [] if j.get("enabled", True))
    ign = no_backup()
    # záměrně nezálohované složky (i jejich podsložky) se jako „nespadá pod žádnou zálohu“ nehlásí; stejně tak knihovna ISO
    # virtuálních počítačů (<pool>/ISO) – obrazy jdou znovu stáhnout, záloha by jimi jen rostla (do úlohy ji jde dát ručně)
    items = [x for x in cached("protection", 20, protection)
             if not (x.get("why") == "nobackup" and (any(x["name"] == n or x["name"].startswith(n + "/") for n in ign)
                                                     or re.fullmatch(r"[^/]+/ISO", x["name"])))]
    return jsonify({"items": items, "jobs": jobs, "ignored": ign})


def no_backup():
    v = config().get("no_backup")
    return sorted(x for x in v if isinstance(x, str)) if isinstance(v, list) else []


@app.post("/api/protection/ignore")
@login_required
def api_protection_ignore():
    """Složka záměrně bez zálohy (např. sama je zálohou jiného stroje) – Přehled ji přestane hlásit; ignore=false vrátí."""
    d = request.get_json() or {}
    name = str(d.get("name", ""))
    c = config()
    cur = no_backup()
    if d.get("ignore", True):
        check_dataset(name)
        cur = sorted(set(cur) | {name})
    else:
        cur = [x for x in cur if x != name]
    if cur:
        c["no_backup"] = cur
    else:
        c.pop("no_backup", None)
    save_json(CONF, c)
    return jsonify({"ok": True, "ignored": cur})


@app.get("/api/overview")
@login_required
def api_overview():
    vm = psutil.virtual_memory()
    ip = run("hostname", "-I", check=False).split()
    osname = "Debian"
    for line in open("/etc/os-release"):
        if line.startswith("PRETTY_NAME="):
            osname = line.split("=", 1)[1].strip().strip('"')
    arc = 0
    try:
        for line in open("/proc/spl/kstat/zfs/arcstats"):
            if line.startswith("size "):
                arc = int(line.split()[2])
    except OSError:
        pass
    # bez načteného modulu (např. Secure Boot odmítne nepodepsaný dkms modul) vypíše zfs version jen chybu na stderr
    zfs_ver = cached("zfsver", 600, lambda: run("zfs", "version", check=False).splitlines() if shutil.which("zfs") else [])
    sb = cached("sb", 300, secure_boot)
    ps = pools()
    return jsonify({
        "host": socket.gethostname(),
        "ip": ip[0] if ip else "",
        "os": osname,
        "kernel": os.uname().release,
        "zfs": zfs_ver[0] if zfs_ver else "",
        "zfs_module": os.path.isdir("/sys/module/zfs"),
        "secure_boot": sb,
        **({"mok": m["state"], "mok_pw": m["password"]} if (m := cached("mok", 60, mok_state) if sb and not os.path.isdir("/sys/module/zfs") else None)
           else {"mok": None, "mok_pw": ""}),
        "uptime": int(time.time() - psutil.boot_time()),
        "cpus": psutil.cpu_count(),
        "load": os.getloadavg(),
        "mem": {"total": vm.total, "used": vm.total - vm.available, "arc": arc},
        "services": cached("services", 5, lambda: service_states("smbd", "nfs-server", "zfs-zed", "mininas-autosnap.timer")),
        "pools": ps,
        "history": list(HIST),
        "shares": len(load_json(SHARES, [])),
        "disks": overview_disks(ps),
        "snapshots": cached("snapcount", 30, lambda: len(snapshots())),
        "summary": overview_summary(),
    })


def overview_summary():
    """Souhrn pro horní část Přehledu: zálohy, aktualizace, jádro, Telegram, nepřečtená upozornění (bez pomalých volání)."""
    jobs = load_json(BACKUP_JOBS, [])
    st = load_json(bk().STATE, {}) if jobs else {}
    runs = [dict(st.get(j["id"], {}), name=j.get("name", "")) for j in jobs if j.get("enabled", True)]
    done = [r for r in runs if r.get("end")]
    last = max(done, key=lambda r: r["end"]) if done else None
    try:
        inst, cand = cached("pkgver", 60, pkg_versions)
    except Exception:
        inst = cand = None
    k = load_json(KERNEL_STATE, None) or {}
    tg = tg_conf()
    broots = backup_roots()
    return {
        "backup": {"jobs": len(runs), "running": sum(bool(r.get("running")) for r in runs),
                   "failed": [r["name"] for r in done if r.get("result") == "fail"],
                   "last": {k2: last.get(k2) for k2 in ("name", "end", "result")} if last else None},
        "update": {"installed": inst, "candidate": cand, "available": bool(inst and cand and inst != cand)},
        "kernel": {"reboot_needed": bool(k.get("reboot_needed")), "blocked": bool(k.get("blocked"))},
        "telegram": bool(tg.get("enabled") and tg.get("chat_id")),
        "mail": bool(mail_conf().get("enabled")),
        "ha": run("systemctl", "is-active", "archa-vm@homeassistant.service", check=False).strip()
              if os.path.exists("/var/lib/archa-nas/vm/homeassistant_VARS.fd") else None,
        "vms": vms_summary(),
        "unread": sum(not e["read"] for e in load_json(EVENTS, [])),
        "trash": load_json("/var/lib/archa-nas/trash.json", None),
        "ups": ups_status(),
        "autosnap": len(load_json(SNAPCONF, {}) or {}),
        "hlidac": hl_summary(),   # složky s automatickými snapshoty (dlaždice Snapshoty)
        "enc_locked": [l.split("\t")[0] for l in run("zfs", "list", "-H", "-o", "name,encryptionroot,keystatus", "-t", "filesystem",
                                                      check=False).splitlines()
                       if l.count("\t") == 2 and l.split("\t")[0] == l.split("\t")[1] and l.split("\t")[2] == "unavailable"
                       and not re.search(r"/(?:archa|holbox)-zalohy/", l.split("\t")[0] + "/")
                       and not backup_of(l.split("\t")[0], broots)],        # kopie v místní záloze je zamčená záměrně
    }


# Odkazy na ostatní části webu (až na konci souboru – části se navzájem volají,
# import tady funguje v libovolném pořadí načtení).
from archaweb.backups import BACKUP_JOBS, bk
from archaweb.hw import KERNEL_STATE, ups_status
from archaweb.notify import mail_conf, tg_conf
from archaweb.shares import check_dataset, datasets, snapshots
def vms_summary():
    """Běžící / startující / spadlé virtuální stroje (Home Assistant, Docker aplikace, vlastní počítače) pro dlaždici v Přehledu."""
    out = []
    for l in run("systemctl", "list-units", "archa-vm@*", "--all", "--no-legend", "--plain", check=False).splitlines():
        f = l.split()
        if len(f) < 3 or not f[0].startswith("archa-vm@") or f[2] not in ("active", "activating", "deactivating", "failed"):
            continue
        n = f[0][len("archa-vm@"):].removesuffix(".service")
        if n == "homeassistant":
            out.append({"name": n, "kind": "ha", "title": "Home Assistant", "state": f[2]})
        elif n == "aplikace":
            out.append({"name": n, "kind": "docker", "title": "Docker", "state": f[2]})
        else:                                     # vlastní počítač – název z helperu (nastavení VM web číst nesmí)
            out.append({"name": n, "kind": "pc", "title": pc_titles().get(n) or pc_titles(fresh=True).get(n) or n, "state": f[2]})
    return out


def pc_titles(fresh=False):
    if fresh:
        _TTL.pop("pc_titles", None)
    def get():
        try:
            return priv("pc", cmd="titles").get("titles") or {}
        except Exception:
            return {}
    return cached("pc_titles", 120, get)


from archaweb.ransomware import hl_summary
from archaweb.storage import overview_disks, pools, system_pools
from archaweb.system import pkg_versions
