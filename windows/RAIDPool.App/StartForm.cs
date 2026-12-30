using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net.Http;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace RAIDPoolApp
{
    /// <summary>Die RAIDPool-Startseite als Fenster. Ist der Server da, kommt sie von dort. Sonst zeigt die App ihre
    /// mitgelieferte Fassung: Dateien, Bilder, Videos, Musik und Suche dieses PCs, mit denselben Einstellungen.</summary>
    public class StartForm : Form
    {
        const string Host = "start.raidpool.offline";   // mitgelieferte Startseite, gibt es nur in diesem Fenster
        static readonly HttpClient http = new HttpClient(new HttpClientHandler { AllowAutoRedirect = false }) { Timeout = TimeSpan.FromSeconds(5) };
        static string StartDir => Path.Combine(AppContext.BaseDirectory, "start");
        static string Keep => Path.Combine(AppSettings.Dir, "start");
        static JsonObject icons;

        readonly WebView2 web = new WebView2 { Dock = DockStyle.Fill };
        readonly Timer watch = new Timer { Interval = 15000 };
        readonly List<CoreWebView2Frame> frames = new List<CoreWebView2Frame>();
        readonly bool test;
        LocalFs lfs;
        bool offline = true, busy;
        string scriptId, haHost = "";

        public StartForm(bool test = false)
        {
            this.test = test;
            Text = "RAIDPool Start"; Icon = AppMain.AppIcon;
            var wa = Screen.PrimaryScreen.WorkingArea;
            Size = new Size(Math.Min(1720, wa.Width - 60), Math.Min(1020, wa.Height - 40));
            StartPosition = FormStartPosition.CenterScreen; MinimumSize = new Size(420, 420);
            BackColor = Color.FromArgb(11, 15, 24); web.DefaultBackgroundColor = BackColor;
            Controls.Add(web);
            Load += async (_, __) => await Init();
            HandleCreated += (_, __) => Dwm.Apply(Handle);
            FormClosed += (_, __) => { closed = true; watch.Dispose(); };
            watch.Tick += async (_, __) => { if (offline && !busy && AppMain.Settings.StartUrl != "" && await Probe(AppMain.Settings.StartUrl)) await Js("window.rpBack&&rpBack()"); };
        }
        bool closed;
        CoreWebView2 cw => closed ? null : web.CoreWebView2;
        string ServerHost => Uri.TryCreate(AppMain.Settings.StartUrl, UriKind.Absolute, out var u) ? u.Authority : "";
        bool Mine(Uri u) => u.Authority == Host || (ServerHost != "" && u.Authority == ServerHost);

        async Task<string> Js(string code)
        {
            try { return cw == null ? null : await cw.ExecuteScriptAsync(code); } catch { return null; }
        }

        /// <summary>Meldungen des Dateimanagers gelten seinem Rahmen, nicht der Seite außen.</summary>
        void InFrames(string code)
        {
            if (closed || !IsHandleCreated) return;
            BeginInvoke(new Action(async () =>
            {
                foreach (var f in frames.ToList()) try { if (f.IsDestroyed() == 0) await f.ExecuteScriptAsync("if(window.rpHost){" + code + "}"); } catch { }
            }));
        }

        async Task Init()
        {
            CoreWebView2Environment env;
            try { env = await MainForm.Env(); await web.EnsureCoreWebView2Async(env); }
            catch (Exception e)
            {
                if (test) throw;
                MessageBox.Show("Die Microsoft-Edge-WebView2-Laufzeit fehlt oder startet nicht:\n" + e.Message, "RAIDPool");
                Close(); return;
            }
            cw.Settings.IsStatusBarEnabled = false;
            lfs = new LocalFs(env, () => Handle, InFrames);
            LocalJobs.Attach(InFrames);
            foreach (var r in LocalFs.Roots().Select((r, i) => (r, i)))   // Filme und Musik direkt aus dem Ordner. DenyCors: andere Seiten können sie nicht auslesen
                try { cw.SetVirtualHostNameToFolderMapping("lf" + r.i + ".raidpool", r.r.Path, CoreWebView2HostResourceAccessKind.DenyCors); } catch { }
            await Scripts();
            Filter();
            cw.WebResourceRequested += OnRequest;
            cw.WebMessageReceived += (_, e) => { if (From(e.Source)) OnMessage(e, true); };
            cw.FrameCreated += (_, e) =>
            {
                var f = e.Frame; bool own = false;
                f.NavigationStarting += (_, n) => { own = Uri.TryCreate(n.Uri, UriKind.Absolute, out var u) && Mine(u) && u.AbsolutePath.StartsWith("/pc/"); frames.Remove(f); if (own) frames.Add(f); };
                f.Destroyed += (_, __) => frames.Remove(f);
                f.WebMessageReceived += (_, m) => { if (own && From(m.Source)) OnMessage(m, false); };
            };
            cw.NewWindowRequested += (_, e) => { e.Handled = true; Outside(e.Uri); };
            cw.NavigationStarting += (_, e) => OnNavigate(e);
            cw.NavigationCompleted += (_, e) => { if (!e.IsSuccess && !offline && e.WebErrorStatus != CoreWebView2WebErrorStatus.OperationCanceled) Go(false); };
            cw.ContainsFullScreenElementChanged += (_, __) => Full(cw.ContainsFullScreenElement);
            cw.DownloadStarting += (_, e) => e.ResultFilePath = Path.Combine(KnownFolders.Downloads, Path.GetFileName(e.ResultFilePath));
            if (!test) _ = AppMain.Api.Resolve();
            Go(!test && await Find());
            watch.Start();
        }

        bool From(string source) => Uri.TryCreate(source, UriKind.Absolute, out var u) && Mine(u);

        void Outside(string uri)
        {
            if (Uri.TryCreate(uri, UriKind.Absolute, out var u) && (u.Scheme == "https" || u.Scheme == "http" || u.Scheme == "mailto")) Util.Shell(uri);
        }

        /// <summary>Suchergebnisse und fremde Seiten öffnet der normale Browser. Hier bleiben nur die Startseite und die Anmeldung an Home Assistant.</summary>
        void OnNavigate(CoreWebView2NavigationStartingEventArgs e)
        {
            if (!Uri.TryCreate(e.Uri, UriKind.Absolute, out var u) || u.Scheme == "about") return;
            if (Mine(u) && !u.AbsolutePath.StartsWith("/x/google/")) return;
            if (haHost != "" && u.Authority == haHost && u.AbsolutePath.StartsWith("/auth/")) return;
            e.Cancel = true;
            if (Mine(u) || u.Host == "accounts.google.com")
            {   // Google lässt die Anmeldung nur in einem richtigen Browser zu. Die Verbindung liegt danach auf dem Server und gilt auch hier
                AppMain.Tray?.Info("Bei Google anmelden", "Google erlaubt das nur im Browser. Melde dich dort auf der Startseite an und verbinde Google, danach gilt es auch hier.");
                Outside(AppMain.Settings.StartUrl);
            }
            else Outside(e.Uri);
        }

        // ---------- Server suchen und umschalten ----------
        async Task<bool> Probe(string url)
        {
            try
            {
                using var r = await http.GetAsync(url.TrimEnd('/') + "/x/me");
                if (!r.IsSuccessStatusCode) return false;
                var j = JsonNode.Parse(await r.Content.ReadAsStringAsync()) as JsonObject;
                if (j == null || j["version"] == null || j["in"] == null) return false;
                haHost = Uri.TryCreate(j["ha"]?.ToString(), UriKind.Absolute, out var h) ? h.Authority : "";
                return true;
            }
            catch { return false; }
        }

        /// <summary>Gemerkte Adresse, sonst „start.“ unter derselben Domain wie Home Assistant oder RAIDPool.</summary>
        async Task<bool> Find()
        {
            var s = AppMain.Settings;
            if (s.StartUrl != "") return await Probe(s.StartUrl);
            foreach (var x in new[] { s.HaUrl, s.PublicUrl })
            {
                if (!Uri.TryCreate(x, UriKind.Absolute, out var u) || u.Scheme != "https" || u.HostNameType != UriHostNameType.Dns || u.Host.Split('.').Length < 3) continue;
                string c = "https://start." + u.Host.Substring(u.Host.IndexOf('.') + 1);
                if (await Probe(c)) { await Use(c); return true; }
            }
            return false;
        }

        async Task Use(string url)
        {
            AppMain.Settings.StartUrl = url; if (!test) AppMain.Settings.Save();
            Filter(); await Scripts();
        }

        void Go(bool server)
        {
            if (cw == null) return;
            offline = !server;
            cw.Navigate(server ? AppMain.Settings.StartUrl.TrimEnd('/') + "/" : "https://" + Host + "/");
        }

        void Filter()
        {
            cw.AddWebResourceRequestedFilter("https://" + Host + "/*", CoreWebView2WebResourceContext.All);
            if (ServerHost == "") return;
            foreach (var p in new[] { "/pc/*", "/x/local/*" }) cw.AddWebResourceRequestedFilter(new Uri(AppMain.Settings.StartUrl).GetLeftPart(UriPartial.Authority) + p, CoreWebView2WebResourceContext.All);
        }

        /// <summary>Sagt der Startseite, was dieser PC kann. Nur sie selbst und der Dateimanager darin bekommen es zu sehen.</summary>
        async Task Scripts()
        {
            if (scriptId != null) cw.RemoveScriptToExecuteOnDocumentCreated(scriptId);
            var map = new JsonObject(); int n = 0;
            foreach (var r in LocalFs.Roots()) map[r.Id] = "https://lf" + n++ + ".raidpool/";
            var free = new JsonArray();
            foreach (var r in LocalFs.Roots().Where(x => x.Total != null).Take(2)) free.Add(new JsonArray(r.Id.Substring(6) + ":", r.Free));
            var d = new JsonObject { ["base"] = "/pc/", ["name"] = "Dieser PC", ["app"] = "win", ["all"] = AppMain.Settings.Paired, ["url"] = AppMain.Settings.StartUrl != "", ["free"] = free };
            string hosts = JsonSerializer.Serialize(new[] { Host, ServerHost }.Where(x => x != ""));
            scriptId = await cw.AddScriptToExecuteOnDocumentCreatedAsync("if(" + hosts + ".includes(location.host)){if(window===top){window.rpDevice=" + d.ToJsonString() +
                ";rpDevice.online=location.host!==" + JsonSerializer.Serialize(Host) + "}else if(location.pathname.startsWith('/pc/'))window.rpLocalHosts=" + map.ToJsonString() + "}");
        }

        // ---------- Anfragen, die dieser PC beantwortet ----------
        CoreWebView2WebResourceResponse Reply(int code, byte[] data, string type, string cache = "no-store") =>
            cw.Environment.CreateWebResourceResponse(new MemoryStream(data), code, code < 400 ? "OK" : "Error", "Content-Type: " + type + "\r\nCache-Control: " + cache + "\r\nX-Content-Type-Options: nosniff");
        CoreWebView2WebResourceResponse Reply(int code, JsonNode j) => Reply(code, Encoding.UTF8.GetBytes(j.ToJsonString()), "application/json; charset=utf-8");

        /// <summary>Fremde eingebettete Seiten dürfen hier nichts auslösen.</summary>
        static bool Strange(CoreWebView2WebResourceRequest r, Uri u)
        {
            var h = r.Headers;
            if (h.Contains("Origin") && !(Uri.TryCreate(h.GetHeader("Origin"), UriKind.Absolute, out var o) && o.Authority == u.Authority)) return true;
            if (h.Contains("Sec-Fetch-Site") && h.GetHeader("Sec-Fetch-Site") is var s && s != "same-origin" && s != "none") return true;
            // Ein Formular einer anderen Seite kann kein JSON schicken, ohne vorher zu fragen
            return r.Method.ToUpperInvariant() == "POST" && !(h.Contains("Content-Type") && h.GetHeader("Content-Type").Contains("json"));
        }

        async void OnRequest(object sender, CoreWebView2WebResourceRequestedEventArgs e)
        {
            if (!Uri.TryCreate(e.Request.Uri, UriKind.Absolute, out var u) || !Mine(u)) return;
            string p = u.AbsolutePath; bool own = u.Authority == Host;
            if (!own && !p.StartsWith("/pc/") && !p.StartsWith("/x/local/")) return;
            if (Strange(e.Request, u) && !(own && p == "/")) { e.Response = Reply(403, new JsonObject { ["error"] = "Anfrage von einer fremden Seite abgelehnt" }); return; }
            if (p.StartsWith("/pc/")) { lfs.Answer(e, new Uri("https://" + LocalFs.OfflineHost + p.Substring(3) + u.Query)); return; }
            var d = e.GetDeferral();
            try { e.Response = p.StartsWith("/x/") ? await Data(e.Request, u, p, own) : Page(p); }
            catch (Exception ex) { e.Response = Reply(500, new JsonObject { ["error"] = ex.Message }); }
            finally { d.Complete(); }
        }

        static readonly System.Text.RegularExpressions.Regex BgName = new System.Text.RegularExpressions.Regex("^[0-9a-f]{32}\\.jpg$");

        async Task<CoreWebView2WebResourceResponse> Data(CoreWebView2WebResourceRequest r, Uri u, string p, bool own)
        {
            string m = r.Method.ToUpperInvariant();
            async Task<byte[]> Body()
            {
                var ms = new MemoryStream(); if (r.Content != null) await r.Content.CopyToAsync(ms);
                return ms.Length < 24 << 20 ? ms.ToArray() : throw new Exception("Zu groß");
            }
            if (!own)
            {   // Die Seite vom Server gibt Einstellungen und Hintergrund für unterwegs mit
                Directory.CreateDirectory(Keep);
                if (m == "POST" && p == "/x/local/prefs")
                {
                    var b = await Body();
                    if (JsonNode.Parse(b) is not JsonObject) throw new Exception("Ungültig");
                    File.WriteAllBytes(Path.Combine(Keep, "prefs.json"), b);
                    return Reply(200, new JsonObject { ["ok"] = true });
                }
                string bg = p.StartsWith("/x/local/bg/") ? p.Substring(12) : "";
                if (m == "PUT" && BgName.IsMatch(bg))
                {
                    File.WriteAllBytes(Path.Combine(Keep, bg), await Body());
                    foreach (var f in new DirectoryInfo(Keep).GetFiles("*.jpg").OrderByDescending(x => x.LastWriteTime).Skip(12)) f.Delete();
                    return Reply(200, new JsonObject { ["ok"] = true });
                }
                return Reply(404, new JsonObject());
            }
            if (p == "/x/me") return Reply(200, new JsonObject { ["in"] = false, ["ready"] = false, ["offline"] = true, ["ha"] = "" });
            if (p == "/x/icons")
            {
                if (icons == null) { using var gz = new GZipStream(File.OpenRead(Path.Combine(StartDir, "mdi.json.gz")), CompressionMode.Decompress); icons = JsonNode.Parse(gz) as JsonObject; }
                var o = new JsonObject();
                foreach (var n in (System.Web.HttpUtility.ParseQueryString(u.Query)["n"] ?? "").Split(',').Distinct().Take(200)) if (n != "") o[n] = icons[n]?.ToString() ?? "";
                return Reply(200, o);
            }
            if (p.StartsWith("/x/bg/") && BgName.IsMatch(p.Substring(6)) && File.Exists(Path.Combine(Keep, p.Substring(6))))
                return Reply(200, File.ReadAllBytes(Path.Combine(Keep, p.Substring(6))), "image/jpeg", "max-age=86400");
            return Reply(404, new JsonObject { ["error"] = "Dafür brauchst du deinen Server" });
        }

        CoreWebView2WebResourceResponse Page(string p)
        {
            string root = Path.GetFullPath(Path.Combine(StartDir, "web")) + Path.DirectorySeparatorChar;
            string full = Path.GetFullPath(Path.Combine(root, p == "/" ? "index.html" : Uri.UnescapeDataString(p).TrimStart('/').Replace('/', '\\')));
            if (!full.StartsWith(root, StringComparison.OrdinalIgnoreCase) || !File.Exists(full)) return Reply(404, Encoding.UTF8.GetBytes("nicht gefunden"), "text/plain; charset=utf-8");
            string type = Path.GetExtension(full).ToLowerInvariant() switch { ".html" => "text/html; charset=utf-8", ".js" => "text/javascript; charset=utf-8", ".css" => "text/css; charset=utf-8", ".svg" => "image/svg+xml", ".woff2" => "font/woff2", ".webmanifest" => "application/manifest+json", _ => "application/octet-stream" };
            var data = File.ReadAllBytes(full);
            if (p == "/")
            {   // gleiche Einstellungen wie auf dem Server, bevor die Seite startet
                string prefs = ""; try { prefs = JsonNode.Parse(File.ReadAllText(Path.Combine(Keep, "prefs.json"))).ToJsonString(); } catch { }
                // ToJsonString schreibt „<“ als \u003C, der Text kann also kein Skript beenden
                if (prefs != "") data = Encoding.UTF8.GetBytes(Encoding.UTF8.GetString(data).Replace("</head>", "<script>{const p=" + prefs + ",s=JSON.stringify(p);try{if(localStorage.getItem('von-server')!==s){for(const k in p)localStorage.setItem(k,JSON.stringify(p[k]));localStorage.setItem('von-server',s)}}catch{}}</script></head>"));
            }
            return Reply(200, data, type, "no-cache");
        }

        // ---------- Nachrichten der Seite ----------
        async void OnMessage(CoreWebView2WebMessageReceivedEventArgs e, bool page)
        {
            JsonNode m; try { m = JsonNode.Parse(e.WebMessageAsJson); } catch { return; }
            string cmd = m?["cmd"]?.ToString();
            try
            {
                if (cmd == "start" && page) { await Switch(m?["do"]?.ToString(), m?["url"]?.ToString()); return; }
                if (page) return;
                switch (cmd)
                {
                    case "open": case "show": await FileOpener.Open(m, cmd == "show"); break;
                    case "admin": AppMain.Tray?.OpenAdmin(); break;
                    case "files": AppMain.Tray?.OpenFiles(m?["root"]?.ToString(), m?["path"]?.ToString()); break;
                    case "devcancel": LocalJobs.Cancel(m?["id"]?.ToString()); break;
                    case "devpause": LocalJobs.Pause(m?["id"]?.ToString(), true); break;
                    case "devresume": LocalJobs.Pause(m?["id"]?.ToString(), false); break;
                    case "devclear": LocalJobs.ClearDone(); break;
                    case "devjobs": LocalJobs.Push(); break;
                    case "offline":
                        var paths = (m?["paths"]?.AsArray() ?? new JsonArray()).Select(x => x?.ToString()).ToList();
                        if (m?["on"]?.GetValue<bool>() == false) Offline.Remove(m?["root"]?.ToString(), paths);
                        else await Offline.Make(m?["root"]?.ToString(), paths, m?["pinned"]?.GetValue<bool>() == true);
                        InFrames("window.fmReloadAll&&fmReloadAll()"); break;
                }
            }
            catch (Exception ex) { AppMain.Tray?.Info("RAIDPool", ex.Message); }
        }

        async Task Switch(string what, string url)
        {
            if (busy) return;
            busy = true;
            try
            {
                if (what == "lost") { if (!offline && !await Probe(AppMain.Settings.StartUrl)) Go(false); return; }
                if (what == "link")
                {
                    url = (url ?? "").Trim().TrimEnd('/');
                    if (!Uri.TryCreate(url, UriKind.Absolute, out var u) || u.Scheme != "https" || u.UserInfo != "") { await Js("rpNoServer('Bitte eine Adresse mit https:// eingeben')"); return; }
                    string c = u.GetLeftPart(UriPartial.Authority);
                    if (!await Probe(c)) { await Js("rpNoServer('Dort antwortet keine RAIDPool-Startseite')"); return; }
                    await Use(c); Go(true); return;
                }
                if (what == "online") { if (await Find()) Go(true); else await Js("window.rpNoServer&&rpNoServer()"); }
            }
            finally { busy = false; }
        }

        FormBorderStyle border; FormWindowState state; bool full;
        void Full(bool on)
        {
            if (on == full) return;
            full = on;
            if (on) { border = FormBorderStyle; state = WindowState; WindowState = FormWindowState.Normal; FormBorderStyle = FormBorderStyle.None; WindowState = FormWindowState.Maximized; }
            else { FormBorderStyle = border; WindowState = state; }
        }

        protected override void WndProc(ref Message m)
        {
            base.WndProc(ref m);
            if (m.Msg == 0x1A && IsHandleCreated) Dwm.Apply(Handle);
        }

        // ---------- Selbsttest beim Bauen: öffnet die mitgelieferte Seite, klickt sich durch und macht Bilder ----------
        public async Task<bool> SelfTest(string dir)
        {
            Directory.CreateDirectory(dir);
            var log = new StringBuilder(); bool ok = true; int shot = 0;
            void Is(string t, bool v, string more = "") { ok &= v; log.AppendLine((v ? "ok   " : "FEHL ") + t + (more == "" ? "" : "  " + more)); }
            async Task Shot(string n) { try { using var f = File.Create(Path.Combine(dir, $"{++shot:00}-{n}.png")); await cw.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, f); } catch (Exception e) { log.AppendLine("Bild: " + e.Message); } }
            async Task<bool> Until(string js, int sec = 25) { for (int i = 0; i < sec * 4; i++) { if (await Js("!!(" + js + ")") == "true") return true; await Task.Delay(250); } return false; }
            try
            {
                for (int i = 0; i < 160 && web.CoreWebView2 == null; i++) await Task.Delay(250);
                Is("Startseite geladen", await Until("document.querySelector('#dock .di')&&document.body.classList.contains('alone')&&document.querySelector('#chips .chip')", 40));
                await Task.Delay(2500); await Shot("start"); Is("Symbole da", await Until("!document.querySelector('#dock path[data-i]')", 6));
                await Js("document.querySelector('#dock [data-go=machines]')?.click()"); Is("Hinweis ohne Server", await Until("document.querySelector('#toasts .toast')", 5));
                await Js("document.querySelector('#dock [data-go=photos]').click()"); Is("Bilder dieses PCs", await Until("[...document.querySelectorAll('.v-photos .wl img')].some(x=>x.naturalWidth)"), await Js("document.querySelectorAll('.v-photos .wl button').length"));
                await Task.Delay(1200); await Shot("fotos");
                await Js("document.querySelector('#dock [data-go=media]').click()"); Is("Medien", await Until("document.querySelector('.v-media .fc,.v-media .empty')")); await Task.Delay(900); await Shot("medien");
                await Js("document.querySelector('#dock [data-go=files]').click()");
                Is("Dateimanager im Fenster", await Until("document.querySelector('.v-files iframe')?.contentDocument?.querySelectorAll('.fm-side .fm-tn').length>4", 40)); await Task.Delay(1500); await Shot("dateien");
                Is("Brücke im Rahmen", await Js("!!document.querySelector('.v-files iframe').contentWindow.rpHost") == "true" && frames.Count > 0, "Rahmen: " + frames.Count);
                await Js("window.__s=0;fetch('/pc/api/fm/mkdir',{method:'POST',body:'{}'}).then(r=>{__s=r.status})"); Is("Schreiben ohne JSON abgelehnt", await Until("window.__s===403", 6), await Js("window.__s"));
                await Js("document.querySelector('#q').focus();document.dispatchEvent(new KeyboardEvent('keydown',{key:'k',ctrlKey:true,bubbles:true}));document.querySelector('#q').value='testrechnung';document.querySelector('#q').dispatchEvent(new Event('input',{bubbles:true}))");
                Is("Suche auf dem PC", await Until("document.querySelector('#res [data-a=dvhit]')")); await Task.Delay(700); await Shot("suche");

                // Zweiter Teil: Seite von einem (nachgestellten) Server, dann fällt er aus
                using var srv = new System.Net.HttpListener(); srv.Prefixes.Add("http://localhost:18790/"); srv.Start();
                _ = Task.Run(async () =>
                {
                    while (srv.IsListening)
                    {
                        System.Net.HttpListenerContext c; try { c = await srv.GetContextAsync(); } catch { return; }
                        string path = c.Request.Url.AbsolutePath, file = Path.Combine(StartDir, "web", path == "/" ? "index.html" : path.TrimStart('/').Replace('/', '\\'));
                        try
                        {
                            byte[] b; if (path == "/x/me") { b = Encoding.UTF8.GetBytes("{\"in\":false,\"ready\":false,\"ha\":\"\",\"version\":\"\"}"); c.Response.ContentType = "application/json"; }
                            else if (File.Exists(file)) { b = File.ReadAllBytes(file); c.Response.ContentType = Path.GetExtension(file) switch { ".js" => "text/javascript", ".css" => "text/css", ".html" => "text/html", ".svg" => "image/svg+xml", _ => "application/octet-stream" }; }
                            else { c.Response.StatusCode = 404; b = new byte[0]; }
                            c.Response.OutputStream.Write(b, 0, b.Length); c.Response.Close();
                        }
                        catch { }
                    }
                });
                await Use("http://localhost:18790"); Is("Server gefunden", await Find()); Go(true);
                string roots = "(()=>{if(!window.rpDevice?.online)return 0;if(!window.__r){window.__r=1;fetch('/pc/api/fm/roots').then(r=>r.json()).then(j=>{__r=j.roots.length>3?2:3},()=>{__r=4})}return __r===2})()";
                Is("Seite vom Server mit Dateien dieses PCs", await Until(roots, 40), await Js("window.__r"));
                Is("Hält die Seite bereit", await Until("navigator.serviceWorker.controller||(navigator.serviceWorker.ready.then(()=>{window.__sw=1}),window.__sw)", 20));
                cw.Reload(); await Task.Delay(1500); Is("Dasselbe nach dem Neuladen", await Until(roots, 40), await Js("[window.__r,!!navigator.serviceWorker.controller].join()"));
                await Js("window.__p=0;fetch('/x/local/prefs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({set:{design:'frosted_light',paper:'0123456789abcdef0123456789abcdef.jpg'},name:'Max </script> Test'})}).then(r=>{__p+=r.ok});const c=document.createElement('canvas');c.width=1280;c.height=720;const x=c.getContext('2d');x.fillStyle='#c4654c';x.fillRect(0,0,1280,720);x.fillStyle='#2b62c9';x.fillRect(0,360,1280,360);c.toBlob(async b=>{const r=await fetch('/x/local/bg/0123456789abcdef0123456789abcdef.jpg',{method:'PUT',body:b});window.__p+=r.ok},'image/jpeg')");
                Is("Einstellungen und Hintergrund übernommen", await Until("window.__p===2", 10), await Js("window.__p"));
                srv.Stop(); await Js("window.chrome.webview.postMessage({cmd:'start',do:'lost'})");
                Is("Wechselt ohne Server", await Until("window.rpDevice&&!rpDevice.online&&document.querySelector('#chips .chip')", 40));
                Is("Gleiche Einstellungen", await Until("JSON.parse(localStorage.getItem('set')).design==='frosted_light'&&JSON.parse(localStorage.getItem('name')).includes('</script>')", 5)); await Task.Delay(2500); await Shot("nach-ausfall");
            }
            catch (Exception e) { Is("Ablauf", false, e.ToString()); }
            File.WriteAllText(Path.Combine(dir, "ergebnis.txt"), log.ToString());
            return ok;
        }
    }
}
