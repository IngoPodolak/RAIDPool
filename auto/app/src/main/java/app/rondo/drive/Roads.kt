package app.rondo.drive

import okhttp3.FormBody
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.Request
import org.json.JSONObject
import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.floor

data class Cam(val id: Long, val at: P, val kmh: Int, val dir: Double?)
data class CamHint(val dist: Double, val kmh: Int, val zone: Boolean)

/** Darf während der Fahrt vor Blitzern gewarnt werden? Voreinstellung je Land; Unbekanntes bleibt aus. */
object CamRules {
    enum class Mode { ON, ZONE, OFF }
    class Rule(val name: String, val mode: Mode, val why: String, val free: Boolean = true)
    val ALL = linkedMapOf(
        "DE" to Rule("Deutschland", Mode.OFF, "Während der Fahrt verboten: 75 € und 1 Punkt"),
        "NL" to Rule("Niederlande", Mode.ON, "Apps sind erlaubt"),
        "AT" to Rule("Österreich", Mode.ON, "Als Hinweis im Navi erlaubt"),
        "FR" to Rule("Frankreich", Mode.ZONE, "Nur Gefahrenzonen ohne genaue Stelle", false),
        "CH" to Rule("Schweiz", Mode.OFF, "Komplett verboten", false),
        "ES" to Rule("Spanien", Mode.OFF, "Noch nicht geklärt"),
    )
    fun mode(code: String, own: Map<String, Boolean>): Mode {
        val r = ALL[code.uppercase()] ?: return if (code.isNotBlank() && own[code.uppercase()] == true) Mode.ON else Mode.OFF
        return if (!r.free) r.mode else when (own[code.uppercase()]) { true -> Mode.ON; false -> Mode.OFF; null -> r.mode }
    }
}

/** Feste Blitzer und Tempolimits aus OpenStreetMap, gebietsweise geladen und gemerkt. */
class Roads {
    private class Way(val pts: List<P>, val both: Int, val fwd: Int, val back: Int, val oneway: Boolean)
    private val cams = HashMap<String, List<Cam>>(); private val ways = HashMap<String, List<Way>>()
    private val tried = HashMap<String, Long>()
    private fun cell(p: P, s: Double) = floor(p.lon / s).toInt() to floor(p.lat / s).toInt()
    private fun key(c: Pair<Int, Int>) = "${c.first}/${c.second}"

    /** Fehlende Gebiete laden (blockiert, nicht im Hauptthread). Höchstens eine Anfrage je Aufruf. */
    fun load(p: P, bearing: Double, limits: Boolean) {
        val now = System.currentTimeMillis()
        for (q in listOf(p, Geo.move(p, bearing, 6000.0))) { val c = cell(q, CAM); val k = "c" + key(c)
            if (key(c) !in cams && now - (tried[k] ?: 0) > 90000) { tried[k] = now
                val got = ask("node[\"highway\"=\"speed_camera\"](${box(c, CAM)});out;")
                synchronized(this) { cams[key(c)] = parseCams(got) }; return } }
        if (limits) for (q in listOf(p, Geo.move(p, bearing, 1500.0))) { val c = cell(q, WAY); val k = "w" + key(c)
            if (key(c) !in ways && now - (tried[k] ?: 0) > 90000) { tried[k] = now
                val got = ask("way[\"highway\"][~\"^maxspeed\"~\".\"](${box(c, WAY)});out tags geom;")
                synchronized(this) { if (ways.size > 60) ways.clear(); ways[key(c)] = parseWays(got) }; return } }
    }
    private fun box(c: Pair<Int, Int>, s: Double) = "%.4f,%.4f,%.4f,%.4f".format(java.util.Locale.US, c.second * s, c.first * s, (c.second + 1) * s, (c.first + 1) * s)
    private fun ask(q: String) = JSONObject(Net.text(Request.Builder().url("https://overpass-api.de/api/interpreter").post(FormBody.Builder().add("data", "[out:json][timeout:20];$q").build()).build()))

    fun put(p: P, l: List<Cam>) = synchronized(this) { cams[key(cell(p, CAM))] = l }
    fun around(p: P): List<Cam> = synchronized(this) { val (x, y) = cell(p, CAM); (-1..1).flatMap { i -> (-1..1).flatMap { j -> cams[key(x + i to y + j)] ?: emptyList() } } }

    /** Nächster Blitzer voraus: auf der Route, sonst geradeaus in Fahrtrichtung. */
    fun ahead(p: P, bearing: Double, kmh: Double, route: Route?, m: Double): Pair<Cam, Double>? {
        val reach = if (kmh > 85) 1500.0 else if (kmh > 55) 800.0 else 450.0
        return around(p).mapNotNull { c ->
            if (Geo.dist(p, c.at) > reach + 50) return@mapNotNull null
            if (route != null) { val (o, d) = route.near(c.at, m, (m + reach).coerceAtMost(route.length)); if (d < 28 && o > m + 5 && facing(c, route.bearing(o))) c to o - m else null }
            else { val b = Geo.turn(bearing, Geo.bearing(p, c.at)); val d = Geo.dist(p, c.at); val side = d * kotlin.math.sin(Math.toRadians(abs(b)))
                if (abs(b) < 60 && side < 25 + d * .06 && facing(c, bearing)) c to d else null }
        }.minByOrNull { it.second }
    }
    // „direction“ zeigt in Blickrichtung der Kamera, also dem Verkehr entgegen – oder mit, bei Heckmessung
    private fun facing(c: Cam, b: Double) = c.dir == null || abs(Geo.turn(c.dir, b)).let { it > 120 || it < 60 }

    fun limit(p: P, bearing: Double): Int {
        val l = synchronized(this) { ways[key(cell(p, WAY))] } ?: return 0
        var best = 22.0; var v = 0
        for (w in l) for (i in 0 until w.pts.size - 1) { val (_, d) = Geo.foot(p, w.pts[i], w.pts[i + 1]); if (d >= best) continue
            val t = abs(Geo.turn(Geo.bearing(w.pts[i], w.pts[i + 1]), bearing)); val fwd = t < 40; val back = t > 140 && !w.oneway; if (!fwd && !back) continue
            best = d; v = (if (fwd) w.fwd else w.back).takeIf { it > 0 } ?: w.both }
        return v
    }

    companion object {
        const val CAM = 0.25; const val WAY = 0.04
        fun kmh(s: String): Int = Regex("^(\\d+)( ?mph)?$").find(s.trim())?.let { val n = it.groupValues[1].toInt(); if (it.groupValues[2].isNotEmpty()) Math.round(n * 1.609344).toInt() else n } ?: when (s) { "DE:urban", "AT:urban", "CH:urban", "FR:urban" -> 50; "DE:rural", "AT:rural" -> 100; else -> 0 }
        fun parseCams(j: JSONObject) = j.optJSONArray("elements").objs().map { Cam(it.optLong("id"), P(it.getDouble("lon"), it.getDouble("lat")), kmh(it.optJSONObject("tags")?.optString("maxspeed") ?: ""), it.optJSONObject("tags")?.optString("direction")?.toDoubleOrNull()) }
        private fun parseWays(j: JSONObject) = j.optJSONArray("elements").objs().map { w -> val t = w.optJSONObject("tags") ?: JSONObject()
            Way(w.optJSONArray("geometry").objs().map { P(it.getDouble("lon"), it.getDouble("lat")) }, kmh(t.optString("maxspeed")), kmh(t.optString("maxspeed:forward")), kmh(t.optString("maxspeed:backward")), t.optString("oneway") == "yes" || t.optString("highway") == "motorway") }
    }
}

object Places {
    private const val U = "https://photon.komoot.io"
    fun search(q: String, near: P?): List<Place> {
        val u = "$U/api".toHttpUrl().newBuilder().addQueryParameter("q", q).addQueryParameter("lang", "de").addQueryParameter("limit", "8")
        if (near != null) u.addQueryParameter("lon", "%.2f".format(java.util.Locale.US, near.lon)).addQueryParameter("lat", "%.2f".format(java.util.Locale.US, near.lat))
        return parse(Net.text(Request.Builder().url(u.build()).build()))
    }
    /** Adresse zu einem Punkt auf der Karte. */
    fun what(p: P): Place? = parse(Net.text(Request.Builder().url("$U/reverse?lang=de&limit=1&lon=${"%.5f".format(java.util.Locale.US, p.lon)}&lat=${"%.5f".format(java.util.Locale.US, p.lat)}").build())).firstOrNull()?.copy(at = p)
    fun land(p: P): String = parse(Net.text(Request.Builder().url("$U/reverse?lang=de&limit=1&lon=${"%.4f".format(java.util.Locale.US, p.lon)}&lat=${"%.4f".format(java.util.Locale.US, p.lat)}").build())).firstOrNull()?.country ?: ""
    fun parse(t: String) = JSONObject(t).optJSONArray("features").objs().map { f ->
        val p = f.optJSONObject("properties") ?: JSONObject(); val c = f.getJSONObject("geometry").getJSONArray("coordinates")
        val street = listOf(p.optString("street").ifEmpty { if (p.optString("type") == "street") p.optString("name") else "" }, p.optString("housenumber")).filter { it.isNotEmpty() }.joinToString(" ")
        val town = listOf(p.optString("postcode"), p.optString("city").ifEmpty { p.optString("county") }).filter { it.isNotEmpty() }.joinToString(" ")
        val name = p.optString("name").ifEmpty { street.ifEmpty { town.ifEmpty { "Ort" } } }
        Place(name, listOf(street, town, if (p.optString("countrycode") != "DE") p.optString("country") else "").filter { it.isNotEmpty() && it != name }.distinct().joinToString(", "), P(c.getDouble(0), c.getDouble(1)), p.optString("countrycode"))
    }
    /** geo:-Adressen und Kartenlinks, wie sie andere Apps beim Teilen eines Standorts übergeben. */
    fun link(s: String): Place? {
        val n = "(-?\\d{1,3}\\.\\d+)"
        val label = Regex("\\(([^)]+)\\)").find(s)?.groupValues?.get(1)?.let { try { java.net.URLDecoder.decode(it, "UTF-8") } catch (_: Exception) { it } } ?: "Geteilter Standort"
        val t = s.replace("%2C", ",", true)
        val m = Regex("[?&](?:q|query|daddr|ll)=(?:loc:)?$n, ?$n").find(t) ?: Regex("geo:$n,$n").find(t) ?: Regex("@$n,$n").find(t) ?: return null
        val lat = m.groupValues[1].toDouble(); val lon = m.groupValues[2].toDouble()
        return if (lat == 0.0 && lon == 0.0 || abs(lat) > 90 || abs(lon) > 180) null else Place(label, "", P(lon, lat))
    }
}
