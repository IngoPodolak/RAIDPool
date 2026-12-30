package app.rondo.drive

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Rect
import android.os.Looper
import android.view.View
import androidx.car.app.Screen
import androidx.car.app.navigation.model.NavigationTemplate
import androidx.car.app.navigation.model.RoutingInfo
import androidx.car.app.testing.TestCarContext
import androidx.test.core.app.ApplicationProvider
import app.rondo.drive.car.*
import org.junit.After
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File

/** Alle Autoseiten aufbauen (die Bausteine prüfen ihre Regeln selbst) und die gezeichneten Bilder ablegen. */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [34], qualifiers = "w400dp-h800dp-xhdpi")
class ScreenTest {
    private val car = TestCarContext.createCarContext(ApplicationProvider.getApplicationContext())
    private val a = P(5.10, 52.08); private val b = Geo.move(a, 90.0, 3000.0); private val c = Geo.move(b, 40.0, 5000.0)
    private val exit = Maneuver(3000.0, 120.0, Kind.EXIT_R, "", listOf("A67", "B44"), "Nordhafen, Waldau", "12", motorway = true)
    private val four = listOf(Lane(listOf(Dir.STRAIGHT), null), Lane(listOf(Dir.STRAIGHT), null), Lane(listOf(Dir.STRAIGHT, Dir.SLIGHT_R), Dir.SLIGHT_R), Lane(listOf(Dir.SLIGHT_R), Dir.SLIGHT_R))
    private fun route() = Route(listOf(a, b, c), 600.0, 120, listOf(Maneuver(0.0, 0.0, Kind.DEPART), exit, Maneuver(5000.0, 300.0, Kind.ROUNDABOUT, "Ringweg", ring = 3), Maneuver(8000.0, 600.0, Kind.ARRIVE_R)), listOf(Lanes(2300.0, 3000.0, four)), listOf(Limit(0.0, 3000.0, 100), Limit(3000.0, 8000.0, 80)), listOf(Jam(3600.0, 4300.0, 360, 3, "JAM")), listOf(Stretch(0.0, 8000.0, "NL")))
    private val out = File("build/preview").apply { mkdirs() }
    private fun save(n: String, b: Bitmap) = File(out, "$n.png").outputStream().use { b.compress(Bitmap.CompressFormat.PNG, 100, it) }
    @After fun ende() { Drive.stop(); shadowOf(Looper.getMainLooper()).idle() }

    @Test fun alleSeiten() {
        fun ok(s: Screen) = s.onGetTemplate()
        ok(MainScreen(car, null)); ok(GoalScreen(car)); ok(FindScreen(car)); ok(PeopleScreen(car)); ok(HouseScreen(car)); ok(ChargeScreen(car)); ok(AskScreen(car, "Garage: öffnen?") { }); ok(RouteScreen(car)); ok(StopScreen(car)); ok(StopScreen(car, true)); ok(StopScreen(car, fuel = true)); ok(HaltScreen(car, Stops.MARKET))
        Store.setPlaces("fav", listOf(Place("Büro", "Beispielweg 1", b))); ok(GoalScreen(car))
    }
    @Test fun fahrt() {
        Store.voice = false; Drive.demo(route(), Place("Nordhafen", "", c), Fix(Geo.move(a, 90.0, 2500.0), 90.0, 96.0, 1), "NL")
        val t = MainScreen(car, null).onGetTemplate() as NavigationTemplate; val r = t.navigationInfo as RoutingInfo
        assertEquals(4, r.currentStep!!.lanes.size); assertNotNull(r.junctionImage); Cards.trip(Drive.now!!)
        for (k in Kind.values()) Cards.step(Maneuver(1.0, 1.0, k, "Weg", ring = 2), four)
        Drive.roads.put(a, listOf(Cam(1, Geo.move(a, 90.0, 2900.0), 100, null)))
        for ((n, w, h, phone) in listOf(Four("hud-handy", 800, 1400, true), Four("hud-auto", 1200, 640, false))) for (cam in listOf(false, true)) {
            if (cam) Drive.step(Fix(Geo.move(a, 90.0, 2520.0), 90.0, 104.0, 60000)) else Drive.roads.put(a, emptyList())
            if (cam) { Drive.roads.put(a, listOf(Cam(1, Geo.move(a, 90.0, 2900.0), 100, null))); Drive.step(Fix(Geo.move(a, 90.0, 2520.0), 90.0, 104.0, 60000)); assertNotNull(Drive.cam) } else Drive.step(Fix(Geo.move(a, 90.0, 2500.0), 90.0, 96.0, 1))
            val v = Hud(car, phone); v.area = Rect(0, 0, w, h); v.measure(View.MeasureSpec.makeMeasureSpec(w, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(h, View.MeasureSpec.EXACTLY)); v.layout(0, 0, w, h)
            val b = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888); b.eraseColor(0xFF2A3444.toInt()); v.draw(Canvas(b)); save(n + if (cam) "-blitzer" else "", b)
        }
    }
    private data class Four(val n: String, val w: Int, val h: Int, val phone: Boolean)
    @Test fun startKachel() {
        Store.voice = false; val a = P(5.10, 52.08); val to = Geo.move(a, 70.0, 9000.0)
        val r = Route(listOf(a, Geo.move(a, 70.0, 4000.0), to), 760.0, 180, listOf(Maneuver(0.0, 0.0, Kind.DEPART), Maneuver(9000.0, 760.0, Kind.ARRIVE)), source = "Google").also { it.rival = "TomTom" to 820.0 }
        Drive.place(Fix(a, 70.0, 0.0, System.currentTimeMillis()), Place("Zuhause", "", to) to r)
        val v = Hud(car, false); v.area = Rect(0, 0, 1200, 640); v.measure(View.MeasureSpec.makeMeasureSpec(1200, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(640, View.MeasureSpec.EXACTLY)); v.layout(0, 0, 1200, 640)
        val b = Bitmap.createBitmap(1200, 640, Bitmap.Config.ARGB_8888); b.eraseColor(0xFF2A3444.toInt()); v.draw(Canvas(b)); save("hud-auto-start", b); Drive.stop()
    }
    @Test fun bilder() {
        val s = 128; val all = Bitmap.createBitmap(s * 7, s * 4, Bitmap.Config.ARGB_8888); all.eraseColor(0xFF1D5FD0.toInt()); val g = Canvas(all)
        (Kind.values().map { Maneuver(0.0, 0.0, it, ring = 0) } + (1..4).map { Maneuver(0.0, 0.0, Kind.ROUNDABOUT, ring = it) } + listOf(Maneuver(0.0, 0.0, Kind.ROUNDABOUT, ring = 2, angle = 5.0), Maneuver(0.0, 0.0, Kind.ROUNDABOUT, ring = 3, angle = -85.0))).forEachIndexed { i, m -> g.drawBitmap(Art.move(m, s), (i % 7 * s).toFloat(), (i / 7 * s).toFloat(), null) }
        save("pfeile", all); save("kreuzung-rechts", Art.junction(exit, four, "DE")); save("kreuzung-links-tag", Art.junction(exit.copy(kind = Kind.KEEP_L, exit = "", refs = listOf("A5")), listOf(Lane(listOf(Dir.SLIGHT_L), Dir.SLIGHT_L), Lane(listOf(Dir.SLIGHT_L), Dir.SLIGHT_L), Lane(listOf(Dir.STRAIGHT), null)), "DE", night = false))
        save("schild", Art.sign(Maneuver(0.0, 0.0, Kind.RIGHT, "Ringweg", listOf("B44"), "Ostheim, Südfeld"), "DE", 520, 180)); save("spuren", Art.lanes(listOf(Lane(listOf(Dir.UTURN_L), null), Lane(listOf(Dir.LEFT), null), Lane(listOf(Dir.STRAIGHT, Dir.LEFT), Dir.STRAIGHT), Lane(listOf(Dir.STRAIGHT), Dir.STRAIGHT), Lane(listOf(Dir.RIGHT), null)), 100).let { l -> Bitmap.createBitmap(l.width, l.height, Bitmap.Config.ARGB_8888).also { it.eraseColor(0xFF16191E.toInt()); Canvas(it).drawBitmap(l, 0f, 0f, null) } })
    }
}
