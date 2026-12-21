"""Orte auf diesem PC (Persönlicher Ordner, Dokumente, Downloads, USB-Laufwerke …) mit derselben Schnittstelle wie
der Dateimanager des Servers – die Oberfläche merkt keinen Unterschied."""
import hashlib
import io
import json
import mimetypes
import os
import shutil
import subprocess
import time
import urllib.parse

from . import jobs
from .conn import CACHE_DIR

IMG = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif"}
RAW = {".cr2", ".cr3", ".crw", ".nef", ".nrw", ".arw", ".srf", ".sr2", ".dng", ".orf", ".rw2", ".raf", ".pef"}
VID = {".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".wmv", ".flv", ".mpg", ".mpeg", ".m2ts", ".mts", ".ts",
       ".3gp", ".vob", ".ogv", ".divx", ".asf", ".m2v"}
AUD = {".mp3", ".m4a", ".aac", ".flac", ".wav", ".ogg", ".opus"}
THUMBS = os.path.join(CACHE_DIR, "thumbs")
OFFLINE_DIR = os.path.expanduser("~/RAIDPool offline")


def kind_of(name, is_dir=False):
    if is_dir:
        return "folder"
    e = os.path.splitext(name)[1].lower()
    if e in IMG or e in RAW:
        return "image"
    if e in VID:
        return "video"
    if e in AUD:
        return "audio"
    if e == ".pdf":
        return "pdf"
    if e in (".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz"):
        return "archive"
    if e in (".doc", ".docx", ".odt", ".txt", ".md", ".rtf", ".xls", ".xlsx", ".ods", ".csv", ".ppt", ".pptx"):
        return "doc"
    if e in (".bin", ".exe", ".msi", ".sh", ".py", ".js", ".json", ".yaml", ".yml", ".iso", ".img", ".deb", ".appimage"):
        return "code"
    return "file"


def is_local(root):
    return bool(root) and str(root).startswith("local:")


def _xdg(name):
    """Ordner wie „Dokumente“ aus user-dirs.dirs (Sprache des Systems)."""
    f = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "user-dirs.dirs")
    try:
        for line in open(f, encoding="utf-8"):
            if line.startswith(f"XDG_{name}_DIR="):
                v = line.split("=", 1)[1].strip().strip('"')
                return v.replace("$HOME", os.path.expanduser("~"))
    except OSError:
        pass
    return None


def roots():
    """Liste der Orte: (id, Name, Symbol, Pfad, Wechseldatenträger?)."""
    home = os.path.expanduser("~")
    out, seen = [], set()

    def add(rid, name, icon, path, kind="local"):
        if path and os.path.isdir(path) and os.path.realpath(path) not in seen:
            seen.add(os.path.realpath(path))
            out.append({"id": "local:" + rid, "name": name, "icon": icon, "path": os.path.realpath(path), "kind": kind})

    for rid, x, fb, name in (("desktop", "DESKTOP", "Desktop", "Schreibtisch"), ("downloads", "DOWNLOAD", "Downloads", "Downloads"),
                             ("documents", "DOCUMENTS", "Dokumente", "Dokumente"), ("pictures", "PICTURES", "Bilder", "Bilder"),
                             ("music", "MUSIC", "Musik", "Musik"), ("videos", "VIDEOS", "Videos", "Videos")):
        p = _xdg(x) or os.path.join(home, fb)
        if os.path.realpath(p) != os.path.realpath(home):
            add(rid, os.path.basename(p.rstrip("/")) or name, "folder", p)
    seen.discard(os.path.realpath(home))
    add("home", "Persönlicher Ordner", "folder", home)
    seen.add(os.path.realpath(home))
    add("offline", "RAIDPool offline", "folder", OFFLINE_DIR)
    for base in (f"/media/{os.environ.get('USER', '')}", f"/run/media/{os.environ.get('USER', '')}", "/mnt"):
        try:
            for n in sorted(os.listdir(base)):
                p = os.path.join(base, n)
                if os.path.ismount(p):
                    add("m-" + hashlib.sha1(p.encode()).hexdigest()[:8], n, "usb", p, "usb")
        except OSError:
            pass
    gd = os.path.join(home, "Google Drive")
    add("gdrive", "Google Drive", "gdrive", gd, "cloud")
    add("fs", "Rechner", "disk", "/")
    return out


def root_of_path(path):
    """Ein Pfad auf diesem PC → (Orts-ID, relativer Pfad) – der engste passende Ort."""
    path = os.path.realpath(path)
    best = None
    for r in roots():
        if r["id"] == "local:offline":
            continue
        p = r["path"]
        if path == p or path.startswith(p.rstrip("/") + "/"):
            if not best or len(p) > len(best["path"]):
                best = r
    if not best:
        return None
    rel = os.path.relpath(path, best["path"])
    return best["id"], "" if rel == "." else rel


def resolve(root, rel, must_exist=True):
    r = next((x for x in roots() if x["id"] == root), None)
    if not r:
        raise ValueError("Ort nicht gefunden")
    rel = (rel or "").replace("\\", "/").strip("/")
    if ".." in rel.split("/"):
        raise ValueError("Ungültiger Pfad")
    full = os.path.normpath(os.path.join(r["path"], rel)) if rel else r["path"]
    if full != r["path"] and not full.startswith(r["path"].rstrip("/") + "/"):
        raise ValueError("Ungültiger Pfad")
    if must_exist and not os.path.lexists(full):
        raise ValueError("Nicht gefunden")
    return r, full, rel


def _entry(name, full):
    st = os.stat(full)
    d = os.path.isdir(full)
    return {"name": name, "dir": d, "size": None if d else st.st_size, "mtime": int(st.st_mtime), "ctime": int(st.st_ctime),
            "atime": int(st.st_atime), "kind": kind_of(name, d), "hidden": name.startswith(".")}


def roots_json():
    out = []
    for r in roots():
        if r["id"] == "local:offline":
            continue   # offline Verfügbares erscheint direkt in den Server-Orten
        try:
            st = os.statvfs(r["path"])
            free, total = st.f_bavail * st.f_frsize, st.f_blocks * st.f_frsize
        except OSError:
            free = total = None
        out.append({"id": r["id"], "name": r["name"], "kind": r["icon"], "cloud": r["kind"] == "cloud", "mounted": True,
                    "free": free if r["kind"] == "usb" or r["id"] == "local:fs" else None,
                    "total": total if r["kind"] == "usb" or r["id"] == "local:fs" else None,
                    "writable": os.access(r["path"], os.W_OK), "local": True})
    return out


def list_dir(root, path, hidden=False):
    r, full, rel = resolve(root, path)
    if not os.path.isdir(full):
        raise ValueError("Kein Ordner")
    items = []
    try:
        names = os.listdir(full)
    except PermissionError as err:
        raise ValueError("Kein Zugriff auf diesen Ordner") from err
    for n in names:
        if n.endswith(".rp-part") or (n.startswith(".") and not hidden):
            continue
        p = os.path.join(full, n)
        try:
            if os.path.islink(p) and not os.path.exists(p):
                continue
            items.append(_entry(n, p))
        except OSError:
            continue
    return {"root": root, "path": rel, "items": items, "writable": os.access(full, os.W_OK)}


def tree(root, path):
    r, full, rel = resolve(root, path)
    out = []
    try:
        for n in os.listdir(full):
            p = os.path.join(full, n)
            if not n.startswith(".") and os.path.isdir(p):
                out.append({"name": n, "path": f"{rel}/{n}".strip("/")})
    except OSError:
        pass
    out.sort(key=lambda x: x["name"].casefold())
    return {"root": root, "path": rel, "dirs": out}


def info(root, path):
    r, full, rel = resolve(root, path)
    name = os.path.basename(full) if rel else r["name"]
    e = _entry(name, full)
    out = dict(e, root=root, path=rel, writable=os.access(full, os.W_OK))
    if e["dir"]:
        nf = nd = tot = 0
        t0 = time.time()
        for dp, dirs, files in os.walk(full):
            nd += len(dirs)
            for f in files:
                try:
                    tot += os.lstat(os.path.join(dp, f)).st_size
                    nf += 1
                except OSError:
                    pass
            if time.time() - t0 > 3:
                out["partial"] = True
                break
        out.update(files=nf, dirs=nd, size=tot)
    else:
        out["mime"] = mimetypes.guess_type(full)[0]
    return out


def search(root, path, q, limit=500):
    words = [w.casefold() for w in (q or "").split() if w][:6]
    r, full, rel = resolve(root, path)
    res, t0 = [], time.time()
    for dp, dirs, files in os.walk(full):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        rd = os.path.relpath(dp, r["path"])
        rd = "" if rd == "." else rd
        for n, d in [(x, True) for x in dirs] + [(x, False) for x in files]:
            if words and all(w in n.casefold() for w in words):
                try:
                    st = os.lstat(os.path.join(dp, n))
                except OSError:
                    continue
                res.append({"path": f"{rd}/{n}".strip("/"), "name": n, "dir": d, "size": None if d else st.st_size,
                            "mtime": int(st.st_mtime), "kind": kind_of(n, d)})
        if len(res) >= limit or time.time() - t0 > 6:
            break
    return {"results": res, "source": "live", "partial": time.time() - t0 > 6}


def media(root, path, recursive, kinds):
    r, full, rel = resolve(root, path)
    kinds = [k for k in (kinds or "image,video").split(",") if k]
    items = []
    for dp, dirs, files in os.walk(full):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for f in files:
            k = kind_of(f)
            if k in kinds:
                p = os.path.join(dp, f)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                items.append({"path": os.path.relpath(p, r["path"]), "name": f, "kind": k, "size": st.st_size,
                              "mtime": int(st.st_mtime), "taken": int(st.st_mtime)})
        if not recursive or len(items) > 20000:
            break
    return {"root": root, "path": rel, "items": items, "pending": 0}


def read_text(root, path):
    _, full, _ = resolve(root, path)
    st = os.stat(full)
    with open(full, encoding="utf-8", errors="replace") as fh:
        return {"text": fh.read() if st.st_size < 4_000_000 else "", "size": st.st_size, "mtime": st.st_mtime}


def thumb(root, path, size=320):
    """Vorschaubild als JPEG (Bilder mit Pillow, Videos/PDF über die Vorschauen des Systems, falls vorhanden)."""
    _, full, _ = resolve(root, path)
    return thumb_file(full, size)


def thumb_file(full, size=320):
    st = os.stat(full)
    size = 1600 if size > 800 else (640 if size > 320 else 320)
    key = hashlib.sha1(f"{full}|{st.st_size}|{st.st_mtime_ns}|{size}".encode()).hexdigest()
    out = os.path.join(THUMBS, key[:2], key + ".jpg")
    if os.path.exists(out):
        return out
    os.makedirs(os.path.dirname(out), exist_ok=True)
    k = kind_of(full)
    ext = os.path.splitext(full)[1].lower()
    if k == "image" and ext not in RAW:
        try:
            return _pil_thumb(full, out, size)
        except Exception as err:  # noqa: BLE001
            raise ValueError("Keine Vorschau") from err
    return _other_thumb(full, out, size, k, ext, st)


def _pil_thumb(full, out, size):
    if True:
        from PIL import Image, ImageOps  # noqa: PLC0415
        try:
            from pillow_heif import register_heif_opener  # noqa: PLC0415
            register_heif_opener()
        except ImportError:
            pass
        with Image.open(full) as im:
            im = ImageOps.exif_transpose(im)
            im.thumbnail((size, size))
            im.convert("RGB").save(out, "JPEG", quality=82)
        return out


def _other_thumb(full, out, size, k, ext, st):
    # Freedesktop-Vorschauen (die auch Nautilus erzeugt) wiederverwenden
    uri = "file://" + urllib.parse.quote(full)
    for d in ("x-large", "large", "normal"):
        p = os.path.expanduser(f"~/.cache/thumbnails/{d}/{hashlib.md5(uri.encode()).hexdigest()}.png")
        if os.path.exists(p) and os.path.getmtime(p) >= st.st_mtime:
            from PIL import Image  # noqa: PLC0415
            with Image.open(p) as im:
                im.convert("RGB").save(out, "JPEG", quality=85)
            return out
    if k == "video" and shutil.which("ffmpegthumbnailer"):
        subprocess.run(["ffmpegthumbnailer", "-i", full, "-o", out, "-s", str(size), "-c", "jpeg", "-t", "10%"],
                       timeout=30, capture_output=True, check=False)
    elif k == "video" and shutil.which("ffmpeg"):
        subprocess.run(["ffmpeg", "-v", "error", "-ss", "3", "-i", full, "-frames:v", "1", "-vf", f"scale={size}:-2", "-y", out],
                       timeout=30, capture_output=True, check=False)
    elif ext == ".pdf" and shutil.which("pdftoppm"):
        subprocess.run(["pdftoppm", "-f", "1", "-l", "1", "-singlefile", "-jpeg", "-scale-to", str(size), full, out[:-4]],
                       timeout=30, capture_output=True, check=False)
    elif ext in RAW and shutil.which("exiftool"):
        r = subprocess.run(["exiftool", "-b", "-PreviewImage", full], timeout=30, capture_output=True, check=False)
        if r.stdout:
            from PIL import Image  # noqa: PLC0415
            with Image.open(io.BytesIO(r.stdout)) as im:
                im.thumbnail((size, size))
                im.convert("RGB").save(out, "JPEG", quality=82)
    if not os.path.exists(out):
        raise ValueError("Keine Vorschau")
    return out


# ------------------------------------------------------------ Ändern
def clean(name):
    name = (name or "").strip()
    if not name or name in (".", "..") or "/" in name or "\x00" in name:
        raise ValueError("Ungültiger Name")
    return name


def mkdir(root, path, name):
    _, d, _ = resolve(root, path)
    n = clean(name)
    if os.path.exists(os.path.join(d, n)):
        raise ValueError("Gibt es schon")
    os.mkdir(os.path.join(d, n))
    return {"ok": True, "name": n}


def newfile(root, path, name):
    _, d, _ = resolve(root, path)
    n = clean(name)
    p = os.path.join(d, n)
    if os.path.exists(p):
        raise ValueError("Gibt es schon")
    open(p, "x").close()
    return {"ok": True, "name": n}


def rename(root, path, name):
    _, f, rel = resolve(root, path)
    if not rel:
        raise ValueError("Der Hauptordner kann nicht umbenannt werden")
    t = os.path.join(os.path.dirname(f), clean(name))
    if os.path.exists(t) and os.path.normcase(t) != os.path.normcase(f):
        raise ValueError("Gibt es schon")
    os.rename(f, t)
    return {"ok": True}


def write(root, path, text):
    _, f, _ = resolve(root, path, must_exist=False)
    tmp = f + ".rp-part"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, f)
    return {"ok": True, "mtime": os.path.getmtime(f)}


def delete(root, paths, permanent=False):
    n = 0
    for p in paths:
        _, f, rel = resolve(root, p)
        if not rel:
            raise ValueError("Der Hauptordner kann nicht gelöscht werden")
        if permanent:
            shutil.rmtree(f) if os.path.isdir(f) and not os.path.islink(f) else os.remove(f)
        else:
            trash_put(f)
        n += 1
    return {"ok": True, "deleted": n, "permanent": permanent}


def upload_chunk(root, path, name, offset, total, rfile, length, overwrite=False):
    _, d, _ = resolve(root, path)
    parts = (name or "").split("/")
    for sub in parts[:-1]:
        d = os.path.join(d, clean(sub))
        os.makedirs(d, exist_ok=True)
    n = clean(parts[-1])
    dst = os.path.join(d, n)
    part = os.path.join(d, ".rp-up-" + hashlib.sha1(f"{dst}|{total}".encode()).hexdigest()[:12] + ".rp-part")
    have = os.path.getsize(part) if os.path.exists(part) else 0
    if offset != have:
        rfile.read(length)
        return {"offset": have}
    with open(part, "ab") as fh:
        left = length
        while left:
            b = rfile.read(min(left, 1 << 20))
            if not b:
                break
            fh.write(b)
            left -= len(b)
    have = os.path.getsize(part)
    if have >= total:
        if not overwrite and os.path.exists(dst):
            dst = unique(dst)
        os.replace(part, dst)
        return {"done": True, "name": os.path.basename(dst)}
    return {"offset": have}


def unique(p):
    if not os.path.exists(p):
        return p
    stem, ext = os.path.splitext(p)
    k = 2
    while os.path.exists(f"{stem} ({k}){ext}"):
        k += 1
    return f"{stem} ({k}){ext}"


# ------------------------------------------------------------ Papierkorb (freedesktop, wie Nautilus)
TRASH = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "Trash")


def trash_put(full):
    try:
        r = subprocess.run(["gio", "trash", full], capture_output=True, timeout=60, check=False)
        if r.returncode == 0:
            return
    except (OSError, subprocess.TimeoutExpired):
        pass
    # ohne gio (oder auf anderen Laufwerken): selbst in den Papierkorb im persönlichen Ordner legen
    os.makedirs(os.path.join(TRASH, "files"), exist_ok=True)
    os.makedirs(os.path.join(TRASH, "info"), exist_ok=True)
    name = os.path.basename(full)
    dst = unique(os.path.join(TRASH, "files", name))
    with open(os.path.join(TRASH, "info", os.path.basename(dst) + ".trashinfo"), "w", encoding="utf-8") as fh:
        fh.write(f"[Trash Info]\nPath={urllib.parse.quote(full)}\nDeletionDate={time.strftime('%Y-%m-%dT%H:%M:%S')}\n")
    shutil.move(full, dst)


def _size(p):
    if os.path.isdir(p) and not os.path.islink(p):
        t = 0
        for dp, _, fs in os.walk(p):
            for f in fs:
                try:
                    t += os.lstat(os.path.join(dp, f)).st_size
                except OSError:
                    pass
        return t
    try:
        return os.lstat(p).st_size
    except OSError:
        return 0


def trash_list():
    items, total = [], 0
    info_dir = os.path.join(TRASH, "info")
    try:
        names = os.listdir(info_dir)
    except OSError:
        names = []
    for n in names:
        if not n.endswith(".trashinfo"):
            continue
        fid = n[:-10]
        fp = os.path.join(TRASH, "files", fid)
        if not os.path.lexists(fp):
            continue
        orig, t = "", 0
        try:
            for line in open(os.path.join(info_dir, n), encoding="utf-8"):
                if line.startswith("Path="):
                    orig = urllib.parse.unquote(line[5:].strip())
                elif line.startswith("DeletionDate="):
                    t = int(time.mktime(time.strptime(line[13:].strip()[:19], "%Y-%m-%dT%H:%M:%S")))
        except (OSError, ValueError):
            pass
        s = _size(fp)
        total += s
        if len(items) < 5000:
            items.append({"id": fid, "name": os.path.basename(orig) or fid, "dir": os.path.isdir(fp), "orig": orig, "t": t, "size": s})
    items.sort(key=lambda x: -x["t"])
    return {"items": items, "count": len(items), "total": total}


def trash_restore(ids):
    n = 0
    for fid in ids:
        if "/" in fid:
            continue
        info_f = os.path.join(TRASH, "info", fid + ".trashinfo")
        fp = os.path.join(TRASH, "files", fid)
        try:
            orig = next(urllib.parse.unquote(l[5:].strip()) for l in open(info_f, encoding="utf-8") if l.startswith("Path="))
        except (OSError, StopIteration):
            continue
        dst = unique(orig)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.move(fp, dst)
        os.remove(info_f)
        n += 1
    return n


def trash_purge(ids=None, everything=False):
    if everything:
        ids = [x["id"] for x in trash_list()["items"]]
    n = 0
    for fid in ids or []:
        if "/" in fid:
            continue
        fp = os.path.join(TRASH, "files", fid)
        try:
            shutil.rmtree(fp) if os.path.isdir(fp) and not os.path.islink(fp) else os.remove(fp)
        except OSError:
            pass
        try:
            os.remove(os.path.join(TRASH, "info", fid + ".trashinfo"))
        except OSError:
            pass
        n += 1
    return n


# ------------------------------------------------------------ Kopieren/Verschieben (auch zwischen PC und Server)
def _walk_local(full):
    if os.path.isdir(full):
        for dp, _, fs in os.walk(full):
            for f in fs:
                yield os.path.join(dp, f)
    else:
        yield full


def transfer(server, body):
    """Kopieren/Verschieben, wenn ein Ort auf diesem PC beteiligt ist – läuft als Auftrag im Hintergrund."""
    op = body.get("op")
    items = body.get("items") or []
    dest = body.get("dest") or {}
    droot, dpath = dest.get("root"), (dest.get("path") or "").strip("/")
    conflict = body.get("conflict") or "ask"
    if op not in ("copy", "move") or not items:
        raise ValueError("Nichts ausgewählt")
    if is_local(droot):
        _, dfull, _ = resolve(droot, dpath)
        if conflict == "ask":
            clash = [it["path"].rsplit("/", 1)[-1] for it in items if os.path.exists(os.path.join(dfull, it["path"].rsplit("/", 1)[-1]))]
            if clash:
                return {"conflicts": clash}
    names = [it["path"].rsplit("/", 1)[-1] for it in items]
    job = jobs.Job("copy" if op == "copy" else "move", names[0] if len(names) == 1 else f"{len(names)} Elemente",
                   dest=(dpath.rsplit("/", 1)[-1] or droot))

    def target(dfull, name):
        t = os.path.join(dfull, name)
        if os.path.exists(t):
            if conflict == "skip":
                return None
            if conflict == "rename":
                return unique(t)
        return t

    def run(j):
        for it in items:
            sroot, spath = it.get("root"), it.get("path")
            name = spath.rsplit("/", 1)[-1]
            if is_local(sroot) and is_local(droot):
                _, src, _ = resolve(sroot, spath)
                _, dfull, _ = resolve(droot, dpath)
                t = target(dfull, name)
                if not t:
                    continue
                if os.path.realpath(t).startswith(os.path.realpath(src) + "/"):
                    raise ValueError("Ein Ordner kann nicht in sich selbst kopiert werden")
                if op == "move":
                    try:
                        os.rename(src, t)
                        j.file_done()
                        continue
                    except OSError:
                        pass
                files = list(_walk_local(src))
                j.total += sum(os.path.getsize(f) for f in files if os.path.exists(f))
                j.total_files += len(files)
                if os.path.isdir(src):
                    for f in files:
                        o = os.path.join(t, os.path.relpath(f, src))
                        os.makedirs(os.path.dirname(o), exist_ok=True)
                        _copy(f, o, j)
                    for dp, ds, _ in os.walk(src):   # leere Ordner mitnehmen
                        for dd in ds:
                            os.makedirs(os.path.join(t, os.path.relpath(os.path.join(dp, dd), src)), exist_ok=True)
                else:
                    _copy(src, t, j)
                if op == "move":
                    shutil.rmtree(src) if os.path.isdir(src) else os.remove(src)
            elif is_local(sroot):   # PC → Server
                _, src, _ = resolve(sroot, spath)
                files = list(_walk_local(src))
                j.total += sum(os.path.getsize(f) for f in files)
                j.total_files += len(files)
                for f in files:
                    rel = os.path.relpath(f, os.path.dirname(src))
                    size = os.path.getsize(f)
                    if _on_server(server, droot, "/".join(x for x in (dpath, os.path.dirname(rel)) if x), os.path.basename(rel), size, j):
                        j.skipped = getattr(j, "skipped", 0) + 1   # schon vollständig dort (abgebrochener Lauf)
                        j.add(size)
                        j.file_done()
                        continue
                    server.upload(f, droot, dpath, rel, overwrite=conflict == "overwrite", progress=j.add)
                    j.file_done()
                if os.path.isdir(src) and not files:
                    server.json("POST", "/api/fm/mkdir", {"root": droot, "path": dpath, "name": name})
                if op == "move":
                    shutil.rmtree(src) if os.path.isdir(src) else os.remove(src)
            else:   # Server → PC
                _, dfull, _ = resolve(droot, dpath)
                t = target(dfull, name)
                if not t:
                    continue
                server_tree_download(server, sroot, spath, t, j)
                if op == "move":
                    server.json("POST", "/api/fm/delete", {"root": sroot, "paths": [spath]})
    job.run(run)
    return {"ok": True, "queued": True, "local": job.id}


def _on_server(server, root, path, name, size, j):
    """Liegt die Datei schon vollständig (gleiche Größe) im Server-Ordner? Je Auftrag und Ordner einmal nachsehen."""
    cache = j.__dict__.setdefault("server_dirs", {})
    if path not in cache:
        try:
            lst = server.json("GET", "/api/fm/list?" + urllib.parse.urlencode({"root": root, "path": path}))
            cache[path] = {x["name"]: x.get("size") for x in lst.get("items") or [] if not x.get("dir")}
        except (ValueError, ConnectionError):
            cache[path] = {}
    return cache[path].get(name) == size


def _copy(src, dst, j):
    tmp = dst + ".rp-part"
    with open(src, "rb") as a, open(tmp, "wb") as b:
        while True:
            buf = a.read(1 << 20)
            if not buf:
                break
            b.write(buf)
            j.add(len(buf))
    shutil.copystat(src, tmp)
    os.replace(tmp, dst)
    j.file_done()


def server_tree_download(server, root, path, dest, j=None):
    """Datei oder ganzen Ordner vom Server auf diesen PC holen."""
    inf = server.json("GET", "/api/fm/info?" + urllib.parse.urlencode({"root": root, "path": path}))
    if not inf.get("dir"):
        if j:
            j.total += inf.get("size") or 0
            j.total_files += 1
        if os.path.isfile(dest) and os.path.getsize(dest) == (inf.get("size") or 0):
            if j:   # liegt schon vollständig hier
                j.skipped = getattr(j, "skipped", 0) + 1
                j.bytes += inf.get("size") or 0
                j.file_done()
            return
        server.download(root, path, dest, j.add if j else None)
        try:
            os.utime(dest, (time.time(), inf.get("mtime") or time.time()))
        except OSError:
            pass
        if j:
            j.file_done()
        return
    os.makedirs(dest, exist_ok=True)
    lst = server.json("GET", "/api/fm/list?" + urllib.parse.urlencode({"root": root, "path": path}))
    for x in lst.get("items", []):
        if x.get("online"):
            continue   # liegt nur in der Cloud
        server_tree_download(server, root, f"{path}/{x['name']}".strip("/"), os.path.join(dest, x["name"]), j)


def dumps(o):
    return json.dumps(o, ensure_ascii=False).encode()
