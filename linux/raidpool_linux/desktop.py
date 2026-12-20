"""Einbindung in den Linux-Desktop: Standard-Dateimanager (Ordner öffnen mit RAIDPool), Autostart, Dateien öffnen."""
import os
import shutil
import subprocess

DESKTOP_ID = "raidpool-files.desktop"


def is_default():
    try:
        r = subprocess.run(["xdg-mime", "query", "default", "inode/directory"], capture_output=True, text=True, timeout=5, check=False)
        return r.stdout.strip() == DESKTOP_ID
    except (OSError, subprocess.TimeoutExpired):
        return False


def set_default(on):
    """Ordner (Schreibtisch, „Ordner öffnen“ in Programmen, Downloads im Browser …) mit RAIDPool öffnen –
    oder zurück zum Dateimanager des Systems."""
    if on:
        target = DESKTOP_ID
    else:
        target = next((d for d in ("org.gnome.Nautilus.desktop", "nemo.desktop", "nautilus.desktop", "org.kde.dolphin.desktop",
                                   "thunar.desktop", "pcmanfm.desktop") if _exists(d)), "")
    if target:
        subprocess.run(["xdg-mime", "default", target, "inode/directory", "application/x-gnome-saved-search"],
                       timeout=5, check=False)


def _exists(did):
    for d in (os.path.expanduser("~/.local/share/applications"), "/usr/local/share/applications", "/usr/share/applications",
              "/var/lib/flatpak/exports/share/applications"):
        if os.path.exists(os.path.join(d, did)):
            return True
    return False


def open_with_system(path):
    """Datei mit dem Programm öffnen, das Linux dafür vorsieht (nie RAIDPool selbst für Ordner)."""
    for cmd in (["gio", "open", path], ["xdg-open", path]):
        if shutil.which(cmd[0]):
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)  # noqa: S603
            return
    raise ValueError("Kein Programm zum Öffnen gefunden")


def theme():
    """Hell/dunkel und Akzentfarbe von GNOME (Zorin, Ubuntu …)."""
    dark, accent = False, "#3584e4"

    def gs(schema, key):
        try:
            r = subprocess.run(["gsettings", "get", schema, key], capture_output=True, text=True, timeout=3, check=False)
            return r.stdout.strip().strip("'")
        except (OSError, subprocess.TimeoutExpired):
            return ""
    cs = gs("org.gnome.desktop.interface", "color-scheme")
    th = gs("org.gnome.desktop.interface", "gtk-theme").lower()
    dark = cs == "prefer-dark" or "dark" in th
    ac = gs("org.gnome.desktop.interface", "accent-color")
    accents = {"blue": "#3584e4", "teal": "#2190a4", "green": "#3a944a", "yellow": "#c88800", "orange": "#ed5b00",
               "red": "#e62d42", "pink": "#d56199", "purple": "#9141ac", "slate": "#6f8396"}
    if ac in accents:
        accent = accents[ac]
    else:   # Zorin: Akzent steckt im Namen des Themas (z. B. ZorinPurple-Dark)
        for k, v in {"purple": "#9141ac", "green": "#3a944a", "orange": "#ed5b00", "red": "#e62d42", "grey": "#6f8396",
                     "blue": "#15a6f0"}.items():
            if "zorin" in th and k in th:
                accent = v
    return {"dark": dark, "accent": accent}


AUTOSTART = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "autostart", "raidpool.desktop")


def autostart_enabled():
    try:
        return "Hidden=true" not in open(AUTOSTART, encoding="utf-8").read()
    except OSError:
        return False


def set_autostart(on):
    """Beim Anmelden im Hintergrund starten (Abgleich der offline verfügbaren Ordner, Symbol oben rechts)."""
    if on:
        os.makedirs(os.path.dirname(AUTOSTART), exist_ok=True)
        with open(AUTOSTART, "w", encoding="utf-8") as fh:
            fh.write("[Desktop Entry]\nType=Application\nName=RAIDPool\nComment=Abgleich der offline verfügbaren Ordner\n"
                     "Exec=raidpool --background\nIcon=raidpool\nTerminal=false\nX-GNOME-Autostart-enabled=true\n"
                     "X-GNOME-Autostart-Delay=5\n")
    else:
        try:
            os.remove(AUTOSTART)
        except OSError:
            pass
