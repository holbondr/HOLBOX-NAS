# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – web: historie akcí."""
import json
import os
import socket
import time
from datetime import datetime
from flask import g, jsonify, request, session
from archaweb.core import AUDIT, AUDIT_MAX, app, login_required


# ---------------------------------------------------------------- historie akcí

def _pool(d, kw):
    return kw.get("name", d.get("name", ""))


# endpoint → popis akce (d = data požadavku, kw = parametry z URL); None = nezapisovat
AUDIT_TEXT = {
    "api_login": lambda d, kw: f"Přihlášení ({d.get('user', '')})" + (" – heslo ověřeno, čeká na kód z aplikace" if g.get("need_2fa") else ""),
    "api_login_2fa": lambda d, kw: "Přihlášení – " + ("záchranný kód" if g.get("recovery") else "kód z aplikace (2FA)"),
    "api_2fa_enable": lambda d, kw: "Dvoufázové ověření zapnuto",
    "api_2fa_disable": lambda d, kw: "Dvoufázové ověření vypnuto",
    "api_2fa_recovery": lambda d, kw: "Dvoufázové ověření: nové záchranné kódy",
    "api_2fa_forget": lambda d, kw: "Dvoufázové ověření: zapomenuta důvěryhodná zařízení",
    "api_logout": lambda d, kw: "Odhlášení",
    "api_admin_password": lambda d, kw: "Změna hesla správce",
    "api_tls_action": lambda d, kw: {"switch": "HTTPS: přepnuto na certifikát od autority NASu", "reissue": "HTTPS: certifikát vydán znovu"}.get(d.get("action"), "HTTPS certifikát"),
    "api_power": lambda d, kw: {"reboot": "Restart NASu", "poweroff": "Vypnutí NASu"}.get(d.get("action"), "Restart/vypnutí"),
    "api_kernel_rebuild": lambda d, kw: "Ruční sestavení modulu ZFS",
    "api_spindown_save": lambda d, kw: "Uspávání pevných disků: " + ({0: "nikdy", 10: "po 10 min", 30: "po 30 min", 60: "po 60 min"}.get(d.get("minutes"), "?")),
    "api_trim_save": lambda d, kw: "TRIM pro SSD: " + ("zapnuto" if d.get("mode") == "auto" else "vypnuto"),
    "api_trim_run": lambda d, kw: f"TRIM pro SSD: úplný TRIM poolu {d.get('pool', '?')}",
    "api_trim_usbtest": lambda d, kw: f"TRIM pro SSD: zkouška USB adaptéru na disku {d.get('dev', '?')}",
    "api_powerplan_save": lambda d, kw: "Plán zapnutí a vypnutí " + ("zapnut" if d.get("enabled") else "vypnut") + f" (položek v plánu: {len(d.get('rules') or [])})",
    "api_powerplan_test": lambda d, kw: "Zkouška zapnutí budíkem – NAS se vypíná",
    "api_mok": lambda d, kw: "Secure Boot – připraven zápis klíče modulu ZFS (potvrdit při dalším startu)",
    "api_telegram_save": lambda d, kw: "Telegram: " + ("zapnuto" if d.get("enabled") else "vypnuto") + (", nový bot" if d.get("token") and d.get("token") != "-" else ", bot odebrán" if d.get("token") == "-" else ""),
    "api_telegram_detect": lambda d, kw: "Telegram: nalezení chatu",
    "api_telegram_test": lambda d, kw: "Telegram: zkušební zpráva",
    "api_mail_save": lambda d, kw: "E-mail: " + ("zapnuto" if d.get("enabled") else "vypnuto") + (f" ({d.get('user')})" if d.get("user") else "")
        + (", nové heslo aplikace" if d.get("password") and d.get("password") != "-" else ", heslo odebráno" if d.get("password") == "-" else ""),
    "api_mail_test": lambda d, kw: "E-mail: zkušební zpráva",
    "api_update_rollback": lambda d, kw: f"Návrat Holbox NAS na verzi {d.get('version', '')}",
    "api_system_states_act": lambda d, kw: f"Návrat systému do stavu {d.get('name', '')} (restart)" if d.get("action") == "return"
        else f"Nový stav systému ({d.get('popis') or 'ručně'})",
    "api_apps_bridge": lambda d, kw: "Aplikace: vytvoření síťového mostu pro virtuální stroje",
    "api_apps_ha": lambda d, kw: "Home Assistant: " + {"install": "instalace", "start": "spuštění", "stop": "vypnutí", "restart": "restart", "settings": "změna nastavení",
        "snapshot": "snapshot", "rollback": f"návrat ke snapshotu {d.get('snap', '')}", "snap_delete": f"smazání snapshotu {d.get('snap', '')}", "snap_delete_auto": "smazání automatických snapshotů", "uninstall": "odinstalace" + (" i s daty" if d.get("data") else ""),
        "backup_share": "složka pro zálohy"}.get(d.get("action"), str(d.get("action"))),
    "api_pool_expand": lambda d, kw: f"Rozšíření poolu {kw.get('name', '')}: " + {"mirror": "zrcadlo (ochrana)", "attach": "disk do RAIDZ", "add": f"nová skupina {d.get('layout', '')}", "spare": "náhradní disk"}.get(d.get("mode"), "") + " – " + ", ".join(d.get("disks") or []),
    "api_disk_locate": lambda d, kw: f"Najdi disk {d.get('dev', '')}" + ("" if d.get("on") else " – zastaveno"),
    "api_pool_grow": lambda d, kw: f"Zvětšení poolu {kw.get('name', '')} na celou velikost disků",
    "api_backup_cloud": lambda d, kw: (f"Obnova z cloudu: {d.get('path', '')}" if d.get("action") == "restore" else None),
    "api_backup_cloud_check": lambda d, kw: f"Ověření přístupu k B2 (bucket {d.get('bucket', '')})",
    "api_protection_ignore": lambda d, kw: (f"Složka {d.get('name', '')} záměrně bez zálohy" if d.get("ignore", True) else f"Složka {d.get('name', '')} – zase upozorňovat na chybějící zálohu"),
    "api_space_scan": lambda d, kw: f"Co zabírá místo: prohledání složky {d.get('ds', '')}",
    "api_disk_smart_test": lambda d, kw: f"SMART {'krátký' if d.get('type') == 'short' else 'dlouhý'} test disku {d.get('dev', '')}",
    "api_iscsi_create": lambda d, kw: f"iSCSI: vytvořen disk {d.get('name', '')} ({d.get('size_gb', '?')} GB, {'tenké' if d.get('thin', True) else 'plné'} přidělení) pro {d.get('pc') or d.get('initiator') or '?'}",
    "api_iscsi_edit": lambda d, kw: f"iSCSI: disk {kw.get('name', '')} – " + ", ".join(x for x in (
        f"zvětšen na {d['size_gb']} GB" if "size_gb" in d else "", f"počítač {d.get('pc') or d.get('initiator')}" if ("pc" in d or "initiator" in d) else "",
        "nové heslo CHAP" if d.get("new_secret") else "", ("zapnut" if d.get("enabled") else "vypnut") if "enabled" in d else "") if x),
    "api_iscsi_delete": lambda d, kw: f"iSCSI: smazán disk {kw.get('name', '')}",
    "api_ups_save": lambda d, kw: "UPS: " + ("vypnuto" if not d.get("enabled") else "zapnuto (" + {"usb": "USB", "snmp": "síťová karta", "remote": "server UPS", "test": "zkušební"}.get(d.get("mode"), "?") + f", vypnout po {d.get('minutes', '?')} min na baterii)"),
    "api_ups_cmd": lambda d, kw: {"test.battery.start.quick": "UPS: test baterie", "beeper.disable": "UPS: pípání vypnuto", "beeper.enable": "UPS: pípání zapnuto", "beeper.mute": "UPS: pípání ztišeno"}.get(d.get("cmd"), "UPS: příkaz"),
    "api_ups_sim": lambda d, kw: "UPS (zkušební): simulace " + {"ol": "návratu proudu", "ob": "výpadku proudu", "lb": "slabé baterie"}.get(d.get("state"), "?"),
    "api_maint": lambda d, kw: "Okno údržby: " + ("vypnuto" if not d.get("enabled") else "dny " + ",".join(str(x) for x in d.get("days") or []) + " " + str(d.get("time", ""))),
    "api_setup_account": lambda d, kw: f"Průvodce: založení účtu správce {d.get('user', '')}",
    "api_setup_hostname": lambda d, kw: f"Průvodce: název NASu {d.get('hostname', '')}",
    "api_setup_done": lambda d, kw: "Průvodce prvním spuštěním dokončen",
    "api_settings_restore": lambda d, kw: None if d.get("dry") == "1" else f"Obnova nastavení ze zálohy: {d.get('parts', '')}",
    "api_settings_backup": lambda d, kw: "Stažena záloha nastavení",
    "api_rescue_enabled": lambda d, kw: "Záchranný list: " + ("povolen" if d.get("on") else "vypnut"),
    "api_rescue_sheet": lambda d, kw: "Stažen záchranný list (hesla k zálohám a šifrovaným složkám)",
    "api_events_clear": lambda d, kw: "Smazána upozornění",
    "api_scrub": lambda d, kw: f"Pool {_pool(d, kw)}: {'zastavena' if d.get('stop') else 'spuštěna'} kontrola dat",
    "api_clear": lambda d, kw: f"Pool {_pool(d, kw)}: vynulovány chyby",
    "api_disk_action": lambda d, kw: f"Pool {_pool(d, kw)}: disk {d.get('dev', '')} – " + {"offline": "přepnut offline", "online": "zpět online",
                                      "replace": f"výměna za {d.get('new', '')}" + (" (stejná šachta – převzata pozice)" if d.get("same_bay") else ""), "remove": "odebrán z poolu"}.get(d.get("action"), str(d.get("action"))),
    "api_disk_wipe": lambda d, kw: f"Vymazán disk {d.get('dev', '')}",
    "api_pool_create": lambda d, kw: f"Vytvořen pool {d.get('name', '')} ({d.get('layout', '')}, disky {', '.join(d.get('disks') or [])})",
    "api_pool_import": lambda d, kw: f"Importován pool (id {d.get('id', '')})" + (f" jako {d['name']}" if d.get("name") else ""),
    "api_pool_export": lambda d, kw: f"Odpojen pool {_pool(d, kw)}",
    "api_pool_label": lambda d, kw: f"Pool {_pool(d, kw)} přejmenován na „{d.get('label', '')}“",
    "api_disk_position": lambda d, kw: f"Pozice disku {d.get('dev', '')}: „{d.get('pos', '')}“" if d.get("pos") else f"Pozice disku {d.get('dev', '')} smazána",
    "api_disk_order": lambda d, kw: "Změněno pořadí šuplíků disků",
    "api_disk_lock": lambda d, kw: "Pozice disků zamčeny" if d.get("lock") else "Pozice disků odemčeny",
    "api_pool_destroy": lambda d, kw: f"SMAZÁN pool {_pool(d, kw)}",
    "api_dataset_create": lambda d, kw: f"Vytvořena {'šifrovaná ' if d.get('encrypt') else ''}složka {d.get('name', '')}",
    "api_dataset_edit": lambda d, kw: f"Upravena složka {d.get('name', '')}",
    "api_dataset_delete": lambda d, kw: f"SMAZÁNA složka {d.get('name', '')}",
    "api_share_save": lambda d, kw: f"Uloženo sdílení {d.get('name', '')} → {d.get('dataset', '')}" + (
        " (veřejné)" if d.get("guest") else " (jen vybraní: " + ", ".join(f"{u} {a}" for k in ("groups", "ad", "users") for u, a in ((d.get("access") or {}).get(k) or {}).items()) + ")"
        if (d.get("access") or {}).get("mode") == "custom" else " (všichni uživatelé)") + (" jen čtení" if d.get("readonly") else "")
        + (" + Time Machine" if d.get("timemachine") and d.get("smb") else "")
        + (" + anonymní FTP" if d.get("ftp_anon") else "")
        + (" + protokol změn" if d.get("audit") and d.get("smb") and not d.get("timemachine") else "")
        + (" + koš" if d.get("trash") and d.get("smb") and not d.get("timemachine") else ""),
    "api_share_delete": lambda d, kw: f"Zrušeno sdílení {d.get('name', '')}",
    "api_trash_items": lambda d, kw: ("Obnoveno z koše" if d.get("action") == "restore" else "Smazáno z koše natrvalo")
        + f": {((d.get('items') or [{}])[0] or {}).get('path', '')}" + (f" a dalších {len(d['items']) - 1}" if len(d.get("items") or []) > 1 else ""),
    "api_files_op": lambda d, kw: {"copy": "Zkopírováno", "move": "Přesunuto", "delete": "Smazáno"}.get(d.get("op"), "Soubory")
        + ("" if d.get("op") != "delete" else " natrvalo" if d.get("permanent") else " (do koše, je-li zapnutý)")
        + f": {d.get('src', '')}/{((d.get('items') or [''])[0])}" + (f" a dalších {len(d['items']) - 1}" if len(d.get("items") or []) > 1 else "")
        + (f" → {d.get('dst', '')}" if d.get("op") in ("copy", "move") else ""),
    "api_files_rename": lambda d, kw: f"Přejmenováno: {d.get('path', '')}/{d.get('name', '')} → {d.get('new', '')}",
    "api_files_mkdir": lambda d, kw: f"Nová složka: {d.get('path', '')}/{d.get('name', '')}",
    "api_files_job_cancel": lambda d, kw: "Zrušena úloha se soubory",
    "api_files_job_clear": None,
    "api_trash_empty": lambda d, kw: "Vysypán koš" + (f" sdílené složky {d['share']}" if d.get("share") else " (všechny sdílené složky)"),
    "api_trash_settings": lambda d, kw: f"Koš: automatické mazání po {d.get('days')} dnech",
    "api_feedback_send": lambda d, kw: "Odeslána zpráva autorovi Holbox NAS" + (" (další zpráva ve vlákně)" if d.get("thread") else ""),
    "api_feedback_forget": lambda d, kw: ("Konverzace s autorem skryta" if request.args.get("scope") == "hide" else "Zpráva autorovi smazána (i na serveru)"),
    "api_feedback_erase": lambda d, kw: "Všechny zprávy autorovi smazány z databáze autora (GDPR)",
    "api_stats_setting_set": lambda d, kw: "Anonymní statistika používání " + ("zapnuta" if d.get("enabled") else "vypnuta"),
    "api_log_retention_set": lambda d, kw: f"Uchovávání logů: systém {d.get('system')} měs., protokol změn {d.get('audit')} měs.",
    "api_smb_password": lambda d, kw: "Změna hesla SMB (nas)",
    "api_user_save": lambda d, kw: (f"Upraven uživatel {d.get('name', '')}" + (" + nové heslo" if d.get("password") else ""))
        if d.get("edit") else f"Vytvořen uživatel {d.get('name', '')}",
    "api_user_enable": lambda d, kw: f"Uživatel {kw.get('name', '')} {'povolen' if d.get('enabled') else 'zakázán'}",
    "api_user_delete": lambda d, kw: f"Smazán uživatel {d.get('name', '')}",
    "api_user_quota": lambda d, kw: f"Kvóty uživatele {kw.get('name', '')}: " + (", ".join(f"{k.split('/')[-1]} {v or 'bez omezení'}" for k, v in (d.get("quotas") or {}).items()) or "–"),
    "api_group_save": lambda d, kw: (f"Upravena skupina {d.get('orig')}" + (f" → {d.get('name')}" if d.get("name") != d.get("orig") else "") if d.get("orig")
                                     else f"Vytvořena skupina {d.get('name', '')}") + f" (členové: {', '.join(d.get('members') or []) or 'žádní'})",
    "api_group_delete": lambda d, kw: f"Smazána skupina {d.get('name', '')}",
    "api_snapshot_create": lambda d, kw: f"Ruční snapshot {d.get('dataset', '')}",
    "api_snapshot_delete": lambda d, kw: f"Smazán snapshot {d.get('name', '')}",
    "api_snapshot_rollback": lambda d, kw: f"VRÁCENA složka do snapshotu {d.get('name', '')}",
    "api_snapshot_policy": lambda d, kw: f"Automatické snapshoty {d.get('dataset', '')}: hodinové {d.get('hourly', 0)}, denní {d.get('daily', 0)}",
    "api_snapshot_restore": lambda d, kw: f"Obnoven ze snapshotu {d.get('name', '')}: {d.get('path', '')}",
    "api_net_apply": lambda d, kw: f"Síť: {'pevná IP ' + d.get('address', '') if d.get('mode') == 'static' else 'DHCP'}, hostname {d.get('hostname', '')}",
    "api_net_confirm": lambda d, kw: "Síť: změna potvrzena",
    "api_timezone_set": lambda d, kw: f"Časové pásmo: {d.get('tz', '')}",
    "api_net_revert": lambda d, kw: "Síť: změna vrácena",
    "api_backup_save": lambda d, kw: f"Uložena záloha „{d.get('name', '')}“ ({d.get('source', '')} → {d.get('type', '')})",
    "api_backup_delete": lambda d, kw: f"Smazána zálohovací úloha {d.get('id', '')}" + (" i se zálohou v cloudu" if d.get("purge") else ""),
    "api_backup_run": lambda d, kw: f"Ručně spuštěna záloha {kw.get('jid', '')}",
    "api_backup_key": lambda d, kw: "Vytvořen klíč NASu pro zálohy",
    "api_tailscale_act": lambda d, kw: {"install": "Vzdálený přístup: instalace Tailscale", "up": "Vzdálený přístup zapnut (Tailscale)",
                                        "down": "Vzdálený přístup vypnut (Tailscale)", "logout": "Tailscale: NAS odhlášen z účtu"}.get(d.get("action"), "Tailscale"),
    "api_dataset_unlock": lambda d, kw: f"Odemčena šifrovaná složka {d.get('name', '')}",
    "api_dataset_lock": lambda d, kw: f"Zamčena šifrovaná složka {d.get('name', '')}",
    "api_dataset_password": lambda d, kw: f"Změněno heslo šifrované složky {d.get('name', '')}",
    "api_dataset_autounlock": lambda d, kw: f"Šifrovaná složka {d.get('name', '')}: automatické odemykání po startu " + ("zapnuto" if d.get("on") else "vypnuto"),
    "api_pair_code": lambda d, kw: f"Vytvořen párovací kód pro příjem záloh (pool {d.get('pool', '')})",
    "api_pair_cancel": lambda d, kw: "Zrušen párovací kód",
    "api_pair_in_open": lambda d, kw: f"Otevřena záloha od Holboxu {d.get('name', '')} ({d.get('snap', '')}) – procházení a obnova",
    "api_pair_in_close": lambda d, kw: "Zavřeno procházení přijatých záloh",
    "api_vol_restore_start": lambda d, kw: f"Spuštěna obnova disku {d.get('zvol', '')} ze zálohy {str(d.get('snap', '')).split('@')[-1]}",
    "api_vol_restore_drop": lambda d, kw: f"Smazán původní disk {d.get('old', '')} (po obnově ze zálohy)",
    "api_pair_in_drop": lambda d, kw: f"Smazány odložené starší verze přijaté zálohy {str(d.get('ds', '')).split('/', 3)[-1]} od Holboxu {d.get('name', '')}",
    "api_backup_view": lambda d, kw: {"attach": "Připojen disk se zálohou kvůli procházení",
                                      "open": f"Otevřena verze zálohy {str(d.get('snap', '')).split('@')[-1]} – procházení a obnova",
                                      "restore": f"Obnoven ze zálohy na USB disku: {d.get('path', '')}",
                                      "close": None}.get(d.get("action"), "Procházení zálohy"),
    "api_oznameni_read": lambda d, kw: "Přečteno oznámení od autora Holboxu",
    "api_pair_in_remove": lambda d, kw: f"Zrušeno párování – Holbox {d.get('name', '')} už sem nemůže zálohovat"
                                        + (" (smazány i její zálohy)" if d.get("purge") else ""),
    "api_pair_connect": lambda d, kw: f"Spárováno s Holboxem na adrese {d.get('host', '')}",
    "api_pair_out_remove": lambda d, kw: f"Odebrána spárovaný Holbox {d.get('host', '')}",
    "api_backup_ntfs_format": lambda d, kw: f"Naformátován disk {d.get('dev', '')} na NTFS pro zálohy",
    "api_update_install": lambda d, kw: "Spuštěna aktualizace" + (" (vše)" if d.get("all") else ""),
}


def audit(text, ok=True, err="", user=None):
    rec = {"t": int(time.time()), "user": user or session.get("user") or "–",
           "ip": request.headers.get("X-Real-IP", request.remote_addr) if request else "", "text": text, "ok": ok}
    if err:
        rec["err"] = err[:300]
    try:
        if os.path.exists(AUDIT) and os.path.getsize(AUDIT) > AUDIT_MAX:   # starší polovinu zahodit
            lines = open(AUDIT, errors="replace").readlines()
            with open(AUDIT + ".tmp", "w") as f:
                f.writelines(lines[len(lines) // 2:])
            os.replace(AUDIT + ".tmp", AUDIT)
        with open(AUDIT, "a", errors="backslashreplace") as f:
            f.write(zip_name(json.dumps(rec, ensure_ascii=False)) + "\n")
    except OSError as e:
        print("audit:", e, flush=True)


@app.after_request
def _audit_hook(resp):
    fn = AUDIT_TEXT.get(request.endpoint or "")
    if not fn or not request.path.startswith("/api/"):
        return resp
    if request.method == "GET" and request.endpoint != "api_settings_backup":
        return resp
    if request.endpoint not in ("api_login", "api_login_2fa", "api_logout") and resp.status_code == 401:
        return resp                                   # nepřihlášený – nic se nestalo
    d = request.form.to_dict() if request.files else (request.get_json(silent=True) or {})
    try:
        text = fn(d if isinstance(d, dict) else {}, request.view_args or {})
    except Exception:  # noqa – popis nesmí shodit odpověď
        text = f"{request.method} {request.path}"
    if text is None:
        return resp
    err = ""
    if resp.status_code >= 400 and resp.is_json:
        err = (resp.get_json(silent=True) or {}).get("error", "")
    user = d.get("user") if request.endpoint == "api_login" else \
        (session.get("pending") or {}).get("user") if request.endpoint == "api_login_2fa" else None
    audit(text, resp.status_code < 400, err, user=user)
    return resp


@app.get("/api/audit")
@login_required
def api_audit():
    try:
        lines = open(AUDIT, errors="replace").read().splitlines()
        if request.args.get("all") != "1":             # stránka: posledních 2000; CSV v angličtině: vše
            lines = lines[-2000:]
    except OSError:
        lines = []
    out = []
    for l in reversed(lines):
        try:
            out.append(json.loads(l))
        except ValueError:
            pass
    return jsonify({"items": out})


@app.get("/api/audit.csv")
@login_required
def api_audit_csv():
    import csv
    import io
    from flask import Response
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["čas", "uživatel", "IP", "akce", "výsledek", "chyba"])
    try:
        for l in open(AUDIT, errors="replace"):
            try:
                r = json.loads(l)
            except ValueError:
                continue
            w.writerow([datetime.fromtimestamp(r["t"]).strftime("%Y-%m-%d %H:%M:%S"), r.get("user"), r.get("ip"),
                        r.get("text"), "OK" if r.get("ok") else "odmítnuto", r.get("err", "")])
    except OSError:
        pass
    return Response("\ufeff" + zip_name(buf.getvalue()), mimetype="text/csv", headers={
        "Content-Disposition": f'attachment; filename="holbox-nas-historie_{socket.gethostname()}.csv"'})


from archaweb.shares import zip_name  # noqa: E402
