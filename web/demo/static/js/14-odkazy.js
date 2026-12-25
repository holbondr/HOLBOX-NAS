// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Ondrej Holba
// Odkazy ke sdílení: stažení souboru/složky odkazem a schránka pro příjem souborů (server odkazy.py).

function lkCopy(v) {
  const ok = () => toast(tr("Odkaz zkopírován", "Link copied"));
  const old = () => { const t = document.createElement("textarea"); t.value = v; document.body.appendChild(t); t.select();
    const r = document.execCommand("copy"); t.remove(); r ? ok() : toast(tr("Kopírování nejde – označ text ručně", "Copying failed – select the text manually"), true); };
  navigator.clipboard ? navigator.clipboard.writeText(v).then(ok, old) : old();
}

const LK_DAYS = [[1, "1 den", "1 day"], [3, "3 dny", "3 days"], [7, "7 dní", "7 days"], [14, "14 dní", "14 days"], [30, "30 dní", "30 days"],
  [90, "90 dní", "90 days"], [365, "1 rok", "1 year"], [0, "bez omezení", "no limit"]];

// dialog „Sdílet odkazem“ – z Prohlížeče souborů; path = „Pool2/FOTKY/2024“, isDir = složka
function linkDialog(path, isDir) {
  const name = path.split("/").pop();
  const box = modal(`<h2>${ic("link")} ${tr("Sdílet odkazem", "Share with a link")}</h2>
    <p class="muted" data-noi18n>${esc(path)}</p>
    ${isDir ? `<div class="row seg" id="lkKind" style="margin-bottom:14px;gap:8px;flex-wrap:wrap">
        <button class="btn sm primary" data-k="down">${ic("link", "sm")} ${tr("Odkaz ke stažení", "Download link")}</button>
        <button class="btn sm" data-k="up">${ic("inbox", "sm")} ${tr("Schránka pro příjem souborů", "File drop box")}</button></div>` : ""}
    <p class="hint" id="lkHint"></p>
    <div class="form-grid">
      <label class="full">${tr("Název (uvidí ho příjemce)", "Name (the recipient sees it)")}<input id="lkName" maxlength="80" value="${esc(name)}"></label>
      <label>${tr("Platnost", "Valid for")}<select id="lkDays">${LK_DAYS.map(([d, c, e]) => `<option value="${d}" ${d === 7 ? "selected" : ""}>${tr(c, e)}</option>`).join("")}</select></label>
      <label>${tr("Heslo (nepovinné)", "Password (optional)")}<input id="lkPw" type="text" autocomplete="off" maxlength="128" placeholder="${tr("bez hesla", "no password")}"></label>
      <label class="lk-down">${tr("Max. počet stažení", "Max. downloads")}<input id="lkMaxDl" type="number" min="0" value="0"><small class="hint">${tr("0 = bez omezení", "0 = no limit")}</small></label>
      <label class="lk-up hidden">${tr("Schránka pojme celkem (GB)", "Drop box holds in total (GB)")}<input id="lkTot" type="number" min="0" value="20"><small class="hint">${tr("0 = bez omezení (vždy zůstanou 2 GB volné)", "0 = no limit (2 GB always stay free)")}</small></label>
      <label class="lk-up hidden">${tr("Max. velikost jednoho souboru (GB)", "Max. size of one file (GB)")}<input id="lkFile" type="number" min="0" value="0"><small class="hint">${tr("0 = bez omezení", "0 = no limit")}</small></label>
    </div>
    <div class="err" id="lkErr"></div>
    <div class="modal-actions"><button class="btn" data-x>${tr("Zrušit", "Cancel")}</button><button class="btn primary" id="lkGo">${tr("Vytvořit odkaz", "Create link")}</button></div>`);
  let kind = "down";
  const hint = () => {
    $("#lkHint").innerHTML = kind === "up"
      ? tr("Kdo má odkaz, může do složky <b>poslat soubory</b> – obsah složky ani nahrané soubory neuvidí. O každém příjmu přijde upozornění.",
        "Anyone with the link can <b>send files</b> into the folder – they won't see its content or the uploaded files. You get a notification for each upload.")
      : tr("Kdo má odkaz, může " + (isDir ? "procházet složku a stáhnout soubory (i celou složku jako ZIP)" : "soubor stáhnout") + ". Do NASu nic nezapíše.",
        "Anyone with the link can " + (isDir ? "browse the folder and download files (or the whole folder as ZIP)" : "download the file") + ". They can't write anything to the NAS.");
    $$(".lk-down", box).forEach(e => e.classList.toggle("hidden", kind !== "down"));
    $$(".lk-up", box).forEach(e => e.classList.toggle("hidden", kind !== "up"));
  };
  $$("#lkKind [data-k]", box).forEach(b => b.onclick = () => {
    kind = b.dataset.k; $$("#lkKind [data-k]", box).forEach(x => x.classList.toggle("primary", x === b));
    if (kind === "up" && $("#lkName").value === name) $("#lkName").value = tr("Pošlete mi soubory", "Send me files");
    if (kind === "down" && $("#lkName").value === tr("Pošlete mi soubory", "Send me files")) $("#lkName").value = name;
    hint();
  });
  hint();
  box.querySelector("[data-x]").onclick = closeModal;
  $("#lkGo").onclick = async () => {
    $("#lkGo").disabled = true; $("#lkErr").textContent = "";
    try {
      const r = await api("/api/links", { method: "POST", body: { kind, path, name: $("#lkName").value.trim(), days: +$("#lkDays").value,
        pw: $("#lkPw").value, max_dl: +$("#lkMaxDl").value || 0, max_total_gb: +$("#lkTot").value || 0, max_file_gb: +$("#lkFile").value || 0 } });
      const d = await api("/api/links"), x = d.links.find(l => l.id === r.id);
      linkShow(x, d);
    } catch (e) { $("#lkErr").textContent = e.message; $("#lkGo").disabled = false; }
  };
}

// hotový odkaz: adresa v síti / z internetu, kopírovat, QR
function linkShow(x, d) {
  const row = (k, label) => x.urls[k] ? `<div class="lk-url"><b>${label}</b>
      <div class="row" style="gap:8px"><input readonly value="${esc(x.urls[k])}" data-noi18n><button class="btn sm" data-cp="${esc(x.urls[k])}">${tr("Kopírovat", "Copy")}</button></div>
      <div class="lk-qr">${(x.qr || {})[k] || ""}</div></div>` : "";
  const box = modal(`<h2>${ic(x.kind === "up" ? "inbox" : "link")} ${esc(x.name)}</h2>
    ${row("net", tr("Z internetu", "From the internet"))}
    ${row("lan", tr("V domácí síti", "In the home network"))}
    ${x.urls.net ? "" : `<p class="hint">${linkNetHint(d.funnel)}</p>`}
    ${x.has_pw ? `<p class="hint">${tr("Heslo pošli příjemci jinou cestou (SMS, telefonem) – ne ve stejné zprávě jako odkaz.", "Send the password another way (text, phone) – not in the same message as the link.")}</p>` : ""}
    <div class="modal-actions"><a class="btn" href="#links" data-x>${tr("Všechny odkazy", "All links")}</a><button class="btn primary" data-x>${tr("Hotovo", "Done")}</button></div>`, true);
  $$("[data-x]", box).forEach(b => b.onclick = closeModal);
  $$("[data-cp]", box).forEach(b => b.onclick = () => lkCopy(b.dataset.cp));
}

function linkNetHint(f) {
  if (!f.installed || !f.running) return tr("Odkaz zatím funguje jen v domácí síti. Aby šel otevřít odkudkoli, zapni <a href=\"#settings\">Vzdálený přístup (Tailscale)</a> a pak na stránce <a href=\"#links\">Odkazy ke sdílení</a> „Odkazy z internetu“.",
    "For now the link only works in the home network. To open it from anywhere, turn on <a href=\"#settings\">Remote access (Tailscale)</a> and then “Links from the internet” on the <a href=\"#links\">Share links</a> page.");
  return tr("Odkaz zatím funguje jen v domácí síti. Z internetu ho zpřístupníš na stránce <a href=\"#links\">Odkazy ke sdílení</a> → „Odkazy z internetu“.",
    "For now the link only works in the home network. Make it reachable from the internet on the <a href=\"#links\">Share links</a> page → “Links from the internet”.");
}

pages.links = async () => {
  const d = await api("/api/links"), f = d.funnel, av = d.av, en = LANG === "en";
  const state = x => !x.exists ? `<span class="badge bad">${tr("cíl neexistuje", "target missing")}</span>`
    : x.locked ? `<span class="badge warn" title="${tr("Šifrovaná složka je zamčená – odkaz zase začne fungovat po odemčení", "The encrypted folder is locked – the link works again once unlocked")}">${tr("složka je zamčená", "folder is locked")}</span>`
    : x.expired ? `<span class="badge warn">${tr("vypršel", "expired")}</span>`
    : x.used_up ? `<span class="badge warn">${tr("vyčerpán", "used up")}</span>`
    : !x.enabled ? `<span class="badge">${tr("vypnutý", "off")}</span>` : `<span class="badge ok">${tr("platí", "active")}</span>`;
  const stats = x => x.kind === "up"
    ? `${x.up_files} ${en ? (x.up_files === 1 ? "file" : "files") : x.up_files === 1 ? "soubor" : x.up_files >= 2 && x.up_files <= 4 ? "soubory" : "souborů"} · ${bytes(x.up_bytes)}${x.max_total ? " / " + bytes(x.max_total) : ""}`
    + (x.av_hits ? ` · <span class="badge bad">${tr("viry zachyceny", "viruses caught")}: ${x.av_hits}</span>` : "")
    : `${tr("staženo", "downloaded")} ${x.dl}×${x.max_dl ? " / " + x.max_dl : ""}`;
  const links = [...d.links].sort((a, b) => b.created - a.created);
  main().innerHTML = `<div class="row"><div><h1>${tr("Odkazy ke sdílení", "Share links")}</h1><p class="sub">${tr("Pošli soubor nebo složku odkazem komukoli – nebo si nech poslat soubory do schránky", "Send a file or folder to anyone with a link – or let people send files into a drop box")}</p></div><span class="spacer"></span>
      <a class="btn primary" href="#files">${ic("link", "sm")} ${tr("Nový odkaz…", "New link…")}</a></div>
    ${d.server ? "" : `<div class="notice bad">${tr("Služba odkazů neběží – odkazy se neotevřou. Zkus NAS restartovat.", "The link service is not running – links won't open. Try restarting the NAS.")}</div>`}
    <div class="card block"><div class="row"><h2 style="margin:0">${ic("cloud", "sm")} ${tr("Odkazy z internetu", "Links from the internet")}</h2><span class="spacer"></span>
      ${f.running ? `<label class="check"><input type="checkbox" id="lkFunnel" ${f.on ? "checked" : ""}> ${tr("zapnuto", "on")}</label>` : ""}</div>
      <p class="muted" id="lkFunnelTxt">${!f.installed || !f.running
        ? tr("Bez toho odkazy fungují jen v domácí síti. Pro odkazy odkudkoli nejdřív zapni <a href=\"#settings\">Vzdálený přístup (Tailscale)</a> – použije se tvůj vlastní účet Tailscale (Funnel), nic nejde přes cizí server.",
          "Without it, links only work in the home network. For links from anywhere, first turn on <a href=\"#settings\">Remote access (Tailscale)</a> – your own Tailscale account is used (Funnel), nothing goes through someone else's server.")
        : f.on ? tr("Zapnuto – odkazy jdou otevřít odkudkoli přes", "On – links open from anywhere via") + ` <code data-noi18n>${esc(f.base)}</code>. ${tr("Z internetu je vidět jen stránka odkazů, ne správa NASu ani sdílené složky.", "Only the link pages are visible from the internet, not the NAS admin or shared folders.")}`
        : tr("Vypnuto – odkazy fungují jen v domácí síti. Po zapnutí jdou otevřít odkudkoli (přes Tailscale Funnel tvého účtu); z internetu je vidět jen stránka odkazů, ne správa NASu.",
          "Off – links only work in the home network. Once on, they open from anywhere (via your account's Tailscale Funnel); only the link pages are visible from the internet, not the NAS admin.")}</p>
      <div id="lkFunnelMsg"></div></div>
    <div class="card block"><div class="row"><h2 style="margin:0">${ic("shield", "sm")} ${tr("Antivirus pro schránky", "Antivirus for drop boxes")}</h2><span class="spacer"></span>
      <label class="check"><input type="checkbox" id="lkAv" ${av.on ? "checked" : ""} ${av.installing ? "disabled" : ""}> ${tr("zapnuto", "on")}</label></div>
      <p class="muted">${!av.on
        ? tr("Vypnuto. Po zapnutí se každý soubor přijatý do schránky zkontroluje antivirem (ClamAV); soubor s virem se zahodí, odesílatel uvidí chybu a tobě přijde upozornění. Antivirus se při prvním zapnutí doinstaluje a stáhne databázi virů (pár minut, asi 1–1,5 GB paměti).",
          "Off. Once on, every file received into a drop box is checked with an antivirus (ClamAV); an infected file is discarded, the sender sees an error and you get a notification. The antivirus is installed on first use and downloads the virus database (a few minutes, about 1–1.5 GB of memory).")
        : av.installing ? `⏳ ${tr("Instaluji antivirus a stahuji databázi virů – může to trvat několik minut…", "Installing the antivirus and downloading the virus database – this can take a few minutes…")}`
        : av.ready ? `<span class="badge ok">${tr("kontroluje", "checking")}</span> ${tr("Přijaté soubory se kontrolují antivirem ClamAV.", "Received files are checked with ClamAV.")} ${av.db ? tr("Databáze virů z", "Virus database from") + " " + dt(av.db) + " " + tr("(aktualizuje se sama).", "(updates itself).") : ""} ${tr("Soubory nad 2 GB se nekontrolují.", "Files over 2 GB are not checked.")}`
        : `<span class="badge warn">${tr("neběží", "not running")}</span> ${tr("Antivirus je zapnutý, ale neběží – soubory se přijímají bez kontroly (v upozornění to uvidíš). Zkus ho vypnout a znovu zapnout.", "The antivirus is on but not running – files are accepted unchecked (the notification says so). Try turning it off and on again.")}${av.log ? `<pre class="log" style="max-height:160px;overflow:auto">${esc(av.log)}</pre>` : ""}`}</p></div>
    <div class="card block">${links.length ? `<div class="table-wrap"><table><thead><tr><th>${tr("Název", "Name")}</th><th>${tr("Složka / soubor", "Folder / file")}</th><th>${tr("Stav", "Status")}</th><th>${tr("Využití", "Usage")}</th><th>${tr("Platí do", "Valid until")}</th><th></th></tr></thead><tbody>
      ${links.map(x => `<tr data-id="${esc(x.id)}"><td>${ic(x.kind === "up" ? "inbox" : "link", "sm")} <b data-noi18n>${esc(x.name)}</b>${x.has_pw ? ` ${ic("lock", "sm")}` : ""}<div class="muted" style="font-size:12px">${x.kind === "up" ? tr("schránka pro příjem", "drop box") : tr("ke stažení", "download")}</div></td>
        <td data-noi18n class="muted">${esc(x.path)}</td><td>${state(x)}</td><td>${stats(x)}</td><td>${x.exp ? dt(x.exp) : tr("bez omezení", "no limit")}</td>
        <td style="white-space:nowrap"><button class="btn sm" data-show>${tr("Odkaz", "Link")}</button>
          <button class="btn sm" data-tog>${x.enabled ? tr("Vypnout", "Turn off") : tr("Zapnout", "Turn on")}</button>
          <button class="btn sm danger" data-del>${tr("Zrušit", "Delete")}</button></td></tr>`).join("")}
      </tbody></table></div>` : emptyArt("link", `<p><b>${tr("Zatím žádné odkazy", "No links yet")}</b></p><p class="muted">${tr("Odkaz vytvoříš v <a href=\"#files\">Prohlížeči souborů</a>: vyber soubor nebo složku a klikni na <b>Sdílet odkazem</b>.", "Create a link in the <a href=\"#files\">File browser</a>: select a file or folder and click <b>Share with a link</b>.")}</p>`)}</div>
    <details class="card block help"><summary><h2 style="display:inline">${tr("Jak odkazy fungují", "How links work")}</h2></summary><div class="help-grid">
      <div><h3>${tr("Odkaz ke stažení", "Download link")}</h3><p>${tr("Příjemce otevře odkaz v prohlížeči a soubor stáhne – u složky ji může procházet a stáhnout celou jako ZIP. Nepotřebuje účet ani aplikaci. Do NASu nic nezapíše.", "The recipient opens the link in a browser and downloads the file – a folder can be browsed and downloaded as a ZIP. No account or app needed. They can't write anything to the NAS.")}</p></div>
      <div><h3>${tr("Schránka pro příjem", "Drop box")}</h3><p>${tr("Kdo má odkaz, pošle soubory přetažením do stránky. Uloží se do zvolené složky; stejné jméno se nepřepíše (uloží se jako „název (2)“). Obsah složky odesílatel nevidí. Po příjmu přijde upozornění.", "Anyone with the link drops files onto the page. They are saved to the chosen folder; a same-named file is never overwritten (saved as “name (2)”). The sender can't see the folder content. You get a notification after each upload.")}</p></div>
      <div><h3>${tr("Bezpečnost", "Security")}</h3><p>${tr("Odkaz obsahuje dlouhý náhodný kód – kdo ho nezná, nic neuvidí. Pro citlivá data nastav heslo a krátkou platnost. Odkaz můžeš kdykoli vypnout nebo zrušit. Hlídač ransomwaru hlídá i schránky.", "A link contains a long random code – without it nothing is visible. For sensitive data set a password and a short validity. You can turn off or delete a link at any time. The ransomware guard watches drop boxes too.")}</p></div>
      <div><h3>${tr("Odkud odkaz funguje", "Where the link works")}</h3><p>${tr("V domácí síti vždy. Z internetu jen se zapnutými „Odkazy z internetu“ – jde to přes tvůj vlastní účet Tailscale (Funnel), ne přes cizí server.", "Always in the home network. From the internet only with “Links from the internet” on – via your own Tailscale account (Funnel), not via someone else's server.")}</p></div>
    </div></details>`;
  const byId = id => d.links.find(x => x.id === id);
  $$("[data-show]").forEach(b => b.onclick = () => linkShow(byId(b.closest("tr").dataset.id), d));
  $$("[data-tog]").forEach(b => b.onclick = () => { const x = byId(b.closest("tr").dataset.id);
    act(() => api("/api/links/" + x.id, { method: "POST", body: { enabled: !x.enabled } }), x.enabled ? tr("Odkaz vypnut", "Link turned off") : tr("Odkaz zapnut", "Link turned on")); });
  $$("[data-del]").forEach(b => b.onclick = () => { const x = byId(b.closest("tr").dataset.id);
    confirmBox(tr("Zrušit odkaz?", "Delete the link?"), tr(`Odkaz „${esc(x.name)}“ přestane fungovat. Soubory na NASu zůstanou.`, `The link “${esc(x.name)}” stops working. Files on the NAS stay.`), tr("Zrušit odkaz", "Delete link"),
      () => api("/api/links/" + x.id, { method: "DELETE" })); });
  $("#lkAv").onchange = e => act(() => api("/api/links/av", { method: "POST", body: { on: e.target.checked } }),
    e.target.checked ? tr("Antivirus se zapíná…", "Antivirus is switching on…") : tr("Antivirus vypnut", "Antivirus off"));
  if (av.installing) { const nav = NAV; setTimeout(() => { if (nav === NAV && page === "links") render(true); }, 5000); }
  const fu = $("#lkFunnel");
  if (fu) fu.onchange = async () => {
    fu.disabled = true; $("#lkFunnelMsg").innerHTML = "";
    try {
      const r = await api("/api/links/funnel", { method: "POST", body: { on: fu.checked } });
      if (fu.checked && !r.on) {
        $("#lkFunnelMsg").innerHTML = `<div class="notice">${r.enable_url
          ? tr("Tailscale potřebuje Funnel povolit ve tvém účtu – otevři", "Tailscale needs Funnel enabled in your account – open") + ` <a href="${esc(r.enable_url)}" target="_blank" rel="noopener">${esc(r.enable_url)}</a>, ${tr("povol ho a přepínač zapni znovu.", "enable it and switch it on again.")}`
          : tr("Funnel se nezapnul.", "Funnel did not switch on.") + (r.msg ? ` <code>${esc(r.msg)}</code>` : "")}</div>`;
        fu.checked = false;
      } else { toast(r.on ? tr("Odkazy z internetu zapnuty", "Links from the internet on") : tr("Odkazy z internetu vypnuty", "Links from the internet off")); render(); return; }
    } catch (e) { toast(e.message, true); fu.checked = !fu.checked; }
    fu.disabled = false;
  };
};
