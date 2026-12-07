<p align="center">
  <img src="docs/logo.svg" width="96" alt="Logo Holbox NAS">
</p>

<h1 align="center">HOLBOX™ NAS HOME</h1>

<p align="center">
  <b>Domácí NAS, který se o sebe postará.</b><br>
  Z obyčejného počítače udělá NAS se ZFS – sdílení souborů, snapshoty, zálohy,<br>
  hlídač ransomwaru, aplikace a UPS v jedné přehledné webové správě, česky i anglicky.
</p>

<p align="center">
  <a href="https://holbox.cz/"><b>Web</b></a> ·
  <a href="https://holbox.cz/demo/"><b>Živé demo</b></a> ·
  <a href="https://holbox.cz/#instalace"><b>Stáhnout ISO</b></a> ·
  <a href="https://holbox.cz/navod.html"><b>Návod</b></a> ·
  <a href="README.md">English</a>
</p>

<p align="center">
  <img alt="Verze" src="https://img.shields.io/badge/verze-1.67.0-2563eb">
  <img alt="Debian 13" src="https://img.shields.io/badge/Debian-13-a80030">
  <img alt="OpenZFS" src="https://img.shields.io/badge/OpenZFS-2.3-1f6feb">
  <img alt="Licence GPL-3.0" src="https://img.shields.io/badge/licence-GPL--3.0--or--later-22c55e">
</p>

<p align="center">
  <img src="docs/img/cs/prehled.webp" width="900" alt="Přehled Holbox NAS – stav NASu, služby, pooly, disky a výkon">
</p>

## Proč Holbox

- 🛡️ **Data na prvním místě** – ZFS hlídá každý bajt kontrolním součtem a poškozená data samo opraví z ostatních disků. Snapshoty chrání před smazáním i ransomwarem.
- ↩️ **Aktualizace bez strachu** – před každou aktualizací se uloží stav celého systému. Když nová verze nenaběhne nebo nefunguje, NAS se sám vrátí na předchozí.
- 🧭 **Srozumitelně** – průvodce prvním spuštěním, doporučení RAIDu podle disků, české hlášky místo technických kódů a nápověda u každé důležité volby.

## Funkce

| | |
|---|---|
| ⛁ **ZFS pooly a průvodce RAIDem** | Zrcadlo, RAIDZ1–3, hot spare. Začni s jedním diskem, ochranu přidej později, místo zvětši výměnou disků. |
| 🗄️ **Disky jako v profi skříni** | Pozice se stavem, teplotou a opotřebením, SMART, uspávání, TRIM, *Najít disk* blikne LED. |
| ⇄ **SMB, NFS, FTP, Time Machine** | Uživatelé, skupiny, oprávnění ke složkám, kvóty. Šifrované FTP a SFTP. iSCSI disky pro Windows. |
| 🏢 **Active Directory** | Připojení do firemní domény Windows jako člen – doménoví uživatelé a skupiny v oprávněních ke složkám, přihlášení bez hesla z počítačů v doméně. |
| ⟲ **Snapshoty a koš** | Snapshoty každou hodinu a den, *Předchozí verze* ve Windows, koš s obnovou jedním kliknutím. |
| 🔗 **Odkazy ke sdílení a schránka** | Soubor nebo složku pošleš odkazem komukoli (heslo, platnost, počet stažení, ZIP). Schránka pro příjem souborů s průběhem odesílání a volitelnou kontrolou antivirem. Z internetu přes vlastní Tailscale Funnel. |
| 📊 **Analyzátor místa** | Mapa složek, největší a staré velké soubory, duplicity ověřené kontrolním součtem, rozdělení podle typu; smazání do koše s odhadem, kdy se místo uvolní. |
| 🛟 **Obnovit…** | Napiš část názvu – Holbox najde soubor v koši, snapshotech i na USB záloze. |
| 🚨 **Hlídač ransomwaru** | Návnady, poplach do 1–2 s, zablokovaný napadený počítač, soubory zpět jedním tlačítkem. |
| ⛨ **Zálohy** | USB disk (i NTFS), jiný pool, druhý Holbox přes Tailscale, šifrovaně do Backblaze B2. |
| 🔒 **Šifrované složky** | Data na disku zašifrovaná, zamknout a odemknout jedním kliknutím, zálohy zůstávají šifrované. |
| 🏠 **Aplikace** | Home Assistant (VM s průchodem USB), Immich, Syncthing – každá oddělená od systému NASu. |
| 📺 **DLNA** | Filmy, hudba a fotky v televizi, Kodi nebo VLC – jen pro čtení. |
| 🔋 **UPS a plán zapnutí** | USB/SNMP/síťová UPS, čisté vypnutí, zapnutí a vypnutí podle rozvrhu. |
| 🔔 **Upozornění** | Vadný disk, plný pool, neúspěšná záloha, výpadek proudu – do Telegramu a e-mailem. |
| 🔐 **Zabezpečení** | 2FA, vlastní certifikační autorita pro HTTPS, blokace po 5 pokusech, historie změn. Správa neběží jako root. |
| 🔎 **Hledání** | Ctrl+K najde nastavení, složky, uživatele, disky i zálohy – i s překlepem. |

## Ukázky

<table>
  <tr>
    <td width="50%"><img src="docs/img/cs/pruvodce.webp" alt="Průvodce prvním spuštěním"><br><sub><b>Průvodce prvním spuštěním</b> – jazyk, správce, úložiště s doporučením RAIDu, první sdílení.</sub></td>
    <td width="50%"><img src="docs/img/cs/hlidac.webp" alt="Hlídač ransomwaru"><br><sub><b>Hlídač ransomwaru</b> – poplach, zablokovaný počítač a obnovené soubory.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/cs/disk.webp" alt="Disky"><br><sub><b>Disky</b> – pozice, zdraví, teplota, SMART.</sub></td>
    <td><img src="docs/img/cs/sdileni.webp" alt="Sdílení"><br><sub><b>Sdílení</b> – SMB, NFS, Time Machine, DLNA, oprávnění.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/cs/obnovit.webp" alt="Obnovit"><br><sub><b>Obnovit…</b> – najdi soubor kdekoli a vrať ho zpět.</sub></td>
    <td><img src="docs/img/cs/zalohy.webp" alt="Zálohy"><br><sub><b>Zálohy</b> – USB, jiný pool, jiný Holbox, cloud.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/cs/katalog.webp" alt="Aplikace"><br><sub><b>Aplikace</b> – Home Assistant, Immich, Syncthing jako dlaždice.</sub></td>
    <td><img src="docs/img/cs/aktualizace.webp" alt="Aktualizace"><br><sub><b>Aktualizace</b> – jedním kliknutím, při potížích automatický návrat.</sub></td>
  </tr>
</table>

<details>
<summary><b>Další ukázky</b></summary>
<br>
<table>
  <tr>
    <td width="50%"><img src="docs/img/cs/soubory.webp" alt="Prohlížeč souborů"><br><sub><b>Soubory</b> – náhledy fotek i HEIC, složky jako ZIP.</sub></td>
    <td width="50%"><img src="docs/img/cs/snapshoty.webp" alt="Snapshoty"><br><sub><b>Snapshoty</b> – procházení a obnova souborů.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/cs/kos.webp" alt="Koš"><br><sub><b>Koš</b> – kdo co smazal, obnova jedním kliknutím.</sub></td>
    <td><img src="docs/img/cs/cloud.webp" alt="Záloha do cloudu"><br><sub><b>Cloud</b> – šifrovaná záloha do Backblaze B2.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/cs/parovani.webp" alt="Záloha na jiný Holbox"><br><sub><b>Jiný Holbox</b> – spárování jednorázovým kódem.</sub></td>
    <td><img src="docs/img/cs/immich.webp" alt="Immich"><br><sub><b>Immich</b> – fotky z telefonů doma.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/cs/ups.webp" alt="UPS"><br><sub><b>UPS</b> – čisté vypnutí při výpadku proudu.</sub></td>
    <td><img src="docs/img/cs/bezpecnost.webp" alt="Zabezpečení"><br><sub><b>Zabezpečení</b> – 2FA, certifikáty, blokace.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/cs/misto.webp" alt="Využití místa"><br><sub><b>Co zabírá místo</b> – historie a průzkum složek.</sub></td>
    <td><img src="docs/img/cs/napajeni.webp" alt="Zapnutí a vypnutí"><br><sub><b>Zapnutí a vypnutí</b> – podle rozvrhu.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/cs/notifikace.webp" alt="Upozornění"><br><sub><b>Upozornění</b> – Telegram a e-mail.</sub></td>
    <td><img src="docs/img/cs/prehled-svetly.webp" alt="Světlý režim"><br><sub><b>Světlý režim</b> – celá správa.</sub></td>
  </tr>
</table>
</details>

Chceš si to proklikat sám? Vyzkoušej **[živé demo](https://holbox.cz/demo/)** – skutečná správa s nahranými daty, nic se neinstaluje.

## Instalace

1. **Stáhni ISO** z [holbox.cz](https://holbox.cz/#instalace) (Debian 13 + ZFS + Holbox, ~660 MB, SHA-256 na webu). Instalace funguje i bez internetu.
2. **Zapiš ho na USB flash disk** programem [Rufus](https://rufus.ie) (režim DD) nebo [balenaEtcher](https://etcher.balena.io).
3. **Spusť počítač z flashky** a vyber *Instalovat Holbox NAS Home*. Ptá se jen na jazyk, heslo pro roota a systémový disk – datových disků se nedotkne.
4. **Otevři v prohlížeči adresu z obrazovky** a projdi průvodce prvním spuštěním.

> [!WARNING]
> Instalace smaže celý vybraný systémový disk.

Podrobný návod s tipy: **[holbox.cz/navod.html](https://holbox.cz/navod.html)**

### Požadavky

| | Minimum | Doporučeno |
|---|---|---|
| Procesor | 64bit x86, 2 jádra | 4 jádra (např. Intel N100) |
| Paměť | 2 GB | 8 GB, s Home Assistantem 16 GB |
| Systémový disk | 16 GB | SSD 64–128 GB |
| Data | 1 disk | 2–5 stejných NAS disků (ne SMR) |
| Síť | Ethernet 100 Mb/s | 1 Gb/s, síťová karta Intel, UPS |

UEFI i starší BIOS, funguje i se Secure Bootem. Holbox běží i jako virtuální stroj – vyzkoušený na **Proxmoxu** a **VMware ESXi 8** ([nastavení VM](https://holbox.cz/navod.html#vm)).

## Postaveno na

Debian 13 · OpenZFS · Samba · NFS · ProFTPD · LIO iSCSI · Network UPS Tools · QEMU/KVM · Python + Flask

## Sestavení ze zdrojů

```sh
packaging/build_deb.sh            # dist/archa-nas_<verze>_all.deb (verze z app/VERSION)
web-tools/predvydani.sh           # instalace na testovací NAS + kontrola všech stránek správy
iso/build_iso.sh dist/archa-nas_<verze>_all.deb
```

| Složka | Obsah |
|---|---|
| `app/` | aplikace NASu – webová správa (`archaweb/`, `static/`), root pomocník `helper.py`, služby (zálohy, UPS, hlídač, aktualizace…) |
| `packaging/` | sestavení balíčku `archa-nas`, kontroly před sestavením, vydání do repozitáře |
| `iso/` | instalační ISO – preseed instalátoru Debianu, vzhled, sestavení |
| `cloud/` | serverová část na Cloudflare (zpětná vazba, statistika, oznámení) |
| `web/` | web holbox.cz a demo |
| `web-tools/` | nástroje vývoje – kontrola před vydáním, nasazení webu, snímky, návod |

Změny jednotlivých verzí: [CHANGELOG.md](CHANGELOG.md) · [CHANGELOG.en.md](CHANGELOG.en.md) (anglicky)

## Zpětná vazba a podpora

- Nápady, chyby a dotazy: tlačítko 💬 přímo v NASu, nebo [GitHub Issues](../../issues).
- Bezpečnostní chyby: viz [SECURITY.md](SECURITY.md) – prosím ne do veřejného issue.
- Líbí se ti Holbox? [Podpoř projekt](https://holbox.cz/#kontakt) ❤️

## Licence

[GNU GPL verze 3 nebo novější](LICENSE) · © 2026 Ondrej Holba
