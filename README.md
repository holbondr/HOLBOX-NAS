<p align="center">
  <img src="docs/logo.svg" width="96" alt="Holbox NAS logo">
</p>

<h1 align="center">HOLBOX™ NAS HOME</h1>

<p align="center">
  <b>A home NAS that takes care of itself.</b><br>
  Turn an ordinary computer into a NAS with ZFS – file sharing, snapshots, backups,<br>
  ransomware guard, apps and UPS in one clear web interface, in English and Czech.
</p>

<p align="center">
  <a href="https://holbox.cz/en/"><b>Website</b></a> ·
  <a href="https://holbox.cz/demo/"><b>Live demo</b></a> ·
  <a href="https://holbox.cz/en/#instalace"><b>Download ISO</b></a> ·
  <a href="https://holbox.cz/en/guide.html"><b>Guide</b></a> ·
  <a href="README.cs.md">Česky</a>
</p>

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/version-1.67.1-2563eb">
  <img alt="Debian 13" src="https://img.shields.io/badge/Debian-13-a80030">
  <img alt="OpenZFS" src="https://img.shields.io/badge/OpenZFS-2.3-1f6feb">
  <img alt="License GPL-3.0" src="https://img.shields.io/badge/license-GPL--3.0--or--later-22c55e">
</p>

<p align="center">
  <img src="docs/img/en/prehled.webp" width="900" alt="Holbox NAS overview – NAS status, services, pools, disks and performance">
</p>

## Why Holbox

- 🛡️ **Data comes first** – ZFS checksums every byte and repairs damaged data from the other disks by itself. Snapshots protect against deletion and ransomware.
- ↩️ **Fearless updates** – the state of the whole system is saved before every update. If a new version does not start or does not work, the NAS rolls back by itself.
- 🧭 **Easy to understand** – a first-run wizard, RAID recommendations based on your disks, plain-language messages instead of technical codes and help next to every important option.

## Features

| | |
|---|---|
| ⛁ **ZFS pools & RAID wizard** | Mirror, RAIDZ1–3, hot spare. Start with one disk, add protection later, grow by replacing disks. |
| 🗄️ **Disks like in a pro enclosure** | Bays with status, temperature and wear, SMART, spin-down, TRIM, *Find disk* LED blink. |
| ⇄ **SMB, NFS, FTP, Time Machine** | Users, groups, folder permissions, per-user quotas. Encrypted FTP and SFTP. iSCSI disks for Windows. |
| 🏢 **Active Directory** | Join a company Windows domain as a member – domain users and groups in folder permissions, password-free sign-in from domain computers. |
| ⟲ **Snapshots & recycle bin** | Hourly and daily snapshots, *Previous Versions* in Windows, a recycle bin with one-click restore. |
| 🔗 **Share links and drop box** | Send a file or folder to anyone with a link (password, expiry, download limit, ZIP). A file drop box with upload progress and optional antivirus scan. From the internet via your own Tailscale Funnel. |
| 📊 **Space analyzer** | Folder map, largest and old large files, checksum-verified duplicates, breakdown by type; delete to the recycle bin with an estimate of when space is freed. |
| 🛟 **Restore…** | Type part of a name – Holbox finds the file in the recycle bin, snapshots and USB backups. |
| 🚨 **Ransomware guard** | Decoy files, alarm within 1–2 s, the infected computer blocked, affected files restored with one button. |
| ⛨ **Backups** | USB disk (also NTFS), another pool, a second Holbox via Tailscale, encrypted to Backblaze B2. |
| 🔒 **Encrypted folders** | Data encrypted on disk, lock and unlock with one click, backups stay encrypted. |
| 🏠 **Apps** | Home Assistant (VM with USB passthrough), Immich, Syncthing – each isolated from the NAS system. |
| 📺 **DLNA** | Films, music and photos on your TV, Kodi or VLC – read-only. |
| 🔋 **UPS & power schedule** | USB/SNMP/network UPS, clean shutdown, scheduled power on and off. |
| 🔔 **Alerts** | Failing disk, full pool, failed backup, power cut – to Telegram and e-mail. |
| 🔐 **Security** | 2FA, own HTTPS certificate authority, lockout after 5 attempts, activity log. The web UI does not run as root. |
| 🔎 **Search** | Ctrl+K finds settings, folders, users, disks and backups – typos included. |

## Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/img/en/pruvodce.webp" alt="First-run wizard"><br><sub><b>First-run wizard</b> – language, admin, storage with a RAID recommendation, first share.</sub></td>
    <td width="50%"><img src="docs/img/en/hlidac.webp" alt="Ransomware guard"><br><sub><b>Ransomware guard</b> – alarm, blocked computer and restored files.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/en/disk.webp" alt="Disks"><br><sub><b>Disks</b> – bays, health, temperature, SMART.</sub></td>
    <td><img src="docs/img/en/sdileni.webp" alt="Sharing"><br><sub><b>Sharing</b> – SMB, NFS, Time Machine, DLNA, permissions.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/en/obnovit.webp" alt="Restore"><br><sub><b>Restore…</b> – find a file anywhere and bring it back.</sub></td>
    <td><img src="docs/img/en/zalohy.webp" alt="Backups"><br><sub><b>Backups</b> – USB, another pool, another Holbox, cloud.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/en/katalog.webp" alt="Apps"><br><sub><b>Apps</b> – Home Assistant, Immich, Syncthing as tiles.</sub></td>
    <td><img src="docs/img/en/aktualizace.webp" alt="Updates"><br><sub><b>Updates</b> – one click, automatic rollback if something breaks.</sub></td>
  </tr>
</table>

<details>
<summary><b>More screenshots</b></summary>
<br>
<table>
  <tr>
    <td width="50%"><img src="docs/img/en/soubory.webp" alt="File browser"><br><sub><b>File browser</b> – photo previews incl. HEIC, folders as ZIP.</sub></td>
    <td width="50%"><img src="docs/img/en/snapshoty.webp" alt="Snapshots"><br><sub><b>Snapshots</b> – browse and restore files.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/en/kos.webp" alt="Recycle bin"><br><sub><b>Recycle bin</b> – who deleted what, one-click restore.</sub></td>
    <td><img src="docs/img/en/cloud.webp" alt="Cloud backup"><br><sub><b>Cloud backup</b> – encrypted to Backblaze B2.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/en/parovani.webp" alt="Backup to another Holbox"><br><sub><b>Another Holbox</b> – paired with a one-time code.</sub></td>
    <td><img src="docs/img/en/immich.webp" alt="Immich"><br><sub><b>Immich</b> – phone photos at home.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/en/ups.webp" alt="UPS"><br><sub><b>UPS</b> – clean shutdown on a power cut.</sub></td>
    <td><img src="docs/img/en/bezpecnost.webp" alt="Security"><br><sub><b>Security</b> – 2FA, certificates, lockout.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/en/misto.webp" alt="Space usage"><br><sub><b>What takes up space</b> – history and folder explorer.</sub></td>
    <td><img src="docs/img/en/napajeni.webp" alt="Power schedule"><br><sub><b>Power on &amp; off</b> – by schedule.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/en/notifikace.webp" alt="Notifications"><br><sub><b>Notifications</b> – Telegram and e-mail.</sub></td>
    <td><img src="docs/img/en/prehled-svetly.webp" alt="Light mode"><br><sub><b>Light mode</b> – the whole interface.</sub></td>
  </tr>
</table>
</details>

Want to click through it yourself? Try the **[live demo](https://holbox.cz/demo/)** – the real interface with recorded data, nothing to install.

## Installation

1. **Download the ISO** from [holbox.cz](https://holbox.cz/en/#instalace) (Debian 13 + ZFS + Holbox, ~660 MB, SHA-256 on the website). The installation works without internet.
2. **Write it to a USB stick** with [Rufus](https://rufus.ie) (DD mode) or [balenaEtcher](https://etcher.balena.io).
3. **Boot the computer from the stick** and choose *Install Holbox NAS Home*. It asks only for language, a root password and the system disk – data disks are left alone.
4. **Open the address shown on the screen** in a browser and go through the first-run wizard.

> [!WARNING]
> The installation erases the whole system disk you select.

Step-by-step guide with tips: **[holbox.cz/en/guide.html](https://holbox.cz/en/guide.html)**

### Requirements

| | Minimum | Recommended |
|---|---|---|
| CPU | 64-bit x86, 2 cores | 4 cores (e.g. Intel N100) |
| RAM | 2 GB | 8 GB, 16 GB with Home Assistant |
| System disk | 16 GB | SSD 64–128 GB |
| Data | 1 disk | 2–5 identical NAS disks (not SMR) |
| Network | Ethernet 100 Mb/s | 1 Gb/s, Intel NIC, UPS |

UEFI or legacy BIOS, Secure Boot supported. Holbox also runs as a virtual machine – tested on **Proxmox** and **VMware ESXi 8** ([VM settings](https://holbox.cz/en/guide.html#vm)).

## Built with

Debian 13 · OpenZFS · Samba · NFS · ProFTPD · LIO iSCSI · Network UPS Tools · QEMU/KVM · Python + Flask

## Building from source

```sh
packaging/build_deb.sh            # dist/archa-nas_<version>_all.deb (version from app/VERSION)
web-tools/predvydani.sh           # install on a test NAS + check every admin page
iso/build_iso.sh dist/archa-nas_<version>_all.deb
```

| Folder | Contents |
|---|---|
| `app/` | the NAS application – web UI (`archaweb/`, `static/`), root helper `helper.py`, services (backups, UPS, guard, updates…) |
| `packaging/` | `archa-nas` package build, pre-build checks, repository publishing |
| `iso/` | installation ISO – Debian installer preseed, theme, build |
| `cloud/` | Cloudflare backend (feedback, statistics, announcements) |
| `web/` | the holbox.cz website and demo |
| `web-tools/` | development tools – pre-release check, web deploy, screenshots, guide |

Changes in each version: [CHANGELOG.en.md](CHANGELOG.en.md) · [CHANGELOG.md](CHANGELOG.md) (Czech)

## Feedback & support

- Ideas, bugs and questions: the 💬 button right in the NAS, or [GitHub Issues](../../issues).
- Security issues: please see [SECURITY.md](SECURITY.md) – do not open a public issue.
- Like Holbox? [Support the project](https://holbox.cz/en/#kontakt) ❤️

## License

[GNU GPL v3 or later](LICENSE) · © 2026 Ondrej Holba
