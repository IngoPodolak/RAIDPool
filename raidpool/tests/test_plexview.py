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

class Lib:
    lock, movies, episodes, calls = threading.Lock(), {"5": {"seen": False}}, {}, []
    def enabled(self): return True
    def to_pool(self, f): return ("p1", "Filme/a.mkv") if f == "/data/a.mkv" else None
    def _get(self, e, timeout=0, raw=False, **p):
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
    def send(self, method, endpoint, data=None, **p): self.sent.append((method, endpoint, data, p)); return {"MediaContainer": {"Metadata": [{"ratingKey": "77"}]}}
    def _get(self, e, timeout=0, raw=False, **p):
        if e == "/identity": return {"MediaContainer": {"machineIdentifier": "abc123def"}}
        if e == "/library/metadata/5": return {"MediaContainer": {"Metadata": [self.m]}}
        if e == "/library/metadata/9": return {"MediaContainer": {"Metadata": [{"ratingKey": "9", "type": "collection", "title": "Reihe", "librarySectionID": 1}]}}
        if e.endswith("/posters"): return {"MediaContainer": {"Metadata": [{"ratingKey": "metadata://posters/a", "thumb": "/library/metadata/5/thumb/1", "selected": True}]}}
        return super()._get(e, timeout, raw, **p)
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
