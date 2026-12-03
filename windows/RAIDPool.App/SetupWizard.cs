using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Net.Http;
using System.Reflection;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace RAIDPoolApp
{
    /// <summary>„RAIDPool einrichten“ – Erste Schritte: Server finden, koppeln, unterwegs, Einstellungen, Optik.
    /// Folgt hell/dunkel und Akzentfarbe von Windows, auch live.</summary>
    public class SetupWizard : Form
    {
        readonly WebView2 web = new WebView2 { Dock = DockStyle.Fill };
        readonly int startStep;
        public bool MapDrives { get; private set; }
        bool pairedNow;
        static readonly HttpClient http = new HttpClient { Timeout = TimeSpan.FromSeconds(4) };

        public SetupWizard(int start = 0)
        {
            startStep = start;
            Text = "RAIDPool einrichten";
            Icon = AppMain.AppIcon;
            AutoScaleMode = AutoScaleMode.Dpi;
            ClientSize = new Size(LogicalToDeviceUnits(860), LogicalToDeviceUnits(580));
            MinimumSize = new Size(LogicalToDeviceUnits(720), LogicalToDeviceUnits(520));
            StartPosition = FormStartPosition.CenterScreen;
            MaximizeBox = false;
            BackColor = WinTheme.Dark ? Color.FromArgb(32, 32, 32) : Color.FromArgb(243, 243, 243);
            web.DefaultBackgroundColor = BackColor;
            Controls.Add(web);
            HandleCreated += (_, __) => Dwm.Apply(Handle);
            Load += async (_, __) => await Init();
        }

        /// <summary>Assistent zeigen; fällt auf das einfache Fenster zurück, wenn WebView2 fehlt.</summary>
        public static bool Run(int start, out bool mapDrives)
        {
            mapDrives = false;
            try
            {
                using var w = new SetupWizard(start);
                var r = w.ShowDialog();
                mapDrives = w.MapDrives;
                if (r == DialogResult.OK || w.pairedNow) return true;   // nach dem Koppeln geschlossen: trotzdem verbunden
                if (r == DialogResult.Ignore) return false;   // „Später koppeln“
                if (r != DialogResult.Abort) return false;
            }
            catch { }
            using var p = new PairForm();
            return p.ShowDialog() == DialogResult.OK;
        }

        async Task Init()
        {
            try
            {
                var env = await CoreWebView2Environment.CreateAsync(null,
                    Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "RAIDPool", "WebView"));
                await web.EnsureCoreWebView2Async(env);
            }
            catch { DialogResult = DialogResult.Abort; Close(); return; }
            var cw = web.CoreWebView2;
            cw.Settings.AreDefaultContextMenusEnabled = false;
            cw.Settings.IsStatusBarEnabled = false;
            cw.Settings.AreDevToolsEnabled = false;
            cw.Settings.IsZoomControlEnabled = false;
            cw.WebMessageReceived += OnMessage;
            string html;
            var asm = Assembly.GetExecutingAssembly();
            using (var s = asm.GetManifestResourceStream(asm.GetManifestResourceNames().First(n => n.EndsWith("wizard.html"))))
            using (var r = new StreamReader(s)) html = r.ReadToEnd();
            cw.NavigateToString(html);
        }

        void Send(object o)
        {
            try { web.CoreWebView2?.PostWebMessageAsJson(JsonSerializer.Serialize(o)); } catch { }
        }

        void PushTheme() => Send(new { type = "theme", dark = WinTheme.Dark, accent = WinTheme.Accent });

        protected override void WndProc(ref Message m)
        {
            base.WndProc(ref m);
            if (m.Msg == 0x1A) { PushTheme(); Dwm.Apply(Handle); BackColor = WinTheme.Dark ? Color.FromArgb(32, 32, 32) : Color.FromArgb(243, 243, 243); }   // WM_SETTINGCHANGE
        }

        static string Clip()
        {
            try { return Clipboard.ContainsText() ? Clipboard.GetText() : ""; } catch { return ""; }
        }

        async void OnMessage(object sender, CoreWebView2WebMessageReceivedEventArgs e)
        {
            JsonNode m;
            try { m = JsonNode.Parse(e.WebMessageAsJson); } catch { return; }
            var s = AppMain.Settings;
            switch (m?["cmd"]?.ToString())
            {
                case "ready":
                    PushTheme();
                    var clip = Clip();
                    Send(new
                    {
                        type = "init", start = startStep, name = s.DeviceName, local = s.LocalUrl, pub = s.PublicUrl, look = s.Look, ha = s.HaUrl, haok = Ha.Ready(s),
                        opts = new { autostart = s.Autostart, ctx = s.ContextMenu, thumbs = s.ExplorerThumbs, drives = false, defmgr = s.DefaultFileManager },
                        clip = clip.Contains("/app/qr?c=") ? clip.Trim() : ""
                    });
                    break;
                case "clip":
                    Send(new { type = "clip", text = Clip() });
                    break;
                case "discover":
                    {
                        var list = await Discovery.Find(1500);
                        Send(new
                        {
                            type = "found",
                            servers = list.Select(x => new { name = x?["name"]?.ToString(), url = Api.Norm(x?["url"]?.ToString()), version = x?["version"]?.ToString(), @public = x?["public"]?.ToString(), ha_url = x?["ha_url"]?.ToString() }).ToArray()
                        });
                        break;
                    }
                case "check":
                case "checkpub":
                    {
                        string url = Api.Norm(m?["url"]?.ToString());
                        bool ok = false; string name = "", ver = "", pubu = "", hau = "";
                        try
                        {
                            var j = JsonNode.Parse(await http.GetStringAsync(url + "/app/ping"));
                            ok = j?["app"]?.ToString() == "RAIDPool"; name = j?["server"]?.ToString(); ver = j?["version"]?.ToString();
                            pubu = j?["public"]?.ToString() ?? ""; hau = j?["ha_url"]?.ToString() ?? "";
                            if (ok && !string.IsNullOrEmpty(j?["ingress"]?.ToString())) { s.HaIngress = j["ingress"].ToString(); s.HaSlug = j?["slug"]?.ToString() ?? s.HaSlug; }
                        }
                        catch { }
                        Send(new { type = m?["cmd"]?.ToString(), ok, url, name, version = ver, pub = pubu, ha = hau });
                        break;
                    }
                case "setpub":
                    s.PublicUrl = Api.Norm(m?["url"]?.ToString()); s.Save();
                    break;
                case "pair":
                    {
                        string l = Api.Norm(m?["local"]?.ToString()), p = Api.Norm(m?["pub"]?.ToString()), code = m?["code"]?.ToString(), name = m?["name"]?.ToString();
                        if (string.IsNullOrWhiteSpace(name)) name = Environment.MachineName;
                        string err = "Keine Adresse – bitte im vorigen Schritt den Server wählen.";
                        foreach (var b in new[] { l, p }.Where(x => x.Length > 0))
                        {
                            try
                            {
                                var r = await Api.Pair(b, code, name);
                                s.LocalUrl = l; s.PublicUrl = p; s.Token = r?["token"]?.ToString(); s.DeviceName = name;
                                s.Server = r?["server"]?.ToString() ?? s.Server;
                                s.Save();
                                await AppMain.Api.Resolve(true);
                                pairedNow = true;
                                Send(new { type = "paired", ok = true, server = s.Server, local = l });
                                return;
                            }
                            catch (Exception ex)
                            {
                                err = ex.Message.Contains("Code") ? "Der Code stimmt nicht oder ist abgelaufen. In RAIDPool einfach erneut „Gerät koppeln“ tippen und den neuen Code eingeben."
                                    : ex.Message.Contains("Versuche") ? ex.Message : ex.Message;
                                if (ex.Message.Contains("Code") || ex.Message.Contains("Versuche")) break;
                            }
                        }
                        Send(new { type = "paired", ok = false, error = err });
                        break;
                    }
                case "halogin":
                    try
                    {
                        bool ok = await Ha.Login(m?["url"]?.ToString(), s);
                        await AppMain.Api.Resolve(true);
                        Send(new { type = "halogin", ok, url = s.HaUrl, error = ok ? null : "Anmeldung abgebrochen" });
                    }
                    catch (Exception ex) { Send(new { type = "halogin", ok = false, error = ex.Message }); }
                    break;
                case "pairha":
                    try
                    {
                        string name = m?["name"]?.ToString();
                        if (string.IsNullOrWhiteSpace(name)) name = Environment.MachineName;
                        if (!await Ha.Login(m?["url"]?.ToString(), s)) throw new Exception("Anmeldung abgebrochen");
                        var r = await Ha.Pair(s, name);
                        s.Token = r?["token"]?.ToString(); s.DeviceName = name; s.Server = r?["server"]?.ToString() ?? s.Server;
                        s.Save();
                        await AppMain.Api.Resolve(true);
                        pairedNow = true;
                        Send(new { type = "hapaired", ok = true, url = s.HaUrl, server = s.Server });
                    }
                    catch (Exception ex) { Send(new { type = "hapaired", ok = false, error = ex.Message }); }
                    break;
                case "openweb":
                    {
                        var u = Api.Norm(m?["url"]?.ToString());
                        if (u.Length > 0) Util.Shell(u.Replace(":5010", ":8123"));
                        break;
                    }
                case "later":
                    // ohne Server weitermachen: Dateimanager für diesen PC, koppeln später über das Tray-Symbol
                    s.PairLater = true; s.Save();
                    DialogResult = DialogResult.Ignore; Close();
                    break;
                case "finish":
                    {
                        var o = m?["opts"];
                        var dn = m?["name"]?.ToString();
                        if (!string.IsNullOrWhiteSpace(dn)) s.DeviceName = dn.Trim();
                        s.Look = m?["look"]?.ToString() == "raidpool" ? "raidpool" : "windows";
                        s.Autostart = o?["autostart"]?.GetValue<bool>() ?? true;
                        s.ContextMenu = o?["ctx"]?.GetValue<bool>() ?? true;
                        s.ExplorerThumbs = o?["thumbs"]?.GetValue<bool>() ?? true;
                        s.DefaultFileManager = o?["defmgr"]?.GetValue<bool>() ?? false;
                        MapDrives = o?["drives"]?.GetValue<bool>() ?? false;
                        s.Save();
                        DialogResult = DialogResult.OK;
                        Close();
                        break;
                    }
            }
        }
    }
}
