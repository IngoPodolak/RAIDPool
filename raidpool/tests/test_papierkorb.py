"""Papierkorb der Duplikatsuche: Löschvorgänge zusammenfassen, behaltene Dateien anzeigen (neutrale Testdaten).

    python3 raidpool/tests/test_papierkorb.py
"""
import os, sys, json, shutil
os.environ["NAS_DEV"]="1"; os.environ["NAS_ROOT"]="/tmp/rp-trash"
shutil.rmtree("/tmp/rp-trash", ignore_errors=True); os.makedirs("/tmp/rp-trash/data")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "rootfs", "opt", "nas"))
from nas import dupes as D
br="/tmp/rp-trash/disk1"
def mk(stamp, rel, n=5):
    p=os.path.join(br,".nas-trash",stamp,rel); os.makedirs(os.path.dirname(p),exist_ok=True); open(p,"wb").write(b"x"*n)
mk("20261204-000815","Medien/anna/a (2).mp4"); mk("20261204-000817","Medien/anna/b-Ab3dE9xQ.mp4",7); mk("20261128-125144","alt/c.txt")
d=D.DupeFinder.__new__(D.DupeFinder)
d.roots=lambda: [br]; d._branch_pools=lambda: {br:"p1"}
class St: 
    def pool(self,i): return {"name":"Pool"}
d.settings=St()
import threading, sqlite3
d.lock=threading.Lock(); d.db=sqlite3.connect(":memory:"); d.db.row_factory=sqlite3.Row
d.db.execute("CREATE TABLE files (pool,path,size)"); d.db.execute("INSERT INTO files VALUES ('p1','Medien/anna/b.mp4',7)")
d._write_kept("20261204-000815",[{"pool":"p1","path":"Medien/anna/a (2).mp4","size":5,"kept":["Medien/anna/a.mp4"]}])
t=d._trash_list()
assert len(t["batches"])==2, t
run=t["batches"][0]; assert run["stamps"]==["20261204-000815","20261204-000817"] and run["files"]==2 and run["kept_log"], run
k=d.trash_kept(run["stamps"])
by={r["path"]:r for r in k["items"]}
assert by["Medien/anna/a (2).mp4"]["kept"]==["Medien/anna/a.mp4"] and not by["Medien/anna/a (2).mp4"]["guess"]
assert by["Medien/anna/b-Ab3dE9xQ.mp4"]["kept"]==["Medien/anna/b.mp4"] and by["Medien/anna/b-Ab3dE9xQ.mp4"]["guess"]
assert d.trash_kept(run["stamps"],search="Ab3d")["total"]==1 and d.trash_kept(run["stamps"],search="a.mp4")["total"]==1
d.options={"read_only":False}; d.trash_gen=0
r=d.trash_action(None,"restore",["Medien/anna/a (2).mp4"],stamps=["20261204-000815"])
assert r["done"]==1 and os.path.exists(os.path.join(br,"Medien/anna/a (2).mp4"))
print("Alle Tests bestanden")
