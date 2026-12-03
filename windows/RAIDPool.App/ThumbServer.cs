using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Pipes;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.Win32;

namespace RAIDPoolApp
{
    /// <summary>Gegenstelle der Explorer-Erweiterung: liefert für Dateien auf dem RAIDPool-Server das fertige
    /// Vorschaubild vom Server, damit Windows große Fotos und Videos nicht übers Netz lesen muss.</summary>
    public static class ThumbServer
    {
        const string PipeName = "RAIDPool.Thumb.v1";
        public const string Clsid = "{7C1AE966-3B4D-4E2A-9F11-52414944504F}";
        const string ThumbKey = "{e357fccd-a995-4576-b01f-234630154e96}";
        public static readonly string[] Exts = { ".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif",
            ".cr2", ".cr3", ".nef", ".arw", ".dng", ".raf", ".orf", ".rw2", ".mp4", ".m4v", ".mov", ".mkv", ".avi", ".wmv", ".mts", ".m2ts", ".3gp", ".webm", ".mpg", ".mpeg" };

        public static void Start()
        {
            for (int k = 0; k < 8; k++) new Thread(Loop) { IsBackground = true, Name = "thumb-pipe" }.Start();
        }

        static void Loop()
        {
            while (true)
            {
                try
                {
                    using var s = new NamedPipeServerStream(PipeName, PipeDirection.InOut, NamedPipeServerStream.MaxAllowedServerInstances, PipeTransmissionMode.Byte, PipeOptions.None);
                    s.WaitForConnection();
                    var req = ReadRequest(s);
                    byte[] img = null;
                    if (req != null)
                    {
                        try { var t = Get(req.Value.path, req.Value.size); img = t.Wait(6000) ? t.Result : null; } catch { img = null; }
                    }
                    var len = BitConverter.GetBytes(img?.Length ?? 0);
                    s.Write(len, 0, 4);
                    if (img != null) s.Write(img, 0, img.Length);
                    s.Flush();
                    try { s.WaitForPipeDrain(); } catch { }
                }
                catch { Thread.Sleep(200); }
            }
        }


        static (string path, int size)? ReadRequest(Stream s)
        {
            var buf = new List<byte>();
            int nl = 0;
            while (nl < 2 && buf.Count < 8192)
            {
                int b = s.ReadByte();
                if (b < 0) break;
                if (b == '\n') nl++;
                buf.Add((byte)b);
            }
            var parts = Encoding.UTF8.GetString(buf.ToArray()).Split('\n');
            if (parts.Length < 2 || !int.TryParse(parts[1], out var size)) return null;
            return (parts[0], size);
        }

        static readonly Dictionary<string, (DateTime t, bool ok)> hosts = new Dictionary<string, (DateTime, bool)>(StringComparer.OrdinalIgnoreCase);

        /// <summary>Gehört der Rechnername im Pfad zum RAIDPool-Server? (Name, Alias oder gleiche IP)</summary>
        static bool IsOurHost(string host)
        {
            lock (hosts) if (hosts.TryGetValue(host, out var c) && (DateTime.Now - c.t).TotalMinutes < 10) return c.ok;
            bool ok = string.Equals(host, AppMain.Settings.Server, StringComparison.OrdinalIgnoreCase);
            if (!ok)
            {
                try
                {
                    var srv = new Uri(Api.Norm(AppMain.Settings.LocalUrl)).Host;
                    var a = System.Net.Dns.GetHostAddresses(host);
                    var b = System.Net.Dns.GetHostAddresses(srv);
                    ok = a.Any(x => b.Any(y => x.Equals(y)));
                    if (!ok && !string.IsNullOrEmpty(AppMain.Settings.Server))
                    {
                        var c2 = System.Net.Dns.GetHostAddresses(AppMain.Settings.Server);
                        ok = a.Any(x => c2.Any(y => x.Equals(y)));
                    }
                }
                catch { }
            }
            lock (hosts) hosts[host] = (DateTime.Now, ok);
            return ok;
        }

        static async Task<byte[]> Get(string path, int size)
        {
            string ext = Path.GetExtension(path).ToLowerInvariant();
            if (!Exts.Contains(ext)) return null;
            string unc = path;
            if (path.Length > 2 && path[1] == ':') { var u = Net.UncOf(path.Substring(0, 2)); if (u.Length == 0) return null; unc = u + path.Substring(2); }
            if (!unc.StartsWith(@"\\")) return null;
            string host = unc.TrimStart('\\').Split('\\')[0];
            if (!IsOurHost(host)) return null;
            (string root, string rel) target;
            try { target = await Explorer.ToPool(unc); }
            catch { return null; }   // keine RAIDPool-Freigabe
            int s = size <= 256 ? 320 : size <= 640 ? 640 : 1600;
            return await AppMain.Api.GetBytes("/api/fm/thumb?root=" + Uri.EscapeDataString(target.root) + "&path=" + Uri.EscapeDataString(target.rel) + "&size=" + s);
        }

        // ------------------------------------------------------------------ Einrichten / Entfernen
        [DllImport("shell32.dll")] static extern void SHChangeNotify(int eventId, uint flags, IntPtr a, IntPtr b);

        static string ReadDefault(RegistryKey baseKey, string sub)
        {
            try { using var k = baseKey.OpenSubKey(sub); return k?.GetValue("") as string; } catch { return null; }
        }

        /// <summary>Bisherigen Vorschau-Anbieter eines Dateityps finden (so wie Windows ihn sucht).</summary>
        static string FindOriginal(string ext)
        {
            string progId = ReadDefault(Registry.CurrentUser, @"Software\Classes\" + ext) ?? ReadDefault(Registry.LocalMachine, @"Software\Classes\" + ext);
            string perceived = null;
            try { using var k = Registry.ClassesRoot.OpenSubKey(ext); perceived = k?.GetValue("PerceivedType") as string; } catch { }
            var places = new List<(RegistryKey, string)>();
            if (!string.IsNullOrEmpty(progId))
            {
                places.Add((Registry.CurrentUser, $@"Software\Classes\{progId}\ShellEx\{ThumbKey}"));
                places.Add((Registry.LocalMachine, $@"Software\Classes\{progId}\ShellEx\{ThumbKey}"));
            }
            places.Add((Registry.CurrentUser, $@"Software\Classes\{ext}\ShellEx\{ThumbKey}"));
            places.Add((Registry.LocalMachine, $@"Software\Classes\{ext}\ShellEx\{ThumbKey}"));
            places.Add((Registry.LocalMachine, $@"Software\Classes\SystemFileAssociations\{ext}\ShellEx\{ThumbKey}"));
            if (!string.IsNullOrEmpty(perceived)) places.Add((Registry.LocalMachine, $@"Software\Classes\SystemFileAssociations\{perceived}\ShellEx\{ThumbKey}"));
            foreach (var (b, p) in places)
            {
                var v = ReadDefault(b, p);
                if (!string.IsNullOrEmpty(v) && !string.Equals(v, Clsid, StringComparison.OrdinalIgnoreCase)) return v;
            }
            return null;
        }

        public static void Apply(bool on)
        {
            try
            {
                var dlls = Directory.GetFiles(AppContext.BaseDirectory, "RAIDPoolThumb-*.dll").OrderByDescending(File.GetLastWriteTimeUtc).ToList();
                string dll = dlls.FirstOrDefault();
                foreach (var old in dlls.Skip(1)) { try { File.Delete(old); } catch { /* noch vom Explorer geladen */ } }
                if (on && dll == null) on = false;
                using var orig = Registry.CurrentUser.CreateSubKey(@"Software\RAIDPool\ThumbOrig");
                if (on)
                {
                    using (var c = Registry.CurrentUser.CreateSubKey($@"Software\Classes\CLSID\{Clsid}"))
                    {
                        c.SetValue("", "RAIDPool – Vorschaubilder vom Server");
                        c.SetValue("DisableProcessIsolation", 1, RegistryValueKind.DWord);
                    }
                    using (var s = Registry.CurrentUser.CreateSubKey($@"Software\Classes\CLSID\{Clsid}\InprocServer32"))
                    {
                        s.SetValue("", dll);
                        s.SetValue("ThreadingModel", "Apartment");
                    }
                }
                foreach (var ext in Exts)
                {
                    string progId = ReadDefault(Registry.CurrentUser, @"Software\Classes\" + ext) ?? ReadDefault(Registry.LocalMachine, @"Software\Classes\" + ext);
                    var keys = new List<string> { $@"Software\Classes\{ext}\ShellEx\{ThumbKey}" };
                    if (!string.IsNullOrEmpty(progId)) keys.Add($@"Software\Classes\{progId}\ShellEx\{ThumbKey}");
                    if (on)
                    {
                        if (orig.GetValue(ext) == null)
                        {
                            var o = FindOriginal(ext);
                            orig.SetValue(ext, o ?? "");
                            foreach (var k in keys)   // eigene Einträge des Nutzers merken, um sie später wiederherzustellen
                            {
                                var cur = ReadDefault(Registry.CurrentUser, k);
                                if (!string.IsNullOrEmpty(cur) && !string.Equals(cur, Clsid, StringComparison.OrdinalIgnoreCase))
                                    orig.SetValue("hkcu|" + k, cur);
                            }
                        }
                        foreach (var k in keys) { using var r = Registry.CurrentUser.CreateSubKey(k); r.SetValue("", Clsid); }
                    }
                    else
                    {
                        foreach (var k in keys)
                        {
                            var cur = ReadDefault(Registry.CurrentUser, k);
                            if (!string.Equals(cur, Clsid, StringComparison.OrdinalIgnoreCase)) continue;
                            var keep = orig.GetValue("hkcu|" + k) as string;
                            if (!string.IsNullOrEmpty(keep)) { using var r = Registry.CurrentUser.CreateSubKey(k); r.SetValue("", keep); }
                            else Registry.CurrentUser.DeleteSubKeyTree(k, false);
                        }
                    }
                }
                if (!on)
                {
                    Registry.CurrentUser.DeleteSubKeyTree($@"Software\Classes\CLSID\{Clsid}", false);
                    Registry.CurrentUser.DeleteSubKeyTree(@"Software\RAIDPool\ThumbOrig", false);
                }
                SHChangeNotify(0x08000000, 0, IntPtr.Zero, IntPtr.Zero);   // SHCNE_ASSOCCHANGED
            }
            catch { }
        }
    }
}
