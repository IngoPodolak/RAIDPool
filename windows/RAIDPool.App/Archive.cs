using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Threading.Tasks;
using System.Windows.Forms;
using ICSharpCode.SharpZipLib.Zip;
using SharpCompress.Archives;
using SharpCompress.Archives.SevenZip;
using SharpCompress.Common;
using SharpCompress.Readers;

namespace RAIDPoolApp
{
    /// <summary>Packen und Entpacken ohne Zusatzprogramm: ZIP (auch mit Kennwort, AES-256), 7z, RAR, TAR, GZ, BZ2, XZ
    /// entpacken; ZIP packen. Für Dateien auf dem Server erledigt das der Server selbst – nichts geht übers Netz.</summary>
    public static class Archive
    {
        public static readonly string[] Exts = { ".zip", ".7z", ".rar", ".tar", ".gz", ".tgz", ".bz2", ".tbz2", ".xz", ".txz" };

        public static bool IsArchive(string name)
        {
            string n = name.ToLowerInvariant();
            return Exts.Any(e => n.EndsWith(e)) || n.EndsWith(".tar.gz") || n.EndsWith(".tar.bz2") || n.EndsWith(".tar.xz");
        }

        /// <summary>Name ohne Archiv-Endung(en), z. B. „Fotos.tar.gz“ → „Fotos“.</summary>
        public static string Stem(string file)
        {
            string n = Path.GetFileName(file);
            foreach (var e in new[] { ".tar.gz", ".tar.bz2", ".tar.xz", ".tgz", ".tbz2", ".txz", ".zip", ".7z", ".rar", ".tar", ".gz", ".bz2", ".xz" })
                if (n.EndsWith(e, StringComparison.OrdinalIgnoreCase)) return n.Substring(0, n.Length - e.Length);
            return Path.GetFileNameWithoutExtension(n);
        }

        static string Unique(string t)
        {
            string r = t;
            for (int i = 2; File.Exists(r) || Directory.Exists(r); i++)
                r = Path.Combine(Path.GetDirectoryName(t), Path.GetFileNameWithoutExtension(t) + $" ({i})" + Path.GetExtension(t));
            return r;
        }

        // ------------------------------------------------------------------ Packen
        /// <summary>Dateien/Ordner aus einem Ordner packen. ZIP immer; 7z über das in Windows 11 eingebaute „tar“, wenn vorhanden.</summary>
        public static (string file, int files) Create(string baseDir, IList<string> names, string name, string fmt, string password)
        {
            fmt = fmt == "7z" ? "7z" : "zip";
            if (!name.EndsWith("." + fmt, StringComparison.OrdinalIgnoreCase)) name += "." + fmt;
            string target = Unique(Path.Combine(baseDir, name));
            string tmp = target + ".raidpool-tmp";
            int count = 0;
            try
            {
                if (fmt == "7z")
                {
                    if (!string.IsNullOrEmpty(password)) throw new Exception("7z mit Kennwort geht auf diesem PC nicht – bitte ZIP wählen (wird mit AES-256 verschlüsselt).");
                    string tar = Path.Combine(Environment.SystemDirectory, "tar.exe");
                    if (!File.Exists(tar)) throw new Exception("7z packen kann dieses Windows nicht – bitte ZIP wählen.");
                    var psi = new ProcessStartInfo(tar) { WorkingDirectory = baseDir, UseShellExecute = false, CreateNoWindow = true, RedirectStandardError = true };
                    foreach (var a in new[] { "--format", "7zip", "-cf", tmp }) psi.ArgumentList.Add(a);
                    foreach (var n in names) psi.ArgumentList.Add(n);
                    using var p = Process.Start(psi);
                    string err = p.StandardError.ReadToEnd();
                    p.WaitForExit();
                    if (p.ExitCode != 0) throw new Exception("7z packen kann dieses Windows nicht – bitte ZIP wählen.");
                    count = names.Sum(n => Directory.Exists(Path.Combine(baseDir, n)) ? Directory.EnumerateFiles(Path.Combine(baseDir, n), "*", SearchOption.AllDirectories).Count() : 1);
                }
                else
                {
                    using var zs = new ZipOutputStream(File.Create(tmp));
                    zs.SetLevel(6);
                    zs.UseZip64 = UseZip64.Dynamic;
                    if (!string.IsNullOrEmpty(password)) zs.Password = password;
                    void Add(string full, string entryName)
                    {
                        var fi = new FileInfo(full);
                        var en = new ZipEntry(ZipEntry.CleanName(entryName)) { DateTime = fi.LastWriteTime, Size = fi.Length, IsUnicodeText = true };
                        if (!string.IsNullOrEmpty(password)) en.AESKeySize = 256;
                        zs.PutNextEntry(en);
                        using (var fs = new FileStream(full, FileMode.Open, FileAccess.Read, FileShare.ReadWrite)) fs.CopyTo(zs);
                        zs.CloseEntry();
                        count++;
                    }
                    foreach (var n in names)
                    {
                        string p = Path.Combine(baseDir, n);
                        if (File.Exists(p)) Add(p, n);
                        else if (Directory.Exists(p))
                        {
                            var opt = new EnumerationOptions { IgnoreInaccessible = true, RecurseSubdirectories = true, AttributesToSkip = FileAttributes.ReparsePoint };
                            bool any = false;
                            foreach (var f in Directory.EnumerateFiles(p, "*", opt)) { Add(f, Path.GetRelativePath(baseDir, f).Replace('\\', '/')); any = true; }
                            if (!any) { zs.PutNextEntry(new ZipEntry(ZipEntry.CleanName(n) + "/")); zs.CloseEntry(); }
                        }
                    }
                    zs.Finish();
                }
                File.Move(tmp, target);
                return (target, count);
            }
            catch { try { File.Delete(tmp); } catch { } throw; }
        }

        // ------------------------------------------------------------------ Entpacken
        public class Result { public bool Ok, NeedPassword, Wrong; public string Folder; public int Entries; }

        /// <summary>Entpacken in „dir“: mode "folder" = in einen Ordner mit dem Archivnamen, "here" = direkt hinein.
        /// Zuerst in einen versteckten Arbeitsordner – bei falschem Kennwort oder Fehler bleibt nichts Halbes liegen.</summary>
        public static Result Extract(string archive, string dir, string mode, string password)
        {
            string work = Path.Combine(dir, ".raidpool-entpacken-" + Guid.NewGuid().ToString("N").Substring(0, 8));
            Directory.CreateDirectory(work);
            try { File.SetAttributes(work, File.GetAttributes(work) | FileAttributes.Hidden); } catch { }
            try
            {
                var ro = new ReaderOptions { Password = string.IsNullOrEmpty(password) ? null : password, LookForHeader = true };
                var eo = new ExtractionOptions { ExtractFullPath = true, Overwrite = true, PreserveFileTime = true };
                string low = archive.ToLowerInvariant();
                if (low.EndsWith(".7z"))
                {
                    using var a = SevenZipArchive.Open(archive, ro);
                    if (string.IsNullOrEmpty(password) && a.Entries.Any(e => e.IsEncrypted)) return Fail(work, true, false);
                    using var r = a.ExtractAllEntries();
                    r.WriteAllToDirectory(work, eo);
                }
                else if (low.EndsWith(".zip") || low.EndsWith(".rar"))
                {   // mit wahlfreiem Zugriff: kommt auch mit ZIPs klar, die der Datenstrom-Leser nicht kann
                    // (nachgestellte Größenangaben, AES, mehrteilige RAR)
                    using var a = ArchiveFactory.Open(archive, ro);
                    if (string.IsNullOrEmpty(password) && a.Entries.Any(e => e.IsEncrypted)) return Fail(work, true, false);
                    foreach (var e in a.Entries.Where(e => !e.IsDirectory)) e.WriteToDirectory(work, eo);
                }
                else
                {
                    using var fs = File.OpenRead(archive);
                    using var r = ReaderFactory.Open(fs, ro);
                    while (r.MoveToNextEntry())
                    {
                        if (r.Entry.IsEncrypted && string.IsNullOrEmpty(password)) return Fail(work, true, false);
                        if (!r.Entry.IsDirectory) r.WriteEntryToDirectory(work, eo);
                    }
                }
                // Ergebnis an seinen Platz
                var top = new DirectoryInfo(work).GetFileSystemInfos();
                int n = Directory.EnumerateFiles(work, "*", SearchOption.AllDirectories).Count();
                string folder;
                if (mode == "here")
                {
                    foreach (var x in top)
                    {
                        string t = Path.Combine(dir, x.Name);
                        if (x is DirectoryInfo d) { if (Directory.Exists(t)) Merge(d.FullName, t); else d.MoveTo(t); }
                        else ((FileInfo)x).MoveTo(t, true);
                    }
                    folder = Path.GetFileName(dir.TrimEnd('\\'));
                }
                else if (top.Length == 1 && top[0] is DirectoryInfo only)
                {   // Archiv enthält schon genau einen Ordner → nicht doppelt verschachteln
                    string t = Unique(Path.Combine(dir, only.Name));
                    only.MoveTo(t);
                    folder = Path.GetFileName(t);
                }
                else
                {
                    string t = Unique(Path.Combine(dir, Stem(archive)));
                    Directory.CreateDirectory(t);
                    foreach (var x in top)
                    {
                        if (x is DirectoryInfo d) d.MoveTo(Path.Combine(t, x.Name));
                        else ((FileInfo)x).MoveTo(Path.Combine(t, x.Name));
                    }
                    folder = Path.GetFileName(t);
                }
                try { Directory.Delete(work, true); } catch { }
                return new Result { Ok = true, Folder = folder, Entries = n };
            }
            catch (Exception e) when (IsPasswordError(e))
            {
                return Fail(work, string.IsNullOrEmpty(password), !string.IsNullOrEmpty(password));
            }
            catch
            {
                try { Directory.Delete(work, true); } catch { }
                throw;
            }
        }

        static Result Fail(string work, bool need, bool wrong)
        {
            try { Directory.Delete(work, true); } catch { }
            return new Result { Ok = false, NeedPassword = true, Wrong = wrong };
        }

        static bool IsPasswordError(Exception e)
        {
            for (var x = e; x != null; x = x.InnerException)
            {
                if (x is System.Security.Cryptography.CryptographicException || x is SharpCompress.Common.CryptographicException) return true;
                string m = x.Message.ToLowerInvariant();
                if (m.Contains("password") || m.Contains("encrypt") || m.Contains("crc")) return true;
            }
            return false;
        }

        static void Merge(string src, string dst)
        {
            foreach (var f in Directory.GetFiles(src)) File.Move(f, Path.Combine(dst, Path.GetFileName(f)), true);
            foreach (var d in Directory.GetDirectories(src))
            {
                string t = Path.Combine(dst, Path.GetFileName(d));
                if (Directory.Exists(t)) Merge(d, t); else Directory.Move(d, t);
            }
        }

        // ------------------------------------------------------------------ Aus dem Windows-Explorer
        /// <summary>„Als ZIP packen“ aus dem Explorer-Rechtsklick (mehrere markierte Elemente kommen gesammelt an).
        /// Liegen sie auf einer RAIDPool-Freigabe, packt der Server – nichts wird übers Netz geschoben.</summary>
        public static async Task ZipFromExplorer(List<string> paths)
        {
            paths = paths.Where(p => File.Exists(p) || Directory.Exists(p)).Distinct(StringComparer.OrdinalIgnoreCase).ToList();
            if (paths.Count == 0) return;
            string dir = Path.GetDirectoryName(paths[0].TrimEnd('\\'));
            var names = paths.Select(p => Path.GetFileName(p.TrimEnd('\\'))).ToList();
            string name = paths.Count == 1 ? Stem(names[0]) : Path.GetFileName(dir.TrimEnd('\\'));
            if (string.IsNullOrEmpty(name)) name = "Archiv";
            AppMain.Tray?.Info("Wird gepackt …", paths.Count == 1 ? names[0] : $"{paths.Count} Elemente");
            try
            {
                var srv = await OnServer(dir);
                if (srv != null)
                {
                    var r = await AppMain.Api.Post("/api/fm/compress", new { root = srv.Value.root, path = srv.Value.path, names, name, format = "zip" });
                    AppMain.Tray?.Info("Gepackt (auf dem Server)", r?["name"]?.ToString());
                    return;
                }
                var (file, n) = await Task.Run(() => Create(dir, names, name, "zip", null));
                AppMain.Tray?.Info("Gepackt", $"{Path.GetFileName(file)} – {n} Datei(en)");
            }
            catch (Exception e) { AppMain.Tray?.Info("Packen fehlgeschlagen", e.Message, ToolTipIcon.Warning); }
        }

        /// <summary>„Hier entpacken“ / „Entpacken nach Ordner“ aus dem Explorer-Rechtsklick.</summary>
        public static async Task ExtractFromExplorer(string archive, string mode)
        {
            if (!File.Exists(archive)) return;
            string dir = Path.GetDirectoryName(archive);
            AppMain.Tray?.Info("Wird entpackt …", Path.GetFileName(archive));
            string pw = null;
            try
            {
                var srv = await OnServer(archive);
                for (int k = 0; k < 4; k++)
                {
                    bool need, wrong; string folder;
                    if (srv != null)
                    {
                        var r = await AppMain.Api.Post("/api/fm/extract", new { root = srv.Value.root, path = srv.Value.path, password = pw, mode });
                        need = r?["need_password"]?.GetValue<bool>() == true; wrong = r?["wrong"]?.GetValue<bool>() == true; folder = r?["folder"]?.ToString();
                    }
                    else
                    {
                        var r = await Task.Run(() => Extract(archive, dir, mode, pw));
                        need = r.NeedPassword; wrong = r.Wrong; folder = r.Folder;
                    }
                    if (!need)
                    {
                        AppMain.Tray?.Info("Entpackt" + (srv != null ? " (auf dem Server)" : ""), folder);
                        return;
                    }
                    pw = PasswordForm.Ask(Path.GetFileName(archive), wrong || pw != null);
                    if (pw == null) return;
                }
            }
            catch (Exception e) { AppMain.Tray?.Info("Entpacken fehlgeschlagen", e.Message, ToolTipIcon.Warning); }
        }

        /// <summary>Liegt der Pfad auf einer RAIDPool-Freigabe (\\SERVER\… oder verbundenes Laufwerk)?</summary>
        static async Task<(string root, string path)?> OnServer(string winPath)
        {
            if (!(winPath.StartsWith(@"\\") || (winPath.Length > 1 && winPath[1] == ':' && Net.UncOf(winPath.Substring(0, 2)).Length > 0))) return null;
            try { return await Explorer.ToPool(winPath); } catch { return null; }
        }
    }
}
