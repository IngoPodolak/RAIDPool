"""Plex-Konten der Benutzer: Jeder HA-Benutzer wird einmal mit einem Plex-Konto verbunden und sieht dann nur, was dieses Konto sieht.

Drei Wege: Anmeldung bei plex.tv in einem eigenen Fenster (das Passwort sieht nur Plex), das Konto des Servers (nur
Administratoren) oder ein Profil aus Plex Home, das ein Administrator zuordnet. Gespeichert wird nur der Zugang zu diesem
einen Server, in einer eigenen Datei und nie an die Oberfläche gegeben."""
import json
import os
import re
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET

from . import config

TV = os.environ.get("RAIDPOOL_PLEX_TV", "https://plex.tv") if config.DEV else "https://plex.tv"
FILE = config.DATA_DIR + "/plex_users.json"
PIN_TTL = 900


class NotLinked(ValueError):
    pass


class PlexUsers:
    def __init__(self, lib, file=None):
        self.lib, self.file, self.lock, self.pins = lib, file or FILE, threading.RLock(), {}
        try:
            with open(self.file, encoding="utf-8") as fh:
                self.data = json.load(fh)
        except FileNotFoundError:
            self.data = {}
        self.data.setdefault("client", "raidpool-" + os.urandom(12).hex())
        self.data.setdefault("users", {})

    def _save(self):
        tmp = self.file + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh)
        os.replace(tmp, self.file)

    # ------------------------------------------------------------ Wer bin ich
    @staticmethod
    def me():
        from .fileman import REQ  # noqa: PLC0415
        return getattr(REQ, "user", None)

    def admin(self):
        return self.lib.app.fm.is_admin() is not False

    def entry(self, uid=None):
        return self.data["users"].get(uid or self.me() or "")

    def token(self):
        """Zugang für die laufende Anfrage. None = Konto des Servers. Ohne Verknüpfung bekommt nur ein Administrator dieses Konto."""
        e = self.entry()
        if e:
            return None if e.get("own") else e["token"]
        if self.admin():
            return None
        raise NotLinked("Verbinde zuerst dein Plex-Konto, öffne dazu „Medien“")

    # ------------------------------------------------------------ plex.tv
    def _tv(self, path, method="GET", token=None, body=None, xml=False, **p):
        head = {"Accept": "application/xml" if xml else "application/json", "X-Plex-Client-Identifier": self.data["client"], "X-Plex-Product": "RAIDPool",
                "X-Plex-Device-Name": "RAIDPool"}
        if token:
            head["X-Plex-Token"] = token
        try:
            b, _ = self.lib._http(TV + path + ("?" + urllib.parse.urlencode(p) if p else ""), head, timeout=20, raw=True, method=method, body=body)  # noqa: SLF001
        except ValueError as err:
            code = re.search(r"Fehler (\d+)", str(err))
            raise ValueError(f"plex.tv lehnt die Anfrage ab (Fehler {code[1]})" if code else "plex.tv ist gerade nicht erreichbar") from None
        try:
            return ET.fromstring(b) if xml else json.loads(b)
        except (ET.ParseError, ValueError):
            raise ValueError("plex.tv hat unerwartet geantwortet") from None

    def _machine(self):
        return ((self.lib._get("/identity", timeout=10) or {}).get("MediaContainer") or {}).get("machineIdentifier") or ""  # noqa: SLF001

    def _access(self, token):
        """Zugang dieses Kontos zu genau unserem Server: (Schlüssel, Besitzer)."""
        mid = self._machine()
        r = next((r for r in self._tv("/api/v2/resources", token=token, includeHttps=1) if mid and r.get("clientIdentifier") == mid), None)
        if not r or not r.get("accessToken"):
            raise ValueError("Dieses Plex-Konto hat keinen Zugriff auf deinen Plex-Server. Gib ihm zuerst in Plex die Mediatheken frei.")
        return r["accessToken"], bool(r.get("owned"))

    def _keep(self, uid, token):
        acc, own = self._access(token)
        u = self._tv("/api/v2/user", token=token)
        name = str(u.get("title") or u.get("friendlyName") or u.get("username") or "Plex")[:80]
        self._put(uid, {"own": True, "name": name} if own else {"token": acc, "name": name})
        return {"ok": True, "name": name}

    def _put(self, uid, e):
        with self.lock:
            if e:
                self.data["users"][uid] = {**e, "since": int(time.time())}
            else:
                self.data["users"].pop(uid, None)
            self._save()
        self.lib.view.forget()

    def _uid(self):
        uid = self.me()
        if not uid:
            raise ValueError("Öffne die Seite über Home Assistant, damit klar ist, wer du bist")
        return uid

    # ------------------------------------------------------------ Abfragen und Aktionen
    def state(self):
        e, uid = self.entry(), self.me()
        return {"linked": bool(e), "name": (e or {}).get("name") or "", "own": bool((e or {}).get("own")), "admin": self.lib.app.fm.is_admin() is True, "known": bool(uid)}

    def people(self):
        """Für Administratoren: alle HA-Benutzer mit ihrer Zuordnung und die Profile aus Plex Home."""
        from .smb import ha_users  # noqa: PLC0415
        out = {"users": [{"id": u["id"], "name": u["name"], "plex": (self.data["users"].get(u["id"]) or {}).get("name") or ""} for u in ha_users()], "home": [], "error": ""}
        try:
            out["home"] = [{k: h[k] for k in ("id", "name", "pin", "own")} for h in self._home()]
        except ValueError as err:
            out["error"] = str(err)
        return out

    def _home(self):
        r = self._tv("/api/home/users", token=self.lib.cfg().get("token"), xml=True)
        return [{"id": u.get("id"), "name": u.get("title") or u.get("username") or "Profil", "pin": u.get("protected") == "1", "own": u.get("admin") == "1"}
                for u in r.iter("User") if re.fullmatch(r"\d{1,15}", u.get("id") or "")]

    def act(self, b):
        do = b.get("do")
        if do == "start":
            uid = self._uid()
            r = self._tv("/api/v2/pins", "POST", body=b"", strong="true")
            if not str(r.get("id") or "").isdigit() or not r.get("code"):
                raise ValueError("plex.tv hat unerwartet geantwortet")
            self.pins[uid] = (int(r["id"]), time.time())
            return {"url": "https://app.plex.tv/auth#?" + urllib.parse.urlencode({"clientID": self.data["client"], "code": r["code"], "context[device][product]": "RAIDPool"})}
        if do == "poll":
            uid = self._uid()
            pin = self.pins.get(uid)
            if not pin or time.time() - pin[1] > PIN_TTL:
                self.pins.pop(uid, None)
                raise ValueError("Die Anmeldung ist abgelaufen. Starte sie noch einmal.")
            t = self._tv(f"/api/v2/pins/{pin[0]}").get("authToken")
            if not t:
                return {"wait": True}
            self.pins.pop(uid, None)
            return self._keep(uid, t)
        if do == "leave":
            self._put(self._uid(), None)
            return {"ok": True}
        if self.lib.app.fm.is_admin() is not True:
            raise ValueError("Nur für Administratoren")
        if do == "own":
            self._put(self._uid(), {"own": True, "name": "Konto des Servers"})
            return {"ok": True}
        if do == "assign":
            from .smb import ha_users  # noqa: PLC0415
            uid = str(b.get("user") or "")
            if uid not in {u["id"] for u in ha_users()}:
                raise ValueError("Diesen Benutzer gibt es nicht")
            if not b.get("home"):
                self._put(uid, None)
                return {"ok": True}
            h = next((h for h in self._home() if h["id"] == str(b["home"])), None)
            if not h:
                raise ValueError("Dieses Profil gibt es nicht")
            if h["own"]:
                self._put(uid, {"own": True, "name": h["name"]})
                return {"ok": True, "name": h["name"]}
            pin = str(b.get("pin") or "")
            if h["pin"] and not re.fullmatch(r"\d{4}", pin):
                raise ValueError(f"„{h['name']}“ ist mit einer PIN geschützt. Gib die vier Ziffern ein.")
            r = self._tv(f"/api/home/users/{h['id']}/switch", "POST", token=self.lib.cfg().get("token"), body=b"", xml=True, **({"pin": pin} if h["pin"] else {}))
            t = r.get("authenticationToken") or r.get("authToken")
            if not t:
                raise ValueError("Plex hat das Profil nicht freigegeben")
            acc, own = self._access(t)
            if own:   # nie versehentlich alles freigeben
                raise ValueError("Plex hat statt des Profils das Konto des Servers geliefert")
            self._put(uid, {"token": acc, "name": h["name"]})
            return {"ok": True, "name": h["name"]}
        raise ValueError("Unbekannte Aktion")
