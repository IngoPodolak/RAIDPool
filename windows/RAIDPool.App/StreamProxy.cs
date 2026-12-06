using System;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading.Tasks;

namespace RAIDPoolApp
{
    /// <summary>Kleiner Zwischenserver nur auf diesem PC (127.0.0.1): der eingebaute Player holt darüber Videos vom Server –
    /// die App fügt den Geräteschlüssel bzw. die HA-Sitzung hinzu, Spulen (Range) geht durch.</summary>
    static class StreamProxy
    {
        static TcpListener lst;
        static readonly string Key = Guid.NewGuid().ToString("N");

        static int Port
        {
            get
            {
                if (lst == null)
                {
                    lst = new TcpListener(IPAddress.Loopback, 0);
                    lst.Start();
                    _ = Task.Run(async () => { while (true) { try { var c = await lst.AcceptTcpClientAsync(); _ = Task.Run(() => Serve(c)); } catch { await Task.Delay(200); } } });
                }
                return ((IPEndPoint)lst.LocalEndpoint).Port;
            }
        }

        public static string Url(string apiPathAndQuery) => $"http://127.0.0.1:{Port}/{Key}{apiPathAndQuery}";

        /// <summary>Basisadresse für die Oberfläche: Videos, Bilder und Vorschaubilder vom Server laufen über diesen
        /// Zwischenserver statt über die WebView-Anfragebehandlung (die liest auf dem Fenster-Faden und ließ die App stocken).</summary>
        public static string Base => $"http://127.0.0.1:{Port}/{Key}";

        static async Task Serve(TcpClient c)
        {
            using (c)
            {
                try
                {
                    var ns = c.GetStream();
                    var rd = new StreamReader(ns, Encoding.ASCII, false, 4096, true);
                    string line = await rd.ReadLineAsync();
                    if (string.IsNullOrEmpty(line)) return;
                    var parts = line.Split(' ');
                    if (parts.Length < 2) return;
                    string method = parts[0], path = parts[1], range = null;
                    string h;
                    while (!string.IsNullOrEmpty(h = await rd.ReadLineAsync()))
                        if (h.StartsWith("Range:", StringComparison.OrdinalIgnoreCase)) range = h.Substring(6).Trim();
                    if (!path.StartsWith("/" + Key + "/")) { var f = Encoding.ASCII.GetBytes("HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"); await ns.WriteAsync(f); return; }
                    path = path.Substring(Key.Length + 1);
                    var (code, headers, body) = await AppMain.Api.Stream(method == "HEAD" ? "HEAD" : "GET", path, null, null, range);
                    var head = new StringBuilder($"HTTP/1.1 {code} {(code < 400 ? "OK" : "Error")}\r\n");
                    foreach (var l in headers.Split("\r\n")) if (l.Length > 0) head.Append(l).Append("\r\n");
                    head.Append("Access-Control-Allow-Origin: https://" + LocalFs.OfflineHost + "\r\n");   // nur die App-Oberfläche
                    head.Append("Connection: close\r\n\r\n");
                    await ns.WriteAsync(Encoding.ASCII.GetBytes(head.ToString()));
                    if (method != "HEAD") using (body) await body.CopyToAsync(ns, 1 << 16);
                }
                catch { }
            }
        }
    }
}
