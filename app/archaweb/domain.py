# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – web: připojení do domény Active Directory (Holbox jako člen domény).

Vše dělá pomocník (op "ad"): kontrola řadiče, připojení / odpojení, seznam doménových uživatelů a skupin.
Heslo správce domény se jen předá pomocníkovi a nikam se neukládá.
"""
from flask import jsonify, request
from archaweb.core import app, login_required, need, priv


@app.get("/api/ad")
@login_required
def api_ad():
    r = priv("ad", cmd="status")
    r.pop("rc", None)
    return jsonify(r)


@app.post("/api/ad/check")
@login_required
def api_ad_check():
    d = request.get_json() or {}
    r = priv("ad", cmd="check", dc=str(d.get("dc", "")).strip())
    r.pop("rc", None)
    return jsonify(r)


@app.post("/api/ad/join")
@login_required
def api_ad_join():
    d = request.get_json() or {}
    need(isinstance(d.get("password"), str) and d["password"], "vyplň heslo správce domény")
    try:
        priv("ad", cmd="join", dc=str(d.get("dc", "")).strip(), user=str(d.get("user", "")).strip(),
             password=d["password"], ou=str(d.get("ou", "")).strip())
    except Exception as e:
        audit("Připojení do domény AD", ok=False, err=str(e))
        raise
    st = priv("ad", cmd="status")
    audit(f"Připojení do domény AD {st.get('realm', '')}")
    return jsonify({"ok": True})


@app.post("/api/ad/leave")
@login_required
def api_ad_leave():
    d = request.get_json() or {}
    st = priv("ad", cmd="status")
    r = priv("ad", cmd="leave", user=str(d.get("user", "")).strip(), password=str(d.get("password", "")))
    audit(f"Odpojení od domény AD {st.get('realm', '')}" + (f" ({r['warning']})" if r.get("warning") else ""))
    return jsonify({"ok": True, "warning": r.get("warning", "")})


@app.get("/api/ad/list")
@login_required
def api_ad_list():
    kind = "groups" if request.args.get("kind") == "groups" else "users"
    if not ad_domain():                             # mimo doménu: prázdný seznam (ne chyba)
        return jsonify({"items": [], "total": 0})
    r = priv("ad", cmd="list", kind=kind, q=(request.args.get("q") or "")[:64])
    return jsonify({"items": r.get("items", []), "total": r.get("total", 0)})


# Moduly se navzájem importují až na konci souboru (jinak kruhový import) – viz ostatní části.
from archaweb.audit import audit  # noqa: E402
from archaweb.shares import ad_domain  # noqa: E402
