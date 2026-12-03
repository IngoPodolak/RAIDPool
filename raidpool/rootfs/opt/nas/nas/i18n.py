"""Sprache für Texte, die RAIDPool selbst verschickt (Meldungen in HA, Push, Bericht, Namen der Entitäten).
Nutzt dasselbe Wörterbuch wie die Oberfläche (web/public/i18n-en.js)."""
import json
import logging
import os
import re
import threading
import time

from . import config

log = logging.getLogger("nas")

DICT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "public", "i18n-en.js")
SEPS = (" · ", " – ", ": ", " → ", ", ")

_exact, _patterns = {}, []
_loaded = False
_lock = threading.Lock()
_settings = None
_ha_lang = (0, None)


def init(settings):
    global _settings  # noqa: PLW0603
    _settings = settings


def _load():
    global _loaded  # noqa: PLW0603
    with _lock:
        if _loaded:
            return
        try:
            with open(DICT_FILE, encoding="utf-8") as fh:
                raw = fh.read()
            data = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
        except Exception as err:  # noqa: BLE001
            log.warning("Wörterbuch nicht lesbar: %s", err)
            data = {}
        for de, en in data.items():
            if "{}" in de:
                parts = de.split("{}")
                lit = max((p.strip() for p in parts), key=len)
                loose = de.startswith("{}") and de.endswith("{}") and len(re.findall(r"[A-Za-zÄÖÜäöüß]{2,}", " ".join(parts))) < 2 \
                    and not re.search(r"[·:–()/]", "".join(parts))
                if len(lit) >= 2 and not loose:
                    _patterns.append((re.compile("^" + "(.*?)".join(re.escape(p) for p in parts) + "$", re.S), en, lit))
            else:
                _exact[de] = en
        _patterns.sort(key=lambda x: -len(x[2]))
        _loaded = True


def ha_language():
    """Sprache von Home Assistant (zwischengespeichert)."""
    global _ha_lang  # noqa: PLW0603
    t, lang = _ha_lang
    if time.time() - t < 3600 and lang:
        return lang
    lang = "de" if config.DEV else None
    try:
        from .health import ha_call  # noqa: PLC0415
        cfg = ha_call("GET", "config") or {}
        lang = (cfg.get("language") or "").split("-")[0] or lang
    except Exception:  # noqa: BLE001
        pass
    _ha_lang = (time.time(), lang or "en")
    return _ha_lang[1]


def lang():
    choice = ((_settings.data.get("language") if _settings else None) or "auto")
    if choice in ("de", "en"):
        return choice
    return "de" if ha_language() == "de" else "en"


def _core(s, depth):
    if s in _exact:
        return _exact[s]
    if "\n" in s:
        return "\n".join(_tr(x, depth) for x in s.split("\n"))
    if depth > 3:
        return None
    for rx, en, lit in _patterns:
        if lit not in s:
            continue
        m = rx.match(s)
        if m:
            groups = iter(m.groups())
            return re.sub(r"\{\}", lambda _: _tr(next(groups, ""), depth + 1), en)
    if ". " in s:
        parts = re.split(r"(?<=[.!?]) ", s)
        out = [_tr(p, depth + 1) for p in parts]
        if out != parts:
            return " ".join(out)
    for sep in SEPS:
        if sep in s:
            parts = s.split(sep)
            out = [_tr(p, depth + 1) for p in parts]
            if out != parts:
                return sep.join(out)
    m = re.match(r"^(\W+)(\w.*)$", s, re.S)
    if m:
        r = _tr(m.group(2), depth + 1)
        if r != m.group(2):
            return m.group(1) + r
    m = re.match(r"^(.*?)([\s.:…!?*]+)$", s, re.S)
    if m and m.group(1) in _exact:
        return _exact[m.group(1)] + m.group(2)
    return None


def _tr(s, depth=0):
    if not s or not re.search(r"[A-Za-zÄÖÜäöüß]", s):
        return s
    m = re.match(r"^(\s*)(.*?)(\s*)$", s, re.S)
    r = _core(m.group(2), depth)
    return s if r is None else m.group(1) + r + m.group(3)


def tr(text, force=None):
    """Deutschen Text in die eingestellte Sprache übersetzen (unbekannte Texte bleiben unverändert)."""
    if text is None or (force or lang()) == "de":
        return text
    _load()
    try:
        return _tr(str(text))
    except Exception:  # noqa: BLE001
        return text
