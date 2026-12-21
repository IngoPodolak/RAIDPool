"""Einstellungen und Verbindung zum RAIDPool-Server (gekoppeltes Gerät, Heimnetz oder unterwegs)."""
import http.client
import json
import os
import socket
import threading
import time
import urllib.parse

CONF_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "raidpool")
CACHE_DIR = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "raidpool")
SETTINGS = os.path.join(CONF_DIR, "settings.json")
DISCOVER_PORT = 5012


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)   # enthält den Gerätezugang
    except OSError:
        pass


class Settings:
    def __init__(self):
        self.data = load_json(SETTINGS, {})

    def get(self, k, d=None):
        return self.data.get(k, d)

    def set(self, **kw):
        self.data.update(kw)
        save_json(SETTINGS, self.data)

    @property
    def paired(self):
        return bool(self.data.get("token") and (self.data.get("local") or self.data.get("public")))


def norm(url):
    url = (url or "").strip().rstrip("/")
    if url and "://" not in url:
        url = "http://" + url
    if url and urllib.parse.urlsplit(url).port is None and url.startswith("http://"):
        url += ":5010"
    return url


def _conn(base, timeout=15):
    u = urllib.parse.urlsplit(base)
    cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
    return cls(u.hostname, u.port, timeout=timeout)


def ping(base, token="", timeout=2.0):
    try:
        c = _conn(base, timeout)
        c.request("GET", "/app/ping", headers={"X-RAIDPool-Device": token} if token else {})
        r = c.getresponse()
        j = json.loads(r.read() or b"{}")
        c.close()
        return j if j.get("app") == "RAIDPool" else None
    except (OSError, ValueError, http.client.HTTPException):
        return None


def discover(ms=1500):
    """RAIDPool im Heimnetz finden (UDP-Rundruf wie die Windows-App, dazu homeassistant.local)."""
    found = {}
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.settimeout(ms / 1000)
        s.sendto(b"RAIDPOOL-DISCOVER", ("255.255.255.255", DISCOVER_PORT))
        end = time.time() + ms / 1000
        while time.time() < end:
            try:
                data, _ = s.recvfrom(2048)
                j = json.loads(data)
                if j.get("url"):
                    found[j["url"]] = j
            except socket.timeout:
                break
            except ValueError:
                continue
        s.close()
    except OSError:
        pass
    for name in ("homeassistant.local", "homeassistant"):
        base = f"http://{name}:5010"
        j = ping(base, timeout=1.0)
        if j and not any(x.get("name") == j.get("server") for x in found.values()):
            found[base] = {"url": base, "name": j.get("server"), "version": j.get("version"), "public": j.get("public")}
    return list(found.values())


def pair(base, code, name):
    base = norm(base)
    if not ping(base, timeout=4):
        raise ValueError(f"Unter {base} antwortet kein RAIDPool. In RAIDPool unter Freigaben → „Windows-App und Handy“ "
                         "auf „Gerät koppeln“ tippen – damit wird der Zugang eingeschaltet.")
    c = _conn(base)
    c.request("POST", "/app/pair", json.dumps({"code": code, "name": name}), {"Content-Type": "application/json"})
    r = c.getresponse()
    j = json.loads(r.read() or b"{}")
    if r.status != 200:
        raise ValueError(j.get("error") or f"Fehler {r.status}")
    return j


class Server:
    """Welche Adresse gerade erreichbar ist (Heimnetz zuerst, sonst unterwegs) – wird regelmäßig geprüft."""

    def __init__(self, settings):
        self.s = settings
        self.base = ""
        self.online = False
        self.on_change = []
        self._lock = threading.Lock()
        self._last = 0

    def resolve(self, force=False):
        with self._lock:
            if not force and time.time() - self._last < 20:
                return self.base if self.online else ""
            self._last = time.time()
            was = self.online
            tok = self.s.get("token", "")
            base = ""
            for b in (self.s.get("local"), self.s.get("public")):
                if b and ping(b, tok, 1.5 if b == self.s.get("local") else 6):
                    base = b
                    break
            self.base, self.online = base, bool(base)
        if was != self.online:
            for f in list(self.on_change):
                try:
                    f(self.online)
                except Exception:  # noqa: BLE001
                    pass
        return base

    def failed(self):
        """Eine Anfrage scheiterte: beim nächsten Mal neu prüfen."""
        self._last = 0

    def request(self, method, path, body=None, headers=None, timeout=60):
        """Rohe Anfrage an den Server – gibt (Antwort, Verbindung) zurück; Aufrufer liest und schließt."""
        base = self.resolve()
        if not base:
            raise ConnectionError("Keine Verbindung zum Server")
        h = dict(headers or {})
        h["X-RAIDPool-Device"] = self.s.get("token", "")
        try:
            c = _conn(base, timeout)
            c.request(method, path, body=body, headers=h)
            return c.getresponse(), c
        except (OSError, http.client.HTTPException) as err:
            self.failed()
            raise ConnectionError(str(err)) from err

    def json(self, method, path, body=None, timeout=60):
        data = json.dumps(body).encode() if body is not None else None
        r, c = self.request(method, path, data, {"Content-Type": "application/json"} if data else {}, timeout)
        try:
            txt = r.read()
            j = json.loads(txt or b"{}")
        except ValueError:
            j = {}
        finally:
            c.close()
        if r.status >= 400:
            raise ValueError(j.get("error") or f"Fehler {r.status}")
        return j

    def download(self, root, path, dest, progress=None):
        """Datei vom Server holen (in eine .part-Datei, dann umbenennen); setzt die Änderungszeit."""
        q = urllib.parse.urlencode({"root": root, "path": path, "dl": 1})
        r, c = self.request("GET", "/api/fm/raw?" + q, timeout=120)
        try:
            if r.status >= 400:
                raise ValueError(f"Herunterladen fehlgeschlagen ({r.status})")
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            tmp = dest + ".rp-part"
            with open(tmp, "wb") as fh:
                while True:
                    b = r.read(1 << 18)
                    if not b:
                        break
                    fh.write(b)
                    if progress:
                        progress(len(b))
            os.replace(tmp, dest)
        finally:
            c.close()

    def upload(self, local, root, path, name=None, overwrite=True, progress=None):
        """Datei in Stücken hochladen (wie die Oberfläche, mit Fortsetzen)."""
        total = os.path.getsize(local)
        name = name or os.path.basename(local)
        off = 0
        with open(local, "rb") as fh:
            while True:
                fh.seek(off)
                chunk = fh.read(8 << 20)
                q = urllib.parse.urlencode(dict({"root": root, "path": path, "name": name, "offset": off, "total": total,
                                                 "conflict": "overwrite" if overwrite else "rename"},
                                                **({"fresh": 1} if off == 0 else {})))   # Reste früherer Läufe verwerfen
                r, c = self.request("PUT", "/api/fm/upload?" + q, chunk, {"Content-Type": "application/octet-stream"}, 300)
                try:
                    j = json.loads(r.read() or b"{}")
                finally:
                    c.close()
                if r.status >= 400:
                    raise ValueError(j.get("error") or f"Hochladen fehlgeschlagen ({r.status})")
                if j.get("done"):
                    return j
                new = int(j.get("offset", off + len(chunk)))
                if progress:
                    progress(max(0, new - off))
                off = new
                if total == 0:
                    return j
