package app.rondo.drive

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import android.widget.Toast
import androidx.core.content.FileProvider
import okhttp3.Request
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest

/** Neue Versionen direkt in der App laden. Android installiert sie nur, wenn sie mit demselben Schlüssel signiert sind. */
object Updater {
    private const val BASE = "https://raw.githubusercontent.com/IngoPodolak/RAIDPool/auto-ablage/out/"
    fun code(v: String) = v.split(".").map { it.toIntOrNull() ?: 0 }.let { (it.getOrElse(0) { 0 }) * 10000 + it.getOrElse(1) { 0 } * 100 + it.getOrElse(2) { 0 } }

    /** Schon gefundene, noch nicht installierte Version. */
    val waiting: String get() = Store.get("update.new").takeIf { BuildConfig.SELF_UPDATE && it.isNotEmpty() && code(it) > code(BuildConfig.VERSION_NAME) } ?: ""

    fun check(a: Activity, manual: Boolean) {
        if (!BuildConfig.SELF_UPDATE) { if (manual) try { a.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("market://details?id=${a.packageName}"))) } catch (_: Exception) { }; return }
        val now = System.currentTimeMillis(); if (!manual && now - (Store.get("update.at", "0").toLongOrNull() ?: 0) < 6 * 3600_000L) return
        Drive.back { try {
            val j = JSONObject(Net.text(Request.Builder().url(BASE + "version.json?t=$now").build())); val v = j.getString("version"); Store.set("update.at", "$now")
            Store.set("update.new", v)
            a.runOnUiThread { if (a.isFinishing) return@runOnUiThread
                if (code(v) <= code(BuildConfig.VERSION_NAME)) { if (manual) toast(a, "Du hast die neueste Version"); return@runOnUiThread }
                if (!manual && Store.get("update.skip") == v) return@runOnUiThread
                AlertDialog.Builder(a).setTitle("Version $v ist da").setMessage(j.optString("notes").ifBlank { "Verbesserungen und Fehlerbehebungen" })
                    .setPositiveButton("Installieren") { _, _ -> install(a, j) }.setNegativeButton("Später") { _, _ -> Store.set("update.skip", v) }.show() }
        } catch (e: Exception) { if (manual) a.runOnUiThread { toast(a, "Die Updateprüfung hat nicht geklappt") } } }
    }
    private fun toast(a: Activity, s: String) = Toast.makeText(a, s, Toast.LENGTH_LONG).show()
    private fun install(a: Activity, j: JSONObject) {
        if (!a.packageManager.canRequestPackageInstalls()) { toast(a, "Bitte einmal erlauben, dass Rondo Drive Updates installieren darf, und danach erneut tippen")
            try { a.startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + a.packageName))) } catch (_: Exception) { }; return }
        toast(a, "Update wird geladen")
        Drive.back { try {
            val f = File(File(a.cacheDir, "update").apply { mkdirs() }, "RondoDrive.apk"); val md = MessageDigest.getInstance("SHA-256")
            Net.http.newCall(Request.Builder().url(BASE + j.getString("file")).build()).execute().use { r -> if (!r.isSuccessful) throw HttpFail(r.code, "Fehler ${r.code}")
                f.outputStream().use { o -> r.body!!.byteStream().use { i -> val b = ByteArray(65536); while (true) { val n = i.read(b); if (n < 0) break; md.update(b, 0, n); o.write(b, 0, n) } } } }
            if (md.digest().joinToString("") { "%02x".format(it) } != j.getString("sha256")) { f.delete(); throw Exception("Datei unvollständig") }
            a.runOnUiThread { a.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(FileProvider.getUriForFile(a, a.packageName + ".files", f), "application/vnd.android.package-archive").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)) }
        } catch (e: Exception) { a.runOnUiThread { toast(a, "Das Update konnte nicht geladen werden") } } }
    }
}
