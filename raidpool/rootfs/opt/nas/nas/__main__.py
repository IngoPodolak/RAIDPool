"""Einstiegspunkt: Hintergrund-Jobs starten und Weboberfläche bereitstellen."""
import json
import logging
import mimetypes
import re
import os
import shutil
import signal
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import config, sensors
from .playerlog import diag_add
from .disks import DiskManager
from .cache import CacheManager
from .dupes import DupeFinder
from .health import Health
from .mqtt import MqttBridge
from .index import Index
from .netshares import NetShares
from .pools import PoolManager
from .power import PowerManager
from .raid import RaidManager
from .replicate import Replicator
from .smart import SmartMonitor
from .smb import SambaManager

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web")
INGRESS_IP = "172.30.32.2"
VERSION = "0.56.129"

log = logging.getLogger("nas")


class App:
    def __init__(self):
        self.options = config.load_options()
        logging.basicConfig(level=getattr(logging, self.options["log_level"].upper(), logging.INFO),
                            format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
        from .diag import install_log_buffer
        install_log_buffer()
        for d in (config.DISK_MNT, config.POOL_MNT, config.DATA_DIR):
            os.makedirs(d, exist_ok=True)
        self.settings = config.Settings()
        from . import i18n
        i18n.init(self.settings)
        self.disks = DiskManager(self.options)
        self.raid = RaidManager(self.options, self.settings, self.disks)
        from .diskformat import DiskFormat
        self.diskfmt = DiskFormat(self)
        self.net = NetShares(self.options, self.settings)
        self.disks.net = self.net
        self.smart = SmartMonitor(self.options)
        self.index = Index()
        self.pools = PoolManager(self.options, self.settings, self.disks, self.index)
        self.cache = CacheManager(self.options, self.settings, self.pools, self.disks)
        self.pools.cache = self.cache
        self.power = PowerManager(self.options, self.settings, self.disks)
        self.pools.power = self.power    # Schlaf-Einstellungen: läuft eine Platte gerade?
        self.dupes = DupeFinder(self.options, self.settings, self.pools, self.index)
        self.smb = SambaManager(self.options, self.settings, self.pools)
        self.rep = Replicator(self.options, self.settings, self.pools, self.index)
        self.health = Health(self.options, self.settings, self.disks, self.pools, self.rep, self.dupes)
        self.rep.health = self.health
        from .audit import AuditListener
        self.audit = AuditListener(self.rep.external_event)
        self.rep.audit = self.audit
        self.cache.on_moved = lambda pid, rel: self.rep.enqueue(pid, rel)
        from .live import LiveMonitor
        self.live = LiveMonitor(self)
        # Während großer Kopiervorgänge über die Freigaben pausieren Scans, Abgleich und Duplikatsuche
        from .index import Index as _Ix
        _Ix.copy_active = staticmethod(self.live.copy_active)
        self.rep.copy_active = self.live.copy_active
        self.rep.mover_active = self.live.mover_active
        self.dupes.copy_active = self.live.copy_active
        self.cache.rep = self.rep
        self.version = VERSION
        self.health.raid = self.raid
        from .hass import HaLink
        self.ha = HaLink(self)
        from .links import LinkManager
        self.links = LinkManager(self)
        from .scrub import Scrubber
        self.scrub = Scrubber(self)
        self.rep.scrub = self.scrub      # Prüfsummen neuer Kopien sofort speichern
        from .selftest import SelfTest
        self.selftest = SelfTest(self)
        self.selftest.version = VERSION
        from .companions import Companions
        self.companions = Companions(self)
        from .backup import BackupManager
        self.backup = BackupManager(self)
        from .versions import Versions
        self.versions = Versions(self)
        from .disktest import DiskTest
        self.disktest = DiskTest(self)
        from .fileman import FileManager
        self.fm = FileManager(self)
        self.rep.app = self
        from .editor import Editor
        self.ed = Editor(self)
        from .transcode import Transcoder  # noqa: PLC0415
        self.vid = Transcoder()
        from .term import Terminals  # noqa: PLC0415
        self.term = Terminals(self)
        self.smart.notify = self.health.notify
        from .metacache import MetaCache
        self.metacache = MetaCache(self)
        from .fulltext import FullText
        self.fulltext = FullText(self)
        from .mcp import Mcp
        self.mcp = Mcp(self)
        from .sorter import Sorter
        self.sorter = Sorter(self)
        from .cloud import Cloud
        self.cloud = Cloud(self)
        from .immich import Immich
        self.immich = Immich(self)
        from .medialib import Plex, Siteloader
        from .paperless import Paperless
        self.libs = {"plex": Plex(self), "siteloader": Siteloader(self), "paperless": Paperless(self)}
        from .inbox import Inbox
        self.inbox = Inbox(self)
        from .report import Report
        self.report = Report(self)
        from .webdav import WebDav
        self.webdav = WebDav(self)
        from .services import Dlna, Nfs
        self.dlna = Dlna(self)
        self.nfs = Nfs(self)
        self.mqtt = MqttBridge(self)
        self.mqtt.cleanup_previous()
        self.stop = threading.Event()

    # ------------------------------------------------------------ Ordnerauswahl (echtes Dateisystem)
    def _fs_target(self, pool_id, path):
        pool = self.settings.pool(pool_id)
        if not pool:
            raise ValueError("Pool nicht gefunden")
        root = os.path.realpath(self.pools.mountpoint(pool))
        path = (path or "").strip().strip("/")
        if any(x in ("", ".", "..") for x in path.split("/")) and path:
            raise ValueError("Ungültiger Pfad")
        full = os.path.realpath(os.path.join(root, path))
        if full != root and not full.startswith(root + os.sep):
            raise ValueError("Ungültiger Pfad")
        return pool, root, path, full

    def fs_dirs(self, pool_id, path):
        if not pool_id:
            return {"pool": None, "path": "", "folders": [{"name": p["name"], "pool": p["id"], "path": ""}
                                                          for p in self.settings.data["pools"]]}
        pool, root, path, full = self._fs_target(pool_id, path)
        from .links import hidden  # noqa: PLC0415
        folders = []
        try:
            with os.scandir(full) as it:
                for e in it:
                    try:
                        if e.is_dir() and not e.is_symlink() and not hidden(e.name):
                            folders.append({"name": e.name, "pool": pool["id"], "path": f"{path}/{e.name}".strip("/")})
                    except OSError:
                        continue
        except FileNotFoundError:
            raise ValueError("Ordner nicht gefunden") from None
        folders.sort(key=lambda f: f["name"].lower())
        return {"pool": pool["id"], "pool_name": pool["name"], "path": path, "folders": folders,
                "writable": not self.options.get("read_only"), "mounted": self.pools.is_mounted(pool)}

    def fs_mkdir(self, pool_id, path, name):
        if self.options.get("read_only"):
            raise ValueError("Schreibschutz (read_only) ist aktiv")
        from .links import Denied, safe_name  # noqa: PLC0415
        try:
            name = safe_name(name)
        except Denied as err:
            raise ValueError(str(err)) from None
        if name.startswith("."):
            raise ValueError("Ungültiger Name")
        _, _, path, full = self._fs_target(pool_id, path)
        target = os.path.join(full, name)
        if os.path.exists(target):
            raise ValueError("Diesen Ordner gibt es schon")
        os.makedirs(target)
        return {"pool": pool_id, "path": f"{path}/{name}".strip("/")}

    def _need_admin(self):
        if self.fm.is_admin() is not True:
            raise ValueError("Nur für Administratoren")

    def protection_mode(self):
        """Schutzmodus der App aktiv? Dann verweigert der Supervisor den Zugriff auf die Platten."""
        token = os.environ.get("SUPERVISOR_TOKEN")
        if not token or config.DEV:
            return False
        import urllib.request  # noqa: PLC0415
        try:
            req = urllib.request.Request("http://supervisor/addons/self/info",
                                         headers={"Authorization": f"Bearer {token}"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read()).get("data") or {}
                self.addon_slug = data.get("slug") or None   # für den Eintrag „Dateien“ in der HA-Seitenleiste
                self.addon_ingress = data.get("ingress_url") or None
                return bool(data.get("protected"))
        except Exception:  # noqa: BLE001
            return False

    def start(self):
        self.protected = self.protection_mode()
        if self.protected:
            log.error("Schutzmodus ist aktiv – ohne vollen Zugriff können keine Platten eingebunden werden. "
                      "Bitte in Home Assistant bei der App RAIDPool den Schutzmodus ausschalten und neu starten.")
        self.net.auto_mount()
        try:
            self.raid.check_support()
            self.raid.assemble()            # vorhandene RAID-Verbünde zusammensetzen
        except Exception:  # noqa: BLE001
            log.exception("RAID-Start")
        if self.options["auto_mount_ntfs"]:
            self.disks.auto_mount()
        else:
            self.disks.refresh()
        restored = False
        try:
            restored = self.ha.restore_if_empty()     # Neuinstallation: Einstellungen von den Platten holen
        except Exception:  # noqa: BLE001
            log.exception("Notfall-Kopie lesen")
        self.pools.mount_all()
        self.power.apply_all()
        try:
            self.smb.apply_ips()
            self.audit.start()
            self.smb.audit = self.audit
            self.smb.start()
        except Exception as err:  # noqa: BLE001
            self.smb.error = str(err)
            log.exception("Samba-Start fehlgeschlagen")
        threading.Thread(target=self.smb.watchdog_loop, daemon=True, name="smb-watchdog").start()
        if restored:
            self.ha.repair_user_password()
        try:
            self.ha.cfg()
            self.ha.install_integration(only_update=True)
            self.ha.announce()
        except Exception:  # noqa: BLE001
            log.exception("HA-Integration bereitstellen")
        try:
            self.links.start()
        except Exception:  # noqa: BLE001
            log.exception("Freigabe-Links")
        self.settings.on_save = self.ha.schedule_rescue
        threading.Thread(target=self.ha.rescue_loop, args=(self.stop,), daemon=True, name="rescue").start()
        self.ha.schedule_rescue()
        from .supmounts import SupervisorMounts
        self.sup_mounts = SupervisorMounts(self.smb)
        self.sup_mounts.start(self.stop)
        from .appshares import AppShares
        AppShares(self).start(self.stop)
        for fn, name in ((self.rep.worker_loop, "rep-worker"), (self.rep.watch_loop, "rep-watch"),
                         (self.rep.scheduler_loop, "rep-scheduler"), (self.health.monitor_loop, "health"),
                         (self.cache.loop, "cache-mover")):
            threading.Thread(target=fn, daemon=True, name=name).start()
        threading.Thread(target=self.power.keepalive_loop, daemon=True, name="keepalive").start()
        threading.Thread(target=self.pools.perf_loop, args=(self.stop,), daemon=True, name="read-order").start()
        self.live.start()
        self.dupes._warm()      # Duplikat-Ansichten vorbereiten, damit die Seite sofort lädt
        threading.Thread(target=self.dupes.scheduler_loop, daemon=True, name="dupe-scheduler").start()
        threading.Thread(target=self._smart_loop, daemon=True, name="smart").start()
        threading.Thread(target=self._watch_loop, daemon=True, name="watch").start()
        threading.Thread(target=self.selftest.loop, args=(self.stop,), daemon=True, name="selftest-plan").start()
        threading.Thread(target=self.companions.loop, args=(self.stop,), daemon=True, name="companions").start()
        threading.Thread(target=self.scrub.loop, args=(self.stop,), daemon=True, name="integrity-plan").start()
        threading.Thread(target=self.backup.loop, args=(self.stop,), daemon=True, name="backup-plan").start()
        threading.Thread(target=self.versions.loop, args=(self.stop,), daemon=True, name="versions").start()
        threading.Thread(target=self.report.loop, args=(self.stop,), daemon=True, name="report").start()
        threading.Thread(target=self.metacache.loop, args=(self.stop,), daemon=True, name="metacache").start()
        threading.Thread(target=self.fulltext.loop, args=(self.stop,), daemon=True, name="fulltext").start()
        threading.Thread(target=self.cloud.loop, daemon=True, name="cloud").start()
        self.smb.index = self.index
        for svc, name in ((self.webdav.start, "WebDAV"), (self.dlna.apply, "DLNA"), (self.nfs.apply, "NFS"), (self.mcp.start, "KI-Schnittstelle")):
            try:
                svc()
            except Exception:  # noqa: BLE001
                log.exception("%s starten", name)
        threading.Thread(target=self.smb.quota_loop, args=(self.stop, self.health.notify), daemon=True,
                         name="quota").start()
        if self.options["publish_sensors"]:
            self.mqtt.start()
            threading.Thread(target=self._sensor_loop, daemon=True, name="sensors").start()

    def _watch_loop(self):
        """Meldungen an Home Assistant: Pool fast voll, SMART-Warnungen, Fehler beim Duplizieren."""
        seen = {}
        while not self.stop.wait(300):
            try:
                for p in self.pool_states():
                    sp = p["space"]
                    pct = 100 * (sp["total"] - sp["free"]) / sp["total"] if sp["total"] else 0
                    lvl = 95 if pct >= 95 else 90 if pct >= 90 else 0
                    key = ("space", p["id"])
                    if lvl and lvl > seen.get(key, 0):
                        self.health.notify("Pool fast voll", f"Pool **{p['name']}** ist zu {pct:.0f} % belegt – noch "
                                           f"{sp['free'] / 1e9:.0f} GB frei.", nid=f"space_{p['id']}")
                    if lvl or pct < 88:
                        seen[key] = lvl
                    for m in p["members"]:
                        st = m.get("smart_state")
                        key = ("smart", m["uuid"])
                        if st in ("warnung", "fehler") and seen.get(key) != st:
                            self.health.notify("Platte meldet " + ("Fehler" if st == "fehler" else "Warnzeichen"),
                                               f"Platte **{m.get('model') or m.get('disk')}** im Pool {p['name']}: SMART-Zustand "
                                               f"„{st}“. Werte unter „Platten“ ansehen" + (" und Ersatz bereitlegen." if st == "fehler" else "."),
                                               nid=f"smart_{m['uuid']}")
                        seen[key] = st
                errs = self.rep.stats.get("errors", 0)
                last = seen.get("rep_err", (errs, 0))
                if errs > last[0] and time.time() - last[1] > 6 * 3600:
                    self.health.notify("Fehler beim Duplizieren", f"{errs - last[0]} neue Fehler beim Anlegen von Kopien. "
                                       "Details unter „Duplizierung“ → Aktivität.", nid="rep_errors")
                    seen["rep_err"] = (errs, time.time())
                elif "rep_err" not in seen:
                    seen["rep_err"] = (errs, 0)
            except Exception:  # noqa: BLE001
                log.exception("Meldungen")

    def _smart_loop(self):
        while not self.stop.is_set():
            self.smart.refresh_all(self.disks.disks)
            self.power.apply_all()   # z. B. nach Neuanschluss einer Platte erneut setzen
            self.stop.wait(self.options["smart_interval_minutes"] * 60)

    def _sensor_loop(self):
        while not self.stop.is_set():
            try:
                self.disks.refresh()
                if not self.mqtt.connected:      # mit MQTT übernimmt die Integration die Sensoren
                    sensors.publish(self.pool_states(), self.disks.disks, self.smart)
            except Exception:  # noqa: BLE001
                log.exception("Sensoren konnten nicht aktualisiert werden")
            self.stop.wait(self.options["sensor_interval_seconds"])

    # ------------------------------------------------------------ Daten für API
    def pool_states(self):
        states = []
        for p in self.settings.data["pools"]:
            st = self.pools.status(p)
            st["cache"] = self.cache.status(p)
            for m in st["members"]:
                if m["disk"]:
                    s = self.smart.get(m["disk"])
                    m["smart_state"] = s.get("state") if s else None
            states.append(st)
        return states

    def write_state(self, root):
        """Wohin geht gerade geschrieben wird (für die Übertragungs-Anzeige): Zwischenspeicher, Platten, Füllstand."""
        kind, _, rid = (root or "").partition(":")
        pool = None
        if kind == "pool":
            pool = self.settings.pool(rid)
        elif kind == "share":
            sh = next((x for x in self.smb.shares() if x.get("id") == rid), None)
            pool = self.settings.pool(sh.get("pool")) if sh and sh.get("pool") else None
        if not pool:
            return {"pool": None}
        out = {"pool": pool.get("name") or pool["id"]}
        try:
            u = shutil.disk_usage(self.pools.base_mountpoint(pool))
            out.update(disk_free=u.free, disk_pct=round(100 * u.used / u.total) if u.total else 0)
        except OSError:
            pass
        try:
            out.update(self.cache.write_state(pool))
        except Exception as err:  # noqa: BLE001
            log.debug("Schreibzustand %s: %s", pool["id"], err)
        return out

    def disk_states(self):
        member_of = {}
        for p in self.settings.data["pools"]:
            for m in p["members"]:
                member_of[m["uuid"]] = p["name"]
        out = []
        for d in self.disks.disks:
            dd = dict(d, smart=self.smart.get(d["path"]), power=self.power.info(d))
            dd["partitions"] = [dict(pt, pool=member_of.get(pt["uuid"])) for pt in d["partitions"]]
            out.append(dd)
        return out

    def drivepool_candidates(self):
        """Alle gefundenen PoolPart-Ordner, die noch keinem Pool zugeordnet sind."""
        used = {(m["uuid"], m["poolpart"]) for p in self.settings.data["pools"] for m in p["members"]}
        res = []
        for d in self.disks.disks:
            for pt in d["partitions"]:
                for pp in pt["poolparts"]:
                    if (pt["uuid"], pp) not in used:
                        res.append({"uuid": pt["uuid"], "poolpart": pp, "disk": d["path"],
                                    "model": d["model"], "label": pt["label"], "usage": pt["usage"]})
        return res

    # ------------------------------------------------------------ Dateimanager
    def fm_get(self, p, g):
        fm = self.fm
        if p == "roots":
            return fm.roots()
        if p == "trash":
            return fm.trash_list()
        if p == "list":
            return fm.list(g("root"), g("path", ""), g("hidden") == "1")
        if p == "tree":
            return fm.tree(g("root"), g("path", ""))
        if p == "info":
            return fm.info(g("root"), g("path", ""))
        if p == "search":
            return fm.search(g("root"), g("path", ""), g("q", ""), min(int(g("limit", 500)), 2000))
        if p == "probe":
            _, full, _ = fm.resolve(g("root"), g("path", ""))
            plan = self.vid.probe(full, _caps(g("caps", "")), _int(g("a", "")))
            return dict(plan, hw=bool(self.vid.hw()) if plan["mode"] == "transcode" else False)
        if p == "keyat":   # wo das Bild beim Umverpacken ab Stelle t wirklich beginnt
            _, full, _ = fm.resolve(g("root"), g("path", ""))
            return {"at": self.vid.keyframe(full, max(0.0, float(g("t", "0") or 0)))}
        if p == "convert":   # Offline-Kopie eines Videos als MP4 (Handy-App): Status bzw. mit start=1 anstoßen
            _, full, _ = fm.resolve(g("root"), g("path", ""))
            return self.vid.convert(full, start=g("start") == "1")
        if p == "meta":
            return fm.meta(g("root"), g("path", ""), tuple(g("want", "media").split(",")))
        if p == "media":
            return fm.media(g("root"), g("path", ""), g("recursive", "1") == "1",
                            tuple(k for k in g("kinds", "image,video").split(",") if k in ("image", "video", "audio")))
        if p == "jobs":
            return fm.jobs_status()
        if p == "job_files":
            return fm.job_files(g("id"), int(g("offset", "-1")), min(int(g("limit", "500")), 2000))
        if p == "playlists":
            return fm.playlists()
        if p == "read":
            return self.ed.read(g("root"), g("path", ""))
        if p == "history":
            return self.ed.history(g("root"), g("path", ""))
        if p == "history_get":
            return self.ed.history_get(g("root"), g("path", ""), g("id"))
        if p == "grep":
            return self.ed.grep(g("root"), g("path", ""), g("q", ""), g("regex") == "1", g("case") == "1")
        if p == "services":
            return self.ed.services()
        if p == "secrets":
            return self.ed.secrets()
        if p == "entities":
            return self.ed.entities()
        raise KeyError(p)

    def fm_post(self, p, b):
        if self.fm.limited() and p in ("ha_access", "parallel", "ha"):
            raise ValueError("Nur für Administratoren")
        fm = self.fm
        if p == "mkdir":
            return fm.mkdir(b.get("root"), b.get("path", ""), b.get("name", ""))
        if p == "rename":
            return fm.rename(b.get("root"), b.get("path", ""), b.get("name", ""))
        if p == "delete":
            return fm.delete(b.get("root"), b.get("paths") or [], bool(b.get("permanent")))
        if p == "peek":
            return fm.peek(b.get("root"), b.get("paths") or [])
        if p == "trash/restore":
            return fm.trash_restore(b.get("ids") or [])
        if p == "trash/purge":
            return fm.trash_purge(b.get("ids") or [], bool(b.get("all")))
        if p == "transfer":
            return fm.transfer(b)
        if p == "undo":
            return fm.undo(b.get("id", ""))
        if p == "cancel":
            return fm.cancel(b.get("id"))
        if p == "pause":
            return fm.pause_all(bool(b.get("on"))) if b.get("all") else fm.pause(b.get("id"), bool(b.get("on")))
        if p == "move_up":
            return fm.move_up(b.get("id"))
        if p == "clear_done":
            return fm.clear_done()
        if p == "parallel":
            return fm.set_parallel(bool(b.get("on")))
        if p == "playlist":
            return fm.save_playlist(b)
        if p == "playlist_delete":
            return fm.delete_playlist(b.get("id"))
        if p == "write":
            return self.ed.write(b)
        if p == "check":
            return self.ed.check(b.get("path", ""), b.get("text", ""))
        if p == "newfile":
            return self.ed.newfile(b.get("root"), b.get("path", ""), b.get("name", ""))
        if p == "extract":
            return self.ed.extract(b.get("root"), b.get("path", ""), b.get("password") or None, b.get("mode", "folder"),
                                   b.get("dest_root"), b.get("dest_path", ""))
        if p == "compress":
            return self.ed.compress(b.get("root"), b.get("path", ""), b.get("names") or [], b.get("name", ""),
                                    b.get("format", "zip"), b.get("password") or None)
        if p == "ha":
            return self.ed.ha_action(b.get("action"))
        if p == "ha_access":
            with self.settings.lock:
                self.settings.data["fm_ha"] = bool(b.get("on"))
                self.settings.save()
            return {"ok": True}
        raise KeyError(p)

    # ------------------------------------------------------------ API
    def api_get(self, path, q):
        g = lambda k, d=None: (q.get(k) or [d])[0]  # noqa: E731
        if path == "playerlog":   # Diagnose-Protokoll des Players (nur Administratoren)
            from .playerlog import diag_read  # noqa: PLC0415
            return diag_read(g("src"), int(g("lines", "200") or 200), g("search"))
        if path == "status":
            return {"version": VERSION, "options": self.options, "language": self.settings.data.get("language", "auto"), "dev": config.DEV, "mqtt": self.mqtt.status(),
                    "protected": getattr(self, "protected", False),
                    "pools": self.pool_states(), "candidates": self.drivepool_candidates()}
        if path == "companions/status":
            return self.companions.status()
        if path == "immich/status":
            self._need_admin()
            return self.immich.status()
        if path in ("immich/markers", "immich/about"):   # Karte: Foto-Orte bzw. Angaben zu einem Foto
            if self.fm.limited():
                raise ValueError("Kein Zugriff")
            return {"items": self.immich.markers()} if path.endswith("markers") else self.immich.about(g("id"))
        if path == "lib/status":
            self._need_admin()
            return {k: lib.status() for k, lib in self.libs.items()}
        if path.startswith("plex/"):   # was ein Benutzer sieht, entscheidet sein Plex-Konto (plexuser.py)
            return self.libs["plex"].view.query(path[5:], g, self.fm.is_admin() is True)
        if path == "paperless/history":
            if self.fm.limited():
                raise ValueError("Kein Zugriff")
            return self.libs["paperless"].history()
        if path == "fulltext/status":
            return self.fulltext.status()
        if path == "mcp/status":
            return self.mcp.status()
        if path == "cloud/status":
            return self.cloud.status()
        if path == "app/search":
            return self.mcp.app_search(g("q", ""), int(g("limit", 40)))
        if path == "fm/writestate":
            return self.write_state(g("root"))
        if path == "fm/unc":
            return {"unc": self.mcp.unc_of(g("root"), g("path", ""))}
        if path == "app/shares":
            return {"server": self.smb.server_name(), "shares": [{"name": s["name"], "pool": s.get("pool"), "path": s.get("path", "")}
                                                                 for s in self.smb.shares()]}
        if path == "fulltext/folder":
            return self.fulltext.folder(g("pool"), g("path", ""))
        if path == "fulltext/search":
            return self.fulltext.search(g("q", ""), g("pool"), g("prefix", ""), int(g("limit", 50)), int(g("offset", 0)))
        if path == "selftest/status":
            return self.selftest.status(VERSION)
        if path == "guard":
            return {"pct": self.pools.guard_pct()}
        if path == "disks":
            self.disks.refresh()
            return self.disk_states()
        if path == "pools":
            return self.pool_states()
        if path == "live":
            return self.live.snapshot()
        if path == "folders":
            pid, fpath = g("pool"), g("path", "")
            pool = self.settings.pool(pid)
            if not pool:
                raise ValueError("Pool nicht gefunden")
            from .index import effective_target, parent_of
            cur = self.index.folder_quick(pid, fpath)
            cur = dict(cur) if cur else None
            inherited = effective_target(parent_of(fpath) if fpath else None, pool["targets"],
                                         pool.get("default_target", 1)) if fpath else pool.get("default_target", 1)
            if cur:
                cur["effective_target"] = effective_target(fpath, pool["targets"], pool.get("default_target", 1))
                cur["inherited_target"] = inherited
            children = self.index.children(pid, fpath)
            # Ordner, die es schon gibt, die der Index aber noch nicht kennt (neu, verschoben) – trotzdem anzeigen,
            # damit man die Duplizierung gleich einstellen kann
            known = {c["name"] for c in children}
            try:
                if self.pools.is_mounted(pool):
                    base = os.path.join(self.pools.mountpoint(pool), fpath)
                    with os.scandir(base) as it:
                        for e in it:
                            if e.name in known or e.name.startswith(".") or e.name in ("$RECYCLE.BIN", "System Volume Information"):
                                continue
                            if e.is_dir(follow_symlinks=False):
                                cp = f"{fpath}/{e.name}" if fpath else e.name
                                children.append({"name": e.name, "path": cp, "parent": fpath, "pending": True,
                                                 "target": pool["targets"].get(cp)})
                    children.sort(key=lambda c: c["name"].casefold())
            except OSError:
                pass
            for c in children:
                c["target"] = pool["targets"].get(c["path"])      # Einstellung direkt, nicht aus dem (evtl. alten) Index
                c["effective_target"] = effective_target(c["path"], pool["targets"], pool.get("default_target", 1))
            eff = effective_target(fpath, pool["targets"], pool.get("default_target", 1)) if fpath else pool.get("default_target", 1)
            ftr = pool.get("fulltext") or {}
            ft = self.fulltext.folder(pid, fpath)
            for c in children:
                c["ft"] = ftr.get(c["path"]) if c["path"] in ftr else None
            return {"folder": cur, "children": children, "members": len(pool["members"]), "ft": ft,
                    "effective": eff, "inherited": inherited, "own": pool["targets"].get(fpath) if fpath else None}
        if path == "files":
            pid, fpath, mode = g("pool"), g("path", ""), g("mode", "direct")
            pool = self.settings.pool(pid)
            if not pool:
                raise ValueError("Pool nicht gefunden")
            limit = min(int(g("limit", 500)), 5000)
            if mode == "under":
                return self.index.under_files(pool, fpath, limit)
            return self.index.files(pid, fpath, mode, limit)
        if path == "format/status":
            self._need_admin()
            self.disks.refresh()
            return self.diskfmt.status()
        if path == "raid/status":
            self.disks.refresh()
            return self.raid.status()
        if path == "cache/targets":
            self.disks.refresh()
            return self.cache.targets()
        if path == "health/status":
            return self.health.status()
        if path == "health/ups_candidates":
            return self.health.ups_candidates()
        if path == "health/smart_test":
            return self.health.smart_test_status(g("device"))
        if path == "rep/status":
            return self.rep.status()
        if path == "rep/copies":
            pool = self.settings.pool(g("pool"))
            if not pool:
                raise ValueError("Pool nicht gefunden")
            return self.rep.copies_of(pool, g("path"))
        if path == "smb/status":
            return self.smb.status()
        if path == "smb/ha_users":
            return self.smb.ha_candidates()
        if path == "fs/dirs":
            return self.fs_dirs(g("pool"), g("path", ""))
        if path == "links":
            return self.links.admin_list()
        if path == "links/ha_users":
            from .smb import ha_users  # noqa: PLC0415
            return ha_users()
        if path == "links/direct_status":
            return self.links.direct.status()
        if path == "links/notify_targets":
            return {"available": self.links.notify_targets(), "selected": self.links.cfg()["notify"]}
        if path == "integrity/status":
            return self.scrub.status()
        if path == "backup/status":
            return self.backup.status()
        if path == "backup/dests":
            return self.backup.dest_candidates()
        if path == "backup/snapshots":
            return self.backup.snapshots(g("job"))
        if path == "backup/ls":
            return self.backup.ls(g("job"), g("snap"), g("path", "/"))
        if path == "backup/new_password":
            return {"password": self.backup.new_password()}
        if path == "access/status":
            return {"metacache": self.metacache.status(),"webdav": self.webdav.status(), "dlna": self.dlna.status(), "nfs": self.nfs.status()}
        if path == "disktest/status":
            return self.disktest.status()
        if path == "disktest/hint":
            return self.disktest.duration_hint(g("device"))
        if path == "smart/trend":
            return self.smart.trend(g("serial"))
        if path == "report/status":
            return self.report.status()
        if path == "search":
            pids = [g("pool")] if g("pool") else [p["id"] for p in self.settings.data["pools"]]
            names = {p["id"]: p["name"] for p in self.settings.data["pools"]}
            res = self.index.search(pids, g("q", ""), limit=min(int(g("limit", 300)), 2000))
            server = self.smb.server_name()
            shares = sorted((x for x in self.smb.shares() if x.get("enabled", True)),
                            key=lambda x: -len(x.get("path") or ""))
            for r in res:
                r["pool_name"] = names.get(r["pool"], r["pool"])
                folder = r["path"] if r["dir"] else r["path"].rsplit("/", 1)[0] if "/" in r["path"] else ""
                for sh in shares:
                    base = sh.get("path") or ""
                    if sh["pool"] == r["pool"] and (not base or folder == base or folder.startswith(base + "/")):
                        rest = folder[len(base):].strip("/")
                        r["unc"] = "\\\\" + server + "\\" + sh["name"] + ("\\" + rest.replace("/", "\\") if rest else "")
                        break
            return {"results": res}
        if path.startswith("fm/"):
            return self.fm_get(path[3:], g)
        if path == "me":
            return {"admin": self.fm.is_admin() is not False, "terminal": self.fm.is_admin() is True}
        if path == "term/list":
            self._need_admin()
            return self.term.list()
        if path == "versions/status":
            return self.versions.status()
        if path == "versions/browse":
            return self.versions.browse(g("pool"), g("path", ""))
        if path == "versions/list":
            return self.versions.list(g("pool"), g("path", ""))
        if path == "ha/status":
            return {**self.ha.status(), "files": {"ha": bool(self.settings.data.get("fm_ha", True)),
                                                  "panel": bool(self.settings.data.get("fm_panel", True)),
                                                  "video": self.vid.status()}}
        if path == "ha/mounts":
            return self.ha.mounts()
        if path == "smb/conf":
            return {"text": self.smb.render_conf()}
        if path == "inbox/status":
            return self.inbox.status()
        if path == "inbox/csv":
            return {"csv": "\ufeff" + self.inbox.csv(), "name": "Download-Eingang-Protokoll.csv"}
        if path == "sorter/status":
            return self.sorter.status()
        if path == "sorter/items":
            return self.sorter.items(g("plan"), int(g("offset", 0)), min(int(g("limit", 100)), 1000), g("q", ""),
                                     g("rule", ""), g("only", ""))
        if path == "sorter/export":
            return self.sorter.export_csv(g("plan"))
        if path == "sorter/lists":
            from .sorter import read_lists  # noqa: PLC0415
            return read_lists()
        if path == "sorter/profile_export":
            return self.sorter.export_profile(g("id"))
        if path == "dupes/status":
            return self.dupes.status()
        if path == "dupes/groups":
            folder = {"pool": g("fpool"), "path": g("fpath", ""), "sub": g("fsub", "1") == "1"} if g("fpool") else None
            return self.dupes.groups(int(g("offset", 0)), min(int(g("limit", 50)), 500), g("search", ""),
                                     g("ignored") == "1", g("sort", "wasted"), folder)
        if path == "dupes/folders":
            return self.dupes.folders()
        if path == "dupes/smart":
            r = self.dupes.select_smart({"pool": g("fpool"), "path": g("fpath", ""), "sub": True},
                                        int(g("depth", 2)), int(g("samples", 15)))
            r.pop("items")
            return r
        if path == "dupes/ignored":
            return self.dupes.ignored_list()
        if path == "browse":
            return self.dupes.browse(g("pool"), g("path", ""))
        if path == "dupes/trash":
            return self.dupes.trash_list()
        if path == "dupes/trash_kept":
            return self.dupes.trash_kept(g("stamps", "").split(","), int(g("offset", 0)), int(g("limit", 100)),
                                         g("search", ""))
        if path == "smart":
            return self.smart.get(g("device"))
        if path == "log":
            return {"lines": []}
        raise KeyError(path)

    def api_post(self, path, body):
        if path == "fm/diag":
            return diag_add(body)
        if path == "disks/mount":
            self.disks.refresh()
            self.disks.mount(body["uuid"])
            self.disks.refresh()
            return {"ok": True}
        if path == "disks/unmount":
            for p in self.settings.data["pools"]:
                if any(m["uuid"] == body["uuid"] for m in p["members"]) and self.pools.is_mounted(p):
                    raise ValueError(f"Platte gehört zu Pool '{p['name']}' – zuerst Pool aushängen")
            self.disks.unmount(body["uuid"])
            self.disks.refresh()
            return {"ok": True}
        if path == "format/start":
            self._need_admin()
            return self.diskfmt.start(body.get("device"), body.get("fs", "ntfs"), body.get("label"), body.get("confirm", ""),
                                      body.get("pool") or None)
        if path.startswith("raid/"):
            self.disks.refresh()
            a = path[5:]
            if a == "create":
                self.raid.create(body.get("name", "").strip(), body.get("level"), body.get("devices") or [],
                                 body.get("fs", "ext4"), body.get("confirm", ""))
            elif a == "check":
                self.raid.check(body["name"])
            elif a == "replace":
                self.raid.replace(body["name"], body.get("failed"), body["device"])
            elif a == "delete":
                self.raid.delete(body["name"], body.get("confirm", ""))
            else:
                raise KeyError(path)
            return {"ok": True}
        if path in ("pools/cache", "pools/cache_flush"):
            pool = self.settings.pool(body.get("pool"))
            if not pool:
                raise ValueError("Pool nicht gefunden")
            if path == "pools/cache_flush":
                self.cache.flush(pool)
                return {"ok": True}
            self.disks.refresh()
            return self.cache.set_cfg(pool["id"], body)
        if path == "health/config":
            return self.health.set_cfg(body)
        if path == "health/check":
            self.health.start_check(body["uuid"], bool(body.get("repair")))
            return {"ok": True}
        if path == "health/smart_test":
            self.health.start_smart_test(body["device"], body.get("kind", "long"))
            return {"ok": True}
        if path in ("pools/add_member", "pools/replace_member"):
            self.disks.refresh()
            if path == "pools/add_member":
                self.pools.add_member(body["pool"], body["uuid"], body.get("mode", "pp"))
            else:
                self.pools.replace_member(body["pool"], body["old"], body["uuid"], body.get("mode", "pp"))
                self.health.failed.pop((body["pool"], body["old"]), None)
            started = False
            if self.rep.writable() and self.rep.cfg()["enabled"]:
                try:
                    self.rep.start_job("abgleich", pool_id=body["pool"], full=True)
                    started = True
                except ValueError:
                    pass
            return {"ok": True, "reconcile": started}
        if path.startswith("fm/"):
            return self.fm_post(path[3:], body)
        if path == "term/new":
            self._need_admin()
            return self.term.new(body.get("root"), body.get("path", ""), body.get("cols", 100), body.get("rows", 30))
        if path == "term/run":
            # Admins über die Oberfläche; ohne Benutzerkennung nur HA selbst bzw. die Supervisor-Schnittstelle
            if self.fm.is_admin() is False:
                raise ValueError("Nur für Administratoren")
            return self.term.run(body.get("command", ""), body.get("timeout", 60), body.get("root"), body.get("path", ""))
        if path == "term/kill":
            self._need_admin()
            return self.term.kill(body.get("id", ""))
        if path == "fs/mkdir":
            return self.fs_mkdir(body.get("pool"), body.get("path", ""), body.get("name", ""))
        if path == "links/create":
            return self.links.create(body)
        if path == "links/update":
            return self.links.update(body.get("id"), body)
        if path == "links/delete":
            return self.links.delete(body.get("id"))
        if path == "links/cfg":
            return self.links.set_cfg(body)
        if path == "links/restart_ha":
            from .hass import _sup  # noqa: PLC0415
            _sup("POST", "/core/restart", timeout=30)
            return {"ok": True}
        if path == "links/direct_check":
            return self.links.direct.check(force=True)
        if path == "links/decide":
            r = self.links.decide(body.get("id"), bool(body.get("allow")), body.get("perm"), body.get("days"),
                                  body.get("pool"), body.get("path"), by="RAIDPool")
            self.links._dismiss(r["id"])  # noqa: SLF001
            return r
        if path == "links/request_delete":
            with self.settings.lock:
                self.settings.data["link_requests"] = [r for r in self.links.requests() if r["id"] != body.get("id")]
                self.settings.save()
            return {"ok": True}
        if path == "backup/save":
            return self.backup.save_job(body)
        if path == "backup/delete":
            return self.backup.delete_job(body.get("id"))
        if path == "backup/run":
            return self.backup.run_now(body.get("id"), "check" if body.get("kind") == "check" else "backup")
        if path == "backup/cancel":
            return self.backup.cancel()
        if path == "backup/restore":
            return self.backup.restore(body.get("id"), body.get("snap"), body.get("paths"), body.get("mode", "folder"))
        if path == "backup/password":
            return self.backup.password(body.get("id"))
        if path == "backup/test":
            return self.backup.test_dest(body)
        if path == "backup/ssh_key":
            return {"key": self.backup.ssh_public_key(create=True)}
        if path == "backup/cloud_start":
            return self.backup.cloud_start(body.get("provider"))
        if path == "backup/cloud_finish":
            return self.backup.cloud_finish(body.get("url"), body.get("name"))
        if path == "backup/cloud_cancel":
            return self.backup.cloud_cancel()
        if path == "cloud/login_start":
            return self.cloud.login_start(body.get("provider"))
        if path == "cloud/login_finish":
            return self.cloud.login_finish(body.get("url"), body.get("name"))
        if path == "cloud/relogin":
            return self.cloud.relogin(body.get("id"), body.get("url"))
        if path == "cloud/update":
            return self.cloud.update(body.get("id"), body)
        if path == "cloud/remove":
            return self.cloud.remove(body.get("id"))
        if path == "cloud/cache":
            return self.cloud.set_cache(body.get("gb", 5))
        if path == "cloud/task_save":
            return self.cloud.save_task(body)
        if path == "cloud/task_delete":
            return self.cloud.delete_task(body.get("id"))
        if path == "cloud/task_run":
            return self.cloud.run_now(body.get("id"))
        if path == "cloud/task_cancel":
            return self.cloud.cancel(body.get("id"))
        if path == "cloud/icon":
            return self.cloud.set_icon(body.get("provider"), body.get("data"))
        if path == "mirror/save":
            return self.cloud.mirrors.save(body)
        if path == "mirror/delete":
            return self.cloud.mirrors.delete(body.get("id"))
        if path in ("mirror/fetch", "mirror/online", "mirror/pin", "mirror/unpin", "mirror/sync"):
            mi = self.cloud.mirrors
            groups = {}
            for p in body.get("paths") or [body.get("path") or ""]:
                _, full, _ = self.fm.resolve(body.get("root"), p, must_exist=False)
                m, rel = mi.find(os.path.join(os.path.realpath(os.path.dirname(full)), os.path.basename(full)) if p else os.path.realpath(full))
                if not m:
                    raise ValueError("Dieser Ordner wird nicht mit einer Cloud gespiegelt – zuerst „Ordner-Spiegelung …“ einrichten")
                groups.setdefault(m["id"], []).append(rel)
            res = {}
            for mid, rels in groups.items():
                if path == "mirror/fetch":
                    res = mi.fetch(mid, rels)
                elif path == "mirror/online":
                    res = mi.make_online(mid, rels)
                elif path in ("mirror/pin", "mirror/unpin"):
                    res = mi.pin(mid, rels, path == "mirror/pin")
                else:
                    res = mi.sync_now(mid)
            return res
        if path == "settings/language":
            if body.get("language") not in ("auto", "de", "en"):
                raise ValueError("Ungültige Sprache")
            with self.settings.lock:
                self.settings.data["language"] = body["language"]
                self.settings.save()
            try:
                self.mqtt.republish()
            except Exception:  # noqa: BLE001
                pass
            return {"ok": True}
        if path == "companions/config":
            return self.companions.save_cfg(body)
        if path == "immich/config":
            self._need_admin()
            return self.immich.set_config(body)
        if path == "immich/fav":
            if self.fm.limited():
                raise ValueError("Kein Zugriff")
            return self.immich.favorite(body.get("id"), body.get("on"))
        if path == "plex/act":
            return self.libs["plex"].view.act(body, self.fm.is_admin() is True)
        if path == "paperless/reread":
            if self.fm.limited():
                raise ValueError("Kein Zugriff")
            return self.libs["paperless"].reread(body)
        if path in ("lib/config", "lib/sync"):
            self._need_admin()
            lib = self.libs.get(body.get("lib"))
            if not lib:
                raise ValueError("Unbekannte Mediathek")
            if path == "lib/config":
                return lib.set_config(body)
            lib.synced = 0
            threading.Thread(target=lib.sync, daemon=True).start()
            return {"ok": True}
        if path == "immich/sync":
            self._need_admin()
            self.immich.synced = 0
            threading.Thread(target=self.immich.sync, daemon=True).start()
            return {"ok": True}
        if path == "fulltext/config":
            return self.fulltext.set_cfg(body)
        if path == "mcp/pair_ha":
            return self.mcp.pair_ha(body.get("name"))
        if path == "mcp/config":
            return self.mcp.set_cfg(body)
        if path == "app/pair_code":
            return self.mcp.new_pair_code()
        if path == "app/device_delete":
            return self.mcp.remove_device(body.get("id"))
        if path == "fulltext/folder":
            v = body.get("value")
            return self.fulltext.set_folder(body.get("pool"), body.get("path", ""), None if v in (None, "", "inherit") else bool(v))
        if path == "fulltext/start":
            return self.fulltext.start_now()
        if path == "companions/run":
            return self.companions.start()
        if path == "selftest/start":
            return self.selftest.start("manuell")
        if path == "selftest/answer":
            return self.selftest.answer(VERSION, body.get("choice"))
        if path == "guard":
            pct = int(body.get("pct", 97))
            if not 80 <= pct <= 99:
                raise ValueError("Grenze muss zwischen 80 und 99 % liegen")
            with self.settings.lock:
                self.settings.data["space_guard"] = {"pct": pct}
                self.settings.save()
            return {"ok": True, "pct": pct}
        if path == "report/config":
            return self.report.set_cfg(body)
        if path == "report/send":
            return self.report.send(force=True)
        if path == "disktest/start":
            return self.disktest.start(body.get("device"), body.get("mode"), body.get("confirm", ""))
        if path == "disktest/cancel":
            return self.disktest.cancel(body.get("device"))
        if path == "access/metacache":
            res = self.metacache.set_cfg(body)
            if body.get("enabled"):
                threading.Thread(target=self.metacache.run_once, kwargs={"force": True}, daemon=True).start()
            return res
        if path == "access/webdav":
            return self.webdav.set_cfg(body)
        if path == "access/dlna":
            return self.dlna.set_cfg(body)
        if path == "access/nfs":
            return self.nfs.set_cfg(body)
        if path == "versions/config":
            return self.versions.set_cfg(body)
        if path == "versions/restore":
            return self.versions.restore(body.get("pool"), body.get("path"), body.get("snap"), body.get("mode", "copy"))
        if path == "versions/run":
            threading.Thread(target=self.versions.run_once, daemon=True).start()
            return {"ok": True}
        if path == "integrity/start":
            return self.scrub.start("manuell", pool_id=body.get("pool"), full=bool(body.get("full")))
        if path == "integrity/stop":
            return self.scrub.stop()
        if path == "integrity/config":
            return self.scrub.set_cfg(body)
        if path == "integrity/dismiss":
            return self.scrub.dismiss(body.get("id"))
        if path == "ha/mount_add":
            return self.ha.add_mount(body.get("name"), body.get("usage"), body.get("pool"), body.get("path", ""))
        if path == "ha/mount_remove":
            return self.ha.remove_mount(body.get("name"), bool(body.get("remove_share")))
        if path == "ha/backup_cfg":
            return self.ha.set_backup(body.get("pool"), body.get("path"))
        if path == "ha/backup_delete":
            return self.ha.delete(body.get("backup_id"))
        if path == "ha/install_integration":
            st = self.ha.integration_status()
            if st["installed"] == st["bundled"]:
                import shutil  # noqa: PLC0415
                from .hass import INTEGRATION_DST  # noqa: PLC0415
                shutil.rmtree(INTEGRATION_DST, ignore_errors=True)   # erzwingen: neu kopieren
            self.ha.install_integration()
            self.ha.announce()
            return self.ha.integration_status()
        if path == "ha/files":
            with self.settings.lock:
                for k, key in (("ha", "fm_ha"), ("panel", "fm_panel")):
                    if k in body:
                        self.settings.data[key] = bool(body[k])
                self.settings.save()
            return {"ok": True}
        if path == "ha/rescue_now":
            self.ha.write_rescue()
            return self.ha.rescue_status()
        if path == "ha/dashboard":
            from .dashboard import publish
            return publish(self)
        if path == "rep/config":
            old = self.pools.perf()
            res = self.rep.set_cfg(body)
            new = self.pools.perf()
            for pool in list(self.settings.data["pools"]):
                if old["write_spread"] != new["write_spread"]:
                    self.pools.apply_create_policy(pool)
                if old["read_prefer_awake"] != new["read_prefer_awake"]:
                    self.pools.apply_read_order(pool)
            return res
        if path == "rep/start":
            kw = {}
            if body.get("pool"):
                kw["pool_id"] = body["pool"]
            if body.get("kind") == "entfernen":
                kw["uuid"] = body["uuid"]
            if body.get("kind") == "abgleich" and body.get("full"):
                kw["full"] = True
            self.rep.start_job(body["kind"], **kw)
            return {"ok": True}
        if path == "rep/cancel":
            self.rep.cancel.set()
            return {"ok": True}
        if path == "rep/resolve":
            pool = self.settings.pool(body.get("pool"))
            if not pool:
                raise ValueError("Pool nicht gefunden")
            res = self.rep.resolve(pool, body["path"], body.get("uuid"))
            self.scrub.forget_file(pool["id"], body["path"])
            return {"result": res}
        if path.startswith("smb/"):
            action = path[4:]
            if action == "config":
                return self.smb.set_cfg(body)
            if action == "share/save":
                res = self.smb.save_share(body)
                self.nfs.apply()
                return res
            if action == "share/remove":
                self.smb.remove_share(body["id"])
                self.nfs.apply()
            elif action == "user/add":
                self.smb.add_user(body.get("name"), body.get("password"), body.get("ha", False), body.get("display", ""),
                                  body.get("logins") or [])
            elif action == "user/password":
                self.smb.set_password(body["name"], body.get("password"))
            elif action == "user/enabled":
                self.smb.set_user_enabled(body["name"], body.get("enabled", True))
            elif action == "direct":
                return self.smb.set_direct(body.get("enabled"), body.get("uuid"), body.get("on"),
                                           body.get("access"), body.get("browseable"))
            elif action == "user/logins":
                self.smb.set_logins(body["name"], body.get("logins") or [])
            elif action == "check_name":
                return {"name": body["name"], "taken_by": self.smb.check_name(body["name"])}
            elif action == "remote_shares":
                return self.smb.remote_shares(body.get("host", ""), body.get("user", ""), body.get("password", ""))
            elif action == "import":
                return self.smb.import_shares(body.get("items") or [], body.get("access") or {})
            elif action == "user/remove":
                self.smb.remove_user(body["name"])
            elif action == "start":
                self.smb.restarts = 0
                self.smb.start()
                if self.smb.error:
                    raise RuntimeError(self.smb.error)
            elif action == "stop":
                self.smb.stop()
            elif action == "restart":
                self.smb.restarts = 0
                self.smb.apply(restart=True)
                if self.smb.error:
                    raise RuntimeError(self.smb.error)
            else:
                raise KeyError(path)
            return {"ok": True}
        if path == "net/save":
            share = self.net.save(body)
            if body.get("mount", True):
                try:
                    self.net.mount(share["id"])
                except Exception as err:  # noqa: BLE001
                    self.disks.refresh()
                    raise RuntimeError(f"Gespeichert, aber Einhängen fehlgeschlagen: {err}") from err
            self.disks.refresh()
            return share
        if path == "net/remove":
            self.net.remove(body["id"])
            self.disks.refresh()
            return {"ok": True}
        if path.startswith("inbox/"):
            a = path[6:]
            if a == "config":
                return self.inbox.set_config(body)
            if a == "apply":
                return self.inbox.apply(None if body.get("all") else body.get("ids") or [])
            if a == "skip":
                return self.inbox.skip(body.get("ids") or [])
            if a == "replan":
                return self.inbox.replan(body["id"], body.get("kind"), body.get("title"))
            if a == "undo":
                return self.inbox.undo(body["id"])
            if a == "scan":
                threading.Thread(target=self.inbox.scan, daemon=True).start()
                return {"ok": True}
            if a == "existing":
                return self.inbox.include_existing()
            if a == "ai_pull":
                return self.inbox.ai.pull()
            if a == "ai_run":
                return self.inbox.ai_all(fresh=bool(body.get("fresh")))
            if a == "password":
                return self.inbox.password(body.get("id"), body.get("password"))
        if path.startswith("sorter/"):
            a = path[7:]
            if a == "profile":
                return self.sorter.save_profile(body)
            if a == "profile_delete":
                return self.sorter.delete_profile(body["id"])
            if a == "learn":
                return self.sorter.learn(body["profile"], body.get("cls"), body.get("key"), body.get("name"))
            if a == "lists":
                from .sorter import save_lists  # noqa: PLC0415
                return save_lists(body.get("data") if "data" in body else body)
            if a == "profile_import":
                return self.sorter.import_profile(body.get("data"), body.get("pool") or None,
                                                  body.get("fallback_pool") or None, body.get("replace") or None)
            if a == "preview":
                return self.sorter.preview_start(body["id"], body.get("mode") or "all")
            if a == "item":
                return self.sorter.set_item(body["plan"], body.get("i"), body.get("skip"), body.get("dst_dir"),
                                            body.get("all_rule"))
            if a == "apply":
                return self.sorter.apply(body["plan"])
            if a == "cancel":
                return self.sorter.cancel()
            if a == "undo":
                return self.sorter.undo(body["run"])
            raise KeyError(path)
        if path == "dupes/start":
            self.dupes.start("manuell", folders=body.get("folders"), within=body.get("within", False))
            return {"ok": True}
        if path == "dupes/stop":
            self.dupes.stop_scan()
            return {"ok": True}
        if path == "dupes/config":
            return self.dupes.set_cfg(body)
        if path == "dupes/ignore":
            self.dupes.ignore(body["hashes"], body["kind"], body.get("note", ""))
            return {"ok": True}
        if path == "dupes/delete":
            return self.dupes.delete_async(body["items"])
        if path == "dupes/smart_delete":
            r = self.dupes.select_smart({"pool": body["pool"], "path": body.get("path", ""), "sub": True},
                                        int(body.get("depth", 2)), 0)
            return self.dupes.delete_async([{"pool": i["pool"], "path": i["path"]} for i in r["items"]])
        if path == "dupes/select":
            if body.get("kind") == "pattern":
                return self.dupes.select_pattern()
            return self.dupes.select_folder(body["pool"], body.get("path", ""), body.get("mode", "mark"),
                                            body.get("sub", True))
        if path == "dupes/trash_action":
            return self.dupes.trash_action(body.get("stamp"), body["action"], body.get("paths"), body.get("stamps"))
        if path == "dupes/purge":
            if self.options["read_only"]:
                raise ValueError("Schreibschutz aktiv")
            self.dupes.purge_trash(int(body.get("days", 0)))
            return {"ok": True}
        if path == "disks/power":
            self.power.set(body["key"], body["mode"], body.get("minutes"))
            return {"ok": True}
        if path == "smart/refresh":
            self.smart.refresh_all(self.disks.disks, wake=bool(body.get("wake")))
            return {"ok": True}
        if path == "pools/create":
            self.disks.refresh()
            return self.pools.create(body["name"].strip(), body["members"], body.get("default_target", 1),
                                     adopt=body.get("adopt", False))
        pool = self.settings.pool(body.get("pool"))
        if not pool:
            raise ValueError("Pool nicht gefunden")
        if path == "pools/delete":
            self.pools.delete(pool["id"])
        elif path == "pools/mount":
            self.pools.mount(pool)
        elif path == "pools/unmount":
            self.pools.unmount(pool)
        elif path == "pools/scan":
            self.pools.start_scan(pool)
        elif path == "pools/target":
            fpath = (body.get("path") or "").strip("/")
            if self.pools.set_target(pool["id"], fpath, body.get("value")):
                # Soll gesenkt: überzählige Kopien darunter sofort entfernen – ohne den Pool neu einzulesen
                self.rep.trim_folder(pool["id"], fpath)
        elif path == "pools/default_target":
            with self.settings.lock:
                pool["default_target"] = max(1, min(int(body["value"]), len(pool["members"])))
                self.settings.save()
            self.pools._aggregate_later(pool)  # noqa: SLF001
        elif path == "pools/adopt_targets":
            self.pools.adopt_targets(pool["id"])
        elif path == "pools/rename":
            with self.settings.lock:
                pool["name"] = body["name"].strip() or pool["name"]
                self.settings.save()
        else:
            raise KeyError(path)
        return {"ok": True}


def _int(txt):
    try:
        return int(txt)
    except (TypeError, ValueError):
        return None


def _caps(txt):
    """Was der Player des Geräts zusätzlich abspielen kann (vom Browser gemeldet)."""
    return frozenset(c for c in (txt or "").split(",") if c in ("hevc", "hevc10", "vp9", "av1"))


PLAY = ("/api/fm/raw", "/api/fm/stream", "/api/fm/subs", "/api/fm/vframe", "/api/fm/probe", "/api/fm/keyat")


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        server_version = "RAIDPool/" + VERSION

        def log_message(self, fmt, *args):
            log.debug("http: " + fmt, *args)

        def _allowed(self):
            from .fileman import REQ  # noqa: PLC0415
            REQ.user = self.headers.get("X-Remote-User-Id")   # vom HA-Ingress gesetzt: wer die Oberfläche benutzt
            # nur reines Lesen für den Player darf Titel über Plex auflösen (fileman.resolve „plexitem“)
            REQ.play = self.command == "GET" and urlparse(self.path).path in PLAY
            if config.DEV or self.client_address[0] in (INGRESS_IP, "127.0.0.1"):
                # Benutzer ohne Admin-Rechte (über den Seitenleisten-Eintrag „Dateien“): nur der Dateimanager
                self.limited = (config.DEV or self.client_address[0] == INGRESS_IP) and app.fm.is_admin() is False
                REQ.limited = self.limited
                return True
            self.send_error(403)
            return False

        def _limited_block(self, p, write=False):
            """Für Nicht-Admins nur Dateimanager und Plex (dort entscheidet ihr Plex-Konto). True = abgewiesen."""
            if not getattr(self, "limited", False) or not p.startswith("/api/"):
                return False
            if p.startswith(("/api/fm/", "/api/plex/")) or (p == "/api/me" and not write) or p == "/api/mcp/pair_ha":
                return False
            self._json(403, {"error": "Nur für Administratoren"})
            return True

        def _json(self, code, data):
            body = json.dumps(data, ensure_ascii=False, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _api(self, fn, *args):
            try:
                self._json(200, fn(*args))
            except KeyError as e:
                self._json(404, {"error": f"Unbekannt: {e}"})
            except (ValueError, RuntimeError) as e:
                self._json(400, {"error": str(e)})
            except Exception as e:  # noqa: BLE001
                log.exception("API-Fehler")
                self._json(500, {"error": str(e)})

        # ---- Schnittstelle für die HA-Integration (Backup-Ziel), nur mit Token
        def _hab_ok(self):
            if app.ha.check_token(self.headers.get("X-RAIDPool-Token"), self.headers.get("X-RAIDPool-Integration")):
                return True
            self._json(401, {"error": "Token ungültig"})
            return False

        def _hab_get(self, p, q):
            g = lambda k: (q.get(k) or [""])[0]  # noqa: E731
            if p == "ping":
                lc = app.links.cfg()
                return self._json(200, {"ok": True, "version": VERSION, "server": app.smb.server_name(),
                                        "slug": getattr(app, "addon_slug", None),
                                        "ingress_url": getattr(app, "addon_ingress", None),
                                        "files_panel": bool(app.settings.data.get("fm_panel", True)),
                                        "share_port": (app.links.actual_port
                                                       if lc["enabled"] and app.links.server else None)})
            if p == "list":
                return self._api(lambda: [{k: v for k, v in m.items() if not k.startswith("_")}
                                          for m in app.ha.list_backups()])
            if p == "info":
                try:
                    _, m = app.ha.find(g("id"))
                except KeyError:
                    return self._json(404, {"error": "Backup nicht gefunden"})
                return self._json(200, {k: v for k, v in m.items() if not k.startswith("_")})
            if p == "download":
                try:
                    path, m = app.ha.find(g("id"))
                except KeyError:
                    return self._json(404, {"error": "Backup nicht gefunden"})
                except Exception as e:  # noqa: BLE001
                    return self._json(500, {"error": str(e)})
                size = os.path.getsize(path)
                self.send_response(200)
                self.send_header("Content-Type", "application/x-tar")
                self.send_header("Content-Length", str(size))
                self.end_headers()
                app.ha.transfer = {"kind": "download", "name": m.get("name"), "bytes": 0, "total": size,
                                   "started": time.time()}
                try:
                    with open(path, "rb") as fh:
                        while True:
                            buf = fh.read(1 << 20)
                            if not buf:
                                break
                            self.wfile.write(buf)
                            app.ha.transfer["bytes"] += len(buf)
                except (BrokenPipeError, ConnectionResetError):
                    log.info("Backup-Download abgebrochen")
                finally:
                    app.ha.transfer = None
                return None
            return self._json(404, {"error": "unbekannt"})

        def _download(self, q):
            g = lambda k: (q.get(k) or [""])[0]  # noqa: E731
            try:
                _, _, _, full = app._fs_target(g("pool"), g("path"))  # noqa: SLF001
            except ValueError as e:
                return self._json(400, {"error": str(e)})
            if not os.path.isfile(full):
                return self._json(404, {"error": "Datei nicht gefunden"})
            from urllib.parse import quote  # noqa: PLC0415
            size = os.path.getsize(full)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(size))
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(os.path.basename(full)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            try:
                with open(full, "rb") as fh:
                    while True:
                        buf = fh.read(1 << 20)
                        if not buf:
                            break
                        self.wfile.write(buf)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return None

        def _fm_stream(self, kind, q):
            g = lambda k, d="": (q.get(k) or [d])[0]  # noqa: E731
            from urllib.parse import quote  # noqa: PLC0415
            try:
                if kind == "thumb":
                    full = app.fm.thumb(g("root"), g("path"), int(g("size", "320") or 320))
                    ctype, disp = "image/jpeg", None
                elif kind == "libthumb":   # Cover, Szenenbilder, Profilbilder aus Plex/Siteloader
                    full = app.fm.lib_thumb(g("root"), g("key"), int(g("size", "320") or 320))
                    with open(full, "rb") as fh:
                        head = fh.read(12)
                    ctype = "image/webp" if head[8:12] == b"WEBP" else "image/png" if head.startswith(b"\x89PNG") else "image/jpeg"
                    disp = None
                elif kind == "immthumb":   # Cover/Gesichter aus Immich
                    if app.fm.limited():
                        raise ValueError("Kein Zugriff")
                    full = app.fm.imm_thumb(g("id") or None, g("person") or None, int(g("size", "320") or 320))
                    ctype, disp = "image/jpeg", None
                else:
                    arch = app.fm.in_archive(g("root"), g("path")) if kind == "raw" else None
                    if arch and kind == "raw" and arch[1]:   # Datei in einem Archiv: nur diese eine herausholen
                        from . import archview  # noqa: PLC0415
                        base, full, rel = None, archview.extract(arch[0], arch[1]), g("path")
                    elif kind == "zip" and app.fm.lib(g("root")) and app.fm.lib(g("root")).virtual:
                        return self._lib_zip(g, app.fm.lib(g("root")))
                    else:
                        base, full, rel = app.fm.resolve(g("root"), g("path"))
                    if kind == "zip":
                        return self._fm_zip(g, base, full, rel)
                    if kind == "converted":   # umgewandelte Offline-Kopie (MP4)
                        conv = app.vid.converted(full)
                        if not conv:
                            return self._json(404, {"error": "Noch nicht umgewandelt"})
                        name = os.path.splitext(os.path.basename(full))[0] + ".mp4"
                        full = conv
                    if not os.path.isfile(full):
                        return self._json(404, {"error": "Datei nicht gefunden"})
                    ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
                    if kind != "converted":
                        name = os.path.basename(full) if not (arch and arch[1]) else os.path.basename(arch[1])
                    if g("dl") == "1" or not ctype.split("/")[0] in ("image", "video", "audio") and ctype != "application/pdf":
                        disp = "attachment; filename*=UTF-8''" + quote(name)
                        if g("dl") == "1":
                            ctype = "application/octet-stream"
                    else:
                        disp = "inline; filename*=UTF-8''" + quote(name)
            except ValueError as e:
                return self._json(400, {"error": str(e)})
            except Exception as e:  # noqa: BLE001
                return self._json(500, {"error": str(e)})
            size = os.path.getsize(full)
            start, end = 0, size - 1
            rng = self.headers.get("Range") or ""
            m = re.match(r"bytes=(\d*)-(\d*)$", rng.strip())
            partial = bool(m) and size > 0
            if partial:
                if m.group(1):
                    start = int(m.group(1))
                    end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
                else:
                    start = max(0, size - int(m.group(2) or 0))
                if start > end or start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return None
            self.send_response(206 if partial else 200)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            if partial:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            if disp:
                self.send_header("Content-Disposition", disp)
            self.send_header("Cache-Control", "private, max-age=3600" if kind == "thumb" else "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "sandbox; default-src 'none'; img-src 'self'; media-src 'self'")
            self.end_headers()
            if self.command == "HEAD":
                return None
            try:
                with open(full, "rb") as fh:
                    fh.seek(start)
                    left = end - start + 1
                    while left > 0:
                        buf = fh.read(min(left, 1 << 20))
                        if not buf:
                            break
                        self.wfile.write(buf)
                        left -= len(buf)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return None

        def _lib_zip(self, g, lib):
            """Mehrere Dokumente aus Paperless als ZIP (jedes wird dafür kurz geholt)."""
            import tempfile  # noqa: PLC0415
            import zipfile  # noqa: PLC0415
            from urllib.parse import quote  # noqa: PLC0415
            path = g("path").strip("/")
            names = [x for x in g("names").split("\n") if x] or [x["name"] for x in lib.list(path)[0]]
            files = [f"{path}/{n}" if path else n for n in names]
            files = [f for f in files if lib.is_file(f)]
            if not files:
                raise ValueError("Bitte einzelne Dokumente auswählen")
            if len(files) > 500:
                raise ValueError("Bitte höchstens 500 Dokumente auf einmal")
            with tempfile.TemporaryFile() as tmp:
                with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as zf:
                    for f in files:
                        zf.write(lib.local(f)[1], os.path.basename(f))
                size = tmp.tell()
                tmp.seek(0)
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", str(size))
                self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote((g("zipname") or "Paperless") + ".zip"))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                while chunk := tmp.read(1 << 18):
                    self.wfile.write(chunk)

        def _fm_zip(self, g, base, full, rel):
            import zipfile  # noqa: PLC0415
            from urllib.parse import quote  # noqa: PLC0415
            from .fileman import HIDDEN  # noqa: PLC0415
            names = [x for x in (q2 for q2 in g("names").split("\n")) if x] if g("names") else None
            if not os.path.isdir(full):
                return self._json(404, {"error": "Ordner nicht gefunden"})
            zipname = (g("zipname") or (os.path.basename(full) if rel else "Download")) + ".zip"
            self.close_connection = True
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(zipname))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()

            class _W:
                def __init__(self, w):
                    self.w, self.n = w, 0

                def write(self, b):
                    self.w.write(b)
                    self.n += len(b)
                    return len(b)

                def tell(self):
                    return self.n

                def flush(self):
                    pass

            tops = [os.path.join(full, n) for n in names] if names else [full]
            try:
                with zipfile.ZipFile(_W(self.wfile), "w", zipfile.ZIP_STORED, allowZip64=True) as zf:
                    for top in tops:
                        real = os.path.realpath(top)
                        if not real.startswith(full + os.sep) or not os.path.exists(top):
                            continue
                        anchor = os.path.dirname(top) if names else full
                        if os.path.isfile(top):
                            zf.write(top, os.path.relpath(top, anchor))
                            continue
                        for dp, dirs, files in os.walk(top):
                            dirs[:] = sorted(d for d in dirs if d not in HIDDEN)
                            for f in sorted(files):
                                pth = os.path.join(dp, f)
                                if os.path.islink(pth) or f.startswith(".nas-tmp-"):
                                    continue
                                zf.write(pth, os.path.relpath(pth, anchor))
            except (BrokenPipeError, ConnectionResetError):
                pass
            return None

        def do_HEAD(self):  # noqa: N802
            if not self._allowed():
                return
            u = urlparse(self.path)
            if u.path in ("/api/fm/raw", "/api/fm/thumb"):
                return self._fm_stream(u.path[8:], parse_qs(u.query))
            self.send_error(405)
            return None

        def do_PUT(self):  # noqa: N802
            if not self._allowed():
                return
            u = urlparse(self.path)
            if self._limited_block(u.path, True):
                return None
            if u.path == "/api/fm/upload":
                q = parse_qs(u.query)
                g = lambda k, d="": (q.get(k) or [d])[0]  # noqa: E731
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    return self._json(200, app.fm.upload_chunk(g("root"), g("path"), g("name"), int(g("offset", "0")),
                                                               int(g("total", "0")), self.rfile, length,
                                                               "overwrite" if g("conflict") == "overwrite" else "rename",
                                                               fresh=g("fresh") == "1"))
                except ValueError as e:
                    self.close_connection = True
                    return self._json(400, {"error": str(e)})
            if u.path != "/api/hab/upload":
                self.send_error(404)
                return
            if not self._hab_ok():
                return
            import base64  # noqa: PLC0415
            try:
                meta = json.loads(base64.b64decode(self.headers.get("X-RAIDPool-Meta") or ""))
            except Exception:  # noqa: BLE001
                return self._json(400, {"error": "Metadaten fehlen"})
            chunked = "chunked" in (self.headers.get("Transfer-Encoding") or "").lower()
            length = int(self.headers.get("Content-Length") or 0)
            if not chunked and not length:
                return self._json(400, {"error": "Leerer Upload"})
            self.close_connection = True
            return self._api(app.ha.receive, meta, self.rfile, length, chunked)

        def do_DELETE(self):  # noqa: N802
            if not self._allowed():
                return
            u = urlparse(self.path)
            if self._limited_block(u.path, True):
                return None
            if u.path != "/api/hab/backup" or not self._hab_ok():
                if u.path != "/api/hab/backup":
                    self.send_error(404)
                return
            try:
                return self._api(app.ha.delete, (parse_qs(u.query).get("id") or [""])[0])
            except KeyError:
                return self._json(404, {"error": "Backup nicht gefunden"})

        def do_GET(self):  # noqa: N802
            if not self._allowed():
                return
            u = urlparse(self.path)
            p = u.path
            if self._limited_block(p):
                return None
            if p == "/api/term/ws":
                if app.fm.is_admin() is not True:
                    self.send_error(403)
                    return None
                return app.term.serve_ws(self, (parse_qs(u.query).get("id") or [""])[0])
            if p.startswith("/api/hab/"):
                if not self._hab_ok():
                    return None
                return self._hab_get(p[9:], parse_qs(u.query))
            if p == "/api/diag":
                from .diag import build  # noqa: PLC0415
                body = build(app, VERSION).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Disposition",
                                 f'attachment; filename="raidpool-diagnose-{time.strftime("%Y%m%d-%H%M")}.json"')
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return None
            if p == "/api/fs/download":
                return self._download(parse_qs(u.query))
            if p in ("/api/fm/raw", "/api/fm/thumb", "/api/fm/zip", "/api/fm/converted", "/api/fm/immthumb", "/api/fm/libthumb"):
                return self._fm_stream(p[8:], parse_qs(u.query))
            if p == "/api/fm/stream":
                qq = parse_qs(u.query)
                try:
                    _, full, _ = app.fm.resolve((qq.get("root") or [""])[0], (qq.get("path") or [""])[0])
                    start = max(0.0, float((qq.get("t") or ["0"])[0] or 0))
                    return app.vid.stream(self, full, start, _caps((qq.get("caps") or [""])[0]), _int((qq.get("a") or [""])[0]))
                except ValueError as err:
                    return self._json(400, {"error": str(err)})
            if p in ("/api/fm/subs", "/api/fm/vframe"):   # Untertitel (WebVTT) bzw. Standbild beim Spulen
                qq = parse_qs(u.query)
                try:
                    _, full, _ = app.fm.resolve((qq.get("root") or [""])[0], (qq.get("path") or [""])[0])
                    if p.endswith("subs"):
                        body, ctype = app.vid.subtitle(full, _int((qq.get("i") or ["0"])[0]) or 0), "text/vtt; charset=utf-8"
                    else:
                        body, ctype = app.vid.frame(full, float((qq.get("t") or ["0"])[0] or 0)), "image/jpeg"
                except ValueError as err:
                    return self._json(400, {"error": str(err)})
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "private, max-age=86400")
                self.end_headers()
                self.wfile.write(body)
                return None
            if p.startswith("/api/"):
                return self._api(app.api_get, p[5:], parse_qs(u.query))
            name = "index.html" if p in ("/", "") else p.lstrip("/")
            full = os.path.realpath(os.path.join(WEB_DIR, name))
            if not full.startswith(os.path.realpath(WEB_DIR)) or not os.path.isfile(full):
                self.send_error(404)
                return
            with open(full, "rb") as fh:
                body = fh.read()
            if name == "index.html":
                # Versionsnummer an Skripte/Styles hängen: nach einem Update lädt der Browser sicher die neuen Dateien
                body = re.sub(rb'(src|href)="([\w./-]+\.(?:js|css))"',
                              lambda m: m.group(1) + b'="' + m.group(2) + b"?v=" + VERSION.encode() + b'"', body)
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(full)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            # index.html nie zwischenspeichern, Skripte nur mit passender Versionsnummer
            self.send_header("Cache-Control", "no-cache" if name == "index.html" else "public, max-age=86400")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):  # noqa: N802
            if not self._allowed():
                return
            p = urlparse(self.path).path
            if not p.startswith("/api/"):
                self.send_error(404)
                return
            if self._limited_block(p, True):
                return
            n = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
            except json.JSONDecodeError:
                return self._json(400, {"error": "Ungültiges JSON"})
            return self._api(app.api_post, p[5:], body)

    return Handler


def main():
    app = App()
    app.make_handler = make_handler       # für den Fernzugang (Windows-App, Cloudflare-Tunnel)
    app.start()
    port = int(os.environ.get("NAS_PORT", "8099"))
    server = ThreadingHTTPServer(("0.0.0.0", port), make_handler(app))
    server.daemon_threads = True

    def shutdown(*_):
        app.stop.set()
        app.power.stop.set()
        app.dupes.stop.set()
        app.dupes.cancel.set()
        app.smb.stop_evt.set()
        app.rep.stop.set()
        app.rep.mark_clean()
        app.health.stop.set()
        app.mqtt.stop.set()
        app.cache.stop.set()
        app.links.stop.set()
        app.smb.shutdown()
        try:
            app.cloud.stop()
        except Exception:  # noqa: BLE001
            pass
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    log.info("Weboberfläche auf Port %s bereit", port)
    server.serve_forever()
    time.sleep(0.2)


if __name__ == "__main__":
    main()
