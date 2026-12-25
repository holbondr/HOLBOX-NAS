# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – web: logy, síť, HTTPS, aktualizace."""
import json
import os
import re
import socket
import subprocess
import time
from flask import jsonify, request, send_from_directory
from archaweb.core import (APT_SOURCE, CmdError, PKG, UPDATE_LOG, UPDATE_UNIT, VERSION, app, config, fail, load_json,
    login_required, need, priv, run, save_json, sh)


# ---------------------------------------------------------------- logy systému (jen čtení přes pomocníka)
@app.get("/api/logs/retention")
@login_required
def api_log_retention():
    r = priv("log_retention")
    r.pop("rc", None)
    return jsonify(r)


@app.post("/api/logs/retention")
@login_required
def api_log_retention_set():
    d = request.get_json() or {}
    s, a = d.get("system"), d.get("audit")
    need(s in (1, 3, 6, 12) and a in (1, 3, 6, 12), "neplatná doba uchování")
    r = priv("log_retention", set=True, system=s, audit=a)
    r.pop("rc", None)
    return jsonify(r)


LOG_RANGES = {"1h": 3600, "24h": 86400, "7d": 7 * 86400, "30d": 30 * 86400}


@app.get("/api/logs")
@login_required
def api_logs():
    a = request.args
    kw = {"source": a.get("source", "all"), "q": a.get("q", "")[:200]}
    try:
        kw["limit"] = max(1, min(5000, int(a.get("limit", 500))))
    except ValueError:
        kw["limit"] = 500
    if not kw["source"].startswith("f_"):
        kw["prio"] = a.get("prio", "all")
        rng = a.get("range", "24h")
        if rng in ("boot", "prevboot"):
            kw["boot"] = 0 if rng == "boot" else -1
        elif rng in LOG_RANGES:
            kw["since"] = LOG_RANGES[rng]
        elif rng != "all":
            return fail("neplatné období")
    r = priv("logs", **kw)
    r.pop("rc", None)
    return jsonify(r)


# ---------------------------------------------------------------- síť (LAN)

import ipaddress

NET_DIR = "/etc/systemd/network"
NET_PENDING = "/var/lib/mininas/net-pending.json"
NET_ROLLBACK_SEC = 90
HOST_RE = re.compile(r"^[a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?$")


def net_iface():
    """Hlavní rozhraní = to s výchozí bránou (jinak první fyzické)."""
    m = re.search(r"default via \S+ dev (\S+)", run("ip", "-4", "route", "show", "default", check=False))
    if m:
        return m.group(1)
    for d in sorted(os.listdir("/sys/class/net")):
        if d != "lo" and os.path.exists(f"/sys/class/net/{d}/device"):
            return d
    return "eth0"


def net_file(iface):
    return os.path.join(NET_DIR, f"10-archa-{iface}.network")


def lan_subnet():
    """Domácí síť, ve které NAS je (např. 192.168.1.0/24) – výchozí povolení klienti NFS."""
    try:
        addr = json.loads(run("ip", "-j", "-4", "addr", "show", "dev", net_iface(), check=False) or "[]")
        for a in (addr[0].get("addr_info", []) if addr else []):
            if a.get("family") == "inet":
                return str(ipaddress.ip_interface(f'{a["local"]}/{a["prefixlen"]}').network)
    except (ValueError, KeyError, IndexError, CmdError):
        pass
    return "192.168.0.0/16"


def net_state():
    iface = net_iface()
    rd = lambda f, d="": (open(f).read().strip() if os.path.exists(f) else d)
    ports = sorted(os.listdir(f"/sys/class/net/{iface}/brif")) if os.path.isdir(f"/sys/class/net/{iface}/brif") else []
    try:
        speed = int(rd(f"/sys/class/net/{ports[0] if ports else iface}/speed", "-1"))
    except ValueError:
        speed = -1
    addr = json.loads(run("ip", "-j", "-4", "addr", "show", "dev", iface, check=False) or "[]")
    cidr = ""
    for a in (addr[0].get("addr_info", []) if addr else []):
        if a.get("family") == "inet":
            cidr = f'{a["local"]}/{a["prefixlen"]}'
            break
    gw = re.search(r"default via (\S+)", run("ip", "-4", "route", "show", "default", check=False))
    dns = re.findall(r"(\d+\.\d+\.\d+\.\d+)", run("resolvectl", "dns", iface, check=False))
    mode, conf = "dhcp", {}
    f = net_file(iface)
    if os.path.exists(f):
        txt = open(f).read()
        if re.search(r"^Address=", txt, re.M):
            mode = "static"
        conf = {"address": (re.findall(r"^Address=(.+)$", txt, re.M) or [""])[0],
                "gateway": (re.findall(r"^Gateway=(.+)$", txt, re.M) or [""])[0],
                "dns": re.findall(r"^DNS=(.+)$", txt, re.M)}
    pend = load_json(NET_PENDING, None)
    if pend and time.time() > pend.get("deadline", 0) + 15:
        pend = None
    return {"iface": iface, "mac": rd(f"/sys/class/net/{iface}/address"), "speed": speed,
            "link": rd(f"/sys/class/net/{iface}/operstate"), "address": cidr,
            "gateway": gw.group(1) if gw else "", "dns": dns, "mode": mode, "conf": conf,
            "hostname": socket.gethostname(), "pending": pend, "bridge_ports": ports,
            "managed_by_archa": os.path.exists(f)}


@app.get("/api/net")
@login_required
def api_net():
    return jsonify(net_state())


def set_hostname(name):
    if name == socket.gethostname():
        return False
    priv("hostname", name=name)
    return True


# Časové pásmo: instalace ho nastaví podle země instalátoru (vždy Česko), proto ho uživatel potvrdí v průvodci
# (web předvyplní pásmo prohlížeče) a může změnit v Nastavení → Systém. Mění ho pomocník (timedatectl).
def tz_list():
    try:
        out = subprocess.run(["timedatectl", "list-timezones"], capture_output=True, text=True, timeout=15).stdout.split()
    except (OSError, subprocess.SubprocessError):
        out = []
    return sorted(set(out) | {"UTC"})


def tz_current():
    p = os.path.realpath("/etc/localtime")
    return p.split("/zoneinfo/", 1)[1] if "/zoneinfo/" in p else "UTC"


def tz_state(zones=True):
    try:
        ntp = subprocess.run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"], capture_output=True,
                             text=True, timeout=10).stdout.strip() == "yes"
    except (OSError, subprocess.SubprocessError):
        ntp = None
    time.tzset()                                   # jiný proces (pomocník) mohl pásmo změnit
    r = {"tz": tz_current(), "now": time.strftime("%Y-%m-%d %H:%M"), "offset": time.strftime("%z"), "ntp": ntp}
    if zones:
        r["zones"] = tz_list()
    return r


@app.get("/api/timezone")
@login_required
def api_timezone():
    return jsonify(tz_state())


@app.post("/api/timezone")
@login_required
def api_timezone_set():
    tz = str((request.get_json() or {}).get("tz") or "").strip()
    need(tz in tz_list(), "neznámé časové pásmo")
    if tz != tz_current():
        priv("timezone", tz=tz)
    return jsonify(dict(tz_state(zones=False), ok=True))


# HTTPS certifikát: certifikát od CA NASu se po změně názvu/IP vydá znovu sám (pomocník + hodinová kontrola, tlscert.py).
# Starý vlastnoruční (do 1.18.7) se sám NEVYMĚŇUJE – přepnutí spouští uživatel (/api/tls), jinak by otevřená
# stránka s výjimkou pro starý certifikát přestala komunikovat („Failed to fetch“).


@app.get("/api/tls")
@login_required
def api_tls():
    r = priv("tls", action="info")
    r.pop("ca_pem", None)
    return jsonify(r)


@app.get("/api/tls/ca.crt")
@login_required
def api_tls_ca():
    from flask import Response
    pem = priv("tls", action="info")["ca_pem"]
    return Response(pem, mimetype="application/x-x509-ca-cert", headers={
        "Content-Disposition": f'attachment; filename="holbox-nas-{socket.gethostname()}-ca.crt"', "Cache-Control": "no-store"})


@app.post("/api/tls")
@login_required
def api_tls_action():
    a = (request.get_json() or {}).get("action")
    need(a in ("switch", "reissue"), "neznámá akce")
    return jsonify(priv("tls", action=a))


@app.post("/api/net")
@login_required
def api_net_apply():
    """Uloží síť. Hostname/DNS hned; změna IP/brány/režimu s automatickým návratem do 90 s bez potvrzení."""
    d = request.get_json() or {}
    st = net_state()
    need(not st["pending"], "čeká se na potvrzení předchozí změny sítě")
    iface = st["iface"]
    host = (d.get("hostname") or "").strip()
    need(HOST_RE.match(host), "název počítače: písmena, čísla a pomlčka, max. 63 znaků")
    mode = d.get("mode")
    need(mode in ("dhcp", "static"), "neznámý režim")
    dns = []
    for x in d.get("dns") or []:
        x = (x or "").strip()
        if x:
            try:
                dns.append(str(ipaddress.IPv4Address(x)))
            except ValueError:
                raise CmdError(f"neplatná adresa DNS {x}")
    lines = ["# Spravuje Holbox NAS (Nastavení → Síť) – neupravovat ručně", "[Match]", f"Name={iface}", "", "[Network]"]
    if mode == "static":
        try:
            ifc = ipaddress.IPv4Interface((d.get("address") or "").strip())
        except ValueError:
            raise CmdError("IP adresa ve tvaru 192.168.1.50/24")
        need(ifc.network.prefixlen < 31 and ifc.ip not in (ifc.network.network_address, ifc.network.broadcast_address),
             "adresa nesmí být adresou sítě ani broadcastem")
        need(not (ifc.ip.is_loopback or ifc.ip.is_multicast or ifc.ip.is_link_local or ifc.ip.is_unspecified or ifc.ip.is_reserved),
             "tuhle adresu NAS mít nemůže – použij adresu ze své domácí sítě, třeba 192.168.1.50/24")
        try:
            gw = ipaddress.IPv4Address((d.get("gateway") or "").strip())
        except ValueError:
            raise CmdError("neplatná brána")
        need(gw in ifc.network and gw != ifc.ip, "brána musí být ve stejné síti a jiná než adresa NASu")
        if str(ifc.ip) != st["address"].split("/")[0]:
            try:
                busy = sh(["arping", "-D", "-q", "-c", "2", "-w", "3", "-I", iface, str(ifc.ip)], timeout=10)[0]
                busy = 0 if busy == 124 else busy
            except (OSError, CmdError):
                busy = 0                                         # bez arpingu kontrolu přeskočit
            need(busy == 0, f"adresu {ifc.ip} už v síti používá jiné zařízení")
        lines += [f"Address={ifc.with_prefixlen}", f"Gateway={gw}"]
        if not dns:                                  # bez DNS by NAS nepřeložil žádné jméno (aktualizace, Telegram, e-mail)
            dns = [str(gw)]
    else:
        lines += ["DHCP=ipv4"]
    lines += [f"DNS={x}" for x in dns]
    if mode == "dhcp" and dns:
        lines += ["", "[DHCPv4]", "UseDNS=false"]
    new_conf = "\n".join(lines) + "\n"

    set_hostname(host)
    f = net_file(iface)
    old_conf = open(f).read() if os.path.exists(f) else None
    if new_conf == old_conf:
        return jsonify({"ok": True, "pending": False})
    net_changed = (mode != st["mode"]) or (mode == "static" and (lines[5] != f"Address={st['conf'].get('address','')}"
                                                                 or f"Gateway={gw}" not in (old_conf or "")))
    # soubor skládá pomocník z ověřených hodnot; změna adresy = návrat za 90 s, pokud nepřijde potvrzení
    priv("net_apply", iface=iface, mode=mode, address=(d.get("address") or "").strip(), gateway=(d.get("gateway") or "").strip(),
         dns=dns, arm=net_changed, seconds=NET_ROLLBACK_SEC)
    if not net_changed:
        return jsonify({"ok": True, "pending": False})
    new_ip = str(ifc.ip) if mode == "static" else None
    save_json(NET_PENDING, {"deadline": int(time.time()) + NET_ROLLBACK_SEC, "new_ip": new_ip,
                            "old_ip": st["address"].split("/")[0], "mode": mode})
    os.chmod(NET_PENDING, 0o644)
    return jsonify({"ok": True, "pending": True, "new_ip": new_ip, "seconds": NET_ROLLBACK_SEC})


@app.post("/api/net/confirm")
@login_required
def api_net_confirm():
    need(load_json(NET_PENDING, None), "žádná změna sítě nečeká na potvrzení")
    priv("net_confirm")
    if os.path.exists(NET_PENDING):
        os.remove(NET_PENDING)
    return jsonify({"ok": True})


@app.post("/api/net/revert")
@login_required
def api_net_revert():
    need(load_json(NET_PENDING, None), "žádná změna sítě nečeká na potvrzení")
    priv("net_revert")
    return jsonify({"ok": True})


# ---------------------------------------------------------------- aktualizace

def apt_env():
    e = dict(os.environ, DEBIAN_FRONTEND="noninteractive", LC_ALL="C")
    return e


def repo_url():
    try:
        for line in open(APT_SOURCE):
            if line.startswith("URIs:"):
                return line.split(":", 1)[1].strip().rstrip("/")
    except OSError:
        pass
    return ""


def pkg_versions():
    out = subprocess.run(["apt-cache", "policy", PKG], capture_output=True, text=True, env=apt_env()).stdout
    inst = re.search(r"Installed:\s*(\S+)", out)
    cand = re.search(r"Candidate:\s*(\S+)", out)
    inst = inst.group(1) if inst and inst.group(1) != "(none)" else None
    cand = cand.group(1) if cand and cand.group(1) != "(none)" else None
    return inst, cand


@app.get("/api/update")
@login_required
def api_update_state():
    inst, cand = pkg_versions()
    up = subprocess.run(["apt", "list", "--upgradable"], capture_output=True, text=True, env=apt_env()).stdout.splitlines()
    # bez vlastních balíčků (archa-nas + přechodový enterprise-nas) – to nejsou aktualizace Debianu
    others = [l.split("/")[0] for l in up if "/" in l and l.split("/")[0] not in (PKG, "enterprise-nas")]
    try:
        last_check = int(os.path.getmtime("/var/lib/apt/periodic/update-success-stamp"))
    except OSError:
        try:
            last_check = int(max(os.path.getmtime(os.path.join("/var/lib/apt/lists", f))
                                 for f in os.listdir("/var/lib/apt/lists") if f.endswith("Release")))
        except (OSError, ValueError):
            last_check = 0
    last_check = max(last_check, load_json("/var/lib/archa-nas/updcheck.json", {}).get("checked", 0))   # hodinová kontrola
    changelog = ""
    url = repo_url()
    repo_ok = False
    lang = config().get("lang", "cs")
    key = (url, lang)
    cached = _CHANGELOG_CACHE.get(key)
    if url and cached and time.time() - cached[0] < (600 if cached[2] else 60):   # stránka se během aktualizace ptá každé 1,5 s
        changelog, repo_ok = cached[1], cached[2]
    elif url:
        try:
            import urllib.request
            # vlastní User-Agent: Cloudflare (repo.holbox.cz) výchozí „Python-urllib“ odmítá (403)
            def fetch(name):
                req = urllib.request.Request(url + "/" + name, headers={"User-Agent": f"HolboxNAS/{VERSION}"})
                return urllib.request.urlopen(req, timeout=8).read(600000).decode("utf-8", "replace")   # celá historie (~130 kB)
            changelog = ""
            if lang == "en":                         # anglický changelog (starší repozitář ho nemá → česky)
                try:
                    changelog = fetch("changelog-en.md")
                except Exception:
                    changelog = ""
            changelog = changelog or fetch("changelog.md")
            repo_ok = True
        except Exception:
            changelog = ""
        _CHANGELOG_CACHE.clear(); _CHANGELOG_CACHE[key] = (time.time(), changelog, repo_ok)
    try:
        # bez řádků průběhu dpkg („Načítá se databáze … 45%“)
        log = "\n".join(l for l in open(UPDATE_LOG).read().replace("\r", "\n").splitlines()
                        if l.strip() and not re.match(r"^\((Načítá se databáze|Reading database)", l))[-6000:]
    except OSError:
        log = ""
    # adresa aktualizačního serveru (i dřívějšího, ve starých výpisech) se ve správě neukazuje; servery Debianu ano
    host = re.sub(r"^https?://", "", url).split("/")[0] if url else ""

    def hide(t):
        t = re.sub(r"https?://(?![^\s/]*debian\.org)[^\s/]+\S*", "[aktualizační server]", t)
        return t.replace(host, "[aktualizační server]") if host else t
    log, changelog = hide(log), hide(changelog)
    running = unit_active(UPDATE_UNIT)
    return jsonify({"running_version": VERSION, "installed": inst, "candidate": cand,
                    "update": bool(inst and cand and inst != cand), "managed": inst is not None,
                    "repo_set": bool(url), "repo_ok": repo_ok, "os_updates": others, "last_check": last_check,
                    "changelog": changelog, "running": running, "log": log,
                    "kernel": load_json(KERNEL_STATE, None), "rebuilding": unit_active("archa-nas-zfsbuild"),
                    "maint": maint_conf(), "maint_last": load_json(KERNEL_BOOT, {}).get("maint_last")})


_CHANGELOG_CACHE = {}


@app.post("/api/update/check")
@login_required
def api_update_check():
    _CHANGELOG_CACHE.clear()                           # ruční kontrola → i čerstvý „Co je nového“
    rc, out, err = sh(["apt-get", "update"], timeout=360)
    msg = re.sub(r"https?://(?![^\s/]*debian\.org)[^\s/]+\S*", "[aktualizační server]", (err or out).strip()[-400:])
    need(rc == 0, msg or "apt-get update selhal")
    return jsonify({"ok": True})


PRE_UPDATE = "/var/lib/mininas/pre-update"        # zálohy nastavení před aktualizacemi (posledních 5)
VERSIONS_DIR = "/var/lib/archa-nas/versions"      # předchozí balíčky Holbox NAS (ukládá updguard.py)
GUARD_STATE = "/var/lib/archa-nas/update-guard.json"


def pre_update_backup():
    """Před každou aktualizací uložit zálohu nastavení na NAS (pro případ, že by nová verze nastavení poškodila)."""
    try:
        data, name = settings_backup_bytes()
        os.makedirs(PRE_UPDATE, mode=0o700, exist_ok=True)
        name = name.replace("holbox-nastaveni_", f"pred-aktualizaci-{VERSION}_")
        with open(os.path.join(PRE_UPDATE, name), "wb") as f:
            f.write(data)
        os.chmod(os.path.join(PRE_UPDATE, name), 0o600)
        for old in sorted(os.listdir(PRE_UPDATE), key=lambda x: os.path.getmtime(os.path.join(PRE_UPDATE, x)))[:-5]:
            os.remove(os.path.join(PRE_UPDATE, old))
    except Exception as e:                          # záloha nesmí zablokovat aktualizaci
        print("záloha před aktualizací selhala:", e, flush=True)


@app.post("/api/update/install")
@login_required
def api_update_install():
    """Instalace běží jako samostatná systemd jednotka – balíček při aktualizaci restartuje i tento web."""
    need(not unit_active(UPDATE_UNIT),
         "aktualizace už běží")
    pre_update_backup()
    r = priv("update_install", all=bool((request.get_json() or {}).get("all")))
    need(r.get("rc") == 0, (r.get("err") or "spuštění aktualizace selhalo").strip())
    return jsonify({"ok": True})


def stored_versions():
    out = []
    for f in os.listdir(VERSIONS_DIR) if os.path.isdir(VERSIONS_DIR) else []:
        m = re.match(r"^archa-nas_(\d+(?:\.\d+){1,3})_all\.deb$", f)
        if m:
            out.append({"version": m.group(1), "saved": int(os.path.getmtime(os.path.join(VERSIONS_DIR, f)))})
    return sorted(out, key=lambda x: [int(y) for y in x["version"].split(".")], reverse=True)


@app.get("/api/update/rollback")
@login_required
def api_update_rollback_state():
    bk = []
    if os.path.isdir(PRE_UPDATE):
        for f in sorted(os.listdir(PRE_UPDATE), key=lambda x: os.path.getmtime(os.path.join(PRE_UPDATE, x)), reverse=True):
            p = os.path.join(PRE_UPDATE, f)
            bk.append({"name": f, "size": os.path.getsize(p), "t": int(os.path.getmtime(p))})
    return jsonify({"installed": pkg_versions()[0], "versions": stored_versions(), "guard": load_json(GUARD_STATE, None), "backups": bk})


@app.post("/api/update/rollback")
@login_required
def api_update_rollback():
    v = str((request.get_json() or {}).get("version", ""))
    need(v in [x["version"] for x in stored_versions()], "tato verze není na NASu uložená")
    need(v != pkg_versions()[0], "tato verze už běží")
    need(not unit_active(UPDATE_UNIT), "aktualizace už běží")
    pre_update_backup()
    r = priv("update_rollback", version=v)
    need(r.get("rc") == 0, (r.get("err") or "návrat se nepodařilo spustit").strip())
    return jsonify({"ok": True})


@app.get("/api/system/states")
@login_required
def api_system_states():
    return jsonify(priv("bootenv", action="list"))


@app.post("/api/system/states")
@login_required
def api_system_states_act():
    d = request.get_json() or {}
    act = d.get("action")
    need(act in ("snapshot", "return"), "neznámá akce")
    if act == "return":
        pre_update_backup()
    r = priv("bootenv", action=act, name=d.get("name", ""), popis=d.get("popis", ""))
    need(r.get("rc") == 0, (r.get("err") or r.get("out") or "nepodařilo se").strip()[-300:])
    return jsonify({"ok": True})


@app.get("/api/update/backups/<name>")
@login_required
def api_update_backup_get(name):
    need(re.match(r"^pred-aktualizaci-[\w.]+_[\w.-]+\.tar\.gz$", name) and os.path.exists(os.path.join(PRE_UPDATE, name)), "záloha nenalezena")
    return send_from_directory(PRE_UPDATE, name, as_attachment=True, mimetype="application/gzip")


# Odkazy na ostatní části webu (až na konci souboru – části se navzájem volají,
# import tady funguje v libovolném pořadí načtení).
from archaweb.hw import KERNEL_BOOT, KERNEL_STATE, maint_conf, unit_active
from archaweb.settings import settings_backup_bytes
