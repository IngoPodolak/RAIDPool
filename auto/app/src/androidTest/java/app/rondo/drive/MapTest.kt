package app.rondo.drive

import android.app.Presentation
import android.graphics.Bitmap
import android.graphics.PixelFormat
import android.graphics.Rect
import android.hardware.display.DisplayManager
import android.media.ImageReader
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

/** Karte wie im Auto auf einem eigenen kleinen Bildschirm zeichnen, mit echter Route und echten Karten. */
@RunWith(AndroidJUnit4::class)
class MapTest {
    private val ins = InstrumentationRegistry.getInstrumentation(); private val ctx = ins.targetContext

    @Test fun autoBild() {
        val from = P(5.0890, 52.0700); val to = P(5.2200, 52.1600)
        val r = Routing.find(from, to, null, "", 2).first(); println("Route ${r.length} m, ${r.moves.size} Manöver, ${r.lanes.size} Spurabschnitte, ${r.source}")
        assertTrue(r.length > 5000); assertTrue(r.moves.size > 3)
        val w = 1280; val h = 640; val rd = ImageReader.newInstance(w, h, PixelFormat.RGBA_8888, 3); lateinit var host: MapHost; lateinit var p: Presentation
        val l = r.lanes.firstOrNull { it.to > 1500 && it.list.size > 1 }; val spot = l?.let { it.to - 120 } ?: 2000.0
        ins.runOnMainSync {
            Store.voice = false; Drive.demo(r, Place("Ziel", "", to), Fix(r.at(spot), r.bearing(spot), 62.0, System.currentTimeMillis()), "NL")
            val d = ctx.getSystemService(DisplayManager::class.java).createVirtualDisplay("test", w, h, 200, rd.surface, DisplayManager.VIRTUAL_DISPLAY_FLAG_OWN_CONTENT_ONLY)
            p = Presentation(ctx, d.display); host = MapHost(p.context, false, true); p.setContentView(host.view); p.show(); host.area(Rect(420, 0, w, h))
        }
        val shots = File(ctx.getExternalFilesDir(null), "shots").apply { mkdirs() }
        fun snap(n: String): Int { val img = rd.acquireLatestImage() ?: return 0; val pl = img.planes[0]; val b = Bitmap.createBitmap(pl.rowStride / pl.pixelStride, h, Bitmap.Config.ARGB_8888); b.copyPixelsFromBuffer(pl.buffer); img.close(); File(shots, "$n.png").outputStream().use { b.compress(Bitmap.CompressFormat.PNG, 100, it) }
            val seen = HashSet<Int>(); for (x in 440 until w step 9) for (y in 0 until h step 9) seen += b.getPixel(x, y); return seen.size }
        val end = System.currentTimeMillis() + 90000; while (!host.ready && System.currentTimeMillis() < end) Thread.sleep(500)
        Thread.sleep(6000); val colors = snap("auto-nacht"); assertTrue("Karte fertig: ${host.ready}, Farben: $colors", host.ready && colors > 20)
        ins.runOnMainSync { val (me, txt) = host.check(); println("Route im Bild: Pfeil $me, Beschriftungen $txt"); assertTrue("Fahrzeugpfeil fehlt", me > 0) }
        ins.runOnMainSync { Drive.step(Fix(r.at(spot + 25), r.bearing(spot + 25), 58.0, System.currentTimeMillis())); host.theme(false) }; Thread.sleep(12000); snap("auto-tag")
        ins.runOnMainSync { host.look(Look.NORTH); Drive.step(Fix(r.at(spot + 50), r.bearing(spot + 50), 58.0, System.currentTimeMillis())) }; Thread.sleep(4000); var b = 0.0; ins.runOnMainSync { b = host.bearing }; snap("ansicht-norden"); assertEquals(0.0, Geo.turn(0.0, b), .5)
        ins.runOnMainSync { host.look(Look.ROUTE) }; Thread.sleep(7000); snap("ansicht-route"); var f1 = true; var f2 = false; ins.runOnMainSync { f1 = host.follow; host.look(Look.DRIVE); f2 = host.follow }; assertFalse(f1); assertTrue(f2)
        ins.runOnMainSync { host.destroy(); p.dismiss(); Drive.stop() }
    }
    @Test fun handyBild() {
        val dir = File(ctx.getExternalFilesDir(null), "shots").apply { mkdirs() }; fun snap(n: String, wait: Long) { Thread.sleep(wait); File(dir, "$n.png").outputStream().use { o -> ins.uiAutomation.takeScreenshot().compress(Bitmap.CompressFormat.PNG, 100, o) } }
        val from = P(5.0890, 52.0700); val to = P(5.2200, 52.1600); val goal = Place("Ziel", "Beispielstadt", to); val l = Routing.find(from, to, null, "", 2); val r = l.first()
        fun main(f: () -> Unit) { ins.runOnMainSync { f() } }
        fun back() { ins.uiAutomation.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_BACK) }
        main { Store.voice = false; Store.design = "hell"; Drive.place(Fix(from, 40.0, 0.0, System.currentTimeMillis()), Place("Zuhause", "", to) to r); Store.setPlaces("fav", listOf(goal)); Store.setPlaces("last", listOf(Place("Bahnhof", "Beispielstadt", to))) }
        val a = ins.startActivitySync(android.content.Intent(ctx, DriveActivity::class.java).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK).putExtra("still", true)) as DriveActivity
        snap("h01-start", 14000); main { a.demo("search") }; snap("h02-suche", 2500); main { a.demo("start"); a.demo("place", goal) }; snap("h03-ort", 9000)
        main { a.demo("start"); l.firstOrNull()?.let { it.rival = "TomTom" to it.seconds + 120 }; Drive.offer(l.mapIndexed { i, x -> if (i > 0) x else Route(x.pts, x.seconds, 180, x.moves, x.lanes, source = "Google").also { it.rival = "TomTom" to x.seconds + 120 } }, goal, Fix(from, 40.0, 0.0, System.currentTimeMillis())) }; snap("h04-route", 6000)
        main { Drive.demo(r, goal, Fix(r.at(900.0), r.bearing(900.0), 47.0, System.currentTimeMillis()), "NL") }; snap("h05-navigation", 9000)
        main { a.demo("stops") }; snap("h06-stopps", 2500); back(); Thread.sleep(800); main { a.demo("food") }; snap("h07-essen", 2500); back(); Thread.sleep(800)
        fun h(n: String, k: Double, x: Double) = Halt(Place(n, "", r.at(k)), k, k / 25, x * 14, x, true, null)
        main { a.demo("halts", null, listOf(h("Rastplatz Birkenhain", 3000.0, 20.0), h("Autohof Nord", 6000.0, 130.0), h("Rastplatz Seeblick", 9000.0, 60.0))) }; snap("h08-halte", 5000); back(); Thread.sleep(1500)
        main { a.demo("trip") }; snap("h09-fahrt", 2500); back(); Thread.sleep(800); main { Store.design = "dunkel"; a.demo("layers") }; snap("h10-karte", 2500); back(); Thread.sleep(800)
        fun e(id: String, st: String, n: String, x: String = "") = Entity(id, st, org.json.JSONObject("{\"friendly_name\":\"$n\"$x}"))
        val t0 = java.time.OffsetDateTime.now().withMinute(0).withSecond(0).withNano(0); val cost = listOf(29, 28, 27, 26, 24, 22, 20, 20, 21, 22, 25, 30, 34, 35, 32, 28).mapIndexed { i, v -> "{\"start_time\":\"${t0.plusHours(i.toLong())}\",\"price\":0.$v}" }.joinToString(",")
        main { Drive.stop(); Store.haUrl = "https://example.com"; Store.haToken = "x"; Store.setList("tiles", listOf("cover.garage", "lock.tuer", "light.aussen", "climate.heizung")); for ((k, v) in mapOf("soc" to "sensor.akku", "start" to "sensor.start", "end" to "sensor.ende", "price" to "sensor.preis", "now" to "script.jetzt", "cheap" to "script.guenstig")) Store.set("charge.$k", v)
            Ha.demo(listOf(e("cover.garage", "closed", "Garage", ",\"device_class\":\"garage\""), e("lock.tuer", "locked", "Haustür"), e("light.aussen", "on", "Licht außen"), e("climate.heizung", "heat", "Heizung"), e("sensor.akku", "46", "Akku"), e("sensor.start", "${t0.plusHours(5)}", "Start"), e("sensor.ende", "${t0.plusHours(9)}", "Ende"), e("sensor.preis", "0.29", "Preis", ",\"unit_of_measurement\":\"€/kWh\",\"data\":[$cost]"), e("script.jetzt", "off", "Jetzt"), e("script.guenstig", "off", "Günstig"))); a.demo("1") }; snap("h11-haus", 1500)
         main { a.demo("2") }; snap("h12-musik", 2500); main { a.demo("3") }; snap("h13-gemerkt", 2500); main { a.finish(); Store.design = "hell"; Store.haToken = ""; Ha.demo(emptyList()) }
        for (p in listOf("", "aussehen", "blitzer", "konten")) { val s = ins.startActivitySync(android.content.Intent(ctx, SetupActivity::class.java).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK).putExtra("page", p)); snap("h2-${p.ifEmpty { "einstellungen" }}", 2000); main { s.finish() } }
    }
    /** Zwischenstopps mit echten Kartendaten auf einer Autobahnstrecke; zeigt nur, was gefunden wird. */
    @Test fun stoppsEcht() {
        val r = Routing.find(P(9.9690, 51.5200), P(9.6700, 50.5500), null, "", 0).first(); println("Route Stopps ${r.length.toInt()} m"); var n = 0
        for (s in Stops.WC + Stops.ANY + Stops.FOOD.take(2) + Stops.MARKET + Stops.FUEL) { val l = try { Stops.find(s, r, 0.0) } catch (e: Exception) { println("Route Stopps ${s.name}: ${e.message}"); continue }; n += l.size; println("Route Stopps ${s.name}: " + l.joinToString(" | ") { "${it.place.name}, ${Stops.ahead(it)}, ${Stops.extra(it)}, genau=${it.exact}, ${it.open?.second ?: ""}" }); assertTrue(l.size <= 3); assertEquals(l.map { it.seconds }.sorted(), l.map { it.seconds }) }
        println("Route Stopps gesamt $n")
    }
}
