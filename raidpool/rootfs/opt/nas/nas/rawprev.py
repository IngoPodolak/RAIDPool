"""Vorschaubild und Aufnahmedaten aus Kamera-RAW-Dateien (CR2, CR3, NEF, ARW, DNG, ORF, RW2, RAF, PEF …).

Fast jede RAW-Datei enthält ein eingebettetes JPEG (oft in voller Auflösung). Das wird hier ohne Zusatzprogramme
herausgesucht – reines Python, liest nur die nötigen Teile der Datei."""
import struct

RAW_EXT = {".cr2", ".cr3", ".crw", ".nef", ".nrw", ".arw", ".srf", ".sr2", ".dng", ".orf", ".rw2", ".raf", ".pef",
           ".srw", ".3fr", ".erf", ".kdc", ".mrw", ".x3f", ".iiq", ".rwl", ".mef", ".mos"}
SOI = b"\xff\xd8\xff"


def _tiff(fh, base=0):
    """Alle IFDs einer TIFF-Struktur durchgehen: (Kandidaten für JPEG, Tags aus IFD0/EXIF)."""
    fh.seek(base)
    hdr = fh.read(8)
    if hdr[:2] == b"II":
        e = "<"
    elif hdr[:2] == b"MM":
        e = ">"
    else:
        return [], {}
    first = struct.unpack(e + "I", hdr[4:8])[0]
    cands, tags, seen = [], {}, set()
    todo = [(first, 0)]
    TYPES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8, 13: 4}

    def val(t, cnt, raw):
        size = TYPES.get(t, 1) * cnt
        if size > 4:
            off = struct.unpack(e + "I", raw)[0]
            fh.seek(base + off)
            data = fh.read(min(size, 4096))
        else:
            data = raw[:size]
        if t == 3:
            return list(struct.unpack(e + "H" * min(cnt, len(data) // 2), data[:2 * min(cnt, len(data) // 2)]))
        if t in (4, 13):
            return list(struct.unpack(e + "I" * min(cnt, len(data) // 4), data[:4 * min(cnt, len(data) // 4)]))
        if t in (5, 10):
            out = []
            for k in range(min(cnt, len(data) // 8)):
                a, b = struct.unpack(e + ("II" if t == 5 else "ii"), data[8 * k:8 * k + 8])
                out.append(a / b if b else 0)
            return out
        if t == 2:
            return data.split(b"\0", 1)[0].decode("latin-1", "replace").strip()
        return data

    while todo and len(seen) < 40:
        off, depth = todo.pop()
        if not off or off in seen:
            continue
        seen.add(off)
        fh.seek(base + off)
        n_raw = fh.read(2)
        if len(n_raw) < 2:
            continue
        n = struct.unpack(e + "H", n_raw)[0]
        if n > 1000:
            continue
        ents = fh.read(12 * n)
        nxt = fh.read(4)
        d = {}
        for k in range(len(ents) // 12):
            tag, t, cnt = struct.unpack(e + "HHI", ents[12 * k:12 * k + 8])
            raw = ents[12 * k + 8:12 * k + 12]
            try:
                d[tag] = val(t, cnt, raw)
            except (struct.error, ValueError):
                continue
        pos_after = None
        if 0x0201 in d and 0x0202 in d:
            cands.append((d[0x0201][0], d[0x0202][0]))
        if 0x0111 in d and 0x0117 in d and len(d[0x0111]) == 1 and (d.get(0x0103) or [0])[0] in (6, 7, 99):
            cands.append((d[0x0111][0], d[0x0117][0]))
        if depth == 0 and not tags:
            for k in (0x010F, 0x0110, 0x0112):
                if k in d:
                    tags[k] = d[k]
        for k in (0x8769,):
            if k in d:
                todo.append((d[k][0], depth + 1))
                tags["_exif"] = d[k][0]
        if 0x014A in d:
            for sub in d[0x014A]:
                todo.append((sub, depth + 1))
        if depth == 0 and len(nxt) == 4:
            todo.append((struct.unpack(e + "I", nxt)[0], 0))
        if off == tags.get("_exif"):
            for k in (0x9003, 0x829A, 0x829D, 0x8827, 0x920A, 0xA002, 0xA003):
                if k in d:
                    tags[k] = d[k]
        del pos_after
    return [(base + o, n) for o, n in cands if n > 1000], tags


def _check(fh, off, n):
    fh.seek(off)
    return fh.read(3) == SOI


def preview_bytes(path):
    """Größtes eingebettetes JPEG als Bytes (oder None)."""
    with open(path, "rb") as fh:
        head = fh.read(512)
        cands = []
        if head[:4] in (b"II*\0", b"MM\0*", b"IIRO", b"IIRS", b"IIU\0"):
            if head[:4] in (b"IIRO", b"IIRS", b"IIU\0"):
                fh.seek(0)
                c, _ = _tiff_alt(fh, head)
            else:
                c, _ = _tiff(fh)
            cands += c
        elif head[:16] == b"FUJIFILMCCD-RAW ":
            off, n = struct.unpack(">II", head[84:92])
            cands.append((off, n))
        elif head[4:8] == b"ftyp" and b"crx" in head[8:24]:
            cands += _cr3(fh)
        cands = [(o, n) for o, n in cands if _check(fh, o, n)]
        if not cands:
            cands = _scan(fh)
        if not cands:
            return None
        off, n = max(cands, key=lambda x: x[1])
        fh.seek(off)
        return fh.read(min(n, 80 << 20))


def _tiff_alt(fh, head):
    # ORF/RW2 haben eine andere Kennung, sind aber sonst TIFF (little endian)
    first = struct.unpack("<I", head[4:8])[0]
    import io  # noqa: PLC0415
    fh.seek(0)
    data = bytearray(fh.read(min(64 << 20, 1 << 26)))
    data[0:4] = b"II*\0"
    data[4:8] = struct.pack("<I", first)
    return _tiff(io.BytesIO(bytes(data)))


def _cr3(fh):
    """Canon CR3 (ISO-BMFF): Vorschau steckt im PRVW-Kasten, das große JPEG im ersten 'mdat'-Track."""
    out = []
    fh.seek(0)
    data = fh.read(4 << 20)
    i = data.find(b"PRVW")
    if i > 0:
        j = data.find(SOI, i)
        if j > 0:
            size = struct.unpack(">I", data[j - 4:j])[0] if j >= 4 else 0
            out.append((j, size if 1000 < size < 20 << 20 else 4 << 20))
    return out


def _scan(fh, limit=24 << 20):
    """Notlösung: im Dateianfang nach JPEG-Anfängen suchen und das längste nehmen."""
    fh.seek(0)
    data = fh.read(limit)
    res, pos = [], 0
    while len(res) < 12:
        i = data.find(SOI, pos)
        if i < 0:
            break
        j = data.find(b"\xff\xd9", i + 3)
        while j > 0 and j - i < 20000:
            j = data.find(b"\xff\xd9", j + 2)
        if j < 0:
            break
        res.append((i, j + 2 - i))
        pos = i + 3
    return res


def info(path):
    """Aufnahmedaten aus dem TIFF-Teil (soweit vorhanden)."""
    out = {}
    try:
        with open(path, "rb") as fh:
            head = fh.read(8)
            if head[:4] not in (b"II*\0", b"MM\0*"):
                return out
            _, t = _tiff(fh)
    except OSError:
        return out
    cam = " ".join(x for x in (t.get(0x010F), t.get(0x0110)) if isinstance(x, str)).strip()
    if cam:
        mk = t.get(0x010F) or ""
        if isinstance(mk, str) and cam.lower().startswith(mk.lower() + " " + mk.split(" ")[0].lower()):
            cam = cam[len(mk) + 1:]
        out["camera"] = cam
    if isinstance(t.get(0x9003), str):
        import datetime as dt  # noqa: PLC0415
        try:
            out["taken"] = int(dt.datetime.strptime(t[0x9003][:19], "%Y:%m:%d %H:%M:%S").timestamp())
        except ValueError:
            pass
    if t.get(0x829D):
        out["fnum"] = round(t[0x829D][0], 1)
    if t.get(0x829A):
        x = t[0x829A][0]
        out["exposure"] = f"1/{round(1 / x)} s" if 0 < x < 1 else f"{x:g} s"
    if t.get(0x8827):
        out["iso"] = t[0x8827][0]
    if t.get(0x920A):
        out["focal"] = f"{t[0x920A][0]:g} mm"
    if t.get(0x0112):
        out["orientation"] = t[0x0112][0]
    return out
