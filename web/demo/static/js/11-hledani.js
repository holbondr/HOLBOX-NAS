// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Ondrej Holba
"use strict";
// Vyhledávání – pole v horní liště vedle verze, na telefonu v menu (a Ctrl+K / „/“): funkce a nastavení, věci v NASu (složky, sdílení, uživatelé,
// skupiny, disky, pooly, zálohy, iSCSI) a předání hledání souboru do Obnovit…
// Rejstřík SEARCH_IX: [název cs, název en, stránka, volby]. Volby: k / e = další slova cs / en, f / fe = text nadpisu
// na stránce, ke kterému se posune a zvýrazní (fe jen když se liší od tr(f)), tab = záložka Nastavení, sel = prvek
// (CSS) ke zvýraznění, click = tlačítko, které se po otevření stránky stiskne (otevře okno), fn = funkce okna.
// packaging/check_search.py při sestavení hlídá, že každá stránka z menu v rejstříku je a že stránky existují.
const SEARCH_IX = [
  // Přehled
  ["Přehled", "Overview", "overview", { k: "domů hlavní stav dashboard", e: "home status dashboard" }],
  ["Výkon – procesor, paměť, síť, disky", "Performance – CPU, memory, network, disks", "overview", { k: "cpu ram graf zatížení vytížení", e: "cpu ram chart load usage" }],
  ["Ochrana dat – co není zálohované", "Data protection – what is not backed up", "overview", { k: "nezálohované složky zálohy přehled", e: "not backed up folders" }],
  // Úložiště
  ["Úložiště a disky", "Storage & disks", "storage", { k: "disky pool šuplíky šachty hdd ssd", e: "disks pool bays hdd ssd" }],
  ["Nový pool", "New pool", "storage", { k: "vytvořit pool raid zrcadlo raidz", e: "create pool raid mirror raidz", click: "#newPool" }],
  ["Importovat pool", "Import pool", "storage", { k: "připojit pool z jiného nas starý pool", e: "attach existing pool from another nas", fn: "importDialog" }],
  ["Najdi disk (rozblikat kontrolku)", "Find disk (blink its light)", "storage", { k: "který disk blikat kontrolka led najít vytáhnout", e: "which disk blink led locate identify", f: "Disky v NASu" }],
  ["Zdraví disku (SMART)", "Disk health (SMART)", "storage", { k: "smart teplota opotřebení test disku vadný sektory", e: "smart temperature wear disk test bad sectors", f: "Disky v NASu" }],
  ["Výměna disku", "Replace disk", "storage", { k: "vyměnit vadný disk nový disk resilver", e: "swap faulty disk resilver", f: "Disky v NASu" }],
  ["Rozšířit pool / zvětšit pool", "Expand pool / grow pool", "storage", { k: "přidat disk více místa větší disky zrcadlo", e: "add disk more space bigger disks mirror", f: "Disky v NASu" }],
  ["Kontrola dat (scrub)", "Data check (scrub)", "storage", { k: "scrub kontrola integrity chyby", e: "scrub integrity errors" }],
  ["TRIM pro SSD", "TRIM for SSDs", "storage", { k: "trim ssd rychlost zápisu opotřebení", e: "trim ssd write speed wear", f: "TRIM pro SSD", fe: "TRIM for SSDs" }],
  ["Uspávání pevných disků", "Hard disk spin-down", "storage", { k: "uspat disky spánek hluk spotřeba hdd", e: "spin down sleep noise power hdd", f: "Uspávání pevných disků" }],
  ["Zamknout pozice disků", "Lock disk positions", "storage", { k: "pořadí disků přesunout šuplíky zámek", e: "disk order drag bays lock", f: "Disky v NASu" }],
  ["Složky (datasety)", "Folders (datasets)", "datasets", { k: "dataset složka kvóta komprese", e: "dataset folder quota compression" }],
  ["Nová složka", "New folder", "datasets", { k: "vytvořit složku dataset", e: "create folder dataset", click: "#newDs" }],
  ["Šifrovaná složka", "Encrypted folder", "datasets", { k: "šifrování heslo zamknout odemknout zašifrovat", e: "encryption password lock unlock encrypt", click: "#newDs" }],
  ["Kvóta a komprese složky", "Folder quota and compression", "datasets", { k: "limit místa komprese lz4", e: "space limit lz4" }],
  ["Využití místa", "Space usage", "space", { k: "místo plno zaplnění graf obsazení", e: "space full usage chart" }],
  ["Co zabírá místo (Prozkoumat)", "What takes up space (Explore)", "space", { k: "prozkoumat největší soubory velké soubory analýza místa", e: "explore largest files big files space analyzer" }],
  // Sdílení
  ["Sdílené složky", "Shared folders", "shares", { k: "sdílení smb samba nfs síťový disk windows", e: "share smb samba nfs network drive windows" }],
  ["Nové sdílení", "New share", "shares", { k: "sdílet složku v síti", e: "share a folder on the network", click: "#newShare" }],
  ["Připojení ve Windows a Macu", "Connecting in Windows and Mac", "shares", { k: "připojit síťový disk namapovat jednotku windows mac finder smb adresa", e: "map network drive windows mac finder smb address", f: "Připojení" }],
  ["Záloha Macu (Time Machine)", "Mac backup (Time Machine)", "shares", { k: "time machine mac apple macos", e: "time machine mac apple macos" }],
  ["Co zabírá místo – mapa složek, duplicity, staré velké soubory", "What takes up space – folder map, duplicates, old large files", "space", { k: "analyzátor místa treemap mapa duplicity stejné soubory staré velké soubory největší soubory podle typu video fotky uvolnit místo smazat snapshoty", e: "space analyzer treemap map duplicates identical files old large files largest files by type video photos free up space delete snapshots" }],
  ["Odkazy ke sdílení", "Share links", "links", { k: "odkaz sdílet stáhnout poslat soubor schránka příjem nahrát upload funnel internet heslo", e: "link share download send file drop box receive upload funnel internet password" }],
  ["FTP a SFTP", "FTP and SFTP", "shares", { k: "ftp ftps sftp anonymní anonymous bez hesla filezilla winscp total commander přenos souborů ssh port 21 2222", e: "ftp ftps sftp anonymous without password filezilla winscp total commander file transfer ssh port 21 2222", f: "FTP a SFTP", fe: "FTP and SFTP" }],
  ["Pro televize (DLNA)", "For TVs (DLNA)", "shares", { k: "dlna televize tv filmy kodi vlc upnp přehrávač smart tv", e: "dlna tv television films movies kodi vlc upnp player smart tv", f: "Pro televize (DLNA)", fe: "For TVs (DLNA)" }],
  ["NFS pro Linux", "NFS for Linux", "shares", { k: "nfs linux proxmox připojení", e: "nfs linux proxmox mount" }],
  ["Heslo SMB uživatele nas", "SMB password of the user nas", "shares", { k: "heslo sdílení samba", e: "share password samba", f: "Heslo SMB uživatele" }],
  ["Uživatelé", "Users", "users", { k: "účty uživatel přístup oprávnění", e: "accounts user access permissions" }],
  ["Nový uživatel", "New user", "users", { k: "přidat uživatele účet", e: "add user account", click: "#uNew" }],
  ["Skupiny uživatelů", "User groups", "users", { k: "skupina oprávnění rodina", e: "group permissions family", f: "Skupiny" }],
  ["Nová skupina", "New group", "users", { k: "přidat skupinu", e: "add group", click: "#gNew" }],
  ["Kvóty uživatelů", "User quotas", "users", { k: "limit místa uživatele kvóta", e: "user space limit quota" }],
  ["Heslo uživatele", "User password", "users", { k: "změnit heslo uživatele zapomenuté heslo", e: "change user password forgotten" }],
  ["Prohlížeč souborů", "File browser", "files", { k: "soubory stáhnout nahrát fotky náhledy zip", e: "files download upload photos thumbnails zip" }],
  ["Správce souborů", "File manager", "files", { k: "kopírovat přesunout smazat přejmenovat nová složka dva panely total commander mezi pooly", e: "copy move delete rename new folder two panes commander between pools" }],
  ["Náhledy videí", "Video thumbnails", "files", { k: "video náhled mp4", e: "video thumbnail mp4" }],
  // Ochrana dat
  ["Obnovit… – najdi a vrať soubor", "Restore… – find and bring back a file", "obnova", { k: "obnova smazaný soubor vrátit ztracený najít", e: "restore deleted file recover lost find", f: "Najít a vrátit soubor", fe: "Find and restore a file" }],
  ["Vrátit celou složku k určitému dni", "Roll back a whole folder to a day", "obnova", { k: "návrat složky snapshot den vrátit", e: "rollback folder snapshot day", f: "Vrátit celou složku", fe: "Roll back a whole folder" }],
  ["Obnovit nastavení NASu", "Restore NAS settings", "obnova", { k: "obnova nastavení ze souboru přeinstalace", e: "restore settings from file reinstall", f: "Obnovit nastavení NASu", fe: "Restore NAS settings" }],
  ["Snapshoty", "Snapshots", "snapshots", { k: "snapshot okamžitá kopie předchozí verze", e: "snapshot point in time previous versions" }],
  ["Automatické snapshoty", "Automatic snapshots", "snapshots", { k: "hodinové denní snapshoty plán", e: "hourly daily snapshots schedule", f: "Automatické snapshoty" }],
  ["Najít soubor ve snapshotech", "Find a file in snapshots", "snapshots", { k: "hledat ve snapshotech", e: "search snapshots", f: "Najít soubor ve snapshotech" }],
  ["Předchozí verze ve Windows", "Previous versions in Windows", "snapshots", { k: "předchozí verze windows vlastnosti", e: "previous versions windows properties" }],
  ["Zálohování", "Backup", "backup", { k: "záloha zálohy kopie", e: "backups copies" }],
  ["Záloha na USB disk", "Backup to a USB disk", "backup", { k: "usb externí disk záloha", e: "usb external disk backup", click: "[data-bk-new=local]" }],
  ["Záloha na disk pro Windows (NTFS)", "Backup to a disk for Windows (NTFS)", "backup", { k: "ntfs windows externí disk čitelný", e: "ntfs windows external disk readable", click: "[data-bk-new=ntfs]" }],
  ["Záloha na jiný Holbox (párování)", "Backup to another Holbox (pairing)", "backup", { k: "párování druhý nas rodina párovací kód tailscale", e: "pairing second nas family pairing code tailscale", click: "[data-bk-new=holbox]" }],
  ["Záloha do cloudu (Backblaze B2)", "Cloud backup (Backblaze B2)", "backup", { k: "cloud b2 backblaze mimo dům šifrovaná cena", e: "cloud b2 backblaze off-site encrypted price", click: "[data-bk-new=b2]" }],
  ["Záloha na jiný server (SSH, rsync)", "Backup to another server (SSH, rsync)", "backup", { k: "ssh rsync server pokročilé replikace", e: "ssh rsync server advanced replication", f: "Pokročilé – záloha na jiný server (SSH, rsync)" }],
  ["Záměrně nezálohované složky", "Folders not backed up on purpose", "backup", { k: "nezálohovat výjimky upozorňovat", e: "do not back up exceptions remind", f: "Záměrně nezálohované složky", fe: "Folders not backed up on purpose" }],
  ["Koš", "Recycle bin", "trash", { k: "smazané soubory koš vysypat", e: "deleted files trash empty" }],
  ["Hlídač ransomwaru", "Ransomware guard", "hlidac", { k: "ransomware virus šifrování útok poplach", e: "ransomware virus encryption attack alarm" }],
  // Aplikace
  ["Aplikace", "Apps", "apps", { k: "aplikace docker katalog programy", e: "apps docker catalog programs" }],
  ["Home Assistant", "Home Assistant", "apps", { k: "ha chytrá domácnost virtuální stroj zigbee", e: "ha smart home virtual machine zigbee", click: "[data-app-tile=ha]" }],
  ["Immich – fotky z mobilů", "Immich – photos from phones", "apps", { k: "immich fotky google fotky mobil zálohování fotek tváře", e: "immich photos google photos phone photo backup faces", click: "[data-app-tile=immich]" }],
  ["Syncthing – synchronizace složek", "Syncthing – folder sync", "apps", { k: "syncthing synchronizace dropbox onedrive složky", e: "syncthing sync dropbox onedrive folders", click: "[data-app-tile=syncthing]" }],
  ["Nový virtuální počítač (Windows, Linux…)", "New virtual computer (Windows, Linux…)", "apps", { k: "virtuální počítač vm windows 11 linux ubuntu pfsense openwrt proxmox backup server iso instalace", e: "virtual computer vm windows 11 linux ubuntu pfsense openwrt proxmox backup server iso install", click: "#pcNew" }],
  ["Knihovna ISO", "ISO library", "apps", { k: "iso obraz cd dvd instalační img nahrát stáhnout", e: "iso image cd dvd installation img upload download", click: "#pcIso" }],
  ["iSCSI disky", "iSCSI disks", "iscsi", { k: "iscsi síťový disk windows hry blokový", e: "iscsi network disk windows games block" }],
  ["Nový iSCSI disk", "New iSCSI disk", "iscsi", { k: "vytvořit iscsi", e: "create iscsi", click: "#isNew" }],
  // Systém
  ["Upozornění", "Notifications", "notify", { k: "notifikace zprávy upozornění chyby", e: "alerts messages errors" }],
  ["Telegram", "Telegram", "notify", { k: "telegram bot mobil zprávy", e: "telegram bot phone messages", f: "Telegram" }],
  ["E-mail", "E-mail", "notify", { k: "email mail gmail seznam smtp", e: "email mail gmail smtp", f: "E-mail" }],
  ["Servisní protokol (PDF)", "Service report (PDF)", "notify", { k: "protokol pdf report měsíční souhrn zpráva servis", e: "report pdf monthly summary service", f: "Servisní protokol (PDF)" }],
  ["Zvoneček – poslední upozornění", "Bell – recent notifications", "", { k: "zvonek události upozornění", e: "bell events", fn: "eventsDialog", sel: "#bellBtn" }],
  ["Zapnutí a vypnutí podle plánu", "Power on & off by schedule", "power", { k: "budík plán vypnout v noci zapnout ráno víkend", e: "alarm schedule switch off at night switch on morning weekend" }],
  ["Restart / vypnutí NASu", "Restart / shut down the NAS", "", { k: "restartovat vypnout restart", e: "reboot shutdown power off", fn: "powerDialog", sel: "#powerBtn" }],
  ["Aktualizace", "Updates", "update", { k: "nová verze aktualizovat upgrade", e: "new version update upgrade" }],
  ["Co je nového (změny)", "What's new (changes)", "update", { k: "changelog novinky změny", e: "changelog news changes", f: "Co je nového" }],
  ["Návrat verze Holbox NAS", "Roll back the Holbox NAS version", "update", { k: "vrátit verzi starší verze rollback", e: "older version rollback downgrade", f: "Návrat verze Holbox NAS" }],
  ["Návrat celého systému (stavy systému)", "Roll back the whole system (system states)", "update", { k: "stav systému boot environment návrat systému", e: "system state boot environment rollback", f: "Návrat celého systému (stavy systému)" }],
  ["Automatický restart (okno údržby)", "Automatic restart (maintenance window)", "update", { k: "okno údržby noční restart jádro", e: "maintenance window nightly reboot kernel", f: "Automatický restart (okno údržby)" }],
  ["Nastavení", "Settings", "settings", { k: "nastavení konfigurace", e: "settings configuration" }],
  ["Síť – IP adresa, DHCP, pevná IP", "Network – IP address, DHCP, static IP", "settings", { k: "ip adresa pevná ip statická dhcp síť lan brána dns", e: "ip address static ip dhcp network lan gateway dns", tab: "net", f: "Síť (LAN)" }],
  ["Vzdálený přístup (Tailscale)", "Remote access (Tailscale)", "settings", { k: "tailscale zvenku vzdálený přístup mimo domov vpn", e: "tailscale from outside remote access away from home vpn", tab: "net", f: "Vzdálený přístup" }],
  ["Heslo správce", "Administrator password", "settings", { k: "změnit heslo admin přihlášení", e: "change password admin login", tab: "sec", f: "Heslo správce (admin)" }],
  ["Dvoufázové ověření (2FA)", "Two-factor authentication (2FA)", "settings", { k: "2fa google authenticator kód z mobilu záchranné kódy", e: "2fa google authenticator phone code recovery codes", tab: "sec", f: "Dvoufázové ověření (2FA)" }],
  ["Záchranný list", "Rescue sheet", "settings", { k: "záchranný list hesla obnova vytisknout pdf cloud šifrované složky požár krádež", e: "rescue sheet passwords restore print pdf cloud encrypted folders fire theft", tab: "sec", f: "Záchranný list" }],
  ["HTTPS certifikát", "HTTPS certificate", "settings", { k: "https certifikát varování prohlížeče zámek", e: "https certificate browser warning padlock", tab: "sec", f: "HTTPS certifikát" }],
  ["Čas a časové pásmo", "Time and time zone", "settings", { k: "čas pásmo hodiny ntp", e: "time zone clock ntp", tab: "sys", f: "Čas a časové pásmo" }],
  ["Záloha nastavení (stáhnout)", "Settings backup (download)", "settings", { k: "stáhnout nastavení export konfigurace", e: "download settings export configuration", tab: "sys", f: "Záloha nastavení" }],
  ["Záloha nastavení na poolech", "Settings backup on pools", "settings", { k: "obnova nastavení z poolu přeinstalace systémový disk odešel záloha nastavení na disku", e: "restore settings from pool reinstall system disk failed settings backup on disk", tab: "sys", f: "Záloha nastavení na poolech" }],
  ["Anonymní statistika", "Anonymous statistics", "settings", { k: "statistika soukromí", e: "statistics privacy", tab: "sys", f: "Anonymní statistika" }],
  ["Doména (Active Directory)", "Domain (Active Directory)", "domain", { k: "doména active directory ad řadič firemní přihlášení windows server člen domény", e: "domain active directory ad controller company sign-in windows server domain member" }],
  ["Vzhled (tmavý, světlý, retro)", "Appearance (dark, light, retro)", "settings", { k: "vzhled barvy téma tmavý světlý tyrkysový retro hercules jantar zelený černobílý cga monitor", e: "appearance theme colours dark light teal retro hercules amber green black white cga monitor", tab: "sys", f: "Vzhled", fe: "Appearance" }],
  ["Tovární nastavení", "Factory reset", "settings", { k: "reset tovární smazat nastavení", e: "reset factory erase settings", tab: "sys", f: "Tovární nastavení" }],
  ["UPS (záložní zdroj)", "UPS (backup power)", "ups", { k: "ups baterie výpadek proudu nut záložní zdroj", e: "ups battery power outage nut" }],
  ["Historie akcí", "Activity log", "audit", { k: "kdo co změnil audit přihlášení historie", e: "who changed what audit logins history" }],
  ["Logy systému", "System logs", "logs", { k: "log logy chyby služby protokol změn", e: "log logs errors services change log" }],
  // Horní lišta
  ["Zprávy autorovi", "Messages to the author", "", { k: "napsat autorovi podpora chyba nápad dotaz", e: "write to the author support bug idea question", fn: "feedbackDialog", sel: "#fbBtn" }],
  ["O Holbox NAS (verze, licence)", "About Holbox NAS (version, licence)", "", { k: "o aplikaci verze licence podpora autora", e: "about version licence support the author", fn: "aboutDialog", sel: "#aboutBtn" }],
  ["Vzhled – tmavý / světlý", "Theme – dark / light", "", { k: "tmavý režim světlý režim barva vzhled", e: "dark mode light mode colour theme", sel: "#themeBtn" }],
  ["Jazyk – čeština / angličtina", "Language – Czech / English", "", { k: "jazyk čeština angličtina english", e: "language czech english čeština", sel: ".lang-btn" }],
];

// ------------------------------------------------------------ porovnávání (bez diakritiky, drobné překlepy)
const srNorm = s => String(s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9.]+/g, " ").trim();
function srDist1(a, b) {                       // nejvýš 1 překlep (záměna, chybějící nebo přebývající znak)
  if (a === b) return true;
  if (Math.abs(a.length - b.length) > 1) return false;
  let i = 0, j = 0, d = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) { i++; j++; continue; }
    if (++d > 1) return false;
    if (a.length > b.length) i++; else if (b.length > a.length) j++; else { i++; j++; }
  }
  return d + (a.length - i) + (b.length - j) <= 1;
}
// stejný základ slova (čeština skloňuje): záloha / zálohy / zálohování, disk / disky – shodný začátek, liší se jen konec
function srStem(w, x) {
  if (w.length < 4) return false;
  let i = 0; while (i < w.length && i < x.length && w[i] === x[i]) i++;
  return i >= Math.max(4, w.length - 1);
}
// skóre: 0 = nesedí; každé slovo dotazu musí sedět na začátek slova (lepší) nebo kus slova / překlep
function srScore(q, title, extra) {
  const qw = srNorm(q).split(" ").filter(Boolean);
  if (!qw.length) return 0;
  const tw = srNorm(title).split(" "), xw = srNorm(extra).split(" ");
  let sc = 0;
  for (const w of qw) {
    let best = 0;
    for (const [words, wgt] of [[tw, 3], [xw, 1.5]]) for (const x of words) {
      if (!x) continue;
      const v = x === w ? 4 : x.startsWith(w) ? 3 : srStem(w, x) ? 2.5 : (w.length >= 3 && x.includes(w)) ? 1.5 : (w.length >= 5 && srDist1(w, x.slice(0, w.length + 1)) || (w.length >= 5 && srDist1(w, x))) ? 1 : 0;
      best = Math.max(best, v * wgt);
    }
    if (!best) return 0;
    sc += best;
  }
  return sc;
}

// ------------------------------------------------------------ věci v NASu (načtou se při prvním hledání, platí 60 s)
let SR_DATA = null, SR_T = 0, SR_LOADING = null;
async function srLoad() {
  if (SR_DATA && Date.now() - SR_T < 60000) return SR_DATA;
  if (SR_LOADING) return SR_LOADING;
  const g = u => api(u).catch(() => null);
  SR_LOADING = Promise.all([g("/api/storage"), g("/api/datasets"), g("/api/shares"), g("/api/users"), g("/api/backup"), g("/api/iscsi")])
    .then(([st, ds, sh, us, bk, is]) => {
      const o = [];
      const L = (cs, en) => LANG === "en" ? en : cs;
      (st?.pools || []).forEach(p => o.push({ t: p.label || p.name, s: L("pool", "pool") + ` · ${p.layout?.label || ""} · ${bytes(p.usable || p.size)}`, x: p.name, ic: "storage", go: { p: "storage", f: p.label || p.name, raw: true } }));
      (st?.disks || []).forEach(d => {
        const pos = d.pos || (d.slot ? L("Pozice ", "Bay ") + d.slot : "");
        o.push({ t: `${pos ? pos + " · " : ""}${bytes(d.size)} ${d.ssd ? "SSD" : d.kind === "nvme" ? "NVMe" : "HDD"}`, s: `${d.model || ""} · ••••${String(d.serial || "").slice(-4)}${d.pool ? " · " + PL(d.pool) : d.system ? L(" · systém", " · system") : L(" · volný", " · free")}`,
          x: `${d.serial} ${d.model} ${d.name} ${d.pool || ""} ${L("disk pozice", "disk bay")} ${d.slot || ""} ${d.pos || ""}`, ic: "drive", go: { p: "storage", disk: d.path } });
      });
      (ds || []).filter(d => !d.root).forEach(d => o.push({ t: d.name.split("/").slice(1).join(" / "), s: L("složka v ", "folder in ") + PL(d.name.split("/")[0]) + ` · ${bytes(d.used)}${d.enc ? L(" · šifrovaná", " · encrypted") : ""}`,
        x: `${d.name} ${L("složka dataset", "folder dataset")}`, ic: "folder", go: { p: "datasets", click: `[data-edit="${CSS.escape(d.name)}"]` } }));
      (sh?.shares || []).forEach(x => o.push({ t: x.name, s: L("sdílení", "share") + ` · ${[x.smb && "SMB", x.nfs && "NFS", x.timemachine && "Time Machine"].filter(Boolean).join(", ")}`,
        x: `${x.dataset} ${x.comment || ""} ${L("sdílení", "share")} smb`, ic: "share", go: { p: "shares", click: `[data-edit="${CSS.escape(x.name)}"]` } }));
      (us?.users || []).forEach(u => o.push({ t: u.name, s: L("uživatel", "user") + (u.desc ? ` · ${u.desc}` : "") + (u.disabled ? L(" · vypnutý", " · disabled") : ""),
        x: `${u.desc || ""} ${(u.groups || []).join(" ")} ${L("uživatel účet", "user account")}`, ic: "users", go: { p: "users", click: `[data-u-edit="${CSS.escape(u.name)}"]` } }));
      (us?.groups || []).forEach(gr => o.push({ t: gr.name, s: L("skupina", "group") + ` · ${(gr.members || []).length} ` + L("členů", "members"),
        x: `${(gr.members || []).join(" ")} ${L("skupina", "group")}`, ic: "users", go: { p: "users", click: `[data-g-edit="${CSS.escape(gr.name)}"]` } }));
      (bk?.jobs || []).forEach(j => o.push({ t: j.name, s: L("záloha", "backup") + ` · ${DL(j.source)}`, x: `${j.source} ${j.bucket || ""} ${j.type} ${L("záloha úloha", "backup job")}`, ic: "shield",
        go: { p: "backup", sel: `[data-bk-edit="${CSS.escape(j.id)}"]`, up: ".card" } }));
      (is?.disks || []).forEach(d => o.push({ t: d.name, s: `iSCSI · ${bytes(d.size)}`, x: `${d.initiator || ""} iscsi`, ic: "drive", go: { p: "iscsi", f: d.name, raw: true } }));
      SR_DATA = o; SR_T = Date.now(); SR_LOADING = null;
      return o;
    });
  return SR_LOADING;
}

// ------------------------------------------------------------ výsledky
function srFind(q) {
  const en = LANG === "en";
  const fx = SEARCH_IX.map(([cs, e, p, o]) => {
    const t = en ? e : cs;
    const sc = srScore(q, t, `${o.k || ""} ${o.e || ""} ${en ? cs : e}`);
    const main = p && !o.f && !o.click && !o.fn && !o.tab && !o.sel && srNorm(srPageName(p)) === srNorm(t);   // samotná stránka z menu má přednost
    return sc ? { t, s: p ? srPageName(p) : (en ? "top bar" : "horní lišta"), ic: main ? "list" : "sliders", sc: sc + (main ? 4.5 : 0) - t.length / 200, go: { p, ...o } } : null;
  }).filter(Boolean).sort((a, b) => b.sc - a.sc).slice(0, 8);
  const ob = (SR_DATA || []).map(x => ({ ...x, sc: srScore(q, x.t, x.x + " " + x.s) })).filter(x => x.sc).sort((a, b) => b.sc - a.sc).slice(0, 8);
  return { fx, ob };
}
function srPageName(p) {
  const a = $(`#side a[data-page="${p}"]`);
  return a ? a.textContent.trim() : p;
}
let SR_SEL = 0, SR_LIST = [];
function srDraw() {
  const box = $("#srRes"), inp = $("#srIn");
  const q = inp.value.trim();
  if (!q) { box.classList.add("hidden"); box.innerHTML = ""; SR_LIST = []; return; }
  const { fx, ob } = srFind(q);
  const en = LANG === "en";
  SR_LIST = [...fx, ...ob, { t: en ? `Search for file “${q}”` : `Hledat soubor „${q}“`, s: en ? "in folders, recycle bin, snapshots and backups" : "ve složkách, koši, snapshotech a zálohách", ic: "search", go: { file: q } }];
  if (SR_SEL >= SR_LIST.length) SR_SEL = 0;
  const row = (x, i) => `<button type="button" class="sr-item ${i === SR_SEL ? "sel" : ""}" data-sri="${i}">${ic(x.ic || "search", "sm")}<span><b>${esc(x.t)}</b><small>${esc(x.s || "")}</small></span></button>`;
  let i = 0, h = "";
  if (fx.length) h += `<div class="sr-h">${en ? "Functions and settings" : "Funkce a nastavení"}</div>` + fx.map(x => row(x, i++)).join("");
  if (ob.length) h += `<div class="sr-h">${en ? "In your NAS" : "V tvém NASu"}</div>` + ob.map(x => row(x, i++)).join("");
  if (!SR_DATA) h += `<div class="sr-h muted">${en ? "Loading folders, users and disks…" : "Načítám složky, uživatele a disky…"}</div>`;
  h += `<div class="sr-h">${en ? "Files" : "Soubory"}</div>` + row(SR_LIST[SR_LIST.length - 1], i);
  box.innerHTML = h;
  box.classList.remove("hidden"); srPos();
  $$(".sr-item", box).forEach(b => {
    b.onmousedown = e => e.preventDefault();          // nezavřít výsledky ztrátou fokusu dřív, než klik projde
    b.onclick = () => srOpen(SR_LIST[+b.dataset.sri]);
  });
  box.querySelector(".sr-item.sel")?.scrollIntoView({ block: "nearest" });
}
function srClose() { $("#srIn").value = ""; srDraw(); $("#srIn").blur(); }

// ------------------------------------------------------------ otevření výsledku: stránka → záložka → posun + zvýraznění / okno
const srWait = (test, ms = 5000) => new Promise(res => {
  const t0 = Date.now();
  const tick = () => { const v = test(); if (v) return res(v); if (Date.now() - t0 > ms) return res(null); setTimeout(tick, 120); };
  tick();
});
function srFlash(el) {
  if (!el) return;
  const d = el.closest("details"); if (d && !d.open) d.open = true;
  el.classList.remove("sr-hit"); void el.offsetWidth; el.classList.add("sr-hit");
  el.scrollIntoView({ block: el.offsetHeight > innerHeight * 0.6 ? "start" : "center", behavior: "smooth" });   // vysoká karta: od nadpisu
  setTimeout(() => el.classList.remove("sr-hit"), 2600);
}
function srByText(cs, en, raw) {
  const want = [cs, en || (raw ? cs : tr(cs))].filter(Boolean).map(srNorm);
  const els = $$("#main h1, #main h2, #main h3, #main .card-head, #main summary, #main .set-tab, #main td, #main b");
  const hit = els.find(e => { const t = srNorm(e.textContent); return want.some(w => t === w || t.startsWith(w)); })
    || els.find(e => { const t = srNorm(e.textContent); return want.some(w => w.length > 3 && t.includes(w)); });
  return hit ? (hit.closest(".card") && !hit.matches("h1") ? hit.closest(".card") : hit) : null;
}
async function srOpen(x) {
  if (!x) return;
  const g = x.go || {};
  srClose();
  $("#side").classList.remove("open");
  if (g.file) {                                         // soubor → Obnovit… s vyplněným hledáním
    if (page !== "obnova") go("obnova");
    const tile = await srWait(() => $('[data-ob="file"]'));
    if (tile && !$("#fQ")) tile.click();
    const inp = await srWait(() => $("#fQ"));
    if (inp) { inp.value = g.file; srFlash(inp.closest(".card") || inp); $("#fGo")?.click(); }
    return;
  }
  if (!g.p) {                                           // horní lišta: zvýraznit tlačítko, případně otevřít okno
    srFlash($(g.sel));
    if (g.fn && typeof window[g.fn] === "function") setTimeout(() => window[g.fn](), 350);
    return;
  }
  if (g.tab) try { localStorage.setItem("archa.setTab", g.tab); } catch { }
  if (g.p === "apps" && typeof APP_VIEW !== "undefined" && APP_VIEW) { APP_VIEW = null; if (page === "apps") render(); }   // z detailu aplikace zpět na dlaždice
  if (page !== g.p) go(g.p); else if (g.tab) $(`[data-stab="${g.tab}"]`)?.click();
  const ready = await srWait(() => !$("#main > .empty") && $("#main h1"));
  if (!ready) return;
  if (g.tab) $(`[data-stab="${g.tab}"]`)?.click();
  if (g.fn && typeof window[g.fn] === "function") { window[g.fn](); return; }
  if (g.click) { const b = await srWait(() => $(g.click)); if (b) { srFlash(b); b.click(); } return; }
  if (g.disk) {
    // šuplík se SMART (skutečný disk) – virtuální disk (zkušební NAS) SMART nemá, jen se zvýrazní
    const el = await srWait(() => $(`[data-bayopen="${CSS.escape(g.disk)}"]`) || $$(".bay[title]").find(b => b.title.endsWith(" – " + g.disk) || b.title.includes(" – " + g.disk + " – ")));
    srFlash(el);
    if (el?.dataset.bayopen) smartDialog(g.disk, (window.STOR_DISKS || []).find(d => d.path === g.disk));
    return;
  }
  if (g.sel) { const el = await srWait(() => $(g.sel)); srFlash(el && g.up ? el.closest(g.up) || el : el); return; }
  if (g.f) { const el = await srWait(() => srByText(g.f, g.fe, g.raw), 4000); srFlash(el); return; }
  window.scrollTo({ top: 0, behavior: "smooth" });
}

// ------------------------------------------------------------ umístění pole: počítač = horní lišta vedle verze, telefon = rozbalené menu
const SR_MQ = window.matchMedia("(max-width: 860px)");
function srPlace() {
  const box = $(".sr-box"); if (!box) return;
  if (SR_MQ.matches) { if (box.parentElement !== $("#side")) $("#side").prepend(box); }
  else if (box.previousElementSibling !== $(".top .brand")) $(".top .brand").after(box);
  srPos();
}
function srPos() {                                   // výsledky pod polem (v liště jsou přes stránku)
  const r = $("#srRes"), b = $(".sr-box");
  if (!r || !b || SR_MQ.matches) return;
  const x = b.getBoundingClientRect();
  r.style.left = Math.max(12, Math.min(x.left, innerWidth - r.offsetWidth - 12)) + "px";
  r.style.top = (x.bottom + 6) + "px";
}
SR_MQ.addEventListener("change", srPlace);
window.addEventListener("resize", srPos);
srPlace();

// ------------------------------------------------------------ ovládání
(function srInit() {
  const inp = $("#srIn");
  if (!inp) return;
  const ph = () => { inp.placeholder = LANG === "en" ? "Search…" : "Hledat…"; inp.title = LANG === "en" ? "Search functions, settings, folders, users, disks (Ctrl+K)" : "Hledat funkce, nastavení, složky, uživatele, disky (Ctrl+K)"; };
  ph(); new MutationObserver(ph).observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
  const load = () => { if (!SR_DATA || Date.now() - SR_T > 60000) srLoad().then(() => { if (inp.value.trim()) srDraw(); }).catch(() => { SR_LOADING = null; }); };
  inp.addEventListener("focus", () => { load(); ph(); });
  inp.addEventListener("input", () => { SR_SEL = 0; load(); srDraw(); });
  inp.addEventListener("blur", () => setTimeout(() => { if (document.activeElement !== inp) $("#srRes").classList.add("hidden"); }, 150));
  inp.addEventListener("keydown", e => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); if (SR_LIST.length) { SR_SEL = (SR_SEL + (e.key === "ArrowDown" ? 1 : SR_LIST.length - 1)) % SR_LIST.length; srDraw(); } }
    else if (e.key === "Enter") { e.preventDefault(); srOpen(SR_LIST[SR_SEL]); }
    else if (e.key === "Escape") { e.preventDefault(); srClose(); }
  });
  document.addEventListener("keydown", e => {
    if ($("#app").classList.contains("hidden") || !$("#modal").classList.contains("hidden")) return;
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName) || document.activeElement?.isContentEditable;
    if ((e.key === "k" || e.key === "K") && (e.ctrlKey || e.metaKey)) { e.preventDefault(); srFocus(); }
    else if (e.key === "/" && !typing) { e.preventDefault(); srFocus(); }
  });
})();
function srFocus() {
  if (SR_MQ.matches) $("#side").classList.add("open");   // telefon: pole je v menu
  $("#srIn").focus(); $("#srIn").select();
}
