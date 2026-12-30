# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – web: vzdálený přístup (Tailscale) a párování dvou Holboxů pro zálohy.

Párování: přijímající Holbox (B) vytvoří jednorázový kód (platí 15 minut, 5 pokusů). Odesílající Holbox (A)
pošle na B svůj veřejný klíč pro zálohy s podpisem HMAC odvozeným z kódu – kód sám po síti nejde.
B klíč povolí jen pro příjem záloh do <pool>/holbox-zalohy/<A> (vynucený příkaz archa-prijem) a vrátí
klíč svého SSH serveru, také podepsaný kódem; A si ho připne (známý server) a nabídne zálohu na B.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import socket
import ssl
import threading
import time
import urllib.error
import urllib.request

from flask import jsonify, request
from archaweb.core import CONF, VERSION, app, config, fail, load_json, login_required, need, priv, run, save_json

PAIR_CODE = "/var/lib/mininas/pair-code.json"      # rozpracované párování na přijímajícím Holboxu (jen web, 0600)
PAIRS_IN = "/var/lib/archa-nas/pairs-in.json"       # zapisuje pomocník
PAIR_MIN = 15
PAIR_TRIES = 5
ALPHA = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"          # Crockford base32 – bez I, L, O, U (nepletou se)
HOSTADDR_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9.-]{0,252})$")
_pair_lock = threading.Lock()


def my_name():
    return re.sub(r"[^a-z0-9-]", "-", socket.gethostname().lower()).strip("-")[:40] or "archa-nas"


def norm_code(c):
    c = str(c or "").upper().replace("O", "0").replace("I", "1").replace("L", "1")
    return "".join(x for x in c if x in ALPHA)


def pair_key(code):
    return hashlib.sha256(b"archa-pair-v1:" + norm_code(code).encode()).digest()


def pair_mac(code, data):
    return hmac.new(pair_key(code), json.dumps(data, sort_keys=True, separators=(",", ":")).encode(), hashlib.sha256).hexdigest()


# ---------------------------------------------------------------- Tailscale

@app.get("/api/tailscale")
@login_required
def api_tailscale():
    st = priv("tailscale", action="state")
    st.pop("rc", None)
    if st.get("auth_url"):
        st["auth_qr"] = qr_svg(st["auth_url"])
    return jsonify(st)


@app.post("/api/tailscale")
@login_required
def api_tailscale_act():
    a = (request.get_json() or {}).get("action")
    need(a in ("install", "up", "down", "logout"), "neznámá akce")
    r = priv("tailscale", action=a)
    need(not r.get("rc"), (r.get("err") or r.get("out") or "Tailscale: chyba").strip()[-300:])
    return jsonify({"ok": True})


# ---------------------------------------------------------------- párování – přijímající Holbox

def pair_pending():
    p = load_json(PAIR_CODE, None)
    if not p or p.get("exp", 0) < time.time() or p.get("tries", 0) >= PAIR_TRIES:
        return None
    return p


def pair_save(p):
    if p is None:
        try:
            os.remove(PAIR_CODE)
        except FileNotFoundError:
            pass
        return
    fd = os.open(PAIR_CODE + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(p, f)
    os.replace(PAIR_CODE + ".tmp", PAIR_CODE)


def my_addresses():
    """Adresy, na kterých druhý Holbox tento NAS najde: Tailscale (odkudkoli) a domácí síť."""
    out = []
    try:
        ts = priv("tailscale", action="state")
        if ts.get("state") == "Running":
            out += [{"kind": "tailscale", "addr": ip} for ip in ts.get("ips", []) if "." in ip]
    except Exception:  # noqa – bez Tailscale jen domácí síť
        pass
    try:
        out.append({"kind": "lan", "addr": (net_state().get("address") or "").split("/")[0]})
    except Exception:  # noqa
        pass
    return [a for a in out if a["addr"]]


def receiving_roots():
    """Cíle právě běžících `zfs recv` (záloha od spárovaného Holboxu se teď přijímá) – z /proc, bez oprávnění roota."""
    out = []
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                a = f.read(4096).split(b"\0")
        except OSError:
            continue
        a = [x.decode(errors="replace") for x in a if x]
        if len(a) > 2 and os.path.basename(a[0]) == "zfs" and a[1] in ("recv", "receive"):
            out.append(a[-1])
    return out


@app.get("/api/pair")
@login_required
def api_pair():
    p = pair_pending()
    c = config()
    incoming = load_json(PAIRS_IN, [])
    if incoming:                                     # kolik zálohy zabírají a kdy přišla poslední verze
        used = dict(x.split("\t") for x in run("zfs", "list", "-Hp", "-o", "name,used", "-r", check=False).splitlines() if "\t" in x)
        last = {}
        for x in run("zfs", "list", "-Hp", "-t", "snapshot", "-o", "name,creation", "-s", "creation", check=False).splitlines():
            n, _, t = x.partition("\t")
            for i in incoming:
                if n.startswith(i["root"] + "/") and t.isdigit():
                    last[i["root"]] = int(t)
        for i in incoming:
            i["used"] = int(used.get(i["root"], 0) or 0)
            i["last"] = last.get(i["root"])
        seen = load_json("/var/lib/archa-nas/pairs-in-seen.json", {})
        recv = receiving_roots()
        for i in incoming:
            i["from"] = ((seen if isinstance(seen, dict) else {}).get(i["root"]) or {}).get("ip", "")
            i["receiving"] = any(t == i["root"] or t.startswith(i["root"] + "/") for t in recv)
    return jsonify({"pending": {"code": p["code"], "exp": p["exp"], "pool": p["pool"]} if p else None,
                    "addresses": my_addresses() if p else [], "name": my_name(),
                    "incoming": incoming, "outgoing": c.get("pairs_out", [])})


@app.post("/api/pair/code")
@login_required
def api_pair_code():
    pool = (request.get_json() or {}).get("pool", "")
    need(pool in [x["name"] for x in pools()] and pool not in system_pools(), "vyber pool, kam se budou zálohy ukládat")
    code = "".join(secrets.choice(ALPHA) for _ in range(12))
    with _pair_lock:
        pair_save({"code": code, "pool": pool, "exp": int(time.time()) + PAIR_MIN * 60, "tries": 0})
    return jsonify({"ok": True})


@app.delete("/api/pair/code")
@login_required
def api_pair_cancel():
    with _pair_lock:
        pair_save(None)
    return jsonify({"ok": True})


@app.delete("/api/pair/in")
@login_required
def api_pair_in_remove():
    d = request.get_json() or {}
    priv("pair_in_remove", name=d.get("name", ""), purge=bool(d.get("purge")))
    return jsonify({"ok": True})


@app.post("/api/pair/hello")
def api_pair_hello():
    """Volá odesílající Holbox (bez přihlášení – oprávnění = podpis odvozený z jednorázového kódu)."""
    d = request.get_json(silent=True) or {}
    name, pubkey, nonce, mac = (str(d.get(k, "")) for k in ("name", "pubkey", "nonce", "mac"))
    with _pair_lock:
        p = pair_pending()
        if not p:
            return fail("na cílovém Holboxu teď neběží párování – vytvoř nový kód", 404)
        if not hmac.compare_digest(mac, pair_mac(p["code"], {"name": name, "pubkey": pubkey, "nonce": nonce})):
            p["tries"] = p.get("tries", 0) + 1
            pair_save(p if p["tries"] < PAIR_TRIES else None)
            return fail("nesprávný kód" + ("" if p["tries"] < PAIR_TRIES else " – kód je zneplatněný, vytvoř nový"), 403)
        need(re.match(r"^[a-z0-9][a-z0-9-]{0,39}$", name) and re.match(r"^[A-Za-z0-9]{16,64}$", nonce), "neplatná žádost")
        # stejně pojmenovaná jiný Holbox (jiný klíč) nesmí přepsat existující párování → název s číslem
        have = {x["name"]: x.get("key", "") for x in load_json(PAIRS_IN, [])}
        tail = pubkey.split()[1][-12:] if len(pubkey.split()) > 1 else ""
        base, i = name, 2
        while name in have and have[name] != tail:
            name, i = f"{base[:36]}-{i}", i + 1
        r = priv("pair_accept", name=name, pubkey=pubkey, pool=p["pool"])
        pair_save(None)                              # kód je jednorázový
    notify("ok", f"Spárováno s Holboxem {name}", f"Holbox {name} teď může zálohovat do {r['root']}.")
    audit(f"Spárováno s Holboxem {name} – zálohy do {r['root']}")
    res = {"root": r["root"], "hostkey": r["hostkey"], "host": r["host"], "nonce": nonce}
    return jsonify(dict(res, mac=pair_mac(p["code"], res)))


@app.get("/api/pair/ready")
def api_pair_ready():
    """Bez přihlášení: že jde o Holbox, jeho název a jestli právě čeká na spárování (nabídka Holboxů v Tailscale)."""
    return jsonify({"holbox": True, "name": my_name(), "waiting": bool(pair_pending())})


# ---------------------------------------------------------------- párování – odesílající Holbox

@app.get("/api/pair/candidates")
@login_required
def api_pair_candidates():
    """Holboxy v Tailscale (kromě tohoto); ty, které právě čekají na spárování (zvoleno „přijímat“), jsou první."""
    ts = priv("tailscale", action="state")
    if ts.get("state") != "Running":
        return jsonify({"tailscale": False, "candidates": []})
    peers = [p for p in ts.get("peers", []) if p.get("online") and HOSTADDR_RE.match(p.get("ip") or "")]
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    out, lock = [], threading.Lock()

    def probe(p):
        try:
            req = urllib.request.Request(f"https://{p['ip']}/api/pair/ready", headers={"User-Agent": f"HolboxNAS/{VERSION}"})
            with urllib.request.urlopen(req, timeout=3, context=ctx) as f:
                j = json.loads(f.read(4096) or b"{}")
            if j.get("holbox"):
                with lock:
                    out.append({"name": str(j.get("name") or p.get("name"))[:63], "ip": p["ip"], "waiting": bool(j.get("waiting"))})
        except (urllib.error.URLError, OSError, ValueError):
            pass
    th = [threading.Thread(target=probe, args=(p,), daemon=True) for p in peers[:64]]
    for t in th:
        t.start()
    for t in th:
        t.join(5)
    me = set(ts.get("ips") or [])                   # tento Holbox se nikdy nenabízí
    out = [x for x in out if x["ip"] not in me]
    return jsonify({"tailscale": True, "candidates": sorted(out, key=lambda x: (not x["waiting"], x["name"]))})


@app.post("/api/pair/connect")
@login_required
def api_pair_connect():
    d = request.get_json() or {}
    host, code = str(d.get("host", "")).strip(), norm_code(d.get("code"))
    need(HOSTADDR_RE.match(host), "zadej adresu druhého Holboxu (IP nebo název)")
    need(len(code) == 12, "kód má 12 znaků (např. ABCD-EFGH-JKMN)")
    pub = priv("backup_key", create=True).get("pub", "")
    need(pub, "nepodařilo se vytvořit klíč NASu pro zálohy")
    nonce = secrets.token_hex(16)
    body = {"name": my_name(), "pubkey": pub, "nonce": nonce}
    req = urllib.request.Request(f"https://{host}/api/pair/hello", data=json.dumps(dict(body, mac=pair_mac(code, body))).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": f"HolboxNAS/{VERSION}"})
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE   # vlastní CA druhého Holboxu – pravost ověřuje podpis z kódu
    try:
        with urllib.request.urlopen(req, timeout=25, context=ctx) as f:
            r = json.loads(f.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read()).get("error", "")
        except ValueError:
            msg = ""
        return fail("druhý Holbox odmítl párování: " + (msg or f"HTTP {e.code}"))
    except (urllib.error.URLError, OSError, ValueError) as e:
        return fail(f"druhý Holbox na adrese {host} neodpovídá ({getattr(e, 'reason', e)}) – je zapnutý a ve stejné síti / v Tailscale?")
    res = {k: r.get(k) for k in ("root", "hostkey", "host", "nonce")}
    need(res["nonce"] == nonce and hmac.compare_digest(str(r.get("mac", "")), pair_mac(code, res)),
         "odpověď druhého Holboxu nesedí s kódem – párování zrušeno")
    priv("pair_pin", host=host, hostkey=res["hostkey"])
    c = config()
    name = str(res["host"])[:63]
    # stejný Holbox (stejná přidělená složka) jen pod jinou adresou – např. přepnutí z Tailscale na LAN:
    # původní spárování se nahradí a jeho úlohy záloh pokračují novou cestou (do stejné složky, jen přírůstky)
    olds = {x.get("host") for x in c.get("pairs_out", []) if x.get("root") == res["root"] and x.get("name") == name and x.get("host") != host}
    moved = 0
    if olds:
        jobs = load_json(BACKUP_JOBS, [])
        for j in jobs:
            if j.get("type") == "ssh" and j.get("host") in olds:
                j["host"] = host
                moved += 1
        if moved:
            save_json(BACKUP_JOBS, jobs)
    out = [x for x in c.get("pairs_out", []) if x.get("host") != host and x.get("host") not in olds]
    out.append({"name": name, "host": host, "root": res["root"], "t": int(time.time())})
    c["pairs_out"] = out
    save_json(CONF, c)
    return jsonify({"ok": True, "name": res["host"], "root": res["root"], "host": host, "moved": moved})


@app.delete("/api/pair/out")
@login_required
def api_pair_out_remove():
    host = (request.get_json() or {}).get("host", "")
    c = config()
    c["pairs_out"] = [x for x in c.get("pairs_out", []) if x.get("host") != host]
    save_json(CONF, c)
    return jsonify({"ok": True})


# ---------------------------------------------------------------- Procházet a obnovit přijaté zálohy
VIEW_BASE = "/run/archa-nas/zalohy-prohlizeni"     # připojuje pomocník (op pair_view), jen pro čtení


def pair_in_rec(name):
    rec = next((p for p in load_json(PAIRS_IN, []) if p.get("name") == name), None)
    need(rec, "neznámý spárovaný Holbox")
    return rec


@app.get("/api/pair/in/versions")
@login_required
def api_pair_in_versions():
    """Složky, které sem spárovaný Holbox zálohuje, a jejich verze (nejnovější první)."""
    rec = pair_in_rec(request.args.get("name", ""))
    root = rec["root"]
    fs = run("zfs", "list", "-Hp", "-r", "-t", "filesystem", "-o", "name,keystatus", root, check=False).splitlines()
    snaps = run("zfs", "list", "-Hp", "-r", "-t", "snapshot", "-o", "name,creation,refer", "-s", "creation", root, check=False).splitlines()
    out = []
    for line in fs:
        n, _, ks = line.partition("\t")
        if n == root:
            continue
        vers = [{"snap": x.split("\t")[0], "t": int(x.split("\t")[1]), "size": int(x.split("\t")[2])}
                for x in snaps if x.split("@")[0] == n and x.count("\t") == 2]
        if vers:
            out.append({"ds": n, "label": n[len(root) + 1:], "locked": ks not in ("-", "available", ""), "versions": vers[::-1]})
    return jsonify({"name": rec["name"], "folders": out})


@app.post("/api/pair/in/open")
@login_required
def api_pair_in_open():
    d = request.get_json() or {}
    pair_in_rec(d.get("name", ""))
    return jsonify(priv("pair_view", name=d.get("name", ""), snap=d.get("snap", "")))


@app.post("/api/pair/in/drop")
@login_required
def api_pair_in_drop():
    """Smazat odložené starší verze (…-pred-navratem-…): vznikají, když se zdroj na druhém Holboxu vrátil ke staršímu
    snapshotu a záloha začala znovu. Samy se nemažou (mohou obsahovat i to, co návrat zahodil)."""
    d = request.get_json() or {}
    rec = pair_in_rec(d.get("name", ""))
    ds = str(d.get("ds", ""))
    need(ds.startswith(rec["root"] + "/") and re.search(r"-pred-navratem-\d{8}-\d{6}\Z", ds) and "@" not in ds,
         "smazat jde jen odložené starší verze (…-pred-navratem-…)")
    priv("pair_view", action="close")               # otevřená verze by smazání zablokovala
    run("zfs", "destroy", "-r", ds)
    return jsonify({"ok": True})


@app.post("/api/pair/in/close")
@login_required
def api_pair_in_close():
    priv("pair_view", action="close")
    return jsonify({"ok": True})


def view_path(vid, rel):
    need(re.match(r"^[0-9a-f]{16}\Z", vid or ""), "neplatná záloha")
    root = os.path.join(VIEW_BASE, vid)
    need(os.path.ismount(root), "záloha už není otevřená – otevři ji znovu")
    p = os.path.realpath(os.path.join(root, (rel or "").lstrip("/")))
    need(p == root or p.startswith(root + "/"), "neplatná cesta")
    return root, p


@app.get("/api/pair/in/browse")
@login_required
def api_pair_in_browse():
    root, p = view_path(request.args.get("id"), qarg("path"))
    need(os.path.isdir(p), "složka neexistuje")
    items = []
    for e in sorted(scan_dir(p), key=lambda e: (not e.is_dir(follow_symlinks=False), e.name.lower())):
        if e.is_symlink():
            continue
        try:
            st = e.stat(follow_symlinks=False)
        except OSError:
            continue
        items.append({"name": e.name, "dir": e.is_dir(follow_symlinks=False), "size": st.st_size, "mtime": int(st.st_mtime)})
    return jsonify({"path": os.path.relpath(p, root) if p != root else "", "items": items[:5000], "truncated": len(items) > 5000})


@app.get("/api/pair/in/download")
@login_required
def api_pair_in_download():
    """Soubor ke stažení, složka jako ZIP (průběžně, nic se neukládá)."""
    from flask import Response, send_file
    from urllib.parse import quote
    root, p = view_path(request.args.get("id"), qarg("path"))
    if os.path.isfile(p):
        st = os.stat(p)
        r = send_file(p, as_attachment=True, download_name=zip_name(os.path.basename(p)), etag=f"{st.st_mtime_ns:x}-{st.st_size:x}", conditional=True, max_age=0)
        r.headers["Content-Security-Policy"] = "sandbox"
        return r
    need(os.path.isdir(p), "neexistuje")
    name = (os.path.basename(p) if p != root else request.args.get("label") or "zaloha") + ".zip"
    return Response(zip_stream(root, p, sorted(os.listdir(p)) if p == root else None), mimetype="application/zip", headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(zip_name(name))}", "X-Accel-Buffering": "no", "Cache-Control": "no-store"})


# Odkazy na ostatní části webu (až na konci souboru – části se navzájem volají,
# import tady funguje v libovolném pořadí načtení).
from archaweb.audit import audit  # noqa: E402
from archaweb.notify import notify  # noqa: E402
from archaweb.settings import qr_svg  # noqa: E402
from archaweb.shares import qarg, scan_dir, zip_name, zip_stream  # noqa: E402
from archaweb.backups import BACKUP_JOBS  # noqa: E402
from archaweb.storage import pools, system_pools  # noqa: E402
from archaweb.system import net_state  # noqa: E402
