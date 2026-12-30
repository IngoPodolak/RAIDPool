package app.rondo.drive

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.Shader
import android.graphics.Typeface
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.sin

/** Selbst gezeichnete Bilder: Abbiegepfeile, Spuren, Schilder und die Kreuzungsansicht. */
object Art {
    const val BLUE = 0xFF1F5FC4.toInt(); const val YELLOW = 0xFFF7C600.toInt(); const val GREEN = 0xFF0B6B3A.toInt()
    fun paint(c: Int, w: Float = 0f) = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = c; if (w > 0) { style = Paint.Style.STROKE; strokeWidth = w; strokeCap = Paint.Cap.ROUND; strokeJoin = Paint.Join.ROUND } }
    fun text(c: Int, s: Float, bold: Boolean = true) = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = c; textSize = s; typeface = Typeface.create("sans-serif-medium", if (bold) Typeface.BOLD else Typeface.NORMAL) }

    private fun angle(d: Dir) = when (d) { Dir.UTURN_L -> -180f; Dir.SHARP_L -> -135f; Dir.LEFT -> -90f; Dir.SLIGHT_L -> -40f; Dir.STRAIGHT -> 0f; Dir.SLIGHT_R -> 40f; Dir.RIGHT -> 90f; Dir.SHARP_R -> 135f; Dir.UTURN_R -> 180f }

    /** Ein Pfeil im Feld s × s: Schaft von unten, dann in Richtung a (Grad, 0 = geradeaus). */
    fun arrow(c: Canvas, x: Float, y: Float, s: Float, a: Float, p: Paint, stem: Boolean = true) {
        val u = s / 24f; val w = 3.2f * u; p.style = Paint.Style.STROKE; p.strokeWidth = w; p.strokeJoin = Paint.Join.ROUND; p.strokeCap = Paint.Cap.ROUND
        val path = Path(); val tipX: Float; val tipY: Float; val dir: Float
        val side = if (a < 0) -1 else 1; val aa = kotlin.math.abs(a)
        if (aa in 120f..170f) {   // scharf: hoch, dann schräg zurück
            val x0 = x + (12 - side * 4) * u; path.moveTo(x0, y + 21 * u); path.lineTo(x0, y + 7 * u); path.lineTo(x0 + side * 7 * u, y + 14 * u); c.drawPath(path, p)
            head(c, x0 + side * 8.6f * u, y + 15.6f * u, a, u, p); return
        }
        val bx = x + 12 * u - (if (aa in 60f..170f) side * 3.5f * u else 0f)
        if (aa > 170) {   // wenden
            val x0 = x + 12 * u + side * 4 * u; val x1 = x + 12 * u - side * 4 * u
            path.moveTo(x1, y + 21 * u); path.lineTo(x1, y + 9 * u); path.arcTo(RectF(min(x0, x1), y + 5 * u, maxOf(x0, x1), y + 13 * u), if (side > 0) 180f else 0f, if (side > 0) 180f else -180f)
            path.lineTo(x0, y + 13 * u); tipX = x0; tipY = y + 14.5f * u; dir = 180f
        } else {
            if (stem) path.moveTo(bx, y + 21 * u) else path.moveTo(bx, y + 14 * u)
            val r = Math.toRadians(a.toDouble()); val mid = if (aa < 5) y + 12 * u else y + 13 * u
            val len = if (aa < 5) 8f else if (aa < 60) 8.5f else 8.5f
            tipX = bx + (sin(r) * len * u).toFloat(); tipY = mid - (cos(r) * len * u).toFloat(); dir = a
            path.lineTo(bx, mid + (if (aa < 5) 0f else 2f * u)); path.quadTo(bx, mid, bx + (sin(r) * 2.5 * u).toFloat(), mid - (cos(r) * 2.5 * u).toFloat()); path.lineTo(tipX, tipY)
        }
        c.drawPath(path, p)
        val r = Math.toRadians(dir.toDouble()); head(c, tipX + (sin(r) * 2.2 * u).toFloat(), tipY - (cos(r) * 2.2 * u).toFloat(), dir, u, p)
    }
    private fun head(c: Canvas, hx: Float, hy: Float, dir: Float, u: Float, p: Paint) {
        val r = Math.toRadians(dir.toDouble()); val head = Path()
        fun q(f: Float, g: Float) = floatArrayOf(hx - (sin(r) * f * u).toFloat() + (cos(r) * g * u).toFloat(), hy + (cos(r) * f * u).toFloat() + (sin(r) * g * u).toFloat())
        val l = q(5.2f, -4.6f); val m = q(5.2f, 4.6f); head.moveTo(hx, hy); head.lineTo(l[0], l[1]); head.lineTo(m[0], m[1]); head.close()
        p.style = Paint.Style.FILL_AND_STROKE; p.strokeWidth = u * .9f; c.drawPath(head, p)
    }

    fun move(x: Maneuver, s: Int = 128, col: Int = Color.WHITE): Bitmap {
        val b = Bitmap.createBitmap(s, s, Bitmap.Config.ARGB_8888); val c = Canvas(b); val p = paint(col); val f = s.toFloat(); val u = f / 24
        when (x.kind) {
            Kind.ARRIVE, Kind.ARRIVE_L, Kind.ARRIVE_R, Kind.STOP -> {
                val path = Path().apply { moveTo(12 * u, 22 * u); cubicTo(12 * u, 22 * u, 19 * u, 14 * u, 19 * u, 9 * u); arcTo(RectF(5 * u, 2 * u, 19 * u, 16 * u), 0f, -180f); cubicTo(5 * u, 14 * u, 12 * u, 22 * u, 12 * u, 22 * u); close(); addCircle(12 * u, 9 * u, 2.8f * u, Path.Direction.CW); fillType = Path.FillType.EVEN_ODD }
                c.drawPath(path, p)
            }
            Kind.ROUNDABOUT -> {
                val r = paint(Color.argb(110, Color.red(col), Color.green(col), Color.blue(col)), 3 * u); c.drawCircle(12 * u, 12 * u, 5 * u, r)
                val w = paint(col, 3.2f * u); c.drawLine(12 * u, 22 * u, 12 * u, 17 * u, w)
                val a = if (x.angle != 0.0) x.angle.toFloat() else (x.ring.coerceAtLeast(1) - 2) * -90f
                val out = a - 90f; val sweep = -(((90f - out) % 360 + 360) % 360).let { if (it < 20f) 340f else it }
                c.drawArc(RectF(7 * u, 7 * u, 17 * u, 17 * u), 90f, sweep, false, w)
                val q = Math.toRadians(a.toDouble()); val sx = 12 * u + (sin(q) * 5 * u).toFloat(); val sy = 12 * u - (cos(q) * 5 * u).toFloat()
                c.save(); c.rotate(a, sx, sy); val h = Path().apply { moveTo(sx, sy - 6.4f * u); lineTo(sx - 4 * u, sy - 1.6f * u); lineTo(sx + 4 * u, sy - 1.6f * u); close() }; c.drawPath(h, p); c.restore()
                if (x.ring > 0) { val t = text(col, 6.2f * u); t.textAlign = Paint.Align.CENTER; c.drawText("${x.ring}", 12 * u, 14.2f * u, t) }
            }
            Kind.FERRY -> { val w = paint(col, 2.4f * u); c.drawPath(Path().apply { moveTo(4 * u, 13 * u); lineTo(20 * u, 13 * u); lineTo(17 * u, 19 * u); lineTo(7 * u, 19 * u); close(); moveTo(8 * u, 13 * u); lineTo(8 * u, 7 * u); lineTo(16 * u, 7 * u); lineTo(16 * u, 13 * u) }, w) }
            Kind.KEEP_L, Kind.KEEP_R, Kind.EXIT_L, Kind.EXIT_R -> {
                val dim = paint(Color.argb(110, Color.red(col), Color.green(col), Color.blue(col))); val left = x.kind == Kind.KEEP_L || x.kind == Kind.EXIT_L
                arrow(c, if (left) 2 * u else -2 * u, 0f, f, if (x.kind == Kind.EXIT_L || x.kind == Kind.EXIT_R) 0f else if (left) 25f else -25f, dim); arrow(c, if (left) 2 * u else -2 * u, 0f, f, if (left) -40f else 40f, p)
            }
            else -> arrow(c, 0f, 0f, f, when (x.kind) { Kind.SLIGHT_R, Kind.MERGE -> 40f; Kind.RIGHT -> 90f; Kind.SHARP_R -> 135f; Kind.SLIGHT_L -> -40f; Kind.LEFT -> -90f; Kind.SHARP_L -> -135f; Kind.UTURN -> -180f; else -> 0f }, p)
        }
        return b
    }

    /** Spurzeile: empfohlene Spuren hell, die übrigen gedämpft. */
    fun lanes(c: Canvas, l: List<Lane>, x: Float, y: Float, s: Float, col: Int = Color.WHITE) {
        l.forEachIndexed { i, n ->
            val px = x + i * s; val low = Color.argb(85, Color.red(col), Color.green(col), Color.blue(col))
            n.dirs.filter { it != n.follow }.forEach { arrow(c, px, y, s, angle(it), paint(low)) }
            n.follow?.let { arrow(c, px, y, s, angle(it), paint(col)) }
            if (i > 0) c.drawLine(px, y + s * .1f, px, y + s * .9f, paint(low, s * .03f))
        }
    }
    fun lanes(l: List<Lane>, s: Int = 74): Bitmap = Bitmap.createBitmap(maxOf(1, l.size) * s, s, Bitmap.Config.ARGB_8888).also { lanes(Canvas(it), l, 0f, 0f, s.toFloat()) }

    fun signColor(x: Maneuver, land: String) = if (x.motorway) (if (land in setOf("CH", "LI", "IT", "SE", "DK", "FI", "HR", "SI", "CZ", "SK", "US", "GR")) GREEN else BLUE) else if (land in setOf("DE", "LU", "NO")) YELLOW else BLUE

    /** Kreuzungsansicht: Fahrbahn mit den empfohlenen Spuren, darüber die Schilderbrücke. Schematisch, nicht fotografisch. */
    fun junction(x: Maneuver, l: List<Lane>, land: String, w: Int = 640, h: Int = 320, night: Boolean = true): Bitmap {
        val b = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888); val c = Canvas(b); val hor = h * .42f
        c.drawRect(0f, 0f, w.toFloat(), hor, Paint().apply { shader = LinearGradient(0f, 0f, 0f, hor, if (night) 0xFF0A1424.toInt() else 0xFF7DB4E6.toInt(), if (night) 0xFF29405F.toInt() else 0xFFE3F0FA.toInt(), Shader.TileMode.CLAMP) })
        c.drawRect(0f, hor, w.toFloat(), h.toFloat(), paint(if (night) 0xFF15211B.toInt() else 0xFF7FA36B.toInt()))
        val n = l.size.coerceAtLeast(1); val right = x.kind in setOf(Kind.EXIT_R, Kind.KEEP_R, Kind.SLIGHT_R, Kind.RIGHT, Kind.SHARP_R)
        val go = l.indices.filter { l[it].follow != null }.ifEmpty { listOf(if (right) n - 1 else 0) }
        val base = w * .84f; val lw = base / n; val left = (w - base) / 2; val vx = w * .5f; val topW = w * .16f / n
        val fork = go.size < n && x.kind != Kind.STRAIGHT; val shift = if (fork) w * .2f * (if (right) 1 else -1) else 0f
        fun quad(a: Float, z: Float, dx: Float, col: Int) { val m = hor + (h - hor) * .34f
            fun bx(i: Float): Float { return left + i * lw }
            fun tx(i: Float): Float { return vx - topW * n / 2 + i * topW }
            fun mx(i: Float): Float { return tx(i) + (bx(i) - tx(i)) * .34f }
            c.drawPath(Path().apply { moveTo(bx(a), h.toFloat()); lineTo(mx(a), m); quadTo(tx(a) + dx * .2f, hor + (m - hor) * .35f, tx(a) + dx, hor); lineTo(tx(z) + dx, hor); quadTo(tx(z) + dx * .2f, hor + (m - hor) * .35f, mx(z), m); lineTo(bx(z), h.toFloat()); close() }, paint(col)) }
        val road = if (night) 0xFF343B46.toInt() else 0xFF6C737C.toInt()
        val a = go.first().toFloat(); val z = go.last() + 1f
        quad(0f, n.toFloat(), 0f, road); if (fork) quad(a, z, shift, road)
        quad(a, z, shift, 0xFF2F7BF0.toInt())
        val line = paint(Color.WHITE, h * .009f); line.pathEffect = android.graphics.DashPathEffect(floatArrayOf(h * .07f, h * .06f), 0f)
        for (i in 1 until n) c.drawLine(left + i * lw, h.toFloat(), (vx - topW * n / 2 + i * topW) + (left + i * lw - (vx - topW * n / 2 + i * topW)) * .34f, hor + (h - hor) * .34f, line)
        if (l.isNotEmpty()) { val s = min(lw * .62f, h * .26f); l.forEachIndexed { i, q -> val cx = left + (i + .5f) * lw; val px = cx + (vx - cx) * .16f - s / 2; val py = h * .97f - s; val on = i in go
            q.dirs.forEach { d -> arrow(c, px, py, s, angle(d), paint(if (on && (d == q.follow || q.follow == null)) Color.WHITE else 0x88FFFFFF.toInt())) } } }
        val s = sign(x, land, (w * .62f).toInt(), (h * .34f).toInt()); val sx = if (!fork) (w - s.width) / 2f else if (right) w - s.width - w * .05f else w * .05f
        val post = paint(0xFF8E98A5.toInt(), h * .014f); c.drawLine(sx + s.width * .12f, h * .06f, sx + s.width * .12f, hor + h * .06f, post); c.drawLine(sx + s.width * .88f, h * .06f, sx + s.width * .88f, hor + h * .06f, post)
        c.drawBitmap(s, sx, h * .04f, null)
        return b
    }

    /** Wegweiser wie über der Straße: Nummer, Ausfahrt und Ziele. */
    fun sign(x: Maneuver, land: String, w: Int, h: Int): Bitmap {
        val b = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888); val c = Canvas(b); val bg = signColor(x, land); val ink = if (bg == YELLOW) Color.BLACK else Color.WHITE
        val r = h * .12f; val all = RectF(0f, 0f, w.toFloat(), h.toFloat()); c.drawRoundRect(all, r, r, paint(bg)); all.inset(h * .035f, h * .035f); c.drawRoundRect(all, r * .8f, r * .8f, paint(ink, h * .025f))
        var px = h * .14f; val aw = h * .5f
        val a = when (x.kind) { Kind.EXIT_R, Kind.KEEP_R, Kind.SLIGHT_R -> 40f; Kind.RIGHT, Kind.SHARP_R -> 90f; Kind.EXIT_L, Kind.KEEP_L, Kind.SLIGHT_L -> -40f; Kind.LEFT, Kind.SHARP_L -> -90f; else -> 0f }
        val right = a > 0; arrow(c, if (right) w - aw - h * .08f else px, h * .25f, aw, a, paint(ink)); if (!right) px += aw + h * .08f
        val end = if (right) w - aw - h * .16f else w - h * .14f
        val to = x.toward.split(",", "/", ";").map { it.trim() }.filter { it.isNotEmpty() }.ifEmpty { listOf(x.road) }.filter { it.isNotEmpty() }.take(2)
        val tags = (if (x.exit.isNotBlank()) listOf("Ausfahrt ${x.exit}" to null) else emptyList()) + x.refs.take(2).map { it to it }
        val rows = (if (tags.isEmpty()) 0 else 1) + to.size; val lh = h * .8f / maxOf(rows, 2); val fs = min(lh * .78f, h * .3f); var y = (h - lh * rows) / 2
        if (tags.isNotEmpty()) { var tx = px; for ((t, ref) in tags) { val p = text(ink, fs * .78f); val tw = p.measureText(t)
            if (ref != null) { val nat = Regex("^[BNL] ?\\d").containsMatchIn(ref); val box = RectF(tx, y + lh * .12f, tx + tw + fs * .6f, y + lh * .88f); if (box.right > end + fs) break
                c.drawRoundRect(box, fs * .2f, fs * .2f, paint(if (nat) YELLOW else BLUE)); c.drawRoundRect(box, fs * .2f, fs * .2f, paint(if (nat) Color.BLACK else Color.WHITE, fs * .06f)); p.color = if (nat) Color.BLACK else Color.WHITE; c.drawText(t, tx + fs * .3f, y + lh * .5f + fs * .28f, p); tx = box.right + fs * .3f }
            else { c.drawText(t, tx, y + lh * .5f + fs * .28f, p); tx += tw + fs * .5f } }; y += lh }
        for (t in to) { val p = text(ink, fs); while (p.measureText(t) > end - px && p.textSize > fs * .55f) p.textSize *= .94f; c.drawText(android.text.TextUtils.ellipsize(t, android.text.TextPaint(p), end - px, android.text.TextUtils.TruncateAt.END).toString(), px, y + lh * .5f + p.textSize * .35f, p); y += lh }
        return b
    }

    fun pin(l: String, col: Int, s: Int = 84): Bitmap { val b = Bitmap.createBitmap(s, s, Bitmap.Config.ARGB_8888); val c = Canvas(b); val m = s / 2f; c.drawCircle(m, m, m * .94f, paint(Color.WHITE)); c.drawCircle(m, m, m * .82f, paint(col)); val t = text(Color.WHITE, s * .42f); t.textAlign = Paint.Align.CENTER; c.drawText(l, m, m + s * .15f, t); return b }
    /** Runder Punkt mit Symbol für Orte in der Nähe. */
    fun glyph(x: android.content.Context, id: Int, s: Int = 80): Bitmap { val b = Bitmap.createBitmap(s, s, Bitmap.Config.ARGB_8888); val c = Canvas(b); val m = s / 2f; c.drawCircle(m, m, m * .94f, paint(Color.WHITE)); c.drawCircle(m, m, m * .82f, paint(Near.color(id)))
        x.getDrawable(id)?.mutate()?.run { setTint(Color.WHITE); val q = (s * .25f).toInt(); setBounds(q, q, s - q, s - q); draw(c) }; return b }
    fun me(s: Int = 120): Bitmap { val b = Bitmap.createBitmap(s, s, Bitmap.Config.ARGB_8888); val c = Canvas(b); val u = s / 24f
        fun p(k: Float) = Path().apply { moveTo(12 * u, (12 - 10 * k) * u); lineTo((12 + 8 * k) * u, (12 + 9 * k) * u); lineTo(12 * u, (12 + 5 * k) * u); lineTo((12 - 8 * k) * u, (12 + 9 * k) * u); close() }
        c.drawPath(p(1f), paint(Color.WHITE).apply { setShadowLayer(3 * u, 0f, u, 0x99000000.toInt()) }); c.drawPath(p(.72f), paint(0xFF2F7BF0.toInt())); return b }
    val TINTS = intArrayOf(0xFFD2557F.toInt(), 0xFFE08A2C.toInt(), 0xFF2F9E8F.toInt(), 0xFF8C6BF0.toInt(), 0xFF3F8CFF.toInt(), 0xFF2FAE66.toInt())
    fun tint(s: String) = TINTS[(s.hashCode() and 0x7fffffff) % TINTS.size]
}
