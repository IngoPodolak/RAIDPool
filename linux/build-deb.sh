#!/bin/sh
# Baut das Paket raidpool-linux_<Version>_all.deb (Ubuntu, Zorin, Mint, Debian, Pop!_OS …).
set -e
cd "$(dirname "$0")"
V=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' raidpool_linux/__init__.py)
OUT=${1:-dist}
B=$(mktemp -d)
chmod 755 "$B"
mkdir -p "$B/DEBIAN" "$B/usr/lib/raidpool" "$B/usr/share/raidpool" "$B/usr/bin" "$B/usr/share/applications" \
         "$B/usr/share/icons/hicolor/scalable/apps" "$B/usr/share/doc/raidpool-linux"
cp -r raidpool_linux "$B/usr/lib/raidpool/"
find "$B/usr/lib/raidpool" -name __pycache__ -prune -exec rm -rf {} +
cp -r ../raidpool/rootfs/opt/nas/web "$B/usr/share/raidpool/web"
install -m 755 data/raidpool.sh "$B/usr/bin/raidpool"
install -m 644 data/raidpool-files.desktop "$B/usr/share/applications/"
install -m 644 ../raidpool/rootfs/opt/nas/web/icon.svg "$B/usr/share/icons/hicolor/scalable/apps/raidpool.svg"
install -m 644 CHANGELOG.md "$B/usr/share/doc/raidpool-linux/changelog"
SIZE=$(du -sk "$B/usr" | cut -f1)
cat > "$B/DEBIAN/control" <<CTL
Package: raidpool-linux
Version: $V
Section: utils
Priority: optional
Architecture: all
Installed-Size: $SIZE
Depends: python3 (>= 3.8), python3-gi, gir1.2-gtk-3.0, gir1.2-webkit2-4.1 | gir1.2-webkit2-4.0, python3-pil, xdg-utils, python3-vlc, vlc-plugin-base
Recommends: ffmpegthumbnailer, poppler-utils, libglib2.0-bin, policykit-1 | pkexec, gir1.2-ayatanaappindicator3-0.1, vlc-plugin-video-output
Suggests: libimage-exiftool-perl
Maintainer: Ingo Podolak <noreply@github.com>
Homepage: https://github.com/IngoPodolak/RAIDPool
Description: RAIDPool – Dateimanager für Linux
 Dateien auf diesem PC und auf dem RAIDPool-Server in einer Oberfläche,
 mit offline verfügbaren Ordnern (Abgleich in beide Richtungen).
 Kann als Standard-Dateimanager verwendet werden.
CTL
cat > "$B/DEBIAN/postinst" <<'PI'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
exit 0
PI
cp "$B/DEBIAN/postinst" "$B/DEBIAN/postrm"
chmod 755 "$B/DEBIAN/postinst" "$B/DEBIAN/postrm"
mkdir -p "$OUT"
dpkg-deb --root-owner-group --build "$B" "$OUT/raidpool-linux_${V}_all.deb"
rm -rf "$B"
echo "$OUT/raidpool-linux_${V}_all.deb"
