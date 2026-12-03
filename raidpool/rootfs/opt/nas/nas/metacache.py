"""Ordnerstruktur im Arbeitsspeicher halten: Durchblättern und die Dateinamen-Suche im Windows-Explorer
kommen dann meist ohne Plattenzugriff aus. Gelesen wird nur, wenn die Platte ohnehin gerade läuft."""
import logging
import os
import subprocess
import threading
import time

from . import config

log = logging.getLogger("nas")

SKIP = {".nas-recycle", ".nas-trash", ".raidpool-versions", "$RECYCLE.BIN", "System Volume Information"}
MIN_GAP = 6 * 3600          # dieselbe Platte höchstens alle 6 Stunden einlesen


class MetaCache:
    def __init__(self, app):
        self.app = app
        self.settings = app.settings
        self.state = {}          # branch -> {"t", "entries", "seconds"}
        self.pressure = None
        self.running = None

    def cfg(self):
        c = {"enabled": True}
        c.update(self.settings.data.get("metacache") or {})
        return c

    def set_cfg(self, body):
        with self.settings.lock:
            self.settings.data["metacache"] = {"enabled": bool(body.get("enabled"))}
            self.settings.save()
        self._tune()
        return self.status()

    def _tune(self):
        """Linux bevorzugt dann Ordner- und Dateiinformationen im Arbeitsspeicher (Standard 100)."""
        want = "20" if self.cfg()["enabled"] else "100"
        try:
            with open("/proc/sys/vm/vfs_cache_pressure", "w", encoding="utf-8") as fh:
                fh.write(want)
            self.pressure = int(want)
        except OSError:
            try:
                with open("/proc/sys/vm/vfs_cache_pressure", encoding="utf-8") as fh:
                    self.pressure = int(fh.read().strip())
            except OSError:
                self.pressure = None

    @staticmethod
    def awake(device):
        """Läuft die Platte gerade? hdparm -C weckt sie nicht."""
        if config.DEV:
            return True
        try:
            r = subprocess.run(["hdparm", "-C", device], capture_output=True, text=True, timeout=15)
        except Exception:  # noqa: BLE001
            return False
        out = r.stdout.lower()
        return "active" in out or "idle" in out or ("unknown" in out and r.returncode == 0)

    def _walk(self, branch):
        n, t0 = 0, time.time()
        stack = [branch]
        while stack:
            d = stack.pop()
            try:
                with os.scandir(d) as it:
                    for e in it:
                        if e.name in SKIP:
                            continue
                        try:
                            e.stat(follow_symlinks=False)
                            n += 1
                            if e.is_dir(follow_symlinks=False):
                                stack.append(e.path)
                        except OSError:
                            continue
            except OSError:
                continue
            if n % 2000 == 0:
                time.sleep(0.01)
        return n, time.time() - t0

    def run_once(self, force=False):
        if not self.cfg()["enabled"]:
            return
        for pool in list(self.settings.data["pools"]):
            if not self.app.pools.is_mounted(pool):
                continue
            for uuid, branch, ok in self.app.pools.branches(pool):
                if not ok:
                    continue
                last = (self.state.get(branch) or {}).get("t", 0)
                if not force and time.time() - last < MIN_GAP:
                    continue
                disk, _ = self.app.disks.partition(uuid)
                if disk and not disk.get("network") and not force and not self.awake(disk["path"]):
                    continue
                self.running = branch
                try:
                    n, secs = self._walk(branch)
                finally:
                    self.running = None
                self.state[branch] = {"t": int(time.time()), "entries": n, "seconds": round(secs, 1),
                                      "pool": pool["name"], "uuid": uuid}
                log.info("Ordnerstruktur von %s eingelesen: %d Einträge in %.0f s", branch, n, secs)

    def loop(self, stop):
        from .dupes import lower_priority  # noqa: PLC0415
        lower_priority()
        self._tune()
        if stop.wait(300):
            return
        while True:
            try:
                self.run_once()
            except Exception:  # noqa: BLE001
                log.exception("Ordnerstruktur einlesen")
            if stop.wait(600):
                return

    def status(self):
        label = getattr(self.app.rep, "_disk_label", lambda u: u)
        disks = [dict(v, disk=label(v["uuid"])) for v in self.state.values()]
        return {"config": self.cfg(), "pressure": self.pressure, "running": bool(self.running),
                "entries": sum(d["entries"] for d in disks), "disks": disks}
