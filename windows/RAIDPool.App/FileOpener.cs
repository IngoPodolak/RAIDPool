using System;
using System.Collections.Concurrent;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json.Nodes;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace RAIDPoolApp
{
    /// <summary>Dateien direkt im passenden Windows-Programm öffnen.
    /// Im Heimnetz über die Freigabe (\\SERVER\…) – das Programm speichert direkt auf den Server.
    /// Unterwegs ohne Freigabe: unsichtbar zwischenspeichern und nach dem Speichern automatisch hochladen.</summary>
    public static class FileOpener
    {
        static readonly ConcurrentDictionary<string, FileSystemWatcher> watchers = new ConcurrentDictionary<string, FileSystemWatcher>();

        public static async Task Open(JsonNode m, bool reveal)
        {
            string unc = m?["unc"]?.ToString(), root = m?["root"]?.ToString(), path = m?["path"]?.ToString(), name = m?["name"]?.ToString();
            bool isDir = m?["dir"]?.GetValue<bool>() ?? false;
            if (m?["temp"]?.GetValue<bool>() == true && !reveal)
            {   // Datei aus einem Archiv: nur zum Ansehen holen und öffnen
                string tdir = Path.Combine(Path.GetTempPath(), "RAIDPool", "Archiv-" + Hash(root + "|" + path));
                string tl = Path.Combine(tdir, name);
                try { if (!File.Exists(tl)) await AppMain.Api.Download(root, path, tl); }
                catch (OperationCanceledException) { return; }
                catch (Exception e) { AppMain.Tray?.Info("Öffnen nicht möglich", e.Message); return; }
                Util.Shell(tl);
                return;
            }
            if (!reveal && !isDir && root != null && Offline.StateOf(root, path ?? "") != null)
            {   // offline verfügbar: die Kopie auf diesem PC öffnen (Änderungen gehen von selbst zurück)
                Util.Shell(Offline.LocalOf(root, path));
                return;
            }
            // wie im Explorer: direkt über die Freigabe öffnen – das Programm arbeitet auf dem Server, nichts wird geladen
            string direct = await Unc.Reach(unc);
            if (direct != null)
            {
                if (reveal) Util.Shell("explorer.exe", isDir ? "\"" + direct + "\"" : "/select,\"" + direct + "\"");
                else Util.Shell(direct);
                return;
            }
            if (reveal)
            {
                AppMain.Tray?.Info("Nicht im Heimnetz", "Die Freigabe ist gerade nicht erreichbar – im Explorer zeigen geht nur im Heimnetz oder per VPN.");
                return;
            }
            if (isDir) return;
            // Unterwegs: nachfragen statt still herunterzuladen
            var off = new TaskDialogButton("Offline verfügbar machen");
            var once = new TaskDialogButton("Nur diesmal öffnen");
            var res = TaskDialog.ShowDialog(new TaskDialogPage
            {
                Caption = "RAIDPool",
                Heading = "Direktverbindung nicht möglich",
                Text = (AppMain.Api.IsLocal ? "Die Freigabe auf dem Server ist gerade nicht erreichbar." : "Du bist nicht im Heimnetz – „" + name + "“ kann nicht direkt über die Freigabe geöffnet werden.") +
                       "\n\nOffline verfügbar machen: Die Datei liegt dann auf diesem PC, Änderungen gehen von selbst an den Server zurück.\n" +
                       "Nur diesmal öffnen: eine vorübergehende Kopie wird geladen und nach dem Speichern hochgeladen.",
                Icon = TaskDialogIcon.Information,
                Buttons = { off, once, TaskDialogButton.Cancel },
                DefaultButton = off,
                AllowCancel = true
            });
            if (res == off)
            {
                await Offline.Make(root, new System.Collections.Generic.List<string> { path }, false);
                if (Offline.StateOf(root, path) != null) Util.Shell(Offline.LocalOf(root, path));
                return;
            }
            if (res != once) return;
            if (Offline.Cf && Offline.LocalOf(root, path) is string ph && File.Exists(ph))
            {   // Explorer-Einbindung: Platzhalter öffnen – Windows lädt die Datei, Änderungen gehen von selbst zurück
                Util.Shell(ph);
                return;
            }
            string key = Hash(root + "|" + path);
            string dir = Path.Combine(Path.GetTempPath(), "RAIDPool", key);
            string local = Path.Combine(dir, name);
            try
            {
                await AppMain.Api.Download(root, path, local);
            }
            catch (OperationCanceledException) { return; }
            catch (Exception e)
            {
                AppMain.Tray?.Info("Öffnen nicht möglich", e.Message);
                return;
            }
            long baseMt = 0; try { baseMt = (long)(m?["mtime"]?.GetValue<double>() ?? 0); } catch { }
            Watch(root, path, local, baseMt);
            Util.Shell(local);
        }

        static void Watch(string root, string path, string local, long baseMt)
        {
            if (watchers.ContainsKey(local)) return;
            var w = new FileSystemWatcher(Path.GetDirectoryName(local)) { NotifyFilter = NotifyFilters.LastWrite | NotifyFilters.Size | NotifyFilters.FileName, IncludeSubdirectories = false };
            DateTime last = File.GetLastWriteTimeUtc(local);
            bool busy = false;
            async void Changed(object s, FileSystemEventArgs e)
            {
                if (!string.Equals(e.FullPath, local, StringComparison.OrdinalIgnoreCase) || busy) return;
                busy = true;
                try
                {
                    await Task.Delay(2500);   // Programme speichern oft in mehreren Schritten
                    var now = File.GetLastWriteTimeUtc(local);
                    if (now <= last) return;
                    last = now;
                    string dirRel = path.Contains("/") ? path.Substring(0, path.LastIndexOf('/')) : "";
                    await AppMain.Api.Upload(root, dirRel, Path.GetFileName(local), local);
                    AppMain.Tray?.Info("Gespeichert", Path.GetFileName(local) + " wurde auf den Server übertragen.");
                }
                catch
                {   // ohne Verbindung: merken und nachholen, sobald der Server erreichbar ist
                    Offline.AddPending(root, path, local, baseMt);
                    AppMain.Tray?.Info("Gespeichert – noch nicht auf dem Server", Path.GetFileName(local) + " wird hochgeladen, sobald der Server wieder erreichbar ist.");
                }
                finally { busy = false; }
            }
            w.Changed += Changed;
            w.Renamed += (s, e) => Changed(s, e);   // Word/Excel speichern über Umbenennen
            w.EnableRaisingEvents = true;
            watchers[local] = w;
        }

        static string Hash(string s)
        {
            using var h = SHA1.Create();
            return BitConverter.ToString(h.ComputeHash(Encoding.UTF8.GetBytes(s))).Replace("-", "").Substring(0, 12).ToLowerInvariant();
        }
    }

    /// <summary>Freigabe-Pfade erreichbar machen: Servername, sonst IP; fehlt die Anmeldung, fragt Windows wie im Explorer danach.</summary>
    public static class Unc
    {
        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        class NETRESOURCE { public int dwScope, dwType = 1, dwDisplayType, dwUsage; public string lpLocalName, lpRemoteName, lpComment, lpProvider; }
        [DllImport("mpr.dll", CharSet = CharSet.Unicode)] static extern int WNetAddConnection2(NETRESOURCE nr, string pw, string user, int flags);
        [DllImport("mpr.dll", CharSet = CharSet.Unicode)] static extern int WNetAddConnection3(IntPtr hwnd, NETRESOURCE nr, string pw, string user, int flags);
        const int CONNECT_INTERACTIVE = 0x8, CONNECT_PROMPT = 0x10, CONNECT_TEMPORARY = 0x4;

        static string ShareOf(string unc)
        {
            var p = unc.TrimStart('\\').Split('\\');
            return p.Length >= 2 ? "\\\\" + p[0] + "\\" + p[1] : null;
        }

        public static async Task<string> Reach(string unc)
        {
            if (string.IsNullOrEmpty(unc)) return null;
            if (Util.ExistsQuick(unc)) return unc;
            if (!AppMain.Api.IsLocal || AppMain.Api.ViaHa) return null;   // unterwegs: keine Direktverbindung
            var cands = new System.Collections.Generic.List<string> { unc };
            try
            {   // Servername nicht auflösbar? Dann über die IP, unter der RAIDPool gerade antwortet
                string host = new Uri(AppMain.Api.Base).Host, srv = unc.TrimStart('\\').Split('\\')[0];
                if (!string.Equals(host, srv, StringComparison.OrdinalIgnoreCase)) cands.Add("\\\\" + host + unc.TrimStart('\\').Substring(srv.Length));
            }
            catch { }
            foreach (var c in cands)
            {
                if (Util.ExistsQuick(c)) return c;
                string share = ShareOf(c);
                if (share == null) continue;
                // Anmeldung fehlt: Windows-Dialog „Netzwerkanmeldeinformationen“ (wird auf Wunsch gemerkt)
                int rc = await Task.Run(() => WNetAddConnection3(IntPtr.Zero, new NETRESOURCE { lpRemoteName = share }, null, null, CONNECT_INTERACTIVE | CONNECT_TEMPORARY));
                if ((rc == 0 || rc == 1219) && Util.ExistsQuick(c, 5000)) return c;
                if (rc == 1223) return null;   // vom Benutzer abgebrochen
            }
            return null;
        }
    }
}
