"""Word, Excel und PowerPoint im Fenster bearbeiten, mit Collabora Online als App in Home Assistant.

Collabora läuft unter der Adresse der Startseite mit (/browser, /cool, /hosting) und holt die Datei hier ab. Jedes geöffnete
Dokument hat einen eigenen, zufälligen Schlüssel, der nur für diese eine Datei gilt.
"""
import asyncio
import hashlib
import os
import re
import secrets
import socket
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

import aiohttp
from aiohttp import web
from yarl import URL

SLUG = re.compile(r"[a-z0-9]{1,20}_collabora")
OWN = re.compile(r"/api/hassio_ingress/[A-Za-z0-9_-]{20,}/")
EXT = {"docx", "docm", "doc", "odt", "rtf", "xlsx", "xlsm", "xls", "ods", "csv", "pptx", "pptm", "ppt", "ppsx", "odp"}
NEW = {"docx": "Text", "xlsx": "Tabelle", "pptx": "Präsentation"}
LIFE = 12 * 3600
MOST = 200 * 1024 * 1024


class Office:
    def __init__(self, app):
        self.app, self.docs, self.host, self.found = app, {}, "", {}

    # ------------------------------------------------------------ Datei über RAIDPool, mit den Rechten des Benutzers
    async def rp(self, d, what, /, method="GET", data=None, **q):
        url = self.app.o["intern"] + d["base"] + "api/" + what + "?" + urlencode(q)
        for fresh in (False, True):
            r = await self.app.http.request(method, url, data=data, headers={"Cookie": "ingress_session=" + await self.app.ingress(d["s"], fresh)},
                                            timeout=aiohttp.ClientTimeout(total=300, connect=10))
            if r.status == 401 and not fresh:
                r.release()
                continue
            return r

    async def info(self, d):
        async with await self.rp(d, "fm/info", root=d["root"], path=d["path"]) as r:
            j = await r.json(content_type=None)
        if r.status != 200 or j.get("dir"):
            raise ValueError(j.get("error") or "Die Datei gibt es nicht mehr")
        return j

    async def read(self, d):
        async with await self.rp(d, "fm/raw", root=d["root"], path=d["path"], dl=1) as r:
            if r.status != 200:
                raise ValueError("Die Datei lässt sich nicht lesen")
            return await r.read()

    async def write(self, d, raw):
        up, _, name = d["path"].rpartition("/")
        async with await self.rp(d, "fm/upload", method="PUT", data=raw, root=d["root"], path=up, name=name, offset=0, total=len(raw), conflict="overwrite", fresh=1) as r:
            j = await r.json(content_type=None)
        if r.status != 200 or not j.get("done"):
            raise ValueError(j.get("error") or "Speichern hat nicht geklappt")

    # ------------------------------------------------------------ Öffnen
    async def start(self, request):
        s, d = self.app.session(request), await request.json()
        slug, base = str(d.get("app", "")), str(d.get("base", ""))
        root, path = str(d.get("root", "")), str(d.get("path", "")).strip("/")
        if not SLUG.fullmatch(slug) or not OWN.fullmatch(base) or not root or not path or ".." in path.split("/"):
            raise ValueError("Ungültige Anfrage")
        ext = path.rsplit(".", 1)[-1].lower()
        if ext not in EXT:
            raise ValueError("Dieses Format lässt sich hier nicht bearbeiten")
        host = f"http://{slug.replace('_', '-')}:9980"
        page = await self.page(host, ext)
        now = time.time()
        for k in [k for k, x in self.docs.items() if x["until"] < now]:
            del self.docs[k]
        me = await self.app.ask(s, {"type": "auth/current_user"})
        doc = {"s": s, "base": base, "root": root, "path": path, "until": now + LIFE, "user": me["id"], "name": me.get("name") or "Benutzer", "old": None}
        if d.get("new"):   # leeres Dokument anlegen, ohne etwas zu überschreiben
            if ext not in NEW:
                raise ValueError("Ungültige Anfrage")
            up, _, name = path.rpartition("/")
            raw = (Path(__file__).parent / "leer" / ("leer." + ext)).read_bytes()
            async with await self.rp(doc, "fm/upload", method="PUT", data=raw, root=root, path=up, name=name, offset=0, total=len(raw), conflict="rename", fresh=1) as r:
                j = await r.json(content_type=None)
            if r.status != 200 or not j.get("done"):
                raise ValueError(j.get("error") or "Das Dokument lässt sich hier nicht anlegen")
            doc["path"] = (up + "/" if up else "") + j["name"]
        i = await self.info(doc)
        if (i.get("size") or 0) > MOST:
            raise ValueError("Das Dokument ist dafür zu groß")
        doc["write"] = i.get("writable") is not False and ext != "ppsx"
        # Dieselbe Datei bekommt dieselbe Nummer, damit mehrere Leute gemeinsam darin arbeiten
        fid, token = hashlib.sha256(f"{root}/{doc['path']}".encode()).hexdigest()[:32], secrets.token_urlsafe(32)
        doc["fid"] = fid
        self.docs[token], self.host = doc, host
        src = f"{self.inner()}/x/wopi/files/{fid}"
        return web.json_response({"url": f"{page}{urlencode({'WOPISrc': src, 'lang': 'de', 'closebutton': '0', 'revisionhistory': '0'})}", "token": token, "ttl": int((now + LIFE) * 1000),
                                  "write": doc["write"], "path": doc["path"]})

    @staticmethod
    def inner():
        """So erreicht Collabora die Startseite im internen Netz von Home Assistant."""
        return os.environ.get("RPS_SELF") or f"http://{socket.gethostname()}:{os.environ.get('RPS_PORT', '8790')}"

    async def about(self, request):
        self.app.session(request)
        return web.json_response({"host": self.inner(), "name": (URL(self.app.o["base"]).host or "") if self.app.o["base"] else ""})

    @staticmethod
    async def body(request):
        """Liest den Inhalt erst nach der Prüfung des Zugangs und nur bis zur Obergrenze."""
        out = bytearray()
        async for part in request.content.iter_chunked(1 << 18):
            out += part
            if len(out) > MOST:
                raise web.HTTPRequestEntityTooLarge(max_size=MOST, actual_size=len(out))
        return bytes(out)

    async def page(self, host, ext):
        """Adresse der Oberfläche. Sie enthält eine Versionsnummer und kommt deshalb von Collabora selbst."""
        hit = self.found.get(host)
        if not hit or hit[0] < time.time() - 600:
            try:
                async with self.app.http.get(host + "/hosting/discovery", timeout=aiohttp.ClientTimeout(total=8)) as r:
                    xml = await r.text()
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
                raise ValueError("Collabora antwortet nicht. Läuft die App?") from None
            hit = self.found[host] = (time.time(), {m[1]: m[2] for m in re.finditer(r'ext="(\w+)"[^>]*?urlsrc="https?://[^/"]+(/browser/[\w.-]+/cool\.html\?)', xml)})
            if not hit[1]:
                hit = self.found[host] = (time.time(), {e: m[1] for e in EXT for m in [re.search(r'urlsrc="https?://[^/"]+(/browser/[\w.-]+/cool\.html\?)', xml)] if m})
        if ext not in hit[1]:
            raise ValueError("Collabora kennt dieses Format nicht")
        return hit[1][ext]

    async def undo(self, request):
        """Stand von vor dem Bearbeiten zurückholen."""
        s, d = self.app.session(request), await request.json()
        doc = self.docs.get(str(d.get("token", "")))
        if not doc or doc["s"]["id"] != s["id"] or doc["old"] is None:
            raise ValueError("Seit dem Öffnen wurde nichts gespeichert")
        await self.write(doc, doc["old"])
        doc["old"] = None
        return web.json_response({"ok": True})

    # ------------------------------------------------------------ Was Collabora hier abholt und ablegt
    def doc(self, request):
        t = request.query.get("access_token", "") or request.headers.get("Authorization", "").removeprefix("Bearer ")
        d = self.docs.get(t)
        if not d or d["until"] < time.time() or d["fid"] != request.match_info["id"] or d["s"]["id"] not in self.app.sessions.all:
            raise web.HTTPUnauthorized()
        return d

    @staticmethod
    def stamp(i):
        return datetime.fromtimestamp(i.get("mtime") or 0, timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")

    async def check(self, request):
        d = self.doc(request)
        i = await self.info(d)
        return web.json_response({"BaseFileName": d["path"].rsplit("/", 1)[-1], "Size": i.get("size") or 0, "OwnerId": "raidpool", "UserId": d["user"], "UserFriendlyName": d["name"],
                                  "UserCanWrite": d["write"], "UserCanNotWriteRelative": True, "SupportsUpdate": True, "SupportsLocks": False, "LastModifiedTime": self.stamp(i),
                                  "PostMessageOrigin": self.app.o["base"], "EnableOwnerTermination": False, "DisableInactiveMessages": True, "HideSaveOption": False})

    async def load(self, request):
        return web.Response(body=await self.read(self.doc(request)), content_type="application/octet-stream")

    async def save(self, request):
        d = self.doc(request)
        if not d["write"]:
            raise web.HTTPForbidden()
        want = request.headers.get("X-COOL-WOPI-Timestamp", "") or request.headers.get("X-LOOL-WOPI-Timestamp", "")
        if want and want[:19] != self.stamp(await self.info(d))[:19]:   # inzwischen woanders geändert: Collabora fragt nach
            return web.json_response({"COOLStatusCode": 1010}, status=409)
        raw = await self.body(request)
        if not raw:
            raise web.HTTPBadRequest()
        if d["old"] is None:
            d["old"] = await self.read(d)
        await self.write(d, raw)
        return web.json_response({"LastModifiedTime": self.stamp(await self.info(d))})

    # ------------------------------------------------------------ Oberfläche von Collabora unter der eigenen Adresse
    async def proxy(self, request):
        s = self.app.session(request)
        if not self.host or re.search(r"(?i)admin", request.path):
            raise web.HTTPNotFound()
        url = URL(self.host + request.raw_path, encoded=True)
        head = {k: v for k, v in request.headers.items() if k.lower() in ("accept", "accept-language", "content-type", "user-agent", "if-none-match", "range", "accept-encoding")}
        head |= {"Host": request.host, "X-Forwarded-Proto": "https" if self.app.secure else "http"}
        if request.headers.get("Upgrade", "").lower() == "websocket":
            head.pop("Accept-Encoding", None)
            up = await self.app.http.ws_connect(url, headers={**head, "Origin": self.app.o["base"]}, max_msg_size=0, heartbeat=None, timeout=aiohttp.ClientWSTimeout(ws_close=5))
            down = web.WebSocketResponse(max_msg_size=0, heartbeat=40)
            await down.prepare(request)
            self.app.sockets.setdefault(s["id"], set()).add(down)
            try:
                await self.app.pump(down, up)
            finally:
                self.app.sockets[s["id"]].discard(down)
            return down
        page = request.path.endswith("/cool.html")
        if page:
            head["Accept-Encoding"] = "identity"
        up = await self.app.raw.request(request.method, url, headers=head, data=await self.body(request) if request.can_read_body else None, allow_redirects=False, timeout=aiohttp.ClientTimeout(total=300, connect=10))
        out = web.StreamResponse(status=up.status)
        for k, v in up.headers.items():
            if k.lower() in ("content-type", "content-encoding", "cache-control", "etag", "last-modified", "content-disposition", "expires", "accept-ranges", "content-range"):
                out.headers[k] = v
        out.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; "
                                                  "media-src 'self' blob:; worker-src 'self' blob:; frame-src 'self' blob:; object-src 'self' blob:; frame-ancestors 'self'")
        try:
            if page and "Content-Encoding" not in up.headers:
                # Die Seite nennt die Adresse für den Austausch. Hinter dem Tunnel muss sie zur Adresse der Startseite passen
                here = URL(self.app.o["base"])
                ws = f"{'wss' if here.scheme == 'https' else 'ws'}://{here.authority}"
                text = re.sub(r"""(data-host\s*=\s*["'])wss?://[^"']*""", lambda m: m[1] + ws, (await up.read()).decode("utf-8", "replace"))
                out.headers.pop("Content-Length", None)
                await out.prepare(request)
                await out.write(text.encode())
                await out.write_eof()
                return out
            await out.prepare(request)
            async for part in up.content.iter_chunked(256 * 1024):
                await out.write(part)
            await out.write_eof()
        finally:
            up.release()
        return out
