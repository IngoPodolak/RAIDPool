"""Paperless-ngx im Dateimanager: Dokumente nach Tags, Korrespondenten, Dokumenttypen und Jahren, mit Filtern und
Volltextsuche; dazu Warteschlange und Scanverlauf (Paperless-ngx und, falls verbunden, Paperless-AI) und Neu einlesen.

Alles läuft über die Schnittstellen der beiden Apps. Die Dateien gehören Paperless: Zum Öffnen, Kopieren und
Herunterladen holt RAIDPool eine Kopie in einen kleinen Zwischenspeicher; ändern oder löschen kann man sie hier nicht."""
import calendar
import hashlib
import json
import logging
import mimetypes
import os
import re
import secrets
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

from . import config
from .medialib import MediaLib, _clean

log = logging.getLogger("nas")

CACHE = os.path.join(config.DATA_DIR, "paperless-cache")
INBOX_DIR = os.path.join(config.DATA_DIR, "paperless-in")   # angefangene Übertragungen aus dem Browser
CACHE_MAX = 1 << 30
UPLOAD_MAX = 300 << 20
DOC_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".gif", ".webp", ".bmp", ".heic", ".txt", ".md", ".csv",
           ".eml", ".doc", ".docx", ".odt", ".rtf", ".xls", ".xlsx", ".ods", ".ppt", ".pptx", ".odp"}
ALL, NEW, INBOX, HIST = "Alle Dokumente", "Neu hinzugefügt", "Posteingang", "Scanverlauf"
GROUPS = {"Tags": "tags", "Korrespondenten": "corr", "Dokumenttypen": "type", "Jahre": "year"}
NONE = {"tags": "Ohne Tag", "corr": "Ohne Korrespondent", "type": "Ohne Dokumenttyp"}
SOURCES = {"folder_consume": "Eingangsordner", "web_ui": "Weboberfläche", "api_upload": "Andere App",
           "email_consume": "E-Mail", "system": "System", "scheduled": "Zeitplan", "manual": "Von Hand",
           "auto_task": "Automatisch", "scheduled_task": "Zeitplan", "manual_task": "Von Hand"}
STATES = {"pending": "wait", "started": "run", "success": "ok", "failure": "fail", "revoked": "fail"}


def _ts(v):
    """Zeitangabe der Schnittstellen (ISO-Text, Sekunden oder Millisekunden) → Unix-Zeit."""
    if v in (None, ""):
        return 0
    if isinstance(v, (int, float)):
        return int(v / 1000 if v > 1e11 else v)
    s = str(v)
    try:
        if len(s) == 10:   # nur Datum: mittags, damit keine Zeitzone den Tag verschiebt
            return calendar.timegm(time.strptime(s, "%Y-%m-%d")) + 43200
        return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())
    except ValueError:
        return 0


class Paperless(MediaLib):
    key = "paperless"
    title = "Paperless"
    icon = "doc"
    virtual = True      # Dateien liegen nicht im Pool: nur lesen, Ablegen kopiert
    sync_every = 45

    def __init__(self, app):
        super().__init__(app)
        self.docs = {}
        self.tags, self.corr, self.types, self.fields = {}, {}, {}, {}
        self._sig = None
        self._ver = ""
        self._retry = 0
        self._dl = threading.Lock()

    # ------------------------------------------------------------ Einstellungen
    def autodetect(self):
        """Adressen der Apps Paperless-ngx und Paperless-AI in Home Assistant. Schlüssel trägt man selbst ein."""
        if self._auto and time.time() - self._auto[0] < 300:
            return self._auto[1]
        found = None
        tok = os.environ.get("SUPERVISOR_TOKEN")
        if tok:
            try:
                req = urllib.request.Request("http://supervisor/addons", headers={"Authorization": f"Bearer {tok}"})
                with urllib.request.urlopen(req, timeout=8) as r:
                    apps = (json.loads(r.read() or b"{}").get("data") or {}).get("addons") or []
                host = lambda pat: next((a["slug"].replace("_", "-") for a in apps if re.search(pat, a.get("slug") or "")), None)  # noqa: E731
                ngx, ai = host(r"paperless[-_]ngx(-edge)?$"), host(r"paperless[-_]ai$")
                if ngx:
                    found = {"url": f"http://{ngx}:8000", "token": "", "ai_url": f"http://{ai}:3000" if ai else ""}
            except (OSError, ValueError, KeyError) as err:
                log.debug("Paperless suchen: %s", err)
        self._auto = (time.time(), found)
        return found

    def cfg(self):
        c = dict(self.app.settings.data.get(self.key) or {})
        c["auto"] = False
        if not c.get("url") or not c.get("ai_url"):
            auto = self.autodetect() or {}
            if not c.get("url") and auto.get("url"):
                c["url"], c["auto"] = auto["url"], True
            if not c.get("ai_url") and auto.get("ai_url"):
                c["ai_url"], c["ai_auto"] = auto["ai_url"], True
        c.setdefault("maps", [])
        return c

    def set_config(self, body):
        with self.app.settings.lock:
            c = dict(self.app.settings.data.get(self.key) or {})
            for k in ("ai_url", "ai_token"):
                if k in body:
                    v = (body.get(k) or "").strip().rstrip("/")
                    if v:
                        c[k] = v
                    else:
                        c.pop(k, None)
            self.app.settings.data[self.key] = c
        if body.get("token") or "url" in body:   # anderer Server oder Benutzer: nichts Altes stehen lassen
            with self.lock:
                self.docs, self._sig, self.views = {}, None, {}
            self._retry = 0
        return super().set_config(body)

    def status(self):
        out = super().status()
        c = self.cfg()
        out["need_key"] = bool(c.get("url") and not c.get("token"))
        out["ai"] = {"url": c.get("ai_url") or "", "auto": bool(c.get("ai_auto")), "has_key": bool(c.get("ai_token"))}
        if self.ai_on():
            try:
                self._ai("processing/status", timeout=6)
                out["ai"]["ok"] = True
            except ValueError as err:
                out["ai"]["error"] = str(err)
        return out

    def ai_on(self):
        c = self.cfg()
        return bool(c.get("ai_url") and c.get("ai_token"))

    def count(self):
        return len(self.docs)

    def version(self):
        self._req("documents/", timeout=6, page_size=1, fields="id")
        return self._ver

    # ------------------------------------------------------------ Schnittstellen
    def _open(self, name, url, headers, timeout, data=None, method="GET"):
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310
        except urllib.error.HTTPError as err:
            msg = err.read()[:400].decode("utf-8", "replace")
            hint = {401: "Der Schlüssel wird nicht angenommen", 403: "Der Schlüssel hat dafür keine Rechte",
                    413: "Die Datei ist zu groß"}.get(err.code)
            if err.code == 400 and "<html" in msg.lower():
                hint = ("Die Adresse wird abgelehnt – in der Paperless-Konfiguration PAPERLESS_ALLOWED_HOSTS um „"
                        + (urllib.parse.urlsplit(url).hostname or "") + "“ ergänzen")
            if not hint:
                try:
                    j = json.loads(msg)
                    hint = str((j.get("detail") or j.get("error") or j) if isinstance(j, dict) else j)[:200]
                except ValueError:
                    hint = "" if "<" in msg else msg[:200]
            e = ValueError(f"{name}: {hint or 'Fehler'} ({err.code})")
            e.code = err.code
            raise e from err
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            raise ValueError(f"{name} nicht erreichbar: {getattr(err, 'reason', err)}") from err

    def _req(self, endpoint, timeout=40, raw=False, body=None, form=None, **params):
        c = self.cfg()
        if not (c.get("url") and c.get("token")):
            raise ValueError("Paperless ist nicht verbunden")
        url = c["url"].rstrip("/") + "/api/" + endpoint + ("?" + urllib.parse.urlencode(params) if params else "")
        h = {"Authorization": "Token " + c["token"], "Accept": "*/*" if raw else "application/json"}
        data = None
        if form is not None:
            data, h["Content-Type"] = form
        elif body is not None:
            data, h["Content-Type"] = json.dumps(body).encode(), "application/json"
        with self._open("Paperless", url, h, timeout, data, "POST" if data is not None else "GET") as r:
            self._ver = r.headers.get("X-Version") or self._ver
            b = r.read()
            if raw:
                return b, r.headers.get("Content-Type") or "application/octet-stream"
            try:
                return json.loads(b) if b else None
            except ValueError as err:
                raise ValueError("Paperless: unerwartete Antwort – stimmt die Adresse?") from err

    def _ai(self, endpoint, timeout=20, body=None, **params):
        c = self.cfg()
        if not self.ai_on():
            raise ValueError("Paperless-AI ist nicht verbunden")
        url = c["ai_url"].rstrip("/") + "/api/" + endpoint + ("?" + urllib.parse.urlencode(params) if params else "")
        h = {"x-api-key": c["ai_token"], "Accept": "application/json", "Content-Type": "application/json"}
        with self._open("Paperless-AI", url, h, timeout, json.dumps(body).encode() if body is not None else None,
                        "POST" if body is not None else "GET") as r:
            try:
                return json.loads(r.read() or b"null")
            except ValueError as err:
                raise ValueError("Paperless-AI: unerwartete Antwort – stimmt die Adresse?") from err

    def _all(self, endpoint, **params):
        out, page = [], 1
        while True:
            r = self._req(endpoint, page=page, page_size=500, **params) or {}
            if isinstance(r, list):
                return r
            out += r.get("results") or []
            if not r.get("next") or not r.get("results"):
                return out
            page += 1

    # ------------------------------------------------------------ Abgleich
    def ensure_sync(self, wait=False):
        """Neue Scans sollen gleich da sein: beim Öffnen kurz nachfragen (eine kleine Anfrage), nur Änderungen laden."""
        if not self.enabled() or time.time() - self.synced < self.sync_every or time.time() < self._retry:
            return
        self.sync()
        if self.sync_err:
            self._retry = time.time() + 30

    def list(self, path):
        if self.cfg().get("url") and not self.cfg().get("token"):
            raise ValueError("Für Paperless fehlt noch der API-Schlüssel – bitte in den Einstellungen eintragen")
        out = super().list(path)
        if not self.synced:
            raise ValueError(self.sync_err or "Paperless ist noch nicht abgeglichen")
        return out

    def _load(self):
        names = lambda ep: {x["id"]: x for x in self._all(ep)}  # noqa: E731
        tags = {}

        def walk(rows):   # verschachtelte Tags mitnehmen
            for t in rows:
                tags[t["id"]] = {"id": t["id"], "name": t.get("name") or "", "color": t.get("color") or "",
                                 "text": t.get("text_color") or "", "inbox": bool(t.get("is_inbox_tag"))}
                walk([k for k in t.get("children") or [] if isinstance(k, dict)])
        walk(self._all("tags/"))
        corr, types = names("correspondents/"), names("document_types/")
        head = self._req("documents/", page_size=1, ordering="-modified", fields="id,modified") or {}
        last = (head.get("results") or [{}])[0]
        sig = (head.get("count"), last.get("id"), last.get("modified"))
        docs = self.docs
        if sig != self._sig or not docs:
            docs = {}
            for d in self._all("documents/", ordering="-created", fields="id,title,created,added,modified,correspondent,"
                               "document_type,tags,original_file_name,archived_file_name,archive_serial_number,page_count"):
                docs[d["id"]] = {
                    "id": d["id"], "title": d.get("title") or f"Dokument {d['id']}", "created": _ts(str(d.get("created") or "")[:10]),
                    "added": _ts(d.get("added")), "modified": _ts(d.get("modified")), "corr": d.get("correspondent"),
                    "type": d.get("document_type"), "tags": d.get("tags") or [], "orig": d.get("original_file_name") or "",
                    "arch": bool(d.get("archived_file_name")), "asn": d.get("archive_serial_number"), "pages": d.get("page_count")}
        with self.lock:
            self.tags, self.corr, self.types, self.docs, self._sig = tags, corr, types, docs, sig
        self._prune()

    def libraries(self):
        return []

    # ------------------------------------------------------------ Ordner
    def _fname(self, d, dup):
        """Titel als Dateiname. Gleiche Titel bekommen die Dokumentnummer – so zeigt ein Name nie auf ein anderes Dokument."""
        ext = ".pdf" if d["arch"] else os.path.splitext(d["orig"])[1].lower() or ".pdf"
        t = _clean(d["title"])[:110].strip()
        return f"{t} #{d['id']}{ext}" if dup else t + ext

    def _dups(self):
        n = {}
        for d in self.docs.values():
            k = self._fname(d, False).casefold()
            n[k] = n.get(k, 0) + 1
        return {k for k, v in n.items() if v > 1}

    def _vals(self, d, by):
        if by == "tags":
            return [self.tags[t]["name"] for t in d["tags"] if t in self.tags] or [NONE["tags"]]
        if by == "year":
            return [str(time.gmtime(d["created"]).tm_year) if d["created"] else "Ohne Datum"]
        x = (self.corr if by == "corr" else self.types).get(d[by])
        return [x["name"] if x else NONE[by]]

    def _tagchips(self, d):
        return [{"n": t["name"], "c": t["color"], "t": t["text"]} for t in (self.tags.get(i) for i in d["tags"]) if t]

    def _doc_items(self, view, docs, by_added=False, skip=None):
        from .fileman import kind_of  # noqa: PLC0415
        dups, names, items = self._dups(), {}, []
        for d in docs:
            nm = self._fname(d, self._fname(d, False).casefold() in dups)
            names[nm] = d["id"]
            t = d["added"] if by_added else d["created"]
            c = self.corr.get(d["corr"])
            items.append({"name": nm, "dir": False, "size": None, "mtime": t, "ctime": d["added"], "atime": t, "kind": kind_of(nm),
                          "hidden": False, "thumb": f"d:{d['id']}:{d['modified']}", "poster": True, "doc": d["id"],
                          "tags": self._tagchips(d), "sub": " · ".join(x for x in (
                              time.strftime("%d.%m.%Y", time.gmtime(d["created"])) if d["created"] else "", c["name"] if c else "") if x),
                          "facets": {k: self._vals(d, k) for k in ("tags", "corr", "type", "year")}})
        self._remember(view, names)
        facets = []
        for k, label in (("tags", "Tags"), ("corr", "Korrespondent"), ("type", "Dokumenttyp"), ("year", "Jahr")):
            n = {}
            for x in items:
                for v in x["facets"][k]:
                    n[v] = n.get(v, 0) + 1
            if len(n) > 1 and k != skip:
                order = sorted(n, reverse=True) if k == "year" else sorted(n, key=lambda v: (-n[v], v.casefold()))  # noqa: B023
                facets.append({"key": k, "label": label, "values": [[v, n[v]] for v in order]})
        return items, facets

    def _inbox(self):
        ids = {t["id"] for t in self.tags.values() if t["inbox"]}
        return [d for d in self.docs.values() if ids & set(d["tags"])] if ids else None

    def _group(self, by):
        """Ordner einer Gruppe: {Ordnername: (Bezeichnung, [Dokumente])}"""
        n = {}
        for d in self.docs.values():
            for v in self._vals(d, by):
                n.setdefault(v, []).append(d)
        out = {}
        for v in sorted(n, key=str.casefold, reverse=by == "year"):
            nm, i = _clean(v), 2
            while nm in out:
                nm, i = f"{_clean(v)} ({i})", i + 1
            out[nm] = (v, n[v])
        return out

    @staticmethod
    def _cover(docs):
        d = max(docs, key=lambda x: x["added"], default=None)
        return f"d:{d['id']}:{d['modified']}" if d else None

    def listing(self, path):
        parts = path.split("/") if path else []
        docs = sorted(self.docs.values(), key=lambda d: (-d["created"], -d["id"]))
        if not parts:
            rows = [(ALL, docs, True)]
            inbox = self._inbox()
            if inbox is not None:
                rows.append((INBOX, inbox, False))
            rows.append((NEW, docs[:200], False))
            items = [self._dir(n, count=len(ds), thumb=self._cover(ds), poster=True, drop=dr, order=i) for i, (n, ds, dr) in enumerate(rows)]
            for g, by in GROUPS.items():
                gr = self._group(by)
                items.append(self._dir(g, count=len(gr), thumb=self._cover(docs), poster=True, order=len(items)))
            items.append(self._dir(HIST, icon="history", order=len(items)))
            return items, {"view": "tiles", "drop": True}
        top = parts[0]
        if top == HIST and len(parts) == 1:
            return [], {"view": "tiles", "history": True, "ai": self.ai_on()}
        if len(parts) == 1 and top in (ALL, NEW, INBOX):
            if top == NEW:
                docs = sorted(docs, key=lambda d: (-d["added"], -d["id"]))[:200]
            elif top == INBOX:
                docs = sorted(self._inbox() or [], key=lambda d: (-d["added"], -d["id"]))
            items, facets = self._doc_items(path, docs, by_added=top != ALL)
            return items, {"view": "tiles", "drop": top == ALL, "facets": facets, "newest": True}
        by = GROUPS.get(top)
        if by and len(parts) == 1:
            can = by in ("tags", "corr", "type")
            return [self._dir(nm, count=len(ds), thumb=self._cover(ds), poster=True, mtime=max(d["added"] for d in ds),
                              drop=can and v != NONE.get(by)) for nm, (v, ds) in self._group(by).items()], {"view": "tiles"}
        if by and len(parts) == 2:
            v, ds = self._group(by).get(parts[1]) or (None, None)
            if ds is None:
                raise ValueError("Nicht gefunden")
            ds = sorted(ds, key=lambda d: (-d["created"], -d["id"]))
            items, facets = self._doc_items(path, ds, skip=None if by == "tags" else by)
            return items, {"view": "tiles", "newest": True, "drop": by != "year" and v != NONE.get(by), "facets": facets,
                           "head": {"kind": {"tags": "Tag", "corr": "Korrespondent", "type": "Dokumenttyp", "year": "Jahr"}[by],
                                    "title": v, "meta": [f"{len(ds)} Dokument{'e' if len(ds) != 1 else ''}"]}}
        raise ValueError("Nicht gefunden")

    def _doc_at(self, path):
        parent, _, name = (path or "").strip("/").rpartition("/")
        if parent not in self.views:
            self.list(parent)
        d = self.docs.get((self.views.get(parent) or {}).get(name))
        if not d:
            raise ValueError("Nicht gefunden")
        return d

    def _doc_path(self, i, dups=None):
        d = self.docs.get(i)
        return f"{ALL}/{self._fname(d, self._fname(d, False).casefold() in (self._dups() if dups is None else dups))}" if d else None

    # ------------------------------------------------------------ Dateien
    def resolve(self, path):
        raise ValueError("Dokumente aus Paperless lassen sich hierhin nicht ziehen – bitte zuerst in einen Ordner kopieren")

    def local(self, path):
        """Kopie des Dokuments im Zwischenspeicher (durchsuchbares PDF, sonst das Original)."""
        d = self._doc_at(path)
        name = path.rsplit("/", 1)[-1]
        folder = os.path.join(CACHE, f"{d['id']}-{d['modified']}")
        full = os.path.join(folder, name)
        with self._dl:
            if not os.path.exists(full):
                os.makedirs(folder, mode=0o700, exist_ok=True)
                body, _ct = self._req(f"documents/{d['id']}/download/", raw=True, timeout=180)
                with open(full + ".tmp", "wb") as fh:
                    fh.write(body)
                t = d["created"] or time.time()
                os.utime(full + ".tmp", (t, t))
                os.replace(full + ".tmp", full)
            os.utime(folder)
        return folder, full

    def _prune(self):
        """Zwischenspeicher: Gelöschtes und Geändertes sofort weg, sonst nach einer Woche oder über 1 GB."""
        rows = []
        try:
            for e in os.scandir(CACHE):
                i, _, mod = e.name.partition("-")
                d = self.docs.get(int(i)) if i.isdigit() else None
                age = time.time() - e.stat().st_mtime
                if not d or str(d["modified"]) != mod and age > 300 or age > 7 * 86400:
                    shutil.rmtree(e.path, ignore_errors=True)
                else:
                    rows.append((age, e.path, sum(f.stat().st_size for f in os.scandir(e.path))))
        except OSError:
            return
        total = sum(r[2] for r in rows)
        for _age, p, size in sorted(rows, reverse=True):
            if total <= CACHE_MAX:
                break
            shutil.rmtree(p, ignore_errors=True)
            total -= size

    def thumb(self, key, size=320):
        kind, _, i = (key or "").partition(":")
        if kind != "d":
            raise ValueError("Kein Bild")
        return self._req(f"documents/{int(i.split(':')[0])}/thumb/", raw=True, timeout=30)

    def thumb_key(self, path):
        d = self._doc_at(path)
        return f"d:{d['id']}:{d['modified']}"

    def file_info(self, root, path):
        """Eigenschaften ohne das Dokument herunterzuladen."""
        from .fileman import kind_of  # noqa: PLC0415
        d = self._doc_at(path)
        name = path.rsplit("/", 1)[-1]
        size, m = None, {}
        try:
            m = self._req(f"documents/{d['id']}/metadata/", timeout=10) or {}
            size = m.get("archive_size") if d["arch"] else m.get("original_size")
        except ValueError as err:
            log.debug("Paperless-Angaben: %s", err)
        out = {"root": root, "path": path, "name": name, "dir": False, "kind": kind_of(name), "size": size,
               "mtime": d["modified"], "ctime": d["added"], "atime": d["modified"], "writable": False}
        more = []
        try:
            x = self._req(f"documents/{d['id']}/", timeout=10, fields="id,custom_fields,notes") or {}
            if x.get("custom_fields"):
                self.fields = {f["id"]: f for f in self._all("custom_fields/")}
            for f in x.get("custom_fields") or []:
                df = self.fields.get(f.get("field")) or {}
                v = f.get("value")
                for o in (df.get("extra_data") or {}).get("select_options") or []:
                    if isinstance(o, dict) and o.get("id") == v:
                        v = o.get("label")
                if v not in (None, "", []) and df.get("data_type") != "documentlink":
                    more.append([df.get("name") or "Feld", "Ja" if v is True else "Nein" if v is False else str(v)])
            for n in x.get("notes") or []:
                if n.get("note"):
                    more.append(["Notiz", str(n["note"])[:400]])
        except ValueError as err:
            log.debug("Paperless-Zusatzfelder: %s", err)
        c, t = self.corr.get(d["corr"]), self.types.get(d["type"])
        out["libinfo"] = {"paperless": True, "id": d["id"], "title": d["title"], "thumb": f"d:{d['id']}:{d['modified']}",
                          "created": d["created"], "added": d["added"], "pages": d["pages"], "asn": d["asn"],
                          "orig": d["orig"], "ai": self.ai_on(), "more": more,
                          "corr": c and {"n": c["name"], "p": "Korrespondenten/" + _clean(c["name"])},
                          "type": t and {"n": t["name"], "p": "Dokumenttypen/" + _clean(t["name"])},
                          "tags": [dict(x, p="Tags/" + _clean(x["n"])) for x in self._tagchips(d)]}
        return out

    # ------------------------------------------------------------ Suche
    def search(self, q):
        """Titel, Tags, Korrespondent, Typ und Dateiname sofort – dazu die Volltextsuche von Paperless im erkannten Text."""
        self.ensure_sync()
        words = [w.casefold() for w in q.split() if w]
        hit = lambda t: all(w in t.casefold() for w in words)  # noqa: E731
        out, found, snippets = [], [], {}
        for g, by in GROUPS.items():
            if by != "year":
                for nm, (v, ds) in self._group(by).items():
                    if hit(v) and v != NONE[by]:
                        out.append(self._dir(nm, path=f"{g}/{nm}", count=len(ds), thumb=self._cover(ds), poster=True, sub=g))
        for d in sorted(self.docs.values(), key=lambda d: -d["created"]):
            if hit(" ".join([d["title"], d["orig"], str(d["asn"] or "")] + self._vals(d, "tags") + self._vals(d, "corr") + self._vals(d, "type"))):
                found.append(d)
        try:
            major = int((self._ver or "0").split(".")[0] or 0) if (self._ver or "0")[0].isdigit() else 0
            r = self._req("documents/", timeout=20, page_size=150, **{"text" if major >= 3 else "query": q})
            have = {d["id"] for d in found}
            for x in (r or {}).get("results") or []:
                d = self.docs.get(x["id"])
                if not d:
                    continue
                h = (x.get("__search_hit__") or {}).get("highlights") or ""
                s = re.sub(r"<[^>]+>", "", re.sub(r"</(span|b|mark)>", "]]", re.sub(r"<(span|b|mark)[^>]*>", "[[", h)))
                if not s and x.get("content"):   # Ausschnitt selbst suchen
                    c, p = re.sub(r"\s+", " ", x["content"]), -1
                    for w in words:
                        p = c.casefold().find(w)
                        if p >= 0:
                            s = f"{c[max(0, p - 60):p]}[[{c[p:p + len(w)]}]]{c[p + len(w):p + 120]}"
                            break
                if s:
                    snippets[d["id"]] = s.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&#x27;", "'")[:300]
                if d["id"] not in have:
                    found.append(d)
        except ValueError as err:
            log.info("Paperless-Volltextsuche: %s", err)
        if ALL not in self.views:
            self.list(ALL)
        keep = self.views.get(ALL)
        items, _f = self._doc_items(ALL, found[:300])
        if keep:
            self._remember(ALL, keep)
        for x in items:
            x["path"] = f"{ALL}/{x['name']}"
            if x["doc"] in snippets:
                x["snippet"], x["hit"] = snippets[x["doc"]], "content"
        return out + items

    # ------------------------------------------------------------ Warteschlange und Verlauf
    def _tasks(self, **params):
        r = self._req("tasks/", timeout=15, page_size=200, **params) or {}
        return r if isinstance(r, list) else r.get("results") or []

    def history(self):
        """Was gerade verarbeitet wird, was wartet und was erledigt ist – Paperless-ngx und Paperless-AI zusammen."""
        self.ensure_sync()
        dups, rows, seen, warn = self._dups(), [], set(), []

        def row(app, what, t, state, doc=None, name="", text="", src="", dur=None):
            d = self.docs.get(doc)
            rows.append({"app": app, "what": what, "t": t, "state": state, "id": doc, "doc": doc if d else None,
                         "name": d["title"] if d else name or (f"Dokument {doc}" if doc else "Unbekannt"),
                         "path": self._doc_path(doc, dups) if d else None, "file": name if d and name != d["title"] else "",
                         "text": text, "src": src, "dur": dur})
        kinds = {"consume_file": "Eingelesen", "reprocess_document": "Text neu erkannt"}
        for k in kinds:
            for t in self._tasks(task_type=k):
                ty = t.get("task_type") or t.get("task_name")
                if ty not in kinds or t.get("id") in seen:
                    continue
                seen.add(t.get("id"))
                inp, res = t.get("input_data") or {}, t.get("result_data") or {}
                rel = t.get("related_document_ids") or []
                doc = (rel[0] if rel else None) or inp.get("document_id") or t.get("related_document")
                try:
                    doc = int(doc) if doc else None
                except (TypeError, ValueError):
                    doc = None
                st = STATES.get(str(t.get("status") or "").lower(), "wait")
                text = str(res.get("error_message") or res.get("reason") or "")
                if not text and st == "fail":
                    text = str(t.get("result") or "")
                if res.get("duplicate_of"):
                    text = text or f"Schon vorhanden (Dokument {res['duplicate_of']})"
                row("Paperless", kinds[ty] if st == "ok" else {"consume_file": "Einlesen", "reprocess_document": "Text neu erkennen"}[ty], _ts(t.get("date_started") if st == "run" else t.get("date_done")) or _ts(t.get("date_created")),
                    st, doc, inp.get("filename") or t.get("task_file_name") or "", text[:400],
                    SOURCES.get(t.get("trigger_source") or t.get("type"), ""), t.get("duration_seconds"))
        fresh = [r for r in rows if r["state"] == "ok" and r["id"] and not r["doc"] and (r["t"] or 0) > time.time() - 600]
        if fresh and time.time() - self.synced > 3:   # gerade fertig geworden: gleich mit Titel zeigen
            self.synced = 0
            self.ensure_sync()
            dups = self._dups()
            for r in fresh:
                d = self.docs.get(r["id"])
                if d:
                    r.update(doc=d["id"], file=r["name"] if r["name"] != d["title"] else "", name=d["title"], path=self._doc_path(d["id"], dups))
        out = {"ai": None}
        if self.ai_on():
            try:
                s = self._ai("processing/status", timeout=8) or {}
                out["ai"] = {"queued": s.get("queued") or 0, "paused": bool(s.get("paused")), "today": s.get("processedToday") or 0,
                             "until": _ts(s.get("rateLimitedUntil")), "error": str(s.get("lastError") or "")[:300],
                             "why": {"rate_limit": "Der KI-Anbieter bremst gerade", "ai_unavailable": "Der KI-Anbieter ist nicht erreichbar",
                                     "archive_unavailable": "Paperless ist nicht erreichbar",
                                     "ocr_unavailable": "Die Texterkennung antwortet nicht"}.get(s.get("pauseReason") or "", "")}
                for j in s.get("current") or []:
                    row("Paperless-AI", "KI vergibt Titel und Tags", _ts(j.get("startedAt")), "run", j.get("documentId"), j.get("title") or "")
                for h in (self._ai("history", timeout=10, pageSize=200) or {}).get("items") or []:
                    row("Paperless-AI", "Titel und Tags vergeben", _ts(h.get("createdAt")), "ok", h.get("documentId"), h.get("title") or "",
                        " · ".join(x for x in (h.get("title") or "", h.get("correspondent") or "", ", ".join(h.get("tagNames") or [])) if x),
                        h.get("model") or "")
                for p in self._ai("processing/problems", timeout=8, status="failed") or []:
                    row("Paperless-AI", "KI-Auswertung", _ts(p.get("updatedAt")), "fail", p.get("documentId"), p.get("title") or "",
                        str(p.get("reason") or "")[:400])
            except ValueError as err:
                warn.append(str(err))
        rows.sort(key=lambda r: -(r["t"] or 0))
        out["now"] = [r for r in rows if r["state"] == "run"]
        out["wait"] = sorted((r for r in rows if r["state"] == "wait"), key=lambda r: r["t"] or 0)
        out["done"] = [r for r in rows if r["state"] in ("ok", "fail")][:300]
        out["warn"] = warn
        return out

    def reread(self, body):
        """Dokumente neu einlesen: „ocr“ = Text neu erkennen (Paperless), „ai“ = Titel und Tags neu vergeben (Paperless-AI)."""
        ids = [int(i) for i in body.get("docs") or []]
        ids += [self._doc_at(p)["id"] for p in body.get("paths") or []]
        ids = list(dict.fromkeys(i for i in ids if i in self.docs))
        if not ids:
            raise ValueError("Bitte Dokumente auswählen")
        what = f"{len(ids)} Dokument{'e' if len(ids) != 1 else ''}"
        if body.get("mode") == "ai":
            r = self._ai("processing/documents", body={"ids": ids}) or {}
            n, no = r.get("queued") or 0, r.get("refused") or 0
            if not n:
                raise ValueError("Paperless-AI darf diese Dokumente nicht ändern" if no else "Schon in der Warteschlange von Paperless-AI")
            return {"ok": True, "msg": f"{n} Dokument{'e' if n != 1 else ''} in der Warteschlange von Paperless-AI" + (f", {no} abgelehnt" if no else "")}
        if body.get("mode") != "ocr":
            raise ValueError("Unbekannte Aktion")
        try:
            self._req("documents/reprocess/", body={"documents": ids})
        except ValueError as err:
            if getattr(err, "code", 0) not in (404, 405):
                raise
            self._req("documents/bulk_edit/", body={"documents": ids, "method": "reprocess", "parameters": {}})   # vor Paperless 3
        return {"ok": True, "msg": f"{what} in der Warteschlange von Paperless – der Text wird neu erkannt"}

    # ------------------------------------------------------------ Ablegen: an Paperless übergeben (Kopie)
    def _extra(self, path):
        """Was ein Dokument durch den Ablageort gleich mitbekommt: Tag, Korrespondent oder Dokumenttyp."""
        self.ensure_sync()
        parts = [p for p in (path or "").strip("/").split("/") if p]
        extra = []
        if parts and parts != [ALL]:
            by = GROUPS.get(parts[0])
            v = (self._group(by).get(parts[1]) or (None,))[0] if by and len(parts) == 2 else None
            table, field = {"tags": (self.tags, "tags"), "corr": (self.corr, "correspondent"),
                            "type": (self.types, "document_type")}.get(by, (None, None))
            i = next((k for k, x in (table or {}).items() if x["name"] == v), None) if v else None
            if i is None:
                raise ValueError("Bitte auf „Alle Dokumente“, einen Tag, einen Korrespondenten oder einen Dokumenttyp ziehen")
            extra.append((field, str(i)))
        return extra

    def _hand_over(self, f, extra):
        b = "rp" + secrets.token_hex(16)
        name = os.path.basename(f).replace('"', "'").replace("\r", " ").replace("\n", " ")
        with open(f, "rb") as fh:
            raw = fh.read()
        data = b"".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in extra)
        data += (f'--{b}\r\nContent-Disposition: form-data; name="document"; filename="{name}"\r\nContent-Type: '
                 f'{mimetypes.guess_type(f)[0] or "application/octet-stream"}\r\n\r\n').encode() + raw + f"\r\n--{b}--\r\n".encode()
        self._req("documents/post_document/", timeout=300, form=(data, f"multipart/form-data; boundary={b}"))

    def receive(self, path, name, offset, total, rfile, length, fresh=False):
        """Datei aus dem Browser in Stücken annehmen und als Ganzes an Paperless übergeben. Hier bleibt danach nichts liegen."""
        def skip():   # Inhalt abnehmen, sonst hängt er in der Verbindung
            left = length
            while left > 0:
                buf = rfile.read(min(left, 1 << 20))
                if not buf:
                    break
                left -= len(buf)
        try:
            if os.path.splitext(name)[1].lower() not in DOC_EXT:
                raise ValueError("Das kann Paperless nicht lesen (möglich sind PDF, Bilder, Office, Text und E-Mail)")
            if not 0 < total <= UPLOAD_MAX:
                raise ValueError("Die Datei ist leer" if not total else f"Die Datei ist zu groß (höchstens {UPLOAD_MAX >> 20} MB)")
            if length < 0 or offset < 0 or offset + length > total:
                raise ValueError("Ungültige Übertragung")
            extra = self._extra(path)
        except ValueError:
            skip()
            raise
        os.makedirs(INBOX_DIR, mode=0o700, exist_ok=True)
        for e in os.scandir(INBOX_DIR):   # abgebrochene Reste
            if time.time() - e.stat().st_mtime > 86400:
                shutil.rmtree(e.path, ignore_errors=True)
        folder = os.path.join(INBOX_DIR, hashlib.sha256(f"{path}\0{name}\0{total}".encode()).hexdigest()[:24])
        full = os.path.join(folder, name)
        if fresh and offset == 0:
            shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder, mode=0o700, exist_ok=True)
        have = os.path.getsize(full) if os.path.exists(full) else 0
        if offset != have:
            skip()
            return {"offset": have}
        with open(full, "ab") as fh:
            left = length
            while left > 0:
                buf = rfile.read(min(left, 1 << 20))
                if not buf:
                    break
                fh.write(buf)
                left -= len(buf)
        have = os.path.getsize(full)
        if have < total:
            return {"offset": have}
        try:
            self._hand_over(full, extra)
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        self.synced = 0
        return {"done": True, "name": name}

    def drop(self, path, sources, password=None):
        extra = self._extra(path)
        files, skipped = [], 0
        for it in sources:
            _, full, _ = self.app.fm.resolve(it.get("root"), it.get("path"))
            for f in [full] if os.path.isfile(full) else [os.path.join(dp, n) for dp, _d, ns in os.walk(full) for n in ns if not n.startswith(".")]:
                if os.path.splitext(f)[1].lower() in DOC_EXT and os.path.getsize(f) <= UPLOAD_MAX:
                    files.append(f)
                else:
                    skipped += 1
        if not files:
            raise ValueError("Keine passenden Dokumente dabei (PDF, Bilder, Office, Text, E-Mail)")
        if len(files) > 200:
            raise ValueError(f"Das sind {len(files)} Dokumente – bitte höchstens 200 auf einmal")
        n, notes = 0, []
        for f in files:
            try:
                self._hand_over(f, extra)
                n += 1
            except ValueError as err:
                notes.append(f"{os.path.basename(f)}: {err}")
        if not n:
            raise ValueError("Nichts übergeben – " + "; ".join(notes[:3]))
        self.synced = 0
        return {"ok": True, "lib": True, "moved": n, "skipped": skipped, "notes": notes,
                "msg": f"{n} an Paperless übergeben – der Stand steht im Scanverlauf"
                       + (f" · {skipped} nicht passende Datei{'en' if skipped != 1 else ''} ausgelassen" if skipped else "")}
