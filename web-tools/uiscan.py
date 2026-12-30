#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Kontrola rozhraní v prohlížeči (součást web-tools/predvydani.sh): headless Chrome projde všechny stránky správy
česky i anglicky a hlásí chyby JavaScriptu, chyby v konzoli a požadavky s chybou (HTTP ≥ 400); v angličtině navíc
vypíše české zbytky (jen upozornění – stránky s daty jako Logy, Historie akcí a Aktualizace se přeskakují).
Bez závislostí navíc (CDP přes vlastní minimální WebSocket). Session cookie vyrobí web-tools/mkcookie.py na NASu.
Použití: uiscan.py <adresa NASu> <soubor s cookie>     → kód 1, když se našla chyba
"""
import base64
import json
import os
import re
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request

PAGES = ("overview storage datasets space shares users files snapshots backup trash apps "
         "notify power update settings iscsi ups audit logs hlidac obnova links").split()
CZ_SKIP = {"logs", "audit", "update"}            # obsahují data / changelog v češtině
CZ_RE = re.compile(r"[^\s]*[ěščřžýáíéůúťďňĚŠČŘŽÝÁÍÉŮÚŤĎŇ][^\s]*")


class WS:
    """Minimální WebSocket klient (jen to, co potřebuje Chrome DevTools: text, maskování, dlouhé rámce)."""
    def __init__(self, url):
        host, path = re.match(r"ws://([^/]+)(/.*)", url).groups()
        h, p = host.split(":")
        self.s = socket.create_connection((h, int(p)), timeout=30)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(f"GET {path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                       f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.s.recv(4096)
        self.buf = buf.split(b"\r\n\r\n", 1)[1]

    def send(self, text):
        data = text.encode()
        mask = os.urandom(4)
        n = len(data)
        head = bytes([0x81]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack(">H", n) if n < 65536
                                else bytes([0x80 | 127]) + struct.pack(">Q", n))
        self.s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.s.recv(65536)
            if not chunk:
                raise ConnectionError("spojení s prohlížečem skončilo")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def recv(self):
        msg = b""
        while True:
            b1, b2 = self._read(2)
            n = b2 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            data = self._read(n)
            if b1 & 0x0F == 8:
                raise ConnectionError("prohlížeč zavřel spojení")
            msg += data
            if b1 & 0x80:
                return msg.decode(errors="replace")


def main():
    host, cookie = sys.argv[1], open(sys.argv[2]).read().strip()
    chrome = next((shutil.which(x) for x in ("google-chrome", "chromium", "chromium-browser") if shutil.which(x)), None)
    if not chrome:
        print("uiscan: Chrome/Chromium není nainstalovaný – kontrola rozhraní přeskočena")
        return 0
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE

    def nas(path, body=None):
        req = urllib.request.Request(f"https://{host}{path}", data=json.dumps(body).encode() if body else None,
                                     headers={"Cookie": f"session={cookie}", "X-MiniNAS": "1", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
            return json.loads(r.read() or b"{}")
    lang0 = nas("/api/me").get("lang") or "cs"
    prof = tempfile.mkdtemp(prefix="uiscan-")
    port = 9400 + os.getpid() % 500
    ch = subprocess.Popen([chrome, "--headless=new", "--ignore-certificate-errors", f"--remote-debugging-port={port}",
                           f"--user-data-dir={prof}", "--window-size=1440,900", "about:blank"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    bad = 0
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
                    return r.get("result") or {}
                events.append(r)

        def drain(sec):
            ws.s.settimeout(0.3)
            end = time.time() + sec
            while time.time() < end:
                try:
                    events.append(json.loads(ws.recv()))
                except (socket.timeout, TimeoutError):
                    pass
            ws.s.settimeout(30)

        for d in ("Runtime", "Log", "Network", "Page"):
            cmd(d + ".enable")
        cmd("Network.setCookie", name="session", value=cookie, url=f"https://{host}/", secure=True, httpOnly=True)
        time.sleep(3)      # čerstvě spuštěný Chrome v první vteřině načte databázi certifikátů a rozdělané požadavky zruší (ERR_CERT_VERIFIER_CHANGED)
        for lang in ("cs", "en"):
            nas("/api/lang", {"lang": lang})
            cmd("Page.navigate", url=f"https://{host}/?uiscan={lang}#overview")   # jiná adresa = opravdu znovu načíst
            drain(5)
            load_errs = [("JS při načtení: " + (e["params"]["exceptionDetails"].get("exception", {}).get("description")
                                               or e["params"]["exceptionDetails"].get("text", ""))[:250])
                         for e in events if e.get("method") == "Runtime.exceptionThrown"]
            load_errs += ["CSP při načtení: " + e["params"]["entry"].get("text", "")[:250] for e in events
                          if e.get("method") == "Log.entryAdded" and e["params"].get("entry", {}).get("level") == "error"
                          and "Content Security Policy" in e["params"]["entry"].get("text", "")]
            if load_errs:                                # chyba při načtení skriptů (např. syntaxe) – stránky by chyběly
                bad += 1
                print(f"  ✗ {lang} načtení: " + " | ".join(load_errs[:5]))
            warn_cz = {}
            for pg in PAGES:
                events.clear()
                cmd("Runtime.evaluate", expression=f"location.hash='{pg}'")
                drain(3.5)
                errs = []
                cur = (cmd("Runtime.evaluate", expression="typeof page==='string'?page:''", returnByValue=True).get("result") or {}).get("value")
                if cur != pg:
                    errs.append(f"stránka se nezobrazila (zůstala „{cur}“ – chybí pages.{pg}?)")
                for e in events:
                    m, p = e.get("method"), e.get("params", {})
                    if m == "Runtime.exceptionThrown":
                        d = p["exceptionDetails"]
                        errs.append("JS: " + (d.get("exception", {}).get("description") or d.get("text", ""))[:250])
                    elif m == "Runtime.consoleAPICalled" and p.get("type") in ("error", "assert"):
                        errs.append("konzole: " + " ".join(str(a.get("value", a.get("description", ""))) for a in p["args"])[:250])
                    elif m == "Log.entryAdded" and p.get("entry", {}).get("level") == "error" \
                            and ("Content Security Policy" in p["entry"].get("text", "") or p["entry"].get("source") == "security"):
                        errs.append("CSP: " + p["entry"].get("text", "")[:250])     # zásady zabezpečení zablokovaly skript/styl/obrázek
                    elif m == "Network.responseReceived" and p["response"]["status"] >= 400:
                        errs.append(f"HTTP {p['response']['status']} {p['response']['url'].split(host, 1)[-1]}")
                if lang == "en" and pg not in CZ_SKIP:
                    t = cmd("Runtime.evaluate", expression="document.querySelector('main')?.innerText||''", returnByValue=True)
                    cz = sorted(set(CZ_RE.findall((t.get("result") or {}).get("value") or "")))
                    if cz:
                        warn_cz[pg] = cz[:12]
                if errs:
                    bad += 1
                    print(f"  ✗ {lang} {pg}: " + " | ".join(errs[:5]))
            print(f"rozhraní {lang}: {len(PAGES)} stránek prošlo" + ("" if not bad else " (s chybami výše)"))
            for pg, cz in warn_cz.items():
                print(f"  ! en {pg}: české texty – " + " ".join(cz))
    finally:
        try:
            nas("/api/lang", {"lang": lang0})
        except Exception:  # noqa
            pass
        ch.terminate()
        shutil.rmtree(prof, ignore_errors=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
