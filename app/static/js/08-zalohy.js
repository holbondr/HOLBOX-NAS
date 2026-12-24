// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Ondrej Holba
"use strict";
// Holbox NAS – web: Zálohování a párování dvou Holboxů. Soubory js/01–10 se načítají v pořadí (index.html), sdílejí globální rozsah.
// ------------------------------------------------------------ Zálohování
const DOW = ["pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"];
function bkTarget(j, pairs = []) {
  const pr = j.type === "ssh" && pairs.find(p => p.host === j.host);
  if (pr) return `Holbox <b data-noi18n>${esc(pr.name)}</b>`;
  if (j.type === "local") return `${esc(PL(j.target_pool))} <span class="zname">${esc(j.target_dataset || j.target_pool + "/" + j.source.replace(/\//g, "_"))}</span>`;
  if (j.type === "ssh") return `NAS ${esc(j.host)} <span class="zname">${esc(j.target_dataset)}</span>`;
  if (j.type === "ntfs") return `Disk NTFS „${esc(j.ntfs_label || "")}“ <span class="zname">Holbox-zaloha/${esc(j.folder || "")}</span>`;
  if (j.type === "b2") return `${tr("Cloud B2", "B2 cloud")} „<span data-noi18n>${esc(j.bucket)}</span>“ <span class="zname" data-noi18n>${esc(j.prefix)}</span>`;
  return `${esc(j.host)}:<span class="zname">${esc(j.path)}</span> (rsync)`;
}
const maintText = m => (m.days.length === 7 ? "každý den" : m.days.map(i => DOW[i]).join(", ")) + " " + m.time;
// druh zálohy: [popisek, ikona, štítek na spojnici]; stav úlohy pro barevný proužek karty
const bkKind = (j, pairs = []) => j.type === "b2" ? [tr("Cloud Backblaze B2", "Backblaze B2 cloud"), "cloud", "CLOUD"]
  : j.type === "ssh" && pairs.find(p => p.host === j.host) ? [tr("Jiný Holbox", "Another Holbox"), "share", "HOLBOX"]
  : j.type === "local" ? [tr("USB disk", "USB disk"), "drive", "USB"] : j.type === "ntfs" ? [tr("Disk pro Windows", "Windows disk"), "drive", "NTFS"]
  : j.type === "ssh" ? [tr("Server přes SSH", "Server over SSH"), "storage", "SSH"] : [tr("Server přes rsync", "Server over rsync"), "storage", "RSYNC"];
const bkSt = j => j.running ? "bk-run" : !j.enabled ? "bk-off" : j.state.result === "fail" ? "bk-fail" : j.state.waiting ? "bk-wait" : j.state.result === "ok" ? "bk-ok" : "bk-new";
const bkPlan = s => s.kind === "daily" ? `denně v ${esc(s.time)}` : s.kind === "weekly" ? `každý týden – ${DOW[s.dow]} v ${esc(s.time)}` : "jen ručně";
pages.backup = async quiet => {
  if (quiet && !$("#modal").classList.contains("hidden")) return;
  const b = await api("/api/backup");
  const pr = await api("/api/pair").catch(() => null);
  if (quiet && !b.jobs.some(j => j.running) && !(pr && pr.incoming.some(i => i.receiving)) && !$(".bk-running")) return;
  b.pairs = pr ? pr.outgoing : [];
  const badge = j => j.running ? `<span class="badge info bk-running">běží…</span>` : !j.state.result ? `<span class="badge">zatím neproběhla</span>`
    : j.state.result === "ok" ? `<span class="badge ok">OK</span>` : `<span class="badge bad">chyba</span>`;
  main().innerHTML = `<div class="row"><div><h1>Zálohování</h1><p class="sub">Kopie dat na jiný disk nebo jiný NAS – ochrana i při poruše celého poolu, požáru nebo krádeži</p></div></div>
    <div class="bk-tiles"><span class="bk-tiles-h">Nová záloha – kam?</span>
      <button class="bk-tile" data-bk-new="local">${ic("drive")}<b>USB disk</b><small>externí disk jen pro zálohy Holboxu</small></button>
      <button class="bk-tile" data-bk-new="ntfs">${ic("drive")}<b>Disk pro Windows</b><small>NTFS – otevřeš v každém počítači</small></button>
      <button class="bk-tile" data-bk-new="holbox">${ic("share")}<b>Jiný Holbox</b><small>doma nebo jinde – spárování kódem</small></button>
      <button class="bk-tile" data-bk-new="b2" data-noi18n>${ic("cloud")}<b>${tr("Cloud", "Cloud")}</b><small>${tr("Backblaze B2 – šifrovaně mimo dům", "Backblaze B2 – encrypted, off-site")}</small></button></div>
    ${b.jobs.length ? b.jobs.map(j => `<div class="card block bk-job ${bkSt(j)}">
      <div class="card-head"><div class="bk-title"><span class="dsp-ic">${ic(bkKind(j, b.pairs)[1], "sm")}</span><div><h2>${esc(j.name)}</h2><span class="muted">${bkKind(j, b.pairs)[0]}</span></div></div><div class="row">${j.enabled ? "" : `<span class="badge warn">vypnuto</span>`}${j.detach && j.present !== undefined && !j.running ? (j.present ? `<span class="badge info" title="Disk se zálohou je teď zapojený">disk zapojený</span>` : `<span class="badge" title="Disk se zálohou není zapojený – záloha proběhne po jeho připojení">disk odpojený</span>`) : ""}${j.state.waiting && !j.running ? `<span class="badge warn" title="Čas zálohy nastal, ale disk není zapojený">čeká na disk</span>` : ""}${badge(j)}</div></div>
      <div class="bk-flow"><div class="bk-node"><span class="bk-nic">${ic("folder", "sm")}</span><div><span class="muted">Zdroj</span><b>${esc(DL(j.source))}</b></div></div>
        <span class="bk-line${j.running ? " run" : ""}" aria-hidden="true"><span>${bkKind(j, b.pairs)[2]}</span></span><span class="bk-arrow">→</span>
        <div class="bk-node"><span class="bk-nic">${ic(bkKind(j, b.pairs)[1], "sm")}</span><div><span class="muted">Cíl</span><b>${bkTarget(j, b.pairs)}</b></div></div></div>
      <dl class="kv"><dt>Plán</dt><dd>${bkPlan(j.schedule)}${j.next && j.enabled ? ` · příště ${dt(j.next)}` : ""}</dd>
        ${j.type === "b2" ? cloudRows(j, b) : j.type !== "rsync" ? `<dt>Verze na cíli</dt><dd>${+j.keep === 1 ? "jen poslední" : +j.keep <= 4 ? `poslední ${j.keep}` : `posledních ${j.keep}`}</dd>` : `<dt>Verze na cíli</dt><dd>jen aktuální kopie (zrcadlo)</dd>`}
        ${j.type === "local" || j.type === "ntfs" ? `<dt>Disk</dt><dd>${j.detach ? "po záloze se odpojí – pak ho můžeš vytáhnout" : "zůstává zapojený"}${j.on_connect ? " · záloha i hned po zapojení" : ""}</dd>` : ""}
        <dt>Poslední záloha</dt><dd>${j.state.end ? `<b>${dt(j.state.end)}</b> <span class="muted">(${ago(j.state.end)})</span> · ${dur(j.state.duration || 0).replace(/^0 min$/, "< 1 min")}${j.state.result === "ok" ? " · přeneseno " + bytes(j.state.bytes || 0) : ""}` : "–"}</dd></dl>
      ${j.type === "b2" && j.running && j.state.progress ? `<div class="scanprog" style="margin-top:10px" data-noi18n><div class="row"><b>${tr("Nahrávání do cloudu", "Uploading to the cloud")}</b><span class="spacer"></span><span class="muted">${String(j.state.progress.pct).replace(".", LANG === "en" ? "." : ",")} % · ${bytes(j.state.progress.done)} / ${bytes(j.state.progress.total)}</span></div>${pctBar(Math.max(1, j.state.progress.pct), "info")}</div>` : ""}
      ${j.state.result === "fail" && !j.running ? `<div class="notice bad" style="margin-top:12px">${esc(j.state.msg)}</div>` : ""}
      ${j.state.result === "ok" && !j.running && (j.state.warn || j.state.msg) ? `<div class="notice warn" style="margin-top:12px">${esc([j.state.msg, j.state.warn].filter(Boolean).join(" "))}</div>` : ""}
      <div class="row" style="margin-top:12px"><button class="btn sm primary" data-bk-run="${j.id}" ${j.running ? "disabled" : ""}>Spustit teď</button>
        ${j.type === "local" && j.state.last_ok ? `<button class="btn sm" data-bk-browse="${j.id}">Procházet a obnovit…</button>` : ""}${j.type === "b2" ? `<button class="btn sm" data-bk-cloud="${j.id}">Procházet a obnovit…</button>` : ""}<button class="btn sm" data-bk-edit="${j.id}">Upravit</button><button class="btn sm" data-bk-log="${j.id}">Záznam</button>
        <span class="spacer"></span><button class="btn sm danger" data-bk-del="${j.id}" ${j.running ? "disabled" : ""}>Smazat úlohu</button></div></div>`).join("")
      : `<div class="card empty">${emptyArt("drive", "Zatím žádná záloha. Snapshoty chrání proti smazání nebo přepsání souborů, ale ne proti poruše celého poolu – na to je záloha na jiný disk nebo NAS.")}</div>`}
    ${pr && (pr.outgoing.length || pr.incoming.length || pr.pending) ? pairCard(pr, b) : ""}
    ${(b.no_backup || []).length ? `<div class="card block" data-noi18n><div class="card-head"><h2>${tr("Záměrně nezálohované složky", "Folders not backed up on purpose")}</h2></div>
      <p class="muted">${tr("Přehled je nehlásí jako nezálohované (ani jejich podsložky).", "The Overview does not report them as not backed up (nor their subfolders).")}</p>
      <div class="bk-nb">${[...new Set(b.no_backup.map(n => n.split("/")[0]))].map(p => `<div class="bk-nbp"><b data-noi18n>${esc(PL(p))}</b></div>`
        + b.no_backup.filter(n => n.split("/")[0] === p).sort((x, y) => x.localeCompare(y, "cs")).map(n => `<div class="bk-nbi"><span class="shf">${ic("folder", "sm")}<span data-noi18n>${n.includes("/") ? esc(n.split("/").slice(1).join(" › ")) : `<i>${tr("celý pool", "whole pool")}</i>`}</span></span><button class="btn sm ghost" data-reback="${esc(n)}">${tr("Znovu upozorňovat", "Report again")}</button></div>`).join("")).join("")}</div></div>` : ""}
    <details class="card block bk-adv"><summary><h2 style="display:inline">Pokročilé – záloha na jiný server (SSH, rsync)</h2></summary>
      <p class="muted">Pro NAS nebo server, který není Holbox (Synology, QNAP, linuxový server…), nebo jiný NAS se ZFS bez párování. Na jiný Holbox použij raději <b>Jiný Holbox</b> nahoře – vše se nastaví samo.</p>
      <button class="btn" id="bkAdv">+ Nová záloha na server…</button>
      <h3 style="margin-top:16px">Klíč NASu pro zálohy přes síť</h3>
      ${b.pubkey ? `<p class="muted">Pro zálohu na jiný NAS nebo server přes SSH vlož tento veřejný klíč na cíli do souboru <code>~/.ssh/authorized_keys</code> uživatele, pod kterým se záloha přihlašuje (u jiného Holbox NAS: <code>/root/.ssh/authorized_keys</code>).</p>
        <textarea class="mono" readonly rows="3" id="bkKey">${esc(b.pubkey)}</textarea><button class="btn sm" id="bkCopy" style="margin-top:8px">Zkopírovat klíč</button>`
      : `<p class="muted">Pro zálohy na jiný NAS nebo server přes SSH si NAS vytvoří vlastní klíč (heslo se nikam neukládá).</p><button class="btn" id="bkKeyGen">Vytvořit klíč</button>`}</details>
    ${LANG === "en" ? HELP_BACKUP_EN : HELP_BACKUP}`;
  $$("[data-bk-new]").forEach(x => x.onclick = () => x.dataset.bkNew === "holbox" ? holboxWizard(b) : x.dataset.bkNew === "b2" ? cloudDialog(b) : backupDialog(b, { type: x.dataset.bkNew }));
  $$("[data-bk-cloud]").forEach(x => x.onclick = () => cloudBrowseDialog(b.jobs.find(j => j.id === x.dataset.bkCloud)));
  $$("[data-reback]").forEach(x => x.onclick = () => act(() => api("/api/protection/ignore", { method: "POST", body: { name: x.dataset.reback, ignore: false } }), tr("Přehled ji znovu bude hlídat", "The Overview watches it again")));
  $$("[data-cl-graph]").forEach(c => { const j = b.jobs.find(x => x.id === c.dataset.clGraph); if (j) drawCloudChart(c, j.cloud_hist || []); });
  $$("[data-cl-usage]").forEach(x => x.onclick = () => act(() => api(`/api/backup/${x.dataset.clUsage}/cloud`, { method: "POST", body: { action: "usage" } }), tr("Velikost zjištěna", "Size updated")));
  $("#bkAdv").onclick = () => backupDialog(b, { type: "rsync" }, null, true);
  if (pr) pairWire(pr, b);
  $("#bkKeyGen")?.addEventListener("click", () => act(() => api("/api/backup/key", { method: "POST", body: {} }), "Klíč vytvořen"));
  $("#bkCopy")?.addEventListener("click", () => { $("#bkKey").select(); navigator.clipboard?.writeText($("#bkKey").value).catch(() => document.execCommand("copy")); toast("Klíč zkopírován"); });
  $$("[data-bk-run]").forEach(x => x.onclick = () => { x.disabled = true; act(() => api(`/api/backup/${x.dataset.bkRun}/run`, { method: "POST", body: {} }), "Záloha spuštěna").finally(() => x.disabled = false); });
  $$("[data-bk-edit]").forEach(x => x.onclick = () => { const j = b.jobs.find(j => j.id === x.dataset.bkEdit); j.type === "b2" ? cloudDialog(b, j) : backupDialog(b, j); });
  $$("[data-bk-browse]").forEach(x => x.onclick = () => pairBrowseDialog("", b.jobs.find(j => j.id === x.dataset.bkBrowse)));
  $$("[data-bk-del]").forEach(x => x.onclick = () => { const j = b.jobs.find(j => j.id === x.dataset.bkDel);
    if (j.type === "b2") return cloudDeleteDialog(j);
    confirmBox("Smazat úlohu " + j.name, j.type === "b2" ? tr("Smaže se úloha i přístup k B2 uložený v tomto NASu. <b>Zálohy v cloudu zůstanou</b> – smazat je můžeš v Backblaze (bucket), obnovit pak se záchranným listem.", "The job and the B2 access stored in this NAS are deleted. <b>Backups in the cloud stay</b> – delete them in Backblaze (bucket), or restore them later with the rescue sheet.")
      : "Smaže se jen úloha. <b>Zálohy na cíli zůstanou</b> – smazat je můžeš ručně na cíli.", "Smazat úlohu",
      () => api("/api/backup", { method: "DELETE", body: { id: j.id } })); });
  $$("[data-bk-log]").forEach(x => x.onclick = async () => {
    const r = await api(`/api/backup/${x.dataset.bkLog}/log`).catch(e => ({ log: e.message }));
    const box = modal(`<h2>Záznam zálohy</h2><pre class="log">${esc(r.log || "Zatím prázdný.")}</pre><div class="modal-actions"><button class="btn primary" data-x>Zavřít</button></div>`, true);
    box.querySelector("[data-x]").onclick = closeModal; const pre = $("pre.log", box); pre.scrollTop = pre.scrollHeight;
  });
};
// ------------------------------------------------------------ Párování dvou Holboxů (karta na stránce Zálohování)
// přes co spojení jde: Tailscale (100.64.0.0/10, fd7a:115c:a1e0::/48), domácí síť (soukromé adresy), jinak internet
function pairVia(ip) {
  ip = String(ip || "").toLowerCase();
  if (!ip) return "";
  const m = ip.match(/^(\d+)\.(\d+)\./);
  if ((m && +m[1] === 100 && +m[2] >= 64 && +m[2] <= 127) || ip.startsWith("fd7a:115c:a1e0")) return "Tailscale";
  if ((m && (+m[1] === 10 || (+m[1] === 192 && +m[2] === 168) || (+m[1] === 172 && +m[2] >= 16 && +m[2] <= 31))) || /^f[cd]|^fe80/.test(ip)) return "LAN";
  return LANG === "en" ? "Internet" : "Internet";
}
const pairLine = (ip, live) => { const v = pairVia(ip);
  return `<span class="pair-line${live ? " live" : ""}"><i></i>${live ? `<span class="pk"></span><span class="pk"></span><span class="pk"></span>` : ""}${v ? `<b class="pair-via ${v === "Tailscale" ? "ts" : ""}" data-noi18n>${v}</b>` : ""}</span>`; };
function pairCard(pr, b) {
  const pend = pr.pending, me = `<span data-noi18n>${esc(b.host)}</span>`;
  const nas = (label, cls = "", role = "") => `<div class="pnas ${cls}"><span class="pnas-box">${ic("drive")}<span class="pnas-led"></span></span><span class="pnas-name">${label}</span><span class="pnas-role">${cls.includes("me") ? "tento NAS" : role}</span></div>`;
  // odsud jinam: spárované Holboxy + stav úloh, které na ně zálohují
  const outRows = pr.outgoing.map(p => {
    const jobs = b.jobs.filter(j => j.type === "ssh" && j.host === p.host);
    const last = jobs.map(j => j.state).filter(x => x && x.end).sort((x, y) => y.end - x.end)[0];
    const run = jobs.some(j => j.running), bad = jobs.some(j => j.state && j.state.result === "fail");
    const st = run ? `<span class="badge info">běží…</span>` : !jobs.length ? `<span class="badge warn">bez zálohy</span>`
      : bad ? `<span class="badge bad">chyba</span>` : last ? `<span class="badge ok">OK</span>` : `<span class="badge">zatím neproběhla</span>`;
    return `<div class="pair-row">
      <div class="pair-flow${run ? " live" : ""}">${nas(me, "me")}${pairLine(p.host, run)}${nas(`<span data-noi18n>${esc(p.name)}</span>`, "", "přijímá zálohy")}</div>
      <div class="pair-foot"><div class="pair-meta">${st}<span class="muted" ${jobs.length ? "data-noi18n" : ""}>${jobs.length ? (LANG === "en" ? `${jobs.length} job${jobs.length === 1 ? "" : "s"}${last ? ` · last ${dt(last.end)}` : ""}`
          : `${jobs.length} ${jobs.length === 1 ? "úloha" : jobs.length <= 4 ? "úlohy" : "úloh"}${last ? ` · poslední ${dt(last.end)}` : ""}`) : "zatím žádná úloha"}</span>
        <span class="muted" data-noi18n>${esc(p.host)}</span></div>
      <div class="pair-act"><button class="btn sm primary" data-pair-job="${esc(p.host)}">${jobs.length ? "+ Další záloha" : "Nastavit zálohu"}</button><button class="btn sm ghost" data-pair-out="${esc(p.host)}">Odebrat</button></div></div></div>`;
  }).join("");
  // odjinud sem: Holboxy, které sem zálohují
  const inRows = pr.incoming.map(p => `<div class="pair-row">
      <div class="pair-flow${p.receiving ? " live" : ""}">${nas(`<span data-noi18n>${esc(p.name)}</span>`, "", "posílá zálohy")}${pairLine(p.from, p.receiving)}${nas(me, "me")}</div>
      <div class="pair-foot"><div class="pair-meta">${p.receiving ? `<span class="badge info bk-running">přijímá se…</span>` : ""}${p.receiving && !p.last ? "" : p.last ? `<span class="badge ok">${bytes(p.used || 0)}</span><span class="muted" data-noi18n>${LANG === "en" ? "last backup" : "poslední záloha"} ${dt(p.last)}</span>` : `<span class="badge">čeká na první zálohu</span>`}
        <span class="muted" data-noi18n>${esc(DL(p.root))}</span></div>
      <div class="pair-act">${p.last ? `<button class="btn sm primary" data-pair-browse="${esc(p.name)}">Procházet a obnovit…</button>` : ""}<button class="btn sm ghost" data-pair-in="${esc(p.name)}">Zrušit párování</button></div></div></div>`).join("");
  const code = pend ? `<div class="pair-pending"><div><span class="muted">Párování čeká na druhý Holbox</span><span class="pair-code sm" data-noi18n>${esc(pend.code.replace(/(.{4})(?=.)/g, "$1-"))}</span></div>
      <button class="btn sm" id="pairShow">Zobrazit adresu a kód</button></div>` : "";
  return `<div class="card block pair-card" id="pairCard">
    <div class="card-head"><h2>${ic("share")} Spárované Holboxy</h2></div>
    <div class="pair-grid">
      ${outRows ? `<section class="pair-side">
        <div class="pair-hd"><b>Zálohuji na</b><small>tento NAS posílá zálohy na jiný Holbox</small></div>${outRows}</section>` : ""}
      ${inRows || code ? `<section class="pair-side">
        <div class="pair-hd"><b>Přijímám zálohy od</b><small>jiné Holboxy ukládají zálohy na tento NAS</small></div>${inRows}${code}</section>` : ""}
    </div>
    <p class="muted pair-note">${ic("shield", "sm")}Spárovaný Holbox smí na tento NAS jen ukládat zálohy – nic jiného tu nepřečte ani nezmění.</p>
  </div>`;
}
function pairWire(pr, b) {
  $$("[data-pair-job]").forEach(x => x.onclick = () => backupDialog(b, null, x.dataset.pairJob));
  $$("[data-pair-out]").forEach(x => x.onclick = () => confirmBox("Odebrat spárovaný Holbox", "Úlohy záloh na něj zůstanou, jen ho už nepůjde vybrat u nové zálohy. Zálohy na druhém Holboxu zůstanou.", "Odebrat",
    () => api("/api/pair/out", { method: "DELETE", body: { host: x.dataset.pairOut } })));
  $$("[data-pair-browse]").forEach(x => x.onclick = () => pairBrowseDialog(x.dataset.pairBrowse));
  $$("[data-pair-in]").forEach(x => x.onclick = () => {
    const p = pr.incoming.find(i => i.name === x.dataset.pairIn);
    const box = modal(`<h2>${LANG === "en" ? "Cancel pairing with Holbox" : "Zrušit párování s Holboxem"} <span data-noi18n>${esc(p.name)}</span></h2>
      <p>Tento Holbox sem už nebude moct zálohovat.</p>
      <label class="check"><input type="checkbox" id="piPurge"> <span class="ck"><span>Smazat i zálohy, které sem uložila</span><small class="hint" data-noi18n>${esc(DL(p.root))} · ${bytes(p.used || 0)}</small></span></label>
      <div class="err" id="piErr"></div>
      <div class="modal-actions"><button class="btn" data-x>Zpět</button><button class="btn danger solid" id="piOk">Zrušit párování</button></div>`);
    box.querySelector("[data-x]").onclick = closeModal;
    $("#piOk").onclick = async () => {
      try { await api("/api/pair/in", { method: "DELETE", body: { name: p.name, purge: $("#piPurge").checked } }); closeModal(); toast(LANG === "en" ? "Pairing cancelled" : "Párování zrušeno"); render(); }
      catch (e) { $("#piErr").textContent = e.message; }
    };
  });
  $("#pairShow")?.addEventListener("click", () => pairCodeDialog());
}
// Průvodce „Jiný Holbox“: na každém z obou Holboxů se zvolí, co dělá (posílá / přijímá)
function holboxWizard(b) {
  const box = modal(`<h2>Záloha na jiný Holbox</h2>
    <p>Potřebuješ dva Holboxy – <b>na každém otevři tohle okno</b> a zvol, co dělá. Spojí se jednorázovým kódem, přes domácí síť nebo přes Tailscale (i z jiného domu).</p>
    <div class="hw-choice">
      <button class="hw-opt" id="hwSend">${ic("drive")}<b>Tento Holbox bude zálohy posílat</b><small>má data, která chci zálohovat</small></button>
      <button class="hw-opt" id="hwRecv">${ic("shield")}<b>Tento Holbox bude zálohy přijímat</b><small>sem se budou ukládat zálohy druhého</small></button>
    </div>
    <ol class="pair-steps"><li><span>Na přijímajícím Holboxu zvol <b>přijímat</b> – ukáže kód</span></li><li><span>Na posílajícím zvol <b>posílat</b> a zadej kód</span></li><li><span>Vyber, co a kdy zálohovat – hotovo</span></li></ol>
    <div class="modal-actions"><button class="btn" data-x>Zavřít</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#hwSend").onclick = () => pairConnectDialog(b);
  $("#hwRecv").onclick = () => pairAcceptDialog(b);
}
// Procházet a obnovit: přijaté zálohy od spárovaného Holboxu (name), nebo záloha na USB disk / jiný pool (job).
// Verze se připojí jen pro čtení, po zavření se odpojí. U zálohy na disk jde soubor rovnou vrátit do původní složky.
async function pairBrowseDialog(name, job) {
  const en = LANG === "en", J = job ? `/api/backup/${job.id}` : "";
  const box = modal((job ? `<h2>${en ? "Backup" : "Záloha"} „<span data-noi18n>${esc(job.name)}</span>“</h2>
    <p class="muted" data-noi18n>${en ? "Choose a folder and a version. <b>Restore</b> puts a file or folder back to its original place – if something with the same name is there, the restored copy gets “(obnoveno …)” in its name, nothing is overwritten. You can also download files to your computer. The backup itself does not change."
      : "Vyber složku a verzi. <b>Obnovit</b> vrátí soubor nebo složku na původní místo – když tam už něco se stejným jménem je, obnovená kopie dostane do názvu „(obnoveno …)“, nic se nepřepíše. Soubory si můžeš i stáhnout do počítače. Záloha se tím nijak nezmění."}</p>`
    : `<h2>Zálohy od Holboxu <span data-noi18n>${esc(name)}</span></h2>
    <p class="muted">Vyber složku a verzi. Soubory nebo celou složku (ZIP) si stáhneš do počítače a pak je vrátíš, kam potřebuješ – třeba do sdílené složky Holboxu, odkud záloha přišla. Záloha se tím nijak nezmění.</p>`) + `
    <div class="form-grid"><label>Složka<select id="pvDs"></select></label><label>Verze<select id="pvSnap"></select></label></div>
    <div class="row" style="margin-top:10px"><button class="btn primary" id="pvOpen">Otevřít</button><span class="muted" id="pvMsg"></span><span class="spacer"></span><button class="btn sm danger hidden" id="pvDrop">Smazat tyto starší verze…</button></div>
    <div id="pvList" class="pv-list"></div>
    <div class="err" id="pvErr"></div>
    <div class="modal-actions"><button class="btn primary" data-x>Zavřít</button></div>`, true);
  // odpojit verzi (a odpojitelný disk) při každém zavření – tlačítkem, Esc i klikem vedle okna
  box._onClose = () => (job ? api(J + "/view", { method: "POST", body: { action: "close" } }) : api("/api/pair/in/close", { method: "POST", body: {} })).catch(() => { });
  box.querySelector("[data-x]").onclick = closeModal;
  let v;
  try { v = await api(job ? J + "/versions" : "/api/pair/in/versions?name=" + encodeURIComponent(name)); } catch (e) { $("#pvErr").textContent = e.message; return; }
  if (job && !v.attached) {
    $("#pvOpen").textContent = en ? "Connect the disk" : "Připojit disk";
    $("#pvMsg").textContent = v.present ? (en ? "The backup disk is plugged in but disconnected (it disconnects after each backup)." : "Disk se zálohou je zapojený, ale odpojený (po záloze se odpojuje).")
      : (en ? "Plug in the backup disk first." : "Nejdřív zapoj disk se zálohou.");
    $("#pvDs").closest(".form-grid").classList.add("hidden");
    $("#pvOpen").onclick = async () => { $("#pvOpen").disabled = true; $("#pvErr").textContent = "";
      try { await api(J + "/view", { method: "POST", body: { action: "attach" } }); box._onClose = null; closeModal(); pairBrowseDialog(name, job); }
      catch (e) { $("#pvErr").textContent = e.message; $("#pvOpen").disabled = false; } };
    return;
  }
  if (!v.folders.length) { $("#pvMsg").textContent = LANG === "en" ? "No backup has arrived yet." : "Zatím sem nepřišla žádná záloha."; $("#pvOpen").disabled = true; return; }
  const old = f => /-pred-navratem-\d{8}-\d{6}$/.test(f.ds);
  const lbl = f => { if (job) return DL(f.orig); const m = f.label.match(/^(.*)-pred-navratem-(\d{4})(\d{2})(\d{2})-\d{6}$/);
    const base = (m ? m[1] : f.label).replace(/^([^_/]+)_/, "$1/").split("/").join(" / ");
    return m ? base + (LANG === "en" ? ` – older versions from before the rollback (${+m[4]}. ${+m[3]}. ${m[2]})` : ` – starší verze před návratem (${+m[4]}. ${+m[3]}. ${m[2]})`) : base; };
  $("#pvDs").innerHTML = v.folders.map((f, i) => `<option value="${i}" ${f.locked ? "disabled" : ""}>${esc(lbl(f))}${f.locked ? (LANG === "en" ? " – encrypted" : " – šifrovaná") : ""}</option>`).join("");
  const firstOk = v.folders.findIndex(f => !f.locked);
  if (firstOk >= 0) $("#pvDs").value = String(firstOk);
  const fillSnap = () => { const f = v.folders[+$("#pvDs").value];
    $("#pvSnap").innerHTML = f.versions.map((x, i) => `<option value="${esc(x.snap)}" data-noi18n>${dt(x.t)} · ${bytes(x.size)}${i === 0 ? (LANG === "en" ? " (latest)" : " (nejnovější)") : ""}</option>`).join(""); };
  const dropSync = () => $("#pvDrop").classList.toggle("hidden", !!job || !old(v.folders[+$("#pvDs").value]));
  $("#pvDs").onchange = () => { fillSnap(); dropSync(); }; fillSnap(); dropSync();
  $("#pvDrop").onclick = () => { const f = v.folders[+$("#pvDs").value];
    confirmBox(LANG === "en" ? "Delete older versions" : "Smazat starší verze",
      LANG === "en" ? `<b>${esc(lbl(f))}</b><br><br>These versions were set aside when the folder on Holbox <b>${esc(name)}</b> was rolled back to an older snapshot. Delete them only if nothing in them is needed.`
        : `<b>${esc(lbl(f))}</b><br><br>Tyto verze se odložily, když se složka na Holboxu <b>${esc(name)}</b> vrátila ke staršímu snapshotu. Mohou obsahovat i to, co návrat zahodil – smaž je, jen když z nich nic nepotřebuješ.`,
      LANG === "en" ? "Delete" : "Smazat", async () => {
        await api("/api/pair/in/drop", { method: "POST", body: { name, ds: f.ds } });
        toast(LANG === "en" ? "Older versions deleted" : "Starší verze smazány"); }); };
  if (firstOk < 0) { $("#pvOpen").disabled = true; $("#pvMsg").textContent = LANG === "en" ? "Encrypted backups can only be opened on the Holbox they came from." : "Šifrované zálohy jde otevřít jen na Holboxu, odkud přišly."; }
  let vid = "", label = "", cur = null;
  const childOf = path => cur && v.folders.find(f => f.ds === cur.ds + "/" + path);
  const dl = path => `/api/pair/in/download?id=${vid}&path=${encodeURIComponent(path)}&label=${encodeURIComponent(label)}`;
  const show = async path => {
    $("#pvErr").textContent = "";
    let r; try { r = await api(`/api/pair/in/browse?id=${vid}&path=${encodeURIComponent(path)}`); } catch (e) { $("#pvErr").textContent = e.message; return; }
    const parts = r.path ? r.path.split("/") : [];
    const crumbs = [`<a href="#" data-pv="">${esc(lbl(cur))}</a>`].concat(parts.map((x, i) => `<a href="#" data-pv="${esc(parts.slice(0, i + 1).join("/"))}">${esc(x)}</a>`)).join(" / ");
    const join = n => (r.path ? r.path + "/" : "") + n;
    $("#pvList").innerHTML = `<div class="row pv-head"><span class="pv-crumbs" data-noi18n>${crumbs}</span><span class="spacer"></span>
        <a class="btn sm" href="${dl(r.path)}" download>Stáhnout tuto složku (ZIP)</a></div>
      <div class="table-wrap"><table><thead><tr><th>Název</th><th class="num">Velikost</th><th>Změněno</th><th></th></tr></thead><tbody>
      ${r.items.map(i => `<tr><td data-noi18n>${i.dir ? (childOf(join(i.name)) ? `<a href="#" data-pv-ds="${esc(childOf(join(i.name)).ds)}">📁 ${esc(i.name)}</a>` : `<a href="#" data-pv="${esc(join(i.name))}">📁 ${esc(i.name)}</a>`) : esc(i.name)}</td>
        <td class="num" data-noi18n>${i.dir ? "" : bytes(i.size)}</td><td data-noi18n>${dt(i.mtime)}</td>
        <td class="actions">${i.dir && childOf(join(i.name)) ? "" : `${job && cur.orig_exists ? `<button class="btn sm" data-pv-rs="${esc(join(i.name))}">${en ? "Restore" : "Obnovit"}</button>` : ""}<a class="btn sm ghost" href="${dl(join(i.name))}" download>${i.dir ? "ZIP" : "Stáhnout"}</a>`}</td></tr>`).join("") || `<tr><td colspan="4" class="muted">Prázdná složka</td></tr>`}
      </tbody></table></div>${r.truncated ? `<p class="muted">Zobrazeno prvních 5000 položek.</p>` : ""}`;
    $$("[data-pv]", box).forEach(a => a.onclick = e => { e.preventDefault(); show(a.dataset.pv); });
    $$("[data-pv-rs]", box).forEach(b => b.onclick = async () => { b.disabled = true; $("#pvErr").textContent = "";
      try { const x = await api(J + "/view", { method: "POST", body: { action: "restore", view: vid, path: b.dataset.pvRs } });
        toast((en ? "Restored: " : "Obnoveno: ") + x.dst); b.textContent = "✓"; }
      catch (e) { $("#pvErr").textContent = e.message; b.disabled = false; } });
    $$("[data-pv-ds]", box).forEach(a => a.onclick = e => { e.preventDefault();
      const i = v.folders.findIndex(f => f.ds === a.dataset.pvDs), tag = $("#pvSnap").value.split("@")[1];
      $("#pvDs").value = String(i); fillSnap();
      const same = v.folders[i].versions.find(x => x.snap.split("@")[1] === tag);
      if (same) $("#pvSnap").value = same.snap;
      $("#pvOpen").click(); });
  };
  $("#pvOpen").onclick = async () => {
    const f = v.folders[+$("#pvDs").value], snap = $("#pvSnap").value, ok = $("#pvOpen");
    ok.disabled = true;
    try { vid = (await (job ? api(J + "/view", { method: "POST", body: { action: "open", snap } }) : api("/api/pair/in/open", { method: "POST", body: { name, snap } }))).id; cur = f;
      label = lbl(f).replace(/ \/ /g, "_"); await show("");
      if (job && !f.orig_exists) $("#pvMsg").textContent = en ? "The original folder no longer exists – download the files." : "Původní složka už neexistuje – soubory si stáhni."; }
    catch (e) { $("#pvErr").textContent = e.message; }
    ok.disabled = false;
  };
}
function pairAcceptDialog(b) {
  const box = modal(`<h2>Přijímat zálohy z jiného Holboxu</h2>
    <p>Vytvoří se jednorázový kód (platí 15 minut). Zadáš ho na druhém Holboxu: <b>Zálohování → Jiný Holbox → posílat</b>.</p>
    <label>Kam ukládat její zálohy (pool)<select id="paPool">${b.pools.map(p => `<option value="${esc(p)}">${esc(PL(p))}</option>`).join("")}</select></label>
    <div class="err" id="paErr"></div>
    <div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="paOk" ${b.pools.length ? "" : "disabled"}>Vytvořit kód</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#paOk").onclick = async () => {
    try { await api("/api/pair/code", { method: "POST", body: { pool: $("#paPool").value } }); pairCodeDialog(); }
    catch (e) { $("#paErr").textContent = e.message; }
  };
}
async function pairCodeDialog() {
  const pr = await api("/api/pair").catch(e => (toast(e.message, true), null));
  if (!pr || !pr.pending) { closeModal(); render(); return; }
  const before = pr.incoming.length, p = pr.pending;
  const addr = pr.addresses.map(a => `<li><b data-noi18n>${esc(a.addr)}</b> <span class="muted">${a.kind === "tailscale" ? "odkudkoli (Tailscale)" : "jen z domácí sítě"}</span></li>`).join("");
  const box = modal(`<h2>Párovací kód</h2>
    <p>Na druhém Holboxu otevři <b>Zálohování → Jiný Holbox → posílat</b> a zadej:</p>
    <dl class="kv"><dt>Adresa tohoto Holboxu</dt><dd><ul class="plain">${addr || "<li>–</li>"}</ul></dd><dt>Kód</dt><dd><span class="pair-code" data-noi18n>${esc(p.code.replace(/(.{4})(?=.)/g, "$1-"))}</span></dd>
      <dt>Platí ještě</dt><dd id="pcLeft"></dd></dl>
    <p class="muted" id="pcState">Čekám na druhý Holbox…</p>
    <div class="modal-actions"><button class="btn danger" id="pcCancel">Zrušit párování</button><button class="btn primary" data-x>Zavřít</button></div>`);
  const mid = box.dataset.mid;
  box.querySelector("[data-x]").onclick = () => { closeModal(); render(); };
  $("#pcCancel").onclick = async () => { await api("/api/pair/code", { method: "DELETE" }).catch(() => { }); closeModal(); render(); };
  const tick = async () => {
    if (!$("#pcLeft") || box.dataset.mid !== mid || $("#modal").classList.contains("hidden")) return;
    const left = p.exp - Math.floor(Date.now() / 1000);
    $("#pcLeft").textContent = left > 0 ? `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")} min` : (LANG === "en" ? "expired" : "vypršel");
    const x = await api("/api/pair").catch(() => null);
    if (x && !x.pending) {
      if (x.incoming.length > before || x.incoming.some(i => !pr.incoming.find(o => o.name === i.name && o.key === i.key))) {
        const n = x.incoming[x.incoming.length - 1];
        $("#pcState").innerHTML = `<span class="t-ok" data-noi18n>✓ ${LANG === "en" ? "Paired with Holbox" : "Spárováno s Holboxem"} <b>${esc(n.name)}</b> – ${LANG === "en" ? "now choose on it what and when to back up. Its backups will be stored in" : "teď na něm vyber, co a kdy zálohovat. Zálohy se budou ukládat do"} ${esc(DL(n.root))}.</span>`;
      } else $("#pcState").textContent = LANG === "en" ? "The code is no longer valid (expired or too many wrong attempts)." : "Kód už neplatí (vypršel nebo bylo moc chybných pokusů).";
      $("#pcCancel").remove(); return;
    }
    setTimeout(tick, 2000);
  };
  tick();
}
async function pairConnectDialog(b) {
  const box = modal(`<h2>Posílat zálohy na jiný Holbox</h2>
    <p>Na druhém Holboxu nejdřív otevři <b>Zálohování → Jiný Holbox → přijímat</b> – ukáže adresu a kód.</p>
    <div id="pcFound" class="muted">${LANG === "en" ? "Looking for other Holboxes in Tailscale…" : "Hledám v Tailscale další Holboxy…"}</div>
    <label style="margin-top:10px">Adresa druhého Holboxu<input id="pcHost" placeholder="např. 192.168.1.60 (doma) nebo 100.101.102.103 (Tailscale)" autocomplete="off"></label>
    <label style="margin-top:10px">Kód<input id="pcCode" placeholder="XXXX-XXXX-XXXX" autocomplete="off" maxlength="16" style="text-transform:uppercase;letter-spacing:2px"></label>
    <div class="err" id="pcErr"></div>
    <div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="pcOk">Spárovat</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  const mid = box.dataset.mid;
  const find = async () => {
    $("#pcFound").innerHTML = LANG === "en" ? "Looking for other Holboxes in Tailscale…" : "Hledám v Tailscale další Holboxy…";
    const c = await api("/api/pair/candidates").catch(() => null);
    if (box.dataset.mid !== mid || !$("#pcFound")) return;
    const list = c ? c.candidates : [];
    if (list.length) {
      const wt = LANG === "en" ? " – waiting for pairing" : " – čeká na spárování";
      $("#pcFound").innerHTML = `<label>${LANG === "en" ? "Holbox in your Tailscale" : "Holbox ve tvém Tailscale"}<select id="pcPeer">${list.map(p => `<option value="${esc(p.ip)}" data-noi18n>${esc(p.name)} (${esc(p.ip)})${p.waiting ? wt : ""}</option>`).join("")}</select></label>`;
      $("#pcHost").value = list[0].ip;
      $("#pcPeer").onchange = e => { $("#pcHost").value = e.target.value; };
    } else {
      $("#pcFound").innerHTML = `<span>${c && c.tailscale ? (LANG === "en" ? "No other Holbox was found in Tailscale – enter the address shown on the other Holbox." : "V Tailscale jsem jiný Holbox nenašel – zadej adresu, kterou ukazuje druhý Holbox.")
        : (LANG === "en" ? "Enter the address shown on the other Holbox." : "Zadej adresu, kterou ukazuje druhý Holbox.")}</span> ${c && c.tailscale ? `<button class="btn sm" type="button" id="pcAgain">${LANG === "en" ? "Search again" : "Hledat znovu"}</button>` : ""}`;
      $("#pcAgain")?.addEventListener("click", find);
    }
  };
  find();
  $("#pcOk").onclick = async () => {
    const ok = $("#pcOk"); ok.disabled = true; ok.textContent = LANG === "en" ? "pairing…" : "páruji…";
    try {
      const r = await api("/api/pair/connect", { method: "POST", body: { host: $("#pcHost").value.trim(), code: $("#pcCode").value } });
      if (r.moved) {                                  // stejný Holbox jinou cestou – stávající zálohy pokračují, nová úloha netřeba
        closeModal(); render();
        toast(LANG === "en" ? `Holbox ${r.name}: ${r.moved} backup job(s) now go via ${pairVia(r.host)}` : `Holbox ${r.name}: zálohy (${r.moved}) teď jdou přes ${pairVia(r.host)} – pokračují do stejné složky`);
        return;
      }
      toast(LANG === "en" ? `Paired with ${r.name}` : `Spárováno s Holboxem ${r.name}`);
      Object.assign(b, await api("/api/backup")); b.pairs = (await api("/api/pair")).outgoing;
      backupDialog(b, null, r.host);
    } catch (e) { $("#pcErr").textContent = e.message; ok.disabled = false; ok.textContent = LANG === "en" ? "Pair" : "Spárovat"; }
  };
}
function backupDialog(b, j, pairHost, adv) {
  const pairs = b.pairs || [];
  j = j || (pairHost ? { type: "ssh", host: pairHost } : null);
  const isPair = !!(j && j.type === "ssh" && pairs.some(p => p.host === j.host));
  adv = adv || !!(j && (j.type === "rsync" || (j.type === "ssh" && !isPair)));
  const firstRun = !!(pairHost && !(j && j.id));
  const fromTile = !!(j && !j.id && !pairHost && (j.type === "local" || j.type === "ntfs"));
  if (fromTile && j.detach === undefined) j.detach = j.type === "local";
  // pooly, kam už zálohuje jiná úloha (USB disk se zálohou), se samy zálohovat nenabízejí
  const bkPools = new Set((b.jobs || []).filter(x => x.type === "local" && x.id !== (j && j.id)).map(x => x.target_pool));
  const srcList = b.datasets.filter(d => !bkPools.has(d.split("/")[0]) || (j && j.source === d));
  j = j && j.id ? j : Object.assign({ name: "", source: srcList.find(d => !d.includes("/")) || srcList[0] || "", type: "local", target_pool: "", target_dataset: "", host: "", port: 22, user: "root",
    path: "", schedule: { kind: "daily", time: "02:00", dow: 6 }, keep: 7, enabled: true, notify_ok: false, detach: false, on_connect: false, ntfs_uuid: "" }, j || {});
  const nd = b.ntfs_disks || [];
  const diskName = d => `${esc(d.model || d.dev.replace("/dev/", ""))} · ${bytes(d.size)}${d.usb ? " · USB" : ""} <span class="muted">(${esc(d.dev.replace("/dev/", ""))})</span>`;
  const opt = (v, t, sel) => `<option value="${esc(v)}" ${v === sel ? "selected" : ""}>${t}</option>`;
  const box = modal(`<h2>${j.id ? "Upravit zálohu" : "Nová záloha"}</h2>
    <div class="form-grid">
      <label class="full">Název<input id="bName" value="${esc(j.name)}" maxlength="60" placeholder="např. Fotky na USB disk"></label>
      <label class="full">Co zálohovat (pool nebo složka)<select id="bSrc" ${j.id ? "disabled" : ""}>${srcList.map(d => opt(d, esc(DL(d)), j.source)).join("")}</select></label>
      <div class="full notice warn hidden" id="bDup"></div>
      <div class="full ${fromTile ? "hidden" : ""}"><span class="muted">Kam</span>
        <label class="check"><input type="radio" name="bType" value="local" ${j.type === "local" ? "checked" : ""}> Jiný pool v tomto NASu (např. USB disk)</label>
        <label class="check"><input type="radio" name="bType" value="ntfs" ${j.type === "ntfs" ? "checked" : ""}> Externí disk s NTFS – čitelný ve Windows</label>
        ${pairs.length ? `<label class="check"><input type="radio" name="bType" value="holbox" ${isPair ? "checked" : ""}> Spárovaný Holbox</label>` : ""}
        ${adv ? `<label class="check"><input type="radio" name="bType" value="ssh" ${j.type === "ssh" && !isPair ? "checked" : ""}> Jiný NAS se ZFS – přes SSH (ručně)</label>
        <label class="check"><input type="radio" name="bType" value="rsync" ${j.type === "rsync" ? "checked" : ""}> Libovolný server / NAS přes rsync (SSH)</label>` : ""}</div>
      <label class="t-ntfs full">Disk s NTFS<select id="bNtfs">${nd.flatMap(d => d.parts.map(x => opt(x.uuid, `${esc(x.label || "bez názvu")} – ${esc(d.model || d.dev.replace("/dev/", ""))} · ${bytes(x.size)}`, j.ntfs_uuid))).join("")}${j.ntfs_uuid && !nd.some(d => d.parts.some(x => x.uuid === j.ntfs_uuid)) ? opt(j.ntfs_uuid, `${esc(j.ntfs_label || "disk")} (teď nezapojený)`, j.ntfs_uuid) : ""}${!nd.some(d => d.parts.length) && !j.ntfs_uuid ? `<option value="">žádný disk s NTFS – zapoj ho, nebo naformátuj disk níže</option>` : ""}</select></label>
      <div class="t-ntfs full">${nd.filter(d => !d.parts.length).length ? `<span class="muted">Disky bez NTFS (formátování smaže vše, co na nich je):</span>
        ${nd.filter(d => !d.parts.length).map(d => `<div class="row" style="margin-top:6px"><span>${diskName(d)}</span><span class="spacer"></span>${d.zfs ? `<span class="muted">má štítek ZFS – nejdřív ho vymaž v Úložišti</span>` : `<button class="btn sm danger" type="button" data-bfmt="${esc(d.dev)}">Naformátovat na NTFS…</button>`}</div>`).join("")}`
        : `<span class="muted">Na disk se uloží složka <code>Holbox-zaloha</code> a v ní jedna složka na každou zálohu. Ostatní data na disku zůstanou.</span>`}</div>
      <label class="t-local t-haspool">Cílový pool (disk se zálohou)<select id="bPool"></select></label>
      <div class="t-local t-nopool full"><span class="muted">Disk pro zálohy zatím není připravený. Zapoj USB disk a připrav ho tady – jednou, pak už jen zálohuje.</span>
        ${nd.length ? nd.map(d => `<div class="row" style="margin-top:6px"><span>${diskName(d)}</span><span class="spacer"></span>${d.zfs
          ? `<a class="btn sm" href="#storage" data-x2>Má na sobě pool – připojit v Úložišti</a>`
          : `<button class="btn sm primary" type="button" data-bprep="${esc(d.dev)}">Připravit pro zálohy…</button>`}</div>`).join("")
          : `<div class="row" style="margin-top:6px"><span class="muted">Žádný volný disk – zapoj USB disk a klikni</span><button class="btn sm" type="button" id="bRescan">Znovu hledat</button></div>`}</div>
      <label class="t-local t-haspool">Cílová složka (nepovinné)<input id="bTds" value="${esc(j.type === "local" ? j.target_dataset || "" : "")}" placeholder="automaticky"></label>
      ${pairs.length ? `<label class="t-pair full">Holbox<select id="bPair">${pairs.map(p => opt(p.host, esc(p.name), j.type === "ssh" ? j.host : "")).join("")}</select></label>` : ""}
      <label class="t-net">Adresa cíle<input id="bHost" value="${esc(j.host || "")}" placeholder="192.168.1.50"></label>
      <label class="t-net">Uživatel / port<span class="row" style="gap:6px"><input id="bUser" value="${esc(j.user || "root")}" style="flex:2"><input id="bPort" value="${esc(j.port || 22)}" style="flex:1" inputmode="numeric"></span></label>
      <label class="t-ssh full">Cílová složka na druhém NASu<input id="bRds" value="${esc(j.type === "ssh" ? j.target_dataset : "")}" placeholder="POOL1/zaloha-${esc(b.host)}"></label>
      <label class="t-rsync full">Cílová cesta na serveru<input id="bPath" value="${esc(j.path || "")}" placeholder="/volume1/zaloha/${esc(b.host)}"></label>
      <div class="t-net full row"><button class="btn sm" id="bTest" type="button">Otestovat spojení</button><span class="muted" id="bTestRes"></span></div>
      <label>Kdy<select id="bKind">${opt("daily", "denně", j.schedule.kind)}${opt("weekly", "jednou týdně", j.schedule.kind)}${opt("manual", "jen ručně", j.schedule.kind)}</select></label>
      <label class="s-time">Čas<input id="bTime" type="time" value="${esc(j.schedule.time)}"></label>
      <label class="s-dow">Den<select id="bDow">${DOW.map((d, i) => opt(String(i), d, String(j.schedule.dow))).join("")}</select></label>
      <label class="t-ver">Ponechat verzí na cíli<input id="bKeep" type="number" min="1" max="365" value="${esc(j.keep)}"></label>
      <label class="check full t-detach"><input type="checkbox" id="bDetach" ${j.detach ? "checked" : ""}> <span class="ck"><span>Po záloze disk odpojit</span><small class="hint">Pak ho můžeš vytáhnout. Před zálohou se sám připojí; chybí-li, záloha počká na jeho zapojení.</small></span></label>
      <label class="check full t-detach"><input type="checkbox" id="bOnConn" ${j.on_connect ? "checked" : ""}> Zálohovat hned po zapojení disku (navíc k plánu)</label>
      <label class="check full"><input type="checkbox" id="bNotify" ${j.notify_ok ? "checked" : ""}> Upozornit i na úspěšnou zálohu (chyba se hlásí vždy)</label>
      <label class="check full"><input type="checkbox" id="bEn" ${j.enabled ? "checked" : ""}> ${tr("Zálohovat podle plánu (úloha zapnutá)", "Back up on schedule (job enabled)")}</label>
    </div>
    <div class="err" id="bErr"></div>
    <div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="bOk">${firstRun ? "Uložit a spustit první zálohu" : "Uložit"}</button></div>`, true);
  box.querySelector("[data-x]").onclick = closeModal;
  if (!$("input[name=bType]:checked", box)) $("input[name=bType]", box).checked = true;
  const radio = () => $("input[name=bType]:checked", box).value;
  const type = () => radio() === "holbox" ? "ssh" : radio();
  const sync = () => {
    const t = type(), src = $("#bSrc").value.split("/")[0], k = $("#bKind").value, hb = radio() === "holbox";
    $$(".t-local", box).forEach(e => e.style.display = t === "local" ? "" : "none");
    $$(".t-pair", box).forEach(e => e.style.display = hb ? "" : "none");
    $$(".t-net", box).forEach(e => e.style.display = (t === "ssh" && !hb) || t === "rsync" ? "" : "none");
    $$(".t-ntfs", box).forEach(e => e.style.display = t === "ntfs" ? "" : "none");
    $$(".t-detach", box).forEach(e => e.style.display = t === "local" || t === "ntfs" ? "" : "none");
    $$(".t-ssh", box).forEach(e => e.style.display = t === "ssh" && !hb ? "" : "none");
    $$(".t-rsync", box).forEach(e => e.style.display = t === "rsync" ? "" : "none");
    $$(".t-ver", box).forEach(e => e.style.display = t !== "rsync" ? "" : "none");
    $$(".s-time", box).forEach(e => e.style.display = k !== "manual" ? "" : "none");
    $$(".s-dow", box).forEach(e => e.style.display = k === "weekly" ? "" : "none");
    const pools = [...new Set([...b.pools, ...(j.target_pool ? [j.target_pool] : [])])].filter(p => p !== src), cur = $("#bPool").value || j.target_pool;
    $("#bPool").innerHTML = pools.length ? pools.map(p => opt(p, esc(PL(p)), cur)).join("") : `<option value="">žádný jiný pool</option>`;
    $$(".t-haspool", box).forEach(e => e.style.display = t === "local" && pools.length ? "" : "none");
    $$("#bSrc option", box).forEach(o => o.hidden = t === "local" && o.value.split("/")[0] === $("#bPool").value && o.value !== j.source);
    $$(".t-nopool", box).forEach(e => e.style.display = t === "local" && !pools.length ? "" : "none");
  };
  // spárovaný Holbox: adresa, uživatel a cílová složka (přidělená při párování) se vyplní samy
  // už zálohované na zvolený Holbox: stejná složka, nebo překryv (celý pool ↔ jeho složka) – hned v okně, ne až po Uložit
  const destOf = h => { const x = pairs.find(q => q.host === h); return x ? x.name + "|" + x.root : h; };
  const clash = (src, p) => (b.jobs || []).find(x => x.id !== j.id && x.type === "ssh" && destOf(x.host) === destOf(p.host)
    && (x.source === src || x.source.startsWith(src + "/") || src.startsWith(x.source + "/")));
  const dupCheck = () => {
    const sel = $("#bPair"), p = sel && radio() === "holbox" ? pairs.find(x => x.host === sel.value) : null;
    const src = $("#bSrc").value, c = p && clash(src, p);
    $$("#bSrc option", box).forEach(o => { const cc = p && clash(o.value, p);
      o.textContent = DL(o.value) + (!cc ? "" : cc.source === o.value ? (LANG === "en" ? " – already backed up to " : " – už se zálohuje na ") + p.name
        : (LANG === "en" ? " – partly backed up to " : " – částečně už se zálohuje na ") + p.name); });
    $("#bDup").classList.toggle("hidden", !c);
    if (c) $("#bDup").innerHTML = (c.source === src ? (LANG === "en" ? `This folder is already backed up to Holbox <b>${esc(p.name)}</b>` : `Tahle složka se už zálohuje na Holbox <b>${esc(p.name)}</b>`)
      : src.startsWith(c.source + "/") ? (LANG === "en" ? `This folder is already part of the backup of <b>${esc(DL(c.source))}</b> to Holbox <b>${esc(p.name)}</b>` : `Tahle složka už je součástí zálohy <b>${esc(DL(c.source))}</b> na Holbox <b>${esc(p.name)}</b>`)
      : (LANG === "en" ? `Its folder <b>${esc(DL(c.source))}</b> is already backed up to Holbox <b>${esc(p.name)}</b> – it would be stored twice` : `Její složka <b>${esc(DL(c.source))}</b> se už zálohuje na Holbox <b>${esc(p.name)}</b> – data by tam byla dvakrát`))
      + ` <span class="muted">(${LANG === "en" ? "job" : "úloha"} „${esc(c.name)}“)</span>`;
    $("#bOk").disabled = !!c;
  };
  const pairSync = () => {
    setTimeout(dupCheck);
    const sel = $("#bPair"), p = sel && radio() === "holbox" ? pairs.find(x => x.host === sel.value) : null;
    if (!p) { if (radio() === "ssh" && pairs.some(x => x.host === $("#bHost").value)) { $("#bHost").value = ""; $("#bRds").value = ""; } return; }
    $("#bHost").value = p.host; $("#bUser").value = "root"; $("#bPort").value = 22;
    $("#bRds").value = `${p.root}/${$("#bSrc").value.replace(/\//g, "_")}`;
    if (!$("#bName").value || $("#bName").dataset.auto) { $("#bName").value = `${DL($("#bSrc").value)} → ${p.name}`; $("#bName").dataset.auto = "1"; }
  };
  $("#bName").addEventListener("input", () => delete $("#bName").dataset.auto);
  $$("input[name=bType]", box).forEach(r => r.onchange = () => { sync(); pairSync(); }); $("#bSrc").onchange = () => { sync(); pairSync(); }; $("#bKind").onchange = sync; sync();
  if ($("#bPair")) { $("#bPair").onchange = pairSync; if (!j.id) pairSync(); }
  const body = () => ({ id: j.id, name: $("#bName").value, source: $("#bSrc").value, type: type(), target_pool: $("#bPool").value,
    target_dataset: type() === "ssh" ? $("#bRds").value : $("#bTds").value, host: $("#bHost").value, user: $("#bUser").value, port: $("#bPort").value,
    path: $("#bPath").value, schedule: { kind: $("#bKind").value, time: $("#bTime").value, dow: $("#bDow").value }, keep: $("#bKeep").value,
    notify_ok: $("#bNotify").checked, enabled: $("#bEn").checked, ntfs_uuid: $("#bNtfs").value, detach: $("#bDetach").checked, on_connect: $("#bOnConn").checked });
  $$("[data-bfmt]", box).forEach(x => x.onclick = () => {
    const dev = x.dataset.bfmt, d = nd.find(y => y.dev === dev), keep = body(), name = dev.replace("/dev/", "");
    const fb = modal(`<h2>Naformátovat disk na NTFS</h2><p>${diskName(d)}</p>
      <p>Disk dostane jeden oddíl NTFS, který přečte každý počítač s Windows. <b>Všechno, co na disku teď je, se smaže.</b></p>
      <label>Název disku (ve Windows)<input id="fLbl" value="HOLBOX-ZALOHA" maxlength="32"></label>
      <label>Pro potvrzení napiš <b>${esc(name)}</b><input id="fCfm" autocomplete="off"></label>
      <div class="err" id="fErr"></div>
      <div class="modal-actions"><button class="btn" data-x>Zpět</button><button class="btn danger solid" id="fOk">Naformátovat</button></div>`);
    const back = uuid => backupDialog(b, { ...j, ...keep, id: j.id, schedule: keep.schedule, ...(uuid ? { ntfs_uuid: uuid } : {}) });
    fb.querySelector("[data-x]").onclick = () => back();
    fb.querySelector("#fOk").onclick = async () => {
      const ok = fb.querySelector("#fOk"); ok.disabled = true; ok.textContent = "formátuji…";
      try { const r = await api("/api/backup/ntfs-format", { method: "POST", body: { dev, confirm: $("#fCfm").value, label: $("#fLbl").value } });
        toast("Disk naformátován na NTFS"); Object.assign(b, await api("/api/backup")); back(r.uuid); }
      catch (e) { $("#fErr").textContent = e.message; ok.disabled = false; ok.textContent = "Naformátovat"; }
    };
  });
  // USB disk pro zálohy: smazat ho a vytvořit na něm pool „zaloha“ (jeden disk) – pak se rovnou vybere jako cíl
  $$("[data-x2]", box).forEach(a => a.onclick = () => closeModal());
  $("#bRescan")?.addEventListener("click", async () => { Object.assign(b, await api("/api/backup")); backupDialog(b, { ...j, ...body(), id: j.id }); });
  $$("[data-bprep]", box).forEach(x => x.onclick = () => {
    const dev = x.dataset.bprep, d = nd.find(y => y.dev === dev), keep = body(), dn = dev.replace("/dev/", "");
    let pn = "zaloha"; for (let i = 2; b.pools.includes(pn); i++) pn = "zaloha" + i;
    const fb = modal(`<h2>Připravit disk pro zálohy</h2><p>${diskName(d)}</p>
      <p>Na disku se vytvoří úložiště pro zálohy Holboxu (pool <b>${esc(pn)}</b>). <b>Všechno, co na disku teď je, se smaže.</b> Ve Windows ho pak neotevřeš – na to je záloha typu „Disk pro Windows“.</p>
      <label>Pro potvrzení napiš <b>${esc(dn)}</b><input id="pCfm" autocomplete="off"></label>
      <div class="err" id="pErr"></div>
      <div class="modal-actions"><button class="btn" data-x>Zpět</button><button class="btn danger solid" id="pOk">Připravit disk</button></div>`);
    const back = pool => backupDialog(b, { ...j, ...keep, id: j.id, schedule: keep.schedule, ...(pool ? { target_pool: pool } : {}) });
    fb.querySelector("[data-x]").onclick = () => back();
    fb.querySelector("#pOk").onclick = async () => {
      const ok = fb.querySelector("#pOk"); ok.disabled = true; ok.textContent = "připravuji…"; $("#pErr").textContent = "";
      try {
        if ($("#pCfm").value.trim() !== dn) throw new Error(LANG === "en" ? `to confirm, type ${dn}` : `pro potvrzení napiš ${dn}`);
        await api("/api/disk/wipe", { method: "POST", body: { dev, confirm: dn } });
        await api("/api/pool/create", { method: "POST", body: { name: pn, layout: "stripe", disks: [dev] } });
        toast("Disk připraven pro zálohy"); Object.assign(b, await api("/api/backup")); back(pn);
      } catch (e) { $("#pErr").textContent = e.message; ok.disabled = false; ok.textContent = "Připravit disk"; }
    };
  });
  $("#bTest").onclick = async () => {
    $("#bTestRes").textContent = "zkouším…";
    try { if (!b.pubkey) { b.pubkey = (await api("/api/backup/key", { method: "POST", body: {} })).pubkey; }
      const r = await api("/api/backup/test", { method: "POST", body: body() }); $("#bTestRes").textContent = "✔ " + r.msg; }
    catch (e) { $("#bTestRes").textContent = "✖ " + e.message; }
  };
  $("#bOk").onclick = async () => {
    const btn = $("#bOk"); if (btn.disabled) return;
    btn.disabled = true; $("#bErr").textContent = "";                // jedno kliknutí = jedna záloha
    try { const r = await api("/api/backup", { method: "POST", body: body() });
      if (firstRun && r.id) { await api(`/api/backup/${r.id}/run`, { method: "POST", body: {} }).catch(() => { }); toast("Záloha uložena a spuštěna"); } else toast("Záloha uložena");
      closeModal(); render(); }
    catch (e) { $("#bErr").textContent = e.message; btn.disabled = false; }
  };
}
const HELP_BACKUP = `<details class="card block help"><summary><h2 style="display:inline">Jak na zálohy</h2></summary><div class="help-grid">
  <div><h3>Na USB disk (ZFS)</h3><p>Připoj disk → <b>Úložiště a disky</b> → <b>Vytvořit pool</b> (stačí 1 disk) → tady <b>Nová záloha</b> s cílem „jiný pool“. Se zaškrtnutým <b>Po záloze disk odpojit</b> se NAS o připojení i odpojení postará sám – po záloze dá vědět, že disk můžeš vytáhnout.</p></div>
  <div><h3>Na disk pro Windows (NTFS)</h3><p>Záloha, kterou otevřeš v jakémkoli počítači s Windows. Na disku je složka <b>Holbox-zaloha</b> a v ní jedna složka na každou verzi; nezměněné soubory se nekopírují znovu (zabírají místo jen jednou). Soubory s názvem, který Windows nedovolí, NAS vypíše. Nemá kontrolní součty ZFS – jako hlavní zálohu doporučujeme ZFS.</p></div>
  <div><h3>Verze</h3><p>Každá záloha je samostatná verze (snapshot na cíli); přenáší se jen změny od minulé zálohy. Starší verze nad nastavený počet se mažou.</p></div>
  <div><h3>Obnova</h3><p>Záloha na USB/jiný pool je vidět v <b>Prohlížeči souborů</b> (jen pro čtení) – soubory stáhneš nebo zkopíruješ zpět. Odpojený pool na USB disku nejdřív importuj v Úložišti, nebo spusť zálohu – připojí se sám. Disk NTFS otevřeš v jakémkoli počítači s Windows. U jiného NASu obnovuješ tam; rsync je obyčejná kopie souborů.</p></div>
  <div><h3>Pravidlo 3-2-1</h3><p>3 kopie dat, 2 různá média, 1 mimo dům. Snapshoty nejsou záloha – jsou na stejných discích.</p></div></div></details>`;
const HELP_BACKUP_EN = `<details class="card block help"><summary><h2 style="display:inline">How backups work</h2></summary><div class="help-grid">
  <div><h3>To a USB disk (ZFS)</h3><p>Connect the disk → <b>Storage &amp; disks</b> → <b>Create pool</b> (1 disk is enough) → here <b>New backup</b> with target “another pool”. With <b>Detach the disk after backup</b> ticked, the NAS imports and exports the pool by itself and tells you when the disk can be unplugged.</p></div>
  <div><h3>To a disk for Windows (NTFS)</h3><p>A backup you can open on any Windows PC. The disk holds an <b>Holbox-zaloha</b> folder with one folder per version; unchanged files are not copied again (they use space only once). Files with names Windows does not allow are listed by the NAS. No ZFS checksums – we recommend ZFS for the main backup.</p></div>
  <div><h3>Versions</h3><p>Each backup is a separate version (a snapshot on the target); only changes since the last backup are transferred. Versions above the set count are deleted.</p></div>
  <div><h3>Restore</h3><p>A backup on USB/another pool is visible in <b>File Browser</b> (read-only) – download or copy files back. Import a detached USB pool in Storage first, or run the backup – it attaches by itself. Open the NTFS disk on any Windows PC. For another NAS, restore there; rsync is a plain file copy.</p></div>
  <div><h3>3-2-1 rule</h3><p>3 copies of data, 2 different media, 1 off-site. Snapshots are not a backup – they live on the same disks.</p></div></div></details>`;

// Centrum upozornění (zvoneček): události ZFS, stav a zaplnění poolů, výsledky záloh
let BELL_N = 0;
function setFb(n) {
  n = n || 0;
  if (n > FB_N && FB_N >= 0 && PAGE_VERSION) toast(LANG === "en" ? "💬 New reply from the Holbox NAS author" : "💬 Nová odpověď od autora Holbox NAS");
  FB_N = n;
  $("#fbN").textContent = n > 9 ? "9+" : String(n);
  $("#fbN").classList.toggle("hidden", !n);
}
let FB_N = -1;
function setBell(n) {
  n = n || 0;
  if (n > BELL_N && BELL_N >= 0 && PAGE_VERSION && $("#bellN").textContent !== "") toast(n - BELL_N === 1 ? "Nové upozornění" : `Nová upozornění: ${n - BELL_N}`);
  BELL_N = n;
  $("#bellN").textContent = n > 99 ? "99+" : String(n);
  $("#bellN").classList.toggle("hidden", !n);
}
$("#bellBtn").onclick = () => eventsDialog();
$("#aboutBtn").onclick = () => aboutDialog();
$("#fbBtn").onclick = () => feedbackDialog();
async function aboutDialog() {
  const box = modal(`<h2>O Holbox NAS</h2><div class="empty">Načítám…</div>`, true);
  const mid = box.dataset.mid;
  let a;
  try { a = await api("/api/about"); } catch (e) { if (box.dataset.mid !== mid) return; box.innerHTML = `<h2>O Holbox NAS</h2><div class="err">${esc(e.message)}</div><div class="modal-actions"><button class="btn" data-x>Zavřít</button></div>`; box.querySelector("[data-x]").onclick = closeModal; return; }
  const L = LANG === "en" ? "en" : "cs", T = (cs, en) => L === "en" ? en : cs;
  // „Úložiště ZFS: průvodce…“ → název oblasti před dvojtečkou tučně
  const item = t => { const i = t.indexOf(": "); return i > 0 && i < 40 ? `<b>${esc(t.slice(0, i))}:</b> ${esc(t.slice(i + 2))}` : esc(t); };
  const li = arr => `<ul style="margin:6px 0 0;padding-left:20px">${arr.map(x => `<li style="margin:4px 0">${item(typeof x === "string" ? x : x[L])}</li>`).join("")}</ul>`;
  if (box.dataset.mid !== mid) return;              // mezitím otevřen jiný dialog
  box.innerHTML = `<div class="row" style="margin-bottom:6px"><h2 style="margin:0">O Holbox NAS</h2><span class="spacer"></span><button class="btn sm primary" id="abFb">💬 ${T("Napsat autorovi", "Write to the author")}</button></div><div data-noi18n>
    <p class="muted" style="margin-top:0">${T("Holbox NAS Home – vlastní domácí NAS. Holbox = bezpečná krabice na všechno cenné.", "Holbox NAS Home – a home-built NAS. Holbox = a safe box for everything valuable.")}</p>
    <div class="support-box"><div class="support-txt"><h3 style="margin:0 0 4px">❤️ ${T("Podpořit vývoj", "Support development")}</h3>
      <p class="muted" style="margin:0 0 10px">${T("Holbox NAS je zdarma. Pokud ti dělá radost a chceš podpořit další vývoj, budu rád za jakýkoli příspěvek.", "Holbox NAS is free. If you enjoy it and want to support further development, any contribution is appreciated.")}</p>
      <a class="btn primary sm" href="https://revolut.me/ondejys63" target="_blank" rel="noopener">${T("Podpořit přes Revolut", "Support via Revolut")}</a>
      <div class="muted" style="font-size:12px;margin-top:8px">${T("Bankovní převod", "Bank transfer (CZ)")}: <span style="user-select:all">670100-2211873652/6210</span></div></div>
      <div class="support-qrs">${[
        `<figure class="support-fig"><div class="support-qr"><img src="/static/support-qr-cz.svg" alt="QR Platba"></div><figcaption>${T("QR Platba – česká banka", "QR Platba – Czech banks")}</figcaption></figure>`,
        `<figure class="support-fig"><a class="support-qr" href="https://revolut.me/ondejys63" target="_blank" rel="noopener"><img src="/static/support-qr.svg" alt="QR revolut.me/ondejys63"></a><figcaption>Revolut</figcaption></figure>`]
        [L === "en" ? "reverse" : "slice"]().join("")}</div></div>
    <h3>${T("Na čem běží", "What it runs on")} <span class="muted" style="font-weight:400">(${esc(a.host)})</span></h3>
    <dl class="kv">${a.system.map(x => `<dt>${esc(x.name === "Systém" ? T("Systém", "System") : x.name === "Jádro Linux" ? T("Jádro Linux", "Linux kernel") : x.name)}</dt><dd>${esc(x.ver)}</dd>`).join("")}
      ${a.nas_id ? `<dt>${T("Číslo NASu", "NAS number")}</dt><dd title="${T("Uveď ho, když píšeš autorovi e-mailem", "Mention it when e-mailing the author")}"><code style="user-select:all">${esc(a.nas_id)}</code></dd>` : ""}</dl>
    <h3>${T("V čem je vytvořený", "How it is built")}</h3>${li(a.built_with[L])}
    <h3>✅ ${T("Co umí", "What it can do")}</h3>${li(a.done)}
    ${a.license ? `<h3>⚖️ ${T("Licence", "Licence")}</h3><p style="margin:6px 0">${esc(a.license[L])}</p><p class="muted" style="margin:0 0 10px">${esc(a.license.copyright)} · <span>GPL-3.0-or-later</span> · <code>/usr/share/doc/archa-nas/copyright</code></p>` : ""}
    <p class="muted" style="font-size:12px">${T("Přehled aktualizován", "Overview updated")} ${esc(a.updated)} · ${T("podrobné změny na stránce Aktualizace", "detailed changes on the Updates page")}</p></div>
    <div class="modal-actions"><button class="btn primary" data-x>Zavřít</button></div>`;
  box.querySelector("[data-x]").onclick = closeModal;
  $("#abFb").onclick = () => feedbackDialog();
}

// ------------------------------------------------------------ Hlídač ransomwaru
let HL_KEY = "";
pages.hlidac = async quiet => {
  const r = await api("/api/hlidac");
  // obnovovat jen při změně poplachu / průběhu obnovy – jinak by se zavřel seznam souborů nebo výsledek prohledání
  const key = JSON.stringify([r.alarm && r.alarm.t, r.alarm && r.alarm.restore, r.history.length, r.conf, r.running]);
  if (quiet && key === HL_KEY) return;
  HL_KEY = key;
  const en = LANG === "en", tr = (cs, x) => en ? x : cs, c = r.conf, al = r.alarm;
  const WHY = { canary: tr("někdo změnil návnadu – soubor, na který člověk nesahá", "a decoy file was changed – one no person touches"),
    note: tr("do složek se nahrávají vzkazy s výkupným", "ransom notes are being written into folders"),
    badext: tr("soubory se přejmenovávají na koncovky typické pro ransomware", "files are being renamed to typical ransomware extensions"),
    mass: tr("nezvykle mnoho přepsaných nebo přejmenovaných souborů za pár minut", "unusually many files overwritten or renamed within minutes"),
    test: tr("zkušební poplach – nic se neblokuje", "test alarm – nothing is blocked") };
  const SENS = [["low", tr("Nízká", "Low"), tr("poplach až po ~600 změnách za 5 min – pro složky, kde se hodně upravuje (video, fotky)", "alarm after ~600 changes in 5 min – for folders with lots of editing (video, photos)")],
    ["normal", tr("Normální (doporučeno)", "Normal (recommended)"), tr("~250 změn za 5 min – běžná práce poplach nespustí", "~250 changes in 5 min – normal work never triggers it")],
    ["high", tr("Vysoká", "High"), tr("~120 změn za 5 min – zachytí útok dřív, občas může poplašit i hromadná úprava", "~120 changes in 5 min – catches an attack sooner, bulk editing may occasionally trigger it")]];
  const rs = al && al.restore;
  const alCard = !al ? "" : `<div class="card hl-al ${al.test ? "test" : ""}">
    <div class="hl-al-h"><span class="hl-al-ic">!</span><div><h2>${al.test ? tr("Zkušební poplach", "Test alarm") : tr("Poplach – možný ransomware", "Alarm – possible ransomware")}</h2>
      <p>${dt(al.t)} · ${esc(WHY[al.why] || al.why)}</p></div></div>
    ${al.test ? `<p>${tr("Takhle by vypadal skutečný poplach: červený pruh na všech stránkách, zpráva do zvonečku, na Telegram a e-mail. Při skutečném poplachu by se navíc zablokoval uživatel i počítač a všechny složky by dostaly snapshot.",
        "This is what a real alarm looks like: a red bar on every page and a message to the bell, Telegram and e-mail. A real alarm would also block the user and computer and snapshot all folders.")}</p>
      <div class="row"><button class="btn primary" id="hlEnd">${tr("Ukončit zkoušku", "End the test")}</button></div>`
    : `<dl class="kv hl-kv"><dt>${tr("Kdo", "Who")}</dt><dd data-noi18n><b>${esc(al.user || "?")}</b> · ${esc(al.machine || "")} ${al.ip ? `(${esc(al.ip)})` : ""}</dd>
        <dt>${tr("Co jsem udělal", "What I did")}</dt><dd>${tr("uživatel i počítač jsou na sdílených složkách zablokované · všechny složky mají snapshot · poslední snapshot před útokem je podržený (nesmaže se)",
          "the user and computer are blocked on shared folders · all folders have a snapshot · the last snapshot before the attack is held (will not be deleted)")}</dd>
        <dt>${tr("Zasažené složky", "Affected folders")}</dt><dd id="hlShares" data-noi18n>${esc((al.shares || []).join(", ") || "–")}</dd></dl>
      ${rs ? `<div class="notice ${rs.state === "running" ? "info" : rs.state === "fail" ? "bad" : "ok"}" ${rs.state === "running" ? 'id="hlRestoreRun"' : ""}>${rs.state === "running" ? "⏳ " + tr("Obnovuji soubory ze snapshotu před útokem…", "Restoring files from the snapshot before the attack…")
        : rs.state === "fail" ? tr("Obnova se nepovedla – zkus ji spustit znovu, nebo vrať soubory ručně ve Snapshotech.", "The restore failed – try again, or restore the files manually in Snapshots.")
        : "✓ " + tr(`Obnoveno: ${czN(rs.ok, "soubor", "soubory", "souborů")}${rs.removed ? `, odstraněno: ${czN(rs.removed, "soubor", "soubory", "souborů")} od útočníka (zašifrované kopie, vzkazy)` : ""}${rs.missing ? `, ${rs.missing} nešlo vrátit (vznikly až po posledním snapshotu)` : ""}${rs.kept ? `, ponecháno: ${czN(rs.kept, "nový soubor", "nové soubory", "nových souborů")} (z doby krátce před útokem nebo při něm – zkontroluj je)` : ""}.`,
          `Restored ${rs.ok} files${rs.removed ? `, removed ${rs.removed} files from the attacker (encrypted copies, notes)` : ""}${rs.missing ? `, ${rs.missing} could not be restored (created after the last snapshot)` : ""}${rs.kept ? `, kept ${rs.kept} new files (from shortly before or during the attack – check them)` : ""}.`)}</div>` : ""}
      ${rs && rs.state !== "running" && rs.nosnap ? `<div class="notice warn">${tr(`<b>${czN(rs.nosnap, "soubor", "soubory", "souborů")} nešlo vrátit</b> – složka <span data-noi18n>${esc((rs.nosnap_ds || []).map(DL).join(", "))}</span> neměla žádný snapshot z doby před útokem (založená před chvílí, nebo bez automatických snapshotů). Zkus stránku Koš a Obnovit…, případně zálohu.`,
          `<b>${rs.nosnap} files could not be restored</b> – folder <span data-noi18n>${esc((rs.nosnap_ds || []).map(DL).join(", "))}</span> had no snapshot from before the attack (created just now, or without automatic snapshots). Try the Recycle bin page and Restore…, or a backup.`)}</div>` : ""}
      <div class="hl-steps"><b>${tr("Co teď:", "What now:")}</b><ol>
        <li>${tr("Odpoj ten počítač od sítě a nech ho vyčistit (antivirus, nebo přeinstalovat). Dokud je zablokovaný, na NAS nic nezapíše.", "Disconnect that computer from the network and have it cleaned (antivirus or reinstall). While blocked it cannot write to the NAS.")}</li>
        <li>${tr("Podívej se, co se změnilo, a klikni <b>Obnovit poškozené soubory</b> – vrátí je ze snapshotu před útokem. Zašifrovaná podoba zůstane pro jistotu ve snapshotu poplachu.", "Check what changed and click <b>Restore damaged files</b> – they come back from the snapshot before the attack. The encrypted state stays in the alarm snapshot just in case.")}</li>
        <li>${tr("Až bude počítač čistý, klikni <b>Odblokovat a ukončit poplach</b>. Když šlo o planý poplach (tvoje hromadná úprava), klikni rovnou na něj.", "When the computer is clean, click <b>Unblock and end the alarm</b>. If it was a false alarm (your own bulk edit), click it right away.")}</li></ol></div>
      <div class="row"><button class="btn" id="hlFiles">${tr("Zobrazit změněné soubory", "Show changed files")}</button>
        <button class="btn danger solid ${rs && rs.state === "ok" ? "hidden" : ""}" id="hlRestore" ${rs && rs.state === "running" ? "disabled" : ""}>${tr("Obnovit poškozené soubory…", "Restore damaged files…")}</button>
        <span class="spacer"></span><button class="btn" id="hlEnd" ${rs && rs.state === "running" ? "disabled" : ""}>${tr("Odblokovat a ukončit poplach…", "Unblock and end the alarm…")}</button></div>
      <div id="hlFilesBox"></div>`}</div>`;
  main().innerHTML = `<div class="row"><div><h1>${tr("Hlídač ransomwaru", "Ransomware guard")}</h1><p class="sub">${tr("Hlídá sdílené složky a při útoku zastaví škodu – soubory pak vrátíš ze snapshotu", "Watches shared folders and stops the damage during an attack – then you restore the files from a snapshot")}</p></div></div>
    ${alCard}
    <div class="grid block hl-grid">
      <div class="card"><div class="card-head"><h2>${tr("Stav", "Status")}</h2>${!c.enabled ? `<span class="badge warn">${tr("vypnutý", "off")}</span>` : r.running ? `<span class="badge ok">${tr("hlídá", "watching")}</span>` : `<span class="badge bad">${tr("služba neběží", "service not running")}</span>`}</div>
        ${c.enabled && r.running ? `<div class="hl-sum">${ic("shield", "sm")}<span>${tr(`Hlídá ${czN(r.shares.filter(x => x.watched && !x.tm).length, "sdílenou složku", "sdílené složky", "sdílených složek")}`, `Watching ${r.shares.filter(x => x.watched && !x.tm).length} shared folders`)}${r.history.length ? ` · ${tr("poslední poplach", "last alarm")} ${ago(r.history[0].t)}` : ` · ${tr("zatím žádný poplach", "no alarm yet")}`}</span></div>` : ""}
        <label class="check"><input type="checkbox" id="hlOn" ${c.enabled ? "checked" : ""}> <span class="ck"><span>${tr("Hlídat sdílené složky", "Watch shared folders")}</span><small class="hint">${tr("Doporučeno nechat zapnuté. Hlídá přístup přes síť (Windows, Mac, telefon) i přes FTP a SFTP.", "Recommended to keep on. Watches network access (Windows, Mac, phone) including FTP and SFTP.")}</small></span></label>
        <label class="hl-sens" style="margin-top:12px">${tr("Citlivost", "Sensitivity")}<select id="hlSens">${SENS.map(([v, l]) => `<option value="${v}" ${c.sens === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
        <p class="muted" id="hlSensHint" style="margin:6px 0 0"></p>
        <div class="u-sec" style="margin-top:12px"><span class="muted">${tr("Hlídané složky (odškrtni výjimku)", "Watched folders (untick an exception)")}</span>
          ${r.shares.length ? `<div class="hl-shs">` + r.shares.map(s => `<label class="check"><input type="checkbox" data-hlsh="${esc(s.name)}" ${s.watched ? "checked" : ""} ${s.tm ? "disabled" : ""}> <span data-noi18n>${esc(s.name)}</span>${s.tm ? ` <span class="muted">${tr("(záloha Macu – nehlídá se)", "(Mac backup – not watched)")}</span>` : ""}</label>`).join("") + `</div>`
            : `<p class="muted">${tr("Zatím žádná sdílená složka.", "No shared folder yet.")}</p>`}</div>
        <div class="row" style="margin-top:14px"><button class="btn primary" id="hlSave">${tr("Uložit", "Save")}</button><span class="spacer"></span>
          <button class="btn" id="hlScan">${tr("Prohledat složky", "Scan folders")}</button><button class="btn" id="hlTest" ${al ? "disabled" : ""}>${tr("Vyzkoušet poplach", "Test the alarm")}</button></div>
        <div id="hlScanBox"></div></div>
      <div class="card hl-how"><h2>${tr("Jak hlídač funguje", "How the guard works")}</h2>
        <h3>${tr("Co hlídá", "What it watches")}</h3><ul>
          <li><b>${tr("Návnady", "Decoys")}</b> – ${tr("v každé sdílené složce jsou skryté soubory <code>_holbox_hlidac</code>. Člověk je neotevře, ransomware zašifruje všechno – změna návnady = poplach během vteřin.", "every shared folder has hidden <code>_holbox_hlidac</code> files. People never open them, ransomware encrypts everything – a changed decoy = alarm within seconds.")}</li>
          <li><b>${tr("Vzkazy s výkupným", "Ransom notes")}</b> – ${tr("soubory jako <code>HOW_TO_DECRYPT.txt</code> ve víc složkách.", "files like <code>HOW_TO_DECRYPT.txt</code> in several folders.")}</li>
          <li><b>${tr("Typické koncovky", "Typical extensions")}</b> – ${tr("přejmenování na <code>.locked</code>, <code>.encrypted</code> a podobné.", "renaming to <code>.locked</code>, <code>.encrypted</code> and similar.")}</li>
          <li><b>${tr("Lavina změn", "A flood of changes")}</b> – ${tr("stovky přepsaných souborů od jednoho uživatele za pár minut.", "hundreds of overwritten files from one user within minutes.")}</li></ul>
        <h3>${tr("Co udělá při poplachu", "What it does on alarm")}</h3><ul>
          <li>${tr("okamžitě udělá snapshot všech sdílených složek a podrží poslední snapshot před útokem", "instantly snapshots all shared folders and holds the last snapshot before the attack")}</li>
          <li>${tr("zablokuje toho uživatele a počítač – ostatní pracují dál", "blocks that user and computer – everyone else keeps working")}</li>
          <li>${tr("pošle upozornění do zvonečku, na Telegram a e-mail a ukáže červený pruh", "sends a notification to the bell, Telegram and e-mail and shows a red bar")}</li></ul>
        <h3>${tr("Z čeho nemusíš mít strach", "What you need not worry about")}</h3><ul>
          <li>${tr("<b>Kopírování a nahrávání</b> nových souborů ani přesuny do jiné složky poplach nespustí.", "<b>Copying and uploading</b> new files or moving them to another folder does not trigger an alarm.")}</li>
          <li>${tr("<b>Snapshoty</b> ransomware smazat nemůže – přes síť k nim nemá přístup.", "<b>Snapshots</b> cannot be deleted by ransomware – it has no access to them over the network.")}</li>
          <li>${tr("Hlídač chrání data na NASu, <b>ne napadený počítač</b> – ten je potřeba vyčistit.", "The guard protects the data on the NAS, <b>not the infected computer</b> – that one needs cleaning.")}</li></ul></div>
    </div>
    ${r.history.length ? `<div class="card block"><h2>${tr("Předchozí poplachy", "Previous alarms")}</h2><div class="table-wrap"><table><thead><tr><th>${tr("Kdy", "When")}</th><th>${tr("Kdo", "Who")}</th><th>${tr("Důvod", "Reason")}</th><th>${tr("Výsledek", "Result")}</th></tr></thead><tbody>
      ${r.history.map((h, hi) => `<tr class="${hi >= 5 ? "hidden hl-old" : ""}${h.test ? " hl-test" : ""}"><td class="sn-when"><b>${dt(h.t)}</b><span class="muted">${ago(h.t)}</span></td><td data-noi18n>${h.test ? `<span class="muted">${tr("zkouška", "test")}</span>` : `<b>${esc(h.user || "?")}</b> <span class="muted">· ${esc(h.machine || h.ip || "")}</span>`}</td><td>${esc(WHY[h.why] || h.why)}</td>
        <td>${h.restore ? `<span class="hl-ok">${tr(`obnoveno: ${czN(h.restore.ok, "soubor", "soubory", "souborů")}`, `${h.restore.ok} files restored`)}</span>` : h.test ? `<span class="muted">–</span>` : `<span class="muted">${tr("bez obnovy", "not restored")}</span>`}</td></tr>`).join("")}</tbody></table></div>
      ${r.history.length > 5 ? `<button class="btn sm ghost" id="hlAll" style="margin-top:8px">${tr(`Zobrazit všechny (${r.history.length})`, `Show all (${r.history.length})`)}</button>` : ""}</div>` : ""}`;
  $("#hlAll")?.addEventListener("click", e => { $$(".hl-old").forEach(x => x.classList.remove("hidden")); e.target.remove(); });
  const sensHint = () => $("#hlSensHint").textContent = (SENS.find(x => x[0] === $("#hlSens").value) || [])[2] || "";
  $("#hlSens").onchange = sensHint; sensHint();
  $("#hlSave").onclick = () => act(() => api("/api/hlidac/conf", { method: "POST", body: { enabled: $("#hlOn").checked, sens: $("#hlSens").value,
    exclude: $$("[data-hlsh]").filter(x => !x.checked && !x.disabled).map(x => x.dataset.hlsh) } }), tr("Uloženo", "Saved"));
  $("#hlTest").onclick = () => act(() => api("/api/hlidac/akce", { method: "POST", body: { action: "test" } }), tr("Zkušební poplach spuštěn", "Test alarm started"))
    .then(() => versionCheck());
  $("#hlScan").onclick = async () => {
    const b = $("#hlScan"); b.disabled = true; $("#hlScanBox").innerHTML = `<p class="muted">⏳ ${tr("Prohledávám složky…", "Scanning folders…")}</p>`;
    try { const x = await api("/api/hlidac/akce", { method: "POST", body: { action: "scan" } });
      $("#hlScanBox").innerHTML = x.found.length ? `<div class="notice bad" style="margin-top:12px">${tr(`Našel jsem ${x.found.length} podezřelých souborů:`, `Found ${x.found.length} suspicious files:`)}
          <ul data-noi18n>${x.found.slice(0, 50).map(f => `<li>${esc(f.share)} / ${esc(f.path)} – ${f.kind === "note" ? tr("vzkaz s výkupným?", "ransom note?") : tr("koncovka ransomwaru", "ransomware extension")}</li>`).join("")}</ul></div>`
        : `<div class="notice ok" style="margin-top:12px">✓ ${tr(`Nic podezřelého – prošel jsem ${czN(x.files, "soubor", "soubory", "souborů")} ve sdílených složkách (${x.shares})`, `Nothing suspicious – checked ${x.files} files in ${x.shares} folders`)}${x.partial ? tr(" (jen část – složky jsou velké)", " (partly – the folders are large)") : ""}.</div>`; }
    catch (e) { $("#hlScanBox").innerHTML = `<div class="err">${esc(e.message)}</div>`; }
    b.disabled = false;
  };
  if (!al) return;
  $("#hlEnd").onclick = () => al.test ? act(() => api("/api/hlidac/akce", { method: "POST", body: { action: "unblock", note: "zkouška" } }), tr("Zkouška ukončena", "Test ended")).then(() => versionCheck())
    : confirmBox(tr("Odblokovat a ukončit poplach", "Unblock and end the alarm"),
      tr(`Uživatel <b>${esc(al.user || "?")}</b> a počítač <b>${esc(al.machine || al.ip || "")}</b> se zase připojí ke sdíleným složkám. Udělej to, až bude počítač vyčištěný – nebo hned, pokud šlo o planý poplach.`,
        `User <b>${esc(al.user || "?")}</b> and computer <b>${esc(al.machine || al.ip || "")}</b> will be able to connect to shared folders again. Do it when the computer is clean – or right away if it was a false alarm.`)
      + (al.snaps && al.snaps.length ? `</p><label class="check full"><input type="checkbox" id="hlDrop" ${(al.restore || {}).state ? "" : "checked"}> <span class="ck"><span>${tr("Planý poplach – smazat snapshoty poplachu", "False alarm – delete the alarm snapshots")}</span><small class="hint">${tr("Po skutečném útoku nech snapshoty být – je v nich stav souborů v okamžiku poplachu.", "After a real attack keep them – they hold the state of the files at the moment of the alarm.")}</small></span></label><p>` : ""),
      tr("Odblokovat", "Unblock"), () => api("/api/hlidac/akce", { method: "POST", body: { action: "unblock", drop_snaps: !!($("#hlDrop") || {}).checked } }).then(() => versionCheck()));
  if (al.test) return;
  $("#hlRestore").onclick = () => confirmBox(tr("Obnovit poškozené soubory", "Restore damaged files"),
    tr("Soubory, které útok změnil, přejmenoval nebo smazal, se vrátí ze snapshotu před útokem; zašifrované kopie a vzkazy s výkupným se odstraní. Jejich podoba zůstane ve snapshotu poplachu, takže nic nezmizí natrvalo. Soubory, které vznikly až po posledním snapshotu, vrátit nejde.",
      "Files the attack changed, renamed or deleted come back from the snapshot before the attack; encrypted copies and ransom notes are removed. Their state stays in the alarm snapshot, so nothing is lost for good. Files created after the last snapshot cannot be restored."),
    tr("Obnovit", "Restore"), () => api("/api/hlidac/akce", { method: "POST", body: { action: "restore" } }));
  $("#hlFiles").onclick = async () => {
    $("#hlFilesBox").innerHTML = `<p class="muted">⏳ ${tr("Načítám…", "Loading…")}</p>`;
    try { const x = await api("/api/hlidac/akce", { method: "POST", body: { action: "files" } });
      const A = { write: tr("změněn", "changed"), overwrite: tr("přepsán", "overwritten"), rename: tr("přejmenován", "renamed"), delete: tr("smazán", "deleted"), create: tr("nový", "new") };
      $("#hlFilesBox").innerHTML = `<div class="table-wrap" style="margin-top:12px"><table><thead><tr><th>${tr("Složka", "Folder")}</th><th>${tr("Změněno", "Changed")}</th><th>${tr("Přejmenováno", "Renamed")}</th><th>${tr("Smazáno", "Deleted")}</th><th>${tr("Nové", "New")}</th></tr></thead><tbody>
        ${Object.entries(x.shares).map(([n, v]) => `<tr><td data-noi18n><b>${esc(n)}</b></td><td>${v.changed}</td><td>${v.renamed}</td><td>${v.deleted}</td><td>${v.created}</td></tr>`).join("") || `<tr><td colspan="5" class="muted">${tr("Žádné změny v protokolu", "No changes in the log")}</td></tr>`}</tbody></table></div>
        ${x.files.length ? `<details style="margin-top:8px"><summary class="muted">${tr(`Soubory (${x.files.length}${x.total > x.files.length ? " z " + x.total : ""})`, `Files (${x.files.length}${x.total > x.files.length ? " of " + x.total : ""})`)}</summary>
          <div class="table-wrap"><table><tbody>${x.files.map(f => `<tr><td data-noi18n>${esc(f.share)} / ${esc(f.path)}${f.to ? ` → ${esc(f.to)}` : ""}</td><td>${A[f.act] || esc(f.act)}</td></tr>`).join("")}</tbody></table></div></details>` : ""}`; }
    catch (e) { $("#hlFilesBox").innerHTML = `<div class="err">${esc(e.message)}</div>`; }
  };
};

// ------------------------------------------------------------ Najít soubor (snapshoty, koš, zálohy na USB) – Snapshoty i průvodce Obnovit…
function findBox(el, opt) {
  const en = LANG === "en", tr = (cs, x) => en ? x : cs;
  const srcs = opt.src || ["snap", "trash", "usb"];
  el.innerHTML = `<div class="find-row"><input id="fQ" placeholder="${tr("část názvu souboru nebo složky, např. smlouva", "part of a file or folder name, e.g. contract")}" autocomplete="off">
      <select id="fDs"><option value="">${tr("všechny složky", "all folders")}</option>${(opt.datasets || []).map(d => `<option value="${esc(d)}" data-noi18n>${esc(DL(d))}</option>`).join("")}</select>
      <button class="btn primary" id="fGo">${tr("Hledat", "Search")}</button></div><div id="fRes"></div>`;
  const SRC = { snap: [ic("history", "sm"), tr("snapshot", "snapshot")], trash: [ic("trash", "sm"), tr("koš", "recycle bin")], usb: [ic("drive", "sm"), tr("záloha", "backup")] };
  const attached = new Set();            // disky připojené tlačítkem „Připojit disk“ – po hledání se zase odpojí
  const detachAll = () => { attached.forEach(id => api(`/api/backup/${id}/view`, { method: "POST", body: { action: "close" } }).catch(() => { })); attached.clear(); };
  const go = async () => {
    const q = $("#fQ", el).value.trim();
    if (q.length < 2) { $("#fRes", el).innerHTML = `<p class="muted">${tr("Zadej aspoň 2 znaky.", "Type at least 2 characters.")}</p>`; return; }
    $("#fGo", el).disabled = true;
    $("#fRes", el).innerHTML = `<p class="muted">⏳ ${tr(`Hledám ${srcs.includes("trash") ? "v koši, snapshotech a zálohách" : "ve snapshotech"}… (velké složky chvíli trvají)`, `Searching ${srcs.includes("trash") ? "the recycle bin, snapshots and backups" : "snapshots"}… (large folders take a while)`)}</p>`;
    let r;
    try { r = await api(`/api/find?q=${encodeURIComponent(q)}&ds=${encodeURIComponent($("#fDs", el).value)}&src=${srcs.join(",")}`); }
    catch (e) { $("#fRes", el).innerHTML = `<div class="err">${esc(e.message)}</div>`; $("#fGo", el).disabled = false; detachAll(); return; }
    $("#fGo", el).disabled = false;
    detachAll();
    const det = (r.detached || []).length ? `<div class="notice info" style="margin-top:10px">${tr("Záloha na odpojeném disku se neprohledala:", "A backup on a disconnected disk was not searched:")}
        ${r.detached.map(j => `<span data-noi18n><b>${esc(j.name)}</b></span> <button class="btn sm" data-fatt="${esc(j.id)}">${tr("Připojit disk", "Connect the disk")}</button>`).join(" ")}</div>` : "";
    if (!r.files.length) { $("#fRes", el).innerHTML = det + `<p class="muted" style="margin-top:10px">${tr("Nic nenalezeno.", "Nothing found.")}${r.partial ? tr(" (Hledání trvalo dlouho – prohledána jen část, vyber konkrétní složku.)", " (The search took long – only part was searched, pick a specific folder.)") : ""}</p>`; bindAtt(); return; }
    $("#fRes", el).innerHTML = det + `<p class="muted" style="margin:10px 0 6px">${tr(`Nalezeno ${r.files.length} ${r.files.length === 1 ? "položka" : r.files.length < 5 ? "položky" : "položek"}`, `Found ${r.files.length} item${r.files.length === 1 ? "" : "s"}`)}${r.partial ? tr(" – hledání trvalo dlouho, prohledána jen část (vyber konkrétní složku)", " – the search took long, only part was searched (pick a specific folder)") : ""}.</p>
      ${r.files.map((g, gi) => `<div class="find-g">
        <div class="find-h"><b data-noi18n>${ic(g.dir ? "folder" : "file", "sm")} ${esc(DL(g.ds))} / ${esc(g.rel)}</b>
          ${g.now ? `<span class="muted">${tr("teď", "now")}: ${g.dir ? tr("složka existuje", "folder exists") : `${bytes(g.now.size)} · ${tr("změněno", "modified")} ${dt(g.now.mtime)}`}</span>` : `<span class="badge warn">${tr("smazaný", "deleted")}</span>`}</div>
        ${g.versions.map((v, vi) => `<div class="find-v ${vi >= 3 ? "hidden" : ""}" data-fg="${gi}"><span class="find-src">${SRC[v.src][0]} ${SRC[v.src][1]}${v.src === "usb" ? ` <span data-noi18n>„${esc(v.job_name)}“</span>` : v.src === "trash" ? ` <span data-noi18n>(${esc(v.user)})</span>` : ""}</span>
          <span>${v.src === "trash" ? tr("smazáno", "deleted") : tr("verze z", "version of")} ${dt(v.t)}</span><span class="muted">${g.dir ? "" : bytes(v.size) + " · "}${tr("změněno", "modified")} ${dt(v.mtime)}</span>
          <button class="btn sm" data-frs="${gi}:${vi}">${tr("Obnovit", "Restore")}</button></div>`).join("")}
        ${g.versions.length > 3 ? `<button class="btn sm ghost" data-fmore="${gi}">${tr(`další ${g.versions.length - 3} verze`, `${g.versions.length - 3} more versions`)}</button>` : ""}</div>`).join("")}
      <p class="muted" style="font-size:12.5px;margin-top:10px">${tr("Obnovit vrátí soubor na původní místo. Když tam už je, uloží se vedle jako kopie „(obnoveno …)“ – nic se nepřepíše.", "Restore puts the file back to its original place. If it is still there, it is saved next to it as a “(obnoveno …)” copy – nothing is overwritten.")}</p>`;
    bindAtt();
    $$("[data-fmore]", el).forEach(b => b.onclick = () => { $$(`[data-fg="${b.dataset.fmore}"]`, el).forEach(x => x.classList.remove("hidden")); b.remove(); });
    $$("[data-frs]", el).forEach(b => b.onclick = async () => {
      const [gi, vi] = b.dataset.frs.split(":").map(Number), g = r.files[gi], v = g.versions[vi];
      b.disabled = true;
      try {
        let dst = "";
        if (v.src === "snap") dst = (await api("/api/snapshots/restore", { method: "POST", body: { name: v.snap, path: g.rel } })).restored;
        else if (v.src === "trash") { await api("/api/trash/items", { method: "POST", body: { action: "restore", items: [{ share: v.share, user: v.user, path: v.path }] } }); dst = g.rel; }
        else {
          const J = `/api/backup/${v.job}/view`;
          await api(J, { method: "POST", body: { action: "attach" } });   // odpojitelný disk se po hledání odpojil – připojit
          const vid = (await api(J, { method: "POST", body: { action: "open", snap: v.snap } })).id;
          try { dst = (await api(J, { method: "POST", body: { action: "restore", view: vid, path: g.rel } })).dst; }
          finally { api(J, { method: "POST", body: { action: "close" } }).catch(() => { }); }
        }
        toast(tr("Obnoveno: ", "Restored: ") + dst); b.textContent = "✓";
      } catch (e) { toast(e.message, true); b.disabled = false; }
    });
  };
  function bindAtt() {
    $$("[data-fatt]", el).forEach(b => b.onclick = async () => { b.disabled = true;
      try { await api(`/api/backup/${b.dataset.fatt}/view`, { method: "POST", body: { action: "attach" } }); attached.add(b.dataset.fatt); go(); }
      catch (e) { toast(e.message, true); b.disabled = false; } });
  }
  $("#fGo", el).onclick = go;
  $("#fQ", el).onkeydown = e => { if (e.key === "Enter") go(); };
  if (opt.q) { $("#fQ", el).value = opt.q; go(); }
}

// ------------------------------------------------------------ Průvodce Obnovit… (jeden vstup pro všechny obnovy)
pages.obnova = async () => {
  const en = LANG === "en", tr = (cs, x) => en ? x : cs;
  const s = await api("/api/snapshots");
  const T = [["file", ic("file"), tr("Smazaný nebo přepsaný soubor či složku", "A deleted or overwritten file or folder"), tr("hledá v koši, snapshotech i zálohách na USB disku", "searches the recycle bin, snapshots and USB disk backups")],
    ["folder", ic("folder"), tr("Celou složku do stavu z určitého dne", "A whole folder to its state on a given day"), tr("třeba po hromadném smazání nebo ransomwaru", "e.g. after a mass deletion or ransomware")],
    ["disk", ic("drive"), tr("Disk Home Assistanta nebo iSCSI disk", "The Home Assistant disk or an iSCSI disk"), tr("celý disk ze zálohy", "the whole disk from a backup")],
    ["settings", ic("sliders"), tr("Nastavení NASu", "NAS settings"), tr("ze souboru zálohy nastavení", "from a settings backup file")],
    ["system", ic("history"), tr("Systém nebo verzi Holboxu", "The system or the Holbox version"), tr("když se nepovedla aktualizace", "when an update went wrong")]];
  main().innerHTML = `<div class="row"><div><h1>${tr("Obnovit", "Restore")}</h1><p class="sub">${tr("Co chceš vrátit? Vyber a Holbox tě provede.", "What do you want back? Pick one and Holbox guides you.")}</p></div></div>
    <div class="ob-tiles">${T.map(t => `<button class="ob-tile" data-ob="${t[0]}"><span class="ob-ic">${t[1]}</span><b>${t[2]}</b><small>${t[3]}</small></button>`).join("")}</div>
    <div class="card block hidden" id="obBody"></div>`;
  const body = $("#obBody");
  const show = async k => {
    $$(".ob-tile").forEach(x => x.classList.toggle("on", x.dataset.ob === k));
    body.classList.remove("hidden");
    if (k === "file") {
      body.innerHTML = `<h2>${tr("Najít a vrátit soubor", "Find and restore a file")}</h2><div id="obFind"></div>`;
      findBox($("#obFind"), { datasets: s.datasets, src: ["snap", "trash", "usb"] }); $("#fQ").focus();
    } else if (k === "folder") {
      const dss = s.datasets.filter(d => s.snapshots.some(x => x.dataset === d));
      body.innerHTML = `<h2>${tr("Vrátit celou složku", "Roll back a whole folder")}</h2>
        ${dss.length ? `<div class="form-grid"><label>${tr("Složka", "Folder")}<select id="obDs">${dss.map(d => `<option value="${esc(d)}" data-noi18n>${esc(DL(d))}</option>`).join("")}</select></label>
          <label>${tr("Stav ze dne", "State of")}<select id="obSn"></select></label></div>
          <div class="notice warn" style="margin-top:12px">${tr("Celá složka se vrátí do vybraného stavu. <b>Všechny pozdější změny a novější snapshoty se smažou.</b> Jestli chceš vrátit jen pár souborů, použij raději „Smazaný nebo přepsaný soubor“ nebo si snapshot nejdřív prohlédni.", "The whole folder goes back to the chosen state. <b>All later changes and newer snapshots are deleted.</b> To bring back just a few files, use “A deleted or overwritten file” or browse the snapshot first.")}</div>
          <div class="row" style="margin-top:12px"><button class="btn" id="obBrowse">${tr("Prohlédnout tento stav", "Browse this state")}</button><span class="spacer"></span><button class="btn danger solid" id="obRb">${tr("Vrátit celou složku…", "Roll back whole folder…")}</button></div>`
          : `<p class="muted">${tr("Žádná složka zatím nemá snapshot. Zapni automatické snapshoty na stránce Snapshoty.", "No folder has a snapshot yet. Turn on automatic snapshots on the Snapshots page.")}</p>`}`;
      if (!dss.length) return;
      const fill = () => { $("#obSn").innerHTML = s.snapshots.filter(x => x.dataset === $("#obDs").value).map(x => `<option value="${esc(x.name)}" data-noi18n>${dt(x.created)} · ${esc(typeCz[x.type] ? typeCz[x.type][0] : x.type)}</option>`).join(""); };
      $("#obDs").onchange = fill; fill();
      $("#obBrowse").onclick = () => browse($("#obSn").value, "");
      $("#obRb").onclick = () => { const n = $("#obSn").value; confirmBox(tr("Vrátit složku do stavu snapshotu", "Roll the folder back to this snapshot"),
        tr(`Celá složka <b>${esc(DL(n.split("@")[0]))}</b> se vrátí do stavu <b>${esc($("#obSn").selectedOptions[0].textContent)}</b>. Všechny pozdější změny a <b>novější snapshoty se smažou</b>.`,
          `The whole folder <b>${esc(DL(n.split("@")[0]))}</b> goes back to <b>${esc($("#obSn").selectedOptions[0].textContent)}</b>. All later changes and <b>newer snapshots are deleted</b>.`),
        tr("Vrátit", "Roll back"), async () => { await api("/api/snapshots/rollback", { method: "POST", body: { name: n } }); toast("Složka vrácena do stavu snapshotu"); }); };
    } else if (k === "disk") {
      body.innerHTML = `<h2>${tr("Obnovit disk ze zálohy", "Restore a disk from a backup")}</h2><p class="muted">⏳</p>`;
      const [a, i] = await Promise.all([api("/api/apps").catch(() => ({})), api("/api/iscsi").catch(() => ({}))]);
      const zv = [...(a.ha && a.ha.conf && a.ha.conf.zvol ? [[a.ha.conf.zvol, "Home Assistant"]] : []),
        ...((i.disks || []).map(d => [`${d.pool}/iscsi-${d.name}`, "iSCSI " + d.name]))];
      body.innerHTML = `<h2>${tr("Obnovit disk ze zálohy", "Restore a disk from a backup")}</h2>${zv.length ? zv.map((z, n) => `<div class="row" style="margin:6px 0"><b data-noi18n>${esc(z[1])}</b><span class="spacer"></span><button class="btn sm" data-obz="${n}">${tr("Obnovit ze zálohy…", "Restore from backup…")}</button></div>`).join("")
        : `<p class="muted">${tr("Na NASu není disk Home Assistanta ani iSCSI disk.", "There is no Home Assistant disk or iSCSI disk on the NAS.")}</p>`}`;
      $$("[data-obz]", body).forEach(b => b.onclick = () => volRestoreDialog(zv[+b.dataset.obz][0], zv[+b.dataset.obz][1]));
    } else if (k === "settings") {
      body.innerHTML = `<h2>${tr("Obnovit nastavení NASu", "Restore NAS settings")}</h2><p>${tr("Vyber soubor zálohy nastavení (.tar.gz) – stáhl sis ho v Nastavení → Záloha nastavení, nebo ho NAS uložil sám před aktualizací. Před obnovou uvidíš, co soubor obsahuje, a vybereš, co vrátit.",
        "Choose the settings backup file (.tar.gz) – you downloaded it in Settings → Settings backup, or the NAS saved it itself before an update. Before restoring you see what it contains and choose what to bring back.")}</p>
        <input type="file" id="obFile" accept=".gz,.tgz,application/gzip" hidden><button class="btn primary" id="obPick">${tr("Vybrat soubor…", "Choose file…")}</button>
        <p class="muted" style="margin-top:10px">${tr("Zálohy uložené před aktualizacemi najdeš na stránce", "Backups saved before updates are on the page")} <a href="#update">${tr("Aktualizace", "Updates")}</a>.</p>`;
      $("#obPick").onclick = () => $("#obFile").click();
      $("#obFile").onchange = e => { if (e.target.files[0]) restoreDialog(e.target.files[0]); };
    } else {
      body.innerHTML = `<h2>${tr("Vrátit systém nebo verzi Holboxu", "Roll back the system or the Holbox version")}</h2>
        <p>${tr("Na stránce Aktualizace najdeš <b>Návrat verze Holbox NAS</b> (jen program) a <b>Návrat celého systému</b> (i Debian a jádro – stav uložený před každou aktualizací). Když nejde otevřít web, na konzoli NASu (monitor, klávesnice, přihlášení root) napiš <code>holbox-nas-rollback</code>.",
          "On the Updates page you find <b>Roll back Holbox NAS</b> (just the program) and <b>Roll back the whole system</b> (also Debian and the kernel – the state saved before each update). If the web does not open, type <code>holbox-nas-rollback</code> on the NAS console (monitor, keyboard, sign in as root).")}</p>
        <a class="btn primary" href="#update">${tr("Otevřít Aktualizace", "Open Updates")}</a>`;
    }
  };
  $$(".ob-tile").forEach(b => b.onclick = () => show(b.dataset.ob));
};

// ------------------------------------------------------------ Záloha do cloudu (Backblaze B2, restic)
// Řádky karty úlohy: verze, kolik záloha v cloudu zabírá, odhad ceny za měsíc (prvních 10 GB zdarma), graf vývoje
const cloudCost = (bytesN, price) => Math.max(0, (bytesN || 0) - 10e9) / 1e12 * (price || 6.95);
const usd = v => "~ " + (v < 0.01 && v > 0 ? "< 0,01" : v.toFixed(2).replace(".", LANG === "en" ? "." : ",")) + " USD";
function cloudRows(j, b) {
  const st = j.state || {}, km = +(j.keep_monthly ?? 12);
  return `<dt>${tr("Verze v cloudu", "Versions in the cloud")}</dt><dd>${tr(`denní za ${j.keep} dní`, `daily for ${j.keep} days`)}${km ? tr(` + měsíční za ${km} měs.`, ` + monthly for ${km} months`) : ""}</dd>
    <dt>${tr("V cloudu zabírá", "Uses in the cloud")}</dt><dd>${st.cloud_t ? `<b>${bytes(st.cloud_bytes || 0)}</b> · ${(st.cloud_bytes || 0) <= 10e9 ? tr("zdarma (do 10 GB)", "free (up to 10 GB)") : `${usd(cloudCost(st.cloud_bytes, j.price))} ${tr("měsíčně (odhad)", "per month (estimate)")}`} <span class="muted">· ${tr("zjištěno", "checked")} ${dt(st.cloud_t)}</span>` : `<span class="muted">${tr("zjistí se po první záloze", "known after the first backup")}</span>`}
      <button class="btn sm ghost" data-cl-usage="${j.id}" title="${tr("Znovu zjistit, kolik záloha v B2 zabírá", "Check again how much the backup uses in B2")}">↻</button></dd>
    ${st.cloud_lifecycle === "missing" ? `<dt></dt><dd><div class="notice warn" data-noi18n>${tr("<b>Bucket účtuje i smazané soubory.</b> V Backblaze otevři bucket → <b>Lifecycle Settings</b> → <b>Keep only the last version of the file</b> → Update. (Holbox to sám nastavit nemůže – klíč nemá oprávnění měnit bucket.)", "<b>The bucket bills deleted files too.</b> In Backblaze open the bucket → <b>Lifecycle Settings</b> → <b>Keep only the last version of the file</b> → Update. (Holbox cannot set it itself – the key may not change the bucket.)")}</div></dd>` : ""}
    ${+j.budget > 0 ? `<dt>${tr("Limit", "Limit")}</dt><dd>${tr("upozorní nad", "warns above")} ${(+j.budget).toFixed(2).replace(".", LANG === "en" ? "." : ",")} USD ${tr("měsíčně", "per month")}</dd>` : ""}
    ${(j.cloud_hist || []).length > 1 ? `<dt>${tr("Vývoj", "History")}</dt><dd><canvas class="cl-chart" data-cl-graph="${j.id}"></canvas></dd>` : ""}`;
}
function drawCloudChart(canvas, pts) {
  const dpr = window.devicePixelRatio || 1, w = canvas.clientWidth, h = canvas.clientHeight;
  canvas.width = w * dpr; canvas.height = h * dpr;
  const c = canvas.getContext("2d"); c.scale(dpr, dpr);
  if (pts.length < 2) return;
  const t0 = pts[0][0], t1 = pts[pts.length - 1][0] || t0 + 1, max = Math.max(...pts.map(p => p[1])) || 1;
  const x = t => 4 + (t - t0) / Math.max(1, t1 - t0) * (w - 8), y = v => h - 4 - v / max * (h - 8);
  c.beginPath(); pts.forEach((p, i) => i ? c.lineTo(x(p[0]), y(p[1])) : c.moveTo(x(p[0]), y(p[1])));
  c.strokeStyle = "#3b82f6"; c.lineWidth = 2; c.stroke();
  c.lineTo(x(t1), h); c.lineTo(x(t0), h); c.closePath(); c.fillStyle = "#3b82f622"; c.fill();
}
function cloudPw() {                                   // heslo k šifrování: 24 znaků bez záměnných (0/O, 1/l)
  const a = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789", r = new Uint32Array(24);
  crypto.getRandomValues(r);
  return [...r].map(x => a[x % a.length]).join("").replace(/(.{6})(?=.)/g, "$1-");
}
function cloudDialog(b, j) {
  const edit = !!(j && j.id);
  j = Object.assign({ name: "", source: (b.datasets.find(d => !d.includes("/")) || b.datasets[0] || ""), type: "b2", bucket: "", prefix: "",
    schedule: { kind: "daily", time: "02:30", dow: 6 }, keep: 30, keep_monthly: 12, limit_up: 0, price: b.b2_price || 6.95, enabled: true, notify_ok: false }, j || {});
  const opt = (v, t, sel) => `<option value="${esc(v)}" ${String(v) === String(sel) ? "selected" : ""}>${t}</option>`;
  const box = modal(`<h2 data-noi18n>${edit ? tr("Upravit zálohu do cloudu", "Edit cloud backup") : tr("Záloha do cloudu – Backblaze B2", "Cloud backup – Backblaze B2")}</h2>
    <p class="muted" data-noi18n>${tr("Data se zašifrují už v Holboxu – Backblaze ani nikdo jiný je bez hesla nepřečte. První záloha nahraje všechno, další už jen změny. Každá verze je přitom úplná.", "Data is encrypted in Holbox already – neither Backblaze nor anyone else can read it without the password. The first backup uploads everything, later ones only changes. Every version is still complete.")}</p>
    <details class="exp-guide b2-guide" data-noi18n ${edit ? "" : "open"}><summary>${tr("<b>Postup v Backblaze</b> – co vyplnit a zaškrtnout (jednou, asi 5 minut)", "<b>Steps in Backblaze</b> – what to fill in and tick (once, about 5 minutes)")}</summary>
      ${tr(`<ol>
        <li><b>Účet:</b> na backblaze.com si založ účet <b>B2 Cloud Storage</b> (ne Computer Backup – ten je jen pro Windows a Mac).</li>
        <li><b>Buckets → Create a Bucket</b>
          <table class="b2-tab"><tr><td>Bucket Unique Name</td><td>jen písmena, číslice a pomlčky, <b>bez mezer</b>, 6–50 znaků, jedinečný v celém Backblaze – např. <code>holbox-zaloha-novak-2026</code></td></tr>
          <tr><td>Files in Bucket are</td><td><b>Private</b></td></tr><tr><td>Default Encryption</td><td>nech, jak je (nevadí, je zdarma)</td></tr>
          <tr><td>Object Lock</td><td><b>Disable</b> – se zapnutým by nešly mazat staré verze a platil bys za ně</td></tr></table></li>
        <li>U nového bucketu klikni na <b>Lifecycle Settings</b> → <b>Keep only the last version of the file</b> → Update. Jinak B2 účtuje i smazané staré verze (Holbox to zkusí nastavit i sám).</li>
        <li><b>Application Keys → Add a New Application Key</b>
          <table class="b2-tab"><tr><td>Name of Key</td><td>např. <code>holbox-nas</code></td></tr><tr><td>Allow access to Bucket(s)</td><td><b>tvůj bucket</b> (ne All)</td></tr>
          <tr><td>Type of Access</td><td><b>Read and Write</b></td></tr><tr><td>Allow List All Bucket Names</td><td>nezaškrtávat</td></tr>
          <tr><td>File name prefix</td><td>prázdné</td></tr><tr><td>Duration</td><td>prázdné (klíč nevyprší)</td></tr></table>
          → <b>Create New Key</b>.</li>
        <li>Hned si zkopíruj <b>keyID</b> a <b>applicationKey</b> – applicationKey Backblaze ukáže <b>jen jednou</b>.</li>
        <li>Doporučení: v <b>Caps &amp; Alerts</b> si nastav denní limit útraty a upozornění e-mailem.</li>
        <li>Tady níž vyplň <b>Key ID</b>, <b>Application Key</b> a název bucketu → <b>Ověřit spojení</b> → zvol <b>Nová záloha</b> → Uložit → stáhni <b>záchranný list</b>.</li></ol>`,
      `<ol>
        <li><b>Account:</b> create a <b>B2 Cloud Storage</b> account at backblaze.com (not Computer Backup – that is only for Windows and Mac).</li>
        <li><b>Buckets → Create a Bucket</b>
          <table class="b2-tab"><tr><td>Bucket Unique Name</td><td>letters, digits and hyphens only, <b>no spaces</b>, 6–50 characters, unique across all of Backblaze – e.g. <code>holbox-backup-smith-2026</code></td></tr>
          <tr><td>Files in Bucket are</td><td><b>Private</b></td></tr><tr><td>Default Encryption</td><td>leave as it is (harmless, free)</td></tr>
          <tr><td>Object Lock</td><td><b>Disable</b> – with it on, old versions could not be deleted and you would pay for them</td></tr></table></li>
        <li>On the new bucket click <b>Lifecycle Settings</b> → <b>Keep only the last version of the file</b> → Update. Otherwise B2 bills deleted old versions too (Holbox also tries to set it itself).</li>
        <li><b>Application Keys → Add a New Application Key</b>
          <table class="b2-tab"><tr><td>Name of Key</td><td>e.g. <code>holbox-nas</code></td></tr><tr><td>Allow access to Bucket(s)</td><td><b>your bucket</b> (not All)</td></tr>
          <tr><td>Type of Access</td><td><b>Read and Write</b></td></tr><tr><td>Allow List All Bucket Names</td><td>leave unticked</td></tr>
          <tr><td>File name prefix</td><td>empty</td></tr><tr><td>Duration</td><td>empty (the key does not expire)</td></tr></table>
          → <b>Create New Key</b>.</li>
        <li>Copy <b>keyID</b> and <b>applicationKey</b> right away – Backblaze shows the applicationKey <b>only once</b>.</li>
        <li>Tip: in <b>Caps &amp; Alerts</b> set a daily spending cap and e-mail alerts.</li>
        <li>Below, fill in the <b>Key ID</b>, <b>Application Key</b> and bucket name → <b>Check connection</b> → choose <b>New backup</b> → Save → download the <b>rescue sheet</b>.</li></ol>`)}</details>
    <div class="form-grid" data-noi18n>
      <label class="full">${tr("Název", "Name")}<input id="cName" value="${esc(j.name)}" maxlength="60" placeholder="${tr("např. Fotky do cloudu", "e.g. Photos to the cloud")}"></label>
      <label class="full">${tr("Co zálohovat (pool nebo složka)", "What to back up (pool or folder)")}<select id="cSrc" ${edit ? "disabled" : ""}>${b.datasets.map(d => opt(d, esc(DL(d)), j.source)).join("")}</select></label>
      <label>Key ID<input id="cKey" autocomplete="off" spellcheck="false" placeholder="${edit ? tr("beze změny", "unchanged") : "005a1b2c3d4e…"}"></label>
      <label>Application Key<input id="cApp" type="password" autocomplete="new-password" spellcheck="false" placeholder="${edit ? tr("beze změny", "unchanged") : "K005…"}"></label>
      <label>Bucket<input id="cBucket" value="${esc(j.bucket)}" spellcheck="false" placeholder="holbox-zaloha-novak-2026"></label>
      <div class="row" style="align-self:end;gap:8px"><button class="btn sm" id="cTest" type="button">${tr("Ověřit spojení", "Check connection")}</button><span class="muted" id="cTestRes"></span></div>
      <div class="full hidden" id="cRepos"></div>
      <div class="full" id="cPwBox"><label id="cPwLbl">${tr("Heslo k šifrování", "Encryption password")}<span class="row" style="gap:6px"><input id="cPw" class="mono" autocomplete="off" spellcheck="false" value="${edit ? "" : cloudPw()}" placeholder="${edit ? tr("beze změny", "unchanged") : ""}"><button class="btn sm ${edit ? "hidden" : ""}" type="button" id="cPwGen" title="${tr("Vygenerovat jiné", "Generate another")}">↻</button></span></label>
        <p class="muted" style="font-size:12.5px;margin:4px 0 0" id="cPwHint">${edit ? tr("Vyplň jen po obnově nastavení NASu (přístup k B2 se do zálohy nastavení neukládá) – heslo je na záchranném listu.", "Fill in only after restoring the NAS settings (B2 access is not stored in the settings backup) – the password is on the rescue sheet.")
          : tr("Bez tohoto hesla zálohu nikdo neobnoví – ani ty. Po uložení si stáhneš <b>záchranný list</b> a dáš ho mimo dům.", "Without this password nobody can restore the backup – not even you. After saving you download a <b>rescue sheet</b> and keep it outside your home.")}</p></div>
      <label>${tr("Kdy", "When")}<select id="cKind">${opt("daily", tr("denně", "daily"), j.schedule.kind)}${opt("weekly", tr("jednou týdně", "weekly"), j.schedule.kind)}${opt("manual", tr("jen ručně", "manual only"), j.schedule.kind)}</select></label>
      <label class="c-time">${tr("Čas", "Time")}<input id="cTime" type="time" value="${esc(j.schedule.time)}"></label>
      <label class="c-dow">${tr("Den", "Day")}<select id="cDow">${DOW.map((d, i) => opt(String(i), d, String(j.schedule.dow))).join("")}</select></label>
      <label>${tr("Denních verzí (dní)", "Daily versions (days)")}<input id="cKeep" type="number" min="1" max="365" value="${esc(j.keep)}"></label>
      <label>${tr("Měsíčních verzí", "Monthly versions")}<input id="cKeepM" type="number" min="0" max="60" value="${esc(j.keep_monthly ?? 12)}"></label>
      <label>${tr("Limit nahrávání (MB/s, 0 = bez limitu)", "Upload limit (MB/s, 0 = none)")}<input id="cLim" type="number" min="0" step="0.5" value="${esc(+(j.limit_up || 0) / 1024)}"></label>
      <label>${tr("Cena B2 (USD za TB a měsíc)", "B2 price (USD per TB per month)")}<input id="cPrice" type="number" min="0.1" step="0.01" value="${esc(j.price)}"></label>
      <label>${tr("Upozornit nad (USD měsíčně, 0 = ne)", "Warn above (USD per month, 0 = off)")}<input id="cBudget" type="number" min="0" step="0.5" value="${esc(j.budget || 0)}"></label>
      <p class="muted full" style="font-size:12.5px;margin:0">${tr("Nejlevněji: platí se jen za uložená data (prvních 10 GB zdarma), nahrávání je zdarma. Holbox nahrává jen změny, staré verze promazává a bucket si nastaví tak, aby se smazané soubory neúčtovaly. Méně verzí = méně místa.", "Cheapest setup: you pay only for stored data (first 10 GB free), uploads are free. Holbox uploads only changes, prunes old versions and sets the bucket so deleted files are not billed. Fewer versions = less space.")}</p>
      <label class="check full"><input type="checkbox" id="cNotify" ${j.notify_ok ? "checked" : ""}> ${tr("Upozornit i na úspěšnou zálohu (chyba se hlásí vždy)", "Notify about successful backups too (errors are always reported)")}</label>
      <label class="check full"><input type="checkbox" id="cEn" ${j.enabled ? "checked" : ""}> ${tr("Zálohovat podle plánu (úloha zapnutá)", "Back up on schedule (job enabled)")}</label>
    </div>
    <div class="err" id="cErr"></div>
    <div class="modal-actions"><button class="btn" data-x>${tr("Zrušit", "Cancel")}</button><button class="btn primary" id="cOk">${tr("Uložit", "Save")}</button></div>`, true);
  box.querySelector("[data-x]").onclick = closeModal;
  let mode = edit ? "keep" : "new", prefix = j.prefix || "";
  $("#cBucket").addEventListener("input", e => { const v = e.target.value, n = v.replace(/\s+/g, "-").replace(/[^A-Za-z0-9-]/g, "").replace(/-{2,}/g, "-");   // mezery → pomlčky
    if (n !== v) e.target.value = n; });
  const sync = () => { const k = $("#cKind").value;
    $$(".c-time", box).forEach(e => e.style.display = k !== "manual" ? "" : "none");
    $$(".c-dow", box).forEach(e => e.style.display = k === "weekly" ? "" : "none"); };
  $("#cKind").onchange = sync; sync();
  $("#cPwGen").onclick = () => { $("#cPw").value = cloudPw(); };
  const setMode = m => { mode = m;
    if (m === "existing") { $("#cPw").value = ""; $("#cPw").placeholder = tr("heslo existující zálohy (záchranný list)", "password of the existing backup (rescue sheet)"); $("#cPwGen").classList.add("hidden");
      $("#cPwHint").innerHTML = tr("Zadej heslo, se kterým byla záloha založená – je na záchranném listu.", "Enter the password the backup was created with – it is on the rescue sheet."); }
    else if (m === "new") { if (!$("#cPw").value) $("#cPw").value = cloudPw(); $("#cPwGen").classList.remove("hidden"); } };
  $("#cTest").onclick = async () => {
    const res = $("#cTestRes"); res.textContent = tr("ověřuji…", "checking…"); $("#cErr").textContent = "";
    try {
      const r = await api("/api/backup/cloud-check", { method: "POST", body: { key_id: $("#cKey").value, app_key: $("#cApp").value, bucket: $("#cBucket").value, source: $("#cSrc").value } });
      res.textContent = "✓ " + tr("spojení funguje", "connection works");
      if (edit) return;
      const def = r.default, others = r.repos.filter(x => x !== def);
      prefix = def;
      $("#cRepos").classList.remove("hidden");
      $("#cRepos").innerHTML = `<span class="muted">${tr("Kam v bucketu", "Where in the bucket")}</span>
        <label class="check"><input type="radio" name="cMode" value="new" ${r.repos.includes(def) ? "disabled" : "checked"}> ${tr("Nová záloha", "New backup")} <code>${esc(def)}</code>${r.repos.includes(def) ? ` <span class="muted">– ${tr("tady už záloha je", "a backup is already here")}</span>` : ""}</label>
        ${r.repos.map(x => `<label class="check"><input type="radio" name="cMode" value="existing" data-pfx="${esc(x)}" ${r.repos.includes(def) && x === def ? "checked" : ""}> ${tr("Navázat na existující zálohu", "Continue an existing backup")} <code>${esc(x)}</code></label>`).join("")}
        ${r.repos.length ? `<p class="muted" style="font-size:12.5px;margin:4px 0 0">${tr("Existující zálohu vyber po přeinstalaci nebo na novém NASu – pak ji půjde procházet a obnovit.", "Choose an existing backup after a reinstall or on a new NAS – you can then browse and restore it.")}</p>` : ""}`;
      $$("input[name=cMode]", box).forEach(x => x.onchange = () => { prefix = x.dataset.pfx || def; setMode(x.value); });
      const ch = $("input[name=cMode]:checked", box); if (ch) { prefix = ch.dataset.pfx || def; setMode(ch.value); }
    } catch (e) { res.textContent = ""; $("#cErr").textContent = e.message; }
  };
  $("#cOk").onclick = async () => {
    const ok = $("#cOk"); if (ok.disabled) return;
    $("#cErr").textContent = "";
    if (!edit && !prefix) { $("#cErr").textContent = tr("nejdřív klikni na Ověřit spojení", "click Check connection first"); return; }
    const pw = $("#cPw").value.trim(), body = { id: j.id, type: "b2", name: $("#cName").value, source: $("#cSrc").value, bucket: $("#cBucket").value.trim(), prefix,
      mode, key_id: $("#cKey").value.trim(), app_key: $("#cApp").value.trim(), password: pw,
      schedule: { kind: $("#cKind").value, time: $("#cTime").value, dow: $("#cDow").value }, keep: $("#cKeep").value, keep_monthly: $("#cKeepM").value,
      limit_up: $("#cLim").value, price: $("#cPrice").value, budget: $("#cBudget").value, notify_ok: $("#cNotify").checked, enabled: $("#cEn").checked };
    ok.disabled = true; ok.textContent = tr("ukládám… (poprvé se doinstaluje restic)", "saving… (restic is installed the first time)");
    try {
      const r = await api("/api/backup", { method: "POST", body });
      closeModal();
      if (mode !== "keep") cloudSheet(b, { ...body, id: r.id }, mode === "new");
      else { toast(tr("Uloženo", "Saved")); render(); }
    } catch (e) { $("#cErr").textContent = e.message; ok.disabled = false; ok.textContent = tr("Uložit", "Save"); }
  };
}
// Záchranný list: vše potřebné k obnově zálohy z cloudu na jakémkoli (i novém) Holboxu – heslo nikde jinde není
function cloudSheet(b, x, fresh) {
  const text = [tr("HOLBOX NAS – ZÁCHRANNÝ LIST ZÁLOHY DO CLOUDU", "HOLBOX NAS – CLOUD BACKUP RESCUE SHEET"), "",
    `${tr("Záloha", "Backup")}: ${x.name}  (${tr("NAS", "NAS")} ${b.host}, ${tr("složka", "folder")} ${x.source})`,
    `${tr("Vytvořeno", "Created")}: ${new Date().toLocaleString(LANG === "en" ? "en-GB" : "cs-CZ")}`, "",
    `Backblaze B2 bucket: ${x.bucket}`, `${tr("Místo v bucketu", "Location in the bucket")}: ${x.prefix}`,
    `Key ID: ${x.key_id || tr("(beze změny)", "(unchanged)")}`, `Application Key: ${x.app_key || tr("(beze změny)", "(unchanged)")}`,
    `${tr("Heslo k šifrování", "Encryption password")}: ${x.password}`, "",
    tr("Obnova: Holbox → Zálohování → Cloud → zadej klíče a bucket → Ověřit spojení → Navázat na existující zálohu → heslo → Procházet a obnovit.",
       "Restore: Holbox → Backup → Cloud → enter the keys and bucket → Check connection → Continue an existing backup → password → Browse and restore."),
    tr("Bez hesla k šifrování zálohu nikdo neobnoví. Ulož tento list mimo dům (vytištěný, ve správci hesel).", "Without the encryption password nobody can restore the backup. Keep this sheet outside your home (printed, in a password manager).")].join("\n");
  const box = modal(`<h2 data-noi18n>${tr("Záchranný list – ulož si ho", "Rescue sheet – save it")}</h2>
    <div class="notice warn" data-noi18n>${tr("<b>Heslo k šifrování je jen tady a v tomto NASu.</b> Když NAS shoří nebo se ztratí, bez záchranného listu se ze zálohy nedostaneš. Stáhni si ho a ulož mimo dům (vytisknout, správce hesel).", "<b>The encryption password exists only here and in this NAS.</b> If the NAS burns or is lost, you cannot get into the backup without the rescue sheet. Download it and keep it outside your home (print it, password manager).")}</div>
    <pre class="log" data-noi18n style="white-space:pre-wrap">${esc(text)}</pre>
    <p class="muted" style="font-size:12.5px" data-noi18n>${tr("Kdykoli později si můžeš vytisknout souhrnný záchranný list se všemi zálohami do cloudu i šifrovanými složkami: Nastavení → Zabezpečení → Záchranný list.", "You can print a combined rescue sheet with all cloud backups and encrypted folders at any time later: Settings → Security → Rescue sheet.")}</p>
    <label class="check" data-noi18n><input type="checkbox" id="csOk"> ${tr("Záchranný list mám uložený mimo NAS", "I have saved the rescue sheet outside the NAS")}</label>
    <div class="modal-actions" data-noi18n><button class="btn" id="csDl">${tr("Stáhnout záchranný list", "Download the rescue sheet")}</button><button class="btn primary" id="csDone" disabled>${fresh ? tr("Hotovo – spustit první zálohu", "Done – run the first backup") : tr("Hotovo", "Done")}</button></div>`, true);
  $("#csDl").onclick = () => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
    a.download = `holbox-zachranny-list-cloud-${(x.name || "zaloha").replace(/[^A-Za-z0-9_-]+/g, "_")}.txt`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000); $("#csOk").checked = true; $("#csDone").disabled = false; };
  $("#csOk").onchange = () => { $("#csDone").disabled = !$("#csOk").checked; };
  $("#csDone").onclick = async () => { closeModal();
    if (fresh) { try { await api(`/api/backup/${x.id}/run`, { method: "POST", body: {} }); toast(tr("První záloha do cloudu spuštěna – nahraje se všechno, může to trvat hodiny", "First cloud backup started – everything is uploaded, it may take hours")); } catch (e) { toast(e.message, true); } }
    render(); };
}
// Procházet a obnovit zálohu z cloudu: verze (snapshoty resticu) → otevřít jen pro čtení → stáhnout / obnovit na původní místo
async function cloudBrowseDialog(job) {
  const J = `/api/backup/${job.id}/cloud`;
  const box = modal(`<h2 data-noi18n>${tr("Záloha v cloudu", "Cloud backup")} „${esc(job.name)}“</h2>
    <p class="muted" data-noi18n>${tr("Vyber verzi a otevři ji. <b>Obnovit</b> vrátí soubor nebo složku na původní místo – když tam už něco se stejným jménem je, obnovená kopie dostane do názvu „(obnoveno …)“, nic se nepřepíše. Soubory si můžeš i stáhnout do počítače. Soubory se stahují z cloudu, velké složky chvíli trvají.",
      "Choose a version and open it. <b>Restore</b> puts a file or folder back to its original place – if something with the same name is there, the restored copy gets “(obnoveno …)” in its name, nothing is overwritten. You can also download files to your computer. Files come from the cloud, large folders take a while.")}</p>
    <div class="form-grid" data-noi18n><label class="full">${tr("Verze", "Version")}<select id="cvSnap"><option>${tr("načítám verze z cloudu…", "loading versions from the cloud…")}</option></select></label></div>
    <div class="row" style="margin-top:10px"><button class="btn primary" id="cvOpen" disabled>${tr("Otevřít", "Open")}</button><span class="muted" id="cvMsg"></span></div>
    <div id="cvList" class="pv-list"></div><div class="err" id="cvErr"></div>
    <div class="modal-actions"><button class="btn primary" data-x>${tr("Zavřít", "Close")}</button></div>`, true);
  box._onClose = () => api(J, { method: "POST", body: { action: "close" } }).catch(() => { });
  box.querySelector("[data-x]").onclick = closeModal;
  const mid = box.dataset.mid;
  let snaps;
  try { snaps = (await api(J, { method: "POST", body: { action: "snapshots" } })).snapshots; }
  catch (e) { if (box.dataset.mid === mid) { $("#cvErr").textContent = e.message; $("#cvSnap").innerHTML = ""; } return; }
  if (box.dataset.mid !== mid) return;
  if (!snaps.length) { $("#cvSnap").innerHTML = `<option>${tr("v cloudu zatím žádná verze není", "no version in the cloud yet")}</option>`; return; }
  $("#cvSnap").innerHTML = snaps.map((x, i) => `<option value="${esc(x.id)}">${dt(Date.parse(x.time) / 1000)}${x.size ? " · " + bytes(x.size) : ""}${i === 0 ? tr(" (nejnovější)", " (latest)") : ""}</option>`).join("");
  $("#cvOpen").disabled = false;
  let vid = "";
  const dl = path => `/api/pair/in/download?id=${vid}&path=${encodeURIComponent(path)}&label=${encodeURIComponent(job.name.replace(/[^A-Za-z0-9_-]+/g, "_"))}`;
  const show = async path => {
    $("#cvErr").textContent = "";
    let r; try { r = await api(`/api/pair/in/browse?id=${vid}&path=${encodeURIComponent(path)}`); } catch (e) { $("#cvErr").textContent = e.message; return; }
    const parts = r.path ? r.path.split("/") : [], join = n => (r.path ? r.path + "/" : "") + n;
    const crumbs = [`<a href="#" data-cv="">${esc(DL(job.source))}</a>`].concat(parts.map((x, i) => `<a href="#" data-cv="${esc(parts.slice(0, i + 1).join("/"))}">${esc(x)}</a>`)).join(" / ");
    $("#cvList").innerHTML = `<div class="row pv-head"><span class="pv-crumbs" data-noi18n>${crumbs}</span><span class="spacer"></span><a class="btn sm" href="${dl(r.path)}" download>${tr("Stáhnout tuto složku (ZIP)", "Download this folder (ZIP)")}</a></div>
      <div class="table-wrap"><table><thead><tr><th>${tr("Název", "Name")}</th><th class="num">${tr("Velikost", "Size")}</th><th>${tr("Změněno", "Modified")}</th><th></th></tr></thead><tbody data-noi18n>
      ${r.items.map(i => `<tr><td>${i.dir ? `<a href="#" data-cv="${esc(join(i.name))}">📁 ${esc(i.name)}</a>` : esc(i.name)}</td><td class="num">${i.dir ? "" : bytes(i.size)}</td><td>${dt(i.mtime)}</td>
        <td class="actions"><button class="btn sm" data-cv-rs="${esc(join(i.name))}">${tr("Obnovit", "Restore")}</button><a class="btn sm ghost" href="${dl(join(i.name))}" download>${i.dir ? "ZIP" : tr("Stáhnout", "Download")}</a></td></tr>`).join("") || `<tr><td colspan="4" class="muted">${tr("Prázdná složka", "Empty folder")}</td></tr>`}
      </tbody></table></div>${r.truncated ? `<p class="muted">${tr("Zobrazeno prvních 5000 položek.", "First 5000 items shown.")}</p>` : ""}`;
    $$("[data-cv]", box).forEach(a => a.onclick = e => { e.preventDefault(); show(a.dataset.cv); });
    $$("[data-cv-rs]", box).forEach(bt => bt.onclick = async () => { bt.disabled = true; $("#cvErr").textContent = ""; bt.textContent = tr("obnovuji…", "restoring…");
      try { const x = await api(J, { method: "POST", body: { action: "restore", view: vid, path: bt.dataset.cvRs } }); toast(tr("Obnoveno: ", "Restored: ") + x.dst); bt.textContent = "✓"; }
      catch (e) { $("#cvErr").textContent = e.message; bt.disabled = false; bt.textContent = tr("Obnovit", "Restore"); } });
  };
  $("#cvOpen").onclick = async () => {
    const ok = $("#cvOpen"); ok.disabled = true; $("#cvMsg").textContent = tr("otevírám verzi z cloudu…", "opening the version from the cloud…");
    try { vid = (await api(J, { method: "POST", body: { action: "open", snap: $("#cvSnap").value } })).id; $("#cvMsg").textContent = ""; await show(""); }
    catch (e) { $("#cvErr").textContent = e.message; $("#cvMsg").textContent = ""; }
    ok.disabled = false;
  };
}

// Smazat úlohu zálohy do cloudu – volitelně i celou zálohu z bucketu (pak se za ni nic neplatí); nejde vrátit
function cloudDeleteDialog(j) {
  const box = modal(`<h2 data-noi18n>${tr("Smazat úlohu", "Delete job")} „${esc(j.name)}“</h2>
    <p data-noi18n>${tr("Smaže se úloha a přístup k B2 uložený v tomto NASu.", "The job and the B2 access stored in this NAS are deleted.")}</p>
    <label class="check" data-noi18n><input type="checkbox" id="cdPurge"> <span class="ck"><span><b>${tr("Smazat i celou zálohu v cloudu", "Also delete the whole backup in the cloud")}</b></span>
      <small class="hint">${tr(`Holbox smaže z bucketu „${esc(j.bucket)}“ všechny soubory zálohy (<code>${esc(j.prefix)}</code>) včetně skrytých starých verzí – pak se za ni nic neplatí. Ostatní data v bucketu zůstanou. <b>Nejde to vrátit</b> – ze zálohy už nepůjde nic obnovit.`,
        `Holbox deletes all files of the backup (<code>${esc(j.prefix)}</code>) from the bucket “${esc(j.bucket)}”, including hidden old versions – then nothing is billed for it. Other data in the bucket stays. <b>This cannot be undone</b> – nothing can be restored from the backup any more.`)}</small></span></label>
    <label class="hidden" id="cdCfmL" data-noi18n>${tr("Pro potvrzení napiš název úlohy", "To confirm, type the job name")} <b>${esc(j.name)}</b><input id="cdCfm" autocomplete="off"></label>
    <p class="muted" id="cdKeep" data-noi18n>${tr("Bez zaškrtnutí zálohy v cloudu zůstanou – obnovit je půjde se záchranným listem, smazat v Backblaze (Browse Files).", "Unticked, the backups stay in the cloud – restore them with the rescue sheet, delete them in Backblaze (Browse Files).")}</p>
    <div class="err" id="cdErr"></div>
    <div class="modal-actions" data-noi18n><button class="btn" data-x>${tr("Zpět", "Back")}</button><button class="btn danger solid" id="cdOk">${tr("Smazat úlohu", "Delete job")}</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#cdPurge").onchange = () => { const on = $("#cdPurge").checked;
    $("#cdCfmL").classList.toggle("hidden", !on); $("#cdKeep").classList.toggle("hidden", on);
    $("#cdOk").textContent = on ? tr("Smazat úlohu i zálohu v cloudu", "Delete the job and the cloud backup") : tr("Smazat úlohu", "Delete job"); };
  $("#cdOk").onclick = async () => {
    const purge = $("#cdPurge").checked, ok = $("#cdOk");
    if (purge && $("#cdCfm").value.trim() !== j.name) { $("#cdErr").textContent = tr("napiš přesně název úlohy", "type the exact job name"); return; }
    ok.disabled = true;
    try { await api("/api/backup", { method: "DELETE", body: { id: j.id, purge, confirm: $("#cdCfm").value.trim() } });
      closeModal(); toast(purge ? tr("Úloha smazána – záloha se maže z cloudu, výsledek uvidíš ve zvonečku", "Job deleted – the backup is being deleted from the cloud, see the bell for the result") : tr("Úloha smazána", "Job deleted")); render(); }
    catch (e) { $("#cdErr").textContent = e.message; ok.disabled = false; }
  };
}
