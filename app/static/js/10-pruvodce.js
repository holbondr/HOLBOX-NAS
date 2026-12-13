// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Ondrej Holba
"use strict";
// Holbox NAS – web: průvodce prvním spuštěním + start aplikace (boot). Soubory js/01–10 se načítají v pořadí (index.html), sdílejí globální rozsah.
// ------------------------------------------------------------ průvodce prvním spuštěním
// Čerstvá instalace: jazyk → účet správce (bez přihlášení, jen z domácí sítě) → po přihlášení
// název NASu (nebo obnova ze zálohy) → pool → první sdílená složka → shrnutí. Krok se pamatuje v prohlížeči.
const WIZ_STEPS = ["Jazyk", "Účet správce", "Název NASu", "Úložiště", "Sdílená složka", "Hotovo"];
let WIZ = null;
function showSetup(me) {
  clearInterval(timer);
  $("#login").classList.add("hidden"); $("#app").classList.add("hidden");
  $("#setup").classList.remove("hidden");
  let st = 0;
  try { st = +sessionStorage.getItem("archa-wiz") || 0; } catch { }
  st = me.setup === "account" ? Math.min(st, 1) : Math.max(st, 2);
  WIZ = { me, step: st, share: null };
  wizDraw();
}
function wizGo(i) {
  WIZ.step = i;
  try { sessionStorage.setItem("archa-wiz", i); } catch { }
  wizDraw();
}
async function wizFinish() {
  await api("/api/setup/done", { method: "POST", body: {} });      // chybu ukáže wizBusy / potvrzovací okno a tlačítko znovu odemkne
  try { sessionStorage.removeItem("archa-wiz"); } catch { }
  WIZ = null;
  $("#setup").classList.add("hidden");
  location.hash = "overview";
  boot();
}
function wizFrame(body, actions) {
  const s = WIZ.step;
  $("#setupBox").innerHTML = `
    <div class="brand big"><img class="logo" src="/static/logo.svg" alt="">${BRAND_WORD}</div>
    <ol class="wiz-steps">${WIZ_STEPS.map((t, i) => `<li class="${i < s ? "done" : i === s ? "cur" : ""}"><span class="n">${i < s ? "✓" : i + 1}</span><span class="t">${t}</span></li>`).join("")}</ol>
    <div class="wiz-body">${body}</div>
    <div class="err" id="wErr"></div>
    <div class="wiz-actions">${s >= 2 && s < 5 ? `<button class="btn ghost sm" id="wSkip">Přeskočit průvodce</button>` : ""}<span class="spacer"></span>${actions}</div>`;
  $("#wSkip")?.addEventListener("click", () => confirmBox("Přeskočit průvodce", "Zbytek nastavení uděláš kdykoli ve správě (Úložiště, Sdílené složky, Nastavení).", "Přeskočit", wizFinish));
  // kurzor do prvního prázdného pole (u účtu správce je jméno předvyplněné → rovnou heslo)
  const ins = $$("#setupBox .wiz-body input:not([type=checkbox]):not([type=radio]):not([type=file])");
  const f = ins.find(i => !i.value) || ins[0]; if (f) f.focus();
  // Enter = další pole, v posledním poli hlavní tlačítko kroku
  ins.forEach((i, k) => i.addEventListener("keydown", e => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    if (ins[k + 1]) ins[k + 1].focus(); else $("#wNext")?.click();
  }));
}
const wErr = e => { $("#wErr").textContent = e.message || e; };
async function wizBusy(btn, fn) {
  btn.disabled = true; $("#wErr").textContent = "";
  try { await fn(); } catch (e) { wErr(e); btn.disabled = false; }
}
async function wizDraw() {
  if (WIZ) await WIZ_PAGES[WIZ.step]();
}
const WIZ_PAGES = [
  // 0 – jazyk
  async () => {
    wizFrame(`<h1>Vítej v Holbox NAS</h1><p class="muted">Projdeme spolu základní nastavení – zabere to pár minut. Nejdřív jazyk:</p>
      <div class="wiz-langs" data-noi18n><button class="wiz-lang ${LANG === "cs" ? "sel" : ""}" data-l="cs"><b>Čeština</b><span>CZ</span></button>
        <button class="wiz-lang ${LANG === "en" ? "sel" : ""}" data-l="en"><b>English</b><span>EN</span></button></div>`, "");
    $$(".wiz-lang").forEach(b => b.onclick = () => {
      try { sessionStorage.setItem("archa-wiz", 1); } catch { }
      if (b.dataset.l === LANG) wizGo(1); else setLang(b.dataset.l);
    });
  },
  // 1 – účet správce
  async () => {
    wizFrame(`<h1>Založ účet správce</h1><p class="muted">Tady si zakládáš nový účet do správy NASu – jméno a heslo si zvol sám. Tímto jménem a heslem se pak budeš přihlašovat.</p>
      <p class="muted">Není to heslo zadané při instalaci – to patří systému a používá se jen u monitoru s klávesnicí. Nové heslo musí mít aspoň 8 znaků. Dobře si ho zapamatuj – bez něj se do správy nedostaneš.</p>
      <div class="form-grid"><label class="full">Jméno správce<input id="wUser" value="admin" autocomplete="username"></label>
      <label>Heslo (aspoň 8 znaků)<input type="password" id="wPw1" autocomplete="new-password"></label>
      <label>Heslo znovu<input type="password" id="wPw2" autocomplete="new-password"></label></div>`,
      `<button class="btn" id="wBack">Zpět</button><button class="btn primary" id="wNext">Vytvořit účet</button>`);
    $("#wBack").onclick = () => wizGo(0);
    $("#wNext").onclick = e => wizBusy(e.target, async () => {
      if ($("#wPw1").value.length < 8) throw new Error("Heslo musí mít aspoň 8 znaků");
      if ($("#wPw1").value !== $("#wPw2").value) throw new Error("Hesla se neshodují");
      await api("/api/setup/account", { method: "POST", body: { user: $("#wUser").value.trim(), password: $("#wPw1").value, lang: LANG } });
      WIZ.me.user = $("#wUser").value.trim(); WIZ.me.setup = "wizard";
      wizGo(2);
    });
  },
  // 2 – název NASu / obnova ze zálohy
  async () => {
    wizFrame(`<h1>Název NASu</h1><p class="muted">Pod tímto názvem uvidíš NAS v síti, třeba ve Windows v Průzkumníku → Síť.</p>
      <label style="max-width:320px">Název<input id="wHost" value="${esc(WIZ.me.host || "holbox")}" maxlength="63"></label>
      <p class="muted">Jen písmena bez diakritiky, čísla a pomlčka.</p>
      <label style="max-width:320px">Časové pásmo<span id="wTzBox"><select id="wTz" disabled><option>…</option></select></span></label>
      <p class="muted">Předvyplněno podle tvého prohlížeče – zkontroluj ho. Podle něj běží snapshoty a noční údržba.</p>
      <div class="wiz-alt"><b>Přeinstalováváš NAS?</b> <span class="muted">Holbox si nastavení ukládá i na pooly – stačí v dalším kroku pool importovat a průvodce ti zálohu z něj nabídne. Máš-li zálohu jako soubor (.tar.gz ze stránky Nastavení), můžeš ji obnovit i tady.</span>
        <div><input type="file" id="wFile" accept=".gz,.tgz,application/gzip" hidden><button class="btn sm" id="wRestore">Obnovit nastavení ze zálohy…</button></div></div>`,
      `<button class="btn primary" id="wNext">Pokračovat</button>`);
    api("/api/timezone").then(z => {
      if ($("#wTzBox")) $("#wTzBox").innerHTML = tzSelect("wTz", z.zones, z.zones.includes(BROWSER_TZ) ? BROWSER_TZ : z.tz);
    }).catch(() => { if ($("#wTzBox")) $("#wTzBox").innerHTML = ""; });
    $("#wRestore").onclick = () => $("#wFile").click();
    $("#wFile").onchange = e => { if (e.target.files[0]) restoreDialog(e.target.files[0]); e.target.value = ""; };
    $("#wNext").onclick = e => wizBusy(e.target, async () => {
      const r = await api("/api/setup/hostname", { method: "POST", body: { hostname: $("#wHost").value.trim() } });
      if ($("#wTz") && !$("#wTz").disabled) await api("/api/timezone", { method: "POST", body: { tz: $("#wTz").value } });
      WIZ.me.host = r.hostname; HOST = r.hostname;
      wizGo(3);
    });
  },
  // 3 – úložiště
  async () => {
    wizFrame(`<h1>Úložiště</h1><div class="empty">Zjišťuji disky…</div>`, "");
    await loadLabels();
    let s, imp = [], cfg = null;
    try { [s, imp, cfg] = await Promise.all([api("/api/storage"), api("/api/pool/importable").catch(unlessStale([])), api("/api/cfgpool").catch(() => null)]); } catch (e) { if (e.stale) return; return wErr(e); }
    if (!WIZ || WIZ.step !== 3) return;
    const cand = cfg ? cfgCandidates(cfg) : [];
    const inImp = d => (imp || []).some(p => (p.devices || []).includes(d.path));      // disky odpojených poolů nejsou „stará data“
    const free = s.disks.filter(d => d.free), dirty = s.disks.filter(d => !d.free && !d.pool && !d.system && !inImp(d));
    const impOk = imp.filter(p => p.ok);
    wizFrame(`<h1>Úložiště</h1><p class="muted">Data se ukládají do poolu – skupiny disků, které se navzájem jistí (podobně jako RAID). Když jeden disk odejde, data zůstanou.</p>
      ${s.pools.length ? `<h3 class="wiz-h">Pooly v NASu</h3>${s.pools.map(p => `<div class="wiz-item ok">✓ <b data-noi18n>${esc(p.label || PL(p.name))}</b> <span class="muted" data-noi18n>${bytes(p.usable || p.size)}</span> ${layoutBadge(p)}</div>`).join("")}` : ""}
      ${cand.length ? `<div class="wiz-alt"><b>Na poolu je záloha nastavení</b>
        <span class="muted">Holbox si na každý pool ukládá své nastavení. Obnovou vrátíš sdílené složky, uživatele a jejich hesla, plány snapshotů, zálohy, upozornění i účet správce – vybereš, co obnovit. Otevře ji heslo správce z doby zálohy. Data na poolu zůstanou, ať se rozhodneš jakkoli. Chceš-li začít s čistým nastavením, zvol Nepoužít.</span>
        ${cand.map((x, i) => `<div class="wiz-item"><b data-noi18n>${esc(PL(x.pool))}</b> <span class="muted" data-noi18n>·</span> ${cfgWho(x)}
          <div class="row" style="margin-top:6px"><button class="btn sm primary" data-wcfg="${i}">Obnovit nastavení…</button><button class="btn sm" data-wcfg-no="${i}">Nepoužít</button></div></div>`).join("")}</div>` : ""}
      ${impOk.length ? `<h3 class="wiz-h">Nalezené pooly z dřívějška</h3><p class="muted">Na discích jsou pooly s daty – např. z předchozí instalace. Import je připojí, nic se nemaže.</p>
        ${impOk.map(p => `<div class="wiz-item"><b data-noi18n>${esc(p.name)}</b> <span class="muted" data-noi18n>${p.devices.length} ×</span></div>`).join("")}
        <button class="btn primary" id="wImp">Importovat pool…</button>` : ""}
      <h3 class="wiz-h">Volné disky</h3>
      ${free.length ? `${free.map(d => `<div class="wiz-item" data-noi18n>💽 <b>${bytes(d.size)}</b> <span class="muted">${esc(d.model || "")} · ${esc(d.serial || d.path.replace("/dev/", ""))}${d.usb ? " · USB" : ""}</span></div>`).join("")}
        <button class="btn ${impOk.length ? "" : "primary"}" id="wPool">Vytvořit nový pool…</button>
        <p class="muted">Průvodce poolem ti podle počtu disků doporučí rozložení. Všechna data na vybraných discích se smažou.</p>`
        : `<p class="muted">Žádný volný disk.${s.pools.length ? "" : " Připoj disky pro data a klikni Znovu zkontrolovat."}</p>`}
      ${vmwareNotice(s.disks)}
      ${dirty.length ? `<div class="notice">Některé disky obsahují stará data nebo oddíly, proto je nenabízím. Pokud je chceš použít, vymaž je po dokončení průvodce na stránce Úložiště a disky.</div>` : ""}`,
      `<button class="btn" id="wBack">Zpět</button><button class="btn" id="wRe">Znovu zkontrolovat</button><button class="btn ${s.pools.length ? "primary" : ""}" id="wNext">${s.pools.length ? "Pokračovat" : "Pokračovat bez poolu"}</button>`);
    $("#wBack").onclick = () => wizGo(2);
    $("#wRe").onclick = () => wizDraw();
    $("#wNext").onclick = () => wizGo(4);
    $("#wPool")?.addEventListener("click", () => poolDialog(free));
    $("#wImp")?.addEventListener("click", () => importDialog());
    $$("[data-wcfg]").forEach(b => b.onclick = () => poolRestore(cand[b.dataset.wcfg]));
    $$("[data-wcfg-no]").forEach(b => b.onclick = e => wizBusy(e.target, async () => { await cfgAccept(cand[b.dataset.wcfgNo].pool); wizDraw(); }));
  },
  // 4 – první sdílená složka
  async () => {
    wizFrame(`<h1>Sdílená složka</h1><div class="empty">Načítám…</div>`, "");
    let st, sh, us;
    try { [st, sh, us] = await Promise.all([api("/api/storage"), api("/api/shares"), api("/api/users")]); } catch (e) { return wErr(e); }
    if (!WIZ || WIZ.step !== 4) return;
    if (!st.pools.length) {
      wizFrame(`<h1>Sdílená složka</h1><p class="muted">Bez poolu zatím nejde vytvořit sdílenou složku. Přidáš ji později na stránce Sdílené složky.</p>`,
        `<button class="btn" id="wBack">Zpět</button><button class="btn primary" id="wNext">Pokračovat</button>`);
      $("#wBack").onclick = () => wizGo(3); $("#wNext").onclick = () => wizGo(5);
      return;
    }
    const names = us.users.map(u => u.name).filter(n => n !== sh.smb_user);
    wizFrame(`<h1>Sdílená složka</h1><p class="muted">Složka, kterou uvidíš v počítači i v telefonu jako síťový disk.</p>
      ${sh.shares.length ? `<div class="notice info">Sdílení už existuje: <b data-noi18n>${sh.shares.map(x => esc(x.name)).join(", ")}</b>. Další můžeš přidat, nebo pokračuj dál.</div>` : ""}
      <div class="form-grid">
        <label>Název složky<input id="wShare" value="${sh.shares.some(x => x.name === "Data") ? "" : "Data"}" placeholder="např. Rodina"></label>
        ${st.pools.length > 1 ? `<label>Pool<select id="wPoolSel">${st.pools.map(p => `<option value="${esc(p.name)}">${esc(p.label || PL(p.name))}</option>`).join("")}</select></label>` : `<span></span>`}
        <label>Uživatel pro připojení<input id="wSu" value="${esc(names[0] || "")}" placeholder="např. petr" autocomplete="off"></label><span></span>
        <label>Heslo uživatele (aspoň 6 znaků)<input type="password" id="wSp1" autocomplete="new-password"></label>
        <label>Heslo znovu<input type="password" id="wSp2" autocomplete="new-password"></label>
        <label class="check full"><input type="checkbox" id="wSnap" checked> <span class="ck"><span>Automatické snapshoty</span><small class="hint">Každou hodinu (24 posledních) a denně (30 dní). Chrání před smazáním souborů i před ransomwarem.</small></span></label>
      </div>
      <p class="muted">Jméno malými písmeny bez diakritiky. Další uživatele a oprávnění nastavíš později na stránce Uživatelé.${names.length ? " U existujícího uživatele heslo vyplň, jen když ho chceš změnit." : ""}</p>`,
      `<button class="btn" id="wBack">Zpět</button>${sh.shares.length ? `<button class="btn" id="wNext2">Bez nové složky</button>` : ""}<button class="btn primary" id="wNext">Vytvořit sdílení</button>`);
    $("#wBack").onclick = () => wizGo(3);
    $("#wNext2")?.addEventListener("click", () => wizGo(5));
    $("#wNext").onclick = e => wizBusy(e.target, async () => {
      const name = $("#wShare").value.trim(), pool = $("#wPoolSel") ? $("#wPoolSel").value : st.pools[0].name;
      const user = $("#wSu").value.trim().toLowerCase(), pw = $("#wSp1").value, exists = names.includes(user);
      if (!name) throw new Error("Vyplň název složky");
      if (["homes", "global", "printers"].includes(name.toLowerCase())) throw new Error("Tento název je vyhrazený – zvol jiný");
      if (!user) throw new Error("Vyplň jméno uživatele");
      if (pw !== $("#wSp2").value) throw new Error("Hesla se neshodují");
      if (!exists && !pw) throw new Error("Vyplň heslo uživatele");
      const ds = pool + "/" + name;
      const all = await api("/api/datasets");
      if (!all.some(d => d.name === ds)) await api("/api/datasets", { method: "POST", body: { parent: pool, name } });
      if (!exists) { await api("/api/users", { method: "POST", body: { name: user, password: pw } }); names.push(user); }   // opakování po chybě: už existuje
      else if (pw) await api("/api/users", { method: "POST", body: { name: user, password: pw, edit: true } });
      const ip = location.hostname, net = /^\d+\.\d+\.\d+\.\d+$/.test(ip) ? ip.replace(/\.\d+$/, ".0/24") : undefined;
      await api("/api/shares", { method: "POST", body: { name, dataset: ds, comment: "", smb: true, nfs: false, readonly: false, guest: false, trash: true, nfs_clients: net, access: { mode: "all", users: {} } } });
      if ($("#wSnap").checked) await api("/api/snapshots/policy", { method: "POST", body: { dataset: ds, hourly: 24, daily: 30 } });
      WIZ.share = { name, user };
      wizGo(5);
    });
  },
  // 5 – hotovo
  async () => {
    let net = {}, sh = { shares: [] };
    try { [net, sh] = await Promise.all([api("/api/net"), api("/api/shares")]); } catch { }
    if (!WIZ || WIZ.step !== 5) return;
    const ip = (net.address || location.hostname).split("/")[0];
    const smb = sh.shares.filter(x => x.smb);
    wizFrame(`<h1>Hotovo 🎉</h1><p class="muted">NAS je připravený. Takhle se k němu dostaneš:</p>
      <dl class="kv"><dt>Správa NASu</dt><dd><code data-noi18n>https://${esc(ip)}/</code></dd>
        ${smb.length ? `<dt>Windows</dt><dd data-noi18n>${smb.map(x => `<div><code>\\\\${esc(ip)}\\${esc(x.name)}</code></div>`).join("")}</dd>
        <dt>Mac / Linux / telefon</dt><dd data-noi18n>${smb.map(x => `<div><code>smb://${esc(ip)}/${esc(x.name)}</code></div>`).join("")}</dd>` : ""}
        ${WIZ.share ? `<dt>Uživatel</dt><dd><b data-noi18n>${esc(WIZ.share.user)}</b></dd>` : ""}</dl>
      <h3 class="wiz-h">Doporučujeme ještě</h3>
      <ul class="wiz-todo">
        ${net.mode === "dhcp" ? `<li><b>Pevná adresa:</b> NAS teď dostává adresu od routeru a ta se může změnit. Nastav pevnou IP v Nastavení → Síť, nebo si adresu zarezervuj v routeru.</li>` : ""}
        <li><b>Záloha dat:</b> RAID ani snapshoty nenahradí zálohu. Nastav zálohu na USB disk nebo jiný NAS na stránce Zálohování.</li>
        <li><b>Záloha nastavení:</b> stáhni si ji v Nastavení – po přeinstalaci vrátí vše jedním souborem.</li>
      </ul>`,
      `<button class="btn" id="wBack">Zpět</button><button class="btn primary" id="wNext">Dokončit a přejít do správy</button>`);
    $("#wBack").onclick = () => wizGo(4);
    $("#wNext").onclick = e => wizBusy(e.target, wizFinish);
  },
];

boot();
