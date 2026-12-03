package app.raidpool

import android.os.Handler
import android.os.Looper
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.util.UUID

/** Übertragungen auf dieses Gerät (Öffnen, Teilen, Herunterladen, Offline) – sichtbar und abbrechbar wie am PC. */
object Transfers {
    class Cancelled : IOException("Abgebrochen")

    class T(val id: String, val kind: String, val name: String, val dest: String) {
        @Volatile var done = 0L
        @Volatile var total = -1L
        @Volatile var files = 0
        @Volatile var totalFiles = 0
        @Volatile var state = "läuft"
        @Volatile var error = ""
        @Volatile var note = ""
        @Volatile var cancel = false
        val t0 = System.currentTimeMillis()
        fun check() { if (cancel) throw Cancelled() }
        fun add(n: Long) { done += n; changed() }
    }

    private val list = mutableListOf<T>()
    var push: ((String) -> Unit)? = null
    private val main = Handler(Looper.getMainLooper())
    @Volatile private var queued = false

    fun start(kind: String, name: String, dest: String, total: Long = -1): T {
        val t = T(UUID.randomUUID().toString().take(8), kind, name, dest).also { it.total = total }
        synchronized(list) { list.add(0, t); while (list.size > 30) list.removeAt(list.size - 1) }
        changed(true); return t
    }

    fun end(t: T, e: Exception? = null) {
        t.state = when { e is Cancelled || t.cancel -> "abgebrochen"; e != null -> "fehler"; else -> "fertig" }
        if (e != null && e !is Cancelled) t.error = e.message ?: "Fehler"
        changed(true)
        // fertige Öffnen/Teilen-Vorgänge nach kurzer Zeit ausblenden
        if (e == null && (t.kind == "open" || t.kind == "share")) main.postDelayed({ synchronized(list) { list.remove(t) }; changed(true) }, 4000)
    }

    fun cancel(id: String) { synchronized(list) { list.firstOrNull { it.id == id } }?.let { it.cancel = true; changed(true) } }
    fun clear() { synchronized(list) { list.removeAll { it.state != "läuft" && it.state != "wartet" } }; changed(true) }

    fun json(): String {
        val a = JSONArray()
        synchronized(list) {
            for (t in list) {
                val sec = (System.currentTimeMillis() - t.t0) / 1000.0
                a.put(JSONObject().put("id", t.id).put("kind", t.kind).put("name", t.name).put("dest", t.dest).put("bytes", t.done)
                    .put("total", if (t.total > 0) t.total else JSONObject.NULL).put("files", t.files).put("total_files", t.totalFiles)
                    .put("state", if (t.cancel && t.state == "läuft") "abgebrochen" else t.state).put("error", t.error).put("note", t.note)
                    .put("speed", if (t.state == "läuft" && sec > 1) (t.done / sec).toLong() else 0))
            }
        }
        return a.toString()
    }

    fun changed(now: Boolean = false) {
        if (queued && !now) return
        queued = true
        main.postDelayed({ queued = false; try { push?.invoke(json()) } catch (e: Exception) { } }, if (now) 0 else 400)
    }
}
