package app.raidpool

import android.graphics.Color
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.view.View
import android.widget.FrameLayout
import org.json.JSONArray
import org.json.JSONObject
import org.videolan.libvlc.LibVLC
import org.videolan.libvlc.Media
import org.videolan.libvlc.MediaPlayer
import org.videolan.libvlc.util.VLCVideoLayout
import java.io.File
import java.net.URLEncoder

/**
 * VLC als unsichtbarer Unterbau des RAIDPool-Players: Das Bild liegt UNTER der (dort durchsichtigen) Weboberfläche,
 * die Bedienleiste der Weboberfläche steuert VLC. So sieht der Player überall gleich aus und spielt trotzdem alles –
 * MKV, AVI, HEVC, DTS, AC3 … – offline vom Gerät oder vom Server, ohne Umwandeln.
 */
class VlcHost(private val act: BaseActivity) {
    private var vlc: LibVLC? = null
    private var mp: MediaPlayer? = null
    private var layout: VLCVideoLayout? = null
    private var web: RpWeb? = null
    private val h = Handler(Looper.getMainLooper())
    private var buffering = false
    private var paused = false
    private var rect = intArrayOf(0, 0, 0, 0)
    private var scale = "fit"
    private var oldBg: Int? = null
    private var tracksSent = false
    private val tick = object : Runnable {
        override fun run() { status(); h.postDelayed(this, 250) }
    }

    fun handle(w: RpWeb, m: JSONObject) {
        val p = mp
        when (m.optString("op")) {
            "open" -> open(w, m)
            "rect" -> { rect = intArrayOf(m.optInt("x"), m.optInt("y"), m.optInt("w"), m.optInt("h")); scale = m.optString("scale", "fit"); place() }
            "play" -> p?.play()
            "pause" -> p?.pause()
            "seek" -> p?.let { if (it.isSeekable) it.setTime((m.optDouble("t") * 1000).toLong()) }
            "rate" -> p?.setRate(m.optDouble("v", 1.0).toFloat())
            "vol" -> p?.setVolume(if (m.optBoolean("muted")) 0 else (m.optDouble("v", 1.0) * 100).toInt())
            "audio" -> p?.setAudioTrack(m.optInt("id"))
            "sub" -> p?.setSpuTrack(m.optInt("id"))
            "stop" -> stop()
        }
    }

    private fun q(x: String) = URLEncoder.encode(x, "UTF-8").replace("+", "%20")

    private fun open(w: RpWeb, m: JSONObject) {
        web = w
        val root = m.optString("root"); val path = m.optString("path")
        if (vlc == null) vlc = LibVLC(act, arrayListOf("--http-reconnect", "--network-caching=1500", "--file-caching=600", "--audio-time-stretch", "--sub-autodetect-file"))
        if (mp == null) {
            mp = MediaPlayer(vlc).also { p -> p.setEventListener { ev -> onEvent(ev) } }
        }
        if (layout == null) {
            val l = VLCVideoLayout(act)
            act.root.addView(l, 0, FrameLayout.LayoutParams(1, 1))
            layout = l
            mp!!.attachViews(l, null, true, true)
        }
        if (oldBg == null) { oldBg = (act.root.background as? android.graphics.drawable.ColorDrawable)?.color; act.root.setBackgroundColor(Color.parseColor("#0B0C0F")) }
        val p = mp!!
        Thread {
            val local: File? = try { if (LocalFs.isLocal(root)) LocalFs.resolve(root, path).second else Offline.local(root, path) } catch (e: Exception) { null }
            h.post {
                if (mp !== p || layout == null) return@post
                val media = if (local != null && local.exists()) Media(vlc, local.path) else Media(vlc, Uri.parse(StreamServer.url("/api/fm/raw?root=${q(root)}&path=${q(path)}")))
                media.setHWDecoderEnabled(true, false)
                val at = m.optDouble("at", 0.0)
                if (at > 0.5) media.addOption(":start-time=${"%.1f".format(java.util.Locale.ROOT, at)}")
                log("VLC öffnet (" + (if (local != null && local.exists()) "Datei auf dem Gerät" else "vom Server") + ")")
                openAt = android.os.SystemClock.elapsedRealtime()
                p.setMedia(media)
                media.release()
                tracksSent = false; buffering = true; paused = false
                p.play()
                p.setRate(m.optDouble("rate", 1.0).toFloat())
                p.setVolume(if (m.optBoolean("muted")) 0 else (m.optDouble("vol", 1.0) * 100).toInt())
                place()
                h.removeCallbacks(tick); h.post(tick)
            }
        }.start()
    }

    private fun place() {
        val l = layout ?: return
        val (x, y, w, hh) = rect.toList()
        if (w < 4 || hh < 4) { l.visibility = View.INVISIBLE; return }
        l.visibility = View.VISIBLE
        val lp = (l.layoutParams as? FrameLayout.LayoutParams) ?: FrameLayout.LayoutParams(w, hh)
        lp.width = w; lp.height = hh; lp.leftMargin = x; lp.topMargin = y
        l.layoutParams = lp
        mp?.setVideoScale(if (scale == "fill") MediaPlayer.ScaleType.SURFACE_FIT_SCREEN else if (scale == "stretch") MediaPlayer.ScaleType.SURFACE_FILL else MediaPlayer.ScaleType.SURFACE_BEST_FIT)
        mp?.updateVideoSurfaces()
    }

    private var openAt = 0L
    private fun log(msg: String) = send(JSONObject().put("ev", "log").put("msg", msg))

    private fun send(o: JSONObject) { web?.js("window.__rpVlc && __rpVlc($o)") }

    private fun status() {
        val p = mp ?: return
        val o = JSONObject().put("ev", "status").put("t", p.time / 1000.0).put("len", p.length / 1000.0)
            .put("playing", p.isPlaying).put("buffering", buffering).put("paused", paused)
        try { p.currentVideoTrack?.let { v -> if (v.width > 0) { var w = v.width; if (v.sarNum > 0 && v.sarDen > 0) w = w * v.sarNum / v.sarDen; o.put("w", w).put("h", v.height) } } } catch (e: Throwable) { }
        send(o)
    }

    private fun tracks() {
        val p = mp ?: return
        val a = JSONArray(); p.audioTracks?.forEach { a.put(JSONObject().put("id", it.id).put("name", it.name ?: "")) }
        val s = JSONArray(); p.spuTracks?.forEach { s.put(JSONObject().put("id", it.id).put("name", it.name ?: "")) }
        send(JSONObject().put("ev", "tracks").put("audio", a).put("sub", s).put("a", p.audioTrack).put("s", p.spuTrack))
    }

    private fun onEvent(ev: MediaPlayer.Event) {
        when (ev.type) {
            MediaPlayer.Event.Playing -> { if (openAt > 0) { log("VLC spielt nach ${android.os.SystemClock.elapsedRealtime() - openAt} ms"); openAt = 0 }; buffering = false; paused = false; if (!tracksSent) { tracksSent = true; h.postDelayed({ tracks() }, 700) }; status() }
            MediaPlayer.Event.Paused -> { paused = true; status() }
            MediaPlayer.Event.Buffering -> buffering = ev.buffering < 100f
            MediaPlayer.Event.ESAdded, MediaPlayer.Event.ESDeleted -> if (tracksSent) h.postDelayed({ tracks() }, 300)
            MediaPlayer.Event.EndReached -> { status(); send(JSONObject().put("ev", "end")) }
            MediaPlayer.Event.EncounteredError -> { log("VLC meldet Fehler beim Abspielen"); send(JSONObject().put("ev", "error").put("msg", "VLC kann diese Datei nicht abspielen.")) }
        }
    }

    fun pause() { mp?.let { if (it.isPlaying) it.pause() } }

    fun stop() {
        h.removeCallbacks(tick)
        try { mp?.stop() } catch (e: Exception) { }
        try { mp?.detachViews() } catch (e: Exception) { }
        layout?.let { act.root.removeView(it) }
        layout = null
        oldBg?.let { act.root.setBackgroundColor(it) }; oldBg = null
    }

    fun release() {
        stop()
        try { mp?.release() } catch (e: Exception) { }
        mp = null
        try { vlc?.release() } catch (e: Exception) { }
        vlc = null
    }
}
