"""VLC als Unterbau des RAIDPool-Players (wie in der Windows-App): Das Bild liegt genau über der Bildfläche der
Oberfläche, die Bedienleiste bleibt die von RAIDPool. Spielt MKV, AVI, HEVC, DTS, AC3 … direkt – Dateien auf
diesem PC, offline verfügbare Kopien und alles vom Server (über die App)."""
import json
import os
import queue
import threading
import time
import urllib.parse

from gi.repository import Gdk, GLib, Gtk

try:
    import vlc   # python3-vlc
except (ImportError, OSError):
    vlc = None

try:
    import gi
    gi.require_version("GdkX11", "3.0")
    from gi.repository import GdkX11  # noqa: F401
except (ValueError, ImportError):
    GdkX11 = None

from . import localfs

_inst = None
_inst_lock = threading.Lock()


def available():
    """VLC nutzbar? (Paket python3-vlc, Bild per X11 – unter Wayland startet die App über XWayland)."""
    if vlc is None or GdkX11 is None:
        return False
    try:
        return isinstance(Gdk.Display.get_default(), GdkX11.X11Display)
    except Exception:  # noqa: BLE001
        return False


def instance():
    global _inst
    with _inst_lock:
        if _inst is None:
            _inst = vlc.Instance(["--http-reconnect", "--network-caching=1500", "--file-caching=600",
                                  "--audio-time-stretch", "--sub-autodetect-file", "--no-video-title-show"])
        return _inst


class VlcHost:
    def __init__(self, overlay, webview, app, send):
        self.ov, self.wv, self.app, self.send = overlay, webview, app, send   # send(dict) → window.__rpVlc
        self.mp = None
        self.area = None
        self.gen = 0
        self.tick = None
        self.tracks_sent = False
        self.buffering = False
        self.last_scale = ""
        self.q = queue.Queue()
        threading.Thread(target=self._worker, daemon=True, name="vlc").start()
        GLib.timeout_add(8000, self._prepare)

    def _prepare(self):
        threading.Thread(target=instance, daemon=True).start()   # VLC liest beim ersten Mal alle Teile ein
        return False

    # ------------------------------------------------------------ Hintergrund-Faden (VLC kann blockieren)
    def _worker(self):
        while True:
            fn = self.q.get()
            try:
                fn()
            except Exception as err:  # noqa: BLE001
                GLib.idle_add(self.send, {"ev": "log", "msg": f"VLC: Fehler {err}"})

    def bg(self, fn):
        self.q.put(fn)

    # ------------------------------------------------------------ Fläche für das Bild
    def _ensure(self):
        if self.area is None:
            da = Gtk.DrawingArea()
            da.set_halign(Gtk.Align.START)
            da.set_valign(Gtk.Align.START)
            da.set_no_show_all(True)
            da.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
            da.connect("draw", lambda w, cr: (cr.set_source_rgb(0, 0, 0), cr.paint()))
            da.connect("button-press-event", self._click)
            self.ov.add_overlay(da)
            da.show()
            da.realize()
            da.get_window().ensure_native()
            da.hide()
            self.area = da
        if self.mp is None:
            self.mp = instance().media_player_new()
            self.mp.video_set_mouse_input(False)
            self.mp.video_set_key_input(False)
            self.mp.set_xwindow(self.area.get_window().get_xid())
            em = self.mp.event_manager()
            ev = vlc.EventType
            em.event_attach(ev.MediaPlayerPlaying, lambda e: GLib.idle_add(self._playing))
            em.event_attach(ev.MediaPlayerPaused, lambda e: GLib.idle_add(self.status))
            em.event_attach(ev.MediaPlayerBuffering, lambda e: setattr(self, "buffering", e.u.new_cache < 100))
            em.event_attach(ev.MediaPlayerEndReached, lambda e: GLib.idle_add(self._end))
            em.event_attach(ev.MediaPlayerEncounteredError, lambda e: GLib.idle_add(
                self.send, {"ev": "error", "msg": "VLC kann diese Datei nicht abspielen."}))
            em.event_attach(ev.MediaPlayerESAdded, lambda e: self.tracks_sent and GLib.timeout_add(300, self.tracks))

    def _click(self, _w, e):
        self.send({"ev": "dblclick" if e.type == Gdk.EventType._2BUTTON_PRESS else "click"})
        self.wv.grab_focus()
        return True

    def _playing(self):
        self.buffering = False
        if not self.tracks_sent:
            self.tracks_sent = True
            GLib.timeout_add(700, self.tracks)
        self.status()
        return False

    def _end(self):
        self.status()
        self.send({"ev": "end"})
        return False

    # ------------------------------------------------------------ Befehle der Oberfläche
    def handle(self, m):
        op = m.get("op")
        try:
            if op == "open":
                self.open(m.get("root") or "", m.get("path") or "", float(m.get("at") or 0), float(m.get("vol", 1)),
                          bool(m.get("muted")), float(m.get("rate") or 1))
            elif op == "rect":
                self.place(int(m.get("x", 0)), int(m.get("y", 0)), int(m.get("w", 0)), int(m.get("h", 0)), m.get("scale"))
            elif self.mp is None:
                return
            elif op == "play":
                self.bg(self.mp.play)
            elif op == "pause":
                self.bg(lambda: self.mp.set_pause(1))
            elif op == "seek":
                t = int(float(m.get("t") or 0) * 1000)
                self.bg(lambda: self.mp.is_seekable() and self.mp.set_time(t))
            elif op == "rate":
                v = float(m.get("v") or 1)
                self.bg(lambda: self.mp.set_rate(v))
            elif op == "vol":
                v, mu = int(float(m.get("v", 1)) * 100), bool(m.get("muted"))
                self.bg(lambda: (self.mp.audio_set_volume(v), self.mp.audio_set_mute(mu)))
            elif op == "audio":
                i = int(m.get("id", -1))
                self.bg(lambda: self.mp.audio_set_track(i))
            elif op == "sub":
                i = int(m.get("id", -1))
                self.bg(lambda: self.mp.video_set_spu(i))
            elif op == "stop":
                self.stop()
        except Exception as err:  # noqa: BLE001
            self.send({"ev": "error", "msg": f"VLC: {err}"})

    def source(self, root, path):
        """Datei auf diesem PC, offline verfügbare Kopie – sonst über die App vom Server (die reicht weiter)."""
        if localfs.is_local(root):
            return localfs.resolve(root, path)[1]
        off = self.app.offline
        lf = off.local_of(root, path)
        if off.state_of(root, path) and os.path.isfile(lf) and os.path.getsize(lf) > 0:
            return lf
        q = urllib.parse.urlencode({"root": root, "path": path, "vk": self.app.web.key})
        return f"http://127.0.0.1:{self.app.web.port}/web/api/fm/raw?{q}"

    def open(self, root, path, at, vol, muted, rate):
        self._ensure()
        self.gen += 1
        my = self.gen
        src = self.source(root, path)
        t0 = time.time()
        kind = "über die App vom Server" if src.startswith("http") else "Datei auf dem PC"
        self.send({"ev": "log", "msg": f"VLC öffnet ({kind})"})
        mp, inst = self.mp, instance()

        def go():
            if my != self.gen:
                return
            media = inst.media_new(src) if src.startswith("http") else inst.media_new_path(src)
            if at > 0.5:
                media.add_option(f":start-time={at:.1f}")
            self.tracks_sent, self.buffering = False, True
            mp.set_media(media)
            mp.play()
            mp.set_rate(rate)
            mp.audio_set_volume(int(vol * 100))
            mp.audio_set_mute(muted)
            GLib.idle_add(self.send, {"ev": "log", "msg": f"VLC gestartet nach {int((time.time() - t0) * 1000)} ms"})
        self.bg(go)
        if self.tick is None:
            self.tick = GLib.timeout_add(250, self._tick)

    def _tick(self):
        if self.mp is None:
            self.tick = None
            return False
        self.status()
        return True

    def place(self, x, y, w, h, scale):
        if self.area is None:
            return
        sf = self.wv.get_scale_factor() or 1   # die Oberfläche rechnet in Bildpunkten des Bildschirms
        x, y, w, h = x // sf, y // sf, w // sf, h // sf
        if w < 4 or h < 4:
            self.area.hide()
            return
        self.area.set_margin_start(max(0, x))
        self.area.set_margin_top(max(0, y))
        self.area.set_size_request(w, h)
        self.area.show()
        if self.mp is not None:
            ratio = f"{w}:{h}" if scale in ("fill", "stretch") else None
            key = f"{scale}|{ratio}"
            if key != self.last_scale:
                self.last_scale = key
                mp = self.mp
                self.bg(lambda: (mp.video_set_aspect_ratio(ratio if scale == "stretch" else None),
                                 mp.video_set_crop_geometry(ratio if scale == "fill" else None)))

    def status(self):
        mp = self.mp
        if mp is None:
            return False
        try:
            o = {"ev": "status", "t": max(0, mp.get_time()) / 1000.0, "len": max(0, mp.get_length()) / 1000.0,
                 "playing": bool(mp.is_playing()), "buffering": self.buffering, "paused": mp.get_state() == vlc.State.Paused}
            w, h = mp.video_get_size(0)
            if w:
                o["w"], o["h"] = w, h
        except Exception:  # noqa: BLE001
            return False
        self.send(o)
        return False

    def tracks(self):
        mp = self.mp
        if mp is None:
            return False

        def desc(lst):
            out = []
            for t in lst or []:
                tid, name = (t[0], t[1]) if isinstance(t, tuple) else (t.id, t.name)
                out.append({"id": tid, "name": name.decode("utf-8", "replace") if isinstance(name, bytes) else str(name or "")})
            return out
        try:
            self.send({"ev": "tracks", "audio": desc(mp.audio_get_track_description()), "sub": desc(mp.video_get_spu_description()),
                       "a": mp.audio_get_track(), "s": mp.video_get_spu()})
        except Exception:  # noqa: BLE001
            pass
        return False

    def stop(self):
        self.gen += 1
        if self.area is not None:
            self.area.hide()   # sofort weg – das eigentliche Anhalten läuft im Hintergrund
        if self.tick is not None:
            GLib.source_remove(self.tick)
            self.tick = None
        mp = self.mp
        if mp is not None:
            self.bg(mp.stop)


def js_send(run_js_one):
    """Hilfsfunktion: Ereignis an die Oberfläche eines Fensters."""
    return lambda o: run_js_one("window.__rpVlc && __rpVlc(" + json.dumps(o, ensure_ascii=False) + ")")
