package app.rondo.drive

import okhttp3.FormBody
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException

data class Entity(val id: String, val state: String, val attr: JSONObject) {
    val domain get() = id.substringBefore('.')
    val name: String get() = attr.optString("friendly_name").ifEmpty { id }
    val at: P? get() = if (attr.has("latitude") && attr.has("longitude")) P(attr.optDouble("longitude"), attr.optDouble("latitude")).takeIf { !it.lon.isNaN() && !it.lat.isNaN() } else null
    val on get() = state in setOf("on", "open", "unlocked", "heat", "cool", "heat_cool", "auto", "playing", "opening")
    val risky get() = domain == "lock" || domain == "cover" && attr.optString("device_class") in setOf("garage", "gate", "door") || domain == "alarm_control_panel"
}

/** Home Assistant: Anmeldung mit dem eigenen Konto, Zustände lesen, schalten. */
object Ha {
    const val CLIENT = "https://rondo-drive.local/"
    const val BACK = "https://rondo-drive.local/auth"
    private var access = ""; private var until = 0L; private val gate = Any()
    @Volatile var states: Map<String, Entity> = emptyMap(); private set
    @Volatile var error = ""; private set

    /** Nur für Bildschirmtests. */
    fun demo(l: List<Entity>) { states = l.associateBy { it.id }; error = "" }
    val ready get() = Store.haUrl.isNotEmpty() && Store.haToken.isNotEmpty()
    fun norm(u: String) = u.trim().trimEnd('/').let { if (it.startsWith("http", true)) it else "https://$it" }
    private fun enc(x: String) = java.net.URLEncoder.encode(x, "UTF-8")
    fun loginUrl(u: String, state: String) = "${norm(u)}/auth/authorize?response_type=code&client_id=${enc(CLIENT)}&redirect_uri=${enc(BACK)}&state=$state"

    private fun token(url: String, form: Map<String, String>): JSONObject {
        val b = FormBody.Builder(); form.forEach { (k, v) -> b.add(k, v) }
        return JSONObject(Net.text(Request.Builder().url("$url/auth/token").post(b.build()).build()))
    }
    private fun keep(t: JSONObject) { access = t.optString("access_token"); until = System.currentTimeMillis() + (t.optLong("expires_in", 1800) - 60) * 1000 }
    fun login(u: String, code: String) {
        val url = norm(u); val t = token(url, mapOf("grant_type" to "authorization_code", "code" to code, "client_id" to CLIENT))
        synchronized(gate) { Store.haUrl = url; Store.haToken = t.optString("refresh_token"); keep(t) }
        refresh(); guess()
    }
    fun logout() { synchronized(gate) { Store.haToken = ""; access = ""; until = 0 }; states = emptyMap() }

    private fun bearer(): String = synchronized(gate) {
        if (System.currentTimeMillis() < until) return access
        if (!ready) throw IOException("Nicht bei Home Assistant angemeldet")
        try { keep(token(Store.haUrl, mapOf("grant_type" to "refresh_token", "refresh_token" to Store.haToken, "client_id" to CLIENT))) }
        catch (e: HttpFail) { throw IOException(if (e.code in 400..403) "Bitte neu bei Home Assistant anmelden" else "Home Assistant antwortet nicht") }
        access
    }
    private fun req(path: String) = Request.Builder().url(Store.haUrl + path).header("Authorization", "Bearer " + bearer())

    fun refresh() {
        if (!ready) return
        try { states = JSONArray(Net.text(req("/api/states").build())).objs().map { Entity(it.optString("entity_id"), it.optString("state"), it.optJSONObject("attributes") ?: JSONObject()) }.associateBy { it.id }; error = "" }
        catch (e: Exception) { error = e.message ?: "Home Assistant ist nicht erreichbar" }
    }
    fun call(domain: String, service: String, id: String) { Net.text(req("/api/services/$domain/$service").post(JSONObject().put("entity_id", id).toString().toRequestBody(Net.JSON)).build()) }

    /** Eine Kachel antippen: das Naheliegende tun. */
    fun tap(e: Entity) = when (e.domain) {
        "script", "scene" -> call(e.domain, "turn_on", e.id)
        "button", "input_button" -> call(e.domain, "press", e.id)
        "lock" -> call("lock", if (e.state == "locked") "unlock" else "lock", e.id)
        "cover" -> call("cover", if (e.state == "open" || e.state == "opening") "close_cover" else "open_cover", e.id)
        "climate" -> call("climate", if (e.state == "off") "turn_on" else "turn_off", e.id)
        else -> call("homeassistant", "toggle", e.id)
    }
    val USABLE = setOf("light", "switch", "cover", "lock", "script", "scene", "button", "input_button", "input_boolean", "climate", "fan", "automation", "media_player")

    fun people(): List<Entity> { val own = states.values.filter { it.domain == "person" }.map { it.attr.optString("source") }.toSet()
        return states.values.filter { it.at != null && (it.domain == "person" || it.domain == "device_tracker" && it.id !in own) && it.id !in Store.list("hide") }.sortedWith(compareBy({ it.domain != "person" }, { it.name })) }
    fun home(): Place? = Store.spot("home") ?: states["zone.home"]?.at?.let { Place("Zuhause", "", it) }

    /** Ladeplanung: Die Rollen lassen sich in den Einstellungen zuordnen; hier nur ein Vorschlag nach Namen. */
    val ROLES = linkedMapOf("soc" to "Akkustand", "start" to "Geplanter Start", "end" to "Geplantes Ende", "price" to "Strompreis jetzt", "now" to "Taste „Jetzt laden“", "cheap" to "Taste „Wenn günstig“", "stop" to "Taste „Laden beenden“")
    /** Akkustand am Ziel in Prozent, wenn Akkugröße und Verbrauch eingetragen sind. */
    fun after(m: Double): Int? { val s = role("soc")?.state?.toDoubleOrNull() ?: return null; val cap = Store.num("car.kwh"); val use = Store.num("car.use"); return if (cap <= 0 || use <= 0) null else Math.round(s - m / 1000 * use / cap).toInt() }
    /** Preise der nächsten Stunden, falls der Preissensor sie als Liste mitliefert: Beginn und Preis. */
    fun prices(): List<Pair<Long, Double>> = prices(role("price")?.attr)
    fun prices(a: JSONObject?): List<Pair<Long, Double>> { if (a == null) return emptyList(); val out = java.util.TreeMap<Long, Double>()
        for (k in a.keys()) { val l = a.optJSONArray(k) ?: continue; for (o in l.objs()) { val s = o.keys().asSequence().firstOrNull { it.contains("start", true) || it == "from" || it == "time" } ?: continue; val v = o.keys().asSequence().firstOrNull { Regex("price|value|total", RegexOption.IGNORE_CASE).containsMatchIn(it) && !o.optDouble(it).isNaN() } ?: continue
            val t = try { java.time.OffsetDateTime.parse(o.optString(s).replace(' ', 'T')).toInstant().toEpochMilli() } catch (_: Exception) { continue }; out[t] = o.optDouble(v) } }
        return out.toList() }
    fun role(r: String): Entity? = states[Store.get("charge.$r")]
    private fun guess() {
        fun find(r: String, d: Set<String>, re: String) { if (Store.get("charge.$r").isEmpty()) states.values.firstOrNull { it.domain in d && Regex(re, RegexOption.IGNORE_CASE).containsMatchIn(it.id + " " + it.name) }?.let { Store.set("charge.$r", it.id) } }
        val press = setOf("script", "button", "input_button")
        find("now", press, "(wallbox|lade).*jetzt|jetzt.*laden"); find("cheap", press, "(wallbox|lade).*g(ü|ue)nstig"); find("stop", press, "(wallbox|lade).*(beenden|stop)")
        find("start", setOf("input_datetime", "sensor"), "(wallbox|lade).*geplanter.start"); find("end", setOf("input_datetime", "sensor"), "(wallbox|lade).*geplantes.ende")
    }
}
