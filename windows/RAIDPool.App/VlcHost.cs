using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text.Json.Nodes;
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
        readonly Timer tick = new Timer { Interval = 250 };
        bool buffering, tracksSent;
        int gen;

        public VlcHost(Form f, WebView2 w)
        {
            form = f; web = w;
            tick.Tick += (s, e) => Status();
            f.FormClosing += (s, e) => { tick.Stop(); try { mp?.Stop(); } catch { } };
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
                case "rect": Place(I("x"), I("y"), I("w"), I("h")); break;
                case "play": mp?.Play(); break;
                case "pause": mp?.SetPause(true); break;
                case "seek": if (mp != null && mp.IsSeekable) mp.Time = (long)(D("t") * 1000); break;
                case "rate": mp?.SetRate((float)D("v", 1)); break;
                case "vol": if (mp != null) { mp.Volume = (int)(D("v", 1) * 100); mp.Mute = B("muted"); } break;
                case "audio": mp?.SetAudioTrack(I("id")); break;
                case "sub": mp?.SetSpu(I("id")); break;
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

        void Ensure()
        {
            if (vlc == null) { InitCore(); vlc = new LibVLC("--http-reconnect", "--network-caching=1500", "--file-caching=600", "--audio-time-stretch", "--sub-autodetect-file"); }
            if (mp == null)
            {
                mp = new MediaPlayer(vlc) { EnableMouseInput = false, EnableKeyInput = false };
                mp.Playing += (s, e) => Ui(() => { buffering = false; if (!tracksSent) { tracksSent = true; Task.Delay(700).ContinueWith(_ => Ui(Tracks)); } Status(); });
                mp.Paused += (s, e) => Ui(Status);
                mp.Buffering += (s, e) => { buffering = e.Cache < 100f; };
                mp.ESAdded += (s, e) => { if (tracksSent) Task.Delay(300).ContinueWith(_ => Ui(Tracks)); };
                mp.EndReached += (s, e) => Ui(() => { Status(); Send(new JsonObject { ["ev"] = "end" }); });
                mp.EncounteredError += (s, e) => Ui(() => Send(new JsonObject { ["ev"] = "error", ["msg"] = "VLC kann diese Datei nicht abspielen." }));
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
            Ensure();
            int my = ++gen;
            string src = await Source(root ?? "", path ?? "");
            if (my != gen || mp == null) return;
            using var media = src.StartsWith("http") ? new Media(vlc, new Uri(src)) : new Media(vlc, src, FromType.FromPath);
            if (at > 0.5) media.AddOption(":start-time=" + at.ToString("0.0", System.Globalization.CultureInfo.InvariantCulture));
            tracksSent = false; buffering = true;
            mp.Play(media);
            mp.SetRate(rate);
            mp.Volume = (int)(vol * 100); mp.Mute = muted;
            tick.Start();
        }

        void Place(int x, int y, int w, int h)
        {
            if (view == null) return;
            if (w < 4 || h < 4) { view.Visible = false; return; }
            view.Bounds = new Rectangle(web.Left + x, web.Top + y, w, h);
            view.Visible = true;
            view.BringToFront();
        }

        void Status()
        {
            if (mp == null || form.IsDisposed) return;
            try { StatusInner(); } catch { }
        }

        void StatusInner()
        {
            var o = new JsonObject
            {
                ["ev"] = "status", ["t"] = mp.Time / 1000.0, ["len"] = mp.Length / 1000.0, ["playing"] = mp.IsPlaying,
                ["buffering"] = buffering, ["paused"] = mp.State == VLCState.Paused
            };
            try { uint w = 0, h = 0; if (mp.Size(0, ref w, ref h) && w > 0) { o["w"] = (int)w; o["h"] = (int)h; } } catch { }
            Send(o);
        }

        void Tracks()
        {
            if (mp == null || form.IsDisposed) return;
            try { TracksInner(); } catch { }
        }

        void TracksInner()
        {
            var a = new JsonArray(); foreach (var t in mp.AudioTrackDescription ?? Array.Empty<LibVLCSharp.Shared.Structures.TrackDescription>()) a.Add(new JsonObject { ["id"] = t.Id, ["name"] = t.Name ?? "" });
            var s = new JsonArray(); foreach (var t in mp.SpuDescription ?? Array.Empty<LibVLCSharp.Shared.Structures.TrackDescription>()) s.Add(new JsonObject { ["id"] = t.Id, ["name"] = t.Name ?? "" });
            Send(new JsonObject { ["ev"] = "tracks", ["audio"] = a, ["sub"] = s, ["a"] = mp.AudioTrack, ["s"] = mp.Spu });
        }

        public void Stop()
        {
            gen++;
            tick.Stop();
            try { mp?.Stop(); } catch { }
            if (view != null) view.Visible = false;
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
