"""Duplizierung herstellen – wie StableBit DrivePool, aber mit normalen Dateien auf jeder Platte.

* Jede Datei liegt als ganz normale Datei im PoolPart-Ordner einer oder mehrerer Platten.
* Soll pro Ordner (vererbt) -> fehlende Kopien werden auf die Platte(n) mit dem meisten freien
  Platz kopiert, überzählige entfernt.
* Echtzeit: Änderungen an den Platten (über mergerfs/SMB) werden per inotify erkannt; neue Dateien
  werden nach kurzer Ruhezeit dupliziert, geänderte Kopien auf die anderen Platten nachgezogen.
* Abgleich: regelmäßig vollständiger Abgleich anhand des Datei-Index (fängt Verpasstes ab).
* Sicherheit: Kopien entstehen als Temp-Datei, werden geprüft und erst dann umbenannt.
  Überzählige Kopien werden nur gelöscht, wenn alle Kopien gleich groß und gleich alt sind.
"""
import collections
import ctypes
import datetime as dt
import errno
import stat
import logging
import json
import os
import select
import struct
import threading
import time

from . import config
from .copyutil import SourceChanged, SourceCorrupt, copy_verified
from .dupes import lower_priority
from .index import SKIP_NAMES, effective_target, parent_of

log = logging.getLogger("nas")

TMP_PREFIX = ".nas-tmp-"
IGNORE_PARTS = {".nas-trash", ".nas-recycle", ".covefs", "$RECYCLE.BIN", "System Volume Information", ".raidpool-versions"}

DEFAULTS = {
    "enabled": True,
    "realtime": True,
    "delay_seconds": 30,          # Ruhezeit, wenn unklar ist, ob die Datei noch geschrieben wird
    "fast_delay_seconds": 2,      # Datei wurde geschlossen (fertig geschrieben) -> nach so kurzer Zeit duplizieren
    "verify_copies": True,        # jede neue Kopie von der Platte gegenlesen und mit der Prüfsumme vergleichen
    "read_prefer_awake": True,    # Lesen von laufenden Platten/SSDs bevorzugen (schlafende nicht wecken)
    "write_spread": False,        # neue Dateien zufällig nach freiem Platz verteilen statt immer auf die leerste
    "remove_excess": False,       # überzählige Kopien entfernen (z. B. nach Senken des Solls) – bewusst aus
    "conflict": "newest",         # newest = neueste Kopie gewinnt, manual = nur melden
    "min_free_gb": 20,            # so viel bleibt auf jeder Platte mindestens frei
    "max_mb_s": 0,                # 0 = unbegrenzt
    "reconcile_time": "04:00",    # (alt, nicht mehr benutzt)
    "reconcile_from": "03:00",    # vollständiger Abgleich nur in diesem Zeitfenster …
    "reconcile_to": "06:00",
    "reconcile_min_days": 1,      # … höchstens so oft (Tage) und nur, wenn gerade nichts los ist …
    "reconcile_max_days": 7,      # … spätestens nach so vielen Tagen aber auch, wenn etwas los ist
    "balance_enabled": False,
    "balance_threshold_pct": 10,  # ab diesem Unterschied der Füllstände wird ausbalanciert
    "balance_time": "05:00",
    "balance_max_gb": 500,        # höchstens so viel pro Lauf verschieben
}


def _in_window(hm, start, end):
    """Liegt die Uhrzeit hm (HH:MM) im Fenster start–end (auch über Mitternacht)?"""
    if start <= end:
        return start <= hm < end
    return hm >= start or hm < end


# ---------------------------------------------------------------- inotify (ctypes, ohne Zusatzpakete)
IN_CLOSE_WRITE, IN_MOVED_FROM, IN_MOVED_TO = 0x8, 0x40, 0x80
IN_CREATE, IN_DELETE, IN_DELETE_SELF = 0x100, 0x200, 0x400
IN_Q_OVERFLOW, IN_IGNORED, IN_ISDIR = 0x4000, 0x8000, 0x40000000
WATCH_MASK = IN_CLOSE_WRITE | IN_MOVED_FROM | IN_MOVED_TO | IN_CREATE | IN_DELETE | IN_DELETE_SELF


class Inotify:
    def __init__(self):
        self.libc = ctypes.CDLL(None, use_errno=True)
        self.fd = self.libc.inotify_init1(os.O_CLOEXEC)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), "inotify_init1")
        self.wds = {}

    def add(self, path, info):
        wd = self.libc.inotify_add_watch(self.fd, os.fsencode(path), WATCH_MASK)
        if wd < 0:
            raise OSError(ctypes.get_errno(), f"inotify_add_watch {path}")
        self.wds[wd] = info
        return wd

    def read(self):
        buf = os.read(self.fd, 256 * 1024)
        i = 0
        while i < len(buf):
            wd, mask, cookie, ln = struct.unpack_from("iIII", buf, i)
            name = buf[i + 16:i + 16 + ln].rstrip(b"\0").decode("utf-8", "surrogateescape")
            i += 16 + ln
            yield wd, mask, name, cookie

    def close(self):
        try:
            os.close(self.fd)
        except OSError:
            pass


# ---------------------------------------------------------------- fanotify (ganze Platte mit einer Markierung)
FAN_CLOSE_WRITE, FAN_CLASS_NOTIF, FAN_CLOEXEC, FAN_NONBLOCK = 0x08, 0x0, 0x1, 0x2
FAN_MARK_ADD, FAN_MARK_MOUNT, FAN_Q_OVERFLOW = 0x1, 0x10, 0x4000
AT_FDCWD = -100
_META = struct.Struct("IBBHQii")


class Fanotify:
    """Meldet jede fertig geschriebene Datei einer ganzen Platte – unabhängig von der Ordnerzahl
    und ohne das inotify-Kontingent zu belasten (braucht CAP_SYS_ADMIN)."""

    def __init__(self):
        self.libc = ctypes.CDLL(None, use_errno=True)
        self.libc.fanotify_mark.argtypes = [ctypes.c_int, ctypes.c_uint, ctypes.c_uint64, ctypes.c_int,
                                            ctypes.c_char_p]
        self.fd = self.libc.fanotify_init(FAN_CLASS_NOTIF | FAN_CLOEXEC | FAN_NONBLOCK, os.O_RDONLY | os.O_LARGEFILE)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), "fanotify_init")
        self.marked = set()

    def mark_mount(self, path):
        if self.libc.fanotify_mark(self.fd, FAN_MARK_ADD | FAN_MARK_MOUNT, FAN_CLOSE_WRITE, AT_FDCWD,
                                   os.fsencode(path)) < 0:
            raise OSError(ctypes.get_errno(), f"fanotify_mark {path}")
        self.marked.add(path)

    def read(self):
        """Liefert (pfad, überlauf) je Ereignis."""
        try:
            buf = os.read(self.fd, 64 * 1024)
        except BlockingIOError:
            return
        i = 0
        while i + _META.size <= len(buf):
            ev_len, _v, _r, _ml, mask, fd, _pid = _META.unpack_from(buf, i)
            if ev_len < _META.size:
                break
            i += ev_len
            path = None
            if fd >= 0:
                try:
                    path = os.readlink(f"/proc/self/fd/{fd}")
                except OSError:
                    pass
                finally:
                    os.close(fd)
            yield path, bool(mask & FAN_Q_OVERFLOW)

    def close(self):
        try:
            os.close(self.fd)
        except OSError:
            pass


CACHE_UUID = "__ssd_cache__"     # Kennung für überwachte SSD-Cache-Ordner


class _Either:
    """Wie threading.Event.is_set() für zwei Events (Abbrechen ODER Beenden)."""

    def __init__(self, a, b):
        self.a, self.b = a, b

    def is_set(self):
        return self.a.is_set() or self.b.is_set()


def _ignored(rel):
    parts = rel.split("/")
    return any(p in IGNORE_PARTS or p.startswith(TMP_PREFIX) for p in parts) or (parts and parts[0] in SKIP_NAMES)


# ---------------------------------------------------------------- Replikation
class Replicator:
    def __init__(self, options, settings, pools, index):
        self.options = options
        self.settings = settings
        self.pools = pools
        self.index = index
        self.lock = threading.RLock()
        self.queue = {}                 # (pool, rel) -> [fällig_ab, master_uuid]
        self.self_ops = {}              # absoluter Pfad -> ignorieren bis
        self.activity = collections.deque(maxlen=200)
        self.stop = threading.Event()
        self.cancel = threading.Event()
        self.job = None                 # laufender Auftrag (Abgleich, Ausbalancieren, Entfernen)
        self.current = None             # aktuell kopierte Datei
        self.stats = {"copied_files": 0, "copied_bytes": 0, "removed": 0, "conflicts": 0, "errors": 0}
        self.watch = {"active": False, "dirs": 0, "error": None, "files": False}
        self.dirty_pools = set()
        self.ino = None
        self.copy_active = lambda: False
        self.mover_active = lambda: False
        self.audit = None
        self.fan = None
        self.fan_branches = []
        self.watch_budget = 0
        self.paused_reason = None       # z. B. „USV im Batteriebetrieb“
        self.scrub = None               # Integritätsprüfung (Prüfsummen der Kopien)
        self.instant = {}               # (pool, rel) -> fällig_ab: Sofortkopie aus dem SSD-Cache
        self.moves = {}                 # inotify-Cookie -> (zeit, pool, rel, uuid): Ordner verschoben, Ziel noch offen
        self.rename_fix = []            # [(pool, alt, neu, fällig)] – Kopien auf allen Platten mit umbenennen
        self.working = {}               # gerade abgearbeitete Einträge der Warteschlange (für das Sichern)
        self.renaming = []              # ebenso für rename_fix
        self.restored = set()           # nach einem Neustart wiederhergestellte Einträge
        self.queue_lock = threading.Lock()
        self.queue_loaded = False
        self.queue_saved = (None, 0)    # (Inhalt, Zeit) der letzten Sicherung
        self.started = time.time()

    # ------------------------------------------------------------ Einstellungen
    def cfg(self):
        c = dict(DEFAULTS)
        c.update(self.settings.data.get("replication") or {})
        return c

    def set_cfg(self, values):
        with self.settings.lock:
            cur = self.settings.data.setdefault("replication", {})
            for k, v in values.items():
                if k in DEFAULTS:
                    cur[k] = v
            self.settings.save()
        return self.cfg()

    def writable(self):
        return not self.options["read_only"]

    def log_act(self, kind, text, pool=None):
        self.activity.appendleft({"t": int(time.time()), "kind": kind, "text": text, "pool": pool})
        (log.warning if kind == "fehler" else log.info)("[%s] %s", kind, text)

    # ------------------------------------------------------------ Mitglieder
    def members(self, pool):
        """Verfügbare Mitglieder mit Pfad und Platzangaben."""
        res = []
        for uuid, branch, ok in self.pools.branches(pool):
            if not ok:
                continue
            try:
                st = os.statvfs(branch)
            except OSError:
                continue
            res.append({"uuid": uuid, "branch": branch, "free": st.f_bavail * st.f_frsize,
                        "total": st.f_blocks * st.f_frsize, "writable": self.pools.disks.is_writable(uuid)})
        return res

    def _target(self, pool, rel):
        targets = {k: int(v) for k, v in (pool.get("targets") or {}).items()}
        return effective_target(parent_of(rel), targets, int(pool.get("default_target", 1)))

    # ------------------------------------------------------------ Kopieren
    def _ignore_path(self, path, seconds=10):
        """Eigene Änderung merken: Ereignis wird ignoriert, solange die Datei genau so aussieht."""
        try:
            st = os.stat(path)
            sig = (st.st_size, st.st_mtime_ns)
        except OSError:
            sig = None
        self.self_ops[path] = (time.time() + seconds, sig)

    def _is_self_op(self, path):
        ent = self.self_ops.get(path)
        if not ent or ent[0] < time.time():
            return False
        try:
            st = os.stat(path)
        except OSError:
            return True          # eigene Löschung
        return ent[1] == (st.st_size, st.st_mtime_ns)

    def _copy(self, src, dst, ctx=None):
        """Geprüft kopieren. ctx = (pool_id, rel, quell_platte, ziel_platte) für Prüfsummen."""
        cfg = self.cfg()
        limit = cfg["max_mb_s"] * 1e6
        expect = None
        scrub = self.scrub
        if ctx and scrub is not None and ctx[2]:
            try:
                expect = scrub.known_hash(ctx[0], ctx[1], ctx[2], os.stat(src))
            except Exception:  # noqa: BLE001
                expect = None

        def prog(done):
            if self.current:
                self.current["done"] = done
        try:
            st, digest = copy_verified(src, [dst], stop=_Either(self.cancel, self.stop), limit_bps=limit,
                                       verify=cfg["verify_copies"], progress=prog, expect_hash=expect)
        except SourceCorrupt:
            if ctx and scrub is not None:
                try:
                    scrub.report_corrupt_source(ctx[0], ctx[1], ctx[2])
                except Exception:  # noqa: BLE001
                    pass
            raise
        self._ignore_path(dst, 60)
        if ctx and scrub is not None:
            try:
                src_st = st if ctx[2] else None
                scrub.record_copy(ctx[0], ctx[1], [(ctx[2], src_st), (ctx[3], os.stat(dst))], digest)
            except Exception as err:  # noqa: BLE001
                log.debug("Prüfsumme speichern: %s", err)
        self.stats["copied_files"] += 1
        self.stats["copied_bytes"] += st.st_size
        return st.st_size

    def _remove(self, path):
        self._ignore_path(path, 30)
        os.remove(path)
        self.stats["removed"] += 1

    # ------------------------------------------------------------ Eine Datei in Ordnung bringen
    def fix_file(self, pool, rel, master=None):
        """Stellt für eine Datei Soll-Anzahl und gleiche Inhalte her. Gibt kurzen Status zurück."""
        if not self.writable():
            return "schreibgeschützt"
        members = self.members(pool)
        present = []
        for m in members:
            p = os.path.join(m["branch"], rel)
            try:
                st = os.stat(p)
            except OSError:
                continue
            if os.path.isfile(p):
                present.append((m, p, st))
        pid = pool["id"]
        if not present:
            self.index.delete_file(pid, rel)
            return "gelöscht"
        cfg = self.cfg()
        target = min(self._target(pool, rel), len(members))

        # 1) Kopien angleichen (Größe oder Änderungszeit unterschiedlich)
        sizes = {st.st_size for _, _, st in present}
        mtimes = [st.st_mtime for _, _, st in present]
        differs = len(sizes) > 1 or (max(mtimes) - min(mtimes) > 2)
        if differs:
            src = next((x for x in present if x[0]["uuid"] == master), None)
            if src is None:
                if cfg["conflict"] != "newest":
                    self.stats["conflicts"] += 1
                    self.index.upsert_file(pid, rel, present[0][2].st_size, int(max(mtimes)),
                                           [m["uuid"] for m, _, _ in present], consistent=False)
                    self.log_act("konflikt", f"Kopien unterschiedlich, bitte prüfen: {rel}", pid)
                    return "konflikt"
                src = max(present, key=lambda x: x[2].st_mtime)
                others = [st.st_mtime for _, p, st in present if p != src[1]
                          and (st.st_size != src[2].st_size or abs(st.st_mtime - src[2].st_mtime) > 2)]
                if others and src[2].st_mtime - max(others) <= 2:
                    # gleich alt, aber unterschiedlicher Inhalt -> nicht raten
                    self.stats["conflicts"] += 1
                    self.index.upsert_file(pid, rel, src[2].st_size, int(src[2].st_mtime),
                                           [m["uuid"] for m, _, _ in present], consistent=False)
                    self.log_act("konflikt", f"Kopien unterschiedlich und gleich alt, bitte auswählen: {rel}", pid)
                    return "konflikt"
            for m, p, st in present:
                if not m["writable"]:
                    continue
                if p != src[1] and (st.st_size != src[2].st_size or abs(st.st_mtime - src[2].st_mtime) > 2):
                    self.current = {"pool": pid, "path": rel, "size": src[2].st_size, "done": 0, "action": "aktualisieren"}
                    self._copy(src[1], p, (pid, rel, src[0]["uuid"], m["uuid"]))
                    self.log_act("aktualisiert", f"{rel} → {self._disk_label(m['uuid'])}", pid)
            present = [(m, p, os.stat(p)) for m, p, _ in present]

        master_entry = next((x for x in present if x[0]["uuid"] == master), present[0])
        size = master_entry[2].st_size

        # 2) Fehlende Kopien anlegen – aber nie über die Platz-Sicherung hinaus
        if len(present) < target and not self.pools.space_ok(pool, size * (target - len(present))):
            self._guard_hit(pool)
        elif len(present) < target:
            have = {m["uuid"] for m, _, _ in present}
            reserve = cfg["min_free_gb"] * 1e9
            cands = sorted((m for m in members if m["uuid"] not in have and m["writable"] and m["free"] - size > reserve),
                           key=lambda m: -m["free"])
            sources = [master_entry] + [x for x in present if x is not master_entry
                                        and x[2].st_size == size and abs(x[2].st_mtime - master_entry[2].st_mtime) <= 2]
            for m in cands[:target - len(present)]:
                dst = os.path.join(m["branch"], rel)
                self.current = {"pool": pid, "path": rel, "size": size, "done": 0, "action": "duplizieren",
                                "to": self._disk_label(m["uuid"])}
                done = False
                for srcm, srcp, _ in list(sources):
                    try:
                        self._copy(srcp, dst, (pid, rel, srcm["uuid"], m["uuid"]))
                        done = True
                        break
                    except SourceCorrupt:
                        # nie eine beschädigte Kopie weiterverbreiten – nächste Kopie als Quelle versuchen
                        self.log_act("fehler", f"Kopie auf {self._disk_label(srcm['uuid'])} beschädigt, "
                                               f"nicht als Quelle verwendet: {rel}", pid)
                        sources = [x for x in sources if x[0] is not srcm]
                if not done:
                    self.log_act("fehler", f"Keine unbeschädigte Kopie als Quelle vorhanden: {rel}", pid)
                    self.stats["errors"] += 1
                    return "beschädigt"
                m["free"] -= size
                present.append((m, dst, os.stat(dst)))
                self.log_act("dupliziert", f"{rel} → {self._disk_label(m['uuid'])}", pid)
            if len(present) < target:
                self.log_act("fehler", f"Nicht genug Platten mit freiem Platz für {target}× : {rel}", pid)
                self.stats["errors"] += 1

        # 3) Überzählige Kopien entfernen (nur wenn alle Kopien identisch sind)
        elif len(present) > target and (cfg["remove_excess"]
                                        or any(rel.startswith(t + "/") for t in pool.get("trim") or [])):
            same = len({st.st_size for _, _, st in present}) == 1
            if same:
                keep_first = sorted(present, key=lambda x: (x[0]["uuid"] != master_entry[0]["uuid"], -x[0]["free"]))
                for m, p, _ in keep_first[target:]:
                    if not m["writable"]:
                        continue
                    self._remove(p)
                    self.log_act("entfernt", f"Überzählige Kopie {rel} von {self._disk_label(m['uuid'])}", pid)
                present = keep_first[:target]

        self.current = None
        self.index.upsert_file(pid, rel, size, int(present[0][2].st_mtime), [m["uuid"] for m, _, _ in present],
                               consistent=True)
        self.dirty_pools.add(pid)
        return "ok"

    # ------------------------------------------------------------ Soll gesenkt: sofort aufräumen
    def trim_folder(self, pid, folder):
        """Nach dem Senken der Duplizierung überzählige Kopien unter folder sofort entfernen.

        Liest nichts neu ein: der Index weiß, welche Dateien mehrere Kopien haben. fix_file prüft jede Datei
        trotzdem auf den Platten und entfernt nur, wenn alle Kopien gleich groß sind."""
        if not self.writable():
            return False
        key = (pid, folder)
        running = self.__dict__.setdefault("_trims", {})
        if key in running and running[key].is_alive():
            return True
        t = threading.Thread(target=self._run_trim, args=(pid, folder), daemon=True, name="trim")
        running[key] = t
        t.start()
        return True

    def _run_trim(self, pid, folder):
        lower_priority()
        pool = self.settings.pool(pid)
        if not pool:
            return
        rels = self.index.multi_copy_under(pid, folder)
        prog = {"folder": folder, "pool": pid, "total": len(rels), "done": 0, "removed": 0,
                "started": int(time.time()), "running": True}
        self.__dict__.setdefault("trim_jobs", {})[(pid, folder)] = prog
        before = self.stats["removed"]
        try:
            for rel in rels:
                if self.stop.is_set():
                    break
                try:
                    self.fix_file(pool, rel)
                except OSError as err:
                    self.stats["errors"] += 1
                    self.log_act("fehler", f"{rel}: {err}", pid)
                prog["done"] += 1
                prog["removed"] = self.stats["removed"] - before
            self.index.aggregate(pool)
        finally:
            prog["removed"] = self.stats["removed"] - before
            prog["running"] = False
            prog["finished"] = int(time.time())
            self.log_act("info", f"Überzählige Kopien entfernt: {prog['removed']} "
                                 f"({prog['done']} Dateien geprüft) in {folder or '/'}", pid)

    def _disk_label(self, uuid):
        disk, part = self.pools.disks.partition(uuid)
        return (part or {}).get("label") or (disk or {}).get("model") or uuid[:8]

    def resolve(self, pool, rel, uuid=None):
        """Konflikt lösen: Kopie von Platte uuid (oder die neueste) auf alle anderen übertragen."""
        if not self.writable():
            raise ValueError("Schreibschutz aktiv")
        if uuid is None:
            best = None
            for m in self.members(pool):
                p = os.path.join(m["branch"], rel)
                if os.path.isfile(p):
                    mt = os.stat(p).st_mtime
                    if best is None or mt > best[1]:
                        best = (m["uuid"], mt)
            if not best:
                raise ValueError("Datei nicht gefunden")
            uuid = best[0]
        res = self.fix_file(pool, rel, master=uuid)
        self.index.aggregate(pool)
        return res

    def copies_of(self, pool, rel):
        out = []
        for m in self.members(pool):
            p = os.path.join(m["branch"], rel)
            if os.path.isfile(p):
                st = os.stat(p)
                out.append({"uuid": m["uuid"], "disk": self._disk_label(m["uuid"]), "size": st.st_size,
                            "mtime": int(st.st_mtime)})
        return out

    # ------------------------------------------------------------ Warteschlange
    def enqueue(self, pid, rel, master=None, delay=None):
        if _ignored(rel):
            return
        due = time.time() + (self.cfg()["delay_seconds"] if delay is None else delay)
        with self.lock:
            cur = self.queue.get((pid, rel))
            if master:
                self.restored.discard((pid, rel))
            self.queue[(pid, rel)] = [due, master or (cur[1] if cur else None)]

    def enqueue_closed(self, pid, rel, master=None):
        """Datei wurde geschlossen (fertig geschrieben): ohne lange Ruhezeit duplizieren."""
        self.enqueue(pid, rel, master, delay=self.cfg()["fast_delay_seconds"])

    # ------------------------------------------------------------ Sofortkopie aus dem SSD-Cache
    def enqueue_instant(self, pid, rel):
        if _ignored(rel):
            return
        with self.lock:
            self.instant[(pid, rel)] = time.time() + self.cfg()["fast_delay_seconds"]

    def _process_instant(self):
        cache = getattr(self.pools, "cache", None)
        if not self.instant or cache is None:
            return
        now = time.time()
        with self.lock:
            due = [k for k, t in self.instant.items() if t <= now]
            for k in due:
                self.instant.pop(k, None)
        for pid, rel in due:
            if self.stop.is_set():
                break
            pool = self.settings.pool(pid)
            if not pool:
                continue
            try:
                res = cache.instant_copy(pool, rel)
                if res is not None and hasattr(res, "until"):
                    with self.lock:          # Platten schlafen -> später erneut (spätestens zur Frist)
                        if (pid, rel) not in self.instant:
                            self.instant[(pid, rel)] = res.until
            except SourceChanged:
                with self.lock:          # wird noch geschrieben -> wenn wieder Ruhe ist
                    self.instant[(pid, rel)] = time.time() + self.cfg()["delay_seconds"]
            except InterruptedError:
                break
            except OSError as err:
                if err.errno in (errno.EBUSY, errno.ETXTBSY):
                    with self.lock:
                        self.instant[(pid, rel)] = time.time() + 60
                elif err.errno == errno.ENOENT and cache.vanished(pool, rel):
                    log.debug("Sofortkopie %s: inzwischen gelöscht oder umbenannt", rel)
                else:
                    log.info("Sofortkopie %s: %s", rel, err)
            except Exception as err:  # noqa: BLE001
                log.warning("Sofortkopie %s: %s", rel, err)

    def worker_loop(self):
        lower_priority()
        last_agg = time.time()
        while not self.stop.wait(1):
            if not self.cfg()["enabled"] or not self.writable() or self.paused_reason:
                continue
            self._process_instant()
            if self.rename_fix:
                self.renaming = list(self.rename_fix)
                try:
                    self._process_renames()
                except Exception as err:  # noqa: BLE001
                    log.warning("Umbenennen der Kopien: %s", err)
                finally:
                    self.renaming = []
            if self.mover_active():
                # Der Mover schreibt gerade parallel von der SSD auf die Platten (inkl. aller Kopien) –
                # dann keine Platte-zu-Platte-Duplizierung, die würde ihn nur ausbremsen
                continue
            now = time.time()
            with self.lock:
                due = [(k, v) for k, v in self.queue.items() if v[0] <= now]
                due.sort(key=lambda kv: kv[1][0])
                due = due[:200]
                for k, v in due:
                    self.queue.pop(k, None)
                    self.working[k] = v
            for (pid, rel), (_, master) in due:
                if self.stop.is_set():
                    break            # der Rest steht noch in self.working und ist damit gesichert
                pool = self.settings.pool(pid)
                if not pool:
                    self.working.pop((pid, rel), None)
                    continue
                try:
                    if (pid, rel) in self.restored:
                        ready, master = self._check_restored(pool, rel, master)
                        if not ready:
                            with self.lock:
                                self.queue.setdefault((pid, rel), [time.time() + 600, master])
                            continue
                        self.restored.discard((pid, rel))
                    self.fix_file(pool, rel, master)
                except InterruptedError:
                    self.enqueue(pid, rel, master, delay=60)
                    break
                except OSError as err:
                    if isinstance(err, SourceChanged):
                        # während des Kopierens weiter geschrieben -> sobald wieder Ruhe ist
                        self.enqueue(pid, rel, master)
                    elif err.errno in (errno.EBUSY, errno.ETXTBSY):
                        self.enqueue(pid, rel, master, delay=60)
                    else:
                        self.stats["errors"] += 1
                        self.log_act("fehler", f"{rel}: {err}", pid)
                except Exception as err:  # noqa: BLE001
                    # z. B. Datenbank kurz gesperrt: später erneut versuchen – der Dienst darf nie stehen bleiben
                    log.warning("Duplizierung %s: %s – neuer Versuch in 2 Minuten", rel, err)
                    self.enqueue(pid, rel, master, delay=120)
                finally:
                    self.current = None
                    with self.lock:
                        self.working.pop((pid, rel), None)
            if self.working:             # vorzeitig abgebrochen: der Rest bleibt in der Warteschlange
                with self.lock:
                    for k, v in self.working.items():
                        self.queue.setdefault(k, v)
                    self.working.clear()
            # Ordnerstatistik höchstens alle 5 Minuten neu berechnen (bei großen Pools aufwendig)
            if self.dirty_pools and time.time() - last_agg > 300:
                for pid in list(self.dirty_pools):
                    self.dirty_pools.discard(pid)
                    pool = self.settings.pool(pid)
                    if pool:
                        try:
                            self.index.aggregate(pool)
                        except Exception as err:  # noqa: BLE001
                            log.warning("Ordnerstatistik %s: %s", pid, err)
                            self.dirty_pools.add(pid)
                last_agg = time.time()
            # abgelaufene Selbst-Ignorierungen aufräumen
            if len(self.self_ops) > 1000:
                t = time.time()
                self.self_ops = {k: v for k, v in self.self_ops.items() if v[0] > t}

    # ------------------------------------------------------------ Echtzeit-Überwachung
    def _add_tree(self, pid, uuid, branch, rel_dir, enqueue_files=False):
        stack = [rel_dir]
        while stack:
            rd = stack.pop()
            full = os.path.join(branch, rd) if rd else branch
            if rd and _ignored(rd):
                continue
            if self.watch["dirs"] >= self.watch_budget:
                # Nie das gesamte inotify-Kontingent belegen: Home Assistant/systemd brauchen es auch.
                # Neue/geänderte Dateien meldet fanotify trotzdem; nur Löschen/Verschieben in nicht
                # überwachten Ordnern wird erst beim regelmäßigen Abgleich erkannt.
                if not self.fan:
                    self.watch["error"] = (f"Echtzeit-Überwachung auf {self.watch_budget} Ordner begrenzt – weitere "
                                           "Änderungen werden beim regelmäßigen Abgleich erkannt")
                return
            try:
                self.ino.add(full, (pid, uuid, branch, rd))
                self.watch["dirs"] += 1
            except OSError as err:
                if err.errno == errno.ENOSPC:
                    self.watch["error"] = ("Zu viele Ordner für die Echtzeit-Überwachung – Änderungen werden "
                                           "zusätzlich beim täglichen Abgleich erkannt")
                    return
                continue
            try:
                with os.scandir(full) as it:
                    for e in it:
                        r = f"{rd}/{e.name}" if rd else e.name
                        if e.is_dir(follow_symlinks=False):
                            stack.append(r)
                        elif enqueue_files and e.is_file(follow_symlinks=False):
                            if uuid == CACHE_UUID:
                                self.enqueue_instant(pid, r)
                            else:
                                self.enqueue(pid, r, uuid)
            except OSError:
                pass

    def watch_loop(self):
        while not self.stop.is_set():
            if not (self.cfg()["enabled"] and self.cfg()["realtime"] and self.writable()):
                self.watch["active"] = False
                self.stop.wait(10)
                continue
            try:
                self.watch_budget = self._watch_budget()
                self.ino = Inotify()
                self.watch.update(active=True, dirs=0, error=None, files=False)
                self._setup_fanotify()
                for pool in list(self.settings.data["pools"]):
                    for uuid, branch, ok in self.pools.branches(pool):
                        if ok:
                            self._add_tree(pool["id"], uuid, branch, "")
                    cdir = self._cache_dir(pool)
                    if cdir:
                        os.makedirs(cdir, exist_ok=True)
                        self._add_tree(pool["id"], CACHE_UUID, cdir, "")
                self.log_act("info", f"Echtzeit-Überwachung aktiv ({self.watch['dirs']} Ordner"
                                     + (", alle Dateiänderungen" if self.fan else "") + ")")
                gen = self.settings_generation()
                while not self.stop.is_set() and gen == self.settings_generation():
                    fds = [self.ino.fd] + ([self.fan.fd] if self.fan else [])
                    r, _, _ = select.select(fds, [], [], 5)
                    if not r:
                        continue
                    if self.ino.fd in r:
                        for wd, mask, name, cookie in self.ino.read():
                            self._event(wd, mask, name, cookie)
                    self._flush_moves()
                    if self.fan and self.fan.fd in r:
                        for path, overflow in self.fan.read():
                            self._fan_event(path, overflow)
            except Exception as err:  # noqa: BLE001
                self.watch.update(active=False, error=str(err))
                log.exception("Echtzeit-Überwachung")
                self.stop.wait(30)
            finally:
                if self.ino:
                    self.ino.close()
                    self.ino = None
                if self.fan:
                    self.fan.close()
                    self.fan = None

    # ------------------------------------------------------------ Meldungen von Samba (audit.py)
    def _locate(self, path):
        """Absoluter Pfad -> (pool_id, rel, disk_uuid|None) oder None."""
        for pool in list(self.settings.data["pools"]):
            roots = [(self.pools.mountpoint(pool), None)]
            try:
                roots.append((self.pools.base_mountpoint(pool), None))
            except Exception:  # noqa: BLE001
                pass
            roots += [(b, u) for u, b, ok in self.pools.branches(pool) if ok]
            for root, uuid in roots:
                root = root.rstrip("/")
                if path.startswith(root + "/"):
                    rel = path[len(root) + 1:]
                    return (pool["id"], rel, uuid) if rel and not _ignored(rel) else None
        return None

    def _recent(self, what, rel, size):
        a = getattr(self, "audit", None)
        if a is not None:
            a.recent.appendleft({"t": int(time.time()), "what": what, "path": rel, "size": size})

    def _in_cache(self, pid, rel):
        cache = getattr(self.pools, "cache", None)
        pool = self.settings.pool(pid)
        if not cache or not pool or not cache.active(pool):
            return False
        from .cache import cache_dir
        return os.path.isfile(os.path.join(cache_dir(pool), rel))

    def _note_read(self, loc, st):
        """Gelesene Datei an den Lese-Cache melden (zählt Zugriffe, holt oft gelesene Dateien auf die SSD)."""
        cache = getattr(self.pools, "cache", None)
        if cache is None or loc[2] is not None:
            return
        pool = self.settings.pool(loc[0])
        if pool:
            try:
                cache.note_read(pool, loc[1], st.st_size)
            except Exception as err:  # noqa: BLE001
                log.debug("Lese-Cache: %s", err)

    def external_event(self, op, path, new=None):
        if not (self.cfg()["enabled"] and self.cfg()["realtime"] and self.writable()):
            return
        loc = self._locate(path)
        if op == "write":
            if not loc:
                return
            try:
                st = os.stat(path)
            except OSError:
                return
            # nur wirklich geänderte Dateien (ctime lässt sich – anders als mtime – nicht zurücksetzen);
            # reines Lesen/Abspielen löst so keine Arbeit aus
            if not stat.S_ISREG(st.st_mode):
                return
            if time.time() - st.st_ctime > 600:
                self._note_read(loc, st)
                return
            if loc[2] is None and self._in_cache(loc[0], loc[1]):
                self._recent("auf SSD-Cache", loc[1], st.st_size)
                self.enqueue_instant(loc[0], loc[1])   # sofort eine zweite Kopie auf einer Festplatte
                return     # liegt noch auf dem SSD-Cache – der Mover meldet die Datei nach dem Verschieben
            if not self._is_self_op(path):
                self.enqueue(loc[0], loc[1], loc[2])
                self._recent("geschrieben", loc[1], st.st_size)
        elif op == "delete":
            if loc:
                self._recent("gelöscht", loc[1], None)
                self.index.delete_prefix(loc[0], loc[1])
                self.enqueue(loc[0], loc[1], None)
        elif op == "rename":
            nloc = self._locate(new) if new else None
            if nloc:
                self._recent("umbenannt", nloc[1], None)
            if loc and nloc and loc[0] == nloc[0] and loc[2] is None and nloc[2] is None and new and os.path.isdir(new):
                # Ordner im selben Pool umbenannt/verschoben: Einstellung und Index mitnehmen statt neu duplizieren
                self.dir_renamed(loc[0], loc[1], nloc[1])
                return
            if loc:
                self.index.delete_prefix(loc[0], loc[1])
                self.enqueue(loc[0], loc[1], None)
            if nloc:
                if os.path.isdir(new):
                    # Ordner umbenannt/verschoben: Dateien neu erfassen (mergerfs hat alle Kopien mitgenommen)
                    for root, _dirs, files in os.walk(new):
                        for f in files:
                            r = os.path.relpath(os.path.join(root, f), new)
                            self.enqueue(nloc[0], f"{nloc[1]}/{r}", nloc[2])
                else:
                    self.enqueue(nloc[0], nloc[1], nloc[2])

    def _cache_dir(self, pool):
        cache = getattr(self.pools, "cache", None)
        if not cache or not cache.active(pool):
            return None
        from .cache import cache_dir
        return cache_dir(pool)

    def _setup_fanotify(self):
        self.fan, self.fan_branches = None, []
        try:
            fan = Fanotify()
        except OSError as err:
            log.info("fanotify nicht verfügbar (%s) – nur inotify", err)
            return
        branches = []
        for pool in list(self.settings.data["pools"]):
            for uuid, branch, ok in self.pools.branches(pool):
                if not ok or uuid.startswith("net-"):
                    continue
                try:
                    fan.mark_mount(branch)
                    branches.append((branch.rstrip("/") + "/", pool["id"], uuid))
                except OSError as err:
                    log.info("fanotify für %s nicht möglich: %s", branch, err)
        if not branches:
            fan.close()
            return
        # längste Präfixe zuerst, falls Zweige ineinander liegen
        self.fan_branches = sorted(branches, key=lambda b: -len(b[0]))
        self.fan = fan
        self.watch["files"] = True

    def _fan_event(self, path, overflow):
        if overflow:
            self.log_act("info", "Viele Änderungen auf einmal – vollständiger Abgleich wird geplant")
            try:
                self.start_job("abgleich", full=True)
            except ValueError:
                pass
            return
        if not path or path.endswith(" (deleted)"):
            return
        for prefix, pid, uuid in self.fan_branches:
            if path.startswith(prefix):
                rel = path[len(prefix):]
                if rel and not _ignored(rel) and not self._is_self_op(path):
                    self.enqueue_closed(pid, rel, uuid)   # fanotify meldet nur „geschlossen nach Schreiben“
                return

    def settings_generation(self):
        """Ändert sich, wenn Pools/Mitglieder sich ändern -> Überwachung neu aufbauen."""
        return tuple((p["id"], tuple((m["uuid"], m.get("poolpart")) for m in p["members"]), self._cache_dir(p))
                     for p in self.settings.data["pools"]) + (self.cfg()["realtime"], self.cfg()["enabled"])

    def _event(self, wd, mask, name, cookie=0):
        if mask & IN_Q_OVERFLOW:
            self.log_act("info", "Viele Änderungen auf einmal – vollständiger Abgleich wird geplant")
            self.start_job("abgleich", full=True)
            return
        info = self.ino.wds.get(wd)
        if not info or mask & IN_IGNORED:
            self.ino.wds.pop(wd, None)
            return
        pid, uuid, branch, rd = info
        rel = f"{rd}/{name}" if rd else name
        if not name or _ignored(rel):
            return
        full = os.path.join(branch, rel)
        if self._is_self_op(full):
            return
        try:   # gespiegelte Ordner: Cloud-Abgleich vormerken
            cl = getattr(getattr(self, "app", None), "cloud", None)
            if cl:
                cl.mirrors.local_change(pid, rel)
        except Exception:  # noqa: BLE001
            pass
        if mask & IN_ISDIR:
            if mask & IN_MOVED_FROM and uuid != CACHE_UUID and cookie:
                # Ordner verschoben/umbenannt: auf das Gegenstück (IN_MOVED_TO, gleicher Cookie) warten
                self.moves[cookie] = (time.time(), pid, rel, uuid)
                return
            if mask & IN_MOVED_TO and cookie in self.moves:
                _, opid, orel, _ = self.moves.pop(cookie)
                self._add_tree(pid, uuid, branch, rel)          # nur überwachen – die Dateien sind ja schon da
                if opid == pid and orel != rel:
                    self.dir_renamed(pid, orel, rel)
                return
            if mask & (IN_CREATE | IN_MOVED_TO):
                self._add_tree(pid, uuid, branch, rel, enqueue_files=True)
            elif mask & IN_MOVED_FROM and uuid != CACHE_UUID:
                self.index.delete_prefix(pid, rel)
            return
        if uuid == CACHE_UUID:
            if mask & (IN_CLOSE_WRITE | IN_MOVED_TO):
                self.enqueue_instant(pid, rel)
            return
        if mask & (IN_CLOSE_WRITE | IN_MOVED_TO):
            self.enqueue_closed(pid, rel, uuid)
        elif mask & (IN_DELETE | IN_MOVED_FROM):
            # Löschen über den Pool entfernt alle Kopien; bleibt eine übrig, wird das Soll wiederhergestellt
            self.enqueue(pid, rel, None)

    def _flush_moves(self):
        """Verschobene Ordner ohne Gegenstück (aus dem Pool hinaus verschoben) wie gelöscht behandeln."""
        t = time.time() - 3
        for cookie, (ts, pid, rel, _u) in list(self.moves.items()):
            if ts < t:
                self.moves.pop(cookie, None)
                self.index.delete_prefix(pid, rel)

    # ------------------------------------------------------------ Ordner umbenannt / verschoben
    def dir_renamed(self, pid, old, new):
        """Ein Ordner im Pool heißt jetzt anders: Duplizierungs-Einstellung und Index mitnehmen und dafür sorgen,
        dass die Kopien auf allen Platten mit umbenannt sind (mergerfs macht das normalerweise selbst –
        Nachzügler werden beim nächsten Durchlauf umbenannt)."""
        old, new = old.strip("/"), new.strip("/")
        if not old or not new or old == new or new.startswith(old + "/"):
            return
        try:   # Foto-/Video-Angaben (Abmessungen, Aufnahmedatum …) mitnehmen – auch bei Umbenennen über SMB
            pool = self.settings.pool(pid)
            mp = self.pools.mountpoint(pool)
            fm = getattr(self.app, "fm", None) if hasattr(self, "app") else None
            if fm:
                fm.media_moved(os.path.join(mp, old), os.path.join(mp, new))
        except Exception:  # noqa: BLE001
            pass
        try:
            ft = getattr(self.app, "fulltext", None) if hasattr(self, "app") else None
            if ft:
                ft.renamed(pid, old, new)
        except Exception:  # noqa: BLE001
            pass
        try:
            moved = self.pools.rename_targets(pid, old, new)
            if moved:
                self.log_act("info", f"Duplizierung von „{old}“ nach „{new}“ übernommen", pid)
        except Exception as err:  # noqa: BLE001
            log.warning("Duplizierung bei Umbenennung nicht übernommen: %s", err)
        try:
            self.index.rename_prefix(pid, old, new)
            self.dirty_pools.add(pid)
        except Exception as err:  # noqa: BLE001
            log.warning("Index bei Umbenennung nicht angepasst: %s", err)
        with self.lock:
            if not any(r[0] == pid and r[1] == old and r[2] == new for r in self.rename_fix):
                self.rename_fix.append((pid, old, new, time.time() + 20))

    def _process_renames(self):
        now = time.time()
        with self.lock:
            due = [r for r in self.rename_fix if r[3] <= now]
            self.rename_fix = [r for r in self.rename_fix if r[3] > now]
        for pid, old, new, _ in due:
            pool = self.settings.pool(pid)
            if not pool:
                continue
            branches = [(u, b) for u, b, ok in self.pools.branches(pool) if ok]
            cdir = self._cache_dir(pool)
            if cdir:
                branches.append((CACHE_UUID, cdir))
            fixed = 0
            for uuid, branch in branches:
                src, dst = os.path.join(branch, old), os.path.join(branch, new)
                if not os.path.isdir(src):
                    continue
                try:
                    fixed += self._merge_dir(src, dst)
                except OSError as err:
                    self.log_act("fehler", f"Kopie von „{old}“ auf einer Platte nicht umbenannt: {err}", pid)
                    with self.lock:
                        self.rename_fix.append((pid, old, new, time.time() + 600))
            if fixed:
                self.log_act("info", f"„{old}“ → „{new}“: {fixed} Kopie(n) auf weiteren Platten mit umbenannt", pid)
                for root, _d, files in os.walk(os.path.join(self.pools.mountpoint(pool), new)):
                    for f in files:
                        self.enqueue(pid, os.path.relpath(os.path.join(root, f), self.pools.mountpoint(pool)))

    def _merge_dir(self, src, dst):
        """src nach dst bringen: umbenennen, oder – wenn dst auf dieser Platte schon existiert – zusammenführen."""
        self._ignore_path(src, 60)
        self._ignore_path(dst, 60)
        if not os.path.lexists(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            os.rename(src, dst)
            return 1
        n = 0
        for name in os.listdir(src):
            s2, d2 = os.path.join(src, name), os.path.join(dst, name)
            if os.path.isdir(s2) and not os.path.islink(s2):
                n += self._merge_dir(s2, d2)
            elif not os.path.lexists(d2):
                os.rename(s2, d2)
                n += 1
            # gibt es die Datei am Ziel schon, bleibt die Kopie unter dem alten Namen – der Abgleich prüft sie
        try:
            os.rmdir(src)
        except OSError:
            pass
        return n

    @staticmethod
    def _watch_budget():
        """Wie viele Ordner höchstens überwacht werden. Das inotify-Kontingent teilt sich das Add-on mit
        dem Host (systemd, Netzwerkspeicher, andere Apps) – ist es aufgebraucht, schlagen dort z. B.
        Mounts fehl. Daher Limit möglichst anheben und höchstens ein Drittel davon nutzen."""
        path = "/proc/sys/fs/inotify/max_user_watches"
        cur = 8192
        try:
            with open(path, encoding="utf-8") as fh:
                cur = int(fh.read().strip())
            if cur < 1048576:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write("1048576")
                with open(path, encoding="utf-8") as fh:
                    cur = int(fh.read().strip())
        except (OSError, ValueError):
            pass
        return max(1000, min(cur // 3, 400000))

    # ------------------------------------------------------------ Aufträge (Abgleich, Balance, Entfernen)
    def start_job(self, kind, **kw):
        if not self.writable():
            raise ValueError("Schreibschutz aktiv – zum Duplizieren 'read_only' in den Add-on-Optionen ausschalten")
        if self.paused_reason:
            raise ValueError(f"Pausiert: {self.paused_reason}")
        if self.job and self.job.get("running"):
            if kind == "abgleich" and self.job["kind"] == "abgleich":
                return
            raise ValueError(f"Es läuft bereits: {self.job['label']}")
        labels = {"abgleich": "Vollständiger Abgleich" if kw.get("full") else "Abgleich",
                  "balance": "Ausbalancieren", "entfernen": "Platte entfernen"}
        self.cancel.clear()
        self.job = {"kind": kind, "label": labels[kind], "running": True, "started": int(time.time()),
                    "done": 0, "total": 0, "phase": "Vorbereiten", "kw": kw}
        target = {"abgleich": self._job_reconcile, "balance": self._job_balance, "entfernen": self._job_remove}[kind]
        threading.Thread(target=self._run_job, args=(target, kw), daemon=True, name=f"job-{kind}").start()

    def _run_job(self, fn, kw):
        lower_priority()
        try:
            fn(**kw)
            self.job["result"] = "abgebrochen" if self.cancel.is_set() else "fertig"
            if self.job["kind"] == "abgleich" and self.job["result"] == "fertig" and kw.get("full"):
                self.save_state(last_full=int(time.time()), seeded=False)
        except InterruptedError:
            self.job["result"] = "abgebrochen"
        except Exception as err:  # noqa: BLE001
            log.exception("Auftrag fehlgeschlagen")
            self.job["result"] = "fehler"
            self.job["error"] = str(err)
            self.log_act("fehler", f"{self.job['label']}: {err}")
        finally:
            self.job["running"] = False
            self.job["finished"] = int(time.time())
            self.current = None
            self.log_act("info", f"{self.job['label']}: {self.job['result']}")

    def _rescan(self, pool):
        t = self.pools.scan_threads.get(pool["id"])
        if t and t.is_alive():
            self.job["phase"] = f"Warte auf laufenden Scan von {pool['name']}"
            t.join()
        self.job["phase"] = f"Dateiliste {pool['name']} aktualisieren"
        branches = [(u, b) for u, b, ok in self.pools.branches(pool) if ok]
        self.index.refresh(pool, branches)   # nur geänderte Ordner; einmal pro Woche vollständig
        self.cleanup_tmp()

    def cleanup_tmp(self):
        """Reste abgebrochener Kopien (z. B. nach Neustart/Stromausfall) entfernen – nur ältere als 1 h."""
        from .index import Index
        stale, Index.stale[:] = list(Index.stale), []
        for p in stale:
            try:
                if time.time() - os.path.getmtime(p) > 3600:
                    os.remove(p)
                    self.log_act("info", f"Rest einer abgebrochenen Kopie entfernt: {os.path.basename(p)}")
            except OSError:
                pass

    def _yield_to_copies(self):
        """Hintergrund-Aufträge warten, solange über die Freigaben viel geschrieben wird – dann werden
        nur die aktuellen Dateien bearbeitet."""
        if not self.copy_active():
            return
        self.job["paused"] = "wartet – großer Kopiervorgang läuft"
        while self.copy_active() and not self.cancel.is_set() and not self.stop.is_set():
            time.sleep(5)
        self.job.pop("paused", None)

    def _index_trusted(self):
        """Hält die Echtzeit-Erkennung den Index aktuell? Dann muss ein Abgleich nichts neu einlesen."""
        w = self._watch_view()
        return bool(self.cfg()["realtime"] and w.get("active") and not w.get("error"))

    def _job_reconcile(self, pool_id=None, full=False):
        """Abgleich: Soll-Kopien herstellen. Normal nur anhand des Index (den die Echtzeit-Erkennung aktuell hält);
        die Platten werden nur beim vollständigen Abgleich (manuell oder im Zeitfenster/Leerlauf) neu eingelesen."""
        pools = [self.settings.pool(pool_id)] if pool_id else list(self.settings.data["pools"])
        quick = not full and self._index_trusted()
        for pool in filter(None, pools):
            if quick:
                self.job["phase"] = f"{pool['name']}: Index prüfen"
                self.cleanup_tmp()
            else:
                self._rescan(pool)
            todo = self.index.needs_fix(pool, self.cfg()["remove_excess"], len(self.members(pool)))
            self.job.update(phase=f"{pool['name']}: Soll herstellen", total=self.job["total"] + len(todo))
            for rel in todo:
                if self.cancel.is_set():
                    raise InterruptedError
                self._yield_to_copies()
                try:
                    self.fix_file(pool, rel)
                except OSError as err:
                    self.stats["errors"] += 1
                    self.log_act("fehler", f"{rel}: {err}", pool["id"])
                self.job["done"] += 1
            self.index.aggregate(pool)

    def _job_balance(self, pool_id=None):
        cfg = self.cfg()
        limit = cfg["balance_max_gb"] * 1e9
        moved = 0
        pools = [self.settings.pool(pool_id)] if pool_id else list(self.settings.data["pools"])
        for pool in filter(None, pools):
            self._rescan(pool)
            self.job["phase"] = f"{pool['name']}: ausbalancieren"
            while moved < limit and not self.cancel.is_set():
                self._yield_to_copies()
                ms = self.members(pool)
                if len(ms) < 2:
                    break
                for m in ms:
                    m["pct"] = 100 * (1 - m["free"] / m["total"]) if m["total"] else 0
                ms.sort(key=lambda m: m["pct"])
                ms = [m for m in ms if m["writable"]]
                if len(ms) < 2:
                    break
                low, high = ms[0], ms[-1]
                if high["pct"] - low["pct"] <= cfg["balance_threshold_pct"]:
                    break
                cand = self.index.balance_candidates(pool["id"], high["uuid"], low["uuid"])
                if not cand:
                    break
                progress = False
                for rel, size in cand:
                    if self.cancel.is_set() or moved >= limit:
                        break
                    src = os.path.join(high["branch"], rel)
                    dst = os.path.join(low["branch"], rel)
                    if not os.path.isfile(src) or os.path.exists(dst) or low["free"] - size < cfg["min_free_gb"] * 1e9:
                        continue
                    self.current = {"pool": pool["id"], "path": rel, "size": size, "done": 0, "action": "verschieben",
                                    "to": self._disk_label(low["uuid"])}
                    self._copy(src, dst)
                    self._remove(src)
                    self.log_act("verschoben", f"{rel}: {self._disk_label(high['uuid'])} → {self._disk_label(low['uuid'])}",
                                 pool["id"])
                    self.index.move_disk(pool["id"], rel, high["uuid"], low["uuid"])
                    moved += size
                    self.job["done"] += 1
                    progress = True
                    # nach jeweils ~5 % neu bewerten
                    if size and moved % max(high["total"] // 20, 1) < size:
                        break
                if not progress:
                    break
            self.index.aggregate(pool)
        self.job["moved_bytes"] = moved

    def _job_remove(self, pool_id, uuid):
        """Platte aus dem Pool nehmen: Dateien, die sonst fehlen oder unter Soll fallen, vorher umkopieren."""
        pool = self.settings.pool(pool_id)
        if not pool:
            raise ValueError("Pool nicht gefunden")
        if len(pool["members"]) < 2:
            raise ValueError("Die letzte Platte kann nicht entfernt werden")
        self._rescan(pool)
        others = [m for m in self.members(pool) if m["uuid"] != uuid and m["writable"]]
        src_branch = next((b for u, b, ok in self.pools.branches(pool) if u == uuid and ok), None)
        rows = self.index.files_on_disk(pool_id, uuid)
        self.job.update(phase="Dateien auf andere Platten kopieren", total=len(rows))
        cfg = self.cfg()
        missing = 0
        for rel, size, disks in rows:
            if self.cancel.is_set():
                raise InterruptedError
            remaining = [d for d in disks.split(",") if d and d != uuid]
            target = min(self._target(pool, rel), len(others))
            if len(remaining) < max(target, 1):
                need = max(target, 1) - len(remaining)
                cands = sorted((m for m in others if m["uuid"] not in remaining
                                and m["free"] - size > cfg["min_free_gb"] * 1e9), key=lambda m: -m["free"])
                if not src_branch or len(cands) < need:
                    missing += 1
                    self.log_act("fehler", f"Kein Platz für {rel}", pool_id)
                    continue
                for m in cands[:need]:
                    self.current = {"pool": pool_id, "path": rel, "size": size, "done": 0, "action": "umkopieren",
                                    "to": self._disk_label(m["uuid"])}
                    self._copy(os.path.join(src_branch, rel), os.path.join(m["branch"], rel))
                    m["free"] -= size
                    self.log_act("umkopiert", f"{rel} → {self._disk_label(m['uuid'])}", pool_id)
            self.job["done"] += 1
        if missing:
            raise RuntimeError(f"{missing} Dateien konnten nicht umkopiert werden – Platte bleibt im Pool")
        self.job["phase"] = "Platte aus dem Pool nehmen"
        with self.settings.lock:
            pool["members"] = [m for m in pool["members"] if m["uuid"] != uuid]
            self.settings.save()
        try:
            self.pools.unmount(pool)
            self.pools.mount(pool)
        except Exception as err:  # noqa: BLE001
            self.log_act("fehler", f"Pool neu einhängen: {err}", pool_id)
        self._rescan(pool)
        self.index.aggregate(pool)
        self.log_act("info", f"{self._disk_label(uuid)} aus Pool {pool['name']} entfernt – die Dateien bleiben "
                             f"auf der Platte erhalten", pool_id)

    # ------------------------------------------------------------ Planer
    def scheduler_loop(self):
        last = {}
        # Nach einem Update/Neustart kein Abgleich mehr – nur nach einem unsauberen Ende (Stromausfall, Absturz)
        st = self.state()
        startup_needed = bool(st.get("running"))
        if not st.get("last_full"):
            # erster Start mit Zeitplan: bisher lief täglich ein Abgleich – also nicht sofort einen nachholen
            self.save_state(last_full=int(time.time()), seeded=True)
        self.save_state(running=True)
        if not self.restore_queue() and st.get("last_full") and not startup_needed:
            # Update von einer Version, die ihre Warteschlange noch nicht gesichert hat (oder Datei unlesbar):
            # Was damals offen war, findet der Abgleich im nächsten Zeitfenster – auch wenn gerade viel los ist.
            days = float(self.cfg().get("reconcile_max_days", 7))
            self.save_state(last_full=min(st["last_full"], int(time.time() - days * 86400)))
        if startup_needed:
            self.log_act("info", "RAIDPool wurde nicht sauber beendet – vollständiger Abgleich in 15 Minuten")
        started = time.time()
        while not self.stop.wait(30):
            self.save_queue()
            cfg = self.cfg()
            if not cfg["enabled"] or not self.writable():
                continue
            now = dt.datetime.now()
            hm = now.strftime("%H:%M")
            day = now.strftime("%Y-%m-%d")
            busy = self.job and self.job.get("running")
            try:
                age = time.time() - (self.state().get("last_full") or 0)
                in_window = _in_window(hm, cfg.get("reconcile_from", "03:00"), cfg.get("reconcile_to", "06:00"))
                due_min = age >= float(cfg.get("reconcile_min_days", 1)) * 86400 - 3 * 3600
                overdue = age >= float(cfg.get("reconcile_max_days", 7)) * 86400
                if startup_needed and not busy and time.time() - started > 900:
                    startup_needed = False
                    self.start_job("abgleich", full=True)
                elif not busy and in_window and ((due_min and self.idle()) or overdue):
                    # im Zeitfenster: wenn nichts los ist – spätestens nach reconcile_max_days auch sonst
                    self.log_act("info", "Vollständiger Abgleich im Zeitfenster" + ("" if self.idle() else " (überfällig)"))
                    self.start_job("abgleich", full=True)
                elif not busy and age >= (float(cfg.get("reconcile_max_days", 7)) + 1) * 86400 and self.idle() \
                        and time.time() - started > 900:
                    # Zeitfenster seit Tagen verpasst (z. B. Server nachts aus): beim nächsten ruhigen Moment
                    self.start_job("abgleich", full=True)
                elif cfg["balance_enabled"] and hm == cfg["balance_time"] and last.get("balance") != day and not busy:
                    last["balance"] = day
                    self.start_job("balance")
            except ValueError:
                pass

    # ------------------------------------------------------------ Zustand (letzter Abgleich, sauberes Ende)
    def _state_path(self):
        from . import config  # noqa: PLC0415
        return os.path.join(config.DATA_DIR, "replication_state.json")

    def state(self):
        try:
            with open(self._state_path(), encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {}

    def save_state(self, **kv):
        st = self.state(); st.update(kv)
        try:
            tmp = self._state_path() + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(st, fh)
            os.replace(tmp, self._state_path())
        except OSError as err:
            log.warning("Zustand der Duplizierung nicht gespeichert: %s", err)

    def mark_clean(self):
        """Beim regulären Beenden (Update, Neustart): kein Abgleich beim nächsten Start nötig –
        außer die Warteschlange ließ sich nicht sichern."""
        if self.save_queue(force=True):
            self.save_state(running=False)

    # ------------------------------------------------------------ Warteschlange über Neustarts hinweg
    def _queue_path(self):
        from . import config  # noqa: PLC0415
        return os.path.join(config.DATA_DIR, "replication_queue.json")

    def save_queue(self, force=False):
        """Offene Aufträge sichern (Sofortkopien aus dem Cache findet instant_sweep selbst wieder): beim Beenden sofort, sonst nur bei Änderungen und höchstens einmal pro
        Minute (bei sehr langer Liste alle 5 Minuten). False = Schreiben fehlgeschlagen."""
        with self.queue_lock:
            if not self.queue_loaded:
                return True          # noch nichts eingelesen: die vorhandene Datei gilt weiter
            with self.lock:
                files = {**self.working, **self.queue}
                data = {"version": 1, "files": [[p, r, v[1]] for (p, r), v in sorted(files.items(), key=lambda kv: kv[0])],
                        "renames": sorted({(r[0], r[1], r[2]) for r in self.renaming + self.rename_fix})}
            old, when = self.queue_saved
            if not force and time.time() - when < (300 if len(files) > 20000 else 60):
                return True
            text = json.dumps(data, ensure_ascii=True)
            if text == old:
                return True
            try:
                tmp = self._queue_path() + ".tmp"
                with open(tmp, "w", encoding="utf-8") as fh:
                    fh.write(text)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp, self._queue_path())
            except OSError as err:
                log.warning("Warteschlange der Duplizierung nicht gesichert: %s", err)
                return False
            self.queue_saved = (text, time.time())
            return True

    def restore_queue(self):
        """Offene Aufträge vom letzten Lauf übernehmen. False = keine (lesbare) Sicherung vorhanden."""
        found = None
        try:
            with open(self._queue_path(), encoding="utf-8") as fh:
                data = json.load(fh)
            found = ([(p, r, m if isinstance(m, str) else None) for p, r, m in data["files"]
                      if isinstance(p, str) and isinstance(r, str)],
                     [(p, a, b) for p, a, b in data.get("renames") or [] if all(isinstance(x, str) for x in (p, a, b))])
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as err:
            log.warning("Warteschlange der Duplizierung nicht lesbar: %s", err)
        if found:
            due = time.time() + 60
            with self.lock:
                for p, r, m in found[0]:
                    if (p, r) not in self.queue and (p, r) not in self.working:
                        self.queue[(p, r)] = [due, m]
                        self.restored.add((p, r))
                known = {(r[0], r[1], r[2]) for r in self.rename_fix}
                self.rename_fix += [(*r, due) for r in found[1] if r not in known]
            if found[0]:
                self.log_act("info", f"{len(found[0])} offene Datei(en) aus der Zeit vor dem Neustart übernommen")
        self.queue_loaded = True
        return found is not None

    def _check_restored(self, pool, rel, master):
        """(bereit, Vorlage) für einen übernommenen Eintrag. Wartet auf Platten, die noch fehlen. Die gemerkte
        Vorlage gilt nur, wenn sie wirklich zuletzt geändert wurde – sonst entscheidet die übliche Regel."""
        changed, missing = {}, False
        for uuid, branch, ok in self.pools.branches(pool):
            if not ok:
                missing = True
                continue
            try:
                changed[uuid] = os.stat(os.path.join(branch, rel)).st_ctime_ns
            except OSError:
                pass
        if missing and (not changed or time.time() - self.started < 3600):
            return False, master
        return True, master if master in changed and changed[master] == max(changed.values()) else None

    def idle(self):
        """Gerade nichts los? Keine Kopiervorgänge, Mover aus, Warteschlange leer, 10 Minuten keine Änderungen."""
        if self.copy_active() or self.mover_active():
            return False
        with self.lock:
            if len(self.queue) > 20:
                return False
        a = getattr(self, "audit", None)
        if a is not None and any(time.time() - (r.get("t") or 0) < 600 for r in list(a.recent)[:10]):
            return False
        return True

    def _watch_view(self):
        w = dict(self.watch)
        a = getattr(self, "audit", None)
        w["smb"] = bool(a and a.active)
        if w["smb"] and w.get("error") and "begrenzt" in w["error"]:
            # Änderungen über die Freigaben meldet Samba vollständig – Ordner-Grenze betrifft nur andere Wege
            w["error"] = None
        return w

    def _guard_hit(self, pool):
        """Platz-Sicherung hat eine Kopie verhindert – einmal pro Stunde melden."""
        now = time.time()
        last = self.__dict__.setdefault("_guard_t", {})
        if now - last.get(pool["id"], 0) < 3600:
            return
        last[pool["id"]] = now
        pct = self.pools.guard_pct()
        self.log_act("info", f"Pool über {pct} % belegt – neue Kopien werden erst wieder angelegt, wenn Platz frei ist", pool["id"])
        if getattr(self, "health", None):
            self.health.notify("Pool fast voll", f"Pool **{pool['name']}** ist über {pct} % belegt. Damit er nicht vollläuft, legt "
                               "RAIDPool vorerst keine zusätzlichen Kopien an. Platz schaffen oder eine Platte ergänzen.",
                               nid=f"guard_{pool['id']}")

    def status(self):
        job = dict(self.job) if self.job else None
        if job:
            job.pop("kw", None)
        with self.lock:
            qlen = len(self.queue)
        return {"config": self.cfg(), "read_only": self.options["read_only"], "queue": qlen,
                "paused": self.paused_reason,
                "current": self.current, "job": job, "watch": self._watch_view(), "stats": self.stats,
                "last_full": None if self.state().get("seeded") else self.state().get("last_full"),
                "trim": [dict(v) for v in getattr(self, "trim_jobs", {}).values()
                         if v.get("running") or time.time() - v.get("finished", 0) < 3600],
                "activity": list(self.activity)[:60]}
