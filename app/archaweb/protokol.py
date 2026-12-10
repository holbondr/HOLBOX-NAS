# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – servisní protokol v PDF.

Jednou za měsíc (a kdykoli na požádání) NAS sepíše přehledný protokol: systém, pooly a jejich zaplnění
za období, disky (SMART), kontrola dat (scrub), zálohy, snapshoty, upozornění v období, UPS,
zabezpečení a doporučení. Hodí se pro vlastní přehled i pro správce, který NAS spravuje někomu jinému.
Data bere ze stejných pohledů jako správa (bez HTTP, přímo v procesu)."""
import io
import json
import os
import re
import socket
import threading
import time
from datetime import datetime, timedelta

from flask import jsonify, request, send_file

from archaweb.core import AUDIT, EVENTS, VERSION, app, config, load_json, login_required, need, save_json

PROT_DIR = "/var/lib/mininas/protokoly"
PROT_CONF = os.path.join(PROT_DIR, "nastaveni.json")
PROT_KEEP = 36                                        # nejstarší protokoly nad tento počet se smažou
NAME_RE = re.compile(r"^protokol-\d{4}-\d{2}(-\d{2}_\d{4})?\.pdf$")
FONT_DIR = "/usr/share/fonts/truetype/dejavu"
_lock = threading.Lock()

T = {
    "cs": dict(
        title="Servisní protokol", sub="Holbox NAS", period="Období", made="Vytvořeno", host="Server",
        month_names=["leden", "únor", "březen", "duben", "květen", "červen", "červenec", "srpen", "září", "říjen", "listopad", "prosinec"],
        last30="posledních 30 dní",
        verdict={"ok": "Vše v pořádku", "warn": "Vyžaduje pozornost", "bad": "Problém – řešit co nejdřív"},
        s_sys="Systém", s_pools="Úložiště (pooly)", s_disks="Disky (SMART)", s_backup="Zálohy", s_snap="Snapshoty",
        s_events="Upozornění v období", s_ups="Záložní zdroj (UPS)", s_sec="Zabezpečení", s_rec="Doporučení",
        k_ver="Verze Holboxu", k_os="Systém", k_kernel="Jádro", k_zfs="ZFS", k_up="Běží bez restartu", k_cpu="Procesor / paměť",
        k_upd="Aktualizace",
        upd_ok="aktuální", upd_new="k dispozici verze {v}",
        p_head=["Pool", "Stav", "Rozložení", "Využito", "Volno", "Změna za období"],
        scrub="Kontrola dat (scrub)", scrub_never="zatím neproběhla",
        d_head=["Disk", "Pool", "Typ", "Stav", "Teplota", "Provoz", "Poznámka"],
        d_ok="v pořádku", d_warn="pozor", d_bad="porucha", d_na="SMART nehlásí", d_sleep="spí",
        b_head=["Úloha", "Kam", "Poslední úspěch", "Výsledek", "Plán"],
        b_none="Není nastavená žádná záloha.", b_res={"ok": "OK", "fail": "chyba", "error": "chyba", "": "–"},
        kinds={"b2": "cloud B2", "usb": "USB disk", "ssh": "jiný NAS", "pair": "jiný Holbox", "local": "jiný pool", "smb": "síťová složka"},
        sched={"daily": "denně", "weekly": "týdně", "hourly": "každou hodinu", "monthly": "měsíčně", "manual": "ručně"},
        sn_head=["Složka", "Snapshotů", "Automaticky (hodinové / denní)"], sn_none="Žádné snapshoty.", sn_off="ne",
        e_none="Žádné upozornění.", e_head=["Kdy", "Úroveň", "Upozornění"], e_more="… a dalších {n}",
        e_levels={"bad": "chyba", "warn": "varování", "ok": "ok", "info": "info"},
        e_sum="Chyb: {bad}, varování: {warn}, ostatních: {rest}. Akcí ve správě: {audit}, z toho nepovedených: {fail}.",
        u_none="UPS není připojená.", u_model="Model", u_state="Stav", u_batt="Baterie", u_run="Výdrž", u_load="Zátěž",
        u_states={"ol": "ze sítě", "ob": "na baterii", "lb": "slabá baterie"},
        sec_2fa="Dvoufázové ověření", sec_cert="Certifikát HTTPS", sec_upd="Automatická údržba systému",
        sec_hl="Hlídač ransomwaru", sec_notify="Upozornění do mobilu / e-mailu", sec_lock="Zablokované pokusy o přihlášení v období",
        on="zapnuto", off="vypnuto", until="platí do {d}",
        r_none="Žádná doporučení – NAS je v pořádku.",
        r_cap="Pool {p} je zaplněný z {c} % – uvolni místo nebo přidej disky.",
        r_health="Pool {p} není v pořádku (stav {s}) – podívej se na stránku Úložiště a disky.",
        r_scrub="Pool {p}: kontrola dat (scrub) neproběhla přes {d} dní – spusť ji na stránce Úložiště a disky.",
        r_disk="Disk {d}: {r}.",
        r_bk_fail="Záloha „{n}“ naposledy skončila chybou – podívej se do jejího logu.",
        r_bk_old="Záloha „{n}“ se nepovedla už {d} dní.",
        r_bk_none="Není nastavená žádná záloha – data v NASu jsou chráněná jen snapshoty.",
        r_upd="Je k dispozici aktualizace Holboxu na verzi {v}.",
        r_2fa="Zapni dvoufázové ověření přihlášení do správy (Nastavení).",
        r_notify="Zapni upozornění do Telegramu nebo e-mailem, ať se o poruše dozvíš hned.",
        r_ups_batt="UPS hlásí, že je potřeba vyměnit baterii.",
        r_cert="Certifikát HTTPS vyprší za {d} dní.",
        r_bad_ev="V období bylo {n} chybových upozornění – projdi je ve zvonečku.",
        foot="Holbox NAS {v} · {h} · strana {p}",
        note="Protokol vytvořil NAS automaticky z vlastních údajů. Hodnoty SMART a stav poolů jsou ke dni vytvoření."),
    "en": dict(
        title="Service report", sub="Holbox NAS", period="Period", made="Created", host="Server",
        month_names=["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
        last30="last 30 days",
        verdict={"ok": "All good", "warn": "Needs attention", "bad": "Problem – act soon"},
        s_sys="System", s_pools="Storage (pools)", s_disks="Disks (SMART)", s_backup="Backups", s_snap="Snapshots",
        s_events="Notifications in the period", s_ups="Uninterruptible power supply (UPS)", s_sec="Security", s_rec="Recommendations",
        k_ver="Holbox version", k_os="System", k_kernel="Kernel", k_zfs="ZFS", k_up="Running since restart", k_cpu="CPU / memory",
        k_upd="Updates",
        upd_ok="up to date", upd_new="version {v} available",
        p_head=["Pool", "State", "Layout", "Used", "Free", "Change in period"],
        scrub="Data check (scrub)", scrub_never="not run yet",
        d_head=["Disk", "Pool", "Type", "State", "Temp.", "Power-on", "Note"],
        d_ok="healthy", d_warn="attention", d_bad="failing", d_na="no SMART", d_sleep="asleep",
        b_head=["Job", "Target", "Last success", "Result", "Schedule"],
        b_none="No backup is configured.", b_res={"ok": "OK", "fail": "error", "error": "error", "": "–"},
        kinds={"b2": "B2 cloud", "usb": "USB disk", "ssh": "another NAS", "pair": "another Holbox", "local": "another pool", "smb": "network folder"},
        sched={"daily": "daily", "weekly": "weekly", "hourly": "hourly", "monthly": "monthly", "manual": "manual"},
        sn_head=["Folder", "Snapshots", "Automatic (hourly / daily)"], sn_none="No snapshots.", sn_off="no",
        e_none="No notifications.", e_head=["When", "Level", "Notification"], e_more="… and {n} more",
        e_levels={"bad": "error", "warn": "warning", "ok": "ok", "info": "info"},
        e_sum="Errors: {bad}, warnings: {warn}, other: {rest}. Actions in the administration: {audit}, failed: {fail}.",
        u_none="No UPS is connected.", u_model="Model", u_state="State", u_batt="Battery", u_run="Runtime", u_load="Load",
        u_states={"ol": "on mains", "ob": "on battery", "lb": "low battery"},
        sec_2fa="Two-factor authentication", sec_cert="HTTPS certificate", sec_upd="Automatic system maintenance",
        sec_hl="Ransomware guard", sec_notify="Notifications to phone / e-mail", sec_lock="Blocked login attempts in the period",
        on="on", off="off", until="valid until {d}",
        r_none="No recommendations – the NAS is in good shape.",
        r_cap="Pool {p} is {c} % full – free up space or add disks.",
        r_health="Pool {p} is not healthy (state {s}) – see the Storage and disks page.",
        r_scrub="Pool {p}: no data check (scrub) for over {d} days – start one on the Storage and disks page.",
        r_disk="Disk {d}: {r}.",
        r_bk_fail="Backup “{n}” last ended with an error – check its log.",
        r_bk_old="Backup “{n}” has not succeeded for {d} days.",
        r_bk_none="No backup is configured – the data on the NAS is protected by snapshots only.",
        r_upd="A Holbox update to version {v} is available.",
        r_2fa="Turn on two-factor authentication for the administration (Settings).",
        r_notify="Turn on Telegram or e-mail notifications so you learn about a failure right away.",
        r_ups_batt="The UPS reports that its battery needs replacing.",
        r_cert="The HTTPS certificate expires in {d} days.",
        r_bad_ev="There were {n} error notifications in the period – review them in the bell menu.",
        foot="Holbox NAS {v} · {h} · page {p}",
        note="The NAS created this report automatically from its own data. SMART values and pool state are as of the creation date."),
}


def _en():
    return config().get("lang", "cs") == "en"


def prot_conf():
    return dict({"enabled": True, "mail": False, "telegram": False}, **load_json(PROT_CONF, {}))


# ---------------------------------------------------------------- sběr dat

def _view(fn, **args):
    """Pohled správy zavolaný přímo v procesu (bez přihlášení přes HTTP) → slovník."""
    try:
        with app.test_request_context("/", query_string=args):
            r = fn.__wrapped__() if hasattr(fn, "__wrapped__") else fn()
            return r.get_json() if hasattr(r, "get_json") else r
    except Exception as e:  # noqa – jedna chybějící část nesmí shodit celý protokol
        print("protokol:", getattr(fn, "__name__", fn), e, flush=True)
        return {}


def collect(start, end):
    from archaweb.backups import api_backup
    from archaweb.monitor import api_overview, api_usage
    from archaweb.shares import api_snapshots
    from archaweb.storage import api_disks_smart, api_storage
    from archaweb.system import api_tls, api_update_state
    d = {"start": start, "end": end, "now": time.time()}
    d["ov"] = _view(api_overview)
    d["st"] = _view(api_storage)
    d["smart"] = _view(api_disks_smart)
    d["bk"] = _view(api_backup)
    d["usage"] = _view(api_usage)
    d["snap"] = _view(api_snapshots)
    d["tls"] = _view(api_tls)
    d["upd"] = _view(api_update_state)
    d["events"] = [e for e in load_json(EVENTS, []) if start <= e.get("t", 0) < end]
    audit = []
    try:
        for line in open(AUDIT, errors="replace"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if start <= r.get("t", 0) < end:
                audit.append(r)
    except OSError:
        pass
    d["audit"] = audit
    d["totp"] = bool(config().get("totp"))
    d["maint"] = bool((config().get("maint") or {}).get("enabled"))
    return d


# ---------------------------------------------------------------- vyhodnocení

def _gb(n):
    if n is None:
        return "–"
    for u, f in (("TB", 1e12), ("GB", 1e9), ("MB", 1e6)):
        if abs(n) >= f:
            return f"{n / f:.1f} {u}".replace(".", ",") if not _en() else f"{n / f:.1f} {u}"
    return f"{n / 1e3:.0f} kB"


def _date(t, hm=False):
    if not t:
        return "–"
    return datetime.fromtimestamp(t).strftime(("%Y-%m-%d" if _en() else "%d. %m. %Y") + (" %H:%M" if hm else ""))


def _pool_growth(d):
    """Zaplnění poolů za období z historie (vzorek á 5 min) → {pool: (první, poslední, kapacita, body[])}"""
    out = {}
    for s in (d["usage"].get("history") or []):
        if not d["start"] <= s.get("t", 0) < d["end"]:
            continue
        for p, (used, size) in (s.get("p") or {}).items():
            o = out.setdefault(p, {"first": used, "last": used, "size": size, "pts": []})
            o["last"], o["size"] = used, size
            o["pts"].append((s["t"], used / size * 100 if size else 0))
    return out


def recommendations(d, t):
    rec = []                                                       # (úroveň, text)
    now = d["now"]
    scan = {s.get("name"): s for s in (d["st"].get("status") or [])}
    for p in d["ov"].get("pools") or []:
        cap = p.get("cap") or 0
        if p.get("health") != "ONLINE":
            rec.append(("bad", t["r_health"].format(p=p["name"], s=p.get("health"))))
        if cap >= 90:
            rec.append(("bad", t["r_cap"].format(p=p["name"], c=cap)))
        elif cap >= 80:
            rec.append(("warn", t["r_cap"].format(p=p["name"], c=cap)))
        ts = (scan.get(p["name"]) or {}).get("scan_done_ts")
        if not ts or now - ts > 40 * 86400:
            rec.append(("warn", t["r_scrub"].format(p=p["name"], d=40)))
    disks = {x["path"]: x for x in d["st"].get("disks") or []}
    for path, sm in (d["smart"] or {}).items():
        if isinstance(sm, dict) and sm.get("verdict") in ("warn", "bad"):
            name = (disks.get(path) or {}).get("model") or path
            rec.append((sm["verdict"], t["r_disk"].format(d=f"{name} ({path})", r=", ".join(sm.get("reasons") or []))))
    jobs = d["bk"].get("jobs") or []
    if not jobs:
        rec.append(("warn", t["r_bk_none"]))
    for j in jobs:
        if not j.get("enabled", True):
            continue
        st = j.get("state") or {}
        if st.get("result") not in (None, "", "ok") and not st.get("running"):
            rec.append(("bad", t["r_bk_fail"].format(n=j.get("name", ""))))
        elif st.get("last_ok") and now - st["last_ok"] > 8 * 86400 and (j.get("schedule") or {}).get("kind") in ("daily", "hourly", "weekly"):
            rec.append(("warn", t["r_bk_old"].format(n=j.get("name", ""), d=int((now - st["last_ok"]) // 86400))))
    sm = d["ov"].get("summary") or {}
    upd = sm.get("update") or {}
    if upd.get("available"):
        rec.append(("warn", t["r_upd"].format(v=upd.get("candidate"))))
    if not d["totp"]:
        rec.append(("warn", t["r_2fa"]))
    if not sm.get("telegram") and not sm.get("mail"):
        rec.append(("warn", t["r_notify"]))
    if (sm.get("ups") or {}).get("replace"):
        rec.append(("bad", t["r_ups_batt"]))
    exp = ((d["tls"].get("cert") or {}).get("expires"))
    if exp and exp - now < 30 * 86400:
        rec.append(("warn", t["r_cert"].format(d=max(0, int((exp - now) // 86400)))))
    nbad = sum(1 for e in d["events"] if e.get("level") == "bad")
    if nbad:
        rec.append(("warn", t["r_bad_ev"].format(n=nbad)))
    rec.sort(key=lambda r: r[0] != "bad")
    return rec


# ---------------------------------------------------------------- PDF

def render(d, label):
    from reportlab.graphics.charts.lineplots import LinePlot
    from reportlab.graphics.shapes import Drawing, String
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    for n, f in (("DV", "DejaVuSans.ttf"), ("DVB", "DejaVuSans-Bold.ttf")):
        if n not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(n, os.path.join(FONT_DIR, f)))
    t = T["en" if _en() else "cs"]
    host = socket.gethostname()
    BLUE, INK, MUTED, LINE = colors.HexColor("#2563EB"), colors.HexColor("#111827"), colors.HexColor("#6B7280"), colors.HexColor("#E5E7EB")
    LVH = {"ok": "#15803D", "warn": "#B45309", "bad": "#C21F1F", "info": "#1D4ED8"}
    LV = {k: colors.HexColor(v) for k, v in LVH.items()}
    st_n = ParagraphStyle("n", fontName="DV", fontSize=9, leading=12, textColor=INK, alignment=TA_LEFT)
    st_s = ParagraphStyle("s", parent=st_n, fontSize=8, leading=10, textColor=MUTED)
    st_h = ParagraphStyle("h", parent=st_n, fontName="DVB", fontSize=12.5, leading=16, spaceBefore=10, spaceAfter=4, textColor=BLUE)
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    P = lambda s, st=st_n: Paragraph(esc(s), st)

    def table(head, rows, widths):
        data = [[Paragraph(f"<b>{esc(h)}</b>", st_s) for h in head]] + [[c if hasattr(c, "wrap") else P(c) for c in r] for r in rows]
        tb = Table(data, colWidths=[w * mm for w in widths], repeatRows=1)
        tb.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), 0.8, BLUE), ("LINEBELOW", (0, 1), (-1, -1), 0.3, LINE),
                                ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                                ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]))
        return tb

    def kv(rows):
        tb = Table([[P(k, st_s), P(v)] for k, v in rows], colWidths=[52 * mm, 122 * mm])
        tb.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.3, LINE), ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5), ("LEFTPADDING", (0, 0), (-1, -1), 3)]))
        return tb

    colored = lambda text, lv: Paragraph(f'<font color="{LVH.get(lv, LVH["info"])}"><b>{esc(text)}</b></font>', st_n)
    rec = recommendations(d, t)
    verdict = "bad" if any(r[0] == "bad" for r in rec) else "warn" if rec else "ok"
    ov, sm = d["ov"], d["ov"].get("summary") or {}
    s = []
    # hlavička
    head = Table([[Paragraph(f'<font color="#FFFFFF" size="17"><b>HOLBOX</b></font> <font color="#BFDBFE" size="12">NAS</font>', st_n),
                   Paragraph(f'<para alignment="right"><font color="#FFFFFF" size="13"><b>{esc(t["title"])}</b></font><br/>'
                             f'<font color="#DBEAFE" size="9">{esc(host)} · {esc(label)}</font></para>', st_n)]],
                 colWidths=[70 * mm, 104 * mm], rowHeights=[17 * mm])
    head.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), BLUE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                              ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                              ("LINEBELOW", (0, 0), (-1, -1), 2, colors.HexColor("#1E40AF"))]))
    s += [head, Spacer(1, 5 * mm)]
    s.append(kv([(t["host"], f'{host} ({ov.get("ip", "")})' if ov.get("ip") else host),
                 (t["period"], f'{_date(d["start"])} – {_date(d["end"] - 1)}'), (t["made"], _date(d["now"], True))]))
    vb = Table([[Paragraph(f'<font color="#FFFFFF" size="12"><b>{"✓" if verdict == "ok" else "!"}  {esc(t["verdict"][verdict])}</b></font>', st_n)]],
               colWidths=[174 * mm])
    vb.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), LV[verdict]), ("TOPPADDING", (0, 0), (-1, -1), 6),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
    s += [Spacer(1, 4 * mm), vb]
    # doporučení
    s.append(P(t["s_rec"], st_h))
    if rec:
        s.append(table(["", ""], [[colored("●", lv), P(txt)] for lv, txt in rec], [6, 168]))
    else:
        s.append(P(t["r_none"]))
    # systém
    upd = sm.get("update") or {}
    mem = ov.get("mem") or {}
    s.append(P(t["s_sys"], st_h))
    up = int(ov.get("uptime") or 0)
    s.append(kv([(t["k_ver"], VERSION), (t["k_upd"], t["upd_new"].format(v=upd.get("candidate")) if upd.get("available") else t["upd_ok"]),
                 (t["k_os"], ov.get("os", "")), (t["k_kernel"], ov.get("kernel", "")), (t["k_zfs"], ov.get("zfs", "")),
                 (t["k_cpu"], f'{ov.get("cpus", "?")} × CPU · RAM {_gb(mem.get("total"))}'),
                 (t["k_up"], f'{up // 86400} d {up % 86400 // 3600} h')]))
    # pooly
    growth = _pool_growth(d)
    scan = {x.get("name"): x for x in (d["st"].get("status") or [])}
    rows = []
    for p in ov.get("pools") or []:
        g = growth.get(p["name"])
        ch = "–"
        if g:
            diff = g["last"] - g["first"]
            ch = ("+" if diff >= 0 else "−") + _gb(abs(diff))
        lay = (p.get("layout") or {}).get("label", "")
        used, usable = p.get("usable_used"), p.get("usable")
        rows.append([P(p.get("label") or p["name"]), colored(p.get("health", "?"), "ok" if p.get("health") == "ONLINE" else "bad"),
                     P(lay), P(f'{_gb(used)} ({p.get("cap", 0)} %)'), P(_gb((usable or 0) - (used or 0)) if usable else _gb(p.get("free"))), P(ch)])
    s.append(P(t["s_pools"], st_h))
    if rows:
        s.append(table(t["p_head"], rows, [30, 22, 26, 36, 26, 34]))
        for p in ov.get("pools") or []:
            sc = scan.get(p["name"]) or {}
            txt = (sc.get("en" if _en() else "cs") or {}).get("scan") if not _en() else sc.get("scan")
            s.append(Paragraph(f'<b>{esc(p.get("label") or p["name"])}</b> – {esc(t["scrub"])}: {esc(txt or t["scrub_never"])}', st_s))
        lbl = {p["name"]: p.get("label") or p["name"] for p in ov.get("pools") or []}
        pts = {lbl[k]: v["pts"] for k, v in growth.items() if len(v["pts"]) > 1 and k in lbl}   # jen pooly, které ještě existují
        if pts:
            dr = Drawing(174 * mm, 46 * mm)
            lp = LinePlot()
            lp.x, lp.y, lp.width, lp.height = 12 * mm, 8 * mm, 155 * mm, 33 * mm
            step = max(1, max(len(v) for v in pts.values()) // 300)
            lp.data = [[(x, y) for x, y in v[::step]] for v in pts.values()]
            pal = [BLUE, colors.HexColor("#0D9488"), colors.HexColor("#D97706"), colors.HexColor("#7C3AED")]
            for i in range(len(lp.data)):
                lp.lines[i].strokeColor, lp.lines[i].strokeWidth = pal[i % 4], 1.4
            lp.yValueAxis.valueMin, lp.yValueAxis.valueMax = 0, 100
            lp.yValueAxis.valueSteps = [0, 25, 50, 75, 100]
            lp.yValueAxis.labels.fontName = lp.xValueAxis.labels.fontName = "DV"
            lp.yValueAxis.labels.fontSize = lp.xValueAxis.labels.fontSize = 7
            lp.yValueAxis.labelTextFormat = "%d %%"
            lp.xValueAxis.valueMin, lp.xValueAxis.valueMax = d["start"], d["end"]
            days = (d["end"] - d["start"]) / 86400
            lp.xValueAxis.valueSteps = [d["start"] + i * 86400 * max(1, round(days / 6)) for i in range(7) if i * max(1, round(days / 6)) <= days]
            lp.xValueAxis.labelTextFormat = lambda v: datetime.fromtimestamp(v).strftime("%d.%m.")
            lp.yValueAxis.gridStrokeColor, lp.yValueAxis.visibleGrid = LINE, 1
            dr.add(lp)
            for i, k in enumerate(pts):
                dr.add(String(14 * mm + i * 40 * mm, 43 * mm, f"■ {k}", fontName="DV", fontSize=8, fillColor=pal[i % 4]))
            s += [Spacer(1, 2 * mm), dr]
    # disky
    disks = d["st"].get("disks") or []
    rows = []
    for x in disks:
        sm_ = (d["smart"] or {}).get(x["path"]) or {}
        if sm_.get("supported"):
            v = sm_.get("verdict", "ok")
            stt = colored({"ok": t["d_ok"], "warn": t["d_warn"], "bad": t["d_bad"]}[v], v)
            note = ", ".join(sm_.get("reasons") or [])
            if sm_.get("wear") is not None:
                note = (note + "; " if note else "") + f'SSD {sm_["wear"]} %'
        else:
            stt, note = P(t["d_sleep"] if sm_.get("standby") else t["d_na"], st_s), ""
        hours = sm_.get("hours")
        rows.append([P(f'{x.get("model") or x["name"]} ({x["name"]})'), P(x.get("pool") or ("sys" if x.get("system") else "–")),
                     P("SSD" if x.get("ssd") else "HDD"), stt, P(f'{sm_["temp"]} °C' if sm_.get("temp") else "–"),
                     P(f"{hours // 24} d" if isinstance(hours, int) else "–"), P(note, st_s)])
    s.append(P(t["s_disks"], st_h))
    s.append(table(t["d_head"], rows, [44, 18, 12, 22, 14, 16, 48]) if rows else P("–"))
    # zálohy
    s.append(P(t["s_backup"], st_h))
    jobs = d["bk"].get("jobs") or []
    if jobs:
        rows = []
        for j in jobs:
            st = j.get("state") or {}
            res = st.get("result") or ""
            kind = j.get("type") or ("b2" if j.get("bucket") else "")
            rows.append([P(j.get("name", "")), P(t["kinds"].get(kind, kind or "–")), P(_date(st.get("last_ok"), True)),
                         colored(t["b_res"].get(res, res), "ok" if res == "ok" else "bad") if res else P("–"),
                         P(t["sched"].get((j.get("schedule") or {}).get("kind", ""), "–") if j.get("enabled", True) else t["off"])])
        s.append(table(t["b_head"], rows, [54, 28, 36, 20, 36]))
    else:
        s.append(P(t["b_none"]))
    # snapshoty
    s.append(P(t["s_snap"], st_h))
    snaps = d["snap"].get("snapshots") or []
    pol = d["snap"].get("policies") or {}
    cnt = {}
    for x in snaps:
        cnt[x["dataset"]] = cnt.get(x["dataset"], 0) + 1
    names = sorted(set(cnt) | set(pol))
    if names:
        s.append(table(t["sn_head"], [[P(n), P(cnt.get(n, 0)), P(f'{pol[n].get("hourly", 0)} / {pol[n].get("daily", 0)}' if n in pol else t["sn_off"])]
                                      for n in names], [90, 30, 54]))
    else:
        s.append(P(t["sn_none"]))
    # upozornění v období
    s.append(P(t["s_events"], st_h))
    ev = sorted(d["events"], key=lambda e: e.get("t", 0), reverse=True)
    nb = sum(1 for e in ev if e.get("level") == "bad")
    nw = sum(1 for e in ev if e.get("level") == "warn")
    nfail = sum(1 for a in d["audit"] if not a.get("ok", True))
    s.append(P(t["e_sum"].format(bad=nb, warn=nw, rest=len(ev) - nb - nw, audit=len(d["audit"]), fail=nfail), st_s))
    imp = [e for e in ev if e.get("level") in ("bad", "warn")]
    if imp:
        from archaweb.i18n_srv import tr_event
        tr = tr_event if _en() else (lambda x: x)
        rows = [[P(_date(e["t"], True)), colored(t["e_levels"].get(e["level"], e["level"]), e["level"]),
                 Paragraph(f'<b>{esc(tr(e.get("title", "")))}</b>' + (f' ×{e["count"]}' if e.get("count", 1) > 1 else "")
                           + (f'<br/>{esc(tr(e.get("text", "")))[:400]}' if e.get("text") else ""), st_s)] for e in imp[:25]]
        s.append(Spacer(1, 2 * mm))
        s.append(table(t["e_head"], rows, [30, 20, 124]))
        if len(imp) > 25:
            s.append(P(t["e_more"].format(n=len(imp) - 25), st_s))
    # UPS
    ups = sm.get("ups") or {}
    s.append(P(t["s_ups"], st_h))
    if ups.get("model") or ups.get("state"):
        s.append(kv([(t["u_model"], ups.get("model", "")), (t["u_state"], t["u_states"].get(ups.get("state"), ups.get("state", ""))),
                     (t["u_batt"], f'{ups.get("charge", 0):.0f} %'), (t["u_run"], f'{int(ups.get("runtime") or 0) // 60} min'),
                     (t["u_load"], f'{ups.get("load", 0):.0f} %')]))
    else:
        s.append(P(t["u_none"]))
    # zabezpečení
    s.append(P(t["s_sec"], st_h))
    cert = d["tls"].get("cert") or {}
    locks = sum(e.get("count", 1) for e in d["events"] if (e.get("key") or "").startswith("lockout-"))
    hl = sm.get("hlidac") or {}
    s.append(kv([(t["sec_2fa"], t["on"] if d["totp"] else t["off"]),
                 (t["sec_cert"], t["until"].format(d=_date(cert.get("expires"))) if cert.get("expires") else "–"),
                 (t["sec_upd"], t["on"] if d["maint"] else t["off"]),
                 (t["sec_hl"], t["on"] if hl.get("enabled") else t["off"]),
                 (t["sec_notify"], ", ".join(x for x, on in (("Telegram", sm.get("telegram")), ("e-mail", sm.get("mail"))) if on) or t["off"]),
                 (t["sec_lock"], str(locks))]))
    s += [Spacer(1, 6 * mm), P(t["note"], st_s)]

    def page(cv, doc):
        cv.saveState()
        cv.setFont("DV", 7.5)
        cv.setFillColor(MUTED)
        cv.drawString(18 * mm, 10 * mm, t["foot"].format(v=VERSION, h=host, p=doc.page))
        cv.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=14 * mm, bottomMargin=16 * mm,
                            title=f'{t["title"]} – {host} – {label}', author="Holbox NAS", creator=f"Holbox NAS {VERSION}")
    flow, i = [], 0
    while i < len(s):                     # nadpis sekce nikdy sám na konci strany – drží se s následujícím obsahem
        if isinstance(s[i], Paragraph) and s[i].style is st_h and i + 1 < len(s):
            flow.append(KeepTogether(s[i:i + 2]))
            i += 2
        else:
            flow.append(s[i])
            i += 1
    doc.build(flow, onFirstPage=page, onLaterPages=page)
    return buf.getvalue()


# ---------------------------------------------------------------- vytvoření, seznam, rozeslání

def _month_bounds(y, m):
    a = datetime(y, m, 1)
    b = datetime(y + (m == 12), m % 12 + 1, 1)
    return a.timestamp(), b.timestamp()


def make(month=None):
    """month=(rok, měsíc) → měsíční protokol; None → posledních 30 dní (na požádání). → název souboru"""
    t = T["en" if _en() else "cs"]
    now = datetime.now()
    if month:
        start, end = _month_bounds(*month)
        label = f'{t["month_names"][month[1] - 1]} {month[0]}'
        name = f"protokol-{month[0]:04d}-{month[1]:02d}.pdf"
    else:
        end = now.timestamp()
        start = (now - timedelta(days=30)).timestamp()
        label = t["last30"]
        name = now.strftime("protokol-%Y-%m-%d_%H%M.pdf")
    with _lock:
        pdf = render(collect(start, end), label)
        os.makedirs(PROT_DIR, mode=0o750, exist_ok=True)
        tmp = os.path.join(PROT_DIR, "." + name)
        with open(tmp, "wb") as f:
            f.write(pdf)
        os.replace(tmp, os.path.join(PROT_DIR, name))
        files = sorted(x for x in os.listdir(PROT_DIR) if NAME_RE.match(x))
        for old in files[:-PROT_KEEP]:
            os.unlink(os.path.join(PROT_DIR, old))
    return name, label


def listing():
    try:
        files = [x for x in os.listdir(PROT_DIR) if NAME_RE.match(x)]
    except OSError:
        files = []
    out = []
    for x in files:
        st = os.stat(os.path.join(PROT_DIR, x))
        out.append({"name": x, "size": st.st_size, "t": int(st.st_mtime), "monthly": len(x) == len("protokol-2026-11.pdf")})
    return sorted(out, key=lambda r: r["t"], reverse=True)


def tg_document(name, data, caption):
    """Poslat PDF do Telegramu (sendDocument, multipart) → None nebo chyba."""
    import secrets
    import urllib.request
    from archaweb.notify import tg_conf
    tg = tg_conf()
    if not (tg.get("token") and tg.get("chat_id")):
        return "Telegram není nastavený"
    b = "----holbox" + secrets.token_hex(8)
    parts = []
    for k, v in (("chat_id", str(tg["chat_id"])), ("caption", caption[:1000])):
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append(f'--{b}\r\nContent-Disposition: form-data; name="document"; filename="{name}"\r\nContent-Type: application/pdf\r\n\r\n'.encode()
                 + data + b"\r\n")
    parts.append(f"--{b}--\r\n".encode())
    req = urllib.request.Request(f'https://api.telegram.org/bot{tg["token"]}/sendDocument', data=b"".join(parts),
                                 headers={"Content-Type": f"multipart/form-data; boundary={b}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return None if json.loads(r.read()).get("ok") else "Telegram soubor nepřijal"
    except Exception as e:  # noqa
        return str(getattr(e, "reason", e))[:200]


def deliver(name, label):
    """Rozeslat hotový protokol podle nastavení (e-mail jako příloha, Telegram jako soubor)."""
    from archaweb.notify import mail_conf, mail_send
    c = prot_conf()
    data = open(os.path.join(PROT_DIR, name), "rb").read()
    en = _en()
    title = f"Service report – {label}" if en else f"Servisní protokol – {label}"
    errs = []
    m = mail_conf()
    if c.get("mail") and m.get("server") and m.get("user"):
        e = mail_send("info", title, "The monthly NAS service report is attached (PDF)." if en else
                      "V příloze je měsíční servisní protokol NASu (PDF).", attach=(name, data))
        if e:
            errs.append("e-mail: " + e)
    if c.get("telegram"):
        e = tg_document(name, data, f"📄 {socket.gethostname()}: {title}")
        if e:
            errs.append("Telegram: " + e)
    return errs


def protokol_watcher():
    """Prvního dne v měsíci (po 6:00) vytvoří protokol za uplynulý měsíc – jen pokud NAS běžel už v tom měsíci."""
    from archaweb.notify import notify
    time.sleep(240)
    os.makedirs(PROT_DIR, mode=0o750, exist_ok=True)
    since_f = os.path.join(PROT_DIR, ".od")
    if not os.path.exists(since_f):
        open(since_f, "w").write(str(int(time.time())))
    while True:
        try:
            c = prot_conf()
            now = datetime.now()
            y, m = (now.year, now.month - 1) if now.month > 1 else (now.year - 1, 12)
            name = f"protokol-{y:04d}-{m:02d}.pdf"
            since = float(open(since_f).read().strip() or 0)
            start, end = _month_bounds(y, m)
            if c.get("enabled") and now.hour >= 6 and since < end - 86400 and not os.path.exists(os.path.join(PROT_DIR, name)):
                name, label = make((y, m))
                errs = deliver(name, label)
                notify("warn" if errs else "info", "Servisní protokol je připravený",
                       "Měsíční servisní protokol (PDF) najdeš na stránce Upozornění." + ("\n" + "\n".join(errs) if errs else ""))
        except Exception as e:  # noqa
            print("protokol:", e, flush=True)
        time.sleep(3600)


# ---------------------------------------------------------------- API

@app.get("/api/protokol")
@login_required
def api_protokol():
    from archaweb.notify import mail_conf, tg_conf
    m, tg = mail_conf(), tg_conf()
    return jsonify({"conf": prot_conf(), "list": listing(), "mail_ok": bool(m.get("server") and m.get("user")),
                    "tg_ok": bool(tg.get("token") and tg.get("chat_id"))})


@app.post("/api/protokol")
@login_required
def api_protokol_save():
    from archaweb.audit import audit
    d = request.get_json() or {}
    c = {k: bool(d.get(k)) for k in ("enabled", "mail", "telegram")}
    os.makedirs(PROT_DIR, mode=0o750, exist_ok=True)
    save_json(PROT_CONF, c)
    audit("Servisní protokol: měsíčně " + ("zapnuto" if c["enabled"] else "vypnuto"))
    return api_protokol()


@app.post("/api/protokol/create")
@login_required
def api_protokol_create():
    from archaweb.audit import audit
    d = request.get_json() or {}
    name, label = make()
    errs = deliver(name, label) if d.get("send") else []
    audit("Servisní protokol vytvořen" + (" a odeslán" if d.get("send") else ""), ok=not errs, err="; ".join(errs))
    return jsonify({"ok": True, "name": name, "errors": errs})


@app.get("/api/protokol/file/<name>")
@login_required
def api_protokol_file(name):
    need(NAME_RE.match(name) and os.path.exists(os.path.join(PROT_DIR, name)), "protokol nenalezen")
    return send_file(os.path.join(PROT_DIR, name), mimetype="application/pdf",
                     as_attachment=request.args.get("dl") == "1", download_name=f"{socket.gethostname()}-{name}")


@app.post("/api/protokol/delete")
@login_required
def api_protokol_delete():
    from archaweb.audit import audit
    name = str((request.get_json() or {}).get("name", ""))
    need(NAME_RE.match(name) and os.path.exists(os.path.join(PROT_DIR, name)), "protokol nenalezen")
    os.unlink(os.path.join(PROT_DIR, name))
    audit(f"Servisní protokol smazán: {name}")
    return jsonify({"ok": True})
