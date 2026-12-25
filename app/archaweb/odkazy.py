# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – web: odkazy ke sdílení (stažení souboru/složky) a schránky pro příjem souborů.

Odkazy obsluhuje samostatný server odkazy.py (uživatel `nas`); web je jen zakládá a ruší přes pomocníka.
V síti je odkaz https://<adresa NASu>/s/<kód>, z internetu přes Tailscale Funnel https://<jméno>.ts.net:8443/s/<kód>.
"""
from flask import jsonify, request, session
from archaweb.core import app, fail, login_required, need, priv


def link_urls(x, host, funnel):
    path = "/s/" + x["id"]
    out = {"lan": f"https://{host}{path}"}
    if funnel.get("base"):
        out["net"] = funnel["base"] + path
    return out


@app.get("/api/links")
@login_required
def api_links():
    r = priv("links", action="list")
    host = request.host
    for x in r["links"]:
        x["urls"] = link_urls(x, host, r["funnel"])
    for x in r["links"]:
        for k in ("lan", "net"):
            if x["urls"].get(k):
                x.setdefault("qr", {})[k] = qr_svg(x["urls"][k])
    r.pop("rc", None)
    return jsonify(r)


@app.post("/api/links")
@login_required
def api_links_create():
    b = request.get_json() or {}
    kind = b.get("kind")
    need(kind in ("down", "up"), "neznámý druh odkazu")
    try:
        num = {k: int(b.get(k) or 0) for k in ("days", "max_dl", "max_total_gb", "max_file_gb")}
    except (TypeError, ValueError):
        return fail("neplatné číslo")
    r = priv("links", action="create", kind=kind, path=str(b.get("path") or ""), name=str(b.get("name") or ""),
             pw=str(b.get("pw") or ""), **num,
             user=session.get("user") or "")
    what = "Schránka pro příjem souborů" if kind == "up" else "Odkaz ke sdílení"
    audit(f"{what}: {b.get('path')}" + (" (s heslem)" if b.get("pw") else ""))
    return jsonify({"ok": True, "id": r["id"]})


@app.post("/api/links/<lid>")
@login_required
def api_links_set(lid):
    b = request.get_json() or {}
    priv("links", action="set", id=lid, enabled=bool(b.get("enabled")))
    audit(f"Odkaz ke sdílení {'zapnut' if b.get('enabled') else 'vypnut'}")
    return jsonify({"ok": True})


@app.delete("/api/links/<lid>")
@login_required
def api_links_delete(lid):
    priv("links", action="delete", id=lid)
    audit("Odkaz ke sdílení zrušen")
    return jsonify({"ok": True})


@app.post("/api/links/funnel")
@login_required
def api_links_funnel():
    on = bool((request.get_json() or {}).get("on"))
    r = priv("links", action="funnel_on" if on else "funnel_off")
    r.pop("rc", None)
    audit("Odkazy z internetu (Tailscale Funnel) " + ("zapnuty" if r.get("on") else "vypnuty"))
    return jsonify(r)


@app.post("/api/links/av")
@login_required
def api_links_av():
    on = bool((request.get_json() or {}).get("on"))
    r = priv("links", action="av_on" if on else "av_off")
    audit("Antivirus pro schránky " + ("zapnut" if on else "vypnut"))
    return jsonify({"ok": True, "av": r.get("av")})


from archaweb.audit import audit  # noqa: E402
from archaweb.settings import qr_svg  # noqa: E402
