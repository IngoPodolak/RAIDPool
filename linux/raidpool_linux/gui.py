"""Fenster (GTK + WebKit): dieselbe Oberfläche wie in der Windows-App, Orte dieses PCs und des Servers."""
import json
import os
import sys
import threading
import urllib.parse

import gi

gi.require_version("Gtk", "3.0")
try:
    gi.require_version("WebKit2", "4.1")
except ValueError:
    gi.require_version("WebKit2", "4.0")
from gi.repository import Gio, GLib, Gtk, WebKit2  # noqa: E402

from . import VERSION, desktop, jobs  # noqa: E402
from .conn import Server, Settings  # noqa: E402
from .gui_shim import shim  # noqa: E402
from . import vlchost  # noqa: E402
from .host import Host, path_to_target  # noqa: E402
from .httpd import App  # noqa: E402
from .offline import Offline  # noqa: E402

PORT = 51793   # fest, damit Einstellungen der Oberfläche (Favoriten, Ansicht …) erhalten bleiben
DATA = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "raidpool")




class RpApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="app.raidpool.Files", flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.windows = []
        self.started = False

    # ------------------------------------------------------------ Start
    def _start(self):
        if self.started:
            return
        self.started = True
        os.makedirs(DATA, exist_ok=True)
        self.settings = Settings()
        self.server = Server(self.settings)
        self.offline = Offline(self.server)
        self.web = App(self.settings, self.server, self.offline)
        try:
            self.web.start(PORT)
        except OSError:
            self.web.start(0)
        self.host = Host(self.web, self)
        self.web.host = lambda m: GLib.idle_add(self.host.handle, m)
        jobs.listeners.append(lambda lst: self.run_js("window.fmDevJobs&&fmDevJobs(" + json.dumps(lst, ensure_ascii=False) + ")"))
        self.offline.on_change = self.reload_all
        self.server.on_change.append(lambda online: self.reload_all())
        threading.Thread(target=self.server.resolve, kwargs={"force": True}, daemon=True).start()
        mgr = WebKit2.WebsiteDataManager(base_data_directory=os.path.join(DATA, "webkit"),
                                         base_cache_directory=os.path.join(DATA, "webkit-cache"))
        mgr.get_cookie_manager().set_persistent_storage(os.path.join(DATA, "cookies.sqlite"),
                                                        WebKit2.CookiePersistentStorage.SQLITE)
        self.ctx = WebKit2.WebContext.new_with_website_data_manager(mgr)
        self.ctx.connect("download-started", self._download)
        threading.Thread(target=self._check_update, daemon=True).start()
        if self.settings.get("autostart") is None and not os.environ.get("RAIDPOOL_SMOKE"):
            desktop.set_autostart(True)   # Standard: beim Anmelden starten, damit der Abgleich weiterläuft
            self.settings.set(autostart=True)
        self.held = False
        self.tray = None
        self.web.on_autostart = lambda on: GLib.idle_add(self._background, on)
        self._background(desktop.autostart_enabled())
        try:   # Hell/Dunkel des Systems übernehmen, auch wenn es sich ändert
            gs = Gio.Settings.new("org.gnome.desktop.interface")
            gs.connect("changed", lambda *_: self.push_theme())
            self._gs = gs
        except Exception:  # noqa: BLE001
            pass

    def do_command_line(self, cl):
        self._start()
        args = cl.get_arguments()[1:]
        if "--background" in args:
            self._background(True)
            return 0
        if "--quit" in args:
            self.quit()
            return 0
        if "--admin" in args:
            self.open_window("/web/index.html?app=admin")
            return 0
        if "--setup" in args or (not self.settings.paired and not args and not self.settings.get("skip_setup")
                                 and not os.environ.get("RAIDPOOL_SMOKE")):
            self.open_window("/setup")
            return 0
        targets = [a for a in args if not a.startswith("--")]
        opened = False
        for a in targets:
            t = path_to_target(a)
            if t:
                self.open_files(t[0], t[1], t[2])
                opened = True
        if not opened:
            self.open_files(None, None)
        return 0

    # ------------------------------------------------------------ Im Hintergrund weiterlaufen (Autostart, Symbol)
    def _background(self, on):
        if on and not self.held:
            self.hold()   # Fenster zu → Programm läuft weiter (Abgleich)
            self.held = True
        elif not on and self.held:
            self.release()
            self.held = False
        self._tray(on)
        return False

    def _tray(self, on):
        if not on:
            if self.tray:
                self.tray.set_status(self._ind.IndicatorStatus.PASSIVE)
            return
        if self.tray:
            self.tray.set_status(self._ind.IndicatorStatus.ACTIVE)
            return
        ind = None
        for name in ("AyatanaAppIndicator3", "AppIndicator3"):
            try:
                gi.require_version(name, "0.1")
                ind = __import__("gi.repository." + name, fromlist=[name])
                break
            except (ValueError, ImportError):
                continue
        if ind is None:
            return   # ohne Erweiterung für Symbole oben rechts: läuft unsichtbar weiter
        self._ind = ind
        t = ind.Indicator.new("raidpool", "raidpool", ind.IndicatorCategory.APPLICATION_STATUS)
        t.set_status(ind.IndicatorStatus.ACTIVE)
        t.set_title("RAIDPool")
        menu = Gtk.Menu()
        for label, fn in (("Dateimanager öffnen", lambda *_: self.open_files()),
                          ("RAIDPool verwalten", lambda *_: self.open_window("/web/index.html?app=admin")),
                          ("Offline-Ordner jetzt abgleichen", lambda *_: threading.Thread(target=self.offline.sync, daemon=True).start()),
                          ("Einstellungen und Koppeln …", lambda *_: self.open_window("/setup")),
                          (None, None), ("Beenden", lambda *_: self.quit())):
            it = Gtk.SeparatorMenuItem() if label is None else Gtk.MenuItem(label=label)
            if fn:
                it.connect("activate", fn)
            menu.append(it)
        menu.show_all()
        t.set_menu(menu)
        self.tray = t

    # ------------------------------------------------------------ Aktualisieren
    def _check_update(self):
        from . import updater  # noqa: PLC0415
        try:
            new = updater.check()
        except Exception:  # noqa: BLE001
            return
        if new and new[0] != self.settings.get("skip_version"):
            GLib.idle_add(self._ask_update, new)

    def _ask_update(self, new):
        from . import updater  # noqa: PLC0415
        win = self.get_active_window()
        d = Gtk.MessageDialog(transient_for=win, modal=True, message_type=Gtk.MessageType.INFO,
                              buttons=Gtk.ButtonsType.NONE, text=f"RAIDPool {new[0]} ist da")
        d.format_secondary_text((new[2] or "")[:600] + "\n\nJetzt installieren? Linux fragt dafür nach deinem Passwort.")
        d.add_buttons("Später", Gtk.ResponseType.CANCEL, "Diese Version auslassen", 2, "Installieren", Gtk.ResponseType.OK)
        r = d.run()
        d.destroy()
        if r == 2:
            self.settings.set(skip_version=new[0])
        if r != Gtk.ResponseType.OK:
            return False

        def go():
            try:
                updater.install(new[1])
                self.toast(f"RAIDPool {new[0]} installiert – wird beim nächsten Start verwendet")
            except Exception as err:  # noqa: BLE001
                self.toast(f"Aktualisieren fehlgeschlagen: {err}")
        threading.Thread(target=go, daemon=True).start()
        return False

    # ------------------------------------------------------------ Fenster
    def open_files(self, root=None, path=None, select=None):
        q = {"solo": "files"}
        if root:
            q["root"] = root
            if path:
                q["path"] = path
        if select:
            q["select"] = select
        self.open_window("/web/index.html?" + urllib.parse.urlencode(q))

    def open_window(self, path="/"):
        ucm = WebKit2.UserContentManager()
        vlc_ok = vlchost.available()
        ucm.add_script(WebKit2.UserScript.new(shim(vlc_ok), WebKit2.UserContentInjectedFrames.TOP_FRAME,
                                              WebKit2.UserScriptInjectionTime.START, None, None))
        ucm.register_script_message_handler("rp")
        wv = WebKit2.WebView(web_context=self.ctx, user_content_manager=ucm)
        ucm.connect("script-message-received::rp", lambda u, r: self._msg(u, r, wv))
        s = wv.get_settings()
        s.set_enable_developer_extras(True)
        s.set_media_playback_requires_user_gesture(False)
        s.set_javascript_can_access_clipboard(True)
        s.set_enable_back_forward_navigation_gestures(True)
        theme = desktop.theme()
        bg = "#202020" if theme["dark"] else "#f3f3f3"
        try:
            from gi.repository import Gdk  # noqa: PLC0415
            c = Gdk.RGBA()
            c.parse(bg)
            wv.set_background_color(c)
        except Exception:  # noqa: BLE001
            pass
        win = Gtk.ApplicationWindow(application=self)
        win.set_default_size(1400, 900)
        win.set_icon_name("raidpool")
        win.set_title("Dateimanager" if "solo=files" in path else "RAIDPool")
        ov = Gtk.Overlay()
        ov.add(wv)
        win.add(ov)
        wv._rp_overlay = ov
        wv._rp_vlc = None
        wv.connect("notify::title", lambda v, _p: win.set_title(self._title(v.get_title(), path)))
        wv.connect("load-changed", self._loaded)
        wv.connect("decide-policy", self._policy)
        wv.connect("create", self._create)
        win.connect("destroy", lambda *_: self._closed(win, wv))
        self.windows.append((win, wv))
        wv.load_uri(self.web.url(path))
        win.show_all()
        win.present()
        return win

    def _closed(self, win, wv):
        if wv._rp_vlc:
            wv._rp_vlc.stop()
        if (win, wv) in self.windows:
            self.windows.remove((win, wv))

    def _vlc(self, wv):
        if wv._rp_vlc is None:
            wv._rp_vlc = vlchost.VlcHost(wv._rp_overlay, wv, self, vlchost.js_send(lambda c: self._js(wv, c)))
        return wv._rp_vlc

    @staticmethod
    def _title(t, path):
        app = "Dateimanager" if "solo=files" in path else "RAIDPool"
        return app if not t or t == "RAIDPool" else f"{t} – {app}"

    def _msg(self, _ucm, res, wv):
        try:
            v = res.get_js_value() if hasattr(res, "get_js_value") else res
            m = json.loads(v.to_string())
        except Exception:  # noqa: BLE001
            return
        if m.get("cmd") == "vlc":
            if vlchost.available():
                self._vlc(wv).handle(m)
            return
        self.host.handle(m)

    def _loaded(self, wv, ev):
        if ev == WebKit2.LoadEvent.STARTED and wv._rp_vlc:
            wv._rp_vlc.stop()
        if ev == WebKit2.LoadEvent.FINISHED and os.environ.get("RAIDPOOL_SMOKE") and not getattr(self, "_smoked", False):
            self._smoked = True
            GLib.timeout_add(5000, self._smoke, wv)
        if ev == WebKit2.LoadEvent.FINISHED:
            self._js(wv, "window.rpHostTheme&&rpHostTheme(" + json.dumps(desktop.theme()) + ")")
            self._js(wv, "window.fmDevJobs&&fmDevJobs(" + json.dumps(jobs.snapshot(), ensure_ascii=False) + ")")

    def _ours(self, uri):
        return uri.startswith(f"http://127.0.0.1:{self.web.port}/")

    def _policy(self, wv, decision, kind):
        if kind == WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION:
            uri = decision.get_navigation_action().get_request().get_uri()
            decision.ignore()
            if self._ours(uri):
                u = urllib.parse.urlsplit(uri)
                self.open_window(u.path + ("?" + u.query if u.query else ""))
            else:
                desktop.open_with_system(uri)
            return True
        if kind == WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
            uri = decision.get_navigation_action().get_request().get_uri()
            if not self._ours(uri) and not uri.startswith(("about:", "blob:", "data:")):
                decision.ignore()
                desktop.open_with_system(uri)   # Links nach draußen im Browser
                return True
        if kind == WebKit2.PolicyDecisionType.RESPONSE:
            try:
                cd = decision.get_response().get_http_headers().get_one("Content-Disposition") or ""
            except Exception:  # noqa: BLE001
                cd = ""
            if "attachment" in cd.lower() or not decision.is_mime_type_supported():
                decision.download()
                return True
        return False

    def _create(self, wv, action):
        uri = action.get_request().get_uri()
        if self._ours(uri):
            u = urllib.parse.urlsplit(uri)
            self.open_window(u.path + ("?" + u.query if u.query else ""))
        elif uri and not uri.startswith("about:"):
            desktop.open_with_system(uri)
        return None

    def _download(self, _ctx, dl):
        def dest(d, name):
            folder = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD) or os.path.expanduser("~/Downloads")
            os.makedirs(folder, exist_ok=True)
            p = os.path.join(folder, os.path.basename(name) or "Download")
            stem, ext = os.path.splitext(p)
            k = 2
            while os.path.exists(p):
                p = f"{stem} ({k}){ext}"
                k += 1
            d.set_destination("file://" + urllib.parse.quote(p))   # WebKit2 4.0/4.1: Adresse, nicht Pfad
            d.connect("finished", lambda *_: self.toast(f"„{os.path.basename(p)}“ in Downloads gespeichert"))
            return True
        dl.connect("decide-destination", dest)

    # ------------------------------------------------------------ für Host/Server
    def window_cmd(self, a):
        win = self.get_active_window()
        if not win:
            return
        if a == "min":
            win.iconify()
        elif a == "max":
            win.unmaximize() if win.is_maximized() else win.maximize()
        elif a == "close":
            win.close()

    def _smoke(self, wv):
        """Selbsttest beim Bauen: Oberfläche geladen, Orte dieses PCs sichtbar? Ergebnis in eine Datei, dann beenden."""
        code = "JSON.stringify({fm: !!window.fmGoto, linux: !!window.rpLinux, places: document.querySelectorAll('.fm-side [data-root^=\"local:\"]').length, title: document.title})"

        def done(v, res, _u=None):
            try:
                if hasattr(v, "evaluate_javascript_finish"):
                    out = v.evaluate_javascript_finish(res).to_string()
                else:
                    out = v.run_javascript_finish(res).get_js_value().to_string()
            except Exception as err:  # noqa: BLE001
                out = json.dumps({"error": str(err)})
            res_ = json.loads(out) if out.startswith("{") else {"raw": out}
            res_["vlc"] = vlchost.available()
            test = os.path.join(os.path.expanduser("~"), "Musik", "rp-test.wav")
            if res_["vlc"] and os.path.exists(test):   # VLC wirklich abspielen lassen
                self._vlc(wv).handle({"cmd": "vlc", "op": "open", "root": "local:music", "path": "rp-test.wav", "vol": 0})

                def check():
                    mp = wv._rp_vlc.mp
                    res_["vlc_playing"] = bool(mp and mp.is_playing())
                    res_["vlc_len"] = mp.get_length() if mp else 0
                    self._smoke_write(res_)
                    return False
                GLib.timeout_add(4000, check)
            else:
                self._smoke_write(res_)
        if hasattr(wv, "evaluate_javascript"):
            wv.evaluate_javascript(code, -1, None, None, None, done, None)
        else:
            wv.run_javascript(code, None, done, None)
        return False

    def _smoke_write(self, res):
        with open(os.environ["RAIDPOOL_SMOKE"], "w", encoding="utf-8") as fh:
            json.dump(res, fh)
        self.quit()

    @staticmethod
    def _js(wv, code):
        try:
            if hasattr(wv, "evaluate_javascript"):
                wv.evaluate_javascript(code, -1, None, None, None, None, None)
            else:
                wv.run_javascript(code, None, None, None)
        except Exception:  # noqa: BLE001
            pass

    def run_js(self, code):
        def go():
            for _w, wv in list(self.windows):
                self._js(wv, code)
            return False
        GLib.idle_add(go)

    def push_theme(self):
        self.run_js("window.rpHostTheme&&rpHostTheme(" + json.dumps(desktop.theme()) + ")")

    def reload_all(self):
        self.run_js("window.fmReloadAll&&fmReloadAll()")

    def toast(self, msg):
        self.run_js("window.toast&&toast(" + json.dumps(msg, ensure_ascii=False) + ")")


def main():
    GLib.set_prgname("raidpool")
    GLib.set_application_name("RAIDPool")
    sys.exit(RpApp().run(sys.argv))
