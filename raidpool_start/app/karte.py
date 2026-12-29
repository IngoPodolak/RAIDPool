"""Karte: Kacheln, Ortssuche und Routen aus freien Diensten, dazu der eigene Standortverlauf aus Dawarich.

Der Browser spricht nur mit diesem Server. Die Kartendienste sehen so weder das Gerät noch Cookies, und einmal geladene
Kacheln kommen beim nächsten Mal aus dem Zwischenspeicher."""
import asyncio
import hashlib
import json
import math
import os
import re
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import aiohttp
from aiohttp import web

from dienste import Dienste

SRC = {
    "ofm": (os.environ.get("RPS_TILES", "https://tiles.openfreemap.org") + "/", re.compile(r"(styles|sprites|fonts|natural_earth|planet)(/[\w@ .,%-]+)*")),
    "sat": (os.environ.get("RPS_SAT", "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2024_3857/default/g") + "/", re.compile(r"\d{1,2}/\d{1,6}/\d{1,6}\.jpg")),
    "dem": ("https://s3.amazonaws.com/elevation-tiles-prod/terrarium/", re.compile(r"\d{1,2}/\d{1,6}/\d{1,6}\.png")),
}
PHOTON = os.environ.get("RPS_PHOTON", "https://photon.komoot.io")
ROUTE = os.environ.get("RPS_ROUTE", "https://routing.openstreetmap.de")
CACHE, ROOM = Path(tempfile.gettempdir()) / "rps-karte", 400 << 20   # im Container, damit Sicherungen klein bleiben
MOST = 60000


def km(a, b):
    p, q = math.radians(a[1]), math.radians(b[1])
    h = math.sin((q - p) / 2) ** 2 + math.cos(p) * math.cos(q) * math.sin(math.radians(b[0] - a[0]) / 2) ** 2
    return 12742 * math.asin(min(1, math.sqrt(h)))


def lines(points):
    """Punkte (Länge, Breite, Zeit) → Fahrten. Nach langen Pausen oder unmöglichen Sprüngen beginnt eine neue Linie."""
    out, cur, total = [], [], 0
    for p in points:
        if cur:
            d, dt = km(cur[-1], p), p[2] - cur[-1][2]
            if dt <= 0 or (d < .004 and dt < 600):
                continue
            if dt > 2700 or d / max(dt, 1) * 3600 > 1100:
                if len(cur) > 1:
                    out.append(cur)
                cur = []
            else:
                total += d
        cur.append(p)
    if len(cur) > 1:
        out.append(cur)
    n = sum(map(len, out))
    if n > 12000:   # genug für jede Zoomstufe, aber flüssig zu zeichnen
        k = math.ceil(n / 12000)
        out = [x[:1] + x[1:-1][::k] + x[-1:] for x in out]
    return out, round(total, 1)


class Karte(Dienste):
    def __init__(self, app, folder):
        self.app, self.dir, self.gate, self.memo, self.used = app, folder, asyncio.Semaphore(24), {}, 0
        self.over_gate, self.woes, self.g, self.gmemo = asyncio.Semaphore(1), {}, {}, {}

    # ------------------------------------------------------------ Kacheln
    async def tile(self, request):
        self.app.session(request)
        src, path = request.match_info["src"], request.match_info["path"]
        base, rule = SRC.get(src, (None, None))
        if not base or ".." in path or not rule.fullmatch(path):
            raise web.HTTPNotFound()
        f = self.spot_file(src + "/" + path)
        keep = 86400 if path.startswith("styles") or path == "planet" else 30 * 86400
        kind = {"json": "application/json", "png": "image/png", "jpg": "image/jpeg", "pbf": "application/x-protobuf"}.get(path.rsplit(".", 1)[-1], "application/json")
        if not (f.is_file() and time.time() - f.stat().st_mtime < keep):
            try:
                async with self.gate, self.app.http.get(base + path, timeout=aiohttp.ClientTimeout(total=20)) as r:
                    raw = await r.read()
                    if r.status == 404:
                        raise web.HTTPNotFound()
                    if r.status not in (200, 204):
                        raise aiohttp.ClientError(f"Karte: Antwort {r.status}")
                await asyncio.to_thread(self.store, f, raw)
            except (aiohttp.ClientError, asyncio.TimeoutError):
                if not f.is_file():   # lieber eine alte Kachel als eine Lücke
                    return web.json_response({"error": "Der Kartendienst antwortet gerade nicht"}, status=502)
        return web.Response(body=await asyncio.to_thread(f.read_bytes), content_type=kind, headers={"Cache-Control": f"private, max-age={min(keep, 7 * 86400)}"})

    @staticmethod
    def spot_file(key):
        return CACHE / key.split("/")[0] / hashlib.sha1(key.encode()).hexdigest()

    def store(self, f, raw):
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_name(f"{f.name}.{os.getpid()}.{time.monotonic_ns()}")
        tmp.write_bytes(raw)
        tmp.replace(f)
        self.used += len(raw)
        if self.used > ROOM // 8:
            self.used = 0
            all_f = sorted(((x.stat().st_mtime, x.stat().st_size, x) for x in CACHE.rglob("*") if x.is_file()), key=lambda x: x[0])
            size = sum(x[1] for x in all_f)
            for _, n, x in all_f:
                if size <= ROOM * .8:
                    break
                x.unlink(missing_ok=True)
                size -= n

    # ------------------------------------------------------------ Orte und Wege
    async def ask(self, key, url, params, ttl=3600):
        hit = self.memo.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        try:
            async with self.app.http.get(url, params=params, timeout=aiohttp.ClientTimeout(total=15)) as r:
                if r.status != 200:
                    raise ValueError("Der Dienst antwortet gerade nicht. Bitte gleich noch einmal versuchen.")
                d = await r.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            raise ValueError("Der Dienst ist gerade nicht erreichbar") from e
        if len(self.memo) > 400:
            self.memo.clear()
        self.memo[key] = (time.time(), d)
        return d

    @staticmethod
    def spot(f):
        p, c = f.get("properties", {}), f.get("geometry", {}).get("coordinates") or [0, 0]
        street = " ".join(x for x in (p.get("street") or (p.get("name") if p.get("type") == "street" else ""), p.get("housenumber")) if x)
        town = " ".join(x for x in (p.get("postcode"), p.get("city") or p.get("county")) if x)
        name = p.get("name") or street or town or "Ort"
        sub = ", ".join(dict.fromkeys(x for x in (street, town, p.get("state") if not town else "", p.get("country") if p.get("countrycode") != "DE" else "") if x and x != name))
        return {"n": name, "s": sub, "at": [round(c[0], 6), round(c[1], 6)], "k": p.get("osm_value", ""), "id": f"{p['osm_type'][0]}{p['osm_id']}" if p.get("osm_type") and p.get("osm_id") else "", "box": p.get("extent")}

    async def find(self, request):
        self.app.session(request)
        g = request.query
        p = {"lang": "de", "limit": "7"}
        try:
            if g.get("q"):
                p["q"] = " ".join(g["q"].split())[:120]
                if g.get("lon"):
                    p.update(lon=f"{float(g['lon']):.2f}", lat=f"{float(g['lat']):.2f}")
                d = await self.ask("q" + json.dumps(p), PHOTON + "/api", p)
            else:
                p.update(lon=f"{float(g['lon']):.5f}", lat=f"{float(g['lat']):.5f}", limit="1")
                d = await self.ask("r" + json.dumps(p), PHOTON + "/reverse", p)
        except KeyError as e:
            raise ValueError("Bitte einen Ort angeben") from e
        return web.json_response({"items": [self.spot(x) for x in d.get("features", [])]})

    async def way(self, request):
        self.app.session(request)
        how, pts = request.query.get("m", "car"), request.query.get("p", "")
        if how not in ("car", "bike", "foot") or not re.fullmatch(r"-?\d{1,3}(\.\d{1,7})?,-?\d{1,2}(\.\d{1,7})?(;-?\d{1,3}(\.\d{1,7})?,-?\d{1,2}(\.\d{1,7})?){1,8}", pts):
            raise ValueError("Diese Route geht nicht")
        if how == "car" and self.keys().get("tomtom"):
            got = await self.auto(pts)
            if got:
                return web.json_response({"routes": got, "live": True})
        d = await self.ask(f"w{how}{pts}", f"{ROUTE}/routed-{how}/route/v1/driving/{pts}", {"overview": "full", "geometries": "geojson", "alternatives": "true", "steps": "false"}, 900)
        if d.get("code") != "Ok" or not d.get("routes"):
            raise ValueError("Zwischen diesen Orten gibt es keine Route")
        return web.json_response({"routes": [{"km": round(r["distance"] / 1000, 1), "s": int(r["duration"]), "line": r["geometry"]["coordinates"]} for r in d["routes"][:3]]})

    # ------------------------------------------------------------ Dawarich
    def read(self, name):
        try:
            return json.loads((self.dir / name).read_text())
        except (OSError, ValueError):
            return {}

    def write(self, name, d):
        self.dir.mkdir(exist_ok=True, mode=0o700)
        tmp = self.dir / (name + ".tmp")
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump(d, f)
        os.replace(tmp, self.dir / name)

    async def who(self, request):
        s = self.app.session(request)
        if "karte" not in s:
            me = await self.app.ask(s, {"type": "auth/current_user"})
            s["karte"] = (hashlib.sha256(str(me["id"]).encode()).hexdigest()[:24] + ".json", bool(me.get("is_admin") or me.get("is_owner")))
        return s["karte"]

    async def daw(self, key, path, **p):
        url = self.read("app.json").get("url")
        if not url or not key:
            raise ValueError("Dawarich ist noch nicht verbunden")
        head = {"Authorization": "Bearer " + key, "Accept": "application/json"}
        if re.fullmatch(r"http://[a-z0-9-]+:\d+", url):   # App im selben Rechner: Sie kennt nur bestimmte Namen
            head["Host"] = "localhost"
        try:
            async with self.app.http.get(url + "/api/v1/" + path, params={k: str(v) for k, v in p.items()}, headers=head, timeout=aiohttp.ClientTimeout(total=60)) as r:
                if r.status in (401, 403):
                    raise ValueError("Dawarich nimmt den Schlüssel nicht an")
                if r.status != 200:
                    raise ValueError(f"Dawarich antwortet mit Fehler {r.status}")
                return await r.json(content_type=None), r.headers
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            raise ValueError("Dawarich ist nicht erreichbar") from e

    async def state(self, request):
        name, boss = await self.who(request)
        return web.json_response({"url": bool(self.read("app.json").get("url")), "key": bool(self.read(name).get("key")), "admin": boss}, headers={"Cache-Control": "no-store"})

    async def link(self, request):
        name, boss = await self.who(request)
        d = await request.json()
        if d.get("out"):
            self.write(name, {})
            return web.json_response({"ok": True})
        if d.get("url"):
            if not boss:
                raise ValueError("Die Adresse kann nur ein Administrator eintragen")
            u = str(d["url"]).strip().rstrip("/")
            if not re.fullmatch(r"https?://[\w.-]+(:\d{1,5})?", u):
                raise ValueError("Das ist keine gültige Adresse")
            self.write("app.json", {**self.read("app.json"), "url": u})
        key = str(d.get("key", "")).strip()
        if not re.fullmatch(r"[\w.-]{16,200}", key):
            raise ValueError("Das sieht nicht nach einem API-Schlüssel aus")
        await self.daw(key, "points/tracked_months")
        self.write(name, {"key": key})
        return web.json_response({"ok": True})

    async def past(self, request):
        """Wege und Aufenthalte zwischen zwei Zeitpunkten."""
        name, _ = await self.who(request)
        key = self.read(name).get("key")
        try:
            a, b = (int(request.query[k]) for k in ("von", "bis"))
            a, b = (datetime.fromtimestamp(x, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") for x in (a, b))
        except (KeyError, ValueError, OverflowError, OSError) as e:
            raise ValueError("Bitte einen Zeitraum wählen") from e
        got, page, pages = [], 1, 1
        while page <= pages and len(got) < MOST:
            many = await asyncio.gather(*(self.daw(key, "points", start_at=a, end_at=b, page=n, per_page=1000, order="asc", slim="true") for n in range(page, min(pages, page + 3) + 1)))
            for d, h in many:
                got += d if isinstance(d, list) else []
            pages, page = int(many[0][1].get("X-Total-Pages") or 1), page + len(many)
        pts = []
        for x in got:
            try:
                t = x["timestamp"]
                t = t if isinstance(t, (int, float)) else datetime.fromisoformat(str(t).replace("Z", "+00:00")).timestamp()
                pts.append([round(float(x["longitude"]), 6), round(float(x["latitude"]), 6), int(t)])
            except (KeyError, TypeError, ValueError):
                continue
        seg, dist = lines(sorted((p for p in pts if p[0] or p[1]), key=lambda p: p[2]))
        try:
            v, _ = await self.daw(key, "visits", start_at=a, end_at=b)
        except ValueError:
            v = []
        stay = []
        for x in v if isinstance(v, list) else []:
            p = x.get("place") or {}
            if x.get("status") == "declined" or p.get("latitude") is None:
                continue
            stay.append({"n": x.get("name") or p.get("name") or "Aufenthalt", "at": [float(p["longitude"]), float(p["latitude"])], "a": x.get("started_at"), "b": x.get("ended_at")})
        return web.json_response({"seg": seg, "km": dist, "n": len(pts), "more": len(got) >= MOST, "stay": stay[:1500]})
