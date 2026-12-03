package app.raidpool

import android.content.Context
import android.content.Intent
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.os.Environment
import android.os.StatFs
import androidx.exifinterface.media.ExifInterface
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.net.URLEncoder
import java.security.MessageDigest
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.UUID
import java.util.concurrent.Executors

/**
 * Kartensicherung: Kamerakarten (SD, USB) erkennen und sichern – aufs Handy, auf eine SSD und (bei WLAN) zum Server.
 * Für jede Karte gibt es einen Index; beim nächsten Einstecken werden nur fehlende Dateien ergänzt.
 */
object CardBackup {
    private val ctx get() = App.ctx
    private val dir by lazy { File(ctx.filesDir, "cards").apply { mkdirs() } }
    private val work = Executors.newSingleThreadExecutor()
    private val up = Executors.newSingleThreadExecutor()
    private val cards = HashMap<String, JSONObject>()
    @Volatile var job: JSONObject? = null           // laufende Sicherung (für die Oberfläche)
    @Volatile var upJob: JSONObject? = null         // laufende Übertragung zum Server
    @Volatile private var cancel = false
    @Volatile private var upMobile = false
    var onChange: (() -> Unit)? = null
    var onCard: ((String) -> Unit)? = null          // neue Kamerakarte eingesteckt (Volume-ID)
    private val prompted = HashSet<String>()

    // ------------------------------------------------------------ Einstellungen
    private val prefs get() = ctx.getSharedPreferences("backup", Context.MODE_PRIVATE)
    fun settings(): JSONObject = JSONObject().put("auto", prefs.getBoolean("auto", true)).put("wifiOnly", prefs.getBoolean("wifiOnly", true))
        .put("mobileAsk", prefs.getBoolean("mobileAsk", true)).put("night", prefs.getBoolean("night", false)).put("verify", prefs.getBoolean("verify", true))
        .put("delPhone", prefs.getBoolean("delPhone", false)).put("serverRoot", prefs.getString("serverRoot", "") ?: "")
        .put("pattern", prefs.getString("pattern", "Fotos/Kamera/{Kamera}/{Datum}") ?: "")
    fun setSettings(o: JSONObject) {
        val e = prefs.edit()
        for (k in listOf("auto", "wifiOnly", "mobileAsk", "night", "verify", "delPhone")) if (o.has(k)) e.putBoolean(k, o.optBoolean(k))
        for (k in listOf("serverRoot", "pattern")) if (o.has(k)) e.putString(k, o.optString(k))
        e.apply()
    }

    // ------------------------------------------------------------ Karten erkennen
    private val MEDIA = setOf("jpg", "jpeg", "heic", "heif", "png", "dng", "cr2", "cr3", "crw", "nef", "nrw", "arw", "srf", "sr2", "raf", "orf", "rw2", "pef", "srw", "x3f", "3fr", "iiq",
        "mp4", "mov", "m4v", "mts", "m2ts", "avi", "mxf", "insv", "insp", "lrv", "lrf", "thm", "srt", "wav", "xml", "xmp", "mpg", "360")
    private val CAM_DIRS = listOf("DCIM", "PRIVATE", "AVCHD", "MP_ROOT", "CLIP", "XDROOT", "DJI", "M4ROOT")

    fun isCameraCard(root: File) = CAM_DIRS.any { File(root, it).isDirectory }

    /** Eingesteckte Karten/Sticks mit Kameraordnern. */
    fun mounted(): List<LocalFs.Root> = LocalFs.roots().filter { it.removable && !it.folder && it.path.canRead() && isCameraCard(it.path) }

    /** Sicherungsziele: weitere Laufwerke (SSD, Stick ohne Kameraordner). */
    fun ssds(): List<LocalFs.Root> = LocalFs.roots().filter { it.removable && !it.folder && it.path.canWrite() && !isCameraCard(it.path) }

    private fun camFiles(root: File): List<File> {
        val out = mutableListOf<File>()
        for (d in CAM_DIRS) { val f = File(root, d); if (f.isDirectory) f.walkTopDown().filter { it.isFile && !it.name.startsWith(".") && it.extension.lowercase() in MEDIA }.forEach { out.add(it) } }
        return out
    }

    private fun camera(root: File, files: List<File>): String {
        files.firstOrNull { it.extension.lowercase() in setOf("jpg", "jpeg") }?.let { f ->
            try { val ex = ExifInterface(f.path); val mk = ex.getAttribute(ExifInterface.TAG_MAKE) ?: ""; val md = ex.getAttribute(ExifInterface.TAG_MODEL) ?: ""
                val name = if (md.startsWith(mk, true)) md else "$mk $md"; if (name.isNotBlank()) return name.trim().replaceFirstChar { it.uppercase() } } catch (e: Exception) { }
        }
        val names = (File(root, "DCIM").list() ?: emptyArray()).joinToString(" ").uppercase()
        return when {
            "CANON" in names -> "Canon"; "NIKON" in names -> "Nikon"; "MSDCF" in names || File(root, "PRIVATE/M4ROOT").isDirectory -> "Sony"
            "GOPRO" in names -> "GoPro"; "DJI" in names || "MEDIA" in names -> "DJI"; "FUJI" in names -> "Fujifilm"; "OLYMP" in names || "OMSYS" in names -> "OM System"
            "PANA" in names || "LUMIX" in names -> "Panasonic"; "INSTA" in names -> "Insta360"; else -> "Kamera"
        }
    }

    /** Karten-ID: Markierungsdatei auf der Karte (bleibt bis zum Formatieren), sonst Volume-ID. */
    private fun cardId(root: LocalFs.Root): String {
        val m = File(root.path, ".raidpool-card")
        try { if (m.isFile) return m.readText().trim().take(40) } catch (e: Exception) { }
        val id = "c" + UUID.randomUUID().toString().replace("-", "").take(12)
        return try { m.writeText(id); id } catch (e: Exception) { "v" + root.id.removePrefix("local:").replace(Regex("[^A-Za-z0-9]"), "") }
    }

    private fun load(id: String): JSONObject = synchronized(cards) {
        cards.getOrPut(id) { try { JSONObject(File(dir, "$id.json").readText()) } catch (e: Exception) { JSONObject().put("id", id).put("files", JSONObject()).put("sessions", JSONArray()) } }
    }
    private fun save(c: JSONObject) = synchronized(cards) { try { File(dir, c.getString("id") + ".json").writeText(c.toString()) } catch (e: Exception) { } }
    private fun all(): List<JSONObject> = (dir.listFiles() ?: emptyArray()).filter { it.name.endsWith(".json") }.map { load(it.name.removeSuffix(".json")) }

    /** Beim Einstecken bzw. Start: Kamerakarte gefunden, die noch nicht gefragt wurde → Oberfläche fragt. */
    fun checkMounted() {
        if (!prefs.getBoolean("auto", true) || !LocalFs.hasAccess()) return
        for (r in mounted()) {
            if (!prompted.add(r.id)) continue
            val s = scan(r.id)
            if (s.optInt("newCount") > 0) onCard?.invoke(r.id)
        }
        val ids = mounted().map { it.id }.toSet(); prompted.retainAll(ids)
    }

    // ------------------------------------------------------------ Überblick
    fun scan(volId: String): JSONObject {
        val r = LocalFs.root(volId)
        val id = cardId(r)
        val c = load(id)
        val files = camFiles(r.path)
        if (!c.has("camera")) { c.put("camera", camera(r.path, files)); c.put("name", r.name); save(c) }
        val idx = c.getJSONObject("files")
        var newN = 0; var newB = 0L; var raw = 0; var jpg = 0; var vid = 0
        for (f in files) {
            val rel = f.path.removePrefix(r.path.path).trimStart('/')
            val e = idx.optJSONObject(rel)
            if (e != null && e.optLong("size") == f.length()) continue
            newN++; newB += f.length()
            when (f.extension.lowercase()) { "jpg", "jpeg", "heic" -> jpg++; "mp4", "mov", "mts", "m2ts", "avi", "mxf", "insv", "lrv" -> vid++; else -> if (LocalFs.kindOf(f.name, false) == "image") raw++ }
        }
        val last = c.optJSONArray("sessions")?.let { if (it.length() > 0) it.optJSONObject(it.length() - 1) else null }
        return JSONObject().put("vol", volId).put("card", id).put("name", c.optString("name", r.name)).put("camera", c.optString("camera"))
            .put("total", files.size).put("newCount", newN).put("newBytes", newB).put("raw", raw).put("jpg", jpg).put("video", vid)
            .put("done", idx.length()).put("last", last?.optLong("t") ?: 0)
            .put("size", try { StatFs(r.path.path).totalBytes } catch (e: Exception) { 0 })
    }

    fun targets(): JSONObject {
        val ph = Environment.getExternalStorageDirectory()
        val ssd = JSONArray(); for (s in ssds()) ssd.put(JSONObject().put("id", s.id).put("name", s.name).put("free", try { StatFs(s.path.path).availableBytes } catch (e: Exception) { 0 }))
        return JSONObject().put("phoneFree", StatFs(ph.path).availableBytes).put("ssd", ssd).put("online", Server.online).put("metered", metered())
            .put("settings", settings())
    }

    fun metered(): Boolean {
        val cm = ctx.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val n = cm.activeNetwork ?: return true
        val c = cm.getNetworkCapabilities(n) ?: return true
        return !c.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED)
    }

    /** Alle Karten mit Sicherungen und Status (Handy / Server / SSD). */
    fun list(): JSONObject {
        val arr = JSONArray()
        val mounted = mounted().associateBy { try { cardId(it) } catch (e: Exception) { "" } }
        for (c in all().sortedByDescending { it.optJSONArray("sessions")?.let { s -> if (s.length() > 0) s.optJSONObject(s.length() - 1)?.optLong("t") else 0 } ?: 0 }) {
            val files = c.optJSONObject("files") ?: JSONObject()
            val ses = JSONArray()
            val ss = c.optJSONArray("sessions") ?: JSONArray()
            for (i in ss.length() - 1 downTo 0) {
                val s = ss.getJSONObject(i); val rels = s.optJSONArray("files") ?: JSONArray()
                var n = 0; var b = 0L; var p = 0; var sv = 0; var sd = 0; var wSv = 0; var wSd = 0; var wP = 0
                for (k in 0 until rels.length()) { val e = files.optJSONObject(rels.getString(k)) ?: continue; n++; b += e.optLong("size")
                    if (e.optBoolean("p")) p++; if (e.optBoolean("s")) sv++; if (e.optBoolean("d")) sd++
                    if (e.optBoolean("wantS") && !e.optBoolean("s")) wSv++; if (e.optBoolean("wantD") && !e.optBoolean("d")) wSd++; if (e.optBoolean("wantP") && !e.optBoolean("p")) wP++ }
                ses.put(JSONObject().put("i", i).put("t", s.optLong("t")).put("count", n).put("bytes", b).put("phone", p).put("server", sv).put("ssd", sd)
                    .put("waitServer", wSv).put("waitSsd", wSd).put("waitPhone", wP))
            }
            val m = mounted[c.optString("id")]
            arr.put(JSONObject().put("card", c.optString("id")).put("name", c.optString("name")).put("camera", c.optString("camera")).put("files", files.length())
                .put("mounted", m?.id ?: JSONObject.NULL).put("sessions", ses))
        }
        return JSONObject().put("cards", arr).put("job", job ?: JSONObject.NULL).put("up", upJob ?: JSONObject.NULL).put("online", Server.online).put("metered", metered())
            .put("settings", settings())
    }

    // ------------------------------------------------------------ Sichern
    private fun pat(c: JSONObject, f: File) = SimpleDateFormat("yyyy-MM-dd", Locale.GERMANY).format(Date(f.lastModified()))
    private fun destRel(c: JSONObject, f: File): String =
        (c.optString("camera").ifBlank { "Kamera" }.replace(Regex("[\\\\/:*?\"<>|]"), "_")) + "/" + pat(c, f) + "/" + f.name

    private fun phoneBase() = File(Environment.getExternalStorageDirectory(), "RAIDPool Sicherung")

    fun start(volId: String, toPhone: Boolean, ssdId: String?, toServer: Boolean): JSONObject {
        if (job?.optString("state") == "läuft") throw IOException("Es läuft schon eine Sicherung")
        cancel = false
        val j = JSONObject().put("state", "läuft").put("vol", volId).put("done", 0).put("total", 0).put("bytes", 0L).put("totalBytes", 0L)
            .put("phone", toPhone).put("ssd", ssdId ?: JSONObject.NULL).put("server", toServer).put("t0", System.currentTimeMillis())
        job = j; BackupService.start(ctx); changed()
        work.execute { try { run(volId, toPhone, ssdId, toServer, j) } catch (e: Exception) { j.put("state", if (cancel) "abgebrochen" else "fehler").put("error", e.message ?: "Fehler") }
            changed(); BackupService.maybeStop(ctx); if (toServer) uploadPending(false) }
        return j
    }

    fun cancelJob() { cancel = true; upCancel = true }

    private fun run(volId: String, toPhone: Boolean, ssdId: String?, toServer: Boolean, j: JSONObject) {
        val r = LocalFs.root(volId)
        val c = load(cardId(r))
        val idx = c.getJSONObject("files")
        val files = camFiles(r.path).filter { f -> val e = idx.optJSONObject(f.path.removePrefix(r.path.path).trimStart('/'))
            e == null || e.optLong("size") != f.length() || (toPhone && !e.optBoolean("p")) || (ssdId != null && !e.optBoolean("d")) }
        j.put("total", files.size).put("totalBytes", files.sumOf { it.length() }); changed()
        val ssdRoot = ssdId?.let { LocalFs.root(it).path }
        val verify = prefs.getBoolean("verify", true)
        val rels = JSONArray()
        val sessionT = System.currentTimeMillis()
        for (f in files) {
            if (cancel) throw IOException("Abgebrochen")
            val rel = f.path.removePrefix(r.path.path).trimStart('/')
            val e = idx.optJSONObject(rel)?.takeIf { it.optLong("size") == f.length() } ?: JSONObject().put("size", f.length()).put("mtime", f.lastModified() / 1000).put("dest", destRel(c, f))
            j.put("file", f.name)
            if (toPhone && !e.optBoolean("p")) { copyVerified(f, File(phoneBase(), e.getString("dest")), verify); e.put("p", true).put("wantP", true) }
            if (ssdRoot != null && !e.optBoolean("d")) { copyVerified(f, File(File(ssdRoot, "RAIDPool Sicherung"), e.getString("dest")), verify); e.put("d", true).put("wantD", true).put("ssd", ssdId) }
            if (toServer) e.put("wantS", true)
            idx.put(rel, e); rels.put(rel)
            j.put("done", j.optInt("done") + 1).put("bytes", j.optLong("bytes") + f.length())
            if (j.optInt("done") % 10 == 0) { save(c); changed() }
        }
        if (rels.length() > 0) c.getJSONArray("sessions").put(JSONObject().put("t", sessionT).put("files", rels))
        save(c)
        j.put("state", "fertig").put("file", ""); changed()
    }

    private fun copyVerified(src: File, dst0: File, verify: Boolean) {
        var dst = dst0
        if (dst.exists() && dst.length() != src.length()) { var k = 2; while (dst.exists()) { dst = File(dst0.parentFile, dst0.nameWithoutExtension + " ($k)." + dst0.extension); k++ } }
        else if (dst.exists() && dst.length() == src.length()) return
        dst.parentFile?.mkdirs()
        val tmp = File(dst.parentFile, "." + dst.name + ".rp-part")
        val md = MessageDigest.getInstance("MD5")
        try {
            src.inputStream().use { i -> tmp.outputStream().use { o -> val buf = ByteArray(1 shl 18); var n: Int
                while (i.read(buf).also { n = it } > 0) { if (cancel) throw IOException("Abgebrochen"); o.write(buf, 0, n); md.update(buf, 0, n) } } }
            if (verify) {   // Kopie nachlesen und vergleichen
                val m2 = MessageDigest.getInstance("MD5")
                tmp.inputStream().use { i -> val buf = ByteArray(1 shl 18); var n: Int; while (i.read(buf).also { n = it } > 0) m2.update(buf, 0, n) }
                if (!md.digest().contentEquals(m2.digest())) throw IOException("Prüfsumme stimmt nicht: ${src.name}")
            }
            if (!tmp.renameTo(dst)) throw IOException("Speichern nicht möglich: ${dst.name}")
            dst.setLastModified(src.lastModified())
        } catch (e: Exception) { tmp.delete(); throw e }
    }

    // ------------------------------------------------------------ Zum Server (WLAN; mobile Daten nur von Hand)
    @Volatile private var upCancel = false
    private fun q(x: String) = URLEncoder.encode(x, "UTF-8").replace("+", "%20")

    /** Ausstehende Dateien zum Server – nur im WLAN, außer mobil ausdrücklich erlaubt. */
    fun uploadPending(mobile: Boolean) {
        if (mobile) upMobile = true
        if (upJob?.optString("state") == "läuft") return
        up.execute {
            val j = JSONObject().put("state", "läuft").put("done", 0).put("total", 0).put("bytes", 0L)
            try {
                Server.resolve()
                if (!Server.online) return@execute
                if (metered() && prefs.getBoolean("wifiOnly", true) && !upMobile) return@execute
                val pending = mutableListOf<Triple<JSONObject, String, JSONObject>>()
                for (c in all()) { val fs = c.getJSONObject("files"); for (k in fs.keys()) { val e = fs.getJSONObject(k); if (e.optBoolean("wantS") && !e.optBoolean("s")) pending.add(Triple(c, k, e)) } }
                if (pending.isEmpty()) return@execute
                upCancel = false; upJob = j; BackupService.start(ctx)
                j.put("total", pending.size).put("totalBytes", pending.sumOf { it.third.optLong("size") }); changed()
                val root = prefs.getString("serverRoot", "")?.ifEmpty { null } ?: defaultRoot() ?: throw IOException("Kein Server-Ort für die Sicherung eingestellt")
                val pattern = prefs.getString("pattern", "Fotos/Kamera/{Kamera}/{Datum}") ?: "Fotos/Kamera/{Kamera}/{Datum}"
                val made = HashSet<String>()
                val t = Transfers.start("backup", "Kartensicherung", "Server", j.optLong("totalBytes"))
                t.totalFiles = pending.size
                try {
                    for ((c, rel, e) in pending) {
                        if (upCancel) throw Transfers.Cancelled()
                        if (metered() && !upMobile && prefs.getBoolean("wifiOnly", true)) throw IOException("Kein WLAN mehr – geht weiter, sobald WLAN da ist")
                        val src = sourceOf(c, rel, e) ?: continue
                        val dest = e.getString("dest")      // Kamera/Datum/Name
                        val cam = dest.substringBefore('/'); val day = dest.substringAfter('/').substringBefore('/')
                        val folder = pattern.replace("{Kamera}", cam).replace("{Datum}", day).replace("{Karte}", c.optString("name")).trim('/')
                        if (made.add(folder)) mkdirs(root, folder)
                        j.put("file", src.name)
                        LocalFs.uploadFile(src, root, folder, t)
                        e.put("s", true).put("sPath", "$folder/${src.name}"); save(c)
                        j.put("done", j.optInt("done") + 1).put("bytes", j.optLong("bytes") + e.optLong("size")); changed()
                        if (prefs.getBoolean("delPhone", false) && e.optBoolean("p")) { File(phoneBase(), dest).delete(); e.put("p", false); save(c) }
                    }
                    Transfers.end(t); j.put("state", "fertig")
                } catch (x: Exception) { Transfers.end(t, x); j.put("state", if (x is Transfers.Cancelled) "abgebrochen" else "fehler").put("error", x.message ?: "Fehler") }
            } catch (x: Exception) { j.put("state", "fehler").put("error", x.message ?: "Fehler") }
            finally { upMobile = false; changed(); BackupService.maybeStop(ctx) }
        }
    }

    private fun defaultRoot(): String? = try {
        val r = Server.json("GET", "/api/fm/roots").optJSONArray("roots") ?: JSONArray()
        (0 until r.length()).map { r.getJSONObject(it) }.firstOrNull { it.optString("kind") == "pool" && it.optBoolean("writable", true) }?.optString("id")
    } catch (e: Exception) { null }

    private fun mkdirs(root: String, folder: String) {
        var cur = ""
        for (part in folder.split('/').filter { it.isNotEmpty() }) {
            try { Server.json("POST", "/api/fm/mkdir", JSONObject().put("root", root).put("path", cur).put("name", part)) } catch (e: Exception) { }
            cur = if (cur.isEmpty()) part else "$cur/$part"
        }
    }

    /** Quelle fürs Hochladen: Kopie auf dem Handy, sonst die Karte bzw. SSD, wenn eingesteckt. */
    private fun sourceOf(c: JSONObject, rel: String, e: JSONObject): File? {
        if (e.optBoolean("p")) File(phoneBase(), e.getString("dest")).takeIf { it.isFile }?.let { return it }
        for (m in mounted()) if (try { cardId(m) } catch (x: Exception) { "" } == c.optString("id")) File(m.path, rel).takeIf { it.isFile }?.let { return it }
        if (e.optBoolean("d")) for (s in ssds()) File(File(s.path, "RAIDPool Sicherung"), e.getString("dest")).takeIf { it.isFile }?.let { return it }
        return null
    }

    // ------------------------------------------------------------ Aufräumen
    /** Handy-Kopien einer Karte (bzw. einer Sicherung) löschen. mode: "check" | "done" (nur was auf dem Server ist) | "all" */
    fun deletePhone(cardId: String, session: Int, mode: String): JSONObject {
        val c = load(cardId); val fs = c.getJSONObject("files")
        val rels = if (session >= 0) c.getJSONArray("sessions").getJSONObject(session).optJSONArray("files") ?: JSONArray() else JSONArray(fs.keys().asSequence().toList())
        var open = 0; var openB = 0L; var del = 0
        for (k in 0 until rels.length()) {
            val e = fs.optJSONObject(rels.getString(k)) ?: continue
            if (!e.optBoolean("p")) continue
            val safe = e.optBoolean("s")
            if (!safe) { open++; openB += e.optLong("size") }
            if (mode == "all" || (mode == "done" && safe)) { File(phoneBase(), e.getString("dest")).delete(); e.put("p", false).put("wantP", false); del++ }
        }
        if (mode != "check") { save(c); changed() }
        return JSONObject().put("notOnServer", open).put("notOnServerBytes", openB).put("deleted", del)
    }

    /** Karte leeren: nur wenn alles auf Server oder SSD gesichert ist. mode "check" | "clear" */
    fun clearCard(volId: String, mode: String): JSONObject {
        val r = LocalFs.root(volId); val c = load(cardId(r)); val fs = c.getJSONObject("files")
        val files = camFiles(r.path)
        var notSafe = 0
        for (f in files) { val e = fs.optJSONObject(f.path.removePrefix(r.path.path).trimStart('/'))
            if (e == null || e.optLong("size") != f.length() || !(e.optBoolean("s") || e.optBoolean("d"))) notSafe++ }
        val res = JSONObject().put("files", files.size).put("notSafe", notSafe).put("server", files.count { f -> fs.optJSONObject(f.path.removePrefix(r.path.path).trimStart('/'))?.optBoolean("s") == true })
            .put("ssd", files.count { f -> fs.optJSONObject(f.path.removePrefix(r.path.path).trimStart('/'))?.optBoolean("d") == true })
        if (mode != "clear") return res
        if (notSafe > 0) throw IOException("$notSafe Dateien sind noch nicht auf Server oder SSD gesichert")
        for (d in CAM_DIRS) File(r.path, d).let { if (it.isDirectory) it.listFiles()?.forEach { x -> x.deleteRecursively() } }
        // neue Karte = neuer Index beim nächsten Mal
        File(r.path, ".raidpool-card").delete()
        changed()
        return res.put("cleared", true)
    }

    fun changed() { try { onChange?.invoke() } catch (e: Exception) { } }

    /** Netz geändert / App gestartet: ausstehende Server-Übertragungen anstoßen. */
    fun kick() { try { uploadPending(false) } catch (e: Exception) { } }
}
