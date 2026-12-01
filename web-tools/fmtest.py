#!/usr/bin/env python3
# Funkční test správce souborů na testovacím NASu (VM 107) – spouštět jako root na NASu.
import hashlib, json, os, pwd, grp, shutil, stat, subprocess, sys, time, urllib.request, urllib.error
sys.path.insert(0, "/tmp")
BASE = "http://127.0.0.1:8080"
c = json.load(open("/etc/mininas/config.json"))
from flask import Flask
from flask.sessions import SecureCookieSessionInterface
a = Flask("t"); a.secret_key = c["secret"]
CK = "session=" + SecureCookieSessionInterface().get_signing_serializer(a).dumps({"user": c.get("admin_user", "admin"), "gen": int(c.get("sess_gen") or 0), "_permanent": True})
FAIL = []


def call(method, path, body=None):
    r = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                               headers={"Cookie": CK, "Content-Type": "application/json", "X-MiniNAS": "1"})
    try:
        with urllib.request.urlopen(r, timeout=120) as f:
            return f.status, json.loads(f.read() or b"{}")
    except urllib.error.HTTPError as e:
        b = e.read()
        try:
            return e.code, json.loads(b).get("error", b[:200])
        except ValueError:
            return e.code, b[:200]


def ok(cond, msg):
    print(("  OK   " if cond else "  FAIL ") + msg, flush=True)
    if not cond:
        FAIL.append(msg)


def wait(jid, timeout=300):
    t = time.time()
    while time.time() - t < timeout:
        s, r = call("GET", "/api/files/jobs")
        j = next((x for x in r["jobs"] if x["id"] == jid), None)
        if j and j["state"] not in ("scanning", "running"):
            return j
        time.sleep(0.3)
    return j


def op(**body):
    s, r = call("POST", "/api/files/op", body)
    if s != 200:
        return s, r
    return s, wait(r["id"])


def tree(p):
    """{relativní cesta: (typ, sha/odkaz)}"""
    out = {}
    for root, dirs, files in os.walk(p):
        dirs[:] = [d for d in dirs if d not in (".zfs", ".recycle")]
        for d in dirs:
            q = os.path.join(root, d)
            out[os.path.relpath(q, p)] = ("L", os.readlink(q)) if os.path.islink(q) else ("D", "")
        for f in files:
            q = os.path.join(root, f)
            if os.path.islink(q):
                out[os.path.relpath(q, p)] = ("L", os.readlink(q))
            elif stat.S_ISREG(os.lstat(q).st_mode):
                h = hashlib.sha1()
                with open(q, "rb") as fh:
                    for b in iter(lambda: fh.read(1 << 20), b""):
                        h.update(b)
                out[os.path.relpath(q, p)] = ("F", h.hexdigest())
            else:
                out[os.path.relpath(q, p)] = ("X", "")
    return out


nas = pwd.getpwnam("nas"); gu = grp.getgrnam("archa-users")
S = "/pool1/Data/fmtest"
print("== příprava")
subprocess.run("zpool destroy -f fmpool 2>/dev/null; rm -f /root/fmpool.img; truncate -s 3G /root/fmpool.img; zpool create -f -m /fmpool fmpool /root/fmpool.img", shell=True, check=True)
subprocess.run("chown nas:nas /fmpool; chmod 775 /fmpool", shell=True, check=True)
for d in ("/pool1/Data/fmtest", "/pool1/Fotky/fmcil", "/pool1/Data/fmtest-cil"):
    shutil.rmtree(d, ignore_errors=True)
os.makedirs(S + "/Dovolená 2024/den 1/podsložka", exist_ok=True)
for k in range(300):
    with open(f"{S}/Dovolená 2024/den 1/IMG_{k:04d}.jpg", "wb") as f:
        f.write(os.urandom(2000 + k * 37))
with open(S + "/velký soubor.bin", "wb") as f:
    for _ in range(40):
        f.write(os.urandom(8 << 20))                     # 320 MB
open(S + "/Dovolená 2024/den 1/podsložka/poznámka – č. 1.txt", "w").write("příliš žluťoučký kůň\n")
open(S + "/.skrytý", "w").write("x")
os.symlink("/etc/shadow", S + "/odkaz-na-shadow")
os.symlink("/etc", S + "/zlo")
open(S + "/root-only.txt", "w").write("tajné"); os.chmod(S + "/root-only.txt", 0o600)
os.mkfifo(S + "/roura")
subprocess.run(["chown", "-R", "nas:nas", S], check=True)
os.chown(S + "/root-only.txt", 0, 0)
os.lchown(S + "/odkaz-na-shadow", 0, 0)
before = tree(S)
DS0 = subprocess.run(["zfs", "list", "-H", "-o", "name", "-r", "pool1"], capture_output=True, text=True).stdout.split()
items = sorted(os.listdir(S))

print("== 1 kopie mezi datasety (Data → Fotky)")
os.makedirs("/pool1/Fotky/fmcil"); os.chown("/pool1/Fotky/fmcil", nas.pw_uid, gu.gr_gid)
t0 = time.time()
s, j = op(op="copy", src="pool1/Data", dst="pool1/Fotky/fmcil", items=["fmtest"], conflict="skip")
dt_ = time.time() - t0
ok(s == 200 and j["state"] == "warn", f"stav warn (soubor bez práv) – {j.get('state') if s == 200 else j} za {dt_:.1f} s")
after = tree("/pool1/Fotky/fmcil/fmtest")
exp = {k: v for k, v in before.items() if k not in ("root-only.txt", "roura")}
ok(after == exp, f"obsah shodný ({len(after)} položek), bez souboru bez práv a roury")
ok(any(e["path"].endswith("root-only.txt") and e["msg"] == "bez oprávnění" for e in j["errors"]), "chyba „bez oprávnění“ u root-only.txt")
ok(os.readlink("/pool1/Fotky/fmcil/fmtest/zlo") == "/etc" and os.path.islink("/pool1/Fotky/fmcil/fmtest/zlo"), "odkaz zkopírován jako odkaz (ne obsah /etc)")
st = os.lstat("/pool1/Fotky/fmcil/fmtest/velký soubor.bin")
ok(st.st_uid == nas.pw_uid and st.st_mode & 0o060 == 0o060, f"vlastník nas, skupina rw (uid {st.st_uid}, mode {oct(st.st_mode)})")
ok(st.st_mtime == os.lstat(S + "/velký soubor.bin").st_mtime, "čas změny zachován")
ok(not [f for f in os.listdir("/pool1/Fotky/fmcil/fmtest") if f.startswith(".holbox-")], "žádné dočasné soubory")
ok(j["total_bytes"] > 300e6 and j["done_bytes"] >= j["total_bytes"] - 10, f"průběh {j['done_bytes']}/{j['total_bytes']} B, {j['done_files']}/{j['total_files']} souborů")

print("== 2 kolize: přeskočit / ponechat oba / přepsat")
s, j = op(op="copy", src="pool1/Data", dst="pool1/Fotky/fmcil", items=["fmtest"], conflict="skip")
ok(j["skipped"] >= 300, f"přeskočeno {j['skipped']}")
with open(S + "/Dovolená 2024/den 1/IMG_0001.jpg", "wb") as f:
    f.write(b"NOVY OBSAH")
s, j = op(op="copy", src="pool1/Data/fmtest/Dovolená 2024/den 1", dst="pool1/Fotky/fmcil/fmtest/Dovolená 2024/den 1", items=["IMG_0001.jpg"], conflict="rename")
ok(open("/pool1/Fotky/fmcil/fmtest/Dovolená 2024/den 1/IMG_0001 (kopie).jpg", "rb").read() == b"NOVY OBSAH", "ponechat oba → „IMG_0001 (kopie).jpg“")
s, j = op(op="copy", src="pool1/Data/fmtest/Dovolená 2024/den 1", dst="pool1/Fotky/fmcil/fmtest/Dovolená 2024/den 1", items=["IMG_0001.jpg"], conflict="overwrite")
ok(open("/pool1/Fotky/fmcil/fmtest/Dovolená 2024/den 1/IMG_0001.jpg", "rb").read() == b"NOVY OBSAH" and j["state"] == "done", "přepsat → nový obsah")
s, j = op(op="copy", src="pool1/Data/fmtest", dst="pool1/Data/fmtest", items=["velký soubor.bin"], conflict="skip")
ok(os.path.exists(S + "/velký soubor (kopie).bin"), "kopie ve stejné složce → „(kopie)“")
os.remove(S + "/velký soubor (kopie).bin")

print("== 3 přesun mezi pooly (Fotky → fmpool) a zpět v rámci datasetu")
src_tree = tree("/pool1/Fotky/fmcil/fmtest")
s, j = op(op="move", src="pool1/Fotky/fmcil", dst="fmpool", items=["fmtest"], conflict="skip")
ok(j["state"] == "done", f"přesun na jiný pool: {j['state']} {j.get('errors')}")
ok(not os.path.exists("/pool1/Fotky/fmcil/fmtest"), "originál smazán")
ok(tree("/fmpool/fmtest") == src_tree, "obsah na novém poolu shodný")
s, j = op(op="move", src="fmpool", dst="fmpool/fmtest", items=["fmtest"], conflict="skip")
ok(s != 200 and "samé" in str(j), f"přesun do sebe sama odmítnut: {j}")
os.makedirs("/fmpool/a"); os.chown("/fmpool/a", nas.pw_uid, nas.pw_gid)
t0 = time.time()
s, j = op(op="move", src="fmpool", dst="fmpool/a", items=["fmtest"], conflict="skip")
ok(j["state"] == "done" and os.path.isdir("/fmpool/a/fmtest") and time.time() - t0 < 5, f"přesun v rámci datasetu okamžitě ({time.time() - t0:.1f} s)")

print("== 4 mazání: do koše (sdílení s košem) a natrvalo (bez koše)")
s, j = op(op="delete", src="pool1/Data/fmtest/Dovolená 2024/den 1", items=["IMG_0002.jpg", "podsložka"])
tr_ = "/pool1/Data/.recycle/" + c.get("admin_user", "admin") + "/fmtest/Dovolená 2024/den 1"
ok(j["state"] == "done" and j["trash"] == 2 and os.path.exists(tr_ + "/IMG_0002.jpg") and os.path.isdir(tr_ + "/podsložka"), f"v koši: {tr_}")
s, r = call("GET", "/api/trash")
hit = [x for x in r["items"] if x["path"].endswith("fmtest/Dovolená 2024/den 1/IMG_0002.jpg")]
ok(bool(hit), "stránka Koš smazaný soubor vidí")
if hit:
    s, r = call("POST", "/api/trash/items", {"action": "restore", "items": [{k: hit[0][k] for k in ("share", "user", "path")}]})
    ok(s == 200 and os.path.exists(S + "/Dovolená 2024/den 1/IMG_0002.jpg"), "obnova z koše na původní místo")
s, j = op(op="delete", src="fmpool/a", items=["fmtest"], permanent=True)
ok(j["state"] == "done" and not os.path.exists("/fmpool/a/fmtest"), f"natrvalo smazáno (fmpool bez koše) {j['state']} {j.get('error')} {j['errors'][:3]} {os.listdir('/fmpool/a') if os.path.exists('/fmpool/a') else ''}")

print("== 5 zrušení úlohy")
with open("/pool1/Data/fmtest/obr.bin", "wb") as f:
    for _ in range(150):
        f.write(os.urandom(8 << 20))                   # 1,2 GB
os.chown("/pool1/Data/fmtest/obr.bin", nas.pw_uid, nas.pw_gid)
s, r = call("POST", "/api/files/op", {"op": "copy", "src": "pool1/Data/fmtest", "dst": "fmpool", "items": ["obr.bin"]})
time.sleep(1.5)
s2, r2 = call("GET", "/api/files/jobs")
jj = next(x for x in r2["jobs"] if x["id"] == r["id"])
ok(jj["state"] == "running" and jj["done_bytes"] > 0 and jj["speed"] > 0, f"běží: {jj['done_bytes'] >> 20} MB, {jj['speed'] >> 20} MB/s")
call("POST", "/api/files/jobs/cancel", {"id": r["id"]})
j = wait(r["id"])
ok(j["state"] == "cancelled" and not os.path.exists("/fmpool/obr.bin") and not [f for f in os.listdir("/fmpool") if f.startswith(".holbox-")], f"zrušeno, nedokončený soubor uklizen – {j['state']} {j['done_bytes']>>20}/{j['total_bytes']>>20} MB {os.listdir('/fmpool')}")
os.remove("/pool1/Data/fmtest/obr.bin")

print("== 5b málo místa, zmizelý zdroj")
subprocess.run("zfs create -o quota=50M fmpool/maly; chown nas:nas /fmpool/maly", shell=True, check=True)
s, j = op(op="copy", src="pool1/Data/fmtest", dst="fmpool/maly", items=["velký soubor.bin"])
ok(j["state"] == "error" and "místa" in (j.get("error") or ""), f"málo místa → {j['state']}: {j.get('error')}")
os.makedirs(S + "/zmizi"); os.chown(S + "/zmizi", nas.pw_uid, nas.pw_gid)
s, r = call("POST", "/api/files/op", {"op": "copy", "src": "pool1/Data/fmtest/zmizi", "dst": "fmpool", "items": ["x"]})
ok(s == 400, f"neexistující položka odmítnuta: {r}")
subprocess.run("zfs destroy fmpool/maly", shell=True)

print("== 6 přejmenovat / nová složka")
s, r = call("POST", "/api/files/mkdir", {"path": "pool1/Data/fmtest", "name": "Nová složka"})
ok(s == 200 and os.path.isdir(S + "/Nová složka") and os.stat(S + "/Nová složka").st_uid == nas.pw_uid, "nová složka (vlastník nas)")
s, r = call("POST", "/api/files/mkdir", {"path": "pool1/Data/fmtest", "name": "Nová složka"})
ok(s != 200, f"stejné jméno odmítnuto: {r}")
s, r = call("POST", "/api/files/rename", {"path": "pool1/Data/fmtest", "name": "Nová složka", "new": "Přejmenovaná"})
ok(s == 200 and os.path.isdir(S + "/Přejmenovaná"), "přejmenováno")
s, r = call("POST", "/api/files/rename", {"path": "pool1/Data/fmtest", "name": "Přejmenovaná", "new": "../ven"})
ok(s != 200, f"jméno s / odmítnuto: {r}")

print("== 7 ochrany")
cases = [
    ("dataset přesunout", {"op": "move", "src": "pool1", "dst": "fmpool", "items": ["Fotky"]}),
    ("dataset smazat", {"op": "delete", "src": "pool1", "items": ["Data"]}),
    ("koš .recycle", {"op": "delete", "src": "pool1/Data", "items": [".recycle"]}),
    ("snapshoty .zfs", {"op": "copy", "src": "pool1/Data/.zfs", "dst": "fmpool", "items": ["snapshot"]}),
    ("cesta ..", {"op": "copy", "src": "pool1/Data/../../etc", "dst": "fmpool", "items": ["passwd"]}),
    ("přes odkaz ven", {"op": "copy", "src": "pool1/Data/fmtest/zlo", "dst": "fmpool", "items": ["shadow"]}),
    ("do odkazu ven", {"op": "copy", "src": "pool1/Data/fmtest", "dst": "pool1/Data/fmtest/zlo", "items": [".skrytý"]}),
    ("systémový pool", {"op": "copy", "src": "rpool", "dst": "fmpool", "items": ["etc"]}),
    ("jméno s /", {"op": "delete", "src": "pool1/Data", "items": ["fmtest/../x"]}),
    ("návnada hlídače", {"op": "delete", "src": "pool1/Data", "items": ["_holbox_hlidac.docx"]}),
    ("neznámá akce", {"op": "chmod", "src": "pool1/Data", "items": ["fmtest"]}),
]
for name, b in cases:
    s, r = call("POST", "/api/files/op", b)
    ok(s == 400, f"{name}: {s} {r}")
s, r = call("POST", "/api/files/rename", {"path": "pool1", "name": "Fotky", "new": "Fotky2"})
ok(s == 400 and os.path.isdir("/pool1/Fotky"), f"přejmenovat dataset odmítnuto: {r}")
subprocess.run(["zfs", "unmount", "pool1/Tajne"], check=False)
s, r = call("POST", "/api/files/op", {"op": "copy", "src": "pool1/Data/fmtest", "dst": "pool1/Tajne", "items": [".skrytý"]})
ok(s == 400 and not os.path.exists("/pool1/Tajne/.skrytý"), f"do nepřipojené (zamčené) složky odmítnuto: {r}")
subprocess.run(["zfs", "mount", "pool1/Tajne"], check=False)

print("== 8 hlídač, Samba, datasety po testu")
h = json.load(open("/var/lib/archa-nas/hlidac.json")) if os.path.exists("/var/lib/archa-nas/hlidac.json") else {}
ok(not h.get("alarm"), "hlídač bez poplachu")
r = subprocess.run(["testparm", "-s"], capture_output=True, text=True)
ok(r.returncode == 0, "Samba konfigurace v pořádku")
ds = subprocess.run(["zfs", "list", "-H", "-o", "name", "-r", "pool1"], capture_output=True, text=True).stdout.split()
ok(ds == DS0, f"datasety beze změny: {ds}")
ok(oct(os.stat("/pool1/Data").st_mode)[-4:] in ("0775", "2775", "0770", "2770"), f"práva kořene sdílení beze změny {oct(os.stat('/pool1/Data').st_mode)}")

print("== úklid")
shutil.rmtree(S, ignore_errors=True); shutil.rmtree("/pool1/Fotky/fmcil", ignore_errors=True)
shutil.rmtree("/pool1/Data/.recycle/" + c.get("admin_user", "admin") + "/fmtest", ignore_errors=True)
subprocess.run("zpool destroy -f fmpool; rm -f /root/fmpool.img", shell=True)
call("POST", "/api/files/jobs/clear", {})
print("\nVÝSLEDEK:", "VŠE PROŠLO" if not FAIL else f"{len(FAIL)} CHYB: " + " | ".join(FAIL))
