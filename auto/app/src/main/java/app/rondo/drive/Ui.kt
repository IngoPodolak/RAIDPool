package app.rondo.drive

import android.app.Activity
import android.app.Dialog
import android.content.Context
import android.content.res.ColorStateList
import android.content.res.Configuration
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.RectF
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.os.Build
import android.text.Editable
import android.text.InputType
import android.text.TextUtils
import android.text.TextWatcher
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.HorizontalScrollView
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import okhttp3.Request

internal fun shape(c: Int, r: Float) = GradientDrawable().apply { setColor(c); cornerRadius = r }
internal const val GREEN = 0xFF2FAE66.toInt(); internal const val ORANGE = 0xFFF2A33A.toInt(); internal const val RED = 0xFFE5473F.toInt()
internal const val PURPLE = 0xFF8C6BF0.toInt(); internal const val PINK = 0xFFD2557F.toInt(); internal const val TEAL = 0xFF2F9E8F.toInt(); internal const val BLUE = 0xFF1F6BFF.toInt(); internal const val SLATE = 0xFF5D6875.toInt()

/** Bausteine der Handy-Oberfläche: Farben, Karten, Zeilen, Knöpfe und Blätter von unten. Maße in dp. */
abstract class Ui : Activity() {
    protected var dark = false; private set
    protected var bg = 0; protected var card = 0; protected var card2 = 0; protected var ink = 0; protected var dim = 0; protected var acc = 0; protected var hair = 0
    protected fun night() = resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES
    protected fun colors() {
        dark = Store.dark(night()); val oled = Store.design == "oled"
        fun c(l: Long, d: Long) = (if (dark) d else l).toInt()
        bg = c(0xFFF2F4F8, if (oled) 0xFF000000 else 0xFF0B0E13); card = c(0xFFFFFFFF, if (oled) 0xFF0C0E12 else 0xFF171B22); card2 = c(0xFFEEF1F6, if (oled) 0xFF1A1E25 else 0xFF232932)
        ink = c(0xFF10151C, 0xFFF2F5F8); dim = c(0xFF5D6875, 0xFF9AA5B3); acc = c(0xFF1F6BFF, 0xFF4B8DFF); hair = c(0xFFE3E7EE, 0xFF262D37)
        if (Build.VERSION.SDK_INT >= 30) { val b = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS or WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS; window.decorView.windowInsetsController?.setSystemBarsAppearance(if (dark) 0 else b, b) }
        else @Suppress("DEPRECATION") { window.decorView.systemUiVisibility = View.SYSTEM_UI_FLAG_LAYOUT_STABLE or View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN or View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION or if (dark) 0 else View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR or View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR }
    }
    protected fun edge() { if (Build.VERSION.SDK_INT >= 30) window.setDecorFitsSystemWindows(false) }
    /** Systemleisten oben und unten; unten zählt auch die Tastatur. */
    protected fun insets(i: WindowInsets): IntArray = if (Build.VERSION.SDK_INT >= 30) { val s = i.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout()); intArrayOf(s.top, s.bottom, maxOf(s.bottom, i.getInsets(WindowInsets.Type.ime()).bottom)) } else @Suppress("DEPRECATION") intArrayOf(i.systemWindowInsetTop, i.stableInsetBottom, i.systemWindowInsetBottom)

    fun px(d: Int) = (d * resources.displayMetrics.density).toInt()
    protected fun tint(c: Int, a: Int) = (c and 0xFFFFFF) or (a shl 24)
    protected fun toast(s: String) = Toast.makeText(this, s, Toast.LENGTH_LONG).show()

    protected fun <T : View> T.lp(w: Int = -1, h: Int = -2, g: Float = 0f, l: Int = 0, t: Int = 0, r: Int = 0, b: Int = 0): T { fun s(x: Int) = if (x > 0) px(x) else x
        layoutParams = LinearLayout.LayoutParams(s(w), s(h), g).apply { setMargins(px(l), px(t), px(r), px(b)) }; return this }
    /** Nimmt in einer Zeile den restlichen Platz ein. */
    protected fun <T : View> T.fill(l: Int = 0, r: Int = 0, h: Int = -2): T = lp(0, h, 1f, l = l, r = r)
    protected fun <T : View> T.pad(l: Int, t: Int = l, r: Int = l, b: Int = t): T { setPadding(px(l), px(t), px(r), px(b)); return this }
    protected fun <T : View> T.on(c: Int, r: Int = 24, up: Int = 0): T { background = shape(c, px(r).toFloat()); if (up > 0) elevation = px(up).toFloat(); return this }
    protected fun <T : View> T.tap(r: Int = 24, f: () -> Unit): T { foreground = RippleDrawable(ColorStateList.valueOf(0x33808A99), null, shape(Color.WHITE, px(r).toFloat())); setOnClickListener { f() }; return this }

    protected fun col(vararg v: View?) = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; v.forEach { if (it != null) addView(it, it.layoutParams ?: LinearLayout.LayoutParams(-1, -2)) } }
    protected fun row(vararg v: View?) = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; isBaselineAligned = false; v.forEach { if (it != null) addView(it, it.layoutParams ?: LinearLayout.LayoutParams(-2, -2)) } }
    protected fun side(vararg v: View?) = HorizontalScrollView(this).apply { isHorizontalScrollBarEnabled = false; clipToPadding = false; addView(row(*v)) }
    protected fun text(t: CharSequence, s: Float = 15f, bold: Boolean = false, c: Int = ink, lines: Int = 0) = TextView(this).apply { text = t; textSize = s; setTextColor(c); typeface = android.graphics.Typeface.create("sans-serif-medium", if (bold) android.graphics.Typeface.BOLD else android.graphics.Typeface.NORMAL).takeIf { bold } ?: android.graphics.Typeface.DEFAULT; if (lines > 0) { maxLines = lines; ellipsize = TextUtils.TruncateAt.END } }
    protected fun h1(t: String) = text(t, 30f, true).lp(b = 14)
    protected fun h2(t: String) = text(t, 21f, true).lp(t = 24, b = 10)
    protected fun icon(id: Int, s: Int = 22, c: Int = ink) = ImageView(this).apply { setImageResource(id); imageTintList = ColorStateList.valueOf(c); importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO }.lp(s, s)
    protected fun dot(id: Int, c: Int? = null, s: Int = 42, i: Int = 22, name: String = "") = ImageView(this).apply { setImageResource(id); imageTintList = ColorStateList.valueOf(if (c == null) ink else Color.WHITE); on(c ?: card2, s / 2); val p = px((s - i) / 2); setPadding(p, p, p, p); if (name.isNotEmpty()) contentDescription = name }.lp(s, s)
    protected fun fab(id: Int, name: String, c: Int = ink, f: () -> Unit) = ImageView(this).apply { setImageResource(id); imageTintList = ColorStateList.valueOf(c); contentDescription = name; on(card, 26, 5); val p = px(14); setPadding(p, p, p, p); tap(26, f) }.lp(52, 52, b = 10)
    protected fun btn(t: String, id: Int = 0, c: Int = card2, fg: Int = if (c == card2 || c == card) ink else Color.WHITE, h: Int = 54, f: () -> Unit) = row(if (id != 0) icon(id, 20, fg).lp(20, 20, r = if (t.isEmpty()) 0 else 9) else null, if (t.isEmpty()) null else text(t, if (h < 50) 15f else 16f, true, fg, 1)).apply { gravity = Gravity.CENTER; on(c, h / 2); minimumHeight = px(h); pad(if (t.isEmpty()) 0 else 16, 0); isFocusable = true; tap(h / 2, f) }
    protected fun chip(t: String, id: Int, c: Int, back: Int = card, up: Int = 3, f: (() -> Unit)? = null) = row(icon(id, 20, c).lp(20, 20, r = 7), text(t, 14f, true)).apply { on(back, 20, up); minimumHeight = px(40); pad(12, 0, 15, 0); f?.let { tap(20, it) } }.lp(-2, 40, r = 8)
    protected fun switch(on: Boolean) = object : View(this) { override fun onDraw(c: Canvas) { val h = height.toFloat(); c.drawRoundRect(RectF(0f, 0f, width.toFloat(), h), h / 2, h / 2, Art.paint(if (on) acc else if (dark) 0xFF3A424E.toInt() else 0xFFC9D0DA.toInt())); c.drawCircle(if (on) width - h / 2 else h / 2, h / 2, h * .37f, Art.paint(Color.WHITE)) } }.lp(50, 30)
    protected fun go() = icon(R.drawable.ic_chevron, 20, dim)
    protected fun line(id: Int, t: String, s: String = "", c: Int? = null, end: View? = null, f: (() -> Unit)? = null) = row(dot(id, c), col(text(t, 16f, true, lines = 2), if (s.isEmpty()) null else text(s, 14f, false, dim, 3)).fill(14, 10), end).apply { pad(16, 12); if (f != null) tap(20, f) }
    protected fun toggle(id: Int, t: String, s: String, c: Int, on: Boolean, f: (Boolean) -> Unit) = line(id, t, s, c, switch(on)) { f(!on) }.apply { contentDescription = "$t, ${if (on) "an" else "aus"}. $s" }
    /** Zusammengehörige Zeilen in einer Karte. */
    protected fun group(back: Int, vararg v: View?) = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; on(back, 24); clipToOutline = true
        v.filterNotNull().forEachIndexed { i, x -> if (i > 0) addView(View(context).apply { setBackgroundColor(hair) }, LinearLayout.LayoutParams(-1, px(1)).apply { marginStart = px(72); marginEnd = px(16) }); addView(x, LinearLayout.LayoutParams(-1, -2)) } }.lp(t = 12)
    protected fun grid(n: Int, gap: Int, l: List<View>) = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL
        l.chunked(n).forEachIndexed { i, r -> addView(LinearLayout(context).apply { for (j in 0 until n) addView(r.getOrNull(j) ?: View(context), LinearLayout.LayoutParams(0, -2, 1f).apply { if (j > 0) marginStart = px(gap) }) }, LinearLayout.LayoutParams(-1, -2).apply { if (i > 0) topMargin = px(gap) }) } }
    protected fun segment(l: List<Triple<String, Int, Boolean>>, f: (Int) -> Unit) = row(*l.mapIndexed { i, (n, id, on) -> val c = if (on) acc else dim; col(if (id == 0) null else icon(id, 24, c).lp(24, 24, b = 4), text(n, 13f, true, if (on) acc else ink, 1).lp(-2)).apply { gravity = Gravity.CENTER; pad(0, 10); if (on) on(card, 18, 1); tap(18) { f(i) } }.fill() }.toTypedArray()).apply { on(card2, 22); pad(5) }
    protected fun field(h: String, v: String = "", secret: Boolean = false, num: Boolean = false) = EditText(this).apply { hint = h; setText(v); setTextColor(ink); setHintTextColor(dim); textSize = 16f; on(card2, 18); pad(16, 14); setSingleLine()
        inputType = if (secret) InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD else if (num) InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_FLAG_DECIMAL else InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS; typeface = android.graphics.Typeface.DEFAULT }
    protected fun EditText.typed(f: (String) -> Unit) = addTextChangedListener(object : TextWatcher { override fun afterTextChanged(s: Editable) = f(s.toString().trim()); override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) { }; override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) { } })
    protected fun scroll(v: View, max: Int = Int.MAX_VALUE) = object : ScrollView(this) { override fun onMeasure(w: Int, h: Int) { val m = if (max == Int.MAX_VALUE) h else View.MeasureSpec.makeMeasureSpec(minOf(max, if (View.MeasureSpec.getMode(h) == View.MeasureSpec.UNSPECIFIED) max else View.MeasureSpec.getSize(h)), View.MeasureSpec.AT_MOST); super.onMeasure(w, m) } }.apply { isVerticalScrollBarEnabled = false; overScrollMode = View.OVER_SCROLL_NEVER; addView(v, FrameLayout.LayoutParams(-1, -2)) }

    // ------------------------------------------------------------------ Blätter von unten
    protected fun sheet(title: String, sub: String = "", fill: (LinearLayout, Dialog) -> Unit): Dialog {
        val d = Dialog(this, android.R.style.Theme_Translucent_NoTitleBar); val box = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        val head = row(col(text(title, 22f, true, lines = 2), if (sub.isEmpty()) null else text(sub, 14f, false, dim).lp(t = 3)).fill(0, 12), dot(R.drawable.ic_close, null, 38, 20, "Schließen").apply { tap(19) { d.dismiss() } }).lp(b = 14)
        val all = col(View(this).apply { on(hair, 2) }.lp(38, 4, b = 14).apply { (layoutParams as LinearLayout.LayoutParams).gravity = Gravity.CENTER_HORIZONTAL }, head, box).pad(20, 9, 20, 20)
        val s = scroll(all, (resources.displayMetrics.heightPixels * .86).toInt()).apply { background = GradientDrawable().apply { setColor(card); val r = px(30).toFloat(); cornerRadii = floatArrayOf(r, r, r, r, 0f, 0f, 0f, 0f) }; isClickable = true }
        val root = FrameLayout(this).apply { addView(s, FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM)); setOnClickListener { d.dismiss() }; setOnApplyWindowInsetsListener { _, i -> val n = insets(i); setPadding(0, n[0], 0, if (n[2] > n[1]) n[2] else 0); all.setPadding(px(20), px(9), px(20), px(20) + if (n[2] > n[1]) 0 else n[1]); i } }
        fill(box, d); d.setContentView(root, ViewGroup.LayoutParams(-1, -1))
        d.window?.run { setLayout(-1, -1); setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT)); addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND); setDimAmount(.4f); setWindowAnimations(android.R.style.Animation_InputMethod); addFlags(WindowManager.LayoutParams.FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS); @Suppress("DEPRECATION") run { statusBarColor = Color.TRANSPARENT; navigationBarColor = Color.TRANSPARENT; if (Build.VERSION.SDK_INT >= 29) isNavigationBarContrastEnforced = false }; attributes = attributes.apply { if (Build.VERSION.SDK_INT >= 28) layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES }; if (Build.VERSION.SDK_INT >= 30) setDecorFitsSystemWindows(false) else @Suppress("DEPRECATION") setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE) }
        if (!isFinishing) d.show(); return d
    }
    protected fun ask(t: String, s: String, yes: String, c: Int = acc, f: () -> Unit) = sheet(t, s) { b, d -> b.addView(row(btn("Abbrechen") { d.dismiss() }.fill(0, 10, 54), btn(yes, 0, c) { d.dismiss(); f() }.fill(0, 0, 54)).lp(t = 6)) }
    class Pick(val id: String, val name: String, val sub: String = "")
    /** Auswahl mit Suche, sobald die Liste länger ist. Bei Mehrfachauswahl gilt sie sofort. */
    protected fun choose(t: String, all: List<Pick>, now: Collection<String>, many: Boolean = false, end: () -> Unit = { }, f: (List<String>) -> Unit) { val on = now.toMutableList(); val sorted = if (all.size > 12) all.sortedBy { it.id !in now } else all
        sheet(t, if (many) "Mehrere möglich" else "") { b, d -> val list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
            fun fill(q: String) { list.removeAllViews(); val l = sorted.filter { q.isEmpty() || it.name.contains(q, true) || it.id.contains(q, true) }
                for (x in l.take(60)) { val sel = x.id in on; list.addView(row(col(text(x.name, 16f, sel, if (sel) acc else ink, 2), if (x.sub.isEmpty()) null else text(x.sub, 13f, false, dim, 1)).fill(0, 10), if (sel) icon(R.drawable.ic_check, 22, acc) else null).apply { minimumHeight = px(54); pad(6, 8); tap(16) { if (many) { if (sel) on -= x.id else on += x.id; f(on.distinct()); fill(q) } else { d.dismiss(); f(listOf(x.id)) } } }) }
                if (l.size > 60) list.addView(text("${l.size - 60} weitere, bitte suchen", 14f, false, dim).pad(6, 12)); if (l.isEmpty()) list.addView(text("Nichts gefunden", 15f, false, dim).pad(6, 12)) }
            if (all.size > 12) b.addView(field("Suchen").apply { typed { fill(it) } }.lp(b = 8)); fill(""); b.addView(list); if (many) b.addView(btn("Fertig", 0, acc) { d.dismiss() }.lp(t = 12)); d.setOnDismissListener { end() } } }

    // ------------------------------------------------------------------ Bilder
    protected fun pic(url: String, s: Int, r: Int, id: Int, c: Int) = ImageView(this).apply { on(c, r); clipToOutline = true; setImageResource(id); imageTintList = ColorStateList.valueOf(Color.WHITE); val p = px(s / 4); setPadding(p, p, p, p); if (url.startsWith("http")) Pics.get(url) { b -> if (b != null) { imageTintList = null; setPadding(0, 0, 0, 0); scaleType = ImageView.ScaleType.CENTER_CROP; setImageBitmap(b) } } }.lp(s, s)
}

private object Pics {
    private val mem = object : android.util.LruCache<String, Bitmap>(24_000_000) { override fun sizeOf(k: String, v: Bitmap) = v.byteCount }; private val pool = java.util.concurrent.Executors.newFixedThreadPool(2)
    fun get(u: String, f: (Bitmap?) -> Unit) { mem.get(u)?.let { f(it); return }
        pool.execute { val b = try { Net.http.newCall(Request.Builder().url(u).build()).execute().use { r -> val x = r.body!!.bytes(); val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }; BitmapFactory.decodeByteArray(x, 0, x.size, o); BitmapFactory.decodeByteArray(x, 0, x.size, BitmapFactory.Options().apply { inSampleSize = maxOf(1, o.outWidth / 300) }) } } catch (_: Exception) { null }; if (b != null) mem.put(u, b); Drive.ui { f(b) } } }
}

/** Verkehr auf der ganzen Strecke als farbiger Balken. */
class JamBar(c: Context, private val r: Route) : View(c) {
    override fun onDraw(c: Canvas) { val h = height.toFloat(); val w = width.toFloat(); c.clipPath(android.graphics.Path().apply { addRoundRect(RectF(0f, 0f, w, h), h / 2, h / 2, android.graphics.Path.Direction.CW) }); c.drawColor(if (r.source == "TomTom") 0xFF33B56B.toInt() else 0xFF4B8DFF.toInt()); val l = r.length
        for (j in r.jams) if (j.level > 0) c.drawRect((w * j.from / l).toFloat(), 0f, maxOf((w * j.to / l).toFloat(), (w * j.from / l).toFloat() + h), h, Art.paint(if (j.level >= 3) RED else ORANGE)) }
}
/** Strompreise der nächsten Stunden; der geplante Ladezeitraum ist grün. */
class Bars(c: Context, private val l: List<Pair<Long, Double>>, private val from: Long, private val to: Long, private val idle: Int) : View(c) {
    override fun onDraw(c: Canvas) { if (l.isEmpty()) return; val g = resources.displayMetrics.density * (if (l.size > 40) 1 else 3); val w = (width - g * (l.size - 1)) / l.size; val hi = l.maxOf { it.second }; val lo = minOf(0.0, l.minOf { it.second }); val s = (hi - lo).takeIf { it > 0 } ?: 1.0
        l.forEachIndexed { i, (t, p) -> val h = maxOf(height * ((p - lo) / s).toFloat(), g * 2); val x = i * (w + g); c.drawRoundRect(RectF(x, height - h, x + w, height.toFloat()), w * .35f, w * .35f, Art.paint(if (t in from until to) GREEN else idle)) } }
}
/** Verkleinerte Muster der Kartenstile. */
class Swatch(c: Context, private val s: String) : View(c) {
    override fun onDraw(c: Canvas) { val u = width / 84f; val v = when (s) { "bright" -> longArrayOf(0xFFE6F0DC, 0xFFFFFFFF, 0xFFFF9F5A, 0xFF7FC3EA); "positron" -> longArrayOf(0xFFF4F4F5, 0xFFFFFFFF, 0xFFDFE2E6, 0xFFDFE6EC); "dark" -> longArrayOf(0xFF141A24, 0xFF36435A, 0xFF5A78AD, 0xFF0B2F4C); "fiord" -> longArrayOf(0xFF45516E, 0xFF5F6E90, 0xFF8796B8, 0xFF38435C); else -> longArrayOf(0xFFEDF0EE, 0xFFFFFFFF, 0xFFFFD27A, 0xFFB3D3E6) }
        c.drawColor(v[0].toInt()); c.scale(u, u); fun p(i: Int, w: Float, f: android.graphics.Path.() -> Unit) = c.drawPath(android.graphics.Path().apply(f), Art.paint(v[i].toInt(), w))
        p(3, 13f) { moveTo(-5f, 60f); quadTo(30f, 40f, 40f, -8f) }; p(1, 5f) { moveTo(0f, 20f); lineTo(84f, 50f); moveTo(50f, 0f); lineTo(30f, 90f); moveTo(0f, 76f); lineTo(84f, 70f) }; p(2, 8f) { moveTo(10f, 90f); quadTo(50f, 50f, 88f, 14f) } }
}
