using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;
using SharpCompress.Archives;

namespace RAIDPoolApp
{
    /// <summary>Archive (zip/7z/rar/tar) wie Ordner ansehen – nur lesen, nichts entpacken.</summary>
    static class LocalArch
    {
        public static readonly Regex Re = new Regex(@"\.(zip|7z|rar|tar|tgz|tbz2|txz|tar\.gz|tar\.bz2|tar\.xz)$", RegexOptions.IgnoreCase);
        record Ent(string Name, bool Dir, long Size, long MTime);
        static readonly ConcurrentDictionary<string, List<Ent>> Cache = new();

        /// <summary>Pfad im Archiv? → (Archivdatei, innerer Pfad) sonst null.</summary>
        public static (string file, string inner)? Split(string basePath, string rel)
        {
            var parts = (rel ?? "").Replace('\\', '/').Trim('/').Split('/', StringSplitOptions.RemoveEmptyEntries);
            string cur = basePath;
            for (int i = 0; i < parts.Length; i++)
            {
                cur = Path.Combine(cur, parts[i]);
                if (File.Exists(cur)) return Re.IsMatch(parts[i]) ? (cur, string.Join("/", parts.Skip(i + 1))) : null;
                if (!Directory.Exists(cur)) return null;
            }
            return null;
        }

        static List<Ent> Entries(string file)
        {
            var fi = new FileInfo(file);
            string key = file + "|" + fi.Length + "|" + fi.LastWriteTimeUtc.Ticks;
            return Cache.GetOrAdd(key, _ =>
            {
                var l = new List<Ent>();
                using var a = ArchiveFactory.Open(file);
                foreach (var e in a.Entries)
                {
                    if (string.IsNullOrEmpty(e.Key)) continue;
                    long mt = e.LastModifiedTime.HasValue ? new DateTimeOffset(e.LastModifiedTime.Value.ToUniversalTime()).ToUnixTimeSeconds() : 0;
                    l.Add(new Ent(e.Key.Replace('\\', '/').Trim('/'), e.IsDirectory, e.Size, mt));
                }
                return l;
            });
        }

        public static JsonArray List(string file, string inner, Func<string, bool, string> kindOf)
        {
            inner = (inner ?? "").Trim('/');
            string pre = inner.Length > 0 ? inner + "/" : "";
            var seen = new Dictionary<string, JsonObject>(StringComparer.OrdinalIgnoreCase);
            var all = Entries(file);
            bool any = false;
            foreach (var e in all)
            {
                if (!e.Name.StartsWith(pre, StringComparison.Ordinal) || e.Name == inner) continue;
                any = true;
                string rest = e.Name.Substring(pre.Length);
                int k = rest.IndexOf('/');
                string first = k < 0 ? rest : rest.Substring(0, k);
                bool d = e.Dir || k >= 0;
                if (seen.ContainsKey(first) && !d) continue;
                seen[first] = new JsonObject
                {
                    ["name"] = first, ["dir"] = d, ["size"] = d ? null : (JsonNode)e.Size,
                    ["mtime"] = e.MTime, ["ctime"] = e.MTime, ["atime"] = e.MTime,
                    ["kind"] = kindOf(first, d), ["hidden"] = first.StartsWith("."), ["inArchive"] = true
                };
            }
            if (inner.Length > 0 && !any) throw new Exception("Nicht gefunden");
            var arr = new JsonArray();
            foreach (var o in seen.Values.OrderBy(o => !(bool)o["dir"]).ThenBy(o => (string)o["name"], StringComparer.CurrentCultureIgnoreCase)) arr.Add(o);
            return arr;
        }

        /// <summary>Eine Datei aus dem Archiv in den Zwischenspeicher holen.</summary>
        public static string Extract(string file, string inner)
        {
            var fi = new FileInfo(file);
            string h = Convert.ToHexString(SHA1.HashData(Encoding.UTF8.GetBytes(file + "|" + fi.Length + "|" + fi.LastWriteTimeUtc.Ticks + "|" + inner))).Substring(0, 20);
            string dir = Path.Combine(Path.GetTempPath(), "RAIDPool", "Archivansicht");
            Directory.CreateDirectory(dir);
            string name = Path.GetFileName(inner);
            if (name.Length > 80) name = name.Substring(name.Length - 80);
            string outp = Path.Combine(dir, h + "_" + name);
            if (File.Exists(outp)) return outp;
            Cleanup(dir);
            using var a = ArchiveFactory.Open(file);
            var e = a.Entries.FirstOrDefault(x => !x.IsDirectory && (x.Key ?? "").Replace('\\', '/').Trim('/') == inner) ?? throw new Exception("Nicht gefunden");
            string tmp = outp + ".part";
            using (var s = e.OpenEntryStream())
            using (var o = File.Create(tmp)) s.CopyTo(o);
            File.Move(tmp, outp, true);
            return outp;
        }

        static void Cleanup(string dir)
        {
            try
            {
                foreach (var f in new DirectoryInfo(dir).EnumerateFiles())
                    if (f.LastAccessTimeUtc < DateTime.UtcNow.AddHours(-1) && f.LastWriteTimeUtc < DateTime.UtcNow.AddHours(-1)) try { f.Delete(); } catch { }
            }
            catch { }
        }
    }
}
