"""Dateimanager: Textdateien lesen/bearbeiten (mit Versionsverlauf), Syntaxprüfung, in Dateien suchen,
Archive packen/entpacken und Home-Assistant-Aktionen (Konfiguration prüfen, neu laden, neu starten)."""
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import tarfile
import time
import zipfile

from . import config

log = logging.getLogger("nas")

MAX_EDIT = 5 << 20
HIST_DIR = config.DATA_DIR + "/edit-history"
HIST_KEEP = 30
SKIP_GREP = {".git", "__pycache__", "node_modules", "deps", ".nas-recycle", ".raidpool-versions", "tts", ".cache"}
TEXT_EXT = {".yaml", ".yml", ".json", ".txt", ".md", ".py", ".js", ".mjs", ".ts", ".css", ".scss", ".html", ".htm",
            ".xml", ".svg", ".sh", ".bash", ".conf", ".cfg", ".ini", ".toml", ".env", ".log", ".csv", ".jinja", ".j2",
            ".service", ".properties", ".sql", ".lua", ".php", ".rb", ".go", ".rs", ".c", ".h", ".cpp", ".java", ".kt",
            ".bat", ".ps1", ".vue", ".jsx", ".tsx", ".gitignore", ".dockerignore", ".yamllint", ""}


def _is_binary(data):
    return b"\x00" in data[:8192]


class Editor:
    def __init__(self, app):
        self.app = app
        self.fm = app.fm
        self._ent = (0, [])
        self._svc = (0, [])

    # ------------------------------------------------------------ Lesen / Schreiben
    def read(self, root, path):
        _, full, rel = self.fm.resolve(root, path)
        if os.path.isdir(full):
            raise ValueError("Das ist ein Ordner")
        st = os.stat(full)
        if st.st_size > MAX_EDIT:
            raise ValueError(f"Datei ist zu groß zum Bearbeiten (über {MAX_EDIT >> 20} MB)")
        with open(full, "rb") as fh:
            data = fh.read()
        if _is_binary(data):
            return {"binary": True, "size": st.st_size}
        try:
            text, enc = data.decode("utf-8"), "utf-8"
        except UnicodeDecodeError:
            text, enc = data.decode("latin-1"), "latin-1"
        if text.startswith("﻿"):
            text, enc = text[1:], "utf-8-sig"
        eol = "\r\n" if "\r\n" in text[:20000] else "\n"
        return {"root": root, "path": rel, "text": text.replace("\r\n", "\n"), "encoding": enc, "eol": eol,
                "mtime": st.st_mtime_ns, "size": st.st_size, "writable": self.fm._writable(root) and os.access(full, os.W_OK)}  # noqa: SLF001

    def _hist_dir(self, root, rel):
        return os.path.join(HIST_DIR, hashlib.sha1(f"{root}|{rel}".encode()).hexdigest()[:16])

    def _save_history(self, root, rel, full):
        d = self._hist_dir(root, rel)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "meta.json"), "w", encoding="utf-8") as fh:
            json.dump({"root": root, "path": rel}, fh)
        shutil.copy2(full, os.path.join(d, time.strftime("%Y%m%d-%H%M%S") + f"-{int(time.time() * 1000) % 1000:03d}.txt"))
        old = sorted(x for x in os.listdir(d) if x.endswith(".txt"))
        for x in old[:-HIST_KEEP]:
            try:
                os.remove(os.path.join(d, x))
            except OSError:
                pass

    def write(self, body):
        root, path = body.get("root"), body.get("path")
        text = body.get("text")
        if not isinstance(text, str):
            raise ValueError("Kein Text")
        self.fm._need_write(root)  # noqa: SLF001
        _, full, rel = self.fm.resolve(root, path, must_exist=False)
        exists = os.path.exists(full)
        if exists and os.path.isdir(full):
            raise ValueError("Das ist ein Ordner")
        if exists and body.get("mtime") and not body.get("force"):
            cur = os.stat(full).st_mtime_ns
            if int(body["mtime"]) != cur:
                return {"conflict": True, "mtime": cur}
        enc = body.get("encoding") or "utf-8"
        eol = body.get("eol") or "\n"
        data = text.replace("\r\n", "\n")
        if eol == "\r\n":
            data = data.replace("\n", "\r\n")
        raw = data.encode("utf-8-sig" if enc == "utf-8-sig" else ("latin-1" if enc == "latin-1" else "utf-8"), "replace")
        if exists:
            try:
                self._save_history(root, rel, full)
            except OSError as err:
                log.warning("Editor: Verlauf nicht gespeichert: %s", err)
        tmp = full + f".nas-tmp-edit-{os.getpid()}"
        with open(tmp, "wb") as fh:
            fh.write(raw)
        if exists:
            try:
                st = os.stat(full)
                os.chmod(tmp, st.st_mode & 0o7777)
                os.chown(tmp, st.st_uid, st.st_gid)
            except OSError:
                pass
        os.replace(tmp, full)
        self.fm._notify("write", full)  # noqa: SLF001
        return {"ok": True, "mtime": os.stat(full).st_mtime_ns, "size": len(raw)}

    def history(self, root, path):
        _, _, rel = self.fm.resolve(root, path, must_exist=False)
        d = self._hist_dir(root, rel)
        if not os.path.isdir(d):
            return {"versions": []}
        out = []
        for x in sorted((x for x in os.listdir(d) if x.endswith(".txt")), reverse=True):
            st = os.stat(os.path.join(d, x))
            out.append({"id": x, "t": int(st.st_mtime), "size": st.st_size})
        return {"versions": out}

    def history_get(self, root, path, vid):
        _, _, rel = self.fm.resolve(root, path, must_exist=False)
        if not re.fullmatch(r"[\d-]+\.txt", vid or ""):
            raise ValueError("Ungültige Version")
        p = os.path.join(self._hist_dir(root, rel), vid)
        with open(p, "rb") as fh:
            data = fh.read()
        try:
            return {"text": data.decode("utf-8-sig").replace("\r\n", "\n")}
        except UnicodeDecodeError:
            return {"text": data.decode("latin-1").replace("\r\n", "\n")}

    def newfile(self, root, path, name):
        self.fm._need_write(root)  # noqa: SLF001
        name = self.fm._clean_name(name)  # noqa: SLF001
        _, full, _ = self.fm.resolve(root, path)
        target = os.path.join(full, name)
        if os.path.exists(target):
            raise ValueError("Gibt es schon")
        open(target, "x", encoding="utf-8").close()
        self.fm._notify("write", target)  # noqa: SLF001
        return {"ok": True, "name": name}

    # ------------------------------------------------------------ Prüfen
    def check(self, path, text):
        ext = os.path.splitext(path or "")[1].lower()
        if ext in (".yaml", ".yml"):
            return self._check_yaml(text)
        if ext == ".json":
            try:
                json.loads(text)
                return {"ok": True, "kind": "JSON"}
            except json.JSONDecodeError as err:
                return {"ok": False, "kind": "JSON", "line": err.lineno, "col": err.colno, "error": err.msg}
        if ext == ".py":
            try:
                compile(text, path, "exec")
                return {"ok": True, "kind": "Python"}
            except SyntaxError as err:
                return {"ok": False, "kind": "Python", "line": err.lineno, "col": err.offset, "error": err.msg}
        return {"ok": True, "kind": None}

    @staticmethod
    def _check_yaml(text):
        try:
            import yaml  # noqa: PLC0415
        except ImportError:
            return {"ok": True, "kind": "YAML", "note": "Prüfung nicht verfügbar"}

        class Loader(yaml.SafeLoader):
            pass

        def any_tag(loader, suffix, node):  # !secret, !include, !input, !env_var … wie Home Assistant
            if isinstance(node, yaml.ScalarNode):
                return loader.construct_scalar(node)
            if isinstance(node, yaml.SequenceNode):
                return loader.construct_sequence(node)
            return loader.construct_mapping(node)
        Loader.add_multi_constructor("!", any_tag)
        try:
            for _ in yaml.load_all(text, Loader=Loader):  # noqa: S506 – SafeLoader-Unterklasse
                pass
            return {"ok": True, "kind": "YAML"}
        except yaml.YAMLError as err:
            mark = getattr(err, "problem_mark", None) or getattr(err, "context_mark", None)
            msg = getattr(err, "problem", None) or str(err)
            ctx = getattr(err, "context", None)
            return {"ok": False, "kind": "YAML", "line": mark.line + 1 if mark else None, "col": mark.column + 1 if mark else None,
                    "error": (ctx + ": " if ctx else "") + str(msg)}

    # ------------------------------------------------------------ In Dateien suchen
    def grep(self, root, path, q, regex=False, case=False, limit=400):
        if not q:
            return {"results": []}
        if root == "ha" and not (path or "").strip("/"):
            paths = [a for a, _, _ in self.fm.ha_areas() if a not in ("backup", "media")]
        else:
            paths = [path]
        flags = 0 if case else re.IGNORECASE
        try:
            pat = re.compile(q if regex else re.escape(q), flags)
        except re.error as err:
            raise ValueError(f"Ungültiger regulärer Ausdruck: {err}") from err
        res, files, t0 = [], 0, time.time()
        partial = False
        for p in paths:
            base, full, rel = self.fm.resolve(root, p)
            for dp, dirs, fs in os.walk(full):
                dirs[:] = sorted(d for d in dirs if d not in SKIP_GREP)
                for f in sorted(fs):
                    if os.path.splitext(f)[1].lower() not in TEXT_EXT:
                        continue
                    fp = os.path.join(dp, f)
                    try:
                        if os.path.getsize(fp) > 2 << 20:
                            continue
                        with open(fp, "rb") as fh:
                            data = fh.read()
                    except OSError:
                        continue
                    if _is_binary(data):
                        continue
                    files += 1
                    text = data.decode("utf-8", "replace")
                    relp = (rel + "/" if rel else "") + os.path.relpath(fp, full)
                    for n, line in enumerate(text.splitlines(), 1):
                        m = pat.search(line)
                        if m:
                            res.append({"path": relp, "line": n, "col": m.start() + 1, "text": line[:300]})
                            if len(res) >= limit:
                                return {"results": res, "files": files, "partial": True}
                    if time.time() - t0 > 10:
                        partial = True
                        break
                if partial:
                    break
        return {"results": res, "files": files, "partial": partial}

    # ------------------------------------------------------------ Archive
    ARCH_RE = r"\.(zip|7z|rar|tar\.gz|tgz|tar\.bz2|tbz2|tar\.xz|txz|tar)$"

    @staticmethod
    def _7z():
        return shutil.which("7z") or shutil.which("7zz") or shutil.which("7za")

    def extract(self, root, path, password=None, mode="folder", dest_root=None, dest_path=""):
        """ZIP, TAR, 7z und RAR entpacken.
        mode: folder = in einen neuen Ordner „Archivname“ daneben, here = direkt daneben, to = in einen gewählten Ordner."""
        _, full, rel = self.fm.resolve(root, path)
        if mode == "to":
            if not dest_root:
                raise ValueError("Kein Ziel gewählt")
            self.fm._need_write(dest_root)  # noqa: SLF001
            _, outdir, _ = self.fm.resolve(dest_root, dest_path or "")
            if not os.path.isdir(outdir):
                raise ValueError("Ziel ist kein Ordner")
        else:
            self.fm._need_write(root)  # noqa: SLF001
            outdir = os.path.dirname(full)
        name = os.path.basename(full)
        stem = re.sub(r"\.part0*1(?=\.rar$)", "", name, flags=re.IGNORECASE)
        stem = re.sub(self.ARCH_RE, "", stem, flags=re.IGNORECASE)
        low = name.lower()
        kind = ("zip" if zipfile.is_zipfile(full) and not password else
                "rar" if low.endswith(".rar") else "7z" if low.endswith(".7z") else
                "zip" if low.endswith(".zip") else "tar" if tarfile.is_tarfile(full) else None)
        if not kind:
            raise ValueError("Kein unterstütztes Archiv (ZIP, 7z, RAR oder TAR)")
        if mode in ("here", "to"):   # erst in einen Zwischenordner, dann einsortieren (Namen doppelt → „(2)“)
            dest = os.path.join(outdir, f".nas-tmp-extract-{os.getpid()}-{int(time.time() * 1000)}")
        else:
            dest = self.fm._target_name(outdir, stem, "rename")  # noqa: SLF001
        os.makedirs(dest)
        dest_real = os.path.realpath(dest)

        def safe(member):
            p = os.path.realpath(os.path.join(dest, member))
            if p != dest_real and not p.startswith(dest_real + os.sep):
                raise ValueError(f"Unsicherer Pfad im Archiv: {member}")
            return p
        n = 0
        try:
            if kind == "zip" and not password:
                try:
                    with zipfile.ZipFile(full) as zf:
                        for m in zf.infolist():
                            safe(m.filename)
                            if m.flag_bits & 0x1:
                                raise _NeedPassword()
                        zf.extractall(dest)
                        n = len(zf.infolist())
                except NotImplementedError:   # z. B. Deflate64/AES – dann 7-Zip
                    n = self._extract_tool(full, dest, password)
            elif kind == "tar":
                with tarfile.open(full) as tf:
                    members = []
                    for m in tf.getmembers():
                        if m.issym() or m.islnk() or m.isdev():
                            continue
                        safe(m.name)
                        members.append(m)
                    tf.extractall(dest, members=members, filter="data") if hasattr(tarfile, "data_filter") else tf.extractall(dest, members=members)  # noqa: S202
                    n = len(members)
            else:
                n = self._extract_tool(full, dest, password)
        except _NeedPassword:
            shutil.rmtree(dest, ignore_errors=True)
            return {"ok": False, "need_password": True, "wrong": bool(password)}
        except Exception:
            shutil.rmtree(dest, ignore_errors=True)
            raise
        if mode in ("here", "to"):
            placed = []
            try:
                for e in sorted(os.listdir(dest)):
                    tgt = self.fm._target_name(outdir, e, "rename")  # noqa: SLF001
                    os.rename(os.path.join(dest, e), tgt)
                    placed.append(os.path.basename(tgt))
                    self.fm._notify("write", tgt)  # noqa: SLF001
            finally:
                shutil.rmtree(dest, ignore_errors=True)
            where = os.path.basename(outdir) or "/"
            return {"ok": True, "folder": where, "entries": n, "placed": placed}
        self.fm._notify("write", dest)  # noqa: SLF001
        return {"ok": True, "folder": os.path.basename(dest), "entries": n}

    def _extract_tool(self, full, dest, password):
        """7z und RAR (und Sonderfälle von ZIP) mit 7-Zip; RAR notfalls mit unar."""
        exe = self._7z()
        low = full.lower()
        cmd = None
        if exe:
            cmd = [exe, "x", "-y", "-bd", "-bso0", "-bsp0", f"-o{dest}", "-p" + (password or "-ohne-"), "--", full]   # nie nach einem Kennwort fragen
        if low.endswith(".rar") and (not exe or not self._7z_rar_ok(exe)):
            un = shutil.which("unar")
            if not un:
                raise ValueError("RAR-Entpacker fehlt in dieser Version")
            cmd = [un, "-q", "-f", "-D", "-o", dest] + (["-p", password] if password else []) + [full]
        if not cmd:
            raise ValueError("7-Zip fehlt in dieser Version")
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=6 * 3600)
        err = (r.stderr or "") + (r.stdout or "")
        if r.returncode != 0:
            if re.search(r"password|Kennwort|encrypted|Wrong password|Can not open encrypted", err, re.IGNORECASE):
                raise _NeedPassword()
            raise ValueError("Entpacken fehlgeschlagen: " + (err.strip().splitlines() or ["unbekannter Fehler"])[-1][:200])
        # Sicherheit: nichts außerhalb des Zielordners, keine Verknüpfungen nach draußen
        dest_real = os.path.realpath(dest)
        n = 0
        for dp, dirs, fs in os.walk(dest):
            for f in fs + dirs:
                p = os.path.join(dp, f)
                if os.path.islink(p):
                    t = os.path.realpath(p)
                    if t != dest_real and not t.startswith(dest_real + os.sep):
                        os.unlink(p)
                        continue
                if f in fs:
                    n += 1
        return n

    _rar_cache = None

    def _7z_rar_ok(self, exe):
        """Kann dieses 7-Zip RAR lesen? (Debian liefert den RAR-Teil separat)"""
        if self._rar_cache is None:
            try:
                r = subprocess.run([exe, "i"], capture_output=True, text=True, timeout=10)
                self._rar_cache = bool(re.search(r"\bRar5?\b", r.stdout))
            except (OSError, subprocess.SubprocessError):
                self._rar_cache = False
        return self._rar_cache

    def compress(self, root, path, names, name, fmt="zip", password=None):
        """Als ZIP oder 7z packen (mit Kennwort über 7-Zip). RAR kann nur entpackt werden –
        das Packen ist dem kostenpflichtigen WinRAR vorbehalten."""
        self.fm._need_write(root)  # noqa: SLF001
        _, full, _ = self.fm.resolve(root, path)
        fmt = "7z" if fmt == "7z" else "zip"
        name = self.fm._clean_name(name or "Archiv")  # noqa: SLF001
        name = re.sub(r"\.(zip|7z)$", "", name, flags=re.IGNORECASE) + "." + fmt
        target = self.fm._target_name(full, name, "rename")  # noqa: SLF001
        srcs = [self.fm._clean_name(n) for n in names]  # noqa: SLF001
        srcs = [n for n in srcs if os.path.exists(os.path.join(full, n))]
        if not srcs:
            raise ValueError("Nichts zum Packen ausgewählt")
        if fmt == "7z" or password:
            exe = self._7z()
            if not exe:
                raise ValueError("7-Zip fehlt in dieser Version")
            tmp = target + ".nas-tmp." + fmt
            cmd = [exe, "a", "-t" + fmt, "-y", "-bd", "-bso0", "-bsp0", "-mx=5",
                   "-xr!.nas-recycle", "-xr!.raidpool-versions", "-xr!.raidpool-selftest"]
            if password:
                cmd += ["-p" + password] + (["-mhe=on"] if fmt == "7z" else ["-mem=AES256"])
            r = subprocess.run(cmd + ["--", tmp] + srcs, cwd=full, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=6 * 3600)
            if r.returncode not in (0, 1):   # 1 = Warnung (z. B. eine Datei war gesperrt)
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise ValueError("Packen fehlgeschlagen: " + ((r.stderr or r.stdout).strip().splitlines() or ["unbekannter Fehler"])[-1][:200])
            os.replace(tmp, target)
            count = 0
            for n in srcs:
                p = os.path.join(full, n)
                count += sum(len(fs) for _d, _ds, fs in os.walk(p)) if os.path.isdir(p) else 1
        else:
            tmp = target + ".nas-tmp"
            count = 0
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
                for n in srcs:
                    src = os.path.join(full, n)
                    if os.path.isdir(src):
                        for dp, dirs, fs in os.walk(src):
                            dirs[:] = [d for d in dirs if d not in (".nas-recycle", ".raidpool-versions", ".raidpool-selftest")]
                            for f in fs:
                                p = os.path.join(dp, f)
                                if not os.path.islink(p):
                                    zf.write(p, os.path.relpath(p, full))
                                    count += 1
                    else:
                        zf.write(src, os.path.basename(src))
                        count += 1
            os.replace(tmp, target)
        self.fm._notify("write", target)  # noqa: SLF001
        return {"ok": True, "name": os.path.basename(target), "files": count}

    # ------------------------------------------------------------ Home Assistant
    def ha_action(self, action):
        if not self.fm.ha_allowed():
            raise ValueError("Nur für Administratoren")
        if config.DEV:
            return {"ok": True, "dev": True, "message": "Testbetrieb – nichts ausgeführt"}
        from .hass import _sup  # noqa: PLC0415
        if action == "check":
            try:
                _sup("POST", "/core/check", timeout=180)
                return {"ok": True, "message": "Konfiguration ist in Ordnung"}
            except RuntimeError as err:
                return {"ok": False, "message": str(err)}
        if action == "reload":
            from .health import ha_call  # noqa: PLC0415
            ha_call("POST", "services/homeassistant/reload_all", {}, timeout=120)
            return {"ok": True, "message": "YAML-Konfiguration neu geladen"}
        if action == "restart":
            _sup("POST", "/core/restart", timeout=30)
            return {"ok": True, "message": "Home Assistant startet neu"}
        raise ValueError("Unbekannte Aktion")

    def entities(self):
        if not self.fm.ha_allowed():
            raise ValueError("Nur für Administratoren")
        if time.time() - self._ent[0] < 60:
            return {"entities": self._ent[1]}
        out = []
        if config.DEV:
            out = [{"id": e, "name": n} for e, n in [("light.flur", "Flur Licht"), ("light.wohnzimmer", "Wohnzimmer"), ("binary_sensor.flur_bewegung", "Bewegung Flur"),
                                                  ("sensor.temperatur_buero", "Temperatur Büro"), ("switch.kaffeemaschine", "Kaffeemaschine")]]
        else:
            from .health import ha_call  # noqa: PLC0415
            try:
                for s in ha_call("GET", "states", timeout=20) or []:
                    out.append({"id": s["entity_id"], "name": (s.get("attributes") or {}).get("friendly_name") or ""})
            except Exception as err:  # noqa: BLE001
                log.warning("Editor: Entitäten nicht lesbar: %s", err)
        out.sort(key=lambda x: x["id"])
        self._ent = (time.time(), out)
        return {"entities": out}

    def services(self):
        """Aktionen (früher „Dienste“) für die Vorschläge nach „action:“."""
        if not self.fm.ha_allowed():
            raise ValueError("Nur für Administratoren")
        if time.time() - self._svc[0] < 300:
            return {"services": self._svc[1]}
        out = []
        if config.DEV:
            out = [{"id": i, "name": n} for i, n in [("light.turn_on", "Einschalten"), ("light.turn_off", "Ausschalten"),
                                                    ("switch.toggle", "Umschalten"), ("notify.notify", "Benachrichtigen"),
                                                    ("homeassistant.reload_all", "Alles neu laden")]]
        else:
            from .health import ha_call  # noqa: PLC0415
            try:
                for d in ha_call("GET", "services", timeout=20) or []:
                    for name, info in (d.get("services") or {}).items():
                        out.append({"id": f"{d.get('domain')}.{name}", "name": (info or {}).get("name") or ""})
            except Exception as err:  # noqa: BLE001
                log.warning("Editor: Aktionen nicht lesbar: %s", err)
        out.sort(key=lambda x: x["id"])
        self._svc = (time.time(), out)
        return {"services": out}

    def secrets(self):
        """Nur die Namen aus secrets.yaml (für „!secret …“) – nie die Werte."""
        if not self.fm.ha_allowed():
            raise ValueError("Nur für Administratoren")
        from .fileman import ha_area_path  # noqa: PLC0415
        names = []
        try:
            with open(os.path.join(ha_area_path("config"), "secrets.yaml"), encoding="utf-8") as fh:
                for line in fh:
                    m = re.match(r"^([A-Za-z0-9_.-]+)\s*:", line)
                    if m:
                        names.append(m.group(1))
        except OSError:
            pass
        return {"secrets": names}


class _NeedPassword(Exception):
    """Archiv ist verschlüsselt – Kennwort nötig (oder falsch)."""
