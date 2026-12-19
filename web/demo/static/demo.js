// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Ondrej Holba
// Holbox NAS – ukázka na webu (holbox.cz/demo/): místo serveru NASu odpovídá z nahraných dat (web-tools/rec_demo.py).
// Nic se neukládá – každá změna skončí hláškou „Toto je ukázka“. Sestavuje web-tools/make_demo.py.
(function () {
  "use strict";
  const realFetch = window.fetch.bind(window);
  const LS = (k, v) => { try { return v === undefined ? localStorage.getItem(k) : localStorage.setItem(k, v); } catch { return null; } };
  let lang = LS("holbox-demo-lang") || LS("holbox-lang") || (/^(cs|sk)\b/i.test(navigator.language || "") ? "cs" : "en");
  if (lang !== "cs" && lang !== "en") lang = "cs";
  LS("mininas-lang", lang);                                   // rozhraní čte jazyk odtud ještě před prvním dotazem
  const DATA = {};
  const load = l => DATA[l] || (DATA[l] = realFetch(`data-${l}.json?v=${window.HOLBOX_DEMO_VER || ""}`).then(r => r.json()));
  load(lang);
  const res = (o, status = 200) => new Response(JSON.stringify(o), { status, headers: { "Content-Type": "application/json" } });
  const msg = () => lang === "en" ? "This is a demo – nothing can be changed here. Install Holbox to try it for real."
                                  : "Toto je ukázka – nic se tu nedá změnit. Holbox si nainstaluj a vyzkoušej naostro.";
  let disks = null;
  function activity(d) {                                      // LED disků: náhodná aktivita jako na živém NASu
    if (!disks) disks = ((d["/api/storage"] || {}).disks || []).filter(x => x.pool || x.system).map(x => x.path);
    const busy = Math.random() < .6, out = {};
    disks.forEach(p => {
      const on = busy && Math.random() < .75;
      out[p] = { r: on ? Math.random() * 4e7 : 0, w: on && Math.random() < .5 ? Math.random() * 2e7 : 0 };
    });
    return out;
  }
  window.fetch = async function (input, init) {
    init = init || {};
    const url = new URL(typeof input === "string" ? input : input.url, location.href);
    if (url.origin !== location.origin || !url.pathname.startsWith("/api/")) return realFetch(input, init);
    const method = (init.method || (typeof input !== "string" && input.method) || "GET").toUpperCase();
    const p = url.pathname;
    if (method !== "GET") {
      if (p === "/api/lang") {
        try { lang = JSON.parse(init.body || "{}").lang === "en" ? "en" : "cs"; } catch { }
        LS("holbox-demo-lang", lang); LS("holbox-lang", lang);
        return res({ ok: true });
      }
      if (p === "/api/login") return res({ ok: true });
      if (p === "/api/logout") return res({ ok: true });
      return res({ error: msg() }, 403);
    }
    const d = await load(lang);
    let v = d[p + url.search];
    if (v === undefined) v = d[p];
    if (p === "/api/disks/activity") v = activity(d);
    if (p === "/api/me" && v) v = Object.assign({}, v, { lang, user: "admin", setup: null });
    if (v === undefined) return res({ error: lang === "en" ? "Not available in the demo" : "V ukázce není k dispozici" }, 404);
    return res(v);
  };
  // konzole virtuálního počítače: v ukázce není co připojit – otevře se snímek konzole z webu
  const wOpen = window.open.bind(window);
  window.open = (u, ...r) => {
    if (typeof u === "string" && u.indexOf("konzole.html") >= 0)
      return wOpen(lang === "en" ? "../img/en/konzole.webp" : "../img/konzole.webp", "_blank", "noopener");
    return wOpen(u, ...r);
  };
  // odkazy na stažení (certifikát, export…) v ukázce nic nestáhnou
  document.addEventListener("click", e => {
    const a = e.target.closest && e.target.closest("a[href^='/api/']");
    if (a && a.getAttribute("href").startsWith("/api/protokol/file/")) {   // servisní protokol: ukázkové PDF
      e.preventDefault(); e.stopPropagation();
      window.open(`ukazka-protokol-${(typeof LANG !== "undefined" && LANG === "en") ? "en" : "cs"}.pdf`, "_blank", "noopener");
      return;
    }
    if (a) { e.preventDefault(); e.stopPropagation(); if (typeof toast === "function") toast(msg(), true); }
  }, true);
  // štítek „Ukázka“ – vždy vidět, odkaz zpět na web
  document.addEventListener("DOMContentLoaded", () => {
    const b = document.createElement("a");
    b.id = "demoBadge";
    b.href = lang === "en" ? "/en/" : "/";
    b.setAttribute("data-noi18n", "");
    b.innerHTML = lang === "en" ? "<b>DEMO</b> nothing is saved · back to holbox.cz" : "<b>UKÁZKA</b> nic se neukládá · zpět na holbox.cz";
    document.body.append(b);
  });
})();
