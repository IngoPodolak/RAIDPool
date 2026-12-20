"""„Auf diesem PC offline verfügbar machen“ (wie OneDrive): eine Kopie liegt in ~/RAIDPool offline, Änderungen in beide
Richtungen werden abgeglichen. Ohne Server zeigt der Dateimanager in den Server-Orten genau diese Kopien."""
import os
import shutil
import threading
import time
import urllib.parse

from . import jobs
from .conn import CONF_DIR, load_json, save_json
from .localfs import OFFLINE_DIR, server_tree_download

LIST = os.path.join(CONF_DIR, "offline.json")
STATE = os.path.join(CONF_DIR, "offline-state.json")
CONFLICT = " (Konflikt auf diesem PC)"


class Offline:
    def __init__(self, server):
        self.server = server
        self.lock = threading.RLock()
        self.items = load_json(LIST, [])
        self.bases = load_json(STATE, {})   # lokaler Pfad → [Server-Änderungszeit, lokale Änderungszeit]
        self.busy = False
        self.on_change = None
        threading.Thread(target=self._loop, daemon=True, name="offline-sync").start()

    # ------------------------------------------------------------ Orte
    @staticmethod
    def folder(root):
        return root[5:] if root.startswith("pool:") else root.replace(":", "_").replace("/", "_")

    def local_of(self, root, path):
        return os.path.join(OFFLINE_DIR, self.folder(root), *[p for p in (path or "").split("/") if p])

    def rel_in_offline(self, root, path):
        """Pfad im Ort „local:offline“ für einen Server-Pfad."""
        return "/".join([self.folder(root)] + [p for p in (path or "").split("/") if p])

    def item_of(self, root, path):
        path = (path or "").strip("/")
        for it in self.items:
            if it["root"] == root and (it["path"] == path or (it["dir"] and (not it["path"] or path.startswith(it["path"] + "/")))):
                return it
        return None

    def state_of(self, root, path):
        it = self.item_of(root, path)
        if not it or not os.path.lexists(self.local_of(root, path)):
            return None
        return "pinned" if it.get("pinned") else "local"

    def has_any_under(self, root, path):
        path = (path or "").strip("/")
        return any(it["root"] == root and (not path or it["path"] == path or it["path"].startswith(path + "/")
                                           or path.startswith(it["path"] + "/") or not it["path"]) for it in self.items)

    def annotate(self, j):
        """Listen vom Server: Dateien, die auch auf diesem PC liegen, markieren (Wolke/Haken wie bei OneDrive)."""
        root, path = j.get("root"), j.get("path") or ""
        if not root or not self.has_any_under(root, path):
            return j
        for x in j.get("items") or []:
            st = self.state_of(root, f"{path}/{x['name']}".strip("/"))
            if st:
                x["dev"] = st
        return j

    def _save(self):
        with self.lock:
            save_json(LIST, self.items)
            save_json(STATE, self.bases)

    # ------------------------------------------------------------ an/aus
    def make(self, root, paths, pinned=False):
        with self.lock:
            for p in paths:
                p = p.strip("/")
                if not self.item_of(root, p):
                    self.items.append({"root": root, "path": p, "dir": True, "pinned": pinned})
                elif pinned:
                    self.item_of(root, p)["pinned"] = True
            self._save()
        names = [p.rsplit("/", 1)[-1] for p in paths]
        job = jobs.Job("offline", names[0] if len(names) == 1 else f"{len(names)} Elemente", dest="Dieser PC")

        def run(j):
            for p in paths:
                p = p.strip("/")
                lp = self.local_of(root, p)
                server_tree_download(self.server, root, p, lp, j)
                with self.lock:
                    it = self.item_of(root, p)
                    if it and it["path"] == p:
                        it["dir"] = os.path.isdir(lp)
                self._remember_tree(lp)
            self._save()
            if self.on_change:
                self.on_change()
        job.run(run)

    def remove(self, root, paths):
        with self.lock:
            for p in paths:
                p = p.strip("/")
                self.items = [it for it in self.items if not (it["root"] == root and (it["path"] == p or it["path"].startswith(p + "/")))]
                lp = self.local_of(root, p)
                if os.path.isdir(lp):
                    shutil.rmtree(lp, ignore_errors=True)
                elif os.path.exists(lp):
                    os.remove(lp)
                for k in [k for k in self.bases if k == lp or k.startswith(lp + "/")]:
                    del self.bases[k]
            self._save()

    def _remember_tree(self, lp):
        with self.lock:
            for dp, ds, _ in os.walk(lp):
                for d in ds:
                    self.bases["D:" + os.path.join(dp, d)] = [0, 0]
            for f in self._files(lp):
                m = os.path.getmtime(f)
                self.bases[f] = [int(m), m]

    @staticmethod
    def _files(lp):
        if os.path.isdir(lp):
            for dp, _, fs in os.walk(lp):
                for f in fs:
                    if not f.endswith(".rp-part"):
                        yield os.path.join(dp, f)
        elif os.path.isfile(lp):
            yield lp

    # ------------------------------------------------------------ Abgleich in beide Richtungen
    def _loop(self):
        last_pull = 0
        while True:
            time.sleep(10)
            if not self.items or not self.server.resolve():
                continue
            try:
                full = time.time() - last_pull > 120
                self.sync(full)
                if full:
                    last_pull = time.time()
            except Exception:  # noqa: BLE001
                pass

    def sync(self, pull=True):
        if self.busy:
            return
        self.busy = True
        changed = False
        try:
            for it in list(self.items):
                changed |= self._push_local(it)
                if pull:
                    changed |= self._pull(it["root"], it["path"], it["dir"])
            self._save()
        finally:
            self.busy = False
        if changed and self.on_change:
            self.on_change()

    def _server_path(self, root, lp):
        base = os.path.join(OFFLINE_DIR, self.folder(root))
        return os.path.relpath(lp, base).replace(os.sep, "/")

    def _push_local(self, it):
        """Auf diesem PC Geändertes, Neues und Gelöschtes zum Server bringen."""
        root, changed = it["root"], False
        lp0 = self.local_of(root, it["path"])
        seen = set()
        for f in self._files(lp0):
            seen.add(f)
            m = os.path.getmtime(f)
            b = self.bases.get(f)
            if b and abs(b[1] - m) < 0.001:
                continue
            sp = self._server_path(root, f)
            parent, name = (sp.rsplit("/", 1) + [""])[:2] if "/" in sp else ("", sp)
            try:
                inf = self.server.json("GET", "/api/fm/info?" + urllib.parse.urlencode({"root": root, "path": sp}))
            except ValueError:
                inf = None
            if b and inf and int(inf.get("mtime") or 0) > b[0] + 1:   # beide geändert: PC-Fassung als Konfliktkopie behalten
                stem, ext = os.path.splitext(name)
                cname = stem + CONFLICT + ext
                self.server.upload(f, root, parent, cname, overwrite=False)
                c = os.path.join(os.path.dirname(f), cname)
                os.replace(f, c)
                self.server.download(root, sp, f)
                self.bases[f] = [int(inf["mtime"]), os.path.getmtime(f)]
                self.bases[c] = [int(time.time()), os.path.getmtime(c)]
                seen.add(c)
            else:
                self.server.upload(f, root, parent, name, overwrite=True)
                try:
                    inf = self.server.json("GET", "/api/fm/info?" + urllib.parse.urlencode({"root": root, "path": sp}))
                    self.bases[f] = [int(inf.get("mtime") or time.time()), m]
                except ValueError:
                    self.bases[f] = [int(time.time()), m]
            changed = True
        # neue (auch leere) Ordner auf diesem PC
        if os.path.isdir(lp0):
            for dp, ds, _ in os.walk(lp0):
                for d in ds:
                    full = os.path.join(dp, d)
                    if "D:" + full in self.bases:
                        continue
                    sp = self._server_path(root, full)
                    parent, name = sp.rsplit("/", 1) if "/" in sp else ("", sp)
                    try:
                        self.server.json("POST", "/api/fm/mkdir", {"root": root, "path": parent, "name": name})
                        changed = True
                    except ValueError:
                        pass   # gibt es dort schon
                    self.bases["D:" + full] = [0, 0]
        # auf diesem PC gelöscht → auf dem Server in den Papierkorb
        for k in [k for k in list(self.bases) if k.startswith("D:") and k[2:].startswith(lp0 + "/") and not os.path.exists(k[2:])]:
            if os.path.exists(os.path.dirname(k[2:])):
                try:
                    self.server.json("POST", "/api/fm/delete", {"root": root, "paths": [self._server_path(root, k[2:])]})
                except ValueError:
                    pass
            self.bases.pop(k, None)
            for f in [f for f in self.bases if f.startswith(k[2:] + "/")]:
                self.bases.pop(f, None)
            changed = True
        for k in [k for k in list(self.bases) if not k.startswith("D:") and (k == lp0 or k.startswith(lp0 + "/")) and k not in seen]:
            if not os.path.exists(k):
                try:
                    self.server.json("POST", "/api/fm/delete", {"root": root, "paths": [self._server_path(root, k)]})
                except ValueError:
                    pass
                self.bases.pop(k, None)
                changed = True
        return changed

    def _pull(self, root, path, is_dir):
        """Neueres vom Server holen; dort Gelöschtes hier entfernen (wenn hier unverändert)."""
        changed = False
        lp = self.local_of(root, path)
        if not is_dir:
            return self._pull_file(root, path, lp)
        try:
            lst = self.server.json("GET", "/api/fm/list?" + urllib.parse.urlencode({"root": root, "path": path}))
        except ValueError:
            return False   # Ordner auf dem Server weg oder kein Zugriff – Kopie bleibt
        os.makedirs(lp, exist_ok=True)
        names = set()
        for x in lst.get("items") or []:
            if x.get("online"):
                continue
            names.add(x["name"])
            sp = f"{path}/{x['name']}".strip("/")
            if x["dir"]:
                self.bases["D:" + os.path.join(lp, x["name"])] = [0, 0]
                changed |= self._pull(root, sp, True)
            else:
                changed |= self._pull_file(root, sp, os.path.join(lp, x["name"]), x)
        for n in os.listdir(lp):
            f = os.path.join(lp, n)
            if n in names or n.endswith(".rp-part"):
                continue
            if f in self.bases and os.path.isfile(f) and abs(self.bases[f][1] - os.path.getmtime(f)) < 0.001:
                os.remove(f)   # auf dem Server gelöscht, hier unverändert
                self.bases.pop(f, None)
                changed = True
            elif os.path.isdir(f) and all(k in self.bases for k in self._files(f)) and not any(
                    abs(self.bases[k][1] - os.path.getmtime(k)) > 0.001 for k in self._files(f)):
                if "D:" + f not in self.bases:
                    continue   # neuer Ordner von diesem PC – das Hochladen kümmert sich
                for k in list(self._files(f)):
                    self.bases.pop(k, None)
                for k in [k for k in self.bases if k == "D:" + f or k.startswith("D:" + f + "/")]:
                    self.bases.pop(k, None)
                shutil.rmtree(f, ignore_errors=True)
                changed = True
        return changed

    def _pull_file(self, root, sp, lf, x=None):
        if x is None:
            try:
                x = self.server.json("GET", "/api/fm/info?" + urllib.parse.urlencode({"root": root, "path": sp}))
            except ValueError:
                return False
        smt = int(x.get("mtime") or 0)
        b = self.bases.get(lf)
        if os.path.exists(lf) and b and smt <= b[0] + 1:
            return False
        if os.path.exists(lf) and b and abs(b[1] - os.path.getmtime(lf)) > 0.001:
            return False   # hier auch geändert – das Hochladen kümmert sich (Konfliktkopie)
        if os.path.exists(lf) and not b and abs(os.path.getmtime(lf) - smt) < 2 and os.path.getsize(lf) == (x.get("size") or 0):
            self.bases[lf] = [smt, os.path.getmtime(lf)]
            return False
        self.server.download(root, sp, lf)
        try:
            os.utime(lf, (time.time(), smt))
        except OSError:
            pass
        self.bases[lf] = [smt, os.path.getmtime(lf)]
        return True
