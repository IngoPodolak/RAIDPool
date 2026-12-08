using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Threading;
using System.Windows.Forms;

namespace RAIDPoolApp
{
    /// <summary>Laufende Übertragungen (Laden vom/zum Server) – sichtbar und abbrechbar, wie der Kopieren-Dialog von Windows.</summary>
    public class Transfer : IDisposable
    {
        public string Name; public bool Up; public long Total, Done;
        public bool Hidden;                     // gehört zu einem Auftrag der Warteschlange im Dateimanager
        public LocalJobs.Job Job;
        public readonly CancellationTokenSource Cts = new CancellationTokenSource();
        public readonly DateTime Start = DateTime.Now;
        public CancellationToken Token => Cts.Token;
        public void Report(long done, long total) { Done = done; if (total > 0) Total = total; }
        public void Dispose() => Transfers.End(this);
    }

    public static class Transfers
    {
        static readonly List<Transfer> list = new List<Transfer>();
        static TransferForm form;
        static System.Windows.Forms.Timer timer;

        public static Transfer Begin(string name, bool up, long total = 0)
        {
            var job = LocalJobs.Current;
            var t = new Transfer { Name = name, Up = up, Total = total, Hidden = job != null };
            if (job != null) { t.Job = job; lock (job.Running) job.Running.Add(t); job.Token.Register(() => { try { t.Cts.Cancel(); } catch { } }); }
            lock (list) list.Add(t);
            Ui(() =>
            {
                if (timer == null)
                {
                    timer = new System.Windows.Forms.Timer { Interval = 400 };
                    timer.Tick += (_, __) => Tick();
                }
                timer.Start();
            });
            return t;
        }

        public static void End(Transfer t)
        {
            lock (list) list.Remove(t);
            if (t.Job != null) lock (t.Job.Running) t.Job.Running.Remove(t);
        }

        public static Transfer[] Active { get { lock (list) return list.ToArray(); } }

        static void Ui(Action a)
        {
            if (AppMain.Ui != null) AppMain.Ui.Post(_ => { try { a(); } catch { } }, null); else a();
        }

        static void Tick()
        {
            var act = Active.Where(t => !t.Hidden).ToArray();
            // erst nach einer Sekunde zeigen: kleine Dateien blitzen sonst nur kurz auf
            bool show = act.Any(t => (DateTime.Now - t.Start).TotalSeconds > 1);
            if (act.Length == 0) { timer.Stop(); form?.Close(); form = null; return; }
            if (!show) return;
            if (form == null || form.IsDisposed) { form = new TransferForm(); form.Show(); }
            form.Update(act);
        }

        public static void CancelAll() { foreach (var t in Active) try { t.Cts.Cancel(); } catch { } }
    }

    class TransferForm : Form
    {
        readonly Label title = new Label { AutoSize = false, Dock = DockStyle.Top, Height = 28, Font = new Font("Segoe UI Semibold", 10.5f) };
        readonly Label detail = new Label { AutoSize = false, Dock = DockStyle.Top, Height = 40, Font = new Font("Segoe UI", 9f) };
        readonly ProgressBar bar = new ProgressBar { Dock = DockStyle.Top, Height = 8, Maximum = 1000 };
        readonly Button cancel = new Button { Text = "Abbrechen", AutoSize = true, Anchor = AnchorStyles.Right | AnchorStyles.Bottom };
        long lastDone; DateTime lastAt = DateTime.Now; double speed;

        public TransferForm()
        {
            Text = "RAIDPool – Übertragung"; Icon = AppMain.AppIcon; FormBorderStyle = FormBorderStyle.FixedToolWindow;
            ShowInTaskbar = true; TopMost = true; StartPosition = FormStartPosition.Manual; AutoScaleMode = AutoScaleMode.Dpi;
            ClientSize = new Size(420, 136); Padding = new Padding(16, 12, 16, 12);
            bool dark = WinTheme.Dark;
            BackColor = dark ? Color.FromArgb(43, 43, 43) : Color.White; ForeColor = dark ? Color.White : Color.FromArgb(27, 27, 27);
            detail.ForeColor = dark ? Color.FromArgb(190, 190, 190) : Color.FromArgb(96, 96, 96);
            var foot = new Panel { Dock = DockStyle.Bottom, Height = 34 };
            cancel.Location = new Point(foot.Width - 100, 4); foot.Controls.Add(cancel);
            foot.Resize += (_, __) => cancel.Left = foot.Width - cancel.Width;
            cancel.Click += (_, __) => { Transfers.CancelAll(); cancel.Enabled = false; cancel.Text = "Wird abgebrochen …"; };
            Controls.Add(foot); Controls.Add(new Panel { Dock = DockStyle.Top, Height = 8 }); Controls.Add(bar); Controls.Add(detail); Controls.Add(title);
            var wa = Screen.PrimaryScreen.WorkingArea;
            Location = new Point(wa.Right - Width - 16, wa.Bottom - Height - 16);
            HandleCreated += (_, __) => Dwm.Apply(Handle);
        }

        public void Update(Transfer[] act)
        {
            long total = act.Sum(t => t.Total), done = act.Sum(t => t.Done);
            var now = DateTime.Now; double dt = (now - lastAt).TotalSeconds;
            if (dt >= 1) { speed = speed == 0 ? (done - lastDone) / dt : speed * 0.6 + (done - lastDone) / dt * 0.4; lastDone = done; lastAt = now; }
            bool up = act.All(t => t.Up), down = act.All(t => !t.Up);
            string dir = up ? "zum Server" : down ? "vom Server" : "";
            title.Text = act.Length == 1 ? $"{act[0].Name} wird {(act[0].Up ? "hochgeladen" : "geladen")}" : $"{act.Length} Übertragungen {dir}";
            string rest = speed > 1 && total > done ? $" · noch etwa {Eta((total - done) / speed)}" : "";
            detail.Text = total > 0 ? $"{Size(done)} von {Size(total)}{(speed > 1 ? $" · {Size((long)speed)}/s" : "")}{rest}" : Size(done);
            bar.Style = total > 0 ? ProgressBarStyle.Continuous : ProgressBarStyle.Marquee;
            if (total > 0) bar.Value = (int)Math.Min(1000, done * 1000 / Math.Max(1, total));
        }

        static string Size(long b) => b >= 1L << 30 ? $"{b / (double)(1L << 30):0.0} GB" : b >= 1 << 20 ? $"{b / (double)(1 << 20):0.0} MB" : $"{b / 1024.0:0} KB";
        static string Eta(double s) => s < 60 ? $"{Math.Max(1, (int)s)} s" : s < 3600 ? $"{(int)(s / 60)} min" : $"{s / 3600:0.0} h";
    }
}
