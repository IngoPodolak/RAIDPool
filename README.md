# RAIDPool – NAS for Home Assistant

Disk pool and NAS as a Home Assistant app (add-on):

- **Disk pool** from several disks of different sizes, with **duplication per folder** (works like
  StableBit DrivePool) – existing DrivePool disks (NTFS) can be taken over without copying.
- **SMB shares** with users and rights, recycle bin, Time Machine, extra server names/IPs.
- **SSD cache**, **RAID** (0/1/5/6/10/JBOD), **SMART monitoring**, power management.
- **File manager** with tabs, up to three panes side by side, folder tree, photo timeline, media library with
  playlists, full-screen viewer, drag and drop, background copy/move, light/dark and zoom – also on phones.
  Includes the **Home Assistant folders** (config, share, addons …) with a code editor (YAML check, entity
  suggestions, history, search in files), a **terminal** with the `ha` command line and an own **"Files" entry in the
  HA sidebar** (Home Assistant folders and terminal for admins only).
- **Duplicate finder** with trash, pattern detection and folder view.
- **Backup location** for Home Assistant backups, rescue copy of all settings on the disks.
- **Share links** like Google Drive (public, HA login or own login; read/upload/delete; limits, expiry,
  QR code, access requests with push notification).
- **Data protection:** encrypted, versioned **external backups** (restic) to a USB disk, another pool,
  SFTP, S3 or cloud storage (OneDrive, Google Drive, Dropbox …); nightly **integrity check** that repairs
  silently damaged copies; **file versions** with Windows "Previous Versions"; weekly report.
- **More access:** WebDAV, DLNA media server, NFS; file search; photo gallery on link pages.
- **Disk tools:** burn-in test for new disks, SMART history with warnings, storage limit per share.
- Entities and dashboard in Home Assistant via MQTT.
- User interface in **English and German** (switch at the top right).

> **⚠️ Beta** – works directly with your disks. Back up important data first. Starts in `read_only` mode.

## Installation

[![Add repository](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FIngoPodolak%2FRAIDPool)

1. Home Assistant → Settings → Apps → App store → ⋮ → Repositories
2. Add `https://github.com/IngoPodolak/RAIDPool`
3. Install "RAIDPool", **turn off protection mode**, start it

Supported: amd64 and aarch64.

Documentation: [English](raidpool/DOCS.md) · [Deutsch](raidpool/DOCS.de.md) · [Changelog](raidpool/CHANGELOG.md)

---

## Deutsch

NAS-App für Home Assistant: Festplatten-Pool mit Duplizierung pro Ordner (wie StableBit DrivePool, auch
Übernahme bestehender DrivePool-Platten), SMB-Freigaben, SSD-Cache, RAID, SMART, Duplikatsuche,
Backup-Ziel, Freigabe-Links wie Google Drive, verschlüsselte externe Sicherung, Integritätsprüfung,
Dateiversionen, WebDAV/DLNA/NFS, Dateisuche, Plattentest und Entitäten in Home Assistant. Oberfläche auf
Deutsch und Englisch.

> **⚠️ Beta** – arbeitet direkt mit deinen Festplatten. Vorher ein Backup wichtiger Daten anlegen.
> Startet im Modus `read_only`.

Installation: Repository `https://github.com/IngoPodolak/RAIDPool` im App-Store hinzufügen, „RAIDPool“
installieren, **Schutzmodus ausschalten**, starten. Anleitung: [DOCS.de.md](raidpool/DOCS.de.md)

## Development without real disks

```bash
python3 raidpool/tests/make_fake_drivepool.py /tmp/nasdev
cd raidpool/rootfs/opt/nas && NAS_DEV=1 NAS_PORT=8199 python3 -m nas
# Browser: http://127.0.0.1:8199
```

*DrivePool is a product of StableBit (Covecube Inc.). RAIDPool is not affiliated with StableBit.*
