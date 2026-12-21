"""Übertragungen auf diesem PC (Kopieren, Herunterladen, Hochladen, Offline) – erscheinen in der Oberfläche
neben den Aufträgen des Servers."""
import threading
import time
import uuid

_lock = threading.Lock()
JOBS = {}
listeners = []   # f(list) – die Fenster zeigen den Stand


class Cancelled(Exception):
    pass


class Job:
    def __init__(self, kind, name, dest=""):
        self.id = "L" + uuid.uuid4().hex[:8]
        self.kind, self.name, self.dest = kind, name, dest
        self.bytes = self.total = self.files = self.total_files = 0
        self.state, self.error, self.note = "wartet", None, None
        self.t0 = time.time()
        self.cancel = False
        self.finished = None
        with _lock:
            JOBS[self.id] = self
        push()

    def add(self, n):
        if self.cancel:
            raise Cancelled()
        self.bytes += n
        _throttled()

    def file_done(self):
        self.files += 1
        _throttled()

    def run(self, fn):
        def go():
            self.state = "läuft"
            self.t0 = time.time()
            push()
            try:
                fn(self)
                self.state = "fertig"
            except Cancelled:
                self.state = "abgebrochen"
            except Exception as err:  # noqa: BLE001
                self.state, self.error = "fehler", str(err)
            self.finished = time.time()
            push()
        threading.Thread(target=go, daemon=True, name="job-" + self.id).start()
        return self

    def public(self):
        sec = time.time() - self.t0
        return {"id": self.id, "kind": self.kind, "name": self.name, "dest": self.dest, "bytes": self.bytes,
                "total": self.total or None, "files": self.files, "total_files": self.total_files,
                "state": "abgebrochen" if self.cancel and self.state == "läuft" else self.state,
                "error": self.error, "skipped": getattr(self, "skipped", 0),
                "note": self.note or (f"fertig · {self.skipped} schon vorhanden, übersprungen" if self.state == "fertig" and getattr(self, "skipped", 0) else None),
                "speed": int(self.bytes / sec) if self.state == "läuft" and sec > 1 else 0}


_last = [0.0]


def _throttled():
    if time.time() - _last[0] > 0.7:
        push()


def snapshot():
    now = time.time()
    with _lock:
        for k, j in list(JOBS.items()):
            if j.state in ("fertig", "abgebrochen") and j.finished and now - j.finished > 8:
                del JOBS[k]
        return [j.public() for j in sorted(JOBS.values(), key=lambda j: j.t0)]


def push():
    _last[0] = time.time()
    lst = snapshot()
    for f in list(listeners):
        try:
            f(lst)
        except Exception:  # noqa: BLE001
            pass


def cancel(jid):
    j = JOBS.get(jid)
    if j:
        j.cancel = True
    push()


def clear_done():
    with _lock:
        for k, j in list(JOBS.items()):
            if j.state not in ("läuft", "wartet"):
                del JOBS[k]
    push()
