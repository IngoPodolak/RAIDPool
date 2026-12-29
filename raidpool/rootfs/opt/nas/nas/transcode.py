"""Videos abspielen, die der Browser selbst nicht kann (AVI, MKV, HEVC, AC3/DTS-Ton …).

ffprobe ermittelt die Spuren. Danach entweder direkt ausliefern, nur umverpacken (Bild kopieren, Ton nach AAC) oder
mit ffmpeg live nach H.264/AAC umwandeln – als fragmentiertes MP4, das jeder Browser abspielt."""

from __future__ import annotations

import glob
import json
import logging
import os
import shutil
import subprocess
import threading
import time

log = logging.getLogger("nas.video")

BROWSER_VIDEO = {"h264", "vp8", "vp9", "av1"}
BROWSER_AUDIO = {"aac", "mp3", "opus", "vorbis", "flac"}
DIRECT_EXT = {".mp4", ".m4v", ".mov", ".webm"}
MAX_STREAMS = 3
TEXT_SUBS = {"subrip", "ass", "ssa", "webvtt", "mov_text", "text"}


class Transcoder:
    def __init__(self):
        self.ffmpeg = shutil.which("ffmpeg")
        self.ffprobe = shutil.which("ffprobe")
        self.cache: dict[str, tuple] = {}
        self.lock = threading.Lock()
        self.procs: list[subprocess.Popen] = []

    def available(self):
        return bool(self.ffmpeg and self.ffprobe)

    # ------------------------------------------------------------ Analyse
    def probe(self, full, caps=(), aidx=None):
        """Abspielplan. caps = was der Player zusätzlich selbst kann (hevc, hevc10, vp9, av1) – dann wird nur
        umverpackt statt umgewandelt; ohne caps bleibt es beim sicheren H.264."""
        st = os.stat(full)
        sig = (st.st_size, int(st.st_mtime))
        hit = self.cache.get(full)
        if hit and hit[0] == sig:
            info = hit[1]
        else:
            info = self._analyse(full)
            self.cache[full] = (sig, info)
        if aidx is not None and 0 <= aidx < len(info.get("audios", [])) and aidx != info["audio_index"]:
            info = dict(info, audio_index=aidx, a=dict(info["a"] or {}, codec_name=info["audio_codecs"][aidx]), forced_audio=True)
        return self._plan(full, info, set(caps or ()))

    def _analyse(self, full):
        if not self.available():
            raise ValueError("ffmpeg fehlt – Video kann nicht umgewandelt werden")
        r = subprocess.run([self.ffprobe, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", full],
                           capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            raise ValueError("Video nicht lesbar: " + (r.stderr.strip().splitlines() or ["unbekannter Fehler"])[-1])
        data = json.loads(r.stdout or "{}")
        v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"
                  and not (s.get("disposition") or {}).get("attached_pic")), None)
        audios = [s for s in data.get("streams", []) if s.get("codec_type") == "audio"]
        a = next((s for s in audios if (s.get("disposition") or {}).get("default")), audios[0] if audios else None)
        try:
            dur = float((data.get("format") or {}).get("duration") or (v or {}).get("duration") or 0)
        except ValueError:
            dur = 0
        subs = [s for s in data.get("streams", []) if s.get("codec_type") == "subtitle"]

        def lab(s, k):
            t = s.get("tags") or {}
            return {"i": k, "lang": t.get("language") or "", "title": t.get("title") or "", "codec": s.get("codec_name") or "",
                    "ch": s.get("channels") or 0, "def": bool((s.get("disposition") or {}).get("default")),
                    "forced": bool((s.get("disposition") or {}).get("forced"))}
        return {"v": v or {}, "a": a, "dur": dur, "audio_index": audios.index(a) if a in audios else 0,
                "audios": [lab(s, k) for k, s in enumerate(audios)], "audio_codecs": [s.get("codec_name") for s in audios],
                "subs": [dict(lab(s, k), text=s.get("codec_name") in TEXT_SUBS) for k, s in enumerate(subs)]}

    @staticmethod
    def _plan(full, info, caps):
        v, a, dur = info["v"], info["a"], info["dur"]
        vc = v.get("codec_name")
        ac = (a or {}).get("codec_name")
        ten_bit = "10" in str(v.get("pix_fmt", "")) or v.get("profile") in ("High 10", "High 4:2:2", "Main 10")
        ext = os.path.splitext(full)[1].lower()
        a_ok = ac is None or ac in BROWSER_AUDIO
        hevc_ok = vc == "hevc" and ("hevc10" in caps if ten_bit else "hevc" in caps)
        copy_ok = (vc == "h264" and not ten_bit) or hevc_ok or (vc in ("vp9", "av1") and vc in caps)
        v_ok = (vc in BROWSER_VIDEO and not (vc == "h264" and ten_bit)) or hevc_ok
        if v_ok and a_ok and not info.get("forced_audio") and ((ext in DIRECT_EXT and (vc in ("h264", "vp9", "av1")
                                                      or (hevc_ok and v.get("codec_tag_string") == "hvc1"))) or ext == ".webm"):
            mode = "direct"
        elif copy_ok:
            mode = "remux"          # Bild passt, nur Container/Ton anpassen – kaum Last auf dem Server
        else:
            mode = "transcode"
        # Codec-Angabe für den Browser-Player (Media Source): was im umgewandelten Strom tatsächlich steckt
        lvl = int(v.get("level") or 0)
        if mode == "remux" and vc == "h264":
            prof = {"Baseline": "42E0", "Constrained Baseline": "42E0", "Main": "4D40", "High": "6400"}.get(v.get("profile"), "6400")
            vcodec = f"avc1.{prof}{max(10, min(lvl or 40, 62)):02X}"
        elif mode == "remux" and vc == "hevc":
            vcodec = f"hvc1.{2 if ten_bit else 1}.{4 if ten_bit else 6}.L{lvl or 150}.B0"
        elif mode == "remux" and vc == "vp9":
            vcodec = f"vp09.00.50.{10 if ten_bit else 8:02d}"
        elif mode == "remux" and vc == "av1":
            vcodec = f"av01.0.12M.{10 if ten_bit else 8:02d}"
        else:
            vcodec = "avc1.640028"
        codecs = vcodec + (",mp4a.40.2" if a else "")
        return {"mode": mode, "duration": round(dur, 2), "video": vc, "audio": ac, "audio_ok": a_ok,
                "mime": f'video/mp4; codecs="{codecs}"', "w": v.get("width"), "h": v.get("height"),
                "audio_index": info["audio_index"], "audios": info.get("audios", []), "subs": info.get("subs", [])}

    # ------------------------------------------------------------ Grafikeinheit (VAAPI: Intel/AMD)
    @staticmethod
    def gpus():
        """Grafikeinheiten mit Render-Gerät: [(gerät, hersteller)] – hersteller intel/amd/nvidia/andere."""
        out = []
        for dev in sorted(glob.glob("/dev/dri/renderD*")):
            vendor = ""
            try:
                with open(f"/sys/class/drm/{os.path.basename(dev)}/device/vendor", encoding="ascii") as fh:
                    vendor = fh.read().strip().lower()
            except OSError:
                pass
            out.append((dev, {"0x8086": "intel", "0x1002": "amd", "0x10de": "nvidia"}.get(vendor, vendor or "unbekannt")))
        return out

    def _ensure_driver(self):
        """AMD: den großen Mesa-Treiber erst laden, wenn wirklich eine AMD-Grafik da ist (einmal je Container,
        die Pakete bleiben in /data zwischengespeichert). True = bereit, False = wird gerade geladen/geht nicht."""
        if not any(v == "amd" for _, v in self.gpus()):
            return True
        if glob.glob("/usr/lib/*/dri/radeonsi_drv_video.so"):
            return True
        if getattr(self, "_drv", None) == "läuft":
            return False
        if getattr(self, "_drv", None) == "fehler":
            return True        # Intel/andere trotzdem testen
        self._drv = "läuft"

        def install():
            from . import config  # noqa: PLC0415
            cache = os.path.join(config.DATA_DIR, "apt-cache")
            os.makedirs(cache + "/partial", exist_ok=True)
            env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
            try:
                log.info("AMD-Grafik gefunden – Treiber für Videos wird geladen …")
                subprocess.run(["apt-get", "update"], capture_output=True, timeout=600, env=env, check=True)
                subprocess.run(["apt-get", "install", "-y", "--no-install-recommends", "-o", f"Dir::Cache::archives={cache}",
                                "mesa-va-drivers"], capture_output=True, timeout=1200, env=env, check=True)
                self._drv = "ok"
                self._hw = "?"     # neu testen
                log.info("AMD-Treiber für Videos geladen")
            except Exception as err:  # noqa: BLE001
                self._drv = "fehler"
                self._hw = "?"
                log.warning("AMD-Treiber für Videos nicht ladbar: %s", err)
        threading.Thread(target=install, daemon=True, name="vaapi-driver").start()
        return False

    def hw(self):
        """Render-Gerät, mit dem ffmpeg H.264 per Grafikeinheit erzeugen kann – None, wenn keins geht.
        Wird einmal getestet (bei Proxmox muss die Grafikeinheit an die HA-VM durchgereicht sein)."""
        if getattr(self, "_hw", "?") != "?":
            return self._hw
        if not self.ffmpeg:
            self._hw = None
            return None
        if not self._ensure_driver():
            return None            # Treiber wird noch geladen – solange der Prozessor
        self._hw = None
        for dev in sorted(glob.glob("/dev/dri/renderD*")):
            try:
                r = subprocess.run([self.ffmpeg, "-hide_banner", "-loglevel", "error", "-init_hw_device", f"vaapi=va:{dev}",
                                    "-filter_hw_device", "va", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=10", "-t", "1",
                                    "-vf", "format=nv12,hwupload", "-c:v", "h264_vaapi", "-f", "null", "-"],
                                   capture_output=True, text=True, timeout=30)
            except (OSError, subprocess.TimeoutExpired):
                continue
            if r.returncode == 0:
                self._hw = dev
                log.info("Videos werden mit der Grafikeinheit umgewandelt (%s)", dev)
                break
            log.info("Grafikeinheit %s für Videos nicht nutzbar: %s", dev, (r.stderr.strip().splitlines() or [""])[-1][:200])
        return self._hw

    def status(self):
        return {"ffmpeg": self.available(), "hw": self.hw(), "gpus": [v for _, v in self.gpus()],
                "driver": getattr(self, "_drv", None)}

    # ------------------------------------------------------------ Ausliefern
    def _args(self, full, plan, start, hw):
        args = [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin"]
        if plan["mode"] == "transcode" and hw:
            # Dekodieren und Kodieren auf der Grafikeinheit; was sie nicht dekodieren kann, dekodiert der Prozessor
            args += ["-init_hw_device", f"vaapi=va:{hw}", "-filter_hw_device", "va",
                     "-hwaccel", "vaapi", "-hwaccel_device", "va", "-hwaccel_output_format", "vaapi"]
        if start > 0:
            args += ["-ss", f"{start:.2f}"]
        args += ["-i", full, "-map", "0:v:0", "-map", f"0:a:{plan['audio_index']}?", "-sn", "-dn"]
        if plan["mode"] == "transcode":
            w, h = plan.get("w") or 0, plan.get("h") or 0
            tw, th = (1920, int(round(h * 1920 / w / 2) * 2)) if w > 1920 and h else (w, h)
            if hw and tw and th:
                args += ["-vf", f"format=nv12|vaapi,hwupload,scale_vaapi=w={tw}:h={th}:format=nv12",
                         "-c:v", "h264_vaapi", "-qp", "22", "-g", "60"]
            else:
                args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
                         "-vf", "scale=w='min(1920,iw)':h=-2", "-g", "60", "-threads", "0"]
        else:
            args += ["-c:v", "copy"] + (["-tag:v", "hvc1"] if plan["video"] == "hevc" else [])
        if plan["audio"] == "aac":
            args += ["-c:a", "copy"]
        else:
            args += ["-c:a", "aac", "-b:a", "192k", "-ac", "2"]
        # kleine Stücke (½ s): das Bild erscheint sofort, auch wenn die Kamera nur alle paar Sekunden ein Schlüsselbild setzt
        return args + ["-f", "mp4", "-movflags", "frag_keyframe+empty_moov+default_base_moof", "-frag_duration", "500000", "pipe:1"]

    def _spawn(self, args):
        with self.lock:
            # nie zu viele gleichzeitig: den ältesten Lauf beenden (meist ein verlassener Seek)
            self.procs = [p for p in self.procs if p.poll() is None]
            while len(self.procs) >= MAX_STREAMS:
                self.procs.pop(0).kill()
            proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=_nice)
            self.procs.append(proc)
        err = []
        threading.Thread(target=lambda: err.append(proc.stderr.read().decode("utf-8", "replace")), daemon=True).start()
        return proc, err

    def keyframe(self, full, t):
        """Schlüsselbild an oder vor Stelle t. Beim reinen Umverpacken beginnt das Bild dort, nicht genau bei t."""
        if t <= 0 or not self.available():
            return 0.0
        try:
            r = subprocess.run([self.ffprobe, "-v", "error", "-select_streams", "v:0", "-read_intervals", f"{t:.2f}%+#1",
                                "-show_entries", "packet=pts_time,dts_time", "-of", "json", full], capture_output=True, text=True, timeout=12)
            p = (json.loads(r.stdout or "{}").get("packets") or [{}])[0]
            k = float(p.get("pts_time") or p.get("dts_time") or t)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return t
        return round(k, 3) if 0 <= k <= t + 1 else t

    def stream(self, handler, full, start=0.0, caps=(), aidx=None):
        """Live umwandeln und direkt an den Browser schicken – es wird nichts gespeichert."""
        plan = self.probe(full, caps, aidx)
        hw = self.hw() if plan["mode"] == "transcode" else None
        proc, err = self._spawn(self._args(full, plan, start, hw))
        first = proc.stdout.read1(64 * 1024)
        if not first and hw:
            proc.wait()
            log.warning("Grafikeinheit konnte %s nicht umwandeln – Prozessor übernimmt: %s",
                        os.path.basename(full), "".join(err)[-200:])
            proc, err = self._spawn(self._args(full, plan, start, None))
            first = proc.stdout.read1(64 * 1024)
            hw = None
        handler.send_response(200)
        handler.send_header("Content-Type", "video/mp4")
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("X-Video-Mode", plan["mode"] + ("+gpu" if hw else ""))
        handler.end_headers()
        handler.close_connection = True
        t0, sent = time.time(), 0
        try:
            chunk = first
            while chunk:
                handler.wfile.write(chunk)
                sent += len(chunk)
                chunk = proc.stdout.read1(64 * 1024)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            if sent == 0:
                log.warning("Video %s: %s", os.path.basename(full), "".join(err)[-300:])
            log.debug("Video %s: %s%s, %.1f MB in %.0f s", os.path.basename(full), plan["mode"], "+gpu" if hw else "",
                      sent / 1e6, time.time() - t0)


    def subtitle(self, full, idx):
        """Untertitelspur als WebVTT (für den Player im Browser)."""
        r = subprocess.run([self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-i", full, "-map", f"0:s:{int(idx)}",
                            "-f", "webvtt", "pipe:1"], capture_output=True, timeout=120, preexec_fn=_nice)
        if r.returncode != 0 or not r.stdout:
            raise ValueError("Untertitel nicht lesbar")
        return r.stdout

    def frame(self, full, t, w=192):
        """Kleines Standbild an Stelle t (Vorschau beim Spulen) – nur Schlüsselbilder, immer nur eins gleichzeitig,
        damit das Spulen den Server nicht ausbremst."""
        if not hasattr(self, "_frame_lock"):
            self._frame_lock = threading.Semaphore(1)
        if not self._frame_lock.acquire(timeout=0.2):
            raise ValueError("beschäftigt")
        try:
            try:
                return self._frame(full, t, w, True)
            except ValueError:
                return self._frame(full, t, w, False)   # nach dem letzten Schlüsselbild
        finally:
            self._frame_lock.release()

    def _frame(self, full, t, w, key):
        try:
            return self._frame_run(full, t, w, key)
        except subprocess.TimeoutExpired as err:
            raise ValueError("Kein Bild") from err

    def _frame_run(self, full, t, w, key):
        r = subprocess.run([self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-threads", "1"]
                           + (["-skip_frame", "nokey"] if key else ["-noaccurate_seek"]) + [
                            "-ss", f"{max(0.0, float(t)):.1f}", "-i", full,
                            "-frames:v", "1", "-vf", f"scale={int(w)}:-2", "-q:v", "6", "-f", "image2", "-c:v", "mjpeg", "pipe:1"],
                           capture_output=True, timeout=10, preexec_fn=_nice)
        if r.returncode != 0 or not r.stdout:
            raise ValueError("Kein Bild")
        return r.stdout


# ------------------------------------------------------------ Offline-Kopie für Handy/PC (fertige MP4-Datei)
CONV_KEEP = 3 * 86400


def _conv_dir():
    from . import config  # noqa: PLC0415
    d = os.path.join(config.DATA_DIR, "video-offline")
    os.makedirs(d, exist_ok=True)
    return d


def _conv_key(full):
    import hashlib  # noqa: PLC0415
    st = os.stat(full)
    return hashlib.sha1(f"{full}|{st.st_size}|{int(st.st_mtime)}".encode()).hexdigest()[:24]


def _convert_impl(self, full, start=False):
    """Video als normale MP4-Datei (H.264/AAC) für die Offline-Kopie. Läuft im Hintergrund; Fortschritt abfragbar.
    Fertige Dateien bleiben einige Tage liegen (für weitere Geräte)."""
    plan = self.probe(full)
    if plan["mode"] == "direct":
        return {"state": "direct", "progress": 1, "mode": "direct"}
    key = _conv_key(full)
    d = _conv_dir()
    out = os.path.join(d, key + ".mp4")
    if not hasattr(self, "conv"):
        self.conv = {}
    if os.path.exists(out):
        os.utime(out, None)
        return {"state": "done", "progress": 1, "size": os.path.getsize(out), "mode": plan["mode"]}
    job = self.conv.get(key)
    if job and (job["state"] == "running" or not start):
        return {k: v for k, v in job.items() if k != "proc"}
    if not start:
        return {"state": "none", "progress": 0, "mode": plan["mode"]}
    # alte Kopien aufräumen
    now = time.time()
    for f in glob.glob(os.path.join(d, "*")):
        try:
            if now - os.path.getmtime(f) > CONV_KEEP:
                os.remove(f)
        except OSError:
            pass
    job = {"state": "running", "progress": 0.0, "mode": plan["mode"], "error": ""}
    self.conv[key] = job
    dur = plan.get("duration") or 0

    def run(hw):
        tmp = out + ".part"
        args = self._args(full, plan, 0, hw)
        args = args[: args.index("-f", len(args) - 9)] + ["-f", "mp4", "-movflags", "+faststart", "-progress", "pipe:1", "-y", tmp]
        proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=_nice, text=True)
        job["proc"] = proc
        err = []
        threading.Thread(target=lambda: err.append(proc.stderr.read()), daemon=True).start()
        for line in proc.stdout:
            if line.startswith("out_time_us=") and dur:
                try:
                    job["progress"] = max(0.0, min(0.99, int(line.split("=", 1)[1]) / 1e6 / dur))
                except ValueError:
                    pass
        proc.wait()
        if proc.returncode == 0 and os.path.exists(tmp):
            os.replace(tmp, out)
            return True, ""
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False, "".join(err)[-300:]

    def worker():
        hw = self.hw() if plan["mode"] == "transcode" else None
        ok, msg = run(hw)
        if not ok and hw:
            ok, msg = run(None)
        job.pop("proc", None)
        if ok:
            job.update(state="done", progress=1, size=os.path.getsize(out))
            log.info("Offline-Kopie umgewandelt: %s (%s)", os.path.basename(full), plan["mode"])
        else:
            job.update(state="error", error=msg.strip().splitlines()[-1] if msg.strip() else "Umwandeln fehlgeschlagen")
            log.warning("Offline-Kopie von %s nicht umgewandelt: %s", os.path.basename(full), msg)

    threading.Thread(target=worker, daemon=True, name="video-offline").start()
    return {k: v for k, v in job.items() if k != "proc"}


def _converted_impl(self, full):
    out = os.path.join(_conv_dir(), _conv_key(full) + ".mp4")
    return out if os.path.exists(out) else None


Transcoder.convert = _convert_impl
Transcoder.converted = _converted_impl


def _nice():
    try:
        os.nice(5)
    except OSError:
        pass
