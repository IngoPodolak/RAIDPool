package app.rondo.drive

import org.json.JSONObject
import java.time.LocalDateTime
import java.util.Locale

/** Orte in der Nähe oder entlang der Route aus OpenStreetMap, mit Öffnungszeiten, soweit eingetragen. */
object Near {
    class Sort(val name: String, val icon: Int, val color: Int, val tags: List<String>)
    val ALL = listOf(
        Sort("Laden", R.drawable.ic_charge, 0xFF2FAE66.toInt(), listOf("[amenity=charging_station]")),
        Sort("Parken", R.drawable.ic_parking, 0xFF1F6BFF.toInt(), listOf("[amenity=parking][access!~\"private|customers|no\"]")),
        Sort("Essen", R.drawable.ic_food, 0xFFE08A2C.toInt(), listOf("[amenity~\"^(restaurant|fast_food)$\"][name]")),
        Sort("Einkaufen", R.drawable.ic_cart, 0xFF8C6BF0.toInt(), listOf("[shop~\"^(supermarket|chemist|bakery)$\"][name]")),
        Sort("Tanken", R.drawable.ic_fuel, 0xFFE5473F.toInt(), listOf("[amenity=fuel]")),
        Sort("Kaffee", R.drawable.ic_coffee, 0xFF9A6A43.toInt(), listOf("[amenity=cafe][name]")),
    )
    fun color(icon: Int) = ALL.firstOrNull { it.icon == icon }?.color ?: (Stops.WC + Stops.FOOD + Stops.MARKET).firstOrNull { it.icon == icon }?.color ?: 0xFF5D6875.toInt()

    /** Unterwegs entlang der nächsten 60 km der Route, sonst im Umkreis. */
    fun find(s: Sort, at: P, r: Route?, m: Double): List<Place> {
        fun n(v: Double) = "%.5f".format(Locale.US, v)
        val far = if (s.name in setOf("Laden", "Tanken")) 8000 else 3000
        val zone = if (r == null) "(around:$far,${n(at.lat)},${n(at.lon)})" else { val end = minOf(r.length, m + 60000); val k = ((end - m) / 1500).toInt().coerceIn(2, 40); "(around:1200," + (0..k).joinToString(",") { val p = r.at(m + (end - m) * it / k); "${n(p.lat)},${n(p.lon)}" } + ")" }
        val q = "[out:json][timeout:20];(" + s.tags.joinToString("") { "nwr$it$zone;" } + ");out tags center 60;"
        return parse(Net.overpass(q), s).sortedBy { if (r == null) Geo.dist(at, it.at) else r.near(it.at, m).first }.take(25)
    }
    class Around(val more: Map<String, String>, val park: Place?, val charge: Place?)
    /** Zu einem Ziel: Öffnungszeiten und Telefon, dazu Parkplatz und Ladesäule in Laufweite. */
    fun around(p: Place): Around {
        val z = "%.5f,%.5f".format(Locale.US, p.at.lat, p.at.lon)
        val q = "[out:json][timeout:20];(nwr[name](around:45,$z);" + ALL[1].tags[0].let { "nwr$it(around:600,$z);" } + "nwr[amenity=charging_station](around:600,$z););out tags center 120;"
        val t = Net.overpass(q); val all = JSONObject(t).optJSONArray("elements").objs()
        fun some(s: Sort, f: (JSONObject) -> Boolean) = parse(JSONObject().put("elements", org.json.JSONArray(all.filter { f(it.optJSONObject("tags") ?: JSONObject()) })).toString(), s).sortedBy { Geo.dist(p.at, it.at) }
        val self = some(ALL[2]) { it.optString("name").equals(p.name, true) }.firstOrNull()
        return Around(self?.more ?: emptyMap(), some(ALL[1]) { it.optString("amenity") == "parking" }.firstOrNull(), some(ALL[0]) { it.optString("amenity") == "charging_station" }.firstOrNull())
    }
    fun parse(t: String, s: Sort) = JSONObject(t).optJSONArray("elements").objs().mapNotNull { e ->
        val g = e.optJSONObject("tags") ?: JSONObject(); val c = e.optJSONObject("center") ?: e; if (!c.has("lat")) return@mapNotNull null
        fun v(vararg k: String) = k.firstNotNullOfOrNull { g.optString(it).takeIf { x -> x.isNotBlank() } }
        val street = listOfNotNull(v("addr:street"), v("addr:housenumber")).joinToString(" "); val more = LinkedHashMap<String, String>()
        v("opening_hours")?.let { more["hours"] = it }; v("phone", "contact:phone")?.let { more["phone"] = it.substringBefore(';') }; v("website", "contact:website")?.let { more["web"] = it }
        val kw = g.keys().asSequence().filter { it.endsWith(":output") || it == "charging_station:output" }.mapNotNull { Regex("(\\d+(?:[.,]\\d+)?) ?kW").find(g.optString(it))?.groupValues?.get(1)?.replace(',', '.')?.toDoubleOrNull() }.maxOrNull()
        val info = when (s.name) { "Laden" -> listOfNotNull(kw?.let { "${Math.round(it)} kW" }, v("capacity")?.let { "$it Plätze" }).joinToString(", "); "Parken" -> listOfNotNull(when (v("fee")) { "no" -> "kostenlos"; "yes" -> "kostenpflichtig"; else -> null }, v("capacity")?.let { "$it Plätze" }).joinToString(", "); else -> "" }
        val dkv = if (s.name == "Tanken") Dkv.of(g) else null; if (dkv != null) more["dkv"] = dkv
        if (info.isNotEmpty()) more["info"] = info else if (dkv != null) more["info"] = Dkv.say(dkv)
        Place(v("name", "brand", "operator") ?: when (s.name) { "Laden" -> "Ladesäule"; "Parken" -> "Parkplatz"; else -> s.name }, street, P(c.getDouble("lon"), c.getDouble("lat")), "", more)
    }

    private val DAYS = listOf("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")
    /** Öffnungszeiten im OSM-Format für die üblichen Fälle: offen? und bis wann bzw. ab wann. Unklares ergibt null. */
    fun hours(h: String, now: LocalDateTime = LocalDateTime.now()): Pair<Boolean, String>? {
        if (h.trim() == "24/7") return true to "Immer offen"
        val day = arrayOfNulls<List<Pair<Int, Int>>>(7)
        for (r in h.split(";").map { it.trim() }.filter { it.isNotEmpty() }) {
            val m = Regex("^((?:(?:Mo|Tu|We|Th|Fr|Sa|Su|PH)(?:-(?:Mo|Tu|We|Th|Fr|Sa|Su))?,? ?)*)(.*)$").find(r) ?: return null; val rest = m.groupValues[2].trim()
            val days = if (m.groupValues[1].isBlank()) (0..6).toList() else m.groupValues[1].split(",").map { it.trim() }.filter { it.isNotEmpty() && it != "PH" }.flatMap { d -> val a = DAYS.indexOf(d.substringBefore('-')); val b = DAYS.indexOf(d.substringAfter('-')); if (a < 0 || b < 0) return null; if (b >= a) (a..b).toList() else (a..6) + (0..b) }
            val times = if (rest == "off" || rest == "closed") emptyList() else rest.split(",").map { t -> val x = Regex("^ ?(\\d\\d?):(\\d\\d)-(\\d\\d?):(\\d\\d)$").find(t) ?: return null; val v = x.groupValues.drop(1).map { it.toInt() }; val a = v[0] * 60 + v[1]; var b = v[2] * 60 + v[3]; if (b <= a) b += 1440; a to b }
            days.forEach { day[it] = times }
        }
        val d = now.dayOfWeek.value - 1; val t = now.hour * 60 + now.minute; fun s(m: Int) = "%02d:%02d".format(m / 60 % 24, m % 60)
        (day[(d + 6) % 7] ?: emptyList()).firstOrNull { t + 1440 < it.second }?.let { return true to "Offen bis ${s(it.second)}" }
        val l = day[d] ?: emptyList(); l.firstOrNull { t >= it.first && t < it.second }?.let { return true to "Offen bis ${s(it.second)}" }
        l.firstOrNull { it.first > t }?.let { return false to "Öffnet um ${s(it.first)}" }
        return false to "Geschlossen"
    }
}
