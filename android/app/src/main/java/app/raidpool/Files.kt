package app.raidpool

import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.ContentValues
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.webkit.MimeTypeMap
import androidx.core.content.FileProvider
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.io.OutputStream
import kotlin.concurrent.thread

/** Öffnen in anderen Apps, Teilen über Android, Herunterladen nach „Downloads“. */
object Files {
    private fun safe(n: String) = n.replace(Regex("[\\\\/:*?\"<>|]"), "_").take(120).ifEmpty { "Datei" }
    fun mime(name: String) = MimeTypeMap.getSingleton().getMimeTypeFromExtension(name.substringAfterLast('.', "").lowercase()) ?: "application/octet-stream"

    /** Adresse aus der Oberfläche (…/web/api/fm/raw?…) → Pfad beim Server (/api/fm/raw?…). */
    private fun apiPath(url: String): String {
        val u = Uri.parse(url)
        val p = (u.encodedPath ?: "").removePrefix("/web")
        return p + (u.encodedQuery?.let { "?$it" } ?: "")
    }

    fun fetch(path: String, out: OutputStream, t: Transfers.T?) {
        // Datei auf diesem Gerät: direkt lesen
        val pu = Uri.parse("http://x" + path)
        val lr = pu.getQueryParameter("root")
        if (LocalFs.isLocal(lr) && pu.path == "/api/fm/raw") {
            val f = LocalFs.resolve(lr!!, pu.getQueryParameter("path")).second
            if (t != null && t.total <= 0) t.total = f.length()
            f.inputStream().use { i -> val buf = ByteArray(1 shl 16); var n: Int; while (i.read(buf).also { n = it } > 0) { t?.check(); out.write(buf, 0, n); t?.add(n.toLong()) } }
            return
        }
        Server.call("GET", path, null, null, null).use { r ->
            if (!r.isSuccessful) {
                val e = try { JSONObject(r.body?.string() ?: "").optString("error") } catch (x: Exception) { "" }
                throw IOException(e.ifEmpty { "Fehler ${r.code}" })
            }
            val len = r.body?.contentLength() ?: -1
            if (t != null && t.total <= 0 && len > 0) t.total = len
            val inp = r.body!!.byteStream(); val buf = ByteArray(1 shl 16); var n: Int
            while (inp.read(buf).also { n = it } > 0) { t?.check(); out.write(buf, 0, n); t?.add(n.toLong()) }
        }
    }

    private fun cached(act: BaseActivity, url: String, name: String, size: Long, mtime: Long, t: Transfers.T?): File {
        val dir = File(act.cacheDir, "open/" + Integer.toHexString((url.substringBefore("&dl=") + mtime).hashCode())).apply { mkdirs() }
        val f = File(dir, safe(name))
        if (f.exists() && (size <= 0 || f.length() == size)) { t?.let { it.done += f.length() }; return f }
        val tmp = File(dir, f.name + ".part")
        try { tmp.outputStream().use { o -> fetch(apiPath(url), o, t) } } catch (e: Exception) { tmp.delete(); throw e }
        tmp.renameTo(f)
        return f
    }

    private fun uri(act: BaseActivity, f: File): Uri = FileProvider.getUriForFile(act, act.packageName + ".files", f)

    fun open(act: BaseActivity, w: RpWeb, m: JSONObject) {
        if (m.optBoolean("dir")) { w.toast("Ordner werden in der App geöffnet"); return }
        val name = m.optString("name"); val url = m.optString("raw")
        val off = if (LocalFs.isLocal(m.optString("root"))) LocalFs.resolve(m.optString("root"), m.optString("path")).second else Offline.local(m.optString("root"), m.optString("path"))
        thread {
            val t = if (off == null) Transfers.start("open", name, "Öffnen", m.optLong("size", -1)) else null
            try {
                val f = off ?: cached(act, url, name, m.optLong("size"), m.optLong("mtime"), t)
                t?.let { Transfers.end(it) }
                act.runOnUiThread {
                    val i = Intent(Intent.ACTION_VIEW).setDataAndType(uri(act, f), mime(name)).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
                    try { act.startActivity(Intent.createChooser(i, "Öffnen mit")) } catch (e: ActivityNotFoundException) { w.toast("Keine App zum Öffnen von „$name“ gefunden") }
                }
            } catch (e: Exception) { t?.let { Transfers.end(it, e) } ?: w.toast("Öffnen nicht möglich: ${e.message}") }
        }
    }

    fun share(act: BaseActivity, w: RpWeb, items: JSONArray) {
        if (items.length() == 0) return
        thread {
            val sum = (0 until items.length()).sumOf { items.getJSONObject(it).optLong("size") }
            val t = Transfers.start("share", if (items.length() == 1) items.getJSONObject(0).optString("name") else "${items.length()} Dateien", "Teilen", if (sum > 0) sum else -1)
            try {
                val uris = ArrayList<Uri>()
                t.totalFiles = items.length()
                for (k in 0 until items.length()) {
                    val x = items.getJSONObject(k)
                    uris.add(uri(act, cached(act, x.optString("raw"), x.optString("name"), x.optLong("size"), 0, t))); t.files = k + 1
                }
                Transfers.end(t)
                act.runOnUiThread {
                    val names = (0 until items.length()).map { items.getJSONObject(it).optString("name") }
                    val types = names.map { mime(it) }.distinct()
                    val type = if (types.size == 1) types[0] else types.map { it.substringBefore('/') }.distinct().singleOrNull()?.let { "$it/*" } ?: "*/*"
                    val i = if (uris.size == 1) Intent(Intent.ACTION_SEND).putExtra(Intent.EXTRA_STREAM, uris[0])
                    else Intent(Intent.ACTION_SEND_MULTIPLE).putParcelableArrayListExtra(Intent.EXTRA_STREAM, uris)
                    i.type = type
                    i.clipData = ClipData.newRawUri(names.first(), uris[0]).also { c -> uris.drop(1).forEach { c.addItem(ClipData.Item(it)) } }
                    i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                    act.startActivity(Intent.createChooser(i, "Teilen"))
                }
            } catch (e: Exception) { Transfers.end(t, e) }
        }
    }

    fun download(act: BaseActivity, w: RpWeb, url: String, name0: String) {
        val name = safe(name0)
        thread {
            val t = Transfers.start("download", name, "Downloads/RAIDPool")
            try {
                if (Build.VERSION.SDK_INT >= 29) {
                    val cv = ContentValues().apply {
                        put(MediaStore.Downloads.DISPLAY_NAME, name); put(MediaStore.Downloads.MIME_TYPE, mime(name))
                        put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/RAIDPool"); put(MediaStore.Downloads.IS_PENDING, 1)
                    }
                    val cr = act.contentResolver
                    val u = cr.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, cv) ?: throw IOException("Speichern nicht möglich")
                    try {
                        cr.openOutputStream(u)!!.use { o -> fetch(apiPath(url), o, t) }
                        cv.clear(); cv.put(MediaStore.Downloads.IS_PENDING, 0); cr.update(u, cv, null, null)
                    } catch (e: Exception) { cr.delete(u, null, null); throw e }
                    Transfers.end(t)
                } else {
                    val dir = File(act.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS), "").apply { mkdirs() }
                    val f = File(dir, name)
                    try { f.outputStream().use { o -> fetch(apiPath(url), o, t) } } catch (e: Exception) { f.delete(); throw e }
                    Transfers.end(t)
                }
            } catch (e: Exception) { Transfers.end(t, e) }
        }
    }
}
