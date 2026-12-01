# shot.py URL OUT.png W H [JS_ACTION] [WAIT_S] – headless Chrome přes CDP, mask.js po načtení, screenshot
import asyncio, json, os, subprocess, sys, tempfile, time, urllib.request
import websockets

URL, OUT, W, H = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
ACT = sys.argv[5] if len(sys.argv) > 5 else ""
WAIT = float(sys.argv[6]) if len(sys.argv) > 6 else 4
MASK = open("/home/nuc/Desktop/PROJEKTY CLAUDE/MININAS/web-tools/mask.js").read()
port = 9300 + os.getpid() % 500
ud = tempfile.mkdtemp(prefix="chr-", dir=os.environ.get("TMPDIR", "/tmp"))
p = subprocess.Popen(["google-chrome", "--headless=new", f"--remote-debugging-port={port}", f"--user-data-dir={ud}",
                      "--hide-scrollbars", "--no-first-run", f"--window-size={W},{H}", "about:blank"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


async def main():
    for _ in range(50):
        try:
            tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json"))
            ws_url = next(t["webSocketDebuggerUrl"] for t in tabs if t["type"] == "page")
            break
        except Exception:
            time.sleep(0.2)
    async with websockets.connect(ws_url, max_size=50_000_000) as ws:
        n = 0

        async def cmd(method, **params):
            nonlocal n
            n += 1
            my = n
            await ws.send(json.dumps({"id": my, "method": method, "params": params}))
            while True:
                m = json.loads(await ws.recv())
                if m.get("id") == my:
                    return m.get("result", m)

        await cmd("Emulation.setDeviceMetricsOverride", width=W, height=H, deviceScaleFactor=1, mobile=False)
        await cmd("Page.enable")
        await cmd("Page.navigate", url=URL)
        await asyncio.sleep(WAIT)
        await cmd("Runtime.evaluate", expression=MASK)
        if ACT:
            r = await cmd("Runtime.evaluate", expression=f"(async()=>{{{ACT}}})()", awaitPromise=True)
            if r.get("exceptionDetails"):
                print("JS error:", r["exceptionDetails"].get("exception", {}).get("description", r), file=sys.stderr)
            await asyncio.sleep(WAIT)
            await cmd("Runtime.evaluate", expression=MASK)
            await asyncio.sleep(0.5)
        r = await cmd("Page.captureScreenshot", format="png")
        import base64
        open(OUT, "wb").write(base64.b64decode(r["data"]))

try:
    asyncio.run(main())
finally:
    p.kill(); p.wait()
    subprocess.run(["rm", "-rf", ud])
