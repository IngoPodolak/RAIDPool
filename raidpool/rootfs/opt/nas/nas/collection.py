"""Sammlung sortieren – Darsteller, Serien, Filme, Zu entscheiden.

Statt einer Kette fester Regeln (erste passende gewinnt) wird jede Einheit erst verstanden und dann eingeordnet:

1. Einheiten bilden: eine Datei, ein Ordner, ein Release mit CD1/CD2 … ist jeweils eine Einheit.
2. Merkmale sammeln: bekannte Namen, Seiten/Studios, Datum, Release-Kennzeichen, Teile, Folgennummern, Länge.
3. Den ganzen Bestand betrachten: wiederkehrende Namen, Titel mit wechselnden Folgennummern.
4. Entscheiden: Serie, Film, Darsteller – oder „Zu entscheiden/<Grund>“, wenn nichts sicher ist.

Die vorhandenen Ordner sind das Gedächtnis: was in Darsteller, Serien und Filme liegt, gilt beim nächsten Lauf als
bekannt. Ergebnis ist eine normale Vorschau (Liste von Einträgen), die der Sortierer wie gewohnt ausführt.
"""
import json
import os
import re
import shutil
import subprocess
import threading
import time

from . import config
from . import sorter as S

KIND = "collection"
REASON_NONE = "Unklar"
REASON_MULTI = "Mehrere Darsteller"
REASON_NEW = "Neue Darsteller"
REASON_SERIES_FILM = "Serie oder Film"
REASON_LONG = "Langes Video ohne Titel"
JUNK = ["*.nfo", "*.sfv", "*.url", "*.md5", "*sample*", "*Sample*"]
DUR_FILE = os.path.join(config.DATA_DIR, "sorter-durations.json")

EPISODE_RE = re.compile(r"^(.*?\S)[\s._-]*(?:\b(?:e|ep|episode|folge)[\s._-]?(\d{1,3})|#\s?(\d{1,3})|"
                        r"\b(?:vol|volume)[\s._-]?(\d{1,3}))\b", re.I)
FILMPART_RE = re.compile(r"^(.*?\S)[\s._-]*\b(?:cd|disc|disk|dvd|part|pt|teil|scene|szene)[\s._-]?(\d{1,2})\b", re.I)
TRAIL_RE = re.compile(r"^(.*?[A-Za-zÀ-ÿ].*?)[\s_-]+(\d{1,2})$")
DATE_DIR_RE = re.compile(r"^\d{4}-\d\d-\d\d\b")
FOLGE_DIR_RE = re.compile(r"^(?:folge|teil|episode)\s*\d+$", re.I)
VIDEO_EXT = (".mp4", ".m4v", ".mov")


def defaults(p):
    """Grundeinstellungen einer Sammlung."""
    p["kind"] = KIND
    for k, v in (("performers", "Darsteller"), ("series", "Serien"), ("films", "Filme"), ("undecided", S.UNDECIDED)):
        p[k] = (p.get(k) or v).strip("/")
    try:
        p["film_minutes"] = max(1, min(int(p.get("film_minutes", 40)), 600))
    except (TypeError, ValueError):
        p["film_minutes"] = 40
    try:
        p["new_min"] = max(1, min(int(p.get("new_min", 2)), 50))
    except (TypeError, ValueError):
        p["new_min"] = 2
    p["rename_series"] = p.get("rename_series", True) is not False
    p["legacy"] = [x.strip("/") for x in (p.get("legacy") or []) if (x or "").strip("/")]
    learned, seen = [], set()
    for e in p.get("learned") or []:
        cls, key, name = (e.get("cls") or ""), (e.get("key") or "").strip(), (e.get("name") or "").strip()
        if cls in ("series", "film") and key and name and S.compact(key, False) not in seen:
            seen.add(S.compact(key, False))
            learned.append({"cls": cls, "key": key, "name": name})
    p["learned"] = learned
    p["rules"] = []
    p["tidy"] = []
    return p


TECH = {"mp4", "avi", "wmv", "mkv", "mov", "flv", "mpg", "mpeg", "source", "video", "videos", "clip", "clips",
        "movie", "sample", "part", "scene", "full", "high", "low", "web", "img", "dsc", "dscn", "image", "images",
        "pic", "pics", "bild", "bilder", "foto", "fotos", "photo", "photos", "file", "datei", "new", "neu", "copy",
        "kopie", "download", "temp", "test", "unbenannt", "untitled"}


def _word_ok(w):
    lw = w.casefold()
    letters = len(re.findall(r"[^\W\d_]", w))
    if letters < 4 or letters * 2 < len(w) or lw in TECH:
        return False
    if len(re.findall(r"(?<=\d)(?=\D)|(?<=\D)(?=\d)", w)) >= 3:
        return False
    return bool(re.search(r"[aeiouyäöü]", lw))


def title_ok(s):
    """Taugt der Name als Titel? Nein bei Nummern, Auflösungs-/Bitraten-Kennungen und Zufallszeichen.
    Allerweltswörter aus den Wortlisten zählen hier mit – ein Filmtitel darf aus ihnen bestehen."""
    if S.meaningful(s):
        return True
    if any(_word_ok(w) for w in re.split(r"[^\w]+", s) if w):
        return True
    other = sum(1 for ch in s if ch.isalpha() and not ("a" <= ch.lower() <= "z" or ch in "äöüßéèáàíóúñç"))
    return other >= 6                                         # andere Schrift (z. B. kyrillisch)


def new_name_ok(name):
    """Taugt ein Ordner unter „Neue Darsteller“ als Name? Nicht bei Allerweltswörtern, Nummern am Ende
    („bild0029“) oder Kennungen ohne Vokale."""
    words = [w for w in re.split(r"[^\w]+", name) if w]
    if not words or re.search(r"\d{2,}$", name.strip()):
        return False
    real = []
    for w in words:
        lw = w.casefold()
        if lw in S.STOP or lw in S.GENERIC or lw in S.COMMON or lw in TECH:
            continue
        if not re.search(r"[aeiouyäöü]", lw) or len(re.findall(r"[^\W\d_]", w)) < 3:
            return False
        real.append(w)
    return bool(real)


def clean_title(s):
    s = re.sub(r"[._]+", " ", s)
    s = re.sub(r"^\s*(?:com|net|org|tv|xxx)\b[\s\-–]*", "", s, flags=re.I)   # Rest der Domain nach dem Seitennamen
    s = re.sub(r"\s*-\s*$", "", s)
    s = re.sub(r"\s{2,}", " ", s).strip(" -–_")
    return s


# --------------------------------------------------------------------------------------------- Videolänge
_dlock = threading.Lock()


def _load_dur():
    try:
        with open(DUR_FILE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def video_minutes(full, cache):
    """Länge in Minuten (zwischengespeichert nach Pfad, Größe, Zeit) – liest nur den Dateikopf."""
    try:
        st = os.stat(full)
    except OSError:
        return None
    key = f"{full}|{st.st_size}|{int(st.st_mtime)}"
    if key in cache:
        return cache[key]
    dur = None
    try:
        if full.lower().endswith(VIDEO_EXT):
            from .fileman import mp4_duration  # noqa: PLC0415
            dur = mp4_duration(full)
        if not dur and shutil.which("ffprobe"):
            r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", full],
                               capture_output=True, text=True, timeout=20)
            dur = float((r.stdout or "0").strip() or 0) or None
    except (OSError, subprocess.SubprocessError, ValueError, ImportError):
        dur = None
    cache[key] = round(dur / 60, 1) if dur else None
    return cache[key]


# --------------------------------------------------------------------------------------------- Aufbau
def build(sz, db, prof):
    pool, target = prof["pool"], prof["target"]
    T = lambda *a: S.join(target, *a)  # noqa: E731
    PERF, SER, FILM, UND = T(prof["performers"]), T(prof["series"]), T(prof["films"]), T(prof["undecided"])
    mode = prof.get("_mode", "all")
    drop = prof["drop_digits"]
    types = prof["types"]
    ignore = list(dict.fromkeys(prof["ignore"] + JUNK))
    items, planned = [], set()
    typ = lambda k: types.get(k) or ""  # noqa: E731

    def phase(*a):
        sz._phase(*a)

    # ---- Quellen: Hauptquelle, Gründe-Ordner unter „Zu entscheiden“, frühere Strukturen
    sources = []
    if mode != "recheck" and prof["source"]:
        sources.append(prof["source"])
    if prof.get("recheck", True) or mode == "recheck":
        for name, path in sorted(sz._children(db, pool, UND).items()):
            sources.append(path)
        for x in prof["legacy"]:
            sources.append(T(x))
    sources = [x for i, x in enumerate(sources) if x and x not in sources[:i]]

    def in_source(path):
        return any(S.is_under(path, x) and path != x for x in sources)

    ucache = {}

    def units_of(path):
        if path not in ucache:
            ucache[path] = sz._units(db, pool, path, ignore)
        return ucache[path]

    def add(src_dir, u, dst_dir, rule, note="", rename=None, cleanup=None):
        src = S.join(src_dir, u["name"])
        name = rename or u["name"]
        if dst_dir == src_dir and name == u["name"]:
            return
        if u["dir"] and S.is_under(dst_dir, src):
            return
        key = S.join(dst_dir, name).casefold()
        if key in planned:
            note = (note + " · " if note else "") + "Name doppelt – wird umbenannt"
        planned.add(key)
        items.append({"i": len(items), "src": src, "dst_dir": dst_dir, "name": u["name"], "rename": rename if rename != u["name"] else None,
                      "dir": u["dir"], "kind": u["kind"], "files": u["files"], "bytes": u["bytes"], "rule": rule,
                      "note": note, "skip": False, "cleanup": cleanup})

    def files_in(path):
        """Alle Dateien eines Ordners (rekursiv) als (Ordner, Einheit)."""
        out = []
        for v in units_of(path):
            if v["dir"]:
                out += files_in(S.join(path, v["name"]))
            else:
                out.append((path, v))
        return out

    def image_set(path):
        fs = files_in(path)
        return bool(fs) and all(v["kind"] == "image" for _, v in fs)

    # ---- Gedächtnis: vorhandene Ordner
    phase("Vorhandene Ordner einlesen")
    alias_main = {S.compact(a["alias"], drop): a["main"] for a in prof["aliases"]}
    perf = S.Matcher(drop)                         # Name → Ordner (bekannt)
    perf_dirs = {}
    for name, path in sorted(sz._children(db, pool, PERF).items()):
        if name.casefold() in (prof["undecided"].casefold(), "bilder", "videos") or in_source(path):
            continue
        perf.add(name, path)
        perf_dirs[S.compact(name, drop)] = path
    for a in prof["aliases"]:
        p = perf_dirs.get(S.compact(a["main"], drop)) or S.join(PERF, S.safe_name(a["main"]))
        perf.add(a["alias"], p, override=True)
    new_dir = S.join(UND, REASON_NEW)
    newp = S.Matcher(drop)                         # neue Namen (noch nicht bestätigt)
    for name, path in sorted(sz._children(db, pool, new_dir).items()):
        if new_name_ok(name):                      # früher aus Allerweltswörtern/Dateinamen angelegte Ordner nicht weitertragen
            newp.add(name, path)

    sites = S.Matcher(False)
    site_alias = {}
    for entry in S.DEFAULT_SITES:
        parts = [x.strip() for x in entry.split("|") if x.strip()]
        for x in parts:
            sites.add(x, parts[0])
            site_alias.setdefault(S.compact(x, False), parts[0])
    series_dirs = {}
    for name, path in sorted(sz._children(db, pool, SER).items()):
        if name.casefold() == prof["undecided"].casefold() or in_source(path):
            continue
        main = site_alias.get(S.compact(name, False))
        if main and S.compact(main, False) != S.compact(name, False):
            continue                                # Kürzel-Ordner – wird beim Aufräumen zusammengeführt
        series_dirs[S.compact(name, False)] = path
        sites.add(name, name)
    film_dirs, bad_films, pic_films = {}, [], []
    for fu in units_of(FILM):
        if not fu["dir"]:
            continue
        n, p = fu["name"], S.join(FILM, fu["name"])
        if in_source(p):
            continue
        fk = [v["kind"] for _, v in files_in(p)]
        if fk.count("image") > max(fk.count("video"), 0) * 3 or (fk and "video" not in fk):
            pic_films.append(fu)                    # überwiegend Bilder – war nie ein Film
        elif title_ok(n) and len(S.compact(n, False)) >= 5:
            film_dirs[S.compact(n, False)] = p
        else:
            bad_films.append(p)                     # früher aus einem nichtssagenden Namen angelegt
    learned = S.Matcher(False)                      # von Hand gemerkt: Kennwort → Serie/Film (geht allem vor)
    for e in prof.get("learned") or []:
        learned.add(e["key"], (e["cls"], e["name"]), override=True)

    def series_dir(name):
        main = site_alias.get(S.compact(name, False), name)
        return series_dirs.get(S.compact(main, False)) or S.join(SER, S.safe_name(main))

    def film_dir(name):
        return film_dirs.get(S.compact(name, False)) or S.join(FILM, S.safe_name(clean_title(name)))

    # ---- Bestand betrachten: alle Namen der Einheiten
    phase("Bestand betrachten")
    all_units = []                                  # (Ordner, Einheit, Tiefe)

    def walk(path, depth):
        for u in units_of(path):
            all_units.append((path, u, depth))
            if u["dir"] and depth < prof["descend"]:
                walk(S.join(path, u["name"]), depth + 1)
    for x in sources:
        walk(x, 0)
    names = [S.stem(u["name"], u["dir"]) for _, u, _ in all_units]

    # Titel mit wechselnden Folgennummern = Serie; „Titel (1)/(2)“, CD1/CD2 … = Teile eines Films
    ep_bases, paren = {}, {}
    for nm in names:
        m = EPISODE_RE.match(S._clean(nm))
        if m:
            n = m.group(2) or m.group(3) or m.group(4)
            ep_bases.setdefault(S.compact(m.group(1), drop), set()).add(n)
        m = S.PAREN_RE.match(S._clean(nm)) or TRAIL_RE.match(S._clean(nm))
        if m:
            paren.setdefault(S.compact(m.group(1), drop), set()).add(m.group(2))
    series_like = {k for k, v in ep_bases.items() if len(v) >= 2 and len(k) >= 3}

    # neue Namen: wiederkehrend, Benutzername vorne, Ordner wie ein Name – nur wenn weder Serie noch Film
    counts, shown = {}, {}
    for (path, u, depth), nm in zip(all_units, names):
        if S.find_release(nm):
            continue                                 # Release-Gruppe am Ende ist kein Darsteller
        c = S.name_candidate(nm)
        if c:
            key = S.compact(c[0], drop)
            counts[key] = counts.get(key, 0) + (99 if c[1] else 1)
            shown.setdefault(key, {}).setdefault(c[0], 0)
            shown[key][c[0]] += 1
    for key, disp in S.frequent_names([n for n in names if not S.find_release(n)], max(2, prof["new_min"])).items():
        k2 = S.compact(disp, drop)
        counts[k2] = max(counts.get(k2, 0), 99)
        shown.setdefault(k2, {}).setdefault(disp, 0)
        shown[k2][disp] += 50
    for key, n in counts.items():
        if n < prof["new_min"] or not key:
            continue
        disp = max(shown[key].items(), key=lambda kv: kv[1])[0]
        if perf.find(disp) or newp.find(disp) or film_dirs.get(key) or key in series_like:
            continue
        if any(h[0] == 0 for h in sites.find(disp)) or S.find_release(disp):
            continue
        newp.add(disp, S.join(new_dir, S.safe_name(disp)))

    # ---- Videolängen nur dort, wo sonst nichts hilft
    root = sz._root(pool)
    dcache = _load_dur()
    dur_dirty = [False]

    def minutes(src):
        before = len(dcache)
        v = video_minutes(os.path.join(root, src), dcache)
        if len(dcache) != before:
            dur_dirty[0] = True
        return v

    # ---- Einheit einordnen
    def performer_dest(base, u, src_dir, note, rule="darsteller", whole_ok=False):
        """Einheit zu einem Namen: Dateien in den Typ-Ordner, Bildordner als Bilderserie, sonst Ordner auflösen."""
        src = S.join(src_dir, u["name"])
        if not u["dir"]:
            add(src_dir, u, S.join(base, typ(u["kind"])) if typ(u["kind"]) else base, rule, note)
            return
        if whole_ok and S.compact(u["name"], drop) == S.compact(base.rsplit("/", 1)[-1], drop):
            add(src_dir, u, base.rsplit("/", 1)[0], rule, note)     # ganzer Ordner (z. B. „Neue Darsteller/Name“)
            return
        if image_set(src) and typ("image"):
            add(src_dir, u, S.join(base, typ("image")), rule, note)
            return
        for d, v in files_in(src):
            add(d, v, S.join(base, typ(v["kind"])) if typ(v["kind"]) else base, rule, note, cleanup=src)

    def spill(src, dst, rule, note, rename_fn=None):
        for d, v in files_in(src):
            if v["kind"] in ("video", "image") or rename_fn is None:
                add(d, v, dst, rule, note, rename=rename_fn(d, v) if rename_fn else None, cleanup=src)

    def ser_name(title, ext):
        t = S.safe_name(clean_title(title)) if title else ""
        return (t + ext) if (t and prof["rename_series"]) else None

    def place_series(src_dir, u, sname, title, note):
        dst = series_dir(sname)
        if not u["dir"]:
            ext = os.path.splitext(u["name"])[1]
            add(src_dir, u, dst, "serie", note, rename=ser_name(title, ext) if title else None)
            return
        src = S.join(src_dir, u["name"])
        vids = [v for _, v in files_in(src) if v["kind"] == "video"]
        multi = len(vids) > 1

        def rn(d, v):
            if not prof["rename_series"]:
                return None
            stem, ext = os.path.splitext(v["name"])
            if v["kind"] == "video":
                rel = S.find_release(stem)
                if rel and rel[2]:                       # Datei trägt selbst Datum und Titel – das ist der bessere Name
                    return ser_name(rel[2], ext)
            if not title:
                return None
            if v["kind"] != "video" or multi:
                return S.safe_name(clean_title(title) + " - " + os.path.splitext(v["name"])[0]) + ext
            return S.safe_name(clean_title(title)) + ext
        spill(src, dst, "serie", note, rn)

    def place_film(src_dir, u, fname, note):
        dst = film_dir(fname)
        if u["dir"]:
            fk = [v["kind"] for _, v in files_in(S.join(src_dir, u["name"]))]
            if fk.count("image") > fk.count("video") * 3:      # überwiegend Bilder – kein Film
                undecided(src_dir, u, REASON_NONE, "Bilder – kein Film")
                return
            spill(S.join(src_dir, u["name"]), dst, "film", note)
        else:
            add(src_dir, u, dst, "film", note)

    def undecided(src_dir, u, reason, note=""):
        add(src_dir, u, S.join(UND, reason), "zu_entscheiden", note or reason)

    def decide(src_dir, u, ctx):
        """True = eingeordnet (oder bewusst liegen gelassen)."""
        own = S.stem(u["name"], u["dir"])
        nm = own if (u["dir"] or S.meaningful(own) or not ctx) else ctx[0]
        via = "" if nm == own else f" · über Ordnername „{nm}“"
        clean = S._clean(nm)

        # 0) von Hand gemerkt
        lh = learned.find(nm)
        if lh:
            cls, lname = lh[0][2]
            rel = S.find_release(nm)
            if cls == "series":
                title = rel[2] if rel and rel[2] else (S.site_rest(nm, S.words_of_prefix(nm, lh[0][1])) if lh[0][0] == 0 else None)
                place_series(src_dir, u, lname, title or None, "gemerkt" + via)
            else:
                place_film(src_dir, u, lname, "gemerkt" + via)
            return True
        # 1) Releases: mit Datum = Folge einer Seite, sonst Film
        rel = S.find_release(nm)
        if rel:
            base, n, ftitle = rel
            if ftitle:
                place_series(src_dir, u, base, ftitle, "Seite mit Datum" + via)
            else:
                place_film(src_dir, u, base, "Release" + via)
            return True
        # 2) Seite/Studio oder vorhandene Serie vorne im Titel
        for h in sites.find(nm):
            lead = [t for t in S.tokens(nm, False)[:h[0]] if not t.isdigit()]
            if h[0] < 1000 and not lead:
                rest = S.site_rest(nm, S.words_of_prefix(nm, h[1]))
                place_series(src_dir, u, h[2], rest or None, "Seite/Serie" + via)
                return True
        # 3) vorhandener Film
        videoish = u["kind"] == "video"
        k = S.compact(nm, False)
        fm = FILMPART_RE.match(clean)
        pm = S.PAREN_RE.match(clean) or TRAIL_RE.match(clean)
        fbase = fm.group(1) if fm else (pm.group(1) if pm and len(paren.get(S.compact(pm.group(1), drop), ())) >= 2 else None)
        if fbase and not title_ok(fbase):
            fbase = None
        if videoish:
            for key in (k if title_ok(nm) else None, S.compact(fbase, False) if fbase else None):
                if key and len(key) >= 5 and key in film_dirs:
                    place_film(src_dir, u, film_dirs[key].rsplit("/", 1)[-1], "vorhandener Film" + via)
                    return True
        # 4) Folgen einer Serie (Titel mit wechselnden Nummern)
        em = EPISODE_RE.match(clean)
        if em and S.compact(em.group(1), drop) in series_like:
            place_series(src_dir, u, clean_title(em.group(1)), None, "Folgen" + via)
            return True
        # 5) Teile eines Films (CD1/CD2, Szene, Teil, „(1)/(2)“, „_1/_2“)
        if fbase and videoish:
            place_film(src_dir, u, fbase, "Teile" + via)
            return True
        # 6) Namen
        hits = []
        for h in perf.find(nm):
            if h[2] not in hits:
                hits.append(h[2])
        if len(hits) > 1:
            undecided(src_dir, u, REASON_MULTI, REASON_MULTI + via)
            return True
        if hits:
            performer_dest(hits[0], u, src_dir, "Darsteller" + via)
            return True
        nh = []
        for h in newp.find(nm):
            if h[2] not in nh:
                nh.append(h[2])
        if len(nh) == 1:
            performer_dest(nh[0], u, src_dir, "neuer Name" + via, rule="neu", whole_ok=True)
            return True
        if len(nh) > 1:
            undecided(src_dir, u, REASON_MULTI, REASON_MULTI + via)
            return True
        if em:
            undecided(src_dir, u, REASON_SERIES_FILM, "Folgennummer, aber nur einmal" + via)
            return True
        # 7) einzelnes Video ohne Hinweis: lang = Film
        if not u["dir"] and u["kind"] == "video":
            mins = minutes(S.join(src_dir, u["name"]))
            if mins and mins >= prof["film_minutes"]:
                title = own if title_ok(own) else (nm if title_ok(nm) else None)
                if title:
                    place_film(src_dir, u, clean_title(title), f"{mins:.0f} min" + via)
                else:
                    undecided(src_dir, u, REASON_LONG, f"{mins:.0f} min, Name sagt nichts")
                return True
        return False

    def place(src_dir, u, ctx, depth):
        if decide(src_dir, u, ctx):
            return True
        if u["dir"] and depth < prof["descend"]:
            src = S.join(src_dir, u["name"])
            children = units_of(src)
            if children:
                own = S.stem(u["name"], True)
                n0 = len(items)
                done = [place(src, c, [own] + ctx, depth + 1) for c in children]
                if all(done):
                    for it in items[n0:]:
                        it["cleanup"] = it["cleanup"] or src
                    return True
                if any(done):
                    return False
        # zuletzt: Ordner, der wie ein Name heißt und sonst nichts ergibt → neuer Name (ganzer Ordner)
        own = S.stem(u["name"], u["dir"])
        if u["dir"] and depth == 0 and S.looks_like_name(own) and not perf.find(own):
            performer_dest(S.join(new_dir, S.safe_name(S._clean(own))), u, src_dir, "Ordner wie ein Name", rule="neu",
                           whole_ok=True)
            return True
        return False

    # Frühere Ordnerstrukturen übernehmen: „Serie/Folge 01“, „Serie/2014-01-02 …“ (Folgen ohne Unterordner)
    def legacy_dir(src_dir, u):
        if not u["dir"]:
            return False
        src = S.join(src_dir, u["name"])
        subs = list(sz._children(db, pool, src))
        if not subs:
            return False
        if all(DATE_DIR_RE.match(x) for x in subs):
            dst = series_dir(u["name"])
            for sub in subs:
                sp = S.join(src, sub)
                vids = [v for _, v in files_in(sp) if v["kind"] == "video"]
                for d, v in files_in(sp):
                    e = os.path.splitext(v["name"])[1]
                    rn = (S.safe_name(sub) + e) if (len(vids) == 1 and v["kind"] == "video") else \
                        S.safe_name(sub + " - " + os.path.splitext(v["name"])[0]) + e
                    add(d, v, dst, "serie", "frühere Folgen-Ordner", rename=rn if prof["rename_series"] else None, cleanup=src)
            return True
        if all(FOLGE_DIR_RE.match(x) for x in subs):
            place_film(src_dir, u, u["name"], "frühere Teile-Ordner")
            return True
        return False

    for src_base in sources:
        top = units_of(src_base)
        is_main = src_base == prof["source"] and mode != "recheck"
        label = "Einträge zuordnen" if is_main else f"Nochmal prüfen: „{src_base.rsplit('/', 1)[-1]}“"
        phase(label, 0, len(top))
        reason_here = src_base.rsplit("/", 1)[-1] if S.is_under(src_base, UND) else None
        for k, u in enumerate(top):
            phase(None, k)
            if legacy_dir(src_base, u):
                continue
            if place(src_base, u, [], 0):
                continue
            if reason_here:
                continue                              # bleibt in seinem „Zu entscheiden“-Ordner
            undecided(src_base, u, REASON_NONE, "kein Hinweis")

    # ---- Aufräumen der Zielordner (nicht bei „Nicht Erkannte nochmal prüfen“)
    if mode != "recheck":
        phase("Darsteller aufräumen")
        tnames = {v.casefold(): k for k, v in types.items() if v}
        for name, path in sorted(sz._children(db, pool, PERF).items()):
            if name.casefold() == prof["undecided"].casefold() or in_source(path):
                continue
            main = alias_main.get(S.compact(name, drop))
            into = None
            if main and S.compact(main, drop) != S.compact(name, drop):
                # Zusatzname: in den Ordner des Hauptnamens – gibt es ihn noch nicht, wird er angelegt
                into = perf_dirs.get(S.compact(main, drop)) or S.join(PERF, S.safe_name(main))
            into = into if into and into != path else path
            note = f"zusammengeführt mit „{into.rsplit('/', 1)[-1]}“" if into != path else "aufgeräumt"
            cl = path if into != path else None
            for u in units_of(path):
                sub = S.join(path, u["name"])
                if u["dir"] and u["name"].casefold() in tnames:
                    tkind = tnames[u["name"].casefold()]
                    for v in units_of(sub):
                        vs = S.join(sub, v["name"])
                        if v["dir"]:
                            if tkind == "image" and image_set(vs):
                                if cl:
                                    add(sub, v, S.join(into, u["name"]), "aufraeumen", note, cleanup=cl)
                            else:
                                for d, w in files_in(vs):
                                    add(d, w, S.join(into, typ(w["kind"])) if typ(w["kind"]) else into, "aufraeumen",
                                        note, cleanup=cl or vs)
                        else:
                            d = S.join(into, typ(v["kind"])) if typ(v["kind"]) else S.join(into, u["name"])
                            if d != sub:
                                add(sub, v, d, "aufraeumen", note, cleanup=cl)
                elif u["dir"]:
                    if image_set(sub) and typ("image"):
                        add(path, u, S.join(into, typ("image")), "aufraeumen", note, cleanup=cl)
                    else:
                        for d, w in files_in(sub):
                            add(d, w, S.join(into, typ(w["kind"])) if typ(w["kind"]) else into, "aufraeumen",
                                note, cleanup=cl or sub)
                else:
                    add(path, u, S.join(into, typ(u["kind"])) if typ(u["kind"]) else into, "aufraeumen", note, cleanup=cl)

        phase("Serien und Filme aufräumen")
        for name, path in sorted(sz._children(db, pool, SER).items()):
            if name.casefold() == prof["undecided"].casefold() or in_source(path):
                continue
            dst = series_dir(name)
            for u in units_of(path):
                if not u["dir"]:
                    if dst != path:
                        add(path, u, dst, "aufraeumen", f"zusammengeführt mit „{dst.rsplit('/', 1)[-1]}“", cleanup=path)
                    continue
                sp = S.join(path, u["name"])          # Unterordner einer Serie auflösen
                vids = [v for _, v in files_in(sp) if v["kind"] == "video"]
                for d, v in files_in(sp):
                    e = os.path.splitext(v["name"])[1]
                    if prof["rename_series"] and len(vids) == 1 and v["kind"] == "video":
                        rn = S.safe_name(u["name"]) + e
                    elif prof["rename_series"]:
                        rn = S.safe_name(u["name"] + " - " + os.path.splitext(v["name"])[0]) + e
                    else:
                        rn = None
                    add(d, v, dst, "aufraeumen", "Folge ohne Unterordner", rename=rn, cleanup=sp)
        for fu in pic_films:
            add(FILM, fu, S.join(UND, REASON_NONE), "zu_entscheiden", "Bilder – kein Film")
        for path in bad_films:
            for d, v in files_in(path):
                add(d, v, S.join(UND, REASON_LONG), "zu_entscheiden", "Filmordner ohne Titel aufgelöst", cleanup=path)
        for name, path in sorted(sz._children(db, pool, FILM).items()):
            if in_source(path) or path in bad_films or any(path == S.join(FILM, f["name"]) for f in pic_films):
                continue
            for u in units_of(path):
                if u["dir"]:
                    for d, v in files_in(S.join(path, u["name"])):
                        add(d, v, path, "aufraeumen", "Film ohne Unterordner", cleanup=S.join(path, u["name"]))

    if dur_dirty[0]:
        with _dlock:
            try:
                tmp = DUR_FILE + ".tmp"
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(dcache, fh)
                os.replace(tmp, DUR_FILE)
            except OSError:
                pass

    empty_roots = []
    if prof.get("remove_empty"):
        for x in sources + [PERF, SER, FILM, UND]:
            if x and x != target and x not in empty_roots:
                empty_roots.append(x)
    return {"items": items, "sources": sources, "empty_roots": empty_roots, "suggest": {"aliases": [], "tokens": []},
            "ignore": ignore, "built": time.time()}
