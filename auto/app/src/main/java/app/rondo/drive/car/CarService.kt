package app.rondo.drive.car

import android.app.Presentation
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.content.res.Configuration
import android.graphics.Rect
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import androidx.car.app.AppManager
import androidx.car.app.CarAppService
import androidx.car.app.CarContext
import androidx.car.app.Screen
import androidx.car.app.Session
import androidx.car.app.SurfaceCallback
import androidx.car.app.SurfaceContainer
import androidx.car.app.navigation.NavigationManager
import androidx.car.app.navigation.NavigationManagerCallback
import androidx.car.app.validation.HostValidator
import androidx.lifecycle.DefaultLifecycleObserver
import androidx.lifecycle.LifecycleOwner
import app.rondo.drive.Drive
import app.rondo.drive.MapHost
import app.rondo.drive.Place
import app.rondo.drive.Places

class CarService : CarAppService() {
    override fun createHostValidator(): HostValidator =
        if (applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE != 0) HostValidator.ALLOW_ALL_HOSTS_VALIDATOR
        else HostValidator.Builder(applicationContext).addAllowedHosts(androidx.car.app.R.array.hosts_allowlist_sample).build()
    override fun onCreateSession(): Session = DriveSession()
}

class DriveSession : Session(), Drive.View {
    private lateinit var stage: Stage
    private var led = false
    override fun onCreateScreen(intent: Intent): Screen {
        stage = Stage(carContext); carContext.getCarService(AppManager::class.java).setSurfaceCallback(stage)
        val nav = carContext.getCarService(NavigationManager::class.java)
        nav.setNavigationManagerCallback(object : NavigationManagerCallback { override fun onStopNavigation() { Drive.stop() }; override fun onAutoDriveEnabled() { Drive.simulate() } })
        lifecycle.addObserver(object : DefaultLifecycleObserver { override fun onDestroy(owner: LifecycleOwner) { Drive.remove(this@DriveSession); if (led) try { nav.navigationEnded() } catch (_: Exception) { }; stage.close() } })
        Drive.add(this); go(intent)
        return MainScreen(carContext, stage)
    }
    override fun onNewIntent(intent: Intent) { go(intent) }
    private fun go(i: Intent) { val d = i.data ?: return; if (i.action != CarContext.ACTION_NAVIGATE) return
        val s = d.toString(); val p = Places.link(s)
        if (p != null) Drive.plan(p) else android.net.Uri.decode(s.substringAfter("q=", "")).replace('+', ' ').takeIf { it.isNotBlank() }?.let { q -> Drive.back { val x: Place? = Places.search(q, Drive.fix?.at).firstOrNull(); Drive.ui { x?.let { Drive.plan(it) } } } } }
    override fun onCarConfigurationChanged(c: Configuration) { stage.theme(carContext.isDarkMode) }

    private var sent = 0L
    override fun changed() {
        val nav = carContext.getCarService(NavigationManager::class.java); val on = Drive.guide != null
        try { if (on != led) { led = on; if (on) nav.navigationStarted() else nav.navigationEnded() }
            val t = System.currentTimeMillis(); val n = Drive.now; if (on && n != null && t - sent > 900) { sent = t; nav.updateTrip(Cards.trip(n)) } } catch (_: Exception) { }
    }
}

/** Die Zeichenfläche des Autos: ein eigener kleiner Bildschirm, auf dem unsere Karte läuft. */
class Stage(private val car: CarContext) : SurfaceCallback {
    private var disp: VirtualDisplay? = null; private var pres: Presentation? = null
    var host: MapHost? = null; private set
    private var area = Rect(); private var stable = Rect()

    override fun onSurfaceAvailable(s: SurfaceContainer) {
        close(); val f = s.surface ?: return; if (s.width < 1 || s.height < 1) return
        val d = car.getSystemService(DisplayManager::class.java).createVirtualDisplay("drive", s.width, s.height, s.dpi, f, DisplayManager.VIRTUAL_DISPLAY_FLAG_OWN_CONTENT_ONLY); disp = d
        val p = Presentation(car, d.display); val h = MapHost(p.context, false, car.isDarkMode); host = h
        p.setContentView(h.view); p.show(); pres = p; fit()
    }
    private fun fit() { val r = Rect(area); if (!stable.isEmpty && r.contains(stable)) r.set(stable); if (!r.isEmpty) host?.area(r) }
    override fun onVisibleAreaChanged(v: Rect) { area = Rect(v); fit() }
    override fun onStableAreaChanged(v: Rect) { stable = Rect(v); fit() }
    override fun onSurfaceDestroyed(s: SurfaceContainer) { close() }
    override fun onScroll(dx: Float, dy: Float) { host?.scroll(dx, dy) }
    override fun onScale(x: Float, y: Float, k: Float) { host?.scale(k) }
    fun theme(d: Boolean) { host?.theme(d) }
    fun close() { host?.destroy(); host = null; try { pres?.dismiss() } catch (_: Exception) { }; pres = null; disp?.release(); disp = null }
}
