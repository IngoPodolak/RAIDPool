"""Die Warteschlange der Duplizierung übersteht Neustarts (Testmodus, neutrale Testdaten).

    python3 raidpool/tests/test_warteschlange.py
"""
import json, os, shutil, sys, threading, time
R = "/tmp/rp-queue"
os.environ["NAS_DEV"] = "1"; os.environ["NAS_ROOT"] = R
shutil.rmtree(R, ignore_errors=True)
for d in ("data", "config", "mnt/nas/disks", "mnt/nas/pools"): os.makedirs(f"{R}/{d}")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "rootfs", "opt", "nas"))
from nas import config, replicate as M

class Index:
    def __init__(self): self.gone = []
    def upsert_file(self, *a, **k): pass
    def delete_file(self, pid, rel): self.gone.append(rel)
    def aggregate(self, pool): pass
class Pools:
    ok = {"A": True, "B": True}
    def branches(self, pool): return [(u, f"{R}/mnt/nas/disks/{u}", self.ok[u]) for u in "AB"]
    def mountpoint(self, pool): return f"{R}/mnt/nas/disks/A"
    def space_ok(self, *a): return True
settings = config.Settings(); pool = {"id": "p", "name": "P", "default_target": 2, "targets": {}, "members": []}
settings.data["pools"] = [pool]; settings.data["replication"] = {"min_free_gb": 0}
pools = Pools(); Q = f"{R}/data/replication_queue.json"; S = f"{R}/data/replication_state.json"
def new():
    r = M.Replicator(dict(config.DEFAULT_OPTIONS, read_only=False), settings, pools, Index())
    r.members = lambda p: [{"uuid": u, "branch": b, "free": 1e12, "writable": True, "name": u} for u, b, ok in pools.branches(p) if ok]
    r._target = lambda p, rel: 2; r._disk_label = lambda u: u
    return r
P = lambda u, rel: f"{R}/mnt/nas/disks/{u}/{rel}"
def put(u, rel, text, mtime=None):
    os.makedirs(os.path.dirname(P(u, rel)), exist_ok=True); open(P(u, rel), "w").write(text)
    if mtime: os.utime(P(u, rel), (mtime, mtime))
def run(r, until, sec=15):
    with r.lock:
        for v in r.queue.values(): v[0] = 0
    t = threading.Thread(target=r.worker_loop, daemon=True); t.start(); end = time.time() + sec
    while time.time() < end and not until(): time.sleep(.05)
    ok = until(); r.stop.set(); t.join(10); return ok
def restart(r): r.stop.set(); r.mark_clean(); n = new(); assert n.restore_queue(); return n

# Vor dem Einlesen darf nichts überschrieben werden; ohne Datei meldet restore_queue False
r = new(); r.enqueue("p", "früh.txt"); assert r.save_queue(force=True) and not os.path.exists(Q)
assert r.restore_queue() is False
# Aufträge, laufender Stapel und Umbenennungen bleiben erhalten, auch mit ungewöhnlichen Namen
odd = os.fsdecode(b"Umlaut-\xff.txt"); r.enqueue("p", odd, "A"); r.working[("p", "läuft.txt")] = [0, "B"]; r.rename_fix.append(("p", "alt", "neu", 5))
n = restart(r)
assert set(n.queue) == {("p", "früh.txt"), ("p", odd), ("p", "läuft.txt")} == n.restored and n.queue[("p", odd)][1] == "A" and n.rename_fix[0][:3] == ("p", "alt", "neu")
assert json.load(open(S))["running"] is False
# Kopie wird nach dem Neustart nachgeholt, danach ist die Liste leer
r = new(); r.restore_queue(); r.queue.clear(); r.rename_fix.clear()
put("A", "Filme/a.txt", "eins"); r.enqueue("p", "Filme/a.txt", "A"); r = restart(r)
assert run(r, lambda: os.path.exists(P("B", "Filme/a.txt")) and not r.working); r = restart(r); assert not r.queue
# Zuletzt geschriebene Kopie gewinnt, auch mit älterem Dateidatum …
put("B", "x.txt", "alter Inhalt", 2e9 - 5e8); time.sleep(.05); put("A", "x.txt", "neu", 1e9)
r.enqueue("p", "x.txt", "A"); r = restart(r); assert run(r, lambda: open(P("B", "x.txt")).read() == "neu"); r = restart(r)
# … eine überholte Vorlage überschreibt aber nichts Neueres
put("A", "y.txt", "alt", 1e9); r.enqueue("p", "y.txt", "A"); r = restart(r); time.sleep(.05); put("B", "y.txt", "viel neuer")
assert run(r, lambda: open(P("A", "y.txt")).read() == "viel neuer"); r = restart(r)
# Platte fehlt nach dem Start: warten statt „gelöscht“
put("A", "z.txt", "zz"); r.enqueue("p", "z.txt", "A"); r = restart(r); pools.ok = {"A": False, "B": True}
assert run(r, lambda: r.queue.get(("p", "z.txt"), [0])[0] > time.time() + 500) and r.index.gone == []
r = restart(r); pools.ok = {"A": True, "B": True}; assert run(r, lambda: os.path.exists(P("B", "z.txt"))); r = restart(r)
# Abbruch mitten im Stapel verliert nichts
for i in range(5): r.enqueue("p", f"s{i}")
calls = []
def broken(*a): calls.append(a); raise InterruptedError
r.fix_file = broken; assert run(r, lambda: len(calls) >= 1); assert len({**r.queue, **r.working}) == 5; r = restart(r); assert len(r.queue) == 5
# Lässt sich nichts sichern, gilt der Lauf nicht als sauber beendet
r.save_state(running=True); r._queue_path = lambda: R + "/gibtsnicht/q.json"; r.mark_clean(); assert json.load(open(S))["running"] is True
# Kaputte Datei stört den Start nicht
open(Q, "w").write("{kaputt"); r = new(); assert r.restore_queue() is False and r.queue_loaded
# Erster Start nach dem Update: Abgleich wird fürs nächste Zeitfenster fällig, danach nicht mehr
os.remove(Q); r = new(); r.save_state(running=False, last_full=int(time.time())); r.stop.set(); r.scheduler_loop()
assert time.time() - r.state()["last_full"] >= 7 * 86400 - 10
r.mark_clean(); r.save_state(last_full=int(time.time())); r = new(); r.stop.set(); r.scheduler_loop(); assert time.time() - r.state()["last_full"] < 60
# Regelmäßiges Sichern: nur bei Änderung und höchstens einmal pro Minute
r = new(); r.restore_queue(); r.save_queue(); m = os.stat(Q).st_mtime_ns; r.enqueue("p", "neu"); r.save_queue(); assert os.stat(Q).st_mtime_ns == m
r.queue_saved = (r.queue_saved[0], 0); r.save_queue(); assert os.stat(Q).st_mtime_ns != m
print("Alle Tests bestanden")
