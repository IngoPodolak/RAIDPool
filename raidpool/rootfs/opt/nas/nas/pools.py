"""Pools: mehrere Platten (bzw. deren PoolPart-Ordner) per mergerfs zu einem Laufwerk zusammenfassen."""
import logging
import os
import threading
import time
import uuid as uuidlib

from . import config
from .disks import _usage
from .util import read_mounts, run, slug

log = logging.getLogger("nas")

# Kurze Zwischenspeicher für Dateiinfos, Verzeichnislisten und „gibt es nicht“-Antworten: Samba prüft beim
# Anlegen jeder Datei, ob es sie schon gibt (auch in anderer Groß-/Kleinschreibung) und listet dafür ggf.
# den ganzen Ordner auf – ohne Zwischenspeicher geht das jedes Mal durch alle Platten. 2 s sind kurz genug,
# dass direkte Änderungen auf den Platten (Mover, Duplizierung) praktisch sofort sichtbar sind.
def _du(path, limit=60):
    """Belegung eines Ordners (Bytes), höchstens `limit` Sekunden lang zählen."""
    total, t0 = 0, time.time()
    for dp, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.lstat(os.path.join(dp, f)).st_size
            except OSError:
                pass
        if time.time() - t0 > limit:
            break
    return total


def _mergerfs(opts, branches, mp):
    """mergerfs einhängen; kennt die installierte Version eine Zwischenspeicher-Option nicht, ohne sie."""
    code, out, err = run(["mergerfs", "-o", ",".join(opts + MERGERFS_EXTRA), branches, mp], timeout=60)
    if code != 0:
        log.warning("mergerfs mit Leistungs-Optionen fehlgeschlagen (%s) – ohne", err.strip())
        code, out, err = run(["mergerfs", "-o", ",".join(opts), branches, mp], timeout=60)
    if code != 0 and any(o in opts for o in MERGERFS_TUNING):
        log.warning("mergerfs mit Zwischenspeicher-Optionen fehlgeschlagen (%s) – ohne", err.strip())
        plain = [o for o in opts if o not in MERGERFS_TUNING] + ["cache.files=off", "dropcacheonclose=true"]
        code, out, err = run(["mergerfs", "-o", ",".join(plain), branches, mp], timeout=60)
    return code, out, err


# Kein cache.readdir: nach dem Aus- und Wieder-Einhängen einer Platte (Prüfung, Platte zurück) zeigte der
# Zwischenspeicher alte, unvollständige Ordnerinhalte an, bis sich der Ordner änderte.
MERGERFS_TUNING = ["cache.files=partial", "dropcacheonclose=true", "cache.attr=2", "cache.entry=2",
                   "cache.negative_entry=2", "cache.statfs=5"]
# Ordnerinhalte aller Platten gleichzeitig statt nacheinander einlesen (schnellere Ordnerlisten bei vielen Platten)
MERGERFS_EXTRA = ["func.readdir=cor:4"]
ACTIVE_WINDOW = 600     # Platte hatte in den letzten 10 Minuten Zugriffe -> läuft vermutlich


def _sectors(dev_path):
    """Gelesene+geschriebene Sektoren seit Systemstart (ohne die Platte anzusprechen – weckt nichts)."""
    name = os.path.basename(dev_path or "")
    try:
        with open(f"/sys/block/{name}/stat", encoding="ascii") as fh:
            f = fh.read().split()
        return int(f[2]) + int(f[6])
    except (OSError, ValueError, IndexError):
        return None


class PoolManager:
    def __init__(self, options, settings, disks, index):
        self.options = options
        self.settings = settings
        self.disks = disks
        self.index = index
        self.errors = {}
        self.scan_threads = {}
        self.cache = None          # CacheManager (wird von außen gesetzt)
        self.order = {}            # pool -> angewendete Zweig-Reihenfolge (Lesen von der günstigsten Kopie)
        self.activity = {}         # Gerät -> (Sektoren, zuletzt aktiv)
        self.breakdown = {}        # pool -> (Zeit, {uuid: {"single", "multi", "versions"}})
        self._bd_running = set()

    # ------------------------------------------------------------ Leistung
    def perf(self):
        r = self.settings.data.get("replication") or {}
        return {"read_prefer_awake": r.get("read_prefer_awake", True), "write_spread": r.get("write_spread", False)}

    def create_policy(self):
        # mfs = Platte mit dem meisten freien Platz (wie DrivePool); pfrd = zufällig gewichtet nach freiem Platz,
        # verteilt gleichzeitige Schreibvorgänge auf mehrere Platten
        return "pfrd" if self.perf()["write_spread"] else "mfs"

    def disk_awake(self, uuid, now=None):
        """Läuft die Platte vermutlich gerade? Ohne sie anzusprechen (weckt nichts): SSDs und Platten ohne
        Schlafmodus immer; sonst, ob sie innerhalb ihrer Schlaf-Zeit Zugriffe hatte (/sys/block/…/stat)."""
        now = now or time.time()
        disk, _ = self.disks.partition(uuid)
        if not disk or uuid.startswith("net-") or disk.get("network"):
            return True
        if not disk.get("rotational", True):
            return True
        window = ACTIVE_WINDOW
        power = getattr(self, "power", None)
        if power is not None:
            try:
                ps = power.setting(disk)
                if ps.get("mode") == "always":
                    return True
                if ps.get("mode") == "spindown" and ps.get("minutes"):
                    window = int(ps["minutes"]) * 60
            except Exception:  # noqa: BLE001
                pass
        dev = disk.get("path")
        cur = _sectors(dev)
        if cur is None:
            return True
        prev = self.activity.get(dev)
        if prev is None or prev[0] != cur:
            self.activity[dev] = (cur, now if prev is not None else 0)
        return now - self.activity[dev][1] < window

    def _branch_rank(self, uuid, idx, now):
        """Sortierschlüssel fürs Lesen: lokale vor Netzwerk-Platten, SSD vor HDD, laufende vor schlafenden."""
        disk, _ = self.disks.partition(uuid)
        if uuid.startswith("net-") or (disk or {}).get("network"):
            return (2, 0, 0, idx)
        if not disk:
            return (1, 1, 1, idx)
        rot = 1 if disk.get("rotational", True) else 0
        return (0, rot, 0 if self.disk_awake(uuid, now) else 1, idx)

    def _read_branches(self, pool):
        """Zweige, die mergerfs gerade wirklich nutzt: [(uuid|None, roher Eintrag)]. Im Testmodus: alle vorhandenen."""
        paths = {b.rstrip("/"): u for u, b, ok in self.branches(pool) if ok}
        if config.DEV:
            ro = self.options["read_only"]
            return [(u, b + ("=RO" if ro or not self.disks.is_writable(u) else "=RW"))
                    for u, b, ok in self.branches(pool) if ok]
        ctl = os.path.join(self.base_mountpoint(pool), ".mergerfs")
        raw = os.getxattr(ctl, "user.mergerfs.branches").decode()
        out = []
        for entry in raw.split(":"):
            if entry:
                out.append((paths.get(entry.split("=", 1)[0].rstrip("/")), entry))
        return out

    def _write_branches(self, pool, value):
        if config.DEV:
            return True
        ctl = os.path.join(self.base_mountpoint(pool), ".mergerfs")
        os.setxattr(ctl, "user.mergerfs.branches", value.encode())
        return True

    def apply_read_order(self, pool, now=None):
        """Zweige so sortieren, dass mergerfs Dateien von der günstigsten Kopie liest (erster Zweig mit der Datei).
        Sortiert nur die Zweige um, die mergerfs gerade nutzt (fügt nie eine entfernte Platte wieder hinzu);
        die Platzwahl beim Schreiben (mfs/pfrd) hängt nicht von der Reihenfolge ab."""
        now = now or time.time()
        if not self.is_mounted(pool):
            return False
        try:
            cur = self._read_branches(pool)
        except OSError as err:
            log.debug("Zweige von %s nicht lesbar: %s", pool["id"], err)
            return False
        if len(cur) < 2 or any(u is None for u, _ in cur):
            return False
        member_idx = {u: i for i, (u, _, _) in enumerate(self.branches(pool))}
        if self.perf()["read_prefer_awake"]:
            ranked = sorted(cur, key=lambda x: self._branch_rank(x[0], member_idx.get(x[0], 99), now))
        else:
            ranked = sorted(cur, key=lambda x: member_idx.get(x[0], 99))
        if [u for u, _ in ranked] == [u for u, _ in cur]:
            self.order[pool["id"]] = tuple(u for u, _ in cur)
            return False
        try:
            self._write_branches(pool, ":".join(e for _, e in ranked))
        except OSError as err:
            if self.order.get(pool["id"]) != "fehler":
                log.info("Lese-Reihenfolge für %s nicht änderbar: %s", pool["id"], err)
            self.order[pool["id"]] = "fehler"
            return False
        self.order[pool["id"]] = tuple(u for u, _ in ranked)
        log.debug("Pool %s: Lese-Reihenfolge %s", pool["id"], self.order[pool["id"]])
        return True

    def apply_create_policy(self, pool):
        if config.DEV or not self.is_mounted(pool):
            return
        ctl = os.path.join(self.base_mountpoint(pool), ".mergerfs")
        try:
            os.setxattr(ctl, "user.mergerfs.category.create", self.create_policy().encode())
        except OSError as err:
            log.info("Schreib-Verteilung zur Laufzeit nicht änderbar (%s) – gilt nach dem nächsten Einhängen", err)

    def perf_loop(self, stop):
        while not stop.wait(60):
            for pool in list(self.settings.data["pools"]):
                for u, _, ok in self.branches(pool):     # Aktivität jede Minute erfassen (Lesen + Sofortkopie)
                    if ok:
                        try:
                            self.disk_awake(u)
                        except Exception:  # noqa: BLE001
                            pass
                try:
                    self.apply_read_order(pool)
                except Exception as err:  # noqa: BLE001
                    log.debug("Lese-Reihenfolge %s: %s", pool["id"], err)

    # ------------------------------------------------------------ Hilfen
    def mountpoint(self, pool):
        return os.path.join(config.POOL_MNT, pool["id"])

    def branches(self, pool):
        """(disk_uuid, pfad, vorhanden) je Mitglied."""
        res = []
        for m in pool["members"]:
            base = os.path.join(config.DISK_MNT, m["uuid"])
            path = os.path.join(base, m["poolpart"]) if m.get("poolpart") not in (None, "", ".") else base
            res.append((m["uuid"], path, os.path.isdir(path)))
        return res

    def base_mountpoint(self, pool):
        """Pool ohne Cache (nur die Platten). Ohne aktiven Cache identisch mit dem Pool selbst."""
        if not (self.cache and self.cache.active(pool)):
            return self.mountpoint(pool)
        if config.DEV:   # Test ohne mergerfs: erste Platte steht für den Basis-Pool
            return next((b for _, b, ok in self.branches(pool) if ok), self.mountpoint(pool))
        return os.path.join(config.POOL_MNT, ".base", pool["id"])

    def is_mounted(self, pool):
        mp = self.mountpoint(pool)
        if config.DEV:
            return True
        return mp in read_mounts()

    # ------------------------------------------------------------ Anlegen / Löschen
    def create(self, name, members, default_target=1, adopt=False):
        """members: [{'uuid':..., 'poolpart': 'PoolPart.xxx' | ''}]"""
        if not members:
            raise ValueError("Mindestens eine Platte auswählen")
        with self.settings.lock:
            pid = slug(name)
            existing = {p["id"] for p in self.settings.data["pools"]}
            base, n = pid, 2
            while pid in existing:
                pid, n = f"{base}_{n}", n + 1
            used = {(m["uuid"], m.get("poolpart", "")) for p in self.settings.data["pools"] for m in p["members"]}
            for m in members:
                if (m["uuid"], m.get("poolpart", "")) in used:
                    raise ValueError("Eine der Platten gehört bereits zu einem anderen Pool")
                _, part = self.disks.partition(m["uuid"])
                if not part:
                    raise ValueError(f"Partition {m['uuid']} nicht gefunden")
                if m.get("poolpart") == ".":
                    pass   # vorhandenen Inhalt direkt einbinden (z. B. Freigabe eines externen NAS)
                elif not m.get("poolpart"):
                    # Neue Platte: eigenen DrivePool-kompatiblen Ordner anlegen (nur mit Schreibzugriff)
                    if self.options["read_only"]:
                        raise ValueError("Für neue (leere) Platten muss 'read_only' in den "
                                         "Add-on-Optionen ausgeschaltet sein")
                    pp = f"PoolPart.{uuidlib.uuid4()}"
                    os.makedirs(os.path.join(config.DISK_MNT, m["uuid"], pp), exist_ok=True)
                    m["poolpart"] = pp
            pool = {
                "id": pid,
                "name": name,
                "members": [{"uuid": m["uuid"], "poolpart": m["poolpart"]} for m in members],
                "default_target": int(default_target),
                "targets": {},
                "adopted_drivepool": bool(adopt),
            }
            self.settings.data["pools"].append(pool)
            self.settings.save()
        self.mount(pool)
        self.start_scan(pool)
        if adopt:
            # Bestehenden DrivePool übernehmen: erkannte Duplizierung automatisch als Soll setzen,
            # damit nie Kopien als „überzählig“ gelten, nur weil das Soll noch fehlt.
            scan = self.scan_threads.get(pool["id"])

            def adopt_after_scan():
                scan.join()
                try:
                    self.adopt_targets(pool["id"])
                    log.info("Pool %s: erkannte Duplizierung als Soll übernommen", pool["id"])
                except Exception as err:  # noqa: BLE001
                    log.warning("Soll-Übernahme fehlgeschlagen: %s", err)
            threading.Thread(target=adopt_after_scan, daemon=True).start()
        return pool

    def delete(self, pid):
        pool = self.settings.pool(pid)
        if not pool:
            raise ValueError("Pool nicht gefunden")
        self.unmount(pool)
        with self.settings.lock:
            self.settings.data["pools"] = [p for p in self.settings.data["pools"] if p["id"] != pid]
            self.settings.save()
        self.index.delete_pool(pid)
        # Hinweis: Dateien auf den Platten bleiben unverändert erhalten.

    # ------------------------------------------------------------ Einhängen
    def mount(self, pool):
        for m in pool["members"]:
            _, part = self.disks.partition(m["uuid"])
            if part and not part["mountpoint"]:
                try:
                    self.disks.mount(m["uuid"])
                except Exception as err:  # noqa: BLE001
                    log.warning("Mitglied %s nicht einhängbar: %s", m["uuid"], err)
        self._mount_cache_disk(pool)
        self.disks.refresh()
        if self.is_mounted(pool):
            return
        present = [b for b in self.branches(pool) if b[2]]
        if not present:
            self.errors[pool["id"]] = "Keine Platte des Pools verfügbar"
            raise RuntimeError(self.errors[pool["id"]])
        mp = self.mountpoint(pool)
        cache_on = bool(self.cache and self.cache.active(pool))
        hdd_mp = self.base_mountpoint(pool) if cache_on else mp
        os.makedirs(mp, exist_ok=True)
        os.makedirs(hdd_mp, exist_ok=True)
        ro = self.options["read_only"]
        opts = ["defaults", "allow_other"] + MERGERFS_TUNING + [f"category.create={self.create_policy()}", "moveonenospc=true", "minfreespace=20G",
                f"fsname=raidpool-{pool['id']}" + ("-platten" if cache_on else "")]
        if ro:
            opts.append("ro")
        branch_str = ":".join(b[1] + ("=RO" if ro or not self.disks.is_writable(b[0]) else "=RW") for b in present)
        self.order.pop(pool["id"], None)       # neu eingehängt: Reihenfolge wie in present
        if not (hdd_mp in read_mounts()):
            code, _, err = _mergerfs(opts, branch_str, hdd_mp)
            if code != 0:
                self.errors[pool["id"]] = err.strip() or "mergerfs-Fehler"
                raise RuntimeError(self.errors[pool["id"]])
        if cache_on:
            # Stufe 2: neue Dateien zuerst auf die SSD („ff“ = erster Zweig mit genug Platz), sonst direkt auf die Platten
            from .cache import cache_dir, pool_cache_cfg  # noqa: PLC0415
            cdir = cache_dir(pool)
            os.makedirs(cdir, exist_ok=True)
            reserve = int(pool_cache_cfg(pool)["min_free_gb"])
            copts = ["defaults", "allow_other"] + MERGERFS_TUNING + ["category.create=ff",
                     "moveonenospc=true", f"minfreespace={reserve}G", f"fsname=raidpool-{pool['id']}"]
            code, _, err = _mergerfs(copts, f"{cdir}=RW:{hdd_mp}=RW", mp)
            if code != 0:
                self.errors[pool["id"]] = f"SSD-Cache: {err.strip() or 'mergerfs-Fehler'}"
                log.error("%s – Pool läuft ohne Cache", self.errors[pool["id"]])
                run(["umount", hdd_mp])
                code, _, err = _mergerfs(opts, branch_str, mp)
                if code != 0:
                    raise RuntimeError(err.strip() or "mergerfs-Fehler")
                return
        self.errors.pop(pool["id"], None)
        log.info("Pool %s eingehängt unter %s (%d/%d Platten%s)", pool["id"], mp, len(present), len(pool["members"]),
                 ", mit SSD-Cache" if cache_on else "")

    def _mount_cache_disk(self, pool):
        """Eigene Cache-SSD vor dem Pool einhängen – beim Start werden sonst nur NTFS-Platten und Pool-Mitglieder
        automatisch eingehängt, der Cache (und was nur dort liegt) würde nach einem Neustart fehlen."""
        from .cache import SYSTEM, pool_cache_cfg  # noqa: PLC0415
        c = pool_cache_cfg(pool)
        if not c["enabled"] or c["target"] == SYSTEM:
            return
        _, part = self.disks.partition(c["target"])
        if part and part["mountpoint"]:
            return
        try:
            self.disks.mount(c["target"])
        except Exception as err:  # noqa: BLE001
            log.warning("Cache-SSD %s nicht einhängbar – Pool läuft ohne Cache: %s", c["target"], err)

    # ------------------------------------------------------------ Zweige zur Laufzeit ändern
    def _ctl(self, pool, value):
        """mergerfs-Zweige ändern, ohne den Pool auszuhängen (offene Dateien/SMB bleiben bestehen)."""
        ctl = os.path.join(self.base_mountpoint(pool), ".mergerfs")
        if config.DEV:
            return True
        try:
            os.setxattr(ctl, "user.mergerfs.branches", value.encode())
            return True
        except OSError as err:
            log.warning("mergerfs-Zweige ändern (%s) fehlgeschlagen: %s – Pool wird neu eingehängt", value, err)
            return False

    def _no_readdir_cache(self, pool):
        """Ordnerlisten-Zwischenspeicher in laufenden Pools abschalten (ältere Einhängungen hatten ihn an)."""
        if config.DEV:
            return
        for mp in {self.base_mountpoint(pool), self.mountpoint(pool)}:
            try:
                os.setxattr(os.path.join(mp, ".mergerfs"), "user.mergerfs.cache.readdir", b"false")
            except OSError:
                pass

    def branch_remove(self, pool, uuid):
        b = next((b for u, b, _ in self.branches(pool) if u == uuid), None)
        if b and self.is_mounted(pool) and not self._ctl(pool, "-" + b):
            self.remount(pool)
        self._no_readdir_cache(pool)

    def branch_add(self, pool, uuid):
        b = next((b for u, b, ok in self.branches(pool) if u == uuid and ok), None)
        if not b or not self.is_mounted(pool):
            return
        mode = "RW" if self.disks.is_writable(uuid) else "RO"
        if not self._ctl(pool, f"+>{b}={mode}"):
            self.remount(pool)
        self._no_readdir_cache(pool)

    def remount(self, pool):
        try:
            self.unmount(pool)
        except RuntimeError:
            if not config.DEV:
                run(["umount", "-l", self.mountpoint(pool)])
        self.mount(pool)

    # ------------------------------------------------------------ Mitglieder ändern
    def add_member(self, pid, uuid, mode="pp"):
        pool = self.settings.pool(pid)
        if not pool:
            raise ValueError("Pool nicht gefunden")
        used = {m["uuid"] for p in self.settings.data["pools"] for m in p["members"]}
        if uuid in used:
            raise ValueError("Die Platte gehört bereits zu einem Pool")
        _, part = self.disks.partition(uuid)
        if not part:
            raise ValueError("Platte nicht gefunden")
        if not part["mountpoint"]:
            self.disks.mount(uuid)
        base = os.path.join(config.DISK_MNT, uuid)
        if mode == "direct":
            pp = "."
        else:
            existing = [x for x in (part.get("poolparts") or [])]
            if existing:
                pp = existing[0]
            else:
                if self.options["read_only"]:
                    raise ValueError("Für einen neuen PoolPart-Ordner muss 'read_only' ausgeschaltet sein")
                pp = f"PoolPart.{uuidlib.uuid4()}"
                os.makedirs(os.path.join(base, pp), exist_ok=True)
        with self.settings.lock:
            pool["members"].append({"uuid": uuid, "poolpart": pp})
            self.settings.save()
        self.disks.refresh()
        self.branch_add(pool, uuid)
        return pool

    def replace_member(self, pid, old_uuid, new_uuid, mode="pp"):
        """Ausgefallene (oder alte) Platte durch eine neue ersetzen. Die alte wird nur aus dem Pool entfernt."""
        pool = self.settings.pool(pid)
        if not pool:
            raise ValueError("Pool nicht gefunden")
        if not any(m["uuid"] == old_uuid for m in pool["members"]):
            raise ValueError("Alte Platte gehört nicht zum Pool")
        self.add_member(pid, new_uuid, mode)
        self.branch_remove(pool, old_uuid)
        with self.settings.lock:
            pool["members"] = [m for m in pool["members"] if m["uuid"] != old_uuid]
            self.settings.save()
        return pool

    def unmount(self, pool):
        if config.DEV:
            return
        mounts = read_mounts()
        base = os.path.join(config.POOL_MNT, ".base", pool["id"])
        for mp in (self.mountpoint(pool), base):
            if mp not in mounts:
                continue
            code, _, err = run(["fusermount3", "-u", mp])
            if code != 0:
                code, _, err = run(["umount", mp])
            if code != 0:
                raise RuntimeError(err.strip() or "Pool wird noch benutzt")

    def mount_all(self):
        for p in list(self.settings.data["pools"]):
            try:
                self.mount(p)
            except Exception as err:  # noqa: BLE001
                log.error("Pool %s: %s", p["id"], err)
                continue
            if p["id"] in self.index.interrupted:
                # Dateiliste wurde beim letzten Mal nicht fertig (Neustart/Update) -> neu erstellen
                self.index.interrupted.discard(p["id"])
                log.info("Pool %s: Dateiliste war unvollständig – wird neu erstellt", p["id"])
                try:
                    self.start_scan(p)
                except ValueError:
                    pass

    # ------------------------------------------------------------ Scan & Ziele
    def start_scan(self, pool):
        t = self.scan_threads.get(pool["id"])
        if t and t.is_alive():
            raise ValueError("Scan läuft bereits")
        branches = [(u, p) for u, p, ok in self.branches(pool) if ok]
        t = threading.Thread(target=self.index.scan, args=(pool, branches), daemon=True,
                             name=f"scan-{pool['id']}")
        self.scan_threads[pool["id"]] = t
        t.start()

    def set_target(self, pid, path, value):
        """Soll setzen. Gibt True zurück, wenn das Soll dadurch sinkt – dann werden überzählige Kopien in diesem
        Ordner entfernt (auch wenn „Überzählige Kopien entfernen“ allgemein aus ist): wer 2× einstellt, will 2×."""
        from .index import effective_target  # noqa: PLC0415
        with self.settings.lock:
            pool = self.settings.pool(pid)
            if not pool:
                raise ValueError("Pool nicht gefunden")
            before = effective_target(path, pool["targets"], pool.get("default_target", 1))
            if value in (None, "", 0, "0"):
                pool["targets"].pop(path, None)
            else:
                v = int(value)
                if v < 1 or v > len(pool["members"]):
                    raise ValueError(f"Duplizierung muss zwischen 1 und {len(pool['members'])} liegen")
                pool["targets"][path] = v
            after = effective_target(path, pool["targets"], pool.get("default_target", 1))
            trim = pool.setdefault("trim", [])
            # gesenkt – oder ausdrücklich noch einmal auf den gleichen Wert gesetzt (z. B. nach einem Update)
            lowered = after < before or (value not in (None, "", 0, "0") and after == before)
            if lowered and path not in trim:
                trim.append(path)
            self.settings.save()
        self._aggregate_later(pool)
        return lowered

    def rename_targets(self, pid, old, new):
        """Ordner umbenannt/verschoben: eigene Duplizierungs-Einstellungen (auch der Unterordner) mitnehmen."""
        moved = 0
        with self.settings.lock:
            pool = self.settings.pool(pid)
            if not pool:
                return 0
            for key in [k for k in list(pool["targets"]) if k == old or k.startswith(old + "/")]:
                nk = new + key[len(old):]
                val = pool["targets"].pop(key)
                pool["targets"].setdefault(nk, val)
                moved += 1
            trim = pool.get("trim") or []
            pool["trim"] = [new + t[len(old):] if t == old or t.startswith(old + "/") else t for t in trim]
            if moved:
                self.settings.save()
        if moved:
            self._aggregate_later(pool)
        return moved

    def _aggregate_later(self, pool):
        """Ordnerstatistik im Hintergrund neu berechnen – während eines Scans/Abgleichs ist der Index belegt,
        die Einstellung soll trotzdem sofort gespeichert und angezeigt werden."""
        threading.Thread(target=self.index.aggregate, args=(pool,), daemon=True, name="aggregate").start()

    def adopt_targets(self, pid):
        pool = self.settings.pool(pid)
        if not pool:
            raise ValueError("Pool nicht gefunden")
        t = self.scan_threads.get(pid)
        if t and t.is_alive():
            raise ValueError("Der Scan läuft noch – bitte warten, bis er fertig ist")
        sug = self.index.suggest_targets(pid)
        with self.settings.lock:
            pool["default_target"] = sug.pop("", pool.get("default_target", 1))
            pool["targets"] = sug
            self.settings.save()
        self.index.aggregate(pool)
        return pool

    # ------------------------------------------------------------ Platz-Sicherung
    GUARD_DEFAULT = 97

    def guard_pct(self):
        return int((self.settings.data.get("space_guard") or {}).get("pct", self.GUARD_DEFAULT))

    def space_ok(self, pool, extra=0):
        """Zentrale Grenze: Hintergrundarbeiten (Kopien, Versionen) dürfen den Pool nie über guard_pct % füllen.
        Was du selbst speicherst, ist davon nicht betroffen – nur das, was RAIDPool von sich aus anlegt."""
        pid = pool["id"]
        now = time.time()
        c = getattr(self, "_guard_c", {}).get(pid)
        if not c or now - c[0] > 30:
            total = free = 0
            for uuid, _b, ok in self.branches(pool):
                if not ok:
                    continue
                _d, part = self.disks.partition(uuid)
                u = part["usage"] if part else None
                if u:
                    total += u["total"]
                    free += u["free"]
            c = (now, total, free)
            self.__dict__.setdefault("_guard_c", {})[pid] = c
        _t, total, free = c
        if not total:
            return True
        return 100 * (total - free + extra) / total <= self.guard_pct()

    # ------------------------------------------------------------ Belegung je Platte
    def disk_breakdown(self, pool, max_age=900):
        """Pro Platte: Dateien nur dort (gehen bei Ausfall verloren), Dateien mit Kopie anderswo, Versionen.
        Wird im Hintergrund berechnet und zwischengespeichert – die Oberfläche wartet nie darauf."""
        pid = pool["id"]
        t, data = self.breakdown.get(pid, (0, None))
        if time.time() - t > max_age and pid not in self._bd_running:
            self._bd_running.add(pid)
            threading.Thread(target=self._compute_breakdown, args=(pool,), daemon=True, name="breakdown").start()
        return data

    def _compute_breakdown(self, pool):
        import sqlite3  # noqa: PLC0415
        pid = pool["id"]
        try:
            out = {}
            db = sqlite3.connect(config.INDEX_DB, timeout=60)
            try:
                for size, disks in db.execute("SELECT size, disks FROM files WHERE pool=?", (pid,)):
                    if not disks:
                        continue
                    ds = disks.split(",")
                    k = "single" if len(ds) == 1 else "multi"
                    for u in ds:
                        o = out.setdefault(u, {"single": 0, "multi": 0, "versions": 0})
                        o[k] += size or 0
            finally:
                db.close()
            for uuid, branch, ok in self.branches(pool):
                if not ok:
                    continue
                o = out.setdefault(uuid, {"single": 0, "multi": 0, "versions": 0})
                o["versions"] = _du(os.path.join(branch, ".raidpool-versions"))
            self.breakdown[pid] = (time.time(), out)
        except Exception as e:  # noqa: BLE001
            log.warning("Belegung je Platte: %s", e)
            self.breakdown[pid] = (time.time() - 600, self.breakdown.get(pid, (0, None))[1])
        finally:
            self._bd_running.discard(pid)

    # ------------------------------------------------------------ Status
    def status(self, pool):
        members = []
        total = free = used_disk = 0
        for uuid, path, ok in self.branches(pool):
            disk, part = self.disks.partition(uuid)
            u = part["usage"] if part else None
            if u:
                total += u["total"]
                free += u["free"]
                used_disk += u["used"]
            members.append({
                "uuid": uuid,
                "path": path,
                "available": ok,
                "disk": disk["path"] if disk else None,
                "model": disk["model"] if disk else None,
                "label": part["label"] if part else None,
                "usage": u,
                "smart_state": None,
            })
        bd = self.disk_breakdown(pool) or {}
        for m in members:
            if m["uuid"] in bd:
                m["breakdown"] = bd[m["uuid"]]
        root = self.index.folder_quick(pool["id"], "") or {}
        stored = root.get("stored") or 0
        return {
            **pool,
            "mounted": self.is_mounted(pool),
            "mountpoint": self.mountpoint(pool),
            "read_only": self.options["read_only"],
            "error": self.errors.get(pool["id"]),
            "degraded": any(not m["available"] for m in members),
            "members": members,
            "space": {
                "total": total,
                "free": free,
                "used": used_disk,
                "pool_logical": root.get("bytes") or 0,     # Daten ohne Duplikate
                "pool_stored": stored,                      # inkl. Duplikate
                "duplication_overhead": stored - (root.get("bytes") or 0),
                # alles, was weder frei noch Pool-Daten ist (Fremddaten, Dateisystem-Reserve)
                "other": max(total - free - stored, 0),
            },
            "files": root.get("files") or 0,
            "dup": {k: root.get(k) or 0 for k in ("c1", "c2", "c3", "inconsistent", "under")},
            "scan": self.index.scan_info(pool["id"]),
        }

    def pool_usage_fallback(self, pool):
        return _usage(self.mountpoint(pool))
