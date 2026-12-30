// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Ondrej Holba
"use strict";
// MiniNAS – frontend (bez knihoven). API viz mininas.py.

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
// cesta do adresy: název v jiném kódování (server posílá bajt jako \udc80–\udcff) by encodeURIComponent shodil i s celým výpisem
const uenc = s => String(s ?? "").replace(/[\ud800-\udbff][\udc00-\udfff]|[\ud800-\udfff]|[^\ud800-\udfff]+/g, c =>
  c.length > 1 || c < "\ud800" || c > "\udfff" ? encodeURIComponent(c) : c >= "\udc80" && c <= "\udcff" ? "%" + (c.charCodeAt(0) - 0xdc00).toString(16).toUpperCase() : "%EF%BF%BD");
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const main = () => $("#main");
// Ikony (vlastní, čárové 24×24 ve stylu ikon horní lišty) – menu a odznaky; <i data-ic="…"> se nahradí při startu
const ICONS = {
  domain: '<path d="M4 21V6l8-3 8 3v15"/><path d="M10 21v-4h4v4"/><path d="M8.5 8.5h1M14.5 8.5h1M8.5 12.5h1M14.5 12.5h1"/><path d="M2.5 21h19"/>',
  overview: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  storage: '<ellipse cx="12" cy="5.5" rx="8" ry="2.8"/><path d="M4 5.5v13c0 1.5 3.6 2.8 8 2.8s8-1.3 8-2.8v-13"/><path d="M4 12c0 1.5 3.6 2.8 8 2.8s8-1.3 8-2.8"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  cloud: '<path d="M7 18.5h10.5a4 4 0 0 0 .6-7.95A6 6 0 0 0 6.6 9.6 4.5 4.5 0 0 0 7 18.5z"/>',
  folder: '<path d="M3 7.5A2.5 2.5 0 0 1 5.5 5H9l2 2h7.5A2.5 2.5 0 0 1 21 9.5v8a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z"/>',
  pie: '<path d="M12 3.5a8.5 8.5 0 1 0 8.5 8.5H12z"/><path d="M15.5 3.2a8.6 8.6 0 0 1 5.3 5.3h-5.3z"/>',
  share: '<circle cx="18" cy="5.5" r="2.5"/><circle cx="6" cy="12" r="2.5"/><circle cx="18" cy="18.5" r="2.5"/><path d="M8.2 10.8l7.6-4.1M8.2 13.2l7.6 4.1"/>',
  drive: '<rect x="3" y="6" width="18" height="12" rx="2.5"/><path d="M3 13h18M7 15.8h.01M10.5 15.8h.01"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4.5 21c0-4.1 3.4-7 7.5-7s7.5 2.9 7.5 7"/>',
  pc: '<rect x="3" y="4" width="18" height="12" rx="1.5"/><path d="M8.5 20h7M12 16v4"/>',
  users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14.3c2.2.7 3.5 2.8 3.5 5.7"/>',
  file: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/>',
  history: '<path d="M3.5 12a8.5 8.5 0 1 0 2.6-6.1"/><path d="M3.5 3.5v4.5H8"/><path d="M12 7.5V12l3 2"/>',
  restore: '<path d="M4.5 12a7.5 7.5 0 1 0 2.2-5.3"/><path d="M4 4.5v4.2h4.2"/><path d="M12 8.5V12l2.5 1.6"/>',
  shield: '<path d="M12 3l7.5 3v5.5c0 4.8-3.2 8.2-7.5 9.5-4.3-1.3-7.5-4.7-7.5-9.5V6z"/><path d="M9 12l2.2 2.2L15.5 10"/>',
  guard: '<path d="M12 3l7.5 3v5.5c0 4.8-3.2 8.2-7.5 9.5-4.3-1.3-7.5-4.7-7.5-9.5V6z"/><circle cx="12" cy="11.5" r="2.6"/><path d="M12 6.5v1.6M12 14.9v1.6M7 11.5h1.6M15.4 11.5H17"/>',
  trash: '<path d="M4 7h16M9.5 7V4.5h5V7M6 7l1 13h10l1-13M10 11v5.5M14 11v5.5"/>',
  apps: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><path d="M17.5 14v7M14 17.5h7"/>',
  bell: '<path d="M18 8.5a6 6 0 0 0-12 0c0 6.5-2.5 8.5-2.5 8.5h17S18 15 18 8.5"/><path d="M13.7 20.5a2 2 0 0 1-3.4 0"/>',
  battery: '<rect x="2.5" y="7" width="16.5" height="10" rx="2"/><path d="M21.5 10.5v3"/><path d="M11.5 9l-2.5 3.5h3.5L10 15.5"/>',
  power: '<path d="M12 3v8.5"/><path d="M17.7 6.8a8 8 0 1 1-11.4 0"/>',
  update: '<path d="M12 15.5V4M7 8.5l5-4.5 5 4.5"/><path d="M4 15v3.5A2.5 2.5 0 0 0 6.5 21h11a2.5 2.5 0 0 0 2.5-2.5V15"/>',
  list: '<path d="M9 6h12M9 12h12M9 18h12M4 6h.01M4 12h.01M4 18h.01"/>',
  log: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h6M9 9h1.5"/>',
  layers: '<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/><path d="M3 17.5l9 5 9-5"/>',
  logout: '<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3"/><path d="M10 17l-5-5 5-5M5 12h11"/>',
  lock: '<rect x="4.5" y="10.5" width="15" height="10" rx="2"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/>',
  unlock: '<rect x="4.5" y="10.5" width="15" height="10" rx="2"/><path d="M8 10.5V7.5a4 4 0 0 1 7.6-1.8"/>',
  home: '<path d="M3.5 11 12 4l8.5 7"/><path d="M5.5 9.5V20h13V9.5"/><path d="M10 20v-5.5h4V20"/>',
  link: '<path d="M10 14a4.5 4.5 0 0 0 6.4 0l3-3a4.5 4.5 0 0 0-6.4-6.4l-1.2 1.2"/><path d="M14 10a4.5 4.5 0 0 0-6.4 0l-3 3a4.5 4.5 0 0 0 6.4 6.4l1.2-1.2"/>',
  inbox: '<path d="M3 13h5l1.5 3h5L16 13h5"/><path d="M5.5 5h13L21 13v5.5a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18.5V13z"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.8h.01"/>',
  sliders: '<path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"/><circle cx="15" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
};
// prázdný stav s ilustrací (první použití stránky – ne výsledky filtru ani načítání)
const emptyArt = (icon, html) => `<div class="empty-art"><span class="ea-ic">${ic(icon)}</span><div class="ea-t">${html}</div></div>`;
const ic = (n, cls = "") => `<svg class="ic ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[n] || ""}</svg>`;
// Tabulky na telefonu jako karty: každá buňka dostane popisek ze záhlaví sloupce (CSS ho ukáže jen na úzkém displeji)
function labelTables(root) {
  for (const t of $$(".table-wrap table", root)) {
    const ths = $$(":scope > thead th", t);
    if (!ths.length || t.classList.contains("nocards")) continue;
    t.classList.add("cards");
    const heads = ths.map(th => tr(th.textContent.trim()));
    for (const row of $$(":scope > tbody > tr", t)) {
      let i = 0;
      for (const td of row.children) {
        const span = +(td.getAttribute("colspan") || 1);
        if (span === 1 && heads[i]) td.dataset.label = heads[i]; else td.removeAttribute("data-label");
        i += span;
      }
    }
  }
}
let _lblRaf = 0;
new MutationObserver(() => { if (!_lblRaf) _lblRaf = requestAnimationFrame(() => { _lblRaf = 0; const m = main(); if (m) labelTables(m); }); })
  .observe(document.documentElement, { childList: true, subtree: true });
const applyIcons = (root = document) => $$("[data-ic]", root).forEach(el => { if (!el.querySelector("svg")) el.innerHTML = ic(el.dataset.ic); });
let page = "overview", timer = null, hostIP = "", PAGE_VERSION = "", HOST = "", ME_USER = "";   // HOST = název NASu

// ------------------------------------------------------------ helpers
// velikosti disků, poolů, složek a záloh po 1000 (jako na štítku disku a v Proxmoxu); bin = paměť RAM po 1024
function bytes(n, dec = 1, bin = false) {
  if (n == null || isNaN(n)) return "–";
  const u = ["B", "KB", "MB", "GB", "TB", "PB"], k = bin ? 1024 : 1000;
  let i = 0; n = Number(n);
  while (Math.abs(n) >= k && i < u.length - 1) { n /= k; i++; }
  const v = i ? n.toFixed(dec) : n.toFixed(0);
  return (LANG === "en" ? v : v.replace(".", ",")) + " " + u[i];
}
const rate = n => bytes(n) + "/s";
const ram = n => bytes(n, 1, true);
// čas NASu (časy z API jsou podle hodin NASu – prohlížeč může mít jiné hodiny)
let SRV_SKEW = 0;
let MOK = null, MOK_PW = "";   // Secure Boot: stav klíče modulu ZFS (Přehled → okno s návodem)
const srvNow = () => Date.now() / 1000 + SRV_SKEW;
const setSkew = t => { if (t) SRV_SKEW = t - Date.now() / 1000; };
function dur(s) {
  const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
  return (d ? d + " d " : "") + (d || h ? h + " h " : "") + m + " min";
}
const dt = t => new Date(t * 1000).toLocaleString(LANG === "en" ? "en-GB" : "cs-CZ", { day: "numeric", month: "numeric", year: "numeric", hour: "2-digit", minute: "2-digit" });
const healthClass = h => ({ ONLINE: "ok", DEGRADED: "warn", FAULTED: "bad", UNAVAIL: "bad", OFFLINE: "warn", REMOVED: "bad", SUSPENDED: "bad", INUSE: "info", AVAIL: "info" }[h] || "");
const healthCz = h => ({ ONLINE: "OK", DEGRADED: "Degradovaný", FAULTED: "Vadný", UNAVAIL: "Nedostupný", OFFLINE: "Odpojený", REMOVED: "Vyjmutý", SUSPENDED: "Pozastavený", AVAIL: "Připraven", INUSE: "Zapojen místo vadného" }[h] || h);
const pctBar = (p, cls = "") => `<div class="bar ${p > 90 ? "bad" : p > 75 ? "warn" : cls}"><span style="width:${Math.min(100, p)}%"></span></div>`;

// Číslo přepnutí stránky. Načítání (GET), které začalo na předchozí stránce a doběhne až po přepnutí, se zahodí –
// jinak by třeba pozdě doběhlá obnova Přehledu vykreslila Přehled přes právě otevřený Koš („klik se neotevřel“).
let NAV = 0;
let NFS_DEFAULT = "192.168.1.0/24";              // výchozí klienti NFS – přepíše se sítí NASu ze /api/shares
// .catch(unlessStale(výchozí)) – chyba se nahradí výchozí hodnotou, ale zahozené načtení (přepnutí stránky) projde dál
const unlessStale = v => e => { if (e && e.stale) throw e; return typeof v === "function" ? v(e) : v; };
// srozumitelná hláška místo „Failed to fetch“ (typicky po výměně certifikátu NASu – nová IP, Tailscale – nebo při restartu)
const NET_ERR = "Spojení s NASem se přerušilo. Obnov stránku (F5) – pokud prohlížeč ukáže varování o certifikátu, potvrď ho znovu. NAS mohl právě obnovit certifikát (třeba po změně adresy nebo připojení Tailscale).";
async function api(path, opts = {}) {
  const o = { method: opts.method || "GET", headers: { "X-MiniNAS": "1" } };
  if (opts.body !== undefined) { o.headers["Content-Type"] = "application/json"; o.body = JSON.stringify(opts.body); }
  const nav = NAV;
  let r;
  try { r = await fetch(path, o); }
  catch (e) {                                   // síťová chyba („Failed to fetch“): NAS nedostupný, nebo vyměnil HTTPS certifikát
    if (o.method === "GET" && nav !== NAV) { const x = new Error(""); x.stale = true; throw x; }
    const x = new Error(NET_ERR); x.net = true; throw x;
  }
  let d = {};
  try { d = await r.json(); } catch { }
  if (o.method === "GET" && nav !== NAV) { const e = new Error(""); e.stale = true; throw e; }
  if (r.status === 401 && !path.startsWith("/api/login")) {
    if ($("#login").classList.contains("hidden")) showLogin();   // už je přihlášení vidět → nerušit rozepsané jméno / kód 2FA
    throw new Error("nepřihlášen");
  }
  if (!r.ok) throw new Error(d.error || ("HTTP " + r.status));
  return d;
}
function toast(msg, bad = false) {
  if (!msg) return;                                  // zahozené načítání po přepnutí stránky
  const t = document.createElement("div");
  t.className = "toast" + (bad ? " bad" : "");
  t.textContent = msg;
  $("#toasts").append(t);
  setTimeout(() => t.remove(), bad ? 7000 : 3500);
}
async function act(fn, okMsg) {
  try { const r = await fn(); if (okMsg) toast(okMsg); render(); return r; }
  catch (e) { toast(e.message, true); }
}

let MODAL_SEQ = 0;
function modal(html, wide = false) {
  $("#modalBox").dataset.mid = String(++MODAL_SEQ);    // dialog, který se dlouho načítá, pozná, že mezitím přišel jiný
  $("#modalBox")._onClose = null;                       // úklid (odpojit disk, zastavit časovač) patří jen dialogu, který ho nastavil
  $("#modalBox").className = "modal-box" + (wide ? " wide" : "");
  $("#modalBox").innerHTML = html;
  $("#modal").classList.remove("hidden");
  const f = $("#modalBox input:not([type=checkbox]), #modalBox select");
  if (f) f.focus();
  return $("#modalBox");
}
// zavření jakkoli (tlačítko, Esc, klik vedle okna) spustí úklid dialogu – box._onClose = () => …
const closeModal = () => {
  const b = $("#modalBox"), f = b._onClose;
  b._onClose = null;
  $("#modal").classList.add("hidden");
  if (f) try { f(); } catch (e) { console.error(e); }
};
$("#modal").addEventListener("mousedown", e => { if (e.target.id === "modal") closeModal(); });
document.addEventListener("keydown", e => { if (e.key === "Escape") closeModal(); });

function confirmBox(title, text, okLabel, onOk, typed) {
  const box = modal(`<h2>${esc(title)}</h2><p>${text}</p>
    ${typed ? `<label>Pro potvrzení napiš <b>${esc(typed)}</b><input id="cfm" autocomplete="off"></label>` : ""}
    <div class="err" id="cfmErr"></div>
    <div class="modal-actions"><button class="btn" data-x>Zrušit</button><button class="btn danger solid" id="cfmOk">${esc(okLabel)}</button></div>`);
  box.querySelector("[data-x]").onclick = closeModal;
  const ok = box.querySelector("#cfmOk");
  ok.onclick = async () => {
    ok.disabled = true;
    try { await onOk(typed ? $("#cfm").value : undefined); closeModal(); render(); }
    catch (e) { $("#cfmErr").textContent = e.message; ok.disabled = false; }
  };
}

// ------------------------------------------------------------ charts
function drawChart(canvas, series, colors, fixedMax) {
  const dpr = window.devicePixelRatio || 1, w = canvas.clientWidth, h = canvas.clientHeight;
  canvas.width = w * dpr; canvas.height = h * dpr;
  const c = canvas.getContext("2d");
  c.scale(dpr, dpr);
  const n = Math.max(...series.map(s => s.length), 2);
  const max = fixedMax || Math.max(1, ...series.flat()) * 1.15;
  c.strokeStyle = getComputedStyle(document.documentElement).getPropertyValue("--line");
  c.lineWidth = 1;
  for (let i = 1; i < 4; i++) { const y = Math.round(h * i / 4) + .5; c.beginPath(); c.moveTo(0, y); c.lineTo(w, y); c.stroke(); }
  series.forEach((s, k) => {
    if (!s.length) return;
    const x = i => (i + n - s.length) / (n - 1) * w, y = v => h - 2 - v / max * (h - 6);
    c.beginPath(); c.moveTo(x(0), y(s[0]));
    s.forEach((v, i) => c.lineTo(x(i), y(v)));
    c.strokeStyle = colors[k]; c.lineWidth = 2; c.lineJoin = "round"; c.stroke();
    c.lineTo(x(s.length - 1), h); c.lineTo(x(0), h); c.closePath();
    const g = c.createLinearGradient(0, 0, 0, h); g.addColorStop(0, colors[k] + "55"); g.addColorStop(1, colors[k] + "00");
    c.fillStyle = g; c.fill();
  });
}

// Graf výkonu v Přehledu: hladké křivky s výplní, skládané plochy (RAM), mřížka a hodnota při najetí myší.
// opts = { series: [{ d: [...], c: "#barva", line: true, area: 0..1 (sytost výplně), solid: true (plná plocha) }],
//          max: číslo (pevné maximum) nebo prázdné, tip: i => "html bubliny" }
function lineChart(canvas, opts) {
  if (!canvas) return;
  canvas._opts = opts;
  if (!canvas._bound) {
    canvas._bound = true;
    const move = e => { const r = canvas.getBoundingClientRect(), n = canvas._n || 2;
      canvas._hover = Math.max(0, Math.min(n - 1, Math.round((e.clientX - r.left) / r.width * (n - 1)))); lineChart(canvas, canvas._opts); };
    canvas.addEventListener("mousemove", move);
    canvas.addEventListener("mouseleave", () => { canvas._hover = null; lineChart(canvas, canvas._opts); });
  }
  const dpr = window.devicePixelRatio || 1, w = canvas.clientWidth, h = canvas.clientHeight;
  if (!w || !h) return;
  canvas.width = w * dpr; canvas.height = h * dpr;
  const c = canvas.getContext("2d"); c.scale(dpr, dpr);
  const ser = opts.series.filter(s => s.d && s.d.length);
  const n = Math.max(2, ...ser.map(s => s.d.length)); canvas._n = n;
  const max = opts.max || Math.max(1, ...ser.flatMap(s => s.d)) * 1.15;
  const x = i => i / (n - 1) * w, y = v => h - 2 - Math.min(v, max) / max * (h - 8);
  const css = getComputedStyle(document.documentElement);
  c.strokeStyle = css.getPropertyValue("--line"); c.lineWidth = 1; c.setLineDash([3, 4]);
  [0.5, 1].forEach(f => { const yy = Math.round(h - 2 - f * (h - 8)) + .5; c.beginPath(); c.moveTo(0, yy); c.lineTo(w, yy); c.stroke(); });
  c.setLineDash([]);
  const curve = d => { const off = n - d.length; c.moveTo(x(off), y(d[0]));
    for (let i = 1; i < d.length; i++) { const x0 = x(off + i - 1), x1 = x(off + i), cx = (x0 + x1) / 2; c.bezierCurveTo(cx, y(d[i - 1]), cx, y(d[i]), x1, y(d[i])); } };
  ser.forEach(s => {
    const off = n - s.d.length;
    if (s.area || s.solid) {
      c.beginPath(); curve(s.d); c.lineTo(x(n - 1), h); c.lineTo(x(off), h); c.closePath();
      if (s.solid) { c.globalAlpha = s.area || 1; c.fillStyle = s.c; c.fill(); c.globalAlpha = 1; }
      else { const g = c.createLinearGradient(0, 0, 0, h); g.addColorStop(0, s.c + "66"); g.addColorStop(1, s.c + "00"); c.fillStyle = g; c.fill(); }
    }
    if (s.line !== false && !s.solid) { c.beginPath(); curve(s.d); c.strokeStyle = s.c; c.lineWidth = 2; c.lineJoin = "round"; c.lineCap = "round"; c.stroke(); }
  });
  // najetí myší: svislá čára, body na křivkách a bublina s hodnotou
  const tip = canvas.parentElement.querySelector(".ch-tip");
  const i = canvas._hover;
  if (i == null || !tip) { if (tip) tip.hidden = true; return; }
  c.strokeStyle = css.getPropertyValue("--muted"); c.globalAlpha = .6; c.beginPath(); c.moveTo(x(i) + .5, 0); c.lineTo(x(i) + .5, h); c.stroke(); c.globalAlpha = 1;
  ser.filter(s => s.dot !== false).forEach(s => { const k = i - (n - s.d.length); if (k < 0) return;
    c.beginPath(); c.arc(x(i), y(s.d[k]), 3.5, 0, 7); c.fillStyle = s.c; c.fill(); c.lineWidth = 1.5; c.strokeStyle = css.getPropertyValue("--panel2"); c.stroke(); });
  tip.innerHTML = opts.tip ? opts.tip(i) : ""; tip.hidden = !tip.innerHTML;
  const left = canvas.offsetLeft + x(i), tw = tip.offsetWidth, pw = canvas.parentElement.clientWidth;
  tip.style.left = Math.max(4, Math.min(pw - tw - 4, left + (x(i) > w / 2 ? -tw - 10 : 10))) + "px";   // vedle čáry, ne přes ni
  tip.style.top = (canvas.offsetTop + 2) + "px";        // uvnitř grafu nahoře – nepřekryje čísla v hlavičce
}

// ------------------------------------------------------------ auth / shell
async function boot() {
  const me = await fetch("/api/me").then(r => r.json()).catch(() => ({}));
  setSkew(me.now);
  if (me.version && !PAGE_VERSION) PAGE_VERSION = me.version;
  HOST = me.host || ""; ME_USER = me.user || "";
  const ver = me.version ? `<span class="ver-ed">Home</span><span class="ver-no">v${esc(me.version)}</span>` : "";
  $("#verTop").innerHTML = ver; $("#verLogin").innerHTML = ver;
  if (me.lang && me.lang !== LANG) { LANG = me.lang; try { localStorage.setItem("mininas-lang", LANG); } catch { } }
  startI18n();
  if (me.setup === "account" || (me.user && me.setup === "wizard")) showSetup(me);
  else if (me.user) showApp(me); else showLogin();
}
function showLogin() {
  clearInterval(timer); clearInterval(annTimer);
  closeModal();
  if (WIZ) { WIZ = null; $("#setup").classList.add("hidden"); }   // vypršelo přihlášení v průvodci – po přihlášení se vrátí na stejný krok
  $("#app").classList.add("hidden");
  $("#login").classList.remove("hidden");
  $("#login2fa").classList.add("hidden"); $("#loginForm").classList.remove("hidden");
  $("#loginForm [name=password]").focus();
}
function showApp(me) {
  if (me.user) ME_USER = me.user;
  applyIcons($("#side"));
  $("#verFoot").textContent = "Holbox NAS " + (me.version || "");
  $("#login").classList.add("hidden");
  $("#app").classList.remove("hidden");
  go(location.hash.slice(1) || "overview");
  setBell(me.unread); FB_N = -1; setFb(me.fb_unread); refreshHealth();
  api("/api/update").then(u => $("#updDot").classList.toggle("hidden", !u.update)).catch(() => { });
  api("/api/net").then(n => { if (n.pending) netPending(n.pending, false); }).catch(() => { });
  if (me.hlidac) hlSet(me.hlidac);       // poplach hlídače ransomwaru hned po přihlášení (jinak až za 20 s)
  annLoad(); clearInterval(annTimer); annTimer = setInterval(annLoad, 60 * 1000);
  if (typeof fmJobsStart === "function") fmJobsStart();   // běžící úlohy správce souborů (jiná karta, obnovení stránky)
}
// ------------------------------------------------------------ oznámení od autora (pruhy pod horní lištou)
let ANN = [], annTimer = null;
async function annLoad() {
  if ($("#app").classList.contains("hidden")) return;
  try { ANN = (await api("/api/oznameni")).items || []; } catch { return; }     // výpadek spojení: pruhy nechat, jak jsou
  annDraw();
}
async function annRead(ids) {
  try { await api("/api/oznameni/precteno", { method: "POST", body: { ids } }); ANN = ANN.filter(a => !ids.includes(a.id)); annDraw(); }
  catch (e) { toast(e.message, true); }
}
let HL_ALARM = null;                    // poplach hlídače ransomwaru (z /api/me) – červený pruh na všech stránkách
function annDraw() {
  let box = $("#annBar");
  if (!ANN.length && !HL_ALARM) { box?.remove(); document.documentElement.style.setProperty("--ann-h", "0px"); return; }
  if (!box) { box = document.createElement("div"); box.id = "annBar"; box.className = "ann-box"; box.setAttribute("data-noi18n", ""); $("#app").insertBefore(box, $("#side")); }
  const en = LANG === "en";
  const when = t => new Date(t * 1000).toLocaleDateString(en ? "en-GB" : "cs-CZ", { day: "numeric", month: "numeric", year: "numeric" });
  const hl = HL_ALARM ? `<div class="ann-bar bad hl-bar"><span class="ann-ic">!</span>
      <div class="ann-t"><b>${HL_ALARM.test ? (en ? "Ransomware guard – TEST alarm" : "Hlídač ransomwaru – ZKUŠEBNÍ poplach")
        : (en ? "Ransomware guard – ALARM" : "Hlídač ransomwaru – POPLACH")}</b><span>${HL_ALARM.test ? (en ? "This is what a real alarm looks like. Nothing was blocked." : "Takhle vypadá skutečný poplach. Nic se nezablokovalo.")
        : (en ? `Suspicious changes from ${esc(HL_ALARM.user || "?")} (${esc(HL_ALARM.machine || HL_ALARM.ip || "")}) – the user and computer are blocked, all folders have a snapshot.`
          : `Podezřelé změny od ${esc(HL_ALARM.user || "?")} (${esc(HL_ALARM.machine || HL_ALARM.ip || "")}) – uživatel i počítač jsou zablokované, všechny složky mají snapshot.`)}</span></div>
      <a class="btn sm" href="#hlidac">${en ? "Open" : "Otevřít"}</a></div>` : "";
  box.innerHTML = hl + ANN.slice(0, 5).map(a => `<div class="ann-bar ${esc(a.level || "info")}">
      <span class="ann-ic">${a.level === "info" ? "i" : "!"}</span>
      <div class="ann-t"><b>${en ? "Message from the Holbox author" : "Oznámení od autora Holboxu"} · ${when(a.t)}</b><span>${esc(en ? (a.en || a.cs) : (a.cs || a.en))}</span></div>
      <button class="btn sm" data-ann="${esc(a.id)}">${en ? "Got it" : "Rozumím"}</button></div>`).join("")
    + (ANN.length > 1 ? `<div class="ann-all">${ANN.length > 5 ? `<span>${en ? `+ ${ANN.length - 5} more` : `+ další ${ANN.length - 5}`}</span>` : ""}<button class="btn sm" id="annAll">${en ? "Got it – all" : "Rozumím všem"} (${ANN.length})</button></div>` : "");
  $$("[data-ann]", box).forEach(b => b.onclick = () => annRead([b.dataset.ann]));
  $("#annAll")?.addEventListener("click", () => annRead(ANN.map(a => a.id)));
  annSize();
}
function annSize() { const b = $("#annBar"); document.documentElement.style.setProperty("--ann-h", (b ? b.offsetHeight : 0) + "px"); }
window.addEventListener("resize", annSize);

let netTimer = null;
function netPending(p, justSaved) {
  // Lišta s odpočtem: potvrdit / vrátit změnu sítě
  let bar = $("#netBar");
  if (!bar) { bar = document.createElement("div"); bar.id = "netBar"; bar.className = "net-bar"; document.body.append(bar); }
  const here = location.hostname;
  const onNew = !p.new_ip || here === p.new_ip;
  clearInterval(netTimer);
  const draw = () => {
    const left = Math.max(0, p.deadline - Math.floor(srvNow()));
    if (left <= 0) { clearInterval(netTimer); bar.innerHTML = `<b>Změna sítě nebyla potvrzena – NAS se vrátil k původnímu nastavení.</b> <button class="btn sm" id="nbX">OK</button>`; $("#nbX").onclick = () => bar.remove(); return; }
    bar.innerHTML = justSaved && !onNew
      ? `<b>Síť se přepíná…</b> Otevři <a href="https://${esc(p.new_ip)}/" target="_blank"><b>https://${esc(p.new_ip)}</b></a>, přihlas se a potvrď změnu. Zbývá <b>${left} s</b>, pak se NAS vrátí na ${esc(p.old_ip)}.`
      : `<b>Změna sítě čeká na potvrzení</b> – zbývá <b>${left} s</b>. <button class="btn sm primary" id="nbOk">Potvrdit – funguje</button> <button class="btn sm" id="nbBack">Vrátit původní</button>`;
    $("#nbOk")?.addEventListener("click", async () => { try { await api("/api/net/confirm", { method: "POST", body: {} }); clearInterval(netTimer); bar.remove(); toast("Nastavení sítě potvrzeno"); } catch (e) { toast(e.message, true); } });
    $("#nbBack")?.addEventListener("click", async () => { try { await api("/api/net/revert", { method: "POST", body: {} }); clearInterval(netTimer); bar.innerHTML = "<b>Vracím původní nastavení sítě…</b>"; } catch (e) { toast(e.message, true); } });
  };
  draw(); netTimer = setInterval(draw, 1000);
}
$("#loginForm").onsubmit = async e => {
  e.preventDefault();
  const f = new FormData(e.target);
  try {
    const r = await api("/api/login", { method: "POST", body: { user: f.get("user"), password: f.get("password") } });
    e.target.password.value = ""; $("#loginErr").textContent = "";
    if (r.need_2fa) {                                   // heslo OK → kód z aplikace
      $("#loginForm").classList.add("hidden"); $("#login2fa").classList.remove("hidden");
      $("#login2fa [name=code]").value = ""; $("#login2faErr").textContent = ""; $("#login2fa [name=code]").focus();
      return;
    }
    boot();
  } catch (err) { $("#loginErr").textContent = err.message; }
};
$("#login2fa").onsubmit = async e => {
  e.preventDefault();
  const f = new FormData(e.target);
  try {
    await api("/api/login/2fa", { method: "POST", body: { code: f.get("code"), trust: !!f.get("trust") } });
    $("#login2fa").classList.add("hidden"); $("#loginForm").classList.remove("hidden");
    boot();
  } catch (err) {
    $("#login2faErr").textContent = err.message;
    if (/vypršelo|zablokované/.test(err.message)) setTimeout(showLogin, 2500);
  }
};
$("#login2faBack").onclick = () => showLogin();
$("#logoutBtn").onclick = async () => { await api("/api/logout", { method: "POST" }).catch(() => { }); showLogin(); };
$("#sideLogout").onclick = () => $("#logoutBtn").click();          // telefon: Odhlásit je v menu (horní lišta je úzká)
$("#menuBtn").onclick = () => $("#side").classList.toggle("open");
$$("#side a[data-page]").forEach(a => a.onclick = () => { $("#side").classList.remove("open"); go(a.dataset.page); });
// Pokročilé (iSCSI, UPS, Historie akcí, Logy) – sbalené, rozbalení se pamatuje; stránka z této skupiny ji otevře sama
const ADV_PAGES = ["domain", "iscsi", "ups", "audit", "logs"];
function setAdv(open, save) {
  $("#side").classList.toggle("adv-open", open);
  $("#advToggle").setAttribute("aria-expanded", open ? "true" : "false");
  if (save) try { localStorage.setItem("archa.adv", open ? "1" : "0"); } catch { }
}
const setAdvDot = on => $("#advDot")?.classList.toggle("hidden", !on);
$("#advToggle").onclick = () => setAdv(!$("#side").classList.contains("adv-open"), true);
try { setAdv(localStorage.getItem("archa.adv") === "1", false); } catch { }
window.addEventListener("hashchange", () => { const p = location.hash.slice(1); if (p && p !== page) go(p); });

// Vzhled: dark (výchozí, modrý) → teal (tmavý s tyrkysovými akcenty, teal.css) → light; retro vzhledy (retro.css) jen z Nastavení
const RETRO = ["amber", "green", "mono", "cga"];
function setTheme(t) {
  if (!["dark", "teal", "light", ...RETRO].includes(t)) t = "dark";
  const r = document.documentElement;
  r.dataset.theme = t === "light" ? "light" : "dark";
  if (t === "teal") r.dataset.accent = "teal"; else delete r.dataset.accent;
  if (RETRO.includes(t)) r.dataset.retro = t; else delete r.dataset.retro;
  const logo = t === "teal" ? "/static/logo-teal.svg" : "/static/logo.svg";
  document.querySelectorAll("img.logo").forEach(i => { if (!i.src.endsWith(logo)) i.src = logo; });
  const fav = document.querySelector("link[rel=icon]"); if (fav) fav.href = logo;
  try { localStorage.setItem("mininas-theme", t); } catch { }
}
const THEME = () => document.documentElement.dataset.retro || (document.documentElement.dataset.accent === "teal" ? "teal" : document.documentElement.dataset.theme);
// barva grafu podle vzhledu (retro vzhledy mají vlastní --c-*), jinak výchozí
const CC = (n, fb) => getComputedStyle(document.documentElement).getPropertyValue("--c-" + n).trim() || fb;
// Nápis HOLBOX NAS: obě O jsou plotny disku, na druhé obíhá tečka a bliká kontrolka (při „omezit animace“ v klidu)
const BRAND_WORD = `<span class="word hbx" aria-label="Holbox NAS">H<svg class="o o1" viewBox="0 0 43 50" aria-hidden="true"><circle class="ring" cx="21.5" cy="25" r="18"/><circle class="mark" cx="21.5" cy="12.6" r="1.9"/><circle class="led" cx="21.5" cy="25" r="7.2"/><circle class="hub" cx="21.5" cy="25" r="3.2"/></svg>LB<svg class="o o2" viewBox="0 0 43 50" aria-hidden="true"><circle class="ring" cx="21.5" cy="25" r="18"/><circle class="mark" cx="21.5" cy="12.6" r="1.9"/><circle class="led" cx="21.5" cy="25" r="7.2"/><circle class="hub" cx="21.5" cy="25" r="3.2"/></svg>X<sup class="tm" aria-hidden="true">™</sup><b>NAS</b></span>`;
try { setTheme(localStorage.getItem("mininas-theme") || "dark"); } catch { setTheme("dark"); }
$$(".lang-btn").forEach(b => b.onclick = () => setLang(LANG === "en" ? "cs" : "en"));
$("#themeBtn").onclick = () => { setTheme({ dark: "teal", teal: "light", light: "dark" }[THEME()] || "dark"); if (page === "overview" || page === "settings") render(); };

const pages = {};
let LABELS = {};
// Vlastní názvy (pool, složka) se nikdy nepřekládají – překladač by z „Test – 2× zrcadlo“ udělal půl česky, půl anglicky
const NOTR = new Set();
const keep = t => (t && NOTR.add(String(t).trim()), t);
const PL = n => keep(LABELS[n] || n);                                   // zobrazovaný název poolu
const DL = ds => { const [p, ...r] = String(ds).split("/"); return keep(r.length ? `${PL(p)} / ${r.join(" / ")}` : PL(p)); };  // dataset
const poolTitle = p => `${esc(keep(p.label) || PL(p.name))} <span class="zname" title="${LANG === "en" ? "Technical ZFS name" : "Technický název ZFS"}">${esc(p.name)}</span>`;
async function loadLabels() { try { LABELS = await api("/api/pools/labels"); } catch { } }
function go(p) {
  NAV++;
  if (!pages[p]) p = "overview";
  page = p;
  if (location.hash !== "#" + p) history.replaceState(null, "", "#" + p);
  $$("#side a").forEach(a => a.classList.toggle("active", a.dataset.page === p));
  if (ADV_PAGES.includes(p)) setAdv(true, false);
  clearInterval(timer);
  main().innerHTML = `<div class="empty">Načítám…</div>`;
  window.scrollTo(0, 0);
  render();
  const every = { overview: 2000, storage: 4000, backup: 5000, apps: 3000, ups: 3000, iscsi: 5000, hlidac: 4000 }[p];
  if (every) timer = setInterval(() => { if ($("#modal").classList.contains("hidden") && !userBusy()) render(true); }, every);
}
// rozbalené nápovědy („Co znamenají údaje…“) zůstanou otevřené i po automatickém obnovení stránky
const HELP_OPEN = new Map();
const helpKey = d => page + "|" + ($("summary", d)?.textContent || "").trim();
document.addEventListener("toggle", e => { if (e.target.matches?.("details.help")) HELP_OPEN.set(helpKey(e.target), e.target.open); }, true);
const restoreHelp = () => $$("details.help").forEach(d => { const k = helpKey(d); if (HELP_OPEN.has(k) && d.open !== HELP_OPEN.get(k)) d.open = HELP_OPEN.get(k); });
async function render(quiet) {
  if (WIZ) { if (!quiet && WIZ.step === 3) wizDraw(); return; }     // průvodce: po dialogu poolu jen obnovit krok
  try { if (!quiet) await loadLabels(); await pages[page](quiet); restoreHelp(); }
  catch (e) { if (!quiet && !e.stale) main().innerHTML = `<div class="card"><div class="err">${esc(e.message)}</div></div>`; }
}
function setHealth(pools) {
  const bad = pools.filter(p => p.health !== "ONLINE");
  const pill = $("#healthPill");
  if (!pools.length) { pill.className = "pill warn"; pill.textContent = "Žádný pool"; return; }
  pill.className = "pill " + (bad.length ? healthClass(bad[0].health) : "ok");
  pill.innerHTML = `<span class="dot ${bad.length ? healthClass(bad[0].health) : "ok"}"></span>` + (bad.length ? `${esc(bad[0].label || bad[0].name)}: ${healthCz(bad[0].health)}` : "Vše OK");
}


// Náhled, který se nenačte, nahradí ikona z data-fallback (místo vloženého onerror= – to by zásady CSP zablokovaly)
document.addEventListener("error", e => {
  const t = e.target;
  if (t && t.tagName === "IMG" && t.dataset && t.dataset.fallback) t.replaceWith(document.createTextNode(t.dataset.fallback));
}, true);
