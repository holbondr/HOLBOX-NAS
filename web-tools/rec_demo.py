#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Nahrávač dat pro ukázku Holboxu na webu (holbox.cz/demo/).

Headless Chrome projde na testovacím NASu (VM archa-test) všechny stránky správy česky i anglicky a uloží odpovědi
všech GET /api/… požadavků. Navíc se zeptá přímo na GET cesty bez parametrů, které rozhraní při procházení nevolá
(okna, podrobnosti). Odpovědi se anonymizují (adresy IP/MAC, e-maily, tajné hodnoty) a uloží do
web-tools/demo-data/<jazyk>.json. Ukázku z nich sestaví web-tools/make_demo.py.
Použití: web-tools/rec_demo.py [root@adresa-testovaciho-NASu]   (jinak ARCHA_TEST_HOST z ~/.config/archa-build.env)
"""
import glob
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from uiscan import PAGES, WS  # noqa: E402

OUT = os.path.join(HERE, "demo-data")
# cesty, které se do ukázky nenahrávají (soubory ke stažení, diagnostika, živé logy s citlivými údaji)
SKIP = re.compile(r"^/api/(tls/ca\.crt|audit\.csv|update/backups/|files/(dl|raw|get|thumb|videothumbs)|diag|feedback|pair/in/)")
SECRET_KEYS = re.compile(r"(token|secret|passw|apikey|api_key|app_key|account_key|key_id|application_key|otp|totp|salt|hash|private|chap|psk|auth_key|auth_url|auth_qr)", re.I)


def env_host():
    if len(sys.argv) > 1:
        return sys.argv[1]
    p = os.path.expanduser("~/.config/archa-build.env")
    for line in open(p) if os.path.exists(p) else []:
        m = re.match(r"\s*ARCHA_TEST_HOST=(\S+)", line)
        if m:
            return m.group(1)
    sys.exit("chybí adresa testovacího NASu")


class Masker:
    """Stejné skutečné hodnoty → stejné smyšlené (aby ukázka zůstala souvislá)."""
    def __init__(self):
        self.map = {}

    def _sub(self, kind, val, make):
        k = (kind, val)
        if k not in self.map:
            self.map[k] = make(sum(1 for x in self.map if x[0] == kind))
        return self.map[k]

    def ip4(self, m):
        ip = m.group(0)
        parts = [int(x) for x in ip.split(".")]
        if any(p > 255 for p in parts) or ip.startswith(("127.", "0.", "255.")) or parts[0] >= 224:
            return ip
        if parts[0] == 100 and 64 <= parts[1] < 128:                       # Tailscale
            return self._sub("ts", ip, lambda n: f"100.101.102.{10 + n}")
        if parts[0] in (10, 192, 172):
            if parts[3] in (0, 1, 255):                                    # síť / brána / broadcast
                return f"192.168.1.{parts[3]}"
            return self._sub("lan", ip, lambda n: f"192.168.1.{50 + n}")
        return self._sub("wan", ip, lambda n: f"203.0.113.{10 + n}")

    def text(self, s):
        s = re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", self.ip4, s)
        s = re.sub(r"\b(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}\b", lambda m: self._sub("mac", m.group(0).lower(), lambda n: f"02:00:00:00:00:{n + 16:02x}"), s)
        s = re.sub(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b", lambda m: self._sub("mail", m.group(0).lower(), lambda n: f"uzivatel{n + 1}@example.com"), s)
        s = re.sub(r"\b[0-9a-f]{4}:[0-9a-f]{0,4}:[0-9a-f]{0,4}:[0-9a-f:]{2,}\b", lambda m: self._sub("ip6", m.group(0), lambda n: f"fd00::{n + 10:x}"), s)
        return s

    def walk(self, v, key=""):
        if isinstance(v, dict):
            return {k: self.walk(x, k) for k, x in v.items()}
        if isinstance(v, list):
            return [self.walk(x, key) for x in v]
        if isinstance(v, str):
            if v and SECRET_KEYS.search(key) and not isinstance(v, bool):
                return "••••••••"
            return self.text(v)
        return v


def nas_call(host, cookie, path, body=None):
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    req = urllib.request.Request(f"https://{host}{path}", data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Cookie": f"session={cookie}", "X-MiniNAS": "1", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
        raw = r.read()
        return r.status, raw


def static_get_routes():
    """GET cesty /api/… bez parametrů ze zdrojů webu (doplní okna, která procházení stránek neotevře)."""
    out = set()
    for f in glob.glob(os.path.join(ROOT, "app", "archaweb", "*.py")):
        for m in re.finditer(r'@app\.get\("(/api/[^"<]+)"\)', open(f, encoding="utf-8").read()):
            out.add(m.group(1))
    return sorted(out)


def main():
    ssh_host = env_host()
    host = ssh_host.split("@")[-1]
    cookie = subprocess.check_output(["ssh", "-o", "BatchMode=yes", ssh_host, "python3 - "],
                                     input=open(os.path.join(HERE, "mkcookie.py"), "rb").read()).decode().strip()
    lang0 = json.loads(nas_call(host, cookie, "/api/me")[1]).get("lang") or "cs"
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    prof = tempfile.mkdtemp(prefix="recdemo-")
    port = 9300 + os.getpid() % 500
    ch = subprocess.Popen([chrome, "--headless=new", "--ignore-certificate-errors", f"--remote-debugging-port={port}",
                           f"--user-data-dir={prof}", "--window-size=1440,900", "about:blank"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    data = {}
    try:
        for _ in range(100):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=2))
                break
            except OSError:
                time.sleep(0.2)
        ws = WS([t for t in tabs if t["type"] == "page"][0]["webSocketDebuggerUrl"])
        mid, events = [0], []

        def cmd(m, **p):
            mid[0] += 1
            ws.send(json.dumps({"id": mid[0], "method": m, "params": p}))
            while True:
                r = json.loads(ws.recv())
                if r.get("id") == mid[0]:
                    return r
                events.append(r)

        def drain(sec):
            ws.s.settimeout(0.3)
            end = time.time() + sec
            while time.time() < end:
                try:
                    events.append(json.loads(ws.recv()))
                except (socket.timeout, TimeoutError):
                    pass
            ws.s.settimeout(60)

        for d in ("Runtime", "Network", "Page"):
            cmd(d + ".enable")
        cmd("Network.setCookie", name="session", value=cookie, url=f"https://{host}/", secure=True, httpOnly=True)

        for lang in ("cs", "en"):
            got, reqs = {}, {}
            nas_call(host, cookie, "/api/lang", {"lang": lang})

            def collect():
                for e in list(events):
                    m, p = e.get("method"), e.get("params", {})
                    if m == "Network.requestWillBeSent":
                        reqs[p["requestId"]] = (p["request"]["method"], p["request"]["url"])
                    elif m == "Network.loadingFinished" and p["requestId"] in reqs:
                        meth, url = reqs.pop(p["requestId"])
                        u = urllib.parse.urlsplit(url)
                        if meth != "GET" or not u.path.startswith("/api/") or SKIP.match(u.path):
                            continue
                        r = cmd("Network.getResponseBody", requestId=p["requestId"]).get("result") or {}
                        try:
                            got[u.path + ("?" + u.query if u.query else "")] = json.loads(r.get("body") or "")
                        except ValueError:
                            pass
                events.clear()

            cmd("Page.navigate", url=f"https://{host}/?demo={lang}#overview")
            drain(6)
            collect()
            for pg in PAGES:
                cmd("Runtime.evaluate", expression=f"location.hash='{pg}'")
                drain(4)
                collect()
            # okna a podrobnosti, které se otevírají kliknutím – dotazy přímo
            for path in static_get_routes():
                if path in got or SKIP.match(path) or path.endswith("/activity"):
                    continue
                try:
                    st, raw = nas_call(host, cookie, path)
                    if st == 200 and raw[:1] in (b"{", b"["):
                        got[path] = json.loads(raw)
                except Exception:  # noqa – cesta, která bez parametrů nejde, v ukázce prostě chybí
                    pass
            # Prohlížeč souborů: složky do hloubky 4 (nejvýš 150), aby šlo v ukázce klikat dovnitř
            todo, seen = [""], 0
            while todo and seen < 150:
                path = todo.pop(0)
                key = "/api/files?path=" + urllib.parse.quote(path, safe="!'()*-._~")
                try:
                    st, raw = nas_call(host, cookie, key)
                    r = json.loads(raw)
                except Exception:  # noqa
                    continue
                got[key], seen = r, seen + 1
                if path.count("/") < 4:
                    todo += [(path + "/" if path else "") + it["name"] for it in r.get("items", []) if it.get("dir")]
            # Analyzátor místa (okno Prozkoumat): kořen každé složky a jedna úroveň podsložek
            enc = lambda x: urllib.parse.quote(x, safe="!'()*-._~")
            for b in (got.get("/api/usage") or {}).get("breakdown", []):
                if b.get("kind") != "fs":
                    continue
                todo = [""]
                while todo:
                    path = todo.pop(0)
                    key = f"/api/space/view?ds={enc(b['name'])}&path={enc(path)}"
                    try:
                        r = json.loads(nas_call(host, cookie, key)[1])
                    except Exception:  # noqa
                        continue
                    if r.get("state") != "done":
                        break
                    got[key] = r
                    if not path:
                        todo += [k["n"] for k in (r.get("node") or {}).get("kids", []) if "s" in k][:12]
            for x in (got.get("/api/links") or {}).get("links", []):
                x.pop("qr", None)                         # QR kód nese skutečnou adresu testovacího NASu
                x["urls"] = {k: "https://holbox.local/s/" + "x" * 24 for k in x.get("urls", {})}
            data[lang] = got
            print(f"{lang}: {len(got)} odpovědí")
    finally:
        try:
            nas_call(host, cookie, "/api/lang", {"lang": lang0})
        except Exception:  # noqa
            pass
        ch.terminate()
        shutil.rmtree(prof, ignore_errors=True)

    mk = Masker()
    os.makedirs(OUT, exist_ok=True)
    for lang, got in data.items():
        clean = mk.walk(got)
        with open(os.path.join(OUT, f"{lang}.json"), "w", encoding="utf-8") as f:
            json.dump(clean, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    print("uloženo do", OUT, "–", len(mk.map), "nahrazených hodnot")


if __name__ == "__main__":
    main()
