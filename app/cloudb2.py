#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – záloha do cloudu Backblaze B2 (root: pomocník a backup.py).

Data šifruje a odesílá restic (S3 rozhraní B2); každá další záloha nahraje jen změněné bloky, každá verze je přitom
úplná. Tady je jen to okolo:
  - tajné údaje úlohy /etc/archa-nas/cloud/<id>.json (0600 root): klíč B2 (Key ID + Application Key), bucket,
    adresa S3 a heslo k šifrování – web je zapíše přes pomocníka a zpátky je nikdy nedostane,
  - ověření klíče přes B2 API (b2_authorize_account), adresa S3 a oprávnění klíče,
  - kolik data v bucketu zabírají (b2_list_file_names – součet velikostí souborů zálohy), pro odhad ceny,
  - nalezení existujících záloh Holboxu v bucketu (obnova po požáru / na novém NASu),
  - prostředí pro restic (repozitář, klíče, heslo) – heslo jde resticu souborem, nikdy příkazovou řádkou.
Zkušební režim (/var/lib/archa-nas/test-cloud, jen testovací NAS): klíč „test…“ = místní složka místo B2.
"""
import base64
import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

SECRET_DIR = "/etc/archa-nas/cloud"
CACHE_DIR = "/var/cache/archa-nas/restic"
TEST_FLAG = "/var/lib/archa-nas/test-cloud"
TEST_DIR = "/var/tmp/holbox-cloud-test"
AUTH_URL = "https://api.backblazeb2.com/b2api/v3/b2_authorize_account"
KEYID_RE = re.compile(r"^[0-9a-fA-F]{12,40}\Z")
APPKEY_RE = re.compile(r"^[A-Za-z0-9+/=_-]{20,80}\Z")
BUCKET_RE = re.compile(r"^[A-Za-z0-9-]{6,50}\Z")
PREFIX_RE = re.compile(r"^holbox/[A-Za-z0-9._-]{1,64}(/[A-Za-z0-9._-]{1,64}){0,3}\Z")
NEED_CAPS = {"listFiles", "readFiles", "writeFiles", "deleteFiles"}


def version():
    try:
        return open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "VERSION")).read().strip()
    except OSError:
        return "?"


def ua():
    return f"HolboxNAS/{version()}"          # R2/B2 odmítají výchozí Python-urllib


class B2Error(Exception):
    pass


def test_mode(key_id=""):
    return os.path.exists(TEST_FLAG) and str(key_id).startswith("test")


def _req(url, headers=None, data=None, timeout=30):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"User-Agent": ua(), **(headers or {}), **({"Content-Type": "application/json"} if data is not None else {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read() or b"{}").get("message") or ""
        except ValueError:
            msg = ""
        if e.code in (401, 403):
            raise B2Error("B2 klíč nefunguje – zkontroluj Key ID a Application Key" + (f" ({msg})" if msg else ""))
        raise B2Error(f"B2 odpověděl chybou {e.code}" + (f": {msg}" if msg else ""))
    except (urllib.error.URLError, OSError) as e:
        raise B2Error(f"B2 není dostupné ({getattr(e, 'reason', e)}) – je NAS připojený k internetu?")


def authorize(key_id, app_key):
    """Přihlášení klíčem → {api, token, s3, account, bucket (omezení klíče), caps}."""
    if test_mode(key_id):
        return {"api": "", "token": "", "s3": "test", "account": "test", "bucket": None, "bucket_id": None,
                "caps": sorted(NEED_CAPS | {"listBuckets"}), "test": True}
    if not KEYID_RE.match(str(key_id)) or not APPKEY_RE.match(str(app_key)):
        raise B2Error("Key ID nebo Application Key nemá správný tvar – zkopíruj je z Backblaze znovu")
    basic = base64.b64encode(f"{key_id}:{app_key}".encode()).decode()
    r = _req(AUTH_URL, {"Authorization": "Basic " + basic})
    st = ((r.get("apiInfo") or {}).get("storageApi") or {})
    return {"api": st.get("apiUrl", ""), "token": r.get("authorizationToken", ""), "s3": st.get("s3ApiUrl", ""),
            "account": r.get("accountId", ""), "bucket": st.get("bucketName"), "bucket_id": st.get("bucketId"),
            "caps": st.get("capabilities") or []}


def bucket_id(a, bucket):
    if a.get("test"):
        return "test"
    if a.get("bucket"):
        if a["bucket"] != bucket:
            raise B2Error(f"klíč patří jen k bucketu „{a['bucket']}“ – zadej ten, nebo vytvoř klíč pro „{bucket}“")
        return a["bucket_id"]
    r = _req(a["api"] + "/b2api/v3/b2_list_buckets", {"Authorization": a["token"]}, {"accountId": a["account"], "bucketName": bucket})
    b = [x for x in r.get("buckets", []) if x.get("bucketName") == bucket]
    if not b:
        raise B2Error(f"bucket „{bucket}“ v účtu není – vytvoř ho v Backblaze (Buckets → Create a Bucket, Private)")
    return b[0]["bucketId"]


def check(key_id, app_key, bucket):
    """Ověření před uložením: klíč, bucket a oprávnění. → (auth, bucket_id)"""
    if not BUCKET_RE.match(str(bucket)):
        raise B2Error("název bucketu: 6–50 znaků – jen malá písmena, číslice a pomlčky, bez mezer (např. holbox-zaloha-novak-2026)")
    a = authorize(key_id, app_key)
    miss = NEED_CAPS - set(a.get("caps") or [])
    if miss:
        raise B2Error("klíč nemá oprávnění " + ", ".join(sorted(miss)) + " – vytvoř klíč s přístupem Read and Write")
    return a, bucket_id(a, bucket)


def list_files(a, bid, prefix, names_only=False):
    """Soubory v bucketu s předponou → (počet, velikost) nebo seznam názvů (stránkování po 10 000).
    Velikost počítá všechny verze souborů (b2_list_file_versions) – B2 účtuje i skryté (smazané) verze."""
    if a.get("test"):
        root = os.path.join(TEST_DIR, prefix)
        n, size, names = 0, 0, []
        for d, _ds, fs in os.walk(os.path.join(TEST_DIR)):
            for f in fs:
                p = os.path.join(d, f)
                rel = os.path.relpath(p, TEST_DIR).split("/", 1)[-1]        # bez názvu bucketu
                if not rel.startswith(prefix):
                    continue
                n += 1
                size += os.path.getsize(p)
                names.append(rel)
        return names if names_only else (n, size)
    n, size, names, start = 0, 0, [], None
    while True:
        body = {"bucketId": bid, "prefix": prefix, "maxFileCount": 10000}
        if start:
            body.update(start)
        r = _req(a["api"] + "/b2api/v3/" + ("b2_list_file_names" if names_only else "b2_list_file_versions"),
                 {"Authorization": a["token"]}, body, timeout=60)
        for f in r.get("files", []):
            if f.get("action") == "upload":
                n += 1
            size += int(f.get("contentLength") or 0)
            if names_only:
                names.append(f.get("fileName", ""))
        if names_only:
            start = {"startFileName": r["nextFileName"]} if r.get("nextFileName") else None
        else:
            start = {"startFileName": r["nextFileName"], **({"startFileId": r["nextFileId"]} if r.get("nextFileId") else {})} \
                if r.get("nextFileName") else None
        if not start:
            return names if names_only else (n, size)


def lifecycle(a, bid, bucket):
    """Nejlevnější nastavení bucketu: smazané soubory B2 jinak drží jako skryté verze a účtuje je dál (restic při
    promazání starých záloh soubory maže). Pravidlo „uchovávat jen poslední verzi“ (skryté smazat po 1 dni):
    ok = je · fixed = Holbox ho nastavil sám · missing = chybí a klíč ho nastavit nesmí (návod v okně)."""
    if a.get("test"):
        return "missing" if os.path.exists(TEST_FLAG + "-nolifecycle") else "ok"
    try:
        r = _req(a["api"] + "/b2api/v3/b2_list_buckets", {"Authorization": a["token"]}, {"accountId": a["account"], "bucketId": bid})
    except B2Error:
        return "unknown"
    b = (r.get("buckets") or [{}])[0]
    rules = b.get("lifecycleRules") or []
    good = lambda x: x.get("daysFromHidingToDeleting") is not None and int(x["daysFromHidingToDeleting"]) <= 7 \
        and not x.get("daysFromUploadingToHiding") and "holbox/".startswith(x.get("fileNamePrefix") or "")
    if any(good(x) for x in rules):
        return "ok"
    if "writeBuckets" not in (a.get("caps") or []):
        return "missing"
    new = [x for x in rules if (x.get("fileNamePrefix") or "") != "holbox/"] + \
        [{"fileNamePrefix": "holbox/", "daysFromHidingToDeleting": 1, "daysFromUploadingToHiding": None}]
    try:
        _req(a["api"] + "/b2api/v3/b2_update_bucket", {"Authorization": a["token"]},
             {"accountId": a["account"], "bucketId": bid, "lifecycleRules": new})
    except B2Error:
        return "missing"
    return "fixed"


def find_repos(a, bid):
    """Existující zálohy Holboxu v bucketu: předpony holbox/…, které obsahují repozitář resticu (soubor config)."""
    out = []
    for name in list_files(a, bid, "holbox/", names_only=True):
        if name.endswith("/config") and PREFIX_RE.match(name[:-7]):
            out.append(name[:-7])
    return sorted(set(out))


# ---------------------------------------------------------------- tajné údaje úlohy a restic

def secret_path(jid):
    return os.path.join(SECRET_DIR, f"{jid}.json")


def load_secret(jid):
    try:
        with open(secret_path(jid)) as f:
            s = json.load(f)
        return s if isinstance(s, dict) else None
    except (OSError, ValueError):
        return None


def save_secret(jid, data):
    os.makedirs(SECRET_DIR, mode=0o700, exist_ok=True)
    os.chmod(SECRET_DIR, 0o700)
    tmp = secret_path(jid) + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
    os.replace(tmp, secret_path(jid))


def drop_secret(jid):
    for p in (secret_path(jid), f"/run/archa-nas/cloud-{jid}.pw"):
        try:
            os.remove(p)
        except OSError:
            pass


def repo_of(sec, prefix):
    if test_mode(sec.get("key_id", "")):
        return os.path.join(TEST_DIR, sec["bucket"], prefix)
    s3 = sec.get("s3") or ""
    return f"s3:{s3.rstrip('/')}/{sec['bucket']}/{prefix}"


def env_for(jid, prefix, sec=None):
    """Prostředí resticu: repozitář + klíče + soubor s heslem (/run, 0600, jen pro root)."""
    sec = sec or load_secret(jid)
    if not sec:
        raise B2Error("chybí přístupové údaje k B2 – otevři úlohu a zadej je znovu")
    pw = f"/run/archa-nas/cloud-{jid}.pw"
    os.makedirs("/run/archa-nas", exist_ok=True)
    fd = os.open(pw, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(sec["password"])
    os.makedirs(CACHE_DIR, mode=0o700, exist_ok=True)
    return {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "HOME": "/root", "RESTIC_REPOSITORY": repo_of(sec, prefix),
            "RESTIC_PASSWORD_FILE": pw, "RESTIC_CACHE_DIR": CACHE_DIR, "AWS_ACCESS_KEY_ID": sec["key_id"],
            "AWS_SECRET_ACCESS_KEY": sec["app_key"], "RESTIC_PROGRESS_FPS": "0.2"}


def restic_ok():
    return bool(shutil.which("restic"))


def ensure_restic():
    """restic (a FUSE pro procházení) se doinstaluje, až je potřeba – v instalačním ISO není."""
    need = [p for p in ("restic", "fuse3") if subprocess.run(["dpkg-query", "-W", "-f=${Status}", p], capture_output=True,
                                                            text=True).stdout != "install ok installed"]
    if not need:
        return
    env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
    opts = ["apt-get", "-o", "DPkg::Lock::Timeout=600", "-y", "-q", "--no-install-recommends", "install", *need]
    end = time.time() + 900
    upd = False
    while True:
        p = subprocess.run(opts, capture_output=True, text=True, env=env, timeout=1800)
        err = (p.stderr or p.stdout).strip()
        if p.returncode and ("/lock" in err or "lock-frontend" in err) and time.time() < end:
            time.sleep(10)
            continue
        if p.returncode and not upd:
            upd = True
            subprocess.run(["apt-get", "-o", "DPkg::Lock::Timeout=600", "-q", "update"], capture_output=True, env=env, timeout=900)
            continue
        if p.returncode:
            raise B2Error("restic se nepodařilo nainstalovat: " + err[-300:])
        return


def restic(env, *args, timeout=None, check=True):
    try:
        p = subprocess.run(["restic", *args], capture_output=True, text=True, env=env, timeout=timeout)
    except subprocess.TimeoutExpired:
        # restic při nedostupném B2 (bez internetu, DNS) jen tiše opakuje spojení – místo technické hlášky srozumitelně
        p = subprocess.CompletedProcess(["restic", *args], 124, "", "timeout: B2 neodpověděl")
        if check:
            raise B2Error(f"B2 neodpovídá ({round(timeout / 60) or 1} min bez odpovědi) – je NAS připojený k internetu?")
    if check and p.returncode:
        raise B2Error(restic_err(p))
    return p


def restic_err(p):
    err = (p.stderr or p.stdout or "").strip()
    if p.returncode == 12 or "wrong password" in err.lower():
        return "heslo k šifrování nesedí k záloze v cloudu – zadej to, se kterým byla záloha založená (záchranný list)"
    if "Access Denied" in err or "InvalidAccessKeyId" in err or "SignatureDoesNotMatch" in err:
        return "B2 odmítl klíč – zkontroluj Key ID a Application Key"
    if "no such host" in err or "dial tcp" in err or "timeout" in err.lower():
        return "B2 není dostupné – je NAS připojený k internetu?"
    return "restic: " + (err.splitlines()[-1] if err else f"kód {p.returncode}")[-300:]


def repo_exists(env):
    p = restic(env, "cat", "config", check=False, timeout=180)
    if p.returncode == 0:
        return True
    if p.returncode == 124:
        raise B2Error("B2 neodpovídá (3 min bez odpovědi) – je NAS připojený k internetu?")
    if p.returncode == 10 or "does not exist" in (p.stderr or "") or "unable to open config" in (p.stderr or "").lower():
        return False
    raise B2Error(restic_err(p))


def snapshots(env, tag):
    p = restic(env, "snapshots", "--json", "--tag", tag, timeout=300)
    try:
        return json.loads(p.stdout or "[]") or []
    except ValueError:
        return []


# ---------------------------------------------------------------- smazání celé zálohy z bucketu (při smazání úlohy)

PURGE = "/run/archa-nas/cloud-purge-{}.json"     # kopie přístupu pro mazání na pozadí (úloha už mezitím zmizí)


def delete_prefix(a, bid, prefix, log=None):
    """Smaže všechny verze všech souborů s předponou (i skryté – jinak by je B2 dál účtoval). → počet smazaných"""
    if a.get("test"):
        for d in os.listdir(TEST_DIR) if os.path.isdir(TEST_DIR) else []:
            p = os.path.join(TEST_DIR, d, prefix.rstrip("/"))
            if os.path.isdir(p):
                n = sum(len(f) for _r, _d, f in os.walk(p))
                shutil.rmtree(p)
                return n
        return 0
    n = 0
    while True:                                   # smazané z výpisu mizí → vždy znovu od začátku, dokud něco zbývá
        r = _req(a["api"] + "/b2api/v3/b2_list_file_versions", {"Authorization": a["token"]},
                 {"bucketId": bid, "prefix": prefix, "maxFileCount": 1000}, timeout=60)
        files = r.get("files", [])
        if not files:
            return n
        for f in files:
            _req(a["api"] + "/b2api/v3/b2_delete_file_version", {"Authorization": a["token"]},
                 {"fileName": f["fileName"], "fileId": f["fileId"]}, timeout=60)
            n += 1


def purge_main(jid):
    """cloudb2.py purge <id> – běží na pozadí (systemd-run), výsledek jde do upozornění."""
    path = PURGE.format(jid)
    try:
        x = json.load(open(path))
    except (OSError, ValueError):
        return 1
    try:
        os.remove(path)                        # přístup nikde nenechávat, ani při chybě
    except OSError:
        pass
    def event(level, title, text):
        with open("/var/lib/archa-nas/events-in.jsonl", "a") as f:
            f.write(json.dumps({"src": "backup", "level": level, "title": title, "text": text, "t": int(time.time()), "force": True},
                               ensure_ascii=False) + "\n")
    try:
        a, bid = check(x["key_id"], x["app_key"], x["bucket"])
        n = delete_prefix(a, bid, x["prefix"].rstrip("/") + "/")
    except Exception as e:  # noqa – výsledek vždy ohlásit
        event("bad", f"Záloha {x.get('name', '')} se z cloudu nesmazala",
              f"{e}. Smaž ji v Backblaze: Browse Files → {x['bucket']} → {x['prefix']}.")
        return 1
    event("ok", f"Záloha {x.get('name', '')} smazána z cloudu",
          f"Smazáno {n} souborů z {x['bucket']}/{x['prefix']} – za tuto zálohu se už nic neplatí.")
    return 0


if __name__ == "__main__":
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == "purge" and re.match(r"^[0-9a-f]{8}\Z", sys.argv[2]):
        sys.exit(purge_main(sys.argv[2]))
    sys.exit("použití: cloudb2.py purge <id úlohy>")
