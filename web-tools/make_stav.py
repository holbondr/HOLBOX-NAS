#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Sestaví veřejnou stránku Stav projektu (web/stav.html, web/en/status.html).
Data: verze a data vydání z CHANGELOG.md / CHANGELOG.en.md, verze ISO z odkazu ke stažení v index.html,
výsledky testů z web-tools/testy.json (zapisuje predvydani.sh), výsledky bezpečnostních testů z web-tools/bezpecnost.json.
Počty instalací a stažení načte stránka živě z holbox.cz/api/public/stav (jen souhrnná čísla).
Spouští ho deploy_web.sh; ručně: python3 web-tools/make_stav.py"""
import html
import json
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_navod import ROOT, build  # noqa: E402

CSS_EXTRA = """
.kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin: 10px 0 8px; }
@media (max-width: 860px) { .kpis { grid-template-columns: 1fr 1fr; } }
.kpi { padding: 16px 18px; border-radius: var(--radius); background: var(--panel); border: 1px solid var(--line); }
.kpi .v { font-size: 30px; font-weight: 800; color: var(--text); letter-spacing: -.01em; }
.kpi .l { color: var(--muted); font-size: 14px; }
.rel { width: 100%; border-collapse: collapse; font-size: 15px; margin: 8px 0; }
.rel th, .rel td { text-align: left; padding: 9px 10px; border-bottom: 1px solid var(--line); vertical-align: top; }
.rel th { color: var(--muted); font-weight: 600; font-size: 13.5px; text-transform: uppercase; letter-spacing: .06em; }
.rel td { color: var(--muted); } .rel td b { color: var(--text); }
.pill { display: inline-block; padding: 2px 9px; border-radius: 999px; font-size: 13px; font-weight: 600; margin: 1px 4px 1px 0;
        background: rgba(34,197,94,.14); color: #22c55e; border: 1px solid rgba(34,197,94,.35); white-space: nowrap; }
.pill.no { background: transparent; color: var(--muted); border-color: var(--line); font-weight: 500; }
.pill.warn { background: rgba(245,158,11,.12); color: #f59e0b; border-color: rgba(245,158,11,.4); }
"""

T = {
    "cs": dict(
        title="Stav projektu – Holbox NAS", desc="Stav projektu Holbox NAS: aktuální verze, výsledky testů každého vydání na Proxmoxu a VMware ESXi, počet instalací a bezpečnostní testy.",
        kicker="Stav projektu", h1="Jak je na tom Holbox", lead="Každé vydání se před zveřejněním automaticky testuje na dvou virtualizacích – Proxmox VE a VMware ESXi. Tady je vidět, co prošlo, kolik NASů běží a jak dopadly bezpečnostní testy.",
        cur="Aktuální verze", iso="Instalační ISO", inst="Instalací celkem", run="Běží tento týden", dl="Stažení ISO", latest="na nejnovější verzi",
        released="vydáno", toc="Na stránce", s_now="Teď", s_tests="Testy vydání", s_what="Co se testuje", s_sec="Bezpečnost",
        th=("Verze", "Vydáno", "Testy před vydáním"), notest="Výsledky testů zapisujeme od verze 1.67.3. Starší vydání prošla stejnou kontrolou, jen se výsledky neukládaly.", p_proxmox="Proxmox ✓", p_esxi="VMware ESXi ✓", p_hw="skutečný HW ✓",
        what=["<b>Instalace balíku</b> na testovací NAS stejně, jako ji dělá aktualizace u uživatele.",
              "<b>Kontrola po aktualizaci</b> – ta samá, kterou NAS dělá sám: když nová verze do 2 minut neodpovídá správně, vrátí se předchozí.",
              "<b>Všechny stránky správy</b> (přes 60) jako běžný webový uživatel s omezenými právy – každá musí odpovědět bez chyby.",
              "<b>Zkušební zápis</b> – vytvoření a smazání složky, snapshotu a uživatele.",
              "<b>Rozhraní v prohlížeči</b> česky i anglicky – všech 22 stránek bez chyby JavaScriptu a bez nepřeložených textů.",
              "U větších vydání navíc <b>uživatelský scénář</b>: sdílení přes síť, koš a obnova, odkazy ke sdílení s heslem, schránka pro příjem souborů, zálohy, správce souborů."],
        live_note="Čísla se načítají živě a jsou jen souhrnná – bez míst, zařízení a adres (viz <a href=\"soukromi.html\">Ochrana soukromí</a>). NAS se ohlašuje jen, pokud to uživatel nevypnul, proto jsou skutečná čísla vyšší.",
        sec_none="Výsledky bezpečnostních testů se připravují.", sec_link="Podrobné výsledky bezpečnostních testů", sec_page="bezpecnost.html",
        menu="stav.html", other="en/status.html", up="aktualizováno"),
    "en": dict(
        title="Project status – Holbox NAS", desc="Holbox NAS project status: current version, test results of every release on Proxmox and VMware ESXi, number of installations and security tests.",
        kicker="Project status", h1="How Holbox is doing", lead="Every release is tested automatically on two hypervisors – Proxmox VE and VMware ESXi – before it is published. Here you can see what passed, how many NAS boxes are running and how the security tests went.",
        cur="Current version", iso="Installation ISO", inst="Installations", run="Running this week", dl="ISO downloads", latest="on the latest version",
        released="released", toc="On this page", s_now="Now", s_tests="Release tests", s_what="What is tested", s_sec="Security",
        th=("Version", "Released", "Tests before release"), notest="Test results are recorded since version 1.67.3. Older releases went through the same checks, the results just were not stored.", p_proxmox="Proxmox ✓", p_esxi="VMware ESXi ✓", p_hw="real hardware ✓",
        what=["<b>Package installation</b> on a test NAS, the same way an update installs it for users.",
              "<b>Post-update check</b> – the same one the NAS runs itself: if a new version does not respond correctly within 2 minutes, the previous one is restored.",
              "<b>Every administration page</b> (over 60) as the regular web user with limited rights – each must answer without an error.",
              "<b>Write test</b> – creating and deleting a folder, a snapshot and a user.",
              "<b>The interface in a browser</b> in Czech and English – all 22 pages without JavaScript errors or untranslated texts.",
              "For bigger releases also a <b>user scenario</b>: network shares, recycle bin and restore, password-protected share links, file drop box, backups, file browser."],
        live_note="The numbers load live and are aggregates only – no places, devices or addresses (see <a href=\"privacy.html\">Privacy</a>). A NAS reports only unless the user switched it off, so the real numbers are higher.",
        sec_none="Security test results are being prepared.", sec_link="Detailed security test results", sec_page="security.html",
        menu="status.html", other="../stav.html", up="updated"),
}


def releases(lang):
    s = open(f"{ROOT}/{'CHANGELOG.md' if lang == 'cs' else 'CHANGELOG.en.md'}", encoding="utf-8").read()
    return [(v, d) for v, d in re.findall(r"^## (\d+\.\d+\.\d+) \(([^)]*)\)", s, re.M) if not re.search(r"nevydáno|unreleased", d)]


def iso_version():
    m = re.search(r"holbox-nas-home-(\d+\.\d+\.\d+)-amd64\.iso", open(f"{ROOT}/web/index.html", encoding="utf-8").read())
    return m.group(1) if m else "?"


def tests():
    p = f"{ROOT}/web-tools/testy.json"
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else []


def security():
    p = f"{ROOT}/web-tools/bezpecnost.json"
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


def content(lang):
    t = T[lang]
    rel = releases(lang)
    cur_v, cur_d = rel[0] if rel else ("?", "")
    tst = tests()
    by = {}
    for r in tst:
        by.setdefault(r["ver"], []).append(r)
    rows = []
    for v, d in rel[:15]:
        rs = by.get(v, [])
        if not rs:
            continue
        if rs:
            cells = "".join(f'<span class="pill">{t["p_" + r["platform"]] if "p_" + r["platform"] in t else html.escape(r["platform"]) + " ✓"}</span>'
                            for r in sorted(rs, key=lambda r: r["platform"], reverse=True) if r.get("ok"))
        else:
            cells = f'<span class="pill no">{t["notest"]}</span>'
        rows.append(f"<tr><td><b>{v}</b></td><td>{html.escape(d)}</td><td>{cells}</td></tr>")
    sec = security()
    if sec:
        s_items = "".join(f'<li><b>{html.escape(x["tool"])}</b> ({html.escape(x["date"])}): {html.escape(x["summary_" + lang])}</li>' for x in sec.get("runs", []))
        sec_html = f'<ul>{s_items}</ul><p><a href="{t["sec_page"]}">{t["sec_link"]} →</a></p>'
    else:
        sec_html = f"<p>{t['sec_none']}</p>"
    return f"""<section class="doc-hero"><div class="wrap">
  <div class="kicker">{t['kicker']}</div><h1>{t['h1']}</h1><p>{t['lead']}</p>
</div></section>
<div class="wrap doc">
<aside class="toc"><b>{t['toc']}</b><a href="#ted">{t['s_now']}</a><a href="#testy">{t['s_tests']}</a><a href="#co">{t['s_what']}</a><a href="#bezpecnost">{t['s_sec']}</a></aside>
<main>
<h2 id="ted">{t['s_now']}</h2>
<div class="kpis">
  <div class="kpi"><div class="v">{cur_v}</div><div class="l">{t['cur']} · {t['released']} {html.escape(cur_d)}</div></div>
  <div class="kpi"><div class="v">{iso_version()}</div><div class="l">{t['iso']}</div></div>
  <div class="kpi"><div class="v" id="kInst">–</div><div class="l">{t['inst']}</div></div>
  <div class="kpi"><div class="v" id="kRun">–</div><div class="l">{t['run']} <span id="kLatest"></span></div></div>
</div>
<p class="small">{t['live_note']} <span id="kUpd"></span></p>

<h2 id="testy">{t['s_tests']}</h2>
<table class="rel"><thead><tr><th>{t['th'][0]}</th><th>{t['th'][1]}</th><th>{t['th'][2]}</th></tr></thead><tbody>
{chr(10).join(rows)}
</tbody></table>
<p class="small">{t['notest']}</p>

<h2 id="co">{t['s_what']}</h2>
<ol>{''.join(f'<li>{x}</li>' for x in t['what'])}</ol>

<h2 id="bezpecnost">{t['s_sec']}</h2>
{sec_html}
</main></div>
<script>/* živá souhrnná čísla (jen počty) */
fetch("/api/public/stav").then(r => r.json()).then(d => {{
  const f = n => (n || 0).toLocaleString("{'cs-CZ' if lang == 'cs' else 'en-GB'}");
  document.getElementById("kInst").textContent = f(d.installs);
  document.getElementById("kRun").textContent = f(d.running_week);
  const vs = d.versions_week || {{}}, tot = Object.values(vs).reduce((a, b) => a + b, 0);
  if (tot) document.getElementById("kLatest").textContent = "· " + Math.round(100 * (vs["{cur_v}"] || 0) / tot) + " % {t['latest']}";
  if (d.updated) document.getElementById("kUpd").textContent = "({t['up']} " + new Date(d.updated).toLocaleString("{'cs-CZ' if lang == 'cs' else 'en-GB'}") + ")";
}}).catch(() => {{}});
</script>"""


SEV = {"cs": {"high": "vysoká", "medium": "střední", "low": "nízká", "info": "informace"},
       "en": {"high": "high", "medium": "medium", "low": "low", "info": "info"}}
STATUS = {"cs": {"fixed": ("Opraveno", ""), "open": ("Řeší se", "warn"), "false": ("Planý poplach", "no"), "design": ("Záměr / přijato", "no")},
          "en": {"fixed": ("Fixed", ""), "open": ("In progress", "warn"), "false": ("False positive", "no"), "design": ("By design / accepted", "no")}}
ST = {
    "cs": dict(title="Bezpečnost – Holbox NAS", desc="Výsledky bezpečnostních testů Holbox NAS: OWASP ZAP, Lynis a ruční testy – co se našlo a jak je to vyřešené.",
               kicker="Bezpečnost", h1="Bezpečnostní testy", lead="Holbox jsme otestovali veřejně dostupnými bezpečnostními nástroji a ručními útoky. Tady je všechno, co se našlo – i to, co jsme se rozhodli nechat, a proč.",
               note="Testy provedl autor projektu běžně používanými nástroji (OWASP ZAP, Lynis). Nejde o certifikaci ani o audit nezávislou firmou – kdo chce, může je zopakovat sám, Holbox je otevřený software.",
               toc="Na stránce", s_tools="Čím se testovalo", s_find="Nálezy", s_ok="Co odolalo", s_report="Nahlásit chybu", target="Testovaný systém", th=("Nález", "Závažnost", "Stav"),
               report="Našli jste bezpečnostní chybu? Napište prosím <b>soukromě</b> – přes GitHub → Security → <i>Report a vulnerability</i> nebo tlačítkem 💬 ve správě NASu, ne veřejným hlášením. Oprava vyjde jako běžná aktualizace.",
               menu="bezpecnost.html", other="en/security.html", back="stav.html", back_t="← Stav projektu"),
    "en": dict(title="Security – Holbox NAS", desc="Holbox NAS security test results: OWASP ZAP, Lynis and manual tests – what was found and how it was resolved.",
               kicker="Security", h1="Security tests", lead="We tested Holbox with publicly available security tools and manual attacks. Here is everything that was found – including what we decided to keep, and why.",
               note="The tests were run by the project author with widely used tools (OWASP ZAP, Lynis). This is not a certification or an audit by an independent company – anyone can repeat them, Holbox is open-source software.",
               toc="On this page", s_tools="Tools used", s_find="Findings", s_ok="What held up", s_report="Report a problem", target="Tested system", th=("Finding", "Severity", "Status"),
               report="Found a security problem? Please report it <b>privately</b> – via GitHub → Security → <i>Report a vulnerability</i> or with the 💬 button in the NAS administration, not as a public issue. The fix is released as a regular update.",
               menu="security.html", other="../bezpecnost.html", back="status.html", back_t="← Project status"),
}


def security_content(lang):
    t, sec = ST[lang], security()
    runs = "".join(f'<li><b>{html.escape(x["tool"])}</b> ({html.escape(x["date"])}) – {html.escape(x["summary_" + lang])}</li>' for x in sec["runs"])
    rows = []
    for f in sec["findings"]:
        st_t, st_c = STATUS[lang][f["status"]]
        title, why = f[lang]
        rows.append(f'<tr><td><b>{html.escape(title)}</b><br>{html.escape(why)}</td><td>{SEV[lang][f["sev"]]}</td>'
                    f'<td><span class="pill {st_c}">{st_t}</span></td></tr>')
    ok = "".join(f"<li>{html.escape(x)}</li>" for x in sec["passed_" + lang])
    return f"""<section class="doc-hero"><div class="wrap">
  <div class="kicker">{t['kicker']}</div><h1>{t['h1']}</h1><p>{t['lead']}</p>
</div></section>
<div class="wrap doc">
<aside class="toc"><b>{t['toc']}</b><a href="#nastroje">{t['s_tools']}</a><a href="#nalezy">{t['s_find']}</a><a href="#odolalo">{t['s_ok']}</a><a href="#nahlasit">{t['s_report']}</a><a href="{t['back']}">{t['back_t']}</a></aside>
<main>
<h2 id="nastroje">{t['s_tools']}</h2>
<p><b>{t['target']}:</b> {html.escape(sec['target_' + lang])}.</p>
<ul>{runs}</ul>
<div class="warnbox small">{t['note']}</div>
<h2 id="nalezy">{t['s_find']}</h2>
<table class="rel"><thead><tr><th>{t['th'][0]}</th><th>{t['th'][1]}</th><th>{t['th'][2]}</th></tr></thead><tbody>
{chr(10).join(rows)}
</tbody></table>
<h2 id="odolalo">{t['s_ok']}</h2>
<ul>{ok}</ul>
<h2 id="nahlasit">{t['s_report']}</h2>
<p>{t['report']}</p>
</main></div>"""


def main():
    for lang, idx, out, other in (("cs", "web/index.html", "web/stav.html", "en/status.html"),
                                  ("en", "web/en/index.html", "web/en/status.html", "../stav.html")):
        t = T[lang]
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as f:
            f.write(f"<style>{CSS_EXTRA}</style>\n" + content(lang))
        try:
            build(f"{ROOT}/{idx}", f.name, f"{ROOT}/{out}", t["title"], t["desc"], other, t["menu"], t["kicker"])
        finally:
            os.unlink(f.name)
    if security():
        for lang, idx, out in (("cs", "web/index.html", "web/bezpecnost.html"), ("en", "web/en/index.html", "web/en/security.html")):
            t = ST[lang]
            with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as f:
                f.write(f"<style>{CSS_EXTRA}</style>\n" + security_content(lang))
            try:
                build(f"{ROOT}/{idx}", f.name, f"{ROOT}/{out}", t["title"], t["desc"], t["other"], t["menu"], t["kicker"])
            finally:
                os.unlink(f.name)
    print("stav: web/stav.html, web/en/status.html" + (", bezpecnost.html, en/security.html" if security() else ""))


if __name__ == "__main__":
    main()
