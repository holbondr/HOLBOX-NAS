#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – HTTPS certifikát od vlastní certifikační autority (CA) NASu (jen root).

Každý NAS má svou CA (/etc/archa-nas/ca.crt + ca.key, 10 let). Uživatel si certifikát CA jednou nainstaluje
do PC/mobilu a prohlížeč pak NASu věří bez varování. Certifikát webu (tls.crt) CA podepisuje na 397 dní
a vydá ho znovu sama, když se změní název nebo IP adresa NASu nebo se blíží konec platnosti.
CA smí podepsat jen jména v domácí síti (name constraints: soukromé IP, název NASu, .local/.lan/.home.arpa/.internal) –
ani únik jejího klíče nedovolí podvrhnout cizí weby.

Starý vlastnoručně podepsaný certifikát (do 1.18.7) se sám nevyměňuje: přepnutí spouští uživatel v Nastavení
(otevřená stránka by jinak se změnou certifikátu přestala komunikovat).

CLI: tlscert.py ensure [--new] (archa-nas-updcheck každou hodinu, postinst) · tlscert.py info"""
import calendar
import ipaddress
import json
import os
import socket
import subprocess
import sys
import tempfile
import time

DIR = "/etc/archa-nas"
CA_CRT, CA_KEY, CA_META = f"{DIR}/ca.crt", f"{DIR}/ca.key", f"{DIR}/ca.json"
CRT, KEY = f"{DIR}/tls.crt", f"{DIR}/tls.key"
LEAF_DAYS = 397                    # Apple/Chrome: certifikát webu nejvýš ~13 měsíců
RENEW_DAYS = 30
PRIVATE = [ipaddress.IPv4Network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10")]
DOMAINS = ["local", "lan", "home.arpa", "internal"]


def sh(*argv, input=None):
    p = subprocess.run(argv, input=input, capture_output=True, text=True, timeout=60)
    if p.returncode:
        raise RuntimeError(f"{argv[0]} {argv[1] if len(argv) > 1 else ''}: {(p.stderr or p.stdout).strip()[-300:]}")
    return p.stdout


def load_meta():
    try:
        return json.load(open(CA_META))
    except (OSError, ValueError):
        return {}


def host():
    return socket.gethostname()


def ips():
    """Soukromé IPv4 adresy NASu (jen ty smí CA podepsat)."""
    out = []
    for a in sh("hostname", "-I").split():
        try:
            ip = ipaddress.IPv4Address(a)
        except ValueError:
            continue
        if any(ip in n for n in PRIVATE) and str(ip) not in out:
            out.append(str(ip))
    return out


def ensure_ca():
    if os.path.exists(CA_CRT) and os.path.exists(CA_KEY):
        return False
    h = host()
    nc = ",".join(["permitted;IP:" + f"{n.network_address}/{n.netmask}" for n in PRIVATE]
                  + [f"permitted;DNS:{d}" for d in [h] + DOMAINS])
    os.makedirs(DIR, mode=0o700, exist_ok=True)
    sh("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-days", "3650",
       "-subj", f"/O=Holbox NAS/CN=Holbox NAS {h} CA", "-keyout", CA_KEY + ".new", "-out", CA_CRT + ".new",
       "-addext", "basicConstraints=critical,CA:TRUE,pathlen:0",
       "-addext", "keyUsage=critical,keyCertSign,cRLSign",
       "-addext", "nameConstraints=critical," + nc)
    os.chmod(CA_KEY + ".new", 0o600)
    os.replace(CA_KEY + ".new", CA_KEY)
    os.replace(CA_CRT + ".new", CA_CRT)
    with open(CA_META, "w") as f:
        json.dump({"host": h, "created": int(time.time())}, f)
    return True


def wanted_names():
    """Jména do certifikátu webu: název (jen pokud ho CA smí – CA vznikla s jiným názvem → jen <název>.local), IP."""
    h, ca_host = host().lower(), str(load_meta().get("host", "")).lower()
    dns = ([h] if h == ca_host else []) + [f"{h}.local"]
    return dns, ips()


def cert_info(path):
    """Údaje certifikátu: jména, konec platnosti, vydavatel (CA NASu / vlastnoruční)."""
    if not os.path.exists(path):
        return None
    t = sh("openssl", "x509", "-in", path, "-noout", "-subject", "-issuer", "-enddate", "-fingerprint", "-sha256",
           "-ext", "subjectAltName", "-nameopt", "RFC2253")
    g = lambda k: next((l.split("=", 1)[1].strip() for l in t.splitlines() if l.startswith(k)), "")
    end = g("notAfter")
    san = next((l.strip() for l in t.splitlines() if "DNS:" in l or "IP Address:" in l), "")
    dns = [x.split(":", 1)[1] for x in san.replace(" ", "").split(",") if x.startswith("DNS:")]
    ipl = [x.split(":", 1)[1] for x in san.replace(" ", "").split(",") if x.startswith("IPAddress:")]
    try:
        exp = calendar.timegm(time.strptime(end.replace(" GMT", ""), "%b %d %H:%M:%S %Y"))
    except ValueError:
        exp = 0
    return {"subject": g("subject"), "issuer": g("issuer"), "expires": exp, "dns": dns, "ips": ipl,
            "sha256": t.split("Fingerprint=", 1)[1].split()[0] if "Fingerprint=" in t else ""}


def signed_by_ca():
    if not (os.path.exists(CRT) and os.path.exists(CA_CRT)):
        return False
    return subprocess.run(["openssl", "verify", "-CAfile", CA_CRT, "-purpose", "sslserver", CRT],
                          capture_output=True).returncode == 0


def issue():
    """Nový klíč + certifikát webu podepsaný CA NASu; nginx si ho načte bez přerušení (reload)."""
    dns, ipl = wanted_names()
    san = ",".join([f"DNS:{d}" for d in dns] + [f"IP:{i}" for i in ipl])
    with tempfile.TemporaryDirectory(dir=DIR) as td:
        k, csr, ext = f"{td}/k.pem", f"{td}/r.csr", f"{td}/ext.cnf"
        with open(ext, "w") as f:
            f.write("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\n"
                    f"subjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\nsubjectAltName={san}\n")
        sh("openssl", "req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
           "-subj", f"/O=Holbox NAS/CN={dns[0]}", "-keyout", k, "-out", csr)
        sh("openssl", "x509", "-req", "-in", csr, "-CA", CA_CRT, "-CAkey", CA_KEY, "-set_serial",
           str(int.from_bytes(os.urandom(15), "big")), "-days", str(LEAF_DAYS), "-sha256", "-extfile", ext, "-out", f"{td}/c.pem")
        os.chmod(k, 0o600)
        os.replace(k, KEY)
        os.replace(f"{td}/c.pem", CRT)
    os.chmod(CRT, 0o644)


def reload_nginx():
    if subprocess.run(["nginx", "-t"], capture_output=True).returncode == 0:
        subprocess.run(["systemctl", "reload", "nginx"], capture_output=True)
    # FTP (FTPS) používá stejný certifikát – načíst nový, jen když služba běží
    subprocess.run(["systemctl", "try-reload-or-restart", "archa-nas-ftp.service"], capture_output=True)


def ensure(switch=False, force=False, reload=True):
    """switch → přepnout i ze starého vlastnoručního certifikátu; force → vydat znovu i platný.
    Bez switch se starý certifikát nemění (jen CA se připraví ke stažení)."""
    new_ca = ensure_ca()
    cur = cert_info(CRT)
    why = None
    if cur is None:
        why = "chybí"
    elif signed_by_ca():
        dns, ipl = wanted_names()
        if force:
            why = "vydat znovu"
        elif not set(dns) <= set(cur["dns"]) or not set(ipl) <= set(cur["ips"]):
            # jen když název/IP v certifikátu chybí; přebývající (odpojený Tailscale, stará IP) nevadí –
            # zbytečná výměna by prohlížeči s výjimkou pro self-signed certifikát přerušila spojení
            why = "změna názvu nebo IP"
        elif cur["expires"] - time.time() < RENEW_DAYS * 86400:
            why = "končí platnost"
    elif switch:
        why = "přepnutí na CA NASu"
    if why:
        issue()
        if reload:
            reload_nginx()
    return {"rc": 0, "new_ca": new_ca, "issued": why}


def info():
    ensure_ca()
    ca = cert_info(CA_CRT)
    return {"ca": ca, "ca_pem": open(CA_CRT).read(), "cert": cert_info(CRT), "by_ca": signed_by_ca(),
            "wanted": dict(zip(("dns", "ips"), wanted_names()))}


def main(a):
    if a[:1] == ["ensure"]:
        r = ensure(switch="--new" in a)
        if r["issued"]:
            print("certifikát webu vydán:", r["issued"])
        return 0
    if a[:1] == ["info"]:
        i = info()
        i.pop("ca_pem")
        print(json.dumps(i, indent=2, ensure_ascii=False))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
