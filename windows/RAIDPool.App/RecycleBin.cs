using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Principal;
using System.Text;
using System.Text.Json.Nodes;

namespace RAIDPoolApp
{
    /// <summary>Windows-Papierkorb dieses PCs für die Papierkorb-Ansicht des Dateimanagers.
    /// Liest die $I-Dateien direkt (ursprünglicher Pfad, Löschzeit, Größe) – ohne Explorer.</summary>
    static class RecycleBin
    {
        [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
        static extern int SHEmptyRecycleBin(IntPtr hwnd, string root, uint flags);
        const uint SHERB_NOCONFIRMATION = 1, SHERB_NOPROGRESSUI = 2, SHERB_NOSOUND = 4;

        static IEnumerable<string> Bins()
        {
            string sid = WindowsIdentity.GetCurrent().User?.Value;
            if (sid == null) yield break;
            foreach (var d in DriveInfo.GetDrives())
            {
                if (d.DriveType != DriveType.Fixed && d.DriveType != DriveType.Removable) continue;
                string bin;
                try { if (!d.IsReady) continue; bin = Path.Combine(d.RootDirectory.FullName, "$Recycle.Bin", sid); } catch { continue; }
                if (Directory.Exists(bin)) yield return bin;
            }
        }

        static (string orig, DateTime when, long size)? ReadInfo(string iFile)
        {
            try
            {
                var b = File.ReadAllBytes(iFile);
                if (b.Length < 24) return null;
                long ver = BitConverter.ToInt64(b, 0), size = BitConverter.ToInt64(b, 8), ft = BitConverter.ToInt64(b, 16);
                string path;
                if (ver >= 2 && b.Length >= 28) { int n = BitConverter.ToInt32(b, 24); path = Encoding.Unicode.GetString(b, 28, Math.Min(n * 2, b.Length - 28)); }
                else path = Encoding.Unicode.GetString(b, 24, Math.Min(520, b.Length - 24));
                path = path.TrimEnd('\0');
                return (path, DateTime.FromFileTimeUtc(ft), size);
            }
            catch { return null; }
        }

        public static JsonObject List()
        {
            var arr = new JsonArray(); long total = 0; int count = 0;
            var all = new List<(string id, string name, bool dir, string orig, long t, long size)>();
            foreach (var bin in Bins())
            {
                IEnumerable<string> infos;
                try { infos = Directory.EnumerateFiles(bin, "$I*").ToList(); } catch { continue; }
                foreach (var i in infos)
                {
                    var inf = ReadInfo(i); if (inf == null) continue;
                    string r = Path.Combine(bin, "$R" + Path.GetFileName(i).Substring(2));
                    bool dir = Directory.Exists(r);
                    if (!dir && !File.Exists(r)) continue;
                    var (orig, when, size) = inf.Value;
                    all.Add((r, Path.GetFileName(orig), dir, Path.GetDirectoryName(orig) ?? "", new DateTimeOffset(when).ToUnixTimeSeconds(), size));
                }
            }
            foreach (var x in all.OrderByDescending(x => x.t))
            {
                total += x.size; count++;
                if (arr.Count < 5000) arr.Add(new JsonObject { ["id"] = x.id, ["name"] = x.name, ["dir"] = x.dir, ["orig"] = x.orig, ["t"] = x.t, ["size"] = x.size });
            }
            return new JsonObject { ["items"] = arr, ["count"] = count, ["total"] = total };
        }

        static void Check(string r)
        {
            string name = Path.GetFileName(r);
            if (!name.StartsWith("$R") || !Bins().Any(b => string.Equals(Path.GetDirectoryName(r), b, StringComparison.OrdinalIgnoreCase)))
                throw new InvalidOperationException("Ungültiger Eintrag");
        }

        public static int Restore(IEnumerable<string> ids)
        {
            int n = 0;
            foreach (var r in ids)
            {
                Check(r);
                string i = Path.Combine(Path.GetDirectoryName(r), "$I" + Path.GetFileName(r).Substring(2));
                var inf = ReadInfo(i); if (inf == null) continue;
                string target = inf.Value.orig;
                Directory.CreateDirectory(Path.GetDirectoryName(target));
                if (File.Exists(target) || Directory.Exists(target))
                    target = Path.Combine(Path.GetDirectoryName(target), Path.GetFileNameWithoutExtension(target) + " (wiederhergestellt)" + Path.GetExtension(target));
                if (Directory.Exists(r)) Directory.Move(r, target); else File.Move(r, target);
                try { File.Delete(i); } catch { }
                n++;
            }
            return n;
        }

        public static int Purge(IEnumerable<string> ids)
        {
            int n = 0;
            foreach (var r in ids)
            {
                Check(r);
                string i = Path.Combine(Path.GetDirectoryName(r), "$I" + Path.GetFileName(r).Substring(2));
                if (Directory.Exists(r)) Directory.Delete(r, true); else if (File.Exists(r)) File.Delete(r);
                try { File.Delete(i); } catch { }
                n++;
            }
            return n;
        }

        public static void Empty() => SHEmptyRecycleBin(IntPtr.Zero, null, SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND);
    }
}
