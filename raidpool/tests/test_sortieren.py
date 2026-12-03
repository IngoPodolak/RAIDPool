"""Tests für „Sortieren“: Regeln, Vorschau aus dem Index, Verschieben, Zusammenführen, Rückgängig.

Läuft ohne echte Platten (Testmodus):
    NAS_DEV=1 NAS_ROOT=/tmp/raidpool-sort python3 tests/test_sortieren.py
"""
import os
import shutil
import sys
import time
import types

ROOT = os.environ.setdefault("NAS_ROOT", "/tmp/raidpool-sort")
os.environ["NAS_DEV"] = "1"
shutil.rmtree(ROOT, ignore_errors=True)
for d in ("data", "config", "mnt/nas/disks", "mnt/nas/pools"):
    os.makedirs(os.path.join(ROOT, d), exist_ok=True)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "rootfs", "opt", "nas"))

from nas import config  # noqa: E402
from nas.index import connect  # noqa: E402
from nas import sorter as S  # noqa: E402

# Eigene Listen liegen sonst nur auf dem Server – für die Tests eine neutrale Vorlage
import json  # noqa: E402
with open(S.LISTS_FILE, "w", encoding="utf-8") as _fh:
    json.dump({"release_marks": ["marke"], "release_words": ["marke"], "sites": ["Seite-A", "SeiteB|sb", "SeiteC|sc"]}, _fh)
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
    for dp, dirs, files in os.walk(POOL):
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


# --- Testdaten (neutral: Projekte, Kunden, Serien)
B = "Archiv"
for n in ("Anna Muster", "Bernd-Beispiel", "CarlaTest", "Zu entscheiden", "Bilder"):
    mkdir(f"{B}/Personen/{n}")
mk(f"{B}/Personen/Anna Muster/urlaub.jpg")
mk(f"{B}/Personen/Anna Muster/clip.mp4")
mk(f"{B}/Personen/Anna Muster/Fotoserie Strand/1.jpg")
mk(f"{B}/Personen/Anna Muster/Fotoserie Strand/2.jpg")
mk(f"{B}/Personen/ANNA-MUSTER/alt.jpg")                       # Alias-Ordner
mk(f"{B}/Personen/ANNA-MUSTER/Videos/alt.mp4")
mkdir(f"{B}/Serien")
mkdir(f"{B}/Serien/Gartenprojekt")
mk(f"{B}/Neu/anna_muster_geburtstag.mp4")
mk(f"{B}/Neu/BerndBeispiel 2019 Party.jpg")
mk(f"{B}/Neu/Ordner von Carla-Test/a.jpg")
mk(f"{B}/Neu/Ordner von Carla-Test/b.jpg")
mk(f"{B}/Neu/Gartenprojekt Teil 1.mp4")
mk(f"{B}/Neu/Gartenprojekt Teil 2.mp4")
mk(f"{B}/Neu/Kochkurs Folge 3 HD.mp4")
mk(f"{B}/Neu/Anna Muster und Bernd Beispiel.mp4")
mk(f"{B}/Neu/irgendwas.mp4")
mk(f"{B}/Neu/Thumbs.db")
mk(f"{B}/Neu/Firma Kram 1.pdf")
mk(f"{B}/Neu/Firma Kram 2.pdf")
mk(f"{B}/Neu/Firma Kram 3.pdf")
reindex()


class FakeSettings:
    def __init__(self):
        self.data = {"pools": [{"id": "p1", "name": "Pool", "members": []}]}
        import threading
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

print("Namen vergleichen")
m = S.Matcher()
m.add("Bernd-Beispiel", "B")
m.add("CarlaTest", "C")
check([h[2] for h in m.find("BerndBeispiel 2019 Party")] == ["B"], "camelCase = Bindestrich")
check([h[2] for h in m.find("Ordner von Carla-Test")] == ["C"], "Bindestrich = camelCase")
check(S.find_part("The Afternoon Pt 2 Studio 1080p") == ("The Afternoon", 2), "Pt 2 erkannt")
check(S.find_part("Show.S01E04.720p") == ("Show", 4), "S01E04 erkannt")
check(S.find_part("Urlaub 2019") is None, "Jahreszahl ist kein Teil")

prof = s.save_profile({
    "name": "Test", "pool": "p1", "source": f"{B}/Neu", "target": B,
    "rules": [{"type": "known", "folders": ["Personen"], "multi": "Mehrere/{name}"},
              {"type": "parts", "folder": "Serien", "new": "Serien/Zu entscheiden"},
              {"type": "match", "mode": "contains", "pattern": "firma", "dest": "Firma"}],
    "tidy": ["Personen"],
    "aliases": [{"alias": "ANNA-MUSTER", "main": "Anna Muster"}],
    "fallback": "Zu entscheiden/Unklar"})
print("Vorschau")
meta = s.preview(prof["id"])
items = {i["src"].rsplit("/", 1)[-1]: i for i in s.plan["items"]}
for k, v in items.items():
    print("     ", v["src"], "→", v["dst_dir"], f"[{v['rule']}] {v['note']}")
P = f"{B}/Personen"
check(items["anna_muster_geburtstag.mp4"]["dst_dir"] == f"{P}/Anna Muster/Videos", "Datei zu bekanntem Namen + Typ-Ordner")
check(items["BerndBeispiel 2019 Party.jpg"]["dst_dir"] == f"{P}/Bernd-Beispiel/Bilder", "Schreibweise egal")
check(items["Ordner von Carla-Test"]["dst_dir"] == f"{P}/CarlaTest/Bilder", "Ordner nach Inhalt als Bilder")
check(items["Gartenprojekt Teil 1.mp4"]["dst_dir"] == f"{B}/Serien/Gartenprojekt/Teil 01", "vorhandene Serie")
check(items["Kochkurs Folge 3 HD.mp4"]["dst_dir"] == f"{B}/Serien/Zu entscheiden/Kochkurs/Teil 03", "neue Serie")
check(items["Anna Muster und Bernd Beispiel.mp4"]["dst_dir"] == f"{B}/Mehrere/Anna Muster und Bernd Beispiel", "mehrere Treffer")
check(items["irgendwas.mp4"]["dst_dir"] == f"{B}/Zu entscheiden/Unklar", "Rest")
check(items["Firma Kram 1.pdf"]["dst_dir"] == f"{B}/Firma", "Muster-Regel")
check("Thumbs.db" not in items, "Thumbs.db ignoriert")
check(items["urlaub.jpg"]["dst_dir"] == f"{P}/Anna Muster/Bilder", "Aufräumen: lose Datei in Bilder")
check(items["Fotoserie Strand"]["dst_dir"] == f"{P}/Anna Muster/Bilder", "Aufräumen: Bilderserie in Bilder")
check(items["alt.jpg"]["dst_dir"] == f"{P}/Anna Muster/Bilder", "Alias zusammengeführt")
check(items["alt.mp4"]["dst_dir"] == f"{P}/Anna Muster/Videos", "Alias-Typ-Ordner zusammengeführt")
check(any(t["token"] == "firma" for t in meta["suggest"]["tokens"]) is False, "Muster-Treffer zählen nicht als Rest")

print("Verschieben")
s.apply(meta["id"])
while s.job["running"]:
    time.sleep(0.05)
check(s.job["state"] == "fertig", "Lauf fertig: " + s.job["state"] + " " + "; ".join(s.job["errors"]))
check(os.path.isfile(os.path.join(POOL, P, "Anna Muster/Videos/anna_muster_geburtstag.mp4")), "Datei liegt am Ziel")
check(os.path.isfile(os.path.join(POOL, P, "Anna Muster/Videos/alt.mp4")), "Alias-Video im Hauptordner")
check(not os.path.exists(os.path.join(POOL, P, "ANNA-MUSTER")), "leerer Alias-Ordner entfernt")
check(os.path.isfile(os.path.join(POOL, B, "Serien/Zu entscheiden/Kochkurs/Teil 03/Kochkurs Folge 3 HD.mp4")), "Serie angelegt")
runs = s.runs()
check(runs and runs[0]["moves"] >= 12, f"Protokoll mit {runs[0]['moves'] if runs else 0} Verschiebungen")

print("Rückgängig")
s.undo(runs[0]["id"])
while s.job["running"]:
    time.sleep(0.05)
check(s.job["state"] == "rückgängig gemacht", "Rückgängig: " + s.job["state"] + " " + "; ".join(s.job["errors"]))
check(os.path.isfile(os.path.join(POOL, B, "Neu/anna_muster_geburtstag.mp4")), "Datei wieder am alten Ort")
check(os.path.isfile(os.path.join(POOL, P, "ANNA-MUSTER/Videos/alt.mp4")), "Alias-Ordner wiederhergestellt")
check(not os.path.exists(os.path.join(POOL, B, "Serien/Zu entscheiden")), "neu angelegte Ordner wieder entfernt")
check(not os.path.exists(os.path.join(POOL, B, "Mehrere")), "Ordner „Mehrere“ wieder entfernt")

print("Profil exportieren / importieren")
import json  # noqa: E402
ex = s.export_profile(prof["id"])
check(ex["data"]["kind"] == S.EXPORT_KIND and "id" not in ex["data"]["profile"], "Export ohne interne ID")
check(ex["data"]["profile"]["pool_name"] == "Pool" and ex["name"].endswith(".json"), "Export mit Poolnamen und Dateiname")
imp = s.import_profile(json.dumps(ex["data"]))
check(imp["id"] != prof["id"] and imp["name"] == "Test (importiert)", "Import als neues Profil mit eigenem Namen")
check(imp["rules"] == prof["rules"] and imp["aliases"] == prof["aliases"], "Regeln und Zusatznamen übernommen")
imp2 = s.import_profile(ex["data"])
check(imp2["name"] == "Test (importiert 2)", "zweiter Import: fortlaufender Name")
other = dict(ex["data"], profile=dict(ex["data"]["profile"], pool="fremd", pool_name="Fremd"))
app.settings.data["pools"].append({"id": "p2", "name": "Zweiter", "members": []})
try:
    s.import_profile(other)
    check(False, "fremder Pool ohne Auswahl wird abgelehnt")
except ValueError:
    check(True, "fremder Pool ohne Auswahl wird abgelehnt")
check(s.import_profile(other, pool="Zweiter")["pool"] == "p2", "Pool beim Import wählbar (Name)")
check(s.import_profile(other, fallback_pool="p1")["pool"] == "p1", "Ersatz-Pool, wenn der aus der Datei fehlt")
rep = s.import_profile(dict(ex["data"], profile=dict(ex["data"]["profile"], name="Ersetzt")), replace=imp2["id"])
check(rep["id"] == imp2["id"] and rep["name"] == "Ersetzt", "vorhandenes Profil ersetzen")
for bad in ("kein json", {"foo": 1}, [1, 2]):
    try:
        s.import_profile(bad)
        check(False, f"ungültige Datei abgelehnt: {bad!r}")
    except ValueError:
        check(True, f"ungültige Datei abgelehnt: {bad!r}")
app.settings.data["pools"].pop()
check(s.find_profile("test")["id"] == prof["id"], "Profil über Namen finden")

print("KI-Schnittstelle")
from nas import mcp as M  # noqa: E402
app.sorter = s
app.settings.data["mcp"] = {"token": "t", "actions": False}
k = M.Mcp(app)
names = {t["name"] for t in k.tools()}
check("sorter_status" in names and "sorter_apply" not in names, "ohne „Aktionen erlauben“ nur lesen")
app.settings.data["mcp"]["actions"] = True
names = {t["name"] for t in k.tools()}
check({"sorter_save_profile", "sorter_preview", "sorter_apply", "sorter_undo", "sorter_import_profile"} <= names,
      "mit Aktionen: Sortier-Werkzeuge da")
w = k.call("sorter_save_profile", {"changes": {"name": "KI", "source": f"Pool/{B}/Neu", "target": f"Pool/{B}",
                                               "rules": [{"type": "parts", "folder": "Serien", "new": "Serien/Zu entscheiden",
                                                          "sub": "Folge {n}"}], "fallback": ""}})
check(w["source"] == f"Pool/{B}/Neu" and w["pool"] == "p1", "Profil mit Poolpfaden angelegt")
w = k.call("sorter_save_profile", {"profile": "KI", "changes": {"fallback": "Zu entscheiden/Unklar"}})
check(w["fallback"] == "Zu entscheiden/Unklar" and w["rules"][0]["sub"] == "Folge {n}", "Profil teilweise geändert")
pv = k.call("sorter_preview", {"profile": "KI"})
check(pv["summary"]["units"] > 0 and pv["top_destinations"], "Vorschau über die Schnittstelle")
it = k.call("sorter_items", {"plan": pv["id"], "q": "Gartenprojekt Teil 2"})
check(it["total"] == 1 and it["items"][0]["dst_dir"] == f"{B}/Serien/Gartenprojekt/Folge 02", "Einträge lesen, Folge-Ordner")
k.call("sorter_adjust", {"plan": pv["id"], "changes": [{"i": it["items"][0]["i"], "dst_dir": f"Pool/{B}/Hand"}]})
check(s.plan["items"][it["items"][0]["i"]]["dst_dir"] == f"{B}/Hand", "Eintrag umgeleitet (Poolname vorne erlaubt)")
try:
    k.call("sorter_apply", {"plan": pv["id"]})
    check(False, "Verschieben nur mit confirm=true")
except ValueError:
    check(True, "Verschieben nur mit confirm=true")
r = k.rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
           "params": {"name": "sorter_export_profile", "arguments": {"profile": "KI"}}}, "127.0.0.1")
check(not r["result"].get("isError") and S.EXPORT_KIND in r["result"]["content"][0]["text"], "Export über JSON-RPC")
check(k.calls[0]["tool"] == "sorter_export_profile", "Aufruf protokolliert")

print("Duplikate über die KI-Schnittstelle")


class FakeDupes:
    def __init__(self):
        self.started, self.deleted = None, None

    def status(self):
        return {"progress": {"running": False}, "last": None, "summary": {"groups": 1, "files": 2, "wasted": 2048},
                "delete_job": {}, "config": {"use_trash": True}}

    def groups(self, offset, limit, search, show_ignored, sort, folder):
        self.folder = folder
        return {"total": 1, "groups": [{"size": 2048, "count": 2, "wasted": 2048, "same_name": True, "files": [
            {"pool": "p1", "path": f"{B}/a/DJI_0042.MP4", "mtime": 0}, {"pool": "p1", "path": f"{B}/b/DJI_0042.MP4", "mtime": 0}]}]}

    def start(self, trigger, folders=None, within=False):
        self.started = (folders, within)

    def scope_text(self, sc=None):
        return "test"

    def delete_async(self, items):
        self.deleted = items
        return {"ok": True, "total": len(items)}


app.dupes = FakeDupes()
names = {t["name"] for t in k.tools()}
check({"dupes_status", "dupes_groups", "dupes_scan", "dupes_delete"} <= names, "Duplikat-Werkzeuge da")
g = k.call("dupes_groups", {"folder": f"Pool/{B}"})
check(g["total"] == 1 and g["groups"][0]["files"][0]["path"] == f"Pool/{B}/a/DJI_0042.MP4"
      and app.dupes.folder == {"pool": "p1", "path": B, "sub": True}, "Gruppen mit Poolpfaden, Ordnerfilter")
k.call("dupes_scan", {"folders": [f"Pool/{B}"], "within": True})
check(app.dupes.started == ([f"p1:{B}"], True), "gezielte Suche gestartet")
try:
    k.call("dupes_delete", {"paths": [f"Pool/{B}/b/DJI_0042.MP4"]})
    check(False, "Löschen nur mit confirm=true")
except ValueError:
    check(True, "Löschen nur mit confirm=true")
k.call("dupes_delete", {"paths": [f"Pool/{B}/b/DJI_0042.MP4"], "confirm": True})
check(app.dupes.deleted == [{"pool": "p1", "path": f"{B}/b/DJI_0042.MP4"}], "Löschauftrag übergeben")
dl = [t for t in k.tools() if t["name"] == "dupes_delete"][0]
check(dl["annotations"]["destructiveHint"] is True, "Löschen als zerstörend gekennzeichnet")

print("Duplikate automatisch auswählen")
from nas import dupes as D  # noqa: E402


def grp(h, *paths):
    return {"hash": h, "size": 100, "files": [{"pool": "p1", "path": x, "mtime": 0} for x in paths]}


dd = D.DupeFinder.__new__(D.DupeFinder)
G = [grp("a", f"{B}/Personen/anna/Videos/Urlaub am Meer.mp4", f"{B}/Personen/anna/Videos/Urlaub am Meer (2).mp4"),
     grp("b", f"{B}/Personen/anna/Videos/0h1h8st1leu6clnnx.mp4", f"{B}/Zu entscheiden/Unklar/Strandtag.mp4"),
     grp("c", f"{B}/Personen/anna/Videos/Grillabend.mp4", f"{B}/Personen/max/Videos/Grillabend.mp4"),
     grp("d", f"{B}/Zu entscheiden/Unklar/DJI_0042.MP4", f"{B}/Zu entscheiden/Unklar/x/DJI_0042-Ab3dE9xQ.MP4"),
     grp("e", f"{B}/Personen/anna/Videos/Wanderung.mp4", "anderswo/Wanderung.mp4")]
dd._all_groups = lambda search="", show_ignored=False, folder=None: G
r = dd.select_smart({"pool": "p1", "path": B, "sub": True})
dels = {i["path"] for i in r["items"]}
check(f"{B}/Personen/anna/Videos/Urlaub am Meer (2).mp4" in dels, "Kopie-Endung fliegt raus")
check(f"{B}/Zu entscheiden/Unklar/Strandtag.mp4" in dels and f"{B}/Personen/anna/Videos/0h1h8st1leu6clnnx.mp4" not in dels,
      "sortierte Datei bleibt, auch mit schlechterem Namen")
check(r["conflicts"] == 1 and not any("Grillabend" in x for x in dels), "zwei Besitzer: Konflikt, nichts gelöscht")
check(f"{B}/Zu entscheiden/Unklar/x/DJI_0042-Ab3dE9xQ.MP4" in dels, "nur unsortiert: Zufallskennung fliegt raus")
check(not any("Wanderung" in x for x in dels) and r["groups"] == 4, "Gruppen mit Dateien außerhalb bleiben unberührt")

print("Ordnernamen nutzen und neue Namen anlegen")
check(S.meaningful("Gartenfest Abend") and not S.meaningful("0gmmqg19ima8norh2o4h2_source-Ad09HO83")
      and not S.meaningful("IMG_0104") and not S.meaningful("1424781309206-0"), "sinnvolle / nichtssagende Namen")
check(S.name_candidate("SamBeispiel - Urlaub am See") == ("SamBeispiel", True) and S.name_candidate("Sam Beispiel - Urlaub")[1] is False, "„Name - Titel“ erkannt")
check(S.name_candidate("kanalname-2020-09-30T21-15-13") == ("kanalname", True), "„name-Datum“ erkannt")
check(S.name_candidate("Anna & Bob - Titel") is None and S.name_candidate("Sammlung - clip") is None, "mehrere / Allerweltswort kein Name")
check(S.looks_like_name("Cassidy Sky") and not S.looks_like_name("bilder neu") and not S.looks_like_name("Serien"), "Ordner wie ein Name")
N = f"{B}/Neu2"
mk(f"{N}/SamBeispiel - Urlaub am See.mp4")
mk(f"{N}/SamBeispiel - Im Garten.mp4")
mk(f"{N}/SamBeispiel - Fotos.jpg")
mk(f"{N}/Einzelgaenger - nur einmal.mp4")
mk(f"{N}/Bernd-Beispiel Clips/0gmmqg19ima8norh2o4h2_source.mp4")      # Ordner passt als Ganzes
mk(f"{N}/sammelordner/0hq7g5wihdd15go3fy13v_source.mp4")
mk(f"{N}/sammelordner/CarlaTest/IMG_0104.mov")                         # Datei ohne Aussage im Namensordner
mk(f"{N}/sammelordner/Gartenprojekt Teil 3.mp4")
mk(f"{N}/alles weg/berndbeispiel feier.jpg")
mk(f"{N}/Cassidy Sky/a.jpg")
mk(f"{N}/kanalname-2020-09-30T21-15-13/clip.mp4")
reindex()
p3 = s.save_profile({"name": "Neu", "pool": "p1", "source": N, "target": B,
                     "rules": [{"type": "parts", "folder": "Serien", "new": "Serien/Zu entscheiden", "sub": "Folge {n}"},
                               {"type": "known", "folders": ["Personen"], "new": "Personen/Zu entscheiden", "new_min": 2}],
                     "fallback": "Zu entscheiden/Unklar"})
meta = s.preview(p3["id"])
got = {i["src"][len(N) + 1:]: i for i in s.plan["items"]}
for k2, v in got.items():
    print("     ", k2, "→", v["dst_dir"], f"[{v['rule']}] {v['note']}")
Z = f"{B}/Personen/Zu entscheiden"
check(got["SamBeispiel - Urlaub am See.mp4"]["dst_dir"] == f"{Z}/SamBeispiel/Videos", "neuer Darsteller-Ordner angelegt")
check(got["SamBeispiel - Fotos.jpg"]["dst_dir"] == f"{Z}/SamBeispiel/Bilder", "neuer Name: Bilder getrennt")
check("neuer Name" in got["SamBeispiel - Im Garten.mp4"]["note"], "Hinweis „neuer Name“")
check(got["Einzelgaenger - nur einmal.mp4"]["dst_dir"] == f"{B}/Zu entscheiden/Unklar", "einmaliger Name → Rest")
check(got["Bernd-Beispiel Clips"]["dst_dir"] == f"{P}/Bernd-Beispiel/Videos", "Ordner nach Ordnernamen")
check(got["sammelordner/CarlaTest"]["dst_dir"] == f"{P}/CarlaTest/Videos", "Unterordner geöffnet, Ordnername zählt")
check(got["sammelordner/Gartenprojekt Teil 3.mp4"]["dst_dir"] == f"{B}/Serien/Gartenprojekt/Folge 03", "Datei aus geöffnetem Ordner")
check("sammelordner/0hq7g5wihdd15go3fy13v_source.mp4" not in got and got["sammelordner"]["rule"] == "rest",
      "Rest bleibt im Ordner, Ordner geht in den Rest")
check(got["alles weg/berndbeispiel feier.jpg"]["dst_dir"] == f"{P}/Bernd-Beispiel/Bilder"
      and got["alles weg/berndbeispiel feier.jpg"]["cleanup"] == f"{N}/alles weg" and "alles weg" not in got,
      "ganz geleerter Ordner wird entfernt statt verschoben")
check(got["Cassidy Sky"]["dst_dir"] == f"{Z}/Cassidy Sky/Bilder", "Ordner, der wie ein Name heißt → neuer Name")
check(got["kanalname-2020-09-30T21-15-13"]["dst_dir"] == f"{Z}/kanalname/Videos", "name-Datum → neuer Name")
s.apply(meta["id"])
while s.job["running"]:
    time.sleep(0.05)
check(s.job["state"] == "fertig", "Lauf fertig: " + s.job["state"] + " " + "; ".join(s.job["errors"]))
check(os.path.isfile(os.path.join(POOL, Z, "SamBeispiel/Videos/SamBeispiel - Im Garten.mp4")), "Datei im neuen Ordner")
check(not os.path.exists(os.path.join(POOL, N, "alles weg")), "geleerter Ordner entfernt")
check(os.path.isfile(os.path.join(POOL, B, "Zu entscheiden/Unklar/sammelordner/0hq7g5wihdd15go3fy13v_source.mp4")),
      "Rest-Ordner mit übrigem Inhalt verschoben")
mk(f"{N}/SamBeispiel - noch eins.mp4")
reindex()
meta = s.preview(p3["id"])
got = {i["src"][len(N) + 1:]: i for i in s.plan["items"]}
check(got["SamBeispiel - noch eins.mp4"]["dst_dir"] == f"{Z}/SamBeispiel/Videos", "beim nächsten Mal: vorhandener neuer Ordner zählt (auch einzeln)")
s.undo(next(r for r in s.runs() if not r["undone"])["id"])
while s.job["running"]:
    time.sleep(0.05)
check(os.path.isfile(os.path.join(POOL, N, "alles weg/berndbeispiel feier.jpg")), "Rückgängig stellt geleerten Ordner wieder her")

print("Namen irgendwo im Titel, andere Schreibweise")
m = S.Matcher()
m.add("KlaraSonne", "S")
m.add("Marinaa", "A")
check([h[2] for h in m.find("012 Sommer Abend am See Klara.Sonne 720p")] == ["S"], "mit Punkt dazwischen")
check([h[2] for h in m.find("xxKlaraSonneVideo")] == ["S"], "mitten im Wort")
check([h[2] for h in m.find("marina clip")] == ["A"], "doppelte Buchstaben egal")
check(m.find("Klarinette Sonntag") == [], "kein Treffer bei anderem Namen")
fn = S.frequent_names(["001 Rough one KanalZwei 720p", "002 Other title kanal_zwei 1080p", "Kanal Zwei - drittes",
                       "Best scene one", "Best scene two", "Full one"], 2)
check(list(fn) == ["kanalzwei"], f"wiederkehrender Name am Rand erkannt, Allerweltswörter nicht: {fn}")
N3 = f"{B}/Neu3"
for t in ("001 Rough one KanalZwei 720p.mp4", "002 Other title kanal_zwei 1080p.mp4", "Kanal Zwei - drittes.mp4"):
    mk(f"{N3}/{t}")
reindex()
p4 = s.save_profile(dict(s.profile(p3["id"]), id="", name="Neu3", source=N3))
s.preview(p4["id"])
dst = {i["name"]: i["dst_dir"] for i in s.plan["items"]}
check(set(dst.values()) == {f"{Z}/KanalZwei/Videos"}, f"alle Schreibweisen im selben neuen Ordner: {set(dst.values())}")

print("Unterordner auflösen, Releases, Benutzername einmal")
check(S.find_release("Grosser.Held.A.Marke.DiSC2.Marke.DVDRip.XviD-Grp") == ("Grosser Held", 2, None), "Release mit Disc")
check(S.find_release("Site.14.04.04.Anna.Bob.Breakfast.Marke.1080p.MP4-Grp") == ("Site", None, "2014-04-04 Anna Bob Breakfast"), "Release mit Datum")
check(S.find_release("Urlaub 2019 am See") is None, "kein Release")
check(S.name_candidate("NutzerBeispiel - Das Osterfest - Teil") == ("NutzerBeispiel", True), "Benutzername vorne zählt schon einmal")
D = f"{B}/Personen/Bernd-Beispiel"
mk(f"{D}/Urlaub 2019/clip.mp4")
mk(f"{D}/Urlaub 2019/foto.jpg")
mk(f"{D}/Urlaub 2019/Thumbs.db")
mk(f"{D}/Urlaub 2019/tief/noch.mp4")
mk(f"{D}/Strandserie/1.jpg")
mk(f"{D}/Strandserie/2.jpg")
mk(f"{D}/Videos/Alte Sammlung/a.mp4")
mk(f"{D}/Videos/falsch.jpg")
N4 = f"{B}/Neu4"
mk(f"{N4}/Kleiner.Held.Marke.Marke.DVDRip.XviD-Grp/cd1.avi")
mk(f"{N4}/Kleiner.Held.Marke.Marke.DVDRip.XviD-Grp/grp.nfo")
mk(f"{N4}/Kleiner.Held.Marke.Marke.DVDRip.XviD-Grp/Sample/sample.avi")
mk(f"{N4}/Grosser.Held.A.Marke.DiSC2.Marke.DVDRip.XviD-Grp/x.avi")
mk(f"{N4}/NutzerBeispiel - Das Osterfest - Wenn.mp4")
reindex()
p5 = s.save_profile({"name": "Aufl", "pool": "p1", "source": N4, "target": B, "tidy": ["Personen"], "fallback": "",
                     "rules": [{"type": "parts", "folder": "Serien", "new": "Serien/Zu entscheiden", "sub": "Folge {n}"},
                               {"type": "known", "folders": ["Personen"], "new": "Personen/Zu entscheiden"}]})
s.preview(p5["id"])
got = {i["src"]: i for i in s.plan["items"]}
for k2, v in got.items():
    if "Bernd" in k2 or N4 in k2:
        print("     ", k2, "→", v["dst_dir"], f"[{v['rule']}] {v['note']}")
check(got[f"{D}/Urlaub 2019/clip.mp4"]["dst_dir"] == f"{D}/Videos" and got[f"{D}/Urlaub 2019/foto.jpg"]["dst_dir"] == f"{D}/Bilder",
      "Unterordner aufgelöst, Dateien nach Typ")
check(got[f"{D}/Urlaub 2019/tief/noch.mp4"]["dst_dir"] == f"{D}/Videos", "auch tiefere Unterordner")
check(got[f"{D}/Strandserie"]["dst_dir"] == f"{D}/Bilder", "reiner Bildordner bleibt als Bilderserie")
check(got[f"{D}/Videos/Alte Sammlung/a.mp4"]["dst_dir"] == f"{D}/Videos", "Unterordner im Typ-Ordner aufgelöst")
check(got[f"{D}/Videos/falsch.jpg"]["dst_dir"] == f"{D}/Bilder", "Bild im Videos-Ordner → Bilder")
IM = f"{B}/Serien/Zu entscheiden/Kleiner Held/Folge 01"
check(got[f"{N4}/Kleiner.Held.Marke.Marke.DVDRip.XviD-Grp/cd1.avi"]["dst_dir"] == IM
      and got[f"{N4}/Kleiner.Held.Marke.Marke.DVDRip.XviD-Grp/Sample/sample.avi"]["dst_dir"] == IM, "Release-Ordner → Serie, Inhalt flach")
check(got[f"{N4}/Grosser.Held.A.Marke.DiSC2.Marke.DVDRip.XviD-Grp/x.avi"]["dst_dir"]
      == f"{B}/Serien/Zu entscheiden/Grosser Held/Folge 02", "Disc 2 → Folge 02")
check(got[f"{N4}/NutzerBeispiel - Das Osterfest - Wenn.mp4"]["dst_dir"] == f"{B}/Personen/Zu entscheiden/NutzerBeispiel/Videos",
      "Benutzername einmal → neuer Ordner")
meta = s.plan_meta()
s.apply(meta["id"])
while s.job["running"]:
    time.sleep(0.05)
check(s.job["state"] == "fertig", "Lauf fertig: " + s.job["state"] + " " + "; ".join(s.job["errors"]))
check(not os.path.exists(os.path.join(POOL, D, "Urlaub 2019")), "aufgelöster Ordner samt Thumbs.db weg")
check(os.path.isfile(os.path.join(POOL, ".nas-recycle/Sortieren", s.runs()[0]["id"], D, "Urlaub 2019/Thumbs.db"))
      or any("Thumbs.db" in f for _d, _x, fs in os.walk(os.path.join(POOL, ".nas-recycle")) for f in fs), "Thumbs.db im Papierkorb")
check(not os.path.exists(os.path.join(POOL, N4, "Kleiner.Held.Marke.Marke.DVDRip.XviD-Grp")), "Release-Ordner entfernt")
check(sorted(os.listdir(os.path.join(POOL, D))) == ["Bilder", "Videos"], f"nur Typ-Ordner bleiben: {sorted(os.listdir(os.path.join(POOL, D)))}")
run5 = next(r for r in s.runs() if not r["undone"])["id"]
s.undo(run5)
while s.job["running"]:
    time.sleep(0.05)
check(os.path.isfile(os.path.join(POOL, D, "Urlaub 2019/Thumbs.db")) and os.path.isfile(os.path.join(POOL, D, "Urlaub 2019/tief/noch.mp4")),
      "Rückgängig: Ordner, Dateien und Thumbs.db wieder da")

print("Seiten als Serie")
N5 = f"{B}/Neu5"
mk(f"{N5}/seite-a blaue stunde-lrg/1.jpg")
mk(f"{N5}/seite-a blaue stunde-lrg/2.jpg")
mk(f"{N5}/seite-a roter faden zwei-lrg/v.mp4")
mk(f"{N5}/Seite-A.Gruene.Wiese.1080p.mp4")
mk(f"{N5}/Kunstfan seite-a Ausstellung.mp4")
mkdir(f"{B}/Serien/Gartenprojekt")
mk(f"{N5}/Gartenprojekt Sommerfest.mp4")
reindex()
p6 = s.save_profile({"name": "Seiten", "pool": "p1", "source": N5, "target": B, "fallback": "",
                     "rules": [{"type": "parts", "folder": "Serien", "new": "Serien/Zu entscheiden", "sub": "Folge {n}"}]})
s.preview(p6["id"])
got = {i["src"][len(N5) + 1:]: i["dst_dir"] for i in s.plan["items"]}
for k2, v in got.items():
    print("     ", k2, "→", v)
XA = f"{B}/Serien/Seite-A"                    # bekannte Seite: direkt unter „Serien“
check(got["seite-a blaue stunde-lrg/1.jpg"] == f"{XA}/blaue stunde", "seite-a Ordner → Serie Seite-A, Folge = Titel, Inhalt flach")
check(got["seite-a roter faden zwei-lrg/v.mp4"] == f"{XA}/roter faden zwei", "zweite Folge")
check(got["Seite-A.Gruene.Wiese.1080p.mp4"] == f"{XA}/Gruene Wiese", "andere Schreibweise, Datei")
check("Kunstfan seite-a Ausstellung.mp4" not in got, "Seitenname nur vorne")
check(got["Gartenprojekt Sommerfest.mp4"] == f"{B}/Serien/Gartenprojekt/Sommerfest", "vorhandener Serienordner zählt wie eine Seite")

print("Release-Teile")
N6 = f"{B}/Neu6"
R1 = "Mias.Traumtag.German.Marke.DVDRip.XviD-PPG"
mk(f"{N6}/{R1}/CD1/ppg-miatraumtaga.avi")
mk(f"{N6}/{R1}/CD2/ppg-miatraumtagb.avi")
mk(f"{N6}/{R1}/ppg.nfo")
R2 = "Andere.Geschichte.Marke.DVDRip.XviD-PPG"
mk(f"{N6}/{R2}/ppg-anderea.avi")
mk(f"{N6}/{R2}/ppg-andereb.avi")
R3 = "Dritter.Film.Marke.DVDRip.XviD-GRP"
mk(f"{N6}/{R3}/grp-dritter-cd2.avi")
mk(f"{N6}/{R3}/grp-dritter-cd1.avi")
reindex()
p7 = s.save_profile({"name": "Teile", "pool": "p1", "source": N6, "target": B, "fallback": "",
                     "rules": [{"type": "parts", "folder": "Serien", "new": "Serien/Zu entscheiden", "sub": "Folge {n}"}]})
s.preview(p7["id"])
got = {i["src"][len(N6) + 1:]: i["dst_dir"] for i in s.plan["items"]}
for k2, v in got.items():
    print("     ", k2, "→", v)
SZ = f"{B}/Serien/Zu entscheiden"
check(got[f"{R1}/CD1/ppg-miatraumtaga.avi"] == f"{SZ}/Mias Traumtag/Folge 01"
      and got[f"{R1}/CD2/ppg-miatraumtagb.avi"] == f"{SZ}/Mias Traumtag/Folge 02", "CD1/CD2-Ordner → Folge 01/02")
check(got[f"{R1}/ppg.nfo"] == f"{SZ}/Mias Traumtag/Folge 01", "Beiwerk in die erste Folge")
check(got[f"{R2}/ppg-anderea.avi"] == f"{SZ}/Andere Geschichte/Folge 01"
      and got[f"{R2}/ppg-andereb.avi"] == f"{SZ}/Andere Geschichte/Folge 02", "a/b am Ende → Folge 01/02")
check(got[f"{R3}/grp-dritter-cd2.avi"] == f"{SZ}/Dritter Film/Folge 02", "cd2 im Dateinamen → Folge 02")

print("Seite mit Datum, Kürzel")
N7 = f"{B}/Neu7"
mk(f"{N7}/SeiteB.15.01.06.Lena.Ein.Neuer.Tag.Marke.1080p.MP4-Grp.mp4")
mk(f"{N7}/sb.14.03.27.max.muster.der.gaertner.mp4")
mk(f"{N7}/sc.13.11.12.lena.am.see.mp4")
reindex()
p8 = s.save_profile({"name": "Seiten", "pool": "p1", "source": N7, "target": B, "fallback": "",
                     "rules": [{"type": "parts", "folder": "Serien", "new": "Serien/Zu entscheiden", "sub": "Folge {n}"}]})
s.preview(p8["id"])
got = {i["name"]: i["dst_dir"] for i in s.plan["items"]}
for k2, v in got.items():
    print("     ", k2, "→", v)
check(got["sb.14.03.27.max.muster.der.gaertner.mp4"] == f"{B}/Serien/SeiteB/2014-03-27 max muster der gaertner", "Kürzel sb → SeiteB, Datum ohne Kennwort")
check(got["SeiteB.15.01.06.Lena.Ein.Neuer.Tag.Marke.1080p.MP4-Grp.mp4"] == f"{B}/Serien/SeiteB/2015-01-06 Lena Ein Neuer Tag", "volle Schreibweise gleiche Serie")
check(got["sc.13.11.12.lena.am.see.mp4"].startswith(f"{B}/Serien/SeiteC/"), "sc → SeiteC")
p8 = s.save_profile(dict(p8, rules=[dict(p8["rules"][0], sites=["SeiteB|sb|SeiteC|sc"])]))
s.preview(p8["id"])
check({i["dst_dir"].split("/")[2] for i in s.plan["items"]} == {"SeiteB"}, "eigene Liste: alles eine Serie")

print("Kürzel-Ordner bekannter Seiten zusammenführen")
mk(f"{B}/Serien/Zu entscheiden/sb/2014-01-02 alt eins/a.mp4")
mk(f"{B}/Serien/Zu entscheiden/SeiteB/2014-01-03 alt zwei/b.mp4")
reindex()
s.preview(p8["id"])
got = {i["src"]: i["dst_dir"] for i in s.plan["items"]}
check(got.get(f"{B}/Serien/Zu entscheiden/sb/2014-01-02 alt eins") == f"{B}/Serien/SeiteB"
      and got.get(f"{B}/Serien/Zu entscheiden/SeiteB/2014-01-03 alt zwei") == f"{B}/Serien/SeiteB",
      "„Zu entscheiden/sb“ und „Zu entscheiden/SeiteB“ → „Serien/SeiteB“")

print("Vorschau im Hintergrund")
r = s.preview_start(p6["id"])
check(r["started"] and s.status()["preview_job"]["running"] in (True, False), "Vorschau gestartet, Status sichtbar")
try:
    if s.preview_running():
        s.preview_start(p6["id"])
        check(False, "zweite Vorschau gleichzeitig abgelehnt")
    else:
        check(True, "zweite Vorschau gleichzeitig abgelehnt (schon fertig)")
except ValueError:
    check(True, "zweite Vorschau gleichzeitig abgelehnt")
for _ in range(200):
    if not s.preview_running():
        break
    time.sleep(0.05)
pj = s.status()["preview_job"]
check(not pj["running"] and pj["phase"] == "fertig" and not pj["error"] and s.plan["profile"] == p6["id"], "Vorschau fertig, Plan da")

print("Serien: Teile in Klammern, #-Nummer, Seite aus zwei Wörtern, Quelle in Serien")
check(S.find_part("Gartenfest #4 (1)") == ("Gartenfest", 4), "#-Nummer als Folge")
check(S.find_release("Seite Zwei 16 05 07 Max Muster Titel") == ("Seite Zwei", None, "2016-05-07 Max Muster Titel"), "Seite aus zwei Wörtern mit Datum")
N8 = f"{B}/Serien/Zu entscheiden"
mk(f"{N8}/Sommerkurs (1)/a.mp4")
mk(f"{N8}/Sommerkurs (2)/b.mp4")
mk(f"{N8}/Einzelstueck (1)/c.mp4")
mk(f"{N8}/Titel.Eins.Marke.DVDRip.XviD-Grp/d.avi")
reindex()
p9 = s.save_profile({"name": "Serien nach", "pool": "p1", "source": N8, "target": B, "fallback": "",
                     "rules": [{"type": "parts", "folder": "Serien", "new": "Serien/Zu entscheiden", "sub": "Folge {n}"}]})
s.preview(p9["id"])
got = {i["src"][len(N8) + 1:]: i["dst_dir"] for i in s.plan["items"]}
for k2, v in got.items():
    print("     ", k2, "→", v)
check(got.get("Sommerkurs (1)/a.mp4") == f"{N8}/Sommerkurs/Folge 01" and got.get("Sommerkurs (2)/b.mp4") == f"{N8}/Sommerkurs/Folge 02",
      "(1)/(2) nebeneinander → Folgen derselben Serie")
check("Einzelstueck (1)" not in got and "Einzelstueck (1)/c.mp4" not in got, "einzelnes (1) ist kein Teil")
check(got.get("Titel.Eins.Marke.DVDRip.XviD-Grp/d.avi") == f"{N8}/Titel Eins/Folge 01", "Release in „Serien/Zu entscheiden“ wird nachsortiert")
print("Nicht Erkanntes nochmal prüfen")
NA = f"{B}/NeuA"
U = f"{B}/Zu entscheiden/Unklar"
mk(f"{NA}/CarlaTest Strand.jpg")
mk(f"{U}/carla_test nachtrag.jpg")
mk(f"{U}/voellig unklar.mp4")
mk(f"{B}/Serien/Zu entscheiden/Fertige Serie/Folge 01/x.mp4")
mk(f"{B}/Serien/Zu entscheiden/Titel.Zwei.Marke.DVDRip.XviD-Grp/e.avi")
reindex()
pa = s.save_profile({"name": "Eins", "pool": "p1", "source": NA, "target": B, "fallback": "Zu entscheiden/Unklar",
                     "rules": [{"type": "parts", "folder": "Serien", "new": "Serien/Zu entscheiden", "sub": "Folge {n}"},
                               {"type": "known", "folders": ["Personen"]}]})
check(pa["recheck"] is True, "nochmal prüfen ist Standard")
meta = s.preview(pa["id"])
got = {i["src"]: i["dst_dir"] for i in s.plan["items"]}
for k2, v in got.items():
    print("     ", k2, "→", v)
check(got.get(f"{NA}/CarlaTest Strand.jpg") == f"{P}/CarlaTest/Bilder", "Quelle wie gewohnt")
check(got.get(f"{U}/carla_test nachtrag.jpg") == f"{P}/CarlaTest/Bilder", "aus „Unklar“ jetzt erkannt")
check(f"{U}/voellig unklar.mp4" not in got, "weiter Unklares bleibt liegen")
check(got.get(f"{B}/Serien/Zu entscheiden/Titel.Zwei.Marke.DVDRip.XviD-Grp/e.avi") == f"{B}/Serien/Zu entscheiden/Titel Zwei/Folge 01",
      "„Zu entscheiden“ der Serien nachsortiert")
check(not any("Fertige Serie" in k2 for k2 in got), "fertiger Serienordner bleibt unberührt")
check(set(meta["sources"]) >= {NA, U, f"{B}/Serien/Zu entscheiden"}, "Vorschau nennt alle geprüften Ordner")
meta = s.preview(pa["id"], "recheck")
got = {i["src"]: i["dst_dir"] for i in s.plan["items"]}
check(f"{NA}/CarlaTest Strand.jpg" not in got and f"{U}/carla_test nachtrag.jpg" in got and meta["mode"] == "recheck",
      "„Nicht Erkannte nochmal prüfen“: nur die Ordner mit nicht Erkanntem")
s.save_profile(dict(pa, recheck=False))
s.preview(pa["id"])
check(not any(k2.startswith(U) for k2 in (i["src"] for i in s.plan["items"])), "abgeschaltet: nur die Quelle")

print("Leere Ordner entfernen")
NE = f"{B}/NeuE"
mk(f"{NE}/CarlaTest Abend.jpg")
mkdir(f"{NE}/leer/tiefer leer")
mk(f"{NE}/nur muell/Thumbs.db")
mk(f"{NE}/bleibt/unklar.mp4")
reindex()
pe = s.save_profile({"name": "Leer", "pool": "p1", "source": NE, "target": B, "fallback": "", "recheck": False,
                     "remove_empty": True, "rules": [{"type": "known", "folders": ["Personen"]}]})
meta = s.preview(pe["id"])
check(NE in meta["empty_roots"] and f"{B}/Personen" in meta["empty_roots"], "Vorschau nennt die Ordner")
s.apply(meta["id"])
while s.job["running"]:
    time.sleep(0.05)
check(s.job["state"] == "fertig", "Lauf fertig: " + s.job["state"] + " " + "; ".join(s.job["errors"]))
check(not os.path.exists(os.path.join(POOL, NE, "leer")) and not os.path.exists(os.path.join(POOL, NE, "nur muell")),
      "leere Ordner (auch vorher schon leer, auch nur mit Thumbs.db) entfernt")
check(os.path.isdir(os.path.join(POOL, NE)) and os.path.isfile(os.path.join(POOL, NE, "bleibt/unklar.mp4")), "Quelle selbst und Ordner mit Inhalt bleiben")
check(s.job["removed_dirs"] >= 3, f"Anzahl gemeldet: {s.job['removed_dirs']}")
s.undo(next(r for r in s.runs() if not r["undone"])["id"])
while s.job["running"]:
    time.sleep(0.05)
check(os.path.isdir(os.path.join(POOL, NE, "leer/tiefer leer")) and os.path.isfile(os.path.join(POOL, NE, "nur muell/Thumbs.db")),
      "Rückgängig stellt leere Ordner und Thumbs.db wieder her")
s.save_profile(dict(pe, remove_empty=False))
check(s.preview(pe["id"])["empty_roots"] == [], "abgeschaltet: nichts")

print("Eigene Listen speichern")
old = S.read_lists()
r = S.save_lists({"release_marks": "marke\nkennung", "sites": ["Seite-A", "SeiteB|sb", "SeiteC|sc"]})
check("kennung" in S.REL_MARK and r["release_marks"] == ["marke", "kennung"], "Liste gespeichert und sofort aktiv")
S.save_lists(dict(old, release_marks=["marke"]))
check("kennung" not in S.REL_MARK, "entferntes Wort fällt wirklich weg")
try:
    S.save_lists({"foo": 1})
    check(False, "falsche Datei abgelehnt")
except ValueError:
    check(True, "falsche Datei abgelehnt")

print()
print("FEHLER: " + str(len(FAILS)) if FAILS else "Alle Tests bestanden")
sys.exit(1 if FAILS else 0)
