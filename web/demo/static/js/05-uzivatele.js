// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Ondrej Holba
"use strict";
// Holbox NAS – web: Uživatelé, Snapshoty, Aktualizace. Soubory js/01–10 se načítají v pořadí (index.html), sdílejí globální rozsah.
// ------------------------------------------------------------ Uživatelé
// kvóta v bajtech → text do pole (100G, 1.5T); 0 = prázdné (bez omezení)
// pole kvóty: číslo + jednotka (MB / GB / TB) – dřív volný text „100G“, kde nebylo jasné, co napsat
function quotaField(bytesNow, attrs) {
  let num = "", unit = "G";
  if (bytesNow) {
    for (const [u, f] of [["T", 4], ["G", 3], ["M", 2]]) { const v = bytesNow / 1000 ** f; if (v >= 1 || u === "M") { num = String(Math.round(v * 100) / 100); unit = u; break; } }
  }
  return `<span class="q-field" ${attrs}><input type="number" class="q-num" min="0" step="any" inputmode="decimal" value="${num}" placeholder="bez omezení">
    <select class="q-unit">${[["M", "MB"], ["G", "GB"], ["T", "TB"]].map(([u, l]) => `<option value="${u}" ${u === unit ? "selected" : ""}>${l}</option>`).join("")}</select></span>`;
}
const quotaVal = el => { const n = el.querySelector(".q-num").value.trim().replace(",", "."); return n && +n > 0 ? n + el.querySelector(".q-unit").value : ""; };
pages.users = async () => {
  const d = await api("/api/users");
  const qds = d.quota_datasets || [];
  // přístup ke sdíleným složkám: pod sebou – název složky a právo (zápis zeleně, čtení šedě), přes skupinu s ikonou
  const accTxt = u => u.shares.length ? `<div class="u-acc">${u.shares.map(s => `<div class="u-ac ${s.access === "rw" ? "rw" : "ro"}" title="${s.access === "rw" ? "čtení i zápis" : "jen čtení"}${s.via ? " – přes skupinu " + esc(s.via) : ""}"><span class="u-ac-n" data-noi18n>${esc(s.share)}</span><span class="u-ac-a">${s.access === "rw" ? "zápis" : "čtení"}${s.via ? " " + ic("users", "sm") : ""}</span></div>`).join("")}</div>` : `<span class="muted">žádná sdílení</span>`;
  // místo: složky s kvótou jako pruhy, složky bez kvóty jedním souhrnným řádkem (rozpis po rozbalení)
  const spaceTxt = u => {
    const rows = qds.filter(q => u.quota[q.dataset] && (u.quota[q.dataset].quota || u.quota[q.dataset].used));
    if (!rows.length) return `<span class="muted">–</span>`;
    const lim = rows.filter(q => u.quota[q.dataset].quota), free = rows.filter(q => !u.quota[q.dataset].quota);
    const bars = lim.map(q => { const x = u.quota[q.dataset], pct = Math.min(100, Math.round(100 * x.used / x.quota));
      return `<div class="uq"><span class="uq-l"><b data-noi18n>${esc(q.label)}</b> <span data-noi18n>${bytes(x.used)} / ${bytes(x.quota)}</span></span>
        <span class="bar ${pct >= 95 ? "bad" : pct >= 80 ? "warn" : ""}"><span style="width:${Math.max(pct, 2)}%"></span></span></div>`; }).join("");
    const sum = free.reduce((a, q) => a + (u.quota[q.dataset].used || 0), 0);
    const rest = free.length ? `<details class="uq-rest"><summary><span data-noi18n>${bytes(sum)}</span> ${tr(lim.length ? "v ostatních složkách" : "ve " + czN(free.length, "složce", "složkách", "složkách"), lim.length ? "in other folders" : `in ${free.length} ${free.length === 1 ? "folder" : "folders"}`)} <span class="badge">${tr("bez kvóty", "no quota")}</span></summary>
      <div class="uq-list">${free.map(q => `<span><b data-noi18n>${esc(q.label)}</b> <span data-noi18n>${bytes(u.quota[q.dataset].used)}</span></span>`).join("")}</div></details>` : "";
    return bars + rest;
  };
  // avatar s iniciálami – barva podle jména (stálá)
  const avatar = (n, sm) => { let h = 0; for (const c of n) h = (h * 31 + c.charCodeAt(0)) % 360;
    return `<span class="u-av${sm ? " sm" : ""}" style="--h:${h}" aria-hidden="true">${esc(n.slice(0, sm ? 1 : 2).toUpperCase())}</span>`; };
  const conv = qds.filter(q => q.owner === "running");
  main().innerHTML = `<div class="row"><div><h1>Uživatelé</h1><p class="sub">Účty pro připojení ke sdíleným složkám (SMB), skupiny, oprávnění a kvóty</p></div><span class="spacer"></span>
      <button class="btn" id="gNew">+ Nová skupina</button><button class="btn primary" id="uNew">+ Nový uživatel</button></div>
    ${conv.length ? `<div class="notice">Převádím práva ve složce <b data-noi18n>${conv.map(q => esc(q.label)).join(", ")}</b> pro kvóty na uživatele – u velké složky to může trvat několik minut. Sdílení mezitím funguje.</div>` : ""}
    <div class="card"><div class="table-wrap"><table><thead><tr><th>Uživatel</th><th>Skupiny</th><th>Stav</th><th>Přístup ke sdíleným složkám</th><th>Místo (kvóta)</th><th></th></tr></thead><tbody>
    ${d.users.map(u => `<tr class="u-row${u.disabled ? " u-off" : ""}"><td><div class="u-who">${avatar(u.name)}<div><b data-noi18n>${esc(u.name)}</b>${u.builtin ? ` <span class="badge" title="${tr("Výchozí účet NASu – nejde smazat", "Default NAS account – cannot be deleted")}">${tr("hlavní účet", "main account")}</span>` : ""}<div class="muted">${esc(u.desc || "")}</div></div></div></td>
      <td>${u.groups.length ? u.groups.map(g => `<span class="badge info" data-noi18n>${ic("users","sm")}${esc(g)}</span>`).join(" ") : `<span class="muted">–</span>`}</td>
      <td>${!u.has_password && u.builtin && d.users.length > 1 ? `<span class="badge" title="Výchozí účet bez hesla – připojuj se účty ostatních uživatelů">nepoužívá se</span>` : !u.has_password ? `<span class="badge warn">bez hesla</span>` : u.disabled ? `<span class="badge bad">zakázaný</span>` : `<span class="badge ok">aktivní</span>`}</td>
      <td>${accTxt(u)}</td><td class="uq-cell">${spaceTxt(u)}</td>
      <td class="actions"><button class="btn sm" data-u-edit="${esc(u.name)}">Upravit</button>
        ${u.has_password ? `<button class="btn sm" data-u-en="${esc(u.name)}" data-en="${u.disabled ? 1 : 0}">${u.disabled ? "Povolit" : "Zakázat"}</button>` : ""}
        ${u.builtin ? "" : `<button class="btn sm danger" data-u-del="${esc(u.name)}">Smazat</button>`}</td></tr>`).join("")}
    </tbody></table></div></div>
    <div class="card block"><div class="card-head"><h2>Skupiny</h2><span class="muted">${d.groups.length ? d.groups.length + " skupin" + (d.groups.length === 1 ? "a" : d.groups.length < 5 ? "y" : "") : ""}</span></div>
      ${d.groups.length ? `<div class="table-wrap"><table><thead><tr><th>Skupina</th><th>Členové</th><th>Přístup ke sdíleným složkám</th><th></th></tr></thead><tbody>
      ${d.groups.map(g => `<tr><td>${ic("users","sm")}<b data-noi18n>${esc(g.name)}</b><div class="muted">${esc(g.desc || "")}</div></td>
        <td>${g.members.length ? `<div class="u-mem">${g.members.map(m => `<span class="u-mc" data-noi18n>${avatar(m, true)}${esc(m)}</span>`).join("")}</div>` : `<span class="muted">bez členů</span>`}</td>
        <td>${g.shares.length ? `<div class="u-acc">${g.shares.map(s => `<div class="u-ac ${s.access === "rw" ? "rw" : "ro"}"><span class="u-ac-n" data-noi18n>${esc(s.share)}</span><span class="u-ac-a">${s.access === "rw" ? "zápis" : "čtení"}</span></div>`).join("")}</div>` : `<span class="muted">zatím žádná – nastav u sdílené složky</span>`}</td>
        <td class="actions"><button class="btn sm" data-g-edit="${esc(g.name)}">Upravit</button><button class="btn sm danger" data-g-del="${esc(g.name)}">Smazat</button></td></tr>`).join("")}
      </tbody></table></div>` : `<div class="muted">${emptyArt("users", "Zatím žádné skupiny. Skupina (např. <b>Rodiče</b>, <b>Děti</b>) spojí víc uživatelů – u sdílené složky pak nastavíš oprávnění jednou pro celou skupinu a nový člen ho dostane automaticky.")}</div>`}</div>
    <details class="card block help" open><summary><h2 style="display:inline">Jak fungují uživatelé, skupiny a kvóty</h2></summary><div class="help-grid">
      <div><h3>Přihlášení</h3><p>Ve Windows / Macu / telefonu se ke sdílené složce přihlásíš jménem a heslem uživatele z této stránky. Účet <b>nas</b> je výchozí a nejde smazat.</p></div>
      <div><h3>Oprávnění</h3><p>Do kterých složek uživatel smí, nastavíš přímo u něj (Upravit → Přístup ke sdíleným složkám), nebo u každé sdílené složky (Sdílené složky → Upravit) zvolíš <b>všichni uživatelé</b> nebo <b>jen vybraní</b> – uživatelé i skupiny – s právem <b>jen čtení</b> / <b>čtení i zápis</b>. Veřejná složka je bez hesla pro všechny.</p></div>
      <div><h3>Skupiny</h3><p>Skupina = více uživatelů najednou. Oprávnění skupiny platí všem členům; má-li člověk přístup sám i přes skupinu, platí <b>vyšší</b>. Nového člena stačí zařadit do skupiny.</p></div>
      <div><h3>Kvóty na uživatele</h3><p>U uživatele (Upravit) nastavíš, kolik smí zabrat v každé sdílené složce, např. <code>100 GB</code>. Počítá se podle toho, <b>kdo soubor nahrál</b>. Po první kvótě ve složce budou nové soubory patřit svému autorovi (ostatní k nim mají přístup dál); co tam bylo dřív, se počítá účtu <b>nas</b>. Kdo kvótu vyčerpá, dalšímu zápisu Windows hlásí „málo místa na disku“; poslední soubor, který začal pod limitem, ji může mírně přesáhnout.</p></div>
      <div><h3>Kvóta složky</h3><p>Omezení celé složky pro všechny dohromady se nastavuje na stránce <b>Složky</b>.</p></div>
      <div><h3>Zakázání</h3><p>Zakázaný uživatel se nepřihlásí, ale jeho nastavení zůstane – hodí se např. pro návštěvu.</p></div></div></details>`;
  $("#uNew").onclick = () => userDialog(null, d);
  $("#gNew").onclick = () => groupDialog(null, d);
  $$("[data-u-edit]").forEach(b => b.onclick = () => userDialog(d.users.find(u => u.name === b.dataset.uEdit), d));
  $$("[data-g-edit]").forEach(b => b.onclick = () => groupDialog(d.groups.find(g => g.name === b.dataset.gEdit), d));
  $$("[data-u-en]").forEach(b => b.onclick = () => act(() => api(`/api/users/${b.dataset.uEn}/enable`, { method: "POST", body: { enabled: b.dataset.en === "1" } }), b.dataset.en === "1" ? "Uživatel povolen" : "Uživatel zakázán"));
  $$("[data-u-del]").forEach(b => b.onclick = () => confirmBox("Smazat uživatele " + b.dataset.uDel, "Uživatel se už nepřihlásí, zmizí ze skupin a z oprávnění sdílených složek a jeho kvóty se zruší. <b>Soubory zůstanou.</b>", "Smazat",
    () => api("/api/users", { method: "DELETE", body: { name: b.dataset.uDel } })));
  $$("[data-g-del]").forEach(b => b.onclick = () => confirmBox("Smazat skupinu " + b.dataset.gDel, "Členové přijdou o oprávnění, která měli <b>jen přes tuto skupinu</b>. Uživatelé ani soubory se nemažou.", "Smazat",
    () => api("/api/groups", { method: "DELETE", body: { name: b.dataset.gDel } })));
};
function userDialog(u, d) {
  const gs = d?.groups || [], qds = d?.quota_datasets || [], shs = d?.shares || [];
  // přístup ke sdíleným složkám: „všichni uživatelé“ = čtení i zápis; jinak vlastní nastavení uživatele
  const accOf = sh => sh.mode === "all" ? "rw" : (u ? sh.users[u.name] || "" : "");
  const viaGroup = sh => u && (u.shares.find(x => x.share === sh.name) || {}).via;
  const box = modal(`<h2>${u ? "Upravit uživatele " + esc(u.name) : "Nový uživatel"}</h2><div class="form-grid">
    ${u ? "" : `<label class="full">Přihlašovací jméno<input id="uName" maxlength="32" placeholder="např. petr" autocomplete="off"></label>`}
    <label class="full">Popis (nepovinné)<input id="uDesc" value="${esc(u?.desc || "")}" maxlength="60" placeholder="např. Petr – počítač v pracovně" ${u?.builtin ? "disabled" : ""}></label>
    <label>${u ? "Nové heslo (prázdné = beze změny)" : "Heslo (min. 6 znaků)"}<input type="password" id="uPw1" autocomplete="new-password"></label>
    <label>Heslo znovu<input type="password" id="uPw2" autocomplete="new-password"></label>
    ${gs.length ? `<div class="full u-sec"><span class="muted">Skupiny</span><div class="u-groups">${gs.map(g => `<label class="check"><input type="checkbox" data-ug="${esc(g.name)}" ${u && u.groups.includes(g.name) ? "checked" : ""}> ${ic("users","sm")}<span data-noi18n>${esc(g.name)}</span></label>`).join("")}</div></div>` : ""}
    ${shs.length && !u?.builtin ? `<div class="full u-sec"><span class="muted">Přístup ke sdíleným složkám</span>
      <table class="acc-tbl"><tbody>${shs.map(sh => `<tr><td><b data-noi18n>${esc(sh.name)}</b>${viaGroup(sh) ? `<div class="muted acc-mem">${LANG === "en" ? "also via group" : "také přes skupinu"} <span data-noi18n>${esc(viaGroup(sh))}</span></div>` : ""}</td>
        <td><select data-uacc="${esc(sh.name)}" data-was="${accOf(sh)}"><option value="">bez přístupu</option><option value="ro" ${accOf(sh) === "ro" ? "selected" : ""}>jen čtení</option><option value="rw" ${accOf(sh) === "rw" ? "selected" : ""} ${sh.readonly ? "disabled" : ""}>čtení i zápis</option></select></td></tr>`).join("")}</tbody></table></div>` : ""}
    ${qds.length ? `<div class="full u-sec"><span class="muted">Kvóta ve sdílených složkách <small>(kolik smí uživatel v dané složce zabrat; prázdné = bez omezení)</small></span>
      <table class="acc-tbl"><tbody>${qds.map(q => { const x = (u?.quota || {})[q.dataset] || { used: 0, quota: 0 };
        return `<tr><td><b>${esc(q.label)}</b>${u ? `<div class="muted acc-mem">využito ${bytes(x.used)}</div>` : ""}</td>
          <td>${quotaField(x.quota, `data-uq="${esc(q.dataset)}"`)}</td></tr>`; }).join("")}</tbody></table></div>`
      : `<p class="full muted" style="margin:0">Kvóty na uživatele půjdou nastavit, až bude nějaká složka sdílená přes SMB s heslem.</p>`}</div>
    <div class="err" id="uErr"></div><div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="uOk">Uložit</button></div>`, true);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#uOk").onclick = async () => {
    if ($("#uPw1").value !== $("#uPw2").value) return $("#uErr").textContent = "Hesla se neshodují";
    const groups = $$("[data-ug]", box).filter(c => c.checked).map(c => c.dataset.ug);
    const quotas = {}; $$("[data-uq]", box).forEach(el => { quotas[el.dataset.uq] = quotaVal(el); });
    const access = {}; $$("[data-uacc]", box).forEach(el => { if (el.value !== el.dataset.was) access[el.dataset.uacc] = el.value; });
    $("#uOk").disabled = true;
    try { await api("/api/users", { method: "POST", body: { edit: !!u, name: u ? u.name : $("#uName").value, desc: $("#uDesc").value, password: $("#uPw1").value, groups, quotas, access } });
      closeModal(); toast(u ? "Uloženo" : "Uživatel vytvořen"); render(); }
    catch (e) { $("#uErr").textContent = e.message; $("#uOk").disabled = false; }
  };
}
function groupDialog(g, d) {
  const box = modal(`<h2>${g ? "Upravit skupinu" : "Nová skupina"}</h2><div class="form-grid">
    <label class="full">Název skupiny<input id="gName" value="${esc(g?.name || "")}" maxlength="32" placeholder="např. Rodiče"></label>
    <label class="full">Popis (nepovinné)<input id="gDesc" value="${esc(g?.desc || "")}" maxlength="60"></label>
    <div class="full u-sec"><span class="muted">Členové</span><div class="u-groups">${d.users.map(u => `<label class="check"><input type="checkbox" data-gm="${esc(u.name)}" ${g && g.members.includes(u.name) ? "checked" : ""}> <span data-noi18n>${esc(u.name)}</span>${u.desc ? ` <span class="muted">${esc(u.desc)}</span>` : ""}</label>`).join("")}</div></div>
    <p class="full muted" style="margin:0">Oprávnění skupiny ke složkám nastavíš v <b>Sdílené složky → Upravit → Jen vybraní</b>.</p></div>
    <div class="err" id="gErr"></div><div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="gOk">Uložit</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#gName").focus();
  $("#gOk").onclick = async () => {
    const members = $$("[data-gm]", box).filter(c => c.checked).map(c => c.dataset.gm);
    $("#gOk").disabled = true;
    try { await api("/api/groups", { method: "POST", body: { orig: g ? g.name : undefined, name: $("#gName").value, desc: $("#gDesc").value, members } });
      closeModal(); toast(g ? "Skupina uložena" : "Skupina vytvořena"); render(); }
    catch (e) { $("#gErr").textContent = e.message; $("#gOk").disabled = false; }
  };
}

// ------------------------------------------------------------ Snapshoty
const typeCz = { rucni: ["ruční", "info"], hodinovy: ["hodinový", ""], denni: ["denní", "ok"], zaloha: ["záloha", "info"], hlidac: ["hlídač – poplach", "bad"], jiny: ["jiný", ""] };
pages.snapshots = async () => {
  const s = await api("/api/snapshots");
  const sel = `<select id="snapDs">${s.datasets.map(d => `<option value="${esc(d)}">${esc(DL(d))}</option>`).join("")}</select>`;
  const poolOrder = [...new Set(s.datasets.map(d => d.split("/")[0]))];
  const byPool = list => poolOrder.map(p => ({ pool: p, items: list.filter(d => d.split("/")[0] === p) })).filter(g => g.items.length);
  const rel = d => d.includes("/") ? esc(d.split("/").slice(1).join(" › ")) : `<i>${tr("celý pool", "whole pool")}</i>`;
  const snapsOf = d => s.snapshots.filter(x => x.dataset === d);
  const polTxt = p => !p.hourly && !p.daily ? `<span class="badge">${tr("vypnuto", "off")}</span>`
    : `<span class="badge ok">${[p.hourly ? `${p.hourly} h` : "", p.daily ? tr(czN(p.daily, "den", "dny", "dní"), `${p.daily} ${p.daily === 1 ? "day" : "days"}`) : ""].filter(Boolean).join(" + ")}</span>`;
  const grpHead = (txt, extra, cols, icon) => `<tr class="sh-pool"><td colspan="${cols}"><div class="dsp"><span class="dsp-ic">${ic(icon || "storage", "sm")}</span><b data-noi18n>${esc(txt)}</b><span class="muted">${extra}</span></div></td></tr>`;
  const polDs = s.datasets.filter(d => d.includes("/") || s.policies[d] || !s.datasets.some(x => x.startsWith(d + "/")));
  // seznam snapshotů seskupený podle složky; u každé nejnovější 3, ostatní po rozkliknutí
  const SN_SHOW = 3, snDs = [...new Set(s.snapshots.map(x => x.dataset))].sort((a, b) => poolOrder.indexOf(a.split("/")[0]) - poolOrder.indexOf(b.split("/")[0]) || a.localeCompare(b, "cs"));
  const snRow = (x, i) => `<tr class="sn-row${i >= SN_SHOW ? " sn-more hidden" : ""}" data-sng="${esc(x.dataset)}"><td><div class="sn-when"><b>${dt(x.created)}</b><span class="muted">${ago(x.created)}</span></div></td>
        <td><span class="badge ${typeCz[x.type][1]}">${typeCz[x.type][0]}</span></td><td class="muted sn-name" data-noi18n title="${esc(x.name)}">${esc(x.snap)}</td><td class="num">${bytes(x.used)}</td>
        <td class="actions"><button class="btn sm" data-browse="${esc(x.name)}">Procházet a obnovit…</button><button class="btn sm" data-rb="${esc(x.name)}">Vrátit celou složku…</button><button class="btn sm danger" data-del="${esc(x.name)}">Smazat</button></td></tr>`;
  main().innerHTML = `
    <div class="row"><div><h1>Snapshoty</h1><p class="sub">Okamžité „fotky“ složek – zabírají jen místo změněných dat</p></div><span class="spacer"></span>
      ${s.datasets.length ? `<div class="sn-now">${sel}<button class="btn primary" id="snapNow" style="white-space:nowrap">+ Snapshot teď</button></div>` : ""}</div>
    <div class="card"><div class="card-head"><h2>Najít soubor ve snapshotech</h2><a class="muted" href="#obnova">${LANG === "en" ? "Also in the recycle bin and backups →" : "I v koši a zálohách →"}</a></div><div id="snapFind"></div></div>
    <div class="card"><div class="card-head"><h2>Automatické snapshoty</h2><span class="muted">kontrola každou hodinu</span></div>
      <div class="table-wrap"><table class="sn-pol"><thead><tr><th>Složka</th><th>${tr("Nastaveno", "Setting")}</th><th class="num">${tr("Snapshotů", "Snapshots")}</th><th class="num">Hodinové – ponechat</th><th class="num">Denní – ponechat</th><th></th></tr></thead><tbody>
      ${byPool(polDs).map(g => grpHead(PL(g.pool), tr(czN(g.items.length, "složka", "složky", "složek"), `${g.items.length} ${g.items.length === 1 ? "folder" : "folders"}`), 6) + g.items.map(d => { const p = s.policies[d] || {}, n = snapsOf(d);
        return `<tr class="${!p.hourly && !p.daily ? "sn-off" : ""}"><td><span class="shf">${ic("folder", "sm")}<span data-noi18n>${rel(d)}</span></span></td><td>${polTxt(p)}</td>
        <td class="num">${n.length ? `${n.length} <span class="muted">· ${bytes(n.reduce((a, x) => a + x.used, 0))}</span>` : `<span class="muted">–</span>`}</td>
        <td class="num"><span class="sn-in"><input type="number" min="0" max="168" data-h="${esc(d)}" value="${p.hourly || 0}"><i>h</i></span></td>
        <td class="num"><span class="sn-in"><input type="number" min="0" max="365" data-d="${esc(d)}" value="${p.daily || 0}"><i>${tr("dní", "days")}</i></span></td>
        <td class="actions"><button class="btn sm" data-pol="${esc(d)}">Uložit</button></td></tr>`; }).join("")).join("") || `<tr><td colspan="6" class="empty">Žádné složky.</td></tr>`}
      </tbody></table></div><p class="muted">0 = vypnuto. Např. 24 hodinových + 14 denních = poslední den po hodinách a dva týdny po dnech.</p></div>
    <div class="card block"><div class="card-head"><h2>Seznam snapshotů</h2><span class="muted">${s.snapshots.length} celkem · ${bytes(s.snapshots.reduce((a, x) => a + x.used, 0))}</span></div>
      <div class="table-wrap"><table class="sn-list"><thead><tr><th>Vytvořen</th><th>Typ</th><th>Snapshot</th><th class="num">Zabírá</th><th></th></tr></thead><tbody>
      ${snDs.map(d => { const l = snapsOf(d).sort((a, b) => b.created - a.created);
        return grpHead(DL(d), `${tr(czN(l.length, "snapshot", "snapshoty", "snapshotů"), `${l.length} ${l.length === 1 ? "snapshot" : "snapshots"}`)} · ${bytes(l.reduce((a, x) => a + x.used, 0))}`, 5, "folder")
          + l.map(snRow).join("")
          + (l.length > SN_SHOW ? `<tr class="sn-tog"><td colspan="5"><button class="btn sm ghost" data-sntog="${esc(d)}" data-n="${l.length - SN_SHOW}">${tr(`Zobrazit další (${l.length - SN_SHOW})`, `Show more (${l.length - SN_SHOW})`)}</button></td></tr>` : ""); }).join("")
      || `<tr><td colspan="5" class="empty">${emptyArt("history", "Zatím žádné snapshoty.")}</td></tr>`}
      </tbody></table></div></div>
    ${LANG === "en" ? HELP_SNAPS_EN : HELP_SNAPS}`;
  $$("[data-sntog]").forEach(b => b.onclick = () => { const rows = $$(`.sn-more[data-sng="${CSS.escape(b.dataset.sntog)}"]`), open = rows[0].classList.contains("hidden");
    rows.forEach(r => r.classList.toggle("hidden", !open)); b.textContent = open ? tr("Skrýt starší", "Hide older") : tr(`Zobrazit další (${b.dataset.n})`, `Show more (${b.dataset.n})`); });
  findBox($("#snapFind"), { datasets: s.datasets, src: ["snap"] });
  $("#snapNow")?.addEventListener("click", () => act(() => api("/api/snapshots", { method: "POST", body: { dataset: $("#snapDs").value } }), "Snapshot vytvořen"));
  $$("[data-pol]").forEach(b => b.onclick = () => { const d = b.dataset.pol;
    act(() => api("/api/snapshots/policy", { method: "POST", body: { dataset: d, hourly: $(`[data-h="${CSS.escape(d)}"]`).value, daily: $(`[data-d="${CSS.escape(d)}"]`).value } }), "Nastavení uloženo"); });
  $$("[data-del]").forEach(b => b.onclick = () => confirmBox("Smazat snapshot", esc(b.dataset.del), "Smazat", () => api("/api/snapshots", { method: "DELETE", body: { name: b.dataset.del } })));
  $$("[data-rb]").forEach(b => b.onclick = () => confirmBox("Vrátit složku do stavu snapshotu",
    `Celá složka <b>${esc(b.dataset.rb.split("@")[0])}</b> se vrátí do stavu <b>${esc(b.dataset.rb.split("@")[1])}</b>. Všechny pozdější změny a <b>novější snapshoty se smažou</b>.`, "Vrátit",
    async () => { await api("/api/snapshots/rollback", { method: "POST", body: { name: b.dataset.rb } }); toast("Složka vrácena do stavu snapshotu"); }));
  $$("[data-browse]").forEach(b => b.onclick = () => browse(b.dataset.browse, ""));
};
async function browse(name, path) {
  let r;
  try { r = await api(`/api/snapshots/browse?name=${encodeURIComponent(name)}&path=${encodeURIComponent(path)}`); }
  catch (e) { return toast(e.message, true); }
  const parts = r.path ? r.path.split("/") : [];
  const crumbs = [`<a data-go="">${esc(name.split("@")[1])}</a>`].concat(parts.map((p, i) => `/ <a data-go="${esc(parts.slice(0, i + 1).join("/"))}">${esc(p)}</a>`)).join(" ");
  const box = modal(`<h2>Obsah snapshotu</h2><div class="crumbs">${crumbs}</div>
    <div class="table-wrap"><table><tbody>
    ${r.items.map(it => { const p = (r.path ? r.path + "/" : "") + it.name; return `<tr><td>${it.dir ? `🗀 <a data-go="${esc(p)}">${esc(it.name)}</a>` : "🗎 " + esc(it.name)}</td>
      <td class="num muted">${it.dir ? "" : bytes(it.size)}</td><td class="muted">${dt(it.mtime)}</td>
      <td class="actions"><button class="btn sm" data-restore="${esc(p)}">Obnovit</button></td></tr>`; }).join("") || `<tr><td class="empty">Prázdná složka</td></tr>`}
    </tbody></table></div><p class="muted">Obnovený soubor se vrátí na původní místo. Když tam už je, uloží se jako kopie „(obnoveno …)“.</p>
    <div class="modal-actions"><button class="btn" data-x>Zavřít</button></div>`, true);
  box.querySelector("[data-x]").onclick = closeModal;
  $$("[data-go]", box).forEach(a => a.onclick = () => browse(name, a.dataset.go));
  $$("[data-restore]", box).forEach(b => b.onclick = async () => {
    try { const x = await api("/api/snapshots/restore", { method: "POST", body: { name, path: b.dataset.restore } }); toast("Obnoveno: " + x.restored); }
    catch (e) { toast(e.message, true); }
  });
}


// ------------------------------------------------------------ Aktualizace
// changelog: „# “ první řádek = název souboru (pryč), další „# “ = kapitola (měsíc / milník), „## “ = verze, „- “ a „  - “ = body
const md = t => esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`\n]+)`/g, "<code>$1</code>").replace(/^## (.*)$/gm, "<h3>$1</h3>")
  .replace(/^# (.*)$/gm, (m, x, off) => off === 0 ? "" : `<h2 class="cl-ch">${x}</h2>`)
  .replace(/^ {2,}- (.*)$/gm, '<li class="sub">$1</li>').replace(/^- (.*)$/gm, "<li>$1</li>").replace(/(<li.*<\/li>\n?)+/g, m => `<ul>${m}</ul>`).replace(/\n{2,}/g, "\n");
let updPoll = null;
// Dlaždice-záložky (jako v Nastavení): [klíč, ikona, název (cs), název (en), popisek]; vybraná se pamatuje v localStorage
function tilesHtml(store, tabs) {
  let cur = tabs[0][0];
  try { const v = localStorage.getItem(store); if (tabs.some(t => t[0] === v)) cur = v; } catch { }
  return `<div class="set-tabs" data-store="${store}">${tabs.map(([k, ico, t, en, sub]) => `<button class="set-tab ${k === cur ? "sel" : ""}" data-stab="${k}"><span class="set-ico">${ico}</span><span><b data-noi18n>${LANG === "en" ? en : t}</b><small>${sub}</small></span></button>`).join("")}</div>`;
}
function bindTiles(store) {
  const show = k => {
    $$(".set-tab").forEach(b => b.classList.toggle("sel", b.dataset.stab === k));
    $$(".set-pane").forEach(p => p.classList.toggle("hidden", p.dataset.pane !== k));
    try { localStorage.setItem(store, k); } catch { }
  };
  $$(".set-tab").forEach(b => b.onclick = () => show(b.dataset.stab));
  const sel = $(".set-tab.sel"); if (sel) show(sel.dataset.stab);
}
function updTiles(u, rb, g, ss) {
  const EN_D = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], CZ_D = ["Po", "Út", "St", "Čt", "Pá", "So", "Ne"];
  const days = (u.maint.days || []).length === 7 ? (LANG === "en" ? "daily" : "denně") : (u.maint.days || []).map(i => (LANG === "en" ? EN_D : CZ_D)[i]).join(", ");
  const tabs = [["maint", "🔁", "Automatický restart", "Automatic restart",
      u.maint.enabled ? `okno údržby · <span data-noi18n>${esc(days)} ${esc(u.maint.time)}</span>` : "okno údržby · vypnuto"]];
  if (rb) tabs.push(["rb", "↩️", "Návrat verze Holbox NAS", "Roll back Holbox NAS",
      `jen program, bez restartu · ${czN(rb.versions.length, "uložená verze", "uložené verze", "uložených verzí")}`]);
  if (ss) tabs.push(["ss", "🗂️", "Návrat celého systému", "Roll back whole system",
      ss.zfs ? `Debian + Holbox + nastavení, s restartem · ${czN(ss.states.length, "stav", "stavy", "stavů")}` : "jen u systému na ZFS"]);
  return `<h3 class="ov-sec">Údržba a návrat</h3>
    <p class="muted upd-help">Když se po aktualizaci něco pokazí: <b>Návrat verze Holbox NAS</b> vrátí jen program správy NASu (rychlé, bez restartu) –
      použij, když je chyba v Holboxu. <b>Návrat celého systému</b> vrátí i Debian, jádro a nastavení do uloženého stavu (NAS se restartuje) – použij,
      když se rozbilo něco v systému. Data v poolech nevrací ani jeden.</p>` + tilesHtml("archa.updTab", tabs);
}
pages.update = async quiet => {
  const u = await api("/api/update");
  $("#updDot").classList.toggle("hidden", !u.update);
  if (quiet && $("#updLog")) {
    $("#updLog").textContent = u.log || "";
    $("#updLog").scrollTop = 1e9;
    if (!u.running) { clearInterval(updPoll); updPoll = null; waitRestart(); }
    return;
  }
  const rb = await api("/api/update/rollback").catch(unlessStale(null));
  const ss = await api("/api/system/states").catch(unlessStale(null));
  const stWhen = n => { const m = /^stav-(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)/.exec(n); return m ? `${+m[3]}.${+m[2]}.${m[1]} ${m[4]}:${m[5]}` : n; };
  const g = rb && rb.guard && rb.guard.to && rb.guard.result !== "beze změny" ? rb.guard : null;
  const gBadge = !g ? "" : g.result === "ok" ? `<span class="badge ok">poslední aktualizace ověřena</span>` : g.result === "vráceno" ? `<span class="badge warn">poslední aktualizace vrácena</span>`
    : g.result === "ruční návrat" ? `<span class="badge info">vráceno ručně</span>` : `<span class="badge bad">návrat selhal</span>`;
  const status = !u.managed ? `<span class="badge warn">ruční instalace (ne z balíčku)</span>`
    : u.update ? `<span class="badge info">je dostupná verze ${esc(u.candidate)}</span>` : `<span class="badge ok">máš nejnovější verzi</span>`;
  main().innerHTML = `
    <h1>Aktualizace</h1><p class="sub">Nové verze Holbox NAS z vlastního aktualizačního serveru a aktualizace systému Debian</p>
    <div class="grid upd-grid3">
      <div class="card"><div class="card-head"><h2>Holbox NAS</h2>${status}</div>
        <dl class="kv"><dt>Běžící verze</dt><dd><b>${esc(u.running_version)}</b></dd>
        <dt>Nainstalovaný balíček</dt><dd>${esc(u.installed || "–")}</dd>
        <dt>Dostupná verze</dt><dd>${esc(u.candidate || "–")}</dd>
        <dt>Aktualizační server</dt><dd>${!u.repo_set ? `<span class="badge warn">nenastaven</span>` : u.repo_ok ? `<span class="badge ok" title="Aktualizační server odpovídá">DOSTUPNÝ</span>` : `<span class="badge bad" title="Aktualizační server teď neodpovídá – je NAS připojený k internetu?">NEDOSTUPNÝ</span>`}</dd>
        <dt>${tr("Poslední kontrola", "Last checked")}</dt><dd>${u.last_check ? dt(u.last_check) : "–"}</dd></dl>
        <div class="row block"><button class="btn" id="updCheck">Zkontrolovat aktualizace</button>
        <button class="btn primary" id="updGo" ${u.update && !u.running ? "" : "disabled"}>${u.update ? "Aktualizovat na " + esc(u.candidate || "") : tr("Máš nejnovější verzi", "You have the latest version")}</button></div></div>
      <div class="card"><div class="card-head"><h2>Systém Debian</h2>${u.os_updates.length ? `<span class="badge warn">${u.os_updates.length} aktualizací</span>` : `<span class="badge ok">aktuální</span>`}</div>
        <p class="muted">${u.os_updates.length ? "Čekající balíčky: " + esc(u.os_updates.slice(0, 12).join(", ")) + (u.os_updates.length > 12 ? " …" : "") : "Všechny balíčky systému jsou aktuální."}</p>
        ${(() => { const n = u.os_updates.length + (u.update ? 1 : 0);   // zelená = vše aktuální, oranžová = čekají aktualizace
          return n ? `<button class="btn upd-pending upd-big" id="updAll" data-noi18n ${u.running ? "disabled" : ""} title="${tr("Aktualizovat vše – systém Debian i Holbox NAS", "Update everything – the Debian system and Holbox NAS")}"><span class="upd-big-t">${tr("AKTUALIZOVAT", "UPDATE")}</span><span class="upd-big-s">SYS+NAS</span></button>`
            : `<button class="btn upd-ok" id="updAll" disabled>✓ Vše aktuální</button>`; })()}
        <p class="muted" style="font-size:12.5px">${u.maint && u.maint.enabled ? "Bezpečnostní aktualizace se instalují samy každé ráno, restart po novém jádře proběhne v okně údržby." : "Bezpečnostní aktualizace se instalují samy každé ráno. Po aktualizaci jádra je potřeba restart (tlačítko ⏻)."}</p></div>
    <div class="card"><div class="card-head"><h2>Jádro a ZFS</h2>${!u.kernel ? `<span class="badge">zatím nekontrolováno</span>` : u.kernel.blocked ? `<span class="badge bad">NErestartovat</span>`
          : u.kernel.pinned ? `<span class="badge warn">funkční jádro připnuto</span>` : u.kernel.reboot_needed ? `<span class="badge info">čeká na restart</span>` : `<span class="badge ok">OK</span>`}</div>
        ${u.kernel ? `<dl class="kv"><dt>Běžící jádro</dt><dd>${esc(u.kernel.running)}</dd><dt>Nejnovější nainstalované</dt><dd>${esc(u.kernel.newest)}</dd>
          <dt>Modul ZFS pro nejnovější</dt><dd>${u.kernel.newest_zfs ? `<span class="badge ok">sestavený</span>` : `<span class="badge bad">CHYBÍ</span>`}</dd>
          ${u.kernel.boot_kernel ? `<dt>Při startu se použije</dt><dd>${esc(u.kernel.boot_kernel)}</dd>` : ""}
          <dt>Zkontrolováno</dt><dd>${dt(u.kernel.checked)}</dd></dl>
          ${u.kernel.blocked ? `<div class="notice bad" style="margin-top:10px">Žádné jádro nemá modul ZFS – po restartu by se <b>nepřipojily pooly</b>. Restart je proto zablokovaný. Zkus modul sestavit znovu; když to nepomůže, „Aktualizovat vše“ (doinstaluje hlavičky jádra).
              <div style="margin-top:8px">${u.rebuilding ? `<b>Modul se právě sestavuje…</b>` : `<button class="btn sm primary" id="kRebuild">Zkusit znovu sestavit modul ZFS</button>`}</div></div>`
            : u.kernel.pinned ? `<div class="notice" style="margin-top:10px">Nové jádro zatím nemá modul ZFS, proto NAS dál startuje <b>funkční jádro</b> – pooly i data fungují a restart je bezpečný. Sestavení se zkusí znovu po další aktualizaci a při každém startu; po úspěchu se NAS na nové jádro přepne sám.
              <div style="margin-top:8px">${u.rebuilding ? `<b>Modul se právě sestavuje…</b>` : `<button class="btn sm" id="kRebuild">Zkusit sestavit modul ZFS teď</button>`}</div></div>`
            : u.kernel.reboot_needed ? `<p class="muted" style="margin-top:10px">${u.kernel.next_kernel ? "Nové jádro je připravené i s modulem ZFS." : "Systémové aktualizace čekají na restart."} ${u.maint.enabled ? `Restart proběhne automaticky v okně údržby (${esc(maintText(u.maint))}), nebo hned:` : "Restart je bezpečný, až se to hodí:"}</p><button class="btn sm" id="kReboot">Restartovat NAS…</button>` : ""}
          ${(u.kernel.bad || []).length ? `<p class="muted" style="margin-top:8px">Jádro, které se nepodařilo spustit (už se nezkouší): <span data-noi18n>${esc(u.kernel.bad.join(", "))}</span></p>` : ""}`
          : `<p class="muted">Kontroluje se automaticky po každé instalaci balíčků (i automatických bezpečnostních aktualizací).</p>`}</div>
    </div>
    <div class="grid upd-grid block upd-bottom">
    <div class="card upd-con"><div class="card-head"><h2>${u.running ? tr("Průběh aktualizace", "Update progress") : tr("Průběh poslední aktualizace", "Progress of the last update")}</h2>${u.running ? `<span class="badge info">probíhá…</span>` : ""}</div><pre class="log" id="updLog">${esc(u.log || "Zatím neproběhla žádná aktualizace.")}</pre></div>
    <div class="card changelog upd-news"><div class="upd-news-in"><h2>${tr("Co je nového", "What's new")}</h2>${u.changelog ? md(u.changelog) : `<p class="muted">${tr("Changelog není dostupný.", "Changelog not available.")}</p>`}</div></div>
    </div>
    ${updTiles(u, rb, g, ss)}
    <div class="set-pane" data-pane="maint">
    <div class="card"><div class="card-head"><h2>Automatický restart (okno údržby)</h2><span class="badge ${u.maint.enabled ? "ok" : ""}">${u.maint.enabled ? "ZAPNUTO" : "VYPNUTO"}</span></div>
      <p class="muted">Bezpečnostní aktualizace systému se instalují samy každé ráno. Nové jádro ale začne platit až po restartu – ten NAS udělá sám v okně údržby. Restartuje jen když je to potřeba a bezpečné: modul ZFS je připravený, pooly jsou v pořádku, neběží kontrola dat, záloha ani aktualizace a nikdo nemá otevřené soubory. Nové jádro se nejdřív jen vyzkouší – když by nenaběhlo, NAS se sám vrátí k předchozímu.</p>
      <label class="check"><input type="checkbox" id="mOn" ${u.maint.enabled ? "checked" : ""}> Restartovat automaticky v okně údržby</label>
      <div class="maint-opts ${u.maint.enabled ? "" : "dim"}"><div class="row" style="flex-wrap:wrap;gap:6px;margin:10px 0">${DOW.map((d, i) => `<label class="check day"><input type="checkbox" data-mday="${i}" ${u.maint.days.includes(i) ? "checked" : ""}> ${d}</label>`).join("")}</div>
        <label style="max-width:160px">Čas začátku<input type="time" id="mTime" value="${esc(u.maint.time)}"></label>
        <p class="muted" style="font-size:12.5px">Okno trvá 3 hodiny – když na začátku něco běží, NAS počká. Nejvýš jeden automatický restart za den.</p></div>
      ${u.maint_last ? `<p class="muted" style="font-size:12.5px">Naposledy (${dt(u.maint_last.t)}): ${esc(u.maint_last.msg)}</p>` : ""}
      <button class="btn primary" id="mSave">Uložit</button></div>
    </div>
    <div class="set-pane" data-pane="rb">
    ${rb ? `<div class="card"><div class="card-head"><h2>Návrat verze Holbox NAS</h2>${gBadge}</div>
      <p class="muted" style="margin-top:0">Před každou aktualizací Holbox NAS si NAS uloží běžící verzi a zálohu nastavení. Když nová verze po instalaci nenaběhne, <b>sám se vrátí</b> na předchozí a dá vědět do zvonečku. Data v poolech se nikdy nevracejí.</p>
      ${g ? `<p style="font-size:13px">Poslední změna (${dt(g.t)}): <b data-noi18n>${esc(g.frm)} → ${esc(g.to)}</b> – ${g.result === "ok" ? "nová verze naběhla správně ✓" : g.result === "vráceno" ? `nová verze nenaběhla (${esc(g.why || "")}), vrácena předchozí` : g.result === "ruční návrat" ? "ruční návrat" : `nepovedlo se (${esc(g.why || "")})`}</p>` : ""}
      <div class="grid upd-grid">
        <div><h3 class="rb-h">Uložené verze</h3>${rb.versions.length ? `<table class="rb-tbl"><tbody>${rb.versions.map(v => `<tr><td><b data-noi18n>${esc(v.version)}</b>${v.version === rb.installed ? ` <span class="badge ok">běží</span>` : ""}<div class="muted">${dt(v.saved)}</div></td>
          <td class="actions">${v.version === rb.installed ? "" : `<button class="btn sm" data-rbv="${esc(v.version)}" ${u.running ? "disabled" : ""}>Vrátit na tuto verzi</button>`}</td></tr>`).join("")}</tbody></table>`
          : `<p class="muted">Zatím žádná – první se uloží při příští aktualizaci.</p>`}</div>
        <div><h3 class="rb-h">Zálohy nastavení před aktualizací</h3>${rb.backups.length ? `<table class="rb-tbl"><tbody>${rb.backups.map(b => `<tr><td><span data-noi18n>${esc(b.name.replace(/^pred-aktualizaci-/, "").replace(/\.tar\.gz$/, ""))}</span><div class="muted">${dt(b.t)} · ${bytes(b.size)}</div></td>
          <td class="actions"><a class="btn sm" href="/api/update/backups/${encodeURIComponent(b.name)}" download>Stáhnout</a></td></tr>`).join("")}</tbody></table>
          <p class="muted" style="font-size:12.5px">Obnovíš ji v <b>Nastavení → Obnovit nastavení ze zálohy…</b>.</p>` : `<p class="muted">Zatím žádná – vznikne automaticky před příští aktualizací.</p>`}</div>
      </div>
      <p class="muted" style="font-size:12.5px;margin-bottom:0">Nejde-li web vůbec otevřít: na konzoli NASu (monitor + klávesnice, přihlášení root) příkaz <code>holbox-nas-rollback</code>. Jádro a ZFS hlídá zkušební start nového jádra.</p></div>` : ""}
    </div>
    <div class="set-pane" data-pane="ss">
    ${ss ? `<div class="card"><div class="card-head"><h2>Návrat celého systému (stavy systému)</h2>${ss.zfs ? `<span class="badge ok">systém na ZFS</span>` : `<span class="badge">systém na ext4</span>`}</div>
      ${ss.zfs ? `<p class="muted" style="margin-top:0">Před každou instalací balíčků (Holbox NAS i Debian, i automatické bezpečnostní aktualizace) si NAS uloží <b>stav celého systému</b> – zabere jen změněná data. Když po aktualizaci systém nenaběhne, další start použije předchozí stav a NAS v něm zůstane. Ručně se můžeš vrátit tady, nebo při startu v nabídce <b>Holbox NAS – předchozí stavy systému</b>. Data v poolech se nikdy nevracejí.</p>
        ${ss.states.length ? `<table class="rb-tbl"><tbody>${ss.states.map(x => `<tr><td><b data-noi18n>${esc(stWhen(x.name))}</b> <span class="muted" data-noi18n>– ${esc(LANG === "en" ? String(x.popis).replace(/^před aktualizací/, "before update").replace(/^před instalací balíčků$/, "before package installation").replace(/^ručně$/, "manual") : x.popis)}</span><div class="muted">zabírá ${bytes(x.used)}</div></td>
          <td class="actions">${x.boot ? `<button class="btn sm" data-ssret="${esc(x.name)}" ${u.running ? "disabled" : ""}>Vrátit systém do tohoto stavu…</button>` : ""}</td></tr>`).join("")}</tbody></table>`
          : `<p class="muted">Zatím žádný stav – první vznikne s příští aktualizací.</p>`}
        <button class="btn sm" id="ssNew" style="margin-top:10px">+ Uložit stav teď</button>`
      : `<p class="muted" style="margin:0">Tento NAS má systém na ext4 – návrat chrání jen program Holbox NAS (karta Návrat zpět). Stavy celého systému budou po instalaci z nového ISO (systém na ZFS).</p>`}</div>` : ""}
    </div>
    `;
  bindTiles("archa.updTab");
  $("#ssNew")?.addEventListener("click", () => act(() => api("/api/system/states", { method: "POST", body: { action: "snapshot", popis: "ručně" } }), "Stav systému uložen"));
  $$("[data-ssret]").forEach(b => b.onclick = () => confirmBox("Vrátit systém do stavu " + stWhen(b.dataset.ssret),
    `NAS se <b>restartuje</b> do stavu systému z <b>${esc(stWhen(b.dataset.ssret))}</b> a v něm zůstane – vrátí se Debian, program Holbox NAS i nastavení. Pozdější stavy systému se smažou. <b>Data v poolech se nemění.</b> Restart trvá asi minutu.`, "Vrátit a restartovat",
    () => api("/api/system/states", { method: "POST", body: { action: "return", name: b.dataset.ssret } })));
  $$("[data-rbv]").forEach(b => b.onclick = () => confirmBox("Vrátit Holbox NAS na verzi " + b.dataset.rbv,
    `Program Holbox NAS se vrátí na verzi <b>${esc(b.dataset.rbv)}</b>. Data v poolech ani nastavení se nemění (před návratem se nastavení ještě zálohuje). Web se na chvíli odpojí a sám se znovu načte. Novější verzi pak můžeš kdykoli znovu nainstalovat.`, "Vrátit",
    async () => { await api("/api/update/rollback", { method: "POST", body: { version: b.dataset.rbv } }); startPoll(); }));
  $("#updLog").scrollTop = 1e9;
  $("#kRebuild")?.addEventListener("click", () => act(() => api("/api/kernel/rebuild", { method: "POST", body: {} }), "Sestavuji modul ZFS – výsledek uvidíš ve zvonečku"));
  $("#kReboot")?.addEventListener("click", powerDialog);
  $("#mSave")?.addEventListener("click", async () => {
    const days = $$("[data-mday]").filter(c => c.checked).map(c => +c.dataset.mday);
    try { await api("/api/maint", { method: "POST", body: { enabled: $("#mOn").checked, days, time: $("#mTime").value } }); toast("Okno údržby uloženo"); render(); }
    catch (e) { toast(e.message, true); }
  });
  $("#mOn")?.addEventListener("change", () => $(".maint-opts").classList.toggle("dim", !$("#mOn").checked));
  $("#updCheck").onclick = async () => { $("#updCheck").disabled = true; $("#updCheck").textContent = "Kontroluji…";
    try { await api("/api/update/check", { method: "POST", body: {} }); toast("Zkontrolováno"); } catch (e) { toast(e.message, true); } render(); };
  const start = all => confirmBox(all ? "Aktualizovat vše" : "Aktualizovat Holbox NAS",
    `${all ? "Nainstalují se všechny čekající aktualizace systému i NASu." : `Nainstaluje se verze <b>${esc(u.candidate)}</b>.`} Web se během aktualizace na chvíli odpojí a sám se znovu načte.`, "Aktualizovat",
    async () => { await api("/api/update/install", { method: "POST", body: { all } }); $("#updLog")?.scrollIntoView({ behavior: "smooth", block: "center" }); startPoll(); });
  $("#updGo").onclick = () => start(false);
  $("#updAll").onclick = () => start(true);
  if (u.running) startPoll();
};
function startPoll() {
  clearInterval(updPoll);
  updPoll = setInterval(() => { if (page === "update") render(true); else { clearInterval(updPoll); updPoll = null; } }, 1500);
}
async function waitRestart() {
  // Po aktualizaci se web restartuje – počkat, až zase odpoví, a pokud běží jiná verze než
  // ta, se kterou se stránka načetla, stránku automaticky obnovit.
  for (let i = 0; i < 60; i++) {
    await new Promise(r => setTimeout(r, 1500));
    try {
      const me = await fetch("/api/me", { cache: "no-store" }).then(r => r.json());
      if (me.version && me.version !== PAGE_VERSION) { reloadForNewVersion(me.version); return; }
      if (i > 3) break;
    } catch { }
  }
  // stejná verze (např. jen aktualizace Debianu) – i tak stránku po dokončení obnovit
  toast("Aktualizace dokončena – obnovuji stránku…");
  setTimeout(() => location.reload(), 1500);
}
function reloadForNewVersion(v) {
  toast("Aktualizováno na verzi " + v + " – obnovuji stránku…");
  setTimeout(() => location.reload(), 1500);
}
// Stavová pilulka v hlavičce i na stránkách, které pooly samy nenačítají (jinak by zůstala na „…“)
function refreshHealth() { if (!$("#app").classList.contains("hidden") && !["overview", "storage", "space"].includes(page)) api("/api/usage").then(u => setHealth(u.pools)).catch(() => { }); }
// Hlídání nové verze i mimo stránku Aktualizace (např. aktualizace z jiného okna)
async function versionCheck() {
  if (!PAGE_VERSION || document.hidden) return;
  refreshHealth();
  try { const me = await fetch("/api/me", { cache: "no-store" }).then(r => r.json()); setSkew(me.now); if (me.version && me.version !== PAGE_VERSION) reloadForNewVersion(me.version); setBell(me.unread); setFb(me.fb_unread); hlSet(me.hlidac); } catch { }
}
setInterval(versionCheck, 20000);
function hlSet(a) {                      // poplach hlídače: pruh nahoře + červená tečka u položky menu
  const k = a ? a.t + "|" + a.test : "";
  $('#side a[data-page="hlidac"]')?.classList.toggle("hl-alarm", !!a);
  if (k === (HL_ALARM ? HL_ALARM.t + "|" + HL_ALARM.test : "")) return;
  HL_ALARM = a || null; annDraw();
}
// karta na pozadí se neptá – po návratu na ni hned ověřit verzi (jinak by až 20 s běžel starý kód stránky)
document.addEventListener("visibilitychange", () => { if (!document.hidden) { versionCheck(); if (typeof annLoad === "function" && PAGE_VERSION) annLoad(); } });

// ---------------------------------------------------------------- Doména (Active Directory) – Holbox jako člen domény
pages.domain = async () => {
  const d = await api("/api/ad").catch(unlessStale(null));
  if (!d) return;
  const T = tr;
  const head = `<h1 data-noi18n>${T("Doména (Active Directory)", "Domain (Active Directory)")}</h1>
    <p class="sub" data-noi18n>${T("Firemní přihlášení do sdílených složek – Holbox jako člen domény", "Company sign-in to shared folders – Holbox as a domain member")}</p>`;
  if (!d.joined) {
    main().innerHTML = head + `<div class="grid wide" data-noi18n>
      <div class="card"><h2>${T("Připojit Holbox do domény", "Join Holbox to a domain")}</h2>
        <p class="muted">${T("Lidé se pak do sdílených složek přihlásí svým firemním jménem a heslem a oprávnění nastavíš firemním skupinám. Místní uživatelé Holboxu zůstanou.", "People then sign in to shared folders with their company name and password, and you set permissions for company groups. Local Holbox users stay.")}</p>
        <div class="form-grid">
          <label class="full">${T("Adresa řadiče domény", "Domain controller address")}<input id="adDc" autocomplete="off" placeholder="${T("např.", "e.g.")} 192.168.1.10"></label>
          <div class="full"><button class="btn" id="adCheck">${T("Zkontrolovat", "Check")}</button></div>
          <div class="full" id="adInfo"></div>
          <label>${T("Účet správce domény", "Domain administrator account")}<input id="adUser" autocomplete="off" value="Administrator"></label>
          <label>${T("Heslo", "Password")}<input id="adPw" type="password" autocomplete="new-password"></label>
          <details class="full"><summary class="muted">${T("Pokročilé", "Advanced")}</summary>
            <label style="margin-top:8px">${T("Organizační jednotka pro Holbox (nepovinné)", "Organizational unit for Holbox (optional)")}<input id="adOu" autocomplete="off" placeholder="${T("výchozí – Computers", "default – Computers")}"></label></details>
          <div class="err full" id="adErr"></div>
          <div class="full"><button class="btn primary" id="adJoin" disabled>${T("Připojit do domény", "Join the domain")}</button></div>
        </div></div>
      <div class="card"><h2>${T("Co se změní", "What changes")}</h2>
        <ul class="muted ad-list">
          <li>${T("Ve Windows přihlášených do domény se sdílené složky otevřou bez zadávání hesla.", "On Windows PCs signed in to the domain, shared folders open without a password.")}</li>
          <li>${T("Z počítače mimo doménu se přihlásíš jako", "From a PC outside the domain, sign in as")} <b>${T("DOMÉNA\\jméno", "DOMAIN\\name")}</b>.</li>
          <li>${T("Kdo odejde z firmy, toho stačí zablokovat v doméně – přístup k Holboxu skončí sám.", "When someone leaves the company, block them in the domain – their Holbox access ends by itself.")}</li>
          <li>${T("Hlídač ransomwaru, koš a snapshoty fungují i pro doménové uživatele.", "The ransomware guard, recycle bin and snapshots work for domain users too.")}</li>
          <li>${T("FTP a SFTP zůstávají jen pro místní uživatele Holboxu.", "FTP and SFTP stay for local Holbox users only.")}</li>
          <li>${T("Když řadič domény neběží, místní uživatelé se přihlásí jako", "When the domain controller is down, local users sign in as")} <b>${esc(d.name)}\\${T("jméno", "name")}</b>.</li>
        </ul>
        <p class="muted">${T("Heslo správce domény se použije jen k připojení a nikam se neukládá.", "The domain administrator password is only used to join and is not stored anywhere.")}</p></div></div>`;
    let ok = false;
    const chk = async () => {
      $("#adErr").textContent = ""; $("#adInfo").innerHTML = `<span class="muted">${T("Hledám řadič…", "Looking for the controller…")}</span>`; $("#adJoin").disabled = true; ok = false;
      try {
        const i = await api("/api/ad/check", { method: "POST", body: { dc: $("#adDc").value.trim() } });
        const timeOk = Math.abs(i.offset) < 240;
        ok = timeOk && i.name_ok;
        $("#adInfo").innerHTML = `<dl class="kv">
          <dt>${T("Doména", "Domain")}</dt><dd><b>${esc(i.realm)}</b> (${esc(i.workgroup)})</dd>
          <dt>${T("Řadič", "Controller")}</dt><dd><span class="badge ok">${T("nalezen", "found")}</span> ${esc(i.dc_name)}</dd>
          <dt>${T("Čas", "Time")}</dt><dd><span class="badge ${timeOk ? "ok" : "bad"}">${timeOk ? T("v pořádku", "OK") : T("liší se", "differs")}</span> ${T("rozdíl", "difference")} ${Math.abs(i.offset)} s</dd>
          <dt>${T("Holbox v doméně jako", "Holbox in the domain as")}</dt><dd><span class="badge ${i.name_ok ? "ok" : "bad"}">${i.name_ok ? "OK" : T("název je dlouhý", "name too long")}</span> ${esc(i.name)}</dd></dl>`;
        $("#adJoin").disabled = !ok;
      } catch (e) { $("#adInfo").innerHTML = ""; $("#adErr").textContent = e.message; }
    };
    $("#adCheck").onclick = chk;
    $("#adDc").onkeydown = e => { if (e.key === "Enter") chk(); };
    $("#adJoin").onclick = async () => {
      const b = $("#adJoin"); b.disabled = true; $("#adErr").textContent = "";
      b.textContent = T("Připojuji… (až minuta)", "Joining… (up to a minute)");
      try {
        await api("/api/ad/join", { method: "POST", body: { dc: $("#adDc").value.trim(), user: $("#adUser").value.trim(), password: $("#adPw").value, ou: $("#adOu").value.trim() } });
        toast(T("Holbox je v doméně", "Holbox joined the domain")); render();
      } catch (e) { $("#adErr").textContent = e.message; b.disabled = !ok; b.textContent = T("Připojit do domény", "Join the domain"); }
    };
    return;
  }
  main().innerHTML = head + `<div data-noi18n>
    <div class="card"><div class="card-head"><h2>${T("Doména", "Domain")} ${esc(d.realm)}</h2>
      <span class="badge ${d.trust ? "ok" : "bad"}">${d.trust ? T("připojeno", "connected") : T("řadič neodpovídá", "controller not responding")}</span></div>
      <div class="grid wide">
        <dl class="kv"><dt>${T("Řadič", "Controller")}</dt><dd>${esc(d.dc_name || d.dc)}</dd><dt>${T("Holbox v doméně", "Holbox in the domain")}</dt><dd>${esc(d.name)}</dd>
          <dt>${T("Připojeno od", "Joined since")}</dt><dd>${d.since ? new Date(d.since * 1000).toLocaleString(LANG === "en" ? "en-GB" : "cs-CZ") : "–"}</dd></dl>
        <dl class="kv"><dt>${T("Uživatelé z domény", "Domain users")}</dt><dd><b>${d.users}</b></dd><dt>${T("Skupiny z domény", "Domain groups")}</dt><dd><b>${d.groups}</b></dd>
          <dt>${T("Přihlášení mimo doménu", "Sign-in outside the domain")}</dt><dd><b>${esc(d.workgroup)}\\${T("jméno", "name")}</b></dd></dl></div>
      ${d.trust ? "" : `<div class="notice bad" style="margin-top:10px">${T("Holbox se teď nespojí s řadičem domény – doménoví uživatelé se nepřihlásí. Místní uživatelé Holboxu se zatím přihlásí jako", "Holbox cannot reach the domain controller right now – domain users cannot sign in. Local Holbox users can meanwhile sign in as")} <b>${esc(d.name)}\\${T("jméno", "name")}</b>. ${T("Zkontroluj, že řadič běží.", "Check that the controller is running.")}</div>`}
      <div class="row" style="margin-top:12px"><button class="btn" id="adRe">${T("Ověřit spojení", "Check connection")}</button>
        <a class="btn" href="#shares">${T("Nastavit oprávnění u sdílených složek →", "Set permissions on shared folders →")}</a>
        <span class="spacer"></span><button class="btn danger" id="adLeave">${T("Odpojit od domény…", "Leave the domain…")}</button></div></div>
    <div class="card"><div class="card-head"><h2>${T("Uživatelé a skupiny z domény", "Domain users and groups")}</h2>
      <input id="adQ" autocomplete="off" placeholder="${T("Hledat…", "Search…")}" style="max-width:260px"></div>
      <div class="grid wide" id="adLists"><p class="muted">${T("Načítám…", "Loading…")}</p></div>
      <p class="muted" style="margin:10px 0 0">${T("Uživatele a skupiny spravuješ v doméně (ve Windows: Uživatelé a počítače služby Active Directory). Do sdílené složky je přidáš v jejím nastavení.", "Users and groups are managed in the domain (on Windows: Active Directory Users and Computers). Add them to a shared folder in its settings.")}</p></div></div>`;
  const lists = async () => {
    const q = encodeURIComponent($("#adQ").value.trim());
    try {
      const [g, u] = await Promise.all([api("/api/ad/list?kind=groups&q=" + q), api("/api/ad/list?kind=users&q=" + q)]);
      const col = (t, r, icn) => `<div><h3>${t} <span class="muted">${r.total}</span></h3><div class="ad-names">${r.items.map(n => `<span class="acc-c ${icn === "users" ? "grp" : "usr"}">${ic(icn, "sm")}${esc(n)}</span>`).join("") || `<span class="muted">–</span>`}${r.total > r.items.length ? `<span class="muted">${T("… a další – upřesni hledání", "… and more – refine the search")}</span>` : ""}</div></div>`;
      $("#adLists").innerHTML = col(T("Skupiny", "Groups"), g, "users") + col(T("Uživatelé", "Users"), u, "user");
    } catch (e) { $("#adLists").innerHTML = `<div class="err">${esc(e.message)}</div>`; }
  };
  let tmr = 0;
  $("#adQ").oninput = () => { clearTimeout(tmr); tmr = setTimeout(lists, 300); };
  lists();
  $("#adRe").onclick = () => render();
  $("#adLeave").onclick = () => {
    const box = modal(`<h2 data-noi18n>${T("Odpojit Holbox od domény", "Remove Holbox from the domain")}</h2><div data-noi18n>
      <p>${T("Doménoví uživatelé a skupiny ztratí přístup ke sdíleným složkám. Místní uživatelé Holboxu fungují dál.", "Domain users and groups lose access to shared folders. Local Holbox users keep working.")}</p>
      <p class="muted">${T("S účtem správce domény se Holbox z domény i řádně odhlásí. Bez něj se odpojí jen tady a jeho účet v doméně smaže správce sám.", "With a domain administrator account Holbox also signs out of the domain properly. Without it, it only disconnects here and the administrator deletes its account in the domain.")}</p>
      <div class="form-grid"><label>${T("Účet správce domény (nepovinné)", "Domain administrator (optional)")}<input id="alUser" autocomplete="off"></label>
        <label>${T("Heslo", "Password")}<input id="alPw" type="password" autocomplete="new-password"></label></div></div>
      <div class="err" id="alErr"></div><div class="modal-actions"><button class="btn" data-x>${T("Zrušit", "Cancel")}</button><button class="btn danger solid" id="alOk">${T("Odpojit", "Leave")}</button></div>`);
    box.querySelector("[data-x]").onclick = closeModal;
    $("#alOk").onclick = async () => {
      $("#alOk").disabled = true;
      try { const r = await api("/api/ad/leave", { method: "POST", body: { user: $("#alUser").value.trim(), password: $("#alPw").value } });
        closeModal(); toast(r.warning ? r.warning : T("Holbox už není v doméně", "Holbox left the domain"), !!r.warning); render();
      } catch (e) { $("#alErr").textContent = e.message; $("#alOk").disabled = false; }
    };
  };
};
