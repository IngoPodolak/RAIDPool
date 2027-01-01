"""YouTube: Suche, Abos, Shorts, Playlists und eigener Verlauf über die offizielle Schnittstelle (YouTube Data API v3)."""
import asyncio
import hashlib
import html
import json
import os
import re
import secrets
import time
from urllib.parse import urlencode

import aiohttp
from aiohttp import web

API = os.environ.get("RPS_YT_API", "https://www.googleapis.com/youtube/v3/")
TOKEN = os.environ.get("RPS_YT_TOKEN", "https://oauth2.googleapis.com/token")
LOGIN = os.environ.get("RPS_YT_LOGIN", "https://accounts.google.com/o/oauth2/v2/auth")
REVOKE = os.environ.get("RPS_YT_REVOKE", "https://oauth2.googleapis.com/revoke")
SPOTS = os.environ.get("RPS_SPOTS", "https://sponsor.ajay.app/api/skipSegments/")   # Gemeinschaftsdaten von SponsorBlock
KINDS = ("sponsor", "selfpromo", "interaction", "intro", "outro", "preview")
OEMBED = os.environ.get("RPS_YT_OEMBED", "https://www.youtube.com/oembed")
SCOPE = "https://www.googleapis.com/auth/youtube"   # lesen, dazu Videos in eigene Playlists legen
TALK = "https://www.googleapis.com/auth/youtube.force-ssl"   # Kommentare lesen und schreiben, Bewertungen
GMAIL = "https://www.googleapis.com/auth/gmail.modify"
PEOPLE = "https://www.googleapis.com/auth/contacts.readonly"   # nur lesen, für die Suche nach Personen
VID = re.compile(r"[\w-]{11}")
PAGES = ("home", "shorts", "subs", "hist", "lists", "list", "liked", "chan", "search")


def seconds(iso):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    return sum(int(x or 0) * f for x, f in zip(m.groups(), (86400, 3600, 60, 1))) if m else 0


def video(x):
    n, c, p = x.get("snippet", {}), x.get("contentDetails", {}), x.get("player", {})
    th, s = n.get("thumbnails", {}), seconds(c.get("duration"))
    tall = int(p.get("embedHeight") or 0) > int(p.get("embedWidth") or 1)
    return {"v": x["id"], "t": n.get("title", ""), "by": n.get("channelTitle", ""), "c": n.get("channelId", ""), "at": n.get("publishedAt", ""),
            "th": (th.get("medium") or th.get("default") or {}).get("url", ""), "s": s, "live": n.get("liveBroadcastContent") == "live",
            "n": int(x.get("statistics", {}).get("viewCount", 0) or 0), "short": bool(tall and 0 < s <= 180)}


def chapters(text):
    """Kapitel wie bei YouTube: mindestens drei Zeitangaben am Zeilenanfang, aufsteigend, die erste bei 0:00."""
    out = []
    for line in text.splitlines():
        m = re.match(r"\s*[\[(]?((?:\d{1,2}:)?\d{1,2}:\d{2})[\])]?\s*[-–—:|]?\s*(\S.*)", line)
        if m:
            t = 0
            for x in m[1].split(":"):
                t = t * 60 + int(x)
            if out and t <= out[-1]["a"]:
                continue
            out.append({"a": t, "t": m[2].strip()[:120]})
    return out if len(out) >= 3 and out[0]["a"] == 0 else []


class Tube:
    def __init__(self, app, folder):
        self.app, self.dir, self.cache, self.locks, self.users = app, folder, {}, {}, {}
        self.asked = {}   # Anmeldungen, die ein anderer Browser zu Ende führt (nur auf dem eigenen Gerät, RAIDPool OS)

    # ------------------------------------------------------------ Ablage, nur für die App lesbar
    def read(self, name, default):
        try:
            return json.loads((self.dir / name).read_text())
        except (OSError, ValueError):
            return default

    def write(self, name, value):
        self.dir.mkdir(exist_ok=True, mode=0o700)
        tmp = self.dir / (name + ".tmp")
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump(value, f)
        os.replace(tmp, self.dir / name)

    async def user(self, s):
        """Benutzer in Home Assistant. Jeder hat seinen eigenen Verlauf und seine eigene Verbindung."""
        if "tube" not in s:
            me = await self.app.ask(s, {"type": "auth/current_user"})
            s["tube"], s["boss"] = hashlib.sha256(str(me["id"]).encode()).hexdigest()[:24], bool(me.get("is_admin") or me.get("is_owner"))
        k = s["tube"]
        if k not in self.users:
            self.users[k] = {"k": k, **self.read(k + ".json", {})}
        return self.users[k]

    def keep(self, u):
        self.write(u["k"] + ".json", {k: v for k, v in u.items() if k in ("refresh", "name", "hist", "later", "queue", "mail", "people", "addr")})

    def setup(self):
        old = self.dir.parent / "youtube.key"   # aus 0.6.0
        if old.is_file():
            self.write("app.json", {**self.read("app.json", {}), "key": old.read_text().strip()})
            old.unlink()
        return self.read("app.json", {})

    # ------------------------------------------------------------ Abrufe
    async def token(self, u):
        if u.get("until", 0) > time.time() + 60:
            return u["access"]
        a = self.setup()
        if not u.get("refresh") or not a.get("id"):
            return None
        async with self.app.http.post(TOKEN, data={"grant_type": "refresh_token", "refresh_token": u["refresh"], "client_id": a["id"], "client_secret": a["secret"]}) as r:
            d = await r.json(content_type=None)
        if r.status != 200:
            if d.get("error") == "invalid_grant":
                u.pop("refresh", None)
                self.keep(u)
                raise ValueError("Die Verbindung zu deinem Google-Konto ist abgelaufen. Bitte neu anmelden.")
            raise ValueError("Google antwortet gerade nicht")
        u["access"], u["until"] = d["access_token"], time.time() + int(d.get("expires_in", 3000))
        return u["access"]

    async def get(self, u, what, **p):
        t, head = await self.token(u), {}
        if t:
            head["Authorization"] = "Bearer " + t
        else:
            p["key"] = self.setup().get("key", "")
        async with self.app.http.get(API + what, params={k: str(v) for k, v in p.items() if v not in (None, "")}, headers=head, timeout=aiohttp.ClientTimeout(total=12)) as r:
            d = await r.json(content_type=None)
        if r.status == 200:
            return d
        why = {x.get("reason", "") for x in (d or {}).get("error", {}).get("errors", [])}
        if why & {"quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded"}:
            raise ValueError("Das kostenlose Tageskontingent von YouTube ist aufgebraucht. Morgen geht es weiter.")
        if r.status in (400, 401, 403):
            raise ValueError("YouTube lehnt die Anfrage ab. Ist die „YouTube Data API v3“ eingeschaltet?")
        raise ValueError("YouTube antwortet gerade nicht")

    async def once(self, key, ttl, make, new=False):
        """Merkt sich Antworten, damit das Tageskontingent reicht. Gleichzeitige Anfragen warten aufeinander."""
        async with self.locks.setdefault(key, asyncio.Lock()):
            hit = self.cache.get(key)
            if hit and time.time() - hit[0] < (60 if new else ttl):
                return hit[1]
            val = await make()
            for old in sorted(self.cache, key=lambda k: self.cache[k][0])[:-300]:
                del self.cache[old]
                self.locks.pop(old, None)
            self.cache[key] = (time.time(), val)
            return val

    async def videos(self, u, ids):
        ids, out = list(dict.fromkeys(ids)), {}
        for i in range(0, len(ids), 50):
            d = await self.get(u, "videos", part="snippet,contentDetails,statistics,player", maxHeight=360, maxWidth=640, id=",".join(ids[i:i + 50]))
            out.update((x["id"], video(x)) for x in d.get("items", []))
        return [out[i] for i in ids if i in out]

    async def channels(self, u, new=False):
        async def make():
            out, page = [], None
            for _ in range(12):
                d = await self.get(u, "subscriptions", part="snippet", mine="true", maxResults=50, order="alphabetical", pageToken=page)
                for x in d.get("items", []):
                    n = x["snippet"]
                    out.append({"c": n["resourceId"]["channelId"], "n": n.get("title", ""), "th": (n.get("thumbnails", {}).get("default") or {}).get("url", "")})
                page = d.get("nextPageToken")
                if not page:
                    break
            return out
        return await self.once("ch:" + u["k"], 6 * 3600, make, new)

    async def uploads(self, u, channel, n):
        d = await self.get(u, "playlistItems", part="contentDetails", playlistId="UU" + channel[2:], maxResults=n)
        return [(x["contentDetails"].get("videoPublishedAt", ""), x["contentDetails"]["videoId"]) for x in d.get("items", [])]

    async def feed(self, u, new=False):
        """Neueste Videos aller Abos. Kostet je Kanal einen Punkt vom Kontingent, deshalb eine Stunde gemerkt."""
        async def make():
            gate, bad = asyncio.Semaphore(10), []

            async def one(c):
                async with gate:
                    try:
                        return await self.uploads(u, c["c"], 6)
                    except ValueError as e:   # leerer Kanal oder Störung
                        bad.append(e)
                        return []
            ch = await self.channels(u, new)
            got = sorted((x for l in await asyncio.gather(*map(one, ch)) for x in l), reverse=True)
            if ch and not got and bad:
                raise bad[0]
            return await self.videos(u, [v for _, v in got[:150]])
        return await self.once("feed:" + u["k"], 3600, make, new)

    async def popular(self, u):
        async def make():
            d = await self.get(u, "videos", part="snippet,contentDetails,statistics,player", maxHeight=360, maxWidth=640, chart="mostPopular", regionCode="DE", maxResults=36)
            return [video(x) for x in d.get("items", [])]
        return await self.once("popular", 6 * 3600, make)

    async def find(self, u, q, **more):
        async def make():
            d = await self.get(u, "search", part="id", type="video", q=q, maxResults=more.pop("n", 24), relevanceLanguage="de", regionCode="DE", **more)
            return await self.videos(u, [x["id"]["videoId"] for x in d.get("items", []) if x.get("id", {}).get("videoId")])
        return await self.once("q:" + q.lower() + json.dumps(more, sort_keys=True), 6 * 3600, make)

    # ------------------------------------------------------------ Seiten
    async def page(self, request):
        u, q = await self.user(self.app.session(request)), request.query
        p = q.get("p", "home") if q.get("p") in PAGES else "home"
        new, a, on = q.get("new") == "1", self.setup(), bool(u.get("refresh"))
        base = {"key": bool(a.get("key") or on), "app": bool(a.get("id")), "me": u.get("name") if on else None, "items": []}
        if p == "hist":
            return web.json_response(base | {"key": True, "items": u.get("hist", [])[:300]})
        if p == "list" and q.get("id") == "later":
            return web.json_response(base | {"key": True, "items": u.get("later", [])})
        if p == "lists" and not on:
            return web.json_response(base | {"key": True, "lists": [self.later(u)]})
        if not base["key"]:
            return web.json_response(base)
        if p in ("subs", "liked") and not on:
            return web.json_response(base | {"login": True})
        text = " ".join(q.get("q", "").split())[:120]
        ident = q.get("id", "") if re.fullmatch(r"[\w-]{2,64}", q.get("id", "")) else ""
        if p == "search" and text:
            base["items"] = await self.find(u, text)
        elif p == "subs":
            base["channels"] = await self.channels(u, new)
            base["items"] = [x for x in await self.feed(u, new) if not x["short"]][:96]
        elif p == "shorts":
            own = [x for x in await self.feed(u, new) if x["short"]] if on else []
            more = [x for x in await self.find(u, "#shorts", videoDuration="short", n=50) if x["short"]] if len(own) < 40 else []
            seen = {x["v"] for x in own}
            base["items"] = own[:80] + [x for x in more if x["v"] not in seen]
        elif p == "liked":
            async def liked():
                d = await self.get(u, "videos", part="snippet,contentDetails,statistics,player", maxHeight=360, maxWidth=640, myRating="like", maxResults=50)
                return [video(x) for x in d.get("items", [])]
            base["items"] = await self.once("liked:" + u["k"], 900, liked, new)
        elif p == "lists":
            async def lists():
                d = await self.get(u, "playlists", part="snippet,contentDetails", mine="true", maxResults=50)
                return [{"id": x["id"], "t": x["snippet"].get("title", ""), "n": x.get("contentDetails", {}).get("itemCount", 0),
                         "th": (x["snippet"].get("thumbnails", {}).get("medium") or {}).get("url", "")} for x in d.get("items", [])]
            base["lists"] = [self.later(u)] + await self.once("lists:" + u["k"], 900, lists, new)
        elif p == "list" and ident:
            async def entries():
                d = await self.get(u, "playlistItems", part="contentDetails", playlistId=ident, maxResults=50)
                return await self.videos(u, [x["contentDetails"]["videoId"] for x in d.get("items", [])])
            base["items"] = await self.once(f"list:{u['k']}:{ident}", 900, entries, new)
        elif p == "chan" and ident.startswith("UC"):
            async def channel():
                return await self.videos(u, [v for _, v in await self.uploads(u, ident, 50)])
            base["items"] = await self.once("chan:" + ident, 1800, channel, new)
        else:
            go = [x for x in u.get("hist", []) if x.get("s") and 20 < x.get("pos", 0) < x["s"] * 0.92][:6]
            base["parts"] = [["Weiterschauen", go]] if go else []
            if on:
                try:
                    base["parts"].append(["Neu in deinen Abos", [x for x in await self.feed(u, new) if not x["short"]][:24]])
                    base["parts"].append(["Shorts", [x for x in await self.feed(u) if x["short"]][:14]])
                except ValueError as e:
                    base["note"] = str(e)
                base["on"] = bool(u.get("refresh"))
            try:
                base["parts"].append(["Gerade beliebt", [x for x in await self.popular(u) if not x["short"]]])
            except ValueError as e:
                if not any(x[1] for x in base["parts"]):
                    raise
                base.setdefault("note", str(e))
            base["parts"] = [x for x in base["parts"] if x[1]]
        return web.json_response(base)

    @staticmethod
    def later(u):
        x = u.get("later", [])
        return {"id": "later", "t": "Später ansehen", "n": len(x), "th": x[0]["th"] if x else ""}

    @staticmethod
    def row(d, old):
        num = lambda k: max(0, min(int(d.get(k) or 0), 10 ** 6))  # noqa: E731
        text = lambda k, n: str(d.get(k) or old.get(k, ""))[:n]  # noqa: E731
        return {"v": d["v"], "t": text("t", 200), "by": text("by", 100), "th": f"https://i.ytimg.com/vi/{d['v']}/mqdefault.jpg", "s": num("s") or old.get("s", 0)}

    async def list(self, request):
        """Legt ein Video in „Später ansehen“ (nur hier, YouTube gibt seine Liste nicht frei) oder in eine Playlist bei YouTube."""
        u, d = await self.user(self.app.session(request)), await request.json()
        if d.get("drop"):
            u["later"] = [x for x in u.get("later", []) if x["v"] != d["drop"]]
            self.keep(u)
            return web.json_response({"ok": True, "text": "Entfernt"})
        if not VID.fullmatch(str(d.get("v", ""))):
            raise ValueError("Kein Video")
        if d.get("list") == "later":
            u["later"] = [self.row(d, {})] + [x for x in u.get("later", []) if x["v"] != d["v"]][:499]
            self.keep(u)
            return web.json_response({"ok": True, "text": "Steht jetzt in „Später ansehen“"})
        if not u.get("refresh"):
            raise ValueError("Dafür bitte zuerst mit Google anmelden")
        ident = str(d.get("list", ""))
        if not ident:
            name = " ".join(str(d.get("name", "")).split())[:120]
            if not name:
                raise ValueError("Bitte einen Namen eingeben")
            ident = (await self.send(u, "playlists", "snippet,status", {"snippet": {"title": name}, "status": {"privacyStatus": "private"}}))["id"]
        elif not re.fullmatch(r"[\w-]{2,64}", ident):
            raise ValueError("Unbekannte Playlist")
        await self.send(u, "playlistItems", "snippet", {"snippet": {"playlistId": ident, "resourceId": {"kind": "youtube#video", "videoId": d["v"]}}})
        for k in ("lists:" + u["k"], f"list:{u['k']}:{ident}"):
            self.cache.pop(k, None)
        return web.json_response({"ok": True, "text": "Zur Playlist hinzugefügt"})

    async def form(self, request):
        """Seitenverhältnis eines Videos. Die Startseite legt damit die Einblendungen des Players außerhalb des Bildes."""
        await self.user(self.app.session(request))
        v = request.query.get("v", "")
        if not VID.fullmatch(v):
            raise ValueError("Kein Video")

        async def make():
            async with self.app.http.get(OEMBED, params={"format": "json", "url": "https://www.youtube.com/watch?v=" + v}, timeout=aiohttp.ClientTimeout(total=8)) as r:
                d = await r.json(content_type=None) if r.status == 200 else {}
            w, h = d.get("width") or 0, d.get("height") or 0
            x = w / h if w and h else 0
            return next((a / b for a, b in ((16, 9), (4, 3), (9, 16), (1, 1), (21, 9), (3, 4), (3, 2), (2, 1)) if x and abs(x * b / a - 1) < 0.02), round(x, 3))
        try:
            x = await self.once("form:" + v, 7 * 86400, make)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            x = 0
        return web.json_response({"r": x})

    async def spots(self, request):
        """Werbestellen (SponsorBlock) und Kapitel (Zeitangaben der Beschreibung). SponsorBlock erfährt nur vier Zeichen eines Prüfwerts, nicht das Video."""
        u, v = await self.user(self.app.session(request)), request.query.get("v", "")
        if not VID.fullmatch(v):
            raise ValueError("Kein Video")

        async def make():
            h = hashlib.sha256(v.encode()).hexdigest()[:4]
            async with self.app.http.get(SPOTS + h, params={"categories": json.dumps(KINDS), "actionTypes": '["skip"]'}, timeout=aiohttp.ClientTimeout(total=8)) as r:
                if r.status not in (200, 404):
                    raise ValueError("SponsorBlock antwortet nicht")
                d = await r.json(content_type=None) if r.status == 200 else []
            out = []
            for x in next((y.get("segments", []) for y in d if y.get("videoID") == v), []):
                a, b = (list(x.get("segment") or []) + [0, 0])[:2]
                if x.get("category") in KINDS and b - a >= 1:
                    out.append({"a": round(float(a), 2), "b": round(float(b), 2), "k": x["category"], "d": round(float(x.get("videoDuration") or 0))})
            return sorted(out, key=lambda x: x["a"])

        async def parts():
            d = await self.get(u, "videos", part="snippet,statistics", id=v)
            x = (d.get("items") or [{}])[0]
            n, z, text = x.get("snippet", {}), x.get("statistics", {}), x.get("snippet", {}).get("description", "")
            return {"chapters": chapters(text), "text": text, "c": n.get("channelId", ""), "by": n.get("channelTitle", ""), "at": n.get("publishedAt", ""),
                    "n": int(z.get("viewCount") or 0), "likes": int(z["likeCount"]) if z.get("likeCount") else None, "talks": int(z["commentCount"]) if z.get("commentCount") else None}

        async def quiet(job):
            try:
                return await job
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, TypeError):
                return []
        can = bool(self.setup().get("key") or u.get("refresh"))
        a, c = await asyncio.gather(quiet(self.once("spots:" + v, 3600, make)), quiet(self.once("info:" + v, 3600, parts)) if can else asyncio.sleep(0, []))
        c = c or {}
        return web.json_response({"spots": a, "chapters": c.get("chapters", []), "info": c or None})

    async def talk(self, request):
        """Kommentare: lesen (v, sort, page), Antworten (parent, page), schreiben (POST v oder parent mit text)."""
        u = await self.user(self.app.session(request))
        q = await request.json() if request.method == "POST" else request.query
        v, parent = str(q.get("v") or ""), str(q.get("parent") or "")
        if not (VID.fullmatch(v) or re.fullmatch(r"[\w.-]{10,80}", parent)):
            raise ValueError("Kein Video")
        key = self.setup().get("key")
        if request.method == "POST":
            text = str(q.get("text") or "").strip()[:9000]
            if not text:
                raise ValueError("Der Kommentar ist leer")
            if not u.get("talk"):
                return web.json_response({"ask": True, "me": bool(u.get("refresh"))})
            x = await (self.call(u, "POST", "comments", {"part": "snippet"}, {"snippet": {"parentId": parent, "textOriginal": text}}) if parent
                       else self.call(u, "POST", "commentThreads", {"part": "snippet"}, {"snippet": {"videoId": v, "topLevelComment": {"snippet": {"textOriginal": text}}}}))
            return web.json_response({"item": self.word(x if parent else x["snippet"]["topLevelComment"])})
        if not key and not u.get("talk"):   # ohne eigenen Schlüssel verlangt YouTube dafür eine Zustimmung mehr
            return web.json_response({"ask": True, "me": bool(u.get("refresh")), "items": []})
        p = {"part": "snippet", "maxResults": 50 if parent else 30, "textFormat": "plainText", "pageToken": str(q.get("page") or "")}
        p |= {"parentId": parent} if parent else {"videoId": v, "order": "time" if q.get("sort") == "time" else "relevance"}
        d = await self.call(u, "GET", "comments" if parent else "commentThreads", p)
        out = []
        for x in d.get("items", []):
            n = x.get("snippet", {})
            out.append(self.word(x) if parent else self.word(n.get("topLevelComment", {})) | {"re": int(n.get("totalReplyCount") or 0), "kann": bool(n.get("canReply"))})
        return web.json_response({"items": out, "next": d.get("nextPageToken") or "", "schreiben": bool(u.get("talk"))})

    @staticmethod
    def word(x):
        n = x.get("snippet", {})
        return {"id": x.get("id", ""), "by": n.get("authorDisplayName", ""), "th": n.get("authorProfileImageUrl", ""), "c": (n.get("authorChannelId") or {}).get("value", ""),
                "t": n.get("textOriginal") or n.get("textDisplay") or "", "n": int(n.get("likeCount") or 0), "at": n.get("publishedAt", ""), "neu": n.get("updatedAt", "") != n.get("publishedAt", "")}

    async def call(self, u, way, what, p, body=None):
        """Wie get(), für Kommentare: mit Zustimmung das eigene Konto, sonst der Schlüssel des Servers."""
        p, head = {k: str(v) for k, v in p.items() if v not in (None, "")}, {}
        if u.get("talk"):
            head["Authorization"] = "Bearer " + str(await self.token(u))
        else:
            p["key"] = self.setup().get("key", "")
        async with self.app.http.request(way, API + what, params=p, json=body, headers=head, timeout=aiohttp.ClientTimeout(total=15)) as r:
            d = await r.json(content_type=None)
        if r.status == 200:
            return d
        why = {x.get("reason", "") for x in (d or {}).get("error", {}).get("errors", [])}
        if why & {"commentsDisabled"}:
            raise ValueError("Bei diesem Video sind Kommentare ausgeschaltet")
        if why & {"quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded"}:
            raise ValueError("Das kostenlose Tageskontingent von YouTube ist aufgebraucht. Morgen geht es weiter.")
        if why & {"insufficientPermissions", "forbidden", "ineligibleAccount"} and way == "POST":
            raise ValueError("YouTube nimmt den Kommentar nicht an. Hat dein Konto schon einen Kanal?")
        raise ValueError("YouTube gibt die Kommentare gerade nicht heraus")

    async def queue(self, request):
        """Warteschlange des Benutzers: lesen, oder als Ganzes in neuer Reihenfolge ablegen."""
        u = await self.user(self.app.session(request))
        if request.method == "POST":
            d, l, seen = await request.json(), [], set()
            for x in (d.get("items") if isinstance(d, dict) and isinstance(d.get("items"), list) else [])[:300]:
                if isinstance(x, dict) and VID.fullmatch(str(x.get("v", ""))) and x["v"] not in seen:
                    seen.add(x["v"])
                    l.append(self.row(x, {}) | {"pos": max(0, min(int(x.get("pos") or 0), 10 ** 6))})
            u["queue"] = l
            self.keep(u)
        return web.json_response({"items": u.get("queue", [])})

    async def send(self, u, what, part, body):
        t = await self.token(u)
        async with self.app.http.post(API + what, params={"part": part}, json=body, headers={"Authorization": "Bearer " + str(t)}, timeout=aiohttp.ClientTimeout(total=12)) as r:
            d = await r.json(content_type=None)
        if r.status != 200:
            raise ValueError("YouTube hat das Video nicht hinzugefügt. Vielleicht ist das Tageskontingent aufgebraucht.")
        return d

    # ------------------------------------------------------------ Einrichten und verbinden
    def back_url(self):
        return self.app.o["base"] + "/x/google/back"

    async def info(self, request):
        s = self.app.session(request)
        u, a = await self.user(s), self.setup()
        return web.json_response({"admin": s["boss"], "key": bool(a.get("key")), "app": bool(a.get("id")), "me": u.get("name") if u.get("refresh") else None, "mail": bool(u.get("mail")), "people": bool(u.get("people")), "talk": bool(u.get("talk")), "back": self.back_url(), "lacks": a.get("lacks") if a.get("id") and a.get("lacks") == a["id"] else ""}, headers={"Cache-Control": "no-store"})

    async def save(self, request):
        s = self.app.session(request)
        u, d, a = await self.user(s), await request.json(), self.setup()
        if ("id" in d or "key" in d or "file" in d) and not s["boss"]:
            raise ValueError("Das kann nur ein Administrator einrichten")
        lacks = False
        if "file" in d:   # Datei client_secret_….json aus der Google Cloud Console
            w = d["file"].get("web") if isinstance(d["file"], dict) else None
            if not isinstance(w, dict):
                raise ValueError("Das ist nicht die Datei einer „Webanwendung“ von Google")
            # Fehlt die Adresse dieses Geräts darin, lässt sie sich bei Google nachtragen. Die Datei bleibt gültig
            d = {"id": w.get("client_id", ""), "secret": w.get("client_secret", "")}
            lacks = self.back_url() not in (w.get("redirect_uris") or [])
        if d.get("out"):
            t = u.pop("refresh", None)
            for k in ("access", "until", "name", "mail", "people", "talk", "addr", "labels"):
                u.pop(k, None)
            self.app.mail.books.pop(u["k"], None)
            self.keep(u)
            for k in [k for k in self.cache if u["k"] in k]:
                del self.cache[k]
            if t:
                try:
                    async with self.app.http.post(REVOKE, data={"token": t}):
                        pass
                except (aiohttp.ClientError, asyncio.TimeoutError):
                    pass
        elif "id" in d:
            cid, sec = str(d.get("id", "")).strip(), str(d.get("secret", "")).strip()
            if not re.fullmatch(r"[\w.-]{10,200}\.apps\.googleusercontent\.com", cid):
                raise ValueError("Die Client-ID endet auf .apps.googleusercontent.com. Bitte prüfen.")
            if not re.fullmatch(r"[\w-]{10,100}", sec):
                raise ValueError("Das sieht nicht nach einem Clientschlüssel aus")
            self.write("app.json", {**a, "id": cid, "secret": sec, "lacks": cid if lacks else ""})
        elif "key" in d:
            key = str(d["key"]).strip()
            if key and not re.fullmatch(r"[\w-]{20,80}", key):
                raise ValueError("Das sieht nicht nach einem Schlüssel aus")
            if key:
                async with self.app.http.get(API + "videos", params={"part": "id", "chart": "mostPopular", "regionCode": "DE", "maxResults": "1", "key": key}) as r:
                    if r.status != 200:
                        raise ValueError("YouTube nimmt den Schlüssel nicht an. Ist die „YouTube Data API v3“ dafür eingeschaltet?")
            self.write("app.json", {**a, "key": key})
        return web.json_response({"ok": True})

    async def login(self, request):
        s = self.app.session(request)
        u, a = await self.user(s), self.setup()
        mail = bool(request.query.get("mail") or u.get("mail"))   # eine neue Anmeldung soll Gmail nicht wieder verlieren
        people = bool(request.query.get("people") or u.get("people"))
        talk = bool(request.query.get("talk") or u.get("talk"))
        if not a.get("id"):
            raise ValueError("Google ist auf diesem Server noch nicht eingerichtet")
        state = secrets.token_urlsafe(24)
        r = web.HTTPFound(LOGIN + "?" + urlencode({"client_id": a["id"], "redirect_uri": self.back_url(), "response_type": "code", "scope": SCOPE + (" " + GMAIL if mail else "") + (" " + PEOPLE if people else "") + (" " + TALK if talk else ""), "include_granted_scopes": "true",
                                                  "access_type": "offline", "prompt": "select_account consent", "state": state}))
        if getattr(self.app, "apart", False) and request.query.get("ask"):   # Google lehnt Fenster wie das der Startseite ab, dort übernimmt Chrome
            self.asked = {k: v for k, v in self.asked.items() if v[1] > time.time() - 900}
            self.asked[state] = (s, time.time())
            return web.json_response({"url": r.location}, headers={"Cache-Control": "no-store"})
        r.set_cookie("rps_yt", state, path="/x/google", max_age=900, httponly=True, secure=self.app.secure, samesite="Lax")
        raise r

    async def back(self, request):
        want, state = request.cookies.get("rps_yt", ""), request.query.get("state", "")
        text, ok = "Die Anmeldung ist abgelaufen. Bitte noch einmal versuchen.", False
        far = self.asked.pop(state, None)
        if far and far[1] > time.time() - 900:
            want = state
        else:
            far = None
        u = await self.user(far[0] if far else self.app.session(request))
        if want and secrets.compare_digest(want.encode(), state.encode()):
            if request.query.get("error"):
                text = "Du hast die Anmeldung abgebrochen."
            else:
                a = self.setup()
                async with self.app.http.post(TOKEN, data={"grant_type": "authorization_code", "code": request.query.get("code", ""), "redirect_uri": self.back_url(),
                                                          "client_id": a.get("id", ""), "client_secret": a.get("secret", "")}) as r:
                    d = await r.json(content_type=None)
                if r.status != 200 or not d.get("refresh_token"):
                    text = "Google hat die Anmeldung nicht bestätigt. Bitte noch einmal versuchen. Bleibt es dabei, muss ein Administrator den Zugang prüfen."
                elif SCOPE not in d.get("scope", SCOPE).split():
                    text = "Der Haken für dein YouTube-Konto hat gefehlt. Bitte noch einmal anmelden und ihn setzen."
                else:
                    u["refresh"], u["access"], u["until"] = d["refresh_token"], d["access_token"], time.time() + int(d.get("expires_in", 3000))
                    u["mail"] = GMAIL in d.get("scope", "").split()
                    u["people"] = PEOPLE in d.get("scope", "").split()
                    u["talk"] = TALK in d.get("scope", "").split()
                    self.app.mail.books.pop(u["k"], None)
                    u.pop("addr", None)
                    u.pop("labels", None)
                    try:
                        c = (await self.get(u, "channels", part="snippet", mine="true")).get("items", [])
                        u["name"] = c[0]["snippet"]["title"] if c else "YouTube"
                        text, ok = "Du bist angemeldet. Dieses Fenster kannst du schließen.", True
                    except ValueError as e:
                        u.pop("refresh")
                        text = str(e)
                    self.keep(u)
                    if far:
                        self.app.tresor.job = asyncio.ensure_future(self.app.tresor.quiet(far[0]))
        r = web.Response(content_type="text/html", text=f"""<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Google</title>
<style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#0b0f18;color:#fff;font:18px/1.5 Roboto,system-ui,sans-serif;text-align:center;padding:20px}}a{{color:#8fbcff}}</style>
<div><p>{html.escape(text)}</p>{"" if far else '<p><a href="/#youtube">Zur Startseite</a></p>'}</div>{"<script>new BroadcastChannel('rps-yt').postMessage('ok');setTimeout(()=>window.close(),900)</script>" if ok else ""}</html>""")
        r.del_cookie("rps_yt", path="/x/google")
        return r

    async def seen(self, request):
        """Eigener Verlauf: YouTube gibt seinen nicht heraus."""
        u, d = await self.user(self.app.session(request)), await request.json()
        h = u.setdefault("hist", [])
        if d.get("clear"):
            h.clear()
        elif d.get("drop"):
            u["hist"] = [x for x in h if x["v"] != d["drop"]]
        elif VID.fullmatch(str(d.get("v", ""))):
            old = next((x for x in h if x["v"] == d["v"]), {})
            row = {**self.row(d, old), "pos": max(0, min(int(d.get("pos") or 0), 10 ** 6)), "when": int(time.time())}
            u["hist"] = [row] + [x for x in h if x["v"] != d["v"]][:999]
        else:
            raise ValueError("Kein Video")
        self.keep(u)
        return web.json_response({"ok": True})
