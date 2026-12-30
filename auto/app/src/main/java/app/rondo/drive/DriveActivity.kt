package app.rondo.drive

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.Rect
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.view.WindowInsets
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.Button
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast

internal fun Activity.px(d: Int) = (d * resources.displayMetrics.density).toInt()
internal fun shape(c: Int, r: Float) = GradientDrawable().apply { setColor(c); cornerRadius = r }
internal fun Activity.button(t: String, c: Int = 0xFF23272E.toInt(), f: () -> Unit) = Button(this).apply { text = t; isAllCaps = false; textSize = 16f; setTextColor(Color.WHITE); background = shape(c, px(26).toFloat()); stateListAnimator = null; minHeight = px(52); setPadding(px(18), 0, px(18), 0); setOnClickListener { f() } }

/** Handy-Ansicht: dieselbe Karte und Zielführung wie im Auto, dazu eine Testfahrt. */
class DriveActivity : Activity(), Drive.View {
    private lateinit var host: MapHost; private lateinit var find: EditText; private lateinit var list: LinearLayout; private lateinit var scroll: ScrollView; private lateinit var bar: LinearLayout
    private lateinit var needle: android.widget.ImageView; private var sensor: android.hardware.SensorManager? = null
    private var top = 0; private var foot = 0; private var hits: List<Place> = emptyList(); private var drawn = ""

    override fun onCreate(b: Bundle?) {
        super.onCreate(b); val root = FrameLayout(this)
        host = MapHost(this, true, night()); root.addView(host.view)
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        find = EditText(this).apply { hint = "Wohin?"; setSingleLine(); imeOptions = EditorInfo.IME_ACTION_SEARCH; textSize = 18f; setTextColor(Color.WHITE); setHintTextColor(0xFFA3ABB5.toInt()); background = shape(0xF216191E.toInt(), px(27).toFloat()); setPadding(px(22), 0, px(22), 0); minHeight = px(54)
            setOnEditorActionListener { _, _, _ -> search(); true }; setOnFocusChangeListener { _, on -> if (on) { hits = emptyList(); show(true) } } }
        list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; background = shape(0xF216191E.toInt(), px(22).toFloat()); setPadding(px(8), px(6), px(8), px(6)) }
        scroll = ScrollView(this).apply { addView(list); visibility = View.GONE }
        col.addView(find, LinearLayout.LayoutParams(-1, -2)); col.addView(scroll, LinearLayout.LayoutParams(-1, -2).apply { topMargin = px(8) })
        root.addView(col, FrameLayout.LayoutParams(-1, -2)); bar = LinearLayout(this).apply { gravity = Gravity.CENTER }; root.addView(bar, FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM))
        needle = android.widget.ImageView(this).apply { setImageDrawable(Compass()); background = shape(0xF216191E.toInt(), px(24).toFloat()); contentDescription = "Nach Norden ausrichten"; setPadding(px(9), px(9), px(9), px(9)); setOnClickListener { host.north() } }
        root.addView(needle, FrameLayout.LayoutParams(px(48), px(48), Gravity.END or Gravity.CENTER_VERTICAL).apply { marginEnd = px(12) })
        host.moved = { needle.rotation = -host.bearing.toFloat(); val f = "${host.follow}"; if (f != followed) { followed = f; root.post { changed() } } }
        host.held = { p -> AlertDialog.Builder(this).setTitle("Hierhin fahren?").setPositiveButton("Route") { _, _ -> Drive.plan(Place("Gewählter Punkt", "", p)) }.setNegativeButton("Nein", null).show() }
        root.setOnApplyWindowInsetsListener { _, i -> if (Build.VERSION.SDK_INT >= 30) { val s = i.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout()); top = s.top; foot = s.bottom } else @Suppress("DEPRECATION") { top = i.systemWindowInsetTop; foot = i.systemWindowInsetBottom }
            col.setPadding(px(12), top + px(10), px(12), 0); bar.setPadding(px(12), 0, px(12), foot + px(12)); fit(); i }
        setContentView(root); if (Build.VERSION.SDK_INT >= 30) window.setDecorFitsSystemWindows(false)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); root.addOnLayoutChangeListener { _, l, t, r, bo, ol, ot, or, ob -> if (r - l != or - ol || bo - t != ob - ot) root.post { fit() } }
        val need = listOfNotNull(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION, if (Build.VERSION.SDK_INT >= 33) Manifest.permission.POST_NOTIFICATIONS else null).filter { checkSelfPermission(it) != 0 }
        if (need.isNotEmpty() && !intent.getBooleanExtra("still", false)) requestPermissions(need.toTypedArray(), 1)
        Drive.add(this); take(intent); changed(); if (!intent.getBooleanExtra("still", false)) Updater.check(this, false)
    }
    private var followed = ""
    private fun night() = resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES
    private fun fit() { val v = host.view; if (v.width > 0) host.area(Rect(0, top, v.width, v.height - foot - px(68))) }
    override fun onRequestPermissionsResult(c: Int, p: Array<out String>, r: IntArray) { Drive.start() }
    override fun onNewIntent(i: Intent) { super.onNewIntent(i); take(i) }
    private fun take(i: Intent) { val s = i.dataString ?: i.getStringExtra(Intent.EXTRA_TEXT) ?: return; val p = Places.link(s); if (p != null) Drive.plan(p) else { find.setText(s.take(120)); search() } }
    override fun onConfigurationChanged(c: Configuration) { super.onConfigurationChanged(c); host.theme(night()) }
    override fun onStart() { super.onStart(); host.resume(); if (seen.isNotEmpty() && seen != skin()) host.reload(); seen = skin()
        sensor = getSystemService(android.hardware.SensorManager::class.java).also { m -> m.getDefaultSensor(android.hardware.Sensor.TYPE_ROTATION_VECTOR)?.let { m.registerListener(turn, it, 200000) } } }
    private var seen = ""; private fun skin() = "${Store.design}/${Store.style}/${Store.traffic}/${Store.tomtom.hashCode()}"
    private val turn = object : android.hardware.SensorEventListener { private val r = FloatArray(9); private val o = FloatArray(3)
        override fun onSensorChanged(e: android.hardware.SensorEvent) { android.hardware.SensorManager.getRotationMatrixFromVector(r, e.values); android.hardware.SensorManager.getOrientation(r, o)
            @Suppress("DEPRECATION") val screen = windowManager.defaultDisplay.rotation * 90; Drive.compass((Math.toDegrees(o[0].toDouble()) + screen + 360) % 360) }
        override fun onAccuracyChanged(s: android.hardware.Sensor?, a: Int) { } }
    override fun onStop() { sensor?.unregisterListener(turn); host.pause(); super.onStop() }
    override fun onDestroy() { Drive.remove(this); host.destroy(); super.onDestroy() }
    @Deprecated("alt") override fun onBackPressed() { if (scroll.visibility == View.VISIBLE) show(false) else if (Drive.options.isNotEmpty()) Drive.stop() else @Suppress("DEPRECATION") super.onBackPressed() }

    private fun search() { val q = find.text.toString().trim(); if (q.length < 2) return; Drive.back { val r = Places.search(q, Drive.fix?.at); Drive.ui { hits = r; if (r.isEmpty()) Toast.makeText(this, "Nichts gefunden", Toast.LENGTH_SHORT).show(); show(true) } } }
    private fun show(on: Boolean) {
        list.removeAllViews(); val f = Drive.fix?.at
        val l = if (hits.isNotEmpty()) hits else listOfNotNull(Ha.home()) + Store.places("fav") + Store.places("last") + Ha.people().take(8).map { Place(it.name, "Teilt den Standort", it.at!!) }
        for (p in l.take(20)) list.addView(TextView(this).apply { text = p.name + "\n" + listOf(if (f != null) Units.dist(Geo.dist(f, p.at), Drive.imperial) else "", p.sub).filter { it.isNotEmpty() }.joinToString(", "); textSize = 16f; setTextColor(Color.WHITE); setPadding(px(14), px(10), px(14), px(10))
            setOnClickListener { show(false); Drive.plan(p) }; setOnLongClickListener { val fav = Store.places("fav"); val has = fav.any { it.at == p.at }; Store.setPlaces("fav", if (has) fav.filter { it.at != p.at } else fav + p); Toast.makeText(this@DriveActivity, if (has) "Favorit entfernt" else "Als Favorit gespeichert", Toast.LENGTH_SHORT).show(); true } })
        scroll.visibility = if (on && l.isNotEmpty()) View.VISIBLE else View.GONE
        if (!on) { find.clearFocus(); getSystemService(InputMethodManager::class.java).hideSoftInputFromWindow(find.windowToken, 0) }
    }
    private fun looks() { val l = Look.values().filter { it != Look.ROUTE || Drive.route != null }
        AlertDialog.Builder(this).setTitle("Ansicht").setSingleChoiceItems(l.map { it.title }.toTypedArray(), l.indexOf(Store.look)) { d, i -> d.dismiss(); host.look(l[i]); drawn = ""; changed() }.show() }
    override fun changed() {
        if (Drive.note.isNotEmpty()) { Toast.makeText(this, Drive.note, Toast.LENGTH_LONG).show(); Drive.said() }
        val on = Drive.guide != null; val o = Drive.options; find.visibility = if (on) View.GONE else View.VISIBLE; if (on) scroll.visibility = View.GONE
        val key = "$on/${o.size}/${Drive.pick}/${Drive.busy}/${Drive.test}/${Drive.faster?.second}/${Store.voice}/${host.follow}/${Store.look}"; if (key == drawn) return; drawn = key; bar.removeAllViews()
        fun add(b: View, w: Float = 0f) = bar.addView(b, LinearLayout.LayoutParams(if (w > 0) 0 else -2, px(52), w).apply { marginStart = px(4); marginEnd = px(4) })
        val blue = 0xFF2F6FE0.toInt()
        when {
            Drive.faster != null -> { add(button("${Units.time(Drive.faster!!.second)} schneller nehmen", blue) { Drive.takeFaster() }, 1f); add(button("Nein") { Drive.leaveFaster() }) }
            on -> { add(button("Beenden") { Drive.stop() }, 1f); add(button(if (Store.voice) "Ton aus" else "Ton an") { Store.voice = !Store.voice; drawn = ""; changed() }, 1f); add(if (host.follow || Store.look == Look.ROUTE) button("Ansicht") { looks() } else button("Zentrieren", blue) { host.center() }, 1f) }
            o.isNotEmpty() -> { val r = o[Drive.pick]; if (o.size > 1) add(button("Route ${Drive.pick + 1} von ${o.size}") { Drive.choose((Drive.pick + 1) % o.size); changed() }); add(button("Test") { Drive.begin(); Drive.simulate() }); add(button("${Units.time(r.seconds)}, los", blue) { Drive.begin() }, 1f) }
            Drive.busy -> add(button("Route wird berechnet") { }, 1f)
            else -> { add(if (host.follow) button("Ansicht") { looks() } else button("Zentrieren", blue) { host.center() }, 1f); add(button("Einstellungen") { startActivity(Intent(this, SetupActivity::class.java)) }, 1f) }
        }
    }
}

/** Kompassnadel: rot zeigt nach Norden. */
class Compass : android.graphics.drawable.Drawable() {
    override fun draw(c: android.graphics.Canvas) { val b = bounds; val x = b.exactCenterX(); val y = b.exactCenterY(); val h = b.height() * .46f; val w = b.width() * .17f
        c.drawPath(android.graphics.Path().apply { moveTo(x, y - h); lineTo(x + w, y); lineTo(x - w, y); close() }, Art.paint(0xFFE5473F.toInt())); c.drawPath(android.graphics.Path().apply { moveTo(x, y + h); lineTo(x + w, y); lineTo(x - w, y); close() }, Art.paint(0xFFE8ECF1.toInt())) }
    override fun setAlpha(a: Int) { }
    override fun setColorFilter(f: android.graphics.ColorFilter?) { }
    @Deprecated("alt") override fun getOpacity() = android.graphics.PixelFormat.TRANSLUCENT
}
