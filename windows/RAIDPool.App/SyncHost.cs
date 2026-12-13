using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Pipes;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json.Nodes;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.Win32.SafeHandles;

namespace RAIDPoolApp
{
    /// <summary>RAIDPool im Windows-Explorer (wie OneDrive): startet den Cloud-Files-Anbieter (RAIDPoolSync.exe) und
    /// beantwortet dessen Fragen über die Pipe „RAIDPool.Sync.v1“ – Ordnerinhalt, Dateidaten, Hochladen, Löschen, Umbenennen.
    /// Der Sync-Ordner ist zugleich der Offline-Ordner der App.</summary>
    public static class SyncHost
    {
        /// <summary>Sync-Ordner. Beim ersten Einschalten ein neuer, leerer Ordner – ein schon vorhandener Ordner mit eigenen
        /// Dateien wird nie dafür genommen, damit nichts davon ungewollt auf den Server wandert.</summary>
        public static string Root
        {
            get
            {
                var s = AppMain.Settings;
                if (!string.IsNullOrEmpty(s.SyncRoot)) return s.SyncRoot;
                string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
                foreach (var n in new[] { "RAIDPool", "RAIDPool Server", "RAIDPool Server 2", "RAIDPool Server 3" })
                {
                    string p = Path.Combine(home, n);
                    if (!Directory.Exists(p) || !Directory.EnumerateFileSystemEntries(p).Any()) { s.SyncRoot = p; s.Save(); return p; }
                }
                s.SyncRoot = Path.Combine(home, "RAIDPool " + DateTime.Now.ToString("yyyyMMddHHmm")); s.Save();
                return s.SyncRoot;
            }
        }
        static string Exe => Path.Combine(AppContext.BaseDirectory, "RAIDPoolSync.exe");
        static Process proc;
        static bool started;
        public static bool Available => File.Exists(Exe);
        public static bool Running => started && proc != null && !proc.HasExited;
        static Dictionary<string, string> rootIds = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        static Dictionary<string, string> rootNames = new Dictionary<string, string>();

        public static void Apply()
        {
            if (AppMain.Settings.ExplorerSync && Available) Start(); else Stop(unregister: true);
        }

        static void Start()
        {
            if (Running) return;
            if (!started)
            {
                started = true;
                for (int i = 0; i < 6; i++) new Thread(PipeLoop) { IsBackground = true }.Start();
            }
            try
            {
                Directory.CreateDirectory(Root);
                try { File.Delete(StatusFile); } catch { }
                proc = Process.Start(new ProcessStartInfo(Exe, $"\"{Root}\" \"{AppMain.Exe}\"") { UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = AppContext.BaseDirectory });
                proc.EnableRaisingEvents = true;
                var me = proc;
                proc.Exited += (_, __) =>
                {   // unerwartet beendet: Grund melden
                    if (proc != me || !AppMain.Settings.ExplorerSync) return;
                    string st = ""; try { st = File.ReadAllText(StatusFile); } catch { }
                    AppMain.Tray?.Info("RAIDPool im Explorer", $"Die Einbindung ist beendet (Code {me.ExitCode}{(st.Length > 0 ? ": " + st : "")}). Bitte Windows 10 1809 oder neuer verwenden – sonst die Meldung an Claude schicken.");
                };
                _ = Task.Run(async () =>
                {   // ohne Explorer-Eintrag angemeldet (ältere Windows-Versionen / ohne Paket-Identität): Eintrag links selbst anlegen
                    for (int i = 0; i < 20; i++)
                    {
                        await Task.Delay(1000);
                        string st = ""; try { st = File.ReadAllText(StatusFile).Trim(); } catch { }
                        if (st == "cf") { NavPane(true); return; }
                        if (st == "winrt") { NavPane(false); return; }
                        if (st.StartsWith("error")) return;
                    }
                });
            }
            catch (Exception e) { AppMain.Tray?.Info("Explorer-Einbindung", "Konnte nicht starten: " + e.Message); }
        }

        static string StatusFile => Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "RAIDPool", "sync-status.txt");
        public static string LastStatus { get { try { return File.ReadAllText(StatusFile).Trim(); } catch { return ""; } } }

        /// <summary>Eintrag „RAIDPool“ links im Explorer (Navigationsbereich), wie ihn Cloud-Anbieter anlegen.</summary>
        static void NavPane(bool on)
        {
            const string clsid = "{7C1AE966-3B4D-4E2A-9F11-524149445053}";
            try
            {
                var cu = Microsoft.Win32.Registry.CurrentUser;
                if (!on)
                {
                    cu.DeleteSubKeyTree(@"Software\Classes\CLSID\" + clsid, false);
                    cu.DeleteSubKeyTree(@"Software\Microsoft\Windows\CurrentVersion\Explorer\Desktop\NameSpace\" + clsid, false);
                    using var hd = cu.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Explorer\HideDesktopIcons\NewStartPanel", true); hd?.DeleteValue(clsid, false);
                    return;
                }
                using (var k = cu.CreateSubKey(@"Software\Classes\CLSID\" + clsid))
                {
                    k.SetValue("", "RAIDPool");
                    k.SetValue("System.IsPinnedToNameSpaceTree", 1, Microsoft.Win32.RegistryValueKind.DWord);
                    k.SetValue("SortOrderIndex", 0x42, Microsoft.Win32.RegistryValueKind.DWord);
                    using (var i = k.CreateSubKey("DefaultIcon")) i.SetValue("", AppMain.Exe + ",0");
                    using (var s = k.CreateSubKey(@"InProcServer32")) s.SetValue("", @"%SystemRoot%\system32\shell32.dll", Microsoft.Win32.RegistryValueKind.ExpandString);
                    using (var inst = k.CreateSubKey("Instance"))
                    {
                        inst.SetValue("CLSID", "{0E5AAE11-A475-4c5b-AB00-C66DE400274E}");
                        using var bag = inst.CreateSubKey("InitPropertyBag");
                        bag.SetValue("Attributes", 0x11, Microsoft.Win32.RegistryValueKind.DWord);
                        bag.SetValue("TargetFolderPath", Root, Microsoft.Win32.RegistryValueKind.ExpandString);
                    }
                    using (var sf = k.CreateSubKey("ShellFolder"))
                    {
                        sf.SetValue("FolderValueFlags", 0x28, Microsoft.Win32.RegistryValueKind.DWord);
                        sf.SetValue("Attributes", unchecked((int)0xF080004D), Microsoft.Win32.RegistryValueKind.DWord);
                    }
                }
                using (var ns = cu.CreateSubKey(@"Software\Microsoft\Windows\CurrentVersion\Explorer\Desktop\NameSpace\" + clsid)) ns.SetValue("", "RAIDPool");
                using (var hd = cu.CreateSubKey(@"Software\Microsoft\Windows\CurrentVersion\Explorer\HideDesktopIcons\NewStartPanel")) hd.SetValue(clsid, 1, Microsoft.Win32.RegistryValueKind.DWord);
                SHChangeNotify(0x08000000, 0, IntPtr.Zero, IntPtr.Zero);   // Explorer neu einlesen lassen
            }
            catch { }
        }
        [DllImport("shell32.dll")] static extern void SHChangeNotify(int e, int f, IntPtr a, IntPtr b);

        public static void Stop(bool unregister)
        {
            try { if (proc != null && !proc.HasExited) proc.Kill(); } catch { }
            proc = null;
            if (unregister) NavPane(false);
            if (unregister && Available && Directory.Exists(Root))
            {
                try { Process.Start(new ProcessStartInfo(Exe, $"--unregister \"{Root}\"") { UseShellExecute = false, CreateNoWindow = true })?.WaitForExit(15000); } catch { }
            }
        }

        // ---------- Zuordnung Ordner im Sync-Ordner ↔ Ort auf dem Server ----------
        static async Task LoadRoots()
        {
            var r = await AppMain.Api.Get("/api/fm/roots");
            var ids = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase); var names = new Dictionary<string, string>();
            foreach (var x in r?["roots"]?.AsArray() ?? new JsonArray())
            {
                string id = x?["id"]?.ToString(), name = Safe(x?["name"]?.ToString() ?? id);
                if (id == null || ids.ContainsKey(name)) continue;
                ids[name] = id; names[id] = name;
            }
            rootIds = ids; rootNames = names;
        }
        static string Safe(string s) => string.Concat((s ?? "").Select(c => Path.GetInvalidFileNameChars().Contains(c) ? '_' : c)).Trim();

        /// <summary>„Pool\Ordner\Datei“ → (Ort, „Ordner/Datei“)</summary>
        static async Task<(string root, string path)> Map(string rel)
        {
            rel = (rel ?? "").Trim('\\');
            string first = rel.Contains('\\') ? rel.Substring(0, rel.IndexOf('\\')) : rel;
            if (!rootIds.ContainsKey(first)) await LoadRoots();
            if (!rootIds.TryGetValue(first, out var id)) throw new Exception("Unbekannter Ort");
            return (id, rel.Length > first.Length ? rel.Substring(first.Length + 1).Replace('\\', '/') : "");
        }

        /// <summary>Lokaler Pfad im Sync-Ordner für einen Ort auf dem Server (null, wenn der Ort unbekannt ist).</summary>
        public static string LocalOf(string root, string path)
        {
            if (!rootNames.ContainsKey(root)) { try { Task.Run(LoadRoots).Wait(8000); } catch { } }   // nicht auf dem UI-Thread warten (sonst Verklemmung)
            if (!rootNames.TryGetValue(root, out var name)) return null;
            return Path.Combine(Root, name, (path ?? "").Replace('/', '\\'));
        }

        // ---------- Pipe ----------
        static void PipeLoop()
        {
            while (true)
            {
                try
                {
                    using var p = new NamedPipeServerStream("RAIDPool.Sync.v1", PipeDirection.InOut, NamedPipeServerStream.MaxAllowedServerInstances, PipeTransmissionMode.Byte);
                    p.WaitForConnection();
                    var line = new List<byte>();
                    int b;
                    while ((b = p.ReadByte()) >= 0 && b != '\n') line.Add((byte)b);
                    var parts = Encoding.UTF8.GetString(line.ToArray()).Split('\t');
                    byte[] res = null;
                    try { res = Handle(parts).GetAwaiter().GetResult(); } catch { res = null; }
                    p.Write(BitConverter.GetBytes(res == null ? -1L : res.LongLength), 0, 8);
                    if (res != null && res.Length > 0) p.Write(res, 0, res.Length);
                    p.Flush();
                    try { p.WaitForPipeDrain(); } catch { }
                }
                catch { Thread.Sleep(200); }
            }
        }

        static async Task<byte[]> Handle(string[] a)
        {
            switch (a[0])
            {
                case "P": return Array.Empty<byte>();   // lebt die App noch?
                case "L":
                    {
                        if (!AppMain.Api.Online) await AppMain.Api.Resolve(true);
                        var sb = new StringBuilder();
                        if (a.Length < 2 || a[1].Trim('\\').Length == 0)
                        {
                            await LoadRoots();
                            foreach (var n in rootIds.Keys) sb.Append("D\t0\t0\t").Append(n).Append('\n');
                            return Encoding.UTF8.GetBytes(sb.ToString());
                        }
                        var (root, path) = await Map(a[1]);
                        var l = await AppMain.Api.Get("/api/fm/list?root=" + Uri.EscapeDataString(root) + "&path=" + Uri.EscapeDataString(path));
                        // Duplizierung: wie oft liegt jede Datei auf den Platten (für das Status-Symbol im Explorer)
                        JsonNode meta = null;
                        if (root.StartsWith("pool:") || root.StartsWith("share:"))
                            try { meta = (await AppMain.Api.Get("/api/fm/meta?root=" + Uri.EscapeDataString(root) + "&path=" + Uri.EscapeDataString(path) + "&want=copies"))?["items"]; } catch { }
                        foreach (var x in l?["items"]?.AsArray() ?? new JsonArray())
                        {
                            if (x?["online"]?.GetValue<bool>() == true) continue;   // nur in der Cloud: nicht als Datei anbieten
                            bool dir = x?["dir"]?.GetValue<bool>() == true || x?["kind"]?.ToString() == "folder";
                            long size = 0, mt = 0;
                            try { size = (long)(x?["size"]?.GetValue<double>() ?? 0); } catch { }
                            try { mt = (long)(x?["mtime"]?.GetValue<double>() ?? 0); } catch { }
                            string cp = meta?[x?["name"]?.ToString() ?? ""]?["copies"]?.ToString() ?? "";
                            sb.Append(dir ? 'D' : 'F').Append('\t').Append(size).Append('\t').Append(mt).Append('\t').Append(x?["name"]).Append('\t').Append(cp).Append('\n');
                        }
                        return Encoding.UTF8.GetBytes(sb.ToString());
                    }
                case "R":
                    {
                        var (root, path) = await Map(a[1]);
                        long off = long.Parse(a[2]), len = long.Parse(a[3]);
                        var (code, _, body) = await AppMain.Api.Stream("GET", "/api/fm/raw?root=" + Uri.EscapeDataString(root) + "&path=" + Uri.EscapeDataString(path), null, null, $"bytes={off}-{off + len - 1}");
                        using (body)
                        {
                            if (code != 206 && code != 200) return null;
                            var buf = new byte[len]; int got = 0, n;
                            if (code == 200 && off > 0) { var skip = new byte[1 << 16]; long left = off; while (left > 0 && (n = await body.ReadAsync(skip, 0, (int)Math.Min(skip.Length, left))) > 0) left -= n; }
                            while (got < len && (n = await body.ReadAsync(buf, got, (int)(len - got))) > 0) got += n;
                            return got == len ? buf : null;
                        }
                    }
                case "U":
                    {
                        var (root, path) = await Map(a[1]);
                        string local = Path.Combine(Root, a[1]);
                        string dir = path.Contains('/') ? path.Substring(0, path.LastIndexOf('/')) : "";
                        await AppMain.Api.Upload(root, dir, Path.GetFileName(local), local);
                        return Array.Empty<byte>();
                    }
                case "K":
                    {
                        var (root, path) = await Map(a[1]);
                        string dir = path.Contains('/') ? path.Substring(0, path.LastIndexOf('/')) : "";
                        try { await AppMain.Api.Post("/api/fm/mkdir", new { root, path = dir, name = path.Substring(path.LastIndexOf('/') + 1) }); }
                        catch (Exception e) when (e.Message.Contains("existiert") || e.Message.Contains("exist")) { }
                        return Array.Empty<byte>();
                    }
                case "X":
                    {
                        var (root, path) = await Map(a[1]);
                        await AppMain.Api.Post("/api/fm/delete", new { root, paths = new[] { path } });   // landet auf dem Server im Papierkorb
                        return Array.Empty<byte>();
                    }
                case "M":
                    {
                        var (r1, p1) = await Map(a[1]); var (r2, p2) = await Map(a[2]);
                        string d1 = p1.Contains('/') ? p1.Substring(0, p1.LastIndexOf('/')) : "", d2 = p2.Contains('/') ? p2.Substring(0, p2.LastIndexOf('/')) : "";
                        string n2 = p2.Substring(p2.LastIndexOf('/') + 1);
                        if (r1 == r2 && d1 == d2) { await AppMain.Api.Post("/api/fm/rename", new { root = r1, path = p1, name = n2 }); return Array.Empty<byte>(); }
                        // verschoben: auf dem Server ebenfalls verschieben (läuft dort als Auftrag), Namen danach angleichen
                        await AppMain.Api.Post("/api/fm/transfer", new { op = "move", items = new[] { new { root = r1, path = p1 } }, dest = new { root = r2, path = d2 }, conflict = "rename" });
                        string n1 = p1.Substring(p1.LastIndexOf('/') + 1);
                        if (n1 != n2)
                        {
                            for (int i = 0; i < 30; i++)
                            {
                                await Task.Delay(1000);
                                try { await AppMain.Api.Post("/api/fm/rename", new { root = r2, path = (d2.Length > 0 ? d2 + "/" : "") + n1, name = n2 }); break; } catch { }
                            }
                        }
                        return Array.Empty<byte>();
                    }
            }
            return null;
        }

        // ---------- Offline verfügbar machen / Platz freigeben (Windows-Pinzustand, wie bei OneDrive) ----------
        [DllImport("cldapi.dll")] static extern int CfSetPinState(SafeFileHandle h, int state, int flags, IntPtr ov);
        [DllImport("cldapi.dll")] static extern int CfHydratePlaceholder(SafeFileHandle h, long off, long len, int flags, IntPtr ov);
        [DllImport("cldapi.dll")] static extern int CfDehydratePlaceholder(SafeFileHandle h, long off, long len, int flags, IntPtr ov);
        [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
        static extern SafeFileHandle CreateFileW(string name, uint access, uint share, IntPtr sa, uint disp, uint flags, IntPtr tmpl);
        const uint FILE_READ_ATTRIBUTES = 0x80, FILE_WRITE_ATTRIBUTES = 0x100, GENERIC_READ = 0x80000000, FILE_WRITE_DATA = 0x2, SHARE_ALL = 7, OPEN_EXISTING = 3, BACKUP = 0x02000000;
        const int PIN_PINNED = 1, PIN_UNPINNED = 2, PIN_UNSPECIFIED = 0, RECURSE = 1;

        static SafeFileHandle Open(string p, uint access) => CreateFileW(p, access, SHARE_ALL, IntPtr.Zero, OPEN_EXISTING, BACKUP, IntPtr.Zero);

        /// <summary>Platzhalter bis zu diesem Pfad anlegen lassen: Windows legt sie erst an, wenn jemand den Ordner
        /// auflistet. Wer im Dateimanager der App klickt, war im Explorer-Ordner noch nie – dann gibt es die Datei dort noch nicht.</summary>
        static void Ensure(string local)
        {
            string root = Root.TrimEnd('\\');
            if (!local.StartsWith(root, StringComparison.OrdinalIgnoreCase)) return;
            string cur = root;
            foreach (var seg in local.Substring(root.Length).Trim('\\').Split('\\'))
            {
                try { if (Directory.Exists(cur)) foreach (var _ in Directory.EnumerateFileSystemEntries(cur)) { } } catch { }
                string next = Path.Combine(cur, seg);
                // schon früher angelegter Ordner, in dem der Eintrag noch fehlt (neu auf dem Server): sofort abgleichen lassen
                if (!File.Exists(next) && !Directory.Exists(next) && Directory.Exists(cur)) RefreshNow(cur.Substring(root.Length).Trim('\\'));
                cur = next;
            }
        }

        /// <summary>Den Explorer-Dienst bitten, einen Ordner sofort mit dem Server abzugleichen.</summary>
        static bool RefreshNow(string rel)
        {
            try
            {
                using var p = new NamedPipeClientStream(".", "RAIDPool.SyncCtl.v1", PipeDirection.InOut);
                p.Connect(3000);
                var b = Encoding.UTF8.GetBytes(rel + "\n"); p.Write(b, 0, b.Length); p.Flush();
                var t = Task.Run(() => p.ReadByte());
                return t.Wait(120000) && t.Result == '1';
            }
            catch (Exception e) { LocalFs.Diag("offline verfügbar: abgleich anfragen fehlgeschlagen – " + e.GetType().Name); return false; }
        }

        public static async Task<int> Pin(string local, bool keep)
        {
            int n = 0, bad = 0; string err = null;
            await Task.Run(() =>
            {
                Ensure(local);
                if (!File.Exists(local) && !Directory.Exists(local))
                {   // genauer festhalten, wo es hakt (ohne Namen): welche Ebene fehlt, wie viel liegt im Ordner darüber
                    string r0 = Root.TrimEnd('\\'); var segs = local.Substring(Math.Min(local.Length, r0.Length)).Trim('\\').Split('\\');
                    string cur = r0; int lvl = 0; int cnt = -1;
                    for (; lvl < segs.Length; lvl++)
                    {
                        try { cnt = Directory.Exists(cur) ? Directory.EnumerateFileSystemEntries(cur).Count() : -1; } catch { cnt = -2; }
                        string next = Path.Combine(cur, segs[lvl]);
                        if (!File.Exists(next) && !Directory.Exists(next)) break;
                        cur = next;
                    }
                    LocalFs.Diag($"offline verfügbar: platzhalter fehlt – ebene {lvl + 1} von {segs.Length}, darüber {cnt} einträge, " +
                                 $"dienst läuft: {Running}, wurzel da: {Directory.Exists(r0)}, unter-sync-ordner: {local.StartsWith(r0, StringComparison.OrdinalIgnoreCase)}");
                    err = "Platzhalter fehlt"; bad++; return;
                }
                using (var h = Open(local, FILE_READ_ATTRIBUTES | FILE_WRITE_ATTRIBUTES))
                {
                    if (h.IsInvalid) err = "Anheften: Windows-Fehler " + Marshal.GetLastWin32Error();
                    else { int hr = CfSetPinState(h, keep ? PIN_PINNED : PIN_UNSPECIFIED, RECURSE, IntPtr.Zero); if (hr < 0) err = $"Anheften: 0x{hr:X8}"; }
                }
                // Inhalte holen: Ordner durchgehen (legt die Platzhalter an), jede Datei vollständig laden
                IEnumerable<string> files = Directory.Exists(local) ? Directory.EnumerateFiles(local, "*", SearchOption.AllDirectories) : new[] { local };
                foreach (var f in files)
                {
                    if (StateOf(f) != null) { n++; continue; }          // liegt schon ganz auf dem PC
                    using var h = Open(f, GENERIC_READ);
                    if (h.IsInvalid) { bad++; err ??= "Öffnen: Windows-Fehler " + Marshal.GetLastWin32Error(); continue; }
                    int hr = CfHydratePlaceholder(h, 0, -1, 0, IntPtr.Zero);
                    if (hr >= 0) n++; else { bad++; err ??= $"Laden: 0x{hr:X8}"; }
                }
            });
            if (err != null) LocalFs.Diag($"offline verfügbar: {n} ok, {bad} fehlgeschlagen – {err}");
            if (n == 0 && bad > 0) throw new Exception(err);
            return n;
        }

        public static async Task Free(string local)
        {
            await Task.Run(() =>
            {
                using (var h = Open(local, FILE_READ_ATTRIBUTES | FILE_WRITE_ATTRIBUTES)) if (!h.IsInvalid) CfSetPinState(h, PIN_UNPINNED, RECURSE, IntPtr.Zero);
                IEnumerable<string> files = Directory.Exists(local) ? Directory.EnumerateFiles(local, "*", SearchOption.AllDirectories) : new[] { local };
                foreach (var f in files)
                {
                    using var h = Open(f, GENERIC_READ | FILE_WRITE_DATA);
                    if (!h.IsInvalid) CfDehydratePlaceholder(h, 0, -1, 0, IntPtr.Zero);
                }
            });
        }

        /// <summary>"pinned" (immer behalten), "local" (liegt auf dem PC) oder null (nur auf dem Server).</summary>
        public static string StateOf(string local)
        {
            if (local == null) return null;
            var a = (uint)0;
            try { a = (uint)File.GetAttributes(local); } catch { return null; }
            const uint PINNED = 0x80000, RECALL_DATA = 0x400000, RECALL_OPEN = 0x40000, OFFLINE = 0x1000, DIR = 0x10;
            if ((a & PINNED) != 0) return "pinned";
            if ((a & DIR) != 0) return null;
            return (a & (RECALL_DATA | RECALL_OPEN | OFFLINE)) == 0 ? "local" : null;
        }
    }
}
