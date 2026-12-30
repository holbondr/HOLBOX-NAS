# Holbox NAS – changes

# November – December 2026 (21 Nov – 13 Dec) – cloud backup, Immich and Syncthing apps, DLNA, VMware ESXi, FTP/SFTP, Active Directory domain, share links, space analyzer and service report

## 1.73.1 (30.12.2026)

- Fix – downloading a folder as ZIP (file browser, share links, backups): no longer breaks off when the folder contains a file dated before 1980.
- Fix – files with names in a different encoding (uploaded by an old FTP program or from old Windows): they can be downloaded, previewed, renamed, deleted and restored from a snapshot, and a folder containing them can be shared with a link.
- Fix – link with a limited number of downloads: an interrupted download can be finished from the same address.
- Fix – drop box for receiving files: the total limit also applies when several files are uploaded at once.
- Share link security: the limit on password attempts from one address can no longer be bypassed, and the server safely discards any unread rest of a request.
- Share links: a file the NAS may not read, or a malformed request, ends with a clear error instead of a dropped connection.

## 1.73.0 (27.12.2026)

- FTP without a password (anonymous access): turned on separately for each shared folder, off by default. Choose download only, download and upload without deleting or overwriting, or full access including deleting. Anyone connecting without a password sees only these folders, and only from the local network. Other users sign in as before.
- English: a new shared ISO folder gets an English description.

## 1.72.7 (25.12.2026)

- The Overview loads faster: on the first load when virtual computers are running on the NAS, and while settings (shares, users, FTP) are being saved. Until now it could wait several seconds.

## 1.72.6 (25.12.2026)

- Fix – two-factor authentication: turning it on no longer ends with "start again – scan the QR code" even though you typed the code correctly.
- Restoring settings from a backup: shared folders keep TV playback (DLNA) and the permissions of domain users and groups. Until now both were lost.
- Share links: when an encrypted folder is locked, the recipient sees "The files are not available right now". Until now they saw an empty folder. In the administration such a link is marked "folder is locked".
- File browser: a locked encrypted folder says it needs to be unlocked. Until now it looked empty.
- Power schedule: there must be at least 10 minutes between power-off and power-on. Otherwise the NAS could stay off until the next day.
- Network: Holbox refuses an address the NAS cannot use (such as 127.0.0.5).
- Encrypted folder: after changing the password the window confirms the password change. Until now it said the folder had been created.
- Settings → System: the Appearance card no longer touches the cards below it.
- New folder: Holbox says clearly when the name already exists.
- English: the Updates tile on the Overview no longer cuts off its text.

## 1.72.5 (24.12.2026)

- A disk that was pulled out and put back: there is a "Bring online" button right at the disk, and bringing it back no longer ends with an error about unreadable capacity.
- Spare disk: when it takes over for a failed disk, Holbox says so. Once the original disk is back it offers "Return to standby", so the spare is ready for the next failure.
- New pool: the layout follows the recommendation when you add another disk. Until now it could stay unprotected even though a protected layout was recommended.
- New pool: names reserved by ZFS (mirror, raidz, spare, log…) are refused with a clear message.
- Shared folders: a share on a disconnected pool is marked "unavailable – pool not connected".
- Backups: when the target runs out of space, Holbox says so clearly. Double-clicking "Run now" or saving a backup no longer causes trouble.
- Deleting and disconnecting a pool, wiping a disk and rolling a folder back to a snapshot are confirmed by a short message.
- English: missing translations in Storage added.

## 1.72.4 (24.12.2026)

- Shared folders: when a new share is rejected (name already exists, nobody has access, wrong NFS address), no empty folder is left on the disk.
- NFS: Holbox refuses an invalid computer or network address. Until now it said "Share saved" but the share did not work.
- Shared folders: a share nobody can access after a user or group was deleted is marked "nobody has access".
- New folder: you can write to it from the File manager right away, even when it is not shared.
- Double-clicking Save for a share or a group, or "Snapshot now", no longer ends with an error.
- Overview: a locked copy of an encrypted folder in a local backup no longer asks to be unlocked – it is meant to stay locked.
- Action history: shares limited to selected people now list groups too.
- English: with a large number of snapshots, opening the Snapshots page no longer stops the translation of other pages.
- Phone: buttons above lists no longer touch the card below them.

## 1.72.3 (23.12.2026)

- Fix – a change of permissions on a shared folder now also applies immediately to computers that are currently connected (Windows and FTP/SFTP). When you remove a user's access, limit it to read-only or point the share to another folder, the old connection is closed. Until now it could keep using the original permissions and the original folder until it disconnected. Windows reconnects by itself, an FTP program may need to be reconnected manually. Other shares in Windows are not affected.
- Shared folders: the warning about two shares of the same folder now also says that you can move the existing files in the File browser.

## 1.72.2 (23.12.2026)

- Shared folders: when you pick a folder that another share already uses, Holbox warns you – both shares show the same files and different permissions do not keep them apart. It also tells you how to separate the files. Existing shares keep working unchanged.
- Diagnostics attached to a message to the author also warn about several shares using the same folder.
- New folder: Holbox refuses a name already used inside by a directory with files or by a file – the new folder would cover it and the files would not be visible.

## 1.72.1 (23.12.2026)

- Diagnostics attached to a message to the author: new "Shared folders" section – path, access, quotas and options of each folder, a warning when a shared folder lies inside another shared folder (whoever sees the outer one also sees the inner one) and an overview of which folders each user really sees in Windows and over FTP/SFTP. User and group names are replaced here too (user-1, group-1…).
- Shutdown: the shutdown page now says "In a moment you can unplug the NAS. Turn it back on with its power button."

## 1.72.0 (21.12.2026)

- Shutdown and restart: if virtual machines are running (Home Assistant, apps, your own computers), Holbox first shuts them down cleanly and shows the progress for each one on the shutdown page ("stopping… → off · 11 s"). Only then does it power off or restart.
- Apps: a stopped Home Assistant and stopped apps now show the same "OFF" state as virtual computers.

## 1.71.9 (21.12.2026)

- Disks: Holbox remembers the drawer order only for disks that are connected, belong to a pool or were connected in the last 90 days – old entries (e.g. from disks that were tried out) are cleaned up automatically. A removed pool disk keeps its position.

## 1.71.8 (21.12.2026)

- Network UPS: after the NAS is switched on, there is no more needless “Lost connection to the UPS” alert (followed right away by “restored”) when the connection comes up within the first minutes, before the network is ready. A real loss of connection is still reported, now after 5 minutes without connection.

## 1.71.7 (20.12.2026)

- Virtual computer: after reverting to a snapshot it shows “Running” right away – it used to say “Reverting” for a few more minutes although the computer was already running.
- Apps: the state on Home Assistant and app tiles is written the same way as on virtual computers (RUNNING, STOPPED…).

## 1.71.6 (19.12.2026)

- Overview: when several virtual machines run (Home Assistant, Docker apps, custom computers), the Apps tile shows how many and their names – before, only Home Assistant was shown.

## 1.71.5 (19.12.2026)

- Virtual computer: if it is just shutting down while an ISO is changed or ejected, the change is quietly saved for the next start – it used to show a technical error dump.

## 1.71.4 (19.12.2026)

- ISO library: the top of the page shows which pool the library is on and how much space is left; upload and download from a link say where the file is saved.
- There is now always one ISO library – **Change pool…** moves it with all files (copied, verified and only then the old folder is removed; virtual computers and the shared ISO folder are updated automatically). The confusing “Library on another pool too” option is gone.
- The ISO library shows the shared folder address only when it is really shared; otherwise it offers a Share on the network button.
- Pool choices for virtual computers list (and preselect) the pool with the most free space first, not alphabetically.

## 1.71.3 (19.12.2026)

- New virtual computer: the “Linux” and “Other system” choices are merged into one – **Linux and other systems** (install from an ISO or a ready-made disk image). They had the same settings; computers created earlier keep working unchanged.
- New virtual computer: the expanded Advanced section no longer closes by itself and the form is not overwritten while you fill it in; the NAS's USB disks and disk enclosures are not offered for passthrough (same as for Home Assistant).
- Expanded sections in Apps (e.g. Library on another pool too) no longer close when the page refreshes automatically.
- Holbox reliably recognizes the NAS's USB disks with any controller – also by a disk being visible through the device.
- The Overview does not report the ISO library as not backed up – the images can be downloaded again; it can be added to a backup job manually.

## 1.71.2 (19.12.2026)

- ISO library: when a download from a link fails, the message clearly says why (server error, server unreachable, out of space…), is translated into English and can be closed with a cross.

## 1.71.1 (19.12.2026)

- Virtual computer console: if it does not load completely when the window opens (interrupted connection, certificate change), the page reloads itself once and tells you what to do if needed – it used to stay black.

## 1.71.0 (19.12.2026)

- New: your own virtual computers in Apps – Windows 11, Linux or another system, separated from the NAS (it cannot reach its data or system). A wizard with presets sets everything up (for Windows 11 UEFI, Secure Boot and TPM 2.0, disk and network without drivers); install from an ISO or from a ready-made disk image (.img, e.g. an OpenWrt router). Network in the home network with its own address, separate (internet only) or none; memory, cores, disk size and USB devices can be changed later.
- Console in the browser: the virtual computer's screen in a new window (no extra software and no port opened to the network – only for the signed-in administrator), Ctrl+Alt+Del, full screen, scaling and "Type text" for passwords and commands.
- ISO library: installation images in an ISO folder on a pool – upload from the browser (large files too, resumes after a network drop), download from a link with a SHA256 check (packed .gz files unpack themselves) or copy into the shared ISO folder. An ISO can be swapped in a running computer like a CD; an inserted ISO cannot be deleted.
- Virtual computer: start and open the console with one button, shut down, restart and force off, disk snapshots (also automatically every day), revert to a snapshot, restore the disk from a backup, start with the NAS, clean shutdown when the NAS shuts down or on a power cut (UPS); a computer in the home network shows its IP address.
- The settings backup includes virtual computers too (with UEFI memory and TPM – Windows stays activated after a restore); disks are backed up with their pool.

## 1.70.2 (19.12.2026)

- Fix: after deleting a folder that already had a backup on another pool (e.g. a USB disk), the NAS reported a folder mount error at every start. The deleted folder's versions stay in the backup (you can still browse and download them in Browse and restore); they just no longer mount by themselves. The fix takes effect after the next backup.
- Backup: when a deleted folder is created again with the same name, the backup no longer warns that "the folder was reverted to an older state" but reports "the folder was created again" (the original folder's versions stay in the backup).
- Fix: a user who had a quota on a folder that was later deleted could not be deleted (error "zfs userquota").

## 1.70.1 (16.12.2026)

- Fix: the NAS could freeze while automatically unmounting snapshots – when several were unmounted at once (e.g. after a ransomware guard check during a large file change), NFS sharing stopped responding and backups to the NAS stalled until a restart. Snapshots are no longer unmounted automatically; they are unmounted when deleted by the schedule or when the NAS shuts down.

## 1.70.0 (16.12.2026)

- Rescue sheet: in Settings → Security you can print, at any time, one sheet (PDF) with everything needed to restore your data if the NAS burns, is lost or breaks – access to the cloud backup (with a QR code and commands for restoring without Holbox), the encrypted folders' passwords and a step-by-step restore guide. It is created only after entering the admin password, the NAS stores it nowhere and shows when the sheet is out of date; a switch turns the feature off completely (turning it back on needs the admin password).

## 1.69.12 (15.12.2026)

- Apps: an installed app tile has Open and Settings buttons (Settings opens the app management page), tiles in a row have the same height and memory is split per app (each in its own colour, the app environment separately) with a legend and how much is left for the NAS.
- Home Assistant: USB disks and disk enclosures are no longer offered among USB devices in its settings – passing one would take a disk away from the NAS (and, since devices are passed by type, all identical enclosures at once); the server refuses it as well.

## 1.69.11 (15.12.2026)

- Users: access to shared folders is listed one below another – the folder name with its right next to it (write, read); the same for groups.
- Recycle bin: the summary in one calm strip (In the bin, Automatic deletion, Enabled for), icons for files and folders, “X d ago” next to the deletion date and sizes aligned right.
- Ransomware guard: a summary at the top (how many folders it watches, when the last alarm was), a narrower sensitivity choice, watched folders in columns, and in previous alarms “X d ago”, the user in bold and restored files in green.

## 1.69.10 (15.12.2026)

- Storage and disks: larger, bolder pool name, buttons (Data check, Expand…, ⋯) and usage line in the pool frame – easier to read.
- Storage and disks: the frames of further pools are no longer green and orange (those mean “OK” and “warning”) but cyan, pink, indigo and teal – a pool colour is never mistaken for a status.
- Folders: a clearer page – each pool has its own header with usage and free space, folders are indented below it with an icon (without repeating the pool name), and the used space has a small bar: with a quota it shows how full the quota is, without one the share of the pool.
- Shared folders: the folder shown without the technical path, and each connection address labelled with its system (Windows, Mac / Linux, NFS) with a Copy button.
- Shared folders: shares are grouped by pool (a header with the number of shares, alphabetical inside), the Folder column no longer repeats the pool.
- Users: initials next to the name, a “main account” label, space in folders without a quota summed up in one line with a breakdown on click, and group members shown as labels with initials.
- Snapshots: settings and list grouped by pool and folder; each folder shows its setting, how many snapshots it has and how much space they take; the list shows the three newest with older ones on click, and “X h ago” next to the date.
- Backup: values sit right next to their labels, the last backup shows how long ago it ran, a job with an error or waiting for its disk has a coloured edge; folders not backed up on purpose are listed one below another, grouped by pool.
- On the Notifications page the browser no longer fills the saved sign-in name into the search box.

## 1.69.9 (15.12.2026)

- Overview: new performance charts – smooth scrolling, an axis that adapts without jumping, a grid with values, network and disks mirrored (download and read up, upload and write down), min · avg · max below each chart, and hovering shows the same moment in all four charts.
- Disk trays: the full serial number is visible on the label – long ones are split over two lines.

## 1.69.8 (15.12.2026)

A clearer look for your disks, requested by users.

- Storage and disks, Overview: every disk now looks like a real hot-swap tray in a server. The lever colour shows which pool the disk belongs to, the lights show its status and activity, and the label shows capacity, type and serial number – the same as on the sticker on the disk. Temperature and wear are right on the tray, so you can see at a glance which disk is nearing the end of its life and more.
- The system disk has its own place: on the Storage page a slim strip below the pools with all the key details and a SMART button, on the Overview it is separated from the data disks by a line. The pools fit side by side and the system disk is never mistaken for a data disk.

## 1.69.7 (15.12.2026)

- Ransomware guard: a newly created shared folder is watched immediately (before, only after about a minute).
- NFS: after a user quota is removed, NFS can write again to files and folders that users uploaded while the quota was set (before, NFS could only read them).
- NFS in a folder with quotas: files and folders uploaded over NFS can now be overwritten via Windows sharing, FTP and SFTP – Holbox immediately adds write access for other users (the NFS computer creates them read-only for others). Files uploaded over NFS earlier are checked once too.
- NFS: subfolders created on the Folders page are visible over NFS including their content (before, they appeared empty and could not be written to).

## 1.69.6 (15.12.2026)

- About Holbox NAS window: added quotas over FTP and SFTP and the ransomware guard restore; the “Not done yet” section was removed.

## 1.69.5 (15 Dec 2026)

- FTP and SFTP: folders where a user has a quota can be written to over FTP and SFTP again (previously they were read-only for everyone). Files uploaded by a user with a quota count towards it just like in Windows, and once it is used up Holbox refuses further files.
- Ransomware guard: restore after an attack no longer deletes new files that the user uploaded shortly before the attack and that were not in a snapshot yet (both Windows sharing and FTP). It only removes ransom notes and encrypted copies of files whose original was put back. Other new files stay in place and Holbox reports how many there are.

## 1.69.4 (14 Dec 2026)

- Syncthing: the ransomware guard's bait files and the share's recycle bin are not synced to paired devices – Holbox sets them as default ignored files, so every newly added folder gets them (for an existing installation after updating Syncthing in Apps).

## 1.69.3 (13 Dec 2026)

- Settings backup on pools: each pool keeps the last 3 settings backups (previously 10); older ones are deleted with the next backup.
- Drop-box antivirus: two virus database updates no longer collide at startup (the update service then showed as failed in diagnostics).

## 1.69.2 (13 Dec 2026)

- Ransomware guard: restore after an attack removes the encrypted copy of a file only when the original was put back. Files created after the last snapshot therefore stay at least in their encrypted form instead of disappearing completely.
- Factory reset now also cancels share links (otherwise old links would work again after the pool is imported), turns off FTP and SFTP and deletes the stored cloud backup credentials.
- Disk replacement: the “disk removed” notice that ZFS sends after a finished replacement is no longer shown as an error when the pool is healthy.

## 1.69.1 (13 Dec 2026)

- Settings backup on pools: saving can be started right away in Settings by entering the administrator password – no need to log out and back in (e.g. after an update).
- Ransomware guard: when ending a false alarm you can delete the alarm snapshots right away (option in the Unblock and end the alarm window, pre-ticked if no files were restored) – they no longer stay in the snapshot list.

## 1.69.0 (13 Dec 2026)
- **Settings backup on pools:** after every settings change Holbox also saves an encrypted settings backup to all data pools (hidden folder, last 10 backups). If the system disk fails or you reinstall Holbox, just import the pool – the first-run wizard and the window after a pool import find the backup and offer to restore it (you choose what to restore). The backup is opened with the administrator password that was valid when it was made. Settings → System → Settings backup on pools lists the backups and allows a manual restore.
- **Pool attached later:** Holbox does not overwrite a pool from another Holbox or one with a newer backup until you decide (Restore settings / Don't use, save here). Shared folders restored before their pool was attached start working right after the pool import.
- **Disk with an importable pool:** when you connect a disk with a pool that can be imported, Holbox announces it in the bell.
- **Ransomware guard:** copying old backups to the NAS (e.g. from Dolphin) could raise a false alarm and block the computer – old files with extensions such as .XXX (e.g. from DOS) were taken for ransomware. Finishing a copy (file.part → file) now counts as uploading a new file, also for short names without an extension, and generic extensions of long-dead ransomware (.xxx, .aaa, .abc, .ccc, .micro, .stop, .pay…) were removed from the list of suspicious ones. Real renaming of files to .locked, .encrypted etc. is still caught as before.

## 1.68.5 (11 Dec 2026)
- **Remote access:** after “Cancel” during the Tailscale login, the card kept showing a login link that did nothing (Tailscale was stopped) – it now shows the Turn on button, which gives a new valid link.

## 1.68.4 (11 Dec 2026)
- **Lost connection:** instead of the technical message “Failed to fetch”, the administration now clearly says that the connection to the NAS was interrupted and that you should reload the page and confirm the certificate again if asked – this happens after the NAS address changes or Tailscale connects, when the NAS renews its certificate.
- **Administration certificate:** after disconnecting Tailscale (or when the NAS loses an address) the NAS no longer needlessly issues a new certificate, so the browser does not report a connection error. A new certificate is issued only for a new address or NAS name.

## 1.68.3 (11 Dec 2026)
- **First setup:** after a clean installation, the first-setup wizard (creating the administrator account) was replaced by the login screen after a few seconds – and the administration could not be reached. The wizard now stays on screen.
- **First setup:** the administrator account step now clearly says that you create a new name and password for the administration (at least 8 characters) and that it is not the password entered during installation; a short password is rejected right away.

## 1.68.2 (11 Dec 2026)
- **Two-factor authentication:** the lost-phone hint now says that root can log in over SSH with a key only (since 1.68.1) – otherwise run the command at the monitor and keyboard.
- **Drop box antivirus:** after the NAS started, the clamav-freshclam-once service sometimes failed (two services updated the virus databases at once) – the redundant second service is now disabled, databases keep updating as before.

## 1.68.1 (11 Dec 2026)
- **SSH security:** logging in to the system over SSH now works with a key only, never a password – guessing passwords over SSH is pointless. Signing in to the Holbox administration (name, password, optionally two-factor), shares, Holbox FTP/SFTP and backups/pairing between Holboxes work unchanged. If you really need a password for SSH, allow it in `/etc/ssh/sshd_config.d/00-holbox.conf` – updates will not overwrite your change.

## 1.68.0 (10 Dec 2026)
- **PDF service report:** every month the NAS writes a clear report on its own – overall verdict and recommendations, system, pools and their growth over the month (with a chart), data check, disks (SMART), backups, snapshots, notifications in the period, UPS and security. You will find it on the Notifications page; you can also create one right away and have it sent by e-mail as an attachment or to Telegram. Useful for your own overview and for an administrator looking after a NAS for someone else.
- **Administration security:** the administration now sends a Content-Security-Policy, Referrer-Policy and Permissions-Policy – the browser runs only Holbox's own scripts, the page cannot be embedded in another site and the NAS address is not sent to other sites. The security test results (OWASP ZAP, Lynis, manual tests) are published on the Holbox website.
- **Ransomware guard:** a bulk upload of new files (e.g. syncing many photos via Syncthing) right before an automatic snapshot no longer raises a false alarm – only a snapshot taken before the change decides whether a file was "overwritten".

## 1.67.3 (10 Dec 2026)
- **Disk spin-down:** after a clean install, the first boot no longer logs an hd-idle service error in the logs and diagnostics (the service stays off until you set up spin-down).

## 1.67.0 (7 Dec 2026)
- **Share links:** send a file or a whole folder to anyone with a link – no account or app needed, just a browser (Sharing → Share links, or the button next to a file in the File Browser). A link can have a password, an expiry (1 day to 1 year) and a maximum number of downloads; a folder can be downloaded file by file or as a ZIP, and interrupted downloads can be resumed. A link can be disabled or removed at any time and Holbox shows how many times it was downloaded. Every link also has a QR code.
- **File drop box:** a link through which anyone can send you files straight into a chosen NAS folder – they drag them into the browser window and see the progress, speed and time left. Existing files are never overwritten (the same name gets “(2)”); you can set a maximum file size and total size, a password and an expiry. When the upload is finished you get one summary notification. Optionally, files are checked with the **ClamAV antivirus** – an infected file is not saved and you get a notification (the antivirus is installed only when you switch it on).
- **Links from the internet:** links work in your network right away; from the internet via your own Tailscale Funnel with one switch (no ports opened on the router). Only the link page is reachable from the internet, never the NAS administration. Repeated wrong passwords block the link for a while.
- **Space analyzer:** the Space usage page shows the pool in a single bar – data, snapshots, virtual disks and free space – and warns when snapshots hold a lot of deleted data. The **Explore** button next to a folder scans all files and shows a **folder map** (click to go inside), the **largest files**, **old large files** (over 1 GB, unchanged for two years), **duplicates** (identical content verified by checksum, regardless of the name) and a breakdown **by type** (photos, video, archives…). A file can be opened in the File Browser or deleted to the Recycle bin right away; Holbox tells you when the space is really freed (recycle bin, snapshots – “in X days at the latest”). The scan runs at low priority, the NAS keeps working normally.
- **Remote access:** Tailscale Funnel ingress nodes no longer appear in the device list.

## 1.66.3 (6 Dec 2026)
- **iSCSI disks:** a 1 GB disk could not be created (“size 1 GB – 1 PB” message) – fixed; the same for resizing a disk.
- **Updates:** when the latest version is installed, the button now says “You have the latest version” instead of a greyed-out “Update to” with the same version.

## 1.66.2 (5 Dec 2026)
- **Domain (Active Directory):** the domain admin account can now be entered as `DOMAIN\name` or `name@company.com` when joining – it used to be rejected with a confusing “enter name and password” message.
- **FTP and SFTP:** the SFTP port can no longer be set to a port used by another NAS service (such as NFS or iSCSI) – FTP and SFTP would then fail to start. Holbox tells you to pick another one.
- **System logs:** an unneeded NFS service (blkmapd) logged a pointless error at every start – the service is now disabled.

## 1.66.1 (3 Dec 2026)
- **Shared folders:** domain users and groups had a distracting white frame in the share list – fixed.

## 1.66.0 (3 Dec 2026)
- **Domain (Active Directory):** Holbox can join a company Active Directory domain (Advanced → Domain). Enter the domain controller address and a domain admin account; Holbox first shows what it found on the network and only then joins. Shared folders then accept domain users and groups (search by name) with read & write or read-only access. Computers in the domain open the folders without typing a password, others sign in with their company name and password. Local Holbox users keep working. The ransomware guard and the change log show domain users by their name. Leaving the domain restores the original settings. FTP and SFTP stay for local users only.

## 1.65.0 (3 Dec 2026)
- **Appearance:** Settings → System now lets you pick the look of the admin – besides dark, teal and light also retro looks like old monitors: **Hercules amber**, **Hercules green**, **black and white** and **CGA**. Fixed-width font, sharp corners and subtle screen scanlines; errors blink so they stand out even in a single-colour look. The browser remembers the choice.

## 1.64.1 (3 Dec 2026)
- **Ransomware guard:** an attack through Windows sharing in a folder synced by Syncthing could, under heavy load, be attributed to Syncthing instead of the attacker – now the real user and computer are always blocked.
- **Home Assistant:** installing with a 32 GB disk failed with the newest Home Assistant OS and left the disk behind, so the install could not be retried – fixed.
- **Updates:** in English the “What's new” heading stayed in Czech – fixed.

## 1.64.0 (3 Dec 2026)
- **FTP and SFTP:** shared folders can now also be reached with programs like FileZilla, WinSCP or Total Commander. Turn it on on the Shared folders page (FTP and SFTP card): encrypted FTP (FTPS, port 21), optionally also unencrypted for old devices, and SFTP (over SSH, port 2222 – can be changed). The same users sign in with the same password and permissions as in Windows; everyone sees only their own folders and writes only where they have “read and write”. Five wrong passwords within 10 minutes block the address for half an hour (FTP and SFTP); a computer blocked by the ransomware guard cannot connect and its open connections are closed. **The ransomware guard watches FTP and SFTP too** with the same rules – on an attack it blocks the user and the computer and restores the files from a snapshot; mass changes over FTP in a folder synced by Syncthing are not mistaken for Syncthing. The recycle bin, snapshots and the guard's decoy files are not visible over FTP. Interrupted uploads can be resumed. The server is installed only when first turned on. Users created before FTP was turned on need to set their password once more (the card lists them).

## 1.63.13 (2 Dec 2026)
- **File search (Restore…, Snapshots):** two searches started at the same moment (e.g. in two browser windows) could freeze access to snapshots until the NAS was restarted – a ZFS bug when browsing snapshots concurrently. Holbox now runs only one search at a time; the second one immediately says a search is already running.

## 1.63.12 (2 Dec 2026)
- **Apps in VMware:** in the apps network check, Holbox in VMware reminds you to allow *Promiscuous mode* and *Forged transmits* on the vSwitch – without them the app virtual machine (Home Assistant, Immich, Syncthing) gets no network.

## 1.63.11 (2 Dec 2026)
More fixes from testing Holbox on VMware ESXi:
- **Pools after a restart without disk serial numbers:** when disks in VMware have no serial number (no `disk.EnableUUID`) and their order changes after a restart, the pool was not connected and had to be imported by hand. Holbox now recognizes such disks by their place on the disk controller and the pool connects by itself – also a pool created in an older version (on the first start it switches to stable disk names).
- **Disk spin-down:** a VMware virtual disk is no longer offered for spin-down as a hard disk.
- **Apps in a virtual machine:** when Holbox runs in a VM without nested virtualization, Apps no longer advise “turn on virtualization in BIOS” but tell you what to set in VMware or Proxmox.
- **First-setup wizard:** in VMware the `disk.EnableUUID` notice is also shown in the Storage step.
- **New version in the menu:** when a new Holbox version is available, a red dot (previously blue) shows next to Updates in the left menu so it is not overlooked.
- **Updates page:** the progress of the last update and “What's new” are right below the version overview, above the Maintenance and rollback section.

## 1.63.10 (1 Dec 2026)
Fixes from testing Holbox as a virtual machine on VMware ESXi:
- **Disk status in VMware:** a VMware virtual machine has a floppy drive that Holbox treated as a disk – the disk health check reported an error because of it (pool wizard, check after an update). Floppy drives are no longer listed as disks and a single unusual device no longer breaks the health check.
- **Importing a pool from disks without a serial number:** “Import pool” finds a pool even on disks that have no serial number (VMware without the `disk.EnableUUID` setting). Previously it did not find it, although the data on the disks was fine.
- **Notice in VMware:** when the disks in VMware have no serial number, Storage advises setting `disk.EnableUUID = TRUE` in the virtual machine – without it pools may not reconnect by themselves after a restart.

## 1.63.9 (1 Dec 2026)
- **Holbox in a VMware ESXi or Hyper-V virtual machine:** virtual disks are shown as “virtual” in Storage and the pool wizard (previously as HDD) and Holbox no longer tries SMART on them – the disk in the grid no longer offers the disk health window, which has nothing to show in a VM. Physical disks are not affected.

## 1.63.8 (30 Nov 2026)
- **Sharing – cleanup:** Samba no longer has Debian's default sections for home folders and printers (Holbox does not use them) and printing over Samba is off. Shared folders are unchanged.
- **UPS on another computer:** starting UPS monitoring no longer logs an error about the missing file `nut-common-tmpfiles.conf`.

## 1.63.7 (30 Nov 2026)
- **Cloud backup without internet:** when the NAS cannot reach B2 (internet or DNS outage) or the key stopped working, the backup notices within half a minute and says clearly what is wrong. Before, it waited 3 minutes and ended with the technical message “Command … timed out after 180 seconds”.
- **NAS key for network backups:** the label at the end of the key is `holbox@<NAS name>` instead of the old `archa-nas@…`. An existing key is only relabelled – it stays the same, nothing needs changing on target servers.

## 1.63.6 (29.11.2026)
- **Immich install – tidier window:** the “New folder Immich in the pool” and “Existing folder” options keep their label on one line with the pool/folder choice aligned next to it (before, the label broke into three lines).

## 1.63.5 (29.11.2026)
- **File manager – refresh after deleting:** after deleting (and any other quick task that finishes at once) the panes refresh by themselves – a deleted folder no longer stays visible until the page is reloaded.
- **File manager – help about the recycle bin:** the help no longer says deleted items always go to the recycle bin. They go there only where the share has the recycle bin on; elsewhere deleting is permanent (the dialog warns you, the pane footer says “no recycle bin”).

## 1.63.4 (29.11.2026)
Fixes from a full test as a user (SMB from a computer, new user, quotas, recycle bin, snapshots, DLNA, simulated ransomware):
- **Ransomware guard – restoring a new folder:** when an attack hits a folder that has no snapshot older than a minute before the attack yet (e.g. created just now), the restore uses the last snapshot before the first suspicious change. Before, such a folder was skipped.
- **Guard – honest restore result:** when a folder has no snapshot from before the attack at all, the guard page says so (how many files in which folder could not be restored and what to try next). Before it said “Restored: 0 files” as if it were done.
- **Guard – affected folders:** the list also shows folders touched right after the alarm (before only those up to the moment of the alarm).
- **Guard – two alarms in a row:** the restore after a second alarm no longer touches changes belonging to the previous, already ended alarm.

## 1.63.3 (29.11.2026)
- **File manager – keyboard right away:** when the manager opens, the cursor is already in the left pane, arrows work without clicking into the window. The keyboard cursor stays in the pane after closing a dialog (copy, rename…) and after the Reload, Swap and Same folder buttons.

## 1.63.2 (29.11.2026)
- **File manager – Help:** the **Help** button in the manager's toolbar clearly shows what the manager can do, what it does not do (so nothing breaks: datasets, snapshots, the recycle bin, backups, shares and permissions stay untouched) and all keys and mouse controls.
- **Manager toolbar on one line on a normal monitor:** the F5–F8 key labels hide on narrower screens (they stay in the help and in the button tooltips).

## 1.63.1 (29.11.2026)
- **File manager – fast moving in a big folder:** arrows, Space, clicking and selecting no longer redraw the whole pane, only the affected rows change. In a folder with thousands of photos the cursor moves instantly (5,000 files: under 1 ms per step).

## 1.63.0 (29.11.2026)
- **File manager – two panes:** the File browser has a **Browse / File manager** switch. The manager has a left and a right pane like Total Commander: select files and folders in one pane and **copy** or **move** them to the folder in the other – right on the NAS, without going over the network, and the computer does not have to stay on. Works between folders and between pools.
- **Copy progress:** the task runs on the NAS in the background – it shows percent, file count, GB, speed and the time left; it can be stopped. When you go to another page, the progress is shown in a box at the bottom right. At the end there is a summary of anything that failed (e.g. a file without permission).
- **Name conflicts:** when a file with the same name already exists in the target, choose **Skip**, **Keep both** (the new one gets “… (kopie)”) or **Overwrite**. Overwriting happens at once – an unfinished file never replaces the old one.
- **Rename, New folder, Delete:** deleted items go to the share's **recycle bin** (bring them back on the Recycle bin page); for a folder without a recycle bin the dialog warns that deleting is permanent.
- **Commander-style controls:** Tab switches pane, arrows, Space/Insert selects, Enter opens, Backspace goes up, Ctrl+A all, F5 copy, F6 move, F7 new folder, F2 rename, F8/Delete delete; drag to the other pane = copy (with Shift move). Works on phones too (panes stacked).
- **Safe:** tasks run as the share user, not as the system administrator – they may do only what a share may. Separate NAS folders (datasets), snapshots, the recycle bin and backups are not moved or deleted in the manager; locked encrypted folders and backup targets are read-only; share settings and folder permissions are not changed. New files get the same permissions as when copied over the network. The ransomware guard does not count the manager's own copying as an attack (only for the items the task works with).
- **Fast:** a copy within one pool uses ZFS block cloning (hundreds of MB in a fraction of a second, no extra space), a move within one NAS folder is instant.

## 1.62.3 (29.11.2026)
- **New share – snapshot option:** when you create a new folder right in the New share window, there is an **Automatic snapshots** checkbox (on by default) – the same as in New folder. Before, snapshots were always turned on.
- **Updates:** the UPDATE SYS+NAS button no longer shows a package count (Holbox always updates straight to the newest version; the system package count is still on the Debian system card).

## 1.62.2 (29.11.2026)
- **Ransomware guard – copying photos without a false alarm:** programs that copy into a temporary file and rename it at the end (Linux file managers "photo.jpg.part" → "photo.jpg", browsers, rsync) no longer trigger an alarm. Uploading a new file does not count; it counts only when it overwrites a file that was already on the NAS.

## 1.62.1 (29.11.2026)
- **Apps – one change at a time:** while one app is being installed, updated or removed, another can be changed only afterwards (they share one environment – running both would overwrite settings).
- **Virtual machine memory:** Home Assistant memory settings now count the app environment too (before you could assign more memory than the computer has).
- **For TVs (DLNA):** a share change saved while DLNA was being set up is no longer lost – it is applied right after.
- **Ransomware guard:** alarms from shares and from Syncthing at the same moment no longer create two overlapping alarms.

## 1.62.0 (29.11.2026)
- **For TVs (DLNA):** a shared folder can be ticked **For TVs (DLNA)** – its films, music and photos then show up on TVs, Kodi, VLC and other players in your home network, no setup. Read-only, the recycle bin and snapshots are hidden. MiniDLNA is installed only when first turned on. The Shared folders page has a card with the status, file counts, the name shown on the TV and Scan again.
- **Ransomware guard for Syncthing too:** folders synced by Syncthing are watched right on the disk (Syncthing does not write through shares). If an infected computer starts encrypting files through sync, Holbox stops Syncthing at once, takes a snapshot and the files can be restored with Restore – including changes that arrived just after the alarm. Syncthing starts again when the alarm ends. Bait files are in Syncthing folders too.
- **Settings backup includes apps:** the app environment (Immich, Syncthing) is saved in the settings backup; after reinstalling the NAS and importing the pool it starts from its own disk with the app settings and passwords. The file with app passwords is readable only by the system.
- **Fix – guard state under concurrent writes:** when several parts wrote the guard state at once (restore and watching), the file could get damaged and the alarm could not be ended. Writes are now always complete and locked.

## 1.61.0 (28.11.2026)
- **Immich and Syncthing added, as users often asked:** new apps right in Holbox – Immich for photos and videos from phones and Syncthing for syncing folders between computers and phones. They install with a wizard in a few clicks (with progress like Home Assistant), details below.
- **Apps as tiles:** the Apps page shows installed apps at the top and the catalog below. Home Assistant is one of the tiles – a click opens its page unchanged. At the bottom a memory overview: how much the apps take and what is left for the NAS.
- **Immich (photos from phones):** like Google Photos, but at home – the phone app (Android and iPhone) uploads photos and videos to a NAS folder by itself, search by content, faces, map. The wizard asks where to store photos (a new Immich folder or an existing one) and you can add photos already on the NAS – read-only.
- **Syncthing (folder sync):** chosen NAS folders kept the same on computers and phones, without a cloud. Holbox creates the login for its web UI.
- **Always the latest version:** apps are installed and updated to the latest release (Immich from the official release files). Before every update Holbox saves a snapshot, so you can go back.
- **Safely separated:** apps run in a separate Docker environment (its own Debian 13 virtual machine) – they cannot reach the NAS system and see only the folders you pick. None of it is installed beforehand: it is downloaded with the first app (a wizard with progress like Home Assistant). The environment disk lives in the pool, covered by snapshots and backups.
- **Updates:** the button that updates both the system and the NAS is a larger two-line tile **UPDATE / SYS+NAS** (with the number of pending updates) – formerly “Update everything (system and NAS)”.

## 1.60.0 (28.11.2026)
- **Diagnostics with a message to the author:** in the 💬 dialog (new message and reply) you can tick **Attach diagnostics** – disk and SMART status, pools, services, backups and updates, notifications from the last week and errors from the logs of the last 24 hours. The author sees straight away what is going on and does not have to ask. It is off by default and **What will be sent?** shows exactly the text that is sent.
- **Sensitive data is replaced already on the NAS:** IP and MAC addresses, e-mails, the NAS name, user names, serial numbers (the last 4 characters remain), keys, tokens and passwords. File names are not sent (paths only up to the first folder), nor the change log of shares or ransomware guard records. On the author's server the diagnostics are deleted automatically after 30 days, with the message even sooner. Described on the privacy page.

## 1.59.1 (28.11.2026)
- **Search in the top bar:** on a computer the Search… field sits in the top bar right next to the version (results open below it); on a phone it stays in the opened menu. On narrower screens the HOLBOX NAS wordmark hides (logo and version stay) so everything fits on one line.

## 1.59.0 (28.11.2026)
- **Search:** at the top of the menu there is a **Search…** field (also opens with **Ctrl+K** or **/**). It finds functions and settings by the words people actually type – e.g. “password”, “static ip”, “telegram”, “blink” or “cloud price” – even without diacritics and with a small typo. A click opens the right page (including the Settings tab), scrolls to the spot and briefly highlights it, or opens the dialog straight away (New user, New pool…).
- **Finding things in your NAS:** the same field finds folders, shares, users, groups, disks (by bay, size or the end of the serial number), pools, backup jobs and iSCSI disks – a click opens their settings or the disk health. The last row passes a file search to **Restore…** (files, recycle bin, snapshots and backups). Works with arrow keys and Enter; on a phone the field is in the opened menu.
- **Folders not backed up on purpose:** the undo button wording was polished (Czech: „Znovu upozorňovat“).

## 1.58.6 (28.11.2026)
- **Folders not backed up on purpose:** in the Overview a folder marked “not covered by any backup” has a **Don’t back up** button – the folder (and its subfolders) is no longer reported. Useful for folders that are themselves a backup of another machine, or for data that is easy to get again. The list is on the Backup page, where **Report again** undoes it; it is also saved in the settings backup.

## 1.58.5 (28.11.2026)
- **Home Assistant – restoring a snapshot with progress:** after clicking Restore you see what is happening – steps Clean shutdown → Restoring the disk to the snapshot → Starting the virtual machine → System start → Home Assistant start, with a progress bar and time (before it looked like nothing was happening). The restore runs in the background, you can even close the page.

## 1.58.4 (28.11.2026)
- **Deleting a backup from the cloud:** when deleting a cloud backup job you can tick **Also delete the whole backup in the cloud** (confirmed by typing the job name). Holbox deletes all files of the backup from the bucket in the background, including hidden old versions, so nothing is billed for it any more; the result arrives in the bell. Other data in the bucket stays.

## 1.58.3 (28.11.2026)
- **Backup:** the “Job enabled” checkbox is now called **Back up on schedule (job enabled)** – clearer that unticking only pauses scheduled backups (a backup can still be run manually); it has nothing to do with full / incremental backups.

## 1.58.2 (28.11.2026)
- **Ransomware guard decoys hidden:** `_holbox_hlidac.*` files no longer show in the File browser, when browsing snapshots and backups (USB disk, another Holbox, cloud), in downloaded ZIPs or among the largest files in What takes up space. They are not uploaded to the cloud backup. The guard still uses them – they stay in the shared folders.
- **Cloud backup fix:** monthly versions were not counted when pruning – after 30 days only daily ones would remain. Monthly versions are now kept too (12 by default). The encryption password stays in NAS memory only during the backup.
- **Cloud backups in the English UI:** error messages (B2 key, password, bucket…) in English too; restores from the cloud are written to the Change log.
- **Browsing a cloud backup:** when the window was not closed properly last time, opening a version cleans up by itself and works.

## 1.58.1 (28.11.2026)
- **Cloud backup:** the guide in the window describes the Backblaze bucket name more precisely (letters, digits and hyphens only, no spaces, unique across Backblaze, e.g. holbox-backup-smith-2026), Object Lock off and the Lifecycle setting. Spaces in the bucket name turn into hyphens as you type. The window has the full step-by-step guide – what to fill in and tick in Backblaze for the bucket and the key (Private, Object Lock off, Lifecycle “last version only”, key for the bucket only with Read and Write).

## 1.58.0 (28.11.2026)
- **Cloud backup (Backblaze B2):** a new **Cloud** tile on the Backup page. Data is encrypted in Holbox already (neither Backblaze nor anyone else can read it without the password), the first backup uploads everything, every later one only changes – and every version is still complete. Keeps daily versions (30 days by default) and monthly ones (12 months), optional upload speed limit.
- **What it costs:** the backup card shows how much the backup uses in B2 (including hidden old versions B2 bills), an estimated monthly price (first 10 GB free, the price per TB can be changed), a history chart and an optional warning when a monthly amount is exceeded. Holbox sets the bucket to the cheapest option itself (deleted files are not billed) – if the key does not allow it, it shows how. Old versions are pruned so that at most 2 % unused space stays in the cloud.
- **Restore from the cloud:** Browse and restore… – pick a version, browse folders, put a file or folder back to its original place (nothing is overwritten) or download it (a folder as ZIP).
- **Rescue sheet:** after creating the backup you download a sheet with the encryption password and keys. With it you restore the backup even on a new NAS after a fire or theft – Holbox finds “Continue an existing backup” in the bucket itself.

## 1.57.2 (28.11.2026)
- **Growing a pool by replacing disks:** offers disk sizes that are actually sold (SSD and HDD, from 240 GB) and preselects roughly twice the current disk (e.g. 480 GB → 960 GB, 256 GB → 500 GB). At the top a quick comparison of about 2×, 4× and 8× larger disks with the resulting space – click to select. Added a note that it is only an estimate and any disk of the same size or larger can be used.

## 1.57.1 (28.11.2026)
- **Space usage:** the **Explore** buttons are in their own column in the middle of the row, neatly aligned – regardless of the folder name length.

## 1.57.0 (28.11.2026)
- **What takes up space:** each folder on the Space usage page has an **Explore** button. Holbox goes through all files in the folder in the background and shows which subfolders take up the most space (with bars and file counts); you can click deeper into them and see the largest files in the folder and in the whole folder. The result is kept and can be rescanned at any time.
- **Growing a pool by replacing disks:** the ⋯ menu of a pool has **Grow by replacing disks…**. After choosing the size of the new disks it calculates how much space the pool gains, which disks to replace and in what order (each with a Replace… button) and how to proceed. When the disks already have unused space after a replacement, Holbox shows it at the pool and uses it with one button.
- **Fix – the pool did not grow by itself after replacing disks with larger ones:** when autoexpand was off during the replacement (e.g. an imported pool), Holbox did not grow the pool after the resilver – the command got the partition path instead of the whole disk and ran before the old disk was detached. It now uses the whole disk and retries after 30 s.

## 1.56.7 (27.11.2026)
- **Find disk:** the disk health window (click a bay) has a **Find disk** button. The disk is read in one-second bursts for a minute, so its light in the case blinks regularly (1 s on, 1 s off) and you can tell which physical disk it is – for example before a replacement. No data is changed, and blinking can be stopped.

## 1.56.6 (27.11.2026)
- **Disk position lock:** the Disks in NAS card on the Storage page has a lock – red **Locked** / green **Unlocked**. Locked disks cannot be accidentally dragged to another position and their location in the case cannot be changed (the ◀ ▶ arrows and the pencil disappear). Replacing a failed disk in the same bay still works while locked. The lock is also saved in the settings backup.

## 1.56.5 (26.11.2026)
- **Notification after a data check:** fixed Czech grammar in the message about resetting old disk errors. Resetting errors after a brief disk disconnect and self-repair of damaged data re-verified on the test NAS (disk removed and returned, damaged data, manual check).

## 1.56.4 (25.11.2026)
- **Old disk errors disappear after a clean data check:** when a USB disk briefly disconnects (loose cable), ZFS remembers the read/write errors and the pool kept showing a warning until the user clicked Clear errors. Now, when a manual or scheduled data check finishes without errors and had nothing to repair, Holbox resets the error counters itself and the notification says for which disks. If errors return on the same disk within a month, it warns right away.

## 1.56.3 (23.11.2026)
- **An SSD in a USB enclosure is not a hard disk:** some USB enclosures report that the SSD is “asleep” and Holbox then listed it in the Hard disk spin-down card as a mechanical disk. It now also uses the kernel's information that the disk does not spin.
- **Disk type on a label in the bay grille** (SSD / HDD / NVMe) – on the Storage page and in the Overview.
- **TRIM card:** the number of disks on which a full TRIM has not run yet was shown wrongly (always zero) – fixed.

## 1.56.2 (23.11.2026)
Fixes after a thorough test from the user's point of view (folder, user, network, trash, snapshots, restore, backups, quotas, ransomware guard).
- **Deleting a shared folder:** it used to stop with “the dataset is shared – remove the share first” and the user had to go elsewhere. Now the dialog says which share will be removed and deletes both. The dialog shows a friendly name (Pool 1 / Family) instead of the technical one.
- **Disk type in the bays too:** SSD / HDD / NVMe next to the disk size.
- **TRIM card:** when a full TRIM has not yet run on all disks of a pool (e.g. after enabling TRIM via a USB adapter), it says on how many. On phones the pool row did not fit the width – fixed.
- **Number forms:** correct Czech plural forms in Trash, Storage, restore from backup and the ransomware guard; in English “1 item” instead of “1 items”.

## 1.56.1 (23.11.2026)
- **TRIM via a verified USB adapter right away in the pool:** ZFS only checks TRIM support when it opens a disk, so pool disks kept showing “TRIM unsupported” after a successful adapter test. Holbox now reopens the pool on the fly in that case. After the NAS starts, TRIM is enabled for verified adapters as soon as the disk appears, before the pools are imported.

## 1.56.0 (23.11.2026)
- **TRIM for SSDs:** the Storage page has a new TRIM for SSDs card. Holbox turns on continuous TRIM for pools with SSDs and runs a full TRIM once a month (a missed run catches up after the NAS is switched on). SSDs therefore keep their write speed and wear less. Pools made only of mechanical disks are not changed. TRIM can be switched off and a full TRIM can also be started with a button.
- **Disk type HDD / SSD / NVMe:** the disk list has a new Type column. The type comes from SMART (rotation rate), not from the kernel flag, which USB enclosures often report wrongly for SSDs. The pool creation wizard uses the correct type too.
- **TRIM via USB adapters:** many USB adapters do not pass TRIM by default. The card shows them and can safely test, on an empty SSD in the adapter, whether the adapter translates TRIM correctly (it writes and erases 3 MiB and checks the surrounding data stayed intact). If the test passes, TRIM is turned on for all disks in adapters of the same type, including those in pools.

## 1.55.8 (23.11.2026)
- **SMART – more reliable unreadable-sector check:** the check after one hour could land exactly on another short SSD “blip” (0 → 1 → 0 → 1) and send a needless alert. The check now runs after about 70 minutes, reads the count several times, one minute apart, and stays silent if the disk reported in the meantime that the sector was gone. Sectors that really persist are still reported.

## 1.55.7 (22.11.2026)
- **Disks – unreadable sectors shown in yellow first:** when an unreadable sector appears on a disk, the Disks page and Overview show only **WARNING** (“being verified”) for the first hour, and **ERROR** only if the sector stays. This matches the alert from 1.55.5 – short-lived false alarms that some SSDs occasionally have no longer turn the disk red.

## 1.55.6 (22.11.2026)
- **Sizes in GB and TB based on 1000** – disks, pools, folders, quotas, backups, iSCSI disks and alerts are counted like disk makers and Proxmox do (1 GB = 1,000,000,000 bytes). A disk sold as 480 GB now shows 480 GB instead of 447 GB. RAM is still counted in 1024s (as usual for memory). New iSCSI disks and the Home Assistant disk use these GB; existing disks are not changed.

## 1.55.5 (21.11.2026)
- **SMART – fewer false alarms:** unreadable (pending) sectors are no longer reported immediately, only when they are still there an hour later. Some SSDs briefly flip the count 0 → 1 → 0 during background maintenance, which used to send a needless alert. Other SMART alerts (reallocated sectors, uncorrectable sectors, failed test, temperature) are still sent immediately.

## 1.55.4 (21.11.2026)
- Downloaded files carry the Holbox name: the settings backup `holbox-nastaveni_<name>_<date>.tar.gz` (previously `archa-nas-config_…`), the browser certificate and the two-factor recovery codes. Older settings backups can still be restored.

# November 2026 (17–20 Nov) – restore from backups, ransomware guard and the Restore… wizard

## 1.55.3 (20.11.2026)
- **Overview:** the tiles (Backups, Snapshots, Ransomware guard, Recycle bin, Updates, Home Assistant, UPS, Notifications) show line icons in a coloured square instead of emoji – the icon colour follows the state (OK / attention / problem).

## 1.55.2 (20.11.2026)
- **Small visual touches:**
  - **Restore…:** consistent line icons like the rest of the administration instead of colourful emoji (tiles and search results).
  - **Overview on a phone:** the performance charts (CPU, memory, network, disks) are collapsed under a “Performance” button and open with a tap – the Overview is shorter and the choice is remembered. Unchanged on a computer.
  - **Empty states** (no pool, backup, share, group, snapshot, notification, message or iSCSI disk yet, empty recycle bin) show a small illustration instead of plain text.

## 1.55.1 (20.11.2026)
- **Another review of the whole interface** (all pages and windows in English and Czech, on a computer and a phone) and functional tests of storage, backups, the ransomware guard and version roll back:
  - Updates in English: “Last checked” instead of the misleading “Last scrub” for the last update check.
  - Shared folders: the button now says “Stop sharing” instead of the confusing “Cancel”.
  - Backup on a phone: the source and target of a job are stacked with a downward arrow.
  - A few new English texts from 1.55.0 were shown in Czech; the backup disk badge now says “plugged in / unplugged” (before the confusing “connected”).

## 1.55.0 (20.11.2026)
- **Review of the whole Holbox – security and reliability:**
  - **Backups to a USB disk:** the root helper re-checks the target of every backup before it attaches the disk or restores from it – the target can never be a system disk.
  - **Settings backup and restore** now require the administrator password (the file contains password hashes and the NAS keys).
  - **Signing out** invalidates the session even if someone copied the browser cookie.
  - **The ransomware guard** places its decoys more safely (permissions are set on the created file itself).
  - The administration can no longer freeze when someone signs in with a recovery code at the same moment a notification goes out.
  - Editing shares, users and groups from several windows at once no longer overwrites each other's changes.
- **Telegram and e-mail notifications in English:** with the English interface, messages and e-mails arrive in English too.
- **Version roll back and restart:**
  - Rolling back after a failed update always has the package of the previous version stored.
  - A restart in the maintenance window or the Restart button no longer interrupts a running disk restore from a backup or a restore after an alarm. An interrupted disk restore (e.g. a power cut) puts the original disk back after start.
  - System states are not deleted when there is a problem with the boot pool.
- **Interface:**
  - The sign-in screen no longer resets itself (the 2FA code does not disappear while typing).
  - Closing Browse and restore with Esc or a click outside detaches the backup disk just like the Close button; after a search in Restore… the connected disk is detached again.
  - A new share with a new folder can be saved again after an error, and the wizard does not create the user twice.
  - On phones, buttons in dialogs wrap.
  - The SMART window without data no longer says “OK”.
  - Added English translations.
- **Small things:**
  - Restoring settings copes with a backup without sharing passwords and skips damaged backup jobs.
  - A new user is not left half-created after an error.
  - Two local backups to the same target can no longer be set up.
  - Invalid form data returns a clear error.

## 1.54.8 (19.11.2026)
- **What's new – the whole history:** the Updates page shows the complete list of changes back to the first version of 28 Oct 2026 (before, only its beginning).

## 1.54.7 (19.11.2026)
- **Updates – new layout:** Holbox NAS, Debian system and Kernel and ZFS side by side at the top, Maintenance and roll back below them, and the console window with the update progress next to What's new at the bottom – everything important is visible without long scrolling.

## 1.54.6 (19.11.2026)
- **Updates – a clearer page:** Maintenance and roll back (automatic restart, roll back version, roll back whole system) sit right below the main cards, “What's new” is next to the Kernel and ZFS card, and the progress of the last update only opens while an update is running.
- **What's new:** shown in English when the NAS language is English; the history is split into chapters by period, the texts are tidied up and nested points display correctly.

## 1.54.5 (19.11.2026)
- **Shared folders – who has access:** icons instead of text – the main NAS account is a red figure, other users a blue figure, groups a purple group icon, and computers with NFS access a computer icon with the address.

## 1.54.4 (19.11.2026)
- **Shared folders – NFS:** for NFS shares, the Access column no longer shows the misleading “all users” but which computers are allowed in (e.g. “computer with address …”, “computers on network …”). NFS doesn’t tell users apart – it grants access by address.

## 1.54.3 (19.11.2026)
- **Second test through a new user’s eyes – tweaks:**
  - **The pool wizard** no longer preselects a USB disk or a disk much smaller than the others (previously a small USB disk could end up in the pool, and then the big disks were only used up to its size). It says the disk is better suited for backups; you can still tick it manually.
  - **A new share can create a new folder right away** (“➕ New folder in …”, including automatic snapshots) – previously it only offered existing folders that weren’t shared yet.
  - **The Folders page** shows the name a folder is shared under and whether it has automatic snapshots, instead of technical columns (compression, savings, path).
  - **Factory reset** also clears the Recycle bin summary (after a reset, Overview showed old files in the Recycle bin).
- **Ransomware guard:** new help heading “What you don’t need to worry about”.

## 1.54.2 (19.11.2026)
- **Ransomware guard:** Previous alarms show the last 5; the rest appear after clicking “Show all”.

## 1.54.1 (19.11.2026)
- **Ransomware guard:** Previous alarms show the last 10; the rest appear after clicking “Show all”.

## 1.54.0 (19.11.2026)
- **Restore… (new, Data protection):** one wizard for every kind of restore – “What do you want to get back?”: a deleted or overwritten file, a whole folder as it was on a given day, the Home Assistant disk or an iSCSI disk, NAS settings, the system or a Holbox version.
- **Find a file:** type part of the name and Holbox finds the file in the Recycle bin, in snapshots and in backups on a USB disk. It shows only versions that differ (deleted files on top) and brings them back with the Restore button – nothing gets overwritten. On the Snapshots page it searches snapshots only. A backup on a disconnected disk is offered for connecting.
- **Leaner ransomware guard:** for folders without a Change log, only writes, renames and deletions are recorded. Browsing and playback no longer fill the log, so the Change log of other folders keeps a longer history.

## 1.53.2 (19.11.2026)
- **Notification after a data check:** when a pool was disconnected right after a data check (e.g. a USB backup disk), a false “data check finished – errors found” was sent. When the result isn’t available, it now just says “data check finished”.

## 1.53.1 (19.11.2026)
- **Ransomware guard – fixes after review:** the attacker is blocked right at the start of the response (snapshots come after), and if one step fails, the others still run. Restored files and folders get the right owner and permissions (previously they could belong to the system administrator and couldn’t be written to). A folder renamed by the attack is restored as a whole. A restore can’t be started twice by mistake, and an interrupted restore (restart) doesn’t prevent unblocking. A test alarm no longer turns off monitoring, a slow attack is counted from its actual start, decoys disappear from folders excluded from monitoring, and a restore doesn’t write into a locked folder.
- **Small things:** the File browser doesn’t show the guard’s decoys; factory reset also clears the guard’s state (blocks); unblocking doesn’t re-enable a user the administrator had disabled earlier; the guard page no longer redraws needlessly during an alarm.

## 1.53.0 (19.11.2026)
- **Ransomware guard (new, Data protection):** watches shared folders and recognises ransomware by hidden decoys (alarm within 1–2 seconds), ransom notes, typical extensions (.locked, .encrypted…) and an avalanche of overwritten files. On alarm it snapshots all folders, blocks the attacking computer and user, holds on to the last snapshot before the attack and sends a notification (bell, Telegram, e-mail, a red bar on every page). It shows the affected folders and files and restores them from the pre-attack snapshot with one button. Ordinary copying, moving or tidying up won’t trigger an alarm. Sensitivity, exceptions, a test alarm and a folder scan are on the Ransomware guard page; the status is also on Overview.

## 1.52.21 (19.11.2026)
- **Calmer Overview:** the folder card only appears when there’s a backup problem (a backup failed, hasn’t run for a long time, or a folder isn’t covered by any backup). When everything is fine or no backups are set up, the Backup tile and one sentence at the top are enough.

## 1.52.20 (19.11.2026)
- **New folder shared and protected straight away:** when creating a folder, **Share on network** and **Automatic snapshots** are ticked – you’ll see the folder in Windows right away and deleted files can be brought back. Compression is tucked away under Advanced.
- **Folder access right at the user:** in Users → Edit you choose no access / read only / read and write for each shared folder. Switching a share to “Only selected” keeps access for the existing users (previously everyone lost it at once).
- **USB backup without leaving the page:** prepare a new USB disk right in the backup window with **Prepare for backups…**; after the backup the disk disconnects by itself (including a freshly prepared one). Backup disks are no longer offered as a source and don’t appear in Data protection.
- **Fewer confusing messages:** the warning about the “nas” account without a password is gone when other users exist; Overview warns when data has no backup; an empty Recycle bin points you to Snapshots.
- **Small things:** the page scrolls to the top when you navigate, a new share offers a not-yet-shared folder and is named after it, the wizard has clearer buttons, and Automatic snapshots no longer shows the pool root with subfolders.

## 1.52.19 (19.11.2026)
- **Overview – Data protection:** one row per folder – when the last snapshot was taken and when the last backup off this disk ran. Folders with no backup, or with a failed or long-overdue backup, are at the top with a button to fix it right away.
- **Restore from a USB backup:** a ZFS disk backup has a new **Browse and restore…** button – pick a folder and version, and the **Restore** button puts a file or folder straight back in its original place (nothing is overwritten; if the name already exists you get “… (obnoveno ze zálohy …)” – “restored from backup”), or download it. A removable disk connects by itself and disconnects again when you close the window.
- **Consistent restore names:** “Browse and restore…” everywhere, “Roll back whole folder…” for a snapshot, and “Restore settings from backup…” in Settings.

## 1.52.18 (19.11.2026)
- **Restore a disk from backup:** the Home Assistant disk (Apps → Disk snapshots) and iSCSI disks can now be restored from a backup on a USB disk or another pool with **Restore from backup…**. Pick a version; the NAS shuts the virtual machine down, sets the current disk aside instead of deleting it (delete it once you’ve checked the restore), copies the backup back and starts the machine again. It also offers older versions set aside after rolling back to a snapshot.
- **Backups from another Holbox:** older versions set aside (“…before rollback”) can be deleted in the Browse and restore window.
- **“When something goes wrong” guide:** on holbox.cz (failed disk, system disk, whole computer, deleted files, updates, encrypted folders); a link to it is in Settings → Settings backup.
- **Open page after an update:** reloads as soon as you return to the tab (previously after 20 s).

## 1.52.17 (18.11.2026)
- **Snapshots:** a snapshot that a backup builds on (“zaloha-…”) can no longer be deleted by mistake – backup deletes it by itself. Previously the next backup would have had to be sent in full again.
- **Folders:** a folder backed up by a job can’t be deleted until the job is deleted or changed – otherwise the backup would report an error every night.
- **Users:** deleting a user failed when a shared folder had permissions set only through groups. A user password can’t contain a line break (the share would store it differently).
- **Scheduled shutdown:** also waits for a backup the NAS is currently receiving from another Holbox.

## 1.52.16 (18.11.2026)
- **Announcements from the author:** important messages from the Holbox author (e.g. “don’t install this update yet”) appear as bars below the top bar – in Czech or English depending on the admin language, with a date – and a copy goes to the bell. If several have arrived in the meantime, they’re all shown one below the other. Each one is hidden with **Got it** (with several, also **Got it, all**), on this NAS in all browsers. An announcement the author withdraws also disappears from the bell. The NAS fetches announcements from the same server as updates and shows them only with a valid signature – no extra data is sent.

## 1.52.15 (18.11.2026)
- **Secure Boot – the blue MOK screen no longer vanishes:** the screen for confirming the ZFS module key waited for a key press for only 10 seconds; if you weren’t at the computer you missed it and the NAS started without ZFS. Now it waits until you press a key (applies to the first start after installation and to preparing the key from Overview).

## 1.52.14 (18.11.2026)
- **A damaged block on a disk is verified first:** when a disk returns data that doesn’t match its checksum, ZFS repairs it from the other disks, and instead of a warning Holbox starts a data check by itself (and, if only that check fixed the error, one more to verify). When the verification is clean, it resets the error counters and tells you “repaired and verified”. It only warns if the error repeats on the same disk within a month or the verification isn’t clean. Read or write errors, an unavailable disk and unrecoverable data are still reported immediately.
- **End of a data check:** when the check repaired something, the notification says so (“4K repaired, data OK”) instead of “no errors”.

## 1.52.13 (18.11.2026)
- **Importing a pool with the same name:** a pool from another Holbox (both with the default name POOL1) imported under a new name was mounted right over the existing pool – hiding its data, and shared folders would have written into the other pool. Now it gets a folder matching the new name; if any of its subfolders would mount over another pool, the import is cancelled with an explanation.
- **Rollback after the first update:** after installing from the ISO, the original version wasn’t saved for a possible rollback – if the first update failed to start, the NAS had nothing to roll back to. Installing from the next ISO saves it right away; otherwise the post-update check downloads it from the update server.
- **Backups of virtual machine disks:** backups to another pool, a USB disk or another Holbox now include virtual machine disks (Home Assistant) and iSCSI disks. At the destination they’re stored as data only. This isn’t possible to an NTFS disk or via rsync (those back up file by file) – the backup log says so. The paired Holbox must also have this version.
- **Backup after “Roll back to snapshot”:** rolling a folder or the Home Assistant disk back to an older snapshot also deleted the snapshot the backup built on, and every further backup then failed with “no common backup”. Now the backup starts over by itself and doesn’t delete the previous versions at the destination – it sets them aside as “…-pred-navratem-…” (“before rollback”; they may contain what the rollback discarded) and sends a notification.
- **Whole-pool backup and backups from another Holbox:** a local whole-pool backup no longer takes snapshots in the folders where another Holbox stores its backups. Previously extra versions showed up in the Browse window for received backups and were needlessly deleted on every receive.
- **Restore from snapshot:** restoring the same file or folder a third time or more no longer fails – the copy gets the next number, e.g. “… (obnoveno … 2)”.

## 1.52.12 (18.11.2026)
- **File browser:** a folder or file with restricted permissions (e.g. copied from another computer) no longer shows error 500 – the admin says it has no access to it. This also applies to preview, download, snapshots and browsing received backups.
- **Backups to another Holbox:** the same folder can’t be backed up to the same Holbox twice, not even under a different destination folder name (previously only the backup window checked this).

## 1.52.11 (17.11.2026)
- **English:** added and corrected English texts for backups to another Holbox (pairing and duplicate-backup error messages, wiping the disks of a found pool).

## 1.52.10 (17.11.2026)
- **Notification of a successful backup:** when “Notify about successful backups too” is ticked for a backup, the message now also goes to Telegram and e-mail. Previously it was only sent when the channel was set to all notifications – with the default setting (errors only) it was visible only in the bell.
- **Pairing the same Holbox via a different address:** a new pairing (e.g. over the home network instead of Tailscale) just switches the route and existing backups continue into the same folder. Previously a second pairing was created and the new backup failed with “destination already exists”. You can no longer back up the same folder to the same Holbox twice – neither in two jobs, nor as a whole pool plus one of its folders separately (the data would be at the destination twice). The backup window shows this right when you select and marks such folders in the list.
- **Space usage:** small service folders (around 100 kB – e.g. folders for backups from another Holbox) and empty folders are no longer listed; they count towards “ZFS metadata”. Backups from other Holboxes have their own group (purple) with a clear name, e.g. “Holbox …: POOL1 / Photos”, and a label saying whether they come over LAN or Tailscale.

## 1.52.9 (17.11.2026)
- **Paired Holboxes – new graphics:** each Holbox is labelled “this NAS”, “sends backups” or “receives backups”. During a backup, data packets run along the line between them and both Holboxes light up – now also on the receiving Holbox (it shows “receiving…”).

## 1.52.8 (17.11.2026)
- **Pairing over Tailscale:** the Send backups to another Holbox window offers only other Holboxes in Tailscale – not the Holbox you’re sending from, nor phones and other devices. A Holbox currently waiting for pairing (set to “receive”) is listed first and preselected.

## 1.52.7 (17.11.2026)
- **Which way backups to another Holbox go:** the line between paired Holboxes shows whether backups go over Tailscale or the home network (LAN). On the receiving Holbox this appears after the first backup with this version.

## 1.52.6 (17.11.2026)
- **Browsing backups from another Holbox:** a folder that is a separate folder on the backed-up Holbox (e.g. Photos in the pool) appeared empty when browsing. Clicking it now opens its backup from the same day.

## 1.52.5 (17.11.2026)
- **Clearer backup:** at the top of the Backup page there are three tiles by destination: USB disk, Disk for Windows, or Another Holbox. Backup to another Holbox has its own wizard: on each of the two Holboxes you choose whether it sends or receives backups, connect them with a code (over the home network or Tailscale) and straight away choose what to back up and when – the first backup starts immediately. No more filling in an address, user or destination folder. Backup to another server via SSH or rsync is under Advanced.
- **Browse and restore backups from another Holbox:** on the Holbox receiving backups, each paired Holbox has a Browse and restore button. Pick a folder and version (date), browse the files and download individual files or a whole folder as a ZIP. The backup opens read-only. Previously received backups couldn’t be browsed at all.
- **Found pool to import:** disks of an old pool (from earlier or from another NAS) are grouped in Storage in their own frame with Import… and Wipe disks… buttons, instead of being mixed among the free disks.

## 1.52.4 (17.11.2026)
- **A removed or failed disk is visible:** in Storage & disks a red “MISSING” drawer stays in its place (with position and serial number), and the pool frame says which disk is missing. Previously a removed disk simply vanished from the page.
- **Replace… right in the drawer:** a missing or failed disk has a Replace… button directly in its drawer, and replacement can also be started from the disk window (click the drawer → Replace disk…). Previously it was only in the pool Details.

## 1.52.3 (17.11.2026)
- **Swapping disks for bigger ones:** when you gradually replace all disks of a pool (RAIDZ or mirrors) with bigger ones, the pool grows by itself after the last one is replaced. Previously it stayed at its original size. This also applies to existing pools.

# November 2026 (8–16 Nov) – Time Machine, encrypted folders, remote access and backup to another Holbox

## 1.52.1 (16.11.2026)
- **More reliable kernel selection at boot:** GRUB menu entries now have a stable label based on the disk (manufacturer and serial number). Previously they contained the device name, which can change after disks are reconnected – the NAS could then start the newest kernel instead of the verified one.
- **Settings backup:** now includes the time zone; when restoring you can select it among the parts to restore.

## 1.52.0 (15.11.2026)
- **Time zone:** the first-run wizard offers the time zone from your browser (all the world’s time zones to choose from), and you can change it any time in **Settings → System**. Previously every installation had the Czech time zone – yet snapshots, the power on/off schedule and nightly maintenance all follow it. The card also shows the NAS time and whether it’s synchronised.

## 1.51.1 (15.11.2026)
- **Logo:** the platters in the H◉LB◉X lettering spin even when the computer has animations turned off (just more slowly, and the LED doesn’t blink).

## 1.51.0 (15.11.2026)
- **New update server and website:** with this update the NAS switches to the new update server by itself. The project website is now at holbox.cz.
- **Secure Boot:** the password for enrolling the key (MOK) is now **holbox**. If the key request was prepared by an older version, the window shows the password that applies to it.
- **Console commands:** `holbox-nas-rollback`, `holbox-nas-2fa-off`, `holbox-nas-factory-reset` (the old names still work).
- **Backup to a Disk for Windows (NTFS):** the folder on the disk is called **Holbox-zaloha**; an existing folder is renamed by itself on the next backup.
- **Small things:** downloaded files (rescue sheet, history, log) have holbox-nas in their names, the first-run wizard suggests the server name holbox, and the ⓘ window has a QR code for support.

## 1.50.0 (15.11.2026)
- **Three looks:** a button in the top bar switches between **dark** (default, blue) → **turquoise** (dark with turquoise colours and logo) → **light**. The charts on Overview adapt their colours to the look.

## 1.49.16 (15.11.2026)
- **UPS – no needless alarms:** “Lost connection to UPS” only arrives when the connection can’t be restored for 5 minutes. A short outage – e.g. the UPS server restarting after an update (Proxmox, Synology) or a cable being replugged – passes quietly. “Connection to UPS restored” only appears after a previous warning.

## 1.49.15 (14.11.2026)
- **Overview charts:** taller, smoother filled charts, a time axis (last 5 minutes), a coloured legend with values for network and disks, and a **value on mouse hover** (time and figures). **RAM** now shows how much memory programs really use, and separately (lighter) the ZFS cache, which the system frees by itself – previously “82 %” was needlessly alarming.

## 1.49.14 (14.11.2026)
- **Video thumbnails – installation progress:** the 🎬 Video thumbnails window shows the steps when turning on and off (Preparing → Downloading → Installing → Done), progress in percent and the number of downloaded and installed packages. You can close the window; installation continues in the background.

## 1.49.13 (14.11.2026)
- **HEIC photos in the File browser:** iPhone photos (HEIC/HEIF) have thumbnails in the tiles and open large on click (converted to JPEG, since browsers mostly can’t show HEIC); Download still gets the original. Also works for “HEIC” files from a Google Photos export that are actually JPEG. Portrait photos are rotated correctly.
- **Video thumbnails on request:** the **🎬 Video thumbnails** button in the File browser installs a thumbnail program (about 175 MB), and videos then show a frame from the video in the tiles. You can turn it off again any time (the program is removed). Nothing is installed unless you turn it on.

## 1.49.12 (14.11.2026)
- **A suspended pool no longer freezes the whole NAS:** when a disk disconnects (pulled cable, USB hub outage) and ZFS suspends the pool, Holbox immediately refuses actions that would hang on it (Data check, Delete, Detach, Expand, new folders…) with instructions: connect the disk and click Clear errors. Previously each such click permanently tied up part of the web admin; after a few clicks it stopped responding (HTTP 504) and couldn’t even be restarted.
- **Frozen commands:** Holbox abandons commands that freeze in the kernel after a time limit and returns an error – previously it waited for them forever.
- **Forced restart:** with a suspended pool, the Restart / shutdown window warns you and offers a **Forced restart** (immediate restart, confirmed by typing “restart”) – a normal restart could freeze while detaching the pool.

## 1.49.11 (14.11.2026)
- **From a single disk to RAIDZ – help:** the **Expand…** window of a single-disk pool offers a collapsible guide “Want RAIDZ?”. A single-disk pool can’t be converted to RAIDZ – the procedure: create a new pool from new disks, copy the data, delete the old pool and add the freed disk to the RAIDZ. The same procedure is in the Storage & disks help, in Czech and English.
- **Warning:** when adding a protected disk group (mirror, RAIDZ) to a pool that contains an unprotected disk, Holbox warns that losing that disk would mean losing the whole pool, including the new group.

## 1.49.10 (14.11.2026)
- **ZFS messages in Czech:** over 35 more messages from pool status and import translated (e.g. “A disk was removed or disconnected…” for a degraded array, importing a pool from another computer, older pool format, encryption, compatibility) based on ZFS 2.3. In English the original ZFS text is still shown.

## 1.49.9 (14.11.2026)
- **Home Assistant after reinstalling:** after a new installation the card showed “Stopping Home Assistant…” even though Home Assistant was running – it remembered the last click on “Stop” from the old installation. Uninstalling and a new installation now clear this record, and the card won’t show stopping if Home Assistant was started after it.

## 1.49.8 (14.11.2026)
- **Home Assistant – starting after a new installation:** when the old installation had repeatedly failed to start before (e.g. after a pool was deleted), the system blocked further starts for a few minutes and the new installation ended with a message that Home Assistant couldn’t be started (only a manual “Start” a moment later helped). Holbox now clears this block by itself before starting, after installation, when rolling back to a snapshot and when uninstalling.

## 1.49.7 (14.11.2026)
- **Home Assistant without a disk:** when a Home Assistant whose disk is missing had been started before, the card kept showing a failed start with “Try starting again” and hid the missing-disk message as well as “Remove and reinstall”. The missing disk now takes precedence.

## 1.49.6 (14.11.2026)
- **Home Assistant after deleting a pool:** when the Home Assistant disk disappears (the pool was deleted or detached), the card shows it (“DISK MISSING”) and offers **Remove and reinstall** instead of a non-working “Start”. If the pool is only detached, it suggests attaching it back. The “Create snapshot” button isn’t shown in that state.
- **English:** the text in the Home Assistant installation reads “Free space … on Pool 1” (previously the Czech “na” was left in it).

## 1.49.5 (14.11.2026)
- **Name of a new pool:** the name you enter in the pool creation wizard (e.g. “NAS”) is now shown in Holbox straight away. Previously the automatic name “Pool 1” appeared and your own name had to be set again with the ✎ button. Default names (pool1, pool2…) are still shown as “Pool 1”, “Pool 2”.

## 1.49.4 (14.11.2026)
- **Detaching and deleting a pool:** when a computer has a shared folder from the pool open (e.g. an Explorer or Dolphin window), Holbox disconnects it by itself before detaching or deleting the pool. Previously the action ended with “something is using it” and the folder had to be closed on all computers first. Snapshots that Windows opened for “Previous versions” are released too (previously they blocked the pool for several minutes). A running Home Assistant or iSCSI disk on the pool still stops the detach – those have to be turned off in Apps first.

## 1.49.3 (13.11.2026)
- **HTTPS over Tailscale:** the NAS’s Tailscale address is added to the NAS certificate right after connecting (previously only at the hourly check – until then the browser showed a warning). The Remote access card reminds you that a phone or computer connected via Tailscale also needs the NAS certificate installed.
- **Backups:** a backup of a pool where another (paired) Holbox stores its backups no longer passes those foreign backups on – only the pool’s own content is backed up.
- **Website:** the Privacy page describes remote access (Tailscale) and backup to another Holbox.

## 1.49.2 (13.11.2026) – web code cleanup
- **Internal change, no new features:** the web admin’s browser code (previously one file with over 4,100 lines) is split into 10 smaller files by area (Overview, Storage, Folders and sharing, Users, System, Settings, Backups…). Look and behaviour don’t change – further changes can be made more safely.
- **After the update:** the browser downloads all web files again (no Ctrl+F5 needed).

## 1.49.1 (13.11.2026)
- **Simpler menu:** iSCSI disks, UPS, Activity log and System logs are in the **Advanced** group at the bottom of the menu. It’s collapsed by default, remembers when you expand it, and a page from this group (e.g. opened via a link from a notification or Overview) expands it by itself. When the UPS reports a problem (running on battery, battery replacement), an orange dot lights up next to Advanced.
- **Fix:** “Log out” in the side menu on a phone (since 1.46.0) didn’t log you out, it just switched to Overview.

## 1.49.0 (13.11.2026) – encrypted folders
- **Encrypted folders:** in Folders → New folder, just tick “Encrypt” and enter a password. The data is encrypted on the disks (ZFS encryption, AES-256) – without the password no one can read it: not if the NAS is stolen, not from a retired or returned disk, not from a backup stored elsewhere.
- **Rescue sheet:** after creating the folder, Holbox offers a rescue sheet with the password (the file is created in the browser, not stored on the NAS). A forgotten password can’t be recovered.
- **Lock / Unlock:** a locked folder is unmounted – it can’t be read or shared. After a NAS restart you unlock it with the password on the Folders page (Overview and notifications remind you it’s waiting), or you turn on **automatic unlock after boot** (the password is then stored in the NAS system – convenient, but it only protects against theft of the data disks alone).
- **Change password:** without rewriting the data.
- **Backups stay encrypted:** a backup of an encrypted folder to a USB disk or another Holbox is sent encrypted – the destination stores it but can’t read it without the password.
- **Safeguards:** sharing of a locked folder is turned off (writes would otherwise end up in the parent folder, which is also write-locked); browsing snapshots of a locked folder offers to unlock it.

## 1.48.2 (13.11.2026)
- **Storage & disks:** drawers that can be moved show the “grab hand” cursor again (since 1.48.0 they looked merely clickable). A click still opens the disk health (SMART); dragging changes the drawer order.

## 1.48.1 (13.11.2026)
- **Overview – Disks:** the system disk is always after all the data disks (e.g. 1–35), separated by a gap one drawer wide – previously it was pushed all the way to the right.

## 1.48.0 (13.11.2026) – clearer Storage & disks
- **One pool = one frame:** a pool is no longer shown twice (at the top with drawers and again below as a card). The pool frame holds the disk drawers, usage, status, last data check and buttons (Data check, Expand…, more actions in the ⋯ menu – Clear errors, Detach pool, Delete pool).
- **Details:** layout, capacity, last and automatic check, data errors and the device table with disk replacement and removal are under “Details”. When the pool has a problem (disk failure, errors, degraded state), the frame is highlighted in red and the details open by themselves.
- **Disk drawer:** a click opens the disk health (SMART). The SMART button and status are shown on the drawer only when there’s a problem – with 36 disks that’s no longer 36 identical green buttons.
- **Shorter page:** with many pools the page is about 70 % shorter.

## 1.47.1 (12.11.2026)
- **Backup to another Holbox – clearer card:** two halves, “From here elsewhere” and “From elsewhere to here”. Each paired Holbox has a picture “this NAS → other Holbox” with the backup status (OK / error / running – the line animates), number of jobs and time of the last backup, and the size for received backups. When nothing is paired yet, the card shows three steps to get started; a pending pairing is shown with its code.

## 1.47.0 (12.11.2026) – remote access and backup to another Holbox
- **Remote access (Settings → Network):** one button installs Tailscale and the NAS signs in to your (free) Tailscale account – via a link or QR code. You can then open the NAS admin from anywhere on a phone or computer with the same account. The connection is encrypted and nothing needs to be set up or opened on the router. You can turn it off or sign the NAS out of Tailscale any time.
- **Backup to another Holbox (Backup):** two Holboxes pair with a one-time code (valid for 15 minutes). On the receiving Holbox, the option “Receive backups from another Holbox” shows the address and code; on the other, “Pair with another Holbox” offers a backup right away. Only changes since last time are sent, and older versions stay on the other Holbox.
- **Pairing security:** a paired Holbox may only store backups on the receiving one, and only into its own reserved folder – it can’t read or change anything else. Pairing can be cancelled on either side any time; stored backups remain.
- **Code:** it isn’t sent over the network (the two Holboxes only use it to verify each other) and stops being valid after 5 wrong attempts.

## 1.46.0 (12.11.2026) – more compact Overview
- **Pool cards side by side:** a smaller usage ring and values right next to the labels (Free, Used, Protection) – with several pools, Overview is about half as long.
- **Disks when there are many (more than 8):** Overview shows small drawers with just the position number, size and status; details in a tooltip on mouse hover, full detail still in Storage & disks.
- **Snapshots tile:** instead of the number of shared folders, it shows how many folders have automatic snapshots running – or “automatic off – turn on →”.
- **Phone:** Overview tiles are two per row (previously three and the texts didn’t fit); the top bar fits on the screen – the HOLBOX NAS title and version are hidden, Log out is at the bottom of the menu.

## 1.45.1 (12.11.2026)
- **Overview:** the green (orange, red) status circle got squeezed into an oval with longer notification text – now it always stays round.

## 1.45.0 (12.11.2026) – visual polish
- **New menu icons:** a consistent set of simple outline icons (in the same style as the top bar icons) instead of a mix of emoji and characters that looked different on every system. The same goes for the Recycle bin, change log and group badges.
- **Shorter options in dialogs:** checkboxes (Time Machine, Recycle bin, Change log, disconnect disk after backup, automatic snapshots in the wizard) have a short name with an explanation in smaller text below.
- **Fewer unnecessary fields:** “NFS allowed for” is only shown when NFS is on.
- **Better readability:** grey labels have higher contrast (especially in light mode).
- **Phone:** tables (shares, users, snapshots, backups…) are shown as labelled cards on a narrow screen – no sideways scrolling.

## 1.44.0 (12.11.2026) – Time Machine
- **Mac backup via Time Machine:** just tick “Mac backup (Time Machine)” on a shared folder. The Mac then finds the NAS by itself in System Settings → General → Time Machine → Add Backup Disk and backs up to it automatically. Optionally you can set how much space backups may take (otherwise all free space in the pool); the Mac then deletes old backups by itself.
- **Mac sign-in:** the Mac signs in as a NAS user (according to the folder permissions) – a public or read-only folder can’t be used for Time Machine. The Recycle bin and change log aren’t turned on for the backup folder (Mac backups consist of thousands of small pieces).
- **Better Mac support:** as soon as at least one folder has Time Machine on, better Mac support is turned on for all shared folders (faster browsing, Mac metadata). Without Time Machine, share settings stay unchanged.
- **Network discovery:** the Avahi service is now installed, which lets the Mac find the NAS on the network.

## 1.43.0 (12.11.2026) – cleanup release
- **Internal changes for stability, no new features:** the web admin program is split into smaller parts by area (storage, sharing, users, backups, system, notifications…). Behaviour and look don’t change – new features can be added more safely, without the risk that changing one part breaks another.
- **Pre-release check:** before release, every version is automatically checked for whether the admin uses a command the permission safeguard doesn’t know (such a bug in 1.42.0 led to an automatic rollback to the previous version) and whether all admin pages load.
- **Cleanup:** a few unused leftovers of code removed.

## 1.42.8 (10.11.2026)
- **Saving settings:** when two actions change settings at the same time (e.g. saving Telegram and renaming a pool), both changes are saved – previously the later one could overwrite the first.
- **Two-factor authentication:** the same code from the app can’t be used twice, not even with two simultaneous sign-ins; a code entered during factory reset also counts as used.
- **iSCSI at boot:** when the iSCSI programs are missing on the NAS (e.g. after restoring settings on a clean installation), boot no longer installs them (waiting for the package installation could delay boot by up to 20 minutes). A notification arrives and the programs are installed when you save on the iSCSI disks page.
- **System states:** listing states no longer deletes a state that is just being created (a very short window when both happen at once).

## 1.42.7 (10.11.2026) – security safeguards
- **Pool import:** via the web only without automatically mounting folders – a planted disk with a pool whose folder would mount, say, over a system folder never mounts by itself (the web admin then checks the mount points).
- **Backups to USB / a second pool:** mount points are checked before mounting the folders of the destination pool; if any would cover the system, the folders aren’t mounted and the backup log gives the reason.
- **Permissions and restore:** setting folder permissions, switching to “files belong to their author”, restoring from a snapshot and the Recycle bin only work in actually mounted folders – an unmounted folder within a parent share can’t be redirected elsewhere with a link.
- **Uninstall:** uninstalling the package also cleans up the power on/off schedule (shutdown timer, wake-up alarm in the board clock) and the disk spin-down that Holbox set up.

## 1.42.6 (10.11.2026)
- **Windows no longer overwrite each other:** a dialog that takes longer to load (SMART, Restart / shutdown, About Holbox NAS, Messages to the author, Pool import) no longer overwrites another window you’ve opened in the meantime.
- **First-run wizard:** when finishing fails (e.g. a dropped connection), an error is shown and the “Finish” button can be pressed again – previously it stayed greyed out until the page was reloaded.
- **Recycle bin – bulk restore and delete:** when something goes wrong halfway through a large action, the completed part is counted and the reason is shown for the rest (previously the action pretended it hadn’t happened at all and the items stayed selected).
- **Automatic page refresh:** a click on a link during it is passed straight to the new element (also works for the Secure Boot window).
- **Translations:** a pool or folder named the same as an interface text (e.g. “Zálohy”) no longer blocks the English translation of that text; disk drawers in English are aligned to the translated labels.

## 1.42.5 (8.11.2026)
- **Home Assistant – deleting snapshots:** every manual and automatic snapshot of the Home Assistant disk has a “Delete” button (with confirmation; a running Home Assistant isn’t affected). When automatic snapshots are off, old ones aren’t deleted by themselves – so the card offers “Delete old automatic”.
- **Backup snapshots:** a snapshot belonging to a backup job is marked “backup” in the list (previously shown as manual) and can’t be deleted – backup manages it.

## 1.42.4 (8.11.2026)
- **Fix – default network for NFS:** new shares, settings restore and the share for Home Assistant backups got a network hard-coded from development as the allowed NFS clients. A NAS in a different home network then wasn’t reachable via NFS. Now the network the NAS is actually in is used.
- **Example addresses:** in the network and backup settings fields they’re generic.

## 1.42.3 (8.11.2026)
- **System states watch the space on the boot partition:** the small boot partition (1.2 GB) holds the kernels of all saved states. When it’s 70 % full or more, the oldest states are deleted (the two newest always stay) – so a kernel update can’t end with a “full disk”.
- **Faster Overview:** data that rarely changes (number of snapshots, update status, ZFS version, Secure Boot) isn’t read on every refresh (every 2 s) but only once in a while; the pool list is read once instead of twice.
- **SMART for sleeping and replaced disks:** data is remembered by serial number (a new disk in the same place doesn’t get the old one’s data); a sleeping disk doesn’t show “test running” and a test can be started on it.
- **File browser:** doesn’t crash when a pool isn’t mounted.
- **Shared folders:** “Data” and “data” can no longer exist side by side (Windows doesn’t distinguish letter case and the share would merge them).
- **Spare disk:** a spare disk that has kicked in isn’t shown as an error on Overview or in Storage; the disk it stands in for stays in its group (previously shown as “outside the pool”).
- **English:** ON/OFF instead of ZAPNUTO/VYPNUTO, the Space usage chart and the hours in SMART in English format.
- **Create pool:** the button can’t be submitted twice.

## 1.42.2 (8.11.2026)
- **Fix – empty System logs on a NAS with the system on ZFS:** there, the folder with system records is a separate part of the disk that mounts a little later at boot. But the system journal switched to disk earlier and wrote into a place that the mounted part then covered – so records were missing in System logs. The journal now switches only after mounting; the update fixes this right away and moves the hidden records where you’ll see them.

## 1.42.1 (8.11.2026)
- **Fix for 1.42.0:** the health check of free disks in the pool wizard (now without waking sleeping disks) ran into the allowed-commands safeguard and the page reported an error. The automatic post-update check correctly caught this and rolled back to the previous version. This version contains all fixes from 1.42.0.

## 1.42.0 (8.11.2026) – fixes after a review of the whole project
**Data and security**
- **Unavailable pool:** a pool missing all its disks (UNAVAIL / FAULTED) no longer brings down the admin – pages keep working and a notification about the unavailable pool arrives.
- **Replacing a pulled disk:** a failed disk that has already been physically removed (even after a NAS restart) can now be replaced via the web – previously it ended with an “unknown device” error.
- **Deleting a pool:** the pool’s shared folders are removed only after successful deletion – on error the share settings are kept. Quotas of the deleted pool are cleaned up.
- **System pools:** rpool and bpool are always protected, even when not mounted (e.g. during a rescue boot).
- **Safe writing of settings:** the console command holbox-nas-2fa-off and the package installation write settings safely (they can’t be fooled by planted links).
- **Two-factor authentication:** turning it on requires the admin password (just like turning it off).

**Features**
- **Quotas:** a folder that has disappeared in the meantime (deleted, detached pool) no longer blocks saving quotas for the others.
- **Restore settings from backup:** keeps group permissions in shared folders (e.g. “Family”).
- **Disk spin-down:** card readers and USB flash drives without SMART are no longer treated as hard disks; connecting a disk sets up only that disk and doesn’t wake the other sleeping disks; disks are tracked by a stable identifier and spin-down isn’t restarted needlessly. The pool wizard checks only free disks and doesn’t wake sleeping ones.

**Interface**
- **Fast page switching:** after a quick switch, an old page is no longer drawn over the new one anywhere (Storage, Files, Updates, Settings, Logs).
- **Admin password:** changing it no longer clears the fields in network settings.
- **File preview:** the arrow keys no longer switch other dialogs.
- **Automatic page refresh:** waits while you’re clicking or selecting (an open dropdown doesn’t close, a button click isn’t lost).

## 1.41.9 (8.11.2026)
- **Technical layout names aren’t translated in Czech:** Mirror (instead of Zrcadlo), 2× Mirror, Stripe, Spare (spare disk) – just like RAIDZ1/2/3. Descriptions (“survives 1 disk failure”, “no protection”) stay in Czech.
- **Custom pool and folder names aren’t translated in English:** previously only part of a name like “Test – 2× zrcadlo” was translated in the English version.

## 1.41.8 (8.11.2026)
- **Fix – clicking a tile (or menu item) sometimes showed Overview again:** the page switched, but a delayed automatic refresh of Overview drew it over the page you had just opened, and you had to click again. Loading that started on the previous page is now discarded after switching – this applies to all pages that refresh by themselves (Overview, Storage, Backups, Apps…).

## 1.41.7 (8.11.2026)
- **Fix – a click on an Overview tile sometimes “got lost”** (Recycle bin, Apps, Backups…): Overview refreshes every few seconds and replaced the tile under the mouse with a new one, so the browser didn’t register the click. The refresh now only rewrites the parts that actually changed, and if a link is replaced right during a click, the page switches to its tab anyway.

## 1.41.6 (8.11.2026)
- **Overview:** the labels with system, kernel, ZFS and services are aligned to the right edge; the Overview heading stays on the left.

## 1.41.5 (8.11.2026)
- **Overview:** system, kernel, ZFS and service status (automatic snapshots, NFS, SMB, ZFS monitoring) are shown as labels in a row next to the Overview heading (full versions on mouse hover; green dot = running, red = not running). The collapsible “System and services” section at the bottom and the subtitle “real-time NAS status” are gone.

## 1.41.4 (8.11.2026)
- **Overview:** performance charts (CPU, RAM, network, disks) are in the top card next to the “All OK” status and the Name / IP address / Uptime details – you see them right away without scrolling. On a narrower screen they line up in a row below the status. The separate Performance section at the bottom is gone.

## 1.41.3 (8.11.2026)
- **Overview – disks on the pool card:** under each pool there are small drawers with the position number, grouped by disk group (RAIDZ, mirror, spare, unprotected), coloured by status (green OK, orange caution, red error, blue spare) and with an activity LED; on mouse hover you see the position, size, serial number and status.
- **Temperature 0 °C:** disks that don’t know their temperature and report 0 °C (virtual and some network or USB disks) no longer show “0 °C” – no temperature is shown for them at all (drawer, disk table, SMART dialog, Overview).

## 1.41.2 (8.11.2026)
- **Storage & disks:** disk drawers are in one row – the same height (matching the tallest, with no empty space) and with top and bottom edges aligned across pools, “Outside pool” and SYSTEM. This also holds after narrowing the window.

## 1.41.1 (8.11.2026)
- **Storage & disks:** disks outside a pool and the system disk are on the right side of the window, the bottom edges of all frames (pools, Outside pool, SYSTEM) are aligned, and all disk drawers are the same size (SMART button always at the bottom).

## 1.41.0 (8.11.2026)
- **Hard disk spin-down:** the Storage & disks page has a new “Hard disk spin-down” card with a choice of after 10 / 30 / 60 minutes of inactivity, or never. It only applies to mechanical disks (HDD) – recognised by the rotation speed from SMART, not by a flag that USB enclosures report even for SSDs and flash drives. The card only appears when the NAS has an HDD. The system disk isn’t spun down. The setting applies after boot and to a disk connected later, including disks that can’t set spin-down themselves (some USB adapters, SAS).
- **Disk wear in all SMART views:** the disk table shows a row “wear 13 % · 8,725 h (364 days)” with a coloured bar, the drawer briefly “wear 13 %”. For HDDs that don’t report wear, “in use 62 % of 60,000 h” is shown (approximate lifespan by disk class); bad sectors colour the bar and show ⚠.
- **Older SSDs:** wear is now also read from older Micron, Samsung and WD/SanDisk disks – previously it was missing for them.

## 1.40.3 (8.11.2026)
- **Wide monitor:** the admin fills the whole screen width (previously content was limited to 1,400 px and an empty strip remained on the right). On very wide screens there’s a sensible cap of 2,200 px.

## 1.40.2 (8.11.2026)
- **System logs without noise:** regular checks (backup schedule every 5 minutes, maintenance window, update check, automatic snapshots, USB disk connection) no longer write “Starting… / Finished…” on every run. Warnings, errors and the checks’ own messages are still logged.

## 1.40.1 (8.11.2026)
- **Fix – slow restore from the Recycle bin:** on restore or delete, the list of ZFS disks was reloaded for every file. Restoring a folder with 2,300 files took over a minute and the window showed an HTTP 504 error even though the files were eventually restored. Now it takes a fraction of a second.
- **Large actions in the Recycle bin:** restores and deletions run in batches of 500 files and the window shows progress (a bar and “Restoring 1500 / 2325…”) – with no time limit.

## 1.40.0 (8.11.2026)
- **Recycle bin – deleted folders as a whole:** when someone deletes a whole folder over the network, it shows in the Recycle bin as **one row with the folder** (📁 name, number of files, size) instead of hundreds of individual files. **Restore folder** brings it back in full, with subfolders, to its original place; the ▸ arrow expands it so you can restore or delete individual files. Ticking the folder selects all its files.
- **Note:** empty subfolders aren’t stored in the Recycle bin – only folders that contained files come back.

## 1.39.9 (8.11.2026)
- **Pulled disk in Czech:** the SUSPENDED pool state is shown as **Pozastavený** (Suspended; red in the top bar and at the pool) and the English ZFS message about faulty devices is in Czech: the disk stopped responding – connect it back and click Clear errors.
- **Notification on pool state change** (bell, Telegram, e-mail) gives advice according to the state: suspended pool, faulted pool, or pool without full protection.
- **Status LED:** lights red for disks in a suspended or faulted pool (even though ZFS reports them as ONLINE).

## 1.39.8 (8.11.2026)
- **Storage & disks:** the temperature on the drawer is just information (it’s no longer clickable) – disk health details are opened only by the **SMART** button.

## 1.39.7 (8.11.2026)
- **Storage & disks:** each disk with SMART has a **SMART** button (green = OK, orange = caution, red = error) that opens the disk health details. It isn’t shown for disks without SMART (USB flash drive, virtual disk). The temperature stays and opens the same thing.
- **Position label:** the “POSITION 1…” text on the drawer is a little lower so it doesn’t overlap the LED.

## 1.39.6 (8.11.2026)
- **Disk LEDs like on an old PC:** next to the status LED (green / orange / red / blue – steady), each drawer has an orange **disk LED** that is dark when idle and flickers irregularly on reads or writes – the more data, the denser. On Overview and in Storage.

# November 2026 (1–7 Nov) – UPS, iSCSI, Secure Boot, backups for Windows and the first public ISO

## 1.39.5 (7.11.2026)
- **Recycle bin fix:** files deleted in a subfolder that is a separate Folder inside a shared folder didn’t make it into the Recycle bin and were deleted permanently (they couldn’t be moved to another file system). Now each such Folder has its own Recycle bin and a file is moved into it immediately, even a large one, without copying. The Recycle bin on the web shows everything together with the original path; restore, permanent delete and emptying work for these files too. This also applies to Folders nested in Folders and to newly added users.
- **Permissions fix:** a new Folder created inside a shared folder belonged to the system administrator, so it couldn’t be written to over the network. Now it gets the same permissions as the shared folder.

## 1.39.4 (7.11.2026)
- **Updates – clearer rollback:** the tiles are called **Roll back Holbox NAS version** (just the program, no restart) and **Roll back whole system** (Debian + Holbox + settings, with restart); above them one sentence explains when to use which. Descriptions of saved states are fully in English in the English version.

## 1.39.3 (7.11.2026)
- **Updates:** Automatic restart (maintenance window), Roll back and System states are in three tiles with an icon and short description (as in Settings) – only the selected card is visible, so the page is shorter and clearer. The last opened tile is remembered.

## 1.39.2 (7.11.2026)
- **Quotas:** in Users → Edit (quota in shared folders) and in Folders, a quota is entered as a number with a unit chosen next to it, **MB / GB / TB** (default GB) – previously it was free text “100G” and it wasn’t clear what to type. A number alone without a unit is now taken as GB (previously as bytes).

## 1.39.1 (7.11.2026)
- **Factory reset (Settings → System):** returns the NAS to its post-installation state – deletes the admin account, users, shared folders, backup jobs, notifications, UPS, the power on/off schedule, iSCSI and Home Assistant (its disk stays). **Network and NAS name stay**, and so does the data in pools – pools are only detached and the first-run wizard offers to attach them. Optionally you can also wipe all data on the disks.
- **Process:** the window guides you through three steps (settings backup → what will happen → confirmation with password, 2FA code and the word OBNOVIT) and shows progress step by step. For 30 minutes afterwards, only the browser that started the reset can complete the first-run wizard.
- **Console:** the command `holbox-nas-factory-reset` (also with the `--wipe` option) in case you forget the admin password.
- **Settings in three tabs:** the Settings page has three tabs with icons – **Network**, **Security** (password, 2FA, HTTPS) and **System** (settings backup, statistics, factory reset); it remembers the last one opened.

## 1.38.2 (7.11.2026)
- **Disk replacement:** in the new-disk choice, disks smaller than the replaced one are greyed out (“smaller, can’t be used”); when none is suitable, the window says so. After clicking, the Replace button waits for the result – previously it could accidentally be submitted several times in a row.
- **Understandable ZFS errors:** instead of English messages with long disk names (e.g. “… device is too small”, “… is in use”), the NAS shows in Czech or English what happened and what to do (small disk, disk currently in use, leftovers of another pool on the disk, replacement already running…).

## 1.38.1 (7.11.2026)
- **File browser:** a folder where a local backup is stored has the label “backup Documents”. Inside the backup there’s an info bar at the top: what it’s a copy of, when the last backup ran, how to restore a file (by download / ZIP) and that nothing should be saved into the folder.

## 1.38.0 (7.11.2026)
- **Add mirror (protection):** a new option in Storage & disks → Expand pool…: add a second disk as a mirror to a single-disk pool (or to one of the standalone disks). The NAS copies all data to it and the pool then survives a disk failure – without reinstalling or moving data. You can also add another copy to an existing mirror the same way.
- **Checks in the window:** the window checks the size (the new disk must be at least as large), warns about unused space on a bigger disk and about other standalone disks in the pool that won’t be protected. For an unprotected pool, the mirror is preselected.
- **Help:** the Storage & disks page has a new guide “Single-disk pool → mirror”.

## 1.37.7 (7.11.2026)
- **Storage & disks:** a disk without temperature (USB flash drive, virtual disk) has a drawer as tall as disks with temperature – pools side by side are aligned.

## 1.37.6 (7.11.2026)
- **Overview:** disks look the same as in Storage & disks (a drawer with serial number and pool).
- **Disk LED:** when idle it pulses the same on Overview and in Storage and no longer jumps when the page refreshes; it blinks fast on reads or writes.

## 1.37.5 (7.11.2026)
- **Storage & disks + Overview:** the green disk LED slowly “breathes” again when idle (previously it was steady and only blinked on reads or writes).

## 1.37.4 (7.11.2026)
- **System logs:** after an update, an error message from the update service (a status query about a finished update) was written to the log every 2 s – fixed, the log stays clean.
- **Power on & off:** a monthly data check that falls during a powered-off period runs after power-on (when the pool has gone more than 35 days without a check). Backups and snapshots already caught up after power-on – the page now says so.
- **Folders and Snapshots:** a backup destination has the badge “backup Documents”; backup snapshots have the type “backup” (previously “other”).
- **Small things:** correct Czech plural forms in the File browser and backups, a gap between cards in the Recycle bin.

## 1.37.3 (7.11.2026)
- **Space usage:** the Home Assistant virtual machine and iSCSI disks no longer count towards “ZFS metadata” – they have their own row (“Home Assistant virtual machine”, “iSCSI disk …”). A local backup destination is shown as “backup Documents” instead of a technical name.

## 1.37.2 (7.11.2026)
- **Storage & disks – clearer drawers:** each pool has a usage bar, the disk card shows the temperature (a click opens SMART) and under the pool there’s when the last data check ran (orange when it’s been a long time).
- **Layout:** pools, free disks and the system disk are side by side without gaps; the disk table is collapsed under “Disk details” (it opens by itself when a disk is waiting for an action).

## 1.37.1 (7.11.2026)
- **Power on & off:** a small wording tweak in the BIOS tips.

## 1.37.0 (7.11.2026)
- **Scheduled power on & off (new page in the System menu):** the NAS can turn itself off and on according to a schedule – e.g. overnight or at weekends. Shutdown waits for a backup or update to finish (at most 2 hours); power-on is handled by the wake-up alarm on the motherboard.
- **Power-on test:** the NAS checks whether the board has a wake-up alarm and with one button tests whether it really turns itself on from power-off. If not, it tells you what to set in the BIOS.
- **Settings backup:** the schedule is also stored in the settings backup and restored after a reinstall.

## 1.36.1 (7.11.2026)
- **Anonymous statistics:** the NAS reports in **4× a day** (roughly every 6 hours) instead of once – so the author sees more accurately how many NASes are running right now. Each NAS counts only once per day. The Privacy page has been updated.

## 1.36.0 (6.11.2026)
- **Anonymous usage statistics:** once a day the NAS reports that it’s running, and its version (a random installation number, no personal data or files; the server determines the approximate region, the IP address isn’t stored). To turn it off: **Settings → Anonymous statistics**. Details on the Privacy page.
- **Installation ISO:** available for download at holbox.cz.

## 1.35.9 (6.11.2026)
- **Recycle bin security (review):** the Recycle bin is browsed and emptied without following symbolic links – a planted Recycle bin folder (e.g. a link to the system root created over NFS) no longer leads to deleting or showing files outside the Recycle bin.
- **Recycle bin only where it’s on:** the Recycle bin works **only for shares with the Recycle bin turned on** – your own `.recycle` folder in a share with the Recycle bin off (e.g. after moving from another NAS) is never deleted automatically.
- **Change log:** file names containing “|” are displayed correctly.
- **Messages to the author:** “Delete all my messages” doesn’t locally delete a conversation started at the same moment; the message server is more robust.

## 1.35.8 (6.11.2026)
- **❤️ Support development (ⓘ window):** next to Revolut there’s also a **QR payment** for Czech banks (the payer chooses the amount).

## 1.35.7 (6.11.2026)
- **ⓘ About Holbox NAS window:** a **❤️ Support development** section – a link to Revolut and a QR code for mobile.

## 1.35.6 (6.11.2026)
- **Messages to the author – two options for a conversation:** **Hide from list** (only in the NAS – it stays with the author and a new reply shows it again) and **🗑 Delete from the author’s database too (GDPR)** (permanently, everywhere).
- **Delete all:** Inbox has a new button **🔒 Delete all my messages from the author’s database (GDPR)** – it deletes all conversations including hidden ones, without having to send a request by e-mail. You can still write to the author again any time afterwards.

## 1.35.5 (6.11.2026)
- **ⓘ About Holbox NAS window:** shows the **NAS number** – just quote it when you e-mail the author (e.g. a request to delete messages).

## 1.35.4 (6.11.2026)
- **Messages to the author:** the **🗑 Delete conversation** button and its confirmation explain that the conversation is also deleted from the author’s database (right to erasure under GDPR).

## 1.35.3 (6.11.2026)
- **Messages to the author – deleting a conversation:** a conversation has a **Delete conversation** button – it deletes it permanently on the Holbox NAS server and in the NAS (previously it was only removed from the list).
- **Website:** a new **Privacy** page (link in the footer, in Czech and English).

## 1.35.2 (6.11.2026)
- **Messages to the author:** the window is more concise (no technical notes about storage and checking for replies).

## 1.35.1 (6.11.2026)
- **Messages to the author in the top bar:** a new 💬 button with the number of unread replies; the window has two tabs – **Write to the author** and **Inbox** (with a new reply it opens straight on Inbox). The “Reply from the author” notification in the bell can be clicked and opens the conversation.
- **Faster replies:** while the NAS is waiting for a reply (a message from the last 7 days without a reply), it checks every minute, otherwise once an hour; always also when the window is opened.

## 1.35.0 (6.11.2026)
- **💬 Write to the author (ⓘ About Holbox NAS window):** an idea, bug or question goes straight to the author – no e-mail setup needed. Optionally you can attach a contact and basic system information (you see in advance what will be attached).
- **The reply arrives in the NAS:** once an hour the NAS asks by itself whether the author has replied (no open ports) – a notification arrives in the bell (and on Telegram or by e-mail, if turned on); **My messages** shows the whole conversation and you can reply.
- **Message storage:** messages are stored on the Holbox NAS server (Cloudflare, holbox.cz) with a random NAS number; the IP address isn’t stored and messages are deleted after 12 months.

## 1.34.3 (6.11.2026)
- **Licence:** Holbox NAS is free software under the **GNU GPL version 3 or later** (GPL-3.0-or-later), © 2026 Ondrej Holba. The licence text is part of the package, source files have licence headers and the ⓘ About Holbox NAS window has a new Licence section. The licence doesn’t cover the Holbox NAS name and logo.

## 1.34.2 (6.11.2026)
- **Hourly check for new versions:** when the package list can’t be downloaded (short network outage, the update server being updated at that moment), it tries twice more after a minute before giving up. The reason for the error is written to System logs (previously it was discarded).

## 1.34.1 (6.11.2026)
- **Settings → Network:** the browser (Chrome, Edge…) no longer puts a saved login name into the **DNS 2** field. The form for changing the admin password now has properly labelled fields (user / current / new password), so the password manager fills the name where it belongs and the network fields aren’t filled automatically. Saving such a “DNS” wasn’t possible before either – the server rejected it.

## 1.34.0 (6.11.2026)
- **Recycle bin in shared folders (new menu item Data protection → Recycle bin):** files deleted over the network (SMB) aren’t deleted right away but moved to the Recycle bin. The Recycle bin page shows the name, original location, shared folder, **who deleted it** and when. A file can be restored **to its original place** (missing folders are created, a file with the same name isn’t overwritten – the restored one is saved as “… (obnoveno datum)” – “restored date”), selected files deleted permanently, or the whole Recycle bin or one folder emptied; search and filters included.
- **Automatic deletion:** after **30 days** files are deleted from the Recycle bin automatically (configurable 7 / 14 / 30 / 90 days, checked every hour).
- **Turning it on:** **the Recycle bin is on automatically for new shared folders**; for existing ones, turn it on in Shared folders → Edit → Recycle bin. Windows users don’t see the Recycle bin; the admin restores on the web. Temporary files (Office ~$…, .tmp, Thumbs.db…) don’t go to the Recycle bin.
- **Overview:** a Recycle bin tile (number of files, space, in how many days they’re deleted).

## 1.33.0 (6.11.2026)
- **Log retention (System logs page):** older records are deleted automatically by whichever comes first (age or space). Default: **system logs 3 months / at most 1 GB**, **share change log 6 months / at most 500 MB**. The period can be changed (1, 3, 6 or 12 months); the card also shows how much space logs take.
- **Separate journal:** the share change log has **its own journal** – a heavily used folder no longer pushes out the system logs.
- **During installation:** file sharing restarts once (connected computers disconnect for a few seconds and reconnect by themselves).

## 1.32.0 (6.11.2026)
- **Share change log:** can be turned on for a shared folder (Shared folders → Edit → Change log). The **System logs** page (source “Sharing – change log”) then shows who – NAS user, computer and IP address – created, saved, changed, renamed or moved, or deleted a file or folder. Reading files isn’t recorded.
- **Badge:** a shared folder with the change log on has a 📝 log badge in the list (click it to go straight to Logs).
- **When it makes sense:** when everyone has their own NAS account; with a shared account only the computer and IP address are visible. The change log is off by default.

## 1.31.0 (6.11.2026)
- **New System logs page (System menu, below Activity log):** NAS service records without needing SSH – Holbox NAS, storage (ZFS, SMART, snapshots), backups, SMB/NFS sharing, iSCSI, UPS, apps, access (SSH, web server), network, updates and kernel (disks, USB, network).
- **Filters:** by severity (all / warnings and errors / errors only) and period (one hour to 30 days, since last boot, **previous boot** – what happened before a crash or restart), text search, live follow and download as a text file.
- **Log files:** Holbox NAS updates, automatic security updates, package installation, file sharing, web server errors, network changes, settings restore.
- **Security:** logs are read-only and from a fixed list of sources – the web admin can’t change them or read other files.

## 1.30.5 (5.11.2026)
- **English:** notifications in the bell (disks, pools, backups, UPS, updates, kernel, Home Assistant, sign-ins…) are shown in English in English mode – including those already in the bell.
- **Activity log:** CSV export is in English in English mode (headers and actions) and contains the whole history.

## 1.30.4 (5.11.2026)
- **System on ZFS – default boot:** GRUB boot entries contain the disk name, which can change between boots. The saved default / next boot is now rewritten to the current entry every time the menu is regenerated – otherwise GRUB would start the newest kernel instead of the verified one.
- **Backups to a USB pool no longer wake disks:** the NAS used to scan all disks every 5 minutes to see whether a backup disk was connected; now it only checks whether the system knows a disk with this pool (without reading the disks).
- **NTFS backup with disconnect:** after the backup the disk is only unmounted (safe eject), no longer removed from the system – if it stays connected, the next backup runs normally.
- **Activity log in English:** records are shown in English in English mode.
- **Installation ISO (next build):** packages for **iSCSI and UPS** are right on the ISO – they work even on a NAS without internet (Home Assistant is only downloaded when the app is installed); each installation gets its own name based on the network card, so two NASes on one network don’t get mixed up.

## 1.30.3 (5.11.2026)
- **System states (system on ZFS):** the safeguard “start the previous state if boot fails” is only armed after packages have actually been installed since the last boot. Previously it was armed before every restart – so a power cut during an ordinary restart could silently take the system back days (users, settings).
- **Previous state:** in GRUB it starts with the newest kernel that has the ZFS module in it (previously it could end up in a restart loop).
- **Moving the system to ZFS (first boot after installation):** if it fails, the next boot no longer falls into emergency mode and the move can be repeated; a file that disappears during copying is no longer an error.
- **Pool import:** the pool is imported without mounting, and if it has folders with a mount point in system folders, the import is cancelled – so a planted disk can’t cover system files.
- **Sign-in:** changing the password, turning 2FA on or off and restoring the account from backup log out all other devices (including a stolen sign-in).
- **Restore from snapshot:** restore and the folder permission conversion run confined inside the folder – a symbolic link planted by a share user doesn’t lead outside it; missing parent folders belong to users, not to the system administrator.
- **Backups:** a first backup that fails halfway (pulled disk, full disk) completes by itself on the next run (previously it reported “destination has no common backup” until deleted manually); NTFS and rsync backups skip unmounted folders instead of failing.
- **UPS:** on low battery the NAS shuts down within about a minute (Home Assistant gets less time to shut down); scheduled shutdown after N minutes works unchanged.
- **Update server:** old packages are deleted only after 24 h, and lists are re-uploaded on a connection error.
- **Installation ISO (next build):** the installer asks before deleting LVM or RAID on the selected disk; clarified text about the system administrator password (SSH via key only).

## 1.30.2 (5.11.2026)
- **Security – pool names:** a pool can’t be named like a system folder (`etc`, `usr`, `var`, `root`…) – it would mount over it and share users would gain rights to it. This also applies to a new name on import.
- **Security – backup destinations:** a local backup destination must lie inside the chosen destination pool; an rsync destination path can’t be the server root (nor “/.”).
- **Security – share names:** a share can’t be named `global`, `homes` or `printers` (reserved names); stricter checking of NFS client addresses.
- **Settings reliability:** two simultaneous writes can no longer corrupt the settings file (previously there was a theoretical risk of losing the admin account); a visitor who isn’t signed in no longer changes the saved language.
- **Restore settings from backup:** skips incomplete backup jobs (previously they could crash the Backup page).
- **Removable USB pool:** after a backup it’s only detached if the job attached it itself or nothing is using it – a pool you attached for a restore stays.
- **Snapshots:** an error in one folder (e.g. a held snapshot) no longer stops snapshots of the other folders.
- **Home Assistant:** after a disk snapshot the virtual machine’s file system is always thawed, even if the agent didn’t respond to the freeze in time.
- **Status pill:** in the header (“All OK”) it’s shown on all pages, not just Overview and Storage.
- **English:** over 200 missing translations added (help, confirmations, 2FA, backups, updates…) and word mangling fixed; in English the **Stop scrub** button stops the data check (previously it started it again).
- **Updates page:** remembers the change list for 10 minutes (previously it downloaded it every 1.5 s); the server address is hidden even in a manual check error.
- **Package and ISO:** added a dependency for ZFS monitoring; a NAS with the old update server address switches to the new one; the installation ISO (next build) enables networking even when installing without a cable.

## 1.30.1 (4.11.2026)
- **Updates:** instead of the update server address, only its status is shown – **AVAILABLE** (green) / **UNAVAILABLE** (red). The address is also hidden in the update progress output.
- **Fix:** since the switch to the new update server (1.29.2), the Updates page didn’t show the change list (the server rejected the request).

## 1.30.0 (4.11.2026)
- **Backup to an external NTFS disk (new destination type “External NTFS disk – readable in Windows”):** you can open the disk on any Windows computer. The disk has a folder `Holbox-zaloha/<job>/` with one folder per version; unchanged files aren’t copied again (hard links – they take space only once) and older versions above the set count are deleted. The disk is mounted only for the duration of the backup. The NAS lists files with names Windows doesn’t allow (`: * ? " < > |`, a trailing dot or space). A disk without NTFS can be formatted right in the dialog (after retyping the disk name).
- **A USB backup disk disconnects by itself:** a new option **Disconnect disk after backup** (USB pool and NTFS disk) – before the backup the NAS imports the pool by itself, after the backup it detaches it and tells you “you can unplug the disk”. If the disk is missing at backup time, the job waits and starts as soon as you plug it in (after 3 days one notification arrives).
- **Back up as soon as the disk is connected:** a new option in addition to the schedule.
- **Disk status:** jobs show whether the disk is connected, and a “waiting for disk” status.
- **Permanently attached pool:** backup to it works unchanged.

## 1.29.3 (4.11.2026)
- **Restoring Home Assistant from backup on a new installation:** installing the virtualisation programs now waits until another package check finishes (previously it failed immediately on the locked package list and Home Assistant then repeatedly failed to start).
- **Missing programs:** when the virtualisation programs are missing, the NAS installs them by itself when the app is started – just click **Try starting again**.
- **iSCSI and UPS:** the same waiting when installing the iSCSI and UPS programs.
- **Installation ISO:** finishing the installation (move to ZFS, network, welcome with the address) happens before the installer asks you to remove the flash drive; the final screen has a recommendation about Secure Boot.

## 1.29.2 (4.11.2026)
- **New update server:** updates are downloaded from a new update server (Cloudflare) – fast from anywhere, even outside the home network. Packages are signed with the same key as before.

## 1.29.1 (4.11.2026)
- **New logo:** in the admin, in e-mails, on the start screen and in the GRUB menu.

## 1.29.0 (4.11.2026)
- **Secure Boot:** Holbox NAS also works on PCs with Secure Boot on (most new computers). The ZFS module is signed with the NAS’s own key; UEFI has to accept it once – you confirm it on a blue screen at boot (Enroll MOK → Continue → Yes → password `holbox` → Reboot).
  - **Installation from ISO:** on first boot the NAS prepares the key by itself, shows instructions and restarts into the confirmation screen; after confirmation it finishes moving the system to ZFS.
  - **Overview:** when Secure Boot blocks the ZFS module (missed screen or Secure Boot turned on later), the message opens a window with instructions and a **Prepare key and restart** button.
  - **Kernel check at boot:** in that case it no longer rejects the kernel or restarts into another one – the problem isn’t the kernel.

## 1.28.6 (3.11.2026)
- **Consistent names:** the **Notifications** page (the Czech name changed from “Notifikace” to “Upozornění” – the same as the bell), **File browser** (previously File Browser), for a disk **Take offline / Back online** (previously Detach / Reattach – “Detach” now means only detaching a pool).
- **2FA:** the file with recovery codes is in the interface language.

## 1.28.5 (3.11.2026)
Fixes after a check of the whole system:
- **Security:** the admin no longer allows sharing, deleting, rolling back or backing up system parts of the disk (system on ZFS – rpool/bpool), only data pools. Restore from snapshot never creates a file with special execute permissions, and the ownership conversion doesn’t follow symbolic links. Stricter input checking; restoring an app from backup verifies memory, cores and port. The test UPS can only be turned on on a test NAS.
- **UPS:** sharing the UPS with other devices now really accepts connections from the network (previously only from the NAS itself). Invalid settings report an error instead of silently turning off monitoring. The password can’t contain the # character. Saving settings during a power outage no longer cancels the scheduled shutdown.
- **iSCSI:** after importing a pool under a different name, the iSCSI disks go with it; settings restore doesn’t create duplicate targets; an old restore tool that could delete targets has been disabled; disks are released at shutdown even after one of them fails.
- **Settings restore:** shared folders keep group permissions (previously they were lost and the folder was inaccessible); a failed quota is detected correctly.
- **Updates:** the post-update check also tries the Updates, Restart, Activity log, Pool import pages and more; when rolling back to an older version it doesn’t try pages that version doesn’t have yet. A package update no longer gets stuck installing the UPS or iSCSI programs.
- **Disks:** Wipe disk also handles a disk with old LVM or software RAID; Reattach (failure simulation) also works for a pool on partitions.
- **Interface:** an error when shutting down the NAS is shown correctly; fixed Czech word forms; added English texts (system states, network bridge for Home Assistant, Home Assistant snapshot restore, pool import, wizard) and fixed translations that broke other words.
- **Clearer texts:** instead of “watch” it now says “post-update check” (update progress, About Holbox NAS window).
- **English:** added a missing space in the warning about thin iSCSI disks (“117 GB free”).

## 1.28.3 (3.11.2026)
- **English:** the warning that thin iSCSI disks may outgrow the free space in the pool is now fully in English.

## 1.28.2 (3.11.2026)
- **English:** added translation of the Kernel and ZFS card (Updates), the warning about thin iSCSI disks and the quota help.

## 1.28.1 (3.11.2026)
- **English:** added translation of the disk drawer labels (“Bay 1” instead of “Pozice 1”) and the shutdown option on the UPS page (“after 3 min on battery”).

## 1.28.0 (3.11.2026)
- **iSCSI disks for Windows (new page under Sharing):** a network disk that appears in Windows as its own disk (drive letter, NTFS) – for games, backup programs or virtual machines.
- **Thin provisioning (default):** Windows sees the full size, but the pool only uses what’s actually stored on the disk; deleted files give the space back (TRIM). Thick provisioning (the full size is reserved) is also available. The page shows the space actually used and warns when thin disks could outgrow the free space in the pool.
- **One disk = one computer:** only the configured computer (Windows computer name or full IQN) may connect, with a CHAP password – two computers on one disk would break the data.
- **Guide for Windows:** step by step (iSCSI Initiator, CHAP, Disk Management) with the address, target and password to copy.
- **Disk management:** a disk can be **enlarged**, its computer changed, a new CHAP password generated, turned off and deleted. The iSCSI programs are installed when the first disk is created.
- **Pool and settings backup:** a pool with iSCSI disks turned on can’t be detached or deleted. After a pool import its iSCSI disks turn on by themselves; the configuration is in the settings backup (same IQN → Windows reconnects without changes after the NAS is reinstalled).

## 1.27.1 (3.11.2026)
- **Replacing a disk in the same bay:** in Storage → *Replace…* there’s a new checkbox “The new disk is in the same bay as the old one”. The new disk takes over the place in the drawer order and the position description in the case (also shown in notifications). It works even for a dead disk the system no longer sees. If you leave it unticked, the new disk gets its own place as before.

## 1.27.0 (3.11.2026)
- **UPS (new page under System):** the NAS monitors the backup power supply and **shuts down properly** in time during a power outage – first Home Assistant, then the NAS.
- **Connection:** **USB UPS** (Eaton, APC, CyberPower, Tripp Lite, Powercom… and cheap UPSes with the Megatec/Voltronic protocol) – the NAS finds it by itself; **UPS with a network card** (SNMP, e.g. Eaton Network-M2, APC NMC); or **UPS monitored by another device** (Synology, TrueNAS, Proxmox, another Holbox NAS – NUT server). The required programs are installed only when it’s turned on.
- **When to shut down:** after a set time on battery (default 3 min) or on low battery (per the UPS, or your own threshold in %). The NAS only reports short outages.
- **Turning off the UPS output:** after the NAS shuts down → when power returns the UPS turns on, and the NAS with it (you need to enable “after power restore” in the BIOS – instructions are on the page).
- **Notifications (bell, Telegram, e-mail):** power outage, power restored, low battery, shutting down, lost connection to UPS, worn battery, NAS running again after an outage.
- **Overview:** a UPS tile (on mains / on battery, charge, runtime) and a countdown to shutdown during an outage.
- **Sharing the UPS with other devices:** the NAS as a NUT server – PCs, Proxmox or Synology shut down too; a list of connected devices. Quick battery test and beeper off (if the UPS supports it).
- **Settings backup:** the UPS is part of settings backup and restore.

## 1.26.2 (2.11.2026)
- **Replacing the network card no longer cuts the NAS off the network:** a wired card the NAS doesn’t have configured yet (typically a new USB network card) gets an address via DHCP. The NAS is reachable and you can set up the new card in Settings → Network (e.g. restore a static IP address). Previously it was left without a network address and it could only be fixed on the console.
- **Fix – static IP address without DNS:** after installing from the ISO with a static address, the NAS couldn’t resolve any name, so system updates and the Home Assistant installation didn’t work. The gateway is now used as DNS; the update adds this to already installed NASes too.
- **Fix – restoring Home Assistant on a new installation:** when the backup doesn’t contain the virtual machine’s UEFI memory, the machine previously failed to start; now it gets clean memory and boots from its disk.

## 1.26.1 (2.11.2026)
- **Fix – Detach pool and Delete pool:** on a pool with a running virtual machine (Home Assistant), detaching used to start and get stuck – ZFS waited for the virtual machine to release its disk, and the next attempt reported “pool export in progress”. Now the NAS doesn’t start anything and says you need to turn off the virtual machine in Apps first.

## 1.26.0 (1.11.2026)
- **Disk drawer order can be changed:** in Storage, grab a disk with the mouse and drag it elsewhere; on a phone use the ◀ ▶ arrows under the drawer. A disk moves within its group (RAIDZ, mirror, spare, outside pool). Overview shows the same order and position numbers.
- **Display only:** only the display changes – it has no effect on ZFS or the data. The order is remembered by serial number (it holds even after reconnecting cables) and is part of the settings backup (Pool names, disk positions and language).

## 1.25.12 (1.11.2026)
- **Fix:** the disk health check (pool creation wizard) failed with error 500 when the NAS had a real disk outside the system (with virtual disks the bug didn’t show). The new post-update check in version 1.25.11 caught the bug and rolled the update back by itself.

## 1.25.11 (1.11.2026)
- **The post-update check also tries the admin pages after sign-in:** Overview, Storage, Disks, Folders, Sharing, Users, Snapshots, Backup, Apps, Network, Notifications… If the new version starts but a page reports an error, the NAS rolls back to the previous version by itself. Previously only the start page was checked.
- **Safe sign-in for the check:** the check signs in to the NAS with a one-time key that is valid only for a few minutes, only from the NAS itself and only for reading.
- **Console:** the running version can also be checked manually with a console command.

# October 2026 (28–31 Oct) – first version: pools, sharing, snapshots, Home Assistant, two-factor sign-in and safe updates

## 1.25.10 (31.10.2026)
- **Name of a new pool:** a new pool got the name “Pool 4” instead of “Pool 2”, because the system pools (rpool, bpool) still held the names Pool 2 and Pool 3 from before version 1.25.2. System pool names are now removed and never assigned.

## 1.25.9 (31.10.2026)
- **Removing a disk from a pool (Storage → *Remove…* on the disk):** wherever ZFS allows it: a **spare disk**, a disk **from a mirror** (at least one healthy one remains; it warns when the mirror loses protection) and a **standalone disk in a stripe** – ZFS moves its data to the other disks (only if the pool contains no RAIDZ and the data fits; progress is shown in Storage). A disk in RAIDZ or the last disk of a pool can’t be removed, only replaced.
- **System pools:** the admin doesn’t touch the system pools (rpool, bpool) with other commands either.

## 1.25.8 (31.10.2026)
- **Rearranged Overview:** tiles only for services, in one row (Backups, Snapshots, Updates, Home Assistant, Notifications); **Storage** as one section – pools on the left (usage, free space, protection), disks on the right (drawers, count, errors, highest temperature) and a link to Space usage. The duplicate Space and Disks tiles are gone.

## 1.25.7 (31.10.2026)
- **Side menu in groups:** groups with headings following how the NAS is set up: **Overview · Storage** (Storage & disks, Folders, Space usage) **· Sharing** (Shared folders, Users, File Browser) **· Data protection** (Snapshots, Backup) **· Apps · System** (Notifications, Updates, Activity log, Settings).

## 1.25.6 (31.10.2026)
- **Pool without protection:** a single-disk or stripe pool has an orange **no protection** label in Storage and an unobtrusive line on Overview: “Pool … has no protection – disk failure = data loss”. Nothing is shown for pools with a mirror or RAIDZ.

## 1.25.5 (31.10.2026)
- **Network:** a static address without DNS filled in now uses the gateway (router) as DNS. Previously the NAS couldn’t resolve any name – Debian updates and Telegram and e-mail notifications didn’t get through.

## 1.25.4 (31.10.2026)
- **Installation from ISO:** at the end of the installation a window *Holbox NAS installation is complete* appears – remove the flash drive; the NAS restarts 2 more times to move the system to ZFS. The first boot (move to ZFS) runs entirely on the Holbox NAS start screen with text below the logo (“Preparing the system on ZFS…”, “Done – restarting…”), without terminal output.
- **Graphical GRUB menu:** works with the system on ZFS too.
- **Restoring Home Assistant from backup:** also writes the permission for the network bridge; without a bridge the Apps page shows a *Prepare network (bridge)* button, and starting reports an understandable error instead of crashing.

## 1.25.3 (31.10.2026)
- **Fix for 1.25.2:** pages with pools (Storage, Overview, Space usage, Folders, Users…) reported a “command not allowed” error. System pools are now recognised in a different way.

## 1.25.2 (31.10.2026)
- **System on ZFS:** the system pools **rpool** and **bpool** are no longer shown among the data pools (Storage, Overview, Space usage, Folders) – nothing can be done to them by mistake. The names rpool and bpool can’t be used for a new or imported pool.

## 1.25.1 (31.10.2026)
- **Settings backup also includes apps (Home Assistant):** the virtual machine settings (RAM, CPU, MAC address, port) and its UEFI memory. The Home Assistant disk is in the pool.
- **Restoring apps:** restore from backup has a new **Apps** part – after reinstalling the NAS and importing the pool, Home Assistant is registered again, the virtualisation programs are installed and it starts from its original disk (with all data and settings). Without a network bridge it prepares it, and in Apps you then just create the bridge and start Home Assistant.

## 1.25.0 (31.10.2026)
- **System on ZFS (new installation ISO):** the installation partitions the disk so that on first boot the system moves itself to ZFS – `rpool` (system) and `bpool` (boot loader, kernels) – and restarts. GRUB keeps a *rescue boot* from the temporary installation system.
- **System states (system on ZFS only):** before every package installation (Holbox NAS and Debian, including automatic security updates) the state of the whole system is saved – it only takes up changed data, the last 10 are kept. At boot they’re in the menu *Holbox NAS – previous system states*.
- **Automatic rollback of the whole system:** before the restart after an update, the default boot is the pre-update state and the new system is tried only once. If it doesn’t start (crash, or hang and power-off), the next boot uses the previous state, the NAS stays in it and lets you know in the bell.
- **System states card (Updates):** a list of states, *Save state now*, *Roll back the system to this state* (restart, the state is kept). Data in pools is never rolled back.
- **Fix – trial boot of a new kernel:** the default kernel was read incorrectly from the GRUB settings and a scheduled one-time boot could be deleted.
- **Existing installations on ext4:** work unchanged (system states only come with an installation from the new ISO).

## 1.24.0 (31.10.2026)
- **Post-update check:** before every update the NAS saves the running Holbox NAS version. After installation it verifies that the new version started (services, web directly and via HTTPS). If it doesn’t start within 2 minutes, it **rolls back to the previous version by itself** and lets you know in the bell, on Telegram and by e-mail. The failed version is then not offered for rollback.
- **New Roll back card (Updates):** saved versions (the last 3) with a *Roll back to this version* button, the result of the last update and **settings backups before updates** (the last 5, created automatically, downloadable).
- **NAS console:** the command `holbox-nas-rollback` (previous version), `holbox-nas-rollback 1.23.1` or `holbox-nas-rollback list` – for when the web admin won’t open.
- **What gets rolled back:** only the Holbox NAS program; data in pools and settings don’t change. The kernel and ZFS are still guarded by the trial boot of a new kernel.

## 1.23.1 (31.10.2026)
- **ⓘ About Holbox NAS window:** an updated overview of what’s done (new: Overview, Installation, groups and quotas, e-mail, Czech ZFS messages) and what isn’t yet (protection for a pool without a mirror, off-site backups, UPS, system rollback, iSCSI, Docker apps, publication).

## 1.23.0 (31.10.2026)
- **User groups (Users → + New group):** e.g. *Parents*, *Children*. For a shared folder (Only selected) you set permissions for the whole group – a new member gets them automatically. If a user has access both directly and through a group, the higher permission applies. Renaming a group is reflected in the permissions.
- **Per-user quotas:** for a user (Edit) you set how much they may use in each shared folder (e.g. `100G`). The Users page shows used / quota for each user with a coloured bar. When the quota is used up, Windows reports “low disk space”; the others keep writing.
- **File ownership:** a folder with its first quota switches to “files belong to their author” mode (ZFS quotas count by owner); permissions are converted once in the background and other users keep access to the files through a shared group. Folders without quotas work unchanged.
- **User dialog:** shows and lets you set the user’s groups; deleting a user removes them from groups and cancels their quotas.
- **Settings backup:** groups and quotas are in the settings backup (the Sharing users part).

## 1.22.4 (31.10.2026)
- **ZFS messages in Czech:** Storage shows the pool status and recommended action in Czech (e.g. corrupted data, missing, faulty or disconnected disk, disk resilvering in progress, new ZFS features), the last data check with a Czech date (“kontrola dat (scrub) 31.10.2026 14:17 – opraveno nic, trvala 00:00:27, chyb: 0”) and data errors. Pool import and the notification about a finished check (Telegram, e-mail) are in Czech too. In English the original ZFS text stays.

## 1.22.3 (31.10.2026)
- **Overview:** the **Notifications** tile shows **Telegram** and **E-mail** separately – each with a green dot and an ON label, or grey OFF; below them the number of unread notifications.

## 1.22.2 (31.10.2026)
- **Notifications → Telegram:** aligned with e-mail – the main button is **Save and send test message**, the plain *Save* is less prominent next to it.

## 1.22.1 (31.10.2026)
- **Notifications → E-mail:** the main (blue) button is now **Save and send test e-mail**, the plain *Save* is less prominent next to it (only for later changes without a test e-mail).

## 1.22.0 (31.10.2026)
- **E-mail notifications (Notifications → new *E-mail* card):** Gmail, Seznam.cz or your own SMTP server; it sends the same as Telegram (choice of Errors only / Errors and warnings / All), and repeats within 10 minutes aren’t added to further e-mails.
- **Google app password guide:** a button and QR code lead straight to *App passwords* (myaccount.google.com/apppasswords), a 3-step guide, a *Paste* button from the clipboard and a check that the password has 16 letters (spaces don’t matter). If Google doesn’t offer the page, there’s a link to turn on two-step verification.
- **HTML e-mails:** in the same style as Proxmox notifications – a blue bar with the Holbox NAS logo and NAS name, a heading in the severity colour, the time and an *Open NAS admin* button.
- **Understandable errors:** *Save and send test e-mail* reports understandable errors (e.g. when Gmail doesn’t accept a regular password instead of an app password).
- **Settings backup and Overview:** e-mail is also in the settings backup (a new part on restore) and on Overview (Notifications tile).

## 1.21.0 (31.10.2026)
- **Disk position in the case:** in Storage (the Disks in the NAS table → *Position in case* column) you write down for each disk where it physically is (e.g. “top bay left”). It’s remembered by serial number, so it holds even after reconnecting cables.
- **Where the position is shown:** in the drawers (Storage and Overview), in the pool tree and above all in **failure notifications** (bell and Telegram), e.g. “Pool 1: disk sdb · WD-WCC4E1234567 · top bay left – faulty”. Even if the disk dies completely and the system stops seeing it, ZFS recognises it by name and the position is shown.
- **Settings backup:** disk positions are also saved in the settings backup (the Pool names, disk positions and language part).

## 1.20.3 (31.10.2026)
- **Updates page:** **Progress** is right below the Holbox NAS / Debian system cards, **What’s new** is next to the **Kernel and ZFS** card (it scrolls inside) and the maintenance window is below them.
- **What’s new:** **bold** text is now displayed correctly (previously with asterisks).

## 1.20.2 (31.10.2026)
- **Light/dark mode switch:** has a new, bigger icon – a **sun** in dark mode, a **moon** in light mode (previously the ◐ character, which showed only as a small dot).
- **ⓘ About Holbox NAS window:** the area name is bold for each item (e.g. **ZFS storage:**).

## 1.20.1 (31.10.2026)
- **New ⓘ About Holbox NAS button in the top bar (next to the bell):** what the NAS runs on (Debian, kernel, ZFS, Samba, Python… – versions straight from the NAS), what it’s built with, **what it can do** and **what isn’t done yet**. The overview is updated with every new feature. The About Holbox NAS tile in Settings is gone.

## 1.20.0 (31.10.2026)
- **Two-factor authentication (2FA):** in **Settings → Two-factor authentication** you scan a QR code into Google Authenticator (or Microsoft Authenticator, Aegis, 2FAS…) and then at sign-in you enter a 6-digit code from your phone in addition to the password. There’s an option to **Trust this device for 30 days** and 10 one-time **recovery codes** in case you lose your phone (a sign-in with a recovery code is reported in the bell); it can be turned off from the NAS console with the command `holbox-nas-2fa-off`.
- **Protection against password guessing:** after 5 failed attempts (password or code) within 15 minutes, sign-in from that address is blocked for 15 minutes and a notification goes to the bell and Telegram (previously only for 1 minute and without a notification).
- **History and backup:** the Activity log also records two-factor authentication steps; the settings backup carries 2FA along with the admin account.

## 1.19.0 (31.10.2026)
- **HTTPS without browser warnings:** the NAS has its own certificate authority. In **Settings → HTTPS certificate** you download its certificate, install it on your computer or phone (guides for Windows, macOS, iPhone, Android, Firefox and Linux) and switch the NAS to the new certificate – the browser then no longer says “Not secure”.
- **Restricted authority:** it may only sign addresses in the home network (private IP addresses, the NAS name, .local/.lan/.home.arpa/.internal) – so even if the key were stolen, it couldn’t fake other websites.
- **Automatic certificate renewal:** the web certificate renews by itself (checked every hour) – after a change of the NAS name or IP address and 30 days before it expires.
- **Settings backup:** includes the authority too – after a reinstall and restore, your devices keep trusting it.
- **New and existing installations:** a new installation gets a certificate from the authority right away; an existing NAS stays on the old certificate until you switch it in Settings.

## 1.18.7 (31.10.2026)
- **Fix:** the Snapshots page also showed snapshots of the Home Assistant disk (a virtual disk, not a folder), and **Browse / restore** on them failed with HTTP 500. These snapshots are now managed only on the Apps page (which also has a safe rollback that turns Home Assistant off first).

## 1.18.6 (30.10.2026)
- **Overview:** the **Home Assistant** tile (in Home Assistant colours) only appears when Home Assistant is running (or just starting or stopping); a stopped Home Assistant doesn’t get in the way. If it fails to start, the summary at the top points it out.

## 1.18.5 (30.10.2026)
- **Fix:** after the NAS clock was corrected (1.18.4), the progress of an old Home Assistant restart could stay stuck on the Apps page. Action records “from the future” or older than 15 minutes are ignored.

## 1.18.4 (30.10.2026)
- **Home Assistant:** the NAS detects by itself which port its web interface runs on (8123, 80, 443…) – after a port change in Home Assistant the restart progress no longer gets stuck and the Open button leads to the right address.
- **Notification after installation:** “Home Assistant is getting ready after installation” disappears as soon as Home Assistant responds.
- **Accurate time:** the NAS now synchronises its clock over the internet – the ISO installation couldn’t do this and the clock could drift (backups, snapshots and the maintenance window would run at a different time).
- **Times on the web:** uptime, “X min ago” and countdowns use the NAS clock, even when the computer with the browser has a different time.

## 1.18.3 (30.10.2026)
- **Home Assistant:** after clicking **Restart / Stop / Start**, step-by-step progress is shown instead of the buttons (proper shutdown → starting the virtual machine → system boot → Home Assistant start) with an indicator and time; the buttons can’t be pressed meanwhile. It’s done when the Home Assistant web interface actually responds.
- **Changing memory, cores or USB:** after saving, the NAS asks whether to restart Home Assistant right away; until the change takes effect, a notice with a **Restart now** button is shown.

## 1.18.2 (30.10.2026)
- **Fix:** during the Home Assistant installation the Apps page showed a Start button – after clicking it, the virtual machine (still without a disk) kept trying to boot and the bell filled with notifications. Now only progress is shown until the installation finishes and it can’t be started; a virtual machine crash is reported in the bell at most once every 30 minutes, and after 5 failed attempts within 10 minutes the NAS gives up.

## 1.18.1 (30.10.2026)
- **Memory for the virtual machine:** when a virtual machine (Home Assistant) is running, the NAS automatically limits the ZFS cache so that both the virtual machine and the NAS have enough memory (RAM − virtual machine memory − 1.5 GB). After uninstalling, the default is restored.

## 1.18.0 (30.10.2026)
- **New Apps page with Home Assistant:** installation in a few clicks – the NAS first checks the processor’s virtualisation support, memory, space and network; with one button it prepares a network bridge (Home Assistant gets its own IP address, the NAS keeps its own; with a 90-second safeguard), downloads the official Home Assistant OS (verifies the checksum), creates a disk on the pool and starts it. Installation progress is shown step by step.
- **Running Home Assistant:** address and Open button, processor, memory, disk, USB devices (Zigbee/Z-Wave sticks), restart / stop (properly via the agent in Home Assistant), memory, core, USB and autostart settings, uninstall.
- **Home Assistant disk snapshots:** every night at 3:15 (kept for 7 days) and manually, rolling back the whole system with one click; **a folder for Home Assistant backups** on the NAS (the NAS prepares the account and details for “Network storage” in Home Assistant by itself).
- **Overview:** a Home Assistant tile and a notice when it fails to start; a notification about a virtual machine crash in the bell.
- **Fix:** virtual machine disks are no longer shown among the NAS’s physical disks.

## 1.17.0 (30.10.2026)
- **New Overview:** one summary at the top – “All OK”, or a list of what needs attention (faulty disk, SMART, pool, failed backup, blocked restart, new version…); each item leads to the right page. Below it are the tiles **Space, Disks (including the highest temperature), Backups, Snapshots, Updates, Notifications**, then pools, disk drawers, performance (CPU, RAM, network, disks – compact charts) and a collapsible “System and services” section. Works on mobile too.

## 1.16.1 (30.10.2026)
- **No sleep:** the NAS never goes to sleep by itself – not when the **lid is closed**, nor with the sleep button (important when the NAS runs on a portable computer).
- **Console without firmware error messages:** firmware/BIOS messages like “ACPI Error” are not shown on the NAS monitor, only critical ones; all of them still stay in the system journal.

## 1.16.0 (30.10.2026)
- **Expand pool… (Storage, for each pool):** three ways – **add a disk to RAIDZ** (ZFS 2.3, one disk at a time, same protection, progress shown at the pool), **add a disk group** (mirror / RAIDZ – the space adds up) and **add a spare disk**. The window shows how much space you’ll gain and warns about pitfalls: a bigger disk is only used up to the size of the smallest, a new group may have weaker protection, and an unprotected disk isn’t allowed into a protected pool. Added disks can’t be removed from the pool.
- **Real protection:** a pool made of different groups (e.g. RAIDZ1 + mirror) shows the actual protection (“survives 1 disk failure in each group”).

## 1.15.2 (30.10.2026)
- **Settings backup (Settings → Settings backup):** also contains and can restore **Telegram** (bot, chat, what to send) and the **maintenance window** (automatic restart). The restore preview shows them; after reinstalling the NAS you can bring back all settings at once.

## 1.15.1 (30.10.2026)
- **Checking for new versions:** every hour the NAS checks in the background for new versions of Holbox NAS and Debian (it doesn’t install anything). The Updates page thus shows a fresh status, and the bell tells you about a new Holbox NAS version (once per version; to Telegram only with the “All” option).

## 1.15.0 (30.10.2026)
- **Only one update channel:** stable and testing versions are no longer distinguished; all NASes get the same, newest version. The channel choice is gone from the Updates page; a NAS previously switched to the testing channel switches back by itself with this update.
- **Failure simulation:** the “Detach (failure simulation)” button in Storage is only on a test NAS.

## 1.14.1 (30.10.2026)
- **Fix:** switching the update channel (stable / testing) or “Check for updates” failed with a message that the package list lock couldn’t be obtained when an automatic system check happened to be running (typically shortly after boot). The NAS now waits until it finishes (up to 2.5 min), and if the version list still doesn’t load, it says so – previously it hid the error when switching channels and offered the old version.

## 1.14.0 (30.10.2026)
- **Notifications via Telegram only:** ntfy has been removed. The Notifications page has a new look: three steps (bot → chat → notifications) with a status for each, an on/off switch, a choice of what to send in the form of tiles, and a **message preview** as it will arrive in Telegram (according to the chosen level). Completed steps are collapsed; “Change” expands them.

## 1.13.2 (30.10.2026)
- **Wiping a disk with old partitions:** a disk with old partitions (e.g. from Windows or another Linux) wasn’t “free”, the Create pool button stayed grey and the disk couldn’t be freed. In Storage & disks it now has **Wipe…** (to confirm you have to type the disk name, e.g. sdb); a mounted or system disk can’t be wiped.

## 1.13.1 (30.10.2026)
- **Fix:** when the ZFS module doesn’t load (typically on a PC with **Secure Boot** on, which blocks an unsigned module), the Overview page only reported “HTTP 500”. Now it loads and Overview shows a clear notice about what to do (turn off Secure Boot in UEFI/BIOS and restart).

## 1.13.0 (29.10.2026)
- **New Notifications page in the sidebar:** ntfy (moved from Settings) and new **Telegram** – your own bot via @BotFather (QR code), paste the token, write to the bot and click “Find my chat” – the NAS fills in the chat by itself; a test message, a choice of what to send. Notifications go to all enabled channels (in the background, with retries).

## 1.12.1 (29.10.2026)
- **Fix:** on a NAS installed from the ISO, notifications to the phone couldn’t be sent (certificate verification error) – the list of trusted certificate authorities was missing. It’s now a required part of Holbox NAS and the installation ISO.

## 1.12.0 (29.10.2026)
- **Phone notifications (ntfy) – Settings → Phone notifications:** notifications from the bell (faulty disk, SMART, pool, backups, kernel/ZFS…) also reach your phone via the free ntfy app, without registration or e-mail. QR codes to download the app (Android / iPhone) and a QR code to subscribe to this NAS’s channel; a random secret channel (a new one can be generated), a choice of what to send (errors only / errors and warnings / all), a test message. The default is the public ntfy.sh server (independent of anything at home), optionally your own ntfy server with a token. Sending happens in the background with retries; an internet outage doesn’t hold the NAS up.

## 1.11.1 (29.10.2026)
- **Help:** expanded help (e.g. “What the disk details mean”) no longer closes by itself when the page refreshes automatically.

## 1.11.0 (29.10.2026)
- **Regular SMART tests and disk monitoring:** a short test every Wednesday at 2:00, a long one on the first Saturday of the month at 3:00 (away from the data check and TRIM). It monitors overall disk health, reallocated / unreadable / uncorrectable sectors, new transfer errors (cable), temperature (65 °C) and test results – problems are reported in the bell. Sleeping disks aren’t woken.
- **Storage → disk table:** a **SMART** column (OK / CAUTION / ERROR / test running + colour-coded temperature), and on click the details: temperature, power-on hours, sectors, transfer errors, last test, for HDDs **disk class and usage against approximate lifespan**, for SSDs **wear** (NVMe and SATA); buttons for a manual short / long test. Works for HDDs, SATA/SAS SSDs and NVMe; virtual disks without SMART show “–” without an error.

## 1.10.9 (29.10.2026)
- **Console without needless error messages:** neither installing an update nor booting prints an error from an unneeded system component (it’s turned off) on the NAS console any more, and the installation loads service settings only once.

## 1.10.8 (29.10.2026)
- **Updates:** the “Update all” button changes with the state – green “✓ All up to date”, or orange with the number of pending updates. The text below it explains automatic updates and the maintenance window.

## 1.10.7 (29.10.2026)
- **Automatic restart in the maintenance window (Updates → Automatic restart):** security updates install by themselves and the NAS restarts by itself after a new kernel or system updates – the default is Sunday 4:00, the days and time can be set and the feature can be turned off. It only restarts when needed and safe: a working kernel with ZFS, pools OK, no data check, backup, update or module build running, nobody has open files on shares, the NAS has been running for at least an hour, and at most once every 20 h. Otherwise it waits (the window lasts 3 h). After the restart a confirmation arrives in the bell.
- **A new kernel is only tried:** the GRUB default is always a verified kernel with ZFS; a new one is started for a single boot and becomes the default once it boots with working ZFS. If it crashes (after a crash it restarts by itself), the NAS boots back into the verified kernel and doesn’t try the faulty one again. This applies to the automatic restart and the ⏻ button.
- **Fix:** the “Try rebuilding the ZFS module again” and “Restart NAS…” buttons on the Updates page didn’t respond.

## 1.10.6 (29.10.2026)
- **Pools always mount – even after a power cut:** when a new kernel has no ZFS module and it can’t be built, the NAS sets GRUB to keep booting the last working kernel (and automatic cleanup won’t delete it). As soon as the module is built, it switches to the new kernel by itself. A restart is safe and allowed in this state; it’s blocked only when no kernel has the ZFS module.
- **Safeguard at boot:** before mounting pools the NAS verifies the ZFS module; if it’s missing, it builds it right at boot. If even that fails, it restarts once into a working kernel after boot. The NAS never gets stuck – in the worst case it boots without pools, the web admin works and the bell tells you why. Data on the disks stays fine.
- **Module build:** repeats after every update and every boot; it also copes with a module the system lists as installed but whose file is missing.

## 1.10.5 (29.10.2026)
- **Restarting and shutting down the NAS (⏻ button in the top bar):** the NAS checks its state before the action. When the new kernel doesn’t have a built ZFS module (pools wouldn’t mount after boot), restart and shutdown are **blocked** and **Try rebuilding the ZFS module again** is offered; running updates also block it. It warns about a running data check, disk resilvering and backups. After the restart the page reloads by itself.
- **Updates → Kernel and ZFS:** a button to rebuild the ZFS module, and a Restart button when a new kernel is pending.
- **System disk icon:** SYSTEM at the top, the NAS name at the bottom.

## 1.10.4 (29.10.2026)
- **Fix:** after renaming the NAS (in the wizard or in Settings → Network) the next step reported “Failed to fetch” – the NAS swapped its HTTPS certificate and the browser then refused requests from the open page. The certificate is no longer swapped when the name or network changes.

## 1.10.3 (29.10.2026)
- **Storage:** **failure simulation** (Detach disk) is only on the testing update channel – on the stable channel the button isn’t shown and the NAS refuses the detach. Reattaching a previously detached disk is always possible.

## 1.10.2 (29.10.2026)
- **First-run wizard fix:** typing into fields stopped working after a second – a hidden sign-in form opened in the background and took the cursor (the disk activity check also ran in the wizard).

## 1.10.1 (29.10.2026)
- **First-run wizard:** the cursor is placed straight in the first empty field (for the admin account, in the password), Enter moves to the next field and confirms the step in the last one.

## 1.10.0 (29.10.2026)
- **First-run wizard:** on a freshly installed NAS a wizard opens instead of the sign-in – language, admin account (your own name and password, no random password in a file), NAS name, storage (creating a pool with a recommended layout or importing a pool from a previous installation), the first shared folder with a user and automatic snapshots, and a summary with connection addresses and recommendations (static IP address, backup). On a reinstall you can restore a settings backup right away. The first account can only be created from the home network. Existing NASes aren’t affected.
- **Installation:** the NAS configuration files always belong to the system administrator.

## 1.9.0 (29.10.2026)
- **Security – the web admin no longer runs with full rights:** the web admin runs under its own user without rights to change the system; operations that need full rights are performed by a small helper program, only from a fixed list and with every parameter checked (e.g. you can’t delete the system disk, share the system root or run an arbitrary command). Secret keys (HTTPS, backups) are out of the web admin’s reach.
- **Activity log (new page):** who changed what, when and from where – sign-ins (including failed ones), pools, disks, folders, shares, users, snapshots, backups, network, updates; search, a filter for refused actions, CSV export.
- **Update channel:** stable (verified versions) / testing (new versions right away) – the choice is in Updates.
- **Kernel and ZFS monitoring:** after every package installation (including automatic security ones) it’s verified that the new kernel has a built ZFS module; if it’s missing, the NAS tries to build it, otherwise it warns “do NOT restart” (pools wouldn’t mount after a restart). Kernel headers are installed before an update.
- **Fix:** the settings backup now really contains the share passwords (previously an empty database was saved), and restore reliably brings them back.

## 1.8.0 (29.10.2026)
- **Pool import:** Storage → *Import pool* – attaches a pool from disks after a reinstall, from another NAS, or a USB disk with a backup (also under a different name). A “Found a pool to import” notification appears, and the disks of such a pool are protected against accidental wiping.
- **Detach pool:** safe detach (moving disks, unplugging a USB backup disk); the data stays.
- **Notification centre (bell in the bar):** disk and data errors, pool state changes, 80/90/95 % usage, results of data checks and backups. It also picks up events reported by ZFS.
- **Data check and resilver progress:** the data check (scrub) and disk resilver show percentages and remaining time; the automatic monthly check is shown too.
- **Backup (new page):** jobs to another pool in the NAS (USB disk), to another NAS with ZFS via SSH (versions and increments) or via rsync to any server; daily / weekly / manual schedule, number of versions, connection test, progress log, notification on error.
- **Users (new page):** multiple accounts for sharing, disabling an account, passwords; for a shared folder a choice of *all users* or *only selected* with read-only / read and write rights.
- **Settings backup:** also includes users, backup jobs and the backup key.

## 1.7.6 (29.10.2026)
- **Restore from backup (Settings → Settings backup):** upload the downloaded file, see what it contains (from which NAS, when, pools, shares) and choose what to restore: admin account, pool names and language, shared folders, snapshot schedules, share password. The network from the backup is only prefilled in the Network form (you save it manually, with a 90-second safeguard).

## 1.7.5 (29.10.2026)
- **Storage & disks:** the system disk frame is titled just “SYSTEM” (in Czech and English).

## 1.7.4 (29.10.2026)
- **Settings backup (Settings):** download the NAS configuration to your computer (`.tar.gz` – admin account, pool names, shared folders, snapshot schedules, network, share password and an overview of pools and folders). Data in pools isn’t in the backup.

## 1.7.3 (28.10.2026)
- **Storage:** the System frame shows just “Holbox NAS”.

## 1.7.2 (28.10.2026)
- **Overview:** the system disk is at the far right of the Disks row, data disks from the left starting at Position 1.

## 1.7.1 (28.10.2026)
- **Coloured drawer frames by disk state (Overview and Storage):** **green** = in a pool, OK; **red (pulsing)** = any error (detached, degraded, faulty, read, write or checksum errors); **yellow** = free disk outside a pool; grey = system. When the disk is working, the frame glows in its colour.

## 1.7.0 (28.10.2026)
- **A working disk stands out more:** besides the blinking LED, the drawer frame glows too (Overview and Storage & disks).
- **OK status:** the “V pořádku” status is renamed to **OK** (in Czech and English), “All OK” in the top bar.

## 1.6.9 (28.10.2026)
- **Renamed:** File Station is now called **File Browser** (menu and heading).

## 1.6.8 (28.10.2026)
- **Overview:** the label about LED blinking on the Disks card is removed.

## 1.6.7 (28.10.2026)
- **Page reload:** after **every** completed update (even when only Debian was updated) the page reloads automatically.

## 1.6.6 (28.10.2026)
- **Reload after update:** after an update the page **reloads automatically** and loads the new version (previously this didn’t happen due to a bug in the version comparison). The web admin also detects the new version in another window (checked every 20 s).

## 1.6.5 (28.10.2026)
- **Version:** shown next to the logo in the top bar and on the sign-in page (the label **HOME · v1.6.5**).

## 1.6.4 (28.10.2026)
- **Updates:** the transitional package no longer counts as a Debian system update (previously every Holbox NAS version needlessly also offered a “Debian update”), and it’s no longer released with new versions.

## 1.6.3 (28.10.2026)
- **Overview:** the **SYSTEM** card is titled in capitals.

## 1.6.2 (28.10.2026)
- **Overview:** card names are unified in both languages as **System, CPU, RAM, LAN**.

## 1.6.1 (28.10.2026)
- **Overview:** the row with disks (blinking LEDs) is moved to the top, right below the heading.

## 1.6.0 (28.10.2026)
- **Settings → Network (LAN):** current state (interface, MAC, link speed, mode, IP address, gateway, DNS), changing the computer name, **DHCP or static IP address** (address/mask, gateway), DNS 1–2.
- **Lock-out safeguard:** after an address change you have 90 s to confirm from the new address, otherwise the NAS reverts to the original settings by itself (a bar with a countdown, Confirm / Revert buttons). The NAS also checks that no other device is using the address.
- **Name change:** after a name change, the name in the Windows network and the HTTPS certificate are updated too; the certificate is also renewed after confirming a new IP address.

## 1.5.0 (28.10.2026)
- **English and Czech:** an EN / CZ switch next to the light/dark mode switch, also on the sign-in page. A new installation starts in English; the NAS remembers the chosen language (it also applies in another browser). The whole interface is translated, including help and server messages, with English date and number formats.
- **Blinking disk activity LEDs:** a new Disks card on Overview and LEDs on the drawers in Storage blink on reads and writes (measured every second for each disk; the current speed in a tooltip on mouse hover).

## 1.4.2 (28.10.2026)
- **Overview – Disks card:** transfer shown like the network – **read and write separately**, a large current value, its own chart and the maximum over 5 minutes.

## 1.4.1 (28.10.2026)
- **Overview – Network card:** clearer – **Download and Upload separately**, each with a large current value, its own chart (with its own scale) and the maximum over the last 5 minutes.

## 1.4.0 (28.10.2026)
- **Holbox NAS (Home edition):** a new installation package; existing installations switch to it automatically through an update. Data, pools and settings stay.

## 1.3.1 (28.10.2026)
- **New page version:** after an update the browser always loads the new version of the page (Ctrl+F5 is no longer needed).

## 1.3.0 (28.10.2026)
- **File Station – selecting multiple items:** **select multiple folders and files** by ticking them (in the list and in tiles, “select all”) and **“Download selected – ZIP”** – everything in one ZIP.
- **Whole folder:** the button for the whole current folder is renamed “Whole folder (ZIP)”.

## 1.2.0 (28.10.2026)
- **File Station – download a whole folder as ZIP:** a button at the top for the current folder and “ZIP” for each subfolder. The ZIP is created on the fly – nothing is stored on the NAS disk, it works for large folders too (ZIP64), and photos or videos aren’t needlessly compressed.

## 1.1.0 (28.10.2026)
- **New File Station:** browse files in pools (read-only) – a list or tiles with photo thumbnails, sorting, search within a folder, breadcrumb navigation.
- **Previews:** images, videos, music, PDF and text right in the web admin, browsing with arrows, file download.

## 1.0.3 (28.10.2026)
- **Updates page:** wider windows; the update server address doesn’t wrap.

## 1.0.2 (28.10.2026)
- **Clearer update progress:** the output no longer has “Reading database … %” lines.

## 1.0.1 (28.10.2026)
- **Update verification:** a test update via the update server (no functional changes).

## 1.0.0 (28.10.2026)
- **First version of Holbox NAS:** web administration of a home NAS, installed as a package from the update server. It could:
  - **Overview and Storage & disks:** frames per pool, failure simulation, disk replacement and release, and a pool wizard recommending the RAID type.
  - **Space usage:** a breakdown of used space and how it changes over time.
  - **Folders and Shared folders:** sharing over SMB and NFS, with Previous versions in Windows.
  - **Snapshots:** manual and automatic, with file restore.
  - **Pools:** Pool 1 and Pool 2 can be renamed.
  - **Updates:** new versions straight from the Updates page.
