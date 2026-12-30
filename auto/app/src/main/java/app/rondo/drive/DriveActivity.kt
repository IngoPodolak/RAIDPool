package app.rondo.drive

import android.Manifest
import android.app.Dialog
import android.content.ComponentName
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.Rect
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.speech.RecognizerIntent
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.core.content.ContextCompat
import androidx.media3.common.Player
import androidx.media3.session.MediaController
import androidx.media3.session.SessionToken
import java.time.Instant
import java.time.ZoneId

/** Handy-Oberfläche: Karte mit Start, Ort, Routenwahl und Navigation, dazu Haus, Musik und Gemerkt. */
class DriveActivity : Ui(), Drive.View {
    private enum class Mode { START, NEAR, PLACE, ROUTE, NAV, PAGE, FIND }
    private lateinit var root: FrameLayout; private lateinit var host: MapHost
    private lateinit var upper: FrameLayout; private lateinit var fabs: LinearLayout; private lateinit var lower: FrameLayout; private lateinit var page: FrameLayout; private lateinit var bar: FrameLayout; private lateinit var middle: View
    private var needle: View? = null; private var eta: TextView? = null; private var rest: TextView? = null
    private var head = 0; private var foot = 0; private var drawn = ""; private var skinned = ""
    private var tab = 0; private var finding = false; private var want = ""
    private var place: Place? = null; private var about: About? = null
    private var near: Near.Sort? = null; private var hits: List<Place>? = null
    private var stopSort: Stops.Sort? = null; private var halts: List<Halt>? = null
    private var pods: MediaController? = null; private var fresh: List<Episode>? = null
    private class About(var eta: Route? = null, var near: Near.Around? = null)

    override fun onCreate(b: Bundle?) {
        super.onCreate(b); edge(); colors(); root = FrameLayout(this); host = MapHost(this, true, night()); root.addView(host.view)
        upper = FrameLayout(this); fabs = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; clipToPadding = false; clipChildren = false }; lower = FrameLayout(this); page = FrameLayout(this); bar = FrameLayout(this)
        root.addView(upper, FrameLayout.LayoutParams(-1, -2)); root.addView(fabs, FrameLayout.LayoutParams(-2, -2, Gravity.END)); root.addView(lower, FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM))
        middle = btn("Zentrieren", R.drawable.ic_locate, card, acc, 50) { host.center(); changed() }.apply { elevation = px(5).toFloat() }; root.addView(middle, FrameLayout.LayoutParams(-2, px(50), Gravity.END or Gravity.BOTTOM))
        root.addView(page, FrameLayout.LayoutParams(-1, -1)); root.addView(bar, FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM))
        for (x in listOf(upper, fabs, lower, bar)) { x.clipChildren = false; x.clipToPadding = false }
        host.moved = { needle?.rotation = -host.bearing.toFloat(); val f = "${host.follow}"; if (f != followed) { followed = f; root.post { fit() } } }
        host.held = { p -> open(Place("Punkt auf der Karte", "", p)) }
        host.tapped = { p -> if (Drive.guide == null && near == null && stopSort == null || p != null) { if (p != null) open(p) else if (place != null) shut() } }
        root.setOnApplyWindowInsetsListener { _, i -> val n = insets(i); val was = head to foot; head = n[0]; foot = n[1]; page.setPadding(0, 0, 0, if (n[2] > n[1]) n[2] else 0); if (was != head to foot) { drawn = ""; root.post { changed() } }; i }
        for (v in listOf(upper, lower)) v.addOnLayoutChangeListener { _, _, a, _, z, _, oa, _, oz -> if (z - a != oz - oa) root.post { fit() } }
        root.addOnLayoutChangeListener { _, l, t, r, bo, ol, ot, or, ob -> if (r - l != or - ol || bo - t != ob - ot) root.post { drawn = ""; changed() } }
        setContentView(root); window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val still = intent.getBooleanExtra("still", false)
        val need = listOfNotNull(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION, if (Build.VERSION.SDK_INT >= 33) Manifest.permission.POST_NOTIFICATIONS else null).filter { checkSelfPermission(it) != 0 }
        if (need.isNotEmpty() && !still) requestPermissions(need.toTypedArray(), 1)
        Drive.add(this); take(intent); changed(); if (!still) Updater.check(this, false)
        val f = MediaController.Builder(this, SessionToken(this, ComponentName(this, PodService::class.java))).buildAsync()
        f.addListener({ try { pods = f.get().also { it.addListener(object : Player.Listener { override fun onEvents(p: Player, e: Player.Events) { if (tab == 2) changed() } }) } } catch (_: Exception) { } }, ContextCompat.getMainExecutor(this))
    }
    private var followed = ""
    override fun onRequestPermissionsResult(c: Int, p: Array<out String>, r: IntArray) { Drive.start() }
    override fun onNewIntent(i: Intent) { super.onNewIntent(i); take(i) }
    private fun take(i: Intent) {
        if (i.hasExtra("tab")) go(i.getIntExtra("tab", 0))
        val s = i.dataString ?: i.getStringExtra(Intent.EXTRA_TEXT) ?: return
        val list = Lists.id(s); if (list != null) { Drive.back { val n = Lists.name(list).ifEmpty { "Playlist" }; Drive.ui { Lists.put(Lists.all().filter { it.id != list } + Lists.Item(list, n)); toast("„$n“ ist unter Musik gespeichert"); go(2) } }; return }
        val p = Places.link(s); if (p != null) open(p) else find("", s.take(120))
    }
    override fun onConfigurationChanged(c: Configuration) { super.onConfigurationChanged(c); host.theme(night()); drawn = ""; changed() }
    override fun onStart() { super.onStart(); host.resume(); if (skinned.isNotEmpty() && skinned != skin()) host.reload(); skinned = skin(); drawn = ""; changed()
        sensor = getSystemService(android.hardware.SensorManager::class.java).also { m -> m.getDefaultSensor(android.hardware.Sensor.TYPE_ROTATION_VECTOR)?.let { m.registerListener(turn, it, 200000) } }; root.postDelayed(beat, 1500) }
    private val beat = object : Runnable { override fun run() { if (tab == 2) changed(); if (mode() == Mode.START) Drive.suggest(); chargers(); root.postDelayed(this, 1500) } }
    private fun skin() = "${Store.design}/${Store.style}/${Store.traffic}/${Store.tomtom.hashCode()}"
    private var sensor: android.hardware.SensorManager? = null
    private val turn = object : android.hardware.SensorEventListener { private val r = FloatArray(9); private val o = FloatArray(3)
        override fun onSensorChanged(e: android.hardware.SensorEvent) { android.hardware.SensorManager.getRotationMatrixFromVector(r, e.values); android.hardware.SensorManager.getOrientation(r, o)
            @Suppress("DEPRECATION") val screen = windowManager.defaultDisplay.rotation * 90; Drive.compass((Math.toDegrees(o[0].toDouble()) + screen + 360) % 360) }
        override fun onAccuracyChanged(s: android.hardware.Sensor?, a: Int) { } }
    override fun onStop() { sensor?.unregisterListener(turn); root.removeCallbacks(beat); host.pause(); super.onStop() }
    override fun onDestroy() { Drive.remove(this); pods?.release(); host.destroy(); super.onDestroy() }
    @Deprecated("alt") override fun onBackPressed() { when { finding -> { finding = false; keys(false); changed() }; tab > 0 -> go(0); stopSort != null || near != null || place != null -> shut(); Drive.others.isNotEmpty() -> Drive.take(null); Drive.guide != null -> moveTaskToBack(true); Drive.target != null -> Drive.stop(); else -> @Suppress("DEPRECATION") super.onBackPressed() } }

    // ------------------------------------------------------------------ Zustand
    private fun mode() = when { finding -> Mode.FIND; tab > 0 -> Mode.PAGE; place != null -> Mode.PLACE; near != null || stopSort != null -> Mode.NEAR; Drive.guide != null -> Mode.NAV; Drive.target != null -> Mode.ROUTE; else -> Mode.START }
    private fun go(i: Int) { tab = i; finding = false; if (i == 2) fresh = null; drawn = ""; changed(); if (i == 2) episodes() }
    private fun shut() { if (place != null) { place = null; host.chosen = null } else { near = null; hits = null; stopSort = null; halts = null; host.spots = emptyList() }; if (mode() == Mode.START || mode() == Mode.NAV) host.center(); drawn = ""; changed() }
    fun show(t: Int) = go(t)

    override fun changed() {
        if (Drive.note.isNotEmpty()) { toast(Drive.note); Drive.said() }
        Drive.ask?.let { (id, t) -> Drive.ask = null; val e = Ha.states[id]; if (e != null && e.state == "closed" && System.currentTimeMillis() - t < 300000) ask("${e.name} öffnen?", "Du bist zu Hause angekommen.", "Öffnen") { press(e) } }
        if (Drive.guide == null && stopSort != null && Drive.options.isEmpty()) { stopSort = null; halts = null; host.spots = emptyList() }
        live(); val m = mode(); val k = key(m); if (k == drawn) return; val same = k.substringBefore('|') == drawn.substringBefore('|'); drawn = k; colors(); draw(m, same)
    }
    private fun key(m: Mode): String = "$m/$tab/$dark/${Store.design}/${night()}|" + when (m) {
        Mode.START -> "${Drive.hint?.hashCode()}/${Ha.role("soc")?.state}/${Ha.role("start")?.state}/${Drive.fix != null}/${Drive.allowed()}"
        Mode.NEAR -> "${near?.name}/${hits?.size}/${stopSort?.id}/${halts?.size}"
        Mode.PLACE -> "${place.hashCode()}/${about?.eta != null}/${about?.near != null}/${place?.let { Store.fav(it) }}/${Drive.target != null}"
        Mode.ROUTE -> "${Drive.fresh}/${Drive.pick}/${Drive.busy}/${Drive.stops.size}/${Store.get("avoid")}"
        Mode.NAV -> "${Store.voice}/${Drive.faster?.second}/${Drive.others.size}/${Drive.stops.size}/${Drive.test}"
        Mode.PAGE -> when (tab) { 1 -> house(); 2 -> music(); else -> "${Store.get("fav").hashCode()}/${Store.get("last").hashCode()}/${Store.get("spot.home")}/${Store.get("spot.work")}/${Store.get("spot.park")}/${Ha.people().joinToString { it.id + it.state }}" }
        Mode.FIND -> "" }
    private fun live() { val n = Drive.now ?: return; eta?.text = clock(n.seconds); rest?.text = listOfNotNull(Units.time(n.seconds), Units.dist(n.left, Drive.imperial), Ha.after(n.left)?.let { "Akku $it %" }).joinToString(", ") }
    private fun clock(s: Double) = Instant.now().plusSeconds(s.toLong()).atZone(ZoneId.systemDefault()).let { "%02d:%02d".format(it.hour, it.minute) }

    private fun draw(m: Mode, same: Boolean) {
        if (m != Mode.FIND && page.findFocus() != null) keys(false)
        eta = null; rest = null; val was = (page.getChildAt(0) as? ScrollView)?.scrollY ?: 0
        for (v in listOf(upper, fabs, lower, bar)) v.removeAllViews(); page.removeAllViews(); page.visibility = View.GONE
        root.setBackgroundColor(bg); upper.setPadding(px(14), head + px(8), px(14), 0)
        middle.background = shape(card, px(25).toFloat())
        when (m) {
            Mode.START -> start(); Mode.NEAR -> if (stopSort != null) haltSheet() else nearSheet(); Mode.PLACE -> placeSheet(place!!); Mode.ROUTE -> routeSheet(); Mode.NAV -> navSheet()
            Mode.PAGE -> full(when (tab) { 1 -> housePage(); 2 -> musicPage(); else -> savedPage() }, true).also { s -> if (same) s.post { s.scrollY = was } }
            Mode.FIND -> { } }
        if (m == Mode.START || m == Mode.PAGE) tabs()
        val under = if (m == Mode.START || m == Mode.PAGE) foot + px(92) else 0; lower.setPadding(if (m == Mode.START || m == Mode.NAV) px(12) else 0, 0, if (m == Mode.START || m == Mode.NAV) px(12) else 0, if (m == Mode.START) under else if (m == Mode.NAV) foot + px(12) else 0)
        root.post { fit() }; live()
    }
    /** Freie Kartenfläche an Karte und Anzeigen melden, runde Tasten danebenlegen. */
    private fun fit() {
        val v = host.view; if (v.width == 0) return; val m = mode(); val hi = if (m == Mode.START || m == Mode.ROUTE) upper.height else head; val lo = if (lower.childCount > 0) lower.height else foot
        val nav = Drive.guide != null; val r = Rect(0, hi, v.width, maxOf(hi + px(120), v.height - lo)); if (r != host.hud.area) host.area(r)
        (fabs.layoutParams as FrameLayout.LayoutParams).run { val t = hi + px(if (nav) 176 else 12); val e = px(if (nav) 38 else 14); if (topMargin != t || marginEnd != e) { topMargin = t; marginEnd = e; fabs.layoutParams = this } }
        (middle.layoutParams as FrameLayout.LayoutParams).run { val b = lo + px(if (nav) 78 else 12); if (bottomMargin != b) { bottomMargin = b; marginEnd = px(14); middle.layoutParams = this } }
        middle.visibility = if (!host.follow && (m == Mode.START || m == Mode.NAV) && !(nav && Store.look == Look.ROUTE && Drive.others.isNotEmpty())) View.VISIBLE else View.GONE
    }
    private fun full(v: View, tabs: Boolean): ScrollView { page.setBackgroundColor(bg); page.visibility = View.VISIBLE; page.isClickable = true; val s = scroll(v.apply { setPadding(px(18), head + px(16), px(18), foot + px(if (tabs) 116 else 20)) }); page.addView(s, FrameLayout.LayoutParams(-1, -1)); return s }
    private fun tabs() { val l = listOf("Karte" to R.drawable.ic_map, "Haus" to R.drawable.ic_home, "Musik" to R.drawable.ic_music, "Gemerkt" to R.drawable.ic_bookmark)
        bar.setPadding(px(14), 0, px(14), foot + px(12)); bar.addView(row(*l.mapIndexed { i, (n, id) -> val c = if (i == tab) acc else dim; col(icon(id, 24, c), text(n, 12f, true, c).lp(-2, t = 3)).apply { gravity = Gravity.CENTER; tap(30) { if (tab == i && i == 0) host.center() else go(i) } }.fill(h = -1) }.toTypedArray()).apply { on(card, 34, 8); pad(8, 0) }, FrameLayout.LayoutParams(-1, px(68))) }
    private fun panel(v: LinearLayout) { val s = scroll(v.pad(20, 9, 20, 0), (root.height * .62).toInt().coerceAtLeast(px(300))).apply { background = GradientDrawable().apply { setColor(card); val r = px(30).toFloat(); cornerRadii = floatArrayOf(r, r, r, r, 0f, 0f, 0f, 0f) }; elevation = px(12).toFloat(); isClickable = true }; v.setPadding(px(20), px(16), px(20), foot + px(18)); lower.addView(s, FrameLayout.LayoutParams(-1, -2)) }
    private fun round(vararg nav: View?) { needle = ImageView(this).apply { setImageDrawable(Compass()); on(card, 26, 5); contentDescription = "Kompass, nach Norden ausrichten"; pad(12); rotation = -host.bearing.toFloat(); tap(26) { host.north() } }.lp(52, 52, b = 10); fabs.addView(needle); nav.forEach { if (it != null) fabs.addView(it) }; fabs.addView(fab(R.drawable.ic_layers, "Karte und Ansicht") { layers() }) }

    // ------------------------------------------------------------------ Start
    private fun start() {
        val pill = row(icon(R.drawable.ic_search, 24), text("Wohin?", 18f, false, dim).fill(12, 8), icon(R.drawable.ic_mic, 24).lp(46, 46).pad(11).apply { contentDescription = "Ziel sprechen"; tap(23) { speak() } }, dot(R.drawable.ic_settings, null, 42, 22, "Einstellungen").apply { tap(21) { startActivity(Intent(this@DriveActivity, SetupActivity::class.java)) } }).apply { on(card, 29, 6); minimumHeight = px(58); pad(18, 0, 8, 0); tap(29) { find("") } }.lp(-1, 58)
        upper.addView(col(pill, side(*Near.ALL.map { s -> chip(s.name, s.icon, s.color) { nearby(s) } }.toTypedArray()).apply { setPadding(0, 0, 0, px(10)) }.lp(t = 12)).apply { clipChildren = false })
        round()
        val h = Drive.hint; val soc = Ha.role("soc")?.state?.toDoubleOrNull()?.toInt()
        val go = if (h == null) null else { val (p, r) = h; row(dot(if (p.name == "Zuhause") R.drawable.ic_home else R.drawable.ic_work, if (p.name == "Zuhause") BLUE else PURPLE), col(text(if (p.name == "Zuhause") "Nach Hause" else "Ins Büro", 17f, true), text(Units.time(r.seconds) + traffic(r), 14f, false, dim)).fill(12, 10), btn("Los", R.drawable.ic_nav, acc, h = 44) { Drive.plan(p) }) }
        val car = if (soc == null) null else row(icon(R.drawable.ic_car, 22), text("Auto $soc %" + (h?.let { (_, r) -> Ha.after(r.length)?.let { ", bei Ankunft $it %" } } ?: ""), 15f, true).fill(12, 8), Planned.at(Ha.role("start"))?.let { text("lädt $it", 14f, false, dim) })
        if (!Drive.allowed()) lower.addView(row(dot(R.drawable.ic_locate, ORANGE), col(text("Standort fehlt", 17f, true), text("Ohne ihn gibt es keine Routen", 14f, false, dim)).fill(12, 10), btn("Erlauben", 0, acc, h = 44) { requestPermissions(arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION), 1) }).apply { on(card, 24, 6); pad(16) })
        else if (go != null || car != null) lower.addView(col(go, h?.second?.let { JamBar(this, it).lp(-1, 7, t = 12) }, if (go != null && car != null) View(this).apply { setBackgroundColor(hair) }.lp(-1, 1, t = 14, b = 12) else null, car).apply { on(card, 24, 6); pad(16) })
    }
    private fun traffic(r: Route) = when { r.delay >= 60 -> ", davon ${Units.time(r.delay.toDouble())} Stau"; r.live -> ", freie Fahrt"; else -> "" }
    @Suppress("DEPRECATION") private fun speak() = try { startActivityForResult(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM).putExtra(RecognizerIntent.EXTRA_PROMPT, "Wohin möchtest du?"), 9) } catch (_: Exception) { toast("Auf diesem Gerät gibt es keine Spracheingabe") }
    @Deprecated("alt") override fun onActivityResult(q: Int, r: Int, i: Intent?) { @Suppress("DEPRECATION") super.onActivityResult(q, r, i); if (q == 9) i?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()?.let { find(want, it) } }

    // ------------------------------------------------------------------ Suche
    private fun keys(on: Boolean) { val m = getSystemService(InputMethodManager::class.java); if (on) (currentFocus ?: return).let { m.showSoftInput(it, 0) } else m.hideSoftInputFromWindow(root.windowToken, 0) }
    /** Suchseite. [w]: leer = Ziel, „stop“ = Zwischenstopp, „home“ und „work“ = Ort festlegen. */
    private fun find(w: String, q: String = "") {
        want = w; finding = true; drawn = ""; changed(); page.removeAllViews()
        val out = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        val e = EditText(this).apply { hint = when (w) { "stop" -> "Stopp suchen"; "home" -> "Adresse von Zuhause"; "work" -> "Adresse vom Büro"; else -> "Wohin?" }; textSize = 18f; setTextColor(ink); setHintTextColor(dim); background = null; setSingleLine(); imeOptions = EditorInfo.IME_ACTION_SEARCH; setText(q); setSelection(q.length) }
        val pill = row(icon(R.drawable.ic_back, 24).lp(46, 46).pad(11).apply { contentDescription = "Zurück"; tap(23) { finding = false; keys(false); changed() } }, e.fill(4, 4), icon(R.drawable.ic_mic, 24).lp(46, 46).pad(11).apply { contentDescription = "Sprechen"; tap(23) { speak() } }).apply { background = shape(card, px(29).toFloat()).apply { setStroke(px(2), acc) }; pad(6, 0) }.lp(-1, 58)
        full(col(pill, out), false); ideas(out, w); var turn = 0
        fun ask(s: String) { val n = ++turn; if (s.length < 3) { ideas(out, w); return }; root.postDelayed({ if (n == turn && finding) Drive.back { val l = try { Places.search(s, Drive.fix?.at) } catch (_: Exception) { null }; Drive.ui { if (n == turn && finding) { out.removeAllViews(); out.addView(h2("Vorschläge")); if (l.isNullOrEmpty()) out.addView(text(if (l == null) "Die Suche ist gerade nicht erreichbar" else "Nichts gefunden", 15f, false, dim)) else out.addView(group(card, *l.map { p -> spot(p, R.drawable.ic_pin, BLUE) }.toTypedArray())) } } } }, 350) }
        e.typed { ask(it) }; e.setOnEditorActionListener { _, _, _ -> keys(false); ask(e.text.toString().trim()); true }; e.requestFocus(); if (q.isEmpty()) root.postDelayed({ if (finding) keys(true) }, 250) else ask(q)
    }
    private fun ideas(out: LinearLayout, w: String) { out.removeAllViews()
        if (w.isEmpty()) out.addView(grid(4, 10, Near.ALL.map { s -> tile(s.name, s.icon, s.color) { nearby(s) } } + tile("Freunde", R.drawable.ic_people, PINK) { keys(false); go(3) } + tile("Gemerkt", R.drawable.ic_bookmark, SLATE) { keys(false); go(3) }).lp(t = 18))
        val fav = (if (w.isEmpty() || w == "stop") listOfNotNull(Ha.home()?.copy(name = "Zuhause")?.let { spot(it, R.drawable.ic_home, BLUE) }, Store.spot("work")?.copy(name = "Büro")?.let { spot(it, R.drawable.ic_work, PURPLE) }) else emptyList()) + Store.places("fav").take(6).map { spot(it, R.drawable.ic_heart, RED) }
        if (fav.isNotEmpty()) { out.addView(h2("Gemerkt")); out.addView(group(card, *fav.toTypedArray())) }
        val last = Store.places("last").take(6); if (last.isNotEmpty()) { out.addView(h2("Zuletzt")); out.addView(group(card, *last.map { spot(it, R.drawable.ic_history, null) }.toTypedArray())) } }
    private fun tile(n: String, id: Int, c: Int, f: () -> Unit) = col(FrameLayout(this).apply { on(tint(c, if (dark) 0x2E else 0x20), 22); addView(icon(id, 29, c), FrameLayout.LayoutParams(px(29), px(29), Gravity.CENTER)) }.lp(-1, 64, b = 6), text(n, 13f, true, lines = 1).apply { gravity = Gravity.CENTER }).tap(22, f)
    private fun far(p: Place) = Drive.fix?.let { Units.dist(Geo.dist(it.at, p.at), Drive.imperial) } ?: ""
    private fun spot(p: Place, id: Int, c: Int?, end: View? = null) = line(id, p.name, listOf(far(p), p.sub).filter { it.isNotEmpty() }.joinToString(", "), c, end) { choose(p) }
    private fun choose(p: Place) { finding = false; keys(false); tab = 0; when (want) { "home", "work" -> { Store.setSpot(want, p); toast(if (want == "home") "Zuhause ist gespeichert" else "Büro ist gespeichert"); want = ""; go(3) }; "stop" -> { want = ""; drawn = ""; Drive.addStop(p); changed() }; else -> open(p) } }

    // ------------------------------------------------------------------ In der Nähe
    private fun nearby(s: Near.Sort) { finding = false; keys(false); tab = 0; place = null; near = s; hits = null; pay = 0; drawn = ""; changed(); val f = Drive.fix ?: run { toast("Der Standort fehlt noch"); shut(); return }
        Drive.back { val l = try { Near.find(s, f.at, null, 0.0) } catch (_: Exception) { null }; Drive.ui { if (near === s) { hits = l ?: emptyList(); if (l == null) toast("Die Suche hat gerade nicht geklappt"); host.spots = hits!!.map { it to s.icon }; if (hits!!.isNotEmpty()) host.show(hits!!.take(8).map { it.at } + f.at); changed() } } } }
    private var pay = 0
    private fun nearSheet() { val s = near ?: return; val l = if (s.name == "Tanken") hits?.filter { Dkv.ok(it, pay) } else hits
        panel(col(row(dot(s.icon, s.color), text(s.name, 22f, true).fill(12, 8), dot(R.drawable.ic_close, null, 38, 20, "Schließen").apply { tap(19) { shut() } }), if (s.name != "Tanken") null else segment(listOf(Triple("Alle", 0, pay == 0), Triple("DKV", 0, pay == 1), Triple("DKV mit Handy", 0, pay == 2))) { pay = it; host.spots = hits.orEmpty().filter { p -> Dkv.ok(p, it) }.map { p -> p to s.icon }; drawn = ""; changed() }.lp(t = 12), if (l == null) text("Wird gesucht", 15f, false, dim).pad(0, 18) else if (l.isEmpty()) text("In der Nähe ist nichts eingetragen", 15f, false, dim).pad(0, 18) else group(card, *l.map { p -> val h = p.more["hours"]?.let { Near.hours(it) }; line(s.icon, p.name, listOfNotNull(far(p), h?.second, p.more["info"], p.sub.takeIf { it.isNotEmpty() }).joinToString(", "), s.color) { open(p) } }.toTypedArray()))) }
    private var loaded: P? = null
    /** Ladesäulen als Ebene auf der Karte, gebietsweise nachgeladen. */
    private fun chargers() { if (!Store.flag("m.ev", false)) { if (loaded != null) { loaded = null; if (near == null && stopSort == null) host.spots = emptyList() }; return }; val f = Drive.fix ?: return; if (near != null || stopSort != null || loaded?.let { Geo.dist(it, f.at) < 4000 } == true) return; loaded = f.at
        Drive.back { val l = try { Near.find(Near.ALL[0], f.at, null, 0.0) } catch (_: Exception) { emptyList() }; Drive.ui { if (near == null && stopSort == null) host.spots = l.map { it to R.drawable.ic_charge } } } }

    // ------------------------------------------------------------------ Zwischenstopps
    private fun stopMenu() = sheet("Zwischenstopp", "Die nächsten drei nah an deiner Strecke") { b, d ->
        fun big(s: Stops.Sort, f: () -> Unit = { d.dismiss(); halt(s) }) = col(icon(s.icon, 30, Color.WHITE), text(s.name, 16f, true, Color.WHITE, 2).lp(t = 10), text(s.sub, 13f, false, 0xD9FFFFFF.toInt(), 2)).apply { on(s.color, 24); pad(16, 14); minimumHeight = px(126); tap(24, f) }
        b.addView(grid(2, 10, listOf(big(Stops.WC[0]), big(Stops.WC[1]), big(Stops.Sort("eat", "Essen", "Ketten und Rasthöfe", R.drawable.ic_food, 0xFFE08A2C.toInt(), Stops.What.FOOD)) { d.dismiss(); foodMenu() }, big(Stops.MARKET))))
        b.addView(row(*(Stops.MORE.map { s -> btn(s.name, s.icon) { d.dismiss(); if (s.id == "fuel") fuelMenu() else halt(s) }.fill(0, 8, 54) } + btn("Suchen", R.drawable.ic_search) { d.dismiss(); find("stop") }.fill(0, 0, 54)).toTypedArray()).lp(t = 12))
        if (Drive.stops.isNotEmpty()) { b.addView(h2("Geplant")); b.addView(group(card2, *Drive.stops.map { p -> line(R.drawable.ic_pin, p.name, "Antippen zum Entfernen", PURPLE, icon(R.drawable.ic_delete, 22, dim)) { d.dismiss(); Drive.dropStop(p) } }.toTypedArray())) }
    }
    private fun fuelMenu() = sheet("Tanken an der Strecke", "Welche Marken DKV annehmen, steht nach heutigem Stand in der App. Im Zweifel zeigt es der Filter APP&GO in der DKV App.") { b, d -> b.addView(group(card2, *Stops.FUEL.map { s -> line(s.icon, s.name, s.sub, s.color, go()) { d.dismiss(); halt(s) } }.toTypedArray()).lp(t = 0)) }
    private fun foodMenu() = sheet("Essen an der Strecke") { b, d -> b.addView(grid(2, 10, (listOf(Stops.ANY) + Stops.FOOD).map { s -> row(dot(s.icon, s.color, 40, 21), text(s.name, 16f, true, lines = 1).fill(12)).apply { on(card2, 22); pad(12, 11); tap(22) { d.dismiss(); halt(s) } } })) }
    private fun halt(s: Stops.Sort) { val r = Drive.route ?: Drive.options.getOrNull(Drive.pick) ?: return; val m = Drive.now?.m ?: 0.0; stopSort = s; halts = null; drawn = ""; changed()
        Drive.back { val l = try { Stops.find(s, r, m) } catch (_: Exception) { null }; Drive.ui { if (stopSort === s) { halts = l ?: emptyList(); if (l == null) toast("Die Suche hat gerade nicht geklappt"); host.spots = halts!!.map { it.place to s.icon }; if (halts!!.isNotEmpty()) host.show(halts!!.map { it.place.at } + r.at(m)); changed() } } } }
    private fun haltSheet() { val s = stopSort ?: return; val l = halts
        panel(col(row(dot(s.icon, s.color), text(s.name.replace("Alle", "Essen"), 22f, true).fill(12, 8), dot(R.drawable.ic_close, null, 38, 20, "Schließen").apply { tap(19) { shut() } }), if (l == null) text("Die nächsten Stopps werden gesucht", 15f, false, dim).pad(0, 18) else if (l.isEmpty()) text("Auf der weiteren Strecke gibt es nichts Passendes nah an der Route", 15f, false, dim).pad(0, 18) else col(*l.map { h -> haltCard(h, s) }.toTypedArray()))) }
    private fun haltCard(h: Halt, s: Stops.Sort) = row(col(text(h.place.name, 17f, true, lines = 1), text(Stops.ahead(h), 15f, false, ink).lp(t = 2), text(listOfNotNull(Stops.extra(h), h.open?.second ?: h.place.more["info"]).joinToString(", "), 14f, true, if (h.extraSeconds < 180) (if (dark) 0xFF45CF80.toInt() else 0xFF1C7D45.toInt()) else (if (dark) ORANGE else 0xFFA8620F.toInt()), 2).lp(t = 2)).fill(0, 12), dot(R.drawable.ic_plus, acc, 50, 26, "Als Stopp übernehmen")).apply { on(card2, 22); pad(16, 13); contentDescription = "${h.place.name}, ${Stops.ahead(h)}, ${Stops.extra(h)}. Als Stopp übernehmen"
        tap(22) { stopSort = null; halts = null; host.spots = emptyList(); drawn = ""; Drive.addStop(h.place); if (Drive.guide != null) host.center(); changed() } }.lp(t = 10)

    // ------------------------------------------------------------------ Ort
    private fun open(p: Place) { place = p; finding = false; tab = 0; val a = About(); about = a; host.chosen = p; drawn = ""; changed(); val f = Drive.fix
        if (p.name == "Punkt auf der Karte" || p.sub.isEmpty()) Drive.back { val w = try { Places.what(p.at) } catch (_: Exception) { null }; Drive.ui { if (w != null && about === a) { place = if (p.name == "Punkt auf der Karte") w.copy(more = p.more) else p.copy(sub = listOf(w.name.takeIf { it != p.name } ?: "", w.sub).filter { it.isNotEmpty() }.joinToString(", ")); changed() } } }
        if (f != null) Drive.back { val r = try { Best.find(f.at, p.at, null, 0).first() } catch (_: Exception) { null }; Drive.ui { if (about === a) { a.eta = r; changed() } } }
        Drive.back { val n = try { Near.around(p) } catch (_: Exception) { null }; Drive.ui { if (about === a) { a.near = n; changed() } } } }
    private fun placeSheet(p: Place) { val a = about; val more = (a?.near?.more ?: emptyMap()) + p.more; val h = more["hours"]?.let { Near.hours(it) }; val fav = Store.fav(p)
        fun walk(x: Place) = "${maxOf(1, Math.round(Geo.dist(p.at, x.at) * 1.3 / 75))} min zu Fuß" + (x.more["info"]?.let { ", $it" } ?: "")
        val chips = listOfNotNull(h?.let { (o, t) -> chip(t, R.drawable.ic_clock, if (o) GREEN else RED, tint(if (o) GREEN else RED, 0x26), 0) }, a?.eta?.let { chip(Units.dist(it.length, Drive.imperial), R.drawable.ic_car, dim, card2, 0) }, p.more["info"]?.let { chip(it, R.drawable.ic_info, dim, card2, 0) })
        val main = if (Drive.guide != null) btn("Als Stopp", R.drawable.ic_stop_add, acc) { place = null; host.chosen = null; near = null; stopSort = null; Drive.addStop(p); host.center(); changed() } else btn(a?.eta?.let { "${Units.time(it.seconds)}, los" } ?: "Route", R.drawable.ic_nav, acc) { place = null; host.chosen = null; near = null; hits = null; host.spots = emptyList(); Drive.plan(p) }
        val rows = listOfNotNull(p.more["dkv"]?.let { d -> line(R.drawable.ic_fuel, if (d == "app") "Mit der DKV App bezahlen" else Dkv.say(d), if (d == "app") "An der Säule die Zapfsäule wählen und freigeben" else "Tankkarte bereithalten, sicher zeigt es die DKV App", RED, go()) { if (!Dkv.open(this)) toast("Die DKV App ist nicht installiert") } }, a?.near?.park?.let { x -> line(R.drawable.ic_parking, x.name, walk(x), BLUE, go()) { open(x) } }, a?.near?.charge?.let { x -> line(R.drawable.ic_charge, x.name, walk(x), GREEN, go()) { open(x) } }, a?.eta?.let { r -> Ha.after(r.length)?.let { x -> line(R.drawable.ic_car, "Akku bei Ankunft", "$x %", SLATE, text(if (x >= 15) "reicht" else "knapp", 15f, true, if (x >= 15) GREEN else RED)) } })
        panel(col(row(col(text(p.name, 25f, true, lines = 2), if (p.sub.isEmpty()) null else text(p.sub, 15f, false, dim, 2)).fill(0, 10), dot(if (fav) R.drawable.ic_heart else R.drawable.ic_heart_off, if (fav) RED else null, 44, 22, if (fav) "Nicht mehr merken" else "Merken").apply { tap(22) { Store.flip(place!!); changed() } }.lp(44, 44, r = 8), dot(R.drawable.ic_close, null, 44, 22, "Schließen").apply { tap(22) { shut() } }),
            if (chips.isEmpty()) null else side(*chips.toTypedArray()).lp(t = 12), row(main.fill(0, 10, 54), more["phone"]?.let { n -> btn("", R.drawable.ic_phone) { try { startActivity(Intent(Intent.ACTION_DIAL, Uri.parse("tel:" + n.filter { it.isDigit() || it == '+' }))) } catch (_: Exception) { } }.lp(54, 54, r = 10).apply { contentDescription = "Anrufen" } }, btn("", R.drawable.ic_share) { share("${p.name}\nhttps://maps.google.com/?q=${p.at.lat},${p.at.lon}") }.lp(54, 54).apply { contentDescription = "Teilen" }).lp(t = 16),
            if (rows.isEmpty()) null else group(card2, *rows.toTypedArray()).lp(t = 16),
            row(btn("Als Zuhause", R.drawable.ic_home, h = 46) { Store.setSpot("home", p); toast("Zuhause ist gespeichert") }.fill(0, 10, 46), btn("Als Büro", R.drawable.ic_work, h = 46) { Store.setSpot("work", p); toast("Büro ist gespeichert") }.fill(0, 0, 46)).lp(t = 14))) }
    private fun share(s: String) = startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, s), "Teilen"))

    // ------------------------------------------------------------------ Routenwahl
    private fun routeSheet() { val t = Drive.target ?: return
        val stops = Drive.stops.map { p -> row(icon(R.drawable.ic_stop_add, 18, PURPLE), text(p.name, 15f, true, lines = 1).fill(10, 8), icon(R.drawable.ic_close, 20, dim).lp(36, 36).pad(8).apply { contentDescription = "${p.name} entfernen"; tap(18) { Drive.dropStop(p) } }).apply { minimumHeight = px(38) } }
        upper.addView(row(icon(R.drawable.ic_back, 24, acc).lp(46, 46).pad(11).apply { contentDescription = "Zurück"; tap(23) { Drive.stop() } }, col(text("Mein Standort", 15f, false, dim, 1), *stops.toTypedArray(), View(this).apply { setBackgroundColor(hair) }.lp(-1, 1, t = 8, b = 8), text(t.name, 16f, true, lines = 1)).fill(6, 8), icon(R.drawable.ic_stop_add, 24, acc).lp(46, 46).pad(11).apply { contentDescription = "Zwischenstopp"; tap(23) { if (Drive.options.isNotEmpty()) stopMenu() } }).apply { on(card, 24, 6); pad(8, 12) })
        val o = Drive.options; val names = mapOf("tollRoads" to "Maut", "motorways" to "Autobahn", "ferries" to "Fähre"); val no = Store.avoid.mapNotNull { names[it] }
        panel(col(side(chip("Zwischenstopp", R.drawable.ic_stop_add, PURPLE, card2, 0) { if (o.isNotEmpty()) stopMenu() }, chip(if (no.isEmpty()) "Optionen" else "Ohne " + no.joinToString(", "), R.drawable.ic_tune, acc, card2, 0) { avoidMenu { Drive.target?.let { Drive.plan(it, true) } } }),
            if (o.isEmpty()) text(if (Drive.busy) "Route wird berechnet" else "Keine Route gefunden", 16f, false, dim).pad(0, 22) else col(*o.take(3).mapIndexed { i, r -> routeCard(r, i == Drive.pick) { if (i == Drive.pick) Drive.begin() else { Drive.choose(i); changed() } } }.toTypedArray()),
            if (o.isEmpty()) null else row(btn("Los", R.drawable.ic_nav, acc) { Store.look = if (Store.look == Look.ROUTE) Look.DRIVE else Store.look; Drive.begin() }.fill(0, 10, 54), btn("Testfahrt", R.drawable.ic_play) { Drive.begin(); Drive.simulate() }.lp(-2, 54)).lp(t = 14))) }
    private fun via(r: Route): String { val sum = LinkedHashMap<String, Double>(); r.moves.forEachIndexed { i, m -> val n = m.refs.firstOrNull() ?: m.road; if (n.isNotEmpty()) sum[n] = (sum[n] ?: 0.0) + (r.moves.getOrNull(i + 1)?.at ?: r.length) - m.at }; return sum.entries.sortedByDescending { it.value }.take(2).joinToString(" und ") { it.key }.ifEmpty { "Direkt" } }
    private fun routeCard(r: Route, on: Boolean, f: () -> Unit) = col(row(text(Units.time(r.seconds), 21f, true), text("an ${clock(r.seconds)}", 14f, false, dim).fill(8, 8), Ha.after(r.length)?.let { text("Akku $it %", 15f, true, if (it >= 15) GREEN else RED) }), text("Über ${via(r)}, ${Units.dist(r.length, Drive.imperial)}${traffic(r)}", 14f, false, dim, 2).lp(t = 2), if (!r.live) null else row(text(if (r.source == "Google") "Google Maps" else r.source, 13f, true, acc), r.rival?.let { (n, s) -> text("$n ${Units.time(s)}", 13f, false, dim).lp(-2, l = 10) }).lp(t = 3), JamBar(this, r).lp(-1, 7, t = 10)).apply { background = shape(if (on) tint(acc, 0x1C) else card2, px(22).toFloat()).apply { if (on) setStroke(px(2), acc) }; pad(16, 13); tap(22, f) }.lp(t = 10)
    private fun avoidMenu(done: () -> Unit) { val was = Store.avoid; sheet("Meiden", "Gilt, wo es eine andere Strecke gibt. Dafür ist der TomTom-Zugang nötig.") { b, d -> fun fill() { b.removeAllViews(); b.addView(group(card2, *listOf(Triple("tollRoads", "Mautstraßen", R.drawable.ic_euro), Triple("motorways", "Autobahnen", R.drawable.ic_highway), Triple("ferries", "Fähren", R.drawable.ic_map)).map { (k, n, i) -> toggle(i, n, "", ORANGE, k in Store.avoid) { on -> Store.setList("avoid", (if (on) Store.avoid + k else Store.avoid - k).toList()); fill() } }.toTypedArray())) }; fill(); d.setOnDismissListener { if (was != Store.avoid) done() } } }

    // ------------------------------------------------------------------ Navigation
    private fun navSheet() {
        round(fab(if (Store.voice) R.drawable.ic_sound else R.drawable.ic_mute, if (Store.voice) "Ton ausschalten" else "Ton einschalten") { Store.voice = !Store.voice; if (!Store.voice) Voice.stop(); changed() }, fab(R.drawable.ic_stop_add, "Zwischenstopp", PURPLE) { stopMenu() })
        val o = Drive.others; if (o.isNotEmpty()) { lower.addView(col(row(text("Andere Routen", 20f, true).fill(), dot(R.drawable.ic_close, null, 38, 20, "Schließen").apply { tap(19) { Drive.take(null) } }), *o.take(3).map { r -> routeCard(r, false) { Drive.take(r) } }.toTypedArray()).apply { on(card, 28, 8); pad(16) }); return }
        eta = text("", 27f, true); rest = text("", 15f, false, dim, 1)
        val fast = Drive.faster?.let { (_, s) -> row(dot(R.drawable.ic_flash, GREEN), col(text("${Units.time(s)} schneller", 16f, true), text("Neue Route wegen Verkehr", 14f, false, dim)).fill(12, 8), btn("Nein", h = 44) { Drive.leaveFaster() }.lp(-2, 44, r = 8), btn("Nehmen", 0, acc, h = 44) { Drive.takeFaster() }).apply { on(card, 28, 8); pad(12) }.lp(b = 10) }
        lower.addView(col(fast, row(col(eta, rest).fill(0, 8).apply { contentDescription = "Mehr zur Fahrt" }, dot(R.drawable.ic_route, null, 52, 25, "Andere Routen").apply { tap(26) { Drive.seek() } }.lp(52, 52, r = 8), dot(R.drawable.ic_close, RED, 52, 26, "Navigation beenden").apply { tap(26) { Drive.stop(); host.center() } }).apply { on(card, 32, 8); pad(20, 12, 12, 12); tap(32) { tripMenu() } }))
    }
    private fun tripMenu(): Dialog? { val n = Drive.now ?: return null; val t = Drive.target ?: return null
        return sheet("Ankunft ${clock(n.seconds)}", "${Units.time(n.seconds)}, ${Units.dist(n.left, Drive.imperial)} bis ${t.name}" + (Drive.route?.takeIf { it.live }?.let { ". Route von ${if (it.source == "Google") "Google Maps" else it.source}" } ?: "")) { b, d ->
            val g = Store.get("garage"); val e = Ha.states[g]
            b.addView(group(card2, line(R.drawable.ic_stop_add, "Zwischenstopp", if (Drive.stops.isEmpty()) "WC, Essen, Supermarkt, Tanken, Laden" else Drive.stops.joinToString(", ") { it.name }, PURPLE, go()) { d.dismiss(); stopMenu() }, line(R.drawable.ic_share, "Ankunft teilen", "Uhrzeit als Nachricht verschicken", PINK, go()) { share("Ich bin etwa um ${clock(Drive.now?.seconds ?: n.seconds)} Uhr da (${t.name}).") },
                line(R.drawable.ic_list, "Alle Abbiegungen", "", BLUE, go()) { d.dismiss(); turns() }, line(R.drawable.ic_layers, "Karte und Ansicht", Store.look.title, TEAL, go()) { d.dismiss(); layers() },
                if (!Ha.ready) null else toggle(R.drawable.ic_garage, "Garage bei Ankunft öffnen", if (e == null) "Fragt vorher nach. Erst das Tor wählen" else "${e.name}, fragt vorher nach", ORANGE, e != null && Store.flag("garage.on", false)) { on -> d.dismiss(); if (on && e == null) gate() else Store.setFlag("garage.on", on) }).lp(t = 0)) } }
    private fun gate() = choose("Welches Tor?", Ha.states.values.filter { it.domain == "cover" }.sortedBy { !it.risky }.map { Pick(it.id, it.name) }, emptyList()) { Store.set("garage", it.first()); Store.setFlag("garage.on", true); toast("Rondo Drive fragt bei der Ankunft nach") }
    private fun turns() { val r = Drive.route ?: return; val m = Drive.now?.m ?: 0.0; val l = r.moves.filter { it.at > m && it.kind != Kind.DEPART }.take(80)
        sheet("Alle Abbiegungen") { b, _ -> b.addView(group(card2, *l.map { x -> row(ImageView(this).apply { on(BLUE, 14); setImageBitmap(Art.move(x, px(40))); pad(4) }.lp(44, 44), col(text(Speech.cue(x), 16f, true, lines = 2), text("in ${Units.dist(x.at - m, Drive.imperial)}", 14f, false, dim)).fill(14)).apply { pad(14, 10) } }.toTypedArray()).lp(t = 0)) } }

    // ------------------------------------------------------------------ Karte und Ansicht
    private fun layers() = sheet("Karte") { b, _ -> fun fill() { b.removeAllViews(); val st = Store.style
        b.addView(grid(3, 12, MapHost.STYLES.map { (k, n) -> val on = k == st; col(FrameLayout(this).apply { clipToOutline = true; on(card2, 20); addView(Swatch(context, if (k == "auto") (if (dark) "dark" else "liberty") else k)); foreground = GradientDrawable().apply { cornerRadius = px(20).toFloat(); setStroke(px(if (on) 3 else 1), if (on) acc else hair) } }.lp(-1, 76, b = 6), text(n, 13f, true, if (on) acc else ink, 1).apply { gravity = Gravity.CENTER }).tap(20) { Store.style = k; host.reload(); skinned = skin(); fill() } }))
        val l = Look.values().filter { it != Look.ROUTE || Drive.route != null }; val pics = mapOf(Look.DRIVE to R.drawable.ic_nav, Look.TOP to R.drawable.ic_map, Look.NORTH to R.drawable.ic_compass, Look.ROUTE to R.drawable.ic_route); val names = mapOf(Look.DRIVE to "Fahrt", Look.TOP to "Von oben", Look.NORTH to "Norden", Look.ROUTE to "Route")
        b.addView(text("Ansicht", 16f, true).lp(t = 20, b = 10)); b.addView(segment(l.map { Triple(names[it]!!, pics[it]!!, it == Store.look) }) { i -> host.look(l[i]); fill(); changed() })
        fun set(k: String, d: Boolean = true) = { on: Boolean -> Store.setFlag(k, on); host.changed(); fill() }
        b.addView(group(card2, toggle(R.drawable.ic_jam, "Verkehr", if (Store.tomtom.isEmpty()) "Braucht den TomTom-Zugang" else "", RED, Store.traffic) { Store.traffic = it; host.reload(); skinned = skin(); fill() }, toggle(R.drawable.ic_people, "Freunde und Familie", "", PINK, Store.flag("m.people"), set("m.people")), toggle(R.drawable.ic_charge, "Ladesäulen", "", GREEN, Store.flag("m.ev", false), set("m.ev")), toggle(R.drawable.ic_camera, "Feste Blitzer", "Während der Fahrt nach Landesregel", ORANGE, Store.flag("m.cam"), set("m.cam"))).lp(t = 16))
        val ds = listOf("auto" to "Auto", "hell" to "Hell", "dunkel" to "Dunkel", "oled" to "Schwarz"); b.addView(text("Design", 16f, true).lp(t = 20, b = 10)); b.addView(segment(ds.map { (k, n) -> Triple(n, 0, k == Store.design) }) { i -> Store.design = ds[i].first; host.reload(); skinned = skin(); drawn = ""; changed(); fill() }) }; fill() }

    // ------------------------------------------------------------------ Haus
    private fun house() = "${Ha.ready}/${Ha.error}/${Store.get("tiles").hashCode()}/" + (Store.list("tiles") + Ha.ROLES.keys.map { Store.get("charge.$it") }).joinToString { Ha.states[it]?.state ?: "" }
    private fun setup(p: String) = startActivity(Intent(this, SetupActivity::class.java).putExtra("page", p))
    private fun housePage(): View { val head = row(h1("Haus").fill(), dot(R.drawable.ic_edit, null, 46, 22, "Kacheln wählen").apply { tap(23) { setup("haus") } })
        if (!Ha.ready) return col(head, invite(R.drawable.ic_home, TEAL, "Home Assistant verbinden", "Dann erscheinen hier deine Geräte und die Ladeplanung.", "Verbinden") { setup("konten") })
        val l = Store.list("tiles").mapNotNull { Ha.states[it] }
        return col(head, if (Ha.error.isEmpty()) null else text(Ha.error, 15f, false, RED).lp(b = 12), chargeCard(), if (l.isEmpty()) invite(R.drawable.ic_plus, TEAL, "Kacheln wählen", "Garage, Licht, Rollläden: Was soll hier stehen?", "Auswählen") { setup("haus") } else grid(2, 12, l.map { houseTile(it) }).lp(t = 12)) }
    private fun invite(id: Int, c: Int, t: String, s: String, b: String, f: () -> Unit) = col(row(dot(id, c, 48, 25), col(text(t, 17f, true), text(s, 14f, false, dim)).fill(14)), btn(b, 0, acc, f = f).lp(-1, 54, t = 16)).apply { on(card, 24); pad(18) }.lp(t = 12)
    private fun houseTile(e: Entity): View { val c = when { !e.on && e.state != "locked" -> null; e.domain == "light" -> 0xFFD0901A.toInt(); e.domain == "lock" -> if (e.state == "locked") GREEN else RED; e.domain == "climate" -> 0xFFE5573F.toInt(); e.domain == "cover" -> BLUE; else -> PURPLE }; val fg = if (c == null) ink else Color.WHITE
        return col(icon(House.pic(e), 27, fg).lp(27, 27), View(this).lp(1, 0, 1f), text(e.name, 16f, true, fg, 1), text(House.say(e), 14f, false, if (c == null) dim else 0xD9FFFFFF.toInt(), 1)).apply { on(c ?: card, 24); pad(15); layoutParams = LinearLayout.LayoutParams(-1, px(116)); minimumHeight = px(116); tap(24) { if (e.risky) ask("${e.name} ${if (e.state in setOf("locked", "closed")) "öffnen" else "schließen"}?", "", "Ja") { press(e) } else press(e) } } }
    private fun press(e: Entity) = Drive.back { try { Ha.tap(e); Thread.sleep(700); Ha.refresh(); Drive.ui { changed() } } catch (x: Exception) { Drive.ui { toast(x.message ?: "Das hat nicht geklappt") } } }
    private fun chargeCard(): View? { val soc = Ha.role("soc")?.state?.toDoubleOrNull(); val a = Planned.time(Ha.role("start")); val z = Planned.time(Ha.role("end")); val price = Ha.role("price"); val acts = listOfNotNull(Ha.role("now")?.let { Triple("Jetzt laden", it, card2) }, Ha.role("cheap")?.let { Triple("Wenn günstig", it, GREEN) }, Ha.role("stop")?.let { Triple("Beenden", it, card2) }).take(2)
        if (soc == null && a == null && price == null && acts.isEmpty()) return invite(R.drawable.ic_charge, GREEN, "Laden einrichten", "Akkustand, Strompreis und Ladetasten zuordnen.", "Einrichten") { setup("laden") }
        val now = System.currentTimeMillis(); val l = Ha.prices().filter { it.first > now - 3600_000 }.take(48); fun h(t: Long) = Instant.ofEpochMilli(t).atZone(ZoneId.systemDefault()).hour
        return col(row(dot(R.drawable.ic_car, GREEN), col(text(Planned.at(Ha.role("start"))?.let { "Lädt $it" } ?: if (soc != null) "Akku ${soc.toInt()} %" else "Laden", 17f, true), text(listOfNotNull(soc?.takeIf { a != null }?.let { "Akku ${it.toInt()} %" }, Planned.at(Ha.role("end"))?.let { "fertig $it" }, price?.takeIf { it.state.toDoubleOrNull() != null }?.let { "Strom jetzt ${"%.2f".format(java.util.Locale.GERMANY, it.state.toDouble())} ${it.attr.optString("unit_of_measurement")}" }).joinToString(", "), 14f, false, dim)).fill(12)),
            if (l.size < 4) null else Bars(this, l, a ?: 0, z ?: 0, if (dark) 0xFF39424F.toInt() else 0xFFD5DBE4.toInt()).lp(-1, 62, t = 14), if (l.size < 4) null else row(*(0..3).map { i -> text("${h(l[(l.size - 1) * i / 3].first)} Uhr", 12f, false, dim).let { v -> if (i == 0) v else v.apply { gravity = Gravity.END } }.fill() }.toTypedArray()).lp(t = 6),
            if (acts.isEmpty()) null else row(*acts.mapIndexed { i, (t, e, c) -> btn(t, 0, c, h = 48) { press(e); toast("$t ausgelöst") }.fill(if (i > 0) 10 else 0, 0, 48) }.toTypedArray()).lp(t = 14)).apply { on(card, 24); pad(18, 16) } }

    // ------------------------------------------------------------------ Musik
    private fun music(): String { val m = Remote.player(this); return "${Remote.allowed(this)}/${m?.let { Remote.title(it) + Remote.playing(it) + (Remote.art(it) != null) }}/${pods?.currentMediaItem?.mediaId}/${pods?.isPlaying}/${pods?.currentPosition?.div(15000)}/${Store.get("yt").hashCode()}/${Store.get("pods").hashCode()}/${fresh?.size}/$loads" }
    private var loads = 0
    private fun episodes() { if (Pods.shows().isEmpty()) { fresh = emptyList(); return }; Drive.back { val l = Pods.latest(); Drive.ui { fresh = l; changed() } } }
    private fun play(e: Episode) { val p = pods ?: return; if (p.currentMediaItem?.mediaId == e.id) { if (p.isPlaying) p.pause() else p.play(); return }; Remote.player(this)?.takeIf { Remote.playing(it) }?.transportControls?.pause(); p.setMediaItem(Pods.item(e), Pods.pos(e.id)); p.prepare(); p.play() }
    private fun musicPage(): View { val m = Remote.player(this); val p = pods?.takeIf { it.currentMediaItem != null }
        fun ctl(id: Int, n: String, big: Boolean = false, f: () -> Unit) = ImageView(this).apply { setImageResource(id); contentDescription = n; imageTintList = android.content.res.ColorStateList.valueOf(if (big) 0xFF2B1F63.toInt() else Color.WHITE); if (big) on(Color.WHITE, 31); pad(if (big) 15 else 11); tap(31, f) }.lp(if (big) 62 else 58, if (big) 62 else 58, l = 12, r = 12)
        fun now(t: String, s: String, app: String, art: View, c1: Int, c2: Int, part: Float?, vararg b: View) = col(row(art, col(text(t, 19f, true, Color.WHITE, 2), text(s, 15f, false, 0xCCFFFFFF.toInt(), 1), text(app, 13f, false, 0xB3FFFFFF.toInt()).lp(t = 5)).fill(16)), if (part == null) null else FrameLayout(this).apply { on(0x33FFFFFF, 3); addView(View(context).apply { on(Color.WHITE, 3) }, FrameLayout.LayoutParams((resources.displayMetrics.widthPixels * .8f * part).toInt(), -1)) }.lp(-1, 5, t = 16), row(*b).apply { gravity = Gravity.CENTER }.lp(t = 14)).apply { background = GradientDrawable(GradientDrawable.Orientation.TL_BR, intArrayOf(c1, c2)).apply { cornerRadius = px(28).toFloat() }; pad(18) }.lp(b = 12)
        fun art(b: android.graphics.Bitmap?, id: Int) = ImageView(this).apply { on(0x24FFFFFF, 22); clipToOutline = true; if (b != null) { scaleType = ImageView.ScaleType.CENTER_CROP; setImageBitmap(b) } else { setImageResource(id); imageTintList = android.content.res.ColorStateList.valueOf(Color.WHITE); pad(24) } }.lp(88, 88)
        val yt = if (m != null) { val t = m.transportControls; val on = Remote.playing(m); val name = try { packageManager.getApplicationLabel(packageManager.getApplicationInfo(m.packageName, 0)).toString() } catch (_: Exception) { if (m.packageName == Remote.YT) "YouTube Music" else "Musik" }; now(Remote.title(m).ifEmpty { "Musik" }, Remote.artist(m), name, art(Remote.art(m), R.drawable.ic_music), 0xFF5A3FC0.toInt(), 0xFF2B1F63.toInt(), null, ctl(R.drawable.ic_prev, "Zurück") { t.skipToPrevious() }, ctl(if (on) R.drawable.ic_pause else R.drawable.ic_play, if (on) "Pause" else "Abspielen", true) { if (on) t.pause() else t.play() }, ctl(R.drawable.ic_next, "Weiter") { t.skipToNext() }) }
            else if (!Remote.allowed(this)) invite(R.drawable.ic_music, PURPLE, "Musik hier steuern", "Android verlangt dafür den Benachrichtigungszugriff. Rondo Drive liest nur Titel und Tasten des Players.", "Freigeben") { Remote.ask(this) }
            else invite(R.drawable.ic_music, PURPLE, "Gerade läuft nichts", "Starte unten eine Playlist oder öffne YouTube Music.", "YouTube Music öffnen") { if (!Remote.start(this)) toast("YouTube Music ist nicht installiert") }
        val pod = if (p == null) null else { val i = p.mediaMetadata; val d = p.duration; now("${i.title ?: "Podcast"}", "${i.artist ?: ""}", if (d > 0) "noch ${Units.time((d - p.currentPosition) / 1000.0)}" else "Podcast", pic(i.artworkUri?.toString() ?: "", 88, 22, R.drawable.ic_podcast, 0x24FFFFFF), 0xFF2F7F74.toInt(), 0xFF173F4F.toInt(), if (d > 0) (p.currentPosition.toFloat() / d).coerceIn(0f, 1f) else null, ctl(R.drawable.ic_rew, "30 Sekunden zurück") { p.seekBack() }, ctl(if (p.isPlaying) R.drawable.ic_pause else R.drawable.ic_play, if (p.isPlaying) "Pause" else "Abspielen", true) { if (p.isPlaying) p.pause() else p.play() }, ctl(R.drawable.ic_fwd, "30 Sekunden vor") { p.seekForward() }) }
        val cs = listOf(0xFFD23B3B.toInt(), TEAL, 0xFFE08A2C.toInt(), BLUE, PURPLE, PINK)
        fun cover(n: String, id: Int, c: Int, f: () -> Unit) = col(FrameLayout(this).apply { on(c, 24); addView(icon(id, 40, Color.WHITE), FrameLayout.LayoutParams(px(40), px(40), Gravity.CENTER)) }.lp(104, 104, b = 7), text(n, 14f, true, lines = 1).lp(104)).tap(24, f).lp(-2, -2, r = 12)
        val lists = Lists.all().mapIndexed { i, l -> cover(l.name, R.drawable.ic_playlist, cs[i % cs.size]) { if (!Remote.playlist(this, l.id)) toast("YouTube Music ist nicht installiert") }.apply { setOnLongClickListener { ask("„${l.name}“ entfernen?", "In YouTube Music bleibt sie erhalten.", "Entfernen", RED) { Lists.put(Lists.all().filter { it.id != l.id }); changed() }; true } } } + cover("Hinzufügen", R.drawable.ic_plus, SLATE) { sheet("Playlist hinzufügen", "Tippe in YouTube Music bei einer Playlist auf Teilen und wähle Rondo Drive. Oder füge hier den Link ein.") { b, d -> val f = field("Link zur Playlist"); b.addView(f); b.addView(btn("Speichern", 0, acc) { if (Lists.id(f.text.toString()) != null) { d.dismiss(); take(Intent().putExtra(Intent.EXTRA_TEXT, f.text.toString())) } else toast("Das ist kein Link zu einer Playlist") }.lp(t = 12)) } }
        val eps = fresh; val pods0 = Pods.shows()
        return col(row(h1("Musik").fill(), dot(R.drawable.ic_search, null, 46, 22, "Musik suchen").apply { tap(23) { sheet("In YouTube Music suchen") { b, d -> val f = field("Titel, Künstler oder Album"); b.addView(f); b.addView(btn("Abspielen", R.drawable.ic_play, acc) { d.dismiss(); if (!Remote.search(this@DriveActivity, f.text.toString())) toast("YouTube Music ist nicht installiert") }.lp(t = 12)) } } }), pod, yt,
            h2("Meine Playlists"), side(*lists.toTypedArray()), row(text("Podcasts", 21f, true).fill(), btn("Suchen", R.drawable.ic_search, card, h = 42) { podSearch() }.lp(-2, 42)).lp(t = 24, b = 4),
            if (pods0.isEmpty()) text("Suche einen Podcast und abonniere ihn. Neue Folgen stehen dann hier.", 15f, false, dim).lp(t = 8) else side(*pods0.map { s -> col(pic(s.art, 84, 20, R.drawable.ic_podcast, TEAL), text(s.name, 13f, true, lines = 1).lp(84, t = 5)).tap(20) { podShow(s) }.lp(-2, -2, r = 10) }.toTypedArray()).lp(t = 8),
            if (pods0.isNotEmpty() && eps == null) text("Neue Folgen werden geladen", 15f, false, dim).lp(t = 14) else if (eps.isNullOrEmpty()) null else group(card, *eps.take(12).map { epRow(it) }.toTypedArray())) }
    private fun epRow(e: Episode): View { val on = pods?.currentMediaItem?.mediaId == e.id && pods?.isPlaying == true; val at = Pods.pos(e.id) / 1000; val have = Pods.file(e).exists()
        val s = listOfNotNull(if (at > 30 && e.secs > at) "Weiterhören, noch ${Units.time((e.secs - at).toDouble())}" else if (e.secs > 0) Units.time(e.secs.toDouble()) else null, if (e.date > 0) Instant.ofEpochMilli(e.date).atZone(ZoneId.systemDefault()).let { "%d.%d.".format(it.dayOfMonth, it.monthValue) } else null, if (have) "geladen" else null).joinToString(", ")
        return row(pic(e.show.art, 46, 14, R.drawable.ic_podcast, TEAL), col(text(e.title, 15f, true, lines = 2), text("${e.show.name}, $s", 13f, false, dim, 1)).fill(12, 6), icon(if (have) R.drawable.ic_delete else R.drawable.ic_download, 22, dim).lp(44, 44).pad(11).apply { contentDescription = if (have) "Download löschen" else "Für unterwegs laden"; tap(22) { if (have) { Pods.file(e).delete(); loads++; changed() } else { toast("Folge wird geladen"); Drive.back { try { Pods.load(e); Drive.ui { loads++; toast("„${e.title}“ ist geladen"); changed() } } catch (_: Exception) { Drive.ui { toast("Die Folge lässt sich gerade nicht laden") } } } } } }, dot(if (on) R.drawable.ic_pause else R.drawable.ic_play, if (on) acc else null, 44, 22, if (on) "Pause" else "Abspielen").apply { tap(22) { play(e) } }).apply { pad(14, 11) } }
    private fun podSearch() = sheet("Podcast suchen") { b, d -> val out = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }; var n = 0
        b.addView(field("Name oder Thema").apply { typed { q -> val k = ++n; if (q.length > 2) root.postDelayed({ if (k == n) Drive.back { val l = try { Pods.search(q) } catch (_: Exception) { emptyList() }; Drive.ui { if (k == n) { out.removeAllViews(); if (l.isEmpty()) out.addView(text("Nichts gefunden", 15f, false, dim).pad(4, 14)) else out.addView(group(card2, *l.map { s -> row(pic(s.art, 46, 14, R.drawable.ic_podcast, TEAL), col(text(s.name, 15f, true, lines = 2), text(s.by, 13f, false, dim, 1)).fill(12, 8), go()).apply { pad(14, 11); tap(20) { d.dismiss(); podShow(s) } } }.toTypedArray())) } } } }, 400) } }); b.addView(out) }
    private fun podShow(s: Show) = sheet(s.name, s.by) { b, d -> val have = Pods.has(s); b.addView(btn(if (have) "Nicht mehr abonnieren" else "Abonnieren", if (have) R.drawable.ic_check else R.drawable.ic_plus, if (have) card2 else acc) { Pods.flip(s); d.dismiss(); fresh = null; episodes(); changed() }); val wait = text("Folgen werden geladen", 15f, false, dim).pad(4, 16); b.addView(wait)
        Drive.back { val l = try { Pods.episodes(s) } catch (_: Exception) { null }; Drive.ui { if (l.isNullOrEmpty()) wait.text = "Die Folgen lassen sich gerade nicht laden" else { b.removeView(wait); b.addView(group(card2, *l.take(40).map { epRow(it) }.toTypedArray())) } } } }

    // ------------------------------------------------------------------ Gemerkt
    private fun savedPage(): View { fun own(k: String, n: String, id: Int, c: Int): View { val p = if (k == "home") Ha.home() else Store.spot(k); return line(id, n, p?.let { listOf(far(it), it.sub).filter { x -> x.isNotEmpty() }.joinToString(", ") } ?: "Antippen und festlegen", c, icon(R.drawable.ic_edit, 20, dim).lp(44, 44).pad(12).apply { contentDescription = "$n ändern"; tap(22) { find(k) } }) { if (p == null) find(k) else open(p.copy(name = n)) } }
        val fav = Store.places("fav"); val last = Store.places("last"); val ppl = Ha.people()
        return col(h1("Gemerkt"), group(card, own("home", "Zuhause", R.drawable.ic_home, BLUE), own("work", "Büro", R.drawable.ic_work, PURPLE), Store.spot("park")?.let { p -> line(R.drawable.ic_parking, "Hier steht dein Auto", listOf(far(p), p.sub).filter { it.isNotEmpty() }.joinToString(", "), TEAL, icon(R.drawable.ic_delete, 20, dim).lp(44, 44).pad(12).apply { contentDescription = "Parkplatz löschen"; tap(22) { Store.setSpot("park", null); changed() } }) { open(p) } } ?: line(R.drawable.ic_parking, "Parkplatz merken", "Speichert, wo du gerade bist", TEAL) { Drive.fix?.let { Store.setSpot("park", Place("Geparkt", "", it.at)); changed() } ?: toast("Der Standort fehlt noch") }).lp(t = 0),
            h2("Lieblingsorte"), if (fav.isEmpty()) text("Tippe bei einem Ort auf das Herz, dann steht er hier.", 15f, false, dim) else group(card, *fav.map { spot(it, R.drawable.ic_heart, RED, go()) }.toTypedArray()).lp(t = 0),
            if (ppl.isEmpty()) null else h2("Freunde und Familie"), if (ppl.isEmpty()) null else group(card, *ppl.map { e -> val p = Place(e.name, "Teilt den Standort", e.at!!); row(ImageView(this).apply { setImageBitmap(Art.pin(e.name.take(1).uppercase(), Art.tint(e.name), px(42))) }.lp(42, 42), col(text(e.name, 16f, true, lines = 1), text(listOfNotNull(far(p).takeIf { it.isNotEmpty() }, when (e.state) { "home" -> "zu Hause"; "not_home" -> "unterwegs"; "unknown", "unavailable" -> null; else -> e.state }).joinToString(", "), 14f, false, dim, 1)).fill(14, 8), go()).apply { pad(16, 12); tap(20) { open(p) } } }.toTypedArray()).lp(t = 0),
            if (last.isEmpty()) null else h2("Zuletzt"), if (last.isEmpty()) null else group(card, *last.map { spot(it, R.drawable.ic_history, null, go()) }.toTypedArray()).lp(t = 0)) }

    /** Nur für Bildschirmtests: einen Bildschirm gezielt zeigen. */
    fun demo(what: String, p: Place? = null, h: List<Halt>? = null) { when (what) { "start" -> { tab = 0; finding = false; near = null; place = null; stopSort = null; drawn = ""; changed() }; "search" -> { tab = 0; find("") }; "place" -> open(p!!); "stops" -> { place = null; stopMenu() }; "food" -> foodMenu(); "layers" -> layers(); "trip" -> tripMenu(); "halts" -> { stopSort = Stops.WC[0]; halts = h; host.spots = h!!.map { it.place to R.drawable.ic_wc }; host.show(h.map { it.place.at }); drawn = ""; changed() }; else -> go(what.toInt()) } }
}

/** Beschriftung und Symbole der Hauskacheln. */
object House {
    fun pic(e: Entity) = when (e.domain) { "light" -> R.drawable.ic_light; "lock" -> R.drawable.ic_lock; "cover" -> if (e.risky) R.drawable.ic_garage else R.drawable.ic_cover; "climate" -> R.drawable.ic_thermo; "script", "button", "input_button" -> R.drawable.ic_script; "scene" -> R.drawable.ic_scene; "fan" -> R.drawable.ic_fan; "media_player" -> R.drawable.ic_music; else -> R.drawable.ic_switch }
    fun say(e: Entity) = when (e.state) { "on" -> "An"; "off" -> "Aus"; "open" -> "Offen"; "closed" -> "Zu"; "locked" -> "Verriegelt"; "unlocked" -> "Offen"; "opening" -> "Öffnet"; "closing" -> "Schließt"; "unavailable" -> "Nicht erreichbar"; "unknown" -> "Unbekannt"; "heat" -> "Heizt"; "cool" -> "Kühlt"; "playing" -> "Spielt"; "paused" -> "Pause"; "idle" -> "Bereit"; else -> if (e.domain in setOf("script", "scene", "button", "input_button")) "Tippen" else e.state.ifEmpty { "Bereit" } }
}

/** Geplante Ladezeiten aus Home Assistant. */
object Planned {
    fun time(e: Entity?): Long? { val s = e?.state ?: return null; if (!Regex("^\\d{4}-\\d\\d-\\d\\d[T ]\\d\\d:\\d\\d").containsMatchIn(s) || s.take(4).toInt() < 2000) return null; val t = s.replace(' ', 'T'); return try { java.time.OffsetDateTime.parse(t).toInstant().toEpochMilli() } catch (_: Exception) { try { java.time.LocalDateTime.parse(t).atZone(ZoneId.systemDefault()).toInstant().toEpochMilli() } catch (_: Exception) { null } } }
    /** „heute 01:15“ – nur für die Zukunft. */
    fun at(e: Entity?): String? { val t = time(e) ?: return null; if (t < System.currentTimeMillis()) return null; val z = Instant.ofEpochMilli(t).atZone(ZoneId.systemDefault()); val d = java.time.temporal.ChronoUnit.DAYS.between(java.time.LocalDate.now(), z.toLocalDate()).toInt(); return (when (d) { 0 -> "heute"; 1 -> "morgen"; else -> "am %d.%d.".format(z.dayOfMonth, z.monthValue) }) + " %02d:%02d".format(z.hour, z.minute) }
}

/** Kompassnadel: rot zeigt nach Norden. */
class Compass : android.graphics.drawable.Drawable() {
    override fun draw(c: android.graphics.Canvas) { val b = bounds; val x = b.exactCenterX(); val y = b.exactCenterY(); val h = b.height() * .46f; val w = b.width() * .17f
        c.drawPath(android.graphics.Path().apply { moveTo(x, y - h); lineTo(x + w, y); lineTo(x - w, y); close() }, Art.paint(RED)); c.drawPath(android.graphics.Path().apply { moveTo(x, y + h); lineTo(x + w, y); lineTo(x - w, y); close() }, Art.paint(0xFFAAB4C0.toInt())) }
    override fun setAlpha(a: Int) { }
    override fun setColorFilter(f: android.graphics.ColorFilter?) { }
    @Deprecated("alt") override fun getOpacity() = android.graphics.PixelFormat.TRANSLUCENT
}
