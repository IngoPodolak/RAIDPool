package app.rondo.drive

import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.Callable
import java.util.concurrent.Executors
import kotlin.math.abs

/**
 * Google-Routen mit Verkehr. Übernommen werden Verlauf, Fahrzeit und Entfernung; Googles Wegbeschreibung darf im EWR nicht
 * zusammen mit einer Karte gezeigt werden. Abbiegehinweise und Spuren entstehen deshalb aus OpenStreetMap entlang derselben Strecke.
 */
object Google {
    const val FREE = 4800    // knapp unter dem monatlichen Freikontingent
    private val month get() = java.time.YearMonth.now().toString()
    val used: Int get() = Store.get("google.n").split("/").let { if (it[0] == month) it.getOrNull(1)?.toIntOrNull() ?: 0 else 0 }
    val on get() = Store.google.isNotBlank() && used < FREE

    fun body(a: P, b: P, heading: Int?, more: Boolean, stops: List<P>, avoid: Set<String>): JSONObject {
        fun pt(p: P, h: Int? = null) = JSONObject().put("location", JSONObject().put("latLng", JSONObject().put("latitude", p.lat).put("longitude", p.lon)).apply { if (h != null) put("heading", h) })
        return JSONObject().put("origin", pt(a, heading)).put("destination", pt(b)).put("travelMode", "DRIVE").put("routingPreference", "TRAFFIC_AWARE").put("polylineQuality", "HIGH_QUALITY").put("polylineEncoding", "GEO_JSON_LINESTRING").put("computeAlternativeRoutes", more && stops.isEmpty())
            .apply { if (stops.isNotEmpty()) put("intermediates", JSONArray(stops.map { pt(it) })); if (avoid.isNotEmpty()) put("routeModifiers", JSONObject().put("avoidTolls", "tollRoads" in avoid).put("avoidHighways", "motorways" in avoid).put("avoidFerries", "ferries" in avoid)) }
    }
    fun raw(a: P, b: P, heading: Int?, more: Boolean, stops: List<P>, avoid: Set<String>, key: String = Store.google): List<Route> {
        synchronized(this) { Store.set("google.n", "$month/${used + 1}") }
        return parse(Net.text(Request.Builder().url("https://routes.googleapis.com/directions/v2:computeRoutes").header("X-Goog-Api-Key", key).header("X-Goog-FieldMask", "routes.duration,routes.staticDuration,routes.distanceMeters,routes.polyline")
            .post(body(a, b, heading, more, stops, avoid).toString().toRequestBody(Net.JSON)).build()))
    }
    fun parse(t: String): List<Route> = JSONObject(t).optJSONArray("routes").objs().mapNotNull { r ->
        fun sec(k: String) = r.optString(k).removeSuffix("s").toDoubleOrNull() ?: 0.0
        val c = r.optJSONObject("polyline")?.optJSONObject("geoJsonLinestring")?.optJSONArray("coordinates") ?: return@mapNotNull null
        val pts = (0 until c.length()).map { val q = c.getJSONArray(it); P(q.getDouble(0), q.getDouble(1)) }; if (pts.size < 2) return@mapNotNull null
        Route(pts, sec("duration"), (sec("duration") - sec("staticDuration")).toInt().coerceAtLeast(0), emptyList(), source = "Google")
    }
    /** Abbiegehinweise und Spuren einer frei berechneten Route [o] auf die Google-Strecke [g] übertragen; null, wenn beide nicht dieselbe Straße nehmen. */
    fun guide(g: Route, o: Route, stops: List<P> = emptyList()): Route? {
        val n = 80; val hit = (0..n).count { o.near(g.at(g.length * it / n)).second < 40 }; if (hit < n * .97) return null
        val k = if (o.seconds > 0) g.seconds / o.seconds else 1.0; var last = 0.0; val moves = ArrayList<Maneuver>()
        for (x in o.moves) { val end = x.kind in Routing.ARR; val (m, d) = if (end) g.length to 0.0 else g.near(o.at(x.at), last, g.length); if (d > 40) continue; moves += x.copy(at = m, time = if (end) g.seconds else x.time * k); last = m }
        for (s in stops) { val m = g.near(s).first; moves += Maneuver(m, g.seconds * m / g.length, Kind.STOP) }
        return Route(g.pts, g.seconds, g.delay, moves.sortedBy { it.at }, Routing.take(g, o), source = "Google")
    }
    fun find(a: P, b: P, heading: Int?, more: Boolean, stops: List<P>, avoid: Set<String>) = raw(a, b, heading, more, stops, avoid).take(if (more) 3 else 1).mapNotNull { g ->
        listOf(3500, 1200).firstNotNullOfOrNull { step -> val n = (g.length / step).toInt().coerceIn(2, 90); try { guide(g, Routing.along((0..n).map { g.at(g.length * it / n) }), stops) } catch (_: Exception) { null } } }
}

/** Google und TomTom nebeneinander: gleiche Strecke wird zu einem Vorschlag mit beiden Fahrzeiten. */
object Best {
    private val pool = Executors.newCachedThreadPool()
    fun find(a: P, b: P, heading: Int?, more: Int, stops: List<P> = emptyList()): List<Route> {
        val by = Store.get("route.by", "beide"); val no = Store.avoid; val google = Google.on && by != "tomtom"
        val g = if (google) pool.submit(Callable { Google.find(a, b, heading, more > 0, stops, no) }) else null
        val needed = !google || Store.tomtom.isNotBlank()
        val t = if (needed) try { Routing.find(a, b, heading, Store.tomtom, more, stops, no) } catch (e: Exception) { if (g == null) throw e else emptyList() } else emptyList()
        val gl = try { g?.get(25, java.util.concurrent.TimeUnit.SECONDS) ?: emptyList() } catch (_: Exception) { emptyList() }
        if (gl.isEmpty()) return t.ifEmpty { Routing.find(a, b, heading, "", more, stops, no) }
        return merge(gl, t.filter { it.source == "TomTom" }, by == "beide")
    }
    fun same(x: Route, y: Route) = abs(x.length - y.length) < x.length * .04 && listOf(.1, .25, .4, .5, .6, .75, .9).all { x.near(y.at(y.length * it)).second < 60 }
    /** Google steht vorn; TomTom steuert Staus, Tempolimits und eigene Strecken bei. */
    fun merge(gl: List<Route>, tl: List<Route>, both: Boolean): List<Route> {
        val left = tl.toMutableList()
        for (g in gl) { borrow(g, tl); val t = left.firstOrNull { same(g, it) } ?: continue; g.rival = "TomTom" to t.seconds; left -= t }
        return if (!both) gl else (listOf(gl.first()) + left.take(1) + (gl.drop(1) + left.drop(1)).sortedBy { it.seconds }).take(3)
    }
    fun borrow(g: Route, tl: List<Route>) { fun part(t: Route, a: Double, b: Double): Pair<Double, Double>? { val (x, d) = g.near(t.at(a)); val (y, e) = g.near(t.at(b)); return if (d < 30 && e < 30 && y > x && abs((y - x) - (b - a)) < 60 + (b - a) * .15) x to y else null }
        val jams = ArrayList<Jam>(); val lim = ArrayList<Limit>(); val land = ArrayList<Stretch>()
        for (t in tl) { t.jams.forEach { j -> part(t, j.from, j.to)?.let { (x, y) -> if (jams.none { it.from < y && it.to > x }) jams += j.copy(from = x, to = y) } }; t.limits.forEach { j -> part(t, j.from, j.to)?.let { (x, y) -> if (lim.none { it.from < y - 1 && it.to > x + 1 }) lim += j.copy(from = x, to = y) } }; t.countries.forEach { j -> part(t, j.from, j.to)?.let { (x, y) -> if (land.none { it.from < y - 1 && it.to > x + 1 }) land += j.copy(from = x, to = y) } } }
        g.jams = jams.sortedBy { it.from }; g.limits = lim.sortedBy { it.from }; g.countries = land.sortedBy { it.from }; g.mapped = tl.any { same(g, it) } }
}

/** Tankstellen für DKV-Kunden. Eine offene Liste gibt es nicht: Grundlage sind OpenStreetMap und die von DKV genannten Marken in Deutschland. */
object Dkv {
    const val APP = "com.dkveuroservice.mobileappkit"
    private val GO = Regex("^(jet|hem|q ?1|team|sprint|go|hoyer|bay ?wa|tankpool ?24)\\b", RegexOption.IGNORE_CASE)
    private val CARD = Regex("^(aral|bp|shell|esso|total|star|orlen|avia|eni|agip|omv|tamoil|raiffeisen|westfalen|bft|classic|oil!?)\\b", RegexOption.IGNORE_CASE)
    /** „app“ = auch mit dem Handy, „card“ = Karte, „maybe“ = nach Marke wahrscheinlich, null = unbekannt oder nein. */
    fun of(g: JSONObject, land: String = Drive.land): String? { val pay = g.optString("payment:dkv"); if (pay == "no") return null; val names = listOf("brand", "operator", "name").map { g.optString(it).trim() }.filter { it.isNotEmpty() }
        return when { land in setOf("", "DE") && names.any { GO.containsMatchIn(it) } -> "app"; pay == "yes" -> "card"; names.any { CARD.containsMatchIn(it) } -> "maybe"; else -> null } }
    fun say(s: String?) = when (s) { "app" -> "DKV, auch mit Handy"; "card" -> "DKV"; "maybe" -> "DKV wahrscheinlich"; else -> "" }
    fun ok(p: Place, mode: Int) = when (mode) { 1 -> p.more["dkv"] != null; 2 -> p.more["dkv"] == "app"; else -> true }
    fun open(c: android.content.Context) = c.packageManager.getLaunchIntentForPackage(APP)?.let { c.startActivity(it); true } ?: false
}
