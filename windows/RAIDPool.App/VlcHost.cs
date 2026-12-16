using System;
using System.Drawing;
using System.IO;
using System.Diagnostics;
using System.Linq;
using System.Text.Json.Nodes;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using LibVLCSharp.Shared;
using LibVLCSharp.WinForms;
using Microsoft.Web.WebView2.WinForms;

namespace RAIDPoolApp
{
    /// <summary>VLC als Unterbau des RAIDPool-Players: Das Bild liegt genau über der Bildfläche der Weboberfläche,
    /// die Bedienleiste (darunter) bleibt die von RAIDPool. Spielt MKV, AVI, HEVC, DTS, AC3 … direkt –
    /// Dateien auf diesem PC, offline verfügbare Kopien, zu Hause über die Freigabe, sonst über die App vom Server.</summary>
    sealed class VlcHost
    {
        static LibVLC vlc;
        readonly Form form;
        readonly WebView2 web;
        MediaPlayer mp;
        VideoView view;
        readonly System.Windows.Forms.Timer tick = new System.Windows.Forms.Timer { Interval = 250 };
        bool buffering, tracksSent;
        int gen;
        // Alle VLC-Aufrufe laufen nacheinander auf einem eigenen Faden – Stop/Play können dauern und dürfen die
        // Oberfläche nie blockieren (sonst hängt die ganze App, z. B. beim Zurückgehen)
        readonly SemaphoreSlim queue = new SemaphoreSlim(1, 1);
        static volatile string lastOp = "";
        long openTick;
        static readonly string DiagFile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "RAIDPool", "diag.log");
        static readonly object diagLock = new object();

        public VlcHost(Form f, WebView2 w)
        {
            form = f; web = w;
            tick.Tick += (s, e) => Status();
            f.FormClosing += (s, e) => { tick.Stop(); var p = mp; if (p != null) Task.Run(() => { try { p.Stop(); } catch { } }); };
            AppDomain.CurrentDomain.UnhandledException += (s, e) => Local("Absturz: " + e.ExceptionObject);
            StartWatchdog();
            _ = Task.Delay(8000).ContinueWith(_ => CoreAsync());   // VLC im Hintergrund vorbereiten
        }

        /// <summary>Ereignis ins Diagnose-Protokoll (landet über die Weboberfläche auf dem Server).</summary>
        void Log(string msg) => Ui(() => Send(new JsonObject { ["ev"] = "log", ["msg"] = msg }));

        /// <summary>Nur lokal merken (wenn die Oberfläche gerade nicht kann) – wird beim nächsten Seitenaufbau nachgereicht.</summary>
        static void Local(string msg)
        {
            try
            {
                lock (diagLock)
                {
                    Directory.CreateDirectory(Path.GetDirectoryName(DiagFile));
                    File.AppendAllText(DiagFile, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff") + " " + msg.Replace("\r", "").Replace("\n", " ⏎ ") + Environment.NewLine);
                }
            }
            catch { }
        }

        /// <summary>Gemerkte Einträge (Hänger, Abstürze) an die Weboberfläche geben.</summary>
        public void FlushLocal()
        {
            string[] lines;
            try { lock (diagLock) { if (!File.Exists(DiagFile)) return; lines = File.ReadAllLines(DiagFile); File.Delete(DiagFile); } }
            catch { return; }
            foreach (var l in lines.TakeLast(200)) Send(new JsonObject { ["ev"] = "log", ["msg"] = "früher: " + l });
        }

        /// <summary>Wächter: reagiert die Oberfläche mehr als 3 s nicht, wird das mit der letzten VLC-Aktion notiert.</summary>
        void StartWatchdog()
        {
            long pong = Environment.TickCount64;
            var t = new Thread(() =>
            {
                long hungSince = 0;
                while (!form.IsDisposed)
                {
                    Thread.Sleep(1000);
                    try { if (form.IsHandleCreated) form.BeginInvoke(new Action(() => pong = Environment.TickCount64)); } catch { }
                    long now = Environment.TickCount64, late = now - Interlocked.Read(ref pong);
                    if (late > 3000 && hungSince == 0) { hungSince = now - late; Local($"Oberfläche hängt (seit {late / 1000} s) – letzte VLC-Aktion: {lastOp}"); }
                    else if (late < 1500 && hungSince != 0)
                    {
                        var d = (now - hungSince) / 1000.0; hungSince = 0;
                        Local($"Oberfläche wieder frei nach {d:0.0} s – letzte VLC-Aktion: {lastOp}");
                        Ui(FlushLocal);
                    }
                }
            }) { IsBackground = true, Name = "RAIDPool-Wächter" };
            t.Start();
        }

        /// <summary>VLC-Aufruf im Hintergrund, der Reihe nach; dauert er lange, wird das notiert.</summary>
        void Bg(string what, Action a)
        {
            Task.Run(async () =>
            {
                await queue.WaitAsync();
                var sw = Stopwatch.StartNew();
                lastOp = what + " (läuft)";
                try { a(); }
                catch (Exception e) { Log($"VLC {what}: Fehler {e.Message}"); }
                finally
                {
                    queue.Release();
                    lastOp = what;
                    if (sw.ElapsedMilliseconds > 400) Log($"VLC {what} dauerte {sw.ElapsedMilliseconds} ms");
                }
            });
        }

        void Send(JsonObject o)
        {
            try { _ = web.CoreWebView2?.ExecuteScriptAsync("window.__rpVlc && __rpVlc(" + o.ToJsonString() + ")"); } catch { }
        }

        void Ui(Action a) { try { if (!form.IsDisposed) form.BeginInvoke(a); } catch { } }

        public void Handle(JsonNode m)
        {
            try { HandleInner(m); }
            catch (Exception e) { Send(new JsonObject { ["ev"] = "error", ["msg"] = "VLC: " + e.Message }); }
        }

        void HandleInner(JsonNode m)
        {
            string op = m?["op"]?.ToString();
            double D(string k, double d = 0) { try { return m?[k]?.GetValue<double>() ?? d; } catch { return d; } }
            int I(string k) { try { return m?[k]?.GetValue<int>() ?? 0; } catch { return (int)D(k); } }
            bool B(string k) { try { return m?[k]?.GetValue<bool>() ?? false; } catch { return false; } }
            switch (op)
            {
                case "open": _ = OpenSafe(m?["root"]?.ToString(), m?["path"]?.ToString(), D("at"), D("vol", 1), B("muted"), (float)D("rate", 1)); break;
                case "rect": Place(I("x"), I("y"), I("w"), I("h")); Scale(m?["scale"]?.ToString(), I("w"), I("h")); break;
                case "play": { var p = mp; if (p != null) Bg("play", () => p.Play()); break; }
                case "pause": { var p = mp; if (p != null) Bg("pause", () => p.SetPause(true)); break; }
                case "seek": { var p = mp; long t = (long)(D("t") * 1000); if (p != null) Bg("seek", () => { if (p.IsSeekable) p.Time = t; }); break; }
                case "rate": { var p = mp; float v = (float)D("v", 1); if (p != null) Bg("rate", () => p.SetRate(v)); break; }
                case "vol": { var p = mp; int v = (int)(D("v", 1) * 100); bool mu = B("muted"); if (p != null) Bg("vol", () => { p.Volume = v; p.Mute = mu; }); break; }
                case "audio": { var p = mp; int id = I("id"); if (p != null) Bg("audio", () => p.SetAudioTrack(id)); break; }
                case "sub": { var p = mp; int id = I("id"); if (p != null) Bg("sub", () => p.SetSpu(id)); break; }
                case "stop": Stop(); break;
            }
        }

        /// <summary>libvlc liegt neben der App (libvlc\win-x64 mit plugins) – im Einzeldatei-Paket findet LibVLCSharp es nicht selbst.</summary>
        static void InitCore()
        {
            var b = AppContext.BaseDirectory;
            foreach (var d in new[] { Path.Combine(b, "libvlc", "win-x64"), Path.Combine(b, "libvlc", "x64"), b })
                if (File.Exists(Path.Combine(d, "libvlc.dll"))) { LibVLCSharp.Shared.Core.Initialize(d); return; }
            LibVLCSharp.Shared.Core.Initialize();
        }

        // VLC einmalig starten – das liest beim ersten Mal alle Programmteile ein und kann lange dauern.
        // Darum nie auf dem Fenster-Faden und schon kurz nach dem App-Start im Hintergrund vorbereiten.
        static Task<LibVLC> coreTask;
        static readonly object coreLock = new object();
        Task<LibVLC> CoreAsync()
        {
            lock (coreLock)
                return coreTask ??= Task.Run(() =>
                {
                    var sw = Stopwatch.StartNew();
                    InitCore();
                    var l = new LibVLC("--http-reconnect", "--network-caching=1500", "--file-caching=600", "--audio-time-stretch", "--sub-autodetect-file");
                    Log($"VLC vorbereitet in {sw.ElapsedMilliseconds} ms ({l.Version})");
                    return l;
                });
        }
        LibVLC Core() => CoreAsync().GetAwaiter().GetResult();

        void Ensure()
        {
            if (vlc == null) vlc = Core();
            if (mp == null)
            {
                mp = new MediaPlayer(vlc) { EnableMouseInput = false, EnableKeyInput = false };
                mp.Playing += (s, e) => Ui(() => { if (openTick > 0) { Log($"VLC spielt nach {Environment.TickCount64 - openTick} ms"); openTick = 0; } buffering = false; if (!tracksSent) { tracksSent = true; Task.Delay(700).ContinueWith(_ => Ui(Tracks)); } Status(); });
                mp.Paused += (s, e) => Ui(Status);
                mp.Buffering += (s, e) => { buffering = e.Cache < 100f; };
                mp.ESAdded += (s, e) => { if (tracksSent) Task.Delay(300).ContinueWith(_ => Ui(Tracks)); };
                mp.EndReached += (s, e) => Ui(() => { Status(); Send(new JsonObject { ["ev"] = "end" }); });
                mp.EncounteredError += (s, e) => Ui(() => { Log("VLC meldet Fehler beim Abspielen"); Send(new JsonObject { ["ev"] = "error", ["msg"] = "VLC kann diese Datei nicht abspielen." }); });
            }
            if (view == null)
            {
                view = new VideoView { BackColor = Color.Black, MediaPlayer = mp, Visible = false };
                view.MouseClick += (s, e) => { if (e.Button == MouseButtons.Left) Send(new JsonObject { ["ev"] = "click" }); web.Focus(); };
                view.MouseDoubleClick += (s, e) => { if (e.Button == MouseButtons.Left) Send(new JsonObject { ["ev"] = "dblclick" }); web.Focus(); };
                form.Controls.Add(view);
                view.BringToFront();
                _ = view.Handle;   // Fenster sofort anlegen, damit VLC hineinzeichnet (nicht in ein eigenes Fenster)
            }
        }

        async Task OpenSafe(string root, string path, double at, double vol, bool muted, float rate)
        {
            try { await Open(root, path, at, vol, muted, rate); }
            catch (Exception e) { Ui(() => Send(new JsonObject { ["ev"] = "error", ["msg"] = "VLC: " + e.Message })); }
        }

        async Task Open(string root, string path, double at, double vol, bool muted, float rate)
        {
            if (vlc == null) { var w = Stopwatch.StartNew(); vlc = await CoreAsync(); if (w.ElapsedMilliseconds > 300) Log($"auf VLC gewartet: {w.ElapsedMilliseconds} ms"); }
            Ensure();
            int my = ++gen;
            openTick = Environment.TickCount64;
            var sw = Stopwatch.StartNew();
            string src = await Source(root ?? "", path ?? "");
            string kind = src.StartsWith("http") ? "über die App vom Server" : src.StartsWith(@"\\") ? "Freigabe" : "Datei auf dem PC";
            Log($"VLC öffnet ({kind}, Quelle in {sw.ElapsedMilliseconds} ms gefunden)");
            if (my != gen || mp == null) return;
            var p = mp; var lib = vlc;
            Bg("öffnen", () =>
            {
                if (my != gen) return;
                using var media = src.StartsWith("http") ? new Media(lib, new Uri(src)) : new Media(lib, src, FromType.FromPath);
                if (at > 0.5) media.AddOption(":start-time=" + at.ToString("0.0", System.Globalization.CultureInfo.InvariantCulture));
                tracksSent = false; buffering = true;
                p.Play(media);
                p.SetRate(rate);
                p.Volume = (int)(vol * 100); p.Mute = muted;
            });
            tick.Start();
        }

        string lastScale = "";
        /// <summary>Füllen = Rand abschneiden, Strecken = auf die ganze Fläche verzerren, sonst Seitenverhältnis behalten.</summary>
        void Scale(string sc, int w, int h)
        {
            var p = mp; if (p == null || w < 4 || h < 4) return;
            string ratio = (sc == "fill" || sc == "stretch") ? w + ":" + h : null;
            string key = sc + "|" + ratio; if (key == lastScale) return; lastScale = key;
            try
            {
                p.AspectRatio = sc == "stretch" ? ratio : null;
                p.CropGeometry = sc == "fill" ? ratio : null;
            }
            catch { }
        }

        void Place(int x, int y, int w, int h)
        {
            if (view == null) return;
            if (w < 4 || h < 4) { view.Visible = false; return; }
            view.Bounds = new Rectangle(web.Left + x, web.Top + y, w, h);
            view.Visible = true;
            view.BringToFront();
        }

        int statusBusy;

        void Status()
        {
            var p = mp;
            if (p == null || form.IsDisposed || Interlocked.Exchange(ref statusBusy, 1) == 1) return;
            Task.Run(() =>   // Werte im Hintergrund lesen – VLC kann dabei kurz blockieren
            {
                try
                {
                    var o = new JsonObject
                    {
                        ["ev"] = "status", ["t"] = p.Time / 1000.0, ["len"] = p.Length / 1000.0, ["playing"] = p.IsPlaying,
                        ["buffering"] = buffering, ["paused"] = p.State == VLCState.Paused
                    };
                    try { uint w = 0, h = 0; if (p.Size(0, ref w, ref h) && w > 0) { o["w"] = (int)w; o["h"] = (int)h; } } catch { }
                    Ui(() => Send(o));
                }
                catch { }
                finally { Interlocked.Exchange(ref statusBusy, 0); }
            });
        }

        void Tracks()
        {
            var p = mp;
            if (p == null || form.IsDisposed) return;
            Task.Run(() => { try { TracksInner(p); } catch { } });
        }

        void TracksInner(MediaPlayer mp)
        {
            var a = new JsonArray(); foreach (var t in mp.AudioTrackDescription ?? Array.Empty<LibVLCSharp.Shared.Structures.TrackDescription>()) a.Add(new JsonObject { ["id"] = t.Id, ["name"] = t.Name ?? "" });
            var s = new JsonArray(); foreach (var t in mp.SpuDescription ?? Array.Empty<LibVLCSharp.Shared.Structures.TrackDescription>()) s.Add(new JsonObject { ["id"] = t.Id, ["name"] = t.Name ?? "" });
            var o = new JsonObject { ["ev"] = "tracks", ["audio"] = a, ["sub"] = s, ["a"] = mp.AudioTrack, ["s"] = mp.Spu };
            Ui(() => Send(o));
        }

        public void Stop()
        {
            gen++;
            tick.Stop();
            openTick = 0;
            if (view != null) view.Visible = false;   // sofort weg – das eigentliche Anhalten läuft im Hintergrund
            var p = mp; if (p != null) Bg("stopp", () => p.Stop());
        }

        /// <summary>Quelle: Datei auf diesem PC, offline verfügbare Kopie, Freigabe (zu Hause) oder über die App vom Server.</summary>
        static async Task<string> Source(string root, string path)
        {
            if (LocalFs.IsLocal(root)) { var w = LocalFs.WinPathOf(root, path); if (w != null) return w; }
            try { var l = Offline.LocalOf(root, path); if (l != null && File.Exists(l) && new FileInfo(l).Length > 0 && (File.GetAttributes(l) & (FileAttributes)0x400000) == 0) return l; } catch { }
            try
            {
                if (AppMain.Api.IsLocal && !AppMain.Api.ViaHa)
                {
                    var u = (await AppMain.Api.Get("/api/fm/unc?root=" + Uri.EscapeDataString(root) + "&path=" + Uri.EscapeDataString(path)))?["unc"]?.ToString();
                    if (!string.IsNullOrEmpty(u) && Util.ExistsQuick(u, 1500)) return u;
                }
            }
            catch { }
            return StreamProxy.Url("/api/fm/raw?root=" + Uri.EscapeDataString(root) + "&path=" + Uri.EscapeDataString(path));
        }
    }
}
