package app.raidpool

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Color
import android.hardware.input.InputManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.InputDevice
import android.view.View
import android.view.WindowInsets
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.widget.FrameLayout
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsControllerCompat
import org.json.JSONArray
import org.json.JSONObject
import kotlin.concurrent.thread

/** Gemeinsame Grundlage der Fenster: Ränder (Statusleiste), Farben, Zurück-Taste, Desktop-Modus, Dateiauswahl. */
abstract class BaseActivity : Activity() {
    lateinit var root: FrameLayout
    val webs = mutableListOf<RpWeb>()
    val vlcHost by lazy { VlcHost(this) }
    var desk = false; private set
    private var fileCb: ValueCallback<Array<Uri>>? = null
    private val offlineTick = Runnable { for (x in webs) x.js("window.fmOfflineChanged && fmOfflineChanged()") }

    abstract fun current(): RpWeb?

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        root = FrameLayout(this)
        root.setBackgroundColor(if (Theme.dark(this)) Color.parseColor("#111318") else Color.parseColor("#F9F9FF"))
        root.setOnApplyWindowInsetsListener { v, ins ->
            if (Build.VERSION.SDK_INT >= 30) {
                val i = ins.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout() or WindowInsets.Type.ime())
                v.setPadding(i.left, i.top, i.right, i.bottom)
            } else {
                @Suppress("DEPRECATION") v.setPadding(ins.systemWindowInsetLeft, ins.systemWindowInsetTop, ins.systemWindowInsetRight, ins.systemWindowInsetBottom)
            }
            if (Build.VERSION.SDK_INT >= 30) WindowInsets.CONSUMED else @Suppress("DEPRECATION") ins.consumeSystemWindowInsets()
        }
        setContentView(root)
        desk = detectDesk()
        Offline.onChange = { runOnUiThread { root.removeCallbacks(offlineTick); root.postDelayed(offlineTick, 1200) } }
        Offline.onToast = { t -> runOnUiThread { current()?.toast(t) } }
        Transfers.push = { j -> for (x in webs) x.js("window.fmDevJobs && fmDevJobs($j)") }
        LocalFs.onNeedAccess = { runOnUiThread { askFileAccess() } }
        setBars(null, Theme.dark(this))
    }

    fun addWeb(w: RpWeb) {
        webs.add(w)
        root.addView(w.view, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
    }

    fun show(w: RpWeb) {
        for (x in webs) x.view.visibility = if (x === w) View.VISIBLE else View.GONE
        w.view.requestFocus()
    }

    // ---------- Desktop-Modus (Samsung DeX, Pixel/Motorola mit Monitor): Fenster mit Maus und Tastatur ----------
    private fun detectDesk(): Boolean {
        try {
            val c = resources.configuration
            val f = c.javaClass.getField("semDesktopModeEnabled").getInt(c)
            val on = c.javaClass.getField("SEM_DESKTOP_MODE_ENABLED").getInt(c)
            if (f == on) return true
        } catch (e: Exception) { }
        return isInMultiWindowMode && resources.configuration.screenWidthDp >= 600 && hasMouse()
    }

    private fun hasMouse(): Boolean {
        val im = getSystemService(INPUT_SERVICE) as InputManager
        return im.inputDeviceIds.any { id -> im.getInputDevice(id)?.let { !it.isVirtual && it.supportsSource(InputDevice.SOURCE_MOUSE) } == true }
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        refreshMode()
    }

    override fun onMultiWindowModeChanged(isInMultiWindowMode: Boolean, newConfig: Configuration) {
        super.onMultiWindowModeChanged(isInMultiWindowMode, newConfig)
        refreshMode()
    }

    private fun refreshMode() {
        val d = detectDesk()
        if (d != desk) { desk = d; for (w in webs) w.js("window.rpSetDesk && rpSetDesk($d)") }
        for (w in webs) w.pushTheme()
    }

    // ---------- Zugriff auf die Dateien des Geräts (Dateimanager, Kartensicherung) ----------
    private var askedAccess = false
    private var waitAccess = false
    fun askFileAccess() {
        if (askedAccess || LocalFs.hasAccess()) return
        askedAccess = true
        android.app.AlertDialog.Builder(this).setTitle("Zugriff auf die Dateien dieses Geräts")
            .setMessage("Damit RAIDPool Handy, SD-Karte, USB-Stick und SSD wie ein Dateimanager anzeigen und Kameradaten sichern kann, braucht die App „Zugriff auf alle Dateien“.")
            .setPositiveButton("Erlauben") { _, _ ->
                waitAccess = true
                if (Build.VERSION.SDK_INT >= 30) {
                    try { startActivity(Intent(android.provider.Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, Uri.parse("package:$packageName"))) }
                    catch (e: Exception) { startActivity(Intent(android.provider.Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION)) }
                } else requestPermissions(arrayOf(android.Manifest.permission.READ_EXTERNAL_STORAGE, android.Manifest.permission.WRITE_EXTERNAL_STORAGE), 43)
            }
            .setNegativeButton("Später") { _, _ -> askedAccess = false }
            .show()
    }

    override fun onStop() { super.onStop(); vlcHost.pause() }

    override fun onDestroy() { vlcHost.release(); super.onDestroy() }

    override fun onResume() {
        super.onResume()
        if (waitAccess && LocalFs.hasAccess()) { waitAccess = false; for (x in webs) x.js("window.fmOfflineChanged && fmOfflineChanged()") }
    }

    @Deprecated("Deprecated in Java")
    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        @Suppress("DEPRECATION") super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == 43 && LocalFs.hasAccess()) { waitAccess = false; for (x in webs) x.js("window.fmOfflineChanged && fmOfflineChanged()") }
    }

    // ---------- Video im Vollbild ----------
    private var fsView: View? = null
    private var fsCb: WebChromeClient.CustomViewCallback? = null

    fun showFullscreen(v: View, cb: WebChromeClient.CustomViewCallback) {
        hideFullscreen()
        fsView = v; fsCb = cb
        v.setBackgroundColor(Color.BLACK)
        (window.decorView as FrameLayout).addView(v, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
        val c = WindowInsetsControllerCompat(window, window.decorView)
        c.hide(androidx.core.view.WindowInsetsCompat.Type.systemBars())
        c.systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
    }

    fun hideFullscreen() {
        val v = fsView ?: return
        (window.decorView as FrameLayout).removeView(v)
        fsView = null
        WindowInsetsControllerCompat(window, window.decorView).show(androidx.core.view.WindowInsetsCompat.Type.systemBars())
        try { fsCb?.onCustomViewHidden() } catch (e: Exception) { }
        fsCb = null
    }

    // ---------- Farbe der Statusleiste ----------
    fun setBars(color: String?, dark: Boolean) {
        try { if (!color.isNullOrBlank()) root.setBackgroundColor(Color.parseColor(color.trim())) } catch (e: Exception) { }
        val c = WindowInsetsControllerCompat(window, root)
        c.isAppearanceLightStatusBars = !dark
        c.isAppearanceLightNavigationBars = !dark
    }

    // ---------- Zurück ----------
    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (fsView != null) { hideFullscreen(); return }
        val w = current() ?: return super.onBackPressed()
        w.view.evaluateJavascript("(window.rpBack && window.rpBack()) ? 1 : 0") { r ->
            if (r == "1") return@evaluateJavascript
            if (w.view.canGoBack()) w.view.goBack() else backFallback()
        }
    }

    @Suppress("DEPRECATION")
    open fun backFallback() { super.onBackPressed() }

    // ---------- Dateien zum Hochladen auswählen ----------
    fun pickFiles(cb: ValueCallback<Array<Uri>>, params: WebChromeClient.FileChooserParams): Boolean {
        fileCb?.onReceiveValue(null)
        fileCb = cb
        val i = Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
            .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
        return try { startActivityForResult(Intent.createChooser(i, "Dateien hochladen"), REQ_FILES); true }
        catch (e: ActivityNotFoundException) { fileCb = null; false }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        if (requestCode == REQ_FILES) {
            val cb = fileCb; fileCb = null
            val out = mutableListOf<Uri>()
            if (resultCode == RESULT_OK && data != null) {
                data.clipData?.let { c -> for (k in 0 until c.itemCount) out.add(c.getItemAt(k).uri) }
                if (out.isEmpty()) data.data?.let { out.add(it) }
            }
            cb?.onReceiveValue(if (out.isEmpty()) null else out.toTypedArray())
            return
        }
        @Suppress("DEPRECATION") super.onActivityResult(requestCode, resultCode, data)
    }

    // ---------- Nachrichten aus der Oberfläche ----------
    open fun pageStarted(w: RpWeb) {}

    open fun onWebMessage(w: RpWeb, m: JSONObject) {
        when (m.optString("cmd")) {
            "bars" -> if (w === current()) setBars(m.optString("color"), m.optBoolean("dark"))
            "open", "show" -> Files.open(this, w, m)
            "share" -> Files.share(this, w, m.optJSONArray("items") ?: JSONArray())
            "download" -> Files.download(this, w, m.optString("url"), m.optString("name"))
            "admin" -> openPool()
            "vlc" -> vlcHost.handle(w, m)
            "devcancel" -> Transfers.cancel(m.optString("id"))
            "devclear" -> Transfers.clear()
            "offline" -> {
                val root = m.optString("root")
                if (m.optBoolean("on")) Offline.add(root, m.optJSONArray("items") ?: JSONArray(), m.optBoolean("convert")) else Offline.remove(root, m.optJSONArray("paths") ?: JSONArray())
            }
            "tab" -> { onTab(m.optString("k")); if (m.has("root")) webs.firstOrNull { it.page == "files" }?.js("window.fmGoto && fmGoto(${JSONObject.quote(m.optString("root"))}, ${JSONObject.quote(m.optString("path"))})") }
        }
    }

    open fun onTab(k: String) {}

    fun openPool() {
        val i = Intent(this, PoolActivity::class.java)
        if (desk) i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_LAUNCH_ADJACENT)
        startActivity(i)
    }

    open fun onCall(w: RpWeb, id: Int, cmd: String, a: JSONObject) {
        when (cmd) {
            "look" -> w.reply(id, JSONObject().put("ok", true))
            "fullscreen" -> {   // Player-Vollbild: nur die Statusleiste oben aus – die Navigationstasten (Zurück) bleiben
                val c = androidx.core.view.WindowInsetsControllerCompat(window, window.decorView)
                if (a.optBoolean("on")) { c.systemBarsBehavior = androidx.core.view.WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE; c.hide(androidx.core.view.WindowInsetsCompat.Type.statusBars()) }
                else c.show(androidx.core.view.WindowInsetsCompat.Type.statusBars())
                w.reply(id, JSONObject().put("ok", true))
            }
            "update" -> { Updater.check(this, true); w.reply(id, JSONObject().put("ok", true)) }
            else -> thread {
                val res = try { callBg(cmd, a) } catch (e: Exception) { JSONObject().put("error", e.message ?: "Fehler") }
                w.reply(id, res)
            }
        }
    }

    open fun callBg(cmd: String, a: JSONObject): JSONObject = when (cmd) {
        // Kartensicherung
        "bk_list" -> CardBackup.list()
        "bk_scan" -> CardBackup.scan(a.optString("vol"))
        "bk_targets" -> CardBackup.targets()
        "bk_start" -> CardBackup.start(a.optString("vol"), a.optBoolean("phone"), a.optString("ssd").takeIf { it.isNotEmpty() && it != "null" }, a.optBoolean("server"))
        "bk_cancel" -> { CardBackup.cancelJob(); JSONObject().put("ok", true) }
        "bk_upload" -> { CardBackup.uploadPending(a.optBoolean("mobile")); JSONObject().put("ok", true) }
        "bk_settings" -> { CardBackup.setSettings(a); CardBackup.settings() }
        "bk_delete_phone" -> CardBackup.deletePhone(a.optString("card"), a.optInt("session", -1), a.optString("mode", "check"))
        "bk_clear" -> CardBackup.clearCard(a.optString("vol"), a.optString("mode", "check"))
        else -> JSONObject().put("error", "Unbekannt: $cmd")
    }

    companion object { const val REQ_FILES = 41 }
}
