// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Ondrej Holba
// Holbox NAS – konzole vlastního virtuálního počítače v prohlížeči (noVNC). WebSocket /vnc/<pc-…> pustí nginx jen
// přihlášenému správci (auth_request), vncws.py ho propojí s VNC soketem QEMU. Žádný port VNC do sítě.
import RFB from "/static/novnc/core/rfb.js";

window.__konzoleOk = true;                      // pojistka (konzole-pojistka.js) už stránku neobnoví
try { sessionStorage.removeItem("holbox-konzole-reload"); } catch (e) { }
const q = new URLSearchParams(location.search), vm = q.get("vm") || "", en = q.get("lang") === "en";
const T = (cs, e) => en ? e : cs;
const $ = s => document.querySelector(s);
let rfb = null, scale = true, retry = 0, closedByUs = false;

document.documentElement.lang = en ? "en" : "cs";
$("#ttl").textContent = q.get("t") || vm;
document.title = (q.get("t") || vm) + " – " + T("konzole", "console") + " – Holbox";
for (const [id, cs, e] of [["#bType", "Napsat text…", "Type text…"], ["#bCad", "Ctrl+Alt+Del", "Ctrl+Alt+Del"], ["#bScale", "Přizpůsobit", "Fit"],
  ["#bFull", "Celá obrazovka", "Full screen"], ["#bRe", "Připojit znovu", "Reconnect"], ["#typeGo", "Napsat", "Type"], ["#typeEnter", "Napsat + Enter", "Type + Enter"]]) $(id).textContent = T(cs, e);
$("#typeIn").placeholder = T("text pro napsání do počítače", "text to type into the computer");

function status(txt, cls = "") { const s = $("#st"); s.textContent = txt; s.className = cls; }
function msg(txt) { $("#msg").textContent = txt || ""; }

function connect() {
  if (!/^pc-[a-z0-9][a-z0-9-]{0,26}$/.test(vm)) { status(T("neplatný virtuální počítač", "invalid virtual computer"), "bad"); return; }
  closedByUs = false;
  $("#screen").innerHTML = "";
  status(T("připojuji…", "connecting…"));
  msg("");
  rfb = new RFB($("#screen"), `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/vnc/${vm}`, { wsProtocols: ["binary"] });
  rfb.scaleViewport = scale;
  rfb.resizeSession = false;
  rfb.focusOnClick = true;
  rfb.addEventListener("connect", () => { retry = 0; status(T("připojeno", "connected"), "ok"); msg(""); rfb.focus(); });
  rfb.addEventListener("disconnect", e => {
    rfb = null;
    if (closedByUs) return;
    status(T("odpojeno", "disconnected"), "bad");
    // VM se restartuje / ještě startuje / odhlášení z webu: zkusit znovu několikrát, pak nechat na tlačítku
    if (retry < 20) { retry++; msg(T("Počítač je vypnutý nebo se restartuje – zkouším se znovu připojit…", "The computer is off or restarting – trying to reconnect…")); setTimeout(connect, 3000); }
    else msg(T("Spojení se nepodařilo obnovit. Je virtuální počítač zapnutý a jsi přihlášený ve správě Holboxu? Pak klikni na Připojit znovu.",
      "Could not reconnect. Is the virtual computer on and are you signed in to the Holbox admin? Then click Reconnect."));
  });
  rfb.addEventListener("desktopname", e => { if (e.detail && e.detail.name) document.title = ($("#ttl").textContent) + " – Holbox"; });
}

// text → stisky kláves (keysym). QEMU převádí keysym na klávesu podle americké klávesnice a Shift sám nepřidá –
// velká písmena a znaky nad číslicemi (!@#$%^&*()_+{}|:"<>?~) proto posíláme se Shiftem.
const SHIFTED = '~!@#$%^&*()_+{}|:"<>?';
function typeText(s) {
  if (!rfb) return;
  for (const ch of s) {
    const c = ch.codePointAt(0);
    const ks = ch === "\n" ? 0xff0d : ch === "\t" ? 0xff09 : c < 0x100 ? c : 0x01000000 + c;
    const sh = (ch >= "A" && ch <= "Z") || SHIFTED.includes(ch);
    if (sh) rfb.sendKey(0xffe1, "ShiftLeft", true);
    rfb.sendKey(ks, null, true); rfb.sendKey(ks, null, false);
    if (sh) rfb.sendKey(0xffe1, "ShiftLeft", false);
  }
}

$("#bCad").onclick = () => { if (rfb) { rfb.sendCtrlAltDel(); rfb.focus(); } };
$("#bScale").onclick = () => { scale = !scale; if (rfb) rfb.scaleViewport = scale; $("#bScale").textContent = scale ? T("Přizpůsobit", "Fit") : T("Skutečná velikost", "Actual size"); };
$("#bFull").onclick = () => { document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen().catch(() => { }); };
$("#bRe").onclick = () => { closedByUs = true; if (rfb) rfb.disconnect(); retry = 0; connect(); };
$("#bType").onclick = () => { const b = $("#typeBox"); b.style.display = b.style.display === "flex" ? "none" : "flex"; if (b.style.display === "flex") $("#typeIn").focus(); };
function typeGo(enter) { typeText($("#typeIn").value + (enter ? "\n" : "")); $("#typeIn").value = ""; $("#typeBox").style.display = "none"; if (rfb) rfb.focus(); }
$("#typeGo").onclick = () => typeGo(false);
$("#typeEnter").onclick = () => typeGo(true);
$("#typeIn").addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); typeGo(e.ctrlKey); } });
window.addEventListener("beforeunload", () => { closedByUs = true; if (rfb) rfb.disconnect(); });
connect();
