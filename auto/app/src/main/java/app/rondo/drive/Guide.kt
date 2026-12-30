package app.rondo.drive

import kotlin.math.max
import kotlin.math.min

/** Was gerade gilt: Position auf der Route, nächstes Manöver, Spuren, Schild, Tempolimit. */
data class Fix(val at: P, val bearing: Double, val kmh: Double, val time: Long)
data class Now(
    val m: Double, val at: P, val bearing: Double, val kmh: Double, val off: Boolean, val done: Boolean,
    val next: Maneuver?, val then: Maneuver?, val dist: Double, val left: Double, val seconds: Double,
    val lanes: List<Lane>, val sign: Maneuver?, val limit: Int, val jam: Jam?, val jamIn: Double, val land: String,
)

/** Zielführung ohne Android-Teile, damit sie sich am Rechner prüfen lässt. */
class Guide(val route: Route) {
    private var m = 0.0
    private var away = 0
    private var first = true
    private val said = HashSet<String>()

    fun update(f: Fix): Now {
        val r = route
        val near = if (first) r.near(f.at) else r.near(f.at, max(0.0, m - 60), min(r.length, m + 400 + f.kmh * 8))
        val (pos, d) = if (near.second > 60) r.near(f.at).let { if (it.second < 25) it else near } else near
        val wrongWay = f.kmh > 12 && kotlin.math.abs(Geo.turn(r.bearing(pos), f.bearing)) > 110
        if (d > 45 || wrongWay) away++ else { away = 0; m = pos; first = false }
        val next = r.moves.firstOrNull { it.at > m + 2 && it.kind != Kind.DEPART } ?: r.moves.lastOrNull()
        val i = r.moves.indexOf(next); val then = r.moves.getOrNull(i + 1)?.takeIf { it.kind != Kind.DEPART }
        val dist = max(0.0, (next?.at ?: r.length) - m)
        val fast = f.kmh > 85 || next?.motorway == true
        val ln = r.lanes.firstOrNull { m >= it.from - (if (fast) 600 else 150) && m < it.to }?.list ?: emptyList()
        val sign = next?.takeIf { (it.toward.isNotBlank() || it.exit.isNotBlank()) && dist < (if (fast) 1800 else 400) }
        val jam = r.jams.firstOrNull { it.to > m && (it.delay >= 60 || it.level >= 2) && it.from - m < 15000 }
        return Now(m, if (away == 0) r.at(m) else f.at, if (away == 0) r.bearing(m) else f.bearing, f.kmh, away >= 4, r.length - m < 25, next, then, dist,
            r.length - m, max(0.0, r.seconds - r.time(m)), ln, sign, r.limits.firstOrNull { m >= it.from && m < it.to }?.kmh ?: 0, jam, if (jam == null) 0.0 else max(0.0, jam.from - m),
            r.countries.firstOrNull { m >= it.from && m < it.to }?.code ?: "")
    }

    /** Fällige Ansage oder null. Jede Ansage kommt nur einmal. */
    fun say(n: Now, imp: Boolean): String? {
        val x = n.next ?: return null; val id = "${x.at.toInt()}"
        val v = max(n.kmh, 20.0) / 3.6
        val steps = if (n.kmh > 85) listOf(2000.0, 1000.0, 400.0) else if (n.kmh > 55) listOf(1000.0, 400.0) else listOf(400.0, 150.0)
        val nowAt = max(25.0, v * 4.5)
        if (n.dist <= nowAt) {
            for (s in listOf(2000.0, 1000.0, 400.0, 150.0)) said += "$id/$s"
            if (!said.add("$id/jetzt")) return null
            val after = n.then?.takeIf { it.at - x.at < 180 && it.kind !in Routing.ARR }
            return Speech.now(x, n.lanes) + if (after != null) ", danach ${Speech.act(after, false)}" else ""
        }
        if ("$id/jetzt" in said) return null
        for (s in steps.reversed()) if (n.dist <= s && n.dist > s * .55) {
            if (!said.add("$id/$s")) return null
            steps.filter { it > s }.forEach { said += "$id/$it" }
            return "In ${Speech.dist(n.dist, imp)} ${Speech.act(x, true)}${Speech.lanes(n.lanes)}"
        }
        return null
    }
}

object Speech {
    fun dist(m: Double, imp: Boolean): String {
        if (imp) { val mi = m / 1609.344; return if (mi < 0.2) "${(Math.round(m * 3.28084 / 100) * 100).coerceAtLeast(100)} Fuß" else if (mi < 0.4) "einer Viertelmeile" else if (mi < 0.75) "einer halben Meile" else if (mi < 1.5) "einer Meile" else "${Math.round(mi)} Meilen" }
        return when { m < 950 -> "${(Math.round(m / 50) * 50).coerceAtLeast(50)} Metern"; m < 1500 -> "einem Kilometer"; else -> "${Math.round(m / 1000)} Kilometern" }
    }
    private val nth = listOf("", "erste", "zweite", "dritte", "vierte", "fünfte", "sechste", "siebte", "achte")
    fun ref(s: String) = s.replace(Regex("^([A-Z]+) ?(\\d+)"), "$1 $2")
    private fun to(x: Maneuver) = if (x.toward.isNotBlank()) " Richtung " + x.toward.split(",", "/", ";").map { it.trim() }.filter { it.isNotEmpty() }.take(2).joinToString(" und ") else ""
    private fun on(x: Maneuver) = when { x.toward.isNotBlank() && (x.motorway || x.exit.isNotBlank()) -> to(x); x.refs.isNotEmpty() && x.motorway -> " auf die ${ref(x.refs[0])}"; x.road.isNotBlank() -> ", ${x.road}"; x.refs.isNotEmpty() -> " auf die ${ref(x.refs[0])}"; else -> to(x) }

    fun act(x: Maneuver, long: Boolean): String {
        val o = if (long) on(x) else ""
        return when (x.kind) {
            Kind.DEPART -> "losfahren"; Kind.STRAIGHT -> "geradeaus fahren$o"
            Kind.SLIGHT_R -> "halb rechts abbiegen$o"; Kind.RIGHT -> "rechts abbiegen$o"; Kind.SHARP_R -> "scharf rechts abbiegen$o"
            Kind.SLIGHT_L -> "halb links abbiegen$o"; Kind.LEFT -> "links abbiegen$o"; Kind.SHARP_L -> "scharf links abbiegen$o"
            Kind.UTURN -> "bitte wenden"; Kind.KEEP_R -> "rechts halten$o"; Kind.KEEP_L -> "links halten$o"
            Kind.EXIT_R, Kind.EXIT_L -> (if (x.exit.isNotBlank()) "die Ausfahrt ${x.exit}" else if (x.kind == Kind.EXIT_L) "die Ausfahrt links" else "die Ausfahrt") + (if (long) to(x) else "") + " nehmen"
            Kind.MERGE -> "auffahren$o"
            Kind.ROUNDABOUT -> if (x.ring > 0) "im Kreisverkehr die ${nth.getOrElse(x.ring) { "${x.ring}." }} Ausfahrt nehmen" else "in den Kreisverkehr fahren"
            Kind.FERRY -> "auf die Fähre fahren"; Kind.ARRIVE -> "ist das Ziel erreicht"; Kind.ARRIVE_R -> "liegt das Ziel rechts"; Kind.ARRIVE_L -> "liegt das Ziel links"; Kind.STOP -> "kommt der Zwischenstopp"
        }
    }
    fun now(x: Maneuver, l: List<Lane>) = when (x.kind) {
        Kind.ARRIVE -> "Du hast dein Ziel erreicht"; Kind.ARRIVE_R -> "Dein Ziel liegt rechts"; Kind.ARRIVE_L -> "Dein Ziel liegt links"; Kind.UTURN -> "Bitte wenden"; Kind.STOP -> "Zwischenstopp erreicht"
        else -> "Jetzt " + act(x, true)
    }
    fun lanes(l: List<Lane>): String {
        val g = l.indices.filter { l[it].follow != null }; if (l.size < 2 || g.isEmpty() || g.size == l.size || g.last() - g.first() + 1 != g.size) return ""
        val n = when (g.size) { 1 -> "e"; 2 -> "en zwei"; 3 -> "en drei"; else -> "en" }; val s = if (g.size == 1) "Spur" else "Spuren"
        return when {
            g.first() == 0 -> ". Nutze die link$n $s".replace("linken zwei", "beiden linken").replace("linken drei", "drei linken")
            g.last() == l.size - 1 -> ". Nutze die recht$n $s".replace("rechten zwei", "beiden rechten").replace("rechten drei", "drei rechten")
            else -> if (g.size == 1) ". Nutze die mittlere Spur" else ". Nutze die mittleren Spuren"
        }
    }
    /** Kurztext für die Abbiegekarte. */
    fun cue(x: Maneuver): String = when {
        x.kind in Routing.ARR -> "Ziel"
        x.kind == Kind.STOP -> "Zwischenstopp"
        x.kind == Kind.EXIT_R || x.kind == Kind.EXIT_L -> listOf(if (x.exit.isNotBlank()) "Ausfahrt ${x.exit}" else "Ausfahrt", x.toward.ifBlank { x.road }).filter { it.isNotBlank() }.joinToString(", ")
        x.toward.isNotBlank() && x.motorway -> x.toward
        x.road.isNotBlank() -> x.road
        x.refs.isNotEmpty() -> x.refs.joinToString(", ")
        x.toward.isNotBlank() -> x.toward
        else -> act(x, false).replaceFirstChar { it.uppercase() }
    }
}
