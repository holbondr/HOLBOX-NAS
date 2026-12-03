// NÁHLED – připojení Holboxu do domény Active Directory (jen ukázka, nic nedělá)
(() => {
  let stav = "pripojeno";
  const pill = (t, k) => `<span class="badge ${k}">${t}</span>`;
  pages.domena = async () => {
    const prep = `<div class="row" style="margin:-4px 0 14px;gap:8px"><span class="muted">Náhled stavu:</span>
      <button class="btn sm ${stav === "ne" ? "primary" : ""}" data-st="ne">Nepřipojeno</button>
      <button class="btn sm ${stav === "pripojeno" ? "primary" : ""}" data-st="pripojeno">Připojeno</button></div>`;
    const join = `
      <div class="grid wide">
      <div class="card"><h2>Připojit Holbox do domény</h2>
        <p class="muted">Holbox se stane členem domény – lidé se do sdílených složek přihlásí svým firemním jménem a heslem a oprávnění nastavíš firemním skupinám.</p>
        <div class="form-grid">
          <label class="full">Název domény<input value="firma.local"></label>
          <label>Účet správce domény<input value="Administrator"></label>
          <label>Heslo<input type="password" value="xxxxxxxxxx"></label>
          <label>Název Holboxu v doméně<input value="HOLBOX"></label>
          <label>Organizační jednotka <span class="muted">(nepovinné)</span><input placeholder="výchozí – Computers"></label>
          <div class="full"><button class="btn primary">Připojit do domény</button></div>
        </div></div>
      <div class="card"><h2>Kontrola před připojením</h2>
        <dl class="kv">
          <dt>Řadič domény</dt><dd>${pill("nalezen", "ok")} dc01.firma.local</dd>
          <dt>DNS</dt><dd>${pill("v pořádku", "ok")} Holbox se ptá řadiče</dd>
          <dt>Čas</dt><dd>${pill("v pořádku", "ok")} rozdíl 0,4 s</dd>
          <dt>Název HOLBOX</dt><dd>${pill("volný", "ok")}</dd>
        </dl>
        <div class="notice info" style="margin-top:12px">Místní uživatelé Holboxu zůstanou – můžeš je dál používat vedle doménových. Účet správce domény se nikam neukládá.</div></div>
      </div>`;
    const conn = `
      <div class="card"><div class="card-head"><h2>Doména FIRMA.LOCAL</h2>${pill("připojeno", "ok")}</div>
        <div class="grid wide" style="margin-top:6px">
          <dl class="kv"><dt>Řadič</dt><dd>dc01.firma.local (záložní dc02)</dd><dt>Holbox v doméně</dt><dd>HOLBOX</dd>
            <dt>Poslední ověření</dt><dd>před 2 min</dd><dt>Čas</dt><dd>synchronizován s řadičem</dd></dl>
          <dl class="kv"><dt>Uživatelé z domény</dt><dd><b>48</b></dd><dt>Skupiny z domény</dt><dd><b>12</b></dd>
            <dt>Přihlášení teď</dt><dd>7 lidí, 9 počítačů</dd><dt>Místní uživatelé</dt><dd>2 (admin, zaloha)</dd></dl>
        </div>
        <div class="row" style="margin-top:12px"><button class="btn">Ověřit spojení</button><button class="btn">Načíst uživatele znovu</button><span class="spacer"></span><button class="btn danger">Odpojit od domény…</button></div></div>

      <div class="card"><div class="card-head"><h2>Skupiny z domény a jejich složky</h2><span class="muted">oprávnění se nastavují u sdílených složek</span></div>
        <div class="table-wrap"><table><thead><tr><th>Skupina</th><th class="num">Členů</th><th>Čtení i zápis</th><th>Jen čtení</th></tr></thead><tbody>
          <tr><td><b>FIRMA\\Účetní</b></td><td class="num">4</td><td>Faktury, Mzdy</td><td>Smlouvy</td></tr>
          <tr><td><b>FIRMA\\Obchod</b></td><td class="num">11</td><td>Nabídky, Ceníky</td><td>Faktury</td></tr>
          <tr><td><b>FIRMA\\Vedení</b></td><td class="num">3</td><td>všechny složky</td><td>–</td></tr>
          <tr><td><b>FIRMA\\Výroba</b></td><td class="num">26</td><td>Výkresy</td><td>Ceníky</td></tr>
          <tr><td><b>FIRMA\\Domain Users</b></td><td class="num">48</td><td>Společné</td><td>–</td></tr>
        </tbody></table></div></div>

      <div class="grid wide">
      <div class="card"><div class="card-head"><h2>Příklad: sdílená složka Faktury</h2>${pill("SMB", "info")}</div>
        <div class="table-wrap"><table><thead><tr><th>Kdo</th><th>Přístup</th></tr></thead><tbody>
          <tr><td>👥 FIRMA\\Účetní</td><td>${pill("čtení i zápis", "ok")}</td></tr>
          <tr><td>👥 FIRMA\\Vedení</td><td>${pill("čtení i zápis", "ok")}</td></tr>
          <tr><td>👥 FIRMA\\Obchod</td><td>${pill("jen čtení", "info")}</td></tr>
          <tr><td>👤 FIRMA\\jana.novakova</td><td>${pill("čtení i zápis", "ok")} <span class="muted">navíc, mimo skupinu</span></td></tr>
          <tr><td>👤 zaloha <span class="muted">(místní)</span></td><td>${pill("jen čtení", "info")}</td></tr>
        </tbody></table></div>
        <label style="margin-top:12px">Přidat uživatele nebo skupinu z domény<input value="ob" ></label>
        <div class="muted" style="margin-top:6px;line-height:1.8">👥 FIRMA\\<b>Ob</b>chod · 👤 FIRMA\\<b>ob</b>ruba.petr · 👤 FIRMA\\<b>ob</b>ermajer.k</div></div>
      <div class="card"><h2>Co se změní</h2>
        <ul class="muted" style="line-height:1.7;padding-left:18px;margin:0">
          <li>Ve Windows v doméně se složky otevřou <b>bez zadávání hesla</b> – stačí přihlášení do počítače.</li>
          <li>Zaměstnanec, který odejde, se zablokuje jen v doméně – přístup k Holboxu skončí sám.</li>
          <li><b>Hlídač ransomwaru</b> hlídá i doménové účty: při útoku zablokuje účet a počítač jen pro Holbox, v doméně nic nemění.</li>
          <li>Koš, snapshoty, protokol změn i FTP/SFTP fungují i pro doménové uživatele.</li>
          <li>Když řadič chvíli neběží, už přihlášení lidé pracují dál.</li>
        </ul></div>
      </div>`;
    main().innerHTML = `<h1>Doména (Active Directory)</h1><p class="sub">Firemní přihlášení do sdílených složek – Holbox jako člen domény</p>
      <div class="notice warn" style="margin-bottom:14px"><b>NÁHLED</b> – takhle by mohla vypadat funkce připojení do domény. V Holboxu zatím není, nic se tu neukládá.</div>
      ${prep}${stav === "ne" ? join : conn}`;
    $$("[data-st]").forEach(b => b.onclick = () => { stav = b.dataset.st; pages.domena(); });
  };
  addEventListener("DOMContentLoaded", () => setTimeout(() => {
    const u = document.querySelector('#side a[data-page="users"]');
    if (u) { const a = document.createElement("a"); a.dataset.page = "domena"; a.innerHTML = `<i data-ic="users"></i>Doména (AD)`; u.after(a);
      a.querySelector("i").outerHTML = u.querySelector("svg, i").outerHTML;
      a.onclick = () => go("domena"); }
    go("domena");
  }, 600));
})();
