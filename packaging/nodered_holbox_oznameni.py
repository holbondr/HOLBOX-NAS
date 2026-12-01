#!/usr/bin/env python3
# Holbox NAS – oznámení od autora z dlaždice Holbox (Node-RED, exec node).
# Podepisuje a vydává LXC 108 (repozitář) – sem jen omezený klíč: na LXC 108 smí spustit jen /root/oznameni.py.
# Použití: holbox_oznameni.py stav | vydat[-test] <b64 JSON> | schovat[-test] <id|vse> | smazat[-test] <id|vse> | preklad <b64 text>
import base64, json, os, re, subprocess, sys, urllib.parse, urllib.request

# adresa repozitáře (LXC 108) není ve zdrojích: proměnná HOLBOX_REPO_HOST, jinak soubor holbox_oznameni.host vedle skriptu
# (jeden řádek, např. root@<ip>), jinak ARCHA_REPO_HOST z ~/.config/archa-build.env
def _repo_host():
    if os.environ.get("HOLBOX_REPO_HOST"):
        return os.environ["HOLBOX_REPO_HOST"].strip()
    for p in (os.path.join(os.path.dirname(os.path.abspath(__file__)), "holbox_oznameni.host"),):
        try:
            return open(p).read().strip()
        except OSError:
            pass
    try:
        for ln in open(os.path.expanduser("~/.config/archa-build.env")):
            if ln.startswith("ARCHA_REPO_HOST="):
                return ln.split("=", 1)[1].split("#")[0].strip()
    except OSError:
        pass
    return "root@holbox-repo"


REPO = _repo_host()
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", REPO]


def repo(cmd, data=None):
    p = subprocess.run(SSH + [cmd], input=data, capture_output=True, text=True, timeout=90)
    try:
        return json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        err = (p.stderr or p.stdout).strip()[-300:]
        if "Connection refused" in err or "No route" in err or "timed out" in err:
            err = "server repozitáře (LXC 108) neodpovídá – je zapnutý?"
        return {"ok": False, "error": err or "server repozitáře neodpověděl"}


def translate(text):
    out = []
    for para in text.split("\n"):              # MyMemory: max ~500 znaků na dotaz → po odstavcích / větách
        if not para.strip():
            out.append(para)
            continue
        parts, cur = [], ""
        for sent in para.replace(". ", ".\x00").split("\x00"):
            if len(cur) + len(sent) > 450 and cur:
                parts.append(cur)
                cur = ""
            cur += sent if not cur else " " + sent.lstrip()
        parts.append(cur)
        tr = []
        for q in parts:
            url = "https://api.mymemory.translated.net/get?" + urllib.parse.urlencode({"q": q[:480], "langpair": "cs|en"})
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "HolboxAuthor/1"}), timeout=20) as r:
                d = json.loads(r.read())
            if d.get("responseStatus") != 200:
                raise RuntimeError(d.get("responseDetails") or "překladač odmítl")
            tr.append(d["responseData"]["translatedText"])
        out.append(" ".join(tr))
    return "\n".join(out)


def main():
    a = sys.argv[1] if len(sys.argv) > 1 else ""
    raw = sys.argv[2] if len(sys.argv) > 2 else ""
    arg = base64.b64decode(raw).decode() if a in ("vydat", "vydat-test", "preklad") and raw else raw
    if a == "stav":
        r = {"ok": True, "main": repo("stav"), "test": repo("stav test")}
        if not r["main"].get("ok"):
            r = {"ok": False, "error": r["main"].get("error")}
    elif a in ("vydat", "vydat-test"):
        d = json.loads(arg or "{}")
        if not str(d.get("cs") or "").strip():
            r = {"ok": False, "error": "chybí český text"}
        else:
            r = None
            if not str(d.get("en") or "").strip():      # angličtina vždy – chybí-li, přeložit automaticky
                try:
                    d["en"] = translate(d["cs"])
                except Exception as e:  # noqa
                    r = {"ok": False, "error": f"anglický text chybí a automatický překlad se nepovedl ({e}) – doplň ho ručně"}
            if r is None:
                r = repo(a.replace("-", " "), json.dumps(d, ensure_ascii=False))
    elif a in ("schovat", "schovat-test", "smazat", "smazat-test"):
        if not (arg == "vse" or re.match(r"^[A-Za-z0-9_-]{1,40}$", arg)):
            r = {"ok": False, "error": "chybí id oznámení"}
        else:
            cmd, _, test = a.partition("-")
            r = repo(f"{cmd} {arg}" + (" test" if test else ""))
    elif a == "preklad":
        try:
            r = {"ok": True, "en": translate(arg)}
        except Exception as e:  # noqa
            r = {"ok": False, "error": f"překlad se nepovedl: {e}"}
    else:
        r = {"ok": False, "error": "neznámá akce"}
    print(json.dumps(r, ensure_ascii=False))


main()
