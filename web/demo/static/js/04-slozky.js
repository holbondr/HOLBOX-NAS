// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Ondrej Holba
"use strict";
// Holbox NAS – web: Prohlížeč souborů, Složky (šifrování), Sdílené složky, Historie akcí, Koš, Logy systému. Soubory js/01–10 se načítají v pořadí (index.html), sdílejí globální rozsah.
// ------------------------------------------------------------ File Station (jen čtení)
const FS = { path: "", view: "list", sort: "name", dir: 1, filter: "", hidden: false, sel: new Set(), mode: "browse" };
try { Object.assign(FS, JSON.parse(localStorage.getItem("mininas-fs") || "{}"), { filter: "", sel: new Set() }); } catch { }
const fsSave = () => { try { localStorage.setItem("mininas-fs", JSON.stringify({ path: FS.path, view: FS.view, sort: FS.sort, dir: FS.dir, hidden: FS.hidden, mode: FS.mode })); } catch { } };
const KIND_ICON = { pool: "⛁", dir: "📁", image: "🖼", heic: "📷", photo: "📷", pdf: "📕", video: "🎬", audio: "🎵", text: "📄", archive: "🗜", office: "📊", file: "📄" };
const fsUrl = (what, path, extra = "") => `/api/files/${what}?path=${encodeURIComponent(path)}${extra}`;
const join = (a, b) => a ? a + "/" + b : b;
// přepínač Procházet / Správce souborů (dva panely, 13-spravce.js)
const fsModeSeg = () => `<div class="row seg fs-mode"><button class="btn ${FS.mode !== "fm" ? "primary" : ""}" data-fsmode="browse">${ic("list", "sm")} ${tr("Procházet", "Browse")}</button><button class="btn ${FS.mode === "fm" ? "primary" : ""}" data-fsmode="fm">${ic("copy", "sm")} ${tr("Správce souborů", "File manager")}</button></div>`;
const fsModeBind = () => $$("[data-fsmode]").forEach(b => b.onclick = () => { if (FS.mode === b.dataset.fsmode) return; FS.mode = b.dataset.fsmode; fsSave(); main().innerHTML = `<div class="empty">${tr("Načítám…", "Loading…")}</div>`; render(); });
pages.files = async quiet => {
  if (FS.mode === "fm") return fmPage(quiet);
  let r;
  try { r = await api("/api/files?path=" + encodeURIComponent(FS.path)); }
  catch (e) { if (FS.path && !e.stale) { FS.path = ""; fsSave(); return pages.files(); } throw e; }
  if (FS.selPath !== r.path) { FS.sel = new Set(); FS.selPath = r.path; }
  FS.path = r.path; fsSave();
  let items = r.items.filter(i => FS.hidden || !i.hidden);
  if (FS.filter) items = items.filter(i => i.name.toLowerCase().includes(FS.filter.toLowerCase()));
  const key = { name: i => i.name.toLowerCase(), size: i => i.size, mtime: i => i.mtime }[FS.sort];
  items.sort((a, b) => (b.dir - a.dir) || (key(a) > key(b) ? 1 : key(a) < key(b) ? -1 : 0) * FS.dir);
  const parts = r.path ? r.path.split("/") : [];
  const crumbs = [`<a data-go="">Všechny pooly</a>`].concat(parts.map((p, i) => `<span class="muted">›</span><a data-go="${esc(parts.slice(0, i + 1).join("/"))}">${esc(i === 0 ? PL(p) : p)}</a>`)).join(" ");
  const files = items.filter(i => !i.dir), totalSize = files.reduce((a, i) => a + i.size, 0);
  const th = (k, l, cls = "") => `<th class="${cls} sortable" data-sort="${k}">${l}${FS.sort === k ? (FS.dir > 0 ? " ▲" : " ▼") : ""}</th>`;
  const bkBadge = i => i.backup ? ` <span class="badge info" title="Sem se ukládá záloha – jen pro čtení, soubory obnovíš stažením">záloha „${esc(i.backup)}“</span>` : "";
  const label = i => (i.kind === "pool" ? `${esc(i.label)} <span class="zname">${esc(i.name)}</span>` : esc(i.name)) + bkBadge(i);
  const fsLocked = `${ic("lock", "sm")} ${tr("Šifrovaná složka je zamčená – soubory uvidíš po odemčení na stránce <a href=\"#datasets\">Složky</a>.", "The encrypted folder is locked – you will see the files after unlocking it on the <a href=\"#datasets\">Folders</a> page.")}`;
  const list = `<div class="table-wrap"><table class="fs-table"><thead><tr>${r.path ? `<th style="width:30px"><input type="checkbox" id="fsAll" title="Vybrat vše"></th>` : ""}<th style="width:34px"></th>${th("name", "Název")}${th("size", "Velikost", "num")}${th("mtime", "Změněno")}<th></th></tr></thead><tbody>
    ${r.path ? `<tr class="fs-row" data-open=".."><td></td><td>↩</td><td colspan="4" class="muted">o úroveň výš</td></tr>` : ""}
    ${items.map(i => `<tr class="fs-row ${FS.sel.has(i.name) ? "sel" : ""}" data-open="${esc(i.name)}" data-kind="${i.kind}">${r.path ? `<td data-stop><input type="checkbox" class="fs-cb" data-n="${esc(i.name)}" ${FS.sel.has(i.name) ? "checked" : ""}></td>` : ""}<td class="fs-ic">${KIND_ICON[i.kind] || "📄"}</td><td>${label(i)}</td>
      <td class="num muted">${i.dir && i.kind !== "pool" ? "" : bytes(i.size)}</td><td class="muted">${dt(i.mtime)}</td>
      <td class="actions">${i.dir ? `<a class="btn sm" href="${fsUrl("zip", join(r.path, i.name))}" data-stop title="Stáhnout celou složku jako ZIP">ZIP</a>` : `<a class="btn sm" href="${fsUrl("raw", join(r.path, i.name), "&download=1")}" data-stop>Stáhnout</a>`}</td></tr>`).join("")
      || `<tr><td colspan="5" class="empty">${r.locked ? fsLocked : FS.filter ? "Nic neodpovídá filtru." : "Prázdná složka."}</td></tr>`}
    </tbody></table></div>`;
  const grid = `<div class="fs-grid">${r.path ? `<div class="fs-tile" data-open=".."><div class="fs-thumb">↩</div><div class="fs-name muted">o úroveň výš</div></div>` : ""}
    ${items.map(i => `<div class="fs-tile ${FS.sel.has(i.name) ? "sel" : ""}" data-open="${esc(i.name)}" data-kind="${i.kind}" title="${esc(i.name)}">${r.path ? `<input type="checkbox" class="fs-cb fs-tcb" data-stop data-n="${esc(i.name)}" ${FS.sel.has(i.name) ? "checked" : ""}>` : ""}
      <div class="fs-thumb">${i.kind === "image" || i.kind === "heic" || (i.kind === "video" && r.vthumbs) ? `<img loading="lazy" src="${fsUrl("thumb", join(r.path, i.name))}" alt="" data-fallback="${i.kind === "video" ? "🎬" : "📷"}">` : KIND_ICON[i.kind] || "📄"}</div>
      <div class="fs-name">${i.kind === "pool" ? esc(i.label) : esc(i.name)}${i.backup ? `<div>${bkBadge(i)}</div>` : ""}</div><div class="muted fs-meta">${i.dir && i.kind !== "pool" ? "složka" : bytes(i.size)}</div></div>`).join("")
      || `<div class="empty">${r.locked ? fsLocked : "Prázdná složka."}</div>`}</div>`;
  main().innerHTML = `
    <div class="row"><div><h1>Prohlížeč souborů</h1><p class="sub">${tr("Procházení souborů v poolech – náhled a stažení. Kopírování a přesun najdeš ve Správci souborů.", "Browse files in pools – preview and download. Copying and moving is in the File manager.")}</p></div><span class="spacer"></span>${fsModeSeg()}</div>
    <div class="card">
      <div class="fs-bar"><div class="crumbs">${crumbs}</div><span class="spacer"></span>
        <a class="btn sm primary hidden" id="fsSelZip" title="Vybrané složky a soubory v jednom ZIPu">⬇ Stáhnout vybrané (<span id="fsSelN">0</span>) – ZIP</a>
        ${r.path ? `<a class="btn sm" id="fsDirZip" href="${fsUrl("zip", r.path)}" title="Celá složka včetně podsložek – ZIP se tvoří průběžně">⬇ Celá složka (ZIP)</a>` : ""}
        <input id="fsFilter" placeholder="Hledat v této složce…" value="${esc(FS.filter)}">
        <label class="check" title="Zobrazit soubory začínající tečkou"><input type="checkbox" id="fsHidden" ${FS.hidden ? "checked" : ""}> skryté</label>
        <button class="btn sm" id="fsVthumbs" title="Obrázky z videí v dlaždicích – doinstaluje se na přání">🎬 Náhledy videí${r.vthumbs ? " ✓" : ""}</button>
        <div class="row seg"><button class="btn sm ${FS.view === "list" ? "primary" : ""}" data-view="list">☰ Seznam</button><button class="btn sm ${FS.view === "grid" ? "primary" : ""}" data-view="grid">▦ Dlaždice</button></div></div>
      ${r.backup ? `<div class="notice info fs-bk">🛟 <b>Záloha „<span data-noi18n>${esc(r.backup.name)}</span>“</b> – kopie ${esc(DL(r.backup.source))}${r.backup.last ? `, poslední záloha <span data-noi18n>${dt(r.backup.last)}</span>` : ""}. Soubor obnovíš stažením (nebo ZIP celé složky). Do této složky nic neukládej, další záloha by ji přepsala.</div>` : ""}
      <div class="muted fs-sum">${czN(items.filter(i => i.dir).length, "složka", "složky", "složek")} · ${czN(files.length, "soubor", "soubory", "souborů")} · ${bytes(totalSize)}${r.truncated ? " · zobrazeno prvních 5000" : ""}</div>
      ${FS.view === "grid" ? grid : list}
    </div>`;
  const open = name => {
    if (name === "..") { FS.path = parts.slice(0, -1).join("/"); FS.filter = ""; return render(); }
    const it = items.find(i => i.name === name);
    if (it.dir) { FS.path = join(r.path, name); FS.filter = ""; return render(); }
    fsPreview(r.path, items.filter(i => !i.dir), name);
  };
  $$("[data-open]").forEach(el => el.onclick = e => { if (!e.target.closest("[data-stop]")) open(el.dataset.open); });
  $$("[data-go]").forEach(a => a.onclick = () => { FS.path = a.dataset.go; FS.filter = ""; render(); });
  $$("[data-sort]").forEach(t => t.onclick = () => { FS.dir = FS.sort === t.dataset.sort ? -FS.dir : 1; FS.sort = t.dataset.sort; render(); });
  $$("[data-view]").forEach(b => b.onclick = () => { FS.view = b.dataset.view; render(); });
  $("#fsHidden").onchange = e => { FS.hidden = e.target.checked; render(); };
  const selUpdate = () => {
    const n = FS.sel.size, b = $("#fsSelZip");
    b.classList.toggle("hidden", !n); $("#fsSelN").textContent = n;
    b.href = fsUrl("zip", r.path) + [...FS.sel].map(x => "&item=" + encodeURIComponent(x)).join("");
    $$(".fs-cb").forEach(c => { c.checked = FS.sel.has(c.dataset.n); c.closest(".fs-row, .fs-tile").classList.toggle("sel", c.checked); });
    const all = $("#fsAll"); if (all) { all.checked = n > 0 && n === items.length; all.indeterminate = n > 0 && n < items.length; }
  };
  $$(".fs-cb").forEach(c => c.onclick = e => { e.stopPropagation(); c.checked ? FS.sel.add(c.dataset.n) : FS.sel.delete(c.dataset.n); selUpdate(); });
  $("#fsAll")?.addEventListener("click", e => { e.stopPropagation(); FS.sel = e.target.checked ? new Set(items.map(i => i.name)) : new Set(); selUpdate(); });
  selUpdate();
  $("#fsVthumbs").onclick = () => vthumbsDialog();
  fsModeBind();
  const f = $("#fsFilter"); f.oninput = () => { FS.filter = f.value; clearTimeout(f._t); f._t = setTimeout(() => { render().then(() => { const g = $("#fsFilter"); if (!g) return; g.focus(); g.setSelectionRange(g.value.length, g.value.length); }).catch(() => { }); }, 250); };
};
async function fsPreview(dir, files, name) {
  const idx = files.findIndex(i => i.name === name), it = files[idx], p = join(dir, name);
  const raw = fsUrl("raw", p), dl = fsUrl("raw", p, "&download=1");
  let body = "";
  if (it.kind === "image") body = `<img class="fs-big" src="${raw}" alt="">`;
  else if (it.kind === "heic") body = `<img class="fs-big" src="${fsUrl("thumb", p, "&big=1")}" alt="">`;   // HEIC prohlížeče neumí – převedený náhled, stáhne se originál
  else if (it.kind === "video") body = `<video class="fs-big" src="${raw}" controls autoplay></video>`;
  else if (it.kind === "audio") body = `<audio src="${raw}" controls autoplay style="width:100%"></audio>`;
  else if (it.kind === "pdf") body = `<iframe class="fs-pdf" src="${raw}"></iframe>`;
  else if (it.kind === "text") {
    let t = "";
    try { const res = await fetch(raw, { headers: { Range: "bytes=0-200000" } }); t = await res.text(); } catch (e) { t = "Nelze načíst: " + e.message; }
    body = `<pre class="log fs-text">${esc(t)}${it.size > 200000 ? "\n\n… (zobrazeno prvních 200 kB)" : ""}</pre>`;
  } else body = `<div class="empty"><div style="font-size:52px">${KIND_ICON[it.kind] || "📄"}</div>Náhled tohoto typu souboru není k dispozici – stáhni si ho.</div>`;
  const box = modal(`<div class="card-head"><h2 style="overflow-wrap:anywhere">${esc(name)}</h2><span class="muted">${bytes(it.size)} · ${dt(it.mtime)}</span></div>
    <div class="fs-prev">${body}</div>
    <div class="modal-actions"><button class="btn" id="fsPrev" ${idx > 0 ? "" : "disabled"}>‹ Předchozí</button><button class="btn" id="fsNext" ${idx < files.length - 1 ? "" : "disabled"}>Další ›</button>
      <span class="spacer"></span><a class="btn primary" href="${dl}">Stáhnout</a><button class="btn" data-x>Zavřít</button></div>`, true);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#fsPrev").onclick = () => fsPreview(dir, files, files[idx - 1].name);
  $("#fsNext").onclick = () => fsPreview(dir, files, files[idx + 1].name);
  box.onkeydown = null;
  document.onkeydown = e => { if ($("#modal").classList.contains("hidden") || !box.querySelector(".fs-prev")) { document.onkeydown = null; return; }
    if (e.target.matches && e.target.matches("input, textarea, select")) return;
    if (e.key === "ArrowLeft" && idx > 0) fsPreview(dir, files, files[idx - 1].name);
    if (e.key === "ArrowRight" && idx < files.length - 1) fsPreview(dir, files, files[idx + 1].name); };
}

// ------------------------------------------------------------ Složky (datasety)
pages.datasets = async () => {
  const [ds, sh, sn] = await Promise.all([api("/api/datasets"), api("/api/shares").catch(() => ({ shares: [] })), api("/api/snapshots").catch(() => ({ policies: {} }))]);
  const shOf = d => sh.shares.filter(x => x.dataset === d).map(x => x.name);
  const snapOf = d => { const p = sn.policies[d] || {}; return (+p.hourly || 0) + (+p.daily || 0) > 0; };
  main().innerHTML = `
    <div class="row"><div><h1>Složky (datasety)</h1><p class="sub">Každá složka má vlastní místo, snapshoty a sdílení v síti</p></div><span class="spacer"></span>
      <button class="btn primary" id="newDs" ${ds.length ? "" : "disabled"}>+ Nová složka</button></div>
    <div class="card ds-card"><div class="table-wrap"><table class="ds-table"><thead><tr><th>Název</th><th class="num">Využito</th><th class="num">Kvóta</th><th>Sdílení</th><th>Snapshoty</th><th></th></tr></thead><tbody>
    ${ds.map(d => {
      const encB = d.enc ? (d.locked && d.enc_root ? ` <span class="badge warn" title="Šifrovaná složka je zamčená – data nejdou číst ani sdílet, dokud ji neodemkneš">${ic("lock","sm")}<span>zamčená</span></span>`
        : ` <span class="badge info" title="${d.enc_root ? (d.auto ? "Šifrovaná – po startu NASu se odemyká sama" : "Šifrovaná – po startu NASu ji odemkni heslem") : "Šifrovaná (je uvnitř šifrované složky)"}">${ic("lock","sm")}<span>šifrovaná</span></span>`) : "";
      const acts = `<td class="actions">${d.enc_root ? (d.locked ? `<button class="btn sm primary" data-unlock="${esc(d.name)}">Odemknout…</button>` : `<button class="btn sm" data-lock="${esc(d.name)}">Zamknout</button>`) : ""}<button class="btn sm" data-edit="${esc(d.name)}">Upravit</button>${d.root ? "" : `<button class="btn sm danger" data-del="${esc(d.name)}">Smazat</button>`}</td>`;
      if (d.root) {                                     // záhlaví poolu: zaplnění a volné místo jednou pro všechny jeho složky
        const tot = (d.used || 0) + (d.avail || 0), pct = tot ? Math.round(d.used / tot * 100) : 0;
        return `<tr class="ds-pool"><td colspan="5"><div class="dsp"><span class="dsp-ic">${ic("storage", "sm")}</span><b>${esc(DL(d.name))}</b><span class="badge">pool</span>${encB}
          <div class="dsp-cap">${pctBar(pct)}<span data-noi18n>${tr(`využito <b>${bytes(d.used)}</b> · volno <b>${bytes(d.avail)}</b> z ${bytes(tot)}`, `used <b>${bytes(d.used)}</b> · free <b>${bytes(d.avail)}</b> of ${bytes(tot)}`)}</span></div></div></td>${acts}</tr>`;
      }
      const parts = d.name.split("/"), depth = parts.length - 1, pool = ds.find(x => x.root && x.name === parts[0]) || {};
      const qp = d.quota ? Math.round(d.used / d.quota * 100) : 0, sp = pool.used ? Math.max(1, Math.round(d.used / pool.used * 100)) : 0;
      return `<tr class="ds-row"><td><div class="dsn" style="--dep:${depth - 1}"><span class="dsn-ic">${ic("folder", "sm")}</span><span class="dsn-t" data-noi18n>${esc(parts[parts.length - 1])}</span>${encB}${d.backup ? ` <span class="badge info" title="Sem se ukládá záloha – soubory neměň, další záloha by je přepsala">záloha „${esc(d.backup)}“</span>` : ""}</div></td>
      <td class="num"><div class="dsu"><span>${bytes(d.used)}</span>${d.quota ? pctBar(qp) : `<div class="bar soft" title="${tr(`${sp} % z využitého místa poolu`, `${sp} % of the pool's used space`)}"><span style="width:${sp}%"></span></div>`}</div></td>
      <td class="num">${d.quota ? `<b>${bytes(d.quota)}</b><div class="dsq ${qp >= 95 ? "t-hot" : qp >= 80 ? "t-warm" : "muted"}">${tr(`volno ${bytes(d.avail)}`, `${bytes(d.avail)} free`)}</div>` : `<span class="muted">–</span>`}</td>
      <td>${d.backup ? "" : shOf(d.name).length ? shOf(d.name).map(n => `<span class="badge info" data-noi18n>${esc(n)}</span>`).join(" ") : `<a class="muted" href="#shares">nesdílená</a>`}</td>
      <td>${d.backup ? `<span class="muted">–</span>` : snapOf(d.name) ? `<span class="badge ok">automaticky</span>` : `<a class="badge warn" href="#snapshots" title="Bez snapshotů nejde vrátit smazané nebo přepsané soubory">vypnuté</a>`}</td>
      ${acts}</tr>`;
    }).join("")
      || `<tr><td colspan="6" class="empty">${emptyArt("folder", "Žádné složky – nejdřív vytvoř pool v Úložišti.")}</td></tr>`}
    </tbody></table></div></div>`;
  $("#newDs").onclick = () => dsDialog(ds);
  $$("[data-unlock]").forEach(b => b.onclick = () => encUnlockDialog(b.dataset.unlock));
  $$("[data-lock]").forEach(b => b.onclick = () => confirmBox((LANG === "en" ? "Lock " : "Zamknout ") + DL(b.dataset.lock),
    "Složka se odpojí a data v ní nepůjde číst ani sdílet, dokud ji znovu neodemkneš heslem. Otevřené soubory přes síť zavři.", "Zamknout",
    () => api("/api/datasets/lock", { method: "POST", body: { name: b.dataset.lock } })));
  $$("[data-edit]").forEach(b => b.onclick = () => dsDialog(ds, ds.find(d => d.name === b.dataset.edit)));
  $$("[data-del]").forEach(b => b.onclick = () => {
    const n = b.dataset.del, short = n.split("/").pop();
    const shn = sh.shares.filter(x => x.dataset === n || x.dataset.startsWith(n + "/")).map(x => x.name);
    confirmBox((LANG === "en" ? "Delete folder " : "Smazat složku ") + DL(n), tr("Smaže složku, <b>všechny soubory v ní</b>, podsložky i snapshoty.", "Deletes the folder, <b>all files in it</b>, subfolders and snapshots.")
      + (shn.length ? " " + tr(`Zruší se i sdílení v síti: <b data-noi18n>${shn.map(esc).join(", ")}</b>.`, `Network sharing is removed too: <b data-noi18n>${shn.map(esc).join(", ")}</b>.`) : ""), tr("Smazat", "Delete"),
      v => api("/api/datasets", { method: "DELETE", body: { name: n, confirm: v, drop_shares: shn.length > 0 } }), short);
  });
};
function dsDialog(all, d) {
  const comp = c => ["lz4", "zstd", "gzip", "off"].map(x => `<option ${x === c ? "selected" : ""}>${x}</option>`).join("");
  const box = modal(`<h2>${d ? "Upravit " + esc(DL(d.name)) : "Nová složka"}</h2><div class="form-grid">
    ${d ? "" : `<label>Umístění<select id="dParent">${all.filter(x => !x.locked).map(x => `<option value="${esc(x.name)}">${esc(DL(x.name))}</option>`).join("")}</select></label><label>Název<input id="dName" placeholder="např. Dokumenty"></label>
      <label class="check full"><input type="checkbox" id="dShare" checked> <span class="ck"><span>Sdílet v síti</span><small class="hint">Složku uvidíš ve Windows, na Macu i v telefonu – přístup mají všichni uživatelé NASu (změníš v Sdílené složky nebo u uživatele).</small></span></label>
      <label class="check full"><input type="checkbox" id="dSnap" checked> <span class="ck"><span>Automatické snapshoty</span><small class="hint">Každou hodinu (24 posledních) a denně (30 dní) – smazané nebo přepsané soubory půjde vrátit.</small></span></label>`}
    <label>Kvóta (prázdné = bez omezení)${quotaField(d && d.quota, 'id="dQuota"')}</label>
    <details class="full d-adv"><summary class="muted">Pokročilé</summary><label style="margin-top:8px">Komprese<select id="dComp">${comp(d ? d.compression : "lz4")}</select></label></details>
    ${d ? (d.enc_root ? `<div class="full enc-box"><b>${ic("lock", "sm")} Šifrování</b>
        <label class="check"><input type="checkbox" id="dAuto" ${d.auto ? "checked" : ""}> <span class="ck"><span>Odemykat automaticky po startu NASu</span><small class="hint">Pohodlné – heslo se uloží v systému NASu. Chrání pak jen při krádeži samotných datových disků, ne celého NASu.</small></span></label>
        <label class="d-autopw">Heslo složky (pro zapnutí automatického odemykání)<input type="password" id="dAutoPw" autocomplete="new-password"></label>
        <button class="btn sm" type="button" id="dChPw">Změnit heslo…</button></div>` : "")
      : `<label class="check full"><input type="checkbox" id="dEnc"> <span class="ck"><span>Šifrovat</span><small class="hint">Data jsou na discích zašifrovaná – bez hesla je nikdo nepřečte (krádež NASu, vyřazený disk, záloha u rodiny). Zapomenuté heslo = data jsou ztracená.</small></span></label>
        <p class="muted full d-encpar" style="margin:0">Umístění je šifrované – nová složka v něm bude šifrovaná sama (stejným heslem).</p>
        <label class="d-enc">Heslo (aspoň 8 znaků)<input type="password" id="dPw" autocomplete="new-password"></label>
        <label class="d-enc">Heslo znovu<input type="password" id="dPw2" autocomplete="new-password"></label>
        <label class="check full d-enc"><input type="checkbox" id="dAuto"> <span class="ck"><span>Odemykat automaticky po startu NASu</span><small class="hint">Bez zaškrtnutí ji po každém restartu odemkneš heslem na stránce Složky (nejbezpečnější).</small></span></label>`}
    </div>
    <div class="err" id="dErr"></div><div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="dOk">Uložit</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  const sync = () => {
    if (d) { if ($(".d-autopw", box)) $(".d-autopw", box).style.display = $("#dAuto").checked && !d.auto ? "" : "none"; return; }
    const par = all.find(x => x.name === $("#dParent").value) || {};
    $(".d-encpar", box).style.display = par.enc ? "" : "none";
    $("#dEnc").closest("label").style.display = par.enc ? "none" : "";
    $$(".d-enc", box).forEach(e => e.style.display = $("#dEnc").checked && !par.enc ? "" : "none");
  };
  if (d) { $("#dAuto")?.addEventListener("change", sync); $("#dChPw")?.addEventListener("click", () => encPasswordDialog(d.name)); }
  else { $("#dParent").onchange = sync; $("#dEnc").onchange = sync; }
  sync();
  $("#dOk").onclick = async () => {
    const ok = $("#dOk"); ok.disabled = true;
    try {
      if (d) {
        await api("/api/datasets", { method: "PATCH", body: { name: d.name, quota: quotaVal($("#dQuota")), compression: $("#dComp").value } });
        if (d.enc_root && $("#dAuto").checked !== !!d.auto)
          await api("/api/datasets/autounlock", { method: "POST", body: { name: d.name, on: $("#dAuto").checked, password: $("#dAutoPw").value } });
        closeModal(); toast("Uloženo"); render();
      } else {
        const par = all.find(x => x.name === $("#dParent").value) || {}, enc = $("#dEnc").checked && !par.enc;
        if (enc && $("#dPw").value !== $("#dPw2").value) throw new Error(LANG === "en" ? "Passwords do not match" : "Hesla se neshodují");
        const name = $("#dName").value.trim(), full = $("#dParent").value + "/" + name, pw = enc ? $("#dPw").value : "";
        await api("/api/datasets", { method: "POST", body: { parent: $("#dParent").value, name, quota: quotaVal($("#dQuota")), compression: $("#dComp").value,
          encrypt: enc, password: pw, auto: enc && $("#dAuto").checked } });
        const extra = [];
        if ($("#dSnap").checked) await api("/api/snapshots/policy", { method: "POST", body: { dataset: full, hourly: 24, daily: 30 } }).catch(e => extra.push(e.message));
        if ($("#dShare").checked) await api("/api/shares", { method: "POST", body: { name, dataset: full, comment: "", smb: true, nfs: false, readonly: false,
          guest: false, trash: true, nfs_clients: NFS_DEFAULT, access: { mode: "all", users: {} } } }).catch(e => extra.push((LANG === "en" ? "Sharing: " : "Sdílení: ") + e.message));
        if (enc) encRecoveryDialog(full, pw); else { closeModal(); toast($("#dShare").checked && !extra.length ? (LANG === "en" ? "Folder created and shared – " : "Složka vytvořena a nasdílena – ") + "\\\\" + (hostIP || location.hostname) + "\\" + name: "Uloženo"); }
        if (extra.length) toast(extra.join(" · "), true);
        render();
      }
    } catch (e) { $("#dErr").textContent = e.message; ok.disabled = false; }
  };
}
// Po vytvoření šifrované složky: záchranný list s heslem (vytvoří se v prohlížeči, na NAS se neukládá)
function encRecoveryDialog(name, pw, changed) {
  const en = LANG === "en", txt = (en
    ? `Holbox NAS – encrypted folder\n\nFolder:   ${name}\nNAS:      ${HOST}\n${changed ? "Changed: " : "Created: "} ${new Date().toLocaleString("en-GB")}\nPassword: ${pw}\n\nWithout this password nobody (not even the NAS author) can read the data. Keep this sheet safe, e.g. printed and stored away from the NAS.\nUnlock: Holbox NAS → Folders → Unlock…\n`
    : `Holbox NAS – šifrovaná složka\n\nSložka:   ${name}\nNAS:      ${HOST}\n${changed ? "Změněno:  " : "Vytvořeno:"} ${new Date().toLocaleString("cs-CZ")}\nHeslo:    ${pw}\n\nBez tohoto hesla data nikdo nepřečte (ani autor Holbox NAS). Ulož si list bezpečně, třeba vytištěný a mimo NAS.\nOdemčení: Holbox NAS → Složky → Odemknout…\n`);
  const box = modal(`<h2>${ic("lock", "sm")} ${changed ? tr("Heslo složky změněno", "Folder password changed") : "Šifrovaná složka vytvořena"}</h2>${changed ? `<p>${tr("Staré heslo už neplatí – starý záchranný list skartuj.", "The old password no longer works – shred the old rescue sheet.")}</p>` : ""}
    <p>Heslo si ulož – <b>bez něj se k datům nikdo nedostane</b> a obnovit ho nejde. Stáhni si záchranný list a ulož ho mimo NAS (třeba vytištěný).</p>
    <p class="muted" style="font-size:12.5px" data-noi18n>${tr("Souhrnný záchranný list se všemi hesly kdykoli vytiskneš v Nastavení → Zabezpečení → Záchranný list.", "You can print a combined rescue sheet with all passwords at any time in Settings → Security → Rescue sheet.")}</p>
    <div class="modal-actions"><button class="btn" id="erDl">Stáhnout záchranný list</button><button class="btn primary" data-x>Hotovo</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#erDl").onclick = () => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([txt], { type: "text/plain" }));
    a.download = `holbox-zachranny-list-${name.replace(/\//g, "_")}.txt`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000); };
}
function encUnlockDialog(name) {
  const box = modal(`<h2 data-noi18n>${ic("unlock", "sm")} ${LANG === "en" ? "Unlock" : "Odemknout"} ${esc(DL(name))}</h2>
    <label>Heslo složky<input type="password" id="euPw" autocomplete="new-password"></label>
    <div class="err" id="euErr"></div><div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="euOk">Odemknout</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  const go = async () => { const ok = $("#euOk"); ok.disabled = true;
    try { await api("/api/datasets/unlock", { method: "POST", body: { name, password: $("#euPw").value } }); closeModal(); toast(LANG === "en" ? "Unlocked" : "Odemčeno"); render(); }
    catch (e) { $("#euErr").textContent = e.message; ok.disabled = false; $("#euPw").select(); } };
  $("#euOk").onclick = go; $("#euPw").onkeydown = e => { if (e.key === "Enter") go(); }; $("#euPw").focus();
}
function encPasswordDialog(name) {
  const box = modal(`<h2 data-noi18n>${LANG === "en" ? "Change password" : "Změnit heslo"} – ${esc(DL(name))}</h2>
    <label>Současné heslo<input type="password" id="epOld" autocomplete="new-password"></label>
    <label style="margin-top:10px">Nové heslo (aspoň 8 znaků)<input type="password" id="epNew" autocomplete="new-password"></label>
    <label style="margin-top:10px">Nové heslo znovu<input type="password" id="epNew2" autocomplete="new-password"></label>
    <div class="err" id="epErr"></div><div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="epOk">Změnit heslo</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#epOk").onclick = async () => {
    if ($("#epNew").value !== $("#epNew2").value) return $("#epErr").textContent = LANG === "en" ? "Passwords do not match" : "Hesla se neshodují";
    const ok = $("#epOk"); ok.disabled = true;
    try { await api("/api/datasets/password", { method: "POST", body: { name, old: $("#epOld").value, new: $("#epNew").value } });
      encRecoveryDialog(name, $("#epNew").value, true); render(); }
    catch (e) { $("#epErr").textContent = e.message; ok.disabled = false; }
  };
}

// ------------------------------------------------------------ Sdílené složky
// sdílení seskupená podle poolu (pořadí poolů jako na stránce Složky), uvnitř podle abecedy
function shGroups(shares, ds) {
  const poolOf = x => String(x.dataset || x.path.replace(/^\//, "")).split("/")[0];
  const order = ds.filter(d => d.root).map(d => d.name), gs = [];
  shares.forEach(x => { const p = poolOf(x); let g = gs.find(y => y.pool === p); if (!g) gs.push(g = { pool: p, items: [] }); g.items.push(x); });
  gs.forEach(g => g.items.sort((a, b) => a.name.localeCompare(b.name, "cs", { sensitivity: "base" })));
  return gs.sort((a, b) => (order.indexOf(a.pool) + 1 || 999) - (order.indexOf(b.pool) + 1 || 999));
}
pages.shares = async () => {
  const [s, ds] = await Promise.all([api("/api/shares"), api("/api/datasets")]);
  NFS_DEFAULT = s.nfs_default || NFS_DEFAULT;                 // síť, ve které NAS je
  const ip = hostIP || location.hostname;
  // adresa pro připojení s tlačítkem Kopírovat (stejně jako u FTP); popisek = pro jaký systém
  const shCp = (v, os) => `<div class="sh-cp"><span class="sh-os">${os}</span><code data-noi18n>${esc(v)}</code><button type="button" class="btn sm ghost" data-shcopy="${esc(v)}" title="${tr("Kopírovat", "Copy")}">⧉</button></div>`;
  main().innerHTML = `
    <div class="row"><div><h1>Sdílené složky</h1><p class="sub">Přístup ze sítě přes SMB (Windows, Linux, Mac, telefon) a NFS (Linux)</p></div><span class="spacer"></span>
      <button class="btn primary" id="newShare" ${ds.length ? "" : "disabled"}>+ Nové sdílení</button></div>
    ${s.smb_password_set || s.users.some(u => u !== s.smb_user) ? "" : `<div class="notice">Uživatel SMB <b>${esc(s.smb_user)}</b> ještě nemá heslo – bez něj se ke sdílení (kromě veřejného) nepřipojíš. <button class="btn sm" id="smbPw2">Nastavit heslo</button></div>`}
    <div class="card"><div class="table-wrap"><table><thead><tr><th>Název</th><th>Složka</th><th>Protokoly</th><th>Přístup</th><th>Jak se připojit</th><th></th></tr></thead><tbody>
    ${shGroups(s.shares, ds).map(g => `<tr class="sh-pool"><td colspan="6"><div class="dsp"><span class="dsp-ic">${ic("storage", "sm")}</span><b data-noi18n>${esc(PL(g.pool))}</b><span class="muted">${tr(czN(g.items.length, "sdílení", "sdílení", "sdílení"), `${g.items.length} ${g.items.length === 1 ? "share" : "shares"}`)}</span></div></td></tr>` + g.items.map(x => `<tr class="sh-row"><td><div class="shn"><span class="shn-ic${x.smb ? "" : " nfs"}">${ic("share", "sm")}</span><div><b data-noi18n>${esc(x.name)}</b>${x.comment ? `<div class="muted" data-noi18n>${esc(x.comment)}</div>` : ""}</div></div></td>
      <td><span class="shf" title="${esc(x.path)}">${ic("folder", "sm")}<span data-noi18n>${(r => r.length ? esc(r.join(" › ")) : `<i>${tr("celý pool", "whole pool")}</i>`)(String(x.dataset || x.path.replace(/^\//, "")).split("/").slice(1))}</span></span></td>
      <td>${x.missing ? `<span class="badge warn" data-noi18n title="${tr("Pool s touto složkou není připojený – sdílení teď nefunguje. Po zapojení disků a importu poolu začne samo fungovat.", "The pool with this folder is not connected – the share does not work now. It will work again once the disks are connected and the pool is imported.")}">${tr("nedostupné – pool není připojený", "unavailable – pool not connected")}</span> ` : ""}${x.locked ? `<span class="badge warn" title="Šifrovaná složka je zamčená – sdílení funguje až po odemčení na stránce Složky">${ic("lock","sm")}<span>zamčeno</span></span> ` : ""}${x.smb ? "<span class='badge info'>SMB</span> " : ""}${x.nfs ? "<span class='badge info'>NFS</span>" : ""}${x.smb && x.timemachine ? ` <span class="badge info" title="Mac sem zálohuje přes Time Machine">Time Machine</span>` : ""}${x.dlna ? ` <span class="badge info" data-noi18n title="${tr("Televize a přehrávače v síti vidí tuto složku (DLNA)", "TVs and players in the network see this folder (DLNA)")}">${tr("TV (DLNA)", "TV (DLNA)")}</span>` : ""}${x.ftp_anon ? ` <span class="badge warn" data-noi18n title="${esc(anonTxt(x.readonly ? "ro" : x.ftp_anon))} – ${tr("jen z místní sítě, platí při zapnutém FTP", "local network only, works while FTP is on")}">${tr("FTP bez hesla", "FTP without password")}</span>` : ""}${x.smb && x.trash ? ` <a class="badge" href="#trash" data-audit-link title="Koš je zapnutý – smazané soubory jdou obnovit">${ic("trash","sm")}<span>koš</span></a>` : ""}${x.smb && x.audit ? ` <a class="badge" href="#logs" data-audit-link title="Protokol změn je zapnutý – zobrazit v Logách systému">${ic("log","sm")}<span>protokol</span></a>` : ""}</td>
      <td>${x.readonly ? "<span class='badge'>jen čtení</span> " : "<span class='badge ok'>čtení i zápis</span> "}${!x.smb ? "" : x.guest ? "<span class='badge warn'>veřejné</span>"
        : x.access && x.access.mode === "custom" && ![x.access.users, x.access.groups, x.access.ad].some(a => Object.keys(a || {}).length) ? `<span class="badge warn" data-noi18n title="${tr("Uživatel nebo skupina s přístupem už neexistuje – vyber nové přes Upravit", "The user or group with access no longer exists – choose new ones in Edit")}">${tr("nikdo nemá přístup", "nobody has access")}</span>`
        : x.access && x.access.mode === "custom" ? `<div class="acc-who">${[...Object.entries(x.access.groups || {}).map(([g, a]) => `<span class="acc-c grp" title="${LANG === "en" ? "group" : "skupina"}">${ic("users","sm")}<span data-noi18n>${esc(g)}</span> <i>${a === "rw" && !x.readonly ? "zápis" : "čtení"}</i></span>`),
            ...Object.entries(x.access.ad || {}).map(([k, a]) => `<span class="acc-c ${k.startsWith("@") ? "grp" : "usr"} dom" title="${k.startsWith("@") ? tr("skupina z domény", "domain group") : tr("uživatel z domény", "domain user")}">${ic(k.startsWith("@") ? "users" : "user", "sm")}<span data-noi18n>${esc(k.replace(/^@/, ""))}</span> <i>${a === "rw" && !x.readonly ? "zápis" : "čtení"}</i></span>`),
            ...Object.entries(x.access.users).sort((a, b) => (b[0] === s.smb_user) - (a[0] === s.smb_user)).map(([u, a]) => `<span class="acc-c ${u === s.smb_user ? "main" : "usr"}" title="${u === s.smb_user ? (LANG === "en" ? "main NAS account" : "hlavní účet NASu") : (LANG === "en" ? "user" : "uživatel")}">${ic("user","sm")}<span data-noi18n>${esc(u)}</span> <i>${a === "rw" && !x.readonly ? "zápis" : "čtení"}</i></span>`)].join("")}</div>`
          : `<div class="acc-who"><span class="acc-c usr">${ic("users","sm")}všichni uživatelé</span></div>`}${x.nfs ? `<div class="acc-who">${nfsWho(x.nfs_clients)}</div>` : ""}</td>
      <td class="sh-addr">${x.smb ? shCp(`\\\\${ip}\\${x.name}`, "Windows") + shCp(`smb://${ip}/${x.name}`, "Mac / Linux") : ""}${x.nfs ? shCp(`${ip}:${x.path}`, "NFS") : ""}</td>
      <td class="actions"><button class="btn sm" data-edit="${esc(x.name)}">Upravit</button><button class="btn sm danger" data-del="${esc(x.name)}">${LANG === "en" ? "Stop sharing" : "Zrušit sdílení"}</button></td></tr>`).join("")).join("")
      || `<tr><td colspan="6" class="empty">${emptyArt("share", "Zatím nic není sdílené.")}</td></tr>`}
    </tbody></table></div></div>
    <div class="card block" id="ftpCard" data-noi18n><div class="card-head"><h2>⇅ ${tr("FTP a SFTP", "FTP and SFTP")}</h2><span class="badge" id="ftpBadge">…</span></div><div id="ftpBody" class="muted">${tr("Načítám…", "Loading…")}</div></div>
    ${s.shares.some(x => x.dlna) ? `<div class="card block" id="dlnaCard" data-noi18n><div class="card-head"><h2>📺 ${tr("Pro televize (DLNA)", "For TVs (DLNA)")}</h2><span class="badge" id="dlnaBadge">…</span></div><div id="dlnaBody" class="muted">${tr("Načítám…", "Loading…")}</div></div>` : ""}
    <div class="grid block">
      ${s.users.some(u => u !== s.smb_user) ? `<div class="card"><h2>Připojení</h2><dl class="kv"><dt>Připojená zařízení</dt><dd>${s.sessions}</dd></dl>
        <p class="muted" style="margin:8px 0 0">Ke složkám se přihlašuješ jménem a heslem uživatele ze stránky <a href="#users">Uživatelé</a>.</p></div>`
      : `<div class="card"><h2>Uživatel SMB</h2><dl class="kv"><dt>Jméno</dt><dd><b>${esc(s.smb_user)}</b></dd><dt>Heslo</dt><dd>${s.smb_password_set ? "nastaveno" : "<span class='badge warn'>nenastaveno</span>"}</dd><dt>Připojená zařízení</dt><dd>${s.sessions}</dd></dl>
        <button class="btn block" id="smbPw">Změnit heslo</button></div>`}
      <div class="card"><h2>Tip: Předchozí verze</h2><p class="muted">Ve Windows klikni pravým na soubor ve sdílené složce → <b>Vlastnosti → Předchozí verze</b>. Uvidíš tam snapshoty a můžeš soubor obnovit.</p></div>
    </div>`;
  const pw = () => {
    const box = modal(`<h2>Heslo SMB uživatele ${esc(s.smb_user)}</h2><label>Nové heslo<input type="password" id="pw1" autocomplete="new-password"></label><label style="margin-top:10px">Znovu<input type="password" id="pw2" autocomplete="new-password"></label>
      <div class="err" id="pwErr"></div><div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="pwOk">Uložit</button></div>`);
    box.querySelector("[data-x]").onclick = closeModal;
    $("#pwOk").onclick = async () => {
      if ($("#pw1").value !== $("#pw2").value) return $("#pwErr").textContent = "Hesla se neshodují";
      try { await api("/api/shares/password", { method: "POST", body: { password: $("#pw1").value } }); closeModal(); toast("Heslo nastaveno"); render(); }
      catch (e) { $("#pwErr").textContent = e.message; }
    };
  };
  $("#smbPw")?.addEventListener("click", pw); $("#smbPw2")?.addEventListener("click", pw);
  $("#newShare").onclick = () => shareDialog(ds, null, s.users, s.groups, s.shares, s.ad_domain);
  $$("[data-shcopy]").forEach(b => b.onclick = () => {
    const v = b.dataset.shcopy, ok = () => toast(tr("Zkopírováno", "Copied") + ": " + v);
    const old = () => { const t = document.createElement("textarea"); t.value = v; document.body.appendChild(t); t.select();
      const r = document.execCommand("copy"); t.remove(); r ? ok() : toast(tr("Kopírování nejde – označ text ručně", "Copying failed – select the text manually"), true); };
    navigator.clipboard ? navigator.clipboard.writeText(v).then(ok, old) : old();
  });
  if ($("#dlnaCard")) dlnaCard();
  ftpCard(ip);
  $$("[data-edit]").forEach(b => b.onclick = () => shareDialog(ds, s.shares.find(x => x.name === b.dataset.edit), s.users, s.groups, s.shares, s.ad_domain));
  $$("[data-audit-link][href='#logs']").forEach(a => a.onclick = () => { LOGF.source = "smbaudit"; LOGF.q = ""; });
  $$("[data-del]").forEach(b => b.onclick = () => confirmBox("Zrušit sdílení " + b.dataset.del, "Složka přestane být dostupná ze sítě. <b>Data zůstanou</b> na disku.", "Zrušit sdílení",
    () => api("/api/shares", { method: "DELETE", body: { name: b.dataset.del } })));
};
// anonymní FTP (pole ftp_anon u sdílení): co smí ten, kdo se připojí bez hesla
const anonTxt = m => ({ ro: tr("jen stahovat", "download only"), add: tr("stahovat a nahrávat, bez mazání a přepisování", "download and upload, no deleting or overwriting"),
  rw: tr("stahovat, nahrávat, mazat i přepisovat", "download, upload, delete and overwrite") })[m] || "";
// FTP a SFTP: zapnutí, stav, jak se připojit, kdo se přihlásí (stejní uživatelé, hesla a oprávnění jako sdílení SMB)
async function ftpCard(ip, again) {
  let d;
  try { d = await api("/api/ftp"); } catch (e) { if ($("#ftpBody")) $("#ftpBody").textContent = e.message; return; }
  if (!$("#ftpCard") || (again && $("#ftpCard").contains(document.activeElement) && document.activeElement.tagName === "INPUT")) return;
  const on = d.ftp || d.sftp, run = on && d.active && !d.busy && !d.error;
  $("#ftpBadge").className = "badge " + (d.error ? "bad" : run ? "ok" : on ? "info" : "");
  $("#ftpBadge").textContent = d.error ? tr("CHYBA", "ERROR") : !on ? tr("VYPNUTO", "OFF") : d.busy ? tr("NASTAVUJE SE", "SETTING UP") : run ? tr("BĚŽÍ", "RUNNING") : tr("SPOUŠTÍ SE", "STARTING");
  const users = Object.entries(d.users || {});
  const cp = (v, cls) => `<span class="ftp-cp"><code class="${cls || ""}">${esc(v)}</code><button type="button" class="btn sm ghost" data-ftpcopy="${esc(v)}" title="${tr("Kopírovat", "Copy")}">⧉</button></span>`;
  $("#ftpBody").innerHTML = `${d.error ? `<div class="notice bad">${esc(d.error)}</div>` : ""}
    <p style="margin-top:0">${tr("Ke sdíleným složkám i programy jako FileZilla, WinSCP nebo Total Commander – se stejnými uživateli, hesly a oprávněními jako ve Windows. Každý uvidí jen své složky.", "Access shared folders with programs like FileZilla, WinSCP or Total Commander – with the same users, passwords and permissions as in Windows. Everyone sees only their own folders.")}</p>
    <div class="ftp-opts">
      <label class="check"><input type="checkbox" id="ftpOn" ${d.ftp ? "checked" : ""}> <span><b>FTP</b> ${tr("šifrované (FTPS) – port 21", "encrypted (FTPS) – port 21")}</span></label>
      <label class="check ftp-sub"><input type="checkbox" id="ftpPlain" ${d.plain ? "checked" : ""} ${d.ftp ? "" : "disabled"}> <span>${tr("povolit i nešifrované FTP (heslo jde po síti čitelně – jen pro staré zařízení)", "also allow unencrypted FTP (the password travels readable over the network – only for old devices)")}</span></label>
      <label class="check"><input type="checkbox" id="sftpOn" ${d.sftp ? "checked" : ""}> <span><b>SFTP</b> ${tr("(přes SSH, vždy šifrované) – port", "(over SSH, always encrypted) – port")}</span>
        <input id="sftpPort" type="number" min="1024" max="65535" value="${d.sftp_port}" class="ftp-port"></label>
    </div>
    <div class="row block"><button class="btn primary" id="ftpSave">${tr("Uložit", "Save")}</button>${d.busy && !d.installed ? `<span class="muted">${tr("Instaluji server FTP (poprvé asi minuta)…", "Installing the FTP server (about a minute the first time)…")}</span>` : ""}</div>
    ${run ? `<div class="block ftp-how">
      ${d.ftp ? `<div><h3>${tr("FTP (šifrované FTPS)", "FTP (encrypted FTPS)")}</h3><dl class="kv"><dt>${tr("Server", "Server")}</dt><dd>${cp(ip)}</dd><dt>Port</dt><dd>21</dd>
        <dt>${tr("Šifrování", "Encryption")}</dt><dd>${tr("„Vyžadovat explicitní FTP přes TLS“", "“Require explicit FTP over TLS”")}${d.plain ? tr(" (nebo bez šifrování)", " (or none)") : ""}</dd>
        <dt>${tr("Celá adresa", "Full address")}</dt><dd>${cp("ftpes://" + ip)}</dd></dl></div>` : ""}
      ${d.sftp ? `<div><h3>${tr("SFTP (přes SSH)", "SFTP (over SSH)")}</h3><dl class="kv"><dt>${tr("Server", "Server")}</dt><dd>${cp(ip)}</dd><dt>Port</dt><dd>${d.sftp_port}</dd>
        ${d.fingerprint ? `<dt>${tr("Otisk serveru", "Server fingerprint")}</dt><dd>${cp(d.fingerprint, "ftp-fp")}</dd>` : ""}
        <dt>${tr("Celá adresa", "Full address")}</dt><dd>${cp("sftp://" + ip + ":" + d.sftp_port)}</dd></dl></div>` : ""}
    </div>
    <p>${users.length ? `${tr("Přihlásí se", "Can sign in")}: ${users.map(([u, f]) => `<b>${esc(u)}</b> <span class="muted">(${f.length ? f.map(esc).join(", ") : tr("žádná složka", "no folder")})</span>`).join(" · ")}` : tr("Zatím se nepřihlásí nikdo.", "Nobody can sign in yet.")}${d.sessions ? ` · ${tr("připojeno", "connected")}: <b>${d.sessions}</b>` : ""}</p>` : ""}
    ${Object.keys(d.anon || {}).length && run && d.ftp ? `<div class="notice"><div><b>${tr("Bez hesla", "Without a password")}</b> (${tr("jméno", "user name")} <code>anonymous</code>, ${tr("jen z místní sítě", "local network only")}): ${Object.entries(d.anon).map(([n, m]) => `<b>${esc(n)}</b> <span class="muted">(${esc(anonTxt(m))})</span>`).join(" · ")}${d.plain ? "" : `<div class="muted" style="margin-top:4px">${tr("Zařízení, které neumí šifrování, se připojí jen se zapnutou volbou „povolit i nešifrované FTP“.", "A device without encryption support can connect only with “also allow unencrypted FTP” turned on.")}</div>`}</div></div>` : ""}
    ${on && d.nopw.length ? `<div class="notice">${tr("Tito uživatelé se přes FTP/SFTP zatím nepřihlásí – nastav jim heslo znovu na stránce", "These users cannot sign in over FTP/SFTP yet – set their password again on the")} <a href="#users">${tr("Uživatelé", "Users")}</a>${tr("", " page")} (${tr("může být i stejné", "the same one is fine")}): <b>${d.nopw.map(esc).join(", ")}</b></div>` : ""}
    <p class="muted" style="font-size:12.5px">${tr("Hlídač ransomwaru hlídá i FTP. Koš a protokol změn ale jen přístup přes sdílení (SMB) – soubor smazaný přes FTP vrátíš ze snapshotu. Kvóty na uživatele platí i přes FTP a SFTP. Do internetu FTP nevystavuj – na přístup zvenku použij Vzdálený přístup (Tailscale).", "The ransomware guard watches FTP too. The recycle bin and change log, however, only cover access via sharing (SMB) – a file deleted over FTP is restored from a snapshot. Per-user quotas apply over FTP and SFTP too. Do not expose FTP to the internet – for access from outside use Remote access (Tailscale).")}</p>`;
  $$("[data-ftpcopy]", $("#ftpBody")).forEach(b => b.onclick = () => {
    const v = b.dataset.ftpcopy, ok = () => toast(tr("Zkopírováno", "Copied") + ": " + v);
    const old = () => { const t = document.createElement("textarea"); t.value = v; document.body.appendChild(t); t.select();
      const r = document.execCommand("copy"); t.remove(); r ? ok() : toast(tr("Kopírování nejde – označ text ručně", "Copying failed – select the text manually"), true); };
    navigator.clipboard ? navigator.clipboard.writeText(v).then(ok, old) : old();
  });
  $("#ftpOn").onchange = () => { $("#ftpPlain").disabled = !$("#ftpOn").checked; if (!$("#ftpOn").checked) $("#ftpPlain").checked = false; };
  $("#ftpSave").onclick = () => act(() => api("/api/ftp", { method: "POST", body: { ftp: $("#ftpOn").checked, plain: $("#ftpPlain").checked, sftp: $("#sftpOn").checked, sftp_port: parseInt($("#sftpPort").value, 10) || 0 } }),
    tr("Uloženo – nastavuji FTP…", "Saved – setting up FTP…"));
  if (on && (d.busy || !d.active) && !d.error && (again || 0) < 60) setTimeout(() => page === "shares" && ftpCard(ip, (again || 0) + 1), 3000);
}
// NFS nemá uživatele – přístup mají počítače podle adresy (jeden počítač, síť, nebo všechny)
// Pro televize (DLNA): stav MiniDLNA, název v televizi, počty souborů, Prohledat znovu
async function dlnaCard(again) {
  let d;
  try { d = await api("/api/dlna"); } catch (e) { if ($("#dlnaBody")) $("#dlnaBody").textContent = e.message; return; }
  if (!$("#dlnaCard")) return;
  const run = d.active && !d.busy, cnt = (k, cs, en) => d[k] != null ? `<span><b>${d[k]}</b> ${tr(cs, en)}</span>` : "";
  $("#dlnaBadge").className = "badge " + (d.error ? "bad" : run ? "ok" : "info");
  $("#dlnaBadge").textContent = d.error ? tr("CHYBA", "ERROR") : d.busy ? tr("INSTALUJE SE", "INSTALLING") : run ? (d.scanning ? tr("PROHLEDÁVÁ", "SCANNING") : tr("BĚŽÍ", "RUNNING")) : tr("SPOUŠTÍ SE", "STARTING");
  $("#dlnaBody").innerHTML = `${d.error ? `<div class="notice bad">${esc(d.error)}</div>` : ""}
    <p style="margin-top:0">${tr("V televizi (nebo v Kodi, VLC…) hledej v zařízeních / zdrojích", "On the TV (or in Kodi, VLC…) look in devices / sources for")} <b>${esc(d.name)}</b>.
      ${tr("Vidí ho každý v domácí síti, jen pro čtení – nic se tím nedá změnit ani smazat.", "Everyone in your home network sees it, read-only – nothing can be changed or deleted.")}</p>
    ${run ? `<div class="row dlna-cnt">${cnt("video", "videí", "videos")}${cnt("audio", "skladeb", "tracks")}${cnt("image", "obrázků", "pictures")}</div>` : d.busy ? `<p>${tr("Instaluji program MiniDLNA (poprvé asi minuta)…", "Installing MiniDLNA (about a minute the first time)…")}</p>` : ""}
    <div class="row block"><label style="flex:1;max-width:360px">${tr("Název v televizi", "Name on the TV")}<input id="dlnaName" maxlength="40" value="${esc(d.name)}"></label>
      <button class="btn" id="dlnaSave">${tr("Uložit název", "Save name")}</button><button class="btn" id="dlnaRescan" ${run ? "" : "disabled"}>${tr("Prohledat znovu", "Scan again")}</button></div>
    <p class="muted" style="font-size:12.5px">${tr("Nové soubory se objeví samy. Když televize něco nevidí, pomůže Prohledat znovu. Co televize neumí přehrát (některé formáty videa), DLNA nepřevádí – na to je v Aplikacích později Jellyfin.", "New files appear by themselves. If the TV misses something, Scan again helps. DLNA does not convert what the TV cannot play (some video formats).")}</p>`;
  $("#dlnaSave").onclick = () => act(() => api("/api/dlna", { method: "POST", body: { action: "name", name: $("#dlnaName").value } }), tr("Název uložen", "Name saved"));
  $("#dlnaRescan").onclick = () => act(() => api("/api/dlna", { method: "POST", body: { action: "rescan" } }), tr("Prohledávám znovu…", "Scanning again…"));
  if ((d.busy || d.scanning || !d.active) && !d.error && (again || 0) < 60) setTimeout(() => page === "shares" && dlnaCard((again || 0) + 1), 3000);
}
function nfsWho(c) {
  const en = LANG === "en", v = String(c || "").trim();
  const one = x => /^\d+\.\d+\.\d+\.\d+$/.test(x) || (!x.includes("/") && x !== "*");
  if (!v) return `<span class="acc-c pc">${ic("pc", "sm")}${en ? "home network" : "domácí síť"}</span>`;
  const parts = v.split(/[\s,]+/).filter(Boolean);
  const pc = (t, x) => `<span class="acc-c pc" title="${en ? "NFS – access by computer address" : "NFS – přístup podle adresy počítače"}">${ic("pc", "sm")}${t}${x ? ` <span data-noi18n>${esc(x)}</span>` : ""}</span>`;
  return parts.map(x => x === "*" ? pc(en ? "all computers" : "všechny počítače") : one(x) ? pc("", x) : pc(en ? "network" : "síť", x)).join("");
}
function shareDialog(ds, x, users, groups, shares, adDom) {
  const free = x ? null : ds.find(d => !d.root && !(shares || []).some(y => y.dataset === d.name));
  x = x || { name: "", dataset: (free || ds.find(d => !d.root) || ds[0]).name, comment: "", smb: true, nfs: false, readonly: false, guest: false, trash: true, nfs_clients: NFS_DEFAULT };
  users = users || []; groups = groups || [];
  const acc = x.access && x.access.mode === "custom" ? Object.assign({ groups: {}, ad: {} }, x.access) : { mode: "all", users: {}, groups: {}, ad: {} };
  const accSel = (attr, key, cur) => `<select ${attr}="${esc(key)}"><option value="">bez přístupu</option><option value="ro" ${cur === "ro" ? "selected" : ""}>jen čtení</option><option value="rw" ${cur === "rw" ? "selected" : ""}>čtení i zápis</option></select>`;
  const adRow = (k, v) => `<tr><td>${ic(k.startsWith("@") ? "users" : "user", "sm")}<b data-noi18n>${esc(k.replace(/^@/, ""))}</b> <span class="muted">${k.startsWith("@") ? tr("skupina z domény", "domain group") : tr("z domény", "domain user")}</span></td><td>${accSel("data-adacc", k, v || "rw")}</td></tr>`;
  const orig = x.name;
  const box = modal(`<h2>${x.name ? "Upravit sdílení" : "Nové sdílení"}</h2><div class="form-grid">
    <label>Název sdílení<input id="sName" value="${esc(x.name)}" placeholder="např. Dokumenty"></label>
    <label>Složka<select id="sDs">${x.name ? "" : ds.filter(d => d.root && !d.locked).map(d => `<option value="new:${esc(d.name)}" ${!free && d === ds.find(y => y.root) ? "selected" : ""}>➕ ${LANG === "en" ? "New folder in" : "Nová složka v"} ${esc(DL(d.name))}</option>`).join("")}${ds.map(d => `<option value="${esc(d.name)}" ${(free || x.name) && d.name === x.dataset ? "selected" : ""}>${esc(DL(d.name))}</option>`).join("")}</select></label>
    <div class="notice warn full" id="sSame" data-noi18n style="display:none;margin:0"></div>
    ${x.name ? "" : `<label class="check full s-newsnap"><input type="checkbox" id="sSnap" checked> <span class="ck"><span>Automatické snapshoty</span><small class="hint">Každou hodinu (24 posledních) a denně (30 dní) – smazané nebo přepsané soubory půjde vrátit.</small></span></label>`}
    <label class="full">Popis<input id="sComment" value="${esc(x.comment)}"></label>
    <label class="check"><input type="checkbox" id="sSmb" ${x.smb ? "checked" : ""}> SMB (Windows / Mac / Linux)</label>
    <label class="check"><input type="checkbox" id="sNfs" ${x.nfs ? "checked" : ""}> NFS (Linux)</label>
    <label class="check"><input type="checkbox" id="sRo" ${x.readonly ? "checked" : ""}> Jen pro čtení</label>
    <label class="check"><input type="checkbox" id="sGuest" ${x.guest ? "checked" : ""}> Veřejné SMB (bez hesla)</label>
    <label class="check full s-aud"><input type="checkbox" id="sTm" ${x.timemachine ? "checked" : ""}> <span class="ck"><span>Záloha Macu (Time Machine)</span><small class="hint">Mac najde tuto složku v Nastavení systému → Obecné → Time Machine. Nejlépe samostatná složka jen pro zálohy.</small></span></label>
    <label class="full s-tm">Místo pro zálohy Time Machine (GB, prázdné = bez limitu)<input id="sTmMax" type="number" min="0" step="1" value="${x.tm_max ? esc(x.tm_max) : ""}" placeholder="např. 500"></label>
    <label class="check full" data-noi18n><input type="checkbox" id="sDlna" ${x.dlna ? "checked" : ""}> <span class="ck"><span>${tr("Pro televize (DLNA)", "For TVs (DLNA)")}</span><small class="hint">${tr("Filmy, hudbu a fotky z této složky uvidí televize, Kodi, VLC a další přehrávače v domácí síti – jen pro čtení, bez hesla.", "Films, music and photos from this folder show up on TVs, Kodi, VLC and other players in your home network – read-only, no password.")}</small></span></label>
    <label class="check full s-aud s-notm"><input type="checkbox" id="sTrash" ${x.trash ? "checked" : ""}> <span class="ck"><span>Koš</span><small class="hint">Smazané soubory jdou obnovit na stránce Koš, po nastavené době (výchozí 30 dní) se mažou samy.</small></span></label>
    <label class="check full s-aud s-notm"><input type="checkbox" id="sAudit" ${x.audit ? "checked" : ""}> <span class="ck"><span>Protokol změn</span><small class="hint">Kdo vytvořil, změnil, přejmenoval nebo smazal soubor – najdeš v Logách systému.</small></span></label>
    <label class="full" data-noi18n>${tr("FTP bez hesla (anonymní přístup)", "FTP without a password (anonymous access)")}<select id="sAnon">
      <option value="">${tr("vypnuto", "off")}</option>${["ro", "add", "rw"].map(m => `<option value="${m}" ${x.ftp_anon === m ? "selected" : ""}>${anonTxt(m)}</option>`).join("")}</select>
      <small class="hint">${tr("Do této složky (i jejích podsložek) se přes FTP dostane kdokoli z místní sítě se jménem anonymous. Jiné složky neuvidí. FTP se zapíná dole na stránce Sdílené složky.", "Anyone in the local network can open this folder (and its subfolders) over FTP with the user name anonymous. They do not see other folders. FTP is turned on at the bottom of the Shared folders page.")}</small></label>
    <label class="full s-nfs">NFS povoleno pro<input id="sClients" value="${esc(x.nfs_clients)}"></label>
    <div class="full s-acc"><span class="muted">Kdo má přístup přes SMB</span>
      <label class="check"><input type="radio" name="sAcc" value="all" ${acc.mode === "all" ? "checked" : ""}> Všichni uživatelé NASu</label>
      <label class="check"><input type="radio" name="sAcc" value="custom" ${acc.mode === "custom" ? "checked" : ""}> Jen vybraní</label>
      <table class="acc-tbl"><tbody>
        ${groups.length ? `<tr class="acc-sec"><td colspan="2">Skupiny</td></tr>` + groups.map(g => `<tr><td>${ic("users","sm")}<b data-noi18n>${esc(g.name)}</b><div class="muted acc-mem" data-noi18n>${esc(g.members.join(", ") || "–")}</div></td><td>${accSel("data-gacc", g.name, acc.groups[g.name])}</td></tr>`).join("")
          + `<tr class="acc-sec"><td colspan="2">Uživatelé</td></tr>` : ""}
        ${users.map(u => `<tr><td><b>${esc(u)}</b></td><td>${accSel("data-acc", u, acc.users[u])}</td></tr>`).join("")}
        ${adDom ? `<tr class="acc-sec"><td colspan="2"><span data-noi18n>${tr("Z domény", "From domain")} ${esc(adDom)}</span></td></tr></tbody>
          <tbody class="acc-ad">${Object.entries(acc.ad || {}).map(([k, v]) => adRow(k, v)).join("")}</tbody>
          <tbody><tr><td colspan="2"><div class="ad-add"><input id="adFind" autocomplete="off" placeholder="${tr("Přidat uživatele nebo skupinu z domény – začni psát jméno", "Add a domain user or group – start typing a name")}">
            <div class="ad-sug" id="adSug"></div></div></td></tr>` : ""}</tbody></table>
      <p class="muted" style="margin:6px 0 0">Uživatele a skupiny přidáš na stránce <b>Uživatelé</b>. Má-li uživatel přístup sám i přes skupinu, platí vyšší oprávnění. NFS přístup se řídí jen adresou počítače.</p></div></div>
    <div class="err" id="sErr"></div><div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn primary" id="sOk">Uložit</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  // stejná složka pod dvěma názvy = stejné soubory; různé přístupy je neoddělí (uživatelé to čekali jako dvě složky)
  const same = () => {
    const o = (shares || []).filter(y => y.dataset === $("#sDs").value && y.name !== orig).map(y => `<b>${esc(y.name)}</b>`), e = $("#sSame");
    e.style.display = o.length ? "" : "none";
    e.innerHTML = o.length ? `<span>${tr(`Tuto složku už sdílí ${o.join(", ")}. Budou v ní stejné soubory – kdo má přístup k jednomu sdílení, uvidí všechno.`,
      `This folder is already shared as ${o.join(", ")}. It will show the same files – anyone with access to one share sees everything.`)} ${orig
      ? tr("Chceš-li soubory oddělit, vytvoř na stránce Složky novou složku a vyber ji tady. Dosavadní soubory do ní přesuneš v Prohlížeči souborů.", "To keep files separate, create a new folder on the Folders page and pick it here. Move the existing files there in the File browser.")
      : tr("Chceš-li soubory oddělit, vyber nahoře novou složku.", "To keep files separate, pick a new folder above.")}</span>` : "";
  };
  $("#sDs").addEventListener("change", same); same();
  if (!x.name) {                                    // nové sdílení: název podle složky, dokud ho uživatel nepřepíše
    const auto = () => { if (!$("#sName").dataset.typed) $("#sName").value = $("#sDs").value.startsWith("new:") ? "" : $("#sDs").value.split("/").length > 1 ? $("#sDs").value.split("/").pop() : "";
      $(".s-newsnap", box).style.display = $("#sDs").value.startsWith("new:") ? "" : "none";   // jen u nové složky
      $("#sName").placeholder = $("#sDs").value.startsWith("new:") ? (LANG === "en" ? "e.g. Photos – the new folder gets this name" : "např. Fotky – stejný název dostane nová složka") : (LANG === "en" ? "e.g. Documents" : "např. Dokumenty"); };
    $("#sName").oninput = () => $("#sName").dataset.typed = "1"; $("#sDs").addEventListener("change", auto); auto();
  }
  const syncAcc = () => { $(".s-acc", box).style.display = $("#sGuest").checked || !$("#sSmb").checked ? "none" : "";
    $$(".s-aud", box).forEach(e => e.style.display = $("#sSmb").checked ? "" : "none");
    $(".s-nfs", box).style.display = $("#sNfs").checked ? "" : "none";
    const tm = $("#sSmb").checked && $("#sTm").checked;          // Time Machine: zápis, přihlášení, bez koše a protokolu
    $(".s-tm", box).style.display = tm ? "" : "none";
    $$(".s-notm", box).forEach(e => { if (tm) e.style.display = "none"; });
    if (tm) { $("#sRo").checked = false; $("#sGuest").checked = false; }
    $("#sRo").disabled = $("#sGuest").disabled = tm;
    const ro = $("#sRo").checked, an = $("#sAnon");              // složka jen pro čtení: i anonym jen stahuje
    [...an.options].forEach(o => o.disabled = ro && ["add", "rw"].includes(o.value));
    if (ro && ["add", "rw"].includes(an.value)) an.value = "ro";
    $(".acc-tbl", box).style.display = $("input[name=sAcc]:checked", box).value === "custom" ? "" : "none"; };
  // „všichni“ → „jen vybraní“: dosavadní uživatelé si přístup ponechají (jinak by všem naráz zmizel) – pak ho jen uber
  $$("input[name=sAcc]", box).forEach(r => r.onchange = () => {
    if (r.value === "custom" && acc.mode === "all" && $$("[data-acc]", box).every(x => !x.value) && $$("[data-gacc]", box).every(x => !x.value))
      $$("[data-acc]", box).forEach(x => x.value = $("#sRo").checked ? "ro" : "rw");
    syncAcc(); }); $("#sGuest").onchange = syncAcc; $("#sSmb").onchange = syncAcc; $("#sTm").onchange = syncAcc; $("#sRo").addEventListener("change", syncAcc); $("#sNfs").onchange = syncAcc; syncAcc();
  if (adDom) {                                      // doména AD: našeptávač uživatelů a skupin z řadiče
    let tmr = 0, seq = 0;
    const sug = $("#adSug"), find = $("#adFind");
    const add = k => { if (!$(`[data-adacc="${CSS.escape(k)}"]`, box)) $(".acc-ad", box).insertAdjacentHTML("beforeend", adRow(k, $("#sRo").checked ? "ro" : "rw"));
      find.value = ""; sug.innerHTML = ""; };
    find.oninput = () => { clearTimeout(tmr); const q = find.value.trim(); if (q.length < 2) { sug.innerHTML = ""; return; }
      tmr = setTimeout(async () => { const my = ++seq;
        try { const [g, u] = await Promise.all([api("/api/ad/list?kind=groups&q=" + encodeURIComponent(q)), api("/api/ad/list?kind=users&q=" + encodeURIComponent(q))]);
          if (my !== seq) return;
          const items = [...g.items.slice(0, 8).map(n => "@" + n), ...u.items.slice(0, 12)];
          sug.innerHTML = items.length ? items.map(k => `<button type="button" class="ad-it" data-k="${esc(k)}">${ic(k.startsWith("@") ? "users" : "user", "sm")}<span data-noi18n>${esc(k.replace(/^@/, ""))}</span></button>`).join("")
            : `<div class="muted">${tr("Nic nenalezeno", "Nothing found")}</div>`;
          $$(".ad-it", sug).forEach(b => b.onclick = () => add(b.dataset.k));
        } catch (e) { sug.innerHTML = `<div class="err">${esc(e.message)}</div>`; } }, 250); };
  }
  $("#sOk").onclick = async () => {
    const okB = $("#sOk"); okB.disabled = true;       // dvojklik by složku zakládal podruhé
    const access = { mode: $("input[name=sAcc]:checked", box).value, users: {}, groups: {}, ad: {} };
    $$("[data-adacc]", box).forEach(sel => { if (sel.value) access.ad[sel.dataset.adacc] = sel.value; });
    $$("[data-acc]", box).forEach(sel => { if (sel.value) access.users[sel.dataset.acc] = sel.value; });
    $$("[data-gacc]", box).forEach(sel => { if (sel.value) access.groups[sel.dataset.gacc] = sel.value; });
    try {
      let dsv = $("#sDs").value;
      if (dsv.startsWith("new:")) {                 // nová složka přímo z dialogu sdílení – automatické snapshoty podle zaškrtávátka
        const parent = dsv.slice(4), nm = $("#sName").value.trim();
        if (!nm) throw new Error(LANG === "en" ? "Enter the share name – the new folder gets the same name" : "Vyplň název sdílení – nová složka dostane stejný název");
        // zjevné chyby sdílení ohlásit dřív, než složka vznikne (jinak by další Uložit hlásilo „složka už existuje“)
        if (["homes", "global", "printers", "print$", "ipc$"].includes(nm.toLowerCase())) throw new Error(LANG === "en" ? "This name is reserved – choose another one" : "Tento název je vyhrazený – zvol jiný");
        if (!$("#sSmb").checked && !$("#sNfs").checked) throw new Error(LANG === "en" ? "Turn on SMB or NFS" : "Zapni SMB nebo NFS");
        if ((shares || []).some(y => y.name.toLowerCase() === nm.toLowerCase())) throw new Error("sdílení s tímto názvem už existuje (na velikosti písmen nezáleží)");
        if (access.mode === "custom" && !$("#sGuest").checked && ![access.users, access.groups, access.ad].some(a => Object.keys(a).length)) throw new Error("vyber aspoň jednoho uživatele nebo skupinu s přístupem");
        if ($("#sNfs").checked) await api("/api/shares/check-nfs", { method: "POST", body: { nfs_clients: $("#sClients").value } });
        await api("/api/datasets", { method: "POST", body: { parent, name: nm } });
        dsv = parent + "/" + nm;
        if ($("#sSnap").checked) await api("/api/snapshots/policy", { method: "POST", body: { dataset: dsv, hourly: 24, daily: 30 } }).catch(() => { });
        const o = document.createElement("option");   // složka už existuje – při opakování Uložit jen sdílet
        o.value = dsv; o.textContent = dsv.split("/").slice(1).join("/"); o.dataset.noi18n = "";
        $("#sDs").append(o); $("#sDs").value = dsv;
      }
      await api("/api/shares", { method: "POST", body: { orig: x.name || undefined, name: $("#sName").value.trim(), dataset: dsv, comment: $("#sComment").value, smb: $("#sSmb").checked, nfs: $("#sNfs").checked, readonly: $("#sRo").checked, guest: $("#sGuest").checked, audit: $("#sAudit").checked, trash: $("#sTrash").checked, timemachine: $("#sSmb").checked && $("#sTm").checked, tm_max: $("#sTmMax").value, dlna: $("#sDlna").checked, ftp_anon: $("#sAnon").value, nfs_clients: $("#sClients").value, access } });
      closeModal(); toast("Sdílení uloženo"); render();
    } catch (e) { $("#sErr").textContent = e.message; okB.disabled = false; }
  };
}

const HELP_SNAPS = `<details class="card block help"><summary><h2 style="display:inline">Co znamenají snapshoty a údaje</h2></summary>
  <div class="help-grid">
  <div><h3>Co je snapshot</h3><p>„Fotka“ složky v jednom okamžiku. Vznikne za zlomek vteřiny a zpočátku nezabírá <b>nic</b>. Místo začne zabírat, až soubory změníš nebo smažeš – snapshot si drží jejich starou verzi. Chrání proti smazání, přepsání i ransomwaru, <b>ne</b> proti požáru / ztrátě celého NASu (na to je záloha jinam).</p></div>
  <div><h3>Snapshot teď</h3><p>Vybereš složku a vytvoříš <b>ruční</b> snapshot – např. před velkým úklidem. Ruční snapshoty se nikdy nemažou samy.</p></div>
  <div><h3>Automatické snapshoty</h3><p>Každou hodinu se kontroluje nastavení. <b>Hodinové – ponechat 24</b> = každou hodinu snapshot, drží se posledních 24 (jeden den zpět). <b>Denní – ponechat 14</b> = jeden denně, drží se 14 (dva týdny). Starší se mažou samy. 0 = vypnuto.</p></div>
  <div><h3>Typ</h3><p><b>ruční</b> – vytvořil jsi ho tlačítkem; <b>hodinový / denní</b> – vytvořil ho plán automaticky.</p></div>
  <div><h3>Snapshot (název)</h3><p>Typ + datum a čas vzniku, např. <code>denni_2026-10-28_15-37-50</code>. Celé jméno je <code>složka@název</code>.</p></div>
  <div><h3>Zabírá</h3><p>Kolik místa by se uvolnilo smazáním <b>jen tohoto</b> snapshotu = data, která už v aktuální složce ani v jiném snapshotu nejsou. 0 B = od té doby se nic nezměnilo.</p></div>
  <div><h3>Procházet a obnovit…</h3><p>Otevře obsah složky tak, jak vypadal v okamžiku snapshotu. U souboru nebo podsložky dáš <b>Obnovit</b> – vrátí se na původní místo; když tam už je, uloží se jako kopie „(obnoveno …)“. Nic jiného se nemění.</p></div>
  <div><h3>Vrátit celou složku…</h3><p>Vrátí <b>celou složku</b> do stavu snapshotu (rollback). Všechny pozdější změny <b>a novější snapshoty se smažou</b>. Použij, když se pokazí hodně souborů najednou (např. ransomware).</p></div>
  <div><h3>Smazat</h3><p>Smaže jen snapshot (starou verzi), aktuální soubory ve složce zůstanou. Uvolní místo uvedené ve sloupci Zabírá.</p></div>
  <div><h3>Windows – Předchozí verze</h3><p>Ve sdílené složce klikni pravým na soubor nebo složku → <b>Vlastnosti → Předchozí verze</b>. Uvidíš tam stejné snapshoty a obnovíš soubor přímo z Windows.</p></div>
  </div></details>`;
// ------------------------------------------------------------ Historie akcí
pages.audit = async () => {
  const d = await api("/api/audit");
  main().innerHTML = `<div class="row"><div><h1>Historie akcí</h1><p class="sub">Kdo, kdy a odkud co změnil – přihlášení, pooly, disky, sdílení, uživatelé, zálohy, síť</p></div><span class="spacer"></span>
      <a class="btn" id="auCsv" href="/api/audit.csv" download>Stáhnout CSV</a></div>
    <div class="card"><div class="row" style="margin-bottom:12px"><input id="auQ" placeholder="Hledat (akce, uživatel, IP)…" style="max-width:360px">
      <label class="check"><input type="checkbox" id="auBad"> jen odmítnuté</label><span class="spacer"></span><span class="muted" id="auN"></span></div>
      <div class="table-wrap"><table><thead><tr><th>Čas</th><th>Uživatel</th><th>Odkud</th><th>Akce</th><th>Výsledek</th></tr></thead><tbody id="auBody"></tbody></table></div></div>`;
  const draw = () => {
    const q = $("#auQ").value.toLowerCase(), bad = $("#auBad").checked;
    const rows = d.items.filter(r => (!bad || !r.ok) && (!q || `${r.text} ${r.user} ${r.ip}`.toLowerCase().includes(q)));
    $("#auN").textContent = rows.length + " záznamů";
    $("#auBody").innerHTML = rows.slice(0, 500).map(r => `<tr><td class="muted" style="white-space:nowrap">${dt(r.t)}</td><td>${esc(r.user)}</td><td class="muted">${esc(r.ip)}</td>
      <td data-noi18n>${esc(trAudit(r.text))}</td><td>${r.ok ? `<span class="badge ok">OK</span>` : `<span class="badge bad" title="${esc(r.err || "")}">odmítnuto</span><div class="muted" style="font-size:12px">${esc(r.err || "")}</div>`}</td></tr>`).join("")
      || `<tr><td colspan="5" class="empty">Žádné záznamy.</td></tr>`;
  };
  $("#auQ").oninput = draw; $("#auBad").onchange = draw; draw();
  // v angličtině CSV z prohlížeče (akce přeložené); formát jako serverový /api/audit.csv (;, BOM, CRLF)
  if (LANG === "en") $("#auCsv").onclick = async ev => {
    ev.preventDefault();
    const all = await api("/api/audit?all=1").catch(() => d);    // celá historie jako serverový CSV (stránka má jen posledních 2000)
    const q = v => { v = String(v ?? ""); return /[;"\r\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v; };
    const p2 = n => String(n).padStart(2, "0");
    const ts = t => { const x = new Date(t * 1000); return `${x.getFullYear()}-${p2(x.getMonth() + 1)}-${p2(x.getDate())} ${p2(x.getHours())}:${p2(x.getMinutes())}:${p2(x.getSeconds())}`; };
    const rows = [["Time", "User", "From", "Action", "Result", "Error"]].concat(all.items.slice().reverse().map(r =>
      [ts(r.t), r.user, r.ip, trAudit(r.text), r.ok ? "OK" : "rejected", tr(r.err || "")]));
    const blob = new Blob(["\ufeff" + rows.map(r => r.map(q).join(";")).join("\r\n") + "\r\n"], { type: "text/csv" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = `holbox-nas-historie_${HOST}.csv`;
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
};

// ------------------------------------------------------------ Koš
const TRF = { q: "", share: "", user: "" };
pages.trash = async () => {
  const d = await api("/api/trash"), en = LANG === "en";
  const shares = Object.keys(d.summary.shares || {}), users = [...new Set(d.items.map(i => i.user))].sort();
  main().innerHTML = `<div class="row"><div><h1>Koš</h1><p class="sub">Soubory a složky smazané ze sdílených složek přes síť – obnovíš je na původní místo</p></div><span class="spacer"></span>
      <button class="btn danger" id="trEmpty" ${d.total ? "" : "disabled"}>Vysypat koš…</button></div>
    ${!d.enabled.length ? `<div class="notice">Koš není zapnutý u žádné sdílené složky. Zapneš ho na stránce <a href="#shares">Sdílené složky</a> → <b>Upravit</b> → <b>Koš</b> (u nových sdílených složek je zapnutý automaticky).</div>` : ""}
    <div class="card block tr-strip">
      <div class="tr-cell"><span class="tr-lbl">V koši</span><div class="tr-big" data-noi18n><b>${d.total}</b> <span>${en ? (d.total === 1 ? "file" : "files") : d.total === 1 ? "soubor" : d.total <= 4 && d.total ? "soubory" : "souborů"} · ${bytes(d.summary.bytes)}</span></div><div class="muted" data-noi18n>${tr("místo se uvolní až vysypáním", "space is freed only when emptied")}</div></div>
      <div class="tr-cell"><span class="tr-lbl">Automatické mazání</span><label class="tr-days">Smazat natrvalo po<select id="trDays">${[7, 14, 30, 90].map(n => `<option value="${n}" ${n === d.days ? "selected" : ""} data-noi18n>${en ? n + " days" : n + " dnech"}</option>`).join("")}</select></label>
        <div class="muted">Kontroluje se každou hodinu. Potom jde soubor vrátit už jen ze snapshotu nebo ze zálohy.</div></div>
      <div class="tr-cell"><span class="tr-lbl">Koš je zapnutý pro</span><div class="tr-on" data-noi18n>${d.enabled.length ? d.enabled.map(s => `<span class="shf">${ic("share", "sm")}${esc(s)}</span>`).join("") : `<span class="muted">${tr("žádnou sdílenou složku", "no shared folder")}</span>`}</div><a href="#shares" class="muted">Změnit u sdílených složek →</a></div>
    </div>
    <div class="card block"><div class="row" style="margin-bottom:12px;flex-wrap:wrap;gap:10px">
        <input id="trQ" placeholder="Hledat (název, složka)…" style="max-width:300px" value="${esc(TRF.q)}">
        <select id="trShare" style="max-width:200px"><option value="">všechny sdílené složky</option>${shares.map(s => `<option ${s === TRF.share ? "selected" : ""}>${esc(s)}</option>`).join("")}</select>
        <select id="trUser" style="max-width:200px"><option value="">všichni uživatelé</option>${users.map(u => `<option ${u === TRF.user ? "selected" : ""}>${esc(u)}</option>`).join("")}</select>
        <span class="spacer"></span><span class="muted" id="trN"></span>
        <button class="btn" id="trRestore" disabled>Obnovit vybrané</button><button class="btn danger" id="trDel" disabled>Smazat natrvalo</button></div>
      <div class="table-wrap lg-wrap"><table class="tr-tbl"><thead><tr><th><input type="checkbox" id="trAll" title="Vybrat vše"></th><th>Název</th><th>Původní umístění</th><th>Sdílená složka</th><th>Kdo smazal</th><th>Smazáno</th><th class="num">Velikost</th><th></th></tr></thead>
      <tbody id="trBody"></tbody></table></div></div>
    <details class="card block help"><summary><h2 style="display:inline">Jak koš funguje</h2></summary><div class="help-grid">
      <div><h3>Co se do koše dostane</h3><p>Soubory smazané ze sdílené složky přes síť (Windows, Mac, Linux přes SMB), u které je koš zapnutý. Smazaná složka se v koši objeví jako soubory s původní cestou. Dočasné soubory (Office <code>~$…</code>, <code>.tmp</code>, <code>Thumbs.db</code>…) do koše nejdou.</p></div>
      <div><h3>Obnovit</h3><p>Soubor se vrátí <b>na původní místo</b>; chybějící složky se vytvoří. Když tam už je soubor se stejným jménem, nic se nepřepíše – obnovený se uloží jako „název (obnoveno datum)“.</p></div>
      <div><h3>Kdo smazal</h3><p>Účet NASu, pod kterým byl uživatel připojený. Při společném účtu pro všechny je vidět jen ten účet – podrobnosti (počítač, IP) ukáže <a href="#logs">protokol změn</a> v Logách systému.</p></div>
      <div><h3>Místo na disku</h3><p>Soubory v koši dál zabírají místo, dokud se nevysypou – ručně, nebo automaticky po nastaveném počtu dní.</p></div>
      <div><h3>Co koš neumí</h3><p>Mazání přes NFS (Linux) a změny obsahu souboru (přepsání) se do koše nedostanou – na to jsou <a href="#snapshots">snapshoty</a>. Uživatelé ve Windows koš nevidí, obnovuje správce tady.</p></div>
    </div></details>`;
  const sel = new Set(), key = i => `${i.share}\u0000${i.user}\u0000${i.path}`, open_ = TRF.open || (TRF.open = new Set());
  let rows = [];
  const draw = () => {
    const q = TRF.q.toLowerCase();
    const items = d.items.filter(i => (!TRF.share || i.share === TRF.share) && (!TRF.user || i.user === TRF.user) && (!q || i.path.toLowerCase().includes(q)));
    // soubory ze smazané složky = jeden řádek se složkou (rozbalitelný); ostatní soubory jednotlivě
    const groups = new Map();
    rows = [];
    for (const i of items) {
      if (!i.folder) { rows.push({ i }); continue; }
      const gk = `${i.share}\u001f${i.user}\u001f${i.folder}`;   // ne \u0000 – v atributu HTML se nahradí (rozbalení by nesedělo)
      let g = groups.get(gk);
      if (!g) { g = { gk, folder: i.folder, share: i.share, user: i.user, files: [], size: 0, t: 0 }; groups.set(gk, g); rows.push({ g }); }
      g.files.push(i); g.size += i.size; g.t = Math.max(g.t, i.t);
    }
    rows.sort((x, y) => (y.g ? y.g.t : y.i.t) - (x.g ? x.g.t : x.i.t));
    const nItems = items.length;
    $("#trN").textContent = en ? `${rows.length} ${rows.length === 1 ? "item" : "items"}${sel.size ? ` · ${sel.size} ${sel.size === 1 ? "file" : "files"} selected` : ""}` : `${czN(rows.length, "položka", "položky", "položek")}${sel.size ? ` · vybráno: ${czN(sel.size, "soubor", "soubory", "souborů")}` : ""}`;
    const fileRow = (i, n, sub) => { const p = i.path.split("/"), name = p.pop();
      return `<tr class="${sub ? "tr-sub" : ""}"><td><input type="checkbox" data-tr="${n}" ${sel.has(key(i)) ? "checked" : ""}></td><td data-noi18n>${sub ? "<span class='tr-ind'></span>" : ""}<span class="tr-nm">${ic("file", "sm")}<b>${esc(name)}</b></span></td>
        <td class="muted" data-noi18n>${esc(p.join("/") || "/")}</td><td data-noi18n>${esc(i.share)}</td><td data-noi18n>${esc(i.user)}</td>
        <td class="sn-when" style="white-space:nowrap"><span>${logDt(i.t)}</span><span class="muted">${ago(i.t)}</span></td><td class="num" style="white-space:nowrap">${bytes(i.size)}</td>
        <td class="actions"><button class="btn sm" data-tr-one="${n}">Obnovit</button></td></tr>`; };
    const flat = [];                                  // indexy pro checkboxy / tlačítka: soubory i skupiny
    let html = "", shown = 0;
    for (const r of rows) {
      if (shown >= 1000) break;
      if (r.i) { flat.push({ items: [r.i] }); html += fileRow(r.i, flat.length - 1, false); shown++; continue; }
      const g = r.g, p = g.folder.split("/"), name = p.pop(), all = g.files.every(f => sel.has(key(f))), some = g.files.some(f => sel.has(key(f)));
      flat.push({ items: g.files, folder: true }); const gi = flat.length - 1;
      html += `<tr class="tr-grp"><td><input type="checkbox" data-tr="${gi}" ${all ? "checked" : ""} ${!all && some ? "data-ind" : ""}></td>
        <td data-noi18n><button class="tr-tog" data-trg="${esc(g.gk)}">${open_.has(g.gk) ? "▾" : "▸"}</button><span class="tr-nm">${ic("folder", "sm")}<b>${esc(name)}</b></span> <span class="muted">(${en ? `${g.files.length} files` : czN(g.files.length, "soubor", "soubory", "souborů")})</span></td>
        <td class="muted" data-noi18n>${esc(p.join("/") || "/")}</td><td data-noi18n>${esc(g.share)}</td><td data-noi18n>${esc(g.user)}</td>
        <td class="sn-when" style="white-space:nowrap"><span>${logDt(g.t)}</span><span class="muted">${ago(g.t)}</span></td><td class="num" style="white-space:nowrap">${bytes(g.size)}</td>
        <td class="actions"><button class="btn sm" data-tr-one="${gi}">Obnovit složku</button></td></tr>`;
      shown++;
      if (open_.has(g.gk)) for (const f of g.files.slice(0, 500)) { flat.push({ items: [f] }); html += fileRow(f, flat.length - 1, true); }
    }
    $("#trBody").innerHTML = html || `<tr><td colspan="8" class="empty">${d.total ? "Nic neodpovídá filtru." : emptyArt("trash", LANG === "en" ? "The recycle bin is empty." : "Koš je prázdný.")}<div class="muted" style="margin-top:6px">${LANG === "en" ? "Not here? The recycle bin catches only files deleted over the network. Older versions of all files are in" : "Nenašel jsi soubor? Koš zachytí jen soubory smazané přes síť. Starší verze všech souborů najdeš ve"} <a href="#snapshots">${LANG === "en" ? "Snapshots" : "Snapshotech"}</a>${LANG === "en" ? " (Browse and restore…)." : " (Procházet a obnovit…)."}</div></td></tr>`;
    if (rows.length > 1000) $("#trBody").insertAdjacentHTML("beforeend", `<tr><td colspan="8" class="muted">${en ? `Showing 1000 of ${rows.length} – narrow the search.` : `Zobrazeno 1000 z ${rows.length} – zúži hledání.`}</td></tr>`);
    $$("[data-ind]").forEach(c => c.indeterminate = true);
    $("#trAll").checked = nItems > 0 && items.every(i => sel.has(key(i)));
    $("#trRestore").disabled = $("#trDel").disabled = !sel.size;
    $$("[data-tr]").forEach(c => c.onchange = () => { flat[+c.dataset.tr].items.forEach(i => c.checked ? sel.add(key(i)) : sel.delete(key(i))); draw(); });
    $$("[data-tr-one]").forEach(b => b.onclick = () => act("restore", flat[+b.dataset.trOne].items, !!flat[+b.dataset.trOne].folder));
    $$("[data-trg]").forEach(b => b.onclick = () => { open_.has(b.dataset.trg) ? open_.delete(b.dataset.trg) : open_.add(b.dataset.trg); draw(); });
    rows._items = items;
  };
  const picked = () => d.items.filter(i => sel.has(key(i)));
  // po dávkách 500 souborů s průběhem v okně – velký koš nenarazí na časový limit webového serveru
  const trashBatch = async (action, items) => {
    const N = items.length, B = 500, tot = { done: 0, failed: [] };
    const acts = $("#cfmOk")?.closest(".modal-actions");
    let pr = $("#trProg");
    if (N > B && !pr && acts) { acts.insertAdjacentHTML("beforebegin", `<div id="trProg" style="margin:10px 0"><div class="bar"><span style="width:0%"></span></div><p class="muted" style="font-size:12.5px;margin:6px 0 0"></p></div>`); pr = $("#trProg"); }
    for (let k = 0; k < N; k += B) {
      let r;
      try { r = await api("/api/trash/items", { method: "POST", body: { action, items: items.slice(k, k + B).map(i => ({ share: i.share, user: i.user, path: i.path })) } }); }
      catch (e) {
        if (!k) throw e;                              // hned první dávka: okno ukáže chybu, nic se nestalo
        tot.error = e.message;                        // později: hotové dávky platí, zbytek se nepovedl
        tot.failed.push(...items.slice(k).map(i => i.path));
        break;
      }
      tot.done += r.done; tot.failed.push(...(r.failed || []));
      if (pr) { const d_ = Math.min(N, k + B); pr.querySelector("span").style.width = `${Math.round(d_ / N * 100)}%`;
        pr.querySelector("p").textContent = (action === "restore" ? (en ? "Restoring" : "Obnovuji") : (en ? "Deleting" : "Mažu")) + ` ${d_} / ${N}…`; }
    }
    return tot;
  };
  const act = (action, items, isFolder) => {
    const fo = isFolder && items[0].folder && items.every(i => i.folder === items[0].folder) ? items[0].folder : null;
    if (fo) {
      const n = items.length;
      return confirmBox(action === "restore" ? "Obnovit složku z koše" : "Smazat natrvalo",
        action === "restore" ? (en ? `Folder <b>${esc(fo)}</b> (${n} files) will return to its original place in the shared folder <b>${esc(items[0].share)}</b>.`
                                   : `Složka <b>${esc(fo)}</b> (${czN(n, "soubor", "soubory", "souborů")}) se vrátí na původní místo ve sdílené složce <b>${esc(items[0].share)}</b>.`)
          : (en ? `Folder <b>${esc(fo)}</b> (${n} files) will be deleted permanently.` : `Složka <b>${esc(fo)}</b> (${czN(n, "soubor", "soubory", "souborů")}) se smaže natrvalo.`),
        action === "restore" ? "Obnovit" : "Smazat natrvalo", async () => {
          const r = await trashBatch(action, items);
          toast((action === "restore" ? (en ? "Restored: " : "Obnoveno: ") : (en ? "Deleted: " : "Smazáno: ")) + r.done + (r.failed.length ? (en ? `, failed ${r.failed.length}` : `, nepovedlo se ${r.failed.length}`) : "") + (r.error ? ` – ${r.error}` : ""), !!r.failed.length);
          sel.clear(); render();
        });
    }
    const one = items.length === 1 ? items[0].path : null;
    const title = action === "restore" ? "Obnovit z koše" : "Smazat natrvalo";
    const text = action === "restore"
      ? (one ? (en ? `File <b>${esc(one)}</b> will return to its original place in the shared folder <b>${esc(items[0].share)}</b>.` : `Soubor <b>${esc(one)}</b> se vrátí na původní místo ve sdílené složce <b>${esc(items[0].share)}</b>.`) : (en ? `${items.length} items will return to their original places.` : `${czN(items.length, "položka se vrátí", "položky se vrátí", "položek se vrátí")} na původní místa.`)) + (en ? " If a file with the same name exists there, the restored one is saved as a copy." : " Existuje-li tam soubor se stejným jménem, obnovený se uloží jako kopie.")
      : (en ? `${one ? `File <b>${esc(one)}</b>` : `${items.length} items`} will be deleted permanently – it can then only be restored from a snapshot or backup.`
        : `${one ? `Soubor <b>${esc(one)}</b>` : `${czN(items.length, "položka", "položky", "položek")}`} se smaže natrvalo – obnovit půjde už jen ze snapshotu nebo zálohy.`);
    confirmBox(title, text, action === "restore" ? "Obnovit" : "Smazat natrvalo", async () => {
      const r = await trashBatch(action, items);
      toast((action === "restore" ? (en ? "Restored: " : "Obnoveno: ") : (en ? "Deleted: " : "Smazáno: ")) + r.done + (r.failed.length ? (en ? `, failed ${r.failed.length}` : `, nepovedlo se ${r.failed.length}`) : "") + (r.error ? ` – ${r.error}` : ""), !!r.failed.length);
      sel.clear();
    });
  };
  $("#trQ").oninput = e => { TRF.q = e.target.value; draw(); };
  $("#trShare").onchange = e => { TRF.share = e.target.value; draw(); };
  $("#trUser").onchange = e => { TRF.user = e.target.value; draw(); };
  $("#trAll").onchange = e => { (rows._items || []).forEach(i => e.target.checked ? sel.add(key(i)) : sel.delete(key(i))); draw(); };
  $("#trRestore").onclick = () => act("restore", picked());
  $("#trDel").onclick = () => act("delete", picked());
  $("#trDays").onchange = async e => { try { await api("/api/trash/settings", { method: "POST", body: { days: +e.target.value } }); toast(en ? "Saved" : "Uloženo"); } catch (x) { toast(x.message, true); } };
  $("#trEmpty").onclick = () => {
    const box = modal(`<h2>Vysypat koš</h2><p>Soubory v koši se smažou <b>natrvalo</b> – vrátit půjdou už jen ze snapshotu nebo ze zálohy.</p>
      <label>Které sdílené složky<select id="trEmS"><option value="" data-noi18n>${en ? "all" : "všechny"} (${d.total})</option>${shares.map(s => `<option value="${esc(s)}" data-noi18n>${esc(s)} (${d.summary.shares[s].count})</option>`).join("")}</select></label>
      <div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn danger solid" id="trEmOk">Vysypat</button></div>`);
    box.querySelector("[data-x]").onclick = closeModal;
    $("#trEmOk").onclick = async () => {
      try { const r = await api("/api/trash/empty", { method: "POST", body: { share: $("#trEmS").value || null } }); closeModal(); toast((en ? "Deleted: " : "Smazáno: ") + r.deleted); render(); }
      catch (x) { toast(x.message, true); }
    };
  };
  draw();
};

// ------------------------------------------------------------ Logy systému
const LOG_SRC = [
  ["Systémový deník", [["all", "Vše"], ["archa", "Holbox NAS (web, pomocník, údržba)"], ["storage", "Úložiště – ZFS, SMART, snapshoty"],
    ["backup", "Zálohy"], ["shares", "Sdílení – SMB a NFS"], ["smbaudit", "Sdílení – protokol změn (kdo co změnil)"], ["iscsi", "iSCSI disky"], ["ups", "UPS"],
    ["vm", "Aplikace (virtuální stroje)"], ["access", "Přístup – SSH a web server"], ["network", "Síť a čas"],
    ["update", "Aktualizace systému"], ["kernel", "Jádro a hardware (disky, síť, USB)"]]],
  ["Soubory logů", [["f_update", "Aktualizace Holbox NAS"], ["f_unattended", "Automatické bezpečnostní aktualizace"],
    ["f_dpkg", "Instalace balíčků (dpkg)"], ["f_smbd", "Samba – smbd"], ["f_nmbd", "Samba – nmbd"], ["f_winbind", "Samba – winbind"],
    ["f_nginx", "Web server – chyby"], ["f_net", "Změny nastavení sítě"], ["f_restore", "Obnova nastavení ze zálohy"]]],
];
const LOGF = { source: "all", prio: "all", range: "24h", limit: 500, q: "", follow: false };
const logPrio = p => p <= 3 ? `<span class="badge bad">chyba</span>` : p === 4 ? `<span class="badge warn">varování</span>`
  : p === 5 ? `<span class="badge info">oznámení</span>` : p === 7 ? `<span class="badge">ladění</span>` : `<span class="badge">info</span>`;
const logDt = t => new Date(t * 1000).toLocaleString(LANG === "en" ? "en-GB" : "cs-CZ", { day: "numeric", month: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" });
const AUD_ACT = { mkdir: ["nová složka", "ok"], create: ["nový soubor", "ok"], overwrite: ["uložen", "info"], write: ["změna", "info"],
  rename: ["přejmenováno / přesunuto", "warn"], delete: ["smazáno", "bad"] };
const logUnit = r => (r.u || "").replace(/\.service$/, "") || r.id;
pages.logs = async () => {
  const isFile = () => LOGF.source.startsWith("f_");
  const isAud = () => LOGF.source === "smbaudit";
  main().innerHTML = `<div class="row"><div><h1>Logy systému</h1><p class="sub">Záznamy služeb NASu – když něco nefunguje, tady se dá najít příčina</p></div><span class="spacer"></span>
      <button class="btn" id="lgRe">↻ Obnovit</button><button class="btn" id="lgDl">Stáhnout</button></div>
    <div class="card"><div class="lg-filters">
      <label>Zdroj<select id="lgSrc">${LOG_SRC.map(([g, xs]) => `<optgroup label="${esc(LANG === "en" ? { "Systémový deník": "System journal", "Soubory logů": "Log files" }[g] : g)}">${xs.map(([k, l]) => `<option value="${k}">${esc(l)}</option>`).join("")}</optgroup>`).join("")}</select></label>
      <label class="lg-j">Závažnost<select id="lgPrio"><option value="all">Vše</option><option value="warning">Varování a chyby</option><option value="err">Jen chyby</option></select></label>
      <label class="lg-j">Období<select id="lgRange"><option value="1h">Poslední hodina</option><option value="24h">Posledních 24 hodin</option><option value="7d">Posledních 7 dní</option>
        <option value="30d">Posledních 30 dní</option><option value="boot">Od posledního startu</option><option value="prevboot">Předchozí start (před restartem)</option><option value="all">Celá historie</option></select></label>
      <label>Řádků<select id="lgLim"><option>200</option><option>500</option><option>2000</option><option>5000</option></select></label>
      <label class="lg-q">Hledat<input id="lgQ" placeholder="text ve zprávě…"></label></div>
      <div class="row" style="margin:10px 0 12px"><label class="check"><input type="checkbox" id="lgFollow"> sledovat živě (obnovit každých 5 s)</label><span class="spacer"></span><span class="muted" id="lgN" data-noi18n></span></div>
      <div id="lgOut"><div class="empty">Načítám…</div></div></div>
    <div class="card block"><div class="card-head"><h2>Uchovávání logů</h2></div>
      <p class="muted" style="margin-top:0">Starší záznamy se mažou automaticky – podle toho, co nastane dřív: uplyne nastavená doba, nebo se zaplní místo. Disk se tak nikdy nezaplní a protokol změn nevytlačí systémové logy.</p>
      <div class="lg-ret"><label>Logy systému – uchovat<select id="lgKeepS"></select><span class="muted">nejvýš 1 GB · zabírá <b id="lgUsedS">…</b></span></label>
        <label>Protokol změn ve sdílení – uchovat<select id="lgKeepA"></select><span class="muted">nejvýš 500 MB · zabírá <b id="lgUsedA">…</b></span></label>
        <div><button class="btn primary" id="lgKeepOk" disabled>Uložit</button></div></div></div>
    <details class="card block help"><summary><h2 style="display:inline">Jak logy číst</h2></summary><div class="help-grid">
      <div><h3>Systémový deník</h3><p>Zprávy všech služeb NASu z deníku systemd (journald). Nejnovější záznamy jsou nahoře. Deník přežije restart – volbou <b>Předchozí start</b> zjistíš, co se dělo těsně před pádem nebo restartem.</p></div>
      <div><h3>Závažnost</h3><p><b>chyba</b> = něco selhalo, <b>varování</b> = stojí za pozornost, <b>oznámení / info</b> = běžný provoz. Pro hledání problému začni volbou <b>Varování a chyby</b>.</p></div>
      <div><h3>Soubory logů</h3><p>Některé programy si vedou vlastní soubory (Samba, aktualizace, instalace balíčků). Zobrazí se konec souboru, nejnovější řádky dole.</p></div>
      <div><h3>Stáhnout</h3><p>Uloží právě zobrazené záznamy jako textový soubor – hodí se, když řešíš problém s někým dalším. Logy můžou obsahovat názvy počítačů, IP adresy a jména uživatelů.</p></div>
      <div><h3>Protokol změn ve sdílení</h3><p>U sdílené složky ho zapneš v <b>Sdílené složky → Upravit</b>. Ukazuje, kdo (uživatel NASu, počítač a IP) vytvořil, změnil, přejmenoval, přesunul nebo smazal soubor či složku. Má smysl, když má každý vlastní účet. Smazané soubory vrátíš ze snapshotu.</p></div>
      <div><h3>Historie akcí</h3><p>Kdo co změnil ve webové správě, najdeš na stránce <a href="#audit">Historie akcí</a>. Logy ukazují, co pak dělaly samotné služby.</p></div>
    </div></details>`;
  $("#lgSrc").value = LOGF.source; $("#lgPrio").value = LOGF.prio; $("#lgRange").value = LOGF.range;
  $("#lgLim").value = String(LOGF.limit); $("#lgQ").value = LOGF.q; $("#lgFollow").checked = LOGF.follow;
  let data = null, seq = 0;
  const load = async quiet => {
    $$(".lg-j").forEach(x => x.classList.toggle("hidden", isFile())); $(".lg-filters").classList.toggle("lg-file", isFile());
    $("#lgPrio").closest("label").classList.toggle("hidden", isFile() || isAud());
    const my = ++seq;
    const qs = new URLSearchParams({ source: LOGF.source, prio: LOGF.prio, range: LOGF.range, limit: LOGF.limit, q: LOGF.q });
    if (!quiet) $("#lgOut").innerHTML = `<div class="empty">Načítám…</div>`;
    let d;
    try { d = await api("/api/logs?" + qs); }
    catch (e) { if (!e.stale && my === seq && $("#lgOut")) $("#lgOut").innerHTML = `<div class="err">${esc(e.message)}</div>`; return; }
    if (my !== seq || !$("#lgOut")) return;                         // mezitím jiný filtr nebo jiná stránka
    data = d;
    if (d.audit) {
      const rows = d.audit.slice().reverse(), en = LANG === "en";
      $("#lgN").textContent = en ? `${rows.length} changes` : `${rows.length} změn`;
      $("#lgOut").innerHTML = (d.err ? `<div class="notice">${esc(d.err)}</div>` : "")
        + (!d.enabled.length ? `<div class="notice">Protokol změn není zapnutý u žádné sdílené složky. Zapneš ho na stránce <a href="#shares">Sdílené složky</a> → <b>Upravit</b> → <b>Protokol změn</b>.</div>`
          : `<p class="muted" style="margin:0 0 10px">Protokol je zapnutý pro: <b data-noi18n>${d.enabled.map(esc).join(", ")}</b>. Čtení souborů se nezobrazuje, jen změny.</p>`)
        + `<div class="table-wrap lg-wrap"><table class="lg-tbl lg-aud"><thead><tr><th>Čas</th><th>Uživatel</th><th>Počítač</th><th>Sdílená složka</th><th>Akce</th><th>Soubor / složka</th></tr></thead><tbody>
        ${rows.map(r => { const a = AUD_ACT[r.act] || [r.act, ""];
          return `<tr><td class="muted" style="white-space:nowrap">${logDt(r.t)}</td><td data-noi18n><b>${esc(r.user)}</b></td>
          <td class="lg-unit" data-noi18n title="${esc(r.ip)}">${esc(r.machine || r.ip)}<div class="muted" style="font-size:11.5px">${esc(r.ip)}</div></td>
          <td data-noi18n>${esc(r.share)}</td><td><span class="badge ${a[1]}">${a[0]}</span></td>
          <td class="lg-msg" data-noi18n>${esc(r.path)}${r.to ? ` <span class="muted">→</span> ${esc(r.to)}` : ""}</td></tr>`; }).join("")
        || `<tr><td colspan="6" class="empty">Žádné změny – zkus delší období.</td></tr>`}</tbody></table></div>`;
    } else if (d.items) {
      const rows = d.items.slice().reverse();
      $("#lgN").textContent = LANG === "en" ? `${rows.length} entries${rows.length >= LOGF.limit ? " (newest shown)" : ""}` : `${rows.length} záznamů${rows.length >= LOGF.limit ? " (zobrazeny nejnovější)" : ""}`;
      $("#lgOut").innerHTML = (d.err ? `<div class="notice">${esc(d.err)}</div>` : "") + `<div class="table-wrap lg-wrap"><table class="lg-tbl"><thead><tr><th>Čas</th><th>Závažnost</th><th>Služba</th><th>Zpráva</th></tr></thead><tbody>
        ${rows.map(r => `<tr class="${r.p <= 3 ? "lg-err" : r.p === 4 ? "lg-warn" : ""}"><td class="muted" style="white-space:nowrap">${logDt(r.t)}</td><td>${logPrio(r.p)}</td>
          <td class="lg-unit" data-noi18n title="${esc(r.u || "")}">${esc(logUnit(r))}</td><td class="lg-msg" data-noi18n>${esc(r.m)}</td></tr>`).join("")
        || `<tr><td colspan="4" class="empty">Žádné záznamy – zkus delší období nebo jinou závažnost.</td></tr>`}</tbody></table></div>`;
    } else {
      const en = LANG === "en";
      $("#lgN").textContent = d.exists ? `${d.file} · ${bytes(d.size)} · ${LOGF.q ? d.total + (en ? " matching lines" : " nalezených řádků") : (en ? "modified " : "změněno ") + dt(d.mtime)}` : "";
      $("#lgOut").innerHTML = !d.exists ? `<div class="empty" data-noi18n>${en ? "File" : "Soubor"} <code>${esc(d.file)}</code> ${en ? "does not exist yet – the service has not written anything." : "zatím neexistuje – služba ještě nic nezapsala."}</div>`
        : d.lines.length ? `<pre class="log lg-pre" data-noi18n>${esc(d.lines.join("\n"))}</pre>` : `<div class="empty">Žádné řádky.</div>`;
      const pre = $(".lg-pre"); if (pre) pre.scrollTop = pre.scrollHeight;
    }
  };
  const set = (k, v) => { LOGF[k] = v; load(); };
  $("#lgSrc").onchange = e => set("source", e.target.value);
  $("#lgPrio").onchange = e => set("prio", e.target.value);
  $("#lgRange").onchange = e => set("range", e.target.value);
  $("#lgLim").onchange = e => set("limit", +e.target.value);
  let qT; $("#lgQ").oninput = e => { clearTimeout(qT); qT = setTimeout(() => set("q", e.target.value.trim()), 500); };
  $("#lgRe").onclick = () => load();
  const follow = () => { clearInterval(timer); if (LOGF.follow) timer = setInterval(() => { if (page === "logs" && $("#modal").classList.contains("hidden")) load(true); }, 5000); };
  $("#lgFollow").onchange = e => { LOGF.follow = e.target.checked; follow(); };
  $("#lgDl").onclick = () => {
    if (!data) return;
    const p2 = n => String(n).padStart(2, "0");
    const ts = t => { const x = new Date(t * 1000); return `${x.getFullYear()}-${p2(x.getMonth() + 1)}-${p2(x.getDate())} ${p2(x.getHours())}:${p2(x.getMinutes())}:${p2(x.getSeconds())}`; };
    const PN = ["EMERG", "ALERT", "CRIT", "ERR", "WARNING", "NOTICE", "INFO", "DEBUG"];
    const txt = data.audit ? data.audit.map(r => `${ts(r.t)} ${r.user} ${r.machine} ${r.ip} [${r.share}] ${r.act}: ${r.path}${r.to ? " -> " + r.to : ""}`).join("\n")
      : data.items ? data.items.map(r => `${ts(r.t)} ${PN[r.p] || r.p} ${logUnit(r)}: ${r.m}`).join("\n") : data.lines.join("\n");
    const blob = new Blob([txt + "\n"], { type: "text/plain" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = `holbox-nas-log_${LOGF.source}_${HOST}.txt`;
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  follow();
  const keepOpts = n => [1, 3, 6, 12].map(m => `<option value="${m}" ${m === n ? "selected" : ""}>${m === 1 ? "1 měsíc" : m === 12 ? "12 měsíců" : m + (m < 5 ? " měsíce" : " měsíců")}</option>`).join("");
  const showRet = r => {
    if (!$("#lgKeepS")) return;
    $("#lgKeepS").innerHTML = keepOpts(r.system); $("#lgKeepA").innerHTML = keepOpts(r.audit);
    $("#lgUsedS").textContent = bytes(r.used.system); $("#lgUsedA").textContent = bytes(r.used.audit);
    $("#lgKeepOk").disabled = false;
  };
  api("/api/logs/retention").then(showRet).catch(e => { if ($("#lgUsedS")) $("#lgUsedS").textContent = e.message; });
  $("#lgKeepOk").onclick = async () => {
    $("#lgKeepOk").disabled = true;
    try { showRet(await api("/api/logs/retention", { method: "POST", body: { system: +$("#lgKeepS").value, audit: +$("#lgKeepA").value } })); toast("Uchovávání logů uloženo"); }
    catch (e) { toast(e.message, true); $("#lgKeepOk").disabled = false; }
  };
  await load();
};


// Průběh instalace / odebrání náhledů videí (kroky + ukazatel podle výstupu apt)
function vtProgress(pr) {
  pr = pr || { kind: "install", step: 1, pct: 2, done: 0, total: 0 };
  const rem = pr.kind === "remove";
  const steps = rem ? ["Příprava", "Odebírání programu", "Hotovo"] : ["Příprava", "Stahování", "Instalace", "Hotovo"];
  const what = rem ? (pr.total ? `odebráno ${Math.floor(pr.done / 2)} z ${pr.total / 2} balíčků` : "")
    : pr.step === 2 ? `staženo ${pr.done} z ${pr.total} balíčků` : pr.step === 3 ? `nainstalováno ${Math.floor(pr.done / 2)} z ${pr.total / 2} balíčků` : "";
  return `<div class="ha-prog"><div class="row"><b>${rem ? "Odebírám program pro náhledy videí…" : "Instaluji program pro náhledy videí…"}</b><span class="spacer"></span><span class="muted" data-noi18n>${pr.pct} %</span></div>
    <ol class="ha-steps row-steps">${steps.map((t, i) => `<li class="${i + 1 < pr.step ? "done" : i + 1 === pr.step ? "now" : ""}"><span>${i + 1 < pr.step ? "✓" : i + 1}</span>${t}</li>`).join("")}</ol>
    <div class="bar ha-bar run"><span style="width:${pr.pct}%"></span></div>
    <p class="muted" style="font-size:12.5px;margin:8px 0 0">${what ? `<span data-noi18n>${esc(LANG === "en" ? what.replace("staženo", "downloaded").replace("nainstalováno", "installed").replace("odebráno", "removed").replace(" z ", " of ").replace("balíčků", "packages") : what)}</span> · ` : ""}Okno můžeš zavřít – pokračuje to na pozadí.</p></div>`;
}

// Náhledy videí – volitelné, program (ffmpegthumbnailer, ~175 MB) se doinstaluje až na přání
async function vthumbsDialog() {
  const box = modal(`<h2>Náhledy videí</h2><div class="empty">Zjišťuji stav…</div>`);
  const mid = box.dataset.mid;
  box._onClose = () => render();              // i po Esc – stránka ukáže dlaždice s náhledy / bez nich
  const draw = async () => {
    let st;
    try { st = await api("/api/files/videothumbs"); } catch (e) { st = { error: e.message }; }
    if (box.dataset.mid !== mid || $("#modal").classList.contains("hidden")) return;
    const busy = st.busy;
    box.innerHTML = `<h2>Náhledy videí</h2>
      ${st.error ? `<div class="err">${esc(st.error)}</div>` : busy ? vtProgress(st.progress)
        : st.installed ? `<p>Náhledy videí jsou <b>zapnuté</b> – v zobrazení <b>Dlaždice</b> se u videí ukazuje snímek z videa.</p>
          <p class="muted">Vypnutím se odebere program pro náhledy a uvolní se asi 175 MB.</p>`
        : `<p>V zobrazení <b>Dlaždice</b> se u videí místo ikony ukáže snímek z videa.</p>
          <p>Holbox k tomu doinstaluje program pro práci s videem (asi <b>175 MB</b>, z internetu). Instalace trvá pár minut a jde kdykoli zase vypnout.</p>
          <p class="muted">Přehrávání videí v náhledu funguje i bez toho.</p>`}
      ${!busy && st.log && !/HOTOVO/.test(st.log) ? `<details><summary class="muted">Poslední pokus se nepovedl – podrobnosti</summary><pre class="log">${esc(st.log)}</pre></details>` : ""}
      <div class="err" id="vtErr"></div>
      <div class="modal-actions"><button class="btn" data-x>Zavřít</button>
        ${!busy && !st.error ? (st.installed ? `<button class="btn danger" id="vtGo" data-a="remove">Vypnout náhledy videí</button>` : `<button class="btn primary" id="vtGo" data-a="install">Zapnout náhledy videí</button>`) : ""}</div>`;
    box.querySelector("[data-x]").onclick = closeModal;
    $("#vtGo")?.addEventListener("click", async e => {
      e.target.disabled = true;
      try { await api("/api/files/videothumbs", { method: "POST", body: { action: e.target.dataset.a } }); setTimeout(draw, 1500); }
      catch (err) { $("#vtErr").textContent = err.message; e.target.disabled = false; }
    });
    if (busy) setTimeout(draw, 2000);
  };
  draw();
}
