"""Mediatheken im Dateimanager – Plex (Filme, Serien) und Siteloader (Darsteller, Zeitachse), aufgebaut wie Immich.

Die Daten kommen über die Schnittstellen der Apps (nicht über deren Datenbanken, deren Aufbau sich mit Updates ändert).
Die Dateien bleiben, wo sie liegen: Pfade der Apps werden auf die Pool-Pfade umgerechnet – die Zuordnung lernt RAIDPool
selbst über den Datei-Index. Ziehen auf einen Film oder eine Serie sortiert wie der Download-Eingang ein, Ziehen auf
einen Darsteller übergibt die Dateien an Siteloader (Prüfung auf Doppelte, Umbenennen, Einsortieren)."""
import glob
import json
import logging
import os
import re
import secrets
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from .plexview import PlexView, image_key

log = logging.getLogger("nas")

SYNC_EVERY = 600
MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November",
          "Dezember"]


def _uniq(names, base):
    n, i = base, 2
    while n in names:
        root, ext = os.path.splitext(base)
        n = f"{root} ({i}){ext}" if ext and len(ext) <= 5 else f"{base} ({i})"
        i += 1
    return n


def _clean(s):
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", str(s or "")).strip(" .") or "Unbenannt"


def _kind(name):
    e = os.path.splitext(name)[1].lower()
    if e in (".mp4", ".mkv", ".avi", ".mov", ".m4v", ".wmv", ".webm", ".ts", ".m2ts", ".mpg", ".mpeg", ".flv"):
        return "video"
    if e in (".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".bmp", ".tif", ".tiff", ".avif"):
        return "image"
    if e in (".mp3", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wav"):
        return "audio"
    return "file"


class MediaLib:
    """Gemeinsamer Teil: Einstellungen, Pfad-Zuordnung App ↔ Pool, virtuelle Ordner."""
    key = ""          # Wurzel im Dateimanager und Schlüssel in den Einstellungen
    title = ""
    icon = "video"
    virtual = False   # True: Dateien liegen nicht im Pool, nur lesen (Paperless)

    def __init__(self, app):
        self.app = app
        self.lock = threading.RLock()
        self.views = {}       # virtueller Ordner -> {Anzeigename: Pfad der Datei in der App}
        self.synced = 0
        self.sync_err = None
        self._syncing = False
        self._auto = None
        self._nolearn = {}

    # ------------------------------------------------------------ Einstellungen
    def autodetect(self):
        return None

    def cfg(self):
        c = dict(self.app.settings.data.get(self.key) or {})
        if not c.get("url") or not c.get("token"):
            auto = self.autodetect()
            if auto:
                c.setdefault("url", auto["url"])
                if not c.get("token"):
                    c["token"] = auto["token"]
                c["auto"] = True
        c.setdefault("maps", [])
        return c

    def enabled(self):
        c = self.cfg()
        return bool(c.get("url") and c.get("token") and not c.get("off"))

    def set_config(self, body):
        with self.app.settings.lock:
            c = dict(self.app.settings.data.get(self.key) or {})
            for k in ("url", "token"):
                if k in body:
                    v = (body.get(k) or "").strip().rstrip("/")
                    if v:
                        c[k] = v
                    else:
                        c.pop(k, None)
            if "off" in body:
                c["off"] = bool(body["off"])
            self.app.settings.data[self.key] = c
            self.app.settings.save()
        self._auto = None
        self.synced = 0
        return self.status()

    def status(self):
        c = self.cfg()
        out = {"enabled": self.enabled(), "url": c.get("url") or "", "auto": bool(c.get("auto")),
               "has_key": bool(c.get("token")), "off": bool(c.get("off")), "synced": self.synced,
               "error": self.sync_err, "libs": self.libraries(), "count": self.count()}
        if self.enabled():
            try:
                out["version"] = self.version()
                out["ok"] = True
            except Exception as err:  # noqa: BLE001
                out["ok"] = False
                out["error"] = str(err)
        return out

    def count(self):
        return 0

    def version(self):
        return ""

    def _http(self, url, headers, timeout=30, raw=False, method="GET", body=None):
        plain = isinstance(body, bytes)   # Bilder gehen unverändert hinaus
        data = body if plain else json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method,
                                     headers={**headers, **({"Content-Type": "application/octet-stream" if plain else "application/json"} if data is not None else {})})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
                b = r.read()
                if raw:
                    return b, r.headers.get("Content-Type") or "image/jpeg"
                return json.loads(b) if b else None
        except urllib.error.HTTPError as err:
            msg = err.read()[:300].decode("utf-8", "replace")
            try:
                msg = json.loads(msg).get("error") or msg
            except (ValueError, AttributeError):
                pass
            raise ValueError(f"{self.title} antwortet mit Fehler {err.code}: {msg}") from err
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            raise ValueError(f"{self.title} nicht erreichbar: {err}") from err

    # ------------------------------------------------------------ Abgleich
    def ensure_sync(self, wait=False):
        if not self.enabled():
            return
        if time.time() - self.synced < SYNC_EVERY and self.synced:
            return
        if wait and not self.synced:
            self.sync()
        elif not self._syncing:
            threading.Thread(target=self.sync, daemon=True, name=self.key + "-sync").start()

    def sync(self):
        if self._syncing:
            while self._syncing:
                time.sleep(0.5)
            return
        self._syncing = True
        try:
            self._load()
            self.synced = time.time()
            self.sync_err = None
            with self.lock:
                self.views = {}
        except Exception as err:  # noqa: BLE001
            self.sync_err = str(err)
            log.warning("%s-Abgleich: %s", self.title, err)
        finally:
            self._syncing = False

    def _load(self):
        raise NotImplementedError

    # ------------------------------------------------------------ Pfade App <-> Pool
    def _maps(self):
        return self.cfg().get("maps") or []

    def to_pool(self, orig):
        """Pfad in der App → (Pool-ID, relativer Pfad) oder None."""
        if not orig:
            return None
        for m in sorted(self._maps(), key=lambda m: -len(m["app"])):
            if orig == m["app"] or orig.startswith(m["app"] + "/"):
                rest = orig[len(m["app"]):].lstrip("/")
                return m["pool"], "/".join(x for x in (m["path"], rest) if x)
        return self._learn(orig)

    def to_app(self, pid, rel):
        for m in sorted(self._maps(), key=lambda m: -len(m["path"])):
            if m["pool"] != pid:
                continue
            if not m["path"] or rel == m["path"] or rel.startswith(m["path"] + "/"):
                rest = rel[len(m["path"]):].lstrip("/") if m["path"] else rel
                return "/".join(x for x in (m["app"], rest) if x)
        return None

    def _learn(self, orig):
        """Zuordnung App-Ordner → Pool-Ordner über den Datei-Index (einmal je Ordner)."""
        name = orig.rsplit("/", 1)[-1]
        d = orig.rsplit("/", 1)[0]
        if not name or "." not in name or time.time() - self._nolearn.get(d, 0) < 600:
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
        app_pre = "/" + "/".join(ip[:-k]) if len(ip) > k else ""
        m = {"app": app_pre, "pool": pid, "path": "/".join(rp[:-k])}
        with self.app.settings.lock:
            c = dict(self.app.settings.data.get(self.key) or {})
            c["maps"] = [x for x in c.get("maps") or [] if x["app"] != m["app"]] + [m]
            self.app.settings.data[self.key] = c
            self.app.settings.save()
        log.info("%s: %s entspricht %s:%s", self.title, m["app"], pid, m["path"])
        return pid, "/".join(rp)

    def libraries(self):
        return [{"root": "pool:" + m["pool"], "path": m["path"]} for m in self._maps()]

    # ------------------------------------------------------------ virtuelle Ordner
    @staticmethod
    def _dir(name, **kw):
        return dict({"name": name, "dir": True, "size": None, "mtime": 0, "ctime": 0, "atime": 0, "kind": "folder",
                     "hidden": False}, **kw)

    def _file(self, view, names, name, app_path, **kw):
        nm = _uniq(names, _clean(name))
        names[nm] = app_path
        t = kw.pop("mtime", 0) or 0
        return dict({"name": nm, "dir": False, "size": None, "mtime": t, "ctime": t, "atime": t, "kind": _kind(nm),
                     "hidden": False}, **kw)

    def _remember(self, view, names):
        with self.lock:
            self.views[view] = names

    def listing(self, path):
        """→ (Einträge, Infos für die Oberfläche: Filter, Ablegen erlaubt, Kopf)."""
        raise NotImplementedError

    def list(self, path):
        if not self.enabled():
            raise ValueError(f"{self.title} ist nicht verbunden – bitte in den Einstellungen einrichten")
        self.ensure_sync(wait=True)
        return self.listing((path or "").strip("/"))

    def is_file(self, path):
        parent, _, name = (path or "").strip("/").rpartition("/")
        if not name:
            return False
        if parent not in self.views:
            try:
                self.list(parent)
            except ValueError:
                return False
        return name in (self.views.get(parent) or {})

    def resolve(self, path):
        """Datei in einem virtuellen Ordner → (Pool-ID, Pool-Pfad)."""
        parent, _, name = (path or "").strip("/").rpartition("/")
        if parent not in self.views:
            self.list(parent)
        app_path = (self.views.get(parent) or {}).get(name)
        if not app_path:
            raise ValueError("Nicht gefunden")
        loc = self.to_pool(app_path)
        if not loc:
            raise ValueError(f"Die Datei liegt nicht in einem Pool ({app_path})")
        return loc

    def thumb(self, key, size=320):
        raise NotImplementedError

    def info(self, path):
        return None

    def search(self, q):
        return []

    def drop(self, path, sources, password=None):
        raise ValueError("Hier kann nichts abgelegt werden")

    # gemeinsam für das Ablegen: Pool-Ort einer Quelle
    def _src_loc(self, it):
        fm = self.app.fm
        root, p = it.get("root"), it.get("path")
        if root in getattr(self.app, "libs", {}):
            pid, rel = self.app.libs[root].resolve(p)
            return pid, rel
        _, full, _ = fm.resolve(root, p)
        loc = fm._pool_of(full)  # noqa: SLF001
        if not loc:
            raise ValueError(f"„{os.path.basename(full)}“ liegt nicht in einem Pool")
        return loc[0].split(":", 1)[1], loc[1]

    def _pool_root(self, pid):
        return self.app.fm.resolve("pool:" + pid, "", allow_top=True)[0]


# ================================================================== Plex
class Plex(MediaLib):
    key = "plex"
    title = "Plex"
    icon = "video"

    def __init__(self, app):
        super().__init__(app)
        self.sections = {}    # key -> {key, title, type, locations}
        self.movies = {}
        self.shows = {}
        self.seasons = {}
        self.episodes = {}
        self.view = PlexView(self)

    def autodetect(self):
        """Plex-App in Home Assistant: Zugangsschlüssel aus deren Einstellungsdatei (Preferences.xml)."""
        if self._auto and time.time() - self._auto[0] < 300:
            return self._auto[1]
        found = None
        try:
            from .fileman import ha_area_path  # noqa: PLC0415
            cands = []
            for area, pat in (("share", "*/Library/Application Support/Plex Media Server/Preferences.xml"),
                              ("share", "Library/Application Support/Plex Media Server/Preferences.xml"),
                              ("addon_configs", "*plex*/Library/Application Support/Plex Media Server/Preferences.xml"),
                              ("addon_configs", "*plex*/Plex Media Server/Preferences.xml")):
                base = ha_area_path(area)
                if base:
                    cands += glob.glob(os.path.join(base, pat))
            for f in cands:
                tok = ET.parse(f).getroot().get("PlexOnlineToken")
                if tok:
                    for url in ("http://127.0.0.1:32400", "http://172.30.32.1:32400", "http://homeassistant:32400"):
                        try:
                            self._http(url + "/identity", {"Accept": "application/json", "X-Plex-Token": tok}, timeout=3)
                            found = {"url": url, "token": tok}
                            break
                        except ValueError:
                            continue
                    if found:
                        break
        except (OSError, ET.ParseError) as err:
            log.debug("Plex suchen: %s", err)
        self._auto = (time.time(), found)
        return found

    def _get(self, endpoint, timeout=60, raw=False, token=None, **params):
        """„token“: Zugang eines Benutzers (plexuser.py), sonst der des Servers."""
        c = self.cfg()
        if not (c.get("url") and c.get("token")):
            raise ValueError("Plex ist nicht verbunden")
        url = c["url"].rstrip("/") + endpoint + ("?" + urllib.parse.urlencode(params) if params else "")
        return self._http(url, {"Accept": "application/json", "X-Plex-Token": token or c["token"]}, timeout=timeout, raw=raw)

    def send(self, method, endpoint, data=None, token=None, **params):
        """Änderung an Plex. Die Antwort ist nicht immer JSON, dann zählt nur, dass es geklappt hat."""
        c = self.cfg()
        if not (c.get("url") and c.get("token")):
            raise ValueError("Plex ist nicht verbunden")
        url = c["url"].rstrip("/") + endpoint + ("?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote) if params else "")
        b, _ = self._http(url, {"Accept": "application/json", "X-Plex-Token": token or c["token"]}, timeout=60, raw=True, method=method, body=data)
        try:
            return json.loads(b) if b else None
        except ValueError:
            return None

    def version(self):
        return ((self._get("/identity", timeout=5) or {}).get("MediaContainer") or {}).get("version", "")

    def count(self):
        return len(self.movies) + len(self.episodes)

    @staticmethod
    def _md(r):
        return ((r or {}).get("MediaContainer") or {}).get("Metadata") or []

    @staticmethod
    def _files(m):
        out = []
        for md in m.get("Media") or []:
            for p in md.get("Part") or []:
                if p.get("file"):
                    out.append({"file": p["file"], "size": p.get("size"), "res": md.get("videoResolution")})
        return out

    def _load(self):
        secs = {}
        movies, shows, seasons, episodes = {}, {}, {}, {}
        for d in ((self._get("/library/sections") or {}).get("MediaContainer") or {}).get("Directory") or []:
            if d.get("type") not in ("movie", "show"):
                continue
            k = str(d["key"])
            secs[k] = {"key": k, "title": d.get("title") or k, "type": d["type"],
                       "locations": [x.get("path") for x in d.get("Location") or [] if x.get("path")]}
            if d["type"] == "movie":
                for m in self._md(self._get(f"/library/sections/{k}/all", type=1)):
                    movies[str(m["ratingKey"])] = {
                        "rk": str(m["ratingKey"]), "sec": k, "title": m.get("title") or "", "year": m.get("year"),
                        "thumb": m.get("thumb"), "added": m.get("addedAt") or 0, "seen": bool(m.get("viewCount")),
                        "genres": [g.get("tag") for g in m.get("Genre") or [] if g.get("tag")],
                        "rating": m.get("audienceRating") or m.get("rating"), "dur": (m.get("duration") or 0) // 1000,
                        "summary": m.get("summary") or "", "files": self._files(m), "edition": m.get("editionTitle")}
            else:
                for s in self._md(self._get(f"/library/sections/{k}/all", type=2)):
                    shows[str(s["ratingKey"])] = {
                        "rk": str(s["ratingKey"]), "sec": k, "title": s.get("title") or "", "year": s.get("year"),
                        "thumb": s.get("thumb"), "added": s.get("addedAt") or 0, "leaf": s.get("leafCount") or 0,
                        "viewed": s.get("viewedLeafCount") or 0, "seasons": s.get("childCount") or 0,
                        "genres": [g.get("tag") for g in s.get("Genre") or [] if g.get("tag")],
                        "rating": s.get("audienceRating") or s.get("rating"), "summary": s.get("summary") or ""}
                for s in self._md(self._get(f"/library/sections/{k}/all", type=3)):
                    seasons[str(s["ratingKey"])] = {"rk": str(s["ratingKey"]), "show": str(s.get("parentRatingKey")),
                                                    "index": s.get("index") or 0, "thumb": s.get("thumb"),
                                                    "title": s.get("title") or ""}
                for e in self._md(self._get(f"/library/sections/{k}/all", type=4, timeout=180)):
                    episodes[str(e["ratingKey"])] = {
                        "rk": str(e["ratingKey"]), "show": str(e.get("grandparentRatingKey")),
                        "season": e.get("parentIndex") or 0, "index": e.get("index") or 0, "title": e.get("title") or "",
                        "thumb": e.get("thumb"), "added": e.get("addedAt") or 0, "seen": bool(e.get("viewCount")),
                        "dur": (e.get("duration") or 0) // 1000, "summary": e.get("summary") or "",
                        "files": self._files(e)}
        with self.lock:
            self.sections, self.movies, self.shows, self.seasons, self.episodes = secs, movies, shows, seasons, episodes

    # ------------------------------------------------------------ Ordner
    def _sec_by_name(self, name):
        for s in self.sections.values():
            if _clean(s["title"]) == name:
                return s
        raise ValueError("Nicht gefunden")

    @staticmethod
    def _decade(y):
        return f"{y // 10 * 10}er" if y else "Ohne Jahr"

    def _movie_name(self, m):
        return _clean(f"{m['title']} ({m['year']})" if m.get("year") else m["title"])

    def _named(self, items, fn):
        out, used = {}, {}
        for x in items:
            nm = _uniq(used, fn(x))
            used[nm] = 1
            out[nm] = x
        return out

    def _movies_of(self, sec):
        return self._named(sorted((m for m in self.movies.values() if m["sec"] == sec["key"]),
                                  key=lambda m: (m["title"].casefold(), m.get("year") or 0)), self._movie_name)

    def _shows_of(self, sec):
        return self._named(sorted((s for s in self.shows.values() if s["sec"] == sec["key"]),
                                  key=lambda s: s["title"].casefold()), lambda s: _clean(s["title"]))

    def _seasons_of(self, show):
        ss = sorted((s for s in self.seasons.values() if s["show"] == show["rk"]), key=lambda s: s["index"])
        return self._named(ss, lambda s: "Specials" if not s["index"] else f"Staffel {s['index']}")

    def listing(self, path):
        parts = path.split("/") if path else []
        if not parts:
            items = []
            for s in sorted(self.sections.values(), key=lambda s: (s["type"] != "movie", s["title"].casefold())):
                if s["type"] == "movie":
                    pool = [m for m in self.movies.values() if m["sec"] == s["key"]]
                    sub = f"{len(pool)} Filme"
                else:
                    pool = [x for x in self.shows.values() if x["sec"] == s["key"]]
                    sub = f"{len(pool)} Serien"
                cover = max(pool, key=lambda m: m["added"], default=None)
                items.append(self._dir(_clean(s["title"]), thumb=f"p:{cover['rk']}" if cover else None, sub=sub,
                                       mtime=cover["added"] if cover else 0, drop=True))
            return items, {"view": "tiles"}
        sec = self._sec_by_name(parts[0])
        if sec["type"] == "movie":
            movies = self._movies_of(sec)
            if len(parts) == 1:
                items = [self._dir(nm, thumb=f"p:{m['rk']}", poster=True, mtime=m["added"],
                                   sub=" · ".join(x for x in (str(m.get("year") or ""), f"{m['dur'] // 60} min" if m["dur"] else "") if x),
                                   seen=m["seen"], drop=True,
                                   facets={"genre": m["genres"] or ["Ohne Genre"], "decade": [self._decade(m.get("year"))],
                                           "seen": ["Gesehen" if m["seen"] else "Ungesehen"]},
                                   year=m.get("year"), rating=m.get("rating"))
                         for nm, m in movies.items()]
                return items, {"view": "tiles", "drop": True, "facets": self._facet_defs(items, [
                    ("seen", "Status"), ("genre", "Genre"), ("decade", "Jahrzehnt")]), "sorts": ["name", "mtime", "year", "rating"]}
            m = movies.get(parts[1])
            if not m or len(parts) > 2:
                raise ValueError("Nicht gefunden")
            names, items = {}, []
            for f in m["files"]:
                items.append(self._file(path, names, os.path.basename(f["file"]), f["file"], size=f.get("size"),
                                        mtime=m["added"], thumb=f"p:{m['rk']}", plex=m["rk"]))
            self._remember(path, names)
            return items, {"view": "tiles", "drop": True, "head": self._head_movie(m)}
        shows = self._shows_of(sec)
        if len(parts) == 1:
            items = [self._dir(nm, thumb=f"p:{s['rk']}", poster=True, mtime=s["added"], drop=True,
                               sub=f"{s['seasons']} Staffel{'n' if s['seasons'] != 1 else ''} · {s['leaf']} Folgen",
                               facets={"genre": s["genres"] or ["Ohne Genre"], "decade": [self._decade(s.get("year"))],
                                       "seen": ["Ganz gesehen" if s["leaf"] and s["viewed"] >= s["leaf"] else
                                                "Angefangen" if s["viewed"] else "Ungesehen"]},
                               year=s.get("year"), rating=s.get("rating"))
                     for nm, s in shows.items()]
            return items, {"view": "tiles", "drop": True, "facets": self._facet_defs(items, [
                ("seen", "Status"), ("genre", "Genre"), ("decade", "Jahrzehnt")]), "sorts": ["name", "mtime", "year", "rating"]}
        show = shows.get(parts[1])
        if not show:
            raise ValueError("Nicht gefunden")
        seasons = self._seasons_of(show)
        if len(parts) == 2:
            items = []
            for nm, s in seasons.items():
                eps = [e for e in self.episodes.values() if e["show"] == show["rk"] and e["season"] == s["index"]]
                seen = sum(1 for e in eps if e["seen"])
                items.append(self._dir(nm, thumb=f"p:{s['rk']}" if s.get("thumb") else f"p:{show['rk']}", poster=True,
                                       count=len(eps), sub=f"{seen}/{len(eps)} gesehen" if seen else "",
                                       mtime=max((e["added"] for e in eps), default=0), drop=True))
            return items, {"view": "tiles", "drop": True, "head": self._head_show(show)}
        s = seasons.get(parts[2])
        if not s or len(parts) > 3:
            raise ValueError("Nicht gefunden")
        eps = sorted((e for e in self.episodes.values() if e["show"] == show["rk"] and e["season"] == s["index"]),
                     key=lambda e: e["index"])
        names, items = {}, []
        for e in eps:
            for f in e["files"]:
                items.append(self._file(path, names, os.path.basename(f["file"]), f["file"], size=f.get("size"),
                                        mtime=e["added"], thumb=f"p:{e['rk']}", plex=e["rk"], wide=True,
                                        sub=f"Folge {e['index']}" + (f" – {e['title']}" if e["title"] else ""),
                                        facets={"seen": ["Gesehen" if e["seen"] else "Ungesehen"]}))
        self._remember(path, names)
        return items, {"view": "tiles", "drop": True, "head": self._head_show(show, s),
                       "facets": self._facet_defs(items, [("seen", "Status")])}

    @staticmethod
    def _facet_defs(items, keys):
        out = []
        for k, label in keys:
            vals = {}
            for x in items:
                for v in (x.get("facets") or {}).get(k) or []:
                    vals[v] = vals.get(v, 0) + 1
            if len(vals) > 1:
                order = sorted(vals, key=lambda v: (-vals[v], v)) if k == "genre" else sorted(vals)
                out.append({"key": k, "label": label, "values": [[v, vals[v]] for v in order]})
        return out

    def _head_movie(self, m):
        return {"kind": "Film", "thumb": f"p:{m['rk']}", "title": self._movie_name(m), "text": m["summary"][:600],
                "meta": [x for x in (", ".join(m["genres"][:4]), f"{m['dur'] // 60} min" if m["dur"] else "",
                                     f"★ {m['rating']:.1f}" if isinstance(m.get("rating"), (int, float)) else "",
                                     "Gesehen" if m["seen"] else "") if x]}

    def _head_show(self, s, season=None):
        return {"kind": "Serie", "thumb": f"p:{(season or s)['rk']}" if (season or {}).get("thumb") or not season else f"p:{s['rk']}",
                "title": _clean(s["title"]) + (f" – {'Specials' if not season['index'] else 'Staffel ' + str(season['index'])}" if season else ""),
                "text": s["summary"][:600],
                "meta": [x for x in (str(s.get("year") or ""), ", ".join(s["genres"][:4]), f"{s['leaf']} Folgen",
                                     f"{s['viewed']} gesehen" if s["viewed"] else "") if x]}

    # ------------------------------------------------------------ Bilder, Infos, Suche
    def thumb(self, key, size=320):
        if (key or "").startswith("i:"):   # Poster, Hintergründe und Gesichter für eigene Oberflächen (plexview.py)
            return self._get("/photo/:/transcode", raw=True, width=size, height=size * 3 // 2, minSize=0, upscale=0, url=image_key(key), token=self.view.users.token())
        kind, _, rk = (key or "").partition(":")
        x = self.movies.get(rk) or self.shows.get(rk) or self.seasons.get(rk) or self.episodes.get(rk)
        if kind != "p" or not x or not x.get("thumb"):
            raise ValueError("Kein Bild")
        w = 640 if size > 320 else 320
        return self._get("/photo/:/transcode", raw=True, width=w, height=w * 3 // 2, minSize=1, upscale=0, url=x["thumb"])

    def info(self, path):
        parent, _, name = (path or "").strip("/").rpartition("/")
        if parent not in self.views:
            self.list(parent)
        app_path = (self.views.get(parent) or {}).get(name)
        for m in self.movies.values():
            if any(f["file"] == app_path for f in m["files"]):
                return {"title": self._movie_name(m), "kind": "Film", "summary": m["summary"], "genres": m["genres"],
                        "seen": m["seen"], "rating": m.get("rating"), "dur": m["dur"], "thumb": f"p:{m['rk']}"}
        for e in self.episodes.values():
            if any(f["file"] == app_path for f in e["files"]):
                sh = self.shows.get(e["show"]) or {}
                return {"title": f"{sh.get('title', '')} – S{e['season']:02d}E{e['index']:02d}" + (f" – {e['title']}" if e["title"] else ""),
                        "kind": "Folge", "summary": e["summary"], "seen": e["seen"], "dur": e["dur"], "thumb": f"p:{e['rk']}"}
        return None

    def search(self, q):
        words = [w.casefold() for w in q.split() if w]
        hit = lambda t: all(w in (t or "").casefold() for w in words)  # noqa: E731
        out = []
        for sec in self.sections.values():
            sname = _clean(sec["title"])
            if sec["type"] == "movie":
                for nm, m in self._movies_of(sec).items():
                    if hit(f"{m['title']} {m.get('year') or ''} {' '.join(m['genres'])}"):
                        out.append({"path": f"{sname}/{nm}", "name": nm, "dir": True, "kind": "folder", "size": None,
                                    "mtime": m["added"], "thumb": f"p:{m['rk']}", "poster": True, "sub": str(m.get("year") or "")})
            else:
                for nm, s in self._shows_of(sec).items():
                    if hit(f"{s['title']} {s.get('year') or ''} {' '.join(s['genres'])}"):
                        out.append({"path": f"{sname}/{nm}", "name": nm, "dir": True, "kind": "folder", "size": None,
                                    "mtime": s["added"], "thumb": f"p:{s['rk']}", "poster": True, "sub": "Serie"})
                    seasons = None
                    for e in self.episodes.values():
                        if e["show"] == s["rk"] and e["title"] and hit(e["title"]):
                            seasons = seasons or {v["index"]: k for k, v in self._seasons_of(s).items()}
                            sn = seasons.get(e["season"])
                            for f in e["files"][:1]:
                                if sn:
                                    out.append({"path": f"{sname}/{nm}/{sn}/{os.path.basename(f['file'])}",
                                                "name": os.path.basename(f["file"]), "dir": False, "kind": "video",
                                                "size": f.get("size"), "mtime": e["added"], "thumb": f"p:{e['rk']}"})
        return out[:300]

    # ------------------------------------------------------------ Ablegen: einsortieren wie der Download-Eingang
    def _target(self, path):
        """Ziel eines Ablegens → (Art, Pool-ID, Elternordner im Pool, Titel/Ordnername oder None, Bereich)."""
        parts = (path or "").strip("/").split("/")
        if not parts or not parts[0]:
            raise ValueError("Bitte auf einen Film, eine Serie oder einen Bereich (z. B. Filme) ziehen")
        sec = self._sec_by_name(parts[0])
        kind = "movie" if sec["type"] == "movie" else "series"
        if len(parts) == 1:
            loc = next((self.to_pool(l) for l in sec["locations"] if self.to_pool(l)), None)
            if not loc:
                any_file = next((f["file"] for x in (self.movies if kind == "movie" else self.episodes).values()
                                 if x.get("sec", sec["key"]) == sec["key"] for f in x.get("files") or []), None)
                if any_file:
                    self.to_pool(any_file)
                    loc = next((self.to_pool(l) for l in sec["locations"] if self.to_pool(l)), None)
            if not loc:
                raise ValueError(f"Der Ordner von „{sec['title']}“ wurde im Pool nicht gefunden")
            return kind, loc[0], loc[1], None, sec
        if kind == "movie":
            m = self._movies_of(sec).get(parts[1])
            if not m or not m["files"]:
                raise ValueError("Film nicht gefunden")
            loc = self.to_pool(m["files"][0]["file"])
            if not loc:
                raise ValueError("Der Ordner des Films wurde im Pool nicht gefunden")
            folder = os.path.dirname(loc[1])
            return kind, loc[0], os.path.dirname(folder), os.path.basename(folder), sec
        show = self._shows_of(sec).get(parts[1])
        if not show:
            raise ValueError("Serie nicht gefunden")
        f0 = next((f["file"] for e in self.episodes.values() if e["show"] == show["rk"] for f in e["files"]), None)
        loc = self.to_pool(f0) if f0 else None
        if not loc:
            raise ValueError("Der Ordner der Serie wurde im Pool nicht gefunden")
        folder = os.path.dirname(loc[1])
        if re.match(r"(?i)^(staffel|season|s)\s*\d+$|^specials$", os.path.basename(folder)):
            folder = os.path.dirname(folder)   # Staffelordner: die Serie liegt eine Ebene höher
        return kind, loc[0], os.path.dirname(folder), os.path.basename(folder), sec

    def drop(self, path, sources, password=None):
        self.ensure_sync(wait=True)
        kind, pid, parent, title, sec = self._target(path)
        parts = (path or "").strip("/").split("/")
        season = None
        if kind == "series" and len(parts) >= 3:   # auf eine Staffel gezogen: gilt, wenn der Name keine Staffel nennt
            m = re.match(r"Staffel (\d+)$", parts[2])
            season = int(m.group(1)) if m else 0 if parts[2] == "Specials" else None
        done = self.app.inbox.place(sources, kind, pid, parent, title, self._src_loc, season=season, password=password)
        try:   # Plex den Ordner neu einlesen lassen
            for folder in {d for d in done["folders"]}:
                ap = self.to_app(pid, folder)
                self._get(f"/library/sections/{sec['key']}/refresh", timeout=15, **({"path": ap} if ap else {}))
        except Exception as err:  # noqa: BLE001 – eingeräumt ist schon, nur das Neu-Einlesen fehlt
            log.info("Plex neu einlesen: %s", err)
        self.synced = time.time() - SYNC_EVERY + 45   # gleich danach neu abgleichen
        if not done["moved"]:
            done["msg"] = "Passwort nötig"
            return done
        done["msg"] = (f"{done['moved']} Datei{'en' if done['moved'] != 1 else ''} umbenannt und einsortiert"
                       + (f" – {done['skipped']} übersprungen" if done["skipped"] else "") + " · Plex liest den Ordner neu ein")
        return done


# ================================================================== Siteloader
class Siteloader(MediaLib):
    key = "siteloader"
    title = "Siteloader"
    icon = "person"

    def __init__(self, app):
        super().__init__(app)
        self.people = {}    # id -> Darsteller
        self.assets = {}    # id -> Medium
        self.meta = {}
        self._newest = None

    def autodetect(self):
        if self._auto and time.time() - self._auto[0] < 300:
            return self._auto[1]
        found = None
        try:
            from .fileman import ha_area_path  # noqa: PLC0415
            base = ha_area_path("addon_configs")
            for d in sorted(glob.glob(os.path.join(base or "/nonexistent", "*siteloader*"))):
                kf = os.path.join(d, "api_key.txt")
                if os.path.isfile(kf):
                    key = open(kf, encoding="utf-8").read().strip()
                    if key:
                        found = {"url": f"http://{os.path.basename(d).replace('_', '-')}:8099", "token": key}
                        break
        except OSError:
            pass
        self._auto = (time.time(), found)
        return found

    def _req(self, endpoint, timeout=60, raw=False, method="GET", body=None, **params):
        c = self.cfg()
        if not (c.get("url") and c.get("token")):
            raise ValueError("Siteloader ist nicht verbunden")
        url = c["url"].rstrip("/") + "/api/v1/" + endpoint + ("?" + urllib.parse.urlencode(params) if params else "")
        return self._http(url, {"x-api-key": c["token"], "Accept": "application/json"}, timeout=timeout, raw=raw,
                          method=method, body=body)

    def version(self):
        self.meta = self._req("info", timeout=5) or {}
        return self.meta.get("version", "")

    def count(self):
        return len(self.assets)

    def _load(self):
        info = self._req("info") or {}
        self.meta = info
        if self._newest == info.get("newest") and self.assets and info.get("assets") == len(self.assets):
            return
        people = {p["id"]: p for p in self._req("people") or []}
        assets, cur = {}, None
        while True:
            r = self._req("assets", limit=1000, **({"cursor": cur} if cur else {})) or {}
            for a in r.get("items") or []:
                assets[a["id"]] = {"id": a["id"], "kind": a.get("kind"), "pid": a.get("person_id"),
                                   "person": a.get("person") or "", "taken": a.get("taken") or a.get("added") or 0,
                                   "added": a.get("added") or 0, "name": a.get("name") or "", "path": a.get("path") or "",
                                   "orig": a.get("original_name") or "", "source": a.get("source") or "",
                                   "size": a.get("size"), "w": a.get("width"), "h": a.get("height"), "dur": a.get("duration")}
            cur = r.get("next")
            if not cur:
                break
        with self.lock:
            self.people, self.assets, self._newest = people, assets, info.get("newest")

    TOP = ["Darsteller", "Zeitachse", "Neu hinzugefügt", "Videos", "Bilder"]

    def _named_people(self):
        out, used = {}, {}
        for p in sorted(self.people.values(), key=lambda p: (p.get("name") or "").casefold()):
            nm = _uniq(used, _clean(p.get("name")))
            used[nm] = 1
            out[nm] = p
        return out

    @staticmethod
    def _year(t):
        return str(time.localtime(t).tm_year) if t else "Ohne Datum"

    def _asset_items(self, view, assets, facets=("kind", "year", "source")):
        names, items = {}, []
        for a in assets:
            fac = {}
            if "kind" in facets:
                fac["kind"] = [{"video": "Videos", "image": "Bilder", "audio": "Audio"}.get(a["kind"], "Andere")]
            if "year" in facets:
                fac["year"] = [self._year(a["taken"])]
            if "month" in facets and a["taken"]:
                fac["month"] = [MONTHS[time.localtime(a["taken"]).tm_mon - 1]]
            if "source" in facets:
                fac["source"] = [{"geladen": "Geladen", "importiert": "Importiert", "andere": "Andere Quelle",
                                  "gefunden": "Gefunden"}.get(a["source"], a["source"] or "Unbekannt")]
            if "person" in facets:
                fac["person"] = [a["person"] or "Ohne Darsteller"]
            items.append(self._file(view, names, os.path.basename(a["path"]) or a["name"], a["path"], size=a.get("size"),
                                    mtime=a["taken"], thumb=f"a:{a['id']}", taken=a["taken"], w=a.get("w"), h=a.get("h"),
                                    sl=a["id"], facets=fac))
        self._remember(view, names)
        labels = {"kind": "Art", "year": "Jahr", "month": "Monat", "source": "Herkunft", "person": "Darsteller"}
        return items, Plex._facet_defs(items, [(k, labels[k]) for k in facets])

    def listing(self, path):
        parts = path.split("/") if path else []
        live = sorted(self.assets.values(), key=lambda a: -(a["taken"] or 0))
        if not parts:
            counts = {"Darsteller": len(self.people), "Zeitachse": None, "Neu hinzugefügt": None,
                      "Videos": sum(1 for a in live if a["kind"] == "video"), "Bilder": sum(1 for a in live if a["kind"] == "image")}
            newest = live[0] if live else None
            return [self._dir(n, count=counts[n], thumb=f"a:{newest['id']}" if newest and n != "Darsteller" else
                              (f"f:{next(iter(self.people))}" if self.people and n == "Darsteller" else None),
                              face=n == "Darsteller") for n in self.TOP], {"view": "tiles"}
        top = parts[0]
        if top == "Darsteller":
            ppl = self._named_people()
            if len(parts) == 1:
                items = []
                for nm, p in ppl.items():
                    mine = [a for a in live if a["pid"] == p["id"]]
                    items.append(self._dir(nm, thumb=f"f:{p['id']}", face=True, count=p.get("files"),
                                           size=p.get("bytes"), mtime=mine[0]["taken"] if mine else 0, drop=True,
                                           sub=", ".join(p.get("aliases") or [])[:60],
                                           facets={"has": (["Mit Videos"] if any(a["kind"] == "video" for a in mine) else [])
                                                   + (["Mit Bildern"] if any(a["kind"] == "image" for a in mine) else []),
                                                   "year": [self._year(mine[0]["taken"])] if mine else ["Ohne Datum"]}))
                return items, {"view": "tiles", "drop": True, "sorts": ["name", "mtime", "size"],
                               "facets": Plex._facet_defs(items, [("has", "Inhalt"), ("year", "Zuletzt im Jahr")])}
            p = ppl.get(parts[1])
            if not p or len(parts) > 2:
                raise ValueError("Nicht gefunden")
            items, facets = self._asset_items(path, [a for a in live if a["pid"] == p["id"]], ("kind", "year", "source"))
            mine = [a for a in live if a["pid"] == p["id"]]
            return items, {"view": "photos", "drop": True, "facets": facets, "head": {
                "kind": "Darsteller", "thumb": f"f:{p['id']}", "face": True, "title": parts[1],
                "meta": [x for x in (", ".join(p.get("aliases") or []), f"{len(mine)} Dateien",
                                     ", ".join(sorted({pr.get('site', '') for pr in p.get("profiles") or []} - {""}))) if x]}}
        if top == "Zeitachse":
            if len(parts) == 1:
                years = {}
                for a in live:
                    years.setdefault(self._year(a["taken"]), []).append(a)
                return [self._dir(y, count=len(v), thumb=f"a:{v[0]['id']}", mtime=v[0]["taken"])
                        for y, v in sorted(years.items(), reverse=True)], {"view": "tiles"}
            sel = [a for a in live if self._year(a["taken"]) == parts[1]]
            items, facets = self._asset_items(path, sel, ("month", "person", "kind"))
            return items, {"view": "photos", "facets": facets}
        if top == "Neu hinzugefügt":
            sel = sorted(self.assets.values(), key=lambda a: -(a["added"] or 0))[:500]
            items, facets = self._asset_items(path, sel, ("person", "kind"))
            return items, {"view": "photos", "facets": facets}
        if top in ("Videos", "Bilder"):
            want = "video" if top == "Videos" else "image"
            items, facets = self._asset_items(path, [a for a in live if a["kind"] == want], ("person", "year", "source"))
            return items, {"view": "photos", "facets": facets}
        raise ValueError("Nicht gefunden")

    def thumb(self, key, size=320):
        kind, _, i = (key or "").partition(":")
        if kind == "a":
            return self._req(f"assets/{int(i)}/thumbnail", raw=True)
        if kind == "f":
            return self._req(f"people/{urllib.parse.quote(i)}/thumbnail", raw=True)
        raise ValueError("Kein Bild")

    def info(self, path):
        parent, _, name = (path or "").strip("/").rpartition("/")
        if parent not in self.views:
            self.list(parent)
        app_path = (self.views.get(parent) or {}).get(name)
        a = next((x for x in self.assets.values() if x["path"] == app_path), None)
        if not a:
            return None
        return {"kind": "Medium", "title": a["person"], "taken": a["taken"], "source": a["source"],
                "orig": a["orig"], "thumb": f"f:{a['pid']}" if a.get("pid") else None, "person": a["person"]}

    def search(self, q):
        words = [w.casefold() for w in q.split() if w]
        hit = lambda t: all(w in (t or "").casefold() for w in words)  # noqa: E731
        out = []
        ppl = self._named_people()
        for nm, p in ppl.items():
            if hit(f"{p.get('name')} {' '.join(p.get('aliases') or [])}"):
                out.append({"path": f"Darsteller/{nm}", "name": nm, "dir": True, "kind": "folder", "size": p.get("bytes"),
                            "mtime": 0, "thumb": f"f:{p['id']}", "face": True, "count": p.get("files")})
        by_id = {p["id"]: nm for nm, p in ppl.items()}
        n = 0
        for a in sorted(self.assets.values(), key=lambda a: -(a["taken"] or 0)):
            if n >= 300:
                break
            if hit(f"{os.path.basename(a['path'])} {a['orig']}") and a["pid"] in by_id:
                view = f"Darsteller/{by_id[a['pid']]}"
                if view not in self.views:
                    self.list(view)
                nm = next((k for k, v in (self.views.get(view) or {}).items() if v == a["path"]), None)
                if nm:
                    out.append({"path": f"{view}/{nm}", "name": nm, "dir": False, "kind": _kind(nm), "size": a.get("size"),
                                "mtime": a["taken"], "thumb": f"a:{a['id']}"})
                    n += 1
        return out

    def drop(self, path, sources, password=None):
        """Dateien an einen Darsteller übergeben: in den Eingangsordner von Siteloader legen, dort prüfen und einsortieren."""
        self.ensure_sync(wait=True)
        parts = (path or "").strip("/").split("/")
        if len(parts) != 2 or parts[0] != "Darsteller":
            raise ValueError("Bitte auf einen Darsteller ziehen")
        p = self._named_people().get(parts[1])
        if not p:
            raise ValueError("Darsteller nicht gefunden")
        info = self._req("info") or {}
        base, inbox = info.get("base"), info.get("inbox")
        if not base or not inbox:
            raise ValueError("Diese Siteloader-Version kann noch keine Dateien annehmen – bitte Siteloader aktualisieren")
        loc = self.to_pool(base)
        if not loc:   # Zuordnung über eine Datei dieses Darstellers lernen
            a = next((x for x in self.assets.values() if x["pid"] == p["id"]), None)
            if a:
                self.to_pool(a["path"])
            loc = self.to_pool(base)
        if not loc:
            raise ValueError("Der Sammlungsordner von Siteloader wurde im Pool nicht gefunden")
        pid, base_rel = loc
        root = self._pool_root(pid)
        # Archive (ZIP/RAR/7z) werden entpackt – vorher das Passwort klären, damit nichts halb verschoben wird
        from .inbox import FIRST_ARCH_RE, PasswordNeeded  # noqa: PLC0415
        exe = shutil.which("7z") or shutil.which("7zz") or shutil.which("7za")
        pws, locked, plain = {}, [], []
        for it in sources:
            spid, srel = self._src_loc(it)
            sfull = os.path.join(self._pool_root(spid), srel)
            arcs = [sfull] if os.path.isfile(sfull) and FIRST_ARCH_RE.search(os.path.basename(sfull)) else \
                [os.path.join(dp, f) for dp, _d, fs in os.walk(sfull) for f in fs if FIRST_ARCH_RE.search(f)] if os.path.isdir(sfull) else []
            if arcs and not exe:
                raise ValueError("7-Zip fehlt – Archiv kann nicht entpackt werden")
            try:
                for a in arcs:
                    pws[a] = self.app.inbox._arch_pw(exe, a, password)  # noqa: SLF001
                plain.append(it)
            except PasswordNeeded as err:
                locked.append({"item": it, "archive": os.path.basename(err.archive)})
        if locked and not plain:
            return {"ok": False, "lib": True, "moved": 0, "msg": "Passwort nötig", "wrong": bool(password),
                    "need_password": [x["archive"] for x in locked], "retry": [x["item"] for x in locked]}
        sources = plain
        uid = secrets.token_hex(8)
        dest = os.path.join(root, base_rel, inbox, uid)
        os.makedirs(dest)
        moved = []
        try:
            for it in sources:
                spid, srel = self._src_loc(it)
                sfull = os.path.join(self._pool_root(spid), srel)
                if not os.path.exists(sfull):
                    continue
                target = os.path.join(dest, os.path.basename(sfull))
                if spid == pid:
                    os.rename(sfull, target)
                else:
                    shutil.move(sfull, target)
                moved.append((sfull, target))
            for s_, t_ in list(moved):   # Archive im Eingangsordner entpacken (Siteloader nimmt nur Medien, das Archiv bleibt unbeachtet)
                arcs = [t_] if os.path.isfile(t_) and FIRST_ARCH_RE.search(os.path.basename(t_)) else \
                    [os.path.join(dp, f) for dp, _d, fs in os.walk(t_) for f in fs if FIRST_ARCH_RE.search(f)] if os.path.isdir(t_) else []
                for a in arcs:
                    orig = s_ if a == t_ else os.path.join(s_, os.path.relpath(a, t_))
                    pw = pws.get(orig)
                    out = os.path.join(os.path.dirname(a), re.sub(r"(?i)(\.part0*1)?\.(zip|rar|7z)$", "", os.path.basename(a)))
                    r = self.app.inbox._7z(exe, ["x", "-y", "-p" + pw if pw else "-p-", "-aos", f"-o{out}", a], 6 * 3600)  # noqa: SLF001
                    if r[0] not in (0, 1):
                        raise ValueError(f"„{os.path.basename(a)}“ ließ sich nicht entpacken")
            # Archive (auch weitere Teile) in den Papierkorb von RAIDPool – der Inhalt ist ja jetzt da
            from .inbox import ARCH_RE  # noqa: PLC0415
            arch_rel = [os.path.relpath(os.path.join(dp, f), root) for dp, _d, fs in os.walk(dest) for f in fs if ARCH_RE.search(f)]

            if not moved:
                raise ValueError("Nichts zum Übergeben gefunden")
            r = self._req("import", method="POST", body={"person": p["id"], "upload": uid}) or {}
        except Exception:
            for s, t in reversed(moved):   # zurücklegen
                try:
                    shutil.move(t, s)
                except OSError:
                    pass
            shutil.rmtree(dest, ignore_errors=True)
            raise
        if arch_rel:   # erst nach erfolgreicher Übergabe
            try:
                self.app.fm.delete("pool:" + pid, arch_rel)
            except Exception as err:  # noqa: BLE001
                log.info("Siteloader: Archive nicht gelöscht: %s", err)
        self.synced = time.time() - SYNC_EVERY + 60
        res = {"ok": True, "moved": len(moved), "import": r.get("import_id"),
                "msg": f"{len(moved)} an Siteloader übergeben – {r.get('person') or parts[1]}: wird geprüft, umbenannt und "
                       f"einsortiert (Doppelte werden gelöscht)"}
        if locked:
            res.update(need_password=[x["archive"] for x in locked], retry=[x["item"] for x in locked], wrong=bool(password))
        return res
