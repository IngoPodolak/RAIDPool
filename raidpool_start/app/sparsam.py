"""Eingebettete Dashboards laden nur die Karten, die sie zeigen.

Home Assistant lädt auf jeder Seite alle installierten Karten, oft viele Megabyte. In der Startseite steht meist
nur ein Dashboard. Darum lässt der Server aus der Kartenliste weg, was dort sicher nicht vorkommt. Im Zweifel
bleibt eine Karte drin, und was trotzdem fehlt, lädt die Startseite nach (dash.js, „rest“).
"""
import asyncio
import json
import logging
import re

import aiohttp
from aiohttp import WSMsgType

WORD = re.compile(rb"[a-zA-Z0-9]+(?:[-_][a-zA-Z0-9]+)+")
USED = re.compile(r'"custom:([A-Za-z0-9_-]+)')
log = logging.getLogger("start")


class Sparsam:
    def __init__(self, start):
        self.start = start
        self.words = {}     # Adresse der Karte: Namen darin, None = immer laden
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

    def want(self, s, path):
        """Eine Seite wird eingebettet geöffnet: schon einmal nachsehen, was das Dashboard braucht."""
        async def look():
            cfg = json.dumps(await self.start.ask(s, {"type": "lovelace/config", "url_path": None if board == "lovelace" else board}))
            return None if '"strategy"' in cfg else {x.encode() for x in USED.findall(cfg)}
        board = path.strip("/").split("/")[0]
        old = s.pop("karten", None)
        if old:
            old.cancel()
        if board:
            s["karten"] = asyncio.ensure_future(look())
            s["karten"].add_done_callback(lambda t: t.cancelled() or t.exception())

    async def pick(self, need, resources):
        """Kartenliste ohne das, was das Dashboard sicher nicht braucht."""
        if not need or not isinstance(resources, list):
            return resources
        if any(r.get("url") not in self.words for r in resources):   # erst kennenlernen, beim nächsten Mal sparen
            if not self.job or self.job.done():
                self.job = asyncio.ensure_future(self.learn(resources))
            return resources
        try:
            types = await asyncio.wait_for(asyncio.shield(need), 3)
        except Exception:   # Dashboard unbekannt oder zu langsam: alles laden
            return resources
        return resources if types is None else [r for r in resources if self.words[r["url"]] is None or types & self.words[r["url"]]]

    async def pump(self, down, up, need):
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
                            x["result"] = await self.pick(need, x.get("result"))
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
