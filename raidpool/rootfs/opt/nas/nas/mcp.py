"""KI-Schnittstelle (MCP – Model Context Protocol) für Claude, ChatGPT, Gemini CLI und andere Assistenten,
dazu eine OpenSearch-Suche für die Windows-Verbundsuche im Explorer.

- Eigener Port (Standard 5010), Adresse mit geheimem Schlüssel: http(s)://host:port/mcp/<schlüssel>
  (oder Kopfzeile „Authorization: Bearer <schlüssel>“). Für Claude am besten über den Cloudflare-Tunnel freigeben.
- Standard: nur lesen. „Aktionen erlauben“ schaltet Links, Aufträge und Einstellungen frei. Löschen gibt es nicht.
- Jeder Aufruf wird protokolliert (sichtbar in der Oberfläche).
- Suchen laufen über das Dateiverzeichnis bzw. den Inhaltsindex – ohne Plattenzugriff.
"""
import base64
import collections
import hmac
import json
import logging
import os
import secrets
import socket
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.sax.saxutils import escape as xesc

from . import config
from . import qr
from .fulltext import EXT as DOC_EXT
from .fulltext import ext_of, extract

log = logging.getLogger("nas")

WRITE_TOOLS = {"create_share_link", "start_task", "set_duplication", "set_ntfs_driver", "set_content_search", "sorter_save_profile", "sorter_learn",
               "sorter_set_lists",
               "sorter_import_profile", "sorter_preview", "sorter_adjust", "sorter_apply", "sorter_cancel", "sorter_undo",
               "dupes_scan", "dupes_delete", "dupes_auto"}
DESTRUCTIVE = {"dupes_delete", "dupes_auto"}
DEFAULTS = {"enabled": False, "port": 5010, "actions": False, "token": "", "public_url": "", "app": True, "app_on": False}
PAIR_TTL = 600
DISCOVER_PORT = 5012          # Windows-App/Handy finden RAIDPool im Heimnetz per UDP-Rundruf
DISCOVER_ASK = b"RAIDPOOL-DISCOVER"


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("1.1.1.1", 53))   # es wird nichts gesendet – nur die passende Netzwerkkarte bestimmen
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()
_HA = {"t": 0, "v": {}}


def ha_info():
    """Adresse von Home Assistant für unterwegs (eigene Domain, Cloudflare, Nabu Casa …) und der Ingress-Pfad
    von RAIDPool – damit die Apps unterwegs auch ohne eigene RAIDPool-Adresse über Home Assistant verbinden."""
    if time.time() - _HA["t"] < 600:
        return _HA["v"]
    v = {}
    tok = os.environ.get("SUPERVISOR_TOKEN")
    if tok:
        def get(path):
            req = urllib.request.Request(f"http://supervisor{path}", headers={"Authorization": f"Bearer {tok}"})
            with urllib.request.urlopen(req, timeout=8) as r:
                return json.loads(r.read() or b"{}")
        try:
            d = get("/addons/self/info").get("data") or {}
            v["ingress"], v["slug"] = (d.get("ingress_entry") or "").rstrip("/"), d.get("slug") or ""
        except Exception:  # noqa: BLE001
            pass
        try:
            cfg = get("/core/api/config")
            v["ha_url"] = (cfg.get("external_url") or "").rstrip("/")
            v["ha_local"] = (cfg.get("internal_url") or "").rstrip("/")
        except Exception:  # noqa: BLE001
            pass
        if not v.get("ha_url"):
            try:   # Nabu Casa: Fernzugriffs-Adresse aus dem Cloud-Status
                from .links import WsClient
                ws = WsClient("supervisor", 80, "/core/websocket", tok, extra_headers={"Authorization": f"Bearer {tok}"}, timeout=8)
                ws.send({"id": 1, "type": "cloud/status"})
                for _ in range(5):
                    msg = ws.recv() or {}
                    if msg.get("id") == 1:
                        r = msg.get("result") or {}
                        dom = (r.get("remote_domain") or "") if r.get("remote_enabled", True) else ""
                        if dom:
                            v["ha_url"] = "https://" + dom
                        break
            except Exception:  # noqa: BLE001
                pass
    _HA["t"], _HA["v"] = time.time(), v
    return v


PROTO = "2025-06-18"
TYPES = {
    "dokument": {"pdf", "doc", "docx", "odt", "rtf", "txt", "md"},
    "tabelle": {"xls", "xlsx", "xlsm", "ods", "csv"},
    "praesentation": {"ppt", "pptx", "odp"},
    "bild": {"jpg", "jpeg", "png", "gif", "heic", "heif", "webp", "tif", "tiff", "bmp", "cr2", "cr3", "nef", "arw", "dng", "raf", "orf", "rw2"},
    "video": {"mp4", "mkv", "avi", "mov", "m4v", "wmv", "flv", "webm", "ts", "m2ts", "mpg", "mpeg"},
    "audio": {"mp3", "flac", "m4a", "aac", "ogg", "wav", "opus", "wma"},
    "archiv": {"zip", "7z", "rar", "tar", "gz"},
    "mail": {"eml", "msg"},
}
HIDDEN = (".nas-recycle", ".nas-trash", ".raidpool-versions", ".raidpool-selftest", "$RECYCLE.BIN", "System Volume Information")


def _ts(t):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(t)) if t else None


def _size(n):
    n = float(n or 0)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}"
        n /= 1024
    return ""


def _when(v):
    """'2026-12-01', 'heute', 'gestern', '7d' (vor 7 Tagen) → Unix-Zeit."""
    if v in (None, ""):
        return None
    if isinstance(v, (int, float)):
        return int(v)
    s = str(v).strip().lower()
    day = time.mktime(time.strptime(time.strftime("%Y-%m-%d"), "%Y-%m-%d"))
    if s in ("heute", "today"):
        return int(day)
    if s in ("gestern", "yesterday"):
        return int(day - 86400)
    if s.endswith("d") and s[:-1].isdigit():
        return int(time.time() - int(s[:-1]) * 86400)
    if s.endswith("h") and s[:-1].isdigit():
        return int(time.time() - int(s[:-1]) * 3600)
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d", "%d.%m.%Y"):
        try:
            return int(time.mktime(time.strptime(s, fmt)))
        except ValueError:
            continue
    raise ValueError(f"Datum nicht verstanden: {v} (z. B. 2026-12-01, heute, gestern, 7d)")


class Mcp:
    def __init__(self, app):
        self.app = app
        self.settings = app.settings
        self.server = None
        self.error = None
        self.calls = collections.deque(maxlen=100)
        self.fails = {}
        self.pair = None          # (code, bis)

    # ---------------------------------------------------------------- Einstellungen
    def cfg(self):
        c = dict(DEFAULTS)
        c.update(self.settings.data.get("mcp") or {})
        if not c["token"]:
            c["token"] = secrets.token_urlsafe(24)
            with self.settings.lock:
                self.settings.data.setdefault("mcp", {})["token"] = c["token"]
                self.settings.save()
        return c

    def set_cfg(self, values):
        with self.settings.lock:
            cur = self.settings.data.setdefault("mcp", {})
            for k in ("enabled", "actions", "app", "app_on"):
                if k in values:
                    cur[k] = bool(values[k])
            if "port" in values:
                p = int(values["port"])
                if not 1024 <= p <= 65535:
                    raise ValueError("Port zwischen 1024 und 65535")
                cur["port"] = p
            if "public_url" in values:
                cur["public_url"] = str(values["public_url"] or "").strip().rstrip("/")
            if values.get("new_token"):
                cur["token"] = secrets.token_urlsafe(24)
            self.settings.save()
        self.restart()
        return self.status()

    def status(self):
        c = self.cfg()
        host = self.app.smb.server_name().lower()
        local = f"http://{host}:{c['port']}"
        out = {"config": {k: v for k, v in c.items() if k != "token"}, "running": bool(self.server) and c["enabled"], "app_running": bool(self.server),
               "error": self.error,
               "calls": list(self.calls)[:40],
               "devices": [{**{k: d.get(k) for k in ("id", "name", "created", "last", "ip")}, "user": self._uname(d.get("user"))} for d in self.devices()],
               "pair": {"code": self.pair[0], "until": int(self.pair[1])} if self.pair and self.pair[1] > time.time() else None,
               "app_url_local": f"{local}/", "app_url_public": (c["public_url"] + "/") if c["public_url"] else None,
               "app_url_ip": f"http://{lan_ip()}:{c['port']}/", "ha_url": ha_info().get("ha_url", "")}
        if out["pair"]:
            # QR-Code zum Koppeln: Handy-Kamera öffnet den Link, Windows-App kann ihn einfügen
            qrs = []
            for label, base in (("Heimnetz", f"http://{lan_ip()}:{c['port']}"), ("Unterwegs", c["public_url"])):
                if base:
                    u = f"{base}/app/qr?c={out['pair']['code']}"
                    try:
                        qrs.append({"label": label, "url": u, "svg": qr.svg(u, scale=4)})
                    except ValueError:
                        pass
            out["pair"]["qr"] = qrs
        if c["enabled"]:
            out["token"] = c["token"]
            out["url_local"] = f"{local}/mcp/{c['token']}"
            if c["public_url"]:
                out["url_public"] = f"{c['public_url']}/mcp/{c['token']}"
            out["opensearch"] = f"{c['public_url'] or local}/opensearch/{c['token']}.osdx"
        return out

    # ---------------------------------------------------------------- Server
    def start(self):
        self.restart()

    def _discover_loop(self, sock):
        while True:
            try:
                data, addr = sock.recvfrom(512)
            except OSError:
                return   # Socket geschlossen
            if not data.startswith(DISCOVER_ASK):
                continue
            try:
                c = self.cfg()
                ip = lan_ip()
                try:   # die eigene Adresse in Richtung des Fragenden (z. B. anderes Netz/VLAN)
                    t = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                    t.connect((addr[0], 9))
                    ip = t.getsockname()[0]
                    t.close()
                except OSError:
                    pass
                ans = {"app": "RAIDPool", "name": self.app.smb.server_name(), "version": getattr(self.app, "version", ""),
                       "url": f"http://{ip}:{c['port']}", "public": c["public_url"] or "", "ha_url": ha_info().get("ha_url", "")}
                sock.sendto(json.dumps(ans).encode(), addr)
            except Exception:  # noqa: BLE001
                pass

    def stop(self):
        if getattr(self, "disc", None):
            try:
                self.disc.close()
            except OSError:
                pass
            self.disc = None
        if self.server:
            try:
                self.server.shutdown()
                self.server.server_close()
            except Exception:  # noqa: BLE001
                pass
        self.server = None

    def restart(self):
        self.stop()
        c = self.cfg()
        self.error = None
        # Der Port dient zwei Dingen: KI-Schnittstelle (enabled) und Zugang für Windows-App/Handy (app_on oder gekoppelte Geräte)
        app_on = c.get("app", True) and (c.get("app_on") or bool(self.devices()))
        if not c["enabled"] and not app_on:
            return
        try:
            factory = getattr(self.app, "make_handler", None)
            handler = make_remote_handler(self, factory) if factory and app_on else make_handler(self)
            srv = ThreadingHTTPServer(("127.0.0.1" if config.DEV else "", c["port"]), handler)
            srv.daemon_threads = True
            threading.Thread(target=srv.serve_forever, daemon=True, name="mcp").start()
            self.server = srv
            log.info("%s auf Port %s bereit", "KI-Schnittstelle (MCP)" + (" und App-Zugang" if app_on else "") if c["enabled"] else "App-Zugang", c["port"])
            if app_on:
                try:
                    ds = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                    ds.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    ds.bind(("127.0.0.1" if config.DEV else "", DISCOVER_PORT))
                    self.disc = ds
                    threading.Thread(target=self._discover_loop, args=(ds,), daemon=True, name="discover").start()
                except OSError as err:
                    log.warning("Suche im Heimnetz (UDP %s): %s", DISCOVER_PORT, err)
        except Exception as err:  # noqa: BLE001
            self.error = f"Port {c['port']}: {err}"
            log.warning("KI-Schnittstelle: %s", err)

    def check_token(self, tok, ip):
        if self.fails.get(ip, (0, 0))[0] >= 10 and time.time() - self.fails[ip][1] < 600:
            return False
        ok = bool(tok) and hmac.compare_digest(tok, self.cfg()["token"])
        if not ok:
            n, _ = self.fails.get(ip, (0, 0))
            self.fails[ip] = (n + 1, time.time())
        return ok

    # ---------------------------------------------------------------- Geräte (Windows-App) koppeln
    def devices(self):
        return self.settings.data.setdefault("app_devices", [])

    def new_pair_code(self):
        c = self.cfg()
        if not c.get("app_on") or not self.server:   # Koppeln schaltet den Zugang für Windows-App/Handy ein
            with self.settings.lock:
                self.settings.data.setdefault("mcp", {})["app_on"] = True
                self.settings.data["mcp"]["app"] = True
                self.settings.save()
            self.restart()
        code = f"{secrets.randbelow(1_000_000):06d}"
        from .fileman import REQ  # noqa: PLC0415
        # Code gehört dem HA-Benutzer, der ihn erzeugt hat: das gekoppelte Gerät bekommt genau dessen Rechte
        self.pair = (code, time.time() + PAIR_TTL, getattr(REQ, "user", None))
        return {"code": code, "until": int(self.pair[1])}

    def do_pair(self, code, name, ip):
        if self.fails.get(ip, (0, 0))[0] >= 10 and time.time() - self.fails[ip][1] < 600:
            raise ValueError("Zu viele Versuche – bitte 10 Minuten warten")
        if not self.pair or self.pair[1] < time.time() or not hmac.compare_digest(str(code or "").strip(), self.pair[0]):
            n, _ = self.fails.get(ip, (0, 0))
            self.fails[ip] = (n + 1, time.time())
            raise ValueError("Code falsch oder abgelaufen")
        uid = self.pair[2] if len(self.pair) > 2 else None
        self.pair = None
        tok = secrets.token_urlsafe(32)
        dev = {"id": secrets.token_hex(4), "name": str(name or "Windows-PC")[:60], "token": tok,
               "created": int(time.time()), "last": int(time.time()), "ip": ip, "user": uid}
        with self.settings.lock:
            self.devices().append(dev)
            self.settings.save()
        log.info("Gerät „%s“ gekoppelt", dev["name"])
        return {"token": tok, "id": dev["id"], "server": self.app.smb.server_name(), "version": getattr(self.app, "version", "")}

    def remove_device(self, did):
        with self.settings.lock:
            self.settings.data["app_devices"] = [d for d in self.devices() if d["id"] != did]
            self.settings.save()
        return self.status()

    def _uname(self, uid):
        if not uid:
            return None
        try:
            return self.app.fm._ha_auth()[1].get(uid) or uid  # noqa: SLF001
        except Exception:  # noqa: BLE001
            return uid

    def pair_ha(self, name):
        """Koppeln über Home Assistant (unterwegs): wer per Ingress kommt, ist schon bei HA angemeldet."""
        code = self.new_pair_code()["code"]
        return self.do_pair(code, name, "Home Assistant")

    def device_ok(self, tok, ip):
        return bool(self.device_of(tok, ip))

    def device_of(self, tok, ip):
        """Gekoppeltes Gerät zum Schlüssel (oder None)."""
        if not tok:
            return None
        for d in self.devices():
            if hmac.compare_digest(tok, d["token"]):
                if time.time() - d.get("last", 0) > 300:
                    d["last"], d["ip"] = int(time.time()), ip
                return d
        n, _ = self.fails.get(ip, (0, 0))
        self.fails[ip] = (n + 1, time.time())
        return None

    def unc_of(self, root, path):
        kind, _, rid = (root or "").partition(":")
        if kind == "share":   # Nicht-Admins sehen Freigaben direkt
            sh = next((x for x in self.app.smb.shares() if x.get("id") == rid), None)
            if not sh:
                return None
            sub = (path or "").strip("/")
            return "\\\\" + self.app.smb.server_name() + "\\" + sh["name"] + ("\\" + sub.replace("/", "\\") if sub else "")
        if kind != "pool":
            return None
        pool = self.settings.pool(rid)
        return self._unc(pool, (path or "").strip("/")) if pool else None

    def app_search(self, q, limit=40):
        """Schnellsuche der Windows-App: Namen und Inhalte, mit Windows-Pfad."""
        words = [w for w in str(q or "").split() if w][:6]
        out, seen = [], set()
        if not words:
            return {"items": []}
        for pool in self._pools():
            for path, size, mtime in self._index_query(pool, words, None, "", None, None, limit):
                seen.add((pool["id"], path))
                out.append(dict(self._item(pool, path, size, mtime), root=f"pool:{pool['id']}", rel=path, hit="name"))
        try:
            for h in self.app.fulltext.search(q, None, "", limit)["items"]:
                pool = next((p for p in self._pools() if p["id"] == h["pool"]), None)
                if pool and (pool["id"], h["path"]) not in seen:
                    out.append(dict(self._item(pool, h["path"], h["size"], h["mtime"]), root=f"pool:{pool['id']}", rel=h["path"],
                                    hit="content", excerpt=h["snippet"].replace("[[", "»").replace("]]", "«")))
        except Exception:  # noqa: BLE001
            pass
        return {"items": out[:limit * 2]}

    # ---------------------------------------------------------------- Hilfen
    def _pools(self):
        return [p for p in self.settings.data.get("pools", []) if self.app.pools.is_mounted(p)]

    def _split(self, path):
        """„Pool/Ordner/Datei“ → (pool, rel). Ohne Poolnamen: erster Pool."""
        parts = [x for x in str(path or "").replace("\\", "/").split("/") if x not in ("", ".")]
        if ".." in parts:
            raise ValueError("Ungültiger Pfad")
        pools = self._pools()
        if not pools:
            raise ValueError("Kein Pool eingebunden")
        if parts:
            for p in pools:
                if parts[0].casefold() in (p["name"].casefold(), p["id"].casefold()):
                    return p, "/".join(parts[1:])
        return pools[0], "/".join(parts)

    def _show(self, pool, rel):
        return f"{pool['name']}/{rel}" if rel else pool["name"]

    def _full(self, pool, rel):
        base = self.app.pools.mountpoint(pool)
        full = os.path.realpath(os.path.join(base, rel))
        if full != base and not full.startswith(base.rstrip("/") + "/"):
            raise ValueError("Ungültiger Pfad")
        return full

    def _unc(self, pool, rel):
        """Windows-Pfad über die passendste Freigabe (\\\\SERVER\\Freigabe\\…) – oder None."""
        best = None
        for s in self.app.smb.shares():
            if s.get("pool") != pool["id"]:
                continue
            sp = (s.get("path") or "").strip("/")
            if not sp or rel == sp or rel.startswith(sp + "/"):
                if best is None or len(sp) > len((best.get("path") or "").strip("/")):
                    best = s
        if not best:
            return None
        sp = (best.get("path") or "").strip("/")
        sub = rel[len(sp):].strip("/") if sp else rel
        return "\\\\" + self.app.smb.server_name() + "\\" + best["name"] + ("\\" + sub.replace("/", "\\") if sub else "")

    def _item(self, pool, rel, size, mtime, extra=None):
        d = {"path": self._show(pool, rel), "name": rel.rsplit("/", 1)[-1], "size": _size(size), "bytes": size,
             "modified": _ts(mtime)}
        unc = self._unc(pool, rel)
        if unc:
            d["windows"] = unc
        if extra:
            d.update(extra)
        return d

    def _index_query(self, pool, words=(), exts=None, prefix="", after=None, before=None, limit=50, order="mtime"):
        db = sqlite3.connect(f"file:{config.INDEX_DB}?mode=ro", uri=True, timeout=30)
        try:
            db.create_function("cf", 1, lambda x: (x or "").casefold(), deterministic=True)
            sql, args = "SELECT path, size, mtime FROM files WHERE pool=?", [pool["id"]]
            if prefix:
                sql += " AND path>=? AND path<?"
                args += [prefix + "/", prefix + "0"]
            for w in words:
                sql += " AND cf(path) LIKE ? ESCAPE '\\'"
                args.append("%" + w.casefold().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
            if after:
                sql += " AND mtime>=?"
                args.append(after)
            if before:
                sql += " AND mtime<?"
                args.append(before)
            sql += " ORDER BY mtime DESC" if order == "mtime" else " ORDER BY path"
            out = []
            for path, size, mtime in db.execute(sql, args):
                if any(h in path.split("/") for h in HIDDEN):
                    continue
                if exts and ext_of(path) not in exts:
                    continue
                if words and not all(w.casefold() in path.rsplit("/", 1)[-1].casefold() or w.casefold() in path.casefold() for w in words):
                    continue
                out.append((path, size, mtime))
                if len(out) >= limit:
                    break
            return out
        finally:
            db.close()

    @staticmethod
    def _exts(kind):
        if not kind:
            return None
        k = str(kind).lower().strip(". ")
        k = {"pdf": None, "excel": "tabelle", "word": "dokument", "foto": "bild", "fotos": "bild", "bilder": "bild",
             "präsentation": "praesentation", "powerpoint": "praesentation", "musik": "audio", "videos": "video"}.get(k, k)
        if k is None:
            return {"pdf"}
        if k in TYPES:
            return TYPES[k]
        return {x.strip(". ").lower() for x in str(kind).split(",") if x.strip()}

    # ---------------------------------------------------------------- Werkzeuge
    def tools(self):
        act = self.cfg()["actions"]
        T = [
            ("find_files", "Dateien auf dem Server suchen – nach Teilen des Namens/Pfads, Typ und Änderungsdatum. "
             "Schnell, ohne Plattenzugriff. Beispiel: Excel-Datei von gestern → type='tabelle', modified_after='gestern'.",
             {"query": {"type": "string", "description": "Wörter aus Datei- oder Ordnernamen (optional)"},
              "type": {"type": "string", "description": "dokument, tabelle, praesentation, pdf, bild, video, audio, archiv, mail oder Endungen wie 'xlsx,csv'"},
              "folder": {"type": "string", "description": "nur in diesem Ordner suchen, z. B. 'Server/ServerFolders/Dokumente'"},
              "modified_after": {"type": "string", "description": "z. B. 2026-12-01, heute, gestern, 7d"},
              "modified_before": {"type": "string"},
              "limit": {"type": "integer", "default": 30}}, []),
            ("recent_files", "Zuletzt geänderte oder hinzugekommene Dateien (neueste zuerst).",
             {"days": {"type": "number", "default": 2}, "folder": {"type": "string"}, "type": {"type": "string"},
              "limit": {"type": "integer", "default": 30}}, []),
            ("search_content", "Im Text von Dokumenten suchen (PDF, Word, Excel, PowerPoint, Text, Mails) – nur Ordner mit "
             "eingeschalteter Inhaltssuche. Liefert Fundstellen mit Textausschnitt.",
             {"query": {"type": "string"}, "folder": {"type": "string"}, "limit": {"type": "integer", "default": 20}}, ["query"]),
            ("read_file", "Inhalt einer Datei lesen: Text aus Dokumenten (PDF, Office, Text, Mail) oder ein Vorschaubild bei Fotos/Videos.",
             {"path": {"type": "string", "description": "z. B. 'Server/ServerFolders/Dokumente/Rechnung.pdf'"},
              "max_chars": {"type": "integer", "default": 20000}, "offset": {"type": "integer", "default": 0}}, ["path"]),
            ("list_folder", "Inhalt eines Ordners (Unterordner und Dateien).",
             {"path": {"type": "string", "description": "Ordner, leer = Liste der Pools"}, "limit": {"type": "integer", "default": 200}}, []),
            ("file_info", "Angaben zu einer Datei oder einem Ordner: Größe, Datum, Kopien/Duplizierung, Platten, Inhaltssuche.",
             {"path": {"type": "string"}}, ["path"]),
            ("nas_status", "Zustand des NAS: Pools, Belegung, Platten mit SMART und Temperatur, laufende Aufträge, Warnungen.",
             {}, []),
            ("activity_log", "Letzte Ereignisse (Duplizierung, Fehler, Warnungen, Aufträge).",
             {"limit": {"type": "integer", "default": 40}}, []),
            ("app_logs", "Diagnose-Protokoll des Players aus Browser, Windows- und Android-App (Start, Wiedergabe-Technik, "
             "Puffern, Fehler, Hänger). Ohne source: Liste der vorhandenen Quellen.",
             {"source": {"type": "string", "description": "browser, windows-app oder android-app"},
              "lines": {"type": "integer", "default": 200}, "search": {"type": "string"}}, []),
        ]
        if act:
            T += [
                ("create_share_link", "Freigabe-Link (nur lesen) für einen Ordner erstellen, z. B. um Dateien aufs Handy zu holen. "
                 "Bei einer Datei wird ihr Ordner freigegeben.",
                 {"path": {"type": "string"}, "days": {"type": "integer", "default": 7}, "name": {"type": "string"}}, ["path"]),
                ("start_task", "Auftrag starten: abgleich (schnell, anhand der Dateiliste), vollabgleich (alle Platten neu einlesen), ausbalancieren, integritaet (Prüfsummen), selbsttest, duplikatsuche, inhaltssuche.",
                 {"task": {"type": "string"}}, ["task"]),
                ("set_ntfs_driver", "NTFS-Treiber festlegen: 'ntfs3' (Kernel, schnell) oder 'ntfs-3g' (bewährt). Ohne disk für alle "
                 "Platten, mit disk (id aus nas_status) nur für diese Platte; driver='standard' entfernt die Ausnahme. "
                 "Wirkt beim nächsten Einhängen (Neustart von RAIDPool).",
                 {"driver": {"type": "string"}, "disk": {"type": "string"}}, ["driver"]),
                ("set_duplication", "Duplizierung eines Ordners setzen (Anzahl Kopien) oder auf 'geerbt' zurücksetzen (copies=0).",
                 {"path": {"type": "string"}, "copies": {"type": "integer"}}, ["path", "copies"]),
                ("set_content_search", "Inhaltssuche für einen Ordner ein-/ausschalten oder auf 'geerbt' (value=null).",
                 {"path": {"type": "string"}, "value": {"type": ["boolean", "null"]}}, ["path"]),
            ]
        T += self._sorter_tools(act)
        T += self._dupes_tools(act)
        ro = {"readOnlyHint": True, "openWorldHint": False}
        return [{"name": n, "description": d, "inputSchema": {"type": "object", "properties": p, "required": r},
                 "annotations": ro if n not in WRITE_TOOLS
                 else {"readOnlyHint": False, "destructiveHint": n in DESTRUCTIVE, "openWorldHint": False}} for n, d, p, r in T]

    # ---------------------------------------------------------------- Duplikate
    @staticmethod
    def _dupes_tools(act):
        T = [
            ("dupes_status", "Duplikatsuche: Fortschritt, letzter Lauf, Zusammenfassung (Gruppen, Dateien, verschwendeter Platz) "
             "und laufender Löschauftrag.", {}, []),
            ("dupes_groups", "Gefundene Duplikat-Gruppen seitenweise (gleicher Inhalt). Jede Gruppe: Größe, Anzahl, Pfade.",
             {"folder": {"type": "string", "description": "nur Gruppen mit einer Datei in diesem Ordner (mit Poolnamen, inkl. Unterordner)"},
              "search": {"type": "string"}, "offset": {"type": "integer", "default": 0},
              "limit": {"type": "integer", "default": 50},
              "sort": {"type": "string", "description": "wasted (Standard), size, count, name, folder, newest, oldest"}}, []),
        ]
        if act:
            T += [
                ("dupes_scan", "Duplikatsuche starten (aktualisiert vorher den Datei-Index). Mit 'folders' gezielt in diesen "
                 "Ordnern (Pfade mit Poolnamen); within=true: nur Duplikate innerhalb dieser Ordner.",
                 {"folders": {"type": "array", "items": {"type": "string"}}, "within": {"type": "boolean", "default": False}}, []),
                ("dupes_delete", "Duplikate löschen: die angegebenen Dateien (Pfade mit Poolnamen) kommen in den Papierkorb, sofern "
                 "dieser eingeschaltet ist. Je Gruppe bleibt immer mindestens eine Datei; vor dem Löschen wird der Inhalt "
                 "byteweise verglichen. Nur nach ausdrücklicher Freigabe durch den Nutzer.",
                 {"paths": {"type": "array", "items": {"type": "string"}},
                  "confirm": {"type": "boolean", "description": "muss true sein"}}, ["paths", "confirm"]),
                ("dupes_auto", "Duplikate eines Ordners automatisch auswählen: je Gruppe bleibt eine Datei – bevorzugt außerhalb "
                 "von „Zu entscheiden“/Ablage-Ordnern, mit dem aussagekräftigsten Namen. Gruppen, deren sortierte Kopien bei "
                 "verschiedenen Besitzern liegen (owner_depth Ebenen unter dem Ordner, z. B. zwei Darsteller), bleiben unberührt "
                 "und werden als Konflikt gemeldet. Ohne apply nur Vorschau (Anzahl, Größe, Beispiele); apply=true mit "
                 "confirm=true verschiebt die Auswahl in den Papierkorb – nur nach ausdrücklicher Freigabe durch den Nutzer.",
                 {"folder": {"type": "string", "description": "Ordner mit Poolnamen"},
                  "owner_depth": {"type": "integer", "default": 2},
                  "samples": {"type": "integer", "default": 15},
                  "apply": {"type": "boolean", "default": False},
                  "confirm": {"type": "boolean"}}, ["folder"]),
            ]
        return T

    def _dup_file(self, f):
        pool = self.settings.pool(f["pool"])
        return {"path": self._show(pool, f["path"]) if pool else f"{f.get('pool_name') or f['pool']}/{f['path']}",
                "modified": _ts(f.get("mtime"))}

    def t_dupes_status(self, a):
        st = self.app.dupes.status()
        sm = st.get("summary") or {}
        return {"progress": st.get("progress"), "last": st.get("last"),
                "summary": dict(sm, wasted_text=_size(sm.get("wasted") or 0)),
                "delete_job": st.get("delete_job"), "use_trash": (st.get("config") or {}).get("use_trash")}

    def t_dupes_groups(self, a):
        folder = None
        if a.get("folder"):
            pool, rel = self._split(a["folder"])
            folder = {"pool": pool["id"], "path": rel, "sub": True}
        limit = max(1, min(int(a.get("limit") or 50), 200))
        r = self.app.dupes.groups(int(a.get("offset") or 0), limit, str(a.get("search") or ""), False,
                                  str(a.get("sort") or "wasted"), folder)
        return {"total": r["total"], "groups": [
            {"size": _size(g["size"]), "bytes": g["size"], "count": g["count"], "wasted": _size(g["wasted"]),
             "same_name": g["same_name"], "files": [self._dup_file(f) for f in g["files"]]} for g in r["groups"]]}

    def t_dupes_scan(self, a):
        folders = []
        for x in a.get("folders") or []:
            pool, rel = self._split(x)
            folders.append(f"{pool['id']}:{rel}")
        self.app.dupes.start("KI", folders=folders or None, within=bool(a.get("within")))
        return {"started": True, "scope": self.app.dupes.scope_text()}

    def t_dupes_auto(self, a):
        pool, rel = self._split(a.get("folder"))
        r = self.app.dupes.select_smart({"pool": pool["id"], "path": rel, "sub": True},
                                        max(1, min(int(a.get("owner_depth") or 2), 6)),
                                        max(0, min(int(a.get("samples") if a.get("samples") is not None else 15), 100)))
        out = {"groups": r["groups"], "delete_files": r["files"], "frees": _size(r["bytes"]), "conflicts": r["conflicts"],
               "samples": [{"keep": self._show(pool, x["keep"]), "delete": [self._show(pool, d) for d in x["delete"]]}
                           for x in r["samples"]],
               "conflict_samples": [[self._show(pool, p) for p in c] for c in r["conflict_samples"]]}
        if a.get("apply"):
            if a.get("confirm") is not True:
                raise ValueError("Bitte mit confirm=true bestätigen")
            out["delete_job"] = self.app.dupes.delete_async([{"pool": i["pool"], "path": i["path"]} for i in r["items"]])
        return out

    def t_dupes_delete(self, a):
        if a.get("confirm") is not True:
            raise ValueError("Bitte mit confirm=true bestätigen")
        items = []
        for x in a.get("paths") or []:
            pool, rel = self._split(x)
            items.append({"pool": pool["id"], "path": rel})
        if not items:
            raise ValueError("Keine Pfade angegeben")
        return self.app.dupes.delete_async(items)

    # ---------------------------------------------------------------- Sortieren
    @staticmethod
    def _sorter_tools(act):
        prof = {"type": "string", "description": "Profil: ID oder Name"}
        plan = {"type": "string", "description": "ID der Vorschau (aus sorter_preview)"}
        T = [
            ("sorter_status", "Sortieren: Profile (Kurzform), aktuelle Vorschau, laufender Auftrag und letzte Läufe.", {}, []),
            ("sorter_profile", "Ein Sortier-Profil vollständig lesen (Quelle, Ziel, Regeln, Rest, Aufräumen, Zusatznamen …).",
             {"profile": prof}, ["profile"]),
            ("sorter_items", "Einträge der aktuellen Vorschau seitenweise: alter Pfad, neuer Ordner, Regel, Hinweis, abgewählt.",
             {"plan": plan, "offset": {"type": "integer", "default": 0}, "limit": {"type": "integer", "default": 200},
              "q": {"type": "string", "description": "Suche in alten/neuen Pfaden"},
              "rule": {"type": "string", "description": "nur diese Regel-ID (auch 'rest', 'tidy', 'hand')"},
              "only": {"type": "string", "description": "'notes' = nur mit Hinweis, 'skip' = nur abgewählte"}}, ["plan"]),
            ("sorter_export_profile", "Sortier-Profil als übertragbare JSON-Daten (für sorter_import_profile oder eine Datei).",
             {"profile": prof}, ["profile"]),
            ("sorter_lists", "Eigene Wortlisten des Sortierens (nur auf diesem Server): release_marks, release_words, sites, "
             "generic, common, stop.", {}, []),
        ]
        if act:
            T += [
                ("sorter_save_profile", "Sortier-Profil anlegen oder ändern. Mit 'profile' wird ein vorhandenes Profil geändert – "
                 "nur die angegebenen Felder in 'changes'; ohne 'profile' wird ein neues angelegt. "
                 "Felder: name; source und target als Pfad mit Poolname wie bei den anderen Werkzeugen "
                 "(z. B. 'Medien/Noch sortieren'); fallback (Rest-Ziel relativ zu target, '' = liegen lassen); "
                 "tidy (Liste von Ordnern relativ zu target); aliases [{alias, main}]; types {image, video, audio, doc, other: Ordnername}; "
                 "skip_folders, ignore (Listen); drop_digits (bool); folder_names (bool, Ordnername nutzen, wenn der Dateiname nichts "
                 "ergibt); descend (0–5, Ordner öffnen, wenn ihr Name nirgends passt); flatten (bool, beim Aufräumen Unterordner "
                 "auflösen, nur Typ-Ordner bleiben); image_sets (bool, reine Bildordner als Bilderserie behalten); recheck (bool, Rest/„Zu entscheiden“ "
                 "mitprüfen); remove_empty (bool, nach dem Verschieben leere Ordner entfernen); rules (Liste, von oben nach unten, erste passende gewinnt): "
                 "{type:'known', folders:[rel. zu target], typesub:bool, multi:'Ziel bei mehreren Namen, rel.', "
                 "new:'Ordner für neu erkannte Namen, rel.', new_min:Treffer ab denen ein neuer Name gilt} | "
                 "{type:'parts', folder:'vorhandene Serien, rel.', new:'neue Serien, rel.', sub:'Folge {n}', releases:bool (Szene-Releases "
                 "als Folge erkennen), sites:[Seiten/Studios, deren Titel eine Folge dieser Serie sind]} | "
                 "{type:'match', mode:'contains|glob|regex', pattern, kind:'any|file|folder|image|video|audio|doc|other', "
                 "dest:'Ziel rel., {name} {typ} {1}'}; jede Regel optional on:false.",
                 {"profile": {"type": "string", "description": "vorhandenes Profil (ID oder Name) – leer = neu"},
                  "changes": {"type": "object", "description": "zu setzende Felder (siehe Beschreibung)"}}, ["changes"]),
                ("sorter_set_lists", "Eigene Wortlisten speichern (ersetzt sie vollständig; vorher sorter_lists lesen und ergänzen). "
                 "Schlüssel: release_marks, release_words, sites ('Name|Kürzel'), generic, common, stop – je eine Liste.",
                 {"lists": {"type": "object"}}, ["lists"]),
                ("sorter_learn", "Bei „Sammlung sortieren“ eine Korrektur merken: Einträge mit diesem Kennwort im Namen sind "
                 "künftig ein Darsteller (cls=performer, als Zusatzname), eine Serie (series) oder ein Film (film) mit diesem Namen. "
                 "Danach die Vorschau neu erstellen.",
                 {"profile": {"type": "string"}, "cls": {"type": "string", "enum": ["performer", "series", "film"]},
                  "key": {"type": "string"}, "name": {"type": "string"}}, ["profile", "cls", "key", "name"]),
                ("sorter_import_profile", "Sortier-Profil aus Export-Daten übernehmen (als neues Profil oder ein vorhandenes ersetzen).",
                 {"data": {"type": ["object", "string"], "description": "Inhalt der Export-Datei"},
                  "pool": {"type": "string", "description": "Pool erzwingen (Name oder ID); sonst Pool aus den Daten"},
                  "replace": {"type": "string", "description": "vorhandenes Profil (ID oder Name), das ersetzt wird"}}, ["data"]),
                ("sorter_preview", "Vorschau für ein Profil erstellen – liest nur den Datei-Index, verschiebt nichts. "
                 "recheck_only=true: nur nicht Erkanntes (Rest-Ordner, „Zu entscheiden“ der Serien) nochmal prüfen. "
                 "Liefert Zusammenfassung je Regel, die häufigsten Zielordner und Vorschläge (ähnliche Ordnernamen, häufige Namensteile).",
                 {"profile": prof, "recheck_only": {"type": "boolean", "default": False}}, ["profile"]),
                ("sorter_adjust", "Einträge der Vorschau abwählen/wieder wählen oder auf einen anderen Zielordner (Pfad im Pool, ohne Poolnamen) umleiten. "
                 "Entweder 'changes' für einzelne Einträge oder 'all_rule' für alle Einträge einer Regel.",
                 {"plan": plan,
                  "changes": {"type": "array", "items": {"type": "object", "properties": {
                      "i": {"type": "integer"}, "skip": {"type": "boolean"}, "dst_dir": {"type": "string"}}, "required": ["i"]}},
                  "all_rule": {"type": "string"}, "skip": {"type": "boolean"}, "dst_dir": {"type": "string"}}, ["plan"]),
                ("sorter_apply", "Freigegebene Vorschau ausführen: verschiebt im Hintergrund (nichts wird überschrieben oder gelöscht, "
                 "Lauf lässt sich mit sorter_undo zurücknehmen). Nur nach ausdrücklicher Freigabe durch den Nutzer.",
                 {"plan": plan, "confirm": {"type": "boolean", "description": "muss true sein"}}, ["plan", "confirm"]),
                ("sorter_cancel", "Laufenden Sortier-Auftrag abbrechen (bereits Verschobenes bleibt, lässt sich rückgängig machen).", {}, []),
                ("sorter_undo", "Einen Sortier-Lauf rückgängig machen (ID aus sorter_status → runs).",
                 {"run": {"type": "string"}, "confirm": {"type": "boolean", "description": "muss true sein"}}, ["run", "confirm"]),
            ]
        return T

    def _sz_show(self, p):
        """Profil für die KI: Quelle/Ziel mit Poolnamen."""
        p = json.loads(json.dumps(p))
        pool = self.settings.pool(p.get("pool"))
        name = pool["name"] if pool else p.get("pool", "")
        p["pool_name"] = name
        p["source"] = f"{name}/{p['source']}" if p.get("source") else name
        p["target"] = f"{name}/{p['target']}" if p.get("target") else name
        return p

    def t_sorter_status(self, a):
        st = self.app.sorter.status()
        st["profiles"] = [{"id": p["id"], "name": p["name"], "source": self._sz_show(p)["source"],
                           "target": self._sz_show(p)["target"], "rules": len(p.get("rules") or [])} for p in st["profiles"]]
        st.pop("defaults", None)
        return st

    def t_sorter_learn(self, a):
        sz = self.app.sorter
        return sz.learn(sz.find_profile(a["profile"])["id"], a.get("cls"), a.get("key"), a.get("name"))

    def t_sorter_lists(self, a):
        from .sorter import read_lists  # noqa: PLC0415
        return read_lists()

    def t_sorter_set_lists(self, a):
        from .sorter import save_lists  # noqa: PLC0415
        return save_lists(a.get("lists") or {})

    def t_sorter_profile(self, a):
        return self._sz_show(self.app.sorter.find_profile(a.get("profile")))

    def t_sorter_items(self, a):
        lim = max(1, min(int(a.get("limit") or 200), 1000))
        r = self.app.sorter.items(a.get("plan"), max(0, int(a.get("offset") or 0)), lim, a.get("q") or "",
                                  a.get("rule") or "", a.get("only") or "")
        keep = ("i", "src", "dst_dir", "rename", "dir", "files", "bytes", "rule", "note", "skip")
        r["items"] = [{k: it.get(k) for k in keep} for it in r["items"]]
        r["next_offset"] = int(a.get("offset") or 0) + lim if int(a.get("offset") or 0) + lim < r["total"] else None
        return r

    def t_sorter_export_profile(self, a):
        return self.app.sorter.export_profile(self.app.sorter.find_profile(a.get("profile"))["id"])

    def t_sorter_save_profile(self, a):
        sz = self.app.sorter
        ch = a.get("changes") or {}
        if not isinstance(ch, dict):
            raise ValueError("'changes' muss ein Objekt sein")
        base = json.loads(json.dumps(sz.find_profile(a["profile"]))) if a.get("profile") else {"id": "", "rules": []}
        pool = self.settings.pool(base.get("pool")) if base.get("pool") else None
        given = {k: self._split(ch[k]) for k in ("source", "target") if ch.get(k) is not None}
        gp = {p["id"] for p, _ in given.values()}
        if len(gp) > 1 or (pool and gp and len(given) == 1 and gp != {pool["id"]}):
            raise ValueError("Quelle und Ziel müssen im selben Pool liegen")
        for k, (p, rel) in given.items():
            pool = p
            base[k] = rel
        if not pool:
            pools = self._pools()
            if not pools:
                raise ValueError("Kein Pool eingebunden")
            pool = pools[0]
        base["pool"] = pool["id"]
        for k, v in ch.items():
            if k in ("source", "target", "id", "pool", "pool_name"):
                continue
            base[k] = v
        return self._sz_show(sz.save_profile(base))

    def t_sorter_import_profile(self, a):
        sz = self.app.sorter
        rep = sz.find_profile(a["replace"])["id"] if a.get("replace") else None
        return self._sz_show(sz.import_profile(a.get("data"), a.get("pool") or None, None, rep))

    def t_sorter_preview(self, a):
        sz = self.app.sorter
        if sz.preview_running():
            raise ValueError("Eine Vorschau wird gerade erstellt – bitte kurz warten und sorter_status prüfen")
        meta = sz.preview(sz.find_profile(a.get("profile"))["id"], "recheck" if a.get("recheck_only") else "all")
        plan = sz.plan or {}
        dests = collections.Counter(it["dst_dir"] for it in plan.get("items", []))
        meta["top_destinations"] = [{"folder": d, "entries": n} for d, n in dests.most_common(60)]
        sg = meta.get("suggest") or {}
        meta["suggest"] = {"aliases": (sg.get("aliases") or [])[:80], "tokens": (sg.get("tokens") or [])[:40]}
        return meta

    def t_sorter_adjust(self, a):
        sz = self.app.sorter
        n = 0
        if a.get("all_rule"):
            sz.set_item(a["plan"], None, a.get("skip"), self._sz_rel(a.get("dst_dir")), a["all_rule"])
            n += 1
        for c in a.get("changes") or []:
            sz.set_item(a["plan"], int(c["i"]), c.get("skip"), self._sz_rel(c.get("dst_dir")))
            n += 1
        if not n:
            raise ValueError("Nichts zu ändern – 'changes' oder 'all_rule' angeben")
        return {"ok": True, "changed": n, "plan": sz.plan_meta()}

    def _sz_rel(self, d):
        """Zielordner der Vorschau: Poolname vorne darf mit angegeben werden."""
        if d is None:
            return None
        plan = self.app.sorter.plan or {}
        pool = self.settings.pool(plan.get("pool"))
        parts = [x for x in str(d).replace("\\", "/").split("/") if x.strip()]
        if ".." in parts:
            raise ValueError("Ungültiger Pfad")
        if pool and parts and parts[0].casefold() in (pool["name"].casefold(), pool["id"].casefold()):
            parts = parts[1:]
        return "/".join(parts)

    def t_sorter_apply(self, a):
        if a.get("confirm") is not True:
            raise ValueError("Bitte mit confirm=true bestätigen – erst nach Freigabe durch den Nutzer")
        return self.app.sorter.apply(a.get("plan"))

    def t_sorter_cancel(self, a):
        return self.app.sorter.cancel()

    def t_sorter_undo(self, a):
        if a.get("confirm") is not True:
            raise ValueError("Bitte mit confirm=true bestätigen")
        return self.app.sorter.undo(a.get("run"))

    def call(self, name, a):
        fn = getattr(self, "t_" + name, None)
        if not fn or name not in {t["name"] for t in self.tools()}:
            raise ValueError(f"Unbekanntes Werkzeug oder nicht freigeschaltet: {name}")
        return fn(a or {})

    def t_find_files(self, a):
        words = [w for w in str(a.get("query") or "").split() if w][:6]
        exts = self._exts(a.get("type"))
        after, before = _when(a.get("modified_after")), _when(a.get("modified_before"))
        if not (words or exts or after or before or a.get("folder")):
            raise ValueError("Mindestens Suchwörter, Typ, Datum oder Ordner angeben")
        limit = max(1, min(int(a.get("limit") or 30), 200))
        pools = [self._split(a["folder"])] if a.get("folder") else [(p, "") for p in self._pools()]
        res = []
        for pool, pre in pools:
            for path, size, mtime in self._index_query(pool, words, exts, pre, after, before, limit):
                res.append(self._item(pool, path, size, mtime))
        res.sort(key=lambda x: x["modified"] or "", reverse=True)
        return {"count": len(res[:limit]), "files": res[:limit]}

    def t_recent_files(self, a):
        days = float(a.get("days") or 2)
        b = dict(a, modified_after=int(time.time() - days * 86400))
        b.pop("days", None)
        return self.t_find_files(b)

    def t_search_content(self, a):
        q = str(a.get("query") or "").strip()
        if not q:
            raise ValueError("Suchbegriff fehlt")
        pool, pre = self._split(a["folder"]) if a.get("folder") else (None, "")
        r = self.app.fulltext.search(q, pool["id"] if pool else None, pre, int(a.get("limit") or 20))
        pools = {p["id"]: p for p in self._pools()}
        out = []
        for h in r["items"]:
            p = pools.get(h["pool"])
            if p:
                out.append(self._item(p, h["path"], h["size"], h["mtime"],
                                      {"excerpt": h["snippet"].replace("[[", "»").replace("]]", "«")}))
        st = self.app.fulltext.status()
        return {"count": len(out), "results": out,
                "note": f"{st.get('docs', 0)} Dokumente durchsuchbar in {st.get('folders', 0)} Ordnern mit Inhaltssuche"}

    def t_read_file(self, a):
        pool, rel = self._split(a.get("path"))
        full = self._full(pool, rel)
        if not os.path.isfile(full):
            raise ValueError("Datei nicht gefunden")
        st = os.stat(full)
        e = ext_of(rel)
        mx, off = max(100, min(int(a.get("max_chars") or 20000), 200000)), max(0, int(a.get("offset") or 0))
        if e in TYPES["bild"] or e in TYPES["video"]:
            try:
                thumb = self.app.fm.thumb(f"pool:{pool['id']}", rel, 640)
                with open(thumb, "rb") as fh:
                    data = base64.b64encode(fh.read()).decode()
                return {"_content": [{"type": "text", "text": json.dumps(self._item(pool, rel, st.st_size, st.st_mtime), ensure_ascii=False)},
                                     {"type": "image", "data": data, "mimeType": "image/jpeg"}]}
            except Exception as err:  # noqa: BLE001
                return {"file": self._item(pool, rel, st.st_size, st.st_mtime), "note": f"Keine Vorschau: {err}"}
        text = self.app.fulltext.text_of(pool["id"], rel, off + mx + 1)
        if text is None:
            if e not in DOC_EXT and st.st_size > 5_000_000:
                raise ValueError("Keine Textdatei – Inhalt kann nicht gelesen werden")
            text = extract(full) if e in DOC_EXT else open(full, "rb").read(off + mx + 1).decode("utf-8", "replace")
        chunk = text[off:off + mx]
        return {"file": self._item(pool, rel, st.st_size, st.st_mtime), "offset": off, "chars": len(chunk),
                "more": len(text) > off + mx, "text": chunk}

    def t_list_folder(self, a):
        if not a.get("path"):
            return {"pools": [{"name": p["name"], "free": _size(self.app.pools.status(p).get("space", {}).get("free"))} for p in self._pools()]}
        pool, rel = self._split(a["path"])
        full = self._full(pool, rel)
        if not os.path.isdir(full):
            raise ValueError("Ordner nicht gefunden")
        dirs, files = [], []
        limit = max(1, min(int(a.get("limit") or 200), 1000))
        with os.scandir(full) as it:
            for de in it:
                if de.name.startswith(".") or de.name in HIDDEN:
                    continue
                try:
                    if de.is_dir():
                        dirs.append(de.name)
                    else:
                        s = de.stat()
                        files.append(self._item(pool, f"{rel}/{de.name}".strip("/"), s.st_size, s.st_mtime))
                except OSError:
                    continue
        dirs.sort(key=str.casefold)
        files.sort(key=lambda x: x["name"].casefold())
        return {"path": self._show(pool, rel), "folders": dirs[:limit], "files": files[:limit],
                "truncated": len(dirs) > limit or len(files) > limit}

    def t_file_info(self, a):
        pool, rel = self._split(a.get("path"))
        info = self.app.fm.info(f"pool:{pool['id']}", rel)
        keep = {k: info[k] for k in ("kind", "dir", "files", "dirs", "disks", "partial") if k in info}
        out = self._item(pool, rel, info.get("size"), info.get("mtime"), keep)
        if info.get("dup"):
            d = info["dup"]
            out["duplication"] = f"{d['own'] or d['inh']}× ({'fest' if d['own'] else 'geerbt'})"
        if info.get("ft"):
            f = info["ft"]
            out["content_search"] = ("an" if f["effective"] else "aus") + (" (fest)" if f["own"] is not None else " (geerbt)")
        return out

    def t_nas_status(self, a):
        pools = []
        for p in self.app.pool_states():
            sp = p.get("space") or {}
            pools.append({"name": p["name"], "mounted": p.get("mounted"), "degraded": p.get("degraded"), "error": p.get("error"),
                          "total": _size(sp.get("total")), "free": _size(sp.get("free")),
                          "used_pct": round(100 * (1 - (sp.get("free") or 0) / sp["total"]), 1) if sp.get("total") else None,
                          "disks": [{"label": m.get("label"), "model": m.get("model"), "available": m.get("available"),
                                     "smart": m.get("smart_state"), "id": m.get("uuid"),
                                     "ntfs_treiber": self.app.disks.driver_used.get(m.get("uuid"))}
                                    for m in p.get("members", [])]})
            try:
                ws = self.app.write_state("pool:" + p["id"]) if p.get("id") else {}
                if ws.get("cache"):
                    pools[-1]["ssd_cache"] = {"belegt": _size(ws["bytes"]), "noch_platz": _size(ws["room"]), "fuellstand_pct": ws["pct"],
                                              "neue_dateien_auf": "Platten (Zwischenspeicher voll)" if ws["direct"] else "SSD-Zwischenspeicher",
                                              "verschiebt_gerade": ws["moving"]}
            except Exception:  # noqa: BLE001
                pass
        disks = []
        for d in self.app.disks.disks:
            s = d.get("smart") or {}
            disks.append({"name": d.get("name"), "model": d.get("model"), "size": _size(d.get("size")),
                          "smart": s.get("state"), "temperature": s.get("temperature"), "standby": s.get("standby"),
                          "power_on_hours": s.get("power_on_hours"), "warnings": s.get("warnings") or []})
        rep = self.app.rep.status()
        return {"version": getattr(self.app, "version", ""), "pools": pools, "disks": disks,
                "job": rep.get("job"), "aufraeumen": rep.get("trim") or None, "queue": rep.get("queue"),
                "content_search": {k: v for k, v in self.app.fulltext.status().items() if k in ("docs", "pending", "folders", "db_bytes")}}

    def t_app_logs(self, a):
        from .playerlog import diag_read
        return diag_read(a.get("source"), a.get("lines") or 200, a.get("search"))

    def t_activity_log(self, a):
        n = max(1, min(int(a.get("limit") or 40), 200))
        return {"events": [{"time": _ts(x["t"]), "kind": x["kind"], "text": x["text"]} for x in list(self.app.rep.activity)[:n]]}

    def t_create_share_link(self, a):
        pool, rel = self._split(a.get("path"))
        full = self._full(pool, rel)
        if os.path.isfile(full):
            rel = rel.rsplit("/", 1)[0] if "/" in rel else ""
        days = max(1, min(int(a.get("days") or 7), 365))
        lk = self.app.links.create({"name": a.get("name") or (rel.rsplit("/", 1)[-1] or pool["name"]) + " (KI)",
                                    "mode": "public", "perm": "r", "pool": pool["id"], "path": rel,
                                    "expires": int(time.time() + days * 86400), "requests": False, "listed": True,
                                    "note": "angelegt über die KI-Schnittstelle"})
        return {"url": lk.get("url"), "folder": self._show(pool, rel), "expires": _ts(lk.get("expires"))}

    def t_start_task(self, a):
        t = str(a.get("task") or "").lower()
        app = self.app
        fns = {"abgleich": lambda: app.rep.start_job("abgleich"),
               "vollabgleich": lambda: app.rep.start_job("abgleich", full=True), "ausbalancieren": lambda: app.rep.start_job("balance"),
               "integritaet": lambda: app.scrub.start("KI"), "selbsttest": lambda: app.selftest.start("KI"),
               "duplikatsuche": lambda: app.dupes.start("KI"), "inhaltssuche": app.fulltext.start_now}
        if t not in fns:
            raise ValueError("Unbekannter Auftrag – möglich: " + ", ".join(fns))
        fns[t]()
        return {"started": t}

    def t_set_ntfs_driver(self, a):
        drv = str(a.get("driver") or "").strip().lower()
        disk = str(a.get("disk") or "").strip()
        h = self.app.health
        if disk:
            cur = dict(h.cfg().get("ntfs_driver_disks") or {})
            if drv == "standard":
                cur.pop(disk, None)
            elif drv in ("ntfs3", "ntfs-3g"):
                cur[disk] = drv
            else:
                raise ValueError("driver: ntfs3, ntfs-3g oder standard")
            h.set_cfg({"ntfs_driver_disks": cur})
        else:
            if drv not in ("ntfs3", "ntfs-3g"):
                raise ValueError("driver: ntfs3 oder ntfs-3g")
            h.set_cfg({"ntfs_driver": drv})
        c = h.cfg()
        return {"standard": c["ntfs_driver"], "ausnahmen": c["ntfs_driver_disks"],
                "aktuell": dict(self.app.disks.driver_used), "hinweis": "Wirkt beim nächsten Einhängen (Neustart von RAIDPool)."}

    def t_set_duplication(self, a):
        pool, rel = self._split(a.get("path"))
        c = int(a.get("copies") or 0)
        lowered = self.app.pools.set_target(pool["id"], rel, None if c == 0 else c)
        if lowered:
            # überzählige Kopien sofort entfernen (wie in der Weboberfläche)
            self.app.rep.trim_folder(pool["id"], rel)
        return {"path": self._show(pool, rel), "duplication": "geerbt" if c == 0 else f"{c}×",
                "aufraeumen": bool(lowered)}

    def t_set_content_search(self, a):
        pool, rel = self._split(a.get("path"))
        v = a.get("value")
        return dict(self.app.fulltext.set_folder(pool["id"], rel, None if v is None else bool(v)), path=self._show(pool, rel))

    # ---------------------------------------------------------------- JSON-RPC
    def rpc(self, msg, ip):
        mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
        if method == "initialize":
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "protocolVersion": params.get("protocolVersion") or PROTO,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "RAIDPool", "version": str(getattr(self.app, "version", ""))},
                "instructions": "Dateien auf dem Heim-NAS (RAIDPool). Pfade als 'Poolname/Ordner/Datei'. Suchen ohne Plattenzugriff; "
                                "find_files für Namen/Typ/Datum, search_content für Text in Dokumenten. "
                                "Ordner aufräumen: sorter_* (Profil → sorter_preview → prüfen/anpassen → sorter_apply nur nach Freigabe "
                                "durch den Nutzer; sorter_undo nimmt einen Lauf zurück)."}}
        if method in ("notifications/initialized", "notifications/cancelled") or (method or "").startswith("notifications/"):
            return None
        if method == "ping":
            return {"jsonrpc": "2.0", "id": mid, "result": {}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": mid, "result": {"tools": self.tools()}}
        if method == "tools/call":
            name, args = params.get("name"), params.get("arguments") or {}
            t0 = time.time()
            entry = {"t": int(t0), "tool": name, "args": json.dumps(args, ensure_ascii=False)[:200], "ip": ip}
            try:
                res = self.call(name, args)
                content = res.pop("_content", None) if isinstance(res, dict) else None
                entry["ok"] = True
                out = {"content": content or [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=1)}]}
            except Exception as err:  # noqa: BLE001
                entry["ok"], entry["error"] = False, str(err)
                out = {"content": [{"type": "text", "text": f"Fehler: {err}"}], "isError": True}
            entry["ms"] = int((time.time() - t0) * 1000)
            self.calls.appendleft(entry)
            log.info("KI-Schnittstelle: %s %s (%s ms)%s", name, entry["args"][:80], entry["ms"], "" if entry["ok"] else " – " + entry.get("error", ""))
            return {"jsonrpc": "2.0", "id": mid, "result": out}
        if mid is None:
            return None
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Unbekannte Methode: {method}"}}

    # ---------------------------------------------------------------- Windows-Verbundsuche (OpenSearch)
    def osdx(self, base):
        tok = self.cfg()["token"]
        return f"""<?xml version="1.0" encoding="UTF-8"?>
<OpenSearchDescription xmlns="http://a9.com/-/spec/opensearch/1.1/" xmlns:ms-ose="http://schemas.microsoft.com/opensearchext/2009/">
  <ShortName>RAIDPool-Suche</ShortName>
  <Description>Dateinamen und Dokumentinhalte auf dem NAS – aus dem Index, ohne Plattenzugriff</Description>
  <Url type="application/rss+xml" template="{xesc(base)}/opensearch/{tok}/rss?q={{searchTerms}}&amp;n={{count?}}"/>
  <Url type="text/html" template="{xesc(base)}/opensearch/{tok}/rss?q={{searchTerms}}"/>
  <ms-ose:ResultsProcessing format="application/rss+xml"><ms-ose:LinkIsFilePath>-1</ms-ose:LinkIsFilePath></ms-ose:ResultsProcessing>
</OpenSearchDescription>"""

    def rss(self, q, n=50):
        n = max(1, min(int(n or 50), 200))
        items, seen = [], set()
        words = [w for w in q.split() if w][:6]
        for pool in self._pools():
            for path, size, mtime in self._index_query(pool, words, None, "", None, None, n, "mtime") if words else []:
                seen.add((pool["id"], path))
                items.append((pool, path, size, mtime, ""))
        try:
            for h in self.app.fulltext.search(q, None, "", n)["items"]:
                pool = next((p for p in self._pools() if p["id"] == h["pool"]), None)
                if pool and (pool["id"], h["path"]) not in seen:
                    items.append((pool, h["path"], h["size"], h["mtime"], h["snippet"].replace("[[", "").replace("]]", "")))
        except Exception:  # noqa: BLE001
            pass
        out = []
        for pool, path, size, mtime, snip in items[:n]:
            unc = self._unc(pool, path)
            if not unc:
                continue
            out.append(f"""<item><title>{xesc(path.rsplit('/', 1)[-1])}</title><link>{xesc(unc)}</link>
<description>{xesc(snip or self._show(pool, path))}</description>
<pubDate>{time.strftime('%a, %d %b %Y %H:%M:%S +0000', time.gmtime(mtime or 0))}</pubDate></item>""")
        return f"""<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>RAIDPool: {xesc(q)}</title>
{''.join(out)}</channel></rss>"""


def make_handler(m):
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            log.debug("mcp: " + fmt, *args)

        def _send(self, code, body=b"", ctype="application/json", headers=None):
            if isinstance(body, str):
                body = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _ip(self):
            return (self.headers.get("CF-Connecting-IP") or self.headers.get("X-Forwarded-For") or self.client_address[0]).split(",")[0].strip()

        def _token(self, parts):
            auth = self.headers.get("Authorization") or ""
            if auth.lower().startswith("bearer "):
                return auth[7:].strip()
            return parts[1] if len(parts) > 1 else ""

        def _route(self):
            u = urllib.parse.urlsplit(self.path)
            parts = [x for x in u.path.split("/") if x]
            return u, parts

        def do_GET(self):  # noqa: N802
            u, parts = self._route()
            if parts[:1] == ["opensearch"] and len(parts) >= 2:
                tok = parts[1].removesuffix(".osdx")
                if not m.check_token(tok, self._ip()):
                    return self._send(403, "Kein Zugriff", "text/plain")
                if parts[1].endswith(".osdx"):
                    base = m.cfg()["public_url"] or f"http://{self.headers.get('Host')}"
                    return self._send(200, m.osdx(base), "application/opensearchdescription+xml",
                                      {"Content-Disposition": 'attachment; filename="RAIDPool-Suche.osdx"'})
                q = urllib.parse.parse_qs(u.query)
                try:
                    body = m.rss((q.get("q") or [""])[0], (q.get("n") or ["50"])[0] if (q.get("n") or [""])[0].isdigit() else 50)
                except Exception as err:  # noqa: BLE001
                    return self._send(500, str(err), "text/plain")
                return self._send(200, body, "application/rss+xml; charset=utf-8")
            if parts[:1] == ["mcp"]:
                # Streamable HTTP: kein Server-Ereignisstrom angeboten
                return self._send(405, "", "text/plain", {"Allow": "POST"})
            return self._send(200, "RAIDPool KI-Schnittstelle", "text/plain")

        def do_DELETE(self):  # noqa: N802
            return self._send(405, "", "text/plain", {"Allow": "POST"})

        def do_POST(self):  # noqa: N802
            u, parts = self._route()
            if parts[:1] != ["mcp"]:
                return self._send(404, "", "text/plain")
            if not m.check_token(self._token(parts), self._ip()):
                return self._send(401, json.dumps({"error": "Kein Zugriff"}), headers={"WWW-Authenticate": "Bearer"})
            n = int(self.headers.get("Content-Length") or 0)
            if n > 2_000_000:
                return self._send(413, "")
            try:
                msg = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return self._send(400, json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}))
            if isinstance(msg, list):
                res = [r for r in (m.rpc(x, self._ip()) for x in msg) if r]
                return self._send(200 if res else 202, json.dumps(res, ensure_ascii=False) if res else b"")
            res = m.rpc(msg, self._ip())
            if res is None:
                return self._send(202, b"")
            hdr = {"Mcp-Session-Id": "raidpool"} if msg.get("method") == "initialize" else None
            return self._send(200, json.dumps(res, ensure_ascii=False), headers=hdr)
    return H


QR_PAGE = """<!doctype html><html lang=de><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>RAIDPool koppeln</title><style>body{font-family:system-ui,sans-serif;background:#16181c;color:#eee;display:grid;place-items:center;min-height:100vh;margin:0}
.c{background:#22252b;border-radius:18px;padding:26px;max-width:340px;width:88%}h2{margin:0 0 6px}p{color:#aaa;font-size:14px}
input,button{width:100%;box-sizing:border-box;font-size:16px;padding:12px;border-radius:10px;border:1px solid #444;background:#111;color:#eee;margin-top:8px}
button{background:#3d9df3;border:0;color:#fff;font-weight:600}.e{color:#f77;font-size:14px;min-height:18px;margin-top:8px}</style>
<div class=c><h2>RAIDPool</h2><p>Dieses Gerät mit RAIDPool koppeln. Danach öffnet sich RAIDPool hier direkt – im Heimnetz und, falls eingerichtet, unterwegs.</p>
<input id=n placeholder="Name des Geräts"><button id=b>Koppeln</button><div class=e id=e></div></div>
<script>
const ua=navigator.userAgent;n.value=/iPhone/.test(ua)?"iPhone":/iPad/.test(ua)?"iPad":/Android/.test(ua)?(/Mobile/.test(ua)?"Android-Handy":"Android-Tablet"):"Browser";
b.onclick=async()=>{b.disabled=true;e.textContent="";
 try{const r=await fetch("/app/pair",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({code:"__CODE__",name:n.value})});
  const j=await r.json();if(!r.ok)throw new Error(j.error||r.status);location.href="/app/login?t="+encodeURIComponent(j.token)+"&next=/";}
 catch(x){e.textContent=x.message;b.disabled=false}};
</script></html>"""


def make_remote_handler(m, base_factory):
    """Ein Port für alles, was von außen (Cloudflare-Tunnel) oder von der Windows-App kommt:
    /mcp und /opensearch (Schlüssel in der Adresse), /app/pair (Koppeln mit Code) und die komplette
    RAIDPool-Oberfläche samt Schnittstelle – nur für gekoppelte Geräte (Cookie oder Kopfzeile)."""
    Base = base_factory(m.app)
    MH = make_handler(m)

    class RH(Base):
        _send = MH._send
        _ip = MH._ip
        _token = MH._token
        _route = MH._route

        def _dev_token(self):
            t = self.headers.get("X-RAIDPool-Device") or ""
            if t:
                return t
            for part in (self.headers.get("Cookie") or "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == "rp_dev":
                    return v
            return ""

        def _allowed(self):
            from .fileman import REQ  # noqa: PLC0415
            REQ.user = None
            self.limited = False
            REQ.limited = False
            d = m.device_of(self._dev_token(), self._ip())
            if d:
                # Gerät hat die Rechte des HA-Benutzers, der es gekoppelt hat (Nicht-Admins: nur ihre Freigaben)
                REQ.user = d.get("user")
                self.limited = bool(d.get("user")) and m.app.fm.is_admin(d.get("user")) is False
                REQ.limited = self.limited
                return True
            if self.path.split("?")[0].startswith("/api/"):
                self._send(401, json.dumps({"error": "Gerät nicht gekoppelt"}))
            else:
                self._send(401, "<!doctype html><meta charset=utf-8><title>RAIDPool</title><body style='font-family:sans-serif;padding:40px'>"
                                "<h2>RAIDPool</h2><p>Dieses Gerät ist nicht gekoppelt. Bitte die RAIDPool-App für Windows verwenden "
                                "oder in RAIDPool unter Freigaben → KI-Schnittstelle ein Gerät koppeln.</p>", "text/html; charset=utf-8")
            return False

        def do_GET(self):  # noqa: N802
            p = self.path.split("?")[0]
            if p.startswith("/mcp") or p.startswith("/opensearch"):
                if not m.cfg()["enabled"]:
                    return self._send(404, json.dumps({"error": "KI-Schnittstelle ist ausgeschaltet"}))
                return MH.do_GET(self)
            if p == "/app/login":
                q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                tok = (q.get("t") or [""])[0]
                if not m.device_ok(tok, self._ip()):
                    return self._send(401, "Kein Zugriff", "text/plain")
                secure = "; Secure" if (self.headers.get("X-Forwarded-Proto") == "https" or self.headers.get("CF-Visitor", "").find("https") >= 0) else ""
                self.send_response(302)
                self.send_header("Set-Cookie", f"rp_dev={tok}; Path=/; Max-Age=315360000; HttpOnly; SameSite=Lax{secure}")
                self.send_header("Location", (q.get("next") or ["/"])[0] if (q.get("next") or ["/"])[0].startswith("/") else "/")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None
            if p == "/app/qr":
                # Ziel des QR-Codes: kleine Seite, die dieses Gerät (Handy, Tablet, PC-Browser) koppelt
                q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                code = "".join(ch for ch in (q.get("c") or [""])[0] if ch.isdigit())[:6]
                return self._send(200, QR_PAGE.replace("__CODE__", code), "text/html; charset=utf-8")
            if p == "/app/ping":
                return self._send(200, json.dumps({"ok": True, "app": "RAIDPool", "version": getattr(m.app, "version", ""),
                                                   "server": m.app.smb.server_name(), "paired": m.device_ok(self._dev_token(), self._ip()),
                                                   "public": m.cfg()["public_url"] or "", **{k: v for k, v in ha_info().items() if k in ("ha_url", "ingress", "slug")}}))
            return Base.do_GET(self)

        def do_POST(self):  # noqa: N802
            p = self.path.split("?")[0]
            if p.startswith("/mcp"):
                if not m.cfg()["enabled"]:
                    return self._send(404, json.dumps({"error": "KI-Schnittstelle ist ausgeschaltet"}))
                return MH.do_POST(self)
            if p == "/app/pair":
                n = int(self.headers.get("Content-Length") or 0)
                try:
                    body = json.loads(self.rfile.read(min(n, 10000)) or b"{}")
                    return self._send(200, json.dumps(m.do_pair(body.get("code"), body.get("name"), self._ip())))
                except (ValueError, TypeError) as err:
                    return self._send(400, json.dumps({"error": str(err)}))
            return Base.do_POST(self)

        def do_DELETE(self):  # noqa: N802
            return MH.do_DELETE(self)

    return RH
