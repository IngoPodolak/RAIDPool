"""Diagnose-Datei für Fehlerberichte – ohne Passwörter, Token, Benutzer-, Datei- oder Ordnernamen."""
import collections
import json
import logging
import platform
import re
import time

LOG_BUFFER = collections.deque(maxlen=1500)

SECRET_KEYS = re.compile(r"(pass|token|secret|hash|key|cookie|cf_|login_user|contact|message|ip$|ips$|server_name|"
                         r"names$|email|ha_users|users?$|username|display)", re.I)
PATH_RE = re.compile(r"(/[^\s'\"<>|,;)]+)+")
NAME_KEYS = re.compile(r"^(name|path|share|title|note|label|model|serial|comment|mountpoint|folder|file|_file|"
                       r"link_name|own_url|ha_url|direct_host|base_url|base|url|location|pool|pool_name|pool_id|disk|device|uuid)$", re.I)


class BufferHandler(logging.Handler):
    def emit(self, record):
        try:
            LOG_BUFFER.append(self.format(record))
        except Exception:  # noqa: BLE001
            pass


def install_log_buffer():
    h = BufferHandler()
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.getLogger().addHandler(h)


def scrub_text(text):
    text = PATH_RE.sub("<pfad>", text)
    text = re.sub(r"\b\d{1,3}(\.\d{1,3}){3}\b", "<ip>", text)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "<e-mail>", text)
    text = re.sub(r"„[^“]{1,200}“", "„…“", text)          # Namen in deutschen Anführungszeichen
    text = re.sub(r"'[^']{1,200}'", "'…'", text)
    return text


def scrub(obj, key=""):
    """Rekursiv: Geheimnisse entfernen, Namen/Pfade durch Platzhalter ersetzen, Zahlen und Zustände behalten."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if SECRET_KEYS.search(str(k)) and not isinstance(v, (bool, int, float)):
                out[k] = "<entfernt>" if v else v
            elif NAME_KEYS.match(str(k)) and isinstance(v, str):
                out[k] = f"<{k}:{len(v)}>" if v else ""
            else:
                out[k] = scrub(v, k)
        return out
    if isinstance(obj, (list, tuple)):
        return [scrub(v, key) for v in obj[:200]]
    if isinstance(obj, str):
        return scrub_text(obj)[:500]
    return obj


def build(app, version):
    def safe(fn):
        try:
            return fn()
        except Exception as err:  # noqa: BLE001
            return {"fehler": str(err)}

    data = {
        "erstellt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "version": version,
        "python": platform.python_version(),
        "kernel": platform.release(),
        "arch": platform.machine(),
        "optionen": app.options,
        "pools": safe(lambda: [{
            "mounted": p.get("mounted"), "degraded": p.get("degraded"), "read_only": p.get("read_only"),
            "members": len(p.get("members") or []), "files": p.get("files"), "dup": p.get("dup"),
            "space": p.get("space"), "default_target": p.get("default_target"), "scan": p.get("scan"),
            "adopted_drivepool": p.get("adopted_drivepool"), "error": p.get("error"),
            "members_detail": [{"available": m.get("available"), "smart_state": m.get("smart_state"),
                                "usage": m.get("usage"), "fstype": m.get("fstype")} for m in p.get("members") or []],
        } for p in app.pool_states()]),
        "platten": safe(lambda: [{
            "transport": d.get("transport"), "size": d.get("size"), "rotational": d.get("rotational"),
            "system": d.get("system"), "network": d.get("network"),
            "partitions": [{"fstype": x.get("fstype"), "size": x.get("size"), "mounted": bool(x.get("mountpoint")),
                            "rw": x.get("rw"), "forced_ro": x.get("forced_ro")} for x in d.get("partitions") or []],
        } for d in app.disks.disks]),
        "duplizierung": safe(lambda: scrub(app.rep.status())),
        "gesundheit": safe(lambda: scrub(app.health.status())),
        "raid": safe(lambda: scrub(app.raid.status())),
        "smb": safe(lambda: {k: v for k, v in app.smb.status().items()
                             if k in ("running", "error", "enabled", "version")}),
        "mqtt": safe(lambda: scrub(app.mqtt.status())),
        "links": safe(lambda: {"enabled": app.links.cfg()["enabled"], "anzahl": len(app.links.links()),
                               "running": bool(app.links.server), "base": app.links.cfg()["base"],
                               "direct": app.links.cfg()["direct"], "p2p": app.links.cfg()["p2p"]}),
        "integration": safe(lambda: scrub(app.ha.integration_status())),
        "protokoll": [scrub_text(line) for line in list(LOG_BUFFER)[-800:]],
    }
    return json.dumps(data, ensure_ascii=False, indent=1, default=str)
