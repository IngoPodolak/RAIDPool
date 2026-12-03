"""Weitere Zugriffsarten: DLNA-Medienserver (minidlna) für Fernseher und NFS (unfs3) für Linux-Geräte."""
import logging
import os
import shutil
import signal
import subprocess
import threading
import time

from . import config

log = logging.getLogger("nas")

DLNA_DIR = config.DATA_DIR + "/minidlna"
NFS_DIR = config.DATA_DIR + "/nfs"
MEDIA_TYPES = {"": "Alles", "V": "Videos", "A": "Musik", "P": "Fotos"}


class Proc:
    """Hält ein Hilfsprogramm am Laufen und startet es nach Absturz neu."""

    def __init__(self, name):
        self.name = name
        self.proc = None
        self.cmd = None
        self.error = None
        self.lock = threading.Lock()
        self.started = None
        threading.Thread(target=self._watch, daemon=True, name=f"watch-{name}").start()

    def start(self, cmd):
        with self.lock:
            self._stop()
            self.cmd = cmd
            self._spawn()

    def _spawn(self):
        try:
            self.proc = subprocess.Popen(self.cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                                         start_new_session=True)
            self.started = time.time()
            self.error = None
            log.info("%s gestartet", self.name)
        except Exception as err:  # noqa: BLE001
            self.error = str(err)
            self.proc = None

    def _stop(self):
        p, self.proc = self.proc, None
        if p and p.poll() is None:
            try:
                os.killpg(p.pid, signal.SIGTERM)
                p.wait(10)
            except Exception:  # noqa: BLE001
                try:
                    p.kill()
                except Exception:  # noqa: BLE001
                    pass

    def stop(self):
        with self.lock:
            self.cmd = None
            self._stop()

    def running(self):
        return bool(self.proc and self.proc.poll() is None)

    def _watch(self):
        while True:
            time.sleep(15)
            with self.lock:
                if self.cmd and self.proc and self.proc.poll() is not None:
                    err = (self.proc.stderr.read() if self.proc.stderr else "")[-400:].strip()
                    self.error = err or f"beendet (Code {self.proc.returncode})"
                    log.warning("%s beendet: %s – starte neu", self.name, self.error)
                    if time.time() - (self.started or 0) > 30:
                        self._spawn()


class Dlna:
    def __init__(self, app):
        self.app = app
        self.settings = app.settings
        self.proc = Proc("DLNA-Medienserver")

    @staticmethod
    def available():
        return bool(shutil.which("minidlnad"))

    def cfg(self):
        c = {"enabled": False, "name": "", "folders": [], "port": 8200}
        c.update(self.settings.data.get("dlna") or {})
        return c

    def set_cfg(self, body):
        folders = []
        for f in body.get("folders") or []:
            if self.settings.pool(f.get("pool")) and ".." not in (f.get("path") or "").split("/"):
                folders.append({"pool": f["pool"], "path": (f.get("path") or "").strip("/"),
                                "type": f.get("type") if f.get("type") in MEDIA_TYPES else ""})
        with self.settings.lock:
            self.settings.data["dlna"] = {"enabled": bool(body.get("enabled")), "folders": folders,
                                          "name": (body.get("name") or "").strip()[:40],
                                          "port": int(body.get("port") or 8200)}
            self.settings.save()
        self.apply(rescan=bool(body.get("rescan")))
        return self.status()

    def apply(self, rescan=False):
        c = self.cfg()
        if not c["enabled"] or not c["folders"] or not self.available():
            self.proc.stop()
            return
        os.makedirs(os.path.join(DLNA_DIR, "cache"), exist_ok=True)
        lines = [f"port={c['port']}", f"friendly_name={c['name'] or 'RAIDPool ' + self.app.smb.server_name()}",
                 f"db_dir={DLNA_DIR}/cache", f"log_dir={DLNA_DIR}", "log_level=general,artwork,database,inotify,scanner,metadata,http,ssdp,tivo=warn",
                 "inotify=yes", "album_art_names=Cover.jpg/cover.jpg/Folder.jpg/folder.jpg/AlbumArt.jpg",
                 "strict_dlna=no", "enable_subtitles=yes", "root_container=B", "notify_interval=300"]
        for f in c["folders"]:
            path = os.path.join(self.app.pools.mountpoint({"id": f["pool"]}), f["path"])
            lines.append(f"media_dir={f['type'] + ',' if f['type'] else ''}{path}")
        with open(os.path.join(DLNA_DIR, "minidlna.conf"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        cmd = ["minidlnad", "-S", "-f", os.path.join(DLNA_DIR, "minidlna.conf"), "-P", "/run/minidlna.pid"]
        if rescan:
            cmd.append("-R")
        self.proc.start(cmd)

    def status(self):
        c = self.cfg()
        names = {p["id"]: p["name"] for p in self.settings.data["pools"]}
        return {"config": c, "available": self.available(), "running": self.proc.running(), "error": self.proc.error,
                "folders": [dict(f, pool_name=names.get(f["pool"], f["pool"]), type_text=MEDIA_TYPES[f["type"]])
                            for f in c["folders"]], "types": MEDIA_TYPES}


class Nfs:
    def __init__(self, app):
        self.app = app
        self.settings = app.settings
        self.proc = Proc("NFS-Server")

    @staticmethod
    def available():
        return bool(shutil.which("unfsd"))

    def cfg(self):
        c = {"enabled": False, "network": "", "shares": {}}
        c.update(self.settings.data.get("nfs") or {})
        return c

    def default_network(self):
        try:
            ips = sorted(self.app.smb.own_ips())
            for ip in ips:
                if ip.count(".") == 3 and not ip.startswith(("127.", "172.30.", "172.17.")):
                    return ".".join(ip.split(".")[:3]) + ".0/24"
        except Exception:  # noqa: BLE001
            pass
        return "192.168.1.0/24"

    def set_cfg(self, body):
        net = (body.get("network") or "").strip()
        import ipaddress  # noqa: PLC0415
        try:
            for n in net.split():
                ipaddress.ip_network(n, strict=False)
        except ValueError:
            raise ValueError("Ungültiges Netzwerk, z. B. 192.168.1.0/24") from None
        shares = {k: v for k, v in (body.get("shares") or {}).items() if v in ("ro", "rw")}
        with self.settings.lock:
            self.settings.data["nfs"] = {"enabled": bool(body.get("enabled")), "network": net, "shares": shares}
            self.settings.save()
        self.apply()
        return self.status()

    def exports(self):
        c = self.cfg()
        nets = (c["network"] or self.default_network()).split()
        out = []
        for s in self.app.smb.shares():
            mode = c["shares"].get(s["id"])
            if not mode or not s.get("enabled", True):
                continue
            if mode == "rw" and self.app.options.get("read_only"):
                mode = "ro"
            path = self.app.smb.share_path(s)
            out.append({"share": s["name"], "path": path, "mode": mode,
                        "line": path.replace(" ", "\\040") + " " + " ".join(f"{n}({mode},insecure,no_root_squash)" for n in nets)})
        return out

    def apply(self):
        c = self.cfg()
        ex = self.exports()
        if not c["enabled"] or not ex or not self.available():
            self.proc.stop()
            return
        os.makedirs(NFS_DIR, exist_ok=True)
        path = os.path.join(NFS_DIR, "exports")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(e["line"] for e in ex) + "\n")
        # ohne Portmapper: feste Ports 2049, Einbinden mit -o port=2049,mountport=2049
        self.proc.start(["unfsd", "-d", "-p", "-t", "-n", "2049", "-m", "2049", "-e", path])

    def status(self):
        c = self.cfg()
        host = self.app.smb.server_name()
        ex = self.exports()
        return {"config": c, "available": self.available(), "running": self.proc.running(), "error": self.proc.error,
                "default_network": self.default_network(),
                "exports": [{"share": e["share"], "mode": e["mode"],
                             "mount": f"sudo mount -t nfs -o vers=3,proto=tcp,port=2049,mountport=2049,nolock "
                                      f"{host}:{e['path']} /mnt/{e['share']}"} for e in ex]}
