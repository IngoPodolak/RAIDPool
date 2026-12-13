using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Threading;
using System.Threading.Tasks;

namespace RAIDPoolApp
{
    /// <summary>„Auf diesem PC offline verfügbar machen“ für Dateien und Ordner auf dem Server (wie bei OneDrive):
    /// eine Kopie liegt in „RAIDPool offline“ im Benutzerordner, Änderungen dort gehen zurück auf den Server,
    /// neuere Fassungen vom Server werden nachgeladen. Unterwegs ohne Netz wird die Kopie geöffnet.</summary>
    public static class Offline
    {
        public class Item { public string Root { get; set; } public string Path { get; set; } public bool Dir { get; set; } public bool Pinned { get; set; }
            /// <summary>Kopie im Ordner „RAIDPool offline“, weil der Explorer-Ordner sie nicht annahm (Rückfall).</summary>
            public bool Classic { get; set; } }

        static readonly object lk = new object();
        static List<Item> items;
        static readonly Dictionary<string, FileSystemWatcher> watchers = new Dictionary<string, FileSystemWatcher>(StringComparer.OrdinalIgnoreCase);
        static readonly HashSet<string> selfWrites = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        /// <summary>Explorer-Einbindung aktiv: der Sync-Ordner (wie OneDrive) ist dann auch der Offline-Ordner der App.</summary>
        public static bool Cf => AppMain.Settings.ExplorerSync && SyncHost.Running;
        static string OldDir => System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "RAIDPool offline");
        public static string BaseDir => Cf ? SyncHost.Root : OldDir;
        static string ListFile => System.IO.Path.Combine(AppSettings.Dir, "offline.json");

        static List<Item> All()
        {
            lock (lk)
            {
                if (items != null) return items;
                try { items = JsonSerializer.Deserialize<List<Item>>(File.ReadAllText(ListFile)) ?? new List<Item>(); }
                catch { items = new List<Item>(); }
                return items;
            }
        }

        static void Save()
        {
            lock (lk)
            {
                Directory.CreateDirectory(AppSettings.Dir);
                File.WriteAllText(ListFile, JsonSerializer.Serialize(items));
            }
        }

        static string Safe(string s) => string.Concat((s ?? "").Select(c => System.IO.Path.GetInvalidFileNameChars().Contains(c) ? '_' : c));

        /// <summary>Ort der lokalen Kopie: RAIDPool offline\&lt;Ort&gt;\&lt;Pfad&gt;</summary>
        static string ClassicOf(string root, string path)
        {
            string r = root.StartsWith("pool:") ? root.Substring(5) : root.Replace(':', '_');
            return System.IO.Path.Combine(OldDir, Safe(r), (path ?? "").Replace('/', '\\'));
        }
        static Item ClassicItem(string root, string path)
        {
            path ??= "";
            foreach (var it in All())
                if (it.Classic && it.Root == root && (it.Path == path || (it.Dir && (it.Path.Length == 0 || path.StartsWith(it.Path + "/"))))) return it;
            return null;
        }

        public static string LocalOf(string root, string path)
        {
            if (Cf)
            {
                if (ClassicItem(root, path) != null) return ClassicOf(root, path);
                var l = SyncHost.LocalOf(root, path); if (l != null) return l;
            }
            string r = root.StartsWith("pool:") ? root.Substring(5) : root.Replace(':', '_');
            return System.IO.Path.Combine(BaseDir, Safe(r), (path ?? "").Replace('/', '\\'));
        }

        /// <summary>Zustand für einen Server-Pfad: "pinned", "local" oder null.</summary>
        public static string StateOf(string root, string path)
        {
            if (Cf)
            {
                var ci = ClassicItem(root, path);
                if (ci != null) { var cp = ClassicOf(root, path); return File.Exists(cp) || Directory.Exists(cp) ? (ci.Pinned ? "pinned" : "local") : null; }
                return SyncHost.StateOf(LocalOf(root, path ?? ""));
            }
            foreach (var it in All())
            {
                if (it.Root != root) continue;
                if (it.Path == path || (it.Dir && (it.Path.Length == 0 || path.StartsWith(it.Path + "/"))))
                {
                    var lp = LocalOf(root, path);
                    if (File.Exists(lp) || Directory.Exists(lp)) return it.Pinned ? "pinned" : "local";
                }
            }
            return null;
        }

        public static bool AnyUnder(string root, string dir) => Cf ? Directory.Exists(LocalOf(root, dir)) || All().Any(it => it.Classic && it.Root == root && (dir.Length == 0 || it.Path == dir || it.Path.StartsWith(dir + "/"))) :
            All().Any(it => it.Root == root && (dir.Length == 0 || it.Path == dir || it.Path.StartsWith(dir + "/") || (it.Dir && (it.Path.Length == 0 || dir.StartsWith(it.Path + "/")))));

        /// <summary>Server-Liste um den Gerätestatus ergänzen.</summary>
        public static void Annotate(JsonNode list)
        {
            string root = list?["root"]?.ToString(), path = list?["path"]?.ToString() ?? "";
            if (root == null) return;
            foreach (var x in list?["items"]?.AsArray() ?? new JsonArray())
            {
                if (x?["online"]?.GetValue<bool>() == true) continue;
                string p = string.IsNullOrEmpty(path) ? x?["name"]?.ToString() : path + "/" + x?["name"];
                var st = StateOf(root, p);
                if (st != null) x["dev"] = st;
            }
        }

        public static async Task Make(string root, List<string> paths, bool pinned)
        {
            if (Cf)
            {   // Windows erledigt das wie bei OneDrive: anheften und Inhalte holen
                AppMain.Tray?.Info("Offline verfügbar", "Wird auf diesen PC geladen …");
                int c = 0; string fail = null;
                var failed = new List<string>();
                foreach (var p in paths)
                {
                    var lp = await Task.Run(() => LocalOf(root, p));
                    if (lp == null) { fail ??= "Dieser Speicherort ist im Explorer nicht eingebunden."; LocalFs.Diag("offline verfügbar: kein Explorer-Ort für " + (root ?? "").Split(':')[0]); failed.Add(p); continue; }
                    if (ClassicItem(root, p) != null) { failed.Add(p); continue; }
                    try { c += await SyncHost.Pin(lp, true); } catch (Exception e) { fail ??= e.Message; failed.Add(p); }
                }
                // Rückfall: was der Explorer-Ordner nicht annimmt, als normale Kopie in „RAIDPool offline“ ablegen
                foreach (var p in failed)
                {
                    try
                    {
                        var info = await AppMain.Api.Get("/api/fm/info?root=" + Uri.EscapeDataString(root) + "&path=" + Uri.EscapeDataString(p));
                        bool dir = info?["dir"]?.GetValue<bool>() == true;
                        lock (lk)
                        {
                            All().RemoveAll(i => i.Classic && i.Root == root && (i.Path == p || (dir && i.Path.StartsWith(p + "/"))));
                            All().Add(new Item { Root = root, Path = p, Dir = dir, Pinned = pinned, Classic = true });
                        }
                        c += await Pull(root, p, dir);
                        LocalFs.Diag("offline verfügbar: rückfall auf ordner „RAIDPool offline“ ok");
                    }
                    catch (Exception e) { fail = e.Message; LocalFs.Diag("offline verfügbar: rückfall fehlgeschlagen – " + e.Message); }
                }
                Save();
                if (c == 0 && fail != null) AppMain.Tray?.Info("Offline verfügbar machen fehlgeschlagen", fail);
                else AppMain.Tray?.Info("Offline verfügbar", $"{c} Datei(en) liegen jetzt auch auf diesem PC.");
                return;
            }
            int n = 0;
            AppMain.Tray?.Info("Offline verfügbar", "Wird auf diesen PC geladen …");
            try
            {
                foreach (var p in paths)
                {
                    var info = await AppMain.Api.Get("/api/fm/info?root=" + Uri.EscapeDataString(root) + "&path=" + Uri.EscapeDataString(p));
                    bool dir = info?["dir"]?.GetValue<bool>() == true;
                    n += await Pull(root, p, dir);
                    lock (lk)
                    {
                        All().RemoveAll(i => i.Root == root && (i.Path == p || (dir && i.Path.StartsWith(p + "/"))));
                        All().Add(new Item { Root = root, Path = p, Dir = dir, Pinned = pinned });
                    }
                    Watch(root, p, dir);
                }
                Save();
                AppMain.Tray?.Info("Offline verfügbar", $"{n} Datei(en) liegen jetzt auch auf diesem PC.");
            }
            catch (Exception e) { AppMain.Tray?.Info("Offline verfügbar machen fehlgeschlagen", e.Message); }
        }

        public static void Remove(string root, List<string> paths)
        {
            if (Cf)
            {
                foreach (var p in paths)
                {
                    if (ClassicItem(root, p) != null || All().Any(i => i.Classic && i.Root == root && i.Path.StartsWith(p + "/")))
                    {
                        var cp = ClassicOf(root, p);
                        lock (lk) All().RemoveAll(i => i.Classic && i.Root == root && (i.Path == p || i.Path.StartsWith(p + "/")));
                        try { if (Directory.Exists(cp)) Directory.Delete(cp, true); else if (File.Exists(cp)) File.Delete(cp); } catch { }
                        continue;
                    }
                    var lp = LocalOf(root, p); if (lp != null) _ = SyncHost.Free(lp);
                }
                Save();
                AppMain.Tray?.Info("Platz freigegeben", "Die Kopie auf diesem PC wurde entfernt – auf dem Server bleibt alles.");
                return;
            }
            foreach (var p in paths)
            {
                var lp = LocalOf(root, p);
                lock (lk) All().RemoveAll(i => i.Root == root && (i.Path == p || i.Path.StartsWith(p + "/")));
                if (watchers.TryGetValue(lp, out var w)) { w.Dispose(); watchers.Remove(lp); }
                try { if (Directory.Exists(lp)) Directory.Delete(lp, true); else if (File.Exists(lp)) File.Delete(lp); } catch { }
            }
            Save();
            AppMain.Tray?.Info("Platz freigegeben", "Die Kopie auf diesem PC wurde entfernt – auf dem Server bleibt alles.");
        }

        // ---------- Abgleich in beide Richtungen ----------
        // Für jede Kopie merken wir den Server-Stand beim letzten Abgleich („Basis“). Damit ist klar, wer sich geändert hat:
        // nur der PC → hochladen · nur der Server → herunterladen · beide → beide Fassungen behalten (Konfliktkopie).
        static Dictionary<string, long> bases;
        static string BaseFile => System.IO.Path.Combine(AppSettings.Dir, "offline-state.json");
        static Dictionary<string, long> Bases()
        {
            lock (lk)
            {
                if (bases != null) return bases;
                try { bases = JsonSerializer.Deserialize<Dictionary<string, long>>(File.ReadAllText(BaseFile)) ?? new Dictionary<string, long>(); }
                catch { bases = new Dictionary<string, long>(); }
                bases = new Dictionary<string, long>(bases, StringComparer.OrdinalIgnoreCase);
                return bases;
            }
        }
        static void SetBase(string lp, long mt) { lock (lk) { Bases()[lp] = mt; Directory.CreateDirectory(AppSettings.Dir); File.WriteAllText(BaseFile, JsonSerializer.Serialize(bases)); } }
        static void DropBase(string lp) { lock (lk) { if (Bases().Remove(lp)) File.WriteAllText(BaseFile, JsonSerializer.Serialize(bases)); } }
        static long Unix(DateTime utc) => new DateTimeOffset(utc).ToUnixTimeSeconds();
        public static int Conflicts, Pushed;

        static async Task<long> ServerMtime(string root, string path)
        {
            var info = await AppMain.Api.Get("/api/fm/info?root=" + Uri.EscapeDataString(root) + "&path=" + Uri.EscapeDataString(path));
            return info?["mtime"]?.GetValue<long>() ?? 0;
        }

        static string ConflictName(string name)
        {
            string ext = System.IO.Path.GetExtension(name), stem = System.IO.Path.GetFileNameWithoutExtension(name);
            return $"{stem} (Konflikt {Environment.MachineName} {DateTime.Now:yyyy-MM-dd HHmm}){ext}";
        }

        /// <summary>Lokale Datei auf den Server bringen – mit Konfliktprüfung gegen die Basis.</summary>
        static async Task Push(string root, string path, string lp, long serverMt, bool serverExists)
        {
            string dirRel = path.Contains("/") ? path.Substring(0, path.LastIndexOf('/')) : "";
            string name = System.IO.Path.GetFileName(lp);
            Bases().TryGetValue(lp, out long b);
            if (serverExists && b > 0 && serverMt > b + 2)
            {   // beide geändert: PC-Fassung als Konfliktkopie daneben, Server-Fassung holen
                await AppMain.Api.Upload(root, dirRel, ConflictName(name), lp);
                Conflicts++;
                await Download(root, path, lp, serverMt);
                return;
            }
            await AppMain.Api.Upload(root, dirRel, name, lp);
            long nm = await ServerMtime(root, path);
            lock (selfWrites) selfWrites.Add(lp);
            try { if (nm > 0) File.SetLastWriteTimeUtc(lp, DateTimeOffset.FromUnixTimeSeconds(nm).UtcDateTime); } catch { }
            _ = Task.Delay(4000).ContinueWith(_ => { lock (selfWrites) selfWrites.Remove(lp); });
            SetBase(lp, nm);
            Pushed++;
        }

        static async Task Download(string root, string path, string lp, long mt)
        {
            lock (selfWrites) selfWrites.Add(lp);
            try
            {
                Directory.CreateDirectory(System.IO.Path.GetDirectoryName(lp));
                await AppMain.Api.Download(root, path, lp + ".raidpool-tmp");
                File.Move(lp + ".raidpool-tmp", lp, true);
                File.SetLastWriteTimeUtc(lp, DateTimeOffset.FromUnixTimeSeconds(mt).UtcDateTime);
                SetBase(lp, mt);
            }
            finally { _ = Task.Delay(4000).ContinueWith(_ => { lock (selfWrites) selfWrites.Remove(lp); }); }
        }

        /// <summary>Abgleich einer Datei oder eines Ordners (rekursiv) zwischen Server und PC.</summary>
        static async Task<int> Pull(string root, string path, bool dir)
        {
            int n = 0;
            if (!dir)
            {
                var lp = LocalOf(root, path);
                var info = await AppMain.Api.Get("/api/fm/info?root=" + Uri.EscapeDataString(root) + "&path=" + Uri.EscapeDataString(path));
                long mt = info?["mtime"]?.GetValue<long>() ?? 0;
                if (File.Exists(lp))
                {
                    long lm = Unix(new FileInfo(lp).LastWriteTimeUtc);
                    bool hasBase = Bases().TryGetValue(lp, out long b);
                    if (!hasBase) { b = Math.Min(lm, mt); SetBase(lp, b); }   // ältere Kopien: Basis nachtragen
                    bool pcChanged = lm > b + 2, srvChanged = mt > b + 2;
                    if (pcChanged) { await Push(root, path, lp, mt, true); return 1; }
                    if (!srvChanged) return 0;
                }
                await Download(root, path, lp, mt);
                return 1;
            }
            string ld = LocalOf(root, path);
            Directory.CreateDirectory(ld);
            var l = await AppMain.Api.Get("/api/fm/list?root=" + Uri.EscapeDataString(root) + "&path=" + Uri.EscapeDataString(path));
            var onServer = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (var it in l?["items"]?.AsArray() ?? new JsonArray())
            {
                onServer.Add(it?["name"]?.ToString() ?? "");
                if (it?["online"]?.GetValue<bool>() == true) continue;   // nur online bleibt in der Cloud
                string sub = string.IsNullOrEmpty(path) ? it?["name"]?.ToString() : path + "/" + it?["name"];
                n += await Pull(root, sub, it?["dir"]?.GetValue<bool>() == true);
            }
            // nur auf dem PC: neu angelegt (→ hochladen) oder auf dem Server gelöscht (→ in den Papierkorb)
            foreach (var f in Directory.EnumerateFileSystemEntries(ld))
            {
                string nm = System.IO.Path.GetFileName(f);
                if (onServer.Contains(nm) || nm.EndsWith(".raidpool-tmp") || nm.StartsWith("~$")) continue;
                string sub = string.IsNullOrEmpty(path) ? nm : path + "/" + nm;
                bool isDir = Directory.Exists(f);
                if (!isDir && Bases().ContainsKey(f))
                {
                    try { Microsoft.VisualBasic.FileIO.FileSystem.DeleteFile(f, Microsoft.VisualBasic.FileIO.UIOption.OnlyErrorDialogs, Microsoft.VisualBasic.FileIO.RecycleOption.SendToRecycleBin); } catch { }
                    DropBase(f);
                    continue;
                }
                if (isDir)
                {
                    try { await AppMain.Api.Post("/api/fm/mkdir", new { root, path, name = nm }); } catch { }
                    n += await Pull(root, sub, true);
                }
                else { await Push(root, sub, f, 0, false); n++; }
            }
            return n;
        }

        /// <summary>„Nur diesmal geöffnet“-Kopien, deren Hochladen ohne Verbindung scheiterte: später nachholen.</summary>
        public class Pending { public string Root { get; set; } public string Path { get; set; } public string Local { get; set; } public long Base { get; set; } }
        static string PendingFile => System.IO.Path.Combine(AppSettings.Dir, "offline-pending.json");
        static List<Pending> LoadPending() { try { return JsonSerializer.Deserialize<List<Pending>>(File.ReadAllText(PendingFile)) ?? new List<Pending>(); } catch { return new List<Pending>(); } }
        public static void AddPending(string root, string path, string local, long baseMt)
        {
            lock (lk)
            {
                var l = LoadPending(); l.RemoveAll(x => string.Equals(x.Local, local, StringComparison.OrdinalIgnoreCase));
                l.Add(new Pending { Root = root, Path = path, Local = local, Base = baseMt });
                Directory.CreateDirectory(AppSettings.Dir); File.WriteAllText(PendingFile, JsonSerializer.Serialize(l));
            }
        }
        static async Task FlushPending()
        {
            List<Pending> l; lock (lk) l = LoadPending();
            foreach (var x in l.ToList())
            {
                if (!File.Exists(x.Local)) { l.Remove(x); continue; }
                long mt;
                bool exists = true;
                try { mt = await ServerMtime(x.Root, x.Path); } catch (Exception e) when (e.Message.Contains("nicht")) { mt = 0; exists = false; }
                string dirRel = x.Path.Contains("/") ? x.Path.Substring(0, x.Path.LastIndexOf('/')) : "";
                string name = System.IO.Path.GetFileName(x.Path);
                if (exists && x.Base > 0 && mt > x.Base + 2) { await AppMain.Api.Upload(x.Root, dirRel, ConflictName(name), x.Local); Conflicts++; }
                else { await AppMain.Api.Upload(x.Root, dirRel, name, x.Local); Pushed++; }
                l.Remove(x);
                lock (lk) File.WriteAllText(PendingFile, JsonSerializer.Serialize(l));
            }
        }

        /// <summary>Lokale Änderungen zurück auf den Server.</summary>
        static void Watch(string root, string path, bool dir)
        {
            if (Cf) return;   // im Explorer-Ordner meldet Windows die Änderungen
            var lp = LocalOf(root, path);
            string wdir = dir ? lp : System.IO.Path.GetDirectoryName(lp);
            if (!Directory.Exists(wdir) || watchers.ContainsKey(lp)) return;
            var w = new FileSystemWatcher(wdir) { IncludeSubdirectories = dir, NotifyFilter = NotifyFilters.LastWrite | NotifyFilters.Size | NotifyFilters.FileName };
            if (!dir) w.Filter = System.IO.Path.GetFileName(lp);
            var pending = new Dictionary<string, CancellationTokenSource>(StringComparer.OrdinalIgnoreCase);
            void Changed(string full)
            {
                if (full.EndsWith(".raidpool-tmp") || System.IO.Path.GetFileName(full).StartsWith("~$")) return;
                lock (selfWrites) if (selfWrites.Contains(full)) return;
                lock (pending)
                {
                    if (pending.TryGetValue(full, out var old)) old.Cancel();
                    var cts = new CancellationTokenSource();
                    pending[full] = cts;
                    _ = Task.Delay(3000, cts.Token).ContinueWith(async t =>
                    {
                        if (t.IsCanceled || !File.Exists(full)) return;
                        try
                        {
                            if (!AppMain.Api.Online) throw new Exception("offline");
                            string rel = System.IO.Path.GetRelativePath(LocalOf(root, ""), full).Replace('\\', '/');
                            bool exists = true; long mt = 0;
                            try { mt = await ServerMtime(root, rel); } catch { exists = false; }
                            await Push(root, rel, full, mt, exists);
                            Report();
                        }
                        catch
                        {   // ohne Verbindung: wird beim nächsten Abgleich nachgeholt (Basis zeigt, dass der PC geändert hat)
                            if (!warnedOffline) { warnedOffline = true; AppMain.Tray?.Info("Gespeichert – noch nicht auf dem Server", "Keine Verbindung zum Server. Die Änderung wird hochgeladen, sobald er wieder erreichbar ist."); }
                        }
                    });
                }
            }
            w.Changed += (_, e) => Changed(e.FullPath);
            w.Created += (_, e) => Changed(e.FullPath);
            w.Renamed += (_, e) => Changed(e.FullPath);
            w.EnableRaisingEvents = true;
            watchers[lp] = w;
        }

        /// <summary>Beim Start und alle 10 Minuten: Wächter an, Neues vom Server holen (nur wenn der Server erreichbar ist).</summary>
        /// <summary>Beim Einschalten der Explorer-Einbindung: bisher offline verfügbare Dateien erst abgleichen,
        /// dann im neuen Ordner ebenso anheften. Der alte Ordner bleibt unangetastet (kann danach gelöscht werden).</summary>
        static async Task MigrateToCf()
        {
            var old = All().Where(i => !i.Classic).ToList();
            if (old.Count == 0 || !AppMain.Api.Online) return;
            foreach (var it in old)
            {
                string legacy = System.IO.Path.Combine(OldDir, Safe(it.Root.StartsWith("pool:") ? it.Root.Substring(5) : it.Root.Replace(':', '_')), it.Path.Replace('/', '\\'));
                try { await PullLegacy(it, legacy); } catch { return; }   // ohne Verbindung: später erneut
            }
            foreach (var it in old) { var lp = LocalOf(it.Root, it.Path); if (lp != null) try { await SyncHost.Pin(lp, it.Pinned); } catch { } }
            lock (lk) { items = items.Where(i => i.Classic).ToList(); }
            Save();
            AppMain.Tray?.Info("Explorer-Einbindung", "Offline verfügbare Dateien liegen jetzt im Ordner „RAIDPool“. Der alte Ordner „RAIDPool offline“ wird nicht mehr gebraucht.");
        }

        static async Task PullLegacy(Item it, string legacy)
        {
            // Änderungen aus dem alten Ordner noch auf den Server bringen (gleiche Logik wie bisher)
            if (!File.Exists(legacy) && !Directory.Exists(legacy)) return;
            AppMain.Settings.ExplorerSync = false;
            try { await Pull(it.Root, it.Path, it.Dir); } finally { AppMain.Settings.ExplorerSync = true; }
        }

        static bool warnedOffline;
        static readonly SemaphoreSlim syncGate = new SemaphoreSlim(1, 1);

        static void Report()
        {
            if (Conflicts > 0) AppMain.Tray?.Info("Beide Fassungen behalten", $"{Conflicts} Datei(en) wurden auf dem PC und auf dem Server geändert – die PC-Fassung liegt als „(Konflikt …)“ daneben.");
            else if (Pushed > 1) AppMain.Tray?.Info("Abgleich", $"{Pushed} Änderungen von diesem PC auf den Server übertragen.");
            Conflicts = 0; Pushed = 0;
        }

        public static async Task Refresh()
        {
            if (Cf)
            {
                if (AppMain.Api.Online) { try { await FlushPending(); } catch { } }
                await MigrateToCf();
                // Rückfall-Kopien („RAIDPool offline“) aktuell halten
                if (AppMain.Api.Online) foreach (var it in All().Where(i => i.Classic).ToList()) { try { await Pull(it.Root, it.Path, it.Dir); } catch { } }
                return;
            }
            foreach (var it in All().ToList()) Watch(it.Root, it.Path, it.Dir);
            if (!AppMain.Api.Online) return;
            if (!await syncGate.WaitAsync(0)) return;
            try
            {
                try { await FlushPending(); } catch { }
                foreach (var it in All().ToList())
                {
                    try { await Pull(it.Root, it.Path, it.Dir); } catch { /* Verbindung weg */ }
                }
                warnedOffline = false;
                Report();
            }
            finally { syncGate.Release(); }
        }

        public static void Start()
        {
            AppMain.Api.OnlineChanged += on => { if (on) _ = Task.Run(async () => { await Task.Delay(3000); await Refresh(); }); };
            _ = Task.Run(async () =>
            {
                await Task.Delay(15000);
                while (true)
                {
                    try { await Refresh(); } catch { }
                    await Task.Delay(TimeSpan.FromMinutes(10));
                }
            });
        }
    }
}
