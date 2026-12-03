package app.raidpool

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.media.MediaMetadataRetriever
import android.os.Build
import android.os.Environment
import android.os.StatFs
import android.os.storage.StorageManager
import android.webkit.WebResourceResponse
import androidx.exifinterface.media.ExifInterface
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.net.URLEncoder
import java.util.concurrent.Executors

/** Dateien auf diesem Gerät (Interner Speicher, SD-Karte, USB-Stick/SSD) – gleiche Schnittstelle wie der Server. */
object LocalFs {
    class Root(val id: String, val name: String, val kind: String, val path: File, val removable: Boolean, val folder: Boolean = false)

    private val ctx get() = App.ctx
    private val pool = Executors.newFixedThreadPool(2)

    fun isLocal(root: String?) = root != null && root.startsWith("local:")

    /** Laufwerke: Interner Speicher, SD-Karten, USB-Sticks, SSDs – plus Schnellzugriff-Ordner. */
    fun roots(): List<Root> {
        val out = mutableListOf<Root>()
        val ext = Environment.getExternalStorageDirectory()
        out.add(Root("local:int", "Interner Speicher", "phone", ext, false))
        try {
            val sm = ctx.getSystemService(Context.STORAGE_SERVICE) as StorageManager
            for (v in sm.storageVolumes) {
                if (v.isPrimary) continue
                val dir: File? = if (Build.VERSION.SDK_INT >= 30) v.directory else try { v.javaClass.getMethod("getPathFile").invoke(v) as? File } catch (e: Exception) { null }
                if (dir == null || !dir.exists()) continue
                val desc = v.getDescription(ctx) ?: dir.name
                val usb = desc.contains("USB", true) || (!desc.contains("SD", true) && v.isRemovable && !desc.contains("Karte", true))
                val label = volLabel(dir) ?: desc
                out.add(Root("local:" + (v.uuid ?: dir.name), if (label != desc) "$label ($desc)" else desc, if (usb) "usb" else "sdcard", dir, true))
            }
        } catch (e: Exception) { }
        fun quick(id: String, name: String, sub: String) { val f = File(ext, sub); if (f.isDirectory) out.add(Root(id, name, "folder", f, false, true)) }
        quick("local:dcim", "Kamera", Environment.DIRECTORY_DCIM)
        quick("local:pics", "Bilder", Environment.DIRECTORY_PICTURES)
        quick("local:dl", "Downloads", Environment.DIRECTORY_DOWNLOADS)
        quick("local:docs", "Dokumente", Environment.DIRECTORY_DOCUMENTS)
        quick("local:movies", "Videos", Environment.DIRECTORY_MOVIES)
        quick("local:music", "Musik", Environment.DIRECTORY_MUSIC)
        return out
    }

    /** Name einer Speicherkarte (Kameras schreiben ihn in die Karte, z. B. „EOS_DIGITAL“) – Android kennt nur „SD-Karte“. */
    private fun volLabel(dir: File): String? = null

    fun root(id: String) = roots().firstOrNull { it.id == id } ?: throw IOException("Ort nicht gefunden (Karte entfernt?)")

    fun resolve(rootId: String, path: String?): Pair<Root, File> {
        val r = root(rootId)
        val rel = (path ?: "").replace('\\', '/').trim('/')
        if (rel.split('/').any { it == ".." }) throw IOException("Ungültiger Pfad")
        val f = if (rel.isEmpty()) r.path else File(r.path, rel)
        return r to f
    }

    var onNeedAccess: (() -> Unit)? = null

    fun hasAccess(): Boolean = if (Build.VERSION.SDK_INT >= 30) Environment.isExternalStorageManager()
        else ctx.checkSelfPermission(android.Manifest.permission.WRITE_EXTERNAL_STORAGE) == android.content.pm.PackageManager.PERMISSION_GRANTED

    private val IMG = setOf("jpg", "jpeg", "png", "gif", "webp", "heic", "heif", "bmp", "avif", "dng", "cr2", "cr3", "nef", "arw", "raf", "orf", "rw2")
    private val VID = setOf("mp4", "mov", "m4v", "mkv", "webm", "avi", "3gp", "mts", "m2ts", "ts", "wmv", "flv", "mpg", "mpeg", "lrv", "insv")
    private val AUD = setOf("mp3", "m4a", "flac", "wav", "ogg", "opus", "aac", "wma", "amr")
    fun kindOf(name: String, dir: Boolean): String {
        if (dir) return "folder"
        val e = name.substringAfterLast('.', "").lowercase()
        return when {
            e in IMG -> "image"; e in VID -> "video"; e in AUD -> "audio"; e == "pdf" -> "pdf"
            e in setOf("zip", "rar", "7z", "tar", "gz", "bz2", "xz") -> "archive"
            e in setOf("doc", "docx", "odt", "txt", "md", "rtf", "xls", "xlsx", "ods", "csv", "ppt", "pptx") -> "doc"
            e in setOf("apk", "json", "xml", "yaml", "yml", "sh", "py", "js", "html") -> "code"
            else -> "file"
        }
    }

    fun entry(f: File): JSONObject {
        val dir = f.isDirectory
        return JSONObject().put("name", f.name).put("dir", dir).put("size", if (dir) JSONObject.NULL else f.length())
            .put("mtime", f.lastModified() / 1000).put("ctime", f.lastModified() / 1000).put("kind", kindOf(f.name, dir)).put("hidden", f.name.startsWith("."))
    }

    // ---------------------------------------------------------------- Anfragen der Oberfläche
    fun rootsJson(server: JSONObject?): JSONObject {
        val arr = JSONArray()
        for (r in roots()) {
            val st = try { StatFs(r.path.path) } catch (e: Exception) { null }
            arr.put(JSONObject().put("id", r.id).put("name", r.name).put("kind", r.kind).put("mounted", true).put("local", true).put("writable", true)
                .put("free", if (r.folder || st == null) JSONObject.NULL else st.availableBytes).put("total", if (r.folder || st == null) JSONObject.NULL else st.totalBytes)
                .put("removable", r.removable))
        }
        val o = server ?: JSONObject().put("offline", true)
        val srv = o.optJSONArray("roots") ?: JSONArray()
        for (i in 0 until srv.length()) arr.put(srv.get(i))
        o.put("roots", arr)
        return o
    }

    fun get(ep: String, q: (String) -> String, range: String?): WebResourceResponse {
        if (!hasAccess()) { onNeedAccess?.invoke(); return json(403, JSONObject().put("error", "Kein Zugriff auf die Dateien dieses Geräts – bitte „Zugriff auf alle Dateien“ erlauben.").put("needAccess", true)) }
        return when (ep) {
            "list" -> json(200, list(q("root"), q("path"), q("hidden") == "1"))
            "tree" -> json(200, tree(q("root"), q("path")))
            "info" -> json(200, info(q("root"), q("path")))
            "search" -> json(200, search(q("root"), q("path"), q("q")))
            "meta" -> json(200, JSONObject().put("items", JSONObject()).put("pending", 0))
            "media" -> json(200, media(q("root"), q("path"), q("recursive") == "1", q("kinds")))
            "probe" -> json(200, JSONObject().put("mode", "direct").put("hw", false))
            "read" -> { val (_, f) = resolve(q("root"), q("path")); json(200, JSONObject().put("text", if (f.length() < 2_000_000) f.readText() else "").put("size", f.length())) }
            "history" -> json(200, JSONObject().put("items", JSONArray()))
            "raw" -> { val (_, f) = resolve(q("root"), q("path")); if (!f.isFile) json(404, JSONObject().put("error", "Nicht gefunden")) else Proxy.localFile(f, range, q("dl") == "1") }
            "thumb" -> thumb(q("root"), q("path"), q("size").toIntOrNull() ?: 320)
            else -> json(400, JSONObject().put("error", "Für Orte auf diesem Gerät nicht verfügbar"))
        }
    }

    fun post(ep: String, b: JSONObject, w: RpWeb?): WebResourceResponse {
        if (!hasAccess()) { onNeedAccess?.invoke(); return json(403, JSONObject().put("error", "Kein Zugriff auf die Dateien dieses Geräts – bitte „Zugriff auf alle Dateien“ erlauben.").put("needAccess", true)) }
        val root = b.optString("root")
        return when (ep) {
            "mkdir" -> { val (_, d) = resolve(root, b.optString("path")); val n = clean(b.optString("name")); if (!File(d, n).mkdirs()) throw IOException("Ordner konnte nicht angelegt werden"); json(200, JSONObject().put("ok", true).put("name", n)) }
            "newfile" -> { val (_, d) = resolve(root, b.optString("path")); val n = clean(b.optString("name")); val f = File(d, n); if (f.exists()) throw IOException("Gibt es schon"); f.createNewFile(); json(200, JSONObject().put("ok", true).put("name", n)) }
            "rename" -> { val (_, f) = resolve(root, b.optString("path")); val t = File(f.parentFile, clean(b.optString("name"))); if (t.exists()) throw IOException("Gibt es schon"); if (!f.renameTo(t)) throw IOException("Umbenennen nicht möglich"); json(200, JSONObject().put("ok", true)) }
            "delete" -> {
                val ps = b.optJSONArray("paths") ?: JSONArray(); var n = 0
                for (i in 0 until ps.length()) { val (_, f) = resolve(root, ps.optString(i)); if (f.deleteRecursively()) n++ }
                json(200, JSONObject().put("ok", true).put("deleted", n).put("permanent", true))
            }
            "write" -> { val (_, f) = resolve(root, b.optString("path")); f.writeText(b.optString("text")); json(200, JSONObject().put("ok", true)) }
            "transfer" -> json(200, transfer(b))
            else -> json(400, JSONObject().put("error", "Für Orte auf diesem Gerät nicht verfügbar"))
        }
    }

    fun upload(q: (String) -> String, body: ByteArray): WebResourceResponse {
        val (_, d) = resolve(q("root"), q("path"))
        val name = clean(q("name")); val off = q("offset").toLongOrNull() ?: 0; val total = q("total").toLongOrNull() ?: 0
        val part = File(d, ".$name.rp-upload")
        if (off == 0L) part.delete()
        java.io.RandomAccessFile(part, "rw").use { it.seek(off); it.write(body) }
        val now = off + body.size
        if (now >= total) {
            var t = File(d, name); var k = 2
            while (t.exists()) { t = File(d, name.substringBeforeLast('.', name) + " ($k)" + (if (name.contains('.')) "." + name.substringAfterLast('.') else "")); k++ }
            part.renameTo(t)
            return json(200, JSONObject().put("done", true).put("name", t.name))
        }
        return json(200, JSONObject().put("offset", now))
    }

    private fun clean(n0: String): String {
        val n = n0.trim()
        if (n.isEmpty() || n == "." || n == ".." || n.any { it in "/\\:*?\"<>|" }) throw IOException("Ungültiger Name")
        return n
    }

    private fun list(root: String, path: String, hidden: Boolean): JSONObject {
        val (_, d) = resolve(root, path)
        if (!d.isDirectory) throw IOException("Ordner nicht gefunden")
        val items = JSONArray()
        for (f in d.listFiles() ?: emptyArray()) {
            if (!hidden && f.name.startsWith(".")) continue
            items.put(entry(f))
        }
        return JSONObject().put("root", root).put("path", path.trim('/')).put("items", items).put("writable", d.canWrite())
    }

    private fun tree(root: String, path: String): JSONObject {
        val (_, d) = resolve(root, path)
        val rel = path.trim('/')
        val dirs = JSONArray()
        (d.listFiles() ?: emptyArray()).filter { it.isDirectory && !it.name.startsWith(".") }.sortedBy { it.name.lowercase() }
            .forEach { dirs.put(JSONObject().put("name", it.name).put("path", if (rel.isEmpty()) it.name else "$rel/${it.name}")) }
        return JSONObject().put("root", root).put("path", rel).put("dirs", dirs)
    }

    private fun info(root: String, path: String): JSONObject {
        val (r, f) = resolve(root, path)
        val rel = path.trim('/')
        val o = entry(f).put("root", root).put("path", rel).put("writable", f.canWrite())
        if (rel.isEmpty()) o.put("name", r.name)
        if (f.isDirectory) {
            var size = 0L; var files = 0; var dirs = 0; val t0 = System.currentTimeMillis(); var partial = false
            for (x in f.walkTopDown()) { if (System.currentTimeMillis() - t0 > 1500) { partial = true; break }; if (x == f) continue; if (x.isDirectory) dirs++ else { files++; size += x.length() } }
            o.put("size", size).put("files", files).put("dirs", dirs).put("partial", partial)
        } else if (kindOf(f.name, false) == "image") {
            try {
                val ex = ExifInterface(f.path)
                ex.getAttribute(ExifInterface.TAG_MODEL)?.let { o.put("camera", ((ex.getAttribute(ExifInterface.TAG_MAKE) ?: "") + " " + it).trim()) }
                ex.getAttribute(ExifInterface.TAG_DATETIME_ORIGINAL)?.let { o.put("taken", it) }
            } catch (e: Exception) { }
        }
        return o
    }

    private fun search(root: String, path: String, q0: String): JSONObject {
        val (_, d) = resolve(root, path)
        val q = q0.lowercase(); val items = JSONArray(); val base = d.path.length + 1
        val t0 = System.currentTimeMillis()
        for (f in d.walkTopDown()) {
            if (System.currentTimeMillis() - t0 > 4000 || items.length() >= 500) break
            if (f == d || !f.name.lowercase().contains(q)) continue
            items.put(entry(f).put("rel", (path.trim('/').let { if (it.isEmpty()) "" else "$it/" }) + f.path.substring(base)))
        }
        return JSONObject().put("root", root).put("path", path).put("items", items)
    }

    private fun media(root: String, path: String, rec: Boolean, kinds0: String): JSONObject {
        val (_, d) = resolve(root, path)
        val kinds = kinds0.ifEmpty { "image,video" }.split(',').toSet()
        val items = JSONArray(); val base = d.path.length + 1
        val seq = if (rec) d.walkTopDown() else (d.listFiles() ?: emptyArray()).asSequence()
        for (f in seq) {
            if (!f.isFile || f.name.startsWith(".")) continue
            val k = kindOf(f.name, false); if (k !in kinds) continue
            items.put(entry(f).put("path", (path.trim('/').let { if (it.isEmpty()) "" else "$it/" }) + f.path.substring(base)))
            if (items.length() >= 20000) break
        }
        return JSONObject().put("root", root).put("path", path).put("items", items)
    }

    // ---------------------------------------------------------------- Vorschaubilder
    private fun thumb(root: String, path: String, size: Int): WebResourceResponse {
        val (_, f) = resolve(root, path)
        val key = Integer.toHexString((f.path + "|" + f.length() + "|" + f.lastModified() + "|" + size).hashCode())
        val cf = File(ctx.cacheDir, "lthumbs/$key.jpg")
        if (cf.isFile) return WebResourceResponse("image/jpeg", null, 200, "OK", mapOf("Cache-Control" to "private, max-age=86400"), cf.inputStream())
        val bm: Bitmap? = try {
            when (kindOf(f.name, false)) {
                "image" -> decodeImage(f, size)
                "video" -> MediaMetadataRetriever().let { mr -> try { mr.setDataSource(f.path); val b = if (Build.VERSION.SDK_INT >= 27) mr.getScaledFrameAtTime(1_000_000, MediaMetadataRetriever.OPTION_CLOSEST_SYNC, size, size) else mr.frameAtTime; b } finally { mr.release() } }
                else -> null
            }
        } catch (e: Exception) { null }
        if (bm == null) return json(404, JSONObject().put("error", "Keine Vorschau"))
        val bo = ByteArrayOutputStream(); bm.compress(Bitmap.CompressFormat.JPEG, 82, bo)
        val data = bo.toByteArray()
        try { cf.parentFile?.mkdirs(); cf.writeBytes(data) } catch (e: Exception) { }
        return WebResourceResponse("image/jpeg", null, 200, "OK", mapOf("Cache-Control" to "private, max-age=86400"), ByteArrayInputStream(data))
    }

    private fun decodeImage(f: File, size: Int): Bitmap? {
        // RAW-Fotos: eingebettetes Vorschaubild aus den EXIF-Daten
        val ex = try { ExifInterface(f.path) } catch (e: Exception) { null }
        val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(f.path, o)
        var bm: Bitmap? = null
        if (o.outWidth > 0) {
            var s = 1; while (o.outWidth / (s * 2) >= size && o.outHeight / (s * 2) >= size) s *= 2
            bm = BitmapFactory.decodeFile(f.path, BitmapFactory.Options().apply { inSampleSize = s })
        }
        if (bm == null) ex?.thumbnailBitmap?.let { bm = it }
        val b = bm ?: return null
        val rot = when (ex?.getAttributeInt(ExifInterface.TAG_ORIENTATION, 1)) { 6 -> 90f; 3 -> 180f; 8 -> 270f; else -> 0f }
        return if (rot != 0f) Bitmap.createBitmap(b, 0, 0, b.width, b.height, Matrix().apply { postRotate(rot) }, true) else b
    }

    // ---------------------------------------------------------------- Kopieren / Verschieben (Gerät ↔ Gerät ↔ Server)
    private fun q(x: String) = URLEncoder.encode(x, "UTF-8").replace("+", "%20")

    private fun transfer(b: JSONObject): JSONObject {
        val op = b.optString("op", "copy")
        val items = b.optJSONArray("items") ?: JSONArray()
        val dest = b.optJSONObject("dest") ?: JSONObject()
        val droot = dest.optString("root"); val dpath = dest.optString("path")
        val n = items.length()
        val t = Transfers.start(if (op == "move") "move" else "copy", if (n == 1) items.getJSONObject(0).optString("path").substringAfterLast('/') else "$n Elemente",
            if (isLocal(droot)) "dieses Gerät" else "Server")
        pool.execute {
            try {
                // vorher zählen (Fortschritt)
                var total = 0L; var files = 0
                for (i in 0 until n) { val it = items.getJSONObject(i); if (isLocal(it.optString("root"))) resolve(it.optString("root"), it.optString("path")).second.walkTopDown().filter { f -> f.isFile }.forEach { f -> total += f.length(); files++ } }
                if (total > 0) { t.total = total; t.totalFiles = files }
                for (i in 0 until n) {
                    val it = items.getJSONObject(i); val sr = it.optString("root"); val sp = it.optString("path")
                    t.check()
                    when {
                        isLocal(sr) && isLocal(droot) -> {
                            val src = resolve(sr, sp).second; val dd = resolve(droot, dpath).second
                            val target = unique(File(dd, src.name))
                            if (op == "move" && src.renameTo(target)) { t.add(target.walkTopDown().filter { f -> f.isFile }.sumOf { f -> f.length() }); continue }
                            copyTree(src, target, t)
                            if (op == "move") src.deleteRecursively()
                        }
                        isLocal(sr) -> { uploadTree(resolve(sr, sp).second, droot, dpath, t); if (op == "move") resolve(sr, sp).second.deleteRecursively() }
                        else -> { downloadTree(sr, sp, resolve(droot, dpath).second, t); if (op == "move") Server.json("POST", "/api/fm/delete", JSONObject().put("root", sr).put("paths", JSONArray().put(sp))) }
                    }
                }
                Transfers.end(t)
            } catch (e: Exception) { Transfers.end(t, e) }
            Offline.onChange?.invoke()
        }
        return JSONObject().put("ok", true).put("local", true)
    }

    private fun unique(f: File): File {
        if (!f.exists()) return f
        val n = f.name; val stem = n.substringBeforeLast('.', n); val ext = if (n.contains('.') && !f.isDirectory) "." + n.substringAfterLast('.') else ""
        var k = 2; var t: File
        do { t = File(f.parentFile, "$stem ($k)$ext"); k++ } while (t.exists())
        return t
    }

    fun copyTree(src: File, dst: File, t: Transfers.T?) {
        if (src.isDirectory) { dst.mkdirs(); for (c in src.listFiles() ?: emptyArray()) copyTree(c, File(dst, c.name), t); return }
        dst.parentFile?.mkdirs()
        val tmp = File(dst.parentFile, "." + dst.name + ".rp-part")
        try {
            src.inputStream().use { i -> tmp.outputStream().use { o -> val buf = ByteArray(1 shl 18); var r: Int
                while (i.read(buf).also { r = it } > 0) { t?.check(); o.write(buf, 0, r); t?.add(r.toLong()) } } }
            if (!tmp.renameTo(dst)) throw IOException("Speichern nicht möglich: ${dst.name}")
            dst.setLastModified(src.lastModified())
            t?.let { it.files++ }
        } catch (e: Exception) { tmp.delete(); throw e }
    }

    fun uploadFile(f: File, root: String, dir: String, t: Transfers.T?, name: String = f.name) {
        val total = f.length(); var off = 0L; val CH = 4 shl 20
        java.io.RandomAccessFile(f, "r").use { raf ->
            do {
                t?.check()
                val n = minOf(CH.toLong(), total - off).toInt(); val buf = ByteArray(n)
                raf.seek(off); raf.readFully(buf)
                val r = Server.call("PUT", "/api/fm/upload?root=${q(root)}&path=${q(dir)}&name=${q(name)}&offset=$off&total=$total&conflict=overwrite", buf, "application/octet-stream", null)
                val txt = r.use { it.body?.string() ?: "{}" }
                val j = try { JSONObject(txt) } catch (e: Exception) { JSONObject() }
                if (!r.isSuccessful) throw IOException(j.optString("error").ifEmpty { "Fehler ${r.code}" })
                t?.add(n.toLong())
                if (j.has("done")) break
                off = j.optLong("offset", off + n)
            } while (off < total || total == 0L)
        }
        t?.let { it.files++ }
    }

    private fun uploadTree(f: File, root: String, dir: String, t: Transfers.T?) {
        if (f.isFile) { uploadFile(f, root, dir, t); return }
        try { Server.json("POST", "/api/fm/mkdir", JSONObject().put("root", root).put("path", dir).put("name", f.name)) } catch (e: Exception) { }
        val sub = if (dir.isEmpty()) f.name else "$dir/${f.name}"
        for (c in f.listFiles() ?: emptyArray()) uploadTree(c, root, sub, t)
    }

    private fun downloadTree(root: String, path: String, destDir: File, t: Transfers.T?) {
        val info = Server.json("GET", "/api/fm/info?root=${q(root)}&path=${q(path)}")
        val name = info.optString("name").ifEmpty { path.substringAfterLast('/') }
        if (!info.optBoolean("dir")) {
            val target = unique(File(destDir, name)); val tmp = File(destDir, ".$name.rp-part")
            try { tmp.outputStream().use { o -> Files.fetch("/api/fm/raw?root=${q(root)}&path=${q(path)}&dl=1", o, t) } } catch (e: Exception) { tmp.delete(); throw e }
            tmp.renameTo(target); t?.let { it.files++ }; return
        }
        val sub = unique(File(destDir, name)); sub.mkdirs()
        val l = Server.json("GET", "/api/fm/list?root=${q(root)}&path=${q(path)}")
        val arr = l.optJSONArray("items") ?: JSONArray()
        for (i in 0 until arr.length()) downloadTree(root, path.trimEnd('/') + "/" + arr.getJSONObject(i).optString("name"), sub, t)
    }

    fun json(code: Int, o: JSONObject) = WebResourceResponse("application/json", "utf-8", code, if (code < 400) "OK" else "Fehler",
        mapOf("Cache-Control" to "no-store"), ByteArrayInputStream(o.toString().toByteArray()))
}
