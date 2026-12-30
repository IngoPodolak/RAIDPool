"""Dateien aus dem Browser an Paperless übergeben: Stücke, Ablageort, Ablehnungen (neutrale Testdaten).

    python3 raidpool/tests/test_paperless_ablage.py
"""
import io, os, sys, tempfile, threading, types
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "rootfs", "opt", "nas"))
from nas import paperless as P
P.INBOX_DIR = os.path.join(tempfile.mkdtemp(), "in")

class Lib(P.Paperless):
    def __init__(self):
        super().__init__(types.SimpleNamespace(settings=types.SimpleNamespace(data={}, lock=threading.RLock()))); self.sent = []
        self.tags = {7: {"id": 7, "name": "Haus", "color": "", "text": "", "inbox": False}}; self.docs = {1: {"id": 1, "title": "A", "created": 1, "added": 1, "modified": 1, "corr": None, "type": None, "tags": [7], "orig": "a.pdf", "arch": True}}
    def ensure_sync(self, wait=False): pass
    def _req(self, e, **k): self.sent.append((e, k["form"][0])); return "ok"
def bad(fn, *a):
    try: fn(*a)
    except ValueError: return True
l = Lib(); r = lambda b: io.BytesIO(b)
assert l.receive("", "brief.pdf", 0, 6, r(b"abc"), 3, True) == {"offset": 3} and not l.sent
assert l.receive("", "brief.pdf", 0, 6, r(b"abc"), 3) == {"offset": 3}, "Doppeltes Stück wird nicht angehängt"
assert l.receive("", "brief.pdf", 3, 6, r(b"def"), 3)["done"] and b"abcdef" in l.sent[0][1] and b'filename="brief.pdf"' in l.sent[0][1]
assert os.listdir(P.INBOX_DIR) == []
assert l.receive("Tags/Haus", "b.jpg", 0, 1, r(b"x"), 1, True)["done"] and b'name="tags"\r\n\r\n7' in l.sent[1][1]
assert bad(l.receive, "", "x.exe", 0, 1, r(b"x"), 1) and bad(l.receive, "", "x.pdf", 0, 0, r(b""), 0) and bad(l.receive, "", "x.pdf", 0, 1, r(b"xyz"), 3) and bad(l.receive, "Jahre/2026", "x.pdf", 0, 1, r(b"x"), 1)
assert len(l.sent) == 2
print("ok")
