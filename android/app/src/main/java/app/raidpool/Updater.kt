package app.raidpool

import android.app.AlertDialog
import android.content.Intent
import android.net.Uri
import android.os.Build
import androidx.core.content.FileProvider
import okhttp3.Request
import org.json.JSONArray
import java.io.File
import kotlin.concurrent.thread

/** Updates aus GitHub (nur die GitHub-Ausgabe; im Play Store aktualisiert der Store). */
object Updater {
    private const val API = "https://api.github.com/repos/IngoPodolak/RAIDPool/releases?per_page=40"

    private fun ver(v: String) = v.removePrefix("android-v").removePrefix("v").split(".").map { it.toIntOrNull() ?: 0 }.let { it + List(3 - it.size.coerceAtMost(3)) { 0 } }
    private fun newer(a: String, b: String): Boolean { val x = ver(a); val y = ver(b); for (i in 0 until 3) { if (x[i] != y[i]) return x[i] > y[i] }; return false }

    fun check(act: BaseActivity, manual: Boolean) {
        if (!BuildConfig.SELF_UPDATE) return
        val s = App.s
        if (!manual && System.currentTimeMillis() - s.lastUpdateCheck < 12 * 3600_000L) return
        s.lastUpdateCheck = System.currentTimeMillis()
        thread {
            try {
                val arr = Net.http.newCall(Request.Builder().url(API).header("Accept", "application/vnd.github+json").build()).execute().use { JSONArray(it.body?.string() ?: "[]") }
                var best: String? = null; var apk: String? = null; var notes = ""
                for (k in 0 until arr.length()) {
                    val r = arr.getJSONObject(k)
                    val tag = r.optString("tag_name")
                    if (!tag.startsWith("android-v") || r.optBoolean("draft") || r.optBoolean("prerelease")) continue
                    val a = r.optJSONArray("assets") ?: continue
                    val apks = (0 until a.length()).map { a.getJSONObject(it) }.filter { it.optString("name").endsWith(".apk") && !it.optString("name").contains("play") }
                    // passende APK für den Prozessor dieses Geräts (ältere Versionen: eine APK für alle)
                    val abi = android.os.Build.SUPPORTED_ABIS.firstOrNull { ab -> apks.any { it.optString("name").contains(ab) } }
                    val url = (if (abi != null) apks.firstOrNull { it.optString("name").contains(abi) } else apks.firstOrNull())?.optString("browser_download_url") ?: continue
                    if (best == null || newer(tag, best)) { best = tag; apk = url; notes = r.optString("body") }
                }
                val v = best?.removePrefix("android-v")
                act.runOnUiThread {
                    if (v == null || apk == null || !newer(v, BuildConfig.VERSION_NAME)) { if (manual) toast(act, "RAIDPool ${BuildConfig.VERSION_NAME} ist aktuell"); return@runOnUiThread }
                    if (!manual && s.skipVersion == v) return@runOnUiThread
                    AlertDialog.Builder(act).setTitle("Update auf RAIDPool $v")
                        .setMessage(notes.take(600).ifBlank { "Eine neue Version der App ist verfügbar." })
                        .setPositiveButton("Installieren") { _, _ -> install(act, apk) }
                        .setNegativeButton("Später", null)
                        .setNeutralButton("Diese überspringen") { _, _ -> s.skipVersion = v }
                        .show()
                }
            } catch (e: Exception) { if (manual) act.runOnUiThread { toast(act, "Update-Prüfung fehlgeschlagen: ${e.message}") } }
        }
    }

    private fun toast(act: BaseActivity, m: String) = act.current()?.toast(m)

    private fun install(act: BaseActivity, url: String) {
        if (Build.VERSION.SDK_INT >= 26 && !act.packageManager.canRequestPackageInstalls()) {
            toast(act, "Bitte „Unbekannte Apps installieren“ für RAIDPool erlauben und danach erneut auf Installieren tippen")
            try { act.startActivity(Intent(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + act.packageName))) } catch (e: Exception) { }
            App.s.lastUpdateCheck = 0
            return
        }
        toast(act, "Update wird geladen …")
        thread {
            try {
                val dir = File(act.cacheDir, "update").apply { mkdirs() }
                val f = File(dir, "RAIDPool.apk")
                Net.http.newCall(Request.Builder().url(url).build()).execute().use { r ->
                    if (!r.isSuccessful) throw Exception("Fehler ${r.code}")
                    f.outputStream().use { o -> r.body!!.byteStream().copyTo(o) }
                }
                act.runOnUiThread {
                    val u = FileProvider.getUriForFile(act, act.packageName + ".files", f)
                    act.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(u, "application/vnd.android.package-archive").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK))
                }
            } catch (e: Exception) { act.runOnUiThread { toast(act, "Update fehlgeschlagen: ${e.message}") } }
        }
    }
}
