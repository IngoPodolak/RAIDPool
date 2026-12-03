"""Freigabe-Links: Ordner aus dem Pool per Link nach außen geben (wie Google Drive).

* Eigener, öffentlicher Webserver (Port 8098). Er liefert NUR die Link-Seiten aus – keine Verwaltung.
  Erreichbar über
    - die HA-Adresse:  https://<ha>/raidpool-share/…  (Proxy in der Integration „RAIDPool“; geht mit
      Cloudflare, Nabu Casa, Portfreigabe, Tailscale …)
    - oder eine eigene Adresse (z. B. https://share.example.de → http://<ip>:8098, Cloudflare-Hostname,
      Reverse-Proxy oder Portfreigabe mit eigenem Zertifikat aus /ssl).
* Zugang pro Link: jeder mit Link | Home-Assistant-Anmeldung | eigener Benutzer/Passwort.
* Rechte: lesen | lesen + schreiben (nur hinzufügen) | lesen, schreiben, löschen.
* Limits fürs Schreiben: Gesamtmenge, max. Dateigröße, Anzahl Dateien. Ablaufdatum.
* Zugriffsanfragen mit Push-Benachrichtigung (Erlauben/Ablehnen direkt in der Benachrichtigung).
"""
import base64
import hashlib
import hmac
import json
import logging
import mimetypes
import os
import re
import secrets
import shutil
import socket
import ssl
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import config

log = logging.getLogger("nas")

PUBLIC_WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "public")
HA_PREFIX = "/raidpool-share"
PERMS = ("r", "rw", "rwd")
MODES = ("public", "ha", "password")
COOKIE = "rp_s"
SESSION_HOURS = 12
MAX_CHUNK = 96 * 1024 * 1024
THUMB_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff"}
THUMB_DIR = config.DATA_DIR + "/thumbs"
HIDDEN = {"$recycle.bin", "system volume information", ".nas-recycle", "recycler", "thumbs.db", "desktop.ini"}
BAD_NAME = re.compile(r'[\x00-\x1f\\/:*?"<>|]')
INLINE_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp", "image/avif", "image/bmp",
                "video/mp4", "video/webm", "video/quicktime", "audio/mpeg", "audio/mp4", "audio/ogg",
                "audio/wav", "audio/flac", "audio/x-flac", "text/plain"}
TRUSTED_PROXY = ("127.0.0.1", "172.30.32.", "172.30.33.")
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")

DEFAULT_CFG = {
    "enabled": True,
    "port": 38098,
    "base": "ha",                 # ha | own
    "own_url": "",                # z. B. https://share.example.de
    "ha_url": "",                 # externe HA-Adresse (leer = aus HA übernehmen)
    "tls": False,                 # eigener Server spricht HTTPS (Portfreigabe ohne Proxy)
    "tls_cert": "/ssl/fullchain.pem",
    "tls_key": "/ssl/privkey.pem",
    "requests": True,             # „Zugriff anfragen“ erlaubt
    "notify": None,               # None = alle mobile_app-Geräte, sonst Liste von notify-Diensten
    "portal_title": "",
    "default_days": 30,
    # direkter Weg (Daten ohne Cloudflare)
    "direct": False,
    "direct_host": "",            # z. B. direkt.example.de (DNS only, graue Wolke)
    "direct_port": 8443,
    "direct_cert": "auto",        # auto (Let's Encrypt über Cloudflare-DNS) | ssl (/ssl)
    "direct_upnp": True,
    "direct_ipv6": True,
    "cf_token": "",
    # Peer-to-Peer (WebRTC)
    "p2p": False,
    "stun": "stun:stun.cloudflare.com:3478",
}


class Denied(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


def _now():
    return int(time.time())


def _b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def hash_pw(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    return f"pbkdf2${_b64(salt)}${_b64(dk)}"


def check_pw(password, stored):
    try:
        _, salt, dk = stored.split("$")
        return hmac.compare_digest(hash_pw(password, _unb64(salt)).split("$")[2], dk)
    except Exception:  # noqa: BLE001
        return False


def safe_name(name):
    name = BAD_NAME.sub("_", (name or "").strip()).strip(". ")
    if not name or name in (".", ".."):
        raise Denied(400, "Ungültiger Name")
    return name[:200]


def hidden(name):
    n = name.lower()
    return name.startswith(".") or n in HIDDEN or n.startswith("poolpart.") or n.startswith(".rp-upload-")


class LinkManager:
    def __init__(self, app):
        self.app = app
        self.settings = app.settings
        self.lock = threading.RLock()
        self.fails = defaultdict(deque)       # Schlüssel -> Zeitpunkte fehlgeschlagener Anmeldungen
        self.req_times = defaultdict(deque)   # IP -> Zeitpunkte von Anfragen
        self.server = None
        self.server_error = None
        self.actual_port = None
        self._ha_cache = {}
        self.stop = threading.Event()
        self.transfers = {}                   # laufende Up-/Downloads (für die Anzeige)
        self.ws_state = "aus"
        from .direct import DirectManager  # noqa: PLC0415
        from .p2p import P2P  # noqa: PLC0415
        self.direct = DirectManager(self)
        self.p2p = P2P(self)

    # ------------------------------------------------------------ Daten
    def cfg(self):
        with self.settings.lock:
            c = self.settings.data.setdefault("links_cfg", {})
            if not c.get("secret"):
                c["secret"] = secrets.token_urlsafe(32)
                self.settings.save()
            out = dict(DEFAULT_CFG)
            # Externe Links sind ein Zugang aus dem Internet: standardmäßig aus – außer sie werden schon genutzt
            out["enabled"] = bool(self.settings.data.get("links"))
            out.update(c)
            return out

    def set_cfg(self, values):
        allowed = set(DEFAULT_CFG)
        with self.settings.lock:
            c = self.settings.data.setdefault("links_cfg", {})
            for k, v in values.items():
                if k not in allowed:
                    continue
                if k == "port":
                    v = int(v)
                    if not 1024 <= v <= 65535 or v in (8099, 445, 139):
                        raise ValueError("Port zwischen 1024 und 65535 (nicht 8099/445)")
                if k in ("own_url", "ha_url"):
                    v = (v or "").strip().rstrip("/")
                    if v and not re.match(r"^https?://[A-Za-z0-9.-]+(:\d+)?(/[\w./-]*)?$", v):
                        raise ValueError("Adresse bitte als https://name.example.de angeben")
                if k == "base" and v not in ("ha", "own"):
                    raise ValueError("Adresse wählen")
                if k in ("tls_cert", "tls_key") and not str(v).startswith("/ssl/"):
                    raise ValueError("Zertifikat muss im Ordner /ssl liegen")
                if k == "direct_host":
                    v = (v or "").strip().lower()
                    if v and not re.match(r"^[a-z0-9-]+(\.[a-z0-9-]+)+$", v):
                        raise ValueError("Direkte Adresse bitte nur als Name, z. B. direkt.example.de")
                if k == "direct_port":
                    v = int(v)
                    if not 1 <= v <= 65535:
                        raise ValueError("Port ungültig")
                if k == "direct_cert" and v not in ("auto", "ssl"):
                    raise ValueError("Zertifikat wählen")
                if k == "cf_token":
                    v = (v or "").strip()
                    if v == "********":
                        continue
                if k == "stun":
                    v = ",".join(x.strip() for x in str(v).split(",") if re.match(r"^stuns?:[\w.-]+(:\d+)?$", x.strip()))
                if k == "notify" and v is not None:
                    v = [str(x) for x in v if str(x).startswith("mobile_app_")]
                if k == "default_days":
                    v = max(0, min(3650, int(v)))
                c[k] = v
            self.settings.save()
        restart = any(k in values for k in ("port", "tls", "tls_cert", "tls_key", "enabled"))
        if restart:
            self.restart_server()
        if any(k.startswith("direct") or k == "cf_token" for k in values):
            self.direct.kick()
        return self.cfg_public()

    def ha_route(self):
        """Kommt <HA>/raidpool-share/ bei RAIDPool an (Integration geladen) – oder bei der HA-Oberfläche?"""
        if config.DEV or not os.environ.get("SUPERVISOR_TOKEN"):
            return {"ok": None, "reason": "nur in Home Assistant prüfbar"}
        hit = self._ha_cache.get("route")
        if hit and time.time() - hit[0] < 60:
            return hit[1]
        port, use_ssl = self.ha_core()
        url = f"{'https' if use_ssl else 'http'}://127.0.0.1:{port}{HA_PREFIX}/api/portal"
        res = {"ok": False, "reason": ""}
        try:
            ctx = ssl._create_unverified_context() if use_ssl else None  # noqa: SLF001
            with urllib.request.urlopen(url, timeout=8, context=ctx) as resp:
                ctype = resp.headers.get("Content-Type", "")
                body = resp.read(300).decode(errors="replace")
                res = {"ok": "json" in ctype, "reason": "" if "json" in ctype else
                       "Home Assistant leitet noch nicht weiter – Home Assistant neu starten",
                       "status": resp.status, "type": ctype, "body": body[:200]}
        except urllib.error.HTTPError as err:
            res = {"ok": False, "reason": f"Home Assistant antwortet mit {err.code} – Integration „RAIDPool“ "
                                         "eingerichtet und Home Assistant neu gestartet?",
                   "status": err.code, "body": err.read(200).decode(errors="replace")}
        except Exception as err:  # noqa: BLE001
            res = {"ok": False, "reason": f"Home Assistant nicht erreichbar ({err})"}
        self._ha_cache["route"] = (time.time(), res)
        return res

    def cfg_public(self):
        c = self.cfg()
        c.pop("secret", None)
        c["cf_token"] = "********" if c.get("cf_token") else ""
        c["direct_status"] = self.direct.status()
        c["ha_route"] = self.ha_route() if c["base"] == "ha" and c["enabled"] else None
        integ = self.app.ha.integration_status() if getattr(self.app, "ha", None) else {}
        c["integration"] = {k: integ.get(k) for k in ("installed", "loaded", "restart_needed")}
        c["p2p_available"] = self.p2p.available()
        c["p2p_error"] = self.p2p.error
        c["running"] = bool(self.server)
        c["actual_port"] = self.actual_port
        c["server_error"] = self.server_error
        c["base_url"] = self.base_url()
        c["ha_external"] = self.ha_external()
        c["push"] = self.ws_state
        return c

    def links(self):
        return self.settings.data.setdefault("links", [])

    def requests(self):
        return self.settings.data.setdefault("link_requests", [])

    def link_by_token(self, token):
        if not TOKEN_RE.match(token or ""):
            return None
        for lk in self.links():
            if hmac.compare_digest(lk["token"], token):
                return lk
        return None

    def link_by_id(self, lid):
        return next((lk for lk in self.links() if lk["id"] == lid), None)

    # ------------------------------------------------------------ Adressen
    def ha_external(self):
        c = self.cfg()
        if c.get("ha_url"):
            return c["ha_url"]
        hit = self._ha_cache.get("external")
        if hit and time.time() - hit[0] < (600 if hit[1] else 20):
            return hit[1]
        url = ""
        try:
            from .health import ha_call  # noqa: PLC0415
            data = ha_call("GET", "config") or {}
            url = (data.get("external_url") or "").rstrip("/")
        except Exception:  # noqa: BLE001
            pass
        self._ha_cache["external"] = (time.time(), url)
        return url

    def base_url(self):
        c = self.cfg()
        if c["base"] == "own":
            return c["own_url"]
        ext = self.ha_external()
        return ext + HA_PREFIX if ext else ""

    def link_url(self, lk):
        base = self.base_url()
        return f"{base}/s/{lk['token']}" if base else f"/s/{lk['token']}"

    # ------------------------------------------------------------ Verwaltung (Admin-API)
    def _pool_root(self, pool_id):
        pool = self.settings.pool(pool_id)
        if not pool:
            raise ValueError("Pool nicht gefunden")
        return pool, self.app.pools.mountpoint(pool)

    def _clean_link_input(self, data, existing=None):
        name = (data.get("name") or "").strip()[:80]
        if not name:
            raise ValueError("Namen angeben")
        mode = data.get("mode", "public")
        perm = data.get("perm", "r")
        if mode not in MODES or perm not in PERMS:
            raise ValueError("Zugang/Rechte wählen")
        share_id = data.get("share") or None
        pool_id, path = data.get("pool"), (data.get("path") or "").strip().strip("/")
        if share_id:
            s = next((x for x in self.app.smb.shares() if x["id"] == share_id), None)
            if not s:
                raise ValueError("Freigabe nicht gefunden")
            pool_id, path = s["pool"], s["path"]
        if ".." in path.split("/"):
            raise ValueError("Ungültiger Ordner")
        _, root = self._pool_root(pool_id)
        lim = data.get("limits") or {}
        limits = {k: max(0, int(float(lim.get(k) or 0))) for k in ("total_mb", "file_mb", "files")}
        out = {"name": name, "mode": mode, "perm": perm, "pool": pool_id, "path": path, "share": share_id,
               "limits": limits, "enabled": bool(data.get("enabled", True)),
               "listed": bool(data.get("listed", True)),
               "requests": bool(data.get("requests", mode != "public")),
               "ha_users": [str(u) for u in data.get("ha_users") or []],
               "note": (data.get("note") or "").strip()[:300]}
        exp = data.get("expires")
        if exp in (None, "", 0, "0", "never"):
            out["expires"] = None
        else:
            out["expires"] = int(exp)
        if mode == "password":
            user = (data.get("login_user") or "").strip()[:64]
            pw = data.get("login_password") or ""
            if not user:
                raise ValueError("Benutzernamen für den Link angeben")
            out["login_user"] = user
            if pw:
                if len(pw) < 6:
                    raise ValueError("Passwort mit mindestens 6 Zeichen")
                out["login_hash"] = hash_pw(pw)
            elif not (existing or {}).get("login_hash"):
                raise ValueError("Passwort für den Link angeben")
        target = os.path.join(root, path)
        if not os.path.isdir(target):
            if self.app.options.get("read_only"):
                raise ValueError("Ordner existiert nicht (Schreibschutz aktiv)")
            os.makedirs(target, exist_ok=True)
        return out

    def create(self, data):
        clean = self._clean_link_input(data)
        lk = dict(clean, id=secrets.token_hex(5), token=secrets.token_urlsafe(18), created=_now(),
                  used={"bytes": 0, "files": 0}, stats={"views": 0, "downloads": 0, "last": None})
        with self.settings.lock:
            self.links().append(lk)
            self.settings.save()
        log.info("Freigabe-Link „%s“ angelegt (%s, %s)", lk["name"], lk["mode"], lk["perm"])
        return self.admin_view(lk)

    def update(self, lid, data):
        with self.settings.lock:
            lk = self.link_by_id(lid)
            if not lk:
                raise ValueError("Link nicht gefunden")
            merged = dict(lk)
            merged.update({k: v for k, v in data.items() if k != "id"})
            clean = self._clean_link_input(merged, lk)
            lk.update(clean)
            if data.get("reset_usage"):
                lk["used"] = {"bytes": 0, "files": 0}
            if data.get("new_token"):
                lk["token"] = secrets.token_urlsafe(18)
            self.settings.save()
        return self.admin_view(lk)

    def delete(self, lid):
        with self.settings.lock:
            self.settings.data["links"] = [lk for lk in self.links() if lk["id"] != lid]
            self.settings.save()
        return {"ok": True}

    def admin_view(self, lk):
        out = {k: v for k, v in lk.items() if k not in ("login_hash",)}
        out["url"] = self.link_url(lk)
        out["has_password"] = bool(lk.get("login_hash"))
        out["expired"] = bool(lk.get("expires") and lk["expires"] < _now())
        pool = self.settings.pool(lk["pool"])
        out["pool_name"] = pool["name"] if pool else lk["pool"]
        return out

    def admin_list(self):
        return {"links": [self.admin_view(lk) for lk in self.links()],
                "requests": sorted(self.requests(), key=lambda r: -r["created"])[:100],
                "cfg": self.cfg_public(), "transfers": list(self.transfers.values())}

    # ------------------------------------------------------------ Sitzungen
    def sign(self, payload):
        raw = _b64(json.dumps(payload, separators=(",", ":")).encode())
        mac = _b64(hmac.new(self.cfg()["secret"].encode(), raw.encode(), hashlib.sha256).digest())
        return f"{raw}.{mac}"

    def unsign(self, value):
        try:
            raw, mac = value.split(".")
            good = _b64(hmac.new(self.cfg()["secret"].encode(), raw.encode(), hashlib.sha256).digest())
            if not hmac.compare_digest(mac, good):
                return {}
            data = json.loads(_unb64(raw))
            if data.get("exp", 0) < _now():
                return {}
            return data
        except Exception:  # noqa: BLE001
            return {}

    def can_access(self, lk, sess):
        if not lk or not lk.get("enabled", True):
            return False
        if lk.get("expires") and lk["expires"] < _now():
            return False
        if lk["mode"] == "public":
            return True
        if lk["mode"] == "ha":
            uid = (sess.get("ha") or {}).get("id")
            return bool(uid) and (not lk.get("ha_users") or uid in lk["ha_users"])
        if lk["mode"] == "password":
            return (sess.get("links") or {}).get(lk["id"], 0) > _now()
        return False

    def throttle(self, key, limit=10, window=900):
        q = self.fails[key]
        while q and q[0] < time.time() - window:
            q.popleft()
        if len(q) >= limit:
            raise Denied(429, "Zu viele Versuche – bitte später erneut versuchen")

    def fail(self, key):
        self.fails[key].append(time.time())

    # ------------------------------------------------------------ Dateien
    def resolve(self, lk, rel):
        """Pfad im Link-Ordner -> absoluter Pfad. Nie außerhalb des Ordners."""
        _, root = self._pool_root(lk["pool"])
        base = os.path.realpath(os.path.join(root, lk["path"]))
        rel = (rel or "").replace("\\", "/").strip("/")
        parts = [p for p in rel.split("/") if p]
        if any(p in (".", "..") or hidden(p) for p in parts):
            raise Denied(404, "Nicht gefunden")
        full = os.path.realpath(os.path.join(base, *parts))
        if full != base and not full.startswith(base + os.sep):
            raise Denied(404, "Nicht gefunden")
        return base, full, "/".join(parts)

    def pool_rel(self, lk, abs_path):
        _, root = self._pool_root(lk["pool"])
        return os.path.relpath(abs_path, os.path.realpath(root))

    def listdir(self, lk, rel):
        _, full, rel = self.resolve(lk, rel)
        if not os.path.isdir(full):
            raise Denied(404, "Ordner nicht gefunden")
        items = []
        with os.scandir(full) as it:
            for e in it:
                if hidden(e.name) or e.is_symlink():
                    continue
                try:
                    st = e.stat()
                    is_dir = e.is_dir()
                except OSError:
                    continue
                items.append({"name": e.name, "dir": is_dir, "size": None if is_dir else st.st_size,
                              "mtime": int(st.st_mtime)})
        items.sort(key=lambda x: (not x["dir"], x["name"].lower()))
        return {"path": rel, "items": items[:5000], "truncated": len(items) > 5000}

    def search(self, lk, q):
        """Dateisuche im Link-Ordner – direkt im Ordner (aktuell), höchstens einige Sekunden lang."""
        words = [w.casefold() for w in (q or "").split() if w.strip()][:6]
        if not words:
            return {"results": []}
        base, _, _ = self.resolve(lk, "")
        res, deadline = [], time.time() + 4
        for dirpath, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if not hidden(d)]
            rel_dir = os.path.relpath(dirpath, base)
            rel_dir = "" if rel_dir == "." else rel_dir.replace(os.sep, "/")
            for name, is_dir in [(d, True) for d in dirs] + [(f, False) for f in files if not hidden(f)]:
                rel = f"{rel_dir}/{name}".strip("/")
                low = rel.casefold()
                if not all(w in low for w in words) or (is_dir and not any(w in name.casefold() for w in words)):
                    continue
                try:
                    st = os.stat(os.path.join(dirpath, name))
                except OSError:
                    continue
                res.append({"path": rel, "dir": is_dir, "size": None if is_dir else st.st_size, "mtime": int(st.st_mtime)})
            if len(res) >= 300 or time.time() > deadline:
                break
        res.sort(key=lambda x: (not x["dir"], -(x["mtime"] or 0)))
        return {"results": res[:300], "partial": time.time() > deadline}

    def thumb(self, lk, rel, size=320):
        """Vorschaubild (JPEG) für Fotos – zwischengespeichert, damit die Galerie schnell lädt."""
        _, full, rel = self.resolve(lk, rel)
        if not os.path.isfile(full) or os.path.splitext(full)[1].lower() not in THUMB_EXT:
            raise Denied(404, "Kein Bild")
        st = os.stat(full)
        size = 1200 if size > 320 else 320
        key = hashlib.sha1(f"{full}|{st.st_size}|{st.st_mtime_ns}|{size}".encode()).hexdigest()
        out = os.path.join(THUMB_DIR, key[:2], key + ".jpg")
        if os.path.exists(out):
            return out
        try:
            from PIL import Image, ImageOps  # noqa: PLC0415
        except ImportError:
            raise Denied(404, "Keine Vorschau") from None
        os.makedirs(os.path.dirname(out), exist_ok=True)
        try:
            Image.MAX_IMAGE_PIXELS = 200_000_000
            with Image.open(full) as im:
                im.draft("RGB", (size * 2, size * 2))
                im = ImageOps.exif_transpose(im)
                im.thumbnail((size, size))
                if im.mode not in ("RGB", "L"):
                    im = im.convert("RGB")
                tmp = out + ".tmp"
                im.save(tmp, "JPEG", quality=80, optimize=True)
                os.replace(tmp, out)
        except Exception:  # noqa: BLE001
            raise Denied(404, "Keine Vorschau") from None
        return out

    def _notify_fs(self, op, path, new=None):
        rep = getattr(self.app, "rep", None)
        if not rep:
            return
        try:
            rep.external_event(op, path, new)
        except Exception:  # noqa: BLE001
            log.debug("Ereignis %s %s", op, path, exc_info=True)

    def _check_write(self, lk):
        if lk["perm"] not in ("rw", "rwd"):
            raise Denied(403, "Nur Lesen erlaubt")
        if self.app.options.get("read_only"):
            raise Denied(403, "Der Server ist schreibgeschützt")

    def mkdir(self, lk, rel, name):
        self._check_write(lk)
        _, full, _ = self.resolve(lk, rel)
        target = os.path.join(full, safe_name(name))
        if os.path.exists(target):
            raise Denied(409, "Gibt es schon")
        os.makedirs(target)
        return {"ok": True}

    def _unique(self, path):
        if not os.path.exists(path):
            return path
        stem, ext = os.path.splitext(path)
        for i in range(1, 10000):
            cand = f"{stem} ({i}){ext}"
            if not os.path.exists(cand):
                return cand
        raise Denied(409, "Zu viele gleichnamige Dateien")

    def upload_chunk(self, lk, rel, name, upload_id, offset, total, length, rfile, overwrite=False):
        self._check_write(lk)
        if not re.match(r"^[A-Za-z0-9_-]{8,40}$", upload_id or ""):
            raise Denied(400, "Upload-ID fehlt")
        if length > MAX_CHUNK:
            raise Denied(413, "Teil zu groß")
        name = safe_name(name)
        _, full, _ = self.resolve(lk, rel)
        if not os.path.isdir(full):
            raise Denied(404, "Ordner nicht gefunden")
        lim = lk.get("limits") or {}
        used = lk.setdefault("used", {"bytes": 0, "files": 0})
        if offset == 0:
            if lim.get("file_mb") and total > lim["file_mb"] * 1_000_000:
                raise Denied(413, f"Datei zu groß (höchstens {lim['file_mb']} MB)")
            if lim.get("files") and used["files"] >= lim["files"]:
                raise Denied(413, f"Höchstzahl von {lim['files']} Dateien erreicht")
            if lim.get("total_mb") and used["bytes"] + total > lim["total_mb"] * 1_000_000:
                left = max(0, lim["total_mb"] * 1_000_000 - used["bytes"])
                raise Denied(413, f"Speicherlimit des Links erreicht (noch {left / 1_000_000:.1f} MB frei)")
            st = shutil.disk_usage(full)
            if total > st.free - 2_000_000_000:
                raise Denied(507, "Auf dem Server ist nicht genug Platz")
        tmp = os.path.join(full, f".rp-upload-{upload_id}")
        cur = os.path.getsize(tmp) if os.path.exists(tmp) else 0
        if offset != cur:
            raise Denied(409, json.dumps({"offset": cur}))
        if offset + length > total:
            raise Denied(400, "Mehr Daten als angekündigt")
        key = f"{lk['id']}:{upload_id}"
        self.transfers[key] = {"link": lk["name"], "kind": "upload", "name": name, "bytes": offset, "total": total,
                               "time": _now()}
        try:
            with open(tmp, "ab") as out:
                left = length
                while left:
                    buf = rfile.read(min(left, 1 << 20))
                    if not buf:
                        raise Denied(400, "Verbindung abgebrochen")
                    out.write(buf)
                    left -= len(buf)
                    self.transfers[key]["bytes"] += len(buf)
        except Denied:
            raise
        done = offset + length >= total
        if not done:
            return {"offset": offset + length}
        self.transfers.pop(key, None)
        target = os.path.join(full, name)
        if os.path.exists(target) and not (overwrite and lk["perm"] == "rwd" and os.path.isfile(target)):
            target = self._unique(target)
        os.replace(tmp, target)
        with self.settings.lock:
            used["bytes"] += total
            used["files"] += 1
            lk.setdefault("stats", {})["last"] = _now()
            self.settings.save()
        self._notify_fs("write", target)
        log.info("Link „%s“: %s hochgeladen (%d MB)", lk["name"], os.path.basename(target), total // 1_000_000)
        return {"ok": True, "name": os.path.basename(target)}

    def remove(self, lk, rel):
        if lk["perm"] != "rwd":
            raise Denied(403, "Löschen nicht erlaubt")
        if self.app.options.get("read_only"):
            raise Denied(403, "Der Server ist schreibgeschützt")
        base, full, rel = self.resolve(lk, rel)
        if full == base:
            raise Denied(400, "Der Hauptordner kann nicht gelöscht werden")
        if not os.path.lexists(full):
            raise Denied(404, "Nicht gefunden")
        _, root = self._pool_root(lk["pool"])
        bin_dir = os.path.join(root, ".nas-recycle", "Links", safe_name(lk["name"]), os.path.dirname(rel))
        os.makedirs(bin_dir, exist_ok=True)
        dest = self._unique(os.path.join(bin_dir, os.path.basename(full)))
        try:
            os.rename(full, dest)
        except OSError:
            shutil.move(full, dest)
        self._notify_fs("delete", full)
        log.info("Link „%s“: %s in den Papierkorb verschoben", lk["name"], rel)
        return {"ok": True}

    def rename(self, lk, rel, new_name):
        if lk["perm"] != "rwd":
            raise Denied(403, "Umbenennen nicht erlaubt")
        base, full, _ = self.resolve(lk, rel)
        if full == base or not os.path.lexists(full):
            raise Denied(404, "Nicht gefunden")
        target = os.path.join(os.path.dirname(full), safe_name(new_name))
        if os.path.exists(target):
            raise Denied(409, "Gibt es schon")
        os.rename(full, target)
        self._notify_fs("rename", full, target)
        return {"ok": True}

    def count_view(self, lk, key="views"):
        st = lk.setdefault("stats", {})
        st[key] = st.get(key, 0) + 1
        st["last"] = _now()

    # ------------------------------------------------------------ Direkter Weg / Peer-to-Peer
    def ticket(self, lk, hours=12):
        return self.sign({"t": "x", "l": lk["id"], "k": lk["token"][:6], "exp": _now() + hours * 3600})

    def check_ticket(self, ticket):
        data = self.unsign(ticket)
        if data.get("t") != "x":
            raise Denied(401, "Ticket ungültig oder abgelaufen")
        lk = self.link_by_id(data.get("l"))
        if not lk or not lk["token"].startswith(data.get("k", "-")) or not lk.get("enabled", True):
            raise Denied(404, "Link nicht gefunden")
        if lk.get("expires") and lk["expires"] < _now():
            raise Denied(410, "Dieser Link ist abgelaufen")
        return lk

    def transport_for(self, lk):
        """Was der Browser für Up-/Downloads probieren soll: direkt, dann Peer-to-Peer, sonst Cloudflare."""
        out = {"direct": None, "p2p": None}
        d = getattr(self, "direct", None)
        if d and d.usable():
            out["direct"] = {"base": d.public_base(), "ticket": self.ticket(lk)}
        p = getattr(self, "p2p", None)
        if p and p.enabled():
            out["p2p"] = {"stun": p.stun_urls()}
        return out

    # ------------------------------------------------------------ Anmeldung mit Home Assistant (OAuth)
    def ha_core(self):
        hit = self._ha_cache.get("core")
        if hit and time.time() - hit[0] < 600:
            return hit[1]
        port, use_ssl = 8123, False
        try:
            from .hass import _sup  # noqa: PLC0415
            info = _sup("GET", "/core/info")
            port, use_ssl = int(info.get("port") or 8123), bool(info.get("ssl"))
        except Exception:  # noqa: BLE001
            pass
        self._ha_cache["core"] = (time.time(), (port, use_ssl))
        return port, use_ssl

    def ha_exchange(self, code, client_id):
        """Code gegen Token tauschen, Benutzer abfragen, Token sofort wieder zurückziehen."""
        port, use_ssl = self.ha_core()
        scheme = "https" if use_ssl else "http"
        ctx = ssl._create_unverified_context() if use_ssl else None  # noqa: SLF001 – nur 127.0.0.1
        body = urllib.parse.urlencode({"grant_type": "authorization_code", "code": code,
                                       "client_id": client_id}).encode()
        req = urllib.request.Request(f"{scheme}://127.0.0.1:{port}/auth/token", data=body, method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        try:
            with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
                tok = json.loads(resp.read())
        except urllib.error.HTTPError as err:
            raise Denied(403, f"Anmeldung bei Home Assistant fehlgeschlagen ({err.code})") from err
        user = ha_ws_user(port, use_ssl, tok["access_token"])
        try:
            rv = urllib.request.Request(f"{scheme}://127.0.0.1:{port}/auth/revoke",
                                        data=urllib.parse.urlencode({"token": tok.get("refresh_token", "")}).encode(),
                                        method="POST", headers={"Content-Type": "application/x-www-form-urlencoded"})
            urllib.request.urlopen(rv, timeout=10, context=ctx).close()
        except Exception:  # noqa: BLE001
            pass
        return {"id": user["id"], "name": user.get("name") or "Home Assistant", "admin": bool(user.get("is_admin"))}

    # ------------------------------------------------------------ Zugriffsanfragen
    def new_request(self, ip, data):
        c = self.cfg()
        if not c["requests"]:
            raise Denied(403, "Anfragen sind ausgeschaltet")
        q = self.req_times[ip]
        while q and q[0] < time.time() - 3600:
            q.popleft()
        if len(q) >= 3:
            raise Denied(429, "Zu viele Anfragen – bitte später erneut versuchen")
        pending = [r for r in self.requests() if r["status"] == "pending"]
        if len(pending) >= 50:
            raise Denied(429, "Zu viele offene Anfragen")
        name = (data.get("name") or "").strip()[:80]
        if not name:
            raise Denied(400, "Bitte deinen Namen angeben")
        lk = self.link_by_token(data.get("link") or "") if data.get("link") else None
        if data.get("link") and (not lk or not lk.get("requests", True)):
            raise Denied(404, "Link nicht gefunden")
        want = data.get("want") if data.get("want") in PERMS else "r"
        r = {"id": secrets.token_hex(5), "token": secrets.token_urlsafe(18), "created": _now(), "ip": ip,
             "name": name, "contact": (data.get("contact") or "").strip()[:120],
             "message": (data.get("message") or "").strip()[:600], "want": want,
             "link": lk["id"] if lk else None, "link_name": lk["name"] if lk else None, "status": "pending"}
        q.append(time.time())
        with self.settings.lock:
            self.requests().append(r)
            self.settings.data["link_requests"] = self.requests()[-300:]
            self.settings.save()
        threading.Thread(target=self.push_request, args=(r,), daemon=True).start()
        return r

    def decide(self, rid, allow, perm=None, days=None, pool=None, path=None, by="RAIDPool"):
        with self.settings.lock:
            r = next((x for x in self.requests() if x["id"] == rid), None)
            if not r:
                raise ValueError("Anfrage nicht gefunden")
            if r["status"] != "pending":
                return r
            if not allow:
                r.update(status="denied", decided=_now(), by=by)
                self.settings.save()
                return r
            parent = self.link_by_id(r["link"]) if r.get("link") else None
            days = self.cfg()["default_days"] if days is None else int(days)
            if parent:
                want = perm or r["want"]
                order = {"r": 0, "rw": 1, "rwd": 2}
                perm = want if order[want] <= order[parent["perm"]] else parent["perm"]
                data = {"name": f"{parent['name']} – {r['name']}", "mode": "public", "perm": perm,
                        "pool": parent["pool"], "path": parent["path"], "limits": parent.get("limits"),
                        "listed": False, "requests": False}
            else:
                if not pool:
                    raise ValueError("Für diese Anfrage bitte einen Ordner wählen")
                data = {"name": f"Für {r['name']}", "mode": "public", "perm": perm or r["want"], "pool": pool,
                        "path": path or "", "listed": False, "requests": False}
            if days:
                data["expires"] = _now() + days * 86400
            lk = self.create(data)
            r.update(status="approved", decided=_now(), by=by, granted=lk["id"])
            self.settings.save()
        log.info("Zugriffsanfrage von %s erlaubt (%s)", r["name"], by)
        return r

    def request_status(self, token):
        if not TOKEN_RE.match(token or ""):
            return None
        r = next((x for x in self.requests() if hmac.compare_digest(x["token"], token)), None)
        if not r:
            return None
        out = {"status": r["status"], "name": r["name"], "link_name": r.get("link_name"), "created": r["created"]}
        if r["status"] == "approved":
            lk = self.link_by_id(r.get("granted"))
            if lk and lk.get("enabled", True):
                out["link"] = lk["token"]
                out["expires"] = lk.get("expires")
        return out

    # ------------------------------------------------------------ Push-Benachrichtigungen
    def notify_targets(self):
        try:
            from .health import ha_call  # noqa: PLC0415
            services = ha_call("GET", "services") or []
        except Exception:  # noqa: BLE001
            return []
        for d in services:
            if d.get("domain") == "notify":
                return sorted(s for s in (d.get("services") or {}) if s.startswith("mobile_app_"))
        return []

    def push_request(self, r):
        from .health import ha_call  # noqa: PLC0415
        targets = self.cfg()["notify"]
        if targets is None:
            targets = self.notify_targets()
        where = f"für „{r['link_name']}“" if r.get("link_name") else "(ohne bestimmten Ordner)"
        want = {"r": "lesen", "rw": "lesen + schreiben", "rwd": "lesen, schreiben, löschen"}[r["want"]]
        msg = f"{r['name']} möchte Zugriff {where} – {want}."
        if r.get("message"):
            msg += f"\n„{r['message'][:200]}“"
        slug = os.environ.get("HOSTNAME", "").replace("-", "_") or "raidpool"
        from .i18n import tr  # noqa: PLC0415
        msg = tr(msg)
        actions = ([{"action": f"RAIDPOOL_ALLOW_{r['id']}", "title": tr("Erlauben")},
                    {"action": f"RAIDPOOL_DENY_{r['id']}", "title": tr("Ablehnen"), "destructive": True}]
                   if r.get("link") else [])
        data = {"tag": f"raidpool_req_{r['id']}", "group": "raidpool", "url": f"/hassio/ingress/{slug}",
                "clickAction": f"/hassio/ingress/{slug}"}
        if actions:
            data["actions"] = actions
        for t in targets:
            try:
                ha_call("POST", f"services/notify/{t}", {"title": tr("RAIDPool: Zugriffsanfrage"), "message": msg,
                                                         "data": data})
            except Exception as err:  # noqa: BLE001
                log.warning("Push an %s fehlgeschlagen: %s", t, err)
        try:
            ha_call("POST", "services/persistent_notification/create",
                    {"title": tr("RAIDPool: Zugriffsanfrage"), "notification_id": f"raidpool_req_{r['id']}",
                     "message": msg + "\n\n" + tr("Erlauben oder ablehnen in RAIDPool → Freigaben → Externe Links.")})
        except Exception:  # noqa: BLE001
            pass

    def _dismiss(self, rid):
        from .health import ha_call  # noqa: PLC0415
        try:
            ha_call("POST", "services/persistent_notification/dismiss", {"notification_id": f"raidpool_req_{rid}"})
        except Exception:  # noqa: BLE001
            pass

    def action_loop(self):
        """Antworten auf Push-Aktionen (Erlauben/Ablehnen) über die HA-WebSocket-API empfangen."""
        if config.DEV or not os.environ.get("SUPERVISOR_TOKEN"):
            self.ws_state = "nur in Home Assistant"
            return
        while not self.stop.is_set():
            try:
                self.ws_state = "verbinde"
                ws = WsClient("supervisor", 80, "/core/websocket", os.environ["SUPERVISOR_TOKEN"],
                              extra_headers={"Authorization": f"Bearer {os.environ['SUPERVISOR_TOKEN']}"})
                ws.send({"id": 1, "type": "subscribe_events", "event_type": "mobile_app_notification_action"})
                self.ws_state = "bereit"
                while not self.stop.is_set():
                    msg = ws.recv()
                    if msg is None:
                        continue
                    if msg.get("type") != "event":
                        continue
                    act = ((msg.get("event") or {}).get("data") or {}).get("action") or ""
                    m = re.match(r"^RAIDPOOL_(ALLOW|DENY)_([0-9a-f]{10})$", act)
                    if not m:
                        continue
                    try:
                        self.decide(m.group(2), m.group(1) == "ALLOW", by="Push")
                        self._dismiss(m.group(2))
                    except Exception as err:  # noqa: BLE001
                        log.warning("Push-Aktion: %s", err)
            except Exception as err:  # noqa: BLE001
                self.ws_state = f"getrennt ({err})"
                log.debug("Push-Aktionen: %s", err)
            self.stop.wait(30)

    # ------------------------------------------------------------ Server
    def start(self):
        threading.Thread(target=self.action_loop, daemon=True, name="link-actions").start()
        self.direct.start(self.stop)
        self.restart_server()
        threading.Thread(target=self._cleanup_loop, daemon=True, name="link-cleanup").start()

    def restart_server(self):
        with self.lock:
            if self.server:
                srv, self.server = self.server, None
                threading.Thread(target=srv.shutdown, daemon=True).start()
                srv.server_close()
            c = self.cfg()
            if not c["enabled"]:
                self.server_error = None
                return
            wanted = int(os.environ.get("NAS_SHARE_PORT") or c["port"])
            errors = []
            for port in dict.fromkeys([wanted, 38098, 38099, 48098, 8098]):
                try:
                    srv = ThreadingHTTPServer(("0.0.0.0", port), make_public_handler(self))
                except OSError as err:
                    errors.append(f"Port {port}: {err.strerror or err}")
                    continue
                srv.daemon_threads = True
                try:
                    if c["tls"]:
                        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                        ctx.load_cert_chain(config.ROOT + c["tls_cert"], config.ROOT + c["tls_key"])
                        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
                except Exception as err:  # noqa: BLE001
                    srv.server_close()
                    self.server_error = f"HTTPS: {err}"
                    log.error("Freigabe-Links: %s", self.server_error)
                    return
                self.server, self.actual_port = srv, port
                self.server_error = None if port == wanted else \
                    f"Port {wanted} ist schon von einem anderen Dienst belegt – Link-Server läuft auf Port {port}"
                threading.Thread(target=srv.serve_forever, daemon=True, name="link-server").start()
                log.info("Freigabe-Links: Server auf Port %s%s", port, " (HTTPS)" if c["tls"] else "")
                return
            self.server_error = "Kein freier Port: " + "; ".join(errors)
            log.error("Freigabe-Links: %s", self.server_error)

    def _cleanup_loop(self):
        """Abgebrochene Uploads (älter als 24 h) entfernen, abgelaufene Anfragen schließen."""
        while not self.stop.wait(3600):
            for lk in list(self.links()):
                try:
                    _, base, _ = self.resolve(lk, "")
                except Exception:  # noqa: BLE001
                    continue
                for root, dirs, files in os.walk(base):
                    dirs[:] = [d for d in dirs if not hidden(d)]
                    for f in files:
                        if f.startswith(".rp-upload-"):
                            p = os.path.join(root, f)
                            try:
                                if time.time() - os.path.getmtime(p) > 86400:
                                    os.unlink(p)
                            except OSError:
                                pass
            changed = False
            for r in self.requests():
                if r["status"] == "pending" and r["created"] < _now() - 14 * 86400:
                    r["status"] = "expired"
                    changed = True
            if changed:
                self.settings.save()


# ---------------------------------------------------------------- WebSocket (ohne Zusatzpakete)
class WsClient:
    def __init__(self, host, port, path, token, extra_headers=None, use_ssl=False, timeout=None):
        s = socket.create_connection((host, port), timeout=30)
        if use_ssl:
            s = ssl._create_unverified_context().wrap_socket(s, server_hostname=host)  # noqa: SLF001
        key = base64.b64encode(os.urandom(16)).decode()
        head = (f"GET {path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n")
        for k, v in (extra_headers or {}).items():
            head += f"{k}: {v}\r\n"
        s.sendall((head + "\r\n").encode())
        self.s = s
        self.f = s.makefile("rb")
        line = self.f.readline()
        if b" 101 " not in line:
            raise RuntimeError(f"WebSocket abgelehnt: {line!r}")
        while self.f.readline() not in (b"\r\n", b""):
            pass
        s.settimeout(timeout)
        self.recv()                                         # auth_required
        self.send({"type": "auth", "access_token": token})
        if (self.recv() or {}).get("type") != "auth_ok":
            raise RuntimeError("Anmeldung an Home Assistant fehlgeschlagen")

    def _frame(self, opcode, data):
        head = bytearray([0x80 | opcode])
        n = len(data)
        if n < 126:
            head.append(0x80 | n)
        elif n < 65536:
            head += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            head += bytes([0x80 | 127]) + struct.pack(">Q", n)
        mask = os.urandom(4)
        return bytes(head) + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data))

    def send(self, obj):
        self.s.sendall(self._frame(0x1, json.dumps(obj).encode()))

    def _read(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.f.read(n - len(buf))
            if not chunk:
                raise ConnectionError("Verbindung getrennt")
            buf += chunk
        return buf

    def recv(self):
        msg = b""
        while True:
            b1, b2 = self._read(2)
            op = b1 & 0x0F
            n = b2 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            mask = self._read(4) if b2 & 0x80 else None
            data = self._read(n)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if op == 0x8:
                raise ConnectionError("Verbindung geschlossen")
            if op == 0x9:
                self.s.sendall(self._frame(0xA, data))
                continue
            if op == 0xA:
                continue
            msg += data
            if b1 & 0x80:
                return json.loads(msg.decode())

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass


def ha_ws_user(port, use_ssl, access_token):
    ws = WsClient("127.0.0.1", port, "/api/websocket", access_token, use_ssl=use_ssl, timeout=20)
    try:
        ws.send({"id": 1, "type": "auth/current_user"})
        while True:
            msg = ws.recv()
            if msg.get("id") == 1:
                if not msg.get("success"):
                    raise Denied(403, "Benutzer nicht lesbar")
                return msg["result"]
    finally:
        ws.close()


# ---------------------------------------------------------------- öffentlicher HTTP-Handler
SEC_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Opener-Policy": "same-origin",
}
PAGE_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
            "media-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


def make_public_handler(mgr, direct=False):
    class Handler(BaseHTTPRequestHandler):
        is_direct = direct
        server_version = "RAIDPool"
        sys_version = ""
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            log.debug("link-http %s: " + fmt, self.client_ip(), *args)

        # ---- Hilfen
        def trusted(self):
            return self.client_address[0].startswith(TRUSTED_PROXY)

        def client_ip(self):
            if self.trusted():
                for h in ("CF-Connecting-IP", "X-Real-IP"):
                    if self.headers.get(h):
                        return self.headers[h].strip()
                xff = self.headers.get("X-Forwarded-For")
                if xff:
                    return xff.split(",")[0].strip()
            return self.client_address[0]

        def prefix(self):
            p = self.headers.get("X-Forwarded-Prefix") if self.trusted() else None
            return p.rstrip("/") if p and re.match(r"^/[\w/-]*$", p) else ""

        def secure(self):
            if mgr.cfg()["tls"]:
                return True
            proto = (self.headers.get("X-Forwarded-Proto") or "").lower()
            return proto == "https" or bool(self.headers.get("CF-Visitor", "").find("https") >= 0)

        def origin(self):
            host = self.headers.get("X-Forwarded-Host") if self.trusted() else None
            host = (host or self.headers.get("Host") or "").split(",")[0].strip()
            if not re.match(r"^[A-Za-z0-9.-]+(:\d+)?$", host):
                host = "localhost"
            return ("https" if self.secure() else "http") + "://" + host

        def session(self):
            raw = ""
            for part in (self.headers.get("Cookie") or "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == COOKIE:
                    raw = v
            return mgr.unsign(raw) if raw else {}

        def set_session(self, sess):
            sess["exp"] = _now() + SESSION_HOURS * 3600
            val = mgr.sign(sess)
            attrs = f"Path={self.prefix() or ''}/; HttpOnly; SameSite=Lax; Max-Age={SESSION_HOURS * 3600}"
            if self.secure():
                attrs += "; Secure"
            return f"{COOKIE}={val}; {attrs}"

        def cors(self):
            if not self.is_direct:
                return
            origin = self.headers.get("Origin")
            self.send_header("Access-Control-Allow-Origin", origin if origin and re.match(r"^https?://[A-Za-z0-9.:-]+$", origin) else "*")
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, PUT, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "X-RP, Content-Type")
            self.send_header("Access-Control-Expose-Headers", "Content-Range, Content-Length, Content-Disposition")
            self.send_header("Access-Control-Max-Age", "600")

        def send_common(self, code, ctype, length=None, extra=None):
            self.send_response(code)
            self.cors()
            self.send_header("Content-Type", ctype)
            if length is not None:
                self.send_header("Content-Length", str(length))
            for k, v in SEC_HEADERS.items():
                self.send_header(k, v)
            for k, v in (extra or {}).items():
                if isinstance(v, list):
                    for x in v:
                        self.send_header(k, x)
                else:
                    self.send_header(k, v)
            self.end_headers()

        def json(self, code, data, cookie=None):
            body = json.dumps(data, ensure_ascii=False).encode()
            extra = {"Cache-Control": "no-store"}
            if cookie:
                extra["Set-Cookie"] = cookie
            self.send_common(code, "application/json; charset=utf-8", len(body), extra)
            if self.command != "HEAD":
                self.wfile.write(body)

        def redirect(self, location, cookie=None):
            extra = {"Location": location, "Cache-Control": "no-store"}
            if cookie:
                extra["Set-Cookie"] = cookie
            self.send_common(302, "text/plain", 0, extra)

        def body_json(self):
            self._consumed = True
            n = int(self.headers.get("Content-Length") or 0)
            if n > 100_000:
                raise Denied(413, "Zu groß")
            try:
                return json.loads(self.rfile.read(n) or b"{}")
            except ValueError as err:
                raise Denied(400, "Ungültige Anfrage") from err

        def csrf(self):
            if self.headers.get("X-RP") != "1":
                raise Denied(403, "Anfrage abgelehnt")

        def static(self, name):
            full = os.path.realpath(os.path.join(PUBLIC_WEB, name))
            if not full.startswith(os.path.realpath(PUBLIC_WEB) + os.sep) or not os.path.isfile(full):
                raise Denied(404, "Nicht gefunden")
            with open(full, "rb") as fh:
                body = fh.read()
            ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
            extra = {"Cache-Control": "no-cache"}
            if name.endswith(".html"):
                csp = PAGE_CSP
                d = mgr.direct
                if d.usable():          # direkter Weg: Up-/Downloads gehen an die direkte Adresse
                    o = d.public_base()
                    csp = csp.replace("connect-src 'self'", f"connect-src 'self' {o}").replace(
                        "img-src 'self'", f"img-src 'self' {o}").replace("media-src 'self'", f"media-src 'self' {o}")
                extra["Content-Security-Policy"] = csp
                body = body.replace(b"%BASE%", (self.prefix() + "/").encode())
                title = (mgr.cfg().get("portal_title") or "RAIDPool").encode()
                body = body.replace(b"%TITLE%", title.replace(b"<", b"").replace(b"&", b""))
            self.send_common(200, ctype + ("; charset=utf-8" if ctype.startswith("text/") else ""), len(body), extra)
            if self.command != "HEAD":
                self.wfile.write(body)

        def link_for(self, token, need_access=True):
            lk = mgr.link_by_token(token)
            if not lk or not lk.get("enabled", True):
                raise Denied(404, "Link nicht gefunden oder abgelaufen")
            if lk.get("expires") and lk["expires"] < _now():
                raise Denied(410, "Dieser Link ist abgelaufen")
            if need_access and not mgr.can_access(lk, self.session()):
                raise Denied(401, "Anmeldung erforderlich")
            return lk

        # ---- Routing
        def handle_one(self):
            u = urlparse(self.path)
            p = u.path
            pre = self.prefix()
            if pre and p.startswith(pre):
                p = p[len(pre):] or "/"
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            m = self.command
            if self.is_direct:
                return self.handle_direct(m, p, q)
            if m in ("GET", "HEAD"):
                if p in ("/", "/index.html") or re.match(r"^/(s|r)/[A-Za-z0-9_-]+/?$", p):
                    return self.static("index.html")
                if p.startswith("/static/"):
                    return self.static(p[8:])
                if p == "/favicon.ico" or p == "/icon.svg":
                    return self.static("icon.svg")
                if p == "/auth/login":
                    return self.auth_login(q)
                if p == "/auth/callback":
                    return self.auth_callback(q)
                if p == "/api/portal":
                    return self.api_portal()
                mm = re.match(r"^/api/r/([A-Za-z0-9_-]+)$", p)
                if mm:
                    st = mgr.request_status(mm.group(1))
                    return self.json(200, st) if st else self.json(404, {"error": "Anfrage nicht gefunden"})
                mm = re.match(r"^/api/s/([A-Za-z0-9_-]+)/(info|list|dl|zip|search|thumb)$", p)
                if mm:
                    return self.link_get(mm.group(1), mm.group(2), q)
            elif m == "POST":
                self.csrf()
                if p == "/auth/logout":
                    self.body_json()
                    return self.json(200, {"ok": True}, cookie=self.set_session({}))
                if p == "/api/request":
                    r = mgr.new_request(self.client_ip(), self.body_json())
                    return self.json(200, {"token": r["token"]})
                mm = re.match(r"^/api/s/([A-Za-z0-9_-]+)/(login|mkdir|delete|rename|ticket|rtc)$", p)
                if mm:
                    return self.link_post(mm.group(1), mm.group(2), self.body_json())
            elif m == "PUT":
                self.csrf()
                mm = re.match(r"^/api/s/([A-Za-z0-9_-]+)/upload$", p)
                if mm:
                    lk = self.link_for(mm.group(1))
                    n = int(self.headers.get("Content-Length") or -1)
                    if n < 0:
                        raise Denied(411, "Länge fehlt")
                    res = mgr.upload_chunk(lk, q.get("path", ""), q.get("name", ""), q.get("id", ""),
                                           int(q.get("offset", 0)), int(q.get("total", 0)), n, self.rfile,
                                           overwrite=q.get("overwrite") == "1")
                    self._consumed = True
                    return self.json(200, res)
            raise Denied(404, "Nicht gefunden")

        def handle_direct(self, m, p, q):
            """Direkter Weg (ohne Cloudflare): nur Datentransfer mit signiertem Ticket."""
            if m == "OPTIONS":
                self.send_common(204, "text/plain", 0)
                return None
            if p == "/ping":
                return self.json(200, {"ok": True})
            mm = re.match(r"^/d/([A-Za-z0-9_.=-]+)/(dl|zip|upload|list)$", p)
            if not mm:
                raise Denied(404, "Nicht gefunden")
            lk = mgr.check_ticket(mm.group(1))
            action = mm.group(2)
            if m in ("GET", "HEAD") and action == "dl":
                return self.download(lk, q.get("path", ""), q.get("inline") == "1")
            if m == "GET" and action == "zip":
                return self.zip(lk, q.get("path", ""))
            if m == "GET" and action == "list":
                return self.json(200, mgr.listdir(lk, q.get("path", "")))
            if m == "PUT" and action == "upload":
                self.csrf()
                n = int(self.headers.get("Content-Length") or -1)
                if n < 0:
                    raise Denied(411, "Länge fehlt")
                res = mgr.upload_chunk(lk, q.get("path", ""), q.get("name", ""), q.get("id", ""),
                                       int(q.get("offset", 0)), int(q.get("total", 0)), n, self.rfile,
                                       overwrite=q.get("overwrite") == "1")
                self._consumed = True
                return self.json(200, res)
            raise Denied(405, "Nicht erlaubt")

        def _dispatch(self):
            self._consumed = False
            try:
                self.handle_one()
                # Anfrage-Inhalt nicht gelesen (z. B. Abmelden)? Dann Verbindung schließen – sonst landet der
                # Rest im nächsten Request („{}GET …“)
                if not self._consumed and int(self.headers.get("Content-Length") or 0) > 0:
                    self.close_connection = True
            except Denied as err:
                self.close_connection = True
                msg = str(err)
                try:
                    msg = json.loads(msg)
                except ValueError:
                    pass
                self.json(err.code, {"error": msg} if isinstance(msg, str) else dict(msg, error="offset"))
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True
            except Exception as err:  # noqa: BLE001
                log.exception("Freigabe-Link: Fehler")
                self.close_connection = True
                try:
                    self.json(500, {"error": f"Serverfehler: {err}"})
                except Exception:  # noqa: BLE001
                    pass

        do_GET = do_HEAD = do_POST = do_PUT = do_OPTIONS = _dispatch

        # ---- Portal & Anmeldung
        def api_portal(self):
            sess = self.session()
            ha = sess.get("ha")
            listed = []
            for lk in mgr.links():
                # Startseite: alle Freigaben mit Anmeldung (HA-Konto oder eigenes Login), die angezeigt werden sollen;
                # „Jeder mit Link“ nie – der Link selbst ist dort das Geheimnis
                if lk["mode"] == "public" or not lk.get("listed", True) or not lk.get("enabled", True):
                    continue
                if lk.get("expires") and lk["expires"] < _now():
                    continue
                listed.append({"token": lk["token"], "name": lk["name"], "perm": lk["perm"], "mode": lk["mode"],
                               "note": lk.get("note", ""), "access": mgr.can_access(lk, sess)})
            listed.sort(key=lambda x: (not x["access"], x["name"].lower()))
            c = mgr.cfg()
            return self.json(200, {"user": ha and {"name": ha["name"]}, "links": listed,
                                   "requests": c["requests"], "title": c.get("portal_title") or "RAIDPool"})

        def auth_login(self, q):
            nxt = q.get("next", "/")
            if not re.match(r"^/[A-Za-z0-9/_-]*$", nxt):
                nxt = "/"
            base = self.origin() + self.prefix()
            client_id = base + "/"
            redirect_uri = base + "/auth/callback"
            if mgr.cfg()["base"] == "own" or not self.prefix():
                ha = mgr.ha_external()
                if not ha:
                    raise Denied(503, "Externe Home-Assistant-Adresse unbekannt (in RAIDPool eintragen)")
            else:
                ha = self.origin()
            state = mgr.sign({"next": nxt, "exp": _now() + 600, "n": secrets.token_hex(8)})
            url = (f"{ha}/auth/authorize?response_type=code&client_id={urllib.parse.quote(client_id, safe='')}"
                   f"&redirect_uri={urllib.parse.quote(redirect_uri, safe='')}&state={urllib.parse.quote(state)}")
            return self.redirect(url)

        def auth_callback(self, q):
            st = mgr.unsign(q.get("state", ""))
            if not st or not q.get("code"):
                raise Denied(400, "Anmeldung abgebrochen")
            key = "ha:" + self.client_ip()
            mgr.throttle(key, 20)
            try:
                user = mgr.ha_exchange(q["code"], self.origin() + self.prefix() + "/")
            except Denied:
                mgr.fail(key)
                raise
            sess = self.session()
            sess["ha"] = user
            log.info("Freigabe-Links: %s hat sich mit Home Assistant angemeldet", user["name"])
            return self.redirect(self.prefix() + st.get("next", "/"), cookie=self.set_session(sess))

        # ---- Links
        def link_get(self, token, action, q):
            if action == "info":
                lk = self.link_for(token, need_access=False)
                sess = self.session()
                ok = mgr.can_access(lk, sess)
                if ok:
                    mgr.count_view(lk)
                lim = lk.get("limits") or {}
                return self.json(200, {
                    "name": lk["name"], "perm": lk["perm"], "mode": lk["mode"], "access": ok,
                    "note": lk.get("note", ""), "expires": lk.get("expires"), "limits": lim,
                    "used": lk.get("used") if lk["perm"] != "r" else None,
                    "requests": bool(lk.get("requests", True)) and mgr.cfg()["requests"],
                    "user": (sess.get("ha") or {}).get("name"), "login_user_hint": None})
            lk = self.link_for(token)
            if action == "list":
                return self.json(200, mgr.listdir(lk, q.get("path", "")))
            if action == "dl":
                return self.download(lk, q.get("path", ""), q.get("inline") == "1")
            if action == "zip":
                return self.zip(lk, q.get("path", ""))
            if action == "search":
                return self.json(200, mgr.search(lk, q.get("q", "")))
            if action == "thumb":
                path = mgr.thumb(lk, q.get("path", ""), int(q.get("s") or 320))
                with open(path, "rb") as fh:
                    data = fh.read()
                self.send_common(200, "image/jpeg", len(data), {"Cache-Control": "private, max-age=86400"})
                if self.command != "HEAD":
                    self.wfile.write(data)
                return None
            raise Denied(404, "Nicht gefunden")

        def link_post(self, token, action, body):
            if action == "login":
                lk = self.link_for(token, need_access=False)
                if lk["mode"] != "password":
                    raise Denied(400, "Kein Passwort nötig")
                key = f"pw:{lk['id']}:{self.client_ip()}"
                mgr.throttle(key, 8)
                mgr.throttle(f"pwlink:{lk['id']}", 60)
                if (str(body.get("user", "")).strip().lower() != lk.get("login_user", "").lower()
                        or not check_pw(str(body.get("password", "")), lk.get("login_hash", ""))):
                    mgr.fail(key)
                    mgr.fail(f"pwlink:{lk['id']}")
                    time.sleep(1)
                    raise Denied(403, "Benutzername oder Passwort falsch")
                sess = self.session()
                sess.setdefault("links", {})[lk["id"]] = _now() + SESSION_HOURS * 3600
                return self.json(200, {"ok": True}, cookie=self.set_session(sess))
            lk = self.link_for(token)
            if action == "ticket":
                return self.json(200, mgr.transport_for(lk))
            if action == "rtc":
                p2p = getattr(mgr, "p2p", None)
                if not p2p or not p2p.enabled():
                    raise Denied(404, "Peer-to-Peer ist aus")
                return self.json(200, {"sdp": p2p.answer(lk, str(body.get("sdp", "")))})
            if action == "mkdir":
                return self.json(200, mgr.mkdir(lk, body.get("path", ""), body.get("name", "")))
            if action == "delete":
                return self.json(200, mgr.remove(lk, body.get("path", "")))
            if action == "rename":
                return self.json(200, mgr.rename(lk, body.get("path", ""), body.get("name", "")))
            raise Denied(404, "Nicht gefunden")

        def download(self, lk, rel, inline):
            _, full, rel = mgr.resolve(lk, rel)
            if not os.path.isfile(full):
                raise Denied(404, "Datei nicht gefunden")
            size = os.path.getsize(full)
            ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
            name = os.path.basename(full)
            show = inline and ctype in INLINE_TYPES
            if not show:
                ctype = "application/octet-stream"
            if ctype == "text/plain":
                ctype = "text/plain; charset=utf-8"
            disp = ("inline" if show else "attachment") + f"; filename*=UTF-8''{urllib.parse.quote(name)}"
            start, end, code = 0, size - 1, 200
            rng = self.headers.get("Range")
            mm = re.match(r"^bytes=(\d*)-(\d*)$", rng or "")
            if mm and size:
                if mm.group(1):
                    start = int(mm.group(1))
                    end = int(mm.group(2)) if mm.group(2) else size - 1
                elif mm.group(2):
                    start = max(0, size - int(mm.group(2)))
                end = min(end, size - 1)
                if start > end:
                    self.send_common(416, "text/plain", 0, {"Content-Range": f"bytes */{size}"})
                    return
                code = 206
            extra = {"Content-Disposition": disp, "Accept-Ranges": "bytes", "Cache-Control": "private, no-store",
                     "Content-Security-Policy": "sandbox; default-src 'none'; img-src 'self'; media-src 'self'"}
            if code == 206:
                extra["Content-Range"] = f"bytes {start}-{end}/{size}"
            self.send_common(code, ctype, end - start + 1, extra)
            if self.command == "HEAD":
                return
            if start == 0:
                mgr.count_view(lk, "downloads")
            key = f"{lk['id']}:dl:{id(self)}"
            mgr.transfers[key] = {"link": lk["name"], "kind": "download", "name": name, "bytes": 0,
                                  "total": end - start + 1, "time": _now()}
            try:
                with open(full, "rb") as fh:
                    fh.seek(start)
                    left = end - start + 1
                    while left:
                        buf = fh.read(min(left, 1 << 20))
                        if not buf:
                            break
                        self.wfile.write(buf)
                        left -= len(buf)
                        mgr.transfers[key]["bytes"] += len(buf)
            finally:
                mgr.transfers.pop(key, None)

        def zip(self, lk, rel):
            base, full, rel = mgr.resolve(lk, rel)
            if not os.path.isdir(full):
                raise Denied(404, "Ordner nicht gefunden")
            name = (os.path.basename(full) if full != base else lk["name"]) + ".zip"
            self.close_connection = True
            self.send_response(200)
            self.cors()
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{urllib.parse.quote(name)}")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            for k, v in SEC_HEADERS.items():
                self.send_header(k, v)
            self.end_headers()
            mgr.count_view(lk, "downloads")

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

            n = 0
            with zipfile.ZipFile(_W(self.wfile), "w", zipfile.ZIP_STORED, allowZip64=True) as zf:
                for root, dirs, files in os.walk(full):
                    dirs[:] = sorted(d for d in dirs if not hidden(d))
                    for f in sorted(files):
                        if hidden(f):
                            continue
                        p = os.path.join(root, f)
                        if os.path.islink(p):
                            continue
                        arc = os.path.relpath(p, full)
                        try:
                            zf.write(p, arc)
                        except OSError:
                            continue
                        n += 1
                        if n >= 100_000:
                            return

    return Handler
