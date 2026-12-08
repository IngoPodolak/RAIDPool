using System;
using System.Collections.Generic;
using System.Linq;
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
        }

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
                        j.State = "läuft"; j.lastT = DateTime.Now; Push();
                        current.Value = j;
                        await work(j);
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
            try { j.Cts.Cancel(); Transfer[] r; lock (j.Running) r = j.Running.ToArray(); foreach (var t in r) t.Cts.Cancel(); } catch { }
            if (j.State == "wartet") j.State = "abgebrochen";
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
                    ["id"] = j.Id, ["name"] = j.Name, ["from"] = j.From, ["dest"] = j.Dest, ["root"] = j.Root, ["up"] = j.Up, ["state"] = j.State,
                    ["error"] = j.Error, ["bytes"] = j.Bytes, ["total"] = j.Total, ["files"] = j.Files, ["total_files"] = j.TotalFiles,
                    ["speed"] = (long)j.Speed
                }).ToArray());
            string s = "window.fmDevJobs&&fmDevJobs(" + arr.ToJsonString() + ")";
            Action<string>[] list; lock (sinks) list = sinks.ToArray();
            foreach (var js in list) try { js(s); } catch { }
        }
    }
}
