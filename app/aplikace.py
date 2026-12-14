#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – aplikace z katalogu (Immich, Syncthing) v prostředí s Dockerem. Běží jako root (pomocník, systemd).

Prostředí = jeden virtuální stroj „aplikace“ (vm.py, kind=docker): Debian 13 (oficiální cloudový obraz) + Docker,
první nastavení přes cloud-init, disk = zvol <pool>/vm-aplikace (snapshoty a zálohy jako u Home Assistanta),
síť = most br0 (vlastní IP v domácí síti), složky z NASu přes virtiofs (/srv/nas/<tag> ve VM).
Kontejnery k systému NASu nemají přístup – žijí ve VM. Holbox je ovládá přes qemu-guest-agent (žádné SSH, žádné heslo).
Nic z toho není v instalačním ISO: QEMU, virtiofsd a obraz systému se stáhnou až při první instalaci aplikace.
Verze: vždy nejnovější vydaná (Immich: oficiální docker-compose.yml a example.env z posledního vydání).
Před každou aktualizací aplikace snapshot disku prostředí (návrat jedním kliknutím)."""
import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vm  # noqa: E402

ENV = "aplikace"
ENV_TITLE = "Prostředí pro aplikace"
STATE = vm.STATE_DIR
DEBIAN_IMG = "https://cloud.debian.org/images/cloud/trixie/latest/debian-13-genericcloud-amd64.qcow2"
DEBIAN_SUMS = "https://cloud.debian.org/images/cloud/trixie/latest/SHA512SUMS"
DEPS = vm.DEPS + ["virtiofsd", "cloud-image-utils"]
UA = {"User-Agent": "HolboxNAS"}
LATEST_CACHE = f"{STATE}/apps-latest.json"
ENV_BASE_MB, DISK_GB = 1024, 64

CATALOG = {
    "immich": {"title": "Immich", "ram_mb": 3072, "port": 2283, "repo": "immich-app/immich",
               "steps": 4},
    "syncthing": {"title": "Syncthing", "ram_mb": 256, "port": 8384, "repo": "syncthing/syncthing",
                  "steps": 1},
}


# ---------------------------------------------------------------- pomocné
def load_json(p, d):
    try:
        return json.load(open(p))
    except (OSError, ValueError):
        return d


def prog_path(app):
    return f"{STATE}/app-{app}-install.json"


def progress(app, step, pct=None, msg="", steps=None, **kw):
    vm.save_json(prog_path(app), {"step": step, "pct": pct, "msg": msg, "t": int(time.time()),
                                  **({"steps": steps} if steps else {}), **kw})


def http(url, timeout=60):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def latest(app, fresh=False):
    """Nejnovější vydaná verze (GitHub). Mezipaměť 12 h – stránka Aplikace ukazuje „je nová verze“."""
    c = load_json(LATEST_CACHE, {})
    x = c.get(app) or {}
    if not fresh and x.get("t", 0) > time.time() - 12 * 3600 and x.get("tag"):
        return x["tag"]
    tag = json.loads(http(f"https://api.github.com/repos/{CATALOG[app]['repo']}/releases/latest", 30))["tag_name"]
    c[app] = {"tag": tag, "t": int(time.time())}
    vm.save_json(LATEST_CACHE, c)
    return tag


def env_conf():
    return load_json(vm.conf_path(ENV), None)


def save_env(c):
    vm.save_json(vm.conf_path(ENV), c, 0o600)        # hesla aplikací (databáze Immiche, web Syncthingu) – jen root


def label_of(ds):
    """pool1/Fotky → Fotky, pool1/a/b → a-b (název složky uvnitř aplikace)."""
    return re.sub(r"[^\w.-]", "_", "-".join(ds.split("/")[1:]) or ds)[:60]


def tag_of(ds):
    return "nas" + hashlib.sha1(ds.encode()).hexdigest()[:10]


# ---------------------------------------------------------------- qemu-guest-agent: příkazy a soubory ve VM
def wait_agent(timeout=900):
    end = time.time() + timeout
    while time.time() < end:
        if vm.qga(ENV, "guest-ping", timeout=3) is not None:
            return True
        time.sleep(3)
    return False


def gexec(argv, timeout=600, check=True):
    r = vm.qga(ENV, "guest-exec", {"path": argv[0], "arg": argv[1:], "capture-output": True}, timeout=10)
    if not r or "pid" not in r:
        raise RuntimeError("prostředí pro aplikace neodpovídá (agent)")
    end = time.time() + timeout
    while time.time() < end:
        st = vm.qga(ENV, "guest-exec-status", {"pid": r["pid"]}, timeout=10) or {}
        if st.get("exited"):
            out = base64.b64decode(st.get("out-data", "")).decode(errors="replace")
            err = base64.b64decode(st.get("err-data", "")).decode(errors="replace")
            if check and st.get("exitcode"):
                raise RuntimeError((err or out).strip()[-400:] or f"{argv[0]} skončil kódem {st.get('exitcode')}")
            return st.get("exitcode"), out, err
        time.sleep(1)
    raise RuntimeError(f"{' '.join(argv[:3])} trvá příliš dlouho")


def gsh(script, timeout=600, check=True):
    return gexec(["/bin/sh", "-c", script], timeout, check)


def gwrite(path, text, mode="0644"):
    gsh(f"mkdir -p '{os.path.dirname(path)}'")
    h = vm.qga(ENV, "guest-file-open", {"path": path + ".tmp", "mode": "w"}, timeout=10)
    if h is None:
        raise RuntimeError("zápis do prostředí pro aplikace selhal")
    data = text.encode()
    for i in range(0, len(data), 48 * 1024):
        vm.qga(ENV, "guest-file-write", {"handle": h, "buf-b64": base64.b64encode(data[i:i + 48 * 1024]).decode()}, timeout=10)
    vm.qga(ENV, "guest-file-close", {"handle": h}, timeout=10)
    gsh(f"chmod {mode} '{path}.tmp' && mv '{path}.tmp' '{path}'")


# ---------------------------------------------------------------- prostředí (VM s Dockerem)
USER_DATA = """#cloud-config
hostname: holbox-aplikace
package_update: true
package_upgrade: true
packages: [qemu-guest-agent, docker.io, docker-compose, unattended-upgrades]
write_files:
  - path: /etc/docker/daemon.json
    content: '{"log-driver": "local", "log-opts": {"max-size": "10m"}}'
  - path: /etc/apt/apt.conf.d/20auto-upgrades
    content: |
      APT::Periodic::Update-Package-Lists "1";
      APT::Periodic::Unattended-Upgrade "1";
runcmd:
  - [systemctl, enable, --now, qemu-guest-agent]
  - [systemctl, enable, --now, docker]
  - [systemctl, restart, docker]
  - [mkdir, -p, /srv/apps, /srv/nas]
  - [touch, /var/lib/holbox-ready]
"""


def env_ram(c):
    return ENV_BASE_MB + sum(CATALOG[a]["ram_mb"] for a in (c.get("apps") or {}) if a in CATALOG)


def ensure_env(app, req):
    """Prostředí nainstalované a běžící (krok 1–4 průvodce). Vrací konfiguraci."""
    c = env_conf()
    if c and c.get("installed"):
        return c
    pool = req["pool"]
    c = c or {"name": ENV, "title": ENV_TITLE, "kind": "docker", "pool": pool, "zvol": f"{pool}/vm-{ENV}",
              "ram_mb": ENV_BASE_MB, "cpus": max(1, min(4, os.cpu_count() or 1)), "disk_gb": DISK_GB, "usb": [],
              "mac": "52:54:00:%02x:%02x:%02x" % tuple(os.urandom(3)), "autostart": True, "snapshots": True,
              "created": int(time.time()), "apps": {}, "shares": []}
    save_env(c)
    created = False
    os.makedirs(vm.CACHE, exist_ok=True)
    try:
        progress(app, 1, None, "Instaluji programy pro virtualizaci (QEMU, virtiofs)…")
        missing = [p for p in DEPS if subprocess.run(["dpkg-query", "-W", "-f=${Status}", p], capture_output=True, text=True).stdout != "install ok installed"]
        if missing:
            if vm.apt_get("-y", "--no-install-recommends", "install", *missing, check=False):
                vm.apt_get("update", timeout=900)
                vm.apt_get("-y", "--no-install-recommends", "install", *missing)

        progress(app, 2, 0, "Stahuji systém pro aplikace (Debian 13)…")
        sums = http(DEBIAN_SUMS).decode()
        name = DEBIAN_IMG.rsplit("/", 1)[1]
        want = next((l.split()[0] for l in sums.splitlines() if l.strip().endswith(" " + name)), "")
        img = f"{vm.CACHE}/{name}"
        h = hashlib.sha512()
        with urllib.request.urlopen(urllib.request.Request(DEBIAN_IMG, headers=UA), timeout=60) as r, open(img + ".part", "wb") as f:
            size, got, last = int(r.headers.get("Content-Length") or 0), 0, 0
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
                h.update(b)
                got += len(b)
                if time.time() - last > 1:
                    progress(app, 2, round(got / size * 100, 1) if size else None, "Stahuji systém pro aplikace (Debian 13)…", total=size, done=got)
                    last = time.time()
        if not want or h.hexdigest() != want:
            raise RuntimeError("stažený systém nemá správný kontrolní součet – zkus instalaci znovu")
        os.replace(img + ".part", img)

        progress(app, 3, None, "Vytvářím disk a připravuji systém…")
        if subprocess.run(["zfs", "list", c["zvol"]], capture_output=True).returncode == 0:
            raise RuntimeError(f"disk {c['zvol']} už existuje")
        vm.sh("zfs", "create", "-s", "-V", str(DISK_GB * 10 ** 9 // 16384 * 16384), "-o", "volblocksize=16k", "-o", "compression=lz4", c["zvol"])
        created = True
        for _ in range(60):
            if os.path.exists(vm.zvol_dev(c)):
                break
            vm.sh("udevadm", "settle", check=False)
            time.sleep(1)
        vm.sh("qemu-img", "convert", "-n", "-O", "raw", "-t", "none", img, vm.zvol_dev(c), timeout=1800)
        os.remove(img)
        seed = f"{STATE}/{ENV}-seed"
        os.makedirs(seed, exist_ok=True)
        open(f"{seed}/user-data", "w").write(USER_DATA)
        open(f"{seed}/meta-data", "w").write(f"instance-id: holbox-{secrets.token_hex(4)}\nlocal-hostname: holbox-aplikace\n")
        vm.sh("cloud-localds", f"{STATE}/{ENV}-seed.iso", f"{seed}/user-data", f"{seed}/meta-data")
        shutil.rmtree(seed, ignore_errors=True)
        shutil.copyfile(vm.OVMF_VARS, f"{STATE}/{ENV}_VARS.fd")
        vm.bridge_conf()

        progress(app, 4, None, "Spouštím prostředí a instaluji Docker (první start trvá 3–10 minut)…")
        c.update(installed=int(time.time()))
        save_env(c)
        vm.sh("systemctl", "daemon-reload")
        vm.sh("systemctl", "enable", vm.unit(ENV), check=False)
        vm.sh("systemctl", "reset-failed", vm.unit(ENV), check=False)
        vm.sh("systemctl", "start", vm.unit(ENV))
        if not wait_agent(1200):
            raise RuntimeError("prostředí se nespustilo (agent neodpověděl do 20 minut) – je NAS připojený k internetu?")
        end = time.time() + 1800
        while time.time() < end:
            rc, _, _ = gsh("test -f /var/lib/holbox-ready && docker info >/dev/null 2>&1", 60, check=False)
            if rc == 0:
                break
            time.sleep(5)
        else:
            raise RuntimeError("Docker se v prostředí nepodařilo nainstalovat do 30 minut")
        vm.event("ok", f"{ENV_TITLE} připraveno", "Debian 13 s Dockerem běží jako samostatný virtuální stroj – aplikace se do NASu nedostanou.")
        return c
    except Exception:
        if created and not (env_conf() or {}).get("installed"):
            subprocess.run(["zfs", "destroy", "-r", c["zvol"]], capture_output=True)
        if not (env_conf() or {}).get("installed"):
            for f in (vm.conf_path(ENV), f"{STATE}/{ENV}-seed.iso", f"{STATE}/{ENV}_VARS.fd"):
                if os.path.exists(f):
                    os.remove(f)
        for f in os.listdir(vm.CACHE) if os.path.isdir(vm.CACHE) else []:
            if f.endswith((".qcow2", ".part")):
                os.remove(os.path.join(vm.CACHE, f))
        raise


def wanted_shares(c):
    out = {}
    for a in (c.get("apps") or {}).values():
        for f in a.get("folders") or []:
            x = out.setdefault(f["dataset"], {"dataset": f["dataset"], "tag": tag_of(f["dataset"]), "ro": True})
            x["ro"] = x["ro"] and bool(f.get("ro"))
    return sorted(out.values(), key=lambda x: x["tag"])


def apply_env(c, restart_msg=None):
    """Složky z NASu + paměť prostředí podle nainstalovaných aplikací; když se něco změnilo, restart VM a připojení."""
    shares, ram = wanted_shares(c), env_ram(c)
    running = load_json(f"{STATE}/{ENV}-running.json", {})
    changed = shares != (c.get("shares") or []) or ram != c.get("ram_mb") or running.get("ram_mb") != ram \
        or vm.sh("systemctl", "is-active", vm.unit(ENV), check=False).strip() != "active"
    fstab = "".join(f"{x['tag']} /srv/nas/{x['tag']} virtiofs defaults,nofail{',ro' if x['ro'] else ''} 0 0\n" for x in shares)
    if wait_agent(10):
        gsh("mkdir -p /srv/nas " + " ".join(f"/srv/nas/{x['tag']}" for x in shares) + "; sed -i '/ virtiofs /d' /etc/fstab", 60)
        if fstab:
            gsh("cat >> /etc/fstab <<'EOF'\n" + fstab + "EOF", 60)
    c.update(shares=shares, ram_mb=ram)
    save_env(c)
    if changed:
        if restart_msg:
            restart_msg()
        vm.sh("systemctl", "reset-failed", vm.unit(ENV), check=False)
        vm.sh("systemctl", "restart", vm.unit(ENV), timeout=300)
        if not wait_agent(600):
            raise RuntimeError("prostředí pro aplikace se po restartu nespustilo")
        gsh("for i in $(seq 1 60); do docker info >/dev/null 2>&1 && break; sleep 2; done", 200)
    if fstab:
        gsh("mkdir -p " + " ".join(f"/srv/nas/{x['tag']}" for x in shares) + " && mount -a", 120, check=False)
        for x in shares:
            rc, _, _ = gsh(f"findmnt /srv/nas/{x['tag']} >/dev/null", 30, check=False)
            if rc:
                raise RuntimeError(f"složku {x['dataset']} se v prostředí nepodařilo připojit")


# ---------------------------------------------------------------- aplikace
def host_tz():
    try:
        return os.path.realpath("/etc/localtime").split("zoneinfo/", 1)[1]
    except IndexError:
        return "Europe/Prague"


def compose_immich(a):
    """Oficiální docker-compose.yml a example.env z posledního vydání Immiche; Holbox mění jen .env a přidá
    docker-compose.override.yml se složkami z NASu (knihovna jen pro čtení)."""
    tag = a["version"]
    base = f"https://github.com/immich-app/immich/releases/download/{tag}"
    comp = http(f"{base}/docker-compose.yml").decode()
    env = http(f"{base}/example.env").decode()
    up = next(f for f in a["folders"] if f.get("role") == "upload")
    vals = {"UPLOAD_LOCATION": f"/srv/nas/{tag_of(up['dataset'])}", "DB_DATA_LOCATION": "/srv/apps/immich/postgres",
            "IMMICH_VERSION": tag, "DB_PASSWORD": a["db_password"], "TZ": host_tz()}
    lines = []
    for l in env.splitlines():
        k = l.split("=", 1)[0].strip().lstrip("# ")
        if k in vals and "=" in l:
            continue
        lines.append(l)
    lines += [f"{k}={v}" for k, v in vals.items()]
    ext = [f for f in a["folders"] if f.get("role") == "library"]
    over = {"services": {"immich-server": {"volumes": [f"/srv/nas/{tag_of(f['dataset'])}:/mnt/nas/{label_of(f['dataset'])}:ro" for f in ext]}}} if ext else None
    return {"docker-compose.yml": comp, ".env": "\n".join(lines) + "\n", **({"docker-compose.override.yml": json.dumps(over, indent=1)} if over else {})}


def compose_syncthing(a):
    ver = a["version"].lstrip("v")
    svc = {"image": f"docker.io/syncthing/syncthing:{ver}", "container_name": "syncthing", "hostname": "holbox-syncthing",
           "environment": {"PUID": "1000", "PGID": "1000", "STGUIADDRESS": "0.0.0.0:8384", "TZ": host_tz()},
           "volumes": ["/srv/apps/syncthing/data:/var/syncthing"] + [f"/srv/nas/{tag_of(f['dataset'])}:/var/syncthing/{label_of(f['dataset'])}" for f in a["folders"]],
           "ports": ["8384:8384", "22000:22000/tcp", "22000:22000/udp", "21027:21027/udp"], "restart": "unless-stopped"}
    return {"docker-compose.yml": json.dumps({"name": "syncthing", "services": {"syncthing": svc}}, indent=1)}


COMPOSE = {"immich": compose_immich, "syncthing": compose_syncthing}


def deploy(app, a, step0, total_steps):
    """Zapíše soubory aplikace, stáhne obrazy (průběh po obrazech) a spustí."""
    files = COMPOSE[app](a)
    d = f"/srv/apps/{app}"
    gsh(f"mkdir -p {d}" + (" /srv/apps/immich/postgres" if app == "immich" else "") + (" /srv/apps/syncthing/data && chown 1000:1000 /srv/apps/syncthing/data" if app == "syncthing" else ""), 60)
    gsh(f"rm -f {d}/docker-compose.override.yml", 30)
    for name, text in files.items():
        gwrite(f"{d}/{name}", text, "0600" if name == ".env" else "0644")
    _, out, _ = gsh(f"cd {d} && docker-compose config --images", 120)
    imgs = [x.strip() for x in out.splitlines() if x.strip()]
    title = CATALOG[app]["title"]
    for i, img in enumerate(imgs):
        progress(app, step0, round(i / max(1, len(imgs)) * 100, 1), f"Stahuji {title} ({i + 1}/{len(imgs)}: {img.split('/')[-1].split('@')[0]})…", steps=total_steps)
        gsh(f"docker pull -q '{img}'", 3600)
    progress(app, step0 + 1, None, f"Spouštím {title}…", steps=total_steps)
    gsh(f"cd {d} && docker-compose up -d --remove-orphans", 900)


ST_IGNORES = ("_holbox_hlidac.*", ".recycle")       # návnady hlídače a koš sdílení nemají jít na spárovaná zařízení
ST_IGNORES_PY = """import os, xml.etree.ElementTree as ET
p = "/srv/apps/syncthing/data/config/config.xml"
t = ET.parse(p); r = t.getroot()
d = r.find("defaults")
if d is None:
    d = ET.SubElement(r, "defaults")
ig = d.find("ignores")
if ig is None:
    ig = ET.SubElement(d, "ignores")
have = {x.text for x in ig.findall("line")}
for pat in %r:
    if pat not in have:
        ET.SubElement(ig, "line").text = pat
t.write(p + ".holbox", encoding="utf-8")
st = os.stat(p); os.chown(p + ".holbox", st.st_uid, st.st_gid); os.chmod(p + ".holbox", st.st_mode & 0o777)
os.replace(p + ".holbox", p)
"""


def st_ignores():
    """Výchozí ignorované vzory Syncthingu – každá nově přidaná složka je dostane do .stignore (návnady, koš)."""
    gwrite("/srv/apps/syncthing/holbox_ignores.py", ST_IGNORES_PY % (ST_IGNORES,))
    gsh("docker stop syncthing >/dev/null && python3 /srv/apps/syncthing/holbox_ignores.py; rc=$?; docker start syncthing >/dev/null; exit $rc", 180)


def after_start(app, a):
    if app == "syncthing":                          # přihlášení do webu Syncthingu (jinak by byl otevřený celé síti)
        end = time.time() + 180                     # první start vytvoří /var/syncthing/config
        while time.time() < end:
            rc, _, _ = gsh("docker exec syncthing test -f /var/syncthing/config/config.xml", 30, check=False)
            if rc == 0:
                break
            time.sleep(3)
        gsh(f"docker exec -u 1000:1000 syncthing syncthing generate --home=/var/syncthing/config --no-port-probing "
            f"--gui-user=holbox --gui-password='{a['gui_password']}' >/dev/null", 120)
        st_ignores()                                # zastaví, doplní výchozí vzory a znovu spustí


STEPS_NEW = ["Programy pro virtualizaci", "Stažení systému pro aplikace", "Disk a příprava systému", "Start prostředí a instalace Dockeru",
             "Připojení složek z NASu", "Stažení aplikace", "Spuštění aplikace", "Hotovo"]


def install(app):
    req = load_json(f"{STATE}/app-{app}-req.json", {})
    title = CATALOG[app]["title"]
    try:
        had_env = bool((env_conf() or {}).get("installed"))
        c = ensure_env(app, req)
        steps = STEPS_NEW if not had_env else STEPS_NEW[4:]
        off = 0 if not had_env else 4
        progress(app, 5 - off, None, f"Zjišťuji nejnovější verzi {title}…", steps=steps)
        a = {"version": latest(app, fresh=True), "folders": req.get("folders") or [], "installed": int(time.time())}
        for f in a["folders"]:
            if f.get("create"):                      # nová složka v poolu (např. Immich) – vlastník jako ze Samby
                if subprocess.run(["zfs", "list", f["dataset"]], capture_output=True).returncode:
                    vm.sh("zfs", "create", "-o", "compression=lz4", f["dataset"])
                mp = vm.sh("zfs", "get", "-H", "-o", "value", "mountpoint", f["dataset"]).strip()
                vm.sh("chown", f"{vm.NAS_UID}:{vm.NAS_GID}", mp)
                vm.sh("chmod", "2775", mp)
                f.pop("create")
        if app == "immich":
            a["db_password"] = secrets.token_hex(16)
        if app == "syncthing":
            a["gui_password"] = secrets.token_urlsafe(12).replace("-", "x").replace("_", "y")
        c.setdefault("apps", {})[app] = dict(a, installing=True)
        progress(app, 5 - off, None, "Připojuji složky z NASu…", steps=steps)
        apply_env(c, lambda: progress(app, 5 - off, None, "Restartuji prostředí (nová paměť a složky)…", steps=steps))
        deploy(app, a, 6 - off, steps)
        after_start(app, a)
        c = env_conf()
        c["apps"][app] = a
        save_env(c)
        vm.arc_limit()
        progress(app, 8 - off, 100, "Hotovo", steps=steps, finished=True)
        vm.event("ok", f"{title} nainstalován", f"Verze {a['version']}. Otevřeš ho na stránce Aplikace.")
        return 0
    except Exception as e:
        msg = str(e)[:300] or e.__class__.__name__
        c = env_conf()
        if c and app in (c.get("apps") or {}) and c["apps"][app].get("installing"):
            c["apps"].pop(app)
            save_env(c)
        progress(app, 0, None, msg, error=True, finished=True)
        vm.event("bad", f"Instalace {title} selhala", msg)
        return 1


def update(app):
    title = CATALOG[app]["title"]
    steps = ["Snapshot prostředí", "Stažení nové verze", "Spuštění", "Hotovo"]
    try:
        c = env_conf()
        a = c["apps"][app]
        progress(app, 1, None, "Ukládám snapshot prostředí (pro případný návrat)…", steps=steps, mode="update")
        vm.snap(ENV, "rucni")
        old = a["version"]
        a["version"] = latest(app, fresh=True)
        deploy(app, a, 2, steps)
        if app == "syncthing":
            try:
                st_ignores()                        # i u starších instalací (od 1.69.4)
            except Exception as e:  # noqa – aktualizace aplikace kvůli tomu nesmí selhat
                print("syncthing ignores", e, flush=True)
        gsh("docker image prune -f", 300, check=False)
        c["apps"][app] = a
        save_env(c)
        progress(app, 4, 100, "Hotovo", steps=steps, finished=True, mode="update")
        vm.event("ok", f"{title} aktualizován", f"{old} → {a['version']}" if old != a["version"] else f"Verze {old} – už byla nejnovější.")
        return 0
    except Exception as e:
        msg = str(e)[:300]
        progress(app, 0, None, msg, error=True, finished=True, steps=steps, mode="update")
        vm.event("bad", f"Aktualizace {title} selhala", msg + " – v Aplikacích jde prostředí vrátit ke snapshotu z doby před aktualizací.")
        return 1


def action(app, cmd):
    c = env_conf()
    need_app(c, app)
    gsh(f"cd /srv/apps/{app} && docker-compose {cmd}", 300)
    return 0


def remove(app, data):
    c = env_conf()
    need_app(c, app)
    if wait_agent(30):
        gsh(f"cd /srv/apps/{app} && docker-compose down" + (" -v" if data else ""), 300, check=False)
        if data:
            gsh(f"rm -rf /srv/apps/{app}", 300, check=False)
        gsh("docker image prune -af", 300, check=False)
    c["apps"].pop(app, None)
    save_env(c)
    for f in (prog_path(app), f"{STATE}/app-{app}-req.json"):
        if os.path.exists(f):
            os.remove(f)
    if c["apps"]:
        apply_env(c)                                  # méně složek a paměti
    else:                                             # poslední aplikace pryč → prostředí vypnout (zůstane pro rychlou novou instalaci)
        vm.sh("systemctl", "disable", "--now", vm.unit(ENV), check=False, timeout=200)
        c.update(shares=[], ram_mb=ENV_BASE_MB)
        save_env(c)
    vm.arc_limit()
    return 0


def need_app(c, app):
    if not c or app not in (c.get("apps") or {}):
        raise RuntimeError("aplikace není nainstalovaná")


def status():
    c = env_conf()
    out = {"env": None, "apps": {}, "catalog": {k: {"title": v["title"], "ram_mb": v["ram_mb"]} for k, v in CATALOG.items()}}
    for app in CATALOG:
        p = load_json(prog_path(app), None)
        lu = vm.sh("systemctl", "list-units", "--all", "--plain", "--no-legend", "--full", f"archa-app-{app}.service", check=False).split()
        out["apps"][app] = {"progress": p, "busy": len(lu) >= 3 and lu[2] in ("active", "activating")}
        x = load_json(LATEST_CACHE, {}).get(app) or {}
        if x.get("tag"):
            out["apps"][app]["latest"] = x["tag"]
    if not c:
        return out
    st = vm.status(ENV)
    for k in ("ha_ready", "url"):
        st.pop(k, None)
    out["env"] = st
    ps = {}
    if st.get("state") == "active" and st.get("agent"):
        rc, o, _ = gsh("docker ps -a --format '{{json .}}'", 30, check=False)
        for l in (o or "").splitlines():
            try:
                j = json.loads(l)
                ps[j.get("Names", "")] = j
            except ValueError:
                pass
    for app, a in (c.get("apps") or {}).items():
        if app not in CATALOG or a.get("installing"):
            continue
        names = {"immich": ["immich_server", "immich_machine_learning", "immich_postgres", "immich_redis"], "syncthing": ["syncthing"]}[app]
        cs = [ps.get(n) for n in names]
        running = all(x and x.get("State") == "running" for x in cs)
        health = "healthy" if running and all("unhealthy" not in (x.get("Status") or "") and "starting" not in (x.get("Status") or "") for x in cs) else ""
        r = out["apps"][app]
        r.update(installed=True, version=a["version"], folders=a.get("folders") or [], running=running, ready=bool(health),
                 containers={n: (x or {}).get("Status", "–") for n, x in zip(names, cs)},
                 url=f"http://{st['ip']}:{CATALOG[app]['port']}" if st.get("ip") else "")
        if app == "syncthing":
            r["gui_user"], r["gui_password"] = "holbox", a.get("gui_password", "")
        if r.get("latest") and r["latest"] != a["version"]:
            r["update"] = True
    return out


def check_latest():
    for app in CATALOG:
        try:
            latest(app, fresh=True)
        except Exception:  # noqa – bez internetu prostě nic
            pass
    return 0


def main(a):
    cmd = a[0] if a else ""
    app = a[1] if len(a) > 1 else ""
    if cmd == "status":
        print(json.dumps(status()))
        return 0
    if cmd == "check-latest":
        return check_latest()
    if app not in CATALOG:
        print("neznámá aplikace", file=sys.stderr)
        return 2
    if cmd == "install":
        return install(app)
    if cmd == "update":
        return update(app)
    if cmd in ("start", "stop", "restart"):
        return action(app, cmd)
    if cmd == "remove":
        return remove(app, len(a) > 2 and a[2] == "data")
    print("neznámý příkaz", file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)
