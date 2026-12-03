package app.raidpool

import android.annotation.SuppressLint
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.util.Base64
import android.webkit.JavascriptInterface
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import okhttp3.Response
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayInputStream
import java.util.concurrent.ConcurrentHashMap
import kotlin.concurrent.thread

const val HOST = "appassets.androidplatform.net"
const val ORIGIN = "https://$HOST"

/** Eine Oberfläche (Dateien, Verwaltung oder Einrichtung) in einer WebView – Dateien kommen aus der App, Daten vom Server. */
@SuppressLint("SetJavaScriptEnabled")
class RpWeb(val act: BaseActivity, val page: String) {
    val view = WebView(act)

    init {
        with(view.settings) {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false
            allowFileAccess = false
            allowContentAccess = true
            textZoom = 100
            setSupportZoom(false)
            builtInZoomControls = false
            displayZoomControls = false
            userAgentString = "$userAgentString RAIDPoolAndroid/${BuildConfig.VERSION_NAME}"
        }
        view.isVerticalScrollBarEnabled = false
        view.overScrollMode = WebView.OVER_SCROLL_NEVER
        view.setBackgroundColor(0)
        view.addJavascriptInterface(Bridge(), "RPA")
        view.webViewClient = Client()
        view.webChromeClient = Chrome()
        view.setDownloadListener { url, _, cd, mime, _ -> Files.download(act, this, url, android.webkit.URLUtil.guessFileName(url, cd, mime)) }
        WebView.setWebContentsDebuggingEnabled(BuildConfig.DEBUG)
    }

    fun url() = when (page) {
        "files" -> "$ORIGIN/web/index.html?solo=files"
        "pool" -> "$ORIGIN/web/index.html"
        "backup" -> "$ORIGIN/app/backup.html"
        else -> "$ORIGIN/app/setup.html"
    }

    fun load() = view.loadUrl(url())
    fun js(code: String) = view.post { view.evaluateJavascript(code, null) }
    fun reply(id: Int, res: JSONObject) = js("window.__rpCb && __rpCb($id, $res)")
    fun toast(msg: String) = js("window.toast && toast(${JSONObject.quote(msg)})")
    fun pushTheme() = js("window.rpHostTheme && rpHostTheme(${Theme.json(act)})")

    inner class Bridge {
        @JavascriptInterface fun info(): String = JSONObject()
            .put("version", BuildConfig.VERSION_NAME).put("update", BuildConfig.SELF_UPDATE)
            .put("desk", act.desk).put("page", page).put("device", Settings.deviceName()).put("vlc", true).toString()

        @JavascriptInterface fun theme(): String = Theme.json(act).toString()

        @JavascriptInterface fun stash(id: String, b64: String, type: String) {
            Proxy.stash[id] = Proxy.Body(Base64.decode(b64, Base64.NO_WRAP), type.ifEmpty { null })
        }

        @JavascriptInterface fun post(json: String) {
            val m = try { JSONObject(json) } catch (e: Exception) { return }
            act.runOnUiThread { act.onWebMessage(this@RpWeb, m) }
        }

        @JavascriptInterface fun call(id: Int, cmd: String, args: String) {
            val a = try { JSONObject(args) } catch (e: Exception) { JSONObject() }
            act.runOnUiThread { act.onCall(this@RpWeb, id, cmd, a) }
        }
    }

    inner class Client : WebViewClient() {
        override fun shouldInterceptRequest(v: WebView, req: WebResourceRequest): WebResourceResponse? {
            val u = req.url
            if (u.host != HOST) return null
            val path = u.path ?: "/"
            return try {
                when {
                    path.startsWith("/web/api/") -> Proxy.handle(req, path.removePrefix("/web"), u.encodedQuery)
                    path.startsWith("/web/") -> Assets.serve(act, "web/" + path.removePrefix("/web/"))
                    path.startsWith("/app/") -> Assets.serve(act, "app/" + path.removePrefix("/app/"))
                    else -> Proxy.error(404, "Nicht gefunden")
                }
            } catch (e: Exception) { Proxy.error(500, e.message ?: "Fehler") }
        }

        override fun shouldOverrideUrlLoading(v: WebView, req: WebResourceRequest): Boolean {
            val u = req.url
            if (u.host == HOST) return false
            try { act.startActivity(Intent(Intent.ACTION_VIEW, u)) } catch (e: Exception) { }
            return true
        }

        override fun onPageStarted(v: WebView, url: String?, favicon: Bitmap?) { act.vlcHost.stop(); act.pageStarted(this@RpWeb) }
        override fun onPageFinished(v: WebView, url: String?) { pushTheme() }
    }

    inner class Chrome : WebChromeClient() {
        override fun onShowFileChooser(v: WebView, cb: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
            return act.pickFiles(cb, params)
        }
        // kein graues Android-Platzhalterbild vor dem Start eines Videos (die Oberfläche zeigt selbst „Wird geladen …“)
        override fun getDefaultVideoPoster(): Bitmap = Bitmap.createBitmap(1, 1, Bitmap.Config.ARGB_8888)
        // Vollbild-Knopf im Video
        override fun onShowCustomView(view: android.view.View, callback: CustomViewCallback) { act.showFullscreen(view, callback) }
        override fun onHideCustomView() { act.hideFullscreen() }
    }
}

/** Dateien der Oberfläche (aus der App selbst – funktioniert auch ohne Verbindung). */
object Assets {
    private val MIME = mapOf("html" to "text/html", "js" to "text/javascript", "css" to "text/css", "svg" to "image/svg+xml", "png" to "image/png",
        "json" to "application/json", "woff2" to "font/woff2", "woff" to "font/woff", "ttf" to "font/ttf", "ico" to "image/x-icon", "webp" to "image/webp", "wasm" to "application/wasm")

    fun serve(act: BaseActivity, path0: String): WebResourceResponse {
        val path = path0.substringBefore('?').ifEmpty { "web/index.html" }.let { if (it.endsWith("/")) it + "index.html" else it }
        if (path.contains("..")) return Proxy.error(400, "Ungültig")
        val ext = path.substringAfterLast('.', "").lowercase()
        val mime = MIME[ext] ?: "application/octet-stream"
        val headers = mapOf("Cache-Control" to "no-cache")
        return try {
            val raw = act.assets.open(path).use { it.readBytes() }
            val data = if (path == "web/index.html")   // Brücke zur App vor allen anderen Skripten laden
                String(raw, Charsets.UTF_8).replaceFirst("<head>", "<head><script src=\"/app/rp-android.js\"></script>").toByteArray()
            else raw
            WebResourceResponse(mime, if (mime.startsWith("text") || ext == "js" || ext == "json" || ext == "svg") "utf-8" else null, 200, "OK", headers, ByteArrayInputStream(data))
        } catch (e: Exception) { Proxy.error(404, "Nicht gefunden: $path") }
    }
}

/** Anfragen der Oberfläche an RAIDPool weiterreichen (mit Geräteschlüssel, im Heimnetz oder unterwegs). */
object Proxy {
    class Body(val bytes: ByteArray, val type: String?)
    val stash = ConcurrentHashMap<String, Body>()
    private val SKIP = setOf("transfer-encoding", "connection", "keep-alive", "set-cookie")

    fun handle(req: WebResourceRequest, apiPath: String, query: String?): WebResourceResponse {
        val h = req.requestHeaders ?: emptyMap()
        fun hd(n: String) = h.entries.firstOrNull { it.key.equals(n, true) }?.value
        var body: ByteArray? = null
        var ctype = hd("Content-Type")
        hd("X-RP-Body")?.let { id -> stash.remove(id)?.let { b -> body = b.bytes; if (!b.type.isNullOrEmpty()) ctype = b.type } }
        val full = apiPath + (if (query.isNullOrEmpty()) "" else "?$query")
        val method = (req.method ?: "GET").uppercase()
        val u = req.url
        val root = u.getQueryParameter("root") ?: ""; val path = u.getQueryParameter("path") ?: ""
        // Orte auf diesem Gerät (Handy, SD-Karte, USB) erledigt die App selbst
        if (apiPath.startsWith("/api/fm/")) {
            val ep = apiPath.removePrefix("/api/fm/")
            val qp = { k: String -> u.getQueryParameter(k) ?: "" }
            try {
                if (method == "GET" && ep == "roots") return LocalFs.json(200, LocalFs.rootsJson(serverRoots(full)))
                if (method == "GET" && LocalFs.isLocal(root)) return LocalFs.get(ep, qp, hd("Range"))
                if (method == "PUT" && ep == "upload" && LocalFs.isLocal(root)) return LocalFs.upload(qp, body ?: ByteArray(0))
                if (method == "POST") {
                    val bj = try { JSONObject(String(body ?: ByteArray(0))) } catch (e: Exception) { JSONObject() }
                    if (touchesLocal(ep, bj)) return LocalFs.post(ep, bj, null)
                }
            } catch (e: Exception) { return error(400, e.message ?: "Fehler") }
        }
        // Offline-Kopie direkt von diesem Gerät (schnell, auch ohne Verbindung)
        if (method == "GET" && apiPath == "/api/fm/raw") Offline.local(root, path)?.let { return localFile(it, hd("Range"), u.getQueryParameter("dl") == "1") }
        // Vorschaubilder offline verfügbarer Dateien auf dem Gerät aufheben (funktionieren dann auch ohne Verbindung)
        if (method == "GET" && apiPath == "/api/fm/thumb") Offline.local(root, path)?.let { lf ->
            val tf = java.io.File(App.ctx.filesDir, "thumbs/" + Integer.toHexString((root + "|" + path + "|" + lf.length() + "|" + (u.getQueryParameter("size") ?: "")).hashCode()) + ".jpg")
            if (tf.isFile) return WebResourceResponse("image/jpeg", null, 200, "OK", mapOf("Cache-Control" to "private, max-age=3600"), tf.inputStream())
            try {
                Server.call("GET", full, null, null, null).use { r ->
                    if (r.isSuccessful) { val b = r.body!!.bytes(); tf.parentFile?.mkdirs(); tf.writeBytes(b)
                        return WebResourceResponse("image/jpeg", null, 200, "OK", mapOf("Cache-Control" to "private, max-age=3600"), ByteArrayInputStream(b)) }
                }
            } catch (e: Exception) { }
            if (Files.mime(lf.name).startsWith("image/")) return localFile(lf, null, false)
        }
        // Offline-Kopie ist immer abspielbar (Server hat sie bei Bedarf umgewandelt) → direkt abspielen
        if (method == "GET" && apiPath == "/api/fm/probe") Offline.local(root, path)?.let { return json(200, JSONObject().put("mode", "direct").put("offline", true).toString()) }
        return try {
            val r = Server.call(method, full, body, ctype, hd("Range"))
            if (method == "GET" && r.isSuccessful && apiPath in CACHE) {
                val t = r.body?.string() ?: "{}"; r.close()
                var j = try { JSONObject(t) } catch (e: Exception) { null }
                if (j != null && apiPath == "/api/fm/list") j = Offline.annotate(root, path, j)
                if (apiPath != "/api/fm/list") try { java.io.File(App.ctx.filesDir, "cache" + apiPath.replace('/', '_') + ".json").writeText(t) } catch (e: Exception) { }
                json(200, j?.toString() ?: t)
            } else respond(r)
        } catch (e: Exception) {
            // ohne Verbindung: was offline auf dem Gerät liegt
            if (method == "GET") when (apiPath) {
                "/api/fm/list" -> return json(200, Offline.listing(root, path).toString())
                "/api/fm/roots", "/api/me" -> try { return json(200, java.io.File(App.ctx.filesDir, "cache" + apiPath.replace('/', '_') + ".json").readText()) } catch (x: Exception) { }
            }
            error(503, if (Server.online) (e.message ?: "Fehler") else "Keine Verbindung zum Server – nur offline verfügbare Dateien")
        }
    }

    private fun touchesLocal(ep: String, b: JSONObject): Boolean {
        if (LocalFs.isLocal(b.optString("root")) || LocalFs.isLocal(b.optString("dest_root"))) return true
        if (ep == "transfer") {
            if (LocalFs.isLocal(b.optJSONObject("dest")?.optString("root"))) return true
            val it = b.optJSONArray("items") ?: return false
            for (i in 0 until it.length()) if (LocalFs.isLocal(it.optJSONObject(i)?.optString("root"))) return true
        }
        return false
    }

    /** Server-Orte (ohne Verbindung: zuletzt bekannte, ausgegraut). */
    private fun serverRoots(full: String): JSONObject? {
        val cache = java.io.File(App.ctx.filesDir, "cache_api_fm_roots.json")
        try {
            Server.call("GET", full, null, null, null).use { r ->
                if (r.isSuccessful) { val t = r.body?.string() ?: "{}"; try { cache.writeText(t) } catch (e: Exception) { }; return JSONObject(t) }
            }
        } catch (e: Exception) { }
        return try {
            val j = JSONObject(cache.readText()); val a = j.optJSONArray("roots") ?: JSONArray()
            for (i in 0 until a.length()) a.optJSONObject(i)?.put("offline", true)?.put("writable", false)
            j.put("offline", true)
        } catch (e: Exception) { null }
    }

    private val CACHE = setOf("/api/fm/list", "/api/fm/roots", "/api/me")

    private fun json(code: Int, t: String) = WebResourceResponse("application/json", "utf-8", code, "OK", mapOf("Cache-Control" to "no-store"), ByteArrayInputStream(t.toByteArray()))

    fun localFile(f: java.io.File, range: String?, dl: Boolean): WebResourceResponse {
        val len = f.length(); var start = 0L; var end = len - 1
        val m = range?.let { Regex("bytes=(\\d*)-(\\d*)").find(it) }
        if (m != null) {
            val a = m.groupValues[1]; val b = m.groupValues[2]
            if (a.isNotEmpty()) { start = a.toLong(); if (b.isNotEmpty()) end = minOf(b.toLong(), len - 1) } else if (b.isNotEmpty()) start = maxOf(0, len - b.toLong())
        }
        val inp = java.io.RandomAccessFile(f, "r").let { raf -> raf.seek(start); object : java.io.InputStream() {
            var left = end - start + 1
            override fun read(): Int { if (left <= 0) return -1; left--; return raf.read() }
            override fun read(b: ByteArray, off: Int, n: Int): Int { if (left <= 0) return -1; val r = raf.read(b, off, minOf(n.toLong(), left).toInt()); if (r > 0) left -= r; return r }
            override fun close() { raf.close() }
        } }
        val h = HashMap<String, String>()
        h["Accept-Ranges"] = "bytes"; h["Content-Length"] = (end - start + 1).toString(); h["Cache-Control"] = "no-store"
        if (dl) h["Content-Disposition"] = "attachment; filename*=UTF-8''" + java.net.URLEncoder.encode(f.name, "UTF-8").replace("+", "%20")
        if (m != null) h["Content-Range"] = "bytes $start-$end/$len"
        return WebResourceResponse(Files.mime(f.name), null, if (m != null) 206 else 200, if (m != null) "Partial Content" else "OK", h, inp)
    }

    fun respond(r: Response): WebResourceResponse {
        val headers = HashMap<String, String>()
        for (n in r.headers.names()) if (n.lowercase() !in SKIP) headers[n] = r.headers(n).joinToString(", ")
        val ct = r.body?.contentType()
        val mime = ct?.let { "${it.type}/${it.subtype}" } ?: "application/octet-stream"
        var code = r.code
        if (code in 300..399) code = 502
        val reason = r.message.ifBlank { if (code < 300) "OK" else "Fehler" }
        return WebResourceResponse(mime, ct?.charset()?.name(), code, reason, headers, r.body?.byteStream() ?: ByteArrayInputStream(ByteArray(0)))
    }

    fun error(code: Int, msg: String): WebResourceResponse =
        WebResourceResponse("application/json", "utf-8", code, "Fehler", mapOf("Cache-Control" to "no-store"),
            ByteArrayInputStream(JSONObject().put("error", msg).toString().toByteArray()))
}
