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
        val a = ins.startActivitySync(android.content.Intent(ctx, DriveActivity::class.java).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK).putExtra("still", true)); Thread.sleep(3000)
        val r = Routing.find(P(5.0890, 52.0700), P(5.2200, 52.1600), null, "", 2).first()
        ins.runOnMainSync { Store.voice = false; Drive.demo(r, Place("Ziel", "", r.pts.last()), Fix(r.at(900.0), r.bearing(900.0), 47.0, System.currentTimeMillis()), "NL") }; Thread.sleep(15000)
        File(ctx.getExternalFilesDir(null), "shots").apply { mkdirs() }.let { File(it, "handy.png").outputStream().use { o -> ins.uiAutomation.takeScreenshot().compress(Bitmap.CompressFormat.PNG, 100, o) } }
        ins.runOnMainSync { Drive.stop(); a.finish() }
        val s = ins.startActivitySync(android.content.Intent(ctx, SetupActivity::class.java).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK)); Thread.sleep(2500)
        File(File(ctx.getExternalFilesDir(null), "shots"), "einstellungen.png").outputStream().use { o -> ins.uiAutomation.takeScreenshot().compress(Bitmap.CompressFormat.PNG, 100, o) }; ins.runOnMainSync { s.finish() }
    }
}
