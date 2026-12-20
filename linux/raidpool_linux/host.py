"""Nachrichten der Oberfläche an das Programm (wie bei der Windows-App): Öffnen, Offline, Fenster, Anmeldung …"""
import os
import socket
import threading
import time
import urllib.parse

from . import desktop, jobs, localfs
from .conn import CACHE_DIR

OPEN_DIR = os.path.join(CACHE_DIR, "open")


class Host:
    def __init__(self, app, ui):
        self.A, self.ui = app, ui   # ui: open_window(path), window_cmd(a), run_js(code), reload_all()

    def handle(self, m):
        cmd = m.get("cmd")
        try:
            if cmd in ("open", "show"):
                self.open(m, cmd == "show")
            elif cmd == "offline":
                threading.Thread(target=self._offline, args=(m,), daemon=True).start()
            elif cmd == "admin":
                self.ui.open_window("/web/index.html?app=admin")
            elif cmd == "files":
                self.ui.open_files(m.get("root"), m.get("path"))
            elif cmd == "win":
                self.ui.window_cmd(m.get("a"))
            elif cmd == "devjobs":
                jobs.push()
            elif cmd == "devcancel":
                jobs.cancel(m.get("id"))
            elif cmd == "devclear":
                jobs.clear_done()
            elif cmd == "oauth":
                threading.Thread(target=self._oauth, args=(m.get("url"),), daemon=True).start()
        except Exception as err:  # noqa: BLE001
            self.ui.toast(str(err))

    # ------------------------------------------------------------ Öffnen
    def open(self, m, show=False):
        root, path = m.get("root") or "", (m.get("path") or "").strip("/")
        if localfs.is_local(root):
            full = localfs.resolve(root, path)[1]
            if show:
                self.ui.open_files(root, os.path.dirname(path), path)
            elif m.get("dir"):
                self.ui.open_files(root, path)
            else:
                desktop.open_with_system(full)
            return
        if show:
            self.ui.open_files(root, os.path.dirname(path), path)
            return
        lf = self.A.off.local_of(root, path)
        if self.A.off.state_of(root, path) and os.path.isfile(lf):
            desktop.open_with_system(lf)   # offline verfügbar: die Kopie öffnen, Änderungen gleicht der Abgleich ab
            return
        dest = os.path.join(OPEN_DIR, self.A.off.folder(root), *path.split("/"))
        job = jobs.Job("open", m.get("name") or os.path.basename(path), dest="Öffnen")

        def run(j):
            j.total = int(m.get("size") or 0)
            j.total_files = 1
            self.A.server.download(root, path, dest, j.add)
            j.file_done()
            desktop.open_with_system(dest)
            if not m.get("temp"):
                threading.Thread(target=self._watch, args=(root, path, dest), daemon=True).start()
        job.run(run)

    def _watch(self, root, path, dest):
        """Geöffnete Server-Datei: Speichert das Programm, geht die neue Fassung zurück auf den Server."""
        try:
            last = os.path.getmtime(dest)
        except OSError:
            return
        end = time.time() + 6 * 3600
        parent, name = (path.rsplit("/", 1) if "/" in path else ("", path))
        while time.time() < end:
            time.sleep(3)
            try:
                m = os.path.getmtime(dest)
            except OSError:
                return
            if m != last:
                time.sleep(1.5)   # Programm schreibt evtl. noch
                try:
                    self.A.server.upload(dest, root, parent, name, overwrite=True)
                    last = os.path.getmtime(dest)
                    self.ui.toast(f"„{name}“ auf dem Server gespeichert")
                except Exception as err:  # noqa: BLE001
                    self.ui.toast(f"„{name}“ konnte nicht gespeichert werden: {err}")
                    last = m

    # ------------------------------------------------------------ Offline
    def _offline(self, m):
        root = m.get("root")
        paths = m.get("paths") or []
        if m.get("on") is False:
            self.A.off.remove(root, paths)
        else:
            self.A.off.make(root, paths, bool(m.get("pinned")))
        self.ui.reload_all()

    # ------------------------------------------------------------ Cloud-Anmeldung (rclone) über den Browser
    def _oauth(self, url):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            srv.bind(("127.0.0.1", 53682))
        except OSError:
            self.ui.toast("Port 53682 ist auf diesem PC belegt (läuft rclone?)")
            return
        srv.listen(4)
        srv.settimeout(600)
        desktop.open_with_system(url)
        result = None
        try:
            while not result:
                c, _ = srv.accept()
                head = c.recv(8192).decode("latin-1")
                target = (head.split("\n")[0].split(" ") + ["/", "/"])[1]
                hit = "code=" in target or "error=" in target
                body = ("<!doctype html><meta charset=utf-8><title>RAIDPool</title><body style='font-family:sans-serif;padding:40px'>"
                        "<h2>Fertig</h2><p>Die Anmeldung wurde an RAIDPool übergeben. Dieses Fenster kann geschlossen werden.</p>"
                        if hit else "RAIDPool wartet auf die Anmeldung …").encode()
                c.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: "
                          + str(len(body)).encode() + b"\r\nConnection: close\r\n\r\n" + body)
                c.close()
                if hit:
                    result = "http://localhost:53682" + target
        except OSError:
            pass
        finally:
            srv.close()
        if result:
            import json  # noqa: PLC0415
            self.ui.run_js("window.rpOAuthDone&&rpOAuthDone(" + json.dumps(result) + ")")


def path_to_target(arg):
    """Aufruf mit Ordner/Datei (z. B. „Ordner öffnen“ aus einem Programm) → (Ort, Pfad, Datei zum Markieren)."""
    if arg.startswith("file://"):
        arg = urllib.parse.unquote(urllib.parse.urlsplit(arg).path)
    if not os.path.exists(arg):
        return None
    sel = None
    if not os.path.isdir(arg):
        sel, arg = arg, os.path.dirname(arg)
    rp = localfs.root_of_path(arg)
    if not rp:
        return None
    if sel:
        sel = "/".join(x for x in (rp[1], os.path.basename(sel)) if x)
    return rp[0], rp[1], sel
