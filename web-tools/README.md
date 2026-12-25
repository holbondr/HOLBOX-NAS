# Nástroje pro web Holbox NAS (https://holbox.cz)

- `deploy_web.sh` – nahraje `../web/` do LXC 112 (nginx 127.0.0.1:8088 za tunelem cloudflared).
- Screenshoty (jen čtení, citlivé údaje zakryté):
  1. `mkcookie.py` zkopírovat na NAS a spustit → vypíše dočasnou relaci (podepsanou tajemstvím NASu), uložit do `cookie-<ip>` a po focení SMAZAT.
  2. `python3 proxy.py <ip-NASu> <port> cookie-<ip> [en] [cesta/k/app/static/i18n.js]` – pouští jen GET, vkládá `mask.js`
     (e-mail, jméno chatu, bot, MAC, otisk CA, IP → 192.168.1.x, název NASu → holbox, hesla, POZICE→BAY v EN), volitelně vynutí angličtinu
     a servíruje lokální app.js/i18n.js (náhled neinstalované verze).
  3. `google-chrome --headless=new --window-size=1440,900 --virtual-time-budget=9000 --screenshot=x.png "http://127.0.0.1:<port>/?lang=cs#overview"`
  4. `convert x.png -quality 82 ../web/img[/en]/x.webp`

## Kontrola před vydáním (od 1.43.0)
- `packaging/build_deb.sh` sám zkontroluje syntaxi všech částí webu a spustí `packaging/check_helper_cmds.py`
  (každé volání run()/sh() v app/archaweb/ musí projít pojistkou helper.py check_cmd – jinak se balík nesestaví).
- `web-tools/uzivtest.py [--uklid] [část …]` – uživatelský test na testovacím NASu (účty, šifrování, odkazy, koš, snapshoty, FTP, iSCSI, zálohy, obnova nastavení, 2FA); po sobě uklidí. Spouští ho i predvydani.sh.
- `web-tools/predvydani.sh [root@test-NAS] [deb]` – na testovacím NASu (VM 107, adresa ARCHA_TEST_HOST v ~/.config/archa-build.env)
  nainstaluje balíček, spustí `updguard.py check` a `sweep_api.py` (všechny GET stránky jako webový uživatel archa
  + zkušební zápis: složka, snapshot, uživatel – vytvoří a smaže). Až když projde, `packaging/publish.sh`.

## Struktura webu (od 1.43.0)
`app/mininas.py` = jen start a statické soubory; kód je v `app/archaweb/`: core (konfigurace, pomocník, přihlášení, 2FA),
setup (průvodce, tovární nastavení), hw (UPS, napájení, uspávání disků), notify (Telegram, e-mail, upozornění), settings (záloha
nastavení), audit, shares (složky, sdílení, koš, snapshoty, soubory), cloud (zprávy autorovi, statistika), system (logy, síť,
HTTPS, aktualizace), monitor (Přehled), storage (pooly, disky, SMART), users, apps (iSCSI, Home Assistant), backups.
Vzájemné importy mezi částmi jsou na konci souborů (části se volají navzájem); nahoře jen z core.
