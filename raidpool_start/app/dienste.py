"""Weitere Dienste der Karte: amtliche Luftbilder, Verkehr, Bus und Bahn, Orte in der Nähe, Angaben zu Orten, eigene Touren."""
import asyncio
import json
import logging
import math
import os
import re
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path

import aiohttp
from aiohttp import web

log = logging.getLogger("start")
LUFT = {x["id"]: x for x in json.loads((Path(__file__).parent / "luftbild.json").read_text())}
TOMTOM = os.environ.get("RPS_TOMTOM", "https://api.tomtom.com")
GOOGLE = os.environ.get("RPS_GOOGLE", "https://tile.googleapis.com")
GOOGLE_DAY = 2900   # Frei sind 100.000 Kacheln im Monat. 2.900 am Tag bleiben auch in langen Monaten sicher darunter
ICONS = {"accident": 1, "fog": 2, "dangerousConditions": 3, "rain": 4, "ice": 5, "jam": 6, "laneClosed": 7, "roadClosed": 8, "roadWorks": 9, "wind": 10, "flooding": 11, "brokenDownVehicle": 14}
ESRI = "https://ibasemaps-api.arcgis.com/arcgis/rest/services/World_Imagery/MapServer/tile/"
BAHN = os.environ.get("RPS_BAHN", "https://api.transitous.org")
OVERPASS = os.environ.get("RPS_OVERPASS", "https://overpass-api.de/api/interpreter")
WIKI = os.environ.get("RPS_WIKI", "https://{}.wikipedia.org/api/rest_v1/page/summary/")
WIKIDATA = os.environ.get("RPS_WIKIDATA", "https://www.wikidata.org/w/api.php")
KINDS = {
    "essen": '["amenity"~"^(restaurant|fast_food|biergarten)$"]', "cafe": '["amenity"~"^(cafe|ice_cream)$"]', "baecker": '["shop"="bakery"]',
    "markt": '["shop"~"^(supermarket|convenience)$"]', "tanken": '["amenity"="fuel"]', "laden": '["amenity"="charging_station"]',
    "apotheke": '["amenity"="pharmacy"]', "arzt": '["amenity"~"^(doctors|clinic|hospital|dentist)$"]', "parken": '["amenity"="parking"]["access"!~"private|no|customers"]',
    "geld": '["amenity"~"^(atm|bank)$"]', "hotel": '["tourism"~"^(hotel|guest_house|hostel)$"]', "sehen": '["tourism"~"^(attraction|museum|viewpoint|zoo|theme_park)$"]',
    "baumarkt": '["shop"~"^(doityourself|hardware)$"]', "halt": '["public_transport"="station"]'}
WANT = ("name", "opening_hours", "phone", "contact:phone", "website", "contact:website", "cuisine", "wheelchair", "brand", "operator", "fee", "capacity", "description", "stars",
        "wikipedia", "wikidata", "addr:street", "addr:housenumber", "addr:postcode", "addr:city", "amenity", "shop", "tourism", "email", "contact:email", "outdoor_seating", "takeaway", "socket:type2", "socket:type2_combo", "ele")


def inside(ring, x, y):
    c, j = False, len(ring) - 1
    for i, (a, b) in enumerate(ring):
        p, q = ring[j]
        if (b > y) != (q > y) and x < (p - a) * (y - b) / (q - b) + a:
            c = not c
        j = i
    return c


def tile_box(z, x, y):
    n = 2 ** z
    lat = lambda v: math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * v / n))))  # noqa: E731
    return x / n * 360 - 180, lat(y + 1), (x + 1) / n * 360 - 180, lat(y)


def cover(src, z, x, y):
    """0 nicht zuständig, 1 am Rand, 2 ganz im Gebiet."""
    a, b, c, d = tile_box(z, x, y)
    hit = lambda px, py: any(inside(r, px, py) for r in src["p"])  # noqa: E731
    pts = [(a, b), (a, d), (c, b), (c, d), ((a + c) / 2, (b + d) / 2)]
    if not any(hit(*p) for p in pts):
        return 0
    m = .012
    return 2 if all(hit(*p) for p in ((a - m, b - m), (a - m, d + m), (c + m, b - m), (c + m, d + m))) else 1


def luft_url(src, z, x, y, edge):
    if "{bbox}" not in src["u"]:
        return src["u"].replace("{z}", str(z)).replace("{x}", str(x)).replace("{-y}", str(2 ** z - 1 - y)).replace("{y}", str(y))
    r, n = 20037508.342789244, 2 ** z
    s = 2 * r / n
    box = f"{x * s - r:.3f},{r - (y + 1) * s:.3f},{(x + 1) * s - r:.3f},{r - y * s:.3f}"
    return src["u"].replace("{bbox}", box) + ("&FORMAT=image/png&TRANSPARENT=TRUE" if edge else "&FORMAT=image/jpeg")


def unpack(text, precision=6):
    """Googles Kurzform für Linien → [[Länge, Breite], …]"""
    out, i, lat, lon, f = [], 0, 0, 0, 10 ** precision
    while i < len(text):
        for k in (0, 1):
            shift = res = 0
            while True:
                b = ord(text[i]) - 63
                i += 1
                res |= (b & 31) << shift
                shift += 5
                if b < 32:
                    break
            v = ~(res >> 1) if res & 1 else res >> 1
            if k:
                lon += v
            else:
                lat += v
        out.append([round(lon / f, 6), round(lat / f, 6)])
    return out


def trip(it):
    """Eine Verbindung, gekürzt auf das, was die Seite zeigt."""
    legs = []
    for x in it.get("legs", []):
        a, b, g = x.get("from", {}), x.get("to", {}), x.get("legGeometry") or {}
        walk = x.get("mode") in ("WALK", "BIKE", "CAR")
        if walk and x.get("duration", 0) < 60:
            continue
        color = x.get("routeColor") or ""
        legs.append({"m": x.get("mode"), "n": "" if walk else x.get("displayName") or x.get("routeShortName") or "", "to": x.get("headsign") or "", "c": "#" + color if re.fullmatch(r"[0-9A-Fa-f]{6}", color) else "",
                     "a": a.get("name", ""), "b": b.get("name", ""), "ta": x.get("startTime"), "tb": x.get("endTime"), "sa": x.get("scheduledStartTime"), "sb": x.get("scheduledEndTime"),
                     "ga": a.get("track") or "", "gb": b.get("track") or "", "live": bool(x.get("realTime")), "off": bool(x.get("cancelled")), "s": x.get("duration", 0), "stops": len(x.get("intermediateStops") or []),
                     "by": x.get("agencyName") or "", "line": unpack(g["points"], int(g.get("precision", 6))) if g.get("points") else []})
    return {"s": it.get("duration", 0), "ta": it.get("startTime"), "tb": it.get("endTime"), "um": it.get("transfers", 0), "legs": legs}


class Dienste:
    """Ergänzt die Klasse Karte."""

    def keys(self):
        return self.read("app.json")

    async def dienste(self, request):
        _, boss = await self.who(request)
        k = self.keys()
        return web.json_response({"luft": [{f: x[f] for f in ("id", "a", "b", "s", "max")} for x in LUFT.values()], "tomtom": bool(k.get("tomtom")), "google": bool(k.get("google")), "left": max(0, GOOGLE_DAY - self.gcount()["n"]), "arcgis": bool(k.get("arcgis")), "admin": boss}, headers={"Cache-Control": "no-store"})

    async def dienst_set(self, request):
        _, boss = await self.who(request)
        if not boss:
            raise ValueError("Das kann nur ein Administrator eintragen")
        d, k = await request.json(), self.keys()
        for name in ("tomtom", "google", "arcgis"):
            if name not in d:
                continue
            v = str(d[name]).strip()
            if v and not re.fullmatch(r"[\w.-]{16,400}", v):
                raise ValueError("Das sieht nicht nach einem Schlüssel aus")
            if not v:
                k.pop(name, None)
            elif name == "google":
                await self.gsession(v, True)
                k["google"] = v
            elif name == "tomtom":
                for art in (1, 2):   # neue Schlüssel gelten teils nur für die neuere Schnittstelle
                    st = await self.probe(self.flow(v, art, 8, 134, 86))
                    if st == 200:
                        k.update(tomtom=v, tt=art)
                        break
                else:
                    raise ValueError("TomTom nimmt den Schlüssel nicht an" if st in (401, 403) else f"TomTom antwortet nicht (Fehler {st})")
            else:
                st = await self.probe(ESRI + f"3/2/4?token={v}")
                if st != 200:
                    raise ValueError("ArcGIS nimmt den Schlüssel nicht an")
                k["arcgis"] = v
        self.write("app.json", k)
        return web.json_response({"ok": True})

    async def probe(self, url):
        try:
            async with self.app.http.get(url, timeout=aiohttp.ClientTimeout(total=15)) as r:
                ok = r.status == 200 and r.headers.get("Content-Type", "").startswith("image")
                return 200 if ok else r.status if r.status != 200 else 403
        except (aiohttp.ClientError, asyncio.TimeoutError):
            return 0

    @staticmethod
    def flow(key, art, z, x, y):
        return f"{TOMTOM}/traffic/map/4/tile/flow/relative0/{z}/{x}/{y}.png?tileSize=512&thickness=6&key={key}" if art == 1 else f"{TOMTOM}/maps/orbis/traffic/flow/raster/tile/{z}/{x}/{y}?apiVersion=2&style=light&tileSize=512&key={key}"

    async def bild(self, request):
        """Luftbilder und Verkehr. Verkehr wird nicht aufgehoben, Luftbilder landen im Zwischenspeicher."""
        self.app.session(request)
        art, z, x, y = request.match_info["art"], *(int(request.match_info[k]) for k in "zxy")
        if z > 22 or max(x, y) >= 2 ** z:
            raise web.HTTPNotFound()
        k, keep = self.keys(), None
        if art == "verkehr" and k.get("tomtom"):
            url, ttl = self.flow(k["tomtom"], k.get("tt", 1), z, x, y), 120
        elif art == "google" and k.get("google"):
            return await self.gtile(k["google"], z, x, y)
        elif art == "welt" and k.get("arcgis"):
            url, ttl = ESRI + f"{z}/{y}/{x}?blankTile=false&token={k['arcgis']}", 86400
        elif art in LUFT:
            src = LUFT[art]
            c = cover(src, z, x, y)
            if not c or z < 11 or z > src["max"]:
                return web.Response(status=404, headers={"Cache-Control": "private, max-age=604800"})
            url, ttl, keep = luft_url(src, z, x, y, c == 1), 604800, f"luft/{art}/{z}/{x}/{y}"
        else:
            raise web.HTTPNotFound()
        f = self.spot_file(keep) if keep else None
        if f and f.is_file() and time.time() - f.stat().st_mtime < 60 * 86400:
            raw = await asyncio.to_thread(f.read_bytes)
        else:
            try:
                async with self.gate, self.app.http.get(url, timeout=aiohttp.ClientTimeout(total=25)) as r:
                    raw = await r.read()
                    if r.status != 200 or not r.headers.get("Content-Type", "").startswith("image"):
                        self.grumble(art, r.status)
                        return web.Response(status=404, headers={"Cache-Control": "no-store"})
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                self.grumble(art, type(e).__name__)
                return web.Response(status=404, headers={"Cache-Control": "no-store"})
            if f and LUFT[art]["s"] == 512 and len(raw) < (7000 if raw[:2] == b"\xff\xd8" else 3000):   # leere Fläche: Das Satellitenbild darunter ist besser
                return web.Response(status=404, headers={"Cache-Control": "private, max-age=3600"})
            if f:
                await asyncio.to_thread(self.store, f, raw)
        kind = "image/png" if raw[:4] == b"\x89PNG" else "image/webp" if raw[8:12] == b"WEBP" else "image/jpeg"
        return web.Response(body=raw, content_type=kind, headers={"Cache-Control": f"private, max-age={ttl}"})

    def grumble(self, art, why):
        """Jede Störung höchstens einmal je Stunde ins Protokoll."""
        if time.time() - self.woes.get((art, why), 0) > 3600:
            self.woes[(art, why)] = time.time()
            log.warning("Karte, %s: %s", art, why)

    async def stau(self, request):
        """Baustellen, Sperrungen und Staus im Kartenausschnitt."""
        self.app.session(request)
        k = self.keys()
        b = [float(v) for v in request.query.get("box", "").split(",")]
        if len(b) != 4 or not k.get("tomtom"):
            return web.json_response({"items": []})
        b = [math.floor(b[0] * 10) / 10, math.floor(b[1] * 10) / 10, math.ceil(b[2] * 10) / 10, math.ceil(b[3] * 10) / 10]
        if (b[2] - b[0]) * 111 * math.cos(math.radians(b[1])) * (b[3] - b[1]) * 111 > 9900:
            return web.json_response({"items": [], "far": True})
        box, art = ",".join(f"{v:.1f}" for v in b), k.get("tt", 1)
        d = await self.incidents(k["tomtom"], art, box)
        if d is None:   # Schlüssel kann für die andere Schnittstelle gelten
            d = await self.incidents(k["tomtom"], 3 - art, box)
        if d is None:
            raise ValueError("TomTom liefert gerade keine Meldungen")
        out = []
        for x in d[:400]:
            q, g = (x or {}).get("properties", {}), (x or {}).get("geometry", {})
            c = g.get("coordinates") or []
            line = c if g.get("type") == "LineString" else [c]
            if line and line[0]:
                icon = q.get("iconCategory", 0)
                out.append({"id": q.get("id"), "k": ICONS.get(icon, 0) if isinstance(icon, str) else icon, "n": ", ".join(e.get("description", "") for e in q.get("events") or [])[:160], "a": q.get("from") or "", "b": q.get("to") or "",
                            "m": round(q.get("length") or q.get("lengthInMeters") or 0), "s": q.get("delay") or q.get("delayInSeconds") or 0, "r": ", ".join(q.get("roadNumbers") or []), "e": q.get("endTime"), "line": line})
        return web.json_response({"items": out})

    async def incidents(self, key, art, box):
        hit = self.memo.get(f"stau{art}{box}")
        if hit and time.time() - hit[0] < 120:
            return hit[1]
        if art == 1:
            url, head = TOMTOM + "/traffic/services/5/incidentDetails", {}
            p = {"key": key, "bbox": box, "language": "de-DE", "timeValidityFilter": "present", "fields": "{incidents{geometry{type,coordinates},properties{id,iconCategory,events{description},from,to,length,delay,roadNumbers,endTime}}}"}
        else:
            url, p = TOMTOM + "/maps/orbis/traffic/incidents/details", {"apiVersion": "2", "bbox": box, "timeValidity": "present"}
            head = {"TomTom-Api-Key": key, "Accept-Language": "de-DE", "Attributes": "incidents(geometry(type,coordinates),properties(id,iconCategory,events(description),from,to,lengthInMeters,delayInSeconds,roadNumbers,endTime))"}
        try:
            async with self.app.http.get(url, params=p, headers=head, timeout=aiohttp.ClientTimeout(total=15)) as r:
                if r.status != 200:
                    self.grumble(f"stau {art}", r.status)
                    return None
                d = (await r.json(content_type=None)).get("incidents") or []
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as e:
            self.grumble(f"stau {art}", type(e).__name__)
            return None
        self.memo[f"stau{art}{box}"] = (time.time(), d)
        return d

    # ------------------------------------------------------------ Google: nur die Verkehrsebene, mit fester Tagesgrenze
    def gcount(self):
        """Zähler je Tag. Nach einem Neustart zählt er ein paar mehr, nie weniger."""
        day = time.strftime("%Y-%m-%d", time.gmtime())
        g = self.g
        if not g:
            g.update(self.read("google.json") or {})
            g["n"] = g.get("n", 0) + 10
        if g.get("day") != day:
            g.update(day=day, n=0)
        return g

    async def gsession(self, key, fresh=False):
        g = self.gcount()
        if not fresh and g.get("s") and g.get("exp", 0) > time.time() + 3600:
            return g["s"]
        body = {"mapType": "roadmap", "language": "de-DE", "region": "DE", "layerTypes": ["layerTraffic"], "overlay": True, "scale": "scaleFactor2x", "highDpi": True, "imageFormat": "png"}
        try:
            async with self.app.http.post(GOOGLE + "/v1/createSession", params={"key": key}, json=body, timeout=aiohttp.ClientTimeout(total=15)) as r:
                d = await r.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as e:
            raise ValueError("Google antwortet gerade nicht") from e
        if not d.get("session"):
            m = str((d.get("error") or {}).get("message", ""))
            low = m.lower()
            raise ValueError("Im Google-Projekt fehlt noch das Abrechnungskonto" if "billing" in low else "Die „Map Tiles API“ ist im Google-Projekt noch nicht aktiviert. Danach dauert es ein paar Minuten."
                             if "disabled" in low or "has not been used" in low else "Google nimmt den Schlüssel nicht an" if "key" in low else "Google meldet: " + (m[:160] or "unbekannter Fehler"))
        g.update(s=d["session"], exp=int(d.get("expiry") or time.time() + 86400))
        self.write("google.json", g)
        return g["s"]

    async def gtile(self, key, z, x, y):
        none = web.Response(status=404, headers={"Cache-Control": "no-store"})
        hit = self.gmemo.get((z, x, y))
        if hit and hit[0] > time.time():
            return web.Response(body=hit[1], content_type="image/png", headers={"Cache-Control": f"private, max-age={max(1, int(hit[0] - time.time()))}"})
        g = self.gcount()
        if z < 5 or z > 20 or g["n"] >= GOOGLE_DAY:
            return none
        try:
            ses = await self.gsession(key)
        except ValueError as e:
            self.grumble("google", str(e))
            return none
        g["n"] += 1   # vor dem Abruf zählen: lieber zu früh aufhören als bezahlen
        if g["n"] % 10 == 0:
            self.write("google.json", g)
        try:
            async with self.gate, self.app.http.get(f"{GOOGLE}/v1/2dtiles/{z}/{x}/{y}", params={"session": ses, "key": key}, timeout=aiohttp.ClientTimeout(total=20)) as r:
                raw = await r.read()
                if r.status != 200:
                    self.grumble("google", r.status)
                    if r.status in (400, 401, 403):
                        g.pop("s", None)
                    return none
                m = re.search(r"max-age=(\d+)", r.headers.get("Cache-Control", ""))
                ttl = min(600, int(m[1])) if m else 0
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            self.grumble("google", type(e).__name__)
            return none
        if ttl:   # nur so lange, wie Google es erlaubt
            if len(self.gmemo) > 600:
                self.gmemo.clear()
            self.gmemo[(z, x, y)] = (time.time() + ttl, raw)
        return web.Response(body=raw, content_type="image/png", headers={"Cache-Control": f"private, max-age={ttl}" if ttl else "no-store"})

    async def gquelle(self, request):
        """Urheberzeile, die Google zu seinen Daten verlangt. Diese Abfrage zählt nicht zu den Kacheln."""
        self.app.session(request)
        k, q = self.keys().get("google"), request.query
        if not k:
            return web.json_response({"t": ""})
        w, s, e, n = (max(-180, min(180, float(v))) for v in q["box"].split(","))
        z = str(max(0, min(20, int(float(q.get("z", 10))))))
        p = {"session": await self.gsession(k), "key": k, "zoom": z, "west": f"{w:.1f}", "south": f"{max(s, -85):.1f}", "east": f"{e + .1:.1f}", "north": f"{min(n + .1, 85):.1f}"}
        d = await self.ask("gq" + p["west"] + p["south"] + p["east"] + p["north"] + z, GOOGLE + "/tile/v1/viewport", p, 3600)
        return web.json_response({"t": str(d.get("copyright", ""))[:300]})

    async def blitzer(self, request):
        """Fest eingebaute Blitzer aus OpenStreetMap."""
        self.app.session(request)
        b = [float(v) for v in request.query.get("box", "").split(",")]
        if len(b) != 4:
            raise ValueError("Kein Kartenausschnitt")
        b = [math.floor(b[0] * 2) / 2, math.floor(b[1] * 2) / 2, math.ceil(b[2] * 2) / 2, math.ceil(b[3] * 2) / 2]
        if (b[2] - b[0]) * (b[3] - b[1]) > 12:
            return web.json_response({"items": [], "far": True})
        got = await self.over(f"blitz{b}", f'[out:json][timeout:20];node["highway"="speed_camera"]({b[1]},{b[0]},{b[3]},{b[2]});out 1500;', 3 * 86400)
        return web.json_response({"items": [{"id": x["id"], "at": [x["lon"], x["lat"]], "v": str(x.get("tags", {}).get("maxspeed", ""))[:12]} for x in got]})

    async def auto(self, pts):
        """Route mit aktueller Verkehrslage. Klappt das nicht, übernimmt der freie Dienst."""
        k = self.keys()
        at = ":".join(",".join(reversed(p.split(","))) for p in pts.split(";"))
        base = "/routing/1/calculateRoute/" if k.get("tt", 1) == 1 else "/maps/orbis/routing/calculateRoute/"
        try:
            d = await self.ask("tt" + pts, f"{TOMTOM}{base}{at}/json", {"key": k["tomtom"], "traffic": "true" if k.get("tt", 1) == 1 else "live", "maxAlternatives": "2", "travelMode": "car", **({"apiVersion": "2"} if k.get("tt", 1) == 2 else {})}, 120)
            return [{"km": round(r["summary"]["lengthInMeters"] / 1000, 1), "s": r["summary"]["travelTimeInSeconds"], "stau": r["summary"].get("trafficDelayInSeconds", 0),
                     "line": [[p["longitude"], p["latitude"]] for g in r["legs"] for p in g["points"]]} for r in d["routes"]]
        except (ValueError, KeyError, TypeError):
            self.grumble("route", "TomTom")
            return None

    async def bahn(self, request):
        """Bus und Bahn über Transitous, den freien Fahrplandienst."""
        self.app.session(request)
        g = request.query
        rule = r"-?\d{1,3}(\.\d{1,7})?,-?\d{1,2}(\.\d{1,7})?"
        if not re.fullmatch(rule, g.get("von", "")) or not re.fullmatch(rule, g.get("nach", "")):
            raise ValueError("Bitte Start und Ziel wählen")
        flip = lambda s: ",".join(reversed(s.split(",")))  # noqa: E731
        t = int(g["t"]) if g.get("t", "").isdigit() else int(time.time())
        p = {"fromPlace": flip(g["von"]), "toPlace": flip(g["nach"]), "time": datetime.fromtimestamp(t // 60 * 60, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "arriveBy": "true" if g.get("an") else "false", "numItineraries": "5", "language": "de"}
        d = await self.ask("bahn" + json.dumps(p), BAHN + "/api/v5/plan", p, 60)
        out = [trip(x) for x in (d.get("itineraries") or [])[:8]]
        if not out:
            raise ValueError("Dafür gibt es gerade keine Verbindung")
        return web.json_response({"trips": out})

    # ------------------------------------------------------------ Orte
    async def over(self, key, q, ttl):
        hit = self.memo.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        try:
            async with self.over_gate, self.app.http.post(OVERPASS, data={"data": q}, timeout=aiohttp.ClientTimeout(total=25)) as r:
                if r.status != 200:
                    raise ValueError("Die Ortssuche ist gerade überlastet. Bitte gleich noch einmal versuchen.")
                d = (await r.json(content_type=None)).get("elements", [])
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            raise ValueError("Die Ortssuche antwortet gerade nicht") from e
        self.memo[key] = (time.time(), d)
        return d

    @staticmethod
    def shop(x):
        t, c = x.get("tags", {}), x.get("center") or x
        o = {k.replace("contact:", ""): t[k] for k in WANT if t.get(k)}
        return {"id": x["type"][0].upper() + str(x["id"]), "n": t.get("name") or t.get("brand") or t.get("operator") or "", "at": [round(c.get("lon", 0), 6), round(c.get("lat", 0), 6)], "t": o}

    async def nah(self, request):
        self.app.session(request)
        g = request.query
        kind = KINDS.get(g.get("k", ""))
        if not kind:
            raise ValueError("Diese Suche gibt es nicht")
        lon, lat, r = round(float(g["lon"]), 2), round(float(g["lat"]), 2), min(20000, max(1500, int(float(g.get("r", 3000)) / 1000 + 1) * 1000))
        for rad in (r, min(25000, r * 4)):   # auf dem Land weiter schauen
            got = await self.over(f"nah{g['k']}{lon},{lat},{rad}", f"[out:json][timeout:20];nwr(around:{rad},{lat},{lon}){kind};out tags center 150;", 86400)
            if len(got) >= 3:
                break
        return web.json_response({"items": [self.shop(x) for x in got]})

    async def info(self, request):
        """Öffnungszeiten, Telefon, Webseite und ein Absatz aus der Wikipedia."""
        self.app.session(request)
        m = re.fullmatch(r"([NWR])(\d{1,14})", request.query.get("id", ""))
        if not m:
            raise ValueError("Dazu gibt es nichts")
        kind = {"N": "node", "W": "way", "R": "relation"}[m[1]]
        got = await self.over("info" + m[0], f"[out:json][timeout:15];{kind}({m[2]});out tags center;", 7 * 86400)
        o = self.shop(got[0]) if got else {"t": {}}
        lang, title = (o["t"].get("wikipedia", "").split(":", 1) + [""])[:2]
        try:
            q = o["t"].get("wikidata", "")
            if (lang != "de" or not title) and re.fullmatch(r"Q\d+", q):
                d = await self.ask("wd" + q, WIKIDATA, {"action": "wbgetentities", "ids": q, "props": "sitelinks", "sitefilter": "dewiki|enwiki", "format": "json"}, 7 * 86400)
                s = d.get("entities", {}).get(q, {}).get("sitelinks", {})
                for w in ("de", "en"):
                    if w + "wiki" in s:
                        lang, title = w, s[w + "wiki"]["title"]
                        break
            if title and re.fullmatch(r"[a-z]{2,3}", lang):
                from urllib.parse import quote
                d = await self.ask("wp" + lang + title, WIKI.format(lang) + quote(title.replace(" ", "_"), safe=""), {}, 7 * 86400)
                o["w"] = {"x": d.get("extract", "")[:420], "img": (d.get("thumbnail") or {}).get("source", ""), "u": (d.get("content_urls") or {}).get("desktop", {}).get("page", "")}
        except ValueError:
            pass
        return web.json_response(o)

    # ------------------------------------------------------------ Touren (GPX, z. B. aus Komoot)
    def tour_dir(self, name):
        d = self.dir / ("touren-" + name[:24])
        d.mkdir(parents=True, exist_ok=True, mode=0o700)
        return d

    async def touren(self, request):
        name, _ = await self.who(request)
        d, i = self.tour_dir(name), request.query.get("id", "")
        if i and not re.fullmatch(r"[0-9a-f]{12}", i):
            raise ValueError("Diese Tour gibt es nicht")
        if request.method == "GET":
            if i:
                try:
                    return web.json_response(json.loads((d / (i + ".json")).read_text()))
                except OSError as e:
                    raise ValueError("Diese Tour gibt es nicht") from e
            out = []
            for f in d.glob("*.json"):
                x = json.loads(await asyncio.to_thread(f.read_text))
                out.append({"id": f.stem, **{k: x[k] for k in ("n", "km", "up", "t")}})
            return web.json_response({"items": sorted(out, key=lambda x: x["t"] or 0, reverse=True)})
        if request.method == "DELETE":
            (d / (i + ".json")).unlink(missing_ok=True)
            return web.json_response({"ok": True})
        x = await request.json()
        pts = [[round(float(v), 6) if v is not None else None for v in p[:4]] for p in x.get("p", [])]
        if not 2 <= len(pts) <= 20000 or any(len(p) != 4 or p[0] is None or p[1] is None or abs(p[0]) > 180 or abs(p[1]) > 90 for p in pts):
            raise ValueError("In der Datei steckt keine Strecke")
        if len(list(d.glob("*.json"))) >= 500:
            raise ValueError("Mehr als 500 Touren passen nicht")
        i = secrets.token_hex(6)
        (d / (i + ".json")).write_text(json.dumps({"n": str(x.get("n") or "Tour")[:120], "km": round(float(x.get("km") or 0), 2), "up": round(float(x.get("up") or 0)), "t": pts[0][3] or None, "p": pts}))
        return web.json_response({"id": i})
