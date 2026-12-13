#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – záloha nastavení na datových poolech (volá pomocník helper.py jako root).

Web po každé změně nastavení předá pomocníkovi zálohu nastavení (stejný tar.gz jako „Stáhnout zálohu nastavení“)
a ten ji zašifrovanou uloží na kořen každého datového poolu do skryté složky .holbox/nastaveni (jen root, 0700),
posledních KEEP kusů. Po přeinstalaci / výměně systémového disku se pool naimportuje a záloha se z něj obnoví.

Šifrování: náhodný datový klíč instalace (DK) leží jen na systémovém disku (KEYF, root 0600). Každý soubor nese
DK zabalený klíčem odvozeným z hesla správce (scrypt) – obnova tedy potřebuje heslo správce z doby zálohy.
Zabalení se obnoví při přihlášení / změně hesla (heslo je jen v tu chvíli k dispozici), do té doby se nic neukládá.
Šifra: proud z HMAC-SHA256 v režimu čítače + HMAC-SHA256 přes hlavičku, nonce a šifrový text (šifruj, pak podepiš) –
jen standardní knihovna Pythonu (bez dalších balíčků, i v offline instalaci z ISO).
Hlavička (název NASu, verze, datum, pooly) je čitelná bez hesla, aby šlo zálohy vypsat; je ale podepsaná.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time

DIR = ".holbox"                                   # na kořeni poolu (Prohlížeč souborů, hledání i analyzátor ji skrývají)
SUB = "nastaveni"
KEEP = 10
KEYF = "/etc/archa-nas/cfgpool.json"              # {"dk": hex, "wrap": {...}} – jen root
FORMAT = "holbox-nastaveni-1"
NAME_RE = re.compile(r"^nastaveni_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}\.hbx\Z")
MAX_FILE = 24 * 1024 * 1024
SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1}
OWNER = 0                                          # vlastník složek (testy mimo roota ho mění)


class Bad(Exception):
    pass


# ---------------------------------------------------------------- šifrování

def _stream(key, nonce, n):
    out, ctr = bytearray(), 0
    while len(out) < n:
        out += hmac.new(key, nonce + ctr.to_bytes(8, "big"), hashlib.sha256).digest()
        ctr += 1
    return bytes(out[:n])


def _xor(a, b):
    return (int.from_bytes(a, "big") ^ int.from_bytes(b, "big")).to_bytes(len(a), "big") if a else b""


def _keys(k):
    return hmac.new(k, b"holbox-enc", hashlib.sha256).digest(), hmac.new(k, b"holbox-mac", hashlib.sha256).digest()


def seal(k, data, aad=b""):
    ke, km = _keys(k)
    nonce = secrets.token_bytes(16)
    ct = _xor(data, _stream(ke, nonce, len(data)))
    tag = hmac.new(km, aad + nonce + ct, hashlib.sha256).digest()
    return nonce, ct, tag


def unseal(k, nonce, ct, tag, aad=b""):
    ke, km = _keys(k)
    if not hmac.compare_digest(hmac.new(km, aad + nonce + ct, hashlib.sha256).digest(), tag):
        raise Bad("špatné heslo nebo poškozená záloha")
    return _xor(ct, _stream(ke, nonce, len(ct)))


def kek(password, salt, p=SCRYPT):
    return hashlib.scrypt(str(password).encode(), salt=salt, n=int(p["n"]), r=int(p["r"]), p=int(p["p"]),
                          maxmem=256 * 1024 * 1024, dklen=32)


def wrap(dk, password):
    salt = secrets.token_bytes(16)
    nonce, ct, tag = seal(kek(password, salt), dk, b"holbox-wrap")
    return {"kdf": "scrypt", **SCRYPT, "salt": salt.hex(), "nonce": nonce.hex(), "ct": ct.hex(), "tag": tag.hex()}


def unwrap(w, password):
    p = {k: w[k] for k in ("n", "r", "p")}
    if not (isinstance(p["n"], int) and 2 ** 14 <= p["n"] <= 2 ** 20 and 1 <= p["r"] <= 16 and 1 <= p["p"] <= 4):
        raise Bad("neplatná záloha")
    return unseal(kek(password, bytes.fromhex(w["salt"]), p), bytes.fromhex(w["nonce"]), bytes.fromhex(w["ct"]),
                  bytes.fromhex(w["tag"]), b"holbox-wrap")


# ---------------------------------------------------------------- klíč instalace

def _load_key():
    try:
        with open(KEYF) as f:
            k = json.load(f)
        return k if isinstance(k, dict) and re.fullmatch(r"[0-9a-f]{64}", str(k.get("dk", ""))) else None
    except (OSError, ValueError):
        return None


def _save_key(k):
    os.makedirs(os.path.dirname(KEYF), exist_ok=True)
    tmp = KEYF + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(k, f)
    os.chmod(tmp, 0o600)
    os.replace(tmp, KEYF)


def set_password(password):
    """Při přihlášení / změně hesla: zabalit klíč instalace aktuálním heslem správce (jen když se změnilo)."""
    if not isinstance(password, str) or not password:
        raise Bad("chybí heslo")
    k = _load_key() or {"dk": secrets.token_hex(32)}
    dk = bytes.fromhex(k["dk"])
    if isinstance(k.get("wrap"), dict):
        try:
            if unwrap(k["wrap"], password) == dk:
                return False                       # stejné heslo – nic nového
        except (Bad, KeyError, ValueError, TypeError):
            pass
    k["wrap"] = wrap(dk, password)
    k["t"] = int(time.time())
    _save_key(k)
    return True


def has_key():
    k = _load_key()
    return bool(k and isinstance(k.get("wrap"), dict))


# ---------------------------------------------------------------- soubory na poolech

def pool_dir(mp):
    return os.path.join(mp, DIR, SUB)


def _mkdirs(mp):
    """Složky vytvořit bez následování odkazů (kořen poolu může upravit uživatel s právy ke kořeni)."""
    for p in (os.path.join(mp, DIR), pool_dir(mp)):
        try:
            os.mkdir(p, 0o700)
        except FileExistsError:
            pass
        st = os.lstat(p)
        if not os.path.isdir(p) or os.path.islink(p) or st.st_uid != OWNER:
            raise Bad(f"{p}: není složka pomocníka")
        os.chmod(p, 0o700)


def save(mp, data, meta):
    """Zapsat šifrovanou zálohu do poolu (přípojný bod kořene mp) a smazat nejstarší nad KEEP. Vrací název souboru."""
    k = _load_key()
    if not (k and isinstance(k.get("wrap"), dict)):
        raise Bad("klíč zatím není – vznikne po přihlášení správce")
    _mkdirs(mp)
    meta = dict(meta, format=FORMAT)
    head = json.dumps(meta, sort_keys=True, ensure_ascii=False).encode()
    nonce, ct, tag = seal(bytes.fromhex(k["dk"]), data, head)
    name = time.strftime("nastaveni_%Y-%m-%d_%H-%M-%S.hbx", time.localtime(meta.get("t") or time.time()))
    d = pool_dir(mp)
    body = json.dumps({"format": FORMAT, "head": base64.b64encode(head).decode(), "wrap": k["wrap"],
                       "nonce": nonce.hex(), "tag": tag.hex(), "ct": base64.b64encode(ct).decode()}).encode()
    tmp = os.path.join(d, "." + name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(body)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, os.path.join(d, name))
    for old in sorted(n for n in os.listdir(d) if NAME_RE.match(n))[:-KEEP]:
        os.remove(os.path.join(d, old))
    for n in os.listdir(d):                      # zbytky po výpadku při zápisu
        if n.endswith(".tmp") and n.startswith("."):
            try:
                if time.time() - os.lstat(os.path.join(d, n)).st_mtime > 3600:
                    os.remove(os.path.join(d, n))
            except OSError:
                pass
    return name


def _read(mp, name):
    if not NAME_RE.match(name or ""):
        raise Bad("neplatný název zálohy")
    p = os.path.join(pool_dir(mp), name)
    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as f:
        raw = f.read(MAX_FILE + 1)
    if len(raw) > MAX_FILE:
        raise Bad("záloha je příliš velká")
    try:
        j = json.loads(raw)
        if j.get("format") != FORMAT:
            raise ValueError
        head = base64.b64decode(j["head"])
        meta = json.loads(head)
        if not isinstance(meta, dict):
            raise ValueError
        return j, head, meta, len(raw)
    except (ValueError, KeyError, TypeError):
        raise Bad("poškozená záloha")


def listing(mp):
    """Zálohy v poolu (nejnovější první) – jen hlavičky, bez hesla."""
    d = pool_dir(mp)
    try:
        if os.path.islink(os.path.join(mp, DIR)) or os.path.islink(d) or not os.path.isdir(d):
            return []
        names = sorted((n for n in os.listdir(d) if NAME_RE.match(n)), reverse=True)
    except OSError:
        return []
    out = []
    for n in names[:KEEP * 3]:
        try:
            _j, _h, meta, size = _read(mp, n)
        except (Bad, OSError):
            out.append({"name": n, "bad": True})
            continue
        m = {k: meta.get(k) for k in ("t", "created", "version", "hostname", "nas_id", "pools", "shares", "users", "fp")}
        out.append(dict(m, name=n, size=size))
    return out


def open_backup(mp, name, password):
    """Rozšifrovat zálohu heslem správce z doby zálohy → (tar.gz, hlavička)."""
    j, head, meta, _ = _read(mp, name)
    try:
        dk = unwrap(j["wrap"], password)
    except Bad:
        time.sleep(1)                              # zkoušení hesel zpomalit (scrypt už stojí desetiny sekundy)
        raise Bad("heslo nesouhlasí – zadej heslo správce, které platilo v době zálohy")
    except (KeyError, ValueError, TypeError):
        raise Bad("poškozená záloha")
    try:
        data = unseal(dk, bytes.fromhex(j["nonce"]), base64.b64decode(j["ct"]), bytes.fromhex(j["tag"]), head)
    except (Bad, KeyError, ValueError, TypeError):
        raise Bad("záloha je poškozená (nesouhlasí kontrolní součet) – vyber jinou")
    return data, meta
