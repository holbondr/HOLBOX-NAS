// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Ondrej Holba
// Holbox NAS – pojistka konzole: když se modul konzole (noVNC, desítky souborů) nenačte (přerušené spojení, změna
// certifikátu…), stránka se jednou sama obnoví; podruhé jen řekne, co dělat. Bez inline skriptů (CSP).
setTimeout(function () {
  if (window.__konzoleOk) return;
  var key = "holbox-konzole-reload";
  if (!sessionStorage.getItem(key)) { sessionStorage.setItem(key, "1"); location.reload(); return; }
  var en = new URLSearchParams(location.search).get("lang") === "en";
  var m = document.getElementById("msg");
  if (m) m.textContent = en ? "The console did not load. Reload the page (F5); if it keeps happening, sign in to the Holbox admin again."
    : "Konzole se nenačetla. Obnov stránku (F5); když se to opakuje, přihlas se znovu do správy Holboxu.";
}, 8000);
