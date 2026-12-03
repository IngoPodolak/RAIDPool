"""Peer-to-Peer für Freigabe-Links (WebRTC-Datenkanal, ohne Portfreigabe).

Die Link-Seite (über Cloudflare/HA) tauscht nur das Verbindungsangebot aus; die Daten selbst fließen
direkt zwischen Browser und Server. Funktioniert, wenn beide Seiten per STUN „Löcher“ in ihre Router
stanzen können (die meisten Heimnetze und Mobilfunknetze; nicht hinter manchen Firmen-Firewalls).
Braucht das Python-Paket aiortc – fehlt es, ist Peer-to-Peer einfach aus.

Protokoll auf dem Kanal „rp“ (Textnachrichten = JSON, Binärnachrichten = Daten):
  Browser → {"op":"dl","id":1,"path":"a/b.mkv","offset":0}
  Server  → {"op":"meta","id":1,"size":123,"name":"b.mkv"} · Binär … · {"op":"end","id":1}
  Browser → {"op":"up","id":2,"path":"a","name":"c.jpg","size":456} · Binär …
  Server  → {"op":"progress","id":2,"bytes":…} · {"op":"done","id":2,"name":"c.jpg"}
  Fehler  → {"op":"error","id":…,"error":"…"}
"""
import asyncio
import io
import json
import logging
import os
import secrets
import threading
import time

log = logging.getLogger("nas")

CHUNK = 64 * 1024
HIGH_WATER = 8 * 1024 * 1024
UP_FLUSH = 4 * 1024 * 1024


class P2P:
    def __init__(self, links):
        self.links = links
        self.loop = None
        self.pcs = {}
        self._avail = None
        self.error = None

    def available(self):
        if self._avail is None:
            import glob  # noqa: PLC0415
            import sys  # noqa: PLC0415
            for sp in glob.glob("/opt/p2p/lib/python3*/site-packages"):
                if sp not in sys.path:
                    sys.path.insert(0, sp)
            try:
                import aiortc  # noqa: F401, PLC0415
                self._avail = True
            except Exception as err:  # noqa: BLE001
                self._avail = False
                self.error = f"aiortc nicht installiert ({err})"
        return self._avail

    def enabled(self):
        return bool(self.links.cfg().get("p2p")) and self.available()

    def stun_urls(self):
        raw = self.links.cfg().get("stun") or "stun:stun.cloudflare.com:3478"
        return [u.strip() for u in raw.split(",") if u.strip()]

    def _ensure_loop(self):
        if self.loop:
            return
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True, name="p2p").start()
        asyncio.run_coroutine_threadsafe(self._reaper(), self.loop)

    def answer(self, lk, sdp):
        if not sdp or len(sdp) > 20000:
            raise ValueError("Ungültiges Angebot")
        if len(self.pcs) >= 20:
            raise ValueError("Zu viele gleichzeitige Verbindungen")
        self._ensure_loop()
        fut = asyncio.run_coroutine_threadsafe(self._answer(lk, sdp), self.loop)
        return fut.result(timeout=20)

    async def _answer(self, lk, sdp):
        from aiortc import RTCConfiguration, RTCIceServer, RTCPeerConnection, RTCSessionDescription  # noqa: PLC0415
        pc = RTCPeerConnection(RTCConfiguration(iceServers=[RTCIceServer(urls=self.stun_urls())]))
        pid = secrets.token_hex(4)
        self.pcs[pid] = {"pc": pc, "seen": time.time(), "link": lk["id"]}

        @pc.on("datachannel")
        def on_dc(ch):
            Session(self, pid, lk, ch)

        @pc.on("connectionstatechange")
        async def on_state():
            if pc.connectionState in ("failed", "closed"):
                await self._close(pid)

        await pc.setRemoteDescription(RTCSessionDescription(sdp=sdp, type="offer"))
        await pc.setLocalDescription(await pc.createAnswer())
        return pc.localDescription.sdp

    async def _close(self, pid):
        entry = self.pcs.pop(pid, None)
        if entry:
            try:
                await entry["pc"].close()
            except Exception:  # noqa: BLE001
                pass

    async def _reaper(self):
        while True:
            await asyncio.sleep(60)
            for pid, e in list(self.pcs.items()):
                if time.time() - e["seen"] > 1800:
                    await self._close(pid)

    def touch(self, pid):
        if pid in self.pcs:
            self.pcs[pid]["seen"] = time.time()


class Session:
    def __init__(self, p2p, pid, lk, ch):
        self.p2p, self.pid, self.lk, self.ch = p2p, pid, lk, ch
        self.mgr = p2p.links
        self.up = None
        self.low = asyncio.Event()
        self.queue = asyncio.Queue()
        try:
            ch.bufferedAmountLowThreshold = 1024 * 1024
        except Exception:  # noqa: BLE001
            pass

        @ch.on("bufferedamountlow")
        def _low():
            self.low.set()

        @ch.on("message")
        def _msg(m):
            self.queue.put_nowait(m)

        asyncio.ensure_future(self.run())

    def send(self, obj):
        self.ch.send(json.dumps(obj))

    async def run(self):
        loop = asyncio.get_running_loop()
        while True:
            m = await self.queue.get()
            self.p2p.touch(self.pid)
            try:
                if isinstance(m, (bytes, bytearray)):
                    await self.on_data(loop, bytes(m))
                    continue
                msg = json.loads(m)
                op = msg.get("op")
                if op == "dl":
                    await self.download(loop, msg)
                elif op == "up":
                    await loop.run_in_executor(None, self.start_upload, msg)
                elif op == "ping":
                    self.send({"op": "pong"})
            except Exception as err:  # noqa: BLE001
                err_id = (self.up or {}).get("id") if isinstance(m, (bytes, bytearray)) else None
                if not isinstance(m, (bytes, bytearray)):
                    try:
                        err_id = json.loads(m).get("id")
                    except Exception:  # noqa: BLE001
                        pass
                if isinstance(m, (bytes, bytearray)):
                    self.up = None
                self.send({"op": "error", "id": err_id, "error": str(err)})

    async def download(self, loop, msg):
        self.mgr.check_ticket(self.mgr.ticket(self.lk))     # Link noch gültig?
        _, full, rel = self.mgr.resolve(self.lk, msg.get("path", ""))
        if not os.path.isfile(full):
            raise FileNotFoundError("Datei nicht gefunden")
        size = os.path.getsize(full)
        offset = max(0, min(int(msg.get("offset") or 0), size))
        self.send({"op": "meta", "id": msg.get("id"), "size": size, "name": os.path.basename(full), "offset": offset})
        self.mgr.count_view(self.lk, "downloads")
        fh = await loop.run_in_executor(None, open, full, "rb")
        try:
            fh.seek(offset)
            while True:
                buf = await loop.run_in_executor(None, fh.read, CHUNK * 16)
                if not buf:
                    break
                for i in range(0, len(buf), CHUNK):
                    while self.ch.bufferedAmount > HIGH_WATER:
                        self.low.clear()
                        try:
                            await asyncio.wait_for(self.low.wait(), 5)
                        except asyncio.TimeoutError:
                            pass
                    if self.ch.readyState != "open":
                        return
                    self.ch.send(buf[i:i + CHUNK])
                self.p2p.touch(self.pid)
        finally:
            fh.close()
        self.send({"op": "end", "id": msg.get("id")})

    def start_upload(self, msg):
        self.mgr._check_write(self.lk)  # noqa: SLF001
        size = int(msg.get("size") or 0)
        self.up = {"id": msg.get("id"), "path": msg.get("path", ""), "name": msg.get("name", ""), "size": size,
                   "uid": "p2p" + secrets.token_hex(6), "offset": 0, "buf": bytearray()}
        if size == 0:
            self.flush(final=True)

    def flush(self, final=False):
        u = self.up
        data = bytes(u["buf"])
        u["buf"] = bytearray()
        res = self.mgr.upload_chunk(self.lk, u["path"], u["name"], u["uid"], u["offset"], u["size"], len(data),
                                    io.BytesIO(data))
        u["offset"] += len(data)
        if res.get("ok"):
            self.send({"op": "done", "id": u["id"], "name": res.get("name")})
            self.up = None
        else:
            self.send({"op": "progress", "id": u["id"], "bytes": u["offset"]})

    async def on_data(self, loop, data):
        if not self.up:
            raise ValueError("Unerwartete Daten")
        u = self.up
        u["buf"] += data
        total = u["offset"] + len(u["buf"])
        if total > u["size"]:
            raise ValueError("Mehr Daten als angekündigt")
        if len(u["buf"]) >= UP_FLUSH or total == u["size"]:
            await loop.run_in_executor(None, self.flush)
