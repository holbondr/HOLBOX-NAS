# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – web: zprávy autorovi a anonymní statistika."""
import json
import os
import psutil
import re
import secrets
import threading
import time
from flask import jsonify, request
from archaweb.core import CONF, CmdError, VERSION, about_system, app, config, load_json, login_required, need, save_json


# ---------------------------------------------------------------- zprávy autorovi (💬 Napsat autorovi)
# Zpráva jde přes HTTPS na holbox.cz/api (Cloudflare); odpověď si NAS vyzvedává sám (bez otevřených portů).
FEEDBACK = "/var/lib/mininas/feedback.json"      # [{thread, secret, t, first, reply, seen, notified, closed}]
FEEDBACK_API = "https://holbox.cz/api"
_fb_lock = threading.Lock()


def nas_id():
    c = config()
    if not c.get("nas_id"):
        c["nas_id"] = secrets.token_hex(8)        # náhodné číslo instalace – jen aby autor poznal zprávy jednoho NASu
        save_json(CONF, c)
    return c["nas_id"]


def cloud_post(path, body, timeout=15):
    import urllib.error
    import urllib.request
    req = urllib.request.Request(FEEDBACK_API + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": f"HolboxNAS/{VERSION}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read()).get("error", "")
        except ValueError:
            msg = ""
        raise CmdError(msg or f"server Holbox NAS odpověděl chybou {e.code}")
    except (OSError, ValueError) as e:
        raise CmdError(f"nepodařilo se spojit se serverem Holbox NAS – je NAS připojený k internetu? ({e})")


def feedback_info():
    """Údaje o systému, které uživatel může přiložit (vidí je předem)."""
    info = {x["name"]: x["ver"] for x in about_system() if x["name"] in ("Holbox NAS", "Systém", "Jádro Linux", "ZFS", "Samba")}
    try:
        cpu = re.search(r"^model name\s*:\s*(.+)$", open("/proc/cpuinfo").read(), re.M)
        info["CPU"] = f"{cpu.group(1).strip() if cpu else '?'} · {os.cpu_count()} vláken"
    except OSError:
        pass
    info["RAM"] = f"{round(psutil.virtual_memory().total / 2**30)} GB"
    try:
        info["Pooly / disky"] = f"{len(pools())} / {len([d for d in disk_info() if not d.get('system')])}"
    except Exception:  # noqa – jen informace
        pass
    info["Jazyk"] = config().get("lang", "")
    return info


def fb_load():
    d = load_json(FEEDBACK, [])
    return d if isinstance(d, list) else []


@app.get("/api/feedback")
@login_required
def api_feedback_list():
    if fb_load() and request.args.get("check") == "1":
        try:
            feedback_check(timeout=6)                # čerstvý stav odpovědí (bez internetu prostě poslední známý)
        except Exception as e:  # noqa
            print("feedback:", e, flush=True)
    all_ = fb_load()
    th = [{k: x.get(k) for k in ("thread", "t", "first", "closed")} | {"new_reply": (x.get("reply") or 0) > (x.get("seen") or 0),
          "replied": bool(x.get("reply"))} for x in reversed(all_) if not x.get("hidden")]
    return jsonify({"threads": th, "total": len(all_), "info": feedback_info()})


@app.get("/api/feedback/diag")
@login_required
def api_feedback_diag():
    """Náhled diagnostiky – přesně tento text odejde, když uživatel zaškrtne „Přiložit diagnostiku“."""
    from archaweb.diag import diag_text
    t = diag_text(fresh=request.args.get("fresh") == "1")
    return jsonify({"text": t, "size": len(t.encode())})


def diag_send(thread, secret):
    """Diagnostika k vláknu (po odeslání zprávy). Chyba nevadí – zpráva už odešla, NAS jen řekne, že příloha ne."""
    from archaweb.diag import diag_packed, diag_text
    try:
        t = diag_text()
        cloud_post("/feedback/diag", {"thread": thread, "secret": secret, "data": diag_packed(t), "size": len(t.encode())}, timeout=60)
        return ""
    except CmdError as e:
        return str(e)


@app.post("/api/feedback")
@login_required
def api_feedback_send():
    d = request.get_json() or {}
    text = str(d.get("text", "")).strip()
    need(3 <= len(text) <= 4000, "napiš zprávu (3 až 4000 znaků)")
    body = {"nas_id": nas_id(), "text": text, "lang": config().get("lang", "")}
    with _fb_lock:
        th = fb_load()
        if d.get("thread"):
            x = next((x for x in th if x["thread"] == d["thread"]), None)
            need(x, "neznámé vlákno")
            cloud_post("/feedback", dict(body, thread=x["thread"], secret=x["secret"]))
            x["closed"] = False
            x["sent"] = int(time.time())
            save_json(FEEDBACK, th)
            derr = diag_send(x["thread"], x["secret"]) if d.get("diag") else ""
            return jsonify({"ok": True, "thread": x["thread"], "diag_error": derr})
        body["contact"] = str(d.get("contact", "")).strip()[:200]
        if d.get("info"):
            body["info"] = feedback_info()
        r = cloud_post("/feedback", body)
        need(r.get("thread") and r.get("secret"), "server nevrátil číslo zprávy")
        th.append({"thread": r["thread"], "secret": r["secret"], "t": int(time.time()), "sent": int(time.time()), "first": text[:120],
                   "reply": 0, "seen": 0, "notified": 0, "closed": False})
        save_json(FEEDBACK, th)
    try:
        os.chmod(FEEDBACK, 0o600)                     # klíč k vláknu zná jen tento NAS
    except OSError:
        pass
    derr = diag_send(r["thread"], r["secret"]) if d.get("diag") else ""
    return jsonify({"ok": True, "thread": r["thread"], "diag_error": derr})


@app.get("/api/feedback/<thread>")
@login_required
def api_feedback_thread(thread):
    x = next((x for x in fb_load() if x["thread"] == thread), None)
    need(x, "neznámé vlákno")
    r = cloud_post("/feedback/thread", {"thread": x["thread"], "secret": x["secret"]})
    last = max([m["t"] for m in r.get("messages", []) if m.get("sender") == "author"] or [0])
    with _fb_lock:
        th = fb_load()
        for y in th:
            if y["thread"] == thread:
                y["reply"] = max(y.get("reply") or 0, last)
                y["seen"] = y["notified"] = y["reply"]
                y["closed"] = bool(r.get("closed"))
        save_json(FEEDBACK, th)
    return jsonify({"thread": thread, "closed": bool(r.get("closed")), "messages": r.get("messages", [])})


@app.delete("/api/feedback/<thread>")
@login_required
def api_feedback_forget(thread):
    """?scope=hide: jen skrýt v tomto NASu (u autora zůstane, nová odpověď ji zase ukáže);
    jinak smazat natrvalo na serveru Holbox NAS i v tomto NASu (právo na výmaz – GDPR)."""
    x = next((x for x in fb_load() if x["thread"] == thread), None)
    need(x, "neznámé vlákno")
    if request.args.get("scope") == "hide":
        with _fb_lock:
            th = fb_load()
            for y in th:
                if y["thread"] == thread:
                    y["hidden"] = True
            save_json(FEEDBACK, th)
        return jsonify({"ok": True})
    cloud_post("/feedback/delete", {"thread": x["thread"], "secret": x["secret"]})
    with _fb_lock:
        save_json(FEEDBACK, [y for y in fb_load() if y["thread"] != thread])
    return jsonify({"ok": True})


@app.post("/api/feedback/erase")
@login_required
def api_feedback_erase():
    """Výmaz všech mých zpráv z databáze autora (i skrytých) – GDPR, bez žádosti e-mailem."""
    done, failed = set(), 0
    for x in fb_load():
        try:
            cloud_post("/feedback/delete", {"thread": x["thread"], "secret": x["secret"]})
            done.add(x["thread"])
        except CmdError:
            failed += 1
    with _fb_lock:                                    # odebrat jen smazaná (souběžně založené vlákno zůstane)
        save_json(FEEDBACK, [y for y in fb_load() if y["thread"] not in done])
    need(not failed, f"{failed} konverzací se nepodařilo smazat – zkus to znovu (je NAS připojený k internetu?)")
    return jsonify({"ok": True})


def feedback_check(timeout=15):
    """Hodinová kontrola: přišla k mým zprávám odpověď autora? → upozornění (zvoneček, Telegram, e-mail)."""
    th = fb_load()
    if not th:
        return
    r = cloud_post("/feedback/status", {"threads": [{"thread": x["thread"], "secret": x["secret"]} for x in th[-100:]]}, timeout=timeout)
    st = r.get("threads") or {}
    new = []
    with _fb_lock:
        th = fb_load()
        for x in th:
            s = st.get(x["thread"])
            if not s:
                continue
            x["reply"] = max(x.get("reply") or 0, int(s.get("last_reply") or 0))
            x["closed"] = bool(s.get("closed"))
            if x["reply"] > (x.get("notified") or 0) and x["reply"] > (x.get("seen") or 0):
                x["notified"] = x["reply"]
                x["hidden"] = False
                new.append(x)
        save_json(FEEDBACK, th)
    for x in new:
        notify("info", "Odpověď od autora Holbox NAS", f"Na tvou zprávu „{x['first'][:60]}“ přišla odpověď – najdeš ji pod tlačítkem 💬 v horní liště → Doručené zprávy.",
               key="fb-" + x["thread"])


def feedback_waiting():
    """Čeká NAS na odpověď? (zpráva odeslaná v posledních 7 dnech a odpověď na ni ještě nepřišla)"""
    now = time.time()
    return any(not x.get("closed") and now - (x.get("sent") or x.get("t") or 0) < 7 * 86400
               and (x.get("reply") or 0) / 1000 < (x.get("sent") or x.get("t") or 0) for x in fb_load())


def feedback_watcher():
    """Dokud NAS čeká na odpověď, ptá se každou minutu; jinak jednou za hodinu (šetří bezplatný limit Cloudflare)."""
    time.sleep(60)
    last = 0
    while True:
        try:
            if fb_load() and (feedback_waiting() or time.time() - last >= 3600):
                last = time.time()
                feedback_check()
        except Exception as e:  # noqa – bez internetu jen zkusit znovu později
            print("feedback:", e, flush=True)
        time.sleep(60)


# ---------------------------------------------------------------- anonymní statistika používání
# 4× denně: {id: náhodné číslo instalace (nesouvisí s číslem NASu pro zprávy), version}. Přibližnou oblast zjistí
# server podle IP (Cloudflare), IP se neukládá. Vypnout: Nastavení → Anonymní statistika.
def stats_id():
    c = config()
    if not c.get("stats_id"):
        c["stats_id"] = secrets.token_hex(16)
        save_json(CONF, c)
    return c["stats_id"]


def stats_enabled():
    return config().get("stats", True) is not False


@app.get("/api/stats-setting")
@login_required
def api_stats_setting():
    return jsonify({"enabled": stats_enabled()})


@app.post("/api/stats-setting")
@login_required
def api_stats_setting_set():
    c = config()
    c["stats"] = bool((request.get_json() or {}).get("enabled"))
    save_json(CONF, c)
    return jsonify({"enabled": c["stats"]})


def stats_watcher():
    """Anonymní hlášení „běžím“: nová instalace se ozve hned, jak je na internetu (pokus každých 10 min),
    pak 4× denně. Po startu služby (např. po aktualizaci) se NASy rozprostřou v čase 5–30 min."""
    import random
    first = not config().get("stats_sent")
    time.sleep(random.randint(30, 90) if first else random.randint(300, 1800))
    while True:
        ok = False
        try:
            if stats_enabled():
                cloud_post("/stats/ping", {"id": stats_id(), "version": VERSION}, timeout=15)
                ok = True
                if not config().get("stats_sent"):
                    c = config()
                    c["stats_sent"] = int(time.time())
                    save_json(CONF, c)
        except Exception as e:  # noqa – bez internetu nevadí
            print("statistika:", e, flush=True)
        if ok or not stats_enabled():
            time.sleep(6 * 3600 + random.randint(-900, 900))   # 4× denně (~6 h) – server počítá každý NAS za den jen jednou
        else:
            time.sleep(600)                                      # bez internetu: zkusit znovu za 10 minut


# ---------------------------------------------------------------- oznámení od autora (pruh pod horní lištou)
# Autor vydá krátké oznámení (cs + en) do aktualizačního repozitáře, podepsané stejným klíčem jako aktualizace.
# NAS si ho stahuje každých 15 min (stejný server jako aktualizace – žádná data navíc se neposílají), zobrazí jen
# s platným podpisem; „Rozumím“ ho schová na tomto NASu ve všech prohlížečích. Kopie jde i do zvonečku.
ANN_FILE = "/var/lib/mininas/oznameni.json"           # poslední ověřené oznámení
ANN_READ = "/var/lib/mininas/oznameni-precteno.json"  # id přečtených (Rozumím)
ANN_SEEN = "/var/lib/mininas/oznameni-videno.json"    # id, která už šla do zvonečku
ANN_KEYRING = "/usr/share/keyrings/archa-nas.gpg"
ANN_SOURCES = "/etc/apt/sources.list.d/archa-nas.sources"
ANN_ID = re.compile(r"^[A-Za-z0-9_-]{1,40}\Z")
ANN_VER = re.compile(r"^\d+(\.\d+){0,3}\Z")


def repo_base():
    """Adresa aktualizačního repozitáře z nastavení apt (výchozí repo.holbox.cz)."""
    try:
        for line in open(ANN_SOURCES):
            if line.startswith("URIs:"):
                u = line.split(":", 1)[1].split()[0]
                if u.startswith("https://"):
                    return u.rstrip("/") + "/"
    except (OSError, IndexError):
        pass
    return "https://repo.holbox.cz/"


def ann_verify(data, sig):
    """Podpis klíčem repozitáře (gpgv, případně sqv – oba používá apt)."""
    import shutil
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        with open(td + "/d", "wb") as f:
            f.write(data)
        with open(td + "/s", "wb") as f:
            f.write(sig)
        env = {"HOME": td, "LC_ALL": "C", "PATH": "/usr/bin:/bin"}
        if shutil.which("gpgv"):
            cmd = ["gpgv", "--keyring", ANN_KEYRING, td + "/s", td + "/d"]
        elif shutil.which("sqv"):
            cmd = ["sqv", "--keyring", ANN_KEYRING, "--signature-file", td + "/s", td + "/d"]
        else:
            return False
        try:
            return subprocess.run(cmd, capture_output=True, env=env, timeout=30).returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False


def ann_clean(a):
    """Jedno oznámení – jen očekávaná pole a hodnoty (text se v prohlížeči vždy vypisuje jako prostý text)."""
    need(isinstance(a, dict) and ANN_ID.match(str(a.get("id", ""))), "oznámení: chybí id")
    out = {"id": str(a["id"]), "active": a.get("active") is True,
           "level": a.get("level") if a.get("level") in ("info", "warn", "bad") else "info",
           "cs": str(a.get("cs") or "")[:1500], "en": str(a.get("en") or "")[:1500],
           "min": str(a.get("min") or ""), "max": str(a.get("max") or ""), "t": int(a.get("t") or 0),
           "exp": int(a.get("exp") or 0)}
    for k in ("min", "max"):
        if not ANN_VER.match(out[k]):
            out[k] = ""
    return out


def ann_list(raw):
    """Seznam oznámení ze souboru (nejnovější první); starší tvar = jedno oznámení."""
    if isinstance(raw, dict) and isinstance(raw.get("items"), list):
        src = raw["items"][:20]
    elif isinstance(raw, dict) and raw.get("id"):
        src = [raw]
    else:
        src = []
    out = []
    for x in src:
        try:
            out.append(ann_clean(x))
        except CmdError:
            pass
    return out


def ver_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v)[:4])


def ann_applies(a):
    """Platí teď pro tuto verzi? (aktivní, nevypršelo, verze od–do včetně; prázdné = bez omezení)"""
    v = ver_tuple(VERSION)
    return bool(a["active"] and (a["cs"] or a["en"]) and (not a["exp"] or a["exp"] > time.time())
                and (not a["min"] or v >= ver_tuple(a["min"])) and (not a["max"] or v <= ver_tuple(a["max"])))


def ann_retract(ids):
    """Autor oznámení smazal nebo schoval (nebo vypršelo) → pryč i ze zvonečku tohoto NASu."""
    keys = {f"ann:{i}" for i in ids}
    if not keys:
        return
    with _ev_lock:
        ev = load_json(EVENTS, [])
        left = [e for e in ev if e.get("key") not in keys]
        if len(left) != len(ev):
            save_json(EVENTS, left)


def ann_sync(items):
    """Uložit seznam; nová platná oznámení do zvonečku (nejstarší první), smazaná / schovaná / vypršelá ze zvonečku odebrat."""
    tmp = ANN_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"items": items}, f, ensure_ascii=False)
    os.replace(tmp, ANN_FILE)
    seen = load_json(ANN_SEEN, [])
    seen = seen if isinstance(seen, list) else []
    ids = {a["id"] for a in items}
    live = {a["id"] for a in items if ann_applies(a)}
    ann_retract([i for i in seen if i not in live])  # smazané, schované i vypršelé → pryč i ze zvonečku
    seen = [i for i in seen if i in ids]
    for a in reversed(items):
        if ann_applies(a) and a["id"] not in seen:
            text = a["cs"] + (f"\n\n(EN) {a['en']}" if a["cs"] and a["en"] else "") if a["cs"] else a["en"]
            notify(a["level"], "Oznámení od autora Holboxu", text, key=f"ann:{a['id']}", force=a["level"] == "bad")
            seen.append(a["id"])
    save_json(ANN_SEEN, seen[-50:])


def ann_fetch():
    import urllib.error
    import urllib.request

    def get(name):
        req = urllib.request.Request(f"{repo_base()}{name}?t={int(time.time() // 60)}",
                                     headers={"User-Agent": f"HolboxNAS/{VERSION}", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read(262144)
    name = "oznameni-test" if config().get("ann_test") is True else "oznameni"   # zkušební kanál jen pro testovací NAS
    try:
        data = get(f"{name}.json")
    except urllib.error.HTTPError as e:
        if e.code == 404:                          # autor nic nevydal (nebo vše smazal)
            ann_sync([])
            return []
        raise
    sig = get(f"{name}.json.sig")
    if not ann_verify(data, sig):
        print("oznámení: neplatný podpis – ignoruji", flush=True)
        return None
    items = ann_list(json.loads(data))
    ann_sync(items)
    return items


def ann_watcher():
    time.sleep(90)
    while True:
        try:
            ann_fetch()
        except Exception as e:  # noqa – bez internetu jen zkusit znovu později
            print("oznámení:", e, flush=True)
        time.sleep(60 if config().get("ann_test") is True else 900)   # testovací NAS každou minutu (zkoušení z dlaždice)


@app.get("/api/oznameni")
@login_required
def api_oznameni():
    """Oznámení k zobrazení: platná a na tomto NASu ještě nepotvrzená (nejnovější první)."""
    read = load_json(ANN_READ, [])
    read = set(read if isinstance(read, list) else [])
    items = ann_list(load_json(ANN_FILE, None))
    return jsonify({"items": [a for a in items if ann_applies(a) and a["id"] not in read][:10]})


@app.post("/api/oznameni/precteno")
@login_required
def api_oznameni_read():
    d = request.get_json() or {}
    ids = d.get("ids") if isinstance(d.get("ids"), list) else [d.get("id")]
    ids = [str(i) for i in ids if ANN_ID.match(str(i or ""))][:20]
    need(ids, "neznámé oznámení")
    read = load_json(ANN_READ, [])
    read = [x for x in (read if isinstance(read, list) else []) if x not in ids][-(100 - len(ids)):] + ids
    save_json(ANN_READ, read)
    return jsonify({"ok": True})

# Odkazy na ostatní části webu (až na konci souboru – části se navzájem volají,
# import tady funguje v libovolném pořadí načtení).
from archaweb.notify import EVENTS, _ev_lock, notify
from archaweb.storage import disk_info, pools
