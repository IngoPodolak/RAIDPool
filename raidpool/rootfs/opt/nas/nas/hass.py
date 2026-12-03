"""Verbindung zu Home Assistant: Netzwerkspeicher per Klick, eigenes Backup-Ziel und Notfall-Kopie.

1. Netzwerkspeicher: RAIDPool legt einen internen Samba-Benutzer und eine Freigabe an und trägt sie
   über die Supervisor-API als Netzwerkspeicher (Backup/Medien/Share) ein – über 127.0.0.1.
2. Backup-Ziel: Die mitgelieferte HA-Integration „RAIDPool“ meldet sich als Backup-Speicherort an.
   Backups gehen per HTTP direkt an RAIDPool (kein SMB-Mount, nichts kann beim Neustart hängen).
3. Notfall-Kopie: Die Einstellungen (Pools, Freigaben, Backup-Ordner) liegen zusätzlich auf jeder
   Pool-Platte. Eine frische Installation findet sie und stellt alles wieder her.
"""
import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import tarfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import PureWindowsPath

from . import config

log = logging.getLogger("nas")

SVC_USER = "ha-raidpool"
MOUNT_RE = re.compile(r"^[A-Za-z0-9_]{1,32}$")
USAGES = ("backup", "media", "share")
RESCUE_DIR = ".raidpool"
RESCUE_FILE = "einstellungen.json"
HA_CONFIG = config.ROOT + "/homeassistant"
INTEGRATION_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "integration", "raidpool")
INTEGRATION_DST = HA_CONFIG + "/custom_components/raidpool"
DISCOVERY_SERVICE = "raidpool"


def _sup(method, path, body=None, timeout=60):
    token = os.environ.get("SUPERVISOR_TOKEN")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"http://supervisor{path}", data=data, method=method,
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as err:
        try:
            msg = json.loads(err.read()).get("message") or str(err)
        except Exception:  # noqa: BLE001
            msg = str(err)
        raise RuntimeError(msg) from err
    return (json.loads(raw).get("data") or {}) if raw else {}


def read_backup_meta(path):
    """Metadaten wie Home Assistant sie erwartet (AgentBackup) aus backup.json im Archiv lesen."""
    with tarfile.open(path, "r:") as tf:
        member = None
        for name in ("./backup.json", "backup.json"):
            try:
                member = tf.getmember(name)
                break
            except KeyError:
                continue
        if member is None:
            raise KeyError("backup.json fehlt")
        data = json.loads(tf.extractfile(member).read())
    ha = data.get("homeassistant") or {}
    extra = data.get("extra") or {}
    name = str(data.get("name") or "")
    if PureWindowsPath(name).name != name or name in ("", ".", ".."):
        raise ValueError("Ungültiger Backup-Name")
    return {
        "addons": [{"name": a.get("name"), "slug": a["slug"], "version": a.get("version")}
                   for a in data.get("addons") or []],
        "backup_id": data["slug"],
        "date": extra.get("supervisor.backup_request_date", data["date"]),
        "database_included": bool(ha and "version" in ha and not ha.get("exclude_database", False)),
        "extra_metadata": extra,
        "folders": [f for f in data.get("folders") or [] if f != "homeassistant"],
        "homeassistant_included": bool(ha and "version" in ha),
        "homeassistant_version": ha.get("version") if ha else None,
        "name": name,
        "protected": bool(data.get("protected", False)),
        "size": os.path.getsize(path),
    }


class HaLink:
    def __init__(self, app):
        self.app = app
        self.settings = app.settings
        self.lock = threading.RLock()
        self.last_contact = 0          # letzter Zugriff der Integration
        self.loaded_version = None     # Version der Integration, die in HA gerade läuft
        self.transfer = None           # laufender Upload/Download {kind, name, bytes, total, started}
        self.rescue_state = {}         # uuid -> {ok, time, error}
        self.restored_from = None      # Notfall-Kopie, aus der beim Start wiederhergestellt wurde
        self._rescue_evt = threading.Event()
        self._meta_cache = {}          # pfad -> (mtime, size, meta)

    # ------------------------------------------------------------ Einstellungen
    def cfg(self):
        with self.settings.lock:
            c = self.settings.data.setdefault("ha_link", {})
            changed = False
            if not c.get("token"):
                c["token"] = secrets.token_urlsafe(32)
                changed = True
            if not c.get("svc_password"):
                c["svc_password"] = secrets.token_urlsafe(24)
                changed = True
            c.setdefault("backup", {"pool": None, "path": "HA-Backups"})
            if changed:
                self.settings.save()
            return c

    def check_token(self, token, version=None):
        ok = bool(token) and secrets.compare_digest(str(token), self.cfg()["token"])
        if ok:
            self.last_contact = time.time()
            self.loaded_version = version or self.loaded_version
        return ok

    # ------------------------------------------------------------ interner Samba-Benutzer
    def ensure_user(self):
        smb = self.app.smb
        c = self.cfg()
        user = next((u for u in smb.users() if u["name"] == SVC_USER), None)
        if user is None:
            smb.add_user(SVC_USER, c["svc_password"], display="Home Assistant (automatisch)")
            with self.settings.lock:
                for u in smb.users():
                    if u["name"] == SVC_USER:
                        u["system"] = True
                self.settings.save()
        elif not user.get("enabled", True):
            smb.set_user_enabled(SVC_USER, True)

    def repair_user_password(self):
        """Nach einer Wiederherstellung fehlt die Samba-Passwortdatei – internes Passwort neu setzen."""
        smb = self.app.smb
        if any(u["name"] == SVC_USER for u in smb.users()):
            try:
                smb._set_password(SVC_USER, self.cfg()["svc_password"])   # noqa: SLF001
            except Exception as err:  # noqa: BLE001
                log.warning("Interner Benutzer: Passwort nicht setzbar: %s", err)

    # ------------------------------------------------------------ Netzwerkspeicher in HA
    def _own(self, m):
        ids = self.app.sup_mounts.identities() if getattr(self.app, "sup_mounts", None) else {"127.0.0.1"}
        return str(m.get("server") or "").lower() in ids

    def mounts(self):
        if config.DEV or not os.environ.get("SUPERVISOR_TOKEN"):
            return {"available": False, "mounts": [], "error": "Nur in Home Assistant verfügbar"}
        try:
            data = _sup("GET", "/mounts")
        except Exception as err:  # noqa: BLE001
            return {"available": False, "mounts": [], "error": str(err)}
        shares = {s["name"].lower(): s for s in self.app.smb.shares()}
        res = []
        for m in data.get("mounts") or []:
            if not self._own(m):
                continue
            s = shares.get(str(m.get("share") or "").lower())
            res.append({"name": m.get("name"), "usage": m.get("usage"), "state": m.get("state"),
                        "server": m.get("server"), "share": m.get("share"), "auto": m.get("username") == SVC_USER,
                        "pool": s and s["pool"], "path": s and s["path"]})
        return {"available": True, "mounts": res, "default_backup": data.get("default_backup_mount")}

    def add_mount(self, name, usage, pool_id, path):
        if config.DEV:
            raise RuntimeError("Nur in Home Assistant verfügbar")
        name = (name or "").strip()
        if not MOUNT_RE.match(name):
            raise ValueError("Name: nur Buchstaben, Ziffern und _ (ohne Leerzeichen, max. 32 Zeichen)")
        if usage not in USAGES:
            raise ValueError("Verwendung wählen")
        if not self.settings.pool(pool_id):
            raise ValueError("Pool wählen")
        path = (path or "").strip().strip("/")
        self.ensure_user()
        smb = self.app.smb
        share = next((s for s in smb.shares() if s["name"].lower() == name.lower()), None)
        data = dict(share or {}, name=name, pool=pool_id, path=path,
                    comment=(share or {}).get("comment") or f"Home Assistant – {usage}",
                    enabled=True, recycle=False if share is None else share.get("recycle", False))
        access = dict((share or {}).get("access") or {})
        access[SVC_USER] = "rw"
        data["access"] = access
        smb.save_share(data)
        if usage == "backup" and path:
            self._ensure_duplicated(pool_id, path)
        body = {"name": name, "usage": usage, "type": "cifs", "server": "127.0.0.1", "share": name,
                "username": SVC_USER, "password": self.cfg()["svc_password"]}
        existing = {m["name"] for m in (_sup("GET", "/mounts").get("mounts") or [])}
        time.sleep(1)       # Samba hat die neue Freigabe gerade erst geladen
        if name in existing:
            _sup("PUT", f"/mounts/{name}", {k: v for k, v in body.items() if k != "name"}, timeout=120)
        else:
            _sup("POST", "/mounts", body, timeout=120)
        log.info("Netzwerkspeicher %s (%s) in Home Assistant eingetragen", name, usage)
        return self.mounts()

    def remove_mount(self, name, remove_share=False):
        if config.DEV:
            raise RuntimeError("Nur in Home Assistant verfügbar")
        _sup("DELETE", f"/mounts/{name}", timeout=120)
        if remove_share:
            for s in list(self.app.smb.shares()):
                if s["name"].lower() == str(name).lower():
                    self.app.smb.remove_share(s["id"])
        return self.mounts()

    def _ensure_duplicated(self, pool_id, path):
        """Backups sind wichtig: Ordner mindestens 2× speichern, wenn der Pool genug Platten hat."""
        pool = self.settings.pool(pool_id)
        if not pool or len(pool.get("members") or []) < 2:
            return
        from .index import effective_target  # noqa: PLC0415
        if effective_target(path, pool.get("targets") or {}, pool.get("default_target", 1)) >= 2:
            return
        try:
            self.app.pools.set_target(pool_id, path, 2)
        except Exception as err:  # noqa: BLE001
            log.warning("Duplizierung für %s nicht setzbar: %s", path, err)

    # ------------------------------------------------------------ Backup-Ziel (Integration)
    def backup_cfg(self):
        return self.cfg()["backup"]

    def set_backup(self, pool_id, path):
        if not self.settings.pool(pool_id):
            raise ValueError("Pool wählen")
        path = (path or "").strip().strip("/")
        if not path or ".." in path.split("/"):
            raise ValueError("Ordner angeben")
        with self.settings.lock:
            self.cfg()["backup"] = {"pool": pool_id, "path": path}
            self.settings.save()
        d = self.backup_dir(create=True)
        self._ensure_duplicated(pool_id, path)
        return {"dir": d}

    def backup_dir(self, create=False):
        b = self.backup_cfg()
        pool = self.settings.pool(b.get("pool"))
        if not pool:
            raise RuntimeError("In RAIDPool ist noch kein Backup-Ordner eingestellt (Reiter „Home Assistant“)")
        if not self.app.pools.is_mounted(pool):
            raise RuntimeError(f"Pool {pool['name']} ist nicht eingehängt")
        d = os.path.join(self.app.pools.mountpoint(pool), b["path"])
        if create and not os.path.isdir(d):
            if self.app.options.get("read_only"):
                raise RuntimeError("Schreibschutz (read_only) ist aktiv – Backup-Ordner kann nicht angelegt werden")
            os.makedirs(d, exist_ok=True)
        return d

    def _meta(self, path):
        st = os.stat(path)
        hit = self._meta_cache.get(path)
        if hit and hit[0] == st.st_mtime and hit[1] == st.st_size:
            return hit[2]
        side = path[:-4] + ".metadata.json"
        meta = None
        try:
            with open(side, encoding="utf-8") as fh:
                meta = json.load(fh)
            if meta.get("size") != st.st_size:
                meta = None
        except (OSError, ValueError):
            meta = None
        if meta is None:
            meta = read_backup_meta(path)
        self._meta_cache[path] = (st.st_mtime, st.st_size, meta)
        return meta

    def list_backups(self):
        d = self.backup_dir()
        if not os.path.isdir(d):
            return []
        res = []
        for entry in os.scandir(d):
            if not entry.is_file() or not entry.name.endswith(".tar") or entry.name.startswith("."):
                continue
            try:
                m = dict(self._meta(entry.path))
                m["_file"] = entry.name
                res.append(m)
            except Exception as err:  # noqa: BLE001
                log.debug("Backup %s nicht lesbar: %s", entry.name, err)
        res.sort(key=lambda m: m.get("date") or "", reverse=True)
        return res

    def find(self, backup_id):
        for m in self.list_backups():
            if m["backup_id"] == backup_id:
                return os.path.join(self.backup_dir(), m["_file"]), m
        raise KeyError(backup_id)

    @staticmethod
    def _filename(meta):
        """Wie Home Assistant: '<Name> <Datum>.tar' mit Unterstrichen."""
        date = str(meta.get("date") or "")
        m = re.match(r"(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)(?:\.(\d+))?", date)
        stamp = f"{m[1]}-{m[2]}-{m[3]} {m[4]}.{m[5]} {m[6]}{(m[7] or '0').ljust(6, '0')[:6]}" if m else str(int(time.time()))
        base = "_".join(f"{meta.get('name') or 'Backup'} {stamp}".split())
        base = re.sub(r'[\\/:*?"<>|]', "_", base)
        return base + ".tar"

    def receive(self, meta, rfile, length, chunked):
        """Backup aus dem HTTP-Upload speichern (erst .part, dann umbenennen)."""
        for k in ("backup_id", "name", "date"):
            if not meta.get(k):
                raise ValueError(f"Metadaten unvollständig: {k}")
        d = self.backup_dir(create=True)
        fname = self._filename(meta)
        target = os.path.join(d, fname)
        part = os.path.join(d, "." + fname + ".part")
        total = 0
        self.transfer = {"kind": "upload", "name": meta.get("name"), "bytes": 0, "total": length or meta.get("size"),
                         "started": time.time()}
        try:
            with open(part, "wb") as out:
                if chunked:
                    while True:
                        line = rfile.readline(65537)
                        size = int(line.split(b";")[0].strip() or b"0", 16)
                        if size == 0:
                            rfile.readline()
                            break
                        left = size
                        while left:
                            buf = rfile.read(min(left, 1 << 20))
                            if not buf:
                                raise IOError("Verbindung abgebrochen")
                            out.write(buf)
                            left -= len(buf)
                            total += len(buf)
                            self.transfer["bytes"] = total
                        rfile.readline()
                else:
                    left = length
                    while left:
                        buf = rfile.read(min(left, 1 << 20))
                        if not buf:
                            raise IOError("Verbindung abgebrochen")
                        out.write(buf)
                        left -= len(buf)
                        total += len(buf)
                        self.transfer["bytes"] = total
                out.flush()
                os.fsync(out.fileno())
            meta = dict(meta, size=total)
            os.replace(part, target)
            with open(target[:-4] + ".metadata.json", "w", encoding="utf-8") as fh:
                json.dump(meta, fh, ensure_ascii=False)
        except BaseException:
            try:
                os.unlink(part)
            except OSError:
                pass
            raise
        finally:
            self.transfer = None
        log.info("Backup „%s“ gespeichert (%s MB)", meta.get("name"), total // 1_000_000)
        rep = getattr(self.app, "rep", None)
        if rep:
            b = self.backup_cfg()
            for f in (fname, fname[:-4] + ".metadata.json"):
                try:
                    rep.enqueue(b["pool"], f"{b['path']}/{f}")
                except Exception:  # noqa: BLE001
                    pass
        return {"ok": True, "file": fname, "size": total}

    def delete(self, backup_id):
        path, _ = self.find(backup_id)
        os.unlink(path)
        try:
            os.unlink(path[:-4] + ".metadata.json")
        except OSError:
            pass
        self._meta_cache.pop(path, None)
        log.info("Backup %s gelöscht", os.path.basename(path))
        return {"ok": True}

    def integration_status(self):
        dst_manifest = os.path.join(INTEGRATION_DST, "manifest.json")
        src_manifest = os.path.join(INTEGRATION_SRC, "manifest.json")
        inst = src = None
        try:
            with open(dst_manifest, encoding="utf-8") as fh:
                inst = json.load(fh).get("version")
        except (OSError, ValueError):
            pass
        try:
            with open(src_manifest, encoding="utf-8") as fh:
                src = json.load(fh).get("version")
        except (OSError, ValueError):
            pass
        return {"installed": inst, "bundled": src, "ha_config": os.path.isdir(HA_CONFIG), "loaded": self.loaded_version,
                "restart_needed": bool(self.loaded_version and inst and self.loaded_version != inst),
                "connected": time.time() - self.last_contact < 3 * 3600 if self.last_contact else False,
                "last_contact": int(self.last_contact) or None}

    def install_integration(self, notify=True, only_update=False):
        """Mitgelieferte Integration nach /config/custom_components kopieren (bei neuer Version).

        only_update: beim Start nur eine schon installierte Integration aktualisieren – erstmals installiert
        wird sie nur auf Wunsch (Knopf im Reiter „Home Assistant“)."""
        st = self.integration_status()
        if not st["ha_config"] or not st["bundled"]:
            return False
        if only_update and not st["installed"]:
            return False
        if st["installed"] == st["bundled"]:
            return False
        tmp = INTEGRATION_DST + ".neu"
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(os.path.dirname(INTEGRATION_DST), exist_ok=True)
        shutil.copytree(INTEGRATION_SRC, tmp, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.rmtree(INTEGRATION_DST, ignore_errors=True)
        os.replace(tmp, INTEGRATION_DST)
        log.info("HA-Integration RAIDPool %s installiert (vorher: %s)", st["bundled"], st["installed"] or "keine")
        if notify:
            self._notify(
                "RAIDPool: Backup-Ziel bereit",
                ("Die Integration **RAIDPool** wurde " + ("aktualisiert" if st["installed"] else "installiert") +
                 ". Bitte Home Assistant einmal **neu starten**. Danach erscheint RAIDPool unter "
                 "*Einstellungen → Geräte & Dienste* als gefunden – einmal bestätigen, dann steht RAIDPool "
                 "unter *Einstellungen → System → Backups* als Speicherort zur Verfügung."),
                "raidpool_integration")
        return True

    def announce(self):
        """Integration über die Supervisor-Discovery finden lassen (Token wird mitgeschickt)."""
        if config.DEV or not os.environ.get("SUPERVISOR_TOKEN"):
            return
        try:
            _sup("POST", "/discovery", {"service": DISCOVERY_SERVICE,
                                        "config": {"host": "127.0.0.1", "port": int(os.environ.get("NAS_PORT", "8099")),
                                                   "token": self.cfg()["token"]}})
        except Exception as err:  # noqa: BLE001
            log.info("Discovery für die HA-Integration nicht möglich: %s", err)

    @staticmethod
    def _notify(title, message, nid):
        if config.DEV or not os.environ.get("SUPERVISOR_TOKEN"):
            return
        from .i18n import tr  # noqa: PLC0415
        title, message = tr(title), tr(message)
        try:
            req = urllib.request.Request(
                "http://supervisor/core/api/services/persistent_notification/create",
                data=json.dumps({"title": title, "message": message, "notification_id": nid}).encode(),
                method="POST", headers={"Authorization": f"Bearer {os.environ['SUPERVISOR_TOKEN']}",
                                        "Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=20).close()
        except Exception as err:  # noqa: BLE001
            log.debug("Benachrichtigung nicht möglich: %s", err)

    # ------------------------------------------------------------ Notfall-Kopie auf den Platten
    def _rescue_targets(self):
        seen = set()
        for pool in self.settings.data.get("pools") or []:
            for m in pool.get("members") or []:
                if m["uuid"] in seen:
                    continue
                seen.add(m["uuid"])
                yield m["uuid"], os.path.join(config.DISK_MNT, m["uuid"])

    def _rescue_payload(self):
        with self.settings.lock:
            data = json.loads(json.dumps(self.settings.data))
        (data.get("links_cfg") or {}).pop("cf_token", None)      # Zugangsdaten nicht auf die Platten
        return {"format": 1, "saved": int(time.time()), "version": getattr(self.app, "version", ""),
                "server": self.app.smb.server_name() if getattr(self.app, "smb", None) else "", "settings": data}

    def write_rescue(self):
        payload = json.dumps(self._rescue_payload(), ensure_ascii=False, indent=1)
        digest = hashlib.sha256(payload.split('"settings"', 1)[1].encode()).hexdigest()
        for uuid, mp in self._rescue_targets():
            st = {"time": int(time.time())}
            try:
                if not os.path.ismount(mp) and not config.DEV:
                    raise RuntimeError("nicht eingehängt")
                if not self.app.disks.is_writable(uuid) and not config.DEV:
                    raise RuntimeError("nur lesend eingehängt")
                d = os.path.join(mp, RESCUE_DIR)
                os.makedirs(d, exist_ok=True)
                f = os.path.join(d, RESCUE_FILE)
                if self.rescue_state.get(uuid, {}).get("digest") == digest and os.path.isfile(f):
                    st = dict(self.rescue_state[uuid])
                    self.rescue_state[uuid] = st
                    continue
                with open(f + ".tmp", "w", encoding="utf-8") as fh:
                    fh.write(payload)
                os.replace(f + ".tmp", f)
                with open(os.path.join(d, "LIESMICH.txt"), "w", encoding="utf-8") as fh:
                    fh.write("Notfall-Kopie der RAIDPool-Einstellungen (Pools, Freigaben, Backup-Ordner).\n"
                             "Eine neu installierte RAIDPool-App liest sie automatisch ein. Bitte nicht löschen.\n")
                st.update(ok=True, digest=digest)
            except Exception as err:  # noqa: BLE001
                st.update(ok=False, error=str(err))
            self.rescue_state[uuid] = st

    def schedule_rescue(self):
        self._rescue_evt.set()

    def rescue_loop(self, stop):
        stop.wait(60)
        last = 0
        while not stop.is_set():
            self._rescue_evt.wait(3600)
            if stop.is_set():
                break
            if time.time() - last < 30:          # mehrere Änderungen kurz nacheinander zusammenfassen
                stop.wait(30)
            self._rescue_evt.clear()
            try:
                self.write_rescue()
            except Exception:  # noqa: BLE001
                log.exception("Notfall-Kopie")
            last = time.time()

    def find_rescue(self):
        """Neueste Notfall-Kopie auf allen eingehängten Platten suchen."""
        best = None
        for d in self.app.disks.disks:
            for p in d.get("partitions") or []:
                mp = p.get("mountpoint")
                if not mp:
                    continue
                f = os.path.join(mp, RESCUE_DIR, RESCUE_FILE)
                try:
                    with open(f, encoding="utf-8") as fh:
                        data = json.load(fh)
                except (OSError, ValueError):
                    continue
                if not isinstance(data.get("settings"), dict) or not data["settings"].get("pools"):
                    continue
                if best is None or data.get("saved", 0) > best[0].get("saved", 0):
                    best = (data, p["uuid"])
        return best

    def restore_if_empty(self):
        """Frische Installation ohne Pools: Einstellungen aus der Notfall-Kopie übernehmen."""
        if self.settings.data.get("pools"):
            return False
        found = self.find_rescue()
        if not found:
            return False
        data, uuid = found
        with self.settings.lock:
            restored = data["settings"]
            for u in restored.get("smb_users") or []:
                if u.get("name") != SVC_USER:
                    u["password_missing"] = True      # Samba-Passwörter liegen nicht in der Kopie
            self.settings.data = restored
            self.settings.data.setdefault("pools", [])
            self.settings.save()
        self.restored_from = {"disk": uuid, "saved": data.get("saved"), "version": data.get("version")}
        log.warning("Neuinstallation erkannt: Einstellungen aus der Notfall-Kopie auf Platte %s (Stand %s) "
                    "wiederhergestellt", uuid, time.strftime("%d.%m.%Y %H:%M", time.localtime(data.get("saved", 0))))
        self._notify("RAIDPool: Einstellungen wiederhergestellt",
                     "RAIDPool hat auf den Platten eine Notfall-Kopie gefunden und Pools, Freigaben und den "
                     "Backup-Ordner wiederhergestellt. Passwörter der Freigabe-Benutzer bitte in RAIDPool neu setzen "
                     "(oder ein Home-Assistant-Backup einspielen – dann ist alles wieder wie vorher).",
                     "raidpool_restore")
        return True

    def rescue_status(self):
        res = []
        for uuid, mp in self._rescue_targets():
            st = dict(self.rescue_state.get(uuid) or {})
            st.pop("digest", None)
            if not st:
                try:      # vorhandene Kopie von einem früheren Start
                    st = {"ok": True, "time": int(os.path.getmtime(os.path.join(mp, RESCUE_DIR, RESCUE_FILE)))}
                except OSError:
                    pass
            st["uuid"] = uuid
            res.append(st)
        return {"disks": res, "restored_from": self.restored_from}

    # ------------------------------------------------------------ Status für die Oberfläche
    def status(self):
        b = self.backup_cfg()
        pool = self.settings.pool(b.get("pool"))
        backups, err = [], None
        if pool:
            try:
                backups = [{k: m.get(k) for k in ("backup_id", "name", "date", "size", "protected",
                                                  "homeassistant_version", "_file")} for m in self.list_backups()]
            except Exception as e:  # noqa: BLE001
                err = str(e)
        return {"backup": {"pool": b.get("pool"), "path": b.get("path"), "pool_name": pool and pool["name"],
                           "backups": backups, "error": err, "transfer": self.transfer},
                "integration": self.integration_status(), "rescue": self.rescue_status(),
                "svc_user": SVC_USER, "token": self.cfg()["token"]}


def stream_file(path, wfile, chunk=1 << 20):
    with open(path, "rb") as fh:
        shutil.copyfileobj(fh, wfile, chunk)


