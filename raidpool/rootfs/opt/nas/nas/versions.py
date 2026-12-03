"""Dateiversionen: geänderte Dateien regelmäßig aufheben – wiederherstellbar in RAIDPool und unter Windows
über „Vorherige Versionen“ (Samba shadow_copy2)."""
import datetime as dt
import logging
import os
import shutil
import sqlite3
import threading
import time

from . import config

log = logging.getLogger("nas")

SNAPDIR = ".raidpool-versions"
FMT = "@GMT-%Y.%m.%d-%H.%M.%S"
DB_FILE = config.DATA_DIR + "/versions.db"
SKIP_DIRS = {SNAPDIR, ".nas-recycle", ".nas-trash", ".raidpool", "$RECYCLE.BIN", "System Volume Information",
             ".covefs", ".nas"}
SKIP_FILES = ("~$", ".~lock")
SKIP_EXT = (".tmp", ".temp", ".part", ".crdownload")

DEFAULTS = {
    "interval_minutes": 60,
    "keep_days": 30,
    "max_file_mb": 500,
    "max_percent": 10,        # höchstens so viel Prozent des Pools für Versionen
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS state (pool TEXT, rel TEXT, size INTEGER, mtime INTEGER, PRIMARY KEY (pool, rel)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS vfiles (pool TEXT, rel TEXT, snap TEXT, size INTEGER, mtime INTEGER,
  PRIMARY KEY (pool, rel, snap)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS vfiles_snap ON vfiles(pool, snap);
CREATE TABLE IF NOT EXISTS snaps (pool TEXT, snap TEXT, t INTEGER, files INTEGER, bytes INTEGER,
  PRIMARY KEY (pool, snap)) WITHOUT ROWID;
"""


def reserve_new(size):
    """So viel muss im Pool frei bleiben, bevor neue Versionen angelegt werden: 1 %, mindestens 20 GB, höchstens 200 GB.
    Wird es knapper als 50 GB, werden die ältesten Versionen entfernt."""
    return min(max(size * 0.01, 20e9), 200e9)


def snap_time(name):
    return int(dt.datetime.strptime(name, FMT).replace(tzinfo=dt.timezone.utc).timestamp())


class Versions:
    def __init__(self, app):
        self.app = app
        self.settings = app.settings
        self.lock = threading.RLock()
        os.makedirs(os.path.dirname(DB_FILE), exist_ok=True)
        self.db = sqlite3.connect(DB_FILE, timeout=60, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        self.db.commit()
        self.busy = None
        self.last_run = None
        self.last_error = None
        self._repair()

    def _repair(self):
        """Stände, deren Lauf abgebrochen wurde (z. B. Neustart), nachtragen – sonst zählen sie nicht zur Platzgrenze
        und werden nie aufgeräumt. Grundlage sind die Einträge der einzelnen Dateien."""
        try:
            with self.lock:
                known = {(r[0], r[1]) for r in self.db.execute("SELECT pool, snap FROM snaps")}
                for pid, snap, n, b in self.db.execute(
                        "SELECT pool, snap, COUNT(*), IFNULL(SUM(size),0) FROM vfiles GROUP BY pool, snap").fetchall():
                    if (pid, snap) not in known:
                        self.db.execute("INSERT OR REPLACE INTO snaps VALUES (?,?,?,?,?)", (pid, snap, snap_time(snap), n, b))
                        log.info("Dateiversionen: unvollständigen Stand %s nachgetragen (%d Dateien)", snap, n)
                self.db.commit()
        except Exception as err:  # noqa: BLE001
            log.warning("Dateiversionen: Reparatur nicht möglich: %s", err)

    def cfg(self):
        c = dict(DEFAULTS)
        c.update(self.settings.data.get("versions") or {})
        return c

    def set_cfg(self, values):
        with self.settings.lock:
            cur = self.settings.data.setdefault("versions", {})
            for k, v in values.items():
                if k in DEFAULTS:
                    cur[k] = max(1, int(v))
            self.settings.save()
        return self.cfg()

    # ------------------------------------------------------------ Welche Ordner?
    def folders(self):
        """(pool, pfad) aller Freigaben mit eingeschalteten Versionen, ohne Überschneidungen."""
        out = []
        for s in self.settings.data.get("smb_shares", []):
            if s.get("versions") and s.get("enabled", True) and self.settings.pool(s["pool"]):
                out.append((s["pool"], s.get("path") or ""))
        out.sort(key=lambda x: (x[0], len(x[1])))
        res = []
        for pid, path in out:
            if any(p == pid and (q == "" or path == q or path.startswith(q + "/")) for p, q in res):
                continue
            res.append((pid, path))
        return res

    def enabled_for(self, pid, path):
        return any(p == pid and (q == "" or path == q or path.startswith(q + "/")) for p, q in self.folders())

    def root(self, pid):
        return self.app.pools.mountpoint({"id": pid})

    def snapdir(self, pid):
        """Versionen direkt auf die Platten schreiben (am SSD-Cache vorbei) – im Pool sind sie trotzdem sichtbar."""
        pool = self.settings.pool(pid)
        try:
            base = self.app.pools.base_mountpoint(pool) if pool else self.root(pid)
        except Exception:  # noqa: BLE001
            base = self.root(pid)
        return os.path.join(base, SNAPDIR)

    # ------------------------------------------------------------ Aufnehmen
    def loop(self, stop):
        while not stop.wait(60):
            try:
                cfg = self.cfg()
                if not self.folders() or self.app.options.get("read_only"):
                    continue
                if self.last_run and time.time() - self.last_run < cfg["interval_minutes"] * 60:
                    continue
                if self.app.live.copy_active():
                    continue
                self.run_once()
            except Exception as err:  # noqa: BLE001
                self.last_error = str(err)
                log.exception("Dateiversionen")

    def run_once(self):
        if self.busy:
            return
        cfg = self.cfg()
        self.busy = {"started": int(time.time()), "files": 0}
        self.last_error = None
        try:
            by_pool = {}
            for pid, path in self.folders():
                by_pool.setdefault(pid, []).append(path)
            for pid, paths in by_pool.items():
                pool = self.settings.pool(pid)
                if not pool or not self.app.pools.is_mounted(pool):
                    continue
                self._forget_missing(pid)
                self._snapshot(pid, paths, cfg)
                self._prune(pid, cfg)
        finally:
            self.last_run = time.time()
            self.busy = None

    def _space(self, pid, root, cfg):
        """(noch erlaubte Bytes für Versionen, freier Platz, Mindestreserve)."""
        st = os.statvfs(root)
        size = st.f_blocks * st.f_frsize
        free = st.f_bavail * st.f_frsize
        with self.lock:
            used = self.db.execute("SELECT IFNULL(SUM(bytes),0) FROM snaps WHERE pool=?", (pid,)).fetchone()[0]
        reserve = reserve_new(size)           # Versionen füllen den Pool nie
        return size * cfg["max_percent"] / 100 - used, free, reserve

    def _snapshot(self, pid, paths, cfg):
        root = self.root(pid)
        name = dt.datetime.now(dt.timezone.utc).strftime(FMT)
        target = os.path.join(self.snapdir(pid), name)
        maxb = cfg["max_file_mb"] * 1e6
        # Beim ersten Kennenlernen nur Dateien aufheben, die kürzlich geändert wurden – nicht den ganzen Bestand
        fresh = time.time() - cfg["keep_days"] * 86400
        with self.lock:
            known = {r[0]: (r[1], r[2]) for r in self.db.execute("SELECT rel, size, mtime FROM state WHERE pool=?", (pid,))}
            # den Stand sofort eintragen, damit er auch nach einem Abbruch mitzählt und aufgeräumt wird
            self.db.execute("INSERT OR IGNORE INTO snaps VALUES (?,?,?,0,0)", (pid, name, snap_time(name)))
            self.db.commit()
        allowed, free, reserve = self._space(pid, root, cfg)
        full_stop = None
        seen = set()
        n, total = 0, 0
        for base in paths:
            start = os.path.join(root, base)
            for dirpath, dirs, files in os.walk(start):
                dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
                for fn in files:
                    if fn.startswith(SKIP_FILES) or fn.lower().endswith(SKIP_EXT) or fn.startswith("."):
                        continue
                    full = os.path.join(dirpath, fn)
                    rel = os.path.relpath(full, root)
                    try:
                        st = os.stat(full)
                    except OSError:
                        continue
                    seen.add(rel)
                    sig = (st.st_size, st.st_mtime_ns)
                    if known.get(rel) == sig:
                        continue
                    if st.st_size > maxb or (rel not in known and st.st_mtime < fresh) or full_stop:
                        with self.lock:
                            self.db.execute("INSERT OR REPLACE INTO state VALUES (?,?,?,?)", (pid, rel, *sig))
                        continue
                    guard_ok = True
                    try:
                        guard_ok = self.app.pools.space_ok(self.settings.pool(pid), total + st.st_size)
                    except Exception:  # noqa: BLE001
                        pass
                    if total + st.st_size > allowed or free - total - st.st_size < reserve or not guard_ok:
                        full_stop = ("Platzgrenze für Versionen erreicht" if total + st.st_size > allowed
                                     else "Zu wenig freier Platz im Pool – Versionen pausieren")
                        log.warning("Dateiversionen: %s", full_stop)
                        with self.lock:
                            self.db.execute("INSERT OR REPLACE INTO state VALUES (?,?,?,?)", (pid, rel, *sig))
                        continue
                    # gerade erst geändert (wird evtl. noch geschrieben)? Beim nächsten Durchlauf
                    if time.time() - st.st_mtime < 30:
                        continue
                    dst = os.path.join(target, rel)
                    try:
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        tmp = dst + ".rp-tmp"
                        shutil.copy2(full, tmp)
                        os.replace(tmp, dst)
                    except OSError as err:
                        log.info("Version von %s nicht angelegt: %s", rel, err)
                        continue
                    n += 1
                    total += st.st_size
                    self.busy["files"] = n
                    with self.lock:
                        self.db.execute("INSERT OR REPLACE INTO state VALUES (?,?,?,?)", (pid, rel, *sig))
                        self.db.execute("INSERT OR REPLACE INTO vfiles VALUES (?,?,?,?,?)",
                                        (pid, rel, name, st.st_size, st.st_mtime_ns))
                        self.db.execute("UPDATE snaps SET files=?, bytes=? WHERE pool=? AND snap=?", (n, total, pid, name))
                        if n % 200 == 0:
                            self.db.commit()
        with self.lock:
            gone = [r for r in known if r not in seen and any(r == b or r.startswith(b + "/") or b == "" for b in paths)]
            for r in gone:
                self.db.execute("DELETE FROM state WHERE pool=? AND rel=?", (pid, r))
            if n:
                self.db.execute("INSERT OR REPLACE INTO snaps VALUES (?,?,?,?,?)", (pid, name, snap_time(name), n, total))
            else:
                self.db.execute("DELETE FROM snaps WHERE pool=? AND snap=?", (pid, name))
            self.db.commit()
        if full_stop:
            self.last_error = full_stop
        if n:
            log.info("Dateiversionen: %d Dateien (%s MB) aufgehoben", n, round(total / 1e6, 1))

    def _capture(self, pid, rel):
        full = os.path.join(self.root(pid), rel)
        st = os.stat(full)
        name = dt.datetime.now(dt.timezone.utc).strftime(FMT)
        with self.lock:
            if self.db.execute("SELECT 1 FROM vfiles WHERE pool=? AND rel=? AND size=? AND mtime=?",
                               (pid, rel, st.st_size, st.st_mtime_ns)).fetchone():
                return
        dst = os.path.join(self.snapdir(pid), name, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(full, dst)
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO vfiles VALUES (?,?,?,?,?)", (pid, rel, name, st.st_size, st.st_mtime_ns))
            self.db.execute("INSERT INTO snaps VALUES (?,?,?,1,?) ON CONFLICT(pool, snap) DO UPDATE SET "
                            "files=files+1, bytes=bytes+excluded.bytes", (pid, name, snap_time(name), st.st_size))
            self.db.commit()

    def _drop_file(self, pid, snap, rel):
        p = os.path.join(self.snapdir(pid), snap, rel)
        try:
            os.remove(p)
        except FileNotFoundError:
            pass
        self.db.execute("DELETE FROM vfiles WHERE pool=? AND rel=? AND snap=?", (pid, rel, snap))

    def _remove_snap(self, pid, snap):
        shutil.rmtree(os.path.join(self.snapdir(pid), snap), ignore_errors=True)
        self.db.execute("DELETE FROM vfiles WHERE pool=? AND snap=?", (pid, snap))
        self.db.execute("DELETE FROM snaps WHERE pool=? AND snap=?", (pid, snap))

    def _forget_missing(self, pid):
        """Stände, deren Ordner nicht mehr da ist (von Hand gelöscht), aus der Liste nehmen."""
        base = self.snapdir(pid)
        if not os.path.isdir(os.path.dirname(base)):
            return
        with self.lock:
            for (snap,) in self.db.execute("SELECT DISTINCT snap FROM vfiles WHERE pool=?", (pid,)).fetchall():
                if not os.path.isdir(os.path.join(base, snap)):
                    self.db.execute("DELETE FROM vfiles WHERE pool=? AND snap=?", (pid, snap))
                    self.db.execute("DELETE FROM snaps WHERE pool=? AND snap=?", (pid, snap))
            for (snap,) in self.db.execute("SELECT snap FROM snaps WHERE pool=?", (pid,)).fetchall():
                if not os.path.isdir(os.path.join(base, snap)):
                    self.db.execute("DELETE FROM snaps WHERE pool=? AND snap=?", (pid, snap))
            self.db.commit()

    def _prune(self, pid, cfg):
        """Alte Stände entfernen. Die jeweils letzte Version einer unveränderten Datei wird in den nächst
        neueren Stand übernommen, damit vor der nächsten Änderung immer eine Version da ist."""
        cutoff = time.time() - cfg["keep_days"] * 86400
        root = self.root(pid)
        with self.lock:
            snaps = [r[0] for r in self.db.execute("SELECT snap FROM snaps WHERE pool=? ORDER BY snap", (pid,))]
            for i, snap in enumerate(snaps[:-1]):
                if snap_time(snap) >= cutoff:
                    break
                newer = snaps[i + 1]
                for rel, size, mtime in self.db.execute("SELECT rel, size, mtime FROM vfiles WHERE pool=? AND snap=?",
                                                        (pid, snap)).fetchall():
                    later = self.db.execute("SELECT 1 FROM vfiles WHERE pool=? AND rel=? AND snap>? LIMIT 1",
                                            (pid, rel, snap)).fetchone()
                    try:
                        st = os.stat(os.path.join(root, rel))
                        unchanged = (st.st_size, st.st_mtime_ns) == (size, mtime)
                    except OSError:
                        unchanged = False
                    if not later and unchanged:
                        src = os.path.join(self.snapdir(pid), snap, rel)
                        dst = os.path.join(self.snapdir(pid), newer, rel)
                        try:
                            os.makedirs(os.path.dirname(dst), exist_ok=True)
                            try:
                                os.rename(src, dst)
                            except OSError:
                                shutil.copy2(src, dst)
                            self.db.execute("INSERT OR REPLACE INTO vfiles VALUES (?,?,?,?,?)", (pid, rel, newer, size, mtime))
                            self.db.execute("UPDATE snaps SET files=files+1, bytes=bytes+? WHERE pool=? AND snap=?",
                                            (size, pid, newer))
                        except OSError:
                            pass
                self._remove_snap(pid, snap)
            # Platzgrenze
            try:
                st = os.statvfs(root)
                limit = st.f_blocks * st.f_frsize * cfg["max_percent"] / 100
            except OSError:
                limit = None
            if limit:
                total = self.db.execute("SELECT IFNULL(SUM(bytes),0) FROM snaps WHERE pool=?", (pid,)).fetchone()[0]
                rows = self.db.execute("SELECT snap, bytes FROM snaps WHERE pool=? ORDER BY snap", (pid,)).fetchall()
                for snap, b in rows[:-1]:
                    if total <= limit:
                        break
                    self._remove_snap(pid, snap)
                    total -= b or 0
            # Pool fast voll: älteste Stände opfern, bis wieder genug frei ist
            try:
                st = os.statvfs(root)
                free, reserve = st.f_bavail * st.f_frsize, min(reserve_new(st.f_blocks * st.f_frsize), 50e9)
                rows = self.db.execute("SELECT snap, bytes FROM snaps WHERE pool=? ORDER BY snap", (pid,)).fetchall()
                for snap, b in rows:
                    if free >= reserve:
                        break
                    self._remove_snap(pid, snap)
                    free += b or 0
                    log.warning("Dateiversionen: Stand %s entfernt – Pool war fast voll", snap)
            except OSError:
                pass
            self.db.commit()

    # ------------------------------------------------------------ Ansehen und wiederherstellen
    def _clean(self, rel):
        rel = (rel or "").strip("/")
        if ".." in rel.split("/") or rel.startswith(SNAPDIR):
            raise ValueError("Ungültiger Pfad")
        return rel

    def browse(self, pid, rel):
        """Ordnerinhalt inkl. gelöschter Dateien, von denen es Versionen gibt."""
        rel = self._clean(rel)
        if not self.enabled_for(pid, rel) and not any(p == pid and q.startswith(rel) for p, q in self.folders()):
            raise ValueError("Für diesen Ordner sind keine Versionen eingeschaltet")
        root = self.root(pid)
        full = os.path.join(root, rel)
        items = {}
        try:
            with os.scandir(full) as it:
                for e in it:
                    if e.name.startswith(".") or e.name in SKIP_DIRS:
                        continue
                    sub = f"{rel}/{e.name}".strip("/")
                    if e.is_dir():
                        if self.enabled_for(pid, sub) or any(p == pid and q.startswith(sub + "/") for p, q in self.folders()):
                            items[e.name] = {"name": e.name, "dir": True, "path": sub}
                    elif self.enabled_for(pid, sub):
                        st = e.stat()
                        items[e.name] = {"name": e.name, "dir": False, "path": sub, "size": st.st_size,
                                         "mtime": int(st.st_mtime), "versions": 0}
        except FileNotFoundError:
            pass
        prefix = f"{rel}/" if rel else ""
        with self.lock:
            rows = self.db.execute("SELECT rel, COUNT(*) FROM vfiles WHERE pool=? AND rel LIKE ? ESCAPE '\\' GROUP BY rel",
                                   (pid, prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")).fetchall()
        for r, cnt in rows:
            rest = r[len(prefix):]
            if "/" in rest:
                d = rest.split("/", 1)[0]
                if d not in items:
                    items[d] = {"name": d, "dir": True, "path": prefix + d, "deleted": True}
                continue
            it = items.setdefault(rest, {"name": rest, "dir": False, "path": r, "deleted": True})
            it["versions"] = cnt
        out = sorted(items.values(), key=lambda x: (not x["dir"], x["name"].lower()))
        return {"pool": pid, "path": rel, "items": out}

    def list(self, pid, rel):
        rel = self._clean(rel)
        with self.lock:
            rows = self.db.execute("SELECT snap, size, mtime FROM vfiles WHERE pool=? AND rel=? ORDER BY snap DESC",
                                   (pid, rel)).fetchall()
        return {"path": rel, "versions": [{"snap": s, "t": snap_time(s), "size": size, "mtime": mtime // 1_000_000_000}
                                          for s, size, mtime in rows]}

    def restore(self, pid, rel, snap, mode="copy"):
        if self.app.options.get("read_only"):
            raise ValueError("Schreibschutz (read_only) ist aktiv")
        rel = self._clean(rel)
        snap_time(snap)
        src = os.path.join(self.snapdir(pid), snap, rel)
        if not os.path.isfile(src):
            raise ValueError("Version nicht gefunden")
        live = os.path.join(self.root(pid), rel)
        if mode == "replace":
            dst = live
            if os.path.exists(live):
                self._capture(pid, rel)       # aktuellen Stand vorher als Version aufheben
        else:
            stem, ext = os.path.splitext(live)
            stamp = dt.datetime.fromtimestamp(snap_time(snap)).strftime("%Y-%m-%d %H-%M")
            dst = f"{stem} (Version {stamp}){ext}"
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + ".rp-tmp"
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)
        return {"ok": True, "path": os.path.relpath(dst, self.root(pid))}

    def status(self):
        with self.lock:
            per = {r[0]: {"snaps": r[1], "files": r[2], "bytes": r[3], "oldest": r[4], "newest": r[5]}
                   for r in self.db.execute("SELECT pool, COUNT(*), SUM(files), SUM(bytes), MIN(t), MAX(t) FROM snaps GROUP BY pool")}
        names = {p["id"]: p["name"] for p in self.settings.data["pools"]}
        shares = [{"name": s["name"], "pool": s["pool"], "path": s.get("path") or "", "versions": bool(s.get("versions"))}
                  for s in self.settings.data.get("smb_shares", [])]
        return {"config": self.cfg(), "folders": [{"pool": p, "pool_name": names.get(p, p), "path": q} for p, q in self.folders()],
                "pools": {k: dict(v, name=names.get(k, k)) for k, v in per.items()}, "shares": shares,
                "busy": self.busy,
                "last_run": int(self.last_run) if self.last_run else max([v["newest"] or 0 for v in per.values()] or [0]) or None, "error": self.last_error,
                "read_only": bool(self.app.options.get("read_only"))}
