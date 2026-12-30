"""Plex für eigene Oberflächen: Kurzfassung, geprüfte Bildadressen, Filter und Aktionen (neutrale Testdaten).

    python3 raidpool/tests/test_plexview.py
"""
import os, sys, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "rootfs", "opt", "nas"))
from nas import plexview as P

def bad(fn, *a):
    try: fn(*a)
    except ValueError: return True
    return False

assert P.image_key("i:/library/metadata/3/thumb/17") == "/library/metadata/3/thumb/17"
for k in ("i:/library/metadata/../../x", "i:http://example.com/a.jpg", "i:/:/prefs", "i:https://example.com/a.jpg", "i:/library/metadata/1/thumb/1?X-Plex-Token=x\n"):
    assert bad(P.image_key, k) or "?" in k, k

import tempfile, types
from nas import plexuser as U
from nas.fileman import REQ
FM = types.SimpleNamespace(is_admin=lambda: None if not getattr(REQ, "user", None) else REQ.user == "u1", limited=lambda: getattr(REQ, "user", None) in ("u2", "u3"))
tmpf = os.path.join(tempfile.mkdtemp(), "users.json"); P.PlexUsers = lambda lib: U.PlexUsers(lib, tmpf)
from nas import plexpeople as W
P.PlexPeople = lambda view: W.PlexPeople(view, os.path.dirname(tmpf))

class Lib:
    app = types.SimpleNamespace(fm=FM, settings=types.SimpleNamespace(data={}, lock=threading.RLock(), save=lambda: None))
    lock, movies, episodes, calls = threading.Lock(), {"5": {"seen": False}}, {}, []
    def enabled(self): return True
    def to_pool(self, f): return ("p1", "Filme/a.mkv") if f == "/data/a.mkv" else None
    def _get(self, e, timeout=0, raw=False, token=None, **p):
        self.calls.append((e, p))
        if e == "/library/sections": return {"MediaContainer": {"Directory": [{"key": "1", "type": "movie", "title": "Filme"}, {"key": "9", "type": "photo", "title": "Bilder"}]}}
        if e.endswith("/all"): return {"MediaContainer": {"totalSize": 1, "Metadata": [{"ratingKey": "5", "type": "movie", "title": "Beispiel", "viewCount": 1, "duration": 60000}]}}
        if e == "/library/metadata/5": return {"MediaContainer": {"Metadata": [{"ratingKey": "5", "type": "movie", "title": "Beispiel", "Media": [{"videoResolution": "4k", "Part": [{"file": "/data/a.mkv", "size": 1}, {"file": "/fremd/b.mkv"}]}],
                                                                                  "Rating": [{"image": "imdb://image.rating", "value": 7.5, "type": "audience"}]}]}}
        return {"MediaContainer": {}}
lib = Lib(); v = P.PlexView(lib); g = lambda **k: lambda n, d=None: k.get(n, d)
assert [s["k"] for s in v.sections()] == ["1"]
r = v.query("browse", g(sec="1", sort="year:desc; drop", genre="3", studio="<x>", left="1"))
p = lib.calls[-1][1]
assert r["total"] == 1 and r["items"][0]["seen"] and p["sort"] == "titleSort" and p["genre"] == "3" and "studio" not in p and p["unwatched"] == 1
d = v.query("item", g(rk="5"))
assert d["media"][0]["parts"][0]["root"] == "pool:p1" and d["media"][0]["parts"][1]["path"] == "" and ("IMDb", "7.5") in d["marks"]
assert bad(v.query, "item", g(rk="5/../../:/prefs")) and bad(v.query, "browse", g(sec="9")) and bad(v.query, "quatsch", g()) and bad(v.act, {"rk": "5", "do": "löschen"})
v.act({"rk": "5", "do": "seen"}); assert lib.movies["5"]["seen"] and lib.calls[-1][0] == "/:/scrobble"
print("ok")

# ---------- Bearbeiten (plexedit.py)
import base64
import urllib.parse
from nas import plexedit as D
class Edit(Lib):
    sent, calls = [], []
    m = {"ratingKey": "5", "type": "movie", "title": "Beispiel", "librarySectionID": 1, "Genre": [{"tag": "Krimi, alt"}, {"tag": "Drama"}], "Field": [{"name": "title", "locked": True}],
         "Preferences": {"Setting": [{"id": "useOriginalTitle", "type": "int", "value": "-1", "enumValues": "-1:Standard|1:Ja"}]}}
    def send(self, method, endpoint, data=None, token=None, **p): self.sent.append((method, endpoint, data, p)); return {"MediaContainer": {"Metadata": [{"ratingKey": "77"}]}}
    def _get(self, e, timeout=0, raw=False, token=None, **p):
        if e == "/identity": return {"MediaContainer": {"machineIdentifier": "abc123def"}}
        if e == "/library/metadata/5": return {"MediaContainer": {"Metadata": [self.m]}}
        if e == "/library/metadata/9": return {"MediaContainer": {"Metadata": [{"ratingKey": "9", "type": "collection", "title": "Reihe", "librarySectionID": 1}]}}
        if e.endswith("/posters"): return {"MediaContainer": {"Metadata": [{"ratingKey": "metadata://posters/a", "thumb": "/library/metadata/5/thumb/1", "selected": True}]}}
        return super()._get(e, timeout, raw, token, **p)
lib = Edit(); v = P.PlexView(lib)
assert bad(v.act, {"do": "save", "rk": "5", "fields": {"title": "X"}}) and bad(v.query, "edit", g(rk="5")) and not lib.sent   # nur Administratoren
f = v.query("edit", g(rk="5"), True)
assert next(x for x in f["fields"] if x["k"] == "title")["lock"] and f["prefs"][0]["vals"] == [["-1", "Standard"], ["1", "Ja"]]
v.act({"do": "save", "rk": "5", "fields": {"title": " Neu ", "summary": ""}, "tags": {"genre": ["Drama", "Familie"]}, "prefs": {"useOriginalTitle": "1"}, "locks": {"studio": True}}, True)
(m1, e1, _, p1), (m2, e2, _, p2) = lib.sent
assert (m1, e1) == ("PUT", "/library/sections/1/all") and p1["type"] == 1 and p1["title.value"] == "Neu" and p1["summary.value"] == "" and p1["studio.locked"] == 1
assert p1["genre[0].tag.tag"] == "Drama" and p1["genre[1].tag.tag"] == "Familie" and p1["genre[].tag.tag-"] == "Krimi%2C%20alt" and (e2, p2) == ("/library/metadata/5/prefs", {"useOriginalTitle": "1"})
for b in ({"fields": {"title": " "}}, {"fields": {"guid": "x"}}, {"fields": {"originallyAvailableAt": "gestern"}}, {"tags": {"role": ["x"]}}, {"prefs": {"useOriginalTitle": "7"}}, {"prefs": {"x": "1"}}, {"locks": {"id": 1}}):
    n = len(lib.sent); assert bad(v.act, {"do": "save", "rk": "5", **b}, True) and len(lib.sent) == n, b
assert v.act({"do": "add", "to": "set", "sec": "1", "t": "Reihe", "rks": ["5", "6", "5"]}, True)["rk"] == "77" and lib.sent[-1][3]["uri"].endswith("/library/metadata/5,6")
n = len(lib.sent)
assert bad(v.act, {"do": "drop", "rk": "5"}, True) and bad(v.act, {"do": "add", "to": "set", "rk": "9", "rks": ["5/../9"]}, True) and bad(v.act, {"do": "art", "rk": "5", "what": "poster", "id": "metadata://fremd"}, True) and len(lib.sent) == n   # Filme löscht das nie
for u in ("file:///etc/passwd", "http://max:geheim@example.com/a.jpg", "https://example.com/a b.jpg", ""):
    assert bad(v.act, {"do": "art", "rk": "5", "what": "poster", "url": u}, True), u
assert bad(D.picture, base64.b64encode(b"<svg>").decode()) and bad(D.picture, "kein base64!") and D.picture(base64.b64encode(b"\x89PNG\r\n\x1a\n12").decode()).startswith(b"\x89PNG")
v.act({"do": "drop", "rk": "9"}, True); assert lib.sent[-1][:2] == ("DELETE", "/library/collections/9")
assert bad(v.act, {"do": "query", "rk": "5"}, True) and bad(v.act, {"do": "__init__"}, True)
X = "i:https://images.plex.tv/photo?height=336&width=225&minSize=1&upscale=1&url="
q = lambda u: X + urllib.parse.quote(u, safe="")
assert P.image_key(q("https://image.tmdb.org/t/p/original/a1.jpg")).endswith("url=https%3A%2F%2Fimage.tmdb.org%2Ft%2Fp%2Foriginal%2Fa1.jpg")
for u in ("http://192.168.1.10/a.jpg", "https://example.com/a.jpg", "https://image.tmdb.org/../a.jpg", "https://image.tmdb.org/a.jpg?x=1", "file:///etc/passwd", ""):
    assert bad(P.image_key, q(u)), u
assert bad(P.image_key, q("https://image.tmdb.org/a.jpg").replace("225", "225x"))
print("ok bearbeiten")

# ---------- Plex-Konto je Benutzer (plexuser.py)
import json, stat
U.PlexUsers.people.__globals__["config"].DEV = True   # Testbenutzer u1 (Administrator), u2, u3
class Home(Edit):
    used, tv, waiting = [], [], True
    def cfg(self): return {"url": "http://192.168.1.10:32400", "token": "server"}
    def _get(self, e, timeout=0, raw=False, token=None, **p):
        self.used.append((e, token))
        if token == "alt": raise ValueError("Plex antwortet mit Fehler 401: ")
        if token == "anna" and e == "/library/metadata/5": return {"MediaContainer": {}}   # für Anna nicht freigegeben
        if e == "/library/metadata/6": return {"MediaContainer": {"Metadata": [{"ratingKey": "6", "type": "movie", "title": "Gemeinsam", "Media": [{"Part": [{"file": "/data/a.mkv"}]}]}]}}
        return super()._get(e, timeout, raw, token, **p)
    def send(self, method, endpoint, data=None, token=None, **p): self.used.append((endpoint, token)); return super().send(method, endpoint, data, token, **p)
    def _http(self, url, head, timeout=0, raw=False, method="GET", body=None):
        path, t = url.replace("https://plex.tv", "").split("?")[0], head.get("X-Plex-Token"); self.tv.append((method, path, t))
        if path == "/api/v2/pins": r = {"id": 12, "code": "abcd"}
        elif path == "/api/v2/pins/12": r = {"authToken": None if self.waiting else "konto-anna"}
        elif path == "/api/v2/resources": r = [{"clientIdentifier": "fremd", "accessToken": "x"}] + ([{"clientIdentifier": "abc123def", "accessToken": {"konto-anna": "anna", "server": "server"}[t], "owned": t == "server"}] if t != "konto-fremd" else [])
        elif path == "/api/v2/user": r = {"title": "Anna"}
        elif path == "/api/home/users": return b'<MediaContainer><User id="1" title="Max" admin="1" protected="0"/><User id="2" title="Anna" admin="0" protected="1"/></MediaContainer>', "x"
        elif path == "/api/home/users/2/switch":
            if "pin=1234" not in url: raise ValueError("Plex antwortet mit Fehler 401: ")
            return b'<user authenticationToken="konto-anna"/>', "x"
        return json.dumps(r).encode(), "x"
lib = Home(); v = lib.view = P.PlexView(lib); link = lambda **k: v.act({"do": "link", "link": k}, FM.is_admin() is True)
REQ.user = "u2"
assert v.query("home", g())["link"]["linked"] is False and bad(v.query, "browse", g(sec="1")) and bad(v.query, "item", g(rk="5")) and bad(v.act, {"do": "seen", "rk": "5"}) and not lib.used   # ohne Konto nichts
assert bad(lambda: link(do="own")) and bad(lambda: link(do="assign", user="u2", home="1")) and bad(v.query, "people", g()) and bad(lambda: link(do="poll"))
c = link(do="start"); assert c["url"].endswith("pin=abcd") and c["code"] == "abcd" and c["qr"].startswith("<svg") and link(do="start") == c and link(do="poll") == {"wait": True}
lib.waiting = False; assert link(do="poll")["name"] == "Anna" and v.users.token() == "anna"
assert stat.S_IMODE(os.stat(tmpf).st_mode) == 0o600 and "konto-anna" not in open(tmpf).read()
h = v.query("home", g()); assert h["edit"] is False and h["me"]["name"] == "Anna" and "anna" not in json.dumps(h)
assert all(t == "anna" for e, t in lib.used if e != "/identity")
assert bad(v.query, "item", g(rk="5")) and bad(v.file, "5/0") and v.file("6/0") == ("p1", "Filme/a.mkv") and bad(v.file, "6/1") and bad(v.file, "6")
assert v.query("item", g(rk="6"))["media"][0]["parts"][0]["root"] == "plexitem"
lib.used.clear(); v.query("leaves", g(rk="6", kind="movie")); v.act({"do": "seen", "rk": "6"}); assert {t for _, t in lib.used} == {"anna"}
assert bad(v.act, {"do": "save", "rk": "6", "fields": {"title": "X"}}) and bad(v.query, "edit", g(rk="6"))
REQ.user = "u3"; assert bad(v.query, "browse", g(sec="1")) and v.query("me", g())["linked"] is False
REQ.user = "u1"; assert v.query("home", g())["link"]["admin"] and v.query("browse", g(sec="1"))["total"] == 1 and v.users.token() is None
assert v.query("people", g(), True)["home"][1] == {"id": "2", "name": "Anna", "pin": True, "own": False}
assert bad(lambda: link(do="assign", user="u3", home="2")) and bad(lambda: link(do="assign", user="u3", home="2", pin="9999")) and bad(lambda: link(do="assign", user="weg", home="2", pin="1234"))
assert link(do="assign", user="u3", home="2", pin="1234")["name"] == "Anna"
link(do="own"); n = v.query("home", g(hide="1")); assert n["me"]["own"] and n["sections"] and not any(r.get("sec") == "1" for r in n["rows"])
REQ.user = "u3"; assert v.users.token() == "anna"; link(do="leave"); assert bad(v.users.token)
v.users.data["users"]["u3"] = {"token": "alt", "name": "Alt"}
try: v.query("browse", g(sec="1")); assert 0
except ValueError as e: assert "neu" in str(e)
try: v.users._keep("u3", "konto-fremd"); assert 0
except ValueError as e: assert "keinen Zugriff" in str(e)
REQ.user = "u1"; v.users.data["users"]["u1"] = {"token": "anna", "name": "Anna"}; lib.used.clear()   # Administrator mit eigenem Plex-Konto
v.act({"do": "add", "to": "set", "sec": "1", "t": "Reihe", "rks": ["6"]}, True); assert ("/library/collections", None) in lib.used
v.act({"do": "add", "to": "list", "sec": "1", "t": "Meine", "rks": ["6"]}, True); assert ("/playlists", "anna") in lib.used
print("ok konten")

# ---------- Personen, fehlende Titel, IMDb (plexpeople.py)
import gzip, io, time
K, C1, C2 = "a" * 24, "b" * 24, "c" * 24
class Cloud(Home):
    def _http(self, url, head, timeout=0, raw=False, method="GET", body=None):
        if "provider.plex.tv" not in url: return super()._http(url, head, timeout, raw, method, body)
        assert head["X-Plex-Token"] == "server"
        path = urllib.parse.urlsplit(url).path
        film = lambda c, t, y: {"ratingKey": c, "key": "/library/metadata/" + c, "type": "movie", "title": t, "year": y, "thumb": "https://metadata-static.plex.tv/a.jpg"}
        if path == f"/library/people/{K}": return {"MediaContainer": {"Metadata": [{"title": "Anna Beispiel", "summary": "Lebenslauf", "birthDate": "1970-05-01"}]}}
        if path.endswith("/credits"): return {"MediaContainer": {"CreditGroup": [{"type": "actor", "title": "Actor", "Credit": [{"role": "Kapitän", "Metadata": film(C1, "Vorhanden", 2001)}, {"role": "Lotse", "Metadata": film(C2, "Fehlt", 2020)}, {"role": "doppelt", "Metadata": film(C2, "Fehlt", 2020)}, {"kaputt": 1}]}]}}
        if path == f"/library/metadata/{C2}": return {"MediaContainer": {"Metadata": [{**film(C2, "Fehlt", 2020), "summary": "Inhalt", "Guid": [{"id": "imdb://tt0012345"}], "Role": [{"tag": "Max", "tagKey": K}]}]}}
        raise ValueError("Plex antwortet mit Fehler 404: ")
    def _get(self, e, timeout=0, raw=False, token=None, **p):
        if e == "/library/sections/1/all" and token is None: return {"MediaContainer": {"Metadata": [{"ratingKey": "5", "type": "movie", "title": "Vorhanden", "guid": "plex://movie/" + C1, "viewCount": 1}]}}
        if e == "/library/sections/1/all": return {"MediaContainer": {}}
        return super()._get(e, timeout, raw, token, **p)
lib = Cloud(); v = lib.view = P.PlexView(lib); REQ.user = "u1"; v.users.data["users"] = {"u1": {"own": True, "name": "Max"}, "u2": {"token": "anna", "name": "Anna"}}
x = v.query("person", g(key=K)); i = x["groups"][0]["items"]
assert x["t"] == "Anna Beispiel" and x["born"] == "1970-05-01" and x["groups"][0]["t"] == "Schauspiel" and [(a["t"], a.get("rk"), a.get("cid")) for a in i] == [("Fehlt", None, C2), ("Vorhanden", "5", None)]
REQ.user = "u2"; assert all("rk" not in a for a in v.query("person", g(key=K))["groups"][0]["items"])   # was da ist, entscheidet das eigene Konto
REQ.user = "u3"; assert bad(v.query, "person", g(key=K)) and bad(v.act, {"do": "imdb", "on": True})
REQ.user = "u1"; assert bad(v.query, "person", g(key="../x")) and bad(v.query, "title", g(cid="1")) and v.query("title", g(cid=C2))["imdb"] == {"id": "tt0012345"}
data = gzip.compress("tconst\taverageRating\tnumVotes\n".encode() + b"".join(b"tt%07d\t7.4\t%d\n" % (n, n) for n in range(1, 13000)))
W.urllib.request.urlopen = lambda r, timeout=0: io.BytesIO(data)
v.act({"do": "imdb", "on": True}, True)
for _ in range(100):
    if v.people.imdb_state()["since"]: break
    time.sleep(.05)
assert v.query("title", g(cid=C2))["imdb"] == {"id": "tt0012345", "note": 7.4, "votes": 12345}
v.act({"do": "imdb", "on": False}, True); assert v.people.imdb("tt0012345") == {"id": "tt0012345"}
# Anmeldung mit Passwort
import email.message
class Err(U.urllib.error.HTTPError):
    def __init__(self, code, why): super().__init__("x", code, "x", email.message.Message(), io.BytesIO(json.dumps({"errors": [{"code": why}]}).encode()))
def tv(req, timeout=0):
    f = dict(urllib.parse.parse_qsl(req.data.decode()))
    if f["password"] != "richtig": raise Err(401, 1001)
    if f.get("verificationCode") != "123456": raise Err(401, 1029)
    return io.BytesIO(b'{"authToken": "konto-anna"}')
U.urllib.request.urlopen = tv; REQ.user = "u3"
assert bad(lambda: link(do="password", name="", word="x")) and bad(lambda: link(do="password", name="anna", word="falsch"))
assert link(do="password", name="anna", word="richtig") == {"need": "code"} and bad(lambda: link(do="password", name="anna", word="richtig", code="1"))
assert link(do="password", name="anna", word="richtig", code="123 456")["name"] == "Anna" and v.users.token() == "anna" and "richtig" not in open(tmpf).read()
for _ in range(7): bad(lambda: link(do="password", name="anna", word="falsch"))
try: link(do="password", name="anna", word="richtig", code="123456"); assert 0
except ValueError as e: assert "Zu viele" in str(e)
print("ok personen und anmeldung")
