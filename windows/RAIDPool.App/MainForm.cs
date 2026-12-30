using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text.Json.Nodes;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace RAIDPoolApp
{
    /// <summary>Ein RAIDPool-Fenster: die komplette Oberfläche (Dateimanager, Duplizierung, Duplikate …).
    /// Mehrere Fenster gleichzeitig möglich.</summary>
    public class MainForm : Form
    {
        readonly WebView2 web = new WebView2 { Dock = DockStyle.Fill };
        readonly string startPath;
        static CoreWebView2Environment env;

        public MainForm(string path = "/")
        {
            startPath = string.IsNullOrEmpty(path) ? "/" : path;
            // zwei Programme: Dateimanager (?solo=files) und RAIDPool-Verwaltung (?app=admin)
            IsFiles = startPath.Contains("solo=files");
            if (!IsFiles && !startPath.Contains("app=admin")) startPath += (startPath.Contains("?") ? "&" : "?") + "app=admin";
            Text = IsFiles ? "Dateimanager" : "RAIDPool";
            Icon = IsFiles ? AppMain.FilesIcon : AppMain.AppIcon;
            var wa = Screen.PrimaryScreen.WorkingArea;
            Size = new Size(Math.Min(1500, wa.Width - 80), Math.Min(950, wa.Height - 60));
            StartPosition = FormStartPosition.CenterScreen;
            MinimumSize = new Size(640, 420);
            BackColor = WinTheme.Dark ? Color.FromArgb(32, 32, 32) : Color.FromArgb(243, 243, 243);
            web.DefaultBackgroundColor = BackColor;
            Controls.Add(web);
            Load += async (_, __) => await Init();
            HandleCreated += (_, __) =>
            {
                Dwm.Apply(Handle); TaskbarId.Apply(Handle, IsFiles);
                if (Frameless) SetWindowPos(Handle, IntPtr.Zero, 0, 0, 0, 0, 0x0027);   // SWP_FRAMECHANGED|NOMOVE|NOSIZE|NOZORDER
            };
        }

        public bool IsFiles { get; }
        VlcHost vlcHost;

        /// <summary>Medien vom Server über den Zwischenserver der App (eigener Faden) statt über die WebView-Anfragen.</summary>
        async Task PushMediaBase()
        {
            try
            {
                var cw = web.CoreWebView2; if (cw == null) return;
                bool on = AppMain.Api.Online && AppMain.Settings.Paired;
                await cw.ExecuteScriptAsync("window.rpMediaBase=" + (on ? System.Text.Json.JsonSerializer.Serialize(StreamProxy.Base) : "null") + ";window.rpUiBuild='win " + Updater.Current + "';");
            }
            catch { }
        }
        bool offlineUi;

        /// <summary>Alle Fenster teilen sich eine Umgebung (Anmeldungen, Zwischenspeicher).</summary>
        public static async Task<CoreWebView2Environment> Env() => env ??= await CoreWebView2Environment.CreateAsync(null,
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "RAIDPool", "WebView"));

        async Task Init()
        {
            try
            {
                await Env();
                await web.EnsureCoreWebView2Async(env);
            }
            catch (Exception e)
            {
                MessageBox.Show("Die Microsoft-Edge-WebView2-Laufzeit fehlt oder startet nicht:\n" + e.Message +
                    "\n\nSie ist bei Windows 10/11 normalerweise vorhanden und kann bei Microsoft kostenlos geladen werden.", "RAIDPool");
                return;
            }
            var cw = web.CoreWebView2;
            cw.Settings.AreDefaultContextMenusEnabled = true;
            cw.Settings.IsStatusBarEnabled = false;
            cw.Settings.AreDevToolsEnabled = true;
            cw.WebMessageReceived += OnMessage;
            vlcHost = new VlcHost(this, web);
            cw.NavigationStarting += (_, __) => vlcHost?.Stop();
            try { await cw.AddScriptToExecuteOnDocumentCreatedAsync("window.rpNativePlayer={vlc:true};"); } catch { }   // Player: VLC als Unterbau verfügbar
            {   // Explorer-Ersatz: lokale Orte beantwortet die App selbst; ohne Server läuft die Oberfläche aus der App
                var lfs = new LocalFs(env, () => Handle, js => BeginInvoke(new Action(async () => { try { await cw.ExecuteScriptAsync(js); } catch { } })));
                LocalJobs.Attach(js => { try { if (IsHandleCreated && !IsDisposed) BeginInvoke(new Action(async () => { try { await cw.ExecuteScriptAsync(js); } catch { } })); } catch { } });
                if (AppMain.Settings.LocalPlaces) cw.AddWebResourceRequestedFilter("*/api/fm/*", CoreWebView2WebResourceContext.All);
                else cw.AddWebResourceRequestedFilter("*/api/fm/shellicon*", CoreWebView2WebResourceContext.All);
                cw.AddWebResourceRequestedFilter("https://" + LocalFs.OfflineHost + "/*", CoreWebView2WebResourceContext.All);
                cw.WebResourceRequested += lfs.OnRequest;
                // Videos/Musik/Bilder auf diesem PC direkt aus dem Ordner (schnell, Spulen ohne Umweg)
                try
                {
                    var map = new System.Text.StringBuilder("window.rpLocalHosts={");
                    int n = 0;
                    foreach (var r in LocalFs.Roots())
                    {
                        string host = "lf" + (n++) + ".raidpool";
                        try { cw.SetVirtualHostNameToFolderMapping(host, r.Path, CoreWebView2HostResourceAccessKind.Allow); } catch { continue; }
                        map.Append(System.Text.Json.JsonSerializer.Serialize(r.Id)).Append(":\"https://").Append(host).Append("/\",");
                    }
                    map.Append("};");
                    await cw.AddScriptToExecuteOnDocumentCreatedAsync(map.ToString());
                }
                catch { }
                string webDir = Path.Combine(AppContext.BaseDirectory, "web");
                // (keine Ordner-Zuordnung für die Oberfläche: Dateien und Anfragen beantwortet LocalFs.OnRequest gemeinsam)
            }
            cw.NewWindowRequested += (s, e) =>
            {   // „In neuem Fenster öffnen“ → eigenes App-Fenster
                e.Handled = true;
                var u = new Uri(e.Uri);
                if (u.Host == new Uri(AppMain.Api.Base).Host || u.Host == LocalFs.OfflineHost) new MainForm(u.PathAndQuery).Show();
                else Util.Shell(e.Uri);
            };
            cw.DocumentTitleChanged += (_, __) => { var t = cw.DocumentTitle; string app = IsFiles ? "Dateimanager" : "RAIDPool"; Text = string.IsNullOrEmpty(t) || t == "RAIDPool" ? app : t + " – " + app; };
            cw.NavigationCompleted += async (_, __) => { await PushTheme(); await PushFrame(); vlcHost?.FlushLocal(); await PushMediaBase(); };
            AppMain.Api.OnlineChanged += _ => { try { BeginInvoke(new Action(async () => await PushMediaBase())); } catch { } };
            // Vollbild aus dem Video (Taste unten im Player): ganzer Bildschirm wie bei Windows-Playern
            cw.ContainsFullScreenElementChanged += (_, __) => SetFullScreen(cw.ContainsFullScreenElement);
            if (Frameless)
            {
                try { cw.Settings.IsNonClientRegionSupportEnabled = true; } catch { }   // CSS „app-region: drag“ = Titelleiste (verschieben, Doppelklick, Andocken)
                Resize += async (_, __) => await PushFrame();
            }
            cw.DownloadStarting += (s, e) =>
            {   // Herunterladen landet im Download-Ordner, wie gewohnt
                e.ResultFilePath = Path.Combine(KnownFolders.Downloads, Path.GetFileName(e.ResultFilePath));
            };
            bool bundled = Directory.Exists(Path.Combine(AppContext.BaseDirectory, "web"));
            if (IsFiles && bundled)
            {   // Dateimanager: Oberfläche immer aus der App – unabhängig von der Server-Version, auch ganz ohne Server
                offlineUi = true;
                _ = AppMain.Api.Resolve();   // Server im Hintergrund suchen; Server-Orte erscheinen, sobald er antwortet
                cw.Navigate("https://" + LocalFs.OfflineHost + "/index.html" + startPath.Substring(startPath.IndexOf('?') < 0 ? startPath.Length : startPath.IndexOf('?')));
                return;
            }
            var b = AppMain.Settings.Paired ? await AppMain.Api.Resolve() : "";
            if ((!AppMain.Api.Online || !AppMain.Settings.Paired) && bundled)
            {   // kein Server: Dateimanager läuft komplett aus der App (Orte auf diesem PC, offline verfügbare Dateien)
                offlineUi = true;
                string sp = IsFiles ? startPath : "/?solo=files&root=" + Uri.EscapeDataString(LocalFs.Roots().FirstOrDefault()?.Id ?? "");
                if (!IsFiles) AppMain.Tray?.Info(AppMain.Settings.Paired ? "Server nicht erreichbar" : "Noch nicht gekoppelt", "Die RAIDPool-Verwaltung braucht den Server – der Dateimanager funktioniert auch so.");
                cw.Navigate("https://" + LocalFs.OfflineHost + "/index.html" + sp.Substring(sp.IndexOf('?') < 0 ? sp.Length : sp.IndexOf('?')));
                return;
            }
            if (AppMain.Api.ViaHa)
            {   // unterwegs über Home Assistant: Ingress-Sitzung als Cookie, Rechte = angemeldeter HA-Benutzer
                void SetCookie(string sess)
                {
                    try
                    {
                        var u = new Uri(b);
                        var ck = cw.CookieManager.CreateCookie("ingress_session", sess, u.Host, "/api/hassio_ingress/");
                        ck.IsSecure = u.Scheme == "https"; ck.IsHttpOnly = true;
                        cw.CookieManager.AddOrUpdateCookie(ck);
                    }
                    catch { }
                }
                SetCookie(Ha.Session);
                Action<string> h = sess => BeginInvoke(new Action(() => SetCookie(sess)));
                Ha.SessionChanged += h;
                FormClosed += (_, __) => Ha.SessionChanged -= h;
                var keep = new System.Windows.Forms.Timer { Interval = 4 * 60 * 1000 };
                keep.Tick += async (_, __) => { try { await Ha.EnsureSession(AppMain.Settings); } catch { } };
                keep.Start(); FormClosed += (_, __) => keep.Dispose();
                cw.Navigate(b + (startPath.StartsWith("/") ? startPath : "/" + startPath));
            }
            else cw.Navigate(b + "/app/login?t=" + Uri.EscapeDataString(AppMain.Settings.Token) + "&next=" + Uri.EscapeDataString(startPath));
        }

        // ---------- Ziehen aus RAIDPool in andere Programme: echte Dateien statt nur Namen ----------
        [System.Runtime.InteropServices.DllImport("user32.dll")] static extern short GetAsyncKeyState(int vk);
        [System.Runtime.InteropServices.DllImport("user32.dll")] static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra);
        System.Windows.Forms.Timer dragTimer;
        Task<List<string>> dragPaths;

        string dragRoot; List<string> dragItems = new List<string>();

        void DragWatch(string root, List<string> items)
        {
            if (root == null || items.Count == 0) return;
            dragRoot = root; dragItems = items;
            dragPaths = Task.Run(() => WinPaths(root, items));   // schon mal auflösen, solange gezogen wird
            dragTimer ??= new System.Windows.Forms.Timer { Interval = 30 };
            dragTimer.Tick -= DragTick; dragTimer.Tick += DragTick;
            dragTimer.Start();
        }

        void DragTick(object s, EventArgs e)
        {
            if ((GetAsyncKeyState(0x01) & 0x8000) == 0) { dragTimer.Stop(); return; }   // losgelassen
            if (Bounds.Contains(Cursor.Position)) return;
            dragTimer.Stop();
            var paths = dragPaths != null && dragPaths.Wait(1500) ? dragPaths.Result : null;
            bool remote = !AppMain.Api.IsLocal || AppMain.Api.ViaHa;
            if (remote && (paths == null || paths.Count < dragItems.Count))
            {   // unterwegs (keine Direktverbindung): Ziehen beenden und nachfragen wie beim Öffnen
                keybd_event(0x1B, 0, 0, UIntPtr.Zero); keybd_event(0x1B, 0, 2, UIntPtr.Zero);
                string root = dragRoot; var items = dragItems.ToList();
                BeginInvoke(new Action(async () => await DragRemote(root, items)));
                return;
            }
            if (paths == null || paths.Count == 0) return;
            // das Ziehen im Browser beenden (Esc) und als Windows-Ziehen mit echten Dateien fortsetzen
            keybd_event(0x1B, 0, 0, UIntPtr.Zero); keybd_event(0x1B, 0, 2, UIntPtr.Zero);
            BeginInvoke(new Action(() =>
            {
                var data = new DataObject();
                var col = new System.Collections.Specialized.StringCollection(); col.AddRange(paths.ToArray());
                data.SetFileDropList(col);
                try { DoDragDrop(data, DragDropEffects.Copy); } catch { }
            }));
        }

        /// <summary>Unterwegs in ein anderes Programm gezogen: laden (nur diesmal oder offline) und in die Zwischenablage legen.</summary>
        async Task DragRemote(string root, List<string> items)
        {
            var off = new TaskDialogButton("Offline verfügbar machen");
            var once = new TaskDialogButton("Nur diesmal");
            string what = items.Count == 1 ? "„" + System.IO.Path.GetFileName(items[0]) + "“" : items.Count + " Elemente";
            var res = TaskDialog.ShowDialog(this, new TaskDialogPage
            {
                Caption = "RAIDPool", Heading = "Direktverbindung nicht möglich", Icon = TaskDialogIcon.Information,
                Text = "Du bist nicht im Heimnetz – " + what + " muss erst auf diesen PC geladen werden.\n\n" +
                       "Offline verfügbar machen: bleibt auf diesem PC, Änderungen gehen von selbst an den Server zurück.\n" +
                       "Nur diesmal: vorübergehende Kopie.\n\nDanach liegt alles in der Zwischenablage – im Zielprogramm mit Strg+V einfügen.",
                Buttons = { off, once, TaskDialogButton.Cancel }, DefaultButton = off, AllowCancel = true
            });
            var outp = new List<string>();
            try
            {
                if (res == off)
                {
                    await Offline.Make(root, items, false);
                    foreach (var p in items) if (Offline.StateOf(root, p) != null) outp.Add(Offline.LocalOf(root, p));
                }
                else if (res == once)
                {
                    string dir = System.IO.Path.Combine(System.IO.Path.GetTempPath(), "RAIDPool", "Ziehen-" + DateTime.Now.ToString("yyyyMMdd-HHmmss"));
                    System.IO.Directory.CreateDirectory(dir);
                    foreach (var p in items) await LocalFs.DownloadTree(root, p, dir);
                    outp.AddRange(System.IO.Directory.EnumerateFileSystemEntries(dir));
                }
                else return;
            }
            catch (OperationCanceledException) { return; }
            catch (Exception e) { AppMain.Tray?.Info("Laden fehlgeschlagen", e.Message); return; }
            if (outp.Count == 0) return;
            var col = new System.Collections.Specialized.StringCollection(); col.AddRange(outp.ToArray());
            Clipboard.SetFileDropList(col);
            AppMain.Tray?.Info("Bereit zum Einfügen", (outp.Count == 1 ? System.IO.Path.GetFileName(outp[0]) : outp.Count + " Elemente") + " – im Zielprogramm mit Strg+V einfügen.");
        }

        static async Task<List<string>> WinPaths(string root, List<string> items)
        {
            var outp = new List<string>();
            foreach (var p in items)
            {
                string w = null;
                if (LocalFs.IsLocal(root)) w = LocalFs.WinPathOf(root, p);
                else if (Offline.StateOf(root, p) != null) w = Offline.LocalOf(root, p);
                else if (AppMain.Api.IsLocal && !AppMain.Api.ViaHa)
                {
                    try { w = await Unc.Reach((await AppMain.Api.Get("/api/fm/unc?root=" + Uri.EscapeDataString(root) + "&path=" + Uri.EscapeDataString(p)))?["unc"]?.ToString()); } catch { }
                }
                if (w != null && (System.IO.File.Exists(w) || System.IO.Directory.Exists(w))) outp.Add(w);
            }
            return outp;
        }

        public async Task PushTheme()
        {
            if (web.CoreWebView2 == null) return;
            try
            {
                await web.CoreWebView2.ExecuteScriptAsync(
                    "window.rpHostTheme&&rpHostTheme(" + WinTheme.Json + ");" +
                    "window.rpAppLook&&rpAppLook(" + (AppMain.Settings.Look == "windows" ? "'windows'" : "'raidpool'") + ");");
            }
            catch { }
            Dwm.Apply(Handle);
        }

        FormWindowState fsState; FormBorderStyle fsBorder; Rectangle fsBounds; bool fsOn;
        void SetFullScreen(bool on)
        {
            if (on == fsOn) return;
            fsOn = on;
            if (on)
            {
                fsState = WindowState; fsBorder = FormBorderStyle; fsBounds = WindowState == FormWindowState.Normal ? Bounds : RestoreBounds;
                FormBorderStyle = FormBorderStyle.None;
                WindowState = FormWindowState.Normal;
                Bounds = Screen.FromControl(this).Bounds;
                TopMost = true;
            }
            else
            {
                TopMost = false;
                FormBorderStyle = fsBorder;
                Bounds = fsBounds;
                WindowState = fsState;
            }
        }

        FormWindowState lastState = (FormWindowState)(-1);
        async Task PushFrame()
        {
            if (!Frameless || web.CoreWebView2 == null || WindowState == lastState) return;
            lastState = WindowState;
            try { await web.CoreWebView2.ExecuteScriptAsync("window.rpFrame&&rpFrame(" + (WindowState == FormWindowState.Maximized ? "'max'" : "'normal'") + ")"); } catch { }
        }

        void OnMessage(object sender, CoreWebView2WebMessageReceivedEventArgs e)
        {
            JsonNode m;
            try { m = JsonNode.Parse(e.WebMessageAsJson); } catch { return; }
            var cmd = m?["cmd"]?.ToString();
            if (cmd == "open" || cmd == "show") _ = FileOpener.Open(m, cmd == "show");
            if (cmd == "vlc") vlcHost?.Handle(m);
            if (cmd == "oauth") _ = OAuth(m?["url"]?.ToString());
            if (cmd == "dragout") DragWatch(m?["root"]?.ToString(), (m?["items"]?.AsArray() ?? new JsonArray()).Select(x => x?.ToString()).ToList());
            if (cmd == "dragend") { dragTimer?.Stop(); }
            if (cmd == "admin") AppMain.Tray.OpenAdmin();
            if (cmd == "win")
            {
                var a = m?["a"]?.ToString();
                if (a == "min") WindowState = FormWindowState.Minimized;
                else if (a == "max") WindowState = WindowState == FormWindowState.Maximized ? FormWindowState.Normal : FormWindowState.Maximized;
                else if (a == "close") Close();
            }
            if (cmd == "devcancel") LocalJobs.Cancel(m?["id"]?.ToString());
            if (cmd == "devpause") LocalJobs.Pause(m?["id"]?.ToString(), true);
            if (cmd == "devresume") LocalJobs.Pause(m?["id"]?.ToString(), false);
            if (cmd == "devclear") LocalJobs.ClearDone();
            if (cmd == "devjobs") LocalJobs.Push();
            if (cmd == "files") AppMain.Tray.OpenFiles(m?["root"]?.ToString(), m?["path"]?.ToString());
            if (cmd == "offline")
            {
                string root = m?["root"]?.ToString();
                var paths = (m?["paths"]?.AsArray() ?? new JsonArray()).Select(x => x?.ToString()).ToList();
                async Task Run()
                {
                    if (m?["on"]?.GetValue<bool>() == false) Offline.Remove(root, paths);
                    else await Offline.Make(root, paths, m?["pinned"]?.GetValue<bool>() == true);
                    try { await web.CoreWebView2.ExecuteScriptAsync("window.fmReloadAll&&fmReloadAll()"); } catch { }
                }
                _ = Run();
            }
        }

        /// <summary>Cloud-Anmeldung: Anmeldeseite im Standard-Browser öffnen und die Rückleitung an
        /// localhost:53682 hier abfangen – der Server (rclone) bekommt sie über die normale Verbindung, daheim wie unterwegs.</summary>
        async Task OAuth(string url)
        {
            string result = null;
            var ls = new System.Collections.Generic.List<System.Net.Sockets.TcpListener>();
            try
            {
                foreach (var ip in new[] { System.Net.IPAddress.Loopback, System.Net.IPAddress.IPv6Loopback })
                {
                    try { var l = new System.Net.Sockets.TcpListener(ip, 53682); l.Start(); ls.Add(l); } catch { }
                }
                if (ls.Count == 0) throw new Exception("Port 53682 ist auf diesem PC belegt (läuft rclone?).");
                Util.Shell(url);
                using var cts = new System.Threading.CancellationTokenSource(TimeSpan.FromMinutes(10));
                while (result == null && !cts.IsCancellationRequested)
                {
                    var accepts = ls.Select(l => l.AcceptTcpClientAsync(cts.Token).AsTask()).ToList();
                    var done = await Task.WhenAny(accepts);
                    using var c = await done;
                    var st = c.GetStream();
                    var buf = new byte[8192];
                    int n = await st.ReadAsync(buf, 0, buf.Length, cts.Token);
                    var head = System.Text.Encoding.ASCII.GetString(buf, 0, n);
                    var first = head.Split('\n')[0].Split(' ');
                    string target = first.Length > 1 ? first[1] : "/";
                    bool hit = target.Contains("code=") || target.Contains("error=");
                    string body = hit
                        ? "<!doctype html><meta charset=utf-8><title>RAIDPool</title><body style='font-family:Segoe UI,sans-serif;padding:40px'><h2>Fertig</h2><p>Die Anmeldung wurde an RAIDPool übergeben. Dieses Fenster kann geschlossen werden.</p>"
                        : "<!doctype html><meta charset=utf-8><body>RAIDPool wartet auf die Anmeldung …";
                    var bytes = System.Text.Encoding.UTF8.GetBytes(body);
                    var hdr = System.Text.Encoding.ASCII.GetBytes($"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {bytes.Length}\r\nConnection: close\r\n\r\n");
                    await st.WriteAsync(hdr, 0, hdr.Length);
                    await st.WriteAsync(bytes, 0, bytes.Length);
                    if (hit) result = "http://localhost:53682" + target;
                }
            }
            catch (OperationCanceledException) { }
            catch (Exception e) { AppMain.Tray?.Info("Cloud-Anmeldung", e.Message); }
            finally { foreach (var l in ls) try { l.Stop(); } catch { } }
            if (result != null) { if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal; Activate(); }
            try
            {
                await web.CoreWebView2.ExecuteScriptAsync("window.rpOAuthDone&&rpOAuthDone(" + System.Text.Json.JsonSerializer.Serialize(result) + ")");
            }
            catch { }
        }

        // ---------- Dateimanager ohne Titelleiste (wie der Explorer): Tabs ganz oben, eigene Fensterknöpfe ----------
        [StructLayout(LayoutKind.Sequential)] struct RECT { public int l, t, r, b; }
        [DllImport("user32.dll")] static extern int GetSystemMetrics(int i);
        [DllImport("user32.dll")] static extern int GetDpiForWindow(IntPtr h);
        [DllImport("user32.dll")] static extern int GetSystemMetricsForDpi(int i, int dpi);
        bool Frameless => IsFiles;
        [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags);

        protected override void WndProc(ref Message m)
        {
            const int WM_SETTINGCHANGE = 0x1A, WM_NCCALCSIZE = 0x83;
            if (Frameless && !fsOn && m.Msg == WM_NCCALCSIZE && m.WParam != IntPtr.Zero)
            {   // Titelleiste weg, Ränder zum Größe-Ändern (und Schatten/Rundung) bleiben
                var r = Marshal.PtrToStructure<RECT>(m.LParam);
                int dpi = 96; try { dpi = GetDpiForWindow(Handle); } catch { }
                int fx = GetSystemMetricsForDpi(32, dpi) + GetSystemMetricsForDpi(92, dpi);   // SM_CXFRAME + SM_CXPADDEDBORDER
                int fy = GetSystemMetricsForDpi(33, dpi) + GetSystemMetricsForDpi(92, dpi);   // SM_CYFRAME
                r.l += fx; r.r -= fx; r.b -= fy;
                if (WindowState == FormWindowState.Maximized) r.t += fy;   // maximiert: sonst ragt die Oberkante aus dem Bildschirm
                Marshal.StructureToPtr(r, m.LParam, false);
                m.Result = IntPtr.Zero;
                return;
            }
            base.WndProc(ref m);
            if (m.Msg == WM_SETTINGCHANGE) _ = PushTheme();   // Windows hell/dunkel oder Akzentfarbe geändert
        }
    }

    /// <summary>Titelleiste dunkel/hell und Mica-Hintergrund (Windows 11).</summary>
    public static class Dwm
    {
        [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int val, int size);

        public static void Apply(IntPtr h)
        {
            try
            {
                int dark = WinTheme.Dark ? 1 : 0;
                DwmSetWindowAttribute(h, 20, ref dark, 4);              // DWMWA_USE_IMMERSIVE_DARK_MODE
                if (WinTheme.Version == 11)
                {
                    int backdrop = 2;                                     // Mica
                    DwmSetWindowAttribute(h, 38, ref backdrop, 4);       // DWMWA_SYSTEMBACKDROP_TYPE
                    int round = 2;
                    DwmSetWindowAttribute(h, 33, ref round, 4);          // DWMWA_WINDOW_CORNER_PREFERENCE: rund
                }
            }
            catch { }
        }
    }

    public static class KnownFolders
    {
        [DllImport("shell32.dll")] static extern int SHGetKnownFolderPath([MarshalAs(UnmanagedType.LPStruct)] Guid id, uint flags, IntPtr token, out IntPtr path);

        public static string Downloads
        {
            get
            {
                try
                {
                    if (SHGetKnownFolderPath(new Guid("374DE290-123F-4565-9164-39C4925E467B"), 0, IntPtr.Zero, out var p) == 0)
                    {
                        var s = Marshal.PtrToStringUni(p); Marshal.FreeCoTaskMem(p); return s;
                    }
                }
                catch { }
                return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "Downloads");
            }
        }
    }
}
