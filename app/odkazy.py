#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – odkazy ke sdílení: stažení souboru nebo složky a schránka pro příjem souborů.

Samostatný malý server (127.0.0.1:8091) běží jako uživatel sdílení `nas` – smí jen to, co smí sdílení,
nové soubory patří stejně jako soubory nahrané ze sítě. Webová správa se přes něj nedá otevřít.
Zvenku se k němu jde přes nginx (https://<NAS>/s/<kód>) a volitelně přes Tailscale Funnel (port 8443).

Odkazy zakládá správa přes pomocníka do /var/lib/archa-nas/odkazy/odkazy.json (root:nas, 0640) – tady se jen čtou.
Počty stažení / přijatých souborů a upozornění zapisuje server do svého /var/lib/archa-nas-odkazy/.
"""
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import socket
import stat as _st
import struct
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

CONF = "/var/lib/archa-nas/odkazy/odkazy.json"
STATE_DIR = "/var/lib/archa-nas-odkazy"
STATE = STATE_DIR + "/stav.json"
EVENTS = STATE_DIR + "/udalosti.jsonl"
SECRET = STATE_DIR + "/tajemstvi"
LOGO = "/opt/mininas/static/logo.svg"
PORT = 8091
SKIP = {".zfs", ".recycle"}
CANARY = "_holbox_hlidac"
ID_RE = re.compile(r"^[A-Za-z0-9_-]{20,40}\Z")
CHUNK = 1 << 20
FREE_RESERVE = 2 << 30                 # na poolu musí zůstat aspoň 2 GB volno
NOTIFY_IDLE = 120                       # po 2 min bez dalšího nahrání / stažení se pošle jedno souhrnné upozornění
FAIL_MAX, FAIL_WIN = 10, 900                 # 10 špatných hesel z jedné adresy za 15 min → chvíli stop
AV_SOCK = "/run/clamav/clamd.ctl"
DRAIN_MAX = 256 << 20
AV_TIMEOUT = 1800
AV_MAX = 2000 * 1024 * 1024           # větší soubory clamd nezkontroluje (ClamAV umí nejvýš 2 GiB, MaxFileSize 2000M)

_conf = {"mt": None, "links": {}, "av": False}
_state_lock = threading.Lock()
_fails = {}
_fail_lock = threading.Lock()
_started = {}                          # (odkaz, adresa, cesta) → čas započítaného stažení: přerušené jde dokončit i po vyčerpání počtu
_inflight = {}                         # odkaz → bajty právě přijímaných souborů (souběžné nahrávání nepřekročí limit schránky)
_flow_lock = threading.Lock()
RESUME_WIN = 86400


# ---------------------------------------------------------------- data
def links():
    try:
        mt = os.stat(CONF).st_mtime_ns
    except OSError:
        return {}
    if mt != _conf["mt"]:
        try:
            d = json.load(open(CONF))
            _conf["links"] = {x["id"]: x for x in d.get("links", []) if isinstance(x, dict) and ID_RE.match(str(x.get("id", "")))}
            _conf["av"] = bool(d.get("av"))
        except (OSError, ValueError, KeyError):
            _conf["links"], _conf["av"] = {}, False
        _conf["mt"] = mt
    return _conf["links"]


def load_state():
    try:
        return json.load(open(STATE))
    except (OSError, ValueError):
        return {}


def save_state(s):
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(s, f)
    os.replace(tmp, STATE)


def bump(lid, **kw):
    """Počitadla odkazu (stažení, přijaté soubory/bajty) + čekající souhrn pro upozornění."""
    with _state_lock:
        s = load_state()
        x = s.setdefault(lid, {})
        for k, v in kw.items():
            x[k] = x.get(k, 0) + v
            if k in ("dl", "up_files", "up_bytes", "av_skip"):
                x["p_" + k] = x.get("p_" + k, 0) + v
        x["last"] = int(time.time())
        save_state(s)


def counters(lid):
    return load_state().get(lid, {})


def secret():
    try:
        return open(SECRET, "rb").read()
    except OSError:
        k = secrets.token_bytes(32)
        fd = os.open(SECRET, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.write(fd, k)
        os.close(fd)
        return k


def pw_ok(stored, given):
    try:
        alg, it, salt, h = stored.split("$")
        d = hashlib.pbkdf2_hmac("sha256", given.encode(), bytes.fromhex(salt), int(it))
        return alg == "pbkdf2" and hmac.compare_digest(d.hex(), h)
    except (ValueError, AttributeError):
        return False


def cookie_val(link):
    return hmac.new(secret(), (link["id"] + "|" + link.get("pw", "")).encode(), "sha256").hexdigest()[:40]


def paused(link):
    """Složka odkazu teď není připojená (zamčená šifrovaná složka): prázdný přípojný bod se nesmí tvářit jako prázdná složka."""
    return bool(link.get("mnt")) and os.path.isdir(link["mnt"]) and not os.path.ismount(link["mnt"])


def show(name):
    """Název pro stránku a ZIP. Soubor nahraný starým programem může mít název v jiném kódování (Windows) – jinak by shodil
    celou stránku i ZIP."""
    return re.sub("[\udc80-\udcff]", lambda m: bytes([ord(m[0]) - 0xdc00]).decode("cp1250", "replace"), name)


def url(path):
    return quote(os.fsencode(path))


def valid(link, resume=False):
    """Odkaz platí: zapnutý, nevypršel, nevyčerpaný počet stažení (neplatí pro dokončení přerušeného), cíl existuje."""
    if not link or not link.get("enabled", True):
        return False
    if link.get("exp") and time.time() > link["exp"]:
        return False
    if not resume and link["kind"] == "down" and link.get("max_dl") and counters(link["id"]).get("dl", 0) >= link["max_dl"]:
        return False
    return paused(link) or os.path.lexists(link.get("abs", ""))


def safe_name(n):
    return n and n not in (".", "..") and "/" not in n and "\0" not in n and n not in SKIP and not n.startswith(CANARY) \
        and not n.startswith(".")


def resolve(link, rel):
    """Cesta uvnitř sdíleného souboru/složky (bez .zfs, koše, skrytých souborů a odkazů ven)."""
    base = os.path.realpath(link["abs"])
    root = os.path.realpath(link["root"])
    if not (base == root or base.startswith(root + "/")):
        return None
    rel = (rel or "").strip("/")
    parts = [p for p in rel.split("/") if p] if rel else []
    if any(not safe_name(p) for p in parts):
        return None
    if parts and not os.path.isdir(base):
        return None
    p = os.path.realpath(os.path.join(base, *parts))
    if not (p == base or p.startswith(base + "/")):
        return None
    if p != base and any(not safe_name(x) for x in os.path.relpath(p, base).split("/")):
        return None                                # symbolický odkaz uvnitř nevede do .zfs, koše ani skrytých souborů
    return p


def av_on():
    links()
    return _conf["av"]


def av_scan(path):
    """Kontrola souboru antivirem: obsah se pošle do clamd (INSTREAM) – clamd nepotřebuje práva ke složkám
    a nevadí mu ani izolace této služby (AppArmor u předaného souboru hlásí „disconnected path“).
    → ("ok"|"virus"|"error", podrobnost)"""
    try:
        with open(path, "rb") as f, socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as c:
            c.settimeout(AV_TIMEOUT)
            c.connect(AV_SOCK)
            c.sendall(b"zINSTREAM\0")
            while True:
                b = f.read(CHUNK)
                if not b:
                    break
                c.sendall(struct.pack("!I", len(b)) + b)
            c.sendall(struct.pack("!I", 0))
            buf = b""
            while not buf.endswith(b"\0"):
                b = c.recv(4096)
                if not b:
                    break
                buf += b
    except OSError as e:
        return "error", str(e)
    r = buf.rstrip(b"\0").decode(errors="replace").split(": ", 1)[-1].strip()
    if r == "OK":
        return "ok", ""
    if r.endswith(" FOUND"):
        return "virus", r[:-6].strip()
    return "error", r[:200]


def event(title, text, level="info"):
    try:
        with open(EVENTS, "a") as f:
            f.write(json.dumps({"t": int(time.time()), "src": "odkazy", "level": level, "title": title, "text": text},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass


def fmt_bytes(n):
    for u in ("B", "kB", "MB", "GB", "TB"):
        if n < 1000 or u == "TB":
            return (f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}").replace(".", ",")
        n /= 1000


def notifier():
    """Souhrnná upozornění: „Schránka X: přijato 12 souborů (3,4 GB)“, „Odkaz X: 3× staženo“."""
    while True:
        time.sleep(30)
        try:
            with _state_lock:
                s, now, ch = load_state(), time.time(), False
                for lid, x in s.items():
                    if not any(x.get(k) for k in ("p_dl", "p_up_files")) or now - x.get("last", 0) < NOTIFY_IDLE:
                        continue
                    lk = links().get(lid, {})
                    name = lk.get("name") or lid[:6]
                    if x.get("p_up_files"):
                        skip = x.get("p_av_skip", 0)
                        event(f"Schránka „{name}“: přijato {x['p_up_files']} {plural(x['p_up_files'])} ({fmt_bytes(x.get('p_up_bytes', 0))})",
                              f"Uloženo do {lk.get('path', '')}."
                              + (f" Antivirem nezkontrolováno: {skip} (antivirus neběží nebo soubor nad 2 GB)." if skip else "")
                              + " Přehled na stránce Odkazy ke sdílení.", "warn" if skip else "info")
                    if x.get("p_dl"):
                        event(f"Odkaz „{name}“: staženo {x['p_dl']}×", f"Celkem staženo {x.get('dl', 0)}×. Přehled na stránce Odkazy ke sdílení.")
                    for k in ("p_dl", "p_up_files", "p_up_bytes", "p_av_skip"):
                        x.pop(k, None)
                    ch = True
                if ch:
                    save_state(s)
        except Exception as e:  # noqa – upozornění nesmí shodit server
            print("notifier:", e, flush=True)


def plural(n):
    return "soubor" if n == 1 else "soubory" if 2 <= n <= 4 else "souborů"


# ---------------------------------------------------------------- stránky
T = {
    "cs": {"paused": "Soubory teď nejsou dostupné", "paused_t": "Odkaz platí, ale majitel má složku právě zamčenou. Zkuste to později, nebo mu dejte vědět.",
           "bad": "Odkaz neplatí", "bad_t": "Odkaz neexistuje, vypršel, byl zrušený nebo už se vyčerpal počet stažení.",
           "pw": "Odkaz je chráněný heslem", "pw_b": "Pokračovat", "pw_bad": "Špatné heslo.", "pw_lbl": "Heslo",
           "busy": "Příliš mnoho pokusů – zkuste to za chvíli.", "dl": "Stáhnout", "zip": "Stáhnout vše (ZIP)",
           "folder": "Složka", "empty": "Složka je prázdná.", "up_h": "Pošlete soubory", "up_t": "Přetáhněte soubory sem nebo je vyberte.",
           "up_b": "Vybrat soubory", "up_note": "Soubory uvidí jen majitel NASu. Nahrané soubory ani obsah složky tu neuvidíte.",
           "up_lim": "Max. velikost souboru", "up_left": "zbývá", "done": "hotovo", "err": "Chyba", "sent": "Odesláno a uloženo",
           "wait": "čeká ve frontě", "saving": "ukládám na NAS…", "scanning": "kontroluji antivirem…",
           "virus": "Soubor obsahuje virus – nebyl přijat", "too_big": "soubor je větší než povolených", "full": "schránka je plná – zbývá jen", "conn": "spojení se přerušilo", "vir_sum": "Odesláno {ok} · antivirus odmítl {vir} (soubor s virem se neuložil)", "av_note": "Soubory se kontrolují antivirem.", "nowrite": "NAS teď nemůže soubory uložit – dejte prosím vědět majiteli", "left": "zbývá", "sending": "Odesílám", "of": "z", "files": ["soubor", "soubory", "souborů"],
           "all_ok": "Hotovo – vše odesláno", "some_bad": "Odesláno {ok}, neodesláno {bad} – důvod je u souboru",
           "leave": "Soubory se ještě odesílají – když stránku zavřete, odesílání se přeruší.",
           "by": "Sdíleno přes HOLBOX™ NAS", "about": "Domácí NAS, který se o sebe postará sám – sdílení souborů, zálohy a ochrana dat v přehledné správě.",
           "tm": "HOLBOX™ je ochranná známka Ondřeje Holby (přihláška ÚPV O-616129).",
           "more": "Více na www.holbox.cz", "web": "https://holbox.cz/", "up": "Nahoru", "valid": "Platí do"},
    "en": {"paused": "The files are not available right now", "paused_t": "The link is valid, but the owner currently has the folder locked. Try again later or let them know.",
           "bad": "Link not valid", "bad_t": "The link does not exist, has expired, was cancelled or its download limit was reached.",
           "pw": "This link is password protected", "pw_b": "Continue", "pw_bad": "Wrong password.", "pw_lbl": "Password",
           "busy": "Too many attempts – try again later.", "dl": "Download", "zip": "Download all (ZIP)",
           "folder": "Folder", "empty": "The folder is empty.", "up_h": "Send files", "up_t": "Drag files here or choose them.",
           "up_b": "Choose files", "up_note": "Only the NAS owner sees the files. You will not see uploaded files or the folder content here.",
           "up_lim": "Max. file size", "up_left": "left", "done": "done", "err": "Error", "sent": "Sent and saved",
           "wait": "waiting in queue", "saving": "saving to the NAS…", "scanning": "checking with antivirus…",
           "virus": "The file contains a virus – not accepted", "too_big": "the file is larger than the allowed", "full": "the drop box is full – only left:", "conn": "the connection was interrupted", "vir_sum": "Sent {ok} · rejected by antivirus {vir} (the infected file was not saved)", "av_note": "Files are checked with an antivirus.", "nowrite": "the NAS cannot save files right now – please let the owner know", "left": "left", "sending": "Sending", "of": "of", "files": ["file", "files", "files"],
           "all_ok": "Done – everything sent", "some_bad": "Sent {ok}, not sent {bad} – the reason is shown next to the file",
           "leave": "Files are still being sent – closing the page stops the upload.",
           "by": "Shared via HOLBOX™ NAS", "about": "A home NAS that takes care of itself – file sharing, backups and data protection in a clear web interface.",
           "tm": "HOLBOX™ is a trademark of Ondrej Holba (Czech application O-616129).",
           "more": "More at www.holbox.cz", "web": "https://holbox.cz/en/", "up": "Up", "valid": "Valid until"},
}
CSS = """*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#0f1726;color:#e6ebf5}
.w{max-width:760px;margin:0 auto;padding:28px 18px}.hd{display:flex;align-items:center;gap:12px;margin-bottom:22px}
.hd img{width:38px;height:38px}.hd b{font-size:20px;letter-spacing:.06em}.hd span{opacity:.6;font-size:13px}
.c{background:#17223a;border:1px solid #26344f;border-radius:14px;padding:22px;margin-bottom:16px}
h1{font-size:22px;margin:0 0 6px;word-break:break-word}.m{opacity:.7;font-size:13.5px}
.b{display:inline-block;background:#2f6bff;color:#fff;border:0;border-radius:10px;padding:11px 20px;font-size:15px;font-weight:600;
text-decoration:none;cursor:pointer}.b:hover{background:#4a7fff}.b.s{padding:6px 12px;font-size:13px;font-weight:500;background:#26344f}
table{width:100%;border-collapse:collapse;margin-top:12px}td{padding:8px 6px;border-top:1px solid #26344f;word-break:break-word}
td.n{text-align:right;white-space:nowrap;opacity:.75;font-size:13px}a{color:#8fb3ff}
input[type=password]{width:100%;padding:11px;border-radius:10px;border:1px solid #33456a;background:#0f1726;color:#e6ebf5;font-size:15px;margin:8px 0 14px}
.dz{border:2px dashed #33456a;border-radius:14px;padding:34px 16px;text-align:center;margin:14px 0}.dz.on{border-color:#2f6bff;background:#1a2a4d}
.f{padding:10px 0;border-top:1px solid #26344f;font-size:14px}.fh{display:flex;justify-content:space-between;gap:10px}.fn{word-break:break-all}.f i{font-style:normal;opacity:.75;white-space:nowrap}.fs{margin-top:4px}\n.sum{margin:14px 0;padding:14px;border-radius:12px;background:#1a2a4d;font-size:15px}.sum.ok{background:#173d2a;color:#7ee2a8;font-weight:600}.sum.bad{background:#4a1f25;color:#ffb3b3;font-weight:600}
.bar{height:10px;background:#26344f;border-radius:6px;overflow:hidden;margin-top:6px}.bar.big{height:14px}.bar>div{height:100%;background:#2f6bff;width:0;transition:width .3s}
.e{color:#ff8a8a}.ok{color:#7ee2a8}.ft{text-align:center;font-size:13px;margin-top:26px;padding:16px 18px;border-top:1px solid #26344f;color:#9aa8c2}
.ft b{color:#c9d4ea}.ft p{margin:6px auto 8px;max-width:520px;line-height:1.45}.ft a{color:#8fb3ff;text-decoration:none;font-weight:600}.ft a:hover{text-decoration:underline}
.hd sup.tm{font-size:.5em;font-weight:600;margin-left:1px;vertical-align:super;opacity:.85}.ft .tmn{display:block;margin-top:12px;font-size:11.5px;opacity:.6}"""


def lang_of(h):
    al = (h.headers.get("Accept-Language") or "").lower()
    return "cs" if al.startswith(("cs", "sk")) or ",cs" in al or ";cs" in al else "en" if al else "cs"


def page(h, L, body, status=200, script=""):
    nonce = secrets.token_urlsafe(12)
    t = T[L]
    doc = (f"<!doctype html><html lang='{L}'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
           f"<meta name='robots' content='noindex,nofollow'><title>Holbox NAS</title><style nonce='{nonce}'>{CSS}</style></head><body><div class='w'>"
           f"<div class='hd'><img src='/s/_logo.svg' alt=''><div><b>HOLBOX<sup class='tm'>™</sup></b> <span>NAS</span></div></div>{body}"
           f"<div class='ft'><b>{t['by']}</b><p>{t['about']}</p><a href='{t['web']}' target='_blank' rel='noopener'>{t['more']} →</a><small class='tmn'>{t['tm']}</small></div></div>{f'<script nonce={chr(39)}{nonce}{chr(39)}>{script}</script>' if script else ''}</body></html>")
    data = doc.encode()
    h.send_response(status)
    h.send_header("Content-Type", "text/html; charset=utf-8")
    h.send_header("Content-Length", str(len(data)))
    h.send_header("Content-Security-Policy", f"default-src 'none'; img-src 'self'; style-src 'nonce-{nonce}'; script-src 'nonce-{nonce}'; "
                                             "connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
    sec_headers(h)
    h.end_headers()
    if h.command != "HEAD":
        h.wfile.write(data)


def sec_headers(h):
    h.send_header("X-Frame-Options", "DENY")
    h.send_header("X-Content-Type-Options", "nosniff")
    h.send_header("Referrer-Policy", "no-referrer")
    h.send_header("Cache-Control", "no-store")
    h.send_header("X-Robots-Tag", "noindex, nofollow")


def bad_page(h, L, status=404):
    t = T[L]
    page(h, L, f"<div class='c'><h1>{t['bad']}</h1><p class='m'>{t['bad_t']}</p></div>", status)


def paused_page(h, L):
    t = T[L]
    page(h, L, f"<div class='c'><h1>{t['paused']}</h1><p class='m'>{t['paused_t']}</p></div>", 503)


def exp_line(link, L):
    if not link.get("exp"):
        return ""
    d = time.localtime(link["exp"])
    return f"<p class='m'>{T[L]['valid']} {d.tm_mday}. {d.tm_mon}. {d.tm_year} {d.tm_hour}:{d.tm_min:02d}</p>"


# ---------------------------------------------------------------- server
class H(BaseHTTPRequestHandler):
    server_version = "Holbox"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 120                              # nečinné / „slowloris“ spojení neblokuje vlákno navždy (Funnel jde bez nginx)

    def log_message(self, fmt, *a):          # do deníku bez IP a bez kódu odkazu (kód = klíč)
        pass

    def client_ip(self):
        ip = self.client_address[0]
        if ip in ("127.0.0.1", "::1"):
            # Funnel jde přímo sem a skutečnou adresu PŘIPOJÍ na konec X-Forwarded-For – první položky i X-Real-IP si může
            # klient vymyslet (obcházení blokování hesla), proto má přednost poslední položka. nginx (LAN) X-Forwarded-For
            # maže a posílá X-Real-IP.
            ip = (",".join(self.headers.get_all("X-Forwarded-For") or []).split(",")[-1].strip() or self.headers.get("X-Real-IP") or ip)
        return ip

    def body_len(self):
        try:
            return max(0, int(self.headers.get("Content-Length") or 0))
        except ValueError:
            return 0

    def parse_request(self):
        """Požadavek s tělem: po odpovědi spojení vždy zavřít. Nepřečtený zbytek těla by se jinak vyložil jako další požadavek
        a Funnel používá jedno spojení pro víc návštěvníků – cizí odpověď by dostal někdo jiný."""
        self._body_read = False
        if not super().parse_request():
            return False
        if self.headers.get("Transfer-Encoding") or (self.headers.get("Content-Length") or "0").strip() != "0":
            self.close_connection = True
        return True

    def end_headers(self):
        if self.close_connection:
            self.send_header("Connection", "close")
        super().end_headers()

    def drain(self, limit):
        """Přečíst a zahodit tělo do daného limitu (zavření s nepřečtenými daty by odesílateli zahodilo i odpověď)."""
        left = self.body_len()
        if 0 < left <= limit:
            try:
                while left > 0:
                    b = self.rfile.read(min(CHUNK, left))
                    if not b:
                        break
                    left -= len(b)
            except OSError:
                pass

    def route(self):
        u = urlsplit(self.path)
        parts = [unquote(p) for p in u.path.split("/") if p]
        if parts and parts[0] == "s":
            parts = parts[1:]
        return parts, parse_qs(u.query, errors="surrogateescape")

    def authed(self, link):
        if not link.get("pw"):
            return True
        c = self.headers.get("Cookie") or ""
        want = cookie_val(link)
        return any(hmac.compare_digest(v.strip().split("=", 1)[-1].encode(errors="replace"), want.encode()) for v in c.split(";") if v.strip().startswith("hb_" + link["id"][:12] + "="))

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        L = lang_of(self)
        self.drain(65536)
        try:
            parts, q = self.route()
            if parts == ["_logo.svg"]:
                return self.send_static(LOGO, "image/svg+xml")
            if not parts or not ID_RE.match(parts[0]):
                return bad_page(self, L)
            link = links().get(parts[0])
            rel, sub = (q.get("p") or [""])[0], parts[1] if len(parts) > 1 else ""
            if not valid(link, resume=sub == "dl" and self.resuming(parts[0], rel)):
                return bad_page(self, L, 410 if link else 404)
            if not self.authed(link):
                return self.pw_form(link, L)
            if paused(link):
                return paused_page(self, L)
            if link["kind"] == "up":
                return self.up_page(link, L) if not sub else bad_page(self, L)
            if sub == "dl":
                return self.download(link, rel)
            if sub == "zip":
                return self.zipdl(link, rel)
            return self.down_page(link, L, rel)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_POST(self):
        L = lang_of(self)
        body = b""
        if self.body_len() <= 4096:
            body = self.rfile.read(self.body_len())
        else:
            self.drain(65536)
        parts, q = self.route()
        if len(parts) != 2 or parts[1] != "heslo" or not ID_RE.match(parts[0]):
            return bad_page(self, L)
        link = links().get(parts[0])
        if not valid(link) or not link.get("pw"):
            return bad_page(self, L)
        keys = {"ip:" + self.client_ip(): FAIL_MAX, "id:" + link["id"]: FAIL_MAX * 5}   # z jedné adresy i na jeden odkaz celkem
        with _fail_lock:
            now = time.time()
            for k in list(_fails):
                if now > _fails[k][1]:
                    del _fails[k]
            if any(_fails.get(k, (0, 0))[0] >= m for k, m in keys.items()):
                return page(self, L, f"<div class='c'><h1>{T[L]['busy']}</h1></div>", 429)
        form = parse_qs(body.decode(errors="replace"))
        pw = (form.get("pw") or [""])[0]
        if not pw_ok(link["pw"], pw):
            with _fail_lock:
                for k in keys:
                    c, reset = _fails.get(k, (0, time.time() + FAIL_WIN))
                    _fails[k] = (c + 1, reset)
            return self.pw_form(link, L, bad=True)
        self.send_response(303)
        self.send_header("Location", "/s/" + link["id"])
        self.send_header("Set-Cookie", f"hb_{link['id'][:12]}={cookie_val(link)}; Path=/s/{link['id']}; HttpOnly; Secure; SameSite=Strict")
        self.send_header("Content-Length", "0")
        sec_headers(self)
        self.end_headers()

    def do_PUT(self):
        """Nahrání jednoho souboru do schránky: PUT /s/<kód>/up?name=<jméno>, tělo = obsah souboru."""
        parts, q = self.route()
        if len(parts) != 2 or parts[1] != "up" or not ID_RE.match(parts[0]):
            return self.jerr(404, "odkaz neplatí")
        link = links().get(parts[0])
        if not valid(link) or link["kind"] != "up":
            return self.jerr(410, "odkaz neplatí")
        if not self.authed(link):
            return self.jerr(403, "heslo")
        if paused(link):
            return self.jerr(503, T[lang_of(self)]["nowrite"])
        if self.headers.get("X-Holbox") != "1":
            return self.jerr(400, "neplatný požadavek")
        name = (q.get("name") or [""])[0].strip().replace("\\", "/").split("/")[-1]
        name = short_name(re.sub(r"[\x00-\x1f\x7f]", "", name))
        if not safe_name(name):
            return self.jerr(400, "neplatný název souboru")
        try:
            size = int(self.headers.get("Content-Length") or -1)
        except ValueError:
            size = -1
        if size < 0:
            return self.jerr(411, "chybí velikost")
        if link.get("max_file") and size > link["max_file"]:
            return self.jerr(413, "soubor je moc velký")
        lid = link["id"]
        with _flow_lock:
            full = link.get("max_total") and counters(lid).get("up_bytes", 0) + _inflight.get(lid, 0) + size > link["max_total"]
            if not full:
                _inflight[lid] = _inflight.get(lid, 0) + size
        if full:
            return self.jerr(413, "schránka je plná")
        try:
            return self.receive(link, name, size)
        finally:
            with _flow_lock:
                _inflight[lid] -= size
                if _inflight[lid] <= 0:
                    del _inflight[lid]

    def receive(self, link, name, size):
        d = resolve(link, "")
        if not d or not os.path.isdir(d):
            return self.jerr(410, "složka neexistuje")
        sv = os.statvfs(d)
        if sv.f_bavail * sv.f_frsize - size < FREE_RESERVE:
            return self.jerr(507, "na NASu není místo")
        tmp = os.path.join(d, f".holbox-prijem-{secrets.token_hex(6)}.part")
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o664)
        except OSError as e:                          # práva ke složce se změnila, pool jen pro čtení…
            event(f"Schránka „{link.get('name') or link['id'][:6]}“: soubor nejde uložit",
                  f"Do složky {link.get('path', '')} nejde zapisovat ({e.strerror}). Zkontroluj oprávnění složky.", "bad")
            return self.jerr(503, T[lang_of(self)]["nowrite"])
        self._body_read = True                        # od teď se tělo čte (chyba uprostřed = přerušené spojení)
        try:
            left = size
            while left > 0:
                b = self.rfile.read(min(CHUNK, left))
                if not b:
                    raise ConnectionError("přerušeno")
                left -= len(b)
                b = memoryview(b)
                while b:                              # zápis může uložit jen část (dochází místo) – zbytek dopsat, nebo skončit chybou
                    b = b[os.write(fd, b):]
            os.fsync(fd)
            os.close(fd)
            fd = None
            if av_on():
                res, what = av_scan(tmp) if size < AV_MAX else ("error", "větší než 2 GB")
                if res == "virus":
                    os.unlink(tmp)
                    bump(link["id"], av_hits=1)
                    event(f"Schránka „{link.get('name') or link['id'][:6]}“: zachycen virus – soubor zahozen",
                          f"Soubor „{name}“ obsahoval {what}. Do složky {link.get('path', '')} se neuložil; odesílateli se ukázala chyba.", "bad")
                    return self.jerr(422, "VIRUS:" + what)
                if res == "error":
                    bump(link["id"], av_skip=1)
            final = place(tmp, d, name)
        except Exception:
            if fd is not None:
                os.close(fd)
            try:
                os.unlink(tmp)
            except OSError:
                pass
            return self.jerr(500, "nahrání se nepovedlo")
        bump(link["id"], up_files=1, up_bytes=size)
        return self.jsend(200, {"ok": True, "name": os.path.basename(final)})

    # ------------------------------------------------ odpovědi
    def jsend(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        sec_headers(self)
        self.end_headers()
        self.wfile.write(data)

    def jerr(self, code, msg):
        """Chyba nahrání. Nepřečtené tělo do 256 MB se dočte a zahodí – jinak by nginx místo naší odpovědi
        („schránka je plná“) vrátil 502; větší se nečte a spojení se zavře (stránka schránky limity hlídá předem)."""
        if self.command == "PUT" and not self._body_read:
            self.drain(DRAIN_MAX)
        self.close_connection = True
        return self.jsend(code, {"error": msg})

    def send_static(self, path, ctype):
        try:
            data = open(path, "rb").read()
        except OSError:
            data = b""
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "max-age=86400")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def pw_form(self, link, L, bad=False):
        t = T[L]
        page(self, L, f"<div class='c'><h1>{t['pw']}</h1><p class='m'>{html.escape(link.get('name', ''))}</p>"
                      f"<form method='post' action='/s/{link['id']}/heslo'><label>{t['pw_lbl']}<input type='password' name='pw' autofocus required></label>"
                      f"{'<p class=e>' + t['pw_bad'] + '</p>' if bad else ''}<button class='b'>{t['pw_b']}</button></form></div>", 401 if bad else 200)

    def down_page(self, link, L, rel):
        t = T[L]
        p = resolve(link, rel)
        if not p or not os.path.exists(p):
            return bad_page(self, L)
        base = f"/s/{link['id']}"
        title = html.escape(show(link.get("name") or os.path.basename(link["abs"])))
        if os.path.isfile(p):
            st = os.stat(p)
            return page(self, L, f"<div class='c'><h1>{title}</h1><p class='m'>{fmt_bytes(st.st_size)}</p>{exp_line(link, L)}"
                                 f"<p><a class='b' href='{base}/dl?p={url(rel)}'>⬇ {t['dl']}</a></p></div>")
        items = []
        for e in sorted(os.scandir(p), key=lambda e: (not e.is_dir(follow_symlinks=False), e.name.lower())):
            if not safe_name(e.name) or e.is_symlink():
                continue
            r = (rel.strip("/") + "/" + e.name).strip("/")
            if e.is_dir(follow_symlinks=False):
                items.append(f"<tr><td>📁 <a href='{base}?p={url(r)}'>{html.escape(show(e.name))}</a></td><td class='n'></td>"
                             f"<td class='n'><a class='b s' href='{base}/zip?p={url(r)}'>ZIP</a></td></tr>")
            elif e.is_file(follow_symlinks=False):
                items.append(f"<tr><td>📄 {html.escape(show(e.name))}</td><td class='n'>{fmt_bytes(e.stat().st_size)}</td>"
                             f"<td class='n'><a class='b s' href='{base}/dl?p={url(r)}'>⬇</a></td></tr>")
            if len(items) >= 2000:
                break
        up = ""
        if rel.strip("/"):
            par = "/".join(rel.strip("/").split("/")[:-1])
            up = f"<p><a href='{base}?p={url(par)}'>↑ {t['up']}</a> · <span class='m'>{html.escape(show(rel.strip('/')))}</span></p>"
        page(self, L, f"<div class='c'><h1>📁 {title}</h1>{exp_line(link, L)}"
                      f"<p><a class='b' href='{base}/zip?p={url(rel)}'>⬇ {t['zip']}</a></p>{up}"
                      f"{'<table>' + ''.join(items) + '</table>' if items else '<p class=m>' + t['empty'] + '</p>'}</div>")

    def range(self):
        return re.match(r"^bytes=(\d+)-(\d*)$", self.headers.get("Range") or "")

    def resuming(self, lid, rel):
        """Pokračování stahování, které z téže adresy už bylo započítané (přerušené spojení)."""
        r = self.range()
        return bool(r and int(r.group(1)) > 0 and time.time() - _started.get((lid, self.client_ip(), rel), 0) < RESUME_WIN)

    def download(self, link, rel):
        p = resolve(link, rel)
        try:
            f = open(p, "rb") if p and os.path.isfile(p) else None
        except OSError:                             # soubor bez práva ke čtení
            f = None
        if not f:
            return bad_page(self, lang_of(self))
        with f:
            self.send_file(link, rel, p, f)

    def send_file(self, link, rel, p, f):
        st = os.fstat(f.fileno())
        size, start, end = st.st_size, 0, st.st_size - 1
        etag = f'"{st.st_mtime_ns:x}-{size:x}"'     # bez něj prohlížeč přerušené stahování začne znovu
        rng = self.range()
        if rng and (self.headers.get("If-Range") or etag) != etag:
            rng = None                              # soubor se mezitím změnil → celý znovu
        cont = bool(rng) and self.resuming(link["id"], rel)     # pokračování přerušeného stahování se znovu nepočítá
        if not cont and not valid(link):            # celý soubor po vyčerpání počtu ne
            return bad_page(self, lang_of(self), 410)
        if rng:
            start = int(rng.group(1))
            end = min(int(rng.group(2)) if rng.group(2) else size - 1, size - 1)
            if start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
        self.send_response(206 if rng else 200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{url(os.path.basename(p))}")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("ETag", etag)
        self.send_header("Accept-Ranges", "bytes")
        if rng:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        sec_headers(self)
        self.end_headers()
        if self.command == "HEAD":
            return
        if not cont:
            now = time.time()
            with _flow_lock:
                for k in [k for k, v in _started.items() if now - v > RESUME_WIN]:
                    del _started[k]
                _started[(link["id"], self.client_ip(), rel)] = now
            bump(link["id"], dl=1)
        f.seek(start)
        left = end - start + 1
        while left > 0:
            b = f.read(min(CHUNK, left))
            if not b:
                break
            self.wfile.write(b)
            left -= len(b)

    def zipdl(self, link, rel):
        p = resolve(link, rel)
        if not p or not os.path.isdir(p):
            return bad_page(self, lang_of(self))
        name = (os.path.basename(p) or "holbox") + ".zip"
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{url(name)}")
        self.send_header("Transfer-Encoding", "chunked")
        sec_headers(self)
        self.end_headers()
        if self.command == "HEAD":
            self.wfile.write(b"0\r\n\r\n")
            return
        bump(link["id"], dl=1)
        w = _Chunked(self.wfile)
        base = os.path.dirname(p)
        with zipfile.ZipFile(w, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
            for dirpath, dirnames, filenames in os.walk(p):
                dirnames[:] = sorted(d for d in dirnames if safe_name(d) and not os.path.islink(os.path.join(dirpath, d)))
                rd = os.path.relpath(dirpath, base)
                if not filenames and not dirnames:
                    zf.writestr(show(rd) + "/", b"")
                for fn in sorted(f for f in filenames if safe_name(f)):
                    fp = os.path.join(dirpath, fn)
                    try:
                        if not _st.S_ISREG(os.lstat(fp).st_mode):
                            continue
                        zi = zipfile.ZipInfo.from_file(fp, show(os.path.join(rd, fn)), strict_timestamps=False)   # i soubory s datem před rokem 1980
                        zi.compress_type = zipfile.ZIP_STORED
                        with open(fp, "rb") as src, zf.open(zi, "w", force_zip64=True) as dst:
                            while True:
                                b = src.read(CHUNK)
                                if not b:
                                    break
                                dst.write(b)
                    except OSError:
                        continue
        w.finish()

    def up_page(self, link, L):
        t = T[L]
        c = counters(link["id"])
        lim = []
        if link.get("max_file"):
            lim.append(f"{t['up_lim']}: {fmt_bytes(link['max_file'])}")
        if link.get("max_total"):
            lim.append(f"{t['up_left']}: {fmt_bytes(max(0, link['max_total'] - c.get('up_bytes', 0)))}")
        body = (f"<div class='c'><h1>📥 {html.escape(link.get('name') or t['up_h'])}</h1><p class='m'>{t['up_note']}{' ' + t['av_note'] if av_on() else ''}</p>{exp_line(link, L)}"
                f"<div class='dz' id='dz'><p>{t['up_t']}</p><input type='file' id='fi' multiple hidden>"
                f"<button class='b' id='pick' type='button'>{t['up_b']}</button><p class='m'>{' · '.join(lim)}</p></div>"
                f"<div id='sum' class='sum' hidden></div><div id='list'></div></div>")
        tx = {k: t[k] for k in ("err", "sent", "wait", "virus", "vir_sum", "too_big", "full", "conn", "left", "sending", "of", "all_ok", "some_bad", "leave", "files")}
        tx["saving"] = t["scanning"] if av_on() else t["saving"]
        lims = {"maxf": link.get("max_file") or 0, "left": max(0, link["max_total"] - c.get("up_bytes", 0)) if link.get("max_total") else -1}
        js = ("const U=" + json.dumps(f"/s/{link['id']}/up") + ",TX=" + json.dumps(tx, ensure_ascii=False) + ",LIM=" + json.dumps(lims) + ";" + UP_JS)
        page(self, L, body, script=js)


UP_JS = r"""
const $=s=>document.querySelector(s),q=[],all=[],T0=document.title;let busy=false,cur=null;
function fb(n){const u=['B','kB','MB','GB','TB'];let i=0;while(n>=1000&&i<4){n/=1000;i++}return (i?n.toFixed(1).replace('.',','):n)+' '+u[i]}
function ft(s){s=Math.round(s);return s<60?s+' s':s<3600?Math.floor(s/60)+' min '+(s%60)+' s':Math.floor(s/3600)+' h '+Math.floor(s%3600/60)+' min'}
function add(fs){for(const f of fs){const r=document.createElement('div');r.className='f';
 r.innerHTML='<div class="fh"><span class="fn"></span><i></i></div><div class="bar"><div></div></div><div class="fs m"></div>';
 r.querySelector('.fn').textContent=f.name;r.querySelector('i').textContent=fb(f.size);r.querySelector('.fs').textContent=TX.wait;
 $('#list').appendChild(r);const it={f,r,st:'wait'};q.push(it);all.push(it)}sum();run()}
function sum(){const el=$('#sum'),n=all.length,ok=all.filter(x=>x.st=='ok').length,vir=all.filter(x=>x.st=='vir').length,bad=all.filter(x=>x.st=='bad').length+vir;
 el.hidden=!n;if(!n)return;
 if(busy||q.length){const tot=all.reduce((a,x)=>a+x.f.size,0),done=all.reduce((a,x)=>a+(x.st=='ok'||x.st=='bad'||x.st=='vir'?x.f.size:x.st=='up'?(x.ld||0):0),0),p=tot?Math.floor(done*100/tot):0;
  el.className='sum';el.innerHTML='<b></b><div class="bar big"><div></div></div>';el.querySelector('b').textContent=TX.sending+' '+(ok+bad+1)+' '+TX.of+' '+n+' – '+p+' %';
  el.querySelector('.bar>div').style.width=p+'%';document.title=p+' % – '+T0}
 else{el.className='sum '+(bad?'bad':'ok');el.textContent=vir?TX.vir_sum.replace('{ok}',ok).replace('{vir}',vir)+(bad>vir?' · '+TX.some_bad.replace('{ok}',ok).replace('{bad}',bad-vir):''):bad?TX.some_bad.replace('{ok}',ok).replace('{bad}',bad):'✓ '+TX.all_ok+' ('+ok+' '+TX.files[ok==1?0:ok>=2&&ok<=4?1:2]+')';document.title=(bad?'⚠ ':'✓ ')+T0}}
function fin(it,ok,msg){const r=it.r;it.st=ok?'ok':msg.startsWith('VIRUS:')?'vir':'bad';r.querySelector('.bar').remove();const s=r.querySelector('.fs');
 s.textContent=ok?'✓ '+TX.sent:msg.startsWith('VIRUS:')?'⛔ '+TX.virus+' ('+msg.slice(6)+')':TX.err+(msg?': '+msg:'');s.className='fs '+(ok?'ok':'e');busy=false;cur=null;sum();run()}
function run(){if(busy||!q.length)return;busy=true;const it=q.shift();cur=it;it.st='up';const {f,r}=it,x=new XMLHttpRequest(),t0=Date.now(),s=r.querySelector('.fs');
 if(LIM.maxf&&f.size>LIM.maxf)return fin(it,false,TX.too_big+' '+fb(LIM.maxf));
 if(LIM.left>=0&&f.size>LIM.left)return fin(it,false,TX.full+' '+fb(LIM.left));
 x.open('PUT',U+'?name='+encodeURIComponent(f.name));x.setRequestHeader('X-Holbox','1');
 x.upload.onprogress=e=>{if(!e.lengthComputable)return;it.ld=e.loaded;const p=e.loaded*100/e.total,sec=(Date.now()-t0)/1000,v=e.loaded/Math.max(sec,.1);
  r.querySelector('.bar>div').style.width=p+'%';
  s.textContent=e.loaded>=e.total?TX.saving:Math.floor(p)+' % · '+fb(e.loaded)+' / '+fb(e.total)+' · '+fb(v)+'/s'+(sec>2?' · '+TX.left+' '+ft((e.total-e.loaded)/v):'');sum()};
 x.onload=()=>{let m='';try{m=JSON.parse(x.responseText).error||''}catch(e){}if(x.status==200&&LIM.left>=0)LIM.left-=f.size;
  fin(it,x.status==200,m||(x.status==200?'':x.status>=502?TX.conn:'HTTP '+x.status))};
 x.onerror=()=>fin(it,false,TX.conn);s.textContent='0 %';x.send(f)}
$('#pick').onclick=()=>$('#fi').click();$('#fi').onchange=e=>{add(e.target.files);e.target.value=''};
const dz=$('#dz');
['dragenter','dragover'].forEach(k=>document.addEventListener(k,e=>{e.preventDefault();dz.classList.add('on')}));
['dragleave','drop'].forEach(k=>document.addEventListener(k,e=>{e.preventDefault();if(k=='drop'||!e.relatedTarget)dz.classList.remove('on')}));
document.addEventListener('drop',e=>add([...e.dataTransfer.files].filter(f=>f.size||f.type)));
addEventListener('beforeunload',e=>{if(busy||q.length){e.preventDefault();e.returnValue=TX.leave;return TX.leave}});
"""


class _Chunked:
    """Výstup pro zipfile → HTTP chunked (ZIP se nikam neukládá)."""
    def __init__(self, w):
        self.w, self.pos, self.buf = w, 0, bytearray()

    def write(self, b):
        self.buf += b
        self.pos += len(b)
        if len(self.buf) >= CHUNK:
            self.flush()
        return len(b)

    def tell(self):
        return self.pos

    def flush(self):
        if self.buf:
            self.w.write(f"{len(self.buf):x}\r\n".encode() + bytes(self.buf) + b"\r\n")
            self.buf.clear()

    def finish(self):
        self.flush()
        self.w.write(b"0\r\n\r\n")


def short_name(name, limit=200):
    """Dlouhé jméno zkrátit tak, aby zůstala přípona (limit v bajtech – ZFS dovolí 255, rezerva na „ (12)“)."""
    if len(name.encode()) <= limit:
        return name
    stem, ext = os.path.splitext(name)
    if len(ext.encode()) > 20:
        stem, ext = name, ""
    b = stem.encode()[:limit - len(ext.encode())]
    return b.decode(errors="ignore").rstrip() + ext


class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        """Klient zavřel spojení (zavřená stránka, přerušené stahování) – běžné, do deníku nepatří."""
        import sys
        e = sys.exc_info()[1]
        if isinstance(e, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError)):
            return
        super().handle_error(request, client_address)


def place(tmp, d, name):
    """Hotový soubor pod jeho jménem – existující se nepřepíše („foto (2).jpg“)."""
    stem, ext = os.path.splitext(name)
    for i in range(1, 10000):
        cand = os.path.join(d, name if i == 1 else f"{stem} ({i}){ext}")
        try:
            os.link(tmp, cand)                    # nepřepíše existující soubor (atomicky)
            os.unlink(tmp)
            return cand
        except FileExistsError:
            continue
    raise OSError("příliš mnoho souborů se stejným jménem")


def main():
    os.umask(0o002)                               # nové soubory jako ze sdílení (skupina smí zapisovat)
    os.makedirs(STATE_DIR, exist_ok=True)
    secret()
    threading.Thread(target=notifier, daemon=True).start()
    srv = Server(("127.0.0.1", PORT), H)
    srv.daemon_threads = True
    srv.serve_forever()


if __name__ == "__main__":
    main()
