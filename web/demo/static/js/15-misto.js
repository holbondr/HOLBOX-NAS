// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Ondrej Holba
// Analyzátor místa: okno „Prozkoumat“ – mapa složek (treemap), největší / staré velké soubory, duplicity, podle typu,
// otevření ve Správci souborů a smazání (do koše) s odhadem, kdy se místo opravdu uvolní. Data: space.py přes /api/space/view.

const SPX = { deleted: new Set() };
const SP_TYPES = {
  video: ["Video", "Video", "#3b82f6"], foto: ["Fotky a obrázky", "Photos and images", "#22c55e"], hudba: ["Hudba", "Music", "#eab308"],
  dokumenty: ["Dokumenty", "Documents", "#06b6d4"], archivy: ["Archivy", "Archives", "#f97316"], disky: ["Obrazy disků (ISO…)", "Disk images (ISO…)", "#ec4899"],
  zalohy: ["Zálohy programů", "Program backups", "#14b8a6"], programy: ["Instalačky", "Installers", "#84cc16"], ostatni: ["Ostatní", "Other", "#94a3b8"],
};

// squarified treemap: položky {v} → obdélníky v (x, y, w, h)
function tmLayout(items, x, y, w, h) {
  const out = [], total = items.reduce((a, i) => a + i.v, 0);
  if (!total || w <= 0 || h <= 0) return out;
  const k = w * h / total;
  let rest = items.map(i => ({ ...i, a: i.v * k }));
  while (rest.length) {
    const side = Math.min(w, h);
    const worst = r => { const s = r.reduce((a, b) => a + b.a, 0), mx = Math.max(...r.map(b => b.a)), mn = Math.min(...r.map(b => b.a));
      return Math.max(side * side * mx / (s * s), (s * s) / (side * side * mn)); };
    let row = [rest[0]], i = 1;
    while (i < rest.length && worst(row.concat(rest[i])) <= worst(row)) row.push(rest[i++]);
    const s = row.reduce((a, b) => a + b.a, 0);
    if (w >= h) { const cw = s / h; let cy = y; row.forEach(b => { const bh = b.a / cw; out.push({ ...b, x, y: cy, w: cw, h: bh }); cy += bh; }); x += cw; w -= cw; }
    else { const ch = s / w; let cx = x; row.forEach(b => { const bw = b.a / ch; out.push({ ...b, x: cx, y, w: bw, h: ch }); cx += bw; }); y += ch; h -= ch; }
    rest = rest.slice(i);
  }
  return out;
}

// kdy se místo po smazání opravdu uvolní (koš + snapshoty)
function spFreeNote(f) {
  if (!f) return "";
  const days = (f.trash ? f.trash_days : 0) + (f.snap_days || 0);
  const parts = [];
  if (f.trash) parts.push(tr(`smazané leží v <b>koši ${f.trash_days} dní</b> (nebo do vysypání)`, `deleted files stay in the <b>recycle bin for ${f.trash_days} days</b> (or until it is emptied)`));
  if (f.snap_days) parts.push(tr(`<b>snapshoty</b> je drží ještě až <b>${f.snap_days} ${f.snap_days === 1 ? "den" : f.snap_days <= 4 ? "dny" : "dní"}</b>`, `<b>snapshots</b> keep them for up to <b>${f.snap_days} more day${f.snap_days === 1 ? "" : "s"}</b>`));
  const est = days ? tr(` Uvolní se <b>nejpozději za ${days} ${days === 1 ? "den" : days <= 4 ? "dny" : "dní"}</b>.`, ` It is freed <b>within ${days} day${days === 1 ? "" : "s"} at the latest</b>.`) : tr(" Uvolní se hned.", " It is freed right away.");
  const man = f.manual ? tr(` Navíc ${czN(f.manual, "ruční snapshot", "ruční snapshoty", "ručních snapshotů")} (nebo snapshot zálohy) drží data, dokud ho nesmažeš na stránce <a href="#snapshots">Snapshoty</a>.`,
    ` Also ${f.manual} manual snapshot${f.manual === 1 ? "" : "s"} (or backup snapshot${f.manual === 1 ? "" : "s"}) keep the data until you delete ${f.manual === 1 ? "it" : "them"} on the <a href="#snapshots">Snapshots</a> page.`) : "";
  return `<div class="notice info sp-free">${ic("info", "sm")} ${tr("Místo se po smazání neuvolní hned:", "Space is not freed right after deleting:")} ${parts.join(tr(" a ", " and ")) || tr("tahle složka nemá koš ani automatické snapshoty", "this folder has no recycle bin or automatic snapshots")}.${est}${man}</div>`;
}

function spOpenFm(full) {
  const i = full.lastIndexOf("/"), dir = full.slice(0, i), name = full.slice(i + 1);
  FS.mode = "fm"; fsSave();
  const P = FM.panes[0];
  FM.act = 0; P.path = dir; P.filter = ""; P.loaded = null; FM.focusName = name; fmSave();
  clearTimeout(spaceTimer); closeModal();
  if (page === "files") render(); else location.hash = "#files";
}

async function spDelete(full, size, back) {
  const i = full.lastIndexOf("/"), dir = full.slice(0, i), name = full.slice(i + 1);
  let trash = false;
  try { trash = !!(await api("/api/files?path=" + encodeURIComponent(dir))).trash; } catch (e) { return toast(e.message, true); }
  const box = modal(`<h2>${ic("trash")} ${tr("Smazat soubor", "Delete file")}</h2>
    <p data-noi18n><b>${esc(name)}</b> · ${bytes(size)}<br><span class="muted">${esc(dir)}</span></p>
    ${trash ? `<div class="notice info">${ic("trash", "sm")} ${tr("Půjde do <b>koše</b> – na stránce Koš ho vrátíš, dokud se koš nevysype.", "It goes to the <b>recycle bin</b> – you can bring it back on the Recycle bin page until it is emptied.")}</div>`
      : `<div class="notice warn">${ic("warn", "sm")} ${tr("Tato složka <b>nemá koš</b> – smazání je trvalé. Vrátit ho půjde jen ze snapshotu, pokud nějaký je.", "This folder <b>has no recycle bin</b> – deleting is permanent. It can only be brought back from a snapshot, if there is one.")}</div>`}
    ${spFreeNote(SPX.free)}
    <div class="err" id="spdErr"></div>
    <div class="modal-actions"><button class="btn" data-x>${tr("Zpět", "Back")}</button><button class="btn danger solid" id="spdGo">${trash ? tr("Přesunout do koše", "Move to recycle bin") : tr("Smazat natrvalo", "Delete permanently")}</button></div>`, true);
  box.querySelector("[data-x]").onclick = back;
  $("#spdGo").onclick = async () => {
    $("#spdGo").disabled = true;
    try {
      const r = await api("/api/files/op", { method: "POST", body: { op: "delete", src: dir, items: [name], permanent: !trash } });
      fmJobAdded(r.id);
      SPX.deleted.add(full);
      toast(trash ? tr("Přesouvám do koše…", "Moving to the recycle bin…") : tr("Mažu…", "Deleting…"));
      back();
    } catch (e) { $("#spdErr").textContent = e.message; $("#spdGo").disabled = false; }
  };
}

// koš sdílené složky (.recycle v kořeni) – srozumitelný název místo technického
function spBin(name, path) { return !path && name === ".recycle" ? tr("Koš (smazané soubory)", "Recycle bin (deleted files)") : ""; }
let spaceTimer = null;
async function spaceExplore(ds, label, path = "", tab) {
  clearTimeout(spaceTimer);
  if (SPX.ds !== ds) { SPX.ds = ds; SPX.tab = "map"; SPX.deleted = new Set(); }
  if (tab) SPX.tab = tab;
  const T = SPX.tab;
  const title = `<h2 data-noi18n>${tr("Co zabírá místo", "What takes up space")} – ${esc(label || ds)}</h2>`;
  const box = $("#modal").classList.contains("hidden") || !$("#modalBox .sp-tabs") ? modal(`${title}<div class="empty">${tr("Načítám…", "Loading…")}</div>`, true) : $("#modalBox");
  const mid = box.dataset.mid;
  let r;
  try { r = await api(`/api/space/view?ds=${encodeURIComponent(ds)}&path=${encodeURIComponent(T === "map" ? path : "")}`); }
  catch (e) { if (box.dataset.mid === mid) { box.innerHTML = `${title}<div class="err">${esc(e.message)}</div><div class="modal-actions"><button class="btn" data-x>${tr("Zavřít", "Close")}</button></div>`; box.querySelector("[data-x]").onclick = closeModal; } return; }
  if (box.dataset.mid !== mid) return;
  if (!path || T !== "map") { SPX.free = r.free; SPX.fm = r.fm; }
  const nf = n => (n || 0).toLocaleString(LANG === "en" ? "en-US" : "cs-CZ");
  const nfiles = k => tr(czN(k, "soubor", "soubory", "souborů").replace(/^\d+/, nf(k)), `${nf(k)} ${k === 1 ? "file" : "files"}`);
  const fdate = t => t ? new Date(t * 1000).toLocaleDateString(LANG === "en" ? "en-GB" : "cs-CZ") : "";
  const fmtT = t => new Date(t * 1000).toLocaleString(LANG === "en" ? "en-GB" : "cs-CZ", { day: "numeric", month: "numeric", hour: "2-digit", minute: "2-digit" });
  const short = p => p.length <= 80 ? p : (q => q.length > 3 ? q[0] + "/…/" + q.slice(-2).join("/") : "…" + p.slice(-72))(p.split("/"));
  const running = r.state === "running", n = r.node;
  const prog = running ? `<div class="notice info scanprog" data-noi18n><b>${r.phase === "dup" ? tr("Hledám duplicity…", "Looking for duplicates…") : tr("Prohledávám složku…", "Scanning the folder…")}</b>
      ${r.phase === "dup" ? `${tr("ověřeno", "checked")} ${bytes(r.dup_done)} ${tr("z", "of")} ${bytes(r.dup_todo)} ${tr("(čtou se jen soubory se stejnou velikostí)", "(only files of the same size are read)")}` : `${tr("zatím", "so far")} ${nfiles(r.files)}, ${bytes(r.bytes)}`}
      <div class="muted" style="font-size:12.5px">${tr("Běží na pozadí s nízkou prioritou – okno můžeš zavřít.", "Runs in the background at low priority – you can close this window.")}${n ? " " + tr("Zatím vidíš předchozí výsledek.", "You are seeing the previous result meanwhile.") : ""}</div></div>`
    : r.state === "error" ? `<div class="notice bad">${esc(r.error || "")}</div>` : "";
  const actions = `<div class="err" id="spErr"></div><div class="modal-actions"><button class="btn" data-x>${tr("Zavřít", "Close")}</button>${running ? "" : `<button class="btn ${n ? "" : "primary"}" id="spScan">${n ? tr("Prohledat znovu", "Scan again") : tr("Prohledat složku", "Scan the folder")}</button>`}</div>`;
  if (!n) {
    box.innerHTML = `${title}${prog}${running ? "" : `<p data-noi18n>${tr("Holbox projde všechny soubory ve složce a ukáže, co zabírá nejvíc místa: mapu složek, největší a staré velké soubory, duplicity a rozdělení podle typu. U velké složky to může trvat i desítky minut, NAS mezitím normálně funguje.",
      "Holbox goes through all files in the folder and shows what takes up the most space: a folder map, the largest and old large files, duplicates and a breakdown by type. For a large folder this can take tens of minutes; the NAS works normally meanwhile.")}</p>`}${actions}`;
  } else {
    const fm = SPX.fm, full = rel => fm ? fm + "/" + rel : "";
    const fbtn = (rel, size) => {
      const f = full(rel);
      if (SPX.deleted.has(f)) return `<span class="badge">${tr("smazáno", "deleted")}</span>`;
      return f ? `<button class="btn sm ghost" data-open="${esc(f)}" title="${tr("Otevřít ve Správci souborů", "Open in the file manager")}">${ic("folder", "sm")}</button><button class="btn sm ghost danger" data-del="${esc(f)}" data-size="${size}" title="${tr("Smazat", "Delete")}">${ic("trash", "sm")}</button>` : "";
    };
    const frow = (rel, b, meta, long) => `<tr class="${SPX.deleted.has(full(rel)) ? "sp-gone" : ""}"><td class="sp-file ${long ? "sp-long" : ""}" data-noi18n title="${esc(rel)}">${ic("file", "sm")}${esc(long ? rel : short(rel))}${meta ? `<div class="muted sp-meta">${meta}</div>` : ""}</td><td class="num">${bytes(b)}</td><td class="sp-act">${fbtn(rel, b)}</td></tr>`;
    const tabs = [["map", tr("Mapa složek", "Folder map")], ["big", tr("Největší soubory", "Largest files")], ["old", tr("Staré velké", "Old large")], ["dup", tr("Duplicity", "Duplicates")], ["type", tr("Podle typu", "By type")]];
    let body = "";
    const needRescan = `<p class="muted">${tr("Tenhle seznam přibyl v novější verzi – klikni na <b>Prohledat znovu</b>.", "This list was added in a newer version – click <b>Scan again</b>.")}</p>`;
    if (T === "map") {
      const parts = path ? path.split("/") : [];
      const crumbs = [`<a href="#" data-sp="">${esc(label || ds)}</a>`].concat(parts.map((x, i) => `<a href="#" data-sp="${esc(parts.slice(0, i + 1).join("/"))}">${esc((!i && spBin(x, "")) || x)}</a>`)).join(" / ");
      const max = Math.max(1, ...n.kids.map(k => k.s || 0), n.own, n.small);
      const row = (icon, name, size, sub) => `<tr><td>${icon}<span class="sp-name">${name}</span>${sub ? ` <span class="muted">${sub}</span>` : ""}${size != null ? `<div class="sp-bar"><span style="width:${(size / max * 100).toFixed(1)}%"></span></div>` : ""}</td><td class="num">${size != null ? bytes(size) : ""}</td></tr>`;
      const SHOW = 100, rest = n.kids.filter(k => k.ds === undefined).slice(SHOW), restS = rest.reduce((a, k) => a + k.s, 0);
      const rows = n.kids.filter(k => !rest.includes(k)).map(k => k.ds !== undefined
          ? row(ic("layers", "sm"), esc(k.n), null, k.ds ? `<a href="#" data-spds="${esc(k.ds)}">${tr("samostatná složka – prozkoumat", "separate folder – explore")}</a>` : tr("samostatná složka", "separate folder"))
          : row(ic(spBin(k.n, path) ? "trash" : "folder", "sm"), `<a href="#" data-sp="${esc((path ? path + "/" : "") + k.n)}">${esc(spBin(k.n, path) || k.n)}</a>`, k.s, nfiles(k.f)))
        .concat(n.own > 0 ? [row(ic("file", "sm"), tr("soubory přímo v této složce", "files directly in this folder"), n.own, "")] : [])
        .concat(rest.length ? [row(ic("folder", "sm"), tr(`a ${czN(rest.length, "další složka", "další složky", "dalších složek").replace(/^\d+/, nf(rest.length))}`, `and ${nf(rest.length)} more ${rest.length === 1 ? "folder" : "folders"}`), restS, "")] : [])
        .concat(n.small > 0 ? [row(ic("folder", "sm"), tr("ostatní malé složky", "other small folders"), n.small, "")] : []).join("");
      body = `<div class="sp-crumbs" data-noi18n>${crumbs} <span class="muted">· ${bytes(n.s)}</span></div>
        <div class="sp-tm" id="spTm"></div><p class="muted sp-tmh">${tr("Velikost obdélníku = místo na disku. Klikni na složku a jdeš dovnitř.", "Rectangle size = space on disk. Click a folder to go inside.")}</p>
        <div class="table-wrap block"><table class="sp-table"><tbody data-noi18n>${rows || `<tr><td class="muted">${tr("prázdná složka", "empty folder")}</td><td></td></tr>`}</tbody></table></div>
        ${n.top.length ? `<h3>${tr("Největší soubory přímo v této složce", "Largest files directly in this folder")}</h3><div class="table-wrap"><table><tbody>${n.top.map(([nm, b]) => frow((path ? path + "/" : "") + nm, b)).join("")}</tbody></table></div>` : ""}`;
    } else if (T === "big") {
      const owners = new Set((r.top || []).map(x => x[4]).filter(Boolean));
      body = `<p class="muted">${tr("60 největších souborů v celé složce.", "The 60 largest files in the whole folder.")}</p>
        <div class="table-wrap"><table><tbody>${(r.top || []).map(([p, b, mt, , ow]) => frow(p, b, [mt ? tr("změněno ", "modified ") + fdate(mt) : "", owners.size > 1 && ow ? tr("vlastník ", "owner ") + esc(ow) : "", (SP_TYPES[spType(p)] || [])[LANG === "en" ? 1 : 0] || ""].filter(Boolean).join(" · "))).join("")}</tbody></table></div>${spFreeNote(SPX.free)}`;
    } else if (T === "old") {
      body = !r.old ? needRescan : `<p class="muted">${r.atime ? tr("Soubory od 1 GB, které přes 2 roky nikdo nezměnil ani neotevřel – často staré zálohy, obrazy disků a instalačky.", "Files of 1 GB or more that nobody changed or opened for over 2 years – often old backups, disk images and installers.")
          : tr("Soubory od 1 GB, které se přes 2 roky nezměnily – často staré zálohy, obrazy disků a instalačky.", "Files of 1 GB or more that have not changed for over 2 years – often old backups, disk images and installers.")}
          ${r.old.length ? `<b>${tr("Celkem", "Total")} ${bytes(r.old.reduce((a, x) => a + x[1], 0))}</b>` : ""}</p>
        ${r.old.length ? `<div class="table-wrap"><table><tbody>${r.old.map(([p, b, mt, used]) => frow(p, b, (r.atime ? tr("naposledy použito ", "last used ") + fdate(used) : tr("změněno ", "modified ") + fdate(mt)))).join("")}</tbody></table></div>${spFreeNote(SPX.free)}` : emptyArt("history", `<p>${tr("Žádné staré velké soubory.", "No old large files.")}</p>`)}`;
    } else if (T === "dup") {
      const d = r.dups;
      body = !d ? needRescan : !d.count ? emptyArt("copy", `<p><b>${tr("Žádné duplicity", "No duplicates")}</b></p><p class="muted">${tr("Holbox porovnal soubory od 1 MB – žádné dva nejsou stejné.", "Holbox compared files of 1 MB or more – no two are the same.")}</p>`)
        : `<p>${tr(`Nalezeno <b>${czN(d.count, "skupina", "skupiny", "skupin").replace(/^\d+/, nf(d.count))}</b> stejných souborů – zbytečně zabírají <b>${bytes(d.waste)}</b>.`, `Found <b>${nf(d.count)} group${d.count === 1 ? "" : "s"}</b> of identical files – wasting <b>${bytes(d.waste)}</b>.`)}
            <span class="muted">${tr("Stejné = úplně stejný obsah (ověřeno kontrolním součtem), na jménu nezáleží. Smaž ty kopie, které nepotřebuješ – jednu si nech.", "Identical = exactly the same content (verified by checksum), the name doesn't matter. Delete the copies you don't need – keep one.")}</span></p>
          ${d.groups.map((g, gi) => `<details class="sp-dup" ${gi < 3 ? "open" : ""}><summary data-noi18n><b>${esc(g.paths[0].split("/").pop())}</b> ${g.n}× · ${bytes(g.size)} <span class="muted">(${bytes(g.waste)} ${tr("zbytečně", "wasted")})</span></summary>
            <div class="table-wrap"><table><tbody>${g.paths.map(p => frow(p, g.size, "", true)).join("")}${g.n > g.paths.length ? `<tr><td class="muted" colspan="3">${tr(`a ${g.n - g.paths.length} dalších`, `and ${g.n - g.paths.length} more`)}</td></tr>` : ""}</tbody></table></div></details>`).join("")}
          ${d.count > d.groups.length ? `<p class="muted">${tr(`Zobrazeno ${d.groups.length} skupin s největší úsporou.`, `Showing the ${d.groups.length} groups with the largest savings.`)}</p>` : ""}${spFreeNote(SPX.free)}`;
    } else if (T === "type") {
      const t = r.types && Object.fromEntries(Object.entries(r.types).sort((a, b) => b[1][0] - a[1][0]));   // JSON z webu má klíče podle abecedy
      if (!t) body = needRescan;
      else {
        const tot = Math.max(1, Object.values(t).reduce((a, x) => a + x[0], 0));
        body = `<div class="stack sp-tstack">${Object.entries(t).map(([k, [b]]) => `<span title="${esc((SP_TYPES[k] || [k, k])[LANG === "en" ? 1 : 0])}: ${bytes(b)}" style="width:${b / tot * 100}%;background:${(SP_TYPES[k] || [0, 0, "#94a3b8"])[2]}"></span>`).join("")}</div>
          <table class="space-table" style="margin-top:12px"><tbody>${Object.entries(t).map(([k, [b, c]]) => `<tr><td><span class="sw" style="background:${(SP_TYPES[k] || [0, 0, "#94a3b8"])[2]}"></span>${(SP_TYPES[k] || [k, k])[LANG === "en" ? 1 : 0]} <span class="muted">· ${nfiles(c)}</span></td><td class="num">${bytes(b)}</td><td class="num">${(b / tot * 100).toFixed(1).replace(".", LANG === "en" ? "." : ",")} %</td></tr>`).join("")}</tbody></table>
          <p class="muted">${tr("Typ se pozná podle přípony souboru.", "The type is recognized by the file extension.")}</p>`;
      }
    }
    box.innerHTML = `${title}${prog}
      <p class="muted" data-noi18n>${tr(`Prohledáno ${fmtT(r.time)}`, `Scanned ${fmtT(r.time)}`)} · ${nfiles(r.all_files)} · ${bytes(r.total)}${fm ? "" : " · " + tr("složka není ve Správci souborů – soubory jde jen prohlížet", "the folder is not in the file manager – files can only be viewed")}</p>
      <div class="row seg sp-tabs">${tabs.map(([k, l]) => `<button class="btn sm ${k === T ? "primary" : ""}" data-tab="${k}">${l}${k === "dup" && r.dups && r.dups.count ? ` <span class="badge warn" data-noi18n>${bytes(r.dups.waste)}</span>` : ""}</button>`).join("")}</div>
      <div class="sp-body">${body}</div>${actions}`;
    if (T === "map") {
      const el = $("#spTm"), W = el.clientWidth, H = Math.max(180, Math.min(320, W * 0.42));
      el.style.height = H + "px";
      const items = n.kids.filter(k => k.s > 0).slice(0, 40).map((k, i) => ({ v: k.s, name: k.n, label: spBin(k.n, path), dir: true, c: PALETTE[i % PALETTE.length] }));
      const others = n.kids.filter(k => k.s > 0).slice(40).reduce((a, k) => a + k.s, 0) + n.small;
      if (n.own > 0) items.push({ v: n.own, name: tr("soubory v této složce", "files in this folder"), c: "#64748b" });
      if (others > 0) items.push({ v: others, name: tr("ostatní", "other"), c: "#475569" });
      items.sort((a, b) => b.v - a.v);
      el.innerHTML = tmLayout(items, 0, 0, W, H).map(b => `<div class="sp-tmc ${b.dir ? "dir" : ""}" style="left:${b.x}px;top:${b.y}px;width:${b.w}px;height:${b.h}px;background:${b.c}"
          ${b.dir ? `data-sp="${esc((path ? path + "/" : "") + b.name)}"` : ""} title="${esc(b.label || b.name)} – ${bytes(b.v)}">${b.w > 56 && b.h > 30 ? `<b data-noi18n>${esc(b.label || b.name)}</b><small>${bytes(b.v)}</small>` : ""}</div>`).join("") || `<div class="empty">${tr("prázdná složka", "empty folder")}</div>`;
    }
  }
  box.querySelector("[data-x]").onclick = () => { clearTimeout(spaceTimer); closeModal(); };
  const back = () => spaceExplore(ds, label, path);
  $$("[data-tab]", box).forEach(b => b.onclick = () => spaceExplore(ds, label, path, b.dataset.tab));
  $$("[data-sp]", box).forEach(a => a.onclick = e => { e.preventDefault(); spaceExplore(ds, label, a.dataset.sp, "map"); });
  $$("[data-spds]", box).forEach(a => a.onclick = e => { e.preventDefault(); spaceExplore(a.dataset.spds, a.dataset.spds.split("/").slice(1).join("/"), "", "map"); });
  $$("[data-open]", box).forEach(b => b.onclick = () => spOpenFm(b.dataset.open));
  $$("[data-del]", box).forEach(b => b.onclick = () => { clearTimeout(spaceTimer); spDelete(b.dataset.del, +b.dataset.size, back); });
  if ($("#spScan")) $("#spScan").onclick = async () => {
    try { await api("/api/space/scan", { method: "POST", body: { ds } }); SPX.deleted = new Set(); spaceExplore(ds, label, path); }
    catch (e) { $("#spErr").textContent = e.message; }
  };
  if (running) spaceTimer = setTimeout(() => { if (box.dataset.mid === mid && !$("#modal").classList.contains("hidden")) spaceExplore(ds, label, path); }, 2500);
}

function spType(p) {
  const e = (p.split("/").pop().replace(/\.[vd]\d{7,}$/i, "").match(/\.([^.]+)$/) || [])[1];
  if (!e) return "ostatni";
  const x = e.toLowerCase();
  for (const [k, v] of Object.entries({ video: "mp4 m4v mkv avi mov wmv mpg mpeg ts mts m2ts webm flv 3gp vob", foto: "jpg jpeg png heic heif gif bmp tif tiff webp raw cr2 cr3 nef arw dng orf rw2 raf psd svg",
    hudba: "mp3 flac wav m4a aac ogg opus wma aiff alac", dokumenty: "pdf doc docx xls xlsx ppt pptx odt ods odp txt rtf csv md epub mobi pages numbers key", archivy: "zip rar 7z tar gz tgz bz2 xz zst",
    disky: "iso img vmdk vdi vhd vhdx qcow2 dmg wim", zalohy: "bak tib vbk vib vbm pst ost mrimg spf", programy: "exe msi apk deb rpm pkg appimage" })) if (v.split(" ").includes(x)) return k;
  return "ostatni";
}
