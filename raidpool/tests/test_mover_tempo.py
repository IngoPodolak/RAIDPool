"""Mover: viele kleine Dateien auf fünf Platten – darf nicht für jede Datei die ganze Liste durchsuchen."""
import os
import pathlib
import sys
import tempfile
import threading
import time

os.environ.setdefault("NAS_DEV", "1")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "rootfs/opt/nas"))
from nas import cache as c  # noqa: E402


class Rep:
    scrub = None

    def cfg(self):
        return {"min_free_gb": 0, "verify_copies": True}

    def _target(self, pool, rel):
        return 2

    def _ignore_path(self, *a):
        pass


def test_mover_tempo():
    n = 3000
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "ssd")
        os.makedirs(src)
        members = []
        for i in range(5):
            b = os.path.join(tmp, f"d{i}")
            os.makedirs(b)
            members.append({"uuid": f"u{i}", "branch": b, "free": 1e12 - i * 1e9})
        todo = []
        for i in range(n):
            with open(os.path.join(src, f"f{i}.jpg"), "wb") as fh:
                fh.write(b"%d" % i)
            todo.append((f"f{i}.jpg", 5))
        mv = object.__new__(c.CacheManager)
        mv.rep, mv.stop, mv.paused_reason, mv.on_moved = Rep(), threading.Event(), None, None
        mv.shadows, mv.waiting = {}, set()
        old, c.cache_dir = c.cache_dir, lambda pool: src
        calls = [0]
        real = os.path.exists

        def counted(p):
            calls[0] += 1
            return real(p)
        c.os.path.exists = counted
        st = {"active": [], "done": 0, "moved_bytes": 0, "current": None}
        t = time.time()
        try:
            mv._move_parallel({"id": "p"}, todo, members, st)
        finally:
            c.os.path.exists, c.cache_dir = real, old
        assert st["done"] == n and not os.listdir(src)
        for i in range(n):
            assert sum(real(os.path.join(m["branch"], f"f{i}.jpg")) for m in members) == 2
        print(f"{n} Dateien, {calls[0] / n:.0f} Plattenabfragen je Datei, {time.time() - t:.1f} s")
        assert calls[0] < n * 5 * c.SCAN_AHEAD * 6


if __name__ == "__main__":
    test_mover_tempo()
