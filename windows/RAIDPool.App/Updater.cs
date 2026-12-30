using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Net.Http;
using System.Reflection;
using System.Text.Json.Nodes;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace RAIDPoolApp
{
    /// <summary>Selbst-Update: neue Versionen von GitHub holen und still installieren – kein Setup von Hand mehr.</summary>
    public static class Updater
    {
        const string Releases = "https://api.github.com/repos/IngoPodolak/RAIDPool/releases?per_page=100";
        public static Version Current => Assembly.GetExecutingAssembly().GetName().Version;
        public static string NewVersion { get; private set; }
        static string url;
        static bool busy;

        public static async Task<bool> Check()
        {
            try
            {
                using var c = new HttpClient { Timeout = TimeSpan.FromSeconds(20) };
                c.DefaultRequestHeaders.UserAgent.ParseAdd("RAIDPool-App/" + Current);
                var list = JsonNode.Parse(await c.GetStringAsync(Releases))?.AsArray() ?? new JsonArray();
                // die Liste von GitHub hinkt manchmal hinterher – die als „neueste“ markierte Version zusätzlich abfragen
                try { var latest = JsonNode.Parse(await c.GetStringAsync("https://api.github.com/repos/IngoPodolak/RAIDPool/releases/latest")); if (latest != null) list.Add(latest); } catch { }
                // GitHub sortiert nicht nach Versionsnummer (0.9 vor 0.11) – daher die höchste Version selbst suchen
                Version best = null; string bestUrl = null;
                foreach (var r in list ?? new JsonArray())
                {
                    string tag = r?["tag_name"]?.ToString() ?? "";
                    if (!tag.StartsWith("windows-v") || r?["draft"]?.GetValue<bool>() == true || r?["prerelease"]?.GetValue<bool>() == true) continue;
                    if (!Version.TryParse(tag.Substring(9), out var v)) continue;
                    var asset = r?["assets"]?.AsArray().FirstOrDefault(a => (a?["name"]?.ToString() ?? "").EndsWith(".exe", StringComparison.OrdinalIgnoreCase));
                    if (asset == null) continue;
                    if (best == null || v > best) { best = v; bestUrl = asset["browser_download_url"]?.ToString(); }
                }
                var cur = Current;
                if (best != null && best > new Version(cur.Major, cur.Minor, Math.Max(0, cur.Build)))
                {
                    NewVersion = best.ToString(); url = bestUrl;
                    return true;
                }
            }
            catch { }
            NewVersion = null;
            return false;
        }

        /// <summary>Herunterladen (sichtbar, abbrechbar) und still installieren; die App startet danach von selbst neu.</summary>
        public static async Task Install()
        {
            if (busy || url == null) return;
            busy = true;
            try
            {
                string exe = Path.Combine(Path.GetTempPath(), $"RAIDPool-Setup-{NewVersion}.exe");
                using (var c = new HttpClient { Timeout = TimeSpan.FromMinutes(10) })
                using (var tr = Transfers.Begin($"RAIDPool {NewVersion}", false))
                {
                    c.DefaultRequestHeaders.UserAgent.ParseAdd("RAIDPool-App/" + Current);
                    using var r = await c.GetAsync(url, HttpCompletionOption.ResponseHeadersRead, tr.Token);
                    r.EnsureSuccessStatusCode();
                    long total = r.Content.Headers.ContentLength ?? 0, done = 0;
                    using var src = await r.Content.ReadAsStreamAsync(tr.Token);
                    using var dst = File.Create(exe);
                    var buf = new byte[1 << 20]; int n;
                    while ((n = await src.ReadAsync(buf, 0, buf.Length, tr.Token)) > 0) { await dst.WriteAsync(buf, 0, n, tr.Token); done += n; tr.Report(done, total); }
                }
                Process.Start(new ProcessStartInfo(exe, "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS") { UseShellExecute = true });
                AppMain.Tray?.Exit();
            }
            catch (OperationCanceledException) { }
            catch (Exception e) { url = null; NewVersion = null; AppMain.Tray?.Info("Update fehlgeschlagen", e.Message, ToolTipIcon.Warning); }
            finally { busy = false; }
        }

        /// <summary>Beim Start und alle 6 Stunden prüfen. Automatisch nur, wenn gerade nichts offen ist oder läuft.</summary>
        public static async Task Tick()
        {
            if (busy || !await Check()) return;
            bool idle = Transfers.Active.Length == 0 && !Application.OpenForms.OfType<MainForm>().Any() && !Application.OpenForms.OfType<StartForm>().Any() && !Application.OpenForms.OfType<SearchForm>().Any(f => f.Visible);
            if (AppMain.Settings.AutoUpdate && idle) { await Install(); return; }
            AppMain.Tray?.UpdateAvailable(NewVersion);
        }
    }
}
