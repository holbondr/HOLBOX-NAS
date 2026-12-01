#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Ukázkové video Holbox NAS (~90 s, titulky CZ/EN, bez zvuku) – automaticky z běžícího NASu.

Chrome (headless, Chrome DevTools Protocol) prochází správu přes web-tools/proxy.py (maskuje osobní údaje),
ukazuje kurzor a kliknutí, zobrazuje titulky; obraz se nahrává přes Page.startScreencast a skládá ffmpegem do MP4.
Použití: make_video.py <cs|en> <url-proxy> <výstup.mp4> <ffmpeg>
Předpoklad: na NASu ukázková data (koš, protokol změn, konverzace se zprávou autorovi).
"""
import asyncio
import base64
import json
import os
import subprocess
import sys
import tempfile
import urllib.request

import websockets

LANG, URL, OUT, FFMPEG = sys.argv[1:5]
PORT = 9444
W, H = 1920, 1080

T = {
    "cs": {
        "intro": "Holbox NAS – domácí NAS na vlastním počítači",
        "overview": "Celý NAS na jedné stránce – stav, disky, místo a výkon",
        "storage": "Disky jako v profi skříni – stav, teplota, zaplnění, kontrola dat",
        "shares": "Sdílené složky pro Windows, Mac i Linux",
        "snapshots": "Snapshoty každou hodinu – starší verze souborů",
        "trash": "Smazaný soubor? Jedním kliknutím zpět na původní místo",
        "space": "Využití místa – kolik zabírají složky a jak roste",
        "apps": "Home Assistant jako virtuální stroj na pár kliknutí",
        "logs": "Protokol změn – kdo vytvořil, změnil nebo smazal soubor",
        "msgs": "Nápad nebo chyba? Napiš autorovi přímo z NASu",
        "update": "Bezpečné aktualizace s automatickým návratem",
        "power": "Plán zapnutí a vypnutí – NAS se sám vypne i zapne",
        "settings": "Nastavení přehledně – síť, zabezpečení, tovární nastavení",
        "end1": "Zdarma ke stažení", "end2": "holbox.cz", "end3": "Debian · ZFS · svobodný software (GPL)",
    },
    "en": {
        "intro": "Holbox NAS – a home NAS on your own computer",
        "overview": "The whole NAS on one page – status, disks, space and performance",
        "storage": "Disks like in a pro enclosure – status, temperature, fill, data check",
        "shares": "Shared folders for Windows, Mac and Linux",
        "snapshots": "Hourly snapshots – older versions of your files",
        "trash": "Deleted a file? One click puts it back where it was",
        "space": "Space usage – what takes space and how it grows",
        "apps": "Home Assistant as a virtual machine in a few clicks",
        "logs": "Change log – who created, modified or deleted a file",
        "msgs": "An idea or a bug? Write to the author straight from the NAS",
        "update": "Safe updates with automatic rollback",
        "power": "Power schedule – the NAS switches itself off and on",
        "settings": "Clear settings – network, security, factory reset",
        "end1": "Free download", "end2": "holbox.cz", "end3": "Debian · ZFS · free software (GPL)",
    },
}[LANG]

OVERLAY = r"""
(() => {
  if (window.__v) return;
  window.__v = true;
  const st = document.createElement("style");
  st.textContent = `
  #vcap{position:fixed;left:50%;bottom:54px;transform:translateX(-50%) translateY(20px);z-index:2147483646;opacity:0;
    background:rgba(10,16,30,.88);color:#fff;font:600 30px/1.3 system-ui,"Segoe UI",sans-serif;padding:16px 34px;border-radius:18px;
    box-shadow:0 12px 40px rgba(0,0,0,.45);border:1px solid rgba(96,165,250,.45);transition:opacity .45s,transform .45s;white-space:nowrap}
  #vcap.on{opacity:1;transform:translateX(-50%) translateY(0)}
  #vcur{position:fixed;left:960px;top:540px;width:30px;height:30px;z-index:2147483647;pointer-events:none;
    transition:left .9s cubic-bezier(.4,0,.2,1),top .9s cubic-bezier(.4,0,.2,1);filter:drop-shadow(0 2px 4px rgba(0,0,0,.55))}
  .vrip{position:fixed;width:16px;height:16px;margin:-8px 0 0 -8px;border-radius:50%;border:3px solid #60a5fa;z-index:2147483646;
    pointer-events:none;animation:vrip .6s ease-out forwards}
  @keyframes vrip{to{transform:scale(4);opacity:0}}
  #vend{position:fixed;inset:0;z-index:2147483645;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:18px;
    background:radial-gradient(circle at 50% 40%,#16244a,#070b17 70%);color:#fff;font-family:system-ui,"Segoe UI",sans-serif;opacity:0;transition:opacity .8s}
  #vend.on{opacity:1} #vend img{width:150px;height:150px} #vend .t{font-size:64px;font-weight:800;letter-spacing:.06em}
  #vend .t span{color:#60a5fa;font-weight:500} #vend .a{font-size:40px;color:#93c5fd;font-weight:700} #vend .a::after{content:attr(data-t)} #vend .b{font-size:26px;color:#9fb0c8}
  #vend .c{font-size:30px;font-weight:600;background:linear-gradient(135deg,#38bdf8,#2563eb);padding:10px 28px;border-radius:14px}`;
  document.head.appendChild(st);
  const cap = document.createElement("div"); cap.id = "vcap"; document.body.appendChild(cap);
  const cur = document.createElement("img"); cur.id = "vcur";
  cur.src = "data:image/svg+xml;utf8," + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M4 2 L4 19 L8.5 15 L11.5 22 L14.5 20.8 L11.5 14 L18 14 Z" fill="white" stroke="black" stroke-width="1.4" stroke-linejoin="round"/></svg>');
  document.body.appendChild(cur);
  window.__cap = t => { cap.classList.remove("on"); setTimeout(() => { cap.textContent = t; if (t) cap.classList.add("on"); }, t ? 420 : 0); };
  window.__pos = sel => { const e = typeof sel === "string" ? document.querySelector(sel) : sel; if (!e) return null;
    const r = e.getBoundingClientRect(); return [r.left + Math.min(r.width / 2, 60), r.top + r.height / 2]; };
  window.__move = sel => { const p = __pos(sel); if (p) { cur.style.left = p[0] + "px"; cur.style.top = p[1] + "px"; } return !!p; };
  window.__click = sel => { const e = typeof sel === "string" ? document.querySelector(sel) : sel; if (!e) return false;
    const p = __pos(e); const r = document.createElement("div"); r.className = "vrip"; r.style.left = p[0] + "px"; r.style.top = p[1] + "px";
    document.body.appendChild(r); setTimeout(() => r.remove(), 700); e.click(); return true; };
  window.__scroll = (y, ms) => { const m = document.querySelector("#main") || document.scrollingElement;
    const s = (m.scrollTop !== undefined && m.scrollHeight > m.clientHeight) ? m : document.scrollingElement;
    const from = s.scrollTop, t0 = performance.now();
    const f = now => { const k = Math.min(1, (now - t0) / ms); s.scrollTop = from + (y - from) * (k < .5 ? 2*k*k : 1 - Math.pow(-2*k + 2, 2) / 2); if (k < 1) requestAnimationFrame(f); };
    requestAnimationFrame(f); };
  window.__end = (a, b, c, d) => { const e = document.createElement("div"); e.id = "vend";
    e.innerHTML = `<img src="/static/logo.svg"><div class="t">HOLBOX <span>NAS</span></div><div class="c">${a}</div><div class="a" data-t="${b}"></div><div class="b">${c}</div>`;
    document.body.appendChild(e); cur.style.display = "none"; requestAnimationFrame(() => e.classList.add("on")); };
})();
"""


async def main():
    prof = tempfile.mkdtemp()
    chrome = subprocess.Popen(["google-chrome", "--headless=new", f"--remote-debugging-port={PORT}", f"--user-data-dir={prof}",
                               f"--window-size={W},{H}", "--hide-scrollbars", "--force-device-scale-factor=1", "about:blank"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        try:
            tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
            break
        except OSError:
            await asyncio.sleep(0.2)
    ws_url = [t for t in tabs if t["type"] == "page"][0]["webSocketDebuggerUrl"]
    frames = []
    tmp = tempfile.mkdtemp()
    try:
        async with websockets.connect(ws_url, max_size=200_000_000) as w:
            seq = 0
            fut = {}

            async def reader():
                while True:
                    m = json.loads(await w.recv())
                    if m.get("method") == "Page.screencastFrame":
                        p = m["params"]
                        fn = os.path.join(tmp, f"f{len(frames):06d}.jpg")
                        open(fn, "wb").write(base64.b64decode(p["data"]))
                        frames.append((p["metadata"]["timestamp"], fn))
                        await w.send(json.dumps({"id": 0, "method": "Page.screencastFrameAck", "params": {"sessionId": p["sessionId"]}}))
                    elif "id" in m and m["id"] in fut:
                        fut.pop(m["id"]).set_result(m)

            rt = asyncio.create_task(reader())

            async def cmd(method, params=None):
                nonlocal seq
                seq += 1
                f = asyncio.get_event_loop().create_future()
                fut[seq] = f
                await w.send(json.dumps({"id": seq, "method": method, "params": params or {}}))
                return await asyncio.wait_for(f, 30)

            async def js(expr):
                r = await cmd("Runtime.evaluate", {"expression": expr, "awaitPromise": True, "returnByValue": True})
                return r.get("result", {}).get("result", {}).get("value")

            async def cap(key, wait=0.0):
                await js(f"__cap({json.dumps(T[key])})")
                await asyncio.sleep(wait)

            async def go(page, key, hold):          # kurzor na položku menu → klik → titulek → chvíle na prohlédnutí
                await js(f"__move('#side a[data-page={page}]')")
                await asyncio.sleep(1.0)
                await js(f"__click('#side a[data-page={page}]')")
                await asyncio.sleep(0.3)
                await js("document.querySelectorAll('*').forEach(e => { if (e.scrollTop) e.scrollTop = 0; }); window.scrollTo(0, 0)")
                await cap(key)
                await asyncio.sleep(hold)

            await cmd("Emulation.setDeviceMetricsOverride", {"width": W, "height": H, "deviceScaleFactor": 1, "mobile": False})
            await cmd("Page.enable")
            await cmd("Page.navigate", {"url": f"{URL}/?lang={LANG}#overview"})
            await asyncio.sleep(9)
            await js(OVERLAY)
            await cmd("Page.startScreencast", {"format": "jpeg", "quality": 88, "maxWidth": W, "maxHeight": H, "everyNthFrame": 1})
            # ---- scénář (~90 s)
            await cap("intro", 4.5)
            await cap("overview", 6.5)
            await go("storage", "storage", 6.5)
            await js("__scroll(420, 1800)"); await asyncio.sleep(2.5)
            await go("shares", "shares", 6.0)
            await go("snapshots", "snapshots", 6.5)
            await go("trash", "trash", 3.0)
            await js("__move('[data-tr-one]')"); await asyncio.sleep(1.4)
            await js("__click('[data-tr-one]')"); await asyncio.sleep(1.6)
            await js("__move('#cfmOk')"); await asyncio.sleep(1.2)
            await js("__click('#cfmOk')"); await asyncio.sleep(3.2)
            await go("space", "space", 6.5)
            await go("apps", "apps", 5.5)
            await js("LOGF.source = 'smbaudit'")
            await go("logs", "logs", 7.0)
            await js("__move('#fbBtn')"); await asyncio.sleep(1.0)
            await js("__click('#fbBtn')"); await cap("msgs"); await asyncio.sleep(4.0)
            await js("closeModal()"); await asyncio.sleep(0.6)
            await go("update", "update", 5.5)
            await go("power", "power", 5.0)
            await js("try{localStorage.setItem('archa.setTab','sys')}catch(e){}")
            await go("settings", "settings", 5.5)
            await js("__cap('')"); await asyncio.sleep(0.5)
            await js(f"__end({json.dumps(T['end1'])}, {json.dumps(T['end2'])}, {json.dumps(T['end3'])})")
            await asyncio.sleep(6.0)
            await cmd("Page.stopScreencast")
            await asyncio.sleep(0.5)
            rt.cancel()
    finally:
        chrome.terminate()
    # ---- složení videa (proměnná délka snímků → 30 fps)
    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as f:
        for i, (ts, fn) in enumerate(frames):
            d = (frames[i + 1][0] - ts) if i + 1 < len(frames) else 1.0
            f.write(f"file '{fn}'\nduration {max(d, 0.001):.4f}\n")
        f.write(f"file '{frames[-1][1]}'\n")
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                    "-vf", f"fps=30,scale={W}:{H}:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-preset", "slow", "-crf", "23",
                    "-movflags", "+faststart", "-an", OUT], check=True)
    dur = frames[-1][0] - frames[0][0] + 1.0
    print(f"{OUT}: {len(frames)} snímků, {dur:.1f} s, {os.path.getsize(OUT) / 1e6:.1f} MB")


asyncio.run(main())
