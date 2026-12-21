"""Download-Eingang: lokale KI (Ollama) für das, was die festen Regeln nicht sicher einordnen.

Die KI bekommt nur Name, Dateiliste, Größen und Laufzeit – keine Inhalte – und läuft auf einem eigenen Rechner im
Heimnetz (Ollama), nichts geht ins Internet. Ihre Antwort wird geprüft (passt sie zu den Dateien?), erst dann wird der
Vorschlag geändert; sonst bleibt er, wie die Regeln ihn erstellt haben."""
import json
import logging
import os
import queue
import threading
import time
import urllib.request

from .fileman import kind_of

log = logging.getLogger("nas")

KINDS = {"film": "movie", "serie": "series", "musik": "music", "dokument": "doc", "bilder": "image", "3d": "model",
         "xxx": "xxx", "rest": "rest"}
PROMPT = """Du sortierst Downloads auf einem privaten Heimserver. Ordne EINEN Eintrag einer Art zu.
Arten:
- film: ein Spielfilm (ein Video, mindestens 45 Minuten, oft Release-Name mit Jahr)
- serie: Folge(n) einer TV-Serie (Staffel/Folge erkennbar)
- musik: Musikalbum oder Musikstücke
- dokument: Dokumente, Programme, Installer, Firmware, Konfigurations- oder Projektdateien
- bilder: Fotos/Videos von Kamera oder Handy
- 3d: 3D-Druck- oder CAD-Dateien
- xxx: Erwachseneninhalte (Pornografie)
- rest: alles andere oder wenn du unsicher bist (z. B. Sammelordner mit gemischtem Inhalt, Clips, Werbung, Mixe)
Antworte NUR mit JSON:
{"art": "...", "titel": "Filmtitel ohne Jahr oder null", "jahr": Zahl oder null, "serie": "Serienname oder null",
 "staffel": Zahl oder null, "folge": Zahl oder null, "folgentitel": "oder null", "interpret": "oder null",
 "album": "oder null", "sicherheit": Zahl von 0 bis 1, "grund": "ein kurzer Satz"}
Erfinde nichts: Titel, Jahr, Interpret usw. nur, wenn sie im Namen stehen oder du sie sicher kennst."""


def describe(name, files, durations):
    lines = [f"Eintrag: {name}", f"Dateien ({len(files)}):"]
    files = sorted(files, key=lambda x: -x[1])   # die größten zuerst – kurz halten, die KI läuft auf der CPU
    for r, size in files[:20]:
        d = durations.get(r)
        lines.append(f"- {r} ({size / 1e6:.0f} MB{f', {d / 60:.0f} min' if d else ''})")
    if len(files) > 20:
        lines.append(f"- … und {len(files) - 20} weitere")
    return "\n".join(lines)


class InboxAI:
    def __init__(self, inbox):
        self.inbox = inbox
        self.q = queue.Queue()
        self.queued = set()
        self.current = None
        self.done = 0
        self.last_error = None
        self.pulling = None
        self.tries = {}
        threading.Thread(target=self._worker, daemon=True, name="inbox-ai").start()

    # ------------------------------------------------------------ Ollama
    def _cfg(self):
        c = self.inbox.cfg()
        return (c.get("ai_url") or "").rstrip("/"), c.get("ai_model") or "qwen2.5:3b"

    def _call(self, path, body=None, timeout=240):
        url, _m = self._cfg()
        if not url:
            raise ValueError("Keine Adresse für die KI eingetragen")
        if "://" not in url:
            url = "http://" + url
        if url.count(":") < 2:
            url += ":11434"
        req = urllib.request.Request(url + path, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json"}, method="POST" if body is not None else "GET")
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
            return json.loads(r.read() or b"{}")

    def status(self):
        url, model = self._cfg()
        out = {"url": url, "model": model, "queue": len(self.queued), "current": self.current, "done": self.done,
               "error": self.last_error, "pulling": self.pulling}
        if url:
            try:
                tags = self._call("/api/tags", timeout=4)
                names = [m.get("name") for m in tags.get("models") or []]
                out.update(ok=True, models=names, has_model=any(n == model or n.split(":")[0] == model or n == model + ":latest" for n in names))
            except Exception as err:  # noqa: BLE001
                out.update(ok=False, error=f"Ollama nicht erreichbar: {err}")
        return out

    def pull(self):
        _u, model = self._cfg()
        if self.pulling:
            return {"ok": True, "pulling": self.pulling}

        def go():
            self.pulling = model
            try:
                self._call("/api/pull", {"model": model, "stream": False}, timeout=6 * 3600)
                self.last_error = None
            except Exception as err:  # noqa: BLE001
                self.last_error = f"Modell laden: {err}"
            finally:
                self.pulling = None
        self.tries = {}
        threading.Thread(target=go, daemon=True).start()
        return {"ok": True, "pulling": model}

    # ------------------------------------------------------------ Warteschlange
    def enqueue(self, pid):
        if pid not in self.queued:
            self.queued.add(pid)
            self.q.put(pid)

    def _worker(self):
        while True:
            pid = self.q.get()
            try:
                if self.inbox.cfg().get("ai"):
                    self.current = (self.inbox.state["pending"].get(pid) or {}).get("name")
                    self.ask(pid)
            except Exception as err:  # noqa: BLE001
                self.last_error = str(err)
                log.info("Download-Eingang/KI: %s", err)
                n = self.tries[pid] = self.tries.get(pid, 0) + 1
                time.sleep(20)   # Ollama aus? nicht im Sekundentakt weiterprobieren
                if n < 3:        # später noch einmal versuchen statt fallen lassen
                    self.q.put(pid)
                    self.current = None
                    continue
            self.tries.pop(pid, None)
            self.queued.discard(pid)
            self.current = None

    # ------------------------------------------------------------ Fragen und prüfen
    def ask(self, pid):
        inbox = self.inbox
        p = inbox.state["pending"].get(pid)
        if not p or p.get("forced") or p.get("title_override") or p.get("ai"):
            return   # schon von Hand entschieden
        c = inbox.cfg()
        root = inbox._root(c["pool"])
        full = os.path.join(root, p["src"])
        files = inbox._files(full)
        sized = []
        for r, f in files:
            try:
                sized.append((r, os.lstat(f).st_size))
            except OSError:
                pass
        durations = {}
        from .inbox import ffprobe  # noqa: PLC0415
        for r, f in sorted(files, key=lambda x: -dict(sized).get(x[0], 0))[:3]:
            if kind_of(r) in ("video", "audio"):
                durations[r] = ffprobe(f).get("duration") or 0
        _u, model = self._cfg()
        res = self._call("/api/chat", {"model": model, "stream": False, "format": "json",
                                       "keep_alive": "30m",
                                       "options": {"temperature": 0, "num_ctx": 2048, "num_predict": 200},
                                       "messages": [{"role": "system", "content": PROMPT},
                                                    {"role": "user", "content": describe(p["name"], sized, durations)}]},
                         timeout=900)   # ohne Grafikkarte kann eine Antwort dauern; abgebrochene Anfragen liefen sonst weiter
        try:
            a = json.loads((res.get("message") or {}).get("content") or "{}")
        except ValueError:
            a = {}
        self.done += 1
        self.last_error = None
        kind = KINDS.get(str(a.get("art") or "").strip().lower())
        conf = float(a.get("sicherheit") or 0)
        note = (a.get("grund") or "").strip()[:200]
        verdict = self._check(kind, conf, a, files, durations, p, c)
        with inbox.lock:
            cur = inbox.state["pending"].get(pid)
            if not cur:
                return
            if not verdict:
                cur["ai"] = {"kind": kind, "conf": conf, "note": note, "used": False}
                inbox._save()
                return
        title = verdict
        new = inbox.plan(c, root, p["name"], force=kind, title=title if title is not True else None)
        new.update(id=pid, ai={"kind": kind, "conf": conf, "note": note, "used": True})
        with inbox.lock:
            if pid in inbox.state["pending"]:
                inbox.state["pending"][pid] = new
                inbox._save()
        if c.get("auto"):
            inbox.apply([pid])

    def _check(self, kind, conf, a, files, durations, p, c):
        """Passt die Antwort zu den Dateien? → Titel für die Neuplanung (oder True), sonst None."""
        if not kind or kind == "rest" or conf < 0.7:
            return None
        kinds = [kind_of(r) for r, _f in files]
        vids = kinds.count("video")
        if kind == "movie":
            d = max(durations.values() or [0])
            if not vids or vids > 3 or (d and d < 45 * 60) or not a.get("titel"):
                return None
            return f"{a['titel']} ({int(a['jahr'])})" if a.get("jahr") else str(a["titel"])
        if kind == "series":
            from .inbox import parse_episode  # noqa: PLC0415
            if not vids or not a.get("serie"):
                return None
            if not all(parse_episode(os.path.basename(r)) for r, _f in files if kind_of(r) == "video"):
                return None   # Folgennummern müssen in den Dateinamen stehen – raten lassen wir die KI nicht
            return str(a["serie"])
        if kind == "music":
            if not kinds.count("audio"):
                return None
            if a.get("interpret") and a.get("album"):
                return f"{a['interpret']} - {a['album']}"
            return True
        if kind == "image":
            from .inbox import Inbox  # noqa: PLC0415
            return True if Inbox._camera(p["name"], files) else None   # Bilder nur von Kamera/Handy
        if kind == "xxx":
            return True if (vids or kinds.count("image")) and conf >= 0.8 else None
        if kind in ("doc", "model"):
            return True if not vids and not kinds.count("audio") else None
        return None
