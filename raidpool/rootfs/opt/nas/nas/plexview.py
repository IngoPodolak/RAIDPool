"""Plex für eigene Oberflächen: Mediathek mit Filtern, Sammlungen, Detailseiten und Suche.

Der Dateimanager zeigt Plex als Ordner (medialib.py). Hier kommen die Daten so, wie Plex sie selbst gliedert – direkt
abgefragt statt aus dem Abgleich, damit Filter, Sammlungen und Fortschritt immer stimmen. Der Zugangsschlüssel bleibt auf
dem Server, die Oberfläche bekommt nur geprüfte Ausschnitte."""
import itertools
import re
import threading
import time
import urllib.parse

from .plexedit import PlexEdit
from .plexpeople import PlexPeople, imdb_id
from .plexuser import PlexUsers

KINDS = {"movie": 1, "show": 2, "artist": 8}
FILTERS = {"genre": "Genre", "decade": "Jahrzehnt", "year": "Jahr", "contentRating": "Altersfreigabe", "resolution": "Auflösung",
           "studio": "Studio", "country": "Land", "director": "Regie", "actor": "Darsteller", "audioLanguage": "Tonsprache"}
SHOWN = {"movie": ("genre", "decade", "resolution", "contentRating", "audioLanguage", "country", "director"),
         "show": ("genre", "decade", "contentRating", "studio", "country"), "artist": ("genre", "country")}
SORTS = ("titleSort", "addedAt:desc", "year:desc", "originallyAvailableAt:desc", "audienceRating:desc", "duration", "duration:desc",
         "lastViewedAt:desc", "random")
IMG = re.compile(r"/(?:library/(?:metadata|collections|sections)|playlists|:/resources)/[\w/.:-]+")
FACE = re.compile(r"https://(?:(?:metadata-static|images?)\.plex\.tv|image\.tmdb\.org|assets\.fanart\.tv|artworks\.thetvdb\.com|m\.media-amazon\.com)/[\w/.%@,+-]+")
PROXY = "https://images.plex.tv/photo?"   # Bilddienst von Plex: die eigentliche Quelle steckt in „url“
IDENT = "com.plexapp.plugins.library"


def _rk(v):
    v = str(v or "")
    if not re.fullmatch(r"\d{1,12}", v):
        raise ValueError("Nicht gefunden")
    return v


def _tags(m, key):
    return [{"id": str(x.get("id") or ""), "t": x["tag"]} for x in m.get(key) or [] if x.get("tag")]


def image_key(key):
    """Bild-Schlüssel „i:…“ → geprüfte Bildadresse für Plex."""
    p = key[2:]
    if p.startswith(PROXY):
        g = dict(urllib.parse.parse_qsl(p[len(PROXY):]))
        src, w, h = g.get("url", ""), g.get("width", "400"), g.get("height", "600")
        if ".." in src or not FACE.fullmatch(src) or not re.fullmatch(r"\d{1,4}", w) or not re.fullmatch(r"\d{1,4}", h):
            raise ValueError("Kein Bild")
        return PROXY + urllib.parse.urlencode({"height": h, "width": w, "minSize": 1, "upscale": 1, "url": src})
    if ".." in p or not (IMG.fullmatch(p.split("?")[0]) or FACE.fullmatch(p)):
        raise ValueError("Kein Bild")
    return p


def item(m):
    """Kurzfassung für Kacheln."""
    kind = m.get("type")
    up = m.get("grandparentThumb") if kind == "episode" else None
    out = {"rk": str(m.get("ratingKey") or ""), "kind": kind, "t": m.get("title") or "", "y": m.get("year"), "sec": str(m.get("librarySectionID") or ""),
           "th": up or m.get("thumb") or m.get("composite") or m.get("parentThumb"), "art": m.get("art") or m.get("grandparentArt"), "added": m.get("addedAt") or 0,
           "dur": (m.get("duration") or 0) // 1000, "off": (m.get("viewOffset") or 0) // 1000, "stars": m.get("audienceRating") or m.get("rating")}
    if kind in ("show", "season"):
        out.update(n=m.get("leafCount") or 0, left=max(0, (m.get("leafCount") or 0) - (m.get("viewedLeafCount") or 0)), kids=m.get("childCount") or 0)
        out["seen"] = bool(out["n"]) and not out["left"]
    elif kind in ("collection", "playlist"):
        out.update(n=int(m.get("childCount") or m.get("leafCount") or 0), y=None, y0=m.get("minYear"), y1=m.get("maxYear"))
    else:
        out["seen"] = bool(m.get("viewCount"))
    if kind == "episode":
        out.update(show=m.get("grandparentTitle") or "", showrk=str(m.get("grandparentRatingKey") or ""), s=m.get("parentIndex") or 0, e=m.get("index") or 0,
                   still=m.get("thumb"), text=(m.get("summary") or "")[:400], date=m.get("originallyAvailableAt") or "")
    if kind == "season":
        out.update(s=m.get("index") or 0, show=m.get("parentTitle") or "", showrk=str(m.get("parentRatingKey") or ""))
    if kind in ("album", "track"):
        out.update(by=m.get("grandparentTitle") or m.get("parentTitle") or "", e=m.get("index") or 0)
    return out


class PlexView:
    def __init__(self, lib):
        self.lib, self.memo, self.lock = lib, {}, threading.Lock()
        self.edit = PlexEdit(self)
        self.users = PlexUsers(lib)
        self.people = PlexPeople(self)

    def _get(self, endpoint, start=None, size=None, **p):
        if start is not None:
            p.update({"X-Plex-Container-Start": start, "X-Plex-Container-Size": size})
        tok = self.users.token()
        try:
            return (self.lib._get(endpoint, timeout=25, token=tok, **p) or {}).get("MediaContainer") or {}  # noqa: SLF001
        except ValueError as err:
            if tok and "Fehler 401" in str(err):
                raise ValueError("Deine Verbindung zu Plex gilt nicht mehr. Verbinde dein Konto neu.") from None
            raise

    def forget(self):
        with self.lock:
            self.memo.clear()

    def _once(self, key, ttl, make):
        if self.users.token():   # jeder Benutzer hat seinen eigenen Zwischenspeicher
            key = f"{key}@{self.users.me()}"
        return self.shared(key, ttl, make)

    def shared(self, key, ttl, make):
        """Zwischenspeicher für Angaben, die für alle Benutzer gleich sind."""
        with self.lock:
            hit = self.memo.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        val = make()
        with self.lock:
            if len(self.memo) > 300:
                self.memo.clear()
            self.memo[key] = (time.time(), val)
        return val

    def sections(self):
        def make():
            return [{"k": str(d["key"]), "t": d.get("title") or "", "kind": d["type"]} for d in self._get("/library/sections").get("Directory") or [] if d.get("type") in KINDS]
        return self._once("sections", 300, make)

    def _sec(self, k):
        s = next((s for s in self.sections() if s["k"] == str(k)), None)
        if not s:
            raise ValueError("Diese Mediathek gibt es nicht")
        return s

    @staticmethod
    def _items(c):
        sec = str(c.get("librarySectionID") or "")   # steht bei Listen nur einmal oben
        return [dict(x, sec=x["sec"] or sec) for x in map(item, c.get("Metadata") or [])]

    # ------------------------------------------------------------ Abfragen
    def query(self, what, g, admin=False):
        fn = {"home": self.home, "browse": self.browse, "filters": self.filters, "collections": self.collections, "playlists": self.playlists,
              "item": self.detail, "person": self.people.person, "title": self.people.title, "children": self.children, "search": self.search}.get(what)
        if not self.lib.enabled():
            raise ValueError("Plex ist nicht verbunden")
        if what == "me":
            return self.users.state()
        if what == "imdb":
            return self.people.imdb_state()
        if what == "people":
            if not admin:
                raise ValueError("Nur für Administratoren")
            return self.users.people()
        me = self.users.state()
        if what == "home" and me["known"] and not me["linked"]:   # beim ersten Öffnen: erst das Konto wählen
            return {"link": me}
        if not fn:
            out = self.edit.query(what, g) if admin or what == "leaves" else None
            if out is None:
                raise ValueError("Unbekannte Abfrage")
            return out
        out = fn(g)
        return {**out, "edit": bool(admin), "me": me} if what == "home" else out

    def home(self, g):
        every, hide = self.sections(), set((g("hide") or "").split(","))
        secs = [s for s in every if s["k"] not in hide]
        rows = [{"t": "Weiterschauen", "deck": True, "items": [x for x in self._items(self._get("/library/onDeck", 0, 24)) if x["sec"] not in hide]}]
        for s in secs:
            c = self._get(f"/library/sections/{s['k']}/all", 0, 24, type=KINDS[s["kind"]], sort="addedAt:desc")
            rows.append({"t": f"Neu in {s['t']}", "sec": s["k"], "kind": s["kind"], "items": self._items(c)})
        for s in secs:
            if s["kind"] == "movie":
                c = self._get(f"/library/sections/{s['k']}/all", 0, 24, type=1, unwatched=1, sort="random")
                rows.append({"t": f"Noch nicht gesehen: {s['t']}", "items": self._items(c)})
        return {"sections": every, "rows": [r for r in rows if r["items"]]}

    def browse(self, g):
        s = self._sec(g("sec"))
        sort = g("sort") if g("sort") in SORTS else "titleSort"
        p = {"type": KINDS[s["kind"]], "sort": sort}
        if g("left") == "1":
            p["unwatchedLeaves" if s["kind"] == "show" else "unwatched"] = 1
        for k in FILTERS:
            v = (g(k) or "")[:120]
            if v and re.fullmatch(r"[\w ,.+&'/()-]+", v):
                p[k] = v
        title = " ".join((g("q") or "").split())[:80]
        if title:
            p["title"] = title
        start = max(0, int(g("start", "0") or 0))
        c = self._get(f"/library/sections/{s['k']}/all", start, 120, **p)
        out = {"items": self._items(c), "total": int(c.get("totalSize") or c.get("size") or 0), "start": start}
        if start == 0 and sort == "titleSort" and len(p) == 2:   # Sprungleiste A–Z nur, solange alles nach Titel steht
            n = 0
            out["letters"] = []
            for d in self._once("abc:" + s["k"], 300, lambda: self._get(f"/library/sections/{s['k']}/firstCharacter", type=p["type"]).get("Directory") or []):
                out["letters"].append([d.get("title") or "#", n])
                n += int(d.get("size") or 0)
        return out

    def filters(self, g):
        s = self._sec(g("sec"))

        def make():
            out = []
            for k in SHOWN[s["kind"]]:
                try:
                    d = self._get(f"/library/sections/{s['k']}/{k}", type=KINDS[s["kind"]]).get("Directory") or []
                except ValueError:   # ältere Plex-Version ohne diesen Filter
                    continue
                vals = [[urllib.parse.unquote(str(x.get("key"))), str(x.get("title"))] for x in d if x.get("key") and x.get("title")]
                if len(vals) > 1:
                    out.append({"k": k, "t": FILTERS[k], "vals": vals[:600]})
            return out
        return {"filters": self._once("f:" + s["k"], 900, make)}

    def collections(self, g):
        out = []
        for s in ([self._sec(g("sec"))] if g("sec") else [s for s in self.sections() if s["kind"] != "artist"]):
            out += [dict(x, sec=s["k"]) for x in self._items(self._get(f"/library/sections/{s['k']}/collections", 0, 1000))]
        return {"items": sorted(out, key=lambda x: x["t"].casefold())}

    def playlists(self, g):
        return {"items": self._items(self._get("/playlists", 0, 300))}

    def children(self, g):
        rk = _rk(g("rk"))
        c = self._get(f"/playlists/{rk}/items" if g("kind") == "playlist" else f"/library/metadata/{rk}/children", 0, 600)
        return {"items": self._items(c)}

    def search(self, g):
        q = " ".join((g("q") or "").split())[:80]
        if len(q) < 2:
            return {"groups": []}
        names = {"movie": "Filme", "show": "Serien", "episode": "Folgen", "collection": "Sammlungen", "actor": "Darsteller", "director": "Regie",
                 "artist": "Interpreten", "album": "Alben", "track": "Titel"}
        got = {}
        for h in self._get("/hubs/search", query=q, limit=24).get("Hub") or []:
            k = h.get("type")
            if k in ("actor", "director"):
                got[k] = [{"kind": k, "id": str(d.get("id")), "t": d.get("tag") or "", "th": d.get("thumb"), "sec": str(d.get("librarySectionID") or ""), "n": d.get("count") or 0}
                          for d in h.get("Directory") or [] if d.get("id")]
            elif k in names:
                got[k] = self._items(h)
        return {"groups": [{"k": k, "t": names[k], "items": got[k]} for k in names if got.get(k)]}

    # ------------------------------------------------------------ Detailseite
    def file(self, path):
        """Datei eines Titels für die Wiedergabe: „Titel/Nummer“ → (Pool, Pfad). Plex prüft dabei, ob der Benutzer ihn sehen darf."""
        rk, _, n = (path or "").partition("/")
        if not re.fullmatch(r"\d{1,2}", n):
            raise ValueError("Nicht gefunden")

        def make():
            m = next(iter(self._get(f"/library/metadata/{_rk(rk)}").get("Metadata") or []), None) or {}
            return [p.get("file") for x in m.get("Media") or [] for p in x.get("Part") or []]
        files = self._once("file:" + rk, 300, make)
        loc = self.lib.to_pool(files[int(n)]) if int(n) < len(files) else None
        if not loc:
            raise ValueError("Nicht gefunden")
        return loc

    def _part(self, p, play=""):
        try:
            loc = self.lib.to_pool(p.get("file"))
        except Exception:  # noqa: BLE001 – Abspielen geht dann nicht, der Rest der Seite schon
            loc = None
        st = p.get("Stream") or []
        text = lambda n: [x.get("extendedDisplayTitle") or x.get("displayTitle") or "" for x in st if x.get("streamType") == n]  # noqa: E731
        if loc and self.lib.app.fm.limited():   # ohne Zugriff auf den Pool: Wiedergabe über den Titel statt über den Pfad
            where = {"root": "plexitem", "path": play}
        else:
            where = {"root": "pool:" + loc[0] if loc else "", "path": loc[1] if loc else ""}
        return {**where, "size": p.get("size") or 0, "video": text(1)[:1], "audio": text(2), "subs": text(3)}

    def detail(self, g):
        rk = _rk(g("rk"))
        m = next(iter(self._get(f"/library/metadata/{rk}", includeOnDeck=1, includeGuids=1).get("Metadata") or []), None)
        if not m:
            raise ValueError("Nicht gefunden")
        kind = m.get("type")
        out = item(m) | {"text": m.get("summary") or "", "tag": m.get("tagline") or "", "orig": m.get("originalTitle") or "", "age": m.get("contentRating") or "",
                         "studio": m.get("studio") or "", "genres": _tags(m, "Genre"), "directors": _tags(m, "Director"), "writers": _tags(m, "Writer"),
                         "countries": _tags(m, "Country"), "my": m.get("userRating"), "date": m.get("originallyAvailableAt") or "", "poster": m.get("thumb"),
                         "secname": m.get("librarySectionTitle") or "",
                         "imdb": self.people.imdb(imdb_id(m)), "cast": [{"id": str(r.get("id") or ""), "key": str(r.get("tagKey") or ""), "t": r["tag"], "role": r.get("role") or "", "th": r.get("thumb")} for r in (m.get("Role") or [])[:40] if r.get("tag")]}
        marks = {}
        for r in m.get("Rating") or []:
            src, _, img = str(r.get("image") or "").partition("://")
            if src in ("imdb", "themoviedb") or src == "rottentomatoes":
                name = {"imdb": "IMDb", "themoviedb": "TMDB"}.get(src) or ("Publikum" if r.get("type") == "audience" else "Kritiker")
                marks[name] = f"{r['value']:.1f}" if src == "imdb" else f"{round(r['value'] * 10)} %"
        if not marks:
            for k, name in (("rating", "Kritiker"), ("audienceRating", "Publikum")):
                if isinstance(m.get(k), (int, float)):
                    marks[name] = f"{m[k]:.1f}"
        out["marks"] = list(marks.items())
        nr = itertools.count()
        out["media"] = [{"res": str(x.get("videoResolution") or ""), "codec": x.get("videoCodec") or "", "edition": m.get("editionTitle") or "",
                         "parts": [self._part(p, f"{rk}/{next(nr)}") for p in x.get("Part") or []]} for x in m.get("Media") or []]
        if kind in ("show", "season", "collection", "artist", "album"):
            out["items"] = self.children(lambda k, d=None: {"rk": rk}.get(k, d))["items"]
        deck = (m.get("OnDeck") or {}).get("Metadata")
        if deck:
            out["deck"] = item(deck[0] if isinstance(deck, list) else deck)
        if kind == "episode":
            out["after"] = self._after(out, m)
        if kind in ("movie", "show"):
            want = {t["t"].casefold() for t in _tags(m, "Collection")}
            if want:
                s = str(m.get("librarySectionID") or "")
                all_c = self._once("c:" + s, 300, lambda: self._items(self._get(f"/library/sections/{s}/collections", 0, 1000)))
                out["sets"] = [dict(c, items=[x for x in self.children(lambda k, d=None, r=c["rk"]: {"rk": r}.get(k, d))["items"] if x["rk"] != rk])
                               for c in all_c if c["t"].casefold() in want][:3]
            try:
                out["like"] = self._items(self._get(f"/library/metadata/{rk}/similar", 0, 20))
            except ValueError:
                out["like"] = []
        return out

    def _after(self, out, m):
        """Nächste Folge, auch über das Staffelende hinweg."""
        eps = self._items(self._get(f"/library/metadata/{_rk(m.get('grandparentRatingKey'))}/allLeaves", 0, 3000))
        i = next((n for n, x in enumerate(eps) if x["rk"] == out["rk"]), None)
        return eps[i + 1] if i is not None and i + 1 < len(eps) else None

    # ------------------------------------------------------------ Status ändern
    def act(self, body, admin=False):
        do = body.get("do")
        if do == "link":
            return self.users.act(body.get("link") or {})
        if do == "imdb":
            if not admin:
                raise ValueError("Nur für Administratoren")
            return self.people.imdb_set(body.get("on"))
        if do not in ("seen", "unseen", "progress"):
            out = self.edit.act(body) if admin else None
            if out is None:
                raise ValueError("Unbekannte Aktion" if admin else "Nur für Administratoren")
            return out
        rk, tok = _rk(body.get("rk")), self.users.token()
        if do in ("seen", "unseen"):
            self.lib._get("/:/scrobble" if do == "seen" else "/:/unscrobble", raw=True, token=tok, identifier=IDENT, key=rk)  # noqa: SLF001
            with self.lib.lock:
                for d in () if tok else (self.lib.movies, self.lib.episodes):
                    if rk in d:
                        d[rk]["seen"] = do == "seen"
        elif do == "progress":
            t = max(0, min(int(float(body.get("at") or 0) * 1000), 10 ** 9))
            self.lib._get("/:/progress", raw=True, token=tok, identifier=IDENT, key=rk, time=t, state="stopped" if body.get("end") else "playing")  # noqa: SLF001
        return {"ok": True}
