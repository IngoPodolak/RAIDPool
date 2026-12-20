"""Neue Version suchen (GitHub-Releases „linux-v…“) und mit einem Klick installieren (Passwortabfrage des Systems)."""
import json
import os
import shutil
import subprocess
import urllib.request

from . import VERSION
from .conn import CACHE_DIR

API = "https://api.github.com/repos/IngoPodolak/RAIDPool/releases?per_page=40"


def _v(s):
    try:
        return tuple(int(x) for x in s.split("."))
    except ValueError:
        return (0,)


def check():
    """→ (Version, Download-Adresse, Hinweise) einer neueren Fassung oder None."""
    req = urllib.request.Request(API, headers={"Accept": "application/vnd.github+json", "User-Agent": "RAIDPool-Linux"})
    with urllib.request.urlopen(req, timeout=15) as r:  # noqa: S310
        rels = json.loads(r.read())
    best = None
    for rel in rels:
        tag = rel.get("tag_name") or ""
        if not tag.startswith("linux-v") or rel.get("draft") or rel.get("prerelease"):
            continue
        v = tag[7:]
        deb = next((a["browser_download_url"] for a in rel.get("assets") or [] if a["name"].endswith(".deb")), None)
        if deb and _v(v) > _v(VERSION) and (not best or _v(v) > _v(best[0])):
            best = (v, deb, rel.get("body") or "")
    return best


def install(url):
    """Paket laden und installieren – pkexec fragt nach dem Passwort."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    dest = os.path.join(CACHE_DIR, os.path.basename(url))
    req = urllib.request.Request(url, headers={"User-Agent": "RAIDPool-Linux"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as fh:  # noqa: S310
        shutil.copyfileobj(r, fh)
    tool = shutil.which("pkexec")
    if not tool:
        raise RuntimeError("pkexec fehlt – bitte die Datei per Doppelklick installieren: " + dest)
    r = subprocess.run([tool, "apt-get", "install", "-y", "--reinstall", dest], capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout or "Installation abgebrochen").strip()[-400:])
