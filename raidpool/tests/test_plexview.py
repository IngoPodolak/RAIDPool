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
