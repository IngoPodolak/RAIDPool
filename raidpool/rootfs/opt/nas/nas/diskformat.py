"""Neue Platten formatieren: Partitionstabelle (GPT) mit einer Partition und Dateisystem anlegen, danach einhängen
und auf Wunsch gleich einem Pool hinzufügen.

Sicherheit wie beim Anlegen eines RAID: Angeboten werden nur Platten, die nicht zum System gehören, keinem Pool und
keinem RAID angehören, nicht eingehängt sind und keinen DrivePool-Ordner enthalten. Zur Bestätigung müssen die letzten
vier Zeichen der Seriennummer eingetippt werden – so wird nie die falsche Platte gelöscht.
"""
import logging
import os
import re
import threading
import time

from . import config
from .util import run

log = logging.getLogger("nas")

# Dateisystem -> (Partitionstyp für GPT, längster Name, Befehl)
FS = {
    "ntfs": ("EBD0A0A2-B9E5-4433-87C0-68B6B72699C7", 32),   # „Basisdaten“ – unter Windows lesbar, wie DrivePool
    "ext4": ("0FC63DAF-8483-4772-8E79-3D69D8477DE4", 16),
    "xfs": ("0FC63DAF-8483-4772-8E79-3D69D8477DE4", 12),
    "exfat": ("EBD0A0A2-B9E5-4433-87C0-68B6B72699C7", 11),
}
LABEL_RE = re.compile(r"[^A-Za-z0-9 _-]")


def confirm_code(d):
    s = re.sub(r"[^A-Za-z0-9]", "", d.get("serial") or "")
    return (s[-4:] if len(s) >= 4 else d["name"]).upper()


class DiskFormat:
    def __init__(self, app):
        self.app = app
        self.job = None
        self.lock = threading.Lock()

    def candidates(self):
        out = []
        for c in self.app.raid.candidates():
            d = next((x for x in self.app.disks.disks if x["path"] == c["path"]), None)
            if not d:
                continue
            out.append(dict(c, code=confirm_code(d), rotational=d.get("rotational"), transport=d.get("transport")))
        return out

    def status(self):
        return {"candidates": self.candidates(), "job": self.job,
                "pools": [{"id": p["id"], "name": p.get("name") or p["id"]} for p in self.app.settings.data["pools"]]}

    def start(self, path, fs, label, confirm, pool=None):
        if self.app.options.get("read_only"):
            raise ValueError("Schreibschutz aktiv – zum Formatieren 'read_only' in den App-Optionen ausschalten")
        if fs not in FS:
            raise ValueError("Unbekanntes Dateisystem")
        label = LABEL_RE.sub("", (label or "").strip())[:FS[fs][1]].strip()
        if not label:
            raise ValueError("Bitte einen Namen für die Platte eingeben (Buchstaben, Ziffern, Leerzeichen, - und _)")
        self.app.disks.refresh()
        cand = next((c for c in self.app.raid.candidates() if c["path"] == path), None)
        if not cand:
            raise ValueError("Diese Platte kann nicht formatiert werden (System, RAID oder nicht gefunden)")
        if cand["blocked"]:
            raise ValueError(f"Die Platte {cand['blocked']}")
        d = next(x for x in self.app.disks.disks if x["path"] == path)
        if (confirm or "").strip().upper() != confirm_code(d):
            raise ValueError("Zur Bestätigung bitte die letzten vier Zeichen der Seriennummer eintippen")
        if pool and not self.app.settings.pool(pool):
            raise ValueError("Pool nicht gefunden")
        with self.lock:
            if self.job and self.job.get("running"):
                raise ValueError("Es wird gerade schon eine Platte formatiert")
            if self.app.raid.job and self.app.raid.job.get("running"):
                raise ValueError("Es läuft gerade ein RAID-Auftrag")
            self.job = {"running": True, "disk": path, "model": d.get("model") or d["name"], "fs": fs, "label": label,
                        "pool": pool, "phase": "Vorbereiten", "log": [], "started": int(time.time())}
        threading.Thread(target=self._run, args=(path, fs, label, pool), daemon=True, name="disk-format").start()
        return self.job

    def _say(self, text):
        self.job["log"].append(text)
        log.info("Formatieren %s: %s", self.job.get("disk"), text)

    @staticmethod
    def _part_path(dev):
        return f"{dev}p1" if dev[-1].isdigit() else f"{dev}1"

    def _run(self, dev, fs, label, pool):
        j = self.job
        try:
            if config.DEV:
                for step in ("Platte leeren", "Partition anlegen", f"Dateisystem {fs.upper()} anlegen", "Einhängen"):
                    j["phase"] = step
                    self._say(step + " …")
                    time.sleep(0.4)
                j["result"] = "ok"
                return
            j["phase"] = "Platte leeren"
            run(["mdadm", "--zero-superblock", "--force", dev], timeout=60)
            code, _, err = run(["wipefs", "-a", dev], timeout=120)
            if code != 0:
                raise RuntimeError(f"Alte Kennungen ließen sich nicht entfernen: {err.strip()}")
            self._say("Alte Partitionen und Kennungen entfernt")
            j["phase"] = "Partition anlegen"
            script = f"label: gpt\n,,{FS[fs][0]}\n"
            code, out, err = run(["sfdisk", "--wipe", "always", "--wipe-partitions", "always", dev], timeout=120, input=script)
            if code != 0:
                raise RuntimeError((err or out).strip() or "Partition anlegen fehlgeschlagen")
            run(["partx", "-u", dev], timeout=30)
            run(["udevadm", "settle", "--timeout=10"], timeout=20)
            part = self._part_path(dev)
            for _ in range(30):
                if os.path.exists(part):
                    break
                run(["blockdev", "--rereadpt", dev], timeout=20)
                time.sleep(1)
            if not os.path.exists(part):
                raise RuntimeError(f"Die neue Partition {part} erscheint nicht – Platte einmal ab- und anstecken")
            run(["wipefs", "-a", part], timeout=60)
            self._say(f"Partition {part} angelegt (GPT)")
            j["phase"] = f"Dateisystem {fs.upper()} anlegen"
            mk = {"ntfs": ["mkntfs", "-Q", "-F", "-L", label, part],          # schnell, wie „Schnellformatierung“
                  "ext4": ["mkfs.ext4", "-F", "-L", label, "-m", "0", "-E", "lazy_itable_init=1,lazy_journal_init=1", part],
                  "xfs": ["mkfs.xfs", "-f", "-L", label, part],
                  "exfat": ["mkfs.exfat", "-L", label, part]}[fs]
            code, out, err = run(mk, timeout=3600)
            if code == 127:
                raise RuntimeError(f"Das Werkzeug für {fs.upper()} fehlt in dieser Version")
            if code != 0:
                raise RuntimeError((err or out).strip()[-300:] or "Dateisystem anlegen fehlgeschlagen")
            self._say(f"Dateisystem {fs.upper()} „{label}“ angelegt")
            j["phase"] = "Einhängen"
            uuid = None
            for _ in range(10):
                self.app.disks.refresh()
                d = next((x for x in self.app.disks.disks if x["path"] == dev), None)
                p = next((x for x in (d or {}).get("partitions", []) if x["path"] == part and x["fstype"]), None)
                if p:
                    uuid = p["uuid"]
                    break
                time.sleep(1)
            if not uuid:
                raise RuntimeError("Die formatierte Platte wurde nicht wiedererkannt – bitte die Seite neu laden")
            j["uuid"] = uuid
            self.app.disks.mount(uuid)
            self._say("Eingehängt und bereit")
            if pool:
                j["phase"] = "Zum Pool hinzufügen"
                self.app.pools.add_member(pool, uuid, "pp")
                p = self.app.settings.pool(pool)
                self._say(f"Zum Pool „{(p or {}).get('name') or pool}“ hinzugefügt")
                try:
                    if self.app.rep.writable() and self.app.rep.cfg()["enabled"]:
                        self.app.rep.start_job("abgleich", pool_id=pool, full=True)
                        self._say("Abgleich der Duplizierung gestartet")
                except Exception as err:  # noqa: BLE001
                    log.info("Abgleich nach dem Hinzufügen: %s", err)
            j["result"] = "ok"
        except Exception as err:  # noqa: BLE001
            j["result"] = "fehler"
            j["error"] = str(err)
            self._say(f"FEHLER: {err}")
        finally:
            j["running"] = False
            j["finished"] = int(time.time())
            try:
                self.app.disks.refresh()
            except Exception:  # noqa: BLE001
                pass
