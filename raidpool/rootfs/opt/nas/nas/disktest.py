"""Neue Platte testen, bevor sie Daten bekommt: Oberflächentest mit badblocks und anschließend SMART-Langtest."""
import logging
import re
import subprocess
import threading
import time

from . import config

log = logging.getLogger("nas")


class DiskTest:
    def __init__(self, app):
        self.app = app
        self.tests = {}           # device -> Status
        self.lock = threading.Lock()

    def _disk(self, device):
        self.app.disks.refresh()
        d = next((x for x in self.app.disks.disks if x["path"] == device), None)
        if not d or d.get("network") or d.get("raid"):
            raise ValueError("Platte nicht gefunden")
        return d

    def check_free(self, d):
        """Nur Platten testen, die in keinem Pool/RAID stecken und nirgends eingebunden sind."""
        if d.get("system"):
            raise ValueError("Die Systemplatte kann nicht getestet werden")
        if d.get("raid_member"):
            raise ValueError("Die Platte gehört zu einem RAID-Verbund")
        used = {m["uuid"] for p in self.app.settings.data["pools"] for m in p["members"]}
        for pt in d["partitions"]:
            if pt["uuid"] in used:
                raise ValueError("Die Platte gehört zu einem Pool")
            if pt.get("mountpoint"):
                raise ValueError("Die Platte ist eingebunden – zuerst aushängen")

    def start(self, device, mode, confirm=""):
        d = self._disk(device)
        self.check_free(d)
        if mode not in ("read", "write"):
            raise ValueError("Unbekannte Testart")
        if mode == "write":
            if self.app.options.get("read_only"):
                raise ValueError("Schreibschutz (read_only) ist aktiv")
            if (confirm or "").strip() != (d.get("serial") or d["name"]):
                raise ValueError("Zur Bestätigung die Seriennummer der Platte eingeben")
        with self.lock:
            cur = self.tests.get(device)
            if cur and cur.get("running"):
                raise ValueError("Für diese Platte läuft bereits ein Test")
            st = {"device": device, "model": d.get("model"), "serial": d.get("serial"), "mode": mode, "running": True,
                  "phase": "Oberflächentest", "percent": 0, "errors": 0, "started": int(time.time()), "proc": None,
                  "cancel": False}
            self.tests[device] = st
        threading.Thread(target=self._run, args=(st, d), daemon=True, name=f"disktest-{d['name']}").start()
        return self.public(st)

    def cancel(self, device):
        st = self.tests.get(device)
        if st and st.get("running"):
            st["cancel"] = True
            if st.get("proc"):
                try:
                    st["proc"].terminate()
                except OSError:
                    pass
            if st.get("phase", "").startswith("SMART"):
                subprocess.run(["smartctl", "-X", device], capture_output=True, timeout=30)
        return {"ok": True}

    def _run(self, st, d):
        dev = st["device"]
        try:
            if config.DEV:
                for i in range(1, 11):
                    time.sleep(0.5)
                    st["percent"] = i * 10
                st.update(result="ok")
                return
            bs = "8192" if d["size"] > 15.9e12 else "4096"
            args = ["badblocks", "-s", "-v", "-b", bs, "-c", "1024"]
            if st["mode"] == "write":
                args += ["-w", "-t", "random"]
            proc = subprocess.Popen(args + [dev], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=False)
            st["proc"] = proc
            bad = []
            reader = threading.Thread(target=lambda: bad.extend(proc.stdout.read().split()), daemon=True)
            reader.start()
            buf = b""
            while True:
                ch = proc.stderr.read(1)
                if not ch:
                    break
                if ch in (b"\r", b"\n", b"\x08"):
                    line = buf.decode(errors="replace")
                    buf = b""
                    m = re.search(r"([\d.]+)% done.*?\((\d+)/(\d+)/(\d+) errors\)", line)
                    if m:
                        st["percent"] = float(m.group(1))
                        st["errors"] = sum(int(m.group(i)) for i in (2, 3, 4))
                    if "Reading and comparing" in line:
                        st["phase"] = "Oberflächentest: lesen und vergleichen"
                    elif "Testing with random pattern" in line:
                        st["phase"] = "Oberflächentest: schreiben"
                else:
                    buf += ch
            proc.wait()
            reader.join(5)
            st["proc"] = None
            if st["cancel"]:
                st["result"] = "abgebrochen"
                return
            st["errors"] = max(st["errors"], len(bad))
            if proc.returncode not in (0,):
                st.update(result="fehler", error=f"badblocks Code {proc.returncode}")
                return
            # Danach SMART-Langtest – prüft die Platte zusätzlich aus Sicht der Firmware
            st.update(phase="SMART-Langtest", percent=0)
            subprocess.run(["smartctl", "-t", "long", dev], capture_output=True, timeout=60)
            while not st["cancel"]:
                time.sleep(60)
                r = subprocess.run(["smartctl", "-j", "-c", dev], capture_output=True, text=True, timeout=60)
                import json  # noqa: PLC0415
                try:
                    stt = (json.loads(r.stdout).get("ata_smart_data") or {}).get("self_test", {}).get("status", {})
                except ValueError:
                    stt = {}
                rem = stt.get("remaining_percent")
                if rem is not None:
                    st["percent"] = 100 - rem
                else:
                    st["smart_passed"] = stt.get("passed")
                    break
            if st["cancel"]:
                st["result"] = "abgebrochen"
                return
            res = self.app.smart.read(dev, wake=True)
            self.app.smart.record(d, res)
            warn = (res or {}).get("warnings") or []
            if st["errors"] or st.get("smart_passed") is False or warn:
                st.update(result="fehler", warnings=warn)
            else:
                st["result"] = "ok"
        except Exception as err:  # noqa: BLE001
            log.exception("Plattentest")
            st.update(result="fehler", error=str(err))
        finally:
            st.update(running=False, finished=int(time.time()), proc=None)
            self._save(st)
            ok = st.get("result") == "ok"
            try:
                self.app.health.notify(f"Plattentest {st['model'] or dev}: " + ("bestanden" if ok else st.get("result", "")),
                                       ("Keine Fehler gefunden – die Platte kann verwendet werden." if ok else
                                        f"Fehler: {st['errors']} defekte Blöcke. {st.get('error') or ''} "
                                        + " ".join(st.get("warnings") or [])).strip(),
                                       f"disktest_{st['serial'] or d['name']}", level="info" if ok else "warning")
            except Exception:  # noqa: BLE001
                pass

    def _save(self, st):
        with self.app.settings.lock:
            hist = self.app.settings.data.setdefault("disk_tests", [])
            hist.insert(0, self.public(st))
            del hist[50:]
            self.app.settings.save()

    @staticmethod
    def public(st):
        return {k: v for k, v in st.items() if k not in ("proc", "cancel")}

    def status(self):
        return {"running": {k: self.public(v) for k, v in self.tests.items()},
                "history": self.app.settings.data.get("disk_tests", [])[:20]}

    def duration_hint(self, device):
        d = self._disk(device)
        hours = d["size"] / 150e6 / 3600          # ~150 MB/s
        return {"read_h": round(hours * 1.2, 1), "write_h": round(hours * 2.2, 1), "serial": d.get("serial") or d["name"]}
