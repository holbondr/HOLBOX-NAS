// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Ondrej Holba
"use strict";
// Holbox NAS – Aplikace → Virtuální počítače: vlastní systém z ISO (Windows, Linux, router…), oddělený od NASu.
// Sekce na přehledu aplikací, průvodce vytvořením (předvolby), detail (ovládání, mechaniky CD, snapshoty), knihovna ISO.
// Konzole = samostatné okno /static/konzole.html (noVNC). API: /api/pc, /api/pc/iso… (archaweb/pc.py).

const PC_PRESET = {
  windows: { cs: "Windows 11", en: "Windows 11", d: ["Windows 11 i 10 z ISO od Microsoftu. UEFI, Secure Boot a TPM 2.0 jsou nastavené, disk a síť fungují bez ovladačů.", "Windows 11 or 10 from a Microsoft ISO. UEFI, Secure Boot and TPM 2.0 are set, disk and network work without drivers."], c: "#0078d4", t: "⊞" },
  linux: { cs: "Linux a další systémy", en: "Linux and other systems", d: ["Ubuntu, Debian, Fedora… nebo jiný systém – z instalačního ISO, nebo z hotového obrazu disku (.img).", "Ubuntu, Debian, Fedora… or another system – from an installation ISO or a ready-made disk image (.img)."], c: "#e95420", t: "🐧" },
};
// předvybrané ISO podle názvu souboru (jen když k systému pasuje – Windows nesmí dostat ISO Linuxu)
// (dřívější předvolba „other“ = Jiný systém se od 1.71.3 zobrazuje jako Linux a další systémy – nastavení bylo stejné)
const PC_GUESS = { windows: /win/i, linux: /^(?!.*(win|virtio)).*\.iso$/i };
const PC_VIRTIO = "https://fedorapeople.org/groups/virt/virtio-win/direct-downloads/stable-virtio/virtio-win.iso";
// USB zařízení k předání: bez úložišť (USB disky, rámečky, flash disky) – předání by NASu vzalo disk, a protože se předává
// podle výrobce:modelu, i všechny stejné rámečky najednou. Už přiřazené (i odpojené) zůstanou vidět, aby šly odškrtnout.
function pcUsbList(a, assigned) {
  const all = a.usb || [], stor = new Set(all.filter(u => u.storage).map(u => u.vid + ":" + u.pid));
  return [...all.filter(u => !stor.has(u.vid + ":" + u.pid)), ...(assigned || []).filter(u => !all.some(x => x.vid === u.vid && x.pid === u.pid && !stor.has(u.vid + ":" + u.pid)))]
    .filter((u, i, arr) => arr.findIndex(x => x.vid === u.vid && x.pid === u.pid) === i);
}
const PC_USB_NOTE = () => `<p class="muted" style="font-size:12.5px;margin:4px 0 0">${tr("USB disky a rámečky s disky se nenabízí – patří NASu.", "USB disks and disk enclosures are not offered – they belong to the NAS.")}</p>`;
const pcLogo = p => { const x = PC_PRESET[p] || PC_PRESET.linux; return `<span class="pc-logo" style="background:${x.c}" aria-hidden="true">${x.t}</span>`; };
const pcName = p => { const x = PC_PRESET[p] || PC_PRESET.linux; return LANG === "en" ? x.en : x.cs; };
const isoBase = p => String(p || "").split("/").pop();
const pcConsole = v => window.open(`/static/konzole.html?vm=${encodeURIComponent(v.name)}&t=${encodeURIComponent((v.conf || {}).title || v.name)}&lang=${LANG}`,
  "konzole-" + v.name, "width=1100,height=760");
const pcApi = (body) => api("/api/pc", { method: "POST", body });
let PC_UP = null;                                  // probíhající nahrávání ISO (přežije obnovení stránky v rámci okna)

function pcState(v) {
  const inst = v.install || {}, st = v.state, a = v.action, now = srvNow();
  const recent = a && now - a.t < 300 && a.t - now < 60;
  if (!v.installed && (v.installing || (inst.step && !inst.finished))) return ["info", tr("VYTVÁŘÍ SE", "CREATING")];
  if (!v.installed && inst.error) return ["bad", tr("CHYBA", "ERROR")];
  if (v.disk_missing && st !== "active") return ["bad", tr("CHYBÍ DISK", "DISK MISSING")];
  if (recent && a.action === "stop" && st === "active" && !(v.since && v.since > a.t + 2)) return ["info", tr("VYPÍNÁ SE", "SHUTTING DOWN")];
  const rbStarted = a && a.phase === "start" && st === "active" && v.since && v.since >= (a.pt || a.t) - 2;   // po návratu už zase běží
  if (recent && a.action === "rollback" && !["done", "failed"].includes(a.phase) && !rbStarted) return ["info", tr("VRACÍ SE", "REVERTING")];
  if (st === "active") return ["ok", tr("BĚŽÍ", "RUNNING")];
  if (st === "activating" || (recent && (a.action === "start" || a.action === "restart") && st !== "failed")) return ["info", tr("STARTUJE", "STARTING")];
  if (st === "deactivating") return ["info", tr("VYPÍNÁ SE", "SHUTTING DOWN")];
  if (st === "failed") return ["bad", tr("CHYBA", "ERROR")];
  return ["", tr("VYPNUTO", "OFF")];
}

// ------------------------------------------------------------ sekce na přehledu aplikací
function pcSection(pc) {
  if (!pc) return "";
  const vms = pc.vms || [], nIso = ((pc.iso || {}).items || []).length;
  const card = v => {
    const c = v.conf || {}, s = pcState(v), run = v.state === "active";
    return `<div class="app-cell with-acts"><div class="app-acts">${run && v.console ? `<button type="button" class="btn sm" data-pc-con="${esc(v.name)}">${tr("Konzole", "Console")} ↗</button>` : ""}
      <button type="button" class="btn sm" data-pc-open="${esc(v.name)}">${ic("sliders", "sm")}${tr("Správa", "Manage")}</button></div>
      <button class="app-tile on has-open" data-pc-open="${esc(v.name)}">${pcLogo(c.preset)}
      <span class="app-tt"><b data-noi18n>${esc(c.title || v.name)}</b><span class="badge ${s[0]}">${s[1]}</span>
      <small>${esc(pcName(c.preset))} · ${tr("paměť", "memory")} ${ram((c.ram_mb || 0) * 1048576)}${v.ip ? ` · <span data-noi18n>${esc(v.ip)}</span>` : ""}</small></span></button></div>`;
  };
  return `<h3 class="app-sec">${tr("Virtuální počítače", "Virtual computers")}</h3>
    <p class="muted" style="margin:-4px 0 10px;font-size:13px">${tr("Vlastní systém z ISO – Windows, Linux, router… Běží odděleně od NASu, k jeho datům ani systému se nedostane.",
      "Your own system from an ISO – Windows, Linux, a router… It runs separately from the NAS and cannot reach its data or system.")}</p>
    ${pc.error ? `<div class="notice bad">${esc(tr(pc.error))}</div>` : ""}
    <div class="app-grid">${vms.map(card).join("")}
      <div class="app-cell"><button class="app-tile pc-new" id="pcNew"><span class="pc-logo plus" aria-hidden="true">+</span>
        <span class="app-tt"><b>${tr("Nový virtuální počítač", "New virtual computer")}</b><small class="app-desc">${tr("Windows 11, Linux nebo jiný systém z ISO či obrazu disku.", "Windows 11, Linux or another system from an ISO or disk image.")}</small></span></button></div>
      <div class="app-cell"><button class="app-tile" id="pcIso"><span class="pc-logo iso" aria-hidden="true">💿</span>
        <span class="app-tt"><b>${tr("Knihovna ISO", "ISO library")}</b><small class="app-desc">${nIso ? tr(`${nIso} ${nIso === 1 ? "soubor" : nIso < 5 ? "soubory" : "souborů"} – nahrát, stáhnout z odkazu, smazat`, `${nIso} file${nIso === 1 ? "" : "s"} – upload, download from a link, delete`)
          : tr("Instalační obrazy systémů – nahraj z počítače, stáhni z odkazu nebo zkopíruj do sdílené složky ISO.", "System installation images – upload from a computer, download from a link or copy into the shared ISO folder.")}</small></span></button></div>
    </div>`;
}
function pcSectionBind() {
  $$("[data-pc-open]").forEach(b => b.onclick = () => { APP_VIEW = "pc:" + b.dataset.pcOpen; render(); });
  $$("[data-pc-con]").forEach(b => b.onclick = e => { e.stopPropagation(); pcConsole({ name: b.dataset.pcCon, conf: { title: b.closest(".app-cell").querySelector("b").textContent } }); });
  $("#pcNew")?.addEventListener("click", () => { APP_VIEW = "pc-new"; render(); });
  $("#pcIso")?.addEventListener("click", () => { APP_VIEW = "pc-iso"; render(); });
}
function pcMemParts(pc) {
  return ((pc && pc.vms) || []).filter(v => v.installed && v.conf).map(v => [v.conf.title, v.conf.ram_mb * 1048576]);
}

// zavřená hláška o nepovedeném stažení (pamatuje si čas chyby – nová chyba se zase ukáže)
function pcLS(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { } return null; }

function pcPage(a, pc, view) {
  if (view === "pc-iso") return pcIsoPage(pc);
  if (view === "pc-new") return pcNewPage(a, pc);
  const v = (pc.vms || []).find(x => "pc:" + x.name === view);
  if (!v) { APP_VIEW = null; return render(); }
  pcDetail(a, pc, v);
}

// ------------------------------------------------------------ průvodce: nový virtuální počítač
let PC_NEW = { preset: null };
function pcNewPage(a, pc) {
  const p = PC_NEW.preset;
  if (!p) {
    main().innerHTML = `${appBack(tr("Nový virtuální počítač", "New virtual computer"))}<div id="apPage" data-noi18n>
      <p class="muted">${tr("Vyber, jaký systém do virtuálního počítače nainstaluješ – nastavení se mu přizpůsobí. Všechno jde později změnit.", "Choose which system you will install – the settings adapt to it. Everything can be changed later.")}</p>
      <div class="app-grid">${Object.keys(PC_PRESET).map(k => `<div class="app-cell"><button class="app-tile" data-pc-preset="${k}">${pcLogo(k)}<span class="app-tt"><b>${esc(pcName(k))}</b><small class="app-desc">${esc(tr(...PC_PRESET[k].d))}</small></span></button></div>`).join("")}</div></div>`;
    appBackBind();
    $$("[data-pc-preset]").forEach(b => b.onclick = () => { PC_NEW = { preset: b.dataset.pcPreset }; render(); });
    return;
  }
  const c = a.checks || {}, pr = (pc.presets || {})[p] || {}, isos = (pc.iso || {}).items || [], mem = pc.mem || {};
  const isImg = p === "linux" && !!PC_NEW.img;           // hotový obraz disku (.img) místo instalace z ISO
  const netDef = isImg ? "nat" : pr.net;                  // hotový systém (např. router) může po startu rozdávat adresy → nejdřív odděleně
  const cds = isos.filter(i => /\.iso$/i.test(i.name)), imgs = isos.filter(i => /\.img$/i.test(i.name));
  const virtio = cds.find(i => /virtio-win/i.test(i.name));
  const best = (a.pools || []).slice().sort((x, y) => y.avail - x.avail)[0];
  const maxRam = Math.max(1, Math.floor((mem.free_mb || 0) / 512) / 2);
  const ramDef = Math.min(pr.ram_mb / 1024, maxRam);
  const opt = (list, sel, empty) => `<option value="">${esc(empty)}</option>` + list.map(i => `<option value="${esc(i.path)}" ${i.path === sel ? "selected" : ""}>${esc(i.name)} (${bytes(i.size)})</option>`).join("");
  const checks = [];
  if (!c.kvm) checks.push(c.vm ? vmVirtHint(c) : tr("Procesor nemá zapnutou virtualizaci (Intel VT-x / AMD-V v BIOSu) – virtuální počítač nepůjde spustit.", "The CPU has virtualization turned off (Intel VT-x / AMD-V in the BIOS) – the virtual computer will not start."));
  if (!c.bridge) checks.push(tr("Síť v domácí síti potřebuje most – připravíš ho u Home Assistantu, nebo zvol níže oddělenou síť.", "A home network connection needs a bridge – prepare it at Home Assistant, or pick the separate network below."));
  main().innerHTML = `${appBack(tr("Nový virtuální počítač", "New virtual computer"))}<div id="apPage" data-noi18n>
    <div class="card block"><div class="row" style="gap:12px;align-items:center">${pcLogo(p)}<div style="flex:1"><h2 style="margin:0">${esc(pcName(p))}</h2><div class="muted">${esc(tr(...PC_PRESET[p].d))}</div></div>
      <button class="btn sm ghost" id="pcPreAgain">${tr("Změnit systém", "Change system")}</button></div>
      ${checks.map(t => `<div class="notice warn">${t}</div>`).join("")}
      ${p === "linux" ? `<div class="row" style="gap:8px;margin:4px 0 10px"><span class="muted">${tr("Instalovat z:", "Install from:")}</span>
        <button class="btn sm ${isImg ? "" : "primary"}" data-pc-src="">${tr("ISO (CD/DVD)", "ISO (CD/DVD)")}</button>
        <button class="btn sm ${isImg ? "primary" : ""}" data-pc-src="img">${tr("Obraz disku (.img)", "Disk image (.img)")}</button></div>` : ""}
      ${p === "windows" ? `<div class="notice info">${tr(`ISO Windows 11 stáhneš na <a href="https://www.microsoft.com/software-download/windows11" target="_blank" rel="noopener">microsoft.com ↗</a> (Stáhnout image disku Windows 11 (ISO)) a nahraješ do Knihovny ISO. Pro rychlejší disk a síť můžeš do druhé mechaniky vložit ovladače <b>virtio-win.iso</b>${virtio ? " – už je v knihovně" : ` <button class="btn sm" id="pcGetVirtio">Stáhnout virtio-win do knihovny</button>`}.`,
        `Download the Windows 11 ISO at <a href="https://www.microsoft.com/software-download/windows11" target="_blank" rel="noopener">microsoft.com ↗</a> (Download Windows 11 Disk Image (ISO)) and upload it to the ISO library. For a faster disk and network you can put the <b>virtio-win.iso</b> drivers into the second drive${virtio ? " – it is already in the library" : ` <button class="btn sm" id="pcGetVirtio">Download virtio-win to the library</button>`}.`)}</div>` : ""}
      ${isImg ? `<div class="notice info">${tr(`Obraz disku se zkopíruje na disk virtuálního počítače a ten z něj rovnou nastartuje – nic se neinstaluje. Obraz (.img nebo .img.gz) stáhni do <b>Knihovny ISO</b> přes Stáhnout z odkazu – zabalený se rozbalí sám.`,
        `The disk image is copied onto the virtual computer's disk and it boots from it straight away – nothing is installed. Download the image (.img or .img.gz) into the <b>ISO library</b> via Download from a link – a packed one unpacks itself.`)}</div>
      <div class="notice warn">${tr("Hotový systém (třeba router) může hned po startu rozdávat adresy (DHCP) – v domácí síti by se pral s tvým routerem. Proto začíná v <b>oddělené síti</b>; do domácí ho přepni v Nastavení, až ověříš, že adresy nerozdává.",
        "A ready-made system (e.g. a router) may hand out addresses (DHCP) right after start – in the home network it would fight your router. That is why it starts in a <b>separate network</b>; switch it to the home network in Settings once you have checked it does not hand out addresses.")}</div>` : ""}
      <div class="form-grid pc-form">
        <label>${tr("Název", "Name")}<input id="pcTitle" maxlength="40" value="${esc(pcName(p))}"></label>
        ${isImg ? `<label>${tr("Obraz disku (.img)", "Disk image (.img)")}<select id="pcImg">${opt(imgs, imgs[0] && imgs[0].path, tr("— vyber z knihovny —", "— choose from the library —"))}</select></label>`
          : `<label>${tr("Instalační ISO", "Installation ISO")}<select id="pcIso1">${opt(cds.filter(i => i !== virtio), (cds.find(i => i !== virtio && PC_GUESS[p].test(i.name)) || {}).path, tr("— zatím bez ISO —", "— no ISO yet —"))}</select></label>`}
        <label>${tr("Disk na poolu", "Disk on pool")}<select id="pcPool">${(a.pools || []).map(x => `<option value="${esc(x.name)}" ${best && x.name === best.name ? "selected" : ""}>${esc(x.label)} – ${tr("volné", "free")} ${bytes(x.avail)}</option>`).join("")}</select></label>
        <label>${tr("Velikost disku (GB)", "Disk size (GB)")}<input id="pcDisk" type="number" min="1" max="16384" value="${pr.disk_gb}"><small class="muted">${tr("Místo se zabírá až podle obsahu.", "Space is used only as the contents grow.")}</small></label>
        <label>${tr("Paměť (GB)", "Memory (GB)")}<input id="pcRam" type="number" min="1" step="0.5" max="${maxRam}" value="${ramDef}"><small class="muted">${tr("volné pro virtuální stroje", "free for virtual machines")} ${ram((mem.free_mb || 0) * 1048576)}</small></label>
        <label>${tr("Procesor – jádra", "CPU cores")}<select id="pcCpus">${Array.from({ length: pc.cpus || 1 }, (_, i) => i + 1).map(n => `<option ${n === Math.min(pr.cpus, pc.cpus || 1) ? "selected" : ""}>${n}</option>`).join("")}</select></label>
        <label>${tr("Síť", "Network")}<select id="pcNet">
          <option value="bridge" ${c.bridge ? (netDef === "bridge" ? "selected" : "") : "disabled"}>${tr("V domácí síti – vlastní IP adresa", "In the home network – own IP address")}</option>
          <option value="nat" ${c.bridge && netDef === "bridge" ? "" : "selected"}>${tr("Oddělená – jen internet, domácí síť nevidí", "Separate – internet only, cannot see the home network")}</option>
          <option value="none">${tr("Bez sítě", "No network")}</option></select>${vmNetHint(c)}</label>
      </div>
      <label class="check"><input type="checkbox" id="pcAuto"> ${tr("Spouštět se zapnutím NASu", "Start when the NAS starts")}</label>
      <label class="check"><input type="checkbox" id="pcSnap" checked> ${tr("Automatické snapshoty disku (denně, posledních 7)", "Automatic disk snapshots (daily, last 7)")}</label>
      <details class="pc-adv"><summary>${tr("Pokročilé", "Advanced")}</summary><div class="form-grid pc-form">
        ${isImg ? "" : `<label>${tr("Druhá mechanika (ovladače)", "Second drive (drivers)")}<select id="pcIso2">${opt(cds, p === "windows" && virtio ? virtio.path : "", tr("— prázdná —", "— empty —"))}</select></label>`}
        <label>${tr("Firmware", "Firmware")}<select id="pcFw"><option value="uefi">UEFI</option><option value="uefi-sb">UEFI + Secure Boot</option><option value="bios">BIOS (legacy)</option></select></label>
        <label>${tr("Disk připojený jako", "Disk attached as")}<select id="pcBus"><option value="virtio">VirtIO (${tr("nejrychlejší", "fastest")})</option><option value="sata">SATA (${tr("bez ovladačů", "no drivers")})</option></select></label>
        <label>${tr("Síťová karta", "Network card")}<select id="pcNic"><option value="virtio">VirtIO (${tr("nejrychlejší", "fastest")})</option><option value="e1000e">Intel e1000e (${tr("bez ovladačů", "no drivers")})</option></select></label>
        <label class="check" style="align-self:end"><input type="checkbox" id="pcTpm"> TPM 2.0</label>
      </div>
      ${pcUsbList(a).length ? `<div class="pc-usb"><b>${tr("USB zařízení předaná počítači", "USB devices passed to the computer")}</b>${pcUsbList(a).map(u => `<label class="check"><input type="checkbox" data-pc-usb="${esc(u.vid)}:${esc(u.pid)}" data-name="${esc(u.name || "")}"> ${esc(u.name || u.vid + ":" + u.pid)}</label>`).join("")}${PC_USB_NOTE()}</div>` : ""}
      </details>
      <div class="err" id="pcErr"></div>
      <div class="row" style="margin-top:12px"><span class="spacer"></span><button class="btn" id="pcToIso">${tr("Knihovna ISO", "ISO library")}</button><button class="btn primary" id="pcCreate" ${c.kvm ? "" : "disabled"}>${tr("Vytvořit", "Create")}</button></div>
    </div></div>`;
  appBackBind();
  $("#pcFw").value = pr.firmware; $("#pcBus").value = pr.disk_bus; $("#pcNic").value = pr.nic; $("#pcTpm").checked = !!pr.tpm;
  $("#pcFw").onchange = () => { if ($("#pcFw").value === "bios") $("#pcTpm").checked = false; };
  $("#pcPreAgain").onclick = () => { PC_NEW = { preset: null }; render(); };
  $$("[data-pc-src]").forEach(b => b.onclick = () => { PC_NEW.img = !!b.dataset.pcSrc; render(); });
  $("#pcToIso").onclick = () => { APP_VIEW = "pc-iso"; render(); };
  $("#pcGetVirtio")?.addEventListener("click", () => pcFetchDialog(pc, PC_VIRTIO));
  $("#pcCreate").onclick = async () => {
    const b = $("#pcCreate"), img = isImg ? $("#pcImg").value : "";
    if (isImg && !img) { $("#pcErr").textContent = tr("Vyber obraz disku z knihovny.", "Choose a disk image from the library."); return; }
    b.disabled = true; $("#pcErr").textContent = "";
    try {
      const r = await pcApi({
        action: "create", title: $("#pcTitle").value, preset: p, pool: $("#pcPool").value, disk_gb: +$("#pcDisk").value,
        ram_mb: Math.round(+$("#pcRam").value * 1024), cpus: +$("#pcCpus").value, net: $("#pcNet").value,
        firmware: $("#pcFw").value, disk_bus: $("#pcBus").value, nic: $("#pcNic").value, tpm: $("#pcTpm").checked,
        iso: isImg ? [] : [$("#pcIso1").value, $("#pcIso2") ? $("#pcIso2").value : ""], disk_image: img,
        autostart: $("#pcAuto").checked, snapshots: $("#pcSnap").checked,
        usb: $$("[data-pc-usb]").filter(x => x.checked).map(x => ({ vid: x.dataset.pcUsb.split(":")[0], pid: x.dataset.pcUsb.split(":")[1], name: x.dataset.name })),
      });
      PC_NEW = { preset: null }; APP_VIEW = "pc:" + r.name; render();
    } catch (e) { $("#pcErr").textContent = e.message; b.disabled = false; }
  };
}

// ------------------------------------------------------------ detail virtuálního počítače
function pcDetail(a, pc, v) {
  const c = v.conf || {}, s = pcState(v), run = v.state === "active", inst = v.install || {};
  const isos = ((pc.iso || {}).items || []);
  let body;
  if (!v.installed) {
    body = `<div class="card ha-hero"><div class="ha-logo">${pcLogo(c.preset)}</div><div class="ha-hero-txt">
      <h2>${inst.error ? tr("Vytvoření se nepovedlo", "Creation failed") : tr("Vytvářím virtuální počítač…", "Creating the virtual computer…")}</h2>
      ${inst.error ? `<div class="notice bad">${esc(tr(inst.msg || ""))}</div><button class="btn danger" id="pcDrop">${tr("Odebrat", "Remove")}</button>`
        : `<p class="muted">${esc(tr(inst.msg || ""))}</p><p class="muted" style="font-size:12.5px">${tr("Poprvé se instalují programy pro virtualizaci (pár minut). Stránku můžeš zavřít.", "The first time, virtualization software is installed (a few minutes). You can close the page.")}</p><div class="bar ha-bar run"><span style="width:${Math.max(5, ((inst.step || 1) - 0.5) / 3 * 100)}%"></span></div>`}</div></div>`;
  } else {
    const snaps = (v.snapshots || []).slice().reverse(), media = v.media || [{}, {}];
    const usbNow = (a.usb || []).map(u => u.vid + ":" + u.pid);
    const netTxt = { bridge: tr("v domácí síti", "home network"), nat: tr("oddělená (jen internet)", "separate (internet only)"), none: tr("bez sítě", "none") }[c.net || "bridge"];
    const stopping = s[1] === tr("VYPÍNÁ SE", "SHUTTING DOWN");
    body = `<div class="card ha-run">
      <div class="ha-run-head">${pcLogo(c.preset)}
        <div style="flex:1;min-width:0"><h2><span data-noi18n>${esc(c.title)}</span> <span class="badge ${s[0]}">${s[1]}</span></h2>
          <div class="muted">${esc(pcName(c.preset))}${v.ip ? ` · <span data-noi18n>${esc(v.ip)}</span>` : run && c.net === "bridge" ? ` · ${tr("IP adresa se ukáže, až ji systém dostane", "the IP address shows once the system gets one")}` : ""}</div></div>
        <div class="row">${run ? `<button class="btn primary" id="pcCon" ${v.console ? "" : "disabled"}>${tr("Otevřít konzoli", "Open console")} ↗</button>` : `<button class="btn primary" id="pcStartCon" ${v.disk_missing ? "disabled" : ""}>${tr("Spustit a otevřít konzoli", "Start and open console")}</button>`}</div></div>
      ${v.disk_missing && !run ? `<div class="notice bad">${v.pool_present ? tr("Disk virtuálního počítače v poolu chybí (byl smazán).", "The virtual computer's disk is missing from the pool (it was deleted).") : tr(`Pool <b>${esc(PL(c.pool))}</b> s diskem není připojený – připoj ho v Úložiště a disky (Importovat).`, `Pool <b>${esc(PL(c.pool))}</b> with the disk is not connected – connect it in Storage and disks (Import).`)}</div>` : ""}
      ${v.state === "failed" ? `<div class="notice bad">${tr("Virtuální počítač se nepodařilo spustit nebo spadl. Podrobnosti jsou ve zvonečku.", "The virtual computer failed to start or crashed. Details are in the bell.")}</div>` : ""}
      ${stopping ? `<div class="notice info">${tr("Systém ve virtuálním počítači se vypíná. Když nereaguje (třeba ještě není nainstalovaný), použij <b>Vypnout natvrdo</b> – nejdéle za 2 minuty se vypne sám.", "The system in the virtual computer is shutting down. If it does not respond (e.g. it is not installed yet), use <b>Force off</b> – it powers off by itself within 2 minutes.")}</div>` : ""}
      ${run && v.restart_needed ? `<div class="notice warn ha-pending"><span>${tr("Změněné nastavení se projeví po restartu virtuálního počítače.", "Changed settings take effect after the virtual computer restarts.")}</span><button class="btn sm primary" data-pc="restart">${tr("Restartovat teď", "Restart now")}</button></div>` : ""}
      <div class="ha-stats">
        <div><span>${tr("Procesor", "CPU")}</span><b>${run && v.cpu != null ? String(v.cpu).replace(".", LANG === "en" ? "." : ",") + " %" : "–"}</b><small>${c.cpus} ${tr(c.cpus === 1 ? "jádro" : c.cpus < 5 ? "jádra" : "jader", c.cpus === 1 ? "core" : "cores")}</small></div>
        <div><span>${tr("Paměť", "Memory")}</span><b>${run && v.rss ? ram(v.rss) : "–"}</b><small>${tr("přiděleno", "assigned")} ${ram(c.ram_mb * 1048576)}</small></div>
        <div><span>${tr("Disk", "Disk")}</span><b>${v.disk ? bytes(v.disk.used) : "–"}</b><small>${tr("velikost", "size")} ${v.disk ? bytes(v.disk.size) : "–"} · ${esc(PL(c.pool))}</small></div>
        <div><span>${tr("Síť", "Network")}</span><b style="font-size:15px">${esc(netTxt)}</b><small>${c.nic === "e1000e" ? "Intel e1000e" : "VirtIO"}${c.tpm ? " · TPM 2.0" : ""}${c.firmware === "uefi-sb" ? " · Secure Boot" : c.firmware === "bios" ? " · BIOS" : " · UEFI"}</small></div>
        <div><span>${tr("Spouštět s NASem", "Start with the NAS")}</span><b>${c.autostart ? tr("ano", "yes") : tr("ne", "no")}</b><small>${run && v.since ? tr("doba běhu ", "uptime ") + dur(srvNow() - v.since) : ""}</small></div>
      </div>
      <div class="row ha-btns">
        ${run ? `<button class="btn" data-pc="stop">${tr("Vypnout", "Shut down")}</button><button class="btn" data-pc="restart">${tr("Restartovat", "Restart")}</button><button class="btn danger" id="pcKill">${tr("Vypnout natvrdo", "Force off")}</button>`
          : `<button class="btn" data-pc="start" ${v.disk_missing ? "disabled" : ""}>${tr("Spustit bez konzole", "Start without console")}</button>`}
        <span class="spacer"></span><button class="btn" id="pcSet">${ic("sliders", "sm")}${tr("Nastavení", "Settings")}</button><button class="btn danger ghost" id="pcDel">${tr("Odebrat…", "Remove…")}</button>
      </div></div>
    <div class="card block"><div class="card-head"><h2>${tr("Mechaniky CD/DVD", "CD/DVD drives")}</h2><span class="spacer"></span><button class="btn sm" id="pcLib">${tr("Knihovna ISO", "ISO library")}</button></div>
      <p class="muted" style="font-size:12.5px;margin:0 0 8px">${tr("ISO jde vyměnit i za běhu – jako vložit jiné CD. Počítač startuje z disku; prázdný disk (nová instalace) přeskočí a nastartuje z CD.", "The ISO can be swapped while running – like inserting another CD. The computer boots from its disk; an empty disk (new install) is skipped and it boots from the CD.")}</p>
      <table><tbody>${[0, 1].map(i => { const m = media[i] || {}; return `<tr><td style="width:110px"><b>${tr("Mechanika", "Drive")} ${i + 1}</b></td>
        <td data-noi18n>${m.path ? esc(isoBase(m.path)) + (m.present ? "" : ` <span class="badge bad">${tr("soubor chybí", "file missing")}</span>`) : `<span class="muted">${tr("prázdná", "empty")}</span>`}</td>
        <td class="actions"><select data-pc-media="${i}"><option value="">${tr("— vysunout / prázdná —", "— eject / empty —")}</option>${isos.map(x => `<option value="${esc(x.path)}" ${x.path === m.path ? "selected" : ""}>${esc(x.name)}</option>`).join("")}</select></td></tr>`; }).join("")}</tbody></table></div>
    <div class="card block"><div class="card-head"><h2>${tr("Snapshoty disku", "Disk snapshots")}</h2><span class="spacer"></span><div class="row"><button class="btn sm" id="pcVolRestore">${tr("Obnovit ze zálohy…", "Restore from backup…")}</button><button class="btn sm" data-pc="snapshot">${tr("Vytvořit snapshot", "Create snapshot")}</button></div></div>
      <p class="muted" style="font-size:12.5px;margin:0 0 8px">${tr("Snapshot zachytí celý disk – před instalací ovladačů nebo aktualizací se k němu jde vrátit. Disk virtuálního počítače se zálohuje se svým poolem (Zálohování).", "A snapshot captures the whole disk – you can go back to it before installing drivers or updates. The disk is backed up with its pool (Backup).")}</p>
      ${snaps.length ? `<table><tbody>${snaps.map(x => `<tr><td data-noi18n>${esc(x.snap.replace(/^archa-vm-/, ""))}</td><td>${dt(x.created)}</td><td>${bytes(x.used)}</td>
        <td class="actions"><button class="btn sm" data-pc-rb="${esc(x.snap)}">${tr("Vrátit", "Revert")}</button>${x.snap.startsWith("archa-vm-") ? `<button class="btn sm ghost" data-pc-sd="${esc(x.snap)}">${tr("Smazat", "Delete")}</button>` : ""}</td></tr>`).join("")}</tbody></table>`
        : `<p class="muted">${tr("Zatím žádné snapshoty.", "No snapshots yet.")}</p>`}</div>`;
  }
  main().innerHTML = `${appBack(c.title || v.name)}<div id="apPage" data-noi18n>${body}</div>`;
  appBackBind();
  const N = v.name;
  $$("[data-pc]").forEach(b => b.onclick = () => act(() => pcApi({ action: b.dataset.pc, name: N }), { start: tr("Spouštím…", "Starting…"), stop: tr("Vypínám…", "Shutting down…"), restart: tr("Restartuji…", "Restarting…"), snapshot: tr("Snapshot vytvořen", "Snapshot created") }[b.dataset.pc]));
  $("#pcCon")?.addEventListener("click", () => pcConsole(v));
  $("#pcStartCon")?.addEventListener("click", () => { pcConsole(v); act(() => pcApi({ action: "start", name: N }), tr("Spouštím…", "Starting…")); });
  $("#pcKill")?.addEventListener("click", () => confirmBox(tr("Vypnout natvrdo?", "Force off?"), tr("Jako vytáhnout počítač ze zásuvky – neuložená data v něm se ztratí. Použij jen, když systém nereaguje na běžné vypnutí.", "Like pulling the plug – unsaved data in it is lost. Use only when the system does not respond to a normal shutdown."), tr("Vypnout natvrdo", "Force off"), () => pcApi({ action: "poweroff", name: N })));
  $$("[data-pc-media]").forEach(s => s.onchange = () => act(() => pcApi({ action: "media", name: N, slot: +s.dataset.pcMedia, path: s.value }), s.value ? tr("ISO vloženo", "ISO inserted") : tr("Mechanika vysunuta", "Drive ejected")));
  $$("[data-pc-rb]").forEach(b => b.onclick = () => confirmBox(tr("Vrátit disk ke snapshotu?", "Revert the disk to the snapshot?"), tr("Virtuální počítač se vypne, disk se vrátí do stavu ze snapshotu (novější změny se ztratí) a zase se spustí, pokud běžel.", "The virtual computer shuts down, the disk returns to the snapshot state (newer changes are lost) and it starts again if it was running."), tr("Vrátit", "Revert"), () => pcApi({ action: "rollback", name: N, snap: b.dataset.pcRb })));
  $$("[data-pc-sd]").forEach(b => b.onclick = () => act(() => pcApi({ action: "snap_delete", name: N, snap: b.dataset.pcSd }), tr("Snapshot smazán", "Snapshot deleted")));
  $("#pcLib")?.addEventListener("click", () => { APP_VIEW = "pc-iso"; render(); });
  $("#pcVolRestore")?.addEventListener("click", () => volRestoreDialog(c.zvol, c.title));
  $("#pcSet")?.addEventListener("click", () => pcSettings(a, pc, v));
  const del = () => pcRemoveDialog(v);
  $("#pcDel")?.addEventListener("click", del);
  $("#pcDrop")?.addEventListener("click", del);
}

function pcRemoveDialog(v) {
  const c = v.conf || {};
  const box = modal(`<h2>${tr("Odebrat virtuální počítač", "Remove the virtual computer")}</h2>
    <p>${tr("Virtuální počítač se vypne a odebere.", "The virtual computer shuts down and is removed.")}</p>
    <label class="check"><input type="checkbox" id="pcDelData" checked> ${tr("Smazat i jeho disk se vším, co je v něm (nejde vrátit)", "Also delete its disk with everything on it (cannot be undone)")}</label>
    <label>${tr("Pro potvrzení napiš", "To confirm type")} <b data-noi18n>${esc(c.title || v.name)}</b><input id="pcDelCfm" autocomplete="off"></label>
    <div class="err" id="pcDelErr"></div>
    <div class="modal-actions"><button class="btn" data-x>${tr("Zrušit", "Cancel")}</button><button class="btn danger solid" id="pcDelOk">${tr("Odebrat", "Remove")}</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#pcDelOk").onclick = async () => {
    $("#pcDelOk").disabled = true;
    try { await pcApi({ action: "uninstall", name: v.name, data: $("#pcDelData").checked, confirm: $("#pcDelCfm").value }); closeModal(); APP_VIEW = null; render(); toast(tr("Virtuální počítač odebrán", "Virtual computer removed")); }
    catch (e) { $("#pcDelErr").textContent = e.message; $("#pcDelOk").disabled = false; }
  };
}

function pcSettings(a, pc, v) {
  const c = v.conf, mem = pc.mem || {};
  const maxRam = Math.floor((mem.free_mb + c.ram_mb) / 512) / 2;
  const usbOn = (c.usb || []).map(u => u.vid + ":" + u.pid);
  const usb = pcUsbList(a, c.usb);
  const box = modal(`<h2>${tr("Nastavení", "Settings")} – <span data-noi18n>${esc(c.title)}</span></h2><div class="form-grid pc-form">
    <label>${tr("Název", "Name")}<input id="psTitle" maxlength="40" value="${esc(c.title)}"></label>
    <label>${tr("Paměť (GB)", "Memory (GB)")}<input id="psRam" type="number" min="1" step="0.5" max="${maxRam}" value="${c.ram_mb / 1024}"></label>
    <label>${tr("Procesor – jádra", "CPU cores")}<select id="psCpus">${Array.from({ length: pc.cpus || 1 }, (_, i) => i + 1).map(n => `<option ${n === c.cpus ? "selected" : ""}>${n}</option>`).join("")}</select></label>
    <label>${tr("Velikost disku (GB)", "Disk size (GB)")}<input id="psDisk" type="number" min="${c.disk_gb}" value="${c.disk_gb}"><small class="muted">${tr("Jen zvětšit – oddíl pak zvětši v systému virtuálního počítače.", "Grow only – then extend the partition inside the system.")}</small></label>
    <label>${tr("Síť", "Network")}<select id="psNet"><option value="bridge" ${(a.checks || {}).bridge ? "" : "disabled"}>${tr("V domácí síti – vlastní IP adresa", "In the home network – own IP address")}</option><option value="nat">${tr("Oddělená – jen internet", "Separate – internet only")}</option><option value="none">${tr("Bez sítě", "No network")}</option></select></label>
    <label>${tr("Síťová karta", "Network card")}<select id="psNic"><option value="virtio">VirtIO</option><option value="e1000e">Intel e1000e</option></select></label>
    <label>${tr("Disk připojený jako", "Disk attached as")}<select id="psBus"><option value="virtio">VirtIO</option><option value="sata">SATA</option></select><small class="muted">${tr("Změna po instalaci systému často znamená, že nenastartuje.", "Changing it after installing the system often means it will not boot.")}</small></label>
    <label class="check" style="align-self:end"><input type="checkbox" id="psTpm" ${c.tpm ? "checked" : ""} ${c.firmware === "bios" ? "disabled" : ""}> TPM 2.0</label></div>
    <label class="check"><input type="checkbox" id="psAuto" ${c.autostart ? "checked" : ""}> ${tr("Spouštět se zapnutím NASu", "Start when the NAS starts")}</label>
    <label class="check"><input type="checkbox" id="psSnap" ${c.snapshots ? "checked" : ""}> ${tr("Automatické snapshoty disku (denně, posledních 7)", "Automatic disk snapshots (daily, last 7)")}</label>
    ${usb.length ? `<div class="pc-usb"><b>${tr("USB zařízení", "USB devices")}</b>${usb.map(u => `<label class="check"><input type="checkbox" data-ps-usb="${esc(u.vid)}:${esc(u.pid)}" data-name="${esc(u.name || "")}" ${usbOn.includes(u.vid + ":" + u.pid) ? "checked" : ""}> <span data-noi18n>${esc(u.name || u.vid + ":" + u.pid)}</span></label>`).join("")}</div>` : ""}
    <div class="err" id="psErr"></div>
    <div class="modal-actions"><button class="btn" data-x>${tr("Zrušit", "Cancel")}</button><button class="btn primary" id="psOk">${tr("Uložit", "Save")}</button></div>`, true);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#psNet").value = c.net || "bridge"; $("#psNic").value = c.nic || "virtio"; $("#psBus").value = c.disk_bus || "virtio";
  $("#psOk").onclick = async () => {
    $("#psOk").disabled = true;
    try {
      await pcApi({ action: "settings", name: v.name, title: $("#psTitle").value, ram_mb: Math.round(+$("#psRam").value * 1024), cpus: +$("#psCpus").value,
        disk_gb: +$("#psDisk").value, net: $("#psNet").value, nic: $("#psNic").value, disk_bus: $("#psBus").value, tpm: $("#psTpm").checked,
        autostart: $("#psAuto").checked, snapshots: $("#psSnap").checked,
        usb: $$("[data-ps-usb]").filter(x => x.checked).map(x => ({ vid: x.dataset.psUsb.split(":")[0], pid: x.dataset.psUsb.split(":")[1], name: x.dataset.name })) });
      closeModal(); toast(tr("Nastavení uloženo", "Settings saved")); render();
    } catch (e) { $("#psErr").textContent = e.message; $("#psOk").disabled = false; }
  };
}

// ------------------------------------------------------------ knihovna ISO
function pcIsoPage(pc) {
  const iso = pc.iso || {}, dirs = iso.dirs || {}, items = iso.items || [], f = iso.fetch, pools = Object.keys(dirs);
  const fetching = iso.fetching || (f && ["start", "download", "check"].includes(f.state) && srvNow() - f.t < 120);
  const mv = iso.move, moving = iso.moving || (mv && ["start", "copy", "vm", "cleanup"].includes(mv.state) && srvNow() - mv.t < 120);
  const others = (pc.pools || []).filter(p => !(pools.length === 1 && dirs[p.name]));
  const share = n => `\\\\${location.hostname}\\${n}`;
  main().innerHTML = `${appBack(tr("Knihovna ISO", "ISO library"))}<div id="apPage" data-noi18n>
    ${!pools.length ? `<div class="card block"><h2>${tr("Založit knihovnu ISO", "Create the ISO library")}</h2>
      <p>${tr("Instalační obrazy (ISO) budou ve složce <b>ISO</b> na vybraném poolu. Když ji sdílíš v síti, zkopíruješ do ní ISO z Windows nebo Macu jako jiný soubor.", "Installation images (ISO) will live in an <b>ISO</b> folder on the chosen pool. When it is shared on the network you copy ISOs into it from Windows or a Mac like any other file.")}</p>
      <div class="row"><select id="isoPool">${(pc.pools || []).map(p => `<option value="${esc(p.name)}">${esc(p.label)} – ${tr("volné", "free")} ${bytes(p.avail)}</option>`).join("")}</select>
      <label class="check"><input type="checkbox" id="isoShare" checked> ${tr("Sdílet v síti jako ISO (všichni uživatelé NASu)", "Share on the network as ISO (all NAS users)")}</label>
      <button class="btn primary" id="isoSetup">${tr("Založit", "Create")}</button></div></div>`
    : `<div class="card block"><div class="card-head"><h2>${tr("Obrazy systémů", "System images")}</h2><span class="spacer"></span>
        <button class="btn" id="isoUp" ${moving ? "disabled" : ""}>${tr("Nahrát z počítače…", "Upload from computer…")}</button><button class="btn" id="isoGet" ${fetching || moving ? "disabled" : ""}>${tr("Stáhnout z odkazu…", "Download from a link…")}</button></div>
      <p style="margin:0 0 6px">${tr(pools.length > 1 ? "Knihovna je na poolech" : "Knihovna je na poolu", pools.length > 1 ? "The library is on pools" : "The library is on pool")} ${pools.map(p => { const x = (pc.pools || []).find(y => y.name === p); return `<b>${esc(PL(p))}</b>${x ? ` <span class="muted">(${tr("volné", "free")} ${bytes(x.avail)})</span>` : ""}`; }).join(", ")} – ${tr("složka", "folder")} <code>ISO</code>.${!moving && others.length ? ` <button class="btn sm ghost" id="isoMove">${tr(pools.length > 1 ? "Sloučit na jeden pool…" : "Změnit pool…", pools.length > 1 ? "Merge into one pool…" : "Change pool…")}</button>` : ""}</p>
      ${moving ? `<div class="ha-prog"><div class="row"><b>${tr("Přesouvám knihovnu na", "Moving the library to")} ${esc(PL(mv.to || ""))}${mv.state === "vm" ? " – " + tr("přepojuji počítače", "updating computers") : mv.state === "cleanup" ? " – " + tr("mažu starou složku", "removing the old folder") : mv.file ? ` – <span data-noi18n>${esc(mv.file)}</span>` : ""}…</b><span class="spacer"></span><span class="muted">${mv.total ? Math.floor((mv.done || 0) / mv.total * 100) + " %" : ""}</span></div>
        <div class="bar ha-bar run"><span style="width:${mv.total ? Math.max(2, mv.done / mv.total * 100) : 5}%"></span></div><p class="muted" style="font-size:12.5px;margin:6px 0 0">${tr("Soubory se zkopírují, ověří a teprve pak se stará složka smaže. Okno můžeš zavřít.", "Files are copied, verified and only then the old folder is removed. You can close the window.")}</p></div>` : ""}
      ${!moving && mv && mv.state === "done" && srvNow() - mv.t < 900 ? `<div class="notice info">${tr("Knihovna je přesunutá na", "The library was moved to")} <b>${esc(PL(mv.to || ""))}</b> (${mv.count || 0} ${tr("souborů", "files")}).${mv.msg ? " " + esc(tr(mv.msg)) : ""}</div>` : ""}
      ${!moving && mv && mv.state === "error" && srvNow() - mv.t < 3600 ? `<div class="notice bad">${tr("Přesun knihovny se nepovedl", "Moving the library failed")}: ${esc(tr(mv.msg || ""))} ${tr("Původní soubory zůstaly na místě.", "The original files stayed in place.")}</div>` : ""}
      ${(() => { const sh = Object.values(iso.shares || {}).filter(Boolean); return sh.length
        ? `<p class="muted" style="font-size:12.5px;margin:0 0 8px">${tr("Soubory můžeš i kopírovat do sdílené složky", "You can also copy files into the shared folder")} ${sh.map(n => `<code>${esc(share(n))}</code>`).join(", ")} ${tr("– objeví se tu samy.", "– they show up here by themselves.")}</p>`
        : `<p class="muted" style="font-size:12.5px;margin:0 0 8px">${tr("Složka ISO není sdílená v síti – soubory nahraješ tlačítkem nahoře nebo stáhneš z odkazu.", "The ISO folder is not shared on the network – upload files with the button above or download them from a link.")} <button class="btn sm ghost" id="isoShareOn">${tr("Sdílet v síti", "Share on the network")}</button></p>`; })()}
      ${fetching ? `<div class="ha-prog"><div class="row"><b>${tr("Stahuji", "Downloading")} <span data-noi18n>${esc(f.name || "")}</span>${f.state === "check" ? " – " + tr("kontroluji", "checking") : ""}…</b><span class="spacer"></span><span class="muted">${bytes(f.done || 0)}${f.total ? " / " + bytes(f.total) : ""}</span><button class="btn sm ghost" id="isoGetStop">${tr("Zrušit", "Cancel")}</button></div>
        <div class="bar ha-bar run"><span style="width:${f.total ? Math.max(2, f.done / f.total * 100) : 30}%"></span></div></div>` : ""}
      ${f && f.state === "error" && srvNow() - f.t < 3600 && pcLS("holbox-iso-err") !== String(f.t) ? `<div class="notice bad row">${tr("Stažení", "Download")} <span data-noi18n>${esc(f.name || "")}</span> ${tr("se nepovedlo", "failed")}: <span>${esc(tr(f.msg || ""))}</span><span class="spacer"></span><button class="btn sm ghost" id="isoErrX" title="${tr("Zavřít", "Close")}" aria-label="${tr("Zavřít", "Close")}">✕</button></div>` : ""}
      ${f && f.state === "done" && srvNow() - f.t < 600 ? `<div class="notice info">${tr("Staženo", "Downloaded")}: <b data-noi18n>${esc(f.name || "")}</b>${f.sha256 ? ` · SHA256 <code style="font-size:11px">${esc(f.sha256)}</code>` : ""}</div>` : ""}
      ${PC_UP ? `<div class="ha-prog"><div class="row"><b>${tr("Nahrávám", "Uploading")} <span data-noi18n>${esc(PC_UP.name)}</span>…</b><span class="spacer"></span><span class="muted" id="upTxt">${bytes(PC_UP.done)} / ${bytes(PC_UP.size)}</span><button class="btn sm ghost" id="isoUpStop">${tr("Zrušit", "Cancel")}</button></div>
        <div class="bar ha-bar run"><span id="upBar" style="width:${Math.max(1, PC_UP.done / PC_UP.size * 100)}%"></span></div><p class="muted" style="font-size:12.5px;margin:6px 0 0">${tr("Nezavírej toto okno, dokud nahrávání neskončí.", "Do not close this window until the upload finishes.")}</p></div>` : ""}
      ${items.length ? `<table><thead><tr><th>${tr("Soubor", "File")}</th><th>${tr("Velikost", "Size")}</th><th>${tr("Pool", "Pool")}</th><th>${tr("Použito v", "Used in")}</th><th></th></tr></thead><tbody>
        ${items.map(x => `<tr><td>💿 ${esc(x.name)}</td><td>${bytes(x.size)}</td><td>${esc(PL(x.pool))}</td><td>${x.used_by.length ? x.used_by.map(esc).join(", ") : `<span class="muted">–</span>`}</td>
          <td class="actions">${x.used_by.length ? "" : `<button class="btn sm ghost" data-iso-del="${esc(x.path)}" data-n="${esc(x.name)}">${tr("Smazat", "Delete")}</button>`}</td></tr>`).join("")}</tbody></table>`
        : `<p class="muted">${tr("Knihovna je prázdná – nahraj ISO z počítače nebo ho stáhni z odkazu.", "The library is empty – upload an ISO from your computer or download it from a link.")}</p>`}
    </div>`}</div>`;
  appBackBind();
  $("#isoSetup")?.addEventListener("click", () => act(() => api("/api/pc/iso", { method: "POST", body: { action: "setup", pool: $("#isoPool").value, share: $("#isoShare").checked } }), tr("Knihovna ISO založena", "ISO library created")));
  $("#isoGet")?.addEventListener("click", () => pcFetchDialog(pc));
  $("#isoErrX")?.addEventListener("click", () => { pcLS("holbox-iso-err", String(f.t)); render(); });
  $("#isoGetStop")?.addEventListener("click", () => act(() => api("/api/pc/iso", { method: "POST", body: { action: "fetch_cancel" } }), tr("Stahování zrušeno", "Download cancelled")));
  $("#isoUp")?.addEventListener("click", () => pcUploadDialog(pc));
  $("#isoMove")?.addEventListener("click", () => pcMoveDialog(pc));
  $("#isoShareOn")?.addEventListener("click", () => act(() => api("/api/pc/iso", { method: "POST", body: { action: "setup", pool: pools[0], share: true } }), tr("Složka ISO je sdílená v síti", "The ISO folder is shared on the network")));
  $("#isoUpStop")?.addEventListener("click", () => { if (PC_UP) PC_UP.cancel = true; });
  $$("[data-iso-del]").forEach(b => b.onclick = () => confirmBox(tr("Smazat ISO?", "Delete the ISO?"), esc(b.dataset.n), tr("Smazat", "Delete"), () => api("/api/pc/iso", { method: "POST", body: { action: "delete", path: b.dataset.isoDel } })));
}

function pcPoolSel(pc, id) {
  const dirs = Object.keys((pc.iso || {}).dirs || {});
  return dirs.length > 1 ? `<label>${tr("Pool", "Pool")}<select id="${id}">${dirs.map(p => `<option value="${esc(p)}">${esc(PL(p))}</option>`).join("")}</select></label>` : `<input type="hidden" id="${id}" value="${esc(dirs[0] || "")}"><p class="muted" style="font-size:12.5px;margin:4px 0">${tr("Uloží se do knihovny ISO na poolu", "It is saved to the ISO library on pool")} <b>${esc(PL(dirs[0] || ""))}</b>.</p>`;
}

// celá knihovna na jiný pool (nebo sloučení víc knihoven do jedné)
function pcMoveDialog(pc) {
  const iso = pc.iso || {}, dirs = iso.dirs || {}, items = iso.items || [], cur = Object.keys(dirs);
  const size = items.reduce((a, x) => a + (x.size || 0), 0);
  const tgt = (pc.pools || []).filter(p => !(cur.length === 1 && dirs[p.name]));
  const used = items.filter(x => x.used_by.length);
  const box = modal(`<h2>${tr("Přesunout knihovnu ISO", "Move the ISO library")}</h2>
    <p>${tr("Teď je na", "Now on")} <b>${cur.map(p => esc(PL(p))).join(", ")}</b> – ${items.length} ${tr("souborů", "files")}, ${bytes(size)}.</p>
    <label>${tr("Nový pool", "New pool")}<select id="mvPool">${tgt.map(p => `<option value="${esc(p.name)}">${esc(p.label)} – ${tr("volné", "free")} ${bytes(p.avail)}</option>`).join("")}</select></label>
    <p class="muted" style="font-size:12.5px">${tr("Soubory se zkopírují, ověří a teprve pak se stará složka smaže. Sdílená složka ISO v síti zůstane pod stejným názvem.", "Files are copied, verified and only then the old folder is removed. The shared ISO folder keeps its name on the network.")}${used.length ? " " + tr("Virtuální počítače, které ISO používají, se přepojí samy; běžící počítač s vloženým ISO je potřeba vypnout nebo ISO vysunout.", "Virtual computers using the ISOs are updated automatically; a running computer with an inserted ISO has to be shut down or the ISO ejected.") : ""}</p>
    <div class="err" id="mvErr"></div>
    <div class="modal-actions"><button class="btn" data-x>${tr("Zrušit", "Cancel")}</button><button class="btn primary" id="mvOk">${tr("Přesunout", "Move")}</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#mvOk").onclick = async () => {
    $("#mvOk").disabled = true;
    try {
      await api("/api/pc/iso", { method: "POST", body: { action: "move", pool: $("#mvPool").value } });
      closeModal(); APP_VIEW = "pc-iso"; render();
    } catch (e) { $("#mvErr").textContent = e.message; $("#mvOk").disabled = false; }
  };
}

function pcFetchDialog(pc, url = "") {
  if (!Object.keys((pc.iso || {}).dirs || {}).length) { toast(tr("Nejdřív založ knihovnu ISO.", "Create the ISO library first."), true); APP_VIEW = "pc-iso"; return render(); }
  const box = modal(`<h2>${tr("Stáhnout ISO z odkazu", "Download an ISO from a link")}</h2>
    <label>${tr("Odkaz (https://…)", "Link (https://…)")}<input id="fuUrl" value="${esc(url)}" placeholder="https://…/system.iso"></label>
    <label>SHA256 <small class="muted">${tr("(nepovinné – zkopíruj ze stránky výrobce; stažený soubor se podle něj ověří)", "(optional – copy it from the vendor page; the download is verified against it)")}</small><input id="fuSha" maxlength="64" autocomplete="off"></label>
    <label>${tr("Název v knihovně (nepovinné)", "Name in the library (optional)")}<input id="fuName" placeholder="${tr("podle odkazu", "from the link")}"></label>
    ${pcPoolSel(pc, "fuPool")}
    <p class="muted" style="font-size:12.5px">${tr("Soubory .iso.gz a .img.gz se po stažení samy rozbalí. Stahuje NAS – okno můžeš zavřít.", ".iso.gz and .img.gz files unpack themselves after download. The NAS downloads – you can close the window.")}</p>
    <div class="err" id="fuErr"></div>
    <div class="modal-actions"><button class="btn" data-x>${tr("Zrušit", "Cancel")}</button><button class="btn primary" id="fuOk">${tr("Stáhnout", "Download")}</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#fuOk").onclick = async () => {
    $("#fuOk").disabled = true;
    try {
      await api("/api/pc/iso", { method: "POST", body: { action: "fetch", pool: $("#fuPool").value, url: $("#fuUrl").value.trim(), sha256: $("#fuSha").value.trim(), name: $("#fuName").value.trim() } });
      closeModal(); APP_VIEW = "pc-iso"; render();
    } catch (e) { $("#fuErr").textContent = e.message; $("#fuOk").disabled = false; }
  };
}

function pcUploadDialog(pc) {
  if (PC_UP) return toast(tr("Už se jeden soubor nahrává.", "A file is already uploading."), true);
  const box = modal(`<h2>${tr("Nahrát ISO z počítače", "Upload an ISO from the computer")}</h2>
    <label>${tr("Soubor .iso nebo .img", ".iso or .img file")}<input type="file" id="upFile" accept=".iso,.img"></label>
    ${pcPoolSel(pc, "upPool")}
    <p class="muted" style="font-size:12.5px">${tr("Velké soubory (Windows ~6 GB) se nahrávají po dílech; po výpadku sítě nahrávání pokračuje. Rychlejší je zkopírovat ISO do sdílené složky ISO.", "Large files (Windows ~6 GB) upload in parts; after a network glitch the upload continues. Copying the ISO into the shared ISO folder is faster.")}</p>
    <div class="err" id="upErr"></div>
    <div class="modal-actions"><button class="btn" data-x>${tr("Zrušit", "Cancel")}</button><button class="btn primary" id="upOk">${tr("Nahrát", "Upload")}</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#upOk").onclick = async () => {
    const file = $("#upFile").files[0], pool = $("#upPool").value;
    if (!file) { $("#upErr").textContent = tr("Vyber soubor.", "Choose a file."); return; }
    $("#upOk").disabled = true;
    let tok, CH = 8 << 20;
    try { const b = await api("/api/pc/iso/upload-begin", { method: "POST", body: { pool, name: file.name, size: file.size } }); tok = b.token; CH = b.chunk || CH; }
    catch (e) { $("#upErr").textContent = e.message; $("#upOk").disabled = false; return; }
    closeModal();
    PC_UP = { name: file.name, size: file.size, done: 0, cancel: false };
    render();
    let fails = 0;
    try {
      while (PC_UP.done < file.size) {
        if (PC_UP.cancel) throw new Error(tr("Nahrávání zrušeno", "Upload cancelled"));
        const part = file.slice(PC_UP.done, Math.min(file.size, PC_UP.done + CH));
        let r;
        try {
          r = await fetch(`/api/pc/iso/upload?pool=${encodeURIComponent(pool)}&token=${tok}&offset=${PC_UP.done}`, { method: "POST", headers: { "X-MiniNAS": "1", "Content-Type": "application/octet-stream" }, body: part });
        } catch { if (++fails > 20) throw new Error(NET_ERR); await new Promise(res => setTimeout(res, 3000)); continue; }
        const d = await r.json().catch(() => ({}));
        if (!r.ok) { if (r.status >= 500 && ++fails <= 20) { await new Promise(res => setTimeout(res, 3000)); continue; } throw new Error(d.error || "HTTP " + r.status); }
        fails = 0;
        PC_UP.done = d.offset;
        const bar = $("#upBar"), t = $("#upTxt");
        if (bar) bar.style.width = Math.max(1, PC_UP.done / PC_UP.size * 100) + "%";
        if (t) t.textContent = `${bytes(PC_UP.done)} / ${bytes(PC_UP.size)}`;
      }
      await api("/api/pc/iso/upload-finish", { method: "POST", body: { pool, token: tok, name: file.name } });
      toast(tr("ISO nahráno do knihovny", "ISO uploaded to the library"));
    } catch (e) {
      toast(e.message, true);
      api("/api/pc/iso/upload-cancel", { method: "POST", body: { pool, token: tok } }).catch(() => { });
    } finally { PC_UP = null; render(); }
  };
}
