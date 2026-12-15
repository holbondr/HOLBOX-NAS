// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Ondrej Holba
"use strict";
// Holbox NAS – web: Zprávy autorovi, iSCSI disky, UPS, plán zapnutí a vypnutí. Soubory js/01–10 se načítají v pořadí (index.html), sdílejí globální rozsah.
// ------------------------------------------------------------ 💬 Zprávy autorovi
async function feedbackDialog(tab) {
  const en = LANG === "en";
  const box = modal(`<h2>💬 ${en ? "Messages to the author" : "Zprávy autorovi"}</h2><div class="empty">Načítám…</div>`, true);
  const mid = box.dataset.mid;
  let d;
  try { d = await api("/api/feedback?check=1"); } catch (e) { if (box.dataset.mid !== mid) return; box.innerHTML = `<h2>💬 Zprávy autorovi</h2><div class="err">${esc(e.message)}</div><div class="modal-actions"><button class="btn" data-x>Zavřít</button></div>`; box.querySelector("[data-x]").onclick = closeModal; return; }
  const nNew = d.threads.filter(x => x.new_reply).length;
  setFb(nNew);
  tab = tab || (nNew ? "inbox" : "write");
  const st = x => x.closed ? `<span class="badge">uzavřeno</span>` : x.new_reply ? `<span class="badge ok">nová odpověď</span>` : x.replied ? `<span class="badge info">odpovězeno</span>` : `<span class="badge warn">čeká na odpověď</span>`;
  if (box.dataset.mid !== mid) return;              // mezitím otevřen jiný dialog
  box.innerHTML = `<div class="row" style="margin-bottom:10px"><h2 style="margin:0">💬 Zprávy autorovi</h2></div>
    <div class="fb-tabs"><button class="fb-tab ${tab === "write" ? "on" : ""}" data-tab="write">✏️ Napsat autorovi</button><button class="fb-tab ${tab === "inbox" ? "on" : ""}" data-tab="inbox">📥 Doručené zprávy${nNew ? ` <span class="fb-tab-n">${nNew}</span>` : ""}</button></div>
    <div class="fb-pane ${tab === "write" ? "" : "hidden"}" id="fbWrite">
    <p class="muted" style="margin-top:0">Nápad na vylepšení, chyba nebo dotaz? Zpráva půjde přímo autorovi Holbox NAS. Odpověď ti přijde sem do NASu – uvidíš ji ve zvonečku (a na Telegramu nebo e-mailu, pokud máš upozornění zapnutá).</p>
    <label>Zpráva<textarea id="fbText" rows="6" maxlength="4000" placeholder="Co bys rád vylepšil, co nefunguje, na co se chceš zeptat…"></textarea></label>
    <label style="margin-top:10px">Kontakt (nepovinné)<input id="fbContact" maxlength="200" placeholder="e-mail – jen když chceš, aby ti autor mohl napsat i mimo NAS"></label>
    <label class="check" style="margin-top:10px"><input type="checkbox" id="fbInfo" checked> Přiložit základní údaje o systému (pomůže při řešení chyb)</label>
    <details class="fb-info"><summary class="muted">Co se přiloží</summary><dl class="kv" data-noi18n>${Object.entries(d.info).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl></details>
    ${fbDiagHtml()}
    <div class="err" id="fbErr"></div>
    <div class="modal-actions"><button class="btn" data-x>Zavřít</button><button class="btn primary" id="fbSend">Odeslat</button></div></div>
    <div class="fb-pane ${tab === "inbox" ? "" : "hidden"}" id="fbInbox">
    ${d.threads.length ? `<div class="fb-list">${d.threads.map(x => `<div class="fb-item ${x.new_reply ? "new" : ""}" data-fb="${esc(x.thread)}"><div style="min-width:0"><div class="fb-first" data-noi18n>${esc(x.first)}</div><div class="muted" style="font-size:12px">${dt(x.t)}</div></div><span class="spacer"></span>${st(x)}<button class="btn sm" data-fb="${esc(x.thread)}">Otevřít</button></div>`).join("")}</div>`
      : `<div class="empty">${emptyArt("list", "Zatím žádné zprávy. Napiš autorovi na záložce Napsat autorovi – jeho odpověď se objeví tady.")}</div>`}
    <div class="modal-actions">${d.total ? `<button class="btn danger" id="fbErase" title="Smaže natrvalo všechny tvoje konverzace (i skryté) z databáze autora Holbox NAS – právo na výmaz podle GDPR">🔒 Smazat všechny moje zprávy z databáze autora (GDPR)</button>` : ""}<span class="spacer"></span><button class="btn primary" data-x>Zavřít</button></div></div>`;
  $$("[data-x]", box).forEach(b => b.onclick = closeModal);
  $$(".fb-tab", box).forEach(b => b.onclick = () => {
    $$(".fb-tab", box).forEach(x => x.classList.toggle("on", x === b));
    $("#fbWrite").classList.toggle("hidden", b.dataset.tab !== "write"); $("#fbInbox").classList.toggle("hidden", b.dataset.tab !== "inbox");
  });
  $$("[data-fb]", box).forEach(b => b.onclick = ev => { ev.stopPropagation(); feedbackThread(b.dataset.fb); });
  fbDiagBind(box);
  const er = $("#fbErase");
  if (er) er.onclick = () => confirmBox(en ? "Delete all my messages" : "Smazat všechny moje zprávy",
    en ? `All your conversations with the author (${d.total}, including hidden ones) will be deleted permanently – <b>from the author's database</b> and from this NAS. This is your right to erasure under the GDPR. You can still write to the author later.`
       : `Všechny tvoje konverzace s autorem (${d.total}, i skryté) se smažou natrvalo – <b>z databáze autora</b> i z tohoto NASu. Je to tvoje právo na výmaz podle GDPR. Autorovi můžeš i potom kdykoli znovu napsat.`,
    en ? "Delete all" : "Smazat vše", async () => { await api("/api/feedback/erase", { method: "POST", body: {} }); toast(en ? "All messages deleted" : "Všechny zprávy smazány"); setTimeout(() => feedbackDialog("inbox"), 50); });
  $("#fbSend").onclick = async () => {
    const text = $("#fbText").value.trim();
    if (text.length < 3) { $("#fbErr").textContent = en ? "Write a message first." : "Nejdřív napiš zprávu."; return; }
    $("#fbSend").disabled = true; $("#fbErr").textContent = "";
    try {
      const r = await api("/api/feedback", { method: "POST", body: { text, contact: $("#fbContact").value.trim(), info: $("#fbInfo").checked, diag: $("#fbDiag").checked } });
      toast(en ? "Message sent – thank you!" : "Zpráva odeslána – díky!");
      if (r.diag_error) toast((en ? "The diagnostics could not be attached: " : "Diagnostiku se nepodařilo přiložit: ") + r.diag_error, true);
      feedbackDialog("inbox");
    } catch (e) { $("#fbErr").textContent = e.message; $("#fbSend").disabled = false; }
  };
}
// Přiložit diagnostiku: vypnuté, dokud ho uživatel nezaškrtne; „Co se odešle?“ ukáže přesně ten text, který odejde
function fbDiagHtml() {
  return `<label class="check" style="margin-top:8px" data-noi18n><input type="checkbox" id="fbDiag"> ${tr("Přiložit diagnostiku – stav disků, záloh a chyby z logů (pomůže autorovi najít problém)", "Attach diagnostics – disk and backup status and errors from the logs (helps the author find the problem)")}</label>
    <div class="fb-diag" data-noi18n><button type="button" class="btn sm ghost" id="fbDiagShow">${tr("Co se odešle?", "What will be sent?")}</button>
    <div class="hidden" id="fbDiagBox"><p class="muted" style="margin:8px 0 6px">${tr("Adresy, název NASu, jména uživatelů, sériová čísla, klíče a hesla jsou nahrazené. Jména souborů se neposílají. Na serveru autora se diagnostika sama smaže po 30 dnech (se zprávou i dřív).", "Addresses, the NAS name, user names, serial numbers, keys and passwords are replaced. File names are not sent. On the author's server the diagnostics are deleted automatically after 30 days (with the message even sooner).")} <span id="fbDiagSize"></span></p><pre class="log fb-diag-pre" id="fbDiagPre"></pre></div></div>`;
}
function fbDiagBind(box) {
  const btn = $("#fbDiagShow", box);
  if (!btn) return;
  btn.onclick = async () => {
    const b = $("#fbDiagBox", box);
    if (!b.classList.contains("hidden")) { b.classList.add("hidden"); return; }
    b.classList.remove("hidden"); $("#fbDiagPre", box).textContent = tr("Sestavuji…", "Building…");
    try {
      const r = await api("/api/feedback/diag");
      $("#fbDiagPre", box).textContent = r.text;
      $("#fbDiagSize", box).textContent = "(" + bytes(r.size) + tr(", komprimovaně méně", ", less when compressed") + ")";
    } catch (e) { $("#fbDiagPre", box).textContent = e.message; }
  };
}
async function feedbackThread(id) {
  const box = modal(`<h2>💬 Zpráva autorovi</h2><div class="empty">Načítám…</div>`, true);
  const back = () => feedbackDialog("inbox");
  let d;
  try { d = await api("/api/feedback/" + encodeURIComponent(id)); }
  catch (e) { box.innerHTML = `<h2>💬 Zpráva autorovi</h2><div class="err">${esc(e.message)}</div><div class="modal-actions"><button class="btn" id="fbBack">Zpět</button></div>`; $("#fbBack").onclick = back; return; }
  const en = LANG === "en";
  box.innerHTML = `<h2>💬 Zpráva autorovi</h2>
    <div class="fb-chat">${d.messages.map(m => `<div class="fb-msg ${m.sender === "author" ? "author" : "me"}"><div class="fb-who">${m.sender === "author" ? (en ? "Holbox NAS author" : "Autor Holbox NAS") : (en ? "You" : "Ty")} · ${dt(m.t / 1000)}</div><div class="fb-text" data-noi18n>${esc(m.text)}</div></div>`).join("")}</div>
    ${d.closed ? `<p class="muted">Autor tuto konverzaci uzavřel. Novou zprávou ji znovu otevřeš.</p>` : ""}
    <label style="margin-top:12px">Odpovědět<textarea id="fbText" rows="4" maxlength="4000"></textarea></label>
    ${fbDiagHtml()}
    <div class="err" id="fbErr"></div>
    <div class="modal-actions"><button class="btn" id="fbHide" title="Skryje konverzaci jen v tomto NASu – u autora zůstane; když odpoví, zase se objeví">Skrýt ze seznamu</button><button class="btn danger" id="fbForget" title="Smaže konverzaci natrvalo i z databáze autora Holbox NAS (právo na výmaz – GDPR)">🗑 Smazat i z databáze autora (GDPR)</button><span class="spacer"></span><button class="btn" id="fbBack">Zpět</button><button class="btn primary" id="fbSend">Odeslat</button></div>`;
  const chat = $(".fb-chat", box); chat.scrollTop = chat.scrollHeight;
  fbDiagBind(box);
  api("/api/me").then(me => setFb(me.fb_unread)).catch(() => { });      // otevřením se odpověď označí jako přečtená
  $("#fbBack").onclick = back;
  $("#fbHide").onclick = async () => { await api("/api/feedback/" + encodeURIComponent(id) + "?scope=hide", { method: "DELETE" }).catch(() => { }); feedbackDialog("inbox"); };
  $("#fbForget").onclick = () => confirmBox(en ? "Delete conversation" : "Smazat konverzaci",
    en ? "The conversation will be deleted permanently – <b>from the author's database</b> on the Holbox NAS server and from this NAS. This is your right to erasure under the GDPR; the author will no longer see it."
       : "Konverzace se smaže natrvalo – <b>z databáze autora</b> na serveru Holbox NAS i z tohoto NASu. Je to tvoje právo na výmaz podle GDPR; autor ji už neuvidí.",
    en ? "Delete" : "Smazat", async () => { await api("/api/feedback/" + encodeURIComponent(id), { method: "DELETE" }); toast(en ? "Conversation deleted" : "Konverzace smazána"); setTimeout(() => feedbackDialog("inbox"), 50); });
  $("#fbSend").onclick = async () => {
    const text = $("#fbText").value.trim();
    if (text.length < 3) { $("#fbErr").textContent = en ? "Write a message first." : "Nejdřív napiš zprávu."; return; }
    $("#fbSend").disabled = true;
    try {
      const r = await api("/api/feedback", { method: "POST", body: { text, thread: id, diag: $("#fbDiag").checked } });
      if (r.diag_error) toast((en ? "The diagnostics could not be attached: " : "Diagnostiku se nepodařilo přiložit: ") + r.diag_error, true);
      feedbackThread(id);
    }
    catch (e) { $("#fbErr").textContent = e.message; $("#fbSend").disabled = false; }
  };
}
async function eventsDialog() {
  let d;
  try { d = await api("/api/events"); } catch (e) { return toast(e.message, true); }
  const icon = { ok: "✔", info: "ℹ", warn: "⚠", bad: "✖" };
  const box = modal(`<h2>Upozornění</h2>
    <div class="ev-list">${d.events.length ? d.events.map(e => `<div class="ev ${esc(e.level)} ${e.read ? "" : "unread"} ${String(e.key || "").startsWith("fb-") ? "ev-link" : ""}" ${String(e.key || "").startsWith("fb-") ? `data-ev-fb="${esc(String(e.key).slice(3))}" title="Otevřít odpověď"` : ""}>
      <span class="ev-ic">${icon[e.level] || "•"}</span>
      <div class="ev-body"><div class="row"><b data-noi18n>${esc(trEvent(e.title))}</b>${e.count > 1 ? `<span class="badge">×${e.count}</span>` : ""}<span class="spacer"></span><span class="muted">${dt(e.t)}</span></div>
        ${e.text ? `<div class="muted" data-noi18n>${esc(trEvent(e.text))}</div>` : ""}</div></div>`).join("")
      : `<div class="empty">${emptyArt("bell", "Žádná upozornění. Sem přijdou chyby disků, změny stavu poolů, výsledky kontrol dat (scrub) a záloh.")}</div>`}</div>
    <div class="modal-actions">${d.events.length ? `<button class="btn danger" id="evClear">Smazat vše</button><span class="spacer"></span>` : ""}<button class="btn primary" data-x>Zavřít</button></div>`, true);
  box.querySelector("[data-x]").onclick = closeModal;
  if (d.unread) api("/api/events/read", { method: "POST", body: {} }).then(() => setBell(0)).catch(() => { });
  $$("[data-ev-fb]", box).forEach(el => el.onclick = () => feedbackThread(el.dataset.evFb));
  const c = $("#evClear");
  if (c) c.onclick = async () => { try { await api("/api/events", { method: "DELETE", body: {} }); setBell(0); closeModal(); toast("Upozornění smazána"); } catch (e) { toast(e.message, true); } };
}

// Import poolu z připojených disků (po přeinstalaci, z jiného NASu, USB disk se zálohou)
async function importDialog() {
  const box = modal(`<h2>Importovat pool</h2><div class="empty">Hledám pooly na discích…</div>`, true);
  const mid = box.dataset.mid;
  let list;
  try { list = await api("/api/pool/importable"); } catch (e) { if (box.dataset.mid !== mid) return; box.innerHTML = `<h2>Importovat pool</h2><div class="err">${esc(e.message)}</div><div class="modal-actions"><button class="btn" data-x>Zavřít</button></div>`; box.querySelector("[data-x]").onclick = closeModal; return; }
  const have = Object.keys(LABELS);
  const devs = p => p.devices.map(x => esc(x.replace("/dev/", ""))).join(", ");
  if (box.dataset.mid !== mid) return;              // mezitím otevřen jiný dialog
  box.innerHTML = `<h2>Importovat pool</h2>
    <p class="muted">Připojí ZFS pool z disků, které tento NAS zatím nepoužívá – např. po přeinstalaci, z jiného NASu nebo USB disk se zálohou. Data zůstanou, nic se nemaže.</p>
    ${list.length ? list.map((p, i) => `<div class="imp-item">
      <div class="row"><b>${esc(p.name)}</b><span class="badge ${healthClass(p.state)}">${esc(healthCz(p.state))}</span><span class="muted">Disky: ${devs(p)}</span></div>
      ${p.status ? `<p class="muted" data-noi18n>${esc(zt(p, "status"))}</p>` : ""}
      ${p.foreign ? `<p class="muted">Pool naposledy používal jiný počítač – import ho převezme.</p>` : ""}
      ${p.ok ? `<div class="row"><label style="flex:1">Název poolu v tomto NASu<input data-imp-name="${i}" value="${esc(p.name)}" maxlength="63"></label>
        <button class="btn primary" data-imp="${i}">Importovat</button></div>
        ${have.includes(p.name) ? `<p class="err">Pool s názvem ${esc(p.name)} už v NASu je – zvol jiný název.</p>` : ""}`
        : `<p class="err">Pool nejde importovat – chybí disky nebo je poškozený. Připoj všechny jeho disky.</p>`}
    </div>`).join("") : `<div class="empty">Na připojených discích nebyl nalezen žádný pool k importu.</div>`}
    <div class="err" id="impErr"></div>
    <div class="modal-actions"><button class="btn" data-x>Zavřít</button></div>`;
  box.querySelector("[data-x]").onclick = closeModal;
  $$("[data-imp]", box).forEach(b => b.onclick = async () => {
    const p = list[b.dataset.imp];
    b.disabled = true; b.textContent = "Importuji…";
    try {
      const r = await api("/api/pool/import", { method: "POST", body: { id: p.id, name: $(`[data-imp-name="${b.dataset.imp}"]`).value.trim() } });
      closeModal(); toast("Pool " + r.name + " importován");
      if (WIZ) return wizDraw();                    // průvodce: krok Úložiště nabídne zálohu nastavení sám
      go("storage");
      if (r.cfg) cfgOffer(r.cfg);
    } catch (e) { $("#impErr").textContent = e.message; b.disabled = false; b.textContent = "Importovat"; }
  });
}

// Obnova nastavení ze zálohy: 1) náhled obsahu, 2) výběr částí, 3) síť se jen předvyplní do formuláře (90s pojistka)
async function upload(path, fd) {
  const r = await fetch(path, { method: "POST", headers: { "X-MiniNAS": "1" }, body: fd });
  let d = {};
  try { d = await r.json(); } catch { }
  if (r.status === 401) { showLogin(); throw new Error("nepřihlášen"); }
  if (!r.ok) throw new Error(d.error || ("HTTP " + r.status));
  return d;
}
// zdroj obnovy: soubor z počítače, nebo záloha na poolu {pool, name, bpw} (heslo správce z doby zálohy)
function restoreForm(src, extra) {
  const fd = new FormData();
  if (src instanceof Blob) fd.append("file", src);
  else { fd.append("src_pool", src.pool); fd.append("src_name", src.name); fd.append("bpw", src.bpw); }
  Object.entries(extra).forEach(([k, v]) => fd.append(k, v));
  return fd;
}
async function restoreDialog(file, pre) {
  let b = pre;
  if (!b) try { b = await upload("/api/settings/restore", restoreForm(file, { dry: "1" })); } catch (e) { return toast(e.message, true); }
  const names = { account: "Účet správce (přihlašovací jméno a heslo ze zálohy)", labels: "Názvy poolů, pozice disků a jazyk",
    shares: "Sdílené složky (SMB/NFS) a jejich oprávnění", snapshots: "Plány automatických snapshotů", smb: "Uživatelé pro sdílení a jejich hesla",
    backup: "Zálohovací úlohy a klíč NASu pro zálohy přes síť",
    telegram: "Upozornění do Telegramu (bot, chat, co posílat)", mail: "Upozornění e-mailem (adresa, heslo aplikace, co posílat)", maint: "Okno údržby (automatický restart po aktualizaci)",
    power: "Plán zapnutí a vypnutí",
    tz: "Časové pásmo",
    ups: "UPS (připojení, kdy NAS vypnout, sdílení s dalšími zařízeními)",
    iscsi: "iSCSI disky – nastavení (počítač, heslo CHAP); data disků jsou v poolu, který se musí naimportovat",
    tls: "HTTPS certifikační autorita NASu (zařízení, která jí věří, zůstanou bez varování)",
    apps: "Aplikace (Home Assistant) – nastavení virtuálního stroje; jeho disk musí být v už naimportovaném poolu",
    net: "Síť a název počítače – jen předvyplní formulář Síť, uložíš ručně" };
  const list = a => a.length ? a.map(esc).join(", ") : "–";
  const box = modal(`<h2>Obnovit nastavení ze zálohy</h2>
    <dl class="kv"><dt>Ze zálohy NASu</dt><dd><b>${esc(b.hostname)}</b></dd><dt>Vytvořena</dt><dd>${esc((b.created || "").replace("T", " "))}</dd>
      <dt>Verze</dt><dd>${esc(b.version)}</dd><dt>Pooly</dt><dd>${list(b.pools)}</dd><dt>Sdílené složky</dt><dd>${list(b.shares)}</dd>
      <dt>Uživatelé</dt><dd>${list(b.users || [])}</dd><dt>Zálohy</dt><dd>${list(b.backups || [])}</dd>
      ${b.telegram ? `<dt>Telegram</dt><dd><span data-noi18n>${b.telegram.bot ? "@" + esc(b.telegram.bot) : "–"}${b.telegram.chat_name ? " → " + esc(b.telegram.chat_name) : ""}</span></dd>` : ""}
      ${b.mail ? `<dt>E-mail</dt><dd><span data-noi18n>${esc(b.mail.user || "–")}${b.mail.to && b.mail.to !== b.mail.user ? " → " + esc(b.mail.to) : ""}</span></dd>` : ""}
      ${b.ups ? `<dt>UPS</dt><dd>${b.ups.enabled ? esc(UPS_MODES[b.ups.mode] || b.ups.mode) : "vypnuto"}</dd>` : ""}
      ${b.timezone ? `<dt>Časové pásmo</dt><dd data-noi18n>${esc(b.timezone)}</dd>` : ""}
      ${b.maint ? `<dt>Okno údržby</dt><dd>${b.maint.enabled ? esc(maintText(b.maint)) : "vypnuto"}</dd>` : ""}</dl>
    ${b.pools_missing.length ? `<p class="err">Na tomto NASu chybí pool: <b>${list(b.pools_missing)}</b>. Sdílené složky a snapshoty na něm se uloží, ale začnou fungovat až po připojení poolu.</p>` : ""}
    ${b.shares_missing.length && !b.pools_missing.length ? `<p class="err">Složka pro sdílení chybí: <b>${list(b.shares_missing)}</b> – sdílení se uloží, ale nebude aktivní.</p>` : ""}
    <p>Co obnovit (stávající nastavení vybraných částí se přepíše):</p>
    ${Object.keys(names).filter(k => b.available[k] && !(k === "net" && WIZ)).map(k => `<label class="check"><input type="checkbox" data-part="${k}" ${k === "net" ? "" : "checked"}> ${names[k]}</label>`).join("")}
    <label style="max-width:320px">Heslo správce tohoto NASu<input type="password" id="rPw" autocomplete="current-password"></label>
    <div class="err" id="rErr"></div>
    <div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn danger solid" id="rOk">Obnovit</button></div>`, true);
  box.querySelector("[data-x]").onclick = closeModal;
  box.querySelector("#rOk").onclick = async () => {
    const parts = $$("[data-part]", box).filter(c => c.checked).map(c => c.dataset.part);
    if (!parts.length) return $("#rErr").textContent = "Vyber, co obnovit";
    if (!$("#rPw").value) { $("#rPw").focus(); return $("#rErr").textContent = tr("Zadej heslo správce", "Enter the administrator password"); }
    const f2 = restoreForm(file, { parts: parts.join(","), password: $("#rPw").value });
    $("#rOk").disabled = true;
    try {
      const r = await upload("/api/settings/restore", f2);
      closeModal();
      if (parts.includes("tls") && !r.net) return setTimeout(() => location.reload(), 1500);   // nový certifikát webu
      if (parts.includes("labels") && !r.net) return location.reload();   // jazyk / názvy poolů – načíst web znovu
      await loadLabels(); await pages.settings();
      if (r.net && $("#nHost")) {
        $("#nHost").value = r.net.hostname || $("#nHost").value;
        const m = $(`input[name=nMode][value=${r.net.mode}]`); if (m) { m.checked = true; m.dispatchEvent(new Event("change")); }
        if (r.net.mode === "static") { $("#nAddr").value = r.net.address; $("#nGw").value = r.net.gateway; }
        $("#nDns1").value = r.net.dns[0] || ""; $("#nDns2").value = r.net.dns[1] || "";
        $("#nHost").scrollIntoView({ behavior: "smooth", block: "center" });
        toast("Nastavení obnoveno. Síť ze zálohy je předvyplněná – zkontroluj ji a klikni Uložit síť.");
      } else toast("Nastavení obnoveno");
    } catch (e) { $("#rErr").textContent = e.message; $("#rOk").disabled = false; }
  };
}

// ------------------------------------------------------------ záloha nastavení na poolech (1.69.0)
const cfgWho = x => `<span data-noi18n><b>${esc(x.hostname || "?")}</b> · ${dt(x.t)} · Holbox ${esc(x.version || "")}</span>`;
// po importu poolu se zálohou nastavení (mimo průvodce)
function cfgOffer(x) {
  confirmBox("Na poolu je záloha nastavení", `<span>Na poolu</span> <b data-noi18n>${esc(PL(x.pool))}</b> <span>je záloha nastavení Holboxu:</span> ${cfgWho(x)}.
    <span>Můžeš z ní vrátit sdílené složky, uživatele, plány snapshotů, zálohy a další nastavení – vybereš, co obnovit.</span>`,
    "Obnovit nastavení…", async () => { setTimeout(() => poolRestore(x), 50); });
}
async function poolRestore(x) {
  const box = modal(`<h2>Obnovit nastavení z poolu</h2>
    <dl class="kv"><dt>Pool</dt><dd data-noi18n>${esc(PL(x.pool))}</dd><dt>Ze zálohy NASu</dt><dd data-noi18n><b>${esc(x.hostname || "?")}</b></dd>
      <dt>Vytvořena</dt><dd data-noi18n>${dt(x.t)}</dd><dt>Verze</dt><dd data-noi18n>${esc(x.version || "")}</dd>
      ${(x.shares || []).length ? `<dt>Sdílené složky</dt><dd data-noi18n>${x.shares.map(esc).join(", ")}</dd>` : ""}</dl>
    <p class="muted">Záloha je zašifrovaná heslem správce, které platilo v době zálohy.</p>
    <label style="max-width:320px">Heslo správce ze zálohy<input type="password" id="cpPw" autocomplete="new-password"></label>
    <div class="err" id="cpErr"></div>
    <div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="cpOk">Pokračovat</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#cpPw").addEventListener("keydown", e => { if (e.key === "Enter") $("#cpOk").click(); });
  $("#cpOk").onclick = async () => {
    const src = { pool: x.pool, name: x.name, bpw: $("#cpPw").value };
    if (!src.bpw) { $("#cpPw").focus(); return $("#cpErr").textContent = tr("Zadej heslo správce ze zálohy", "Enter the administrator password from the backup"); }
    $("#cpOk").disabled = true; $("#cpOk").textContent = tr("Otevírám…", "Opening…");
    try { const b = await upload("/api/settings/restore", restoreForm(src, { dry: "1" })); restoreDialog(src, b); }
    catch (e) { if (!$("#cpErr")) return; $("#cpErr").textContent = e.message; $("#cpOk").disabled = false; $("#cpOk").textContent = tr("Pokračovat", "Continue"); }
  };
}
// nalezené zálohy, které nejsou shodné se současným nastavením (nejnovější z každého poolu)
function cfgCandidates(r) {
  const seen = new Set(), done = new Set([...(r.accept || []), ...(r.saved || [])]);   // o poolu už je rozhodnuto / ukládá se na něj
  return r.items.filter(x => !x.bad && !x.current && !done.has(x.pool) && !seen.has(x.pool) && seen.add(x.pool));
}
async function cfgAccept(pool) {
  await api("/api/cfgpool/accept", { method: "POST", body: { pool } });
}
async function cfgCardLoad() {
  const el = $("#cfgCard"); if (!el) return;
  let r;
  try { r = await api("/api/cfgpool"); } catch (e) { if ($("#cfgCard")) $("#cfgCard").innerHTML = `<h2>Záloha nastavení na poolech</h2><div class="err">${esc(e.message)}</div>`; return; }
  if (!$("#cfgCard")) return;
  const held = Object.entries(r.held || {}), items = r.items.filter(x => !x.bad);
  el.innerHTML = `<div class="card-head"><h2>Záloha nastavení na poolech</h2>${r.key ? `<button class="btn sm" id="cfgSave">Uložit teď</button>` : ""}</div>
    <p class="muted">Po každé změně nastavení uloží Holbox zašifrovanou zálohu na všechny pooly (poslední 3). Když odejde systémový disk nebo Holbox přeinstaluješ, připoj pool a nastavení obnov tady nebo v průvodci prvním spuštěním. Zálohu otevře heslo správce, které platilo v době zálohy.</p>
    ${r.key ? `<p><span>Naposledy uloženo:</span> <b data-noi18n>${r.last_t ? dt(r.last_t) : "–"}</b> · <span>na poolech:</span> <b data-noi18n>${r.saved.length ? r.saved.map(p => esc(PL(p))).join(", ") : "–"}</b></p>`
      : `<div class="notice"><span>Zálohy šifruje heslo správce – začnou po příštím přihlášení, nebo hned, když ho zadáš:</span>
          <div class="row" style="margin-top:8px"><input type="password" id="cfgPw" autocomplete="current-password" placeholder="Heslo správce" style="max-width:260px"><button class="btn sm primary" id="cfgKey">Začít ukládat</button></div></div>`}
    ${Object.entries(r.errors || {}).map(([p, e]) => `<p class="err"><b data-noi18n>${esc(PL(p))}:</b> <span>${esc(e)}</span></p>`).join("")}
    ${held.map(([p, h]) => `<div class="notice"><b data-noi18n>${esc(PL(p))}:</b> <span>${h.why === "foreign" ? "na poolu je záloha nastavení z jiného Holboxu" : "na poolu je záloha nastavení se změnami, které současné nastavení nemá"}</span> <span data-noi18n>(${esc(h.hostname || "?")}, ${dt(h.t)})</span>. <span>Dokud se nerozhodneš, Holbox sem zálohy neukládá.</span>
        <div class="row" style="margin-top:6px"><button class="btn sm primary" data-cfg-held="${esc(p)}">Obnovit nastavení…</button><button class="btn sm" data-cfg-acc="${esc(p)}">Nepoužít a ukládat sem</button></div></div>`).join("")}
    ${items.length ? `<details><summary>Zálohy na poolech (<span data-noi18n>${items.length}</span>)</summary>
      ${[...new Set(items.map(x => x.pool))].map(pool => {
        const mine = items.filter(x => x.pool === pool);
        return `<div style="margin:10px 0 4px"><b data-noi18n>${esc(PL(pool))}</b></div>` + mine.slice(0, 5).map(x => `<div class="row" style="flex-wrap:nowrap;gap:10px;padding:5px 0;border-top:1px solid var(--line)">
          <span style="flex:1;min-width:0">${cfgWho(x)}${x.same ? "" : ` <span class="badge warn">jiný Holbox</span>`}</span>
          ${x.current ? `<span class="badge ok">shodná se současným</span>` : `<button class="btn sm" data-cfg-res="${items.indexOf(x)}">Obnovit…</button>`}</div>`).join("")
          + (mine.length > 5 ? `<p class="muted" style="margin:4px 0">+ <span data-noi18n>${mine.length - 5}</span> <span>starších</span></p>` : "");
      }).join("")}</details>` : ""}`;
  $("#cfgKey")?.addEventListener("click", async e => {
    e.target.disabled = true;
    try { const s = await api("/api/cfgpool/key", { method: "POST", body: { password: $("#cfgPw").value } }); toast(s.saved.length ? tr("Záloha nastavení uložena na pooly", "Settings backup saved to pools") : tr("Žádný pool pro uložení", "No pool to save to")); cfgCardLoad(); }
    catch (er) { toast(er.message, true); e.target.disabled = false; }
  });
  $("#cfgSave")?.addEventListener("click", async e => {
    e.target.disabled = true;
    try { const s = await api("/api/cfgpool/save", { method: "POST", body: {} }); toast(s.saved.length ? tr("Záloha nastavení uložena na pooly", "Settings backup saved to pools") : tr("Žádný pool pro uložení", "No pool to save to")); }
    catch (er) { toast(er.message, true); }
    cfgCardLoad();
  });
  $$("[data-cfg-res]", el).forEach(b => b.onclick = () => poolRestore(items[b.dataset.cfgRes]));
  $$("[data-cfg-held]", el).forEach(b => b.onclick = () => { const x = items.find(i => i.pool === b.dataset.cfgHeld); if (x) poolRestore(x); });
  $$("[data-cfg-acc]", el).forEach(b => b.onclick = () => confirmBox("Nepoužít zálohu na poolu",
    "Holbox začne na pool ukládat zálohy současného nastavení. Starší zálohy na poolu postupně nahradí (drží se poslední 3).", "Nepoužít a ukládat sem",
    async () => { await cfgAccept(b.dataset.cfgAcc); cfgCardLoad(); }));
}

// ------------------------------------------------------------ iSCSI disky (pro Windows)
pages.iscsi = async quiet => {
  const r = await api("/api/iscsi");
  if (quiet && $("#isList")) { $("#isList").innerHTML = iscsiCards(r); iscsiBind(r); return; }
  const over = r.pools.filter(p => p.over);
  main().innerHTML = `<h1>iSCSI disky</h1><p class="sub">Síťový disk pro Windows – v počítači se tváří jako vlastní disk (písmeno jednotky, NTFS)</p>
    <div class="card"><div class="card-head"><h2>Disky</h2><button class="btn primary" id="isNew" ${r.pools.length ? "" : "disabled title='Nejdřív vytvoř pool'"}>+ Nový iSCSI disk</button></div>
      <p class="muted" style="margin-top:0">Hodí se pro programy, které chtějí „opravdový“ disk (hry, zálohovací programy, virtuální stroje). Na rozdíl od sdílené složky ho používá
        <b>jen jeden počítač</b> – dva počítače na jednom disku by data rozbily, proto NAS pustí jen ten nastavený. Místo se v poolu zabírá podle toho, kolik je na disku dat (tenké přidělení).</p>
      ${over.map(p => `<p class="err"><b data-noi18n>${esc(p.label)}:</b> <span>tenké disky můžou dohromady narůst o</span> <b data-noi18n>${bytes(p.thin_reserve)}</b><span>, ale v poolu je volných jen</span> <b data-noi18n>${bytes(p.avail)}</b><span>. Když se pool zaplní, Windows na disky nezapíše – sleduj místo nebo pool rozšiř.</span></p>`).join("")}
      <div id="isList">${iscsiCards(r)}</div></div>`;
  $("#isNew").onclick = () => iscsiNew(r);
  iscsiBind(r);
};
function iscsiCards(r) {
  if (!r.disks.length) return `<div class="empty">${emptyArt("drive", "Zatím žádný iSCSI disk.")}</div>`;
  return r.disks.map(d => {
    const st = !d.pool_ok || !d.exists ? ["bad", "chybí pool"] : !d.enabled ? ["", "vypnutý"] : d.sessions.length ? ["ok", "připojený"] : ["warn", "nepřipojený"];
    const pct = d.size ? Math.min(100, Math.round(d.used / d.size * 100)) : 0;
    return `<div class="card is-disk"><div class="card-head"><h2 data-noi18n>${esc(d.name)}</h2>
        <div class="row"><span class="badge">${d.thin ? "tenké přidělení" : "plné přidělení"}</span><span class="badge ${st[0]}">${st[1]}</span></div></div>
      <div class="is-grid"><dl class="kv"><dt>Velikost</dt><dd><b>${bytes(d.size || 0)}</b></dd>
          <dt>Zabírá v poolu</dt><dd>${bytes(d.used || 0)} <span class="muted">(${pct} %)</span></dd>
          <dt>Pool</dt><dd>${esc(PL(d.pool))}</dd>
          <dt>Počítač</dt><dd data-noi18n>${esc(d.initiator.startsWith(r.win_iqn) ? d.initiator.slice(r.win_iqn.length) : d.initiator)}</dd>
          ${d.sessions.length ? `<dt>Připojený z</dt><dd data-noi18n>${d.sessions.map(esc).join(", ")}</dd>` : ""}</dl>
        <div class="bar"><span style="width:${pct}%"></span></div></div>
      <div class="row is-acts">
        <button class="btn sm primary" data-is="guide" data-n="${esc(d.name)}">Jak připojit ve Windows</button>
        <button class="btn sm" data-is="grow" data-n="${esc(d.name)}" ${d.exists ? "" : "disabled"}>Zvětšit…</button>
        <button class="btn sm" data-is="pc" data-n="${esc(d.name)}">Změnit počítač…</button>
        <button class="btn sm" data-is="restore" data-n="${esc(d.name)}" ${d.exists ? "" : "disabled"}>Obnovit ze zálohy…</button>
        <button class="btn sm ghost" data-is="secret" data-n="${esc(d.name)}">Nové heslo CHAP</button>
        <button class="btn sm ghost" data-is="toggle" data-n="${esc(d.name)}">${d.enabled ? "Vypnout disk" : "Zapnout disk"}</button>
        ${d.enabled ? "" : `<button class="btn sm danger" data-is="del" data-n="${esc(d.name)}">Smazat…</button>`}
      </div></div>`;
  }).join("");
}
function iscsiBind(r) {
  const edit = (n, body, msg) => act(async () => { await api(`/api/iscsi/${n}`, { method: "POST", body }); pages.iscsi(); }, msg);
  $$("[data-is]").forEach(b => b.onclick = () => {
    const d = r.disks.find(x => x.name === b.dataset.n), n = encodeURIComponent(d.name);
    const a = b.dataset.is;
    if (a === "guide") iscsiGuide(r, d);
    if (a === "restore") volRestoreDialog(`${d.pool}/iscsi-${d.name}`, "iSCSI " + d.name);
    if (a === "grow") {
      const cur = Math.ceil(d.size / 1e9);
      const box = modal(`<h2>Zvětšit disk ${esc(d.name)}</h2><label>Nová velikost (GB)<input id="isSize" type="number" min="${cur + 1}" value="${cur * 2}"></label>
        <p class="muted">Jde jen zvětšit. Ve Windows pak v <b>Správě disků</b> klikni na oddíl pravým tlačítkem → <b>Rozšířit svazek…</b>.</p>
        <div class="err" id="isErr"></div><div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="isOk">Zvětšit</button></div>`);
      box.querySelector("[data-x]").onclick = closeModal;
      $("#isOk").onclick = async () => { try { await api(`/api/iscsi/${n}`, { method: "POST", body: { size_gb: +$("#isSize").value } }); closeModal(); toast("Disk zvětšen"); pages.iscsi(); } catch (e) { $("#isErr").textContent = e.message; } };
    }
    if (a === "pc") {
      const box = modal(`<h2>Počítač pro disk ${esc(d.name)}</h2>${iscsiPcFields(r, d.initiator)}
        <p class="muted">Připojit se smí jen tento počítač. Starý počítač disk ztratí – nejdřív ho v něm odpoj.</p>
        <div class="err" id="isErr"></div><div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="isOk">Uložit</button></div>`);
      box.querySelector("[data-x]").onclick = closeModal;
      $("#isOk").onclick = async () => { try { await api(`/api/iscsi/${n}`, { method: "POST", body: iscsiPcBody() }); closeModal(); toast("Počítač uložen"); pages.iscsi(); } catch (e) { $("#isErr").textContent = e.message; } };
    }
    if (a === "secret") confirmBox("Nové heslo CHAP", "Vytvoří se nové heslo. Windows se s ním musí připojit znovu (Odpojit → Připojit s novým heslem).", "Vytvořit", () => edit(n, { new_secret: true }, "Nové heslo vytvořeno"));
    if (a === "toggle") d.enabled
      ? confirmBox("Vypnout iSCSI disk", `Windows disk <b>${esc(d.name)}</b> okamžitě ztratí. Nejdřív v něm zavři programy, které na disk zapisují. Data na NASu zůstanou.`, "Vypnout disk", () => edit(n, { enabled: false }, "Disk vypnut"))
      : edit(n, { enabled: true }, "Disk zapnut");
    if (a === "del") confirmBox("Smazat iSCSI disk", `Disk <b>${esc(d.name)}</b> a <b>všechna data na něm</b> se nevratně smažou.`, "Smazat",
      async v => { await api(`/api/iscsi/${n}`, { method: "DELETE", body: { confirm: v } }); toast("Disk smazán"); }, d.name);
  });
}
function iscsiPcFields(r, iqn) {
  const win = !iqn || iqn.startsWith(r.win_iqn);
  return `<label>Název počítače s Windows<input id="isPc" value="${esc(win && iqn ? iqn.slice(r.win_iqn.length) : "")}" placeholder="např. pavel-pc" autocomplete="off"></label>
    <p class="muted" style="margin:4px 0 0">Ve Windows: spusť <code>iscsicpl</code> → záložka <b>Konfigurace</b> → <b>Název iniciátoru</b> – je to <code data-noi18n>${esc(r.win_iqn)}</code> + název počítače (část za dvojtečkou opiš sem).</p>
    <details class="help" ${win ? "" : "open"}><summary>Jiný systém (Linux, macOS, VMware) – celý IQN</summary><label>IQN iniciátoru<input id="isIqn" value="${esc(win ? "" : iqn || "")}" placeholder="iqn.1993-08.org.debian:01:abc123"></label></details>`;
}
function iscsiPcBody() { const iqn = $("#isIqn").value.trim(); return iqn ? { initiator: iqn } : { pc: $("#isPc").value.trim() }; }
function iscsiNew(r) {
  const box = modal(`<h2>Nový iSCSI disk</h2>
    <div class="form-grid"><label>Název disku<input id="isName" placeholder="např. hry" maxlength="31" autocomplete="off"></label>
      <label>Pool<select id="isPool">${r.pools.map(p => `<option value="${esc(p.name)}">${esc(p.label)} – volno ${bytes(p.avail)}</option>`).join("")}</select></label>
      <label>Velikost (GB)<input id="isSize" type="number" min="1" value="500"></label>
      <label class="check" style="align-self:end"><input type="checkbox" id="isThin" checked> Tenké přidělení (doporučeno)</label>
      <p class="muted full" style="margin:0"><b>Tenké přidělení:</b> Windows uvidí celou velikost, ale v poolu se zabírá jen tolik, kolik je na disku dat – smazané soubory místo zase vrátí.
        <b>Plné:</b> celá velikost se v poolu hned zarezervuje (jistota, že se disk nikdy nezaplní kvůli poolu).</p>
      <div class="full">${iscsiPcFields(r, "")}</div></div>
    <div class="err" id="isErr"></div><div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="isOk">Vytvořit</button></div>`, true);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#isOk").onclick = async (ev, again) => {
    const body = { name: $("#isName").value.trim().toLowerCase(), pool: $("#isPool").value, size_gb: +$("#isSize").value, thin: $("#isThin").checked, ...iscsiPcBody(), same_pc_ok: !!again };
    $("#isOk").disabled = true;
    try {
      await api("/api/iscsi", { method: "POST", body });
      closeModal(); toast("iSCSI disk vytvořen"); await pages.iscsi();
      const r2 = await api("/api/iscsi"); const d = r2.disks.find(x => x.name === body.name); if (d) iscsiGuide(r2, d);
    } catch (e) {
      $("#isOk").disabled = false;
      if (/už jeden iSCSI disk má/.test(e.message) && !again) { $("#isErr").innerHTML = esc(e.message) + ` <button class="btn sm" id="isAgain">Ano, přidat další</button>`; $("#isAgain").onclick = () => $("#isOk").onclick(null, true); }
      else $("#isErr").textContent = e.message;
    }
  };
}
function iscsiGuide(r, d) {
  const cp = (v, id) => `<span class="is-copy"><code data-noi18n id="${id}">${esc(v)}</code><button class="btn sm ghost" data-copy="${id}">Kopírovat</button></span>`;
  const box = modal(`<h2>Připojení disku ${esc(d.name)} ve Windows</h2>
    <dl class="kv"><dt>Adresa NASu</dt><dd>${cp(r.ip, "gIp")}</dd><dt>Cíl (IQN)</dt><dd>${cp(d.target, "gT")}</dd>
      <dt>CHAP jméno</dt><dd>${cp(d.chap_user, "gU")}</dd><dt>CHAP heslo</dt><dd>${cp(d.chap_secret, "gS")}</dd></dl>
    <ol class="is-steps">
      <li>Ve Windows spusť <b>Iniciátor iSCSI</b> (Start → napiš <code>iscsicpl</code>). Na dotaz, zda spustit službu, odpověz <b>Ano</b>.</li>
      <li>Záložka <b>Zjišťování</b> → <b>Zjistit portál…</b> → zadej adresu NASu (port 3260) → OK.</li>
      <li>Záložka <b>Cíle</b> → vyber cíl končící na <b data-noi18n>.${esc(d.name)}</b> → <b>Připojit</b> → zaškrtni <i>Přidat do seznamu oblíbených cílů</i> (po restartu se připojí sám) → <b>Upřesnit…</b>.</li>
      <li>Zaškrtni <b>Povolit přihlášení CHAP</b>. <b>Název</b> nech (je to název iniciátoru), do <b>Tajný klíč cíle</b> vlož CHAP heslo → OK → OK.</li>
      <li>Otevři <b>Správu disků</b> (pravým na Start). Nový disk inicializuj (<b>GPT</b>) → pravým na volné místo → <b>Nový jednoduchý svazek…</b> → NTFS, písmeno jednotky.</li>
    </ol>
    <p class="muted">Disk připoj jen v tomto počítači. Odpojení: v Iniciátoru iSCSI → Cíle → Odpojit (a odebrat z Oblíbených cílů).</p>
    <div class="modal-actions"><button class="btn primary" data-x>Hotovo</button></div>`, true);
  box.querySelector("[data-x]").onclick = closeModal;
  $$("[data-copy]", box).forEach(b => b.onclick = () => { navigator.clipboard?.writeText($("#" + b.dataset.copy).textContent).then(() => toast("Zkopírováno"), () => toast("Kopírování nejde – označ text ručně", true)); });
}

// ------------------------------------------------------------ UPS (NUT)
const UPS_STATE = { ol: ["ok", "na síti"], ob: ["bad", "na baterii"], lb: ["bad", "slabá baterie"], nocomm: ["warn", "bez spojení"] };
const UPS_MODES = { usb: "UPS na USB", snmp: "Síťová karta UPS (SNMP)", remote: "Jiný server UPS (NUT)", test: "Zkušební UPS" };
const upsLeft = t => { const s = Math.max(0, Math.round(t - srvNow())); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
const upsBat = u => [u.charge != null ? `baterie ${Math.round(u.charge)} %` : "", u.runtime != null ? `~${Math.max(1, Math.round(u.runtime / 60))} min` : ""].filter(Boolean).join(" · ");
const numCz = (x, d = 0) => LANG === "en" ? x.toFixed(d) : x.toFixed(d).replace(".", ",");
let UPS_EDIT = null;          // rozpracovaný formulář (obnovuje se jen stav, ne formulář)
function upsStatusCard(r) {
  const c = r.conf, u = r.status;
  if (!c.enabled) return `<div class="card ups-hero"><div class="ups-ico off">🔋</div><div class="ups-hero-txt"><h2>UPS není zapnutá</h2>
      <p class="muted">NAS při výpadku proudu prostě zhasne – zápis na disky se přeruší a virtuální stroje spadnou. S UPS se NAS včas a řádně vypne.</p></div>
      <span class="badge">VYPNUTO</span></div>`;
  const [cls, label] = UPS_STATE[u?.state || "nocomm"];
  const pct = u?.charge != null ? Math.round(u.charge) : null;
  const kv = (k, v) => v != null && v !== "" ? `<dt>${k}</dt><dd>${v}</dd>` : "";
  const since = u?.onbatt_since ? Math.round(srvNow() - u.onbatt_since) : null;
  return `<div class="card ups-hero ${cls}">
      <div class="ring ${pct == null ? "" : pct <= 30 ? "bad" : pct <= 60 ? "warn" : ""}" style="--p:${pct ?? 0}"><div>${pct == null ? "–" : pct + " %"}<small>baterie</small></div></div>
      <div class="ups-hero-txt"><h2><span class="dot ${cls}"></span> ${u?.state === "ol" ? "Na síti" : u?.state === "ob" ? "Výpadek proudu – běží na baterii" : u?.state === "lb" ? "Slabá baterie – NAS se vypíná" : "Bez spojení s UPS"}</h2>
        <p class="muted"><span data-noi18n>${esc(u?.model || "")}</span>${u?.model ? " · " : ""}${esc(UPS_MODES[c.mode] || "")}${c.mode === "remote" ? ` <span data-noi18n>(${esc(c.remote.host)})</span>` : ""}</p>
        ${u?.state === "ob" ? `<p class="ups-alert">${u.shutdown_at ? `NAS se řádně vypne za <b data-noi18n>${upsLeft(u.shutdown_at)}</b>, pokud se proud nevrátí.` : "NAS se vypne, až UPS ohlásí slabou baterii."}${since != null ? ` Na baterii ${dur(since)}.` : ""}</p>` : ""}
        ${u?.state === "nocomm" ? `<p class="ups-alert warn">NAS teď nepozná výpadek proudu. ${c.mode === "remote" ? "Zkontroluj, že server UPS běží a že sedí adresa, jméno a heslo." : c.mode === "snmp" ? "Zkontroluj síťovou kartu UPS." : "Zkontroluj USB kabel mezi UPS a NASem."}</p>` : ""}
        ${u?.replace ? `<p class="ups-alert warn">UPS hlásí opotřebovanou baterii – vyměň ji.</p>` : ""}</div>
      <dl class="kv ups-kv">${kv("Vydrží", u?.runtime != null ? `~${Math.max(1, Math.round(u.runtime / 60))} min` : null)}
        ${kv("Zatížení", u?.load != null ? `${Math.round(u.load)} %${u.power ? ` <span class="muted" data-noi18n>(~${Math.round(u.load * u.power / 100)} W / ${Math.round(u.power)} W)</span>` : ""}` : null)}
        ${kv("Napětí sítě", u?.in_v != null ? `<span data-noi18n>${numCz(u.in_v)} V</span>` : null)}
        ${kv("Nabíjí se", u?.charging ? "ano" : null)}${kv("Baterie z", u?.battery_date ? `<span data-noi18n>${esc(u.battery_date)}</span>` : null)}
        ${kv("Poslední test", u?.test ? `<span data-noi18n>${esc(u.test)}</span>` : null)}</dl>
    </div>
    ${c.mode !== "remote" && u?.state && u.state !== "nocomm" ? `<div class="row ups-cmds">
      ${r.cmds.includes("test.battery.start.quick") ? `<button class="btn sm" data-ucmd="test.battery.start.quick" title="UPS na chvíli přejde na baterii a ověří ji (NAS běží dál)">Rychlý test baterie</button>` : ""}
      ${u.beeper && r.cmds.includes(u.beeper === "enabled" ? "beeper.disable" : "beeper.enable") ? `<button class="btn sm ghost" data-ucmd="${u.beeper === "enabled" ? "beeper.disable" : "beeper.enable"}">${u.beeper === "enabled" ? "Vypnout pípání UPS" : "Zapnout pípání UPS"}</button>` : ""}
      ${c.mode === "test" ? `<span class="muted">Simulace:</span><button class="btn sm" data-usim="ob">Výpadek proudu</button><button class="btn sm" data-usim="ol">Proud zpět</button><button class="btn sm danger" data-usim="lb">Slabá baterie (vypne NAS!)</button>` : ""}
    </div>` : ""}`;
}
function upsBindStatus(r) {
  $$("[data-ucmd]").forEach(b => b.onclick = () => act(() => api("/api/ups/cmd", { method: "POST", body: { cmd: b.dataset.ucmd } }), "Příkaz odeslán do UPS"));
  $$("[data-usim]").forEach(b => b.onclick = () => {
    const go = () => act(async () => { await api("/api/ups/sim", { method: "POST", body: { state: b.dataset.usim } }); setTimeout(() => render(true), 1500); }, "Simulace spuštěna");
    if (b.dataset.usim === "lb") confirmBox("Simulovat slabou baterii", "NAS se opravdu <b>řádně vypne</b> (jako při vybití baterie). Zapnout ho pak musíš ručně.", "Simulovat", go);
    else go();
  });
}
pages.ups = async quiet => {
  const r = await api("/api/ups");
  if (quiet && $("#upsStatus")) { $("#upsStatus").innerHTML = upsStatusCard(r); upsBindStatus(r); if ($("#upsClients")) $("#upsClients").innerHTML = upsClients(r); return; }
  const c = r.conf;
  UPS_EDIT = JSON.parse(JSON.stringify(c));
  const modes = ["usb", "snmp", "remote", ...(r.test ? ["test"] : [])];
  const MODE_DESC = { usb: "Eaton, APC, CyberPower… připojená USB kabelem k NASu", snmp: "Dražší UPS se síťovou kartou (Eaton Network-M2, APC NMC)",
    remote: "UPS hlídá jiné zařízení – Synology, TrueNAS, Proxmox, jiný Holbox NAS", test: "Simulovaná UPS pro zkoušení (jen zkušební NAS)" };
  const MODE_ICON = { usb: "🔌", snmp: "🌐", remote: "🖧", test: "🧪" };
  const usbList = r.usb.length ? r.usb.map((d, i) => `<label class="check"><input type="radio" name="uUsb" value="${i}" ${(c.usb.vid === d.vid && c.usb.pid === d.pid) || (!c.usb.vid && i === 0) ? "checked" : ""}>
      <b data-noi18n>${esc(d.name)}</b> <span class="muted" data-noi18n>USB ${d.vid}:${d.pid} · ${esc(d.driver)}</span></label>`).join("")
    : `<p class="err" style="margin:0">Na USB není připojená žádná UPS. Připoj ji datovým USB kabelem (bývá v balení) a klikni Hledat znovu.</p>${c.usb.vid ? `<p class="muted">Uložená UPS: <span data-noi18n>${esc(c.usb.name)} (${c.usb.vid}:${c.usb.pid})</span></p>` : ""}`;
  main().innerHTML = `<h1>UPS</h1><p class="sub">Záložní zdroj – při výpadku proudu NAS dá vědět a včas se řádně vypne</p>
    <div id="upsStatus">${upsStatusCard(r)}</div>
    <div class="card block"><div class="card-head"><h2>Připojení UPS</h2>${r.installed ? "" : `<span class="muted">programy NUT se doinstalují při zapnutí</span>`}</div>
      <div class="tg-levels ups-modes">${modes.map(m => `<label class="tg-level"><input type="radio" name="uMode" value="${m}" ${c.mode === m ? "checked" : ""}>
        <span class="tg-lv-icon">${MODE_ICON[m]}</span><span><b>${UPS_MODES[m]}</b><small>${MODE_DESC[m]}</small></span></label>`).join("")}</div>
      <div class="ups-mode" data-m="usb"><div class="row" style="justify-content:space-between"><h3>Nalezené UPS</h3><button class="btn sm ghost" id="uRescan">Hledat znovu</button></div>${usbList}
        <details class="help"><summary>Ovladač (pokročilé)</summary><label>Ovladač NUT<select id="uDrv">${["", "usbhid-ups", "nutdrv_qx", "blazer_usb", "tripplite_usb", "bcmxcp_usb", "riello_usb", "richcomm_usb"].map(d =>
          `<option value="${d}" ${c.usb.driver === d && c.usb.vid ? "selected" : ""}>${d || "automaticky podle výrobce"}</option>`).join("")}</select></label>
          <p class="muted">Eaton, APC, CyberPower a většina značkových UPS = <code>usbhid-ups</code>. Levné UPS (protokol Megatec / Voltronic) = <code>nutdrv_qx</code>.</p></details></div>
      <div class="ups-mode form-grid" data-m="snmp"><label>IP adresa síťové karty UPS<input id="uSnHost" value="${esc(c.snmp.host)}" placeholder="192.168.1.50"></label>
        <label>Komunita SNMP<input id="uSnCom" value="${esc(c.snmp.community)}" placeholder="public"></label>
        <p class="muted full" style="margin:0">Na kartě UPS musí být zapnuté SNMP v1 (čtení). Výchozí komunita bývá <code>public</code>.</p></div>
      <div class="ups-mode form-grid" data-m="remote"><label>Adresa serveru UPS<input id="uRmHost" value="${esc(c.remote.host)}" placeholder="192.168.1.10"></label>
        <label>Port<input id="uRmPort" type="number" value="${esc(c.remote.port)}" min="1" max="65535"></label>
        <label>Název UPS na serveru<input id="uRmName" value="${esc(c.remote.name)}" placeholder="ups"></label>
        <label>Uživatel<input id="uRmUser" value="${esc(c.remote.user)}" placeholder="monuser"></label>
        <label>Heslo<input id="uRmPw" type="password" autocomplete="new-password" placeholder="${c.remote.has_password ? "uložené – vyplň jen pro změnu" : "secret"}"></label>
        <p class="muted full" style="margin:0"><b>Synology:</b> Ovládací panel → Hardware a napájení → UPS → zapni <i>Povolit síťový server UPS</i> a přidej IP adresu tohoto NASu. Název UPS je <code>ups</code>, uživatel <code>monuser</code>, heslo <code>secret</code>.
          <b>TrueNAS / Proxmox / Linux:</b> údaje z <code>upsd.users</code> na serveru (uživatel s právem upsmon).</p></div>
    </div>
    <div class="card block"><h2>Kdy NAS vypnout</h2>
      <div class="form-grid">
        <label>Při výpadku proudu vypnout NAS<select id="uMin">${[1, 2, 3, 5, 10, 15, 20, 30, 0].map(m => `<option value="${m}" ${c.minutes === m ? "selected" : ""}>${m ? `po ${m} min na baterii` : "až při slabé baterii"}</option>`).join("")}</select></label>
        <label class="uLocal">Slabá baterie je<select id="uLow">${[0, 20, 30, 40, 50, 60].map(p => `<option value="${p}" ${c.charge_low === p ? "selected" : ""}>${p ? `pod ${p} %` : "jak ji ohlásí UPS"}</option>`).join("")}</select></label>
        <p class="muted full" style="margin:0">NAS se vypne podle toho, co nastane dřív. Krátké výpadky (pár sekund až minut) NAS jen ohlásí a běží dál. Před vypnutím se řádně vypne i Home Assistant.</p>
        <label class="check full uLocal"><input type="checkbox" id="uKill" ${c.killpower ? "checked" : ""}> Po vypnutí NASu vypnout i výstup UPS – po návratu proudu se UPS zapne a s ní i NAS</label>
      </div>
      <details class="help"><summary>Aby se NAS po návratu proudu zapnul sám</summary>
        <p>V BIOSu / UEFI NASu nastav <b>zapnutí po obnovení napájení</b> – podle výrobce se jmenuje <i>Restore on AC Power Loss → Power On</i>, <i>AC Recovery</i>, <i>After Power Failure → Power On</i> nebo <i>AC Back</i>.
          Když je zapnuté i vypnutí výstupu UPS, UPS po návratu proudu zapne zásuvky a NAS naběhne sám, i kdyby se proud vrátil ještě během vypínání.
          Pozor: vypnou se tím i ostatní zařízení zapojená do UPS (router, PC…).</p></details>
    </div>
    <div class="card block uLocal"><div class="card-head"><h2>Sdílet UPS s dalšími zařízeními</h2><span class="muted">server NUT</span></div>
      <label class="tg-switch"><input type="checkbox" id="uShare" ${c.share.enabled ? "checked" : ""}><span class="sw"></span><span>Další zařízení na stejné UPS (PC, Proxmox, Synology…) se při výpadku vypnou taky</span></label>
      <div id="uShareBox" class="form-grid">
        <dl class="kv full"><dt>Server UPS</dt><dd data-noi18n><b>${esc(r.ip)}</b> port 3493</dd><dt>Název UPS</dt><dd data-noi18n>ups</dd><dt>Uživatel</dt><dd data-noi18n>monuser</dd></dl>
        <label>Heslo pro zařízení<input id="uSharePw" value="${esc(c.share.password)}" autocomplete="off"></label>
        <p class="muted full" style="margin:0">Synology umí jen uživatele <code>monuser</code> s heslem <code>secret</code> – pro Synology heslo neměň. Před vypnutím NAS počká, až se připojená zařízení vypnou.</p>
        <div class="full" id="upsClients">${upsClients(r)}</div>
      </div>
    </div>
    <div class="err" id="uErr"></div>
    <div class="row block"><button class="btn primary" id="uSave">${c.enabled ? "Uložit" : "Zapnout UPS"}</button>${c.enabled ? `<button class="btn ghost" id="uOff">Vypnout hlídání UPS</button>` : ""}</div>`;
  const mode = () => $("input[name=uMode]:checked")?.value || "usb";
  const sync = () => { const m = mode(); $$(".ups-mode").forEach(e => e.classList.toggle("hidden", e.dataset.m !== m)); $$(".uLocal").forEach(e => e.classList.toggle("hidden", m === "remote")); $("#uShareBox").classList.toggle("hidden", !$("#uShare").checked); };
  $$("input[name=uMode]").forEach(x => x.onchange = sync); $("#uShare").onchange = sync; sync();
  $("#uRescan").onclick = () => pages.ups();
  upsBindStatus(r);
  const body = enabled => {
    const i = $("input[name=uUsb]:checked")?.value, d = i != null ? r.usb[+i] : null;
    return { enabled, mode: mode(), minutes: +$("#uMin").value, charge_low: +$("#uLow").value, killpower: $("#uKill").checked,
      usb: d ? { vid: d.vid, pid: d.pid, driver: $("#uDrv").value || d.driver } : {},
      snmp: { host: $("#uSnHost").value.trim(), community: $("#uSnCom").value.trim() },
      remote: { host: $("#uRmHost").value.trim(), port: +$("#uRmPort").value || 3493, name: $("#uRmName").value.trim(), user: $("#uRmUser").value.trim(), password: $("#uRmPw").value },
      share: { enabled: $("#uShare").checked, password: $("#uSharePw").value.trim() } };
  };
  const save = async (btn, enabled) => {
    btn.disabled = true; $("#uErr").textContent = "";
    const old = btn.textContent; btn.textContent = r.installed || !enabled ? "Ukládám…" : "Instaluji programy pro UPS…";
    try { await api("/api/ups", { method: "POST", body: body(enabled) }); toast(enabled ? "UPS uložena – NAS ji hlídá" : "Hlídání UPS vypnuto"); pages.ups(); }
    catch (e) { $("#uErr").textContent = e.message; btn.disabled = false; btn.textContent = old; }
  };
  $("#uSave").onclick = () => save($("#uSave"), true);
  $("#uOff")?.addEventListener("click", () => confirmBox("Vypnout hlídání UPS", "NAS přestane UPS sledovat – při výpadku proudu se nevypne řádně a nic neohlásí.", "Vypnout hlídání", () => save($("#uOff"), false)));
};
function upsClients(r) {
  if (!r.conf.enabled || !r.conf.share.enabled) return "";
  return r.clients.length ? `<p><b>Připojená zařízení:</b> <span data-noi18n>${r.clients.map(esc).join(", ")}</span></p>` : `<p class="muted">Zatím se nepřipojilo žádné zařízení.</p>`;
}

// ------------------------------------------------------------ plán zapnutí a vypnutí
// Vypnutí = časovač systemd (power.py), zapnutí = budík hodin RTC na desce. Jestli deska naběhne z vypnutí,
// rozhoduje BIOS – proto zkouška (NAS se vypne a za 3 minuty se má sám zapnout).
const PP_DAYS = ["Po", "Út", "St", "Čt", "Pá", "So", "Ne"];
const ppWhen = t => t ? new Date(t * 1000).toLocaleString(LANG === "en" ? "en-GB" : "cs-CZ", { weekday: "short", day: "numeric", month: "numeric", hour: "2-digit", minute: "2-digit" }) : "";
function ppRule(r) {
  return `<div class="pp-rule ${r.act}"><select class="pp-act"><option value="off" ${r.act === "off" ? "selected" : ""}>⏻ Vypnout</option><option value="on" ${r.act === "on" ? "selected" : ""}>⚡ Zapnout</option></select>
    <input type="time" class="pp-time" value="${esc(r.time)}">
    <div class="pp-days">${PP_DAYS.map((d, i) => `<label class="check day"><input type="checkbox" data-d="${i}" ${r.days.includes(i) ? "checked" : ""}> ${d}</label>`).join("")}</div>
    <button class="btn sm ghost pp-del" title="Odebrat">✕</button></div>`;
}
function ppCaps(r) {
  const c = r.caps, t = r.test || {};
  const again = `<button class="btn sm" id="ppTest">Vyzkoušet znovu</button>`;
  if (c.virt) return `<div class="notice info">NAS běží ve virtuálním stroji – zapínání řídí hypervizor (třeba Proxmox). Vypínání podle plánu funguje.</div>`;
  if (!c.can) return `<div class="notice bad"><b>Tento počítač nemá budík pro zapnutí.</b> <span>Vypínání podle plánu funguje. Zapnout NAS můžeš tlačítkem, po síti (Wake-on-LAN) z jiného zařízení, nebo zásuvkou s časovačem, když je v BIOSu zapnuté „zapnout po obnovení napájení“.</span></div>`;
  if (t.result === "pending") return `<div class="notice info"><b>Probíhá zkouška…</b> <span>NAS se má sám zapnout:</span> <b data-noi18n>${esc(ppWhen(t.alarm))}</b></div>`;
  if (t.result === "ok") return `<div class="notice ok"><b>✅ Ověřeno – NAS se při zkoušce zapnul sám.</b> <span>Plán zapnutí bude fungovat.</span> <span class="muted" data-noi18n>(${esc(dt(t.t_result || t.alarm))})</span></div><div class="row">${again}</div>`;
  if (t.result === "fail") return `<div class="notice bad"><b>⚠️ Při zkoušce se NAS sám nezapnul.</b> <span>Deska budík ignorovala – pomůže nastavení v BIOSu (níže). Pak zkoušku zopakuj.</span> <span class="muted" data-noi18n>(${esc(dt(t.t))})</span></div><div class="row">${again}</div>`;
  if (t.result === "early") return `<div class="notice">Zkouška nedokončena – NAS byl zapnutý dřív, než zazvonil budík. Při zkoušce nech NAS 3 minuty vypnutý.</div><div class="row">${again}</div>`;
  return `<div class="notice info">Deska má budík pro zapnutí. Jestli NAS naběhne i z úplného vypnutí, záleží na nastavení BIOSu – vyzkoušej to:
    NAS se vypne a asi za 3 minuty by se měl sám zapnout.</div><div class="row"><button class="btn primary" id="ppTest">Vyzkoušet zapnutí</button></div>`;
}
pages.power = async () => {
  const r = await api("/api/powerplan");
  const c = r.conf;
  const rules = c.rules.length ? c.rules : [{ act: "off", time: "23:00", days: [0, 1, 2, 3, 4, 5, 6] }, { act: "on", time: "07:00", days: [0, 1, 2, 3, 4, 5, 6] }];
  main().innerHTML = `<h1>Zapnutí a vypnutí</h1><p class="sub">NAS se může sám vypínat a zapínat podle plánu – třeba přes noc nebo o víkendu</p>
    <div class="card block"><div class="card-head"><h2>Plán</h2><span class="badge ${c.enabled ? "ok" : ""}">${c.enabled ? "ZAPNUTO" : "VYPNUTO"}</span></div>
      ${c.enabled ? `<dl class="kv"><dt>Příští vypnutí</dt><dd><b data-noi18n>${r.next_off ? esc(ppWhen(r.next_off)) : "–"}</b></dd>
        <dt>Příští zapnutí</dt><dd>${r.next_on ? `<b data-noi18n>${esc(ppWhen(r.next_on))}</b>` : `<span class="muted">není v plánu – zapneš tlačítkem</span>`}</dd></dl>`
        : `<p class="muted" style="margin:0">Plán je vypnutý – NAS běží pořád.</p>`}</div>
    <div class="card block"><h2>Umí se NAS zapnout sám?</h2><div id="ppCaps">${ppCaps(r)}</div>
      <details class="help" ${r.test && r.test.result === "fail" ? "open" : ""}><summary>Nastavení v BIOSu</summary>
        <p>Při startu počítače otevři BIOS / UEFI (obvykle klávesa Del, F2 nebo F10) a v části o napájení (Power Management):</p>
        <ul><li>zapni automatické zapnutí – podle výrobce Auto Power On, Wake on RTC, Resume by RTC Alarm nebo RTC Alarm Power On; čas v BIOSu nech prázdný,</li>
          <li>vypni úsporný režim ErP, EuP nebo Deep Sleep – ve vypnutém stavu odpojí i budík.</li></ul></details></div>
    <div class="card block"><h2>Kdy vypnout a zapnout</h2>
      <label class="tg-switch"><input type="checkbox" id="ppOn" ${c.enabled ? "checked" : ""}><span class="sw"></span><span>Vypínat a zapínat NAS podle plánu</span></label>
      <div id="ppBox"><div id="ppRules">${rules.map(ppRule).join("")}</div>
        <div class="row" style="flex-wrap:wrap;gap:8px;margin-top:6px"><button class="btn sm" id="ppAddOff">+ Vypnutí</button><button class="btn sm" id="ppAddOn">+ Zapnutí</button>
          <button class="btn sm ghost" id="ppNight">Přes noc (23:00 – 7:00)</button><button class="btn sm ghost" id="ppWork">Jen v pracovní dny přes den</button></div>
        <p class="muted" style="margin:12px 0 0">Před vypnutím NAS počká, až doběhne záloha nebo aktualizace (nejvýš 2 hodiny). Zálohy, snapshoty a měsíční kontrola dat, které připadnou na dobu vypnutí, proběhnou po zapnutí. Ručně ho můžeš kdykoli zapnout tlačítkem.</p></div>
    </div>
    <div class="err" id="ppErr"></div>
    <div class="row block"><button class="btn primary" id="ppSave">Uložit</button></div>`;
  const box = $("#ppRules");
  const bindRow = row => {
    row.querySelector(".pp-del").onclick = () => row.remove();
    row.querySelector(".pp-act").onchange = e => { row.classList.toggle("on", e.target.value === "on"); row.classList.toggle("off", e.target.value === "off"); };
  };
  const add = rr => { box.insertAdjacentHTML("beforeend", ppRule(rr)); bindRow(box.lastElementChild); };
  $$(".pp-rule", box).forEach(bindRow);
  const all = [0, 1, 2, 3, 4, 5, 6];
  $("#ppAddOff").onclick = () => add({ act: "off", time: "23:00", days: all });
  $("#ppAddOn").onclick = () => add({ act: "on", time: "07:00", days: all });
  $("#ppNight").onclick = () => { box.innerHTML = ""; add({ act: "off", time: "23:00", days: all }); add({ act: "on", time: "07:00", days: all }); };
  $("#ppWork").onclick = () => { box.innerHTML = ""; add({ act: "on", time: "07:00", days: [0, 1, 2, 3, 4] }); add({ act: "off", time: "18:00", days: [0, 1, 2, 3, 4] }); };
  const sync = () => $("#ppBox").classList.toggle("dim", !$("#ppOn").checked);
  $("#ppOn").onchange = sync; sync();
  $("#ppSave").onclick = async () => {
    const b = $("#ppSave"); b.disabled = true; $("#ppErr").textContent = "";
    const rs = $$(".pp-rule", box).map(row => ({ act: row.querySelector(".pp-act").value, time: row.querySelector(".pp-time").value,
      days: $$("input[data-d]", row).filter(x => x.checked).map(x => +x.dataset.d) }));
    try { await api("/api/powerplan", { method: "POST", body: { enabled: $("#ppOn").checked, rules: rs } }); toast($("#ppOn").checked ? "Plán uložen" : "Plán vypnut – NAS poběží pořád"); pages.power(); }
    catch (e) { $("#ppErr").textContent = e.message; b.disabled = false; }
  };
  $("#ppTest")?.addEventListener("click", () => confirmBox("Vyzkoušet zapnutí",
    "NAS se teď vypne a asi za 3 minuty by se měl sám zapnout. Sdílené složky a aplikace budou mezitím nedostupné. Během zkoušky na NAS nesahej.",
    "Vypnout a vyzkoušet", async () => { await api("/api/powerplan/test", { method: "POST", body: {} }); setTimeout(() => powerWait("test"), 0); }));
};

