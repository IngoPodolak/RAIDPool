"""Dateimanager: Pools, weitere Platten und Netzwerkfreigaben durchsuchen, kopieren, verschieben, umbenennen,
löschen (Papierkorb), hochladen, Vorschaubilder, Medien-Wiedergabe mit Playlists."""
import datetime as dt
import hashlib
import json
import logging
import mimetypes
import os
import shutil
import sqlite3
import struct
import subprocess
import threading
import time
import uuid as uuidlib

from . import config
from .rawprev import RAW_EXT

log = logging.getLogger("nas")

THUMB_DIR = config.DATA_DIR + "/thumbs"
CACHE_DB = config.DATA_DIR + "/fmcache.db"
RECYCLE = ".nas-recycle"
TRASH_USER = "Dateimanager"
HIDDEN = {".nas-recycle", ".nas-trash", ".raidpool", ".raidpool-versions", ".raidpool-selftest", ".covefs", "$RECYCLE.BIN",
          "System Volume Information", ".nas"}
IMG = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif"}
VID = {".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".wmv", ".flv", ".mpg", ".mpeg", ".m2ts", ".mts", ".ts",
       ".3gp", ".vob", ".ogv", ".divx", ".asf", ".m2v"}
AUD = {".mp3", ".m4a", ".aac", ".flac", ".wav", ".ogg", ".opus"}
CHUNK = 1 << 20


# Home-Assistant-Ordner (wie im File Browser): Name im Dateimanager → Pfad im Add-on
# (Name, mögliche Orte im Container, Beschriftung) – neuere Supervisor-Versionen binden die Ordner der Apps
# unter /app_configs bzw. /apps ein, ältere unter /addon_configs bzw. /addons
HA_AREAS = [("config", ("/homeassistant", "/config_ha"), "Konfiguration"), ("share", ("/share",), "share"),
            ("media", ("/media",), "media"), ("ssl", ("/ssl",), "ssl (nur lesen)"), ("backup", ("/backup",), "Backups"),
            ("addons", ("/addons", "/apps"), "lokale Add-ons"),
            ("addon_configs", ("/addon_configs", "/app_configs"), "Add-on-Einstellungen")]
REQ = threading.local()   # aktueller Ingress-Benutzer (vom Webserver gesetzt)


def ha_area_path(area):
    for a, paths, _ in HA_AREAS:
        if a == area:
            for p in paths:
                if os.path.isdir(config.ROOT + p):
                    return config.ROOT + p
            return config.ROOT + paths[0]
    return None


DOC_THUMB_EXT = {".docx", ".docm", ".dotx", ".xlsx", ".xlsm", ".pptx", ".pptm", ".ppsx", ".potx",
                 ".odt", ".ods", ".odp", ".odg", ".ott", ".otp"}


def _bad_mark(out):
    """Merken, dass für diese Datei keine Vorschau ging – mit Programmversion, damit neue Versionen es erneut versuchen."""
    try:
        with open(out + ".bad", "w") as fh:
            fh.write(_ver())
    except OSError:
        pass


def _ver():
    import sys  # noqa: PLC0415
    m = sys.modules.get("__main__")
    return str(getattr(m, "VERSION", "?"))


def _bad_fresh(out):
    """Gilt die Merkung „keine Vorschau“ noch? Nur für dieselbe Version und höchstens einen Tag – ein Fehler kann
    vorübergehend gewesen sein (Platte beschäftigt, Netzwerkspeicher kurz weg) oder in einer alten Version liegen."""
    b = out + ".bad"
    try:
        st = os.stat(b)
    except OSError:
        return False
    try:
        with open(b) as fh:
            same = fh.read().strip() == _ver()
    except OSError:
        same = False
    if same and time.time() - st.st_mtime < 86400:
        return True
    try:
        os.remove(b)
    except OSError:
        pass
    return False


def kind_of(name, is_dir=False):
    if is_dir:
        return "folder"
    e = os.path.splitext(name)[1].lower()
    if e in IMG or e in RAW_EXT:
        return "image"
    if e in VID:
        return "video"
    if e in AUD:
        return "audio"
    if e == ".pdf":
        return "pdf"
    if e in (".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz"):
        return "archive"
    if e in (".doc", ".docx", ".odt", ".txt", ".md", ".rtf", ".xls", ".xlsx", ".ods", ".csv", ".ppt", ".pptx"):
        return "doc"
    if e in (".bin", ".exe", ".msi", ".sh", ".py", ".js", ".json", ".yaml", ".yml", ".iso", ".img"):
        return "code"
    return "file"


def mp4_duration(path):
    """Dauer eines MP4/MOV aus dem mvhd-Block lesen (ohne ffprobe)."""
    try:
        with open(path, "rb") as fh:
            size = os.fstat(fh.fileno()).st_size
            pos = 0
            while pos < size:
                fh.seek(pos)
                hdr = fh.read(8)
                if len(hdr) < 8:
                    return None
                bsize, btype = struct.unpack(">I4s", hdr)
                head = 8
                if bsize == 1:
                    bsize = struct.unpack(">Q", fh.read(8))[0]
                    head = 16
                elif bsize == 0:
                    bsize = size - pos
                if btype == b"moov":
                    end = pos + bsize
                    p = pos + head
                    while p < end:
                        fh.seek(p)
                        h = fh.read(8)
                        if len(h) < 8:
                            return None
                        s, t = struct.unpack(">I4s", h)
                        if t == b"mvhd":
                            ver = fh.read(1)[0]
                            fh.read(3)
                            if ver == 1:
                                fh.read(16)
                                scale, dur = struct.unpack(">IQ", fh.read(12))
                            else:
                                fh.read(8)
                                scale, dur = struct.unpack(">II", fh.read(8))
                            return round(dur / scale, 1) if scale else None
                        if s < 8:
                            return None
                        p += s
                    return None
                if bsize < 8:
                    return None
                pos += bsize
    except (OSError, struct.error, IndexError):
        return None
    return None


def video_info(path):
    """Abmessungen, Länge, Aufnahmedatum und Gerät eines Videos (ffprobe; ohne ffprobe nur die MP4-Länge)."""
    exe = shutil.which("ffprobe")
    if not exe:
        return {"dur": mp4_duration(path)}
    try:
        r = subprocess.run([exe, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", path],
                           capture_output=True, text=True, timeout=20)
        data = json.loads(r.stdout or "{}")
    except (OSError, subprocess.SubprocessError, ValueError):
        return {"dur": mp4_duration(path)}
    v = next((x for x in data.get("streams", []) if x.get("codec_type") == "video"
              and not (x.get("disposition") or {}).get("attached_pic")), {}) or {}
    fmt = data.get("format") or {}
    tags = {k.lower(): val for k, val in {**(fmt.get("tags") or {}), **(v.get("tags") or {})}.items()}
    out = {}
    w, h = v.get("width"), v.get("height")
    rot = str(tags.get("rotate") or "")
    for sd in v.get("side_data_list") or []:
        if "rotation" in sd:
            rot = str(sd["rotation"])
    if w and h:
        out["w"], out["h"] = (h, w) if rot.lstrip("-") in ("90", "270") else (w, h)
    try:
        out["dur"] = float(fmt.get("duration") or v.get("duration") or 0) or None
    except ValueError:
        pass
    ct = tags.get("com.apple.quicktime.creationdate") or tags.get("creation_time")
    if ct:
        try:
            out["taken"] = int(dt.datetime.fromisoformat(str(ct).replace("Z", "+00:00")).timestamp())
        except ValueError:
            pass
    cam = " ".join(x for x in (tags.get("com.apple.quicktime.make") or tags.get("make"),
                               tags.get("com.apple.quicktime.model") or tags.get("model")) if x)
    if cam:
        out["camera"] = cam
    return out


def exif_info(path):
    """Aufnahmedatum, Größe und Kameradaten eines Fotos (Pillow; RAW-Dateien über den TIFF-Teil)."""
    if os.path.splitext(path)[1].lower() in RAW_EXT:
        from . import rawprev  # noqa: PLC0415
        out = rawprev.info(path)
        out.pop("orientation", None)
        out["raw"] = True
        return out
    try:
        from PIL import ExifTags, Image  # noqa: PLC0415
    except ImportError:
        return {}
    out = {}
    try:
        with Image.open(path) as im:
            out["w"], out["h"] = im.size
            ex = im.getexif()
            if not ex:
                return out
            tags = {ExifTags.TAGS.get(k, k): v for k, v in ex.items()}
            try:
                sub = ex.get_ifd(0x8769)
                tags.update({ExifTags.TAGS.get(k, k): v for k, v in sub.items()})
            except Exception:  # noqa: BLE001
                pass
            if tags.get("Orientation") in (5, 6, 7, 8):
                out["w"], out["h"] = out["h"], out["w"]
            taken = tags.get("DateTimeOriginal") or tags.get("DateTime")
            if isinstance(taken, str):
                try:
                    out["taken"] = int(dt.datetime.strptime(taken[:19], "%Y:%m:%d %H:%M:%S").timestamp())
                except ValueError:
                    pass
            cam = " ".join(str(tags.get(k) or "").strip() for k in ("Make", "Model")).strip()
            if cam:
                mk = str(tags.get("Make") or "").strip()
                if mk and cam.lower().startswith(mk.lower() + " " + mk.lower()):
                    cam = cam[len(mk) + 1:]
                out["camera"] = cam
            if tags.get("LensModel"):
                out["lens"] = str(tags["LensModel"]).strip()
            if tags.get("FNumber"):
                out["fnum"] = round(float(tags["FNumber"]), 1)
            if tags.get("ExposureTime"):
                e = float(tags["ExposureTime"])
                out["exposure"] = f"1/{round(1 / e)} s" if 0 < e < 1 else f"{e:g} s"
            if tags.get("ISOSpeedRatings"):
                out["iso"] = int(tags["ISOSpeedRatings"] if not isinstance(tags["ISOSpeedRatings"], tuple)
                                 else tags["ISOSpeedRatings"][0])
            if tags.get("FocalLength"):
                out["focal"] = f"{float(tags['FocalLength']):g} mm"
    except Exception:  # noqa: BLE001
        pass
    return out


class FileManager:
    def __init__(self, app):
        self.app = app
        self.settings = app.settings
        self.jobs = {}
        self.queue = []  # wartende Auftrags-IDs in Reihenfolge
        self.qlock = threading.Lock()
        self.worker = None
        self.undos = {}   # id -> {"user", "t", "label", "ops": [(jetzt, zurück)]}
        os.makedirs(config.DATA_DIR, exist_ok=True)
        self.db = sqlite3.connect(CACHE_DB, timeout=30, check_same_thread=False)
        self.dblock = threading.Lock()
        self.db.execute("CREATE TABLE IF NOT EXISTS media (path TEXT PRIMARY KEY, size INTEGER, mtime INTEGER, "
                        "taken INTEGER, w INTEGER, h INTEGER, camera TEXT, dur REAL) WITHOUT ROWID")
        self.db.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT)")
        if (self.db.execute("SELECT v FROM meta WHERE k='v'").fetchone() or ["1"])[0] < "2":
            # ab Version 2 werden RAW-Dateien ausgelesen: alte Einträge ohne Aufnahmedatum neu einlesen
            self.db.execute("DELETE FROM media WHERE taken IS NULL")
            self.db.execute("INSERT OR REPLACE INTO meta VALUES ('v', '2')")
        self.db.commit()
        self.filling = False

    # ------------------------------------------------------------ Home Assistant (nur Administratoren)
    def is_admin(self, uid=None):
        """Ist der aktuelle Ingress-Benutzer Administrator? None = unbekannt (kein Benutzer mitgeschickt)."""
        uid = uid if uid is not None else getattr(REQ, "user", None)
        if config.DEV:
            return uid not in ("user", "u2", "u3")   # Testbetrieb: X-Remote-User-Id u2 (anna) / u3 = normaler Benutzer
        if not uid:
            return None
        return uid in self._ha_auth()[0]

    def _ha_auth(self):
        """(Admin-IDs, {Benutzer-ID: Anmeldename}) aus Home Assistant, 2 Minuten zwischengespeichert."""
        now = time.time()
        cache = getattr(self, "_admins", None)
        if not cache or now - cache[0] > 120:
            admins, names = set(), {}
            try:
                if config.DEV:
                    from .smb import ha_users  # noqa: PLC0415
                    names = {u["id"]: u["username"] for u in ha_users()}
                else:
                    from .smb import ha_ws  # noqa: PLC0415
                    for u in ha_ws([{"type": "config/auth/list"}])[0] or []:
                        if u.get("is_owner") or "system-admin" in (u.get("group_ids") or []):
                            admins.add(u.get("id"))
                        if u.get("username"):
                            names[u.get("id")] = u["username"].lower()
            except Exception as err:  # noqa: BLE001
                log.warning("Dateimanager: HA-Benutzer nicht lesbar: %s", err)
            cache = self._admins = (now, admins, names)
        return cache[1], cache[2]

    # ------------------------------------------------------------ Nicht-Admins: nur ihre Freigaben
    def limited(self):
        return bool(getattr(REQ, "limited", False))

    def smb_user(self):
        """Freigabe-Benutzer (SMB), der zum HA-Benutzer gehört: gleicher Name oder als weitere Anmeldung eingetragen."""
        uname = self._ha_auth()[1].get(getattr(REQ, "user", None))
        if not uname:
            return None
        for u in self.settings.data.get("smb_users", []):
            if u.get("enabled", True) and (u["name"] == uname or uname in [x.lower() for x in u.get("logins") or []]):
                return u["name"]
        return None

    def my_shares(self):
        """[(Freigabe, "ro"|"rw")] für den aktuellen Nicht-Admin."""
        me = self.smb_user()
        out = []
        for sh in self.settings.data.get("smb_shares", []):
            if not sh.get("enabled", True) or not self.settings.pool(sh.get("pool")):
                continue
            acc = (sh.get("access") or {}).get(me, "none") if me else "none"
            guest = sh.get("guest", "none")
            best = "rw" if "rw" in (acc, guest) else "ro" if "ro" in (acc, guest) else None
            if best:
                out.append((sh, best))
        return out

    def _share(self, rid):
        for sh, acc in self.my_shares():
            if sh["id"] == rid:
                return sh, acc
        raise ValueError("Kein Zugriff auf diese Freigabe")

    def ha_allowed(self):
        return bool(self.settings.data.get("fm_ha", True)) and self.is_admin() is True

    def ha_areas(self):
        return [(a, ha_area_path(a), label) for a, _, label in HA_AREAS if os.path.isdir(ha_area_path(a))]

    # ------------------------------------------------------------ Orte
    def roots(self):
        out = []
        if self.limited():
            for sh, acc in self.my_shares():
                pool = self.settings.pool(sh["pool"])
                mounted = self.app.pools.is_mounted(pool)
                free = total = None
                if mounted:
                    try:
                        st = os.statvfs(self.app.smb.share_path(sh))
                        free, total = st.f_bavail * st.f_frsize, st.f_blocks * st.f_frsize
                    except OSError:
                        pass
                out.append({"id": "share:" + sh["id"], "name": sh["name"], "kind": "share", "mounted": mounted,
                            "free": free, "total": total, "writable": self._writable("share:" + sh["id"])})
            return {"roots": out, "read_only": bool(self.app.options.get("read_only")), "limited": True,
                    "smb_user": self.smb_user()}
        if self.ha_allowed() and self.ha_areas():
            out.append({"id": "ha", "name": "Home Assistant", "kind": "ha", "mounted": True, "free": None, "total": None, "writable": True})
        for p in self.settings.data["pools"]:
            mounted = self.app.pools.is_mounted(p)
            free = total = None
            if mounted:
                try:
                    st = os.statvfs(self.app.pools.mountpoint(p))
                    free, total = st.f_bavail * st.f_frsize, st.f_blocks * st.f_frsize
                except OSError:
                    pass
            out.append({"id": "pool:" + p["id"], "name": p["name"], "kind": "pool", "mounted": mounted,
                        "free": free, "total": total, "writable": self._writable("pool:" + p["id"])})
        members = {m["uuid"] for p in self.settings.data["pools"] for m in p["members"]}
        for d in self.app.disks.disks:
            if d.get("system"):
                continue
            for pt in d.get("partitions", []):
                if pt["uuid"] in members or not pt.get("mountpoint"):
                    continue
                mp = os.path.join(config.DISK_MNT, pt["uuid"])
                if not os.path.isdir(mp):
                    continue
                try:
                    st = os.statvfs(mp)
                    free, total = st.f_bavail * st.f_frsize, st.f_blocks * st.f_frsize
                except OSError:
                    free = total = None
                net = bool(d.get("network"))
                out.append({"id": "disk:" + pt["uuid"], "name": pt.get("label") or d.get("model") or pt["uuid"][:8],
                            "kind": "net" if net else ("usb" if d.get("transport") == "usb" else "disk"),
                            "mounted": True, "free": free, "total": total,
                            "writable": self._writable("disk:" + pt["uuid"])})
        try:
            out += self.app.cloud.roots()
        except Exception:  # noqa: BLE001
            pass
        imm = getattr(self.app, "immich", None)
        if imm and imm.enabled():
            out.append({"id": "immich", "name": "Immich", "kind": "immich", "mounted": True, "free": None,
                        "total": None, "writable": False, "libs": imm.libraries()})
        if not self.limited():
            for key, lib in self.libs().items():
                try:
                    if lib.enabled():
                        out.append({"id": key, "name": lib.title, "kind": "lib", "icon": lib.icon, "mounted": True,
                                    "free": None, "total": None, "writable": False, "libs": lib.libraries(),
                                    "ai": bool(lib.virtual and lib.ai_on())})
                except Exception as err:  # noqa: BLE001
                    log.debug("%s: %s", key, err)
        return {"roots": out, "read_only": bool(self.app.options.get("read_only"))}

    def _base(self, root):
        kind, _, rid = (root or "").partition(":")
        if self.limited() and kind != "share":
            raise ValueError("Kein Zugriff")
        if kind == "share":
            sh, _ = self._share(rid)
            if not self.app.pools.is_mounted(self.settings.pool(sh["pool"])):
                raise ValueError("Pool ist nicht eingehängt")
            base = self.app.smb.share_path(sh)
            if not os.path.isdir(base):
                raise ValueError("Ordner der Freigabe nicht gefunden")
            return os.path.realpath(base)
        if kind == "pool":
            pool = self.settings.pool(rid)
            if not pool:
                raise ValueError("Pool nicht gefunden")
            if not self.app.pools.is_mounted(pool):
                raise ValueError("Pool ist nicht eingehängt")
            return os.path.realpath(self.app.pools.mountpoint(pool))
        if kind == "disk":
            if not rid or "/" in rid or rid.startswith("."):
                raise ValueError("Ungültige Platte")
            members = {m["uuid"] for p in self.settings.data["pools"] for m in p["members"]}
            if rid in members:
                raise ValueError("Platte gehört zu einem Pool – bitte über den Pool öffnen")
            base = os.path.join(config.DISK_MNT, rid)
            if not os.path.isdir(base):
                raise ValueError("Platte ist nicht eingebunden")
            return os.path.realpath(base)
        if kind == "cloud":
            return self.app.cloud.base(rid)
        if kind == "ha":
            raise ValueError("Bitte einen Ordner von Home Assistant öffnen")
        raise ValueError("Unbekannter Ort")

    def _writable(self, root):
        if root in self.libs() and self.libs()[root].virtual:
            return False   # nur Kopien im Zwischenspeicher – ändern geht nur in der App selbst
        if root == "ha":
            return True
        if self.app.options.get("read_only"):
            return False
        kind, _, rid = root.partition(":")
        if kind == "disk":
            return self.app.disks.is_writable(rid)
        if kind == "share":
            try:
                sh, acc = self._share(rid)
            except ValueError:
                return False
            return acc == "rw" and not (self.app.smb.quota.get(sh["id"]) or {}).get("full")
        return True

    def resolve(self, root, path, must_exist=True, allow_top=False):
        path = (path or "").strip().strip("/")
        parts = path.split("/") if path else []
        if any(x in ("", ".", "..") or "\x00" in x for x in parts):
            raise ValueError("Ungültiger Pfad")
        if root == "plexitem":   # Wiedergabe eines Titels, den der Benutzer in Plex sehen darf: nur lesen
            if not getattr(REQ, "play", False):
                raise ValueError("Kein Zugriff")
            pid, rel = self.app.libs["plex"].view.file(path)
            pool = self.settings.pool(pid)
            if not pool or not self.app.pools.is_mounted(pool):
                raise ValueError("Pool ist nicht eingehängt")
            base = os.path.realpath(self.app.pools.mountpoint(pool))
            full = os.path.join(base, *rel.strip("/").split("/"))
            if not os.path.realpath(full).startswith(base + os.sep) or not os.path.isfile(full):
                raise ValueError("Nicht gefunden")
            return base, full, path
        if self.limited() and not (root or "").startswith("share:"):
            raise ValueError("Kein Zugriff")
        lib = self.lib(root)
        if lib:   # virtuelle Ordner von Plex/Siteloader: Dateien liegen im Pool
            if lib.is_file(path):
                if lib.virtual:
                    b2, full = lib.local(path)
                    return b2, full, path
                pid, rel = lib.resolve(path)
                b2, full, _ = self.resolve("pool:" + pid, rel, must_exist)
                return b2, full, path
            if allow_top:
                return None, None, path
            raise ValueError("Bitte eine Datei öffnen")
        if root == "immich":   # virtuelle Ordner von Immich: Dateien liegen im Pool
            if self.imm_is_file(path):
                pid, rel, _aid = self.app.immich.resolve(path)
                b2, full, _ = self.resolve("pool:" + pid, rel, must_exist)
                return b2, full, path
            if allow_top:
                return None, None, path
            raise ValueError("Bitte ein Foto aus Immich öffnen")
        if root == "ha":
            if not self.ha_allowed():
                raise ValueError("Der Zugriff auf Home Assistant ist nur für Administratoren")
            if not parts:
                if allow_top:
                    return None, None, ""
                raise ValueError("Bitte einen Ordner von Home Assistant öffnen")
            area = ha_area_path(parts[0])
            if not area or not os.path.isdir(area):
                raise ValueError("Nicht gefunden")
            base = os.path.realpath(area)
            parts = parts[1:]
        else:
            base = self._base(root)
        full = os.path.join(base, *parts) if parts else base
        real = os.path.realpath(full)
        if real != base and not real.startswith(base + os.sep):
            raise ValueError("Ungültiger Pfad")
        if must_exist and not os.path.lexists(full):
            raise ValueError("Nicht gefunden")
        return base, full, path

    # ------------------------------------------------------------ Mediatheken (Plex, Siteloader)
    def libs(self):
        return getattr(self.app, "libs", None) or {}

    def lib(self, root):
        lib = self.libs().get(root)
        if not lib:
            return None
        if self.limited():
            raise ValueError("Kein Zugriff")
        return lib

    def lib_thumb(self, root, key, size=320):
        """Cover, Szenenbilder und Profilbilder aus Plex/Siteloader – zwischengespeichert."""
        mine = ""
        if root == "plex" and (key or "").startswith("i:"):   # Bilder der Oberfläche: mit dem Plex-Konto des Benutzers
            lib = self.libs().get(root)
            mine = "|" + str(REQ.user) if lib and lib.view.users.token() else ""
        else:
            lib = self.lib(root)
        if not lib or not key:
            raise ValueError("Kein Bild")
        size = 1920 if size > 640 and key.startswith("i:") else 640 if size > 320 else 320
        h = hashlib.sha1(f"lib|{root}|{key}|{size}{mine}".encode()).hexdigest()
        out = os.path.join(THUMB_DIR, h[:2], h + ".img")
        try:
            if os.path.exists(out) and time.time() - os.path.getmtime(out) < 7 * 86400:
                return out
        except OSError:
            pass
        body, _ct = lib.thumb(key, size)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out + ".tmp", "wb") as fh:
            fh.write(body)
        os.replace(out + ".tmp", out)
        return out

    # ------------------------------------------------------------ Immich
    def imm_is_file(self, path):
        imm = getattr(self.app, "immich", None)
        parent, _, name = (path or "").strip("/").rpartition("/")
        if not imm or not name or "/" not in (path or "").strip("/"):
            return False
        if parent not in imm.views:
            try:
                parts = parent.split("/")
                if parts[0] in ("Alben", "Personen") and len(parts) == 2 or parts[0] == "Orte" and len(parts) == 3 \
                        or parts[0] in ("Zeitachse", "Suche") and len(parts) == 2 or parts[0] in ("Favoriten", "Papierkorb"):
                    imm.list(parent)
            except ValueError:
                return False
        return name in (imm.views.get(parent) or {})

    def _immloc(self, root, rel):
        """Pool-Ort (Pool-ID, Pfad im Pool) für Immich-Abgleich, sonst None."""
        imm = getattr(self.app, "immich", None)
        if not imm or not imm.enabled():
            return None
        kind, _, rid = (root or "").partition(":")
        if kind == "pool":
            return rid, (rel or "").strip("/")
        if kind == "share":
            try:
                sh, _ = self._share(rid)
            except ValueError:
                return None
            return sh["pool"], "/".join(x for x in ((sh.get("path") or "").strip("/"), (rel or "").strip("/")) if x)
        return None

    def _imm_assets(self, root, rel, full):
        """Immich-Fotos unter diesem Pfad (Datei oder Ordner) – [] wenn er nicht zur Immich-Bibliothek gehört."""
        loc = self._immloc(root, rel)
        if not loc or not self.app.immich.to_immich(*loc):
            return []
        if os.path.isdir(full):
            return [a for a in self.app.immich.assets_under(*loc) if not a["trash"]]
        a = self.app.immich.asset_at(*loc)
        return [a] if a and not a["trash"] else []

    def _need_write(self, root):
        if not self._writable(root):
            raise ValueError("Schreibschutz aktiv – hier kann nichts geändert werden")

    def _notify(self, op, full, new=None):
        if op == "rename" and new:
            self.media_moved(full, new)
        try:
            self.app.rep.external_event(op, full, new)
        except Exception:  # noqa: BLE001
            pass

    def media_moved(self, old, new):
        """Umbenannt/verschoben: gespeicherte Foto-/Video-Angaben mitnehmen statt sie neu auszulesen."""
        old, new = old.rstrip("/"), new.rstrip("/")
        try:
            with self.dblock:
                self.db.execute("UPDATE OR REPLACE media SET path=? WHERE path=?", (new, old))
                self.db.execute("UPDATE OR REPLACE media SET path=?||substr(path, ?) WHERE path >= ? AND path < ?",
                                (new, len(old) + 1, old + "/", old + "/\uffff"))
                self.db.commit()
        except sqlite3.Error as e:
            log.debug("Medien-Angaben mitnehmen: %s", e)

    # ------------------------------------------------------------ Lesen
    @staticmethod
    def _entry(e, st):
        is_dir = e.is_dir(follow_symlinks=False)
        return {"name": e.name, "dir": is_dir, "size": None if is_dir else st.st_size,
                "mtime": int(st.st_mtime), "ctime": int(getattr(st, "st_birthtime", st.st_ctime)),
                "atime": int(st.st_atime), "kind": kind_of(e.name, is_dir), "hidden": e.name.startswith(".")}

    def _ha_top(self):
        out = []
        for a, p, label in self.ha_areas():
            try:
                st = os.stat(p)
            except OSError:
                continue
            out.append({"name": a, "dir": True, "size": None, "mtime": int(st.st_mtime), "ctime": int(st.st_ctime),
                        "kind": "folder", "hidden": False, "label": label})
        return out

    def is_top(self, root, rel):
        """Oberste Ebene eines Orts – darf nicht umbenannt, gelöscht oder verschoben werden."""
        if root in self.libs():
            return not self.libs()[root].is_file(rel)
        return not rel or (root == "ha" and "/" not in rel) or root == "immich"

    def in_archive(self, root, path):
        """Pfad zeigt in ein Archiv hinein (oder auf ein Archiv) → (Archivdatei, innerer Pfad), sonst None."""
        from . import archview  # noqa: PLC0415
        if root in ("ha", "immich", "plexitem") or root in self.libs():
            return None
        base, _, _ = self.resolve(root, "", allow_top=True)   # gleiche Zugriffsprüfung wie überall
        if not base:
            return None
        return archview.split(base, path)

    def list(self, root, path, hidden=False):
        lib = self.lib(root)
        if lib:
            path = (path or "").strip("/")
            items, info = lib.list(path)
            return {"root": root, "path": path, "items": items, "lib": info, "writable": False}
        if root == "immich":
            if self.limited():
                raise ValueError("Kein Zugriff")
            path = (path or "").strip("/")
            items = self.app.immich.list(path)
            top = path.split("/")[0] if path else ""
            assets = any(not i["dir"] for i in items)
            info = {"top": top, "assets": assets, "del": assets and top != "Papierkorb",
                    "rename": top == "Alben" and path.count("/") == 0, "drop": top == "Alben" and path.count("/") == 1}
            parts = path.split("/")
            if len(parts) == 2 and top in ("Alben", "Personen"):
                head = {"kind": "Album" if top == "Alben" else "Person"}
                try:
                    for d in self.app.immich.list(top):
                        if d["name"] == parts[1]:
                            head.update(cover=d.get("cover"), face=d.get("face"), sub=d.get("sub"))
                except ValueError:
                    pass
                info["head"] = head
            return {"root": root, "path": path, "items": items, "immich": info,
                    "writable": bool(info["del"] or info["rename"] or info["drop"])}
        arch = self.in_archive(root, path) if not self._exists_dir(root, path) else None
        if arch:   # Archiv wie einen Ordner ansehen (nur lesen)
            from . import archview  # noqa: PLC0415
            items = archview.listing(arch[0], arch[1], kind_of)
            return {"root": root, "path": (path or "").strip("/"), "items": items, "writable": False, "archive": True}
        _, full, path = self.resolve(root, path, allow_top=True)
        if root == "ha" and full is None:
            return {"root": root, "path": "", "items": self._ha_top(), "writable": False}
        if not os.path.isdir(full):
            raise ValueError("Kein Ordner")
        items = []
        with os.scandir(full) as it:
            for e in it:
                if e.name in HIDDEN or e.name.startswith(".nas-tmp-") or e.is_symlink():
                    continue
                if e.name.startswith(".") and not hidden:
                    continue
                try:
                    items.append(self._entry(e, e.stat(follow_symlinks=False)))
                except OSError:
                    continue
        loc = self._immloc(root, path)
        if loc and self.app.immich.to_immich(*loc):   # Fotos im Immich-Papierkorb ausblenden
            gone = self.app.immich.hidden_names(*loc)
            if gone:
                items = [i for i in items if i["dir"] or i["name"] not in gone]
        minfo = None
        if (root or "").split(":")[0] in ("pool", "share"):
            try:   # Speicherorte (Server/Clouds) und Dateien, die nur online liegen
                items, minfo = self.app.cloud.mirrors.annotate(root, os.path.realpath(full), items)
            except Exception as err:  # noqa: BLE001
                log.debug("Speicherorte: %s", err)
        return {"root": root, "path": path, "items": items, "writable": self._writable(root), "mirror": minfo}

    def _exists_dir(self, root, path):
        try:
            _, full, _ = self.resolve(root, path, must_exist=False, allow_top=True)
            return full is None or os.path.isdir(full)
        except ValueError:
            return True   # Fehler wie gewohnt in list() melden

    def tree(self, root, path):
        lib = self.lib(root)
        if lib:
            p = (path or "").strip("/")
            items, _info = lib.list(p)
            return {"root": root, "path": p, "dirs": [{"name": i["name"], "path": f"{p}/{i['name']}".strip("/")}
                                                      for i in items if i["dir"]]}
        if root == "immich":
            items = self.app.immich.list((path or "").strip("/"))
            p = (path or "").strip("/")
            return {"root": root, "path": p, "dirs": [{"name": i["name"], "path": f"{p}/{i['name']}".strip("/")}
                                                      for i in items if i["dir"]]}
        _, full, path = self.resolve(root, path, allow_top=True)
        if root == "ha" and full is None:
            return {"root": root, "path": "", "dirs": [{"name": a, "path": a} for a, _, _ in self.ha_areas()]}
        out = []
        try:
            with os.scandir(full) as it:
                for e in it:
                    if e.name in HIDDEN or e.name.startswith(".") or e.is_symlink():
                        continue
                    try:
                        if e.is_dir(follow_symlinks=False):
                            out.append({"name": e.name, "path": f"{path}/{e.name}".strip("/")})
                    except OSError:
                        continue
        except OSError:
            pass
        out.sort(key=lambda x: x["name"].casefold())
        return {"root": root, "path": path, "dirs": out}

    def info(self, root, path):
        lib = self.lib(root)
        if lib:
            p = (path or "").strip("/")
            if not lib.is_file(p):
                return {"root": root, "path": p, "name": p.rsplit("/", 1)[-1] or lib.title, "dir": True, "kind": "folder",
                        "size": 0, "files": None, "dirs": None, "mtime": 0, "ctime": 0, "atime": 0, "writable": False}
            if lib.virtual:
                return lib.file_info(root, p)
            out = self._info(root, p)
            try:
                out["libinfo"] = lib.info(p)
            except Exception as err:  # noqa: BLE001
                log.debug("%s-Infos: %s", root, err)
            return out
        if root == "immich" and not self.imm_is_file(path):
            p = (path or "").strip("/")
            return {"root": root, "path": p, "name": p.rsplit("/", 1)[-1] or "Immich", "dir": True, "kind": "folder",
                    "size": 0, "files": None, "dirs": None, "mtime": 0, "ctime": 0, "atime": 0, "writable": False}
        out = self._info(root, path)
        try:
            aid = None
            if root == "immich":
                aid = self.app.immich.resolve(path)[2]
            elif not out.get("dir"):
                loc = self._immloc(root, path)
                a = self.app.immich.asset_at(*loc) if loc else None
                aid = a and a["id"]
            if aid:
                out["immich"] = self.app.immich.info(aid)
        except Exception as err:  # noqa: BLE001
            log.debug("Immich-Infos: %s", err)
        return out

    def _info(self, root, path):
        base, full, path = self.resolve(root, path, allow_top=True)
        if root == "ha" and full is None:
            return {"root": root, "path": "", "name": "Home Assistant", "dir": True, "kind": "folder", "size": 0,
                    "files": None, "dirs": len(self.ha_areas()), "mtime": 0, "ctime": 0, "atime": 0, "writable": False}
        st = os.stat(full)
        is_dir = os.path.isdir(full)
        name = os.path.basename(full) if path else self._root_name(root)
        out = {"root": root, "path": path, "name": name, "dir": is_dir, "kind": kind_of(name, is_dir),
               "size": st.st_size, "mtime": int(st.st_mtime), "ctime": int(st.st_ctime), "atime": int(st.st_atime)}
        if is_dir:
            n_files, n_dirs, total, t0 = 0, 0, 0, time.time()
            for dp, dirs, files in os.walk(full):
                dirs[:] = [d for d in dirs if d not in HIDDEN]
                n_dirs += len(dirs)
                for f in files:
                    try:
                        total += os.lstat(os.path.join(dp, f)).st_size
                        n_files += 1
                    except OSError:
                        pass
                if time.time() - t0 > 3:
                    out["partial"] = True
                    break
            out.update(files=n_files, dirs=n_dirs, size=total)
        else:
            k = out["kind"]
            if k == "image":
                out.update(exif_info(full))
            elif k == "video" and os.path.splitext(full)[1].lower() in (".mp4", ".m4v", ".mov"):
                out["duration"] = mp4_duration(full)
            out["mime"] = mimetypes.guess_type(full)[0]
        kind, _, rid = root.partition(":")
        if kind == "pool" and path:
            pool = self.settings.pool(rid)
            disks = []
            try:
                for uuid, branch, ok in self.app.pools.branches(pool):
                    if ok and os.path.lexists(os.path.join(branch, path)):
                        disks.append(self.app.rep._disk_label(uuid))  # noqa: SLF001
            except Exception:  # noqa: BLE001
                pass
            out["disks"] = disks
            if is_dir and not self.limited():
                from .index import effective_target, parent_of  # noqa: PLC0415
                tg = pool.get("targets") or {}
                out["dup"] = {"pool": rid, "own": tg.get(path), "max": max(1, len(pool.get("members") or [])),
                              "inh": effective_target(parent_of(path), tg, pool.get("default_target", 1))}
                try:
                    out["ft"] = dict(self.app.fulltext.folder(rid, path), pool=rid)
                except Exception:  # noqa: BLE001
                    pass
            try:
                tgt = self.app.rep.target_for(pool, path) if hasattr(self.app.rep, "target_for") else None
                if tgt:
                    out["target"] = tgt
            except Exception:  # noqa: BLE001
                pass
            try:
                out["versions"] = len(self.app.versions.list(rid, path)["versions"]) if not is_dir else None
                out["versions_on"] = self.app.versions.enabled_for(rid, path)
            except Exception:  # noqa: BLE001
                pass
            out["links"] = [{"id": lk["id"], "name": lk["name"]} for lk in self.settings.data.get("links", [])
                            if lk.get("pool") == rid and (lk.get("path") or "").strip("/") == path]
            out["shares"] = [s["name"] for s in self.settings.data.get("smb_shares", [])
                             if s["pool"] == rid and (s.get("path") or "") == path]
        out["writable"] = self._writable(root)
        return out

    def _root_name(self, root):
        for r in self.roots()["roots"]:
            if r["id"] == root:
                return r["name"]
        return root

    def _content_hits(self, pid, prefix, q, seen, strip=""):
        """Treffer aus der Inhaltssuche (Text in Dokumenten) – nur aus dem Suchindex, ohne Plattenzugriff."""
        ft = getattr(self.app, "fulltext", None)
        if not ft:
            return []
        try:
            hits = ft.search(q, pid, prefix=(prefix or "").strip("/"), limit=200)["items"]
        except Exception:  # noqa: BLE001
            return []
        out = []
        for h in hits:
            if h["path"] in seen:
                continue
            rp = h["path"][len(strip):].lstrip("/") if strip else h["path"]
            out.append({"path": rp, "name": h["name"], "dir": False, "size": h["size"], "mtime": h["mtime"],
                        "kind": kind_of(rp, False), "snippet": h["snippet"], "hit": "content"})
        return out

    def _imm_hits(self, root, path, q):
        """Treffer der Immich-Suche nach Bildinhalt, wenn hier Immich-Fotos liegen (z. B. „Hund am Strand“)."""
        loc = self._immloc(root, path)
        imm = getattr(self.app, "immich", None)
        if not loc or not imm:
            return []
        libs = [m for m in imm._maps() if m["pool"] == loc[0]]
        if not any(not m["path"] or (loc[1] + "/").startswith(m["path"] + "/") or (m["path"] + "/").startswith(loc[1] + "/")
                   for m in libs):
            return []
        try:
            hits = imm.smart_hits(q, loc[0], loc[1])[:60]
        except Exception as err:  # noqa: BLE001
            log.debug("Immich-Suche: %s", err)
            return []
        strip = loc[1][:len(loc[1]) - len(path.strip("/"))].strip("/") if root.startswith("share:") else ""
        if root.startswith("share:"):
            sh, _ = self._share(root[6:])
            strip = (sh.get("path") or "").strip("/")
        out = []
        for h in hits:
            rp = h["path"][len(strip):].lstrip("/") if strip else h["path"]
            out.append({"path": rp, "name": h["name"], "dir": False, "size": h["size"], "mtime": h["mtime"],
                        "kind": h["kind"], "hit": "image"})
        return out

    def search(self, root, path, q, limit=500):
        words = [w.casefold() for w in (q or "").split() if w.strip()][:6]
        if not words:
            return {"results": []}
        if root == "ha" and not (path or "").strip("/"):
            res = []
            for a, _, _ in self.ha_areas():
                r = self.search(root, a, q, limit)
                res += r["results"]
            return {"results": res[:limit], "source": "live"}
        lib = self.lib(root)
        if lib:
            res = lib.search(" ".join((q or "").split()[:6]))
            return {"results": res, "source": root, "content": sum(1 for x in res if x.get("hit") == "content")}
        if root == "immich":   # Suche nach Bildinhalt (Immich)
            q = " ".join(words)
            items = self.app.immich.list("Suche/" + q)
            return {"results": [{"path": f"Suche/{q}/{i['name']}", "name": i["name"], "dir": False, "size": i["size"],
                                 "mtime": i["mtime"], "kind": i["kind"], "hit": "image", "imm": i["imm"]} for i in items],
                    "source": "immich"}
        base, full, path = self.resolve(root, path)
        kind, _, rid = root.partition(":")
        res = []
        imgs = self._imm_hits(root, path, q)
        if kind == "share":
            sh, _ = self._share(rid)
            pre = (sh.get("path") or "").strip("/")
            for r in self.app.index.search([sh["pool"]], q, prefix="/".join(x for x in (pre, path) if x), limit=limit):
                rp = r["path"][len(pre):].lstrip("/") if pre else r["path"]
                if any(x in HIDDEN for x in rp.split("/")) or (pre and not r["path"].startswith(pre + "/")):
                    continue
                res.append({"path": rp, "name": rp.rsplit("/", 1)[-1], "dir": r["dir"],
                            "size": r.get("size") if not r["dir"] else None, "mtime": r.get("mtime"),
                            "kind": kind_of(rp, r["dir"])})
            ct = self._content_hits(sh["pool"], "/".join(x for x in (pre, path) if x), q, {(pre + "/" + x["path"]).strip("/") for x in res}, strip=pre)
            seen = {x["path"] for x in res + ct}
            imgs = [x for x in imgs if x["path"] not in seen]
            if res or ct or imgs:
                return {"results": res + ct + imgs, "source": "index", "content": len(ct), "image": len(imgs)}
        if kind == "pool":
            for r in self.app.index.search([rid], q, prefix=path, limit=limit):
                if any(x in HIDDEN for x in r["path"].split("/")):
                    continue
                res.append({"path": r["path"], "name": r["path"].rsplit("/", 1)[-1], "dir": r["dir"],
                            "size": r.get("size") if not r["dir"] else None, "mtime": r.get("mtime"),
                            "kind": kind_of(r["path"], r["dir"])})
            ct = self._content_hits(rid, path, q, {x["path"] for x in res})
            seen = {x["path"] for x in res + ct}
            imgs = [x for x in imgs if x["path"] not in seen]
            if res or ct or imgs:
                return {"results": res + ct + imgs, "source": "index", "content": len(ct), "image": len(imgs)}
        deadline = time.time() + 5
        for dp, dirs, files in os.walk(full):
            dirs[:] = [d for d in dirs if d not in HIDDEN and not d.startswith(".")]
            rel_dir = os.path.relpath(dp, base)
            rel_dir = "" if rel_dir == "." else rel_dir
            if root == "ha":
                rel_dir = (path.split("/")[0] + "/" + rel_dir).rstrip("/")
            for name, is_dir in [(d, True) for d in dirs] + [(f, False) for f in files]:
                if all(w in name.casefold() for w in words):
                    try:
                        st = os.lstat(os.path.join(dp, name))
                    except OSError:
                        continue
                    res.append({"path": f"{rel_dir}/{name}".strip("/"), "name": name, "dir": is_dir,
                                "size": None if is_dir else st.st_size, "mtime": int(st.st_mtime),
                                "kind": kind_of(name, is_dir)})
            if len(res) >= limit or time.time() > deadline:
                break
        return {"results": res, "source": "live", "partial": time.time() > deadline}

    # ------------------------------------------------------------ Fotos/Medien mit Aufnahmedatum
    def media(self, root, path, recursive=True, kinds=("image", "video")):
        lib = self.lib(root)
        if lib:
            path = (path or "").strip("/")
            items, _info = lib.list(path)
            return {"root": root, "path": path, "pending": 0,
                    "items": [dict(path=f"{path}/{i['name']}", name=i["name"], kind=i["kind"], size=i["size"],
                                   mtime=i["mtime"], taken=i.get("taken") or i["mtime"], w=i.get("w"), h=i.get("h"),
                                   thumb=i.get("thumb")) for i in items if not i["dir"] and i["kind"] in kinds]}
        if root == "immich":   # Aufnahmedaten kommen direkt aus Immich
            path = (path or "").strip("/")
            items = [dict(path=f"{path}/{i['name']}", name=i["name"], kind=i["kind"], size=i["size"], mtime=i["mtime"],
                          taken=i["taken"], w=i.get("w"), h=i.get("h"), camera=i.get("camera"), imm=i["imm"])
                     for i in self.app.immich.list(path) if not i["dir"] and i["kind"] in kinds]
            return {"root": root, "path": path, "items": items, "pending": 0}
        base, full, path = self.resolve(root, path)
        items, missing, t0 = [], [], time.time()
        with self.dblock:
            cache = {}
        for dp, dirs, files in os.walk(full):
            dirs[:] = sorted(d for d in dirs if d not in HIDDEN and not d.startswith("."))
            for f in files:
                k = kind_of(f)
                if k not in kinds:
                    continue
                p = os.path.join(dp, f)
                try:
                    st = os.lstat(p)
                except OSError:
                    continue
                rel = os.path.relpath(p, base)
                items.append({"path": rel, "name": f, "kind": k, "size": st.st_size, "mtime": int(st.st_mtime),
                              "_key": p, "_sig": (st.st_size, int(st.st_mtime))})
            if not recursive or len(items) >= 20000 or time.time() - t0 > 8:
                break
        with self.dblock:
            for i in range(0, len(items), 500):
                chunk = items[i:i + 500]
                q = "SELECT path, size, mtime, taken, w, h, camera, dur FROM media WHERE path IN (%s)" % ",".join("?" * len(chunk))
                for r in self.db.execute(q, [x["_key"] for x in chunk]):
                    cache[r[0]] = r
        for it in items:
            if it["kind"] == "audio":
                it["taken"] = it["mtime"]
                del it["_key"], it["_sig"]
                continue
            r = cache.get(it["_key"])
            if r and (r[1], r[2]) == it["_sig"]:
                it.update(taken=r[3] or it["mtime"], w=r[4], h=r[5], camera=r[6], duration=r[7])
            else:
                it["taken"] = it["mtime"]
                missing.append((it["_key"], it["kind"], it["_sig"]))
            del it["_key"], it["_sig"]
        if missing and not self.filling:
            threading.Thread(target=self._fill, args=(missing,), daemon=True, name="fm-exif").start()
        return {"root": root, "path": path, "items": items, "pending": len(missing)}

    def meta(self, root, path, want=("media",)):
        """Zusatzspalten der Detailansicht für einen Ordner: Aufnahmedatum, Abmessungen, Länge, Kamera
        (aus dem Zwischenspeicher, Fehlendes wird im Hintergrund gelesen) und bei Pools Kopien/Platten."""
        base, full, rel = self.resolve(root, path)
        out, missing = {}, []
        if (root or "").startswith("cloud:"):   # Cloud: keine Zusatzdaten – würde jede Datei herunterladen
            want = ()
        if "media" in want:
            files = []
            try:
                with os.scandir(full) as it:
                    for e in it:
                        k = kind_of(e.name)
                        if k in ("image", "video", "audio") and e.is_file(follow_symlinks=False):
                            st = e.stat()
                            files.append((e.name, e.path, k, (st.st_size, int(st.st_mtime))))
            except OSError:
                pass
            files = files[:5000]
            cache = {}
            with self.dblock:
                for i in range(0, len(files), 500):
                    chunk = files[i:i + 500]
                    q = "SELECT path, size, mtime, taken, w, h, camera, dur FROM media WHERE path IN (%s)" % ",".join("?" * len(chunk))
                    for r in self.db.execute(q, [x[1] for x in chunk]):
                        cache[r[0]] = r
            for name, p, k, sig in files:
                r = cache.get(p)
                if r and (r[1], r[2]) == sig:
                    out[name] = {"taken": r[3], "w": r[4], "h": r[5], "camera": r[6], "dur": r[7]}
                elif k in ("image", "video"):
                    missing.append((p, k, sig))
            if missing and not self.filling:
                threading.Thread(target=self._fill, args=(missing,), daemon=True, name="fm-exif").start()
        kind, _, rid = (root or "").partition(":")
        if "dirsize" in want and kind in ("pool", "share"):   # Ordnergrößen aus dem Index – kein Durchsuchen der Platten
            pid, prefix = rid, rel
            if kind == "share":
                sh, _ = self._share(rid)
                pid = sh["pool"]
                prefix = "/".join(x for x in ((sh.get("path") or "").strip("/"), rel) if x)
            try:
                for f in self.app.index.children(pid, prefix):
                    d = out.setdefault(f["name"], {})
                    d["dsize"], d["dfiles"], d["dir"] = f.get("bytes") or 0, f.get("files") or 0, True
            except Exception as err:  # noqa: BLE001
                log.debug("Ordnergrößen: %s", err)
        if "copies" in want and kind in ("pool", "share"):
            pid, prefix = rid, rel
            if kind == "share":
                sh, _ = self._share(rid)
                pid = sh["pool"]
                prefix = "/".join(x for x in ((sh.get("path") or "").strip("/"), rel) if x)
            busy = False
            try:
                rows = self.app.index.files_direct(pid, prefix)
                if rows is None:
                    busy = True
                    rows = []
                for r in rows:
                    name = r["path"].rsplit("/", 1)[-1]
                    d = out.setdefault(name, {})
                    d["copies"] = r.get("copies")
                    d["disks"] = [self.app.rep._disk_label(u) for u in (r.get("disks") or "").split(",") if u]  # noqa: SLF001
                # Ordner: wie oft die Dateien darin liegen (von–bis) und das Soll
                for f in self.app.index.children(pid, prefix):
                    d = out.setdefault(f["name"], {})
                    lo, hi = f.get("min_c"), f.get("max_c")
                    if f.get("files"):
                        d["copies"] = lo if lo == hi else f"{lo}–{hi}"
                    d["dir"] = True
            except Exception as err:  # noqa: BLE001
                log.debug("Kopien für die Spalte: %s", err)
            if busy:
                return {"items": out, "pending": len(missing), "busy": True}
        return {"items": out, "pending": len(missing)}

    def _fill(self, missing):
        self.filling = True
        try:
            from .dupes import lower_priority  # noqa: PLC0415
            lower_priority()
            for n, (p, kind, sig) in enumerate(missing):
                try:
                    info = exif_info(p) if kind == "image" else video_info(p) if kind == "video" else {}
                except Exception as err:  # noqa: BLE001 – eine kaputte Datei darf den Rest nicht aufhalten
                    log.debug("Metadaten %s: %s", p, err)
                    info = {}
                dur = info.get("dur") if kind == "video" else None
                with self.dblock:
                    self.db.execute("INSERT OR REPLACE INTO media VALUES (?,?,?,?,?,?,?,?)",
                                    (p, sig[0], sig[1], info.get("taken"), info.get("w"), info.get("h"),
                                     info.get("camera"), dur))
                    if n % 50 == 0:
                        self.db.commit()
            with self.dblock:
                self.db.commit()
        finally:
            self.filling = False

    # ------------------------------------------------------------ Vorschaubilder
    def _pool_of(self, full):
        for p in self.settings.data["pools"]:
            if self.app.pools.is_mounted(p):
                mp = os.path.realpath(self.app.pools.mountpoint(p))
                if full.startswith(mp + os.sep):
                    return "pool:" + p["id"], os.path.relpath(full, mp)
        return None

    def imm_thumb(self, aid=None, person=None, size=320):
        """Vorschaubild aus Immich (Cover, Gesichter, Fotos außerhalb der Pools) – zwischengespeichert."""
        if not aid and not person:
            raise ValueError("Kein Bild")
        size = 640 if size > 320 else 320
        key = hashlib.sha1(f"imm|{aid}|{person}|{size}".encode()).hexdigest()
        out = os.path.join(THUMB_DIR, key[:2], key + ".img")
        try:
            if os.path.exists(out) and (aid or time.time() - os.path.getmtime(out) < 86400):
                return out
        except OSError:
            pass
        body, _ct = self.app.immich.thumb(aid, person, size)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out + ".tmp", "wb") as fh:
            fh.write(body)
        os.replace(out + ".tmp", out)
        return out

    def thumb(self, root, path, size=320):
        lib = self.lib(root)
        if lib and lib.virtual:
            return self.lib_thumb(root, lib.thumb_key(path), size)
        if lib:
            _, full, _ = self.resolve(root, path)
            loc = self._pool_of(full)
            if not loc:
                raise ValueError("Kein Bild")
            return self.thumb(loc[0], loc[1], size)
        if root == "immich":
            try:
                _, full, _ = self.resolve(root, path)
            except ValueError:
                return self.imm_thumb(self.app.immich.resolve(path)[2] if self.imm_is_file(path) else None, None, size)
            return self.thumb(*self._pool_of(full), size) if self._pool_of(full) else self.imm_thumb(
                self.app.immich.resolve(path)[2], None, size)
        _, full, _ = self.resolve(root, path)
        if os.path.isdir(full):
            raise ValueError("Kein Bild")
        st = os.stat(full)
        size = 1600 if size > 800 else (640 if size > 320 else 320)
        video = kind_of(full) == "video"
        if (root or "").startswith("cloud:") and (video or st.st_size > 40_000_000):
            raise ValueError("Keine Vorschau aus der Cloud")   # würde die ganze Datei herunterladen
        if video:   # Videos: an Datei statt Pfad gebunden – Umbenennen/Verschieben auf derselben Platte behält das Bild
            key = hashlib.sha1(f"vid1|{st.st_dev}|{st.st_ino}|{st.st_size}|{st.st_mtime_ns}|{size}".encode()).hexdigest()
        else:
            key = hashlib.sha1(f"v2|{full}|{st.st_size}|{st.st_mtime_ns}|{size}".encode()).hexdigest()
        out = os.path.join(THUMB_DIR, key[:2], key + ".jpg")
        if os.path.exists(out):
            return out
        if _bad_fresh(out):
            raise ValueError("Keine Vorschau möglich")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        if video:
            return self._video_thumb(full, out, size)
        ext = os.path.splitext(full)[1].lower()
        if ext == ".pdf" or ext in DOC_THUMB_EXT:
            return self._doc_thumb(full, out, size, ext)
        from PIL import Image, ImageOps  # noqa: PLC0415
        Image.MAX_IMAGE_PIXELS = 300_000_000
        try:
            return self._make_thumb(full, out, size, Image, ImageOps)
        except Exception as err:  # noqa: BLE001
            _bad_mark(out)
            raise ValueError("Keine Vorschau möglich") from err

    _vsem = threading.BoundedSemaphore(2)   # höchstens 2 Videos gleichzeitig auslesen
    _dsem = threading.BoundedSemaphore(2)   # höchstens 2 Dokumente gleichzeitig

    def _doc_thumb(self, full, out, size, ext):
        """Vorschaubild für Dokumente: PDF = erste Seite (pdftoppm), Office/OpenDocument = das in der Datei
        mitgespeicherte Vorschaubild (PowerPoint, LibreOffice; Word/Excel nur, wenn beim Speichern aktiviert)."""
        from PIL import Image, ImageOps  # noqa: PLC0415
        if not self._dsem.acquire(timeout=20):
            raise ValueError("Vorschau gerade ausgelastet")
        try:
            if os.path.exists(out):
                return out
            tmp = out + f".{os.getpid()}.{threading.get_ident()}.tmp"
            try:
                if ext == ".pdf":
                    exe = shutil.which("pdftoppm")
                    if not exe:
                        raise ValueError("Keine Vorschau möglich")
                    r = subprocess.run([exe, "-f", "1", "-l", "1", "-singlefile", "-jpeg", "-jpegopt", "quality=82",
                                        "-scale-to", str(size), full, tmp], capture_output=True, timeout=40)
                    if r.returncode or not os.path.exists(tmp + ".jpg"):
                        raise ValueError("Keine Vorschau möglich")
                    os.replace(tmp + ".jpg", out)
                    return out
                import io, zipfile  # noqa: E401, PLC0415
                with zipfile.ZipFile(full) as z:
                    names = {n.lower(): n for n in z.namelist()}
                    pick = next((names[n] for n in ("docprops/thumbnail.jpeg", "docprops/thumbnail.jpg", "docprops/thumbnail.png",
                                                    "thumbnails/thumbnail.png") if n in names), None)
                    if not pick:
                        raise ValueError("Kein Vorschaubild in der Datei")
                    data = z.read(pick)
                with Image.open(io.BytesIO(data)) as im:
                    im = ImageOps.exif_transpose(im).convert("RGB")
                    if max(im.size) < size:   # eingebettete Bilder sind klein – nicht künstlich aufblasen über 2×
                        f = min(2.0, size / max(im.size)); im = im.resize((int(im.width * f), int(im.height * f)), Image.LANCZOS)
                    im.thumbnail((size, size))
                    im.save(tmp + ".jpg", "JPEG", quality=85)
                os.replace(tmp + ".jpg", out)
                return out
            except subprocess.TimeoutExpired as err:
                raise ValueError("Vorschau dauert zu lange") from err
            except Exception as err:  # noqa: BLE001
                for f in (tmp + ".jpg",):
                    try:
                        os.remove(f)
                    except OSError:
                        pass
                _bad_mark(out)
                raise ValueError("Keine Vorschau möglich") from err
        finally:
            self._dsem.release()

    def _video_thumb(self, full, out, size):
        """Ein Standbild aus dem Video (bei ~10 % der Länge, repräsentatives Bild statt Schwarzbild) – einmalig, danach aus dem Zwischenspeicher."""
        ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
        if not ffmpeg:
            raise ValueError("Keine Vorschau möglich")
        if not self._vsem.acquire(timeout=20):
            raise ValueError("Vorschau gerade ausgelastet")   # kein .bad – später erneut
        try:
            if os.path.exists(out):
                return out
            dur = 0.0
            if ffprobe:
                try:
                    r = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", full],
                                       capture_output=True, text=True, timeout=15)
                    dur = float((r.stdout or "0").strip() or 0)
                except (OSError, subprocess.SubprocessError, ValueError):
                    dur = 0.0
            pos = min(max(dur * 0.1, 1.0), max(dur - 0.5, 0)) if dur else 1.0
            tmp = out + f".{os.getpid()}.{threading.get_ident()}.tmp.jpg"
            # nur das nächste Schlüsselbild dekodieren – auch bei 4K/HEVC in unter einer Sekunde
            vf = f"scale={size}:{size}:force_original_aspect_ratio=decrease:flags=fast_bilinear"
            cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-skip_frame", "nokey", "-ss", f"{pos:.2f}", "-i", full,
                   "-map", "0:v:0", "-frames:v", "1", "-vf", vf, "-q:v", "4", tmp]
            try:
                r = subprocess.run(cmd, capture_output=True, timeout=45)
                ok = r.returncode == 0 and os.path.exists(tmp) and os.path.getsize(tmp) > 0
                if not ok and pos > 0:
                    cmd[cmd.index("-ss") + 1] = "0"   # kurzes/kaputtes Video: erstes Bild
                    r = subprocess.run(cmd, capture_output=True, timeout=45)
            except subprocess.TimeoutExpired as err:
                raise ValueError("Vorschau dauert zu lange") from err   # kein .bad – nächstes Mal erneut versuchen
            if r.returncode or not os.path.exists(tmp) or not os.path.getsize(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                _bad_mark(out)
                raise ValueError("Keine Vorschau möglich")
            os.replace(tmp, out)
            return out
        finally:
            self._vsem.release()

    @staticmethod
    def _make_thumb(full, out, size, Image, ImageOps):  # noqa: N803
        src, orient = full, None
        if os.path.splitext(full)[1].lower() in RAW_EXT:
            import io  # noqa: PLC0415
            from . import rawprev  # noqa: PLC0415
            data = rawprev.preview_bytes(full)
            if not data:
                raise ValueError("Keine Vorschau in der RAW-Datei")
            src = io.BytesIO(data)
            orient = rawprev.info(full).get("orientation")
        with Image.open(src) as im:
            im.draft("RGB", (size * 2, size * 2))
            if orient in (3, 6, 8) and not (im.getexif() or {}).get(0x0112):
                im = im.rotate({3: 180, 6: 270, 8: 90}[orient], expand=True)
            im = ImageOps.exif_transpose(im)
            im.thumbnail((size, size))
            if im.mode not in ("RGB", "L"):
                im = im.convert("RGB")
            tmp = out + f".{os.getpid()}.{threading.get_ident()}.tmp"
            im.save(tmp, "JPEG", quality=82, optimize=size <= 320)
            os.replace(tmp, out)
        return out

    # ------------------------------------------------------------ Ändern
    def mkdir(self, root, path, name):
        self._need_write(root)
        name = self._clean_name(name)
        _, full, _ = self.resolve(root, path)
        target = os.path.join(full, name)
        if os.path.exists(target):
            raise ValueError("Gibt es schon")
        os.mkdir(target)
        return {"ok": True, "name": name}

    @staticmethod
    def _clean_name(name):
        name = (name or "").strip()
        if not name or name in (".", "..") or "/" in name or "\x00" in name or len(name) > 255:
            raise ValueError("Ungültiger Name")
        return name

    def rename(self, root, path, new):
        if root == "immich":
            parts = (path or "").strip("/").split("/")
            if len(parts) == 2 and parts[0] == "Alben":
                self.app.immich.rename_album(self.app.immich._name_id("Alben", parts[1]), self._clean_name(new))
                self.app.immich.names.pop("Alben", None)
                return {"ok": True, "immich": True}
            raise ValueError("In Immich können nur Alben umbenannt werden")
        self._need_write(root)
        new = self._clean_name(new)
        _, full, rel = self.resolve(root, path)
        imm = self._imm_assets(root, rel, full)
        if imm:
            if not os.path.isdir(full):
                raise ValueError("Fotos in der Immich-Bibliothek benennt Immich selbst – bitte nicht umbenennen")
            al = self.app.immich.album_of_folder(*self._immloc(root, rel))
            if not al:
                raise ValueError("Zu diesem Ordner gibt es kein Album in Immich")
            self.app.immich.rename_album(al["id"], new)
            return {"ok": True, "immich": True,
                    "msg": f"Album in Immich umbenannt – Immich verschiebt die Dateien gleich nach „{new}“"}
        if self.is_top(root, rel):
            raise ValueError("Der Hauptordner kann nicht umbenannt werden")
        target = os.path.join(os.path.dirname(full), new)
        if os.path.exists(target) and os.path.normcase(target) != os.path.normcase(full):
            raise ValueError("Gibt es schon")
        os.rename(full, target)
        self._notify("rename", full, target)
        return {"ok": True, "undo": self._undo_add(f"Umbenennen in „{new}“", [(target, full)])}

    def delete(self, root, paths, permanent=False):
        if root == "immich":   # aus den virtuellen Ordnern: in den Papierkorb von Immich
            ids = [self.app.immich.resolve(p)[2] for p in paths]
            self.app.immich.trash(ids)
            return {"ok": True, "deleted": len(ids), "immich": len(ids)}
        self._need_write(root)
        done = 0
        ops = []
        imm_ids = []
        for p in paths:
            base, full, rel = self.resolve(root, p)
            imm = self._imm_assets(root, rel, full) if not self.is_top(root, rel) else []
            if imm:   # gehört zu Immich: dort in den Papierkorb, die Datei bleibt bis Immich ihn leert
                imm_ids += [a["id"] for a in imm]
                done += 1
                continue
            if self.is_top(root, rel):
                raise ValueError("Der Hauptordner kann nicht gelöscht werden")
            if root == "ha":   # HA-Ordner: Papierkorb im Add-on statt im Konfigurationsordner
                base = os.path.join(config.DATA_DIR, "ha-papierkorb")
                os.makedirs(base, exist_ok=True)
            elif root.startswith("share:"):   # Freigabe: in den Papierkorb des Pools
                sh, _ = self._share(root[6:])
                base = os.path.realpath(self.app.pools.mountpoint(self.settings.pool(sh["pool"])))
                rel = os.path.relpath(full, base)
            if permanent:
                if os.path.isdir(full) and not os.path.islink(full):
                    shutil.rmtree(full)
                else:
                    os.remove(full)
            else:
                dst = os.path.join(base, RECYCLE, TRASH_USER, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                if os.path.lexists(dst):
                    stem, ext = os.path.splitext(dst)
                    dst = f"{stem} ({time.strftime('%Y-%m-%d %H-%M-%S')}){ext}"
                try:
                    os.rename(full, dst)
                except OSError:
                    shutil.move(full, dst)
                ops.append((dst, full))
                self._trash_log(os.path.join(base, RECYCLE), dst, rel)
            self._notify("delete", full)
            done += 1
        if imm_ids:
            self.app.immich.trash(imm_ids)
        self._trash_memo = None
        res = {"ok": True, "deleted": done, "permanent": permanent}
        if imm_ids:
            res["immich"] = len(imm_ids)
        if ops:
            res["undo"] = self._undo_add(f"{done} Element(e) gelöscht", ops)
        return res

    # ------------------------------------------------------------ Ordner-Vorschau (Symbole wie bei Arke)
    def peek(self, root, paths, n=3):
        """Für Ordnerkacheln: die ersten Bilder/Videos darin (für kleine Vorschaubilder auf dem Ordner)."""
        out = {}
        for p in (paths or [])[:200]:
            try:
                _base, full, _rel = self.resolve(root, p)
                got = []
                with os.scandir(full) as it:
                    for k, e in enumerate(it):
                        if k > 300 or len(got) >= n:
                            break
                        if e.name.startswith(".") or not e.is_file(follow_symlinks=False):
                            continue
                        if kind_of(e.name) in ("image", "video"):
                            got.append({"rel": (p.rstrip("/") + "/" + e.name) if p else e.name, "kind": kind_of(e.name)})
                out[p] = got
            except (OSError, ValueError):
                out[p] = []
        return {"peek": out}

    # ------------------------------------------------------------ Papierkorb (Ansicht)
    TRASH_INDEX = ".index.jsonl"

    def _trash_log(self, rb, dst, rel):
        """Gelöschtes vermerken: ursprünglicher Ort und Zeitpunkt (für die Papierkorb-Ansicht)."""
        try:
            with open(os.path.join(rb, self.TRASH_INDEX), "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"dst": os.path.relpath(dst, rb), "rel": rel, "t": int(time.time())}, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def _trash_bases(self):
        if self.limited():
            return []
        out = []
        for p in self.settings.data["pools"]:
            if not self.app.pools.is_mounted(p):
                continue
            try:
                base = os.path.realpath(self.app.pools.mountpoint(p))
            except Exception:  # noqa: BLE001
                continue
            rb = os.path.join(base, RECYCLE)
            if os.path.isdir(rb):
                out.append((p, base, rb))
        return out

    @staticmethod
    def _du(path):
        if not os.path.isdir(path) or os.path.islink(path):
            try:
                return os.lstat(path).st_size
            except OSError:
                return 0
        n = 0
        for dp, _dn, fn in os.walk(path):
            for f in fn:
                try:
                    n += os.lstat(os.path.join(dp, f)).st_size
                except OSError:
                    pass
        return n

    def trash_list(self, limit=5000):
        now = time.time()
        memo = getattr(self, "_trash_memo", None)
        if memo and now - memo[0] < 20:
            return memo[1]
        items = []
        for p, base, rb in self._trash_bases():
            idx = {}
            try:
                with open(os.path.join(rb, self.TRASH_INDEX), encoding="utf-8") as fh:
                    for ln in fh:
                        try:
                            e = json.loads(ln)
                            idx[e["dst"]] = e
                        except (ValueError, KeyError):
                            pass
            except OSError:
                pass
            seen = set()
            for d, e in idx.items():
                full = os.path.join(rb, d)
                if not os.path.lexists(full):
                    continue
                seen.add(full)
                isdir = os.path.isdir(full) and not os.path.islink(full)
                items.append({"id": p["id"] + ":" + d, "name": os.path.basename(d), "dir": isdir, "pool": p["name"],
                              "orig": "/".join([p["name"]] + [x for x in os.path.dirname(e.get("rel", "")).split("/") if x]),
                              "t": e.get("t") or 0, "size": self._du(full)})
            # ältere Einträge ohne Vermerk: jede Datei einzeln, Ort aus dem Pfad im Papierkorb
            for dp, dn, fn in os.walk(rb):
                dn[:] = [x for x in dn if os.path.join(dp, x) not in seen]
                for f in fn:
                    full = os.path.join(dp, f)
                    if full in seen or (dp == rb and f == self.TRASH_INDEX):
                        continue
                    try:
                        st = os.lstat(full)
                    except OSError:
                        continue
                    d = os.path.relpath(full, rb)
                    parts = d.split(os.sep)
                    items.append({"id": p["id"] + ":" + d, "name": f, "dir": False, "pool": p["name"],
                                  "orig": "/".join([p["name"]] + parts[1:-1]), "t": int(st.st_ctime), "size": st.st_size})
                    if len(items) > limit:
                        break
        items.sort(key=lambda x: -x["t"])
        res = {"items": items[:limit], "count": len(items), "total": sum(x["size"] for x in items)}
        self._trash_memo = (now, res)
        return res

    def _trash_item(self, iid):
        pid, _, d = (iid or "").partition(":")
        for p, base, rb in self._trash_bases():
            if p["id"] == pid:
                full = os.path.realpath(os.path.join(rb, d))
                if not full.startswith(rb + os.sep):
                    raise ValueError("Ungültiger Eintrag")
                return p, base, rb, d, full
        raise ValueError("Papierkorb nicht gefunden")

    def _trash_forget(self, rb, ds):
        f = os.path.join(rb, self.TRASH_INDEX)
        try:
            with open(f, encoding="utf-8") as fh:
                keep = [ln for ln in fh if not any(f'"dst": {json.dumps(d, ensure_ascii=False)}' in ln for d in ds)]
            with open(f, "w", encoding="utf-8") as fh:
                fh.writelines(keep)
        except OSError:
            pass

    def trash_restore(self, ids):
        if self.app.options.get("read_only") or self.limited():
            raise ValueError("Keine Berechtigung")
        done = 0
        for iid in ids:
            p, base, rb, d, full = self._trash_item(iid)
            rel = None
            try:
                with open(os.path.join(rb, self.TRASH_INDEX), encoding="utf-8") as fh:
                    for ln in fh:
                        try:
                            e = json.loads(ln)
                        except ValueError:
                            continue
                        if e.get("dst") == d:
                            rel = e.get("rel")
            except OSError:
                pass
            if not rel:
                rel = os.sep.join(d.split(os.sep)[1:])   # ohne Vermerk: Pfad unter dem Benutzerordner
            target = os.path.join(base, rel)
            if not os.path.realpath(target).startswith(base + os.sep):
                raise ValueError("Ungültiger Ort")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            if os.path.lexists(target):
                stem, ext = os.path.splitext(target)
                target = f"{stem} (wiederhergestellt){ext}"
            try:
                os.rename(full, target)
            except OSError:
                shutil.move(full, target)
            self._trash_forget(rb, [d])
            self._notify("create", target)
            done += 1
        self._trash_memo = None
        return {"ok": True, "restored": done}

    def trash_purge(self, ids=None, everything=False):
        if self.app.options.get("read_only") or self.limited():
            raise ValueError("Keine Berechtigung")
        done = 0
        if everything:
            for p, base, rb in self._trash_bases():
                for n in os.listdir(rb):
                    full = os.path.join(rb, n)
                    try:
                        shutil.rmtree(full) if os.path.isdir(full) and not os.path.islink(full) else os.remove(full)
                        done += 1
                    except OSError:
                        pass
        else:
            for iid in ids or []:
                p, base, rb, d, full = self._trash_item(iid)
                shutil.rmtree(full) if os.path.isdir(full) and not os.path.islink(full) else os.remove(full)
                self._trash_forget(rb, [d])
                done += 1
        self._trash_memo = None
        return {"ok": True, "deleted": done}

    # ------------------------------------------------------------ Rückgängig
    UNDO_TTL = 3600

    def _undo_add(self, label, ops, uid=None, user=False):
        uid = uid or uuidlib.uuid4().hex[:10]
        now = time.time()
        for k in [k for k, v in self.undos.items() if now - v["t"] > self.UNDO_TTL]:
            self.undos.pop(k, None)
        self.undos[uid] = {"user": getattr(REQ, "user", None) if user is False else user, "t": now, "label": label, "ops": ops}
        return uid

    def undo(self, uid):
        u = self.undos.get(uid)
        if not u:
            raise ValueError("Kann nicht mehr rückgängig gemacht werden")
        if self.limited() and u["user"] != getattr(REQ, "user", None):
            raise ValueError("Nicht erlaubt")
        done, failed = 0, []
        dels = [op for op in u["ops"] if len(op) == 3 and op[0] == "del"]
        for _k, droot, drel in dels:   # Kopien wieder entfernen – in den Papierkorb, nicht endgültig
            try:
                self.delete(droot, [drel])
                done += 1
            except (OSError, ValueError) as e:
                failed.append(f"{drel.rsplit('/', 1)[-1]}: {e}")
        for op in reversed(u["ops"]):
            if len(op) == 3:
                continue
            now_p, back = op
            try:
                if not os.path.lexists(now_p):
                    raise OSError("nicht mehr vorhanden")
                if os.path.lexists(back):
                    raise OSError("am alten Ort liegt schon etwas")
                os.makedirs(os.path.dirname(back), exist_ok=True)
                try:
                    os.rename(now_p, back)
                except OSError:
                    shutil.move(now_p, back)
                self._notify("rename", now_p, back)
                done += 1
            except OSError as e:
                failed.append(f"{os.path.basename(back)}: {e}")
        self.undos.pop(uid, None)
        if failed and not done:
            raise ValueError("Rückgängig nicht möglich – " + "; ".join(failed[:3]))
        return {"ok": True, "done": done, "failed": failed}

    # ------------------------------------------------------------ Kopieren / Verschieben
    def conflicts(self, items, dest_root, dest_path):
        _, dfull, _ = self.resolve(dest_root, dest_path)
        names = []
        for it in items:
            name = os.path.basename((it.get("path") or "").rstrip("/"))
            if os.path.lexists(os.path.join(dfull, name)):
                names.append(name)
        return names

    def _imm_transfer(self, op, items, dest, keep):
        """Fotos der Immich-Bibliothek in ein anderes Album(-Ordner) → Album in Immich ändern statt Dateien bewegen."""
        imm = getattr(self.app, "immich", None)
        if not imm or not imm.enabled():
            return None
        droot, dpath = dest.get("root"), (dest.get("path") or "").strip("/")
        dalbum = None
        if droot == "immich":
            parts = dpath.split("/")
            if len(parts) != 2 or parts[0] != "Alben":
                raise ValueError("In Immich kann nur in ein Album eingefügt werden")
            dalbum = imm._name_id("Alben", parts[1])
        ids, src_album = [], None
        for it in items:
            if it.get("root") == "immich":
                ids.append(imm.resolve(it.get("path"))[2])
                ps = (it.get("path") or "").split("/")
                if ps[0] == "Alben" and len(ps) == 3:
                    src_album = imm._name_id("Alben", ps[1])
                continue
            _, full, rel = self.resolve(it.get("root"), it.get("path"))
            a = self._imm_assets(it.get("root"), rel, full)
            if not a:
                if dalbum:
                    raise ValueError("Nur Fotos, die schon in Immich sind, können einem Album hinzugefügt werden")
                return None
            ids += [x["id"] for x in a]
            if src_album is None and not os.path.isdir(full):
                loc = self._immloc(it.get("root"), os.path.dirname(rel))
                al = imm.album_of_folder(*loc) if loc else None
                src_album = al["id"] if al else None
        if not dalbum:
            loc = self._immloc(droot, dpath)
            if not loc or not imm.to_immich(*loc):
                if any(x.get("root") == "immich" for x in items):
                    return None   # aus Immich heraus kopieren: ganz normal
                if op == "move":
                    raise ValueError("Fotos aus der Immich-Bibliothek bitte kopieren statt verschieben – "
                                     "oder in Immich löschen")
                return None
            al = imm.album_of_folder(*loc)
            if not al:
                raise ValueError("Zu diesem Ordner gibt es kein Album in Immich")
            dalbum = al["id"]
        imm.move_to_album(ids, dalbum, src_album, keep=keep or op == "copy")
        imm.names.pop("Alben", None)
        return {"ok": True, "immich": len(ids), "msg": f"{len(ids)} Foto(s) {'zum' if keep or op == 'copy' else 'ins'} "
                "Album in Immich – die Dateien legt Immich selbst um"}

    def transfer(self, body):
        op = body.get("op")
        if op not in ("copy", "move"):
            raise ValueError("Unbekannte Aktion")
        items = body.get("items") or []
        dest = body.get("dest") or {}
        if not items:
            raise ValueError("Nichts ausgewählt")
        lib = self.lib(dest.get("root"))
        if all(it.get("root") in self.libs() and self.libs()[it.get("root")].virtual for it in items):
            op = "copy"   # Dokumente aus Paperless bleiben dort
        if lib and lib.virtual:   # an Paperless übergeben: nur lesen, die Dateien bleiben liegen
            if any(it.get("root") == dest.get("root") for it in items):
                raise ValueError("Das liegt schon in Paperless")
            return lib.drop(dest.get("path"), items)
        if lib:   # auf einen Film, eine Serie oder einen Darsteller gezogen
            if self.app.options.get("read_only"):
                raise ValueError("RAIDPool ist schreibgeschützt")
            for it in items:
                if it.get("root") not in self.libs():
                    self._need_write(it.get("root"))
            return lib.drop(dest.get("path"), items, body.get("password") or None)
        r = self._imm_transfer(op, items, dest, bool(body.get("keep")))
        if r:
            return r
        self._need_write(dest.get("root"))
        _, dfull, dpath = self.resolve(dest.get("root"), dest.get("path"))
        if not os.path.isdir(dfull):
            raise ValueError("Ziel ist kein Ordner")
        srcs = []
        for it in items:
            if op == "move":
                self._need_write(it.get("root"))
            _, full, rel = self.resolve(it.get("root"), it.get("path"))
            if self.is_top(it.get("root"), rel):
                raise ValueError("Ganze Pools oder Platten können nicht kopiert werden")
            if os.path.isdir(full) and (dfull == full or dfull.startswith(full + os.sep)):
                raise ValueError("Ein Ordner kann nicht in sich selbst kopiert werden")
            if os.path.dirname(full) == dfull and op == "move":
                continue
            srcs.append(full)
        if not srcs:
            return {"ok": True, "skipped": True}
        conflict = body.get("conflict") or "ask"
        if conflict == "ask":
            c = self.conflicts(items, dest.get("root"), dest.get("path"))
            if c:
                return {"conflicts": c}
        jid = uuidlib.uuid4().hex[:8]
        src_root = items[0].get("root")
        b0, _, _ = self.resolve(src_root, items[0].get("path"))
        rel0 = os.path.relpath(os.path.dirname(srcs[0]), b0)
        if src_root == "ha":
            rel0 = os.path.join(items[0].get("path").split("/")[0], rel0) if rel0 != "." else items[0].get("path").split("/")[0]
        src_label = " › ".join([self._root_name(src_root)] + ([] if rel0 == "." else rel0.split(os.sep)))
        devs = set()
        for p in srcs + [dfull]:
            try:
                devs.add(os.stat(p).st_dev)
            except OSError:
                pass
        job = {"id": jid, "op": op, "srcs": srcs, "dest": dfull, "devs": devs, "dest_root": dest.get("root"), "dest_rel": dpath,
               "src_label": src_label, "dest_label": self._root_name(dest.get("root")) +
               (" › " + dpath.replace("/", " › ") if dpath else ""), "conflict": conflict, "state": "wartet",
               "bytes": 0, "total": None, "files": 0, "total_files": None, "current": None, "error": None, "errors": 0,
               "created": time.time(), "cancel": False, "pause": False, "speed": 0,
               "names": [os.path.basename(s) for s in srcs], "flist": [], "fidx": {},
               "user": getattr(REQ, "user", None)}
        with self.qlock:
            self.jobs[jid] = job
            self.queue.append(jid)
        self._kick()
        return {"ok": True, "job": jid}

    # ---- Warteschlange: nacheinander, oder parallel, wenn sich die Aufträge keine Platte teilen
    def parallel(self):
        return bool(self.settings.data.get("fm_parallel"))

    def set_parallel(self, on):
        with self.settings.lock:
            self.settings.data["fm_parallel"] = bool(on)
            self.settings.save()
        self._kick()
        return {"ok": True, "parallel": bool(on)}

    def _kick(self):
        with self.qlock:
            running = [j for j in self.jobs.values() if j["state"] in ("läuft", "pausiert") and j.get("_thread")]
            for jid in list(self.queue):
                j = self.jobs.get(jid)
                if not j:
                    self.queue.remove(jid)
                    continue
                if running and not self.parallel():
                    j["wait_reason"] = "nach dem laufenden Auftrag"
                    continue
                if any(r["devs"] & j["devs"] for r in running):
                    j["wait_reason"] = "gleiche Platte"
                    continue
                self.queue.remove(jid)
                j["state"] = "läuft"
                j.pop("wait_reason", None)
                t = threading.Thread(target=self._run, args=(j,), daemon=True, name="fm-" + jid)
                j["_thread"] = t
                running.append(j)
                t.start()

    def cancel(self, jid):
        j = self._my_job(jid)
        if j:
            j["cancel"] = True
            j["pause"] = False
            with self.qlock:
                if jid in self.queue:
                    self.queue.remove(jid)
                    j.update(state="abgebrochen", finished=time.time())
        return {"ok": True}

    def pause(self, jid, on):
        j = self._my_job(jid)
        if j and j["state"] in ("läuft", "pausiert"):
            j["pause"] = bool(on)
            j["state"] = "pausiert" if on else "läuft"
        return {"ok": True}

    def pause_all(self, on):
        for j in list(self.jobs.values()):
            if j["state"] in ("läuft", "pausiert"):
                self.pause(j["id"], on)
        return {"ok": True}

    def move_up(self, jid):
        if not self._my_job(jid):
            return {"ok": False}
        with self.qlock:
            if jid in self.queue:
                i = self.queue.index(jid)
                if i > 0:
                    self.queue[i - 1], self.queue[i] = self.queue[i], self.queue[i - 1]
        return {"ok": True}

    def clear_done(self):
        for j in list(self.jobs.values()):
            if not self._my_job(j["id"]):
                continue
            if j["state"] in ("fertig", "fehler", "abgebrochen"):
                self.jobs.pop(j["id"], None)
        return {"ok": True}

    PUBLIC = ("id", "op", "src_label", "dest_label", "dest_root", "state", "bytes", "total", "files", "total_files", "current",
              "error", "errors", "created", "started", "finished", "names", "speed", "wait_reason", "undo")

    def jobs_status(self):
        now = time.time()
        out = []
        for j in list(self.jobs.values()):
            if self.limited() and j.get("user") != getattr(REQ, "user", None):
                continue   # Nicht-Admins sehen nur ihre eigenen Aufträge
            # Erledigtes verschwindet nach ein paar Sekunden von selbst; Aufträge mit Fehlern bleiben stehen
            if j["state"] in ("fertig", "abgebrochen") and now - j.get("finished", now) > 5:
                self.jobs.pop(j["id"], None)
                continue
            d = {k: j.get(k) for k in self.PUBLIC}
            d["queue_pos"] = self.queue.index(j["id"]) + 1 if j["id"] in self.queue else None
            out.append(d)
        out.sort(key=lambda x: x["created"])
        return {"jobs": out, "parallel": self.parallel()}

    def _my_job(self, jid):
        j = self.jobs.get(jid)
        if j and self.limited() and j.get("user") != getattr(REQ, "user", None):
            return None
        return j

    def job_files(self, jid, offset=0, limit=500):
        j = self._my_job(jid)
        if not j:
            raise ValueError("Auftrag nicht gefunden")
        fl = j["flist"]
        # die laufende Datei sichtbar halten: Fenster um die aktuelle Position, wenn nicht ausdrücklich geblättert wird
        if offset < 0:
            cur = next((i for i, f in enumerate(fl) if f[2] in ("run", "wait")), len(fl))
            offset = max(0, cur - 20)
        part = fl[offset:offset + limit]
        return {"id": jid, "offset": offset, "total": len(fl),
                "files": [{"name": f[0], "size": f[1], "state": f[2], "done": f[3], "error": f[4]} for f in part]}

    def _target_name(self, dest, name, conflict):
        target = os.path.join(dest, name)
        if not os.path.lexists(target):
            return target
        if conflict == "skip":
            return None
        if conflict == "overwrite":
            return target
        stem, ext = os.path.splitext(name)
        n = 2
        while os.path.lexists(os.path.join(dest, f"{stem} ({n}){ext}")):
            n += 1
        return os.path.join(dest, f"{stem} ({n}){ext}")

    def _wait_pause(self, j):
        while j["pause"] and not j["cancel"]:
            time.sleep(0.3)

    def _scan(self, j):
        """Dateiliste des Auftrags: [Name relativ zur Quelle, Größe, Zustand, erledigte Bytes, Fehler]."""
        fl, idx, total = [], {}, 0
        for s in j["srcs"]:
            base = os.path.dirname(s)
            if os.path.isdir(s) and not os.path.islink(s):
                for dp, dirs, files in os.walk(s):
                    dirs[:] = sorted(d for d in dirs if d not in HIDDEN)
                    for f in sorted(files):
                        p = os.path.join(dp, f)
                        try:
                            if os.path.islink(p):
                                continue
                            size = os.lstat(p).st_size
                        except OSError:
                            continue
                        idx[p] = len(fl)
                        fl.append([os.path.relpath(p, base), size, "wait", 0, None])
                        total += size
            else:
                try:
                    size = os.lstat(s).st_size
                except OSError:
                    size = 0
                idx[s] = len(fl)
                fl.append([os.path.basename(s), size, "wait", 0, None])
                total += size
        j.update(flist=fl, fidx=idx, total=total, total_files=len(fl))

    def _mark_tree(self, j, src, state):
        def one(f):
            if state == "done" and f[2] != "done":
                j["bytes"] += f[1] - f[3]
                j["files"] += 1
                f[3] = f[1]
            elif state == "skip" and f[2] != "skip":
                j["total"] -= f[1]
                j["bytes"] -= f[3]
                f[3] = 0
            f[2] = state
        if os.path.isdir(src):
            pre = src + os.sep
            for p, i in j["fidx"].items():
                if p.startswith(pre):
                    one(j["flist"][i])
        elif src in j["fidx"]:
            one(j["flist"][j["fidx"][src]])

    def _run(self, j):
        from .dupes import lower_priority  # noqa: PLC0415
        lower_priority()
        try:
            self._scan(j)
            j["started"] = time.time()
            j["_last"] = (time.time(), 0)
            for s in j["srcs"]:
                if j["cancel"]:
                    break
                self._wait_pause(j)
                target = self._target_name(j["dest"], os.path.basename(s), j["conflict"])
                if target is None:
                    self._mark_tree(j, s, "skip")
                    continue
                was_new = not os.path.lexists(target)
                if os.path.lexists(target) and j["conflict"] == "overwrite":
                    if os.path.isdir(target) and not os.path.isdir(s):
                        shutil.rmtree(target)
                    elif not os.path.isdir(target) and os.path.isdir(s):
                        os.remove(target)
                if j["op"] == "move":
                    try:
                        if os.path.isdir(target) and os.path.isdir(s):
                            raise OSError("merge")
                        os.rename(s, target)
                        self._notify("rename", s, target)
                        self._mark_tree(j, s, "done")
                        j.setdefault("_moved", []).append((target, s))
                        continue
                    except OSError:
                        pass
                self._copy_tree(j, s, target)
                if j["op"] == "copy" and was_new and os.path.lexists(target):
                    # Rückgängig beim Kopieren = die neue Kopie in den Papierkorb (Überschriebenes kann es nicht zurückholen)
                    j.setdefault("_copied", []).append(("del", j.get("dest_root"), "/".join(x for x in (j.get("dest_rel") or "", os.path.basename(target)) if x)))
                if j["cancel"]:
                    break
                if j["op"] == "move":
                    # nur Erfolgreiches an der Quelle entfernen
                    self._remove_copied(j, s)
                    if not os.path.lexists(s):
                        j.setdefault("_moved", []).append((target, s))
            if j.get("_moved"):
                self._undo_add(f"{len(j['_moved'])} Element(e) verschoben", j["_moved"], uid=j["id"], user=j.get("user"))
                j["undo"] = j["id"]
            elif j.get("_copied") and j.get("dest_root"):
                self._undo_add(f"{len(j['_copied'])} Element(e) kopiert", j["_copied"], uid=j["id"], user=j.get("user"))
                j["undo"] = j["id"]
            j["state"] = "abgebrochen" if j["cancel"] else ("fehler" if j["errors"] else "fertig")
            if j["errors"] and not j["error"]:
                j["error"] = f"{j['errors']} Datei(en) nicht übertragen"
        except Exception as err:  # noqa: BLE001
            log.warning("Dateimanager %s: %s", j["op"], err)
            j.update(state="fehler", error=str(err))
        j["finished"] = time.time()
        j["current"] = None
        j["speed"] = 0
        j["_thread"] = None
        self._kick()

    def _remove_copied(self, j, s):
        if os.path.isdir(s) and not os.path.islink(s):
            for dp, dirs, files in os.walk(s, topdown=False):
                for f in files:
                    p = os.path.join(dp, f)
                    i = j["fidx"].get(p)
                    if i is not None and j["flist"][i][2] == "done":
                        try:
                            os.remove(p)
                            self._notify("delete", p)
                        except OSError:
                            pass
                try:
                    os.rmdir(dp)
                except OSError:
                    pass
        else:
            i = j["fidx"].get(s)
            if i is not None and j["flist"][i][2] == "done":
                os.remove(s)
                self._notify("delete", s)

    @staticmethod
    def _size(p):
        if os.path.isdir(p):
            return sum(os.lstat(os.path.join(dp, f)).st_size for dp, _, fs in os.walk(p) for f in fs)
        return os.lstat(p).st_size

    def _copy_tree(self, j, src, dst):
        if os.path.isdir(src) and not os.path.islink(src):
            os.makedirs(dst, exist_ok=True)
            for e in sorted(os.listdir(src)):
                if j["cancel"]:
                    return
                if e in HIDDEN:
                    continue
                s = os.path.join(src, e)
                if os.path.islink(s):
                    continue
                d = os.path.join(dst, e)
                if os.path.lexists(d) and not os.path.isdir(s) and j["conflict"] == "skip":
                    self._mark_tree(j, s, "skip")
                    continue
                self._copy_tree(j, s, d)
            try:
                shutil.copystat(src, dst)
            except OSError:
                pass
            return
        i = j["fidx"].get(src)
        f = j["flist"][i] if i is not None else None
        j["current"] = os.path.basename(src)
        if f:
            f[2] = "run"
        tmp = os.path.join(os.path.dirname(dst), f".nas-tmp-{uuidlib.uuid4().hex[:8]}")
        try:
            with open(src, "rb") as fi, open(tmp, "wb") as fo:
                while True:
                    if j["cancel"]:
                        raise InterruptedError
                    if j["pause"]:
                        self._wait_pause(j)
                    buf = fi.read(CHUNK * 4)
                    if not buf:
                        break
                    fo.write(buf)
                    j["bytes"] += len(buf)
                    if f:
                        f[3] += len(buf)
                    now = time.time()
                    t0, b0 = j["_last"]
                    if now - t0 >= 1:
                        j["speed"] = int((j["bytes"] - b0) / (now - t0))
                        j["_last"] = (now, j["bytes"])
            shutil.copystat(src, tmp)
            os.replace(tmp, dst)
            j["files"] += 1
            if f:
                f[2] = "done"
                f[3] = f[1]
            self._notify("write", dst)
        except InterruptedError:
            if f:
                f[2] = "wait"
        except OSError as err:
            j["errors"] += 1
            if f:
                j["bytes"] -= f[3]
                f[3] = 0
                f[2] = "err"
                f[4] = err.strerror or str(err)
            log.warning("Dateimanager: %s nicht übertragen: %s", src, err)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    # ------------------------------------------------------------ Hochladen (in Stücken)
    def upload_chunk(self, root, path, name, offset, total, rfile, length, conflict="rename", fresh=False):
        if root == "paperless":   # nicht ablegen, sondern an Paperless übergeben
            lib = self.lib(root)
            if not lib or not lib.enabled():
                raise ValueError("Paperless ist nicht verbunden")
            return lib.receive(path, self._clean_name((name or "").split("/")[-1]), offset, total, rfile, length, fresh)
        self._need_write(root)
        parts = (name or "").split("/")
        sub = "/".join(self._clean_name(x) for x in parts[:-1])
        name = self._clean_name(parts[-1])
        base, full, _ = self.resolve(root, path)
        if sub:
            full = os.path.join(full, sub)
            os.makedirs(full, exist_ok=True)
            if not os.path.realpath(full).startswith(base + os.sep):
                raise ValueError("Ungültiger Pfad")
        dst = os.path.join(full, name)
        part = os.path.join(full, f".nas-tmp-up-{hashlib.sha1((dst + str(total)).encode()).hexdigest()[:12]}")
        if fresh and offset == 0 and os.path.exists(part):
            os.remove(part)   # Rest eines früheren, abgebrochenen Laufs: verwerfen und sauber neu beginnen
        have = os.path.getsize(part) if os.path.exists(part) else 0
        if offset != have:
            left = length   # Inhalt trotzdem abnehmen, sonst bleibt er in der Verbindung hängen und stört die nächste Anfrage
            while left > 0:
                buf = rfile.read(min(left, CHUNK))
                if not buf:
                    break
                left -= len(buf)
            return {"offset": have}
        with open(part, "ab") as fh:
            left = length
            while left:
                buf = rfile.read(min(left, CHUNK))
                if not buf:
                    break
                fh.write(buf)
                left -= len(buf)
        have = os.path.getsize(part)
        if have >= total:
            target = dst if conflict == "overwrite" else self._target_name(full, name, "rename")
            os.replace(part, target)
            self._notify("write", target)
            return {"done": True, "name": os.path.basename(target)}
        return {"offset": have}

    # ------------------------------------------------------------ Playlists
    def _my_playlist(self, p):
        owner = p.get("user")
        return owner == getattr(REQ, "user", None) if self.limited() else not owner

    def playlists(self):
        mine = [p for p in self.settings.data.get("fm_playlists", []) if self._my_playlist(p)]
        return {"playlists": mine}

    def save_playlist(self, body):
        name = (body.get("name") or "").strip()[:80]
        if not name:
            raise ValueError("Bitte einen Namen angeben")
        items = [{"root": str(i.get("root")), "path": str(i.get("path")), "name": str(i.get("name") or "")}
                 for i in (body.get("items") or [])][:2000]
        with self.settings.lock:
            lst = self.settings.data.setdefault("fm_playlists", [])
            pid = body.get("id")
            cur = next((p for p in lst if p["id"] == pid and self._my_playlist(p)), None) if pid else None
            if cur:
                cur.update(name=name, items=items)
            else:
                cur = {"id": uuidlib.uuid4().hex[:8], "name": name, "items": items}
                if self.limited():
                    cur["user"] = getattr(REQ, "user", None)
                lst.append(cur)
            self.settings.save()
        return cur

    def delete_playlist(self, pid):
        with self.settings.lock:
            self.settings.data["fm_playlists"] = [p for p in self.settings.data.get("fm_playlists", [])
                                                  if p["id"] != pid or not self._my_playlist(p)]
            self.settings.save()
        return {"ok": True}
