# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – web: záloha nastavení na poolech (root část: cfgpool.py přes pomocníka, akce cfgpool).

- Po každé změně nastavení (kontrola každých 10 min, otisk obsahu zálohy) se šifrovaná záloha uloží na všechny
  datové pooly (kromě cílů místních záloh). Beze změny se nic nezapisuje (spící disky se kvůli tomu nebudí).
- Pool, na kterém je záloha z jiného Holboxu nebo novější než současné nastavení, je „podržený“: nic se na něj
  nezapíše, dokud uživatel neobnoví nastavení, nebo nezvolí „Nepoužít a ukládat sem“ – jinak by nová, prázdná
  instalace hned přebila starou zálohu, kvůli které se pool připojil.
- Připojený disk s poolem, který jde importovat, se ohlásí ve zvonku (jednou za připojení).
"""
import base64
import hashlib
import io
import json
import os
import tarfile
import threading
import time
from flask import jsonify, request
from werkzeug.security import check_password_hash
from archaweb.core import USERS, VERSION, CmdError, app, config, load_json, login_required, need, priv, save_json

STATE = "/var/lib/mininas/cfgpool.json"
CHECK_EVERY = 600
_kick = threading.Event()
_force = {"v": False}
_lock = threading.Lock()


def st_load():
    s = load_json(STATE, {})
    s = s if isinstance(s, dict) else {}
    for k in ("pools", "errors", "held", "accept", "notified"):
        s[k] = s.get(k) if isinstance(s.get(k), dict) else {}
    s["known"] = [x for x in s.get("known") or [] if isinstance(x, str)] if isinstance(s.get("known"), list) else []
    return s


def st_save(s):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    save_json(STATE, s)


def kick(force=False):
    """Uložit co nejdřív (po importu poolu, obnově, změně hesla správce)."""
    if force:
        _force["v"] = True
    _kick.set()


def key_async(password):
    """Heslo správce je k dispozici jen při přihlášení / změně → zabalit jím klíč záloh (na pozadí, nezdržet přihlášení)."""
    def go():
        try:
            if priv("cfgpool", action="key", password=password).get("changed"):
                kick(force=True)                       # nejnovější záloha ať jde otevřít současným heslem
        except CmdError as e:
            print("záloha nastavení – klíč:", e, flush=True)
    if password:
        threading.Thread(target=go, daemon=True).start()


def fingerprint(data):
    """Otisk obsahu zálohy bez proměnlivých údajů (čas vytvoření, stav poolů, počitadla) → jen skutečná změna nastavení."""
    h = hashlib.sha256()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
        for m in sorted(t.getmembers(), key=lambda m: m.name):
            b = t.extractfile(m).read() if m.isfile() else b""
            try:
                if m.name == "manifest.json":
                    j = json.loads(b)
                    for k in ("created", "zpool_status", "version"):
                        j.pop(k, None)
                    j["pools"] = sorted(str(p.get("name")) for p in j.get("pools") or [] if isinstance(p, dict))
                    b = json.dumps(j, sort_keys=True).encode()
                elif m.name == "etc/mininas/config.json":
                    j = json.loads(b)
                    for k in ("stats_sent", "setup_done", "sess_gen", "reset_lock", "secret"):   # stav, ne nastavení
                        j.pop(k, None)
                    if isinstance(j.get("totp"), dict):
                        j["totp"].pop("last", None)
                    b = json.dumps(j, sort_keys=True).encode()
            except ValueError:
                pass
            h.update(m.name.encode() + b"\0" + hashlib.sha256(b).digest())
    return h.hexdigest()


def build():
    data, _ = settings_backup_bytes()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
        man = json.loads(t.extractfile("manifest.json").read())
        try:
            sh = json.loads(t.extractfile("etc/mininas/shares.json").read())
        except KeyError:
            sh = []
    us = load_json(USERS, [])
    meta = {"t": time.time(), "created": man.get("created"), "version": VERSION, "hostname": man.get("hostname"),
            "nas_id": nas_id(), "pools": [str(p.get("name")) for p in man.get("pools") or [] if isinstance(p, dict)],
            "shares": [str(s.get("name")) for s in sh if isinstance(s, dict)],
            "users": [str(u.get("name")) for u in us if isinstance(u, dict)]}
    meta["fp"] = fingerprint(data)
    return data, meta


def _newest(items, pool):
    return max((x for x in items if x.get("pool") == pool and not x.get("bad")), key=lambda x: x.get("t") or 0, default=None)


def hold_reason(s, items, pool, me, fp):
    """Proč na pool zatím nezapisovat (None = smí se): záloha z jiného Holboxu, nebo záloha tohoto Holboxu s obsahem,
    který současné nastavení nikdy nemělo (s["known"] = otisky všeho, co tento systém uložil nebo obnovil). Bez stavu
    (po obnově továrního nastavení) je neznámé všechno → rozhodne uživatel."""
    if s["accept"].get(pool) or pool in s["pools"]:
        return None
    n = _newest(items, pool)
    if not n or n.get("fp") == fp:
        return None
    if n.get("nas_id") and n.get("nas_id") != me:
        return "foreign"
    return None if n.get("fp") in s["known"] else "newer"


def sync(force=False):
    """Uložit zálohu na pooly, kde chybí současná podoba nastavení. Vrací stav."""
    with _lock:
        s = st_load()
        r = priv("cfgpool", action="state")
        s["key"] = bool(r.get("key"))
        targets = r.get("targets") or []
        s["pools"] = {p: v for p, v in s["pools"].items() if p in targets}     # odpojený pool se po návratu posoudí znovu
        s["accept"] = {p: v for p, v in s["accept"].items() if p in targets}
        s["checked"] = int(time.time())
        if not s["key"]:
            st_save(s)
            return s
        data, meta = build()
        s["fp"] = meta["fp"]
        items = priv("cfgpool", action="list").get("items") or []
        me = meta["nas_id"]
        held = {}
        for p in targets:
            why = hold_reason(s, items, p, me, meta["fp"])
            if why:
                n = _newest(items, p)
                held[p] = {"why": why, "hostname": n.get("hostname"), "t": n.get("t"), "name": n.get("name")}
        todo = [p for p in targets if p not in held and (force or s["pools"].get(p) != meta["fp"])]
        if todo:
            res = priv("cfgpool", action="save", data=base64.b64encode(data).decode(), meta=meta, pools=todo)
            for p in res.get("saved") or []:
                s["pools"][p] = meta["fp"]
                s["errors"].pop(p, None)
            if res.get("saved") and meta["fp"] not in s["known"]:
                s["known"] = (s["known"] + [meta["fp"]])[-300:]
            s["errors"].update(res.get("errors") or {})
            if res.get("saved"):
                s["last_t"] = meta["t"]
        s["held"] = held
        st_save(s)
        return s


def watch_importable(s, sig_box):
    """Nové disky s poolem k importu → upozornění (jednou za připojení)."""
    try:
        sig = hashlib.sha256("\n".join(sorted(os.listdir("/dev/disk/by-id"))).encode()).hexdigest()
    except OSError:
        return
    if sig == sig_box.get("sig"):
        return
    first = "sig" not in sig_box
    sig_box["sig"] = sig
    try:
        imp = importable()
    except CmdError:
        return
    ids = {str(p.get("id")) for p in imp}
    note = s["notified"]
    changed = False
    for p in imp:
        pid = str(p.get("id"))
        if pid in note:
            continue
        note[pid] = int(time.time())
        changed = True
        if config().get("admin_hash"):
            notify("info", f"Připojen disk s poolem {p.get('name')}",
                   "Pool jde připojit i s daty v Úložiště a disky → Importovat pool. Je-li na něm záloha nastavení Holboxu, "
                   "po importu ti ji Holbox nabídne k obnovení.", key="cfgimp-" + pid)
    for pid in list(note):
        if pid not in ids:                             # disk odpojen → příští připojení ohlásit znovu
            del note[pid]
            changed = True
    if changed or first:
        st_save(s)


def cfgpool_watcher():
    time.sleep(90)                                     # po startu nechat doběhnout import poolů a služby
    last, sig_box = 0, {}
    while True:
        try:
            watch_importable(st_load(), sig_box)
        except Exception as e:  # noqa – hlídač nesmí spadnout
            print("záloha nastavení – disky:", e, flush=True)
        if _kick.is_set() or time.time() - last >= CHECK_EVERY:
            force = _force["v"]
            _kick.clear()
            _force["v"] = False
            last = time.time()
            try:
                c = config()
                if c.get("admin_hash") and c.get("setup_done") is not False:   # během průvodce nic: nová instalace
                    sync(force)                                              # nesmí přebít zálohu, kvůli které se pool připojil
            except Exception as e:  # noqa
                print("záloha nastavení na poolech:", e, flush=True)
        _kick.wait(30)


def found_items():
    """Zálohy na připojených poolech s vyznačením: z tohoto Holboxu, shodná se současným nastavením."""
    s = st_load()
    items = priv("cfgpool", action="list").get("items") or []
    me = config().get("nas_id")
    for x in items:
        x["same"] = bool(me) and x.get("nas_id") == me
        x["current"] = bool(s.get("fp")) and x.get("fp") == s.get("fp")
    items.sort(key=lambda x: -(x.get("t") or 0))
    return items


def pool_backup(pool, name, password):
    """Rozšifrovaná záloha z poolu → (soubor v paměti pro read_backup, hlavička)."""
    r = priv("cfgpool", action="open", pool=pool, name=name, password=password)
    return io.BytesIO(base64.b64decode(r["data"])), r.get("meta") or {}


def after_restore(fp=None, password=None, account=False):
    """Po obnově: podržené pooly uvolnit (uživatel rozhodl), čas zálohy = základ pro „novější“, klíč novým heslem."""
    s = st_load()
    try:                                               # rozhodnuto: na všech teď připojených poolech smí přepisovat
        for p in priv("cfgpool", action="state").get("targets") or []:
            s["accept"][p] = True
    except CmdError:
        pass
    for p in s["held"]:
        s["accept"][p] = True
    s["held"] = {}
    s["pools"] = {}                                    # zapsat současný stav všude
    if fp and fp not in s["known"]:                    # obnovený obsah je „známý“ – starší zálohy téže linie nepodržet
        s["known"] = (s["known"] + [fp])[-300:]
    st_save(s)
    if account and password:
        key_async(password)
    kick(force=True)


@app.get("/api/cfgpool")
@login_required
def api_cfgpool():
    s = st_load()
    items = found_items()
    return jsonify({"key": bool(s.get("key")), "last_t": s.get("last_t"), "checked": s.get("checked"),
                    "saved": sorted(s["pools"]), "errors": s["errors"], "held": s["held"], "items": items,
                    "accept": sorted(p for p, v in s["accept"].items() if v)})


@app.post("/api/cfgpool/save")
@login_required
def api_cfgpool_save():
    s = sync(force=True)
    need(s.get("key"), "Zálohy nastavení začnou po příštím přihlášení správce (heslo správce zálohu šifruje).")
    return jsonify({"ok": True, "saved": sorted(s["pools"]), "errors": s["errors"], "held": s["held"]})


@app.post("/api/cfgpool/key")
@login_required
def api_cfgpool_key():
    """Zálohy hned, bez nového přihlášení (např. po aktualizaci): heslo správce zabalí klíč záloh."""
    pw = str((request.get_json() or {}).get("password", ""))
    need(config().get("admin_hash") and check_password_hash(config()["admin_hash"], pw), "heslo správce nesouhlasí")
    priv("cfgpool", action="key", password=pw)
    s = sync(force=True)
    return jsonify({"ok": True, "saved": sorted(s["pools"]), "errors": s["errors"], "held": s["held"]})


@app.post("/api/cfgpool/accept")
@login_required
def api_cfgpool_accept():
    """Zálohu na poolu nepoužít a ukládat tam zálohy tohoto Holboxu (starší zálohy na poolu postupně nahradí nové)."""
    pool = str((request.get_json() or {}).get("pool", ""))
    s = st_load()
    need(pool in s["held"], "pool už není podržený – obnov stránku")
    s["accept"][pool] = True
    s["held"].pop(pool, None)
    st_save(s)
    kick()
    return jsonify({"ok": True})


# Odkazy na ostatní části webu (až na konci souboru – části se navzájem volají,
# import tady funguje v libovolném pořadí načtení).
from archaweb.cloud import nas_id
from archaweb.notify import notify
from archaweb.settings import settings_backup_bytes
from archaweb.storage import importable
