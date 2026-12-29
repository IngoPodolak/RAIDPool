"""Anbindung an Immich (Fotoverwaltung): virtuelle Ordner (Alben, Personen, Orte, Zeitachse, Favoriten, Papierkorb),
Infos zu Fotos, Suche nach Bildinhalt und Schutz der Immich-Bibliothek im Dateimanager.

Alles läuft über die Immich-Schnittstelle (API) mit einem API-Schlüssel – nicht über die Datenbank, deren Aufbau sich
mit Immich-Updates ändert. Die Fotos bleiben, wo sie liegen: Immich-Pfade werden auf die Pool-Pfade umgerechnet
(die Zuordnung lernt RAIDPool selbst über den Datei-Index)."""
import glob
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

log = logging.getLogger("nas")

TOP = [("Alben", "albums"), ("Personen", "people"), ("Orte", "places"), ("Zeitachse", "timeline"),
       ("Favoriten", "favorites"), ("Papierkorb", "trash")]
MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November",
          "Dezember"]
SYNC_EVERY = 600


def _ts(s):
    """ISO-Zeit von Immich → Unix-Zeit (localDateTime ist die Ortszeit der Aufnahme, als UTC geschrieben)."""
    if not s:
        return 0
    try:
        import datetime as dt  # noqa: PLC0415
        return int(dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())
    except ValueError:
        return 0


class Immich:
    def __init__(self, app):
        self.app = app
        self.lock = threading.RLock()
        self.assets = {}        # id -> kompakte Infos
        self.by_orig = {}       # originalPath -> id
        self.synced = 0
        self.sync_err = None
        self.views = {}         # virtueller Ordner -> {Anzeigename: asset-id}
        self.names = {}         # virtueller Ordner -> {Anzeigename: id (Album/Person) oder Wert}
        self._syncing = False
        self._auto = None
        self._nolearn = {}

    # ------------------------------------------------------------ Einstellungen und Verbindung
    def cfg(self):
        c = dict(self.app.settings.data.get("immich") or {})
        if not c.get("key") or not c.get("url"):
            auto = self.autodetect()
            if auto:
                c.setdefault("url", auto["url"])
                if not c.get("key"):
                    c["key"] = auto["key"]
                c["auto"] = True
        c.setdefault("maps", [])
        return c

    def autodetect(self):
        """Immich-App in Home Assistant mit einem API-Schlüssel in ihrem Einstellungsordner (api_key.txt)."""
        if self._auto and time.time() - self._auto[0] < 300:
            return self._auto[1]
        found = None
        try:
            from .fileman import ha_area_path  # noqa: PLC0415
            base = ha_area_path("addon_configs")
            for d in sorted(glob.glob(os.path.join(base or "/nonexistent", "*immich*"))):
                kf = os.path.join(d, "api_key.txt")
                if os.path.isfile(kf) and "power" not in os.path.basename(d):
                    key = open(kf, encoding="utf-8").read().strip()
                    if key:
                        host = os.path.basename(d).replace("_", "-")
                        found = {"url": f"http://{host}:8080", "key": key, "slug": os.path.basename(d)}
                        break
        except OSError:
            pass
        self._auto = (time.time(), found)
        return found

    def enabled(self):
        c = self.cfg()
        return bool(c.get("url") and c.get("key") and not c.get("off"))

    def set_config(self, body):
        with self.app.settings.lock:
            c = dict(self.app.settings.data.get("immich") or {})
            for k in ("url", "key"):
                if k in body:
                    v = (body.get(k) or "").strip().rstrip("/")
                    if v:
                        c[k] = v
                    else:
                        c.pop(k, None)
            if "off" in body:
                c["off"] = bool(body["off"])
            self.app.settings.data["immich"] = c
            self.app.settings.save()
        self.synced = 0
        return self.status()

    def status(self):
        c = self.cfg()
        out = {"enabled": self.enabled(), "url": c.get("url") or "", "auto": bool(c.get("auto")),
               "has_key": bool(c.get("key")), "off": bool(c.get("off")), "assets": len(self.assets),
               "synced": self.synced, "error": self.sync_err, "libs": self.libraries()}
        if self.enabled():
            try:
                v = self._get("/server/version", timeout=5)
                out["version"] = f"{v.get('major')}.{v.get('minor')}.{v.get('patch')}"
                out["ok"] = True
            except Exception as err:  # noqa: BLE001
                out["ok"] = False
                out["error"] = str(err)
        return out

    def _req(self, method, path, body=None, timeout=30, raw=False):
        c = self.cfg()
        if not (c.get("url") and c.get("key")):
            raise ValueError("Immich ist nicht verbunden")
        url = c["url"].rstrip("/") + "/api" + path
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method,
                                     headers={"x-api-key": c["key"], "Accept": "application/json",
                                              **({"Content-Type": "application/json"} if data is not None else {})})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                b = r.read()
                if raw:
                    return b, r.headers.get("Content-Type") or "image/jpeg"
                return json.loads(b) if b else None
        except urllib.error.HTTPError as err:
            msg = err.read()[:300].decode("utf-8", "replace")
            raise ValueError(f"Immich antwortet mit Fehler {err.code}: {msg}") from err
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            raise ValueError(f"Immich nicht erreichbar: {err}") from err

    def _get(self, path, **kw):
        return self._req("GET", path, **kw)

    def _post(self, path, body, **kw):
        return self._req("POST", path, body, **kw)

    def _search(self, crit, limit=20000):
        """Alle Treffer einer Metadaten-Suche (seitenweise)."""
        out, page = [], 1
        while len(out) < limit:
            r = self._post("/search/metadata", dict(crit, page=page, size=1000, withExif=True), timeout=60)
            a = (r or {}).get("assets") or {}
            out += a.get("items") or []
            nxt = a.get("nextPage")
            if not nxt:
                break
            page = int(nxt)
        return out

    # ------------------------------------------------------------ Abgleich: alle Fotos mit Pfad und Zustand
    def ensure_sync(self, wait=False):
        if not self.enabled():
            return
        if time.time() - self.synced < SYNC_EVERY and self.assets:
            return
        if wait and not self.synced:
            self.sync()
        elif not self._syncing:
            threading.Thread(target=self.sync, daemon=True, name="immich-sync").start()

    def sync(self):
        if self._syncing:
            while self._syncing:
                time.sleep(0.5)
            return
        self._syncing = True
        try:
            items = self._search({"withDeleted": True}, limit=500000)
            assets, by_orig = {}, {}
            for a in items:
                assets[a["id"]] = self._compact(a)
                by_orig[a.get("originalPath") or ""] = a["id"]
            with self.lock:
                self.assets, self.by_orig = assets, by_orig
            self.synced = time.time()
            self.sync_err = None
        except Exception as err:  # noqa: BLE001
            self.sync_err = str(err)
            log.warning("Immich-Abgleich: %s", err)
        finally:
            self._syncing = False

    @staticmethod
    def _compact(a):
        ex = a.get("exifInfo") or {}
        return {"id": a["id"], "orig": a.get("originalPath") or "", "name": a.get("originalFileName") or "",
                "type": a.get("type"), "fav": bool(a.get("isFavorite")), "trash": bool(a.get("isTrashed")),
                "taken": _ts(a.get("localDateTime") or a.get("fileCreatedAt")),
                "size": ex.get("fileSizeInByte"), "w": ex.get("exifImageWidth"), "h": ex.get("exifImageHeight"),
                "camera": " ".join(x for x in (ex.get("make"), ex.get("model")) if x) or None,
                "country": ex.get("country"), "city": ex.get("city")}

    def _remember(self, a):
        c = self._compact(a)
        with self.lock:
            self.assets[c["id"]] = c
            self.by_orig[c["orig"]] = c["id"]
        return c

    # ------------------------------------------------------------ Pfade Immich <-> Pool
    def _maps(self):
        return self.cfg().get("maps") or []

    def to_pool(self, orig):
        """Immich-Pfad → (Pool-ID, relativer Pfad) oder None."""
        if not orig:
            return None
        for m in sorted(self._maps(), key=lambda m: -len(m["imm"])):
            if orig == m["imm"] or orig.startswith(m["imm"] + "/"):
                rest = orig[len(m["imm"]):].lstrip("/")
                return m["pool"], "/".join(x for x in (m["path"], rest) if x)
        return self._learn(orig)

    def to_immich(self, pid, rel):
        """Pool-Pfad → Immich-Pfad (falls dieser Ort zu Immich gehört)."""
        for m in sorted(self._maps(), key=lambda m: -len(m["path"])):
            if m["pool"] != pid:
                continue
            if not m["path"] or rel == m["path"] or rel.startswith(m["path"] + "/"):
                rest = rel[len(m["path"]):].lstrip("/") if m["path"] else rel
                return "/".join(x for x in (m["imm"], rest) if x)
        return None

    def _learn(self, orig):
        """Zuordnung Immich-Ordner → Pool-Ordner über den Datei-Index herausfinden (einmalig je Ordner)."""
        name = orig.rsplit("/", 1)[-1]
        d = orig.rsplit("/", 1)[0]
        if not name or time.time() - self._nolearn.get(d, 0) < 600:
            return None
        pools = [p["id"] for p in self.app.settings.data.get("pools") or []]
        try:
            rows = self.app.index.search(pools, name, limit=60)
        except Exception:  # noqa: BLE001
            return None
        ip = orig.strip("/").split("/")
        best = None
        for r in rows:
            if r.get("dir") or r["path"].rsplit("/", 1)[-1] != name:
                continue
            rp = r["path"].split("/")
            k = 0
            while k < min(len(ip), len(rp)) and ip[-1 - k] == rp[-1 - k]:
                k += 1
            if k >= 2 and (not best or k > best[0]):
                best = (k, r["pool"], rp)
        if not best:
            self._nolearn[d] = time.time()
            return None
        k, pid, rp = best
        imm = "/" + "/".join(ip[:-k]) if len(ip) > k else ""
        # ganzen Teil oberhalb der gemeinsamen Ordner zuordnen
        m = {"imm": imm, "pool": pid, "path": "/".join(rp[:-k])}
        with self.app.settings.lock:
            c = dict(self.app.settings.data.get("immich") or {})
            maps = [x for x in c.get("maps") or [] if x["imm"] != m["imm"]]
            maps.append(m)
            c["maps"] = maps
            self.app.settings.data["immich"] = c
            self.app.settings.save()
        log.info("Immich: %s entspricht %s:%s", m["imm"], pid, m["path"])
        return pid, "/".join(rp)

    def libraries(self):
        """Pool-Ordner, die zu Immich gehören (für Hinweise im Dateimanager).
        Nur die Unterordner, in denen Immich wirklich Fotos hat – liegt die Bibliothek z. B. im Bilder-Ordner,
        gehören daneben liegende Ordner (alte Originale, Unsortiertes) nicht zu Immich."""
        with self.lock:
            origs = list(self.by_orig)
        out = []
        for m in self._maps():
            pre = m["imm"].rstrip("/") + "/"
            tops = {o[len(pre):].split("/", 1)[0] for o in origs if o.startswith(pre) and "/" in o[len(pre):]}
            if not origs or not tops:   # noch nicht abgeglichen: vorsichtshalber der ganze Ort
                out.append({"root": "pool:" + m["pool"], "path": m["path"]})
                continue
            for t in sorted(tops):
                out.append({"root": "pool:" + m["pool"], "path": "/".join(x for x in (m["path"], t) if x)})
        return out

    def asset_at(self, pid, rel):
        """Immich-Foto an diesem Pool-Pfad (oder None)."""
        if not self.enabled():
            return None
        imm = self.to_immich(pid, rel)
        if not imm:
            return None
        self.ensure_sync(wait=True)
        aid = self.by_orig.get(imm)
        return self.assets.get(aid) if aid else None

    def assets_under(self, pid, rel):
        imm = self.to_immich(pid, rel)
        if not imm:
            return []
        self.ensure_sync()
        self.ensure_sync(wait=True)
        pre = imm.rstrip("/") + "/"
        return [a for o, i in list(self.by_orig.items()) if o.startswith(pre) for a in [self.assets.get(i)] if a]

    def hidden_names(self, pid, rel):
        """Namen von Fotos in diesem Pool-Ordner, die in Immich im Papierkorb liegen (im Dateimanager ausblenden)."""
        if not self.enabled() or not self.to_immich(pid, rel):
            return set()
        imm = self.to_immich(pid, rel).rstrip("/") + "/"
        out = set()
        for o, i in list(self.by_orig.items()):
            if o.startswith(imm) and "/" not in o[len(imm):]:
                a = self.assets.get(i)
                if a and a["trash"]:
                    out.add(o[len(imm):])
        return out

    # ------------------------------------------------------------ virtuelle Ordner
    def _uniq(self, names, base):
        n, i = base, 2
        while n in names:
            root, ext = os.path.splitext(base)
            n = f"{root} ({i}){ext}"
            i += 1
        return n

    def _asset_items(self, view, assets):
        items, names = [], {}
        for a in assets:
            c = a if "orig" in a else self._remember(a)
            loc = self.to_pool(c["orig"])
            nm = self._uniq(names, (loc[1].rsplit("/", 1)[-1] if loc else c["name"]) or c["id"])
            names[nm] = c["id"]
            kind = "video" if c["type"] == "VIDEO" else "image"
            items.append({"name": nm, "dir": False, "size": c.get("size"), "mtime": c["taken"], "ctime": c["taken"],
                          "atime": c["taken"], "kind": kind, "hidden": False, "imm": c["id"], "fav": c["fav"],
                          "taken": c["taken"], "w": c.get("w"), "h": c.get("h"), "camera": c.get("camera"),
                          "src": {"root": "pool:" + loc[0], "path": loc[1]} if loc else None})
        with self.lock:
            self.views[view] = names
        return items

    def _dir(self, name, **kw):
        return dict({"name": name, "dir": True, "size": None, "mtime": 0, "ctime": 0, "atime": 0, "kind": "folder",
                     "hidden": False}, **kw)

    def list(self, path):
        if not self.enabled():
            raise ValueError("Immich ist nicht verbunden – bitte in den Einstellungen einrichten")
        parts = [p for p in (path or "").split("/") if p]
        if not parts:
            return [self._dir(n, ik=k) for n, k in TOP]
        top = parts[0]
        if top == "Alben":
            als = self._get("/albums") or []
            if len(parts) == 1:
                out, ids = [], {}
                for a in sorted(als, key=lambda a: a.get("albumName", "").casefold()):
                    nm = self._uniq(ids, a.get("albumName") or "Album")
                    ids[nm] = a["id"]
                    out.append(self._dir(nm, cover=a.get("albumThumbnailAssetId"), count=a.get("assetCount"),
                                         mtime=_ts(a.get("endDate") or a.get("updatedAt")), imm_album=a["id"],
                                         sub=_year_range(a.get("startDate"), a.get("endDate"))))
                with self.lock:
                    self.names["Alben"] = ids
                return out
            aid = self._name_id("Alben", parts[1])
            a = self._get(f"/albums/{aid}") or {}
            assets = a.get("assets")
            if assets is None or (not assets and a.get("assetCount")):
                assets = self._search({"albumIds": [aid]})
            return self._asset_items(path, sorted(assets, key=lambda x: x.get("localDateTime") or ""))
        if top == "Personen":
            if len(parts) == 1:
                ppl, page = [], 1
                while page < 20:
                    r = self._get("/people?" + urllib.parse.urlencode({"withHidden": "false", "page": page, "size": 500})) or {}
                    ppl += r.get("people") or []
                    if not r.get("hasNextPage"):
                        break
                    page += 1
                out, ids = [], {}
                named = [p for p in ppl if p.get("name")]
                for p in sorted(named, key=lambda p: p["name"].casefold()) + [p for p in ppl if not p.get("name")][:60]:
                    nm = self._uniq(ids, p.get("name") or "Unbenannt")
                    ids[nm] = p["id"]
                    out.append(self._dir(nm, face=p["id"], named=bool(p.get("name"))))
                with self.lock:
                    self.names["Personen"] = ids
                return out
            pid = self._name_id("Personen", parts[1])
            return self._asset_items(path, self._search({"personIds": [pid]}))
        if top == "Orte":
            if len(parts) == 1:
                cs = self._get("/search/suggestions?type=country") or []
                return [self._dir(c) for c in sorted(x for x in cs if x)]
            if len(parts) == 2:
                cities = self._get("/search/suggestions?" + urllib.parse.urlencode({"type": "city", "country": parts[1]})) or []
                return [self._dir(c) for c in sorted(x for x in cities if x)]
            return self._asset_items(path, self._search({"country": parts[1], "city": parts[2]}))
        self.ensure_sync(wait=True)
        live = [a for a in self.assets.values() if not a["trash"]]
        if top == "Zeitachse":
            if len(parts) == 1:
                years = {}
                for a in live:
                    y = time.gmtime(a["taken"]).tm_year if a["taken"] else 0
                    years.setdefault(y, []).append(a)
                return [self._dir(str(y) if y else "Ohne Datum", count=len(v),
                                  cover=max(v, key=lambda a: a["taken"])["id"], mtime=max(a["taken"] for a in v))
                        for y, v in sorted(years.items(), reverse=True)]
            y = parts[1]
            sel = [a for a in live if (str(time.gmtime(a["taken"]).tm_year) if a["taken"] else "Ohne Datum") == y]
            return self._asset_items(path, sorted(sel, key=lambda a: a["taken"]))
        if top == "Favoriten":
            return self._asset_items(path, sorted((a for a in live if a["fav"]), key=lambda a: a["taken"]))
        if top == "Papierkorb":
            return self._asset_items(path, [a for a in self.assets.values() if a["trash"]])
        if top == "Suche":
            return self._asset_items(path, self._smart(parts[1] if len(parts) > 1 else ""))
        raise ValueError("Nicht gefunden")

    def _name_id(self, top, name):
        ids = self.names.get(top)
        if not ids or name not in ids:
            self.list(top)
            ids = self.names.get(top) or {}
        if name not in ids:
            raise ValueError("Nicht gefunden")
        return ids[name]

    def resolve(self, path):
        """Datei in einem virtuellen Ordner → (Pool-ID, Pool-Pfad, Asset-ID)."""
        parent, _, name = (path or "").rpartition("/")
        if parent not in self.views:
            self.list(parent)
        aid = (self.views.get(parent) or {}).get(name)
        if not aid:
            raise ValueError("Nicht gefunden")
        a = self.assets.get(aid) or self._remember(self._get(f"/assets/{aid}"))
        loc = self.to_pool(a["orig"])
        if not loc:
            raise ValueError("Die Datei dieses Fotos liegt nicht in einem Pool")
        return loc[0], loc[1], aid

    # ------------------------------------------------------------ Vorschaubilder, Infos, Suche
    def thumb(self, aid=None, person=None, size=320):
        if person:
            return self._req("GET", f"/people/{person}/thumbnail", raw=True)
        return self._req("GET", f"/assets/{aid}/thumbnail?size={'preview' if size > 320 else 'thumbnail'}", raw=True)

    def markers(self):
        """Fotos mit Ort als [Kennung, Breite, Länge] – für die Karte, eine Viertelstunde gemerkt."""
        hit = getattr(self, "_marks", None)
        if hit and time.time() - hit[0] < 900:
            return hit[1]
        got = [[m["id"], round(m["lat"], 5), round(m["lon"], 5)] for m in self._get("/map/markers?isArchived=false", timeout=60) or []
               if isinstance(m.get("lat"), (int, float)) and isinstance(m.get("lon"), (int, float))]
        self._marks = (time.time(), got)
        return got

    def about(self, aid):
        """Kurze Angaben zu einem Foto: Zeit, Ort, Art und – wenn es im Pool liegt – die Datei."""
        if not re.fullmatch(r"[0-9a-f-]{36}", aid or ""):
            raise ValueError("Nicht gefunden")
        a = self._get(f"/assets/{aid}") or {}
        ex = a.get("exifInfo") or {}
        loc = self.to_pool(a.get("originalPath"))
        return {"id": aid, "name": a.get("originalFileName") or "", "when": a.get("localDateTime") or a.get("fileCreatedAt") or "", "video": a.get("type") == "VIDEO",
                "city": ex.get("city") or "", "country": ex.get("country") or "", "root": "pool:" + loc[0] if loc else "", "path": loc[1] if loc else ""}

    def info(self, aid):
        a = self._get(f"/assets/{aid}") or {}
        self._remember(a)
        ex = a.get("exifInfo") or {}
        try:
            albums = [x.get("albumName") for x in self._get("/albums?" + urllib.parse.urlencode({"assetId": aid})) or []]
        except ValueError:
            albums = []
        return {"id": aid, "fav": bool(a.get("isFavorite")), "trash": bool(a.get("isTrashed")),
                "rating": ex.get("rating"), "albums": [x for x in albums if x],
                "people": [{"id": p["id"], "name": p.get("name") or ""} for p in a.get("people") or [] if not p.get("isHidden")],
                "city": ex.get("city"), "state": ex.get("state"), "country": ex.get("country"),
                "lat": ex.get("latitude"), "lon": ex.get("longitude"),
                "tags": [t.get("value") or t.get("name") for t in a.get("tags") or []],
                "desc": ex.get("description") or ""}

    def _smart(self, q, size=200):
        if not q.strip():
            return []
        r = self._post("/search/smart", {"query": q, "size": size, "withExif": True}, timeout=60) or {}
        return ((r.get("assets") or {}).get("items")) or []

    def smart_hits(self, q, pid=None, prefix=""):
        """Treffer der Suche nach Bildinhalt als Pool-Pfade (für die normale Suche)."""
        out = []
        for a in self._smart(q):
            c = self._remember(a)
            loc = self.to_pool(c["orig"])
            if not loc or (pid and loc[0] != pid) or (prefix and not (loc[1] + "/").startswith(prefix.strip("/") + "/")):
                continue
            out.append({"pool": loc[0], "path": loc[1], "name": loc[1].rsplit("/", 1)[-1], "size": c.get("size"),
                        "mtime": c["taken"], "kind": "video" if c["type"] == "VIDEO" else "image"})
        return out

    # ------------------------------------------------------------ Änderungen über Immich (Schutz der Bibliothek)
    def trash(self, ids):
        if ids:
            self._req("DELETE", "/assets", {"ids": list(ids), "force": False})
            with self.lock:
                for i in ids:
                    if i in self.assets:
                        self.assets[i]["trash"] = True

    def favorite(self, aid, on):
        self._req("PUT", "/assets", {"ids": [aid], "isFavorite": bool(on)})
        with self.lock:
            if aid in self.assets:
                self.assets[aid]["fav"] = bool(on)
        return {"ok": True, "fav": bool(on)}

    def restore(self, ids):
        if ids:
            self._post("/trash/restore/assets", {"ids": list(ids)})
            with self.lock:
                for i in ids:
                    if i in self.assets:
                        self.assets[i]["trash"] = False

    def album_of_folder(self, pid, rel):
        """Album, dessen Dateien in diesem Pool-Ordner liegen (über ein Foto darin), sonst über den Ordnernamen."""
        for a in self.assets_under(pid, rel)[:5]:
            try:
                als = self._get("/albums?" + urllib.parse.urlencode({"assetId": a["id"]})) or []
            except ValueError:
                continue
            if als:
                return als[0]
        name = rel.rsplit("/", 1)[-1]
        for a in self._get("/albums") or []:
            if a.get("albumName") == name:
                return a
        return None

    def rename_album(self, album_id, name):
        self._req("PATCH", f"/albums/{album_id}", {"albumName": name})
        self.migrate()

    def move_to_album(self, ids, dest_album, src_album=None, keep=False):
        ids = list(ids)
        self._req("PUT", f"/albums/{dest_album}/assets", {"ids": ids})
        if src_album and not keep and src_album != dest_album:
            self._req("DELETE", f"/albums/{src_album}/assets", {"ids": ids})
        self.migrate()

    def migrate(self):
        """Immich legt die Dateien neu ab (Albumordner/Dateinamen) – nach Umbenennen und Album-Wechsel."""
        try:
            self._req("PUT", "/jobs/storageTemplateMigration", {"command": "start", "force": False}, timeout=15)
        except ValueError as err:
            log.info("Immich: Einsortieren nicht gestartet: %s", err)
        self.synced = 0


def _year_range(a, b):
    ya, yb = (_ts(a), _ts(b))
    if not ya:
        return ""
    y1, y2 = time.gmtime(ya).tm_year, time.gmtime(yb or ya).tm_year
    return str(y1) if y1 == y2 else f"{y1}–{y2}"
