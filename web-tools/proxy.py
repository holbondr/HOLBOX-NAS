# jen GET → NAS (https), přidá cookie relace; index.html: čeština + tmavý režim
import sys, ssl, urllib.request, http.server
host, port, cookie = sys.argv[1], int(sys.argv[2]), open(sys.argv[3]).read().strip()
FORCE_LANG = sys.argv[4] if len(sys.argv) > 4 else ""
LOCAL_I18N = sys.argv[5] if len(sys.argv) > 5 else ""
FORCE_SETUP = __import__("os").environ.get("ARCHA_SETUP", "")   # account / wizard → jen pro screenshot průvodce
ctx = ssl._create_unverified_context()
MASK = open(__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)),'mask.js'),'rb').read()
INJ = b'<script>try{localStorage.setItem("mininas-lang",new URLSearchParams(location.search).get("lang")||"cs");localStorage.setItem("mininas-theme",new URLSearchParams(location.search).get("theme")||"dark");var w=new URLSearchParams(location.search).get("wiz");if(w)sessionStorage.setItem("archa-wiz",w)}catch(e){}</script>'
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        pth = self.path.split("?")[0]
        if LOCAL_I18N and (pth in ("/", "/index.html") or pth.startswith("/static/")):
            import os as _o
            base = _o.path.dirname(LOCAL_I18N)
            loc = _o.path.join(base, "index.html" if pth in ("/", "/index.html") else pth[len("/static/"):])
            if _o.path.realpath(loc).startswith(_o.path.realpath(base) + "/") and _o.path.isfile(loc):        # náhled neinstalované verze: index.html, app.js, i18n.js, app.css z disku
                body = open(loc, "rb").read()
                ct = {"html": "text/html", "js": "application/javascript", "css": "text/css", "svg": "image/svg+xml", "png": "image/png"}.get(loc.rsplit(".", 1)[1], "application/octet-stream")
                if ct == "text/html":
                    body = body.replace(b"<head>", b"<head>" + INJ + b"<script>" + MASK + b"</script>", 1)
                self.send_response(200); self.send_header("Content-Type", ct); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body); return
        req = urllib.request.Request(f"https://{host}{self.path}", headers={"Cookie": "session=" + cookie, "X-MiniNAS": "1"})
        try:
            r = urllib.request.urlopen(req, context=ctx, timeout=30); code, body, ct = r.status, r.read(), r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            code, body, ct = e.code, e.read(), e.headers.get("Content-Type", "")
        if FORCE_SETUP and self.path.startswith("/api/me"):
            import json as _j
            m = _j.loads(body); m["setup"] = FORCE_SETUP
            if FORCE_SETUP == "account": m["user"] = None
            if FORCE_LANG: m["lang"] = FORCE_LANG
            body = _j.dumps(m, separators=(",", ":")).encode()
        if FORCE_LANG and self.path.startswith("/api/me"):
            body = body.replace(b'"lang":"cs"', ('"lang":"%s"' % FORCE_LANG).encode())
        if "text/html" in ct:
            body = body.replace(b"<head>", b"<head>" + INJ + b"<script>" + MASK + b"</script>", 1)
        self.send_response(code); self.send_header("Content-Type", ct); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_POST(self):
        # jen pro natáčení videa na TESTOVACÍM NASu (ARCHA_PROXY_RW=1) – jinak proxy jen čte
        if not __import__("os").environ.get("ARCHA_PROXY_RW"):
            self.send_response(405); self.end_headers(); return
        n = int(self.headers.get("Content-Length") or 0)
        data = self.rfile.read(n) if n else None
        req = urllib.request.Request(f"https://{host}{self.path}", data=data, method=self.command,
                                     headers={"Cookie": "session=" + cookie, "X-MiniNAS": "1",
                                              "Content-Type": self.headers.get("Content-Type", "application/json")})
        try:
            r = urllib.request.urlopen(req, context=ctx, timeout=60); code, body, ct = r.status, r.read(), r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            code, body, ct = e.code, e.read(), e.headers.get("Content-Type", "")
        self.send_response(code); self.send_header("Content-Type", ct); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    do_DELETE = do_PUT = do_POST
    def log_message(self, *a): pass
http.server.ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
