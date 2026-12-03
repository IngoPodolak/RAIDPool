"""Inhaltssuche: Text aus Dokumenten (PDF, Word, Excel, PowerPoint, Text, HTML, Mails …) in einem eigenen
Suchindex. Welche Ordner durchsucht werden, stellt man je Ordner ein (vererbt wie die Duplizierung).

Schonend für die Platten:
- Welche Dateien neu oder geändert sind, kommt aus dem Dateiverzeichnis (index.db) – kein Durchsuchen der Platten.
- Gelesen wird nur von Platten, die gerade laufen; schlafende werden nie geweckt.
- Viel Arbeit auf einmal (erster Aufbau) nur im Nachtfenster, sonst gebremst; große Kopiervorgänge haben Vorrang.
- Keine Texterkennung (OCR) – gescannte PDFs gehören zu Paperless.
"""
import email
import email.policy
import html
import logging
import os
import re
import sqlite3
import subprocess
import threading
import time
import zipfile

from . import config
from .index import parent_of

log = logging.getLogger("nas")

DB = os.path.join(config.DATA_DIR, "fulltext.db")
EXT = {"pdf", "docx", "docm", "doc", "xlsx", "xlsm", "xls", "pptx", "ppt", "odt", "ods", "odp", "rtf", "txt", "md",
       "csv", "log", "html", "htm", "xml", "json", "eml", "msg", "epub"}
MAX_TEXT = 1_500_000          # Zeichen je Dokument
BACKLOG_DAY = 150             # so viele Dokumente dürfen tagsüber auf einmal gelesen werden
SCHEMA = """
CREATE TABLE IF NOT EXISTS docs (id INTEGER PRIMARY KEY, pool TEXT NOT NULL, path TEXT NOT NULL, size INTEGER,
  mtime INTEGER, status TEXT, chars INTEGER, t INTEGER, UNIQUE(pool, path));
CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(name, body, tokenize='unicode61 remove_diacritics 2', prefix='3');
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


def ext_of(path):
    n = path.rsplit("/", 1)[-1]
    return n.rsplit(".", 1)[-1].lower() if "." in n else ""


def effective(path, rules, default=False):
    """Inhaltssuche für einen Ordner: nächster Elternordner mit eigener Einstellung gewinnt."""
    p = path
    while True:
        if p in rules:
            return bool(rules[p])
        if not p:
            return bool(default)
        p = parent_of(p)


# ---------------------------------------------------------------- Text herausziehen
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"[ \t\r\f\v]+")


def _clean(s):
    s = html.unescape(_TAG.sub(" ", s))
    s = _WS.sub(" ", s)
    return re.sub(r"\n\s*\n+", "\n", s).strip()


def _run(cmd, timeout=90):
    r = subprocess.run(["nice", "-n", "19", "ionice", "-c", "3"] + cmd, capture_output=True, timeout=timeout)
    return r.stdout.decode("utf-8", "replace")


def _zip_text(full, members):
    out = []
    with zipfile.ZipFile(full) as z:
        names = z.namelist()
        for pat in members:
            for n in sorted(x for x in names if re.fullmatch(pat, x)):
                if z.getinfo(n).file_size > 50_000_000:
                    continue
                xml = z.read(n).decode("utf-8", "replace")
                xml = re.sub(r"</(w:p|a:p|text:p|text:h|row|si)>", "\n", xml)
                xml = re.sub(r"<(w:tab|text:tab)[^>]*/>", "\t", xml)
                out.append(_clean(xml))
                if sum(len(x) for x in out) > MAX_TEXT:
                    return "\n".join(out)
    return "\n".join(out)


def _read_plain(full, limit=8_000_000):
    with open(full, "rb") as fh:
        raw = fh.read(limit)
    for enc in ("utf-8", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", "replace")


def _rtf(s):
    s = re.sub(r"\\'([0-9a-fA-F]{2})", lambda m: bytes([int(m.group(1), 16)]).decode("cp1252", "replace"), s)
    s = re.sub(r"\\u(-?\d+)\??", lambda m: chr(int(m.group(1)) % 65536), s)
    s = re.sub(r"\\par[d]?\b", "\n", s)
    s = re.sub(r"\\[a-zA-Z]+-?\d* ?|[{}]", "", s)
    return _clean(s)


def _eml(full):
    with open(full, "rb") as fh:
        msg = email.message_from_binary_file(fh, policy=email.policy.default)
    parts = [f"{msg.get('subject', '')}\n{msg.get('from', '')}\n{msg.get('to', '')}"]
    for p in msg.walk():
        if p.get_content_type() in ("text/plain", "text/html"):
            try:
                c = p.get_content()
            except Exception:  # noqa: BLE001
                continue
            parts.append(_clean(c) if p.get_content_type() == "text/html" else c)
    return "\n".join(parts)


def _utf16_runs(full, limit=20_000_000):
    """Outlook .msg und alte Office-Dateien ohne Werkzeug: lesbare UTF-16- und Text-Stücke."""
    with open(full, "rb") as fh:
        raw = fh.read(limit)
    runs = re.findall(rb"(?:[\x20-\x7e\xa0-\xff]\x00){4,}", raw)
    text = "\n".join(r.decode("utf-16le", "replace") for r in runs)
    if len(text) < 200:
        text += "\n" + "\n".join(r.decode("cp1252", "replace") for r in re.findall(rb"[\x20-\x7e\xa0-\xff]{6,}", raw))
    return text


def extract(full):
    e = ext_of(full)
    if e == "pdf":
        return _run(["pdftotext", "-q", "-enc", "UTF-8", "-l", "300", full, "-"])
    if e in ("docx", "docm"):
        return _zip_text(full, [r"word/document\.xml", r"word/(header|footer|footnotes)\d*\.xml"])
    if e in ("xlsx", "xlsm"):
        return _zip_text(full, [r"xl/sharedStrings\.xml", r"xl/worksheets/sheet\d+\.xml"])
    if e == "pptx":
        return _zip_text(full, [r"ppt/slides/slide\d+\.xml", r"ppt/notesSlides/notesSlide\d+\.xml"])
    if e in ("odt", "ods", "odp"):
        return _zip_text(full, [r"content\.xml"])
    if e == "epub":
        return _zip_text(full, [r".*\.x?html?"])
    if e == "doc":
        for tool in (["antiword", "-w", "0", full], ["catdoc", "-w", full]):
            if _which(tool[0]):
                return _run(tool)
        return _utf16_runs(full)
    if e == "xls":
        return _run(["xls2csv", "-q0", full]) if _which("xls2csv") else _utf16_runs(full)
    if e == "ppt":
        return _run(["catppt", full]) if _which("catppt") else _utf16_runs(full)
    if e == "msg":
        return _utf16_runs(full)
    if e == "eml":
        return _eml(full)
    if e == "rtf":
        return _rtf(_read_plain(full))
    if e in ("html", "htm", "xml"):
        return _clean(_read_plain(full))
    return _read_plain(full)


_which_cache = {}


def _which(tool):
    if tool not in _which_cache:
        import shutil  # noqa: PLC0415
        _which_cache[tool] = bool(shutil.which(tool))
    return _which_cache[tool]


# ---------------------------------------------------------------- Dienst
class FullText:
    def __init__(self, app):
        self.app = app
        self.settings = app.settings
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.state = {"running": False, "current": None, "last": None, "pending": 0, "waiting_disks": 0,
                      "done": 0, "errors": 0, "now": False}
        self._awake = {}
        self._init_db()

    # ---------- Datenbank
    def _db(self):
        db = sqlite3.connect(DB, timeout=30)
        db.execute("PRAGMA journal_mode=WAL")
        return db

    def _init_db(self):
        try:
            os.makedirs(os.path.dirname(DB), exist_ok=True)
            with self._db() as db:
                db.executescript(SCHEMA)
        except sqlite3.Error as err:
            log.warning("Inhaltssuche: Datenbank nicht verfügbar: %s", err)

    # ---------- Einstellungen
    def cfg(self):
        c = {"enabled": True, "max_mb": 50, "night_start": "01:00", "night_end": "06:00", "interval_min": 15}
        c.update(self.settings.data.get("fulltext") or {})
        return c

    def set_cfg(self, body):
        with self.settings.lock:
            c = self.cfg()
            for k in ("enabled",):
                if k in body:
                    c[k] = bool(body[k])
            for k in ("max_mb", "interval_min"):
                if k in body:
                    c[k] = max(1, int(body[k]))
            for k in ("night_start", "night_end"):
                if k in body and re.fullmatch(r"\d\d:\d\d", str(body[k])):
                    c[k] = body[k]
            self.settings.data["fulltext"] = c
            self.settings.save()
        self.wake.set()
        return self.status()

    def folder(self, pid, path):
        pool = self.settings.pool(pid)
        if not pool:
            raise ValueError("Pool nicht gefunden")
        rules = pool.get("fulltext") or {}
        path = path.strip("/")
        return {"own": rules.get(path) if path in rules else None,
                "effective": effective(path, rules, pool.get("fulltext_default", False)),
                "inherited": effective(parent_of(path), rules, pool.get("fulltext_default", False)) if path else bool(pool.get("fulltext_default", False))}

    def set_folder(self, pid, path, value):
        """value: True (an), False (aus) oder None (wie Elternordner)."""
        path = (path or "").strip("/")
        with self.settings.lock:
            pool = self.settings.pool(pid)
            if not pool:
                raise ValueError("Pool nicht gefunden")
            rules = pool.setdefault("fulltext", {})
            if value is None:
                rules.pop(path, None)
            else:
                rules[path] = bool(value)
            self.settings.save()
        self.wake.set()
        return self.folder(pid, path)

    def rules_for(self, pid):
        pool = self.settings.pool(pid) or {}
        return pool.get("fulltext") or {}, bool(pool.get("fulltext_default", False))

    def renamed(self, pid, old, new):
        """Ordner umbenannt/verschoben: Einstellungen und schon gelesene Texte mitnehmen (nichts neu lesen)."""
        old, new = old.strip("/"), new.strip("/")
        with self.settings.lock:
            pool = self.settings.pool(pid)
            rules = (pool or {}).get("fulltext") or {}
            for k in [k for k in list(rules) if k == old or k.startswith(old + "/")]:
                rules.setdefault(new + k[len(old):], rules.pop(k))
            if pool and rules:
                self.settings.save()
        try:
            with self._db() as db:
                rows = db.execute("SELECT id, path FROM docs WHERE pool=? AND (path=? OR (path>=? AND path<?))",
                                  (pid, old, old + "/", old + "0")).fetchall()
                for rid, p in rows:
                    np_ = new + p[len(old):]
                    db.execute("DELETE FROM docs WHERE pool=? AND path=?", (pid, np_))
                    db.execute("UPDATE docs SET path=? WHERE id=?", (np_, rid))
                    db.execute("UPDATE fts SET name=? WHERE rowid=?", (np_.rsplit("/", 1)[-1], rid))
        except sqlite3.Error as err:
            log.warning("Inhaltssuche: Umbenennung nicht übernommen: %s", err)

    # ---------- Suche
    @staticmethod
    def _query(q):
        words = re.findall(r"[\w\-]+", q or "", re.UNICODE)[:8]
        return " AND ".join(f'"{w}"*' if len(w) >= 3 else f'"{w}"' for w in words)

    def search(self, q, pool=None, prefix="", limit=50, offset=0):
        fq = self._query(q)
        if not fq:
            return {"items": [], "total": 0}
        sql = ("SELECT d.pool, d.path, d.size, d.mtime, snippet(fts, 1, '[[', ']]', ' … ', 18), bm25(fts, 4.0, 1.0) "
               "FROM fts JOIN docs d ON d.id = fts.rowid WHERE fts MATCH ?")
        args = [fq]
        if pool:
            sql += " AND d.pool=?"
            args.append(pool)
        if prefix:
            p = prefix.strip("/")
            sql += " AND d.path>=? AND d.path<?"
            args += [p + "/", p + "0"]
        sql += " ORDER BY 6 LIMIT ? OFFSET ?"
        args += [min(int(limit), 500), int(offset)]
        try:
            with self._db() as db:
                rows = db.execute(sql, args).fetchall()
        except sqlite3.Error as err:
            raise ValueError(f"Suche nicht möglich: {err}") from err
        return {"items": [{"pool": r[0], "path": r[1], "name": r[1].rsplit("/", 1)[-1], "size": r[2], "mtime": r[3],
                           "snippet": r[4]} for r in rows], "query": q}

    def text_of(self, pid, path, limit=200_000):
        """Gespeicherter Text eines Dokuments (ohne Plattenzugriff) – oder None."""
        with self._db() as db:
            r = db.execute("SELECT f.body FROM docs d JOIN fts f ON f.rowid=d.id WHERE d.pool=? AND d.path=?",
                           (pid, path.strip("/"))).fetchone()
        return (r[0] or "")[:limit] if r else None

    # ---------- Status
    def status(self):
        out = dict(self.state)
        out["cfg"] = self.cfg()
        try:
            with self._db() as db:
                out["docs"] = db.execute("SELECT COUNT(*) FROM docs WHERE status='ok'").fetchone()[0]
                out["empty"] = db.execute("SELECT COUNT(*) FROM docs WHERE status='empty'").fetchone()[0]
                out["failed"] = db.execute("SELECT COUNT(*) FROM docs WHERE status='error'").fetchone()[0]
                out["chars"] = db.execute("SELECT COALESCE(SUM(chars),0) FROM docs").fetchone()[0]
        except sqlite3.Error:
            pass
        size = 0
        for suf in ("", "-wal", "-shm"):
            try:
                size += os.path.getsize(DB + suf)
            except OSError:
                pass
        out["db_bytes"] = size
        out["tools"] = {"pdf": _which("pdftotext"), "doc": _which("antiword") or _which("catdoc")}
        out["folders"] = sum(1 for p in self.settings.data.get("pools", []) for v in (p.get("fulltext") or {}).values() if v)
        return out

    def start_now(self):
        """„Jetzt aufbauen“: Nachtfenster einmalig nicht abwarten (schlafende Platten werden trotzdem nicht geweckt)."""
        self.state["now"] = True
        self.wake.set()
        return self.status()

    # ---------- Abgleich
    def _night(self):
        c = self.cfg()
        hm = time.strftime("%H:%M")
        s, e = c["night_start"], c["night_end"]
        return (s <= hm < e) if s <= e else (hm >= s or hm < e)

    def _disk_awake(self, uuid):
        if config.DEV:
            return True
        t, v = self._awake.get(uuid, (0, False))
        if time.time() - t < 60:
            return v
        disk, _ = self.app.disks.partition(uuid)
        v = bool(disk) and (disk.get("network") or self.app.metacache.awake(disk["path"]))
        self._awake[uuid] = (time.time(), v)
        return v

    def _candidates(self, pool):
        rules, default = pool.get("fulltext") or {}, pool.get("fulltext_default", False)
        if not default and not any(rules.values()):
            return {}
        maxb = self.cfg()["max_mb"] * 1_000_000
        out = {}
        from . import index as ix  # noqa: PLC0415
        db = sqlite3.connect(f"file:{ix.config.INDEX_DB}?mode=ro", uri=True, timeout=30)
        try:
            cache = {}
            for path, size, mtime, disks in db.execute("SELECT path, size, mtime, disks FROM files WHERE pool=?", (pool["id"],)):
                if ext_of(path) not in EXT or (size or 0) > maxb:
                    continue
                d = parent_of(path)
                if d not in cache:
                    cache[d] = effective(d, rules, default)
                if cache[d]:
                    out[path] = (size or 0, mtime or 0, (disks or "").split(",") if disks else [])
        finally:
            db.close()
        return out

    def _locate(self, pool, rel, disks):
        """Pfad auf einer laufenden Platte (oder im SSD-Cache) – sonst None (später erneut)."""
        cache = getattr(self.app, "cache", None)
        try:
            if cache and cache.active(pool):
                cdir = self.app.rep._cache_dir(pool)
                if cdir and os.path.isfile(os.path.join(cdir, rel)):
                    return os.path.join(cdir, rel)
        except Exception:  # noqa: BLE001
            pass
        for uuid, branch, ok in self.app.pools.branches(pool):
            if not ok or (disks and uuid not in disks):
                continue
            if not self._disk_awake(uuid):
                continue
            full = os.path.join(branch, rel)
            if os.path.isfile(full):
                return full
        if config.DEV:
            full = os.path.join(self.app.pools.mountpoint(pool), rel)
            return full if os.path.isfile(full) else None
        return None

    def run_once(self):
        if not self.cfg()["enabled"]:
            return
        self.state["running"] = True
        try:
            for pool in list(self.settings.data.get("pools", [])):
                if not self.app.pools.is_mounted(pool):
                    continue
                self._sync_pool(pool)
        finally:
            self.state.update(running=False, current=None, last=int(time.time()))

    def _sync_pool(self, pool):
        pid = pool["id"]
        want = self._candidates(pool)
        with self._db() as db:
            have = {p: (s, m, st) for p, s, m, st in db.execute("SELECT path, size, mtime, status FROM docs WHERE pool=?", (pid,))}
            gone = [p for p in have if p not in want]
            for i in range(0, len(gone), 500):
                part = gone[i:i + 500]
                q = ",".join("?" * len(part))
                ids = [r[0] for r in db.execute(f"SELECT id FROM docs WHERE pool=? AND path IN ({q})", [pid] + part)]
                db.executemany("DELETE FROM fts WHERE rowid=?", [(x,) for x in ids])
                db.execute(f"DELETE FROM docs WHERE pool=? AND path IN ({q})", [pid] + part)
        todo = [(p, v) for p, v in want.items() if p not in have or have[p][0] != v[0] or have[p][1] != v[1]]
        todo.sort(key=lambda x: -x[1][1])            # neueste zuerst
        self.state["pending"] = len(todo)
        if not todo:
            return
        night, now = self._night(), self.state.get("now")
        budget = len(todo) if night or now else BACKLOG_DAY
        waiting = 0
        for path, (size, mtime, disks) in todo:
            if budget <= 0 or self.app.stop.is_set():
                break
            rep = getattr(self.app, "rep", None)
            if rep and rep.copy_active():
                time.sleep(5)
                continue
            full = self._locate(pool, path, disks)
            if not full:
                waiting += 1
                continue
            self.state["current"] = path
            self._index_one(pid, path, full, size, mtime)
            self.state["pending"] -= 1
            budget -= 1
            time.sleep(0.02 if night or now else 0.3)
        self.state["waiting_disks"] = waiting
        if night or now:
            self.state["now"] = False

    def _index_one(self, pid, path, full, size, mtime):
        status, text = "ok", ""
        try:
            text = (extract(full) or "")[:MAX_TEXT]
            text = text.replace("\x00", "").replace("\x0c", "\n")
            if len(text.strip()) < 20:
                status = "empty"           # z. B. gescanntes PDF ohne Text
            self.state["done"] += 1
        except subprocess.TimeoutExpired:
            status = "error"
        except Exception as err:  # noqa: BLE001
            status = "error"
            log.debug("Inhaltssuche: %s nicht lesbar: %s", path, err)
        if status == "error":
            self.state["errors"] += 1
        name = path.rsplit("/", 1)[-1]
        with self._db() as db:
            old = db.execute("SELECT id FROM docs WHERE pool=? AND path=?", (pid, path)).fetchone()
            if old:
                db.execute("DELETE FROM fts WHERE rowid=?", (old[0],))
                db.execute("UPDATE docs SET size=?, mtime=?, status=?, chars=?, t=? WHERE id=?",
                           (size, mtime, status, len(text), int(time.time()), old[0]))
                rid = old[0]
            else:
                rid = db.execute("INSERT INTO docs (pool, path, size, mtime, status, chars, t) VALUES (?,?,?,?,?,?,?)",
                                 (pid, path, size, mtime, status, len(text), int(time.time()))).lastrowid
            db.execute("INSERT INTO fts (rowid, name, body) VALUES (?,?,?)", (rid, name, text if status == "ok" else ""))

    def loop(self, stop):
        self.wake.wait(90)   # nach dem Start erst einmal Ruhe (außer „Jetzt aufbauen“)
        self.wake.clear()
        while not stop.is_set():
            try:
                self.run_once()
            except Exception as err:  # noqa: BLE001
                log.warning("Inhaltssuche: %s", err)
            self.wake.wait(self.cfg()["interval_min"] * 60)
            self.wake.clear()
