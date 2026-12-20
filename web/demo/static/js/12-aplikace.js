// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Ondrej Holba
"use strict";
// Holbox NAS – stránka Aplikace: dlaždice (nainstalované nahoře, katalog pod nimi), detail aplikace a průvodce instalací.
// Home Assistant = samostatný virtuální stroj (06-system.js, haPage), Immich a Syncthing = prostředí s Dockerem (aplikace.py).
// Uživatel technické rozdíly nevidí – jen dlaždice; prostředí pro aplikace je v detailu pod „Pokročilé“.
let APP_VIEW = null;                    // null = přehled, "ha" / "immich" / "syncthing" = detail
const APP_INFO = {
  ha: { title: "Home Assistant", ram: 4096, cs: "Chytrá domácnost – světla, senzory, topení a automatizace na jednom místě.", en: "Smart home – lights, sensors, heating and automations in one place.", group: "home" },
  immich: { title: "Immich", ram: 3072, cs: "Fotky a videa z mobilů jako Google Fotky, ale doma – automatické nahrávání, hledání podle obsahu, tváře, mapa.", en: "Photos and videos from phones like Google Photos, but at home – automatic upload, search by content, faces, map.", group: "media" },
  syncthing: { title: "Syncthing", ram: 256, cs: "Stejné složky na počítačích, notebooku a mobilu – synchronizace bez cloudu.", en: "The same folders on computers, laptop and phone – sync without a cloud.", group: "files" },
};
const APP_LOGO = {
  ha: HA_LOGO,
  immich: `<svg viewBox="0 0 64 64" aria-hidden="true"><rect width="64" height="64" rx="16" fill="#fff"/><ellipse cx="32" cy="20" rx="8" ry="11" fill="#fa2921"/><ellipse cx="44" cy="32" rx="11" ry="8" fill="#ed79b5"/><ellipse cx="32" cy="44" rx="8" ry="11" fill="#1e83f7"/><ellipse cx="20" cy="32" rx="11" ry="8" fill="#ffb400"/></svg>`,
  syncthing: `<svg viewBox="0 0 64 64" aria-hidden="true"><rect width="64" height="64" rx="16" fill="#0891d1"/><circle cx="32" cy="32" r="17" fill="none" stroke="#fff" stroke-width="4"/><circle cx="32" cy="15" r="5" fill="#fff"/><circle cx="47" cy="40" r="5" fill="#fff"/><circle cx="17" cy="40" r="5" fill="#fff"/><path d="M32 32 32 15M32 32 47 40M32 32 17 40" stroke="#fff" stroke-width="3"/></svg>`,
};
const APP_STEPS_NEW = () => [tr("Programy pro virtualizaci", "Virtualization software"), tr("Stažení systému pro aplikace", "Downloading the app system"), tr("Disk a příprava systému", "Disk and system setup"),
  tr("Start prostředí a instalace Dockeru", "Starting the environment, installing Docker"), tr("Připojení složek z NASu", "Connecting NAS folders"), tr("Stažení aplikace", "Downloading the app"), tr("Spuštění aplikace", "Starting the app"), tr("Hotovo", "Done")];

function appBack(title) {
  return `<div class="ov-title app-head"><button class="btn sm ghost" id="appBack">← ${tr("Aplikace", "Apps")}</button><h1 data-noi18n>${esc(title)}</h1></div>`;
}
function appBackBind() { $("#appBack")?.addEventListener("click", () => { APP_VIEW = null; render(); }); }

pages.apps = async quiet => {
  if (quiet && PC_UP) return;                        // nahrávání ISO: stránku nepřekreslovat (průběh si kreslí samo)
  const [a, pc] = await Promise.all([api("/api/apps"), api("/api/pc").catch(e => e.stale ? Promise.reject(e) : { error: e.message, vms: [], iso: {} })]);
  setSkew(a.now);
  if (quiet && !$("#apPage")) return;
  if (quiet && $("#modal") && !$("#modal").classList.contains("hidden")) return;   // otevřený dialog (nastavení VM) nepřepisovat
  if (quiet && APP_VIEW === "pc-new") return;          // průvodce novým počítačem: rozepsaný formulář a rozbalené Pokročilé nepřekreslovat
  if (APP_VIEW === "ha") haPage(a);
  else if (APP_VIEW && APP_VIEW.startsWith("pc")) pcPage(a, pc, APP_VIEW);
  else if (APP_VIEW) appDetail(a, APP_VIEW);
  else appsOverview(a, pc);
  appOpenRestore();
};
// rozbalené sekce (<details>, např. Knihovna i na jiném poolu) zůstanou po obnovení stránky rozbalené: stav se pamatuje
// z kliknutí (událost toggle), ne z DOM těsně před překreslením
const APP_OPEN = new Map();
const appOpenKey = d => (APP_VIEW || "") + "|" + ($("summary", d)?.textContent || "").trim();
document.addEventListener("toggle", e => { if (e.target.matches?.("#apPage details")) APP_OPEN.set(appOpenKey(e.target), e.target.open); }, true);
const appOpenRestore = () => $$("#apPage details").forEach(d => { if (APP_OPEN.get(appOpenKey(d)) && !d.open) d.open = true; });

// ------------------------------------------------------------ přehled: dlaždice
function appState(a, k) {
  if (k === "ha") {
    const h = a.ha || {}, inst = h.install || {};
    if (h.installed) return { inst: true, txt: h.state === "active" ? (h.ha_ready ? tr("běží", "running") : tr("startuje", "starting")) : tr("vypnutý", "off"), cls: h.state === "active" ? (h.ha_ready ? "ok" : "info") : "", ram: (h.conf || {}).ram_mb };
    if (h.installing || (inst.step && !inst.finished)) return { inst: true, busy: true, txt: tr("instaluje se…", "installing…"), cls: "info" };
    return { inst: false };
  }
  const x = ((a.catalog || {}).apps || {})[k] || {}, p = x.progress || {};
  if (x.busy || (p.step && !p.finished && srvNow() - (p.t || 0) < 7200))
    return { inst: !!x.installed || p.mode !== "update", busy: true, txt: p.mode === "update" ? tr("aktualizuje se…", "updating…") : tr("instaluje se…", "installing…"), cls: "info", ram: APP_INFO[k].ram };
  if (x.installed) return { inst: true, txt: x.running ? (x.ready ? tr("běží", "running") : tr("startuje", "starting")) : tr("zastavená", "stopped"), cls: x.running ? (x.ready ? "ok" : "info") : "warn", ram: APP_INFO[k].ram, update: x.update };
  return { inst: false };
}
function appsOverview(a, pc) {
  const keys = Object.keys(APP_INFO);
  const tile = k => {
    const s = appState(a, k), i = APP_INFO[k];
    const x = k === "ha" ? (a.ha || {}) : (((a.catalog || {}).apps || {})[k] || {});
    const url = s.inst && !s.busy && x.url && (k === "ha" ? x.state === "active" && x.ha_ready !== false : x.running && x.ready !== false) ? x.url : "";
    const acts = s.inst && !s.busy;                  // nainstalovaná: Otevřít (když běží) + Nastavení (= správa aplikace)
    return `<div class="app-cell${acts ? " with-acts" : ""}">${acts ? `<div class="app-acts">${url ? `<a class="btn sm" href="${esc(url)}" target="_blank" rel="noopener">${tr("Otevřít", "Open")} ↗</a>` : ""}<button type="button" class="btn sm" data-app-set="${k}">${ic("sliders", "sm")}${tr("Nastavení", "Settings")}</button></div>` : ""}<button class="app-tile ${s.inst ? "on" : ""}${acts ? " has-open" : ""}" data-app-tile="${k}"><span class="app-logo">${APP_LOGO[k]}</span>
      <span class="app-tt"><b>${esc(i.title)}</b>${s.inst ? `<span class="badge ${s.cls || ""}">${esc(s.txt.toLocaleUpperCase(LANG === "en" ? "en" : "cs"))}</span>${s.update ? ` <span class="badge warn">${tr("NOVÁ VERZE", "NEW VERSION")}</span>` : ""}${s.ram ? `<small>${tr("paměť", "memory")} ${ram(s.ram * 1048576)}</small>` : ""}`
        : `<small class="app-desc">${esc(LANG === "en" ? i.en : i.cs)}</small>`}</span></button></div>`;
  };
  const on = keys.filter(k => appState(a, k).inst), off = keys.filter(k => !appState(a, k).inst);
  const memT = a.checks.mem_total, used = on.reduce((s, k) => s + (appState(a, k).ram || 0) * 1048576, 0);
  main().innerHTML = `<div class="ov-title"><h1>${tr("Aplikace", "Apps")}</h1><span class="muted">${tr("programy, které běží na NASu – každá ve vlastním oddělení, k systému NASu se nedostanou", "programs running on the NAS – each in its own compartment, they cannot reach the NAS system")}</span></div>
    <div id="apPage" data-noi18n>
    ${on.length ? `<h3 class="app-sec">${tr("Nainstalované", "Installed")}</h3><div class="app-grid">${on.map(tile).join("")}</div>` : ""}
    ${off.length ? `<h3 class="app-sec">${on.length ? tr("Další aplikace", "More apps") : tr("Nabídka aplikací", "Available apps")}</h3><div class="app-grid">${off.map(tile).join("")}</div>` : ""}
    ${pcSection(pc)}
    ${(() => { const dock = on.some(k => k !== "ha") ? 1024 * 1048576 : 0, parts = on.map(k => [APP_INFO[k].title, (appState(a, k).ram || 0) * 1048576]).filter(x => x[1]);
      if (dock) parts.push([tr("prostředí pro aplikace (Docker)", "app environment (Docker)"), dock]);
      parts.push(...pcMemParts(pc));
      const apps = parts.reduce((t, x) => t + x[1], 0), free = Math.max(0, memT - apps), pct = v => (v / memT * 100).toFixed(1);
      return `<div class="card block app-mem"><div class="row"><b>${tr("Paměť", "Memory")}</b><span class="spacer"></span><span class="muted">${tr("celkem", "total")} ${ram(memT)}</span></div>
      <div class="mem-bar" role="img" aria-label="${tr("aplikace", "apps")} ${ram(apps)}, ${tr("pro NAS", "for the NAS")} ${ram(free)}">${parts.map((x, i) => `<span class="m${i % 4}" style="width:${pct(x[1])}%" title="${esc(x[0])} ${ram(x[1])}"></span>`).join("")}<span class="mfree" style="width:${pct(free)}%"></span></div>
      <div class="mem-leg">${parts.map((x, i) => `<span><i class="m${i % 4}"></i>${esc(x[0])} <b>${ram(x[1])}</b></span>`).join("")}<span><i class="mfree"></i>${tr("zbývá pro NAS", "left for the NAS")} <b>${ram(free)}</b></span></div>
      <p class="muted" style="font-size:12.5px;margin:8px 0 0">${tr("Immich a Syncthing běží ve společném prostředí s Dockerem (vlastní virtuální stroj, +1 GB paměti). Nic z toho se neinstaluje, dokud si aplikaci nevybereš.", "Immich and Syncthing run in a shared Docker environment (its own virtual machine, +1 GB memory). Nothing is installed until you pick an app.")}</p></div>`; })()}</div>`;
  $$("[data-app-tile]").forEach(b => b.onclick = () => { APP_VIEW = b.dataset.appTile; render(); });
  // Nastavení: stránka správy aplikace (stav, restart, snapshoty, zálohy, ⚙ nastavení)
  $$("[data-app-set]").forEach(b => b.onclick = () => { APP_VIEW = b.dataset.appSet; render(); });
  pcSectionBind();
}

// ------------------------------------------------------------ detail aplikace z katalogu
function appDetail(a, k) {
  const cat = a.catalog || {}, x = (cat.apps || {})[k] || {}, p = x.progress || {}, env = cat.env, i = APP_INFO[k];
  const busy = x.busy || (p.step && !p.finished && srvNow() - (p.t || 0) < 7200);
  let body;
  if (busy) body = appProgress(k, p);
  else if (x.installed) body = appRunning(a, k, x, env);
  else body = appIntro(a, k, p);
  main().innerHTML = `${appBack(i.title)}<div id="apPage" data-noi18n>${body}</div>`;
  appBackBind();
  appBind(a, k, x);
}
function appChecks(a, k) {
  const c = a.checks, env = (a.catalog || {}).env, best = a.pools.slice().sort((x, y) => y.avail - x.avail)[0];
  const envMb = env && env.installed ? 0 : 1024, haMb = a.ha && a.ha.installed ? ((a.ha.conf || {}).ram_mb || 0) : 0;
  const appsMb = Object.entries((a.catalog || {}).apps || {}).filter(([n, v]) => v.installed && n !== k).reduce((s, [n]) => s + APP_INFO[n].ram, 0);
  const needMb = envMb + appsMb + APP_INFO[k].ram + (env && env.installed ? 1024 : 0);
  const freeMb = c.mem_total / 1048576 - 1536 - haMb;
  const chk = (ok, text, extra = "") => `<li class="${ok ? "ok" : "bad"}"><span>${ok ? "✓" : "✕"}</span><div>${text}${extra}</div></li>`;
  const list = [
    chk(c.kvm && c.vt, c.kvm ? tr("Procesor podporuje virtualizaci", "The CPU supports virtualization") : c.vm ? vmVirtHint(c) : tr("Zapni virtualizaci v BIOSu/UEFI (Intel VT-x / AMD-V)", "Turn on virtualization in BIOS/UEFI (Intel VT-x / AMD-V)")),
    chk(needMb <= freeMb, tr(`Paměť: ${APP_INFO[k].title} potřebuje ${ram(APP_INFO[k].ram * 1048576)}${envMb ? " + 1 GB prostředí" : ""}, volné ${ram(Math.max(0, freeMb) * 1048576)}`, `Memory: ${APP_INFO[k].title} needs ${ram(APP_INFO[k].ram * 1048576)}${envMb ? " + 1 GB for the environment" : ""}, free ${ram(Math.max(0, freeMb) * 1048576)}`)),
    chk(env && env.installed || (best && best.avail >= 70 * GB), env && env.installed ? tr("Prostředí pro aplikace už je připravené", "The app environment is ready") : best ? tr(`Volné místo: ${bytes(best.avail)} na ${esc(best.label)} (prostředí si vezme až 64 GB, jen co opravdu použije)`, `Free space: ${bytes(best.avail)} on ${esc(best.label)} (the environment takes up to 64 GB, only what it really uses)`) : tr("Žádný pool – nejdřív ho vytvoř v Úložišti", "No pool – create one in Storage first")),
    chk(c.bridge, c.bridge ? tr("Síť je připravená (most) – aplikace dostanou vlastní adresu v domácí síti", "The network is ready (bridge) – apps get their own address in your home network") : tr("Síť: aplikace potřebují vlastní adresu v domácí síti", "Network: apps need their own address in your home network"),
      c.bridge ? vmNetHint(c) : c.wifi ? `<p class="err">${tr("NAS je připojený přes Wi-Fi – připoj ho kabelem.", "The NAS is on Wi-Fi – connect it with a cable.")}</p>` : c.net_pending ? ` <span class="badge warn">${tr("čeká na potvrzení – lišta nahoře", "waiting for confirmation – bar at the top")}</span>` : ` <button class="btn sm" id="haBridge" ${c.net_managed ? "" : "disabled"}>${tr("Připravit síť", "Prepare network")}</button>${vmNetHint(c)}`)];
  return { html: `<ul class="ha-checks">${list.join("")}</ul>`, ok: c.kvm && c.bridge && needMb <= freeMb && (env && env.installed || (best && best.avail >= 70 * GB)) };
}
function appIntro(a, k, p) {
  const ch = appChecks(a, k);
  const more = {
    immich: tr("Do mobilu si nainstaluješ aplikaci <b>Immich</b> (Android i iPhone), zadáš adresu z Holboxu a fotky se začnou samy nahrávat do složky na NASu. Můžeš připojit i fotky, které už na NASu máš – jen pro čtení, Immich je nezmění.", "Install the <b>Immich</b> app on your phone (Android and iPhone), enter the address from Holbox and photos start uploading to a folder on the NAS by themselves. You can also add photos already on the NAS – read-only, Immich will not change them."),
    syncthing: tr("Vybereš složky z NASu, které se mají synchronizovat. Na počítači nebo v mobilu (Android) nainstaluješ Syncthing a zařízení spolu spáruješ – změny se pak samy přenášejí oběma směry.", "Pick the NAS folders to sync. Install Syncthing on a computer or phone (Android) and pair the devices – changes then move both ways by themselves."),
  }[k];
  return `<div class="card ha-hero"><div class="ha-logo">${APP_LOGO[k]}</div><div class="ha-hero-txt"><h2>${esc(APP_INFO[k].title)}</h2>
    <p>${esc(LANG === "en" ? APP_INFO[k].en : APP_INFO[k].cs)}</p><p class="muted">${more}</p>${ch.html}
    ${p.error ? `<div class="notice bad">${tr("Poslední instalace selhala", "The last installation failed")}: ${esc(p.msg)}</div>` : ""}
    <p class="muted" style="font-size:12.5px">${tr("Nainstaluje se vždy nejnovější vydaná verze. Nic z toho není v NASu předem – stáhne se až teď.", "The latest released version is always installed. None of it is on the NAS beforehand – it is downloaded now.")}</p>
    <button class="btn primary ha-go" id="appInstall" ${ch.ok ? "" : "disabled"}>${tr("Instalovat →", "Install →")}</button></div></div>`;
}
function appProgress(k, p) {
  const steps = p.steps || APP_STEPS_NEW(), step = Math.max(1, p.step || 1), upd = p.mode === "update";
  const sec = Math.max(0, Math.round(srvNow() - (p.t0 || p.t || srvNow())));
  return `<div class="card ha-hero"><div class="ha-logo">${APP_LOGO[k]}</div>
    <div class="ha-hero-txt"><h2>${upd ? tr("Aktualizuji", "Updating") : tr("Instaluji", "Installing")} ${esc(APP_INFO[k].title)}…</h2>
      <p class="muted">${upd ? tr("Před aktualizací se uložil snapshot – když nová verze nepůjde, vrátíš se k němu.", "A snapshot was saved before the update – if the new version does not work, you can go back to it.")
        : tr("Poprvé to trvá zhruba 10–25 minut (stahuje se systém, Docker a aplikace). Stránku můžeš zavřít, instalace běží dál.", "The first time takes about 10–25 minutes (system, Docker and the app are downloaded). You can close the page, the installation keeps running.")}</p>
      <ol class="ha-steps">${steps.map((t, i) => `<li class="${i + 1 < step ? "done" : i + 1 === step ? "now" : ""}"><span>${i + 1 < step ? "✓" : i + 1}</span>${esc(t)}${i + 1 === step && p.pct != null ? ` <b>${Math.round(p.pct)} %</b>` : ""}</li>`).join("")}</ol>
      <div class="muted" style="margin-top:6px">${esc(p.msg || "")}${p.total ? ` (${bytes(p.done || 0)} / ${bytes(p.total)})` : ""}</div>
      <div class="bar ha-bar"><span style="width:${Math.max(2, p.pct != null ? ((step - 1) + p.pct / 100) / steps.length * 100 : (step - 1) / steps.length * 100 + 2)}%"></span></div></div></div>`;
}
function appRunning(a, k, x, env) {
  const badge = x.running ? (x.ready ? ["ok", tr("BĚŽÍ", "RUNNING")] : ["info", tr("STARTUJE", "STARTING")]) : ["warn", tr("ZASTAVENÁ", "STOPPED")];
  const envOn = env && env.state === "active";
  const fl = (x.folders || []).map(f => `<li><b>${esc(DL(f.dataset))}</b> <span class="muted">${f.role === "upload" ? tr("– sem se ukládají fotky z mobilů", "– photos from phones are stored here") : f.role === "library" ? tr("– jen pro čtení (knihovna)", "– read-only (library)") : tr("– synchronizuje se", "– synced")}</span>
      <div class="muted" style="font-size:12px">${tr("v aplikaci", "in the app")}: <code>${esc(k === "immich" ? (f.role === "upload" ? "/data" : "/mnt/nas/" + appLabel(f.dataset)) : "/var/syncthing/" + appLabel(f.dataset))}</code></div></li>`).join("");
  const howto = {
    immich: tr(`<ol><li>Otevři Immich a vytvoř účet správce (první účet je správce).</li><li>V mobilu nainstaluj aplikaci <b>Immich</b> a zadej adresu <code>${esc(x.url || "")}</code>.</li><li>Zapni <b>Zálohování</b> v aplikaci – fotky se začnou nahrávat.</li>${(x.folders || []).some(f => f.role === "library") ? `<li>Existující fotky: v Immichi <b>Správa → Externí knihovny</b> přidej cestu z přehledu složek výše.</li>` : ""}</ol>`,
      `<ol><li>Open Immich and create the admin account (the first account is the admin).</li><li>On your phone install the <b>Immich</b> app and enter <code>${esc(x.url || "")}</code>.</li><li>Turn on <b>Backup</b> in the app – photos start uploading.</li>${(x.folders || []).some(f => f.role === "library") ? `<li>Existing photos: in Immich <b>Administration → External libraries</b> add the path from the folder list above.</li>` : ""}</ol>`),
    syncthing: tr(`<ol><li>Otevři Syncthing a přihlas se údaji níže.</li><li>Na počítači nebo v mobilu nainstaluj Syncthing a přidej NAS jako zařízení (ID najdeš v Syncthingu: Akce → Zobrazit ID).</li><li>Ve webu Syncthingu přidej složku s cestou z přehledu výše a nasdílej ji zařízení.</li></ol>`,
      `<ol><li>Open Syncthing and log in with the details below.</li><li>Install Syncthing on a computer or phone and add the NAS as a device (the ID is in Syncthing: Actions → Show ID).</li><li>In Syncthing add a folder with the path from the list above and share it with the device.</li></ol>`),
  }[k];
  return `<div class="card ha-hero"><div class="ha-logo">${APP_LOGO[k]}</div><div class="ha-hero-txt">
      <div class="card-head"><h2>${esc(APP_INFO[k].title)}</h2><span class="badge ${badge[0]}">${badge[1]}</span></div>
      <dl class="kv"><dt>${tr("Verze", "Version")}</dt><dd>${esc(x.version || "")}${x.update ? ` <span class="badge warn">${tr("nová", "new")} ${esc(x.latest)}</span>` : ""}</dd>
        <dt>${tr("Adresa", "Address")}</dt><dd>${x.url ? `<code>${esc(x.url)}</code>` : `<span class="muted">${envOn ? tr("zjišťuji…", "finding out…") : tr("prostředí neběží", "environment not running")}</span>`}</dd>
        ${k === "syncthing" && x.gui_password ? `<dt>${tr("Přihlášení", "Login")}</dt><dd><code>${esc(x.gui_user)}</code> / <code>${esc(x.gui_password)}</code></dd>` : ""}</dl>
      <div class="row block">${x.url && x.running ? `<a class="btn primary" href="${esc(x.url)}" target="_blank" rel="noopener">${tr("Otevřít", "Open")} ${esc(APP_INFO[k].title)} ↗</a>` : ""}
        ${x.running ? `<button class="btn" data-appact="restart">${tr("Restartovat", "Restart")}</button><button class="btn" data-appact="stop">${tr("Zastavit", "Stop")}</button>` : `<button class="btn" data-appact="start" ${envOn ? "" : "disabled"}>${tr("Spustit", "Start")}</button>`}
        <button class="btn" data-appact="update">${x.update ? tr("Aktualizovat na", "Update to") + " " + esc(x.latest) : tr("Aktualizovat", "Update")}</button></div></div></div>
    <div class="grid wide block"><div class="card"><h2>${tr("Složky z NASu", "NAS folders")}</h2><ul class="app-folders">${fl || `<li class="muted">${tr("žádné", "none")}</li>`}</ul></div>
      <div class="card"><h2>${tr("Jak začít", "Getting started")}</h2>${howto}</div></div>
    <details class="card block app-adv help"><summary><b>${tr("Pokročilé – prostředí pro aplikace", "Advanced – app environment")}</b></summary>
      <dl class="kv" style="margin-top:10px"><dt>${tr("Stav", "State")}</dt><dd>${env ? esc(env.state || "") : "–"}</dd><dt>${tr("Adresa", "Address")}</dt><dd>${esc((env && env.ip) || "–")}</dd>
        <dt>${tr("Paměť", "Memory")}</dt><dd>${env && env.conf ? ram(env.conf.ram_mb * 1048576) : "–"}</dd><dt>${tr("Disk", "Disk")}</dt><dd>${env && env.disk ? `${bytes(env.disk.used)} / ${bytes(env.disk.size)}` : "–"}</dd>
        <dt>${tr("Snapshoty", "Snapshots")}</dt><dd>${env && env.snapshots ? env.snapshots.length : 0} ${tr("(denně + před každou aktualizací)", "(daily + before every update)")}</dd></dl>
      <p class="muted" style="font-size:12.5px">${tr("Debian 13 s Dockerem jako samostatný virtuální stroj. Jeho disk je v poolu – kryjí ho snapshoty i zálohy celého poolu.", "Debian 13 with Docker as a separate virtual machine. Its disk lives in the pool – covered by snapshots and pool backups.")}</p>
      <div class="row"><button class="btn sm" data-envact="restart">${tr("Restartovat prostředí", "Restart environment")}</button><span class="spacer"></span><button class="btn sm danger" id="appRemove">${tr("Odinstalovat", "Uninstall")} ${esc(APP_INFO[k].title)}…</button></div></details>`;
}
const appLabel = ds => String(ds).split("/").slice(1).join("-").replace(/[^\w.-]/g, "_").slice(0, 60) || ds;

function appBind(a, k, x) {
  if ($("#haBridge")) haBind(a);                     // Připravit síť – stejná obsluha jako u Home Assistanta
  $("#appInstall")?.addEventListener("click", () => appWizard(a, k));
  $$("[data-appact]").forEach(b => b.onclick = () => {
    const act_ = b.dataset.appact;
    if (act_ === "stop") return confirmBox(tr("Zastavit", "Stop") + " " + APP_INFO[k].title, tr("Aplikace se zastaví, dokud ji zase nespustíš. Data zůstanou.", "The app stops until you start it again. Data stays."), tr("Zastavit", "Stop"),
      () => api("/api/apps/app", { method: "POST", body: { app: k, action: "stop" } }));
    if (act_ === "update") return confirmBox(tr("Aktualizovat", "Update") + " " + APP_INFO[k].title, tr("Holbox nejdřív uloží snapshot prostředí, pak stáhne nejnovější vydanou verzi a aplikaci restartuje. Trvá to pár minut.", "Holbox first saves a snapshot of the environment, then downloads the latest release and restarts the app. It takes a few minutes."), tr("Aktualizovat", "Update"),
      () => api("/api/apps/app", { method: "POST", body: { app: k, action: "update" } }));
    $$("[data-appact]").forEach(y => y.disabled = true);
    act(() => api("/api/apps/app", { method: "POST", body: { app: k, action: act_ } }), "");
  });
  $$("[data-envact]").forEach(b => b.onclick = () => confirmBox(tr("Restartovat prostředí pro aplikace", "Restart the app environment"), tr("Restartují se všechny aplikace z katalogu (Immich, Syncthing). Home Assistanta se to netýká.", "All catalog apps restart (Immich, Syncthing). Home Assistant is not affected."), tr("Restartovat", "Restart"),
    () => api("/api/apps/env", { method: "POST", body: { action: "restart" } })));
  $("#appRemove")?.addEventListener("click", () => {
    const box = modal(`<h2>${tr("Odinstalovat", "Uninstall")} ${esc(APP_INFO[k].title)}</h2>
      <p>${tr("Aplikace se zastaví a odebere. <b>Složky na NASu (fotky, synchronizované soubory) zůstanou vždy.</b>", "The app is stopped and removed. <b>NAS folders (photos, synced files) always stay.</b>")}</p>
      <label class="check"><input type="checkbox" id="arData"> ${k === "immich" ? tr("Smazat i databázi Immiche (účty, alba, tváře, náhledy zůstanou jen ve složce)", "Also delete the Immich database (accounts, albums, faces)") : tr("Smazat i nastavení Syncthingu (spárovaná zařízení)", "Also delete Syncthing settings (paired devices)")}</label>
      <label style="margin-top:10px">${tr("Pro potvrzení napiš", "To confirm type")} <code>${k}</code><input id="arConf" autocomplete="off"></label><div class="err" id="arErr"></div>
      <div class="modal-actions"><button class="btn" data-x>${tr("Zrušit", "Cancel")}</button><button class="btn danger" id="arGo">${tr("Odinstalovat", "Uninstall")}</button></div>`);
    $("[data-x]", box).onclick = closeModal;
    $("#arGo").onclick = async () => {
      try { await api("/api/apps/app", { method: "POST", body: { app: k, action: "remove", data: $("#arData").checked, confirm: $("#arConf").value.trim() } }); closeModal(); toast(tr("Odinstalovávám…", "Uninstalling…")); APP_VIEW = null; setTimeout(render, 800); }
      catch (e) { $("#arErr").textContent = e.message; }
    };
  });
}

// ------------------------------------------------------------ průvodce instalací
async function appWizard(a, k) {
  const box = modal(`<h2>${tr("Instalovat", "Install")} ${esc(APP_INFO[k].title)}</h2><div class="empty">${tr("Načítám složky…", "Loading folders…")}</div>`);
  let ds = [];
  try { ds = (await api("/api/datasets")).filter(d => !d.root && !/^[^/]+\/(holbox|archa)-zalohy(\/|$)/.test(d.name) && !d.locked); } catch (e) { box.innerHTML = `<div class="err">${esc(e.message)}</div>`; return; }
  const env = (a.catalog || {}).env, pools = a.pools.slice().sort((x, y) => y.avail - x.avail);
  const poolSel = env && env.installed ? "" : `<label>${tr("Pool pro prostředí aplikací", "Pool for the app environment")}<select id="awPool">${pools.map(p => `<option value="${esc(p.name)}">${esc(p.label)} – ${tr("volné", "free")} ${bytes(p.avail)}</option>`).join("")}</select></label>`;
  const chk = (d, name) => `<label class="check"><input type="checkbox" name="${name}" value="${esc(d.name)}"> <b>${esc(DL(d.name))}</b> <span class="muted">${bytes(d.used)}</span></label>`;
  let form;
  if (k === "immich") {
    const has = ds.some(d => /\/Immich$/i.test(d.name));
    form = `<h3>${tr("Kam ukládat fotky z mobilů", "Where to store photos from phones")}</h3>
      <label class="check aw-up"><input type="radio" name="awUp" value="new" ${has ? "" : "checked"}><span>${tr("Nová složka <b>Immich</b> v poolu", "New folder <b>Immich</b> in the pool")}</span><select id="awUpPool">${pools.map(p => `<option value="${esc(p.name)}">${esc(p.label)}</option>`).join("")}</select></label>
      <label class="check aw-up"><input type="radio" name="awUp" value="old" ${has ? "checked" : ""}><span>${tr("Existující složka", "Existing folder")}</span><select id="awUpDs">${ds.map(d => `<option value="${esc(d.name)}" ${/\/Immich$/i.test(d.name) ? "selected" : ""}>${esc(DL(d.name))}</option>`).join("")}</select></label>
      <h3>${tr("Fotky, které už na NASu máš (nepovinné)", "Photos you already have on the NAS (optional)")}</h3>
      <p class="muted" style="margin-top:0">${tr("Immich je uvidí jen pro čtení – nic v nich nezmění ani nesmaže.", "Immich sees them read-only – it changes or deletes nothing.")}</p>
      <div class="aw-list">${ds.map(d => chk(d, "awLib")).join("")}</div>`;
  } else {
    form = `<h3>${tr("Složky k synchronizaci", "Folders to sync")}</h3><p class="muted" style="margin-top:0">${tr("Syncthing v nich smí číst i zapisovat (jako uživatel ze sdílení). Které se opravdu synchronizují a s kým, nastavíš pak v Syncthingu.", "Syncthing may read and write in them (like a share user). Which ones actually sync and with whom you set up later in Syncthing.")}</p>
      <div class="aw-list">${ds.map(d => chk(d, "awSync")).join("")}</div>`;
  }
  box.innerHTML = `<h2>${tr("Instalovat", "Install")} ${esc(APP_INFO[k].title)}</h2><div data-noi18n>${poolSel}${form}</div><div class="err" id="awErr"></div>
    <div class="modal-actions"><button class="btn" data-x>${tr("Zrušit", "Cancel")}</button><button class="btn primary" id="awGo">${tr("Instalovat", "Install")}</button></div>`;
  $("[data-x]", box).onclick = closeModal;
  $("#awGo").onclick = async () => {
    const folders = [];
    if (k === "immich") {
      const nw = $("[name=awUp]:checked", box).value === "new";
      const up = nw ? `${$("#awUpPool").value}/Immich` : $("#awUpDs").value;
      folders.push({ dataset: up, role: "upload", create: nw });
      $$("[name=awLib]:checked", box).forEach(c => { if (c.value !== up) folders.push({ dataset: c.value, role: "library" }); });
    } else $$("[name=awSync]:checked", box).forEach(c => folders.push({ dataset: c.value, role: "sync" }));
    $("#awGo").disabled = true;
    try {
      await api("/api/apps/app", { method: "POST", body: { app: k, action: "install", pool: $("#awPool")?.value || "", folders } });
      closeModal(); setTimeout(() => render(), 500);
    } catch (e) { $("#awErr").textContent = e.message; $("#awGo").disabled = false; }
  };
}
