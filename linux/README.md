# RAIDPool for Linux

File manager for Ubuntu-based desktops (Zorin OS, Linux Mint, Pop!_OS, Ubuntu, Debian with GNOME):
places on this PC and on the RAIDPool server in one window, folders available offline with two-way sync,
and optionally the default file manager for folders.

## Install
1. Download `raidpool-linux_<version>_all.deb` from the latest release tagged `linux-v…`.
2. Double-click it (Software installer) – or in a terminal: `sudo apt install ./raidpool-linux_*.deb`
3. Start “RAIDPool Dateimanager”, enter the code from RAIDPool → Freigaben → “Windows-App und Handy” → “Gerät koppeln”.

New versions are offered by the app itself (one click, asks for your password).

## Build
`linux/build-deb.sh out` – needs only `dpkg-deb`. Runtime: Python 3, GTK 3, WebKit2GTK (4.1 or 4.0), Pillow.
