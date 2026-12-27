"""SSD-Schreib-Cache für Pools.

Aufbau mit Cache:
    Pool (SMB, …)  =  mergerfs [ Cache-Ordner (SSD) , Basis-Pool ]   – neue Dateien landen zuerst auf der SSD
    Basis-Pool     =  mergerfs [ Platte 1 , Platte 2 , … ]            – wie ohne Cache
Der Mover verschiebt Dateien aus dem Cache auf den Basis-Pool (dort verteilt mergerfs sie auf die Platten
und die Duplizierung erstellt die Kopien). Der Cache zählt nicht zum Pool-Speicher.

Sofortkopie: Sobald eine Datei im Cache fertig geschrieben ist, bekommt sie sofort eine (geprüfte) Kopie auf
einer Festplatte. Damit liegt keine Datei länger als die Kopierzeit nur einmal (auf der SSD) vor. Der Mover
schreibt später nur noch die fehlenden Kopien und entfernt die Datei vom Cache.

Lese-Cache (optional): Dateien, die wiederholt über SMB gelesen werden, bekommen eine zusätzliche Kopie auf
der SSD. mergerfs liest dann von der SSD (erster Zweig). Die Kopien auf den Platten bleiben unverändert; wird
die Datei geändert, landet die Änderung auf der SSD und der Mover überträgt sie wie eine neue Datei auf alle
Platten. Nicht mehr genutzte Dateien werden einfach von der SSD gelöscht (die Platten haben sie ja).

Cache-Ziel: die System-SSD von Home Assistant (Ordner /data/cache, nicht in HA-Backups) oder eine
eigene SSD/Partition (Ordner RAIDPoolCache/<pool>). Eine SSD kann von mehreren Pools geteilt werden.
"""
import collections
import errno
import fnmatch
import datetime as dt
import json
import logging
import os
import threading
import time

from . import config
from .copyutil import SourceChanged, copy_verified
from .dupes import lower_priority

log = logging.getLogger("nas")

SYSTEM = "system"
SYSTEM_DIR = config.DATA_DIR + "/cache"
CACHE_FOLDER = "RAIDPoolCache"
TMP = ".nas-tmp-"
SCAN_AHEAD = 16              # so viele wartende Dateien sieht ein Mover-Helfer höchstens durch, bis er wartet
DEFAULTS = {
    "enabled": False,
    "target": SYSTEM,          # "system" oder uuid einer Partition
    "max_gb": 50,              # so viel darf der Cache höchstens belegen
    "min_free_gb": 20,         # so viel bleibt auf der SSD immer frei (System-SSD: für HA!)
    "move_after_min": 30,      # Dateien, die so lange nicht geändert wurden, werden verschoben (0 = nur nach Zeit/Füllstand)
    "move_at_pct": 80,         # ab diesem Füllstand des Cache sofort verschieben
    "move_time": "03:30",      # täglich alles verschieben
    "hold_downloads": True,    # Download-/Archivteile auf der SSD halten, Ordner erst verschieben, wenn dort Ruhe ist
    "hold_hours": 24,          # Archive höchstens so lange halten (danach – oder wenn die SSD voll wird – trotzdem)
    "instant_copy": True,      # fertig geschriebene Dateien sofort zusätzlich auf eine Festplatte kopieren
    "instant_wait_min": 30,    # schlafen alle passenden Platten: so lange sammeln, statt sie zu wecken (0 = sofort)
    "read_cache": False,       # oft gelesene Dateien zusätzlich auf der SSD vorhalten
    "read_cache_gb": 20,       # so viel des Cache darf der Lese-Cache höchstens belegen
    "read_cache_hits": 2,      # ab so vielen Lesezugriffen innerhalb von 24 h auf die SSD holen
    "read_cache_days": 14,     # so lange nicht gelesene Dateien wieder von der SSD entfernen
}
class Later:
    """Sofortkopie zurückgestellt (Platten schlafen) – erneut prüfen ab `until`."""

    def __init__(self, until):
        self.until = until


READ_MIN_BYTES = 256 * 1024   # kleinere Dateien liest die Platte ohnehin schnell genug
READ_FILE = config.DATA_DIR + "/readcache.json"

# Teile von Downloads und Archiven – werden meist nach dem Entpacken gelöscht, sollen also nie auf die Platten
HOLD_PATTERNS = ("*.part", "*.rar", "*.r[0-9][0-9]", "*.7z", "*.7z.[0-9][0-9][0-9]", "*.zip", "*.z[0-9][0-9]",
                 "*.[0-9][0-9][0-9]", "*.crdownload", "*.!qb", "*.tmp", "*.temp", "*.download", "*.jdc",
                 "*.part[0-9]*.rar", "*.tar", "*.gz")


def pool_cache_cfg(pool):
    c = dict(DEFAULTS)
    c.update(pool.get("cache") or {})
    return c


def cache_dir(pool):
    c = pool_cache_cfg(pool)
    if c["target"] == SYSTEM:
        return os.path.join(SYSTEM_DIR, pool["id"])
    return os.path.join(config.DISK_MNT, c["target"], CACHE_FOLDER, pool["id"])


def device_root(pool):
    c = pool_cache_cfg(pool)
    return SYSTEM_DIR if c["target"] == SYSTEM else os.path.join(config.DISK_MNT, c["target"])


class CacheManager:
    def __init__(self, options, settings, pools, disks):
        self.options = options
        self.settings = settings
        self.pools = pools
        self.disks = disks
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.on_moved = None     # Rückruf (pool_id, rel) nach dem Verschieben auf die Platten
        self.state = {}            # pool -> Status des Movers
        self.activity = collections.deque(maxlen=50)
        self.paused_reason = None
        self.flush_requests = set()
        self.rep = None
        self.shadows = {}          # (pool, rel) -> (größe, mtime_ns, platte) der Sofortkopie
        self.instant_stats = {}    # pool -> {"files", "bytes", "last"}
        self.waiting = set()       # (pool, rel): Sofortkopie wartet, bis eine Platte läuft
        self.hits = {}             # (pool, rel) -> [Zeitpunkte der Lesezugriffe]
        self.promote_queue = {}    # (pool, rel) -> Zeitpunkt der Anforderung
        self.promoted = {}         # (pool, rel) -> {"size", "mtime_ns", "last"} – Lese-Cache auf der SSD
        self._load_promoted()

    # ------------------------------------------------------------ Einstellungen
    def set_cfg(self, pid, values):
        pool = self.settings.pool(pid)
        if not pool:
            raise ValueError("Pool nicht gefunden")
        old = pool_cache_cfg(pool)
        new = dict(old)
        for k in DEFAULTS:
            if k in values:
                new[k] = values[k]
        if new["enabled"] and self.options["read_only"]:
            raise ValueError("Schreibschutz aktiv – der SSD-Cache braucht Schreibzugriff ('read_only' ausschalten)")
        if new["target"] != SYSTEM:
            disk, part = self.disks.partition(new["target"])
            if not part or not part["mountpoint"]:
                raise ValueError("Die gewählte SSD ist nicht eingehängt")
            if any(m["uuid"] == new["target"] for p in self.settings.data["pools"] for m in p["members"]):
                raise ValueError("Diese Platte gehört zu einem Pool und kann nicht zusätzlich Cache sein")
            if not self.disks.is_writable(new["target"]):
                raise ValueError("Die gewählte SSD ist nur lesend eingebunden")
        new["max_gb"] = max(1, int(new["max_gb"]))
        new["min_free_gb"] = max(1, int(new["min_free_gb"]))
        layout_change = (old["enabled"], old["target"]) != (new["enabled"], new["target"])
        if layout_change and old["enabled"]:
            # vorher alles aus dem alten Cache auf die Platten verschieben
            self.flush(pool, wait=True)
            if self.used(pool)["files"]:
                raise RuntimeError("Der Cache konnte nicht vollständig geleert werden (Dateien in Benutzung?) – "
                                   "bitte später erneut versuchen")
        with self.settings.lock:
            pool["cache"] = new
            self.settings.save()
        if new["enabled"]:
            os.makedirs(cache_dir(pool), exist_ok=True)
        if layout_change:
            self.pools.remount(pool)          # SMB-Verbindungen zu diesem Pool werden kurz unterbrochen
        return new

    def targets(self):
        """Mögliche Cache-Ziele: System-SSD und eingehängte, freie Platten (SSDs zuerst)."""
        used = {m["uuid"] for p in self.settings.data["pools"] for m in p["members"]}
        res = []
        try:
            st = os.statvfs(config.DATA_DIR)
            res.append({"id": SYSTEM, "name": "System-SSD von Home Assistant", "ssd": True,
                        "free": st.f_bavail * st.f_frsize, "total": st.f_blocks * st.f_frsize})
        except OSError:
            pass
        for d in self.disks.disks:
            if d["system"] or d.get("network") or d.get("raid_member"):
                continue
            for p in d["partitions"]:
                if p["mountpoint"] and p["uuid"] not in used and p.get("usage"):
                    res.append({"id": p["uuid"], "name": f"{d['model'] or d['name']} · {p['label'] or p['name']}",
                                "ssd": not d.get("rotational", True), "free": p["usage"]["free"],
                                "total": p["usage"]["total"], "writable": self.disks.is_writable(p["uuid"])})
        res[1:] = sorted(res[1:], key=lambda x: (not x["ssd"], x["name"]))
        return res

    def active(self, pool):
        c = pool_cache_cfg(pool)
        if not c["enabled"] or self.options["read_only"]:
            return False
        if c["target"] != SYSTEM:
            _, part = self.disks.partition(c["target"])
            if not part or not part["mountpoint"] or not self.disks.is_writable(c["target"]):
                return False
        return True

    # ------------------------------------------------------------ Belegung
    def used(self, pool):
        d = cache_dir(pool)
        size = files = 0
        oldest = None
        for root, dirs, names in os.walk(d):
            for n in names:
                if n.startswith(TMP):
                    continue
                try:
                    st = os.stat(os.path.join(root, n))
                except OSError:
                    continue
                size += st.st_size
                files += 1
                oldest = st.st_mtime if oldest is None else min(oldest, st.st_mtime)
        try:
            st = os.statvfs(device_root(pool) if os.path.isdir(device_root(pool)) else config.DATA_DIR)
            free, total = st.f_bavail * st.f_frsize, st.f_blocks * st.f_frsize
        except OSError:
            free = total = 0
        return {"bytes": size, "files": files, "oldest": int(oldest) if oldest else None,
                "device_free": free, "device_total": total}

    # ------------------------------------------------------------ Lese-Cache
    def _load_promoted(self):
        try:
            with open(READ_FILE, encoding="utf-8") as fh:
                data = json.load(fh)
            self.promoted = {(e["pool"], e["path"]): {"size": e["size"], "mtime_ns": e["mtime_ns"], "last": e["last"]}
                             for e in data}
        except (OSError, ValueError, KeyError, TypeError):
            self.promoted = {}

    def _save_promoted(self):
        try:
            tmp = READ_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump([dict(v, pool=k[0], path=k[1]) for k, v in self.promoted.items()], fh)
            os.replace(tmp, READ_FILE)
        except OSError as err:
            log.debug("Lese-Cache speichern: %s", err)

    def promoted_unchanged(self, pool, rel, st=None):
        e = self.promoted.get((pool["id"], rel))
        if not e:
            return False
        if st is None:
            try:
                st = os.stat(os.path.join(cache_dir(pool), rel))
            except OSError:
                return False
        return (st.st_size, st.st_mtime_ns) == (e["size"], e["mtime_ns"])

    def note_read(self, pool, rel, size):
        """Samba meldet: Datei wurde (nur) gelesen und geschlossen."""
        c = pool_cache_cfg(pool)
        if not c.get("read_cache") or not self.active(pool) or os.path.basename(rel).startswith(TMP):
            return
        key = (pool["id"], rel)
        now = time.time()
        if key in self.promoted:
            self.promoted[key]["last"] = int(now)
            return
        if size is None or size < READ_MIN_BYTES or size > c["read_cache_gb"] * 1e9 / 4:
            return
        lst = [t for t in self.hits.get(key, []) if now - t < 86400] + [now]
        self.hits[key] = lst
        if len(self.hits) > 20000:      # Speicher begrenzen: älteste Einträge vergessen
            for k in sorted(self.hits, key=lambda k: self.hits[k][-1])[:5000]:
                self.hits.pop(k, None)
        if len(lst) >= max(1, int(c.get("read_cache_hits", 2))):
            self.promote_queue[key] = now
            self.hits.pop(key, None)

    def _read_bytes(self, pid):
        return sum(e["size"] for (p, _), e in self.promoted.items() if p == pid)

    def evict(self, pool, need=0, everything=False):
        """Lese-Cache verkleinern: unveränderte Dateien von der SSD löschen (älteste Nutzung zuerst)."""
        c = pool_cache_cfg(pool)
        pid = pool["id"]
        budget = c.get("read_cache_gb", 20) * 1e9
        now = time.time()
        entries = sorted(((k, e) for k, e in self.promoted.items() if k[0] == pid), key=lambda x: x[1]["last"])
        used = sum(e["size"] for _, e in entries)
        removed = 0
        changed = False
        for (p, rel), e in entries:
            stale = now - e["last"] > c.get("read_cache_days", 14) * 86400
            if not (everything or stale or used + need > budget):
                continue
            path = os.path.join(cache_dir(pool), rel)
            try:
                st = os.stat(path)
            except OSError:
                self.promoted.pop((p, rel), None)        # gelöscht oder umbenannt
                changed = True
                used -= e["size"]
                continue
            if (st.st_size, st.st_mtime_ns) != (e["size"], e["mtime_ns"]):
                self.promoted.pop((p, rel), None)        # geändert -> normale Cache-Datei, der Mover übernimmt
                changed = True
                used -= e["size"]
                continue
            # nur löschen, wenn die Platten die Datei wirklich haben
            if not any(os.path.isfile(os.path.join(m["branch"], rel)) and
                       os.stat(os.path.join(m["branch"], rel)).st_size == st.st_size
                       for m in (self.rep.members(pool) if self.rep else [])):
                self.promoted.pop((p, rel), None)
                changed = True
                continue
            try:
                os.remove(path)
            except OSError:
                continue
            self.promoted.pop((p, rel), None)
            changed = True
            used -= e["size"]
            removed += 1
        if changed:
            self._save_promoted()
        return removed

    def promote(self, pool, rel):
        """Datei von den Platten zusätzlich auf die SSD holen (geprüft)."""
        c = pool_cache_cfg(pool)
        if not c.get("read_cache") or not self.active(pool):
            return False
        dst = os.path.join(cache_dir(pool), rel)
        if os.path.exists(dst):
            return False
        src = None
        rep = self.rep
        members = rep.members(pool) if rep else []
        order = self.pools.order.get(pool["id"])
        order = list(order) if isinstance(order, tuple) else []
        members.sort(key=lambda m: order.index(m["uuid"]) if m["uuid"] in order else len(order))
        for m in members:                       # dieselbe Kopie, die mergerfs lesen würde
            p = os.path.join(m["branch"], rel)
            if os.path.isfile(p):
                src = p
                break
        if not src:
            return False
        size = os.stat(src).st_size
        dev = self.used(pool)
        if dev["device_free"] - size < c["min_free_gb"] * 1e9 * 1.5 or dev["bytes"] + size > c["max_gb"] * 1e9 * 0.9:
            self.evict(pool, need=size)
            dev = self.used(pool)
            if dev["device_free"] - size < c["min_free_gb"] * 1e9 * 1.5 or dev["bytes"] + size > c["max_gb"] * 1e9 * 0.9:
                return False
        if self._read_bytes(pool["id"]) + size > c["read_cache_gb"] * 1e9:
            self.evict(pool, need=size)
            if self._read_bytes(pool["id"]) + size > c["read_cache_gb"] * 1e9:
                return False
        st, _ = copy_verified(src, [dst], stop=self.stop, verify=self._verify_opts())
        dst_st = os.stat(dst)
        self.promoted[(pool["id"], rel)] = {"size": dst_st.st_size, "mtime_ns": dst_st.st_mtime_ns, "last": int(time.time())}
        self._save_promoted()
        log.info("Lese-Cache %s: %s auf die SSD geholt", pool["id"], rel)
        return True

    def process_reads(self, pool):
        c = pool_cache_cfg(pool)
        pid = pool["id"]
        if not c.get("read_cache") or not self.active(pool):
            if any(k[0] == pid for k in self.promoted):
                self.evict(pool, everything=True)         # Lese-Cache ausgeschaltet
            for k in [k for k in self.promote_queue if k[0] == pid]:
                self.promote_queue.pop(k, None)
            return
        self.evict(pool)                                    # Abgelaufenes aufräumen
        moved = 0
        for key in sorted((k for k in self.promote_queue if k[0] == pid), key=self.promote_queue.get)[:20]:
            self.promote_queue.pop(key, None)
            if self.stop.is_set() or self.paused_reason:
                break
            try:
                if self.promote(pool, key[1]):
                    moved += 1
            except (OSError, InterruptedError) as err:
                log.info("Lese-Cache: %s nicht geholt: %s", key[1], err)
        return moved

    def read_status(self, pool):
        pid = pool["id"]
        n = sum(1 for k in self.promoted if k[0] == pid)
        return {"files": n, "bytes": self._read_bytes(pid)}

    def _waiting_count(self, pool):
        pid = pool["id"]
        for k in [k for k in self.waiting if k[0] == pid and self.vanished(pool, k[1])]:
            self.waiting.discard(k)            # inzwischen gelöscht oder verschoben
        return sum(1 for k in self.waiting if k[0] == pid)

    def vanished(self, pool, rel):
        """Cache-Datei gibt es nicht mehr (inzwischen gelöscht oder umbenannt)."""
        return not os.path.lexists(os.path.join(cache_dir(pool), rel))

    def _log_skip(self, pool, rel, err):
        # Gelöschte/umbenannte Dateien (z. B. rotierende Logs, Temp-Dateien von Backups) und Dateien, die gerade
        # noch geschrieben werden, sind normal – nur echte Fehler gehören ins Log
        if isinstance(err, SourceChanged) or (err.errno == errno.ENOENT and self.vanished(pool, rel)):
            log.debug("Cache: %s übersprungen: %s", rel, err)
        else:
            log.info("Cache: %s nicht verschoben: %s", rel, err)

    # ------------------------------------------------------------ Sofortkopie
    @staticmethod
    def _is_hold(rel):
        name = os.path.basename(rel).lower()
        return any(fnmatch.fnmatch(name, pat) for pat in HOLD_PATTERNS)

    def _verify_opts(self):
        rep = self.rep
        return bool(rep.cfg().get("verify_copies", True)) if rep else True

    def _record(self, pool, rel, targets, digest):
        scrub = getattr(self.rep, "scrub", None) if self.rep else None
        if scrub is None:
            return
        for m in targets:
            try:
                st = os.stat(os.path.join(m["branch"], rel))
                scrub.record_copy(pool["id"], rel, [(m["uuid"], st)], digest)
            except Exception as err:  # noqa: BLE001
                log.debug("Prüfsumme speichern: %s", err)

    def shadow_ok(self, pool, rel, st, m):
        """Hat Platte m bereits eine Sofortkopie genau dieses Standes der Cache-Datei?"""
        sh = self.shadows.get((pool["id"], rel))
        if not sh or sh[:2] != (st.st_size, st.st_mtime_ns) or sh[2] != m["uuid"]:
            return False
        try:
            return os.stat(os.path.join(m["branch"], rel)).st_size == st.st_size
        except OSError:
            return False

    def instant_copy(self, pool, rel):
        """Fertig geschriebene Cache-Datei sofort (geprüft) auf eine Festplatte kopieren."""
        c = pool_cache_cfg(pool)
        rep = self.rep
        if not rep or not c.get("instant_copy", True) or not self.active(pool) or self.paused_reason:
            return None
        src = os.path.join(cache_dir(pool), rel)
        if os.path.basename(rel).startswith(TMP) or not os.path.isfile(src):
            return None
        if c.get("hold_downloads", True) and self._is_hold(rel):
            return None          # Download-/Archivteile werden meist gleich wieder gelöscht
        st = os.stat(src)
        if self.promoted_unchanged(pool, rel, st):
            return None          # Lese-Cache: die Platten haben genau diesen Stand
        members = [m for m in rep.members(pool) if m["writable"]]
        if not members:
            return None
        have = []
        for m in members:
            try:
                have.append((os.stat(os.path.join(m["branch"], rel)), m))
            except OSError:
                pass
        if any(self.shadow_ok(pool, rel, st, m) for _, m in have):
            self.waiting.discard((pool["id"], rel))
            return None
        # Schlafende Platten nicht für jede Datei wecken: auf eine laufende Platte kopieren, sonst sammeln –
        # spätestens nach instant_wait_min wird trotzdem kopiert (kurzlebige Dateien sind bis dahin meist weg)
        now = time.time()
        wait = max(0, int(c.get("instant_wait_min", 30))) * 60
        deadline = max(st.st_mtime, st.st_ctime) + wait
        force = wait == 0 or now >= deadline

        def awake(m):
            try:
                return self.pools.disk_awake(m["uuid"])
            except Exception:  # noqa: BLE001
                return True
        if have:
            target = max(have, key=lambda x: x[0].st_mtime_ns)[1]     # vorhandene Kopie aktualisieren
            if not force and not awake(target):
                self.waiting.add((pool["id"], rel))
                return Later(min(deadline, now + 60))
        else:
            reserve = rep.cfg().get("min_free_gb", 20) * 1e9
            cands = [m for m in members if m["free"] - st.st_size > reserve]
            if not cands:
                log.info("Sofortkopie: keine Platte mit genug Platz für %s", rel)
                return None
            running = [m for m in cands if awake(m)]
            if running:
                target = max(running, key=lambda m: m["free"])
            elif force:
                target = max(cands, key=lambda m: m["free"])
            else:
                self.waiting.add((pool["id"], rel))
                return Later(min(deadline, now + 60))
        dst = os.path.join(target["branch"], rel)
        st_src, digest = copy_verified(src, [dst], stop=self.stop, verify=self._verify_opts())
        try:
            rep._ignore_path(dst, 60)   # noqa: SLF001
        except Exception:  # noqa: BLE001
            pass
        self.waiting.discard((pool["id"], rel))
        if not os.path.exists(src):
            # während des Kopierens gelöscht -> Kopie nicht stehen lassen
            try:
                os.remove(dst)
            except OSError:
                pass
            return None
        self.shadows[(pool["id"], rel)] = (st_src.st_size, st_src.st_mtime_ns, target["uuid"])
        s = self.instant_stats.setdefault(pool["id"], {"files": 0, "bytes": 0, "last": None})
        s["files"] += 1
        s["bytes"] += st_src.st_size
        s["last"] = int(time.time())
        self._record(pool, rel, [target], digest)
        return target["uuid"]

    def instant_sweep(self, pool):
        """Fängt Verpasstes ab (z. B. nach einem Neustart): Cache-Dateien ohne Kopie auf einer Festplatte."""
        c = pool_cache_cfg(pool)
        rep = self.rep
        if not rep or not c.get("instant_copy", True) or not self.active(pool):
            return 0
        root = cache_dir(pool)
        members = [m for m in rep.members(pool) if m["writable"]]
        if not members or not os.path.isdir(root):
            return 0
        open_files = None
        now = time.time()
        n = 0
        for r, _, names in os.walk(root):
            for name in names:
                if name.startswith(TMP):
                    continue
                p = os.path.join(r, name)
                rel = os.path.relpath(p, root)
                if c.get("hold_downloads", True) and self._is_hold(rel):
                    continue
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                if now - max(st.st_mtime, st.st_ctime) < 10 or self.promoted_unchanged(pool, rel, st):
                    continue
                ok = False
                for m in members:
                    if self.shadow_ok(pool, rel, st, m):
                        ok = True
                        break
                    try:
                        hs = os.stat(os.path.join(m["branch"], rel))
                    except OSError:
                        continue
                    if hs.st_size == st.st_size and abs(hs.st_mtime_ns - st.st_mtime_ns) < 2_000_000_000:
                        # Kopie vom selben Stand (z. B. vor einem Neustart angelegt)
                        self.shadows[(pool["id"], rel)] = (st.st_size, st.st_mtime_ns, m["uuid"])
                        ok = True
                        break
                if ok:
                    continue
                if open_files is None:
                    open_files = self._open_files()
                if p in open_files:
                    continue
                rep.enqueue_instant(pool["id"], rel)
                n += 1
        return n

    # ------------------------------------------------------------ Mover
    @staticmethod
    def _open_files():
        """Pfade, die gerade von Samba (oder anderen Prozessen im Container) geöffnet sind."""
        res = set()
        for pid in os.listdir("/proc"):
            if not pid.isdigit():
                continue
            fd_dir = f"/proc/{pid}/fd"
            try:
                for fd in os.listdir(fd_dir):
                    try:
                        res.add(os.readlink(os.path.join(fd_dir, fd)))
                    except OSError:
                        pass
            except OSError:
                pass
        return res

    # ------------------------------------------------------------ Paralleles Verschieben
    def _move_parallel(self, pool, todo, members, st):
        """Mehrere Dateien gleichzeitig auf verschiedene Platten schreiben. Jede Datei wird direkt in
        der Soll-Anzahl Kopien auf die Platten geschrieben (einmal von der SSD lesen, auf 1–3 Platten
        gleichzeitig schreiben). Eine Platte bearbeitet immer nur eine Datei – so arbeiten alle
        Platten parallel, statt dass sich mehrere Kopien auf einer Platte gegenseitig ausbremsen."""
        rep = self.rep
        min_free = rep.cfg().get("min_free_gb", 20) * 1e9
        busy = set()
        cond = threading.Condition()
        jobs = list(todo)
        workers = max(1, min(len(members), 4))

        def pick(rel, size):
            """Zielplatten wählen (unter cond). None = gerade keine frei, [] = unmöglich."""
            t = max(1, min(rep._target(pool, rel), len(members)))
            have = [m for m in members if os.path.exists(os.path.join(m["branch"], rel))]
            rest = sorted((m for m in members if m not in have), key=lambda m: -m["free"])
            chosen = list(have[:t])
            for m in rest:
                if len(chosen) >= t:
                    break
                if m["free"] - size > min_free:
                    chosen.append(m)
            if not chosen:
                return []
            if any(m["uuid"] in busy for m in chosen):
                # andere freie Platten mit genug Platz bevorzugen
                alt = list(have[:t]) + [m for m in rest if m["uuid"] not in busy and m["free"] - size > min_free]
                alt = alt[:len(chosen)]
                if len(alt) == len(chosen) and not any(m["uuid"] in busy for m in alt):
                    return alt
                return None
            return chosen

        def worker():
            while not self.stop.is_set() and not self.paused_reason:
                with cond:
                    item, targets = None, None
                    while jobs and item is None:
                        # Nur die nächsten Dateien ansehen: pick() fragt jede Platte ab. Sind gerade zu wenige
                        # Platten frei, liefe sonst jeder wartende Helfer die ganze Liste durch und hielte
                        # dabei die anderen auf – bei vielen tausend Dateien stand der Mover fast still.
                        for i, (rel, size) in enumerate(jobs[:SCAN_AHEAD]):
                            tg = pick(rel, size)
                            if tg == []:
                                jobs.pop(i)
                                log.info("Cache: kein Platz für %s", rel)
                                break
                            if tg:
                                item, targets = jobs.pop(i), tg
                                break
                        else:
                            if not cond.wait(5):
                                continue
                    if item is None:
                        return
                    for m in targets:
                        busy.add(m["uuid"])
                    st["active"].append(item[0])
                    st["current"] = item[0]
                try:
                    self._move_multi(pool, item[0], targets)
                    with cond:
                        st["done"] += 1
                        st["moved_bytes"] += item[1]
                        for m in targets:
                            m["free"] -= item[1]
                except InterruptedError:
                    return
                except OSError as err:
                    self._log_skip(pool, item[0], err)
                finally:
                    with cond:
                        for m in targets:
                            busy.discard(m["uuid"])
                        if item[0] in st["active"]:
                            st["active"].remove(item[0])
                        cond.notify_all()

        threads = [threading.Thread(target=worker, daemon=True, name=f"mover-{i}") for i in range(workers)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

    def _move_multi(self, pool, rel, targets):
        """Datei in Soll-Anzahl auf die Platten schreiben (einmal lesen, alle Ziele gleichzeitig), prüfen,
        dann vom Cache löschen. Ziele mit einer passenden Sofortkopie werden nicht noch einmal geschrieben."""
        src = os.path.join(cache_dir(pool), rel)
        st = os.stat(src)
        todo = [m for m in targets if not self.shadow_ok(pool, rel, st, m)]
        digest = None
        if todo:
            st, digest = copy_verified(src, [os.path.join(m["branch"], rel) for m in todo], stop=self.stop,
                                       verify=self._verify_opts())
            for m in todo:
                try:
                    self.rep._ignore_path(os.path.join(m["branch"], rel), 60)   # noqa: SLF001
                except Exception:  # noqa: BLE001
                    pass
            self._record(pool, rel, todo, digest)
        else:
            st2 = os.stat(src)
            if (st2.st_size, st2.st_mtime_ns) != (st.st_size, st.st_mtime_ns):
                raise SourceChanged(src)
        os.remove(src)
        self.shadows.pop((pool["id"], rel), None)
        self.waiting.discard((pool["id"], rel))
        if self.on_moved:
            try:
                self.on_moved(pool["id"], rel)
            except Exception:  # noqa: BLE001
                pass
        return st.st_size

    def _move_one(self, pool, rel, base):
        src = os.path.join(cache_dir(pool), rel)
        st, _ = copy_verified(src, [os.path.join(base, rel)], stop=self.stop, verify=self._verify_opts())
        os.remove(src)
        self.shadows.pop((pool["id"], rel), None)
        if self.on_moved:
            try:
                self.on_moved(pool["id"], rel)
            except Exception:  # noqa: BLE001
                pass
        return st.st_size

    def move(self, pool, mode="auto"):
        """mode: auto (nach Alter/Füllstand), all (alles, z. B. nachts oder „Jetzt verschieben“)."""
        pid = pool["id"]
        c = pool_cache_cfg(pool)
        root = cache_dir(pool)
        base = self.pools.base_mountpoint(pool)
        if not os.path.isdir(root) or not self.pools.is_mounted(pool):
            return
        st = self.state.setdefault(pid, {})
        files = []
        hold = c.get("hold_downloads", True)
        dir_age = {}
        now0 = time.time()
        for r, _, names in os.walk(root):
            if hold:
                # Ordner gilt als „in Arbeit“, solange darin Dateien angelegt/umbenannt/gelöscht werden
                # (z. B. Download läuft oder JDownloader entpackt gerade)
                try:
                    dir_age[r] = now0 - os.stat(r).st_mtime
                except OSError:
                    dir_age[r] = 0
            for n in names:
                if n.startswith(TMP):
                    continue
                p = os.path.join(r, n)
                try:
                    s = os.stat(p)
                except OSError:
                    continue
                rel_p = os.path.relpath(p, root)
                if (pid, rel_p) in self.promoted:
                    if self.promoted_unchanged(pool, rel_p, s):
                        continue                   # Lese-Cache: bleibt, bis er verdrängt wird
                    self.promoted.pop((pid, rel_p), None)   # geändert -> wie eine neue Datei verschieben
                    self._save_promoted()
                files.append((max(s.st_mtime, s.st_ctime), s.st_size, rel_p))
        if not files:
            st.update(running=False)
            return
        files.sort()                       # älteste zuerst
        now = time.time()
        total = sum(f[1] for f in files)
        limit = c["max_gb"] * 1e9
        dev = self.used(pool)
        pressure = total > limit * c["move_at_pct"] / 100 or dev["device_free"] < c["min_free_gb"] * 1e9 * 1.2
        if pressure and any(k[0] == pid for k in self.promoted):
            # Schreib-Cache hat Vorrang: Lese-Cache vollständig freigeben (die Platten haben die Dateien)
            self.evict(pool, everything=True)
            dev = self.used(pool)
        target_bytes = limit * 0.5 if pressure else 0
        todo = []
        remaining = total
        quiet = max(c["move_after_min"], 5) * 60
        held = []
        for age_ts, size, rel in files:
            age = now - age_ts
            if age < 60:
                continue                   # gerade erst geschrieben
            if hold and mode != "all":
                name = os.path.basename(rel).lower()
                if any(fnmatch.fnmatch(name, pat) for pat in HOLD_PATTERNS) and age < c.get("hold_hours", 24) * 3600:
                    held.append((rel, size))       # Archivteil: bleibt, außer die SSD wird voll
                    continue
                if dir_age.get(os.path.join(root, os.path.dirname(rel)).rstrip("/"), quiet) < quiet and not pressure:
                    continue                       # im Ordner tut sich noch etwas (Download/Entpacken)
            if mode == "all" or (c["move_after_min"] and age >= c["move_after_min"] * 60) or \
                    (pressure and remaining > target_bytes):
                todo.append((rel, size))
                remaining -= size
        if pressure and remaining > target_bytes:
            # SSD wird voll: dann auch Archivteile verschieben (älteste zuerst)
            for rel, size in held:
                if remaining <= target_bytes:
                    break
                todo.append((rel, size))
                remaining -= size
        if not todo:
            return
        open_files = self._open_files()
        todo = [(rel, size) for rel, size in todo if os.path.join(root, rel) not in open_files]
        st.update(running=True, started=int(time.time()), total=len(todo), done=0, moved_bytes=0,
                  current=None, active=[])
        rep = getattr(self, "rep", None)
        members = [m for m in rep.members(pool) if m["writable"]] if rep else []
        if len(members) >= 1:
            self._move_parallel(pool, todo, members, st)
        else:
            for rel, size in todo:
                if self.stop.is_set() or self.paused_reason:
                    break
                try:
                    st["current"] = rel
                    self._move_one(pool, rel, base)
                    st["done"] += 1
                    st["moved_bytes"] += size
                except InterruptedError:
                    break
                except OSError as err:
                    self._log_skip(pool, rel, err)
        # leere Ordner im Cache aufräumen
        for r, dirs, names in os.walk(root, topdown=False):
            if r != root and not os.listdir(r):
                try:
                    os.rmdir(r)
                except OSError:
                    pass
        st.update(running=False, last=int(time.time()), current=None)
        if st["done"]:
            self.activity.appendleft({"t": int(time.time()), "pool": pid, "files": st["done"], "bytes": st["moved_bytes"]})
            log.info("Cache %s: %d Dateien (%d MB) auf die Platten verschoben", pid, st["done"], st["moved_bytes"] // 1_000_000)

    def flush(self, pool, wait=False):
        if wait:
            self.evict(pool, everything=True)     # Lese-Cache: die Platten haben diese Dateien bereits
            self.move(pool, mode="all")
        else:
            self.flush_requests.add(pool["id"])

    def loop(self):
        lower_priority()
        last_day = {}
        last_sweep = 0
        while not self.stop.wait(30):
            if not self.paused_reason and time.time() - last_sweep > 300:
                last_sweep = time.time()
                for pool in list(self.settings.data["pools"]):
                    try:
                        self.instant_sweep(pool)
                    except Exception:  # noqa: BLE001
                        log.exception("Sofortkopie-Abgleich %s", pool["id"])
            if self.paused_reason:
                continue
            now = dt.datetime.now()
            for pool in list(self.settings.data["pools"]):
                if not self.active(pool):
                    continue
                c = pool_cache_cfg(pool)
                try:
                    self.process_reads(pool)
                except Exception:  # noqa: BLE001
                    log.exception("Lese-Cache %s", pool["id"])
                try:
                    if pool["id"] in self.flush_requests:
                        self.flush_requests.discard(pool["id"])
                        self.move(pool, mode="all")
                    elif now.strftime("%H:%M") == c["move_time"] and last_day.get(pool["id"]) != now.date():
                        last_day[pool["id"]] = now.date()
                        self.move(pool, mode="all")
                    else:
                        self.move(pool, mode="auto")
                except Exception:  # noqa: BLE001
                    log.exception("Cache-Mover %s", pool["id"])

    def write_state(self, pool):
        """Kurzauskunft fürs Schreiben (Übertragungs-Anzeige): wohin gehen neue Dateien gerade?
        SSD-Zwischenspeicher, oder – weil dort weniger als die Reserve frei ist – direkt auf die Platten."""
        c = pool_cache_cfg(pool)
        if not c["enabled"] or not self.active(pool):
            return {"cache": False}
        pid = pool["id"]
        now = time.time()
        memo = getattr(self, "_ws_memo", None)
        if memo is None:
            memo = self._ws_memo = {}
        hit = memo.get(pid)
        if hit and now - hit[0] < 15:
            used = hit[1]
        else:
            used = self.used(pool)
            memo[pid] = (now, used)
        try:
            st = os.statvfs(device_root(pool) if os.path.isdir(device_root(pool)) else config.DATA_DIR)
            free = st.f_bavail * st.f_frsize     # frisch: ändert sich beim Schreiben schnell
        except OSError:
            free = used["device_free"]
        reserve = c["min_free_gb"] * 1e9
        room = max(0, free - reserve)                     # so viel passt noch auf die SSD
        cap = min(c["max_gb"] * 1e9, used["bytes"] + room)
        mv = self.state.get(pid, {})
        return {"cache": True, "bytes": used["bytes"], "cap": int(cap), "room": int(room),
                "pct": round(100 * used["bytes"] / cap) if cap else 100,
                "direct": room < 2e9,                     # mergerfs: unter der Reserve geht alles direkt auf die Platten
                "moving": bool(mv.get("running")), "moved_files": mv.get("done", 0), "moving_total": mv.get("total", 0)}

    def status(self, pool):
        c = pool_cache_cfg(pool)
        res = {"config": c, "active": self.active(pool), "dir": cache_dir(pool),
               "mover": self.state.get(pool["id"], {}),
               "instant": dict(self.instant_stats.get(pool["id"], {"files": 0, "bytes": 0, "last": None}),
                               waiting=self._waiting_count(pool)),
               "read": self.read_status(pool)}
        if c["enabled"]:
            res["usage"] = self.used(pool)
        return res
