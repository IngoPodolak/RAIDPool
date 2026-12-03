"""Archive wie Ordner ansehen (ZIP, 7z, RAR, TAR) – ohne sie zu entpacken.

Pfade gehen einfach weiter in das Archiv hinein: „Urlaub.zip/Fotos/bild.jpg“. Die Liste kommt aus dem
Inhaltsverzeichnis, einzelne Dateien werden beim Öffnen in einen Zwischenspeicher geholt (nur diese eine).
"""
import os
import re
import shutil
import subprocess
import tarfile
import threading
import time
import zipfile
import hashlib

ARCH_RE = re.compile(r"\.(zip|7z|rar|tar|tgz|tbz2|txz|tar\.gz|tar\.bz2|tar\.xz)$", re.IGNORECASE)
CACHE = "/data/archive-view"
_lk = threading.Lock()
_toc = {}   # (Pfad, Größe, Zeit) → Einträge


def _7z():
    return shutil.which("7z") or shutil.which("7zz") or shutil.which("7za")


def split(base, path):
    """„a/b.zip/c/d“ → (voller Archivpfad, „c/d“) – oder None, wenn kein Archiv im Pfad steckt."""
    parts = [p for p in (path or "").split("/") if p]
    full = base
    for i, p in enumerate(parts):
        full = os.path.join(full, p)
        if os.path.isfile(full):
            if ARCH_RE.search(p):
                real = os.path.realpath(full)
                if real == base or real.startswith(base + os.sep):
                    return full, "/".join(parts[i + 1:])
            return None
        if not os.path.isdir(full):
            return None
    return None


def entries(full):
    """Inhaltsverzeichnis: Liste von (Pfad, ist_Ordner, Größe, Zeit)."""
    st = os.stat(full)
    key = (full, st.st_size, int(st.st_mtime))
    with _lk:
        if key in _toc:
            return _toc[key]
    out = []
    low = full.lower()
    try:
        if zipfile.is_zipfile(full):
            with zipfile.ZipFile(full) as z:
                for m in z.infolist():
                    n = m.filename.replace("\\", "/").strip("/")
                    if n:
                        out.append((n, m.is_dir(), m.file_size, int(time.mktime(m.date_time + (0, 0, -1)))))
        elif low.endswith((".tar", ".tgz", ".tbz2", ".txz", ".tar.gz", ".tar.bz2", ".tar.xz")) and tarfile.is_tarfile(full):
            with tarfile.open(full) as t:
                for m in t.getmembers():
                    n = m.name.strip("/").lstrip("./")
                    if n and (m.isdir() or m.isfile()):
                        out.append((n, m.isdir(), m.size, int(m.mtime)))
        else:
            tool = _7z()
            if not tool:
                raise ValueError("7-Zip fehlt auf dem Server – RAR/7z lassen sich nicht ansehen")
            r = subprocess.run([tool, "l", "-slt", "-ba", "-p-", full], capture_output=True, text=True, timeout=120, check=False)
            if r.returncode not in (0, 1, 2) and not r.stdout:
                raise ValueError("Archiv lässt sich nicht lesen (beschädigt oder mit Passwort?)")
            cur = {}
            for line in (r.stdout + "\n\n").splitlines():
                if not line.strip():
                    if cur.get("Path"):
                        n = cur["Path"].replace("\\", "/").strip("/")
                        try:
                            mt = int(time.mktime(time.strptime(cur.get("Modified", "")[:19], "%Y-%m-%d %H:%M:%S")))
                        except ValueError:
                            mt = int(st.st_mtime)
                        out.append((n, cur.get("Folder") == "+" or "D" in cur.get("Attributes", "")[:1], int(cur.get("Size") or 0), mt))
                    cur = {}
                    continue
                k, _, v = line.partition(" = ")
                cur[k.strip()] = v
    except (zipfile.BadZipFile, tarfile.TarError, OSError) as e:
        raise ValueError(f"Archiv lässt sich nicht lesen: {e}") from e
    with _lk:
        if len(_toc) > 50:
            _toc.clear()
        _toc[key] = out
    return out


def kind_of_name(name, is_dir, kind_of):
    return kind_of(name, is_dir)


def listing(full, inner, kind_of):
    """Einträge eines Ordners im Archiv (inkl. Ordner, die nur indirekt vorkommen)."""
    inner = inner.strip("/")
    pre = inner + "/" if inner else ""
    seen = {}
    for n, is_dir, size, mt in entries(full):
        if not n.startswith(pre) or n == inner:
            continue
        rest = n[len(pre):]
        first, _, more = rest.partition("/")
        d = is_dir or bool(more)
        if first in seen and not d:
            continue
        seen[first] = {"name": first, "dir": d, "size": None if d else size, "mtime": mt, "ctime": mt, "atime": mt,
                       "kind": kind_of(first, d), "hidden": first.startswith("."), "inArchive": True}
    if inner and not seen and not any(n.startswith(pre) for n, *_ in entries(full)):
        raise ValueError("Nicht gefunden")
    return sorted(seen.values(), key=lambda x: (not x["dir"], x["name"].casefold()))


def extract(full, inner):
    """Eine einzelne Datei aus dem Archiv holen (Zwischenspeicher) – gibt den Pfad der Kopie zurück."""
    st = os.stat(full)
    h = hashlib.sha1(f"{full}|{st.st_size}|{int(st.st_mtime)}|{inner}".encode()).hexdigest()[:20]
    os.makedirs(CACHE, exist_ok=True)
    out = os.path.join(CACHE, h + "_" + os.path.basename(inner)[-80:])
    if os.path.isfile(out):
        os.utime(out)
        return out
    _cleanup()
    tmp = out + ".part"
    try:
        if zipfile.is_zipfile(full):
            with zipfile.ZipFile(full) as z, z.open(inner) as src, open(tmp, "wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
        elif tarfile.is_tarfile(full):
            with tarfile.open(full) as t:
                m = next((x for x in t.getmembers() if x.name.strip("/").lstrip("./") == inner), None)
                if m is None or not m.isfile():
                    raise ValueError("Nicht gefunden")
                with t.extractfile(m) as src, open(tmp, "wb") as dst:
                    shutil.copyfileobj(src, dst, 1 << 20)
        else:
            tool = _7z()
            if not tool:
                raise ValueError("7-Zip fehlt auf dem Server")
            with open(tmp, "wb") as dst:
                r = subprocess.run([tool, "e", "-so", "-p-", full, inner], stdout=dst, stderr=subprocess.PIPE, timeout=3600, check=False)
            if r.returncode != 0:
                raise ValueError("Datei im Archiv lässt sich nicht lesen (Passwort?)")
        os.replace(tmp, out)
    except KeyError as e:
        raise ValueError("Nicht gefunden") from e
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return out


def _cleanup(limit=4 << 30, age=3600):
    """Zwischenspeicher klein halten: älter als eine Stunde oder über 4 GB → Älteste weg."""
    try:
        fs = sorted((os.path.join(CACHE, f) for f in os.listdir(CACHE)), key=os.path.getmtime)
    except OSError:
        return
    total = sum(os.path.getsize(f) for f in fs if os.path.isfile(f))
    now = time.time()
    for f in fs:
        if now - os.path.getmtime(f) > age or total > limit:
            try:
                total -= os.path.getsize(f)
                os.remove(f)
            except OSError:
                pass
