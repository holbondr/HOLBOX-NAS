# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – diagnostika pro autora (příloha ke zprávě 💬, jen když ji uživatel zaškrtne).

Textový přehled: verze, hardware, pooly, disky se SMART, služby, sdílené složky (přístupy, vnoření, FTP), zálohy, aktualizace, upozornění a chyby z logů.
Nic se neposílá samo – uživatel v okně zprávy vidí přesně ten text, který odejde.
Citlivé údaje se před zobrazením nahradí: IP a MAC adresy, e-maily, název NASu, jména uživatelů, sériová čísla
(zůstanou poslední 4 znaky), tokeny, klíče a hesla. Neposílá se protokol změn ve sdílení (identifikátor smbd_audit),
hlídač ransomwaru (vypisuje soubory) ani cesty hlouběji než první složka v poolu."""
import base64
import gzip
import json
import os
import platform
import re
import socket
import time
import psutil
from archaweb.core import EVENTS, USERS, VERSION, about_system, config, load_json, priv, sh

MAX_TEXT = 300_000                      # před kompresí; komprimovaně řádově desítky kB
SECTION_LINES = 400
NO_LOG_IDS = {"smbd_audit"}             # protokol změn ve sdílení = jména souborů
NO_LOG_UNITS = ("archa-nas-hlidac",)    # hlídač ransomwaru vypisuje zasažené soubory
UNITS = ["mininas.service", "archa-nas-helper.service", "nginx.service", "smbd.service", "nmbd.service", "nfs-server.service",
         "zfs-zed.service", "smartd.service", "mininas-autosnap.timer", "archa-nas-backup.timer", "archa-nas-maint.timer",
         "archa-nas-updcheck.timer", "archa-nas-hlidac.service", "archa-nas-iscsi.service", "nut-monitor.service",
         "tailscaled.service", "archa-vm@homeassistant.service"]


def _when(t):
    try:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(t)))
    except (TypeError, ValueError, OverflowError):
        return "?"


def _cmd(*args, timeout=30):
    rc, out, err = sh(list(args), timeout=timeout)
    return (out or err or "").rstrip() + ("" if rc == 0 else f"\n(kód {rc})")


# ---------------------------------------------------------------- jednotlivé části
def _sec_system():
    out = []
    for x in about_system():
        out.append(f"{x['name']}: {x['ver']}" if isinstance(x, dict) else f"{x[0]}: {x[1]}")
    try:
        cpu = re.search(r"^model name\s*:\s*(.+)$", open("/proc/cpuinfo").read(), re.M)
        out.append(f"CPU: {cpu.group(1).strip() if cpu else '?'} · {os.cpu_count()} vláken · {platform.machine()}")
    except OSError:
        pass
    vm = psutil.virtual_memory()
    out.append(f"RAM: {vm.total / 2**30:.1f} GB, volno {vm.available / 2**30:.1f} GB")
    try:
        du = psutil.disk_usage("/")
        out.append(f"Systémový disk /: {du.used / 1e9:.1f} / {du.total / 1e9:.1f} GB ({du.percent:.0f} %)")
    except OSError:
        pass
    out.append(f"Spuštěno: {_when(psutil.boot_time())} (běží {int((time.time() - psutil.boot_time()) / 3600)} h)")
    out.append(f"Zatížení: {' / '.join(f'{x:.2f}' for x in os.getloadavg())}")
    out.append(f"Secure Boot: {'zapnutý' if _secure_boot() else 'vypnutý nebo neznámý'}")
    out.append(f"Jazyk: {config().get('lang', '')} · časové pásmo: {time.strftime('%Z %z')}")
    return out


def _secure_boot():
    try:
        for f in os.listdir("/sys/firmware/efi/efivars"):
            if f.startswith("SecureBoot-"):
                return open(f"/sys/firmware/efi/efivars/{f}", "rb").read()[-1] == 1
    except OSError:
        pass
    return False


def _sec_pools():
    from archaweb.storage import pools
    out = [_cmd("zpool", "list", "-o", "name,size,alloc,free,frag,cap,health,autoexpand")]
    for p in pools():
        out += ["", _cmd("zpool", "status", "-P", p["name"])]
    return out


def _sec_disks():
    from archaweb.storage import disk_info, disk_key, disk_smart, pool_devices, pool_status, pools
    used = {}
    for p in pools():
        try:
            for dev in pool_devices(pool_status(p["name"])):
                used[dev] = p["name"]
        except Exception:  # noqa
            pass
    out = []
    for d in disk_info():
        d["pool"] = used.get(d["path"], "")
        kind = "NVMe" if d.get("kind") == "nvme" else "SSD" if d.get("ssd") else "virtuální" if d.get("virtual") else "HDD"
        where = d.get("pool") or ("systém" if d.get("system") else "volný")
        out.append(f"{d.get('name')}: {d.get('model', '')} · {d.get('size', 0) / 1e9:.0f} GB · {kind}{' · USB' if d.get('usb') else ''}"
                   f" · {where} · sériové …{str(d.get('serial') or '')[-4:]}" + (f" · pozice {d['slot']}" if d.get("slot") else ""))
        if d.get("virtual"):
            continue
        try:
            s = disk_smart(d["path"], False, disk_key(d))
        except Exception as e:  # noqa – diagnostika nesmí spadnout kvůli jednomu disku
            out.append(f"    SMART: chyba {e}")
            continue
        if not s.get("supported"):
            out.append("    SMART: nedostupný" + (" (disk spí)" if s.get("standby") else ""))
            continue
        keys = ("passed", "temp", "hours", "reallocated", "pending", "uncorrectable", "crc", "wear", "media_errors",
                "critical_warning", "spare", "verdict", "reasons", "last_test", "testing", "standby")
        out.append("    SMART: " + json.dumps({k: s.get(k) for k in keys if s.get(k) not in (None, "", [])}, ensure_ascii=False))
    return out


def _sec_services():
    out = []
    for u in UNITS:
        rc, st, _ = sh(["systemctl", "is-active", u], timeout=10)
        st = (st or "").strip() or "?"
        if st != "inactive" or u.split("@")[0].split(".")[0] in ("mininas", "archa-nas-helper", "nginx", "smbd", "zfs-zed"):
            out.append(f"{u}: {st}")
    failed = _cmd("systemctl", "list-units", "--failed", "--plain", "--no-legend")
    out += ["", "Selhané jednotky:", failed.strip() or "žádné"]
    return out


def _sec_shares():
    """Sdílené složky: cesta, vnoření, protokoly, přístupy (uživatelé a skupiny skryje redact / <skupina-N>), kvóty
    a co který uživatel opravdu vidí přes Windows (SMB) a FTP/SFTP. Jména souborů ne."""
    from archaweb.core import SHARES, GROUPS, UQUOTA
    from archaweb.shares import datasets, effective_access, groups, share_access, users
    shares = [x for x in load_json(SHARES, []) if isinstance(x, dict)]
    ds = {d["name"]: d for d in datasets()}
    gmap = {g["name"]: f"<skupina-{i}>" for i, g in enumerate(groups(), 1)}
    uq = load_json(UQUOTA, {})
    uq = uq if isinstance(uq, dict) else {}

    def gb(b):
        return f"{b / 1e9:.1f} GB" if b else "bez limitu"

    out = []
    for x in sorted(shares, key=lambda x: str(x.get("dataset", ""))):
        d = str(x.get("dataset", ""))
        info = ds.get(d, {})
        prot = [n for n, k in (("SMB", "smb"), ("NFS", "nfs")) if x.get(k)]
        flags = [f for f, k in (("jen pro čtení", "readonly"), ("veřejná (host)", "guest"), ("Time Machine", "timemachine"),
                                ("koš", "trash"), ("protokol změn", "audit"), ("DLNA", "dlna")) if x.get(k)]
        if x.get("ftp_anon"):
            flags.append(f"anonymní FTP ({x['ftp_anon']})")
        a = share_access(x)
        if x.get("guest"):
            who = "kdokoli (veřejná)"
        elif a["mode"] == "all":
            who = "všichni uživatelé NASu"
        else:
            who = "vybraní: " + ", ".join([f"{u} {v}" for u, v in sorted(a["users"].items())]
                                          + [f"{gmap.get(g, '<skupina>')} {v}" for g, v in sorted(a["groups"].items())]
                                          + ([f"doména {len(a['ad'])}×"] if a.get("ad") else [])) if (a["users"] or a["groups"] or a.get("ad")) else "vybraní: nikdo"
        out.append(f"„{x.get('name')}“ → dataset {d} · cesta {info.get('mountpoint', '?')}"
                   + ("" if info.get("mounted", True) else " · NEPŘIPOJENO") + (" · ZAMČENO (šifrování)" if info.get("locked") else ""))
        out.append(f"    {' + '.join(prot) or 'bez protokolu'}{' · ' + ', '.join(flags) if flags else ''} · přístup: {who}"
                   f" · kvóta složky {gb(info.get('quota', 0))}"
                   + (" · kvóty uživatelů: " + ", ".join(f"{u} {gb(v)}" for u, v in sorted(uq[d].items()) if v)
                      if isinstance(uq.get(d), dict) and any(uq[d].values()) else ""))
    if not out:
        return ["žádné sdílené složky"]
    # stejná složka pod více názvy – různé přístupy soubory neoddělí
    warn = []
    byds = {}
    for x in shares:
        byds.setdefault(str(x.get("dataset", "")), []).append(f"„{x.get('name')}“")
    for d, names in sorted(byds.items()):
        if d and len(names) > 1:
            warn.append(f"POZOR: {', '.join(names)} sdílejí stejnou složku {d} – je v nich totéž, kdo má přístup k jednomu"
                        " sdílení, vidí všechno (Windows i FTP)")
    # vnoření: sdílená složka uvnitř jiné sdílené – kdo vidí nadřazenou, vidí přes ni i vnořenou
    for x in shares:
        for y in shares:
            dx, dy = str(x.get("dataset", "")), str(y.get("dataset", ""))
            if dx and dy and dy.startswith(dx + "/"):
                warn.append(f"POZOR: „{y.get('name')}“ leží uvnitř „{x.get('name')}“ – kdo má přístup k „{x.get('name')}“,"
                            f" vidí přes ni i obsah „{y.get('name')}“ (Windows i FTP), bez ohledu na přístup nastavený u „{y.get('name')}“")
    shared = {str(x.get("dataset", "")) for x in shares}
    for n in sorted(ds):
        if n not in shared and "/" in n and any(n.startswith(sd + "/") for sd in shared):
            parent = max((sd for sd in shared if n.startswith(sd + "/")), key=len)
            warn.append(f"pozn.: složka {n} není sdílená sama, je vidět jen přes nadřazenou {parent}")
    out += [""] + (warn or ["vnořené ani dvakrát sdílené složky: žádné"])
    gl = groups()
    if gl:
        out += ["", "Skupiny:"] + [f"    {gmap[g['name']]}: {', '.join(g['members']) or '(prázdná)'}" for g in gl]
    # co kdo opravdu vidí
    out += ["", "Přístup uživatelů (Windows / SMB):"]
    for u in users():
        acc = []
        for x in shares:
            v, via = effective_access(x, u["name"])
            if v:
                acc.append(f"{x.get('name')} {v}" + (f" (přes {gmap.get(via, '<skupina>')})" if via else ""))
        out.append(f"    {u['name']}: {', '.join(acc) or '(nic)'}")
    try:
        st = priv("ftp", cmd="status")["status"]
        out += ["", f"FTP: {'zapnuté' if st.get('ftp') else 'vypnuté'}{' (i nešifrované)' if st.get('plain') else ''}"
                    f" · SFTP: {'zapnuté, port ' + str(st.get('sftp_port')) if st.get('sftp') else 'vypnuté'}"
                    f" · server {'běží' if st.get('active') else 'neběží'} · připojení {st.get('sessions', 0)}"
                    + (f" · chyba: {st['error']}" if st.get("error") else "")]
        if st.get("ftp") or st.get("sftp"):
            out.append("Přístup uživatelů (FTP/SFTP – složky, které server opravdu nabízí):")
            out += [f"    {u}: {', '.join(f) or '(nic)'}" for u, f in sorted((st.get("users") or {}).items())]
            if st.get("anon"):
                out.append("    anonymní (bez hesla, jen místní síť): " + ", ".join(f"{n} {m}" for n, m in sorted(st["anon"].items())))
            if st.get("nopw"):
                out.append(f"    bez otisku hesla (FTP jim nepůjde, než si heslo nastaví znovu): {', '.join(st['nopw'])}")
    except Exception as e:  # noqa
        out += ["", f"FTP: stav nezjištěn ({e})"]
    return out


def _sec_backups():
    from archaweb.backups import BACKUP_JOBS, bk
    st = load_json(bk().STATE, {})
    out = []
    for j in load_json(BACKUP_JOBS, []):
        s = st.get(j["id"], {})
        sch = j.get("schedule") or {}
        out.append(f"„{j.get('name')}“ · {j.get('type')} · zdroj {j.get('source')} · plán {sch.get('kind', '?')} {sch.get('time', '')}"
                   f" · {'zapnutá' if j.get('enabled', True) else 'pozastavená'}")
        out.append(f"    výsledek: {s.get('result', '–')} · poslední OK {_when(s.get('last_ok')) if s.get('last_ok') else '–'}"
                   f" · konec {_when(s.get('end')) if s.get('end') else '–'} · trvání {s.get('duration', '–')} s"
                   + (f" · zpráva: {s['msg']}" if s.get("msg") else "") + (f" · varování: {s['warn']}" if s.get("warn") else "")
                   + (f" · čeká od {_when(s['waiting_since'])}" if s.get("waiting") and s.get("waiting_since") else ""))
    return out or ["žádné úlohy záloh"]


def _sec_updates():
    from archaweb.system import GUARD_STATE
    out = ["Kontrola po aktualizaci: " + json.dumps(load_json(GUARD_STATE, None), ensure_ascii=False)]
    for f in ("/var/lib/archa-nas/updcheck.json", "/var/lib/archa-nas/kernel.json"):
        v = load_json(f, None)
        if v is not None:
            out.append(f"{os.path.basename(f)}: {json.dumps(v, ensure_ascii=False)[:1500]}")
    try:
        r = priv("logs", source="f_update", limit=80)
        lines = [l for l in (r.get("lines") or []) if not re.match(r"^\((Načítá se databáze|Reading database)", l)]
        out += ["", "Konec logu aktualizací:"] + (lines or ["(prázdný)"])
    except Exception as e:  # noqa
        out.append(f"log aktualizací: {e}")
    return out


def _sec_events():
    old = time.time() - 7 * 86400
    ev = [e for e in load_json(EVENTS, []) if isinstance(e, dict) and (e.get("t") or 0) >= old]
    out = []
    for e in ev[-100:]:
        title, text = str(e.get("title", "")), str(e.get("text", ""))
        if title.startswith(("Hlídač ransomwaru", "Ransomware guard")):      # jméno uživatele a počítače, zasažené soubory
            title, text = title.split(" – ")[0], ""
        out.append(f"{_when(e.get('t'))} [{e.get('level', '')}] {title}" + (f" – {text}" if text else ""))
    return out or ["žádná"]


def _log_lines(items):
    """Stejné hlášky se sloučí do jednoho řádku (×počet, první a poslední čas) – opakované chyby jinak zahltí přehled."""
    seen, order = {}, []
    for e in items:
        if e.get("id") in NO_LOG_IDS or any(str(e.get("u") or "").startswith(x) for x in NO_LOG_UNITS):
            continue
        k = (e.get("u") or e.get("id"), str(e.get("m", ""))[:600])
        if k in seen:
            seen[k]["n"] += 1; seen[k]["last"] = e.get("t")
        else:
            seen[k] = {"first": e.get("t"), "last": e.get("t"), "p": e.get("p"), "n": 1}; order.append(k)
    out = []
    for k in order:
        x = seen[k]
        more = f" (×{x['n']}, naposledy {_when(x['last'])})" if x["n"] > 1 else ""
        out.append(f"{_when(x['first'])} p{x['p']} {k[0]}: {k[1]}{more}")
    return out


def _sec_logs():
    out = []
    try:
        r = priv("logs", source="all", prio="warning", since=86400, limit=SECTION_LINES)
        out += ["Varování a chyby (celý systém, 24 h):"] + (_log_lines(r.get("items") or []) or ["žádné"])
    except Exception as e:  # noqa
        out.append(f"logy systému: {e}")
    try:
        r = priv("logs", source="archa", prio="all", since=86400, limit=250)
        out += ["", "Služby Holboxu (24 h):"] + (_log_lines(r.get("items") or []) or ["žádné záznamy"])
    except Exception as e:  # noqa
        out.append(f"logy Holboxu: {e}")
    try:
        r = priv("logs", source="all", prio="err", boot=-1, limit=120)
        out += ["", "Chyby z minulého spuštění:"] + (_log_lines(r.get("items") or []) or ["žádné"])
    except Exception:  # noqa – minulý start nemusí být v deníku
        pass
    return out


SECTIONS = [("Systém", _sec_system), ("Pooly", _sec_pools), ("Disky a SMART", _sec_disks), ("Služby", _sec_services), ("Sdílené složky", _sec_shares),
            ("Zálohy", _sec_backups), ("Aktualizace", _sec_updates), ("Upozornění (7 dní)", _sec_events), ("Logy", _sec_logs)]


# ---------------------------------------------------------------- zakrytí citlivých údajů
IPV4 = re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])")
IPV6 = re.compile(r"(?<![0-9A-Fa-f:])(?:[0-9A-Fa-f]{1,4}:){2,7}[0-9A-Fa-f]{0,4}(?:%\w+)?(?![0-9A-Fa-f:])")
MAC = re.compile(r"(?<![0-9A-Fa-f:])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:])")
MAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
SECRET_KV = re.compile(r"(?i)\b(pass(?:word|wd)?|heslo|secret|token|api[_-]?key|app[_-]?key|key[_-]?id|psk|auth)(\s*[:=]\s*)(\"[^\"]*\"|'[^']*'|\S+)")
TG_TOKEN = re.compile(r"\b\d{6,12}:[A-Za-z0-9_-]{30,}\b")
LONG = re.compile(r"(?<![A-Za-z0-9+/=_-])[A-Za-z0-9+/=_-]{32,}(?![A-Za-z0-9+/=_-])")
KEEP_IP = {"127.0.0.1", "0.0.0.0", "255.255.255.255", "255.255.255.0"}


def _known_words():
    """Název NASu, jména uživatelů a sériová čísla disků – nahradí se všude (i v názvech zařízení by-id)."""
    host = {socket.gethostname(), socket.gethostname().split(".")[0], str(config().get("hostname") or "")}
    users = {u.get("name") for u in load_json(USERS, []) if isinstance(u, dict) and u.get("name") and not u.get("builtin")}
    try:
        import pwd
        users |= {p.pw_name for p in pwd.getpwall() if 1000 <= p.pw_uid < 60000}     # i účty mimo seznam NASu
    except Exception:  # noqa
        pass
    users.discard("nas"); users.discard("archa")
    try:
        from archaweb.storage import disk_info
        serials = [str(d.get("serial") or "") for d in disk_info()]
    except Exception:  # noqa
        serials = []
    return {h for h in host if len(h) >= 3}, [u for u in users if len(u) >= 2], [s for s in serials if len(s) >= 6]


def redact(text):
    host, users, serials = _known_words()
    ipmap, macmap = {}, {}

    def ip(m):
        v = m.group(0)
        if v in KEEP_IP:
            return v
        if v not in ipmap:
            pre = "LAN" if re.match(r"^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)", v) else "TS" if v.startswith("100.") else "IP"
            ipmap[v] = f"<{pre}-{len(ipmap) + 1}>"
        return ipmap[v]

    def mac(m):
        return macmap.setdefault(m.group(0).lower(), f"<MAC-{len(macmap) + 1}>")

    for s in sorted(serials, key=len, reverse=True):
        text = text.replace(s, "…" + s[-4:])
    text = TG_TOKEN.sub("<token>", text)
    text = SECRET_KV.sub(lambda m: m.group(1) + m.group(2) + "<skryto>", text)
    text = MAIL.sub("<e-mail>", text)
    # jména účtů v hláškách systému (i smazaných): name=petr, user 'petr', uživatel petr
    text = re.sub(r"(?i)\b(name|user(?:name)?|login|account|uživatel|owner)=(['\"]?)[\w.$-]+", r"\1=\2<uživatel>", text)
    text = re.sub(r"(?i)\b(user|uživatel|account|účet)\s+(['\"‚„])[^'\"‘“\s]+", r"\1 \2<uživatel>", text)
    text = re.sub(r"/home/[^/\s,;:'\"]+", "/home/<uživatel>", text)
    text = MAC.sub(mac, text)
    text = IPV4.sub(ip, text)
    text = IPV6.sub(lambda m: m.group(0) if m.group(0).count(":") < 3 or re.fullmatch(r"[0-9:]+", m.group(0)) else "<IPv6>", text)
    text = LONG.sub(lambda m: m.group(0) if m.group(0).startswith(("/dev/", "ata-", "nvme-", "usb-", "wwn-", "scsi-")) else "<dlouhý řetězec>", text)
    for h in sorted(host, key=len, reverse=True):
        text = re.sub(rf"(?<![\w-]){re.escape(h)}(?![\w-])", "<nas>", text)
    for i, u in enumerate(sorted(users, key=len, reverse=True), 1):
        text = re.sub(rf"(?<![\w-]){re.escape(u)}(?![\w-])", f"<uživatel-{i}>", text)
    # cesty v poolech: jen pool a první složka (/pool1/Fotky/…), jména souborů ne
    try:
        from archaweb.storage import pools
        pnames = [p["name"] for p in pools()]
    except Exception:  # noqa
        pnames = []
    for p in pnames:
        text = re.sub(rf"(?<![\w.:/-])(/{re.escape(p)}/[^/\s\"']+)/[^\s\"',;)]+", r"\1/…", text)
    return text


# ---------------------------------------------------------------- celek
_cache = {}


def diag_text(fresh=False):
    if not fresh and _cache.get("t", 0) > time.time() - 120:
        return _cache["v"]
    parts = [f"Holbox NAS – diagnostika · verze {VERSION} · vytvořeno {_when(time.time())}",
             "Citlivé údaje (adresy, název NASu, uživatelé, sériová čísla, klíče a hesla) jsou nahrazené. Jména souborů se neposílají."]
    for title, fn in SECTIONS:
        try:
            lines = fn()
        except Exception as e:  # noqa – jedna část nesmí shodit celou diagnostiku
            lines = [f"(nepodařilo se zjistit: {e})"]
        if len(lines) > SECTION_LINES:
            lines = lines[-SECTION_LINES:]
        parts += ["", "=" * 8 + f" {title} " + "=" * 8] + [str(x) for x in lines]
    text = redact("\n".join(parts))
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT] + "\n… (zkráceno)"
    _cache.update(t=time.time(), v=text)
    return text


def diag_packed(text):
    """gzip + base64 – tak putuje na server autora (D1 drží text)."""
    return base64.b64encode(gzip.compress(text.encode("utf-8"), 9)).decode()
