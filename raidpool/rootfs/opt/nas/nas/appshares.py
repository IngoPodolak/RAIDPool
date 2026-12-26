"""Freigaben für andere Apps: Wer darf in welche Ordner?

Eine App fragt an, indem sie in ihrem Konfigurationsordner (/config, von hier /addon_configs/<app>) die leere Datei
`raidpool_shares.request` anlegt. RAIDPool schreibt daneben `raidpool_shares.json` und erneuert sie regelmäßig:

    {"version": 1, "updated": 1700000000,
     "users": {"<Home-Assistant-Benutzer-ID>": [{"name": "Filme", "path": "/media/Pool/Filme", "write": true}]}}

Die Pfade gelten in Home Assistant und allen Apps (/media, /share). Es gibt also nur Einträge für Freigaben, die über
einen Netzwerkspeicher von Home Assistant erreichbar sind. Kein Netzwerkzugang, keine Passwörter, kein Rückweg.
Ist `updated` älter als etwa 10 Minuten, läuft RAIDPool nicht mehr; die Angaben gelten dann nicht.
"""
import json
import logging
import os
import stat
import threading
import time

from .fileman import REQ, ha_area_path

log = logging.getLogger("nas")
REQUEST, ANSWER = "raidpool_shares.request", "raidpool_shares.json"
EVERY, REFRESH = 20, 120
USAGE = {"media": "/media", "share": "/share"}


def _inside(path, base):
    """Pfad relativ zu base ("" = gleich) oder None. Beide relativ zum Pool."""
    if path == base or not base:
        return path if not base else ""
    return path[len(base) + 1:] if path.startswith(base + "/") else None


class AppShares:
    def __init__(self, app):
        self.app = app
        self.written = {}       # App-Ordner -> (Inhalt, Zeit)

    def places(self):
        """[(Pool, Ordner im Pool, Pfad in Home Assistant)] der eingehängten eigenen Netzwerkspeicher."""
        shares = {s["name"].lower(): s for s in self.app.smb.shares() if s.get("enabled", True)}
        out = []
        for m in self.app.sup_mounts.last:
            if m.get("usage") not in USAGE or not (m.get("state") == "active" or m.get("action") == "neu geladen"):
                continue
            name, _, sub = str(m.get("share") or "").replace("\\", "/").strip("/").partition("/")
            sh = shares.get(name.lower())
            if sh:
                out.append((sh["pool"], "/".join(x for x in (sh["path"], sub) if x), f"{USAGE[m['usage']]}/{m['name']}"))
        return sorted(out, key=lambda p: len(p[2]))

    def paths(self, share, places):
        """Wo diese Freigabe in Home Assistant liegt; mindestens der Teil, der dort eingehängt ist."""
        part = []
        for pool, folder, target in places:
            if pool != share["pool"]:
                continue
            rel = _inside(share["path"], folder)
            if rel is not None:
                return [target + ("/" + rel if rel else "")]
            if _inside(folder, share["path"]) is not None:
                part.append(target)
        return part

    def data(self):
        """{Benutzer-ID: [Freigaben]} oder None, solange Home Assistant die Benutzer nicht liefert."""
        names = self.app.fm._ha_auth()[1]  # noqa: SLF001
        if not names:
            return None
        places, users = self.places(), {}
        for uid in names:
            REQ.user = uid
            try:
                found = {}
                for sh, acc in self.app.fm.my_shares():
                    for path in self.paths(sh, places):
                        old = found.get(path)
                        found[path] = {"name": sh["name"], "path": path, "write": acc == "rw" or bool(old and old["write"])}
            finally:
                REQ.user = None
            if found:
                users[uid] = sorted(found.values(), key=lambda f: f["path"])
        return users

    def check(self):
        base = ha_area_path("addon_configs")
        try:
            apps = [e.name for e in os.scandir(base) if e.is_dir(follow_symlinks=False)]
        except OSError:
            return 0
        users, done = None, 0
        for name in apps:
            folder = os.path.join(base, name)
            if not os.path.lexists(os.path.join(folder, REQUEST)):
                self.written.pop(name, None)
                continue
            if users is None:
                users = self.data()
                if users is None:
                    return 0
            old = self.written.get(name)
            if old and old[0] == users and time.time() - old[1] < REFRESH:
                continue
            try:
                if self.write(folder, users):
                    self.written[name] = (users, time.time())
                    done += 1
            except OSError as err:
                log.warning("Freigaben für App %s nicht geschrieben: %s", name, err)
        return done

    @staticmethod
    def write(folder, users):
        """Nur für die anfragende App lesbar; Verknüpfungen in ihrem Ordner werden nicht verfolgt."""
        d = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            asked = os.stat(REQUEST, dir_fd=d, follow_symlinks=False)
            if not stat.S_ISREG(asked.st_mode):
                return False
            tmp = ANSWER + ".neu"
            try:
                os.unlink(tmp, dir_fd=d)
            except FileNotFoundError:
                pass
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=d)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                os.fchown(fh.fileno(), asked.st_uid, asked.st_gid)
                json.dump({"version": 1, "updated": int(time.time()), "users": users}, fh, ensure_ascii=False)
            os.replace(tmp, ANSWER, src_dir_fd=d, dst_dir_fd=d)
            return True
        finally:
            os.close(d)

    def loop(self, stop):
        while not stop.wait(EVERY):
            try:
                self.check()
            except Exception:  # noqa: BLE001
                log.exception("Freigaben für andere Apps")

    def start(self, stop):
        threading.Thread(target=self.loop, args=(stop,), daemon=True, name="app-shares").start()
