# Holbox – várka oprav pro příští vydání

Nové položky přidávat sem, vydat až na „vydej“.

# Vydáno v 1.73.1 (30. 12. 2026) – nálezy z důkladného testu 1.73.0
Podrobnosti ZAZNAM_2026-12-30_test_1.73.0.md. Kontrola prošla na VM 107 (145/145), ESXi vynecháno (změny se netýkají HW, disků ani startu). ISO zůstává 1.72.7.
1. ZIP složky (prohlížeč souborů, odkaz, záloha) se přerušil, když v ní byl soubor s datem před rokem 1980.
2. Soubor s názvem v jiném kódování (starý FTP program, stará Windows): nešla otevřít stránka odkazu, ZIP, stažení, náhled, přejmenování, smazání, obnova ze snapshotu.
3. Odkazy: nepřečtené tělo požadavku se vyložilo jako další požadavek (týká se hlavně odkazů přes internet).
4. Odkazy: limit pokusů o heslo z jedné adresy šel obejít podvrženou hlavičkou X-Real-IP (celkový limit 50 na odkaz platil).
5. Odkaz s omezeným počtem stažení: přerušené stahování už nešlo dokončit.
6. Schránka: souběžným nahráváním šel překročit celkový limit.
7. Drobnosti odkazů: nečitelný soubor a nesmyslná hlavička shodily spojení místo chybové stránky.

# VYDÁNO 1.73.0 (27. 12. 2026)
FTP bez hesla (anonymní) u jednotlivých sdílených složek, výchozí vypnuto; popis složky ISO v angličtině. ISO zůstává 1.72.7.

# Vydáno v 1.72.7 (25. 12. 2026) – rychlejší Přehled
Podrobnosti ZAZNAM_2026-12-25_cista_instalace_obnova_1.72.7.md. Kontrola prošla na VM 107 (126/126), čistá instalace a obnova na VM 110, ESXi vynecháno (změny se netýkají HW, disků ani startu).
1. Názvy virtuálních počítačů pro Přehled se berou jen z nastavení (`pc titles`), ne z úplného stavu strojů: první načtení 5,4 → 1,2 s.
2. FTP a DLNA: `systemctl enable` jen u vypnuté služby (jinak pokaždé znovu načte všechny služby, 1–2 s); stav služeb jedním dotazem a na 5 s v mezipaměti. Přehled při ukládání 2,5 → 0,7–0,9 s.

# Vydáno v 1.72.6 (25. 12. 2026) – nálezy ze 3. kola uživatelského testu
Podrobnosti ZAZNAM_2026-12-25_uzivatelsky_test_3_1.72.5.md. Kontrola prošla na VM 107, ESXi vynecháno (změny se netýkají HW, disků ani startu).
1. Dvoufázové ověření nešlo vždy zapnout („začni znovu – naskenuj QR kód“): cookie z pomalejšího požadavku přepsala novější. Nový klíč je teď na serveru a cookie se neposílá s každou odpovědí.
2. Odkaz ke sdílení na zamčenou šifrovanou složku: příjemce viděl „Složka je prázdná“ → „Soubory teď nejsou dostupné“; ve správě štítek „složka je zamčená“.
3. Prohlížeč souborů: zamčená složka vypadala prázdná → vysvětlení s odkazem na Složky.
4. Plán vypínání: mezi vypnutím a zapnutím aspoň 10 minut (jinak by NAS zůstal vypnutý do dalšího dne).
5. Síť: odmítne se adresa, kterou NAS mít nemůže (127.x, multicast…).
6. Po změně hesla šifrované složky hlásilo okno „Šifrovaná složka vytvořena“ → „Heslo složky změněno“.
7. Obnova nastavení zahazovala u sdílení volbu DLNA a oprávnění z domény (našla nová sada `web-tools/uzivtest.py`).
8. Existující název složky končil anglickou chybou ZFS.
9. Drobnosti: mezera pod kartou Vzhled, uříznuté „up to date“ na dlaždici (EN), nesmyslné číslo u odkazu.

# Vydáno v 1.72.5 (24. 12. 2026) – nálezy z 2. kola uživatelského testu (disky, pooly, zálohy)
- Podrobnosti ZAZNAM_2026-12-24_uzivatelsky_test_2_disky_zalohy.md, text v CHANGELOG. Kontrola prošla na VM 107 i na ESXi (tam aktualizace z 1.71.0).

# Vydáno v 1.72.4 (24. 12. 2026) – nálezy z uživatelského testu
- Podrobnosti ZAZNAM_2026-12-24_uzivatelsky_test_1.72.3.md, text v CHANGELOG. ESXi vynecháno (změny se netýkají HW, disků ani startu).
- Nevyřešeno (jen pomalost): stránka Aplikace se s běžícím Immichem načítá asi 3 s (dotaz na Docker uvnitř VM).

# Vydáno v 1.72.2 (23. 12. 2026)

## 1. Dvě sdílení na stejnou složku – upozornit (23. 12., dotaz zákazníka) – HOTOVO
- **Hotovo:** upozornění v okně sdílení (nové i Upravit, cs+en), POZOR v diagnostice, `api_dataset_create` odmítne název existujícího neprázdného adresáře/souboru (ověřeno na VM 107, že jinak soubory zakryje). FTP se dvěma sdíleními na jednu cestu i po oddělení funguje správně (přihlášení přes FTPS).
- Zákazník založil 4 sdílení s různými přístupy, všechna na `pool1/FTP`, a čekal oddělené složky. Holbox to dovolí bez upozornění.
- UI (`04-slozky.js` shareDialog): když už je vybraná složka sdílená, upozornit „Tuto složku už sdílí X – obě sdílení ukážou stejné soubory“ a nabídnout novou složku.
- Diagnostika (`diag.py` _sec_shares): hlásí jen vnoření; doplnit POZOR i pro více sdílení se stejným datasetem.
- Prověřit: `api_dataset_create` nekontroluje, zda v nadřazené složce už není obyčejný adresář stejného jména – ZFS by se mohl připojit přes něj a soubory skrýt.
- Prověřit: `ftp.py` generuje pro stejnou cestu víc bloků <Directory> s různým AllowUser.

# Vydáno v 1.72.1 (23. 12. 2026) – položky 0, 0b, 0c níže (názvy složek v diagnostice zatím ponechány)

## 0. ⓘ about.json – doplněno po vydání 1.72.0 (21. 12.)
- Položka „Vypnutí a restart: běžící virtuální stroje … průběh“ přidána do `app/about.json` až po publikaci 1.72.0 → vyjde s příštím vydáním.

## 0b. Text vypínací stránky (uživatel 21. 12.)
- „Za chvíli můžeš NAS odpojit ze zásuvky. Zapneš ho tlačítkem na skříni.“ → **„Za chvíli můžeš NAS odpojit. Zapneš ho opět tlačítkem.“** (`06-system.js` powerWait + `i18n.js` EN „Turn it back on with its power button.“). Hotovo v kódu, nevydáno.

## 0c. Diagnostika: část „Sdílené složky“ (uživatel 23. 12., po dotazu zákazníka na FTP)
- `app/archaweb/diag.py` `_sec_shares()`: každá sdílená složka (dataset, cesta, SMB/NFS, příznaky, přístup, kvóta složky i uživatelů), **varování na vnořené sdílené složky** („POZOR: X leží uvnitř Y…“), skupiny jako `<skupina-N>`, skutečný přístup uživatelů přes SMB a přes FTP/SFTP (z `ftp status`), uživatelé bez otisku hesla. Uživatelé skryje `redact` jako `<uživatel-N>` (stejné číslo v celém textu).
- Test VM 107 jako archa (dočasná kopie /opt/mininas, dočasná vnořená složka Petrovo v Tajne – uklizeno): výstup OK, varování na vnoření se ukáže.
- Při vydání: CHANGELOG CZ/EN, about.json, **web soukromi.html + en/privacy.html** (řádek Diagnostika: + nastavení sdílených složek; datum v „Platí od…“), deploy_web.
- Otevřené: názvy složek zatím zůstávají (jako dosud první úroveň) – čeká na rozhodnutí uživatele, zda je nahradit `<složka-N>`.
- Navazující nápad (nevyřízeno): upozornění v UI při vnořené sdílené složce s jiným přístupem + FTP `<Directory>` DenyAll vnořené složky pro uživatele bez přístupu.

# Vydáno v 1.72.0 (21. 12. 2026) – položky 1 a 2 níže

## 1. Aplikace: jednotný stav „VYPNUTO“ – zapsáno 21. 12. 2026
- **Nález (uživatel, snímek Aplikace):** Home Assistant ukazoval „VYPNUTÝ“, Windows 11 „VYPNUTO“, aplikace Docker (Immich/Syncthing) „ZASTAVENÁ“.
- **Oprava (hotovo v kódu, nevydáno):** `static/js/12-aplikace.js` ř. 50 (HA), 57 a 143 (Docker aplikace) → `vypnuto` / `VYPNUTO` (EN „off“/„OFF“), stejně jako počítače (`16-pocitace.js:45`).
- **Test:** VM 107 – stránka Aplikace s vypnutým HA / aplikací, EN přepnutí.

## 2. NÁPAD (nová funkce, uživatel si přál 21. 12.) – průběh vypínání VM na stránce vypnutí
- Při vypnutí / restartu Holboxu ukázat na vypínací stránce seznam běžících VM (Home Assistant, Windows 11, VM aplikací) a průběh: „vypíná se… → vypnuto (11 s)“, příp. „nereaguje – za X s natvrdo“.
- Ověřeno 21. 12. na .192, že vypínání je řádné: HA – Core „finish process exit code 0“ za 2–3 s, celé VM 11 s; Win11 – EventLog 6006 (řádné), žádné 6008/41, 13 s. Win11 má zapnutý Rychlý start (HiberbootEnabled=1) → „vypnutí“ = hybridní hibernace (v pořádku).
- Návrh řešení: Holbox při kliknutí na Vypnout nejdřív sám zastaví VM (`vm.py stop`, paralelně) a hlásí stav přes API, které stránka vypínání dotazuje; teprve pak `op_power`. Bez běžících VM beze změny.
- **Hotovo (1.72.0, uživatel: „ano udělej a vydej“ + „s progress barem“):** `vm.py host-power <act>` (z `op_power` přes systemd-run archa-nas-power) – souběžně `systemctl stop archa-vm@*`, průběh `/run/archa-nas-power.json`; web `GET /api/power/progress`; `06-system.js powerVms()` – celkový pruh + pruh u každé VM, stránka se při restartu nenačte předčasně (`pwVmsBusy`). Test VM 107: aplikace 8 s, Alpine natvrdo po 2 min, pak reboot; snímek stránky OK.

# Vydáno v 1.71.9 (21. 12. 2026)

## Úklid pořadí šuplíků disků (`disk_order`) – zapsáno 21. 12. 2026
- **Nález:** na .192 má `/etc/mininas/config.json` → `disk_order` 66 položek, připojených disků je 13
  (14–46 klíče `a7c4…` = zkušební virtuální disky z `archa-testdisky`, 47–66 čísla `4000`…`46000` – zbytky testů).
- **Dopad:** žádný funkční – číslo šuplíku (`slot`) se počítá jen z připojených disků (`storage.py` disk_info), seznam má strop 256.
  `storage.py:786` hledá klíč jako podřetězec by-id (len ≥ 6) → staré dlouhé klíče by teoreticky mohly kolidovat, proto uklidit.
- **Návrh:** při uložení pořadí (`api_disk_order`) a/nebo při startu ponechat v `disk_order` jen klíče disků, které jsou připojené
  NEBO patří do některého poolu (i vyjmutý disk poolu musí pozici zachovat – kvůli „nový disk ve stejné šachtě“ a upozorněním).
  Totéž zvážit u `disk_pos`.
- **Test:** VM 107 (přidat/odebrat virtuální disk, pořadí zůstane), .192 po aktualizaci – pozice 1–9 beze změny.
- **Hotovo (1.71.9):** `storage.prune_disk_slots()` z `disk_info()` nejvýš 1×/h; drží disky připojené, v `zpool status -P` (i vyjmuté) nebo viděné ≤ 90 dní (`disk_seen` po dnech). VM 107: 3 podvržené položky zmizely, `disk_seen` zapsán, config.json zůstal archa:archa; predvydani OK; ESXi vynecháno (malá změna). Publish + R2, zdroje, web 1.71.9, git v1.71.9 (dílna + GitHub). Po aktualizaci .192 ověřit: pozice 1–9 stejné, disk_order ~13 položek.

# Vydáno v 1.71.8 (21. 12. 2026)

## 1. UPS: planý poplach „nelze se spojit s UPS“ po zapnutí (zapsáno 21. 12. 2026)
- **Příznak:** po zapnutí .192 (21. 12. 17:14) přišla zpráva na Telegram, že se Holbox nemůže spojit s UPS.
- **Příčina:** `nut-monitor` startuje dřív, než je síť nahoře → 17:14:10 „Network is unreachable“ / „No route to host“
  k `eaton@192.168.30.211:3493` (secondary) → notifikace přes `/opt/mininas/ups.py notify`.
  Za 23 s (17:14:33) „Communications … established“. UPS i PVE byly v pořádku.
- **Návrh opravy:**
  - drop-in pro `nut-monitor.service`: `After=network-online.target`, `Wants=network-online.target`;
  - a/nebo v `ups.py notify`: ztrátu spojení (COMMBAD/NOCOMM) hlásit až když trvá > 60 s
    (a v prvních ~2 min po startu systému vůbec), návrat spojení po potlačeném hlášení nehlásit.
- **Test:** VM 107 se síťovým UPS (vypnout síť při startu) + restart .192; ověřit, že skutečný výpadek spojení se hlásí dál.

- **Skutečná příčina (zjištěno při opravě):** zpoždění 5 min už v `ups.py` bylo, ale NUT pošle NOCOMM („UPS … is unavailable“)
  hned ~8 s po COMMBAD, ne až po NOCOMMWARNTIME; pak NOCOMM opakuje každých NOCOMMWARNTIME (ověřeno na VM 107 s nedostupným
  serverem a NOCOMMWARNTIME 60: COMMBAD 17:31:17, NOCOMM 17:31:25, 17:32:29, 17:33:34). Na .192 se to stalo 21. 12. ve 12:01 i 17:14.
- **Oprava (1.71.8):** `notify()` NOCOMM varuje až když spojení chybí ≥ `COMM_GRACE` = 240 s (počítáno nejdřív od startu systému);
  dřívější NOCOMM jen zapíše `commlost`. Varování tak přijde při dalším opakování (~5 min). COMMOK beze změny („obnoveno“ jen po varování).
- Test VM 107 (4 případy OK), predvydani OK, publish + R2, zdroje 1.71.8/ISO 1.71.4, web verze 1.71.8, git v1.71.8 (dílna + GitHub).
  ESXi vynecháno (malá oprava bez vlivu na hardware/instalaci). .192 neaktualizováno – uživatel klikne sám.
