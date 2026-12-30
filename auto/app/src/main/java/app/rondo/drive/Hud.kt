package app.rondo.drive

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Rect
import android.graphics.RectF
import android.view.View
import kotlin.math.max
import kotlin.math.min

/** Eigene Anzeigen über der Karte: Tempo, Schild, Spuren, Stau, Blitzer. Am Handy zusätzlich Abbiegekarte und Ankunft. */
class Hud(c: Context, private val phone: Boolean) : View(c) {
    var area = Rect()
    var dark = true
    private var sign: Bitmap? = null; private var signKey = ""
    private val bg get() = if (dark) (if (Store.design == "oled") 0xF2000000.toInt() else 0xF216191E.toInt()) else 0xF7FFFFFF.toInt()
    private val ink get() = if (dark) 0xFFF3F5F7.toInt() else 0xFF14181D.toInt()
    private val dim get() = if (dark) 0xFFA3ABB5.toInt() else 0xFF59636F.toInt()

    private fun box(c: Canvas, r: RectF, rad: Float, col: Int = bg) { c.drawRoundRect(r, rad, rad, Art.paint(col).apply { setShadowLayer(rad * .3f, 0f, rad * .1f, 0x55000000) }) }
    private fun fit(t: String, p: Paint, w: Float): String { if (p.measureText(t) <= w) return t; return android.text.TextUtils.ellipsize(t, android.text.TextPaint(p), w, android.text.TextUtils.TruncateAt.END).toString() }

    override fun onDraw(c: Canvas) {
        val a = if (area.width() > 80 && area.height() > 80) RectF(area) else RectF(0f, 0f, width.toFloat(), height.toFloat())
        val u = min(resources.displayMetrics.density, min(a.width() / 330f, a.height() / 230f)).coerceAtLeast(.6f); val g = 12 * u
        val n = Drive.now; val d = Drive; val imp = d.imperial
        var top = a.top + g; var bottom = a.bottom - g

        if (phone && n?.next != null) {
            val x = n.next; val lanes = n.lanes.isNotEmpty(); val h = (if (lanes) 146 else 98) * u; val r = RectF(a.left + g, top, a.right - g, top + h); val red = d.cam != null
            c.drawRoundRect(r, 28 * u, 28 * u, Art.paint(Color.WHITE).apply { shader = android.graphics.LinearGradient(r.left, r.top, r.right, r.bottom, if (red) 0xFFE04444.toInt() else 0xFF1F6BFF.toInt(), if (red) 0xFFB32424.toInt() else 0xFF1749C9.toInt(), android.graphics.Shader.TileMode.CLAMP); setShadowLayer(9 * u, 0f, 3 * u, 0x55000000) })
            c.drawBitmap(Art.move(x, (66 * u).toInt()), r.left + 14 * u, r.top + 16 * u, null)
            c.drawText(Units.dist(n.dist, imp), r.left + 96 * u, r.top + 47 * u, Art.text(Color.WHITE, 36 * u))
            val q = Art.text(Color.WHITE, 18 * u); c.drawText(fit(Speech.cue(x), q, r.width() - 114 * u), r.left + 96 * u, r.top + 75 * u, q)
            if (lanes) { val s = min(44 * u, (r.width() - 28 * u) / n.lanes.size); c.drawLine(r.left + 18 * u, r.top + 95 * u, r.right - 18 * u, r.top + 95 * u, Art.paint(0x33FFFFFF, u)); Art.lanes(c, n.lanes, r.centerX() - s * n.lanes.size / 2, r.top + 98 * u, s) }
            top = r.bottom + 10 * u; rail(c, a.right - g - 10 * u, top + 6 * u, 10 * u, min(a.height() * .42f, bottom - 90 * u - top), n, u)
        }
        // Im Auto zeichnet die Vorlage die Abbiegekarte; hier bleibt die Reststrecke als Leiste, rechts neben den Kartentasten.
        if (!phone && n?.next != null) rail(c, a.right - g - 88 * u, top + 70 * u, 11 * u, min(a.height() * .5f, bottom - 150 * u - top), n, u)
        // Startkachel im Auto: nächstes Ziel mit Fahrzeit, auf der frei gezeichneten Karte (Vorlagen lassen hier keine eigene Kachel zu).
        if (!phone && d.guide == null && d.options.isEmpty()) d.hint?.let { (p, route) ->
            val home = p.name == "Zuhause"; val w = min(a.width() * .42f, 430 * u); val two = Ha.role("soc") != null; val h = (if (two) 150 else 104) * u; val r = RectF(a.left + g, top, a.left + g + w, top + h)
            box(c, r, 28 * u); c.drawCircle(r.left + 44 * u, r.top + 44 * u, 27 * u, Art.paint(if (home) 0xFF1F6BFF.toInt() else 0xFF8C6BF0.toInt()))
            icon(c, if (home) R.drawable.ic_home else R.drawable.ic_work, r.left + 30 * u, r.top + 30 * u, 28 * u, Color.WHITE)
            c.drawText(if (home) "Nach Hause" else "Ins Büro", r.left + 86 * u, r.top + 38 * u, Art.text(ink, 24 * u)); c.drawText(fit(Units.time(route.seconds) + (if (route.delay >= 60) ", ${Units.time(route.delay.toDouble())} Stau" else if (route.live) ", freie Fahrt" else ""), Art.text(dim, 16 * u, false), w - 100 * u), r.left + 86 * u, r.top + 62 * u, Art.text(dim, 16 * u, false))
            if (two) { val soc = Ha.role("soc")?.state?.toDoubleOrNull()?.toInt(); c.drawLine(r.left + 20 * u, r.top + 100 * u, r.right - 20 * u, r.top + 100 * u, Art.paint(if (dark) 0xFF2A313B.toInt() else 0xFFE3E7EE.toInt(), u))
                icon(c, R.drawable.ic_car, r.left + 22 * u, r.top + 114 * u, 24 * u, dim); c.drawText(fit("Auto $soc %" + (Ha.after(route.length)?.let { ", bei Ankunft $it %" } ?: ""), Art.text(ink, 16 * u, false), w - 70 * u), r.left + 56 * u, r.top + 132 * u, Art.text(ink, 16 * u, false)) }
            top = r.bottom + 10 * u
        }

        val cam = d.cam
        if (cam != null) {
            val t = if (cam.zone) "Gefahrenzone" else "Blitzer"; val s = if (cam.zone) "Tempo prüfen" else Units.dist(cam.dist, imp); val w = 214 * u; val r = RectF(a.centerX() - w / 2, top, a.centerX() + w / 2, top + 62 * u)
            box(c, r, 31 * u, 0xFFC92F2F.toInt()); icon(c, if (cam.zone) R.drawable.ic_alert else R.drawable.ic_camera, r.left + 16 * u, r.centerY() - 15 * u, 30 * u, Color.WHITE)
            c.drawText(s, r.left + 60 * u, r.top + 28 * u, Art.text(Color.WHITE, 21 * u)); c.drawText(t, r.left + 60 * u, r.top + 49 * u, Art.text(0xFFFFDCDC.toInt(), 15 * u, false))
            if (cam.kmh > 0) round(c, r.right - 34 * u, r.centerY(), 23 * u, cam.kmh, imp); top = r.bottom + 10 * u
        } else n?.sign?.let { x ->
            val w = min(a.width() * .62f, 300 * u); val h = min(w * .34f, a.height() * .24f); val k = "${x.at}/${w.toInt()}/${d.land}"
            if (k != signKey) { signKey = k; sign = Art.sign(x, d.land, w.toInt(), h.toInt()) }
            sign?.let { c.drawBitmap(it, if (phone) a.left + g else a.right - g - it.width, top, null); top += it.height + 10 * u }
        }

        val f = d.fix
        if (f != null && (!phone || n != null || f.kmh > 5)) {
            val v = Units.speed(f.kmh, imp); val lim = d.limit; val over = lim > 0 && f.kmh > lim + 3; val w = (if (lim > 0) 142 else 86) * u; val r = RectF(a.left + g, bottom - 64 * u, a.left + g + w, bottom); box(c, r, 32 * u)
            if (lim > 0) if (imp) plate(c, r.left + 12 * u, r.top + 6 * u, 42 * u, 52 * u, lim) else round(c, r.left + 32 * u, r.centerY(), 26 * u, lim, false)
            val cx = if (lim > 0) r.left + 100 * u else r.centerX(); val p = Art.text(if (over) 0xFFFF6B60.toInt() else ink, 28 * u); p.textAlign = Paint.Align.CENTER; c.drawText("$v", cx, r.top + 35 * u, p)
            val q = Art.text(dim, 12 * u, false); q.textAlign = Paint.Align.CENTER; c.drawText(if (imp) "mph" else "km/h", cx, r.top + 51 * u, q)
        }
        val jam = n?.jam
        if (jam != null && a.width() > 300 * u) {
            val t = when { jam.cat.contains("work", true) -> "Baustelle"; jam.cat.contains("accident", true) -> "Unfall"; jam.cat.contains("clos", true) -> "Sperrung"; else -> "Stau" }
            val l1 = if (n.jamIn < 30) t else "$t in ${Units.dist(n.jamIn, imp)}"; val l2 = if (jam.delay >= 60) "plus ${Units.time(jam.delay.toDouble())}" else "stockender Verkehr"
            val p = Art.text(ink, 17 * u); val w = max(p.measureText(l1), 110 * u) + 70 * u; val e = if (phone) 74 * u else 0f; val r = RectF(a.right - g - e - w, bottom - 60 * u, a.right - g - e, bottom - 4 * u); if (r.left > a.left + g + 150 * u) { box(c, r, 20 * u)
                val dot = if (jam.level >= 3) 0xFFE5473F.toInt() else 0xFFE8902A.toInt(); c.drawCircle(r.left + 30 * u, r.centerY(), 18 * u, Art.paint(dot)); icon(c, if (t == "Stau") R.drawable.ic_jam else R.drawable.ic_alert, r.left + 19 * u, r.centerY() - 11 * u, 22 * u, Color.WHITE)
                c.drawText(l1, r.left + 58 * u, r.top + 25 * u, p); c.drawText(l2, r.left + 58 * u, r.top + 44 * u, Art.text(dim, 14 * u, false)) }
        }
        if (d.route?.source == "Google") { val p = Art.text(dim, 11 * u, false); val w = p.measureText("Google Maps") + 14 * u; val x = if (phone) a.centerX() - w / 2 else a.right - g - w; val r = RectF(x, bottom - 14 * u, x + w, bottom + 5 * u); c.drawRoundRect(r, 9 * u, 9 * u, Art.paint(bg)); c.drawText("Google Maps", r.left + 7 * u, r.bottom - 5.5f * u, p) }
        if (d.test) { val p = Art.text(Color.WHITE, 13 * u); val w = p.measureText("Testfahrt") + 20 * u; val r = RectF(a.left + g, bottom - 94 * u, a.left + g + w, bottom - 70 * u); box(c, r, 12 * u, 0xFF8C6BF0.toInt()); c.drawText("Testfahrt", r.left + 10 * u, r.top + 17 * u, p) }
    }
    /** Reststrecke als Leiste: gefahren grau, Staus farbig, das Auto als Pfeil. */
    private fun rail(c: Canvas, x: Float, y: Float, w: Float, h: Float, n: Now, u: Float) {
        val r = Drive.route ?: return; if (h < 120 * u) return; val l = r.length
        fun py(m: Double) = y + h - (h * m / l).toFloat()
        val box = RectF(x, y, x + w, y + h)
        c.drawRoundRect(RectF(x - 3 * u, y - 3 * u, x + w + 3 * u, y + h + 3 * u), w, w, Art.paint(bg)); c.save(); c.clipPath(android.graphics.Path().apply { addRoundRect(box, w / 2, w / 2, android.graphics.Path.Direction.CW) })
        c.drawRect(box, Art.paint(0xFF4B8DFF.toInt())); for (j in r.jams) if (j.level > 0) c.drawRect(x, min(py(j.to), py(j.from) - 3 * u), x + w, py(j.from), Art.paint(if (j.level >= 3) 0xFFE5473F.toInt() else 0xFFF2A33A.toInt())); c.drawRect(x, py(n.m), x + w, y + h, Art.paint(0xFF8F9BAB.toInt())); c.restore()
        val my = py(n.m).coerceIn(y + 10 * u, y + h - 10 * u); c.drawCircle(x + w / 2, my, 12 * u, Art.paint(Color.WHITE)); icon(c, R.drawable.ic_nav, x + w / 2 - 7.5f * u, my - 8 * u, 15 * u, 0xFF1F6BFF.toInt())
    }
    private fun icon(c: Canvas, id: Int, x: Float, y: Float, s: Float, col: Int) { context.getDrawable(id)?.mutate()?.run { setTint(col); setBounds(x.toInt(), y.toInt(), (x + s).toInt(), (y + s).toInt()); draw(c) } }
    private fun round(c: Canvas, x: Float, y: Float, r: Float, kmh: Int, imp: Boolean) { c.drawCircle(x, y, r, Art.paint(Color.WHITE)); c.drawCircle(x, y, r * .87f, Art.paint(0xFFD8232A.toInt(), r * .24f)); val t = "${Units.speed(kmh.toDouble(), imp)}"; val p = Art.text(0xFF111111.toInt(), r * if (t.length > 2) .72f else .92f); p.textAlign = Paint.Align.CENTER; c.drawText(t, x, y + p.textSize * .36f, p) }
    private fun plate(c: Canvas, x: Float, y: Float, w: Float, h: Float, kmh: Int) { val r = RectF(x, y, x + w, y + h); c.drawRoundRect(r, w * .12f, w * .12f, Art.paint(Color.WHITE)); r.inset(w * .06f, w * .06f); c.drawRoundRect(r, w * .1f, w * .1f, Art.paint(Color.BLACK, w * .05f))
        val p = Art.text(Color.BLACK, w * .24f); p.textAlign = Paint.Align.CENTER; c.drawText("LIMIT", x + w / 2, y + h * .33f, p); p.textSize = w * .56f; c.drawText("${Units.speed(kmh.toDouble(), true)}", x + w / 2, y + h * .82f, p) }
}
