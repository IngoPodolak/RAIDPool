"""Integritätsprüfung: Prüfsummen aller Kopien, schleichende Beschädigung erkennen, aus guter Kopie reparieren."""
import datetime as dt
import hashlib
import logging
import os
import sqlite3
import threading
import time

from . import config

log = logging.getLogger("nas")

DB_FILE = config.DATA_DIR + "/integrity.db"
CHUNK = 1 << 20

DEFAULTS = {
    "enabled": True,
    "time": "03:00",          # Start jede Nacht
    "max_hours": 3,           # höchstens so lange pro Nacht, am nächsten Tag geht es weiter
    "interval_days": 30,      # jede Datei spätestens nach so vielen Tagen erneut prüfen
    "max_mb_s": 0,            # Lesegeschwindigkeit begrenzen (0 = unbegrenzt)
    "auto_repair": True,      # beschädigte Kopie automatisch aus einer guten ersetzen
    "raid_check": True,       # RAID-Verbünde am 1. des Monats prüfen
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS sums (
  pool TEXT NOT NULL, path TEXT NOT NULL, disk TEXT NOT NULL,
  size INTEGER, mtime INTEGER, hash TEXT, checked INTEGER,
  PRIMARY KEY (pool, path, disk)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS problems (
  id INTEGER PRIMARY KEY AUTOINCREMENT, t INTEGER, pool TEXT, path TEXT, disk TEXT,
  kind TEXT, detail TEXT, resolved INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, started INTEGER, finished INTEGER, files INTEGER, bytes INTEGER,
  repaired INTEGER, damaged INTEGER, conflicts INTEGER, result TEXT);
"""

KIND_TEXT = {"repaired": "repariert", "bitrot": "beschädigt", "conflict": "Kopien unterschiedlich",
             "unreadable": "nicht lesbar"}


def file_hash(path, limit_bps=0, stop=None, progress=None):
    h = hashlib.blake2b(digest_size=20)
    with open(path, "rb") as fh:
        while True:
            if stop is not None and stop.is_set():
                raise InterruptedError
            t0 = time.monotonic()
            buf = fh.read(CHUNK)
            if not buf:
                break
            h.update(buf)
            if progress:
                progress(len(buf))
            if limit_bps:
                wait = len(buf) / limit_bps - (time.monotonic() - t0)
                if wait > 0:
                    time.sleep(wait)
    return h.hexdigest()


class Scrubber:
    def __init__(self, app):
        self.app = app
        self.settings = app.settings
        self.lock = threading.Lock()
        os.makedirs(os.path.dirname(DB_FILE), exist_ok=True)
        self.db = sqlite3.connect(DB_FILE, timeout=60, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        self.db.commit()
        self.cancel = threading.Event()
        self.job = None
        self.thread = None

    # ------------------------------------------------------------ Einstellungen
    def cfg(self):
        c = dict(DEFAULTS)
        c.update(self.settings.data.get("integrity") or {})
        return c

    def set_cfg(self, values):
        with self.settings.lock:
            cur = self.settings.data.setdefault("integrity", {})
            for k, v in values.items():
                if k in DEFAULTS:
                    cur[k] = type(DEFAULTS[k])(v) if not isinstance(DEFAULTS[k], bool) else bool(v)
            self.settings.save()
        return self.cfg()

    # ------------------------------------------------------------ Ablauf
    def running(self):
        return bool(self.thread and self.thread.is_alive())

    def start(self, reason="manuell", max_seconds=None, pool_id=None, full=False):
        if self.running():
            raise ValueError("Die Integritätsprüfung läuft bereits")
        self.cancel.clear()
        self.job = {"running": True, "reason": reason, "started": int(time.time()), "files": 0, "bytes": 0,
                    "repaired": 0, "damaged": 0, "conflicts": 0, "current": None, "pool": None,
                    "deadline": time.time() + max_seconds if max_seconds else None, "full": full}
        self.thread = threading.Thread(target=self._run, args=(pool_id,), daemon=True, name="integrity")
        self.thread.start()
        return {"ok": True}

    def stop(self):
        self.cancel.set()
        return {"ok": True}

    def _run(self, pool_id):
        from .dupes import lower_priority  # noqa: PLC0415
        lower_priority()
        j = self.job
        result = "fertig"
        try:
            pools = [self.settings.pool(pool_id)] if pool_id else list(self.settings.data["pools"])
            for pool in filter(None, pools):
                if not self.app.pools.is_mounted(pool):
                    continue
                j["pool"] = pool["name"]
                if self._pool(pool) == "zeit":
                    result = "pausiert"
                    break
                if self.cancel.is_set():
                    result = "abgebrochen"
                    break
        except InterruptedError:
            result = "abgebrochen"
        except Exception as err:  # noqa: BLE001
            log.exception("Integritätsprüfung")
            result = "fehler"
            j["error"] = str(err)
        finally:
            j.update(running=False, finished=int(time.time()), result=result, current=None)
            with self.lock:
                self.db.execute("INSERT INTO runs (started, finished, files, bytes, repaired, damaged, conflicts, result) "
                                "VALUES (?,?,?,?,?,?,?,?)", (j["started"], j["finished"], j["files"], j["bytes"],
                                                             j["repaired"], j["damaged"], j["conflicts"], result))
                self.db.execute("DELETE FROM runs WHERE id NOT IN (SELECT id FROM runs ORDER BY id DESC LIMIT 60)")
                self.db.commit()
            log.info("Integritätsprüfung %s: %d Dateien, %d repariert, %d beschädigt, %d unklar",
                     result, j["files"], j["repaired"], j["damaged"], j["conflicts"])
            if j["damaged"] or j["conflicts"] or j["repaired"]:
                self._notify_result(j)

    def _notify_result(self, j):
        parts = []
        if j["repaired"]:
            parts.append(f"{j['repaired']} beschädigte Kopien wurden aus einer guten Kopie repariert.")
        if j["damaged"]:
            parts.append(f"{j['damaged']} Dateien sind beschädigt und ohne gute Kopie – bitte aus einer Sicherung "
                         "wiederherstellen.")
        if j["conflicts"]:
            parts.append(f"Bei {j['conflicts']} Dateien unterscheiden sich die Kopien – bitte in RAIDPool auswählen, "
                         "welche richtig ist.")
        try:
            self.app.health.notify("Integritätsprüfung", " ".join(parts), "integrity",
                                   level="warning" if j["damaged"] or j["conflicts"] else "info")
        except Exception:  # noqa: BLE001
            log.exception("Meldung Integritätsprüfung")

    def _pool(self, pool):
        cfg = self.cfg()
        j = self.job
        pid = pool["id"]
        branches = {u: b for u, b, ok in self.app.pools.branches(pool) if ok}
        writable = {u for u in branches if self.app.pools.disks.is_writable(u)}
        limit = cfg["max_mb_s"] * 1e6
        due = int(time.time()) - cfg["interval_days"] * 86400
        idx = sqlite3.connect(config.INDEX_DB, timeout=60)
        last = ""
        try:
            while True:
                rows = idx.execute("SELECT path, disks FROM files WHERE pool=? AND path>? ORDER BY path LIMIT 400",
                                   (pid, last)).fetchall()
                if not rows:
                    return "ok"
                last = rows[-1][0]
                with self.lock:
                    known = {}
                    q = "SELECT path, disk, size, mtime, hash, checked FROM sums WHERE pool=? AND path IN (%s)" % \
                        ",".join("?" * len(rows))
                    for r in self.db.execute(q, [pid] + [r[0] for r in rows]):
                        known.setdefault(r[0], {})[r[1]] = r[2:]
                for rel, disks in rows:
                    if self.cancel.is_set():
                        raise InterruptedError
                    if j["deadline"] and time.time() > j["deadline"]:
                        return "zeit"
                    self._yield()
                    uuids = [d for d in (disks or "").split(",") if d in branches]
                    recs = known.get(rel, {})
                    if not j["full"] and uuids and all(u in recs and (recs[u][3] or 0) > due for u in uuids):
                        continue
                    j["current"] = rel
                    self._check_file(pool, rel, uuids, branches, writable, recs, cfg, limit)
                    j["files"] += 1
        finally:
            idx.close()

    def _yield(self):
        live = getattr(self.app, "live", None)
        while live and live.copy_active() and not self.cancel.is_set():
            self.job["paused"] = "wartet – großer Kopiervorgang läuft"
            time.sleep(5)
        self.job.pop("paused", None)

    def _hash(self, path, limit):
        def prog(n):
            self.job["bytes"] += n
        return file_hash(path, limit, self.cancel, prog)

    def _check_file(self, pool, rel, uuids, branches, writable, recs, cfg, limit):
        """Alle Kopien einer Datei lesen, mit der letzten Prüfsumme und untereinander vergleichen."""
        pid = pool["id"]
        now = int(time.time())
        copies = []
        for u in uuids:
            p = os.path.join(branches[u], rel)
            try:
                st = os.stat(p)
            except OSError:
                continue
            rec = recs.get(u)
            expected = rec[2] if rec and rec[0] == st.st_size and rec[1] == st.st_mtime_ns else None
            try:
                h = self._hash(p, limit)
            except InterruptedError:
                raise
            except OSError as err:
                self._problem(pid, rel, u, "unreadable", str(err))
                self.job["damaged"] += 1
                copies.append({"u": u, "p": p, "st": st, "h": None, "exp": expected, "bad": True})
                continue
            copies.append({"u": u, "p": p, "st": st, "h": h, "exp": expected, "bad": bool(expected and h != expected)})
        if not copies:
            return
        # Kopien mit gleicher Größe und Änderungszeit müssen gleich sein. Unterschiedliche Stände regelt die
        # Duplizierung (neueste gewinnt), das ist keine Beschädigung.
        ref = max(copies, key=lambda c: c["st"].st_mtime_ns)
        same = [c for c in copies if c["st"].st_size == ref["st"].st_size
                and abs(c["st"].st_mtime_ns - ref["st"].st_mtime_ns) <= 2_000_000_000]
        good_hashes = {c["h"] for c in same if c["h"] and not c["bad"]}
        if len(good_hashes) > 1:
            # Kopien unterscheiden sich, keine hat eine bekannte gute Prüfsumme verletzt
            votes = {}
            for c in same:
                if c["h"] and not c["bad"]:
                    votes[c["h"]] = votes.get(c["h"], 0) + 1
            baseline = {c["exp"] for c in same if c["exp"]}
            winner = None
            if len(baseline) == 1 and next(iter(baseline)) in votes:
                winner = next(iter(baseline))
            else:
                top = sorted(votes.items(), key=lambda x: -x[1])
                if len(top) > 1 and top[0][1] > top[1][1]:
                    winner = top[0][0]
            if winner is None:
                self._problem(pid, rel, None, "conflict", "Inhalt der Kopien verschieden, keine eindeutig richtig")
                self.job["conflicts"] += 1
                try:
                    self.app.index.upsert_file(pid, rel, ref["st"].st_size, int(ref["st"].st_mtime),
                                               [c["u"] for c in copies], consistent=False)
                except Exception:  # noqa: BLE001
                    pass
                for c in same:
                    if c["h"]:
                        self._save(pid, rel, c, now, keep_old=True)
                return
            for c in same:
                if c["h"] and c["h"] != winner:
                    c["bad"] = True
            good_hashes = {winner}
        good = next((c for c in same if c["h"] in good_hashes and not c["bad"]), None)
        for c in copies:
            if not c["bad"]:
                self._save(pid, rel, c, now)
                continue
            if good and c in same and cfg["auto_repair"] and c["u"] in writable and not self.app.options.get("read_only"):
                if self._repair(pid, rel, good, c, limit):
                    continue
            if good and c in same:
                self._problem(pid, rel, c["u"], "bitrot", "Kopie beschädigt – gute Kopie vorhanden"
                              + ("" if cfg["auto_repair"] else " (automatische Reparatur aus)"))
            else:
                self._problem(pid, rel, c["u"], "bitrot", "Inhalt hat sich ohne Änderung der Datei verändert – "
                              "keine gute Kopie vorhanden")
            self.job["damaged"] += 1

    def _repair(self, pid, rel, good, bad, limit):
        try:
            self.app.rep._copy(good["p"], bad["p"])  # noqa: SLF001
            st = os.stat(bad["p"])
            h = self._hash(bad["p"], limit)
        except InterruptedError:
            raise
        except Exception as err:  # noqa: BLE001
            self._problem(pid, rel, bad["u"], "bitrot", f"Reparatur fehlgeschlagen: {err}")
            self.job["damaged"] += 1
            return True
        if h != good["h"]:
            self._problem(pid, rel, bad["u"], "bitrot", "Nach der Reparatur weiterhin fehlerhaft – Platte prüfen")
            self.job["damaged"] += 1
            return True
        self._save(pid, rel, {"u": bad["u"], "st": st, "h": h}, int(time.time()))
        self._problem(pid, rel, bad["u"], "repaired", "aus einer guten Kopie ersetzt", resolved=1)
        self.job["repaired"] += 1
        try:
            self.app.rep.log_act("aktualisiert", f"Integritätsprüfung: beschädigte Kopie repariert: {rel}", pid)
        except Exception:  # noqa: BLE001
            pass
        return True

    def _save(self, pid, rel, c, now, keep_old=False):
        with self.lock:
            if keep_old:      # Konflikt: bekannte Prüfsumme nicht überschreiben, nur Zeitpunkt merken
                self.db.execute("UPDATE sums SET checked=? WHERE pool=? AND path=? AND disk=?", (now, pid, rel, c["u"]))
                verb = "INSERT OR IGNORE"
            else:
                verb = "INSERT OR REPLACE"
            self.db.execute(verb + " INTO sums (pool, path, disk, size, mtime, hash, checked) VALUES (?,?,?,?,?,?,?)",
                            (pid, rel, c["u"], c["st"].st_size, c["st"].st_mtime_ns, c["h"], now))
            self.db.commit()

    def _problem(self, pid, rel, disk, kind, detail, resolved=0):
        log.warning("Integrität %s: %s (%s) – %s", kind, rel, disk, detail)
        with self.lock:
            if not resolved:
                row = self.db.execute("SELECT id FROM problems WHERE pool=? AND path=? AND IFNULL(disk,'')=? AND kind=? "
                                      "AND resolved=0", (pid, rel, disk or "", kind)).fetchone()
                if row:
                    self.db.execute("UPDATE problems SET t=?, detail=? WHERE id=?", (int(time.time()), detail, row[0]))
                    self.db.commit()
                    return
            self.db.execute("INSERT INTO problems (t, pool, path, disk, kind, detail, resolved) VALUES (?,?,?,?,?,?,?)",
                            (int(time.time()), pid, rel, disk, kind, detail, resolved))
            self.db.execute("DELETE FROM problems WHERE resolved=1 AND id NOT IN "
                            "(SELECT id FROM problems WHERE resolved=1 ORDER BY id DESC LIMIT 500)")
            self.db.commit()

    def dismiss(self, pid=None):
        with self.lock:
            if pid:
                self.db.execute("UPDATE problems SET resolved=1 WHERE id=?", (int(pid),))
            else:
                self.db.execute("UPDATE problems SET resolved=1 WHERE resolved=0")
            self.db.commit()
        return {"ok": True}

    # ------------------------------------------------------------ Prüfsummen von Kopiervorgängen
    def known_hash(self, pid, rel, disk, st):
        """Zuletzt geprüfte Prüfsumme dieser Kopie, falls Größe und Änderungszeit noch passen – sonst None."""
        with self.lock:
            row = self.db.execute("SELECT size, mtime, hash FROM sums WHERE pool=? AND path=? AND disk=?",
                                  (pid, rel, disk)).fetchone()
        if row and row[2] and row[0] == st.st_size and row[1] == st.st_mtime_ns:
            return row[2]
        return None

    def record_copy(self, pid, rel, entries, digest):
        """Beim Kopieren gebildete (und gegengelesene) Prüfsumme speichern – die Kopie gilt damit als geprüft.
        entries: [(platte, stat der Kopie auf dieser Platte)]"""
        now = int(time.time())
        with self.lock:
            for d, st in entries:
                if not d or st is None:
                    continue
                self.db.execute("INSERT OR REPLACE INTO sums (pool, path, disk, size, mtime, hash, checked) "
                                "VALUES (?,?,?,?,?,?,?)", (pid, rel, d, st.st_size, st.st_mtime_ns, digest, now))
            self.db.commit()

    def report_corrupt_source(self, pid, rel, disk):
        self._problem(pid, rel, disk, "bitrot", "Beim Duplizieren erkannt: Inhalt weicht von der letzten Prüfung ab – "
                      "Kopie wurde nicht weiterverbreitet")

    def forget_file(self, pid, rel):
        """Nach Konfliktlösung oder Wiederherstellung: alte Prüfsummen vergessen, nächste Prüfung neu beginnen."""
        with self.lock:
            self.db.execute("DELETE FROM sums WHERE pool=? AND path=?", (pid, rel))
            self.db.execute("UPDATE problems SET resolved=1 WHERE pool=? AND path=? AND resolved=0", (pid, rel))
            self.db.commit()

    # ------------------------------------------------------------ Planer
    def loop(self, stop):
        last_day = None
        while not stop.wait(30):
            cfg = self.cfg()
            if not cfg["enabled"]:
                continue
            now = dt.datetime.now()
            day = now.strftime("%Y-%m-%d")
            if now.strftime("%H:%M") != cfg["time"] or last_day == day:
                continue
            last_day = day
            if cfg["raid_check"] and now.day == 1:
                self._raid_check()
            if not self.running():
                try:
                    self.start("geplant", max_seconds=max(0.25, float(cfg["max_hours"])) * 3600)
                except ValueError:
                    pass

    def _raid_check(self):
        raid = getattr(self.app, "raid", None)
        if not raid:
            return
        try:
            for a in raid.arrays():
                if a.get("sync_action", "idle") in ("idle", None):
                    raid.check(a["name"])
                    log.info("RAID-Prüfung gestartet: %s", a["name"])
        except Exception:  # noqa: BLE001
            log.exception("RAID-Prüfung")

    # ------------------------------------------------------------ Anzeige
    def status(self):
        cfg = self.cfg()
        due = int(time.time()) - cfg["interval_days"] * 86400
        with self.lock:
            checked = self.db.execute("SELECT COUNT(DISTINCT pool || '/' || path) FROM sums WHERE checked>?", (due,)).fetchone()[0]
            probs = [dict(zip(("id", "t", "pool", "path", "disk", "kind", "detail"), r)) for r in self.db.execute(
                "SELECT id, t, pool, path, disk, kind, detail FROM problems WHERE resolved=0 ORDER BY t DESC LIMIT 200")]
            recent = [dict(zip(("id", "t", "pool", "path", "disk", "kind", "detail"), r)) for r in self.db.execute(
                "SELECT id, t, pool, path, disk, kind, detail FROM problems WHERE resolved=1 ORDER BY id DESC LIMIT 30")]
            runs = [dict(zip(("started", "finished", "files", "bytes", "repaired", "damaged", "conflicts", "result"), r))
                    for r in self.db.execute("SELECT started, finished, files, bytes, repaired, damaged, conflicts, result "
                                             "FROM runs ORDER BY id DESC LIMIT 10")]
        total = 0
        try:
            total = sum(r[0] for r in self.app.index.db.execute(
                "SELECT COUNT(*) FROM files WHERE pool IN (%s)" % ",".join("?" * len(self.settings.data["pools"])),
                [p["id"] for p in self.settings.data["pools"]]).fetchall()) if self.settings.data["pools"] else 0
        except Exception:  # noqa: BLE001
            pass
        names = {p["id"]: p["name"] for p in self.settings.data["pools"]}
        label = getattr(self.app.rep, "_disk_label", lambda u: u)
        for p in probs + recent:
            p["pool_name"] = names.get(p["pool"], p["pool"])
            p["disk_name"] = label(p["disk"]) if p["disk"] else None
            p["kind_text"] = KIND_TEXT.get(p["kind"], p["kind"])
        job = dict(self.job) if self.job else None
        if job:
            job.pop("deadline", None)
        return {"config": cfg, "job": job, "checked": checked, "total": total, "problems": probs, "recent": recent,
                "runs": runs, "read_only": bool(self.app.options.get("read_only"))}
