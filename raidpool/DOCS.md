# RAIDPool

*Deutsche Anleitung: [DOCS.de.md](DOCS.de.md)*

Disk pool and NAS for Home Assistant: combine several disks into one pool with per-folder duplication
(works like StableBit DrivePool), SMB shares, SSD cache, RAID, duplicate finder, backups and share links.

> **⚠️ Beta.** RAIDPool works directly with your hard disks. Back up important data before using it.
> With `read_only: true` (default) nothing on the disks is changed – only switch it off once everything
> looks right. Use at your own risk.
>
> The user interface is currently in German; an English interface is planned.

## After installing: turn off protection mode

RAIDPool needs direct access to the disks. Home Assistant enables **protection mode** for new apps,
which prevents exactly that ("Operation not permitted" when mounting).
Settings → Apps → RAIDPool → turn off **Protection mode** → restart the app.

## Basics

- Detects disks (SATA/USB/NVMe) with model, serial number and size.
- **SMART monitoring** (temperature, power-on hours, critical attributes, NVMe wear). Sleeping disks are
  **not** woken up by default.
- **Take over an existing DrivePool:** NTFS disks are mounted, the `PoolPart.<GUID>` folders are detected
  and combined into one drive with mergerfs. Files stay normal files on NTFS – every disk can still be read
  on a Windows PC, and DrivePool can take the disks back at any time.
- **Duplication analysis:** for every file RAIDPool counts on how many disks it is stored. Per folder you
  see actual vs. target duplication, files below target and **diverging copies** (same file, different size).
- **Target duplication per folder** (inherited by subfolders), or adopt the detected DrivePool duplication
  with one click.

## Duplication

The **duplication service** (tab "Duplizierung") keeps every file on as many different disks as its
folder's target requires.

- **Real time:** as soon as a file has been completely written (closed), it is duplicated – after about
  2 seconds instead of a quiet period. The quiet period (default 30 s) only applies if it is unclear whether a
  file is still being written, or if it changed while being copied.
- **Daily check** (default 04:00) and when the app starts.
- **New copies** go to the disk with the most free space – first as a temporary file, then renamed.
- **Verified copies:** while copying, a checksum is calculated; the new copy is read back from the disk and
  compared (setting "Verify every new copy", on by default). The checksum is stored for the integrity check right
  away. A copy whose content changed unnoticed since its last check (bit rot) is never used as a source – the
  next good copy is used instead and the damaged one is reported.
- **Diverging copies:** depending on the setting the newest wins, or it is only reported. Copies with the
  same age are never decided automatically.
- **Balancing** moves files from full to empty disks (manually or daily).
- **Remove a disk from the pool:** copies everything that would otherwise be missing first.
- Only runs when `read_only` is off.

**Speed** (Duplication settings → "Safety and speed"):
- **Read from the best copy** (on by default): for duplicated files, SSDs and disks that are already running are
  read first – sleeping disks are not woken up unnecessarily.
- **Spread new files across several disks** (off by default): instead of always the disk with the most free
  space (like DrivePool), new files are distributed randomly, weighted by free space. Faster when several
  files are written at the same time.
- Folder listings read all disks in parallel.

Note: like DrivePool's background duplication, a new file is written to one disk first; the second copy is
created right after the file is closed. With the SSD cache and instant copy, every file exists twice right away.

## SSD cache

Overview → pool → **SSD cache → Set up**. New files are written to the SSD first and moved to the disks
later, where duplication applies. Can use the Home Assistant system SSD or a separate SSD.
- **Instant copy** (on by default): as soon as a file is completely written, it is additionally copied (verified)
  to a disk. No file exists only on the SSD, while writing stays as fast as the SSD. The mover later only writes
  the missing copies. When off, a file exists only once (on the SSD) until it is moved.
  Sleeping disks are not woken up for this: if a suitable disk is running, the copy goes there immediately; if
  all are asleep, RAIDPool collects the files and copies them after the configured waiting time at the latest
  (default 30 minutes, 0 = always immediately). Short-lived files (logs, temporary backup files) have usually
  been deleted by then. RAIDPool detects whether a disk is running from its activity and its sleep setting,
  without accessing it.
- **Read cache** (off by default): files read several times via the shares within 24 h are additionally kept on
  the SSD and served from there. The disk copies stay unchanged; unused files are removed from the SSD again
  (after 14 days by default, or immediately when the write cache needs the space). Downloads in progress (e.g. `*.part`, archives being extracted)
can be held on the SSD until they are finished.

## RAID

Tab **RAID** → "+ RAID anlegen": RAID 0/1/5/6/10 or JBOD with ext4/xfs. **All data on the selected disks
is erased** – you have to type the name to confirm. The array can then be added to a pool. Whether RAID is
possible depends on the system's Linux kernel; the app shows it.

## Failure, restart, power loss

- **Disk failure:** detected, removed from the pool and reported in HA; duplicated files are copied to the
  remaining disks right away. Files stored only once on the failed disk are lost (as with DrivePool).
  "Ersetzen …" adds a new disk and restores the target duplication.
- **Restart:** disks are unmounted cleanly; after start a check runs and leftovers of aborted copies are removed.
- **Power loss:** unclean NTFS disks are mounted read-only until checked (Disks → "Prüfen und reparieren").
  A UPS with the NUT integration is recommended.

## Home Assistant integration

With the **Mosquitto broker** add-on, RAIDPool creates devices and entities automatically via MQTT:
switches (SMB, duplication, per-disk shares), buttons (check, balance, duplicate search, SMART refresh)
and sensors for pools and disks (usage, files, below target, temperature, health …).

**Dashboard:** Overview → "Dashboard in HA erzeugen" creates a "RAIDPool" dashboard. It needs the cards
**apexcharts-card** and **Bubble Card**.

## Backups and disaster recovery (tab "Home Assistant")

- **Backup location:** tab "Home Assistant" → **Install** copies the bundled integration "RAIDPool" into
  Home Assistant (only on request; updates afterwards are automatic). After a restart HA shows it as
  discovered – add it, then enable **RAIDPool** under *Settings → System → Backups → Backup settings*.
  Backups go straight to the pool without a network mount.
- **Network storage:** "+ Einbinden …" adds a pool folder to HA as media, share or backup storage.
- **System SSD failed:** install Home Assistant OS on a new SSD, install RAIDPool and start it. Pools, RAID,
  shares and backup folder are restored from the rescue copy on the disks (folder `.raidpool`). Then add the
  integration and restore the latest backup from RAIDPool.

## SMB shares

Tab **Freigaben**: share the **whole pool** and/or **single folders**, with per-user rights (none, read,
read + write), guest access, recycle bin, macOS/Time Machine options, additional server names and IP
addresses (to replace an old Windows server without changing addresses). The official Samba add-on uses
port 445 as well – only one of them can run.

Users can be taken over from Home Assistant or created as SMB-only users. Home Assistant does not hand out
passwords, so SMB users get their own password.

Other apps can adopt these rights: if an app creates the file `raidpool_shares.request` in its config folder, RAIDPool
writes `raidpool_shares.json` next to it – the folders each Home Assistant user may use below `/media` and `/share`,
as long as they are mounted in Home Assistant as network storage. It contains no passwords.

## Per-disk shares and network shares

- **Per-disk shares:** every pool disk can additionally be shared on its own (`\\server\Platte-<name>`).
- **Network shares:** SMB/NFS shares from other devices can be added like a disk – into a pool or for the
  duplicate finder.

## Duplicate finder

Tab **Duplikate** finds files with identical content (name does not matter). Pool duplication copies are
not counted. Size → sample comparison → full comparison; before deleting, every file is compared byte by
byte with a remaining copy, and at least one file per group always stays. Deleted files go to a trash
folder first; "Compare" shows each deleted file next to the copy that was kept, and single files can be restored. Runs with lowest CPU and I/O priority.
- **AI interface:** `dupes_status` and `dupes_groups` read the results (optionally for one folder); with "Allow actions"
  `dupes_scan` starts a targeted search and `dupes_delete` moves chosen copies to the trash after an explicit
  confirmation – one file of each group always stays.

## Share links (external access)

**Off by default** (it opens access from the internet) – tab "Freigaben" → **Externe Links** → enable.
A link shares a folder like Google Drive:

- Access: anyone with the link, Home Assistant login, or a username/password just for this link.
- Rights: read / read + upload (never overwrites) / read, upload and delete (to a trash folder).
- Optional limits (total size, file size, number of files) and expiry date (default 30 days).
- Start page lists all shares that need a login; visitors can **request access** – you get a push
  notification with Allow/Deny.
- Share dialog with QR code, WhatsApp, e-mail etc.

**Address:** by default the Home Assistant address (`https://<ha>/raidpool-share/…`, needs the integration),
which works with every remote access HA already has (Nabu Casa, Cloudflare, port forwarding, Tailscale).
Alternatively an own address pointing to the link server on port 38098 (Cloudflare tunnel public hostname,
reverse proxy, or port forwarding with a certificate from `/ssl`).

**Direct data path (optional):** the link page stays behind Cloudflare/HA while files go directly to the
server – own DNS-only hostname kept up to date via the Cloudflare API, Let's Encrypt certificate via
Cloudflare DNS, port forwarding via UPnP. Peer-to-peer (WebRTC) is available as a further option.

## Sorting

The **Sorting** tab tidies folders by rules – as a preview first; nothing is moved before you approve.

- **Profile:** source (what to sort), target folder and rules. Several profiles possible.
- **Rules** (top to bottom, first match wins): *known names* (name contains the name of an existing
  subfolder – case, hyphens, underscores and optionally digits ignored; optional type folders such as
  Pictures/Videos), *multi-part* (Part/Pt/Vol/Episode/Scene/S01E02 … → `<folder>/<name>/Teil 01`),
  *pattern or file type* (contains / wildcard / regular expression; `{name}`, `{typ}`, `{1}` in the
  target) and *rest* (collect unmatched items in a folder or leave them).
- **New names** (part of *known names*): names recurring in several titles (at the start or end, any spelling), names with a
  date and folders named like a name get their own folder (e.g. under `Zu entscheiden`), from a set number of matches.
- **Folder names / opening folders:** if a file name says nothing or no rule matches, the parent folder's name counts;
  a folder that fits nowhere as a whole is sorted item by item (depth adjustable), fully emptied folders are removed.
- **Releases and sites** (part of *multi-part*): scene releases and titles starting with a known site or an existing
  series folder ("site-a title …") become an episode of that series; such folders are emptied into the episode folder.
- **Dissolve subfolders** (tidy up, optional): only type folders remain, image-only folders stay as picture sets;
  leftover `Thumbs.db` etc. go to the pool's recycle bin.
- **Tidy up:** every subfolder of the chosen folders gets its type folders; loose files go there.
- **Aliases:** other name → main folder; alias folders are merged into the main folder.
- **Preview:** reads only the file index (no disk access); summary per rule, full old → new list
  (CSV download), suggestions for similar folder names and frequent name parts. Items can be
  deselected or redirected.
- **Move:** within the pool, never overwrites, low priority, every run logged and undoable.
- **Recheck unrecognised:** the rest folder and the series' "Zu entscheiden" are rechecked with every preview
  (optional); the button "Recheck unrecognised" checks only these folders.
- **Remove empty folders** (per profile): after moving, remove all empty subfolders in the source, "Zu entscheiden",
  series, name and tidy folders; undo restores them.
- **Sort collection** (own profile type): fixed split into performers (videos/pictures), series (episodes without
  subfolders, optionally renamed uniformly), films (all parts in one folder) and "to decide" with a reason, based on all
  clues together (names, sites, date, release, parts, episode numbers, length); existing folders count as known.
- **Remember corrections** (collection): "Remember as … performer / series / film" in the preview – applies to all
  entries with that keyword from then on.
- **Own word lists:** release markers, sites/studios ("Name|abbr"), common and filler words – edit, import and export
  them in the tab; they are stored only on the server.
- **Export / import:** save a profile as a JSON file (backup or for another RAIDPool) and load it again –
  as a new profile; if the file's pool does not exist, the current pool is used.
- **AI interface:** the `sorter_*` tools (profiles, preview, items, adjust, export/import) let an assistant
  prepare a sort run; moving and undoing need "Allow actions" and an explicit confirmation.

## File manager (tab "Files")
Browse, copy, move and share files right in RAIDPool – pools, other disks and network shares.

- **Tabs and panes:** open folders in tabs; show one, two or three panes side by side (buttons at the top right).
  The folder tree on the left expands like in Windows; right-click a folder to add it to the favorites.
- **Views:** List (names only), Details (choose the columns with the ⚙ button), Tiles (with previews),
  Photos (timeline by day/month/year or folder, slideshow) and Media (music and videos with playlists).
  Sort by name, date, size, type or extension and optionally group by type, date, size or first letter.
- **Selecting:** click, Ctrl+click, Shift+click or the round check boxes. Keyboard: arrows, Enter, Backspace,
  F2 (rename), Del, Ctrl+A/C/X/V, Tab switches between panes.
- **Drag and drop:** between panes, onto folders, tabs, the path bar or the tree. The switch "Drag: Copy / Move / Ask"
  decides what happens; on the first drop RAIDPool asks once. Ctrl when dropping always copies, Shift always moves.
  Files dragged in from your computer are uploaded (also whole folders).
- **Transfers** run in the background with progress (button "Transfers" at the top). Existing files: keep both,
  replace or skip.
- **Deleting** moves items into the pool's recycle bin (`.nas-recycle/Dateimanager`); permanent deletion is optional.
- **Info pane:** General, Details (photo data such as camera and exposure, video length), Location (which disks hold
  the file, SMB share, links) and Versions (restore older versions). Choose the visible tabs with ⚙.
- **Viewer and player:** photos, videos and music full screen, arrow keys, slideshow, queue, shuffle, repeat,
  "Save as playlist", mini player while you keep working.
- **Look:** light/dark switch and a zoom setting (− 100 % +), both remembered per device. On phones the tree
  opens via ☰ and tapping opens files directly.
- Search uses the file index for pools (instant, disks stay asleep) and a live search on other disks.
- With the option `read_only` or on write-protected disks everything is read only.

### Home Assistant folders and editor (admins only)
- **Home Assistant** appears in the sidebar like a pool with the folders config, share, media, ssl (read only),
  backup, addons and addon_configs – copy, move, upload, ZIP/unzip and delete (into a separate recycle bin) work as
  in a pool. Only Home Assistant administrators see it; switch it off in the tab "Home Assistant" → "File manager".
- **Editor:** text files (YAML, JSON, Python, JS, shell, …) open in a built-in editor with syntax highlighting, line
  numbers, tabs, find/replace (Ctrl+F/H), go to line (Ctrl+G), comment toggle (Ctrl+/), indentation and entity
  suggestions in YAML (type `light.` or Ctrl+Space). YAML errors are marked live; `!secret`/`!include` are understood.
- Every save keeps the previous version (**History**, last 30). If the file was changed in the meantime, RAIDPool asks.
- **Search in files** (Ctrl+Shift+F, also regular expressions) and buttons **Check configuration**, **Reload YAML**
  and **Restart** (checks first).
- **Terminal** (admins only): button at the top or right-click → "Open terminal here". A bash shell inside the
  RAIDPool app with `ha` (e.g. `ha core check`, `ha core restart`, `ha addons`), nano, vim, htop, git, jq, curl,
  rsync. Home Assistant folders: `/homeassistant` (config), `/share`, `/media`, `/ssl`, `/backup`, `/addons`,
  `/addon_configs`; pools under `/mnt/nas/pools`. Several terminals as tabs; they keep running when you close the
  window. Ctrl+C with a selection copies, Ctrl+V pastes. Phones get an extra key row (Esc, Tab, Ctrl, arrows …).
  Note: this is not a shell on the Home Assistant host itself (like the "Advanced SSH" app with protection mode off),
  and there is no SSH access from other computers.
- **Own sidebar entry "Files":** with the RAIDPool integration installed, Home Assistant shows the file manager as its
  own sidebar entry – for all users. Non-admins only see the shares their share user may access (the SMB user with
  the same name as in Home Assistant, or with the HA name as additional login; tab "Shares"), read-only or writable
  exactly as on the network. No pools, disks, Home Assistant folders, terminal, links or versions; transfers and
  playlists of other users stay hidden. Switch it on/off in the tab "Home Assistant". After the update the integration is updated
  automatically; restart Home Assistant once.

### Renaming and changing the target
- When a folder is renamed or moved, its duplication setting moves with it; copies on other disks are renamed too.
- When a folder's target is lowered, RAIDPool removes the excess copies inside it (only if all copies are identical).

## Protection tab

- **External backup:** encrypted and versioned with restic. Destinations: USB/single disk (also "back up as
  soon as the disk is plugged in"), another pool, SFTP server (RAIDPool shows its public SSH key), S3 storage
  (Backblaze B2, Wasabi, Hetzner, Amazon, MinIO), restic REST server or cloud storage via rclone (OneDrive,
  Google Drive, Dropbox, pCloud, Box – sign in, then paste the address of the error page shown afterwards).
  **Write down the backup password** – without it the backup cannot be opened after a total failure.
  Restore single files/folders into a new folder "Wiederhergestellt" or to the original location.
- **Integrity check:** reads every file at night, stores checksums and compares all copies. A damaged copy is
  replaced from a good one; files without a good copy are reported. RAID arrays are checked monthly.
- **File versions:** turn on "Previous versions" per share. Changed files are kept (default: hourly, 30 days,
  max. 10 % of the pool) and appear in Windows under Properties → Previous Versions, or in RAIDPool via
  "Restore file". Deleted files can be restored too.
- **Weekly report:** summary via the Home Assistant app, an email notify service or a notification in HA.

## More ways to access (Shares tab)

- **WebDAV** (ports 5005 HTTP / 5006 HTTPS): same users, passwords and rights as SMB.
- **DLNA media server:** TVs find movies, music and photos of the selected folders.
- **NFS** (port 2049, without portmapper): `mount -t nfs -o vers=3,proto=tcp,port=2049,mountport=2049,nolock server:/path /mnt/x`.
- **Storage limit per share:** shown as drive size in Windows; when reached, the share becomes read-only.

## Search, disk test, SMART history

- **Search** (top right): searches the file index of all pools without waking the disks.
- **Disk test** (Disks tab, only for disks outside pools): read-only or destructive surface test, then SMART
  long test. **SMART history** records error counters and warns when they rise.

## Language

The interface follows the browser language; switch at the top right. Notifications, the weekly report and
entity names use the Home Assistant language (tab "Home Assistant" → Language).

## Power management

Per disk under **Disks → Energie**: always on (no standby, head parking off, keeps USB enclosures awake),
vendor default, or spin down after 30 min – 5 h.

## Proxmox

For SMART values pass through the **SATA/HBA controller via PCIe**. If only single disks are passed
through, HA sees "QEMU HARDDISK" without SMART; pool and duplication still work.

Windows fast startup: disks last used on a Windows PC with fast startup can only be mounted read-only.
Shut Windows down completely first.

## Safety

`read_only: true` (default) mounts **everything read-only**. Removing a pool **does not delete files** –
only the setting and the index.

## Options

| Option | Meaning |
|---|---|
| `read_only` | Mount everything read-only (recommended at the start) |
| `auto_mount_ntfs` | Mount NTFS disks at start to find DrivePool folders |
| `power_default` | Default power mode: `always`, `vendor` or `spindown` |
| `spindown_minutes` | Time until spin-down in mode `spindown` |
| `smart_interval_minutes` | Interval between SMART queries |
| `smart_wake_disks` | Wake sleeping disks for SMART |
| `publish_sensors` | Send sensors to Home Assistant |
| `sensor_interval_seconds` | Sensor update interval |
| `log_level` | Log level |

## Reporting problems

Please use [GitHub Issues](https://github.com/IngoPodolak/RAIDPool/issues) and attach the diagnostics
file (tab "Home Assistant" → "Diagnose herunterladen"). It contains no passwords, tokens or file names.

*DrivePool is a product of StableBit (Covecube Inc.). RAIDPool is not affiliated with StableBit; it only
reads and keeps the disk layout compatible.*
