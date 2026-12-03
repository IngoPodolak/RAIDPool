package app.raidpool

import okhttp3.FormBody
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit

/** Unterwegs über Home Assistant: Anmeldung mit dem HA-Konto, danach läuft alles über den Ingress von RAIDPool. */
object Ha {
    const val CLIENT_ID = "https://raidpool-android.local/"
    const val REDIRECT = "https://raidpool-android.local/auth"
    private var access: String? = null
    private var accessUntil = 0L
    @Volatile var session: String? = null; private set
    private var sessionAt = 0L
    private val gate = Any()

    private val s get() = App.s
    fun ready() = s.haUrl.isNotEmpty() && s.haRefresh.isNotEmpty()
    fun base() = s.haUrl.trimEnd('/') + s.haIngress

    fun normUrl(u0: String): String {
        var u = u0.trim().trimEnd('/')
        if (!u.startsWith("http", true)) u = "https://$u"
        return u
    }

    fun authorizeUrl(haUrl: String, state: String) =
        "${normUrl(haUrl)}/auth/authorize?response_type=code&client_id=${enc(CLIENT_ID)}&redirect_uri=${enc(REDIRECT)}&state=$state"

    private fun enc(x: String) = java.net.URLEncoder.encode(x, "UTF-8")

    private fun tokenCall(haUrl: String, form: Map<String, String>): JSONObject {
        val fb = FormBody.Builder(); form.forEach { (k, v) -> fb.add(k, v) }
        Net.http.newCall(Request.Builder().url("${haUrl.trimEnd('/')}/auth/token").post(fb.build()).build()).execute().use { r ->
            val t = r.body?.string() ?: ""
            if (!r.isSuccessful) throw IOException("Home Assistant hat die Anmeldung abgelehnt – bitte neu anmelden.")
            return JSONObject(t)
        }
    }

    /** Nach der Anmeldung (Code aus der Rückleitung) Zugang holen, RAIDPool in HA suchen. */
    fun finishLogin(haUrl0: String, code: String) {
        val haUrl = normUrl(haUrl0)
        val tok = tokenCall(haUrl, mapOf("grant_type" to "authorization_code", "code" to code, "client_id" to CLIENT_ID))
        s.haUrl = haUrl; s.haClientId = CLIENT_ID; s.haRefresh = tok.optString("refresh_token")
        access = tok.optString("access_token"); accessUntil = System.currentTimeMillis() + (tok.optLong("expires_in", 1800) - 60) * 1000
        session = null
        findIngress()
    }

    private fun accessToken(): String {
        synchronized(gate) {
            access?.let { if (System.currentTimeMillis() < accessUntil) return it }
            if (s.haRefresh.isEmpty()) throw IOException("Nicht bei Home Assistant angemeldet")
            val tok = tokenCall(s.haUrl, mapOf("grant_type" to "refresh_token", "refresh_token" to s.haRefresh, "client_id" to s.haClientId.ifEmpty { CLIENT_ID }))
            access = tok.optString("access_token"); accessUntil = System.currentTimeMillis() + (tok.optLong("expires_in", 1800) - 60) * 1000
            return access!!
        }
    }

    /** Befehle über die WebSocket-API von Home Assistant (so macht es auch die HA-Oberfläche). */
    private fun ws(vararg calls: JSONObject): List<Any?> {
        val tok = accessToken()
        val u = s.haUrl.trimEnd('/').replaceFirst("https://", "wss://").replaceFirst("http://", "ws://") + "/api/websocket"
        val q = LinkedBlockingQueue<String>()
        val sock = Net.http.newWebSocket(Request.Builder().url(u).build(), object : WebSocketListener() {
            override fun onMessage(webSocket: WebSocket, text: String) { q.put(text) }
            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) { q.put("{\"type\":\"_fail\",\"msg\":${JSONObject.quote(t.message ?: "Verbindung fehlgeschlagen")}}") }
        })
        fun recv(): JSONObject {
            val t = q.poll(20, TimeUnit.SECONDS) ?: throw IOException("Home Assistant antwortet nicht")
            val j = JSONObject(t)
            if (j.optString("type") == "_fail") throw IOException(j.optString("msg"))
            return j
        }
        try {
            recv()   // auth_required
            sock.send(JSONObject().put("type", "auth").put("access_token", tok).toString())
            if (recv().optString("type") != "auth_ok") throw IOException("Home Assistant: Anmeldung abgelehnt")
            val out = mutableListOf<Any?>()
            var id = 1
            for (c in calls) {
                c.put("id", id)
                sock.send(c.toString())
                var m: JSONObject
                do { m = recv() } while (m.optInt("id") != id)
                if (!m.optBoolean("success")) throw IOException(m.optJSONObject("error")?.optString("message") ?: "Home Assistant: Fehler")
                out.add(m.opt("result")); id++
            }
            return out
        } finally { sock.close(1000, null) }
    }

    private fun sup(endpoint: String, method: String, data: JSONObject? = null) =
        JSONObject().put("type", "supervisor/api").put("endpoint", endpoint).put("method", method).also { if (data != null) it.put("data", data) }

    /** RAIDPool in Home Assistant suchen und den Ingress-Pfad merken. */
    fun findIngress() {
        var slug = s.haSlug
        if (slug.isEmpty()) {
            try {
                val r = ws(sup("/addons", "get"))[0] as? JSONObject
                val arr = r?.optJSONArray("addons") ?: JSONArray()
                for (i in 0 until arr.length()) { val a = arr.optJSONObject(i); if (a?.optString("slug")?.endsWith("raidpool", true) == true) { slug = a.optString("slug"); break } }
            } catch (e: Exception) { }
            if (slug.isEmpty()) slug = "7c1ae966_raidpool"
        }
        val info = ws(sup("/addons/$slug/info", "get"))[0] as? JSONObject
        s.haSlug = slug
        s.haIngress = (info?.optString("ingress_entry") ?: "").trimEnd('/')
        if (s.haIngress.isEmpty()) throw IOException("RAIDPool ist in diesem Home Assistant nicht installiert.")
    }

    /** Ingress-Sitzung (Cookie „ingress_session“) besorgen bzw. am Leben halten. */
    fun ensureSession(force: Boolean = false): String {
        synchronized(gate) {
            val cur = session
            if (!force && cur != null && System.currentTimeMillis() - sessionAt < 5 * 60_000) return cur
            if (s.haIngress.isEmpty()) findIngress()
            if (!force && cur != null) {
                try { ws(sup("/ingress/validate_session", "post", JSONObject().put("session", cur))); sessionAt = System.currentTimeMillis(); return cur } catch (e: Exception) { }
            }
            val r = ws(sup("/ingress/session", "post"))[0] as? JSONObject
            session = r?.optString("session")?.takeIf { it.isNotEmpty() } ?: throw IOException("Home Assistant: keine Sitzung")
            sessionAt = System.currentTimeMillis()
            return session!!
        }
    }

    /** Gerät über die HA-Anmeldung koppeln (unterwegs, ohne Code): Rechte = angemeldeter HA-Benutzer. */
    fun pair(name: String): JSONObject {
        val sess = ensureSession(true)
        val req = Request.Builder().url(base() + "/api/mcp/pair_ha").header("Cookie", "ingress_session=$sess")
            .post(JSONObject().put("name", name).toString().toRequestBody("application/json".toMediaType())).build()
        Net.http.newCall(req).execute().use { r ->
            val t = r.body?.string() ?: ""
            if (!r.isSuccessful) {
                val e = try { JSONObject(t).optString("error") } catch (x: Exception) { "" }
                throw IOException(e.ifEmpty { "RAIDPool antwortet über Home Assistant nicht (${r.code}) – ist die RAIDPool-Version aktuell?" })
            }
            return JSONObject(t)
        }
    }
}
