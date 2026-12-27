#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – přístup ke sdíleným složkám přes FTP (šifrované FTPS) a SFTP. Běží jako root (pomocník, systemd).

Server ProFTPD (balíčky proftpd-core, proftpd-mod-crypto, proftpd-mod-vroot) se nainstaluje až při prvním zapnutí
(není v ISO) a běží jako vlastní služba archa-nas-ftp.service s vlastní konfigurací – výchozí proftpd.service Debianu
je zamaskovaná (jinak by se přes FTP mohl přihlásit kterýkoli systémový účet).

Pravidla jsou stejná jako u sdílení pro Windows (Samba):
- přihlašují se uživatelé NASu svým heslem (otisk SHA-512 ukládá pomocník při nastavení hesla – účet nastavený
  před zapnutím FTP si heslo musí nastavit znovu),
- každý vidí jen sdílené složky, ke kterým má přístup, a zapisuje jen tam, kde má „čtení i zápis“
  (kořen je prázdná složka jen pro čtení, složky se do něj promítají modulem mod_vroot),
- soubory patří účtu nas jako u Samby (force user); uživatel s kvótou se přihlásí pod vlastním účtem, aby se soubory
  počítaly jemu (kvóta ZFS počítá podle vlastníka souboru),
- zakázaný účet (i hlídačem ransomwaru) se nepřihlásí, počítač zablokovaný hlídačem se nepřipojí,
- opakované špatné heslo → adresa na hodinu zablokovaná (mod_ban),
- anonymní přístup (jméno anonymous, bez hesla) jen ke složkám, kde ho správce povolí (pole ftp_anon u sdílení), jen přes FTP
  a jen z místní sítě; jiné složky anonym nevidí,
- nešifrované FTP jen po výslovném povolení; SFTP na vlastním portu (22 patří správě systému přes SSH).
Použití: ftp.py apply | gen | status"""
import json
import os
import pwd
import grp
import ipaddress
import re
import subprocess
import sys
import time

SHARES = "/etc/mininas/shares.json"
USERS = "/etc/mininas/users.json"
GROUPS = "/etc/mininas/groups.json"
UQUOTA = "/etc/mininas/userquota.json"
CONFIG = "/etc/mininas/config.json"
HASHES = "/etc/archa-nas/ftp-hashes.json"           # jméno → otisk hesla (crypt SHA-512), jen root
DIR = "/etc/archa-nas/ftp"
CONF = DIR + "/proftpd.conf"
PASSWD = DIR + "/passwd"
GROUPF = DIR + "/group"
HOSTKEYS = DIR + "/hostkeys"
ROOTDIR = "/var/lib/archa-nas/ftp-root"              # prázdný kořen (root 755) – sdílené složky se do něj jen promítají
STATE = "/var/lib/archa-nas/ftp.json"
HLIDAC_STATE = "/var/lib/archa-nas/hlidac.json"
TLS_CRT, TLS_KEY = "/etc/archa-nas/tls.crt", "/etc/archa-nas/tls.key"
UNIT = "archa-nas-ftp.service"
PKGS = ["proftpd-core", "proftpd-mod-crypto", "proftpd-mod-vroot"]
SMB_USER, SMB_GROUP = "nas", "archa-users"
PASV = (50000, 50100)
NAME_RE = re.compile(r"^[^\x00-\x1f\"<>\\/]{1,80}\Z")
ANON = "anonymous"
ANON_MODES = ("ro", "add", "rw")                      # stahovat | + nahrávat (bez mazání a přepsání) | vše
# místní sítě (IPv4 soukromé rozsahy, IPv6 místní); veřejné předpony IPv6 vlastní sítě doplní anon_nets()
LOCAL_NETS = ["127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "::1/128", "fe80::/10", "fc00::/7"]
UNAME_RE = re.compile(r"^[a-z_][a-z0-9_-]{0,31}\Z")
ENV = dict(os.environ, DEBIAN_FRONTEND="noninteractive", LC_ALL="C")


def load_json(p, d):
    try:
        return json.load(open(p))
    except (OSError, ValueError):
        return d


def save_state(**kw):
    s = load_json(STATE, {})
    s.update(kw, t=int(time.time()))
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE + ".tmp", "w") as f:
        json.dump(s, f)
    os.chmod(STATE + ".tmp", 0o644)
    os.replace(STATE + ".tmp", STATE)


def sh(*a, check=True, timeout=120):
    p = subprocess.run(a, capture_output=True, text=True, timeout=timeout, env=ENV)
    if check and p.returncode:
        raise RuntimeError((p.stderr or p.stdout).strip()[-300:] or f"{a[0]} skončil kódem {p.returncode}")
    return p.stdout


def write(path, text, mode):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    old = open(path).read() if os.path.exists(path) else None
    if old == text:
        os.chmod(path, mode)
        return False
    with open(path + ".tmp", "w") as f:
        f.write(text)
    os.chmod(path + ".tmp", mode)
    os.replace(path + ".tmp", path)
    return True


def settings():
    c = load_json(CONFIG, {})
    port = c.get("sftp_port")
    return {"ftp": bool(c.get("ftp_enabled")), "plain": bool(c.get("ftp_plain")), "sftp": bool(c.get("sftp_enabled")),
            "sftp_port": port if isinstance(port, int) and 1024 <= port <= 65535 and port not in range(*PASV) else 2222}


def installed():
    for p in PKGS:
        if subprocess.run(["dpkg-query", "-W", "-f=${Status}", p], capture_output=True, text=True).stdout != "install ok installed":
            return False
    return True


def apt_install():
    # výchozí služba Debianu se nesmí ani na chvíli spustit (přihlásil by se kterýkoli systémový účet) → zamaskovat předem
    sh("systemctl", "mask", "proftpd.service", check=False)
    end = time.time() + 900
    for args in (["install", "-y", "--no-install-recommends", *PKGS], ["update"], ["install", "-y", "--no-install-recommends", *PKGS]):
        while True:
            p = subprocess.run(["apt-get", "-o", "DPkg::Lock::Timeout=600", *args], capture_output=True, text=True, timeout=1800, env=ENV)
            err = (p.stderr or p.stdout).strip()
            if p.returncode and "/lock" in err and time.time() < end:
                time.sleep(10)
                continue
            break
        if args[0] == "install" and p.returncode == 0:
            sh("systemctl", "disable", "--now", "proftpd.service", check=False)
            sh("systemctl", "mask", "proftpd.service", check=False)
            return
    raise RuntimeError("server FTP (ProFTPD) se nepodařilo nainstalovat – je NAS připojený k internetu?")


def smb_flags():
    """Zakázané účty Samby (příznak D – ručně nebo hlídačem ransomwaru)."""
    out = {}
    for line in sh("pdbedit", "-L", "-w", check=False).splitlines():
        f = line.split(":")
        if len(f) > 4:
            out[f[0]] = f[4]
    return out


def our_users():
    try:
        g = grp.getgrnam(SMB_GROUP)
    except KeyError:
        return {SMB_USER}
    return {p.pw_name for p in pwd.getpwall() if p.pw_gid == g.gr_gid} | set(g.gr_mem) | {SMB_USER}


def own_users(acc):
    """Uživatelé s kvótou ve složce, kam přes FTP zapisují → {jméno: uid}. Jejich soubory musí patřit jim (kvóta ZFS
    počítá podle vlastníka); ostatní zapisují jako účet nas."""
    q_ = load_json(UQUOTA, {})
    mnt, out = mounted(), {}
    for d, us in q_.items() if isinstance(q_, dict) else ():
        for u, v in us.items() if isinstance(us, dict) and d in mnt else ():
            if v and u != SMB_USER and any(m == "rw" and p == mnt[d] for p, m in acc.get(u, {}).values()):
                try:
                    out[u] = pwd.getpwnam(u).pw_uid
                except KeyError:
                    pass
    return out


def mounted():
    out = {}
    for l in sh("zfs", "list", "-H", "-o", "name,mountpoint,mounted", "-t", "filesystem").splitlines():
        n, mp, m = l.split("\t")
        if m == "yes" and mp.startswith("/") and mp != "/" and n.split("/")[0] not in ("rpool", "bpool"):
            out[n] = mp
    return out


def access():
    """{uživatel: {název složky: (cesta, "rw"|"ro")}} – stejná pravidla jako sdílení Samba (op_apply_shares)."""
    shares = load_json(SHARES, [])
    users = our_users()
    gl = load_json(GROUPS, [])
    groups = {g["name"]: {m for m in g.get("members") or [] if m in users}
              for g in (gl if isinstance(gl, list) else []) if isinstance(g, dict) and isinstance(g.get("name"), str)}
    mnt = mounted()
    acc = {}
    for s in shares if isinstance(shares, list) else []:
        if not isinstance(s, dict) or not s.get("smb"):
            continue
        name, d = str(s.get("name", "")), str(s.get("dataset", ""))
        if not NAME_RE.match(name) or name.startswith(".") or d not in mnt:
            continue
        ro = bool(s.get("readonly"))
        a = s.get("access") or {}
        if s.get("guest") or a.get("mode") != "custom":
            sel = {u: "rw" for u in users}
        else:
            sel = {u: v for u, v in (a.get("users") or {}).items() if u in users and v in ("rw", "ro")}
            for g, v in (a.get("groups") or {}).items():
                for u in groups.get(g, ()) if v in ("rw", "ro") else ():
                    sel[u] = "rw" if "rw" in (sel.get(u), v) else "ro"
        for u, v in sel.items():
            acc.setdefault(u, {})[name] = (mnt[d], "ro" if ro else v)
    return acc


def anon_shares():
    """Složky s anonymním přístupem: {název: (cesta, "ro"|"add"|"rw")}. Jen pro čtení sdílená složka zůstane jen pro čtení."""
    try:                                                # účet stejného jména založený dřív než tato funkce → anonym se nezapne
        pwd.getpwnam(ANON)
        return {}
    except KeyError:
        pass
    mnt, out = mounted(), {}
    shares = load_json(SHARES, [])
    for s in shares if isinstance(shares, list) else []:
        if not isinstance(s, dict) or s.get("ftp_anon") not in ANON_MODES:
            continue
        name, d = str(s.get("name", "")), str(s.get("dataset", ""))
        if NAME_RE.match(name) and not name.startswith(".") and d in mnt:
            out[name] = (mnt[d], "ro" if s.get("readonly") else s["ftp_anon"])
    return out


def anon_nets(deny=()):
    """Odkud smí anonym: místní rozsahy + veřejná předpona IPv6 vlastní sítě (počítače doma ji mají taky). Počítače
    zablokované hlídačem se z rozsahů vyříznou (ProFTPD u „jen odsud“ vyhodnotí povolení dřív než zákaz)."""
    out = list(LOCAL_NETS)
    for l in sh("ip", "-6", "-o", "addr", "show", "scope", "global", check=False).splitlines():
        m = re.search(r"^\d+:\s+(\S+)\s+inet6\s+(\S+)", l)
        if m and not m.group(1).startswith(("tailscale", "wg", "tun")):
            try:
                n = ipaddress.IPv6Interface(m.group(2)).network
            except ValueError:
                continue
            if n.prefixlen <= 64 and not n.is_private and str(n) not in out:
                out.append(str(n))
    nets = [ipaddress.ip_network(n) for n in out]
    for ip in deny:
        try:
            h = ipaddress.ip_network(ip.removeprefix("::ffff:"))
        except ValueError:
            continue
        nets = [x for n in nets for x in (n.address_exclude(h) if n.version == h.version and h.subnet_of(n) else [n])]
    return [str(n) for n in nets]


LOG_TAG = "HOLBOX-FTP"                  # začátek řádku záznamu změny v deníku (čte hlídač)
HIDDEN_RE = r"^(\.recycle|\.zfs|_holbox_hlidac.*|\.holbox-.*)$"
HIDDEN_DENY = r"(^|/)(\.recycle|\.zfs|_holbox_hlidac[^/]*|\.holbox-[^/]*)(/|$)"


def q(s):
    return '"' + str(s).replace('"', "") + '"'


def tls_lines():
    if not (os.path.exists(TLS_CRT) and os.path.exists(TLS_KEY)):
        return None
    ec = "id-ecPublicKey" in sh("openssl", "x509", "-in", TLS_CRT, "-noout", "-text", check=False)
    kind = "EC" if ec else "RSA"
    return [f"TLSEngine on", f"TLSProtocol TLSv1.2 TLSv1.3", f"TLS{kind}CertificateFile {TLS_CRT}",
            f"TLS{kind}CertificateKeyFile {TLS_KEY}", "TLSOptions NoSessionReuseRequired", "TLSRenegotiate none"]


def hostkeys():
    os.makedirs(HOSTKEYS, mode=0o700, exist_ok=True)
    for t, extra in (("ed25519", []), ("rsa", ["-b", "3072"])):
        k = f"{HOSTKEYS}/{t}"
        if not os.path.exists(k):
            sh("ssh-keygen", "-q", "-t", t, *extra, "-N", "", "-m", "PEM", "-C", "holbox-sftp", "-f", k)
        os.chmod(k, 0o600)
    return [f"{HOSTKEYS}/ed25519", f"{HOSTKEYS}/rsa"]


def tz_posix():
    """Časové pásmo NASu jako řetězec POSIX (konec souboru /etc/localtime, např. CET-1CEST,M3.5.0,M10.5.0/3) – ProFTPD
    po chroot soubory pásem nevidí a časy ve výpisu LIST by byly v UTC."""
    try:
        data = open("/etc/localtime", "rb").read()
        tz = data.rstrip(b"\n").rsplit(b"\n", 1)[-1].decode() if data[:4] == b"TZif" and data[4:5] >= b"2" else ""
    except OSError:
        return ""
    return tz if re.match(r"^[A-Za-z0-9<>+,.:/-]{1,60}\Z", tz) else ""


def blocked_ips():
    """Počítače zablokované hlídačem ransomwaru – na sdílení (smb.conf hosts deny) ani na FTP se nepřihlásí."""
    hst = load_json(HLIDAC_STATE, {})
    return [ip for ip in (hst.get("blocked_ips") or [] if isinstance(hst, dict) else []) if re.match(r"^[0-9a-fA-F.:]{3,45}\Z", str(ip))]


def anon_lines(anon, deny):
    """Blok <Anonymous>. ProFTPD v něm nečte nastavení z <Global>, proto se tu zákazy (koš, snapshoty, odkazy) opakují."""
    out = [f"<Anonymous {ROOTDIR}>", f"  User {ANON}", f"  Group {SMB_USER}", "  AnonRequirePassword off", "  RequireValidShell off",
           "  MaxClients 20", "  MaxClientsPerHost 8", "  Umask 002", "  AllowOverwrite on", "  AllowStoreRestart on",
           "  <Limit LOGIN>", "    Order allow,deny", *[f"    Allow from {n}" for n in anon_nets(deny)], "    DenyAll", "  </Limit>",
           "  <Limit SYMLINK SITE_SYMLINK SITE_CHMOD SITE_CHGRP>", "    DenyAll", "  </Limit>",
           f"  PathDenyFilter {q(HIDDEN_DENY)}",
           '  <Directory "/*">', f"    HideFiles {q(HIDDEN_RE)}", "    <Limit ALL>", "      IgnoreHidden on", "    </Limit>", "  </Directory>"]
    mps = sorted(mounted().values())
    for name, (path, mode) in sorted(anon.items()):
        subs = [""] + [m[len(path):] for m in mps if m.startswith(path + "/")]
        for p in ("/" + name, path, ROOTDIR + "/" + name):
            out.append(f"  <Directory {q(p)}>")
            if mode == "ro":
                out += ["    <Limit WRITE>", "      DenyAll", "    </Limit>"]
            elif mode == "add":                         # jen přidávat: nic nesmazat, nepřejmenovat ani nepřepsat
                out += ["    AllowOverwrite off", "    AllowStoreRestart off",
                        "    <Limit DELE RMD XRMD RNFR RNTO APPE MFMT MFF>", "      DenyAll", "    </Limit>"]
            out.append("  </Directory>")
            for d in [p + "/.recycle"] + [p + sub + "/.zfs" for sub in subs]:
                out += [f"  <Directory {q(d)}>", "    <Limit ALL>", "      DenyAll", "    </Limit>", "  </Directory>"]
    return out + ["</Anonymous>"]


def gen():
    """Vygeneruje konfiguraci, účty a skupiny. Vrací (změněno, {uživatel: [složky]}, [uživatelé bez hesla],
    [uživatelé přihlášení pod vlastním účtem])."""
    st = settings()
    acc = access()
    flags = smb_flags()
    hashes = load_json(HASHES, {})
    nas = pwd.getpwnam(SMB_USER)
    ugid = grp.getgrnam(SMB_GROUP).gr_gid
    ok, nopw = {}, []
    for u in sorted(acc):
        if not UNAME_RE.match(u) or "D" in flags.get(u, "D"):
            continue                                    # bez účtu Samby nebo zakázaný → bez FTP
        h = hashes.get(u)
        if not (isinstance(h, str) and h.startswith("$6$") and ":" not in h):
            nopw.append(u)
            continue
        ok[u] = h
    anon = anon_shares() if st["ftp"] else {}
    os.makedirs(ROOTDIR, exist_ok=True)
    os.chown(ROOTDIR, 0, 0)
    os.chmod(ROOTDIR, 0o755)
    for f in os.listdir(ROOTDIR):                       # kořen musí zůstat prázdný (jen promítnuté složky)
        p = os.path.join(ROOTDIR, f)
        if os.path.isdir(p) and not os.path.islink(p) and not os.listdir(p):
            os.rmdir(p)
    # účet nas (soubory jako ze Samby), kdo má kvótu, pod vlastním účtem; všichni skupiny nas + archa-users
    own = {u: i for u, i in own_users(acc).items() if u in ok}
    pw_text = "".join(f"{u}:{h}:{own.get(u, nas.pw_uid)}:{ugid if u in own else nas.pw_gid}::{ROOTDIR}:/bin/false\n" for u, h in ok.items())
    if anon:                                            # otisk „!“ = heslem (ani přes SFTP) se nepřihlásí, jen blok <Anonymous>
        pw_text += f"{ANON}:!:{nas.pw_uid}:{nas.pw_gid}::{ROOTDIR}:/bin/false\n"
    members = ",".join([*ok, *([ANON] if anon else [])])
    gr_text = f"{SMB_USER}:x:{nas.pw_gid}:{members}\n{SMB_GROUP}:x:{ugid}:{members}\n"
    deny = blocked_ips()
    common = ["AuthOrder mod_auth_file.c", f"AuthUserFile {PASSWD}", f"AuthGroupFile {GROUPF}", "RequireValidShell off",
              "RootLogin off", "UseFtpUsers off", "Umask 002", f"DefaultRoot {ROOTDIR}", "VRootEngine on", "AllowOverwrite on",
              "AllowStoreRestart on",       # FileZilla navazuje přerušené nahrávání (APPE/REST)
              *([f"SetEnv TZ {tz_posix()}", "TimesGMT off"] if tz_posix() else []),   # časy ve výpisu v místním čase
              # MaxLoginAttempts 1: každé špatné heslo ukončí spojení = událost pro mod_ban (i když se klient pokaždé připojí znovu);
              # 5 chyb za 10 min → 30 min blokace; v <Global> + MatchAnyServer, jinak by blokace z FTP neplatila pro SFTP a naopak
              "BanOnEvent MaxLoginAttempts 5/00:10:00 00:30:00", "BanOptions MatchAnyServer",
              "MaxLoginAttempts 1", "TimeoutIdle 1800", "TimeoutNoTransfer 1800", "TimeoutLogin 60",
              "<Limit SYMLINK SITE_SYMLINK>", "  DenyAll", "</Limit>",
              # koš Samby (.recycle/<uživatel> – smazané soubory ostatních), snapshoty (.zfs – souběžné procházení umí
              # shodit ZFS; obnova je v Holboxu) a návnady hlídače (hlídač vidí jen Sambu): přes FTP ani SFTP nic
              f"PathDenyFilter {q(HIDDEN_DENY)}",
              "ExtendedLog syslog:info WRITE,!SFTP holbox",
              '<Directory "/*">', f"  HideFiles {q(HIDDEN_RE)}", "  <Limit ALL>", "    IgnoreHidden on", "  </Limit>", "</Directory>"]
    if deny:
        common += ["<Limit LOGIN>", *[f"  Deny from {ip}" for ip in deny], "</Limit>"]
    for u, sh_ in sorted(acc.items()):
        if u not in ok:
            continue
        common.append(f"<IfUser {u}>")
        common += [f"  VRootAlias {q(path)} {q('/' + name)}" for name, (path, _) in sorted(sh_.items())]
        common.append("</IfUser>")
    if anon:
        common += [f"<IfUser {ANON}>", *[f"  VRootAlias {q(path)} {q('/' + name)}" for name, (path, _) in sorted(anon.items())], "</IfUser>"]
    # zápis: stejná pravidla pro všechny tři podoby cesty (virtuální /Složka, skutečná a uvnitř kořene)
    shares_rw = {}
    for u, sh_ in acc.items():
        if u in ok:
            for name, (path, mode) in sh_.items():
                shares_rw.setdefault((name, path), set())
                if mode == "rw":
                    shares_rw[(name, path)].add(u)
    for (name, path), rw in sorted(shares_rw.items()):
        for p in ("/" + name, path, ROOTDIR + "/" + name):
            common += [f"<Directory {q(p)}>", "  <Limit WRITE SITE_CHMOD>"]
            common += ([f"    AllowUser {','.join(sorted(rw))}"] if rw else []) + ["    DenyAll", "  </Limit>", "</Directory>"]
    # .recycle v kořeni složky, .zfs u složky i u každé vnořené (připojené) podsložky – výslovně pro každou podobu cesty
    # (zástupné znaky v <Directory> SFTP u podsložek nechytí)
    mps = sorted(mounted().values())
    for (name, path), _ in sorted(shares_rw.items()):
        subs = [""] + [m[len(path):] for m in mps if m.startswith(path + "/")]
        for p in ("/" + name, path, ROOTDIR + "/" + name):
            for d in [p + "/.recycle"] + [p + sub + "/.zfs" for sub in subs]:
                common += [f"<Directory {q(d)}>", "  <Limit ALL>", "    DenyAll", "  </Limit>", "</Directory>"]
    tls = tls_lines()
    ftp_on = st["ftp"] and tls is not None
    lines = ["# Generuje Holbox NAS (ftp.py) – neupravovat ručně (Sdílené složky → FTP a SFTP)",
             'ServerName "Holbox NAS"', "ServerType standalone", "DefaultServer on", f"Port {21 if ftp_on else 0}",
             "UseIPv6 on", "User nobody", "Group nogroup", "MaxInstances 50", "PidFile /run/archa-nas-ftp.pid",
             "ScoreboardFile /run/archa-nas-ftp.scoreboard", "UseReverseDNS off", "ServerIdent on \"Holbox NAS\"",
             "DeferWelcome on", "TransferLog none", "WtmpLog off",
             *[f"LoadModule {m}.c" for m in ("mod_ls", "mod_xfer", "mod_vroot", "mod_tls", "mod_sftp", "mod_ban", "mod_ifsession")],
             "BanEngine on", "BanTable /run/archa-nas-ftp.ban",
             f"PassivePorts {PASV[0]} {PASV[1]}",
             # změny (nahrání, smazání, přejmenování, složky) do deníku → hlídač ransomwaru (hlidac.py, ftp_follow)
             f'LogFormat holbox "{LOG_TAG}|%u|%a|%m|%{{protocol}}|%s|%w|%f"', "<Global>", *["  " + l for l in common], "</Global>"]
    if ftp_on:
        lines += [*tls, f"TLSRequired {'off' if st['plain'] else 'on'}"]
        if anon:
            lines += anon_lines(anon, deny)
    if st["sftp"]:
        lines += [f"<VirtualHost 0.0.0.0>", f"  Port {st['sftp_port']}", "  SFTPEngine on",
                  *[f"  SFTPHostKey {k}" for k in hostkeys()], "  SFTPAuthMethods password",
                  "  SFTPOptions IgnoreSFTPSetPerms IgnoreSFTPSetOwners IgnoreSFTPUploadPerms", "  SFTPCompression delayed",
                  "  MaxLoginAttempts 1", "</VirtualHost>"]
    changed = write(PASSWD, pw_text, 0o600)
    changed |= write(GROUPF, gr_text, 0o644)
    changed |= write(CONF, "\n".join(lines) + "\n", 0o644)
    return changed, {u: sorted(acc[u]) for u in ok}, sorted(nopw), sorted(own)


PENDING = "/var/lib/archa-nas/ftp.pending"          # změna během běhu – zapíše pomocník


RANK = {"ro": 0, "add": 1, "rw": 2}


def lost_access(old, new):
    """Ubylo někomu něco (sdílení zrušené, vede na jinou složku, zápis → jen čtení)? Otevřená spojení drží stará práva."""
    for u, sh_ in old.items() if isinstance(old, dict) else ():
        for name, pm in sh_.items() if isinstance(sh_, dict) else ():
            n = (new.get(u) or {}).get(name)
            if not n or n[0] != pm[0] or RANK.get(n[1], 0) < RANK.get(pm[1], 0):
                return True
    return False


def apply(restart=False):
    st = settings()
    want = st["ftp"] or st["sftp"]
    if not want:
        if installed():
            sh("systemctl", "disable", "--now", UNIT, check=False)
        save_state(enabled=False, busy=False, error="")
        return 0
    try:
        save_state(enabled=True, busy=True, error="")
        if not installed():
            apt_install()
        old = load_json(STATE, {})
        old_acc, old_deny = old.get("users") or {}, old.get("deny") or []
        changed, users, nopw, own = gen()
        acc = {u: {n: list(pm) for n, pm in sh_.items()} for u, sh_ in access().items() if u in users}
        anon = anon_shares() if st["ftp"] else {}
        if anon:
            acc[ANON] = {n: list(pm) for n, pm in anon.items()}
        r = subprocess.run(["proftpd", "-t", "-c", CONF], capture_output=True, text=True, env=ENV)
        if r.returncode:
            raise RuntimeError("chyba v nastavení FTP: " + (r.stderr or r.stdout).strip()[-200:])
        # zapínat jen vypnutou: „enable“ pokaždé znovu načte všechny služby (1–2 s) a Přehled na to čeká
        if sh("systemctl", "is-enabled", UNIT, check=False).strip() != "enabled":
            sh("systemctl", "enable", UNIT, check=False)
        # někomu ubyla složka → restart (odpojí i otevřená spojení se starými právy); jinak jen znovu načíst
        # nebo hlídač zablokoval další počítač → restart (odpojí i jeho otevřená spojení)
        deny = blocked_ips()
        lost = any(set(v) - set(users.get(u, [])) for u, v in old_acc.items() if isinstance(v, list)) or bool(set(deny) - set(old_deny))
        lost = lost or lost_access(old.get("acc"), acc)
        lost = lost or own != (old.get("own") or [])      # přibyla / zrušila se kvóta: spojení pod starým účtem odpojit
        active = sh("systemctl", "is-active", UNIT, check=False).strip() == "active"
        if not active or lost or restart:
            sh("systemctl", "restart", UNIT)
        elif changed:
            sh("systemctl", "reload", UNIT)
        tls_ok = tls_lines() is not None
        save_state(enabled=True, busy=False, error="" if tls_ok or not st["ftp"] else "chybí certifikát HTTPS – FTP neběží",
                   users=users, acc=acc, nopw=nopw, deny=deny, own=own, anon={n: pm[1] for n, pm in anon.items()})
        return 0
    except Exception as e:
        save_state(enabled=True, busy=False, error=str(e)[:300])
        return 1


def status():
    s = load_json(STATE, {})
    st = settings()
    out = {**st, "enabled": bool(s.get("enabled")), "error": s.get("error", ""), "installed": installed(),
           "users": s.get("users") or {}, "nopw": s.get("nopw") or [], "anon": s.get("anon") or {}, "pasv": list(PASV)}
    lu = sh("systemctl", "list-units", "--all", "--plain", "--no-legend", "--full", "archa-ftp.service", check=False).split()
    out["busy"] = len(lu) >= 3 and lu[2] in ("active", "activating")
    out["active"] = sh("systemctl", "is-active", UNIT, check=False).strip() == "active"
    out["sessions"] = 0
    if out["active"]:
        try:
            out["sessions"] = sum(1 for l in sh("ftpwho", "-o", "oneline", "-f", "/run/archa-nas-ftp.scoreboard", check=False).splitlines()
                                  if re.match(r"^\s*\d+\s", l))
        except Exception:
            pass
    if os.path.exists(f"{HOSTKEYS}/ed25519.pub"):
        out["fingerprint"] = sh("ssh-keygen", "-l", "-E", "sha256", "-f", f"{HOSTKEYS}/ed25519.pub", check=False).split(" ")[1:2]
        out["fingerprint"] = out["fingerprint"][0] if out["fingerprint"] else ""
    return out


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "apply":
        rc = apply(restart="--restart" in sys.argv)
        for _ in range(5):                              # mezitím přišla další změna → nastavit znovu
            try:
                again = open(PENDING).read().strip()
                os.remove(PENDING)
            except OSError:
                break
            rc = apply(restart=again == "restart")
        sys.exit(rc)
    if cmd == "gen":                                    # ExecStartPre služby: nastavení vždy podle aktuálního stavu
        gen()
        sys.exit(0)
    if cmd == "status":
        print(json.dumps(status()))
        sys.exit(0)
    sys.exit("použití: ftp.py apply | gen | status")
