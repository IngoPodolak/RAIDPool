"""Kleiner Webserver nur für dieses Programm (127.0.0.1): liefert die Oberfläche aus dem Paket, beantwortet Orte auf
diesem PC selbst, reicht alles andere an den RAIDPool-Server weiter und springt ohne Verbindung auf die
offline verfügbaren Kopien um."""
import http.client
import json
import mimetypes
import os
import secrets
import socket
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import VERSION, localfs
from .conn import CONF_DIR, discover, load_json, norm, pair, save_json

ROOTS_CACHE = os.path.join(CONF_DIR, "server-roots.json")
HERE = os.path.dirname(os.path.abspath(__file__))
OFFLINE_GET = {"list", "tree", "info", "raw", "thumb", "read", "media", "search"}
OFFLINE_POST = {"mkdir", "newfile", "rename", "delete", "write"}


def web_dir():
    for d in (os.environ.get("RAIDPOOL_WEB"), "/usr/share/raidpool/web", os.path.join(HERE, "..", "web"),
              os.path.join(HERE, "..", "..", "raidpool", "rootfs", "opt", "nas", "web")):
        if d and os.path.isfile(os.path.join(d, "index.html")):
            return os.path.realpath(d)
    raise SystemExit("Oberfläche (web) nicht gefunden")


class App:
    """Alles, was der Webserver braucht – die Fenster (gui.py) hängen sich mit ihren Rückrufen an."""

    def __init__(self, settings, server, offline):
        self.s, self.server, self.off = settings, server, offline
        self.key = secrets.token_urlsafe(18)
        self.web = web_dir()
        self.on_autostart = None  # f(bool) – Fenster/Symbol anpassen
        self.host = None          # f(dict) – Nachrichten der Oberfläche (Öffnen, Fenster, Offline …)
        self.port = 0

    def start(self, port=0):
        app = self

        class H(Handler):
            A = app
        srv = ThreadingHTTPServer(("127.0.0.1", port), H)
        srv.daemon_threads = True
        self.port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True, name="httpd").start()
        return self

    def url(self, path="/"):
        sep = "&" if "?" in path else "?"
        return f"http://127.0.0.1:{self.port}{path}{sep}k={self.key}"


class Handler(BaseHTTPRequestHandler):
    A: App = None
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    # ------------------------------------------------------------ Grundlagen
    def _ok(self):
        """Nur dieses Programm darf rein (Schlüssel in der ersten Adresse, danach Cookie)."""
        u = urllib.parse.urlsplit(self.path)
        q = urllib.parse.parse_qs(u.query)
        if (q.get("k") or [""])[0] == self.A.key:
            return "set"
        if (q.get("vk") or [""])[0] and secrets.compare_digest((q.get("vk") or [""])[0], self.A.key):
            return True   # VLC (ohne Cookie) holt Videos über diese Adresse
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "rpk" and secrets.compare_digest(v, self.A.key):
                return True
        self._send(403, b"Kein Zugriff", "text/plain")
        return False

    def _send(self, code, body, ctype="application/json; charset=utf-8", headers=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False, default=str).encode())

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def _file(self, full, dl=False):
        """Datei mit Range-Unterstützung (Videos spulen)."""
        size = os.path.getsize(full)
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        code = 200
        if rng and rng.startswith("bytes="):
            a, _, b = rng[6:].split(",")[0].partition("-")
            try:
                if a:
                    start, end = int(a), int(b) if b else size - 1
                else:
                    start, end = max(0, size - int(b)), size - 1
                end = min(end, size - 1)
                code = 206
            except ValueError:
                pass
        self.send_response(code)
        self.send_header("Content-Type", mimetypes.guess_type(full)[0] or "application/octet-stream")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(max(0, end - start + 1)))
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        if dl:
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(os.path.basename(full)))
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(full, "rb") as fh:
            fh.seek(start)
            left = end - start + 1
            try:
                while left > 0:
                    b = fh.read(min(left, 1 << 20))
                    if not b:
                        break
                    self.wfile.write(b)
                    left -= len(b)
            except (BrokenPipeError, ConnectionResetError):
                pass

    # ------------------------------------------------------------ Anfragen
    def do_GET(self):  # noqa: N802
        self._route("GET")

    def do_HEAD(self):  # noqa: N802
        self._route("HEAD")

    def do_POST(self):  # noqa: N802
        self._route("POST")

    def do_PUT(self):  # noqa: N802
        self._route("PUT")

    def do_DELETE(self):  # noqa: N802
        self._route("DELETE")

    def _route(self, method):
        ok = self._ok()
        if not ok:
            return
        u = urllib.parse.urlsplit(self.path)
        p = u.path
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        if ok == "set":   # erste Adresse aus dem Fenster: Cookie setzen und ohne Schlüssel weiter
            q.pop("k", None)
            loc = p + ("?" + urllib.parse.urlencode(q) if q else "")
            self.send_response(302)
            self.send_header("Set-Cookie", f"rpk={self.A.key}; Path=/; HttpOnly; SameSite=Strict")
            self.send_header("Location", loc)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        try:
            if p == "/":
                target = "/web/index.html?solo=files" if self.A.s.paired or self.A.s.get("skip_setup") else "/setup"
                self.send_response(302)
                self.send_header("Location", target)
                self.send_header("Content-Length", "0")
                return self.end_headers()
            if p == "/host" and method == "POST":
                msg = json.loads(self._body() or b"{}")
                if self.A.host:
                    self.A.host(msg)
                return self._json(200, {"ok": True})
            if p.startswith("/setup"):
                return self._setup(method, p, q)
            if p.startswith("/web/api/"):
                return self._api(method, p[len("/web/api/"):], q)
            if p.startswith("/web/") and method in ("GET", "HEAD"):
                full = os.path.realpath(os.path.join(self.A.web, p[5:]))
                if not full.startswith(self.A.web + os.sep) or not os.path.isfile(full):
                    return self._send(404, b"Nicht gefunden", "text/plain")
                ct = mimetypes.guess_type(full)[0] or "application/octet-stream"
                if ct.startswith("text/") or ct in ("application/javascript",):
                    ct += "; charset=utf-8"
                with open(full, "rb") as fh:
                    return self._send(200, fh.read(), ct)
            return self._send(404, b"Nicht gefunden", "text/plain")
        except (ValueError, PermissionError, FileNotFoundError, IsADirectoryError, NotADirectoryError) as err:
            return self._json(400, {"error": str(err)})
        except ConnectionError as err:
            return self._json(503, {"error": "Keine Verbindung zum Server – " + str(err)})
        except (BrokenPipeError, ConnectionResetError):
            return None
        except Exception as err:  # noqa: BLE001
            return self._json(500, {"error": str(err)})

    # ------------------------------------------------------------ Einrichtung (Koppeln)
    def _setup(self, method, p, q):
        if p == "/setup":
            with open(os.path.join(HERE, "setup.html"), "rb") as fh:
                return self._send(200, fh.read(), "text/html; charset=utf-8")
        if p == "/setup/state":
            from . import desktop  # noqa: PLC0415
            return self._json(200, {"paired": self.A.s.paired, "local": self.A.s.get("local") or "",
                                    "public": self.A.s.get("public") or "", "server": self.A.s.get("server") or "",
                                    "version": VERSION, "online": bool(self.A.server.resolve(force=True)),
                                    "default_fm": desktop.is_default(), "autostart": desktop.autostart_enabled(),
                                    "name": socket.gethostname()})
        if p == "/setup/discover":
            return self._json(200, {"found": discover()})
        if p == "/setup/pair" and method == "POST":
            b = json.loads(self._body() or b"{}")
            base = norm(b.get("url"))
            j = pair(base, (b.get("code") or "").strip(), b.get("name") or socket.gethostname())
            from .conn import ping  # noqa: PLC0415
            info = ping(base, j["token"], 3) or {}
            self.A.s.set(token=j["token"], local=base, public=norm(info.get("public") or "") or "",
                         server=j.get("server") or info.get("server") or "")
            self.A.server.resolve(force=True)
            return self._json(200, {"ok": True, "server": self.A.s.get("server")})
        if p == "/setup/default" and method == "POST":
            from . import desktop  # noqa: PLC0415
            b = json.loads(self._body() or b"{}")
            desktop.set_default(bool(b.get("on")))
            return self._json(200, {"ok": True, "default_fm": desktop.is_default()})
        if p == "/setup/autostart" and method == "POST":
            from . import desktop  # noqa: PLC0415
            on = bool(json.loads(self._body() or b"{}").get("on"))
            desktop.set_autostart(on)
            self.A.s.set(autostart=on)
            if self.A.on_autostart:
                self.A.on_autostart(on)
            return self._json(200, {"ok": True, "autostart": on})
        if p == "/setup/skip" and method == "POST":
            self.A.s.set(skip_setup=True)
            return self._json(200, {"ok": True})
        if p == "/setup/unpair" and method == "POST":
            self.A.s.set(token="", local="", public="")
            return self._json(200, {"ok": True})
        return self._send(404, b"", "text/plain")

    # ------------------------------------------------------------ Schnittstelle
    def _api(self, method, ep, q):
        A = self.A
        body = self._body() if method in ("POST", "PUT") and ep != "fm/upload" else b""
        b = {}
        if body and method == "POST":
            try:
                b = json.loads(body)
            except ValueError:
                b = {}
        root = q.get("root") or b.get("root") or ""
        sub = ep[3:] if ep.startswith("fm/") else None
        # --- Orte auf diesem PC
        if sub == "roots" and method == "GET":
            return self._json(200, self._roots())
        if sub is not None and sub.startswith("localtrash"):
            if sub == "localtrash":
                return self._json(200, localfs.trash_list())
            if sub == "localtrash/restore":
                return self._json(200, {"ok": True, "restored": localfs.trash_restore(b.get("ids") or [])})
            if sub == "localtrash/purge":
                if b.get("all"):
                    localfs.trash_purge(everything=True)
                    return self._json(200, {"ok": True})
                return self._json(200, {"ok": True, "deleted": localfs.trash_purge(b.get("ids") or [])})
        if sub == "shellicon":
            return self._send(404, b"", "text/plain")
        if sub == "transfer" and method == "POST":
            if localfs.is_local((b.get("dest") or {}).get("root")) or any(localfs.is_local(i.get("root")) for i in b.get("items") or []):
                return self._json(200, localfs.transfer(A.server, b))
        if sub is not None and localfs.is_local(root):
            return self._local(method, sub, q, b, root)
        # --- Server
        online = bool(A.server.resolve())
        if not online:
            return self._offline(method, ep, sub, q, b, root)
        if sub == "list" and method == "GET":
            j = A.server.json("GET", "/api/" + ep + "?" + urllib.parse.urlencode(q))
            return self._json(200, A.off.annotate(j))
        if sub in ("raw", "thumb") and method in ("GET", "HEAD") and A.off.state_of(root, q.get("path", "")):
            lf = A.off.local_of(root, q.get("path", ""))   # offline verfügbar: direkt von der Platte (schneller)
            if os.path.isfile(lf):
                if sub == "raw":
                    return self._file(lf, q.get("dl") == "1")
                try:
                    return self._file(localfs.thumb_file(lf, int(q.get("size") or 320)))
                except (ValueError, OSError):
                    pass
        return self._proxy(method, ep, body)

    def _roots(self):
        A = self.A
        loc = localfs.roots_json()
        srv = None
        if A.server.resolve():
            try:
                srv = A.server.json("GET", "/api/fm/roots")
                save_json(ROOTS_CACHE, srv.get("roots") or [])
            except (ValueError, ConnectionError):
                srv = None
        if srv is None:
            cached = []
            for x in load_json(ROOTS_CACHE, []):
                x = dict(x, mounted=True, offline=True, free=None, total=None)
                x["writable"] = A.off.has_any_under(x["id"], "")
                cached.append(x)
            srv = {"roots": cached, "offline": True, "read_only": False}
        srv["roots"] = loc + [r for r in srv.get("roots") or [] if not str(r.get("id", "")).startswith("local:")]
        return srv

    def _local(self, method, sub, q, b, root):
        g = lambda k, d="": q.get(k, d)  # noqa: E731
        if method in ("GET", "HEAD"):
            if sub == "list":
                return self._json(200, localfs.list_dir(root, g("path"), g("hidden") == "1"))
            if sub == "tree":
                return self._json(200, localfs.tree(root, g("path")))
            if sub == "info":
                return self._json(200, localfs.info(root, g("path")))
            if sub == "search":
                return self._json(200, localfs.search(root, g("path"), g("q")))
            if sub == "meta":
                return self._json(200, {"items": {}, "pending": 0})
            if sub == "media":
                return self._json(200, localfs.media(root, g("path"), g("recursive") == "1", g("kinds")))
            if sub == "probe":
                return self._json(200, {"mode": "direct", "hw": False})
            if sub == "read":
                return self._json(200, localfs.read_text(root, g("path")))
            if sub == "history":
                return self._json(200, {"items": []})
            if sub == "unc":
                return self._json(200, {"unc": localfs.resolve(root, g("path"), False)[1]})
            if sub == "raw":
                return self._file(localfs.resolve(root, g("path"))[1], g("dl") == "1")
            if sub == "thumb":
                return self._file(localfs.thumb(root, g("path"), int(g("size") or 320)))
            if sub == "peek":
                return self._json(200, {"peek": {}})
        if method == "POST":
            if sub == "mkdir":
                return self._json(200, localfs.mkdir(root, b.get("path", ""), b.get("name", "")))
            if sub == "newfile":
                return self._json(200, localfs.newfile(root, b.get("path", ""), b.get("name", "")))
            if sub == "rename":
                return self._json(200, localfs.rename(root, b.get("path", ""), b.get("name", "")))
            if sub == "delete":
                return self._json(200, localfs.delete(root, b.get("paths") or [], bool(b.get("permanent"))))
            if sub == "write":
                return self._json(200, localfs.write(root, b.get("path", ""), b.get("text", "")))
            if sub == "peek":
                return self._json(200, {"peek": {}})
        if method == "PUT" and sub == "upload":
            n = int(self.headers.get("Content-Length") or 0)
            return self._json(200, localfs.upload_chunk(root, q.get("path", ""), q.get("name", ""), int(q.get("offset") or 0),
                                                        int(q.get("total") or 0), self.rfile, n, q.get("conflict") == "overwrite"))
        return self._json(400, {"error": "Für Orte auf diesem PC nicht verfügbar"})

    def _offline(self, method, ep, sub, q, b, root):
        """Ohne Server: Server-Orte zeigen, was offline verfügbar auf diesem PC liegt (wie OneDrive ohne Netz)."""
        A = self.A
        if sub is not None and root:
            path = q.get("path") if "path" in q else b.get("path", "")
            mapped = A.off.local_of(root, path or "")
            if os.path.lexists(mapped):
                rel = A.off.rel_in_offline(root, path or "")
                if method in ("GET", "HEAD") and sub in OFFLINE_GET:
                    q2 = dict(q, root="local:offline", path=rel)
                    if sub == "list":
                        j = localfs.list_dir("local:offline", rel, q.get("hidden") == "1")
                        j.update(root=root, path=path or "", offline=True)
                        for x in j["items"]:
                            x["dev"] = A.off.state_of(root, f"{path}/{x['name']}".strip("/")) or "local"
                        return self._json(200, j)
                    if sub == "search":
                        j = localfs.search("local:offline", rel, q.get("q"))
                        cut = len(A.off.folder(root)) + 1
                        for x in j["results"]:
                            x["path"] = x["path"][cut:]
                        return self._json(200, j)
                    return self._local(method, sub, q2, b, "local:offline")
                if method == "POST" and sub in OFFLINE_POST:
                    b2 = dict(b, root="local:offline", path=rel)
                    if sub == "delete":   # wird beim nächsten Abgleich auf dem Server in den Papierkorb gelegt
                        b2["paths"] = [A.off.rel_in_offline(root, p) for p in b.get("paths") or []]
                        b2["permanent"] = True
                    return self._local(method, sub, q, b2, "local:offline")
                if method == "PUT" and sub == "upload":
                    return self._local(method, sub, dict(q, path=rel), b, "local:offline")
            if sub == "list":
                return self._json(200, {"root": root, "path": path or "", "items": [], "writable": False, "offline": True})
        stub = {"me": {"admin": False, "terminal": False, "offline": True},
                "cloud/status": {"accounts": [], "tasks": [], "mirrors": []},
                "fm/jobs": {"jobs": []}, "fm/playlists": {"playlists": []}, "fm/favs": {"favs": []}}.get(ep)
        if stub is not None:
            return self._json(200, stub)
        return self._json(503, {"error": "Keine Verbindung zum Server – verfügbar sind die Orte auf diesem PC und "
                                         "alles, was offline verfügbar gemacht wurde."})

    def _proxy(self, method, ep, body):
        """An den Server weiterreichen – Antworten werden durchgestreamt (Videos, große Dateien)."""
        A = self.A
        path = "/api/" + ep + ("?" + urllib.parse.urlsplit(self.path).query if "?" in self.path else "")
        headers = {}
        for h in ("Content-Type", "Range", "If-None-Match", "If-Modified-Since", "Accept"):
            if self.headers.get(h):
                headers[h] = self.headers[h]
        if method == "PUT":   # Hochladen: Stück für Stück durchreichen
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n)
        r, c = A.server.request(method, path, body if method in ("POST", "PUT") else None, headers, timeout=300)
        try:
            self.send_response(r.status)
            length = r.getheader("Content-Length")
            for k, v in r.getheaders():
                if k.lower() in ("content-type", "content-length", "content-range", "accept-ranges", "content-disposition",
                                 "cache-control", "etag", "last-modified"):
                    self.send_header(k, v)
            if length is None:
                self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            if method == "HEAD":
                return
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                if length is None:
                    self.wfile.write(f"{len(chunk):x}\r\n".encode() + chunk + b"\r\n")
                else:
                    self.wfile.write(chunk)
            if length is None:
                self.wfile.write(b"0\r\n\r\n")
        except (BrokenPipeError, ConnectionResetError, http.client.HTTPException):
            self.close_connection = True
        finally:
            c.close()
