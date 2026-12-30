#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Uživatelský test na testovacím NASu: projde běžné postupy přes stejné adresy jako správa v prohlížeči a výsledek
ověří zvenku (SMB, SFTP, FTPS, odkaz ke sdílení bez přihlášení). Části běží souběžně, přihlášení a 2FA až nakonec.

Vše zkušební se jmenuje „zkt…“ a na konci se smaže, nastavení (FTP, plán zapnutí, heslo správce) se vrátí; nakonec se
porovná, že nastavení NASu je stejné jako před testem. Heslo správce se na dobu testu nahradí náhodným.
JEN na testovací NAS (ARCHA_TEST_HOST z ~/.config/archa-build.env), jiný odmítne.

Použití: web-tools/uzivtest.py [--uklid] [část …]     části: ucty slozky soubory sit zaloha nastaveni prihlaseni
Potřebuje: smbclient, curl se SFTP, ssh klíč na testovací NAS. Kód 1 = něco neprošlo."""
import base64
import concurrent.futures as cf
import hashlib
import hmac
import http.client
import io
import json
import os
import re
import secrets
import ssl
import struct
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import zipfile
from urllib.parse import quote, urlencode

ENV = os.path.expanduser("~/.config/archa-build.env")
HOST = os.environ.get("ARCHA_TEST_HOST") or next(
    (m.group(1) for m in re.finditer(r"^\s*(?:export\s+)?ARCHA_TEST_HOST=[\"']?([^\"'\s]+)", open(ENV).read(), re.M)), "") \
    if os.path.exists(ENV) or os.environ.get("ARCHA_TEST_HOST") else ""
IP = HOST.split("@")[-1]
PW = "Zkt-" + secrets.token_urlsafe(12)
UPW = "Zkt1" + secrets.token_hex(5)
TMP = tempfile.mkdtemp(prefix="uzivtest-")
CTX = ssl._create_unverified_context()
_out = threading.Lock()
RES = []
T0, _last = time.time(), {}


def ssh(script, inp=None):
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", HOST, script], input=inp,
                       capture_output=True, text=True, timeout=120)
    if r.returncode:
        raise RuntimeError("ssh: " + r.stderr.strip()[-300:])
    return r.stdout


def ok(part, what, cond, info=""):
    with _out:
        RES.append((part, what, bool(cond)))
        dt = time.time() - _last.get(part, T0)
        _last[part] = time.time()
        print(("  ✓ " if cond else "  ✗ ") + f"[{part}] {what}" + (f" ({dt:.0f} s)" if dt >= 3 else "") + ("" if cond else f"  → {str(info)[:300]}"), flush=True)
    return bool(cond)


class Web:
    """Prohlížeč bez obrazovky: cookie bere z odpovědí v pořadí, v jakém dorazí (jako Chrome)."""
    def __init__(self, login=True):
        self.ck = {}
        if login:
            c, d = self.post("/api/login", {"user": ADMIN, "password": PW})
            assert c == 200 and d.get("ok"), f"přihlášení: {c} {d}"

    def raw(self, m, path, body=None, head=None):
        h = {"X-MiniNAS": "1", **(head or {})}
        if self.ck:
            h["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.ck.items())
        if isinstance(body, (dict, list)):
            body, h["Content-Type"] = json.dumps(body), "application/json"
        c = http.client.HTTPSConnection(IP, timeout=60, context=CTX)
        c.request(m, path, body=body, headers=h)
        r = c.getresponse()
        data = r.read()
        for k, v in r.getheaders():
            if k.lower() == "set-cookie":
                n, x = v.split(";")[0].split("=", 1)
                self.ck[n] = x
        c.close()
        return r.status, data

    def api(self, m, path, body=None):
        c, d = self.raw(m, path, body)
        try:
            return c, json.loads(d)
        except ValueError:
            return c, {"error": f"(není JSON) {d[:80]!r}"}

    def get(self, p): return self.api("GET", p)
    def post(self, p, b=None): return self.api("POST", p, b or {})
    def dele(self, p, b=None): return self.api("DELETE", p, b or {})

    def form(self, path, fields, file):
        b = "zkt" + secrets.token_hex(8)
        out = b"".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
        out += f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="n.tar.gz"\r\n\r\n'.encode() + file + f"\r\n--{b}--\r\n".encode()
        c, d = self.raw("POST", path, out, {"Content-Type": f"multipart/form-data; boundary={b}"})
        return c, json.loads(d)


def smb(share, user, cmd, pw=None):
    f = os.path.join(TMP, "a" + secrets.token_hex(4))
    with open(os.open(f, os.O_WRONLY | os.O_CREAT, 0o600), "w") as x:
        x.write(f"username={user}\npassword={pw or UPW}\n")
    r = subprocess.run(["smbclient", f"//{IP}/{share}", "-A", f, "-c", cmd], capture_output=True, text=True, timeout=40, cwd=TMP)
    os.remove(f)
    return r.stdout + r.stderr


def curl(url, user, *a):
    r = subprocess.run(["curl", "-sSk", "-m", "20", *a, "-K", "-", url], input=f'user = "{user}:{UPW}"\n',
                       capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def wait(fn, t=30, step=.5):
    end = time.time() + t
    while time.time() < end:
        x = fn()
        if x:
            return x
        time.sleep(step)
    return fn()


def tmpfile(name, data):
    with open(os.path.join(TMP, name), "wb") as f:
        f.write(data)
    return name


def refused(part, what, r, word=""):
    """Odmítnuto srozumitelně: 4xx a česká věta (ne výpis příkazu nebo chyba 500)."""
    e = str(r[1].get("error", ""))
    ok(part, what, 400 <= r[0] < 500 and e and not re.search(r"Traceback|cannot|invalid|Error|není JSON", e) and word in e, r)


def mkds(w, name, **kw):
    r = w.post("/api/datasets", {"parent": POOL, "name": name, "compression": "lz4", **kw})
    assert r[0] == 200, f"složka {name}: {r}"
    return f"{POOL}/{name}"


def share(name, ds, users, **kw):
    return {"name": name, "dataset": ds, "smb": True, "nfs": False, "access": {"mode": "custom", "users": users}, **kw}


def t_ucty(w, P="účty"):
    ds = mkds(w, "zktUcty")
    for n, pw, what in (("Ž!", UPW, "neplatné jméno"), ("root", UPW, "vyhrazené jméno"), ("zkta", "abc", "krátké heslo")):
        refused(P, f"nový uživatel: {what} odmítnuto", w.post("/api/users", {"name": n, "password": pw}))
    for u in ("zkta", "zktb"):
        ok(P, f"nový uživatel {u}", w.post("/api/users", {"name": u, "password": UPW, "groups": [], "quotas": {}, "access": {}})[0] == 200)
    refused(P, "stejný uživatel podruhé odmítnut", w.post("/api/users", {"name": "zkta", "password": UPW}))
    ok(P, "sdílení jen pro jednoho", w.post("/api/shares", share("zktUcty", ds, {"zkta": "rw"}))[0] == 200)
    refused(P, "sdílení se stejným názvem (jiná velikost písmen) odmítnuto", w.post("/api/shares", share("ZKTucty", ds, {"zkta": "rw"})))
    tmpfile("r5.bin", os.urandom(5_000_000))
    ok(P, "SMB: zápis s přístupem", "putting file" in smb("zktUcty", "zkta", 'put r5.bin "Příliš žluťoučký #1.bin"'))
    ok(P, "SMB: bez přístupu odmítnut", "ACCESS_DENIED" in smb("zktUcty", "zktb", "ls"))
    ok(P, "skupina", w.post("/api/groups", {"name": "zkt Rodina", "members": ["zktb"]})[0] == 200)
    b = share("zktUcty", ds, {"zkta": "rw"}, orig="zktUcty")
    b["access"]["groups"] = {"zkt Rodina": "ro"}
    ok(P, "skupině jen čtení", w.post("/api/shares", b)[0] == 200)
    ok(P, "SMB: člen skupiny čte", "žluťoučký" in smb("zktUcty", "zktb", "ls"))
    ok(P, "SMB: člen skupiny nezapíše", "ACCESS_DENIED" in smb("zktUcty", "zktb", "put r5.bin x.bin"))
    ok(P, "kvóta 10M", w.post("/api/users/zkta/quota", {"quotas": {ds: "10M"}})[0] == 200)
    smb("zktUcty", "zkta", "put r5.bin b.bin; put r5.bin c.bin")
    time.sleep(8)                                   # ZFS započítá zapsaná data do kvóty až po uložení na disk
    r = smb("zktUcty", "zkta", "put r5.bin d.bin")
    ok(P, "kvóta zápis zastaví", "DISK_FULL" in r, r)
    ok(P, "zákaz účtu", w.post("/api/users/zkta/enable", {"enabled": False})[0] == 200)
    ok(P, "SMB: zakázaný účet se nepřipojí", "DISABLED" in smb("zktUcty", "zkta", "ls"))
    w.post("/api/users/zkta/enable", {"enabled": True})
    ok(P, "SMB: po povolení zase ano", "blocks available" in smb("zktUcty", "zkta", "ls"))
    for u in ("zkta", "zktb"):
        ok(P, f"smazání uživatele {u}", w.dele("/api/users", {"name": u})[0] == 200)
    ok(P, "SMB: smazaný se nepřipojí", re.search("LOGON_FAILURE|ACCESS_DENIED", smb("zktUcty", "zkta", "ls")))


def t_slozky(w, P="šifrování a odkazy"):
    refused(P, "krátké heslo složky odmítnuto", w.post("/api/datasets", {"parent": POOL, "name": "zktX", "encrypt": True, "password": "abc"}))
    refused(P, "název s diakritikou odmítnut", w.post("/api/datasets", {"parent": POOL, "name": "zkt složka"}))
    ds = mkds(w, "zktTajna", encrypt=True, password="první heslo 1")
    refused(P, "existující název odmítnut", w.post("/api/datasets", {"parent": POOL, "name": "zktTajna"}))
    refused(P, "nesmyslné číslo u odkazu odmítnuto", w.post("/api/links", {"kind": "down", "path": ds, "days": "abc"}))
    refused(P, "odkaz mimo pool odmítnut", w.post("/api/links", {"kind": "down", "path": "../../etc"}))
    mk = lambda **b: w.post("/api/links", {"path": ds, "days": 1, **b})[1].get("id", "chybi")
    down, up, pwd = mk(kind="down", name="zkt <b>x</b>"), mk(kind="up", name="zkt schránka", max_total_gb=1), mk(kind="down", name="zkt heslo", pw="žába 1")
    g = Web(login=False)
    put = lambda n, d: g.raw("PUT", f"/s/{up}/up?name={quote(n)}", d, {"X-Holbox": "1"})
    ok(P, "schránka přijme soubor", put('dopis "ř" #1.txt', b"ahoj")[0] == 200)
    ok(P, "schránka odmítne skrytý soubor", put(".htaccess", b"x")[0] == 400)
    c, d = g.raw("GET", f"/s/{down}")
    ok(P, "odkaz ukáže soubor a ošetří název", c == 200 and "dopis" in d.decode() and "<b>x</b>" not in d.decode())
    c, d = g.raw("GET", f"/s/{down}/dl?p=" + quote('dopis "ř" #1.txt'))
    ok(P, "stažení přes odkaz", c == 200 and d == b"ahoj", c)
    ok(P, "odkazem se nedá vyjít ze složky", g.raw("GET", f"/s/{down}/dl?p=" + quote("../../etc/passwd"))[0] in (400, 404, 410))
    f = {"Content-Type": "application/x-www-form-urlencoded"}
    ok(P, "odkaz s heslem obsah neprozradí", b"dopis" not in g.raw("GET", f"/s/{pwd}")[1])
    ok(P, "špatné heslo odkazu", g.raw("POST", f"/s/{pwd}/heslo", urlencode({"pw": "x"}), f)[0] != 303)
    ok(P, "správné heslo odkazu", g.raw("POST", f"/s/{pwd}/heslo", urlencode({"pw": "žába 1"}), f)[0] == 303)
    ok(P, "zamknutí", w.post("/api/datasets/lock", {"name": ds})[0] == 200)
    c, d = g.raw("GET", f"/s/{down}")
    ok(P, "zamčená složka: odkaz řekne „nedostupné“", c == 503 and "nejsou dostupn" in d.decode() or "not available" in d.decode(), c)
    ok(P, "zamčená složka: schránka nic nepřijme", put("ztracený.txt", b"x")[0] == 503)
    ln = {x["id"]: x for x in w.get("/api/links")[1]["links"]}
    ok(P, "ve správě stav „zamčená“", ln[down].get("locked") and ln[down].get("exists"), ln.get(down))
    ok(P, "prohlížeč souborů: zamčená", w.get("/api/files?path=" + quote(ds))[1].get("locked") is True)
    refused(P, "nová složka v zamčené odmítnuta", w.post("/api/files/mkdir", {"path": ds, "name": "x"}))
    refused(P, "špatné heslo k odemčení", w.post("/api/datasets/unlock", {"name": ds, "password": "spatne heslo"}))
    ok(P, "odemčení", w.post("/api/datasets/unlock", {"name": ds, "password": "první heslo 1"})[0] == 200)
    ok(P, "změna hesla", w.post("/api/datasets/password", {"name": ds, "old": "první heslo 1", "new": "druhé heslo 2"})[0] == 200)
    w.post("/api/datasets/lock", {"name": ds})
    refused(P, "staré heslo už neplatí", w.post("/api/datasets/unlock", {"name": ds, "password": "první heslo 1"}))
    ok(P, "nové heslo platí", w.post("/api/datasets/unlock", {"name": ds, "password": "druhé heslo 2"})[0] == 200)
    names = [x["name"] for x in w.get("/api/files?path=" + quote(ds))[1]["items"]]
    ok(P, "obsah po odemčení úplný a bez ztraceného", 'dopis "ř" #1.txt' in names and "ztracený.txt" not in names, names)
    ok(P, "vypnutý odkaz neplatí", w.post(f"/api/links/{down}", {"enabled": False})[0] == 200 and g.raw("GET", f"/s/{down}")[0] == 410)
    for i in (down, up, pwd):
        w.dele(f"/api/links/{i}")
    ok(P, "zrušený odkaz neplatí", g.raw("GET", f"/s/{up}")[0] == 404)


def t_soubory(w, P="soubory, koš, snapshoty"):
    ds = mkds(w, "zktSoubory")
    w.post("/api/users", {"name": "zktc", "password": UPW})
    ok(P, "sdílení s košem", w.post("/api/shares", share("zktSoubory", ds, {"zktc": "rw"}, trash=True))[0] == 200)
    tmpfile("v1", b"verze1")
    tmpfile("v2", b"verze2")
    smb("zktSoubory", "zktc", 'mkdir pod; put v1 "dopis č. 1.txt"; put v1 pod/x.txt')
    ok(P, "snapshot", w.post("/api/snapshots", {"dataset": ds})[0] == 200)
    sn = [x["name"] for x in w.get("/api/snapshots")[1]["snapshots"] if x["dataset"] == ds]
    smb("zktSoubory", "zktc", 'del "dopis č. 1.txt"; deltree pod; put v2 "dopis č. 1.txt"')
    tr = lambda: [i for i in w.get("/api/trash")[1]["items"] if i["share"] == "zktSoubory"]
    it = wait(lambda: len(tr()) >= 2 and tr(), 15)
    ok(P, "smazané přes síť je v koši", it and {i["path"] for i in it} >= {"dopis č. 1.txt", "pod/x.txt"}, it)
    ok(P, "obnova z koše", w.post("/api/trash/items", {"action": "restore", "items": [{k: i[k] for k in ("share", "user", "path")} for i in it or []]})[0] == 200)
    ls = lambda p="": {x["name"] for x in w.get("/api/files?path=" + quote(ds + p))[1].get("items", [])}
    ok(P, "obnova nic nepřepsala (kopie vedle)", len([n for n in ls() if n.startswith("dopis")]) == 2 and "x.txt" in ls("/pod"), ls())
    ok(P, "stažení souboru ze správy", w.raw("GET", "/api/files/raw?path=" + quote(ds + "/dopis č. 1.txt"))[1] == b"verze2")
    c, d = w.raw("GET", "/api/files/zip?path=" + quote(ds))
    ok(P, "stažení složky jako ZIP", c == 200 and d[:2] == b"PK", c)
    refused(P, "cesta mimo pool odmítnuta", w.get("/api/files?path=" + quote(POOL + "/../../etc")))
    ok(P, "obnova souboru ze snapshotu", sn and w.post("/api/snapshots/restore", {"name": sn[0], "path": "pod/x.txt"})[0] == 200)
    ok(P, "nová složka", w.post("/api/files/mkdir", {"path": ds, "name": "Cíl á"})[0] == 200)
    ok(P, "přejmenování", w.post("/api/files/rename", {"path": ds, "name": "Cíl á", "new": "Cíl"})[0] == 200)

    def op(**b):
        c, r = w.post("/api/files/op", b)
        if c != 200:
            return r
        j = wait(lambda: next((j for j in w.get("/api/files/jobs")[1]["jobs"] if j["id"] == r["id"] and j["state"] not in ("scanning", "running", "queued", "new")), None), 25)
        w.post("/api/files/jobs/clear", {"id": r["id"]})
        return (j or {}).get("state", "nedoběhlo")
    ok(P, "kopie", op(op="copy", src=ds, dst=ds + "/Cíl", items=["pod", "dopis č. 1.txt"]) == "done" and ls("/Cíl") >= {"pod", "dopis č. 1.txt"}, ls("/Cíl"))
    ok(P, "přesun", op(op="move", src=ds + "/Cíl", dst=ds + "/pod", items=["dopis č. 1.txt"]) == "done" and "dopis č. 1.txt" in ls("/pod") - ls("/Cíl"))
    ok(P, "smazání natrvalo", op(op="delete", src=ds, items=["Cíl"], permanent=True) == "done" and "Cíl" not in ls())
    ok(P, "vrácení složky ze snapshotu", sn and w.post("/api/snapshots/rollback", {"name": sn[0]})[0] == 200
       and w.raw("GET", "/api/files/raw?path=" + quote(ds + "/dopis č. 1.txt"))[1] == b"verze1")
    # soubor s datem před rokem 1980 a název v jiném kódování (starý FTP program): dřív shodily ZIP i stránku odkazu
    ssh(f"python3 - <<'E'\nimport os, shutil\nd = b'/{ds}/divne'\nos.makedirs(d + b'/slo\\x9eka')\n"
        "for n in (b'stary.txt', b'\\x9elu\\x9d.txt', b'slo\\x9eka/a.txt'):\n    open(d + b'/' + n, 'wb').write(b'0123456789')\n"
        "os.utime(d + b'/stary.txt', (0, 0))\nfor r, _, f in os.walk(d):\n    [shutil.chown(x, 'nas', 'nas') for x in [r] + [os.path.join(r, y) for y in f]]\nE")
    good = lambda d: sorted(zipfile.ZipFile(io.BytesIO(d)).namelist()) == ["divne/složka/a.txt", "divne/stary.txt", "divne/žluť.txt"]

    def zok(c, d):
        try:
            return c == 200 and good(d)
        except zipfile.BadZipFile:
            return False
    ok(P, "ZIP se starým datem a cizím kódováním názvu", zok(*w.raw("GET", "/api/files/zip?path=" + quote(ds + "/divne"))))
    ok(P, "stažení souboru s cizím kódováním názvu", w.raw("GET", "/api/files/raw?download=1&path=" + quote(ds + "/divne/") + "%9Elu%9D.txt") == (200, b"0123456789")
       and w.raw("GET", "/api/files/raw?path=" + quote(ds + "/divne/") + "%9Elu%9D.txt") == (200, b"0123456789"))
    ok(P, "přejmenování souboru s cizím kódováním názvu", w.post("/api/files/rename", {"path": ds + "/divne/slo\udc9eka", "name": "a.txt", "new": "b.txt"})[0] == 200
       and w.post("/api/files/rename", {"path": ds + "/divne/slo\udc9eka", "name": "b.txt", "new": "a.txt"})[0] == 200)
    c, d = w.raw("GET", "/api/audit.csv")
    ok(P, "export protokolu činnosti s cizím kódováním názvu", c == 200 and "složka" in d.decode(), c)
    c, r = w.post("/api/links", {"kind": "down", "path": ds + "/divne", "name": "zkt divne", "days": 1, "max_dl": 1})
    L = "/s/" + str(r.get("id"))
    v = Web(login=False)
    c, d = v.raw("GET", L)
    ok(P, "odkaz: stránka složky s cizím kódováním názvu", c == 200 and "žluť.txt" in d.decode() and "%9Elu%9D.txt" in d.decode(), c)
    ok(P, "odkaz: nesmyslná cookie nespadne", v.raw("GET", L, head={"Cookie": "x=\u00e9"})[0] == 200)
    c, _ = v.raw("GET", L + "/dl?p=stary.txt")
    ok(P, "odkaz na 1 stažení: přerušené jde dokončit, nové ne", c == 200 and v.raw("GET", L + "/dl?p=stary.txt", head={"Range": "bytes=4-"}) == (206, b"456789")
       and v.raw("GET", L + "/dl?p=stary.txt")[0] == 410
       and v.raw("GET", L + "/dl?p=stary.txt", head={"Range": "bytes=4-", "If-Range": '"jina"'})[0] == 410)
    w.dele("/api/links/" + str(r.get("id")))
    c, r = w.post("/api/links", {"kind": "down", "path": ds + "/divne", "name": "zkt divne", "days": 1})
    L = "/s/" + str(r.get("id"))
    ok(P, "odkaz: ZIP se starým datem a cizím kódováním názvu", zok(*v.raw("GET", L + "/zip")))
    w.dele("/api/links/" + str(r.get("id")))
    refused(P, "smazání sdílené složky bez zrušení sdílení odmítnuto", w.dele("/api/datasets", {"name": ds, "confirm": "zktSoubory"}))
    refused(P, "smazání bez opsání názvu odmítnuto", w.dele("/api/datasets", {"name": ds, "confirm": "x", "drop_shares": True}))


def t_sit(w, P="FTP, iSCSI, síť, plán"):
    ds = mkds(w, "zktFtp")
    w.post("/api/users", {"name": "zktd", "password": UPW})
    w.post("/api/shares", share("zktFtp", ds, {"zktd": "rw"}))
    refused(P, "SFTP na obsazeném portu odmítnuto", w.post("/api/ftp", {"ftp": False, "sftp": True, "sftp_port": 3260 if w.get("/api/iscsi")[1].get("disks") else 8443}))
    ok(P, "zapnutí FTP a SFTP", w.post("/api/ftp", {"ftp": True, "plain": False, "sftp": True, "sftp_port": 2299})[0] == 200)
    f = os.path.join(TMP, tmpfile("ftp.txt", b"pres ftp"))
    r = wait(lambda: (lambda x: x if x[0] == 0 else None)(curl(f"sftp://{IP}:2299/zktFtp/s.txt", "zktd", "-T", f)), 12, 1) or curl(f"sftp://{IP}:2299/zktFtp/", "zktd")
    ok(P, "SFTP: nahrání", r[0] == 0, r)
    r = curl(f"ftp://{IP}/zktFtp/f.txt", "zktd", "--ssl-reqd", "-T", f)
    ok(P, "FTPS: nahrání", r[0] == 0, r)
    ok(P, "FTP bez šifrování odmítnuto", curl(f"ftp://{IP}/zktFtp/", "zktd")[0] != 0)
    ok(P, "FTPS: vypíše jen svá sdílení", (lambda x: x[0] == 0 and "zktFtp" in x[1] and "zktSoubory" not in x[1] and "zktUcty" not in x[1])(curl(f"ftp://{IP}/", "zktd", "--ssl-reqd", "-l")))
    n = {x["name"] for x in w.get("/api/files?path=" + quote(ds))[1]["items"]}
    # souběžné testy mažou uživatele a sdílení → FTP se na vteřinu restartuje (odpojí ztracená práva): co má projít, zkusit znovu
    again = lambda fn: bool(wait(fn, 20, 1))
    no550 = lambda x: x[0] != 0 and "550" in x[1]           # odmítl to server (ne výpadek spojení)
    # anonymní FTP: výchozí vypnuto, tři úrovně, jen povolená složka
    A = f"ftp://{IP}/"
    an = lambda *a: curl(A, "anonymous", "--ssl-reqd", *a) if not a or a[0].startswith("-") else curl(A + a[0], "anonymous", "--ssl-reqd", *a[1:])
    ok(P, "anonymní FTP: výchozí vypnuto", an("-l")[0] != 0)
    def level(m):
        w.post("/api/shares", dict(share("zktFtp", ds, {"zktd": "rw"}), orig="zktFtp", ftp_anon=m))
        return wait(lambda: (lambda x: (x[0] == 0 and x[1].split() == ["zktFtp"]) if m else x[0] != 0)(an("-l")), 15, 1)
    ok(P, "anonymní FTP: po zapnutí jen povolená složka", level("ro"))
    ok(P, "anonymní FTP: stažení", (lambda x: x[0] == 0 and "pres ftp" in x[1])(an("zktFtp/f.txt")))
    ok(P, "anonymní FTP jen stahovat: nahrání odmítnuto", again(lambda: no550(an("zktFtp/a.txt", "-T", f))))
    level("add")
    ok(P, "anonymní FTP přidávat: nahrání", again(lambda: an("zktFtp/a%d.txt" % time.time(), "-T", f)[0] == 0))
    ok(P, "anonymní FTP přidávat: přepsání, smazání a přejmenování odmítnuto", again(lambda: no550(an("zktFtp/f.txt", "-T", f))) and again(lambda: no550(an("-Q", "DELE /zktFtp/f.txt")))
       and again(lambda: no550(an("-Q", "RNFR /zktFtp/f.txt", "-Q", "RNTO /zktFtp/g.txt"))))
    level("rw")
    ok(P, "anonymní FTP vše: přepsání", again(lambda: an("zktFtp/f.txt", "-T", f)[0] == 0))
    ok(P, "anonymní FTP vše: smazání", again(lambda: an("zktFtp/b.txt", "-T", f)[0] == 0 and an("-l", "-Q", "DELE /zktFtp/b.txt")[0] == 0))
    ok(P, "anonymní FTP: přes SFTP nejde", again(lambda: curl(f"sftp://{IP}:2299/", "anonymous")[0] == 67))
    ok(P, "anonymní FTP: běžný uživatel beze změny", again(lambda: curl(f"ftp://{IP}/zktFtp/f.txt", "zktd", "--ssl-reqd")[0] == 0))
    ok(P, "anonymní FTP: vypnutí", level(""))
    ok(P, "soubory z FTP a SFTP jsou ve složce", n >= {"s.txt", "f.txt"}, n)
    refused(P, "iSCSI: špatný název", w.post("/api/iscsi", {"name": "Žk t", "pool": POOL, "size_gb": 1}))
    refused(P, "iSCSI: nesmyslná velikost", w.post("/api/iscsi", {"name": "zkt", "pool": POOL, "size_gb": "abc", "pc": "zkt-pc"}))
    ok(P, "iSCSI: nový disk", w.post("/api/iscsi", {"name": "zkt", "pool": POOL, "size_gb": 1, "pc": "zkt-pc"})[0] == 200)
    ok(P, "iSCSI: zvětšení", w.post("/api/iscsi/zkt", {"size_gb": 2})[0] == 200)
    refused(P, "iSCSI: zmenšení odmítnuto", w.post("/api/iscsi/zkt", {"size_gb": 1}))
    refused(P, "iSCSI: zapnutý disk nejde smazat", w.dele("/api/iscsi/zkt", {"confirm": "zkt"}))
    ok(P, "iSCSI: vypnutí a smazání", w.post("/api/iscsi/zkt", {"enabled": False})[0] == 200 and w.dele("/api/iscsi/zkt", {"confirm": "zkt"})[0] == 200)
    host = w.get("/api/net")[1].get("hostname")
    for a, gw in (("127.0.0.5/24", "127.0.0.1"), ("224.0.0.5/24", "224.0.0.1"), ("999.1.1.1/24", "1.1.1.1"), ("192.168.1.0/24", "192.168.1.1"), ("192.168.1.5/24", "10.0.0.1")):
        refused(P, f"síť: {a} přes {gw} odmítnuta", w.post("/api/net", {"hostname": host, "mode": "static", "address": a, "gateway": gw}))
    D = list(range(7))
    r_ = lambda off, on, do=D, dn=D: {"enabled": True, "rules": [{"act": "off", "time": off, "days": do}, {"act": "on", "time": on, "days": dn}]}
    refused(P, "plán: vypnutí i zapnutí ve stejný čas odmítnuto", w.post("/api/powerplan", r_("03:00", "03:00")))
    refused(P, "plán: 7 minut přes půlnoc a konec týdne odmítnuto", w.post("/api/powerplan", r_("23:55", "00:02", [6], [0])))
    refused(P, "plán bez dnů odmítnut", w.post("/api/powerplan", r_("23:00", "07:00", [])))
    ok(P, "plán vypnuto, uložení", w.post("/api/powerplan", {"enabled": False, "rules": []})[0] == 200)


def t_zaloha(w, P="zálohy"):
    if not POOL2:
        return ok(P, "přeskočeno (jen jeden pool)", True)
    ds = mkds(w, "zktZdroj")
    w.post("/api/files/mkdir", {"path": ds, "name": "Důležité"})
    refused(P, "záloha do stejného poolu odmítnuta", w.post("/api/backup", {"name": "zkt", "source": ds, "type": "local", "target_pool": POOL}))
    r = w.post("/api/backup", {"name": "zkt záloha", "source": ds, "type": "local", "target_pool": POOL2, "target_dataset": f"{POOL2}/zktZaloha", "schedule": {"kind": "manual"}, "keep": 3})
    job = lambda: next((j for j in w.get("/api/backup")[1]["jobs"] if j["name"] == "zkt záloha"), None)
    if not ok(P, "nová úloha", r[0] == 200 and job(), r):
        return
    jid = job()["id"]
    ok(P, "spuštění", w.post(f"/api/backup/{jid}/run")[0] == 200)
    j = wait(lambda: (lambda x: x if x and not x["running"] and x["state"].get("result") else None)(job()), 45, 1) or job()
    ok(P, "záloha doběhla", j["state"].get("result") == "ok", j["state"])
    n = {x["name"] for x in w.get("/api/files?path=" + quote(f"{POOL2}/zktZaloha"))[1].get("items", [])}
    ok(P, "data jsou v cíli", "Důležité" in n, n)
    refused(P, "do zálohy se nezapisuje", w.post("/api/files/mkdir", {"path": f"{POOL2}/zktZaloha", "name": "x"}))
    refused(P, "zálohovanou složku nejde smazat", w.dele("/api/datasets", {"name": ds, "confirm": "zktZdroj"}))
    ok(P, "smazání úlohy", w.dele("/api/backup", {"id": jid})[0] == 200)


def t_nastaveni(w, P="záloha nastavení"):
    # rychlost až po souběžných částech: pět správců ukládajících naráz (tehdy i 10 s) doma nenastane
    ts = []
    for _ in range(4):
        t = time.time()
        c, _x = w.get("/api/overview")
        ts.append(time.time() - t if c == 200 else 99)
    ok("rychlost", "Přehled: poprvé do 8 s, potom do 2 s", ts[0] < 8 and sorted(ts[1:])[1] < 2, [round(x, 1) for x in ts])
    refused(P, "bez hesla se nestáhne", w.post("/api/settings/backup", {"password": "x"}))
    ds = mkds(w, "zktNast")
    ok(P, "sdílení se všemi volbami", w.post("/api/shares", dict(share("zktNast", ds, {"nas": "ro"}), nfs=True, nfs_clients="192.168.77.0/24", dlna=True, trash=True, audit=True, comment="zkt pozn"))[0] == 200)
    before = json.loads(ssh("cat /etc/mininas/shares.json"))
    # oprávnění z domény: NAS v doméně být nemusí, záloha ho přesto musí unést (vloží se do stažené zálohy)
    c, d = w.raw("POST", "/api/settings/backup", {"password": PW})
    ok(P, "stažení zálohy", c == 200 and d[:2] == b"\x1f\x8b", c)
    src, buf = tarfile.open(fileobj=io.BytesIO(d)), io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as out:
        for m in src.getmembers():
            x = src.extractfile(m).read()
            if m.name.endswith("shares.json"):
                s = json.loads(x)
                next(y for y in s if y["name"] == "zktNast")["access"]["ad"] = {"@ZKT\\Domain Users": "ro"}
                x = json.dumps(s).encode()
            m.size = len(x)
            out.addfile(m, io.BytesIO(x))
    d = buf.getvalue()
    refused(P, "poškozená záloha odmítnuta", w.form("/api/settings/restore", {"dry": "1"}, d[:len(d) // 2]))
    refused(P, "cizí soubor odmítnut", w.form("/api/settings/restore", {"dry": "1"}, b"ahoj"))
    r = w.form("/api/settings/restore", {"dry": "1"}, d)
    ok(P, "náhled zálohy", r[0] == 200 and r[1]["available"]["shares"], r)
    w.dele("/api/shares", {"name": "zktNast"})
    refused(P, "obnova se špatným heslem odmítnuta", w.form("/api/settings/restore", {"parts": "shares", "password": "x"}, d))
    ok(P, "obnova sdílení", w.form("/api/settings/restore", {"parts": "shares,snapshots", "password": PW}, d)[0] == 200)
    after = {s["name"]: s for s in json.loads(ssh("cat /etc/mininas/shares.json"))}
    ad = (after.get("zktNast", {}).get("access") or {}).pop("ad", None)
    ok(P, "oprávnění z domény přežilo obnovu", ad == {"@ZKT\\Domain Users": "ro"}, ad)
    dif = [(s["name"], k, s[k], after.get(s["name"], {}).get(k)) for s in before for k in s
           if k not in ("path", "access") and s[k] != after.get(s["name"], {}).get(k)]
    dif += [(s["name"], "access", s["access"], after.get(s["name"], {}).get("access")) for s in before
            if s.get("access") and any((s["access"].get(k) or {}) != ((after.get(s["name"], {}).get("access") or {}).get(k) or {}) for k in ("users", "groups"))]
    ok(P, "sdílení jsou po obnově stejná jako předtím", not dif, dif)


def totp(sec, step):
    h = hmac.new(base64.b32decode(sec.replace(" ", "")), struct.pack(">Q", step), hashlib.sha1).digest()
    o = h[-1] & 15
    return "%06d" % ((struct.unpack(">I", h[o:o + 4])[0] & 0x7FFFFFFF) % 1000000)


def t_prihlaseni(w, P="přihlášení a 2FA"):
    g = Web(login=False)
    ok(P, "bez přihlášení se nic nevydá", g.get("/api/users")[0] == 401 and g.get("/api/shares")[0] == 401)
    ok(P, "zápis bez vlastní hlavičky odmítnut", w.raw("POST", "/api/lang", b"{}", {"X-MiniNAS": "0", "Content-Type": "application/json"})[0] in (400, 403))
    ok(P, "špatné heslo", g.post("/api/login", {"user": ADMIN, "password": "x"})[0] == 401)
    with cf.ThreadPoolExecutor(3) as ex:               # Přehled se načítá pomaleji než příprava 2FA → jeho odpověď dorazí poslední
        bg = [ex.submit(w.get, p) for p in ("/api/overview", "/api/storage")]
        time.sleep(.05)
        sec = w.post("/api/2fa/setup")[1]["secret"]
        [b.result() for b in bg]
    refused(P, "2FA: špatný kód", w.post("/api/2fa/enable", {"code": "000000", "password": PW}))
    st = int(time.time() // 30)
    c, r = w.post("/api/2fa/enable", {"code": totp(sec, st), "password": PW})
    if not ok(P, "2FA: zapnutí se správným kódem", c == 200 and len(r.get("recovery", [])) == 10, (c, r)):
        return
    try:
        c, x = g.post("/api/login", {"user": ADMIN, "password": PW})
        ok(P, "2FA: samotné heslo nestačí", x.get("need_2fa") and g.get("/api/users")[0] == 401)
        ok(P, "2FA: jednou použitý kód podruhé neplatí", g.post("/api/login/2fa", {"code": totp(sec, st)})[0] == 401)
        ok(P, "2FA: další kód platí", g.post("/api/login/2fa", {"code": totp(sec, st + 1)})[0] == 200 and g.get("/api/users")[0] == 200)
        h = Web(login=False)
        h.post("/api/login", {"user": ADMIN, "password": PW})
        ok(P, "2FA: záchranný kód platí", h.post("/api/login/2fa", {"code": r["recovery"][0].upper()})[0] == 200)
        h = Web(login=False)
        h.post("/api/login", {"user": ADMIN, "password": PW})
        ok(P, "2FA: záchranný kód jen jednou", h.post("/api/login/2fa", {"code": r["recovery"][0]})[0] == 401)
    finally:
        ok(P, "2FA: vypnutí", w.post("/api/2fa/disable", {"password": PW})[0] == 200)
    ok(P, "ostatní přihlášení po změně skončila", g.get("/api/users")[0] == 401 and w.get("/api/users")[0] == 200)
    new = PW + "x"
    refused(P, "změna hesla: krátké odmítnuto", w.post("/api/settings/admin-password", {"old": PW, "new": "abc"}))
    ok(P, "změna hesla a zpět", w.post("/api/settings/admin-password", {"old": PW, "new": new})[0] == 200
       and w.post("/api/settings/admin-password", {"old": new, "new": PW})[0] == 200 and w.get("/api/users")[0] == 200)
    ok(P, "odhlášení", w.post("/api/logout")[0] == 200 and w.get("/api/users")[0] == 401)


def clean(w):
    """Smaže jen zkušební věci (zkt…) přes správu."""
    bad = []

    def d(path, body=None):
        c, r = w.dele(path, body)
        if c not in (200, 404):
            bad.append((path, body, r))
    for j in w.get("/api/backup")[1].get("jobs", []):
        if j["name"].startswith("zkt"):
            d("/api/backup", {"id": j["id"]})
    for x in w.get("/api/links")[1].get("links", []):
        if x["name"].startswith("zkt"):
            d("/api/links/" + x["id"])
    if any(x["name"] == "zkt" for x in w.get("/api/iscsi")[1].get("disks", [])):
        w.post("/api/iscsi/zkt", {"enabled": False})
        d("/api/iscsi/zkt", {"confirm": "zkt"})
    for x in w.get("/api/users")[1]["users"]:
        if re.fullmatch(r"zkt[a-z]", x["name"]):
            d("/api/users", {"name": x["name"]})
    for x in w.get("/api/users")[1]["groups"]:
        if x["name"].startswith("zkt"):
            d("/api/groups", {"name": x["name"]})
    for x in w.get("/api/datasets")[1]:
        n = x["name"].split("/")
        if len(n) == 2 and n[1].startswith("zkt"):
            d("/api/datasets", {"name": x["name"], "confirm": n[1], "drop_shares": True})
    return bad


SNAP = r'''
import json,glob,os
o={}
for f in sorted(glob.glob("/etc/mininas/*.json")):
    d=json.load(open(f))
    if f.endswith("/config.json"):
        for k in ("sess_gen","admin_hash","disk_seen"): d.pop(k,None)
        s=os.stat(f); d["_prava"]=[oct(s.st_mode),s.st_uid]
    if f.endswith("/shares.json"):
        for s in d: s.pop("path",None); (s.get("access") or {}).get("ad") or (s.get("access") or {}).pop("ad",None); s["dlna"]=bool(s.get("dlna"))
    o[os.path.basename(f)]=d
print(json.dumps(o))'''


def main():
    global ADMIN, POOL, POOL2
    if not HOST:
        sys.exit("chybí ARCHA_TEST_HOST")
    parts = {"ucty": t_ucty, "slozky": t_slozky, "soubory": t_soubory, "sit": t_sit, "zaloha": t_zaloha}
    last = {"nastaveni": t_nastaveni, "prihlaseni": t_prihlaseni}
    want = [a for a in sys.argv[1:] if not a.startswith("-")] or list(parts) + list(last)
    if any(x not in parts and x not in last for x in want):
        sys.exit(__doc__)
    conf0 = json.loads(ssh("cat /etc/mininas/config.json"))
    ADMIN = conf0.get("admin_user", "admin")
    if conf0.get("totp"):
        sys.exit("na testovacím NASu je zapnuté 2FA – nejdřív ho vypni")
    snap0 = json.loads(ssh("python3 -", SNAP))
    log0 = ssh("date '+%Y-%m-%d %H:%M:%S'").strip()
    t0 = time.time()
    # změna otisku hesla: zápisem do souboru (ne přejmenováním), vlastník a práva zůstanou
    SET = "import json,sys\np='/etc/mininas/config.json';c=json.load(open(p));c['admin_hash']=%r\nif %r:c.pop('totp',None)\nt=json.dumps(c,indent=2,ensure_ascii=False);open(p,'w').write(t)"
    h = ssh("python3 -", f"from werkzeug.security import generate_password_hash as g;print(g({PW!r}))").strip()
    ssh("python3 -", SET % (h, False))
    try:
        w = Web()
        ps = [p["name"] for p in w.get("/api/storage")[1].get("pools", []) if p.get("health") == "ONLINE"]
        POOL, POOL2 = ps[0], (ps + [None])[1]
        left = clean(w)
        if "--uklid" in sys.argv:
            print("uklizeno" if not left else left)
            return
        ftp0 = {k: conf0.get(k) for k in ("ftp_enabled", "ftp_plain", "sftp_enabled", "sftp_port")}
        plan0 = w.get("/api/powerplan")[1]

        def run_part(k, fn):
            try:
                fn(Web() if k in parts else w)
            except Exception as e:
                ok(k, "část doběhla", False, f"{type(e).__name__}: {e}")
        try:
            with cf.ThreadPoolExecutor(5) as ex:
                list(ex.map(lambda k: run_part(k, parts[k]), [k for k in want if k in parts]))
            if "nastaveni" in want:
                run_part("nastaveni", last["nastaveni"])
        finally:
            left = clean(w)
            if "sit" in want:
                w.post("/api/ftp", {"ftp": bool(ftp0["ftp_enabled"]), "plain": bool(ftp0["ftp_plain"]), "sftp": bool(ftp0["sftp_enabled"]), "sftp_port": ftp0["sftp_port"] or 2222})
                w.post("/api/powerplan", {"enabled": bool(plan0.get("enabled")), "rules": plan0.get("rules") or []})
        ok("úklid", "zkušební věci smazány", not left, left)
        if "prihlaseni" in want:
            run_part("prihlaseni", last["prihlaseni"])
    finally:
        ssh("python3 -", SET % (conf0["admin_hash"], True))
    snap1 = json.loads(ssh("python3 -", SNAP))
    for s in (snap0, snap1):
        s["config.json"].setdefault("sftp_port", 2222)
        for k in ("ftp_enabled", "ftp_plain", "sftp_enabled"):
            s["config.json"][k] = bool(s["config.json"].get(k))
    ok("úklid", "nastavení NASu je stejné jako před testem", snap0 == snap1,
       [(f, k) for f in snap0 for k in (snap0[f] if isinstance(snap0[f], dict) else [""]) if (snap0[f][k] if k else snap0[f]) != (snap1.get(f, {}).get(k) if k else snap1.get(f))])
    log = ssh(f"journalctl -u mininas -u archa-nas-helper -u archa-nas-odkazy --since '{log0}' -o cat --no-pager")
    tb = "\n".join(re.findall(r"^Traceback .*\n(?:[ ].*\n)+(\S.*)", log, re.M))
    tb += ssh("systemctl --failed --no-legend | grep -E 'archa|mininas|smb|nfs-server|nginx' || true")
    ok("úklid", "v záznamech NASu žádná neošetřená chyba", not tb.strip(), tb)
    bad = [r for r in RES if not r[2]]
    print(f"uživatelský test: {len(RES) - len(bad)} z {len(RES)} kontrol prošlo za {time.time() - t0:.0f} s")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    import signal
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))      # přerušený test po sobě taky uklidí a vrátí heslo
    try:
        main()
    finally:
        import shutil
        shutil.rmtree(TMP, ignore_errors=True)
