"""Diagnose-Protokoll des Players (Browser, Windows- und Android-App)."""
import os
import re
import threading
import time

from . import config

# ------------------------------------------------------------ Diagnose
# Player-Ereignisse aus Browser, Windows- und Android-App – bleiben nur auf diesem Server (DATA_DIR/diag), damit sich
# Probleme ohne Rätselraten nachvollziehen lassen (auch über die KI-Schnittstelle: Werkzeug „app_logs“).
DIAG_DIR = os.path.join(config.DATA_DIR, "diag")
_diag_lock = threading.Lock()


def diag_add(body):
    src = re.sub(r"[^a-z0-9-]", "", str(body.get("src") or "browser").lower())[:30] or "browser"
    lines = [str(x)[:2000].replace("\n", " ⏎ ") for x in (body.get("lines") or [])[:500]]
    if not lines:
        return {"ok": True}
    os.makedirs(DIAG_DIR, exist_ok=True)
    f = os.path.join(DIAG_DIR, src + ".log")
    day = time.strftime("%Y-%m-%d ")
    with _diag_lock:
        try:
            if os.path.getsize(f) > 1_000_000:
                os.replace(f, f + ".1")
        except OSError:
            pass
        with open(f, "a", encoding="utf-8") as fh:
            for ln in lines:
                fh.write((ln if ln[:4].isdigit() and ln[4:5] == "-" else day + ln) + "\n")
    return {"ok": True}


def diag_read(src=None, lines=200, search=None):
    if not os.path.isdir(DIAG_DIR):
        return {"sources": [], "lines": []}
    srcs = sorted(f[:-4] for f in os.listdir(DIAG_DIR) if f.endswith(".log"))
    if not src:
        return {"sources": srcs, "lines": []}
    src = re.sub(r"[^a-z0-9-]", "", src.lower())
    out = []
    for f in (os.path.join(DIAG_DIR, src + ".log.1"), os.path.join(DIAG_DIR, src + ".log")):
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:
                out += fh.read().splitlines()
        except OSError:
            pass
    if search:
        out = [x for x in out if search.lower() in x.lower()]
    return {"sources": srcs, "lines": out[-max(1, min(int(lines or 200), 2000)):]}
