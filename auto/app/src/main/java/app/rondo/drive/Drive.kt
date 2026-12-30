package app.rondo.drive

import android.Manifest
import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import java.util.Locale
import java.util.concurrent.Executors

/** Alles, was Auto und Handy gemeinsam anzeigen. Zustand nur im Hauptthread ändern. */
object Drive {
    interface View { fun changed() }
    private val views = LinkedHashSet<View>()
    private lateinit var app: Context
    private val main = Handler(Looper.getMainLooper())
    private val net = Executors.newFixedThreadPool(3); private val slow = Executors.newSingleThreadExecutor()
    val roads = Roads()

    var fix: Fix? = null; private set
    var land = ""; private set
    var limit = 0; private set
    var cam: CamHint? = null; private set
    var options: List<Route> = emptyList(); private set
    var pick = 0
    var target: Place? = null; private set
    var stops: List<Place> = emptyList(); private set
    /** Vorschlag auf der Startseite: Ziel und Route dorthin. */
    var hint: Pair<Place, Route>? = null; private set
    var guide: Guide? = null; private set
    var now: Now? = null; private set
    var busy = false; private set
    var note = ""; private set
    var fresh = 0; private set        // zählt hoch, wenn sich Route oder Auswahl ändern
    var faster: Pair<Route, Double>? = null; private set
    var test = false; private set
    /** Weitere Routen während der Fahrt, zur Auswahl. */
    var others: List<Route> = emptyList(); private set
    /** Beim Ankommen zu Hause: Garage, nach der gefragt wird, und seit wann. */
    var ask: Pair<String, Long>? = null
    val route get() = guide?.route
    val imperial get() = Units.imperial(land)

    fun init(c: Context) { app = c.applicationContext }
    fun add(v: View) { views += v; start() }
    fun remove(v: View) { views -= v; main.postDelayed({ if (views.isEmpty() && guide == null) stopGps() }, 3000) }
    private fun tell() { views.toList().forEach { it.changed() } }
    fun back(f: () -> Unit) = net.execute { try { f() } catch (e: Exception) { main.post { note = e.message ?: "Das hat nicht geklappt"; tell() } } }
    fun ui(f: () -> Unit) { main.post(f) }

    // ------------------------------------------------------------------ Standort
    private var gps = false
    private val ear = object : LocationListener {
        override fun onLocationChanged(l: Location) { if (!test) heard(l) }
        override fun onProviderDisabled(p: String) { }
        override fun onProviderEnabled(p: String) { }
        @Deprecated("alt") override fun onStatusChanged(p: String?, s: Int, e: android.os.Bundle?) { }
    }
    fun allowed() = app.checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED

    @SuppressLint("MissingPermission")
    fun start() {
        if (gps || !allowed()) return
        val m = app.getSystemService(LocationManager::class.java)
        val p = if (Build.VERSION.SDK_INT >= 31 && m.allProviders.contains(LocationManager.FUSED_PROVIDER)) LocationManager.FUSED_PROVIDER else LocationManager.GPS_PROVIDER
        try { m.requestLocationUpdates(p, 1000, 0f, ear, Looper.getMainLooper()); gps = true; m.getLastKnownLocation(p)?.let { if (fix == null) heard(it) } } catch (_: Exception) { note = "Der Standort ist nicht verfügbar" }
        main.removeCallbacks(tick); main.post(tick)
    }
    private fun stopGps() { if (gps) app.getSystemService(LocationManager::class.java).removeUpdates(ear); gps = false; main.removeCallbacks(tick) }
    private val tick = object : Runnable { override fun run() { back { Ha.refresh(); ui { tell() } }; main.postDelayed(this, 30000) } }

    private var lastBearing = 0.0
    private fun heard(l: Location) {
        val v = if (l.hasSpeed()) l.speed * 3.6 else 0.0
        if (l.hasBearing() && v > 4) lastBearing = l.bearing.toDouble()
        if (l.hasAccuracy() && l.accuracy > 120 && fix != null) return
        step(Fix(P(l.longitude, l.latitude), lastBearing, v, System.currentTimeMillis()))
    }

    /** Im Stand gibt der Kompass des Handys die Richtung vor. */
    fun compass(deg: Double) { val f = fix ?: return; if (test || guide != null || f.kmh > 4 || kotlin.math.abs(Geo.turn(f.bearing, deg)) < 6) return; lastBearing = deg; fix = f.copy(bearing = deg); tell() }

    private var landAt: P? = null; private var routedAt = 0L; private var freshAt = 0L; private var loading = false
    fun step(f: Fix) {
        fix = f
        val g = guide; val n = g?.update(f); now = n
        if (n != null) {
            if (n.land.isNotEmpty()) land = n.land
            if (Store.voice) g.say(n, imperial)?.let { Voice.say(app, it) }
            n.next?.let { x -> if (x.kind == Kind.STOP && n.dist < 40 && stops.isNotEmpty()) stops = stops.drop(1) }
            if (n.done) { if (Store.flag("garage.on", false) && Ha.home()?.let { Geo.dist(it.at, f.at) < 250 } == true && !test) ask = Store.get("garage") to f.time
                target?.let { Store.setSpot("park", Place("Geparkt", it.name, f.at)) }; note = "Ziel erreicht"; stop(); tell(); return }
            if (n.off && !busy && f.time - routedAt > 8000 && !test) reroute(f)
            else if (f.time - freshAt > 300000 && !busy && !test) better(f)
        }
        val limits = (n?.limit ?: 0) == 0
        limit = (n?.limit ?: 0).takeIf { it > 0 } ?: roads.limit(f.at, f.bearing)
        cam = when (val m = CamRules.mode(land, Store.camOwn)) {
            CamRules.Mode.OFF -> null
            else -> (if (f.kmh > 8) roads.ahead(f.at, f.bearing, f.kmh, route?.takeIf { n?.off == false }, n?.m ?: 0.0) else null)?.let { (c, d) -> if (m == CamRules.Mode.ZONE) CamHint(0.0, 0, true) else CamHint(d, c.kmh, false) }
        }
        cam?.let { val id = "${it.zone}/${it.kmh}/${(f.at.lon * 200).toInt()}/${(f.at.lat * 200).toInt()}"; if (id != warned && f.time - warnedAt > 20000) { warned = id; warnedAt = f.time; if (Store.voice) Voice.say(app, if (it.zone) "Achtung, Gefahrenzone" else "Achtung, Blitzer in ${Speech.dist(it.dist, imperial)}") } }
        if (!loading) { loading = true; slow.execute { try {
            if (landAt == null || Geo.dist(landAt!!, f.at) > 3000) { val c = Places.land(f.at); landAt = f.at; ui { if (now?.land.isNullOrEmpty()) land = c } }
            roads.load(f.at, f.bearing, limits)
        } catch (_: Exception) { } finally { loading = false } } }
        tell()
    }
    private var warned = ""; private var warnedAt = 0L

    // ------------------------------------------------------------------ Route
    private var hintAt = 0L; private var hintFrom: P? = null
    fun suggest() {
        val f = fix ?: return; if (guide != null || target != null || test) return; val now = System.currentTimeMillis()
        if (now - hintAt < 300000 && hintFrom?.let { Geo.dist(it, f.at) < 700 } == true) return
        val c = java.util.Calendar.getInstance(); val day = c.get(java.util.Calendar.DAY_OF_WEEK) in 2..6; val home = Ha.home(); val work = Store.spot("work")
        val to = if (work != null && day && c.get(java.util.Calendar.HOUR_OF_DAY) in 5..11 && Geo.dist(f.at, work.at) > 1000) work.copy(name = "Büro") else home?.takeIf { Geo.dist(f.at, it.at) > 1000 }?.copy(name = "Zuhause")
        hintAt = now; hintFrom = f.at; if (to == null) { hint = null; return }
        net.execute { try { val r = Routing.find(f.at, to.at, null, Store.tomtom, 0, emptyList(), Store.avoid).first(); ui { hint = to to r; tell() } } catch (_: Exception) { } }
    }
    fun addStop(p: Place) { val f = fix ?: return; if (target == null) { plan(p); return }; stops = (stops + p).let { l -> route?.let { r -> l.sortedBy { r.near(it.at).first } } ?: l }; if (guide != null) { note = "Stopp hinzugefügt"; reroute(f) } else plan(target!!, true) }
    fun dropStop(p: Place) { stops = stops - p; val f = fix ?: return; if (guide != null) reroute(f) else target?.let { plan(it, true) } }

    fun plan(to: Place, keep: Boolean = false) {
        if (!keep) stops = emptyList()
        val f = fix ?: run { note = "Der Standort fehlt noch"; tell(); return }
        target = to; busy = true; note = ""; options = emptyList(); pick = 0; fresh++; tell()
        net.execute {
            try { val r = Routing.find(f.at, to.at, f.bearing.toInt().takeIf { f.kmh > 10 }, Store.tomtom, 2, stops.map { it.at }, Store.avoid); ui { if (target == to) { options = r; busy = false; fresh++; tell() } } }
            catch (e: Exception) { ui { busy = false; note = e.message ?: "Keine Route gefunden"; tell() } }
        }
    }
    fun choose(i: Int) { pick = i; fresh++; views.filter { it is MapHost }.forEach { it.changed() } }
    fun begin(r: Route? = options.getOrNull(pick)) {
        if (r == null) return
        target?.let { Store.visited(it) }
        guide = Guide(r); options = emptyList(); faster = null; freshAt = System.currentTimeMillis(); routedAt = freshAt; fresh++
        try { app.startForegroundService(Intent(app, DriveService::class.java)) } catch (_: Exception) { }   // im Auto hält schon der Autodienst die App wach
        fix?.let { step(it.copy(time = System.currentTimeMillis())) } ?: tell()
    }
    fun stop() {
        guide = null; now = null; options = emptyList(); target = null; stops = emptyList(); others = emptyList(); faster = null; busy = false; test = false; main.removeCallbacks(roll); fresh++
        app.stopService(Intent(app, DriveService::class.java)); Voice.stop(); tell()
    }
    private fun reroute(f: Fix) {
        val to = target ?: return; busy = true; routedAt = f.time; tell()
        net.execute { try { val r = Routing.find(f.at, to.at, f.bearing.toInt(), Store.tomtom, 0, stops.map { it.at }, Store.avoid).first(); ui { if (target == to && guide != null) { guide = Guide(r); fresh++ }; busy = false; tell() } } catch (_: Exception) { ui { busy = false; tell() } } }
    }
    /** Alle fünf Minuten nachsehen: Verkehr auffrischen und eine deutlich schnellere Route anbieten. */
    private fun better(f: Fix) {
        val to = target ?: return; val old = guide ?: return; freshAt = f.time
        net.execute { try {
            val r = Routing.find(f.at, to.at, f.bearing.toInt(), Store.tomtom, 0, stops.map { it.at }, Store.avoid).first()
            ui { val left = now ?: return@ui; if (target != to || guide !== old) return@ui
                val same = listOf(.25, .5, .75).all { old.route.near(r.at(r.length * it)).second < 60 }
                if (same) { guide = Guide(r); fresh++ } else if (left.seconds - r.seconds > 150) { faster = r to left.seconds - r.seconds }
                tell() }
        } catch (_: Exception) { } }
    }
    fun seek() { val f = fix ?: return; val to = target ?: return; val old = guide ?: return; note = "Andere Routen werden gesucht"; tell()
        net.execute { try { val l = Routing.find(f.at, to.at, f.bearing.toInt(), Store.tomtom, 2, stops.map { it.at }, Store.avoid); ui { if (guide === old) { if (l.size > 1) others = l else note = "Es gibt gerade keine andere Route"; tell() } } } catch (_: Exception) { ui { note = "Andere Routen lassen sich gerade nicht laden"; tell() } } } }
    fun take(r: Route?) { others = emptyList(); if (r != null && guide != null) { guide = Guide(r); faster = null; fresh++; fix?.let { step(it) } } else tell() }
    fun takeFaster() { faster?.let { guide = Guide(it.first); fresh++ }; faster = null; tell() }
    fun leaveFaster() { faster = null; tell() }
    fun said() { note = "" }

    // ------------------------------------------------------------------ Testfahrt
    private var rolled = 0.0
    private val roll = object : Runnable { override fun run() {
        val r = route ?: return; val n = now
        val v = listOf(if (limit > 0) limit.toDouble() * .97 else 60.0, 25 + (n?.dist ?: 999.0) * .5).min().coerceAtLeast(18.0)
        rolled += v / 3.6; step(Fix(r.at(rolled.coerceAtMost(r.length)), r.bearing(rolled), v, System.currentTimeMillis())); if (route != null) main.postDelayed(this, 1000)
    } }
    fun simulate() { if (route == null) return; test = true; rolled = now?.m ?: 0.0; main.removeCallbacks(roll); main.post(roll) }
    /** Nur für Tests und die Vorschau: Zustand ohne Netz setzen. */
    fun offer(l: List<Route>, to: Place, f: Fix) { fix = f; target = to; options = l; pick = 0; fresh++; tell() }
    fun place(f: Fix, h: Pair<Place, Route>?) { fix = f; hint = h; tell() }
    fun demo(r: Route, to: Place, f: Fix, code: String) { land = code; target = to; options = emptyList(); guide = Guide(r); fresh++; test = true; step(f) }
}

/** Sprachansagen: Musik wird leiser, danach wieder laut. */
object Voice {
    private var t: TextToSpeech? = null; private var ok = false; private var wait: String? = null
    private val sound = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANCE_NAVIGATION_GUIDANCE).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build()
    private var focus: AudioFocusRequest? = null
    fun say(c: Context, s: String) {
        val x = t; if (x == null) { wait = s; t = TextToSpeech(c) { st -> ok = st == TextToSpeech.SUCCESS; if (ok) { t?.language = Locale.GERMANY; t?.setAudioAttributes(sound); hear(c); wait?.let { w -> wait = null; say(c, w) } } }; return }
        if (!ok) { wait = s; return }
        val m = c.getSystemService(AudioManager::class.java); drop(m)
        focus = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK).setAudioAttributes(sound).build().also { m.requestAudioFocus(it) }
        x.speak(s, TextToSpeech.QUEUE_FLUSH, null, s)
    }
    private fun hear(c: Context) { val m = c.getSystemService(AudioManager::class.java); t?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
        override fun onStart(id: String?) { }
        override fun onDone(id: String?) { Drive.ui { if (t?.isSpeaking != true) drop(m) } }
        @Deprecated("alt") override fun onError(id: String?) { Drive.ui { drop(m) } }
    }) }
    private fun drop(m: AudioManager) { focus?.let { m.abandonAudioFocusRequest(it) }; focus = null }
    fun stop() { t?.stop() }
}

/** Hält die Zielführung am Leben, auch wenn das Handy gesperrt ist. */
class DriveService : Service(), Drive.View {
    override fun onBind(i: Intent?) = null
    override fun onStartCommand(i: Intent?, flags: Int, id: Int): Int {
        getSystemService(NotificationManager::class.java).createNotificationChannel(NotificationChannel("nav", "Navigation", NotificationManager.IMPORTANCE_LOW))
        try { ServiceCompat.startForeground(this, 1, card(), if (Build.VERSION.SDK_INT >= 29) ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION else 0); Drive.add(this) } catch (_: Exception) { stopSelf() }
        return START_NOT_STICKY
    }
    private fun card(): Notification { val n = Drive.now; val x = n?.next
        return NotificationCompat.Builder(this, "nav").setSmallIcon(R.drawable.ic_nav).setCategory(NotificationCompat.CATEGORY_NAVIGATION).setOngoing(true).setOnlyAlertOnce(true)
            .setContentTitle(if (x != null) "${Units.dist(n.dist, Drive.imperial)}: ${Speech.cue(x)}" else "Zielführung läuft").setContentText(if (n != null) "Noch ${Units.time(n.seconds)}, ${Units.dist(n.left, Drive.imperial)}" else Drive.target?.name ?: "")
            .setContentIntent(PendingIntent.getActivity(this, 0, Intent(this, DriveActivity::class.java), PendingIntent.FLAG_IMMUTABLE)).build() }
    private var last = 0L
    override fun changed() { if (Drive.guide == null) { stopSelf(); return }; val t = System.currentTimeMillis(); if (t - last > 2500) { last = t; getSystemService(NotificationManager::class.java).notify(1, card()) } }
    override fun onDestroy() { Drive.remove(this); super.onDestroy() }
}
