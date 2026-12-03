package app.raidpool

import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.URLEncoder
import java.util.concurrent.Executors

/**
 * Offline verfügbar: Dateien vom Server auf dieses Gerät holen. Die Liste der Oberfläche bekommt dafür das
 * Geräte-Symbol (wie in der Windows-App), Öffnen nimmt die Kopie, ohne Verbindung zeigt die App diese Dateien.
 */
object Offline {
    private val base by lazy { File(App.ctx.filesDir, "offline").apply { mkdirs() } }
    private val idxFile by lazy { File(App.ctx.filesDir, "offline.json") }
    private val pool = Executors.newSingleThreadExecutor()
    // Schlüssel "root|pfad" → {size, mtime, dir}
    private val idx: JSONObject by lazy { try { JSONObject(idxFile.readText()) } catch (e: Exception) { JSONObject() } }
    private val busy = HashSet<String>()
    var onChange: (() -> Unit)? = null
    var onToast: ((String) -> Unit)? = null

    private fun k(root: String, path: String) = root + "|" + path.trim('/')
    private fun q(x: String) = URLEncoder.encode(x, "UTF-8").replace("+", "%20")
    private fun safeRoot(root: String) = root.replace(Regex("[^A-Za-z0-9_.-]"), "_")

    fun file(root: String, path: String) = File(File(base, safeRoot(root)), path.trim('/'))

    private fun save() = synchronized(idx) { try { idxFile.writeText(idx.toString()) } catch (e: Exception) { } }

    /** Kopie vorhanden (und Datei)? */
    fun local(root: String, path: String): File? {
        val e = synchronized(idx) { idx.optJSONObject(k(root, path)) } ?: return null
        if (e.optBoolean("dir")) return null
        val f = if (e.optBoolean("conv")) conv(root, path) else file(root, path)
        return if (f.isFile) f else null
    }

    /** Umgewandelte Kopie (Video, das das Handy sonst nicht abspielen kann) */
    private fun conv(root: String, path: String) = File(file(root, path).path + ".rp.mp4")

    private val VIDEO = setOf("mkv", "avi", "mov", "mp4", "m4v", "wmv", "flv", "ts", "m2ts", "mts", "mpg", "mpeg", "3gp", "webm", "vob", "divx", "ogv", "rmvb", "asf")

    /** Zustand für die Oberfläche: "local" (Datei bzw. ganzer Ordner) oder null. */
    fun state(root: String, path: String, dir: Boolean): String? {
        val key = k(root, path)
        synchronized(idx) {
            val e = idx.optJSONObject(key) ?: return null
            if (dir != e.optBoolean("dir")) return null
            return "local"
        }
    }

    fun add(root: String, items: JSONArray, convert: Boolean = false) {
        for (i in 0 until items.length()) {
            val x = items.optJSONObject(i) ?: continue
            val t = Transfers.start("offline", x.optString("name"), "Offline auf diesem Gerät", if (x.optBoolean("dir")) -1 else x.optLong("size", -1))
            t.state = "wartet"; Transfers.changed(true)
            pool.execute {
                t.state = "läuft"
                try {
                    t.check()
                    if (x.optBoolean("dir")) addDir(root, x.optString("path"), t, convert)
                    else { t.totalFiles = 1; getFile(root, x.optString("path"), x.optLong("size"), x.optLong("mtime"), t, convert); t.files = 1 }
                    Transfers.end(t)
                } catch (e: Exception) { Transfers.end(t, e) }
                onChange?.invoke()
            }
        }
    }

    private class F(val path: String, val size: Long, val mtime: Long)

    private fun walk(root: String, path: String, out: MutableList<F>, t: Transfers.T?, convert: Boolean) {
        t?.check()
        synchronized(idx) { idx.put(k(root, path), JSONObject().put("dir", true).put("convert", convert)) }
        val r = Server.json("GET", "/api/fm/list?root=${q(root)}&path=${q(path)}")
        val arr = r.optJSONArray("items") ?: JSONArray()
        for (i in 0 until arr.length()) {
            val x = arr.getJSONObject(i)
            if (x.optBoolean("online") || x.optBoolean("inArchive")) continue
            val p = if (path.isEmpty()) x.optString("name") else path.trimEnd('/') + "/" + x.optString("name")
            if (x.optBoolean("dir")) walk(root, p, out, t, convert) else out.add(F(p, x.optLong("size"), x.optLong("mtime")))
        }
    }

    private fun addDir(root: String, path: String, t: Transfers.T? = null, convert: Boolean = false): Int {
        val files = mutableListOf<F>()
        walk(root, path, files, t, convert); save()
        if (t != null) { t.total = files.sumOf { it.size }; t.totalFiles = files.size; Transfers.changed(true) }
        for (f in files) { getFile(root, f.path, f.size, f.mtime, t, convert); t?.let { it.files++ } }
        return files.size
    }

    private fun getFile(root: String, path: String, size: Long, mtime: Long, t: Transfers.T? = null, convert: Boolean = false) {
        val key = k(root, path)
        val f = file(root, path)
        synchronized(busy) { if (!busy.add(key)) return }
        try {
            val e = synchronized(idx) { idx.optJSONObject(key) }
            val have = e?.let { if (it.optBoolean("conv")) conv(root, path) else f }
            if (e != null && have != null && have.isFile && (size <= 0 || e.optLong("src_size", have.length()) == size) && (mtime <= 0 || e.optLong("mtime") == mtime)) { t?.add(size.coerceAtLeast(0)); return }
            f.parentFile?.mkdirs()
            // Videos, die das Handy nicht selbst kann (MKV, AVI, HEVC …): der Server wandelt sie für die Kopie in MP4 um
            var useConv = false
            if (convert && f.extension.lowercase() in VIDEO) {
                try {
                    val plan = Server.json("GET", "/api/fm/probe?root=${q(root)}&path=${q(path)}")
                    if (plan.optString("mode") != "direct" && plan.optString("mode").isNotEmpty()) useConv = waitConvert(root, path, t)
                } catch (x: Transfers.Cancelled) { throw x } catch (x: Exception) { /* kein ffmpeg o. Ä.: Original laden */ }
            }
            val dest = if (useConv) conv(root, path) else f
            val tmp = File(dest.parentFile, dest.name + ".rp-part")
            val src = if (useConv) "/api/fm/converted?root=${q(root)}&path=${q(path)}&dl=1" else "/api/fm/raw?root=${q(root)}&path=${q(path)}&dl=1"
            if (t != null && useConv) t.note = ""
            try { tmp.outputStream().use { o -> Files.fetch(src, o, t) } } catch (x: Exception) { tmp.delete(); throw x }
            if (!tmp.renameTo(dest)) { dest.delete(); tmp.renameTo(dest) }
            if (mtime > 0) dest.setLastModified(mtime * 1000)
            if (useConv) f.delete() else conv(root, path).delete()
            synchronized(idx) { idx.put(key, JSONObject().put("size", dest.length()).put("src_size", size).put("mtime", mtime).put("conv", useConv)) }
            save()
        } finally { synchronized(busy) { busy.remove(key) } }
    }

    /** Umwandlung auf dem Server anstoßen und abwarten (Fortschritt in der Übertragung). */
    private fun waitConvert(root: String, path: String, t: Transfers.T?): Boolean {
        var st = Server.json("GET", "/api/fm/convert?root=${q(root)}&path=${q(path)}&start=1")
        while (st.optString("state") == "running") {
            t?.check()
            t?.let { it.note = "Wird auf dem Server umgewandelt … ${(st.optDouble("progress", 0.0) * 100).toInt()} %"; Transfers.changed() }
            Thread.sleep(2000)
            st = Server.json("GET", "/api/fm/convert?root=${q(root)}&path=${q(path)}")
        }
        if (st.optString("state") == "error") throw java.io.IOException("Umwandeln fehlgeschlagen: " + st.optString("error"))
        return st.optString("state") == "done"
    }

    fun remove(root: String, paths: JSONArray) {
        pool.execute {
            for (i in 0 until paths.length()) {
                val p = paths.optString(i).trim('/')
                val pre = k(root, p)
                synchronized(idx) { idx.keys().asSequence().toList().filter { it == pre || it.startsWith("$pre/") }.forEach { idx.remove(it) } }
                file(root, p).deleteRecursively(); conv(root, p).delete()
            }
            save()
            onChange?.invoke()
        }
    }

    /** Liste vom Server: Geräte-Zustand ergänzen; geänderte Offline-Dateien im Hintergrund nachladen. */
    fun annotate(root: String, path: String, j: JSONObject): JSONObject {
        val arr = j.optJSONArray("items") ?: return j
        val dirKey = k(root, path)
        val folderOn = synchronized(idx) { idx.optJSONObject(dirKey)?.optBoolean("dir") == true }
        val folderConv = synchronized(idx) { idx.optJSONObject(dirKey)?.optBoolean("convert") == true }
        for (i in 0 until arr.length()) {
            val x = arr.optJSONObject(i) ?: continue
            val p = if (path.trim('/').isEmpty()) x.optString("name") else path.trim('/') + "/" + x.optString("name")
            val dir = x.optBoolean("dir")
            var st = state(root, p, dir)
            // ganzer Ordner offline: neue/geänderte Dateien mitnehmen
            if (folderOn && !x.optBoolean("online") && !x.optBoolean("inArchive")) {
                if (dir && st == null) { val pp = p; pool.execute { try { addDir(root, pp, null, folderConv); onChange?.invoke() } catch (e: Exception) { } }; st = "local" }
                else if (!dir) { val e = synchronized(idx) { idx.optJSONObject(k(root, p)) }
                    if (e == null || e.optLong("mtime") != x.optLong("mtime")) { val pp = p; val sz = x.optLong("size"); val mt = x.optLong("mtime"); pool.execute { try { getFile(root, pp, sz, mt, null, folderConv); onChange?.invoke() } catch (ex: Exception) { } } } }
            } else if (st == "local" && !dir) {
                val e = synchronized(idx) { idx.optJSONObject(k(root, p)) }
                if (e != null && x.optLong("mtime") > 0 && e.optLong("mtime") != x.optLong("mtime")) { val pp = p; val sz = x.optLong("size"); val mt = x.optLong("mtime"); pool.execute { try { getFile(root, pp, sz, mt, null, e.optBoolean("conv")) } catch (ex: Exception) { } } }
            }
            if (st != null) x.put("dev", st)
        }
        return j
    }

    /** Ohne Verbindung: Ordnerinhalt aus den Offline-Dateien. */
    fun listing(root: String, path0: String): JSONObject {
        val path = path0.trim('/')
        val pre = if (path.isEmpty()) "$root|" else "$root|$path/"
        val items = LinkedHashMap<String, JSONObject>()
        synchronized(idx) {
            for (key in idx.keys()) {
                if (!key.startsWith(pre)) continue
                val rest = key.substring(pre.length); if (rest.isEmpty()) continue
                val name = rest.substringBefore('/')
                val isDir = rest.contains('/') || idx.optJSONObject(key)?.optBoolean("dir") == true
                if (items[name]?.optBoolean("dir") == true) continue
                val rp = (if (path.isEmpty()) "" else "$path/") + name
                val f = (if (isDir) null else local(root, rp)) ?: file(root, rp)
                items[name] = JSONObject().put("name", name).put("dir", isDir).put("size", if (isDir) JSONObject.NULL else f.length())
                    .put("mtime", f.lastModified() / 1000).put("kind", if (isDir) "folder" else kind(name)).put("dev", "local")
            }
        }
        return JSONObject().put("root", root).put("path", path).put("items", JSONArray(items.values.toList())).put("writable", false).put("offline", true)
    }

    private fun kind(n: String): String = when (n.substringAfterLast('.', "").lowercase()) {
        "jpg", "jpeg", "png", "gif", "webp", "heic", "heif", "bmp", "tif", "tiff", "avif" -> "image"
        "mp4", "mov", "m4v", "mkv", "webm", "avi", "3gp" -> "video"
        "mp3", "m4a", "flac", "wav", "ogg", "opus", "aac" -> "audio"
        "pdf" -> "pdf"
        "doc", "docx", "odt", "rtf", "txt", "md", "xls", "xlsx", "ods", "ppt", "pptx" -> "doc"
        "zip", "7z", "rar", "tar", "gz" -> "archive"
        else -> "file"
    }
}
