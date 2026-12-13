# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – web: upozornění: Telegram, e-mail, centrum upozornění, události ZFS."""
import json
import os
import re
import secrets
import socket
import threading
import time
from datetime import datetime
from flask import jsonify, request
from archaweb.core import (CONF, CmdError, EVENTS, EVENTS_KEEP, STATIC, WATCH, app, config, load_json,
    login_required, need, priv, run, save_json)


# ---------------------------------------------------------------- upozornění do mobilu (Telegram) a e-mailem
NOTIFY_LEVELS = {"bad": ("bad",), "warn": ("bad", "warn"), "all": ("bad", "warn", "info", "ok")}


def push_all(level, title, text, force=False):
    """Nové upozornění do Telegramu a e-mailem (co je zapnuté) – na pozadí, 3 pokusy; výpadek internetu nesmí zdržet NAS.
    force = uživatel si tuto zprávu výslovně vyžádal (např. „upozornit i na úspěšnou zálohu“) → bez ohledu na úroveň kanálu."""
    chans = []
    tg = tg_conf()
    if tg.get("enabled") and tg.get("chat_id") and (force or level in NOTIFY_LEVELS.get(tg.get("level"), ())):
        chans.append(("telegram", lambda: tg_send(level, title, text, tg)))
    m = mail_conf()
    if m.get("enabled") and m.get("user") and (force or level in NOTIFY_LEVELS.get(m.get("level"), ())):
        chans.append(("e-mail", lambda: mail_send(level, title, text, m)))

    def worker(name, send):
        for wait in (0, 30, 300):
            time.sleep(wait)
            if send() is None:
                return
        print(f"{name}: zprávu se nepodařilo odeslat:", title, flush=True)
    for name, send in chans:
        threading.Thread(target=worker, args=(name, send), daemon=True).start()


# ---------------------------------------------------------------- Telegram
# Vlastní bot uživatele (@BotFather → token); chat zjistí NAS sám z první zprávy, kterou uživatel botovi pošle.

TG_DEFAULT = {"enabled": False, "token": "", "chat_id": "", "chat_name": "", "bot": "", "level": "warn"}
TG_TOKEN_RE = re.compile(r"^\d{5,12}:[A-Za-z0-9_-]{30,50}$")


def tg_conf():
    return dict(TG_DEFAULT, **(config().get("telegram") or {}))


def tg_api(token, method, payload=None):
    """Volání Bot API → (data, chyba)."""
    import urllib.error
    import urllib.request
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{method}",
                                 data=json.dumps(payload or {}).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            d = json.loads(e.read())
        except ValueError:
            return None, f"HTTP {e.code}"
    except Exception as e:
        return None, str(getattr(e, "reason", e))[:200]
    if not d.get("ok"):
        desc = d.get("description", "chyba")
        return None, "neplatný token bota" if d.get("error_code") == 401 else desc
    return d.get("result"), None


def _lang_en():
    return config().get("lang", "cs") == "en"


def _tr_msg(title, text):
    """Rozhraní v angličtině → upozornění do Telegramu a e-mailu také anglicky (stejný slovník jako web)."""
    if not _lang_en():
        return title, text
    from archaweb.i18n_srv import tr_event
    return tr_event(title), "\n".join(tr_event(x) for x in (text or "").split("\n")) if text else text


def tg_send(level, title, text, tg=None):
    import html
    tg = tg or tg_conf()
    title, text = _tr_msg(title, text)
    icon = {"bad": "🚨", "warn": "⚠️", "ok": "✅", "info": "ℹ️"}.get(level, "🔔")
    msg = f"{icon} <b>{html.escape(socket.gethostname())}: {html.escape(title)}</b>" + (f"\n{html.escape(text)}" if text else "")
    _r, err = tg_api(tg["token"], "sendMessage", {"chat_id": tg["chat_id"], "text": msg[:4000], "parse_mode": "HTML",
                                                   "disable_notification": level in ("ok", "info")})
    return err


def tg_view(tg):
    v = {k: tg[k] for k in ("enabled", "chat_id", "chat_name", "bot", "level")}
    v.update(host=socket.gethostname(), has_token=bool(tg["token"]), botfather="https://t.me/BotFather", botfather_qr=qr_svg("https://t.me/BotFather"))
    if tg["bot"]:
        v.update(bot_url=f"https://t.me/{tg['bot']}", bot_qr=qr_svg(f"https://t.me/{tg['bot']}"))
    return v


@app.get("/api/telegram")
@login_required
def api_telegram():
    return jsonify(tg_view(tg_conf()))


@app.post("/api/telegram")
@login_required
def api_telegram_save():
    d = request.get_json() or {}
    tg = tg_conf()
    need(d.get("level") in NOTIFY_LEVELS, "neznámá úroveň")
    tok = str(d.get("token") or "").strip()
    if tok == "-":                                 # smazat bota
        tg.update(token="", bot="", chat_id="", chat_name="", enabled=False)
    elif tok and tok != tg["token"]:
        need(TG_TOKEN_RE.match(tok), "token bota vypadá jako 123456789:ABC… (z @BotFather)")
        me, err = tg_api(tok, "getMe")
        need(me, f"Telegram token nepřijal: {err}")
        tg.update(token=tok, bot=me.get("username", ""), chat_id="", chat_name="")
    if "chat_id" in d and str(d["chat_id"]).strip() != str(tg["chat_id"]):
        cid = str(d["chat_id"]).strip()
        need(cid == "" or re.match(r"^-?\d{1,20}$", cid), "ID chatu je číslo")
        tg.update(chat_id=cid, chat_name="")
    tg["enabled"] = bool(d.get("enabled")) and bool(tg["token"]) and bool(tg["chat_id"])
    tg["level"] = d["level"]
    c = config()
    c["telegram"] = tg
    c.pop("ntfy", None)                            # ntfy odstraněno v 1.14.0
    save_json(CONF, c)
    return jsonify(tg_view(tg))


@app.post("/api/telegram/detect")
@login_required
def api_telegram_detect():
    """Najít chat z posledních zpráv, které uživatel poslal botovi."""
    tg = tg_conf()
    need(tg["token"], "nejdřív ulož token bota")
    upd, err = tg_api(tg["token"], "getUpdates", {"limit": 50, "timeout": 0})
    need(upd is not None, f"Telegram: {err}")
    chats = {}
    for u in upd:
        ch = (u.get("message") or u.get("my_chat_member") or {}).get("chat")
        if ch:
            chats[str(ch["id"])] = ch.get("title") or " ".join(x for x in (ch.get("first_name"), ch.get("last_name")) if x) or ch.get("username", "")
    need(chats, "žádná zpráva – pošli botovi v Telegramu libovolnou zprávu (např. /start) a zkus to znovu")
    cid, name = list(chats.items())[-1]            # poslední, kdo psal
    tg.update(chat_id=cid, chat_name=name)
    c = config()
    c["telegram"] = tg
    save_json(CONF, c)
    return jsonify(tg_view(tg))


@app.post("/api/telegram/test")
@login_required
def api_telegram_test():
    tg = tg_conf()
    need(tg["token"] and tg["chat_id"], "nejdřív nastav bota a chat")
    err = tg_send("ok", "Zkušební upozornění", "Funguje to! Sem budou chodit upozornění z NASu.", tg)
    need(err is None, f"zprávu se nepodařilo odeslat: {err}")
    return jsonify({"ok": True})


# ---------------------------------------------------------------- E-mail
# Gmail (nebo jiná schránka) přes SMTP. U Gmailu je potřeba 16místné heslo aplikace
# (myaccount.google.com/apppasswords – jen se zapnutým dvoufázovým ověřením), běžné heslo Google nepřijme.

MAIL_PROVIDERS = {
    "gmail": {"server": "smtp.gmail.com", "port": 587, "security": "starttls", "domains": ("gmail.com", "googlemail.com")},
    "seznam": {"server": "smtp.seznam.cz", "port": 465, "security": "ssl", "domains": ("seznam.cz", "email.cz", "post.cz", "spoluzaci.cz")},
}
MAIL_DEFAULT = {"enabled": False, "provider": "gmail", "server": "smtp.gmail.com", "port": 587, "security": "starttls",
                "user": "", "password": "", "to": "", "level": "warn"}
MAIL_RE = re.compile(r"^[^@\s<>,;]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,}$")
GOOGLE_APPPW = "https://myaccount.google.com/apppasswords"
GOOGLE_2SV = "https://myaccount.google.com/signinoptions/twosv"


def mail_conf():
    return dict(MAIL_DEFAULT, **(config().get("mail") or {}))


def mail_send(level, title, text, m=None, attach=None):
    """Odeslat e-mail → None, nebo srozumitelná chyba. attach=(název, bajty PDF) → příloha."""
    import html
    import smtplib
    import ssl
    from email.message import EmailMessage
    from email.utils import formataddr, make_msgid
    m = m or mail_conf()
    host = socket.gethostname()
    en = _lang_en()
    title, text = _tr_msg(title, text)
    icon = {"bad": "🚨", "warn": "⚠️", "ok": "✅", "info": "ℹ️"}.get(level, "🔔")
    color = {"bad": "#C21F1F", "warn": "#B45309", "ok": "#3E7C17"}.get(level, "#1D4ED8")
    kind = ({"bad": "Error", "warn": "Warning", "ok": "OK"} if en else {"bad": "Chyba", "warn": "Varování", "ok": "V pořádku"}).get(
        level, "Information" if en else "Informace")
    L = {"admin": "NAS administration" if en else "Správa NASu", "open": "Open NAS administration" if en else "Otevřít správu NASu",
         "foot": "Automatic notification from Holbox NAS" if en else "Automatické upozornění z Holbox NAS",
         "what": "choose what is sent on the Notifications page" if en else "co se posílá, nastavíš na stránce Upozornění"}
    ip = next((a for a in run("hostname", "-I", check=False).split() if "." in a), host)
    when = datetime.now().strftime("%Y-%m-%d %H:%M" if en else "%d.%m.%Y %H:%M")
    e = html.escape
    msg = EmailMessage()
    msg["Subject"] = f"{icon} {host}: {title}"
    msg["From"] = formataddr((f"Holbox NAS {host}", m["user"]))
    msg["To"] = m["to"] or m["user"]
    msg["Message-ID"] = make_msgid(domain=m["user"].split("@")[-1])
    msg.set_content(f"{title}\n{when} · {kind} · Holbox NAS {host} ({ip})\n\n{text}\n\n--\n{L["admin"]}: https://{ip}\n")
    # stejný styl jako HTML notifikace z Proxmoxu: karta, barevný pruh s logem a štítkem, nadpis v barvě stavu
    msg.add_alternative(f"""<html><body style="margin:0;padding:0;background:#f4f4f4;font-family:Arial,Helvetica,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#f4f4f4;padding:24px 0;">
<tr><td align="center">
<table width="480" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:6px;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,0.1);">
<tr><td style="background:#2563EB;padding:14px 20px;border-bottom:3px solid #1E40AF;">
<table width="100%" cellpadding="0" cellspacing="0"><tr>
<td style="color:#ffffff;font-size:17px;font-weight:bold;letter-spacing:1px;"><img src="cid:archalogo" alt="" width="28" height="28" style="vertical-align:middle;margin-right:8px;border:0;">HOLBOX <span style="font-weight:normal;color:#BFDBFE;">NAS</span></td>
<td align="right"><span style="display:inline-block;background:rgba(255,255,255,0.25);color:#ffffff;font-size:11px;font-weight:bold;letter-spacing:0.5px;padding:4px 10px;border-radius:10px;">{e(host.upper())}</span></td>
</tr></table>
</td></tr>
<tr><td style="padding:20px;">
<div style="font-size:16px;font-weight:bold;color:{color};margin-bottom:4px;">{icon} {e(title)}</div>
<div style="font-size:12px;color:#888;margin-bottom:12px;">{when} &middot; {kind} &middot; {e(host)} ({e(ip)})</div>
{f'<div style="font-size:13px;color:#333;margin-bottom:16px;line-height:1.45;white-space:pre-wrap;">{e(text)}</div>' if text else ''}
<a href="https://{e(ip)}" style="display:inline-block;background:#2563EB;color:#ffffff;text-decoration:none;font-size:13px;font-weight:bold;padding:8px 16px;border-radius:4px;">{L["open"]}</a>
</td></tr>
<tr><td style="padding:12px 20px;background:#fafafa;font-size:11px;color:#aaa;">{L["foot"]} {e(host)} ({e(ip)}) &middot; {L["what"]}</td></tr>
</table>
</td></tr>
</table>
</body></html>""", subtype="html")
    try:
        with open(os.path.join(STATIC, "mail-logo.png"), "rb") as f:
            msg.get_payload()[1].add_related(f.read(), "image", "png", cid="<archalogo>", filename="holbox-nas.png")
    except OSError:
        pass
    if attach:
        msg.add_attachment(attach[1], maintype="application", subtype="pdf", filename=attach[0])
    try:
        ctx = ssl.create_default_context()
        if m["security"] == "ssl":
            srv = smtplib.SMTP_SSL(m["server"], int(m["port"]), timeout=20, context=ctx)
        else:
            srv = smtplib.SMTP(m["server"], int(m["port"]), timeout=20)
            if m["security"] == "starttls":
                srv.starttls(context=ctx)
        with srv:
            if m["password"]:
                srv.login(m["user"], m["password"])
            srv.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        return ("Gmail heslo nepřijal – je potřeba 16místné heslo aplikace (ne heslo ke Gmailu) a zapnuté dvoufázové ověření"
                if m["provider"] == "gmail" else "server nepřijal e-mail nebo heslo")
    except smtplib.SMTPRecipientsRefused:
        return "server odmítl adresu příjemce"
    except smtplib.SMTPException as e:
        return f"server odpověděl chybou: {str(e)[:200]}"
    except ssl.SSLError as e:
        return f"chyba šifrovaného spojení (zkontroluj port a zabezpečení): {str(e)[:120]}"
    except OSError as e:
        return f"nepodařilo se spojit se serverem {m['server']}:{m['port']} – {str(getattr(e, 'strerror', None) or e)[:120]}"
    return None


def mail_view(m):
    v = {k: m[k] for k in ("enabled", "provider", "server", "port", "security", "user", "to", "level")}
    v.update(has_password=bool(m["password"]), host=socket.gethostname(), apppw_url=GOOGLE_APPPW, twosv_url=GOOGLE_2SV,
             apppw_qr=qr_svg(GOOGLE_APPPW), providers={k: {x: p[x] for x in ("server", "port", "security")} for k, p in MAIL_PROVIDERS.items()})
    return v


@app.get("/api/mail")
@login_required
def api_mail():
    return jsonify(mail_view(mail_conf()))


@app.post("/api/mail")
@login_required
def api_mail_save():
    d = request.get_json() or {}
    m = mail_conf()
    need(d.get("level", m["level"]) in NOTIFY_LEVELS, "neznámá úroveň")
    prov = d.get("provider", m["provider"])
    need(prov in MAIL_PROVIDERS or prov == "other", "neznámý poskytovatel")
    user = str(d.get("user", m["user"])).strip()
    need(user == "" or MAIL_RE.match(user), "e-mailová adresa vypadá jako jmeno@gmail.com")
    to = str(d.get("to", m["to"])).strip()
    need(to == "" or MAIL_RE.match(to), "adresa příjemce vypadá jako jmeno@domena.cz")
    if prov in MAIL_PROVIDERS:
        m.update({k: MAIL_PROVIDERS[prov][k] for k in ("server", "port", "security")})
    else:
        srv = str(d.get("server", m["server"])).strip()
        need(re.match(r"^[A-Za-z0-9.-]{1,253}$", srv), "zadej adresu SMTP serveru (např. smtp.domena.cz)")
        try:
            port = int(d.get("port", m["port"]))
        except (TypeError, ValueError):
            port = 0
        need(0 < port < 65536, "port je číslo (obvykle 587 nebo 465)")
        need(d.get("security", m["security"]) in ("starttls", "ssl", "none"), "neznámé zabezpečení")
        m.update(server=srv, port=port, security=d.get("security", m["security"]))
    pw = str(d.get("password") or "")
    if pw == "-":
        m["password"] = ""
    elif pw:
        pw = pw.strip()
        if prov == "gmail":
            pw = re.sub(r"\s", "", pw)             # Google ho ukazuje ve skupinách „abcd efgh ijkl mnop“
            need(re.fullmatch(r"[A-Za-z]{16}", pw), "heslo aplikace Google má 16 písmen (např. abcd efgh ijkl mnop) – běžné heslo ke Gmailu nefunguje")
        need(len(pw) <= 200 and "\n" not in pw, "neplatné heslo")
        m["password"] = pw
    if user != m["user"] and not pw and prov == "gmail":
        m["password"] = ""                         # jiný účet Google = jiné heslo aplikace
    m.update(provider=prov, user=user, to=to, level=d.get("level", m["level"]))
    m["enabled"] = bool(d.get("enabled")) and bool(m["user"]) and bool(m["password"] or prov == "other")   # vlastní server smí být bez hesla
    c = config()
    c["mail"] = m
    save_json(CONF, c)
    return jsonify(mail_view(m))


@app.post("/api/mail/test")
@login_required
def api_mail_test():
    m = mail_conf()
    need(m["user"] and (m["password"] or m["provider"] == "other"), "nejdřív vyplň e-mail a heslo aplikace")
    err = mail_send("ok", "Zkušební upozornění", "Funguje to! Sem budou chodit upozornění z NASu.", m)
    need(err is None, err or "")
    return jsonify({"ok": True, "to": m["to"] or m["user"]})


# ---------------------------------------------------------------- upozornění

_ev_lock = threading.Lock()


def notify(level, title, text="", key=None, t=None, force=False):
    """Nové upozornění (level ok/info/warn/bad). Stejný klíč do 10 min se jen sečte (×N) – proti záplavě chyb."""
    t = int(t or time.time())
    with _ev_lock:
        ev = load_json(EVENTS, [])
        if key:
            for e in reversed(ev[-50:]):
                if e.get("key") == key and t - e["t"] < 600:
                    e["count"] = e.get("count", 1) + 1
                    e["t"], e["read"] = t, False
                    save_json(EVENTS, ev)
                    return
        ev.append({"id": secrets.token_hex(6), "t": t, "level": level, "title": title, "text": text,
                   "key": key, "count": 1, "read": False})
        save_json(EVENTS, ev[-EVENTS_KEEP:])
    push_all(level, title, text, force)            # nové upozornění i do mobilu (opakování do 10 min ne)


def scan_summary(pool):
    try:
        return pool_status(pool)["scan"]
    except CmdError:
        return ""


def zed_event(e):
    """Událost ZFS (ze zedletu) → srozumitelné upozornění."""
    sub, pool, vdev = e.get("sub", ""), e.get("pool", ""), e.get("vdev", "")
    dev = resolve(vdev).replace("/dev/", "") if vdev and os.path.exists(vdev) else vdev.rsplit("/", 1)[-1]
    tag = disk_tag(vdev) if vdev else ""             # sdb · sériové č. · pozice ve skříni
    P = config().get("pool_labels", {}).get(pool, pool)
    cls = e.get("class", "")
    if cls.startswith("ereport.fs.zfs."):
        kind = cls.rsplit(".", 1)[-1]
        what = {"io": "chyba čtení/zápisu", "checksum": "poškozená data (chyba kontrolního součtu)",
                "data": "neopravitelná chyba dat", "probe_failure": "disk neodpovídá",
                "delay": "disk odpovídá velmi pomalu"}.get(kind)
        if not what:
            return
        heal = selfheal_start(pool, P, vdev, tag, e.get("t")) if kind == "checksum" else None
        if heal is True:
            return                                     # nejdřív samo ověřit (kontrola dat), hlásit až výsledek
        notify("warn" if kind in ("checksum", "delay") else "bad", f"{P}: {what}" + (" znovu" if heal == "repeat" else "")
               + (f" – {tag}" if tag else ""),
               "Stejný disk vrátil poškozená data znovu do měsíce. ZFS je opravil z ostatních disků, ale zkontroluj kabel / slot "
               "disku, a když se chyby vrátí, disk vyměň." if heal == "repeat" else
               "ZFS chybu zaznamenal a v redundantním poolu ji opraví z ostatních disků. Opakuje-li se, disk vyměň."
               if kind != "data" else "Některé soubory mohou být poškozené – podrobnosti v Úložiště a disky.",
               key=f"ereport:{pool}:{kind}:{dev}", t=e.get("t"))
    elif sub in ("statechange",) or cls == "resource.fs.zfs.statechange":
        st = e.get("vstate", "")
        lvl = {"ONLINE": "ok", "DEGRADED": "warn", "OFFLINE": "warn"}.get(st, "bad")
        notify(lvl, f"{P}: disk {tag or '?'} – {healthCzPy(st)}",
               "Disk je zpět v pořádku." if st == "ONLINE" else "Pool může běžet bez ochrany – zkontroluj Úložiště a disky.",
               key=f"state:{pool}:{dev}:{st}", t=e.get("t"))
    elif sub == "scrub_start":
        notify("info", f"{P}: spuštěna kontrola dat (scrub)", t=e.get("t"))
    elif sub in ("scrub_finish", "resilver_finish") and selfheal_finish(pool, P, sub, e.get("t")):
        return
    elif sub == "scrub_abort" and load_json(SELFHEAL, {}).get(pool):
        st = load_json(SELFHEAL, {})
        st.pop(pool, None)
        save_json(SELFHEAL, st)
        notify("warn", f"{P}: ověření opravených dat přerušeno",
               "Kontrola dat byla zastavena dřív, než ověřila opravu. Spusť ji znovu v Úložiště a disky (Kontrola dat).", t=e.get("t"))
    elif sub in ("scrub_finish", "resilver_finish"):
        scan = scan_summary(pool)
        if not re.search(r"(scrub repaired|resilvered) .* with \d+ errors", scan):
            # výsledek už nejde přečíst (pool mezitím odpojený / smazaný, třeba USB disk po záloze) – bez verdiktu
            notify("info", f"{P}: {'kontrola dat' if sub == 'scrub_finish' else 'dopočítání dat (resilver)'} dokončena", t=e.get("t"))
            return
        bad = not re.search(r"with 0 errors", scan)
        rep = re.search(r"scrub repaired (\S+) in", scan)
        rep = rep.group(1) if rep and rep.group(1) not in ("0", "0B") else ""
        stale = stale_clear(pool) if sub == "scrub_finish" and not bad and not rep else ""
        notify("warn" if bad else "info" if rep else "ok",
               f"{P}: {'kontrola dat' if sub == 'scrub_finish' else 'dopočítání dat (resilver)'} dokončena"
               + (" – nalezeny chyby" if bad else f" – opraveno {rep}, data v pořádku" if rep else " bez chyb"),
               zfs_cz(scan) + (f" Kontrola ověřila všechna data, proto Holbox vynuloval stará počítadla chyb disků ({stale}). "
                               "Když se chyby na stejném disku do měsíce vrátí, zkontroluj kabel / slot." if stale else ""),
               t=e.get("t"))
    elif sub == "scrub_abort":
        notify("info", f"{P}: kontrola dat zastavena", t=e.get("t"))
    elif sub == "resilver_start":
        notify("info", f"{P}: začalo dopočítávání dat na disk (resilver)", "Po dokončení bude pool opět chráněný.", t=e.get("t"))
    elif sub in ("vdev_remove", "removal"):
        try:                                       # po výměně / odebrání disku v Holboxu pool zůstane v pořádku – není to chyba
            ok = pool_status(pool).get("state") == "ONLINE"
        except CmdError:
            ok = False
        notify("info" if ok else "bad", f"{P}: disk {tag or '?'} odebrán" + (" – pool je v pořádku" if ok else ""),
               key=f"rm:{pool}:{dev}", t=e.get("t"))


SELFHEAL = "/var/lib/mininas/selfheal.json"        # samoopravy poškozených bloků čekající na ověření (kontrola dat)
HEAL_REPEAT = 30 * 86400                           # stejný disk znovu do 30 dní = už to není náhoda → varovat hned


def selfheal_start(pool, P, vdev, tag, t=None):
    """Chyba kontrolního součtu: ZFS blok už opravil z ostatních disků. Místo varování nejdřív ověřit – spustit
    kontrolu dat (běží-li, počkat na ni). Vrací False, když se má varovat hned (disk se opakuje)."""
    st = load_json(SELFHEAL, {})
    disk = (vdev or "?").rsplit("/", 1)[-1]
    hist = st.get("_hist", {})
    if any(time.time() - x < HEAL_REPEAT for x in hist.get(disk, [])):
        return "repeat"                                # stejný disk znovu do měsíce → varování hned
    rec = st.get(pool) or {"t": int(t or time.time()), "disks": [], "tags": [], "verify": 0}
    if disk not in rec["disks"]:
        rec["disks"].append(disk)
        rec.setdefault("tags", []).append(tag or disk)
    fresh = pool not in st
    st[pool] = rec
    save_json(SELFHEAL, st)
    if fresh:
        notify("info", f"{P}: ZFS opravil poškozená data" + (f" – {tag}" if tag else ""),
               "Disk vrátil poškozený blok, ZFS ho opravil z ostatních disků. Holbox teď sám spustí kontrolu dat a dá vědět výsledek.",
               key=f"selfheal:{pool}", t=t)
        try:
            if not pool_status(pool).get("scan_kind"):
                run("zpool", "scrub", pool)          # běží-li kontrola / resilver, výsledek přijde s jejím koncem
        except CmdError as ex:
            print("selfheal scrub:", ex, flush=True)
    return True


def stale_clear(pool):
    """Po kontrole dat bez chyb a bez oprav (ruční i automatické): počítadla chyb disků jsou stará (např. chvilkové
    odpojení USB disku), protože kontrola přečetla a ověřila všechna data. Vynulovat je, ať pool nesvítí varováním.
    Jen když jsou všechny disky ONLINE. Vrací popis disků, kterým se počítadla nulovala ("" = nic)."""
    try:
        ps = pool_status(pool)
    except CmdError:
        return ""
    if ps.get("state") != "ONLINE" or not re.search(r"scrub repaired (0|0B) in .*? with 0 errors", ps.get("scan", "")):
        return ""
    leaves = []

    def walk(n):
        if n.get("dev") or n.get("guid"):
            leaves.append(n)
        for c in n.get("children", []):
            walk(c)
    for v in ps.get("vdevs", []):
        walk(v)
    if any(n.get("state") not in ("ONLINE", "AVAIL", "INUSE") for n in leaves):
        return ""
    hit = [n for n in leaves if any((n.get(k) or "0") not in ("0", "") for k in ("read", "write", "cksum"))]
    if not hit:
        return ""
    run("zpool", "clear", pool, check=False)
    st = load_json(SELFHEAL, {})
    hist = st.setdefault("_hist", {})
    for n in hit:                                     # do historie → opakování na stejném disku do měsíce varuje hned
        d = n["name"].rsplit("/", 1)[-1]
        hist[d] = [x for x in hist.get(d, []) if time.time() - x < HEAL_REPEAT] + [int(time.time())]
    save_json(SELFHEAL, st)
    return ", ".join(disk_tag(n["name"]) for n in hit)


def selfheal_finish(pool, P, sub, t=None):
    """Konec kontroly dat u poolu s čekající samoopravou. True = vyřízeno (běžné oznámení konce se nepošle)."""
    st = load_json(SELFHEAL, {})
    rec = st.get(pool)
    if not rec:
        return False
    try:
        ps = pool_status(pool)
    except CmdError:
        return False
    if sub == "resilver_finish":                     # po dopočítání disku teprve ověřit
        if not ps.get("scan_kind"):
            run("zpool", "scrub", pool, check=False)
        return False
    m = re.search(r"scrub repaired (\S+) in .*? with (\d+) errors", ps.get("scan", ""))
    if not m:
        return False
    repaired, errors = m.group(1), int(m.group(2))
    disks = ", ".join(rec.get("tags") or rec.get("disks", []))

    def done(level, title, text):
        st.pop(pool, None)
        hist = st.setdefault("_hist", {})
        for d in rec.get("disks", []):
            hist[d] = [x for x in hist.get(d, []) if time.time() - x < HEAL_REPEAT] + [int(time.time())]
        save_json(SELFHEAL, st)
        notify(level, title, text, t=t)
        return True
    if errors:
        return done("bad", f"{P}: neopravitelná chyba dat", "Kontrola dat našla data, která nejde opravit – podrobnosti v Úložiště a disky.")
    leaves = []

    def walk(n):
        if n.get("dev"):
            leaves.append(n)
        for c in n.get("children", []):
            walk(c)
    for v in ps.get("vdevs", []):
        walk(v)
    rw_bad = any((n.get(k) or "0") not in ("0", "") for n in leaves for k in ("read", "write"))
    # kontrola bez oprav přečetla a ověřila všechna data → i staré chyby čtení/zápisu (chvilkové odpojení) neplatí
    if repaired in ("0", "0B") and ps.get("state") == "ONLINE" and all(
            n.get("state") in ("ONLINE", "AVAIL", "INUSE") for n in leaves):
        run("zpool", "clear", pool, check=False)
        return done("ok", f"{P}: poškozená data opravena a ověřena",
                    f"ZFS opravil poškozený blok na disku {disks}. Kontrola dat potom nenašla žádnou další chybu, proto Holbox "
                    "vynuloval počítadla chyb. Jestli se to na stejném disku do měsíce zopakuje, dá vědět hned.")
    if repaired not in ("0", "0B") and rec.get("verify", 0) < 1 and not rw_bad:
        rec["verify"] = rec.get("verify", 0) + 1     # tahle kontrola chybu teprve opravila → ještě jedna, ověřovací
        st[pool] = rec
        save_json(SELFHEAL, st)
        notify("info", f"{P}: kontrola dat opravila {repaired} – ověřuji", "Holbox spustil ještě jednu kontrolu, která opravu ověří.", t=t)
        run("zpool", "scrub", pool, check=False)
        return True
    return done("warn", f"{P}: disk opakovaně vrací poškozená data – {disks}",
                f"Ani ověřovací kontrola nebyla čistá (opraveno {repaired}). Data jsou zatím v pořádku (ZFS je opravil), ale disk "
                "zkontroluj: nejdřív kabel / slot, a když se chyby vrátí, disk vyměň.")


def healthCzPy(h):
    return {"ONLINE": "OK", "DEGRADED": "degradovaný", "FAULTED": "vadný", "UNAVAIL": "nedostupný", "OFFLINE": "odpojený",
            "REMOVED": "vyjmutý", "SUSPENDED": "pozastavený"}.get(h, h or "?")


def health_hint(h):
    """Co znamená stav poolu a co dělat – text upozornění (zvoneček, Telegram, e-mail)."""
    if h == "SUSPENDED":
        return ("Disk přestal odpovídat (vytažený, uvolněný kabel nebo porucha) – pool je pozastavený a data teď nejdou číst ani zapisovat. "
                "Zapoj disk zpět a v Úložiště a disky klikni na Vymazat chyby.")
    if h in ("FAULTED", "UNAVAIL"):
        return "Pool nemůže fungovat – chybí nebo selhaly disky. Zkontroluj zapojení disků v Úložiště a disky."
    return "Pool běží dál, ale nemusí být chráněný proti výpadku dalšího disku. Zkontroluj Úložiště a disky."


def ingest_events():
    """Události od ZED, záloh a kontroly jádra – soubor patří rootovi, předává je pomocník."""
    for line in priv("events_take").get("lines", []):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("src") == "zed":
            zed_event(e)
        elif e.get("title"):
            title = str(e["title"])
            m = re.match(r"^SMART (/dev/[\w/-]+):", title) if e.get("src") == "smart" else None
            if m:                                  # hláška smartd: k zařízení doplnit sériové číslo a pozici
                title = f"SMART {disk_tag(m.group(1))}:" + title[m.end():]
            notify(e.get("level", "info") if e.get("level") in ("ok", "info", "warn", "bad") else "info",
                   title[:200], str(e.get("text", ""))[:2000], t=e.get("t"), force=e.get("force") is True)


def watch_pools():
    """Změna stavu poolu a zaplnění 80/90/95 % – ohlásit jednou (stav se pamatuje i přes restart)."""
    w = load_json(WATCH, {})
    cur = {}
    for p in pools():
        pct = round(100 * p.get("usable_used", p["alloc"]) / max(p.get("usable", p["size"]), 1))
        lvl = 95 if pct >= 95 else 90 if pct >= 90 else 80 if pct >= 80 else 0
        cur[p["name"]] = {"health": p["health"], "full": lvl}
        old = w.get(p["name"])
        if old is None:
            if p["health"] != "ONLINE":
                notify("bad", f"{p['label']}: stav {healthCzPy(p['health'])}", health_hint(p["health"]))
            continue
        if old["health"] != p["health"]:
            ok = p["health"] == "ONLINE"
            notify("ok" if ok else "bad", f"{p['label']}: " + ("opět v pořádku" if ok else f"stav {healthCzPy(p['health'])}"),
                   "" if ok else health_hint(p["health"]))
        if lvl > old.get("full", 0):
            notify("bad" if lvl >= 90 else "warn", f"{p['label']}: zaplněno {pct} %",
                   "ZFS při zaplnění nad 80–90 % výrazně zpomaluje. Uvolni místo, smaž staré snapshoty nebo pool rozšiř.")
    if cur != w:
        save_json(WATCH, cur)


def event_watcher():
    n = 0
    while True:
        try:
            ingest_events()
            if n % 12 == 0:
                watch_pools()
        except Exception as e:  # noqa – hlídač nesmí spadnout
            print("event watcher:", e, flush=True)
        n += 1
        time.sleep(5)


@app.get("/api/events")
@login_required
def api_events():
    ev = load_json(EVENTS, [])[::-1]
    return jsonify({"events": ev, "unread": sum(not e["read"] for e in ev)})


@app.post("/api/events/read")
@login_required
def api_events_read():
    with _ev_lock:
        ev = load_json(EVENTS, [])
        for e in ev:
            e["read"] = True
        save_json(EVENTS, ev)
    return jsonify({"ok": True})


@app.delete("/api/events")
@login_required
def api_events_clear():
    with _ev_lock:
        save_json(EVENTS, [])
    return jsonify({"ok": True})


def scrub_schedule():
    """Automatická měsíční kontrola z balíčku zfsutils-linux (cron: 2. neděle v měsíci)."""
    try:
        return any(re.match(r"^\s*[^#].*zfs-linux/scrub", l) for l in open("/etc/cron.d/zfsutils-linux"))
    except OSError:
        return False


# Odkazy na ostatní části webu (až na konci souboru – části se navzájem volají,
# import tady funguje v libovolném pořadí načtení).
from archaweb.settings import qr_svg
from archaweb.storage import disk_tag, pool_status, pools, resolve, zfs_cz
