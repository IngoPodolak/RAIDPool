"""Cloud-Konten (OneDrive, Google Drive, Dropbox …) direkt auf dem Server – über rclone.

Jedes Konto wird als Ort im Dateimanager eingehängt (rclone mount mit Zwischenspeicher, lädt nur, was geöffnet wird),
dazu Aufträge: Cloud → RAIDPool (z. B. tägliche Kopie von OneDrive) oder RAIDPool → Cloud.
Die Anmeldung nutzt denselben rclone-Weg wie die Cloud-Sicherung; die Windows-App fängt die Rückleitung
der Anmeldeseite automatisch ab, im Browser fügt man die Adresse ein."""

import json
import logging
import os
import re
import secrets
import shutil
import signal
import subprocess
import threading
import time

from . import config

log = logging.getLogger("nas.cloud")

RCLONE_CONF = config.DATA_DIR + "/rclone.conf"
MOUNT_BASE = config.ROOT + "/mnt/nas/cloud"
CACHE_BASE = config.DATA_DIR + "/cloud-cache"
LOG_DIR = config.DATA_DIR + "/cloud-logs"
PROVIDERS = {"onedrive": "OneDrive", "drive": "Google Drive", "dropbox": "Dropbox", "pcloud": "pCloud", "box": "Box"}
SCHEDULES = ("manual", "hourly", "daily", "weekly")
EXCLUDES = ["Thumbs.db", ".DS_Store", "desktop.ini", "~$*", "*.tmp", ".nas-recycle/**", ".nas-trash/**",
            ".raidpool*/**", "$RECYCLE.BIN/**", "System Volume Information/**"]
TRASH = ".raidpool-cloud-alt"   # bei „Spiegeln“: Gelöschtes/Überschriebenes landet hier statt endgültig weg


def _env():
    return dict(os.environ, RCLONE_CONFIG=RCLONE_CONF, HOME=config.DATA_DIR)


def _bin():
    return shutil.which("rclone")


class Cloud:
    def __init__(self, app):
        self.app = app
        self.settings = app.settings
        self.mounts = {}        # id → Popen
        self.errors = {}        # id → letzte Fehlermeldung
        self.about = {}         # id → (Zeit, {total, used, free})
        self.running = {}       # Auftrags-ID → Zustand
        self.lock = threading.Lock()
        self.wake = threading.Event()
        from .mirror import Mirrors  # noqa: PLC0415
        self.mirrors = Mirrors(self)

    @staticmethod
    def env():
        return _env()

    # ---------------------------------------------------------------- Einstellungen
    def data(self):
        d = self.settings.data.setdefault("cloud", {})
        d.setdefault("accounts", [])
        d.setdefault("tasks", [])
        d.setdefault("cache_gb", 5)
        d.setdefault("mirrors", [])
        d.setdefault("icons", {})
        return d

    def account(self, aid):
        for a in self.data()["accounts"]:
            if a["id"] == aid:
                return a
        raise ValueError("Cloud-Konto nicht gefunden")

    def mountpoint(self, a):
        return os.path.join(MOUNT_BASE, a["id"])

    def is_mounted(self, a):
        mp = self.mountpoint(a)
        if config.DEV:
            return os.path.isdir(mp)
        return os.path.ismount(mp)

    # ---------------------------------------------------------------- Konten
    def login_start(self, provider):
        if provider not in PROVIDERS:
            raise ValueError("Unbekannter Anbieter")
        return self.app.backup.cloud_start(provider)

    def login_finish(self, url, name=None):
        r = self.app.backup.cloud_finish(url, name)
        prov = r["provider"]
        a = {"id": secrets.token_hex(4), "remote": r["remote"], "provider": prov,
             "name": (name or "").strip()[:40] or PROVIDERS.get(prov, prov), "mount": True, "created": int(time.time())}
        with self.settings.lock:
            self.data()["accounts"].append(a)
            self.settings.save()
        log.info("Cloud-Konto „%s“ (%s) verbunden", a["name"], prov)
        self.wake.set()
        return {"ok": True, "account": a}

    def relogin(self, aid, url):
        """Abgelaufene Anmeldung erneuern: neuen Schlüssel holen, altes Konto behält ID, Name und Aufträge."""
        a = self.account(aid)
        r = self.app.backup.cloud_finish(url, a["name"])
        old = a["remote"]
        self._unmount(a)
        a["remote"] = r["remote"]
        with self.settings.lock:
            self.settings.save()
        subprocess.run(["rclone", "config", "delete", old], env=_env(), capture_output=True, timeout=30, check=False)
        self.errors.pop(aid, None)
        self.wake.set()
        return {"ok": True}

    def update(self, aid, values):
        a = self.account(aid)
        with self.settings.lock:
            if "name" in values and str(values["name"]).strip():
                a["name"] = str(values["name"]).strip()[:40]
            if "mount" in values:
                a["mount"] = bool(values["mount"])
            self.settings.save()
        if not a["mount"]:
            self._unmount(a)
        self.wake.set()
        return {"ok": True}

    def remove(self, aid):
        a = self.account(aid)
        self._unmount(a)
        with self.settings.lock:
            d = self.data()
            d["accounts"] = [x for x in d["accounts"] if x["id"] != aid]
            d["tasks"] = [t for t in d["tasks"] if t["account"] != aid]
            self.settings.save()
        self.mirrors.account_removed(aid)
        if _bin():
            subprocess.run(["rclone", "config", "delete", a["remote"]], env=_env(), capture_output=True, timeout=30, check=False)
        shutil.rmtree(os.path.join(CACHE_BASE, aid), ignore_errors=True)
        log.info("Cloud-Konto „%s“ entfernt", a["name"])
        return {"ok": True}

    def set_icon(self, provider, data):
        """Eigenes Symbol je Dienst (z. B. das offizielle Icon) – als Daten-URL (SVG/PNG, max. 200 KB)."""
        if provider not in PROVIDERS:
            raise ValueError("Unbekannter Anbieter")
        if data and (not re.match(r"^data:image/(svg\+xml|png|webp);base64,", data) or len(data) > 280_000):
            raise ValueError("Bitte ein SVG- oder PNG-Bild bis 200 KB")
        with self.settings.lock:
            icons = self.data()["icons"]
            if data:
                icons[provider] = data
            else:
                icons.pop(provider, None)
            self.settings.save()
        return {"ok": True}

    def set_cache(self, gb):
        gb = max(1, min(500, int(gb)))
        with self.settings.lock:
            self.data()["cache_gb"] = gb
            self.settings.save()
        for a in self.data()["accounts"]:   # neu einhängen, damit die Grenze gilt
            self._unmount(a)
        self.wake.set()
        return {"ok": True}

    # ---------------------------------------------------------------- Einhängen
    def _mount(self, a):
        mp = self.mountpoint(a)
        os.makedirs(mp, exist_ok=True)
        if config.DEV or not _bin():
            if not _bin() and not config.DEV:
                self.errors[a["id"]] = "rclone fehlt in dieser Installation"
            return
        os.makedirs(os.path.join(CACHE_BASE, a["id"]), exist_ok=True)
        os.makedirs(LOG_DIR, exist_ok=True)
        lf = os.path.join(LOG_DIR, a["id"] + ".log")
        try:
            if os.path.getsize(lf) > 2_000_000:
                os.replace(lf, lf + ".1")
        except OSError:
            pass
        cmd = ["rclone", "mount", a["remote"] + ":", mp,
               "--vfs-cache-mode", "full", "--vfs-cache-max-size", f"{self.data()['cache_gb']}G", "--vfs-cache-max-age", "168h",
               "--cache-dir", os.path.join(CACHE_BASE, a["id"]), "--dir-cache-time", "10m", "--poll-interval", "1m",
               "--allow-other", "--umask", "002", "--log-level", "NOTICE", "--log-file", lf]
        if a["provider"] == "onedrive":
            cmd += ["--onedrive-no-versions"]
        try:
            self.mounts[a["id"]] = subprocess.Popen(cmd, env=_env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                                    start_new_session=True)
        except OSError as err:
            self.errors[a["id"]] = str(err)
            return
        for _ in range(50):
            if os.path.ismount(mp) or self.mounts[a["id"]].poll() is not None:
                break
            time.sleep(0.2)
        if os.path.ismount(mp):
            self.errors.pop(a["id"], None)
            log.info("Cloud „%s“ eingehängt", a["name"])
        else:
            self.errors[a["id"]] = self._last_error(lf) or "Einhängen fehlgeschlagen"

    @staticmethod
    def _last_error(lf):
        try:
            with open(lf, encoding="utf-8", errors="replace") as fh:
                lines = [x for x in fh.read()[-6000:].splitlines() if "ERROR" in x or "CRITICAL" in x or "Failed" in x]
            if not lines:
                return None
            m = lines[-1]
            if "invalid_grant" in m or "token" in m.lower() and "expired" in m.lower() or "unauthenticated" in m.lower():
                return "Anmeldung abgelaufen – bitte neu anmelden"
            return re.sub(r"^\S+ \S+ (ERROR|CRITICAL) : ", "", m)[-240:]
        except OSError:
            return None

    def _unmount(self, a):
        mp = self.mountpoint(a)
        p = self.mounts.pop(a["id"], None)
        if not config.DEV:
            subprocess.run(["fusermount3", "-uz", mp], capture_output=True, timeout=20, check=False)
        if p and p.poll() is None:
            try:
                os.killpg(p.pid, signal.SIGTERM)
                p.wait(10)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    p.kill()
                except OSError:
                    pass

    def stop(self):
        for a in self.data()["accounts"]:
            self._unmount(a)

    # ---------------------------------------------------------------- Speicherplatz
    def quota(self, a):
        t, v = self.about.get(a["id"], (0, None))
        if time.time() - t < 900:
            return v
        self.about[a["id"]] = (time.time(), v)   # nicht doppelt anfragen
        if not _bin() or config.DEV:
            return v

        def run():
            try:
                r = subprocess.run(["rclone", "about", a["remote"] + ":", "--json"], env=_env(), capture_output=True,
                                   text=True, timeout=60, check=False)
                j = json.loads(r.stdout) if r.returncode == 0 else None
                if j:
                    self.about[a["id"]] = (time.time(), {"total": j.get("total"), "used": j.get("used"), "free": j.get("free")})
            except Exception:  # noqa: BLE001
                pass
        threading.Thread(target=run, daemon=True).start()
        return v

    # ---------------------------------------------------------------- Aufträge
    def _task(self, tid):
        for t in self.data()["tasks"]:
            if t["id"] == tid:
                return t
        raise ValueError("Auftrag nicht gefunden")

    def save_task(self, body):
        a = self.account(body.get("account"))
        direction = body.get("direction") if body.get("direction") in ("down", "up") else "down"
        mode = body.get("mode") if body.get("mode") in ("copy", "mirror") else "copy"
        sched = body.get("schedule") if body.get("schedule") in SCHEDULES else "daily"
        pool = self.settings.pool(body.get("pool"))
        if not pool:
            raise ValueError("Bitte einen Pool-Ordner wählen")
        tm = str(body.get("time") or "03:00")
        if not re.match(r"^\d{1,2}:\d{2}$", tm):
            raise ValueError("Uhrzeit bitte als HH:MM")
        t = {"account": a["id"], "direction": direction, "mode": mode, "schedule": sched, "time": tm,
             "remote_path": str(body.get("remote_path") or "").strip().strip("/"),
             "pool": pool["id"], "path": str(body.get("path") or "").strip().strip("/"),
             "name": str(body.get("name") or "").strip()[:60], "enabled": body.get("enabled", True) is not False}
        if not t["name"]:
            t["name"] = f"{a['name']} {'→ RAIDPool' if direction == 'down' else '← RAIDPool'}"
        with self.settings.lock:
            if body.get("id"):
                cur = self._task(body["id"])
                cur.update(t)
                t = cur
            else:
                t.update({"id": secrets.token_hex(4), "created": int(time.time()), "last": None})
                self.data()["tasks"].append(t)
            self.settings.save()
        return {"ok": True, "task": t}

    def delete_task(self, tid):
        self.cancel(tid)
        with self.settings.lock:
            d = self.data()
            d["tasks"] = [t for t in d["tasks"] if t["id"] != tid]
            self.settings.save()
        return {"ok": True}

    def _local_dir(self, t):
        pool = self.settings.pool(t["pool"])
        if not pool or not self.app.pools.is_mounted(pool):
            raise RuntimeError("Pool ist nicht eingehängt")
        base = os.path.realpath(self.app.pools.mountpoint(pool))
        full = os.path.realpath(os.path.join(base, t["path"])) if t["path"] else base
        if full != base and not full.startswith(base + os.sep):
            raise RuntimeError("Ungültiger Ordner")
        return full

    def run_now(self, tid):
        t = self._task(tid)
        if tid in self.running:
            raise ValueError("Läuft bereits")
        threading.Thread(target=self._run, args=(t,), daemon=True, name="cloud-task").start()
        return {"ok": True}

    def cancel(self, tid):
        st = self.running.get(tid)
        if st and st.get("proc") and st["proc"].poll() is None:
            st["cancelled"] = True
            try:
                os.killpg(st["proc"].pid, signal.SIGTERM)
            except OSError:
                pass
        return {"ok": True}

    def _run(self, t):
        st = {"started": time.time(), "progress": None, "line": "", "proc": None}
        self.running[t["id"]] = st
        ok, msg = False, ""
        try:
            if not _bin():
                raise RuntimeError("rclone fehlt in dieser Installation")
            a = self.account(t["account"])
            local = self._local_dir(t)
            os.makedirs(local, exist_ok=True)
            remote = f"{a['remote']}:{t['remote_path']}"
            src, dst = (remote, local) if t["direction"] == "down" else (local, remote)
            verb = "sync" if t["mode"] == "mirror" else "copy"
            cmd = ["rclone", verb, src, dst, "--stats", "3s", "--stats-one-line", "--stats-log-level", "NOTICE",
                   "--log-level", "NOTICE", "--transfers", "4", "--checkers", "8", "--fast-list"]
            for e in EXCLUDES:
                cmd += ["--exclude", e]
            if t["mode"] == "mirror":
                stamp = time.strftime("%Y-%m-%d_%H%M")
                cmd += ["--backup-dir", (os.path.join(local, TRASH, stamp) if t["direction"] == "down"
                                         else f"{remote.rstrip('/')}/{TRASH}/{stamp}"), "--exclude", TRASH + "/**"]
            if a["provider"] == "drive":
                cmd += ["--drive-skip-shortcuts", "--drive-acknowledge-abuse"]
            st["proc"] = p = subprocess.Popen(cmd, env=_env(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                              bufsize=1, start_new_session=True)
            errs = []
            for line in p.stdout:
                line = line.strip()
                m = re.search(r"Transferred:\s+(.+?),\s+(\d+)%", line)
                if m:
                    st["line"] = re.sub(r"^.*?Transferred:\s+", "", line)[:160]
                    st["progress"] = int(m.group(2))
                elif "ERROR" in line:
                    errs.append(re.sub(r"^\S+ \S+ ERROR : ", "", line)[-200:])
            p.wait()
            if st.get("cancelled"):
                msg = "Abgebrochen"
            elif p.returncode == 0:
                ok, msg = True, st["line"] or "Nichts zu tun"
            else:
                msg = (errs[-1] if errs else f"rclone-Fehler {p.returncode}")
        except Exception as err:  # noqa: BLE001
            msg = str(err)
        finally:
            self.running.pop(t["id"], None)
        with self.settings.lock:
            try:
                cur = self._task(t["id"])
                cur["last"] = {"t": int(time.time()), "ok": ok, "msg": msg[:240], "secs": int(time.time() - st["started"])}
                self.settings.save()
            except ValueError:
                pass
        (log.info if ok else log.warning)("Cloud-Auftrag „%s“: %s", t["name"], msg)
        if not ok and not st.get("cancelled"):
            try:
                self.app.health.notify(f"Cloud-Auftrag „{t['name']}“ fehlgeschlagen", msg)
            except Exception:  # noqa: BLE001
                pass

    def _due(self, t, now):
        if not t.get("enabled", True) or t["schedule"] == "manual" or t["id"] in self.running:
            return False
        last = (t.get("last") or {}).get("t") or t.get("created", 0)
        if t["schedule"] == "hourly":
            return now - last >= 3600
        hh, mm = (int(x) for x in t.get("time", "03:00").split(":"))
        lt = time.localtime(now)
        today = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, hh, mm, 0, 0, 0, -1))
        if now < today:
            return False
        if t["schedule"] == "weekly":
            return now - last >= 6.5 * 86400
        return last < today

    # ---------------------------------------------------------------- Hintergrund
    def loop(self):
        os.makedirs(MOUNT_BASE, exist_ok=True)
        while True:
            try:
                for a in list(self.data()["accounts"]):
                    if not a.get("mount", True):
                        continue
                    p = self.mounts.get(a["id"])
                    if not self.is_mounted(a) or (p and p.poll() is not None):
                        if p:
                            self._unmount(a)
                        self._mount(a)
                self.mirrors.tick()
                now = time.time()
                for t in list(self.data()["tasks"]):
                    if self._due(t, now):
                        threading.Thread(target=self._run, args=(t,), daemon=True, name="cloud-task").start()
            except Exception:  # noqa: BLE001
                log.exception("Cloud")
            self.wake.wait(60)
            self.wake.clear()

    # ---------------------------------------------------------------- Status
    def status(self):
        d = self.data()
        accs = []
        for a in d["accounts"]:
            accs.append(dict(a, provider_name=PROVIDERS.get(a["provider"], a["provider"]), mounted=self.is_mounted(a),
                             error=self.errors.get(a["id"]), quota=self.quota(a), root="cloud:" + a["id"]))
        tasks = []
        for t in d["tasks"]:
            r = self.running.get(t["id"])
            tasks.append(dict(t, running={"progress": r["progress"], "line": r["line"], "since": int(r["started"])} if r else None))
        return {"available": bool(_bin()) or config.DEV, "providers": PROVIDERS, "accounts": accs, "tasks": tasks,
                "cache_gb": d["cache_gb"], "mirrors": self.mirrors.status(), "icons": d["icons"]}

    # ---------------------------------------------------------------- für den Dateimanager
    def roots(self):
        out = []
        for a in self.data()["accounts"]:
            if not a.get("mount", True):
                continue
            q = self.quota(a) or {}
            out.append({"id": "cloud:" + a["id"], "name": a["name"], "kind": "cloud", "provider": a["provider"],
                        "mounted": self.is_mounted(a), "free": q.get("free"), "total": q.get("total"), "writable": True})
        return out

    def base(self, aid):
        a = self.account(aid)
        if not self.is_mounted(a):
            raise ValueError(self.errors.get(aid) or "Cloud ist gerade nicht eingehängt")
        return os.path.realpath(self.mountpoint(a))
