"""Geprüftes Kopieren: eine Quelle einmal lesen, auf eine oder mehrere Platten schreiben, Prüfsumme bilden
und die Kopien von der Platte gegenlesen. Gemeinsam genutzt von Duplizierung, SSD-Cache-Mover und Sofortkopie.

Ablauf
    1. Quelle in Blöcken lesen, Prüfsumme (BLAKE2b, wie die Integritätsprüfung) bilden, in Temp-Dateien schreiben
    2. fsync – die Daten liegen wirklich auf der Platte
    3. Gegenlesen (optional): Zwischenspeicher verwerfen und jede Temp-Datei erneut lesen; Prüfsumme muss stimmen
    4. Quelle unverändert? (Größe/Änderungszeit) – sonst abbrechen, später erneut
    5. Temp-Dateien atomar umbenennen
"""
import errno
import hashlib
import os
import time
import uuid as uuidlib

CHUNK = 4 << 20
TMP_PREFIX = ".nas-tmp-"


class SourceChanged(OSError):
    """Die Quelle wurde während des Kopierens verändert – später erneut versuchen."""

    def __init__(self, path):
        super().__init__(errno.EAGAIN, "Datei wurde während des Kopierens geändert", path)


class CopyMismatch(OSError):
    """Die Kopie auf der Platte stimmt nicht mit der Quelle überein (Schreib-/Übertragungsfehler)."""

    def __init__(self, path):
        super().__init__(errno.EIO, "Kopie fehlerhaft (Prüfsumme stimmt nach dem Schreiben nicht)", path)


class SourceCorrupt(OSError):
    """Die Quelle hat nicht mehr die zuletzt geprüfte Prüfsumme – sie wird nicht weiterverbreitet."""

    def __init__(self, path):
        super().__init__(errno.EIO, "Quelle beschädigt (Prüfsumme weicht von der letzten Prüfung ab)", path)


def new_hash():
    return hashlib.blake2b(digest_size=20)


def tmp_path(dst):
    d = os.path.dirname(dst)
    return os.path.join(d, f"{TMP_PREFIX}{uuidlib.uuid4().hex[:8]}-{os.path.basename(dst)}"[:250])


def _drop_cache(fd):
    try:
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
    except (AttributeError, OSError):
        pass


def hash_file(path, stop=None, drop_cache=False):
    h = new_hash()
    fd = os.open(path, os.O_RDONLY)
    try:
        if drop_cache:
            _drop_cache(fd)
        with os.fdopen(fd, "rb", closefd=False) as fh:
            while True:
                if stop is not None and stop.is_set():
                    raise InterruptedError
                buf = fh.read(CHUNK)
                if not buf:
                    break
                h.update(buf)
        if drop_cache:
            _drop_cache(fd)
    finally:
        os.close(fd)
    return h.hexdigest()


def copy_verified(src, dsts, stop=None, limit_bps=0, verify=True, progress=None, expect_hash=None,
                  before_replace=None):
    """Kopiert src nach allen Zielen in dsts. Gibt (stat der Quelle, Prüfsumme) zurück.

    expect_hash: bekannte gute Prüfsumme der Quelle – weicht sie ab, wird nichts ersetzt (SourceCorrupt).
    before_replace: Rückruf direkt vor dem Umbenennen (z. B. eigene Änderung merken).
    """
    st = os.stat(src)
    tmps = []
    outs = []
    try:
        for dst in dsts:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            tmp = tmp_path(dst)
            tmps.append((tmp, dst))
            outs.append(open(tmp, "wb"))  # noqa: SIM115
        h = new_hash()
        done = 0
        try:
            with open(src, "rb") as fi:
                while True:
                    if stop is not None and stop.is_set():
                        raise InterruptedError
                    t0 = time.monotonic()
                    buf = fi.read(CHUNK)
                    if not buf:
                        break
                    h.update(buf)
                    for fo in outs:
                        fo.write(buf)
                    done += len(buf)
                    if progress:
                        progress(done)
                    if limit_bps:
                        wait = len(buf) / limit_bps - (time.monotonic() - t0)
                        if wait > 0:
                            time.sleep(wait)
            for fo in outs:
                fo.flush()
                os.fsync(fo.fileno())
        finally:
            for fo in outs:
                fo.close()
        digest = h.hexdigest()

        def unchanged():
            st2 = os.stat(src)
            return (st2.st_size, st2.st_mtime_ns) == (st.st_size, st.st_mtime_ns) and done == st.st_size
        if not unchanged():
            raise SourceChanged(src)
        if expect_hash and digest != expect_hash:
            raise SourceCorrupt(src)
        for tmp, _ in tmps:
            if os.path.getsize(tmp) != st.st_size:
                raise CopyMismatch(tmp)
            if verify and hash_file(tmp, stop, drop_cache=True) != digest:
                raise CopyMismatch(tmp)
            try:
                os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns))
            except OSError:
                pass
        if not unchanged():
            raise SourceChanged(src)
        for tmp, dst in tmps:
            if before_replace:
                before_replace(dst)
            os.replace(tmp, dst)
        tmps = []
        return st, digest
    except BaseException:
        for tmp, _ in tmps:
            try:
                os.remove(tmp)
            except OSError:
                pass
        raise
