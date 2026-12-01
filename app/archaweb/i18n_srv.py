# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – překlad upozornění do angličtiny na serveru (Telegram, e-mail).

Rozhraní překládá v prohlížeči (static/i18n.js). Zprávy do Telegramu a e-mailu skládá server,
proto tu načteme stejný slovník a pravidla z i18n.js (jen pravidla s textovou náhradou nebo
jednoduchou šablonou) a použijeme stejný postup jako trEvent() v prohlížeči."""
import json
import os
import re
import threading

_LOCK = threading.Lock()
_DATA = None


def _js_string(src, i):
    """Řetězec v uvozovkách od pozice i → (text, konec)."""
    q = src[i]
    j = i + 1
    while j < len(src) and src[j] != q:
        j += 2 if src[j] == "\\" else 1
    raw = src[i + 1:j]
    if q != '"':
        raw = raw.replace('"', '\\"')
    return json.loads('"' + raw.replace("\\'", "'") + '"'), j + 1


def _js_regex(src, i):
    """Literál /…/flags od pozice i → (vzor, příznaky, konec)."""
    j, cls = i + 1, False
    while j < len(src):
        ch = src[j]
        if ch == "\\":
            j += 2
            continue
        if ch == "[":
            cls = True
        elif ch == "]":
            cls = False
        elif ch == "/" and not cls:
            break
        j += 1
    pat = src[i + 1:j]
    k = j + 1
    while k < len(src) and src[k].isalpha():
        k += 1
    return pat, src[j + 1:k], k


def _py_pattern(pat):
    pat = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), pat)
    pat = pat.replace("\\p{L}", "[^\\W\\d_]").replace("(?<name>", "(?P<name>")
    return pat


def _template_fn(src, i):
    """(_, a, b) => `… ${a} …` → náhradní řetězec se skupinami; jiné funkce → None (přeskočit)."""
    m = re.compile(r"\(\s*_\s*((?:,\s*\w+\s*)*)\)\s*=>\s*`([^`]*)`\s*(?=[\]\n])").match(src, i)
    if not m:
        return None
    names = [x.strip() for x in m.group(1).split(",") if x.strip()]
    tpl = m.group(2)
    if re.search(r"\$\{(?!\s*\w+\s*\})", tpl):           # výraz (ternár, volání) – nepřevádět
        return None
    out = re.sub(r"\$\{\s*(\w+)\s*\}", lambda x: "\\g<%d>" % (names.index(x.group(1)) + 1) if x.group(1) in names else x.group(0), tpl)
    return None if "${" in out else out


_EV_HEALTH = {"OK": "OK", "degradovaný": "degraded", "vadný": "faulted", "nedostupný": "unavailable", "odpojený": "offline", "vyjmutý": "removed"}
_EV_DAYS = {"pondělí": "Monday", "úterý": "Tuesday", "středa": "Wednesday", "čtvrtek": "Thursday", "pátek": "Friday", "sobota": "Saturday",
            "neděle": "Sunday", "každý den": "every day"}
_EV_ZED = {"chyba čtení/zápisu": "read/write error", "poškozená data (chyba kontrolního součtu)": "corrupted data (checksum error)",
           "neopravitelná chyba dat": "unrecoverable data error", "disk neodpovídá": "disk not responding", "disk odpovídá velmi pomalu": "disk responds very slowly"}
_EV_SMART = {"disk hlásí blížící se selhání (SMART)": "disk reports imminent failure (SMART)", "SMART test disku selhal": "SMART disk test failed",
             "disk má nečitelné sektory": "disk has unreadable sectors", "disk má neopravitelné sektory": "disk has uncorrectable sectors",
             "změnil se důležitý údaj SMART (sektory nebo chyby přenosu)": "an important SMART value changed (sectors or transfer errors)",
             "disk zapsal nové chyby do svého záznamu": "disk logged new errors", "disk je příliš horký": "disk is too hot"}


def _ev_when(w):
    return re.sub(r"^ – automaticky v okně údržby \((.*)\)$", lambda m: " – automatically in the maintenance window (" + re.sub(
        "každý den|pondělí|úterý|středa|čtvrtek|pátek|sobota|neděle", lambda d: _EV_DAYS[d.group(0)], m.group(1)) + ")", w or "")


def _ev_why(w):
    w = w or ""
    w = re.sub(r"^nezačalo$", "did not start", w)
    w = re.sub(r"^neběží ", "not running: ", w)
    w = re.sub(r"^web neodpovídá \(", "web UI not responding (", w)
    w = re.sub(r"^nefungují stránky správy – ", "admin pages not working – ", w)
    w = re.sub(r" \(\+(\d+) dalších\)$", r" (+\1 more)", w)
    return w.replace("nepovolený příkaz", "command not allowed")


def _plural(n, word):
    return f"{n} {word}" + ("" if n == "1" else "s")


def _rolled(start):
    return lambda m: f"{start} ({_ev_why(m.group(1))}). The NAS rolled back to the previous version by itself" + (
        f", but that one did not start either ({_ev_why(m.group(2))})." if m.group(2) is not None else ".")


# pravidla, která v i18n.js používají funkci (podmínky, pomocné tabulky) – stejný výsledek ručně v Pythonu;
# klíč = začátek vzoru v i18n.js
_FN = [
    ("^(.*)\\. Návrat na", lambda m: f"{_ev_why(m.group(1))}. Rollback to {m.group(2)} was not possible – connect to the NAS console."),
    ("^Nová verze nefunguje správně", _rolled("The new version does not work properly")),
    ("^Nová verze nenaběhla", _rolled("The new version did not start")),
    ("^cílový pool (.+) není připojen", lambda m: f"target pool {m.group(1)} is not attached – plug in the USB backup disk"
     + (" and import it (Storage & disks)" if m.group(2) else "")),
    ("^Předtím běžela", lambda m: f"Previously running: {m.group(1)}." + (" " + _ev_why(m.group(2)) if m.group(2) else "")),
    ("^Modul ZFS je sestavený", lambda m: f"The ZFS module is built. It will be used at the next restart{_ev_when(m.group(1))}."),
    ("^Nové jádro se použije", lambda m: f"The new kernel will be used at the next restart{_ev_when(m.group(1))}."),
    ("^Důvod: (?:nové jádro", lambda m: f"Reason: {'new kernel ' + m.group(1) if m.group(1) else 'system updates'}. The NAS will be available again shortly."),
    ("^(.*)\\. NAS běží dál z dočasného", lambda m: f"{tr(m.group(1))}. The NAS keeps running from the temporary system (ext4). Details: {m.group(2)}"),
    ("^Z adresy (\\S+) bylo", lambda m: f"{m.group(2)} failed sign-in attempts to the administration from {m.group(1)} ("
     + {"špatné jméno nebo heslo": "wrong user name or password", "špatný kód z aplikace": "wrong app code"}.get(m.group(3), m.group(3))
     + "). Further attempts from it are blocked for 15 minutes."),
    ("^SMART (.*): ", lambda m: f"SMART {m.group(1)}: " + (f"disk problem ({m.group(3)})" if m.lastindex and m.lastindex >= 3 and m.group(3) is not None
                                                          else _EV_SMART.get(m.group(2), m.group(2)))),
    ("^(.+): (chyba čtení", lambda m: f"{m.group(1)}: {_EV_ZED.get(m.group(2), m.group(2))}" + (f" – {m.group(3)}" if m.group(3) else "")),
    ("^(.+): disk (.*) – (OK", lambda m: f"{m.group(1)}: disk {m.group(2)} – {_EV_HEALTH.get(m.group(3), m.group(3))}"),
    ("^(.+): (kontrola dat|dopočítání", lambda m: f"{m.group(1)}: " + ("data check (scrub)" if m.group(2) == "kontrola dat" else "data rebuild (resilver)")
     + " finished" + (" – errors found" if m.group(0).endswith("nalezeny chyby") else " without errors")),
    ("^(.+): stav (\\S+)$", lambda m: f"{m.group(1)}: state {_EV_HEALTH.get(m.group(2), m.group(2))}"),
    ("^kontrola dat \\(scrub\\) (.*) – opraveno", lambda m: f"data check (scrub) {m.group(1)} – repaired "
     + ("nothing" if m.group(2) == "nic" else m.group(2)) + f", took {m.group(3)}, errors: {m.group(4)}"),
    ("^(kontrola dat \\(scrub\\)|dopočítávání", lambda m: ("data check (scrub)" if m.group(1).startswith("kontrola") else "data rebuild (resilver)")
     + f" running since {m.group(2)} – {m.group(3).replace(',', '.')} %" + (f", {m.group(4)} to go" if m.group(4) else "")),
    ("program only", None),
    ("^jen program, bez restartu", lambda m: f"program only, no restart · {_plural(m.group(1), 'saved version')}"),
    ("^Debian \\+ Holbox", lambda m: f"Debian + Holbox + settings, with restart · {_plural(m.group(1), 'state')}"),
    ("^(\\d+) (?:uložená verze", lambda m: _plural(m.group(1), "saved version")),
    ("^systém na ZFS", lambda m: f"system on ZFS · {_plural(m.group(1), 'state')}"),
    ("^Místo nepřibude", lambda m: f"No extra space. The data will be on {m.group(1)} disks – survives {m.group(2)} disk failure" + ("" if m.group(2) == "1" else "s") + "."),
    ("^(\\d+) (?:složka", lambda m: _plural(m.group(1), "folder")),
    ("^(\\d+) (?:soubor", lambda m: _plural(m.group(1), "file")),
]


def _fn_for(pat):
    for key, fn in _FN:
        if fn and pat.startswith(key):
            return fn
    return None


def _rules(src, name):
    a = src.find(f"const {name} = [")
    if a < 0:
        return []
    i, out = a + len(f"const {name} = ["), []
    while i < len(src):
        m = re.compile(r"[\s,]*(?://[^\n]*\n[\s,]*)*").match(src, i)
        i = m.end()
        if src.startswith("];", i):
            break
        if not src.startswith("[/", i):
            nl = src.find("\n", i)
            i = nl + 1 if nl >= 0 else len(src)
            continue
        pat, flags, i = _js_regex(src, i + 1)
        m = re.compile(r"\s*,\s*").match(src, i)
        i = m.end()
        rep = None
        if src[i] in "\"'":
            s, i = _js_string(src, i)
            rep = re.sub(r"\$(\d)", r"\\g<\1>", s.replace("\\", "\\\\")).replace("$&", "\\g<0>")
        else:
            rep = _template_fn(src, i) or _fn_for(pat)
        end = src.find("]", i)
        depth, k = 0, i                                  # konec položky: odpovídající „]“
        while k < len(src):
            ch = src[k]
            if ch in "\"'`":
                q = ch
                k += 1
                while k < len(src) and src[k] != q:
                    k += 2 if src[k] == "\\" else 1
            elif ch in "([{":
                depth += 1
            elif ch in ")}":
                depth -= 1
            elif ch == "]":
                if depth == 0:
                    end = k
                    break
                depth -= 1
            k += 1
        i = end + 1
        if rep is None:
            continue
        try:
            rx = re.compile(_py_pattern(pat), (re.S if "s" in flags else 0) | (re.I if "i" in flags else 0))
        except re.error:
            continue
        out.append((rx, rep, "g" in flags))
    return out


def _load():
    global _DATA
    with _LOCK:
        if _DATA is not None:
            return _DATA
        src = ""
        try:
            with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "i18n.js"), encoding="utf-8") as f:
                src = f.read()
        except OSError:
            pass
        en = {}
        a = src.find("const I18N_EN = {")
        b = src.find("\n};", a)
        if a >= 0 and b > a:
            for m in re.finditer(r'"((?:[^"\\\n]|\\.)*)"\s*:\s*"((?:[^"\\\n]|\\.)*)"', src[a:b]):
                try:
                    en[json.loads('"' + m.group(1) + '"')] = json.loads('"' + m.group(2) + '"')
                except ValueError:
                    pass
        m = re.search(r"const I18N_EXACT = new Set\(\[(.*?)\]\)", src, re.S)
        exact = set(json.loads("[" + m.group(1) + "]")) if m else set()
        keys = sorted((k for k in en if len(k.strip()) >= 5 and en[k] != k and k not in en[k] and k not in exact), key=len, reverse=True)
        word = None
        if keys:
            parts = []
            for k in keys:
                p = re.escape(k)
                if re.match(r"[^\W\d_]", k):
                    p = r"(?<![^\W\d_])" + p
                if re.search(r"[^\W\d_]\Z", k):
                    p += r"(?![^\W\d_])"
                parts.append(p)
            word = re.compile("|".join(parts))
        _DATA = {"en": en, "word": word, "re": _rules(src, "I18N_RE"), "first": _rules(src, "I18N_RE_FIRST"),
                 "events": _rules(src, "I18N_EVENTS"), "parts": _rules(src, "I18N_EV_PARTS")}
        return _DATA


def tr(s):
    """Stejně jako tr() v i18n.js (bez vlastních názvů poolů)."""
    if not s or not re.search(r"[A-Za-zÀ-ž]", s):
        return s
    d = _load()
    t = s.strip()
    tn = re.sub(r"\s+", " ", t)
    if t in d["en"]:
        return s.replace(t, d["en"][t], 1)
    if tn in d["en"]:
        return s.replace(t, d["en"][tn], 1)
    for rx, rep, _g in d["first"]:
        if rx.search(tn):
            return s.replace(t, rx.sub(rep, tn, count=1), 1)
    r = d["word"].sub(lambda m: d["en"][m.group(0)], s) if d["word"] else s
    for rx, rep, g in d["re"]:
        r = rx.sub(rep, r, count=0 if g else 1)
    return r


def tr_event(s):
    """Stejně jako trEvent() v i18n.js: titulek / text upozornění do angličtiny."""
    if not s:
        return s
    try:
        d = _load()
        for rx, rep, _g in d["events"]:
            if rx.search(s):
                return rx.sub(rep, s, count=1)
        r = s
        for rx, rep, g in d["parts"]:
            r = rx.sub(rep, r, count=0 if g else 1)
        return r if r != s else tr(s)
    except Exception:                                # překlad nesmí zablokovat upozornění
        return s
