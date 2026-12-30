package app.rondo.drive

import okhttp3.Request
import org.json.JSONArray
import org.json.JSONObject
import java.time.LocalDateTime
import java.util.Locale

/** Ein Halt an der Strecke: wie weit noch, und was der Umweg kostet. */
class Halt(val place: Place, val meters: Double, val seconds: Double, val extraMeters: Double, val extraSeconds: Double, val exact: Boolean, val open: Pair<Boolean, String>?)

/** Zwischenstopps nahe der Route: die nächsten drei mit Entfernung und Umweg. */
object Stops {
    enum class What { WC_FREE, WC_PAID, REST, SERVICE, BRAND, FOOD, MARKET, FUEL, CHARGE }
    class Sort(val id: String, val name: String, val sub: String, val icon: Int, val color: Int, val what: What, val re: String = "") { val beside get() = what in setOf(What.WC_FREE, What.WC_PAID, What.REST, What.SERVICE) }
    val WC = listOf(
        Sort("wc0", "WC kostenlos", "Rastplätze mit WC, Autohöfe", R.drawable.ic_wc, TEAL, What.WC_FREE),
        Sort("wc1", "WC kostenpflichtig", "Rasthöfe mit Tankstelle oder Restaurant", R.drawable.ic_wc_paid, BLUE, What.WC_PAID),
    )
    private fun brand(id: String, n: String, re: String) = Sort(id, n, "", R.drawable.ic_burger, ORANGE, What.BRAND, re)
    val FOOD = listOf(
        brand("mcd", "McDonald's", "mc ?donald"), brand("bk", "Burger King", "burger ?king"), brand("pep", "Miss Pepper", "miss ?pepper"), brand("kfc", "KFC", "^kfc|kentucky fried"),
        brand("sub", "Subway", "^subway"), brand("nord", "Nordsee", "^nordsee"), brand("ost", "L'Osteria", "osteria$"),
        Sort("serv", "Rasthof", "", R.drawable.ic_food, RED, What.SERVICE), Sort("rest", "Rastplatz", "Zum Selbstversorgen", R.drawable.ic_rest, GREEN, What.REST),
    )
    val ANY = Sort("food", "Alle", "Alle Ketten und Rasthöfe", R.drawable.ic_food, ORANGE, What.FOOD, FOOD.filter { it.what == What.BRAND }.joinToString("|") { it.re })
    val MARKET = Sort("market", "Supermarkt", "Zur Ankunftszeit geöffnet", R.drawable.ic_basket, PURPLE, What.MARKET)
    val FUEL = listOf(Sort("fuel", "Alle Tankstellen", "", R.drawable.ic_fuel, RED, What.FUEL), Sort("dkv", "DKV", "Tankkarte wird angenommen", R.drawable.ic_wc_paid, ORANGE, What.FUEL), Sort("dkvgo", "DKV mit Handy", "Bezahlen in der DKV App an der Säule", R.drawable.ic_phone, GREEN, What.FUEL))
    val MORE = listOf(Sort("fuel", "Tanken", "", R.drawable.ic_fuel, RED, What.FUEL), Sort("ev", "Laden", "", R.drawable.ic_charge, GREEN, What.CHARGE))

    /** Suchgebiet entlang der Route in Metern; Rastplätze liegen direkt daran. */
    private fun reach(w: What) = when (w) { What.WC_FREE, What.WC_PAID, What.REST, What.SERVICE -> 700; What.FUEL -> 1500; else -> 2500 }
    private fun query(s: Sort, z: String): String {
        val eat = "nwr[amenity~\"^(restaurant|fast_food|cafe)$\"][name~\"${s.re}\",i]$z;"
        return when (s.what) {
            What.WC_FREE -> "nwr[highway=rest_area]$z;nwr[highway=services]$z;nwr[amenity=toilets]$z;"
            What.WC_PAID, What.SERVICE -> "nwr[highway=services]$z;"
            What.REST -> "nwr[highway=rest_area]$z;"
            What.BRAND -> eat; What.FOOD -> eat + "nwr[highway=services]$z;"
            What.MARKET -> "nwr[shop=supermarket][name]$z;"; What.FUEL -> "nwr[amenity=fuel]$z;"; What.CHARGE -> "nwr[amenity=charging_station]$z;"
        }
    }

    /** Karteneinträge in Halte übersetzen: nur passende, jeder Ort einmal. */
    fun parse(t: String, s: Sort): List<Place> {
        class E(val at: P, val g: JSONObject) { fun v(k: String) = g.optString(k) }
        val all = JSONObject(t).optJSONArray("elements").objs().mapNotNull { e -> val c = e.optJSONObject("center") ?: e; if (c.has("lat")) E(P(c.getDouble("lon"), c.getDouble("lat")), e.optJSONObject("tags") ?: JSONObject()) else null }
        val loos = all.filter { it.v("amenity") == "toilets" && it.v("access") !in setOf("private", "customers", "no") }
        fun hof(e: E) = e.v("name").contains("autohof", true)
        val hit = all.filter { e -> val rest = e.v("highway") == "rest_area"; val serv = e.v("highway") == "services"
            when (s.what) {
                What.WC_FREE -> rest && e.v("toilets") != "no" && e.v("fee") != "yes" && (e.v("toilets") == "yes" || loos.any { it.v("fee") != "yes" && Geo.dist(it.at, e.at) < 350 }) || serv && hof(e)
                What.WC_PAID -> serv && !hof(e)
                What.REST -> rest; What.SERVICE -> serv; else -> true } }
        val near = when (s.what) { What.FUEL -> Near.ALL[4]; What.CHARGE -> Near.ALL[0]; else -> null }
        return hit.map { e ->
            val more = LinkedHashMap<String, String>(); e.v("opening_hours").takeIf { it.isNotEmpty() }?.let { more["hours"] = it }; (e.v("phone").ifEmpty { e.v("contact:phone") }).takeIf { it.isNotEmpty() }?.let { more["phone"] = it.substringBefore(';') }
            if (near != null) Near.parse(JSONObject().put("elements", JSONArray(listOf(JSONObject().put("lat", e.at.lat).put("lon", e.at.lon).put("tags", e.g)))).toString(), near).firstOrNull()?.more?.let { m -> for (k in listOf("info", "dkv")) m[k]?.let { more[k] = it } }
            if (e.v("highway") == "services" && hof(e)) more["info"] = "Autohof, WC kann etwas kosten"
            val kind = when { e.v("highway") == "rest_area" -> "Rastplatz"; e.v("highway") == "services" -> if (hof(e)) "Autohof" else "Rasthof"; else -> s.name }
            val n = e.v("name").ifEmpty { e.v("brand").ifEmpty { e.v("operator") } }
            Place(if (n.isEmpty()) kind else if (kind == s.name || n.contains("rast", true) || n.contains("hof", true) || kind == "Autohof") n else "$kind $n", "", e.at, "", more)
        }.filter { Dkv.ok(it, when (s.id) { "dkv" -> 1; "dkvgo" -> 2; else -> 0 }) }.fold(ArrayList<Place>()) { l, p -> if (l.none { Geo.dist(it.at, p.at) < 150 && it.name == p.name }) l += p; l }
    }

    /** Die nächsten [count] Halte ab Meter [m] der Route. Blockiert, nicht im Hauptthread rufen. */
    fun find(s: Sort, r: Route, m: Double, count: Int = 3): List<Halt> {
        var a = m + 300; var out = emptyList<Halt>(); var wide = emptyList<Halt>(); var step = 60000.0; var tries = 0
        while (a < r.length - 200 && out.size < count && tries++ < 3) {
            val b = minOf(a + step, r.length)
            val l = parse(Net.overpass("[out:json][timeout:25];(" + query(s, "(around:${reach(s.what)},${line(r, a, b)})") + ");out tags center 250;"), s)
            val near = l.map { it to r.near(it.at, a, b).first }.filter { it.second > m + 300 }.sortedBy { it.second }
            for (part in near.chunked(12)) { if (out.size >= count) break; val h = measure(r, m, part).filter { it.open?.first != false }; out = out + h.filter { it.extraSeconds <= 300 }; wide = wide + h.filter { it.extraSeconds > 300 && it.extraSeconds <= if (s.beside) 420 else 900 } }
            a = b; step *= 2
        }
        // Erst was fast auf dem Weg liegt; nur wenn das nicht reicht, auch weitere Umwege
        return (out.sortedBy { it.seconds }.take(count).let { it + wide.sortedBy { x -> x.extraSeconds }.take(count - it.size) }).sortedBy { it.seconds }
    }
    private fun line(r: Route, a: Double, b: Double): String { val n = ((b - a) / 700).toInt().coerceIn(1, 170); return (0..n).joinToString(",") { val p = r.at(a + (b - a) * it / n); "%.4f,%.4f".format(Locale.US, p.lat, p.lon) } }

    private const val TABLE = "https://routing.openstreetmap.de/routed-car/table/v1/driving/"
    /** Umweg über das Straßennetz: 4 km vor dem Halt von der Route ab, 4 km danach wieder darauf. */
    fun measure(r: Route, m: Double, l: List<Pair<Place, Double>>): List<Halt> {
        if (l.isEmpty()) return emptyList(); val n = l.size
        val a = l.map { (it.second - 4000).coerceAtLeast(m) }; val z = l.map { (it.second + 4000).coerceAtMost(r.length) }
        val t = try { val pts = a.map { r.at(it) } + l.map { it.first.at } + z.map { r.at(it) }
            val u = TABLE + pts.joinToString(";") { "%.6f,%.6f".format(Locale.US, it.lon, it.lat) } + "?annotations=duration,distance&sources=${(0 until 2 * n).joinToString(";")}&destinations=${(n until 3 * n).joinToString(";")}"
            JSONObject(Net.text(Request.Builder().url(u).build())).takeIf { it.optString("code") == "Ok" } } catch (_: Exception) { null }
        fun v(k: String, i: Int, j: Int) = t?.optJSONArray(k)?.optJSONArray(i)?.optDouble(j) ?: Double.NaN
        return l.mapIndexed { i, (p, at) ->
            fun over(k: String) = v(k, i, i) + v(k, n + i, n + i) - v(k, i, n + i)
            val es = over("durations"); val em = over("distances"); val ok = !es.isNaN() && !em.isNaN(); val off = Geo.dist(p.at, r.at(at))
            val sec = if (ok) r.time(a[i]) - r.time(m) + v("durations", i, i) else r.time(at) - r.time(m) + off / 10; val met = if (ok) a[i] - m + v("distances", i, i) else at - m + off * 1.3
            Halt(p, met, sec, if (ok) em.coerceAtLeast(0.0) else off * 2.6, if (ok) es.coerceAtLeast(0.0) else off * 2.6 / 11, ok, p.more["hours"]?.let { h -> Near.hours(h, LocalDateTime.now().plusSeconds(sec.toLong())) })
        }
    }
    fun ahead(h: Halt) = "in ${Units.time(h.seconds)}, ${Units.dist(h.meters, Drive.imperial)}"
    fun extra(h: Halt) = if (h.extraSeconds < 45) "Kaum Umweg" else (if (h.exact) "Umweg " else "Umweg etwa ") + "${Units.time(h.extraSeconds)}, ${Units.dist(h.extraMeters, Drive.imperial)}"
}
