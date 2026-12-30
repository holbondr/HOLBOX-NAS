# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – web: základ: cesty, konfigurace, volání pomocníka, přihlášení a 2FA."""
import json
import os
import re
import secrets
import socket
import subprocess
import threading
import time
from flask import Flask, g, jsonify, request, session
from functools import wraps
from werkzeug.security import check_password_hash, generate_password_hash


APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # /opt/mininas
CONF_DIR = "/etc/mininas"
CONF = os.path.join(CONF_DIR, "config.json")
SHARES = os.path.join(CONF_DIR, "shares.json")
SNAPCONF = os.path.join(CONF_DIR, "snapshots.json")
SMB_USER = "nas"                  # výchozí účet pro sdílení (vestavěný, nejde smazat)
SMB_GROUP = "archa-users"         # všichni uživatelé NASu (Samba „všichni uživatelé“)
USERS = "/etc/mininas/users.json"
GROUPS = "/etc/mininas/groups.json"     # skupiny uživatelů pro oprávnění sdílení
UQUOTA = "/etc/mininas/userquota.json"  # kvóty na uživatele {dataset: {uživatel: bajty}} (pravda je v ZFS, tohle je kopie pro pomocníka)
OWNER_STATE = "/var/lib/archa-nas/owner-mode"
USAGE_FILE = "/var/lib/mininas/usage.json"
EVENTS = "/var/lib/mininas/events.json"          # centrum upozornění (nejnovější na konci)
EVENTS_KEEP = 300
WATCH = "/var/lib/mininas/watch.json"
AUDIT = "/var/lib/mininas/audit.jsonl"           # historie akcí (kdo, kdy, odkud, co)
AUDIT_MAX = 2 * 1024 * 1024            # naposledy viděný stav poolů (přežije restart)
USAGE_EVERY = 300            # vzorek obsazení poolů á 5 min
USAGE_KEEP = 30 * 24 * 12    # 30 dní
STATIC = os.path.join(APP_DIR, "static")
try:
    VERSION = open(os.path.join(APP_DIR, "VERSION")).read().strip()
except OSError:
    VERSION = "vývoj"
PKG = "archa-nas"
UPDATE_UNIT = "archa-nas-update"
UPDATE_LOG = "/var/log/archa-nas-update.log"
APT_SOURCE = "/etc/apt/sources.list.d/archa-nas.sources"
TEST_TOOLS = os.path.join(CONF_DIR, "test-tools")      # existuje → v Úložišti tlačítko „Přepnout offline (simulace poruchy)“ (zkušební NAS)

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}$")
DATASET_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*(/[A-Za-z0-9][A-Za-z0-9_.-]*)*$")
SNAP_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_./-]*@[A-Za-z0-9_.:-]+$")
SNAP_TYPES = ("rucni", "hodinovy", "denni")
SNAP_FMT = "%Y-%m-%d_%H-%M-%S"

app = Flask(__name__, static_folder=None, root_path=APP_DIR)


# ---------------------------------------------------------------- utils

def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


_save_lock = threading.RLock()


_conf_tl = threading.local()                        # podoba config.json při čtení v tomto vlákně: [(slovník, kopie)]


def _conf_merge(data):
    """config.json čte a mění víc akcí najednou (web, sledování událostí). Při uložení se do AKTUÁLNÍHO obsahu souboru
    zapíšou jen položky, které tahle akce změnila – souběžná změna jiné položky (např. Telegram vs. název poolu) se neztratí."""
    import copy
    bases = getattr(_conf_tl, "bases", [])
    base = next((b for o, b in bases if o is data), None)
    if base is None:
        return data                                     # slovník nevznikl z config() – zapsat tak, jak je
    cur = load_json(CONF, None)
    if not isinstance(cur, dict):
        return data
    for k, v in data.items():
        if k not in base or base[k] != v:
            cur[k] = v
    for k in base:
        if k not in data:
            cur.pop(k, None)
    # další uložení stejného slovníku porovná jen změny od tohoto uložení (slovník volajícího se nemění)
    _conf_tl.bases = [(o, b) for o, b in bases if o is not data] + [(data, copy.deepcopy(data))]
    _conf_tl.bases = _conf_tl.bases[-30:]
    return cur


def save_json(path, data):
    # unikátní dočasný soubor + zámek: dva souběžné zápisy nesmí vyrobit poškozený JSON (config.json = účet správce)
    import tempfile
    with _save_lock:
        if path == CONF:
            data = _conf_merge(data)
        fd, tmp = tempfile.mkstemp(prefix=os.path.basename(path) + ".", suffix=".tmp", dir=os.path.dirname(path))
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
                f.flush(); os.fsync(f.fileno())
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
        except BaseException:
            try: os.unlink(tmp)
            except OSError: pass
            raise


class CmdError(Exception):
    pass


# Web běží jako neprivilegovaný uživatel „archa“. Co potřebuje roota, dělá pomocník helper.py
# (unixový socket, pevný seznam ověřených operací). Spuštěno jako root (vývoj/testy) = vše přímo.
IS_ROOT = os.geteuid() == 0
HELPER_SOCK = os.environ.get("ARCHA_HELPER", "/run/archa-nas-helper/helper.sock")


def helper(op, **kw):
    """Požadavek na privilegovaného pomocníka; chyba → CmdError s textem pro uživatele."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(660)
    try:
        s.connect(HELPER_SOCK)
        s.sendall(json.dumps(dict(kw, op=op)).encode() + b"\n")
        buf = b""
        while not buf.endswith(b"\n"):
            chunk = s.recv(65536)
            if not chunk:
                break
            buf += chunk
    except OSError as e:
        raise CmdError(f"pomocník Holbox NAS neodpovídá ({e}) – zkus systemctl restart archa-nas-helper")
    finally:
        s.close()
    r = json.loads(buf or b"{}")
    if "error" in r:
        raise CmdError(r["error"])
    return r


def local_ok(a):
    """Příkazy, které web smí spustit sám (jen čtení, bez roota)."""
    return a[0] in ("lsblk", "ip", "hostname", "getent", "resolvectl", "apt-cache", "apt", "upsc") \
        or (a[0] == "zfs" and a[1] in ("list", "get", "version")) or (a[0] == "zpool" and a[1] in ("list", "status", "get")) \
        or (a[0] == "systemctl" and a[1] in ("is-active", "list-units")) or (a[0] == "upscmd" and a[1:2] == ["-l"])


def sh(args, input=None, timeout=120):
    """Spustí příkaz (sám nebo přes pomocníka) → (návratový kód, stdout, stderr)."""
    args = [str(x) for x in args]
    if IS_ROOT or local_ok(args):
        p = subprocess.Popen(args, stdin=subprocess.PIPE if input is not None else subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
        try:
            out, err = p.communicate(input, timeout=timeout)
        except subprocess.TimeoutExpired:            # zamrzlý v jádře (odpojený disk) nejde ukončit – nečekat na něj
            p.kill()
            try:
                p.communicate(timeout=3)
            except subprocess.TimeoutExpired:
                pass
            return 124, "", "časový limit – disk nebo pool neodpovídá"
        return p.returncode, out, err
    r = helper("cmd", argv=args, input=input, timeout=timeout)
    return r["rc"], r.get("out", ""), r.get("err", "")


def run(*args, check=True, timeout=120):
    rc, out, err = sh(args, timeout=timeout)
    if check and rc != 0:
        raise CmdError((err or out).strip() or f"{args[0]} skončil kódem {rc}")
    return out


def priv(op, **kw):
    """Semantická operace pomocníka; jako root (testy) se volá přímo modul helper.py."""
    if IS_ROOT and not os.environ.get("ARCHA_FORCE_HELPER"):
        import importlib.util
        spec = importlib.util.spec_from_file_location("archa_helper", os.path.join(APP_DIR, "helper.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        try:
            return m.handle(dict(kw, op=op))
        except m.Deny as e:
            raise CmdError(str(e))
    return helper(op, **kw)


def fail(msg, code=400):
    return jsonify({"error": msg}), code


def need(cond, msg):
    if not cond:
        raise CmdError(msg)


# Srozumitelné hlášky místo surového výstupu zpool/zfs (anglicky, s dlouhými cestami disků). Česky – web je přeloží do EN.
ZFS_ERR = [
    (r"device is too small", "Nový disk je menší než disk v poolu – ZFS ho nepřijme. Vyber disk aspoň stejně velký."),
    (r"(is busy|resource busy|jsou používány|is in use)", "Disk je právě používán (předchozí pokus ještě neskončil, nebo s ním pracuje jiný program). Počkej chvíli a zkus to znovu."),
    (r"(contains a (unknown )?filesystem|is part of (potentially )?active pool|is part of exported pool)", "Na disku jsou zbytky jiných dat nebo poolu. Nejdřív ho v Úložišti vymaž (Vymazat a uvolnit)."),
    (r"insufficient replicas", "Bez tohoto disku by pool přišel o data – akce nejde provést."),
    (r"(already in replacing|is currently being replaced|already a spare)", "Tento disk se už vyměňuje – počkej, až výměna doběhne."),
    (r"no such device in pool", "Disk v poolu nebyl nalezen – obnov stránku a zkus to znovu."),
    (r"no such pool", "Pool nebyl nalezen – obnov stránku."),
    (r"pool I/O is currently suspended", "Pool je pozastavený kvůli chybám disku – zkontroluj kabely a disky."),
    (r"(cannot attach|can only attach)", "K tomuto disku nejde zrcadlo připojit."),
    (r"no space left|out of space", "V poolu došlo místo."),
]


def gb(b):
    """Velikost jako na webu (GB po 1000 s jedním desetinným místem)."""
    return f"{b / 1e9:.1f} GB".replace(".", ",")


def friendly_err(msg):
    m = str(msg)
    if not re.search(r"^(cannot |internal error|.*: (device|pool) )|/dev/disk/by-id/|is in use|too small", m, re.I):
        return m                                         # už česká hláška z kontrol NASu
    for rx, txt in ZFS_ERR:
        if re.search(rx, m, re.I):
            return txt
    return re.sub(r"/dev/disk/by-id/[^\s:'\"]+", lambda x: x.group(0).rsplit("_", 1)[-1], m)   # aspoň zkrátit cesty disků


@app.errorhandler(CmdError)
def _cmd_error(e):
    return fail(friendly_err(e))


@app.errorhandler(TypeError)
@app.errorhandler(ValueError)
@app.errorhandler(AttributeError)
@app.errorhandler(KeyError)
def _bad_input(e):
    """Nečekaný typ nebo chybějící údaj v požadavku (např. text místo čísla) → 400 se srozumitelnou hláškou místo 500.
    Celý průběh do logu webu, kdyby to přece jen byla chyba programu."""
    import traceback
    traceback.print_exc()
    return fail("neplatné údaje v požadavku – obnov stránku a zkus to znovu", 400)


@app.errorhandler(PermissionError)
def _perm_error(e):
    """Soubor/složka s omezenými právy (např. zkopírovaná z jiného systému) – hláška místo chyby 500."""
    return fail("správa NASu k tomuto souboru nebo složce nemá přístup (omezená oprávnění)")


def config():
    c = _config_read()
    if isinstance(c, dict):                             # zapamatovat podobu při čtení (pro _conf_merge při uložení)
        import copy
        bases = getattr(_conf_tl, "bases", [])
        _conf_tl.bases = (bases + [(c, copy.deepcopy(c))])[-30:]
    return c


def _config_read():
    c = load_json(CONF, None)
    if c is None and os.path.exists(CONF):
        time.sleep(0.2)                                # souběžný zápis → zkusit znovu; poškozený soubor NIKDY nepřepsat
        c = load_json(CONF, None)
        if c is None:
            raise RuntimeError("config.json nejde přečíst")
    c = c if isinstance(c, dict) else {}
    if "secret" not in c:
        c["secret"] = secrets.token_hex(32)
        save_json(CONF, c)
    return c


# ---------------------------------------------------------------- auth

HEALTH_TOKEN = "/run/archa-nas-health.token"      # jednorázový klíč kontroly po aktualizaci (zapisuje root updguard.py)


def health_probe():
    """Kontrola po aktualizaci (updguard.py) zkouší stránky správy jako přihlášený: jen GET, jen přímo na 127.0.0.1:8080
    (ne přes nginx), klíč ze souboru root:archa 0640 v /run (zapsat ho může jen root), platný 10 min."""
    tok = request.headers.get("X-Archa-Health", "")
    if not tok or request.method != "GET" or request.remote_addr not in ("127.0.0.1", "::1") \
            or "X-Real-IP" in request.headers or "X-Forwarded-For" in request.headers:
        return False
    try:
        st = os.stat(HEALTH_TOKEN)
        if st.st_uid != 0 or time.time() - st.st_mtime > 600:
            return False
        with open(HEALTH_TOKEN) as f:
            good = f.read().strip()
    except OSError:
        return False
    import hmac
    return len(good) >= 32 and hmac.compare_digest(tok, good)


def new_session_gen(c):
    """Změna hesla / 2FA / obnova účtu: všechna ostatní přihlášení (i ukradená cookie) přestanou platit,
    tohle zůstane. Volat před save_json(CONF, c)."""
    c["sess_gen"] = int(c.get("sess_gen") or 0) + 1
    if session.get("user"):
        session["gen"] = c["sess_gen"]


# Zápisy sdílení / uživatelů / skupin / kvót / plánů snapshotů jsou „načíst–změnit–uložit“ nad JSON soubory.
# Dva souběžné požadavky (např. dialog uživatele a dialog sdílení) by si změny přepsaly → tyto požadavky jdou za sebou.
_CFG_WRITE_RE = re.compile(r"^/api/(shares|users|groups|datasets|snapshots/plan|snapshots/policy|settings/restore|pool/[^/]+/(destroy|export))")
_cfg_write_lock = threading.Lock()


@app.before_request
def _cfg_write_serialize():
    if request.method != "GET" and _CFG_WRITE_RE.match(request.path):
        _cfg_write_lock.acquire()
        g.cfg_locked = True


@app.teardown_request
def _cfg_write_release(_exc):
    if g.pop("cfg_locked", False):
        _cfg_write_lock.release()


@app.before_request
def _session_gen_check():
    if session.get("user"):
        c = config()
        if int(session.get("gen") or 0) != int(c.get("sess_gen") or 0) \
                or (c.get("admin_user") and session["user"] != c["admin_user"]) or session.get("sid") in _logged_out:
            session.clear()                            # relace z doby před změnou hesla / 2FA / obnovou účtu, nebo odhlášená
        elif time.time() - int(session.get("rt") or 0) > 900:
            session["rt"] = int(time.time())           # prodloužení přihlášení nejvýš po 15 min (viz mininas.py)


def login_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if not session.get("user") and not health_probe():
            return fail("nepřihlášen", 401)
        # Ochrana proti CSRF: zápisové požadavky jen z vlastního JS (JSON + hlavička).
        if request.method != "GET" and request.headers.get("X-MiniNAS") != "1":
            return fail("chybí hlavička", 403)
        return f(*a, **kw)
    return wrapper


# Ochrana přihlášení: 5 neúspěchů (heslo i kód 2FA) z jedné adresy během 15 min → adresa 15 min zablokovaná + upozornění.
LOCK_FAILS, LOCK_WINDOW, LOCK_TIME = 5, 15 * 60, 15 * 60
TRUST_DAYS = 30
_fails, _locked, _fail_lock = {}, {}, threading.Lock()


def client_ip():
    return request.headers.get("X-Real-IP", request.remote_addr) or ""


def locked_fail(ip):
    """Je adresa zablokovaná? → chybová odpověď 429, jinak None."""
    left = _locked.get(ip, 0) - time.time()
    if left <= 0:
        return None
    return fail(f"příliš mnoho neúspěšných pokusů – přihlášení z této adresy je zablokované ještě {int(left // 60) + 1} min", 429)


def login_failed(ip, what):
    now = time.time()
    with _fail_lock:
        lst = [t for t in _fails.get(ip, []) if now - t < LOCK_WINDOW] + [now]
        _fails[ip] = lst
        if len(lst) < LOCK_FAILS:
            return
        _fails.pop(ip, None)
        _locked[ip] = now + LOCK_TIME
    notify("warn", "Přihlašování zablokováno",
           f"Z adresy {ip} bylo {LOCK_FAILS} neúspěšných pokusů o přihlášení do správy ({what}). Další pokusy z ní jsou na 15 minut zablokované.",
           key=f"lockout-{ip}")


def login_ok(user):
    with _fail_lock:
        _fails.pop(client_ip(), None)
    session.clear()
    session["user"] = user
    session["gen"] = int(config().get("sess_gen") or 0)
    session["sid"] = secrets.token_hex(12)
    session["rt"] = int(time.time())
    session.permanent = True
    return jsonify({"ok": True, "user": user})


# ---- dvoufázové ověření (TOTP, RFC 6238 – Google Authenticator, Microsoft Authenticator, Aegis, 2FAS…)

def totp_at(secret, step):
    import base64
    import hashlib
    import hmac
    import struct
    h = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    o = h[-1] & 15
    return "%06d" % ((struct.unpack(">I", h[o:o + 4])[0] & 0x7FFFFFFF) % 1000000)


def totp_ok(secret, code, last=0):
    """Krok (30 s), ve kterém kód platí (tolerance ±30 s), nebo None. Jednou použitý kód podruhé neplatí."""
    import hmac
    code = re.sub(r"\s", "", str(code or ""))
    if not re.fullmatch(r"\d{6}", code):
        return None
    now = int(time.time() // 30)
    for st in (now, now - 1, now + 1):
        if st > last and hmac.compare_digest(totp_at(secret, st), code):
            return st
    return None


def rec_hash(code):
    import hashlib
    return hashlib.sha256(re.sub(r"[^a-z0-9]", "", str(code or "").lower()).encode()).hexdigest()


def rec_new():
    """10 záchranných kódů (jednorázové, pro ztrátu mobilu) – uloží se jen jejich otisky."""
    abc = "abcdefghjkmnpqrstuvwxyz23456789"
    codes = ["-".join("".join(secrets.choice(abc) for _ in range(4)) for _ in range(2)) for _ in range(10)]
    return codes, [rec_hash(x) for x in codes]


def trust_sig(c, user, exp):
    import hashlib
    import hmac
    t = c["totp"]
    return hmac.new(c["secret"].encode(), f"{user}|{exp}|{t['secret']}|{t.get('trust_gen', 0)}".encode(), hashlib.sha256).hexdigest()


def trusted_device(c, user):
    """Cookie „důvěřovat tomuto zařízení“ – neplatí po vypnutí 2FA ani po Zapomenout zařízení."""
    try:
        exp, sig = request.cookies.get("archa_trust", "").split(".", 1)
        import hmac
        return int(exp) > time.time() and hmac.compare_digest(sig, trust_sig(c, user, int(exp)))
    except (ValueError, KeyError):
        return False


@app.post("/api/login")
def api_login():
    ip = client_ip()
    r = locked_fail(ip)
    if r:
        return r
    d = request.get_json(silent=True) or {}
    c = config()
    if d.get("user") == c.get("admin_user", "admin") and c.get("admin_hash") \
            and check_password_hash(c["admin_hash"], str(d.get("password", ""))):
        key_async(str(d.get("password", "")))         # klíč záloh nastavení na poolech (heslo je k dispozici jen teď)
        if c.get("totp") and not trusted_device(c, d["user"]):
            session.clear()
            session["pending"] = {"user": d["user"], "t": int(time.time())}
            g.need_2fa = True
            return jsonify({"ok": True, "need_2fa": True})
        return login_ok(d["user"])
    login_failed(ip, "špatné jméno nebo heslo")
    return fail("špatné jméno nebo heslo", 401)


@app.post("/api/login/2fa")
def api_login_2fa():
    ip = client_ip()
    r = locked_fail(ip)
    if r:
        return r
    p = session.get("pending")
    if not p or time.time() - p.get("t", 0) > 300:
        session.clear()
        return fail("přihlášení vypršelo – zadej znovu heslo", 401)
    d = request.get_json(silent=True) or {}
    _save_lock.acquire()                                # dvě přihlášení se stejným kódem současně: projde jen jedno
    try:
        c, res = _check_2fa_locked(d)
    finally:
        _save_lock.release()
    # upozornění (notify bere _ev_lock a ukládá přes _save_lock) až po uvolnění zámku – jinak hrozí uváznutí
    if res == "bad":
        login_failed(ip, "špatný kód z aplikace")
        return fail("špatný kód – zkontroluj, že je aktuální (mění se každých 30 s)", 401)
    t = c.get("totp")
    resp = login_ok(p["user"])
    if t and d.get("trust"):
        exp = int(time.time()) + TRUST_DAYS * 86400
        resp.set_cookie("archa_trust", f"{exp}.{trust_sig(c, p['user'], exp)}", max_age=TRUST_DAYS * 86400,
                        secure=True, httponly=True, samesite="Strict")
    if res == "recovery":
        g.recovery = True                              # pro záznam do historie akcí
        left = len(t.get("recovery", []))
        notify("warn" if left <= 3 else "info", "Přihlášení záchranným kódem",
               f"Do správy se někdo přihlásil záchranným kódem z adresy {ip}. Zbývá {left} kódů – nové vytvoříš v Nastavení → Dvoufázové ověření.")
    return resp


def _check_2fa_locked(d):
    """Ověří kód 2FA a uloží použitý kód / záchranný kód. Běží pod _save_lock – nesmí volat notify()."""
    c = config()
    t = c.get("totp")
    if not t:
        return c, "ok"
    st = totp_ok(t["secret"], d.get("code"), t.get("last", 0))
    if st:
        t["last"] = st
        res = "ok"
    elif rec_hash(d.get("code")) in t.get("recovery", []) and re.sub(r"[^a-z0-9]", "", str(d.get("code", "")).lower()):
        t["recovery"].remove(rec_hash(d.get("code")))
        res = "recovery"
    else:
        return c, "bad"
    save_json(CONF, c)
    return c, res


def otpauth_uri(secret):
    from urllib.parse import quote
    acct = f"{config().get('admin_user', 'admin')}@{socket.gethostname()}"
    return f"otpauth://totp/{quote('Holbox NAS')}:{quote(acct)}?secret={secret}&issuer={quote('Holbox NAS')}&algorithm=SHA1&digits=6&period=30"


def need_password(d):
    need(isinstance(d, dict) and check_password_hash(config()["admin_hash"], str(d.get("password", ""))), "heslo správce nesouhlasí")


@app.get("/api/2fa")
@login_required
def api_2fa():
    t = config().get("totp")
    return jsonify({"enabled": bool(t), "since": (t or {}).get("since"), "recovery_left": len((t or {}).get("recovery", [])),
                    "trusted": bool(t) and trusted_device(config(), session.get("user")),
                    "lock": {"fails": LOCK_FAILS, "window": LOCK_WINDOW // 60, "time": LOCK_TIME // 60}})


_totp_new = {}                                     # nový klíč 2FA před ověřením: relace → (klíč, čas)


@app.post("/api/2fa/setup")
@login_required
def api_2fa_setup():
    """Nový tajný klíč (zatím jen v relaci) → QR kód do aplikace; zapne se až po ověření kódu."""
    import base64
    need(not config().get("totp"), "dvoufázové ověření už je zapnuté")
    sec = base64.b32encode(os.urandom(20)).decode()
    now = time.time()                              # na serveru, ne v cookie – tu by mohl přepsat souběžný požadavek
    for k in [k for k, v in _totp_new.items() if now - v[1] > 1800]:
        _totp_new.pop(k, None)
    _totp_new[session.get("sid") or session["user"]] = (sec, now)
    uri = otpauth_uri(sec)
    return jsonify({"secret": " ".join(sec[i:i + 4] for i in range(0, len(sec), 4)), "qr": qr_svg(uri)})


@app.post("/api/2fa/enable")
@login_required
def api_2fa_enable():
    need_password(request.get_json() or {})
    sid = session.get("sid") or session["user"]
    sec, t0 = _totp_new.get(sid, ("", 0))
    sec = sec if time.time() - t0 < 1800 else ""
    need(sec, "začni znovu – naskenuj QR kód")
    st = totp_ok(sec, (request.get_json() or {}).get("code"))
    need(st, "kód nesouhlasí – zkontroluj čas v mobilu a zadej aktuální kód")
    codes, hashes = rec_new()
    c = config()
    c["totp"] = {"secret": sec, "last": st, "recovery": hashes, "trust_gen": 0, "since": int(time.time())}
    new_session_gen(c)
    save_json(CONF, c)
    _totp_new.pop(sid, None)
    return jsonify({"ok": True, "recovery": codes})


@app.post("/api/2fa/disable")
@login_required
def api_2fa_disable():
    need_password(request.get_json())
    c = config()
    c.pop("totp", None)
    new_session_gen(c)
    save_json(CONF, c)
    return jsonify({"ok": True})


@app.post("/api/2fa/recovery")
@login_required
def api_2fa_recovery():
    need_password(request.get_json())
    c = config()
    need(c.get("totp"), "dvoufázové ověření není zapnuté")
    codes, c["totp"]["recovery"] = rec_new()
    save_json(CONF, c)
    return jsonify({"ok": True, "recovery": codes})


@app.post("/api/2fa/forget")
@login_required
def api_2fa_forget():
    c = config()
    need(c.get("totp"), "dvoufázové ověření není zapnuté")
    c["totp"]["trust_gen"] = c["totp"].get("trust_gen", 0) + 1
    save_json(CONF, c)
    return jsonify({"ok": True})


_about_sys = {}


def about_system():
    """Na čem NAS běží – verze zjištěné z běžícího systému (cache 10 min, mění se jen aktualizací)."""
    if _about_sys.get("t", 0) > time.time() - 600:
        return _about_sys["v"]
    import platform

    def ver(argv, rx, err=False):
        try:
            p = subprocess.run(argv, capture_output=True, text=True, timeout=10)
            m = re.search(rx, p.stderr if err else p.stdout)
            return m.group(1) if m else ""
        except (OSError, subprocess.SubprocessError):
            return ""
    try:
        osr = dict(re.findall(r'^(\w+)="?([^"\n]*)"?$', open("/etc/os-release").read(), re.M))
        deb = open("/etc/debian_version").read().strip()
    except OSError:
        osr, deb = {}, ""
    try:
        import flask
        fv = getattr(flask, "__version__", "") or __import__("importlib.metadata").metadata.version("flask")
    except Exception:  # noqa – jen informace
        fv = ""
    try:
        zfs = open("/sys/module/zfs/version").read().strip().split("-")[0]
    except OSError:
        zfs = ""
    v = [("Holbox NAS", VERSION), ("Systém", f"{osr.get('PRETTY_NAME', 'Linux')}" + (f" ({deb})" if deb else "")),
         ("Jádro Linux", platform.release()), ("ZFS", zfs), ("Python", platform.python_version()), ("Flask", fv),
         ("nginx", ver(["nginx", "-v"], r"nginx/(\S+)", err=True)), ("Samba", ver(["smbd", "-V"], r"Version (\d[\d.]*)")),
         ("QEMU", ver(["qemu-system-x86_64", "--version"], r"version (\d[\d.]*)"))]
    _about_sys.update(t=time.time(), v=[{"name": a, "ver": b} for a, b in v if b])
    return _about_sys["v"]


@app.get("/api/about")
@login_required
def api_about():
    a = load_json(os.path.join(APP_DIR, "about.json"), {})
    a.pop("_pozn", None)
    return jsonify(dict(a, system=about_system(), host=socket.gethostname(), nas_id=nas_id()[:8]))


# Odhlášené relace: cookie je jen podepsaná, takže odhlášení si server pamatuje (8 h = platnost relace),
# aby zkopírovaná cookie po odhlášení neplatila. Uloženo na disk – platí i po restartu webu.
LOGGED_OUT = "/var/lib/mininas/logged-out.json"
_logged_out = {}


def _load_logged_out():
    try:
        d = load_json(LOGGED_OUT, {})
        _logged_out.update({k: v for k, v in d.items() if isinstance(v, (int, float)) and v > time.time()})
    except Exception:
        pass


_load_logged_out()


@app.post("/api/logout")
def api_logout():
    sid = session.get("sid")
    if sid:
        now = time.time()
        with _save_lock:
            for k in [k for k, v in _logged_out.items() if v < now]:
                _logged_out.pop(k, None)
            _logged_out[sid] = now + 8 * 3600
            try:
                save_json(LOGGED_OUT, dict(_logged_out))
            except OSError:
                pass
    session.clear()
    return jsonify({"ok": True})


@app.get("/api/me")
def api_me():
    unread = sum(not e["read"] for e in load_json(EVENTS, [])) if session.get("user") else 0
    fb = sum((x.get("reply") or 0) > (x.get("seen") or 0) and not x.get("hidden") for x in fb_load()) if session.get("user") else 0
    return jsonify({"user": session.get("user"), "host": socket.gethostname(), "version": VERSION, "now": time.time(),
                    "lang": config().get("lang", "en"), "unread": unread, "fb_unread": fb, "setup": setup_state(),
                    "hlidac": hl_alarm() if session.get("user") else None})


@app.post("/api/lang")
def api_lang():
    """Jazyk rozhraní (en/cs) – výchozí po instalaci angličtina, poslední volba se pamatuje."""
    need(request.headers.get("X-MiniNAS") == "1", "chybí hlavička")
    lang = (request.get_json(silent=True) or {}).get("lang")
    need(lang in ("en", "cs"), "neznámý jazyk")
    if not session.get("user") and setup_state() is None:
        return jsonify({"ok": True})                   # nepřihlášený: jen v prohlížeči (localStorage), config nemění
    with _save_lock:
        c = config()
        c["lang"] = lang
        save_json(CONF, c)
    return jsonify({"ok": True})


@app.post("/api/settings/admin-password")
@login_required
def api_admin_password():
    d = request.get_json() or {}
    c = config()
    need(check_password_hash(c["admin_hash"], d.get("old", "")), "současné heslo nesouhlasí")
    need(len(d.get("new", "")) >= 8, "nové heslo musí mít aspoň 8 znaků")
    c["admin_hash"] = generate_password_hash(d["new"])
    new_session_gen(c)
    save_json(CONF, c)
    key_async(d["new"])
    return jsonify({"ok": True})


# Odkazy na ostatní části webu (až na konci souboru – části se navzájem volají,
# import tady funguje v libovolném pořadí načtení).
from archaweb.cfgsync import key_async
from archaweb.cloud import fb_load, nas_id
from archaweb.notify import notify
from archaweb.settings import qr_svg
from archaweb.setup import setup_state


def hl_alarm():
    """Poplach hlídače ransomwaru pro červený pruh na všech stránkách (kdo, kdy, zkouška)."""
    st = load_json("/var/lib/archa-nas/hlidac.json", {}) or {}
    al = st.get("alarm") if isinstance(st, dict) else None
    return {k: al.get(k) for k in ("t", "user", "machine", "ip", "why", "test")} if isinstance(al, dict) else None
