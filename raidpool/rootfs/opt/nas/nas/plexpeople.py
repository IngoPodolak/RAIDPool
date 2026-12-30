"""Personen und Titel außerhalb der Mediathek: Lebenslauf, alle Filme und Serien, dazu Bewertungen von IMDb.

Die Angaben zu Personen kommen vom Katalog von Plex, abgefragt mit dem Zugang des Servers. Was davon schon in der Mediathek
liegt, entscheidet dagegen das Konto des Benutzers. IMDb erlaubt nur seine Datenpakete und nur privat, deshalb lädt der Server
sie erst, wenn ein Administrator das bestätigt hat."""
import gzip
import logging
import os
import re
import sqlite3
import threading
import time
import urllib.parse
import urllib.request

from . import config

log = logging.getLogger("nas")
HOSTS = ("https://discover.provider.plex.tv", "https://metadata.provider.plex.tv")
if config.DEV and os.environ.get("RAIDPOOL_PLEX_TV"):
    HOSTS = (os.environ["RAIDPOOL_PLEX_TV"] + "/cloud",)
KEY = re.compile(r"[0-9a-f]{24}")
GROUPS = {"actor": "Schauspiel", "cast": "Schauspiel", "acting": "Schauspiel", "director": "Regie", "directing": "Regie", "writer": "Drehbuch", "writing": "Drehbuch",
          "producer": "Produktion", "production": "Produktion", "creator": "Idee", "self": "Als er oder sie selbst", "host": "Moderation", "guest": "Gastauftritte", "crew": "Mitarbeit"}
IMDB = (config.DEV and os.environ.get("RAIDPOOL_IMDB")) or "https://datasets.imdbws.com/title.ratings.tsv.gz"


def imdb_id(m):
    """IMDb-Kennung aus den Verweisen eines Titels."""
    for g in m.get("Guid") or []:
        x = re.fullmatch(r"imdb://(tt\d{5,12})", str(g.get("id") or ""))
        if x:
            return x[1]
    return ""


class PlexPeople:
    def __init__(self, view, folder=None):
        self.view, self.lib = view, view.lib
        self.db = os.path.join(folder or config.DATA_DIR, "imdb.db")
        self.lock, self.busy, self.bad = threading.Lock(), False, ""

    def _cloud(self, path, **p):
        """Katalog von Plex. Die Antwort ist für alle Benutzer gleich und darf länger liegen."""
        def make():
            err = None
            for host in HOSTS:
                try:
                    j = self.lib._http(host + path + ("?" + urllib.parse.urlencode(p) if p else ""), {  # noqa: SLF001
                        "Accept": "application/json", "Accept-Language": "de", "X-Plex-Language": "de", "X-Plex-Token": self.lib.cfg().get("token") or "",
                        "X-Plex-Client-Identifier": self.view.users.data["client"], "X-Plex-Product": "RAIDPool"}, timeout=20)
                    return (j or {}).get("MediaContainer") or {}
                except ValueError as e:
                    err = e
            log.info("Plex-Katalog %s: %s", path.split("/")[2] if path.count("/") > 1 else path, err)
            raise ValueError("Der Katalog von Plex antwortet gerade nicht")
        return self.view.shared("cloud:" + path + urllib.parse.urlencode(p), 6 * 3600, make)

    def _mine(self):
        """Was der Benutzer in seinen Mediatheken hat: Plex-Kennung → Titel."""
        def make():
            out = {}
            for s in self.view.sections():
                if s["kind"] in ("movie", "show"):
                    c = self.view._get(f"/library/sections/{s['k']}/all", 0, 20000, type=1 if s["kind"] == "movie" else 2)  # noqa: SLF001
                    out.update({m["guid"]: (str(m["ratingKey"]), bool(m.get("viewCount")) and s["kind"] == "movie") for m in c.get("Metadata") or [] if m.get("guid") and m.get("ratingKey")})
            return out
        return self.view._once("guids", 600, make)  # noqa: SLF001

    def _title(self, m, mine):
        guid = str(m.get("guid") or "")
        have = mine.get(guid)
        cid = guid.rsplit("/", 1)[-1]
        out = {"kind": m.get("type") or "movie", "t": m.get("title") or "", "y": m.get("year") or (str(m.get("originallyAvailableAt") or "")[:4] or None), "th": m.get("thumb") or "",
               "date": m.get("originallyAvailableAt") or ""}
        if have:
            return {**out, "rk": have[0], "seen": have[1]}
        return {**out, "cid": cid if KEY.fullmatch(cid) else ""}

    def person(self, g):
        key = g("key") or ""
        if not KEY.fullmatch(key):
            raise ValueError("Zu dieser Person kennt Plex keine weiteren Angaben")
        c = self._cloud(f"/library/people/{key}")
        m = next(iter(c.get("Metadata") or c.get("Directory") or c.get("Person") or []), None) or {}
        cg = self._cloud(f"/library/people/{key}/credits").get("CreditGroup") or []
        log.info("Plex-Katalog: Person %s, Gruppen %s, Eintrag %s", sorted(m), [(x.get("type"), x.get("title")) for x in cg], next((sorted(e) for x in cg for e in x.get("Credit") or x.get("Role") or []), []))
        mine, groups = self._mine(), {}
        for grp in cg:
            for x in grp.get("Credit") or grp.get("Role") or []:
                d = x.get("Metadata") or x
                d = d[0] if isinstance(d, list) and d else d
                if not isinstance(d, dict) or not d.get("title"):
                    continue
                it = self._title(d, mine) | {"role": x.get("role") or x.get("job") or (x.get("tag") if d is not x else "") or ""}
                name = GROUPS.get(str(grp.get("type") or "").lower()) or str(grp.get("title") or "Weitere")
                groups.setdefault(name, {}).setdefault((it.get("rk") or it.get("cid") or it["t"], it["kind"]), it)
        out = [{"t": n, "items": sorted(v.values(), key=lambda i: str(i["date"] or i["y"] or "0"), reverse=True)[:400]} for n, v in groups.items()]
        return {"t": m.get("title") or m.get("tag") or "", "text": m.get("summary") or m.get("bio") or "", "th": m.get("thumb") or "", "art": m.get("art") or "",
                "born": m.get("birthDate") or m.get("bornAt") or m.get("originallyAvailableAt") or "", "died": m.get("deathDate") or m.get("diedAt") or "",
                "place": m.get("birthPlace") or m.get("placeOfBirth") or "", "groups": out}

    def title(self, g):
        """Titel, der nicht in der Mediathek liegt."""
        cid = g("cid") or ""
        if not KEY.fullmatch(cid):
            raise ValueError("Nicht gefunden")
        m = next(iter(self._cloud(f"/library/metadata/{cid}").get("Metadata") or []), None)
        if not m:
            raise ValueError("Nicht gefunden")
        tags = lambda k: [x["tag"] for x in m.get(k) or [] if x.get("tag")]  # noqa: E731
        return {**self._title(m, self._mine()), "text": m.get("summary") or "", "tag": m.get("tagline") or "", "art": m.get("art") or "", "age": m.get("contentRating") or "",
                "dur": (m.get("duration") or 0) // 1000, "studio": m.get("studio") or "", "genres": tags("Genre")[:6], "directors": tags("Director")[:4],
                "imdb": self.imdb(imdb_id(m)), "cast": [{"key": str(r.get("tagKey") or r.get("id") or ""), "t": r["tag"], "role": r.get("role") or "", "th": r.get("thumb")}
                                                     for r in (m.get("Role") or [])[:24] if r.get("tag")]}

    # ------------------------------------------------------------ IMDb
    def imdb(self, tt):
        """Kennung, Note und Zahl der Stimmen. Ohne geladenes Datenpaket nur die Kennung für den Verweis."""
        if not tt:
            return None
        out = {"id": tt}
        if os.path.exists(self.db):
            try:
                with sqlite3.connect(f"file:{self.db}?mode=ro", uri=True, timeout=5) as c:
                    row = c.execute("SELECT s, v FROM r WHERE id=?", (int(tt[2:]),)).fetchone()
                if row:
                    out.update(note=row[0] / 10, votes=row[1])
            except sqlite3.Error as err:
                log.warning("IMDb-Bewertungen nicht lesbar: %s", err)
            self.refresh()
        return out

    def imdb_state(self):
        on = bool(self.lib.app.settings.data.get("imdb"))
        return {"on": on, "busy": self.busy, "error": self.bad, "since": int(os.path.getmtime(self.db)) if os.path.exists(self.db) else 0}

    def imdb_set(self, on):
        with self.lib.app.settings.lock:
            self.lib.app.settings.data["imdb"] = bool(on)
            self.lib.app.settings.save()
        if on:
            self.refresh()
        elif os.path.exists(self.db):
            os.remove(self.db)
        return self.imdb_state()

    def refresh(self):
        """Einmal in der Woche neu laden, im Hintergrund."""
        if not self.lib.app.settings.data.get("imdb") or self.busy or (os.path.exists(self.db) and time.time() - os.path.getmtime(self.db) < 7 * 86400):
            return
        with self.lock:
            if self.busy:
                return
            self.busy = True
        threading.Thread(target=self._load, daemon=True, name="imdb").start()

    def _load(self):
        tmp = self.db + ".neu"
        try:
            for f in (tmp, tmp + "-journal"):
                if os.path.exists(f):
                    os.remove(f)
            c = sqlite3.connect(tmp)
            c.execute("PRAGMA journal_mode=OFF")
            c.execute("PRAGMA synchronous=OFF")
            c.execute("CREATE TABLE r(id INTEGER PRIMARY KEY, s INTEGER, v INTEGER) WITHOUT ROWID")
            req = urllib.request.Request(IMDB, headers={"User-Agent": "RAIDPool"})
            with urllib.request.urlopen(req, timeout=60) as r, gzip.GzipFile(fileobj=r) as z:  # noqa: S310
                c.executemany("INSERT OR IGNORE INTO r VALUES(?,?,?)", rows(z))
            n = c.execute("SELECT count(*) FROM r").fetchone()[0]
            c.commit()
            c.close()
            if n < 1000:
                raise ValueError("Das Datenpaket ist leer")
            os.replace(tmp, self.db)
            self.bad = ""
            log.info("IMDb-Bewertungen geladen: %s Titel", n)
        except (OSError, ValueError, EOFError, sqlite3.Error) as err:
            self.bad = "Die Bewertungen von IMDb ließen sich nicht laden"
            log.warning("IMDb: %s", err)
            if os.path.exists(self.db):   # morgen wieder versuchen, bis dahin gilt der alte Stand
                os.utime(self.db, (time.time(), time.time() - 6 * 86400))
        finally:
            self.busy = False


def rows(lines):
    for line in lines:
        a = line.decode("ascii", "ignore").rstrip("\n").split("\t")
        if len(a) == 3 and re.fullmatch(r"tt\d{5,12}", a[0]):
            yield int(a[0][2:]), round(float(a[1]) * 10), int(a[2])
