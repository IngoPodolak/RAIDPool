using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Text.Json.Nodes;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace RAIDPoolApp
{
    static class Ui
    {
        public static bool Dark => WinTheme.Dark;
        public static Color Bg => Dark ? Color.FromArgb(32, 32, 32) : Color.FromArgb(243, 243, 243);
        public static Color Card => Dark ? Color.FromArgb(43, 43, 43) : Color.White;
        public static Color Fg => Dark ? Color.White : Color.FromArgb(27, 27, 27);
        public static Color Mu => Dark ? Color.FromArgb(197, 197, 197) : Color.FromArgb(97, 97, 97);
        public static Color Accent => ColorTranslator.FromHtml(WinTheme.Accent);
        public static Font Font(float size = 10f, FontStyle st = FontStyle.Regular)
        {
            foreach (var n in new[] { "Segoe UI Variable Text", "Segoe UI" })
            {
                var f = new Font(n, size, st);
                if (f.Name == n) return f;
            }
            return new Font(FontFamily.GenericSansSerif, size, st);
        }
    }

    /// <summary>Erster Start: mit dem Server koppeln. RAIDPool im Heimnetz wird automatisch gesucht;
    /// alternativ Adresse/IP von Hand oder den Link aus dem QR-Code einfügen.</summary>
    public class PairForm : Form
    {
        readonly TextBox local = new TextBox(), pub = new TextBox(), code = new TextBox(), name = new TextBox();
        readonly ComboBox found = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList };
        readonly Label err = new Label { AutoSize = false, Height = 40, ForeColor = Color.IndianRed };
        readonly Label searching = new Label { AutoSize = false, Height = 18 };
        List<JsonNode> servers = new List<JsonNode>();

        public PairForm()
        {
            Text = "RAIDPool verbinden";
            Icon = AppMain.AppIcon;
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = MinimizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            AutoScaleMode = AutoScaleMode.Dpi;
            AutoSize = true; AutoSizeMode = AutoSizeMode.GrowAndShrink;
            BackColor = Ui.Bg; ForeColor = Ui.Fg; Font = Ui.Font();
            var s = AppMain.Settings;
            local.Text = s.LocalUrl;
            pub.Text = s.PublicUrl;
            name.Text = s.DeviceName;
            // Aufbau mit automatischer Höhe – nichts wird bei 125/150 % Skalierung abgeschnitten
            var t = new TableLayoutPanel { ColumnCount = 1, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, Padding = new Padding(18, 14, 18, 14), Dock = DockStyle.Fill };
            int W = LogicalToDeviceUnits(440);
            Label L(string text, bool hint = false) => new Label { Text = text, AutoSize = true, MaximumSize = new Size(W, 0), ForeColor = hint ? Ui.Mu : Ui.Fg, Font = hint ? Ui.Font(8.5f) : Ui.Font(), Margin = new Padding(0, hint ? 2 : 10, 0, 0) };
            void Row(string label, Control c, string hint = null)
            {
                t.Controls.Add(L(label));
                c.Width = W; c.Margin = new Padding(0, 4, 0, 0);
                t.Controls.Add(c);
                if (hint != null) t.Controls.Add(L(hint, true));
            }
            t.Controls.Add(L("Gefunden im Heimnetz"));
            var fr = new FlowLayoutPanel { AutoSize = true, WrapContents = false, Margin = new Padding(0, 4, 0, 0) };
            found.Width = W - LogicalToDeviceUnits(110); found.Margin = new Padding(0, 1, 8, 0);
            var again = new Button { Text = "Suchen", AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, Padding = new Padding(10, 2, 10, 2), FlatStyle = FlatStyle.Flat, Margin = new Padding(0) };
            again.Click += async (_, __) => await Search();
            fr.Controls.Add(found); fr.Controls.Add(again);
            t.Controls.Add(fr);
            searching.AutoSize = true; searching.MaximumSize = new Size(W, 0); searching.ForeColor = Ui.Mu; searching.Font = Ui.Font(8.5f); searching.Margin = new Padding(0, 3, 0, 0);
            t.Controls.Add(searching);
            found.SelectedIndexChanged += (_, __) =>
            {
                if (found.SelectedIndex < 0 || found.SelectedIndex >= servers.Count) return;
                local.Text = servers[found.SelectedIndex]?["url"]?.ToString() ?? "";
                var p = servers[found.SelectedIndex]?["public"]?.ToString();
                if (!string.IsNullOrEmpty(p)) pub.Text = p;
            };
            Row("Adresse im Heimnetz (Name oder IP)", local, "z. B. 192.168.1.5 – Port 5010 wird ergänzt; wird oben automatisch eingetragen");
            Row("Adresse für unterwegs (optional)", pub, "z. B. https://nas.example.de über den Cloudflare-Tunnel");
            Row("Kopplungscode oder Link aus dem QR-Code", code, "In RAIDPool: Freigaben → „Windows-App und Handy“ → „Gerät koppeln“");
            Row("Name dieses Geräts", name);
            err.AutoSize = true; err.MaximumSize = new Size(W, 0); err.Margin = new Padding(0, 10, 0, 0);
            t.Controls.Add(err);
            var ok = new Button { Text = "Verbinden", AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, Padding = new Padding(14, 4, 14, 4), BackColor = Ui.Accent, ForeColor = Color.White, FlatStyle = FlatStyle.Flat, Margin = new Padding(0, 0, 8, 0) };
            var cancel = new Button { Text = "Abbrechen", AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, Padding = new Padding(14, 4, 14, 4), FlatStyle = FlatStyle.Flat, DialogResult = DialogResult.Cancel, Margin = new Padding(0) };
            ok.FlatAppearance.BorderSize = 0;
            ok.Click += async (_, __) => await Connect(ok);
            code.TextChanged += (_, __) => FromLink(code.Text);
            var br = new FlowLayoutPanel { AutoSize = true, FlowDirection = FlowDirection.RightToLeft, Width = W, Anchor = AnchorStyles.Right, Margin = new Padding(0, 16, 0, 0) };
            br.Controls.Add(cancel); br.Controls.Add(ok);
            t.Controls.Add(br);
            Controls.Add(t);
            AcceptButton = ok; CancelButton = cancel;
            HandleCreated += (_, __) => Dwm.Apply(Handle);
            Shown += async (_, __) =>
            {
                try { if (Clipboard.ContainsText() && Clipboard.GetText().Contains("/app/qr?c=")) code.Text = Clipboard.GetText().Trim(); } catch { }
                await Search();
            };
        }

        /// <summary>Link aus dem QR-Code (…/app/qr?c=123456) → Adresse und Code.</summary>
        void FromLink(string t)
        {
            t = (t ?? "").Trim();
            int i = t.IndexOf("/app/qr?c=", StringComparison.OrdinalIgnoreCase);
            if (i < 0) return;
            string b = t.Substring(0, i), c = new string(t.Substring(i + 10).TakeWhile(char.IsDigit).ToArray());
            if (b.StartsWith("https://", StringComparison.OrdinalIgnoreCase)) pub.Text = b; else local.Text = b;
            code.Text = c;
        }

        async Task Search()
        {
            searching.Text = "Suche RAIDPool im Heimnetz …";
            servers = await Discovery.Find();
            found.Items.Clear();
            foreach (var x in servers) found.Items.Add($"{x?["name"]}  ·  {x?["url"]}  (Version {x?["version"]})");
            if (servers.Count > 0)
            {
                searching.Text = servers.Count == 1 ? "1 RAIDPool gefunden." : $"{servers.Count} RAIDPool gefunden.";
                if (string.IsNullOrEmpty(local.Text) || servers.Count == 1) found.SelectedIndex = 0;
            }
            else searching.Text = "Nichts gefunden. In RAIDPool unter Freigaben → „Windows-App und Handy“ auf „Gerät koppeln“ tippen – danach „Suchen“. Oder die IP unten eintragen.";
        }

        async Task Connect(Button ok)
        {
            err.Text = "";
            ok.Enabled = false;
            try
            {
                string l = Api.Norm(local.Text), p = Api.Norm(pub.Text);
                Exception last = null;
                foreach (var b in new[] { l, p }.Where(x => x.Length > 0))
                {
                    try
                    {
                        var r = await Api.Pair(b, code.Text.Trim(), name.Text.Trim());
                        var s = AppMain.Settings;
                        s.LocalUrl = l; s.PublicUrl = p; s.Token = r?["token"]?.ToString(); s.DeviceName = name.Text.Trim();
                        s.Server = r?["server"]?.ToString() ?? s.Server;
                        s.Save();
                        await AppMain.Api.Resolve(true);
                        DialogResult = DialogResult.OK;
                        Close();
                        return;
                    }
                    catch (Exception e) { last = e; if (e.Message.Contains("Code")) break; }
                }
                err.Text = "Verbinden nicht möglich: " + (last?.Message ?? "keine Adresse angegeben");
            }
            finally { ok.Enabled = true; }
        }
    }

    /// <summary>Kennwort für ein verschlüsseltes Archiv abfragen.</summary>
    public class PasswordForm : Form
    {
        readonly TextBox pw = new TextBox { UseSystemPasswordChar = true };

        PasswordForm(string file, bool wrong)
        {
            Text = "Kennwort nötig";
            Icon = AppMain.AppIcon;
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = MinimizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            TopMost = true;
            ClientSize = new Size(380, 150);
            BackColor = Ui.Bg; ForeColor = Ui.Fg; Font = Ui.Font();
            Controls.Add(new Label { Text = (wrong ? "Das Kennwort war falsch. " : "") + $"„{file}“ ist verschlüsselt.", Left = 16, Top = 14, Width = 350, Height = 40 });
            pw.Left = 16; pw.Top = 58; pw.Width = 348; Controls.Add(pw);
            var ok = new Button { Text = "Entpacken", Left = 174, Top = 104, Width = 90, Height = 30, BackColor = Ui.Accent, ForeColor = Color.White, FlatStyle = FlatStyle.Flat, DialogResult = DialogResult.OK };
            var cancel = new Button { Text = "Abbrechen", Left = 274, Top = 104, Width = 90, Height = 30, FlatStyle = FlatStyle.Flat, DialogResult = DialogResult.Cancel };
            ok.FlatAppearance.BorderSize = 0;
            Controls.Add(ok); Controls.Add(cancel);
            AcceptButton = ok; CancelButton = cancel;
            HandleCreated += (_, __) => Dwm.Apply(Handle);
        }

        public static string Ask(string file, bool wrong)
        {
            using var f = new PasswordForm(file, wrong);
            return f.ShowDialog() == DialogResult.OK ? f.pw.Text : null;
        }
    }

    /// <summary>Schnellsuche (Win+Umschalt+F): Namen und Dokumentinhalte aus dem RAIDPool-Index.</summary>
    public class SearchForm : Form
    {
        readonly TextBox box = new TextBox();
        readonly ListBox list = new ListBox();
        readonly Label hint = new Label();
        readonly Timer debounce = new Timer { Interval = 250 };
        List<JsonNode> items = new List<JsonNode>();
        int gen;

        public SearchForm()
        {
            FormBorderStyle = FormBorderStyle.None;
            ShowInTaskbar = false;
            TopMost = true;
            StartPosition = FormStartPosition.Manual;
            Size = new Size(680, 460);
            BackColor = Ui.Bg; ForeColor = Ui.Fg; KeyPreview = true;
            Padding = new Padding(14);
            box.Font = Ui.Font(14f); box.BorderStyle = BorderStyle.None; box.BackColor = Ui.Card; box.ForeColor = Ui.Fg;
            box.SetBounds(26, 24, 628, 30);
            var boxBg = new Panel { Left = 14, Top = 14, Width = 652, Height = 46, BackColor = Ui.Card };
            Controls.Add(box); Controls.Add(boxBg);
            list.SetBounds(14, 70, 652, 352);
            list.BorderStyle = BorderStyle.None; list.BackColor = Ui.Bg; list.ForeColor = Ui.Fg;
            list.DrawMode = DrawMode.OwnerDrawFixed; list.ItemHeight = 44; list.IntegralHeight = false;
            list.DrawItem += DrawItem;
            list.DoubleClick += (_, __) => OpenSel(false);
            Controls.Add(list);
            hint.SetBounds(14, 428, 652, 20); hint.ForeColor = Ui.Mu; hint.Font = Ui.Font(8.5f);
            hint.Text = "Enter öffnet · Strg+Enter zeigt im Ordner · Alt+Enter in RAIDPool · Esc schließt";
            Controls.Add(hint);
            box.TextChanged += (_, __) => { debounce.Stop(); debounce.Start(); };
            debounce.Tick += async (_, __) => { debounce.Stop(); await Run(); };
            KeyDown += (_, e) =>
            {
                if (e.KeyCode == Keys.Escape) { Hide(); e.Handled = true; }
                else if (e.KeyCode == Keys.Down && list.Items.Count > 0) { list.SelectedIndex = Math.Min(list.Items.Count - 1, list.SelectedIndex + 1); e.Handled = true; }
                else if (e.KeyCode == Keys.Up && list.Items.Count > 0) { list.SelectedIndex = Math.Max(0, list.SelectedIndex - 1); e.Handled = true; }
                else if (e.KeyCode == Keys.Enter) { OpenSel(e.Control, e.Alt); e.Handled = e.SuppressKeyPress = true; }
            };
            Deactivate += (_, __) => Hide();
            HandleCreated += (_, __) => Dwm.Apply(Handle);
        }

        public void ShowCentered()
        {
            var wa = Screen.FromPoint(Cursor.Position).WorkingArea;
            Location = new Point(wa.Left + (wa.Width - Width) / 2, wa.Top + wa.Height / 5);
            Show(); Activate(); box.Focus(); box.SelectAll();
        }

        async Task Run()
        {
            int my = ++gen;
            var q = box.Text.Trim();
            if (q.Length < 2) { list.Items.Clear(); items.Clear(); return; }
            try
            {
                var r = await AppMain.Api.Get("/api/app/search?q=" + Uri.EscapeDataString(q) + "&limit=25");
                if (my != gen) return;
                items = (r?["items"]?.AsArray() ?? new JsonArray()).Select(x => x).ToList();
                list.BeginUpdate(); list.Items.Clear();
                foreach (var it in items) list.Items.Add(it?["name"]?.ToString());
                list.EndUpdate();
                if (list.Items.Count > 0) list.SelectedIndex = 0;
                hint.Text = items.Count == 0 ? "Nichts gefunden." : $"{items.Count} Treffer · Enter öffnet · Strg+Enter zeigt im Ordner · Alt+Enter in RAIDPool";
            }
            catch (Exception e) { hint.Text = "Suche nicht möglich: " + e.Message; }
        }

        void DrawItem(object s, DrawItemEventArgs e)
        {
            if (e.Index < 0 || e.Index >= items.Count) return;
            var it = items[e.Index];
            bool sel = (e.State & DrawItemState.Selected) != 0;
            using var bg = new SolidBrush(sel ? Color.FromArgb(Ui.Dark ? 60 : 40, Ui.Accent) : Ui.Bg);
            e.Graphics.FillRectangle(bg, e.Bounds);
            bool content = it?["hit"]?.ToString() == "content";
            string sub = content ? it?["excerpt"]?.ToString()?.Replace("\n", " ") : it?["path"]?.ToString();
            using var f1 = Ui.Font(10.5f); using var f2 = Ui.Font(8.5f);
            using var b1 = new SolidBrush(Ui.Fg); using var b2 = new SolidBrush(content ? Ui.Accent : Ui.Mu);
            e.Graphics.DrawString(it?["name"]?.ToString(), f1, b1, e.Bounds.Left + 10, e.Bounds.Top + 4);
            var r = new RectangleF(e.Bounds.Left + 10, e.Bounds.Top + 24, e.Bounds.Width - 120, 18);
            e.Graphics.DrawString(sub ?? "", f2, b2, r, new StringFormat { Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap });
            using var b3 = new SolidBrush(Ui.Mu);
            e.Graphics.DrawString((it?["modified"]?.ToString() ?? "") + "  " + (it?["size"]?.ToString() ?? ""), f2, b3, e.Bounds.Right - 150, e.Bounds.Top + 6);
        }

        void OpenSel(bool reveal, bool inApp = false)
        {
            int i = list.SelectedIndex;
            if (i < 0 || i >= items.Count) return;
            var it = items[i];
            Hide();
            if (inApp)
            {
                string rel = it?["rel"]?.ToString() ?? "";
                AppMain.Tray.OpenWindow("/?solo=files&root=" + Uri.EscapeDataString(it?["root"]?.ToString()) + "&path=" +
                    Uri.EscapeDataString(rel.Contains("/") ? rel.Substring(0, rel.LastIndexOf('/')) : "") + "&select=" + Uri.EscapeDataString(rel));
                return;
            }
            var msg = new JsonObject
            {
                ["unc"] = it?["windows"]?.ToString(), ["root"] = it?["root"]?.ToString(), ["path"] = it?["rel"]?.ToString(),
                ["name"] = it?["name"]?.ToString(), ["dir"] = false
            };
            _ = FileOpener.Open(msg, reveal);
        }
    }

    /// <summary>Kleines Status-Fenster beim Klick aufs Tray-Symbol.</summary>
    public class StatusFlyout : Form
    {
        readonly Label title = new Label(), sub = new Label(), job = new Label();
        readonly Panel bar = new Panel(), fill = new Panel();

        public StatusFlyout()
        {
            FormBorderStyle = FormBorderStyle.None; ShowInTaskbar = false; TopMost = true; StartPosition = FormStartPosition.Manual;
            Size = new Size(320, 170); BackColor = Ui.Card; ForeColor = Ui.Fg; Font = Ui.Font();
            title.SetBounds(16, 14, 290, 24); title.Font = Ui.Font(11f, FontStyle.Bold);
            bar.SetBounds(16, 46, 288, 8); bar.BackColor = Ui.Dark ? Color.FromArgb(70, 70, 70) : Color.FromArgb(225, 225, 225);
            fill.SetBounds(0, 0, 0, 8); fill.BackColor = Ui.Accent; bar.Controls.Add(fill);
            sub.SetBounds(16, 60, 290, 20); sub.ForeColor = Ui.Mu; sub.Font = Ui.Font(9f);
            job.SetBounds(16, 82, 290, 20); job.Font = Ui.Font(9f);
            Controls.AddRange(new Control[] { title, bar, sub, job });
            var x = 16;
            foreach (var (t, a) in new (string, Action)[] { ("RAIDPool", () => AppMain.Tray.OpenAdmin()), ("Dateien", () => AppMain.Tray.OpenFiles()), ("Suche", () => AppMain.Tray.ShowSearch()) })
            {
                var b = new Button { Text = t, Left = x, Top = 118, Width = 92, Height = 34, FlatStyle = FlatStyle.Flat, BackColor = Ui.Bg };
                b.FlatAppearance.BorderSize = 0;
                b.Click += (_, __) => { Hide(); a(); };
                Controls.Add(b); x += 98;
            }
            Deactivate += (_, __) => Hide();
            HandleCreated += (_, __) => Dwm.Apply(Handle);
        }

        public async void ShowNearTray()
        {
            var wa = Screen.PrimaryScreen.WorkingArea;
            Location = new Point(wa.Right - Width - 12, wa.Bottom - Height - 12);
            title.Text = "Lädt …"; sub.Text = ""; job.Text = "";
            Show(); Activate();
            try
            {
                var st = await AppMain.Api.Get("/api/status");
                var p = st?["pools"]?.AsArray().FirstOrDefault();
                double total = p?["space"]?["total"]?.GetValue<double>() ?? 0, free = p?["space"]?["free"]?.GetValue<double>() ?? 0;
                bool bad = p?["degraded"]?.GetValue<bool>() == true || p?["error"] != null;
                var members = p?["members"]?.AsArray() ?? new JsonArray();
                int warn = members.Count(m => (m?["smart_state"]?.ToString() ?? "ok") != "ok");
                title.Text = bad ? "Pool eingeschränkt" : warn > 0 ? $"{warn} Platte(n) mit Warnung" : "Pool gesund";
                title.ForeColor = bad ? Color.IndianRed : warn > 0 ? Color.DarkOrange : Ui.Fg;
                if (total > 0) fill.Width = (int)(bar.Width * (1 - free / total));
                sub.Text = total > 0 ? $"{(total - free) / 1e12:0.0} von {total / 1e12:0.0} TB · {members.Count} Platten · {(AppMain.Api.IsLocal ? "Heimnetz" : "unterwegs")}" : "";
                var rep = await AppMain.Api.Get("/api/rep/status");
                var j = rep?["job"];
                job.Text = j?["running"]?.GetValue<bool>() == true ? $"{j?["label"]} läuft · {j?["phase"]}" : "Keine Aufträge aktiv";
            }
            catch (Exception e) { title.Text = "Server nicht erreichbar"; sub.Text = e.Message; }
        }
    }
}
