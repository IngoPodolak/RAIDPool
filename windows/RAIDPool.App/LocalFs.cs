using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.Web.WebView2.Core;

namespace RAIDPoolApp
{
    /// <summary>Explorer-Ersatz: lokale Laufwerke, bekannte Ordner, OneDrive und Google Drive erscheinen im
    /// RAIDPool-Dateimanager als eigene Orte („local:…“). Die Oberfläche spricht dieselbe Schnittstelle wie mit
    /// dem Server; Anfragen für lokale Orte beantwortet die App selbst, alles andere geht an den Server.
    /// Kopieren/Verschieben/Löschen nutzt die Windows-Dateioperationen (mit Windows-Fortschrittsfenster, Papierkorb).</summary>
    public class LocalFs
    {
        readonly CoreWebView2Environment env;
        readonly Func<IntPtr> owner;
        readonly Action<string> js;

        public LocalFs(CoreWebView2Environment env, Func<IntPtr> owner, Action<string> runScript)
        {
            this.env = env; this.owner = owner; js = runScript;
        }

        // ------------------------------------------------------------------ Orte
        public class Root { public string Id, Name, Kind, Icon, Path; public long? Free, Total; }

        static string Known(Environment.SpecialFolder f) => Environment.GetFolderPath(f);

        public static List<Root> Roots()
        {
            var r = new List<Root>();
            string home = Known(Environment.SpecialFolder.UserProfile);
            void Add(string id, string name, string kind, string icon, string path)
            {
                if (!string.IsNullOrEmpty(path) && Directory.Exists(path) && !r.Any(x => string.Equals(x.Path, path, StringComparison.OrdinalIgnoreCase)))
                    r.Add(new Root { Id = "local:" + id, Name = name, Kind = kind, Icon = icon, Path = path });
            }
            Add("desktop", "Desktop", "local", "folder", Known(Environment.SpecialFolder.DesktopDirectory));
            Add("downloads", "Downloads", "local", "folder", KnownFolders.Downloads);
            Add("documents", "Dokumente", "local", "folder", Known(Environment.SpecialFolder.MyDocuments));
            Add("pictures", "Bilder", "local", "folder", Known(Environment.SpecialFolder.MyPictures));
            Add("music", "Musik", "local", "folder", Known(Environment.SpecialFolder.MyMusic));
            Add("videos", "Videos", "local", "folder", Known(Environment.SpecialFolder.MyVideos));
            Add("home", Environment.UserName, "local", "folder", home);
            Add("offline", Offline.Cf ? "RAIDPool auf diesem PC" : "RAIDPool offline", "local", "folder", Offline.BaseDir);
            // Cloud: OneDrive (Umgebungsvariable) und Google Drive für Desktop (eigenes Laufwerk oder Ordner)
            // Privat und Geschäftlich unterscheiden – benannt wie im Explorer („OneDrive – Privat“, „OneDrive – Firma“)
            foreach (var (id, name, icon, p) in OneDrives())
                Add(id, name, "cloud", icon, p);
            {
                var p = Environment.GetEnvironmentVariable("OneDrive");
                if (!string.IsNullOrEmpty(p)) Add("onedrive", "OneDrive", "cloud", "onedrive", p);
            }
            foreach (var d in DriveInfo.GetDrives())
            {
                try
                {
                    if (!d.IsReady) continue;
                    string label = d.VolumeLabel ?? "";
                    if (label.IndexOf("Google Drive", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        var my = new[] { "Meine Ablage", "My Drive" }.Select(x => Path.Combine(d.RootDirectory.FullName, x)).FirstOrDefault(Directory.Exists);
                        Add("gdrive", "Google Drive", "cloud", "gdrive", my ?? d.RootDirectory.FullName);
                    }
                }
                catch { }
            }
            Add("gdrive", "Google Drive", "cloud", "gdrive", Path.Combine(home, "Google Drive"));
            foreach (var d in DriveInfo.GetDrives())
            {
                try
                {
                    if (d.DriveType == DriveType.Network || d.DriveType == DriveType.CDRom && !d.IsReady) continue;
                    if (!d.IsReady) continue;
                    string letter = d.Name.Substring(0, 1);
                    string label = string.IsNullOrEmpty(d.VolumeLabel) ? (d.DriveType == DriveType.Removable ? "USB-Laufwerk" : "Lokaler Datenträger") : d.VolumeLabel;
                    if (label.IndexOf("Google Drive", StringComparison.OrdinalIgnoreCase) >= 0) continue;
                    r.Add(new Root
                    {
                        Id = "local:" + letter, Name = $"{label} ({letter}:)", Kind = "local", Icon = d.DriveType == DriveType.Removable ? "usb" : "disk",
                        Path = d.RootDirectory.FullName, Free = d.AvailableFreeSpace, Total = d.TotalSize
                    });
                }
                catch { }
            }
            return r;
        }

        static (Root root, string full, string rel) Resolve(string rootId, string rel, bool mustExist = true)
        {
            var root = Roots().FirstOrDefault(x => x.Id == rootId) ?? throw new Exception("Ort nicht gefunden");
            rel = (rel ?? "").Replace('\\', '/').Trim('/');
            if (rel.Split('/').Contains("..")) throw new Exception("Ungültiger Pfad");
            string full = rel.Length == 0 ? root.Path : Path.Combine(root.Path, rel.Replace('/', '\\'));
            full = Path.GetFullPath(full);
            if (!full.StartsWith(Path.GetFullPath(root.Path).TrimEnd('\\'), StringComparison.OrdinalIgnoreCase)) throw new Exception("Ungültiger Pfad");
            if (mustExist && !File.Exists(full) && !Directory.Exists(full)) throw new Exception("Nicht gefunden");
            return (root, full, rel);
        }

        /// <summary>Lokaler Windows-Pfad → (Ort, Pfad) für „Öffnen mit RAIDPool“ / Win+E.</summary>
        static IEnumerable<(string id, string name, string icon, string path)> OneDrives()
        {
            var list = new List<(string, string, string, string)>();
            try
            {
                using var acc = Microsoft.Win32.Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\OneDrive\Accounts");
                foreach (var n in acc?.GetSubKeyNames() ?? Array.Empty<string>())
                {
                    using var k = acc.OpenSubKey(n);
                    string folder = k?.GetValue("UserFolder")?.ToString();
                    if (string.IsNullOrEmpty(folder) || !Directory.Exists(folder)) continue;
                    bool biz = n.StartsWith("Business", StringComparison.OrdinalIgnoreCase);
                    string org = k?.GetValue("DisplayName")?.ToString();
                    list.Add(("onedrive-" + n.ToLowerInvariant(), biz ? "OneDrive – " + (string.IsNullOrWhiteSpace(org) ? "Geschäftlich" : org) : "OneDrive – Privat",
                              biz ? "onedrive-biz" : "onedrive", folder));
                }
            }
            catch { }
            if (list.Count == 0)
            {
                var c = Environment.GetEnvironmentVariable("OneDriveConsumer"); var b = Environment.GetEnvironmentVariable("OneDriveCommercial");
                if (!string.IsNullOrEmpty(c)) list.Add(("onedriveconsumer", "OneDrive – Privat", "onedrive", c));
                if (!string.IsNullOrEmpty(b)) list.Add(("onedrivecommercial", "OneDrive – Geschäftlich", "onedrive-biz", b));
            }
            // Privat zuerst, dann Geschäftlich
            return list.OrderBy(x => x.Item3 == "onedrive-biz" ? 1 : 0);
        }

        public static string WinPathOf(string rootId, string rel)
        {
            try { return Resolve(rootId, rel).full; } catch { return null; }
        }

        public static (string root, string path)? FromWindowsPath(string p)
        {
            try
            {
                p = Path.GetFullPath(p).TrimEnd('\\');
                var best = Roots().Where(r => p.StartsWith(r.Path.TrimEnd('\\'), StringComparison.OrdinalIgnoreCase))
                                  .OrderByDescending(r => r.Kind == "local" && r.Icon != "folder" ? 0 : r.Path.Length).FirstOrDefault();
                best = Roots().Where(r => p.Equals(r.Path.TrimEnd('\\'), StringComparison.OrdinalIgnoreCase) || p.StartsWith(r.Path.TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase))
                              .OrderByDescending(r => r.Path.Length).FirstOrDefault() ?? best;
                if (best == null) return null;
                return (best.Id, p.Substring(best.Path.TrimEnd('\\').Length).Trim('\\').Replace('\\', '/'));
            }
            catch { return null; }
        }

        // ------------------------------------------------------------------ Hilfen
        static readonly HashSet<string> IMG = new HashSet<string> { ".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif", ".cr2", ".cr3", ".nef", ".arw", ".dng", ".raf", ".orf", ".rw2" };
        static readonly HashSet<string> VID = new HashSet<string> { ".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".wmv", ".flv", ".mpg", ".mpeg", ".m2ts", ".mts", ".ts", ".3gp", ".vob", ".ogv", ".divx", ".asf", ".m2v" };
        static readonly HashSet<string> AUD = new HashSet<string> { ".mp3", ".m4a", ".aac", ".flac", ".wav", ".ogg", ".opus", ".wma" };

        public static string KindOf(string name, bool dir)
        {
            if (dir) return "folder";
            string e = Path.GetExtension(name).ToLowerInvariant();
            if (IMG.Contains(e)) return "image";
            if (VID.Contains(e)) return "video";
            if (AUD.Contains(e)) return "audio";
            if (e == ".pdf") return "pdf";
            if (new[] { ".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz" }.Contains(e)) return "archive";
            if (new[] { ".doc", ".docx", ".odt", ".txt", ".md", ".rtf", ".xls", ".xlsx", ".ods", ".csv", ".ppt", ".pptx" }.Contains(e)) return "doc";
            if (new[] { ".bin", ".exe", ".msi", ".sh", ".py", ".js", ".json", ".yaml", ".yml", ".iso", ".img", ".bat", ".ps1", ".cmd" }.Contains(e)) return "code";
            return "file";
        }

        static long Unix(DateTime t) => new DateTimeOffset(t.ToUniversalTime()).ToUnixTimeSeconds();

        static string CloudState(FileAttributes a)
        {
            const int RECALL_ON_DATA_ACCESS = 0x400000, PINNED = 0x80000, UNPINNED = 0x100000, OFFLINE = 0x1000;
            int v = (int)a;
            if ((v & PINNED) != 0) return "pinned";
            if ((v & RECALL_ON_DATA_ACCESS) != 0 || (v & OFFLINE) != 0 || (v & UNPINNED) != 0) return "online";
            return null;
        }

        static JsonObject Entry(FileSystemInfo f, Root root)
        {
            bool dir = f is DirectoryInfo;
            var o = new JsonObject
            {
                ["name"] = f.Name, ["dir"] = dir, ["size"] = dir ? null : (JsonNode)((FileInfo)f).Length,
                ["mtime"] = Unix(f.LastWriteTime), ["ctime"] = Unix(f.CreationTime), ["atime"] = Unix(f.LastAccessTime),
                ["kind"] = KindOf(f.Name, dir), ["hidden"] = (f.Attributes & (FileAttributes.Hidden | FileAttributes.System)) != 0
            };
            if (root.Kind == "cloud") { var c = CloudState(f.Attributes); o["cloud"] = c ?? "local"; o["cloudProv"] = root.Icon == "gdrive" ? "drive" : "onedrive"; if (root.Icon == "onedrive-biz") o["cloudBiz"] = true; }
            return o;
        }

        static readonly EnumerationOptions EnumOpt = new EnumerationOptions { IgnoreInaccessible = true, AttributesToSkip = 0, RecurseSubdirectories = false, ReturnSpecialDirectories = false };

        // ------------------------------------------------------------------ Anfragen abfangen
        public static bool IsLocal(string root) => root != null && root.StartsWith("local:");

        static Dictionary<string, string> Query(Uri u)
        {
            var d = new Dictionary<string, string>();
            foreach (var part in u.Query.TrimStart('?').Split('&', StringSplitOptions.RemoveEmptyEntries))
            {
                var kv = part.Split('=', 2);
                d[Uri.UnescapeDataString(kv[0].Replace('+', ' '))] = kv.Length > 1 ? Uri.UnescapeDataString(kv[1].Replace('+', ' ')) : "";
            }
            return d;
        }

        public const string OfflineHost = "raidpool.offline";

        public void OnRequest(object sender, CoreWebView2WebResourceRequestedEventArgs e)
        {
            if (Uri.TryCreate(e.Request.Uri, UriKind.Absolute, out var u)) Answer(e, u);
        }

        /// <summary>u ist die Adresse aus Sicht des Dateimanagers. In der Startseite liegt er unter /pc/, dort ist es nicht die der Anfrage.</summary>
        public async void Answer(CoreWebView2WebResourceRequestedEventArgs e, Uri u)
        {
            string p = u.AbsolutePath;
            if (p == "/api/fm/shellicon")
            {   // Windows-Optik: Datei- und Ordnersymbole direkt aus Windows (wie im Explorer)
                var qq = Query(u);
                qq.TryGetValue("ext", out var ext); qq.TryGetValue("size", out var sz); qq.TryGetValue("root", out var rid);
                int n = int.TryParse(sz, out var nn) ? nn : 16;
                byte[] png;
                if (!string.IsNullOrEmpty(rid))
                {   // Ort auf diesem PC (Desktop, Downloads, Laufwerke …): das Symbol, das Windows dafür zeigt
                    var rt = Roots().FirstOrDefault(x => x.Id == rid);
                    png = rt == null ? null : ShellIcons.PngForPath(rt.Path, n);
                }
                else png = ShellIcons.Png(ext ?? "", n);
                e.Response = png == null ? Json(404, new JsonObject()) :
                    env.CreateWebResourceResponse(new MemoryStream(png), 200, "OK", "Content-Type: image/png\r\nCache-Control: max-age=86400");
                return;
            }
            if (u.Host == OfflineHost && !p.StartsWith("/api/"))
            {   // Oberfläche aus der App: Dateien selbst ausliefern (gleicher Weg wie die Anfragen – zuverlässig)
                e.Response = Static(p);
                return;
            }
            if (u.Host == OfflineHost && p.StartsWith("/api/") && (!p.StartsWith("/api/fm/") || !TouchesLocal(e.Request, u)))
            {   // Oberfläche aus der App: Server-Anfragen durchreichen, wenn er erreichbar ist – sonst ruhig ablehnen
                var dd = e.GetDeferral();
                try { e.Response = await OfflineProxy(e.Request, u); }
                catch { e.Response = Json(503, new JsonObject { ["error"] = "Server nicht erreichbar" }); }
                finally { dd.Complete(); }
                return;
            }
            if (!p.StartsWith("/api/fm/")) return;
            string ep = p.Substring(8);
            var q = Query(u);
            string method = e.Request.Method.ToUpperInvariant();
            q.TryGetValue("root", out var root);
            if (method == "GET" && ep == "list" && !IsLocal(root) && Offline.AnyUnder(root, q.TryGetValue("path", out var lpth) ? lpth.Trim('/') : ""))
            {   // Server-Liste um „auf diesem PC offline verfügbar“ ergänzen
                var d0 = e.GetDeferral();
                try
                {
                    var j = await AppMain.Api.Get(u.PathAndQuery);
                    Offline.Annotate(j);
                    e.Response = Json(200, j);
                }
                catch { /* dann normal vom Server */ }
                finally { d0.Complete(); }
                return;
            }
            if (method == "GET" && ep != "roots" && !IsLocal(root)) return;          // Server erledigt das
            if (method == "PUT" && !IsLocal(root))
            {
                if (u.Host != OfflineHost) return;
                var dp = e.GetDeferral();
                try { e.Response = await OfflineProxy(e.Request, u); } catch { e.Response = Json(503, new JsonObject { ["error"] = "Server nicht erreichbar" }); } finally { dp.Complete(); }
                return;
            }
            CoreWebView2Deferral def = e.GetDeferral();
            try
            {
                string body = null;
                byte[] raw = null;
                if (method == "POST")
                {
                    var ms = new MemoryStream();
                    if (e.Request.Content != null) await e.Request.Content.CopyToAsync(ms);
                    raw = ms.ToArray();
                    body = Encoding.UTF8.GetString(raw);
                    if (!PostTouchesLocal(ep, body))
                    {   // reine Server-Anfrage: unverändert durchreichen
                        string ct = e.Request.Headers.Contains("Content-Type") ? e.Request.Headers.GetHeader("Content-Type") : "application/json";
                        var (code, type, data) = await AppMain.Api.Send("POST", u.PathAndQuery, raw, ct);
                        e.Response = env.CreateWebResourceResponse(new MemoryStream(data), code, code < 400 ? "OK" : "Error", "Content-Type: " + type + "\r\nCache-Control: no-store");
                        return;
                    }
                }
                e.Response = await Handle(method, ep, q, body, e.Request, u);
            }
            catch (Exception ex)
            {
                e.Response = Json(400, new JsonObject { ["error"] = ex.Message });
            }
            finally { def.Complete(); }
        }

        /// <summary>Gehört eine fm-Anfrage zu einem Ort auf diesem PC (oder ist es die Ortsliste)?</summary>
        CoreWebView2WebResourceResponse Static(string p)
        {
            string webDir = Path.Combine(AppContext.BaseDirectory, "web");
            string rel = Uri.UnescapeDataString(p).TrimStart('/').Replace('/', '\\');
            if (rel.Length == 0) rel = "index.html";
            string full = Path.GetFullPath(Path.Combine(webDir, rel));
            if (!full.StartsWith(webDir, StringComparison.OrdinalIgnoreCase) || !File.Exists(full))
                return env.CreateWebResourceResponse(new MemoryStream(Encoding.UTF8.GetBytes("nicht gefunden")), 404, "Not Found", "Content-Type: text/plain; charset=utf-8");
            string ct = Path.GetExtension(full).ToLowerInvariant() switch
            {
                ".html" => "text/html; charset=utf-8", ".js" => "text/javascript; charset=utf-8", ".css" => "text/css; charset=utf-8",
                ".svg" => "image/svg+xml", ".png" => "image/png", ".json" => "application/json", ".woff2" => "font/woff2", ".ico" => "image/x-icon",
                _ => Mime(full)
            };
            return env.CreateWebResourceResponse(new MemoryStream(File.ReadAllBytes(full)), 200, "OK", "Content-Type: " + ct + "\r\nCache-Control: no-cache");
        }

        static bool TouchesLocal(CoreWebView2WebResourceRequest r, Uri u)
        {
            string ep = u.AbsolutePath.Length > 8 ? u.AbsolutePath.Substring(8) : "";
            if (ep == "roots") return true;
            if (ep.StartsWith("localtrash")) return true;
            var q = Query(u);
            if (q.TryGetValue("root", out var root) && IsLocal(root)) return true;
            return r.Method.ToUpperInvariant() != "GET";   // POST/PUT: entscheidet der normale Weg (der reicht Server-Anfragen selbst weiter)
        }

        static readonly string RootsCache = Path.Combine(AppSettings.Dir, "server-roots.json");

        async Task<CoreWebView2WebResourceResponse> OfflineProxy(CoreWebView2WebResourceRequest r, Uri u)
        {
            string ep = u.AbsolutePath.Substring(5);
            if (AppMain.Api.Online && AppMain.Settings.Paired)
            {
                byte[] body = null;
                if (r.Content != null) { var ms = new MemoryStream(); await r.Content.CopyToAsync(ms); body = ms.ToArray(); }
                string ct = r.Headers.Contains("Content-Type") ? r.Headers.GetHeader("Content-Type") : null;
                string range = r.Headers.Contains("Range") ? r.Headers.GetHeader("Range") : null;
                var (code, headers, stream) = await AppMain.Api.Stream(r.Method, u.PathAndQuery, body, ct, range);
                return env.CreateWebResourceResponse(stream, code, code < 400 ? "OK" : "Error", headers);
            }
            // ohne Server: Server-Orte zeigen, was offline verfügbar auf diesem PC liegt (wie OneDrive ohne Netz)
            if (ep.StartsWith("fm/") && r.Method.ToUpperInvariant() == "GET")
            {
                var q = Query(u);
                string sep = ep.Substring(3);
                if (q.TryGetValue("root", out var sroot) && !IsLocal(sroot) && new[] { "list", "tree", "info", "raw", "thumb", "read", "media", "search" }.Contains(sep))
                {
                    q.TryGetValue("path", out var spath);
                    string lp = null; try { lp = Offline.LocalOf(sroot, spath ?? ""); } catch { }
                    if (lp != null && (Directory.Exists(lp) || File.Exists(lp)))
                    {
                        var q2 = new Dictionary<string, string>(q);
                        q2["root"] = "local:offline";
                        string relp = Path.GetRelativePath(Offline.BaseDir, lp);
                        q2["path"] = relp == "." ? "" : relp.Replace('\\', '/');
                        var res = await Handle("GET", sep, q2, null, r, u);
                        return res;
                    }
                    if (sep == "list") return Json(200, new JsonObject { ["root"] = sroot, ["path"] = spath ?? "", ["items"] = new JsonArray(), ["writable"] = false, ["offline"] = true });
                }
            }
            // ohne Server: was die Oberfläche zum Starten braucht, mit leeren Antworten
            JsonNode stub = ep switch
            {
                "me" => new JsonObject { ["admin"] = false, ["terminal"] = false, ["offline"] = true },
                "cloud/status" => new JsonObject { ["accounts"] = new JsonArray(), ["tasks"] = new JsonArray(), ["mirrors"] = new JsonArray() },
                "fm/jobs" => new JsonObject { ["jobs"] = new JsonArray() },
                "fm/playlists" => new JsonObject { ["playlists"] = new JsonArray() },
                _ => null
            };
            return stub != null ? Json(200, stub) : Json(503, new JsonObject { ["error"] = "Keine Verbindung zum Server – nur Orte auf diesem PC sind verfügbar." });
        }

        static bool PostTouchesLocal(string ep, string body)
        {
            if (ep.StartsWith("localtrash")) return true;
            try
            {
                var b = JsonNode.Parse(string.IsNullOrEmpty(body) ? "{}" : body);
                if (IsLocal(b?["root"]?.ToString()) || IsLocal(b?["dest_root"]?.ToString())) return true;
                if (ep == "transfer")
                    return IsLocal(b?["dest"]?["root"]?.ToString()) || (b?["items"]?.AsArray() ?? new JsonArray()).Any(i => IsLocal(i?["root"]?.ToString()));
            }
            catch { }
            return false;
        }

        CoreWebView2WebResourceResponse Json(int code, JsonNode data)
        {
            var bytes = Encoding.UTF8.GetBytes(data?.ToJsonString() ?? "null");
            return env.CreateWebResourceResponse(new MemoryStream(bytes), code, code == 200 ? "OK" : "Error",
                "Content-Type: application/json; charset=utf-8\r\nCache-Control: no-store");
        }

        async Task<CoreWebView2WebResourceResponse> Handle(string method, string ep, Dictionary<string, string> q, string body, CoreWebView2WebResourceRequest req, Uri u)
        {
            string G(string k) => q.TryGetValue(k, out var v) ? v : "";
            if (ep.StartsWith("localtrash"))
            {   // Windows-Papierkorb dieses PCs
                var tb = JsonNode.Parse(string.IsNullOrEmpty(body) ? "{}" : body) ?? new JsonObject();
                var ids = (tb["ids"] as JsonArray ?? new JsonArray()).Select(x => x?.ToString()).Where(x => x != null).ToList();
                try
                {
                    if (ep == "localtrash") return Json(200, await Task.Run(RecycleBin.List));
                    if (ep == "localtrash/restore") return Json(200, new JsonObject { ["ok"] = true, ["restored"] = await Task.Run(() => RecycleBin.Restore(ids)) });
                    if (ep == "localtrash/purge")
                    {
                        if (tb["all"]?.GetValue<bool>() == true) { await Task.Run(RecycleBin.Empty); return Json(200, new JsonObject { ["ok"] = true }); }
                        return Json(200, new JsonObject { ["ok"] = true, ["deleted"] = await Task.Run(() => RecycleBin.Purge(ids)) });
                    }
                }
                catch (Exception e) { return Json(400, new JsonObject { ["error"] = e.Message }); }
            }
            if (method == "GET")
            {
                switch (ep)
                {
                    case "roots":
                        {
                            JsonNode srv;
                            try
                            {
                                if ((!AppMain.Api.Online || !AppMain.Settings.Paired) && u.Host == OfflineHost) throw new Exception("offline");
                                srv = await AppMain.Api.Get(u.PathAndQuery);
                                try { File.WriteAllText(RootsCache, srv["roots"]?.ToJsonString() ?? "[]"); } catch { }
                            }
                            catch
                            {   // ohne Server: zuletzt bekannte Server-Orte ausgegraut zeigen
                                var cached = new JsonArray();
                                try
                                {
                                    foreach (var x in JsonNode.Parse(File.ReadAllText(RootsCache))?.AsArray() ?? new JsonArray())
                                    {
                                        var c = x.DeepClone().AsObject(); c["mounted"] = true; c["offline"] = true; c["writable"] = false; c["free"] = null; c["total"] = null; cached.Add(c);
                                    }
                                }
                                catch { }
                                srv = new JsonObject { ["roots"] = cached, ["offline"] = true };
                            }
                            var arr = new JsonArray();
                            // „RAIDPool offline“ zeigt dieselben Dateien wie die Server-Orte – nur, wenn der Server fehlt
                            foreach (var r in Roots().Where(x => x.Id != "local:offline"))   // offline Verfügbares erscheint direkt in den Server-Orten
                                arr.Add(new JsonObject
                                {
                                    ["id"] = r.Id, ["name"] = r.Name, ["kind"] = r.Icon == "onedrive-biz" ? "onedrive" : r.Icon, ["biz"] = r.Icon == "onedrive-biz", ["cloud"] = r.Kind == "cloud", ["mounted"] = true,
                                    ["free"] = r.Free, ["total"] = r.Total, ["writable"] = true, ["local"] = true
                                });
                            foreach (var x in srv?["roots"]?.AsArray() ?? new JsonArray()) arr.Add(x?.DeepClone());
                            srv["roots"] = arr;
                            return Json(200, srv);
                        }
                    case "list": return Json(200, await Task.Run(() => List(G("root"), G("path"), G("hidden") == "1")));
                    case "tree": return Json(200, await Task.Run(() => Tree(G("root"), G("path"))));
                    case "info": return Json(200, await Task.Run(() => Info(G("root"), G("path"))));
                    case "search": return Json(200, await Task.Run(() => Search(G("root"), G("path"), G("q"))));
                    case "meta": return Json(200, new JsonObject { ["items"] = new JsonObject(), ["pending"] = 0 });
                    case "media": return Json(200, await Task.Run(() => Media(G("root"), G("path"), G("recursive") == "1", G("kinds"))));
                    case "probe": return Json(200, new JsonObject { ["mode"] = "direct", ["hw"] = false });
                    case "read": return Json(200, await Task.Run(() => Read(G("root"), G("path"))));
                    case "unc": return Json(200, new JsonObject { ["unc"] = Resolve(G("root"), G("path"), false).full });
                    case "history": return Json(200, new JsonObject { ["items"] = new JsonArray() });
                    case "raw": return Raw(G("root"), G("path"), G("dl") == "1", req.Headers.Contains("Range") ? req.Headers.GetHeader("Range") : null);
                    case "thumb": return await Thumb(G("root"), G("path"), int.TryParse(G("size"), out var sz) ? sz : 320);
                    default: return Json(400, new JsonObject { ["error"] = "Für Ordner auf diesem PC nicht verfügbar" });
                }
            }
            if (method == "PUT" && ep == "upload")
            {
                var (_, full, _) = Resolve(G("root"), G("path"));
                return Json(200, await Upload(full, G("name"), long.Parse(G("offset")), long.Parse(G("total")), req.Content));
            }
            if (method != "POST") return Json(405, new JsonObject { ["error"] = "Nicht erlaubt" });
            var b = JsonNode.Parse(string.IsNullOrEmpty(body) ? "{}" : body) ?? new JsonObject();
            string broot = b["root"]?.ToString();
            if (ep == "transfer") return Json(200, await Transfer(b));
            switch (ep)
            {
                case "mkdir":
                    {
                        var (_, full, _) = Resolve(broot, b["path"]?.ToString());
                        string name = Clean(b["name"]?.ToString());
                        Directory.CreateDirectory(Path.Combine(full, name));
                        return Json(200, new JsonObject { ["ok"] = true, ["name"] = name });
                    }
                case "newfile":
                    {
                        var (_, full, _) = Resolve(broot, b["path"]?.ToString());
                        string name = Clean(b["name"]?.ToString());
                        string t = Path.Combine(full, name);
                        if (File.Exists(t) || Directory.Exists(t)) throw new Exception("Gibt es schon");
                        File.WriteAllBytes(t, Array.Empty<byte>());
                        return Json(200, new JsonObject { ["ok"] = true, ["name"] = name });
                    }
                case "rename":
                    {
                        var (_, full, _) = Resolve(broot, b["path"]?.ToString());
                        string t = Path.Combine(Path.GetDirectoryName(full), Clean(b["name"]?.ToString()));
                        if (Directory.Exists(full)) Directory.Move(full, t); else File.Move(full, t);
                        return Json(200, new JsonObject { ["ok"] = true });
                    }
                case "delete":
                    {
                        var paths = (b["paths"]?.AsArray() ?? new JsonArray()).Select(x => Resolve(broot, x?.ToString()).full).ToList();
                        bool perm = b["permanent"]?.GetValue<bool>() ?? false;
                        await ShellOp(FO_DELETE, paths, null, (ushort)(perm ? 0 : FOF_ALLOWUNDO));
                        return Json(200, new JsonObject { ["ok"] = true, ["deleted"] = paths.Count, ["permanent"] = perm });
                    }
                case "write": return Json(200, await Task.Run(() => Write(b)));
                case "compress": return Json(200, await Task.Run(() => Compress(b)));
                case "extract": return Json(200, await Task.Run(() => Extract(b)));
                case "peek": return Json(200, await Task.Run(() => Peek(b)));
                default: return Json(400, new JsonObject { ["error"] = "Für Ordner auf diesem PC nicht verfügbar" });
            }
        }

        static string Clean(string n)
        {
            n = (n ?? "").Trim();
            if (n.Length == 0 || n == "." || n == ".." || n.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0) throw new Exception("Ungültiger Name");
            return n;
        }

        // ------------------------------------------------------------------ Lesen
        static (string file, string inner)? ArchOf(string root, string path)
        {
            var r = Roots().FirstOrDefault(x => x.Id == root);
            if (r == null) return null;
            var (_, full, _) = Resolve(root, path, false);
            if (File.Exists(full) || Directory.Exists(full)) return null;
            return LocalArch.Split(r.Path, (path ?? "").Replace('\\', '/').Trim('/'));
        }

        JsonObject List(string root, string path, bool hidden)
        {
            var arch = ArchOf(root, path);
            if (arch != null)
                return new JsonObject { ["root"] = root, ["path"] = (path ?? "").Trim('/'), ["items"] = LocalArch.List(arch.Value.file, arch.Value.inner, KindOf), ["writable"] = false, ["archive"] = true };
            var (r, full, rel) = Resolve(root, path);
            var di = new DirectoryInfo(full);
            var items = new JsonArray();
            foreach (var f in di.EnumerateFileSystemInfos("*", EnumOpt))
            {
                try
                {
                    if (!hidden && (f.Attributes & (FileAttributes.Hidden | FileAttributes.System)) != 0) continue;
                    items.Add(Entry(f, r));
                }
                catch { }
            }
            return new JsonObject { ["root"] = root, ["path"] = rel, ["items"] = items, ["writable"] = true };
        }

        JsonObject Tree(string root, string path)
        {
            var (_, full, rel) = Resolve(root, path);
            var dirs = new JsonArray();
            foreach (var d in new DirectoryInfo(full).EnumerateDirectories("*", EnumOpt).Where(d => (d.Attributes & (FileAttributes.Hidden | FileAttributes.System)) == 0).OrderBy(d => d.Name, StringComparer.CurrentCultureIgnoreCase))
                dirs.Add(new JsonObject { ["name"] = d.Name, ["path"] = rel.Length > 0 ? rel + "/" + d.Name : d.Name });
            return new JsonObject { ["root"] = root, ["path"] = rel, ["dirs"] = dirs };
        }

        JsonObject Info(string root, string path)
        {
            var (r, full, rel) = Resolve(root, path);
            bool dir = Directory.Exists(full);
            FileSystemInfo fi = dir ? new DirectoryInfo(full) : new FileInfo(full);
            string name = rel.Length == 0 ? r.Name : fi.Name;
            var o = new JsonObject
            {
                ["root"] = root, ["path"] = rel, ["name"] = name, ["dir"] = dir, ["kind"] = KindOf(name, dir),
                ["mtime"] = Unix(fi.LastWriteTime), ["ctime"] = Unix(fi.CreationTime), ["atime"] = Unix(fi.LastAccessTime), ["writable"] = true,
                ["disks"] = new JsonArray(full.Substring(0, 2))
            };
            if (dir)
            {   // Inhalt zählen – höchstens 1,5 s, sonst Teilergebnis
                long size = 0; int files = 0, dirs = 0; bool partial = false;
                var sw = Stopwatch.StartNew();
                var opt = new EnumerationOptions { IgnoreInaccessible = true, RecurseSubdirectories = true, AttributesToSkip = FileAttributes.ReparsePoint };
                try
                {
                    foreach (var f in new DirectoryInfo(full).EnumerateFileSystemInfos("*", opt))
                    {
                        if (f is FileInfo ff) { files++; if (r.Kind != "cloud" || CloudState(ff.Attributes) == null) size += ff.Length; else size += ff.Length; }
                        else dirs++;
                        if (sw.ElapsedMilliseconds > 1500) { partial = true; break; }
                    }
                }
                catch { partial = true; }
                o["size"] = size; o["files"] = files; o["dirs"] = dirs; o["partial"] = partial;
            }
            else o["size"] = ((FileInfo)fi).Length;
            if (r.Total != null && rel.Length == 0) { o["free"] = r.Free; o["total"] = r.Total; }
            if (r.Kind == "cloud") o["cloud"] = CloudState(fi.Attributes) ?? "local";
            return o;
        }

        JsonObject Search(string root, string path, string q)
        {
            var (r, full, rel) = Resolve(root, path);
            var words = (q ?? "").Split(' ', StringSplitOptions.RemoveEmptyEntries).Select(w => w.ToLowerInvariant()).Take(6).ToArray();
            var res = new JsonArray();
            if (words.Length == 0) return new JsonObject { ["results"] = res };
            var sw = Stopwatch.StartNew();
            bool partial = false;
            var opt = new EnumerationOptions { IgnoreInaccessible = true, RecurseSubdirectories = true, AttributesToSkip = FileAttributes.Hidden | FileAttributes.System | FileAttributes.ReparsePoint };
            foreach (var f in new DirectoryInfo(full).EnumerateFileSystemInfos("*", opt))
            {
                if (sw.ElapsedMilliseconds > 6000 || res.Count >= 500) { partial = true; break; }
                string n = f.Name.ToLowerInvariant();
                if (!words.All(w => n.Contains(w))) continue;
                string rp = f.FullName.Substring(r.Path.TrimEnd('\\').Length).Trim('\\').Replace('\\', '/');
                var o = Entry(f, r); o["path"] = rp;
                res.Add(o);
            }
            return new JsonObject { ["results"] = res, ["source"] = "live", ["partial"] = partial };
        }

        JsonObject Media(string root, string path, bool recursive, string kinds)
        {
            var (r, full, rel) = Resolve(root, path);
            var want = new HashSet<string>((string.IsNullOrEmpty(kinds) ? "image,video" : kinds).Split(','));
            var items = new JsonArray();
            var opt = new EnumerationOptions { IgnoreInaccessible = true, RecurseSubdirectories = recursive, AttributesToSkip = FileAttributes.Hidden | FileAttributes.System };
            foreach (var f in new DirectoryInfo(full).EnumerateFiles("*", opt))
            {
                string k = KindOf(f.Name, false);
                if (!want.Contains(k)) continue;
                string rp = f.FullName.Substring(r.Path.TrimEnd('\\').Length).Trim('\\').Replace('\\', '/');
                items.Add(new JsonObject { ["path"] = rp, ["name"] = f.Name, ["kind"] = k, ["size"] = f.Length, ["mtime"] = Unix(f.LastWriteTime), ["taken"] = Unix(f.LastWriteTime) });
                if (items.Count >= 5000) break;
            }
            return new JsonObject { ["root"] = root, ["path"] = rel, ["items"] = items, ["pending"] = 0 };
        }

        JsonObject Read(string root, string path)
        {
            var (_, full, rel) = Resolve(root, path);
            var fi = new FileInfo(full);
            if (fi.Length > 5 << 20) throw new Exception("Datei ist zu groß zum Bearbeiten (über 5 MB)");
            var data = File.ReadAllBytes(full);
            if (data.Take(8000).Contains((byte)0)) return new JsonObject { ["binary"] = true, ["size"] = fi.Length };
            string enc = "utf-8", text;
            try { text = new UTF8Encoding(false, true).GetString(data); }
            catch { text = Encoding.Latin1.GetString(data); enc = "latin-1"; }
            if (text.StartsWith("﻿")) { text = text.Substring(1); enc = "utf-8-sig"; }
            string eol = text.Contains("\r\n") ? "\r\n" : "\n";
            return new JsonObject
            {
                ["root"] = root, ["path"] = rel, ["text"] = text.Replace("\r\n", "\n"), ["encoding"] = enc, ["eol"] = eol,
                ["mtime"] = fi.LastWriteTimeUtc.Ticks, ["size"] = fi.Length, ["writable"] = !fi.IsReadOnly
            };
        }

        JsonObject Write(JsonNode b)
        {
            var (_, full, _) = Resolve(b["root"]?.ToString(), b["path"]?.ToString(), false);
            if (File.Exists(full) && b["mtime"] != null && b["force"]?.GetValue<bool>() != true && File.GetLastWriteTimeUtc(full).Ticks != b["mtime"].GetValue<long>())
                return new JsonObject { ["conflict"] = true, ["mtime"] = File.GetLastWriteTimeUtc(full).Ticks };
            string text = (b["text"]?.ToString() ?? "").Replace("\r\n", "\n");
            if ((b["eol"]?.ToString() ?? "\n") == "\r\n") text = text.Replace("\n", "\r\n");
            string enc = b["encoding"]?.ToString() ?? "utf-8";
            byte[] raw = enc == "latin-1" ? Encoding.Latin1.GetBytes(text) : enc == "utf-8-sig" ? Encoding.UTF8.GetPreamble().Concat(Encoding.UTF8.GetBytes(text)).ToArray() : Encoding.UTF8.GetBytes(text);
            File.WriteAllBytes(full, raw);
            return new JsonObject { ["ok"] = true, ["mtime"] = File.GetLastWriteTimeUtc(full).Ticks, ["size"] = raw.Length };
        }

        CoreWebView2WebResourceResponse Raw(string root, string path, bool dl, string range)
        {
            var arch = ArchOf(root, path);
            string full = arch != null && arch.Value.inner.Length > 0 ? LocalArch.Extract(arch.Value.file, arch.Value.inner) : Resolve(root, path).full;
            var fs = new FileStream(full, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete, 1 << 16, true);
            long len = fs.Length, start = 0, end = len - 1;
            string ct = Mime(full);
            var head = new StringBuilder($"Content-Type: {ct}\r\nAccept-Ranges: bytes\r\n");
            if (dl) head.Append($"Content-Disposition: attachment; filename*=UTF-8''{Uri.EscapeDataString(arch != null ? Path.GetFileName(arch.Value.inner) : Path.GetFileName(full))}\r\n");
            if (!string.IsNullOrEmpty(range) && range.StartsWith("bytes="))
            {
                var parts = range.Substring(6).Split('-');
                if (long.TryParse(parts[0], out var s)) start = s;
                if (parts.Length > 1 && long.TryParse(parts[1], out var en)) end = Math.Min(en, len - 1);
                if (start >= len) start = Math.Max(0, len - 1);
                fs.Position = start;
                head.Append($"Content-Range: bytes {start}-{end}/{len}\r\nContent-Length: {end - start + 1}");
                return env.CreateWebResourceResponse(new SubStream(fs, end - start + 1), 206, "Partial Content", head.ToString());
            }
            head.Append($"Content-Length: {len}");
            return env.CreateWebResourceResponse(fs, 200, "OK", head.ToString());
        }

        static string Mime(string f)
        {
            switch (Path.GetExtension(f).ToLowerInvariant())
            {
                case ".jpg": case ".jpeg": return "image/jpeg";
                case ".png": return "image/png";
                case ".gif": return "image/gif";
                case ".webp": return "image/webp";
                case ".bmp": return "image/bmp";
                case ".svg": return "image/svg+xml";
                case ".mp4": case ".m4v": return "video/mp4";
                case ".webm": return "video/webm";
                case ".mkv": return "video/x-matroska";
                case ".mov": return "video/quicktime";
                case ".mp3": return "audio/mpeg";
                case ".m4a": return "audio/mp4";
                case ".flac": return "audio/flac";
                case ".wav": return "audio/wav";
                case ".ogg": case ".opus": return "audio/ogg";
                case ".pdf": return "application/pdf";
                case ".txt": case ".log": case ".md": case ".csv": case ".ini": case ".yaml": case ".yml": case ".json": case ".xml": return "text/plain; charset=utf-8";
                case ".html": case ".htm": return "text/html; charset=utf-8";
                default: return "application/octet-stream";
            }
        }

        // ------------------------------------------------------------------ Vorschaubilder (Windows-Shell)
        [ComImport, Guid("bcc18b79-ba16-442f-80c4-8a59c30c463b"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IShellItemImageFactory { [PreserveSig] int GetImage(SIZE size, int flags, out IntPtr phbm); }
        [StructLayout(LayoutKind.Sequential)] struct SIZE { public int cx, cy; }
        [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = true)]
        static extern int SHCreateItemFromParsingName(string path, IntPtr pbc, ref Guid riid, [MarshalAs(UnmanagedType.Interface)] out IShellItemImageFactory ppv);
        [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr h);

        async Task<CoreWebView2WebResourceResponse> Thumb(string root, string path, int size)
        {
            var (_, full, _) = Resolve(root, path);
            size = size > 800 ? 1600 : size > 320 ? 640 : 320;
            var bytes = await StaTask(() =>
            {
                var iid = typeof(IShellItemImageFactory).GUID;
                if (SHCreateItemFromParsingName(full, IntPtr.Zero, ref iid, out var fac) != 0 || fac == null) return null;
                try
                {
                    // Zuerst Windows' eigener Vorschaubild-Speicher (0x10, sofort da, wenn der Explorer den Ordner schon gezeigt hat),
                    // sonst von Windows erzeugen lassen (0x8 = nur echtes Vorschaubild, kein Symbol)
                    if ((fac.GetImage(new SIZE { cx = size, cy = size }, 0x8 | 0x10, out var hbm) != 0 || hbm == IntPtr.Zero) &&
                        (fac.GetImage(new SIZE { cx = size, cy = size }, 0x8, out hbm) != 0 || hbm == IntPtr.Zero)) return null;
                    try
                    {
                        using var bmp = Image.FromHbitmap(hbm);
                        using var ms = new MemoryStream();
                        bmp.Save(ms, ImageFormat.Jpeg);
                        return ms.ToArray();
                    }
                    finally { DeleteObject(hbm); }
                }
                finally { Marshal.ReleaseComObject(fac); }
            });
            if (bytes == null) return Json(404, new JsonObject { ["error"] = "Kein Vorschaubild" });
            return env.CreateWebResourceResponse(new MemoryStream(bytes), 200, "OK", "Content-Type: image/jpeg\r\nCache-Control: max-age=600");
        }

        static Task<T> StaTask<T>(Func<T> f)
        {
            var tcs = new TaskCompletionSource<T>();
            var t = new Thread(() => { try { tcs.SetResult(f()); } catch (Exception e) { tcs.SetException(e); } });
            t.SetApartmentState(ApartmentState.STA);
            t.IsBackground = true;
            t.Start();
            return tcs.Task;
        }

        // ------------------------------------------------------------------ Hochladen (Ziehen aus Windows in einen lokalen Ordner)
        static async Task<JsonObject> Upload(string dir, string name, long offset, long total, Stream content)
        {
            var parts = (name ?? "").Replace('\\', '/').Split('/');
            string sub = string.Join("\\", parts.Take(parts.Length - 1).Select(Clean));
            string target = Path.Combine(dir, sub, Clean(parts.Last()));
            Directory.CreateDirectory(Path.GetDirectoryName(target));
            string part = target + ".raidpool-part";
            long have = File.Exists(part) ? new FileInfo(part).Length : 0;
            if (offset != have) return new JsonObject { ["offset"] = have };
            using (var fs = new FileStream(part, FileMode.Append, FileAccess.Write))
                if (content != null) await content.CopyToAsync(fs);
            have = new FileInfo(part).Length;
            if (have >= total)
            {
                string t = target;
                for (int i = 2; File.Exists(t); i++) t = Path.Combine(Path.GetDirectoryName(target), Path.GetFileNameWithoutExtension(target) + $" ({i})" + Path.GetExtension(target));
                File.Move(part, t);
                return new JsonObject { ["done"] = true, ["name"] = Path.GetFileName(t) };
            }
            return new JsonObject { ["offset"] = have };
        }

        // ------------------------------------------------------------------ Packen / Entpacken
        JsonObject Compress(JsonNode b)
        {
            var (_, full, _) = Resolve(b["root"]?.ToString(), b["path"]?.ToString());
            var names = (b["names"]?.AsArray() ?? new JsonArray()).Select(x => x?.ToString()).ToList();
            string name = Clean(string.IsNullOrEmpty(b["name"]?.ToString()) ? Archive.Stem(names.FirstOrDefault() ?? "Archiv") : b["name"].ToString());
            var (file, n) = Archive.Create(full, names, name, b["format"]?.ToString() ?? "zip", b["password"]?.ToString());
            return new JsonObject { ["ok"] = true, ["name"] = Path.GetFileName(file), ["files"] = n };
        }

        JsonObject Extract(JsonNode b)
        {
            var (_, full, _) = Resolve(b["root"]?.ToString(), b["path"]?.ToString());
            string mode = b["mode"]?.ToString() ?? "folder";
            string dir = Path.GetDirectoryName(full);
            if (mode == "to")
            {
                if (!IsLocal(b["dest_root"]?.ToString())) throw new Exception("Bitte einen Ordner auf diesem PC wählen – oder die Datei erst auf den Server kopieren.");
                dir = Resolve(b["dest_root"].ToString(), b["dest_path"]?.ToString()).full;
                mode = "here";
            }
            Archive.Result r;
            try { r = Archive.Extract(full, dir, mode, b["password"]?.ToString()); }
            catch (Exception e) { Diag($"entpacken fehler ({Path.GetExtension(full)}): {e.GetType().Name}: {e.Message}"); throw; }
            if (!r.Ok) return new JsonObject { ["ok"] = false, ["need_password"] = r.NeedPassword, ["wrong"] = r.Wrong };
            return new JsonObject { ["ok"] = true, ["folder"] = r.Folder, ["entries"] = r.Entries };
        }

        // ------------------------------------------------------------------ Kopieren / Verschieben
        /// <summary>Kopieren/Verschieben mit Beteiligung eines lokalen Orts. Server-Orte werden – wenn die Freigabe
        /// erreichbar ist – über ihren Windows-Pfad angesprochen (Windows-Fortschrittsfenster), sonst über die Schnittstelle.</summary>
        async Task<JsonNode> Transfer(JsonNode b)
        {
            string op = b["op"]?.ToString();
            var items = b["items"]?.AsArray() ?? new JsonArray();
            var dest = b["dest"];
            string droot = dest?["root"]?.ToString(), dpath = dest?["path"]?.ToString() ?? "";
            bool anyLocal = IsLocal(droot) || items.Any(i => IsLocal(i?["root"]?.ToString()));
            if (!anyLocal) return await AppMain.Api.Post("/api/fm/transfer", b);

            bool allLocal = IsLocal(droot) && items.All(i => IsLocal(i?["root"]?.ToString()));
            if (allLocal)
            {   // nur auf diesem PC: Windows-Dateioperation (mit Windows-Fortschrittsfenster, Rückgängig)
                var srcWin = items.Select(it => Resolve(it?["root"]?.ToString(), it?["path"]?.ToString()).full).ToList();
                _ = ShellOp(op == "move" ? FO_MOVE : FO_COPY, srcWin, Resolve(droot, dpath).full, FOF_ALLOWUNDO).ContinueWith(t =>
                {
                    if (t.IsFaulted) Diag("übertragung fehler " + t.Exception?.GetBaseException().Message);
                    else if (t.Result != 0) Diag($"übertragung windows-fehlercode 0x{t.Result:X}");
                    Refresh();
                });
                return new JsonObject { ["ok"] = true, ["skipped"] = true, ["native"] = true };
            }
            // PC ↔ Server: als Auftrag in die Warteschlange des Dateimanagers (nacheinander, mit Fortschritt, abbrechbar)
            bool down = IsLocal(droot);
            var names = items.Select(it => (it?["path"]?.ToString() ?? "").TrimEnd('/').Split('/').Last()).ToList();
            var job = new LocalJobs.Job
            {
                Name = names.Count == 1 ? names[0] : $"{names[0]} +{names.Count - 1}",
                Up = !down,
                Root = down ? null : droot,
                From = down ? "Server" : "dieser PC",
                Dest = (down ? "dieser PC" : "Server") + (string.IsNullOrEmpty(dpath) ? "" : " › " + dpath.TrimEnd('/').Split('/').Last())
            };
            Diag($"übertragung {op} {items.Count} element(e) {(down ? "vom server" : "zum server")} – warteschlange");
            var its = items.Select(i => (root: i?["root"]?.ToString(), path: i?["path"]?.ToString())).ToList();
            LocalJobs.Enqueue(job, async j =>
            {
                // Umfang vorab, damit Prozent und Restzeit stimmen
                try
                {
                    foreach (var (sr, sp) in its)
                    {
                        if (!down)
                        {
                            var full = Resolve(sr, sp).full;
                            if (File.Exists(full)) { j.Total += new FileInfo(full).Length; j.TotalFiles++; }
                            else if (Directory.Exists(full))
                                foreach (var f in Directory.EnumerateFiles(full, "*", SearchOption.AllDirectories)) { j.Total += new FileInfo(f).Length; j.TotalFiles++; }
                        }
                        else
                        {
                            var info = await LocalJobs.Net(() => AppMain.Api.Get("/api/fm/info?root=" + Uri.EscapeDataString(sr) + "&path=" + Uri.EscapeDataString(sp)));
                            j.Total += info?["size"]?.GetValue<long>() ?? 0;
                            j.TotalFiles += info?["dir"]?.GetValue<bool>() == true ? (int)(info?["files"]?.GetValue<long>() ?? 0) : 1;
                        }
                    }
                }
                catch (OperationCanceledException) { throw; }
                catch { }
                int n = 0;
                if (!down)
                {   // hochladen: alle Elemente zugleich anstoßen, gleichzeitig laufen höchstens 3 Dateien (j.Gate)
                    var moved = new System.Collections.Concurrent.ConcurrentBag<string>();
                    await Task.WhenAll(its.Select(async it =>
                    {
                        var full = Resolve(it.root, it.path).full;
                        int k = await UploadTree(full, droot, dpath);
                        Interlocked.Add(ref n, k);
                        if (op == "move") moved.Add(full);
                    }));
                    j.Token.ThrowIfCancellationRequested();
                    if (op == "move" && !moved.IsEmpty) await ShellOp(FO_DELETE, moved.ToList(), null, FOF_ALLOWUNDO | FOF_SILENT | FOF_NOCONFIRMATION);
                    return n;
                }
                foreach (var (sr, sp) in its)
                {
                    j.Token.ThrowIfCancellationRequested();
                    n += await DownloadTree(sr, sp, Resolve(droot, dpath).full);
                    j.Token.ThrowIfCancellationRequested();
                    if (op == "move") await LocalJobs.Net(() => AppMain.Api.Post("/api/fm/delete", new { root = sr, paths = new[] { sp } }));
                }
                return n;
            }, () => { if (job.State == "fehler") Diag("übertragung fehler " + job.Error); Refresh(); });
            return new JsonObject { ["ok"] = true, ["skipped"] = true, ["queued"] = true };
        }

        /// <summary>Ordnerkacheln: die ersten Bilder/Videos darin (kleine Vorschaubilder auf dem Ordner).</summary>
        JsonObject Peek(JsonNode b)
        {
            string root = b["root"]?.ToString();
            var res = new JsonObject();
            string[] img = { ".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".bmp" }, vid = { ".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi" };
            foreach (var pn in (b["paths"] as JsonArray ?? new JsonArray()).Take(200))
            {
                string p = pn?.ToString() ?? ""; var got = new JsonArray();
                try
                {
                    var full = Resolve(root, p).full; int k = 0;
                    foreach (var f in Directory.EnumerateFiles(full))
                    {
                        if (++k > 300 || got.Count >= 3) break;
                        string e = Path.GetExtension(f).ToLowerInvariant(); string n = Path.GetFileName(f);
                        if (n.StartsWith(".")) continue;
                        bool im = img.Contains(e), vi = vid.Contains(e);
                        if (im || vi) got.Add(new JsonObject { ["rel"] = string.IsNullOrEmpty(p) ? n : p.TrimEnd('/') + "/" + n, ["kind"] = im ? "image" : "video" });
                    }
                }
                catch { }
                res[p] = got;
            }
            return new JsonObject { ["peek"] = res };
        }

        /// <summary>Eine Datei des laufenden Auftrags ist fertig.</summary>
        static void FileDone(long size)
        {
            var j = LocalJobs.Current; if (j == null) return;
            Interlocked.Add(ref j.DoneBefore, size); Interlocked.Increment(ref j.Files);
        }

        internal static async Task<int> DownloadTree(string root, string path, string destDir)
        {
            LocalJobs.Current?.Token.ThrowIfCancellationRequested();
            var info = await LocalJobs.Net(() => AppMain.Api.Get("/api/fm/info?root=" + Uri.EscapeDataString(root) + "&path=" + Uri.EscapeDataString(path)));
            string name = info?["name"]?.ToString() ?? Path.GetFileName(path);
            if (info?["dir"]?.GetValue<bool>() != true)
            {
                long size = info?["size"]?.GetValue<long>() ?? 0;
                string target = Path.Combine(destDir, name);
                if (File.Exists(target) && new FileInfo(target).Length == size)
                {   // liegt schon vollständig hier (z. B. von einem abgebrochenen Lauf) – nicht noch einmal laden
                    var cj = LocalJobs.Current; if (cj != null) Interlocked.Increment(ref cj.Skipped);
                    FileDone(size); return 1;
                }
                await AppMain.Api.Download(root, path, Unique(target)); FileDone(size); return 1;
            }
            string sub = Path.Combine(destDir, name);
            Directory.CreateDirectory(sub);
            var l = await LocalJobs.Net(() => AppMain.Api.Get("/api/fm/list?root=" + Uri.EscapeDataString(root) + "&path=" + Uri.EscapeDataString(path)));
            int n = 0;
            foreach (var it in l?["items"]?.AsArray() ?? new JsonArray()) n += await DownloadTree(root, path + "/" + it?["name"], sub);
            return n;
        }

        /// <summary>Hochladen: erst alle Ordner anlegen, dann bis zu 3 Dateien gleichzeitig (eine einzelne Verbindung
        /// schöpft das Netz bei Weitem nicht aus).</summary>
        async Task<int> UploadTree(string local, string root, string dir)
        {
            var files = new List<(string local, string dir)>();
            async Task Walk(string l, string d)
            {
                LocalJobs.Current?.Token.ThrowIfCancellationRequested();
                if (File.Exists(l)) { files.Add((l, d)); return; }
                string name = Path.GetFileName(l.TrimEnd('\\'));
                try { await LocalJobs.Net(() => AppMain.Api.Post("/api/fm/mkdir", new { root, path = d, name })); }
                catch (OperationCanceledException) { throw; }
                catch { }   // gibt es schon
                string sub = string.IsNullOrEmpty(d) ? name : d + "/" + name;
                foreach (var f in Directory.EnumerateFileSystemEntries(l)) await Walk(f, sub);
            }
            await Walk(local, dir);
            var job = LocalJobs.Current;
            var gate = job?.Gate ?? new SemaphoreSlim(3);
            int n = 0;
            var tasks = files.Select(async f =>
            {
                await gate.WaitAsync(job?.Token ?? CancellationToken.None);
                try
                {
                    job?.Token.ThrowIfCancellationRequested();
                    if (job != null) await job.WaitReady(job.Token);   // angehalten oder Server weg: hier warten
                    long len = new FileInfo(f.local).Length;
                    if (await OnServer(root, f.dir, Path.GetFileName(f.local), len, job))
                    {   // schon vollständig auf dem Server (z. B. von einem abgebrochenen Lauf) – überspringen
                        if (job != null) Interlocked.Increment(ref job.Skipped);
                        FileDone(len); Interlocked.Increment(ref n);
                        return;
                    }
                    await AppMain.Api.Upload(root, f.dir, Path.GetFileName(f.local), f.local);
                    FileDone(new FileInfo(f.local).Length); Interlocked.Increment(ref n);
                }
                finally { gate.Release(); }
            }).ToList();
            await Task.WhenAll(tasks);
            return n;
        }

        /// <summary>Liegt die Datei schon vollständig (gleiche Größe) im Server-Ordner? Unfertige Uploads liegen dort
        /// unter einem versteckten Zwischennamen, zählen also nicht.</summary>
        static async Task<bool> OnServer(string root, string dir, string name, long size, LocalJobs.Job job)
        {
            async Task<Dictionary<string, long>> Load()
            {
                var d = new Dictionary<string, long>(StringComparer.OrdinalIgnoreCase);
                try
                {
                    var l = await LocalJobs.Net(() => AppMain.Api.Get("/api/fm/list?root=" + Uri.EscapeDataString(root) + "&path=" + Uri.EscapeDataString(dir ?? "")));
                    foreach (var it in l?["items"]?.AsArray() ?? new JsonArray())
                        if (it?["dir"]?.GetValue<bool>() != true && it?["size"] != null)
                            d[it["name"]?.ToString() ?? ""] = it["size"].GetValue<long>();
                }
                catch (OperationCanceledException) { throw; }
                catch { }   // Ordner gibt es noch nicht
                return d;
            }
            var key = root + "|" + (dir ?? "");
            var files = job != null ? await job.ServerDirs.GetOrAdd(key, _ => Load()) : await Load();
            return files.TryGetValue(name, out var s) && s == size;
        }

        static string Unique(string t)
        {
            string r = t;
            for (int i = 2; File.Exists(r) || Directory.Exists(r); i++) r = Path.Combine(Path.GetDirectoryName(t), Path.GetFileNameWithoutExtension(t) + $" ({i})" + Path.GetExtension(t));
            return r;
        }

        void Refresh() => js("window.fmReloadAll&&fmReloadAll()");

        /// <summary>Ins Diagnose-Protokoll des Servers (Quelle windows-app) – ohne Datei- oder Ordnernamen.</summary>
        internal static void Diag(string line)
        {
            _ = Task.Run(async () => { try { await AppMain.Api.Post("/api/fm/diag", new { src = "windows-app", lines = new[] { DateTime.Now.ToString("HH:mm:ss.fff") + " " + line } }); } catch { } });
        }

        // ------------------------------------------------------------------ Windows-Dateioperationen
        const uint FO_MOVE = 1, FO_COPY = 2, FO_DELETE = 3;
        const ushort FOF_SILENT = 0x4, FOF_NOCONFIRMATION = 0x10, FOF_ALLOWUNDO = 0x40;

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        struct SHFILEOPSTRUCT
        {
            public IntPtr hwnd; public uint wFunc;
            [MarshalAs(UnmanagedType.LPWStr)] public string pFrom;
            [MarshalAs(UnmanagedType.LPWStr)] public string pTo;
            public ushort fFlags; public int fAnyOperationsAborted; public IntPtr hNameMappings;
            [MarshalAs(UnmanagedType.LPWStr)] public string lpszProgressTitle;
        }
        [DllImport("shell32.dll", CharSet = CharSet.Unicode)] static extern int SHFileOperation(ref SHFILEOPSTRUCT op);

        Task<int> ShellOp(uint func, List<string> from, string to, ushort flags)
        {
            IntPtr h = owner();
            return StaTask(() =>
            {
                var op = new SHFILEOPSTRUCT
                {
                    hwnd = h, wFunc = func, pFrom = string.Join("\0", from) + "\0\0", pTo = to == null ? null : to + "\0\0",
                    fFlags = (ushort)(flags | 0x200)   // FOF_NOCONFIRMMKDIR
                };
                return SHFileOperation(ref op);
            });
        }
    }

    /// <summary>Ausschnitt eines Datenstroms (für Range-Anfragen, z. B. Spulen im Video).</summary>
    public class SubStream : Stream
    {
        readonly Stream s; long left;
        public SubStream(Stream s, long length) { this.s = s; left = length; }
        public override bool CanRead => true; public override bool CanSeek => false; public override bool CanWrite => false;
        public override long Length => left; public override long Position { get => 0; set { } }
        public override int Read(byte[] buffer, int offset, int count)
        {
            if (left <= 0) return 0;
            int n = s.Read(buffer, offset, (int)Math.Min(count, left));
            left -= n; return n;
        }
        public override void Flush() { }
        public override long Seek(long o, SeekOrigin so) => throw new NotSupportedException();
        public override void SetLength(long v) => throw new NotSupportedException();
        public override void Write(byte[] b, int o, int c) => throw new NotSupportedException();
        protected override void Dispose(bool d) { if (d) s.Dispose(); base.Dispose(d); }
    }
}
