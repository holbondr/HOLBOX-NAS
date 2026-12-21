// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Ondrej Holba
"use strict";
// Holbox NAS – web: SMART, restart / vypnutí, upozornění (Telegram, e-mail), Aplikace (Home Assistant). Soubory js/01–10 se načítají v pořadí (index.html), sdílejí globální rozsah.
// ------------------------------------------------------------ SMART
let SMART = {};
const smartBadge = m => !m ? `<span class="muted">…</span>`
  : m.supported === false ? `<span class="badge" title="Disk SMART nepodporuje (např. virtuální disk)">–</span>`
  : m.supported === null ? `<span class="badge" title="Disk spí – údaje se načtou, až se probudí">spí</span>`
  : `<span class="badge ${m.verdict === "bad" ? "bad" : m.verdict === "warn" ? "warn" : "ok"} smart-b" title="${esc((m.reasons || []).join(", ") || "v pořádku")}">${m.testing != null ? `test ${m.testing} %` : m.verdict === "bad" ? "CHYBA" : m.verdict === "warn" ? "POZOR" : "OK"}</span>${m.temp != null ? ` <span class="${tempCls(m.temp, m.type)}" data-noi18n>${m.temp} °C</span>` : ""}${wearLine(m)}`;
// teplota jako v panelu Node-RED: do 50 °C normální, 50–59 oranžová, 60+ červená (NVMe snese víc: 60 / 70)
const tempCls = (t, type) => t >= (type === "nvme" ? 70 : 60) ? "t-hot" : t >= (type === "nvme" ? 60 : 50) ? "t-warm" : "muted";
const lifeBar = (pct, cls) => `<div class="bar ${cls || "ok"}" style="margin-top:4px;max-width:260px"><span style="width:${Math.min(100, pct)}%"></span></div>`;
async function loadSmart(fresh) {
  try { SMART = await api("/api/disks/smart" + (fresh ? "?fresh=1" : "")); } catch { return; }
  $$("[data-smart]").forEach(td => td.innerHTML = smartBadge(SMART[td.dataset.smart]));
  $$("[data-btemp]").forEach(el => el.innerHTML = bayTemp(SMART[el.dataset.btemp]));
  $$("[data-bwear]").forEach(el => el.innerHTML = bayWear(SMART[el.dataset.bwear]));
  $$("[data-bsmart]").forEach(el => el.className = "bay-smart " + smartCls(SMART[el.dataset.bsmart]));
  if (page === "storage") alignBays();
}
// Najdi disk: do kdy bliká (jen pro text tlačítka; blikání samo skončí po minutě)
const LOCATE = {};
const locOn = path => (LOCATE[path] || 0) > Date.now();
async function smartDialog(path, d) {
  const box = modal(`<h2>SMART – <span data-noi18n>${esc(path)}</span></h2><div class="empty">Načítám…</div>`, true);
  const mid = box.dataset.mid;
  await loadSmart(true);
  const m = SMART[path] || {};
  const row = (k, v) => v == null || v === "" ? "" : `<dt>${k}</dt><dd>${v}</dd>`;
  const hoursTxt = h => h == null ? "" : fmtHours(h);
  if (box.dataset.mid !== mid) return;              // mezitím otevřen jiný dialog
  box.innerHTML = `<h2>SMART – <span data-noi18n>${esc(path)}</span></h2>
    <p class="muted" data-noi18n>${esc((d && d.model) || m.model || "")} · ${esc((d && d.serial) || "")}</p>
    ${m.supported === undefined ? `<div class="notice info">Údaje SMART teď nejsou k dispozici – zkus to za chvíli znovu.</div>`
      : m.supported === false ? `<div class="notice info">Tento disk SMART nepodporuje (např. virtuální disk nebo některé USB převodníky).</div>`
      : m.supported === null ? `<div class="notice info">Disk spí – údaje se načtou, až se probudí.</div>` : `
    <div class="notice ${m.verdict === "bad" ? "bad" : m.verdict === "warn" ? "" : "info"}">${m.verdict === "bad" ? "<b>Disk vykazuje vážné chyby – zálohuj data a připrav si náhradu.</b>" : m.verdict === "warn" ? "<b>Na disk dávej pozor.</b>" : "Disk je podle SMART v pořádku."}
      ${(m.reasons || []).length ? `<div style="margin-top:6px">${m.reasons.map(esc).join("<br>")}</div>` : ""}</div>
    <dl class="kv">
      ${row("Typ", m.type === "nvme" ? "NVMe SSD" : m.rotational ? "pevný disk (HDD)" : "SSD")}
      ${row("Celkový stav (disk sám)", m.passed === false ? `<span class="badge bad">SELHÁVÁ</span>` : m.passed ? `<span class="badge ok">PASSED</span>` : "–")}
      ${row("Teplota", m.temp != null ? `<span class="${tempCls(m.temp, m.type)}">${m.temp} °C</span>` : null)}
      ${row("V provozu", hoursTxt(m.hours))}
      ${m.rotational && m.life != null ? row("Třída disku", `<span data-noi18n>${esc(m.class)}</span>`) + row("Provoz vůči životnosti", `${m.life} % z ${m.life_hours.toLocaleString(LANG === "en" ? "en-US" : "cs-CZ")} h${lifeBar(m.life, m.verdict === "bad" ? "bad" : m.life >= 90 ? "bad" : m.life >= 75 ? "warn" : "")}<div class="muted" style="font-size:12px">Orientační odhad podle třídy disku – výrobci životnost v hodinách neuvádějí.</div>`) : ""}
      ${row("Přemapované sektory", m.reallocated)}${row("Čekající (nečitelné) sektory", m.pending)}${row("Neopravitelné sektory", m.uncorrectable)}
      ${row("Chyby přenosu (kabel)", m.crc)}${row("Chyby média (NVMe)", m.media_errors)}${row("Opotřebení SSD", m.wear != null ? `${m.wear} %${lifeBar(m.wear, m.wear >= 90 ? "bad" : m.wear >= 75 ? "warn" : "")}` : null)}
      ${row("Poslední test", m.last_test ? `${esc(m.last_test.type)} – ${m.last_test.ok ? `<span class="badge ok">OK</span>` : `<span class="badge bad">${esc(m.last_test.result)}</span>`}${m.last_test.hours != null && m.hours != null ? ` <span class="muted">(před ${Math.max(0, m.hours - m.last_test.hours)} h provozu)</span>` : ""}` : "zatím žádný")}
      ${row("Právě běží test", m.testing != null ? m.testing + " %" : null)}
    </dl>
    <p class="muted" style="font-size:12.5px">Testy běží automaticky: krátký každou středu ve 2:00, dlouhý první sobotu v měsíci ve 3:00. Problémy se objeví ve zvonečku. Test běží na pozadí a NAS se dá normálně používat.</p>`}
    <div class="err" id="smErr"></div>
    <div class="modal-actions"><button class="btn" data-x>Zavřít</button>
      <button class="btn" id="smLoc" title="${tr("Disk se minutu bude po vteřinách číst – jeho kontrolka ve skříni začne pravidelně blikat. Data se nemění.", "The disk is read in one-second bursts for a minute – its light in the case starts blinking regularly. No data is changed.")}">${locOn(path) ? tr("Zastavit blikání", "Stop blinking") : tr("Najdi disk", "Find disk")}</button>
      ${d && d.pool && typeof replaceDialog === "function" ? `<button class="btn" id="smRep" title="Nahradit disk novým (např. vadný nebo za větší)">Vyměnit disk…</button>` : ""}
      ${m.supported ? `<button class="btn" data-t="short" ${m.testing != null ? "disabled" : ""}>Krátký test (~2 min)</button><button class="btn" data-t="long" ${m.testing != null ? "disabled" : ""}>Dlouhý test (hodiny)</button>` : ""}</div>`;
  box.querySelector("[data-x]").onclick = closeModal;
  $("#smLoc").onclick = async () => {
    const on = !locOn(path);
    try { const r = await api("/api/disk/locate", { method: "POST", body: { dev: path, on } });
      if (on) { LOCATE[path] = Date.now() + r.secs * 1000; toast(tr("Kontrolka disku teď minutu pravidelně bliká (1 s svítí, 1 s ne)", "The disk light now blinks regularly for a minute (1 s on, 1 s off)")); }
      else { delete LOCATE[path]; toast(tr("Blikání zastaveno", "Blinking stopped")); }
      $("#smLoc").textContent = locOn(path) ? tr("Zastavit blikání", "Stop blinking") : tr("Najdi disk", "Find disk"); }
    catch (e) { $("#smErr").textContent = e.message; }
  };
  if ($("#smRep")) $("#smRep").onclick = () => { closeModal(); replaceDialog(d.pool, path, d.pos, [d.pos, d.serial].filter(Boolean).join(" · ")); };
  $$("[data-t]", box).forEach(b => b.onclick = async () => {
    try { await api("/api/disks/smart/test", { method: "POST", body: { dev: path, type: b.dataset.t } }); toast("Test spuštěn – výsledek uvidíš v tabulce disků a případné problémy ve zvonečku"); closeModal(); loadSmart(true); }
    catch (e) { $("#smErr").textContent = e.message; }
  });
}

// ------------------------------------------------------------ restart / vypnutí
// Restart je zablokovaný, když nové jádro nemá modul ZFS (po startu by se nepřipojily pooly) nebo běží aktualizace.
async function powerDialog() {
  const box = modal(`<h2>Restart / vypnutí NASu</h2><div class="empty">Kontroluji stav…</div>`);
  const mid = box.dataset.mid;
  let p;
  try { p = await api("/api/power"); } catch (e) { if (box.dataset.mid !== mid) return; box.innerHTML = `<h2>Restart / vypnutí NASu</h2><div class="err">${esc(e.message)}</div><div class="modal-actions"><button class="btn" data-x>Zavřít</button></div>`; box.querySelector("[data-x]").onclick = closeModal; return; }
  const stop = p.blocked || p.busy;
  if (box.dataset.mid !== mid) return;              // mezitím otevřen jiný dialog
  box.innerHTML = `<h2>Restart / vypnutí NASu</h2>
    ${p.blocked ? `<div class="notice bad"><b>Restart teď není bezpečný.</b> Žádné jádro nemá sestavený modul ZFS – po startu by se nepřipojily pooly a sdílené složky by nefungovaly.
      ${p.rebuilding ? `<div style="margin-top:8px"><b>Modul se právě sestavuje…</b> (obvykle 2–5 minut)</div>` : `<div style="margin-top:8px"><button class="btn sm primary" id="pwRebuild">Zkusit znovu sestavit modul ZFS</button></div>`}</div>`
      : p.kernel && p.kernel.pinned ? `<div class="notice info">Nové jádro zatím nemá modul ZFS – NAS nastartuje <b>funkční jádro</b>, pooly i data budou fungovat.</div>`
      : p.kernel && p.kernel.next_kernel ? `<div class="notice info">Je připravené nové jádro i s modulem ZFS – restart ho vyzkouší. Kdyby nenaběhlo, NAS se sám vrátí k současnému jádru.</div>` : ""}
    ${p.busy ? `<div class="notice">${esc(p.busy)}</div>` : ""}
    ${(p.suspended || []).length ? `<div class="notice bad"><b>Pozastavený pool: <span data-noi18n>${esc(p.suspended.join(", "))}</span>.</b> Disk se odpojil a ZFS čeká na jeho návrat. Běžný restart může na odpojení poolu zamrznout –
      použij <b>Vynucený restart</b> (NAS se restartuje okamžitě; data, která se nestihla zapsat před výpadkem disku, jsou stejně ztracená).
      <div style="margin-top:8px"><button class="btn sm danger" id="pwForce" ${p.blocked || p.busy ? "disabled" : ""}>Vynucený restart</button></div></div>` : ""}
    ${p.warnings.map(w => `<div class="notice">${esc(w)}</div>`).join("")}
    ${!stop ? `<p class="muted">Během restartu (asi 1–2 minuty) nebudou dostupné sdílené složky ani web. Po vypnutí NAS zapneš tlačítkem na skříni – vzdáleně to nejde.</p>` : ""}
    <div class="err" id="pwErr"></div>
    <div class="modal-actions"><button class="btn" data-x>Zavřít</button>
      <button class="btn danger" id="pwOff" ${stop ? "disabled" : ""}>Vypnout</button>
      <button class="btn primary" id="pwReboot" ${stop ? "disabled" : ""}>Restartovat</button></div>`;
  box.querySelector("[data-x]").onclick = closeModal;
  $("#pwRebuild")?.addEventListener("click", async () => {
    try { await api("/api/kernel/rebuild", { method: "POST", body: {} }); toast("Sestavuji modul ZFS – výsledek uvidíš ve zvonečku a v Aktualizace"); powerDialog(); }
    catch (e) { $("#pwErr").textContent = e.message; }
  });
  const go = async act => {
    try { await api("/api/power", { method: "POST", body: { action: act } }); }
    catch (e) { return $("#pwErr").textContent = e.message; }
    closeModal(); powerWait(act);
  };
  $("#pwReboot").onclick = () => go("reboot");
  $("#pwForce")?.addEventListener("click", () => confirmBox("Vynucený restart", "NAS se restartuje <b>okamžitě</b>, bez řádného vypnutí služeb. Použij ho, jen když je pool pozastavený a běžný restart nejde.", "Vynucený restart",
    async v => { await api("/api/power", { method: "POST", body: { action: "force_reboot", confirm: v } }); setTimeout(() => { closeModal(); powerWait("reboot"); }, 0); }, "restart"));
  // potvrzení nahradí okno – chybu ukáže samo potvrzovací okno (#pwErr už neexistuje)
  $("#pwOff").onclick = () => confirmBox("Vypnout NAS", `NAS se vypne. <b>Zapneš ho jen tlačítkem na skříni</b> – vzdáleně to nejde.`, "Vypnout",
    async () => { await api("/api/power", { method: "POST", body: { action: "poweroff" } }); setTimeout(() => { closeModal(); powerWait("poweroff"); }, 0); });
}
// Secure Boot: klíč, kterým je podepsaný modul ZFS, musí jednou potvrdit člověk u NASu (MokManager při startu)
function mokDialog() {
  const pending = MOK === "pending";
  const box = modal(`<h2>Secure Boot a modul ZFS</h2>
    <p>Na NASu je zapnutý Secure Boot. Modul ZFS je podepsaný vlastním klíčem tohoto NASu, ale UEFI ho zatím nezná – proto se modul nenačte a pooly nejsou dostupné.</p>
    <p>Klíč stačí <b>jednou potvrdit při startu</b> (potřebuješ k NASu monitor a klávesnici):</p>
    <ol class="mok-steps">
      <li>${pending ? "Zápis klíče je připravený – klikni na <b>Restartovat</b>." : "Klikni na <b>Připravit klíč a restartovat</b>."}</li>
      <li>Po restartu se objeví modrá obrazovka <b>Perform MOK management</b> – do 10 sekund stiskni libovolnou klávesu.</li>
      <li>Zvol <b>Enroll MOK</b> → <b>Continue</b> → <b>Yes</b>.</li>
      <li>Zadej heslo <b data-noi18n>${esc((pending && MOK_PW) || "holbox")}</b> a zvol <b>Reboot</b>.</li>
    </ol>
    <p class="muted">Když modrou obrazovku propásneš, NAS naběhne bez ZFS – stačí tady kliknout znovu. Jiná možnost: vypnout Secure Boot v UEFI/BIOSu.</p>
    <div class="err" id="mokErr"></div>
    <div class="modal-actions"><button class="btn" data-x>Zavřít</button><button class="btn primary" id="mokGo">${pending ? "Restartovat" : "Připravit klíč a restartovat"}</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  const btn = box.querySelector("#mokGo");
  btn.onclick = async () => {
    btn.disabled = true;
    try {
      if (!pending) { const r = await api("/api/mok", { method: "POST", body: {} }); MOK = r.state; }
      await api("/api/power", { method: "POST", body: { action: "reboot" } });
    } catch (e) { $("#mokErr").textContent = e.message; btn.disabled = false; return; }
    closeModal(); powerWait("reboot");
  };
}
document.addEventListener("click", e => {
  const a = e.target.closest && e.target.closest('a[href="#mok"]');
  if (a) { e.preventDefault(); mokDialog(); }
});
function powerWait(act) {
  clearInterval(timer); clearInterval(actTimer);
  let o = $("#powerOv");
  if (!o) { o = document.createElement("div"); o.id = "powerOv"; o.className = "setup"; document.body.append(o); }
  o.innerHTML = `<div class="setup-box" style="text-align:center"><div class="brand big" style="justify-content:center"><img class="logo" src="/static/logo.svg" alt="">${BRAND_WORD}</div>
    <h1>${act === "reboot" ? "NAS se restartuje…" : act === "test" ? "Zkouška zapnutí…" : "NAS se vypíná…"}</h1>
    <p class="muted">${act === "reboot" ? "Stránka se sama načte, až bude NAS zase připravený (obvykle 1–2 minuty)."
      : act === "test" ? "NAS se vypíná a asi za 3 minuty by se měl sám zapnout. Stránka se načte, až bude zpátky. Na NAS mezitím nesahej."
      : "Za chvíli můžeš NAS odpojit ze zásuvky. Zapneš ho tlačítkem na skříni."}</p><div id="pwVms"></div></div>`;
  if (act === "reboot" || act === "poweroff") powerVms(act);
  if (act !== "reboot" && act !== "test") return;
  let down = false;
  const t0 = Date.now();
  const poll = setInterval(async () => {
    try {
      const r = await fetch("/api/me", { cache: "no-store" });
      if (r.ok && (down || (act === "reboot" && !window.pwVmsBusy && Date.now() - t0 > 60000))) { clearInterval(poll); location.reload(); }
    } catch { down = true; }
  }, 3000);
}
// průběh vypínání virtuálních strojů (Home Assistant, Docker aplikace, vlastní počítače) před vypnutím / restartem NASu
function powerVms(act) {
  const L = (cs, en) => LANG === "en" ? en : cs;
  let gone = 0;
  const t0 = Date.now();
  const draw = st => {
    const box = $("#pwVms");
    if (!box) return false;
    if (!st || !st.vms || !st.vms.length) return true;
    const sys = st.phase === "system", el = Math.max(0, (st.now || 0) - st.t0);
    window.pwVmsBusy = !sys;                        // VM se ještě vypínají – stránka se nesmí předčasně znovu načíst
    // průběh: vypnutý stroj 100 %, vypínající se podle času (běžně do ~30 s, strop 95 % – limit je 2 minuty)
    const part = v => v.state !== "stopping" ? 100 : Math.min(95, el < 30 ? el / 30 * 80 : 80 + (el - 30) / 90 * 15);
    const total = sys ? 100 : st.vms.reduce((a, v) => a + part(v), 0) / st.vms.length;
    box.innerHTML = `<div class="pw-vms"><div class="pw-vms-h">${L("Virtuální stroje", "Virtual machines")}<span>${Math.round(total)} %</span></div>
      <div class="bar${sys ? " ok" : ""}"><span style="width:${Math.max(3, total)}%"></span></div>` +
      st.vms.map(v => {
        const s = v.state === "off" ? `<span class="badge ok">${L("vypnuto", "off")} · ${v.secs} s</span>`
          : v.state === "error" ? `<span class="badge bad">${L("chyba", "error")}</span>`
          : `<span class="badge info">${L("vypíná se…", "stopping…")} · ${el} s</span>`;
        return `<div class="pw-vm"><span data-noi18n>${esc(v.name === "aplikace" ? L("Docker aplikace", "Docker apps") : v.title || v.name)}</span>${s}</div>
          <div class="bar pw-vm-bar${v.state === "off" ? " ok" : v.state === "error" ? " bad" : ""}"><span style="width:${Math.max(3, part(v))}%"></span></div>`;
      }).join("") +
      `<div class="pw-vms-f muted">${sys ? (act === "reboot" ? L("Virtuální stroje jsou vypnuté – restartuji NAS…", "Virtual machines are off – restarting the NAS…")
        : L("Virtuální stroje jsou vypnuté – vypínám NAS…", "Virtual machines are off – shutting down the NAS…"))
        : L("Čekám, až se virtuální stroje samy řádně vypnou (nejvýš 2 minuty, pak natvrdo).", "Waiting for the virtual machines to shut down cleanly (at most 2 minutes, then forced).")}</div></div>`;
    return sys;
  };
  const poll = setInterval(async () => {
    if (!$("#pwVms")) return clearInterval(poll);
    try {
      const st = await api("/api/power/progress");
      gone = 0;
      draw(st);
      // žádné běžící VM – stránka zůstane jako dřív (vypínání startuje se zpožděním 3 s, proto chvíli počkat)
      if (!(st.vms || []).length && (st.phase === "system" || Date.now() - t0 > 10000)) clearInterval(poll);
    } catch { if (++gone > 2) clearInterval(poll); }   // NAS už vypíná systém – web neodpovídá
  }, 1000);
}
$("#powerBtn").onclick = powerDialog;


// ------------------------------------------------------------ Notifikace (Telegram)
const TG_LOGO = `<svg viewBox="0 0 48 48" aria-hidden="true"><circle cx="24" cy="24" r="24" fill="#29a9eb"/><path fill="#fff" d="M10.6 23.3l23.2-9c1.1-.4 2 .3 1.7 1.9l-3.9 18.5c-.3 1.3-1.1 1.6-2.2 1l-6-4.4-2.9 2.8c-.3.3-.6.6-1.2.6l.4-6.1 11.1-10c.5-.4-.1-.7-.7-.3l-13.7 8.6-5.9-1.8c-1.3-.4-1.3-1.3.3-1.8z"/></svg>`;
const TG_LEVELS = [
  { k: "bad", icon: "🚨", name: "Jen chyby", desc: "disk selhává, pool je vadný, záloha selhala" },
  { k: "warn", icon: "⚠️", name: "Chyby a varování", desc: "doporučeno – i horký disk, degradovaný pool…" },
  { k: "all", icon: "ℹ️", name: "Vše", desc: "i dokončené kontroly, zálohy a aktualizace" }];
const TG_SAMPLES = [
  { lv: "bad", icon: "🚨", title: "Pool 1 je degradovaný", text: "Disk sdc selhal – vyměň ho co nejdřív." },
  { lv: "warn", icon: "⚠️", title: "Disk je příliš horký", text: "sdb: 58 °C" },
  { lv: "ok", icon: "✅", title: "Kontrola dat (scrub) dokončena", text: "Pool 1: bez chyb" }];
pages.notify = async () => {
  main().innerHTML = `<h1>Upozornění</h1><p class="sub">Ze zvonečku i do mobilu a e-mailem – vadný disk, SMART, problém s poolem, neúspěšná záloha, jádro a ZFS…</p>
    <div id="tgPage"><div class="card"><span class="muted">načítám…</span></div></div>
    <div id="mailPage" class="block"><div class="card"><span class="muted">načítám…</span></div></div>
    <div id="protPage" class="block"><div class="card"><span class="muted">načítám…</span></div></div>`;
  tgPage(); mailPage(); protPage();
};

// ------------------------------------------------------------ servisní protokol v PDF (měsíční souhrn stavu NASu)
async function protPage(p) {
  const el = $("#protPage");
  if (!el) return;
  if (!p) { try { p = await api("/api/protokol"); } catch (e) { el.innerHTML = `<div class="card"><div class="err">${esc(e.message)}</div></div>`; return; } }
  const c = p.conf, fmt = t => new Date(t * 1000).toLocaleString(LANG === "en" ? "en-GB" : "cs-CZ", { dateStyle: "medium", timeStyle: "short" });
  const mon = n => { const m = n.match(/^protokol-(\d{4})-(\d{2})\.pdf$/); return m ? new Date(+m[1], +m[2] - 1, 1).toLocaleString(LANG === "en" ? "en-GB" : "cs-CZ", { month: "long", year: "numeric" }) : null; };
  const rows = p.list.map(r => `<tr><td>📄 ${mon(r.name) ? `<b data-noi18n>${esc(mon(r.name))}</b>` : `<span>Na požádání</span> <span class="muted" data-noi18n>${esc(fmt(r.t))}</span>`}</td>
      <td class="muted" data-noi18n>${bytes(r.size)}</td>
      <td class="right"><a class="btn sm" href="/api/protokol/file/${encodeURIComponent(r.name)}?dl=1">Stáhnout</a>
        <button class="btn sm ghost" data-pdel="${esc(r.name)}" title="Smazat protokol">✕</button></td></tr>`).join("");
  el.innerHTML = `<div class="card">
    <div class="card-head"><h2>Servisní protokol (PDF)</h2><span class="badge ${c.enabled ? "ok" : ""}">${c.enabled ? "ZAPNUTO" : "VYPNUTO"}</span></div>
    <p class="muted">Jednou měsíčně NAS sepíše přehledný protokol: stav disků a poolů, zaplnění za měsíc, zálohy, snapshoty, upozornění, UPS, zabezpečení a doporučení. Hodí se pro vlastní přehled i když NAS spravuješ někomu jinému.</p>
    <label class="check"><input type="checkbox" id="prOn" ${c.enabled ? "checked" : ""}> <span class="ck"><span>Vytvářet protokol každý měsíc</span><small class="hint">1. den v měsíci za uplynulý měsíc</small></span></label>
    <label class="check"><input type="checkbox" id="prMail" ${c.mail ? "checked" : ""} ${p.mail_ok ? "" : "disabled"}> <span class="ck"><span>Poslat e-mailem jako přílohu</span>${p.mail_ok ? "" : `<small class="hint">nejdřív nastav e-mail výše</small>`}</span></label>
    <label class="check"><input type="checkbox" id="prTg" ${c.telegram ? "checked" : ""} ${p.tg_ok ? "" : "disabled"}> <span class="ck"><span>Poslat do Telegramu</span>${p.tg_ok ? "" : `<small class="hint">nejdřív nastav Telegram výše</small>`}</span></label>
    <div class="err" id="prErr"></div>
    <div class="row"><button class="btn primary" id="prNow">📄 Vytvořit protokol teď</button><button class="btn ghost" id="prSave">Uložit</button></div>
    ${rows ? `<table class="tbl block"><tbody>${rows}</tbody></table>` : `<p class="muted block">Zatím žádný protokol.</p>`}
  </div>`;
  const body = () => ({ enabled: $("#prOn").checked, mail: $("#prMail").checked, telegram: $("#prTg").checked });
  $("#prSave").onclick = async () => { try { protPage(await api("/api/protokol", { method: "POST", body: body() })); toast("Uloženo"); } catch (e) { $("#prErr").textContent = e.message; } };
  $("#prNow").onclick = async () => {
    const b = $("#prNow"); b.disabled = true; b.textContent = "Vytvářím…"; $("#prErr").textContent = "";
    try {
      await api("/api/protokol", { method: "POST", body: body() });
      const r = await api("/api/protokol/create", { method: "POST", body: { send: body().mail || body().telegram } });
      toast(r.errors.length ? r.errors.join(" · ") : "Protokol je hotový", !!r.errors.length);
      protPage();
    } catch (e) { $("#prErr").textContent = e.message; b.disabled = false; b.textContent = "📄 Vytvořit protokol teď"; }
  };
  el.querySelectorAll("[data-pdel]").forEach(x => x.onclick = () => confirmBox("Smazat protokol?", "Soubor PDF se smaže z NASu.", "Smazat", async () => {
    try { await api("/api/protokol/delete", { method: "POST", body: { name: x.dataset.pdel } }); protPage(); } catch (e) { toast(e.message, true); }
  }));
}
async function tgPage(t) {
  const el = $("#tgPage");
  if (!el) return;
  if (!t) { try { t = await api("/api/telegram"); } catch (e) { el.innerHTML = `<div class="card"><div class="err">${esc(e.message)}</div></div>`; return; } }
  const ready = t.has_token && t.chat_id, on = t.enabled && ready;
  const state = on ? ["ok", "ZAPNUTO"] : ready ? ["warn", "VYPNUTO"] : ["", "NENASTAVENO"];
  const step = (n, done, active, title, summary, body) => `<div class="tg-step ${n < 3 ? "line" : ""} ${done ? "done" : ""} ${active ? "active" : ""}">
      <div class="tg-num">${done ? "✓" : n}</div>
      <div class="tg-step-body"><div class="tg-step-head"><h3>${title}</h3>${summary || ""}</div>${body}</div></div>`;
  const s1 = `<div class="tg-guide ${t.has_token ? "hidden" : ""}" id="tgGuide1">
      <div class="tg-qr-row">
        <a class="tg-qr" href="${esc(t.botfather)}" target="_blank" rel="noopener"><div class="tg-qrbox" data-noi18n>${t.botfather_qr}</div><b>@BotFather</b></a>
        <ol class="tg-ol"><li>Naskenuj QR kód (nebo v Telegramu vyhledej <b>@BotFather</b>) a pošli mu <code>/newbot</code>.</li>
          <li>Zvol jméno bota (např. „Můj NAS“) a jeho uživatelské jméno končící na <b>bot</b> (např. <code>muj_nas_bot</code>).</li>
          <li>BotFather pošle <b>token</b> (vypadá jako <code>123456789:AAH…</code>) – vlož ho sem a ulož.</li></ol></div>
      <div class="tg-inline"><input id="tgToken" type="password" autocomplete="new-password" placeholder="${t.has_token ? "nový token (- = odebrat bota)" : "123456789:AAH…"}">
        <button class="btn primary" id="tgTokSave">Uložit token</button></div></div>`;
  const s2 = t.has_token ? `<div class="tg-guide ${t.chat_id ? "hidden" : ""}" id="tgGuide2">
      <div class="tg-qr-row">
        ${t.bot_url ? `<a class="tg-qr" href="${esc(t.bot_url)}" target="_blank" rel="noopener"><div class="tg-qrbox" data-noi18n>${t.bot_qr}</div><b data-noi18n>@${esc(t.bot)}</b></a>` : ""}
        <div><ol class="tg-ol"><li>Otevři svého bota (QR kód) a pošli mu libovolnou zprávu, např. <code>/start</code>.</li>
          <li>Klikni na <b>Najít můj chat</b> – NAS si chat sám doplní.</li></ol>
          <button class="btn primary" id="tgDetect">Najít můj chat</button></div></div></div>` : `<p class="muted tg-wait">Nejdřív založ bota.</p>`;
  const s3 = `<label class="tg-switch ${ready ? "" : "off"}"><input type="checkbox" id="tgOn" ${t.enabled ? "checked" : ""} ${ready ? "" : "disabled"}><span class="sw"></span>
      <span>Posílat upozornění do Telegramu</span></label>
    <div class="tg-levels">${TG_LEVELS.map(l => `<label class="tg-level"><input type="radio" name="tgLevel" value="${l.k}" ${t.level === l.k ? "checked" : ""}>
      <span class="tg-lv-icon">${l.icon}</span><span><b>${l.name}</b><small>${l.desc}</small></span></label>`).join("")}</div>`;
  el.innerHTML = `<div class="card tg-hero">
      <div class="tg-logo">${TG_LOGO}</div>
      <div class="tg-hero-txt"><h2>Telegram</h2><p class="muted">Upozornění přes tvého vlastního Telegram bota – zdarma, funguje kdekoli, kde máš Telegram.</p></div>
      <span class="badge ${state[0]} tg-state">${state[1]}</span></div>
    <div class="tg-layout">
      <div class="card tg-steps">
        ${step(1, t.has_token, !t.has_token, "Bot", t.has_token ? `<span class="tg-sum"><span class="badge ok" data-noi18n>@${esc(t.bot || "bot")}</span><button class="btn sm ghost" data-open="tgGuide1">Změnit</button></span>` : "", s1)}
        ${step(2, ready, t.has_token && !t.chat_id, "Chat", t.chat_id ? `<span class="tg-sum"><span class="badge ok" data-noi18n>${esc(t.chat_name || t.chat_id)}</span><button class="btn sm ghost" data-open="tgGuide2">Změnit</button></span>` : "", s2)}
        ${step(3, on, ready && !on, "Upozornění", "", s3)}
        <div class="err" id="tgErr"></div>
        <div class="row tg-actions"><button class="btn primary" id="tgTest" ${ready ? "" : "disabled"}>✈ Uložit a poslat zkušební zprávu</button><button class="btn ghost" id="tgSave" title="Jen uložit změny (např. úroveň) bez zkušební zprávy">Uložit</button></div>
      </div>
      <div class="card tg-preview">
        <div class="card-head"><h2>Náhled</h2><span class="muted" id="tgPrevNote"></span></div>
        <div class="tg-phone">
          <div class="tg-chat-head"><div class="tg-ava">${TG_LOGO}</div><div><b data-noi18n>${esc(t.bot ? "@" + t.bot : "Holbox NAS bot")}</b><small>bot</small></div></div>
          <div class="tg-chat" id="tgChat"></div>
        </div>
      </div>
    </div>`;
  const level = () => (document.querySelector('input[name="tgLevel"]:checked') || {}).value || "warn";
  const preview = () => {
    const lv = level(), allowed = { bad: ["bad"], warn: ["bad", "warn"], all: ["bad", "warn", "ok"] }[lv];
    $("#tgChat").innerHTML = TG_SAMPLES.map(m => `<div class="tg-msg ${allowed.includes(m.lv) ? "" : "skip"}">
        <div class="tg-bubble"><b><span data-noi18n>${m.icon} ${esc(t.host)}: </span>${m.title}</b><span>${m.text}</span>${allowed.includes(m.lv) ? `<i data-noi18n>${m.lv === "ok" ? "🔕 " : ""}12:0${TG_SAMPLES.indexOf(m) + 1}</i>` : `<i class="tg-skip">neposílá se</i>`}</div></div>`).join("");
  };
  preview();
  document.querySelectorAll('input[name="tgLevel"]').forEach(r => r.onchange = preview);
  document.querySelectorAll("[data-open]").forEach(b => b.onclick = () => { $("#" + b.dataset.open).classList.toggle("hidden"); });
  const body = () => ({ enabled: $("#tgOn").checked, level: level(), token: ($("#tgToken")?.value || "").trim() });
  const err = e => { $("#tgErr").textContent = e.message; };
  const save = async (btn, msg) => { btn.disabled = true; $("#tgErr").textContent = ""; try { tgPage(await api("/api/telegram", { method: "POST", body: body() })); toast(msg); } catch (e) { err(e); btn.disabled = false; } };
  $("#tgSave").onclick = () => save($("#tgSave"), "Telegram uložen");
  $("#tgTokSave").onclick = () => { if (!$("#tgToken").value.trim()) return err(new Error("vlož token bota")); save($("#tgTokSave"), "Token uložen"); };
  $("#tgDetect")?.addEventListener("click", async () => { $("#tgErr").textContent = ""; try { tgPage(await api("/api/telegram/detect", { method: "POST", body: {} })); toast("Chat nalezen"); } catch (e) { err(e); } });
  $("#tgTest").onclick = async () => {
    $("#tgTest").disabled = true; $("#tgErr").textContent = "";
    try { await api("/api/telegram", { method: "POST", body: body() }); await api("/api/telegram/test", { method: "POST", body: {} }); toast("Zkušební zpráva odeslána – zkontroluj Telegram"); }
    catch (e) { err(e); }
    $("#tgTest").disabled = false;
  };
}

// ------------------------------------------------------------ E-mail (Gmail přes heslo aplikace, Seznam, vlastní SMTP)
const MAIL_LOGO = `<svg viewBox="0 0 48 48" aria-hidden="true"><rect x="2" y="2" width="44" height="44" rx="12" fill="#ef4444"/><rect x="10" y="14" width="28" height="20" rx="3" fill="#fff"/><path d="M11 16l13 10 13-10" fill="none" stroke="#ef4444" stroke-width="2.6" stroke-linejoin="round"/></svg>`;
const MAIL_PROV = [{ k: "gmail", name: "Gmail" }, { k: "seznam", name: "Seznam.cz" }, { k: "other", name: "Jiný server" }];
async function mailPage(m) {
  const el = $("#mailPage");
  if (!el) return;
  if (!m) { try { m = await api("/api/mail"); } catch (e) { el.innerHTML = `<div class="card"><div class="err">${esc(e.message)}</div></div>`; return; } }
  const ready = m.user && m.has_password, on = m.enabled && ready;
  const state = on ? ["ok", "ZAPNUTO"] : ready ? ["warn", "VYPNUTO"] : ["", "NENASTAVENO"];
  const prov = m.provider, gmail = prov === "gmail";
  const step = (n, done, active, title, summary, body) => `<div class="tg-step ${n < 3 ? "line" : ""} ${done ? "done" : ""} ${active ? "active" : ""}">
      <div class="tg-num">${done ? "✓" : n}</div>
      <div class="tg-step-body"><div class="tg-step-head"><h3>${title}</h3>${summary || ""}</div>${body}</div></div>`;
  const s1 = `<div class="mail-prov">${MAIL_PROV.map(p => `<label><input type="radio" name="mProv" value="${p.k}" ${prov === p.k ? "checked" : ""}><span>${p.name}</span></label>`).join("")}</div>
    <label>Tvoje e-mailová adresa<input id="mUser" type="email" autocomplete="off" value="${esc(m.user)}" placeholder="${prov === "seznam" ? "jmeno@seznam.cz" : "jmeno@gmail.com"}"></label>
    ${prov === "other" ? `<div class="mail-srv"><label>SMTP server<input id="mSrv" value="${esc(m.server)}" placeholder="smtp.domena.cz"></label>
      <label>Port<input id="mPort" type="number" value="${esc(m.port)}"></label>
      <label>Šifrování<select id="mSec">${[["starttls", "STARTTLS (587)"], ["ssl", "SSL/TLS (465)"], ["none", "bez šifrování (25)"]].map(([k, n]) => `<option value="${k}" ${m.security === k ? "selected" : ""}>${n}</option>`).join("")}</select></label></div>` : ""}`;
  const pwInput = `<div class="tg-inline"><input id="mPw" type="password" autocomplete="new-password" spellcheck="false" placeholder="${m.has_password ? "heslo uloženo – nové ho přepíše (- = odebrat)" : gmail ? "abcd efgh ijkl mnop" : "heslo ke schránce"}">
      ${gmail ? `<button class="btn" id="mPaste" title="Vložit zkopírované heslo">📋 Vložit</button>` : ""}</div>
    ${gmail ? `<div class="pw-count" id="mPwCount"></div>` : ""}`;
  const s2 = gmail ? `<div class="tg-guide ${m.has_password ? "hidden" : ""}" id="mGuide">
      <div class="tg-qr-row">
        <a class="tg-qr" href="${esc(m.apppw_url)}" target="_blank" rel="noopener"><div class="tg-qrbox" data-noi18n>${m.apppw_qr}</div><b>Hesla aplikací</b><small class="muted">naskenuj mobilem</small></a>
        <div data-noi18n>${LANG === "en" ? `<ol class="tg-ol">
          <li>Click <b>Open App passwords</b> (or scan the QR code with your phone) and sign in to your Google account.</li>
          <li>In the <b>App name</b> field type <code>Holbox NAS</code> and click <b>Create</b>.</li>
          <li>Google shows <b>16 letters</b> in a yellow box (e.g. <code>abcd efgh ijkl mnop</code>). Copy them and paste them here – spaces don't matter.</li></ol>
          <a class="btn primary" href="${esc(m.apppw_url)}" target="_blank" rel="noopener">Open App passwords ↗</a>
          <p class="muted mail-note">Google says the setting is not available? First turn on <a href="${esc(m.twosv_url)}" target="_blank" rel="noopener">2-Step Verification</a> (just confirm it on your phone), then open the link again. Don't use your normal Gmail password – Google won't allow it for the NAS.</p>` : `<ol class="tg-ol">
          <li>Klikni na <b>Otevřít Hesla aplikací</b> (nebo naskenuj QR kód mobilem) a přihlas se ke svému účtu Google.</li>
          <li>Do pole <b>Název aplikace</b> napiš <code>Holbox NAS</code> a klikni na <b>Vytvořit</b>.</li>
          <li>Google ukáže <b>16 písmen</b> ve žlutém rámečku (např. <code>abcd efgh ijkl mnop</code>). Zkopíruj je a vlož sem – mezery nevadí.</li></ol>
          <a class="btn primary" href="${esc(m.apppw_url)}" target="_blank" rel="noopener">Otevřít Hesla aplikací ↗</a>
          <p class="muted mail-note">Píše Google, že nastavení není k dispozici? Nejdřív zapni <a href="${esc(m.twosv_url)}" target="_blank" rel="noopener">dvoufázové ověření</a> (stačí ho potvrdit v mobilu) a pak odkaz otevři znovu. Své běžné heslo ke Gmailu sem nedávej – Google ho NASu nepovolí.</p>`}</div></div>
      ${pwInput}</div>`
    : `<div class="tg-guide ${m.has_password ? "hidden" : ""}" id="mGuide"><p class="muted" style="margin-top:0">${prov === "seznam"
        ? "Zadej heslo ke schránce Seznam. Máš-li na účtu Seznam zapnuté dvoufázové ověření, vytvoř si v nastavení účtu heslo pro aplikaci a použij to."
        : "Heslo (nebo heslo aplikace) k účtu na SMTP serveru. Server bez přihlášení: nech heslo prázdné – stačí uložit."}</p>${pwInput}</div>`;
  const s3 = `<label>Komu posílat<input id="mTo" type="email" value="${esc(m.to)}" placeholder="prázdné = sám sobě (${esc(m.user || "tvoje adresa")})"></label>
    <label class="tg-switch ${ready ? "" : "off"}"><input type="checkbox" id="mOn" ${m.enabled || !m.has_password ? "checked" : ""}><span class="sw"></span>
      <span>Posílat upozornění e-mailem</span></label>
    <div class="tg-levels">${TG_LEVELS.map(l => `<label class="tg-level"><input type="radio" name="mLevel" value="${l.k}" ${m.level === l.k ? "checked" : ""}>
      <span class="tg-lv-icon">${l.icon}</span><span><b>${l.name}</b><small>${l.desc}</small></span></label>`).join("")}</div>`;
  el.innerHTML = `<div class="card tg-hero mail-hero">
      <div class="tg-logo mail-logo">${MAIL_LOGO}</div>
      <div class="tg-hero-txt"><h2>E-mail</h2><p class="muted">Upozornění do e-mailu – Gmail, Seznam nebo vlastní server. Hodí se jako druhá cesta vedle Telegramu a jako archiv.</p></div>
      <span class="badge ${state[0]} tg-state">${state[1]}</span></div>
    <div class="tg-layout">
      <div class="card tg-steps">
        ${step(1, !!m.user, !m.user, "Schránka", m.user ? `<span class="tg-sum"><span class="badge ok" data-noi18n>${esc(m.user)}</span></span>` : "", s1)}
        ${step(2, m.has_password, !!m.user && !m.has_password, gmail ? "Heslo aplikace Google" : "Heslo", m.has_password ? `<span class="tg-sum"><span class="badge ok">uloženo</span><button class="btn sm ghost" data-mopen="mGuide">Změnit</button></span>` : "", s2)}
        ${step(3, on, ready && !on, "Komu a co posílat", "", s3)}
        <div class="err" id="mErr"></div>
        <div class="row tg-actions"><button class="btn primary" id="mTest">✉ Uložit a poslat zkušební e-mail</button><button class="btn ghost" id="mSave" title="Jen uložit změny (např. úroveň) bez zkušebního e-mailu">Uložit</button></div>
      </div>
      <div class="card tg-preview">
        <div class="card-head"><h2>Náhled e-mailu</h2></div>
        <div class="mail-prev">
          <div class="mp-head"><span><img src="/static/mail-logo.png" alt="">HOLBOX <i>NAS</i></span><b data-noi18n>${esc((m.host || "").toUpperCase())}</b></div>
          <div class="mp-body"><div class="mp-title">⚠️ Disk je příliš horký</div>
            <div class="mp-meta"><span data-noi18n>31.10.2026 12:02</span> · Varování · <span data-noi18n>${esc(m.host)}</span></div>
            <div class="mp-text">sdb · WD-WCC4E1234567 · horní šachta vlevo: 58 °C</div>
            <span class="mp-btn">Otevřít správu NASu</span></div>
          <div class="mp-foot">Automatické upozornění z Holbox NAS <span data-noi18n>${esc(m.host)}</span></div>
        </div>
      </div>
    </div>`;
  const level = () => (document.querySelector('input[name="mLevel"]:checked') || {}).value || "warn";
  const provNow = () => (document.querySelector('input[name="mProv"]:checked') || {}).value || prov;
  const body = () => {
    const b = { provider: provNow(), user: $("#mUser").value.trim(), to: $("#mTo").value.trim(), enabled: $("#mOn").checked, level: level(), password: $("#mPw")?.value || "" };
    if ($("#mSrv")) Object.assign(b, { server: $("#mSrv").value.trim(), port: $("#mPort").value, security: $("#mSec").value });
    return b;
  };
  const err = e => { $("#mErr").textContent = e.message; };
  // přepnutí poskytovatele jen překreslí formulář (uloží se až tlačítkem)
  document.querySelectorAll('input[name="mProv"]').forEach(r => r.onchange = () => mailPage(Object.assign({}, m, { provider: r.value, user: $("#mUser").value.trim() })));
  document.querySelectorAll("[data-mopen]").forEach(b => b.onclick = () => $("#" + b.dataset.mopen).classList.toggle("hidden"));
  const count = () => {
    const c = $("#mPwCount"); if (!c) return;
    const v = $("#mPw").value.replace(/\s/g, ""), n = v.length;
    c.className = "pw-count " + (!n ? "" : n === 16 && /^[A-Za-z]+$/.test(v) ? "ok" : "bad");
    c.textContent = !n ? "" : n === 16 && /^[A-Za-z]+$/.test(v) ? "✓ 16 písmen – vypadá to správně" : `${n}/16 – heslo aplikace má přesně 16 písmen`;
  };
  $("#mPw").oninput = count;
  $("#mPaste")?.addEventListener("click", async () => {
    try { $("#mPw").value = (await navigator.clipboard.readText()).trim(); $("#mPw").type = "text"; count(); }
    catch { $("#mPw").focus(); toast("Prohlížeč nedovolil číst schránku – vlož heslo zkratkou Ctrl+V", true); }
  });
  const save = async btn => {
    btn.disabled = true; $("#mErr").textContent = "";
    try { const r = await api("/api/mail", { method: "POST", body: body() }); return r; }
    catch (e) { err(e); return null; } finally { btn.disabled = false; }
  };
  $("#mSave").onclick = async () => { const r = await save($("#mSave")); if (r) { mailPage(r); toast("E-mail uložen"); } };
  $("#mTest").onclick = async () => {
    const r = await save($("#mTest")); if (!r) return;
    $("#mTest").disabled = true; $("#mTest").textContent = "Odesílám…";
    try { const t = await api("/api/mail/test", { method: "POST", body: {} }); mailPage(r); toast(`Zkušební e-mail odeslán na ${t.to} – zkontroluj schránku (i složku Spam)`); }
    catch (e) { mailPage(r).then(() => err(e)); }
  };
}

// ------------------------------------------------------------ Aplikace (virtuální stroje – Home Assistant)
const HA_LOGO = `<svg viewBox="0 0 64 64" aria-hidden="true"><rect width="64" height="64" rx="16" fill="#18bcf2"/><path fill="#fff" d="M32 12 10 31h6v20h32V31h6L32 12zm0 9 10 9v17h-6V36h-8v11h-6V30l10-9z"/></svg>`;
const HA_STEPS = ["Programy pro virtualizaci", "Nejnovější verze", "Stažení systému", "Rozbalení", "Vytvoření disku", "Zápis systému na disk", "První spuštění"];
const GB = 1024 ** 3;
// detail Home Assistanta (z dlaždice na stránce Aplikace – 12-aplikace.js)
function haPage(a) {
  const ha = a.ha || {}, inst = ha.install || {};
  let body;
  if (ha.installed) body = haRunning(a);
  else if (ha.installing || (inst.step && !inst.finished)) body = haInstalling(inst);
  else body = haIntro(a);
  main().innerHTML = `${appBack("Home Assistant")}<div id="apPage">${body}</div>`;
  appBackBind();
  haBind(a);
}
function vmVirtHint(c) {                            // Holbox ve VM bez vnořené virtualizace – rada pro hypervizor místo BIOSu
  if (c.vm === "vmware") return tr("Holbox běží ve virtuálním stroji VMware – zapni mu vnořenou virtualizaci: vypni VM, v Edit Settings → CPU zaškrtni „Expose hardware assisted virtualization to the guest OS“ a VM zase zapni",
    "Holbox runs in a VMware virtual machine – turn on nested virtualization: shut the VM down, in Edit Settings → CPU tick “Expose hardware assisted virtualization to the guest OS” and start the VM again");
  if (c.vm === "kvm") return tr("Holbox běží ve virtuálním stroji – v Proxmoxu mu nastav typ procesoru „host“ (Hardware → Processors → Type), VM vypni a zase zapni",
    "Holbox runs in a virtual machine – in Proxmox set its CPU type to “host” (Hardware → Processors → Type), shut the VM down and start it again");
  return tr("Holbox běží ve virtuálním stroji – zapni mu v hypervizoru vnořenou virtualizaci (nested virtualization)",
    "Holbox runs in a virtual machine – turn on nested virtualization for it in the hypervisor");
}
function vmNetHint(c) {                             // VMware: virtuální stroj aplikace má vlastní MAC – vSwitch ji bez těchto voleb zahodí
  return c.vm === "vmware" ? `<p class="muted" style="font-size:12.5px;margin:4px 0 6px">${tr("Holbox běží ve VMware: na vSwitchi nebo port group (Security) povol <b>Promiscuous mode</b> a <b>Forged transmits</b>, jinak aplikace síť nedostanou.",
    "Holbox runs in VMware: allow <b>Promiscuous mode</b> and <b>Forged transmits</b> on the vSwitch or port group (Security), otherwise the apps get no network.")}</p>` : "";
}
function haIntro(a) {
  const c = a.checks, inst = a.ha.install || {};
  const memGB = c.mem_total / GB, best = a.pools.slice().sort((x, y) => y.avail - x.avail)[0];
  const chk = (ok, warn, text, extra = "") => `<li class="${ok ? "ok" : warn ? "warn" : "bad"}"><span>${ok ? "✓" : warn ? "!" : "✕"}</span><div>${text}${extra}</div></li>`;
  const checks = [
    chk(c.kvm && c.vt, false, c.kvm ? "Procesor podporuje virtualizaci" : c.vm ? vmVirtHint(c) : c.vt ? "Virtualizace je v procesoru, ale není zapnutá – zapni ji v BIOSu/UEFI (Intel VT-x / AMD-V)" : "Procesor nemá virtualizaci (VT-x / AMD-V) nebo je vypnutá v BIOSu/UEFI"),
    chk(memGB >= 6, memGB >= 3.5, `Paměť: <b>${ram(c.mem_total)}</b> (Home Assistant potřebuje 2–4 GB, NAS si nechá aspoň 1,5 GB)`),
    chk(best && best.avail >= 40 * GB, false, best ? `Volné místo: <b>${bytes(best.avail)}</b> na ${esc(best.label)} (Home Assistant potřebuje 32 GB)` : "Žádný pool – nejdřív ho vytvoř v Úložišti"),
    chk(c.bridge, false, c.bridge ? "Síť je připravená (most) – Home Assistant dostane vlastní IP adresu" : c.wifi ? "NAS je připojený přes Wi-Fi – pro Home Assistant ho připoj kabelem" : "Síť: Home Assistant potřebuje vlastní IP adresu v domácí síti",
      c.bridge || c.wifi ? vmNetHint(c) : vmNetHint(c) + `<p class="muted" style="font-size:12.5px;margin:4px 0 6px">NAS přepne síť do režimu „most“ (bridge), aby virtuální stroj mohl být přímo v domácí síti. Adresa NASu zůstane stejná. Po přepnutí potvrdíš, že vše funguje – jinak se do 90 s vrátí původní nastavení.</p>
        ${c.net_pending ? `<span class="badge warn">čeká na potvrzení – lišta nahoře</span>` : `<button class="btn sm" id="haBridge" ${c.net_managed ? "" : "disabled"}>Připravit síť</button>${c.net_managed ? "" : ` <span class="muted" style="font-size:12.5px">nejdřív ulož síť v Nastavení → Síť</span>`}`}`)];
  const ready = c.kvm && c.bridge && best && best.avail >= 34 * GB && memGB >= 3.5;
  return `<div class="card ha-hero">
      <div class="ha-logo">${HA_LOGO}</div>
      <div class="ha-hero-txt"><h2>Home Assistant</h2>
        <p>Chytrá domácnost – světla, senzory, kamery, topení a automatizace na jednom místě. Běží jako samostatný virtuální stroj
        s oficiálním <b>Home Assistant OS</b> (i s doplňky), aktualizuje se sám a NAS ho hlídá a zálohuje.</p>
        <ul class="ha-checks">${checks.join("")}</ul>
        ${inst.error ? `<div class="notice bad">Poslední instalace selhala: ${esc(inst.msg)}</div>` : ""}
        <button class="btn primary ha-go" id="haInstall" ${ready ? "" : "disabled"}>Instalovat →</button></div></div>`;
}
function haInstalling(inst) {
  const step = inst.step || 1;
  return `<div class="card ha-hero"><div class="ha-logo">${HA_LOGO}</div>
    <div class="ha-hero-txt"><h2>Instaluji Home Assistant…</h2><p class="muted">Trvá to zhruba 5–15 minut podle rychlosti internetu. Stránku můžeš zavřít, instalace běží dál.</p>
      <ol class="ha-steps">${HA_STEPS.map((t, i) => `<li class="${i + 1 < step ? "done" : i + 1 === step ? "now" : ""}"><span>${i + 1 < step ? "✓" : i + 1}</span>${t}${i + 1 === step && inst.pct != null ? ` <b>${String(Math.round(inst.pct))} %</b>` : ""}</li>`).join("")}</ol>
      <div class="muted" style="margin-top:6px">${esc(inst.msg || "")}${inst.total ? ` <span data-noi18n>(${bytes(inst.done || 0)} / ${bytes(inst.total)})</span>` : ""}</div>
      <div class="bar ha-bar"><span style="width:${Math.max(2, inst.pct != null ? inst.pct : (step - 1) / HA_STEPS.length * 100)}%"></span></div></div></div>`;
}
// probíhající start / restart / vypnutí: kroky podle stavu systemd, nové instance QEMU, agenta a webu HA
function haTransition(h) {
  const a = h.action, now = srvNow();
  if (!a || now - a.t > 600 || a.t - now > 60) return null;      // staré, nebo z budoucnosti (posun hodin)
  const st = h.state, fresh = h.since && h.since >= a.t - 2;      // QEMU spuštěné až po kliknutí
  if (a.action === "rollback") {                                  // návrat ke snapshotu: vypnout → vrátit disk → spustit
    const steps = ["Řádné vypnutí Home Assistantu", "Vrácení disku ke snapshotu", ...(a.restart === false && a.phase !== "stop" ? [] : ["Spuštění virtuálního stroje", "Start systému Home Assistant OS", "Start Home Assistantu"])];
    const title = "Vracím Home Assistant ke snapshotu";
    if (a.phase === "failed") return { title: "Návrat ke snapshotu se nepovedl" + (a.msg ? ": " + a.msg : ""), steps, cur: 1, t: a.t, failed: true };
    if (a.phase === "stop") return { title, steps, cur: 0, t: a.t };
    if (a.phase === "rollback") return { title, steps, cur: 1, t: a.t };
    if (a.phase === "done") return null;                          // HA byl vypnutý – disk vrácený, nic se nespouští
    const started = h.since && h.since >= (a.pt || a.t) - 2;
    if (st !== "active" || !started) return { title, steps, cur: 2, t: a.t };
    if (!h.agent) return { title, steps, cur: 3, t: a.t };
    if (!h.ha_ready) return { title, steps, cur: 4, t: a.t };
    return null;
  }
  if (a.action === "stop") {
    if (st === "inactive" || st === "failed" || (h.since && h.since > a.t + 2)) return null;   // spuštěný až po kliknutí = vypnutí je pryč
    return { title: "Vypínám Home Assistant", steps: ["Řádné vypnutí Home Assistantu", "Vypnuto"], cur: 0, t: a.t };
  }
  const steps = [...(a.action === "restart" ? ["Řádné vypnutí Home Assistantu"] : []), "Spuštění virtuálního stroje", "Start systému Home Assistant OS", "Start Home Assistantu"];
  const off = a.action === "restart" ? 1 : 0;
  if (st === "failed") return { title: "Home Assistant se nepodařilo spustit", steps, cur: off, t: a.t, failed: true };
  if (a.action === "restart" && (st === "deactivating" || (st === "active" && !fresh))) return { title: "Restartuji Home Assistant", steps, cur: 0, t: a.t };
  if (st !== "active" || !fresh) return { title: a.action === "restart" ? "Restartuji Home Assistant" : "Spouštím Home Assistant", steps, cur: off, t: a.t };
  if (!h.agent) return { title: a.action === "restart" ? "Restartuji Home Assistant" : "Spouštím Home Assistant", steps, cur: off + 1, t: a.t };
  if (!h.ha_ready) return { title: a.action === "restart" ? "Restartuji Home Assistant" : "Spouštím Home Assistant", steps, cur: off + 2, t: a.t };
  return null;                                                   // hotovo – web HA odpovídá
}
function haProgress(tr) {
  const sec = Math.max(0, Math.round(srvNow() - tr.t)), pct = Math.min(96, (tr.cur + .5) / tr.steps.length * 100);
  return `<div class="ha-prog ${tr.failed ? "bad" : ""}"><div class="row"><b>${esc(tr.title)}${tr.failed ? "" : "…"}</b><span class="spacer"></span>
      <span class="muted" data-noi18n>${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}</span></div>
    <ol class="ha-steps row-steps">${tr.steps.map((t, i) => `<li class="${i < tr.cur ? "done" : i === tr.cur ? (tr.failed ? "fail" : "now") : ""}"><span>${i < tr.cur ? "✓" : i === tr.cur && tr.failed ? "✕" : i + 1}</span>${t}</li>`).join("")}</ol>
    ${tr.failed ? `<div class="row"><button class="btn primary" data-ha="start">Zkusit znovu spustit</button></div>` : `<div class="bar ha-bar run"><span style="width:${pct}%"></span></div>
      <p class="muted" style="font-size:12.5px;margin:8px 0 0">Nic dalšího neklikej – stránka se sama obnovuje. Vypnutí trvá obvykle pár sekund (nejdéle 2 minuty), start Home Assistantu 1–3 minuty.</p>`}</div>`;
}
function haRunning(a) {
  const h = a.ha, c = h.conf, st = h.state, run = st === "active", tr = h.disk_missing && !run ? null : haTransition(h);   // chybí disk → žádný průběh startu, rovnou nabídka odebrat
  const young = run && !h.ha_ready && !tr && c.installed && srvNow() - c.installed < 1800;   // HA si po instalaci stahuje jádro (až 20 min)
  const badge = tr && !tr.failed ? ["info", /^Vracím/.test(tr.title) ? "VRACÍ SE" : tr.steps.length === 2 ? "VYPÍNÁ SE" : /^Restart/.test(tr.title) ? "RESTARTUJE" : "STARTUJE"] : run ? (h.ha_ready ? ["ok", "BĚŽÍ"] : ["info", "STARTUJE"])
    : h.disk_missing ? ["bad", "CHYBÍ DISK"] : st === "deactivating" ? ["info", "VYPÍNÁ SE"] : st === "activating" ? ["info", "STARTUJE"] : st === "failed" ? ["bad", "CHYBA"] : ["", "VYPNUTO"];
  const url = h.url || "", openOk = url && !tr && h.ha_ready !== false;
  const usbNow = a.usb.map(u => u.vid + ":" + u.pid);
  const snaps = (h.snapshots || []).slice().reverse();
  // obnovený HA (nová instalace NASu ze zálohy) nebo zrušený most: bez sítě pro VM nenaběhne
  const noBridge = a.checks && !a.checks.bridge ? `<div class="card notice-card block"><div class="card-head"><h2>Chybí síť pro virtuální stroje</h2></div>
    <p>Home Assistant potřebuje síťový most, aby měl v domácí síti vlastní adresu (např. po přeinstalaci NASu a obnově ze zálohy).</p>
    ${a.checks.wifi ? `<p class="err">NAS je připojený přes Wi-Fi – pro Home Assistant ho připoj kabelem.</p>` : `<button class="btn primary" id="haBridge">Připravit síť (most)</button>`}</div>` : "";
  return noBridge + `<div class="card ha-run">
      <div class="ha-run-head"><div class="ha-logo sm">${HA_LOGO}</div>
        <div style="flex:1;min-width:0"><h2>Home Assistant <span class="badge ${badge[0]}">${badge[1]}</span></h2>
          <div class="muted">${url ? `<a href="${esc(url)}" target="_blank" rel="noopener" data-noi18n>${esc(url.replace(/^https?:\/\//, ""))}</a>` : h.ip ? `<span data-noi18n>${esc(h.ip)}</span> · webové rozhraní zatím neodpovídá` : run ? "zjišťuji adresu…" : "vypnutý"}${c.version ? ` · Home Assistant OS <span data-noi18n>${esc(c.version)}</span>` : ""}</div></div>
        <div class="row"><a class="btn primary ${openOk ? "" : "disabled"}" ${openOk ? `href="${esc(url)}" target="_blank" rel="noopener"` : ""}>Otevřít Home Assistant ↗</a></div></div>
      ${young ? `<div class="notice info">Home Assistant se po instalaci připravuje – stahuje nejnovější verzi, trvá to až 20 minut. Průběh uvidíš po kliknutí na <b>Otevřít Home Assistant</b>, pak si tam založíš účet.</div>` : ""}
      ${h.disk_missing && !tr ? `<div class="notice bad">${h.pool_present ? `Disk Home Assistantu na poolu <b>${esc(PL(c.pool))}</b> chybí (byl smazán).`
        : `Disk Home Assistantu chybí – pool <b>${esc(PL(c.pool))}</b> na NASu není (byl smazán nebo odpojen). Pokud je jen odpojený, připoj ho zpátky v <b>Úložiště a disky</b> (Importovat).`}
        Jinak Home Assistant odeber a nainstaluj znovu – případnou zálohu z Home Assistantu pak obnovíš při prvním spuštění.</div>` : ""}
      ${st === "failed" && !tr && !h.disk_missing ? `<div class="notice bad">Virtuální stroj se nepodařilo spustit. Zkus ho spustit znovu; podrobnosti jsou ve zvonečku.</div>` : ""}
      ${run && h.restart_needed && !tr ? `<div class="notice warn ha-pending"><span>Změněné nastavení (paměť, jádra nebo USB) se projeví až po restartu Home Assistantu.</span><button class="btn sm primary" data-ha="restart">Restartovat teď</button></div>` : ""}
      <div class="ha-stats">
        <div><span>Procesor</span><b>${run && h.cpu != null ? String(h.cpu).replace(".", LANG === "en" ? "." : ",") + " %" : "–"}</b><small>${c.cpus} ${c.cpus === 1 ? "jádro" : c.cpus < 5 ? "jádra" : "jader"}</small></div>
        <div><span>Paměť</span><b>${run && h.rss ? ram(h.rss) : "–"}</b><small>přiděleno ${ram(c.ram_mb * 1048576)}</small></div>
        <div><span>Disk</span><b>${h.disk ? bytes(h.disk.used) : "–"}</b><small>velikost ${h.disk ? bytes(h.disk.size) : "–"} · ${esc(PL(c.pool))}</small></div>
        <div><span>USB</span><b>${c.usb.length || "žádné"}</b><small>${c.usb.map(u => `<span data-noi18n>${esc(u.name || u.vid + ":" + u.pid)}</span> ${usbNow.includes(u.vid + ":" + u.pid) ? "✓" : "<span class='t-bad'>nepřipojeno</span>"}`).join(", ") || "–"}</small></div>
        <div><span>Spouštět s NASem</span><b>${c.autostart ? "ano" : "ne"}</b><small>${run && h.since ? "doba běhu " + dur(srvNow() - h.since) : ""}</small></div>
      </div>
      ${tr ? haProgress(tr) : `<div class="row ha-btns">
        ${h.disk_missing && !run ? `<button class="btn primary" id="haReinstall">Odebrat a nainstalovat znovu</button>`
          : run || st === "activating" ? `<button class="btn" data-ha="restart">Restartovat</button><button class="btn" data-ha="stop">Vypnout</button>` : `<button class="btn primary" data-ha="start">Spustit</button>`}
        <span class="spacer"></span><button class="btn" id="haSettings">⚙ Nastavení</button></div>`}</div>
    <div class="grid wide block">
      <div class="card"><div class="card-head"><h2>Snapshoty disku</h2>${h.disk_missing ? "" : `<div class="row"><button class="btn sm" id="haVolRestore">Obnovit ze zálohy…</button><button class="btn sm" data-ha="snapshot">Vytvořit snapshot</button></div>`}</div>
        <p class="muted" style="font-size:12.5px;margin-top:0">${c.snapshots ? "Každou noc ve 3:15 automaticky, uchovává se 7 posledních." : "Automatické snapshoty jsou vypnuté (⚙ Nastavení)."} Vytvoř ho i před velkou změnou v Home Assistantu – když se něco pokazí, vrátíš celý systém jedním klikem.</p>
        ${snaps.length ? `<div class="table-wrap"><table><thead><tr><th>Kdy</th><th>Typ</th><th class="num">Změny</th><th></th></tr></thead><tbody>${snaps.map(s => `<tr><td>${dt(s.created)}</td>
          <td>${/^archa-vm-auto-/.test(s.snap) ? "automatický" : /^archa-vm-/.test(s.snap) ? "ruční" : /^obnoveno-/.test(s.snap) ? "obnoveno ze zálohy" : `<span title="Snapshot úlohy zálohování – spravuje ho zálohování">záloha</span>`}</td><td class="num">${bytes(s.used)}</td>
          <td class="actions"><button class="btn sm" data-rb="${esc(s.snap)}">Vrátit…</button>${/^archa-vm-/.test(s.snap) ? `<button class="btn sm danger" data-hsdel="${esc(s.snap)}">Smazat</button>` : ""}</td></tr>`).join("")}</tbody></table></div>` : `<p class="muted">Zatím žádný snapshot.</p>`}
        ${!c.snapshots && snaps.some(s => /^archa-vm-auto-/.test(s.snap)) ? `<p class="muted" style="font-size:12.5px">Automatické snapshoty jsou vypnuté, ty staré se proto samy nemažou. <button class="btn sm danger" data-hsdelauto>Smazat staré automatické (${snaps.filter(s => /^archa-vm-auto-/.test(s.snap)).length})</button></p>` : ""}</div>
      <div class="card"><div class="card-head"><h2>Zálohy Home Assistantu</h2></div>
        <p>Home Assistant umí sám zálohovat (nastavení, historii, doplňky). Ať ukládá zálohy rovnou na NAS:</p>
        <ol class="tg-ol"><li>Klikni na <b>Připravit složku pro zálohy</b> – NAS vytvoří složku <code>HA-zalohy</code> a účet pro Home Assistant.</li>
          <li>V Home Assistantu: <b>Nastavení → Systém → Úložiště → Přidat síťové úložiště</b>, použití „Záloha“, protokol Samba/Windows (CIFS), a vyplň údaje, které NAS ukáže.</li>
          <li>Pak v <b>Nastavení → Systém → Zálohy</b> zvol toto úložiště a zapni automatické zálohy.</li></ol>
        <button class="btn" id="haShare">Připravit složku pro zálohy</button></div>
    </div>`;
}
// Obnova disku aplikace (VM) / iSCSI ze zálohy na připojeném poolu (záloha typu jiný pool / USB disk)
async function volRestoreDialog(zvol, what) {
  const en = LANG === "en";
  const box = modal(`<h2>${en ? "Restore disk from backup" : "Obnovit disk ze zálohy"}: <span data-noi18n>${esc(what)}</span></h2>
    <div id="vrBody"><p class="muted">${en ? "Loading…" : "Načítám…"}</p></div>
    <div class="err" id="vrErr"></div>
    <div class="modal-actions"><button class="btn" data-x>${en ? "Close" : "Zavřít"}</button><button class="btn danger solid hidden" id="vrOk"></button></div>`, true);
  let t = null, confirmStep = false;
  const mid = box.dataset.mid;
  box._onClose = () => { clearInterval(t); render(); };      // i po Esc / kliku vedle okna
  box.querySelector("[data-x]").onclick = closeModal;
  const okLbl = () => $("#vrOk").textContent = confirmStep ? (en ? "Really restore?" : "Opravdu obnovit?") : (en ? "Restore this version" : "Obnovit tuto verzi");
  const draw = async () => {
    if (box.dataset.mid !== mid || $("#modal").classList.contains("hidden")) { clearInterval(t); return; }   // okno už je zavřené / jiné
    let r;
    try { r = await api("/api/vol-restore?zvol=" + encodeURIComponent(zvol)); } catch (e) { $("#vrErr").textContent = e.message; return; }
    if (box.dataset.mid !== mid) { clearInterval(t); return; }
    const st = r.state, running = r.busy || (st && st.state === "running");
    if (running) {
      $("#vrOk").classList.add("hidden");
      $("#vrBody").innerHTML = `<div class="notice info">⏳ <b>${esc(st ? st.step : "…")}</b><br>${en ? "Do not switch the NAS off. Depending on the disk size this takes a few minutes."
        : "NAS nevypínej. Podle velikosti disku to trvá pár minut."}</div>`;
      if (!t) t = setInterval(draw, 2000);
      return;
    }
    clearInterval(t); t = null;
    const res = st && st.state === "ok" ? `<div class="notice ok">✓ ${en ? "Restored. Check that everything works; the original disk stayed aside (below) – delete it when you no longer need it."
        : "Obnoveno. Ověř, že vše funguje – původní disk zůstal odložený (níže), smaž ho, až ho nebudeš potřebovat."}</div>`
      : st && st.state === "fail" ? `<div class="notice bad">${esc(st.step)}</div>` : "";
    const olds = r.olds.length ? `<h3 style="margin:14px 0 6px">${en ? "Original disks set aside" : "Odložené původní disky"}</h3>
      ${r.olds.map(o => { const m = o.name.match(/-pred-obnovou-(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})/);
        return `<div class="row" style="margin:4px 0"><span>${en ? "before restore" : "před obnovou"} ${m ? `${+m[3]}. ${+m[2]}. ${m[1]} ${m[4]}:${m[5]}` : ""} · ${bytes(o.used)}</span><span class="spacer"></span>
        <button class="btn sm danger" data-vrdrop="${esc(o.name)}">${en ? "Delete" : "Smazat"}</button></div>`; }).join("")}` : "";
    if (!r.backups.length) {
      $("#vrOk").classList.add("hidden");
      $("#vrBody").innerHTML = res + `<p>${en ? "No backup of this disk was found on the connected pools."
        : "Na připojených poolech jsem zálohu tohoto disku nenašel."}</p>
        <p class="muted">${en ? "Disks are backed up by a backup job to another pool or a USB disk (Backup page). If the backup is on a USB disk, connect it and import its pool (Storage & disks → Import)."
          : "Disky zálohuje úloha zálohy na jiný pool nebo USB disk (stránka Zálohování). Je-li záloha na USB disku, zapoj ho a naimportuj jeho pool (Úložiště a disky → Importovat)."}</p>` + olds;
    } else {
      $("#vrBody").innerHTML = res + `<p>${en ? `${esc(what)} is switched off, the current disk is <b>kept aside</b> (nothing is deleted), the chosen version is copied back and started again. The next backup of the disk starts over, newer versions on the backup disk stay.`
          : `${esc(what)} se vypne, současný disk se <b>odloží</b> (nic se nesmaže), vybraná verze se nakopíruje zpět a znovu se spustí. Další záloha disku začne znovu – novější verze na záložním disku zůstanou.`}</p>
        <label>${en ? "Version" : "Verze"}<select id="vrSnap">${r.backups.map((b, i) => `<option value="${esc(b.snap)}" data-noi18n>${dt(b.t)} · ${esc(PL(b.pool))} · ${bytes(b.size)}${i === 0 ? (en ? " (latest)" : " (nejnovější)") : ""}${b.older ? (en ? " – set aside before a rollback" : " – odložená před návratem") : ""}</option>`).join("")}</select></label>` + olds;
      $("#vrOk").classList.remove("hidden"); okLbl();
    }
    $$("[data-vrdrop]", box).forEach(b => b.onclick = async () => {
      if (b.dataset.sure !== "1") { b.dataset.sure = "1"; b.textContent = en ? "Really delete?" : "Opravdu smazat?"; return; }
      b.disabled = true;
      try { await api("/api/vol-restore/drop", { method: "POST", body: { zvol, old: b.dataset.vrdrop } }); toast(en ? "Original disk deleted" : "Původní disk smazán"); draw(); }
      catch (e) { $("#vrErr").textContent = e.message; b.disabled = false; }
    });
  };
  $("#vrOk").onclick = async () => {
    if (!confirmStep) { confirmStep = true; okLbl(); return; }
    $("#vrOk").disabled = true; $("#vrErr").textContent = "";
    try { await api("/api/vol-restore", { method: "POST", body: { zvol, snap: $("#vrSnap").value } }); confirmStep = false; draw(); }
    catch (e) { $("#vrErr").textContent = e.message; }
    $("#vrOk").disabled = false;
  };
  draw();
}
function haBind(a) {
  $("#haBridge")?.addEventListener("click", () => confirmBox("Připravit síť pro Home Assistant",
    "NAS přepne síť do režimu <b>most</b> – na pár sekund se odpojí a pak se vrátí na <b>stejné adrese</b>. Potom nahoře klikni <b>Potvrdit – funguje</b>. Když se stránka nevrátí nebo nepotvrdíš do 90 s, NAS se sám vrátí k původnímu nastavení.", "Přepnout síť",
    async () => { const r = await api("/api/apps/bridge", { method: "POST", body: {} }); netPending({ deadline: Math.floor(srvNow()) + r.seconds, new_ip: null, old_ip: a.checks.address.split("/")[0] }, false); }));
  $("#haInstall")?.addEventListener("click", () => haWizard(a));
  if ($("#haReinstall")) $("#haReinstall").onclick = () => confirmBox("Odebrat Home Assistant",
    "Odebere se nastavení virtuálního stroje, jehož disk chybí. Pak se zobrazí instalace a Home Assistant nainstaluješ znovu na některý z poolů.",
    "Odebrat", () => api("/api/apps/ha", { method: "POST", body: { action: "uninstall", data: false, confirm: "homeassistant" } }));
  $$("[data-ha]").forEach(b => b.onclick = () => {
    const x = b.dataset.ha;
    if (x === "stop") return confirmBox("Vypnout Home Assistant", "Home Assistant se řádně vypne. Automatizace a ovládání domácnosti přestanou fungovat, dokud ho zase nespustíš.", "Vypnout",
      () => api("/api/apps/ha", { method: "POST", body: { action: "stop" } }));
    $$("[data-ha]").forEach(x2 => x2.disabled = true);            // žádné dvojí kliknutí
    act(() => api("/api/apps/ha", { method: "POST", body: { action: x } }), x === "snapshot" ? "Snapshot vytvořen" : "");
  });
  $$("[data-rb]").forEach(b => b.onclick = () => confirmBox("Vrátit Home Assistant ke snapshotu",
    `Home Assistant se vypne, jeho disk se vrátí do stavu z <b>${esc(b.closest("tr").cells[0].textContent)}</b> a znovu se spustí. <b>Novější snapshoty i všechny změny od té doby se smažou.</b>`, "Vrátit",
    async () => { await api("/api/apps/ha", { method: "POST", body: { action: "rollback", snap: b.dataset.rb } }); setTimeout(() => render(true), 400); }));
  $$("[data-hsdel]").forEach(b => b.onclick = () => confirmBox("Smazat snapshot Home Assistantu",
    `Snapshot z <b>${esc(b.closest("tr").cells[0].textContent)}</b> se smaže a k tomuto stavu se už nepůjde vrátit. Běžící Home Assistant to neovlivní.`, "Smazat",
    () => api("/api/apps/ha", { method: "POST", body: { action: "snap_delete", snap: b.dataset.hsdel } })));
  $("[data-hsdelauto]")?.addEventListener("click", () => confirmBox("Smazat staré automatické snapshoty",
    "Smažou se všechny automatické snapshoty Home Assistantu. Ruční snapshoty a snapshot zálohy zůstanou. Běžící Home Assistant to neovlivní.", "Smazat",
    () => api("/api/apps/ha", { method: "POST", body: { action: "snap_delete_auto" } })));
  $("#haSettings")?.addEventListener("click", () => haSettings(a));
  $("#haVolRestore")?.addEventListener("click", () => volRestoreDialog(a.ha.conf.zvol, "Home Assistant"));
  $("#haShare")?.addEventListener("click", () => confirmBox("Složka pro zálohy Home Assistantu",
    `NAS vytvoří (nebo použije) složku <b>HA-zalohy</b> na ${esc(PL(a.ha.conf.pool))} a účet <b>homeassistant</b> s novým heslem. Heslo se ukáže jen teď.`, "Připravit",
    async () => { const r = await api("/api/apps/ha", { method: "POST", body: { action: "backup_share", pool: a.ha.conf.pool } });
      setTimeout(() => { const box = modal(`<h2>Údaje pro Home Assistant</h2><p>V Home Assistantu: <b>Nastavení → Systém → Úložiště → Přidat síťové úložiště</b></p>
        <dl class="kv ha-cred"><dt>Název</dt><dd><code>NAS</code></dd><dt>Použití</dt><dd>Záloha</dd><dt>Server</dt><dd><code>${esc(r.server)}</code></dd><dt>Protokol</dt><dd>Samba/Windows (CIFS)</dd>
          <dt>Vzdálená sdílená složka</dt><dd><code>${esc(r.share)}</code></dd><dt>Uživatelské jméno</dt><dd><code>${esc(r.user)}</code></dd><dt>Heslo</dt><dd><code>${esc(r.password)}</code></dd></dl>
        <p class="muted" style="font-size:12.5px">Heslo si opiš teď – znovu se neukáže (při dalším kliknutí se vygeneruje nové).</p>
        <div class="modal-actions"><button class="btn primary" data-x>Hotovo</button></div>`); box.querySelector("[data-x]").onclick = closeModal; }, 50); }));
}
function haResForm(a, c) {
  const memGB = a.checks.mem_total / GB, maxGB = Math.max(1, Math.floor(memGB - 1.5));
  const rams = [2, 3, 4, 6, 8, 12, 16].filter(g => g <= maxGB), cur = c ? c.ram_mb / 1024 : memGB >= 12 ? 4 : memGB >= 6 ? 3 : 2;
  const cpus = Array.from({ length: a.checks.cpus }, (_, i) => i + 1), curC = c ? c.cpus : Math.min(2, a.checks.cpus);
  const usbSel = c ? c.usb.map(u => u.vid + ":" + u.pid) : [];
  // USB úložiště (rámečky s disky, flash disky) se nenabízí – předání by NASu vzalo disk (a všechny stejné rámečky najednou)
  const stor = new Set(a.usb.filter(u => u.storage).map(u => u.vid + ":" + u.pid));
  const usbAll = [...a.usb.filter(u => !stor.has(u.vid + ":" + u.pid) && !(stor.has(u.vid + ":" + u.pid))), ...(c ? c.usb.filter(u => !a.usb.some(x => x.vid === u.vid && x.pid === u.pid)) : [])]
    .filter((u, i, arr) => arr.findIndex(x => x.vid === u.vid && x.pid === u.pid) === i);
  return `<div class="form-grid"><label>Paměť<select id="hRam">${rams.map(g => `<option value="${g * 1024}" ${g === cur ? "selected" : ""}>${g} GB</option>`).join("")}</select></label>
      <label>Jádra procesoru<select id="hCpu">${cpus.map(n => `<option ${n === curC ? "selected" : ""}>${n}</option>`).join("")}</select></label></div>
    <p class="exp-h">USB zařízení pro Home Assistant</p>
    ${usbAll.length ? usbAll.map(u => `<label class="check exp-disk"><input type="checkbox" data-usb="${esc(u.vid)}:${esc(u.pid)}" data-uname="${esc(u.name)}" ${usbSel.includes(u.vid + ":" + u.pid) ? "checked" : ""}>
      <b data-noi18n>${esc(u.name)}</b> <span class="muted" data-noi18n>${esc(u.vid)}:${esc(u.pid)}</span>${a.usb.some(x => x.vid === u.vid && x.pid === u.pid) ? "" : ` <span class="badge warn">nepřipojeno</span>`}</label>`).join("")
      : `<p class="muted">Žádné USB zařízení není připojené.</p>`}
    <p class="muted" style="font-size:12.5px">Typicky Zigbee nebo Z-Wave klíčenka (Sonoff, ConBee, SkyConnect…). USB disky a rámečky s disky se nenabízí. Zařízení se předá Home Assistantu celé – NAS ho pak nepoužívá.</p>`;
}
const haUsb = box => $$("[data-usb]", box).filter(i => i.checked).map(i => ({ vid: i.dataset.usb.split(":")[0], pid: i.dataset.usb.split(":")[1], name: i.dataset.uname }));
function haWizard(a) {
  const pools = a.pools.filter(p => p.avail >= 34 * GB);
  const box = modal(`<h2>Instalovat Home Assistant</h2>
    <p class="exp-h">1. Kde a kolik</p>
    <div class="form-grid"><label>Pool pro disk Home Assistantu<select id="hPool">${pools.map(p => `<option value="${esc(p.name)}">${esc(p.label)} – ${bytes(p.avail)} volno</option>`).join("")}</select></label>
      <label>Velikost disku<select id="hDisk"><option value="32">32 GB</option><option value="64" selected>64 GB (doporučeno)</option><option value="128">128 GB</option><option value="256">256 GB</option></select></label></div>
    ${haResForm(a)}
    <p class="exp-h">2. Spouštění</p>
    <label class="check"><input type="checkbox" id="hAuto" checked> Spouštět Home Assistant automaticky se startem NASu</label>
    <div class="notice info" style="margin-top:12px">Stáhne se oficiální Home Assistant OS (asi 500 MB, ověří se kontrolní součet). Disk zabírá jen skutečně použité místo. Instalace trvá 5–15 minut.</div>
    <div class="err" id="hErr"></div>
    <div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="hOk">Instalovat</button></div>`, true);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#hOk").onclick = async () => {
    $("#hOk").disabled = true;
    try { await api("/api/apps/ha", { method: "POST", body: { action: "install", pool: $("#hPool").value, disk_gb: +$("#hDisk").value, ram_mb: +$("#hRam").value, cpus: +$("#hCpu").value, usb: haUsb(box), autostart: $("#hAuto").checked } });
      closeModal(); toast("Instalace spuštěna"); render(); }
    catch (e) { $("#hErr").textContent = e.message; $("#hOk").disabled = false; }
  };
}
function haSettings(a) {
  const c = a.ha.conf;
  const box = modal(`<h2>Nastavení Home Assistantu</h2>${haResForm(a, c)}
    <label class="check" style="margin-top:8px"><input type="checkbox" id="hAuto" ${c.autostart ? "checked" : ""}> Spouštět automaticky se startem NASu</label>
    <label class="check" style="margin-top:6px"><input type="checkbox" id="hSnap" ${c.snapshots ? "checked" : ""}> Automatický noční snapshot disku (7 dní)</label>
    <p class="muted" style="font-size:12.5px">Změna paměti, jader a USB se projeví po restartu Home Assistantu.</p>
    <div class="err" id="hErr"></div>
    <div class="modal-actions"><button class="btn danger" id="hDel">Odinstalovat…</button><span class="spacer"></span><button class="btn" data-x>Zrušit</button><button class="btn primary" id="hOk">Uložit</button></div>`, true);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#hOk").onclick = async () => {
    try { await api("/api/apps/ha", { method: "POST", body: { action: "settings", ram_mb: +$("#hRam").value, cpus: +$("#hCpu").value, usb: haUsb(box), autostart: $("#hAuto").checked, snapshots: $("#hSnap").checked } });
      closeModal();
      const changed = +$("#hRam").value !== c.ram_mb || +$("#hCpu").value !== c.cpus || JSON.stringify(haUsb(box).map(u => u.vid + u.pid)) !== JSON.stringify(c.usb.map(u => u.vid + u.pid));
      if (changed && a.ha.state === "active") setTimeout(() => confirmBox("Restartovat Home Assistant?", "Nové nastavení (paměť, jádra, USB) se projeví až po restartu. Home Assistant se řádně vypne a znovu spustí – trvá to 1–3 minuty a průběh uvidíš na stránce.", "Restartovat teď",
        () => api("/api/apps/ha", { method: "POST", body: { action: "restart" } })), 50);
      else { toast("Uloženo"); render(); } }
    catch (e) { $("#hErr").textContent = e.message; }
  };
  $("#hDel").onclick = () => { closeModal(); setTimeout(() => {
    const b2 = modal(`<h2>Odinstalovat Home Assistant</h2><p>Virtuální stroj se vypne a odebere.</p>
      <label class="check"><input type="checkbox" id="uData"> Smazat i disk Home Assistantu se všemi daty a snapshoty (<b>nejde vrátit</b>)</label>
      <p class="muted" style="font-size:12.5px">Bez zaškrtnutí disk zůstane na poolu (<code>${esc(c.zvol)}</code>) – nová instalace ale začne načisto.</p>
      <label>Pro potvrzení napiš <b>homeassistant</b><input id="uConf" autocomplete="off"></label><div class="err" id="uErr"></div>
      <div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn danger solid" id="uOk">Odinstalovat</button></div>`);
    b2.querySelector("[data-x]").onclick = closeModal;
    $("#uOk").onclick = async () => { $("#uOk").disabled = true;
      try { await api("/api/apps/ha", { method: "POST", body: { action: "uninstall", data: $("#uData").checked, confirm: $("#uConf").value.trim() } }); closeModal(); toast("Home Assistant odinstalován"); render(); }
      catch (e) { $("#uErr").textContent = e.message; $("#uOk").disabled = false; } };
  }, 50); };
}

