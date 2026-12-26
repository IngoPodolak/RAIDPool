"""Tests für Sofort-Duplizierung, geprüftes Kopieren, SSD-Cache-Sofortkopie, Lese-Cache und Lese-Reihenfolge.

Läuft ohne echte Platten und ohne mergerfs (Testmodus NAS_DEV=1):
    NAS_DEV=1 NAS_ROOT=/tmp/raidpool-test python3 tests/test_sicherheit_tempo.py
"""
import os
import shutil
import sys
import threading
import time

ROOT = os.environ.setdefault("NAS_ROOT", "/tmp/raidpool-test")
os.environ["NAS_DEV"] = "1"
shutil.rmtree(ROOT, ignore_errors=True)
for d in ("data", "config", "mnt/nas/disks", "mnt/nas/pools"):
    os.makedirs(os.path.join(ROOT, d), exist_ok=True)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "rootfs", "opt", "nas"))

from nas import config, copyutil  # noqa: E402
from nas.cache import CacheManager, cache_dir  # noqa: E402
from nas.pools import PoolManager  # noqa: E402
from nas.replicate import Replicator  # noqa: E402
from nas.scrub import Scrubber  # noqa: E402

FAILS = []


def check(cond, text):
    print(("  ok   " if cond else "  FEHLER ") + text)
    if not cond:
        FAILS.append(text)


def wait_for(fn, timeout=10):
    t = time.time()
    while time.time() - t < timeout:
        if fn():
            return True
        time.sleep(0.1)
    return False


# ---------------------------------------------------------------- Testumgebung
class Disks:
    def __init__(self):
        self.disks = []
        for name, uuid, rot in (("sdb", "A", True), ("sdc", "B", True), ("sdd", "C", False)):
            self.disks.append({"name": name, "path": f"/dev/{name}", "rotational": rot, "system": False,
                               "partitions": [{"uuid": uuid, "mountpoint": f"{config.DISK_MNT}/{uuid}", "label": f"Daten{uuid}", "usage": None}]})

    def partition(self, uuid):
        for d in self.disks:
            for p in d["partitions"]:
                if p["uuid"] == uuid:
                    return d, p
        return None, None

    def is_writable(self, uuid):
        return True


class Index:
    def __init__(self):
        self.files = {}

    def upsert_file(self, pid, path, size, mtime, disks, consistent=True):
        self.files[(pid, path)] = (size, sorted(disks), consistent)

    def delete_file(self, pid, path):
        self.files.pop((pid, path), None)

    def delete_prefix(self, pid, prefix):
        for k in [k for k in self.files if k[0] == pid and k[1].startswith(prefix)]:
            self.files.pop(k, None)

    def aggregate(self, pool):
        pass


class App:
    pass


options = dict(config.DEFAULT_OPTIONS, read_only=False)
settings = config.Settings()
for u, pp in (("A", "PoolPart.a"), ("B", "PoolPart.b"), ("C", "PoolPart.c")):
    os.makedirs(f"{config.DISK_MNT}/{u}/{pp}", exist_ok=True)
pool = {"id": "test", "name": "Test", "default_target": 2, "targets": {}, "adopted_drivepool": False,
        "members": [{"uuid": "A", "poolpart": "PoolPart.a"}, {"uuid": "B", "poolpart": "PoolPart.b"},
                    {"uuid": "C", "poolpart": "PoolPart.c"}]}
settings.data["pools"] = [pool]
settings.data["replication"] = {"min_free_gb": 0, "delay_seconds": 30, "fast_delay_seconds": 1}
settings.save()

disks = Disks()
index = Index()
pools = PoolManager(options, settings, disks, index)
cache = CacheManager(options, settings, pools, disks)
pools.cache = cache
rep = Replicator(options, settings, pools, index)
cache.rep = rep
cache.on_moved = lambda pid, rel: rep.enqueue(pid, rel)
app = App()
app.settings, app.pools, app.rep, app.options, app.index = settings, pools, rep, options, index
scrub = Scrubber(app)
rep.scrub = scrub
BR = {u: b for u, b, _ in pools.branches(pool)}


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)


def read(path):
    with open(path, "rb") as fh:
        return fh.read()


class _Later:
    """Uhr des Cache-Moduls vorstellen (Mover lässt Dateien jünger als 60 s absichtlich liegen)."""

    def __init__(self, real, ahead):
        self.real, self.ahead = real, ahead

    def time(self):
        return self.real.time() + self.ahead

    def __getattr__(self, name):
        return getattr(self.real, name)


def later(fn, *a, **kw):
    import nas.cache as cm
    real = cm.time
    cm.time = _Later(real, 300)
    try:
        return fn(*a, **kw)
    finally:
        cm.time = real


def copies(rel):
    return {u for u, b in BR.items() if os.path.isfile(os.path.join(b, rel))}


# ---------------------------------------------------------------- 1. Geprüftes Kopieren
print("1. Geprüftes Kopieren (copyutil)")
src = f"{ROOT}/src.bin"
data = os.urandom(9 * 1024 * 1024 + 123)
write(src, data)
st, h = copyutil.copy_verified(src, [f"{ROOT}/d1/x.bin", f"{ROOT}/d2/x.bin"])
check(read(f"{ROOT}/d1/x.bin") == data and read(f"{ROOT}/d2/x.bin") == data, "Inhalt auf beiden Zielen gleich")
check(h == copyutil.hash_file(src), "Prüfsumme stimmt mit der Datei überein")
check(os.stat(f"{ROOT}/d1/x.bin").st_mtime_ns == st.st_mtime_ns, "Änderungszeit übernommen")


def changer(done):
    if done >= 4 << 20 and not changer.done:
        changer.done = True
        with open(src, "ab") as fh:
            fh.write(b"mehr")


changer.done = False
try:
    copyutil.copy_verified(src, [f"{ROOT}/d3/x.bin"], progress=changer)
    check(False, "Änderung während des Kopierens erkannt")
except copyutil.SourceChanged:
    check(not os.path.exists(f"{ROOT}/d3/x.bin"), "Änderung während des Kopierens erkannt, keine halbe Kopie")
check(not [f for f in os.listdir(f"{ROOT}/d3") if f.startswith(".nas-tmp-")], "keine Temp-Reste")

orig = copyutil.hash_file
copyutil.hash_file = lambda *a, **k: "falsch"
try:
    copyutil.copy_verified(src, [f"{ROOT}/d4/x.bin"])
    check(False, "Schreibfehler beim Gegenlesen erkannt")
except copyutil.CopyMismatch:
    check(not os.path.exists(f"{ROOT}/d4/x.bin"), "Schreibfehler beim Gegenlesen erkannt, Ziel unverändert")
finally:
    copyutil.hash_file = orig
try:
    copyutil.copy_verified(src, [f"{ROOT}/d5/x.bin"], expect_hash="0" * 40)
    check(False, "beschädigte Quelle erkannt")
except copyutil.SourceCorrupt:
    check(not os.path.exists(f"{ROOT}/d5/x.bin"), "beschädigte Quelle erkannt, nichts weiterverbreitet")

# ---------------------------------------------------------------- 2. Duplizieren mit Prüfsummen
print("2. Duplizieren mit Prüfsummen")
rel = "Filme/a.mkv"
write(os.path.join(BR["A"], rel), os.urandom(3 * 1024 * 1024))
res = rep.fix_file(pool, rel)
check(res == "ok" and len(copies(rel)) == 2, f"Datei auf 2 Platten ({sorted(copies(rel))})")
h_a = copyutil.hash_file(os.path.join(BR["A"], rel))
rows = scrub.db.execute("SELECT disk, hash FROM sums WHERE pool='test' AND path=?", (rel,)).fetchall()
check(len(rows) == 2 and all(r[1] == h_a for r in rows), "Prüfsummen beider Kopien sofort gespeichert")
other = (copies(rel) - {"A"}).pop()
check(scrub.known_hash("test", rel, other, os.stat(os.path.join(BR[other], rel))) == h_a,
      "gespeicherte Prüfsumme passt zur Kopie auf der Zielplatte")

# ---------------------------------------------------------------- 3. Beschädigte Kopie wird nicht weiterverbreitet
print("3. Beschädigte Quelle")
pool["targets"] = {"Wichtig": 3}
rel = "Wichtig/vertrag.pdf"
good = os.urandom(1024 * 1024)
write(os.path.join(BR["A"], rel), good)
write(os.path.join(BR["B"], rel), good)
for u in "AB":
    p = os.path.join(BR[u], rel)
    os.utime(p, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))
    scrub.record_copy("test", rel, [(u, os.stat(p))], copyutil.hash_file(p))
# Bitfehler auf A: gleicher Stand (Größe/Zeit), anderer Inhalt
pa = os.path.join(BR["A"], rel)
bad = bytearray(good)
bad[5000] ^= 0xFF
write(pa, bytes(bad))
os.utime(pa, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))
rep.fix_file(pool, rel, master="A")
pc = os.path.join(BR["C"], rel)
check(os.path.isfile(pc) and read(pc) == good, "dritte Kopie aus der guten Kopie (B) erstellt, nicht aus der beschädigten")
prob = scrub.db.execute("SELECT kind FROM problems WHERE path=? AND disk='A'", (rel,)).fetchall()
check(bool(prob), "beschädigte Kopie auf A als Problem gemeldet")
pool["targets"] = {}

# ---------------------------------------------------------------- 4. Echtzeit: Sofort duplizieren nach dem Schließen
print("4. Echtzeit-Duplizierung nach dem Schließen")
threads = [threading.Thread(target=rep.worker_loop, daemon=True), threading.Thread(target=rep.watch_loop, daemon=True)]
for t in threads:
    t.start()
check(wait_for(lambda: rep.watch["active"]), "Überwachung aktiv")
time.sleep(0.5)
rel = "Neu/urlaub.mp4"
t0 = time.time()
write(os.path.join(BR["B"], rel), os.urandom(2 * 1024 * 1024))
ok = wait_for(lambda: len(copies(rel)) == 2, 15)
dt_ = time.time() - t0
check(ok and dt_ < 8, f"zweite Kopie nach {dt_:.1f} s (vorher: frühestens nach 30 s Ruhezeit)")

# ---------------------------------------------------------------- 5. SSD-Cache mit Sofortkopie
print("5. SSD-Cache mit Sofortkopie")
pool["cache"] = {"enabled": True, "target": "system", "max_gb": 1, "min_free_gb": 0, "move_after_min": 30,
                 "instant_copy": True}
settings.save()
cdir = cache_dir(pool)
os.makedirs(cdir, exist_ok=True)
check(wait_for(lambda: rep.watch["active"] and rep.settings_generation()[0][2] == cdir, 20), "Cache-Ordner wird überwacht")
time.sleep(6)   # Überwachung wird nach Änderung der Einstellungen neu aufgebaut
rel = "Scans/rechnung.pdf"
payload = os.urandom(1536 * 1024)
t0 = time.time()
write(os.path.join(cdir, rel), payload)
ok = wait_for(lambda: len(copies(rel)) == 1, 15)
check(ok, f"Kopie auf einer Festplatte nach {time.time() - t0:.1f} s, Datei liegt nie nur auf der SSD")
hdd = copies(rel)
check(bool(hdd) and read(os.path.join(BR[next(iter(hdd))], rel)) == payload, "Inhalt der Sofortkopie stimmt")
check(cache.status(pool)["instant"]["files"] >= 1, "Statistik zählt Sofortkopien")
# Mover: schreibt nur die fehlende zweite Kopie
written = []
orig_cv = __import__("nas.cache", fromlist=["copy_verified"]).copy_verified


def spy(src_, dsts, **kw):
    written.extend(dsts)
    return orig_cv(src_, dsts, **kw)


import nas.cache as cache_mod  # noqa: E402
cache_mod.copy_verified = spy
later(cache.move, pool, mode="all")
cache_mod.copy_verified = orig_cv
check(not os.path.exists(os.path.join(cdir, rel)), "Mover hat die Datei vom Cache entfernt")
check(len(copies(rel)) == 2, f"danach 2 Kopien auf den Platten ({sorted(copies(rel))})")
check(len([w for w in written if w.endswith(rel)]) == 1, "Mover hat nur die fehlende Kopie geschrieben (nicht beide)")
check(all(read(os.path.join(BR[u], rel)) == payload for u in copies(rel)), "beide Kopien inhaltlich korrekt")

# Sofortkopie einer Datei, die währenddessen gelöscht wird, bleibt nicht liegen
rel2 = "Scans/temp.pdf"
write(os.path.join(cdir, rel2), os.urandom(1024 * 1024))
os.remove(os.path.join(cdir, rel2))
time.sleep(3)
check(not copies(rel2), "gelöschte Cache-Datei hinterlässt keine Kopie")

# Neustart-Fall: Datei im Cache ohne Kopie auf Festplatte wird vom Abgleich erfasst
rel3 = "Scans/nach_neustart.pdf"
p3 = os.path.join(cdir, rel3)
write(p3, os.urandom(600 * 1024))
rep.instant.pop(("test", rel3), None)
cache.shadows.clear()
time.sleep(0.2)
with rep.lock:
    rep.instant.pop(("test", rel3), None)
n = later(cache.instant_sweep, pool)
check(n >= 1 or copies(rel3), "Abgleich findet Cache-Dateien ohne Festplatten-Kopie")
check(wait_for(lambda: len(copies(rel3)) == 1, 10), "und kopiert sie")
later(cache.move, pool, mode="all")

# ---------------------------------------------------------------- 6. Lese-Cache
print("6. Lese-Cache")
pool["cache"]["read_cache"] = True
pool["cache"]["read_cache_gb"] = 1
pool["cache"]["read_cache_hits"] = 2
rel = "Filme/a.mkv"
size = os.path.getsize(os.path.join(BR["A"], rel))
cache.note_read(pool, rel, size)
check(("test", rel) not in cache.promote_queue, "nach 1 Zugriff noch nicht auf die SSD")
cache.note_read(pool, rel, size)
check(("test", rel) in cache.promote_queue, "nach 2 Zugriffen vorgemerkt")
cache.process_reads(pool)
pc = os.path.join(cdir, rel)
check(os.path.isfile(pc) and read(pc) == read(os.path.join(BR["A"], rel)), "Datei liegt zusätzlich auf der SSD")
before = {u: os.stat(os.path.join(BR[u], rel)).st_mtime_ns for u in copies(rel)}
time.sleep(3)
later(cache.move, pool, mode="all")
check(os.path.isfile(pc), "Mover lässt Lese-Cache-Dateien auf der SSD")
check({u: os.stat(os.path.join(BR[u], rel)).st_mtime_ns for u in copies(rel)} == before,
      "Platten-Kopien unverändert (keine unnötigen Schreibzugriffe)")
check(cache.status(pool)["read"]["files"] == 1, "Status zeigt 1 Datei im Lese-Cache")
# Änderung über den Pool landet auf der SSD -> Mover überträgt sie auf alle Platten
newdata = os.urandom(size)
write(pc, newdata)
time.sleep(3)
later(cache.move, pool, mode="all")
check(not os.path.exists(pc), "geänderte Datei vom Mover verschoben")
check(all(read(os.path.join(BR[u], rel)) == newdata for u in copies(rel)) and len(copies(rel)) == 2,
      "Änderung auf alle Kopien übertragen")
# Verdrängen
cache.note_read(pool, rel, size)
cache.note_read(pool, rel, size)
cache.process_reads(pool)
check(os.path.isfile(pc), "erneut im Lese-Cache")
cache.evict(pool, everything=True)
check(not os.path.exists(pc) and len(copies(rel)) == 2, "Verdrängen löscht nur die SSD-Kopie")
pool["cache"]["read_cache"] = False

# ---------------------------------------------------------------- 7. Lese-Reihenfolge
print("7. Lese-Reihenfolge")
store = {"v": ":".join(BR[u] + "=RW" for u in "ABC")}
calls = []


def fake_read(p):
    paths = {b: u for u, b in BR.items()}
    return [(paths.get(e.split("=")[0]), e) for e in store["v"].split(":")]


def fake_write(p, v):
    calls.append(v)
    store["v"] = v
    return True


pools._read_branches = fake_read
pools._write_branches = fake_write
pools.apply_read_order(pool)
check(calls and calls[-1].split(":")[0].startswith(BR["C"]), "SSD-Mitglied (C) wird zuerst gelesen")
check(all(x.endswith("=RW") for x in calls[-1].split(":")), "Schreibmodus der Zweige bleibt erhalten")
n = len(calls)
pools.apply_read_order(pool)
check(len(calls) == n, "keine unnötige Änderung, wenn die Reihenfolge gleich bleibt")
settings.data["replication"]["read_prefer_awake"] = False
pools.apply_read_order(pool)
check(calls[-1].split(":")[0].startswith(BR["A"]), "ausgeschaltet: ursprüngliche Reihenfolge")
settings.data["replication"]["read_prefer_awake"] = True
# Platte B wurde (z. B. wegen eines Defekts) aus mergerfs entfernt -> darf nicht wieder auftauchen
store["v"] = ":".join(BR[u] + "=RW" for u in "AC")
pools.apply_read_order(pool)
check(BR["B"] not in store["v"] and store["v"].split(":")[0].startswith(BR["C"]),
      "entfernte Platte wird beim Umsortieren nicht wieder aufgenommen")
check(pools.create_policy() == "mfs", "Schreiben standardmäßig auf die Platte mit dem meisten Platz (wie DrivePool)")
settings.data["replication"]["write_spread"] = True
check(pools.create_policy() == "pfrd", "Schreiben verteilen -> pfrd")
settings.data["replication"]["write_spread"] = False

# ---------------------------------------------------------------- 8. mergerfs-Optionen mit Rückfall
print("8. mergerfs-Optionen")
import nas.pools as pools_mod  # noqa: E402
runs = []


def fake_run(cmd, timeout=60, check=False):
    runs.append(cmd[2])
    return (1, "", "invalid option") if "func.readdir" in cmd[2] else (0, "", "")


real_run = pools_mod.run
pools_mod.run = fake_run
code, _, _ = pools_mod._mergerfs(["defaults"] + pools_mod.MERGERFS_TUNING, "/a=RW", "/mp")
pools_mod.run = real_run
check(code == 0 and len(runs) == 2 and "func.readdir" not in runs[1], "unbekannte Option -> ohne sie eingehängt")

# ---------------------------------------------------------------- 9. Keine Log-Flut bei verschwundenen Dateien
print("9. Verschwundene Dateien")
import errno  # noqa: E402
import logging  # noqa: E402
msgs = []


class _H(logging.Handler):
    def emit(self, record):
        if record.levelno >= logging.INFO:
            msgs.append(record.getMessage())


logging.getLogger().addHandler(_H())
logging.getLogger().setLevel(logging.DEBUG)
cache._log_skip(pool, "weg/datei.log", FileNotFoundError(errno.ENOENT, "No such file"))
cache._log_skip(pool, "x.tmp", copyutil.SourceChanged("x"))
check(not msgs, "gelöschte oder gerade geschriebene Cache-Dateien erzeugen keine Log-Meldung")
write(os.path.join(cdir, "da/echt.bin"), b"x")
cache._log_skip(pool, "da/echt.bin", OSError(errno.EIO, "E/A-Fehler"))
check(len(msgs) == 1, "echte Fehler werden weiterhin gemeldet")
os.remove(os.path.join(cdir, "da/echt.bin"))

# ---------------------------------------------------------------- 10. Schlafende Platten nicht wecken
print("10. Sofortkopie bei schlafenden Platten")


class Power:
    def setting(self, disk):
        return {"mode": "spindown", "minutes": 20}


pools.power = Power()
sectors = {"/dev/sdb": 100, "/dev/sdc": 200}
real_sectors = pools_mod._sectors
pools_mod._sectors = lambda dev: sectors.get(dev)
pools.activity.clear()
t = time.time()
check(pools.disk_awake("C", t), "SSD gilt immer als laufend")
check(not pools.disk_awake("A", t), "HDD ohne beobachtete Zugriffe gilt als schlafend")
sectors["/dev/sdb"] += 8
check(pools.disk_awake("A", t + 60), "HDD mit neuen Zugriffen gilt als laufend")
check(pools.disk_awake("A", t + 60 + 19 * 60), "innerhalb ihrer Schlaf-Zeit (20 min) weiterhin laufend")
check(not pools.disk_awake("A", t + 60 + 21 * 60), "nach ihrer Schlaf-Zeit ohne Zugriffe schlafend")
pools_mod._sectors = real_sectors

real_awake = pools.disk_awake
rep.stop.set()                    # Hintergrund-Worker anhalten, hier wird direkt aufgerufen
time.sleep(1.5)
pool["cache"]["instant_wait_min"] = 30
awake_set = set()
pools.disk_awake = lambda u, now=None: u in awake_set
rel = "Backup/AppData/mealie.log"
write(os.path.join(cdir, rel), os.urandom(300 * 1024))
res = cache.instant_copy(pool, rel)
check(hasattr(res, "until") and not copies(rel), "alle Platten schlafen: Sofortkopie wird gesammelt, nichts geweckt")
check(cache.status(pool)["instant"]["waiting"] == 1, "Status zeigt 1 wartende Datei")
awake_set.add("B")
res = cache.instant_copy(pool, rel)
check(copies(rel) == {"B"}, "läuft eine Platte (B), wird sofort dorthin kopiert")
check(cache.status(pool)["instant"]["waiting"] == 0, "danach wartet nichts mehr")
awake_set.clear()
rel = "Backup/AppData/alt.db"
write(os.path.join(cdir, rel), os.urandom(300 * 1024))
check(hasattr(cache.instant_copy(pool, rel), "until"), "neue Datei wartet wieder")
res = later(cache.instant_copy, pool, rel)        # 5 min später
check(hasattr(res, "until") and not copies(rel), "nach 5 min weiterhin gesammelt (Frist 30 min)")
import nas.cache as cm  # noqa: E402
real_t = cm.time
cm.time = _Later(real_t, 31 * 60)
try:
    cache.instant_copy(pool, rel)
finally:
    cm.time = real_t
check(len(copies(rel)) == 1, "nach Ablauf der Frist wird trotzdem kopiert (Platte wird dann geweckt)")
pool["cache"]["instant_wait_min"] = 0
rel = "Backup/AppData/sofort.db"
write(os.path.join(cdir, rel), os.urandom(300 * 1024))
cache.instant_copy(pool, rel)
check(len(copies(rel)) == 1, "Wartezeit 0: immer sofort kopieren")
pools.disk_awake = real_awake

rep.stop.set()
cache.stop.set()
print()
print("FEHLER: " + str(len(FAILS)) if FAILS else "Alle Tests bestanden")
sys.exit(1 if FAILS else 0)
