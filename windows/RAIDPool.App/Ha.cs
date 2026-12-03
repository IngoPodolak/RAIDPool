using System;
using System.Collections.Generic;
using System.Net;
using System.Net.Http;
using System.Net.Sockets;
using System.Net.WebSockets;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Threading;
using System.Threading.Tasks;

namespace RAIDPoolApp
{
    /// <summary>Unterwegs über Home Assistant: Anmeldung mit dem HA-Konto (eigene Domain, Cloudflare, Nabu Casa …),
    /// danach läuft alles über den Ingress von RAIDPool – mit genau den Rechten dieses HA-Benutzers.</summary>
    public static class Ha
    {
        static readonly HttpClient http = new HttpClient { Timeout = TimeSpan.FromSeconds(30) };
        static string access; static DateTime accessUntil = DateTime.MinValue;
        static string session; static DateTime sessionAt = DateTime.MinValue;
        static readonly SemaphoreSlim gate = new SemaphoreSlim(1, 1);
        public static event Action<string> SessionChanged;

        public static string Session => session;

        // ---------- Anmeldung im Browser (Rückleitung an 127.0.0.1, wie bei Desktop-Apps üblich) ----------
        public static async Task<bool> Login(string haUrl, AppSettings s)
        {
            haUrl = (haUrl ?? "").Trim().TrimEnd('/');
            if (!haUrl.StartsWith("http", StringComparison.OrdinalIgnoreCase)) haUrl = "https://" + haUrl;
            var l = new TcpListener(IPAddress.Loopback, 0); l.Start();
            int port = ((IPEndPoint)l.LocalEndpoint).Port;
            string clientId = $"http://127.0.0.1:{port}/", redirect = clientId + "raidpool", state = Guid.NewGuid().ToString("N");
            try
            {
                Util.Shell($"{haUrl}/auth/authorize?response_type=code&client_id={Uri.EscapeDataString(clientId)}&redirect_uri={Uri.EscapeDataString(redirect)}&state={state}");
                string code = null;
                using var cts = new CancellationTokenSource(TimeSpan.FromMinutes(10));
                while (code == null)
                {
                    using var c = await l.AcceptTcpClientAsync(cts.Token);
                    var st = c.GetStream();
                    var buf = new byte[8192];
                    int n = await st.ReadAsync(buf, 0, buf.Length, cts.Token);
                    var first = Encoding.ASCII.GetString(buf, 0, n).Split('\n')[0].Split(' ');
                    string target = first.Length > 1 ? first[1] : "/";
                    var q = System.Web.HttpUtility.ParseQueryString(target.Contains('?') ? target.Substring(target.IndexOf('?')) : "");
                    bool ok = q["code"] != null && q["state"] == state;
                    string html = "<!doctype html><meta charset=utf-8><title>RAIDPool</title><body style='font-family:Segoe UI,sans-serif;padding:48px;text-align:center'>" +
                                  (ok ? "<h2>✅ Angemeldet</h2><p>Du kannst dieses Fenster schließen und zur RAIDPool-App zurückkehren.</p>"
                                      : "<h2>Anmeldung abgebrochen</h2><p>Bitte in der RAIDPool-App erneut versuchen.</p>");
                    var body = Encoding.UTF8.GetBytes(html);
                    var head = Encoding.ASCII.GetBytes($"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {body.Length}\r\nConnection: close\r\n\r\n");
                    await st.WriteAsync(head, 0, head.Length); await st.WriteAsync(body, 0, body.Length);
                    if (ok) code = q["code"];
                    else if (q["error"] != null || q["code"] != null) return false;
                }
                var tok = await TokenCall(haUrl, new Dictionary<string, string> { ["grant_type"] = "authorization_code", ["code"] = code, ["client_id"] = clientId });
                s.HaUrl = haUrl; s.HaClientId = clientId; s.HaRefresh = Secret.Protect(tok?["refresh_token"]?.ToString());
                access = tok?["access_token"]?.ToString(); accessUntil = DateTime.Now.AddSeconds((tok?["expires_in"]?.GetValue<int>() ?? 1800) - 60);
                session = null;
                await FindIngress(s);
                s.Save();
                return true;
            }
            finally { l.Stop(); }
        }

        public static void Logout(AppSettings s)
        {
            s.HaRefresh = ""; s.Save(); access = null; session = null;
        }

        static async Task<JsonNode> TokenCall(string haUrl, Dictionary<string, string> form)
        {
            using var r = await http.PostAsync(haUrl + "/auth/token", new FormUrlEncodedContent(form));
            var txt = await r.Content.ReadAsStringAsync();
            if (!r.IsSuccessStatusCode) throw new Exception("Home Assistant hat die Anmeldung abgelehnt – bitte in der App neu anmelden.");
            return JsonNode.Parse(txt);
        }

        static async Task<string> Access(AppSettings s)
        {
            if (access != null && DateTime.Now < accessUntil) return access;
            string rt = Secret.Unprotect(s.HaRefresh);
            if (string.IsNullOrEmpty(rt)) throw new Exception("Nicht bei Home Assistant angemeldet");
            var tok = await TokenCall(s.HaUrl, new Dictionary<string, string> { ["grant_type"] = "refresh_token", ["refresh_token"] = rt, ["client_id"] = s.HaClientId });
            access = tok?["access_token"]?.ToString(); accessUntil = DateTime.Now.AddSeconds((tok?["expires_in"]?.GetValue<int>() ?? 1800) - 60);
            return access;
        }

        // ---------- Supervisor über die HA-WebSocket-API (so macht es auch die HA-Oberfläche) ----------
        static async Task<List<JsonNode>> Ws(AppSettings s, params object[] calls)
        {
            string tok = await Access(s);
            var u = new Uri(s.HaUrl);
            var wsu = new Uri((u.Scheme == "https" ? "wss://" : "ws://") + u.Authority + "/api/websocket");
            using var ws = new ClientWebSocket();
            using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(20));
            await ws.ConnectAsync(wsu, cts.Token);
            async Task<JsonNode> Recv()
            {
                var buf = new byte[65536]; var sb = new StringBuilder(); WebSocketReceiveResult res;
                do { res = await ws.ReceiveAsync(buf, cts.Token); sb.Append(Encoding.UTF8.GetString(buf, 0, res.Count)); } while (!res.EndOfMessage);
                return JsonNode.Parse(sb.ToString());
            }
            Task Send(object o) => ws.SendAsync(Encoding.UTF8.GetBytes(JsonSerializer.Serialize(o)), WebSocketMessageType.Text, true, cts.Token);
            await Recv();                                   // auth_required
            await Send(new { type = "auth", access_token = tok });
            if ((await Recv())?["type"]?.ToString() != "auth_ok") throw new Exception("Home Assistant: Anmeldung abgelehnt");
            var outp = new List<JsonNode>();
            int id = 1;
            foreach (var c in calls)
            {
                var node = JsonSerializer.SerializeToNode(c).AsObject(); node["id"] = id;
                await Send(node);
                JsonNode m;
                do m = await Recv(); while (m?["id"]?.GetValue<int>() != id);
                if (m?["success"]?.GetValue<bool>() != true) throw new Exception(m?["error"]?["message"]?.ToString() ?? "Home Assistant: Fehler");
                outp.Add(m["result"]); id++;
            }
            try { await ws.CloseAsync(WebSocketCloseStatus.NormalClosure, "", CancellationToken.None); } catch { }
            return outp;
        }

        /// <summary>RAIDPool-App in Home Assistant suchen und den Ingress-Pfad merken.</summary>
        public static async Task FindIngress(AppSettings s)
        {
            string slug = s.HaSlug;
            if (string.IsNullOrEmpty(slug))
            {
                var r = await Ws(s, new { type = "supervisor/api", endpoint = "/addons", method = "get" });
                foreach (var a in r[0]?["addons"]?.AsArray() ?? new JsonArray())
                    if ((a?["slug"]?.ToString() ?? "").EndsWith("raidpool", StringComparison.OrdinalIgnoreCase)) { slug = a["slug"].ToString(); break; }
                if (slug == null) throw new Exception("RAIDPool ist in diesem Home Assistant nicht installiert.");
            }
            var info = await Ws(s, new { type = "supervisor/api", endpoint = $"/addons/{slug}/info", method = "get" });
            s.HaSlug = slug; s.HaIngress = (info[0]?["ingress_entry"]?.ToString() ?? "").TrimEnd('/');
        }

        /// <summary>Ingress-Sitzung (Cookie „ingress_session“) besorgen bzw. am Leben halten.</summary>
        public static async Task<string> EnsureSession(AppSettings s, bool force = false)
        {
            await gate.WaitAsync();
            try
            {
                if (!force && session != null && (DateTime.Now - sessionAt).TotalMinutes < 5) return session;
                if (!force && session != null)
                {
                    try
                    {
                        await Ws(s, new { type = "supervisor/api", endpoint = "/ingress/validate_session", method = "post", data = new { session } });
                        sessionAt = DateTime.Now; return session;
                    }
                    catch { }
                }
                var r = await Ws(s, new { type = "supervisor/api", endpoint = "/ingress/session", method = "post" });
                session = r[0]?["session"]?.ToString(); sessionAt = DateTime.Now;
                SessionChanged?.Invoke(session);
                return session;
            }
            finally { gate.Release(); }
        }

        public static bool Ready(AppSettings s) => !string.IsNullOrEmpty(s.HaUrl) && !string.IsNullOrEmpty(s.HaRefresh);
        public static string Base(AppSettings s) => s.HaUrl.TrimEnd('/') + s.HaIngress;

        /// <summary>Gerät über die HA-Anmeldung koppeln (unterwegs, ohne Code): Rechte = angemeldeter HA-Benutzer.</summary>
        public static async Task<JsonNode> Pair(AppSettings s, string name)
        {
            if (string.IsNullOrEmpty(s.HaIngress)) await FindIngress(s);
            string sess = await EnsureSession(s, true);
            var req = new HttpRequestMessage(HttpMethod.Post, Base(s) + "/api/mcp/pair_ha");
            req.Headers.Add("Cookie", "ingress_session=" + sess);
            req.Content = new StringContent(JsonSerializer.Serialize(new { name }), Encoding.UTF8, "application/json");
            using var r = await http.SendAsync(req);
            var txt = await r.Content.ReadAsStringAsync();
            if (!r.IsSuccessStatusCode)
            {
                string e; try { e = JsonNode.Parse(txt)?["error"]?.ToString(); } catch { e = null; }
                throw new Exception(e ?? $"RAIDPool antwortet über Home Assistant nicht ({(int)r.StatusCode}) – ist die RAIDPool-Version aktuell?");
            }
            return JsonNode.Parse(txt);
        }
    }

    /// <summary>Geheimnisse nur für diesen Windows-Benutzer verschlüsselt ablegen (DPAPI).</summary>
    public static class Secret
    {
        [StructLayout(LayoutKind.Sequential)] struct Blob { public int cb; public IntPtr pb; }
        [DllImport("crypt32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
        static extern bool CryptProtectData(ref Blob i, string d, IntPtr e, IntPtr r, IntPtr p, int f, ref Blob o);
        [DllImport("crypt32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
        static extern bool CryptUnprotectData(ref Blob i, IntPtr d, IntPtr e, IntPtr r, IntPtr p, int f, ref Blob o);
        [DllImport("kernel32.dll")] static extern IntPtr LocalFree(IntPtr h);

        static byte[] Run(byte[] data, bool protect)
        {
            var h = GCHandle.Alloc(data, GCHandleType.Pinned);
            try
            {
                var i = new Blob { cb = data.Length, pb = h.AddrOfPinnedObject() }; var o = new Blob();
                bool ok = protect ? CryptProtectData(ref i, "RAIDPool", IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, 1, ref o)
                                  : CryptUnprotectData(ref i, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, 1, ref o);
                if (!ok) return null;
                var res = new byte[o.cb]; Marshal.Copy(o.pb, res, 0, o.cb); LocalFree(o.pb); return res;
            }
            finally { h.Free(); }
        }

        public static string Protect(string s) => string.IsNullOrEmpty(s) ? "" : Convert.ToBase64String(Run(Encoding.UTF8.GetBytes(s), true) ?? Array.Empty<byte>());
        public static string Unprotect(string s)
        {
            if (string.IsNullOrEmpty(s)) return "";
            try { var b = Run(Convert.FromBase64String(s), false); return b == null ? "" : Encoding.UTF8.GetString(b); } catch { return ""; }
        }
    }
}
