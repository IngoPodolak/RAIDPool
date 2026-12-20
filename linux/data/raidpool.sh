#!/bin/sh
# RAIDPool für Linux starten
# VLC zeichnet sein Bild in ein X11-Fenster – unter Wayland deshalb über XWayland
export GDK_BACKEND=${RAIDPOOL_GDK_BACKEND:-x11}
export PYTHONPATH=/usr/lib/raidpool${PYTHONPATH:+:$PYTHONPATH}
exec python3 -m raidpool_linux "$@"
