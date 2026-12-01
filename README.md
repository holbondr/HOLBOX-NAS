# Holbox NAS

Domácí NAS z obyčejného počítače: Debian 13 + OpenZFS + webová správa v češtině a angličtině.
Web projektu, návod a instalační ISO: <https://holbox.cz>

*A home NAS built from an ordinary computer: Debian 13 + OpenZFS + a web administration in Czech and English. Project website, guide and installation ISO: <https://holbox.cz/en/>*

## Struktura

| Složka | Obsah |
|---|---|
| `app/` | aplikace NASu – webová správa (`mininas.py`, `archaweb/`, `static/`), root pomocník `helper.py`, služby a skripty (zálohy, UPS, hlídač, aktualizace…) |
| `packaging/` | sestavení balíčku `archa-nas` (`build_deb.sh`), kontroly před sestavením, vydání do repozitáře (`publish.sh`, `r2_sync.py`) |
| `iso/` | instalační ISO – profil instalátoru Debianu (preseed), vzhled, sestavení (`build_iso.sh`) |
| `cloud/` | serverová část na Cloudflare (zpětná vazba, statistika, oznámení) |
| `web/` | web holbox.cz (statické stránky, obrázky, ukázka rozhraní) |
| `web-tools/` | nástroje vývoje – kontrola před vydáním (`predvydani.sh`), nasazení webu, snímky obrazovky, návod |

## Sestavení

```sh
packaging/build_deb.sh            # dist/archa-nas_<verze>_all.deb (verze z app/VERSION)
web-tools/predvydani.sh           # instalace na testovací NAS + kontrola všech stránek správy
packaging/publish.sh dist/archa-nas_<verze>_all.deb
```

Adresy serverů (dílna s repozitářem, Proxmox, testovací NAS) čtou skripty z lokálního `~/.config/archa-build.env` – ve zdrojích nejsou.
Změny jednotlivých verzí: `CHANGELOG.md` (česky), `CHANGELOG.en.md` (anglicky).

## Licence

GNU GPL verze 3 nebo novější (`LICENSE`). © 2026 Ondrej Holba.
