"""Sortieren: Ordner nach Regeln aufräumen – Vorschau aus dem Datei-Index, Verschieben erst nach Freigabe,
jeder Lauf mit Protokoll und Rückgängig.

Ablauf: Profil (Quelle, Ziel, Regeln) → Vorschau (liest nur den Index, keine Plattenzugriffe) → einzelne
Einträge abwählen oder Ziel ändern → Verschieben im Hintergrund → bei Bedarf Rückgängig.

Regeltypen (werden der Reihe nach geprüft, die erste passende gewinnt):
- known: Name enthält den Namen eines vorhandenen Unterordners (z. B. Personen, Projekte, Kunden).
         Schreibweise egal (Groß/klein, Bindestrich, Unterstrich, Zahlen). Zusatznamen (Aliase) möglich.
- parts: mehrteilig (Teil/Part/Pt/Vol/Folge/Episode/Scene/S01E02 …) → <Ordner>/<Name>/Teil 01
- match: Muster (enthält / Platzhalter / regulärer Ausdruck) und/oder Dateityp → Zielvorlage
Was keine Regel trifft, geht zum Rest-Ziel (oder bleibt liegen).

„Aufräumen“-Ordner: in jedem Unterordner lose Dateien und Unterordner in Typ-Ordner (Bilder/Videos …) legen
und Alias-Ordner in den Hauptordner zusammenführen.
"""
import csv
import fnmatch
import io
import json
import logging
import os
import re
import shutil
import sqlite3
import threading
import time
import uuid as uuidlib

from . import config
from .fileman import kind_of

log = logging.getLogger("nas")

RUN_DIR = os.path.join(config.DATA_DIR, "sorter")
RECYCLE = ".nas-recycle"
TYPES = ("image", "video", "audio", "doc", "other")
DEFAULT_TYPES = {"image": "Bilder", "video": "Videos", "audio": "Audio", "doc": "Dokumente", "other": ""}
DEFAULT_IGNORE = ["Thumbs.db", "desktop.ini", ".DS_Store"]
UNDECIDED = "Zu entscheiden"
EXPORT_KIND = "raidpool-sorter-profile"
STOP = {"the", "and", "with", "von", "und", "der", "die", "das", "mit", "for", "com", "www", "net", "org",
        "mp4", "avi", "wmv", "mkv", "flv", "mpg", "mov", "jpg", "jpeg", "png", "gif", "zip", "rar", "html", "shtml",
        "720p", "1080p", "2160p", "480p", "360p", "4k", "hd", "uhd", "sd", "hq", "x264", "x265", "h264", "h265",
        "hevc", "xvid", "divx", "dvdrip", "bluray", "brrip", "webrip", "web", "dl", "german", "english", "deutsch",
        "part", "teil", "vol", "neu", "new", "ordner", "neuer", "bilder", "videos", "pics", "photos", "pictures",
        "source", "final", "copy", "kopie", "mp", "internal", "repack", "proper", "rip"}

PART_RE = [
    re.compile(r"\bs(\d{1,2})\s*e(\d{1,3})\b", re.I),
    re.compile(r"\b(?:part|pt|teil|vol|volume|episode|ep|folge|scene|szene|sc|cd|disc|disk)\s*\.?\s*(\d{1,3})\b", re.I),
    re.compile(r"\b(?:part|pt|teil|vol|volume|episode|folge|scene|szene)\s+(one|two|three|four|five|six|eins|zwei|drei|vier|fünf|sechs)\b", re.I),
    re.compile(r"\be(\d{1,3})\b", re.I),
    re.compile(r"\s#\s?(\d{1,3})\b"),
]
PAREN_RE = re.compile(r"^(.*?\S)\s*\((\d{1,2})\)$")
WORDNUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
           "eins": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6}


# ------------------------------------------------------------------ Namen vergleichen
def _clean(name):
    """Trennzeichen zu Leerzeichen, Mehrfach-Leerzeichen weg."""
    s = re.sub(r"[._]+", " ", name)
    return re.sub(r"\s+", " ", s).strip(" -")


def tokens(name, drop_digits=True):
    """Wortbestandteile: camelCase und Buchstabe/Zahl getrennt, klein geschrieben."""
    s = re.sub(r"(?<=[a-zäöüß])(?=[A-ZÄÖÜ])", " ", name)
    s = re.sub(r"(?<=[A-Za-zÄÖÜäöüß])(?=\d)|(?<=\d)(?=[A-Za-zÄÖÜäöüß])", " ", s)
    out = [t for t in re.split(r"[^0-9A-Za-zÀ-ÖØ-öø-ÿß]+", s.casefold()) if t]
    if drop_digits:
        letters = [t for t in out if not t.isdigit()]
        if letters:
            out = letters
    return out


def compact(name, drop_digits=True):
    return "".join(tokens(name, drop_digits))


def stem(name, is_dir):
    return name if is_dir else os.path.splitext(name)[0]


def squash(s):
    """Doppelte Buchstaben zusammenfassen – „Annaa“ = „Anna“, „Marrie“ = „Marie“."""
    return re.sub(r"(.)\1+", r"\1", s)


class Matcher:
    """Findet Ordnernamen (und Aliase) irgendwo in Datei-/Ordnernamen – unabhängig von Schreibweise:
    Groß/klein, Leer- und Sonderzeichen dazwischen, camelCase, doppelte Buchstaben, wahlweise Zahlen.
    Längere Namen werden auch mitten in einem Wort gefunden („xxKlaraSonneVideo“)."""

    def __init__(self, drop_digits=True):
        self.keys = {}       # kompakter Schlüssel -> Ziel (beliebiges Objekt)
        self.maxlen = 1
        self.drop = drop_digits

    def add(self, key_name, target, override=False):
        tk = tokens(key_name, self.drop)
        key = squash("".join(tk))
        if len(key) < 3:
            return
        if override:
            self.keys[key] = target
        else:
            self.keys.setdefault(key, target)
        self.maxlen = max(self.maxlen, len(tk) + 2)
        self._rx = None

    def _long(self):
        """Alle längeren Namen als ein Suchmuster (schnell auch bei vielen Namen)."""
        if getattr(self, "_rx", None) is None:
            longs = sorted((k for k in self.keys if len(k) >= 6), key=len, reverse=True)
            self._rx = re.compile("(?=(" + "|".join(map(re.escape, longs)) + "))") if longs else False
        return self._rx

    def find(self, name):
        """Alle Treffer als [(start, ende, ziel)], längste zuerst, ohne in längeren enthaltene."""
        tk = [squash(t) for t in tokens(name, self.drop)]
        whole = squash("".join(tk))
        hits = []
        for i in range(len(tk)):
            key = ""
            for j in range(i, min(len(tk), i + self.maxlen)):
                t0 = tk[j]
                key += t0[1:] if key and t0 and key[-1] == t0[0] else t0
                t = self.keys.get(key)
                if t is None:
                    continue
                # sehr kurze Namen nur, wenn sie ein ganzes Wort sind oder der ganze Name
                if len(key) < 4 and not (j == i or key == whole):
                    continue
                hits.append((i, j + 1, t))
        hits.sort(key=lambda h: -(h[1] - h[0]))
        keep = []
        for h in hits:
            if any(k[0] <= h[0] and h[1] <= k[1] for k in keep):
                continue
            keep.append(h)
        # mitten im Wort: nur längere Namen, und an einer Wortgrenze beginnend oder endend
        found = {h[2] for h in keep}
        starts, ends, pos = set(), set(), 0
        for t in tk:
            n = len(t)
            starts.add(pos)
            pos += n
            ends.add(pos)
        rx = self._long() if len(whole) >= 6 else None
        if rx:
            for mt in rx.finditer(whole):
                key, k = mt.group(1), mt.start()
                t = self.keys[key]
                if t in found or not (k in starts or k + len(key) in ends):
                    continue
                keep.append((1000 + k, 1000 + k + len(key), t))
                found.add(t)
        return keep


def find_part(name):
    """Mehrteilig? → (Grundname, Nummer) oder None."""
    s = _clean(name)
    for rx in PART_RE:
        m = rx.search(s)
        if not m:
            continue
        g = m.groups()[-1]
        n = WORDNUM.get(g.casefold()) if not g.isdigit() else int(g)
        base = s[:m.start()]
        base = re.sub(r"^\d{1,4}\s+", "", base)               # führende Nummerierung
        base = re.sub(r"[\s\-–:,(\[]+$", "", base).strip()
        if len(compact(base)) < 3 or n is None:
            continue
        return base, n
    return None


# Wörter, die kein Name sind (für „sinnvoller Titel?“ und „neue Namen“)
GENERIC = {"img", "dsc", "dscn", "dcim", "pic", "pics", "pict", "picture", "image", "images", "bild", "bilder", "foto",
           "fotos", "photo", "photos", "video", "videos", "vid", "vids", "clip", "clips", "movie", "film", "file", "datei",
           "untitled", "unbenannt", "neu", "new", "neuer", "ordner", "folder", "screenshot", "scan", "source", "trailer",
           "sample", "preview", "thumb", "thumbs", "mix", "collection", "sammlung", "pack", "set", "sets", "misc",
           "diverse", "sonstiges", "rest", "temp", "tmp", "test", "download", "downloads", "private", "privat",
           "best", "full", "scene", "scenes", "part", "teil", "folge",
           "episode", "vol", "zu", "sortieren", "entscheiden", "unklar", "noch", "serie", "serien", "series",
           "darsteller", "model", "models", "studio", "studios", "galerie", "gallery", "album", "alben", "archiv",
           "archive", "backup", "alt", "old", "german", "deutsch"}
DATE_NAME_RE = re.compile(r"^([A-Za-z][A-Za-z0-9_.]{2,30}?)[-_ .]+(?:19|20)\d\d[-_.]?\d\d[-_.]?\d\d")
PREFIX_RE = re.compile(r"^\s*(.{3,40}?)\s+[-–—]+\s+\S")
MULTI_RE = re.compile(r"\s(?:&|\+|und|and|x|vs\.?|feat\.?|with|mit)\s|,", re.I)


def meaningful(name):
    """Sagt der Name etwas aus? Nein bei reinen Nummern, Zufallszeichen (Hashes) und Allerweltswörtern."""
    words = [w for w in re.split(r"[^0-9A-Za-zÀ-ÖØ-öø-ÿß]+", _clean(name)) if w]
    good = 0
    for w in words:
        lw = w.casefold()
        letters = len(re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿß]", w))
        if len(w) < 3 or lw in STOP or lw in GENERIC or letters < 3 or letters * 2 < len(w):
            continue          # zu kurz, Allerweltswort oder überwiegend Ziffern („bmf1081500k“)
        if len(re.findall(r"(?<=\d)(?=\D)|(?<=\D)(?=\d)", w)) >= 3:
            continue          # Zufallskennung wie 0gmmqg19ima8norh2o4h2
        if len(w) >= 6 and not re.search(r"[aeiouyäöü]", lw):
            continue          # Zeichensalat ohne Vokale
        good += 1
    return good > 0


def looks_like_name(name):
    """Ganzer Ordnername sieht aus wie ein Name: 1–3 Wörter, nur Buchstaben, groß geschrieben, keine Allerweltswörter."""
    s = _clean(name)
    words = s.split()
    if not 1 <= len(words) <= 3 or len(s) > 40 or MULTI_RE.search(" " + s + " "):
        return False
    for w in words:
        if not re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿß][A-Za-zÀ-ÖØ-öø-ÿß'-]{1,24}", w):
            return False
        if w.casefold() in STOP or w.casefold() in GENERIC or len(set(w.casefold())) < 3:
            return False
    return words[0][0].isupper()


def name_candidate(name):
    """Möglicher Name vorne im Titel: „Name - Titel“ oder „name-2020-09-30 …“ → (Name, stark?) oder None."""
    s = re.sub(r"[._]+", " ", name).strip()
    m = DATE_NAME_RE.match(name.strip())
    if m:
        cand, strong = re.sub(r"[._]+", " ", m.group(1)).strip(), True
    else:
        m = PREFIX_RE.match(s)
        if not m:
            return None
        cand = m.group(1).strip(" -–—")
        # ein einzelnes Wort im Stil eines Benutzernamens („NutzerBeispiel - …“, „nutzer69 - …“) reicht schon einmal
        strong = " " not in cand and bool(re.search(r"[a-zäöü][A-ZÄÖÜ]|[A-Za-z]\d", cand))
    if MULTI_RE.search(" " + cand + " "):
        return None
    words = cand.split()
    while len(words) > 1 and words[-1].casefold() in STOP:
        words.pop()
    cand = " ".join(words)
    if not 1 <= len(words) <= 3 or re.fullmatch(r"[\d\s]+", cand):
        return None
    letters = [t for t in tokens(cand) if not t.isdigit()]
    if not letters or len("".join(letters)) < 4 or all(t in STOP or t in GENERIC for t in letters):
        return None
    if any(t in GENERIC for t in letters) and len(letters) == 1:
        return None
    return cand, strong


WORD_RE = re.compile(r"[0-9A-Za-zÀ-ÖØ-öø-ÿß]+")
COMMON = {"big", "small", "first", "time", "real",
          "my", "her", "his", "your", "deine", "meine", "dein", "mein", "ich", "mich", "dich", "mir", "dir", "sie",
          "er", "wir", "ihr", "ein", "eine", "einen", "im", "am", "auf", "aus", "bei", "beim", "nach", "vom", "zum",
          "zur", "erste", "erstes", "ganz", "live", "show", "home", "hd", "uhd", "fullhd", "full", "cut",
          "edit", "version", "trailer", "teaser", "intro", "bonus", "extra", "gets", "get", "takes", "take", "solo"}


def frequent_names(names, min_items):
    """Namen, die irgendwo im Titel immer wieder vorkommen – in beliebiger Schreibweise (Groß/klein, mit/ohne
    Leer- und Sonderzeichen, camelCase). Damit es ein Name und kein Allerweltswort ist, muss er fast immer am Anfang
    oder am Ende des Titels stehen (mindestens 60 %) (Zahlen, Auflösung usw. nicht mitgezählt). → {Schlüssel: Anzeigename}"""
    seen, edge, forms = {}, {}, {}
    for idx, name in enumerate(names):
        words = [w for w in WORD_RE.findall(_clean(name)) if not w.isdigit() and len(w) > 2 and w.casefold() not in STOP
                 and not re.fullmatch(r"\d+[pk]|\d+x\d+", w.casefold())]
        n = len(words)
        local = set()
        for i in range(n):
            for j in range(i + 1, min(n, i + 3) + 1):
                gram = words[i:j]
                low = [w.casefold() for w in gram]
                if any(w in GENERIC or w in COMMON or (w in STOP) for w in low):
                    continue
                key = squash(compact(" ".join(gram)))
                if len(key) < 5 or key in local:
                    continue
                local.add(key)
                seen.setdefault(key, set()).add(idx)
                if i == 0 or j == n:
                    edge[key] = edge.get(key, 0) + 1
                f = forms.setdefault(key, {})
                disp = " ".join(gram) if len(gram) > 1 else gram[0]
                f[disp] = f.get(disp, 0) + 1
    out = {}
    cands = sorted(((k, v) for k, v in seen.items() if len(v) >= min_items and edge.get(k, 0) >= 0.6 * len(v)),
                   key=lambda kv: (-len(kv[1]), len(kv[0])))
    for key, items in cands:
        # kürzere/längere Varianten mit (fast) denselben Einträgen nur einmal
        if any((key in k or k in key) and len(items & seen[k]) >= 0.8 * len(items) for k in out):
            continue
        out[key] = max(forms[key].items(), key=lambda kv: kv[1])[0]
    return out


REL_TECH = {"dvdrip", "bdrip", "brrip", "webrip", "web", "webdl", "hdtv", "hdrip", "dvdr", "xvid", "divx", "x264",
            "x265", "h264", "h265", "hevc", "mp4", "wmv", "avi", "mkv", "1080p", "720p", "480p", "2160p", "4k", "internal",
            "repack", "proper", "rerip", "split", "scenes", "imageset", "uhd"}
REL_STOP = REL_TECH | {"dvd", "complete", "german", "english", "multi"}
REL_MARK = set()          # Kennwörter, an denen ein Release ohne Datum zu erkennen ist (eigene Liste)
REL_NUM = re.compile(r"^(?:disc|disk|cd|dvd|part|pt|vol|volume|teil|scene|szene|ep|e)(\d{1,3})$", re.I)


def find_release(name):
    """Release („Titel.Kennwort.DVDRip.XviD-Gruppe“, „Seite.14.04.04.Darsteller.Titel.1080p.MP4-Gruppe“)
    → (Serienname, Folgen-Nummer oder None, Folgen-Titel oder None) bzw. None."""
    raw = name.strip()
    raw = re.sub(r"-[A-Za-z0-9]{2,15}$", "", raw)           # Release-Gruppe am Ende
    words = [w for w in re.split(r"[._\s]+", raw) if w]
    low = [w.casefold() for w in words]
    dated = 0
    for i in range(1, 4):                                    # Seitenname aus 1–3 Wörtern, dann JJ.MM.TT
        d3 = words[i:i + 3]
        if len(words) > i + 3 and len(d3) == 3 and all(re.fullmatch(r"\d{2}", w) for w in d3) \
                and all(re.search(r"[A-Za-z]", w) for w in words[:i]) and 1 <= int(d3[1]) <= 12 and 1 <= int(d3[2]) <= 31:
            dated = i
            break
    marks = REL_MARK.intersection(low)
    if not dated and not (marks and (any(w in REL_TECH for w in low) or len(marks) >= 2)):
        return None
    # Seite mit Datum: Seite.JJ.MM.TT.Darsteller.Titel … (auch ohne Kennwort: „sa.14.03.27.max.muster.titel“)
    if dated:
        i = dated
        rest = []
        for w in words[i + 3:]:
            if w.casefold() in REL_STOP or w.casefold() in REL_MARK:
                break
            rest.append(w)
        return " ".join(words[:i]), None, f"20{words[i]}-{words[i + 1]}-{words[i + 2]}" + (" " + " ".join(rest) if rest else "")
    title, n = [], None
    for w in words:
        lw = w.casefold()
        m = REL_NUM.match(w)
        if m:
            n = int(m.group(1))
            continue
        if lw in REL_STOP:
            if title:
                break
            continue
        title.append(w)
    for w in words:                                            # DiSC2 / CD1 auch hinter den Release-Angaben
        m = REL_NUM.match(w)
        if m and n is None:
            n = int(m.group(1))
    while len(title) > 1 and re.fullmatch(r"\d{3,}", title[0]):
        title.pop(0)                                           # laufende Nummer vorne („424 Titel …“)
    while title and title[-1].casefold() in ("a", "the", "an", "ein", "eine", "der", "die", "das"):
        title.pop()
    if title and title[-1].isdigit() and len(title) > 1 and len(title[-1]) <= 3:
        n = n or int(title.pop())                              # „Ein Titel 4“
    if not title or len(compact(" ".join(title))) < 3:
        return None
    return " ".join(title), n, None


# Bekannte Seiten/Studios: „seite-a titel eins-lrg“ → Serie „Seite-A“, Folge „titel eins“.
# „Name|Kurz1|Kurz2“: weitere Schreibweisen/Kürzel derselben Serie (z. B. „SeiteA|sa“). Die Liste kommt vom Server.
DEFAULT_SITES = []
SITE_TAIL = re.compile(r"[-_ .](?:lrg|med|sml|hd|sd|full|\d{3,4}p|4k|mp4|wmv|hq)$", re.I)


def words_of_prefix(name, ntok):
    """Anzahl der Wörter (getrennt durch . _ Leerzeichen -) am Anfang, die die ersten ntok Tokens enthalten."""
    words = [w for w in re.split(r"[._\s]+|(?<=\w)-(?=\w)|\s-\s", name) if w]
    have = 0
    for i, w in enumerate(words):
        have += len(tokens(w, False))
        if have >= ntok:
            return i + 1
    return len(words)


def site_rest(name, words_matched):
    """Rest des Titels nach dem Seitennamen (ohne Anhängsel wie „-lrg“, Auflösung, Release-Angaben)."""
    s = name
    for _ in range(3):
        s2 = SITE_TAIL.sub("", s)
        if s2 == s:
            break
        s = s2
    words = [w for w in re.split(r"[._\s]+|(?<=\w)-(?=\w)|\s-\s", s) if w]
    rest = words[words_matched:] if words_matched < len(words) else []
    out = []
    for w in rest:
        if w.casefold() in REL_STOP:
            break
        out.append(w)
    return " ".join(out).strip(" -–—_")


def safe_name(s):
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", s)
    s = re.sub(r"\s+", " ", s).strip(" .")
    return s[:120] or "Ohne Namen"


def join(*parts):
    out = []
    for p in parts:
        for x in (p or "").split("/"):
            x = x.strip()
            if x:
                out.append(x)
    return "/".join(out)


def is_under(path, base):
    return path == base or (base == "" ) or path.startswith(base + "/")


# ------------------------------------------------------------------ Hauptklasse
# Eigene Wortlisten und Seiten liegen nur auf dem Server (DATA_DIR/sorter-lists.json) – nicht im Programm.
# Sie ergänzen die neutralen Listen oben und bleiben bei jedem Update erhalten.
LISTS_FILE = os.path.join(config.DATA_DIR, "sorter-lists.json")
_LIST_TARGETS = (("stop", STOP), ("generic", GENERIC), ("common", COMMON), ("release_words", REL_STOP),
                 ("release_marks", REL_MARK))


_BUILTIN = {key: set(target) for key, target in _LIST_TARGETS}
LIST_KEYS = [k for k, _ in _LIST_TARGETS] + ["sites"]


def load_lists(path=None):
    """Eigene Listen vom Server einlesen und zu den eingebauten hinzunehmen (vorher zurücksetzen, damit
    entfernte Wörter auch wirklich wegfallen)."""
    path = path or LISTS_FILE
    for key, target in _LIST_TARGETS:
        target.clear()
        target |= _BUILTIN[key]
    DEFAULT_SITES[:] = []
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
    except FileNotFoundError:
        d = _seed_lists(path)
    except (OSError, ValueError) as err:
        log.warning("Sortieren: eigene Listen nicht lesbar (%s)", err)
        d = {}
    for key, target in _LIST_TARGETS:
        target |= {str(w).casefold() for w in (d.get(key) or []) if str(w).strip()}
    if isinstance(d.get("sites"), list):
        DEFAULT_SITES[:] = [str(x).strip() for x in d["sites"] if str(x).strip()]
    return d


def _seed_lists(path):
    """Noch keine eigenen Listen: leere Vorlage anlegen, die sich auf dem Server ergänzen lässt."""
    d = {"stop": [], "generic": [], "common": [], "release_words": [], "release_marks": [], "sites": []}
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "x", encoding="utf-8") as fh:
            json.dump(d, fh, ensure_ascii=False, indent=1)
    except OSError:
        pass
    return d


def read_lists(path=None):
    path = path or LISTS_FILE
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        d = {}
    return {k: [str(x) for x in (d.get(k) or []) if str(x).strip()] for k in LIST_KEYS}


def save_lists(data, path=None):
    """Eigene Listen speichern (nur auf dem Server) und sofort übernehmen."""
    path = path or LISTS_FILE
    if isinstance(data, (str, bytes)):
        try:
            data = json.loads(data)
        except ValueError as e:
            raise ValueError("Keine gültige Listen-Datei (kein JSON)") from e
    if not isinstance(data, dict) or not any(k in data for k in LIST_KEYS):
        raise ValueError("Keine Listen gefunden – erwartet: " + ", ".join(LIST_KEYS))
    out = {}
    for k in LIST_KEYS:
        v = data.get(k) or []
        if isinstance(v, str):
            v = re.split(r"[\n,]+", v)
        seen, lst = set(), []
        for x in v:
            x = str(x).strip()
            if x and x.casefold() not in seen:
                seen.add(x.casefold())
                lst.append(x)
        out[k] = lst
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    load_lists(path)
    return out


class Sorter:
    def __init__(self, app):
        load_lists()
        self.app = app
        self.settings = app.settings
        self.lock = threading.Lock()
        self.plan = None
        self.job = None
        self.pjob = None          # Vorschau in Arbeit: Phase, Fortschritt, Fehler
        os.makedirs(RUN_DIR, exist_ok=True)

    # ---------------------------------------------------------- Profile
    def profiles(self):
        return self.settings.data.setdefault("sorter_profiles", [])

    def profile(self, pid):
        for p in self.profiles():
            if p["id"] == pid:
                return p
        raise ValueError("Profil nicht gefunden")

    @staticmethod
    def _norm_profile(p):
        p = dict(p)
        p["name"] = (p.get("name") or "Sortieren").strip()[:80]
        p["source"] = (p.get("source") or "").strip("/")
        p["target"] = (p.get("target") or "").strip("/")
        p.setdefault("rules", [])
        types = dict(DEFAULT_TYPES)
        types.update({k: safe_name(v) if (v or "").strip() else "" for k, v in (p.get("types") or {}).items() if k in TYPES})
        p["types"] = types
        p["tidy"] = [x.strip("/") for x in (p.get("tidy") or []) if (x or "").strip("/")]
        p["aliases"] = [{"alias": a["alias"].strip(), "main": a["main"].strip()} for a in (p.get("aliases") or [])
                        if (a.get("alias") or "").strip() and (a.get("main") or "").strip()]
        p["ignore"] = [x for x in (p.get("ignore") if p.get("ignore") is not None else DEFAULT_IGNORE) if x]
        p["skip_folders"] = [x for x in (p.get("skip_folders") if p.get("skip_folders") is not None else [UNDECIDED]) if x]
        p["fallback"] = (p.get("fallback") if p.get("fallback") is not None else UNDECIDED + "/Unklar").strip("/")
        p["drop_digits"] = bool(p.get("drop_digits", True))
        p["folder_names"] = p.get("folder_names", True) is not False
        p["recheck"] = p.get("recheck", True) is not False          # nicht Erkanntes jedes Mal nochmal prüfen
        p["remove_empty"] = bool(p.get("remove_empty", False))       # nach dem Verschieben leere Ordner entfernen
        p["flatten"] = p.get("flatten", True) is not False          # Aufräumen: Unterordner auflösen
        p["image_sets"] = p.get("image_sets", True) is not False    # reine Bildordner als Bilderserie behalten
        try:
            p["descend"] = max(0, min(int(p.get("descend", 2)), 5))
        except (TypeError, ValueError):
            p["descend"] = 2
        rules = []
        for r in p["rules"]:
            t = r.get("type")
            if t not in ("known", "parts", "match"):
                continue
            r = dict(r)
            r["id"] = r.get("id") or uuidlib.uuid4().hex[:8]
            r["on"] = r.get("on", True) is not False
            if t == "known":
                r["folders"] = [x.strip("/") for x in (r.get("folders") or []) if (x or "").strip("/")]
                r["typesub"] = r.get("typesub", True) is not False
                r["multi"] = (r.get("multi") or "").strip("/")
                r["new"] = (r.get("new") or "").strip("/")
                try:
                    r["new_min"] = max(1, min(int(r.get("new_min", 2)), 50))
                except (TypeError, ValueError):
                    r["new_min"] = 2
            elif t == "parts":
                r["folder"] = (r.get("folder") or "").strip("/")
                r["new"] = (r.get("new") or "").strip("/")
                r["sub"] = (r.get("sub") or "Teil {n}").strip("/")
                r["releases"] = r.get("releases", True) is not False
                r["sites"] = [x.strip() for x in (r.get("sites") or []) if (x or "").strip()]   # leer = eigene Liste
            else:
                r["mode"] = r.get("mode") if r.get("mode") in ("contains", "glob", "regex") else "contains"
                r["pattern"] = (r.get("pattern") or "").strip()
                r["kind"] = r.get("kind") if r.get("kind") in ("any", "file", "folder") + TYPES else "any"
                r["dest"] = (r.get("dest") or "").strip("/")
                if r["mode"] == "regex" and r["pattern"]:
                    try:
                        re.compile(r["pattern"])
                    except re.error as e:
                        raise ValueError(f"Regel „{r['pattern']}“: ungültiger Ausdruck ({e})") from e
            rules.append(r)
        p["rules"] = rules
        if p.get("kind") == "collection":
            from . import collection  # noqa: PLC0415
            collection.defaults(p)
        else:
            p["kind"] = "rules"
        return p

    def save_profile(self, body):
        p = self._norm_profile(body)
        if not p.get("pool") or not self.settings.pool(p["pool"]):
            raise ValueError("Bitte einen Pool wählen")
        with self.settings.lock:
            lst = self.profiles()
            if not p.get("id"):
                p["id"] = uuidlib.uuid4().hex[:8]
                lst.append(p)
            else:
                for i, x in enumerate(lst):
                    if x["id"] == p["id"]:
                        lst[i] = p
                        break
                else:
                    lst.append(p)
            self.settings.save()
        return p

    def find_profile(self, ref):
        """Profil über ID oder Namen (Groß/klein egal)."""
        ref = str(ref or "").strip()
        for p in self.profiles():
            if p["id"] == ref:
                return p
        for p in self.profiles():
            if p["name"].casefold() == ref.casefold():
                return p
        raise ValueError(f"Profil „{ref}“ nicht gefunden")

    # ---------------------------------------------------------- Export / Import
    def export_profile(self, pid):
        """Profil als übertragbare Datei: ohne interne ID, Pool zusätzlich mit Namen (für andere RAIDPools)."""
        p = json.loads(json.dumps(self.profile(pid)))
        pool = self.settings.pool(p.get("pool"))
        p.pop("id", None)
        p["pool_name"] = pool["name"] if pool else ""
        data = {"kind": EXPORT_KIND, "version": 1, "exported": int(time.time()), "profile": p}
        return {"data": data, "name": f"Sortierprofil {safe_name(p['name'])}.json"}

    def _pool_for_import(self, *cands):
        pools = self.settings.data.get("pools", [])
        for c in cands:
            c = str(c or "").strip()
            if not c:
                continue
            p = self.settings.pool(c) or next((x for x in pools if x["name"].casefold() == c.casefold()), None)
            if p:
                return p
        return pools[0] if len(pools) == 1 else None

    def import_profile(self, data, pool=None, fallback_pool=None, replace=None):
        """Profil aus einer Export-Datei übernehmen. pool = Pool erzwingen; sonst Pool aus der Datei (ID, dann Name),
        sonst fallback_pool. replace = vorhandenes Profil (ID) überschreiben, sonst als neues Profil anlegen."""
        if isinstance(data, (str, bytes)):
            try:
                data = json.loads(data)
            except ValueError as e:
                raise ValueError("Die Datei ist kein gültiges Sortierprofil (kein JSON)") from e
        prof = data.get("profile") if isinstance(data, dict) and data.get("kind") == EXPORT_KIND else data
        if not isinstance(prof, dict) or not isinstance(prof.get("rules", []), list) or \
                not any(k in prof for k in ("rules", "source", "target", "tidy")):
            raise ValueError("Die Datei ist kein Sortierprofil")
        p = json.loads(json.dumps(prof))
        p.pop("id", None)
        target_pool = self._pool_for_import(pool) if pool else \
            self._pool_for_import(p.get("pool"), p.get("pool_name"), fallback_pool)
        if not target_pool:
            raise ValueError("Den Pool aus der Datei gibt es hier nicht – bitte einen Pool wählen")
        p["pool"] = target_pool["id"]
        p.pop("pool_name", None)
        if replace:
            p["id"] = self.profile(replace)["id"]
        else:
            names = {x["name"].casefold() for x in self.profiles()}
            base = (p.get("name") or "Sortieren").strip()[:70]
            name, k = base, 1
            while name.casefold() in names:
                k += 1
                name = f"{base} (importiert{'' if k == 2 else ' ' + str(k - 1)})"
            p["name"] = name
        return self.save_profile(p)

    def learn(self, pid, cls, key, name):
        """Korrektur aus der Vorschau merken: Kennwort → Darsteller (Zusatzname), Serie oder Film."""
        p = json.loads(json.dumps(self.find_profile(pid)))
        if p.get("kind") != "collection":
            raise ValueError("Merken gibt es nur bei „Sammlung sortieren“")
        key, name = (key or "").strip(), (name or "").strip()
        if len(compact(key, False)) < 3 or not name:
            raise ValueError("Bitte ein Kennwort (mind. 3 Zeichen) und einen Namen angeben")
        if cls == "performer":
            p["aliases"] = [a for a in p["aliases"] if compact(a["alias"], False) != compact(key, False)]
            p["aliases"].append({"alias": key, "main": name})
        elif cls in ("series", "film"):
            p["learned"] = [e for e in p.get("learned") or [] if compact(e["key"], False) != compact(key, False)]
            p["learned"].append({"cls": cls, "key": key, "name": name})
        else:
            raise ValueError("Unbekannte Art")
        return self.save_profile(p)

    def delete_profile(self, pid):
        with self.settings.lock:
            self.settings.data["sorter_profiles"] = [p for p in self.profiles() if p["id"] != pid]
            self.settings.save()
        if self.plan and self.plan["profile"] == pid:
            self.plan = None
        return {"ok": True}

    # ---------------------------------------------------------- Index lesen
    def _db(self):
        db = sqlite3.connect(config.INDEX_DB, timeout=30)
        return db

    @staticmethod
    def _range(prefix):
        if not prefix:
            return "", "\U0010ffff"
        return prefix + "/", prefix + "0"

    def _children(self, db, pool, parent):
        """Direkte Unterordner (Name -> Pfad) aus dem Index."""
        rows = db.execute("SELECT path, name FROM folders WHERE pool=? AND parent=?", (pool, parent)).fetchall()
        return {r[1]: r[0] for r in rows if r[0]}

    def _files_under(self, db, pool, prefix):
        lo, hi = self._range(prefix)
        return db.execute("SELECT path, size FROM files WHERE pool=? AND path>=? AND path<?", (pool, lo, hi)).fetchall()

    def _units(self, db, pool, base, ignore):
        """Einträge direkt in base: Ordner (mit Typ nach Inhalt) und Dateien."""
        n = len(base) + 1 if base else 0
        folders = {}
        files = []
        for path, size in self._files_under(db, pool, base):
            rest = path[n:]
            if "/" in rest:
                top = rest.split("/", 1)[0]
                f = folders.setdefault(top, {"files": 0, "bytes": 0, "by": {}})
                f["files"] += 1
                f["bytes"] += size or 0
                k = self._kind(rest.rsplit("/", 1)[-1])
                f["by"][k] = f["by"].get(k, 0) + (size or 0) + 1
            else:
                if any(fnmatch.fnmatch(rest.casefold(), pat.casefold()) for pat in ignore):
                    continue
                files.append({"name": rest, "dir": False, "files": 1, "bytes": size or 0, "kind": self._kind(rest)})
        # auch leere Ordner aus der Ordnerliste
        for name in self._children(db, pool, base):
            folders.setdefault(name, {"files": 0, "bytes": 0, "by": {}})
        units = []
        for name, f in folders.items():
            by = f["by"]
            kind = max(by, key=by.get) if by else "other"
            units.append({"name": name, "dir": True, "files": f["files"], "bytes": f["bytes"], "kind": kind})
        units.sort(key=lambda u: (not u["dir"], u["name"].casefold()))
        return units + files

    @staticmethod
    def _kind(name):
        k = kind_of(name)
        return {"image": "image", "video": "video", "audio": "audio", "pdf": "doc", "doc": "doc"}.get(k, "other")

    # ---------------------------------------------------------- Vorschau
    def _phase(self, text=None, done=None, total=None):
        pj = self.pjob
        if not pj:
            return
        if text is not None:
            pj["phase"] = text
            pj["done"], pj["total"] = 0, 0
        if done is not None:
            pj["done"] = done
        if total is not None:
            pj["total"] = total

    def preview_running(self):
        return bool(self.pjob and self.pjob.get("running"))

    def preview_start(self, pid, mode="all"):
        """Vorschau im Hintergrund erstellen – die Oberfläche zeigt solange den Fortschritt (sorter/status → preview_job)."""
        prof = self.profile(pid)
        if not self.settings.pool(prof["pool"]):
            raise ValueError("Pool nicht gefunden")
        if self.job and self.job.get("running"):
            raise ValueError("Es läuft gerade ein Sortier-Auftrag")
        if self.preview_running():
            raise ValueError("Eine Vorschau wird gerade erstellt")

        def run():
            try:
                self.preview(pid, mode)
            except Exception as err:  # noqa: BLE001
                log.exception("Sortier-Vorschau")
                if self.pjob:
                    self.pjob.update(running=False, error=str(err), finished=time.time())
        self.pjob = {"running": True, "profile": prof["id"], "profile_name": prof["name"], "started": time.time(),
                     "phase": "Wird vorbereitet", "done": 0, "total": 0, "error": None, "finished": None}
        threading.Thread(target=run, daemon=True, name="sorter-preview").start()
        return {"ok": True, "started": True}

    def preview(self, pid, mode="all"):
        """mode: all = Quelle + (wenn eingestellt) nicht Erkanntes; recheck = nur nicht Erkanntes nochmal prüfen."""
        prof = dict(self.profile(pid), _mode=mode if mode in ("all", "recheck") else "all")
        pool = prof["pool"]
        if not self.settings.pool(pool):
            raise ValueError("Pool nicht gefunden")
        if self.job and self.job.get("running"):
            raise ValueError("Es läuft gerade ein Sortier-Auftrag")
        if not (self.pjob and self.pjob.get("running") and self.pjob.get("profile") == pid):
            self.pjob = {"running": True, "profile": pid, "profile_name": prof["name"], "started": time.time(),
                         "phase": "Wird vorbereitet", "done": 0, "total": 0, "error": None, "finished": None}
        t0 = time.time()
        db = self._db()
        try:
            plan = self._build(db, prof)
        except Exception as err:
            self.pjob.update(running=False, error=str(err), finished=time.time())
            raise
        finally:
            db.close()
        scan = None
        try:
            scan = self.app.index.scan_info(pool)
        except Exception:  # noqa: BLE001
            pass
        plan.update(id=uuidlib.uuid4().hex[:8], profile=pid, profile_name=prof["name"], pool=pool,
                    ignore=plan.pop("ignore", None) or prof["ignore"], kind=prof.get("kind", "rules"),
                    mode=prof["_mode"], sources=plan.pop("sources", []),
                    created=time.time(), took=round(time.time() - t0, 2),
                    index_time=(scan or {}).get("finished"))
        self._summarize(plan)
        with self.lock:
            self.plan = plan
        self.pjob.update(running=False, finished=time.time(), phase="fertig")
        return self.plan_meta()

    def _build(self, db, prof):
        if prof.get("kind") == "collection":
            from . import collection  # noqa: PLC0415
            return collection.build(self, db, prof)
        return self._build_rules(db, prof)

    def _build_rules(self, db, prof):
        pool, target, source = prof["pool"], prof["target"], prof["source"]
        types = prof["types"]
        drop = prof["drop_digits"]
        items = []
        planned = set()           # Zielpfade, die schon vergeben sind (Ordnername kleingeschrieben)
        alias_main = {}
        for a in prof["aliases"]:
            alias_main[compact(a["alias"], drop)] = a["main"]

        def typ(kind):
            return types.get(kind) or ""

        paren_count = {}

        def paren_key(nm):
            m = PAREN_RE.match(_clean(nm))
            return (compact(m.group(1), drop), m.group(1).strip(), int(m.group(2))) if m else None

        def paren_part(nm):
            k = paren_key(nm)
            if k and paren_count.get(k[0], 0) >= 2 and len(k[0]) >= 3:
                return k[1], k[2]
            return None

        # --- Was wird sortiert: die Quelle und (wenn eingestellt) die Ordner mit nicht Erkanntem
        mode = prof.get("_mode", "all")
        main_on = mode != "recheck" and prof.get("source_on", True) is not False
        rechk = []
        if prof.get("recheck", True) or mode == "recheck":
            cands = []
            if prof["fallback"]:
                cands.append(join(target, prof["fallback"].split("{")[0]))
            for r in prof["rules"]:
                if not r["on"]:
                    continue
                if r["type"] == "parts" and (r["new"] or r["folder"]):
                    cands.append(join(target, r["new"] or r["folder"]))
                if r["type"] == "known" and r["multi"]:
                    cands.append(join(target, r["multi"].split("{")[0]))
            for c in cands:
                if c and c != target and c not in rechk and not (source and (is_under(c, source) or is_under(source, c))):
                    rechk.append(c)
        sources_all = ([source] if main_on else []) + rechk

        def in_source(path):
            """Ordner, die selbst sortiert werden, zählen nicht als bekannte Namen oder Serien."""
            return any(is_under(path, x) and path != x for x in sources_all if x)

        sub_res = [re.compile("^" + re.escape(r["sub"]).replace(re.escape("{n}"), r"\d+").replace(re.escape("{name}"), ".*") + "$", re.I)
                   for r in prof["rules"] if r["type"] == "parts"]

        def is_series_dir(path):
            """Schon fertig angelegter Serienordner (enthält Folgen-Ordner) – beim Nachprüfen nicht anfassen."""
            for name in self._children(db, pool, path):
                if re.match(r"^\d{4}-\d\d-\d\d", name) or any(rx.match(name) for rx in sub_res):
                    return True
            return False

        # Ordner, die von Regeln/Aufräumen benutzt werden, sind keine zu sortierenden Einträge
        protected = set()
        for r in prof["rules"]:
            if r["type"] == "known":
                protected.update(join(target, f) for f in r["folders"])
            elif r["type"] == "parts":
                protected.add(join(target, r["folder"]))
        protected.update(join(target, t) for t in prof["tidy"])

        self._phase("Vorhandene Ordner einlesen")
        # --- bekannte Namen je known-Regel
        known = {}
        known_names = []          # für Alias-Vorschläge: (rel. Ordnerpfad, Name)
        skip_names = {s.casefold() for s in prof["skip_folders"]} | {v.casefold() for v in types.values() if v}
        for r in prof["rules"]:
            if r["type"] != "known" or not r["on"]:
                continue
            m = Matcher(drop)
            mains = {}
            for f in r["folders"]:
                for name, path in sorted(self._children(db, pool, join(target, f)).items()):
                    if name.casefold() in skip_names or in_source(path):
                        continue
                    m.add(name, path)
                    mains[name.casefold()] = path
                    mains.setdefault(compact(name, drop), path)
                    known_names.append((join(target, f), name, path))
            # Aliase: zeigen auf den Hauptordner (gibt es ihn nicht, wird er im ersten Ordner angelegt)
            for a in prof["aliases"]:
                mp = mains.get(a["main"].casefold()) or mains.get(compact(a["main"], drop))
                if mp is None and r["folders"]:
                    mp = join(target, r["folders"][0], safe_name(a["main"]))
                if mp:
                    m.add(a["alias"], mp, override=True)
                    m.add(a["main"], mp, override=True)
            known[r["id"]] = m

        # --- Einträge der Quelle (mit Unterordnern bis zur eingestellten Tiefe) – einmal lesen, mehrfach nutzen
        ucache = {}

        def units_of(path):
            if path not in ucache:
                ucache[path] = self._units(db, pool, path, prof["ignore"])
            return ucache[path]

        self._phase("Neue Namen suchen")
        # --- neue Namen: wiederkehrende „Name - Titel“, „name-2020-01-31 …“ und Ordner, die wie ein Name heißen
        new_paths = set()
        if any(r["type"] == "known" and r["on"] and r["new"] for r in prof["rules"]) and sources_all:
            counts, shown = {}, {}

            def count(name, is_dir):
                c = name_candidate(name)
                if c:
                    key = compact(c[0], drop)
                    counts[key] = counts.get(key, 0) + (99 if c[1] else 1)
                    shown.setdefault(key, {}).setdefault(c[0], 0)
                    shown[key][c[0]] += 1
                elif is_dir and looks_like_name(name):
                    key = compact(name, drop)
                    counts[key] = counts.get(key, 0) + 99
                    shown.setdefault(key, {}).setdefault(_clean(name), 0)
                    shown[key][_clean(name)] += 1

            def walk(path, depth):
                for u in units_of(path):
                    count(stem(u["name"], u["dir"]), u["dir"])
                    if u["dir"] and depth < prof["descend"]:
                        walk(join(path, u["name"]), depth + 1)

            names_seen = []

            def collect(path, depth):
                for u in units_of(path):
                    names_seen.append(stem(u["name"], u["dir"]))
                    if u["dir"] and depth < prof["descend"]:
                        collect(join(path, u["name"]), depth + 1)

            for x in sources_all:
                walk(x, 0)
                collect(x, 0)
            min_new = min((r["new_min"] for r in prof["rules"] if r["type"] == "known" and r["on"] and r["new"]), default=2)
            for key, disp in frequent_names(names_seen, max(2, min_new)).items():
                k2 = compact(disp, drop)
                if counts.get(k2, 0) < 99:
                    counts[k2] = max(counts.get(k2, 0), 99)      # ist sicher genug: am Rand und oft
                shown.setdefault(k2, {}).setdefault(disp, 0)
                shown[k2][disp] += 50
            for r in prof["rules"]:
                if r["type"] != "known" or not r["on"] or not r["new"]:
                    continue
                m = known[r["id"]]
                base = join(target, r["new"])
                for name, path in sorted(self._children(db, pool, base).items()):     # früher schon angelegte neue Namen
                    if name.casefold() not in skip_names and not in_source(path):
                        m.add(name, path)
                for key, n in sorted(counts.items(), key=lambda kv: -kv[1]):
                    if n < r["new_min"] or not key:
                        continue
                    disp = max(shown[key].items(), key=lambda kv: kv[1])[0]
                    if m.find(disp):
                        continue          # steckt schon ein bekannter Name drin
                    dest = join(base, safe_name(disp))
                    m.add(disp, dest)
                    new_paths.add(dest)

        # --- Serienordner, die es schon gibt
        series_existing = {}
        for r in prof["rules"]:
            if r["type"] == "parts" and r["on"]:
                ex = {}
                for base in {join(target, r["folder"]), join(target, r["new"] or r["folder"])}:
                    for name, path in self._children(db, pool, base).items():
                        if not in_source(path):
                            ex.setdefault(compact(name, drop), path)
                series_existing[r["id"]] = ex
        series_new = {}
        sites = {}
        site_alias = {}
        site_main = {}

        def series_dir(r, base):
            """Ordner der Serie: bekannte Seiten (eigene Liste) direkt unter dem Serienordner, sonst vorhandener
            Ordner oder neu unter „Zu entscheiden“."""
            main = site_main.get(r["id"], {}).get(compact(base, False))
            if main:
                top = join(target, r["folder"] or r["new"])
                for name, path in self._children(db, pool, top).items():
                    if compact(name, False) == compact(main, False) and not in_source(path):
                        return path
                return join(top, safe_name(main))
            key = compact(base, drop)
            sp = series_existing[r["id"]].get(key)
            if sp is None:
                sp = series_new.setdefault((r["id"], key), join(target, r["new"] or r["folder"], safe_name(base)))
            return sp
        for r in prof["rules"]:
            if r["type"] == "parts" and r["on"]:
                m = Matcher(False)
                for name, path in sorted(self._children(db, pool, join(target, r["folder"])).items()):
                    if name.casefold() not in skip_names and not in_source(path):
                        m.add(name, path)                   # vorhandene Serienordner
                for name, path in sorted(self._children(db, pool, join(target, r["new"] or r["folder"])).items()):
                    if name.casefold() not in skip_names and not in_source(path):
                        m.add(name, path)
                alias = {}
                for entry in (r["sites"] or DEFAULT_SITES):
                    parts = [x.strip() for x in entry.split("|") if x.strip()]
                    if not parts:
                        continue
                    for x in parts:
                        m.add(x, ("site", parts[0]))
                        alias.setdefault(compact(x, False), parts[0])
                sites[r["id"]] = m
                site_alias[r["id"]] = alias
                site_main[r["id"]] = {compact(v, False): v for v in alias.values()}

        def add(src_dir, u, dst_dir, rule, note="", cleanup=None):
            src = join(src_dir, u["name"])
            if dst_dir == src_dir:
                return
            if u["dir"] and is_under(dst_dir, src):
                return
            dst = join(dst_dir, u["name"])
            key = dst.casefold()
            if key in planned:
                note = (note + " · " if note else "") + "Name doppelt – wird umbenannt"
            planned.add(key)
            items.append({"i": len(items), "src": src, "dst_dir": dst_dir, "name": u["name"], "dir": u["dir"],
                          "kind": u["kind"], "files": u["files"], "bytes": u["bytes"], "rule": rule,
                          "note": note, "skip": False, "cleanup": cleanup})

        FLAT = {}                 # id(Ordner) -> None (flach) oder Angaben, um Teile auf Folgen zu verteilen

        def apply_rules(u, nm=None):
            nm = nm if nm is not None else stem(u["name"], u["dir"])
            for r in prof["rules"]:
                if not r["on"]:
                    continue
                if r["type"] == "known":
                    hits = known[r["id"]].find(nm)
                    mains = []
                    for h in hits:
                        if h[2] not in mains:
                            mains.append(h[2])
                    if not mains:
                        continue
                    sure = [x for x in mains if x not in new_paths]
                    mains = sure or mains[:1]          # neu erkannte Namen ergeben nie „mehrere“
                    if len(mains) > 1:
                        if r["multi"]:
                            return join(target, r["multi"].replace("{name}", safe_name(_clean(nm)))), r["id"], \
                                "mehrere: " + ", ".join(x.rsplit("/", 1)[-1] for x in mains[:4])
                        continue
                    d = mains[0]
                    note = "neuer Name" if d in new_paths else ""
                    if r["typesub"] and typ(u["kind"]):
                        d = join(d, typ(u["kind"]))
                    return d, r["id"], note
                if r["type"] == "parts":
                    rel = find_release(nm) if r["releases"] else None
                    site = None
                    fp = None if rel else (find_part(nm) or paren_part(nm))
                    if not rel and not fp:
                        for h in sites[r["id"]].find(nm):
                            # nur vorne im Namen (führende Nummern/Klammern egal)
                            lead = [t for t in tokens(nm, False)[:h[0]] if not t.isdigit()]
                            if h[0] < 1000 and not lead:
                                site = h
                                break
                    if rel:
                        base, n, ftitle = rel
                        base = site_alias[r["id"]].get(compact(base, False), base)     # „sa“ → „SeiteA“
                        note = "Release"
                    elif site:
                        tgt = site[2]
                        rest = site_rest(nm, words_of_prefix(nm, site[1]))
                        if isinstance(tgt, tuple):
                            base = tgt[1]
                            sp = series_dir(r, base)
                        else:
                            sp = tgt
                        if u["dir"]:
                            FLAT[id(u)] = None
                        return join(sp, safe_name(rest) if rest else r["sub"].replace("{n}", "01").replace("{name}", "")), \
                            r["id"], "Seite/Serie"
                    else:
                        if not fp:
                            continue
                        base, n = fp
                        ftitle, note = None, ""
                    sp = series_dir(r, base)
                    sub = safe_name(ftitle) if ftitle else \
                        r["sub"].replace("{n}", f"{(n or 1):02d}").replace("{name}", safe_name(base))
                    if rel:                       # Release-Ordner: Inhalt direkt in die Folge(n)
                        FLAT[id(u)] = None if ftitle else (sp, r["sub"], base, n)
                    elif u["dir"]:
                        FLAT[id(u)] = None        # Ordner einer Folge: Inhalt direkt in den Folgen-Ordner
                    return join(sp, sub), r["id"], note
                if r["type"] == "match":
                    k = r["kind"]
                    if k == "file" and u["dir"] or k == "folder" and not u["dir"]:
                        continue
                    if k in TYPES and u["kind"] != k:
                        continue
                    grp = ()
                    if r["pattern"]:
                        if r["mode"] == "contains":
                            words = tokens(r["pattern"], False)
                            hay = " " + " ".join(tokens(u["name"], False)) + " "
                            hayc = "".join(tokens(u["name"], False))
                            if not all((" " + w + " ") in hay or (len(w) >= 4 and w in hayc) for w in words):
                                continue
                        elif r["mode"] == "glob":
                            if not fnmatch.fnmatch(u["name"].casefold(), r["pattern"].casefold()):
                                continue
                        else:
                            mm = re.search(r["pattern"], u["name"], re.I)
                            if not mm:
                                continue
                            grp = mm.groups()
                    d = r["dest"].replace("{name}", safe_name(_clean(nm))).replace("{typ}", typ(u["kind"]))
                    for gi, gv in enumerate(grp, 1):
                        d = d.replace("{%d}" % gi, safe_name(gv or ""))
                    return join(target, d), r["id"], ""
            return None, "rest", ""

        def spill(path, dst, rule, note, cleanup):
            """Alle Dateien eines Ordners (auch aus Unterordnern) flach nach dst – der Ordner fällt weg."""
            for v in units_of(path):
                if v["dir"]:
                    spill(join(path, v["name"]), dst, rule, note, cleanup)
                else:
                    add(path, v, dst, rule, note, cleanup=cleanup)

        def spill_parts(path, info, rule, note):
            """Release mit mehreren Teilen: CD1/CD2-Ordner bzw. Dateien „…cd2“, „…a“/„…b“ → Folge 01, 02 …"""
            sp, subt, base, n0 = info
            files = []

            def collect(p, parts):
                for v in units_of(p):
                    if v["dir"]:
                        collect(join(p, v["name"]), parts + [v["name"]])
                    else:
                        files.append((p, v, parts))
            collect(path, [])
            # Buchstaben am Ende: „miaficka“/„miafickb“ – nur, wenn es mehrere Videos mit gleichem Anfang gibt
            groups = {}
            for p, v, _ in files:
                st = os.path.splitext(v["name"])[0]
                if v["kind"] == "video" and len(st) > 2 and st[-1].isalpha() and st[-1].islower() == st[-2].islower():
                    groups.setdefault((p, st[:-1].casefold()), []).append(st[-1].casefold())
            letters = {k: g for k, g in groups.items() if len(g) >= 2 and len(set(g)) == len(g)
                       and all("a" <= c <= "h" for c in g)}
            for p, v, parts in files:
                n = None
                for part in parts:
                    m = REL_NUM.match(re.sub(r"[\s._-]+", "", part))
                    if m:
                        n = int(m.group(1))
                st = os.path.splitext(v["name"])[0]
                if n is None:
                    m = re.search(r"(?:cd|disc|disk|dvd|part|pt|teil)[\s._-]?(\d{1,2})$", st, re.I)
                    if m:
                        n = int(m.group(1))
                if n is None and (p, st[:-1].casefold()) in letters:
                    n = ord(st[-1].casefold()) - 96
                n = n or n0 or 1
                sub = subt.replace("{n}", f"{n:02d}").replace("{name}", safe_name(base))
                add(p, v, join(sp, sub), rule, note, cleanup=path)

        iset = {}

        def image_set(path):
            """Reiner Bildordner (Bilderserie)? Ignorierte Dateien wie Thumbs.db zählen nicht."""
            if path not in iset:
                ks = [self._kind(p.rsplit("/", 1)[-1]) for p, _ in self._files_under(db, pool, path)
                      if not any(fnmatch.fnmatch(p.rsplit("/", 1)[-1].casefold(), pat.casefold()) for pat in prof["ignore"])]
                iset[path] = bool(ks) and all(k == "image" for k in ks)
            return iset[path]

        def dissolve(path, into, note, cleanup):
            """Ordner auflösen: Dateien nach Typ in die Typ-Ordner von into, Bilderserien bleiben als Ordner."""
            for v in units_of(path):
                if v["dir"]:
                    sub = join(path, v["name"])
                    if prof["image_sets"] and typ("image") and image_set(sub):
                        add(path, v, join(into, typ("image")), "tidy", note, cleanup=cleanup)
                    else:
                        dissolve(sub, into, note, cleanup)
                else:
                    add(path, v, join(into, typ(v["kind"])) if typ(v["kind"]) else into, "tidy", note, cleanup=cleanup)

        def rest_dest(u):
            if not prof["fallback"]:
                return None
            nm = stem(u["name"], u["dir"])
            return join(target, prof["fallback"].replace("{name}", safe_name(_clean(nm))).replace("{typ}", typ(u["kind"])))

        def place(src_dir, u, ctx, depth):
            """Eintrag einordnen. Erst der eigene Name, dann (wenn er nichts ergibt) die Namen der Ordner darüber;
            passt nichts, wird ein Ordner geöffnet und sein Inhalt einzeln eingeordnet.
            True = vollständig erledigt (verschoben oder ganz geleert)."""
            src = join(src_dir, u["name"])
            if src in protected or any(is_under(p, src) for p in protected):
                return True
            own = stem(u["name"], u["dir"])
            names = [(own, "")] if (u["dir"] or meaningful(own) or not ctx) else []
            if prof["folder_names"]:
                names += [(c, c) for c in ctx if (c, c) not in names]
            for nm, via in names:
                FLAT.pop(id(u), None)
                d, rule, note = apply_rules(u, nm)
                if rule != "rest" and d is not None:
                    if via:
                        note = (note + " · " if note else "") + f"über Ordnername „{via}“"
                    if u["dir"] and id(u) in FLAT:
                        if FLAT[id(u)]:
                            spill_parts(src, FLAT[id(u)], rule, note)
                        else:
                            spill(src, d, rule, note, src)
                    else:
                        add(src_dir, u, d, rule, note)
                    return True
            if u["dir"] and depth < prof["descend"]:
                children = units_of(src)
                if children:
                    n0 = len(items)
                    done = [place(src, c, [own] + ctx, depth + 1) for c in children]
                    if all(done):
                        for it in items[n0:]:
                            it["cleanup"] = it["cleanup"] or src      # Ordner ist danach leer → entfernen
                        return True
            return False

        # --- 1) Quelle (und Ordner mit nicht Erkanntem): jeder Eintrag direkt darin (Ordner ggf. geöffnet)
        unmatched = []
        for src_base in sources_all:
            is_main = main_on and src_base == source
            top = units_of(src_base)
            if not is_main:
                top = [u for u in top if not (u["dir"] and is_series_dir(join(src_base, u["name"])))]
            for u in top:                    # „Titel (1)“ und „Titel (2)“ nebeneinander = Teile
                k = paren_key(stem(u["name"], u["dir"]))
                if k:
                    paren_count[k[0]] = paren_count.get(k[0], 0) + 1
            self._phase("Einträge zuordnen" if is_main else f"Nicht Erkanntes nochmal prüfen: „{src_base.rsplit('/', 1)[-1]}“",
                        0, len(top))
            for k, u in enumerate(top):
                self._phase(done=k)
                if place(src_base, u, [], 0):
                    continue
                if not is_main:
                    continue                 # bleibt, wo es ist
                unmatched.append(u)
                d = rest_dest(u)
                if d is not None:
                    add(source, u, d, "rest", "")

        # --- Serienordner bekannter Seiten zusammenführen: „Zu entscheiden/sa“, „Zu entscheiden/SeiteA“ → „Serien/SeiteA“
        for r in prof["rules"]:
            if r["type"] != "parts" or not r["on"] or not site_alias.get(r["id"]):
                continue
            for base in dict.fromkeys(x for x in (join(target, r["folder"]), join(target, r["new"])) if x):
                for name, path in sorted(self._children(db, pool, base).items()):
                    main = site_alias[r["id"]].get(compact(name, False))
                    if not main:
                        continue
                    dest = series_dir(r, main)
                    if dest == path:
                        continue
                    for v in units_of(path):
                        add(path, v, dest, r["id"], f"zusammengeführt mit „{main}“", cleanup=path)

        # --- 2) Aufräumen: Typ-Unterordner herstellen, Alias-Ordner zusammenführen
        for t in (prof["tidy"] if mode != "recheck" else []):
            base = join(target, t)
            subs = self._children(db, pool, base)
            by_name = {n.casefold(): p for n, p in subs.items()}
            self._phase(f"Aufräumen in „{t}“", 0, len(subs))
            for k, (name, path) in enumerate(sorted(subs.items())):
                self._phase(done=k)
                if name.casefold() in skip_names:
                    continue
                main = alias_main.get(compact(name, drop))
                into = path
                note = ""
                if main and main.casefold() != name.casefold():
                    into = by_name.get(main.casefold()) or join(base, safe_name(main))
                    note = f"zusammengeführt mit „{into.rsplit('/', 1)[-1]}“"
                typenames = {v.casefold(): k for k, v in types.items() if v}
                cl = path if into != path else None
                for u in units_of(path):
                    sub = join(path, u["name"])
                    if u["dir"] and u["name"].casefold() in typenames:
                        tkind = typenames[u["name"].casefold()]
                        tdst = join(into, u["name"])
                        for v in units_of(sub):
                            if v["dir"]:
                                vs = join(sub, v["name"])
                                if tkind == "image" and prof["image_sets"] and image_set(vs):
                                    if cl:
                                        add(sub, v, tdst, "tidy", note, cleanup=cl)     # Bilderserie bleibt
                                elif prof["flatten"]:
                                    dissolve(vs, into, note, cl or vs)
                                elif cl:
                                    add(sub, v, tdst, "tidy", note, cleanup=cl)
                            else:
                                d = join(into, typ(v["kind"])) if typ(v["kind"]) else tdst
                                if d != sub:
                                    add(sub, v, d, "tidy", note, cleanup=cl)          # auch: Bild im Videos-Ordner
                        continue
                    if u["dir"]:
                        if prof["image_sets"] and typ("image") and image_set(sub):
                            add(path, u, join(into, typ("image")), "tidy", note, cleanup=cl)
                        elif prof["flatten"]:
                            dissolve(sub, into, note, cl or sub)
                        else:
                            add(path, u, join(into, typ(u["kind"])) if typ(u["kind"]) else into, "tidy", note, cleanup=cl)
                        continue
                    add(path, u, join(into, typ(u["kind"])) if typ(u["kind"]) else into, "tidy", note, cleanup=cl)

        # --- Vorschläge: ähnliche Ordnernamen (mögliche Aliase) und häufige Namensteile im Rest
        self._phase("Vorschläge sammeln")
        empty_roots = []
        if prof.get("remove_empty"):
            for x in sources_all + [join(target, t) for t in prof["tidy"]] + \
                    [join(target, r[k]) for r in prof["rules"] if r["on"] and r["type"] in ("parts", "known")
                     for k in ("folder", "new") if r.get(k)] + \
                    [join(target, f) for r in prof["rules"] if r["on"] and r["type"] == "known" for f in r.get("folders") or []]:
                if x and x != target and x not in empty_roots:
                    empty_roots.append(x)
        return {"items": items, "sources": sources_all, "empty_roots": empty_roots, "suggest": {"aliases": self._alias_suggestions(db, prof, known_names),
                                             "tokens": self._token_suggestions(unmatched, prof)}}

    def _alias_suggestions(self, db, prof, known_names):
        drop = prof["drop_digits"]
        names = list(known_names)
        for t in prof["tidy"]:
            base = join(prof["target"], t)
            for name, path in self._children(db, prof["pool"], base).items():
                names.append((base, name, path))
        seen = {}
        for base, name, path in names:
            seen.setdefault(path, (base, name))
        lst = [(b, n, p, compact(n, drop)) for p, (b, n) in seen.items()]
        have = {(compact(a["alias"], drop), compact(a["main"], drop)) for a in prof["aliases"]}
        have |= {(y, x) for x, y in have}
        out = []
        for i in range(len(lst)):
            for j in range(i + 1, len(lst)):
                a, b = lst[i], lst[j]
                ka, kb = a[3], b[3]
                if not ka or not kb or ka == kb and a[1] == b[1]:
                    continue
                short, long_ = sorted((ka, kb), key=len)
                same = ka == kb
                contains = len(short) >= 6 and short in long_
                if not (same or contains):
                    continue
                if (ka, kb) in have:
                    continue
                out.append({"a": a[1], "a_path": a[2], "b": b[1], "b_path": b[2],
                            "why": "gleiche Schreibweise bis auf Groß/klein, Zeichen oder Zahlen" if same else "ein Name steckt im anderen"})
        return out[:200]

    @staticmethod
    def _token_suggestions(units, prof):
        """Häufige Namensteile bei Einträgen ohne Regel; Teile, die immer zusammen vorkommen, als ein Begriff."""
        where = {}
        first = {}
        for k, u in enumerate(units):
            for pos, t in enumerate(tokens(stem(u["name"], u["dir"]), True)):
                if len(t) < 4 or t in STOP:
                    continue
                where.setdefault(t, set()).add(k)
                first.setdefault(t, pos)
        groups = {}
        for t, ks in where.items():
            if len(ks) >= 3:
                groups.setdefault(frozenset(ks), []).append(t)
        out = []
        for ks, ts in groups.items():
            ts.sort(key=lambda t: first[t])
            out.append({"token": " ".join(ts), "count": len(ks), "example": units[min(ks)]["name"]})
        out.sort(key=lambda x: -x["count"])
        return out[:40]

    def _summarize(self, plan):
        rules = {}
        dests = {}
        for it in plan["items"]:
            r = rules.setdefault(it["rule"], {"units": 0, "files": 0, "bytes": 0})
            r["units"] += 1
            r["files"] += it["files"]
            r["bytes"] += it["bytes"]
            top = it["dst_dir"]
            d = dests.setdefault(top, 0)
            dests[top] = d + 1
        plan["summary"] = {"units": len(plan["items"]), "files": sum(i["files"] for i in plan["items"]),
                           "bytes": sum(i["bytes"] for i in plan["items"]), "rules": rules,
                           "new_folders": len(dests), "notes": sum(1 for i in plan["items"] if i["note"])}

    def plan_meta(self):
        p = self.plan
        if not p:
            return None
        return {k: p.get(k) for k in ("id", "profile", "profile_name", "pool", "created", "took", "index_time",
                                      "summary", "suggest", "mode", "sources", "empty_roots", "kind")} | {"skipped": sum(1 for i in p["items"] if i["skip"])}

    def items(self, plan_id, offset=0, limit=100, q="", rule="", only=""):
        p = self.plan
        if not p or p["id"] != plan_id:
            raise ValueError("Vorschau ist veraltet – bitte neu erstellen")
        lst = p["items"]
        if rule:
            lst = [i for i in lst if i["rule"] == rule]
        if only == "notes":
            lst = [i for i in lst if i["note"]]
        elif only == "skip":
            lst = [i for i in lst if i["skip"]]
        if q:
            ql = q.casefold()
            lst = [i for i in lst if ql in i["src"].casefold() or ql in i["dst_dir"].casefold()]
        return {"total": len(lst), "items": lst[offset:offset + limit]}

    def set_item(self, plan_id, idx, skip=None, dst_dir=None, all_rule=None):
        p = self.plan
        if not p or p["id"] != plan_id:
            raise ValueError("Vorschau ist veraltet – bitte neu erstellen")
        targets = [i for i in p["items"] if i["rule"] == all_rule] if all_rule else [p["items"][int(idx)]]
        for it in targets:
            if skip is not None:
                it["skip"] = bool(skip)
            if dst_dir is not None:
                d = join(*[safe_name(x) for x in dst_dir.split("/") if x.strip()])
                if not d:
                    raise ValueError("Zielordner fehlt")
                it["dst_dir"] = d
                it["rule"] = "hand"
        self._summarize(p)
        return {"ok": True}

    def export_csv(self, plan_id):
        p = self.plan
        if not p or p["id"] != plan_id:
            raise ValueError("Vorschau ist veraltet – bitte neu erstellen")
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";")
        w.writerow(["Übernehmen", "Art", "Alter Pfad", "Neuer Pfad", "Regel", "Dateien", "Bytes", "Hinweis"])
        for i in p["items"]:
            w.writerow(["nein" if i["skip"] else "ja", "Ordner" if i["dir"] else "Datei", i["src"],
                        join(i["dst_dir"], i["name"]), i["rule"], i["files"], i["bytes"], i["note"]])
        return {"csv": "﻿" + buf.getvalue(), "name": f"Sortieren-{p['profile_name']}-Vorschau.csv"}

    # ---------------------------------------------------------- Ausführen
    def _root(self, pool_id):
        pool = self.settings.pool(pool_id)
        if not pool or not self.app.pools.is_mounted(pool):
            raise ValueError("Pool ist nicht eingehängt")
        return os.path.realpath(self.app.pools.mountpoint(pool))

    def apply(self, plan_id):
        if self.app.options.get("read_only"):
            raise ValueError("Schreibschutz aktiv")
        p = self.plan
        if not p or p["id"] != plan_id:
            raise ValueError("Vorschau ist veraltet – bitte neu erstellen")
        if self.job and self.job.get("running"):
            raise ValueError("Es läuft schon ein Sortier-Auftrag")
        root = self._root(p["pool"])
        todo = [i for i in p["items"] if not i["skip"]]
        if not todo and not p.get("empty_roots"):
            raise ValueError("Nichts zu verschieben")
        rid = time.strftime("%Y%m%d-%H%M%S") + "-" + uuidlib.uuid4().hex[:4]
        self.job = {"id": rid, "running": True, "cancel": False, "profile": p["profile_name"], "pool": p["pool"],
                    "total": len(todo), "done": 0, "files": 0, "errors": [], "started": time.time(),
                    "finished": None, "current": None, "state": "läuft", "ignore": p.get("ignore") or [],
                    "empty_roots": p.get("empty_roots") or [], "removed_dirs": 0}
        self.plan = None     # Vorschau ist mit dem Start verbraucht
        threading.Thread(target=self._run, args=(root, todo, rid), daemon=True, name="sorter").start()
        return {"ok": True, "run": rid}

    def cancel(self):
        if self.job and self.job.get("running"):
            self.job["cancel"] = True
        return {"ok": True}

    @staticmethod
    def _unique(path):
        if not os.path.lexists(path):
            return path
        d, n = os.path.split(path)
        s, e = os.path.splitext(n)
        k = 2
        while os.path.lexists(os.path.join(d, f"{s} ({k}){e}")):
            k += 1
        return os.path.join(d, f"{s} ({k}){e}")

    def _mkdirs(self, root, rel, journal):
        """Zielordner anlegen; neu angelegte merken (Rückgängig entfernt sie wieder, wenn leer)."""
        full = root
        for part in rel.split("/"):
            if not part:
                continue
            full = os.path.join(full, part)
            if not os.path.isdir(full):
                os.mkdir(full)
                journal.append(["mkdir", full])

    def _move(self, src, dst, journal):
        try:
            os.rename(src, dst)
        except OSError:
            shutil.move(src, dst)       # anderes Laufwerk / mergerfs verweigert: kopieren und Quelle entfernen
        journal.append(["move", src, dst])
        try:
            self.app.fm._notify("rename", src, dst)
        except Exception:  # noqa: BLE001
            pass

    def _merge(self, src, dst, journal, j):
        """Ordner in vorhandenen Ordner zusammenführen: Datei für Datei, gleichnamige bekommen (2)."""
        for name in sorted(os.listdir(src)):
            if j["cancel"]:
                return
            s = os.path.join(src, name)
            d = os.path.join(dst, name)
            if os.path.isdir(s) and not os.path.islink(s) and os.path.isdir(d):
                self._merge(s, d, journal, j)
                continue
            self._move(s, self._unique(d), journal)
            j["files"] += 1
        try:
            os.rmdir(src)
            journal.append(["rmdir", src])
        except OSError:
            pass

    def _save_journal(self, rid, meta, journal):
        tmp = os.path.join(RUN_DIR, rid + ".json.tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({**meta, "ops": journal}, fh, ensure_ascii=False)
        os.replace(tmp, os.path.join(RUN_DIR, rid + ".json"))

    def _run(self, root, todo, rid):
        from .dupes import lower_priority  # noqa: PLC0415
        lower_priority()
        j = self.job
        journal = []
        meta = {"id": rid, "profile": j["profile"], "pool": j["pool"], "root": root, "started": j["started"],
                "units": len(todo), "undone": False}
        last = time.time()
        try:
            for it in todo:
                if j["cancel"]:
                    break
                src = os.path.join(root, it["src"])
                dst_dir = os.path.join(root, it["dst_dir"])
                j["current"] = it["src"]
                try:
                    if not os.path.lexists(src):
                        raise OSError("nicht mehr vorhanden")
                    self._mkdirs(root, it["dst_dir"], journal)
                    dst = os.path.join(dst_dir, it.get("rename") or it["name"])
                    if it["dir"] and os.path.isdir(src) and os.path.isdir(dst):
                        self._merge(src, dst, journal, j)
                    else:
                        self._move(src, self._unique(dst), journal)
                        j["files"] += it["files"]
                except OSError as e:
                    j["errors"].append(f"{it['src']}: {e.strerror or e}")
                j["done"] += 1
                if time.time() - last > 5:
                    self._save_journal(rid, meta, journal)
                    last = time.time()
            # beim Zusammenführen leer gewordene Alias-Ordner entfernen (nur leere Ordner, von innen nach außen)
            # Ordner, in denen nur noch Dateien wie Thumbs.db liegen, gelten als leer: diese Dateien kommen in den
            # Papierkorb des Pools (.nas-recycle/Sortieren/<Lauf>/…) – Rückgängig holt sie zurück
            junk = j.get("ignore") or []
            keep = set(j.get("empty_roots") or [])        # „leere Ordner entfernen“: darin aufräumen, die Wurzel bleibt
            if keep and not j["cancel"]:
                j["current"] = "Leere Ordner entfernen"
            roots = {it["cleanup"] for it in todo if it.get("cleanup")} | (keep if not j["cancel"] else set())
            for rel in sorted(roots, key=len, reverse=True):
                top = os.path.join(root, rel)
                for dp, _dirs, _files in sorted(os.walk(top, topdown=False), key=lambda x: -len(x[0])) if os.path.isdir(top) else []:
                    if (rel in keep and dp == top) or "/.nas-" in dp.replace(os.sep, "/"):
                        continue
                    try:
                        names = os.listdir(dp)
                        if names and junk and all(os.path.isfile(os.path.join(dp, n)) and
                                                  any(fnmatch.fnmatch(n.casefold(), pat.casefold()) for pat in junk)
                                                  for n in names):
                            bin_dir = os.path.join(root, RECYCLE, "Sortieren", rid, os.path.relpath(dp, root))
                            self._mkdirs(root, os.path.relpath(bin_dir, root).replace(os.sep, "/"), journal)
                            for n in names:
                                self._move(os.path.join(dp, n), self._unique(os.path.join(bin_dir, n)), journal)
                            names = []
                        if not names:
                            os.rmdir(dp)
                            journal.append(["rmdir", dp])
                            j["removed_dirs"] = j.get("removed_dirs", 0) + 1
                    except OSError:
                        pass
            j["state"] = "abgebrochen" if j["cancel"] else ("fertig mit Fehlern" if j["errors"] else "fertig")
        except Exception as err:  # noqa: BLE001
            log.exception("Sortieren")
            j["errors"].append(str(err))
            j["state"] = "fehler"
        meta.update(finished=time.time(), state=j["state"], errors=j["errors"][:200], files=j["files"],
                    removed_dirs=j.get("removed_dirs", 0))
        try:
            self._save_journal(rid, meta, journal)
        except OSError as e:
            log.warning("Sortier-Protokoll nicht gespeichert: %s", e)
        j.update(running=False, finished=time.time(), current=None)
        log.info("Sortieren %s: %s – %d Einträge, %d Fehler", rid, j["state"], j["done"], len(j["errors"]))

    # ---------------------------------------------------------- Läufe / Rückgängig
    def runs(self):
        out = []
        try:
            names = sorted((n for n in os.listdir(RUN_DIR) if n.endswith(".json")), reverse=True)[:15]
        except OSError:
            names = []
        for n in names:
            try:
                with open(os.path.join(RUN_DIR, n), encoding="utf-8") as fh:
                    d = json.load(fh)
            except (OSError, ValueError):
                continue
            out.append({k: d.get(k) for k in ("id", "profile", "started", "finished", "units", "files", "state",
                                               "undone", "undo_state")} |
                       {"moves": sum(1 for o in d.get("ops", []) if o[0] == "move"),
                        "errors": len(d.get("errors") or [])})
        return out

    def undo(self, rid):
        if not re.fullmatch(r"[0-9A-Za-z\-]+", rid or ""):
            raise ValueError("Ungültiger Lauf")
        if self.job and self.job.get("running"):
            raise ValueError("Es läuft gerade ein Sortier-Auftrag")
        if self.app.options.get("read_only"):
            raise ValueError("Schreibschutz aktiv")
        path = os.path.join(RUN_DIR, rid + ".json")
        try:
            with open(path, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError) as e:
            raise ValueError("Protokoll nicht gefunden") from e
        if d.get("undone"):
            raise ValueError("Wurde schon rückgängig gemacht")
        self.job = {"id": rid, "running": True, "cancel": False, "profile": d.get("profile"), "pool": d.get("pool"),
                    "total": sum(1 for o in d["ops"] if o[0] == "move"), "done": 0, "files": 0, "errors": [],
                    "started": time.time(), "finished": None, "current": None, "state": "wird rückgängig gemacht",
                    "undo": True}
        threading.Thread(target=self._undo_run, args=(path, d), daemon=True, name="sorter-undo").start()
        return {"ok": True}

    def _undo_run(self, path, d):
        j = self.job
        root = d.get("root") or ""
        try:
            for op in reversed(d["ops"]):
                if j["cancel"]:
                    break
                try:
                    if op[0] == "move":
                        src, dst = op[1], op[2]
                        if not (src.startswith(root + os.sep) and dst.startswith(root + os.sep)):
                            raise OSError("Pfad außerhalb des Pools")
                        j["current"] = os.path.relpath(src, root)
                        if not os.path.lexists(dst):
                            raise OSError("nicht mehr am neuen Ort")
                        if os.path.lexists(src):
                            raise OSError("am alten Ort liegt schon etwas")
                        os.makedirs(os.path.dirname(src), exist_ok=True)
                        try:
                            os.rename(dst, src)
                        except OSError:
                            shutil.move(dst, src)
                        try:
                            self.app.fm._notify("rename", dst, src)
                        except Exception:  # noqa: BLE001
                            pass
                        j["done"] += 1
                    elif op[0] == "mkdir":
                        try:
                            os.rmdir(op[1])      # nur wenn leer
                        except OSError:
                            pass
                    elif op[0] == "rmdir":
                        os.makedirs(op[1], exist_ok=True)
                except OSError as e:
                    j["errors"].append(f"{os.path.basename(op[1])}: {e.strerror or e}")
            j["state"] = "abgebrochen" if j["cancel"] else ("rückgängig mit Fehlern" if j["errors"] else "rückgängig gemacht")
        except Exception as err:  # noqa: BLE001
            log.exception("Sortieren rückgängig")
            j["errors"].append(str(err))
            j["state"] = "fehler"
        d["undone"] = not j["cancel"]
        d["undo_state"] = j["state"]
        try:
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(d, fh, ensure_ascii=False)
            os.replace(tmp, path)
        except OSError:
            pass
        j.update(running=False, finished=time.time(), current=None)

    # ---------------------------------------------------------- Status
    def status(self):
        j = self.job
        job = {k: v for k, v in j.items() if k != "errors"} | {"errors": j["errors"][-30:], "error_count": len(j["errors"])} if j else None
        return {"profiles": self.profiles(), "plan": self.plan_meta(), "job": job, "runs": self.runs(),
                "preview_job": dict(self.pjob) if self.pjob else None,
                "defaults": {"types": DEFAULT_TYPES, "ignore": DEFAULT_IGNORE, "fallback": UNDECIDED + "/Unklar",
                             "skip_folders": [UNDECIDED]},
                "read_only": bool(self.app.options.get("read_only"))}
