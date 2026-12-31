"""Zugänge zu Google, Dawarich und den Kartendiensten im Konto von Home Assistant ablegen. Nach einer Neuinstallation und auf jedem weiteren
Gerät sind sie mit der Anmeldung wieder da. Passwörter von Home Assistant gehören nicht dazu.
Verglichen wird mit dem Stand des letzten Abgleichs: So zählt auch ein Abmelden als Änderung und kommt nicht wieder zurück."""
import asyncio
import hashlib
import json
import logging
import time

log = logging.getLogger("start")
KEY = "raidpool_start_zugaenge"
GOOGLE = ("refresh", "name", "mail", "people")
CARD = ("url", "tomtom", "google", "arcgis")
WAYS = ("/x/tube", "/x/google/back", "/x/karte/dienste", "/x/karte/dawarich")


def mark(v):
    return hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest() if v else ""


def merge(here, there, base):
    """Ergebnis je Eintrag. Wurde nur eine Seite geändert, gilt sie; sonst der Eintrag, der noch da ist, im Zweifel der im Konto."""
    out = {}
    for k in here.keys() | there.keys():
        a, b, old = here.get(k), there.get(k), base.get(k, "")
        out[k] = b if mark(a) == old else a if mark(b) == old else b or a
    return {k: v for k, v in out.items() if v}


class Tresor:
    def __init__(self, app):
        self.app, self.locks = app, {}

    def here(self, u, boss):
        t, k = self.app.tube.setup(), self.app.karte
        d = {}
        if u.get("refresh"):
            d["google"] = {x: u[x] for x in GOOGLE if u.get(x)}
        if key := k.read(u["k"] + ".json").get("key"):
            d["dawarich"] = key
        if boss:   # gelten für alle Benutzer, eintragen kann sie nur ein Administrator
            c = k.read("app.json")
            if t.get("id"):
                d["google_app"] = {"id": t["id"], "secret": t.get("secret", "")}
            if t.get("key"):
                d["youtube"] = t["key"]
            for x in CARD:
                if c.get(x):
                    d["karte_" + x] = {"v": c[x], "tt": c.get("tt", 1)} if x == "tomtom" else c[x]
        return d

    def apply(self, u, boss, d):
        tube, karte = self.app.tube, self.app.karte
        for x in (*GOOGLE, "access", "until", "addr", "labels"):
            u.pop(x, None)
        u.update(d.get("google", {}))
        tube.keep(u)
        self.app.mail.books.pop(u["k"], None)
        karte.write(u["k"] + ".json", {"key": d["dawarich"]} if d.get("dawarich") else {})
        if not boss:
            return
        a = {k: v for k, v in tube.setup().items() if k not in ("id", "secret", "key")}
        tube.write("app.json", {**a, **d.get("google_app", {}), **({"key": d["youtube"]} if d.get("youtube") else {})})
        c = {k: v for k, v in karte.read("app.json").items() if k not in (*CARD, "tt")}
        for x in CARD:
            if v := d.get("karte_" + x):
                c.update({"tomtom": v["v"], "tt": v["tt"]} if x == "tomtom" else {x: v})
        karte.write("app.json", c)

    async def sync(self, s):
        if not self.app.o.get("keep", True):
            return
        u = await self.app.tube.user(s)
        async with self.locks.setdefault(u["k"], asyncio.Lock()):
            boss, name = s["boss"], "stand-" + u["k"] + ".json"
            got = await self.app.ask(s, {"type": "frontend/get_user_data", "key": KEY})
            there = ((got or {}).get("value") or {}).get("d") or {}
            here, base = self.here(u, boss), self.app.karte.read(name)
            rest = {} if boss else {k: v for k, v in there.items() if k not in ("google", "dawarich")}
            new = merge(here, {k: v for k, v in there.items() if k not in rest}, base)
            if new != here:
                self.apply(u, boss, new)
            if {**rest, **new} != there:
                await self.app.ask(s, {"type": "frontend/set_user_data", "key": KEY, "value": {"d": {**rest, **new}}})
            marks = {k: mark(v) for k, v in new.items()}
            if marks != base:
                self.app.karte.write(name, marks)
            s["tresor"] = time.time()

    async def quiet(self, s):
        try:
            await self.sync(s)
        except Exception as e:   # ohne Verbindung bleibt alles, wie es ist. Der nächste Aufruf versucht es wieder
            s["tresor"] = time.time() - 540
            log.warning("Zugänge im Konto: %s", str(e) or type(e).__name__)

    async def meet(self, s):
        """Beim Öffnen der Startseite. Beim ersten Mal kurz warten, damit alle Bereiche ihre Zugänge schon vorfinden."""
        if time.time() - s.get("tresor", 0) < 600:
            return
        first = "tresor" not in s
        s["tresor"] = time.time()
        job = asyncio.ensure_future(self.quiet(s))
        self.job = job   # sonst räumt Python ihn unterwegs weg
        if first:
            await asyncio.wait({job}, timeout=4)

    def changed(self, request):
        if request.path in WAYS and (request.method == "POST" or request.path.endswith("back")):
            if s := self.app.sessions.get(request.cookies.get(self.app.cookie)):
                self.job = asyncio.ensure_future(self.quiet(s))
