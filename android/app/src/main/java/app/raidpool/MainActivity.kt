package app.raidpool

import android.content.Intent
import android.os.Build
import android.os.Bundle
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import kotlin.concurrent.thread

/** Dateien (Hauptfenster). Auf Handy und Tablet wechselt die Leiste unten/links auch zur RAIDPool-Verwaltung. */
class MainActivity : BaseActivity() {
    private var setup: RpWeb? = null
    private var files: RpWeb? = null
    private var pool: RpWeb? = null
    private var backup: RpWeb? = null
    private var cur: RpWeb? = null
    private var haPending = -1
    private var haWeb: RpWeb? = null
    private var haUrl = ""
    private var haState = ""

    override fun current() = cur

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (App.s.paired) openFiles() else openSetup()
        if (App.s.paired) thread { Server.resolve(true) }
        Updater.check(this, false)
        handleIntent(intent)
        CardBackup.onChange = { runOnUiThread { backup?.js("window.rpBackupChanged && rpBackupChanged()") } }
        CardBackup.onCard = { vol -> runOnUiThread { if (App.s.paired) { onTab("backup"); backup?.js("setTimeout(()=>window.rpBackupCard && rpBackupCard(${JSONObject.quote(vol)}),600)") } } }
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED)
            requestPermissions(arrayOf(android.Manifest.permission.POST_NOTIFICATIONS), 44)
        thread { CardBackup.checkMounted(); CardBackup.kick() }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleIntent(intent)
    }

    private fun handleIntent(i: Intent?) {
        if (i?.action == "app.raidpool.PHOTOS") { onTab("photos") }
        if (i?.action == BackupService.ACTION_OPEN) { onTab("backup") }
    }

    private fun openSetup() {
        val w = setup ?: RpWeb(this, "setup").also { setup = it; addWeb(it); it.load() }
        cur = w; show(w)
    }

    private fun openFiles() {
        val w = files ?: RpWeb(this, "files").also { files = it; addWeb(it); it.load() }
        cur = w; show(w)
        setup?.let { root.removeView(it.view); webs.remove(it); it.view.destroy(); setup = null }
    }

    override fun onTab(k: String) {
        if (!App.s.paired) return
        if (k == "pool") {
            if (desk) { openPool(); return }
            val w = pool ?: RpWeb(this, "pool").also { pool = it; addWeb(it); it.load() }
            cur = w; show(w); w.js("document.documentElement.dispatchEvent(new Event('rpa-show'))")
        } else if (k == "backup") {
            val w = backup ?: RpWeb(this, "backup").also { backup = it; addWeb(it); it.load() }
            cur = w; show(w); w.js("window.rpBackupChanged && rpBackupChanged()")
        } else {
            openFiles()
            files?.js("window.fmPhoneNav && fmPhoneNav(${JSONObject.quote(k)}); window.rpNavActive && rpNavActive(${JSONObject.quote(k)})")
        }
        cur?.js("window.dispatchEvent(new Event('resize'))")
    }

    override fun backFallback() {
        if ((cur === pool || cur === backup) && files != null) { onTab("files"); return }
        moveTaskToBack(true)
    }

    override fun onResume() {
        super.onResume()
        if (App.s.paired) thread { Server.resolve() }
    }

    // ---------- Koppeln (Einrichtung) ----------
    override fun onCall(w: RpWeb, id: Int, cmd: String, a: JSONObject) {
        if (cmd == "ha") {
            haPending = id; haWeb = w; haUrl = Ha.normUrl(a.optString("url"))
            haState = java.util.UUID.randomUUID().toString().replace("-", "")
            @Suppress("DEPRECATION")
            startActivityForResult(Intent(this, LoginActivity::class.java).putExtra("url", Ha.authorizeUrl(haUrl, haState)).putExtra("state", haState), REQ_LOGIN)
            return
        }
        super.onCall(w, id, cmd, a)
    }

    override fun callBg(cmd: String, a: JSONObject): JSONObject = when (cmd) {
        "discover" -> {
            val l = Discovery.find(1500)
            JSONObject().put("list", JSONArray(l)).put("ha", l.firstOrNull { it.optString("ha_url").isNotEmpty() }?.optString("ha_url") ?: "")
        }
        "pair" -> { pairCode(Net.norm(a.optString("url")), a.optString("code").trim()); runOnUiThread { openFiles() }; JSONObject().put("ok", true) }
        else -> super.callBg(cmd, a)
    }

    private fun pairCode(url: String, code: String) {
        if (Net.ping(url, 4000) == null) throw IOException("Unter $url antwortet kein RAIDPool (Port 5010 – ist „Windows-App und Handy“ eingeschaltet?)")
        val body = JSONObject().put("code", code).put("name", Settings.deviceName())
        Net.http.newCall(Request.Builder().url("$url/app/pair").post(body.toString().toRequestBody("application/json".toMediaType())).build()).execute().use { r ->
            val t = r.body?.string() ?: "{}"
            val j = try { JSONObject(t) } catch (e: Exception) { JSONObject() }
            if (!r.isSuccessful || j.optString("token").isEmpty()) throw IOException(j.optString("error").ifEmpty { "Koppeln fehlgeschlagen (${r.code})" })
            App.s.token = j.getString("token"); App.s.server = j.optString("server"); App.s.localUrl = url
        }
        afterPair(url)
    }

    /** Adressen für unterwegs von RAIDPool übernehmen (eigene Adresse, Home Assistant). */
    private fun afterPair(url: String?) {
        val p = (if (url != null) Net.ping(url, 4000) else null) ?: return
        p.optString("public").takeIf { it.isNotEmpty() }?.let { App.s.publicUrl = it }
        p.optString("ha_url").takeIf { it.isNotEmpty() && App.s.haUrl.isEmpty() }?.let { App.s.haUrl = it }
        p.optString("slug").takeIf { it.isNotEmpty() }?.let { App.s.haSlug = it }
        p.optString("ingress").takeIf { it.isNotEmpty() }?.let { App.s.haIngress = it.trimEnd('/') }
        if (App.s.server.isEmpty()) App.s.server = p.optString("server")
        Server.invalidate()
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        if (requestCode == REQ_LOGIN) {
            val w = haWeb ?: return; val id = haPending
            val code = data?.getStringExtra("code")
            if (resultCode != RESULT_OK || code.isNullOrEmpty() || data?.getStringExtra("state") != haState) {
                w.reply(id, JSONObject().put("error", "Anmeldung abgebrochen")); return
            }
            thread {
                try {
                    Ha.finishLogin(haUrl, code)
                    val j = Ha.pair(Settings.deviceName())
                    App.s.token = j.getString("token"); App.s.server = j.optString("server")
                    Server.invalidate()
                    // Heimnetz-Adresse gleich mitbestimmen (falls das Handy gerade zu Hause ist)
                    Discovery.find(900).firstOrNull()?.optString("url")?.let { u -> Net.norm(u).let { if (Net.ping(it, 1500) != null) App.s.localUrl = it } }
                    w.reply(id, JSONObject().put("ok", true))
                    runOnUiThread { openFiles() }
                } catch (e: Exception) { w.reply(id, JSONObject().put("error", e.message ?: "Anmeldung fehlgeschlagen")) }
            }
            return
        }
        @Suppress("DEPRECATION") super.onActivityResult(requestCode, resultCode, data)
    }

    companion object { const val REQ_LOGIN = 42 }
}
