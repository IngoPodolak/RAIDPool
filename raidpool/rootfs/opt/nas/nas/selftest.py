"""Selbsttest auf dem echten Pool: prüft Duplizierung, Umbenennen, Senken des Solls, Integritätsprüfung und
Platz-Sicherung in einem versteckten Testordner. An echten Dateien wird nichts verändert; der Testordner wird
danach auf allen Platten wieder entfernt.

Versionen, die einen sensiblen Bereich ändern, stehen in SENSITIVE – nach so einem Update fragt die Oberfläche,
ob getestet werden soll (jetzt / später bei Leerlauf / diesmal nicht)."""
import hashlib
import logging
import os
import shutil
import threading
import time

log = logging.getLogger("nas")

TESTDIR = ".raidpool-selftest"

# Version -> was sich in einem sensiblen Bereich geändert hat
SENSITIVE = {
    "0.42.0": "Duplizierung (geerbt/fest), Rückgängig, Platz-Sicherung",
    "0.42.1": "Duplizierung (geerbt/fest), Rückgängig, Platz-Sicherung",   # enthält 0.42.0 – wer sie übersprungen hat, wird gefragt
    "0.42.2": "Duplizierung (geerbt/fest), Rückgängig, Platz-Sicherung",
    "0.42.3": "Duplizierung (geerbt/fest), Rückgängig, Platz-Sicherung",
    "0.42.4": "Duplizierung (geerbt/fest), Rückgängig, Platz-Sicherung",
    "0.43.0": "Duplizierung (geerbt/fest), Rückgängig, Platz-Sicherung",
    "0.43.1": "Duplizierung (geerbt/fest), Rückgängig, Platz-Sicherung",
}


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


class SelfTest:
    def __init__(self, app):
        self.app = app
        self.settings = app.settings
        self.job = None
        self.lock = threading.Lock()

    # ------------------------------------------------------------ Zustand
    def data(self):
        return self.settings.data.setdefault("selftest", {})

    def _save(self, **kw):
        with self.settings.lock:
            self.data().update(kw)
            self.settings.save()

    def status(self, version):
        d = self.data()
        ask = None
        if version in SENSITIVE and d.get("answered") != version and not (self.job and self.job.get("running")):
            last = d.get("last") or {}
            if last.get("version") != version:
                ask = {"version": version, "what": SENSITIVE[version]}
        return {"job": self.job, "last": d.get("last"), "pending": d.get("pending"), "ask": ask,
                "sensitive": SENSITIVE.get(version)}

    def answer(self, version, choice):
        if choice == "now":
            self._save(answered=version, pending=None)
            return self.start("nach Update")
        if choice == "later":
            self._save(answered=version, pending=version)
            return {"ok": True, "pending": True}
        if choice == "ignore":
            self._save(answered=version, pending=None)
            return {"ok": True}
        raise ValueError("Unbekannte Antwort")

    # ------------------------------------------------------------ Planer: „später“ = nachts im Zeitfenster bei Leerlauf
    def loop(self, stop):
        while not stop.wait(300):
            try:
                if not self.data().get("pending") or (self.job and self.job.get("running")):
                    continue
                rep = self.app.rep
                cfg = rep.cfg()
                from .replicate import _in_window  # noqa: PLC0415
                hm = time.strftime("%H:%M")
                if _in_window(hm, cfg.get("reconcile_from", "03:00"), cfg.get("reconcile_to", "06:00")) and rep.idle() \
                        and not (rep.job and rep.job.get("running")):
                    self.start("geplant (Leerlauf)")
            except Exception:  # noqa: BLE001
                log.exception("Selbsttest-Planer")

    # ------------------------------------------------------------ Ablauf
    def start(self, reason="manuell"):
        with self.lock:
            if self.job and self.job.get("running"):
                raise ValueError("Der Selbsttest läuft schon")
            if self.app.options.get("read_only"):
                raise ValueError("Schreibschutz ist aktiv – kein Test möglich")
            self.job = {"running": True, "reason": reason, "started": int(time.time()), "steps": [], "current": None}
        threading.Thread(target=self._run, daemon=True, name="selftest").start()
        return {"ok": True}

    def _step(self, name, fn):
        self.job["current"] = name
        t0 = time.time()
        try:
            detail = fn()
            self.job["steps"].append({"name": name, "ok": True, "detail": detail or "", "s": round(time.time() - t0, 1)})
            return True
        except _Skip as e:
            self.job["steps"].append({"name": name, "ok": None, "detail": str(e), "s": round(time.time() - t0, 1)})
            return True
        except Exception as e:  # noqa: BLE001
            log.warning("Selbsttest „%s“: %s", name, e)
            self.job["steps"].append({"name": name, "ok": False, "detail": str(e), "s": round(time.time() - t0, 1)})
            return False

    def _run(self):
        version = getattr(self, "version", "?")
        ok = True
        pools = [p for p in self.settings.data["pools"] if self.app.pools.is_mounted(p)]
        try:
            if not pools:
                raise _Skip("kein eingehängter Pool")
            for pool in pools:
                ok = self._pool(pool) and ok
        except _Skip as e:
            self.job["steps"].append({"name": "Vorbereitung", "ok": None, "detail": str(e), "s": 0})
        except Exception as e:  # noqa: BLE001
            ok = False
            self.job["steps"].append({"name": "Ablauf", "ok": False, "detail": str(e), "s": 0})
        bad = [s for s in self.job["steps"] if s["ok"] is False]
        res = {"t": int(time.time()), "version": version, "ok": not bad, "reason": self.job["reason"],
               "steps": self.job["steps"], "error": "; ".join(f"{s['name']}: {s['detail']}" for s in bad[:3]) or None}
        self.job.update(running=False, current=None, finished=res["t"], ok=res["ok"])
        self._save(last=res, pending=None)
        try:
            self.app.health.notify("Selbsttest " + ("bestanden" if res["ok"] else "fehlgeschlagen"),
                                   ("Alle Prüfungen in Ordnung." if res["ok"] else "Fehler: " + res["error"] +
                                    "\n\nBitte die Diagnose-Datei herunterladen (Reiter „Home Assistant“) und melden."),
                                   nid="selftest", level="info" if res["ok"] else "warning")
        except Exception:  # noqa: BLE001
            pass

    def _pool(self, pool):
        app = self.app
        rep, pools = app.rep, app.pools
        pid = pool["id"]
        tag = f" ({pool['name']})" if len(self.settings.data["pools"]) > 1 else ""
        members = [m for m in rep.members(pool) if m["writable"]]
        mp = pools.mountpoint(pool)
        if not members:
            raise _Skip("keine beschreibbare Platte")
        # direkt auf eine Platte schreiben (am SSD-Cache vorbei) – genau so liegen Dateien im Pool
        wb = members[0]["branch"]
        run_id = time.strftime("%Y%m%d-%H%M%S")
        rel_dir = f"{TESTDIR}/{run_id}"
        st = {"files": {}}
        two = len(members) >= 2

        def tp(target, trim=False):
            p = dict(pool)
            p["targets"] = dict(pool.get("targets") or {}, **{TESTDIR: target})
            p["trim"] = list(pool.get("trim") or []) + ([TESTDIR] if trim else [])
            return p

        def copies(rel):
            out = []
            for m in rep.members(pool):
                p = os.path.join(m["branch"], rel)
                if os.path.isfile(p):
                    out.append((m, p))
            return out

        def write():
            os.makedirs(os.path.join(wb, rel_dir, "a"), exist_ok=True)
            for name, size in (("a/klein.bin", 4096), ("a/mittel.bin", 1 << 20), ("leer.txt", 0)):
                p = os.path.join(wb, rel_dir, name)
                with open(p, "wb") as f:
                    f.write(os.urandom(size))
                    f.flush()
                    os.fsync(f.fileno())
                st["files"][f"{rel_dir}/{name}"] = _sha(p)
            for rel, h in st["files"].items():
                if _sha(os.path.join(wb, rel)) != h:
                    raise RuntimeError(f"{rel} nach dem Schreiben anders gelesen")
            return f"{len(st['files'])} Dateien geschrieben und gegengelesen"

        def check_copies(want, label):
            for rel, h in st["files"].items():
                c = copies(rel)
                if len(c) != want:
                    raise RuntimeError(f"{rel}: {len(c)} statt {want} Kopien {label}")
                for _m, p in c:
                    if _sha(p) != h:
                        raise RuntimeError(f"{rel}: Kopie auf {rep._disk_label(_m['uuid'])} hat anderen Inhalt")  # noqa: SLF001

        def dup():
            if not two:
                raise _Skip("nur eine beschreibbare Platte – Duplizierung nicht testbar")
            if not pools.space_ok(pool, 4 << 20):
                raise _Skip("Platz-Sicherung aktiv (Pool sehr voll) – Duplizierung übersprungen")
            for rel in st["files"]:
                r = rep.fix_file(tp(2), rel)
                if r != "ok":
                    raise RuntimeError(f"{rel}: {r}")
            check_copies(2, "nach dem Duplizieren")
            return "jede Datei liegt 2× auf verschiedenen Platten, Inhalte gleich"

        def update():
            if not two:
                raise _Skip("übersprungen")
            rel = f"{rel_dir}/a/klein.bin"
            p = os.path.join(wb, rel)
            time.sleep(3)    # Kopien mit bis zu 2 s Zeitunterschied gelten als gleicher Stand
            with open(p, "r+b") as f:
                f.write(os.urandom(4096))
            st["files"][rel] = _sha(p)
            r = rep.fix_file(tp(2), rel)
            if r != "ok":
                raise RuntimeError(r)
            check_copies(2, "nach dem Ändern")
            return "geänderte Datei auf beiden Platten aktualisiert"

        def scrub():
            if not two:
                raise _Skip("übersprungen")
            sc = getattr(app, "scrub", None)
            if sc is None:
                raise _Skip("Integritätsprüfung nicht verfügbar")
            if sc.running():
                raise _Skip("Integritätsprüfung läuft gerade – übersprungen")
            rel = f"{rel_dir}/a/mittel.bin"
            c = copies(rel)
            good_m, good_p = c[0]
            bad_m, bad_p = c[1]
            # bekannte Prüfsummen festhalten (wie nach einer normalen Prüfung)
            branches = {m["uuid"]: m["branch"] for m in rep.members(pool)}
            old = sc.job
            sc.job = {"running": False, "bytes": 0, "damaged": 0, "repaired": 0, "conflicts": 0, "files": 0}
            try:
                cfg = dict(sc.cfg(), auto_repair=True)
                sc._check_file(pool, rel, [good_m["uuid"], bad_m["uuid"]], branches, set(branches), {}, cfg, 0)  # noqa: SLF001
                recs = {}
                with sc.lock:
                    for r in sc.db.execute("SELECT disk, size, mtime, hash, checked FROM sums WHERE pool=? AND path=?", (pid, rel)):
                        recs[r[0]] = r[1:]
                # eine Kopie heimlich verändern (gleiche Größe und Änderungszeit – wie ein „gekipptes Bit“)
                s0 = os.stat(bad_p)
                with open(bad_p, "r+b") as f:
                    f.seek(1000)
                    b = f.read(1)
                    f.seek(1000)
                    f.write(bytes([b[0] ^ 0xFF]))
                os.utime(bad_p, ns=(s0.st_atime_ns, s0.st_mtime_ns))
                sc._check_file(pool, rel, [good_m["uuid"], bad_m["uuid"]], branches, set(branches), recs, cfg, 0)  # noqa: SLF001
                found = sc.job["repaired"]
            finally:
                sc.job = old
            if _sha(bad_p) != st["files"][rel]:
                raise RuntimeError("beschädigte Kopie wurde nicht erkannt bzw. nicht repariert")
            if not found:
                raise RuntimeError("Beschädigung nicht als repariert gemeldet")
            return "beschädigte Kopie erkannt und aus der guten repariert"

        def rename():
            old, new = f"{rel_dir}/a", f"{rel_dir}/b"
            from . import config  # noqa: PLC0415
            if config.DEV:   # ohne mergerfs: auf jeder Platte selbst umbenennen
                for m in rep.members(pool):
                    if os.path.isdir(os.path.join(m["branch"], old)):
                        os.rename(os.path.join(m["branch"], old), os.path.join(m["branch"], new))
            else:
                os.rename(os.path.join(mp, old), os.path.join(mp, new))
            rep.dir_renamed(pid, old, new)
            st["files"] = {(new + k[len(old):] if k.startswith(old + "/") else k): v for k, v in st["files"].items()}
            deadline = time.time() + 20
            while True:
                try:
                    check_copies(2 if two else 1, "nach dem Umbenennen")
                    break
                except RuntimeError:
                    if time.time() > deadline:
                        raise
                    time.sleep(1)
            for m in rep.members(pool):
                if os.path.exists(os.path.join(m["branch"], old)):
                    raise RuntimeError(f"alter Ordnername liegt noch auf {rep._disk_label(m['uuid'])}")  # noqa: SLF001
            return "Ordner auf allen Platten umbenannt, Kopien vollständig"

        def lower():
            if not two:
                raise _Skip("übersprungen")
            for rel in st["files"]:
                r = rep.fix_file(tp(1, trim=True), rel)
                if r != "ok":
                    raise RuntimeError(f"{rel}: {r}")
            check_copies(1, "nach dem Herabsetzen auf 1×")
            return "überzählige Kopien entfernt, je 1 Kopie mit richtigem Inhalt übrig"

        def guard():
            pct = pools.guard_pct()
            if pools.space_ok(pool, 1 << 60):
                raise RuntimeError("Platz-Sicherung lässt einen riesigen Schreibvorgang zu")
            return f"Grenze {pct} % greift"

        def cleanup():
            left = []
            for m in rep.members(pool):
                p = os.path.join(m["branch"], TESTDIR, run_id)
                shutil.rmtree(p, ignore_errors=True)
                try:
                    os.rmdir(os.path.join(m["branch"], TESTDIR))
                except OSError:
                    pass
                if os.path.exists(p):
                    left.append(rep._disk_label(m["uuid"]))  # noqa: SLF001
            shutil.rmtree(os.path.join(mp, rel_dir), ignore_errors=True)
            try:
                app.index.delete_prefix(pid, TESTDIR)
            except Exception:  # noqa: BLE001
                pass
            sc = getattr(app, "scrub", None)
            if sc is not None:
                with sc.lock:
                    sc.db.execute("DELETE FROM sums WHERE pool=? AND path LIKE ?", (pid, TESTDIR + "/%"))
                    sc.db.execute("DELETE FROM problems WHERE pool=? AND path LIKE ?", (pid, TESTDIR + "/%"))
                    sc.db.commit()
            if left:
                raise RuntimeError("Testordner ließ sich nicht entfernen auf " + ", ".join(left))
            return "Testordner überall entfernt"

        ok = self._step("Schreiben und Lesen" + tag, write)
        if ok:
            ok = all([self._step("Duplizieren" + tag, dup), self._step("Änderung übernehmen" + tag, update),
                      self._step("Integritätsprüfung" + tag, scrub), self._step("Ordner umbenennen" + tag, rename),
                      self._step("Soll herabsetzen" + tag, lower), self._step("Platz-Sicherung" + tag, guard)])
        return self._step("Aufräumen" + tag, cleanup) and ok


class _Skip(Exception):
    pass
