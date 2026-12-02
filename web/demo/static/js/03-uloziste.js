// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Ondrej Holba
"use strict";
// Holbox NAS – web: Úložiště a disky, rozšíření poolu, průvodce vytvořením poolu, Využití místa. Soubory js/01–10 se načítají v pořadí (index.html), sdílejí globální rozsah.
// ------------------------------------------------------------ Úložiště
let IMPORTABLE = [], TEST_TOOLS = false, SPINDOWN = null, TRIM = null;
const bayKind = d => d.kind && d.kind !== "virt" && kindLbl(d.kind) ? `<span class="bkind" data-noi18n>${kindLbl(d.kind)}</span>` : "";   // štítek typu disku uprostřed mřížky šuplíku
const kindLbl = k => ({ hdd: "HDD", ssd: "SSD", nvme: "NVMe", virt: tr("virtuální", "virtual") })[k] || "";
// TRIM pro SSD – karta jen když NAS má SSD / NVMe datový disk (nebo virtuální na zkušebním NASu)
function trimCard() {
  const t = TRIM;
  if (!t || !(t.disks || []).some(d => !d.system && ["ssd", "nvme", "virt"].includes(d.kind))) return "";
  const on = t.mode === "auto";
  const byName = Object.fromEntries((t.disks || []).map(d => [d.name, d]));
  const comp = p => [p.ssd ? `${p.ssd}× SSD` : "", p.hdd ? `${p.hdd}× HDD` : "", p.virt ? `${p.virt}× ${tr("virtuální", "virtual")}` : ""].filter(Boolean).join(" + ");
  const poolRow = p => {
    let st;
    if (!p.trim_ok) st = p.hdd && !p.ssd && !p.virt ? `<span class="badge">${tr("HDD – TRIM není potřeba", "HDD – TRIM not needed")}</span>` : `<span class="badge warn">${tr("žádný disk TRIM nepropouští", "no disk passes TRIM")}</span>`;
    else st = `<span class="badge ${p.autotrim === "on" ? "ok" : ""}">${p.autotrim === "on" ? tr("průběžný TRIM zapnutý", "continuous TRIM on") : tr("průběžný TRIM vypnutý", "continuous TRIM off")}</span>`;
    const part = p.trim_ok && p.trim_ok < p.disks ? ` · ${tr(`TRIM funguje u ${p.trim_ok} z ${p.disks} disků`, `TRIM works on ${p.trim_ok} of ${p.disks} disks`)}` : "";
    const last = p.running ? ` · <b>${tr("úplný TRIM právě běží", "full TRIM running now")}</b>`
      : p.untrimmed && p.last_t ? ` · ${tr(`úplný TRIM zatím neproběhl u ${czN(p.untrimmed, "disku", "disků", "disků")}`, `no full TRIM yet on ${p.untrimmed} ${p.untrimmed === 1 ? "disk" : "disks"}`)}` : p.last_t ? ` · ${tr("poslední úplný TRIM", "last full TRIM")} ${dt(p.last_t)}` : p.trim_ok ? ` · ${tr("úplný TRIM zatím neproběhl", "no full TRIM yet")}` : "";
    return `<div class="spd-row"><b>${esc(PL(p.name))}</b> <span class="muted">${esc(comp(p))}${part}${last}</span><span class="spacer"></span>${st}
      ${p.trim_ok && on && !p.running ? `<button class="btn sm" data-trimrun="${esc(p.name)}">${tr("Spustit TRIM teď", "Run TRIM now")}</button>` : ""}</div>`;
  };
  // USB adaptéry, které TRIM nepropouštějí (stejný typ = stejné USB ID)
  const blocked = {};
  for (const d of t.disks || []) if (d.trim === "usb-blocked") (blocked[d.usb] = blocked[d.usb] || { name: d.usb_name, disks: [] }).disks.push(d);
  const freeDisk = d => { const x = (window.STOR_DISKS || []).find(s => s.path === d.dev); return x && x.free; };
  const usbRows = Object.entries(blocked).map(([id, b]) => {
    const v = (t.usb || {})[id];
    const free = b.disks.filter(freeDisk);
    const inPool = b.disks.length - free.length;
    const res = v && !v.ok ? ` · <span class="badge bad" title="${esc(v.err || "")}">${tr("zkouška neprošla – TRIM zůstává vypnutý", "test failed – TRIM stays off")}</span>` : "";
    return `<div class="spd-row" style="flex-wrap:wrap"><b>${esc(b.name || tr("USB adaptér", "USB adapter"))}</b> <span class="muted">${esc(id)} · ${tr(`disků: ${b.disks.length}`, `disks: ${b.disks.length}`)}</span>${res}<span class="spacer"></span>
      <span class="badge warn">${tr("adaptér TRIM nepropouští", "the adapter does not pass TRIM")}</span>
      ${free.map(d => `<button class="btn sm" data-trimusb="${esc(d.dev)}">${tr(`Vyzkoušet na ${d.name}…`, `Test on ${d.name}…`)}</button>`).join("")}
      ${!free.length ? `<div class="muted" style="flex-basis:100%;font-size:12px">${tr(`Vyzkoušet to jde jen na prázdném SSD disku v adaptéru stejného typu – disky v poolu (${inPool}) se nezkouší, aby data zůstala v bezpečí.`, `It can only be tested on an empty SSD in an adapter of the same type – disks in a pool (${inPool}) are not tested, to keep the data safe.`)}</div>` : ""}</div>`;
  }).join("");
  const okUsb = Object.entries(t.usb || {}).filter(([, v]) => v.ok).map(([id, v]) => `<div class="spd-row"><b>${esc(v.product || id)}</b> <span class="muted">${esc(id)} · ${tr("ověřeno", "verified")} ${dt(v.t)}</span><span class="spacer"></span><span class="badge ok">${tr("TRIM přes adaptér zapnutý", "TRIM via adapter on")}</span></div>`).join("");
  const pools = (t.pools || []).filter(p => p.disks);
  return `<div class="card block" data-noi18n><div class="card-head"><h2>✂️ ${tr("TRIM pro SSD", "TRIM for SSDs")}</h2><span class="badge ${on ? "ok" : ""}">${on ? tr("ZAPNUTO", "ON") : tr("VYPNUTO", "OFF")}</span></div>
    <p class="muted" style="margin-top:0">${tr("SSD disk potřebuje vědět, které místo je volné (TRIM) – jinak se mu časem zpomaluje zápis a víc se opotřebovává. Holbox zapne průběžný TRIM u poolů se SSD a jednou za měsíc spustí úplný TRIM. Mechanických disků (HDD) se to netýká.",
      "An SSD needs to know which space is free (TRIM) – otherwise writes slow down over time and it wears more. Holbox turns on continuous TRIM for pools with SSDs and runs a full TRIM once a month. Mechanical disks (HDD) are not affected.")}</p>
    <div class="row" style="gap:12px;flex-wrap:wrap;align-items:flex-end"><label style="max-width:260px">${tr("TRIM u SSD disků", "TRIM on SSDs")}<select id="trimMode"><option value="auto" ${on ? "selected" : ""}>${tr("automaticky (doporučeno)", "automatic (recommended)")}</option><option value="off" ${on ? "" : "selected"}>${tr("vypnuto", "off")}</option></select></label></div>
    ${pools.length ? `<div class="spd-list">${pools.map(poolRow).join("")}</div>` : ""}
    ${usbRows || okUsb ? `<h3 style="margin:14px 0 0;font-size:14px">${tr("USB adaptéry", "USB adapters")}</h3><div class="spd-list">${usbRows}${okUsb}</div>` : ""}</div>`;
}
// uspávání pevných disků – karta jen když NAS má mechanický (HDD) datový disk
function spindownCard() {
  const sp = SPINDOWN;
  if (!sp || !(sp.disks || []).length) return "";
  const lbl = LANG === "en" ? { 0: "never", 10: "after 10 minutes", 30: "after 30 minutes", 60: "after 60 minutes" } : { 0: "nikdy", 10: "po 10 minutách", 30: "po 30 minutách", 60: "po 60 minutách" };
  return `<div class="card block"><div class="card-head"><h2>💤 Uspávání pevných disků</h2><span class="badge ${sp.minutes ? "ok" : ""}">${sp.minutes ? "ZAPNUTO" : "VYPNUTO"}</span></div>
    <p class="muted" style="margin-top:0">Mechanické disky (HDD) se po nečinnosti zastaví – NAS je tišší, úspornější a disky se méně zahřívají. První přístup po uspání trvá 10–15 s, než se disk roztočí. Disků SSD se to netýká.</p>
    <div class="row" style="gap:12px;flex-wrap:wrap;align-items:flex-end"><label style="max-width:260px">Uspat disk po nečinnosti<select id="spdMin">${[0, 10, 30, 60].map(m => `<option value="${m}" ${m === sp.minutes ? "selected" : ""} data-noi18n>${lbl[m]}</option>`).join("")}</select></label></div>
    <div class="spd-list">${sp.disks.map(d => `<div class="spd-row"><b data-noi18n>${esc(d.dev.replace("/dev/", ""))}</b> <span class="muted" data-noi18n>${esc(d.model)} · ${esc(d.serial)}${d.size ? " · " + bytes(d.size) : ""}${d.rpm > 1 ? ` · ${d.rpm} ${LANG === "en" ? "rpm" : "ot./min"}` : ""}</span>
      <span class="spacer"></span>${d.ok ? `<span class="badge ok">nastaveno</span>` : `<span class="badge warn" title="${esc(d.err || "")}">disk uspávání nepodporuje (např. USB převodník)</span>`}</div>`).join("")}</div></div>`;
}   // simulace poruchy jen na zkušebním NASu (/etc/mininas/test-tools)
const PDET_OPEN = new Set();                         // pooly, u kterých si uživatel otevřel Podrobnosti (přežije obnovu stránky à 2 s)
pages.storage = async quiet => {
  const s = await api("/api/storage");
  TEST_TOOLS = !!s.test_tools; window.STOR_DISKS = s.disks;
  if (!quiet) IMPORTABLE = s.disks.some(d => !d.pool && !d.system && d.fstypes.includes("zfs_member")) ? await api("/api/pool/importable").catch(unlessStale([])) : [];
  if (!quiet) SPINDOWN = await api("/api/spindown").catch(unlessStale(null));
  if (!quiet) TRIM = await api("/api/trim").catch(unlessStale(null));
  if (TRIM) { const k = Object.fromEntries((TRIM.disks || []).filter(x => x.serial).map(x => [x.serial, x.kind])); s.disks.forEach(d => { if (k[d.serial]) d.kind = k[d.serial]; }); }
  const impOf = path => IMPORTABLE.find(p => p.devices.includes(path));
  setHealth(s.pools);
  if (quiet && $("#modal").classList.contains("hidden") === false) return;
  if (quiet && document.querySelector(".bay.dragging, details.pmenu[open]")) return;   // nepřekreslovat uprostřed přetahování ani s otevřeným menu ⋯
  const free = s.disks.filter(d => d.free);
  const ledOf = st => st === "ONLINE" ? "ok" : st === "AVAIL" ? "free" : st === "INUSE" ? "warn" : st === "OFFLINE" || st === "DEGRADED" ? "warn" : st ? "bad" : "";
  const devState = {}, devErr = {};
  const rows = [];
  let rmMap = {};
  const poolErr = {};                               // pool, ve kterém má některý disk chyby / není ONLINE                                   // které disky jde z poolu odebrat (backend: removable)
  const walk = (pool, n, depth, inSpares) => {
    // zapojený náhradní disk je ve stromu dvakrát: v datové skupině (ONLINE – platí) a ve skupině náhradních (INUSE)
    if (n.dev && !(n.dev in devState)) { devState[n.dev] = n.state;
      devErr[n.dev] = !["ONLINE", "AVAIL", "INUSE"].includes(n.state) || [n.read, n.write, n.cksum].some(v => v && v !== "0");
      if (devErr[n.dev] && !inSpares) poolErr[pool] = true; }
    const isDisk = !!n.dev;
    const disk = isDisk ? s.disks.find(d => d.path === n.dev) : null;
    const dpos = disk ? disk.pos : n.pos;
    const label = isDisk ? `${esc(disk?.serial || n.dev)} <span class="muted">(${esc(n.dev.replace("/dev/", ""))})</span>${dpos ? ` <span class="badge" data-noi18n title="${LANG === "en" ? "Bay position" : "Pozice ve skříni"}">${esc(dpos)}</span>` : ""}` : `<b>${esc(n.name)}</b>`;
    let actions = "";
    if (isDisk && !n.group && !inSpares) {
      actions += n.state === "OFFLINE"
        ? `<button class="btn sm" data-disk="online" data-pool="${esc(pool)}" data-dev="${esc(n.dev)}">Zpět online</button>`
        : !TEST_TOOLS ? "" : `<button class="btn sm" data-disk="offline" data-pool="${esc(pool)}" data-dev="${esc(n.dev)}" title="Simulace poruchy – pool pojede degradovaně">Přepnout offline (simulace poruchy)</button>`;
      actions += `<button class="btn sm" data-disk="replace" data-pool="${esc(pool)}" data-dev="${esc(n.dev)}" data-pos="${esc(dpos || "")}" ${free.length ? "" : "disabled title='Žádný volný disk'"}>Vyměnit…</button>`;
    }
    const rm = isDisk && rmMap[n.dev];
    if (rm) actions += `<button class="btn sm" data-disk="remove" data-pool="${esc(pool)}" data-dev="${esc(n.dev)}" data-kind="${rm.kind}" data-left="${rm.left || ""}">Odebrat…</button>`;
    rows.push(`<tr><td><span class="tree-indent" style="width:${depth * 18}px"></span>${label}</td>
      <td>${n.state ? `<span class="badge ${healthClass(n.state)}">${esc(healthCz(n.state))}</span>` : ""}</td>
      <td class="num">${esc(n.read)}</td><td class="num">${esc(n.write)}</td><td class="num">${esc(n.cksum)}</td>
      <td class="muted">${esc(n.note)}</td><td class="actions">${actions}</td></tr>`);
    n.children.forEach(c => walk(pool, c, depth + 1, inSpares || n.name === "spares"));
  };
  // Podklady pro rámeček poolu: upozornění, průběh kontroly / odebírání / rozšiřování, podrobnosti a tabulka zařízení
  const pd = {};
  s.status.forEach(st => {
    const p = s.pools.find(x => x.name === st.name) || {};
    rows.length = 0;
    rmMap = st.removable || {};
    st.vdevs.forEach(v => walk(st.name, v, 0));
    const l = p.layout, num = v => String(v).replace(".", LANG === "en" ? "." : ",");
    const prog = (title, pct, togo, note) => `<div class="scanprog"><div class="row"><b>${title}</b><span class="spacer"></span><span class="muted">${num(pct)} %${togo ? " · zbývá " + esc(togo) : ""}</span></div>${pctBar(Math.max(pct, 1), "info")}${note ? `<p class="muted" style="font-size:12.5px;margin:6px 0 0">${note}</p>` : ""}</div>`;
    const errs = !!poolErr[st.name];
    pd[st.name] = {
      prob: st.state !== "ONLINE" || !!st.status || errs || (st.errors && !/^No known data errors/.test(st.errors)),
      scrubbing: /in progress/.test(st.scan),
      notice: st.status ? `<div class="notice" data-noi18n>${esc(zt(st, "status"))}${st.action ? `<br><span class="muted">${esc(zt(st, "action"))}</span>` : ""}</div>` : "",
      progress: (st.scan_pct != null ? prog(st.scan_kind === "resilver" ? "Dopočítávání dat (resilver)" : "Kontrola dat (scrub)", st.scan_pct, st.scan_togo) : "")
        + (st.remove_running ? prog("Odebírání disku – data se stěhují na ostatní disky", st.remove_pct, "", "Pool normálně funguje. Po dokončení bude disk volný (v Úložišti jako „starý ZFS disk“ – Vymazat a uvolnit).") : "")
        + (st.expand_running ? prog("Rozšiřování poolu o nový disk", st.expand_pct, st.expand_togo, "Pool normálně funguje. Nové místo se objeví po dokončení; další disk jde přidat potom.") : ""),
      details: `<dl class="kv pkv">${l ? `<dt>Rozložení</dt><dd>${esc(l.label)} <span class="muted">(${esc(l.raid)})</span></dd>
          <dt>Disků v poolu</dt><dd data-noi18n>${l.disks}${l.groups > 1 ? (LANG === "en" ? ` (${l.groups} groups)` : ` (${l.groups} skupiny)`) : ""} · ${LANG === "en" ? "spares" : "náhradní"}: ${l.spares || (LANG === "en" ? "none" : "žádné")}</dd>
          <dt>Kapacita</dt><dd data-noi18n>${bytes(p.size)} ${LANG === "en" ? "raw" : "surová"} · ${bytes(cap(p).total)} ${LANG === "en" ? "usable" : "využitelná"}</dd>` : ""}
        <dt>Poslední kontrola</dt><dd>${st.scan ? `<span data-noi18n>${esc(zt(st, "scan"))}</span>` : "zatím neproběhla"}</dd>
        <dt>Automatická kontrola</dt><dd>${s.scrub_monthly ? "každou 2. neděli v měsíci (v noci)" : "vypnutá – spouštěj ručně"}</dd>
        <dt>Chyby dat</dt><dd data-noi18n>${esc(zt(st, "errors"))}</dd></dl>
      <div class="table-wrap"><table><thead><tr><th>Zařízení</th><th>Stav</th><th class="num" title="Chyby čtení – disk nevrátil data">Chyby čtení</th><th class="num" title="Chyby zápisu – disk data neuložil">Chyby zápisu</th><th class="num" title="Disk vrátil poškozená data, ZFS je opravil z parity">Chyby kontr. součtu</th><th></th><th></th></tr></thead>
      <tbody>${rows.join("")}</tbody></table></div>` };
  });

  // Šuplíky seskupené: systém | pool → skupiny disků (raidz/mirror/náhradní) | volné
  const pos = d => d.slot || s.disks.indexOf(d) + 1;
  const ord = d => s.disks.indexOf(d);                   // backend vrací disky v uloženém pořadí šuplíků
  const LOCK = !!s.disk_lock;                            // zámek šuplíků: nejde přesouvat ani měnit popis pozice
  const bay = (d, extra = "") => {
    const st = devState[d.path], ph = (s.pools.find(p => p.name === d.pool) || {}).health;
    const led = d.system ? "ok" : d.pool ? (["SUSPENDED", "FAULTED", "UNAVAIL"].includes(ph) ? "bad" : ledOf(st)) : d.free ? "free" : "";   // pozastavený pool: disk „ONLINE“, ale nepracuje
    const mv = !d.system && d.key && !LOCK;              // pořadí jde měnit (disk bez sériového čísla i by-id ne; ne se zámkem)
    return `<div class="bay ${extra} ${bayStatus(d, devErr[d.path])}${mv ? " movable" : ""}${d.virtual ? "" : " clickable"}" ${mv ? `draggable="true" data-bkey="${esc(d.key)}"` : ""} ${d.virtual ? "" : `data-bayopen="${esc(d.path)}"`} title="${esc(d.model)} ${esc(d.serial)} – ${esc(d.path)}${d.virtual ? "" : (LANG === "en" ? " – click for disk health (SMART)" : " – klikni pro zdraví disku (SMART)")}"><span class="led ${led}"></span><span class="hdd" data-act-dev="${esc(d.path)}"></span>
      ${mv ? `<button class="bay-mv l" data-bmv="-1" title="Posunout doleva">◀</button><button class="bay-mv r" data-bmv="1" title="Posunout doprava">▶</button>` : ""}
      <div class="muted bay-lbl">${d.system ? `<span data-noi18n>SYSTEM</span>` : d.pos ? `<b data-noi18n>${esc(d.pos)}</b>` : "Pozice " + pos(d)}</div><div class="slot">${bayKind(d)}</div>
      <b>${bytes(d.size, 0)}</b><span class="muted">${esc(d.serial || d.path.replace("/dev/", ""))}</span>
      <span class="btemp" data-btemp="${esc(d.path)}" title="Teplota disku">${bayTemp(SMART[d.path])}</span>
      <span class="bwear" data-bwear="${esc(d.path)}">${bayWear(SMART[d.path])}</span>
      <span class="muted">${d.system ? `<span data-noi18n>${esc(HOST)}</span>` : d.pool ? (st === "AVAIL" ? "připraven" : st && st !== "ONLINE" ? `<b class="t-warn">${healthCz(st)}</b>` : "") : d.free ? "volný – rezerva" : impOf(d.path) ? "k importu" : "starý ZFS disk"}</span>
      ${d.pool && devErr[d.path] && !["AVAIL", "INUSE"].includes(st) ? `<button class="btn sm primary bay-rep" data-disk="replace" data-pool="${esc(d.pool)}" data-dev="${esc(d.path)}" data-pos="${esc(d.pos || "")}" data-name="${esc([d.pos, d.serial].filter(Boolean).join(" · "))}">Vyměnit…</button>` : ""}
      ${d.virtual ? "" : bayBtn(d.path)}</div>`;
  };
  const ORDER = s.disk_order || [];
  const oIdx = (key, fb) => { const i = key ? ORDER.indexOf(key) : -1; return i >= 0 ? i : 1000 + fb; };
  const goneBay = (n, pool) => { const bad = n.state === "FAULTED";
    return `<div class="bay gone" title="${esc(n.dev)}"><span class="led bad"></span><span class="hdd"></span>
      <div class="muted bay-lbl">${n.pos ? `<b data-noi18n>${esc(n.pos)}</b>` : "Chybí disk"}</div><div class="slot"></div>
      <b class="t-bad">${bad ? "VADNÝ" : "CHYBÍ"}</b><span class="muted" data-noi18n>${esc(n.serial || "")}</span>
      <span class="muted">${bad ? "vyměň za nový" : "odpojený"}</span>
      <button class="btn sm primary bay-rep" data-disk="replace" data-pool="${esc(pool)}" data-dev="${esc(n.dev)}" data-pos="${esc(n.pos || "")}" data-name="${esc([n.pos, n.serial].filter(Boolean).join(" · "))}">Vyměnit…</button></div>`; };
  const POOLC = ["#3b82f6", "#a855f7", "#22c55e", "#f59e0b", "#ec4899", "#06b6d4"];
  const groupName = n => { const k = n.replace(/-\d+$/, "");
    return { raidz1: "RAIDZ1", raidz2: "RAIDZ2", raidz3: "RAIDZ3", mirror: "Mirror", spares: "Spare", logs: "Log (SLOG)", cache: "Cache (L2ARC)", special: "Special" }[k] || n; };
  const tolOf = v => { const k = v.name.replace(/-\d+$/, ""), n = v.children.length;
    return { raidz1: 1, raidz2: 2, raidz3: 3, mirror: n - 1 }[k]; };
  const used = new Set();
  const poolBoxes = s.status.map((st, pi) => {
    const p = s.pools.find(x => x.name === st.name) || {};
    const groups = [], singles = [];
    st.vdevs.forEach(v => {
      if (v.dev) { singles.push(v); return; }
      groups.push(v);
    });
    // zapojený náhradní disk / probíhající výměna: disky jsou ve vnořené skupině (spare-N, replacing-N) – patří do své skupiny;
    // náhradní disk, který zrovna zaskakuje, zůstává vidět mezi náhradními (ne dvakrát)
    const spareDevs = new Set(st.vdevs.filter(v => v.name === "spares").flatMap(v => v.children.map(c => c.dev).filter(Boolean)));
    // listy stromu; při probíhající výměně (replacing-N) se starý chybějící disk už nekreslí – jeho místo má nový
    const leafN = n => n.dev ? [n] : (n.children || []).flatMap(leafN).filter(x => !(/^replacing-/.test(n.name) && x.gone));
    const ghosts = [];                                    // chybějící / vadné disky poolu → upozornění nahoře v rámečku
    const itemsOf = nodes => nodes.map(nd => { const d = s.disks.find(x => x.path === nd.dev);
      return d ? { d, o: oIdx(d.key, ord(d)) } : nd.gone ? { g: nd, o: oIdx(nd.key, 999) } : null; }).filter(Boolean).sort((a, b) => a.o - b.o);
    const bayOf = it => it.d ? (used.add(it.d.path), bay(it.d)) : (ghosts.push(it.g), goneBay(it.g, st.name));
    const gHtml = groups.map(v => {
      const nodes = v.name === "spares" ? v.children.filter(c => c.dev) : v.children.flatMap(leafN).filter(x => !spareDevs.has(x.dev));
      const kids = itemsOf(nodes);
      const tol = tolOf(v), spare = v.name === "spares";
      return `<div class="vgroup ${spare ? "spare" : ""}"><div class="vg-title"><b>${esc(groupName(v.name))}</b>
        <span class="muted">${spare ? "zapojí se při poruše" : tol != null ? `${kids.length} disky · přežije výpadek ${tol}` : esc(v.name)}</span>
        ${v.state && !spare ? `<span class="badge ${healthClass(v.state)}">${healthCz(v.state)}</span>` : ""}</div>
        <div class="bays">${kids.map(bayOf).join("")}</div></div>`;
    }).join("");
    const sHtml = singles.length ? `<div class="vgroup"><div class="vg-title"><b>Stripe</b><span class="muted">bez ochrany – výpadek disku = ztráta dat</span></div>
      <div class="bays">${itemsOf(singles).map(bayOf).join("")}</div></div>` : "";
    const D = pd[st.name] || {}, n = esc(st.name);
    return `<div class="bgroup pbox${D.prob ? " prob" : ""}" style="--pc:${POOLC[pi % POOLC.length]}">
      <div class="bg-title"><span class="pc-dot"></span><b>${esc(PL(st.name))}</b><button class="btn sm ghost pren" data-label="${n}" title="Přejmenovat">✎</button>
        ${layoutBadge(p)}<span class="badge ${healthClass(st.state)}">${healthCz(st.state)}</span><span class="spacer"></span>
        <span class="pacts"><button class="btn sm" data-pact="scrub" data-pool="${n}" title="Kontrola dat (scrub) projde všechna data a opraví poškozená">${D.scrubbing ? "Zastavit kontrolu" : "Kontrola dat"}</button>
        <button class="btn sm" data-pact="expand" data-pool="${n}" ${free.length ? "" : "disabled title='Žádný volný disk'"}>Rozšířit…</button>
        <details class="pmenu"><summary class="btn sm ghost" title="Další akce">⋯</summary><div class="pmenu-list">
          <button class="btn sm" data-pact="grow" data-pool="${n}" data-noi18n title="${tr("Kolik místa přibude po výměně disků za větší a v jakém pořadí je měnit", "How much space you gain by replacing disks with larger ones and in what order")}">${tr("Zvětšit výměnou disků…", "Grow by replacing disks…")}</button>
          <button class="btn sm" data-pact="clear" data-pool="${n}" title="Vynulovat počítadla chyb">Vymazat chyby</button>
          <button class="btn sm" data-pact="export" data-pool="${n}" title="Bezpečně odpojit – např. přenos disků do jiného NASu nebo odpojení USB disku">Odpojit pool</button>
          <button class="btn sm danger" data-pact="destroy" data-pool="${n}">Smazat pool</button></div></details></span></div>
      ${ghosts.length ? `<div class="notice bad pdisk">${ghosts.map(g => `⚠ ${g.state === "FAULTED" ? "Vadný disk" : "Chybí disk"} <b data-noi18n>${esc([g.pos, g.serial].filter(Boolean).join(" · ") || g.dev)}</b>`).join("<br>")}<br><span class="muted">Zapoj nový disk (stejně velký nebo větší) a v šuplíku chybějícího disku klikni na <b>Vyměnit…</b> – měň vždy jen jeden disk najednou.</span></div>` : ""}
      ${D.notice || ""}
      ${p.expandsize > 0 ? `<div class="notice info" data-noi18n>${tr(`Disky mají <b>${bytes(p.expandsize)}</b> místa, které pool zatím nevyužívá (po výměně za větší disky).`, `The disks have <b>${bytes(p.expandsize)}</b> of space the pool does not use yet (after replacing them with larger ones).`)} <button class="btn sm primary" data-pact="growuse" data-pool="${n}">${tr("Využít teď", "Use it now")}</button></div>` : ""}
      <div class="bg-cap">${pctBar(cap(p).pct)}<span class="muted">${bytes(cap(p).used)} z ${bytes(cap(p).total)} využitelných (${cap(p).pct} %)</span></div>
      ${D.progress || ""}
      <div class="vgroups">${gHtml}${sHtml}</div>
      <div class="pfoot">${scrubTag(st)}<details class="pdet" data-pool="${n}" ${D.prob || PDET_OPEN.has(st.name) ? "open" : ""}><summary>Podrobnosti</summary>${D.details || ""}</details></div></div>`;
  }).join("");
  // disky poolu, který jde importovat (starý pool / disky z jiného NASu) → vlastní čárkovaný rámeček s tlačítky
  const impBoxes = IMPORTABLE.map(ip => {
    const ds = s.disks.filter(d => !d.system && !d.pool && !used.has(d.path) && ip.devices.includes(d.path));
    if (!ds.length) return "";
    ds.forEach(d => used.add(d.path));
    return `<div class="bgroup free imp"><div class="bg-title"><b>Nalezený pool <span data-noi18n>${esc(ip.name)}</span></b><span class="badge info">k importu</span><span class="spacer"></span>
        <span class="pacts"><button class="btn sm primary" data-imp-open>Importovat…</button><button class="btn sm danger" data-imp-wipe="${esc(ip.name)}">Vymazat disky…</button></span></div>
      <div class="bg-sub muted">pool z dřívějška nebo z jiného NASu – importem se připojí i s daty, vymazáním budou disky volné</div>
      <div class="bays">${ds.map(d => bay(d)).join("")}</div></div>`;
  }).join("");
  const sys = s.disks.filter(d => d.system), rest = s.disks.filter(d => !d.system && !used.has(d.path));
  const bays = `<div class="bay-groups">
      ${poolBoxes}${impBoxes}
      <div class="bg-right">${rest.length ? `<div class="bgroup free"><div class="bg-title"><b>Mimo pool</b></div><div class="bg-sub muted">pro nový pool nebo výměnu</div><div class="bays">${rest.map(d => bay(d)).join("")}</div></div>` : ""}
    ${sys.length ? `<div class="bgroup sys"><div class="bg-title"><b data-noi18n>SYSTEM</b></div><div class="bays">${sys.map(d => bay(d)).join("")}</div></div>` : ""}</div>
  </div>`;

  main().innerHTML = `
    <div class="row"><div><h1>Úložiště a disky</h1><p class="sub">ZFS pooly, stav disků, kontrola dat${TEST_TOOLS ? " a simulace poruchy" : ""}</p></div><span class="spacer"></span>
      <button class="btn" id="impPool" title="Připojit pool z disků přenesených z jiného NASu nebo po přeinstalaci">Importovat pool</button>
      <button class="btn primary" id="newPool" ${free.length ? "" : "disabled title='Žádné volné disky'"}>+ Vytvořit pool</button></div>
    <div class="card"><div class="card-head"><h2>Disky v NASu</h2><div class="row" style="gap:10px;align-items:center"><span class="muted" data-noi18n>${tr(czN(s.disks.length, "disk", "disky", "disků"), `${s.disks.length} ${s.disks.length === 1 ? "disk" : "disks"}`)} · ${tr(czN(free.length, "volný", "volné", "volných"), `${free.length} free`)}</span>
        <button class="btn sm lockbtn ${LOCK ? "locked" : "unlocked"}" id="diskLock" data-noi18n title="${LOCK ? tr("Pozice disků jsou zamčené – klikni pro odemčení", "Disk positions are locked – click to unlock") : tr("Pozice disků jdou měnit – klikni pro zamčení", "Disk positions can be changed – click to lock")}">${ic(LOCK ? "lock" : "unlock")}${LOCK ? tr("Zamčeno", "Locked") : tr("Odemčeno", "Unlocked")}</button></div></div>
      ${bays}
      ${vmwareNotice(s.disks)}
      <p class="muted bay-hint" data-noi18n>${LOCK ? tr("Pozice disků jsou zamčené – pro přesun disků nebo úpravu popisu pozice klikni na zámek", "Disk positions are locked – click the lock to move disks or edit their location")
        : tr("Pořadí šuplíků: přetáhni disk myší nebo použij šipky ◀ ▶ – mění se jen zobrazení, ne data. Až budeš hotový, zamkni zámek.", "Bay order: drag a disk with the mouse or use the ◀ ▶ arrows – only the display changes, not the data. Lock it when you are done.")}</p>
      <details class="disk-details" ${diskDetailsOpen(s.disks) ? "open" : ""}><summary>Podrobnosti o discích <span class="muted">(${s.disks.length})</span></summary>
      <div class="table-wrap block"><table><thead><tr><th>Zařízení</th><th>Sériové číslo</th><th title="Kde disk ve skříni fyzicky je – ukáže se i v upozorněních">Pozice ve skříni</th><th>Model</th><th title="Typ disku podle SMART: HDD = mechanický (otáčky), SSD, NVMe">Typ</th><th class="num">Velikost</th><th>SMART</th><th>Použití</th></tr></thead><tbody>
      ${s.disks.map(d => `<tr><td>${esc(d.path)}</td><td>${esc(d.serial)}</td>
        <td>${d.pos ? `<span data-noi18n>${esc(d.pos)}</span> ` : `<span class="muted">nezadáno</span> `}${LOCK ? "" : `<button class="btn sm ghost" data-dpos="${esc(d.path)}" title="Zadat pozici ve skříni">✎</button>`}</td><td class="muted">${esc(d.model)}</td><td><span class="badge ${d.kind === "hdd" ? "" : "info"}" data-noi18n>${esc(kindLbl(d.kind) || (d.ssd ? "SSD" : "HDD"))}</span></td><td class="num">${bytes(d.size)}</td>
        <td data-smart="${esc(d.path)}">${smartBadge(SMART[d.path])}</td>
        <td>${d.system ? `<span class="badge">systém</span>` : d.pool ? `<span class="badge info">${esc(PL(d.pool))}</span>` : d.free ? `<span class="badge ok">volný</span>`
          : impOf(d.path) ? `<span class="badge info" title="Disk patří k poolu, který jde importovat">pool ${esc(impOf(d.path).name)} – k importu</span> <button class="btn sm" data-imp-open>Importovat…</button> <button class="btn sm danger" data-wipe="${esc(d.path)}">Vymazat</button>`
          : d.fstypes.every(f => f === "zfs_member") ? `<span class="badge warn" title="Disk má štítek ZFS ze starého poolu (např. po výměně)">starý ZFS disk</span> <button class="btn sm" data-wipe="${esc(d.path)}">Vymazat a uvolnit</button>`
          : `<span class="badge warn" title="Na disku jsou oddíly s daty (např. z Windows nebo jiného systému)">${esc(d.fstypes.join(", "))}</span> <button class="btn sm danger" data-wipe-any="${esc(d.path)}">Vymazat…</button>`}</td></tr>`).join("")}
      </tbody></table></div></details></div>
    ${spindownCard()}
    ${trimCard()}
    ${s.status.length ? "" : `<div class="card block empty">Žádný ZFS pool. Vytvoř ho z volných disků tlačítkem nahoře.</div>`}
    ${LANG === "en" ? HELP_STORAGE_EN : HELP_STORAGE}`;
  applyAct();
  bayReorder(s.disks);
  requestAnimationFrame(alignBays);                 // až po překladu textů (EN) – jinak měří české popisky
  if (!quiet) loadSmart();
  $$("[data-smart]").forEach(td => td.onclick = () => smartDialog(td.dataset.smart, s.disks.find(d => d.path === td.dataset.smart)));
  $$("[data-bsmart]").forEach(el => el.onclick = e => { e.stopPropagation(); smartDialog(el.dataset.bsmart, s.disks.find(d => d.path === el.dataset.bsmart)); });
  $$("[data-bayopen]").forEach(el => el.onclick = e => { if (e.target.closest("button")) return; smartDialog(el.dataset.bayopen, s.disks.find(d => d.path === el.dataset.bayopen)); });
  $$("details.pdet").forEach(dt => dt.ontoggle = () => { dt.open ? PDET_OPEN.add(dt.dataset.pool) : PDET_OPEN.delete(dt.dataset.pool); });
  $$("details.pmenu").forEach(m => m.ontoggle = () => { if (m.open) $$("details.pmenu[open]").forEach(o => o !== m && (o.open = false)); });
  const dd = $(".disk-details");
  if (dd) dd.ontoggle = () => { try { localStorage.setItem("archa.diskDetails", dd.open ? "1" : "0"); } catch {} };

  $("#newPool")?.addEventListener("click", () => poolDialog(free));
  $("#impPool").onclick = () => importDialog();
  $("#diskLock").onclick = async () => {
    try { await api("/api/disk/lock", { method: "POST", body: { lock: !LOCK } });
      toast(LOCK ? tr("Odemčeno – disky jde přesouvat", "Unlocked – disks can be moved") : tr("Zamčeno – pozice disků jsou chráněné", "Locked – disk positions are protected")); render(true); }
    catch (x) { toast(x.message, true); }
  };
  $("#spdMin")?.addEventListener("change", async e => {
    try { SPINDOWN = await api("/api/spindown", { method: "POST", body: { minutes: +e.target.value } }); SPINDOWN = await api("/api/spindown");
      toast(+e.target.value ? "Uspávání disků zapnuto" : "Uspávání disků vypnuto"); render(); }
    catch (x) { toast(x.message, true); }
  });
  $("#trimMode")?.addEventListener("change", async e => {
    try { TRIM = await api("/api/trim", { method: "POST", body: { mode: e.target.value } });
      toast(e.target.value === "auto" ? tr("TRIM u SSD zapnutý", "TRIM on SSDs enabled") : tr("TRIM u SSD vypnutý", "TRIM on SSDs disabled")); render(); }
    catch (x) { toast(x.message, true); }
  });
  $$("[data-trimrun]").forEach(b => b.onclick = async () => {
    b.disabled = true;
    try { await api("/api/trim/run", { method: "POST", body: { pool: b.dataset.trimrun } }); TRIM = await api("/api/trim");
      toast(tr("Úplný TRIM spuštěn – běží na pozadí", "Full TRIM started – runs in the background")); render(); }
    catch (x) { toast(x.message, true); b.disabled = false; }
  });
  $$("[data-trimusb]").forEach(b => b.onclick = () => {
    const dev = b.dataset.trimusb;
    confirmBox(tr("Vyzkoušet TRIM přes USB adaptér", "Test TRIM via USB adapter"),
      tr(`Na prázdný disk <b data-noi18n>${esc(dev)}</b> se zapíšou 3 MiB zkušebních dat, prostřední část se smaže TRIMem a zkontroluje se, že okolní data zůstala beze změny. Pak se disk zase vynuluje. Když zkouška projde, Holbox zapne TRIM všem diskům v adaptérech tohoto typu (i v poolech). Když ne, TRIM zůstane vypnutý.`,
         `3 MiB of test data are written to the empty disk <b data-noi18n>${esc(dev)}</b>, the middle part is erased with TRIM and Holbox checks the surrounding data stayed unchanged. The disk is then zeroed again. If the test passes, Holbox turns on TRIM for all disks in adapters of this type (including pools). If not, TRIM stays off.`),
      tr("Vyzkoušet", "Test"), async () => {
        const r = await api("/api/trim/usbtest", { method: "POST", body: { dev } });
        TRIM = await api("/api/trim");
        if (r.ok) toast(tr("Adaptér TRIM propouští správně – zapnuto", "The adapter passes TRIM correctly – enabled"));
        else toast(tr("Zkouška neprošla: ", "Test failed: ") + tr(r.error || ""), true);
      });
  });
  $$("[data-imp-open]").forEach(b => b.onclick = () => importDialog());
  $$("[data-label]").forEach(b => b.onclick = () => {
    const n = b.dataset.label;
    const box = modal(`<h2>Přejmenovat pool</h2><p class="muted">Mění se jen zobrazovaný název. Technický název ZFS <code>${esc(n)}</code> a cesty ke složkám zůstanou.</p>
      <label>Název<input id="lName" value="${esc(PL(n))}" maxlength="40"></label><div class="err" id="lErr"></div>
      <div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="lOk">Uložit</button></div>`);
    box.querySelector("[data-x]").onclick = closeModal;
    $("#lOk").onclick = async () => {
      try { await api(`/api/pool/${n}/label`, { method: "POST", body: { label: $("#lName").value } }); closeModal(); toast("Přejmenováno"); render(); }
      catch (e) { $("#lErr").textContent = e.message; }
    };
  });
  $$("[data-dpos]").forEach(b => b.onclick = () => {
    const d = s.disks.find(x => x.path === b.dataset.dpos);
    const box = modal(`<h2>Pozice disku ve skříni</h2><p class="muted">Disk <b data-noi18n>${esc(d.serial || d.path)}</b> (${esc(d.path)}, ${bytes(d.size)}). Napiš, kde ho ve skříni najdeš – při poruše se pozice ukáže ve zvonečku i na Telegramu. Pamatuje se podle sériového čísla, takže platí i po přepojení kabelů.</p>
      <label>Pozice<input id="pName" value="${esc(d.pos || "")}" maxlength="40" placeholder="např. horní šachta vlevo"></label><div class="err" id="pErr"></div>
      <div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="pOk">Uložit</button></div>`);
    box.querySelector("[data-x]").onclick = closeModal;
    $("#pName").focus();
    $("#pOk").onclick = async () => {
      try { await api("/api/disk/position", { method: "POST", body: { dev: d.path, pos: $("#pName").value } }); closeModal(); toast("Uloženo"); render(); }
      catch (e) { $("#pErr").textContent = e.message; }
    };
  });
  $$("[data-imp-wipe]").forEach(b => b.onclick = () => { const ip = IMPORTABLE.find(p => p.name === b.dataset.impWipe), devs = ip.devices.filter(x => s.disks.some(d => d.path === x && !d.pool && !d.system));
    confirmBox("Vymazat disky poolu " + ip.name, `Smaže pool <b>${esc(ip.name)}</b> ze všech jeho disků (${devs.length}). <b>Data na nich budou ztracena</b>, disky pak budou volné pro nový pool nebo jako náhrada.`, "Vymazat disky",
      async v => { for (const dev of devs) await api("/api/disk/wipe", { method: "POST", body: { dev, confirm: v } }); }, ip.name); });
  $$("[data-wipe]").forEach(b => b.onclick = () => { const ip = impOf(b.dataset.wipe);
    ip ? confirmBox("Vymazat disk " + b.dataset.wipe, `Disk patří k poolu <b>${esc(ip.name)}</b>, který jde <b>importovat i s daty</b>. Smazáním o data z tohoto disku přijdeš (a pool může přestat jít importovat). Opravdu?`, "Vymazat",
        v => api("/api/disk/wipe", { method: "POST", body: { dev: b.dataset.wipe, confirm: v } }), ip.name)
      : confirmBox("Vymazat disk " + b.dataset.wipe,
    "Smaže z disku starý ZFS štítek (data ze starého poolu). Disk pak bude <b>volný</b> pro nový pool nebo jako náhrada.", "Vymazat",
    () => api("/api/disk/wipe", { method: "POST", body: { dev: b.dataset.wipe } })); });
  $$("[data-wipe-any]").forEach(b => b.onclick = () => { const dev = b.dataset.wipeAny, d = s.disks.find(x => x.path === dev);
    confirmBox("Vymazat disk " + dev, `Na disku jsou oddíly (<b>${esc(d.fstypes.join(", "))}</b>) – např. z Windows nebo jiného systému. Smazáním <b>přijdeš o všechna data</b> na tomto disku (${esc(d.model || "")} ${esc(d.serial || "")}, ${bytes(d.size)}). Disk pak bude volný pro nový pool.`, "Vymazat",
      v => api("/api/disk/wipe", { method: "POST", body: { dev, confirm: v } }), dev.replace("/dev/", "")); });
  $$("[data-pact]").forEach(b => b.onclick = () => {
    const pool = b.dataset.pool, a = b.dataset.pact;
    if (a === "scrub") act(() => api(`/api/pool/${pool}/scrub`, { method: "POST", body: { stop: /Zastavit|Stop/.test(b.textContent) } }), "Hotovo");
    if (a === "clear") act(() => api(`/api/pool/${pool}/clear`, { method: "POST", body: {} }), "Počítadla chyb vynulována");
    if (a === "grow") growDialog(s.status.find(x => x.name === pool), s.pools.find(x => x.name === pool) || {});
    if (a === "growuse") act(() => api(`/api/pool/${pool}/grow`, { method: "POST", body: {} }), tr("Pool využívá celou velikost disků", "The pool now uses the full disk size"));
    if (a === "expand") expandDialog(s.status.find(x => x.name === pool), s.pools.find(x => x.name === pool) || {}, free);
    if (a === "export") confirmBox("Odpojit pool " + PL(pool) + " (" + pool + ")", "Pool se bezpečně odpojí – <b>data na discích zůstanou</b>. Sdílené složky na něm přestanou fungovat. Disky pak můžeš vyjmout a pool importovat v jiném NASu (nebo zase tady tlačítkem Importovat pool).", "Odpojit pool",
      v => api(`/api/pool/${pool}/export`, { method: "POST", body: { confirm: v } }), pool);
    if (a === "destroy") confirmBox("Smazat " + PL(pool) + " (" + pool + ")", "Smaže pool i <b>všechna data</b> v něm, včetně snapshotů a sdílení. Nejde vrátit.", "Smazat pool",
      v => api(`/api/pool/${pool}/destroy`, { method: "POST", body: { confirm: v } }), pool);
  });
  $$("[data-disk]").forEach(b => b.onclick = () => {
    const { pool, dev } = b.dataset, a = b.dataset.disk;
    if (a === "offline") confirmBox("Odpojit disk", `Disk <b>${esc(dev)}</b> se odpojí z poolu <b>${esc(pool)}</b> – jako by vypadl. Pool pojede dál degradovaně (bez ochrany proti dalšímu výpadku). Pak ho můžeš připojit zpět nebo vyměnit za volný disk.`, "Odpojit",
      () => api(`/api/pool/${pool}/disk`, { method: "POST", body: { action: "offline", dev } }));
    if (a === "remove") {
      const kind = b.dataset.kind, left = +b.dataset.left || 0;
      const txt = kind === "detach" ? `Disk <b>${esc(dev)}</b> se odpojí ze zrcadla. Data zůstanou na ${left === 1 ? "druhém disku" : "ostatních discích"} zrcadla.`
          + (left === 1 ? ` <b>Zrcadlo tím přijde o ochranu</b> – výpadek zbývajícího disku by znamenal ztrátu dat.` : "")
        : kind === "remove" ? `ZFS <b>přestěhuje data</b> z disku <b>${esc(dev)}</b> na ostatní disky poolu – podle množství dat to může trvat minuty až hodiny, pool mezitím normálně funguje. Pak bude disk volný.`
        : `Disk <b>${esc(dev)}</b> se z poolu odebere (náhradní / pomocný disk – data na něm nejsou).`;
      confirmBox("Odebrat disk z poolu", txt + " Odebraný disk se v Úložišti ukáže jako „starý ZFS disk“ – pro další použití ho vymaž (Vymazat a uvolnit).", "Odebrat",
        () => api(`/api/pool/${pool}/disk`, { method: "POST", body: { action: "remove", dev } }));
    }
    if (a === "online") act(() => api(`/api/pool/${pool}/disk`, { method: "POST", body: { action: "online", dev } }), "Disk zpět online – dorovnávají se data");
    if (a === "replace") replaceDialog(pool, dev, b.dataset.pos, b.dataset.name);
  });
};

// Výměna disku: z šuplíku (chybějící / vadný disk), z tabulky Podrobnosti i z okna disku (smartDialog)
function replaceDialog(pool, dev, pos, name) {
  const all = window.STOR_DISKS || [], free = all.filter(d => d.free);
  const oldSize = (all.find(d => d.path === dev) || {}).size || 0;
  const fits = d => !oldSize || d.size >= oldSize, okDisks = free.filter(fits);
  const what = name || dev.replace(/^\/dev\/(disk\/by-id\/)?/, "").replace(/-part\d+$/, "");
  const box = modal(`<h2>Výměna disku</h2><p>Disk <b data-noi18n>${esc(what)}</b>${oldSize ? ` (${bytes(oldSize)})` : ""} v poolu <b>${esc(PL(pool))}</b> se nahradí novým diskem. ZFS na něj dopočítá data (resilver) a starý disk pak z poolu zmizí.</p>
    ${free.length ? `<label>Nový disk<select id="newDev">${free.map(d => `<option value="${esc(d.path)}" ${fits(d) ? "" : "disabled"} ${d === okDisks[0] ? "selected" : ""}>${esc(d.serial || d.path)} – ${bytes(d.size)}${fits(d) ? "" : " – menší, nejde použít"}</option>`).join("")}</select></label>` : ""}
    ${okDisks.length ? "" : `<div class="notice warn" style="margin-top:10px">${free.length ? `Žádný volný disk není aspoň tak velký jako měněný disk (${bytes(oldSize)}).` : "NAS zatím nevidí žádný volný disk."} Zapoj nový disk (stejně velký nebo větší) a otevři výměnu znovu.</div>`}
    <label class="check" style="margin-top:12px"><input type="checkbox" id="repBay"> Nový disk je ve stejné šachtě jako starý – převzít ${pos ? `pozici <b data-noi18n>${esc(pos)}</b> a ` : ""}místo v pořadí šuplíků</label>
    <p class="muted" style="margin:4px 0 0">Zaškrtni, jen když jsi starý disk vytáhl a nový zasunul na jeho místo. Je-li nový disk jinde, nech nezaškrtnuté – pozici mu nastavíš sám.</p>
    <div class="err" id="repErr"></div><div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="repOk">Vyměnit</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  if (!okDisks.length) $("#repOk").disabled = true;
  if (!all.some(d => d.path === dev) && $("#repBay")) $("#repBay").checked = true;   // starý disk už v NASu není → nový je nejspíš na jeho místě
  $("#repOk").onclick = async () => {
    const btn = $("#repOk"); if (btn.disabled) return;
    btn.disabled = true; $("#repErr").textContent = "";              // jedno kliknutí = jeden pokus
    try { await api(`/api/pool/${pool}/disk`, { method: "POST", body: { action: "replace", dev, new: $("#newDev").value, same_bay: $("#repBay").checked } }); closeModal(); toast("Výměna spuštěna – probíhá resilver"); render(); }
    catch (e) { $("#repErr").textContent = e.message; btn.disabled = false; }
  };
}

// ------------------------------------------------------------ Zvětšení poolu výměnou disků za větší
// Skupina disků (zrcadlo / RAIDZ / samostatný disk) má kapacitu podle nejmenšího disku – větší místo přibude,
// až jsou větší všechny disky skupiny. Průvodce spočítá, kolik místa přibude, a ukáže pořadí výměn.
function growDialog(st, p) {
  if (!st) return;
  const all = window.STOR_DISKS || [];
  const leaves = n => n.dev ? [n] : (n.children || []).flatMap(leaves);
  const busy = /in progress/.test(st.scan || "") && st.scan_kind === "resilver" || st.vdevs.some(v => JSON.stringify(v).includes('"replacing-'));
  const vds = st.vdevs.filter(v => !v.group).map(v => {
    const k = v.dev ? "single" : v.name.replace(/-\d+$/, "");
    const ls = leaves(v).map(n => ({ n, d: all.find(x => x.path === n.dev) }));
    const par = { raidz1: 1, raidz2: 2, raidz3: 3 }[k] || 0;
    return { v, k, ls, data: k === "mirror" || k === "single" ? 1 : ls.length - par, min: Math.min(...ls.map(x => x.d ? x.d.size : Infinity)) };
  }).filter(x => ["single", "mirror", "raidz1", "raidz2", "raidz3"].includes(x.k));
  if (!vds.length) return;
  const gmin = Math.min(...vds.map(x => x.min));
  // velikosti disků, které se běžně prodávají (SSD i HDD, GB)
  const std = [240, 250, 256, 480, 500, 512, 960, 1000, 1920, 2000, 3000, 3840, 4000, 6000, 7680, 8000, 10000, 12000, 14000, 16000,
    18000, 20000, 22000, 24000, 26000, 28000, 30000, 32000].map(x => x * 1e9);
  const poolMax = Math.max(...vds.flatMap(x => x.ls.map(y => y.d ? y.d.size : 0)));
  const freeSizes = all.filter(d => d.free).map(d => d.size);
  // nabídka velikostí: větší disky už v poolu / volné disky / běžné velikosti (vše nad nejmenším diskem poolu, skoro stejné jen jednou)
  const opts = [poolMax, ...freeSizes, ...std].filter(x => x > gmin * 1.02).sort((a, b) => a - b)
    .reduce((a, x) => (a.length && x <= a[a.length - 1] * 1.02 ? a : a.concat([x])), []);
  // výchozí: rozpracovaná výměna (větší disk už v poolu), jinak zhruba dvojnásobek nejmenšího disku
  const near = m => opts.find(x => x >= gmin * m * 0.95);
  const def = poolMax > gmin * 1.02 ? opts.find(x => x >= poolMax * 0.98) : near(2) || opts[opts.length - 1];
  const gName = x => x.k === "single" ? tr("Samostatný disk", "Single disk") : ({ mirror: "Mirror", raidz1: "RAIDZ1", raidz2: "RAIDZ2", raidz3: "RAIDZ3" }[x.k] || x.v.name);
  const dn = d => esc([d.pos, d.serial].filter(Boolean).join(" · ") || d.path);
  // poměr využitelného místa k hrubé kapacitě skupin (rezerva a režie ZFS) – přírůstek se ukazuje jako využitelné místo
  // (když disky už mají nevyužité místo, je využitelná kapacita ještě ze starých disků → typická režie ZFS)
  const usable = cap(p).total, ratio = p.expandsize > 0 ? 0.95 : Math.min(1, usable / Math.max(1, vds.reduce((a, x) => a + x.data * x.min, 0))) || 1;
  const est = T => vds.reduce((a, x) => a + (x.min < T * 0.98 ? x.data * (T - x.min) * ratio : 0), 0);
  const quick = [...new Set([2, 4, 8].map(near).filter(Boolean))];   // rychlé srovnání: cca 2×, 4×, 8× nejmenší disk
  const body = T => {
    let gain = 0, todo = 0;
    const groups = vds.map(x => {
      const need = x.ls.filter(y => !y.d || y.d.size < T * 0.98);
      const g = x.min < T * 0.98 ? x.data * (T - x.min) * ratio : 0;
      gain += g; todo += need.length;
      const rows = [...x.ls].sort((a, b) => (a.d ? a.d.size : 0) - (b.d ? b.d.size : 0)).map(y => {
        const ok = y.d && y.d.size >= T * 0.98;
        return `<tr><td>${y.d ? dn(y.d) : `<span class="t-bad">${tr("chybí", "missing")}</span>`}</td><td class="num">${y.d ? bytes(y.d.size) : "–"}</td>
          <td>${ok ? `<span class="badge ok">${tr("stačí", "big enough")}</span>` : `<button class="btn sm" data-grep="${esc(y.n.dev)}" data-gpos="${esc(y.d ? y.d.pos || "" : "")}" data-gname="${y.d ? dn(y.d) : ""}" ${busy ? "disabled" : ""}>${tr("Vyměnit…", "Replace…")}</button>`}</td></tr>`;
      }).join("");
      return `<div class="grow-grp"><div class="row"><b>${gName(x)}</b><span class="spacer"></span><span class="muted">${g ? tr(`+ ${bytes(g)} po výměně ${czN(need.length, "disku", "disků", "disků")}`, `+ ${bytes(g)} after replacing ${need.length} ${need.length === 1 ? "disk" : "disks"}`) : tr("beze změny", "no change")}</span></div>
        <div class="table-wrap"><table><tbody>${rows}</tbody></table></div></div>`;
    }).join("");
    if (gain && p.expandsize > 0) return `<div class="notice info">${tr(`Po výměně <b>${czN(todo, "disku", "disků", "disků")}</b> za ${bytes(T)} přibude přibližně <b>+ ${bytes(gain)}</b> – k tomu ještě nevyužité místo výše.`,
        `After replacing <b>${todo} ${todo === 1 ? "disk" : "disks"}</b> with ${bytes(T)} ones you gain about <b>+ ${bytes(gain)}</b> – plus the unused space above.`)}</div>${groups}`;
    return `<div class="notice ${gain ? "info" : ""}">${gain ? tr(`Po výměně <b>${czN(todo, "disku", "disků", "disků")}</b> za ${bytes(T)} bude mít pool přibližně <b>${bytes(usable + gain)}</b> využitelného místa (teď ${bytes(usable)}, <b>+ ${bytes(gain)}</b>).`,
        `After replacing <b>${todo} ${todo === 1 ? "disk" : "disks"}</b> with ${bytes(T)} ones the pool will have about <b>${bytes(usable + gain)}</b> of usable space (now ${bytes(usable)}, <b>+ ${bytes(gain)}</b>).`)
      : tr("S disky této velikosti se pool nezvětší – vyber větší.", "Disks of this size will not grow the pool – choose a larger size.")}</div>${groups}`;
  };
  const box = modal(`<h2 data-noi18n>${tr("Zvětšení poolu výměnou disků", "Grow the pool by replacing disks")} – ${esc(PL(st.name))}</h2>
    <p class="muted" data-noi18n>${tr("Každá skupina disků má místo podle svého nejmenšího disku. Větší místo přibude, až budou větší všechny disky skupiny.", "Each disk group has space according to its smallest disk. The extra space appears once every disk of the group is larger.")}</p>
    ${p.expandsize > 0 ? `<div class="notice info" data-noi18n>${tr(`Disky už mají <b>${bytes(p.expandsize)}</b> nevyužitého místa.`, `The disks already have <b>${bytes(p.expandsize)}</b> of unused space.`)} <button class="btn sm primary" id="gUse">${tr("Využít teď", "Use it now")}</button></div>` : ""}
    ${busy ? `<div class="notice" data-noi18n>${tr("Právě probíhá výměna disku – další disk měň, až dopočítávání dat (resilver) doběhne.", "A disk replacement is running – replace the next disk after the resilver finishes.")}</div>` : ""}
    ${quick.length ? `<div class="grow-quick" data-noi18n><span class="muted">${tr("Přibližně po výměně všech disků:", "Roughly after replacing all disks:")}</span>${quick.map(T => `<button class="btn sm" data-gq="${T}"><b>${bytes(T)}</b> → ${bytes(usable + est(T))}</button>`).join("")}</div>` : ""}
    <label data-noi18n>${tr("Nové disky o velikosti", "New disks of size")}<select id="gSize">${opts.map(x => `<option value="${x}" ${x === def ? "selected" : ""}>${bytes(x)}</option>`).join("")}</select></label>
    <p class="muted grow-info" data-noi18n>${tr("Jen pro představu – průvodce ukazuje přibližné místo po výměně. Vyměnit můžeš za jakýkoli disk stejně velký nebo větší, než je ten měněný. Skupina ale využije jen tolik, kolik má její nejmenší disk – proto se vyplatí kupovat stejně velké disky.",
      "For information only – the wizard shows the approximate space after the replacement. You can replace a disk with any disk of the same size or larger. A group only uses as much as its smallest disk, so it pays to buy disks of the same size.")}</p>
    <div id="gBody" data-noi18n>${opts.length ? body(def) : ""}</div>
    <ol class="muted grow-steps" data-noi18n>${tr(`<li>Zapoj nový větší disk (k volnému portu nebo místo starého).</li><li>U disku v seznamu klikni na <b>Vyměnit…</b> a vyber nový disk.</li><li>Počkej, až doběhne dopočítávání dat (resilver) – v Úložišti je vidět průběh.</li><li>Opakuj s dalším diskem. Měň vždy jen jeden disk najednou.</li><li>Po výměně posledního disku skupiny se pool zvětší sám.</li>`,
      `<li>Connect a new larger disk (to a free port or in place of the old one).</li><li>Click <b>Replace…</b> next to a disk in the list and choose the new disk.</li><li>Wait for the resilver to finish – the progress is shown in Storage.</li><li>Repeat with the next disk. Always replace only one disk at a time.</li><li>After the last disk of a group is replaced, the pool grows by itself.</li>`)}</ol>
    <div class="err" id="gErr"></div><div class="modal-actions"><button class="btn" data-x>${tr("Zavřít", "Close")}</button></div>`, true);
  box.querySelector("[data-x]").onclick = closeModal;
  const bind = () => $$("[data-grep]", box).forEach(b => b.onclick = () => { closeModal(); replaceDialog(st.name, b.dataset.grep, b.dataset.gpos, b.dataset.gname); });
  bind();
  if ($("#gSize")) $("#gSize").onchange = () => { $("#gBody").innerHTML = body(+$("#gSize").value); bind(); };
  $$("[data-gq]", box).forEach(b => b.onclick = () => { $("#gSize").value = b.dataset.gq; $("#gSize").onchange(); });
  if ($("#gUse")) $("#gUse").onclick = async () => {
    try { await api(`/api/pool/${st.name}/grow`, { method: "POST", body: {} }); closeModal(); toast(tr("Pool využívá celou velikost disků", "The pool now uses the full disk size")); render(); }
    catch (e) { $("#gErr").textContent = e.message; }
  };
}

// ------------------------------------------------------------ Rozšíření poolu
// Pool z jednoho disku nejde v ZFS převést na RAIDZ – srozumitelný postup přes nový pool
const RAIDZ_GUIDE = () => `<details class="exp-guide" data-noi18n><summary>${LANG === "en"
    ? "<b>Want RAIDZ?</b> A single-disk pool cannot be turned into RAIDZ – here is how"
    : "<b>Chceš RAIDZ?</b> Pool z jednoho disku na RAIDZ převést nejde – postup"}</summary>
  ${LANG === "en" ? `<ol>
    <li>Close this window and create a <b>new pool</b> from the new disks (<b>+ Create pool</b>, layout RAIDZ1 or RAIDZ2).</li>
    <li>On the new pool create folders and shares (<b>Folders</b>, <b>Shared folders</b>).</li>
    <li>From your computer <b>copy the data</b> from the old shared folders to the new ones (e.g. in Explorer or Finder). Snapshots of the old pool are not copied.</li>
    <li>Check everything is there, then <b>delete the old pool</b> (<b>⋯ → Delete pool</b>). Move or uninstall Home Assistant and iSCSI disks from it first.</li>
    <li>Add the freed disk to the new pool: <b>Expand… → Add a disk to RAIDZ</b> (it must be at least as large as the other disks).</li></ol>
    <p class="muted">Keep important data somewhere else too while moving it.</p>` : `<ol>
    <li>Zavři toto okno a z nových disků vytvoř <b>nový pool</b> (<b>+ Vytvořit pool</b>, rozložení RAIDZ1 nebo RAIDZ2).</li>
    <li>Na novém poolu vytvoř složky a sdílení (<b>Složky</b>, <b>Sdílené složky</b>).</li>
    <li>Z počítače <b>zkopíruj data</b> ze starých sdílených složek do nových (třeba v Průzkumníku nebo Finderu). Snapshoty starého poolu se nepřenesou.</li>
    <li>Zkontroluj, že je vše zkopírované, a <b>starý pool smaž</b> (<b>⋯ → Smazat pool</b>). Home Assistanta a iSCSI disky z něj předtím přesuň nebo odinstaluj.</li>
    <li>Uvolněný disk přidej do nového poolu: <b>Rozšířit… → Přidat disk do RAIDZ</b> (musí být aspoň tak velký jako ostatní disky).</li></ol>
    <p class="muted">Během přesunu měj důležitá data ještě i jinde.</p>`}</details>`;
function expandDialog(st, p, free) {
  free = [...free].sort((a, b) => a.size - b.size);   // nejmenší vhodné disky nahoře a předvybrané (nejmíň ladem)
  const top = st.vdevs.filter(v => !v.group), raidz = top.filter(v => /^raidz[123]-\d+$/.test(v.name));
  const sizeOf = dev => (free.find(d => d.path === dev) || {}).size || 0;
  const tolOf = v => v.dev ? 0 : /^raidz/.test(v.name) ? +v.name[5] : /^mirror/.test(v.name) ? v.children.length - 1 : 0;
  const poolTol = top.length ? Math.min(...top.map(tolOf)) : 0, prot = poolTol > 0;
  const single = top.length === 1 && !!top[0].dev, bare = top.some(v => v.dev);   // pool z jednoho disku / s nechráněným diskem
  const allDisks = Object.fromEntries((window.STOR_DISKS || []).map(d => [d.path, d]));
  const minIn = v => Math.min(...v.children.filter(c => c.dev).map(c => (allDisks[c.dev] || {}).size || Infinity));
  const rz = raidz[0], rzMin = rz ? minIn(rz) : 0;
  const rzBlock = !rz ? "pool nemá skupinu RAIDZ" : st.expand_running ? "pool se právě rozšiřuje – další disk přidáš, až to doběhne"
    : !["enabled", "active"].includes(st.raidz_expansion) ? "pool vznikl ve starší verzi ZFS a rozšíření RAIDZ nemá zapnuté"
    : !free.some(d => d.size >= rzMin) ? "žádný volný disk není aspoň tak velký jako disky v poolu" : "";
  // zrcadlo: k samostatnému disku (stripe) nebo jako další kopie do existujícího zrcadla
  const mTargets = top.filter(v => v.dev || /^mirror-\d+$/.test(v.name));
  const mSize = v => v.dev ? ((allDisks[v.dev] || {}).size || 0) : minIn(v);
  const mLabel = v => v.dev ? `disk ${(allDisks[v.dev] || {}).serial || v.dev.replace("/dev/", "")} (${bytes(mSize(v))})` : `zrcadlo z ${v.children.length} disků (${bytes(mSize(v))})`;
  const mBlock = !mTargets.length ? "jen pro pool s jednotlivými disky nebo zrcadlem (ne RAIDZ)"
    : !free.some(d => mTargets.some(v => d.size >= mSize(v))) ? "žádný volný disk není aspoň tak velký jako disk v poolu" : "";
  const modes = [
    { k: "mirror", icon: "🪞", name: "Přidat zrcadlo (ochrana)", desc: "druhá kopie disku – místo nepřibude, výpadek disku data nezničí", off: mBlock },
    { k: "attach", icon: "➕", name: "Přidat disk do RAIDZ", desc: rz ? `${rz.name.replace(/-\d+$/, "").toUpperCase()} z ${rz.children.length} disků → ${rz.children.length + 1} disků, stejná ochrana` : "jen pro pool typu RAIDZ", off: rzBlock },
    { k: "add", icon: "🧩", name: "Přidat skupinu disků", desc: "např. 2 disky jako zrcadlo – místo se sečte", off: "" },
    { k: "spare", icon: "🛟", name: "Přidat náhradní disk", desc: "místo nepřibude, při poruše se zapojí sám", off: prot ? "" : "jen pro pool s ochranou" }];
  // výchozí volba: pool bez ochrany → zrcadlo (nejčastější přání), jinak první dostupná mimo zrcadlo
  let mode = (!prot && !mBlock) ? "mirror" : (modes.find(m => !m.off && m.k !== "mirror") || modes.find(m => !m.off) || { k: "add" }).k;
  const box = modal(`<h2>Rozšířit ${esc(PL(st.name))}</h2>
    <p class="muted">Teď: ${p.layout ? esc(p.layout.label) + " · " : ""}${bytes(cap(p).total)} využitelných. Přidané disky už z poolu <b>nepůjde odebrat</b>.</p>
    ${single ? RAIDZ_GUIDE() : ""}
    <div class="exp-modes">${modes.map(m => `<label class="exp-mode ${m.off ? "off" : ""}" title="${esc(m.off)}"><input type="radio" name="expMode" value="${m.k}" ${m.k === mode ? "checked" : ""} ${m.off ? "disabled" : ""}>
      <span class="exp-icon">${m.icon}</span><span><b>${m.name}</b><small>${m.off ? esc(m.off) : m.desc}</small></span></label>`).join("")}</div>
    <div id="expBody"></div>
    <div class="exp-sum" id="expSum"></div>
    <div class="err" id="expErr"></div>
    <div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="expOk">Rozšířit</button></div>`, true);
  box.querySelector("[data-x]").onclick = closeModal;
  const diskRow = (d, type, checked, dis) => `<label class="check exp-disk ${dis ? "off" : ""}"><input type="${type}" name="expDisk" value="${esc(d.path)}" ${checked ? "checked" : ""} ${dis ? "disabled" : ""}>
    <b data-noi18n>${esc(d.path.replace("/dev/", ""))}</b> <span class="muted" data-noi18n>${esc(d.serial || d.model || "")}</span><span class="spacer"></span><b>${bytes(d.size)}</b>${dis ? ` <span class="badge warn">${dis}</span>` : ""}</label>`;
  const body = () => {
    if (mode === "mirror") {
      const t0 = mTargets.find(v => free.some(d => d.size >= mSize(v))) || mTargets[0];
      $("#expBody").innerHTML = `${mTargets.length > 1 ? `<label style="max-width:420px">Ke kterému disku<select id="expTarget">${mTargets.map(v => `<option value="${esc(v.name)}" ${v === t0 ? "selected" : ""}>${esc(mLabel(v))}</option>`).join("")}</select></label>`
          : `<p class="exp-h">Zrcadlo k: <span data-noi18n>${esc(mLabel(t0))}</span></p>`}
        <p class="exp-h">Nový disk (kopie)</p><div id="expMDisks"></div>
        <p class="muted" style="font-size:12.5px">NAS na nový disk zkopíruje všechna data (dopočítání dat – podle množství minuty až hodiny), pool mezitím normálně funguje. Pak jsou data na každém disku zrcadla a výpadek jednoho nevadí.</p>`;
      const fill = () => { const t = mTargets.find(v => v.name === ($("#expTarget")?.value ?? t0.name)) || t0, need = mSize(t);
        const pick = free.findIndex(d => d.size >= need);
        $("#expMDisks").innerHTML = free.map((d, i) => diskRow(d, "radio", i === pick, d.size < need ? "menší než disk v poolu" : "")).join("");
        $$("input[name=expDisk]", box).forEach(i => i.onchange = sum); sum(); };
      if ($("#expTarget")) $("#expTarget").onchange = fill;
      fill(); return;
    }
    if (mode === "attach") $("#expBody").innerHTML = `<p class="exp-h">Disk, který se přidá</p>${free.map((d, i) => diskRow(d, "radio", i === free.findIndex(x => x.size >= rzMin), d.size < rzMin ? "menší než disky v poolu" : "")).join("")}
      <p class="muted" style="font-size:12.5px">Disky se přidávají po jednom. Zapracování trvá podle množství dat minuty až hodiny, pool mezitím normálně funguje.</p>`;
    else if (mode === "add") $("#expBody").innerHTML = `<p class="exp-h">Disky nové skupiny</p>${free.map((d, i) => diskRow(d, "checkbox", free.length >= 2 && i < 2, "")).join("")}
      <label style="max-width:320px;margin-top:10px">Rozložení skupiny<select id="expLayout"></select></label>`;
    else { const need = Math.max(...top.map(minIn)), pick = Math.max(0, free.findIndex(d => d.size >= need));
      $("#expBody").innerHTML = `<p class="exp-h">Náhradní disk</p>${free.map((d, i) => diskRow(d, "checkbox", i === pick, "")).join("")}`; }
    $$("input[name=expDisk]", box).forEach(i => i.onchange = sum);
    if ($("#expLayout")) $("#expLayout").onchange = sum;
    sum();
  };
  const layouts = n => [["mirror", `Mirror (${n} disky)`, 2, n - 1], ["raidz1", "RAIDZ1", 3, 1], ["raidz2", "RAIDZ2", 4, 2], ["raidz3", "RAIDZ3", 5, 3],
    ...(prot ? [] : [["stripe", "Stripe (bez ochrany)", 1, 0]])].filter(l => n >= l[2]);
  const sum = () => {
    const sel = $$("input[name=expDisk]", box).filter(i => i.checked).map(i => i.value), sz = sel.map(sizeOf), min = sz.length ? Math.min(...sz) : 0;
    const warn = [], info = [];
    let add = 0, ok = sel.length > 0;
    if (mode === "mirror") {
      const t = mTargets.find(v => v.name === ($("#expTarget")?.value ?? "")) || mTargets.find(v => free.some(d => d.size >= mSize(v))) || mTargets[0];
      const copies = t.dev ? 2 : t.children.length + 1;
      if (sz[0] > mSize(t) * 1.02) warn.push(`<span data-noi18n>${LANG === "en" ? `Only ${bytes(mSize(t))} of the disk will be used (same as the disk it mirrors) – the rest stays unused.`
        : `Z disku se využije jen ${bytes(mSize(t))} (jako disk, ke kterému se přidává) – zbytek zůstane nevyužitý.`}</span>`);
      if (mTargets.length > 1 || top.length > 1) warn.push("Pool má víc samostatných disků – chráněný bude jen ten, ke kterému zrcadlo přidáš. Plnou ochranu má pool, až budou zrcadlené všechny.");
      info.push(`<span data-noi18n>${LANG === "en" ? `No extra space. The data will be on ${copies} disks – survives ${copies - 1} disk failure${copies - 1 === 1 ? "" : "s"}.`
        : `Místo nepřibude. Data budou na ${copies} discích – přežije výpadek ${copies - 1} ${copies - 1 === 1 ? "disku" : "disků"}.`}</span>`);
    } else if (mode === "attach") {
      add = rzMin * .96;
      if (sz[0] > rzMin * 1.02) warn.push(`Z disku se využije jen ${bytes(rzMin)} (jako u nejmenšího disku ve skupině), zbytek leží ladem, dokud nebudou větší všechny disky skupiny.`);
      info.push("U dat uložených před rozšířením bude přírůstek o něco menší – ZFS je nepřepočítává, nová data se už ukládají úsporněji.");
    } else if (mode === "add") {
      const sel2 = $("#expLayout"), cur = sel2.value, ls = layouts(sel.length);
      sel2.innerHTML = ls.map(l => `<option value="${l[0]}">${l[1]}</option>`).join("") || `<option value="">vyber aspoň 2 disky</option>`;
      if (ls.some(l => l[0] === cur)) sel2.value = cur;
      const l = ls.find(x => x[0] === sel2.value);
      ok = !!l;
      if (l) {
        add = l[0] === "stripe" ? sz.reduce((a, b) => a + b, 0) * .98 : l[0] === "mirror" ? min * .98 : (sel.length - l[3]) * min * .96;
        if (sz.some(x => x > min * 1.02) && l[0] !== "stripe") warn.push(`Disky mají různou velikost – každý se ve skupině počítá jako nejmenší (${bytes(min)}).`);
        if (prot && l[3] < poolTol) warn.push(`Nová skupina přežije výpadek jen ${l[3]} disku, stávající ${poolTol}. Celková odolnost poolu klesne na ${l[3]}.`);
        if (l[0] === "stripe") warn.push("Bez ochrany: výpadek kteréhokoli disku = ztráta celého poolu.");
        else if (bare) warn.push(`<span data-noi18n>${LANG === "en"
          ? "The pool still contains an <b>unprotected disk</b>. If it fails, the <b>whole pool is lost – including the new group</b>. The new group's protection does not cover it. Want RAIDZ from all disks? Use the steps at the top."
          : "Pool dál obsahuje <b>nechráněný disk</b>. Když odejde, přijdeš o <b>celý pool – i o novou skupinu</b>, její ochrana ho nekryje. Chceš RAIDZ ze všech disků? Použij postup nahoře."}</span>`);
        info.push("Pool pak ukládá data do všech skupin. Selhání celé jedné skupiny by znamenalo ztrátu poolu – proto má každá skupina vlastní ochranu.");
      }
    } else {
      info.push("Náhradní disk čeká v záloze a při poruše se zapojí sám.");
      const need = Math.max(...top.map(minIn));
      if (sz.some(x => x < need)) warn.push(`Disk menší než ${bytes(need)} nemusí jít použít jako náhrada za větší disk v poolu.`);
    }
    $("#expSum").innerHTML = `${mode !== "spare" && mode !== "mirror" && ok ? `<div class="exp-cap"><span>Přibude zhruba</span><b>+ ${bytes(add)}</b><span class="muted">celkem ≈ ${bytes(cap(p).total + add)}</span></div>` : ""}
      ${warn.map(w => `<div class="notice warn">⚠️ ${w}</div>`).join("")}${info.map(w => `<p class="muted" style="font-size:12.5px">${w}</p>`).join("")}`;
    $("#expOk").disabled = !ok;
  };
  const okLabel = () => { $("#expOk").textContent = mode === "mirror" ? "Přidat zrcadlo" : mode === "spare" ? "Přidat náhradní disk" : "Rozšířit"; };
  $$("input[name=expMode]", box).forEach(r => r.onchange = () => { mode = r.value; okLabel(); body(); });
  okLabel(); body();
  $("#expOk").onclick = async () => {
    const disks = $$("input[name=expDisk]", box).filter(i => i.checked).map(i => i.value);
    const mt = mode === "mirror" ? ($("#expTarget")?.value || (mTargets.find(v => free.some(d => d.size >= mSize(v))) || mTargets[0]).name) : null;
    const b = { mode, disks, vdev: mode === "mirror" ? mt : rz?.name, layout: $("#expLayout")?.value };
    $("#expOk").disabled = true; $("#expErr").textContent = "";
    try { await api(`/api/pool/${st.name}/expand`, { method: "POST", body: b }); closeModal();
      toast(mode === "mirror" ? "Zrcadlo přidáno – kopírování dat uvidíš u poolu" : mode === "attach" ? "Rozšiřování spuštěno – průběh uvidíš u poolu" : mode === "spare" ? "Náhradní disk přidán" : "Pool rozšířen"); render(); }
    catch (e) { $("#expErr").textContent = e.message; $("#expOk").disabled = false; }
  };
}

// ------------------------------------------------------------ Průvodce vytvořením poolu (výběr RAIDu)
const TB = 1e12;
function raidOptions(sel) {
  const n = sel.length; if (!n) return [];
  const sizes = sel.map(d => d.size), min = Math.min(...sizes), sum = sizes.reduce((a, b) => a + b, 0);
  const o = [];
  const add = (key, label, raid, ok, cap, tol, speed, note, extra = {}) => o.push({ key, label, raid, ok, cap, tol, speed, note, ...extra });
  add("stripe", "Stripe", "RAID 0", n >= 1, sum * .98, 0, 5, "Maximum místa i rychlosti, ale výpadek jakéhokoli disku = ztráta všech dat.");
  add("mirror", n > 2 ? `Mirror ${n}×` : "Mirror", "RAID 1", n >= 2, min * .98, n - 1, 3, "Všechny disky mají stejná data. Nejjednodušší a nejbezpečnější pro 2 disky.");
  const even = n % 2 === 0 ? n : n - 1;
  add("mirrors", `${even / 2}× Mirror` + (n % 2 ? " + spare" : ""), "RAID 10", n >= 4, even / 2 * min * .98, "1 v každém páru", 4,
    "Disky v párech – nejrychlejší s ochranou, rychlá obnova. Polovina kapacity padne na kopie.", { spare: n % 2 === 1 });
  add("raidz1", "RAIDZ1", "RAID 5", n >= 3, (n - 1) * min * .96, 1, 3, "Jeden disk kapacity na paritu. Dobrý poměr místa a ochrany, hlavně pro SSD a menší disky.");
  add("raidz1s", "RAIDZ1 + náhradní", "RAID 5 + hot spare", n >= 4, (n - 2) * min * .96, 1, 3,
    "Jako RAIDZ1, navíc jeden disk čeká v záloze a při poruše se zapojí sám.", { layout: "raidz1", spare: true });
  add("raidz2", "RAIDZ2", "RAID 6", n >= 4, (n - 2) * min * .96, 2, 2, "Dva disky na paritu – přežije výpadek dvou disků najednou. Doporučené pro velké HDD a důležitá data.");
  add("raidz3", "RAIDZ3", "–", n >= 5, (n - 3) * min * .96, 3, 2, "Tři disky na paritu – pro hodně disků (8+) a maximální bezpečnost.");
  return o;
}
function raidRecommend(sel) {
  const n = sel.length, min = Math.min(...sel.map(d => d.size)), allSsd = sel.every(d => d.ssd);
  if (n === 1) return "stripe";
  if (n === 2) return "mirror";
  if (n === 3) return "raidz1";
  if (n === 4) return allSsd || min < 2 * TB ? "raidz1" : "raidz2";
  if (n >= 11) return "raidz3";
  return "raidz2";
}
function raidWarnings(sel, opt, health) {
  const w = [], n = sel.length; if (!n) return w;
  const sizes = sel.map(d => d.size), min = Math.min(...sizes), max = Math.max(...sizes);
  if (max / min > 1.05) w.push(["warn", `Disky mají různou velikost (${bytes(min, 0)} – ${bytes(max, 0)}). Ve skupině se z každého využije jen ${bytes(min, 0)}, ztratíš ~${bytes(sizes.reduce((a, s) => a + s - min, 0), 0)}.`]);
  if (sel.some(d => d.usb)) w.push(["warn", "Některé disky jsou připojené přes USB – při odpojení kabelu se pool zastaví. Pro ostrý provoz raději SATA."]);
  if (sel.some(d => d.ssd) && sel.some(d => !d.ssd)) w.push(["warn", "Kombinace SSD a HDD – pool pojede rychlostí nejpomalejšího disku."]);
  sel.filter(d => health[d.path] === "fail").forEach(d => w.push(["bad", `Disk ${d.serial || d.path} hlásí SMART chybu – NEPOUŽÍVAT.`]));
  if (sel.every(d => d.virtual)) w.push(["info", "Virtuální disky (NAS běží jako VM) – ideální na zkoušení."]);
  if (opt && opt.key === "stripe" && n > 0) w.push(["bad", "Stripe nemá žádnou ochranu – vhodné jen pro dočasná data, která máš jinde."]);
  if (opt && opt.key.startsWith("raidz1") && !sel.every(d => d.ssd) && min >= 4 * TB) w.push(["warn", "RAIDZ1 s velkými HDD: obnova po výměně trvá dlouho a druhá porucha mezitím = ztráta dat. Zvaž RAIDZ2."]);
  if (opt && opt.key === "raidz1" && n > 6) w.push(["warn", "RAIDZ1 s mnoha disky – roste šance, že během obnovy selže další. Zvaž RAIDZ2."]);
  return w;
}
async function poolDialog(free) {
  let health = {};
  const box = modal(`<h2>Nový pool – průvodce</h2><div id="wiz">Zjišťuji disky…</div>`, true);
  api("/api/disks/health").then(h => { health = h; draw(); }).catch(() => { });
  const order = free.slice(0, 0).map(d => d.path);           // pořadí zaškrtnutí (poslední = náhradní)
  free.forEach(d => order.push(d.path));
  // předvybrat jen disky pro pool: ne USB a ne výrazně menší (malý / USB disk se hodí spíš na zálohy) – jde zaškrtnout ručně
  const inner = free.filter(d => !d.usb).length ? free.filter(d => !d.usb) : free;
  const big = Math.max(...inner.map(d => d.size), 0);
  const pre = inner.filter(d => d.size >= big * 0.75);
  const skipped = free.filter(d => !pre.includes(d));
  let chosen = new Set(pre.map(d => d.path)), pick = null, name = (() => { let i = 1; while (LABELS["pool" + i]) i++; return "pool" + i; })();
  const typeOf = d => kindLbl(d.kind) || (d.virtual ? "virtuální" : d.ssd ? "SSD" : "HDD");
  const smartOf = d => ({ ok: `<span class="badge ok">OK</span>`, fail: `<span class="badge bad">CHYBA</span>`, virtual: `<span class="badge">–</span>`, unknown: `<span class="badge">?</span>` }[health[d.path]] || `<span class="muted">…</span>`);
  function draw() {
    const sel = order.filter(p => chosen.has(p)).map(p => free.find(d => d.path === p));
    const opts = raidOptions(sel), rec = sel.length ? raidRecommend(sel) : null;
    if (!pick || !opts.find(o => o.key === pick && o.ok)) pick = rec;
    const opt = opts.find(o => o.key === pick);
    const warns = raidWarnings(sel, opt, health);
    const left = skipped.filter(d => !chosen.has(d.path));
    if (left.length) warns.unshift(["info", (LANG === "en" ? "Not selected: " : "Nezaškrtnuto: ") + left.map(d => (d.serial || d.path) + " (" + bytes(d.size, 0) + (d.usb ? ", USB" : "") + ")").join(", ")
      + (LANG === "en" ? " – a smaller or USB disk is better used for backups (Backup → USB disk). You can tick it if you want it in the pool." : " – menší nebo USB disk se hodí spíš na zálohy (Zálohování → USB disk). Když ho v poolu chceš, zaškrtni ho.")]);
    const spareDisk = opt && opt.spare ? sel[sel.length - 1] : null;
    $("#wiz").innerHTML = `
      <h3 class="wiz-h">1. Zjištěné volné disky</h3>
      <div class="table-wrap"><table><thead><tr><th></th><th>Disk</th><th>Model</th><th class="num">Velikost</th><th>Typ</th><th>Připojení</th><th>SMART</th></tr></thead><tbody>
      ${free.map(d => `<tr><td><input type="checkbox" data-d="${esc(d.path)}" ${chosen.has(d.path) ? "checked" : ""}></td><td>${esc(d.serial || d.path)} <span class="muted">(${esc(d.path.replace("/dev/", ""))})</span></td>
        <td class="muted">${esc(d.model)}</td><td class="num">${bytes(d.size)}</td><td>${typeOf(d)}</td><td>${d.usb ? `<span class="badge warn">USB</span>` : d.virtual ? "virtuální" : "SATA/SAS"}</td><td>${smartOf(d)}</td></tr>`).join("")}
      </tbody></table></div>
      <h3 class="wiz-h">2. Rozložení ${sel.length ? `<span class="muted">pro ${sel.length} ${sel.length === 1 ? "disk" : sel.length < 5 ? "disky" : "disků"}</span>` : ""}</h3>
      ${sel.length ? `<div class="table-wrap"><table class="opts"><thead><tr><th></th><th>Rozložení</th><th class="num">Volné místo</th><th>Přežije výpadek</th><th>Rychlost</th><th>K čemu</th></tr></thead><tbody>
      ${opts.map(o => `<tr class="${o.ok ? "" : "dis"} ${o.key === pick ? "sel" : ""}" data-o="${o.key}">
        <td><input type="radio" name="opt" ${o.key === pick ? "checked" : ""} ${o.ok ? "" : "disabled"}></td>
        <td><b>${esc(o.label)}</b> ${o.key === rec ? `<span class="badge ok">Doporučeno</span>` : ""}<div class="muted">${esc(o.raid)}</div></td>
        <td class="num">${o.ok ? "~" + bytes(o.cap, 1) : "–"}</td>
        <td>${!o.ok ? `<span class="muted">málo disků</span>` : o.tol === 0 ? `<span class="badge bad">žádného</span>` : `<span class="badge ${o.tol === 1 || typeof o.tol === "string" ? "info" : "ok"}">${typeof o.tol === "string" ? esc(o.tol) : o.tol + (o.tol === 1 ? " disku" : " disků")}</span>`}${o.spare && o.ok ? ` <span class="badge">+ náhradní</span>` : ""}</td>
        <td class="stars">${"★".repeat(o.speed)}<span class="muted">${"★".repeat(5 - o.speed)}</span></td>
        <td class="muted note">${esc(o.note)}</td></tr>`).join("")}
      </tbody></table></div>` : `<p class="muted">Vyber aspoň jeden disk.</p>`}
      ${warns.length ? `<h3 class="wiz-h">3. Upozornění</h3>${warns.map(([c, t]) => `<div class="notice ${c === "info" ? "info" : c === "bad" ? "bad" : ""}">${esc(t)}</div>`).join("")}` : ""}
      ${opt && opt.ok ? `<h3 class="wiz-h">${warns.length ? 4 : 3}. Shrnutí</h3>
        <div class="layout-box"><div class="layout-main"><div class="layout-name">${esc(opt.label)}</div><div class="muted">${esc(opt.raid)}</div></div>
        <dl class="kv"><dt>Datové disky</dt><dd>${sel.length - (spareDisk ? 1 : 0)}</dd><dt>Náhradní disk</dt><dd>${spareDisk ? esc(spareDisk.serial || spareDisk.path) : "žádný"}</dd>
        <dt>Volné místo (přibližně)</dt><dd><b>${bytes(opt.cap, 1)}</b></dd><dt>Přežije výpadek</dt><dd>${opt.tol === 0 ? "žádného disku" : typeof opt.tol === "string" ? esc(opt.tol) + " disku" : opt.tol + (opt.tol === 1 ? " disku" : " disků")}</dd></dl></div>
        <label style="max-width:260px">Název poolu<input id="wName" value="${esc(name)}"></label>
        <p class="muted">Všechna data na vybraných discích se smažou. Pool dostane kompresi lz4.</p>` : ""}
      <div class="err" id="pErr"></div>
      <div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="pOk" ${opt && opt.ok && !warns.some(w => w[0] === "bad" && /NEPOUŽÍVAT/.test(w[1])) ? "" : "disabled"}>Vytvořit pool</button></div>`;
    $$("#wiz [data-d]").forEach(c => c.onchange = () => { c.checked ? (chosen.add(c.dataset.d), order.splice(order.indexOf(c.dataset.d), 1), order.push(c.dataset.d)) : chosen.delete(c.dataset.d); draw(); });
    $$("#wiz tr[data-o]").forEach(r => r.onclick = () => { if (!r.classList.contains("dis")) { pick = r.dataset.o; draw(); } });
    $("#wName")?.addEventListener("input", e => name = e.target.value);
    box.querySelector("[data-x]").onclick = closeModal;
    $("#pOk").onclick = async () => {
      const b = $("#pOk");
      if (b.disabled) return;                       // dvojklik = dva požadavky na stejný pool
      b.disabled = true;
      const disks = sel.map(d => d.path);
      try {
        await api("/api/pool/create", { method: "POST", body: { name: name.trim(), layout: opt.layout || opt.key, spare: !!opt.spare, disks } });
        closeModal(); toast(`Pool ${name} vytvořen (${opt.label})`); render();
      } catch (e) { $("#pErr").textContent = e.message; b.disabled = false; }
    };
  }
  draw();
}

// ------------------------------------------------------------ Využití místa
const PALETTE = ["#3b82f6", "#22c55e", "#eab308", "#f59e0b", "#06b6d4", "#ec4899", "#84cc16", "#f97316", "#14b8a6", "#0ea5e9"];   // bez fialové – ta patří zálohám od jiných Holboxů
let spaceRange = 86400;
function drawDonut(canvas, parts) {
  const dpr = window.devicePixelRatio || 1, w = canvas.clientWidth, h = canvas.clientHeight;
  canvas.width = w * dpr; canvas.height = h * dpr;
  const c = canvas.getContext("2d"); c.scale(dpr, dpr);
  const total = parts.reduce((a, p) => a + p.v, 0) || 1, r = Math.min(w, h) / 2 - 4, cx = w / 2, cy = h / 2;
  let a0 = -Math.PI / 2;
  parts.forEach(p => {
    const a1 = a0 + p.v / total * Math.PI * 2;
    c.beginPath(); c.arc(cx, cy, r, a0, a1); c.arc(cx, cy, r * .62, a1, a0, true); c.closePath();
    c.fillStyle = p.color; c.fill(); a0 = a1;
  });
}
function drawTimeChart(canvas, pts, total, range) {
  const dpr = window.devicePixelRatio || 1, w = canvas.clientWidth, h = canvas.clientHeight;
  canvas.width = w * dpr; canvas.height = h * dpr;
  const c = canvas.getContext("2d"); c.scale(dpr, dpr);
  const css = getComputedStyle(document.documentElement), line = css.getPropertyValue("--line"), muted = css.getPropertyValue("--muted");
  const L = 64, R = 10, T = 10, B = 24, now = srvNow(), t0 = now - range;
  const max = Math.max(total || 1, ...pts.map(p => p[1])) ;
  const x = t => L + (t - t0) / range * (w - L - R), y = v => T + (1 - v / max) * (h - T - B);
  c.font = "11px system-ui"; c.fillStyle = muted; c.strokeStyle = line; c.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    const v = max * i / 4, yy = Math.round(y(v)) + .5;
    c.beginPath(); c.moveTo(L, yy); c.lineTo(w - R, yy); c.stroke();
    c.textAlign = "right"; c.fillText(bytes(v, v < 1073741824 ? 0 : 1), L - 8, yy + 4);
  }
  c.textAlign = "center";
  for (let i = 0; i <= 4; i++) {
    const t = t0 + range * i / 4, d = new Date(t * 1000);
    c.textAlign = i === 0 ? "left" : i === 4 ? "right" : "center";
    c.fillText(range > 86400 ? d.toLocaleDateString(LANG === "en" ? "en-GB" : "cs-CZ", { day: "numeric", month: "numeric" }) : d.toLocaleTimeString(LANG === "en" ? "en-GB" : "cs-CZ", { hour: "2-digit", minute: "2-digit" }), x(t), h - 6);
  }
  if (total) { c.setLineDash([5, 4]); c.strokeStyle = "#ef4444aa"; c.beginPath(); c.moveTo(L, y(total)); c.lineTo(w - R, y(total)); c.stroke(); c.setLineDash([]); }
  const p = pts.filter(q => q[0] >= t0);
  if (!p.length) { c.fillStyle = muted; c.fillText(tr("Zatím málo dat – vzorek se ukládá každých 5 minut"), (L + w) / 2, h / 2); return; }
  c.beginPath(); p.forEach((q, i) => i ? c.lineTo(x(q[0]), y(q[1])) : c.moveTo(x(q[0]), y(q[1])));
  c.strokeStyle = "#3b82f6"; c.lineWidth = 2; c.stroke();
  c.lineTo(x(p[p.length - 1][0]), y(0)); c.lineTo(x(p[0][0]), y(0)); c.closePath();
  const g = c.createLinearGradient(0, T, 0, h - B); g.addColorStop(0, "#3b82f655"); g.addColorStop(1, "#3b82f600"); c.fillStyle = g; c.fill();
  p.forEach(q => { c.beginPath(); c.arc(x(q[0]), y(q[1]), p.length < 40 ? 2.5 : 0, 0, 7); c.fillStyle = "#3b82f6"; c.fill(); });
}
// popisek řádku ve Využití místa: virtuál / iSCSI disk / záloha místo technického názvu
const SPACE_MIN = 1024 * 1024;       // složky pod 1 MiB (servisní složky záloh, prázdné složky) se nevypisují – jsou v „metadata ZFS“
function spaceLabel(d, pool) {
  if (d.name === pool.name) return "soubory v kořeni poolu";
  const rel = d.name.slice(pool.name.length + 1);
  if (d.backup) return `záloha „${d.backup}“`;
  const pm = rel.match(/^(?:holbox|archa)-zalohy\/([^/]+)\/(.+)$/);       // přijatá záloha od spárovaného Holboxu
  if (pm) return `Holbox ${pm[1]}: ` + pm[2].replace(/^([^_/]+)_/, "$1/").split("/").join(" / ");
  if (d.kind === "zvol") {
    if (rel.startsWith("vm-")) return `virtuál ${rel.slice(3) === "homeassistant" ? "Home Assistant" : rel.slice(3)}`;
    if (rel.startsWith("iscsi-")) return `iSCSI disk ${rel.slice(6)}`;
  }
  return rel;
}
pages.space = async () => {
  const u = await api("/api/usage");
  setHealth(u.pools);
  if (!u.pools.length) { main().innerHTML = `<h1>Využití místa</h1><div class="card empty">Žádný pool.</div>`; return; }
  const html = u.pools.map(pool => {
    const total = cap(pool).total, used = cap(pool).used;
    const ds = u.breakdown.filter(d => d.name === pool.name || d.name.startsWith(pool.name + "/"));
    const parts = [];
    ds.forEach((d, i) => { if (d.data > SPACE_MIN && !d.pair) parts.push({ label: spaceLabel(d, pool), v: d.data, color: PALETTE[i % PALETTE.length], ds: d.kind === "fs" ? d.name : "" }); });
    // zálohy od jiných Holboxů – vlastní skupina (fialové odstíny) se štítkem LAN / Tailscale
    const PAIRC = ["#8b5cf6", "#a78bfa", "#7c3aed", "#c4b5fd", "#6d28d9"];
    ds.filter(d => d.pair && d.data > SPACE_MIN).forEach((d, i) => parts.push({ label: spaceLabel(d, pool), v: d.data, color: PAIRC[i % PAIRC.length], pair: d.pair, via: pairVia(d.from) }));
    const snaps = ds.reduce((a, d) => a + d.snap, 0);
    if (snaps) parts.push({ label: "snapshoty", v: snaps, color: "#94a3b8" });
    const other = Math.max(0, used - parts.reduce((a, p) => a + p.v, 0));
    if (other > total * .001) parts.push({ label: "metadata ZFS", v: other, color: "#64748b" });
    const free = Math.max(0, total - used);
    const all = parts.concat([{ label: "volné", v: free, color: "var(--panel2)", free: true }]);
    const pct = v => (v / total * 100);
    return `<div class="card block"><div class="card-head"><h2>${poolTitle(pool)}</h2><div class="row">${layoutBadge(pool)}<span class="muted">${bytes(used)} z ${bytes(total)} využitelných (${cap(pool).pct} %)</span></div></div>
      <div class="stack">${all.map(p => `<span title="${esc(p.label)}: ${bytes(p.v)}" style="width:${pct(p.v)}%;background:${p.color}"></span>`).join("")}</div>
      <div class="space-grid">
        <div class="donut-wrap"><canvas class="donut" data-pool="${esc(pool.name)}"></canvas><div class="donut-center"><b>${cap(pool).pct} %</b><small>obsazeno</small></div></div>
        <table class="space-table"><thead><tr><th>Co zabírá místo</th><th></th><th class="num">Velikost</th><th class="num">Podíl</th></tr></thead><tbody>
        ${all.map((p, i) => `${p.pair && !(all[i - 1] || {}).pair ? `<tr class="space-grp"><td colspan="4">${ic("share", "sm")}${LANG === "en" ? "Backups from other Holboxes" : "Zálohy od jiných Holboxů"}</td></tr>` : ""}
          ${!p.pair && (all[i - 1] || {}).pair ? `<tr class="space-grp end"><td colspan="4"></td></tr>` : ""}<tr class="${p.pair ? "space-pair" : ""}"><td><span class="sw" style="background:${p.color};${p.free ? "border:1px solid var(--line)" : ""}"></span>${esc(p.label)}${p.via ? ` <b class="pair-via-sm ${p.via === "Tailscale" ? "ts" : ""}" data-noi18n>${p.via}</b>` : ""}</td><td class="sp-xc">${p.ds ? `<button class="btn sm ghost sp-x" data-explore="${esc(p.ds)}" data-lbl="${esc(p.ds === pool.name ? PL(pool.name) : p.label)}" data-noi18n title="${tr("Co v této složce zabírá místo – podsložky a největší soubory", "What takes up space in this folder – subfolders and largest files")}">${ic("search", "sm")}<span class="sp-xt">${tr("Prozkoumat", "Explore")}</span></button>` : ""}</td><td class="num">${bytes(p.v)}</td><td class="num">${pct(p.v).toFixed(1).replace(".", LANG === "en" ? "." : ",")} %</td></tr>`).join("")}
        </tbody></table>
      </div>
      <div class="card-head" style="margin-top:18px"><h2>Vývoj obsazení</h2><div class="row seg">${[[86400, "24 h"], [7 * 86400, "7 dní"], [30 * 86400, "30 dní"]].map(([r, l]) => `<button class="btn sm ${r === spaceRange ? "primary" : ""}" data-range="${r}">${l}</button>`).join("")}</div></div>
      <canvas class="chart tall" data-time="${esc(pool.name)}"></canvas>
      <div class="legend"><span><span class="sw" style="background:#3b82f6"></span>obsazeno</span><span><span class="sw" style="background:#ef4444"></span>kapacita (${bytes(total)})</span></div>
    </div>`;
  }).join("");
  main().innerHTML = `<h1>Využití místa</h1><p class="sub">Co zabírá místo v poolech a jak se obsazení vyvíjí v čase</p>${html}`;
  u.pools.forEach(pool => {
    const ds = u.breakdown.filter(d => d.name === pool.name || d.name.startsWith(pool.name + "/"));
    const total = cap(pool).total, used = cap(pool).used, parts = [];
    ds.forEach((d, i) => { if (d.data > SPACE_MIN && !d.pair) parts.push({ v: d.data, color: PALETTE[i % PALETTE.length] }); });
    ds.filter(d => d.pair && d.data > SPACE_MIN).forEach((d, i) => parts.push({ v: d.data, color: ["#8b5cf6", "#a78bfa", "#7c3aed", "#c4b5fd", "#6d28d9"][i % 5] }));
    const snaps = ds.reduce((a, d) => a + d.snap, 0); if (snaps) parts.push({ v: snaps, color: "#94a3b8" });
    const other = Math.max(0, used - parts.reduce((a, p) => a + p.v, 0)); if (other > total * .001) parts.push({ v: other, color: "#64748b" });
    parts.push({ v: Math.max(0, total - used), color: getComputedStyle(document.documentElement).getPropertyValue("--panel2") });
    drawDonut($(`canvas[data-pool="${CSS.escape(pool.name)}"]`), parts);
    const pts = u.history.filter(h => h.p[pool.name]).map(h => [h.t, h.p[pool.name][0]]);
    drawTimeChart($(`canvas[data-time="${CSS.escape(pool.name)}"]`), pts, total, spaceRange);
  });
  $$("[data-range]").forEach(b => b.onclick = () => { spaceRange = +b.dataset.range; render(); });
  $$("[data-explore]").forEach(b => b.onclick = () => spaceExplore(b.dataset.explore, b.dataset.lbl));
};

// Co zabírá místo uvnitř složky: rozbor na pozadí (space.py), procházení podsložek, největší soubory
let spaceTimer = null;
async function spaceExplore(ds, label, path = "") {
  clearTimeout(spaceTimer);
  const box = modal(`<h2 data-noi18n>${tr("Co zabírá místo", "What takes up space")} – ${esc(label || ds)}</h2><div class="empty">${tr("Načítám…", "Loading…")}</div>`, true);
  const mid = box.dataset.mid;
  let r;
  try { r = await api(`/api/space/view?ds=${encodeURIComponent(ds)}&path=${encodeURIComponent(path)}`); }
  catch (e) { if (box.dataset.mid === mid) box.innerHTML = `<h2>${tr("Co zabírá místo", "What takes up space")}</h2><div class="err">${esc(e.message)}</div><div class="modal-actions"><button class="btn" data-x>${tr("Zavřít", "Close")}</button></div>`, box.querySelector("[data-x]").onclick = closeModal; return; }
  if (box.dataset.mid !== mid) return;
  const fmtT = t => new Date(t * 1000).toLocaleString(LANG === "en" ? "en-GB" : "cs-CZ", { day: "numeric", month: "numeric", hour: "2-digit", minute: "2-digit" });
  const nf = n => (n || 0).toLocaleString(LANG === "en" ? "en-US" : "cs-CZ");
  const nfiles = k => tr(czN(k, "soubor", "soubory", "souborů").replace(/^\d+/, nf(k)), `${nf(k)} ${k === 1 ? "file" : "files"}`);
  const short = p => p.length <= 90 ? p : (q => q.length > 3 ? q[0] + "/…/" + q.slice(-2).join("/") : "…" + p.slice(-80))(p.split("/"));
  const running = r.state === "running", n = r.node;
  const head = running ? `<div class="notice info scanprog" data-noi18n><b>${tr("Prohledávám složku…", "Scanning the folder…")}</b> ${tr("zatím", "so far")} ${nfiles(r.files)}, ${bytes(r.bytes)}<div class="muted" style="font-size:12.5px">${tr("Běží na pozadí s nízkou prioritou – okno můžeš zavřít.", "Runs in the background at low priority – you can close this window.")}</div></div>`
    : r.state === "error" ? `<div class="notice bad">${esc(r.error || "")}</div>` : "";
  if (!n) {
    box.innerHTML = `<h2 data-noi18n>${tr("Co zabírá místo", "What takes up space")} – ${esc(label || ds)}</h2>${head}
      ${running ? "" : `<p data-noi18n>${tr("Holbox projde všechny soubory ve složce a ukáže, které podsložky a soubory zabírají nejvíc místa. U velké složky to může trvat i desítky minut, NAS mezitím normálně funguje.", "Holbox goes through all files in the folder and shows which subfolders and files take up the most space. For a large folder this can take tens of minutes; the NAS works normally meanwhile.")}</p>`}
      <div class="err" id="spErr"></div><div class="modal-actions"><button class="btn" data-x>${tr("Zavřít", "Close")}</button>${running ? "" : `<button class="btn primary" id="spScan">${tr("Prohledat složku", "Scan the folder")}</button>`}</div>`;
  } else {
    const parts = path ? path.split("/") : [];
    const crumbs = [`<a href="#" data-sp="">${esc(label || ds)}</a>`].concat(parts.map((x, i) => `<a href="#" data-sp="${esc(parts.slice(0, i + 1).join("/"))}">${esc(x)}</a>`)).join(" / ");
    const max = Math.max(1, ...n.kids.map(k => k.s || 0), n.own, n.small);
    const row = (icon, name, size, sub) => `<tr><td>${icon}<span class="sp-name">${name}</span>${sub ? ` <span class="muted">${sub}</span>` : ""}${size != null ? `<div class="sp-bar"><span style="width:${(size / max * 100).toFixed(1)}%"></span></div>` : ""}</td><td class="num">${size != null ? bytes(size) : ""}</td></tr>`;
    const SHOW = 100, rest = n.kids.filter(k => k.ds === undefined).slice(SHOW);   // dlouhý seznam: 100 největších, zbytek jedním řádkem
    const restS = rest.reduce((a, k) => a + k.s, 0);
    const rows = n.kids.filter(k => !rest.includes(k)).map(k => k.ds !== undefined
        ? row(ic("layers", "sm"), esc(k.n), null, k.ds ? `<a href="#" data-spds="${esc(k.ds)}">${tr("samostatná složka – prozkoumat", "separate folder – explore")}</a>` : tr("samostatná složka", "separate folder"))
        : row(ic("folder", "sm"), `<a href="#" data-sp="${esc((path ? path + "/" : "") + k.n)}">${esc(k.n)}</a>`, k.s, nfiles(k.f)))
      .concat(n.own > 0 ? [row(ic("file", "sm"), tr("soubory přímo v této složce", "files directly in this folder"), n.own, "")] : [])
      .concat(rest.length ? [row(ic("folder", "sm"), tr(`a ${czN(rest.length, "další složka", "další složky", "dalších složek").replace(/^\d+/, nf(rest.length))}`, `and ${nf(rest.length)} more ${rest.length === 1 ? "folder" : "folders"}`), restS, "")] : [])
      .concat(n.small > 0 ? [row(ic("folder", "sm"), tr("ostatní malé složky", "other small folders"), n.small, "")] : []).join("");
    const files = (list, full) => list.length ? `<div class="table-wrap"><table><tbody>${list.map(([nm, b]) => `<tr><td class="sp-file" data-noi18n title="${esc(nm)}">${ic("file", "sm")}${esc(short(nm))}</td><td class="num">${bytes(b)}</td></tr>`).join("")}</tbody></table></div>` : `<p class="muted">${tr("žádné", "none")}</p>`;
    box.innerHTML = `<h2 data-noi18n>${tr("Co zabírá místo", "What takes up space")} – ${esc(label || ds)}</h2>${head}
      <p class="muted" data-noi18n>${tr(`Prohledáno ${fmtT(r.time)}`, `Scanned ${fmtT(r.time)}`)} · ${nfiles(r.all_files)} · ${bytes(r.total)}</p>
      <div class="sp-crumbs" data-noi18n>${crumbs} <span class="muted">· ${bytes(n.s)}</span></div>
      <div class="table-wrap block"><table class="sp-table"><tbody data-noi18n>${rows || `<tr><td class="muted">${tr("prázdná složka", "empty folder")}</td><td></td></tr>`}</tbody></table></div>
      ${n.top.length ? `<h3 data-noi18n>${tr("Největší soubory v této složce", "Largest files in this folder")}</h3>${files(n.top)}` : ""}
      ${r.top ? `<h3 data-noi18n>${tr("Největší soubory v celé složce", "Largest files in the whole folder")}</h3>${files(r.top, true)}` : ""}
      <div class="err" id="spErr"></div><div class="modal-actions"><button class="btn" data-x>${tr("Zavřít", "Close")}</button>${running ? "" : `<button class="btn" id="spScan">${tr("Prohledat znovu", "Scan again")}</button>`}</div>`;
  }
  box.querySelector("[data-x]").onclick = () => { clearTimeout(spaceTimer); closeModal(); };
  $$("[data-sp]", box).forEach(a => a.onclick = e => { e.preventDefault(); spaceExplore(ds, label, a.dataset.sp); });
  $$("[data-spds]", box).forEach(a => a.onclick = e => { e.preventDefault(); spaceExplore(a.dataset.spds, a.dataset.spds.split("/").slice(1).join("/")); });
  if ($("#spScan")) $("#spScan").onclick = async () => {
    try { await api("/api/space/scan", { method: "POST", body: { ds } }); spaceExplore(ds, label, path); }
    catch (e) { $("#spErr").textContent = e.message; }
  };
  if (running) spaceTimer = setTimeout(() => { if (box.dataset.mid === mid && !$("#modal").classList.contains("hidden")) spaceExplore(ds, label, path); }, 2500);
}

function vmwareNotice(disks) {                     // VMware bez disk.EnableUUID: disky bez sériového čísla (Úložiště i průvodce)
  return disks.some(d => d.vmware_noserial) ? `<div class="notice warn" style="margin-top:10px" data-noi18n>⚠️ ${tr("Holbox běží ve VMware a disky nemají sériové číslo – Holbox je pozná jen podle místa na řadiči disků (po přesunu disku na jiný řadič se pool nemusí sám připojit). Doporučujeme vypnout virtuální stroj a v jeho nastavení (Edit Settings → VM Options → Advanced → Configuration Parameters) přidat <code>disk.EnableUUID = TRUE</code>.",
    "Holbox runs in VMware and the disks have no serial number – Holbox recognizes them only by their place on the disk controller (after moving a disk to another controller the pool may not reconnect by itself). We recommend shutting down the virtual machine and adding <code>disk.EnableUUID = TRUE</code> in its settings (Edit Settings → VM Options → Advanced → Configuration Parameters).")}</div>` : "";
}
