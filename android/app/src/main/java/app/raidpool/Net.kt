package app.raidpool

import android.content.Context
import android.net.wifi.WifiManager
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import org.json.JSONObject
import java.io.IOException
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.NetworkInterface
import java.net.SocketTimeoutException
import java.util.concurrent.TimeUnit

object Net {
    val http: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(8, TimeUnit.SECONDS)
        .readTimeout(120, TimeUnit.SECONDS)
        .writeTimeout(120, TimeUnit.SECONDS)
        .followRedirects(true)
        .build()

    fun quick(ms: Long): OkHttpClient = http.newBuilder()
        .connectTimeout(ms, TimeUnit.MILLISECONDS).readTimeout(ms, TimeUnit.MILLISECONDS).callTimeout(ms, TimeUnit.MILLISECONDS).build()

    /** Heimnetz-Adresse ohne Port („192.168.1.5“, „nas“) → RAIDPool lauscht auf 5010. */
    fun norm(u0: String): String {
        var u = u0.trim().trimEnd('/')
        if (u.isEmpty()) return ""
        if (!u.startsWith("http://", true) && !u.startsWith("https://", true)) u = "http://$u"
        val rest = u.substringAfter("://")
        val host = rest.substringBefore('/')
        if (u.startsWith("http://", true) && !host.contains(':')) u = "http://$host:5010" + rest.removePrefix(host)
        return u.trimEnd('/')
    }

    fun ping(base: String, ms: Long): JSONObject? = try {
        quick(ms).newCall(Request.Builder().url("$base/app/ping").header("X-RAIDPool-Device", App.s.token).build()).execute().use { r ->
            if (!r.isSuccessful) null else JSONObject(r.body?.string() ?: "{}").takeIf { it.optString("app") == "RAIDPool" }
        }
    } catch (e: Exception) { null }
}

/** Verbindung zum Server: Heimnetz, Suche im Heimnetz, eigene Adresse oder über Home Assistant. */
object Server {
    @Volatile var base = ""; private set
    @Volatile var viaHa = false; private set
    @Volatile var online = false; private set
    @Volatile private var checkedAt = 0L
    private val lock = Any()
    var onChange: ((Boolean) -> Unit)? = null

    fun invalidate() { checkedAt = 0 }

    fun resolve(force: Boolean = false): String {
        synchronized(lock) {
            if (!force && base.isNotEmpty() && System.currentTimeMillis() - checkedAt < 30_000) return base
            val s = App.s
            val was = online
            var ok = false
            if (s.localUrl.isNotEmpty() && Net.ping(s.localUrl, 1500) != null) { base = s.localUrl; viaHa = false; ok = true }
            if (!ok) {
                val found = Discovery.find(900)
                val hit = found.firstOrNull { it.optString("name").equals(s.server, true) } ?: found.singleOrNull()
                val u = hit?.optString("url")?.let { Net.norm(it) }
                if (!u.isNullOrEmpty() && Net.ping(u, 1500) != null) { s.localUrl = u; base = u; viaHa = false; ok = true }
            }
            if (!ok && s.publicUrl.isNotEmpty() && Net.ping(s.publicUrl.trimEnd('/'), 8000) != null) { base = s.publicUrl.trimEnd('/'); viaHa = false; ok = true }
            if (!ok && Ha.ready()) {
                try { Ha.ensureSession(); base = Ha.base(); viaHa = true; ok = true } catch (e: Exception) { }
            }
            online = ok
            if (!ok && base.isEmpty()) base = s.localUrl.ifEmpty { s.publicUrl }
            checkedAt = System.currentTimeMillis()
            if (was != online) try { onChange?.invoke(online) } catch (e: Exception) { }
            return base
        }
    }

    /** Anfrage an RAIDPool (mit Geräteschlüssel bzw. HA-Ingress-Sitzung). */
    fun call(method: String, path: String, body: ByteArray?, ctype: String?, range: String?): Response {
        resolve()
        if (!online) resolve(true)
        if (!online) throw IOException("Keine Verbindung zum Server")
        val b = base
        fun req(): Request {
            val r = Request.Builder().url(b.trimEnd('/') + path)
            if (App.s.token.isNotEmpty()) r.header("X-RAIDPool-Device", App.s.token)
            if (viaHa) Ha.session?.let { r.header("Cookie", "ingress_session=$it") }
            if (range != null) r.header("Range", range)
            val m = method.uppercase()
            val rb = if (m == "GET" || m == "HEAD") null else (body ?: ByteArray(0)).toRequestBody(ctype?.toMediaTypeOrNull())
            r.method(m, rb)
            return r.build()
        }
        try {
            var r = Net.http.newCall(req()).execute()
            if (viaHa && (r.code == 401 || r.code == 403 || r.code == 404) && (r.header("Content-Type") ?: "").contains("html")) {
                r.close(); Ha.ensureSession(true); r = Net.http.newCall(req()).execute()
            }
            return r
        } catch (e: IOException) {
            checkedAt = 0
            throw e
        }
    }

    fun json(method: String, path: String, body: JSONObject? = null): JSONObject {
        call(method, path, body?.toString()?.toByteArray(), "application/json", null).use { r ->
            val t = r.body?.string() ?: "{}"
            val j = try { JSONObject(t) } catch (e: Exception) { JSONObject() }
            if (!r.isSuccessful) throw IOException(j.optString("error").ifEmpty { "Fehler ${r.code}" })
            return j
        }
    }
}

/** RAIDPool im Heimnetz finden: UDP-Rundruf an Port 5012 und bekannte Namen. */
object Discovery {
    fun find(ms: Int): List<JSONObject> {
        val res = mutableListOf<JSONObject>()
        val seen = HashSet<String>()
        val wifi = App.ctx.applicationContext.getSystemService(Context.WIFI_SERVICE) as? WifiManager
        val lock = try { wifi?.createMulticastLock("raidpool")?.apply { setReferenceCounted(false); acquire() } } catch (e: Exception) { null }
        try {
            DatagramSocket().use { sock ->
                sock.broadcast = true
                sock.soTimeout = 250
                val ask = "RAIDPOOL-DISCOVER".toByteArray()
                val targets = linkedSetOf<InetAddress>(InetAddress.getByName("255.255.255.255"))
                try {
                    NetworkInterface.getNetworkInterfaces()?.toList()?.forEach { ni ->
                        if (ni.isUp && !ni.isLoopback) ni.interfaceAddresses.forEach { ia -> ia.broadcast?.let { targets.add(it) } }
                    }
                } catch (e: Exception) { }
                for (t in targets) try { sock.send(DatagramPacket(ask, ask.size, t, 5012)) } catch (e: Exception) { }
                val until = System.currentTimeMillis() + ms
                val buf = ByteArray(4096)
                while (System.currentTimeMillis() < until) {
                    try {
                        val pk = DatagramPacket(buf, buf.size)
                        sock.receive(pk)
                        val j = JSONObject(String(pk.data, 0, pk.length))
                        if (j.optString("app") == "RAIDPool" && seen.add(j.optString("url"))) res.add(j)
                    } catch (e: SocketTimeoutException) { } catch (e: Exception) { }
                }
            }
        } catch (e: Exception) { } finally { try { lock?.release() } catch (e: Exception) { } }
        if (res.isEmpty()) {
            for (n in listOf("homeassistant.local", "homeassistant")) {
                val u = "http://$n:5010"
                val j = Net.ping(u, 1200) ?: continue
                res.add(JSONObject().put("app", "RAIDPool").put("name", j.optString("server")).put("url", u).put("version", j.optString("version")))
                break
            }
        }
        return res
    }
}
