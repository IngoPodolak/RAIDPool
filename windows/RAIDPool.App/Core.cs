using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Linq;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.Win32;

namespace RAIDPoolApp
{
    /// <summary>Einstellungen der App (pro Windows-Benutzer).</summary>
    public class AppSettings
    {
        public string LocalUrl { get; set; } = "";      // z. B. http://192.168.1.4:5010
        public string PublicUrl { get; set; } = "";     // z. B. https://nas.example.com
        public string Token { get; set; } = "";
        public string HaUrl { get; set; } = "";         // Home Assistant von unterwegs (eigene Domain, Cloudflare, Nabu Casa …)
        public string HaClientId { get; set; } = "";
        public string HaRefresh { get; set; } = "";     // verschlüsselt (DPAPI)
        public string HaSlug { get; set; } = "";
        public string HaIngress { get; set; } = "";
        public string StartUrl { get; set; } = "";      // RAIDPool-Startseite, z. B. https://start.example.com
        public string DeviceName { get; set; } = Environment.MachineName;
        public string Look { get; set; } = "windows";  // "windows" oder "raidpool"
        public bool Autostart { get; set; } = true;
        public bool Notifications { get; set; } = true;
        public bool ContextMenu { get; set; } = true;
        public string Server { get; set; } = "";
        public bool LocalPlaces { get; set; } = true;   // Explorer-Ersatz: Laufwerke, OneDrive, Google Drive im Dateimanager
        public bool DefaultFileManager { get; set; } = false;
        public bool AutoUpdate { get; set; } = true;
        public bool PairLater { get; set; } = false;
        public bool ExplorerSync { get; set; } = false;
        public string SyncRoot { get; set; } = "";         // Ordner für die Explorer-Einbindung (einmal festgelegt)   // RAIDPool im Windows-Explorer (wie OneDrive)   // „Später koppeln“: Dateimanager für diesen PC schon nutzen
        public bool ExplorerThumbs { get; set; } = true;     // Vorschaubilder im Explorer für Server-Dateien vom Server holen  // Ordner und Win+E in RAIDPool öffnen        // SMB-Servername, z. B. SERVER

        public static string Dir => Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "RAIDPool");
        static string FilePath => Path.Combine(Dir, "settings.json");

        public static AppSettings Load()
        {
            try
            {
                if (File.Exists(FilePath))
                    return JsonSerializer.Deserialize<AppSettings>(File.ReadAllText(FilePath)) ?? new AppSettings();
            }
            catch { }
            return new AppSettings();
        }

        public void Save()
        {
            Directory.CreateDirectory(Dir);
            File.WriteAllText(FilePath, JsonSerializer.Serialize(this, new JsonSerializerOptions { WriteIndented = true }));
        }

        public bool Paired => !string.IsNullOrEmpty(Token) && (!string.IsNullOrEmpty(LocalUrl) || !string.IsNullOrEmpty(PublicUrl) || !string.IsNullOrEmpty(HaRefresh));
    }

    /// <summary>Verbindung zum RAIDPool-Server: im Heimnetz direkt, sonst über die öffentliche Adresse.</summary>
    public class Api
    {
        readonly AppSettings s;
        readonly HttpClient http;
        public string Base { get; private set; } = "";
        public bool IsLocal { get; private set; }
        public bool ViaHa { get; private set; }
        bool online = true;
        /// <summary>Server gerade erreichbar? (wird bei jeder Adressprüfung aktualisiert)</summary>
        public bool Online { get => online; private set { if (online == value) return; online = value; try { OnlineChanged?.Invoke(value); } catch { } } }
        public event Action<bool> OnlineChanged;
        DateTime checkedAt = DateTime.MinValue;

        public Api(AppSettings settings)
        {
            s = settings;
            http = new HttpClient(new HttpClientHandler { UseCookies = false, AutomaticDecompression = DecompressionMethods.All })
            { Timeout = TimeSpan.FromSeconds(60) };
        }

        public static string Norm(string u)
        {
            u = (u ?? "").Trim().TrimEnd('/');
            if (u.Length == 0) return u;
            if (!u.StartsWith("http://", StringComparison.OrdinalIgnoreCase) && !u.StartsWith("https://", StringComparison.OrdinalIgnoreCase))
                u = (u.Contains(".") && !char.IsDigit(u[0]) && !u.Contains(":") ? "https://" : "http://") + u;
            // Heimnetz ohne Port (z. B. „192.168.1.5“ oder „nas“): RAIDPool lauscht auf 5010
            try
            {
                var x = new Uri(u);
                if (x.Scheme == "http" && x.IsDefaultPort && !u.Substring(7).Contains(":")) u = $"http://{x.Host}:5010{x.AbsolutePath.TrimEnd('/')}";
            }
            catch { }
            return u.TrimEnd('/');
        }

        async Task<bool> Reachable(string baseUrl, int ms)
        {
            if (string.IsNullOrEmpty(baseUrl)) return false;
            try
            {
                using var cts = new CancellationTokenSource(ms);
                var r = await http.GetAsync(baseUrl + "/app/ping", cts.Token);
                return r.IsSuccessStatusCode;
            }
            catch { return false; }
        }

        /// <summary>Beste Adresse ermitteln (Heimnetz bevorzugt), höchstens alle 30 s neu prüfen.</summary>
        public async Task<string> Resolve(bool force = false)
        {
            if (!force && Base.Length > 0 && (DateTime.Now - checkedAt).TotalSeconds < 30)
            {
                if (ViaHa) { try { await Ha.EnsureSession(s); } catch { } }   // Ingress-Sitzung am Leben halten
                return Base;
            }
            checkedAt = DateTime.Now;
            string local = Norm(s.LocalUrl), pub = Norm(s.PublicUrl);
            if (await Reachable(local, 1500)) { Base = local; IsLocal = true; Online = true; }
            else if (await Discovery.Find(800, false) is var f && f.Count > 0 && (f.FirstOrDefault(x => string.Equals(x?["name"]?.ToString(), s.Server, StringComparison.OrdinalIgnoreCase)) ?? (f.Count == 1 ? f[0] : null))?["url"]?.ToString() is string nu && await Reachable(Norm(nu), 1500))
            {   // Server hat eine neue IP bekommen: neue Adresse merken
                s.LocalUrl = Norm(nu); s.Save(); Base = s.LocalUrl; IsLocal = true; Online = true;
            }
            else if (await Reachable(pub, 8000)) { Base = pub; IsLocal = false; Online = true; }
            else if (Ha.Ready(s) && await HaOk()) { Base = Ha.Base(s); IsLocal = false; ViaHa = true; Online = true; return Base; }
            else
            {
                Online = false;
                if (Base.Length == 0) { Base = local.Length > 0 ? local : pub; IsLocal = Base == local; }
            }
            ViaHa = Ha.Ready(s) && Base == Ha.Base(s);
            return Base;
        }

        async Task<bool> HaOk()
        {
            try
            {
                if (string.IsNullOrEmpty(s.HaIngress)) { await Ha.FindIngress(s); s.Save(); }
                await Ha.EnsureSession(s);
                return true;
            }
            catch { return false; }
        }

        HttpRequestMessage Req(HttpMethod m, string path)
        {
            var r = new HttpRequestMessage(m, Base + path);
            r.Headers.Add("X-RAIDPool-Device", s.Token);
            if (ViaHa && Ha.Session != null) r.Headers.Add("Cookie", "ingress_session=" + Ha.Session);
            return r;
        }

        public async Task<JsonNode> Get(string path)
        {
            await Resolve();
            using var r = await http.SendAsync(Req(HttpMethod.Get, path));
            var txt = await r.Content.ReadAsStringAsync();
            if ((int)r.StatusCode >= 502 && (int)r.StatusCode <= 504) throw new LocalJobs.ServerDown();
            if (!r.IsSuccessStatusCode) throw new Exception(ErrorOf(txt, r.StatusCode));
            return JsonNode.Parse(txt);
        }

        public async Task<JsonNode> Post(string path, object body)
        {
            await Resolve();
            var req = Req(HttpMethod.Post, path);
            req.Content = new StringContent(JsonSerializer.Serialize(body), Encoding.UTF8, "application/json");
            using var r = await http.SendAsync(req);
            var txt = await r.Content.ReadAsStringAsync();
            if ((int)r.StatusCode >= 502 && (int)r.StatusCode <= 504) throw new LocalJobs.ServerDown();
            if (!r.IsSuccessStatusCode) throw new Exception(ErrorOf(txt, r.StatusCode));
            return JsonNode.Parse(txt);
        }

        /// <summary>Rohdaten (z. B. Vorschaubild) – null, wenn der Server nichts liefert.</summary>
        public async Task<byte[]> GetBytes(string path)
        {
            await Resolve();
            using var r = await http.SendAsync(Req(HttpMethod.Get, path));
            if (!r.IsSuccessStatusCode) return null;
            return await r.Content.ReadAsByteArrayAsync();
        }

        /// <summary>Anfrage unverändert durchreichen (für den Dateimanager im App-Fenster).</summary>
        public async Task<(int code, string type, byte[] data)> Send(string method, string path, byte[] body, string type)
        {
            await Resolve();
            var req = Req(new HttpMethod(method), path);
            if (body != null)
            {
                req.Content = new ByteArrayContent(body);
                req.Content.Headers.ContentType = MediaTypeHeaderValue.Parse(string.IsNullOrEmpty(type) ? "application/json" : type);
            }
            using var r = await http.SendAsync(req);
            return ((int)r.StatusCode, r.Content.Headers.ContentType?.ToString() ?? "application/json", await r.Content.ReadAsByteArrayAsync());
        }

        /// <summary>Anfrage als Datenstrom durchreichen (Videos, große Dateien, Teilbereiche über „Range“).</summary>
        public async Task<(int code, string headers, Stream body)> Stream(string method, string path, byte[] body, string type, string range)
        {
            await Resolve();
            var req = Req(new HttpMethod(method), path);
            if (!string.IsNullOrEmpty(range)) req.Headers.TryAddWithoutValidation("Range", range);
            if (body != null)
            {
                req.Content = new ByteArrayContent(body);
                req.Content.Headers.ContentType = MediaTypeHeaderValue.Parse(string.IsNullOrEmpty(type) ? "application/json" : type);
            }
            var r = await http.SendAsync(req, HttpCompletionOption.ResponseHeadersRead);
            var h = new StringBuilder();
            void Add(string k, string v) { if (!string.IsNullOrEmpty(v)) h.Append(k).Append(": ").Append(v).Append("\r\n"); }
            var c = r.Content.Headers;
            Add("Content-Type", c.ContentType?.ToString() ?? "application/octet-stream");
            if (c.ContentLength != null) Add("Content-Length", c.ContentLength.ToString());
            if (c.ContentRange != null) Add("Content-Range", c.ContentRange.ToString());
            if (c.ContentDisposition != null) Add("Content-Disposition", c.ContentDisposition.ToString());
            if (r.Headers.AcceptRanges.Count > 0) Add("Accept-Ranges", string.Join(",", r.Headers.AcceptRanges));
            Add("Cache-Control", r.Headers.CacheControl?.ToString() ?? "no-store");
            return ((int)r.StatusCode, h.ToString().TrimEnd(), await r.Content.ReadAsStreamAsync());
        }

        static string ErrorOf(string txt, HttpStatusCode code)
        {
            try { return JsonNode.Parse(txt)?["error"]?.ToString() ?? code.ToString(); } catch { return code.ToString(); }
        }

        public async Task Download(string root, string path, string dest, IProgress<double> progress = null)
        {
            await Resolve();
            using var tr = Transfers.Begin(Path.GetFileName(dest).Replace(".raidpool-tmp", ""), false);
            var job = LocalJobs.Current;
            string part = dest + ".raidpool-part";
            try
            {
                // Bricht die Verbindung ab (Server startet neu), wartet der Auftrag und lädt die Datei dann neu
                await LocalJobs.Net(async () =>
                {
                    var req = Req(HttpMethod.Get, "/api/fm/raw?root=" + Uri.EscapeDataString(root) + "&path=" + Uri.EscapeDataString(path) + "&dl=1");
                    using var r = await http.SendAsync(req, HttpCompletionOption.ResponseHeadersRead, tr.Token);
                    if ((int)r.StatusCode >= 502 && (int)r.StatusCode <= 504) throw new LocalJobs.ServerDown();
                    r.EnsureSuccessStatusCode();
                    long total = r.Content.Headers.ContentLength ?? 0, done = 0;
                    tr.Report(0, total);
                    Directory.CreateDirectory(Path.GetDirectoryName(dest));
                    using var src = await r.Content.ReadAsStreamAsync(tr.Token);
                    // erst unter Zwischennamen schreiben – eine halbe Datei steht so nie unter dem richtigen Namen
                    using (var dst = File.Create(part))
                    {
                        var buf = new byte[1 << 20];
                        int n;
                        while ((n = await src.ReadAsync(buf, 0, buf.Length, tr.Token)) > 0)
                        {
                            await dst.WriteAsync(buf, 0, n, tr.Token);
                            done += n; tr.Report(done, total);
                            if (total > 0) progress?.Report((double)done / total);
                            if (job != null && job.Paused) await job.WaitReady(tr.Token);
                        }
                    }
                    if (total > 0 && done < total) throw new IOException("Verbindung abgebrochen");
                    File.Move(part, dest, true);
                }, tr.Token);
            }
            catch (OperationCanceledException) when (tr.Token.IsCancellationRequested)
            {
                try { File.Delete(part); } catch { }
                throw new OperationCanceledException("Abgebrochen");
            }
        }

        /// <summary>Datei hochladen (in Stücken), vorhandene Datei überschreiben.</summary>
        public async Task Upload(string root, string dir, string name, string localFile)
        {
            await Resolve();
            long total = new FileInfo(localFile).Length, off = 0;
            using var tr = Transfers.Begin(name, true, total);
            const int CH = 8 << 20;
            using var fs = new FileStream(localFile, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
            var buf = new byte[CH];
            do
            {
                fs.Position = off;
                int n = await fs.ReadAsync(buf, 0, (int)Math.Min(CH, total - off));
                // Stücke sind über den Versatz wiederholbar: bei abgerissener Verbindung oder Server-Neustart wartet der
                // Auftrag (pausiert mit Hinweis) und schickt dasselbe Stück noch einmal – der Server sagt, wo es weitergeht
                long at = off;
                string txt = await LocalJobs.Net(async () =>
                {
                    var req = Req(HttpMethod.Put, "/api/fm/upload?root=" + Uri.EscapeDataString(root) + "&path=" + Uri.EscapeDataString(dir) +
                        "&name=" + Uri.EscapeDataString(name) + "&offset=" + at + "&total=" + total + "&conflict=overwrite" +
                        (at == 0 ? "&fresh=1" : ""));   // Anfang: Reste eines früheren, abgebrochenen Laufs verwerfen
                    req.Content = new ByteArrayContent(buf, 0, n);
                    req.Content.Headers.ContentType = new MediaTypeHeaderValue("application/octet-stream");
                    tr.Token.ThrowIfCancellationRequested();
                    using var r = await http.SendAsync(req, tr.Token);
                    var t = await r.Content.ReadAsStringAsync();
                    if ((int)r.StatusCode >= 502 && (int)r.StatusCode <= 504) throw new LocalJobs.ServerDown();
                    if (!r.IsSuccessStatusCode) throw new Exception(ErrorOf(t, r.StatusCode));
                    return t;
                }, tr.Token);
                var j = JsonNode.Parse(txt);
                if (j?["done"] != null) return;
                off = j?["offset"]?.GetValue<long>() ?? off + n;
                tr.Report(off, total);
            } while (off < total || total == 0);
        }

        public static async Task<JsonNode> Pair(string baseUrl, string code, string name)
        {
            using var c = new HttpClient { Timeout = TimeSpan.FromSeconds(15) };
            bool isRp = false;
            try
            {   // erst prüfen, ob dort wirklich RAIDPool antwortet
                var ping = JsonNode.Parse(await c.GetStringAsync(baseUrl + "/app/ping"));
                isRp = ping?["app"]?.ToString() == "RAIDPool";
            }
            catch { }
            if (!isRp)
                throw new Exception($"Unter {baseUrl} antwortet kein RAIDPool. In RAIDPool unter Freigaben → „Windows-App und Handy“ auf „Gerät koppeln“ tippen – damit wird der Zugang eingeschaltet.");
            var r = await c.PostAsync(baseUrl + "/app/pair", new StringContent(JsonSerializer.Serialize(new { code, name }), Encoding.UTF8, "application/json"));
            var txt = await r.Content.ReadAsStringAsync();
            if (!r.IsSuccessStatusCode) throw new Exception(ErrorOf(txt, r.StatusCode));
            return JsonNode.Parse(txt);
        }
    }

    /// <summary>Windows-Systemfarben und -Version für die „Windows“-Optik.</summary>
    /// <summary>RAIDPool im Heimnetz finden: UDP-Rundruf (Port 5012) und gleichzeitig – falls die Windows-Firewall
    /// UDP-Antworten blockt oder der Server in einem anderen Netz steht – bekannte Namen (homeassistant.local …) und das
    /// eigene Netz auf Port 5010 abfragen.</summary>
    public static class Discovery
    {
        static readonly HttpClient http = new HttpClient { Timeout = TimeSpan.FromMilliseconds(1500) };

        public static async Task<List<JsonNode>> Find(int ms = 1500, bool scan = true)
        {
            var all = await Task.WhenAll(Udp(ms), Names(), scan ? Scan(ms) : Task.FromResult(new List<JsonNode>()));
            var res = new List<JsonNode>();
            var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (var list in all)
                foreach (var j in list)
                {
                    string url = j?["url"]?.ToString();
                    if (url == null || !seen.Add(url)) continue;
                    // derselbe Server unter mehreren Adressen: IP vor Namen bevorzugen, nur einmal zeigen
                    if (res.Any(x => x?["name"]?.ToString() == j?["name"]?.ToString() && x?["version"]?.ToString() == j?["version"]?.ToString())) continue;
                    res.Add(j);
                }
            return res;
        }

        static async Task<List<JsonNode>> Udp(int ms)
        {
            var res = new List<JsonNode>();
            try
            {
                using var u = new UdpClient(0) { EnableBroadcast = true };
                var ask = Encoding.ASCII.GetBytes("RAIDPOOL-DISCOVER");
                var targets = new List<IPAddress> { IPAddress.Broadcast };
                foreach (var (ip, mask) in LocalNets()) targets.Add(new IPAddress(ip.GetAddressBytes().Select((b, i) => (byte)(b | ~mask.GetAddressBytes()[i])).ToArray()));
                foreach (var t in targets.Distinct()) { try { await u.SendAsync(ask, ask.Length, new IPEndPoint(t, 5012)); } catch { } }
                var until = DateTime.UtcNow.AddMilliseconds(ms);
                while (DateTime.UtcNow < until)
                {
                    var rt = u.ReceiveAsync();
                    if (await Task.WhenAny(rt, Task.Delay(until - DateTime.UtcNow)) != rt) break;
                    try
                    {
                        var j = JsonNode.Parse(Encoding.UTF8.GetString(rt.Result.Buffer));
                        if (j?["app"]?.ToString() == "RAIDPool") res.Add(j);
                    }
                    catch { }
                }
            }
            catch { }
            return res;
        }

        static IEnumerable<(IPAddress ip, IPAddress mask)> LocalNets()
        {
            foreach (var ni in NetworkInterface.GetAllNetworkInterfaces())
            {
                if (ni.OperationalStatus != OperationalStatus.Up || ni.NetworkInterfaceType == NetworkInterfaceType.Loopback) continue;
                var d = ni.Description.ToLowerInvariant();
                if (d.Contains("virtual") || d.Contains("hyper-v") || d.Contains("vmware") || d.Contains("virtualbox") || d.Contains("wsl")) continue;
                foreach (var a in ni.GetIPProperties().UnicastAddresses)
                    if (a.Address.AddressFamily == AddressFamily.InterNetwork && a.IPv4Mask != null && !a.Address.ToString().StartsWith("169.254."))
                        yield return (a.Address, a.IPv4Mask);
            }
        }

        static async Task<JsonNode> Ping(string baseUrl)
        {
            try
            {
                var j = JsonNode.Parse(await http.GetStringAsync(baseUrl + "/app/ping"));
                if (j?["app"]?.ToString() != "RAIDPool") return null;
                return new JsonObject { ["app"] = "RAIDPool", ["name"] = j?["server"]?.ToString(), ["version"] = j?["version"]?.ToString(), ["url"] = baseUrl, ["public"] = "" };
            }
            catch { return null; }
        }

        static async Task<List<JsonNode>> Names()
        {
            var names = new List<string> { "homeassistant.local", "homeassistant", "raidpool.local" };
            var s = AppMain.Settings;
            if (s != null)
            {
                if (!string.IsNullOrEmpty(s.Server)) names.Add(s.Server);
                try { if (!string.IsNullOrEmpty(s.LocalUrl)) names.Add(new Uri(Api.Norm(s.LocalUrl)).Host); } catch { }
            }
            var r = await Task.WhenAll(names.Distinct(StringComparer.OrdinalIgnoreCase).Select(n => Ping($"http://{n}:5010")));
            return r.Where(x => x != null).ToList();
        }

        /// <summary>Eigenes Netz (je Netzwerkkarte die /24 um die eigene Adresse) auf Port 5010 prüfen – kurz, parallel.</summary>
        static async Task<List<JsonNode>> Scan(int ms)
        {
            var hosts = new List<IPAddress>();
            foreach (var (ip, _) in LocalNets())
            {
                var b = ip.GetAddressBytes();
                for (int i = 1; i < 255; i++) if (i != b[3]) hosts.Add(new IPAddress(new byte[] { b[0], b[1], b[2], (byte)i }));
            }
            var open = new System.Collections.Concurrent.ConcurrentBag<IPAddress>();
            using var sem = new SemaphoreSlim(128);
            await Task.WhenAll(hosts.Distinct().Select(async h =>
            {
                await sem.WaitAsync();
                try
                {
                    using var c = new TcpClient();
                    var t = c.ConnectAsync(h, 5010);
                    if (await Task.WhenAny(t, Task.Delay(Math.Min(ms, 600))) == t && c.Connected) open.Add(h);
                }
                catch { }
                finally { sem.Release(); }
            }));
            var r = await Task.WhenAll(open.Select(h => Ping($"http://{h}:5010")));
            return r.Where(x => x != null).ToList();
        }
    }

    public static class WinTheme
    {
        public static bool Dark
        {
            get
            {
                try
                {
                    using var k = Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize");
                    return (k?.GetValue("AppsUseLightTheme") as int? ?? 1) == 0;
                }
                catch { return false; }
            }
        }

        public static string Accent
        {
            get
            {
                try
                {
                    using var k = Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\DWM");
                    if (k?.GetValue("AccentColor") is int v)
                    {
                        uint u = unchecked((uint)v);   // ABGR
                        byte r = (byte)(u & 0xFF), g = (byte)((u >> 8) & 0xFF), b = (byte)((u >> 16) & 0xFF);
                        if (Dark)
                        {   // im Dunkelmodus nimmt Windows eine hellere Abstufung
                            r = (byte)Math.Min(255, r + (255 - r) * 0.45); g = (byte)Math.Min(255, g + (255 - g) * 0.45); b = (byte)Math.Min(255, b + (255 - b) * 0.45);
                        }
                        return $"#{r:x2}{g:x2}{b:x2}";
                    }
                }
                catch { }
                return Dark ? "#60cdff" : "#005fb8";
            }
        }

        public static int Version => Environment.OSVersion.Version.Build >= 22000 ? 11 : 10;

        public static string Json => JsonSerializer.Serialize(new { accent = Accent, dark = Dark, win = Version });
    }

    public static class Util
    {
        public static void Shell(string target, string args = null)
        {
            try { Process.Start(new ProcessStartInfo(target) { UseShellExecute = true, Arguments = args ?? "" }); }
            catch (Exception e) { System.Windows.Forms.MessageBox.Show(e.Message, "RAIDPool"); }
        }

        /// <summary>Gibt es den Pfad (Freigabe) – mit Zeitlimit, damit ein nicht erreichbarer Server nicht hängt.</summary>
        public static bool ExistsQuick(string path, int ms = 2500)
        {
            if (string.IsNullOrEmpty(path)) return false;
            var t = Task.Run(() => File.Exists(path) || Directory.Exists(path));
            return t.Wait(ms) && t.Result;
        }
    }
}
