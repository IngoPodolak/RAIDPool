"""Tests für „Sammlung sortieren“: Personen, Serien, Filme, Zu entscheiden (neutrale Testdaten).

    NAS_DEV=1 NAS_ROOT=/tmp/raidpool-samm python3 tests/test_sammlung.py
"""
import json
import os
import shutil
import sys
import threading
import time
import types

ROOT = os.environ.setdefault("NAS_ROOT", "/tmp/raidpool-samm")
os.environ["NAS_DEV"] = "1"
shutil.rmtree(ROOT, ignore_errors=True)
for d in ("data", "config", "mnt/nas/disks", "mnt/nas/pools"):
    os.makedirs(os.path.join(ROOT, d), exist_ok=True)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "rootfs", "opt", "nas"))

from nas.index import connect  # noqa: E402
from nas import sorter as S  # noqa: E402
from nas import collection as C  # noqa: E402

with open(S.LISTS_FILE, "w", encoding="utf-8") as _fh:
    json.dump({"release_marks": ["marke"], "release_words": ["marke"], "sites": ["SeiteA|sa", "SeiteB"]}, _fh)
S.load_lists()

FAILS = []


def check(cond, text):
    print(("  ok   " if cond else "  FEHLER ") + text)
    if not cond:
        FAILS.append(text)


POOL = os.path.join(ROOT, "mnt/nas/pools/p1")


def mk(rel, size=10):
    full = os.path.join(POOL, rel)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "wb") as fh:
        fh.write(b"x" * size)


def mkdir(rel):
    os.makedirs(os.path.join(POOL, rel), exist_ok=True)


def reindex():
    db = connect()
    db.execute("DELETE FROM files")
    db.execute("DELETE FROM folders")
    for dp, _dirs, files in os.walk(POOL):
        rel = os.path.relpath(dp, POOL).replace(os.sep, "/")
        rel = "" if rel == "." else rel
        if rel:
            parent = rel.rsplit("/", 1)[0] if "/" in rel else ""
            db.execute("INSERT INTO folders (pool, path, parent, name, files, bytes) VALUES ('p1',?,?,?,0,0)",
                       (rel, parent, rel.rsplit("/", 1)[-1]))
        for f in files:
            p = (rel + "/" + f).strip("/")
            db.execute("INSERT INTO files VALUES ('p1',?,?,0,1,'',1)", (p, os.path.getsize(os.path.join(dp, f))))
    db.commit()
    db.close()


class FakeSettings:
    def __init__(self):
        self.data = {"pools": [{"id": "p1", "name": "Pool", "members": []}]}
        self.lock = threading.RLock()

    def save(self):
        pass

    def pool(self, pid):
        return next((p for p in self.data["pools"] if p["id"] == pid), None)


app = types.SimpleNamespace(
    settings=FakeSettings(), options={"read_only": False},
    pools=types.SimpleNamespace(is_mounted=lambda p: True, mountpoint=lambda p: POOL),
    index=types.SimpleNamespace(scan_info=lambda pid: {"finished": time.time()}),
    fm=types.SimpleNamespace(_notify=lambda *a: None))
s = S.Sorter(app)

# --- Bestand (neutral)
A = "Medien"
N = f"{A}/Eingang"
for n in ("Anna Muster", "Bernd-Beispiel"):
    mkdir(f"{A}/Personen/{n}")
mk(f"{A}/Personen/Anna Muster/alt.jpg")
mk(f"{A}/Personen/Anna Muster/Ausflug/a.mp4")             # Unterordner → auflösen
mk(f"{A}/Personen/Anna Muster/Fotoserie/1.jpg")           # reiner Bildordner → Bilderserie
mkdir(f"{A}/Serien/SeiteB")
mkdir(f"{A}/Filme/Langer Abend")
mk(f"{A}/Serien/sa/2014-01-02 max am see/v.mp4")           # Kürzel + alter Folgen-Ordner
mk(f"{A}/Serien/SeiteB/Folge 01/x.mp4")                    # alter Folgen-Ordner

mk(f"{N}/Anna Muster - Gartentag.mp4")                     # bekannter Name
mk(f"{N}/annamuster strand.jpg")                           # andere Schreibweise
mk(f"{N}/Anna Muster und Bernd-Beispiel Treffen.mp4")      # mehrere Namen
mk(f"{N}/sa.15.03.27.lena.der.gaertner.mp4")               # Seite mit Datum
mk(f"{N}/seiteb kurzer abend-lrg/clip.mp4")               # Seite vorne, Ordner
mk(f"{N}/Grosses.Abenteuer.Marke.DVDRip.XviD-Grp/CD1/grp-abenteuera.avi")   # Release = Film
mk(f"{N}/Grosses.Abenteuer.Marke.DVDRip.XviD-Grp/CD2/grp-abenteuerb.avi")
mk(f"{N}/Grosses.Abenteuer.Marke.DVDRip.XviD-Grp/grp.nfo")
mk(f"{N}/Sommerkurs (1)/a.mp4")                            # Teile in Klammern = Film
mk(f"{N}/Sommerkurs (2)/b.mp4")
mk(f"{N}/Kochschule E01.mp4")                              # Folgennummern mehrfach = Serie
mk(f"{N}/Kochschule E02.mp4")
mk(f"{N}/Langer Abend Szene 2.mp4")                        # vorhandener Film
mk(f"{N}/LenaBeispiel - erster Tag.mp4")                   # Benutzername = neuer Name
mk(f"{N}/IMG_0104.mov")                                    # ohne Hinweis
mk(f"{N}/Sammelordner/0gmmqg19ima8norh2o4h2_source.mp4")
mk(f"{N}/Sammelordner/Anna Muster Feier.jpg")
mk(f"{N}/Thumbs.db")
mk(f"{N}/Gartenfest am Abend.mp4")
mk(f"{N}/Reise_Nord_1.mp4")
mk(f"{N}/Reise_Nord_2.mp4")
mk(f"{N}/1.mp4")
mk(f"{N}/Bildordner abend/0005115597.jpg")
mk(f"{A}/Filme/1/1.mp4")
mk(f"{A}/Filme/bil/0001.jpg")
mk(f"{A}/Filme/bil/0002.jpg")
mk(f"{N}/Mara Vorbild/x.jpg")                         # Ordner wie ein Name, sonst nichts
mk(f"{A}/Zu entscheiden/Unklar/sa.16.01.01.alter.fund.mp4")   # früher nicht erkannt
mk(f"{A}/Zu entscheiden/Unklar/wirklich unklar.mp4")
reindex()

prof = s.save_profile({"name": "Sammlung", "kind": "collection", "pool": "p1", "source": N, "target": A,
                       "performers": "Personen", "remove_empty": True})
check(prof["kind"] == "collection" and prof["films"] == "Filme" and prof["film_minutes"] == 40, "Profil mit Grundeinstellungen")

C.video_minutes = lambda full, cache: 55 if full.endswith(("IMG_0104.mov", "Gartenfest am Abend.mp4")) else None   # ohne ffprobe
meta = s.preview(prof["id"])
got = {i["src"]: i for i in s.plan["items"]}
for k, v in got.items():
    print("     ", k, "→", v["dst_dir"], ("/ " + v["rename"]) if v.get("rename") else "", f"[{v['rule']}] {v['note']}")


def dst(src):
    it = got.get(src)
    return it and (it["dst_dir"], it.get("rename"))


P = f"{A}/Personen"
check(dst(f"{N}/Anna Muster - Gartentag.mp4") == (f"{P}/Anna Muster/Videos", None), "bekannter Name → Videos")
check(dst(f"{N}/annamuster strand.jpg") == (f"{P}/Anna Muster/Bilder", None), "andere Schreibweise → Bilder")
check(dst(f"{N}/Anna Muster und Bernd-Beispiel Treffen.mp4")[0] == f"{A}/Zu entscheiden/Mehrere Darsteller", "mehrere Namen → Zu entscheiden")
check(dst(f"{N}/sa.15.03.27.lena.der.gaertner.mp4") == (f"{A}/Serien/SeiteA", "2015-03-27 lena der gaertner.mp4"),
      "Seite mit Datum → Serie, Folge ohne Unterordner, umbenannt")
check(dst(f"{N}/seiteb kurzer abend-lrg/clip.mp4") == (f"{A}/Serien/SeiteB", "kurzer abend.mp4"), "Seite vorne, Ordner geleert")
FA = f"{A}/Filme/Grosses Abenteuer"
check(dst(f"{N}/Grosses.Abenteuer.Marke.DVDRip.XviD-Grp/CD1/grp-abenteuera.avi") == (FA, None)
      and dst(f"{N}/Grosses.Abenteuer.Marke.DVDRip.XviD-Grp/CD2/grp-abenteuerb.avi") == (FA, None), "Release → Film, Teile zusammen")
check(f"{N}/Grosses.Abenteuer.Marke.DVDRip.XviD-Grp/grp.nfo" not in got, "Beiwerk (.nfo) wird nicht mitgenommen")
check(dst(f"{N}/Sommerkurs (1)/a.mp4") == (f"{A}/Filme/Sommerkurs", None) and dst(f"{N}/Sommerkurs (2)/b.mp4") == (f"{A}/Filme/Sommerkurs", None),
      "(1)/(2) → ein Film")
check(dst(f"{N}/Kochschule E01.mp4") == (f"{A}/Serien/Kochschule", None), "Folgennummern → Serie")
check(dst(f"{N}/Langer Abend Szene 2.mp4") == (f"{A}/Filme/Langer Abend", None), "vorhandener Film")
check(dst(f"{N}/LenaBeispiel - erster Tag.mp4") == (f"{A}/Zu entscheiden/Neue Darsteller/LenaBeispiel/Videos", None), "neuer Name → Zu entscheiden/Neue Darsteller")
check(dst(f"{N}/IMG_0104.mov") == (f"{A}/Zu entscheiden/Langes Video ohne Titel", None), "langes Video, Name sagt nichts → Zu entscheiden")
check(dst(f"{N}/Gartenfest am Abend.mp4") == (f"{A}/Filme/Gartenfest am Abend", None), "langes Video mit Titel → Film")
check(dst(f"{N}/Reise_Nord_1.mp4") == (f"{A}/Filme/Reise Nord", None) and dst(f"{N}/Reise_Nord_2.mp4") == (f"{A}/Filme/Reise Nord", None), "„_1/_2“ → ein Film")
check(dst(f"{A}/Filme/1/1.mp4") == (f"{A}/Zu entscheiden/Langes Video ohne Titel", None), "nichtssagender Filmordner aufgelöst")
check(dst(f"{A}/Filme/bil") == (f"{A}/Zu entscheiden/Unklar", None), "Filmordner voller Bilder → Unklar")
check(dst(f"{N}/Bildordner abend/0005115597.jpg") is None or dst(f"{N}/Bildordner abend/0005115597.jpg")[0] != f"{A}/Filme/1", "Bilder werden nie Film")
check(dst(f"{N}/1.mp4") is None or dst(f"{N}/1.mp4")[0] != f"{A}/Filme/1", "„1.mp4“ passt nicht zum Filmordner „1“")
check(dst(f"{N}/Sammelordner/Anna Muster Feier.jpg") == (f"{P}/Anna Muster/Bilder", None), "Ordner geöffnet, Datei erkannt")
check(dst(f"{N}/Sammelordner")[0] == f"{A}/Zu entscheiden/Unklar", "Rest des Ordners → Unklar")
check(dst(f"{N}/Mara Vorbild") == (f"{A}/Zu entscheiden/Neue Darsteller", None), "Ordner wie ein Name → Neue Darsteller (ganzer Ordner)")
check(dst(f"{A}/Zu entscheiden/Unklar/sa.16.01.01.alter.fund.mp4") == (f"{A}/Serien/SeiteA", "2016-01-01 alter fund.mp4"),
      "nicht Erkanntes nochmal geprüft")
check(f"{A}/Zu entscheiden/Unklar/wirklich unklar.mp4" not in got, "weiter Unklares bleibt liegen")
check(dst(f"{A}/Serien/sa/2014-01-02 max am see/v.mp4") == (f"{A}/Serien/SeiteA", "2014-01-02 max am see.mp4"),
      "Kürzel-Serie zusammengeführt, alter Folgen-Ordner aufgelöst")
check(dst(f"{A}/Serien/SeiteB/Folge 01/x.mp4") == (f"{A}/Serien/SeiteB", "Folge 01.mp4"), "Folge 01-Ordner aufgelöst")
check(dst(f"{P}/Anna Muster/Ausflug/a.mp4") == (f"{P}/Anna Muster/Videos", None) and dst(f"{P}/Anna Muster/Fotoserie")[0] == f"{P}/Anna Muster/Bilder",
      "Darsteller aufgeräumt (Unterordner aufgelöst, Bilderserie bleibt)")

s.apply(meta["id"])
while s.job["running"]:
    time.sleep(0.05)
check(s.job["state"] == "fertig", "Lauf fertig: " + s.job["state"] + " " + "; ".join(s.job["errors"]))
check(os.path.isfile(os.path.join(POOL, A, "Serien/SeiteA/2015-03-27 lena der gaertner.mp4")), "umbenannt verschoben")
check(not os.path.exists(os.path.join(POOL, A, "Serien/sa")), "leerer Kürzel-Ordner entfernt")
check(not os.path.exists(os.path.join(POOL, N, "Grosses.Abenteuer.Marke.DVDRip.XviD-Grp")), "Release-Ordner samt .nfo entfernt")
s.undo(next(r for r in s.runs() if not r["undone"])["id"])
while s.job["running"]:
    time.sleep(0.05)
check(os.path.isfile(os.path.join(POOL, N, "sa.15.03.27.lena.der.gaertner.mp4"))
      and os.path.isfile(os.path.join(POOL, N, "Grosses.Abenteuer.Marke.DVDRip.XviD-Grp/grp.nfo")), "Rückgängig: alter Name, .nfo wieder da")

meta = s.preview(prof["id"], "recheck")
check(meta["mode"] == "recheck" and all(not i["src"].startswith(N + "/") for i in s.plan["items"]), "nur nicht Erkanntes nochmal prüfen")

print("Korrekturen merken")
mk(f"{N}/kanalx folge am meer.mp4")
mk(f"{N}/kanalx noch eine.mp4")
mk(f"{N}/Nachtzug Teil eins.mp4")
mk(f"{N}/Mira77 am Strand.jpg")
reindex()
s.learn(prof["id"], "series", "kanalx", "Kanal X")
s.learn(prof["id"], "film", "Nachtzug", "Der Nachtzug")
p2 = s.learn(prof["id"], "performer", "Mira77", "Bernd-Beispiel")
check(len(p2["learned"]) == 2 and any(a["alias"] == "Mira77" for a in p2["aliases"]), "im Profil gespeichert")
try:
    s.learn(prof["id"], "series", "ab", "X")
    check(False, "zu kurzes Kennwort abgelehnt")
except ValueError:
    check(True, "zu kurzes Kennwort abgelehnt")
s.preview(prof["id"])
got = {i["src"]: i for i in s.plan["items"]}
check(dst(f"{N}/kanalx folge am meer.mp4") == (f"{A}/Serien/Kanal X", "folge am meer.mp4")
      and dst(f"{N}/kanalx noch eine.mp4")[0] == f"{A}/Serien/Kanal X", "gemerkte Serie (alle mit dem Kennwort)")
check(dst(f"{N}/Nachtzug Teil eins.mp4") == (f"{A}/Filme/Der Nachtzug", None), "gemerkter Film")
check(dst(f"{N}/Mira77 am Strand.jpg") == (f"{P}/Bernd-Beispiel/Bilder", None), "gemerkter Darsteller (Zusatzname)")
print("Zusatznamen teilen sich einen Ordner")
mk(f"{P}/Kim Muster/Videos/Ausflug.mp4")
mk(f"{P}/kimmy99/Bilder/Bild 1.jpg")
reindex()
pp = s.profile(prof["id"])
pp["aliases"] = pp["aliases"] + [{"alias": "Kim Muster", "main": "Kim Muster kimmy99"},
                                  {"alias": "kimmy99", "main": "Kim Muster kimmy99"}]
s.save_profile(pp)
s.preview(prof["id"])
got = {i["src"]: i for i in s.plan["items"]}
check(dst(f"{P}/Kim Muster/Videos/Ausflug.mp4")[0] == f"{P}/Kim Muster kimmy99/Videos"
      and dst(f"{P}/kimmy99/Bilder/Bild 1.jpg")[0] == f"{P}/Kim Muster kimmy99/Bilder",
      "beide Ordner in den neuen gemeinsamen Ordner")
s.save_profile(dict(s.profile(prof["id"]), kind="rules", rules=[]))
try:
    s.learn(prof["id"], "film", "Nachtzug", "X")
    check(False, "Merken nur bei Sammlung")
except ValueError:
    check(True, "Merken nur bei Sammlung")

print()
print("FEHLER: " + str(len(FAILS)) if FAILS else "Alle Tests bestanden")
sys.exit(1 if FAILS else 0)
