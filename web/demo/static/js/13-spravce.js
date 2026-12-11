// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Ondrej Holba
"use strict";
// Holbox NAS – web: Správce souborů – dva panely v Prohlížeči souborů (kopírovat, přesunout, přejmenovat, nová složka,
// smazat do koše). Úlohy běží na NASu na pozadí (fileops.py jako uživatel sdílení), průběh se ukazuje dole a v rohu.
const FM = { act: 0, panes: [{ path: "", sel: new Set(), cur: 0, filter: "" }, { path: "", sel: new Set(), cur: 0, filter: "" }],
  data: [null, null], jobs: [], poll: null, seen: new Set(), sort: "name", dir: 1 };
try { const s = JSON.parse(localStorage.getItem("holbox-fm") || "{}"); [0, 1].forEach(i => { if (s.p && typeof s.p[i] === "string") FM.panes[i].path = s.p[i]; }); if (s.a === 1) FM.act = 1; } catch { }
const fmSave = () => { try { localStorage.setItem("holbox-fm", JSON.stringify({ p: FM.panes.map(p => p.path), a: FM.act })); } catch { } };
const FM_ICONS = {
  copy: '<rect x="8.5" y="8.5" width="12" height="12" rx="2"/><path d="M15.5 8.5V5.5a2 2 0 0 0-2-2h-8a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h3"/>',
  move: '<path d="M3.5 7.5A2 2 0 0 1 5.5 5.5h4l2 2.5h7a2 2 0 0 1 2 2v7.5a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/><path d="M10 13.5h6M13.5 11l2.5 2.5-2.5 2.5"/>',
  newdir: '<path d="M3.5 7.5A2 2 0 0 1 5.5 5.5h4l2 2.5h7a2 2 0 0 1 2 2v7.5a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/><path d="M12 11v6M9 14h6"/>',
  rename: '<path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>',
  swap: '<path d="M4 8h14M14.5 4.5 18 8l-3.5 3.5"/><path d="M20 16H6M9.5 12.5 6 16l3.5 3.5"/>',
  same: '<path d="M4 6h7v12H4zM13 6h7v12h-7z"/><path d="M8.5 12h7"/>',
  refresh: '<path d="M20 11.5A8 8 0 0 0 6.3 6.3L4 8.5"/><path d="M4 4v4.5h4.5"/><path d="M4 12.5a8 8 0 0 0 13.7 5.2L20 15.5"/><path d="M20 20v-4.5h-4.5"/>',
  up: '<path d="M12 19V5M6 11l6-6 6 6"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  warn: '<path d="M12 3.5 21.5 20h-19z"/><path d="M12 10v4.5M12 17.5h.01"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.6 9.3a2.5 2.5 0 0 1 4.8.9c0 1.7-2.4 2.2-2.4 3.8M12 17h.01"/>',
  keys: '<rect x="2.5" y="6" width="19" height="12" rx="2"/><path d="M6 10h.01M9.5 10h.01M13 10h.01M16.5 10h.01M7.5 14h9"/>',
};
Object.assign(ICONS, FM_ICONS);
const fmEn = () => LANG === "en";
const fmN = (n, cs1, cs2, cs5, en1, enN) => fmEn() ? `${n} ${n === 1 ? en1 : enN}` : czN(n, cs1, cs2, cs5);
const fmItems = n => fmN(n, "položka", "položky", "položek", "item", "items");
const fmItemsAcc = n => fmN(n, "položku", "položky", "položek", "item", "items");   // „Kopírovat 1 položku“
const fmLabel = path => { if (!path) return tr("Všechny pooly", "All pools"); const [p, ...r] = path.split("/"); return [PL(p), ...r].join(" / "); };
const fmOther = () => 1 - FM.act;

// ------------------------------------------------------------ stránka
async function fmPage(quiet) {
  await Promise.all([0, 1].map(i => fmLoad(i, quiet)));
  if (page !== "files" || FS.mode !== "fm") return;
  if (!quiet || !$("#fmRoot")) { FM.act = 0; fmDraw(); fmFocus(); }      // po otevření rovnou ovládat šipkami v levém panelu
  if (FM.focusName) { const nm = FM.focusName; FM.focusName = null; fmFocusName(0, nm); }   // z analyzátoru místa: kurzor na souboru
  fmJobsStart();
}
async function fmLoad(i, quiet) {
  const P = FM.panes[i];
  try { FM.data[i] = await api("/api/files?path=" + encodeURIComponent(P.path)); }
  catch (e) {
    if (P.path && !e.stale) { P.path = ""; return fmLoad(i, quiet); }
    FM.data[i] = { path: P.path, items: [], error: e.message };
  }
  if (P.loaded !== FM.data[i].path) { P.sel = new Set(); P.cur = 0; P.anchor = null; P.loaded = FM.data[i].path; }
  P.path = FM.data[i].path || "";
  fmSave();
}
function fmRows(i) {
  const P = FM.panes[i], r = FM.data[i] || { items: [] };
  let items = r.items.filter(x => FS.hidden || !x.hidden);
  if (P.filter) items = items.filter(x => x.name.toLowerCase().includes(P.filter.toLowerCase()));
  const key = { name: x => x.name.toLowerCase(), size: x => x.size, mtime: x => x.mtime }[FM.sort];
  items.sort((a, b) => (b.dir - a.dir) || (key(a) > key(b) ? 1 : key(a) < key(b) ? -1 : 0) * FM.dir);
  return items;
}
function fmDraw() {
  const en = fmEn();
  main().innerHTML = `
    <div class="row"><div><h1>${tr("Prohlížeč souborů", "File browser")}</h1><p class="sub">${tr("Správce souborů – dva panely: kopírování a přesun přímo na NASu, bez cesty přes síť", "File manager – two panes: copy and move right on the NAS, without going over the network")}</p></div>
      <span class="spacer"></span>${fsModeSeg()}</div>
    <div class="card fm" id="fmRoot">
      <div class="fm-tools">
        <button class="btn fm-t primary" id="fmCopy" title="F5">${ic("copy")}<span>${tr("Kopírovat", "Copy")}</span><kbd>F5</kbd></button>
        <button class="btn fm-t" id="fmMove" title="F6">${ic("move")}<span>${tr("Přesunout", "Move")}</span><kbd>F6</kbd></button>
        <span class="fm-sep"></span>
        <button class="btn fm-t" id="fmMkdir" title="F7">${ic("newdir")}<span>${tr("Nová složka", "New folder")}</span><kbd>F7</kbd></button>
        <button class="btn fm-t" id="fmRename" title="F2">${ic("rename")}<span>${tr("Přejmenovat", "Rename")}</span><kbd>F2</kbd></button>
        <button class="btn fm-t" id="fmLink" title="${tr("Odkaz ke stažení nebo schránka pro příjem souborů", "Download link or file drop box")}">${ic("link")}<span>${tr("Sdílet odkazem", "Share with a link")}</span></button>
        <button class="btn fm-t danger" id="fmDel" title="F8 / Delete">${ic("trash")}<span>${tr("Smazat", "Delete")}</span><kbd>F8</kbd></button>
        <span class="spacer"></span>
        <button class="btn sm fm-help" id="fmHelp" title="${tr("Co správce umí a jak se ovládá", "What the manager can do and how to use it")}">${ic("help", "sm")} ${tr("Nápověda", "Help")}</button>
        <button class="btn sm fm-i" id="fmSwap" title="${tr("Prohodit panely", "Swap panes")}">${ic("swap")}</button>
        <button class="btn sm fm-i" id="fmSame" title="${tr("Druhý panel na stejnou složku", "Other pane to the same folder")}">${ic("same")}</button>
        <button class="btn sm fm-i" id="fmRefresh" title="${tr("Načíst znovu", "Reload")}">${ic("refresh")}</button>
        <label class="check fm-hid" title="${tr("Zobrazit soubory začínající tečkou", "Show files starting with a dot")}"><input type="checkbox" id="fmHidden" ${FS.hidden ? "checked" : ""}> ${tr("skryté", "hidden")}</label>
      </div>
      <div class="fm-panes">${[0, 1].map(i => `<section class="fm-pane" id="fmP${i}" data-p="${i}"></section>`).join(`<div class="fm-mid" aria-hidden="true"><span id="fmArrow">${FM.act === 0 ? "→" : "←"}</span></div>`)}</div>
      <div class="fm-keys muted">${en
        ? "<b>Tab</b> switch pane · <b>↑↓</b> move · <b>Space</b> select · <b>Enter</b> open · <b>Backspace</b> up · <b>Ctrl+A</b> all · drag & drop = copy, with <b>Shift</b> = move"
        : "<b>Tab</b> přepnout panel · <b>↑↓</b> pohyb · <b>Mezerník</b> vybrat · <b>Enter</b> otevřít · <b>Backspace</b> o úroveň výš · <b>Ctrl+A</b> vše · přetažení = kopie, s <b>Shift</b> = přesun"}</div>
    </div>
    <div id="fmJobs"></div>`;
  fsModeBind();
  [0, 1].forEach(fmDrawPane);
  fmTools();
  fmJobsDraw();
  $("#fmCopy").onclick = () => fmTransfer("copy");
  $("#fmMove").onclick = () => fmTransfer("move");
  $("#fmMkdir").onclick = fmMkdir;
  $("#fmRename").onclick = fmRename;
  $("#fmDel").onclick = fmDelete;
  $("#fmLink").onclick = () => { const x = fmPicked()[0]; if (x) linkDialog(FM.panes[FM.act].path + "/" + x.name, !!x.dir); };
  $("#fmSwap").onclick = () => { FM.panes.reverse(); FM.data.reverse(); fmSave(); [0, 1].forEach(fmDrawPane); fmTools(); fmFocus(); };
  $("#fmSame").onclick = async () => { const o = fmOther(); FM.panes[o].path = FM.panes[FM.act].path; FM.panes[o].filter = ""; await fmLoad(o); fmDrawPane(o); fmTools(); fmFocus(); };
  $("#fmRefresh").onclick = () => fmReload().then(fmFocus);
  $("#fmHelp").onclick = fmHelp;
  $("#fmHidden").onchange = e => { FS.hidden = e.target.checked; fsSave(); [0, 1].forEach(fmDrawPane); fmTools(); fmFocus(); };
}
async function fmReload(only) {
  const which = only === undefined ? [0, 1] : [only];
  await Promise.all(which.map(i => fmLoad(i, true)));
  if (page !== "files" || FS.mode !== "fm" || !$("#fmRoot")) return;
  const had = document.activeElement?.closest?.(".fm-list");     // překreslení nesmí vzít kurzor klávesnice
  which.forEach(fmDrawPane);
  fmTools();
  if (had) fmFocus();
}
function fmDrawPane(i) {
  const P = FM.panes[i], r = FM.data[i] || { items: [] }, el = $("#fmP" + i);
  if (!el) return;
  const items = P.items = fmRows(i), parts = P.path ? P.path.split("/") : [];
  const df = new Intl.DateTimeFormat(LANG === "en" ? "en-GB" : "cs-CZ", { day: "numeric", month: "numeric", year: "numeric", hour: "2-digit", minute: "2-digit" });
  P.cur = Math.max(0, Math.min(P.cur, items.length - (P.path ? 0 : 1)));
  const crumbs = [`<a data-go="">${ic("home", "sm")}</a>`].concat(parts.map((p, k) => `<span class="muted">›</span><a data-go="${esc(parts.slice(0, k + 1).join("/"))}">${esc(k === 0 ? PL(p) : p)}</a>`)).join("");
  const th = (k, l, cls = "") => `<th class="${cls} sortable" data-sort="${k}">${l}${FM.sort === k ? (FM.dir > 0 ? " ▲" : " ▼") : ""}</th>`;
  const off = P.path ? 1 : 0;                         // řádek „..“ je index 0
  const badge = x => (x.ds ? ` <span class="badge fm-ds" title="${tr("Samostatná složka (dataset) – přesouvá a maže se na stránce Složky", "Separate folder (dataset) – moved and deleted on the Folders page")}">${tr("složka NASu", "NAS folder")}</span>` : "")
    + (x.backup ? ` <span class="badge info">${tr("záloha", "backup")}</span>` : "");
  const icon = x => x.kind === "pool" ? `<span class="fm-ico pool">${ic("drive")}</span>` : x.dir ? `<span class="fm-ico dir">${ic("folder")}</span>` : `<span class="fm-ico">${KIND_ICON[x.kind] || "📄"}</span>`;
  el.className = "fm-pane" + (FM.act === i ? " active" : "");
  const free = r.free != null && P.path ? `<span class="fm-free" title="${tr("Volné místo v této složce", "Free space in this folder")}">${bytes(r.free)} ${tr("volno", "free")}</span>` : "";
  el.innerHTML = `
    <header class="fm-head"><span class="fm-side">${i === 0 ? tr("LEVÝ", "LEFT") : tr("PRAVÝ", "RIGHT")}</span><div class="fm-crumbs">${crumbs}</div>${free}</header>
    ${r.backup ? `<div class="fm-note info">🛟 ${tr("Záloha – jen pro čtení. Odsud jde jen kopírovat.", "Backup – read-only. You can only copy from here.")}</div>` : ""}
    ${r.error ? `<div class="fm-note bad">${esc(r.error)}</div>` : ""}
    <div class="fm-filter"><input placeholder="${tr("Filtr…", "Filter…")}" value="${esc(P.filter)}" data-f="${i}"></div>
    <div class="fm-list" tabindex="0" data-list="${i}">
      <table class="fm-table"><thead><tr>${P.path ? `<th class="fm-cbc"><input type="checkbox" data-all="${i}"></th>` : `<th class="fm-cbc"></th>`}<th class="fm-icc"></th>${th("name", tr("Název", "Name"))}${th("size", tr("Velikost", "Size"), "num")}${th("mtime", tr("Změněno", "Modified"), "fm-dt")}</tr></thead><tbody>
      ${P.path ? `<tr class="fm-row up ${P.cur === 0 ? "cur" : ""}" data-i="0" data-n=".."><td></td><td><span class="fm-ico">${ic("up", "sm")}</span></td><td colspan="3" class="muted">..</td></tr>` : ""}
      ${items.map((x, k) => `<tr class="fm-row ${P.sel.has(x.name) ? "sel" : ""} ${P.cur === k + off ? "cur" : ""}" data-i="${k + off}" data-n="${esc(x.name)}" ${P.path && !x.ds ? 'draggable="true"' : ""}>
        <td class="fm-cbc">${P.path ? `<input type="checkbox" data-cb ${P.sel.has(x.name) ? "checked" : ""}>` : ""}</td><td class="fm-icc">${icon(x)}</td>
        <td class="fm-nm"><span data-noi18n>${x.kind === "pool" ? esc(x.label) : esc(x.name)}</span>${badge(x)}</td>
        <td class="num muted">${x.dir && x.kind !== "pool" ? "" : bytes(x.size)}</td><td class="muted fm-dt">${x.mtime ? df.format(x.mtime * 1000) : ""}</td></tr>`).join("")
        || `<tr><td colspan="5" class="empty">${P.filter ? tr("Nic neodpovídá filtru.", "Nothing matches the filter.") : tr("Prázdná složka.", "Empty folder.")}</td></tr>`}
      </tbody></table></div>
    <footer class="fm-foot">${fmFoot(i, items)}</footer>`;
  fmBindPane(i, items, off);
}
function fmFoot(i, items) {
  const P = FM.panes[i], r = FM.data[i] || {}, files = items.filter(x => !x.dir);
  const selSize = items.reduce((a, x) => a + (P.sel.has(x.name) && !x.dir ? x.size : 0), 0);
  return `${P.sel.size ? `<b>${tr("Vybráno", "Selected")}: ${fmItems(P.sel.size)}</b>${selSize ? " · " + bytes(selSize) : ""}` : `${fmN(items.filter(x => x.dir).length, "složka", "složky", "složek", "folder", "folders")} · ${fmN(files.length, "soubor", "soubory", "souborů", "file", "files")} · ${bytes(files.reduce((a, x) => a + x.size, 0))}`}
      ${r.trash ? `<span class="fm-tr" title="${tr("Smazané soubory jdou do koše této sdílené složky", "Deleted files go to this share's recycle bin")}">${ic("trash", "sm")} ${tr("koš zapnutý", "recycle bin on")}</span>` : P.path ? `<span class="fm-tr off" title="${tr("Tato složka nemá koš – smazání je trvalé", "This folder has no recycle bin – deleting is permanent")}">${tr("bez koše", "no recycle bin")}</span>` : ""}`;
}
// rychlá změna bez překreslení celého panelu (tisíce souborů): kurzor, výběr, patička, zaškrtávátko „vše“
function fmSync(i, items) {
  const P = FM.panes[i], el = $("#fmP" + i);
  if (!el) return;
  el.querySelectorAll(".fm-row").forEach(row => {
    const s = P.sel.has(row.dataset.n), c = +row.dataset.i === P.cur;
    if (row.classList.contains("sel") !== s) { row.classList.toggle("sel", s); const cb = row.querySelector("[data-cb]"); if (cb) cb.checked = s; }
    if (row.classList.contains("cur") !== c) row.classList.toggle("cur", c);
  });
  const all = el.querySelector("[data-all]");
  if (all) { all.checked = items.length > 0 && items.every(x => P.sel.has(x.name)); all.indeterminate = P.sel.size > 0 && !all.checked; }
  el.querySelector(".fm-foot").innerHTML = fmFoot(i, items);
  fmTools();
}
function fmCur(i, idx) {                              // jen přesun kurzoru – dva řádky
  const P = FM.panes[i], el = $("#fmP" + i);
  el.querySelector(".fm-row.cur")?.classList.remove("cur");
  P.cur = idx;
  const r = el.querySelector(`.fm-row[data-i="${idx}"]`);
  if (r) { r.classList.add("cur"); r.scrollIntoView({ block: "nearest" }); }
  fmTools();
}
function fmBindPane(i, items, off) {
  const P = FM.panes[i], el = $("#fmP" + i), list = el.querySelector(".fm-list");
  const focus = () => { if (FM.act !== i) { FM.act = i; fmSave(); $$(".fm-pane").forEach(p => p.classList.toggle("active", +p.dataset.p === i)); fmTools(); } };
  el.addEventListener("mousedown", focus);
  el.querySelectorAll("[data-go]").forEach(a => a.onclick = () => fmGo(i, a.dataset.go));
  el.querySelectorAll("[data-sort]").forEach(t => t.onclick = () => { FM.dir = FM.sort === t.dataset.sort ? -FM.dir : 1; FM.sort = t.dataset.sort; [0, 1].forEach(fmDrawPane); });
  const f = el.querySelector("[data-f]");
  f.oninput = () => { P.filter = f.value; clearTimeout(f._t); f._t = setTimeout(() => { fmDrawPane(i); const g = $(`#fmP${i} [data-f]`); g.focus(); g.setSelectionRange(g.value.length, g.value.length); }, 200); };
  f.onkeydown = e => { if (e.key === "ArrowDown" || e.key === "Enter") { e.preventDefault(); list.focus(); } e.stopPropagation(); };
  const all = el.querySelector("[data-all]");
  if (all) {
    all.checked = items.length > 0 && items.every(x => P.sel.has(x.name)); all.indeterminate = P.sel.size > 0 && !all.checked;
    all.onclick = e => { e.stopPropagation(); P.sel = all.checked ? new Set(items.map(x => x.name)) : new Set(); fmSync(i, items); };
  }
  el.querySelectorAll(".fm-row").forEach(row => {
    const n = row.dataset.n, idx = +row.dataset.i;
    row.onclick = e => {
      focus();
      if (n === "..") return fmCur(i, 0);
      if (e.target.matches("[data-cb]")) { P.sel.has(n) ? P.sel.delete(n) : P.sel.add(n); }
      else if (e.shiftKey && P.anchor != null) { const [a, b] = [Math.max(off, Math.min(P.anchor, idx)), Math.max(P.anchor, idx)]; items.slice(a - off, b - off + 1).forEach(x => P.sel.add(x.name)); }
      else if (e.ctrlKey || e.metaKey) { P.sel.has(n) ? P.sel.delete(n) : P.sel.add(n); }
      else if (P.path) { P.sel = new Set([n]); }
      if (!e.shiftKey) P.anchor = idx;                 // Shift+klik vybere rozsah od posledního kliknutí
      P.cur = idx;
      fmSync(i, items); $(`#fmP${i} .fm-list`).focus({ preventScroll: true });
    };
    row.ondblclick = e => { if (!e.target.matches("[data-cb]")) fmOpen(i, n); };
    if (row.draggable) {
      row.ondragstart = e => {
        if (!P.sel.has(n)) { P.sel = new Set([n]); fmSync(i, items); }
        FM.drag = { from: i, items: [...P.sel] };
        e.dataTransfer.effectAllowed = "copyMove"; e.dataTransfer.setData("text/plain", FM.drag.items.join("\n"));
      };
      row.ondragend = () => { FM.drag = null; $$(".fm-pane").forEach(p => p.classList.remove("drop")); };
    }
  });
  el.ondragover = e => { if (FM.drag && FM.drag.from !== i && FM.panes[i].path) { e.preventDefault(); e.dataTransfer.dropEffect = e.shiftKey ? "move" : "copy"; el.classList.add("drop"); } };
  el.ondragleave = e => { if (!el.contains(e.relatedTarget)) el.classList.remove("drop"); };
  el.ondrop = e => { e.preventDefault(); el.classList.remove("drop"); if (!FM.drag || FM.drag.from === i) return;
    FM.act = FM.drag.from; fmTransfer(e.shiftKey ? "move" : "copy"); };
  list.onkeydown = e => fmKey(e, i, items, off);
}
function fmKey(e, i, items, off) {
  const P = FM.panes[i], max = items.length - 1 + off, k = e.key;
  const cur = () => P.cur < off ? ".." : items[P.cur - off]?.name;
  const move = d => fmCur(i, Math.max(0, Math.min(max, P.cur + d)));
  if (k === "ArrowDown") { e.preventDefault(); move(1); }
  else if (k === "ArrowUp") { e.preventDefault(); move(-1); }
  else if (k === "PageDown") { e.preventDefault(); move(12); }
  else if (k === "PageUp") { e.preventDefault(); move(-12); }
  else if (k === "Home") { e.preventDefault(); move(-1e6); }
  else if (k === "End") { e.preventDefault(); move(1e6); }
  else if (k === "Enter") { e.preventDefault(); const n = cur(); if (n) fmOpen(i, n); }
  else if (k === "Backspace") { e.preventDefault(); if (P.path) fmOpen(i, ".."); }
  else if ((k === " " || k === "Insert") && P.path) { e.preventDefault(); const n = cur(); if (n && n !== "..") { P.sel.has(n) ? P.sel.delete(n) : P.sel.add(n); } fmSync(i, items); if (k === "Insert") move(1); }
  else if (k === "Tab") { e.preventDefault(); FM.act = 1 - i; fmSave(); $$(".fm-pane").forEach(p => p.classList.toggle("active", +p.dataset.p === FM.act)); fmTools(); $(`#fmP${FM.act} .fm-list`).focus({ preventScroll: true }); }
  else if ((e.ctrlKey || e.metaKey) && k.toLowerCase() === "a" && P.path) { e.preventDefault(); P.sel = new Set(items.map(x => x.name)); fmSync(i, items); }
  else if (k === "F5") { e.preventDefault(); fmTransfer("copy"); }
  else if (k === "F6") { e.preventDefault(); fmTransfer("move"); }
  else if (k === "F7") { e.preventDefault(); fmMkdir(); }
  else if (k === "F2") { e.preventDefault(); fmRename(); }
  else if (k === "F8" || k === "Delete") { e.preventDefault(); fmDelete(); }
}
// kurzor klávesnice do aktivního panelu (po otevření správce a po zavření dialogu)
function fmFocus() {
  if (page !== "files" || FS.mode !== "fm" || !$("#modal").classList.contains("hidden")) return;
  const a = document.activeElement;
  if (a && a.closest && a.closest("#fmRoot input, #fmRoot select")) return;   // píše se do filtru
  $(`#fmP${FM.act} .fm-list`)?.focus({ preventScroll: true });
  fmScroll(FM.act);
}
new MutationObserver(() => { if ($("#modal").classList.contains("hidden")) setTimeout(fmFocus, 0); })
  .observe($("#modal"), { attributes: true, attributeFilter: ["class"] });
function fmScroll(i) { const r = $(`#fmP${i} .fm-row.cur`); if (r) r.scrollIntoView({ block: "nearest" }); }
async function fmGo(i, path) { const P = FM.panes[i]; P.path = path; P.filter = ""; await fmLoad(i); fmDrawPane(i); fmTools(); $(`#fmP${i} .fm-list`)?.focus({ preventScroll: true }); }
function fmOpen(i, name) {
  const P = FM.panes[i];
  if (name === "..") { const prev = P.path.split("/").pop(); return fmGo(i, P.path.split("/").slice(0, -1).join("/")).then(() => {
    const k = fmRows(i).findIndex(x => x.name === prev); if (k >= 0) { P.cur = k + (P.path ? 1 : 0); fmDrawPane(i); fmScroll(i); $(`#fmP${i} .fm-list`).focus({ preventScroll: true }); } }); }
  const it = (FM.data[i]?.items || []).find(x => x.name === name);
  if (!it) return;
  if (it.dir) return fmGo(i, join(P.path, name));
  fsPreview(P.path, fmRows(i).filter(x => !x.dir), name);
}
// vybrané položky aktivního panelu (nic nevybráno → položka pod kurzorem)
function fmPicked() {
  const i = FM.act, P = FM.panes[i], items = P.items || fmRows(i), off = P.path ? 1 : 0;
  if (!P.path) return [];
  if (P.sel.size) return items.filter(x => P.sel.has(x.name));
  const c = items[P.cur - off];
  return c ? [c] : [];
}
function fmTools() {
  const i = FM.act, o = fmOther(), P = FM.panes[i], Q = FM.panes[o], picked = fmPicked();
  const ro = !!FM.data[i]?.backup, dro = !!FM.data[o]?.backup, anyDs = picked.some(x => x.ds);
  const arrow = i === 0 ? "→" : "←";
  if (!$("#fmCopy")) return;
  $("#fmArrow").textContent = arrow;
  $("#fmCopy span").textContent = tr("Kopírovat", "Copy") + " " + arrow;
  $("#fmMove span").textContent = tr("Přesunout", "Move") + " " + arrow;
  $("#fmCopy").disabled = !picked.length || !Q.path || dro;
  $("#fmMove").disabled = !picked.length || !Q.path || dro || ro || anyDs || Q.path === P.path;
  $("#fmMkdir").disabled = !P.path || ro;
  $("#fmRename").disabled = picked.length !== 1 || ro || anyDs;
  $("#fmDel").disabled = !picked.length || ro || anyDs;
  if ($("#fmLink")) $("#fmLink").disabled = picked.length !== 1 || picked[0].name === "..";
}

// ------------------------------------------------------------ akce
function fmSumm(items) {
  const f = items.filter(x => !x.dir), d = items.filter(x => x.dir);
  return [d.length ? fmN(d.length, "složka", "složky", "složek", "folder", "folders") : "", f.length ? fmN(f.length, "soubor", "soubory", "souborů", "file", "files") + " (" + bytes(f.reduce((a, x) => a + x.size, 0)) + ")" : ""].filter(Boolean).join(" + ");
}
function fmNameList(items) {
  const n = items.slice(0, 6).map(x => `<li>${x.dir ? ic("folder", "sm") : "<span class='fm-li-f'>" + (KIND_ICON[x.kind] || "📄") + "</span>"} <span data-noi18n>${esc(x.name)}</span></li>`).join("");
  return `<ul class="fm-names">${n}${items.length > 6 ? `<li class="muted">${tr("a další", "and")} ${items.length - 6}${fmEn() ? " more" : ""}…</li>` : ""}</ul>`;
}
function fmTransfer(op) {
  const i = FM.act, o = fmOther(), P = FM.panes[i], Q = FM.panes[o], items = fmPicked();
  if (!items.length) return toast(tr("Nejdřív vyber soubory nebo složky", "Select files or folders first"), true);
  if (!Q.path) return toast(tr("Ve druhém panelu otevři cílovou složku", "Open the target folder in the other pane"), true);
  if (FM.data[o]?.backup) return toast(tr("Do zálohy se nezapisuje", "Backups are read-only"), true);
  if (op === "move" && (FM.data[i]?.backup || items.some(x => x.ds))) return toast(tr("Tohle se přesunout nedá", "This cannot be moved"), true);
  const same = P.path === Q.path, crossPool = P.path.split("/")[0] !== Q.path.split("/")[0];
  if (same && op === "move") return toast(tr("Zdroj a cíl je stejná složka", "Source and target are the same folder"), true);
  const t = op === "copy" ? tr("Kopírovat", "Copy") : tr("Přesunout", "Move");
  const box = modal(`<h2>${ic(op === "copy" ? "copy" : "move")} ${t} ${fmItemsAcc(items.length)}</h2>
    <div class="fm-route"><div><small>${tr("Odkud", "From")}</small><b data-noi18n>${esc(fmLabel(P.path))}</b></div><span class="fm-route-a">→</span><div><small>${tr("Kam", "To")}</small><b data-noi18n>${esc(fmLabel(Q.path))}</b></div></div>
    ${fmNameList(items)}<p class="muted">${fmSumm(items)}${items.some(x => x.dir) ? tr(" – velikost složek se spočítá při spuštění", " – folder sizes are counted when it starts") : ""}</p>
    ${same ? `<div class="notice info">${tr("Kopie ve stejné složce dostane jméno „… (kopie)“.", "A copy in the same folder gets the name “… (kopie)”.")}</div>` : `
    <div class="fm-conf"><span class="muted">${tr("Když v cíli už soubor se stejným jménem je:", "If a file with the same name already exists in the target:")}</span>
      <label class="check"><input type="radio" name="fmC" value="skip" checked> <span class="ck"><span>${tr("Přeskočit", "Skip")}</span><small class="hint">${tr("ponechá soubor v cíli, jak je", "keeps the file in the target as it is")}</small></span></label>
      <label class="check"><input type="radio" name="fmC" value="rename"> <span class="ck"><span>${tr("Ponechat oba", "Keep both")}</span><small class="hint">${tr("nový dostane jméno „… (kopie)“", "the new one gets the name “… (kopie)”")}</small></span></label>
      <label class="check"><input type="radio" name="fmC" value="overwrite"> <span class="ck"><span>${tr("Přepsat", "Overwrite")}</span><small class="hint">${tr("soubor v cíli se nahradí – starou verzi vrátí snapshot", "the file in the target is replaced – a snapshot brings the old version back")}</small></span></label></div>`}
    ${op === "move" && crossPool ? `<div class="notice warn">${tr("Přesun na jiný pool = kopie a smazání originálu. Originál se smaže až po úspěšném zkopírování každého souboru.", "Moving to another pool = copy and delete the original. The original is deleted only after each file has been copied successfully.")}</div>` : ""}
    <div class="err" id="fmErr"></div>
    <div class="modal-actions"><button class="btn" data-x>${tr("Zrušit", "Cancel")}</button><button class="btn primary" id="fmGo">${ic(op === "copy" ? "copy" : "move", "sm")} ${t}</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  $("#fmGo").onclick = async () => {
    $("#fmGo").disabled = true;
    try {
      const conflict = box.querySelector("[name=fmC]:checked")?.value || "rename";
      const r = await api("/api/files/op", { method: "POST", body: { op, src: P.path, dst: Q.path, items: items.map(x => x.name), conflict } });
      closeModal(); P.sel = new Set(); fmJobAdded(r.id);
    } catch (e) { $("#fmErr").textContent = e.message; $("#fmGo").disabled = false; }
  };
}
function fmDelete() {
  const i = FM.act, P = FM.panes[i], items = fmPicked(), r = FM.data[i] || {};
  if (!items.length) return;
  if (items.some(x => x.ds)) return toast(tr("Samostatnou složku (dataset) smažeš na stránce Složky", "Delete a separate folder (dataset) on the Folders page"), true);
  const trash = !!r.trash;
  const box = modal(`<h2>${ic("trash")} ${tr("Smazat", "Delete")} ${fmItemsAcc(items.length)}</h2>
    <p class="muted" data-noi18n>${esc(fmLabel(P.path))}</p>${fmNameList(items)}<p class="muted">${fmSumm(items)}</p>
    ${trash ? `<div class="notice info">${ic("trash", "sm")} ${tr("Půjde to do <b>koše</b> – na stránce Koš to vrátíš, dokud se koš nevysype.", "It goes to the <b>recycle bin</b> – you can bring it back on the Recycle bin page until it is emptied.")}</div>
      <label class="check"><input type="checkbox" id="fmPerm"> <span class="ck"><span>${tr("Smazat natrvalo (bez koše)", "Delete permanently (no recycle bin)")}</span><small class="hint">${tr("vrátit to půjde jen ze snapshotu", "it can only be brought back from a snapshot")}</small></span></label>`
      : `<div class="notice warn">${ic("warn", "sm")} ${tr("Tato složka <b>nemá koš</b> – smazání je trvalé. Vrátit to půjde jen ze snapshotu, pokud nějaký je.", "This folder <b>has no recycle bin</b> – deleting is permanent. It can only be brought back from a snapshot, if there is one.")}</div>`}
    <div class="err" id="fmErr"></div>
    <div class="modal-actions"><button class="btn" data-x>${tr("Zrušit", "Cancel")}</button><button class="btn danger solid" id="fmGo">${trash ? tr("Přesunout do koše", "Move to recycle bin") : tr("Smazat natrvalo", "Delete permanently")}</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  const perm = $("#fmPerm");
  if (perm) perm.onchange = () => { $("#fmGo").textContent = perm.checked ? tr("Smazat natrvalo", "Delete permanently") : tr("Přesunout do koše", "Move to recycle bin"); };
  $("#fmGo").onclick = async () => {
    $("#fmGo").disabled = true;
    try {
      const res = await api("/api/files/op", { method: "POST", body: { op: "delete", src: P.path, items: items.map(x => x.name), permanent: !trash || !!perm?.checked } });
      closeModal(); P.sel = new Set(); fmJobAdded(res.id);
    } catch (e) { $("#fmErr").textContent = e.message; $("#fmGo").disabled = false; }
  };
  setTimeout(() => $("#fmGo")?.focus(), 30);
}
function fmAsk(title, label, value, okLabel, onOk) {
  const box = modal(`<h2>${title}</h2><label>${label}<input id="fmName" value="${esc(value)}" autocomplete="off" spellcheck="false"></label>
    <div class="err" id="fmErr"></div><div class="modal-actions"><button class="btn" data-x>${tr("Zrušit", "Cancel")}</button><button class="btn primary" id="fmGo">${okLabel}</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  const inp = $("#fmName"), dot = value.lastIndexOf(".");
  inp.focus(); inp.setSelectionRange(0, dot > 0 ? dot : value.length);    // jméno bez přípony – jako v průzkumníku
  const go = async () => {
    const v = inp.value.trim();
    if (!v) return;
    $("#fmGo").disabled = true;
    try { await onOk(v); closeModal(); } catch (e) { $("#fmErr").textContent = e.message; $("#fmGo").disabled = false; }
  };
  $("#fmGo").onclick = go;
  inp.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); go(); } };
}
function fmMkdir() {
  const i = FM.act, P = FM.panes[i];
  if (!P.path || FM.data[i]?.backup) return;
  fmAsk(`${ic("newdir")} ${tr("Nová složka", "New folder")}`, `${tr("Název složky v", "Folder name in")} <b data-noi18n>${esc(fmLabel(P.path))}</b>`, tr("Nová složka", "New folder"), tr("Vytvořit", "Create"), async v => {
    const r = await api("/api/files/mkdir", { method: "POST", body: { path: P.path, name: v } });
    await fmReload(i); fmFocusName(i, r.name);
    if (FM.panes[fmOther()].path === P.path) fmReload(fmOther());
  });
}
function fmRename() {
  const i = FM.act, P = FM.panes[i], items = fmPicked();
  if (items.length !== 1 || items[0].ds) return;
  const x = items[0];
  fmAsk(`${ic("rename")} ${tr("Přejmenovat", "Rename")}`, tr("Nové jméno", "New name"), x.name, tr("Přejmenovat", "Rename"), async v => {
    if (v === x.name) return;
    const r = await api("/api/files/rename", { method: "POST", body: { path: P.path, name: x.name, new: v } });
    P.sel = new Set(); await fmReload(i); fmFocusName(i, r.name);
    if (FM.panes[fmOther()].path === P.path) fmReload(fmOther());
  });
}
function fmFocusName(i, name) {
  const P = FM.panes[i], k = fmRows(i).findIndex(x => x.name === name);
  if (k >= 0) { P.cur = k + (P.path ? 1 : 0); fmDrawPane(i); fmScroll(i); }
}

// ------------------------------------------------------------ úlohy na pozadí: průběh dole a plovoucí okénko na jiných stránkách
const FM_OP = { copy: ["Kopírování", "Copying", "copy"], move: ["Přesun", "Moving", "move"], delete: ["Mazání", "Deleting", "trash"] };
const fmRunning = j => j.state === "scanning" || j.state === "running";
function fmJobAdded(id) { FM.seen.delete(id); FM.mine = FM.mine || new Set(); FM.mine.add(id); fmJobsTick(true); fmJobsStart(); }
function fmJobsStart() {
  if (FM.poll) return;
  const tick = async () => {
    await fmJobsTick();
    const any = FM.jobs.some(fmRunning);
    if (!any && !(page === "files" && FS.mode === "fm")) { FM.poll = null; return; }     // nic neběží a správce není otevřený
    FM.poll = setTimeout(tick, any ? 800 : 4000);
  };
  FM.poll = setTimeout(tick, 50);
}
async function fmJobsTick() {
  let r;
  try { r = await api("/api/files/jobs"); } catch { return; }
  const before = new Map(FM.jobs.map(j => [j.id, j.state]));
  FM.jobs = r.jobs || [];
  let refresh = false;
  FM.mine = FM.mine || new Set();
  FM.jobs.forEach(j => {
    const wasRunning = before.get(j.id) && fmRunning({ state: before.get(j.id) });
    // konec úlohy – i rychlé (smazání, přesun v rámci složky), která doběhla dřív, než ji stránka poprvé uviděla běžet
    if (!fmRunning(j) && (wasRunning || FM.mine.has(j.id))) { refresh = true; fmJobToast(j); FM.mine.delete(j.id); }
  });
  if (page === "files" && FS.mode === "fm" && $("#fmRoot")) { fmJobsDraw(); if (refresh) fmReload(); }
  fmDock();
}
function fmJobToast(j) {
  const en = fmEn(), w = FM_OP[j.op] || FM_OP.copy;
  if (j.state === "done") toast(`${en ? w[1] : w[0]} ${tr("dokončeno", "finished")} · ${fmItems(j.count)}`);
  else if (j.state === "cancelled") toast(`${en ? w[1] : w[0]} ${tr("zrušeno", "cancelled")}`, true);
  else toast(`${en ? w[1] : w[0]}: ${j.error || tr("hotovo s chybami", "finished with errors")}`, true);
}
const fmEta = s => s < 60 ? `${Math.max(1, Math.round(s))} s` : s < 3600 ? `${Math.round(s / 60)} min` : `${Math.floor(s / 3600)} h ${Math.round(s % 3600 / 60)} min`;
function fmJobHtml(j, small) {
  const en = fmEn(), w = FM_OP[j.op] || FM_OP.copy, run = fmRunning(j);
  const pctB = j.total_bytes ? j.done_bytes / j.total_bytes : 0, pctF = j.total_files ? j.done_files / j.total_files : 0;
  const pct = j.state === "scanning" ? 0 : Math.min(100, Math.round(100 * (j.total_bytes > 1e6 && j.op !== "delete" ? pctB : pctF)));
  const shown = run ? pct : 100;
  const cls = j.state === "error" ? "bad" : j.state === "warn" || j.state === "cancelled" ? "warn" : j.state === "done" ? "ok" : "";
  const eta = run && j.speed > 0 && j.total_bytes > j.done_bytes && j.op !== "delete" ? fmEta((j.total_bytes - j.done_bytes) / j.speed) : "";
  const st = j.state === "scanning" ? tr("Počítám soubory…", "Counting files…") + ` ${j.total_files ? fmN(j.total_files, "soubor", "soubory", "souborů", "file", "files") + " · " + bytes(j.total_bytes) : ""}`
    : run ? [`${j.done_files.toLocaleString(en ? "en" : "cs")} / ${j.total_files.toLocaleString(en ? "en" : "cs")} ${tr("souborů", "files")}`, j.op !== "delete" ? `${bytes(j.done_bytes)} ${tr("z", "of")} ${bytes(j.total_bytes)}` : "", j.speed ? bytes(j.speed) + "/s" : "", eta ? tr("zbývá", "left") + " " + eta : ""].filter(Boolean).join(" · ")
    : j.state === "done" ? `${tr("Hotovo", "Done")} · ${fmN(j.done_files, "soubor", "soubory", "souborů", "file", "files")}${j.op !== "delete" ? " · " + bytes(j.done_bytes) : ""}${j.trash ? " · " + tr("v koši", "in recycle bin") : ""}${j.skipped ? " · " + tr("přeskočeno", "skipped") + " " + j.skipped : ""}${j.ended && j.started ? " · " + fmEta(Math.max(1, j.ended - j.started)) : ""}`
    : j.state === "cancelled" ? tr("Zrušeno – co už se zkopírovalo, zůstalo v cíli", "Cancelled – what was already copied stays in the target")
    : `${j.error ? esc(j.error) + " · " : ""}${fmN(j.nerr, "chyba", "chyby", "chyb", "error", "errors")}`;
  const title = `${en ? w[1] : w[0]} · ${fmItems(j.count)}`;
  const route = `<span data-noi18n>${esc(fmLabel(j.src))}</span>${j.op !== "delete" ? ` <span class="fm-j-a">→</span> <span data-noi18n>${esc(fmLabel(j.dst))}</span>` : ""}`;
  if (small) return `<div class="fm-dock-j ${cls}"><div class="fm-dock-t">${ic(w[2], "sm")} <b>${title}</b><span class="spacer"></span><b>${shown} %</b></div><div class="bar ${cls}"><span style="width:${shown}%"></span></div></div>`;
  return `<div class="fm-job ${cls} ${run ? "run" : ""}" data-j="${esc(j.id)}">
    <div class="fm-j-ic">${run ? ic(w[2]) : ic(j.state === "done" ? "check" : j.state === "cancelled" ? "x" : "warn")}</div>
    <div class="fm-j-body"><div class="fm-j-top"><b>${title}</b><span class="fm-j-route muted">${route}</span><span class="spacer"></span><b class="fm-j-pct">${shown} %</b></div>
      <div class="bar fm-j-bar ${cls} ${j.state === "scanning" ? "indet" : ""}"><span style="width:${j.state === "scanning" ? 100 : shown}%"></span></div>
      <div class="fm-j-st muted">${st}</div>
      ${run && j.cur ? `<div class="fm-j-cur muted" data-noi18n title="${esc(j.cur)}">${esc(j.cur)}</div>` : ""}
      ${j.errors && j.errors.length ? `<details class="fm-j-err"><summary>${tr("Co se nepovedlo", "What failed")} (${j.nerr})</summary><ul>${j.errors.slice(0, 50).map(e => `<li><span data-noi18n>${esc(e.path || "–")}</span> – ${esc(tr(e.msg))}</li>`).join("")}</ul></details>` : ""}</div>
    <div class="fm-j-act">${run ? `<button class="btn sm danger" data-cancel="${esc(j.id)}">${tr("Zastavit", "Stop")}</button>` : `<button class="btn sm fm-i" data-clear="${esc(j.id)}" title="${tr("Odebrat ze seznamu", "Remove from the list")}">${ic("x", "sm")}</button>`}</div></div>`;
}
function fmJobsDraw() {
  const el = $("#fmJobs");
  if (!el) return;
  if (!FM.jobs.length) { el.innerHTML = ""; return; }
  const done = FM.jobs.filter(j => !fmRunning(j)).length;
  const open = new Set($$("#fmJobs details[open]").map(d => d.closest("[data-j]")?.dataset.j));
  el.innerHTML = `<div class="card fm-jobs"><div class="card-head"><h2>${tr("Úlohy", "Tasks")}</h2>${done > 1 ? `<button class="btn sm" id="fmClearAll">${tr("Odebrat hotové", "Remove finished")}</button>` : ""}</div>
    ${FM.jobs.map(j => fmJobHtml(j)).join("")}</div>`;
  open.forEach(id => { const d = $(`#fmJobs [data-j="${CSS.escape(id || "")}"] details`); if (d) d.open = true; });
  $$("[data-cancel]", el).forEach(b => b.onclick = () => confirmBox(tr("Zastavit úlohu?", "Stop the task?"),
    tr("Co už se stihlo zkopírovat nebo přesunout, zůstane v cíli. Rozpracovaný soubor se nedokončí a smaže.", "What has already been copied or moved stays in the target. The file in progress is not finished and is removed."),
    tr("Zastavit", "Stop"), async () => { await api("/api/files/jobs/cancel", { method: "POST", body: { id: b.dataset.cancel } }); fmJobsTick(); }));
  $$("[data-clear]", el).forEach(b => b.onclick = async () => { await api("/api/files/jobs/clear", { method: "POST", body: { id: b.dataset.clear } }).catch(() => { }); fmJobsTick(); });
  const ca = $("#fmClearAll"); if (ca) ca.onclick = async () => { await api("/api/files/jobs/clear", { method: "POST", body: {} }).catch(() => { }); fmJobsTick(); };
}
// ------------------------------------------------------------ nápověda
function fmHelp() {
  const en = fmEn(), li = a => a.map(x => `<li>${x}</li>`).join("");
  const k = (key, cs, e) => `<div class="fm-k"><kbd>${key}</kbd><span>${en ? e : cs}</span></div>`;
  const can = en ? [
    "<b>Copy</b> and <b>move</b> files and folders between folders and between pools – right on the NAS, without going over the network. The computer does not have to stay on.",
    "<b>Rename</b>, create a <b>new folder</b> and <b>delete</b> – when the share has the <b>recycle bin</b> on, deleted items go there (bring them back on the Recycle bin page). <b>Without a recycle bin deleting is permanent</b> – the dialog warns you and the pane footer says “no recycle bin”.",
    "Tasks run in the <b>background</b> with progress, speed and the time left; you can stop them. On other pages the progress is in the box at the bottom right.",
    "Same name in the target: <b>Skip</b>, <b>Keep both</b> (“… (kopie)”) or <b>Overwrite</b> – an unfinished file never replaces the old one.",
    "<b>Fast:</b> a copy within one pool uses ZFS block cloning (no extra space), a move within one NAS folder is instant.",
  ] : [
    "<b>Kopírovat</b> a <b>přesouvat</b> soubory a složky mezi složkami i mezi pooly – přímo na NASu, bez cesty přes síť. Počítač nemusí zůstat zapnutý.",
    "<b>Přejmenovat</b>, založit <b>novou složku</b> a <b>smazat</b> – když má sdílená složka zapnutý <b>koš</b>, smazané jde do něj (vrátíš ho na stránce Koš). <b>Bez koše je smazání trvalé</b> – dialog na to upozorní a v patičce panelu je „bez koše“.",
    "Úlohy běží <b>na pozadí</b> s průběhem, rychlostí a odhadem, kolik zbývá; jdou zastavit. Na jiných stránkách je průběh v okénku vpravo dole.",
    "Stejné jméno v cíli: <b>Přeskočit</b>, <b>Ponechat oba</b> („… (kopie)“) nebo <b>Přepsat</b> – rozpracovaný soubor nikdy nepřepíše ten starý.",
    "<b>Rychle:</b> kopie v rámci jednoho poolu využívá klonování bloků ZFS (bez místa navíc), přesun v rámci jedné složky NASu je okamžitý.",
  ];
  const safe = en ? [
    "Tasks run as the <b>share user</b>, not as the system administrator – they may do only what a share may.",
    "<b>Separate NAS folders (datasets)</b> are not moved, renamed or deleted here – that is on the Folders page.",
    "<b>Snapshots, the recycle bin and backups</b> are untouched; backup targets and locked encrypted folders are read-only.",
    "<b>Share settings (SMB/NFS) and folder permissions</b> do not change; new files get the same permissions as when copied over the network.",
    "The <b>ransomware guard</b> keeps watching – it ignores only the items the task works with.",
    "A folder <b>without a recycle bin</b> is marked “no recycle bin” – deleting there is permanent (only a snapshot brings it back).",
  ] : [
    "Úlohy běží jako <b>uživatel sdílení</b>, ne jako správce systému – smějí jen to, co sdílení.",
    "<b>Samostatné složky NASu (datasety)</b> se tu nepřesouvají, nepřejmenovávají ani nemažou – to je na stránce Složky.",
    "<b>Snapshoty, koš a zálohy</b> zůstávají nedotčené; cíle záloh a zamčené šifrované složky jsou jen pro čtení.",
    "<b>Nastavení sdílení (SMB/NFS) a práva složek</b> se nemění; nové soubory dostanou stejná práva jako při kopírování přes síť.",
    "<b>Hlídač ransomwaru</b> hlídá dál – nepočítá jen položky, se kterými úloha pracuje.",
    "Složka <b>bez koše</b> má v patičce „bez koše“ – smazání je tam trvalé (vrátí ho jen snapshot).",
  ];
  const box = modal(`<div class="card-head"><h2>${ic("help")} ${tr("Správce souborů – nápověda", "File manager – help")}</h2></div>
    <p class="muted">${tr("Dva panely jako Total Commander: v aktivním (modrém) panelu vybereš soubory, druhý panel je cíl. Šipka mezi panely ukazuje směr.", "Two panes like Total Commander: select files in the active (blue) pane, the other pane is the target. The arrow between the panes shows the direction.")}</p>
    <div class="fm-help-grid">
      <section class="fm-hs ok"><h3>${ic("check", "sm")} ${tr("Co umí", "What it can do")}</h3><ul>${li(can)}</ul></section>
      <section class="fm-hs safe"><h3>${ic("shield", "sm")} ${tr("Co nedělá – aby se nic nerozbilo", "What it does not do – so nothing breaks")}</h3><ul>${li(safe)}</ul></section>
    </div>
    <section class="fm-hs keys"><h3>${ic("keys", "sm")} ${tr("Ovládání", "Controls")}</h3><div class="fm-kgrid">
      ${k("F5", "kopírovat do druhého panelu", "copy to the other pane")}${k("F6", "přesunout do druhého panelu", "move to the other pane")}
      ${k("F7", "nová složka", "new folder")}${k("F2", "přejmenovat", "rename")}
      ${k("F8 / Delete", "smazat (do koše, je-li zapnutý)", "delete (to the recycle bin if on)")}${k("Tab", "přepnout panel", "switch pane")}
      ${k("↑ ↓ PgUp PgDn", "pohyb kurzoru", "move the cursor")}${k(en ? "Space / Insert" : "Mezerník / Insert", "vybrat / zrušit výběr", "select / unselect")}
      ${k("Enter", "otevřít složku / náhled souboru", "open a folder / preview a file")}${k("Backspace", "o úroveň výš", "one level up")}
      ${k("Ctrl+A", "vybrat vše", "select all")}${k(en ? "Ctrl / Shift + click" : "Ctrl / Shift + klik", "přidat do výběru / vybrat rozsah", "add to selection / select a range")}
      ${k(en ? "Drag & drop" : "Přetažení", "do druhého panelu = kopie, se Shiftem přesun", "to the other pane = copy, with Shift move")}${k(en ? "Double-click" : "Dvojklik", "otevřít", "open")}
    </div></section>
    <div class="modal-actions"><button class="btn primary" data-x>${tr("Rozumím", "Got it")}</button></div>`, true);
  box.querySelector("[data-x]").onclick = closeModal;
}
// plovoucí okénko vpravo dole na ostatních stránkách – úloha běží dál i po odchodu ze Správce souborů
function fmDock() {
  let d = $("#fmDock");
  const run = FM.jobs.filter(fmRunning);
  if (!run.length || (page === "files" && FS.mode === "fm")) { if (d) d.remove(); return; }
  if (!d) { d = document.createElement("div"); d.id = "fmDock"; d.className = "fm-dock"; document.body.append(d);
    d.onclick = () => { FS.mode = "fm"; fsSave(); location.hash = "#files"; }; }
  d.innerHTML = run.slice(0, 3).map(j => fmJobHtml(j, true)).join("");
}
// po načtení stránky (běží-li úloha v jiné kartě / po obnovení) se úlohy začnou sledovat ze showApp() – jen přihlášený;
// dřív to spouštěl časovač i na průvodci prvního nastavení → 401 → místo založení účtu se ukázalo přihlášení
// klávesy F2, F5–F8 platí v celém Správci souborů (i když není kurzor v seznamu) – F5 tu nekopíruje stránku znovu
document.addEventListener("keydown", e => {
  if (page !== "files" || FS.mode !== "fm" || !$("#fmRoot") || !$("#modal").classList.contains("hidden")) return;
  if (e.target.closest && e.target.closest("input, textarea, select, .fm-list")) return;
  const map = { F5: () => fmTransfer("copy"), F6: () => fmTransfer("move"), F7: fmMkdir, F2: fmRename, F8: fmDelete };
  if (map[e.key]) { e.preventDefault(); map[e.key](); }
});
