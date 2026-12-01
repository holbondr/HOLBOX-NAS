#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Kontrola ukázky (web/demo/) v headless Chrome: všechny stránky česky i anglicky – chyby JavaScriptu,
chybějící data (dotazy, na které ukázka nemá odpověď). Použití: web-tools/demo_scan.py [adresa ukázky]
Bez adresy spustí místní server nad web/ a zkontroluje http://127.0.0.1:<port>/demo/."""
import json, os, shutil, socket, subprocess, sys, tempfile, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from uiscan import PAGES, WS  # noqa: E402

def main():
    srv = None
    if len(sys.argv) > 1:
        base = sys.argv[1].rstrip("/") + "/"
    else:
        port = 8700 + os.getpid() % 200
        srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                               cwd=os.path.join(os.path.dirname(HERE), "web"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = f"http://127.0.0.1:{port}/demo/"
        time.sleep(1)
    prof = tempfile.mkdtemp(prefix="demoscan-")
    cport = 9200 + os.getpid() % 500
    ch = subprocess.Popen([shutil.which("google-chrome") or "chromium", "--headless=new", f"--remote-debugging-port={cport}",
                           f"--user-data-dir={prof}", "--window-size=1440,900", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    bad = 0
    try:
        for _ in range(100):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{cport}/json", timeout=2)); break
            except OSError:
                time.sleep(0.2)
        ws = WS([t for t in tabs if t["type"] == "page"][0]["webSocketDebuggerUrl"])
        mid, ev = [0], []
        def cmd(m, **p):
            mid[0] += 1; ws.send(json.dumps({"id": mid[0], "method": m, "params": p}))
            while True:
                r = json.loads(ws.recv())
                if r.get("id") == mid[0]: return r.get("result") or {}
                ev.append(r)
        def drain(s):
            ws.s.settimeout(0.3); end = time.time() + s
            while time.time() < end:
                try: ev.append(json.loads(ws.recv()))
                except (socket.timeout, TimeoutError): pass
            ws.s.settimeout(30)
        for d in ("Runtime", "Page"): cmd(d + ".enable")
        cmd("Runtime.evaluate", expression="0")
        for lang in ("cs", "en"):
            cmd("Page.navigate", url=base + f"?l={lang}#overview"); drain(2)
            cmd("Runtime.evaluate", expression=f"localStorage.setItem('holbox-demo-lang','{lang}');localStorage.setItem('mininas-lang','{lang}');location.reload()"); drain(4)
            miss = set()
            cmd("Runtime.evaluate", expression="window.__miss=[];const f=window.fetch;window.fetch=async(...a)=>{const r=await f(...a);if(r.status===404)window.__miss.push(String(a[0]));return r}")
            for pg in PAGES:
                ev.clear(); cmd("Runtime.evaluate", expression=f"location.hash='{pg}'"); drain(2.5)
                errs = []
                cur = (cmd("Runtime.evaluate", expression="typeof page==='string'?page:''", returnByValue=True).get("result") or {}).get("value")
                if cur != pg: errs.append(f"zůstala „{cur}“")
                for e in ev:
                    if e.get("method") == "Runtime.exceptionThrown":
                        d = e["params"]["exceptionDetails"]; errs.append("JS: " + (d.get("exception", {}).get("description") or d.get("text", ""))[:200])
                    elif e.get("method") == "Runtime.consoleAPICalled" and e["params"].get("type") == "error":
                        errs.append("konzole: " + " ".join(str(a.get("value", a.get("description", ""))) for a in e["params"]["args"])[:200])
                if errs: bad += 1; print(f"  ✗ {lang} {pg}: " + " | ".join(errs[:4]))
            m = (cmd("Runtime.evaluate", expression="window.__miss", returnByValue=True).get("result") or {}).get("value") or []
            print(f"ukázka {lang}: {len(PAGES)} stránek" + (f", bez dat: {' '.join(sorted(set(m)))}" if m else ", všechna data jsou"))
    finally:
        ch.terminate(); shutil.rmtree(prof, ignore_errors=True)
        if srv: srv.terminate()
    return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(main())
