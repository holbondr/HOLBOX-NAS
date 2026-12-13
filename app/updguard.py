#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – kontrola po aktualizaci (jen root): návrat na předchozí verzi Holbox NAS.

pre             před instalací (jednotka archa-nas-update): uloží balíček běžící verze do VERSIONS
verify          po instalaci: nová verze musí naběhnout (web, pomocník, stránka) – jinak se sama vrátí předchozí
rollback [VER]  ruční návrat (web → Aktualizace → Návrat zpět, konzole: holbox-nas-rollback); bez VER = předchozí verze
check           ruční kontrola běžící verze (služby, web, stránky správy po přihlášení)
list            uložené verze (JSON)

Vrací se jen program Holbox NAS; data v poolech, nastavení ani balíčky Debianu se nemění. Jádro a ZFS hlídá kernelcheck.py."""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

PKG = "archa-nas"
STATE_DIR = "/var/lib/archa-nas"
VERSIONS = f"{STATE_DIR}/versions"                # web čte (seznam na stránce Aktualizace)
GUARD = f"{STATE_DIR}/update-guard.json"
EVENTS_IN = f"{STATE_DIR}/events-in.jsonl"
CACHE = "/var/cache/apt/archives"
KEEP = 3
SERVICES = ("mininas.service", "archa-nas-helper.service")
VER_RE = re.compile(r"^\d+(\.\d+){1,3}$")


def log(msg):
    print(f"=== {time.strftime('%F %T')} {msg}", flush=True)


def installed():
    p = subprocess.run(["dpkg-query", "-W", "-f", "${Version}", PKG], capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else ""


def vkey(v):
    return [int(x) for x in v.split(".")]


def stored():
    out = []
    for f in os.listdir(VERSIONS) if os.path.isdir(VERSIONS) else []:
        m = re.match(rf"^{PKG}_(.+)_all\.deb$", f)
        if m and VER_RE.match(m.group(1)):
            out.append({"version": m.group(1), "saved": int(os.path.getmtime(os.path.join(VERSIONS, f)))})
    return sorted(out, key=lambda x: vkey(x["version"]), reverse=True)


def deb_of(v):
    return os.path.join(VERSIONS, f"{PKG}_{v}_all.deb")


def keep(v, protect=()):
    """Uložit balíček verze v (z mezipaměti apt) a nechat jen posledních KEEP verzí.
    protect = verze, které se nesmažou ani nad limit (ta, na kterou se případně vracíme, a právě běžící)."""
    if not v or not VER_RE.match(v):
        return False
    os.makedirs(VERSIONS, mode=0o755, exist_ok=True)
    if not os.path.exists(deb_of(v)):
        src = os.path.join(CACHE, f"{PKG}_{v}_all.deb")
        if not os.path.exists(src):                 # není v mezipaměti apt (např. první aktualizace po instalaci) → z repozitáře
            import tempfile
            tmp = tempfile.mkdtemp(prefix="archa-ver-")
            try:
                subprocess.run(["apt-get", "download", f"{PKG}={v}"], cwd=tmp, capture_output=True, timeout=300)
                got = os.path.join(tmp, f"{PKG}_{v}_all.deb")
                if not os.path.exists(got):
                    return False
                shutil.copy2(got, deb_of(v) + ".part")
            except (OSError, subprocess.SubprocessError):
                return False
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
            src = None
        if src:
            shutil.copy2(src, deb_of(v) + ".part")
        os.chmod(deb_of(v) + ".part", 0o644)
        os.replace(deb_of(v) + ".part", deb_of(v))
    keepset = {v, installed()} | set(protect or ())
    extra = [x for x in stored() if x["version"] not in keepset]
    for x in extra[max(0, KEEP - len([y for y in stored() if y["version"] in keepset])):]:
        try:
            os.remove(deb_of(x["version"]))
        except OSError:
            pass
    return True


def event(level, title, text=""):
    try:
        with open(EVENTS_IN, "a") as f:
            f.write(json.dumps({"src": "update", "level": level, "title": title, "text": text, "t": int(time.time())},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass


HEALTH_TOKEN = "/run/archa-nas-health.token"
PROBE_SINCE = "1.25.11"                            # starší verze klíč kontroly neznají → u nich jen úvodní stránka
# stránky správy, které po přihlášení zkouší (jen čtení; volají pomocníka jako uživatel archa – tak se chytí
# i chyba typu „nepovolený příkaz“, kterou úvodní stránka neukáže)
PAGES = ("/api/overview", "/api/storage", "/api/disks/health", "/api/usage", "/api/datasets", "/api/shares",
         "/api/users", "/api/snapshots", "/api/backup", "/api/apps", "/api/net", "/api/events",
         "/api/update/rollback", "/api/system/states", "/api/telegram", "/api/mail", "/api/2fa", "/api/tls",
         "/api/update", "/api/power", "/api/about", "/api/audit", "/api/pools/labels", "/api/pool/importable",
         "/api/ups", "/api/iscsi", "/api/links", "/api/cfgpool")
# stránky přidané později – starší verze (návrat zpět) je nemají, tak se u nich nezkouší
PAGE_SINCE = {"/api/ups": "1.27.0", "/api/iscsi": "1.28.0", "/api/update": "1.28.5", "/api/power": "1.28.5",
              "/api/about": "1.28.5", "/api/audit": "1.28.5", "/api/pools/labels": "1.28.5", "/api/pool/importable": "1.28.5",
              "/api/links": "1.67.0", "/api/cfgpool": "1.69.0"}


def probe_pages(version=None):
    """Stránky správy jako přihlášený (jednorázový klíč, jen 127.0.0.1:8080). Vrací seznam chyb.
    version = zkoušená verze: stránky, které přibyly až později, se u ní nezkouší."""
    import secrets
    tok = secrets.token_hex(32)
    tmp = HEALTH_TOKEN + ".part"
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o640)
        with os.fdopen(fd, "w") as f:
            f.write(tok)
        shutil.chown(tmp, "root", "archa")         # /run smí zapsat jen root; web (archa) jen čte
        os.replace(tmp, HEALTH_TOKEN)
    except (OSError, LookupError) as e:
        return [f"klíč kontroly po aktualizaci nejde zapsat ({e})"]
    bad = []
    try:
        for p in PAGES:
            if version and p in PAGE_SINCE:
                try:
                    if vkey(version) < vkey(PAGE_SINCE[p]):
                        continue
                except ValueError:
                    pass
            req = urllib.request.Request("http://127.0.0.1:8080" + p, headers={"X-Archa-Health": tok})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    data = json.loads(r.read(5_000_000) or b"null")
                if isinstance(data, dict) and data.get("error"):
                    bad.append(f"{p}: {str(data['error'])[:100]}")
            except urllib.error.HTTPError as e:
                try:
                    msg = json.loads(e.read(20000)).get("error", "")
                except Exception:
                    msg = ""
                bad.append(f"{p}: {e.code} {str(msg)[:100]}".strip())
            except Exception as e:
                bad.append(f"{p}: {str(e)[:100]}")
    finally:
        try:
            os.remove(HEALTH_TOKEN)
        except OSError:
            pass
    return bad


def healthy(timeout=120, pages=False):
    """Naběhla verze? Služby běží, web vrací stránku správy (přímo i přes nginx) a s pages=True
    fungují i stránky správy po přihlášení."""
    import ssl
    ctx = ssl._create_unverified_context()
    end, why = time.time() + timeout, "nezačalo"
    while time.time() < end:
        bad = [s for s in SERVICES if subprocess.run(["systemctl", "is-active", "--quiet", s]).returncode]
        if bad:
            why = "neběží " + ", ".join(bad)
        else:
            try:
                for url, c in (("http://127.0.0.1:8080/", None), ("https://127.0.0.1/", ctx)):
                    with urllib.request.urlopen(url, timeout=5, context=c) as r:
                        body = r.read(200000)
                        low = body.lower()                   # název (i z doby před přejmenováním) – nápis H◉LB◉X má písmena rozdělená plotnami
                        if r.status != 200 or not (b"holbox" in low or b"archa" in low):
                            raise ValueError(f"{url} nevrací stránku správy")
            except Exception as e:
                why = f"web neodpovídá ({str(e)[:120]})"
                time.sleep(3)
                continue
            if not pages:
                return True, ""
            bad = probe_pages(pages if isinstance(pages, str) else None)
            if not bad:
                return True, ""
            why = f"nefungují stránky správy – {'; '.join(bad[:3])}" + (f" (+{len(bad) - 3} dalších)" if len(bad) > 3 else "")
            if time.time() + 15 > end:                  # stránky se zkouší ještě jednou po chvíli (pomalý start)
                break
            time.sleep(10)
            continue
        time.sleep(3)
    return False, why


def probes(v):
    """Umí verze v klíč kontroly (zkoušení stránek po přihlášení)? Vrací verzi (pro výběr stránek) nebo False."""
    try:
        return v if vkey(v) >= vkey(PROBE_SINCE) else False
    except (ValueError, TypeError):
        return False


def install(v):
    log(f"instaluji {PKG} {v}")
    p = subprocess.run(["dpkg", "-i", "--force-confold", deb_of(v)], capture_output=True, text=True)
    print((p.stdout + p.stderr)[-3000:], flush=True)
    return p.returncode == 0


def save_state(**kw):
    try:
        with open(GUARD, "w") as f:
            json.dump(dict(kw, t=int(time.time())), f)
        os.chmod(GUARD, 0o644)
    except OSError:
        pass


def cmd_pre():
    v = installed()
    be = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bootenv.py")
    if os.path.exists(be):                          # systém na ZFS: stav celého systému před aktualizací
        subprocess.run(["/usr/bin/python3", be, "snapshot", f"před aktualizací (Holbox NAS {v})"], capture_output=True)
    ok = keep(v)
    save_state(phase="pre", frm=v)
    log(f"kontrola po aktualizaci: běžící verze {v} " + ("uložena pro případný návrat" if ok else "není v mezipaměti – návrat na ni nepůjde"))
    return 0


def cmd_verify():
    st = json.load(open(GUARD)) if os.path.exists(GUARD) else {}
    frm, new = st.get("frm", ""), installed()
    if not frm or new == frm:
        save_state(phase="done", frm=frm, to=new, result="beze změny")
        return 0
    keep(new, protect=(frm,))
    log(f"kontrola po aktualizaci: ověřuji, že {new} naběhla" + (" (i stránky správy po přihlášení)…" if probes(new) else "…"))
    ok, why = healthy(pages=probes(new))
    if ok:
        log(f"kontrola po aktualizaci: verze {new} běží správně")
        save_state(phase="done", frm=frm, to=new, result="ok")
        return 0
    log(f"kontrola po aktualizaci: verze {new} nefunguje správně ({why}) – vracím {frm}")
    if not os.path.exists(deb_of(frm)) or not install(frm):
        save_state(phase="done", frm=frm, to=new, result="selhalo", why=why)
        event("bad", f"Aktualizace Holbox NAS {new} se nepovedla", f"{why}. Návrat na {frm} nebyl možný – připoj se ke konzoli NASu.")
        return 1
    try:                                            # nepovedenou verzi nenabízet k návratu
        os.remove(deb_of(new))
    except OSError:
        pass
    ok2, why2 = healthy(90, pages=probes(frm))
    save_state(phase="done", frm=frm, to=new, result="vráceno" if ok2 else "selhalo", why=why)
    event("bad" if not ok2 else "warn", f"Aktualizace Holbox NAS {new} se nepovedla – vrácena verze {frm}",
          f"Nová verze nefunguje správně ({why}). NAS se sám vrátil na předchozí verzi" + ("." if ok2 else f", ale ani ta nenaběhla ({why2})."))
    log(f"kontrola po aktualizaci: vráceno na {frm}" + ("" if ok2 else f" – ani ta nenaběhla ({why2})"))
    return 0 if ok2 else 1


def cmd_rollback(v=None):
    cur = installed()
    if not v:
        older = [x["version"] for x in stored() if vkey(x["version"]) < vkey(cur)] if cur else []
        if not older:
            print("žádná starší uložená verze")
            return 1
        v = older[0]
    if not VER_RE.match(v) or not os.path.exists(deb_of(v)):
        print(f"verze {v} není uložená")
        return 1
    keep(cur, protect=(v,))
    log(f"ruční návrat {cur} → {v}")
    if not install(v):
        event("bad", f"Návrat na Holbox NAS {v} se nepovedl", "Podrobnosti v průběhu na stránce Aktualizace.")
        return 1
    ok, why = healthy(90, pages=probes(v))
    save_state(phase="done", frm=cur, to=v, result="ruční návrat" if ok else "selhalo", why=why)
    event("warn" if ok else "bad", f"Holbox NAS vrácen na verzi {v}" if ok else f"Holbox NAS {v} po návratu nenaběhl",
          f"Předtím běžela {cur}." + ("" if ok else f" {why}"))
    log("hotovo" if ok else f"verze {v} nenaběhla ({why})")
    return 0 if ok else 1


def main(a):
    if os.geteuid() != 0:
        print("spusť jako root")
        return 2
    if a[:1] == ["pre"]:
        return cmd_pre()
    if a[:1] == ["verify"]:
        return cmd_verify()
    if a[:1] == ["rollback"]:
        return cmd_rollback(a[1] if len(a) > 1 else None)
    if a[:1] == ["check"]:                         # ruční kontrola běžící verze (i před vydáním)
        ok, why = healthy(60, pages=probes(installed()))
        print("OK – web i stránky správy fungují" if ok else f"CHYBA: {why}")
        return 0 if ok else 1
    if a[:1] == ["list"]:
        print(json.dumps({"installed": installed(), "versions": stored()}, ensure_ascii=False))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
