"""Anmeldung, Durchreichen und Schutz der Startseite gegen eine nachgebaute Home-Assistant-Schnittstelle."""
import asyncio
import json
import os
import sys
from pathlib import Path

import aiohttp
import pytest
from aiohttp import web

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))
import server  # noqa: E402

BASE, TOKEN = "http://localhost:18790", "T" * 43
APP = f"/api/hassio_ingress/{TOKEN}/"


class FakeHa:
    def __init__(self):
        self.seen, self.valid, self.sessions, self.revoked, self.konto = [], True, 0, [], {}

    async def token(self, r):
        d = await r.post()
        if d["grant_type"] == "refresh_token" and not self.valid:
            return web.json_response({"error": "invalid_grant"}, status=400)
        if d["grant_type"] == "authorization_code" and d["code"] != "gut":
            return web.json_response({}, status=400)
        return web.json_response({"access_token": "geheim-access", "refresh_token": "geheim-refresh", "expires_in": 1800})

    async def revoke(self, r):
        self.revoked.append((await r.post())["token"])
        return web.Response()

    async def ws(self, r):
        w = web.WebSocketResponse()
        await w.prepare(r)
        await w.send_json({"type": "auth_required"})
        a = await w.receive_json()
        await w.send_json({"type": "auth_ok" if a["access_token"] == "geheim-access" else "auth_invalid", "ha_version": "1"})
        async for m in w:
            d = json.loads(m.data)
            if d.get("endpoint") == "/ingress/session":
                self.sessions += 1
            if "user_data" in d.get("type", ""):
                if "value" in d:
                    self.konto[d["key"]] = d["value"]
                await w.send_json({"id": d["id"], "type": "result", "success": True, "result": {"value": self.konto.get(d["key"])}})
                continue
            await w.send_json({"id": d["id"], "type": "result", "success": True, "result": {"is_admin": True, "session": f"s{self.sessions}", "id": "u1"}})
        return w

    async def any(self, r):
        self.seen.append((r.method, r.path, dict(r.headers), await r.read()))
        if r.path.startswith("/api/hassio_ingress/") and "ingress_session=alt" in r.headers.get("Cookie", ""):
            return web.Response(status=401)
        return web.Response(body=b"0123456789"[2:5] if "Range" in r.headers else b"ok", status=206 if "Range" in r.headers else 200,
                            headers={"X-Echo": "1"})


def run(coro, tmp_path, monkeypatch):
    async def go():
        ha = FakeHa()
        a = web.Application(client_max_size=1 << 26)
        a.router.add_post("/auth/token", ha.token)
        a.router.add_post("/auth/revoke", ha.revoke)
        a.router.add_get("/api/websocket", ha.ws)
        a.router.add_route("*", "/{p:.*}", ha.any)
        r = web.AppRunner(a)
        await r.setup()
        await web.TCPSite(r, "127.0.0.1", 18123).start()
        (tmp_path / "options.json").write_text(json.dumps({"public_url": BASE + "/", "ha_url": "https://ha.example.com", "ha_internal_url": "http://127.0.0.1:18123"}))
        monkeypatch.setattr(server, "DATA", tmp_path)
        monkeypatch.setattr(server, "PORT", 18790)
        monkeypatch.setattr(server, "INFO_PORT", 18791)
        s = server.Start()
        job = asyncio.ensure_future(s.run())
        await asyncio.sleep(.3)
        try:
            async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as c:
                await coro(c, ha, s)
        finally:
            job.cancel()
            await asyncio.gather(job, return_exceptions=True)
            await r.cleanup()
    asyncio.run(go())


async def login(c):
    async with c.get(BASE + "/auth/login", allow_redirects=False) as r:
        to = r.headers["Location"]
        assert r.status == 302 and to.startswith("https://ha.example.com/auth/authorize?")
        state = aiohttp.client.URL(to).query["state"]
    async with c.get(BASE + "/auth/callback", params={"code": "gut", "state": state}, allow_redirects=False) as r:
        assert r.headers["Location"] == "/"


def test_login_keeps_tokens_on_server(tmp_path, monkeypatch):
    async def t(c, ha, s):
        await login(c)
        jar = "".join(x.value for x in c.cookie_jar)
        disk = (tmp_path / "sessions.json").read_text()
        for secret in ("geheim-access", "geheim-refresh"):
            assert secret not in jar and secret not in disk
        assert jar not in disk
        async with c.get(BASE + "/x/me") as r:
            assert (await r.json())["in"] is True
    run(t, tmp_path, monkeypatch)


@pytest.mark.parametrize("state", ["", "falsch"])
def test_callback_needs_state(tmp_path, monkeypatch, state):
    async def t(c, ha, s):
        async with c.get(BASE + "/auth/callback", params={"code": "gut", "state": state}, allow_redirects=False) as r:
            assert "anmeldung" in r.headers["Location"]
        async with c.get(BASE + "/x/me") as r:
            assert (await r.json())["in"] is False
    run(t, tmp_path, monkeypatch)


def test_nothing_without_login(tmp_path, monkeypatch):
    async def t(c, ha, s):
        for p in (APP, "/api/states", "/lovelace", "/api/hassio/addons/x/icon", "/x/suggest?q=a", "/x/bg/" + "0" * 32 + ".jpg"):
            async with c.get(BASE + p) as r:
                assert r.status in (401, 404), p
        assert not ha.seen
        async with c.get(BASE + "/") as r:
            assert r.status == 200 and "frame-ancestors 'self'" in r.headers["Content-Security-Policy"]
        for p in ("/../server.py", "/%2e%2e/server.py", "/..%2f..%2fserver.py"):
            async with c.get(aiohttp.client.URL(BASE + p, encoded=True)) as r:
                assert r.status == 404
    run(t, tmp_path, monkeypatch)


def test_foreign_sites_are_rejected(tmp_path, monkeypatch):
    async def t(c, ha, s):
        await login(c)
        for h in ({}, {"Origin": "https://boese.example.com"}, {"Sec-Fetch-Site": "cross-site"}):
            for p in (APP + "api/fm/delete", "/api/services/light/turn_on", "/auth/logout"):
                async with c.post(BASE + p, headers=h) as r:
                    assert r.status == 403
            for p in ("/x/ws", "/api/websocket", APP + "ws"):
                with pytest.raises(aiohttp.WSServerHandshakeError) as e:
                    await c.ws_connect(BASE + p, headers=h)
                assert e.value.status == 403
        assert not ha.seen
    run(t, tmp_path, monkeypatch)


def test_ingress_passes_body_and_strips_headers(tmp_path, monkeypatch):
    async def t(c, ha, s):
        await login(c)
        big = b"x" * 20_000_000
        async with c.post(BASE + APP + "api/x?a=%C3%A4", data=big, headers={"Origin": BASE, "X-Forwarded-For": "1.2.3.4", "X-Remote-User-Id": "admin", "X-PVM": "1"}) as r:
            assert r.status == 200 and r.headers["X-Echo"] == "1"
        m, p, h, body = ha.seen[-1]
        assert (m, p, len(body)) == ("POST", APP + "api/x", len(big))
        assert h["X-PVM"] == "1" and h["Cookie"] == "ingress_session=s1"
        assert not {"X-Forwarded-For", "X-Remote-User-Id", "Authorization"} & set(h)
        async with c.get(BASE + APP, headers={"Range": "bytes=2-4"}) as r:
            assert r.status == 206 and await r.read() == b"234"
        next(iter(s.sessions.live.values()))["ingress"] = "alt"      # abgelaufen: wird einmal erneuert
        async with c.get(BASE + APP) as r:
            assert r.status == 200
    run(t, tmp_path, monkeypatch)


def test_sidebar_gets_access_from_server(tmp_path, monkeypatch):
    async def t(c, ha, s):
        await login(c)
        async with c.get(BASE + "/api/config", headers={"Authorization": "Bearer start"}) as r:
            assert r.status == 200
        assert ha.seen[-1][2]["Authorization"] == "Bearer geheim-access" and "Cookie" not in ha.seen[-1][2]
        async with c.get(BASE + "/frontend_latest/app.js") as r:
            assert r.status == 200
        assert "Authorization" not in ha.seen[-1][2]
        for p in ("/auth/token", "/service_worker.js", "/sw-modern.js", "/api/hassio/supervisor/info"):
            async with c.get(BASE + p) as r:
                assert r.status == 404, p
        w = await c.ws_connect(BASE + "/api/websocket", headers={"Origin": BASE})
        assert (await w.receive_json())["type"] == "auth_required"
        await w.send_json({"type": "auth", "access_token": "start"})
        assert (await w.receive_json())["type"] == "auth_ok"
        await w.send_json({"id": 1, "type": "ping"})
        assert (await w.receive_json())["success"]
        await w.close()
    run(t, tmp_path, monkeypatch)


def test_logout_and_withdrawn_access(tmp_path, monkeypatch):
    async def t(c, ha, s):
        await login(c)
        async with c.post(BASE + "/auth/logout", headers={"Origin": BASE}) as r:
            assert r.status == 200
        assert ha.revoked == ["geheim-refresh"] and not s.sessions.all
        await login(c)
        ha.valid = False
        async with c.get(BASE + "/api/config") as r:
            assert r.status == 401
        assert not s.sessions.all
    run(t, tmp_path, monkeypatch)


@pytest.mark.parametrize("info,want", [
    ({"port": 80, "ssl": False}, "http://homeassistant:80"),
    ({"port": 8123, "ssl": True}, "https://ha.example.com"),
    (None, "http://homeassistant:8123"),
])
def test_interne_adresse(info, want, tmp_path, monkeypatch):
    async def go():
        async def core(r):
            return web.json_response({"data": info}) if info else web.Response(status=403)
        a = web.Application()
        a.router.add_get("/core/info", core)
        r = web.AppRunner(a)
        await r.setup()
        await web.TCPSite(r, "127.0.0.1", 18124).start()
        (tmp_path / "options.json").write_text(json.dumps({"public_url": BASE, "ha_url": "https://ha.example.com"}))
        monkeypatch.setattr(server, "DATA", tmp_path)
        monkeypatch.setattr(server, "SUPERVISOR", "http://127.0.0.1:18124")
        s = server.Start()
        async with aiohttp.ClientSession() as s.http:
            assert await s.find_ha() == want
        await r.cleanup()
    asyncio.run(go())


def test_fotosuche(tmp_path, monkeypatch):
    """Nur Querformat in guter Auflösung, nur erlaubte Bildquellen."""
    async def go():
        def page(i, w, h):
            t = f"https://thumb.wikimedia.org/a/500px-{i}.jpg"
            return {"pageid": i, "index": i, "title": f"File:Berg {i}.jpg", "imageinfo": [{"width": w, "height": h, "mime": "image/jpeg", "thumburl": t,
                    "url": f"https://upload.wikimedia.org/a/{i}.jpg", "extmetadata": {"Artist": {"value": "<a href='x'>Max &amp; Anna</a>"}, "LicenseShortName": {"value": "CC BY 4.0"}}}]}
        asked = []

        async def api(r):
            asked.append(r.query["gsrsearch"])
            return web.json_response({"error": {}} if len(asked) == 1 else {"query": {"pages": {str(x["pageid"]): x for x in (page(1, 6000, 4000), page(2, 2000, 3000), page(3, 3000, 2000))}}})
        a = web.Application()
        a.router.add_get("/api", api)
        r = web.AppRunner(a)
        await r.setup()
        await web.TCPSite(r, "127.0.0.1", 18125).start()
        monkeypatch.setattr(server, "DATA", tmp_path)
        monkeypatch.setattr(server, "COMMONS", "http://127.0.0.1:18125/api")
        s = server.Start()
        monkeypatch.setattr(s, "session", lambda _: {})
        async with aiohttp.ClientSession() as s.http:
            class Q:
                query = {"q": 'berge" incategory:x'}
            got = json.loads((await s.photos(Q)).body)
            assert [x["t"] for x in got] == ["Berg 1", "Berg 3"]
            assert got[0]["by"] == "Max & Anna" and got[0]["full"].endswith("/3840px-1.jpg") and got[1]["full"].endswith("/a/3.jpg")
            assert '"' not in asked[0].split("incategory")[0]
            n = len(asked)
            assert json.loads((await s.photos(Q)).body) == got and len(asked) == n   # gespeichert, keine neue Anfrage
            for f in (tmp_path / "photolists").glob("*.json"):
                os.utime(f, (0, 0))
            monkeypatch.setattr(server, "COMMONS", "http://127.0.0.1:9/api")

            async def sofort(_):
                pass
            monkeypatch.setattr(server.asyncio, "sleep", sofort)
            assert json.loads((await s.photos(Q)).body) == got   # Suche nicht erreichbar: letzte Treffer
            Q.query = {"q": "neu"}
            with pytest.raises(ValueError):
                await s.photos(Q)
            js = (server.WEB / "js" / "settings.js").read_text()
            assert all(f'"{t}"]' in js for t in server.PHOTO_TOPICS)
            for bad in ("http://upload.wikimedia.org/a.jpg", "https://example.com/a.jpg", "https://upload.wikimedia.org:8123/a.jpg", "https://upload.wikimedia.org@example.com/a.jpg"):
                with pytest.raises(ValueError):
                    await s.fetch_photo(bad, 100)
        await r.cleanup()
    asyncio.run(go())


def test_einbetten_umleitung(tmp_path, monkeypatch):
    """Eine Umleitung zur Anmeldung eines anderen Dienstes darf die Seite nicht sperren."""
    async def go():
        a = web.Application()

        async def fremd(r):
            assert r.headers["Sec-Fetch-Dest"] == "iframe"
            return web.Response(status=303, headers={"Location": "http://localhost:18126/anmeldung"})

        async def weiter(r):
            return web.Response(status=302, headers={"Location": "/ziel"})

        async def ziel(r):
            return web.Response(text="ja", headers={"X-Frame-Options": "DENY"})
        for p, h in (("/fremd", fremd), ("/weiter", weiter), ("/ziel", ziel), ("/anmeldung", ziel)):
            a.router.add_get(p, h)
        r = web.AppRunner(a)
        await r.setup()
        await web.TCPSite(r, None, 18126).start()
        monkeypatch.setattr(server, "DATA", tmp_path)
        s = server.Start()
        monkeypatch.setattr(s, "session", lambda _: {})
        async with aiohttp.ClientSession() as s.http:
            async def ask(p):
                class Q:
                    query = {"u": "http://127.0.0.1:18126" + p}
                return json.loads((await s.framable(Q)).body)
            assert await ask("/fremd") == {"ok": True, "frame": True}
            assert await ask("/weiter") == {"ok": True, "frame": False}
        await r.cleanup()
    asyncio.run(go())


def test_vorschlaege():
    raw = json.dumps(["beispiel", ["beispiel wort", "https://www.example.com/", "beispiel satz", "javascript:alert(1)"], ["", "Beispielseite", "", ""], [],
                      {"google:suggesttype": ["QUERY", "NAVIGATION", "QUERY", "NAVIGATION"], "google:suggestrelevance": [1250, 1400, 600, 500], "google:verbatimrelevance": 1300}])
    assert server.suggestions(raw) == {"s": ["beispiel wort", "beispiel satz"], "n": [{"u": "https://www.example.com/", "t": "Beispielseite", "top": True}]}
    for bad in ("", "[]", "{}", '["a"]', "null"):
        assert server.suggestions(bad) == {"s": [], "n": []}


def test_einbetten():
    """Welche Seiten in einem Fenster erscheinen dürfen."""
    from multidict import CIMultiDict as H
    f = server.may_frame
    assert f(H(), "start.example.com")
    assert not f(H({"X-Frame-Options": "DENY"}), "start.example.com")
    assert not f(H({"Content-Security-Policy": "default-src 'self'; frame-ancestors 'self'"}), "start.example.com")
    assert f(H({"Content-Security-Policy": "frame-ancestors https://*.example.com", "X-Frame-Options": "DENY"}), "start.example.com")
    assert not f(H({"Content-Security-Policy": "frame-ancestors https://*.example.com"}), "start.example.org")


def test_anmeldung_mit_passwort(tmp_path, monkeypatch):
    """Eigener Anmeldebildschirm: zweite Stufe, falsches Passwort und Bremse nach vier Fehlversuchen."""
    async def go():
        async def start(r):
            assert (await r.json())["client_id"] == BASE + "/"
            return web.json_response({"flow_id": "a" * 32})

        async def step(r):
            d = await r.json()
            if d.get("code") == "123456":
                return web.json_response({"type": "create_entry", "result": "gut"})
            if d.get("password") == "richtig":
                return web.json_response({"type": "form", "step_id": "mfa", "flow_id": "a" * 32, "errors": {}})
            return web.json_response({"type": "form", "step_id": "init", "errors": {"base": "invalid_auth"}})
        ha, a = FakeHa(), web.Application()
        a.router.add_post("/auth/login_flow", start)
        a.router.add_post("/auth/login_flow/{f}", step)
        a.router.add_post("/auth/token", ha.token)
        r = web.AppRunner(a)
        await r.setup()
        await web.TCPSite(r, "127.0.0.1", 18126).start()
        (tmp_path / "options.json").write_text(json.dumps({"public_url": BASE, "ha_url": "https://ha.example.com", "ha_internal_url": "http://127.0.0.1:18126"}))
        monkeypatch.setattr(server, "DATA", tmp_path)
        s = server.Start()

        def ask(ip="", **d):
            class Q:
                headers = {"CF-Connecting-IP": ip} if ip else {}

                async def json(self):
                    return d
            return s.password(Q())
        async with aiohttp.ClientSession() as s.http:
            one = await ask(user="max", password="richtig")
            assert json.loads(one.body) == {"flow": "a" * 32} and not one.cookies
            two = await ask(flow="a" * 32, code="123456")
            assert two.status == 200 and "rps" in two.cookies and b"geheim" not in two.body
            with pytest.raises(ValueError):
                await ask(flow="../token", code="1")
            assert [(await ask(user="max", password="falsch")).status for _ in range(5)] == [400] * 4 + [429]
            assert (await ask(user="max", password="richtig")).status == 429
            # Fehlversuche zu Hause und unterwegs sperren sich nicht gegenseitig, jede Adresse zählt für sich
            assert [(await ask("203.0.113.5", user="max", password="falsch")).status for _ in range(6)] == [400] * 5 + [429]
            assert (await ask("203.0.113.6", user="max", password="richtig")).status == 200
            assert s.origin("203.0.113.6") == {"X-Forwarded-For": "203.0.113.6"} and not s.origin("")
        await r.cleanup()
    asyncio.run(go())


def test_eine_version():
    """Server, App, Oberfläche und Zwischenspeicher tragen dieselbe Nummer."""
    root = Path(server.HERE).parent
    v = server.VERSION
    assert f'version: "{v}"' in (root / "config.yaml").read_text()
    assert f'VERSION = "{v}"' in (root / "app/web/js/core.js").read_text()
    assert f'"start-{v}"' in (root / "app/web/sw.js").read_text()


def test_google_zugang_nur_administrator(tmp_path, monkeypatch):
    """Den Zugang bei Google richtet nur ein Administrator ein, mit der Datei von Google und der richtigen Weiterleitung."""
    async def go():
        monkeypatch.setattr(server, "DATA", tmp_path)
        s = server.Start()
        s.o["base"] = "https://start.example.com"
        me = {"id": "u1", "is_admin": False}
        sess = {}
        monkeypatch.setattr(s, "session", lambda _: sess)

        async def ask(*_):
            return me
        monkeypatch.setattr(s, "ask", ask)

        async def save(d):
            class Q:
                async def json(self):
                    return d
            return await s.tube.save(Q())
        web1 = {"client_id": "123456789012-abc.apps.googleusercontent.com", "client_secret": "geheim-geheim", "redirect_uris": ["https://start.example.com/x/google/back"]}
        for d in ({"file": {"web": web1}}, {"key": "k" * 30}, {"id": web1["client_id"], "secret": "geheim-geheim"}):
            with pytest.raises(ValueError, match="Administrator"):
                await save(d)
        sess.clear()
        me["is_admin"] = True
        for bad in ({"installed": web1}, "x"):
            with pytest.raises(ValueError):
                await save({"file": bad})
        await save({"file": {"web": web1}})
        assert s.tube.setup() == {"id": web1["client_id"], "secret": "geheim-geheim", "lacks": ""}
        await save({"file": {"web": {**web1, "redirect_uris": ["https://andere.example.com/"]}}})   # gültig, die Adresse trägt man bei Google nach
        assert s.tube.setup()["lacks"] == web1["client_id"]
    asyncio.run(go())


def test_verlauf(tmp_path):
    """Verlaufsdatei von Chrome: Anhänge und Einmal-Links entfallen, Suchen werden Begriffe, Getipptes zählt am meisten."""
    import sqlite3
    import time

    import past
    now = time.time()
    f = tmp_path / "History"
    db = sqlite3.connect(f)
    db.execute("CREATE TABLE urls(id INTEGER PRIMARY KEY,url TEXT,title TEXT,visit_count INT,typed_count INT,last_visit_time INT,hidden INT)")
    at = lambda days: int((now - days * 86400 + 11644473600) * 1e6)  # noqa: E731
    for u, t, n, k, d, h in (("https://www.example.com/", "Beispiel", 40, 12, 1, 0), ("https://www.example.com/shop?session=geheim", "Shop", 5, 0, 2, 0),
                             ("https://alt.example.org/", "Alt", 50, 0, 400, 0), ("https://example.net/reset/abc?token=geheim", "Zurücksetzen", 1, 0, 1, 0),
                             ("https://www.google.com/search?q=lampen+garten&x=1", "Suche", 3, 0, 1, 0), ("chrome://settings", "", 9, 9, 1, 0),
                             ("https://max:pw@example.com/", "", 1, 0, 1, 0), ("https://versteckt.example.com/", "", 9, 0, 1, 1)):
        db.execute("INSERT INTO urls(url,title,visit_count,typed_count,last_visit_time,hidden) VALUES(?,?,?,?,?,?)", (u, t, n, k, at(d), h))
    db.commit()
    db.close()
    d = {"u": {}, "q": {}, "s": {}}
    assert past.merge(d, past.rows_of(str(f)), now) == 4
    assert set(d["u"]) == {"example.com", "example.com/shop", "alt.example.org", "example.net"}
    assert "geheim" not in json.dumps(d) and d["q"]["lampen garten"][1] == 3
    s = {k: past.score(*e[2:], now) for k, e in d["u"].items()}
    assert s["example.com"] > s["alt.example.org"]
    (tmp_path / "x").write_text("nichts")
    with pytest.raises(ValueError):
        list(past.rows_of(str(tmp_path / "x")))
    (tmp_path / "t").write_text(json.dumps({"Browser History": [{"title": "T", "url": "http://nas:8080/x", "time_usec": 1, "page_transition": "TYPED"}]}))
    assert past.merge(d, past.rows_of(str(tmp_path / "t")), now) == 1 and d["u"]["nas:8080/x"][0] == "http://nas:8080/x"


def test_karte_fahrten():
    import karte
    a = [[13.0 + i * .001, 52.0, 1000 + i * 60] for i in range(10)]
    seg, km = karte.lines(a + [[14.0, 52.0, 1700], [14.0, 52.001, 9000], [14.0, 52.003, 9060]])
    assert [len(s) for s in seg] == [10, 2] and .5 < km < 1.2   # Sprung und lange Pause trennen
    ok = karte.SRC["ofm"][1].fullmatch
    assert ok("planet/20260101_001001_pt/3/4/2.pbf") and ok("fonts/Noto Sans Regular/0-255.pbf") and ok("sprites/ofm_f384/ofm@2x.png")
    assert not ok("../x") and not ok("admin/x") and not karte.SRC["sat"][1].fullmatch("1/2/3.php")


def test_karte_dienste():
    import dienste as d
    he, by, us = d.LUFT["he"], d.LUFT["by"], d.LUFT["us"]

    def tile(lon, lat, z):
        import math
        n = 2 ** z
        return z, int((lon + 180) / 360 * n), int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    assert d.cover(by, *tile(11.5, 48.9, 15)) == 2 and not d.cover(he, *tile(11.5, 48.9, 15))
    assert "FORMAT=image/jpeg" in d.luft_url(by, *tile(11.5, 48.9, 15), False) and "{" not in d.luft_url(us, 5, 3, 4, False)
    z, x, y = tile(11.5, 48.9, 15)
    a, b, c, e = d.tile_box(z, x, y)
    assert a < 11.5 < c and b < 48.9 < e
    assert d.unpack("_p~iF~ps|U_ulLnnqC_mqNvxq`@", 5) == [[-120.2, 38.5], [-120.95, 40.7], [-126.453, 43.252]]
    t = d.trip({"duration": 60, "legs": [{"mode": "WALK", "duration": 20}, {"mode": "BUS", "duration": 900, "displayName": "42", "routeColor": "zz"}]})
    assert len(t["legs"]) == 1 and t["legs"][0]["n"] == "42" and t["legs"][0]["c"] == ""


def test_google_bleibt_frei(tmp_path):
    import karte
    import dienste as d
    k = karte.Karte(None, tmp_path / "karte")
    assert d.GOOGLE_DAY * 32 < 100000
    g = k.gcount()
    assert g["n"] == 0
    g["n"] = 500
    k.write("google.json", g)
    neu = karte.Karte(None, tmp_path / "karte")   # Neustart: der Zähler bleibt
    assert neu.gcount()["n"] == 510
    neu.g["day"] = "2000-01-01"
    assert neu.gcount()["n"] == 0


def test_eingebettetes_dashboard_laedt_nur_seine_karten():
    from sparsam import Sparsam

    class Start:
        http, o = None, {"intern": ""}

        async def ask(self, s, command):
            return {"views": [{"cards": [{"type": "custom:uhr-card"}]}]} if command["url_path"] == "flur" else {"strategy": {"type": "x"}}

    async def go():
        x, s = Sparsam(Start()), {}
        res = [{"url": u} for u in ("/a.js", "/b.js", "/c.js")]
        x.words = {"/a.js": frozenset({b"uhr-card"}), "/b.js": frozenset({b"karten-card"}), "/c.js": None}
        x.want(s, "/flur/oben")
        assert [r["url"] for r in await x.pick(s["karten"], res)] == ["/a.js", "/c.js"]
        x.want(s, "/auto/0")   # selbst erzeugtes Dashboard: nichts weglassen
        assert await x.pick(s["karten"], res) == res
        assert await x.pick(None, res) == res
    asyncio.run(go())


def test_mail_ohne_skripte_und_mit_sicheren_antworten():
    import mail
    s = mail.clean('<p onclick="x()">Hallo</p><script>böse()</script><a href="javascript:x()">a</a><meta http-equiv="refresh" content="0"><iframe src="https://example.com"></iframe><img src="https://example.com/b.png" onerror=x()>')
    assert "Hallo" in s and "https://example.com/b.png" in s
    assert not any(x in s for x in ("böse", "onclick", "onerror", "javascript", "<meta", "<iframe"))
    assert mail.text_of({"mimeType": "multipart/mixed", "parts": [{"mimeType": "text/plain", "filename": "notiz.txt", "body": {"data": "eA"}}, {"mimeType": "text/plain", "body": {"data": "SGFsbG8"}}]}, "text/plain") == "Hallo"


def test_logins_survive_reinstall(tmp_path, monkeypatch):
    """Zugänge liegen im Konto, kommen auf einem leeren Gerät zurück, und ein Abmelden gilt überall."""
    konto = {}

    def device(name, step):
        async def t(c, ha, s):
            ha.konto = konto
            await login(c)
            async with c.get(BASE + "/x/me") as r:
                assert (await r.json())["in"]
            await step(s, next(iter(s.sessions.live.values())))
        d = tmp_path / name
        d.mkdir(exist_ok=True)
        run(t, d, monkeypatch)

    def stored():
        return konto["raidpool_start_zugaenge"]["d"]

    async def enter(s, x):
        u = await s.tube.user(x)
        assert not u.get("refresh")
        u.update(refresh="r1", name="Max", mail=True, hist=[1])
        s.tube.keep(u)
        s.tube.write("app.json", {"id": "app", "secret": "geheim", "key": "yt"})
        s.karte.write("app.json", {"tomtom": "tt1", "tt": 2, "url": "http://192.168.1.5"})
        s.karte.write(u["k"] + ".json", {"key": "daw"})
        await s.tresor.sync(x)
        assert set(stored()) == {"google", "google_app", "youtube", "dawarich", "karte_tomtom", "karte_url"} and "hist" not in stored()["google"]

    async def fresh(s, x):
        u = await s.tube.user(x)
        assert u["refresh"] == "r1" and u["mail"] and s.tube.setup() == {"id": "app", "secret": "geheim", "key": "yt"}
        assert s.karte.read("app.json") == {"tomtom": "tt1", "tt": 2, "url": "http://192.168.1.5"} and s.karte.read(u["k"] + ".json") == {"key": "daw"}
        u.pop("refresh")
        s.tube.keep(u)
        s.karte.write("app.json", {"tomtom": "tt2", "tt": 1})
        await s.tresor.sync(x)
        assert "google" not in stored() and "karte_url" not in stored() and stored()["karte_tomtom"]["v"] == "tt2"

    async def back(s, x):
        u = await s.tube.user(x)
        assert not u.get("refresh") and u["hist"] == [1] and s.karte.read("app.json") == {"tomtom": "tt2", "tt": 1} and s.tube.setup()["id"] == "app"
    device("server", enter)
    device("laptop", fresh)
    device("server", back)


def test_logins_can_stay_local(tmp_path, monkeypatch):
    async def t(c, ha, s):
        await login(c)
        s.o["keep"] = False
        async with c.get(BASE + "/x/me"):
            assert not ha.konto
    run(t, tmp_path, monkeypatch)
