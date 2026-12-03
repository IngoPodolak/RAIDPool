"""Gespiegelte Ordner: ein Ordner im Pool wird mit einer oder mehreren Clouds abgeglichen.

* Standard: alles liegt auf dem Server, die Clouds bekommen zusätzlich eine Kopie.
* „Nur online“: einzelne Dateien liegen nur noch in der Cloud – sie sind dann vom Abgleich ausgenommen
  (nichts wird gelöscht) und im Dateimanager als Cloud-Datei sichtbar, aber nicht für Plex/Immich/Suche.
* Abgleich alle 5 Minuten – aber nur, wenn sich im Pool etwas geändert hat (Meldung vom Dateiwächter)
  oder die Cloud-Liste anders ist. Schlafende Platten werden für die bloße Prüfung nicht geweckt.
* Von Hand angestoßen: sofort (außer es läuft gerade ein anderer Abgleich).
Je Datei merkt sich RAIDPool, in welcher Cloud sie liegt (cloudstate.db) – Grundlage für die Statusspalte."""

import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import threading
import time

from . import config

log = logging.getLogger("nas.mirror")

STATE_DB = config.DATA_DIR + "/cloudstate.db"
WORKDIR = config.DATA_DIR + "/bisync"
TRASH = ".raidpool-cloud-alt"
CONFLICT = "konflikt"
EXCLUDES = ["Thumbs.db", ".DS_Store", "desktop.ini", "~$*", "*.tmp", ".nas-recycle/**", ".nas-trash/**", ".raidpool*/**",
            "$RECYCLE.BIN/**", "System Volume Information/**", TRASH + "/**"]
MIN_INTERVAL = 5 * 60


def _glob_escape(p):
    return re.sub(r"([\\*?\[\]{}])", r"\\\1", p)


class Mirrors:
    def __init__(self, cloud):
        self.cloud = cloud
        self.app = cloud.app
        self.settings = cloud.settings
        self.running = {}          # Spiegel-ID → {"since", "target", "line"}
        self.dirty = {}            # Spiegel-ID → Zeit der letzten Änderung im Pool
        self.kick = set()          # sofort abgleichen
        self.remote_sig = {}       # (Spiegel, Konto) → Prüfsumme der letzten Cloud-Liste
        self.sem = threading.Semaphore(2)
        self.dblock = threading.Lock()
        self._db = None

    # ---------------------------------------------------------------- Datenbank: welche Datei liegt in welcher Cloud
    def db(self):
        if self._db is None:
            os.makedirs(os.path.dirname(STATE_DB), exist_ok=True)
            self._db = sqlite3.connect(STATE_DB, check_same_thread=False)
            self._db.execute("CREATE TABLE IF NOT EXISTS files (mirror TEXT, acc TEXT, rel TEXT, size INTEGER, mtime REAL,"
                             " PRIMARY KEY (mirror, acc, rel))")
            self._db.execute("CREATE INDEX IF NOT EXISTS files_rel ON files (mirror, rel)")
            self._db.commit()
        return self._db

    def _store_listing(self, mid, acc, rows):
        with self.dblock:
            db = self.db()
            db.execute("DELETE FROM files WHERE mirror=? AND acc=?", (mid, acc))
            db.executemany("INSERT OR REPLACE INTO files VALUES (?,?,?,?,?)", [(mid, acc, r, s, m) for r, s, m in rows])
            db.commit()

    def cloud_files(self, mid, prefix=""):
        """rel → {acc: (size, mtime)} für alles unterhalb von prefix (direkt und tiefer)."""
        out = {}
        with self.dblock:
            q = "SELECT acc, rel, size, mtime FROM files WHERE mirror=?"
            args = [mid]
            if prefix:
                q += " AND (rel LIKE ? ESCAPE '\\')"
                args.append(prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "/%")
            for acc, rel, size, mtime in self.db().execute(q, args):
                out.setdefault(rel, {})[acc] = (size, mtime)
        return out

    # ---------------------------------------------------------------- Einstellungen
    def all(self):
        return self.cloud.data().setdefault("mirrors", [])

    def get(self, mid):
        for m in self.all():
            if m["id"] == mid:
                return m
        raise ValueError("Spiegelung nicht gefunden")

    def local_dir(self, m):
        pool = self.settings.pool(m["pool"])
        if not pool or not self.app.pools.is_mounted(pool):
            raise RuntimeError("Pool ist nicht eingehängt")
        base = os.path.realpath(self.app.pools.mountpoint(pool))
        full = os.path.realpath(os.path.join(base, m["path"])) if m["path"] else base
        if full != base and not full.startswith(base + os.sep):
            raise RuntimeError("Ungültiger Ordner")
        return full

    def save(self, body):
        pool = self.settings.pool(body.get("pool"))
        if not pool:
            raise ValueError("Bitte einen Ordner im Pool wählen")
        path = str(body.get("path") or "").strip().strip("/")
        targets = []
        for t in body.get("targets") or []:
            a = self.cloud.account(t.get("account"))
            targets.append({"account": a["id"], "remote_path": str(t.get("remote_path") or "").strip().strip("/"),
                            "dir": t.get("dir") if t.get("dir") in ("both", "up", "down") else "both"})
        if not targets:
            raise ValueError("Bitte mindestens eine Cloud wählen")
        if len({t["account"] for t in targets}) != len(targets):
            raise ValueError("Jede Cloud nur einmal")
        conflict = body.get("conflict") if body.get("conflict") in ("both", "newer", "pool") else "both"
        with self.settings.lock:
            for o in self.all():
                if o["id"] != body.get("id") and o["pool"] == pool["id"] and (
                        o["path"] == path or path.startswith(o["path"] + "/") or o["path"].startswith(path + "/") or not o["path"] or not path):
                    raise ValueError(f"Überschneidet sich mit der Spiegelung von „{o['path'] or 'ganzer Pool'}“")
            if body.get("id"):
                m = self.get(body["id"])
                old = {t["account"]: t for t in m["targets"]}
                for t in targets:   # Ziel geändert → beim nächsten Lauf neu einlesen (resync)
                    o = old.get(t["account"])
                    if not o or o["remote_path"] != t["remote_path"] or o["dir"] != t["dir"]:
                        m.setdefault("resynced", {}).pop(t["account"], None)
                m.update({"pool": pool["id"], "path": path, "targets": targets, "conflict": conflict,
                          "enabled": body.get("enabled", True) is not False})
            else:
                m = {"id": secrets.token_hex(4), "pool": pool["id"], "path": path, "targets": targets, "conflict": conflict,
                     "enabled": True, "online_only": [], "pins": [], "resynced": {}, "last": None, "created": int(time.time())}
                self.all().append(m)
            self.settings.save()
        self.kick.add(m["id"])
        self.cloud.wake.set()
        return {"ok": True, "mirror": m}

    def delete(self, mid):
        with self.settings.lock:
            d = self.cloud.data()
            d["mirrors"] = [m for m in self.all() if m["id"] != mid]
            self.settings.save()
        with self.dblock:
            self.db().execute("DELETE FROM files WHERE mirror=?", (mid,))
            self.db().commit()
        shutil.rmtree(os.path.join(WORKDIR, mid), ignore_errors=True)
        return {"ok": True}

    def account_removed(self, aid):
        with self.settings.lock:
            for m in list(self.all()):
                m["targets"] = [t for t in m["targets"] if t["account"] != aid]
            self.cloud.data()["mirrors"] = [m for m in self.all() if m["targets"]]
            self.settings.save()
        with self.dblock:
            self.db().execute("DELETE FROM files WHERE acc=?", (aid,))
            self.db().commit()

    # ---------------------------------------------------------------- Zuordnung Pool-Pfad → Spiegelung
    def find(self, full):
        """Spiegelung, in deren Ordner der (echte) Pfad liegt → (Spiegel, rel) oder (None, None)."""
        for m in self.all():
            try:
                base = self.local_dir(m)
            except RuntimeError:
                continue
            if full == base:
                return m, ""
            if full.startswith(base + os.sep):
                return m, os.path.relpath(full, base).replace(os.sep, "/")
        return None, None

    def local_change(self, pid, rel):
        """Vom Dateiwächter: im Pool hat sich etwas geändert."""
        for m in self.all():
            if m["pool"] == pid and (not m["path"] or rel == m["path"] or rel.startswith(m["path"] + "/")):
                if not rel.split("/")[-1].startswith(TRASH):
                    self.dirty[m["id"]] = time.time()

    # ---------------------------------------------------------------- Status für den Dateimanager
    def annotate(self, root, full, items):
        """Ordnerinhalt um Speicherorte ergänzen; Dateien, die nur online liegen, als zusätzliche Einträge."""
        m, rel = self.find(full)
        if not m:
            return items, None
        accs = {a["id"]: a for a in self.cloud.data()["accounts"]}
        errs = self.cloud.errors
        cf = self.cloud_files(m["id"], rel)
        online = set(m.get("online_only") or [])
        pins = set(m.get("pins") or [])
        running = self.running.get(m["id"])
        targets = [t for t in m["targets"] if t["account"] in accs]

        def state_for(r, have, local):
            """Zustand eines Orts für eine Datei (oder None, wenn sie dort nicht liegt)."""
            st = []
            for t in targets:
                aid = t["account"]
                hit = have.get(aid) if have else None
                if not hit:
                    continue
                s = "line" if not local else "full"
                if errs.get(aid):
                    s = "err"
                elif local and not local.get("dir") and (abs((hit[1] or 0) - local["mtime"]) > 2 or hit[0] != local["size"]):
                    s = "sync" if running else "wait"
                st.append({"a": aid, "p": accs[aid]["provider"], "st": s})
            return st

        # Abweichungen: rclone legt die zweite Fassung als „Name.konflikt1.ext“ daneben – beide markieren
        rx = re.compile(r"\." + CONFLICT + r"\d+(?=\.[^.]*$|$)")
        conflicted = set()
        for it in items:
            if not it["dir"] and rx.search(it["name"]):
                conflicted.add(it["name"])
                conflicted.add(rx.sub("", it["name"]))
        out = []
        seen = set()
        for it in items:
            r = f"{rel}/{it['name']}".strip("/")
            seen.add(it["name"])
            if it["dir"]:
                sub = [k for k in cf if k.startswith(r + "/")]
                present = {}
                for k in sub:
                    for aid in cf[k]:
                        present[aid] = True
                loc = {"s": "full", "c": []}
                part = any(o == r or o.startswith(r + "/") for o in online)
                for t in targets:
                    if present.get(t["account"]):
                        loc["c"].append({"a": t["account"], "p": accs[t["account"]]["provider"],
                                         "st": "err" if errs.get(t["account"]) else "full"})
                if part:
                    loc["s"] = "half"
                it["loc"] = loc
            else:
                have = cf.get(r, {})
                c = state_for(r, have, {"mtime": it["mtime"], "size": it["size"] or 0})
                it["loc"] = {"s": "pin" if r in pins else "full", "c": c}
                if it["name"] in conflicted:
                    it["loc"]["d"] = True
            out.append(it)
        # nur online: in der Cloud-Liste unterhalb dieses Ordners, aber nicht im Pool
        direct = {}
        for k, have in cf.items():
            sub = k[len(rel) + 1:] if rel else k
            parts = sub.split("/")
            if not parts[0] or parts[0] in seen:
                continue
            direct.setdefault(("d" if len(parts) > 1 else "f", parts[0]), {}).update(have)
        for (kind, name), have in direct.items():
            r = f"{rel}/{name}".strip("/")
            first = next(iter(have.values()))
            it = {"name": name, "dir": kind == "d", "size": None if kind == "d" else first[0], "mtime": int(first[1] or 0),
                  "ctime": int(first[1] or 0), "atime": int(first[1] or 0), "kind": "folder" if kind == "d" else _kind(name),
                  "hidden": False, "online": True, "mirror": m["id"], "rel": r}
            it["loc"] = {"s": None, "c": [{"a": aid, "p": accs[aid]["provider"], "st": "err" if errs.get(aid) else "line"}
                                          for aid in have if aid in accs]}
            # zum Öffnen: über das eingehängte Cloud-Konto
            for t in targets:
                if t["account"] in have:
                    it["croot"] = "cloud:" + t["account"]
                    it["cpath"] = _join(t["remote_path"], r)
                    break
            out.append(it)
        info = {"id": m["id"], "path": m["path"], "targets": [{"a": t["account"], "p": accs[t["account"]]["provider"],
                                                              "name": accs[t["account"]]["name"], "dir": t["dir"]} for t in targets],
                "last": m.get("last"), "running": bool(running), "online": sum(1 for o in online if o.startswith(rel + "/") or not rel)}
        return out, info

    # ---------------------------------------------------------------- Aktionen
    def _rel_in(self, root, path):
        base, full, _ = self.app.fm.resolve(root, path, must_exist=False)
        m, rel = self.find(os.path.realpath(os.path.dirname(full)) + "/" + os.path.basename(full))
        if not m:
            raise ValueError("Dieser Ordner wird nicht mit einer Cloud gespiegelt")
        return m, rel, full

    def fetch(self, mid, rels):
        """„Auf den Server holen“: nur-online-Dateien in den Pool laden."""
        m = self.get(mid)
        local = self.local_dir(m)
        accs = {a["id"]: a for a in self.cloud.data()["accounts"]}
        cf = self.cloud_files(m["id"])
        done = 0
        for rel in rels:
            rel = rel.strip("/")
            keys = [k for k in cf if k == rel or k.startswith(rel + "/")]
            for k in keys:
                aid = next((t["account"] for t in m["targets"] if t["account"] in cf[k] and t["account"] in accs), None)
                if not aid:
                    continue
                t = next(t for t in m["targets"] if t["account"] == aid)
                src = f"{accs[aid]['remote']}:{_join(t['remote_path'], k)}"
                dst = os.path.join(local, os.path.dirname(k))
                os.makedirs(dst, exist_ok=True)
                r = subprocess.run(["rclone", "copy", src, dst], env=self.cloud.env(), capture_output=True, text=True, timeout=3600)
                if r.returncode != 0:
                    raise RuntimeError("Laden fehlgeschlagen: " + (r.stderr or "")[-200:])
                done += 1
            with self.settings.lock:
                m["online_only"] = [o for o in m.get("online_only", []) if not (o == rel or o.startswith(rel + "/"))]
                self.settings.save()
        self._write_filters(m)
        return {"ok": True, "files": done}

    def make_online(self, mid, rels):
        """„Nur online“: Datei aus dem Pool entfernen – vorher sicherstellen, dass sie in mindestens einer Cloud gleich liegt."""
        m = self.get(mid)
        local = self.local_dir(m)
        pins = set(m.get("pins") or [])
        cf = self.cloud_files(m["id"])
        freed, moved = 0, []
        for rel in rels:
            rel = rel.strip("/")
            full = os.path.join(local, rel)
            files = []
            if os.path.isdir(full):
                for dp, _, fs in os.walk(full):
                    files += [os.path.relpath(os.path.join(dp, f), local).replace(os.sep, "/") for f in fs]
            elif os.path.isfile(full):
                files = [rel]
            for f in files:
                if f in pins or any(f.startswith(p + "/") for p in pins):
                    raise ValueError(f"„{f}“ ist auf „Immer im Pool behalten“ gestellt")
                st = os.stat(os.path.join(local, f))
                have = cf.get(f, {})
                if not any(abs((v[1] or 0) - st.st_mtime) <= 2 and v[0] == st.st_size for v in have.values()):
                    raise ValueError(f"„{f}“ liegt noch in keiner Cloud in dieser Fassung – erst abgleichen")
            for f in files:
                p = os.path.join(local, f)
                freed += os.path.getsize(p)
                os.remove(p)
            if os.path.isdir(full):
                shutil.rmtree(full, ignore_errors=True)
            moved.append(rel)
        with self.settings.lock:
            m["online_only"] = sorted(set(m.get("online_only", [])) | set(moved))
            self.settings.save()
        self._write_filters(m)
        return {"ok": True, "freed": freed}

    def pin(self, mid, rels, on=True):
        m = self.get(mid)
        with self.settings.lock:
            s = set(m.get("pins") or [])
            s = s | set(r.strip("/") for r in rels) if on else s - set(r.strip("/") for r in rels)
            m["pins"] = sorted(s)
            self.settings.save()
        return {"ok": True}

    def sync_now(self, mid):
        self.get(mid)
        self.kick.add(mid)
        self.dirty[mid] = time.time()
        self.cloud.wake.set()
        return {"ok": True, "queued": mid in self.running}

    # ---------------------------------------------------------------- Abgleich
    def _write_filters(self, m):
        os.makedirs(os.path.join(WORKDIR, m["id"]), exist_ok=True)
        p = os.path.join(WORKDIR, m["id"], "filter.txt")
        lines = [f"- {e}" for e in EXCLUDES]
        for o in m.get("online_only") or []:
            lines.append("- /" + _glob_escape(o) + "/**")
            lines.append("- /" + _glob_escape(o))
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        return p

    def _remote_listing(self, acc, remote):
        r = subprocess.run(["rclone", "lsjson", "-R", "--files-only", "--no-mimetype", "--fast-list", remote],
                           env=self.cloud.env(), capture_output=True, text=True, timeout=1800)
        if r.returncode != 0:
            if "directory not found" in (r.stderr or ""):
                return []
            raise RuntimeError((r.stderr or "").strip().splitlines()[-1][-200:] if r.stderr else "Liste nicht lesbar")
        rows = []
        for e in json.loads(r.stdout or "[]"):
            p = e.get("Path", "")
            if p.startswith(TRASH + "/"):
                continue
            mt = e.get("ModTime") or ""
            try:
                ts = time.mktime(time.strptime(mt[:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone
            except ValueError:
                ts = 0
            rows.append((p, e.get("Size", 0), ts))
        return rows

    def _check_remote(self, m):
        """Hat sich in einer der Clouds etwas geändert? (nur Cloud-Abfrage, keine Platte)"""
        accs = {a["id"]: a for a in self.cloud.data()["accounts"]}
        changed = False
        for t in m["targets"]:
            a = accs.get(t["account"])
            if not a or t["dir"] == "up":
                continue
            try:
                rows = self._remote_listing(a["id"], f"{a['remote']}:{t['remote_path']}")
            except Exception:  # noqa: BLE001
                continue
            sig = hashlib.sha1(json.dumps(sorted(rows)).encode()).hexdigest()
            key = (m["id"], a["id"])
            if self.remote_sig.get(key) not in (None, sig):
                changed = True
            self.remote_sig[key] = sig
            self._store_listing(m["id"], a["id"], rows)
        return changed

    def run(self, m):
        mid = m["id"]
        if mid in self.running:
            return
        self.running[mid] = {"since": time.time(), "target": None, "line": ""}
        ok, msgs = True, []
        try:
            with self.sem:
                local = self.local_dir(m)
                filt = self._write_filters(m)
                accs = {a["id"]: a for a in self.cloud.data()["accounts"]}
                stamp = time.strftime("%Y-%m-%d_%H%M")
                for t in m["targets"]:
                    a = accs.get(t["account"])
                    if not a:
                        continue
                    self.running[mid]["target"] = a["name"]
                    remote = f"{a['remote']}:{t['remote_path']}"
                    base = ["--filter-from", filt, "--log-level", "NOTICE", "--stats", "3s", "--stats-one-line",
                            "--stats-log-level", "NOTICE", "--transfers", "4", "--checkers", "8"]
                    if t["dir"] == "both":
                        cmd = ["rclone", "bisync", local, remote, "--workdir", os.path.join(WORKDIR, mid),
                               "--create-empty-src-dirs", "--resilient", "--recover", "--max-lock", "10m",
                               "--compare", "size,modtime", "--conflict-loser", "num", "--conflict-suffix", CONFLICT,
                               "--suffix-keep-extension",
                               "--conflict-resolve", {"both": "none", "newer": "newer", "pool": "path1"}[m.get("conflict", "both")],
                               "--backup-dir1", os.path.join(local, TRASH, stamp), "--backup-dir2", f"{remote.rstrip('/')}/{TRASH}/{stamp}"]
                        if not (m.get("resynced") or {}).get(a["id"]):
                            cmd += ["--resync"]
                    elif t["dir"] == "up":
                        cmd = ["rclone", "sync", local, remote, "--backup-dir", f"{remote.rstrip('/')}/{TRASH}/{stamp}"]
                    else:
                        cmd = ["rclone", "sync", remote, local, "--backup-dir", os.path.join(local, TRASH, stamp)]
                    code, err = self._exec(mid, cmd + base)
                    if code == 0:
                        if t["dir"] == "both":
                            with self.settings.lock:
                                m.setdefault("resynced", {})[a["id"]] = True
                                self.settings.save()
                    else:
                        if t["dir"] == "both" and "resync" in err.lower():
                            with self.settings.lock:   # rclone verlangt neues Einlesen – beim nächsten Mal
                                m.setdefault("resynced", {}).pop(a["id"], None)
                                self.settings.save()
                        ok = False
                        msgs.append(f"{a['name']}: {err}")
                    try:
                        rows = self._remote_listing(a["id"], remote)
                        self._store_listing(mid, a["id"], rows)
                        self.remote_sig[(mid, a["id"])] = hashlib.sha1(json.dumps(sorted(rows)).encode()).hexdigest()
                    except Exception as e:  # noqa: BLE001
                        msgs.append(f"{a['name']}: Liste: {e}")
        except Exception as err:  # noqa: BLE001
            ok = False
            msgs.append(str(err))
        finally:
            self.running.pop(mid, None)
        with self.settings.lock:
            m["last"] = {"t": int(time.time()), "ok": ok, "msg": "; ".join(msgs)[:300] if msgs else "Aktuell"}
            self.settings.save()
        if not ok:
            log.warning("Spiegelung %s: %s", m["path"] or "/", "; ".join(msgs))

    def _exec(self, mid, cmd):
        p = subprocess.Popen(cmd, env=self.cloud.env(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
                             start_new_session=True)
        errs = []
        for line in p.stdout:
            line = line.strip()
            if "Transferred:" in line:
                self.running[mid]["line"] = re.sub(r"^.*?Transferred:\s+", "", line)[:160]
            elif "ERROR" in line or "Failed" in line:
                errs.append(re.sub(r"^\S+ \S+ (ERROR|NOTICE) : ", "", line)[-200:])
        p.wait()
        return p.returncode, (errs[-1] if errs else f"Fehler {p.returncode}")

    def tick(self):
        """Aus der Cloud-Schleife (jede Minute): fällige Spiegelungen starten."""
        if not shutil.which("rclone") or config.DEV:
            self.kick.clear()
            return
        now = time.time()
        for m in list(self.all()):
            if not m.get("enabled", True) or m["id"] in self.running:
                continue
            last = (m.get("last") or {}).get("t", 0)
            due = m["id"] in self.kick
            if not due and now - last >= MIN_INTERVAL:
                local_changed = self.dirty.get(m["id"], 0) > last
                first = not (m.get("last"))
                due = local_changed or first or self._check_remote(m)
                if not due:   # nichts zu tun – trotzdem als geprüft merken
                    with self.settings.lock:
                        m["last"] = dict(m.get("last") or {"ok": True, "msg": "Aktuell"}, t=int(now))
            if due:
                self.kick.discard(m["id"])
                threading.Thread(target=self.run, args=(m,), daemon=True, name="mirror").start()

    def status(self):
        accs = {a["id"]: a for a in self.cloud.data()["accounts"]}
        out = []
        for m in self.all():
            out.append(dict(m, pool_name=(self.settings.pool(m["pool"]) or {}).get("name", "?"),
                            targets=[dict(t, name=accs.get(t["account"], {}).get("name", "?"),
                                          provider=accs.get(t["account"], {}).get("provider", "")) for t in m["targets"]],
                            running=self.running.get(m["id"])))
        return out


def _join(a, b):
    return "/".join(x for x in (a, b) if x)


def _kind(name):
    try:
        from .fileman import kind_of  # noqa: PLC0415
        return kind_of(name)
    except Exception:  # noqa: BLE001
        return "file"

