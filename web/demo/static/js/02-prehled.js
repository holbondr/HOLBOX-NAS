// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Ondrej Holba
"use strict";
// Holbox NAS – web: Přehled a LED aktivity disků. Soubory js/01–10 se načítají v pořadí (index.html), sdílejí globální rozsah.
// ------------------------------------------------------------ Přehled
pages.overview = async quiet => {
  const o = await api("/api/overview");
  hostIP = o.ip;
  setHealth(o.pools);
  if (!quiet) api("/api/disks/smart").then(r => { SMART = r; if ($("#ovHero")) pages.overview(true).catch(() => { }); }).catch(() => { });
  const h = o.history, last = h[h.length - 1] || {}, sm = o.summary || {};
  const memP = o.mem.used / o.mem.total * 100;
  const svcName = { smbd: "SMB (Samba)", "nfs-server": "NFS", "zfs-zed": "ZFS hlídač (ZED)", "mininas-autosnap.timer": "Automatické snapshoty" };

  // ---- co vyžaduje pozornost (nejhorší nahoře)
  const issues = [];
  const add = (lv, text, href) => issues.push({ lv, text, href });
  MOK = o.mok; MOK_PW = o.mok_pw || "";
  if (!o.zfs_module) {
    if (o.secure_boot && o.mok === "pending") add("bad", "Secure Boot: klíč modulu ZFS čeká na potvrzení – restartuj NAS a potvrď ho na obrazovce NASu", "#mok");
    else if (o.secure_boot && ["missing", "unknown"].includes(o.mok)) add("bad", "Secure Boot blokuje modul ZFS – je potřeba jednou potvrdit klíč", "#mok");
    else add("bad", o.secure_boot && o.mok !== "enrolled" ? "Modul ZFS se nenačetl – vypni Secure Boot v UEFI/BIOSu a NAS restartuj" : "Modul ZFS se nenačetl – zkus NAS restartovat", "#update");
  }
  if (o.zfs_module && !o.pools.length) add("warn", "Zatím není vytvořený žádný pool – data nemají kam", "#storage");
  o.pools.filter(p => p.health !== "ONLINE").forEach(p => add(p.health === "DEGRADED" ? "warn" : "bad", `${PL(p.name)}: ${healthCz(p.health)}`, "#storage"));
  const errDisks = o.disks.filter(d => d.err);
  if (errDisks.length) add("bad", `Disk s chybou: ${errDisks.map(d => (d.serial || d.path) + (d.pos ? ` (${d.pos})` : "")).join(", ")}`, "#storage");
  const smV = Object.values(SMART).filter(m => m && m.verdict);
  if (smV.some(m => m.verdict === "bad")) add("bad", "SMART hlásí vadný disk – zálohuj a vyměň", "#storage");
  else if (smV.some(m => m.verdict === "warn")) add("warn", "SMART: některý disk chce sledovat", "#storage");
  if (sm.kernel?.blocked) add("bad", "Nové jádro nemá modul ZFS – restart je zablokovaný", "#update");
  (sm.backup?.failed || []).forEach(n => add("warn", `Záloha „${n}“ naposledy selhala`, "#backup"));
  if (o.pools.length && !sm.backup?.jobs) add("info", "Data zatím nemají zálohu mimo tento NAS – nastav zálohu na USB disk nebo jiný Holbox", "#backup");
  Object.entries(o.services).filter(([k, v]) => v !== "active" && k !== "nfs-server").forEach(([k]) => add("warn", `Služba ${svcName[k] || k} neběží`, "#overview"));
  if (sm.ha === "failed") add("bad", "Home Assistant se nepodařilo spustit", "#apps");
  if (sm.hlidac?.alarm && !sm.hlidac.alarm.test) add("bad", (LANG === "en" ? "Ransomware guard: alarm – " : "Hlídač ransomwaru: poplach – ") + (sm.hlidac.alarm.user || "?") + " (" + (sm.hlidac.alarm.machine || sm.hlidac.alarm.ip || "") + ")", "#hlidac");
  const ups = sm.ups;
  if (ups?.state === "ob") add("bad", "Výpadek proudu – NAS běží na baterii UPS" + (ups.shutdown_at ? ` (vypne se za ${upsLeft(ups.shutdown_at)})` : ""), "#ups");
  if (ups?.state === "lb") add("bad", "Baterie UPS je téměř vybitá – NAS se vypíná", "#ups");
  if (ups?.state === "nocomm") add("warn", "Ztraceno spojení s UPS – NAS nepozná výpadek proudu", "#ups");
  if (ups?.replace) add("warn", "Baterie UPS je opotřebovaná – vyměň ji", "#ups");
  o.pools.filter(p => p.layout && p.layout.tolerance === 0).forEach(p => add("info",
    `${PL(p.name)} nemá ochranu (${p.layout.disks === 1 ? "1 disk" : p.layout.disks + " disky bez zrcadla"}) – výpadek disku = ztráta dat`, "#storage"));
  if (sm.update?.available) add("info", `Je dostupná nová verze Holbox NAS ${sm.update.candidate}`, "#update");
  if (sm.kernel?.reboot_needed && !sm.kernel?.blocked) add("info", "Aktualizace systému čekají na restart", "#update");
  if ((sm.enc_locked || []).length) add("warn", (LANG === "en" ? "Locked encrypted folders: " : "Zamčené šifrované složky: ") + sm.enc_locked.map(n => DL(n)).join(", ") + (LANG === "en" ? " – unlock them" : " – odemkni je"), "#datasets");
  const rank = { bad: 0, warn: 1, info: 2 };
  issues.sort((a, b) => rank[a.lv] - rank[b.lv]);
  const worst = issues.some(i => i.lv === "bad") ? "bad" : issues.some(i => i.lv === "warn") ? "warn" : "ok";
  const ICON = { ok: "✓", warn: "!", bad: "✕" };
  const hero = `<div class="ov-hero-main"><div class="ov-hero-icon ${worst}">${ICON[worst]}</div>
    <div class="ov-hero-txt"><h2>${worst === "ok" ? "Vše v pořádku" : worst === "warn" ? "Něco chce tvou pozornost" : "Problém – podívej se na to"}</h2>
      ${worst === "ok" && !issues.length ? `<p class="muted">Disky, pooly i služby běží bez chyb.</p>` : `<ul class="ov-issues">${issues.map(i => `<li class="${i.lv}"><a href="${i.href}">${esc(i.text)} →</a></li>`).join("")}</ul>`}</div></div>`;
  const heroKv = `<dl class="ov-hero-kv"><dt>Název</dt><dd data-noi18n>${esc(o.host)}</dd><dt>IP adresa</dt><dd data-noi18n>${esc(o.ip)}</dd><dt>Doba běhu</dt><dd>${dur(o.uptime)}</dd></dl>`;

  // ---- dlaždice
  const tot = o.pools.reduce((a, p) => a + cap(p).total, 0), used = o.pools.reduce((a, p) => a + cap(p).used, 0), pct = tot ? Math.round(used / tot * 100) : 0;
  const temps = Object.values(SMART).map(m => m && m.temp).filter(t => t != null), tmax = temps.length ? Math.max(...temps) : null;
  const dataDisks = o.disks.filter(d => !d.system);
  const bl = sm.backup?.last;
  const vms = (sm.vms || []).filter(v => v.state !== "failed" || v.name !== "homeassistant");   // spadlý HA hlásí horní souhrn
  const haOnly = !vms.some(v => v.name !== "homeassistant");
  const haTile = haOnly && ["active", "activating", "deactivating"].includes(sm.ha);   // vypnutý Home Assistant v přehledu nepřekáží
  const vmTitle = v => v.name === "homeassistant" ? "Home Assistant" : v.kind === "docker" ? (LANG === "en" ? "Docker apps" : "Docker aplikace") : v.title;
  const vmUp = vms.filter(v => v.state === "active").length, vmBad = vms.some(v => v.state === "failed"), vmBusy = vms.some(v => ["activating", "deactivating"].includes(v.state));
  // souhrn disků pro sekci Úložiště (místo a disky jsou tam, ne v dlaždicích)
  const diskSum = `${dataDisks.length} ${dataDisks.length === 1 ? "disk" : dataDisks.length >= 2 && dataDisks.length <= 4 ? "disky" : "disků"} · `
    + (errDisks.length ? `<span class="t-bad">${errDisks.length} s chybou</span>` : `<span class="t-ok">vše OK</span>`)
    + (tmax != null ? ` · <span class="${tempCls(tmax)}" data-noi18n>max ${tmax} °C</span>` : "");
  const trTile = !!(sm.trash && Object.keys(sm.trash.shares || {}).length);
  const hl = sm.hlidac || {}, hlT = !!(hl.watched || hl.alarm);     // bez sdílených složek nemá co hlídat
  const tile = (href, icon, label, value, sub, cls = "") => `<a class="ov-tile ${cls}" href="${href}"><span class="ov-t-icon">${ic(icon)}</span><span class="ov-t-lbl">${label}</span><b class="ov-t-val">${value}</b><span class="ov-t-sub">${sub}</span></a>`;
  const vmTile = !haOnly && vms.length ? tile("#apps", "apps", "Aplikace",
    `<span data-noi18n>${LANG === "en" ? `${vmUp} running` : `běží ${vmUp}`}</span>`,
    `<span data-noi18n>${vms.map(v => esc(vmTitle(v)) + (v.state === "failed" ? (LANG === "en" ? " (failed)" : " (spadl)") : v.state === "activating" ? (LANG === "en" ? " (starting)" : " (startuje)") : v.state === "deactivating" ? (LANG === "en" ? " (stopping)" : " (vypíná se)") : "")).join(" · ")}</span>`,
    vmBad ? "warn" : vmBusy ? "info" : "ha") : "";
  setAdvDot(!!ups && (["ob", "lb", "nocomm"].includes(ups.state) || !!ups.replace));
  const tiles = [
    tile("#backup", "shield", "Zálohy", !sm.backup?.jobs ? "–" : sm.backup.running ? "běží…" : bl ? (bl.result === "ok" ? "✓ OK" : "✕ chyba") : "zatím ne",
      !sm.backup?.jobs ? "nenastavené – nastavit →" : bl ? `${esc(bl.name)} · ${ago(bl.end)}` : `${sm.backup.jobs} ${sm.backup.jobs === 1 ? "úloha" : sm.backup.jobs <= 4 ? "úlohy" : "úloh"}`, !sm.backup?.jobs ? "warn" : bl && bl.result !== "ok" ? "warn" : ""),
    tile("#snapshots", "history", "Snapshoty", `${o.snapshots}`, sm.autosnap
      ? `<span data-noi18n>${LANG === "en" ? `automatic for ${sm.autosnap} folder${sm.autosnap === 1 ? "" : "s"}` : `automaticky u ${sm.autosnap} ${sm.autosnap === 1 ? "složky" : "složek"}`}</span>`
      : "automatické vypnuté – zapnout →"),
    ...(hlT ? [tile("#hlidac", "guard", LANG === "en" ? "Ransomware guard" : "Hlídač ransomwaru",
      hl.alarm ? (hl.alarm.test ? (LANG === "en" ? "test" : "zkouška") : (LANG === "en" ? "ALARM" : "POPLACH")) : hl.enabled ? (LANG === "en" ? "watching" : "hlídá") : (LANG === "en" ? "off" : "vypnutý"),
      `<span data-noi18n>${hl.alarm ? esc(hl.alarm.user || "") + " · " + ago(hl.alarm.t) : hl.enabled ? (LANG === "en" ? `${hl.watched} shared folder${hl.watched === 1 ? "" : "s"}` : `${hl.watched} ${hl.watched === 1 ? "sdílenou složku" : hl.watched <= 4 ? "sdílené složky" : "sdílených složek"}`) : (LANG === "en" ? "turn on →" : "zapnout →")}</span>`,
      hl.alarm ? (hl.alarm.test ? "warn" : "bad") : hl.enabled ? "" : "warn")] : []),
    ...(trTile ? [tile("#trash", "trash", "Koš", `<span data-noi18n>${!sm.trash.count ? (LANG === "en" ? "empty" : "prázdný") : LANG === "en" ? `${sm.trash.count} file${sm.trash.count === 1 ? "" : "s"}`
        : `${sm.trash.count} ${sm.trash.count === 1 ? "soubor" : sm.trash.count <= 4 ? "soubory" : "souborů"}`}</span>`,
      `<span data-noi18n>${sm.trash.count ? bytes(sm.trash.bytes) + " · " : ""}${LANG === "en" ? `deleted after ${sm.trash.days} days` : `maže se po ${sm.trash.days} dnech`}</span>`)] : []),
    tile("#update", "update", "Aktualizace", sm.update?.available ? "nová verze" : tr("aktuální", "current"), sm.update?.available ? `<span data-noi18n>${esc(sm.update.installed)} → ${esc(sm.update.candidate)}</span>` : `<span data-noi18n>v${esc(sm.update?.installed || "")}</span>`, sm.update?.available ? "info" : ""),
    ...(vmTile ? [vmTile] : []),
    ...(haTile ? [tile("#apps", "home", "Home Assistant", sm.ha === "active" ? "běží" : sm.ha === "deactivating" ? "vypíná se" : "startuje", "chytrá domácnost · Aplikace →", sm.ha === "active" ? "ha" : "info")] : []),
    ...(ups ? [tile("#ups", "battery", "UPS", UPS_STATE[ups.state][1], upsBat(ups) || "–", { ob: "bad", lb: "bad", nocomm: "warn" }[ups.state] || (ups.replace ? "warn" : ""))] : []),
    tile("#notify", "bell", "Upozornění", `<span class="ov-ch">${[["Telegram", sm.telegram], ["E-mail", sm.mail]].map(([n, on]) =>
        `<span class="${on ? "on" : ""}"><span data-noi18n>${n}</span><i data-noi18n>${on ? (LANG === "en" ? "ON" : "ZAP") : (LANG === "en" ? "OFF" : "VYP")}</i></span>`).join("")}</span>`,
      (sm.telegram || sm.mail ? "" : "nastavit Telegram / e-mail →") + (sm.unread ? `${sm.telegram || sm.mail ? "" : " · "}${sm.unread} nepřečt.` : ""), sm.telegram || sm.mail ? "" : "warn")].join("");

  // disky poolu jako malé šuplíky s číslem pozice, seskupené podle skupin (RAIDZ / zrcadlo / náhradní)
  const posNo = {}; let pn = 0;
  o.disks.filter(d => !d.system).forEach(d => posNo[d.path] = d.slot || ++pn);
  const VGN = { raidz1: "RAIDZ1", raidz2: "RAIDZ2", raidz3: "RAIDZ3", mirror: "Mirror", spares: "Spare" };
  const poolDisks = p => {
    const ds = o.disks.filter(d => d.pname === p.name);
    if (!ds.length) return "";
    const groups = [];
    ds.forEach(d => { let g = groups.find(x => x.vg === d.vg); if (!g) groups.push(g = { vg: d.vg, ds: [] }); g.ds.push(d); });
    const many = groups.filter(g => g.vg !== "spares").length > 1;
    return `<div class="ov-pdisks">${groups.map(g => `<div class="pd-g${g.vg === "spares" ? " spare" : ""}"><span class="pd-gl">${g.vg ? VGN[g.vg.replace(/-\d+$/, "")] || esc(g.vg) : "Stripe"}</span><div class="pd-row">${g.ds.map(d => {
      const c = d.err ? "bad" : d.state === "AVAIL" || d.state === "INUSE" ? "spare" : d.state && d.state !== "ONLINE" ? "warn" : "ok";
      return `<span class="pd ${c}" title="${esc((d.pos || (LANG === "en" ? "Bay " : "Pozice ") + posNo[d.path]) + " · " + bytes(d.size, 0) + " · " + (d.serial || d.path) + " · " + healthCz(d.state))}" data-noi18n><span class="hdd" data-act-dev="${esc(d.path)}"></span>${posNo[d.path]}</span>`;
    }).join("")}</div></div>`).join("")}</div>`;
  };
  const poolCards = o.pools.map(p => { const u = cap(p); return `
    <div class="card ov-pool"><div class="card-head"><h2>${poolTitle(p)}</h2><div class="row">${layoutBadge(p)}<span class="badge ${healthClass(p.health)}">${healthCz(p.health)}</span></div></div>
      <div class="ov-pool-body">
        <div class="ring ${u.pct >= 90 ? "bad" : u.pct >= 80 ? "warn" : ""}" style="--p:${u.pct}"><div>${u.pct} %<small>využito</small></div></div>
        <dl class="kv ov-kv"><dt>Volno</dt><dd><b>${bytes(u.total - u.used)}</b></dd><dt>Využito</dt><dd>${bytes(u.used)} / ${bytes(u.total)}</dd>
          <dt>Zabezpečení</dt><dd>${esc(p.layout ? p.layout.text : "")}</dd></dl>
      </div>${poolDisks(p)}</div>`; }).join("");

  const memApp = Math.max(0, o.mem.used - o.mem.arc);
  const css = getComputedStyle(document.documentElement), ACC = css.getPropertyValue("--accent").trim() || "#3b82f6", ACC2 = css.getPropertyValue("--accent2").trim() || "#60a5fa";
  const axis = `<div class="ch-axis"><span>−5 min</span><span>−2,5 min</span><span>teď</span></div>`;
  const stats = id => `<div class="ch-stats" id="${id}St" data-noi18n></div>`;
  const chip = (c, label, id, val) => `<span><i style="background:${c}"></i>${label} <b id="${id}" data-noi18n>${val}</b></span>`;
  const perf = `
    <div class="card ov-perf"><div class="ov-perf-head"><span>CPU</span><b id="ovCpuVal">${Math.round(last.cpu || 0)} %</b></div>
      <div class="legend">${o.cpus} jádra · zatížení ${o.load.map(x => LANG === "en" ? x.toFixed(2) : x.toFixed(2).replace(".", ",")).join(" / ")}</div>
      <div class="ch-tip" hidden></div><canvas class="chart ov" id="ovCpu"></canvas>${axis}${stats("ovCpu")}</div>
    <div class="card ov-perf"><div class="ov-perf-head"><span>RAM</span><b><span id="ovMemVal" data-noi18n>${ram(memApp)}</span> <small data-noi18n>/ ${ram(o.mem.total)}</small></b></div>
      <div class="legend ch-leg">${chip(ACC, "programy", "ovMemApp", ram(memApp))}${chip(ACC + "66", "cache ZFS", "ovMemArc", ram(o.mem.arc))}</div>
      <div class="ch-tip" hidden></div><canvas class="chart ov" id="ovMem"></canvas>${axis}${stats("ovMem")}
      <div class="ch-note">cache ZFS se uvolní sama, když paměť chybí</div></div>
    <div class="card ov-perf"><div class="ov-perf-head"><span>Síť</span><b><span style="color:${CC("rx", "#22c55e")}">↓</span> <span id="ovRx">${rate(last.rx || 0)}</span></b></div>
      <div class="legend ch-leg">${chip(CC("rx", "#22c55e"), "stahování", "ovRx2", rate(last.rx || 0))}${chip(CC("tx", "#a78bfa"), "odesílání", "ovTx", rate(last.tx || 0))}</div>
      <div class="ch-tip" hidden></div><canvas class="chart ov" id="ovNet"></canvas>${axis}${stats("ovNet")}</div>
    <div class="card ov-perf"><div class="ov-perf-head"><span>Disky</span><b><span style="color:${CC("dr", "#f59e0b")}">▲</span> <span id="ovDr">${rate(last.dr || 0)}</span></b></div>
      <div class="legend ch-leg">${chip(CC("dr", "#f59e0b"), "čtení", "ovDr2", rate(last.dr || 0))}${chip(CC("dw", "#60a5fa"), "zápis", "ovDw", rate(last.dw || 0))}</div>
      <div class="ch-tip" hidden></div><canvas class="chart ov" id="ovDisk"></canvas>${axis}${stats("ovDisk")}</div>`;

  // systém, jádro, ZFS a služby v jednom řádku vedle nadpisu Přehled (celé verze v bublině)
  const sysLine = `<span class="ovs-i" title="${esc(o.os)}"><i>Systém</i> <b data-noi18n>${esc(o.os.replace("GNU/Linux ", ""))}</b></span>`
    + `<span class="ovs-i" title="${esc(o.kernel)}"><i>Jádro</i> <b data-noi18n>${esc(o.kernel.replace(/[-+].*$/, ""))}</b></span>`
    + `<span class="ovs-i" title="${esc(o.zfs)}"><i>ZFS</i> <b data-noi18n>${esc(o.zfs.replace("zfs-", "").replace(/-.*$/, ""))}</b></span>`
    + Object.entries(o.services).map(([k, v]) => `<span class="ovs-s" title="${v === "active" ? "běží" : esc(v)}"><span class="dot ${v === "active" ? "ok" : "bad"}"></span>${svcName[k] || esc(k)}</span>`).join("");
  const nT = 4 + (haTile ? 1 : 0) + (ups ? 1 : 0) + (trTile ? 1 : 0) + (hlT ? 1 : 0), tilesCss = `--n:${nT};--h:${nT}`;   // služby v jedné řadě (úzké displeje: viz CSS)
  const compact = o.disks.filter(d => !d.system).length > 8;
  const noPool = `<div class="card empty">${emptyArt("storage", `Zatím není vytvořený žádný pool. <a class="btn primary sm" href="#storage">Vytvořit pool</a>`)}</div>`;
  if (quiet && $("#ovHero")) {
    // jen to, co se změnilo – jinak by obnova vyměnila dlaždici pod myší a klik by se „ztratil“
    setHtml($("#ovHero"), hero); setHtml($("#ovHeroKv"), heroKv); setHtml($("#ovSys"), sysLine); setHtml($("#ovTiles"), tiles); setHtml($("#ovPools"), poolCards || noPool);
    $("#ovTiles").style.cssText = tilesCss; setHtml($("#ovDiskSum"), diskSum);
    $("#ovBays").classList.toggle("compact", compact); setHtml($("#ovBays"), miniBays(o.disks, compact)); applyAct();
    $("#ovCpuVal").textContent = Math.round(last.cpu || 0) + " %";
    $("#ovMemVal").textContent = ram(memApp); $("#ovMemApp").textContent = ram(memApp); $("#ovMemArc").textContent = ram(o.mem.arc);
    $("#ovRx").textContent = rate(last.rx || 0); $("#ovRx2").textContent = rate(last.rx || 0); $("#ovTx").textContent = rate(last.tx || 0);
    $("#ovDr").textContent = rate(last.dr || 0); $("#ovDr2").textContent = rate(last.dr || 0); $("#ovDw").textContent = rate(last.dw || 0);
  } else {
    main().innerHTML = `
      <div class="ov-title"><h1>Přehled</h1><div class="ov-sysline" id="ovSys">${sysLine}</div></div>
      <div class="card ov-hero${perfOpen() ? " perf-open" : ""}"><div id="ovHero">${hero}</div>
        <button class="btn sm ghost ov-perf-tgl" id="ovPerfTgl" aria-expanded="${perfOpen()}">${ic("pie", "sm")}<span>Výkon – CPU, paměť, síť, disky</span><i class="ov-perf-arr">▾</i></button>
        <div class="ov-hperfs">${perf}</div><div id="ovHeroKv">${heroKv}</div></div>
      <div class="ov-tiles" id="ovTiles" style="${tilesCss}">${tiles}</div>
      <h3 class="ov-sec">Úložiště <a class="ov-sec-link" href="#space">Využití místa →</a></h3>
      <div class="ov-store">
        <div class="ov-pools" id="ovPools">${poolCards || noPool}</div>
        <div class="card ov-disks"><div class="card-head"><h2>Disky</h2><span class="muted" id="ovDiskSum">${diskSum}</span></div>
          <div class="mini-bays${compact ? " compact" : ""}" id="ovBays">${miniBays(o.disks, compact)}</div>
          <a class="btn sm ghost ov-disks-link" href="#storage">Úložiště a disky →</a></div>
      </div>
      <div id="ovProtWrap"></div>
`;
    [["#ovHero", hero], ["#ovHeroKv", heroKv], ["#ovSys", sysLine], ["#ovTiles", tiles], ["#ovPools", poolCards || noPool], ["#ovDiskSum", diskSum], ["#ovBays", miniBays(o.disks, compact)]]
      .forEach(([q, h]) => { const el = $(q); if (el) el._raw = h; });
    $("#ovPerfTgl").onclick = () => {                 // telefon: grafy výkonu sbalené, rozbalí se klepnutím (pamatuje se)
      const open = !$(".ov-hero").classList.contains("perf-open");
      $(".ov-hero").classList.toggle("perf-open", open); $("#ovPerfTgl").setAttribute("aria-expanded", String(open));
      try { localStorage.setItem("mininas-ov-perf", open ? "1" : "0"); } catch { }
      if (open) pages.overview(true).catch(() => { });  // grafy se kreslí podle šířky – po rozbalení znovu
    };
    protLoad();
    pages.overview(true).catch(() => { });
    return;
  }
  if (Date.now() - PROT_T > 30000) protLoad();
  // grafy výkonu (posledních 5 minut po 2 s); bublina při najetí myší: čas + hodnoty
  const tm = i => `<b data-noi18n>${new Date((h[i] || {}).t * 1000).toLocaleTimeString(LANG === "en" ? "en-GB" : "cs-CZ")}</b><br>`;
  const pctGB = v => ram(v / 100 * o.mem.total);
  perfSet(h, o, { cpu: ACC2, mem: ACC, rx: CC("rx", "#22c55e"), tx: CC("tx", "#a78bfa"), dr: CC("dr", "#f59e0b"), dw: CC("dw", "#60a5fa") });
};
// ------------------------------------------------------------ Grafy výkonu v Přehledu
// Plynulý posun (kreslí se každý snímek, nejnovější vzorek „přijíždí“ zprava), osa se dorovnává plynule na hezká čísla,
// síť a disky zrcadlově (stahování / čtení nahoru, odesílání / zápis dolů), RAM skládaně, společný kurzor ve všech grafech.
const PF = { h: [], st: {}, hover: null, hoverId: "", raf: 0, last: 0, col: {}, total: 0 };
const PF_REDUCE = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
const PF_WIN = 300, PF_LAG = 2.4;                        // okno 5 min; o kolik za „teď“ se kreslí (vzorky chodí po 2 s)
const niceMax = v => { if (!(v > 0)) return 1; const p = Math.pow(10, Math.floor(Math.log10(v))); for (const m of [1, 2, 2.5, 5, 10]) if (m * p >= v) return m * p; return 10 * p; };
function perfDefs() {
  const C = PF.col, gb = v => ram(v / 100 * PF.total);
  return [
    { id: "ovCpu", kind: "one", fixed: 100, fmt: v => Math.round(v) + " %", s: [{ k: "cpu", c: C.cpu, n: "CPU" }] },
    { id: "ovMem", kind: "stack", fixed: 100, fmt: gb, s: [{ k: "app", c: C.mem, n: tr("programy", "programs"), a: .75 }, { k: "arc", c: C.mem, n: tr("cache ZFS", "ZFS cache"), a: .28 }] },
    { id: "ovNet", kind: "mirror", fmt: rate, s: [{ k: "rx", c: C.rx, n: tr("↓ stahování", "↓ download") }, { k: "tx", c: C.tx, n: tr("↑ odesílání", "↑ upload") }] },
    { id: "ovDisk", kind: "mirror", fmt: rate, s: [{ k: "dr", c: C.dr, n: tr("▲ čtení", "▲ read") }, { k: "dw", c: C.dw, n: tr("▼ zápis", "▼ write") }] },
  ];
}
const pfA = (col, a) => { const m = /^#([0-9a-f]{6})$/i.exec(col || ""); if (!m) return col; const n = parseInt(m[1], 16); return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`; };
const pfVal = (d, k) => k === "app" ? Math.max(0, (d.mem || 0) - (d.arc || 0)) : (d[k] || 0);
function perfSet(h, o, col) {
  PF.h = h || []; PF.col = col; PF.total = o.mem.total;
  perfStats();
  perfDefs().forEach(d => perfBind(d.id));
  if (PF_REDUCE) perfFrame(true); else if (!PF.raf) PF.raf = requestAnimationFrame(() => perfFrame());
}
function perfStats() {
  const t0 = srvNow() - PF_WIN, v = PF.h.filter(d => d.t >= t0);
  if (!v.length) return;
  perfDefs().forEach(def => {
    const el = document.getElementById(def.id + "St"); if (!el) return;
    if (def.kind === "mirror") {
      const a = v.map(d => d[def.s[0].k] || 0), b = v.map(d => d[def.s[1].k] || 0);
      el.innerHTML = `<span>${def.s[0].n.split(" ")[0]} Ø <b>${def.fmt(a.reduce((x, y) => x + y, 0) / a.length)}</b> · max <b>${def.fmt(Math.max(...a))}</b></span><span class="r">${def.s[1].n.split(" ")[0]} max <b>${def.fmt(Math.max(...b))}</b></span>`;
    } else {
      const a = v.map(d => def.s.reduce((x, s) => x + pfVal(d, s.k), 0));
      el.innerHTML = `<span>min <b>${def.fmt(Math.min(...a))}</b></span><span>Ø <b>${def.fmt(a.reduce((x, y) => x + y, 0) / a.length)}</b></span><span>max <b>${def.fmt(Math.max(...a))}</b></span>`;
    }
  });
}
function perfBind(id) {
  const cv = document.getElementById(id);
  if (!cv || cv._pf) return;
  cv._pf = true;
  cv.addEventListener("mousemove", e => { const r = cv.getBoundingClientRect(); PF.hover = pfNow() - PF_WIN + (e.clientX - r.left) / r.width * PF_WIN; PF.hoverId = id; if (PF_REDUCE) perfFrame(true); });
  cv.addEventListener("mouseleave", () => { PF.hover = null; PF.hoverId = ""; if (PF_REDUCE) perfFrame(true); });
}
const pfNow = () => { const lt = (PF.h[PF.h.length - 1] || {}).t || srvNow(), n = srvNow() - PF_LAG;
  return PF_REDUCE || n - lt > 6 ? lt : n; };         // data se zastavila (výpadek spojení, ukázka) → konec grafu = poslední vzorek
function perfFrame(once) {
  if (!once) PF.raf = 0;
  if (page !== "overview" || !document.getElementById("ovCpu")) return;
  const t = performance.now();
  if (once || t - PF.last > 30) { PF.last = t; if (!document.hidden) perfDefs().forEach(perfDraw); }   // ~30 snímků/s stačí
  if (!once && !PF_REDUCE) PF.raf = requestAnimationFrame(() => perfFrame());
}
function perfDraw(def) {
  const cv = document.getElementById(def.id); if (!cv) return;
  const w = cv.clientWidth, h = cv.clientHeight; if (!w || !h) return;
  const dpr = window.devicePixelRatio || 1;
  if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
  const c = cv.getContext("2d"); c.setTransform(dpr, 0, 0, dpr, 0, 0); c.clearRect(0, 0, w, h);
  const H = PF.h; if (H.length < 2) return;
  const css = getComputedStyle(document.documentElement), LINE = css.getPropertyValue("--line").trim(), MUTED = css.getPropertyValue("--muted").trim(), PANEL = css.getPropertyValue("--panel2").trim();
  const now = pfNow(), t0 = now - PF_WIN, X = t => (t - t0) / PF_WIN * w;
  const vis = H.filter(d => d.t >= t0 - 6);
  // body do „teď“ + dopočítaný bod přesně v „teď“ (křivka končí u tečky a plynule se prodlužuje)
  const upto = vis.filter(d => d.t <= now), nx = vis.find(d => d.t > now), pv = upto[upto.length - 1];
  const pts = upto.slice();
  if (pv && nx) { const f = (now - pv.t) / Math.max(.001, nx.t - pv.t), d = { t: now }; ["cpu", "mem", "arc", "rx", "tx", "dr", "dw"].forEach(k => d[k] = (pv[k] || 0) + ((nx[k] || 0) - (pv[k] || 0)) * f); pts.push(d); }
  if (pts.length < 2) return;
  const mirror = def.kind === "mirror", mid = Math.round(h / 2) + .5, top = 3;
  let sc = def.fixed;
  if (!sc) {
    let m = 0; vis.forEach(d => def.s.forEach(s => m = Math.max(m, pfVal(d, s.k))));
    const tgt = niceMax(m * 1.1), st = PF.st[def.id] || (PF.st[def.id] = { sc: tgt });
    st.sc += (tgt - st.sc) * (PF_REDUCE ? 1 : .07); st.sc = Math.max(st.sc, m * 1.02, 1); sc = st.sc;
  }
  const Y = (v, i) => mirror ? (i === 0 ? mid - Math.min(v, sc) / sc * (mid - top) : mid + Math.min(v, sc) / sc * (h - top - mid)) : h - 1 - Math.min(v, sc) / sc * (h - 1 - top);
  // mřížka + hodnoty na ose
  c.lineWidth = 1; c.strokeStyle = LINE; c.setLineDash([3, 4]);
  const gl = mirror ? [top + .5, h - top - .5] : [top + .5, Math.round((h + top) / 2) + .5];
  gl.forEach(y => { c.beginPath(); c.moveTo(0, y); c.lineTo(w, y); c.stroke(); });
  c.setLineDash([]);
  if (mirror) { c.globalAlpha = .9; c.beginPath(); c.moveTo(0, mid); c.lineTo(w, mid); c.stroke(); c.globalAlpha = 1; }
  c.font = "10px system-ui, sans-serif"; c.fillStyle = MUTED; c.globalAlpha = .85; c.textBaseline = "top";
  const lbl = mirror ? [[def.fmt(sc), top + 2], [def.fmt(sc), h - top - 12]] : [[def.fmt(sc), top + 2], [def.fmt(sc / 2), (h + top) / 2 + 2]];
  lbl.forEach(([t, y]) => c.fillText(t, 4, y)); c.globalAlpha = 1;
  // křivky (hladké: kvadratické přes středy úseků)
  const path = P => { c.moveTo(P[0][0], P[0][1]); for (let i = 1; i < P.length - 1; i++) c.quadraticCurveTo(P[i][0], P[i][1], (P[i][0] + P[i + 1][0]) / 2, (P[i][1] + P[i + 1][1]) / 2); c.lineTo(P[P.length - 1][0], P[P.length - 1][1]); };
  let base = pts.map(() => 0);
  const ends = [];
  def.s.forEach((s, i) => {
    const P = pts.map((d, j) => [X(d.t), Y((def.kind === "stack" ? base[j] : 0) + pfVal(d, s.k), i)]);
    const zero = mirror ? mid : h;
    c.beginPath(); path(P);
    if (def.kind === "stack") { const B = pts.map((d, j) => [X(d.t), Y(base[j], 0)]).reverse(); c.lineTo(B[0][0], B[0][1]); for (let j = 1; j < B.length; j++) c.lineTo(B[j][0], B[j][1]); c.closePath(); c.globalAlpha = s.a; c.fillStyle = s.c; c.fill(); c.globalAlpha = 1; }
    else {
      c.lineTo(P[P.length - 1][0], zero); c.lineTo(P[0][0], zero); c.closePath();
      const g = c.createLinearGradient(0, zero, 0, i === 1 && mirror ? h : top); g.addColorStop(0, pfA(s.c, .02)); g.addColorStop(1, pfA(s.c, .42)); c.fillStyle = g; c.fill();
    }
    c.beginPath(); path(P); c.strokeStyle = s.c; c.lineWidth = def.kind === "stack" && i === 1 ? 1.25 : 2; c.lineJoin = "round"; c.lineCap = "round"; c.stroke();
    ends.push([P[P.length - 1], s.c]);
    if (def.kind === "stack") base = base.map((b, j) => b + pfVal(pts[j], s.k));
  });
  // tečka „teď“ s jemnou září
  if (PF.hover == null) ends.forEach(([[x, y], col]) => { c.beginPath(); c.arc(x, y, 6, 0, 7); c.fillStyle = pfA(col, .2); c.fill(); c.beginPath(); c.arc(x, y, 3.2, 0, 7); c.fillStyle = col; c.fill(); });
  // společný kurzor: čára ve všech grafech, bublina jen v grafu pod myší
  const tip = cv.parentElement.querySelector(".ch-tip");
  if (PF.hover == null) { if (tip) tip.hidden = true; return; }
  const near = H.reduce((a, d) => Math.abs(d.t - PF.hover) < Math.abs(a.t - PF.hover) ? d : a, H[0]);
  const hx = Math.round(X(near.t)) + .5;
  c.strokeStyle = MUTED; c.globalAlpha = .7; c.beginPath(); c.moveTo(hx, 0); c.lineTo(hx, h); c.stroke(); c.globalAlpha = 1;
  let acc = 0;
  def.s.forEach((s, i) => { const v = (def.kind === "stack" ? acc : 0) + pfVal(near, s.k); acc += pfVal(near, s.k);
    c.beginPath(); c.arc(hx, Y(v, i), 3.5, 0, 7); c.fillStyle = s.c; c.fill(); c.lineWidth = 1.5; c.strokeStyle = PANEL; c.stroke(); });
  if (!tip) return;
  if (PF.hoverId !== def.id) { tip.hidden = true; return; }
  tip.innerHTML = `<b data-noi18n>${new Date(near.t * 1000).toLocaleTimeString(LANG === "en" ? "en-GB" : "cs-CZ")}</b>` + def.s.map(s => `<br><span data-noi18n><i class="ch-dot" style="background:${s.c}"></i>${s.n} ${def.fmt(pfVal(near, s.k))}</span>`).join("");
  tip.hidden = false;
  const tw = tip.offsetWidth, pw = cv.parentElement.clientWidth, left = cv.offsetLeft + hx;
  tip.style.left = Math.max(4, Math.min(pw - tw - 4, left + (hx > w / 2 ? -tw - 10 : 10))) + "px";
  tip.style.top = (cv.offsetTop + 2) + "px";
}
function perfOpen() { try { return localStorage.getItem("mininas-ov-perf") === "1"; } catch { return false; } }
// Přepsat obsah jen při změně (porovnává se původní HTML – překlad do EN mění DOM, ne tenhle řetězec)
function setHtml(el, html) {
  if (el && el._raw !== html) { el._raw = html; el.innerHTML = html; }
}
// Pojistka pro odkazy v obnovovaných částech: když se odkaz mezi stiskem a puštěním myši vymění za nový
// (obnova stránky), prohlížeč klik nevyvolá – přejdeme tedy na jeho adresu sami.
let downLink = null, PDOWN = false, FOCUS_T = 0;
// Uživatel právě kliká (tlačítko myši dole) nebo je ve výběru / poli na stránce (posledních 15 s) → obnovu stránky odložit,
// jinak by překreslení zavřelo rozbalený výběr nebo „spolklo“ klik na tlačítko
function userBusy() {
  const a = document.activeElement;
  return PDOWN || (!!a && a.matches && a.matches("#main select, #main input, #main textarea") && Date.now() - FOCUS_T < 15000);
}
document.addEventListener("focusin", () => { FOCUS_T = Date.now(); }, true);
document.addEventListener("pointerup", () => { PDOWN = false; }, true);
document.addEventListener("pointercancel", () => { PDOWN = false; }, true);
document.addEventListener("pointerdown", e => {
  PDOWN = true;
  const a = e.button === 0 && e.target.closest && e.target.closest("a[href^='#']");
  downLink = a ? { a, href: a.getAttribute("href"), x: e.clientX, y: e.clientY, t: Date.now() } : null;
}, true);
document.addEventListener("pointerup", e => {
  const d = downLink; downLink = null;
  if (!d || d.a.isConnected || Date.now() - d.t > 3000 || Math.abs(e.clientX - d.x) > 8 || Math.abs(e.clientY - d.y) > 8) return;
  const a = document.elementFromPoint(e.clientX, e.clientY)?.closest?.("a[href^='#']");
  if (a && a.getAttribute("href") === d.href) a.click(); else location.hash = d.href;
}, true);
// ---- Ochrana dat: jen složky s problémem zálohy – poslední snapshot a záloha mimo tento pool (nejhorší nahoře)
let PROT_T = 0;
async function protLoad() {
  PROT_T = Date.now();
  let r;
  try { r = await api("/api/protection"); } catch (e) { return; }
  const el = $("#ovProtWrap");
  // jen při problému: záloha selhala / dlouho neproběhla / ještě neproběhla, nebo složka, kterou žádná ze zálohovacích
  // úloh nepokrývá (jen když nějaké zálohy nastavené jsou – bez nich stačí dlaždice Zálohy a věta nahoře)
  const bad = r.items.filter(x => ["fail", "old", "notyet", "somefail"].includes(x.why) || (x.why === "nobackup" && r.jobs > 0));
  if (el) { setHtml(el, protCard(bad));
    $$("[data-noback]", el).forEach(btn => btn.onclick = () => confirmBox(tr("Nezálohovat složku", "Don’t back up the folder"),
      tr(`Složku <b>${esc(DL(btn.dataset.noback))}</b> nebude Přehled hlásit jako nezálohovanou (i její podsložky). Hodí se pro složky, které jsou samy zálohou jiného stroje, nebo pro data, která jde snadno získat znovu. Vrátit to jde v <b>Zálohování</b>.`,
        `The Overview will no longer report <b>${esc(DL(btn.dataset.noback))}</b> (and its subfolders) as not backed up. Useful for folders that are themselves a backup of another machine, or for data that is easy to get again. You can undo it in <b>Backup</b>.`),
      tr("Nezálohovat", "Don’t back up"), () => api("/api/protection/ignore", { method: "POST", body: { name: btn.dataset.noback, ignore: true } }))); }
}
function protCard(items) {
  if (!items.length) return "";
  const en = LANG === "en", tr = (cs, x) => en ? x : cs;
  const ag = t => { const s = Math.max(0, srvNow() - t);
    return s < 90 ? tr("právě teď", "just now") : s < 3600 ? tr(`před ${Math.round(s / 60)} min`, `${Math.round(s / 60)} min ago`)
      : s < 86400 ? tr(`před ${Math.round(s / 3600)} h`, `${Math.round(s / 3600)} h ago`) : tr(`před ${Math.round(s / 86400)} d`, `${Math.round(s / 86400)} d ago`); };
  const ICON = { ok: "✓", info: "i", warn: "!", bad: "✕" };
  const rows = items.map(x => {
    const snap = x.snap ? tr("snapshot ", "snapshot ") + ag(x.snap) + (x.auto ? "" : tr(" · automatické vypnuté", " · automatic off"))
      : x.auto ? tr("automatické zapnuté, zatím žádný", "automatic on, none yet") : tr("bez snapshotů", "no snapshots");
    const bnames = x.backups.map(b => `„${esc(b.name)}“`).join(", ");
    const bk = { nobackup: tr("nespadá pod žádnou zálohu", "not covered by any backup"),
      fail: tr(`záloha ${bnames} naposledy selhala`, `backup ${bnames} failed last time`),
      notyet: tr(`záloha ${bnames} ještě neproběhla`, `backup ${bnames} has not run yet`),
      old: tr(`záloha ${bnames} ${ag(x.last_ok)} – dlouho nic`, `backup ${bnames} ${ag(x.last_ok)} – nothing since`),
      somefail: tr(`záloha ${ag(x.last_ok)}, ale některá úloha selhala`, `backed up ${ag(x.last_ok)}, but one job failed`) }[x.why]
      || (x.last_ok ? tr(`záloha ${bnames} ${ag(x.last_ok)}`, `backup ${bnames} ${ag(x.last_ok)}`) : "");
    const act = x.why === "nobackup" ? `<a class="btn sm" href="#backup">${tr("Nastavit zálohu", "Set up backup")}</a><button class="btn sm ghost" data-noback="${esc(x.name)}" title="${tr("Složku záměrně nezálohuješ (např. je sama zálohou jiného stroje) – Přehled ji přestane hlásit. Vrátit jde v Zálohování (Znovu upozorňovat).", "You do not back up this folder on purpose (e.g. it is itself a backup of another machine) – the Overview stops reporting it. Undo in Backup.")}">${tr("Nezálohovat", "Don’t back up")}</button>`
      : x.why === "nosnap" ? `<a class="btn sm" href="#snapshots">${tr("Zapnout snapshoty", "Turn on snapshots")}</a>`
      : ["fail", "somefail", "old", "notyet"].includes(x.why) ? `<a class="btn sm" href="#backup">${tr("Zálohování", "Backup")}</a>` : "";
    return `<div class="prot-row ${x.level}"><span class="prot-ic ${x.level}">${ICON[x.level]}</span>
      <b class="prot-n">${esc(DL(x.name))}${x.locked ? " 🔒" : ""}</b>
      <span class="prot-s">${snap}</span><span class="prot-b">${bk}</span><span class="prot-a">${act}</span></div>`;
  }).join("");
  return `<h3 class="ov-sec">${tr("Zálohy – pozor", "Backups – attention")} <a class="ov-sec-link" href="#backup">${tr("Zálohování →", "Backup →")}</a></h3>
    <div class="card prot-card" data-noi18n>${rows}
      </div>`;
}
// „před 3 h“ / „před 2 dny“
function ago(t) {
  const s = Math.max(0, srvNow() - t);
  return s < 90 ? "právě teď" : s < 3600 ? `před ${Math.round(s / 60)} min` : s < 86400 ? `před ${Math.round(s / 3600)} h` : `před ${Math.round(s / 86400)} d`;
}


// Šuplíky v jedné řadě: všechny stejně vysoké (podle nejvyššího) a řady ve skupinách vedle sebe se stejnou horní
// hranou (záhlaví poolu je vyšší než u „Mimo pool“ a SYSTEM) → šuplíky i jejich spodní hrany jsou v jedné lince.
function alignBays() {
  const bays = $$(".bay-groups .bay"), rows = $$(".bay-groups .bays");
  if (!bays.length) return;
  bays.forEach(b => b.style.minHeight = "");
  rows.forEach(r => r.style.paddingTop = "");
  const h = Math.max(...bays.map(b => b.offsetHeight));
  bays.forEach(b => b.style.minHeight = h + "px");
  // jen řady, jejichž skupiny leží na stejném řádku (při zalomení na úzké obrazovce se nic neposouvá)
  const lines = {};
  rows.forEach(r => { const g = r.closest(".bgroup"); const k = Math.round(g.getBoundingClientRect().top); (lines[k] = lines[k] || []).push(r); });
  Object.values(lines).forEach(rs => {
    if (rs.length < 2) return;
    const btop = r => r.querySelector(".bay") ? r.querySelector(".bay").getBoundingClientRect().top : r.getBoundingClientRect().top;
    const top = Math.max(...rs.map(btop));
    rs.forEach(r => { const d = top - btop(r); if (d > 0.5) r.style.paddingTop = d + "px"; });   // padding, ne margin – margin by se slil s okrajem nadpisu
  });
}
window.addEventListener("resize", () => { if (page === "storage") alignBays(); });
// tlačítko SMART na šuplíku: barva podle stavu (OK / pozor / chyba), u disku bez SMART (USB flash…) zmizí
const smartCls = m => !m ? "" : m.supported === false ? "none" : m.verdict === "bad" ? "bad" : m.verdict === "warn" ? "warn" : m.supported ? "ok" : "";
const bayBtn = path => `<button class="bay-smart ${smartCls(SMART[path])}" data-bsmart="${esc(path)}" title="Zdraví disku (SMART) – podrobnosti">SMART</button>`;
// teplota na kartě disku (ze SMART; virtuální / spící disk = nic)
const bayTemp = m => m && m.temp != null ? `<span class="bk">${tr("Teplota", "Temp.")}</span><span class="${tempCls(m.temp, m.type)}">${m.temp} °C</span>` : "";
// opotřebení jako v panelu Node-RED: SSD/NVMe = opotřebení hlášené diskem, HDD = provoz vůči orientační životnosti
// třídy disku (HDD opotřebení nehlásí). Vadné sektory barví lištu bez ohledu na procenta.
const fmtHours = h => LANG === "en" ? `${h.toLocaleString("en-US")} h (${Math.round(h / 24).toLocaleString("en-US")} days)`
  : `${h.toLocaleString(LANG === "en" ? "en-US" : "cs-CZ")} h (${Math.round(h / 24).toLocaleString(LANG === "en" ? "en-US" : "cs-CZ")} dní)`;
function wearOf(m) {
  if (!m || !m.supported) return null;
  const en = LANG === "en", ssd = m.wear != null, pct = ssd ? m.wear : m.rotational ? m.life : null;
  if (pct == null) return null;
  const nbad = (m.pending || 0) + (m.uncorrectable || 0), nre = m.reallocated || 0;
  const cls = nbad || pct >= 90 ? "bad" : nre || pct >= 75 ? "warn" : "ok";
  const lh = (m.life_hours || 0).toLocaleString(en ? "en-US" : "cs-CZ");
  return { pct, cls, short: ssd ? (en ? `wear ${pct} %` : `opotřebení ${pct} %`) : (en ? `usage ${pct} %` : `provoz ${pct} %`),
    label: ssd ? (en ? `wear ${pct} %` : `opotřebení ${pct} %`) : (en ? `usage ${pct} % of ${lh} h` : `provoz ${pct} % z ${lh} h`),
    sect: nbad + nre ? (en ? `⚠ bad sectors ${nbad + nre}` : `⚠ vadné sektory ${nbad + nre}`) : "",
    hint: ssd ? "" : (en ? "estimate by disk class – " : "odhad podle třídy disku – ") + m.class };
}
const wearBar = (pct, cls) => `<div class="wbar ${cls}"><span style="width:${Math.max(2, Math.min(100, pct))}%"></span></div>`;
// řádek pod stavem SMART v tabulce disků: „opotřebení 3 % · 8 724 h (364 dní)“ + lišta
function wearLine(m) {
  const w = wearOf(m);
  if (!w) return "";
  return `<div class="wear" data-noi18n title="${esc(w.hint)}"><div class="wear-l">${w.label}${m.hours != null ? ` <i>· ${fmtHours(m.hours)}</i>` : ""}${w.sect ? ` <b class="t-hot">· ${w.sect}</b>` : ""}</div>${wearBar(w.pct, w.cls)}</div>`;
}
// krátká verze na šuplík
function bayWear(m) {
  const w = wearOf(m);
  if (!w) return "";
  const ssd = m.wear != null;
  return `<span class="bw-row" data-noi18n title="${esc(w.label + (m.hours != null ? " · " + fmtHours(m.hours) : "") + (w.sect ? " · " + w.sect : ""))}"><span class="bk">${ssd ? tr("Opotřebení", "Wear") : tr("Provoz", "Usage")}</span><span>${w.sect ? `<span class="t-hot">⚠</span> ` : ""}${w.pct} %</span></span>${wearBar(w.pct, w.cls)}`;
}
// štítek „Kontrola dat: před 3 d“ pod diskami poolu – varování, když kontrola dlouho neproběhla
function scrubTag(st) {
  if (st.scan_kind) return `<div class="scrub-tag info">${st.scan_kind === "resilver" ? "Dopočítávání dat" : "Kontrola dat"}: běží ${String(st.scan_pct ?? 0).replace(".", LANG === "en" ? "." : ",")} %</div>`;
  if (!st.scan_done_ts) return `<div class="scrub-tag warn">Kontrola dat: zatím neproběhla</div>`;
  const days = (srvNow() - st.scan_done_ts) / 86400;
  if (st.scan_done_kind === "resilver") return `<div class="scrub-tag">Dopočítání dat: ${ago(st.scan_done_ts)}</div>`;
  return `<div class="scrub-tag ${days > 45 ? "warn" : ""}" title="Kontrola dat (scrub) projde všechna data a opraví poškozené z parity">Kontrola dat: ${ago(st.scan_done_ts)}</div>`;
}
// tabulka disků: otevřená, když si ji uživatel otevřel, nebo když nějaký disk čeká na akci (import / vymazání)
function diskDetailsOpen(disks) {
  if (disks.some(d => !d.system && !d.pool && !d.free)) return true;
  try { return localStorage.getItem("archa.diskDetails") === "1"; } catch { return false; }
}

// „1 složka / 3 složky / 5 složek“
const czN = (n, one, few, many) => `${n} ${n === 1 ? one : n >= 2 && n <= 4 ? few : many}`;
// využitelná kapacita (bez parity) – z datasetu poolu, jinak surová z zpool list
const cap = p => { const total = p.usable || p.size, used = p.usable ? p.usable_used : p.alloc;
  return { total, used, pct: total ? Math.round(used / total * 100) : 0 }; };
const layoutBadge = p => p.layout ? `<span class="badge info" title="${esc(p.layout.raid)}">${esc(p.layout.label)}</span>`
  + (p.layout.tolerance === 0 ? ` <span class="badge warn" title="Výpadek disku = ztráta dat. Ochranu dá zrcadlo nebo RAIDZ.">bez ochrany</span>` : "") : "";
function layoutBox(p) {
  const l = p.layout; if (!l) return "";
  const tol = l.tolerance;
  return `<div class="layout-box"><div class="layout-main"><div class="layout-name">${esc(l.label)}</div><div class="muted">${esc(l.raid)}</div></div>
    <dl class="kv"><dt>Disků v poolu</dt><dd>${l.disks}${l.groups > 1 ? ` (${l.groups} skupiny)` : ""}</dd>
    <dt>Náhradní disky</dt><dd>${l.spares || "žádné"}</dd>
    <dt>Zabezpečení</dt><dd><span class="badge ${tol >= 2 ? "ok" : tol === 1 ? "info" : "bad"}">${esc(l.text)}</span></dd>
    <dt>Surová / využitelná kapacita</dt><dd>${bytes(p.size)} / ${bytes(cap(p).total)}</dd></dl></div>`;
}
const HELP_STORAGE = `<details class="card block help"><summary><h2 style="display:inline">Co znamenají údaje o discích</h2></summary>
  <div class="help-grid">
  <div><h3>Šuplíky (pozice)</h3><p>Obrázek předního panelu NASu. <b>Rámeček</b>: zelený = disk v poolu OK, <b>červený = jakákoli chyba</b> (odpojený, degradovaný, vadný, chyby čtení/zápisu/součtu), <b>žlutý = volný disk</b> mimo pool, šedý = systém; při práci disku se rámeček rozzáří. Rámečky ukazují, které disky patří k sobě: barevný rámeček = pool, uvnitř skupiny (RAIDZ, zrcadlo, náhradní). <b>Zelená LED</b> = disk OK (při práci bliká), <b>oranžová</b> = odpojený/degradovaný, <b>červená</b> = vadný nebo chybí, <b>modrá</b> = volný disk mimo pool (rezerva na výměnu), <b>šedá</b> = starý ZFS disk k uvolnění.</p></div>
  <div><h3>Zařízení <code>/dev/sdb</code></h3><p>Jméno, které disku přidělil Linux podle pořadí připojení. <b>Může se po restartu nebo přepojení změnit</b> – disk proto nepoznávej podle něj.</p></div>
  <div><h3>Sériové číslo</h3><p>Pevná identita disku – stejné jako na štítku disku. Podle něj najdeš ve skříni ten správný disk při výměně. Do sloupce <b>Pozice ve skříni</b> si můžeš napsat, kde disk je (např. „horní šachta vlevo“) – ukáže se v šuplíku i v upozorněních při poruše. Tady <code>MININAS-D1…D5</code> = virtuální disky v Proxmoxu; u skutečného PC např. <code>S5Y1NX0T123456</code>.</p></div>
  <div><h3>Model</h3><p><code>QEMU HARDDISK</code> = virtuální disk (NAS běží jako VM). Na skutečném PC tu bude výrobce a typ, např. <code>Samsung SSD 870 EVO 500GB</code> nebo <code>WDC WD40EFPX</code>.</p></div>
  <div><h3>Použití</h3><p><b>systém</b> = disk s Debianem a programem (do poolu nepatří), <b>pool tank</b> = disk ukládá data poolu, <b>volný</b> = připravený pro nový pool nebo výměnu vadného disku, <b>starý ZFS disk</b> = disk vyřazený z poolu (např. po výměně), má ještě štítek ZFS – tlačítkem „Vymazat a uvolnit“ se z něj stane volný.</p></div>
  <div><h3>raidz1-0</h3><p>Skupina disků, mezi které ZFS rozkládá data i paritu. RAIDZ1 = jeden disk kapacity padne na paritu, proto je využitelné místo menší než součet disků.</p></div>
  <div><h3>Stav</h3><p><b>OK</b> (ONLINE) – vše funguje. <b>Odpojený</b> (OFFLINE) – ručně vyřazen. <b>Degradovaný</b> – pool jede, ale bez rezervy, další výpadek = ztráta dat. <b>Vadný / Nedostupný</b> – disk selhal nebo chybí, vyměnit.</p></div>
  <div><h3>Chyby čtení / zápisu / kontrolního součtu</h3><p>Počítadla chyb, správně <b>0</b>. Čtení/zápis = disk nevrátil nebo neuložil data (kabel, řadič, vadný disk). Kontrolní součet = disk vrátil <b>poškozená data</b> – ZFS to poznal a opravil z parity. Opakované chyby = disk připravit k výměně. „Vymazat chyby“ jen vynuluje počítadla.</p></div>
  <div><h3>Poslední kontrola</h3><p>Výsledek posledního scrubu (projde a ověří všechna data) nebo resilveru (dopočítání dat na nový disk). Debian spouští scrub sám každou 2. neděli v měsíci.</p></div>
  <div><h3>Pool s jedním diskem → zrcadlo</h3><p>Začal jsi s jedním diskem? Připoj druhý disk (aspoň stejně velký) a u poolu dej <b>Rozšířit pool… → Přidat zrcadlo (ochrana)</b>. NAS na něj zkopíruje všechna data a pool pak přežije výpadek jednoho disku. Místo nepřibude – data jsou dvakrát. Stejně jde přidat třetí kopii do zrcadla.</p></div>
  <div><h3>Pool s jedním diskem → RAIDZ</h3><p>Pool z jednoho disku na RAIDZ převést nejde. Postup: z nových disků vytvoř <b>nový pool RAIDZ</b>, vytvoř na něm složky a sdílení, z počítače do nich <b>zkopíruj data</b>, starý pool smaž a uvolněný disk přidej přes <b>Rozšířit… → Přidat disk do RAIDZ</b>. Nepřidávej k jednomu disku novou skupinu disků – pool by dál stál na nechráněném disku a jeho výpadek by znamenal ztrátu všeho.</p></div>
  <div><h3>SMART</h3><p>Vlastní diagnostika disku. <b>OK</b> = v pořádku, <b>POZOR</b> = přemapované sektory, chyby kabelu, vysoká teplota nebo opotřebené SSD – sleduj, <b>CHYBA</b> = nečitelné sektory, neúspěšný test nebo disk sám hlásí selhání – zálohuj a vyměň. Krátký test běží každou středu, dlouhý první sobotu v měsíci; problémy hlásí zvoneček. Klikni na stav pro podrobnosti.</p></div>
  </div></details>`;

const HELP_STORAGE_EN = `<details class="card block help" data-noi18n><summary><h2 style="display:inline">What the disk details mean</h2></summary>
  <div class="help-grid">
  <div><h3>Bays</h3><p>A picture of the NAS front panel. <b>Frame</b>: green = disk in a pool OK, <b>red = any error</b> (offline, degraded, faulted, read/write/checksum errors), <b>yellow = free disk</b> outside a pool, grey = system; it glows while the disk is working. Frames show which disks belong together: a coloured frame = pool, inside it the groups (RAIDZ, mirror, spares). <b>Green LED</b> = disk OK, <b>orange</b> = offline/degraded, <b>red</b> = faulted or missing, <b>blue</b> = free disk outside a pool (spare for replacement), <b>grey</b> = old ZFS disk to release.</p></div>
  <div><h3>Device <code>/dev/sdb</code></h3><p>The name Linux gave the disk in connection order. <b>It can change after a reboot or re-plugging</b> – do not identify the disk by it.</p></div>
  <div><h3>Serial number</h3><p>The permanent identity of the disk – the same as on its label. Use it to find the right disk in the case when replacing. In the <b>Location in case</b> column you can note where the disk sits (e.g. "top bay left") – it shows in the bay and in failure alerts. Here <code>MININAS-D1…D5</code> = virtual disks in Proxmox; on a real PC e.g. <code>S5Y1NX0T123456</code>.</p></div>
  <div><h3>Model</h3><p><code>QEMU HARDDISK</code> = virtual disk (the NAS runs as a VM). On a real PC you will see vendor and type, e.g. <code>Samsung SSD 870 EVO 500GB</code> or <code>WDC WD40EFPX</code>.</p></div>
  <div><h3>Usage</h3><p><b>system</b> = disk with Debian and the app (not part of a pool), <b>pool</b> = disk stores pool data, <b>free</b> = ready for a new pool or to replace a failed disk, <b>old ZFS disk</b> = disk removed from a pool (e.g. after replacement) that still has a ZFS label – “Wipe &amp; release” makes it free.</p></div>
  <div><h3>raidz1-0</h3><p>A group of disks across which ZFS spreads data and parity. RAIDZ1 = one disk worth of capacity goes to parity, so usable space is smaller than the sum of the disks.</p></div>
  <div><h3>State</h3><p><b>OK</b> (ONLINE) – everything works. <b>Offline</b> – taken out manually. <b>Degraded</b> – the pool runs but without redundancy, another failure = data loss. <b>Faulted / Unavailable</b> – the disk failed or is missing, replace it.</p></div>
  <div><h3>Read / write / checksum errors</h3><p>Error counters, normally <b>0</b>. Read/write = the disk did not return or store data (cable, controller, failing disk). Checksum = the disk returned <b>corrupted data</b> – ZFS detected and repaired it from parity. Repeated errors = prepare the disk for replacement. “Clear errors” only resets the counters.</p></div>
  <div><h3>Last scrub</h3><p>Result of the last scrub (reads and verifies all data) or resilver (rebuilding data onto a new disk). Debian runs a scrub automatically on the 2nd Sunday of each month.</p></div>
  <div><h3>Single-disk pool → mirror</h3><p>Started with one disk? Connect a second disk (at least the same size) and choose <b>Expand pool… → Add a mirror (protection)</b>. The NAS copies all data to it and the pool then survives the failure of one disk. No space is added – the data is stored twice. A third copy can be added to a mirror the same way.</p></div>
  <div><h3>Single-disk pool → RAIDZ</h3><p>A single-disk pool cannot be turned into RAIDZ. Steps: create a <b>new RAIDZ pool</b> from the new disks, create folders and shares on it, <b>copy the data</b> into them from your computer, delete the old pool and add the freed disk via <b>Expand… → Add a disk to RAIDZ</b>. Do not add a new group of disks next to the single disk – the pool would still depend on an unprotected disk and losing it would mean losing everything.</p></div>
  <div><h3>SMART</h3><p>The disk's own diagnostics. <b>OK</b> = healthy, <b>WARNING</b> = reallocated sectors, cable errors, high temperature or worn SSD – keep an eye on it, <b>ERROR</b> = unreadable sectors, failed test or the disk reports failure – back up and replace. A short test runs every Wednesday, a long one on the first Saturday of the month; problems show up in the bell. Click the status for details.</p></div>
  </div></details>`;
const HELP_SNAPS_EN = `<details class="card block help" data-noi18n><summary><h2 style="display:inline">What snapshots and the details mean</h2></summary>
  <div class="help-grid">
  <div><h3>What is a snapshot</h3><p>A “photo” of a folder at one moment. It is created in a split second and uses <b>no space</b> at first. It starts using space once you change or delete files – the snapshot keeps their old version. Protects against deletion, overwriting and ransomware, <b>not</b> against fire / losing the whole NAS (use a backup elsewhere for that).</p></div>
  <div><h3>Snapshot now</h3><p>Pick a folder and create a <b>manual</b> snapshot – e.g. before a big clean-up. Manual snapshots are never deleted automatically.</p></div>
  <div><h3>Automatic snapshots</h3><p>Settings are checked every hour. <b>Hourly – keep 24</b> = a snapshot every hour, the last 24 are kept (one day back). <b>Daily – keep 14</b> = one per day, 14 are kept (two weeks). Older ones are deleted automatically. 0 = off.</p></div>
  <div><h3>Type</h3><p><b>manual</b> – you created it with the button; <b>hourly / daily</b> – created automatically by the schedule.</p></div>
  <div><h3>Snapshot (name)</h3><p>Type + date and time of creation, e.g. <code>denni_2026-10-28_15-37-50</code>. The full name is <code>folder@name</code>.</p></div>
  <div><h3>Size</h3><p>How much space deleting <b>only this</b> snapshot would free = data that is no longer in the current folder or in another snapshot. 0 B = nothing has changed since.</p></div>
  <div><h3>Browse / restore</h3><p>Opens the folder as it was at the moment of the snapshot. For a file or subfolder press <b>Restore</b> – it goes back to its original place; if something is already there, it is saved as a copy “(restored …)”. Nothing else changes.</p></div>
  <div><h3>Roll back folder</h3><p>Returns the <b>whole folder</b> to the state of the snapshot (rollback). All later changes <b>and newer snapshots are deleted</b>. Use it when many files went wrong at once (e.g. ransomware).</p></div>
  <div><h3>Delete</h3><p>Deletes only the snapshot (the old version); the current files in the folder stay. Frees the space shown in the Size column.</p></div>
  <div><h3>Windows – Previous versions</h3><p>In a shared folder right-click a file or folder → <b>Properties → Previous versions</b>. You will see the same snapshots and can restore the file directly from Windows.</p></div>
  </div></details>`;


// Hláška ze zpool status: česky z NASu (st.cs), v angličtině původní text ZFS
const zt = (st, k) => LANG === "en" ? (st[k] || "") : ((st.cs || {})[k] ?? st[k] ?? "");
// Barva rámečku šuplíku: zelená = v poolu OK, červená = chyba, žlutá = volný (mimo pool), šedá = systém
const bayStatus = (d, err) => d.system ? "st-sys" : d.pool ? (err ? "st-err" : "st-ok") : "st-free";
// ------------------------------------------------------------ LED aktivity disků
const ledState = st => st === "ONLINE" ? "ok" : st === "AVAIL" ? "free" : st === "OFFLINE" || st === "DEGRADED" || st === "INUSE" ? "warn" : st ? "bad" : "";
// sériové číslo na štítku šuplíku celé: delší než 12 znaků se zalomí na dva řádky po polovině (50026B77 / 83A1F11F)
const serialFit = sn => { sn = String(sn || ""); if (sn.length <= 12) return esc(sn); const k = Math.ceil(sn.length / 2); return `<span>${esc(sn.slice(0, k))}</span><wbr><span>${esc(sn.slice(k))}</span>`; };
function miniBays(disks, compact) {
  // datové disky zleva (Pozice 1…), systémový disk úplně vpravo; compact = hodně disků → malé šuplíky (detail v bublině)
  disks = disks || [];
  const data = disks.filter(d => !d.system), sys = disks.filter(d => d.system);
  let pos = 0;
  const sep = sys.length && data.length ? `<div class="mb-sep" aria-hidden="true"></div>` : "";
  return [...data, ...sys].map((d, k) => (k === data.length ? sep : "") + (() => {
    const i = d.system ? 0 : (d.slot || ++pos);
    const led = d.system ? "ok" : d.pool ? ledState(d.state) : d.free ? "free" : "";
    const where = d.system ? HOST : d.pool ? d.pool : d.free ? (LANG === "en" ? "free" : "volný") : (LANG === "en" ? "old ZFS disk" : "starý ZFS disk");
    if (compact) return `<div class="bay cbay ${bayStatus(d, d.err)}${d.system ? " mbay-sys" : ""}" data-noi18n title="${esc((d.system ? "SYSTEM" : d.pos || (LANG === "en" ? "Bay " : "Pozice ") + i) + " · " + bytes(d.size, 0) + " · " + (d.serial || d.path) + " · " + where)}"><span class="led ${led}"></span><span class="hdd" data-act-dev="${esc(d.path)}"></span>
      <div class="muted bay-lbl">${d.system ? "SYS" : i}</div><div class="slot"></div><div class="plate"><b>${bytes(d.size, 0)}</b></div></div>`;
    // stejný šuplík jako v Úložišti a disky (bez šipek pro přesouvání)
    return `<div class="bay ${bayStatus(d, d.err)}${d.system ? " mbay-sys" : ""}" title="${esc(d.serial)} – ${esc(d.path)}"><span class="led ${led}"></span><span class="hdd" data-act-dev="${esc(d.path)}"></span>
      <div class="muted bay-lbl">${d.system ? `<span data-noi18n>SYSTEM</span>` : d.pos ? `<b data-noi18n>${esc(d.pos)}</b>` : "Pozice " + i}</div><div class="slot"></div>
      <div class="plate"><div class="pl-top"><b>${bytes(d.size, 0)}</b>${typeof bayKind === "function" ? bayKind(d) : ""}</div><span class="muted pl-sn" data-noi18n>${serialFit(d.serial || d.path.replace("/dev/", ""))}</span></div>
      <span class="muted">${d.system ? `<span data-noi18n>${esc(HOST)}</span>` : d.pool ? esc(d.pool) : d.free ? "volný" : "starý ZFS disk"}</span></div>`;
  })()).join("");
}
// Přesouvání šuplíků v Úložišti: myší (drag & drop) nebo šipkami ◀ ▶ (telefon) – jen v rámci jedné skupiny.
// Mění se jen zobrazení (Úložiště i Přehled), na ZFS ani data nemá vliv. Pořadí se pamatuje podle sériového čísla.
function bayReorder(disks) {
  const save = async box => {
    const grp = [...box.querySelectorAll(":scope > [data-bkey]")].map(el => el.dataset.bkey);
    const all = disks.filter(d => !d.system && d.key).map(d => d.key);   // globální pořadí; místa skupiny vyplnit novým pořadím
    const idx = all.map((k, i) => grp.includes(k) ? i : -1).filter(i => i >= 0);
    idx.forEach((i, j) => all[i] = grp[j]);
    try { await api("/api/disk/order", { method: "POST", body: { order: all } }); render(true); }
    catch (e) { toast(e.message, "bad"); render(); }
  };
  let drag = null;
  $$(".bays").forEach(box => {
    box.querySelectorAll(":scope > [data-bkey]").forEach(el => {
      el.addEventListener("dragstart", e => { drag = el; el.classList.add("dragging"); e.dataTransfer.effectAllowed = "move";
        try { e.dataTransfer.setData("text/plain", el.dataset.bkey); } catch { } });
      el.addEventListener("dragend", () => { el.classList.remove("dragging");
        const was = drag; drag = null; if (was && was.dataset.moved) { delete was.dataset.moved; save(box); } });
      el.querySelectorAll("[data-bmv]").forEach(b => {
        b.addEventListener("click", e => {
          e.stopPropagation();
          const sib = +b.dataset.bmv < 0 ? el.previousElementSibling : el.nextElementSibling;
          if (!sib || !sib.dataset.bkey) return;
          +b.dataset.bmv < 0 ? box.insertBefore(el, sib) : box.insertBefore(sib, el);
          save(box);
        });
        b.addEventListener("mousedown", e => e.stopPropagation());
      });
    });
    box.addEventListener("dragover", e => {
      if (!drag || drag.parentElement !== box) return;   // jen v rámci stejné skupiny
      e.preventDefault();
      const over = e.target.closest("[data-bkey]");
      if (!over || over === drag || over.parentElement !== box) return;
      const r = over.getBoundingClientRect(), after = e.clientX > r.left + r.width / 2;
      const ref = after ? over.nextElementSibling : over;
      if (ref === drag || ref === drag.nextElementSibling) return;
      box.insertBefore(drag, ref);
      drag.dataset.moved = "1";
    });
    box.addEventListener("drop", e => { if (drag && drag.parentElement === box) e.preventDefault(); });
  });
}
let actTimer = null, lastAct = {};
function applyAct() {               // i po překreslení stránky hned obnovit stav LED
  $$("[data-act-dev]").forEach(el => {
    const x = lastAct[el.dataset.actDev] || { r: 0, w: 0 }, b = x.r + x.w;
    el._rate = b > 4096 ? b : 0;                    // šum pod 4 kB/s nebliká
    el.closest(".bay, .mbay")?.classList.toggle("busy", b > 4096);
    el.title = b > 4096 ? `${LANG === "en" ? "read" : "čtení"} ${rate(x.r)} · ${LANG === "en" ? "write" : "zápis"} ${rate(x.w)}` : (LANG === "en" ? "disk idle" : "disk v klidu");
  });
}
// LED disku jako na starém PC: v klidu tmavá, při čtení/zápisu nepravidelně problikává – čím víc dat, tím častěji
setInterval(() => {
  if (!["overview", "storage"].includes(page)) return;
  $$(".hdd[data-act-dev]").forEach(el => {
    const r = el._rate || 0;
    if (!r) { if (el.classList.contains("on")) el.classList.remove("on"); el._hold = 0; return; }
    if (el._hold > 0) { el._hold--; return; }
    const p = Math.min(.72, .2 + .11 * Math.log10(r / 4096 + 1));    // pár kB/s ≈ občas, desítky MB/s ≈ hustě, ale pořád bliká
    const on = Math.random() < p;
    el.classList.toggle("on", on);
    el._hold = on ? Math.floor(Math.random() * 3) : Math.floor(Math.random() * 2);
  });
}, 45);
function startActivity() {
  clearInterval(actTimer);
  actTimer = setInterval(async () => {
    if (!["overview", "storage"].includes(page) || $("#app").classList.contains("hidden")) return;   // ne při přihlášení / v průvodci
    try { lastAct = await api("/api/disks/activity"); } catch { return; }
    applyAct();
  }, 1000);
}
startActivity();

