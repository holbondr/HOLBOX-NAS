// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Ondrej Holba
"use strict";
// Holbox NAS – web: Nastavení, vzdálený přístup (Tailscale), tovární nastavení. Soubory js/01–10 se načítají v pořadí (index.html), sdílejí globální rozsah.
// ------------------------------------------------------------ Nastavení
// ------------------------------------------------------------ Vzdálený přístup (Tailscale) – karta v Nastavení → Síť
let TS_TIMER = null;
async function loadTs() {
  clearTimeout(TS_TIMER);
  const el = $("#tsCard");
  if (!el) return;
  let s;
  try { s = await api("/api/tailscale"); } catch (e) { el.innerHTML = `<h2>Vzdálený přístup</h2><div class="notice bad">${esc(e.message)}</div>`; return; }
  if (!$("#tsCard")) return;
  const ip = (s.ips || []).find(x => x.includes(".")) || "";
  const act = (a, msg) => async () => {
    try { await api("/api/tailscale", { method: "POST", body: { action: a } }); if (msg) toast(msg); } catch (e) { toast(e.message, true); }
    loadTs();
  };
  const head = (badge) => `<div class="card-head"><h2>${ic("share")} Vzdálený přístup</h2>${badge}</div>`;
  const intro = `<p class="muted">Správa NASu a zálohy na jiný Holbox odkudkoli – přes <b>Tailscale</b> (bezplatný účet na tailscale.com). Spojení je šifrované a na routeru se nic nenastavuje.</p>`;
  let html, again = false;
  if (s.installing) {
    html = head(`<span class="badge info">instaluji…</span>`) + intro + `<p>Instaluji Tailscale, chvíli to potrvá…</p>`; again = true;
  } else if (!s.installed) {
    html = head(`<span class="badge">vypnuto</span>`) + intro
      + (s.log && !/HOTOVO/.test(s.log) ? `<div class="notice bad">Instalace se nepovedla.<pre class="log" style="max-height:140px">${esc(s.log.slice(-600))}</pre></div>` : "")
      + `<button class="btn primary" id="tsOn">Zapnout vzdálený přístup</button>`;
  } else if (s.state === "Running") {
    const peers = s.peers || [];
    html = head(`<span class="badge ok">připojeno</span>`)
      + `<dl class="kv"><dt>Účet</dt><dd data-noi18n>${esc(s.tailnet || "–")}</dd><dt>Adresa NASu</dt><dd><b data-noi18n>${esc(ip)}</b>${s.dns ? ` <span class="muted" data-noi18n>${esc(s.dns)}</span>` : ""}</dd>
         <dt>Správa odkudkoli</dt><dd><code data-noi18n>https://${esc(ip)}</code></dd>
         <dt>Zařízení v síti</dt><dd>${peers.length ? peers.map(p => `<span class="ts-peer"><span class="dot ${p.online ? "ok" : ""}"></span><span data-noi18n>${esc(p.name)}</span></span>`).join(" ") : "zatím žádné další"}</dd></dl>
         <p class="muted">V telefonu nebo počítači nainstaluj aplikaci Tailscale a přihlas se stejným účtem – NAS pak otevřeš na adrese výše odkudkoli. Aby prohlížeč nevaroval, nainstaluj do zařízení i certifikát NASu (karta HTTPS v Nastavení → Zabezpečení).</p>
         <div class="row"><button class="btn" id="tsDown">Vypnout</button><button class="btn danger" id="tsOut">Odhlásit NAS z Tailscale</button></div>`;
  } else if (s.auth_url) {
    html = head(`<span class="badge warn">čeká na přihlášení</span>`)
      + `<div class="ts-login"><div><p>Přihlas NAS do svého účtu Tailscale – otevři odkaz (nebo načti QR kód telefonem) a potvrď přidání zařízení.</p>
         <a class="btn primary" href="${esc(s.auth_url)}" target="_blank" rel="noopener">Přihlásit NAS do Tailscale</a>
         <button class="btn" id="tsCancel">Zrušit</button></div><div class="ts-qr">${s.auth_qr || ""}</div></div>`;
    again = true;
  } else if (s.connecting) {
    html = head(`<span class="badge info">připojuji…</span>`) + `<p>Připojuji k Tailscale…</p>`; again = true;
  } else {
    html = head(`<span class="badge">vypnuto</span>`) + intro + `<button class="btn primary" id="tsUp">${s.state === "Stopped" ? "Zapnout" : "Přihlásit NAS do Tailscale"}</button>`;
  }
  el.innerHTML = html;
  $("#tsOn")?.addEventListener("click", async () => {
    try { await api("/api/tailscale", { method: "POST", body: { action: "install" } }); } catch (e) { return toast(e.message, true); }
    const wait = async () => { const x = await api("/api/tailscale").catch(() => ({})); if (!$("#tsCard")) return;
      if (x.installing) return setTimeout(wait, 3000);
      if (x.installed) await api("/api/tailscale", { method: "POST", body: { action: "up" } }).catch(e => toast(e.message, true));
      loadTs(); };
    loadTs(); setTimeout(wait, 3000);
  });
  $("#tsUp")?.addEventListener("click", act("up"));
  $("#tsDown")?.addEventListener("click", act("down", "Vzdálený přístup vypnut"));
  $("#tsCancel")?.addEventListener("click", act("down"));
  $("#tsOut")?.addEventListener("click", () => confirmBox("Odhlásit NAS z Tailscale", "NAS zmizí z tvé sítě Tailscale. Správa odkudkoli a zálohy na jiný Holbox přes Tailscale přestanou fungovat, dokud ho znovu nepřihlásíš.", "Odhlásit",
    () => api("/api/tailscale", { method: "POST", body: { action: "logout" } }).then(() => loadTs())));
  if (again) TS_TIMER = setTimeout(loadTs, 3000);
}
// Časové pásmo – výběr ze všech pásem systému (skupiny podle oblasti). Prohlížeč zná své pásmo → web ho nabídne.
const BROWSER_TZ = (() => { try { return Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch { return ""; } })();
function tzSelect(id, zones, sel) {
  const g = {};
  zones.forEach(z => { const k = z.includes("/") ? z.split("/")[0] : "UTC"; (g[k] = g[k] || []).push(z); });
  return `<select id="${id}" data-noi18n>${Object.keys(g).sort().map(k => `<optgroup label="${esc(k)}">${g[k].map(z =>
    `<option value="${esc(z)}" ${z === sel ? "selected" : ""}>${esc(z.replace(/_/g, " "))}</option>`).join("")}</optgroup>`).join("")}</select>`;
}
async function loadTz() {
  const z = await api("/api/timezone").catch(() => null);
  const el = $("#tzCard");
  if (!el || !z) return;
  const other = BROWSER_TZ && BROWSER_TZ !== z.tz && z.zones.includes(BROWSER_TZ);
  el.innerHTML = `<div class="card-head"><h2>Čas a časové pásmo</h2>${z.ntp == null ? "" : `<span class="badge ${z.ntp ? "ok" : "warn"}">${z.ntp ? "synchronizováno" : "nesynchronizováno"}</span>`}</div>
    <dl class="kv"><dt>Čas NASu</dt><dd data-noi18n>${esc(z.now)} · UTC${esc(z.offset.slice(0, 3) + ":" + z.offset.slice(3))}</dd></dl>
    <label style="margin-top:10px">Časové pásmo${tzSelect("tzSel", z.zones, z.tz)}</label>
    ${other ? `<p class="muted" style="margin:8px 0 0">Tvůj prohlížeč je v pásmu <b data-noi18n>${esc(BROWSER_TZ)}</b> – <a href="#" id="tzUse">použít</a></p>` : ""}
    <p class="muted">Podle pásma běží snapshoty, plán zapnutí a vypnutí i noční údržba.</p>
    <div class="err" id="tzErr"></div><button class="btn primary" id="tzSave">Uložit pásmo</button>`;
  if ($("#tzUse")) $("#tzUse").onclick = e => { e.preventDefault(); $("#tzSel").value = BROWSER_TZ; };
  $("#tzSave").onclick = async e => {
    e.target.disabled = true; $("#tzErr").textContent = "";
    try { await api("/api/timezone", { method: "POST", body: { tz: $("#tzSel").value } }); toast("Časové pásmo uloženo"); loadTz(); }
    catch (x) { $("#tzErr").textContent = x.message; e.target.disabled = false; }
  };
}
// Vzhled správy (pamatuje si ho prohlížeč): moderní tři + retro (retro.css)
function themeCard() {
  const opts = [
    ["dark", "Tmavý", "výchozí", "#0f1420", "#e6ebf5", ["#3b82f6", "#22c55e"]],
    ["teal", "Tyrkysový", "tmavý s tyrkysovou", "#0a1716", "#e6ebf5", ["#14b8a6", "#2dd4bf"]],
    ["light", "Světlý", "pro světlou místnost", "#eef2f8", "#1b2333", ["#3b82f6", "#22c55e"]],
    ["amber", "Hercules jantar", "retro monitor", "#0b0700", "#ffb000", ["#ffb000", "#b37a00"]],
    ["green", "Hercules zelený", "retro monitor", "#010a02", "#33ff66", ["#33ff66", "#1fa83f"]],
    ["mono", "Černobílý", "retro monitor", "#050505", "#f2f2f2", ["#ffffff", "#8c8c8c"]],
    ["cga", "CGA", "retro 4 barvy", "#000000", "#ffffff", ["#55ffff", "#ff55ff"]]];
  const cur = THEME();
  return `<div class="card block"><h2>Vzhled</h2>
    <div class="theme-pick">${opts.map(([k, name, sub, bg, fg, c]) => `<button type="button" class="theme-opt ${k === cur ? "sel" : ""}" data-theme="${k}">
      <span class="tp-sw" style="background:${bg};color:${fg}" data-noi18n>Holbox ${c.map(x => `<i style="background:${x}"></i>`).join("")}</span>
      <b>${name}</b><small>${sub}</small></button>`).join("")}</div></div>`;
}

pages.settings = async () => {
  let n = null, t = null;
  n = await api("/api/net").catch(unlessStale(null));
  t = await api("/api/tls").catch(unlessStale(null));
  const tf = await api("/api/2fa").catch(unlessStale(null));
  const st = await api("/api/stats-setting").catch(unlessStale(null));
  const ipOnly = c => (c || "").split("/")[0];
  let tab = "net";
  try { tab = localStorage.getItem("archa.setTab") || "net"; } catch { }
  const tabs = [
    ["net", "🌐", "Síť", n ? `<span data-noi18n>${esc(ipOnly(n.address))}</span> · ${n.mode === "static" ? "pevná IP" : "DHCP"}` : ""],
    ["sec", "🔒", "Zabezpečení", `HTTPS · heslo · 2FA ${tf && tf.enabled ? "zapnuto" : "vypnuto"}`],
    ["sys", "⚙️", "Systém", "vzhled · záloha · statistika · tovární nastavení"]];
  main().innerHTML = `<h1>Nastavení</h1><p class="sub">Síť, zabezpečení správy a údržba systému</p>
    <div class="set-tabs">${tabs.map(([k, ico, t, sub]) => `<button class="set-tab ${k === tab ? "sel" : ""}" data-stab="${k}"><span class="set-ico">${ico}</span><span><b data-noi18n>${LANG === "en" ? { net: "Network", sec: "Security", sys: "System" }[k] : t}</b><small>${sub}</small></span></button>`).join("")}</div>
    <div class="set-pane" data-pane="net">
    ${n ? `<div class="card"><div class="card-head"><h2>Síť (LAN)</h2><span class="badge ${n.link === "up" ? "ok" : "bad"}">${n.link === "up" ? "připojeno" : "odpojeno"}</span></div>
      <div class="net-grid">
        <dl class="kv net-now"><dt>Rozhraní</dt><dd>${esc(n.iface)}</dd><dt>MAC adresa</dt><dd>${esc(n.mac)}</dd>
          <dt>Rychlost linky</dt><dd>${n.speed > 0 ? (n.speed >= 1000 ? n.speed / 1000 + " Gb/s" : n.speed + " Mb/s") : "neznámá (virtuální karta)"}</dd>
          <dt>Režim</dt><dd>${n.mode === "static" ? "pevná IP" : "DHCP (automaticky)"}</dd>
          <dt>IP adresa</dt><dd><b>${esc(n.address)}</b></dd><dt>Brána</dt><dd>${esc(n.gateway)}</dd><dt>DNS</dt><dd>${esc(n.dns.join(", ") || "–")}</dd></dl>
        <div class="form-grid">
          <label class="full">Název počítače (hostname)<input id="nHost" autocomplete="off" value="${esc(n.hostname)}" maxlength="63"></label>
          <div class="full row"><label class="check"><input type="radio" name="nMode" value="dhcp" ${n.mode === "dhcp" ? "checked" : ""}> DHCP (adresu přidělí router)</label>
            <label class="check"><input type="radio" name="nMode" value="static" ${n.mode === "static" ? "checked" : ""}> Pevná IP adresa</label></div>
          <label class="st">IP adresa / maska<input id="nAddr" autocomplete="off" value="${esc(n.mode === "static" ? n.conf.address : n.address)}" placeholder="192.168.1.50/24"></label>
          <label class="st">Brána<input id="nGw" autocomplete="off" value="${esc(n.mode === "static" ? n.conf.gateway : n.gateway)}" placeholder="192.168.1.1"></label>
          <label>DNS 1<input id="nDns1" autocomplete="off" value="${esc((n.conf.dns || [])[0] || "")}" placeholder="${esc(n.dns[0] || "192.168.1.1")}"></label>
          <label>DNS 2<input id="nDns2" autocomplete="off" value="${esc((n.conf.dns || [])[1] || "")}" placeholder="volitelné, např. 1.1.1.1"></label>
          <p class="muted full" style="margin:0">Prázdné DNS = použít DNS od routeru (DHCP). Pevnou IP vol mimo rozsah DHCP routeru, nebo si ji na routeru zarezervuj.
            Po změně adresy máš <b>90 sekund</b> na potvrzení z nové adresy – jinak se NAS sám vrátí k původnímu nastavení.</p>
          <div class="err full" id="nErr"></div>
          <div class="full"><button class="btn primary" id="nSave">Uložit síť</button></div>
        </div>
      </div></div>` : ""}
    <div class="card block" id="tsCard"><h2>Vzdálený přístup</h2><p class="muted">Načítám…</p></div>
    </div>
    <div class="set-pane" data-pane="sec">
    <div class="grid wide"><div class="card"><h2>Heslo správce (admin)</h2>
      <input type="text" name="username" autocomplete="username" value="${esc(ME_USER || "admin")}" readonly hidden aria-hidden="true" tabindex="-1">
      <label>Současné heslo<input type="password" id="aOld" autocomplete="current-password"></label><label style="margin-top:10px">Nové heslo (min. 8 znaků)<input type="password" id="aNew" autocomplete="new-password"></label>
      <label style="margin-top:10px">Znovu<input type="password" id="aNew2" autocomplete="new-password"></label><div class="err" id="aErr"></div><button class="btn primary" id="aOk">Změnit heslo</button></div>
      ${tf ? tfaCard(tf) : ""}
      <div class="card" id="rsCard"><h2>Záchranný list</h2><p class="muted">Načítám…</p></div>
</div>
    ${t ? `<div class="block">${tlsCard(t)}</div>` : ""}
    </div>
    <div class="set-pane" data-pane="sys">
    ${themeCard()}
    <div class="grid wide">
    <div class="card" id="tzCard"><h2>Čas a časové pásmo</h2><p class="muted">Načítám…</p></div>
    <div class="card"><h2>Záloha nastavení</h2>
      <p class="muted">Stáhne do počítače soubor s nastavením NASu: účet správce, názvy poolů a jazyk, sdílené složky a oprávnění, uživatele, plány snapshotů, zálohovací úlohy, Telegram, okno údržby, UPS, HTTPS certifikační autoritu, název a síť + přehled poolů a složek. Data v poolech v záloze nejsou (pool se na novém systému připojí přes Importovat pool). Soubor obsahuje otisky hesel, token bota, klíč pro zálohy a klíč certifikační autority – uchovávej ho v bezpečí.</p>
      <div class="row"><button class="btn primary" id="sBk">Stáhnout zálohu nastavení</button>
        <button class="btn" id="rPick">Obnovit nastavení ze zálohy…</button><input type="file" id="rFile" accept=".gz,.tgz,application/gzip" hidden>
        <span class="spacer"></span><a class="btn ghost sm" href="https://holbox.cz/${LANG === "en" ? "en/" : ""}#obnova" target="_blank" rel="noopener">Co dělat, když se něco pokazí ↗</a></div></div>
    <div class="card" id="cfgCard"><h2>Záloha nastavení na poolech</h2><p class="muted">Načítám…</p></div>
    ${st ? `<div class="card"><div class="card-head"><h2>Anonymní statistika</h2>
        <label class="check" style="margin:0"><input type="checkbox" id="stOn" ${st.enabled ? "checked" : ""}> <span>zapnuto</span></label></div>
      <p class="muted" style="margin:0">Čtyřikrát denně NAS anonymně ohlásí, že běží, a jakou má verzi – autor tak ví, kolik NASů a jakých verzí se používá a přibližně kde. Bez osobních údajů a bez souborů. <a href="https://holbox.cz/soukromi.html" target="_blank" rel="noopener">Ochrana soukromí</a></p></div>` : ""}
    </div>
    <div class="card block fr-card"><div class="fr-ico">↺</div><div class="fr-txt"><h2>Tovární nastavení</h2>
      <p class="muted">Vrátí NAS do stavu po instalaci: smaže účet správce, uživatele, sdílené složky, zálohovací úlohy, upozornění a aplikace. <b>Síť a název NASu zůstanou</b>, data v poolech také – pooly se jen odpojí a průvodce prvním spuštěním je nabídne k připojení.</p></div>
      <button class="btn danger" id="frOpen">Obnovit tovární nastavení…</button></div>
    </div>`;
  const showTab = k => {
    $$(".set-tab").forEach(b => b.classList.toggle("sel", b.dataset.stab === k));
    $$(".set-pane").forEach(p => p.classList.toggle("hidden", p.dataset.pane !== k));
    try { localStorage.setItem("archa.setTab", k); } catch { }
  };
  $$(".set-tab").forEach(b => b.onclick = () => showTab(b.dataset.stab));
  $$(".theme-opt").forEach(b => b.onclick = () => { setTheme(b.dataset.theme); $$(".theme-opt").forEach(x => x.classList.toggle("sel", x === b)); });
  showTab(tabs.some(x => x[0] === tab) ? tab : "net");
  loadTs();
  loadTz();
  rescueCardLoad();
  $("#frOpen").onclick = () => factoryDialog(tf, n);
  if ($("#stOn")) $("#stOn").onchange = async e => {
    try { const r = await api("/api/stats-setting", { method: "POST", body: { enabled: e.target.checked } }); toast(r.enabled ? (LANG === "en" ? "Statistics on" : "Statistika zapnuta") : (LANG === "en" ? "Statistics off" : "Statistika vypnuta")); }
    catch (x) { toast(x.message, true); e.target.checked = !e.target.checked; }
  };
  if (n) {
    const sync = () => $$(".st").forEach(l => l.style.display = $("input[name=nMode]:checked").value === "static" ? "" : "none");
    $$("input[name=nMode]").forEach(r => r.onchange = sync); sync();
    $("#nSave").onclick = () => {
      const body = { hostname: $("#nHost").value.trim(), mode: $("input[name=nMode]:checked").value,
        address: $("#nAddr").value.trim(), gateway: $("#nGw").value.trim(), dns: [$("#nDns1").value.trim(), $("#nDns2").value.trim()] };
      const newIp = body.mode === "static" ? ipOnly(body.address) : null;
      const moving = body.mode !== n.mode || (body.mode === "static" && (body.address !== n.conf.address || body.gateway !== n.conf.gateway));
      confirmBox("Uložit nastavení sítě",
        `${moving ? (newIp && newIp !== ipOnly(n.address) ? `NAS se přepne na adresu <b>${esc(newIp)}</b>. Pak otevři <b>https://${esc(newIp)}</b>, přihlas se a změnu potvrď do 90 sekund.` :
          body.mode === "dhcp" ? "NAS si vyžádá adresu od routeru (DHCP). Pokud se změní, najdeš ji v seznamu klientů na routeru. Potvrď do 90 sekund." :
          "Síť se nastaví znovu. Potvrď do 90 sekund.") + " Bez potvrzení se NAS <b>sám vrátí</b> k původnímu nastavení."
          : "Uloží se název počítače a DNS – spojení se nepřeruší."}`, "Uložit",
        async () => {
          const r = await api("/api/net", { method: "POST", body });
          HOST = body.hostname || HOST;
          if (r.pending) netPending({ deadline: Math.floor(srvNow()) + r.seconds, new_ip: r.new_ip, old_ip: ipOnly(n.address) }, true);
          else toast("Síť uložena");
        });
    };
  }
  tfaBind();
  $("#tlsSwitch")?.addEventListener("click", () => confirmBox("Přepnout na certifikát od autority NASu",
    "NAS začne používat nový certifikát podepsaný svou autoritou a stránka se načte znovu. Pokud certifikát autority v tomto zařízení ještě nemáš nainstalovaný, prohlížeč jednou varuje stejně jako dosud.", "Přepnout",
    async () => { await api("/api/tls", { method: "POST", body: { action: "switch" } }); toast("Certifikát přepnut – načítám stránku znovu"); setTimeout(() => location.reload(), 1500); }));
  $("#tlsReissue")?.addEventListener("click", () => act(() => api("/api/tls", { method: "POST", body: { action: "reissue" } }), "Certifikát vydán znovu"));
  $("#sBk").onclick = settingsDownloadDialog;
  cfgCardLoad();
  $("#rPick").onclick = () => $("#rFile").click();
  $("#rFile").onchange = () => { const f = $("#rFile").files[0]; $("#rFile").value = ""; if (f) restoreDialog(f); };
  $("#aOk").onclick = async () => {
    if ($("#aNew").value !== $("#aNew2").value) return $("#aErr").textContent = "Hesla se neshodují";
    try { await api("/api/settings/admin-password", { method: "POST", body: { old: $("#aOld").value, new: $("#aNew").value } }); toast("Heslo změněno"); ["#aOld", "#aNew", "#aNew2"].forEach(q => { if ($(q)) $(q).value = ""; }); $("#aErr").textContent = ""; }
    catch (e) { $("#aErr").textContent = e.message; }
  };
};

// ------------------------------------------------------------ Tovární nastavení
// Okno jako průvodce s ikonami: 1) záloha nastavení, 2) co se stane (+ volitelně smazat data), 3) potvrzení heslem.
async function factoryDialog(tf, net) {
  let s = null;
  try { s = await api("/api/storage"); } catch { }
  const pls = (s && s.pools) || [], host = (net && net.hostname) || HOST, tfa = !!(tf && tf.enabled);
  let bk = false;
  const box = modal(`<h2>Obnovit tovární nastavení</h2>
    <p class="muted">NAS se vrátí do stavu po instalaci. Projdi tři kroky:</p>
    <div class="tg-steps fr-steps">
      <div class="tg-step line" id="frS1"><div class="tg-num">💾</div><div class="tg-step-body"><div class="tg-step-head"><h3>Záloha nastavení</h3></div>
        <p class="muted">Doporučujeme si nejdřív stáhnout zálohu nastavení – kdyby sis to rozmyslel, vrátíš z ní všechno zpátky (Nastavení → Obnovit nastavení ze zálohy…, nebo v průvodci).</p>
        <button class="btn" id="frBk">Stáhnout zálohu nastavení</button><div class="err" id="frBkErr"></div></div></div>
      <div class="tg-step line" id="frS2"><div class="tg-num">📋</div><div class="tg-step-body"><div class="tg-step-head"><h3>Co se stane</h3></div>
        <div class="fr-cols"><div><b class="fr-bad">Smaže se</b><ul>
          <li>účet správce, heslo a dvoufázové ověření</li><li>uživatelé, skupiny a hesla pro sdílení</li><li>sdílené složky a koš</li>
          <li>plány snapshotů a zálohovací úlohy</li><li>Telegram a e-mail</li><li>UPS, plán zapnutí a vypnutí, okno údržby</li>
          <li>iSCSI disky a Home Assistant (jeho disk v poolu zůstane)</li><li>názvy poolů a pozice disků</li><li>historie akcí a upozornění</li></ul></div>
          <div><b class="fr-ok">Zůstane</b><ul><li>síť (IP adresa, brána, DNS) a název NASu <b data-noi18n>${esc(host)}</b></li><li>systém a Holbox NAS v aktuální verzi</li><li>HTTPS certifikát</li>
          <li>${pls.length ? `data v poolech <b data-noi18n>${pls.map(p => esc(p.label || PL(p.name))).join(", ")}</b> – pooly se odpojí, průvodce je nabídne k připojení` : "data na discích"}</li></ul></div></div>
        ${pls.length ? `<label class="check fr-wipe"><input type="checkbox" id="frWipe"> <span><b>Smazat i všechna data na discích</b> – pooly se zničí a disky vymažou. Nejde vrátit.</span></label>
          <label class="hidden" id="frWipeL">Pro smazání dat napiš název NASu (<b data-noi18n>${esc(host)}</b>)<input id="frWipeName" autocomplete="off"></label>` : ""}</div></div>
      <div class="tg-step" id="frS3"><div class="tg-num">🔒</div><div class="tg-step-body"><div class="tg-step-head"><h3>Potvrzení</h3></div>
        <div class="form-grid"><input type="text" name="username" autocomplete="username" value="${esc(ME_USER || "admin")}" readonly hidden aria-hidden="true" tabindex="-1">
          <label>Heslo správce<input type="password" id="frPw" autocomplete="current-password"></label>
          ${tfa ? `<label>Kód z aplikace (2FA)<input id="frCode" inputmode="numeric" maxlength="6" autocomplete="one-time-code"></label>` : "<span></span>"}
          <label class="full"><span>Pro potvrzení napiš <b data-noi18n>${LANG === "en" ? "RESET" : "OBNOVIT"}</b></span><input id="frConfirm" autocomplete="off"></label></div>
        <p class="muted" style="font-size:12.5px">Po obnově se otevře průvodce prvním spuštěním. Dokončit ho může jen tento prohlížeč (30 minut), potom kdokoli z domácí sítě.</p></div></div>
    </div>
    <div class="err" id="frErr"></div>
    <div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn danger" id="frGo" disabled>Obnovit tovární nastavení</button></div>`, true);
  box.querySelector("[data-x]").onclick = closeModal;
  const sync = () => {
    const wipe = $("#frWipe")?.checked;
    $("#frWipeL")?.classList.toggle("hidden", !wipe);
    $("#frS1").classList.toggle("done", bk);
    $("#frS1 .tg-num").textContent = bk ? "✓" : "💾";
    const s2 = !wipe || $("#frWipeName").value.trim() === host;
    $("#frS2").classList.toggle("done", s2 && bk);
    const ok = $("#frPw").value && $("#frConfirm").value.trim().toUpperCase() === (LANG === "en" ? "RESET" : "OBNOVIT") && (!tfa || /^\d{6}$/.test($("#frCode").value.trim())) && s2;
    $("#frS3").classList.toggle("active", ok);
    $("#frGo").disabled = !ok;
    $("#frGo").textContent = wipe ? "Obnovit a smazat data" : "Obnovit tovární nastavení";
  };
  $("#frBk").addEventListener("click", async () => {
    $("#frBkErr").textContent = "";
    if (!$("#frPw").value) { $("#frPw").focus(); return $("#frBkErr").textContent = tr("Pro stažení zálohy nejdřív zadej heslo správce (krok 3)", "To download the backup, first enter the administrator password (step 3)"); }
    try { await settingsDownload($("#frPw").value); bk = true; sync(); } catch (e) { $("#frBkErr").textContent = e.message; }
  });
  $$("input", box).forEach(i => i.addEventListener("input", sync)); $("#frWipe")?.addEventListener("change", sync);
  sync();
  $("#frGo").onclick = async () => {
    const btn = $("#frGo"); btn.disabled = true; $("#frErr").textContent = "";
    try {
      await api("/api/factory-reset", { method: "POST", body: { password: $("#frPw").value, code: $("#frCode")?.value || "", confirm: $("#frConfirm").value,
        wipe: !!$("#frWipe")?.checked, wipe_name: $("#frWipeName")?.value || "" } });
      closeModal(); factoryProgress();
    } catch (e) { $("#frErr").textContent = e.message; btn.disabled = false; }
  };
}
// průběh obnovy přes celou obrazovku (kroky jako u Home Assistanta), na konci průvodce prvním spuštěním
function factoryProgress() {
  clearInterval(timer); clearInterval(actTimer);
  let o = $("#powerOv");
  if (!o) { o = document.createElement("div"); o.id = "powerOv"; o.className = "setup"; document.body.append(o); }
  const draw = st => {
    const steps = st.steps || ["Kontrola"], cur = st.running === false ? steps.length : (st.step || 0);
    o.innerHTML = `<div class="setup-box"><div class="brand big" style="justify-content:center"><img class="logo" src="/static/logo.svg" alt="">${BRAND_WORD}</div>
      <h1 style="text-align:center">${st.running === false ? "Tovární nastavení obnoveno" : "Obnovuji tovární nastavení…"}</h1>
      <ol class="ha-steps">${steps.map((t, i) => `<li class="${i < cur ? "done" : i === cur ? "now" : ""}"><span>${i < cur ? "✓" : i + 1}</span>${t}</li>`).join("")}</ol>
      <div class="bar ha-bar run"><span style="width:${Math.max(4, Math.min(100, cur / steps.length * 100))}%"></span></div>
      ${(st.errors || []).length ? `<div class="notice" style="margin-top:12px">Některé kroky se nepovedly (zbytek proběhl):<br>${st.errors.map(esc).join("<br>")}</div>` : ""}
      <p class="muted" style="text-align:center;margin-top:12px">${st.running === false ? "Za chvíli se otevře průvodce prvním spuštěním…" : "Nic neklikej – stránka se sama obnovuje."}</p></div>`;
  };
  draw({ running: true, step: 0, steps: ["Kontrola", "Aplikace a služby", "Sdílení a uživatelé", "Úložiště", "Účet a záznamy", "Hotovo"] });
  const poll = setInterval(async () => {
    let st;
    try { st = await (await fetch("/api/setup/factory", { cache: "no-store" })).json(); } catch { return; }
    if (!st || !st.steps) return;
    draw(st);
    if (st.running === false) {
      clearInterval(poll);
      try { sessionStorage.removeItem("archa-wiz"); } catch { }
      setTimeout(() => { location.hash = ""; location.reload(); }, (st.errors || []).length ? 8000 : 2500);
    }
  }, 1000);
}

// Dvoufázové ověření (TOTP) + ochrana proti hádání hesla
function tfaCard(f) {
  return `<div class="card"><div class="card-head"><h2>Dvoufázové ověření (2FA)</h2><span class="badge ${f.enabled ? "ok" : "warn"}">${f.enabled ? "zapnuto" : "vypnuto"}</span></div>
    <p class="muted">Při přihlášení se kromě hesla zadává 6místný kód z aplikace v mobilu – <b>Google Authenticator</b>, Microsoft Authenticator, Aegis, 2FAS… Ani s uhodnutým heslem se tak nikdo bez tvého mobilu nepřihlásí.</p>
    ${f.enabled ? `<dl class="kv"><dt>Zapnuto od</dt><dd>${f.since ? dt(f.since) : "–"}</dd><dt>Záchranné kódy</dt><dd data-noi18n>${LANG === "en" ? `<b>${f.recovery_left}</b> of 10 left` : `zbývá <b>${f.recovery_left}</b> z 10`}</dd>
      <dt>Toto zařízení</dt><dd>${f.trusted ? "důvěryhodné (kód se 30 dní nezadává)" : "kód se zadává při každém přihlášení"}</dd></dl>
      <div class="row" style="margin-top:10px"><button class="btn sm" id="tfaRec">Nové záchranné kódy</button><button class="btn sm" id="tfaForget">Zapomenout důvěryhodná zařízení</button><button class="btn sm danger" id="tfaOff">Vypnout 2FA</button></div>
      <p class="muted" style="font-size:12px">Ztratíš mobil i záchranné kódy? Na konzoli NASu (monitor a klávesnice, nebo SSH jako root s klíčem) spusť <code>holbox-nas-2fa-off</code>.</p>`
    : `<button class="btn primary" id="tfaOn">Zapnout dvoufázové ověření</button>`}
    <p class="muted" style="font-size:12px;margin-bottom:0">Ochrana proti hádání hesla: po ${f.lock.fails} neúspěšných pokusech během ${f.lock.window} minut se přihlašování z dané adresy na ${f.lock.time} minut zablokuje a přijde upozornění (zvoneček + Telegram).</p></div>`;
}
function tfaCodes(codes) {
  const txt = LANG === "en"
    ? `Holbox NAS (${HOST}) – two-factor authentication recovery codes\nEach code works only once.\n\n${codes.join("\n")}\n`
    : `Holbox NAS (${HOST}) – záchranné kódy pro dvoufázové ověření\nKaždý kód platí jen jednou.\n\n${codes.join("\n")}\n`;
  const box = modal(`<h2>Záchranné kódy</h2>
    <p>Ulož si je mimo mobil (vytiskni, správce hesel…). Když mobil ztratíš, přihlásíš se místo kódu z aplikace <b>jedním z nich</b> – každý platí jen jednou. <b>Znovu už je neuvidíš.</b></p>
    <pre class="log" data-noi18n style="font-size:16px;columns:2">${codes.map(esc).join("\n")}</pre>
    <div class="modal-actions"><a class="btn" id="tfaDl" download="holbox-nas-${esc(HOST)}-zachranne-kody.txt">Stáhnout jako soubor</a><button class="btn primary" data-x>Mám je uložené</button></div>`);
  box.querySelector("#tfaDl").href = URL.createObjectURL(new Blob([txt], { type: "text/plain" }));
  box.querySelector("[data-x]").onclick = () => { closeModal(); pages.settings(); };
}
// záloha nastavení obsahuje otisky hesel a klíče → server ji vydá jen po zadání hesla správce (POST)
async function settingsDownload(pw) {
  const r = await fetch("/api/settings/backup", { method: "POST", headers: { "X-MiniNAS": "1", "Content-Type": "application/json" }, body: JSON.stringify({ password: pw }) });
  if (r.status === 401) { if ($("#login").classList.contains("hidden")) showLogin(); throw new Error("nepřihlášen"); }
  if (!r.ok) { let d = {}; try { d = await r.json(); } catch { } throw new Error(d.error || ("HTTP " + r.status)); }
  const blob = await r.blob();
  const m = (r.headers.get("Content-Disposition") || "").match(/filename="([^"]+)"/);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = m ? m[1] : "holbox-nastaveni.tar.gz";
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}
function settingsDownloadDialog() {
  const box = modal(`<h2>Stáhnout zálohu nastavení</h2><p>Soubor obsahuje otisky hesel a klíče NASu – pro stažení zadej heslo správce.</p>
    <label>Heslo správce<input type="password" id="sbPw" autocomplete="current-password"></label>
    <div class="err" id="sbErr"></div><div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="sbOk">Stáhnout</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#sbPw").focus();
  const go = async () => {
    $("#sbOk").disabled = true;
    try { await settingsDownload($("#sbPw").value); closeModal(); toast(tr("Záloha nastavení stažena", "Settings backup downloaded")); }
    catch (e) { $("#sbErr").textContent = e.message; $("#sbOk").disabled = false; }
  };
  $("#sbOk").onclick = go;
  $("#sbPw").onkeydown = e => { if (e.key === "Enter") go(); };
}
// Záchranný list: jeden PDF se vším k obnově dat (cloud, šifrované složky, postup) – karta ukazuje jen stav, tajemství až po hesle
async function rescueCardLoad() {
  const el = $("#rsCard"); if (!el) return;
  const H = b => `<div class="card-head"><h2 data-noi18n>${tr("Záchranný list", "Rescue sheet")}</h2>${b}</div>`;
  let r;
  try { r = await api("/api/rescue"); } catch (e) { el.innerHTML = H("") + `<div class="notice bad">${esc(e.message)}</div>`; return; }
  const nc = r.cloud.length, ne = r.enc.length, man = r.enc.filter(x => !x.auto).length;
  const sw = `<label class="check" style="margin:0" data-noi18n><input type="checkbox" id="rsOn" ${r.enabled ? "checked" : ""}> <span>${tr("povolen", "enabled")}</span></label>`;
  if (!r.enabled) {
    el.innerHTML = H(sw) + `<p class="muted" style="margin:0" data-noi18n>${tr("Vypnuto – záchranný list s hesly k zálohám a šifrovaným složkám nejde vytvořit (ani s heslem správce). Jednorázové listy po založení cloudové zálohy nebo šifrované složky se nabízejí dál.", "Disabled – the rescue sheet with the passwords to backups and encrypted folders cannot be created (not even with the admin password). One-time sheets after creating a cloud backup or an encrypted folder are still offered.")}</p>`;
    $("#rsOn").onchange = rescueToggle; return;
  }
  const badge = r.at ? (r.fresh ? `<span class="badge ok">${tr("aktuální", "up to date")}</span>` : `<span class="badge warn">${tr("zastaralý", "out of date")}</span>`)
    : (nc || ne ? `<span class="badge warn">${tr("zatím nevytištěn", "not printed yet")}</span>` : "");
  const parts = [];
  if (nc) parts.push(LANG === "en" ? `${nc} cloud backup${nc > 1 ? "s" : ""}` : `${nc} ${nc === 1 ? "záloha" : nc < 5 ? "zálohy" : "záloh"} do cloudu`);
  if (ne) parts.push(LANG === "en" ? `${ne} encrypted folder${ne > 1 ? "s" : ""}` : `${ne} ${ne === 1 ? "šifrovaná složka" : ne < 5 ? "šifrované složky" : "šifrovaných složek"}`);
  el.innerHTML = H(`<span class="row" style="gap:10px;margin:0">${badge}${sw}</span>`) + `<div data-noi18n>
    <p class="muted" style="margin-top:0">${tr("Jeden list se vším, co je potřeba k obnově dat, když NAS shoří, ztratí se nebo se rozbije: přístup k záloze do cloudu, hesla šifrovaných složek a postup obnovy krok za krokem. Vytiskni ho a ulož mimo dům.",
      "One sheet with everything needed to restore your data if the NAS burns, is lost or breaks: access to the cloud backup, the encrypted folders' passwords and a step-by-step restore guide. Print it and keep it outside your home.")}</p>
    <dl class="kv"><dt>${tr("Obsahuje", "Contains")}</dt><dd>${parts.length ? esc(parts.join(" · ")) : tr("postup obnovy (zálohu do cloudu ani šifrovanou složku zatím nemáš)", "the restore guide (no cloud backup or encrypted folder yet)")}</dd>
    <dt>${tr("Vytištěn", "Printed")}</dt><dd>${r.at ? dt(r.at) : "–"}</dd></dl>
    ${man ? `<p class="muted" style="font-size:12.5px">${LANG === "en" ? `The NAS does not know the password of ${man} encrypted folder${man > 1 ? "s" : ""} (no automatic unlock) – the sheet leaves a line to write it by hand.` : `Heslo ${man === 1 ? "jedné šifrované složky" : man + " šifrovaných složek"} NAS nezná (nemá automatické odemykání) – na listu je pro něj řádek k dopsání rukou.`}</p>` : ""}
    ${r.at && !r.fresh ? `<div class="notice warn">${tr("Od vytištění se změnila záloha do cloudu nebo šifrovaná složka – starý list už nemusí stačit. Vytiskni nový a starý skartuj.", "A cloud backup or an encrypted folder has changed since printing – the old sheet may no longer be enough. Print a new one and shred the old one.")}</div>` : ""}
    <div class="row" style="margin-top:10px"><button class="btn ${r.at && r.fresh ? "" : "primary"}" id="rsMake">${tr("Vytvořit záchranný list (PDF)…", "Create the rescue sheet (PDF)…")}</button></div></div>`;
  $("#rsMake").onclick = rescueDialog;
  $("#rsOn").onchange = rescueToggle;
}
function rescueToggle(e) {
  if (!e.target.checked) {
    e.target.checked = true;
    return confirmBox(tr("Vypnout záchranný list", "Disable the rescue sheet"), tr("Záchranný list s hesly k zálohám a šifrovaným složkám pak nepůjde vytvořit. Zapnout ho znovu půjde jen s heslem správce.", "The rescue sheet with the passwords to backups and encrypted folders can then not be created. Turning it back on needs the admin password."),
      tr("Vypnout", "Disable"), async () => { await api("/api/rescue/enabled", { method: "POST", body: { on: false } }); toast(tr("Záchranný list vypnut", "Rescue sheet disabled")); rescueCardLoad(); });
  }
  e.target.checked = false;
  const box = modal(`<h2 data-noi18n>${tr("Povolit záchranný list", "Enable the rescue sheet")}</h2>
    <label data-noi18n>${tr("Heslo správce", "Admin password")}<input type="password" id="rsEnPw" autocomplete="current-password"></label>
    <div class="err" id="rsEnErr"></div><div class="modal-actions" data-noi18n><button class="btn" data-x>${tr("Zrušit", "Cancel")}</button><button class="btn primary" id="rsEnOk">${tr("Povolit", "Enable")}</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal; $("#rsEnPw").focus();
  const go = async () => { try { await api("/api/rescue/enabled", { method: "POST", body: { on: true, password: $("#rsEnPw").value } }); closeModal(); toast(tr("Záchranný list povolen", "Rescue sheet enabled")); rescueCardLoad(); } catch (x) { $("#rsEnErr").textContent = x.message; } };
  $("#rsEnOk").onclick = go; $("#rsEnPw").onkeydown = k => { if (k.key === "Enter") go(); };
}
function rescueDialog() {
  const box = modal(`<h2 data-noi18n>${tr("Vytvořit záchranný list", "Create the rescue sheet")}</h2>
    <p data-noi18n>${tr("List obsahuje <b>hesla a klíče k tvým zálohám</b> – kdo ho má, dostane se k datům. Proto ho NAS nikam neukládá a pro vytvoření je potřeba heslo správce.",
      "The sheet contains <b>the passwords and keys to your backups</b> – whoever has it can get to the data. That is why the NAS does not store it anywhere and the admin password is needed to create it.")}</p>
    <label data-noi18n>${tr("Heslo správce", "Admin password")}<input type="password" id="rsPw" autocomplete="current-password"></label>
    <div class="err" id="rsErr"></div><div class="modal-actions" data-noi18n><button class="btn" data-x>${tr("Zrušit", "Cancel")}</button><button class="btn primary" id="rsOk">${tr("Stáhnout PDF", "Download PDF")}</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#rsPw").focus();
  const go = async () => {
    $("#rsOk").disabled = true;
    try {
      const r = await fetch("/api/rescue/sheet", { method: "POST", headers: { "X-MiniNAS": "1", "Content-Type": "application/json" }, body: JSON.stringify({ password: $("#rsPw").value, lang: LANG }) });
      if (r.status === 401) { if ($("#login").classList.contains("hidden")) showLogin(); throw new Error("nepřihlášen"); }
      if (!r.ok) { let d = {}; try { d = await r.json(); } catch { } throw new Error(d.error || ("HTTP " + r.status)); }
      const blob = await r.blob(), m = (r.headers.get("Content-Disposition") || "").match(/filename="?([^";]+)"?/);
      const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = m ? m[1] : "holbox-zachranny-list.pdf";
      document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 10000);
      closeModal(); toast(tr("Záchranný list stažen – vytiskni ho a soubor z počítače smaž", "Rescue sheet downloaded – print it and delete the file from your computer")); rescueCardLoad();
    } catch (e) { $("#rsErr").textContent = e.message; $("#rsOk").disabled = false; }
  };
  $("#rsOk").onclick = go;
  $("#rsPw").onkeydown = e => { if (e.key === "Enter") go(); };
}
function tfaPw(title, text, okLabel, path) {
  const box = modal(`<h2>${esc(title)}</h2><p>${text}</p><label>Heslo správce<input type="password" id="tfaPwIn" autocomplete="current-password"></label>
    <div class="err" id="tfaPwErr"></div><div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="tfaPwOk">${esc(okLabel)}</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#tfaPwIn").focus();
  $("#tfaPwOk").onclick = async () => {
    try {
      const r = await api(path, { method: "POST", body: { password: $("#tfaPwIn").value } });
      if (r.recovery) return tfaCodes(r.recovery);
      closeModal(); toast("Hotovo"); pages.settings();
    } catch (e) { $("#tfaPwErr").textContent = e.message; }
  };
}
function tfaBind() {
  $("#tfaOn")?.addEventListener("click", async () => {
    let s;
    try { s = await api("/api/2fa/setup", { method: "POST", body: {} }); } catch (e) { return toast(e.message, true); }
    const box = modal(`<h2>Zapnout dvoufázové ověření</h2>
      <p><b>1.</b> V mobilu nainstaluj aplikaci (Google Authenticator, Microsoft Authenticator, Aegis, 2FAS…), dej <b>+</b> → <b>Naskenovat QR kód</b>:</p>
      <div class="tfa-qr" style="background:#fff;padding:8px;border-radius:8px;width:fit-content;margin:0 auto">${s.qr}</div>
      <p class="muted" style="font-size:12px">Nejde naskenovat? Zadej klíč ručně: <code style="word-break:break-all">${esc(s.secret)}</code> (typ: podle času)</p>
      <p><b>2.</b> Opiš 6místný kód, který aplikace ukazuje u „Holbox NAS“:</p>
      <label>Kód<input id="tfaCode" inputmode="numeric" autocomplete="one-time-code" maxlength="7" placeholder="123456"></label>
      <p><b>3.</b> Pro potvrzení zadej heslo správce:</p>
      <label>Heslo správce<input id="tfaPw" type="password" autocomplete="current-password"></label>
      <div class="err" id="tfaErr"></div>
      <div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="tfaOk">Ověřit a zapnout</button></div>`, true);
    box.querySelector("[data-x]").onclick = closeModal;
    const svg = box.querySelector(".tfa-qr svg"); if (svg) { svg.style.width = "220px"; svg.style.height = "220px"; svg.style.display = "block"; }
    $("#tfaCode").focus();
    $("#tfaOk").onclick = async () => {
      try { const r = await api("/api/2fa/enable", { method: "POST", body: { code: $("#tfaCode").value, password: $("#tfaPw").value } }); toast("Dvoufázové ověření zapnuto"); tfaCodes(r.recovery); }
      catch (e) { $("#tfaErr").textContent = e.message; }
    };
  });
  $("#tfaOff")?.addEventListener("click", () => tfaPw("Vypnout dvoufázové ověření", "Přihlášení pak bude chráněné jen heslem.", "Vypnout 2FA", "/api/2fa/disable"));
  $("#tfaRec")?.addEventListener("click", () => tfaPw("Nové záchranné kódy", "Vytvoří se 10 nových kódů, staré přestanou platit.", "Vytvořit", "/api/2fa/recovery"));
  $("#tfaForget")?.addEventListener("click", () => confirmBox("Zapomenout důvěryhodná zařízení",
    "Všechna zařízení s volbou „Důvěřovat tomuto zařízení“ (i toto) budou při příštím přihlášení znovu chtít kód z aplikace.", "Zapomenout",
    () => api("/api/2fa/forget", { method: "POST", body: {} })));
}

// HTTPS certifikát: autorita NASu ke stažení + návod na instalaci do zařízení
const TLS_HOWTO = [
  ["Windows (Edge, Chrome)", "Otevři stažený soubor → <b>Nainstalovat certifikát…</b> → <b>Místní počítač</b> → <b>Všechny certifikáty umístit do následujícího úložiště</b> → Procházet → <b>Důvěryhodné kořenové certifikační autority</b> → Dokončit. Pak prohlížeč zavři a otevři znovu."],
  ["macOS (Safari, Chrome)", "Otevři stažený soubor – přidá se do aplikace <b>Klíčenka</b> (Systém). Poklepej na certifikát <b>Holbox NAS … CA</b> → <b>Důvěra</b> → <b>Při použití tohoto certifikátu: Vždy důvěřovat</b> → zavři okno a potvrď heslem."],
  ["iPhone / iPad", "Stáhni certifikát v Safari → <b>Povolit</b>. Pak <b>Nastavení → Profil stažen → Instalovat</b>. Nakonec <b>Nastavení → Obecné → Informace → Nastavení důvěryhodnosti certifikátů</b> a certifikát Holbox NAS zapni."],
  ["Android", "<b>Nastavení → Zabezpečení a soukromí → Další nastavení zabezpečení → Šifrování a pověření → Instalovat certifikát → Certifikát CA</b> → Přesto nainstalovat → vyber stažený soubor. (Názvy položek se liší podle výrobce – hledej v Nastavení „certifikát CA“.)"],
  ["Firefox (všude)", "<b>Nastavení → Soukromí a zabezpečení → Certifikáty → Zobrazit certifikáty → Autority → Importovat…</b> → vyber soubor a zaškrtni <b>Důvěřovat této CA pro identifikaci webových serverů</b>."],
  ["Linux (Chrome, Chromium)", "<b>Nastavení → Ochrana soukromí a zabezpečení → Zabezpečení → Spravovat certifikáty → Autority → Importovat</b> → zaškrtni důvěru pro identifikaci webů."],
];
const TLS_HOWTO_EN = [
  ["Windows (Edge, Chrome)", "Open the downloaded file → <b>Install Certificate…</b> → <b>Local Machine</b> → <b>Place all certificates in the following store</b> → Browse → <b>Trusted Root Certification Authorities</b> → Finish. Then close and reopen the browser."],
  ["macOS (Safari, Chrome)", "Open the downloaded file – it is added to <b>Keychain Access</b> (System). Double-click the <b>Holbox NAS … CA</b> certificate → <b>Trust</b> → <b>When using this certificate: Always Trust</b> → close the window and confirm with your password."],
  ["iPhone / iPad", "Download the certificate in Safari → <b>Allow</b>. Then <b>Settings → Profile Downloaded → Install</b>. Finally <b>Settings → General → About → Certificate Trust Settings</b> and switch the Holbox NAS certificate on."],
  ["Android", "<b>Settings → Security & privacy → More security settings → Encryption & credentials → Install a certificate → CA certificate</b> → Install anyway → pick the downloaded file. (Menu names differ by vendor – search Settings for “CA certificate”.)"],
  ["Firefox (everywhere)", "<b>Settings → Privacy & Security → Certificates → View Certificates → Authorities → Import…</b> → pick the file and tick <b>Trust this CA to identify websites</b>."],
  ["Linux (Chrome, Chromium)", "<b>Settings → Privacy and security → Security → Manage certificates → Authorities → Import</b> → tick trust for identifying websites."],
];
function tlsCard(t) {
  const c = t.cert || {}, names = [...(c.dns || []), ...(c.ips || [])];
  const want = [...t.wanted.dns, ...t.wanted.ips], stale = t.by_ca && want.some(x => !names.includes(x));
  const open = [...t.wanted.ips, ...t.wanted.dns.filter(d => d.includes("."))].map(x => `<code>https://${esc(x)}</code>`).join(", ");
  return `<div class="card block"><div class="card-head"><h2>HTTPS certifikát</h2>
      <span class="badge ${t.by_ca ? "ok" : "warn"}">${t.by_ca ? "od autority NASu" : "vlastnoruční – prohlížeč varuje"}</span></div>
    <p class="muted">Aby prohlížeč nehlásil „Nezabezpečeno“, má NAS vlastní <b>certifikační autoritu</b>. Její certifikát si stáhni a jednou nainstaluj do každého počítače a mobilu, ze kterého NAS spravuješ – pak je spojení důvěryhodné bez varování. Autorita smí podepsat jen adresy v domácí síti, takže ani v nejhorším případě nemůže podvrhnout jiné weby.</p>
    <dl class="kv"><dt>Adresy v certifikátu</dt><dd data-noi18n>${esc(names.join(", ") || "–")}</dd>
      <dt>Platný do</dt><dd>${c.expires ? dt(c.expires) : "–"}${t.by_ca ? ` <span class="muted">(obnovuje se sám)</span>` : ""}</dd>
      <dt>Autorita</dt><dd data-noi18n>${esc(t.ca.subject.replace(/^CN=/, "").replace(/,O=.*$/, ""))}</dd>
      <dt>Otisk autority (SHA-256)</dt><dd><code style="word-break:break-all;font-size:12px">${esc(t.ca.sha256)}</code></dd></dl>
    ${stale ? `<p class="muted">Název nebo adresa NASu se změnily – nový certifikát se vydá do hodiny sám, nebo hned tlačítkem Vydat znovu.</p>` : ""}
    <div class="row" style="margin:12px 0"><a class="btn primary" href="/api/tls/ca.crt" download>1. Stáhnout certifikát autority</a>
      ${t.by_ca ? `<button class="btn" id="tlsReissue">Vydat znovu</button>` : `<button class="btn" id="tlsSwitch">3. Přepnout NAS na nový certifikát</button>`}</div>
    <details><summary><b>2. Jak certifikát nainstalovat</b></summary><div data-noi18n>
      ${(LANG === "en" ? TLS_HOWTO_EN : TLS_HOWTO).map(([h, x]) => `<h3 style="margin:12px 0 4px">${esc(h)}</h3><p style="margin:0">${x}</p>`).join("")}
      <p class="muted">${LANG === "en" ? "Check that the fingerprint shown when installing matches the one above. Then open the NAS at" : "Při instalaci si můžeš ověřit, že otisk souhlasí s otiskem výše. NAS pak otevírej přes"} ${open}.</p></div></details></div>`;
}

