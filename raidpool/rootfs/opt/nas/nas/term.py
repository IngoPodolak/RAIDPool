"""Terminal im Dateimanager (ersetzt die Terminal-&-SSH-App für die tägliche Arbeit).

Jede Sitzung ist eine Bash in einem Pseudo-Terminal. Sitzungen laufen weiter, wenn das Browserfenster zugeht,
und zeigen beim erneuten Öffnen den letzten Bildschirminhalt. Übertragung per WebSocket (geht durch HA-Ingress).
Nur für Administratoren."""

from __future__ import annotations

import base64
import fcntl
import hashlib
import json
import logging
import os
import pty
import queue
import secrets
import select
import signal
import socket
import struct
import termios
import threading
import time

from . import config

log = logging.getLogger("nas.term")

BUF_MAX = 256 * 1024          # so viel Ausgabe wird für das Wiederverbinden aufgehoben
IDLE_KILL = 12 * 3600         # Sitzung ohne offenes Fenster nach 12 h beenden
MAX_SESSIONS = 8
WS_GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
RCFILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bashrc")


class Session:
    def __init__(self, sid, cwd, cols=100, rows=30):
        self.id = sid
        self.cwd = cwd
        self.created = time.time()
        self.last_client = time.time()
        self.buf = bytearray()
        self.lock = threading.Lock()
        self.clients: list[queue.Queue] = []
        self.alive = True
        self.title = os.path.basename(cwd.rstrip("/")) or "/"
        env = {k: v for k, v in os.environ.items() if not k.startswith("NAS_")}
        env.update({"TERM": "xterm-256color", "COLORTERM": "truecolor", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8",
                    "HOME": env.get("HOME") or "/root", "SHELL": "/bin/bash", "RAIDPOOL_TERM": "1",
                    "RAIDPOOL_DATA": config.DATA_DIR})
        if config.DEV:
            env["PS1"] = r"\w\$ "
        pid, fd = pty.fork()
        if pid == 0:   # Kind: Bash starten (ohne die offenen Sockets/Dateien des Webservers)
            os.closerange(3, 65536)
            try:
                os.chdir(cwd)
            except OSError:
                os.chdir("/")
            args = ["bash", "--rcfile", RCFILE, "-i"] if os.path.isfile(RCFILE) else ["bash", "-i"]
            os.execvpe("bash", args, env)
        self.pid, self.fd = pid, fd
        self.resize(cols, rows)
        threading.Thread(target=self._reader, daemon=True, name=f"term-{sid}").start()

    def resize(self, cols, rows):
        try:
            fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", max(2, int(rows)), max(2, int(cols)), 0, 0))
        except (OSError, ValueError):
            pass

    def write(self, data: bytes):
        if not self.alive:
            return
        try:
            while data:
                n = os.write(self.fd, data)
                data = data[n:]
        except OSError:
            pass

    def _reader(self):
        while True:
            try:
                r, _, _ = select.select([self.fd], [], [], 1.0)
                if not r:
                    continue
                chunk = os.read(self.fd, 65536)
            except OSError:
                chunk = b""
            if not chunk:
                break
            with self.lock:
                self.buf += chunk
                if len(self.buf) > BUF_MAX:
                    del self.buf[: len(self.buf) - BUF_MAX]
                for q in self.clients:
                    q.put(chunk)
        self.alive = False
        try:
            os.waitpid(self.pid, 0)
        except OSError:
            pass
        try:
            os.close(self.fd)
        except OSError:
            pass
        with self.lock:
            for q in self.clients:
                q.put(None)

    def kill(self):
        if self.alive:
            try:
                os.killpg(os.getpgid(self.pid), signal.SIGHUP)
            except OSError:
                pass
            try:
                os.kill(self.pid, signal.SIGKILL)
            except OSError:
                pass

    def info(self):
        return {"id": self.id, "title": self.title, "cwd": self.cwd, "alive": self.alive, "created": int(self.created),
                "clients": len(self.clients)}


class Terminals:
    def __init__(self, app):
        self.app = app
        self.sessions: dict[str, Session] = {}
        self.lock = threading.Lock()
        threading.Thread(target=self._janitor, daemon=True, name="term-janitor").start()

    def _janitor(self):
        while True:
            time.sleep(300)
            now = time.time()
            with self.lock:
                for sid, s in list(self.sessions.items()):
                    if not s.alive and not s.clients:
                        self.sessions.pop(sid, None)
                    elif not s.clients and now - s.last_client > IDLE_KILL:
                        s.kill()

    def _cwd(self, root, path):
        if root:
            try:
                _, full, _ = self.app.fm.resolve(root, path or "", must_exist=True, allow_top=True)
                if full and os.path.isdir(full):
                    return full
                if root == "ha":
                    return config.ROOT + "/homeassistant"
            except Exception:  # noqa: BLE001
                pass
        for c in (config.ROOT + "/homeassistant", config.ROOT + "/share", "/"):
            if os.path.isdir(c):
                return c
        return "/"

    def list(self):
        with self.lock:
            return {"sessions": [s.info() for s in self.sessions.values()]}

    def new(self, root=None, path="", cols=100, rows=30):
        with self.lock:
            if sum(1 for s in self.sessions.values() if s.alive) >= MAX_SESSIONS:
                raise ValueError(f"Höchstens {MAX_SESSIONS} Terminals gleichzeitig")
            sid = secrets.token_hex(6)
            s = Session(sid, self._cwd(root, path), cols, rows)
            self.sessions[sid] = s
        log.info("Terminal %s geöffnet in %s", sid, s.cwd)
        return s.info()

    def run(self, command, timeout=60, root=None, path=""):
        """Einzelnen Befehl ohne Terminalfenster ausführen und die Ausgabe zurückgeben.

        Für Automatisierung über die HA-Schnittstelle (z. B. ein Gerät im Netzwerk per curl ansprechen),
        ersetzt dafür die File-editor-App. Läuft in einer Bash, Ausgabe auf 200 kB begrenzt."""
        import subprocess  # noqa: PLC0415
        if not isinstance(command, str) or not command.strip():
            raise ValueError("Kein Befehl angegeben")
        try:
            timeout = max(1, min(int(timeout or 60), 600))
        except (TypeError, ValueError):
            timeout = 60
        cwd = self._cwd(root, path)
        log.info("Befehl ausgeführt (%s s max.): %s", timeout, command[:200])
        try:
            r = subprocess.run(["/bin/bash", "-c", command], cwd=cwd, capture_output=True, timeout=timeout,
                               stdin=subprocess.DEVNULL, env={**os.environ, "TERM": "dumb"})
        except subprocess.TimeoutExpired as err:
            return {"returncode": None, "timeout": True, "cwd": cwd,
                    "stdout": (err.stdout or b"")[-200000:].decode("utf-8", "replace"),
                    "stderr": (err.stderr or b"")[-200000:].decode("utf-8", "replace")}
        return {"returncode": r.returncode, "timeout": False, "cwd": cwd,
                "stdout": r.stdout[-200000:].decode("utf-8", "replace"),
                "stderr": r.stderr[-200000:].decode("utf-8", "replace")}

    def kill(self, sid):
        with self.lock:
            s = self.sessions.pop(sid, None)
        if s:
            s.kill()
            log.info("Terminal %s beendet", sid)
        return {"ok": True}

    # ------------------------------------------------------------ WebSocket
    def serve_ws(self, handler, sid):
        """Ruft der Webserver für /api/term/ws auf (nach der Admin-Prüfung). Blockiert, bis die Verbindung zu ist."""
        s = self.sessions.get(sid)
        key = handler.headers.get("Sec-WebSocket-Key")
        if not key or "websocket" not in (handler.headers.get("Upgrade") or "").lower():
            handler.send_error(400)
            return
        if not s:
            handler.send_error(404)
            return
        accept = base64.b64encode(hashlib.sha1(key.encode() + WS_GUID).digest()).decode()
        handler.send_response(101, "Switching Protocols")
        handler.send_header("Upgrade", "websocket")
        handler.send_header("Connection", "Upgrade")
        handler.send_header("Sec-WebSocket-Accept", accept)
        handler.end_headers()
        handler.wfile.flush()
        handler.close_connection = True
        sock: socket.socket = handler.connection
        sock.settimeout(None)
        wlock = threading.Lock()

        def send(opcode, payload: bytes):
            hdr = bytes([0x80 | opcode])
            n = len(payload)
            if n < 126:
                hdr += bytes([n])
            elif n < 65536:
                hdr += bytes([126]) + struct.pack("!H", n)
            else:
                hdr += bytes([127]) + struct.pack("!Q", n)
            with wlock:
                sock.sendall(hdr + payload)

        q: queue.Queue = queue.Queue()
        with s.lock:
            replay = bytes(s.buf)
            s.clients.append(q)
        s.last_client = time.time()
        closed = threading.Event()

        def reader():
            rf = handler.rfile
            try:
                while not closed.is_set():
                    h = rf.read(2)
                    if len(h) < 2:
                        break
                    op, ln = h[0] & 0x0F, h[1] & 0x7F
                    if ln == 126:
                        ln = struct.unpack("!H", rf.read(2))[0]
                    elif ln == 127:
                        ln = struct.unpack("!Q", rf.read(8))[0]
                    mask = rf.read(4) if h[1] & 0x80 else b""
                    data = rf.read(ln) if ln else b""
                    if mask:
                        data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
                    if op == 8:
                        break
                    if op == 9:
                        send(10, data)
                        continue
                    if op not in (1, 2):
                        continue
                    try:
                        msg = json.loads(data.decode("utf-8", "replace"))
                    except ValueError:
                        continue
                    t = msg.get("t")
                    if t == "i":
                        s.write(str(msg.get("d", "")).encode("utf-8", "surrogateescape"))
                    elif t == "r":
                        s.resize(msg.get("c", 80), msg.get("r", 24))
            except (OSError, ValueError, struct.error):
                pass
            closed.set()
            q.put(None)

        threading.Thread(target=reader, daemon=True, name=f"term-ws-{sid}").start()
        try:
            send(1, json.dumps({"t": "hello", "alive": s.alive, "title": s.title, "cwd": s.cwd}).encode())
            if replay:
                send(2, replay)
            if not s.alive:
                send(1, b'{"t":"exit"}')
            while not closed.is_set():
                try:
                    item = q.get(timeout=25)
                except queue.Empty:
                    send(9, b"")       # Lebenszeichen, damit Proxys die Verbindung nicht schließen
                    continue
                if item is None:
                    if not s.alive:
                        send(1, b'{"t":"exit"}')
                    break
                # gesammelte Ausgabe am Stück senden
                parts = [item]
                try:
                    while len(parts) < 256:
                        nxt = q.get_nowait()
                        if nxt is None:
                            q.put(None)
                            break
                        parts.append(nxt)
                except queue.Empty:
                    pass
                send(2, b"".join(parts))
        except OSError:
            pass
        finally:
            closed.set()
            with s.lock:
                if q in s.clients:
                    s.clients.remove(q)
            s.last_client = time.time()
            try:
                send(8, b"")
            except OSError:
                pass
