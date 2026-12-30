package app.rondo.drive

import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.util.concurrent.TimeUnit

class HttpFail(val code: Int, m: String) : IOException(m)

object Net {
    val http: OkHttpClient = OkHttpClient.Builder().connectTimeout(12, TimeUnit.SECONDS).readTimeout(30, TimeUnit.SECONDS)
        .addInterceptor { c -> c.proceed(c.request().newBuilder().header("User-Agent", "RondoDrive/0.1 (Android)").build()) }.build()
    val JSON = "application/json".toMediaType()
    fun text(r: Request): String = http.newCall(r).execute().use { val t = it.body?.string() ?: ""; if (!it.isSuccessful) throw HttpFail(it.code, "Der Dienst antwortet mit Fehler ${it.code}"); t }
    /** Freie Kartendaten; fällt der Hauptserver aus, hilft ein zweiter. */
    fun overpass(q: String): String { val b = okhttp3.FormBody.Builder().add("data", q).build(); var bad: Exception? = null
        for (u in listOf("https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter")) try { return text(Request.Builder().url(u).post(b).build()) } catch (e: Exception) { bad = e }
        throw bad!! }
}

internal fun JSONArray?.objs(): List<JSONObject> = if (this == null) emptyList() else (0 until length()).mapNotNull { optJSONObject(it) }
internal fun JSONArray?.strs(): List<String> = if (this == null) emptyList() else (0 until length()).map { optString(it) }

/** Routen: TomTom mit Verkehr (zwei Schnittstellen), sonst der freie Dienst von FOSSGIS auf Basis von OpenStreetMap. */
object Routing {
    private const val TT = "https://api.tomtom.com"
    private const val OSRM = "https://routing.openstreetmap.de/routed-car/route/v1/driving/"
    @Volatile var kind = 0; private set    // 1 = bisherige, 2 = neuere TomTom-Schnittstelle; je nach Schlüssel

    /** Farbige Verkehrslage als Kartenkacheln, passend zur Art des Schlüssels. */
    fun flow(key: String) = if (kind == 1) "$TT/traffic/map/4/tile/flow/relative0/{z}/{x}/{y}.png?tileSize=512&thickness=6&key=$key" else "$TT/maps/orbis/traffic/flow/raster/tile/{z}/{x}/{y}?apiVersion=2&style=light&tileSize=512&key=$key"

    fun forget() { kind = 0 }

    fun find(from: P, to: P, heading: Int?, key: String, more0: Int = 2, stops: List<P> = emptyList(), avoid: Set<String> = emptySet()): List<Route> {
        val more = if (stops.isEmpty()) more0 else 0
        if (key.isNotBlank()) {
            for (k in if (kind == 0) listOf(1, 2) else listOf(kind)) try {
                val r = if (k == 1) classic(from, to, heading, key, more, stops, avoid) else orbis(from, to, heading, key, more, stops, avoid)
                if (r.isNotEmpty()) { kind = k; r.forEach { x -> if (x.lanes.isEmpty()) try { x.lanes = lanesFor(x) } catch (_: Exception) { } }; return r }
            } catch (_: Exception) { }
        }
        return osrm(listOf(from) + stops + to, more > 0, stops.isNotEmpty())
    }

    // ------------------------------------------------------------------ TomTom, bisherige Schnittstelle
    private fun classic(a: P, b: P, heading: Int?, key: String, more: Int, stops: List<P>, avoid: Set<String>): List<Route> {
        val u = "$TT/routing/1/calculateRoute/${(listOf(a) + stops + b).joinToString(":") { "${it.lat},${it.lon}" }}/json".toHttpUrl().newBuilder()
            .addQueryParameter("key", key).addQueryParameter("traffic", "true").addQueryParameter("travelMode", "car")
            .addQueryParameter("instructionsType", "text").addQueryParameter("language", "de-DE").addQueryParameter("maxAlternatives", "$more")
        for (s in listOf("lanes", "speedLimit", "traffic", "country")) u.addQueryParameter("sectionType", s)
        avoid.forEach { u.addQueryParameter("avoid", it) }
        if (heading != null) u.addQueryParameter("vehicleHeading", "$heading")
        return parseClassic(Net.text(Request.Builder().url(u.build()).build()))
    }

    fun parseClassic(t: String): List<Route> = JSONObject(t).optJSONArray("routes").objs().map { r ->
        val pts = r.optJSONArray("legs").objs().flatMap { l -> l.optJSONArray("points").objs().map { P(it.getDouble("longitude"), it.getDouble("latitude")) } }
        val s = r.getJSONObject("summary"); val g = Route(pts, 0.0, 0, emptyList())
        fun m(i: Int) = g.cum[i.coerceIn(0, pts.size - 1)]
        val lanes = ArrayList<Lanes>(); val limits = ArrayList<Limit>(); val jams = ArrayList<Jam>(); val lands = ArrayList<Stretch>()
        for (x in r.optJSONArray("sections").objs()) {
            val a = m(x.optInt("startPointIndex")); val b = m(x.optInt("endPointIndex"))
            when (x.optString("sectionType")) {
                "LANES" -> lanes += Lanes(a, b, x.optJSONArray("lanes").objs().map { Lane(it.optJSONArray("directions").strs().mapNotNull(::dir), dir(it.optString("follow"))) })
                "SPEED_LIMIT" -> x.optInt("maxSpeedLimitInKmh").takeIf { it > 0 }?.let { limits += Limit(a, b, it) }
                "TRAFFIC" -> jams += Jam(a, b, x.optInt("delayInSeconds"), x.optInt("magnitudeOfDelay"), x.optString("simpleCategory"))
                "COUNTRY" -> lands += Stretch(a, b, iso2(x.optString("countryCode")))
            }
        }
        val moves = r.optJSONObject("guidance")?.optJSONArray("instructions").objs().map { i ->
            Maneuver(i.optDouble("routeOffsetInMeters"), i.optDouble("travelTimeInSeconds"), kind(i.optString("maneuver")), i.optString("street"), i.optJSONArray("roadNumbers").strs(),
                i.optString("signpostText"), i.optString("exitNumber"), i.optInt("roundaboutExitNumber"), i.optDouble("turnAngleInDecimalDegrees", 0.0), i.optString("maneuver").contains("MOTORWAY"))
        }
        Route(pts, s.optDouble("travelTimeInSeconds"), s.optInt("trafficDelayInSeconds"), fit(moves, g.length), lanes, limits, jams, lands, "TomTom")
    }

    // ------------------------------------------------------------------ TomTom, neuere Schnittstelle (Orbis)
    private fun orbis(a: P, b: P, heading: Int?, key: String, more: Int, stops: List<P>, avoid: Set<String>): List<Route> {
        fun pt(p: P) = JSONObject().put("type", "Point").put("coordinates", JSONArray(listOf(p.lon, p.lat)))
        val body = JSONObject().put("routePlanningLocations", JSONObject().put("origin", pt(a)).put("destination", pt(b)).apply { if (stops.isNotEmpty()) put("waypoints", JSONObject().put("type", "MultiPoint").put("coordinates", JSONArray(stops.map { JSONArray(listOf(it.lon, it.lat)) }))) })
            .put("traffic", "live").put("guidance", "instructions").put("instructionPhonetics", "ipa").put("maxPathAlternativeRoutes", more)
        if (avoid.isNotEmpty()) body.put("avoids", JSONArray(avoid.toList()))
        if (heading != null) body.put("vehicleHeadingInDegrees", heading)
        return parseOrbis(Net.text(Request.Builder().url("$TT/maps/orbis/routing/routes/calculate?apiVersion=3").header("TomTom-Api-Key", key).header("TomTom-Api-Version", "3")
            .header("Accept-Language", "de-DE").header("Attributes", "routes(summary,path,legs,instructions,sections(traffic,speedLimit,country))").post(body.toString().toRequestBody(Net.JSON)).build()))
    }

    fun parseOrbis(t: String): List<Route> = JSONObject(t).optJSONArray("routes").objs().map { r ->
        fun line(o: JSONObject?) = o?.optJSONArray("coordinates")?.let { c -> (0 until c.length()).map { val q = c.getJSONArray(it); P(q.getDouble(0), q.getDouble(1)) } } ?: emptyList()
        val pts = line(r.optJSONObject("path")).ifEmpty { r.optJSONArray("legs").objs().flatMap { line(it.optJSONObject("path")) } }
        val s = r.getJSONObject("summary"); val g = Route(pts, 0.0, 0, emptyList()); val sec = r.optJSONObject("sections")
        fun <T> each(n: String, f: (JSONObject, Double, Double) -> T?) = sec?.optJSONArray(n).objs().mapNotNull { f(it, g.cum[it.optInt("startPathIndex").coerceIn(0, pts.size - 1)], g.cum[it.optInt("endPathIndex").coerceIn(0, pts.size - 1)]) }
        val levels = listOf("unknown", "minor", "moderate", "major", "undefined")
        val jams = each("traffic") { x, a, b -> Jam(a, b, x.optInt("delayDurationInSeconds"), levels.indexOf(x.optString("delayMagnitude")).coerceAtLeast(0), x.optString("iconCategory")) }
        val limits = each("speedLimit") { x, a, b -> x.optJSONArray("speedRestrictions").objs().firstOrNull()?.optInt("inKilometersPerHour")?.takeIf { it > 0 }?.let { Limit(a, b, it) } }
        val lands = each("country") { x, a, b -> Stretch(a, b, x.optString("countryCodeIso2")) }
        fun txt(o: JSONObject?) = o?.optString("text") ?: ""
        val total = s.optDouble("travelDurationInSeconds")
        val moves = r.optJSONArray("instructions").objs().map { i ->
            val n = i.optJSONObject("nextRoadInformation"); val sp = i.optJSONObject("signpost"); val at = i.optDouble("routeOffsetInMeters", 0.0)
            val time = i.optJSONArray("routePath").objs().firstOrNull { it.optDouble("distanceFromRouteStartInMeters", -1.0) >= at - 1 }?.optDouble("travelTimeFromRouteStartInSeconds") ?: (total * at / g.length)
            val refs = (n?.optJSONArray("roadShields").objs().map { txt(it.optJSONObject("roadNumber")) } + n?.optJSONArray("roadNumbers").objs().map { txt(it.optJSONObject("identifier")).ifEmpty { txt(it) } }).filter { it.isNotBlank() }.distinct()
            Maneuver(at, time, kind(i.optString("maneuver")), n?.optJSONArray("roadNames").objs().firstOrNull()?.let { txt(it).ifEmpty { txt(it.optJSONObject("identifier")) } } ?: "", refs,
                txt(sp?.optJSONObject("towardName")).ifEmpty { txt(sp?.optJSONObject("exitName")) }, txt(sp?.optJSONObject("exitNumber")).ifEmpty { sp?.opt("exitNumber")?.takeIf { it is String || it is Number }?.toString() ?: "" },
                i.optInt("roundaboutExitNumber"), i.optDouble("changeOfAngleInDegrees", 0.0), n?.optJSONArray("properties").strs().contains("motorway") || i.optString("maneuver").contains("otorway"))
        }
        Route(pts, total, s.optInt("trafficDelayDurationInSeconds"), fit(moves, g.length), emptyList(), limits, jams, lands, "TomTom")
    }

    // ------------------------------------------------------------------ freier Dienst
    private fun osrm(via: List<P>, more: Boolean, halts: Boolean = false): List<Route> {
        val u = OSRM + via.joinToString(";") { "%.6f,%.6f".format(java.util.Locale.US, it.lon, it.lat) } + "?overview=full&geometries=geojson&steps=true&alternatives=" + more
        return parseOsrm(Net.text(Request.Builder().url(u).build()), halts)
    }

    /** Freie Route genau entlang dieser Punkte. */
    fun along(via: List<P>) = osrm(via, false).first()

    fun parseOsrm(t: String, halts: Boolean = false): List<Route> {
        val d = JSONObject(t); if (d.optString("code") != "Ok") throw IOException("Zwischen diesen Orten gibt es keine Route")
        return d.optJSONArray("routes").objs().map { r ->
            val c = r.getJSONObject("geometry").getJSONArray("coordinates"); val pts = (0 until c.length()).map { val q = c.getJSONArray(it); P(q.getDouble(0), q.getDouble(1)) }
            val g = Route(pts, 0.0, 0, emptyList()); val scale = if (r.optDouble("distance") > 0) g.length / r.optDouble("distance") else 1.0
            var at = 0.0; var time = 0.0; val moves = ArrayList<Maneuver>(); val lanes = ArrayList<Lanes>(); var was = 0.0
            val legs = r.optJSONArray("legs").objs()
            legs.forEachIndexed { li, leg -> for (s in leg.optJSONArray("steps").objs()) {
                val m = s.getJSONObject("maneuver"); val type = m.optString("type"); val mod = m.optString("modifier")
                val k = when (type) {
                    "depart" -> Kind.DEPART
                    "arrive" -> when (mod) { "left" -> Kind.ARRIVE_L; "right" -> Kind.ARRIVE_R; else -> Kind.ARRIVE }
                    "roundabout", "rotary" -> Kind.ROUNDABOUT
                    "exit roundabout", "exit rotary", "notification" -> null
                    "off ramp" -> if (mod.contains("left")) Kind.EXIT_L else Kind.EXIT_R
                    "merge" -> null
                    "fork" -> if (mod.contains("left")) Kind.KEEP_L else if (mod.contains("right")) Kind.KEEP_R else Kind.STRAIGHT
                    "new name" -> null
                    else -> when (mod) { "uturn" -> Kind.UTURN; "sharp right" -> Kind.SHARP_R; "right" -> Kind.RIGHT; "slight right" -> Kind.SLIGHT_R; "sharp left" -> Kind.SHARP_L; "left" -> Kind.LEFT; "slight left" -> Kind.SLIGHT_L; else -> if (type == "continue") null else Kind.STRAIGHT }
                }
                val inner = li > 0 && type == "depart" || li < legs.size - 1 && type == "arrive"    // Zwischenpunkte sind keine Halte
                if (halts && inner && type == "arrive") moves += Maneuver(at * scale, time, Kind.STOP)
                if (k != null && !inner) moves += Maneuver(at * scale, time, k, s.optString("name"), s.optString("ref").split(";").map { it.trim() }.filter { it.isNotEmpty() },
                    s.optString("destinations").substringAfter(": ").replace(",", ",").trim(), s.optString("exits"), m.optInt("exit"), Geo.turn(m.optDouble("bearing_before", 0.0), m.optDouble("bearing_after", 0.0)),
                    type.contains("ramp") || s.optString("ref").matches(Regex("(A|E) ?\\d+.*")))
                for (x in s.optJSONArray("intersections").objs()) {
                    val l = x.optJSONArray("lanes").objs(); if (l.isEmpty()) continue
                    val q = x.getJSONArray("location"); val (o, off) = g.near(P(q.getDouble(0), q.getDouble(1)), (was - 30).coerceAtLeast(0.0), (was + 20000).coerceAtMost(g.length)); if (off > 25) continue
                    was = o
                    val go = l.filter { it.optBoolean("valid") }.map { it.optString("valid_indication") }
                    lanes += Lanes((o - 400).coerceAtLeast(0.0), o, l.map { Lane(it.optJSONArray("indications").strs().mapNotNull(::dir).ifEmpty { listOf(Dir.STRAIGHT) },
                        if (it.optBoolean("valid")) dir(it.optString("valid_indication")) ?: it.optJSONArray("indications").strs().mapNotNull(::dir).firstOrNull() ?: Dir.STRAIGHT else null) })
                    if (go.isEmpty()) lanes.removeAt(lanes.size - 1)
                }
                at += s.optDouble("distance"); time += s.optDouble("duration")
            } }
            // Spuranzeigen beginnen frühestens hinter der vorigen Kreuzung
            val clean = lanes.mapIndexed { i, x -> if (i > 0 && x.from < lanes[i - 1].to) x.copy(from = lanes[i - 1].to) else x }.filter { it.to > it.from }
            Route(pts, r.optDouble("duration"), 0, fit(moves, g.length), clean, source = "OpenStreetMap")
        }
    }

    /** Spuren aus OpenStreetMap für eine TomTom-Route: dieselbe Strecke nachfahren und nur übernehmen, was wirklich deckungsgleich ist. */
    private fun lanesFor(r: Route): List<Lanes> {
        val n = (r.length / 4000).toInt().coerceIn(1, 22)
        val via = (0..n).map { r.at(r.length * it / n) }
        return take(r, osrm(via, false).first())
    }
    fun take(r: Route, o: Route): List<Lanes> = o.lanes.mapNotNull { l ->
        val here = o.at(l.to); val ahead = o.at((l.to + 70).coerceAtMost(o.length))
        val (m, d) = r.near(here); val (m2, d2) = r.near(ahead)
        if (d > 18 || d2 > 14 || m2 < m) null else Lanes((m - (l.to - l.from)).coerceAtLeast(0.0), m, l.list)
    }.sortedBy { it.from }

    private fun fit(m: List<Maneuver>, len: Double) = m.map { if (it.at > len || it.kind in ARR && it.at > len - 60) it.copy(at = len) else it }
    val ARR = setOf(Kind.ARRIVE, Kind.ARRIVE_L, Kind.ARRIVE_R)

    fun dir(s: String): Dir? = when (s.uppercase().replace(' ', '_').replace("-", "_")) {
        "STRAIGHT", "THROUGH", "NONE" -> Dir.STRAIGHT
        "SLIGHT_RIGHT" -> Dir.SLIGHT_R; "RIGHT" -> Dir.RIGHT; "SHARP_RIGHT" -> Dir.SHARP_R; "RIGHT_U_TURN" -> Dir.UTURN_R
        "SLIGHT_LEFT" -> Dir.SLIGHT_L; "LEFT" -> Dir.LEFT; "SHARP_LEFT" -> Dir.SHARP_L; "LEFT_U_TURN", "UTURN" -> Dir.UTURN_L
        else -> null
    }

    /** Beide TomTom-Schreibweisen: TURN_RIGHT und turnRight. */
    fun kind(s0: String): Kind {
        val s = s0.uppercase().replace("_", "")
        return when {
            s.startsWith("WAYPOINT") -> Kind.STOP
            s.startsWith("ROUNDABOUT") -> Kind.ROUNDABOUT
            s == "ARRIVELEFT" -> Kind.ARRIVE_L; s == "ARRIVERIGHT" -> Kind.ARRIVE_R; s.startsWith("ARRIVE") -> Kind.ARRIVE
            s == "DEPART" -> Kind.DEPART
            s == "TURNRIGHT" -> Kind.RIGHT; s == "TURNLEFT" -> Kind.LEFT
            s == "SHARPRIGHT" || s == "TURNSHARPRIGHT" -> Kind.SHARP_R; s == "SHARPLEFT" || s == "TURNSHARPLEFT" -> Kind.SHARP_L
            s == "BEARRIGHT" || s == "TURNSLIGHTRIGHT" -> Kind.SLIGHT_R; s == "BEARLEFT" || s == "TURNSLIGHTLEFT" -> Kind.SLIGHT_L
            s == "KEEPRIGHT" || s == "SWITCHMOTORWAYRIGHT" -> Kind.KEEP_R; s == "KEEPLEFT" || s == "SWITCHMOTORWAYLEFT" -> Kind.KEEP_L
            s in setOf("TAKEEXIT", "MOTORWAYEXITRIGHT", "EXITMOTORWAYRIGHT") -> Kind.EXIT_R; s in setOf("MOTORWAYEXITLEFT", "EXITMOTORWAYLEFT") -> Kind.EXIT_L
            s.contains("UTURN") -> Kind.UTURN; s.contains("FERRY") -> Kind.FERRY; s.startsWith("ENTER") || s.startsWith("MERGE") -> Kind.MERGE
            else -> Kind.STRAIGHT
        }
    }
    private val ISO = java.util.Locale.getISOCountries().associateBy { try { java.util.Locale("", it).isO3Country } catch (_: Exception) { it } }
    fun iso2(c: String) = if (c.length == 3) ISO[c] ?: c else c
}
