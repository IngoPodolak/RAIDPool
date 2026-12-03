"""WebDAV-Zugriff auf die Freigaben – für Handys, Tablets, Linux, macOS und Programme, die SMB nicht können.
Anmeldung mit den RAIDPool-Benutzern (gleiches Passwort wie für die Freigaben), Rechte wie bei SMB."""
import base64
import datetime as dt
import email.utils
import hmac
import logging
import os
import shutil
import ssl
import struct
import subprocess
import threading
import time
import urllib.parse
import uuid as uuidlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape as xesc

from . import config

log = logging.getLogger("nas")

DEFAULTS = {"enabled": False, "port": 5005, "https": True, "https_port": 5006}
CERT_DIR = config.DATA_DIR + "/webdav"
HIDE = {".nas-recycle", ".nas-trash", ".raidpool", ".raidpool-versions", ".covefs", "$recycle.bin",
        "system volume information"}


# ---------------------------------------------------------------- NT-Hash (MD4), wie ihn Samba speichert
def _md4(data):
    def f(x, y, z):
        return (x & y) | (~x & z)

    def g(x, y, z):
        return (x & y) | (x & z) | (y & z)

    def h(x, y, z):
        return x ^ y ^ z

    def rol(v, s):
        v &= 0xFFFFFFFF
        return ((v << s) | (v >> (32 - s))) & 0xFFFFFFFF
    msg = bytearray(data)
    ml = (len(data) * 8) & 0xFFFFFFFFFFFFFFFF
    msg.append(0x80)
    while len(msg) % 64 != 56:
        msg.append(0)
    msg += struct.pack("<Q", ml)
    a, b, c, d = 0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476
    for off in range(0, len(msg), 64):
        x = list(struct.unpack("<16I", msg[off:off + 64]))
        aa, bb, cc, dd = a, b, c, d
        for i in range(16):
            k, s = i, (3, 7, 11, 19)[i % 4]
            if i % 4 == 0:
                a = rol(a + f(b, c, d) + x[k], s)
            elif i % 4 == 1:
                d = rol(d + f(a, b, c) + x[k], s)
            elif i % 4 == 2:
                c = rol(c + f(d, a, b) + x[k], s)
            else:
                b = rol(b + f(c, d, a) + x[k], s)
        for i in range(16):
            k, s = (i % 4) * 4 + i // 4, (3, 5, 9, 13)[i % 4]
            if i % 4 == 0:
                a = rol(a + g(b, c, d) + x[k] + 0x5A827999, s)
            elif i % 4 == 1:
                d = rol(d + g(a, b, c) + x[k] + 0x5A827999, s)
            elif i % 4 == 2:
                c = rol(c + g(d, a, b) + x[k] + 0x5A827999, s)
            else:
                b = rol(b + g(c, d, a) + x[k] + 0x5A827999, s)
        order = (0, 8, 4, 12, 2, 10, 6, 14, 1, 9, 5, 13, 3, 11, 7, 15)
        for i in range(16):
            k, s = order[i], (3, 9, 11, 15)[i % 4]
            if i % 4 == 0:
                a = rol(a + h(b, c, d) + x[k] + 0x6ED9EBA1, s)
            elif i % 4 == 1:
                d = rol(d + h(a, b, c) + x[k] + 0x6ED9EBA1, s)
            elif i % 4 == 2:
                c = rol(c + h(d, a, b) + x[k] + 0x6ED9EBA1, s)
            else:
                b = rol(b + h(c, d, a) + x[k] + 0x6ED9EBA1, s)
        a, b, c, d = (a + aa) & 0xFFFFFFFF, (b + bb) & 0xFFFFFFFF, (c + cc) & 0xFFFFFFFF, (d + dd) & 0xFFFFFFFF
    return struct.pack("<4I", a, b, c, d)


def nt_hash(password):
    return _md4(password.encode("utf-16-le")).hex().upper()


def httpdate(t):
    return email.utils.formatdate(t, usegmt=True)


def isodate(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class WebDav:
    def __init__(self, app):
        self.app = app
        self.settings = app.settings
        self.servers = []
        self.error = None
        self._hashes = (0, {})
        self.fails = {}

    def cfg(self):
        c = dict(DEFAULTS)
        c.update(self.settings.data.get("webdav") or {})
        return c

    def set_cfg(self, values):
        with self.settings.lock:
            cur = self.settings.data.setdefault("webdav", {})
            for k, v in values.items():
                if k in DEFAULTS:
                    cur[k] = bool(v) if isinstance(DEFAULTS[k], bool) else int(v)
            self.settings.save()
        self.restart()
        return self.status()

    # ------------------------------------------------------------ Anmeldung
    def _passdb(self):
        t, cache = self._hashes
        if time.time() - t < 60:
            return cache
        out = {}
        if config.DEV:
            out = {u["name"]: nt_hash(u.get("dev_password", "test")) for u in self.app.smb.users()}
        else:
            from .smb import CONF  # noqa: PLC0415
            try:
                r = subprocess.run(["pdbedit", "-s", CONF, "-L", "-w"], capture_output=True, text=True, timeout=20)
                for line in r.stdout.splitlines():
                    p = line.split(":")
                    if len(p) > 3 and len(p[3]) == 32 and not p[3].startswith("X"):
                        out[p[0]] = p[3].upper()
            except Exception as err:  # noqa: BLE001
                log.warning("WebDAV: Benutzer nicht lesbar: %s", err)
        self._hashes = (time.time(), out)
        return out

    def authenticate(self, header, ip):
        if not header or not header.lower().startswith("basic "):
            return None
        now = time.time()
        fails = [t for t in self.fails.get(ip, []) if now - t < 300]
        if len(fails) >= 10:
            return None
        try:
            user, pw = base64.b64decode(header[6:]).decode("utf-8").split(":", 1)
        except Exception:  # noqa: BLE001
            return None
        user = user.strip().lower()
        users = {u["name"]: u for u in self.app.smb.users() if u.get("enabled", True)}
        if user not in users:
            for u in users.values():
                if user in [x.lower() for x in u.get("logins") or []]:
                    user = u["name"]
                    break
        known = self._passdb().get(user)
        if user in users and known and hmac.compare_digest(known, nt_hash(pw)):
            self.fails.pop(ip, None)
            return user
        fails.append(now)
        self.fails[ip] = fails
        self._hashes = (0, self._hashes[1])     # nach Passwortänderung neu lesen
        return None

    def access(self, share, user):
        """'rw', 'ro' oder None."""
        if not share.get("enabled", True):
            return None
        a = (share.get("access") or {}).get(user, "none")
        g = share.get("guest", "none")
        best = "rw" if "rw" in (a, g) else "ro" if "ro" in (a, g) else None
        if a == "ro" and g == "rw":
            best = "ro"
        if best == "rw" and (self.app.options.get("read_only")
                             or (self.app.smb.quota.get(share["id"]) or {}).get("full")):
            best = "ro"
        return best

    def shares_for(self, user):
        return [s for s in self.app.smb.shares() if self.access(s, user)]

    # ------------------------------------------------------------ Server
    def _cert(self):
        for cert, key in (("/ssl/fullchain.pem", "/ssl/privkey.pem"),
                          (os.path.join(CERT_DIR, "cert.pem"), os.path.join(CERT_DIR, "key.pem"))):
            if os.path.exists(cert) and os.path.exists(key):
                return cert, key
        os.makedirs(CERT_DIR, exist_ok=True)
        cert, key = os.path.join(CERT_DIR, "cert.pem"), os.path.join(CERT_DIR, "key.pem")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "3650",
                        "-subj", "/CN=raidpool", "-keyout", key, "-out", cert], capture_output=True, check=True, timeout=60)
        return cert, key

    def start(self):
        self.restart()

    def stop(self):
        for s in self.servers:
            try:
                s.shutdown()
                s.server_close()
            except Exception:  # noqa: BLE001
                pass
        self.servers = []

    def restart(self):
        self.stop()
        c = self.cfg()
        self.error = None
        if not c["enabled"]:
            return
        handler = make_handler(self)
        ports = [(c["port"], False)] + ([(c["https_port"], True)] if c["https"] else [])
        for port, tls in ports:
            try:
                srv = ThreadingHTTPServer(("" if not config.DEV else "127.0.0.1", port), handler)
                srv.daemon_threads = True
                if tls:
                    cert, key = self._cert()
                    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                    ctx.load_cert_chain(cert, key)
                    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
                threading.Thread(target=srv.serve_forever, daemon=True, name=f"webdav-{port}").start()
                self.servers.append(srv)
                log.info("WebDAV auf Port %s (%s) bereit", port, "HTTPS" if tls else "HTTP")
            except Exception as err:  # noqa: BLE001
                self.error = f"Port {port}: {err}"
                log.warning("WebDAV Port %s: %s", port, err)

    def status(self):
        c = self.cfg()
        host = self.app.smb.server_name()
        return {"config": c, "running": bool(self.servers), "error": self.error,
                "urls": ([f"http://{host}:{c['port']}/"] + ([f"https://{host}:{c['https_port']}/"] if c["https"] else []))
                if c["enabled"] else []}

    def notify_fs(self, op, path, new=None):
        try:
            self.app.rep.external_event(op, path, new)
        except Exception:  # noqa: BLE001
            pass


def make_handler(dav):
    app = dav.app

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "RAIDPool-WebDAV"

        def log_message(self, fmt, *args):
            log.debug("webdav: " + fmt, *args)

        # -------------------------------------------------- Hilfen
        def _send(self, code, body=b"", ctype="text/plain; charset=utf-8", headers=None):
            if isinstance(body, str):
                body = body.encode()
            self.send_response(code)
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            if code != 204 and code != 304:
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body and self.command != "HEAD":
                self.wfile.write(body)

        def _drain(self):
            n = int(self.headers.get("Content-Length") or 0)
            while n > 0:
                chunk = self.rfile.read(min(n, 1 << 16))
                if not chunk:
                    break
                n -= len(chunk)

        def _auth(self):
            user = dav.authenticate(self.headers.get("Authorization"), self.client_address[0])
            if not user:
                self._drain()
                self._send(401, "Anmeldung erforderlich", headers={"WWW-Authenticate": 'Basic realm="RAIDPool"'})
            return user

        def _resolve(self, user, path=None):
            """URL-Pfad -> (Freigabe, Recht, absoluter Pfad, Pfad in der Freigabe) oder Wurzel (None, …)."""
            raw = urllib.parse.urlparse(path or self.path).path
            parts = [urllib.parse.unquote(p) for p in raw.split("/") if p]
            if any(p in (".", "..") or "\x00" in p or "/" in p for p in parts):
                raise PermissionError
            if not parts:
                return None, "ro", None, ""
            share = next((s for s in dav.shares_for(user) if s["name"].lower() == parts[0].lower()), None)
            if not share:
                raise FileNotFoundError
            if any(p.lower() in HIDE for p in parts[1:]):
                raise FileNotFoundError
            base = os.path.realpath(app.smb.share_path(share))
            full = os.path.join(base, *parts[1:]) if len(parts) > 1 else base
            real = os.path.realpath(full)
            if real != base and not real.startswith(base + os.sep):
                raise PermissionError
            return share, dav.access(share, user), full, "/".join(parts[1:])

        def _href(self, share, rel, is_dir):
            if not share:
                return "/"
            p = "/" + "/".join(urllib.parse.quote(x) for x in [share["name"]] + (rel.split("/") if rel else []))
            if is_dir and not p.endswith("/"):
                p += "/"
            return p

        def _entry(self, href, name, st, is_dir):
            props = [f"<D:displayname>{xesc(name)}</D:displayname>",
                     f"<D:getlastmodified>{httpdate(st.st_mtime) if st else httpdate(time.time())}</D:getlastmodified>",
                     f"<D:creationdate>{isodate(st.st_mtime) if st else isodate(time.time())}</D:creationdate>"]
            if is_dir:
                props.append("<D:resourcetype><D:collection/></D:resourcetype>")
            else:
                props += ["<D:resourcetype/>", f"<D:getcontentlength>{st.st_size}</D:getcontentlength>",
                          f'<D:getetag>"{int(st.st_mtime_ns):x}-{st.st_size:x}"</D:getetag>',
                          "<D:getcontenttype>application/octet-stream</D:getcontenttype>"]
            props.append("<D:supportedlock><D:lockentry><D:lockscope><D:exclusive/></D:lockscope>"
                         "<D:locktype><D:write/></D:locktype></D:lockentry></D:supportedlock>")
            return (f"<D:response><D:href>{xesc(href)}</D:href><D:propstat><D:prop>{''.join(props)}</D:prop>"
                    "<D:status>HTTP/1.1 200 OK</D:status></D:propstat></D:response>")

        def _guard(fn):  # noqa: N805
            def wrap(self):
                try:
                    user = self._auth()
                    if user:
                        fn(self, user)
                except PermissionError:
                    self._send(403, "Kein Zugriff")
                except FileNotFoundError:
                    self._send(404, "Nicht gefunden")
                except (BrokenPipeError, ConnectionResetError):
                    pass
                except Exception as err:  # noqa: BLE001
                    log.exception("WebDAV %s", self.command)
                    try:
                        self._send(500, str(err))
                    except Exception:  # noqa: BLE001
                        pass
            return wrap

        def _writable(self, share, right):
            if not share or right != "rw":
                raise PermissionError

        # -------------------------------------------------- Methoden
        def do_OPTIONS(self):  # noqa: N802
            self._drain()
            self._send(200, b"", headers={"DAV": "1, 2", "MS-Author-Via": "DAV",
                                          "Allow": "OPTIONS, GET, HEAD, PUT, DELETE, PROPFIND, PROPPATCH, MKCOL, "
                                                   "COPY, MOVE, LOCK, UNLOCK"})

        @_guard
        def do_PROPFIND(self, user):  # noqa: N802
            self._drain()
            depth = self.headers.get("Depth", "1")
            share, _, full, rel = self._resolve(user)
            out = []
            if share is None:
                out.append(self._entry("/", "RAIDPool", None, True))
                if depth != "0":
                    for s in dav.shares_for(user):
                        try:
                            st = os.stat(app.smb.share_path(s))
                        except OSError:
                            continue
                        out.append(self._entry(self._href(s, "", True), s["name"], st, True))
            else:
                st = os.stat(full)
                is_dir = os.path.isdir(full)
                out.append(self._entry(self._href(share, rel, is_dir), os.path.basename(full) if rel else share["name"],
                                       st, is_dir))
                if is_dir and depth != "0":
                    with os.scandir(full) as it:
                        for e in it:
                            if e.name.lower() in HIDE or e.name.startswith(".nas-tmp-") or e.is_symlink():
                                continue
                            try:
                                est = e.stat()
                                d = e.is_dir()
                            except OSError:
                                continue
                            sub = f"{rel}/{e.name}".strip("/")
                            out.append(self._entry(self._href(share, sub, d), e.name, est, d))
            body = '<?xml version="1.0" encoding="utf-8"?><D:multistatus xmlns:D="DAV:">' + "".join(out) + "</D:multistatus>"
            self._send(207, body, "application/xml; charset=utf-8")

        @_guard
        def do_PROPPATCH(self, user):  # noqa: N802
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(min(n, 1 << 20)) if n else b""
            share, _, full, rel = self._resolve(user)
            if not share or not os.path.exists(full):
                raise FileNotFoundError
            names = []
            try:
                root = ET.fromstring(raw)
                for el in root.iter():
                    if el.tag.endswith("}prop"):
                        names += [c.tag for c in el]
                        for c in el:
                            if c.tag.endswith("Win32LastModifiedTime") and c.text:
                                try:
                                    t = email.utils.parsedate_to_datetime(c.text).timestamp()
                                    os.utime(full, (t, t))
                                except Exception:  # noqa: BLE001
                                    pass
            except ET.ParseError:
                pass
            props = "".join(f'<x:{n.split("}")[-1]} xmlns:x="{n[1:].split("}")[0] if n.startswith("{") else "DAV:"}"/>'
                            for n in names)
            body = (f'<?xml version="1.0" encoding="utf-8"?><D:multistatus xmlns:D="DAV:"><D:response>'
                    f'<D:href>{xesc(self._href(share, rel, os.path.isdir(full)))}</D:href><D:propstat><D:prop>{props}</D:prop>'
                    '<D:status>HTTP/1.1 200 OK</D:status></D:propstat></D:response></D:multistatus>')
            self._send(207, body, "application/xml; charset=utf-8")

        @_guard
        def do_GET(self, user):  # noqa: N802
            share, _, full, rel = self._resolve(user)
            if share is None or os.path.isdir(full):
                items = [s["name"] + "/" for s in dav.shares_for(user)] if share is None else sorted(
                    (e.name + ("/" if e.is_dir() else "")) for e in os.scandir(full) if e.name.lower() not in HIDE)
                body = "<!doctype html><meta charset=utf-8><title>RAIDPool</title><h3>RAIDPool WebDAV</h3><ul>" + "".join(
                    f'<li><a href="{xesc(urllib.parse.quote(x))}">{xesc(x)}</a></li>' for x in items) + "</ul>"
                return self._send(200, body, "text/html; charset=utf-8")
            st = os.stat(full)
            size = st.st_size
            start, end = 0, size - 1
            rng = self.headers.get("Range")
            code = 200
            if rng and rng.startswith("bytes="):
                try:
                    a, b = rng[6:].split(",")[0].split("-")
                    if a:
                        start, end = int(a), int(b) if b else size - 1
                    else:
                        start, end = max(0, size - int(b)), size - 1
                    end = min(end, size - 1)
                    code = 206
                except ValueError:
                    pass
            if start > end and size:
                return self._send(416, "", headers={"Content-Range": f"bytes */{size}"})
            self.send_response(code)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(max(0, end - start + 1)))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Last-Modified", httpdate(st.st_mtime))
            self.send_header("ETag", f'"{int(st.st_mtime_ns):x}-{size:x}"')
            if code == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            if self.command == "HEAD":
                return None
            with open(full, "rb") as fh:
                fh.seek(start)
                left = end - start + 1
                while left > 0:
                    buf = fh.read(min(left, 1 << 20))
                    if not buf:
                        break
                    self.wfile.write(buf)
                    left -= len(buf)
            return None

        do_HEAD = do_GET  # noqa: N815

        @_guard
        def do_PUT(self, user):  # noqa: N802
            share, right, full, rel = self._resolve(user)
            if not rel:
                raise PermissionError
            self._writable(share, right)
            if not os.path.isdir(os.path.dirname(full)):
                self._drain()
                return self._send(409, "Ordner fehlt")
            existed = os.path.exists(full)
            tmp = os.path.join(os.path.dirname(full), f".nas-tmp-dav-{uuidlib.uuid4().hex[:8]}")
            chunked = "chunked" in (self.headers.get("Transfer-Encoding") or "").lower()
            try:
                with open(tmp, "wb") as fh:
                    if chunked:
                        while True:
                            line = self.rfile.readline().strip()
                            n = int(line.split(b";")[0], 16)
                            if n == 0:
                                self.rfile.readline()
                                break
                            left = n
                            while left:
                                buf = self.rfile.read(min(left, 1 << 20))
                                if not buf:
                                    raise ConnectionResetError
                                fh.write(buf)
                                left -= len(buf)
                            self.rfile.readline()
                    else:
                        left = int(self.headers.get("Content-Length") or 0)
                        while left:
                            buf = self.rfile.read(min(left, 1 << 20))
                            if not buf:
                                raise ConnectionResetError
                            fh.write(buf)
                            left -= len(buf)
                os.replace(tmp, full)
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)
            dav.notify_fs("write", full)
            self._send(204 if existed else 201, b"")
            return None

        @_guard
        def do_MKCOL(self, user):  # noqa: N802
            self._drain()
            share, right, full, rel = self._resolve(user)
            if not rel:
                raise PermissionError
            self._writable(share, right)
            if os.path.exists(full):
                return self._send(405, "Existiert bereits")
            if not os.path.isdir(os.path.dirname(full)):
                return self._send(409, "Ordner fehlt")
            os.mkdir(full)
            return self._send(201, b"")

        @_guard
        def do_DELETE(self, user):  # noqa: N802
            self._drain()
            share, right, full, rel = self._resolve(user)
            if not rel:
                raise PermissionError
            self._writable(share, right)
            if not os.path.lexists(full):
                raise FileNotFoundError
            # wie über SMB: in den Papierkorb der Freigabe statt endgültig löschen
            if share.get("recycle", True):
                from .smb import RECYCLE  # noqa: PLC0415
                base = app.smb.share_path(share)
                dst = os.path.join(base, RECYCLE, user, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                if os.path.exists(dst):
                    root, ext = os.path.splitext(dst)
                    dst = f"{root} ({time.strftime('%Y-%m-%d %H-%M-%S')}){ext}"
                shutil.move(full, dst)
            elif os.path.isdir(full):
                shutil.rmtree(full)
            else:
                os.remove(full)
            dav.notify_fs("delete", full)
            return self._send(204, b"")

        def _dest(self, user):
            d = self.headers.get("Destination") or ""
            path = urllib.parse.urlparse(d).path
            return self._resolve(user, path)

        @_guard
        def do_MOVE(self, user):  # noqa: N802
            self._move(user, copy=False)

        @_guard
        def do_COPY(self, user):  # noqa: N802
            self._move(user, copy=True)

        def _move(self, user, copy):
            self._drain()
            share, right, full, rel = self._resolve(user)
            dshare, dright, dfull, drel = self._dest(user)
            if not rel or not drel:
                raise PermissionError
            if not copy:
                self._writable(share, right)
            self._writable(dshare, dright)
            if not os.path.exists(full):
                raise FileNotFoundError
            overwrite = (self.headers.get("Overwrite") or "T").upper() != "F"
            existed = os.path.exists(dfull)
            if existed and not overwrite:
                return self._send(412, "Ziel existiert")
            if not os.path.isdir(os.path.dirname(dfull)):
                return self._send(409, "Zielordner fehlt")
            if existed:
                shutil.rmtree(dfull) if os.path.isdir(dfull) else os.remove(dfull)
            if copy:
                shutil.copytree(full, dfull) if os.path.isdir(full) else shutil.copy2(full, dfull)
                dav.notify_fs("write", dfull)
            else:
                shutil.move(full, dfull)
                dav.notify_fs("rename", full, dfull)
            return self._send(204 if existed else 201, b"")

        @_guard
        def do_LOCK(self, user):  # noqa: N802
            self._drain()
            share, _, full, rel = self._resolve(user)
            token = "opaquelocktoken:" + str(uuidlib.uuid4())
            body = ('<?xml version="1.0" encoding="utf-8"?><D:prop xmlns:D="DAV:"><D:lockdiscovery><D:activelock>'
                    "<D:locktype><D:write/></D:locktype><D:lockscope><D:exclusive/></D:lockscope><D:depth>0</D:depth>"
                    f"<D:owner>{xesc(user)}</D:owner><D:timeout>Second-3600</D:timeout>"
                    f"<D:locktoken><D:href>{token}</D:href></D:locktoken></D:activelock></D:lockdiscovery></D:prop>")
            created = False
            if share and rel and not os.path.exists(full) and dav.access(share, user) == "rw" \
                    and os.path.isdir(os.path.dirname(full)):
                open(full, "wb").close()      # Sperre auf neue Datei legt sie an (RFC 4918)
                created = True
            self._send(201 if created else 200, body, "application/xml; charset=utf-8", {"Lock-Token": f"<{token}>"})

        @_guard
        def do_UNLOCK(self, user):  # noqa: N802
            self._drain()
            self._send(204, b"")

    return H
