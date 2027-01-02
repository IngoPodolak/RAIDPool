"""RAIDPool Start: Startseite für den Browser.

Angemeldet wird über Home Assistant (OAuth2). Danach reicht der Server nur durch, was der angemeldete Benutzer
auch in Home Assistant darf: den WebSocket und die Oberflächen der Apps (Ingress). Eigene Rechte hat er keine.
"""
import asyncio
import base64
import gzip
import hashlib
import html
import ipaddress
import json
import logging
import os
import re
import secrets
import signal
import tempfile
import time
from pathlib import Path
from urllib.parse import urlencode, urljoin, urlsplit

import aiohttp
from aiohttp import WSMsgType, web
from cryptography.fernet import Fernet, InvalidToken

from karte import Karte
from mail import Mail
from office import Office
from past import Past
from sparsam import Sparsam
from tresor import Tresor
from tube import Tube

VERSION = "0.36.8"
HERE = Path(__file__).resolve().parent
WEB = HERE / "web"
DATA = Path(os.environ.get("RPS_DATA", "/data"))
PORT = int(os.environ.get("RPS_PORT", "8790"))
INFO_PORT = int(os.environ.get("RPS_INFO_PORT", "8791"))
GATE = "172.30.32.2"
SUPERVISOR = os.environ.get("RPS_SUPERVISOR", "http://supervisor")
DAYS = 90
COMMONS = os.environ.get("RPS_COMMONS", "https://commons.wikimedia.org/w/api.php")
PHOTO_TOPICS = ("mountain landscape", "sea coast sunset", "forest", "aurora borealis", "milky way night sky", "skyline night", "desert dunes",
                "mountain lake", "winter snow landscape", "autumn landscape", "nebula galaxy", "modern architecture")   # wie TOPICS in settings.js
PHOTO_FORMATS = {"": (1.25, 2.6, 2400), "16:9": (1.45, 2.05, 3000), "21:9": (2.05, 2.8, 3800), "32:9": (2.8, 4.8, 5000), "hoch": (0.4, 0.85, 1400)}   # Breite zu Höhe, Mindestbreite
PHOTO_HOSTS = {"upload.wikimedia.org", "thumb.wikimedia.org", "w.wallhaven.cc", "th.wallhaven.cc"}
WALLHAVEN = os.environ.get("RPS_WALLHAVEN", "https://wallhaven.cc/api/v1/search")
WALL_RATIOS = {"": "16x9,16x10,21x9", "16:9": "16x9,16x10", "21:9": "21x9", "32:9": "32x9,48x9", "hoch": "9x16,10x16,9x18"}
WALL_LEAST = {"": "2560x1440", "16:9": "3840x2160", "21:9": "3440x1440", "32:9": "3840x1080", "hoch": "1080x1920"}
log = logging.getLogger("start")

HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers", "transfer-encoding",
       "upgrade", "host", "content-length"}
# Weitergeleitet-Angaben nie durchreichen: Home Assistant weist sie von unbekannten Absendern ab
DROP = HOP | {"cookie", "authorization", "forwarded", "x-real-ip", "cf-connecting-ip", "cdn-loop", "accept-encoding"}
INGRESS = re.compile(r"/api/hassio_ingress/[A-Za-z0-9_-]{20,}(/.*)?")
# Eigene Pfade. Alles andere gehört Home Assistant und wird für die Seitenleiste durchgereicht
OWN = re.compile(r"/(x|auth)/.*|/service_worker\.js|/sw-[a-z]+\.js")
APP_ICON = re.compile(r"/api/hassio/(addons|apps)/[A-Za-z0-9_-]+/(icon|logo)")


def options():
    try:
        o = json.loads((DATA / "options.json").read_text())
    except (OSError, ValueError):
        o = {}
    origin = lambda v: (lambda u: f"{u.scheme}://{u.netloc}" if u.scheme in ("http", "https") and u.netloc else "")(urlsplit(str(v or "").strip()))  # noqa: E731
    return {"base": origin(o.get("public_url")), "ha": origin(o.get("ha_url")),
            "intern": origin(o.get("ha_internal_url")), "keep": o.get("save_logins", True) is not False}


async def ganz(strom, grenze):
    """Alles lesen, höchstens grenze. Ein einzelnes read(n) gibt nur zurück, was gerade angekommen ist, größere Bilder wären dann abgeschnitten."""
    teile, da = [], 0
    while da < grenze and (t := await strom.read(grenze - da)):
        teile.append(t)
        da += len(t)
    return b"".join(teile)


class Sessions:
    """Anmeldungen. Auf der Platte liegt der Zugang nur verschlüsselt, der Schlüssel steckt allein im Cookie."""

    def __init__(self, path):
        self.path = path
        try:
            self.all = json.loads(path.read_text())
        except (OSError, ValueError):
            self.all = {}
        self.live = {}

    @staticmethod
    def _keys(token):
        h = lambda x: hashlib.sha256(f"{x}:{token}".encode()).digest()  # noqa: E731
        return h("id").hex(), Fernet(base64.urlsafe_b64encode(h("key")))

    def save(self):
        now = time.time()
        self.all = {k: v for k, v in self.all.items() if v["seen"] > now - DAYS * 86400}
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            json.dump(self.all, fh)
        os.replace(tmp, self.path)

    def create(self, refresh):
        token = secrets.token_urlsafe(32)
        sid, box = self._keys(token)
        self.all[sid] = {"r": box.encrypt(refresh.encode()).decode(), "seen": int(time.time())}
        self.save()
        return token

    def get(self, token):
        if not token or len(token) > 100:
            return None
        sid, box = self._keys(token)
        row = self.all.get(sid)
        if not row or row["seen"] < time.time() - DAYS * 86400:
            return None
        s = self.live.get(sid)
        if not s:
            try:
                s = self.live[sid] = {"id": sid, "refresh": box.decrypt(row["r"].encode()).decode(), "lock": asyncio.Lock()}
            except InvalidToken:
                return None
        if time.time() - row["seen"] > 86400:
            row["seen"] = int(time.time())
            self.save()
        return s

    def drop(self, sid):
        self.live.pop(sid, None)
        if self.all.pop(sid, None):
            self.save()


class Gone(Exception):
    """Home Assistant kennt die Anmeldung nicht mehr."""


def suggestions(raw):
    """Antwort der Vorschläge zerlegen: Suchbegriffe und Webseiten. „top“ heißt, Google hält die Seite für wahrscheinlicher als die Suche."""
    try:
        d = json.loads(raw)
        words, names, more = d[1], (d[2] if len(d) > 2 else []), (d[4] if len(d) > 4 else {})
        kind, rel, own = more.get("google:suggesttype", []), more.get("google:suggestrelevance", []), more.get("google:verbatimrelevance", 1300)
    except (ValueError, IndexError, KeyError, TypeError, AttributeError):
        return {"s": [], "n": []}
    out = {"s": [], "n": []}
    for i, w in enumerate(words):
        if not isinstance(w, str):
            continue
        if i < len(kind) and kind[i] == "NAVIGATION":
            u = w if "://" in w else "https://" + w
            if re.fullmatch(r"https?://[\w-]+(\.[\w-]+)+(:\d+)?([/?#].*)?", u):
                out["n"].append({"u": u, "t": names[i] if i < len(names) and isinstance(names[i], str) else "", "top": i < len(rel) and rel[i] > own})
        elif i >= len(kind) or kind[i] == "QUERY":
            out["s"].append(w)
    return {"s": out["s"][:8], "n": out["n"][:2]}


def may_frame(head, me):
    """Liest aus den Kopfzeilen, ob eine Seite auf „me“ eingebettet werden darf."""
    rules = [d.split()[1:] for d in ",".join(head.getall("Content-Security-Policy", [])).replace(",", ";").split(";") if d.split()[:1] == ["frame-ancestors"]]
    if rules:   # gilt vor X-Frame-Options
        def hit(s):
            h = re.sub(r"^[a-z]+://", "", s).split(":")[0].rstrip("/")
            return s in ("*", "https:") or h == me or (h.startswith("*.") and me.endswith(h[1:]))
        return all(any(hit(s) for s in r) for r in rules)
    return "X-Frame-Options" not in head


class Start:
    def __init__(self):
        DATA.mkdir(parents=True, exist_ok=True)
        self.o = options()
        self.sessions = Sessions(DATA / "sessions.json")
        self.secure = self.o["base"].startswith("https://")
        self.cookie = "__Host-rps" if self.secure else "rps"
        self.icons = json.loads(gzip.decompress((HERE / "mdi.json.gz").read_bytes()))
        self.http = self.raw = None
        self.sockets = {}
        self.fails = []
        self.photo_gate = asyncio.Semaphore(3)
        self.photo_locks = {}
        self.packed = {}
        self.trusted = True   # nimmt Home Assistant den weitergereichten Absender an?
        self.sparsam = Sparsam(self, DATA / "karten.json")
        self.tube = Tube(self, DATA / "tube")
        self.karte = Karte(self, DATA / "karte")
        self.mail = Mail(self)
        self.tresor = Tresor(self)
        self.office = Office(self)
        self.past = Past(self, DATA / "past")

    # ---------------------------------------------------------------- Home Assistant
    async def find_ha(self):
        """Interne Adresse beim Supervisor erfragen, denn der Port von Home Assistant ist einstellbar."""
        try:
            async with self.http.get(SUPERVISOR + "/core/info", headers={"Authorization": "Bearer " + os.environ.get("SUPERVISOR_TOKEN", "")}) as r:
                r.raise_for_status()
                d = (await r.json())["data"]
            # Mit eigenem Zertifikat passt nur die Adresse, für die es ausgestellt ist
            return self.o["ha"] if d.get("ssl") and self.o["ha"] else f"http://homeassistant:{int(d['port'])}"
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, KeyError, TypeError) as e:
            log.warning("Port von Home Assistant nicht ermittelt (%s), nehme 8123", str(e) or type(e).__name__)
            return "http://homeassistant:8123"

    async def token(self, s):
        async with s["lock"]:
            if s.get("until", 0) > time.time() + 60:
                return s["access"]
            async with self.http.post(self.o["intern"] + "/auth/token", data={
                    "grant_type": "refresh_token", "refresh_token": s["refresh"], "client_id": self.o["base"] + "/"}) as r:
                if r.status in (400, 401, 403):
                    self.sessions.drop(s["id"])
                    raise Gone
                r.raise_for_status()
                d = await r.json()
            s["access"], s["until"] = d["access_token"], time.time() + d["expires_in"]
            return s["access"]

    async def ws(self, s):
        """Angemeldete Verbindung zu Home Assistant."""
        up = await self.http.ws_connect(self.o["intern"] + "/api/websocket", max_msg_size=0, heartbeat=40)
        try:
            await up.receive_json(timeout=10)
            await up.send_json({"type": "auth", "access_token": await self.token(s)})
            hello = await up.receive_json(timeout=10)
            if hello.get("type") != "auth_ok":
                raise Gone
            up.ha_version = hello.get("ha_version")
        except BaseException:
            await up.close()
            raise
        return up

    async def ask(self, s, command):
        up = await self.ws(s)
        try:
            await up.send_json({"id": 1, **command})
            while True:
                m = await up.receive_json(timeout=20)
                if m.get("id") == 1 and m.get("type") == "result":
                    if not m.get("success"):
                        raise ValueError((m.get("error") or {}).get("message") or "Abgelehnt")
                    return m.get("result")
        finally:
            await up.close()

    async def ingress(self, s, fresh=False):
        """Ingress-Sitzung des Benutzers: damit öffnet Home Assistant genau die Apps, die er auch sonst sieht."""
        async with s.setdefault("ilock", asyncio.Lock()):
            if fresh or s.get("iuntil", 0) < time.time():
                r = await self.ask(s, {"type": "supervisor/api", "endpoint": "/ingress/session", "method": "post"})
                s["ingress"], s["iuntil"] = r["session"], time.time() + 600
            return s["ingress"]

    # ---------------------------------------------------------------- Anfragen
    def session(self, request):
        s = self.sessions.get(request.cookies.get(self.cookie))
        if not s:
            raise web.HTTPUnauthorized(text="Nicht angemeldet")
        return s

    def same(self, request):
        """Ändernde Anfragen und WebSockets nur von der eigenen Seite."""
        o = request.headers.get("Origin")
        return o == self.o["base"] if o else request.headers.get("Sec-Fetch-Site") == "same-origin"

    @web.middleware
    async def guard(self, request, handler):
        try:
            if request.method not in ("GET", "HEAD") or request.headers.get("Upgrade", "").lower() == "websocket":
                if not self.same(request) and not request.path.startswith("/x/wopi/"):   # Collabora weist sich mit dem Schlüssel des Dokuments aus
                    raise web.HTTPForbidden(text="Anfrage von einer fremden Seite abgelehnt")
            r = await handler(request)
            self.tresor.changed(request)
        except Gone:
            r = web.Response(status=401, text="Anmeldung abgelaufen")
            r.del_cookie(self.cookie, path="/", secure=self.secure)
            return r
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
            log.warning("%s: %s", request.path.split("/")[1], str(e) or type(e).__name__)
            return web.json_response({"error": "Home Assistant ist nicht erreichbar"}, status=502)
        except ValueError as e:
            return web.json_response({"error": str(e)}, status=400)
        if not r.prepared:
            r.headers.setdefault("X-Content-Type-Options", "nosniff")
            r.headers.setdefault("Referrer-Policy", "same-origin")
            r.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
            if request.cookies.get("rps_profil"):   # Fehlersuche: erlaubt dem Browser, die eigene Rechenzeit zu messen
                r.headers["Document-Policy"] = "js-profiling"
        return r

    async def login(self, request):
        if not self.o["base"] or not self.o["ha"]:
            return web.Response(text="Bitte zuerst in der Konfiguration der App public_url und ha_url eintragen.", status=503)
        if request.url.host != urlsplit(self.o["base"]).hostname:
            raise web.HTTPFound(self.o["base"] + "/auth/login")
        state = secrets.token_urlsafe(24)
        r = web.HTTPFound(self.o["ha"] + "/auth/authorize?" + urlencode({
            "response_type": "code", "client_id": self.o["base"] + "/", "redirect_uri": self.o["base"] + "/auth/callback", "state": state}))
        r.set_cookie("rps_state", state, max_age=600, httponly=True, secure=self.secure, samesite="Lax", path="/auth")
        raise r

    async def callback(self, request):
        state, want = request.query.get("state", ""), request.cookies.get("rps_state", "")
        if not want or not secrets.compare_digest(state.encode(), want.encode()):
            raise web.HTTPFound("/#anmeldung-abgelaufen")
        async with self.http.post(self.o["intern"] + "/auth/token", data={
                "grant_type": "authorization_code", "code": request.query.get("code", ""), "client_id": self.o["base"] + "/"}) as r:
            if r.status != 200:
                raise web.HTTPFound("/#anmeldung-abgelehnt")
            d = await r.json()
        r = web.HTTPFound("/")
        self.remember(r, d)
        r.del_cookie("rps_state", path="/auth")
        raise r

    @staticmethod
    def outside(request):
        """Absender, wenn die Anfrage über Cloudflare von unterwegs kommt, sonst leer."""
        ip = request.headers.get("CF-Connecting-IP", "")
        try:
            return str(ipaddress.ip_address(ip)) if ip else ""
        except ValueError:
            return "?"

    def origin(self, ip):
        """Nennt Home Assistant den echten Absender, damit eine Sperre ihn trifft und nicht die Startseite."""
        return {"X-Forwarded-For": ip} if ip and ip != "?" and self.trusted else {}

    async def password(self, request):
        """Eigener Anmeldebildschirm. Benutzername und Passwort gehen nur an Home Assistant und werden nie gespeichert."""
        now, ip = time.time(), self.outside(request)
        self.fails = [x for x in self.fails if x[0] > now - 3600]
        near = [x for x in self.fails if bool(x[1]) == bool(ip) and x[0] > now - 300]
        # Unterwegs zählt jede Adresse für sich, dazu alle zusammen. Wer von außen rät, sperrt niemanden zu Hause aus
        if len(near) >= (12 if ip and self.trusted else 4) or (ip and sum(x[1] == ip for x in self.fails) >= 5):
            return web.json_response({"error": "Zu viele Versuche. Bitte warte ein paar Minuten."}, status=429)
        d = await request.json()
        me, url = self.o["base"] + "/", self.o["intern"] + "/auth/login_flow"
        if flow := d.get("flow"):
            if not re.fullmatch(r"[0-9a-f]{32}", str(flow)):
                raise ValueError("Ungültige Anfrage")
            send = {"code": str(d.get("code", ""))[:20]}
        else:
            ask = {"client_id": me, "handler": ["homeassistant", None], "redirect_uri": me + "auth/callback"}
            for _ in range(2):
                async with self.http.post(url, json=ask, headers=self.origin(ip)) as r:
                    if r.status == 400 and ip and self.trusted:   # Home Assistant kennt die Startseite nicht als Vermittler
                        self.trusted = False
                        continue
                    if r.status != 200:
                        return web.json_response({"error": "Home Assistant nimmt hier keine Anmeldung an"}, status=502)
                    flow = (await r.json())["flow_id"]
                    break
            send = {"username": str(d.get("user", ""))[:200], "password": str(d.get("password", ""))[:1000]}
        async with self.http.post(f"{url}/{flow}", json={"client_id": me, **send}, headers=self.origin(ip)) as r:
            if r.status != 200:
                return web.json_response({"error": "Bitte noch einmal von vorn", "again": True}, status=400)
            j = await r.json()
        if j.get("type") == "form" and j.get("step_id") == "mfa" and not j.get("errors"):
            return web.json_response({"flow": j["flow_id"]})
        if j.get("type") != "create_entry":
            self.fails.append((now, ip))
            return web.json_response({"error": "Der Code stimmt nicht" if "code" in send else "Benutzername oder Passwort stimmt nicht", "again": j.get("type") == "abort"}, status=400)
        async with self.http.post(self.o["intern"] + "/auth/token", data={"grant_type": "authorization_code", "code": j["result"], "client_id": me}) as r:
            r.raise_for_status()
            t = await r.json()
        self.fails = [x for x in self.fails if x[1] != ip]
        r = web.json_response({"ok": True})
        self.remember(r, t)
        return r

    def remember(self, r, d):
        r.set_cookie(self.cookie, self.sessions.create(d["refresh_token"]), max_age=DAYS * 86400, httponly=True,
                     secure=self.secure, samesite="Lax", path="/")

    async def logout(self, request):
        s = self.session(request)
        for up in list(self.sockets.get(s["id"], ())):
            await up.close()
        self.sessions.drop(s["id"])
        try:
            async with self.http.post(self.o["intern"] + "/auth/revoke", data={"token": s["refresh"]}):
                pass
        except aiohttp.ClientError:
            pass
        r = web.json_response({"ok": True})
        r.del_cookie(self.cookie, path="/", secure=self.secure)
        return r

    async def me(self, request):
        s = self.sessions.get(request.cookies.get(self.cookie))
        if s:
            await self.tresor.meet(s)
        return web.json_response({"in": bool(s), "ha": self.o["ha"], "version": VERSION, "ready": bool(self.o["base"] and self.o["ha"])},
                                 headers={"Cache-Control": "no-store"})

    async def socket(self, request):
        s = self.session(request)
        up = await self.ws(s)
        down = web.WebSocketResponse(max_msg_size=8 * 1024 * 1024, heartbeat=40)
        await down.prepare(request)
        self.sockets.setdefault(s["id"], set()).add(down)
        try:
            await down.send_json({"type": "ready"})
            await self.pump(down, up)
        finally:
            self.sockets[s["id"]].discard(down)
        return down

    @staticmethod
    async def pump(a, b):
        async def one(src, dst):
            async for m in src:
                if m.type == WSMsgType.TEXT:
                    await dst.send_str(m.data)
                elif m.type == WSMsgType.BINARY:
                    await dst.send_bytes(m.data)
        jobs = [asyncio.ensure_future(one(a, b)), asyncio.ensure_future(one(b, a))]
        try:
            await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for j in jobs:
                j.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
            await b.close()
            await a.close()

    async def proxy(self, request):
        """Oberflächen der Apps, unter derselben Adresse wie in Home Assistant."""
        if not INGRESS.fullmatch(request.path):
            raise web.HTTPNotFound()
        s = self.session(request)
        head = {k: v for k, v in request.headers.items()
                if k.lower() not in DROP and not k.lower().startswith(("x-forwarded", "x-remote-user", "x-hass", "x-ingress", "cf-"))}
        head["Host"] = request.host
        own = {k: v for k, v in request.cookies.items() if k not in (self.cookie, "rps_state", "ingress_session")}
        url = self.o["intern"] + request.raw_path

        def cookies(session):
            return "; ".join(f"{k}={v}" for k, v in {**own, "ingress_session": session}.items())

        if request.headers.get("Upgrade", "").lower() == "websocket":
            head = {k: v for k, v in head.items() if not k.lower().startswith("sec-websocket")}
            head["Cookie"] = cookies(await self.ingress(s))
            protos = [p.strip() for p in request.headers.get("Sec-WebSocket-Protocol", "").split(",") if p.strip()]
            up = await self.http.ws_connect(url, headers=head, protocols=protos, max_msg_size=0, autoping=True)
            down = web.WebSocketResponse(protocols=[up.protocol] if up.protocol else (), max_msg_size=0, heartbeat=40)
            await down.prepare(request)
            self.sockets.setdefault(s["id"], set()).add(down)
            try:
                await self.pump(down, up)
            finally:
                self.sockets[s["id"]].discard(down)
            return down

        body = request.content if request.can_read_body else None
        if body is not None and request.content_length is not None:
            head["Content-Length"] = str(request.content_length)
        for fresh in (False, True):
            head["Cookie"] = cookies(await self.ingress(s, fresh))
            up = await self.raw.request(request.method, url, headers=head, data=body, allow_redirects=False,
                                         timeout=aiohttp.ClientTimeout(total=None, connect=10, sock_read=600))
            if up.status == 401 and not fresh and body is None:   # Ingress-Sitzung abgelaufen: einmal erneuern
                up.release()
                continue
            break
        return await self.relay(request, up)

    @staticmethod
    async def relay(request, up):
        try:
            out = web.StreamResponse(status=up.status, reason=up.reason)
            for k, v in up.headers.items():
                if k.lower() not in HOP:
                    out.headers.add(k, v)
            if request.cookies.get("rps_profil"):
                out.headers["Document-Policy"] = "js-profiling"
            if up.content_length is not None and "Content-Encoding" not in up.headers:
                out.content_length = up.content_length
            await out.prepare(request)
            if request.method != "HEAD":
                async for part in up.content.iter_chunked(256 * 1024):
                    await out.write(part)
            await out.write_eof()
            return out
        finally:
            up.release()

    async def frontend(self, request):
        """Oberfläche von Home Assistant für die Seitenleiste.

        Der Browser bekommt nie einen Zugang zu sehen: Die Seite meldet sich mit einem Platzhalter an,
        der Server setzt hier den echten Zugang der Sitzung ein.
        """
        s = self.sessions.get(request.cookies.get(self.cookie))
        if not s or OWN.fullmatch(request.path) or request.path.startswith("/api/hassio"):
            raise web.HTTPNotFound()
        head = {k: v for k, v in request.headers.items()
                if k.lower() not in DROP and not k.lower().startswith(("x-forwarded", "x-remote-user", "x-hass", "x-ingress", "cf-"))}
        head["Host"] = request.host
        url = self.o["intern"] + request.raw_path
        if request.path == "/api/websocket":
            down = web.WebSocketResponse(max_msg_size=0, heartbeat=40)
            up = await self.ws(s)
            await down.prepare(request)
            self.sockets.setdefault(s["id"], set()).add(down)
            try:
                await down.send_json({"type": "auth_required", "ha_version": up.ha_version})
                await down.receive_json(timeout=15)
                await down.send_json({"type": "auth_ok", "ha_version": up.ha_version})
                need = s.pop("karten", None)   # nur für die eben eingebettete Seite
                await (self.sparsam.pump(down, up, need, s) if need else self.pump(down, up))
            except TypeError:   # Seite wurde vor der Anmeldung geschlossen
                await up.close()
            finally:
                self.sockets[s["id"]].discard(down)
            return down
        if request.path.startswith("/api/"):
            head["Authorization"] = "Bearer " + await self.token(s)
        elif request.method not in ("GET", "HEAD"):
            raise web.HTTPNotFound()
        elif request.headers.get("Sec-Fetch-Dest") == "iframe":
            self.sparsam.want(s, request.path)
        body = request.content if request.can_read_body else None
        if body is not None and request.content_length is not None:
            head["Content-Length"] = str(request.content_length)
        return await self.relay(request, await self.raw.request(
            request.method, url, headers=head, data=body, allow_redirects=False,
            timeout=aiohttp.ClientTimeout(total=None, connect=10, sock_read=600)))

    async def app_icon(self, request):
        if not APP_ICON.fullmatch(request.path):
            raise web.HTTPNotFound()
        self.session(request)
        async with self.http.get(self.o["intern"] + request.path) as r:
            if r.status != 200 or not r.content_type.startswith("image/"):
                raise web.HTTPNotFound()
            return web.Response(body=await ganz(r.content, 2_000_000), content_type=r.content_type,
                                headers={"Cache-Control": "private, max-age=86400"})

    async def framable(self, request):
        """Antwortet eine Seite, und darf sie in einem Fenster der Startseite erscheinen? Gibt nur diese zwei Antworten zurück."""
        self.session(request)
        u = request.query.get("u", "")[:500]
        p = urlsplit(u)
        if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
            raise ValueError("Keine gültige Adresse")
        me = urlsplit(self.o["base"]).hostname or ""
        try:
            for _ in range(5):
                async with self.http.get(u, timeout=aiohttp.ClientTimeout(total=6), headers={"Accept": "text/html", "Sec-Fetch-Dest": "iframe"}, allow_redirects=False) as r:
                    head, code, to = r.headers, r.status, r.headers.get("Location", "")
                if not 300 <= code < 400 or not to:
                    break
                n = urljoin(u, to)
                if urlsplit(n).hostname != p.hostname:   # Anmeldung bei jemand anderem: sagt nichts über diese Seite
                    break
                u = n
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, OSError):
            return web.json_response({"ok": False})
        return web.json_response({"ok": code < 500 and code != 404, "frame": may_frame(head, me)})

    async def card(self, request):
        """Meldet den Benutzer bei der JDownloader-App an: von App zu App mit seinem Zugang, der Browser bekommt nur eine Einmal-Karte."""
        s = self.session(request)
        slug = str((await request.json()).get("slug") or "")
        if not re.fullmatch(r"(?:[0-9a-f]{8}|local)_jdownloader2_webui", slug):
            raise ValueError("Unbekannte App")
        try:
            async with self.http.post(f"http://{os.environ.get('RPS_JD') or slug.replace('_', '-') + ':9667'}/api/startkarte", headers={"Authorization": "Bearer " + await self.token(s)},
                                      timeout=aiohttp.ClientTimeout(total=8), allow_redirects=False) as r:
                j = await r.json() if r.status == 200 else {}
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, OSError):
            j = {}
        return web.json_response({"karte": str(j.get("karte") or "")})

    async def suggest(self, request):
        """Suchvorschläge von Google, dazu passende Webseiten. Der Server fragt, so sieht Google weder Cookies noch die Adresse des Geräts."""
        self.session(request)
        q = request.query.get("q", "").strip()[:200]
        if not q:
            return web.json_response({"s": [], "n": []})
        async with self.http.get("https://suggestqueries.google.com/complete/search",
                                 params={"client": "chrome", "hl": "de", "gl": "de", "q": q}, timeout=aiohttp.ClientTimeout(total=4)) as r:
            raw = await ganz(r.content, 200_000)
            return web.json_response(suggestions(raw.decode(r.charset or "utf-8", "replace")), headers={"Cache-Control": "private, max-age=300"})

    async def icon(self, request):
        names = request.query.get("n", "").split(",")[:200]
        return web.json_response({n: self.icons.get(n, "") for n in names}, headers={"Cache-Control": "public, max-age=604800"})

    async def photos(self, request):
        """Fotos für den Hintergrund aus Wikimedia Commons: frei nutzbar, von der Gemeinschaft ausgezeichnet, ohne Konto."""
        self.session(request)
        g = request.query
        q, fmt, page = re.sub(r'[":|~*]', " ", g.get("q", "")).strip()[:80], g.get("f", ""), g.get("p", "0")
        fmt, page = fmt if fmt in PHOTO_FORMATS else "", min(int(page), 40) if page.isdigit() else 0
        if g.get("s") == "wallhaven":
            return web.json_response(await self.wallhaven(q, fmt, page))
        return web.json_response(await self.photo_list(q or "landscape", fmt=fmt, page=page))

    async def wallhaven(self, q, fmt, page):
        """Hintergründe von wallhaven.cc, nur jugendfreie Motive ohne Personen und Zeichentrick. Ohne Suchwort die beliebtesten des Jahres."""
        key = f"wall|{q.lower()}|{fmt}|{page}"
        f = DATA / "photolists" / (hashlib.sha256(key.encode()).hexdigest()[:32] + ".json")
        if f.is_file() and time.time() - f.stat().st_mtime < 7 * 86400:
            return json.loads(f.read_text())
        p = {"categories": "100", "purity": "100", "ratios": WALL_RATIOS[fmt], "atleast": WALL_LEAST[fmt], "page": str(page + 1)}
        out = []
        for words in ([q] if page or " " not in q else [q, q.split()[0]]):
            more = {"q": words, "sorting": "favorites"} if words else {"sorting": "toplist", "topRange": "1y"}
            try:
                async with self.http.get(WALLHAVEN, params=p | more, timeout=aiohttp.ClientTimeout(total=15)) as r:
                    if r.status == 429:
                        raise ValueError("Wallhaven bremst gerade. Bitte in einer Minute noch einmal versuchen.")
                    d = await r.json() if r.status == 200 else {}
            except (aiohttp.ClientError, asyncio.TimeoutError):
                raise ValueError("Wallhaven antwortet gerade nicht")
            have = {x["page"] for x in out}
            for x in d.get("data") or []:
                if x.get("purity") == "sfw" and x.get("url") not in have and x.get("file_size", 0) <= 45 << 20:
                    out.append({"t": f"Wallhaven {x['id']}", "by": "Wallhaven", "lic": x.get("resolution", ""), "page": x["url"], "thumb": x["thumbs"]["original"],
                                "full": x["path"], "orig": x["path"], "w": x["dimension_x"], "h": x["dimension_y"], "raw": 1})
            if len(out) >= 12:
                break
        f.parent.mkdir(exist_ok=True)
        f.write_text(json.dumps(out))
        return out

    async def photo_list(self, q, patient=False, fmt="", page=0):
        """Treffer bleiben gespeichert. Ist die Suche dort überlastet, zeigt die Seite die letzten Treffer."""
        f = DATA / "photolists" / (hashlib.sha256((q.lower() + "|2|" + fmt + (f"|{page}" if page else "")).encode()).hexdigest()[:32] + ".json")
        try:
            old = json.loads(f.read_text())
            if time.time() - f.stat().st_mtime < 30 * 86400:
                return old
        except (OSError, ValueError):
            old = None
        lock = self.photo_locks.setdefault(q.lower() + fmt + str(page), asyncio.Lock())
        async with lock:
            if f.is_file() and time.time() - f.stat().st_mtime < 30 * 86400:   # inzwischen von einer anderen Anfrage geholt
                return json.loads(f.read_text())
            found, full = {}, True
            best, good = "Featured pictures on Wikimedia Commons", "Quality images"
            if fmt in ("21:9", "32:9"):   # sehr breite Bilder heißen dort fast immer Panorama
                tries = [(q + " panorama", best), (q + " panorama", good), (q.split()[0] + " panorama filewidth:>7000", good)]
            elif fmt == "hoch":
                tries = [(q + " fileheight:>3000", best), (q + " fileheight:>3000", good), (q.split()[0] + " vertical fileheight:>3000", good)]
            else:
                tries = [(q, best), (q, good)]
            for words, group in tries:
                d = await self.commons(words, group, (2, 5, 10, 20) if patient else (1, 2, 4), page * 50)
                if d is None:
                    full = False
                    continue
                self.pick_photos(d, found, fmt)
                if len(found) >= 24:
                    break
            got = list(found.values())[:36]
            if not got and not full:
                if old:
                    return old
                raise ValueError("Die Bildersuche ist gerade überlastet. Bitte gleich noch einmal versuchen.")
            if full:   # halbe Ergebnisse nicht für Wochen festhalten
                f.parent.mkdir(exist_ok=True)
                f.with_suffix(".tmp").write_text(json.dumps(got))
                f.with_suffix(".tmp").replace(f)
                for x in sorted(f.parent.glob("*.json"), key=lambda p: p.stat().st_mtime)[:-300]:
                    x.unlink(missing_ok=True)
            return got

    async def commons(self, q, group, waits, skip=0):
        """Eine Suche bei Wikimedia Commons, mit Geduld: None heißt, auch nach mehreren Versuchen keine Antwort."""
        p = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": "6", "gsrlimit": "50",
             "gsrsearch": f'{q} incategory:"{group}"', "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": "500",
             "iiextmetadatafilter": "Artist|LicenseShortName", **({"gsroffset": str(skip)} if skip else {})}
        why = ""
        for wait in (*waits, 0):
            try:
                async with self.http.get(COMMONS, params=p, timeout=aiohttp.ClientTimeout(total=20)) as r:
                    if r.status == 200:
                        d = await r.json()
                        if "error" not in d:
                            return d
                        why = (d["error"] or {}).get("code") or "Fehler"
                    else:
                        why = f"Antwort {r.status}"
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as e:
                why = str(e) or type(e).__name__
            await asyncio.sleep(wait)
        log.warning("Bildersuche: %s", why)
        return None

    @staticmethod
    def pick_photos(d, found, fmt=""):
        lo, hi, least = PHOTO_FORMATS[fmt]
        for x in sorted((d.get("query") or {}).get("pages", {}).values(), key=lambda y: y.get("index", 0)):
            i = (x.get("imageinfo") or [{}])[0]
            w, h = i.get("width", 0), i.get("height", 1)
            if i.get("mime") == "image/jpeg" and w >= least and lo <= w / h <= hi and i.get("thumburl") and x["pageid"] not in found:
                m = i.get("extmetadata") or {}
                text = lambda k: html.unescape(re.sub(r"<[^>]+>", " ", str((m.get(k) or {}).get("value", "")))).split()  # noqa: E731, B023
                found[x["pageid"]] = {"t": x["title"].removeprefix("File:").rsplit(".", 1)[0], "by": " ".join(text("Artist"))[:80],
                                      "lic": " ".join(text("LicenseShortName"))[:40], "page": i.get("descriptionurl", ""),
                                      "thumb": i["thumburl"], "full": i["thumburl"].replace("/500px-", "/3840px-") if w > 3840 else i["url"],
                                      "w": w, "h": h, **({"orig": i["url"]} if w > 3840 and i.get("size", 0) <= 45 << 20 else {})}

    async def warm_photos(self):
        """Die Themen aus den Einstellungen in Ruhe vorab holen, damit sie sofort da sind."""
        left = list(PHOTO_TOPICS)
        for pause in (0, 300, 1800, 7200, 21600):
            await asyncio.sleep(pause)
            for q in left[:]:
                try:
                    await self.photo_list(q, True)
                    left.remove(q)
                except Exception:  # noqa: BLE001 – läuft nebenbei, der nächste Durchgang versucht es wieder
                    pass
                await asyncio.sleep(3)
            if not left:
                log.info("Bildersuche: alle %d Themen gespeichert", len(PHOTO_TOPICS))
                return

    async def fetch_photo(self, url, limit):
        u = urlsplit(url)
        if u.scheme != "https" or u.hostname not in PHOTO_HOSTS or u.port or u.username:
            raise ValueError("Diese Bildquelle ist nicht erlaubt")
        raw = bytearray()
        async with self.photo_gate:   # Wikimedia bremst viele gleichzeitige Abrufe
            for wait in (1, 2, 4, 0):
                async with self.http.get(url, allow_redirects=False, timeout=aiohttp.ClientTimeout(total=60)) as r:
                    if r.status == 429 and wait:
                        pass
                    elif r.status == 429:
                        raise ValueError("Die Bildquelle bremst gerade. Bitte in einer Minute noch einmal versuchen.")
                    else:
                        r.raise_for_status()
                        async for part in r.content.iter_chunked(65536):
                            raw += part
                            if len(raw) > limit:
                                raise ValueError("Das Bild ist zu groß")
                        break
                await asyncio.sleep(wait)
        if raw[:3] != b"\xff\xd8\xff" and raw[:8] != b"\x89PNG\r\n\x1a\n":
            raise ValueError("Das ist kein Foto")
        return bytes(raw)

    async def photo(self, request):
        """Vorschau. Der Server holt sie, die Bildquelle sieht das Gerät nicht."""
        self.session(request)
        url = request.query.get("u", "")
        d = DATA / "photos"
        f = d / (hashlib.sha256(url.encode()).hexdigest()[:32] + ".jpg")
        if f.is_file():
            raw = f.read_bytes()
        else:
            raw = await self.fetch_photo(url, 2 << 20)
            d.mkdir(exist_ok=True)
            for old in sorted(d.glob("*.jpg"), key=lambda p: p.stat().st_mtime)[:-400]:
                old.unlink(missing_ok=True)
            f.write_bytes(raw)
        return web.Response(body=raw, content_type="image/jpeg",
                            headers={"Cache-Control": "private, max-age=604800"})

    async def photo_use(self, request):
        s = self.session(request)
        d = await request.json()
        url = str(d.get("url", ""))
        big = Path(tempfile.gettempdir()) / "rps-gross" / hashlib.sha256(url.encode()).hexdigest()[:32]   # die Diashow holt Bilder mehrmals
        if big.is_file():
            raw = await asyncio.to_thread(big.read_bytes)
        else:
            raw = await self.fetch_photo(url, 46 << 20)
            big.parent.mkdir(exist_ok=True)
            for old in sorted(big.parent.iterdir(), key=lambda p: p.stat().st_mtime)[:-29]:
                old.unlink(missing_ok=True)
            await asyncio.to_thread(big.write_bytes, raw)
        if d.get("raw"):   # sehr breites Original: Der Browser verkleinert es auf den Bildschirm und legt es dann ab
            return web.Response(body=raw, content_type="image/png" if raw[:1] == b"\x89" else "image/jpeg", headers={"Cache-Control": "no-store"})
        return web.json_response({"id": await self.paper_save(s, raw, request.headers.get("X-Keep", ""))})

    async def paper_get(self, request):
        self.session(request)
        f = DATA / "bg" / request.match_info["id"]
        if not re.fullmatch(r"[0-9a-f]{32}\.jpg", request.match_info["id"]) or not f.is_file():
            raise web.HTTPNotFound()
        return web.FileResponse(f, headers={"Cache-Control": "private, max-age=31536000, immutable"})

    async def paper_put(self, request):
        """Eigenes Hintergrundbild. Der Browser hat es schon verkleinert."""
        s = self.session(request)
        raw = await request.read()
        if raw[:3] != b"\xff\xd8\xff":
            raise ValueError("Bitte ein Foto wählen")
        return web.json_response({"id": await self.paper_save(s, raw, request.headers.get("X-Keep", ""))})

    async def paper_save(self, s, raw, keep=""):
        uid = (await self.ask(s, {"type": "auth/current_user"}))["id"]
        tag = hashlib.sha256(uid.encode()).hexdigest()[:12]
        d = DATA / "bg"
        d.mkdir(exist_ok=True)
        name = tag + hashlib.sha256(raw).hexdigest()[:20] + ".jpg"
        hold = set(keep.split(",")[:200])   # Bilder der Diashow und feste Hintergründe
        mine = sorted(d.glob(tag + "*.jpg"), key=lambda p: p.stat().st_mtime)
        for old in [x for x in mine if x.name not in hold][:-19] + mine[:-249]:   # dazu je Benutzer die letzten zwanzig
            old.unlink(missing_ok=True)
        (d / name).write_bytes(raw)
        return name

    async def static(self, request):
        name = request.match_info.get("name") or "index.html"
        f = (WEB / name).resolve()
        if not f.is_relative_to(WEB) or not f.is_file():
            return await self.frontend(request)
        head = {"Cache-Control": "no-cache"}
        if name == "index.html":
            head["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data: blob: https://i.ytimg.com https://yt3.ggpht.com https://yt3.googleusercontent.com; style-src 'self' 'unsafe-inline'; "
                                               "media-src 'self' blob:; frame-src 'self' https:; object-src 'none'; base-uri 'none'; "
                                               "form-action 'self'; frame-ancestors 'self'")
        kind = {".js": "text/javascript", ".css": "text/css", ".html": "text/html", ".svg": "image/svg+xml", ".webmanifest": "application/manifest+json"}.get(f.suffix)
        if not kind:
            return web.FileResponse(f, headers=head)
        # Texte einmal komprimiert im Speicher halten: Die Seite wird damit etwa ein Drittel so groß
        at = f.stat().st_mtime_ns
        if self.packed.get(name, (0,))[0] != at:
            raw = f.read_bytes()
            self.packed[name] = (at, raw, await asyncio.to_thread(gzip.compress, raw, 9), '"' + hashlib.sha256(raw).hexdigest()[:20] + '"')
        _, raw, small, tag = self.packed[name]
        head |= {"ETag": tag, "Vary": "Accept-Encoding"}
        if tag in request.headers.get("If-None-Match", ""):
            return web.Response(status=304, headers=head)
        if "gzip" in request.headers.get("Accept-Encoding", ""):
            head["Content-Encoding"] = "gzip"
            raw = small
        return web.Response(body=raw, content_type=kind, charset="utf-8", headers=head)

    async def privacy(self, request):
        """Google verlangt für die Anmeldung einen Link zu dieser Seite. Sie steht jedem offen und nennt keine Personen."""
        text = """<h1>Datenschutz</h1><p>RAIDPool Start ist eine private Startseite auf einem eigenen Server. Es gibt keine Werbung, keine Auswertung und keinen Dienst des Herstellers, der Daten erhält.</p>
<h2>Google-Konto</h2><p>Wer sich mit Google anmeldet, erlaubt dieser Seite den Zugriff auf sein YouTube-Konto. Sie liest Abos, Playlists und Videos, die man mag, und legt auf ausdrücklichen Wunsch Playlists an oder Videos hinein. Wer zusätzlich Gmail verbindet, kann seine Mails hier lesen, ordnen und schreiben. Die Mails bleiben bei Google und werden auf dem Server nicht gespeichert. Auf einem Laptop mit RAIDPool OS behält das Programm Mail eine Kopie der gelesenen Mails, damit sie auch ohne Verbindung da sind. Andere Daten aus dem Google-Konto fragt sie nicht ab.</p>
<p>Gespeichert werden auf diesem Server: der Zugang zu Google, der Name des YouTube-Kanals, der eigene Verlauf und die Liste „Später ansehen“ dieser Seite. Der Zugang zu Google und der Name liegen zusätzlich im eigenen Konto von Home Assistant, damit sie nach einer Neuinstallation erhalten bleiben. Nichts davon wird an Dritte weitergegeben.</p>
<h2>Löschen</h2><p>Einstellungen → Google → Abmelden widerruft den Zugriff und löscht den Zugang vom Server. Der Verlauf lässt sich in YouTube unter „Verlauf“ löschen. Der Zugriff lässt sich auch jederzeit in den Sicherheitseinstellungen des Google-Kontos entziehen.</p>
<h2>Fragen</h2><p>Ansprechpartner ist, wer diesen Server betreibt. Die Kontaktadresse steht im Anmeldefenster von Google.</p>"""
        return web.Response(content_type="text/html", headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"}, text=f"""<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Datenschutz</title>
<style>body{{margin:0 auto;max-width:42rem;padding:8vh 22px;background:#0b0f18;color:#e8ecf4;font:17px/1.6 Roboto,system-ui,sans-serif}}h1{{font-size:34px}}h2{{font-size:20px;margin-top:1.8em}}</style>{text}</html>""")

    # ---------------------------------------------------------------- Betrieb
    async def run(self):
        def client(**k):
            return aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar(), headers={"User-Agent": "RAIDPool-Start/" + VERSION + " (+https://github.com/IngoPodolak/RAIDPool)"},
                                         connector=aiohttp.TCPConnector(limit=0), timeout=aiohttp.ClientTimeout(total=30, connect=10), **k)
        self.http, self.raw = client(), client(auto_decompress=False)   # raw reicht Komprimiertes unverändert weiter
        self.o["intern"] = self.o["intern"] or await self.find_ha()
        app = web.Application(middlewares=[self.guard], client_max_size=12 * 1024 * 1024)
        r = app.router
        r.add_get("/auth/login", self.login)
        r.add_get("/auth/callback", self.callback)
        r.add_post("/auth/logout", self.logout)
        r.add_post("/auth/password", self.password)
        r.add_get("/x/me", self.me)
        r.add_get("/datenschutz", self.privacy)
        r.add_get("/x/ws", self.socket)
        r.add_get("/x/suggest", self.suggest)
        r.add_get("/x/frame", self.framable)
        r.add_post("/x/karte-fuer", self.card)
        r.add_get("/x/karten", self.sparsam.more)
        t = self.tube
        k = self.karte
        r.add_get("/x/karte/t/{src}/{path:.+}", k.tile)
        r.add_get(r"/x/karte/b/{art:[a-z]+}/{z:\d+}/{x:\d+}/{y:\d+}", k.bild)
        r.add_get("/x/karte/dienste", k.dienste)
        r.add_post("/x/karte/dienste", k.dienst_set)
        r.add_get("/x/karte/stau", k.stau)
        r.add_get("/x/karte/gquelle", k.gquelle)
        r.add_get("/x/karte/blitzer", k.blitzer)
        r.add_get("/x/karte/bahn", k.bahn)
        r.add_get("/x/karte/nah", k.nah)
        r.add_get("/x/karte/info", k.info)
        for way in ("GET", "PUT", "DELETE"):
            r.add_route(way, "/x/karte/touren", k.touren)
        r.add_get("/x/karte/ort", k.find)
        r.add_get("/x/karte/weg", k.way)
        r.add_get("/x/karte/verlauf", k.past)
        r.add_get("/x/karte/dawarich", k.state)
        r.add_post("/x/karte/dawarich", k.link)
        r.add_get("/x/past", self.past.show)
        r.add_post("/x/past", self.past.note)
        r.add_post("/x/past/file", self.past.take)
        r.add_get("/x/tube", t.page)
        r.add_post("/x/tube", t.save)
        r.add_get("/x/google", t.info)
        f = self.office
        r.add_get("/x/office", f.about)
        r.add_post("/x/office", f.start)
        r.add_post("/x/office/undo", f.undo)
        r.add_get("/x/wopi/files/{id:[0-9a-f]{32}}", f.check)
        r.add_get("/x/wopi/files/{id:[0-9a-f]{32}}/contents", f.load)
        r.add_post("/x/wopi/files/{id:[0-9a-f]{32}}/contents", f.save)
        for way in ("/browser/{p:.+}", "/cool/{p:.+}", "/hosting/{p:.+}"):
            r.add_route("*", way, f.proxy)
        g = self.mail
        r.add_get("/x/mail", g.list)
        r.add_post("/x/mail", g.change)
        r.add_get("/x/people", g.people)
        r.add_get("/x/mail/state", g.state)
        r.add_post("/x/mail/send", g.send)
        r.add_get("/x/mail/t/{id}", g.thread)
        r.add_get("/x/mail/b/{id}", g.body)
        r.add_get(r"/x/mail/f/{id}/{part:[\d.]+}", g.file)
        r.add_get("/x/google/login", t.login)
        r.add_get("/x/google/back", t.back)
        r.add_post("/x/tube/seen", t.seen)
        r.add_post("/x/tube/list", t.list)
        r.add_get("/x/tube/form", t.form)
        r.add_get("/x/tube/talk", t.talk)
        r.add_post("/x/tube/talk", t.talk)
        r.add_get("/x/tube/spots", t.spots)
        r.add_get("/x/tube/queue", t.queue)
        r.add_post("/x/tube/queue", t.queue)
        r.add_get("/x/icons", self.icon)
        r.add_get("/x/bg/{id}", self.paper_get)
        r.add_put("/x/bg", self.paper_put)
        r.add_get("/x/photos", self.photos)
        r.add_get("/x/photo", self.photo)
        r.add_post("/x/photo", self.photo_use)
        r.add_get("/api/hassio/{p:.+}", self.app_icon)
        r.add_route("*", "/api/hassio_ingress/{p:.+}", self.proxy)
        r.add_get("/", self.static)
        r.add_get("/{name:.+}", self.static)
        r.add_route("*", "/api/{p:.+}", self.frontend)
        info = web.Application()
        info.router.add_get("/{p:.*}", self.info)
        runners = [(web.AppRunner(a, access_log=None, auto_decompress=False, shutdown_timeout=2), port) for a, port in ((app, PORT), (info, INFO_PORT))]
        for runner, port in runners:
            await runner.setup()
            await web.TCPSite(runner, None, port).start()
        log.info("RAIDPool Start %s läuft auf Port %s, Home Assistant intern: %s", VERSION, PORT, self.o["intern"])
        if not self.o["base"] or not self.o["ha"]:
            log.warning("Bitte in der Konfiguration public_url und ha_url eintragen")
        self.warm = asyncio.create_task(self.warm_photos())
        stop = asyncio.Event()
        for sig in (signal.SIGTERM, signal.SIGINT):
            asyncio.get_running_loop().add_signal_handler(sig, stop.set)
        try:
            await stop.wait()
        finally:
            for runner, _ in runners:
                await runner.cleanup()
            await self.http.close()
            await self.raw.close()

    async def info(self, request):
        """Eintrag in der Seitenleiste von Home Assistant: nur ein Verweis auf die Startseite."""
        if request.remote != GATE:
            raise web.HTTPForbidden()
        b = self.o["base"]
        text = (f'<a href="{b}" target="_blank" rel="noopener">Startseite öffnen</a>' if b and self.o["ha"] else
                "<p>Bitte zuerst in der Konfiguration der App <b>public_url</b> und <b>ha_url</b> eintragen.</p>")
        return web.Response(content_type="text/html", text="<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
                            "<style>body{font:17px system-ui;display:grid;place-items:center;height:90vh;background:#111214;color:#f2f3f5}"
                            "a{background:#5aa2ff;color:#111;padding:16px 28px;border-radius:30px;text-decoration:none;font-weight:600}</style>" + text)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    asyncio.run(Start().run())
