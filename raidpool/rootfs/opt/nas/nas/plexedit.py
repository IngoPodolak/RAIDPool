"""Plex bearbeiten: Angaben, Schlagwörter, Plakate, Sammlungen, Wiedergabelisten, Sichtbarkeit und Zuordnung.

Nur für Administratoren. Jede Aktion hat feste Felder, freie Adressen oder Parameter gibt die Oberfläche nie an Plex weiter.
Filmdateien löscht dieser Teil nicht, das macht der Dateimanager über den Papierkorb."""
import base64
import binascii
import re
import urllib.parse

TYPE = {"movie": 1, "show": 2, "season": 3, "episode": 4, "artist": 8, "album": 9, "track": 10, "collection": 18}
FIELD = {"title": ("Titel", 250), "titleSort": ("Sortiertitel", 250), "originalTitle": ("Originaltitel", 250), "editionTitle": ("Fassung", 32),
         "originallyAvailableAt": ("Erschienen am", 10), "contentRating": ("Altersfreigabe", 30), "studio": ("Studio", 120), "tagline": ("Slogan", 300), "summary": ("Zusammenfassung", 8000)}
FIELDS = {"movie": ("title", "titleSort", "originalTitle", "editionTitle", "originallyAvailableAt", "contentRating", "studio", "tagline", "summary"),
          "show": ("title", "titleSort", "originalTitle", "originallyAvailableAt", "contentRating", "studio", "tagline", "summary"),
          "season": ("title", "summary"), "episode": ("title", "titleSort", "originallyAvailableAt", "contentRating", "summary"),
          "collection": ("title", "titleSort", "contentRating", "summary"), "artist": ("title", "titleSort", "summary"),
          "album": ("title", "titleSort", "originallyAvailableAt", "studio", "summary"), "track": ("title",), "playlist": ("title", "summary")}
TAG = {"genre": ("Genre", "Genre"), "director": ("Director", "Regie"), "writer": ("Writer", "Drehbuch"), "producer": ("Producer", "Produktion"),
       "country": ("Country", "Land"), "style": ("Style", "Stil"), "mood": ("Mood", "Stimmung"), "label": ("Label", "Etiketten")}
TAGS = {"movie": ("genre", "director", "writer", "producer", "country", "label"), "show": ("genre", "label"), "episode": ("director", "writer"),
        "collection": ("label",), "artist": ("genre", "country", "style", "mood"), "album": ("genre", "style", "mood", "label")}
ART = {"poster": ("posters", "poster", "thumb", "Plakat"), "art": ("arts", "art", "art", "Hintergrund"),
       "logo": ("clearLogos", "clearLogo", "clearLogo", "Logo"), "square": ("squareArts", "squareArt", "squareArt", "Quadrat")}
SHOW = {"recommended": "promotedToRecommended", "home": "promotedToOwnHome", "shared": "promotedToSharedHome"}
MAX_IMG = 12 * 1024 * 1024
GUID = re.compile(r"[\w.+-]+://[\w./?=&%:+-]{1,200}")


def _rk(v):
    if not re.fullmatch(r"\d{1,12}", str(v or "")):
        raise ValueError("Nicht gefunden")
    return str(v)


def _rks(l):
    l = [_rk(x) for x in (l if isinstance(l, list) else [l])]
    if not 0 < len(l) <= 500:
        raise ValueError("Höchstens 500 Titel auf einmal")
    return list(dict.fromkeys(l))


def _name(v, n=120):
    v = " ".join(str(v or "").split())[:n]
    if not v:
        raise ValueError("Der Name fehlt")
    return v


def picture(data):
    """Bild prüfen: nur echte Bilder, nicht zu groß."""
    try:
        b = base64.b64decode(str(data or ""), validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("Das Bild kam nicht richtig an") from None
    if len(b) > MAX_IMG:
        raise ValueError("Das Bild ist größer als 12 MB")
    if not (b[:3] == b"\xff\xd8\xff" or b[:8] == b"\x89PNG\r\n\x1a\n" or b[:4] == b"RIFF" and b[8:12] == b"WEBP"):
        raise ValueError("Bitte ein Bild als JPG, PNG oder WebP nehmen")
    return b


class PlexEdit:
    def __init__(self, view):
        self.view, self.lib = view, view.lib

    def _as(self, endpoint, fn):
        """Bearbeiten darf in Plex nur das Konto des Servers. Wiedergabelisten gehören dagegen dem Benutzer selbst."""
        mine = self.view.users.token()
        if mine and endpoint.startswith("/playlists"):
            return fn(mine)
        try:
            return fn(None)
        except ValueError as err:
            if mine and re.search(r"Fehler 40[34]", str(err)):
                return fn(mine)
            raise

    def _get(self, e, start=None, size=None, **p):
        if start is not None:
            p.update({"X-Plex-Container-Start": start, "X-Plex-Container-Size": size})
        return self._as(e, lambda t: (self.lib._get(e, timeout=25, token=t, **p) or {}).get("MediaContainer") or {})  # noqa: SLF001

    def _send(self, method, endpoint, data=None, **p):
        return self._as(endpoint, lambda t: (self.lib.send(method, endpoint, data, token=t, **p) or {}).get("MediaContainer") or {})

    def _one(self, rk, mine=False, **p):
        """„mine“: so, wie der Benutzer es in Plex sieht, statt mit dem Konto des Servers."""
        get = self.view._get if mine else self._get  # noqa: SLF001
        m = next(iter(get(f"/library/metadata/{_rk(rk)}", **p).get("Metadata") or []), None)
        if not m:
            raise ValueError("Nicht gefunden")
        return m

    def _uri(self, rks):
        mid = self.view._once("machine", 3600, lambda: self._get("/identity").get("machineIdentifier") or "")  # noqa: SLF001
        if not re.fullmatch(r"[\w-]{6,80}", mid):
            raise ValueError("Plex nennt seine Kennung nicht")
        return f"server://{mid}/com.plexapp.plugins.library/library/metadata/{','.join(rks)}"

    # ------------------------------------------------------------ Lesen
    def query(self, what, g):
        fn = {"edit": self.form, "art": self.art, "where": self.where, "visible": self.visible, "matches": self.matches, "leaves": self.leaves}.get(what)
        return fn(g) if fn else None

    def form(self, g):
        m = self._one(g("rk"), includePreferences=1, **{"X-Plex-Language": "de"})
        kind = m.get("type")
        if kind not in FIELDS:
            raise ValueError("Das lässt sich hier nicht bearbeiten")
        lock = {f.get("name") for f in m.get("Field") or [] if f.get("locked") not in (False, "0", 0)}
        prefs = []
        for s in (m.get("Preferences") or {}).get("Setting") or []:
            vals = [x.partition(":")[::2] for x in str(s.get("enumValues") or "").split("|") if ":" in x]
            if s.get("hidden") or not re.fullmatch(r"\w{1,60}", str(s.get("id") or "")) or not (vals or s.get("type") == "bool"):
                continue
            prefs.append({"k": s["id"], "t": s.get("label") or s["id"], "s": s.get("summary") or "", "v": str(s.get("value", "")).lower() if s.get("type") == "bool" else str(s.get("value", "")),
                          "vals": [[a, urllib.parse.unquote(b)] for a, b in vals] or [["true", "Ja"], ["false", "Nein"]]})
        parts = [p for x in m.get("Media") or [] for p in x.get("Part") or []]
        return {"rk": str(m["ratingKey"]), "kind": kind, "t": m.get("title") or "", "sec": str(m.get("librarySectionID") or ""), "smart": str(m.get("smart") or "0") in ("1", "True"),
                "fields": [{"k": k, "t": FIELD[k][0], "v": str(m.get(k) or ("" if k != "titleSort" else m.get("title") or "")), "lock": k in lock} for k in FIELDS[kind]],
                "tags": [{"k": k, "t": TAG[k][1], "v": [x["tag"] for x in m.get(TAG[k][0]) or [] if x.get("tag")], "lock": k in lock} for k in TAGS.get(kind, ())],
                "art": [[k, v[3]] for k, v in ART.items() if kind not in ("track",) and (kind != "playlist" or k in ("poster", "art"))], "prefs": prefs,
                "info": [[a, b] for a, b in (("Hinzugefügt", m.get("addedAt")), ("Geändert", m.get("updatedAt")), ("Kennung", str(m.get("guid") or ""))) if b],
                "files": [{"f": p.get("file") or "", "size": p.get("size") or 0} for p in parts[:40]]}

    def art(self, g):
        rk, a = _rk(g("rk")), ART.get(g("what"))
        if not a:
            raise ValueError("Unbekannte Bildart")
        out = []
        for m in self._get(f"/library/metadata/{rk}/{a[0]}").get("Metadata") or []:
            if m.get("ratingKey") and (m.get("thumb") or m.get("key")):
                out.append({"id": str(m["ratingKey"]), "th": m.get("thumb") or m["key"], "on": m.get("selected") in (True, 1, "1"), "by": m.get("provider") or ""})
        return {"items": out[:200]}

    def where(self, g):
        """Ziele für „Hinzufügen zu“: Sammlungen der Mediathek und eigene Wiedergabelisten, dazu, wo der Titel schon drin ist."""
        sec = self.view._sec(g("sec"))  # noqa: SLF001
        cols = self._get(f"/library/sections/{sec['k']}/collections", 0, 1000).get("Metadata") or []
        kind = "audio" if sec["kind"] == "artist" else "video"
        lists = [p for p in self._get("/playlists", 0, 300).get("Metadata") or [] if p.get("playlistType", kind) == kind]
        has = set()
        if g("rk"):
            has = {x.get("tag") for x in self._one(g("rk")).get("Collection") or []}

        def short(m, n):
            return {"rk": str(m["ratingKey"]), "t": m.get("title") or "", "n": int(m.get(n) or 0), "th": m.get("thumb") or m.get("composite"), "in": n == "childCount" and m.get("title") in has}
        plain = lambda m: str(m.get("smart") or "0") not in ("1", "True")  # noqa: E731 – kluge Listen füllt Plex selbst
        return {"sets": sorted((short(m, "childCount") for m in cols if plain(m)), key=lambda x: x["t"].casefold()), "lists": [short(m, "leafCount") for m in lists if plain(m)]}

    def _hub(self, rk):
        m = self._one(rk)
        if m.get("type") != "collection":
            raise ValueError("Das geht nur bei Sammlungen")
        sec = _rk(m.get("librarySectionID"))
        return sec, next(iter(self._get(f"/hubs/sections/{sec}/manage", metadataItemId=rk).get("Hub") or []), {})

    def visible(self, g):
        _, h = self._hub(_rk(g("rk")))
        return {k: h.get(v) in (True, 1, "1") for k, v in SHOW.items()}

    def matches(self, g):
        p = {"manual": 1, "language": "de-DE", "title": " ".join((g("q") or "").split())[:120]}
        if re.fullmatch(r"\d{4}", g("year") or ""):
            p["year"] = g("year")
        l = self._get(f"/library/metadata/{_rk(g('rk'))}/matches", **p).get("SearchResult") or []
        return {"items": [{"id": x["guid"], "t": x.get("name") or "", "y": x.get("year"), "score": x.get("score") or 0, "th": x.get("thumb") or "", "text": (x.get("summary") or "")[:220]} for x in l[:30] if GUID.fullmatch(str(x.get("guid") or ""))]}

    def leaves(self, g):
        """Alles Abspielbare darunter, für Zufallswiedergabe und Warteschlange."""
        rk, out, todo = _rk(g("rk")), [], []
        if g("kind") == "playlist":
            todo = self.view._get(f"/playlists/{rk}/items", 0, 2000).get("Metadata") or []
        elif g("kind") == "collection":
            todo = self.view._get(f"/library/metadata/{rk}/children", 0, 600).get("Metadata") or []
        else:
            todo = [self._one(rk, mine=True)]
        for m in todo:
            if m.get("type") in ("show", "season", "artist", "album"):
                out += self.view._get(f"/library/metadata/{_rk(m['ratingKey'])}/allLeaves", 0, 3000).get("Metadata") or []
            elif m.get("type") in ("movie", "episode", "track"):
                out.append(m)
        return {"items": self.view._items({"Metadata": out[:3000]})}  # noqa: SLF001

    # ------------------------------------------------------------ Ändern
    def act(self, body):
        fn = getattr(self, "do_" + str(body.get("do")), None) if re.fullmatch(r"[a-z]{2,12}", str(body.get("do") or "")) else None
        if not fn:
            return None
        out = fn(body) or {}
        with self.view.lock:
            self.view.memo = {k: v for k, v in self.view.memo.items() if k.split("@")[0] in ("machine", "sections")}
        return {"ok": True, **out}

    def _edit(self, m, **p):
        sec = _rk(m.get("librarySectionID"))
        self._send("PUT", f"/library/sections/{sec}/all", type=TYPE[m["type"]], id=m["ratingKey"], includeExternalMedia=1, **p)

    def do_save(self, b):
        m = self._one(b.get("rk"), includePreferences=1)
        kind, p = m.get("type"), {}
        if kind not in FIELDS:
            raise ValueError("Das lässt sich hier nicht bearbeiten")
        locks = b.get("locks") or {}
        for k, v in (b.get("fields") or {}).items():
            if k not in FIELDS[kind]:
                raise ValueError("Unbekanntes Feld")
            v = str(v or "").strip()[:FIELD[k][1]]
            if k == "title" and not v:
                raise ValueError("Der Titel darf nicht leer sein")
            if k == "originallyAvailableAt" and v and not re.fullmatch(r"\d{4}-\d\d-\d\d", v):
                raise ValueError("Das Datum stimmt nicht")
            p[k + ".value"], p[k + ".locked"] = v, 1
        if kind == "playlist":
            if p:
                self._send("PUT", f"/playlists/{_rk(b['rk'])}", **{k[:-6]: v for k, v in p.items() if k.endswith(".value")})
            return
        for k, want in (b.get("tags") or {}).items():
            if k not in TAGS.get(kind, ()) or not isinstance(want, list):
                raise ValueError("Unbekanntes Schlagwort")
            want = list(dict.fromkeys(_name(x, 80) for x in want))[:60]
            gone = [x["tag"] for x in m.get(TAG[k][0]) or [] if x.get("tag") and x["tag"] not in want]
            for i, x in enumerate(want):
                p[f"{k}[{i}].tag.tag"] = x
            if gone:   # Plex erwartet die Namen einzeln verschlüsselt, getrennt durch Kommas
                p[f"{k}[].tag.tag-"] = ",".join(urllib.parse.quote(x, safe="") for x in gone)
            p[k + ".locked"] = 1
        for k, on in locks.items():
            if k not in FIELDS[kind] and k not in TAGS.get(kind, ()):
                raise ValueError("Unbekanntes Feld")
            p[k + ".locked"] = 1 if on else 0
        if p:
            self._edit(m, **p)
        have = {s.get("id"): [x.partition(":")[0] for x in str(s.get("enumValues") or "").split("|") if ":" in x] or ["true", "false"] for s in (m.get("Preferences") or {}).get("Setting") or []}
        pref = {}
        for k, v in (b.get("prefs") or {}).items():
            if str(v) not in have.get(k, ()):
                raise ValueError("Unbekannte Einstellung")
            pref[k] = {"true": 1, "false": 0}.get(str(v), v)
        if pref:
            self._send("PUT", f"/library/metadata/{_rk(b['rk'])}/prefs", **pref)
        if kind in ("movie", "show", "episode"):
            self.lib.synced = 0   # der Dateimanager zeigt den neuen Titel beim nächsten Öffnen

    def do_art(self, b):
        rk, a = _rk(b.get("rk")), ART.get(b.get("what"))
        if not a:
            raise ValueError("Unbekannte Bildart")
        if b.get("id"):
            if str(b["id"]) not in {str(x.get("ratingKey")) for x in self._get(f"/library/metadata/{rk}/{a[0]}").get("Metadata") or []}:
                raise ValueError("Dieses Bild gibt es nicht mehr")
            self._send("PUT", f"/library/metadata/{rk}/{a[1]}", url=str(b["id"]))
            return
        old = {x["id"] for x in self.art(lambda k, d=None: {"rk": rk, "what": b["what"]}.get(k, d))["items"]}
        if b.get("data"):
            self._send("POST", f"/library/metadata/{rk}/{a[0]}", picture(b["data"]))
        else:
            u = str(b.get("url") or "").strip()
            if not re.fullmatch(r"https?://[^\s/@]+/\S{1,1500}", u):
                raise ValueError("Bitte die Adresse eines Bildes einfügen, sie beginnt mit https://")
            self._send("POST", f"/library/metadata/{rk}/{a[0]}", url=u)
        now = self.art(lambda k, d=None: {"rk": rk, "what": b["what"]}.get(k, d))["items"]
        new = next((x for x in now if x["id"] not in old), None)
        if new and not new["on"]:
            self._send("PUT", f"/library/metadata/{rk}/{a[1]}", url=new["id"])
        elif not new and not any(x["on"] for x in now):
            raise ValueError("Plex hat das Bild nicht angenommen")

    def do_add(self, b):
        """Titel in Sammlung oder Wiedergabeliste legen, auf Wunsch in eine neue."""
        rks, kind = _rks(b.get("rks")), b.get("to")
        if kind == "set":
            if b.get("rk"):
                self._send("PUT", f"/library/collections/{_rk(b['rk'])}/items", uri=self._uri(rks))
                return None
            sec, m = self.view._sec(b.get("sec")), self._one(rks[0])  # noqa: SLF001
            if m.get("type") not in TYPE or m["type"] == "collection":
                raise ValueError("Daraus lässt sich keine Sammlung machen")
            c = self._send("POST", "/library/collections", type=TYPE[m["type"]], title=_name(b.get("t")), smart=0, sectionId=sec["k"], uri=self._uri(rks))
        elif kind == "list":
            if b.get("rk"):
                self._send("PUT", f"/playlists/{_rk(b['rk'])}/items", uri=self._uri(rks))
                return None
            m = self._one(rks[0])
            c = self._send("POST", "/playlists", type="audio" if m.get("type") in ("artist", "album", "track") else "video", title=_name(b.get("t")), smart=0, uri=self._uri(rks))
        else:
            raise ValueError("Unbekanntes Ziel")
        return {"rk": str(((c.get("Metadata") or [{}])[0]).get("ratingKey") or "")}

    def do_take(self, b):
        """Titel aus Sammlung oder Wiedergabeliste nehmen, der Titel selbst bleibt."""
        into, rks = _rk(b.get("rk")), _rks(b.get("rks"))
        if b.get("to") == "list":
            l = self._get(f"/playlists/{into}/items", 0, 3000).get("Metadata") or []
            for m in l:
                if str(m.get("ratingKey")) in rks and m.get("playlistItemID"):
                    self._send("DELETE", f"/playlists/{into}/items/{_rk(m['playlistItemID'])}")
        else:
            for rk in rks:
                self._send("DELETE", f"/library/collections/{into}/items/{rk}")

    def do_drop(self, b):
        """Sammlung oder Wiedergabeliste löschen. Filme und Serien lehnt das ab."""
        rk = _rk(b.get("rk"))
        kind = self._one(rk).get("type")
        if kind not in ("collection", "playlist"):
            raise ValueError("Hier lassen sich nur Sammlungen und Wiedergabelisten löschen")
        self._send("DELETE", f"/library/collections/{rk}" if kind == "collection" else f"/playlists/{rk}")

    def do_visible(self, b):
        rk = _rk(b.get("rk"))
        sec, h = self._hub(rk)
        p = {v: 1 if b.get(k) else 0 for k, v in SHOW.items()}
        ident = str(h.get("identifier") or "")
        if re.fullmatch(r"[\w.-]{3,120}", ident):
            self._send("PUT", f"/hubs/sections/{sec}/manage/{ident}", **p)
        else:
            self._send("POST", f"/hubs/sections/{sec}/manage", metadataItemId=rk, **p)

    def do_match(self, b):
        rk = _rk(b.get("rk"))
        if not b.get("id"):
            self._send("PUT", f"/library/metadata/{rk}/unmatch")
            return
        if not GUID.fullmatch(str(b["id"])):
            raise ValueError("Unbekannter Treffer")
        self._send("PUT", f"/library/metadata/{rk}/match", guid=b["id"], name=_name(b.get("t"), 250))

    def do_refresh(self, b):
        for rk in _rks(b.get("rks")):
            self._send("PUT", f"/library/metadata/{rk}/refresh")

    def do_scan(self, b):
        self._get(f"/library/sections/{self.view._sec(b.get('sec'))['k']}/refresh")  # noqa: SLF001
