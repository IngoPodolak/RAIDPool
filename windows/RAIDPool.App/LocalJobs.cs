using System;
using System.Collections.Generic;
using System.Linq;
using System.Net.Http;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Threading;
using System.Threading.Tasks;

namespace RAIDPoolApp
{
    /// <summary>Übertragungen zwischen diesem PC und dem Server als Warteschlange im Dateimanager
    /// (statt Windows-Fenster und Benachrichtigung je Datei). Läuft nacheinander, abbrechbar.</summary>
    public static class LocalJobs
    {
        public class Job
        {
            public string Id = Guid.NewGuid().ToString("N").Substring(0, 10);
            public string Name, From, Dest, State = "wartet", Error, Root;   // Root: Ziel auf dem Server (für die Speicheranzeige)
            public bool Up;
            public long Bytes, Total; public int Files, TotalFiles;
            public double Speed;
            public long DoneBefore;                     // Bytes der fertigen Dateien
            public readonly List<Transfer> Running = new List<Transfer>();   // gerade laufende Dateien
            public readonly CancellationTokenSource Cts = new CancellationTokenSource();
            public CancellationToken Token => Cts.Token;
            public readonly SemaphoreSlim Gate = new SemaphoreSlim(3);   // so viele Dateien gleichzeitig
            internal long lastBytes; internal DateTime lastT = DateTime.Now;
            public int Skipped;                        // schon vollständig am Ziel – übersprungen
            /// <summary>Dateien je Server-Ordner (Name → Größe), einmal je Auftrag gelesen.</summary>
            public readonly System.Collections.Concurrent.ConcurrentDictionary<string, Task<Dictionary<string, long>>> ServerDirs =
                new System.Collections.Concurrent.ConcurrentDictionary<string, Task<Dictionary<string, long>>>();
            public volatile bool Paused;               // vom Nutzer angehalten
            public volatile bool Waiting;              // Server nicht erreichbar – wartet von selbst
            public string Note;
            readonly SemaphoreSlim probe = new SemaphoreSlim(1, 1);

            /// <summary>Vor jedem Stück: abgebrochen? angehalten? Server weg? – dann hier warten.</summary>
            public async Task WaitReady(CancellationToken t)
            {
                while ((Paused || Waiting) && !t.IsCancellationRequested) await Task.Delay(400, t);
                t.ThrowIfCancellationRequested();
            }

            public void SetWaiting(bool on)
            {
                if (Waiting == on) return;
                Waiting = on;
                Note = on ? "Server nicht erreichbar – warte, bis er wieder erreichbar ist" : null;
                Push();
            }

            /// <summary>Server nicht erreichbar: anhalten und alle 5 s prüfen, bis er wieder antwortet (z. B. nach einem
            /// Neustart). Nur ein Faden prüft, die anderen warten mit.</summary>
            public async Task WaitForServer(CancellationToken t)
            {
                SetWaiting(true);
                await probe.WaitAsync(t);
                try
                {
                    while (Waiting)
                    {
                        await Task.Delay(5000, t);
                        try { await AppMain.Api.Resolve(true); if (AppMain.Api.Online) SetWaiting(false); } catch { }
                    }
                }
                finally { probe.Release(); }
            }
        }

        /// <summary>Server antwortet mit 502/503/504 (startet gerade neu, Proxy ohne Ziel).</summary>
        public class ServerDown : Exception { public ServerDown() : base("Server nicht erreichbar") { } }

        public static bool IsNetError(Exception e) =>
            e is HttpRequestException || e is System.IO.IOException || e is TaskCanceledException || e is ServerDown ||
            e is System.Net.Sockets.SocketException || (e.InnerException != null && IsNetError(e.InnerException));

        /// <summary>Netzwerk-Aufruf eines Auftrags: kurze Aussetzer zweimal wiederholen, danach auf den Server warten
        /// (Auftrag pausiert mit Hinweis) und dann an derselben Stelle weitermachen.</summary>
        public static async Task<T> Net<T>(Func<Task<T>> call, CancellationToken ct = default)
        {
            var j = Current;
            var token = ct.CanBeCanceled ? ct : (j?.Token ?? CancellationToken.None);
            for (int attempt = 1; ; attempt++)
            {
                if (j != null) await j.WaitReady(token);
                try
                {
                    var r = await call();
                    if (j != null && j.Waiting) j.SetWaiting(false);
                    return r;
                }
                catch (Exception e) when (!token.IsCancellationRequested && IsNetError(e))
                {
                    if (attempt < 3) { await Task.Delay(1500 * attempt, token); continue; }
                    if (j == null) throw;
                    await j.WaitForServer(token);
                    attempt = 0;
                }
            }
        }

        public static Task Net(Func<Task> call, CancellationToken ct = default) =>
            Net<bool>(async () => { await call(); return true; }, ct);

        static readonly List<Job> jobs = new List<Job>();
        static readonly SemaphoreSlim run = new SemaphoreSlim(1, 1);
        static readonly AsyncLocal<Job> current = new AsyncLocal<Job>();
        static readonly List<Action<string>> sinks = new List<Action<string>>();
        static Timer timer;

        /// <summary>Laufende Datei-Übertragung gehört zu diesem Auftrag (dann kein eigenes Fenster).</summary>
        public static Job Current => current.Value;

        public static void Attach(Action<string> js) { lock (sinks) sinks.Add(js); Push(); }

        public static void Enqueue(Job j, Func<Job, Task<int>> work, Action done)
        {
            lock (jobs) jobs.Add(j);
            Start();
            _ = Task.Run(async () =>
            {
                try
                {
                    await run.WaitAsync(j.Cts.Token);
                    try
                    {
                        j.Cts.Token.ThrowIfCancellationRequested();
                        j.State = "läuft"; j.lastT = DateTime.Now; Push();
                        current.Value = j;
                        await work(j);
                        j.Cts.Token.ThrowIfCancellationRequested();
                        j.State = "fertig"; j.Bytes = Math.Max(j.Bytes, j.Total);
                    }
                    finally { current.Value = null; run.Release(); }
                }
                catch (OperationCanceledException) { j.State = "abgebrochen"; }
                catch (Exception e) when (j.Cts.IsCancellationRequested) { _ = e; j.State = "abgebrochen"; }
                catch (Exception e) { j.State = "fehler"; j.Error = e.Message; }
                lock (j.Running) j.Running.Clear(); Push();
                try { done?.Invoke(); } catch { }
            });
        }

        public static void Cancel(string id)
        {
            Job j; lock (jobs) j = jobs.FirstOrDefault(x => x.Id == id);
            if (j == null) return;
            j.Paused = false; j.Waiting = false; j.Note = null;
            try { j.Cts.Cancel(); Transfer[] r; lock (j.Running) r = j.Running.ToArray(); foreach (var t in r) t.Cts.Cancel(); } catch { }
            if (j.State == "wartet" || j.State == "läuft") j.State = "abgebrochen";   // sofort zeigen – der Rest läuft im Hintergrund aus
            Push();
        }

        /// <summary>Anhalten/Fortsetzen (id leer = alle). Angehalten wird nach dem gerade laufenden Stück (höchstens 8 MB).</summary>
        public static void Pause(string id, bool on)
        {
            lock (jobs)
                foreach (var j in jobs.Where(x => (string.IsNullOrEmpty(id) || x.Id == id) && (x.State == "läuft" || x.State == "wartet")))
                    j.Paused = on;
            Push();
        }

        public static void ClearDone()
        {
            lock (jobs) jobs.RemoveAll(j => j.State != "läuft" && j.State != "wartet");
            Push();
        }

        static void Start()
        {
            if (timer == null) timer = new Timer(_ => Tick(), null, 500, 500);
            else timer.Change(500, 500);
        }

        static void Tick()
        {
            bool act;
            lock (jobs)
            {
                foreach (var j in jobs.Where(x => x.State == "läuft"))
                {
                    if (j.Paused || j.Waiting) { j.Speed = 0; j.lastT = DateTime.Now; }
                    long run; lock (j.Running) run = j.Running.Sum(t => t.Done);
                    j.Bytes = Interlocked.Read(ref j.DoneBefore) + run;
                    var now = DateTime.Now; double dt = (now - j.lastT).TotalSeconds;
                    if (dt >= 1) { j.Speed = j.Speed * 0.5 + 0.5 * Math.Max(0, j.Bytes - j.lastBytes) / dt; j.lastBytes = j.Bytes; j.lastT = now; }
                }
                act = jobs.Any(x => x.State == "läuft" || x.State == "wartet");
            }
            Push();
            if (!act) timer?.Change(Timeout.Infinite, Timeout.Infinite);
        }

        public static void Push()
        {
            JsonArray arr;
            lock (jobs)
                arr = new JsonArray(jobs.Select(j => (JsonNode)new JsonObject
                {
                    ["id"] = j.Id, ["name"] = j.Name, ["from"] = j.From, ["dest"] = j.Dest, ["root"] = j.Root, ["up"] = j.Up,
                    ["state"] = j.State == "läuft" && (j.Paused || j.Waiting) ? "pausiert" : j.State, ["pausable"] = true,
                    ["note"] = j.State == "läuft" ? j.Note : (j.State == "fertig" && j.Skipped > 0 ? $"fertig · {j.Skipped} schon vorhanden, übersprungen" : null),
                    ["waiting"] = j.Waiting, ["skipped"] = j.Skipped,
                    ["error"] = j.Error, ["bytes"] = j.Bytes, ["total"] = j.Total, ["files"] = j.Files, ["total_files"] = j.TotalFiles,
                    ["speed"] = (long)j.Speed
                }).ToArray());
            string s = "window.fmDevJobs&&fmDevJobs(" + arr.ToJsonString() + ")";
            Action<string>[] list; lock (sinks) list = sinks.ToArray();
            foreach (var js in list) try { js(s); } catch { }
        }
    }
}
