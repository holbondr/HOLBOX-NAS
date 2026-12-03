#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – virtuální stroje (Home Assistant OS a prostředí pro aplikace s Dockerem – aplikace.py). Běží jako root:
  z pomocníka (instalace, ovládání, stav) a ze systemd:
  archa-vm@<název>.service → `vm.py run|stop|poststop <název>`, archa-vm-snap.timer → `vm.py snap-all`.
Disk VM = ZFS zvol <pool>/vm-<název> (snapshoty, zálohy), síť = most br0 (VM má vlastní IP v domácí síti),
QEMU bez libvirtu: QMP (vypnutí) a qemu-guest-agent (IP adresa, zmrazení disku před snapshotem) přes unix sokety."""
import hashlib
import json
import lzma
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

CONF_DIR = "/etc/archa-nas/vm"
STATE_DIR = "/var/lib/archa-nas/vm"
RUN_DIR = "/run/archa-nas-vm"
CACHE = "/var/cache/archa-nas/vm"
EVENTS_IN = "/var/lib/archa-nas/events-in.jsonl"
OVMF_CODE = "/usr/share/OVMF/OVMF_CODE_4M.fd"
OVMF_VARS = "/usr/share/OVMF/OVMF_VARS_4M.fd"
QEMU = "/usr/bin/qemu-system-x86_64"
VIRTIOFSD = "/usr/libexec/virtiofsd"
NAS_UID, NAS_GID = "nas", "archa-users"        # vlastník souborů ve sdílených složkách (jako zápis ze Samby)
DEPS = ["qemu-system-x86", "qemu-utils", "ovmf"]
BRIDGE = "br0"
SNAP_PREFIX = "archa-vm-"
SNAP_KEEP = 7
UA = {"User-Agent": "HolboxNAS"}
HAOS_VERSION = "https://version.home-assistant.io/stable.json"
HAOS_RELEASE = "https://api.github.com/repos/home-assistant/operating-system/releases/tags/{v}"
ENV = dict(os.environ, DEBIAN_FRONTEND="noninteractive", LC_ALL="C")


def unit(n):
    return f"archa-vm@{n}.service"


def conf_path(n):
    return f"{CONF_DIR}/{n}.json"


def load_conf(n):
    return json.load(open(conf_path(n)))


def save_json(path, data, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.chmod(path + ".tmp", mode)
    os.replace(path + ".tmp", path)


def event(level, title, text=""):
    try:
        with open(EVENTS_IN, "a") as f:
            f.write(json.dumps({"src": "vm", "level": level, "title": title, "text": text, "t": int(time.time())},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass


def sh(*a, check=True, timeout=600):
    p = subprocess.run([str(x) for x in a], capture_output=True, text=True, timeout=timeout, env=ENV)
    if check and p.returncode:
        raise RuntimeError((p.stderr or p.stdout).strip()[-400:] or f"{a[0]} skončil kódem {p.returncode}")
    return p.stdout


def zvol_dev(c):
    return f"/dev/zvol/{c['zvol']}"


# ---------------------------------------------------------------- instalace

def progress(n, step, pct=None, msg="", **kw):
    st = {"step": step, "pct": pct, "msg": msg, "t": int(time.time())}
    st.update(kw)
    save_json(f"{STATE_DIR}/{n}-install.json", st)


def http_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.load(r)


def install(n):
    c = load_conf(n)
    os.makedirs(CACHE, exist_ok=True)
    created = False
    try:
        progress(n, 1, None, "Instaluji programy pro virtualizaci (QEMU, UEFI)…")
        ensure_deps()

        progress(n, 2, None, "Zjišťuji nejnovější verzi Home Assistant OS…")
        ver = http_json(HAOS_VERSION)["hassos"]["ova"]
        need_re = re.compile(rf"^haos_ova-{re.escape(ver)}\.qcow2\.xz$")
        asset = next(a for a in http_json(HAOS_RELEASE.format(v=ver))["assets"] if need_re.match(a["name"]))
        digest = (asset.get("digest") or "").removeprefix("sha256:")
        size = asset["size"]

        xz = f"{CACHE}/{asset['name']}"
        h = hashlib.sha256()
        with urllib.request.urlopen(urllib.request.Request(asset["browser_download_url"], headers=UA), timeout=60) as r, \
                open(xz + ".part", "wb") as f:
            got, last = 0, 0
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
                h.update(b)
                got += len(b)
                if time.time() - last > 1:
                    progress(n, 3, round(got / size * 100, 1), f"Stahuji Home Assistant OS {ver}…", total=size, done=got)
                    last = time.time()
        if digest and h.hexdigest() != digest:
            raise RuntimeError("stažený soubor nemá správný kontrolní součet – zkus instalaci znovu")
        os.replace(xz + ".part", xz)

        qcow = xz[:-3]
        with open(xz, "rb") as raw, lzma.open(raw) as src, open(qcow, "wb") as dst:
            last = 0
            while True:
                b = src.read(4 << 20)
                if not b:
                    break
                dst.write(b)
                if time.time() - last > 1:
                    progress(n, 4, round(raw.tell() / size * 100, 1), "Rozbaluji obraz systému…")
                    last = time.time()
        os.remove(xz)

        progress(n, 5, None, "Vytvářím disk virtuálního stroje…")
        if subprocess.run(["zfs", "list", c["zvol"]], capture_output=True).returncode == 0:
            raise RuntimeError(f"disk {c['zvol']} už existuje")
        # aspoň velikost obrazu: Home Assistant OS 18 má disk 32 GiB (34,4 GB) – „32 GB“ by bylo menší a zápis selže
        try:
            vsize = int(json.loads(subprocess.run(["qemu-img", "info", "--output=json", qcow], capture_output=True,
                                                  text=True, env=ENV).stdout or "{}").get("virtual-size") or 0)
        except ValueError:
            vsize = 0
        size = max(int(c["disk_gb"]) * 10 ** 9, vsize)
        sh("zfs", "create", "-s", "-V", str(-(-size // 16384) * 16384), "-o", "volblocksize=16k", "-o", "compression=lz4", c["zvol"])
        created = True
        for _ in range(60):
            if os.path.exists(zvol_dev(c)):
                break
            sh("udevadm", "settle", check=False)
            time.sleep(1)
        p = subprocess.Popen(["qemu-img", "convert", "-p", "-n", "-O", "raw", "-t", "none", qcow, zvol_dev(c)],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, env=ENV)
        buf, last = "", 0
        while True:
            ch = p.stdout.read(1)
            if not ch:
                break
            buf += ch
            m = re.findall(r"\(([\d.]+)/100%\)", buf[-40:])
            if m and time.time() - last > 1:
                progress(n, 6, float(m[-1]), "Zapisuji systém na disk…")
                last = time.time()
                buf = buf[-40:]
        if p.wait():
            raise RuntimeError("zápis systému na disk selhal")
        os.remove(qcow)

        progress(n, 7, None, "Spouštím Home Assistant…")
        os.makedirs(STATE_DIR, exist_ok=True)
        shutil.copyfile(OVMF_VARS, f"{STATE_DIR}/{n}_VARS.fd")
        bridge_conf()
        c.update(version=ver, installed=int(time.time()))
        save_json(conf_path(n), c)
        sh("systemctl", "daemon-reload")
        sh("systemctl", "enable" if c.get("autostart", True) else "disable", unit(n), check=False)
        sh("systemctl", "reset-failed", unit(n), check=False)     # zámek po pádech předchozí (smazané) instalace
        try:
            os.remove(f"{STATE_DIR}/{n}-action.json")             # poslední kliknutí (např. Vypnout) patří staré instalaci
        except OSError:
            pass
        sh("systemctl", "start", unit(n))
        progress(n, 8, 100, "Hotovo", finished=True)
        event("ok", f"{c['title']} nainstalován", f"Home Assistant OS {ver}. První spuštění trvá několik minut.")
    except Exception as e:
        msg = str(e)[:300] or e.__class__.__name__
        if created and not c.get("installed"):
            for _ in range(10):                     # zařízení disku může chvíli po qemu-img držet udev → zkusit znovu
                subprocess.run(["udevadm", "settle"], capture_output=True)
                if subprocess.run(["zfs", "destroy", "-r", c["zvol"]], capture_output=True).returncode == 0:
                    break
                time.sleep(1)
        for f in os.listdir(CACHE) if os.path.isdir(CACHE) else []:
            os.remove(os.path.join(CACHE, f))
        if not c.get("installed"):
            os.remove(conf_path(n))
        progress(n, 0, None, msg, error=True, finished=True)
        event("bad", f"Instalace {c['title']} selhala", msg)
        return 1
    return 0


def bridge_conf():
    """qemu-bridge-helper smí připojovat VM jen k mostu NASu."""
    os.makedirs("/etc/qemu", exist_ok=True)
    p = "/etc/qemu/bridge.conf"
    txt = open(p).read() if os.path.exists(p) else ""
    if f"allow {BRIDGE}" not in txt.split("\n"):
        with open(p, "a") as f:
            f.write(f"allow {BRIDGE}\n")
        os.chmod(p, 0o644)


# ---------------------------------------------------------------- běh

def qemu_cmd(n, c):
    r = RUN_DIR
    cmd = [QEMU, "-name", n, "-nodefaults", "-machine", "q35,accel=kvm", "-cpu", "host",
           "-smp", str(c["cpus"]), "-m", str(c["ram_mb"]), "-rtc", "base=utc",
           *(["-object", f"memory-backend-memfd,id=mem,size={c['ram_mb']}M,share=on", "-numa", "node,memdev=mem"]
             if c.get("kind") == "docker" else []),           # virtiofs potřebuje sdílenou paměť
           "-drive", f"if=pflash,format=raw,readonly=on,file={OVMF_CODE}",
           "-drive", f"if=pflash,format=raw,file={STATE_DIR}/{n}_VARS.fd",
           "-drive", f"file={zvol_dev(c)},format=raw,if=none,id=d0,cache=none,aio=native,discard=unmap",
           "-device", "virtio-blk-pci,drive=d0,bootindex=1",
           "-netdev", f"bridge,id=n0,br={BRIDGE}", "-device", f"virtio-net-pci,netdev=n0,mac={c['mac']},romfile=",
           "-device", "virtio-rng-pci", "-device", "virtio-balloon-pci",
           "-chardev", f"socket,id=qga0,path={r}/{n}.qga,server=on,wait=off",
           "-device", "virtio-serial-pci", "-device", "virtserialport,chardev=qga0,name=org.qemu.guest_agent.0",
           "-qmp", f"unix:{r}/{n}.qmp,server=on,wait=off", "-display", "none", "-vga", "none"]
    if c.get("kind") == "docker":                         # prostředí pro aplikace: první nastavení (cloud-init) + složky z NASu
        if os.path.exists(f"{STATE_DIR}/{n}-seed.iso"):
            cmd += ["-drive", f"file={STATE_DIR}/{n}-seed.iso,format=raw,if=virtio,readonly=on"]
        for sh_ in c.get("shares") or []:
            cmd += ["-chardev", f"socket,id=fs-{sh_['tag']},path={r}/{n}-{sh_['tag']}.vfs",
                    "-device", f"vhost-user-fs-pci,chardev=fs-{sh_['tag']},tag={sh_['tag']}"]
    if c.get("usb"):
        cmd += ["-device", "qemu-xhci,id=xhci"]
        for u in c["usb"]:
            cmd += ["-device", f"usb-host,bus=xhci.0,vendorid=0x{u['vid']},productid=0x{u['pid']}"]
    return cmd


def arc_limit():
    """ZFS cache (ARC) jinak zabere skoro celou RAM – s virtuálními stroji ji omezit: RAM − paměť VM − 1,5 GB (min. 1 GB).
    Bez VM zpět na výchozí (0 = automaticky). Platí hned i po restartu (modprobe.d)."""
    vms = [load_conf(f[:-5]) for f in os.listdir(CONF_DIR) if f.endswith(".json")] if os.path.isdir(CONF_DIR) else []
    total = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    limit = max(1 << 30, total - sum(c["ram_mb"] << 20 for c in vms) - (1536 << 20)) if vms else 0
    conf = "/etc/modprobe.d/zz-archa-nas-arc.conf"
    if limit:
        with open(conf, "w") as f:
            f.write(f"# Holbox NAS: virtuální stroje – omezení ZFS cache (ARC)\noptions zfs zfs_arc_max={limit}\n")
    elif os.path.exists(conf):
        os.remove(conf)
    try:
        with open("/sys/module/zfs/parameters/zfs_arc_max", "w") as f:
            f.write(str(limit))
    except OSError:
        pass


def run(n):
    arc_limit()
    c = load_conf(n)
    if not os.path.exists(QEMU) or not os.path.exists(OVMF_CODE) or (c.get("kind") == "docker" and not os.path.exists(VIRTIOFSD)):
        try:                                                         # např. nedokončená obnova ze zálohy → doinstalovat
            ensure_deps(["virtiofsd"] if c.get("kind") == "docker" else [])
        except Exception as e:
            event("bad", f"{c.get('title', n)} nejde spustit – chybí programy pro virtualizaci",
                  f"Nepodařilo se je doinstalovat ({str(e)[:200]}). Je NAS připojený k internetu? Pak klikni na Zkusit znovu spustit.")
            print(f"chybí QEMU/UEFI a doinstalace selhala: {e}", file=sys.stderr)
            return 1
    bridge_conf()
    if not os.path.isdir(f"/sys/class/net/{BRIDGE}/bridge"):      # bez mostu by qemu jen spadlo s nesrozumitelnou chybou
        event("bad", f"{c.get('title', n)} nejde spustit – chybí síť pro virtuální stroje",
              "Na stránce Aplikace klikni na Připravit síť (most) a pak aplikaci spusť.")
        print("chybí síťový most br0 – Aplikace → Připravit síť", file=sys.stderr)
        return 1
    save_json(f"{STATE_DIR}/{n}-running.json", {k: c.get(k) for k in ("ram_mb", "cpus", "usb")})   # s čím VM běží
    os.makedirs(RUN_DIR, exist_ok=True)
    for s in ("qmp", "qga"):
        if os.path.exists(f"{RUN_DIR}/{n}.{s}"):
            os.remove(f"{RUN_DIR}/{n}.{s}")
    if c.get("kind") == "docker":
        start_virtiofs(n, c)
    cmd = qemu_cmd(n, c)
    os.execv(cmd[0], cmd)


def start_virtiofs(n, c):
    """Pro každou složku z NASu jeden virtiofsd (zůstává v cgroupě jednotky VM – systemd ho při vypnutí ukončí).
    Cokoli VM zapíše, patří na NASu uživateli nas a skupině archa-users (jako ze Samby); uvnitř VM vypadá vše
    jako soubory uživatele 1000. Složka „jen pro čtení“ má --readonly už ve virtiofsd."""
    import grp
    import pwd
    uid, gid = pwd.getpwnam(NAS_UID).pw_uid, grp.getgrnam(NAS_GID).gr_gid
    for x in c.get("shares") or []:
        sock = f"{RUN_DIR}/{n}-{x['tag']}.vfs"
        if os.path.exists(sock):
            os.remove(sock)
        path = sh("zfs", "get", "-H", "-o", "value", "mountpoint", x["dataset"], check=False).strip()
        if not path.startswith("/") or not os.path.isdir(path):
            print(f"složka {x['dataset']} není připojená – vynechávám", file=sys.stderr)
            continue
        subprocess.Popen([VIRTIOFSD, f"--socket-path={sock}", f"--shared-dir={path}", "--sandbox=namespace",
                          "--cache=auto", "--xattr", *(["--readonly"] if x.get("ro") else []),
                          f"--translate-uid=squash-guest:0:{uid}:4294967295", f"--translate-gid=squash-guest:0:{gid}:4294967295",
                          "--translate-uid=squash-host:0:1000:4294967295", "--translate-gid=squash-host:0:1000:4294967295"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        for _ in range(50):
            if os.path.exists(sock):
                break
            time.sleep(0.1)
    c["shares"] = [x for x in c.get("shares") or [] if os.path.exists(f"{RUN_DIR}/{n}-{x['tag']}.vfs")]


def qmp(n, execute, args=None, timeout=5):
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(timeout)
    s.connect(f"{RUN_DIR}/{n}.qmp")
    f = s.makefile("rw")
    f.readline()                                           # pozdrav
    for cmd in ({"execute": "qmp_capabilities"}, {"execute": execute, **({"arguments": args} if args else {})}):
        f.write(json.dumps(cmd) + "\n")
        f.flush()
        while True:
            r = json.loads(f.readline())
            if "return" in r or "error" in r:
                break
    s.close()
    return r


def qga(n, execute, args=None, timeout=3):
    """qemu-guest-agent v HAOS: guest-sync, pak příkaz. None = agent neodpovídá (VM ještě startuje)."""
    try:
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(timeout)
        s.connect(f"{RUN_DIR}/{n}.qga")
        f = s.makefile("rw")
        sid = int(time.time()) % 100000
        f.write(json.dumps({"execute": "guest-sync", "arguments": {"id": sid}}) + "\n")
        f.flush()
        while json.loads(f.readline()).get("return") != sid:
            pass
        f.write(json.dumps({"execute": execute, **({"arguments": args} if args else {})}) + "\n")
        f.flush()
        r = json.loads(f.readline())
        s.close()
        return r.get("return")
    except (OSError, ValueError):
        return None


STOP_FAST = RUN_DIR + "/stop-timeout"        # kritické vypnutí (UPS: slabá baterie / FSD) – kratší limit, zapisuje ups.py


def stop_limit():
    """Limit řádného vypnutí VM: 120 s, při kritickém vypnutí kvůli UPS kratší (soubor STOP_FAST, max. 10 min starý)."""
    try:
        if time.time() - os.path.getmtime(STOP_FAST) < 600:
            return max(5, min(120, int(open(STOP_FAST).read().strip())))
    except (OSError, ValueError):
        pass
    return 120


def stop(n, pid=None):
    """Řádné vypnutí (ACPI), po 120 s (při kritickém stavu UPS dřív) natvrdo. Volá ExecStop – systemd pak čeká na konec QEMU."""
    pid = pid or int(os.environ.get("MAINPID") or 0)
    # nejdřív přes agenta v HAOS (spolehlivější než ACPI, které HAOS při startu ignoruje), ACPI jako záloha
    if qga(n, "guest-ping", timeout=3) is not None:
        qga(n, "guest-shutdown", {"mode": "powerdown"}, timeout=5)
    try:
        qmp(n, "system_powerdown")
    except (OSError, ValueError):
        return 0
    end = time.time() + stop_limit()
    while pid and os.path.exists(f"/proc/{pid}") and time.time() < end:
        time.sleep(1)
    if pid and os.path.exists(f"/proc/{pid}"):
        try:
            qmp(n, "quit")
        except (OSError, ValueError):
            pass
    return 0


def poststop(n):
    """Pád VM → jedno upozornění za 30 min (systemd zkouší znovu spustit, zvoneček se nesmí zaplavit)."""
    mark = f"{STATE_DIR}/{n}-lastfail"
    if os.environ.get("SERVICE_RESULT", "success") != "success" and \
            time.time() - (os.path.getmtime(mark) if os.path.exists(mark) else 0) > 1800:
        os.makedirs(STATE_DIR, exist_ok=True)
        open(mark, "w").close()
        try:
            title = load_conf(n)["title"]
        except (OSError, ValueError, KeyError):
            title = n
        event("bad", f"{title} neočekávaně skončil", "Virtuální stroj se ukončil s chybou – NAS ho zkusí znovu spustit.")
    return 0


def guest_ip(n, c):
    ifs = qga(n, "guest-network-get-interfaces") or []
    for i in ifs:
        if (i.get("hardware-address") or "").lower() == c["mac"].lower():
            for a in i.get("ip-addresses", []):
                if a.get("ip-address-type") == "ipv4":
                    return a["ip-address"]
    m = re.search(r"^(\d+\.\d+\.\d+\.\d+) .*lladdr " + re.escape(c["mac"].lower()),
                  sh("ip", "-4", "neigh", "show", check=False), re.M)
    return m.group(1) if m else ""


def status(n):
    c0 = json.load(open(conf_path(n))) if os.path.exists(conf_path(n)) else {}
    out = {"installed": bool(c0.get("installed"))}            # konfigurace vzniká už na začátku instalace
    try:
        out["install"] = json.load(open(f"{STATE_DIR}/{n}-install.json"))
    except (OSError, ValueError):
        out["install"] = None
    lu = sh("systemctl", "list-units", "--all", "--plain", "--no-legend", "--full", f"archa-vm-install-{n}.service", check=False).split()
    out["installing"] = len(lu) >= 3 and lu[2] in ("active", "activating")   # ne is-active – dočasná jednotka plní journal
    if not out["installed"]:
        return out
    c = load_conf(n)
    out["conf"] = c
    # disk VM zmizel (pool smazán / odpojen, zvol smazán) → web nabídne odebrat a nainstalovat znovu, ne „Spustit“
    if not sh("zfs", "list", "-H", "-o", "name", c["zvol"], check=False).strip():
        pool = c["zvol"].split("/")[0]
        out["disk_missing"] = True
        out["pool_present"] = bool(sh("zpool", "list", "-H", "-o", "name", pool, check=False).strip())
    out["state"] = sh("systemctl", "is-active", unit(n), check=False).strip()
    try:
        out["action"] = json.load(open(f"{STATE_DIR}/{n}-action.json"))   # poslední start/stop/restart z webu
        if not -60 < time.time() - out["action"]["t"] < 900:           # staré, nebo „z budoucnosti“ (posun hodin)
            out["action"] = None
    except (OSError, ValueError, KeyError, TypeError):
        out["action"] = None
    out["enabled"] = sh("systemctl", "is-enabled", unit(n), check=False).strip() == "enabled"
    pid = int(sh("systemctl", "show", "-p", "MainPID", "--value", unit(n), check=False).strip() or 0)
    if pid:
        try:
            import psutil
            pr = psutil.Process(pid)
            out["cpu"] = round(pr.cpu_percent(interval=0.4) / max(1, c["cpus"]), 1)
            out["rss"] = pr.memory_info().rss
            out["since"] = int(pr.create_time())
        except Exception:
            pass
        out["ip"] = guest_ip(n, c)
        out["agent"] = qga(n, "guest-ping", timeout=2) is not None
        out["ha_ready"], out["url"] = False, ""             # webové rozhraní HA odpovídá (port jde v HA změnit)
        port = c.get("ha_port") or 8123
        for p in (dict.fromkeys((port, 8123, 80, 443, 8443)) if c.get("kind") != "docker" else ()):
            if not out["ip"]:
                break
            try:
                socket.create_connection((out["ip"], p), timeout=1).close()
            except OSError:
                continue
            out["ha_ready"] = True
            out["url"] = ("https://" if p in (443, 8443) else "http://") + out["ip"] + ("" if p in (80, 443) else f":{p}")
            if p != c.get("ha_port"):
                c["ha_port"] = p                             # příště zkusit nejdřív tenhle
                save_json(conf_path(n), c)
            break
        try:
            ran = json.load(open(f"{STATE_DIR}/{n}-running.json"))
            out["restart_needed"] = ran != {k: c.get(k) for k in ("ram_mb", "cpus", "usb")}
        except (OSError, ValueError):
            out["restart_needed"] = False
    used = sh("zfs", "get", "-Hp", "-o", "value", "logicalreferenced,volsize", c["zvol"], check=False).split()
    out["disk"] = {"used": int(used[0]), "size": int(used[1])} if len(used) == 2 else None
    out["snapshots"] = snapshots(c)
    return out


# ---------------------------------------------------------------- snapshoty

def snapshots(c):
    out = []
    for line in sh("zfs", "list", "-Hp", "-t", "snapshot", "-o", "name,creation,used", "-s", "creation", c["zvol"],
                   check=False).splitlines():
        name, created, used = line.split("\t")
        out.append({"snap": name.split("@", 1)[1], "created": int(created), "used": int(used)})
    return out


def snap(n, kind="auto"):
    """Snapshot disku VM; disk HA se na chvíli zmrazí (guest-agent), aby databáze byla v pořádku."""
    c = load_conf(n)
    frozen = qga(n, "guest-fsfreeze-freeze", timeout=10) is not None
    tried = qga(n, "guest-ping", timeout=3) is not None or frozen    # agent běží → freeze mohl proběhnout i po timeoutu
    try:
        name = f"{c['zvol']}@{SNAP_PREFIX}{kind}-{time.strftime('%Y%m%d-%H%M%S')}"
        sh("zfs", "snapshot", name)
    finally:
        if frozen or tried:
            qga(n, "guest-fsfreeze-thaw", timeout=10)
    if kind == "auto":
        autos = [s["snap"] for s in snapshots(c) if s["snap"].startswith(SNAP_PREFIX + "auto-")]
        for s in autos[:-SNAP_KEEP]:
            sh("zfs", "destroy", f"{c['zvol']}@{s}", check=False)
    return name


def snap_all():
    for f in sorted(os.listdir(CONF_DIR)) if os.path.isdir(CONF_DIR) else []:
        if f.endswith(".json"):
            n = f[:-5]
            try:
                if load_conf(n).get("snapshots", True):
                    snap(n, "auto")
            except Exception as e:
                event("warn", f"Snapshot virtuálního stroje {n} selhal", str(e)[:200])
    return 0


def snap_del(n, s):
    """Smazání snapshotu disku VM – jen vlastních (archa-vm-…); snapshoty záloh si spravuje zálohování."""
    c = load_conf(n)
    if s not in [x["snap"] for x in snapshots(c)]:
        raise RuntimeError("neznámý snapshot")
    if not s.startswith(SNAP_PREFIX):
        raise RuntimeError("tento snapshot patří záloze – smaže ho zálohování samo")
    sh("zfs", "destroy", f"{c['zvol']}@{s}")
    return 0


def snap_del_auto(n):
    """Všechny automatické snapshoty (např. po vypnutí automatických snapshotů zůstanou navždy)."""
    c = load_conf(n)
    for x in snapshots(c):
        if x["snap"].startswith(SNAP_PREFIX + "auto-"):
            sh("zfs", "destroy", f"{c['zvol']}@{x['snap']}", check=False)
    return 0


def rollback(n, s):
    """Návrat disku VM ke snapshotu: vypnout → zfs rollback → spustit (byla-li zapnutá). Průběh pro web zapisuje
    do <n>-action.json (action=rollback, phase stop/rollback/start/done/failed) – web podle toho kreslí kroky."""
    act = f"{STATE_DIR}/{n}-action.json"
    t0 = int(time.time())
    def phase(ph, **kw):
        tmp = act + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"action": "rollback", "t": t0, "phase": ph, "pt": int(time.time()), **kw}, f)
        os.chmod(tmp, 0o644)
        os.replace(tmp, act)
    try:
        c = load_conf(n)
        need_snap = [x["snap"] for x in snapshots(c)]
        if s not in need_snap:
            raise RuntimeError("neznámý snapshot")
        was = sh("systemctl", "is-active", unit(n), check=False).strip() == "active"
        phase("stop", restart=was)
        sh("systemctl", "stop", unit(n), timeout=200)
        phase("rollback", restart=was)
        sh("zfs", "rollback", "-r", f"{c['zvol']}@{s}")
        if was:
            phase("start", restart=True)
            sh("systemctl", "reset-failed", unit(n), check=False)
            sh("systemctl", "start", unit(n))
        else:
            phase("done", restart=False)
    except Exception as e:  # noqa – chyba se ukáže v průběhu na webu
        phase("failed", restart=False, msg=str(e)[-300:])
        raise
    return 0


def uninstall(n, data):
    c = load_conf(n)
    sh("systemctl", "disable", "--now", unit(n), check=False, timeout=200)
    sh("systemctl", "reset-failed", unit(n), check=False)          # nová instalace nesmí narazit na zámek po pádech
    if data:
        sh("zfs", "destroy", "-r", c["zvol"], check=False)
    for f in (conf_path(n), f"{STATE_DIR}/{n}_VARS.fd", f"{STATE_DIR}/{n}-install.json", f"{STATE_DIR}/{n}-seed.iso",  # i stav staré instalace
              f"{STATE_DIR}/{n}-action.json", f"{STATE_DIR}/{n}-running.json", f"{STATE_DIR}/{n}-lastfail"):
        if os.path.exists(f):
            os.remove(f)
    arc_limit()
    return 0


def apt_get(*args, timeout=1800, check=True):
    """apt-get s čekáním na zámek: DPkg::Lock::Timeout hlídá jen zámek dpkg, ne /var/lib/apt/lists/lock
    (apt-get update jiného procesu – kontrola aktualizací po startu, denní apt). Po obnově zálohy na čerstvé
    instalaci tak dřív doinstalace QEMU hned selhala (4.11.2026, .192). Čeká až 15 min."""
    end = time.time() + 900
    while True:
        p = subprocess.run(["apt-get", "-o", "DPkg::Lock::Timeout=600", *args], capture_output=True, text=True,
                           timeout=timeout, env=ENV)
        err = (p.stderr or p.stdout).strip()
        if p.returncode and ("/lock" in err or "lock-frontend" in err) and time.time() < end:   # nezávisle na jazyce
            time.sleep(10)
            continue
        if check and p.returncode:
            raise RuntimeError(err[-400:] or f"apt-get skončil kódem {p.returncode}")
        return p.returncode


def ensure_deps(extra=()):
    missing = [p for p in (*DEPS, *extra) if subprocess.run(["dpkg-query", "-W", "-f=${Status}", p], capture_output=True,
                                                  text=True).stdout != "install ok installed"]
    if missing:
        opts = ["-y", "--no-install-recommends"]
        if apt_get(*opts, "install", *missing, check=False):
            apt_get("update", timeout=900)
            apt_get(*opts, "install", *missing)


def restore(n):
    """Po obnově nastavení ze zálohy (nová instalace NASu): disk VM je v naimportovaném poolu, nastavení
    obnovil pomocník → doinstalovat virtualizaci a spustit (když je síťový most a VM se má spouštět sama)."""
    c = load_conf(n)
    title = c.get("title", n)
    try:
        ensure_deps(["virtiofsd"] if c.get("kind") == "docker" else [])
        bridge_conf()                               # qemu-bridge-helper smí na most NASu (jinak VM nenaběhne)
        vars_ = f"{STATE_DIR}/{n}_VARS.fd"
        if not os.path.exists(vars_):               # záloha bez UEFI paměti / ruční obnova → čistá paměť (HAOS najde zavaděč sám)
            os.makedirs(STATE_DIR, exist_ok=True)
            shutil.copyfile(OVMF_VARS, vars_)
    except Exception as e:
        event("bad", f"{title}: obnova se nedokončila", f"Programy pro virtualizaci se nepodařilo nainstalovat ({e}). Zkus to znovu později (je potřeba internet).")
        return 1
    if not os.path.isdir(f"/sys/class/net/{BRIDGE}/bridge"):
        event("warn", f"{title} obnoven – zbývá síť", "Na stránce Aplikace připrav síť pro virtuální stroje (most) a pak ho spusť.")
        return 0
    if c.get("autostart"):
        subprocess.run(["systemctl", "reset-failed", unit(n)], capture_output=True)
        subprocess.run(["systemctl", "enable", "--now", unit(n)], capture_output=True)
    event("ok", f"{title} obnoven ze zálohy", "Běží ze svého původního disku v poolu – nastavení i data zůstala.")
    return 0


def main(a):
    cmd, n = a[0], (a[1] if len(a) > 1 else "")
    if cmd == "snap-all":
        return snap_all()
    if not re.match(r"^[a-z][a-z0-9-]{1,30}$", n):
        print("neplatný název", file=sys.stderr)
        return 2
    if cmd == "install":
        return install(n)
    if cmd == "restore":
        return restore(n)
    if cmd == "run":
        return run(n)
    if cmd == "stop":
        return stop(n)
    if cmd == "poststop":
        return poststop(n)
    if cmd == "status":
        print(json.dumps(status(n)))
        return 0
    if cmd == "snap":
        print(snap(n, "rucni"))
        return 0
    if cmd == "rollback":
        return rollback(n, a[2])
    if cmd == "snap-del":
        return snap_del(n, a[2])
    if cmd == "snap-del-auto":
        return snap_del_auto(n)
    if cmd == "uninstall":
        return uninstall(n, len(a) > 2 and a[2] == "data")
    print("neznámý příkaz", file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)
