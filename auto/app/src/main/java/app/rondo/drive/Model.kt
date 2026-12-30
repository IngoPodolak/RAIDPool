package app.rondo.drive

import kotlin.math.abs
import kotlin.math.asin
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sqrt

data class P(val lon: Double, val lat: Double)
data class Place(val name: String, val sub: String, val at: P, val country: String = "", val more: Map<String, String> = emptyMap())

object Geo {
    fun dist(a: P, b: P): Double {
        val p = Math.toRadians(a.lat); val q = Math.toRadians(b.lat)
        val h = sin((q - p) / 2).pow(2) + cos(p) * cos(q) * sin(Math.toRadians(b.lon - a.lon) / 2).pow(2)
        return 12742000 * asin(min(1.0, sqrt(h)))
    }
    fun bearing(a: P, b: P): Double {
        val x = (b.lon - a.lon) * cos(Math.toRadians((a.lat + b.lat) / 2)); val y = b.lat - a.lat
        return (Math.toDegrees(atan2(x, y)) + 360) % 360
    }
    fun turn(from: Double, to: Double) = ((to - from + 540) % 360) - 180
    fun move(a: P, bearing: Double, m: Double): P {
        val b = Math.toRadians(bearing)
        return P(a.lon + m * sin(b) / (111320 * cos(Math.toRadians(a.lat))), a.lat + m * cos(b) / 111320)
    }
    /** Lotpunkt von p auf die Strecke a–b: Anteil 0…1 und Abstand in Metern. */
    fun foot(p: P, a: P, b: P): Pair<Double, Double> {
        val k = cos(Math.toRadians(p.lat)) * 111320
        val ax = (a.lon - p.lon) * k; val ay = (a.lat - p.lat) * 111320
        val bx = (b.lon - p.lon) * k; val by = (b.lat - p.lat) * 111320
        val dx = bx - ax; val dy = by - ay; val l = dx * dx + dy * dy
        val t = if (l == 0.0) 0.0 else (-(ax * dx + ay * dy) / l).coerceIn(0.0, 1.0)
        return t to hypot(ax + t * dx, ay + t * dy)
    }
}

enum class Kind { DEPART, STRAIGHT, SLIGHT_R, RIGHT, SHARP_R, UTURN, SHARP_L, LEFT, SLIGHT_L, KEEP_R, KEEP_L, EXIT_R, EXIT_L, MERGE, ROUNDABOUT, FERRY, ARRIVE, ARRIVE_R, ARRIVE_L, STOP }

/** Pfeilrichtungen auf der Fahrbahn. */
enum class Dir { UTURN_L, SHARP_L, LEFT, SLIGHT_L, STRAIGHT, SLIGHT_R, RIGHT, SHARP_R, UTURN_R }

/** Eine Spur: aufgemalte Pfeile und – wenn man sie benutzen soll – die Richtung, der man folgt. */
data class Lane(val dirs: List<Dir>, val follow: Dir?)

data class Maneuver(
    val at: Double,               // Meter ab Start
    val time: Double,             // Sekunden ab Start
    val kind: Kind,
    val road: String = "",        // Straße danach
    val refs: List<String> = emptyList(),   // Nummern, z. B. A 5
    val toward: String = "",      // Ziele auf dem Schild
    val exit: String = "",        // Nummer der Ausfahrt
    val ring: Int = 0,            // Ausfahrt im Kreisverkehr
    val angle: Double = 0.0,
    val motorway: Boolean = false,
)

data class Lanes(val from: Double, val to: Double, val list: List<Lane>)
data class Limit(val from: Double, val to: Double, val kmh: Int)
data class Jam(val from: Double, val to: Double, val delay: Int, val level: Int, val cat: String)
data class Stretch(val from: Double, val to: Double, val code: String)

class Route(
    val pts: List<P>, val seconds: Double, val delay: Int, val moves: List<Maneuver>,
    var lanes: List<Lanes> = emptyList(), var limits: List<Limit> = emptyList(), var jams: List<Jam> = emptyList(),
    var countries: List<Stretch> = emptyList(), val source: String = "",
) {
    /** Fahrzeit des anderen Anbieters für dieselbe Strecke. */
    var rival: Pair<String, Double>? = null
    /** Kommt die Fahrzeit mit Verkehr, und sind Staus stellengenau bekannt? */
    val live get() = source == "TomTom" || source == "Google"
    var mapped = source == "TomTom"
    val cum = DoubleArray(pts.size).also { for (i in 1 until pts.size) it[i] = it[i - 1] + Geo.dist(pts[i - 1], pts[i]) }
    val length get() = cum.last()

    fun seg(m: Double): Int {
        var i = cum.binarySearch(m); if (i < 0) i = -i - 2
        return i.coerceIn(0, maxOf(0, pts.size - 2))
    }
    fun at(m: Double): P {
        if (pts.size < 2) return pts[0]
        val i = seg(m); val l = cum[i + 1] - cum[i]; val t = if (l == 0.0) 0.0 else ((m - cum[i]) / l).coerceIn(0.0, 1.0)
        return P(pts[i].lon + (pts[i + 1].lon - pts[i].lon) * t, pts[i].lat + (pts[i + 1].lat - pts[i].lat) * t)
    }
    fun bearing(m: Double) = Geo.bearing(at((m - 6).coerceAtLeast(0.0)), at((m + 12).coerceAtMost(length)))

    /** Fahrzeit ab Start; zwischen den Manövern gleichmäßig verteilt. */
    fun time(m: Double): Double {
        var a = 0.0; var ta = 0.0
        for (x in moves) { if (x.at >= m) return if (x.at - a < 1) x.time else ta + (x.time - ta) * (m - a) / (x.at - a); if (x.at > a) { a = x.at; ta = x.time } }
        return if (length - a < 1) seconds else ta + (seconds - ta) * (m - a) / (length - a)
    }
    fun part(a: Double, b: Double): List<P> {
        val i = seg(a); val j = seg(b)
        return listOf(at(a)) + (if (j > i) pts.subList(i + 1, j + 1) else emptyList()) + at(b)
    }
    /** Nächster Punkt der Route: Meter ab Start und Abstand. */
    fun near(p: P, from: Double = 0.0, to: Double = length): Pair<Double, Double> {
        var best = 0.0 to Double.MAX_VALUE
        for (i in seg(from)..seg(to)) { if (i + 1 >= pts.size) break
            val (t, d) = Geo.foot(p, pts[i], pts[i + 1]); val m = cum[i] + t * (cum[i + 1] - cum[i])
            if (d < best.second && m >= from - 1 && m <= to + 1) best = m to d }
        return best
    }
}

object Units {
    private val miles = setOf("US", "GB", "LR", "MM")
    fun imperial(code: String) = code.uppercase() in miles
    fun speed(kmh: Double, imp: Boolean) = Math.round(if (imp) kmh / 1.609344 else kmh).toInt()
    fun dist(m: Double, imp: Boolean): String {
        if (imp) { val mi = m / 1609.344; return if (mi < 0.19) "${(Math.round(m * 3.28084 / 50) * 50).coerceAtLeast(50)} ft" else if (mi < 10) "%.1f mi".format(java.util.Locale.GERMANY, mi) else "${Math.round(mi)} mi" }
        return when { m < 300 -> "${(Math.round(m / 10) * 10).coerceAtLeast(10)} m"; m < 1000 -> "${Math.round(m / 50) * 50} m"; m < 9950 -> "%.1f km".format(java.util.Locale.GERMANY, m / 1000); else -> "${Math.round(m / 1000)} km" }
    }
    fun time(s: Double): String { val m = Math.round(s / 60).toInt(); return if (m < 60) "$m min" else "${m / 60} h ${m % 60} min" }
}

fun near(a: Double, b: Double, eps: Double) = abs(a - b) <= eps
