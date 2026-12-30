package app.rondo.drive.car

import android.graphics.Bitmap
import androidx.annotation.DrawableRes
import androidx.car.app.CarContext
import androidx.car.app.model.Action
import androidx.car.app.model.CarColor
import androidx.car.app.model.CarIcon
import androidx.car.app.model.DateTimeWithZone
import androidx.car.app.model.Distance
import androidx.car.app.navigation.model.Destination
import androidx.car.app.navigation.model.LaneDirection
import androidx.car.app.navigation.model.Maneuver as CarMove
import androidx.car.app.navigation.model.RoutingInfo
import androidx.car.app.navigation.model.Step
import androidx.car.app.navigation.model.TravelEstimate
import androidx.car.app.navigation.model.Trip
import androidx.core.graphics.drawable.IconCompat
import app.rondo.drive.*
import java.util.TimeZone

/** Übersetzt unseren Zustand in die Bausteine von Android Auto. */
object Cards {
    fun icon(c: CarContext, @DrawableRes id: Int, tint: CarColor? = null): CarIcon = CarIcon.Builder(IconCompat.createWithResource(c, id)).apply { if (tint != null) setTint(tint) }.build()
    fun icon(b: Bitmap): CarIcon = CarIcon.Builder(IconCompat.createWithBitmap(b)).build()
    fun act(c: CarContext, @DrawableRes id: Int, f: () -> Unit): Action = Action.Builder().setIcon(icon(c, id)).setOnClickListener { f() }.build()
    fun act(t: String, f: () -> Unit): Action = Action.Builder().setTitle(t).setOnClickListener { f() }.build()

    fun dist(m0: Double, imp: Boolean): Distance { val m = m0.coerceAtLeast(0.0)
        return if (imp) { val mi = m / 1609.344; if (mi < 0.19) Distance.create((Math.round(m * 3.28084 / 50) * 50).toDouble(), Distance.UNIT_FEET) else if (mi < 10) Distance.create(mi, Distance.UNIT_MILES_P1) else Distance.create(mi, Distance.UNIT_MILES) }
        else if (m < 1000) Distance.create((if (m < 300) Math.round(m / 10) * 10 else Math.round(m / 50) * 50).toDouble(), Distance.UNIT_METERS) else if (m < 9950) Distance.create(m / 1000, Distance.UNIT_KILOMETERS_P1) else Distance.create(m / 1000, Distance.UNIT_KILOMETERS) }

    fun shape(d: Dir) = when (d) { Dir.UTURN_L -> LaneDirection.SHAPE_U_TURN_LEFT; Dir.SHARP_L -> LaneDirection.SHAPE_SHARP_LEFT; Dir.LEFT -> LaneDirection.SHAPE_NORMAL_LEFT; Dir.SLIGHT_L -> LaneDirection.SHAPE_SLIGHT_LEFT; Dir.STRAIGHT -> LaneDirection.SHAPE_STRAIGHT
        Dir.SLIGHT_R -> LaneDirection.SHAPE_SLIGHT_RIGHT; Dir.RIGHT -> LaneDirection.SHAPE_NORMAL_RIGHT; Dir.SHARP_R -> LaneDirection.SHAPE_SHARP_RIGHT; Dir.UTURN_R -> LaneDirection.SHAPE_U_TURN_RIGHT }
    fun type(x: Maneuver) = when (x.kind) {
        Kind.DEPART -> CarMove.TYPE_DEPART; Kind.STRAIGHT -> CarMove.TYPE_STRAIGHT; Kind.SLIGHT_R -> CarMove.TYPE_TURN_SLIGHT_RIGHT; Kind.RIGHT -> CarMove.TYPE_TURN_NORMAL_RIGHT; Kind.SHARP_R -> CarMove.TYPE_TURN_SHARP_RIGHT
        Kind.UTURN -> CarMove.TYPE_U_TURN_LEFT; Kind.SHARP_L -> CarMove.TYPE_TURN_SHARP_LEFT; Kind.LEFT -> CarMove.TYPE_TURN_NORMAL_LEFT; Kind.SLIGHT_L -> CarMove.TYPE_TURN_SLIGHT_LEFT; Kind.KEEP_R -> CarMove.TYPE_KEEP_RIGHT; Kind.KEEP_L -> CarMove.TYPE_KEEP_LEFT
        Kind.EXIT_R -> CarMove.TYPE_OFF_RAMP_NORMAL_RIGHT; Kind.EXIT_L -> CarMove.TYPE_OFF_RAMP_NORMAL_LEFT; Kind.MERGE -> CarMove.TYPE_MERGE_SIDE_UNSPECIFIED; Kind.ROUNDABOUT -> if (x.ring > 0) CarMove.TYPE_ROUNDABOUT_ENTER_AND_EXIT_CCW else CarMove.TYPE_ROUNDABOUT_ENTER_CCW
        Kind.FERRY -> CarMove.TYPE_FERRY_BOAT; Kind.ARRIVE -> CarMove.TYPE_DESTINATION; Kind.ARRIVE_R -> CarMove.TYPE_DESTINATION_RIGHT; Kind.ARRIVE_L -> CarMove.TYPE_DESTINATION_LEFT; Kind.STOP -> CarMove.TYPE_DESTINATION }

    fun step(x: Maneuver, lanes: List<Lane> = emptyList()): Step {
        val m = CarMove.Builder(type(x)).setIcon(icon(Art.move(x))); if (type(x) == CarMove.TYPE_ROUNDABOUT_ENTER_AND_EXIT_CCW) m.setRoundaboutExitNumber(x.ring)
        val s = Step.Builder(Speech.cue(x)).setManeuver(m.build()); if (x.road.isNotBlank()) s.setRoad(x.road)
        if (lanes.isNotEmpty()) { for (l in lanes) { val b = androidx.car.app.navigation.model.Lane.Builder(); l.dirs.filter { it != l.follow }.forEach { b.addDirection(LaneDirection.create(shape(it), false)) }; l.follow?.let { b.addDirection(LaneDirection.create(shape(it), true)) }; s.addLane(b.build()) }; s.setLanesImage(icon(Art.lanes(lanes))) }
        return s.build()
    }
    fun routing(n: Now, dark: Boolean): RoutingInfo { val x = n.next!!; val b = RoutingInfo.Builder().setCurrentStep(step(x, n.lanes), dist(n.dist, Drive.imperial))
        val big = n.sign != null && (n.lanes.size > 1 || x.motorway) && n.dist < 900
        if (big) b.setJunctionImage(junction(x, n.lanes, dark)) else n.then?.let { b.setNextStep(step(it)) }
        return b.build() }
    private var jKey = ""; private var jPic: CarIcon? = null
    private fun junction(x: Maneuver, l: List<Lane>, dark: Boolean): CarIcon { val k = "${x.at}$l$dark${Drive.land}"; if (k != jKey || jPic == null) { jKey = k; jPic = icon(Art.junction(x, l, Drive.land, 500, 250, dark)) }; return jPic!! }

    fun eta(m: Double, s: Double): TravelEstimate = TravelEstimate.Builder(dist(m, Drive.imperial), DateTimeWithZone.create(System.currentTimeMillis() + (s * 1000).toLong(), TimeZone.getDefault())).setRemainingTimeSeconds(s.toLong().coerceAtLeast(0)).build()
    fun trip(n: Now): Trip { val b = Trip.Builder(); n.next?.let { b.addStep(step(it, n.lanes), eta(n.dist, (n.seconds * n.dist / n.left.coerceAtLeast(1.0)).coerceAtMost(n.seconds))) }
        return b.addDestination(Destination.Builder().setName(Drive.target?.name?.ifBlank { "Ziel" } ?: "Ziel").build(), eta(n.left, n.seconds)).build() }
}
