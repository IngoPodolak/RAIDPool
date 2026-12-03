"""Kamera-Begleitdateien zu ihren Fotos/Videos legen.

Kameras und Drohnen schreiben neben die eigentlichen Aufnahmen Zusatzdateien (DJI: .LRF Vorschauvideo, .SRT Flugdaten;
Canon/Sony: .THM, .XML; Apple: .AAE …). Foto-Programme wie Immich übernehmen nur die Aufnahmen und benennen sie beim
Einsortieren um (z. B. „2026-11-12-Urlaub 2026-DJI_0042.MP4“). Die Begleitdateien bleiben im Import-Ordner liegen.

Dieser Dienst sucht für jede Begleitdatei im Quellordner die passende Aufnahme im Zielordner – deren Name endet auf
„-<ursprünglicher Name>.<Endung>“ – und legt die Begleitdatei mit demselben Namen daneben:
    DJI_0042.LRF  →  Alben/Urlaub 2026/2026-11-12-Urlaub 2026-DJI_0042.LRF
Nichts wird überschrieben; was (noch) nicht zuzuordnen ist, bleibt liegen und wird beim nächsten Lauf erneut versucht.
"""
import logging
import os
import re
import threading
import time

log = logging.getLogger("nas")

DEFAULT_EXT = ["lrf", "lrv", "srt", "thm", "xml", "aae", "xmp", "dat", "wav", "gpx", "lrc", "srt2", "osd"]
MEDIA_EXT = {"jpg", "jpeg", "png", "heic", "heif", "webp", "gif", "tif", "tiff", "bmp", "dng", "cr2", "cr3", "crw", "nef",
             "nrw", "arw", "srf", "sr2", "raf", "rw2", "orf", "pef", "srw", "x3f", "3fr", "iiq", "mp4", "mov", "m4v",
             "avi", "mkv", "mts", "m2ts", "3gp", "insv", "insp", "360", "mpg", "mpeg", "wmv", "webm"}
DEFAULTS = {"enabled": False, "pool": None, "source": "ServerFolders/Bilder-Import/_nicht_importiert",
            "target": "ServerFolders/Bilder/Alben", "ext": DEFAULT_EXT, "min_age_min": 10, "interval_min": 10}


class Companions:
    def __init__(self, app):
        self.app = app
        self.settings = app.settings
        self.lock = threading.Lock()
        self.last = None          # Ergebnis des letzten Laufs
        self.running = False
        self.history = []         # letzte Verschiebungen (für die Oberfläche)

    def cfg(self):
        c = dict(DEFAULTS)
        c.update(self.settings.data.get("companions") or {})
        if not c.get("pool"):
            pools = self.settings.data.get("pools") or []
            c["pool"] = pools[0]["id"] if pools else None
        return c

    def save_cfg(self, body):
        c = self.cfg()
        for k in ("enabled", "pool", "source", "target", "min_age_min", "interval_min"):
            if k in body:
                c[k] = body[k]
        if "ext" in body:
            ext = body["ext"]
            if isinstance(ext, str):
                ext = re.split(r"[\s,;]+", ext)
            c["ext"] = sorted({e.strip(". ").lower() for e in ext if e.strip(". ")})
        for k in ("source", "target"):
            c[k] = (c[k] or "").strip().strip("/")
            if ".." in c[k].split("/"):
                raise ValueError("Ungültiger Ordner")
        with self.settings.lock:
            self.settings.data["companions"] = c
            self.settings.save()
        return {"ok": True, "cfg": c}

    def status(self):
        return {"cfg": self.cfg(), "running": self.running, "last": self.last, "history": self.history[:30]}

    # ------------------------------------------------------------ Planer
    def loop(self, stop):
        nxt = time.time() + 120
        while not stop.wait(30):
            c = self.cfg()
            if not c["enabled"] or time.time() < nxt:
                continue
            nxt = time.time() + max(2, int(c.get("interval_min") or 10)) * 60
            try:
                self.run()
            except Exception:  # noqa: BLE001
                log.exception("Begleitdateien")

    def start(self):
        if self.running:
            raise ValueError("Läuft schon")
        threading.Thread(target=self.run, kwargs={"force": True}, daemon=True, name="companions").start()
        return {"ok": True}

    # ------------------------------------------------------------ Ablauf
    def _paths(self, c):
        pool = self.settings.pool(c["pool"]) if c.get("pool") else None
        if not pool:
            raise ValueError("Kein Pool gewählt")
        mp = self.app.pools.mountpoint(pool)
        return pool, os.path.join(mp, c["source"]), os.path.join(mp, c["target"])

    def run(self, force=False):
        with self.lock:
            if self.running:
                return self.last
            self.running = True
        c = self.cfg()
        res = {"t": int(time.time()), "moved": 0, "waiting": 0, "ambiguous": 0, "errors": [], "force": force}
        try:
            _pool, src, dst = self._paths(c)
            if not os.path.isdir(src) or not os.path.isdir(dst):
                res["note"] = "Quell- oder Zielordner gibt es (noch) nicht"
                return res
            exts = {e.lower() for e in c["ext"]}
            min_age = 0 if force else int(c.get("min_age_min") or 10) * 60
            items = []
            for dp, dirs, files in os.walk(src):
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                for f in files:
                    stem, ext = os.path.splitext(f)
                    if ext[1:].lower() in exts:
                        p = os.path.join(dp, f)
                        try:
                            st = os.stat(p)
                        except OSError:
                            continue
                        if time.time() - st.st_mtime >= min_age:
                            items.append((p, stem, ext, st))
            if not items:
                return res
            media = self._media_index(dst)
            for p, stem, ext, st in items:
                try:
                    tgt = self._match(media, src, p, stem, st)
                    if tgt is None:
                        res["waiting"] += 1
                        continue
                    if tgt == "ambiguous":
                        res["ambiguous"] += 1
                        continue
                    folder, mstem = tgt
                    out = os.path.join(folder, mstem + ext)
                    if os.path.lexists(out):
                        if os.path.getsize(out) == st.st_size:
                            os.unlink(p)           # liegt schon dort – doppelte Kopie im Import aufräumen
                            res["moved"] += 1
                        else:
                            res["errors"].append(f"{os.path.basename(out)}: gibt es schon mit anderem Inhalt")
                        continue
                    try:
                        os.rename(p, out)
                    except OSError:
                        import shutil  # noqa: PLC0415
                        shutil.move(p, out)
                    res["moved"] += 1
                    rel_out = os.path.relpath(out, dst)
                    self.history.insert(0, {"t": int(time.time()), "from": os.path.relpath(p, src), "to": rel_out})
                    del self.history[200:]
                    try:
                        self.app.rep.external_event("write", out, None)
                    except Exception:  # noqa: BLE001
                        pass
                except OSError as e:
                    res["errors"].append(f"{os.path.basename(p)}: {e}")
            # leere Ordner im Import aufräumen (den Quellordner selbst stehen lassen)
            for dp, _dirs, _files in sorted(os.walk(src), key=lambda x: -len(x[0])):
                if dp != src:
                    try:
                        if not os.listdir(dp):
                            os.rmdir(dp)
                    except OSError:
                        pass
            if res["moved"]:
                log.info("Begleitdateien: %d zu ihren Aufnahmen gelegt", res["moved"])
            return res
        except Exception as e:  # noqa: BLE001
            res["errors"].append(str(e))
            return res
        finally:
            self.last = res
            self.running = False

    @staticmethod
    def _media_index(dst):
        """Alle Aufnahmen im Zielordner: ursprünglicher Name (klein) → [(Ordner, Name ohne Endung, Änderungszeit)].
        Der ursprüngliche Name ist der Teil nach dem letzten „-<Datum>-<Album>-“-Vorsatz – wir merken uns jedes
        mögliche Ende nach einem Bindestrich, so passt es auch bei Bindestrichen im Albumnamen."""
        idx = {}
        for dp, dirs, files in os.walk(dst):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for f in files:
                stem, ext = os.path.splitext(f)
                if ext[1:].lower() not in MEDIA_EXT:
                    continue
                try:
                    mt = os.stat(os.path.join(dp, f)).st_mtime
                except OSError:
                    mt = 0
                entry = (dp, stem, mt)
                idx.setdefault(stem.lower(), []).append(entry)          # nicht umbenannt
                for m in re.finditer("-", stem):
                    idx.setdefault(stem[m.end():].lower(), []).append(entry)
        return idx

    @staticmethod
    def _match(media, src, p, stem, st):
        cands = media.get(stem.lower()) or []
        # DJI & Co.: Begleitdatei „DJI_0042.LRF“ gehört zu „DJI_0042.MP4“; Sony: „C0001M01.XML“ zu „C0001.MP4“
        if not cands:
            m = re.match(r"(.+?)M\d\d$", stem, re.IGNORECASE)
            if m:
                cands = media.get(m.group(1).lower()) or []
        cands = list({(d, s): (d, s, t) for d, s, t in cands}.values())
        if not cands:
            return None
        if len(cands) == 1:
            return cands[0][:2]
        # mehrere gleiche Namen (z. B. DJI_0001 aus zwei Urlauben): Album des Import-Unterordners bevorzugen
        rel = os.path.relpath(os.path.dirname(p), src).replace("\\", "/")
        parts = [x.lower() for x in rel.split("/") if x and x != "."]
        for name in reversed(parts):
            hit = [c for c in cands if os.path.basename(c[0]).lower().startswith(name)]
            if len(hit) == 1:
                return hit[0][:2]
            if hit:
                cands = hit
                break
        # sonst: die Aufnahme mit der nächstliegenden Zeit (Kamera schreibt beide fast gleichzeitig)
        cands.sort(key=lambda c: abs(c[2] - st.st_mtime))
        if abs(cands[0][2] - st.st_mtime) < 120 and (len(cands) == 1 or abs(cands[1][2] - st.st_mtime) > 600):
            return cands[0][:2]
        return "ambiguous"
