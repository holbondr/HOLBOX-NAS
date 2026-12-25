#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS (dříve MiniNAS / ENTERPRISE NAS) – webová správa vlastního NAS (Debian + ZFS + Samba + NFS).

Běží jako neprivilegovaný uživatel archa jen na 127.0.0.1:8080 (co potřebuje roota, dělá helper.py),
ven ho vystavuje nginx s HTTPS. Konfigurace v /etc/mininas/.
Kód webu je rozdělený do balíčku archaweb/ (jedna část = jedna oblast správy);
tady je jen start, statické soubory a pořadí načtení částí.
Projekt: PROJEKTY CLAUDE/MININAS/
"""
import importlib
import os
import re
import threading
from flask import request, send_from_directory
from archaweb.core import CONF_DIR, STATIC, VERSION, app, config, fail
for _part in ("setup", "hw", "notify", "settings", "audit", "shares", "cloud", "system",
              "monitor", "storage", "users", "apps", "backups", "remote", "ransomware", "domain", "odkazy", "protokol", "cfgsync", "zachrana", "pc"):
    importlib.import_module("archaweb." + _part)          # každá část zaregistruje své cesty /api/…
from archaweb.cloud import ann_watcher, feedback_watcher, stats_watcher
from archaweb.monitor import disk_act_sampler, sampler, usage_sampler
from archaweb.notify import event_watcher
from archaweb.protokol import protokol_watcher
from archaweb.cfgsync import cfgpool_watcher


# ---------------------------------------------------------------- static

@app.get("/")
def index():
    # ?v=<verze> u CSS/JS → po aktualizaci si prohlížeč vždy stáhne novou verzi (žádné Ctrl+F5)
    html = open(os.path.join(STATIC, "index.html"), encoding="utf-8").read()
    # všechny vlastní soubory webu (app.css, i18n.js, js/01–10…, logo) – po aktualizaci se stáhnou znovu
    html = re.sub(r'(/static/[A-Za-z0-9_./-]+\.(?:css|js|svg))"', lambda m: f'{m.group(1)}?v={VERSION}"', html)
    r = app.response_class(html, mimetype="text/html")
    r.headers["Cache-Control"] = "no-cache"
    return r


@app.get("/static/<path:p>")
def static_files(p):
    r = send_from_directory(STATIC, p)
    r.headers["Cache-Control"] = "public, max-age=31536000, immutable" if request.args.get("v") else "no-cache"
    return r


@app.errorhandler(404)
def nf(_):
    return fail("nenalezeno", 404) if request.path.startswith("/api/") else ("Not Found", 404)


def main():
    os.makedirs(CONF_DIR, exist_ok=True)
    c = config()
    app.secret_key = c["secret"]
    app.config.update(SESSION_COOKIE_SECURE=True, SESSION_COOKIE_HTTPONLY=True,
                      SESSION_COOKIE_SAMESITE="Strict", PERMANENT_SESSION_LIFETIME=8 * 3600,
                      # cookie se neposílá s každou odpovědí: pomalejší požadavek na pozadí by přepsal novější přihlášení
                      SESSION_REFRESH_EACH_REQUEST=False)
    threading.Thread(target=sampler, daemon=True).start()
    threading.Thread(target=usage_sampler, daemon=True).start()
    threading.Thread(target=disk_act_sampler, daemon=True).start()
    threading.Thread(target=event_watcher, daemon=True).start()
    threading.Thread(target=feedback_watcher, daemon=True).start()
    threading.Thread(target=stats_watcher, daemon=True).start()
    threading.Thread(target=ann_watcher, daemon=True).start()
    threading.Thread(target=protokol_watcher, daemon=True).start()
    threading.Thread(target=cfgpool_watcher, daemon=True).start()
    from waitress import serve
    serve(app, host="127.0.0.1", port=8080, threads=8)


if __name__ == "__main__":
    main()
