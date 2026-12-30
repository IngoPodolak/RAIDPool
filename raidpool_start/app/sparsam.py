"""Eingebettete Dashboards laden nur die Karten, die sie zeigen.

Home Assistant lädt auf jeder Seite alle installierten Karten, oft viele Megabyte. In der Startseite steht meist
nur ein Dashboard. Darum lässt der Server aus der Kartenliste weg, was dort sicher nicht vorkommt. Im Zweifel
bleibt eine Karte drin. Fehlt trotzdem eine, fragt die Startseite nach genau dieser (dash.js, „rest“).
"""
import asyncio
import json
import logging
import re

import aiohttp
from aiohttp import WSMsgType, web

WORD = re.compile(rb"(?<![\w-])[a-z][a-z0-9]*(?:[-_][a-z0-9]+)+(?![\w-])")
NAME = re.compile(r"[a-z][a-z0-9]*(?:[-_][a-z0-9]+)+")
USED = re.compile(r'"custom:([A-Za-z0-9_-]+)')
log = logging.getLogger("start")


class Sparsam:
    def __init__(self, start, store=None):
        self.start, self.store = start, store
        self.words = {}     # Adresse der Karte: Namen darin, None = immer laden
        try:
            self.words = {k: None if v is None else frozenset(x.encode() for x in v) for k, v in json.loads(store.read_text()).items()}
        except (AttributeError, OSError, ValueError):
            pass
        self.job = None

    async def learn(self, resources):
        """Merkt sich je Kartendatei, welche Namen darin stehen."""
        urls = [r["url"] for r in resources if r.get("url")]
        for u in [u for u in self.words if u not in urls]:
            del self.words[u]
        for u in urls:
            if u in self.words:
                continue
            if not u.startswith("/") or u.startswith("//"):
                self.words[u] = None
                continue
            try:
                async with self.start.http.get(self.start.o["intern"] + u) as r:
                    raw = await r.content.read(-1) if r.status == 200 else b""
                self.words[u] = await asyncio.to_thread(lambda b: frozenset(WORD.findall(b)), raw) if b"customCards" in raw else None
            except (aiohttp.ClientError, asyncio.TimeoutError):
                log.debug("Karte nicht lesbar")
        if self.store:
            text = json.dumps({k: None if v is None else sorted(x.decode() for x in v) for k, v in self.words.items()})
            await asyncio.to_thread(self.store.write_text, text)

    def want(self, s, path):
        """Eine Seite wird eingebettet geöffnet: schon einmal nachsehen, was das Dashboard braucht."""
        board = path.strip("/").split("/")[0]
        old = s.pop("karten", None)
        if old:
            old.cancel()
        if board:
            s["karten"] = asyncio.ensure_future(self.types(s, board))
            s["karten"].add_done_callback(lambda t: t.cancelled() or t.exception())

    async def types(self, s, board):
        cfg = json.dumps(await self.start.ask(s, {"type": "lovelace/config", "url_path": None if board == "lovelace" else board}))
        return None if '"strategy"' in cfg else {x.encode() for x in USED.findall(cfg)}

    async def more(self, request):
        """Nachträglich gebrauchte Karten: für einzelne Namen oder für ein anderes Dashboard."""
        s, q = self.start.session(request), request.query
        off = s.get("weg") or []
        want = {x.encode() for x in q.get("n", "").split(",")[:60] if NAME.fullmatch(x)}
        if off and re.fullmatch(r"[\w-]{1,80}", q.get("board", "")):
            got = await self.types(s, q["board"])
            want = None if got is None else want | got
        out = [r for r in off if want is None or want & (self.words.get(r["url"]) or frozenset())]
        s["weg"] = [r for r in off if r not in out]
        return web.json_response([{"url": r["url"], "type": r.get("type", "module")} for r in out], headers={"Cache-Control": "no-store"})

    async def pick(self, need, resources, s=None):
        """Kartenliste ohne das, was das Dashboard sicher nicht braucht."""
        if s is not None:
            s["weg"] = []
        if not need or not isinstance(resources, list):
            return resources
        if any(r.get("url") not in self.words for r in resources):   # neue Karten kurz kennenlernen
            if not self.job or self.job.done():
                self.job = asyncio.ensure_future(self.learn(resources))
            try:
                await asyncio.wait_for(asyncio.shield(self.job), 8)
            except Exception:   # dauert zu lange: diesmal alles
                return resources
            if any(r.get("url") not in self.words for r in resources):
                return resources
        try:
            types = await asyncio.wait_for(asyncio.shield(need), 3)
        except Exception:   # Dashboard unbekannt oder zu langsam: alles laden
            return resources
        if types is None:
            return resources
        keep = [r for r in resources if self.words[r["url"]] is None or types & self.words[r["url"]]]
        if s is not None:
            s["weg"] = [r for r in resources if r not in keep]
        return keep

    async def pump(self, down, up, need, s):
        """Wie Start.pump, nur wird die Antwort auf die Kartenliste gekürzt."""
        wait = set()

        async def hin():
            async for m in down:
                if m.type == WSMsgType.TEXT:
                    if '"lovelace/resources"' in m.data:
                        for x in self.each(m.data):
                            if x.get("type") == "lovelace/resources":
                                wait.add(x.get("id"))
                    await up.send_str(m.data)
                elif m.type == WSMsgType.BINARY:
                    await up.send_bytes(m.data)

        async def her():
            async for m in up:
                if m.type == WSMsgType.TEXT:
                    data = m.data
                    if wait and '"result"' in data:
                        got = json.loads(data)
                        hit = [x for x in (got if isinstance(got, list) else [got]) if x.get("type") == "result" and x.get("id") in wait]
                        for x in hit:
                            wait.discard(x["id"])
                            x["result"] = await self.pick(need, x.get("result"), s)
                        if hit:
                            data = json.dumps(got)
                    await down.send_str(data)
                elif m.type == WSMsgType.BINARY:
                    await down.send_bytes(m.data)

        jobs = [asyncio.ensure_future(hin()), asyncio.ensure_future(her())]
        try:
            await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for j in jobs:
                j.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
            await up.close()
            await down.close()

    @staticmethod
    def each(text):
        try:
            x = json.loads(text)
        except ValueError:
            return []
        return [y for y in (x if isinstance(x, list) else [x]) if isinstance(y, dict)]
