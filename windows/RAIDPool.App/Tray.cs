using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text.Json.Nodes;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Win32;

namespace RAIDPoolApp
{
    /// <summary>Gemeinsamer Zustand der App.</summary>
    public static class AppMain
    {
        public static AppSettings Settings;
        public static Api Api;
        public static TrayContext Tray;
        public static System.Threading.SynchronizationContext Ui;
        static Icon icon;
        public static Icon AppIcon
        {
            get
            {
                if (icon == null)
                {
                    using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("app.ico");
                    icon = s != null ? new Icon(s) : SystemIcons.Application;
                }
                return icon;
            }
        }
        static Icon filesIcon;
        public static Icon FilesIcon
        {
            get
            {
                if (filesIcon == null)
                {
                    using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("files.ico");
                    filesIcon = s != null ? new Icon(s) : AppIcon;
                }
                return filesIcon;
            }
        }
        public static string Exe => Environment.ProcessPath ?? Application.ExecutablePath;
    }

    /// <summary>Tray-Symbol, Schnellsuche (Win+Umschalt+F), Meldungen, Laufwerke, Explorer-Menü.</summary>
    public class TrayContext : ApplicationContext
    {
        readonly NotifyIcon ni;
        readonly HotkeyWindow hotkey;
        readonly Timer poll = new Timer { Interval = 60_000 };
        readonly HashSet<string> warned = new HashSet<string>();
        SearchForm search;
        StatusFlyout flyout;
        readonly ToolStripMenuItem lookRp, lookWin, auto, ctxMenu, local, defMgr, thumbs, upd, autoUpd, explorer;
        readonly Timer updTimer = new Timer { Interval = 6 * 3600 * 1000 };
        bool balloonUpdate;

        public TrayContext(bool showWindow)
        {
            AppMain.Tray = this;
            var menu = new ContextMenuStrip { RenderMode = ToolStripRenderMode.System };
            menu.Items.Add("Startseite", null, (_, __) => OpenStart());
            menu.Items.Add("RAIDPool öffnen", null, (_, __) => OpenAdmin());
            menu.Items.Add("Dateimanager", null, (_, __) => OpenFiles());
            menu.Items.Add("Schnellsuche\tWin+Umschalt+F", null, (_, __) => ShowSearch());
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("Freigaben als Laufwerke verbinden", null, async (_, __) => await Drives.MapAll());
            menu.Items.Add("Offline verfügbare Dateien öffnen", null, (_, __) => { System.IO.Directory.CreateDirectory(Offline.BaseDir); Util.Shell("explorer.exe", "\"" + Offline.BaseDir + "\""); });
            var look = new ToolStripMenuItem("Optik");
            lookRp = new ToolStripMenuItem("RAIDPool-Design", null, (_, __) => SetLook("raidpool"));
            lookWin = new ToolStripMenuItem("Windows", null, (_, __) => SetLook("windows"));
            look.DropDownItems.AddRange(new ToolStripItem[] { lookRp, lookWin });
            menu.Items.Add(look);
            auto = new ToolStripMenuItem("Beim Anmelden starten", null, (_, __) => { AppMain.Settings.Autostart = !AppMain.Settings.Autostart; AppMain.Settings.Save(); Integration.Apply(); SyncMenu(); });
            ctxMenu = new ToolStripMenuItem("Einträge im Explorer-Rechtsklick", null, (_, __) => { AppMain.Settings.ContextMenu = !AppMain.Settings.ContextMenu; AppMain.Settings.Save(); Integration.Apply(); SyncMenu(); });
            menu.Items.Add(auto);
            menu.Items.Add(ctxMenu);
            local = new ToolStripMenuItem("Dieser PC und Cloud-Ordner im Dateimanager", null, (_, __) => { AppMain.Settings.LocalPlaces = !AppMain.Settings.LocalPlaces; AppMain.Settings.Save(); SyncMenu(); Info("RAIDPool", "Gilt für neu geöffnete Fenster."); });
            defMgr = new ToolStripMenuItem("Ordner und Win+E in RAIDPool öffnen", null, (_, __) => { AppMain.Settings.DefaultFileManager = !AppMain.Settings.DefaultFileManager; AppMain.Settings.Save(); Integration.Apply(); SyncMenu(); });
            menu.Items.Add(local);
            menu.Items.Add(defMgr);
            thumbs = new ToolStripMenuItem("Vorschaubilder im Explorer vom Server", null, (_, __) => { AppMain.Settings.ExplorerThumbs = !AppMain.Settings.ExplorerThumbs; AppMain.Settings.Save(); ThumbServer.Apply(AppMain.Settings.ExplorerThumbs); SyncMenu(); });
            menu.Items.Add(thumbs);
            explorer = new ToolStripMenuItem("RAIDPool im Explorer (wie OneDrive) – Vorschau", null, (_, __) =>
            {
                AppMain.Settings.ExplorerSync = !AppMain.Settings.ExplorerSync; AppMain.Settings.Save();
                SyncHost.Apply(); SyncMenu();
                if (AppMain.Settings.ExplorerSync) { Info("RAIDPool im Explorer", "Der Ordner „RAIDPool“ erscheint im Explorer links. Dateien laden beim Öffnen von selbst."); _ = System.Threading.Tasks.Task.Run(async () => { await System.Threading.Tasks.Task.Delay(5000); await Offline.Refresh(); }); }
            });
            menu.Items.Add(explorer);
            menu.Items.Add("Server-Verbindung …", null, (_, __) =>
            {
                if (!SetupWizard.Run(1, out var md)) return;
                Integration.Apply(); ThumbServer.Apply(AppMain.Settings.ExplorerThumbs); SyncMenu();
                if (md) _ = Drives.MapAll();
                OpenAdmin();
            });
            upd = new ToolStripMenuItem("Nach Updates suchen", null, async (_, __) =>
            {
                if (await Updater.Check()) await Updater.Install();   // immer frisch prüfen – eine gemerkte Version kann es nicht mehr geben
                else Info("RAIDPool ist aktuell", $"Version {Updater.Current.ToString(3)} ist die neueste.");
            });
            autoUpd = new ToolStripMenuItem("Updates automatisch installieren", null, (_, __) => { AppMain.Settings.AutoUpdate = !AppMain.Settings.AutoUpdate; AppMain.Settings.Save(); SyncMenu(); });
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add(upd);
            menu.Items.Add(autoUpd);
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("Beenden", null, (_, __) => Exit());
            menu.Opening += (_, __) => SyncMenu();

            ni = new NotifyIcon { Icon = AppMain.AppIcon, Text = "RAIDPool", Visible = true, ContextMenuStrip = menu };
            ni.MouseClick += (_, e) => { if (e.Button == MouseButtons.Left) ToggleFlyout(); };
            ni.BalloonTipClicked += async (_, __) => { if (balloonUpdate) { balloonUpdate = false; await Updater.Install(); } else OpenAdmin(); };
            ni.BalloonTipClosed += (_, __) => balloonUpdate = false;
            updTimer.Tick += async (_, __) => await Updater.Tick();
            updTimer.Start();
            var first = new Timer { Interval = 20_000 };
            first.Tick += async (_, __) => { first.Dispose(); await Updater.Tick(); };
            first.Start();

            hotkey = new HotkeyWindow(ShowSearch);
            poll.Tick += async (_, __) => await Check();
            poll.Start();
            _ = Check();
            Integration.Apply();
            Integration.JumpList();
            SyncHost.Apply();
            Offline.Start();
            ThumbServer.Start();
            ThumbServer.Apply(AppMain.Settings.ExplorerThumbs);
            if (showWindow) OpenAdmin();
        }

        void SyncMenu()
        {
            lookRp.Checked = AppMain.Settings.Look != "windows";
            lookWin.Checked = AppMain.Settings.Look == "windows";
            auto.Checked = AppMain.Settings.Autostart;
            ctxMenu.Checked = AppMain.Settings.ContextMenu;
            local.Checked = AppMain.Settings.LocalPlaces;
            defMgr.Checked = AppMain.Settings.DefaultFileManager;
            thumbs.Checked = AppMain.Settings.ExplorerThumbs;
            autoUpd.Checked = AppMain.Settings.AutoUpdate;
            explorer.Checked = AppMain.Settings.ExplorerSync; explorer.Enabled = SyncHost.Available;
            upd.Text = Updater.NewVersion != null ? $"Update auf {Updater.NewVersion} installieren" : $"Nach Updates suchen (Version {Updater.Current.ToString(3)})";
        }

        void SetLook(string l)
        {
            AppMain.Settings.Look = l;
            AppMain.Settings.Save();
            foreach (var f in Application.OpenForms.OfType<MainForm>().ToList()) _ = f.PushTheme();
        }

        /// <summary>RAIDPool-Verwaltung (Platten, Freigaben …): vorhandenes Fenster nach vorn holen.</summary>
        public void OpenAdmin()
        {
            if (!AppMain.Settings.Paired && AppMain.Settings.PairLater) { OpenFiles(); return; }   // ohne Kopplung: Dateimanager
            var f = Application.OpenForms.OfType<MainForm>().FirstOrDefault(x => !x.IsFiles);
            if (f != null) { if (f.WindowState == FormWindowState.Minimized) f.WindowState = FormWindowState.Normal; f.Activate(); return; }
            OpenWindow("/?app=admin");
        }

        /// <summary>Startseite: gibt es einmal, läuft mit und ohne Server.</summary>
        public void OpenStart()
        {
            var f = Application.OpenForms.OfType<StartForm>().FirstOrDefault() ?? new StartForm();
            f.Show();
            if (f.WindowState == FormWindowState.Minimized) f.WindowState = FormWindowState.Normal;
            f.Activate();
        }

        /// <summary>Dateimanager (Explorer-Ersatz) – je Aufruf ein neues Fenster, wie beim Explorer.</summary>
        public void OpenFiles(string root = null, string path = null)
        {
            root ??= LocalFs.Roots().FirstOrDefault()?.Id ?? "";
            OpenWindow("/?solo=files&root=" + Uri.EscapeDataString(root) + (string.IsNullOrEmpty(path) ? "" : "&path=" + Uri.EscapeDataString(path)));
        }

        public void OpenWindow(string path = "/")
        {
            if (!AppMain.Settings.Paired && !path.Contains("solo=files"))
            {   // Verwaltung braucht den Server: koppeln – oder ohne Kopplung den Dateimanager öffnen
                if (!SetupWizard.Run(1, out var md)) { if (AppMain.Settings.PairLater) path = "/?solo=files&root=" + Uri.EscapeDataString(LocalFs.Roots().FirstOrDefault()?.Id ?? ""); else return; }
                else if (md) _ = Drives.MapAll();
            }
            var f = new MainForm(path);
            f.Show();
            f.Activate();
        }

        public void ShowSearch()
        {
            if (!AppMain.Settings.Paired) return;
            if (search == null || search.IsDisposed) search = new SearchForm();
            search.ShowCentered();
        }

        void ToggleFlyout()
        {
            if (flyout != null && !flyout.IsDisposed && flyout.Visible) { flyout.Hide(); return; }
            if (flyout == null || flyout.IsDisposed) flyout = new StatusFlyout();
            flyout.ShowNearTray();
        }

        public void UpdateAvailable(string v)
        {
            balloonUpdate = true;
            ni.ShowBalloonTip(8000, "Update verfügbar", $"RAIDPool {v} ist da – hier klicken zum Installieren (dauert nur einen Moment).", ToolTipIcon.Info);
        }

        public void Info(string title, string text, ToolTipIcon icon = ToolTipIcon.Info)
        {
            if (!AppMain.Settings.Notifications && icon == ToolTipIcon.Info) return;
            ni.ShowBalloonTip(5000, title, text, icon);
        }

        /// <summary>Alle 60 s: Pool-Zustand prüfen und bei Problemen einmalig melden.</summary>
        async Task Check()
        {
            if (!AppMain.Settings.Paired) return;
            try
            {
                var st = await AppMain.Api.Get("/api/status");
                var tip = new List<string>();
                foreach (var p in st?["pools"]?.AsArray() ?? new JsonArray())
                {
                    string name = p?["name"]?.ToString();
                    var sp = p?["space"];
                    double total = sp?["total"]?.GetValue<double>() ?? 0, free = sp?["free"]?.GetValue<double>() ?? 0;
                    if (total > 0) tip.Add($"{name}: {100 - free * 100 / total:0} % belegt");
                    if (p?["degraded"]?.GetValue<bool>() == true) Warn("deg-" + name, "Pool " + name + " eingeschränkt", "Eine Platte fehlt oder ist nicht erreichbar.");
                    if (total > 0 && free / total < 0.03) Warn("full-" + name, "Pool " + name + " fast voll", $"Nur noch {free / 1e9:0} GB frei.");
                    foreach (var m in p?["members"]?.AsArray() ?? new JsonArray())
                    {
                        var ss = m?["smart_state"]?.ToString();
                        if (ss == "warn" || ss == "bad" || ss == "failed")
                            Warn("smart-" + m?["label"], "Platte " + m?["label"] + ": SMART-" + (ss == "warn" ? "Warnung" : "Fehler"), "Details in RAIDPool unter Platten.");
                    }
                }
                ni.Text = ("RAIDPool – " + string.Join(", ", tip)).Substring(0, Math.Min(63, ("RAIDPool – " + string.Join(", ", tip)).Length));
            }
            catch { ni.Text = "RAIDPool – Server nicht erreichbar"; }
        }

        void Warn(string key, string title, string text)
        {
            if (!warned.Add(key)) return;
            Info(title, text, ToolTipIcon.Warning);
        }

        public void Exit()
        {
            SyncHost.Stop(false);
            ni.Visible = false;
            hotkey.Dispose();
            Application.Exit();
        }
    }

    /// <summary>Globales Tastenkürzel Win+Umschalt+F.</summary>
    public class HotkeyWindow : NativeWindow, IDisposable
    {
        [DllImport("user32.dll")] static extern bool RegisterHotKey(IntPtr h, int id, uint mod, uint vk);
        [DllImport("user32.dll")] static extern bool UnregisterHotKey(IntPtr h, int id);
        readonly Action action;

        public HotkeyWindow(Action a)
        {
            action = a;
            CreateHandle(new CreateParams());
            RegisterHotKey(Handle, 1, 0x0008 | 0x0004 | 0x4000, (uint)Keys.F);   // MOD_WIN | MOD_SHIFT | MOD_NOREPEAT
        }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == 0x0312) action();   // WM_HOTKEY
            base.WndProc(ref m);
        }

        public void Dispose()
        {
            UnregisterHotKey(Handle, 1);
            DestroyHandle();
        }
    }

    /// <summary>Freigaben als Netzlaufwerke verbinden.</summary>
    public static class Drives
    {
        public static async Task MapAll()
        {
            try
            {
                var j = await AppMain.Api.Get("/api/app/shares");
                string server = j?["server"]?.ToString();
                AppMain.Settings.Server = server; AppMain.Settings.Save();
                var used = new HashSet<char>(DriveInfo.GetDrives().Select(d => char.ToUpperInvariant(d.Name[0])));
                var mapped = new List<string>();
                foreach (var s in j?["shares"]?.AsArray() ?? new JsonArray())
                {
                    string name = s?["name"]?.ToString();
                    string unc = $@"\\{server}\{name}";
                    if (DriveInfo.GetDrives().Any(d => d.DriveType == DriveType.Network && Net.UncOf(d.Name).Equals(unc, StringComparison.OrdinalIgnoreCase))) continue;
                    char letter = "ZYXWVUTSRQPONMLKJIHG".FirstOrDefault(c => !used.Contains(c));
                    if (letter == '\0') break;
                    used.Add(letter);
                    var p = Process.Start(new ProcessStartInfo("net.exe", $"use {letter}: \"{unc}\" /persistent:yes") { CreateNoWindow = true, UseShellExecute = false });
                    await Task.Run(() => p.WaitForExit(20000));
                    if (p.ExitCode == 0) mapped.Add($"{letter}: {name}");
                }
                AppMain.Tray.Info("Laufwerke", mapped.Count > 0 ? "Verbunden: " + string.Join(", ", mapped) : "Alle Freigaben sind schon verbunden (oder der Server ist nicht im Netz).");
            }
            catch (Exception e) { AppMain.Tray.Info("Laufwerke verbinden fehlgeschlagen", e.Message, ToolTipIcon.Warning); }
        }
    }

    public static class Net
    {
        [DllImport("mpr.dll", CharSet = CharSet.Unicode)] static extern int WNetGetConnection(string local, System.Text.StringBuilder remote, ref int len);

        public static string UncOf(string drive)
        {
            var sb = new System.Text.StringBuilder(512); int n = sb.Capacity;
            return WNetGetConnection(drive.Substring(0, 2), sb, ref n) == 0 ? sb.ToString() : "";
        }
    }

    /// <summary>Autostart, Explorer-Rechtsklick, Sprungliste.</summary>
    public static class Integration
    {
        public static void Apply()
        {
            try
            {
                using (var run = Registry.CurrentUser.CreateSubKey(@"Software\Microsoft\Windows\CurrentVersion\Run"))
                {
                    if (AppMain.Settings.Autostart) run.SetValue("RAIDPool", $"\"{AppMain.Exe}\" --tray");
                    else run.DeleteValue("RAIDPool", false);
                }
                foreach (var cls in new[] { "*", "Directory" })
                {
                    string k = $@"Software\Classes\{cls}\shell\RAIDPool";
                    if (!AppMain.Settings.ContextMenu) { Registry.CurrentUser.DeleteSubKeyTree(k, false); continue; }
                    using var key = Registry.CurrentUser.CreateSubKey(k);
                    key.SetValue("MUIVerb", "RAIDPool");
                    key.SetValue("Icon", AppMain.Exe);
                    key.SetValue("SubCommands", "");
                    void Sub(string id, string label, string arg)
                    {
                        using var c = Registry.CurrentUser.CreateSubKey($@"{k}\shell\{id}");
                        c.SetValue("MUIVerb", label);
                        using var cmd = Registry.CurrentUser.CreateSubKey($@"{k}\shell\{id}\command");
                        cmd.SetValue("", $"\"{AppMain.Exe}\" {arg} \"%1\"");
                    }
                    Sub("1link", "Freigabe-Link erstellen", "--link");
                    Sub("2show", "In RAIDPool zeigen", "--reveal");
                    Sub("3dup", "Duplizierung und Inhaltssuche …", "--reveal");
                    Sub("4zip", "Als ZIP packen", "--zip");
                    using (var z = Registry.CurrentUser.CreateSubKey($@"{k}\shell\4zip")) z.SetValue("MultiSelectModel", "Player");
                }
                // Entpacken direkt am Archiv (ohne 7-Zip/WinRAR): ZIP, 7z, RAR, TAR, GZ, BZ2, XZ
                foreach (var ext in Archive.Exts)
                {
                    string k = $@"Software\Classes\SystemFileAssociations\{ext}\shell";
                    if (!AppMain.Settings.ContextMenu) { Registry.CurrentUser.DeleteSubKeyTree(k + @"\RAIDPool.x1", false); Registry.CurrentUser.DeleteSubKeyTree(k + @"\RAIDPool.x2", false); continue; }
                    void Verb(string id, string label, string arg)
                    {
                        using var v = Registry.CurrentUser.CreateSubKey($@"{k}\{id}");
                        v.SetValue("MUIVerb", label);
                        v.SetValue("Icon", AppMain.Exe);
                        using var c = Registry.CurrentUser.CreateSubKey($@"{k}\{id}\command");
                        c.SetValue("", $"\"{AppMain.Exe}\" {arg} \"%1\"");
                    }
                    Verb("RAIDPool.x1", "Hier entpacken (RAIDPool)", "--extract-here");
                    Verb("RAIDPool.x2", "Entpacken in eigenen Ordner (RAIDPool)", "--extract");
                }
                DefaultManager(AppMain.Settings.DefaultFileManager);
            }
            catch { }
        }

        /// <summary>Optional: Ordner (Doppelklick, Win+E) in RAIDPool statt im Explorer öffnen. Rückgängig = Schlüssel löschen.</summary>
        static void DefaultManager(bool on)
        {
            const string WinE = @"Software\Classes\CLSID\{52205fd8-5dfb-447d-801a-d0b52f2e83e1}";
            foreach (var cls in new[] { "Directory", "Drive" })
            {
                string k = $@"Software\Classes\{cls}\shell";
                if (!on)
                {
                    Registry.CurrentUser.DeleteSubKeyTree(k + @"\openinraidpool", false);
                    using var sk = Registry.CurrentUser.OpenSubKey(k, true);
                    if (sk?.GetValue("")?.ToString() == "openinraidpool") sk.DeleteValue("", false);
                    continue;
                }
                using (var sh = Registry.CurrentUser.CreateSubKey(k)) sh.SetValue("", "openinraidpool");
                using (var v = Registry.CurrentUser.CreateSubKey(k + @"\openinraidpool")) { v.SetValue("", "In RAIDPool öffnen"); v.SetValue("Icon", AppMain.Exe); }
                using (var c = Registry.CurrentUser.CreateSubKey(k + @"\openinraidpool\command")) c.SetValue("", $"\"{AppMain.Exe}\" --open \"%V\"");
            }
            if (!on) { Registry.CurrentUser.DeleteSubKeyTree(WinE, false); return; }
            using (var c = Registry.CurrentUser.CreateSubKey(WinE + @"\shell\opennewwindow\command"))
            {
                c.SetValue("", $"\"{AppMain.Exe}\" --open");
                c.SetValue("DelegateExecute", "");
            }
        }

        public static void JumpList()
        {
            try
            {
                var jl = new System.Windows.Shell.JumpList();
                jl.JumpItems.Add(new System.Windows.Shell.JumpTask { Title = "Startseite", ApplicationPath = AppMain.Exe, Arguments = "--start", IconResourcePath = AppMain.Exe });
                jl.JumpItems.Add(new System.Windows.Shell.JumpTask { Title = "Neues Fenster", ApplicationPath = AppMain.Exe, Arguments = "--new-window", IconResourcePath = AppMain.Exe });
                jl.JumpItems.Add(new System.Windows.Shell.JumpTask { Title = "Schnellsuche", ApplicationPath = AppMain.Exe, Arguments = "--search", IconResourcePath = AppMain.Exe });
                jl.ShowRecentCategory = false;
                jl.Apply();
            }
            catch { }
        }
    }
}
