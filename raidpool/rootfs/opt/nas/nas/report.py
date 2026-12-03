"""Wöchentlicher Bericht: Plattenzustand, Speicherplatz, Duplizierung, Prüfungen, Sicherungen – als Push,
E-Mail (über einen Benachrichtigungsdienst von Home Assistant) oder als Meldung in Home Assistant."""
import datetime as dt
import logging
import time

log = logging.getLogger("nas")

DEFAULTS = {"enabled": False, "weekday": 0, "time": "08:00", "targets": [], "persistent": True, "only_problems": False}


def _gb(b):
    if b is None:
        return "–"
    for unit, f in (("TB", 1e12), ("GB", 1e9), ("MB", 1e6)):
        if b >= f:
            return f"{b / f:.1f} {unit}".replace(".", ",")
    return f"{int(b)} B"


class Report:
    def __init__(self, app):
        self.app = app
        self.settings = app.settings
        self.last = None

    def cfg(self):
        c = dict(DEFAULTS)
        c.update(self.settings.data.get("report") or {})
        return c

    def set_cfg(self, body):
        with self.settings.lock:
            cur = self.settings.data.setdefault("report", {})
            for k in DEFAULTS:
                if k in body:
                    cur[k] = body[k]
            cur["weekday"] = int(cur.get("weekday", 0)) % 7
            cur["targets"] = [str(t) for t in cur.get("targets") or [] if str(t).replace("_", "").isalnum()]
            self.settings.save()
        return self.status()

    def targets(self):
        """Alle notify-Dienste in HA (Handy-Apps, E-Mail, Telegram …)."""
        try:
            from .health import ha_call  # noqa: PLC0415
            for d in ha_call("GET", "services") or []:
                if d.get("domain") == "notify":
                    return sorted(s for s in (d.get("services") or {})
                                  if s not in ("notify", "persistent_notification", "send_message"))
        except Exception:  # noqa: BLE001
            pass
        return []

    # ------------------------------------------------------------ Inhalt
    def build(self):
        app = self.app
        problems, lines = [], []
        week = time.time() - 7 * 86400
        # Pools
        for st in app.pool_states():
            sp = st.get("space") or {}
            total, free = sp.get("total") or 0, sp.get("free") or 0
            pct = round(100 * (total - free) / total) if total else 0
            line = f"🗄️ {st['name']}: {pct} % belegt, {_gb(free)} frei"
            stats = st.get("dup") or {}
            if stats.get("under"):
                line += f", {stats['under']} Dateien unter Soll-Duplizierung"
                problems.append(f"{st['name']}: {stats['under']} Dateien unter Soll")
            if stats.get("inconsistent"):
                problems.append(f"{st['name']}: {stats['inconsistent']} Dateien mit abweichenden Kopien")
            if pct >= 90:
                problems.append(f"{st['name']} ist zu {pct} % voll")
            missing = [m for m in st.get("members", []) if not m.get("available", True)]
            if missing:
                problems.append(f"{st['name']}: {len(missing)} Platte(n) fehlen")
            lines.append(line)
        # Platten
        temps = []
        for d in app.disks.disks:
            if d.get("network") or d.get("raid"):
                continue
            s = app.smart.get(d["path"]) or {}
            if s.get("temperature") is not None:
                temps.append(s["temperature"])
            if s.get("state") in ("warnung", "fehler"):
                problems.append(f"Platte {d.get('model') or d['path']}: " + "; ".join(s.get("warnings") or [s["state"]]))
        disk_count = len([d for d in app.disks.disks if not d.get("network") and not d.get("raid")])
        lines.append(f"💽 {disk_count} Platten" + (f", Temperatur {min(temps)}–{max(temps)} °C" if temps else ""))
        # Integrität
        try:
            ig = app.scrub.status()
            if ig["config"]["enabled"]:
                pct = round(100 * ig["checked"] / ig["total"]) if ig["total"] else 100
                rep = sum(r["repaired"] for r in ig["runs"] if (r["started"] or 0) > week)
                lines.append(f"🛡️ Integrität: {pct} % geprüft" + (f", {rep} Kopien repariert" if rep else ""))
                if ig["problems"]:
                    problems.append(f"Integritätsprüfung: {len(ig['problems'])} offene Probleme")
        except Exception:  # noqa: BLE001
            pass
        # Sicherungen
        try:
            for j in app.backup.jobs():
                if not j.get("enabled"):
                    continue
                last = j.get("last") or {}
                ok_runs = [h for h in j.get("history", []) if h.get("kind") == "backup" and h.get("ok")]
                newest = ok_runs[0]["t"] if ok_runs else None
                when = dt.datetime.fromtimestamp(newest).strftime("%d.%m. %H:%M") if newest else "noch nie"
                lines.append(f"💾 Sicherung {j['name']}: zuletzt erfolgreich {when}")
                if last and not last.get("ok"):
                    problems.append(f"Sicherung {j['name']} fehlgeschlagen: {last.get('error')}")
                elif not newest or newest < week:
                    problems.append(f"Sicherung {j['name']}: seit über einer Woche nicht erfolgreich")
        except Exception:  # noqa: BLE001
            pass
        # Ereignisse der Woche
        ev = [e for e in list(app.health.events) if e["t"] > week and e.get("level") != "info"]
        if ev:
            lines.append(f"⚠️ {len(ev)} Meldungen in dieser Woche")
        return problems, lines

    def text(self):
        problems, lines = self.build()
        head = "✅ Alles in Ordnung." if not problems else "❗ Bitte ansehen:\n" + "\n".join(f"• {p}" for p in problems)
        return problems, head + "\n\n" + "\n".join(lines)

    def send(self, force=False):
        c = self.cfg()
        problems, msg = self.text()
        if c["only_problems"] and not problems and not force:
            self.last = {"t": int(time.time()), "skipped": True}
            return {"ok": True, "skipped": True, "message": msg}
        from .i18n import tr  # noqa: PLC0415
        title = tr("RAIDPool – Wochenbericht") + (" ❗" if problems else "")
        msg = tr(msg)
        from .health import ha_call  # noqa: PLC0415
        errors = []
        for t in c["targets"]:
            try:
                ha_call("POST", f"services/notify/{t}", {"title": title, "message": msg})
            except Exception as err:  # noqa: BLE001
                errors.append(f"{t}: {err}")
        if c["persistent"]:
            try:
                ha_call("POST", "services/persistent_notification/create",
                        {"title": title, "message": msg, "notification_id": "raidpool_report"})
            except Exception as err:  # noqa: BLE001
                errors.append(str(err))
        self.last = {"t": int(time.time()), "problems": len(problems), "errors": errors}
        return {"ok": not errors, "errors": errors, "message": msg}

    def loop(self, stop):
        last_day = None
        while not stop.wait(30):
            c = self.cfg()
            if not c["enabled"]:
                continue
            now = dt.datetime.now()
            day = now.strftime("%Y-%m-%d")
            if now.weekday() == c["weekday"] and now.strftime("%H:%M") == c["time"] and last_day != day:
                last_day = day
                try:
                    self.send()
                except Exception:  # noqa: BLE001
                    log.exception("Wochenbericht")

    def status(self):
        from .i18n import tr  # noqa: PLC0415
        return {"config": self.cfg(), "targets": self.targets(), "last": self.last, "preview": tr(self.text()[1])}
