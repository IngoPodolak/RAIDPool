"""Externe Sicherung mit restic: verschlüsselt, mit Versionen, auf USB-Platte, anderen Pool, SFTP, S3 oder Cloud (rclone)."""
import datetime as dt
import json
import logging
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid as uuidlib

from . import config

log = logging.getLogger("nas")

RCLONE_CONF = config.DATA_DIR + "/rclone.conf"
SSH_DIR = config.DATA_DIR + "/ssh"
CACHE_DIR = config.DATA_DIR + "/restic-cache"
RESTORE_DIR = "Wiederhergestellt"

DEST_TYPES = ("disk", "pool", "sftp", "s3", "rest", "rclone")
CLOUD = {"onedrive": "OneDrive", "drive": "Google Drive", "dropbox": "Dropbox", "pcloud": "pCloud", "box": "Box"}
KEEP_DEFAULT = {"daily": 7, "weekly": 4, "monthly": 12, "yearly": 3}
DEFAULT_EXCLUDES = [".nas-recycle", ".nas-trash", ".raidpool", ".raidpool-versions", "$RECYCLE.BIN", "System Volume Information",
                    "Thumbs.db", ".DS_Store", "*.tmp", "~$*"]


def _bin(name):
    return shutil.which(name)


class BackupManager:
    def __init__(self, app):
        self.app = app
        self.settings = app.settings
        self.lock = threading.RLock()
        self.running = None          # {"job": id, "kind": ..., ...}
        self.proc = None
        self.queue = []
        self.auth = None             # laufende Cloud-Anmeldung (rclone authorize)
        self.stop_evt = threading.Event()

    # ------------------------------------------------------------ Einstellungen
    def jobs(self):
        return self.settings.data.setdefault("backup_jobs", [])

    def job(self, jid):
        for j in self.jobs():
            if j["id"] == jid:
                return j
        raise ValueError("Sicherung nicht gefunden")

    @staticmethod
    def available():
        return {"restic": bool(_bin("restic")), "rclone": bool(_bin("rclone")), "ssh": bool(_bin("ssh"))}

    def save_job(self, body):
        name = (body.get("name") or "").strip()[:60]
        if not name:
            raise ValueError("Bitte einen Namen angeben")
        sources = []
        for s in body.get("sources") or []:
            pool = self.settings.pool(s.get("pool"))
            if not pool:
                raise ValueError("Pool nicht gefunden")
            path = (s.get("path") or "").strip("/")
            if ".." in path.split("/"):
                raise ValueError("Ungültiger Pfad")
            sources.append({"pool": pool["id"], "path": path})
        if not sources:
            raise ValueError("Bitte mindestens einen Ordner zum Sichern auswählen")
        dest = dict(body.get("dest") or {})
        if dest.get("type") not in DEST_TYPES:
            raise ValueError("Bitte ein Ziel auswählen")
        sched = body.get("schedule") or {}
        keep = {k: max(0, int((body.get("keep") or {}).get(k, v))) for k, v in KEEP_DEFAULT.items()}
        with self.settings.lock:
            jid = body.get("id")
            if jid:
                cur = self.job(jid)
                if dest.get("type") == cur["dest"].get("type"):
                    for k in ("secret", "password"):          # leere Geheimnisse = unverändert
                        if not dest.get(k) and cur["dest"].get(k):
                            dest[k] = cur["dest"][k]
                if self._repo(dest) != self._repo(cur["dest"]):
                    cur["initialized"] = False
            else:
                cur = {"id": uuidlib.uuid4().hex[:10], "password": body.get("password") or self.new_password(),
                       "created": int(time.time()), "initialized": False, "last": None, "history": []}
                self.jobs().append(cur)
            cur.update(name=name, sources=sources, dest=dest, keep=keep,
                       enabled=bool(body.get("enabled", True)),
                       schedule={"mode": sched.get("mode", "daily"), "time": sched.get("time", "01:30"),
                                 "days": [int(d) for d in sched.get("days", list(range(7)))]},
                       excludes=[x.strip() for x in (body.get("excludes") or []) if x.strip()][:100],
                       include_settings=bool(body.get("include_settings", True)),
                       check_monthly=bool(body.get("check_monthly", True)))
            self.settings.save()
        return self.public(cur)

    def delete_job(self, jid):
        with self.settings.lock:
            self.settings.data["backup_jobs"] = [j for j in self.jobs() if j["id"] != jid]
            self.settings.save()
        return {"ok": True}

    @staticmethod
    def new_password():
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
        return "-".join("".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(5))

    def public(self, j, with_password=False):
        out = {k: v for k, v in j.items() if k not in ("password",)}
        out["dest"] = {k: v for k, v in j["dest"].items() if k not in ("secret", "password")}
        out["dest"]["has_secret"] = bool(j["dest"].get("secret") or j["dest"].get("password"))
        out["dest_text"] = self.dest_text(j["dest"])
        out["next"] = self.next_run(j)
        if with_password:
            out["password"] = j["password"]
        return out

    def dest_text(self, d):
        t = d.get("type")
        if t == "disk":
            disk, part = self.app.disks.partition(d.get("uuid", ""))
            name = (part or {}).get("label") or (disk or {}).get("model") or d.get("uuid", "")[:8]
            return f"Platte {name}" + (f" / {d['path']}" if d.get("path") else "")
        if t == "pool":
            p = self.settings.pool(d.get("pool"))
            return f"Pool {p['name'] if p else '?'} / {d.get('path') or ''}"
        if t == "sftp":
            return f"SFTP {d.get('user')}@{d.get('host')}:{d.get('path')}"
        if t == "s3":
            return f"S3 {d.get('endpoint')}/{d.get('bucket')}/{d.get('prefix') or ''}"
        if t == "rest":
            return f"REST-Server {d.get('url')}"
        if t == "rclone":
            return f"{CLOUD.get(d.get('provider'), d.get('provider') or 'Cloud')}: {d.get('path') or 'RAIDPool'}"
        return "?"

    # ------------------------------------------------------------ restic aufrufen
    def _local_dir(self, d):
        if d["type"] == "disk":
            base = os.path.join(config.DISK_MNT, d["uuid"])
        else:
            pool = self.settings.pool(d.get("pool"))
            if not pool:
                raise ValueError("Ziel-Pool nicht gefunden")
            base = self.app.pools.mountpoint(pool)
        path = (d.get("path") or "RAIDPool-Sicherung").strip("/")
        if ".." in path.split("/"):
            raise ValueError("Ungültiger Zielpfad")
        return base, os.path.join(base, path)

    def _repo(self, d):
        t = d.get("type")
        if t in ("disk", "pool"):
            return self._local_dir(d)[1] if (d.get("uuid") or d.get("pool")) else None
        if t == "sftp":
            port = int(d.get("port") or 22)
            path = d.get("path") or "raidpool"
            return f"sftp://{d.get('user')}@{d.get('host')}:{port}/{path.lstrip('/')}" if port != 22 else \
                f"sftp:{d.get('user')}@{d.get('host')}:{path}"
        if t == "s3":
            ep = (d.get("endpoint") or "s3.amazonaws.com").replace("https://", "").rstrip("/")
            return f"s3:https://{ep}/{d.get('bucket')}/{(d.get('prefix') or 'raidpool').strip('/')}"
        if t == "rest":
            return "rest:" + (d.get("url") or "")
        if t == "rclone":
            return f"rclone:{d.get('remote')}:{(d.get('path') or 'RAIDPool').strip('/')}"
        return None

    def _env(self, j, pwfile):
        d = j["dest"]
        env = dict(os.environ, RESTIC_REPOSITORY=self._repo(d) or "", RESTIC_PASSWORD_FILE=pwfile,
                   RESTIC_CACHE_DIR=CACHE_DIR, RESTIC_PROGRESS_FPS="0.5", RCLONE_CONFIG=RCLONE_CONF,
                   HOME=config.DATA_DIR)
        opts = []
        if d["type"] == "s3":
            env.update(AWS_ACCESS_KEY_ID=d.get("key_id", ""), AWS_SECRET_ACCESS_KEY=d.get("secret", ""))
            if d.get("region"):
                env["AWS_DEFAULT_REGION"] = d["region"]
        if d["type"] == "rest" and d.get("user"):
            env.update(RESTIC_REST_USERNAME=d.get("user", ""), RESTIC_REST_PASSWORD=d.get("password", ""))
        if d["type"] == "sftp":
            key = os.path.join(SSH_DIR, "id_ed25519")
            kh = os.path.join(SSH_DIR, "known_hosts")
            opts = ["-o", f"sftp.command=ssh {d.get('user')}@{d.get('host')} -p {int(d.get('port') or 22)} "
                          f"-i {key} -o UserKnownHostsFile={kh} -o StrictHostKeyChecking=accept-new "
                          f"-o BatchMode=yes -s sftp"]
        return env, opts

    def _cmd(self, j, args, on_line=None, timeout=None):
        """restic mit den Zugangsdaten der Sicherung ausführen. Gibt (code, stdout, stderr) zurück."""
        if not _bin("restic"):
            raise RuntimeError("restic ist in dieser Installation nicht verfügbar")
        os.makedirs(CACHE_DIR, exist_ok=True)
        fd, pwfile = tempfile.mkstemp(prefix="rp-", dir=config.DATA_DIR)
        try:
            with os.fdopen(fd, "w") as fh:
                fh.write(j["password"])
            os.chmod(pwfile, 0o600)
            env, opts = self._env(j, pwfile)
            cmd = ["restic"] + opts + args
            proc = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                    bufsize=1, start_new_session=True)
            with self.lock:
                self.proc = proc
            err_lines = []
            t = threading.Thread(target=lambda: err_lines.extend(proc.stderr), daemon=True)
            t.start()
            out = []
            deadline = time.time() + timeout if timeout else None
            for line in proc.stdout:
                if on_line:
                    try:
                        on_line(line)
                    except Exception:  # noqa: BLE001
                        pass
                else:
                    out.append(line)
                if deadline and time.time() > deadline:
                    proc.kill()
            proc.wait()
            t.join(5)
            return proc.returncode, "".join(out), "".join(err_lines)
        finally:
            with self.lock:
                self.proc = None
            try:
                os.remove(pwfile)
            except OSError:
                pass

    @staticmethod
    def _err(stderr):
        lines = [x for x in (stderr or "").strip().splitlines() if x.strip()]
        msg = lines[-1] if lines else "unbekannter Fehler"
        if "wrong password" in stderr:
            return "Falsches Passwort für dieses Sicherungsziel"
        if "Permission denied" in stderr:
            return "Zugriff verweigert – Zugangsdaten bzw. SSH-Schlüssel prüfen"
        if "no such host" in stderr or "Name or service not known" in stderr:
            return "Server nicht gefunden – Adresse prüfen"
        return msg[-300:]

    def _prepare(self, j):
        d = j["dest"]
        if d["type"] in ("disk", "pool"):
            base, repo = self._local_dir(d)
            if d["type"] == "disk" and not os.path.ismount(base) and not config.DEV:
                try:
                    self.app.disks.refresh()
                    self.app.disks.mount(d["uuid"], read_only=False)
                except Exception as err:  # noqa: BLE001
                    raise RuntimeError(f"Ziel-Platte ist nicht angeschlossen ({err})") from None
            if not os.path.isdir(base):
                raise RuntimeError("Ziel ist nicht erreichbar")
            os.makedirs(repo, exist_ok=True)
        if not j.get("initialized"):
            code, _, err = self._cmd(j, ["cat", "config"], timeout=120)
            if code != 0:
                if "wrong password" in err:
                    raise RuntimeError("Am Ziel liegt schon eine Sicherung mit anderem Passwort")
                code, _, err = self._cmd(j, ["init"], timeout=300)
                if code != 0:
                    raise RuntimeError("Sicherungsziel anlegen fehlgeschlagen: " + self._err(err))
            with self.settings.lock:
                j["initialized"] = True
                self.settings.save()

    def _paths(self, j):
        paths = []
        for s in j["sources"]:
            pool = self.settings.pool(s["pool"])
            if not pool or not self.app.pools.is_mounted(pool):
                raise RuntimeError(f"Pool {s['pool']} ist nicht eingehängt")
            p = os.path.join(self.app.pools.mountpoint(pool), s["path"])
            if not os.path.exists(p):
                raise RuntimeError(f"Ordner fehlt: {s['path'] or pool['name']}")
            paths.append(p)
        if j.get("include_settings", True):
            paths.append(config.CONFIG_DIR)
        return paths

    # ------------------------------------------------------------ Ausführen
    def run_now(self, jid, kind="backup", **kw):
        self.job(jid)
        with self.lock:
            if self.running and self.running["job"] == jid:
                raise ValueError("Diese Sicherung läuft bereits")
            if any(q[0] == jid and q[1] == kind for q in self.queue):
                return {"queued": True}
            self.queue.append((jid, kind, kw))
            if not self.running:
                threading.Thread(target=self._worker, daemon=True, name="backup").start()
                self.running = {"job": None, "kind": "warten"}
        return {"ok": True}

    def cancel(self):
        with self.lock:
            self.queue.clear()
            if self.proc:
                try:
                    self.proc.terminate()
                except OSError:
                    pass
            if self.running:
                self.running["cancelled"] = True
        return {"ok": True}

    def _worker(self):
        from .dupes import lower_priority  # noqa: PLC0415
        lower_priority()
        while True:
            with self.lock:
                if not self.queue:
                    self.running = None
                    return
                jid, kind, kw = self.queue.pop(0)
            try:
                j = self.job(jid)
            except ValueError:
                continue
            self.running = {"job": jid, "name": j["name"], "kind": kind, "started": int(time.time()),
                            "percent": 0, "bytes_done": 0, "total_bytes": 0, "files_done": 0, "eta": None,
                            "phase": "Vorbereiten"}
            res = {"t": int(time.time()), "kind": kind}
            try:
                if kind == "backup":
                    res.update(self._do_backup(j))
                elif kind == "check":
                    res.update(self._do_check(j))
                elif kind == "restore":
                    res.update(self._do_restore(j, **kw))
                res["ok"] = not self.running.get("cancelled")
                if self.running.get("cancelled"):
                    res["error"] = "abgebrochen"
            except Exception as err:  # noqa: BLE001
                log.warning("Sicherung %s (%s): %s", j["name"], kind, err)
                res.update(ok=False, error=str(err))
            res["duration"] = int(time.time()) - res["t"]
            with self.settings.lock:
                j.setdefault("history", []).insert(0, res)
                del j["history"][30:]
                if kind == "backup":
                    j["last"] = res
                if kind == "check":
                    j["last_check"] = res
                self.settings.save()
            if not res["ok"] and res.get("error") != "abgebrochen":
                self._notify(j, kind, res["error"])

    def _notify(self, j, kind, error):
        what = {"backup": "Sicherung", "check": "Prüfung der Sicherung", "restore": "Wiederherstellung"}[kind]
        try:
            self.app.health.notify(f"{what} „{j['name']}“ fehlgeschlagen", error, f"backup_{j['id']}")
        except Exception:  # noqa: BLE001
            log.exception("Meldung Sicherung")

    def _do_backup(self, j):
        self._prepare(j)
        paths = self._paths(j)
        excl = list(DEFAULT_EXCLUDES) + list(j.get("excludes") or [])
        if j["dest"]["type"] in ("disk", "pool"):
            excl.append(self._local_dir(j["dest"])[1])      # Sicherung nicht in sich selbst sichern
        fd, exfile = tempfile.mkstemp(prefix="rp-ex-", dir=config.DATA_DIR, text=True)
        with os.fdopen(fd, "w") as fh:
            fh.write("\n".join(excl) + "\n")
        summary = {}
        r = self.running
        r["phase"] = "Sichern"

        def line(s):
            try:
                m = json.loads(s)
            except ValueError:
                return
            if m.get("message_type") == "status":
                r.update(percent=round(100 * (m.get("percent_done") or 0), 1), bytes_done=m.get("bytes_done", 0),
                         total_bytes=m.get("total_bytes", 0), files_done=m.get("files_done", 0),
                         total_files=m.get("total_files", 0), eta=m.get("seconds_remaining"),
                         current=(m.get("current_files") or [None])[0])
            elif m.get("message_type") == "summary":
                summary.update(m)
        try:
            code, _, err = self._cmd(j, ["backup", "--json", "--host", "raidpool", "--tag", "raidpool",
                                         "--exclude-file", exfile, "--exclude-caches"]
                                     + paths, on_line=line)
        finally:
            os.remove(exfile)
        if code not in (0, 3):           # 3 = einige Dateien nicht lesbar, Sicherung trotzdem angelegt
            raise RuntimeError(self._err(err))
        out = {"snapshot": summary.get("snapshot_id", "")[:8], "files_new": summary.get("files_new"),
               "files_changed": summary.get("files_changed"), "files": summary.get("total_files_processed"),
               "bytes": summary.get("total_bytes_processed"), "added": summary.get("data_added")}
        if code == 3:
            out["warning"] = "Einige Dateien konnten nicht gelesen werden"
        r["phase"] = "Alte Versionen aufräumen"
        k = j.get("keep") or KEEP_DEFAULT
        args = ["forget", "--prune", "--host", "raidpool", "--tag", "raidpool"]
        for name in ("daily", "weekly", "monthly", "yearly"):
            if int(k.get(name, 0)):
                args += [f"--keep-{name}", str(int(k[name]))]
        if len(args) > 6:
            code, _, err = self._cmd(j, args)
            if code != 0:
                out["warning"] = "Aufräumen fehlgeschlagen: " + self._err(err)
        if j.get("check_monthly", True) and time.time() - ((j.get("last_check") or {}).get("t") or 0) > 30 * 86400:
            try:
                out["check"] = self._do_check(j).get("result")
            except Exception as err:  # noqa: BLE001
                out["warning"] = f"Prüfung: {err}"
        out["stats"] = self._stats(j)
        return out

    def _do_check(self, j):
        self.running["phase"] = "Sicherung prüfen (Stichprobe 5 %)"
        code, _, err = self._cmd(j, ["check", "--read-data-subset=5%"])
        if code != 0:
            raise RuntimeError("Sicherung beschädigt oder unvollständig: " + self._err(err))
        return {"result": "ok"}

    def _stats(self, j):
        code, out, _ = self._cmd(j, ["stats", "--json", "--mode", "raw-data"], timeout=600)
        try:
            s = json.loads(out) if code == 0 else {}
        except ValueError:
            s = {}
        return {"stored": s.get("total_size"), "uncompressed": s.get("total_uncompressed_size"),
                "snapshots": s.get("snapshots_count")}

    # ------------------------------------------------------------ Versionen ansehen / wiederherstellen
    def snapshots(self, jid):
        j = self.job(jid)
        self._prepare(j)
        code, out, err = self._cmd(j, ["snapshots", "--json", "--host", "raidpool"], timeout=300)
        if code != 0:
            raise RuntimeError(self._err(err))
        snaps = json.loads(out or "[]") or []
        res = [{"id": s["short_id"], "time": s["time"], "paths": s.get("paths", []),
                "summary": s.get("summary")} for s in snaps]
        res.sort(key=lambda s: s["time"], reverse=True)
        return {"snapshots": res, "roots": self._roots(j)}

    def _roots(self, j):
        out = []
        for s in j["sources"]:
            pool = self.settings.pool(s["pool"])
            if pool:
                out.append({"label": f"{pool['name']}/{s['path']}".rstrip("/"),
                            "path": os.path.join(self.app.pools.mountpoint(pool), s["path"]).rstrip("/")})
        if j.get("include_settings", True):
            out.append({"label": "RAIDPool-Einstellungen", "path": config.CONFIG_DIR})
        return out

    def ls(self, jid, snap, path):
        j = self.job(jid)
        if not re.fullmatch(r"[0-9a-f]{6,64}|latest", snap or ""):
            raise ValueError("Ungültige Version")
        code, out, err = self._cmd(j, ["ls", "--json", snap, path], timeout=600)
        if code != 0:
            raise RuntimeError(self._err(err))
        items = []
        for line in out.splitlines():
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if m.get("struct_type") != "node" or m.get("path") == path:
                continue
            if os.path.dirname(m["path"].rstrip("/")) != path.rstrip("/"):
                continue
            items.append({"name": m["name"], "path": m["path"], "dir": m.get("type") == "dir",
                          "size": m.get("size"), "mtime": m.get("mtime")})
        items.sort(key=lambda x: (not x["dir"], x["name"].lower()))
        return {"path": path, "items": items}

    def restore(self, jid, snap, paths, mode="folder"):
        if self.app.options.get("read_only"):
            raise ValueError("Schreibschutz (read_only) ist aktiv")
        if not re.fullmatch(r"[0-9a-f]{6,64}|latest", snap or ""):
            raise ValueError("Ungültige Version")
        j = self.job(jid)
        roots = [r["path"] for r in self._roots(j)]
        clean = []
        for p in paths or []:
            p = os.path.normpath("/" + p.lstrip("/"))
            if not any(p == r or p.startswith(r + "/") for r in roots):
                raise ValueError("Pfad gehört nicht zu dieser Sicherung")
            clean.append(p)
        if not clean:
            raise ValueError("Bitte auswählen, was wiederhergestellt werden soll")
        return self.run_now(jid, "restore", snap=snap, paths=clean, mode=mode)

    def _do_restore(self, j, snap, paths, mode):
        self.running["phase"] = "Wiederherstellen"
        if mode == "original":
            target = "/"
        else:
            first = j["sources"][0]
            pool = self.settings.pool(first["pool"])
            stamp = dt.datetime.now().strftime("%Y-%m-%d %H-%M")
            target = os.path.join(self.app.pools.mountpoint(pool), RESTORE_DIR, f"{j['name']} {stamp}")
            os.makedirs(target, exist_ok=True)
        r = self.running

        def line(s):
            try:
                m = json.loads(s)
            except ValueError:
                return
            if m.get("message_type") == "status":
                r.update(percent=round(100 * (m.get("percent_done") or 0), 1), bytes_done=m.get("bytes_restored", 0),
                         total_bytes=m.get("total_bytes", 0), files_done=m.get("files_restored", 0))
        args = ["restore", "--json", snap, "--target", target]
        for p in paths:
            args += ["--include", p]
        code, _, err = self._cmd(j, args, on_line=line)
        if code != 0:
            raise RuntimeError(self._err(err))
        shown = target
        if mode != "original":
            pool_root = self.app.pools.mountpoint(self.settings.pool(j["sources"][0]["pool"]))
            shown = os.path.relpath(target, pool_root)
        return {"target": shown, "items": len(paths)}

    # ------------------------------------------------------------ Planer
    def next_run(self, j):
        s = j.get("schedule") or {}
        if not j.get("enabled") or s.get("mode") not in ("daily",):
            return None
        try:
            hh, mm = [int(x) for x in s.get("time", "01:30").split(":")]
        except ValueError:
            return None
        now = dt.datetime.now()
        for add in range(8):
            d = (now + dt.timedelta(days=add)).replace(hour=hh, minute=mm, second=0, microsecond=0)
            if d > now and d.weekday() in (s.get("days") or list(range(7))):
                return int(d.timestamp())
        return None

    def loop(self, stop):
        last = {}
        present = {}
        while not stop.wait(30):
            now = dt.datetime.now()
            hm, day = now.strftime("%H:%M"), now.strftime("%Y-%m-%d")
            for j in list(self.jobs()):
                if not j.get("enabled"):
                    continue
                s = j.get("schedule") or {}
                try:
                    if s.get("mode") == "daily" and hm == s.get("time") and now.weekday() in (s.get("days") or range(7)) \
                            and last.get(j["id"]) != day:
                        last[j["id"]] = day
                        self.run_now(j["id"])
                    elif s.get("mode") == "connect" and j["dest"].get("type") == "disk":
                        # USB-Platte: sichern, sobald sie angeschlossen wird (höchstens einmal am Tag)
                        disk, part = self.app.disks.partition(j["dest"].get("uuid", ""))
                        here = bool(part)
                        if here and not present.get(j["id"]) and \
                                (time.time() - ((j.get("last") or {}).get("t") or 0)) > 20 * 3600:
                            self.run_now(j["id"])
                        present[j["id"]] = here
                except ValueError:
                    pass

    # ------------------------------------------------------------ Ziele zur Auswahl
    def dest_candidates(self):
        self.app.disks.refresh()
        used = {m["uuid"] for p in self.settings.data["pools"] for m in p["members"]}
        disks = []
        for d in self.app.disks.disks:
            if d.get("system"):
                continue
            for pt in d["partitions"]:
                if pt["uuid"] in used or pt.get("fstype") in ("", "linux_raid_member", "swap"):
                    continue
                disks.append({"uuid": pt["uuid"], "label": pt.get("label") or d.get("model") or pt["uuid"][:8],
                              "model": d.get("model"), "size": pt.get("size"), "usage": pt.get("usage"),
                              "mounted": bool(pt.get("mountpoint")), "transport": d.get("transport")})
        pools = [{"id": p["id"], "name": p["name"]} for p in self.settings.data["pools"]]
        return {"disks": disks, "pools": pools, "available": self.available(), "clouds": CLOUD,
                "ssh_key": self.ssh_public_key(create=False)}

    # ------------------------------------------------------------ SSH-Schlüssel für SFTP
    def ssh_public_key(self, create=True):
        key = os.path.join(SSH_DIR, "id_ed25519")
        if not os.path.exists(key):
            if not create or not _bin("ssh-keygen"):
                return None
            os.makedirs(SSH_DIR, mode=0o700, exist_ok=True)
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "raidpool", "-f", key],
                           check=True, timeout=30)
        try:
            with open(key + ".pub", encoding="utf-8") as fh:
                return fh.read().strip()
        except OSError:
            return None

    # ------------------------------------------------------------ Cloud-Anmeldung über rclone
    def cloud_start(self, provider):
        if provider not in CLOUD:
            raise ValueError("Unbekannter Anbieter")
        if not _bin("rclone"):
            raise RuntimeError("rclone ist in dieser Installation nicht verfügbar")
        self.cloud_cancel()
        proc = subprocess.Popen(["rclone", "authorize", provider, "--auth-no-open-browser"], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, bufsize=1, start_new_session=True,
                                env=dict(os.environ, HOME=config.DATA_DIR))
        st = {"proc": proc, "provider": provider, "url": None, "token": None, "lines": [], "started": time.time()}
        self.auth = st

        def reader():
            for line in proc.stdout:
                st["lines"].append(line)
                m = re.search(r"(http://127\.0\.0\.1:53682/auth\?state=\S+)", line)
                if m:
                    st["url"] = m.group(1)
                if "--->" in line:
                    st["collect"] = True
                    continue
                if "<---" in line:
                    st["collect"] = False
                    continue
                if st.get("collect"):
                    st["token"] = (st.get("token") or "") + line.strip()
        threading.Thread(target=reader, daemon=True).start()
        for _ in range(100):
            if st["url"]:
                break
            time.sleep(0.1)
        if not st["url"]:
            raise RuntimeError("Anmeldung konnte nicht gestartet werden")
        # Der lokale rclone-Server leitet sofort zum Anbieter weiter – die Ziel-Adresse direkt weitergeben,
        # damit der Browser des Nutzers nicht 127.0.0.1 aufrufen muss
        try:
            class NoRedirect(urllib.request.HTTPRedirectHandler):
                def redirect_request(self, *a, **k):
                    return None
            opener = urllib.request.build_opener(NoRedirect)
            try:
                opener.open(st["url"], timeout=10)
            except urllib.error.HTTPError as e:
                if e.headers.get("Location"):
                    st["login_url"] = e.headers["Location"]
        except Exception:  # noqa: BLE001
            pass
        return {"login_url": st.get("login_url") or st["url"]}

    def cloud_finish(self, pasted, name=None):
        st = self.auth
        if not st:
            raise ValueError("Bitte die Anmeldung zuerst starten")
        m = re.search(r"[?&]code=[^&\s]+", pasted or "")
        if not m:
            raise ValueError("In der eingefügten Adresse fehlt der Anmelde-Code – bitte die komplette Adresse "
                             "aus der Adresszeile kopieren")
        q = pasted[pasted.index("?"):].split()[0] if "?" in pasted else ""
        try:
            urllib.request.urlopen("http://127.0.0.1:53682/" + q, timeout=30).read()
        except Exception as err:  # noqa: BLE001
            raise RuntimeError(f"Anmeldung nicht abgeschlossen: {err}") from None
        for _ in range(150):
            if st.get("token") and st.get("collect") is False:
                break
            time.sleep(0.2)
        token = st.get("token")
        if not token:
            raise RuntimeError("Kein Zugangsschlüssel erhalten: " + "".join(st["lines"][-3:])[-300:])
        remote = re.sub(r"[^a-z0-9]", "", (name or st["provider"]).lower())[:20] or st["provider"]
        remote = f"rp{remote}{secrets.token_hex(2)}"
        args = ["rclone", "config", "create", remote, st["provider"], "token", token, "--non-interactive"]
        if st["provider"] == "onedrive":
            args += ["config_type", "onedrive"]
        r = subprocess.run(args, capture_output=True, text=True, timeout=120,
                           env=dict(os.environ, RCLONE_CONFIG=RCLONE_CONF, HOME=config.DATA_DIR))
        self.cloud_cancel()
        if r.returncode != 0:
            raise RuntimeError("Cloud-Verbindung speichern fehlgeschlagen: " + (r.stderr or r.stdout)[-300:])
        os.chmod(RCLONE_CONF, 0o600)
        return {"remote": remote, "provider": st["provider"]}

    def cloud_cancel(self):
        st, self.auth = self.auth, None
        if st and st["proc"].poll() is None:
            try:
                st["proc"].kill()
            except OSError:
                pass
        return {"ok": True}

    def test_dest(self, body):
        """Verbindung prüfen, ohne zu speichern."""
        j = {"id": "test", "name": "Test", "dest": dict(body.get("dest") or {}), "password": "x" * 20}
        if body.get("id"):
            cur = self.job(body["id"])
            for k in ("secret", "password"):
                if not j["dest"].get(k) and cur["dest"].get(k):
                    j["dest"][k] = cur["dest"][k]
            j["password"] = cur["password"]
        if j["dest"].get("type") in ("disk", "pool"):
            base, repo = self._local_dir(j["dest"])
            if j["dest"]["type"] == "disk" and not os.path.ismount(base) and not config.DEV:
                return {"ok": False, "message": "Platte ist nicht eingebunden – wird beim Sichern automatisch eingebunden"}
            st = os.statvfs(base)
            return {"ok": True, "message": f"Erreichbar, {st.f_bavail * st.f_frsize / 1e9:.0f} GB frei"}
        code, _, err = self._cmd(j, ["cat", "config"], timeout=60)
        if code == 0 or "wrong password" in err:
            return {"ok": True, "message": "Erreichbar – dort liegt bereits eine Sicherung"
                    + (" (anderes Passwort!)" if code else "")}
        if "does not exist" in err or "Is there a repository" in err or "unable to open config file" in err:
            return {"ok": True, "message": "Erreichbar – Sicherung wird beim ersten Lauf angelegt"}
        return {"ok": False, "message": self._err(err)}

    # ------------------------------------------------------------ Anzeige
    def status(self):
        r = dict(self.running) if self.running else None
        return {"jobs": [self.public(j) for j in self.jobs()], "running": r,
                "queue": [{"job": q[0], "kind": q[1]} for q in self.queue], "available": self.available(),
                "read_only": bool(self.app.options.get("read_only"))}

    def password(self, jid):
        return {"password": self.job(jid)["password"]}
