"""Verlauf für die Vorschläge im Suchfeld: besuchte Adressen und Suchbegriffe, je Benutzer getrennt, nur auf diesem Server.

Webseiten dürfen den Verlauf des Browsers nicht lesen. Deshalb lernt die Startseite selbst mit und übernimmt auf Wunsch
einmal die Verlaufsdatei von Chrome, Edge oder Firefox, den Export von Google Takeout oder exportierte Lesezeichen."""
import asyncio
import hashlib
import html
import json
import os
import re
import sqlite3
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from aiohttp import web

KEEP, SEND, LIMIT = 6000, 1500, 600 << 20
STEPS = ((4, 1), (14, .7), (31, .5), (90, .3), (10 ** 6, .12))


def score(n, typed, last, now):
    """Wie wahrscheinlich eine Seite gemeint ist: selbst eingetippt zählt am meisten, lange nicht besucht kaum noch."""
    days = max(0, (now - last) / 86400)
    return (min(typed, 20) * 6 + min(n, 60)) * next(f for d, f in STEPS if days <= d)


def split(url):
    """Adresse → (Schlüssel, Adresse ohne Anhänge, Suchbegriff). Alles hinter „?“ entfällt: Dort stehen oft Sitzungen und Zugänge."""
    try:
        p = urlsplit(url)
        host = (p.hostname or "").lower()
        port = p.port
    except ValueError:
        return None, None, None
    if p.scheme not in ("http", "https") or not host or p.username or p.password or len(url) > 4000:
        return None, None, None
    if re.fullmatch(r"(www\.)?google\.[a-z.]{2,6}", host) and p.path == "/search":
        term = " ".join((parse_qs(p.query).get("q") or [""])[0].split())
        return None, None, term[:100] or None
    path = p.path if len(p.path) <= 160 else "/"
    if re.search(r"[A-Za-z0-9_-]{40,}|/(oauth|callback|reset|verify|token|invite)\b", path, re.I):   # Einmal-Links gehören nicht in Vorschläge
        path = "/"
    at = f":{port}" if port else ""
    return host.removeprefix("www.") + at + path.rstrip("/"), f"{p.scheme}://{host}{at}{path or '/'}", None


def rows_of(file):
    """Verlaufsdatei lesen → (Adresse, Titel, Besuche, eingetippt, zuletzt)."""
    with open(file, "rb") as f:
        head = f.read(4096)
    if head.startswith(b"SQLite format 3\x00"):
        db = sqlite3.connect(f"file:{file}?mode=ro&immutable=1", uri=True)
        try:
            db.execute("PRAGMA trusted_schema=OFF")
            names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "urls" in names:      # Chrome, Edge, Brave … Zeit in µs seit 1601
                yield from ((u, t, n, k, (v or 0) / 1e6 - 11644473600) for u, t, n, k, v in db.execute("SELECT url,title,visit_count,typed_count,last_visit_time FROM urls WHERE hidden=0"))
            elif "moz_places" in names:
                yield from ((u, t, n, k, (v or 0) / 1e6) for u, t, n, k, v in db.execute("SELECT url,title,visit_count,typed,last_visit_date FROM moz_places WHERE hidden=0 AND visit_count>0"))
            else:
                raise ValueError("In dieser Datei steckt kein Browserverlauf")
        finally:
            db.close()
        return
    text = Path(file).read_text("utf-8", "replace") if os.path.getsize(file) < 200 << 20 else ""
    if text.lstrip()[:1] == "{":     # Google Takeout
        d = json.loads(text)
        for x in d.get("Browser History") or d.get("BrowserHistory") or []:
            yield x.get("url", ""), x.get("title", ""), 1, int("TYPED" in str(x.get("page_transition", "")).upper()), (x.get("time_usec") or 0) / 1e6
        return
    if "NETSCAPE-Bookmark-file" in text[:400]:
        for u, t in re.findall(r'<A HREF="([^"]+)"[^>]*>(.*?)</A>', text, re.I | re.S):
            yield html.unescape(u), html.unescape(re.sub(r"<[^>]+>", "", t)), 3, 1, time.time() - 20 * 86400
        return
    raise ValueError("Das ist keine Verlaufsdatei. Gesucht ist die Datei „History“ von Chrome.")


def merge(d, rows, now=None):
    now, got = now or time.time(), 0
    for u, t, n, typed, last in rows:
        k, url, term = split(str(u or ""))
        last = min(float(last or 0), now)
        if term:
            q = d["q"].setdefault(term.lower(), [term, 0, 0])
            q[1], q[2] = q[1] + max(1, int(n or 1)), max(q[2], last)
        elif k:
            got += 1
            e = d["u"].setdefault(k, [url, "", 0, 0, 0])
            e[2], e[3] = e[2] + max(1, int(n or 1)), e[3] + int(typed or 0)
            if last >= e[4]:
                e[0], e[1], e[4] = url, " ".join(str(t or e[1]).split())[:120], last
    trim(d, now)
    return got


def trim(d, now):
    if len(d["u"]) > KEEP:
        d["u"] = dict(sorted(d["u"].items(), key=lambda x: score(*x[1][2:], now), reverse=True)[:KEEP])
    if len(d["q"]) > 1500:
        d["q"] = dict(sorted(d["q"].items(), key=lambda x: score(x[1][1], 0, x[1][2], now), reverse=True)[:1500])
    if len(d["s"]) > 1500:
        d["s"] = dict(list(d["s"].items())[-1500:])


class Past:
    def __init__(self, app, folder):
        self.app, self.dir, self.users = app, folder, {}

    async def user(self, request):
        s = self.app.session(request)
        if "past" not in s:
            s["past"] = hashlib.sha256(str((await self.app.ask(s, {"type": "auth/current_user"}))["id"]).encode()).hexdigest()[:24]
        k = s["past"]
        if k not in self.users:
            try:
                d = json.loads((self.dir / (k + ".json")).read_text())
            except (OSError, ValueError):
                d = {}
            self.users[k] = {"u": {}, "q": {}, "s": {}, **d}
        return k, self.users[k]

    def keep(self, k):
        self.dir.mkdir(exist_ok=True, mode=0o700)
        tmp = self.dir / (k + ".tmp")
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump(self.users[k], f, ensure_ascii=False)
        os.replace(tmp, self.dir / (k + ".json"))

    async def show(self, request):
        _, d = await self.user(request)
        now = time.time()
        u = sorted(([k, e[0], e[1], round(score(*e[2:], now), 1)] for k, e in d["u"].items()), key=lambda x: -x[3])[:SEND]
        q = sorted(([e[0], round(score(e[1], 0, e[2], now), 1)] for e in d["q"].values()), key=lambda x: -x[1])[:300]
        return web.json_response({"u": u, "q": q, "s": d["s"], "n": len(d["u"])}, headers={"Cache-Control": "no-store"})

    async def note(self, request):
        """Besuch oder Suche merken, Einträge vergessen."""
        k, d = await self.user(request)
        b, now = await request.json(), time.time()
        if b.get("clear"):
            d.update(u={}, q={}, s={})
        elif b.get("drop"):
            d["u"].pop(str(b["drop"]), None)
            d["q"].pop(str(b["drop"]).lower(), None)
            d["s"] = {t: x for t, x in d["s"].items() if x != b["drop"]}
        elif b.get("q"):
            merge(d, [("https://www.google.com/search?" + "q=" + re.sub(r"[&#%+]", " ", str(b["q"]))[:100], "", 1, 0, now)], now)
        else:
            merge(d, [(str(b.get("v", "")), b.get("t", ""), 1, 1, now)], now)
            key, by = split(str(b.get("v", "")))[0], " ".join(str(b.get("by", "")).lower().split())[:40]
            if key and by:   # „eb“ meinte zuletzt diese Seite
                d["s"].pop(by, None)
                d["s"][by] = key
        self.keep(k)
        return web.json_response({"ok": True})

    async def take(self, request):
        """Verlaufsdatei übernehmen. Sie wird nur gelesen und danach sofort gelöscht."""
        k, d = await self.user(request)
        fd, name = tempfile.mkstemp()
        try:
            size = 0
            with os.fdopen(fd, "wb") as f:
                async for part in request.content.iter_chunked(1 << 18):
                    size += len(part)
                    if size > LIMIT:
                        raise ValueError("Die Datei ist zu groß")
                    f.write(part)
            new = {x: dict(d[x]) for x in "uqs"}
            try:
                got = await asyncio.to_thread(lambda: merge(new, rows_of(name)))
            except (sqlite3.Error, json.JSONDecodeError, TypeError, AttributeError) as e:
                raise ValueError("Die Datei lässt sich nicht lesen. Schließ Chrome und versuch es noch einmal.") from e
        finally:
            os.unlink(name)
        if not got:
            raise ValueError("In dieser Datei stehen keine Webseiten")
        d.update(new)
        self.keep(k)
        return web.json_response({"ok": True, "n": len(d["u"]), "q": len(d["q"])})
