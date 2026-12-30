package app.rondo.drive

import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Rect
import android.view.animation.LinearInterpolator
import android.widget.FrameLayout
import org.maplibre.android.camera.CameraPosition
import org.maplibre.android.camera.CameraUpdateFactory
import org.maplibre.android.geometry.LatLng
import org.maplibre.android.geometry.LatLngBounds
import org.maplibre.android.maps.MapLibreMap
import org.maplibre.android.maps.MapLibreMapOptions
import org.maplibre.android.maps.MapView
import org.maplibre.android.maps.Style
import org.maplibre.android.style.expressions.Expression
import org.maplibre.android.style.layers.BackgroundLayer
import org.maplibre.android.style.layers.FillLayer
import org.maplibre.android.style.layers.LineLayer
import org.maplibre.android.style.layers.Property
import org.maplibre.android.style.layers.PropertyFactory.*
import org.maplibre.android.style.layers.SymbolLayer
import org.maplibre.android.style.sources.GeoJsonSource
import org.maplibre.geojson.Feature
import org.maplibre.geojson.FeatureCollection
import org.maplibre.geojson.LineString
import org.maplibre.geojson.Point

/** Karte samt eigenen Anzeigen – dieselbe im Auto und am Handy. */
class MapHost(private val c: Context, phone: Boolean, private var night: Boolean) : Drive.View {
    private val dark get() = Store.dark(night)
    /** Wird gerufen, wenn sich Drehung oder Verfolgung ändern (für Kompass und „Zentrieren“). */
    var moved: (() -> Unit)? = null
    var held: ((P) -> Unit)? = null
    /** Angetippt: ein Ort auf der Karte (Name und Stelle), ein eigener Punkt oder null für die leere Karte. */
    var tapped: ((Place?) -> Unit)? = null
    var spots: List<Pair<Place, Int>> = emptyList(); set(v) { field = v; pins = ""; if (style != null) drawPins() }
    var chosen: Place? = null; set(v) { field = v; pins = ""; if (style != null) drawPins(); v?.let { show(listOf(it.at)) } }
    val bearing get() = map?.cameraPosition?.bearing ?: 0.0
    val view = FrameLayout(c)
    val hud = Hud(c, phone)
    private val mapView = MapView(c, MapLibreMapOptions.createFromAttributes(c).textureMode(true).compassEnabled(false).logoEnabled(false).attributionEnabled(phone))
    var map: MapLibreMap? = null; private set
    private var style: Style? = null
    var follow = true; private set(v) { field = v; moved?.invoke() }
    private var zoomBy = 0.0
    private var seen = -1; private var pins = ""
    private var glide: ValueAnimator? = null; private var from: Fix? = null
    @Volatile var ready = false; private set

    init {
        view.addView(mapView, FrameLayout.LayoutParams(-1, -1)); view.addView(hud, FrameLayout.LayoutParams(-1, -1)); hud.dark = dark
        mapView.onCreate(null); mapView.onStart(); mapView.onResume()
        mapView.getMapAsync { m -> map = m; m.uiSettings.isAttributionEnabled = phone; m.setMaxPitchPreference(60.0)
            m.addOnMoveListener(object : MapLibreMap.OnMoveListener { override fun onMoveBegin(d: org.maplibre.android.gestures.MoveGestureDetector) { follow = false }; override fun onMove(d: org.maplibre.android.gestures.MoveGestureDetector) {}; override fun onMoveEnd(d: org.maplibre.android.gestures.MoveGestureDetector) {} })
            m.addOnCameraMoveListener { moved?.invoke() }; m.addOnMapLongClickListener { p -> held?.invoke(P(p.longitude, p.latitude)); held != null }
            m.addOnMapClickListener { p -> val f = tapped; if (f == null) false else { f(hit(m, p)); true } }
            load() }
        mapView.addOnDidFinishRenderingMapListener { full -> if (full && style != null) ready = true }
        Drive.add(this)
    }
    fun destroy() { Drive.remove(this); glide?.cancel(); mapView.onPause(); mapView.onStop(); mapView.onDestroy() }
    fun pause() { mapView.onPause(); mapView.onStop() }
    fun resume() { mapView.onStart(); mapView.onResume(); changed() }
    fun theme(d: Boolean) { val was = dark; night = d; if (was != dark) reload() }
    fun reload() { hud.dark = dark; load() }
    fun look(l: Look) { Store.look = l; if (l == Look.ROUTE && Drive.route != null) whole() else center() }
    private fun whole() { val r = Drive.route ?: return; follow = false; glide?.cancel(); frame(r.part((Drive.now?.m ?: 0.0).coerceAtMost(r.length - 1), r.length)) }
    fun north() { val m = map ?: return; if (follow) look(if (Store.look == Look.NORTH) Look.DRIVE else Look.NORTH) else m.easeCamera(CameraUpdateFactory.newCameraPosition(CameraPosition.Builder(m.cameraPosition).bearing(0.0).tilt(0.0).build()), 400) }
    private fun hit(m: MapLibreMap, p: LatLng): Place? { val s = m.projection.toScreenLocation(p); val e = 22 * c.resources.displayMetrics.density; val box = android.graphics.RectF(s.x - e, s.y - e, s.x + e, s.y + e)
        m.queryRenderedFeatures(box, "pins").firstNotNullOfOrNull { f -> f.getStringProperty("k") }?.let { k -> own[k]?.let { return it } }
        val poi = style?.layers?.filter { it is SymbolLayer && it.id.startsWith("poi") }?.map { it.id }?.toTypedArray() ?: return null; if (poi.isEmpty()) return null
        val f = m.queryRenderedFeatures(box, *poi).firstOrNull { it.hasProperty("name") } ?: return null; val g = f.geometry() as? Point ?: return null
        return Place(f.getStringProperty("name"), "", P(g.longitude(), g.latitude())) }
    private val own = HashMap<String, Place>()
    /** Punkte zeigen, ohne der eigenen Position zu folgen. */
    fun show(l: List<P>) { follow = false; glide?.cancel(); if (l.size > 1) frame(l) else l.firstOrNull()?.let { p -> val q = pad(false); map?.easeCamera(CameraUpdateFactory.newCameraPosition(CameraPosition.Builder().target(LatLng(p.lat, p.lon)).zoom(15.5).tilt(0.0).bearing(0.0).padding(q[0], q[1], q[2], q[3]).build()), 600) } }
    fun area(r: Rect) { hud.area = Rect(r); hud.invalidate(); seen = -1; changed() }

    private fun sheet() = Store.style.takeIf { it in STYLES.keys && it != "auto" } ?: if (dark) "dark" else "liberty"
    private fun load() { val m = map ?: return; style = null
        m.setStyle(Style.Builder().fromUri("https://tiles.openfreemap.org/styles/" + sheet())) { s ->
            if (sheet() == "dark") for ((id, col) in TINT) when (val l = s.getLayer(id)) { is BackgroundLayer -> l.setProperties(backgroundColor(col)); is FillLayer -> l.setProperties(fillColor(col)); is LineLayer -> l.setProperties(lineColor(col)); else -> { } }
            if (sheet() == "dark") for (l in s.layers) if (l is SymbolLayer) l.setProperties(textColor(if (Regex("^place_(city|country|town)").containsMatchIn(l.id)) "#dfe6f2" else if (l.id.contains("water")) "#6f9cc4" else "#a7b4c8"), textHaloColor("#0c1119"), textHaloWidth(1.4f))
            s.getLayer("building-3d")?.setProperties(visibility(Property.NONE))
            // Route über alle Straßen und Brücken, aber unter die Beschriftung
            var over = s.layers.lastOrNull { it is LineLayer && Regex("highway|road|bridge|tunnel|rail").containsMatchIn(it.id) }?.id
            fun put(l: LineLayer) { val o = over; if (o != null) s.addLayerAbove(l, o) else s.addLayer(l); over = l.id }
            if (Store.traffic && Store.tomtom.isNotBlank()) { s.addSource(org.maplibre.android.style.sources.RasterSource("flow", org.maplibre.android.style.sources.TileSet("2.2.0", Routing.flow(Store.tomtom)).apply { minZoom = 5f }, 512))
                val l = org.maplibre.android.style.layers.RasterLayer("flow", "flow").withProperties(rasterOpacity(.8f)); val o = over; if (o != null) s.addLayerAbove(l, o) else s.addLayer(l); over = "flow" }
            for (id in listOf("alt", "way", "jam", "pins", "me")) s.addSource(GeoJsonSource(id))
            put(LineLayer("alt", "alt").withProperties(lineColor(if (dark) "#5a7397" else "#8aa9cf"), lineWidth(7f), lineCap(Property.LINE_CAP_ROUND), lineJoin(Property.LINE_JOIN_ROUND)))
            val w = { a: Float, b: Float -> lineWidth(Expression.interpolate(Expression.linear(), Expression.zoom(), Expression.stop(8, a), Expression.stop(17, b))) }
            put(LineLayer("way-g", "way").withProperties(lineColor(if (dark) "#0b2a5c" else "#0f4aa8"), w(8f, 24f), lineCap(Property.LINE_CAP_ROUND), lineJoin(Property.LINE_JOIN_ROUND)))
            put(LineLayer("way", "way").withProperties(lineColor("#3f8cff"), w(5f, 17f), lineCap(Property.LINE_CAP_ROUND), lineJoin(Property.LINE_JOIN_ROUND)))
            put(LineLayer("jam", "jam").withProperties(lineColor(Expression.get("c")), w(5f, 17f), lineCap(Property.LINE_CAP_BUTT), lineJoin(Property.LINE_JOIN_ROUND)))
            s.addLayer(SymbolLayer("pins", "pins").withProperties(iconImage(Expression.get("i")), iconAllowOverlap(true), iconSize(.7f)))
            s.addImage("me", Art.me()); s.addLayer(SymbolLayer("me", "me").withProperties(iconImage("me"), iconSize(1.35f), iconRotate(Expression.get("b")), iconRotationAlignment(Property.ICON_ROTATION_ALIGNMENT_MAP), iconPitchAlignment(Property.ICON_PITCH_ALIGNMENT_MAP), iconAllowOverlap(true), iconIgnorePlacement(true)))
            style = s; seen = -1; pins = ""; from = null; changed() } }

    private fun src(id: String) = style?.getSourceAs<GeoJsonSource>(id)
    private fun line(r: Route, a: Double = 0.0, b: Double = r.length) = LineString.fromLngLats(r.part(a, b).map { Point.fromLngLat(it.lon, it.lat) })

    override fun changed() {
        hud.invalidate(); if (style == null) return
        if (seen != Drive.fresh) { seen = Drive.fresh; draw() }
        drawPins()
        Drive.fix?.let { f -> val n = Drive.now; go(if (n != null && !n.off) f.copy(at = n.at, bearing = n.bearing) else f) }
    }
    private fun draw() {
        val o = Drive.options; val r = Drive.route ?: o.getOrNull(Drive.pick)
        src("alt")?.setGeoJson(FeatureCollection.fromFeatures(o.filter { it !== r }.map { Feature.fromGeometry(line(it)) }))
        src("way")?.setGeoJson(FeatureCollection.fromFeatures(if (r == null) emptyList() else listOf(Feature.fromGeometry(line(r)))))
        src("jam")?.setGeoJson(FeatureCollection.fromFeatures(r?.jams?.filter { it.level > 0 && it.to > it.from }?.map { j -> Feature.fromGeometry(line(r, j.from, j.to)).apply { addStringProperty("c", if (j.level >= 3) "#e5473f" else "#f2a33a") } } ?: emptyList()))
        if (o.isNotEmpty() && r != null) { follow = false; glide?.cancel()
            frame(o.flatMap { it.pts })
        } else if (Drive.guide != null) { if (Store.look == Look.ROUTE) whole() else follow = true }
    }
    private fun frame(l: List<P>) { if (l.size < 2) return; val b = LatLngBounds.Builder(); l.forEachIndexed { i, p -> if (i % 5 == 0 || i == l.size - 1) b.include(LatLng(p.lat, p.lon)) }
        map?.let { m -> val p = pad(false); m.getCameraForLatLngBounds(b.build(), IntArray(4) { p[it].toInt() }, 0.0, 0.0)?.let { m.easeCamera(CameraUpdateFactory.newCameraPosition(it), 700) } } }
    private fun pad(drive: Boolean): DoubleArray { val a = hud.area; val w = view.width.toDouble(); val h = view.height.toDouble(); val e = 28 * c.resources.displayMetrics.density.toDouble()
        val b = if (a.width() > 80) doubleArrayOf(a.left.toDouble(), a.top.toDouble(), w - a.right, h - a.bottom) else DoubleArray(4)
        return if (drive) doubleArrayOf(b[0], b[1] + (h - b[1] - b[3]) * .45, b[2], b[3]) else DoubleArray(4) { b[it] + e } }

    private fun drawPins() {
        val s = style ?: return; val list = ArrayList<Triple<String, P, String>>(); val key = StringBuilder()
        if (Store.flag("m.people")) for (e in Ha.people().take(40)) { val car = e.domain != "person" && Regex("car|auto|bmw|cupra|tesla|vw|audi", RegexOption.IGNORE_CASE).containsMatchIn(e.id); val l = e.name.take(1).uppercase(); val i = if (car) "car" else "p-${e.name}"
            if (s.getImage(i) == null) s.addImage(i, Art.pin(if (car) "🚗" else l, if (car) 0xFF23272E.toInt() else Art.tint(e.name))); list += Triple(i, e.at!!, e.id); own[e.id] = Place(e.name, "Teilt den Standort", e.at!!) }
        val f = Drive.fix; val driving = Drive.guide != null || (f?.kmh ?: 0.0) > 5
        if (f != null && Store.flag("m.cam") && (CamRules.mode(Drive.land, Store.camOwn) == CamRules.Mode.ON || !driving && Drive.land != "CH" && Drive.land != "FR")) for (x in Drive.roads.around(f.at)) { val i = "b${x.kmh}"; if (s.getImage(i) == null) s.addImage(i, Art.pin(if (x.kmh > 0) "${x.kmh}" else "B", 0xFFE5473F.toInt(), 76)); list += Triple(i, x.at, "${x.id}") }
        for ((p, i) in spots.take(40)) { val n = "s$i"; if (s.getImage(n) == null) s.addImage(n, Art.glyph(c, i)); list += Triple(n, p.at, "n/${p.name}/${p.at.lon}"); own["n/${p.name}/${p.at.lon}"] = p }
        chosen?.let { if (s.getImage("pick") == null) s.addImage("pick", Art.pin("●", 0xFFE5473F.toInt(), 96)); list += Triple("pick", it.at, "pick"); own["pick"] = it }
        for (p in Drive.stops) { if (s.getImage("halt") == null) s.addImage("halt", Art.pin("+", 0xFF8C6BF0.toInt(), 80)); list += Triple("halt", p.at, "halt${p.name}") }
        Drive.target?.let { if (s.getImage("goal") == null) s.addImage("goal", Art.pin("Z", 0xFF2FAE66.toInt(), 92)); list += Triple("goal", it.at, "goal") }
        list.forEach { key.append(it.third).append(it.second.hashCode()) }; if (key.toString() == pins) return; pins = key.toString()
        src("pins")?.setGeoJson(FeatureCollection.fromFeatures(list.map { Feature.fromGeometry(Point.fromLngLat(it.second.lon, it.second.lat)).apply { addStringProperty("i", it.first); addStringProperty("k", it.third) } }))
    }

    private fun zoom(f: Fix): Double { val n = Drive.now; val v = f.kmh
        val z = if (n != null && n.dist < 250 && v < 80) 17.2 else when { v > 110 -> 14.6; v > 80 -> 15.2; v > 45 -> 16.0; else -> 16.6 }
        return z + zoomBy }
    /** Eine Sekunde lang gleichmäßig zur neuen Position gleiten, Karte und Pfeil gemeinsam. */
    private fun go(to: Fix) {
        val a = from ?: to; if (from != null && a.at == to.at && a.bearing == to.bearing && a.time == to.time) return
        val z0 = map?.cameraPosition?.zoom ?: 15.0; val jump = from == null || Geo.dist(a.at, to.at) > 300; from = to; glide?.cancel()
        val look = Store.look; val p = pad(true); val tilt = if (look != Look.DRIVE) 0.0 else if (Drive.guide != null) 55.0 else if (to.kmh > 10) 40.0 else 0.0; val z1 = zoom(to); val t0 = map?.cameraPosition?.tilt ?: 0.0
        fun set(t: Double) { val at = P(a.at.lon + (to.at.lon - a.at.lon) * t, a.at.lat + (to.at.lat - a.at.lat) * t); val b = (a.bearing + Geo.turn(a.bearing, to.bearing) * t + 360) % 360
            src("me")?.setGeoJson(Feature.fromGeometry(Point.fromLngLat(at.lon, at.lat)).apply { addNumberProperty("b", b) })
            if (follow) map?.moveCamera(CameraUpdateFactory.newCameraPosition(CameraPosition.Builder().target(LatLng(at.lat, at.lon)).bearing(if (look == Look.NORTH) 0.0 else b).tilt(t0 + (tilt - t0) * t).zoom(z0 + (z1 - z0) * (if (jump) 1.0 else t * .5)).padding(p[0], p[1], p[2], p[3]).build())) }
        if (jump) { set(1.0); return }
        glide = ValueAnimator.ofFloat(0f, 1f).apply { duration = 1000; interpolator = LinearInterpolator(); addUpdateListener { set((it.animatedValue as Float).toDouble()) }; start() }
    }
    fun center() { follow = true; zoomBy = 0.0; from = null; changed() }
    fun zoomStep(d: Double) { if (follow) { zoomBy = (zoomBy + d).coerceIn(-5.0, 3.0); from = null; changed() } else map?.easeCamera(CameraUpdateFactory.zoomBy(d), 250) }
    fun scroll(dx: Float, dy: Float) { follow = false; glide?.cancel(); map?.scrollBy(-dx, -dy, 0) }
    fun scale(k: Float) { if (k > 0) { follow = false; map?.moveCamera(CameraUpdateFactory.zoomBy(Math.log(k.toDouble()) / Math.log(2.0))) } }

    /** Für Tests: Ist der Fahrzeugpfeil im Bild, und wie viele Beschriftungen zeichnet die Karte? */
    fun check(): Pair<Int, Int> { val m = map ?: return 0 to 0; val r = android.graphics.RectF(0f, 0f, view.width.toFloat(), view.height.toFloat()); return m.queryRenderedFeatures(r, "me").size to m.queryRenderedFeatures(r, *(style?.layers?.filter { it is SymbolLayer && it.id != "me" }?.map { it.id } ?: emptyList()).toTypedArray()).size }

    companion object { val STYLES = linkedMapOf("auto" to "Automatisch", "liberty" to "Standard", "bright" to "Kräftig", "positron" to "Schlicht", "dark" to "Nacht", "fiord" to "Blau")
        val TINT = mapOf("background" to "#141a24", "water" to "#0b2338", "waterway" to "#0b2338", "landcover_wood" to "#17241f", "landuse_park" to "#182a22", "landuse_residential" to "#18202c", "building" to "#202a38", "highway_minor" to "#2a3444", "highway_major_inner" to "#36435a", "highway_major_subtle" to "#2f3a4d", "highway_motorway_subtle" to "#3a4a66", "highway_motorway_inner" to "#465a7d", "highway_path" to "#222c3a") }
}
