using System;
using System.IO;
using System.IO.Pipes;
using System.Linq;
using System.Text.Json.Nodes;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace RAIDPoolApp
{
    static class Program
    {
        const string PipeName = "RAIDPool.App.v1";
        static SynchronizationContext ui;

        [STAThread]
        static void Main(string[] args)
        {
            if (args.Contains("--cleanup"))
            {   // beim Deinstallieren: Explorer-Einträge entfernen, Windows-Standard wiederherstellen
                try { AppMain.Settings = AppSettings.Load(); } catch { }
                ThumbServer.Apply(false);
                return;
            }
            if (args.Length == 2 && args[0] == "--test-start") { TestStart(args[1]); return; }
            using var mutex = new Mutex(true, "RAIDPool.App.SingleInstance", out bool first);
            if (!first)
            {   // läuft schon: Befehl an die laufende App weitergeben (neues Fenster, Suche, Link …)
                try
                {
                    using var c = new NamedPipeClientStream(".", PipeName, PipeDirection.Out);
                    c.Connect(3000);
                    using var w = new StreamWriter(c);
                    w.Write(string.Join("\u001f", args.Length == 0 ? new[] { "--new-window" } : args));
                }
                catch { }
                return;
            }
            TaskbarId.Process();
            Application.SetHighDpiMode(HighDpiMode.PerMonitorV2);
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            AppMain.Settings = AppSettings.Load();
            AppMain.Api = new Api(AppMain.Settings);
            bool mapDrives = false;
            if (!AppMain.Settings.Paired && !AppMain.Settings.PairLater)
            {
                if (!SetupWizard.Run(0, out mapDrives) && !AppMain.Settings.PairLater) return;
            }
            bool tray = args.Contains("--tray");
            var ctx = new TrayContext(!tray && !args.Any(a => a == "--start" || a == "--search" || a == "--link" || a == "--reveal" || a == "--zip" || a == "--extract" || a == "--extract-here"));
            ui = SynchronizationContext.Current ?? new WindowsFormsSynchronizationContext();
            SynchronizationContext.SetSynchronizationContext(ui);
            AppMain.Ui = ui;
            if (args.Length > 0) Handle(args);
            if (mapDrives) _ = Drives.MapAll();
            new Thread(PipeLoop) { IsBackground = true }.Start();
            Application.Run(ctx);
        }

        /// <summary>Nur beim Bauen: Startseite ohne Server öffnen und prüfen. Verändert keine Einstellungen.</summary>
        static void TestStart(string dir)
        {
            Application.SetHighDpiMode(HighDpiMode.PerMonitorV2); Application.EnableVisualStyles();
            AppMain.Settings = new AppSettings { PairLater = true, Autostart = false, AutoUpdate = false };
            AppMain.Api = new Api(AppMain.Settings);
            var f = new StartForm(true); bool ok = false;
            f.Shown += async (_, __) => { try { ok = await f.SelfTest(dir); } catch (Exception e) { File.WriteAllText(Path.Combine(dir, "fehler.txt"), e.ToString()); } f.Close(); };
            Application.Run(f);
            Environment.ExitCode = ok ? 0 : 1;
        }

        static void PipeLoop()
        {
            while (true)
            {
                try
                {
                    using var s = new NamedPipeServerStream(PipeName, PipeDirection.In, 1);
                    s.WaitForConnection();
                    using var r = new StreamReader(s);
                    var args = r.ReadToEnd().Split('\u001f');
                    ui.Post(_ => Handle(args), null);
                }
                catch { Thread.Sleep(500); }
            }
        }

        static readonly System.Collections.Generic.List<string> zipQueue = new System.Collections.Generic.List<string>();
        static System.Windows.Forms.Timer zipTimer;

        static void ZipNow(object s, EventArgs e)
        {
            zipTimer.Stop();
            var list = zipQueue.ToList();
            zipQueue.Clear();
            _ = Archive.ZipFromExplorer(list);
        }

        static void Handle(string[] args)
        {
            string arg(int i) => i < args.Length ? args[i] : "";
            for (int i = 0; i < args.Length; i++)
            {
                switch (args[i])
                {
                    case "--new-window": AppMain.Tray.OpenAdmin(); break;
                    case "--start": AppMain.Tray.OpenStart(); break;
                    case "--files": AppMain.Tray.OpenFiles(); break;
                    case "--search": AppMain.Tray.ShowSearch(); break;
                    case "--link": _ = Explorer.Link(arg(++i)); break;
                    case "--reveal": _ = Explorer.Reveal(arg(++i)); break;
                    case "--tray": break;
                    case "--zip":
                        {   // Explorer startet den Befehl je markiertem Element einzeln → kurz sammeln, dann ein Archiv
                            zipQueue.Add(arg(++i));
                            zipTimer ??= new System.Windows.Forms.Timer { Interval = 700 };
                            zipTimer.Tick -= ZipNow; zipTimer.Tick += ZipNow;
                            zipTimer.Stop(); zipTimer.Start();
                            break;
                        }
                    case "--extract": _ = Archive.ExtractFromExplorer(arg(++i), "folder"); break;
                    case "--extract-here": _ = Archive.ExtractFromExplorer(arg(++i), "here"); break;
                    case "--open":
                        {   // Ordner öffnen (Standard-Dateimanager / Win+E); ohne Pfad: „Dieser PC“
                            string p = i + 1 < args.Length && !args[i + 1].StartsWith("--") ? args[++i] : "";
                            Explorer.Open(p);
                            break;
                        }
                    default:
                        if (Directory.Exists(args[i]) || File.Exists(args[i])) _ = Explorer.Reveal(args[i]);
                        break;
                }
            }
        }
    }

    /// <summary>Befehle aus dem Explorer-Rechtsklick: Windows-Pfad → Ort im Pool.</summary>
    public static class Explorer
    {
        static JsonNode shares; static DateTime sharesAt;
        public static async Task<(string root, string path)> ToPool(string winPath)
        {
            string p = winPath ?? "";
            if (p.Length >= 2 && p[1] == ':')
            {
                var unc = Net.UncOf(p.Substring(0, 2));
                if (unc.Length == 0) throw new Exception("Das ist kein Ordner auf dem RAIDPool-Server.");
                p = unc + p.Substring(2);
            }
            if (!p.StartsWith(@"\\")) throw new Exception("Das ist kein Ordner auf dem RAIDPool-Server.");
            var parts = p.TrimStart('\\').Split('\\');
            if (parts.Length < 2) throw new Exception("Bitte einen Ordner oder eine Datei in einer Freigabe wählen.");
            if (shares == null || (DateTime.Now - sharesAt).TotalMinutes > 5) { shares = await AppMain.Api.Get("/api/app/shares"); sharesAt = DateTime.Now; }
            var j = shares;
            foreach (var s in j?["shares"]?.AsArray() ?? new JsonArray())
            {
                if (!string.Equals(s?["name"]?.ToString(), parts[1], StringComparison.OrdinalIgnoreCase)) continue;
                string sp = (s?["path"]?.ToString() ?? "").Trim('/');
                string rest = string.Join("/", parts.Skip(2));
                return ("pool:" + s?["pool"], string.Join("/", new[] { sp, rest }.Where(x => x.Length > 0)));
            }
            throw new Exception($"Die Freigabe „{parts[1]}“ gehört nicht zu RAIDPool.");
        }

        /// <summary>Ordner im RAIDPool-Fenster öffnen; Sonderorte (Systemsteuerung, Papierkorb …) bleiben beim Explorer.</summary>
        public static void Open(string p)
        {
            p = (p ?? "").Trim().Trim('"');
            if (p.StartsWith("::") || p.StartsWith("shell:", StringComparison.OrdinalIgnoreCase) || (p.Length > 0 && !Directory.Exists(p) && !File.Exists(p)))
            {
                Util.Shell("explorer.exe", "/separate,\"" + p + "\"");
                return;
            }
            if (p.Length > 0 && FromExplorer(p)) return;   // im Explorer geöffnet: dort bleiben
            if (p.Length == 0) { AppMain.Tray.OpenWindow("/?solo=files&root=" + Uri.EscapeDataString(LocalFs.Roots().FirstOrDefault()?.Id ?? "")); return; }
            _ = Reveal(p);
        }

        [System.Runtime.InteropServices.DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
        [System.Runtime.InteropServices.DllImport("user32.dll", CharSet = System.Runtime.InteropServices.CharSet.Unicode)]
        static extern int GetClassName(IntPtr h, System.Text.StringBuilder sb, int n);

        /// <summary>Ordner, die man im Explorer (Fenster, Desktop, Taskleiste) öffnet, bleiben im Explorer –
        /// nur Links aus anderen Programmen landen in RAIDPool.</summary>
        static bool FromExplorer(string path)
        {
            try
            {
                IntPtr fg = GetForegroundWindow();
                var sb = new System.Text.StringBuilder(64); GetClassName(fg, sb, 64);
                string cls = sb.ToString();
                if (cls == "CabinetWClass")
                {   // im selben Explorer-Fenster weiter navigieren, wie gewohnt
                    dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("Shell.Application"));
                    foreach (dynamic w in shell.Windows())
                    {
                        try { if (new IntPtr((long)w.HWND) == fg) { w.Navigate2(path); return true; } } catch { }
                    }
                }
                if (cls == "CabinetWClass" || cls == "Progman" || cls == "WorkerW" || cls == "Shell_TrayWnd" || cls == "Shell_SecondaryTrayWnd")
                {   // neues Explorer-Fenster über den eingebauten Befehl (nicht über „In RAIDPool öffnen“ → keine Schleife)
                    foreach (var verb in new[] { "opennewwindow", "explore" })
                    {
                        try { System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(path) { UseShellExecute = true, Verb = verb }); return true; } catch { }
                    }
                }
            }
            catch { }
            return false;
        }

        public static async Task Reveal(string winPath)
        {
            try
            {
                if (AppMain.Settings.LocalPlaces && !winPath.StartsWith(@"\\") && (winPath.Length < 2 || Net.UncOf(winPath.Substring(0, 2)).Length == 0))
                {
                    var loc = LocalFs.FromWindowsPath(winPath);
                    if (loc != null)
                    {
                        bool d = Directory.Exists(winPath);
                        var (lr, lp) = loc.Value;
                        string lf = d ? lp : (lp.Contains("/") ? lp.Substring(0, lp.LastIndexOf('/')) : "");
                        AppMain.Tray.OpenWindow("/?solo=files&root=" + Uri.EscapeDataString(lr) + "&path=" + Uri.EscapeDataString(lf) + (d ? "" : "&select=" + Uri.EscapeDataString(lp)));
                        return;
                    }
                }
                var (root, path) = await ToPool(winPath);
                bool dir = Directory.Exists(winPath);
                string folder = dir ? path : (path.Contains("/") ? path.Substring(0, path.LastIndexOf('/')) : "");
                AppMain.Tray.OpenWindow("/?solo=files&root=" + Uri.EscapeDataString(root) + "&path=" + Uri.EscapeDataString(folder) +
                    (dir ? "" : "&select=" + Uri.EscapeDataString(path)));
            }
            catch (Exception e) { AppMain.Tray.Info("RAIDPool", e.Message); }
        }

        public static async Task Link(string winPath)
        {
            try
            {
                var (root, path) = await ToPool(winPath);
                if (File.Exists(winPath)) path = path.Contains("/") ? path.Substring(0, path.LastIndexOf('/')) : "";
                string pool = root.Substring(5);
                long exp = DateTimeOffset.UtcNow.AddDays(7).ToUnixTimeSeconds();
                var r = await AppMain.Api.Post("/api/links/create", new
                {
                    name = Path.GetFileName(winPath.TrimEnd('\\')) + " (Windows)", mode = "public", perm = "r", pool, path,
                    expires = exp, requests = false, listed = true, note = "über den Explorer erstellt"
                });
                var url = r?["url"]?.ToString();
                if (!string.IsNullOrEmpty(url)) Clipboard.SetText(url);
                AppMain.Tray.Info("Freigabe-Link kopiert", (url ?? "") + "\nGültig 7 Tage, nur lesen.");
            }
            catch (Exception e) { AppMain.Tray.Info("Link nicht erstellt", e.Message); }
        }
    }
}
