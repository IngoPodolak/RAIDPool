"""Download-Eingang: neue Dateien im Download-Ordner erkennen, umbenennen und einsortieren.

Erkannt wird an Datei- und Ordnername (Release-Namen), Dateityp, Größe, Laufzeit und Musik-Tags:
- Filme   → <Filme>/<Titel> (<Jahr>)/<Titel> (<Jahr>) {edition-…}.mkv   (Edition/Schnittfassung im Namen, wie Plex)
- Serien  → <Serien>/<Serie>/<Serie> S01E02 - <Folgentitel>.mkv           (ohne Staffelordner)
- Musik   → <Musik>/<Interpret>/<Album>/…
- XXX     → <XXX-Eingang>/…   (unverändert)
- Dokumente → <Dokumente-Eingang>/…
- alles andere → <Downloads>/Noch sortieren/…
Reste (NFO, Beispielvideos, Links …) kommen in den Papierkorb. In jedem Film- und Serienordner steht in
„Herkunft.txt“, welcher Original-Dateiname (Release, Gruppe, Quelle) zu welcher Datei gehört. Jede Aktion steht im
Protokoll und lässt sich rückgängig machen. Zuerst als Vorschläge zum Freigeben, später auf Wunsch automatisch.
"""
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import uuid

from . import config
from .fileman import kind_of

log = logging.getLogger("nas")

DIR = os.path.join(config.DATA_DIR, "inbox")
STATE = os.path.join(DIR, "state.json")
LOG = os.path.join(DIR, "log.jsonl")
PARTIAL = (".part", ".crdownload", ".!qb", ".tmp", ".aria2", ".download", ".partial", ".opdownload", ".!ut", ".bc!")
MODEL_EXT = {".stl", ".3mf", ".step", ".stp", ".obj", ".f3d", ".f3z", ".scad", ".gcode", ".bgcode", ".iges", ".igs",
             ".blend", ".fcstd", ".skp", ".sldprt", ".sldasm", ".ply", ".amf", ".3ds", ".fbx", ".dwg", ".dxf", ".sh3d", ".lys",
             ".chitubox", ".ctb"}
SOFT_EXT = {".exe", ".msi", ".bat", ".cmd", ".ps1", ".sh", ".dll", ".winmd", ".apk", ".xapk", ".apks", ".appinstaller",
            ".appx", ".msix", ".msixbundle", ".deb", ".rpm", ".appimage", ".iso", ".img", ".bin", ".hex", ".uf2", ".fw",
            ".knxprod", ".knxproj", ".xknx", ".etsapp", ".nhc2", ".esphome", ".yaml", ".yml", ".json", ".xml", ".ini",
            ".cfg", ".conf", ".reg", ".pfx", ".cer", ".crt", ".ics", ".eml", ".msg", ".vcf", ".xpi", ".crx", ".jar",
            ".py", ".js", ".ps", ".log", ".pak", ".node", ".asar", ".dat", ".so", ".dylib", ".lib", ".sys", ".cab", ".ocx",
            ".kicad_pcb", ".kicad_sch", ".kicad_pro", ".kicad_prl", ".kicad_mod", ".brd", ".sch", ".gbr", ".drl", ".fzz",
            ".ino", ".c", ".h", ".cpp", ".pdb", ".manifest", ".vsix", ".plist", ".dmg", ".pkg"}
WEB_DOC = {".txt", ".md", ".html", ".htm", ".mht", ".dlc", ".ccf", ".rsdf", ".container"}
IMG_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif", ".avif", ".svg", ".cr2", ".nef",
           ".arw", ".dng", ".raf", ".orf", ".rw2"}
PERSONAL_RE = (r"(\b(dcim|camera|kamera|whatsapp|100media|100andro|100canon|100nikon|100msdcf|sd[ -]?karten?|sdcard)\b|^(img|vid|pxl|dji|dsc|dscn|dscf|mvi|gopr|gx\d\d|"
               r"pano|mvimg)[_-]?\d|^p\d{7}\b|^\d{8}_\d{6})")
TRUE_JUNK = {".nfo", ".sfv", ".url", ".md5", ".sha1", ".srr", ".db", ".ini", ".website", ".par2", ".diz", ".lnk"}
JUNK_EXT = {".nfo", ".sfv", ".url", ".txt", ".md5", ".sha1", ".srr", ".jpg", ".jpeg", ".png", ".gif", ".exe", ".lnk",
            ".htm", ".html", ".db", ".ini", ".website", ".par2", ".diz"}
SUB_EXT = {".srt", ".sub", ".idx", ".ass", ".ssa", ".sup", ".vtt"}
DOC_EXT = {".pdf", ".doc", ".docx", ".odt", ".rtf", ".xls", ".xlsx", ".ods", ".csv", ".ppt", ".pptx", ".odp", ".epub",
           ".txt", ".md"}
ARCH_RE = re.compile(r"\.(zip|7z|rar|r\d\d|\d{3})$", re.I)
FIRST_ARCH_RE = re.compile(r"(\.part0*1\.rar|(?<!\.part\d)(?<!\.part\d\d)\.rar|\.zip|\.7z|\.7z\.001|\.zip\.001)$", re.I)
YEAR_RE = re.compile(r"^(19[2-9]\d|20[0-4]\d)$")
EP_RE = re.compile(r"\bS(\d{1,2})\s*[._ -]?\s*E(\d{1,3})(?:\s*-?\s*E(\d{1,3}))?\b", re.I)
EP2_RE = re.compile(r"\b(\d{1,2})x(\d{2,3})\b", re.I)
SEASON_RE = re.compile(r"\bS(\d{1,2})\b", re.I)
# Begriffe, mit denen der eigentliche Titel endet (Sprache, Auflösung, Quelle, Codec …)
TAGS = {"german", "deutsch", "ger", "eng", "english", "dl", "ml", "multi", "dubbed", "subbed", "ac3", "ac3d", "dts",
        "dtshd", "dd", "dd5", "ddp", "ddp5", "eac3", "aac", "truehd", "atmos", "flac", "mp3", "480p", "576p", "720p",
        "1080p", "1080i", "2160p", "4k", "uhd", "hd", "sd", "bluray", "blu-ray", "bdrip", "brrip", "bd", "bd25", "bd50",
        "uhdbd", "remux", "web", "webrip", "web-dl", "webdl", "webhd", "hdtv", "hdtvrip", "dvdrip", "dvd", "dvd9", "dvdr",
        "tvrip", "x264", "x265", "h264", "h265", "h.264", "h.265", "hevc", "avc", "xvid", "divx", "av1", "vc1", "10bit",
        "8bit", "hdr", "hdr10", "hdr10plus", "dv", "dovi", "sdr", "ws", "internal", "repack", "proper", "rerip", "complete",
        "nf", "amzn", "atvp", "dsnp", "hmax", "ma", "it", "fs", "readnfo", "dubbed", "ld", "md", "line", "mic", "cam",
        "ts", "tc", "r5", "unrated", "uncut", "extended", "remastered", "imax", "directors", "dc", "theatrical", "kinofassung"}
SOURCES = [("UHDBD", "UHD-Blu-ray"), ("BLURAY", "Blu-ray"), ("BDRIP", "Blu-ray"), ("BRRIP", "Blu-ray"), ("REMUX", "Blu-ray-Remux"),
           ("WEB-DL", "Web"), ("WEBRIP", "Web"), ("WEB", "Web"), ("HDTV", "TV"), ("DVDRIP", "DVD"), ("DVD", "DVD"), ("TVRIP", "TV")]
EDITIONS = [  # (Muster, Anzeige)
    (r"extended[ ._-]*(?:edition|version|cut)?", "Extended"),
    (r"director'?s?[ ._-]*cut|\bdc\b", "Director's Cut"),
    (r"final[ ._-]*cut", "Final Cut"), (r"ultimate[ ._-]*(?:edition|cut)?", "Ultimate Edition"),
    (r"special[ ._-]*edition", "Special Edition"), (r"collector'?s?[ ._-]*edition", "Collector's Edition"),
    (r"anniversary[ ._-]*edition|\d+th[ ._-]*anniversary", "Anniversary Edition"),
    (r"\buncut\b", "Uncut"), (r"\bunrated\b", "Unrated"), (r"\buncensored\b", "Uncensored"),
    (r"\bremastered\b", "Remastered"), (r"\bimax\b", "IMAX"), (r"\bredux\b", "Redux"), (r"\bcriterion\b", "Criterion"),
    (r"theatrical[ ._-]*(?:cut|version)?|kinofassung", "Kinofassung"), (r"open[ ._-]*matte", "Open Matte"),
    (r"black[ ._-]*(?:and|&)[ ._-]*(?:white|chrome)|\bchrome[ ._-]*edition", "Schwarz-Weiß"),
]
XXX_WORDS = {"xxx", "porn", "porno", "sex", "fuck", "fucked", "fucks", "fucking", "fick", "fickt", "ficken", "anal", "milf",
             "stepbro", "stepsis", "stepmom", "stepdad", "stepsister", "stepbrother", "stepson", "onlyfans", "fansly", "nude",
             "naked", "blowjob", "cumshot", "creampie", "hentai", "threesome", "lesbian", "camgirl", "chaturbate",
             "stripchat", "pornhub", "xvideos", "xhamster", "brazzers", "bangbros", "realitykings", "naughtyamerica",
             "titten", "muschi", "spritzen", "squirt", "cock", "pussy", "tits", "boobs", "horny", "deepthroat", "gangbang",
             "bukkake", "orgasm", "masturbat", "dildo", "hardcore", "erotic", "erotik", "bdsm", "fetish", "sexy", "slut",
             "whore", "hure", "nackt", "bumsen", "blasen", "cum", "facial", "pov", "pawg", "teen18", "joi"}
XXX_WEAK = {"sex", "sexy", "pov", "cum", "facial", "naked", "nude", "erotic", "erotik", "hardcore", "fetish", "joi",
            "nackt", "blasen", "tits", "boobs", "horny", "teen18", "hure", "whore", "slut", "squirt", "spritzen"}
PLAN_VER = 7   # erhöhen, wenn sich die Erkennung ändert: offene Vorschläge werden dann neu erkannt
LABEL = {"movie": "Film", "series": "Serie", "music": "Musik", "xxx": "XXX", "doc": "Dokument", "image": "Bilder",
         "model": "3D-Modell", "rest": "Noch sortieren"}
DEFAULTS = {"on": False, "auto": False, "settle": 5, "src": "Downloads", "movies": "Filme", "series": "Serien",
            "music": "Musik", "xxx": "XXX/Noch sortieren", "docs": "Dokumente/Noch sortieren", "rest": "Downloads/Noch sortieren",
            "images": "Bilder/Noch sortieren", "models": "3D-Modelle/Noch sortieren",
            "tmdb": "", "unpack": True, "ai": False, "ai_all": False, "ai_url": "", "ai_model": "qwen2.5:3b"}


def norm(s):
    """Vergleichsform: klein, ohne Satzzeichen/Leerzeichen, & = und."""
    s = (s or "").casefold().replace("&", "and").replace("ß", "ss")
    return re.sub(r"[^0-9a-zäöü]+", "", s)


def safe(s):
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", s or "").strip(" .")
    return re.sub(r"\s{2,}", " ", s)[:180] or "Unbenannt"


def words(name):
    """Release-Name → Wörter (Punkte/Unterstriche sind Leerzeichen; Bindestrich vor der Gruppe bleibt erkennbar)."""
    s = re.sub(r"[._]+", " ", name)
    s = re.sub(r"\[[^\]]*\]|\{[^}]*\}", " ", s)
    return [w for w in re.split(r"\s+", s) if w]


def is_tag(w):
    lw = w.casefold().strip("()[]-")
    return lw in TAGS or bool(re.match(r"^\d{3,4}[pi]$", lw)) or bool(re.match(r"^(dd|ddp|ac3|dts|aac)\d", lw))


def edition_of(name):
    s = re.sub(r"[._]+", " ", name)
    found = []
    for pat, lab in EDITIONS:
        if re.search(pat, s, re.I) and lab not in found:
            found.append(lab)
    if "Extended" in found and "Director's Cut" in found:
        found.remove("Extended")
        found[found.index("Director's Cut")] = "Extended Director's Cut"
    return " ".join(found)


def group_of(name):
    m = re.search(r"-([A-Za-z0-9]{2,20})(?:\.[A-Za-z0-9]{2,4})?$", name.strip())
    return m.group(1) if m else ""


def source_of(name):
    up = re.sub(r"[._ ]+", " ", name.upper())
    for k, lab in SOURCES:
        if re.search(r"\b" + re.escape(k) + r"\b", up):
            res = re.search(r"\b(2160P|1080P|720P|576P|480P)\b", up)
            return lab + (" " + res.group(1).lower() if res else "")
    return ""


def titlecase(ws):
    """Schreibweise des Release übernehmen; nur komplett klein geschriebene Namen bekommen große Anfangsbuchstaben."""
    if not ws:
        return ""
    if any(not w.islower() for w in ws if any(ch.isalpha() for ch in w)):
        return " ".join(ws).strip(" -")
    return " ".join(w[:1].upper() + w[1:] if i == 0 or len(w) > 3 else w for i, w in enumerate(ws)).strip(" -")


def parse_movie(name):
    """Titel, Jahr, Edition, Teil aus einem Release-Namen."""
    stem = re.sub(r"\.[A-Za-z0-9]{2,4}$", "", name)
    ws = words(stem)
    year, yi = None, None
    for i, w in enumerate(ws):
        if i > 0 and YEAR_RE.match(w.strip("()[]")):
            year, yi = int(w.strip("()[]")), i
    end = yi if yi is not None else next((i for i, w in enumerate(ws) if i > 0 and is_tag(w)), len(ws))
    title_ws = [w for w in ws[:end] if not re.match(r"^-\w+$", w)]
    part = None
    m = re.search(r"\b(?:teil|part|pt|cd|disc)[ ._-]*(\d{1,2})\b", stem, re.I)
    if m:
        part = int(m.group(1))
        title_ws = [w for w in title_ws if w.casefold() not in ("teil", "part", "pt", "cd", "disc") and w != m.group(1)]
    title = titlecase(title_ws) or stem
    # Edition steht manchmal vor dem Jahr im Titel – dann aus dem Titel nehmen
    ed = edition_of(stem)
    for pat, _lab in EDITIONS:
        title = re.sub(pat, "", title, flags=re.I).strip(" -")
    return {"title": re.sub(r"\s{2,}", " ", title).strip() or stem, "year": year, "edition": ed, "part": part,
            "group": group_of(stem), "source": source_of(stem)}


def parse_episode(name):
    stem = re.sub(r"\.[A-Za-z0-9]{2,4}$", "", name)
    m = EP_RE.search(re.sub(r"[._]+", " ", stem)) or EP2_RE.search(re.sub(r"[._]+", " ", stem))
    if not m:
        return None
    s, e = int(m.group(1)), int(m.group(2))
    e2 = int(m.group(3)) if m.re is EP_RE and m.group(3) else None
    flat = re.sub(r"[._]+", " ", stem)
    before, after = flat[:m.start()], flat[m.end():]
    show_ws = [w for w in before.split() if w]
    year = None
    if show_ws and YEAR_RE.match(show_ws[-1].strip("()")):
        year = int(show_ws.pop().strip("()"))
    ep_ws = []
    for w in after.split():
        if is_tag(w) or YEAR_RE.match(w) or w.startswith("-"):
            break
        ep_ws.append(w)
    return {"show": titlecase(show_ws).strip(" -"), "year": year, "season": s, "ep": e, "ep2": e2,
            "eptitle": titlecase(ep_ws).strip(" -"), "group": group_of(stem), "source": source_of(stem)}


SEASON_WORD_RE = re.compile(r"(?:\bstaffel|\bseason|\bseries|\bS)[ ._-]*0*(\d{1,2})\b", re.I)
EPNUM_RE = re.compile(r"(?:\b(?:e|ep|episode|folge|teil|part)[ ._-]*)0*(\d{1,3})\b", re.I)


def guess_episode(rel, folder, season_hint=None):
    """Folge erkennen – erst am Dateinamen, dann mit den Ordnernamen (z. B. „Serie S02/05 Titel.mkv“ oder
    „Serie Staffel 2/Folge 5.mkv“). Fehlt die Staffel überall, zählt die Staffel, auf die gezogen wurde."""
    base = os.path.basename(rel)
    pe = parse_episode(base)
    if pe:
        return pe
    dirs = [d for d in [folder] + rel.replace("\\", "/").split("/")[:-1] if d]
    joined = " ".join(dirs[-2:] + [base])
    pe = parse_episode(joined)
    if pe:
        if not pe["show"]:
            pe["show"] = (parse_episode(folder) or {}).get("show") or ""
        return pe
    season = None
    for d in reversed(dirs):
        m = SEASON_WORD_RE.search(re.sub(r"[._]+", " ", d))
        if m:
            season = int(m.group(1))
            break
    if season is None:
        season = season_hint
    stem = re.sub(r"[._]+", " ", os.path.splitext(base)[0])
    m = EPNUM_RE.search(stem)
    if not m:   # nur eine Zahl im Namen (z. B. „05 Der Anfang“), aber keine Jahreszahl oder Auflösung
        nums = [x for x in re.findall(r"(?<![\dx])(\d{1,3})(?![\dp])", stem) if not re.fullmatch(r"26[45]|480|576|720", x)]
        m = re.search(r"(?<![\dx])0*(%s)(?![\dp])" % nums[0], stem) if len(nums) == 1 else None
    if season is None or not m:
        return None
    ep = int(m.group(1))
    if not 0 < ep < 400:
        return None
    rest = stem[m.end():].strip(" -_")
    title_ws = []
    for w in rest.split():
        if is_tag(w) or YEAR_RE.match(w):
            break
        title_ws.append(w)
    show_src = next((d for d in dirs if not re.fullmatch(r"(?i)\s*(staffel|season|s)\s*\d+\s*", d)), "")
    show = re.split(r"(?i)[ ._-]+(?:staffel|season|s)[ ._-]*\d", show_src)[0] if show_src else ""
    show_words = [w for w in re.sub(r"[._]+", " ", show).split() if not is_tag(w)]
    return {"show": titlecase(show_words).strip(" -"), "year": None, "season": season, "ep": ep, "ep2": None,
            "eptitle": titlecase(title_ws).strip(" -"), "group": group_of(base), "source": source_of(base)}


class PasswordNeeded(ValueError):
    """Archiv mit Passwort, keins aus den bekannten Listen passt."""
    def __init__(self, archive):
        super().__init__(f"„{os.path.basename(archive)}“ ist mit einem Passwort geschützt – bitte Passwort eingeben")
        self.archive = archive


def jd_passwords():
    """Passwortliste von JDownloader (Einstellung „Archiv entpacken → Passwörter“), falls dessen App-Ordner lesbar ist."""
    out = []
    try:
        from .fileman import ha_area_path  # noqa: PLC0415
        base = ha_area_path("addon_configs")
        import glob  # noqa: PLC0415
        files = glob.glob(os.path.join(base or "/nonexistent", "*jdownloader*", "cfg",
                                       "org.jdownloader.extensions.extraction.ExtractionExtension.passwordlist.json"))
        files += glob.glob(os.path.join(base or "/nonexistent", "*jdownloader*", "cfg",
                                        "org.jdownloader.extensions.extraction.ExtractionExtension.json"))
        for f in files:
            try:
                with open(f, encoding="utf-8") as fh:
                    data = json.load(fh)
            except (OSError, ValueError):
                continue
            if isinstance(data, dict):
                data = data.get("passwordlist") or []
            out += [str(x) for x in data if isinstance(x, (str, int)) and str(x)]
    except Exception:  # noqa: BLE001
        pass
    return out


def jd_add_password(pw):
    """Passwort in die Passwortliste von JDownloader eintragen. JDownloader liest die Liste beim Start ein."""
    n = 0
    try:
        import glob  # noqa: PLC0415
        from .fileman import ha_area_path  # noqa: PLC0415
        base = ha_area_path("addon_configs")
        for cfg in glob.glob(os.path.join(base or "/nonexistent", "*jdownloader*", "cfg")):
            f = os.path.join(cfg, "org.jdownloader.extensions.extraction.ExtractionExtension.passwordlist.json")
            data = []
            if os.path.exists(f):
                try:
                    with open(f, encoding="utf-8") as fh:
                        data = json.load(fh)
                except (OSError, ValueError):
                    continue   # unbekanntes Format: lieber nicht anfassen
                if not isinstance(data, list):
                    continue
            if pw in data:
                continue
            ref = f if os.path.exists(f) else cfg
            st = os.stat(ref)
            tmp = f + ".raidpool-tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(data + [pw], fh, ensure_ascii=False)
            try:
                os.chown(tmp, st.st_uid, st.st_gid)
                os.chmod(tmp, st.st_mode & 0o666 if os.path.isfile(ref) else 0o644)
            except OSError:
                pass
            os.replace(tmp, f)
            n += 1
    except Exception as err:  # noqa: BLE001
        log.info("JDownloader-Passwortliste: %s", err)
    return n


def ffprobe(path):
    exe = shutil.which("ffprobe")
    if not exe:
        return {}
    try:
        r = subprocess.run([exe, "-v", "quiet", "-print_format", "json", "-show_format", path],
                           capture_output=True, text=True, timeout=30, check=False)
        f = (json.loads(r.stdout or "{}").get("format") or {})
        tags = {k.lower(): v for k, v in (f.get("tags") or {}).items()}
        return {"duration": float(f.get("duration") or 0), "tags": tags}
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {}


class Inbox:
    def __init__(self, app):
        self.app = app
        self.lock = threading.RLock()
        os.makedirs(DIR, exist_ok=True)
        try:
            with open(STATE, encoding="utf-8") as fh:
                self.state = json.load(fh)
        except (OSError, ValueError):
            self.state = {}
        self.state.setdefault("seen", {})       # Name → [Signatur, seit]
        self.state.setdefault("pending", {})    # Vorschläge
        self.state.setdefault("ignored", [])    # übersprungen
        self.busy = False
        self.last_scan = 0
        self.last_error = None
        from .inbox_ai import InboxAI  # noqa: PLC0415
        self.ai = InboxAI(self)
        threading.Thread(target=self._loop, daemon=True, name="inbox").start()

    # ------------------------------------------------------------ Einstellungen
    def cfg(self):
        c = dict(DEFAULTS)
        stored = self.app.settings.data.get("inbox") or {}
        c.update(stored)
        if stored.get("src") and not stored.get("images"):   # Einstellungen von vor den Bilder-/3D-Zielen
            base = stored["src"].rsplit("/", 1)[0] if "/" in stored["src"] else ""
            c["images"] = "/".join(x for x in (base, "Bilder/Noch sortieren") if x)
            c["models"] = "/".join(x for x in (base, "3D-Modelle/Noch sortieren") if x)
        if not c.get("pool"):
            c.update(self._guess())
        return c

    def _guess(self):
        """Pool und Ordner vorschlagen: „Downloads“ direkt im Pool oder eine Ebene tiefer."""
        for p in self.app.settings.data.get("pools") or []:
            try:
                root = self._root(p["id"])
                bases = [""] + sorted(d for d in os.listdir(root) if not d.startswith(".") and os.path.isdir(os.path.join(root, d)))
            except (ValueError, OSError):
                continue
            for base in bases:
                if os.path.isdir(os.path.join(root, base, "Downloads")):
                    j = lambda x: "/".join(y for y in (base, x) if y)  # noqa: E731
                    return {"pool": p["id"], "src": j("Downloads"), "movies": j("Filme"), "series": j("Serien"),
                            "music": j("Musik"), "xxx": j("XXX/Noch sortieren"), "docs": j("Dokumente/Noch sortieren"),
                            "rest": j("Downloads/Noch sortieren"), "images": j("Bilder/Noch sortieren"),
                            "models": j("3D-Modelle/Noch sortieren")}
        return {}

    def set_config(self, body):
        with self.app.settings.lock:
            c = dict(self.app.settings.data.get("inbox") or {})
            was_on = bool(c.get("on"))
            for k in DEFAULTS:
                if k in body:
                    c[k] = body[k]
            if "pool" in body:
                c["pool"] = body["pool"]
            if not c.get("pool"):
                c.update({k: v for k, v in self._guess().items() if not c.get(k)})
            if c.get("src") and not c.get("images"):   # neue Ziele für bestehende Einstellungen ergänzen
                base = c["src"].rsplit("/", 1)[0] if "/" in c["src"] else ""
                c["images"] = "/".join(x for x in (base, "Bilder/Noch sortieren") if x)
                c["models"] = "/".join(x for x in (base, "3D-Modelle/Noch sortieren") if x)
            for k in ("src", "movies", "series", "music", "xxx", "docs", "rest", "images", "models"):
                if k in c and isinstance(c[k], str):
                    c[k] = c[k].strip().strip("/")
            self.app.settings.data["inbox"] = c
            self.app.settings.save()
        if c.get("on") and not was_on and not self.state.get("baseline_set"):
            self._baseline()   # beim ersten Einschalten: was schon da liegt, bleibt unberührt
        if c.get("ai") and c.get("ai_url") and ("ai" in body or "ai_url" in body or "ai_all" in body):
            self.ai_all()   # KI eingeschaltet: offene unklare Vorschläge prüfen lassen
        return self.status()

    def _baseline(self):
        c = self.cfg()
        try:
            src = os.path.join(self._root(c["pool"]), c["src"])
            names = [n for n in os.listdir(src)]
        except (OSError, ValueError, KeyError):
            names = []
        with self.lock:
            self.state["baseline"] = names
            self.state["baseline_set"] = True
            self._save()

    def include_existing(self):
        """Auch das, was beim Einschalten schon da lag, einsortieren (als Vorschläge)."""
        with self.lock:
            self.state["baseline"] = []
            self.state["seen"] = {}
            self._save()
        threading.Thread(target=self.scan, daemon=True).start()
        return {"ok": True}

    def _save(self):
        with self.lock:
            tmp = STATE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self.state, fh, ensure_ascii=False)
            os.replace(tmp, STATE)

    def _root(self, pid):
        pool = self.app.settings.pool(pid)
        if not pool or not self.app.pools.is_mounted(pool):
            raise ValueError("Pool ist nicht eingehängt")
        return os.path.realpath(self.app.pools.mountpoint(pool))

    # ------------------------------------------------------------ Beobachten
    def _wants_ai(self, prop, c):
        """Unklares an die lokale KI: Rest und Musik ohne Interpret – mit „KI sortiert alles“ jeder Vorschlag."""
        if not (c.get("ai") and c.get("ai_url")):
            return False
        if prop.get("forced") or prop.get("title_override"):
            return False   # von Hand entschieden
        if c.get("ai_all"):
            return True
        return (prop["kind"] == "rest" or (
            prop["kind"] == "music" and (prop.get("info") or {}).get("artist") == "Unbekannter Interpret"))

    def ai_all(self, fresh=False):
        """Offene Vorschläge an die KI geben. fresh: bisherige KI-Antworten verwerfen und neu fragen."""
        c = self.cfg()
        if fresh:
            try:
                root = self._root(c["pool"])
            except ValueError:
                root = None
            with self.lock:
                items = list(self.state["pending"].items())
            for pid, p in items:
                if not p.get("ai") or p.get("forced") or p.get("title_override"):
                    continue
                new = None
                if p["ai"].get("used") and root:
                    try:
                        new = self.plan(c, root, p["name"])   # zurück auf die Regel-Erkennung
                        new["id"] = pid
                    except Exception as err:  # noqa: BLE001
                        log.info("Download-Eingang: Neuplanung %s: %s", p.get("name"), err)
                with self.lock:
                    cur = self.state["pending"].get(pid)
                    if cur is None:
                        continue
                    if new:
                        self.state["pending"][pid] = new
                    else:
                        cur.pop("ai", None)
            with self.lock:
                self._save()
        n = 0
        for pid, p in list(self.state["pending"].items()):
            if self._wants_ai(p, c) and not p.get("ai"):
                self.ai.enqueue(pid)
                n += 1
        return {"ok": True, "queued": n}

    def replan_all(self):
        """Offene Vorschläge mit der aktuellen Erkennung neu erstellen (eigene Änderungen an Art/Name bleiben)."""
        c = self.cfg()
        try:
            root = self._root(c["pool"])
        except ValueError:
            return
        with self.lock:
            items = list(self.state["pending"].items())
        for pid, p in items:
            try:
                full = os.path.join(root, p["src"])
                if not os.path.lexists(full):
                    continue
                if os.path.isdir(full) and (not any(True for _ in self._files(full)) or self._unfinished(full, p["name"])):
                    with self.lock:
                        self.state["pending"].pop(pid, None)   # leer oder unfertig: kein Vorschlag mehr
                    continue
                new = self.plan(c, root, p["name"], force=p.get("forced"), title=p.get("title_override"))
                new["id"] = pid
                new["forced"], new["title_override"] = p.get("forced"), p.get("title_override")
                with self.lock:
                    if pid in self.state["pending"]:
                        self.state["pending"][pid] = new
                if self._wants_ai(new, c):
                    self.ai.enqueue(pid)
            except Exception as err:  # noqa: BLE001
                log.info("Download-Eingang: %s nicht neu erkannt: %s", p.get("name"), err)
        with self.lock:
            self.state["planver"] = PLAN_VER
            self._save()

    def _loop(self):
        time.sleep(30)
        if self.state.get("planver") != PLAN_VER and self.state["pending"]:
            try:
                self.replan_all()
            except Exception as err:  # noqa: BLE001
                log.warning("Download-Eingang: Neu-Erkennung: %s", err)
        self.state["planver"] = PLAN_VER
        while True:
            try:
                if self.cfg().get("on"):
                    self.scan()
            except Exception as err:  # noqa: BLE001
                self.last_error = str(err)
                log.warning("Download-Eingang: %s", err)
            time.sleep(60)

    def _sig(self, full):
        """Größe, Anzahl, jüngste Änderung – und ob noch etwas lädt."""
        if os.path.isfile(full):
            st = os.stat(full)
            return [st.st_size, 1, int(st.st_mtime)], full.lower().endswith(PARTIAL)
        size = n = mt = 0
        partial = False
        for dp, _ds, fs in os.walk(full):
            for f in fs:
                try:
                    st = os.lstat(os.path.join(dp, f))
                except OSError:
                    continue
                size += st.st_size
                n += 1
                mt = max(mt, int(st.st_mtime))
                if f.lower().endswith(PARTIAL):
                    partial = True
        return [size, n, mt], partial

    def scan(self):
        if self.busy:
            return
        self.busy = True
        try:
            c = self.cfg()
            root = self._root(c["pool"])
            src = os.path.join(root, c["src"])
            if not os.path.isdir(src):
                raise ValueError(f"Download-Ordner „{c['src']}“ fehlt")
            skip = {c[k][len(c["src"]) + 1:].split("/")[0] for k in ("rest", "xxx", "docs", "images", "models")
                    if c.get(k, "").startswith(c["src"] + "/")}
            skip |= set(self.state.get("baseline") or []) | set(self.state.get("ignored") or [])
            pend_src = {p["name"] for p in self.state["pending"].values()}
            now = time.time()
            settle = max(1, float(c.get("settle") or 5)) * 60
            for name in sorted(os.listdir(src)):
                if name in skip or name.startswith(".") or name in pend_src or name in ("Thumbs.db", "desktop.ini"):
                    continue
                full = os.path.join(src, name)
                sig, partial = self._sig(full)
                old = self.state["seen"].get(name)
                if partial or not old or old[0] != sig:
                    self.state["seen"][name] = [sig, now]
                    continue
                if now - old[1] < settle or now - sig[2] < settle:
                    continue
                if sig[1] == 0 or self._unfinished(full, name):
                    continue   # leer oder Download noch nicht da (z. B. nur Container/Link) – liegen lassen
                prop = self.plan(c, root, name)
                self.state["seen"].pop(name, None)
                applied = False
                if c.get("auto") and not self._wants_ai(prop, c):
                    try:
                        self._apply(prop, c, root)
                        applied = True
                    except Exception as err:  # noqa: BLE001 – z. B. Passwort nötig: als Vorschlag stehen lassen
                        prop["error"] = str(err)
                        prop["need_pw"] = isinstance(err, PasswordNeeded)
                if not applied:
                    self.state["pending"][prop["id"]] = prop
                    if self._wants_ai(prop, c):
                        self.ai.enqueue(prop["id"])
            for name in list(self.state["seen"]):
                if not os.path.lexists(os.path.join(src, name)):
                    self.state["seen"].pop(name, None)
            for pid, p in list(self.state["pending"].items()):
                if not os.path.lexists(os.path.join(root, p["src"])):
                    self.state["pending"].pop(pid, None)   # inzwischen von Hand weggeräumt
            self.last_scan = time.time()
            self.last_error = None
            self._save()
        finally:
            self.busy = False

    def _unfinished(self, full, name):
        """Release-Ordner (Film/Serie), in dem weder Video noch Archiv liegt: Download läuft vermutlich noch."""
        if not os.path.isdir(full):
            return False
        if not (parse_episode(name) or SEASON_RE.search(re.sub(r"[._]+", " ", name)) or parse_movie(name)["year"]):
            return False
        for _r, f in self._files(full):
            if kind_of(f) in ("video", "audio") or ARCH_RE.search(f):
                return False
        return True

    # ------------------------------------------------------------ Erkennen
    def _files(self, full):
        if os.path.isfile(full):
            return [(os.path.basename(full), full)]
        out = []
        for dp, _ds, fs in os.walk(full):
            for f in fs:
                out.append((os.path.relpath(os.path.join(dp, f), full), os.path.join(dp, f)))
        return out

    def _xxx_names(self):
        """Namen, die sicher zu XXX gehören: eigene Listen (nur auf dem Server) und vorhandene Unterordner von XXX
        (zwei Ebenen, z. B. Kategorie/Name). Zehn Minuten zwischengespeichert."""
        if getattr(self, "_xn", None) and time.time() - self._xn[0] < 600:
            return self._xn[1]
        names = set()
        try:
            from . import sorter  # noqa: PLC0415
            names |= {norm(s) for s in sorter.DEFAULT_SITES if len(norm(s)) >= 4}
        except Exception:  # noqa: BLE001
            pass
        c = self.cfg()
        xp = c["xxx"].strip("/")
        if "sortier" in xp.rsplit("/", 1)[-1].casefold() and "/" in xp:
            xp = xp.rsplit("/", 1)[0]   # „XXX/Noch sortieren“ → die Sammlung ist „XXX“
        skip = {"nochsortieren", "zuentscheiden", "unklar", "sonstiges", "diverses", "neu", "bilder", "videos", "clips"}
        try:
            base = os.path.join(self._root(c["pool"]), xp)
            for d in os.listdir(base):
                p1 = os.path.join(base, d)
                if not os.path.isdir(p1) or norm(d) in skip:
                    continue
                if len(norm(d)) >= 6:
                    names.add(norm(d))
                try:
                    for d2 in os.listdir(p1):
                        if len(norm(d2)) >= 6 and norm(d2) not in skip and os.path.isdir(os.path.join(p1, d2)):
                            names.add(norm(d2))
                except OSError:
                    pass
        except (OSError, ValueError):
            pass
        self._xn = (time.time(), names)
        return names

    def is_xxx(self, texts):
        """Nur für Videos/Bilder sinnvoll (Aufrufer prüft das). Bekannte Namen zählen nur als ganze Wörter bzw.
        Wortfolgen – „Downloads“ in „Downloads.zip“ oder Teile längerer Wörter lösen nichts aus."""
        names = self._xxx_names()
        for t in texts:
            ws = [w for w in re.split(r"[^0-9a-zäöü]+", (t or "").casefold()) if w]
            wset = set(ws)
            if ((wset & XXX_WORDS) - XXX_WEAK) or any(w.startswith("masturbat") for w in ws) or len(wset & XXX_WEAK) >= 2:
                return True
            for i in range(len(ws)):   # Wortfolgen aus 1–3 Wörtern mit bekannten Namen vergleichen
                for k in (1, 2, 3):
                    if i + k <= len(ws) and norm("".join(ws[i:i + k])) in names:
                        return True
        return False

    def plan(self, c, root, name, force=None, title=None):
        """Vorschlag für einen neuen Eintrag im Download-Ordner."""
        src_rel = f"{c['src']}/{name}" if c.get("src") else name
        full = os.path.join(root, src_rel)
        files = self._files(full)
        sizes = {}
        for _r, f in files:
            try:
                sizes[f] = os.lstat(f).st_size
            except OSError:
                pass
        prop = {"id": uuid.uuid4().hex[:10], "name": name, "src": src_rel, "dir": os.path.isdir(full), "t": time.time(),
                "size": sum(sizes.values()), "files": len(files), "actions": [],
                "kind": "rest", "info": {}, "note": ""}
        # Archive: Inhalt ansehen (entpackt wird erst beim Übernehmen)
        arch = [(r, f) for r, f in files if FIRST_ARCH_RE.search(r)]
        inner = []
        if arch and c.get("unpack", True) and len(arch) <= 5:   # viele Archive (z. B. Programm-/Config-Ordner): nicht hineinsehen
            for _r, f in arch:
                inner += self._arch_list(f)
        media_names = [r for r, _f in files if not ARCH_RE.search(r)] + inner
        biggest = max(sizes.values(), default=0)
        vids = [(r, f) for r, f in files if kind_of(r) == "video" and not self._sample(r, sizes.get(f, 0), biggest)]
        auds = [(r, f) for r, f in files if kind_of(r) == "audio"]
        release = bool(parse_episode(name) or parse_movie(name)["year"] and parse_movie(name)["source"])
        docs = [(r, f) for r, f in files if os.path.splitext(r)[1].lower() in (DOC_EXT - {".txt", ".md"} if release else DOC_EXT | WEB_DOC)]
        inner_v = [x for x in inner if kind_of(x) == "video" and "sample" not in x.casefold()]
        media = vids or inner_v or [1 for r, _f in files if kind_of(r) == "image"]
        texts = [name] + [os.path.basename(r) for r, _f in vids[:50]] + [os.path.basename(x) for x in inner_v[:50]]
        n_soft = len([1 for r, _f in files if os.path.splitext(r)[1].lower() in SOFT_EXT])
        n_real = len([1 for r, _f in files if os.path.splitext(r)[1].lower() not in TRUE_JUNK])
        n_img = len([1 for r, _f in files if kind_of(r) == "image" or os.path.splitext(r)[1].lower() in (".avif", ".svg", ".heic")])
        n_vid_all = len([1 for r, _f in files if kind_of(r) == "video"])
        only_arch = bool(arch) and len(arch) == len([1 for r, _f in files if not ARCH_RE.search(r) or FIRST_ARCH_RE.search(r)])
        if only_arch and inner:   # nur Archive: nach dem Inhalt einordnen
            exts = [os.path.splitext(x)[1].lower() for x in inner if "." in os.path.basename(x)]
            if exts:
                share = lambda st: sum(1 for e in exts if e in st) / len(exts)  # noqa: E731
                if share(SOFT_EXT | DOC_EXT | WEB_DOC) >= 0.5:
                    docs = docs + arch
                elif share(IMG_EXT) >= 0.6:
                    n_img = n_real = len(arch)
        n_3d = len([1 for r, _f in files if os.path.splitext(r)[1].lower() in MODEL_EXT])
        if arch and not n_3d and inner and sum(1 for x in inner if os.path.splitext(x)[1].lower() in MODEL_EXT) >= max(1, len(inner) * 0.3):
            n_3d = len(arch)   # Archiv mit 3D-Dateien darin
        kind = force
        if not kind:
            if media and not auds and self.is_xxx(texts):
                kind = "xxx"
            elif self._series_like(name, vids, inner_v):
                kind = "series"
            elif (vids or inner_v) and self._movie_like(name, vids, inner_v, c):
                kind = "movie"
            elif (vids or n_img) and n_img + n_vid_all >= max(1, n_real * 0.6) and self._camera(name, files):
                kind = "image"   # Fotos und Videos von Kamera/Handy (DCIM, IMG_/VID_/DSC …, Kamera in den Bilddaten)
            elif vids or inner_v:
                kind = "rest"
            elif auds and len(auds) >= max(1, len(files) // 3):
                kind = "music"
            elif n_3d and n_3d >= max(1, (n_real - len(docs) - n_img) * 0.5):
                kind = "model"   # 3D-Druck/CAD (auch ZIPs mit STL/3MF darin)
            elif (docs or n_soft) and (len(docs) + n_soft >= max(1, n_real * 0.6)
                                       or any(os.path.splitext(r)[1].lower() in (".exe", ".msi", ".apk", ".deb") for r, _f in files)):
                kind = "doc"   # Dokumente, Programme, Firmware, Projektdateien
            elif n_img and n_img >= max(1, n_real * 0.6) and self._camera(name, files):
                kind = "image"
            else:
                kind = "rest"
        prop["kind"] = kind
        prop["unpack"] = bool(arch and inner and kind in ("movie", "series", "music"))
        getattr(self, "_plan_" + kind)(c, root, prop, full, files, vids, auds, title)
        prop["label"] = LABEL[kind]
        del media_names
        return prop

    @staticmethod
    def _camera(name, files):
        """Fotos/Videos von einer Kamera oder einem Handy: Ordner wie DCIM, typische Kamera-Dateinamen oder Kamera-
        Hersteller in den Bilddaten. Sonstige Bilder aus dem Netz gehören nicht dazu."""
        if re.search(PERSONAL_RE, name, re.I):
            return True
        named = [r for r, _f in files[:200] if re.search(PERSONAL_RE, os.path.basename(r), re.I) or re.search(PERSONAL_RE, r, re.I)]
        if named and len(named) >= max(1, min(len(files), 200) * 0.5):
            return True
        return False   # Kamera-Daten allein reichen nicht (auch Bilder aus dem Netz haben sie oft)

    @staticmethod
    def _sample(rel, size, biggest):
        if re.search(r"(^|[^a-z])(sample|trailer|probe)([^a-z]|$)", rel, re.I):
            return True
        return biggest > 700e6 and size < 60e6

    def _series_like(self, name, vids, inner):
        """Folgen einer Serie: (fast) alle Videos haben S01E02 o. Ä. und gehören zur selben Serie; Folgen sind nicht
        nur ein paar Minuten lang. Gemischte Sammelordner sind keine Serie."""
        if not vids:
            eps = [guess_episode(x, name) for x in inner if kind_of(x) == "video"]
            return bool(eps) and all(eps) and len({norm(e["show"]) for e in eps if e["show"]}) <= 1
        eps = [guess_episode(r, name) or parse_episode(name) for r, _f in vids]
        if not all(eps):
            return False
        shows = {norm(e["show"]) for e in eps if e["show"]}
        if len(shows) > 1:
            return False
        dur = ffprobe(vids[0][1]).get("duration", 0)
        return not (0 < dur < 8 * 60)   # kurze Clips mit „S01E02“ im Namen sind keine Serienfolgen

    def _movie_like(self, name, vids, inner, c=None):
        if re.search(r"\b(mix|dj|megamix|live|konzert|concert|tutorial|aufzeichnung|recording)\b", name, re.I):
            return False
        if inner and not vids:
            return True
        # Ein Film = ein Video (oder wenige Teile). Ordner mit vielen Videos sind Sammlungen, kein Film.
        parts = [r for r, _f in vids if re.search(r"\b(teil|part|pt|cd|disc)[ ._-]*\d", r, re.I)]
        if len(vids) > 3 and len(parts) < len(vids):
            return False
        main = max(vids, key=lambda x: os.path.getsize(x[1]))
        dur = ffprobe(main[1]).get("duration", 0)
        size = os.path.getsize(main[1])
        year = False
        tagged = False
        title = None
        for n in (name, os.path.basename(main[0])):
            pm = parse_movie(n)
            year = year or bool(pm["year"])
            tagged = tagged or bool(pm["source"] or any(is_tag(w) for w in words(n)))
            title = title or pm["title"]
        if dur and dur < 45 * 60:
            return False   # Spielfilme sind länger als 45 Minuten
        if not dur and size < 2e9:
            return False
        if year and tagged:
            return True   # typischer Release-Name: Titel.Jahr.Sprache.Auflösung…
        if not (c and c.get("tmdb")) or not title or len(norm(title)) < 4 or (dur and dur < 60 * 60):
            return False
        t = self._tmdb(c, "movie", title, None)   # sonst nur, wenn TMDB genau diesen Titel kennt
        return bool(t and t.get("title") and norm(t["title"]) == norm(title))

    def _arch_list(self, path):
        exe = shutil.which("7z") or shutil.which("7zz") or shutil.which("7za")
        if not exe:
            return []
        rc, out = self._7z(exe, ["l", "-slt", "-p-", path], 60)
        if rc != 0 and re.search(r"(?i)password|encrypted", out):   # Namen verschlüsselt: mit bekannten Passwörtern
            for pw in self._passwords():
                rc, out = self._7z(exe, ["l", "-slt", "-p" + pw, path], 60)
                if rc == 0:
                    break
            else:
                return ["(verschlüsselt)"]   # Inhalt unbekannt – entpackt wird mit Passwort-Abfrage
        return [ln[7:].strip() for ln in out.splitlines() if ln.startswith("Path = ") and ln[7:].strip() != path]

    def _existing(self, root, base, wanted, alts=()):
        """Vorhandenen Ordner mit gleichem Namen (Schreibweise egal) wiederverwenden."""
        try:
            names = os.listdir(os.path.join(root, base))
        except OSError:
            return None
        keys = [norm(wanted)] + [norm(a) for a in alts if a]
        for n in names:
            if norm(n) in keys and os.path.isdir(os.path.join(root, base, n)):
                return n
        return None

    def _tmdb(self, c, kind, q, year=None, season=None, ep=None):
        key = (c.get("tmdb") or "").strip()
        if not key or not q:
            return None
        try:
            def get(path, **params):
                params.update(language="de-DE")
                auth = {"Authorization": "Bearer " + key} if len(key) > 40 else {}
                if not auth:
                    params["api_key"] = key
                req = urllib.request.Request("https://api.themoviedb.org/3" + path + "?" + urllib.parse.urlencode(params),
                                             headers=dict(auth, Accept="application/json"))
                with urllib.request.urlopen(req, timeout=10) as r:  # noqa: S310
                    return json.loads(r.read())
            if kind == "movie":
                res = (get("/search/movie", query=q, **({"year": year} if year else {})).get("results") or [])[:1]
                if res:
                    d = res[0]
                    return {"title": d.get("title"), "year": int((d.get("release_date") or "0")[:4] or 0) or year}
            else:
                res = (get("/search/tv", query=q).get("results") or [])[:1]
                if res:
                    out = {"show": res[0].get("name")}
                    if season is not None and ep is not None:
                        try:
                            e = get(f"/tv/{res[0]['id']}/season/{season}/episode/{ep}")
                            out["eptitle"] = e.get("name")
                        except Exception:  # noqa: BLE001
                            pass
                    return out
        except Exception as err:  # noqa: BLE001
            log.info("TMDB: %s", err)
        return None

    # ------------------------------------------------------------ Pläne je Art
    def _junk(self, prop, files, keep):
        for r, _f in files:
            if r not in keep:
                prop["actions"].append({"op": "trash", "from": f"{prop['src']}/{r}" if prop["dir"] else prop["src"]})
        if prop["dir"]:
            prop["actions"].append({"op": "trash", "from": prop["src"], "dir": True})

    def _plan_movie(self, c, root, prop, full, files, vids, auds, title):
        if prop.get("unpack"):
            prop["actions"].append({"op": "unpack", "from": prop["src"]})
        base_name = prop["name"] if prop["dir"] else (vids[0][0] if vids else prop["name"])
        pm = parse_movie(base_name)
        if vids and not prop["dir"]:
            pm = parse_movie(vids[0][0])
        elif prop["dir"] and len(vids) == 1:
            pf = parse_movie(os.path.basename(vids[0][0]))
            if not pm["year"] and pf["year"]:          # Ordnername ohne Jahr, Datei mit: die Datei ist aussagekräftiger
                pm = pf
            elif pm["year"] and not pm["edition"] and pf["edition"]:
                pm["edition"] = pf["edition"]
        t = self._tmdb(c, "movie", pm["title"], pm["year"])
        # TMDB-Titel nur übernehmen, wenn er sicher derselbe Film ist (gleiches Jahr ±1 oder gleicher Titel)
        if t and t.get("title") and ((pm["year"] and t.get("year") and abs(t["year"] - pm["year"]) <= 1)
                                     or norm(t["title"]) == norm(pm["title"])):
            pm["title"], pm["year"] = t["title"], t.get("year") or pm["year"]
        if title:
            m = re.match(r"^(.*?)\s*\((\d{4})\)\s*$", title)
            pm["title"], pm["year"] = (m.group(1), int(m.group(2))) if m else (title, pm["year"])
        folder = safe(f"{pm['title']} ({pm['year']})" if pm["year"] else pm["title"])
        folder = self._existing(root, c["movies"], folder, [pm["title"], f"{pm['title']} {pm['year']}"]) or folder
        prop["info"] = pm
        prop["title"] = folder
        keep = set()
        main = sorted(vids, key=lambda x: -os.path.getsize(x[1]))
        for i, (r, _f) in enumerate(main):
            p = parse_movie(os.path.basename(r)) if len(main) > 1 else pm
            ext = os.path.splitext(r)[1].lower()
            nm = safe(f"{pm['title']} ({pm['year']})" if pm["year"] else pm["title"])
            ed = pm["edition"] or p["edition"]
            part = p.get("part") or (i + 1 if len(main) > 1 else None)
            new = nm + (f" - Teil {part}" if part else "") + (f" {{edition-{ed}}}" if ed else "") + ext
            prop["actions"].append({"op": "move", "from": self._srcpath(prop, r), "to": f"{c['movies']}/{folder}/{safe(new)}",
                                    "orig": os.path.basename(r), "release": prop["name"], "group": p["group"] or pm["group"],
                                    "source": p["source"] or pm["source"]})
            keep.add(r)
            stem = os.path.splitext(r)[0]
            for r2, _f2 in files:   # Untertitel mitnehmen
                e2 = os.path.splitext(r2)[1].lower()
                if e2 in SUB_EXT and (os.path.splitext(r2)[0].startswith(stem) or len(main) == 1):
                    lang = ".de" if re.search(r"ger|deu|german", r2, re.I) else (".en" if re.search(r"eng", r2, re.I) else "")
                    forced = ".forced" if re.search(r"forced", r2, re.I) else ""
                    prop["actions"].append({"op": "move", "from": self._srcpath(prop, r2),
                                            "to": f"{c['movies']}/{folder}/{safe(os.path.splitext(new)[0] + lang + forced)}{e2}"})
                    keep.add(r2)
        prop["actions"].append({"op": "note", "folder": f"{c['movies']}/{folder}"})
        self._junk(prop, files, keep)

    def _plan_series(self, c, root, prop, full, files, vids, auds, title):
        if prop.get("unpack"):
            prop["actions"].append({"op": "unpack", "from": prop["src"]})
        keep = set()
        show_folder = None
        for r, _f in sorted(vids):
            pe = guess_episode(r, prop["name"] if prop["dir"] else "", c.get("season_hint")) \
                or (parse_episode(prop["name"]) if len(vids) == 1 else None)
            if not pe:
                continue
            outer = parse_episode(prop["name"]) or {}
            show = title or pe["show"] or outer.get("show") or "Unbekannte Serie"
            t = None if title else self._tmdb(c, "tv", show, season=pe["season"], ep=pe["ep"])
            if t and t.get("show"):
                show = t["show"]
            if t and t.get("eptitle") and not pe["eptitle"]:
                pe["eptitle"] = t["eptitle"]
            if show_folder is None:
                alts = [pe["show"], f"{pe['show']} ({pe['year']})" if pe["year"] else "", f"{pe['show']} {pe['year']}" if pe["year"] else ""]
                show_folder = self._existing(root, c["series"], show, alts) or safe(show)
                prop["info"] = {"show": show_folder}
                prop["title"] = show_folder
            code = f"S{pe['season']:02d}E{pe['ep']:02d}" + (f"-E{pe['ep2']:02d}" if pe.get("ep2") else "")
            ext = os.path.splitext(r)[1].lower()
            new = f"{show_folder} {code}" + (f" - {pe['eptitle']}" if pe["eptitle"] else "") + ext
            prop["actions"].append({"op": "move", "from": self._srcpath(prop, r), "to": f"{c['series']}/{show_folder}/{safe(new)}",
                                    "orig": os.path.basename(r), "release": prop["name"], "group": pe["group"], "source": pe["source"]})
            keep.add(r)
            stem = os.path.splitext(r)[0]
            for r2, _f2 in files:
                e2 = os.path.splitext(r2)[1].lower()
                if e2 in SUB_EXT and os.path.splitext(r2)[0].startswith(stem):
                    prop["actions"].append({"op": "move", "from": self._srcpath(prop, r2),
                                            "to": f"{c['series']}/{show_folder}/{safe(os.path.splitext(new)[0])}{e2}"})
                    keep.add(r2)
        if show_folder:
            prop["actions"].append({"op": "note", "folder": f"{c['series']}/{show_folder}"})
        if not keep and not prop.get("unpack"):
            prop["kind"] = "rest"
            prop["actions"] = []
            return self._plan_rest(c, root, prop, full, files, vids, auds, title)
        self._junk(prop, files, keep)

    def _plan_music(self, c, root, prop, full, files, vids, auds, title):
        if prop.get("unpack"):
            prop["actions"].append({"op": "unpack", "from": prop["src"]})
        tags = {}
        artists = set()
        for _r, f in auds[:12]:
            t = ffprobe(f).get("tags") or {}
            if t.get("artist"):
                artists.add(norm(t["artist"]))
            tags = tags or t
        artist = tags.get("album_artist") or tags.get("albumartist") or (tags.get("artist") if len(artists) <= 1 else "")
        album = tags.get("album") or ""
        nm = re.sub(r"[._]+", " ", re.sub(r"_-_", " - ", prop["name"]))
        if not artist or not album:
            m = re.match(r"^(.+?)\s+-\s+(.+?)(?:\s*[-(]\s*((?:19|20)\d\d)[^)]*\)?.*)?$", nm)
            if m:
                artist = artist or m.group(1).strip()
                album = album or m.group(2).strip()
        if artist and norm(artist) in ("variousartists", "various", "va", "verschiedeneinterpreten", "verschiedene", "diverse"):
            artist = "Sampler"
        if not artist and (len(artists) > 1 or re.search(r"\b(vol|volume|hits|charts|top\s?\d+|best of|collection|lounge|chillout|sampler|mix|compilation)\b", nm, re.I)):
            artist = "Sampler"
        if not artist and prop["dir"]:
            known = self._existing(root, c["music"], prop["name"])
            if known:   # Ordnername ist ein vorhandener Interpret
                artist = known
        if title and " - " in title:
            artist, album = [x.strip() for x in title.split(" - ", 1)]
        artist = safe(artist or "Unbekannter Interpret")
        album = safe(album or (prop["name"] if prop["dir"] else "Einzelne Titel"))
        artist = self._existing(root, c["music"], artist) or artist
        prop["info"] = {"artist": artist, "album": album}
        prop["title"] = f"{artist} - {album}"
        dest = f"{c['music']}/{artist}/{album}"
        if prop["dir"]:
            prop["actions"].append({"op": "move", "from": prop["src"], "to": dest, "orig": prop["name"], "merge": True})
        else:
            prop["actions"].append({"op": "move", "from": prop["src"], "to": f"{dest}/{prop['name']}", "orig": prop["name"]})

    def _plan_xxx(self, c, root, prop, full, files, vids, auds, title):
        prop["title"] = prop["name"]
        prop["actions"].append({"op": "move", "from": prop["src"], "to": f"{c['xxx']}/{prop['name']}", "orig": prop["name"]})

    def _plan_doc(self, c, root, prop, full, files, vids, auds, title):
        prop["title"] = prop["name"]
        prop["actions"].append({"op": "move", "from": prop["src"], "to": f"{c['docs']}/{prop['name']}", "orig": prop["name"]})

    def _plan_image(self, c, root, prop, full, files, vids, auds, title):
        prop["title"] = prop["name"]
        prop["actions"].append({"op": "move", "from": prop["src"], "to": f"{c['images']}/{prop['name']}", "orig": prop["name"]})

    def _plan_model(self, c, root, prop, full, files, vids, auds, title):
        prop["title"] = prop["name"]
        prop["actions"].append({"op": "move", "from": prop["src"], "to": f"{c['models']}/{prop['name']}", "orig": prop["name"]})

    def _plan_rest(self, c, root, prop, full, files, vids, auds, title):
        prop["kind"] = "rest"
        prop["title"] = prop["name"]
        prop["actions"].append({"op": "move", "from": prop["src"], "to": f"{c['rest']}/{prop['name']}", "orig": prop["name"]})

    @staticmethod
    def _srcpath(prop, rel):
        return f"{prop['src']}/{rel}" if prop["dir"] else prop["src"]

    # ------------------------------------------------------------ Übernehmen
    def replan(self, pid, kind=None, title=None):
        with self.lock:
            p = self.state["pending"].get(pid)
            if not p:
                raise ValueError("Vorschlag nicht gefunden")
            c = self.cfg()
            new = self.plan(c, self._root(c["pool"]), p["name"], force=kind or None, title=(title or "").strip() or None)
            new["id"] = pid
            new["title_override"] = (title or "").strip() or None
            new["forced"] = kind or p.get("forced")
            self.state["pending"][pid] = new
            self._save()
            return new

    def place(self, sources, kind, pid, parent, title, src_loc, season=None, password=None):
        """Dateien/Ordner direkt als Film oder Serie einsortieren – beim Ziehen auf einen Film/eine Serie (Plex).
        Gleiche Regeln wie der Download-Eingang: Umbenennen, Herkunft.txt, Reste in den Papierkorb, Eintrag im Protokoll
        (dort auch Rückgängig)."""
        c = self.cfg()
        root = self._root(pid)
        if not parent:
            raise ValueError("Der Ordner liegt direkt in der obersten Ebene des Pools – dort wird nicht einsortiert")
        moved, skipped, folders, notes, locked = 0, 0, set(), [], []
        for it in sources:
            spid, srel = src_loc(it)
            if spid != pid:
                raise ValueError(f"„{os.path.basename(srel)}“ liegt in einem anderen Pool als das Ziel")
            c2 = dict(c, pool=pid, src=os.path.dirname(srel), movies=parent, series=parent, auto=False, unpack=True,
                      season_hint=season)
            prop = self.plan(c2, root, os.path.basename(srel), force=kind, title=title)
            prop["title_override"] = title   # bleibt auch nach dem Entpacken (dort wird neu geplant)
            prop["password"] = password
            if prop["kind"] != kind or not (prop.get("unpack") or any(a["op"] == "move" for a in prop["actions"])):
                skipped += 1
                notes.append(f"{prop['name']}: " + ("keine Folgennummer (z. B. S01E02) im Namen" if kind == "series"
                                                     else "kein Video gefunden"))
                continue
            try:
                entry = self._apply(prop, c2, root)
            except PasswordNeeded as err:
                locked.append({"item": it, "archive": os.path.basename(err.archive)})
                continue
            moved += len([m for m in entry["moves"] if kind_of(m["to"]) == "video"]) or len(entry["moves"])
            folders |= {os.path.dirname(m["to"]) for m in entry["moves"]}
        if locked:   # Passwort nötig: die Oberfläche fragt nach und schickt diese Einträge noch einmal
            return {"ok": bool(moved), "lib": True, "moved": moved, "skipped": skipped, "notes": notes,
                    "folders": sorted(folders), "need_password": [x["archive"] for x in locked],
                    "retry": [x["item"] for x in locked], "wrong": bool(password)}
        if not moved and notes:
            raise ValueError("Nichts einsortiert – " + "; ".join(notes[:3]))
        return {"ok": True, "lib": True, "moved": moved, "skipped": skipped, "notes": notes, "folders": sorted(folders)}

    def apply(self, ids=None):
        c = self.cfg()
        root = self._root(c["pool"])
        done, errs = 0, []
        with self.lock:
            todo = [p for k, p in list(self.state["pending"].items()) if ids is None or k in ids]
        for p in todo:
            try:
                self._apply(p, c, root)
                done += 1
            except Exception as err:  # noqa: BLE001
                errs.append(f"{p['name']}: {err}")
                p["error"] = str(err)
                p["need_pw"] = isinstance(err, PasswordNeeded)
            p.pop("password", None)
            with self.lock:
                if not p.get("error"):
                    self.state["pending"].pop(p["id"], None)
        self._save()
        return {"ok": not errs, "done": done, "errors": errs}

    def password(self, pid, pw):
        """Passwort für ein Archiv im Download-Eingang eingeben und gleich übernehmen."""
        with self.lock:
            p = self.state["pending"].get(pid)
            if not p:
                raise ValueError("Vorschlag nicht gefunden")
            p["password"] = str(pw or "")
        return self.apply([pid])

    def skip(self, ids):
        with self.lock:
            for k in ids:
                p = self.state["pending"].pop(k, None)
                if p:
                    self.state["ignored"].append(p["name"])
            self._save()
        return {"ok": True}

    def _apply(self, p, c, root):
        journal = []
        p.pop("error", None)
        unpacked = None
        for a in p["actions"]:
            if a["op"] == "unpack":
                unpacked = self._unpack(os.path.join(root, a["from"]), journal, p.get("password"))
        if unpacked:   # nach dem Entpacken neu planen (die Dateien gibt es jetzt wirklich)
            name = os.path.basename(unpacked) if isinstance(unpacked, str) else p["name"]
            q = self.plan(c, root, name, force=p["kind"], title=p.get("title_override"))
            p["actions"] = [a for a in q["actions"] if a["op"] != "unpack"]
            if isinstance(unpacked, str):   # das Archiv selbst und den Entpack-Ordner danach in den Papierkorb
                p["actions"] += [{"op": "trash", "from": p["src"]}]
                if not any(a["op"] == "trash" and a.get("dir") and a["from"] == q["src"] for a in p["actions"]):
                    p["actions"].append({"op": "trash", "from": q["src"], "dir": True})
            for a in p["actions"]:
                if a["op"] == "trash" and ARCH_RE.search(a["from"]):
                    a["archive"] = True
        moved = []
        for a in p["actions"]:
            if a["op"] != "move":
                continue
            s, d = os.path.join(root, a["from"]), os.path.join(root, a["to"])
            if not os.path.lexists(s):
                continue
            os.makedirs(os.path.dirname(d), exist_ok=True)
            if a.get("merge") and os.path.isdir(d) and os.path.isdir(s):
                for dp, _ds, fs in os.walk(s):
                    for f in fs:
                        src_f = os.path.join(dp, f)
                        dst_f = self._unique(os.path.join(d, os.path.relpath(src_f, s)))
                        os.makedirs(os.path.dirname(dst_f), exist_ok=True)
                        self._mv(src_f, dst_f, journal)
                shutil.rmtree(s, ignore_errors=True)
                moved.append(a)
                continue
            d = self._unique(d)
            a["to"] = os.path.relpath(d, root)
            self._mv(s, d, journal)
            moved.append(a)
        notes = {}
        for a in moved:
            if a.get("orig") and p["kind"] in ("movie", "series"):
                folder = os.path.dirname(a["to"])
                line = (f"{time.strftime('%Y-%m-%d')}  {os.path.basename(a['to'])}  ←  {a['orig']}"
                        + (f"  ·  Release: {a['release']}" if a.get("release") and a["release"] != os.path.splitext(a["orig"])[0] else "")
                        + (f"  ·  Gruppe: {a['group']}" if a.get("group") else "")
                        + (f"  ·  Quelle: {a['source']}" if a.get("source") else ""))
                notes.setdefault(folder, []).append(line)
        for folder, lines in notes.items():
            f = os.path.join(root, folder, "Herkunft.txt")
            new = not os.path.exists(f)
            with open(f, "a", encoding="utf-8") as fh:
                if new:
                    fh.write("Herkunft der Dateien in diesem Ordner (neuer Name ← Original-Dateiname · Release · Gruppe · Quelle)\n\n")
                fh.write("\n".join(lines) + "\n")
            journal.append(["note", f, lines])
        trash = [a["from"] for a in p["actions"] if a["op"] == "trash" and os.path.lexists(os.path.join(root, a["from"]))
                 and not a.get("dir")]
        dirs = [a["from"] for a in p["actions"] if a["op"] == "trash" and a.get("dir") and os.path.isdir(os.path.join(root, a["from"]))]
        rootid = "pool:" + c["pool"]
        try:
            if trash:
                self.app.fm.delete(rootid, trash)
            if dirs:
                self.app.fm.delete(rootid, dirs)
            if trash or dirs:
                journal.append(["trash", trash + dirs])
        except Exception as err:  # noqa: BLE001
            log.info("Download-Eingang: Reste nicht gelöscht: %s", err)
        entry = {"id": p["id"], "t": time.time(), "name": p["name"], "kind": p["kind"], "label": LABEL[p["kind"]],
                 "moves": [{"from": a["from"], "to": a["to"]} for a in moved], "trashed": len(trash) + len(dirs),
                 "journal": journal, "auto": bool(c.get("auto"))}
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def _mv(self, s, d, journal):
        try:
            os.rename(s, d)
        except OSError:
            shutil.move(s, d)
        journal.append(["move", s, d])
        try:
            self.app.fm._notify("rename", s, d)
        except Exception:  # noqa: BLE001
            pass

    @staticmethod
    def _unique(path):
        if not os.path.lexists(path):
            return path
        stem, ext = os.path.splitext(path)
        k = 2
        while os.path.lexists(f"{stem} ({k}){ext}"):
            k += 1
        return f"{stem} ({k}){ext}"

    # ------------------------------------------------------------ Archive mit Passwort
    def _passwords(self, extra=None):
        own = list(self.app.settings.data.get("inbox_passwords") or [])
        out = []
        for pw in ([extra] if extra else []) + own + jd_passwords():
            if pw and pw not in out:
                out.append(pw)
        return out

    def _remember_pw(self, pw):
        """Eingegebenes Passwort für später merken (nur auf dem Server, nicht in JDownloader)."""
        if not pw:
            return
        if pw not in jd_passwords() and jd_add_password(pw):
            log.info("Passwort in die Passwortliste von JDownloader übernommen")
        with self.app.settings.lock:
            lst = [x for x in self.app.settings.data.get("inbox_passwords") or [] if x != pw]
            self.app.settings.data["inbox_passwords"] = [pw] + lst[:199]
            self.app.settings.save()

    @staticmethod
    def _7z(exe, args, timeout=600):
        try:
            r = subprocess.run([exe] + args, capture_output=True, text=True, timeout=timeout, check=False)
            return r.returncode, (r.stdout or "") + (r.stderr or "")
        except (OSError, subprocess.TimeoutExpired) as err:
            return 99, str(err)

    def _arch_pw(self, exe, path, extra=None):
        """Passwort eines Archivs finden: None = keins nötig, sonst das passende. Probiert eingegebenes, gemerkte
        und die Liste von JDownloader – geprüft an der kleinsten Datei, damit es schnell geht."""
        rc, out = self._7z(exe, ["l", "-slt", "-p-", path], 120)
        head_locked = rc != 0 and re.search(r"(?i)password|encrypted", out)
        target = None
        if not head_locked:
            enc, cur = [], {}
            for ln in out.splitlines() + [""]:
                if not ln.strip():
                    if cur.get("Encrypted") == "+" and cur.get("Folder") != "+" and cur.get("Path"):
                        enc.append((int(cur.get("Size") or 0), cur["Path"]))
                    cur = {}
                elif " = " in ln:
                    k, v = ln.split(" = ", 1)
                    cur[k.strip()] = v.strip()
            if not enc:
                return None
            target = min(enc)[1]
        for pw in self._passwords(extra):
            if head_locked:
                ok = self._7z(exe, ["l", "-p" + pw, path], 120)[0] == 0
            else:
                ok = self._7z(exe, ["t", "-p" + pw, path, target], 1800)[0] == 0
            if ok:
                if pw == extra:
                    self._remember_pw(pw)
                return pw
        raise PasswordNeeded(path)

    def _unpack(self, full, journal, password=None):
        exe = shutil.which("7z") or shutil.which("7zz") or shutil.which("7za")
        if not exe:
            raise ValueError("7-Zip fehlt – Archiv kann nicht entpackt werden")
        files = [full] if os.path.isfile(full) else [os.path.join(dp, f) for dp, _d, fs in os.walk(full) for f in fs]
        firsts = [f for f in files if FIRST_ARCH_RE.search(os.path.basename(f))]
        pws = {f: self._arch_pw(exe, f, password) for f in firsts}   # vorher: ohne passendes Passwort nichts anfassen
        target = full
        if os.path.isfile(full):   # einzelnes Archiv: in einen eigenen Ordner mit seinem Namen entpacken
            stem = re.sub(r"(?i)(\.part0*1)?\.(zip|rar|7z|tar|tgz|gz|bz2|xz)$", "", os.path.basename(full)) or "Entpackt"
            target = self._unique(os.path.join(os.path.dirname(full), stem))
            os.makedirs(target)
        n = 0
        for f in firsts:
            pw = pws.get(f)
            r = subprocess.run([exe, "x", "-y", "-p" + pw if pw else "-p-", "-aos",
                                f"-o{os.path.dirname(f) if os.path.isdir(full) else target}", f],
                               capture_output=True, text=True, timeout=6 * 3600, check=False)
            if r.returncode not in (0, 1):
                raise ValueError("Entpacken fehlgeschlagen (Archiv beschädigt oder unvollständig?)")
            n += 1
        journal.append(["unpack", full])
        if os.path.isfile(full):
            if not n:
                shutil.rmtree(target, ignore_errors=True)
            return target if n else False
        return n > 0

    # ------------------------------------------------------------ Protokoll
    def entries(self, limit=300):
        try:
            with open(LOG, encoding="utf-8") as fh:
                lines = fh.readlines()
        except OSError:
            return []
        out = []
        for ln in lines[-limit:]:
            try:
                e = json.loads(ln)
            except ValueError:
                continue
            e.pop("journal", None)
            out.append(e)
        return list(reversed(out))

    def undo(self, eid):
        """Verschiebungen zurück in den Download-Ordner; Herkunft-Zeilen entfernen. Reste bleiben im Papierkorb."""
        with open(LOG, encoding="utf-8") as fh:
            lines = fh.readlines()
        keep, target = [], None
        for ln in lines:
            try:
                e = json.loads(ln)
            except ValueError:
                continue
            if e.get("id") == eid and not e.get("undone"):
                target = e
                e["undone"] = time.time()
            keep.append(json.dumps(e, ensure_ascii=False) + "\n")
        if not target:
            raise ValueError("Eintrag nicht gefunden")
        for j in reversed(target.get("journal") or []):
            if j[0] == "move" and os.path.lexists(j[2]):
                os.makedirs(os.path.dirname(j[1]), exist_ok=True)
                self._mv(j[2], self._unique(j[1]), [])
            elif j[0] == "note":
                try:
                    with open(j[1], encoding="utf-8") as fh:
                        txt = fh.read()
                    for ln in j[2]:
                        txt = txt.replace(ln + "\n", "")
                    if not any(ln.strip() for ln in txt.splitlines()[1:]):
                        os.remove(j[1])   # nur noch die Überschrift: ganz weg
                    else:
                        with open(j[1], "w", encoding="utf-8") as fh:
                            fh.write(txt)
                except OSError:
                    pass
        for j in target.get("journal") or []:   # leer gewordene neue Ordner (Film, Serie, Album) wieder weg
            if j[0] == "move":
                d = os.path.dirname(j[2])
                try:
                    if os.path.isdir(d) and not os.listdir(d):
                        os.rmdir(d)
                except OSError:
                    pass
        with open(LOG + ".tmp", "w", encoding="utf-8") as fh:
            fh.writelines(keep)
        os.replace(LOG + ".tmp", LOG)
        with self.lock:
            self.state["ignored"].append(target["name"])   # nicht gleich wieder einsortieren
            self._save()
        return {"ok": True, "trashed": target.get("trashed", 0)}

    def csv(self):
        import csv as _csv  # noqa: PLC0415
        import io  # noqa: PLC0415
        buf = io.StringIO()
        w = _csv.writer(buf, delimiter=";")
        w.writerow(["Zeit", "Art", "Download", "von", "nach", "rückgängig"])
        for e in self.entries(100000):
            for m in e.get("moves") or [{"from": "", "to": ""}]:
                w.writerow([time.strftime("%Y-%m-%d %H:%M", time.localtime(e["t"])), e.get("label"), e.get("name"),
                            m["from"], m["to"], "ja" if e.get("undone") else ""])
        return buf.getvalue()

    def status(self):
        c = self.cfg()
        cc = dict(c)
        cc["tmdb"] = bool(c.get("tmdb"))
        with self.lock:
            pend = sorted(self.state["pending"].values(), key=lambda p: -p["t"])
            waiting = len(self.state["seen"])
        ai = self.ai.status() if c.get("ai_url") else {"queue": 0}
        return {"config": cc, "pending": pend, "log": self.entries(150), "waiting": waiting, "busy": self.busy, "ai": ai,
                "last_scan": self.last_scan, "error": self.last_error, "ignored": len(self.state.get("ignored") or []),
                "baseline": len(self.state.get("baseline") or [])}
