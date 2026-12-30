package app.rondo.drive.car

import android.text.SpannableString
import android.text.Spanned
import androidx.car.app.CarContext
import androidx.car.app.CarToast
import androidx.car.app.Screen
import androidx.car.app.constraints.ConstraintManager
import androidx.car.app.model.*
import androidx.car.app.navigation.model.MessageInfo
import androidx.car.app.navigation.model.NavigationTemplate
import androidx.car.app.navigation.model.RoutePreviewNavigationTemplate
import androidx.car.app.navigation.model.RoutingInfo
import androidx.lifecycle.DefaultLifecycleObserver
import androidx.lifecycle.LifecycleOwner
import app.rondo.drive.*
import app.rondo.drive.Place
import app.rondo.drive.R

/** Seite, die sich bei jeder Änderung neu zeichnet, solange man sie sieht. */
abstract class Live(c: CarContext, private val every: Long = 0) : Screen(c), Drive.View {
    private var last = 0L
    init { lifecycle.addObserver(object : DefaultLifecycleObserver { override fun onStart(owner: LifecycleOwner) { Drive.add(this@Live) }; override fun onStop(owner: LifecycleOwner) { Drive.remove(this@Live) } }) }
    override fun changed() { val t = System.currentTimeMillis(); if (t - last >= every) { last = t; invalidate() } }
    protected fun limit(type: Int) = try { carContext.getCarService(ConstraintManager::class.java).getContentLimit(type) } catch (_: Exception) { 6 }
    protected fun toast(s: String) = CarToast.makeText(carContext, s, CarToast.LENGTH_LONG).show()
    protected fun go(s: Screen) = screenManager.push(s)
    protected fun start(p: Place) { Drive.plan(p); screenManager.popToRoot(); go(RouteScreen(carContext)) }
}

class MainScreen(c: CarContext, private val stage: Stage?) : Live(c) {
    override fun changed() {
        if (Drive.options.isNotEmpty() && screenManager.top === this) { go(RouteScreen(carContext)); return }
        if (Drive.note.isNotEmpty()) { toast(Drive.note); Drive.said() }
        super.changed()
    }
    override fun onGetTemplate(): Template {
        val n = Drive.now; val on = Drive.guide != null; if (!on && Drive.target == null) Drive.suggest(); val b = NavigationTemplate.Builder().setBackgroundColor(CarColor.BLUE)
        val s = ActionStrip.Builder()
        val fast = Drive.faster
        if (on && fast != null) s.addAction(Cards.act("${Units.time(fast.second)} schneller") { Drive.takeFaster() }).addAction(Cards.act(carContext, R.drawable.ic_close) { Drive.leaveFaster() })
        else { if (!on) s.addAction(Cards.act(carContext, R.drawable.ic_search) { go(GoalScreen(carContext)) })
            if (on) s.addAction(Cards.act(carContext, R.drawable.ic_stop_add) { go(StopScreen(carContext)) })
            s.addAction(Cards.act(carContext, R.drawable.ic_home) { go(HouseScreen(carContext)) }); if (!on) s.addAction(Cards.act(carContext, R.drawable.ic_charge) { go(ChargeScreen(carContext)) })
            if (on) { s.addAction(Cards.act(carContext, if (Store.voice) R.drawable.ic_sound else R.drawable.ic_mute) { Store.voice = !Store.voice; invalidate() }); s.addAction(Cards.act("Beenden") { Drive.stop() }) } else s.addAction(Cards.act(carContext, R.drawable.ic_people) { go(PeopleScreen(carContext)) }) }
        b.setActionStrip(s.build())
        b.setMapActionStrip(ActionStrip.Builder().addAction(Action.PAN).addAction(Cards.act(carContext, R.drawable.ic_locate) { stage?.host?.let { h -> if (!h.follow && Store.look != Look.ROUTE) h.center() else { val l = Look.values().filter { it != Look.ROUTE || Drive.route != null }; val n = l[(l.indexOf(Store.look) + 1) % l.size]; h.look(n); toast(n.title) } } }).addAction(Cards.act(carContext, R.drawable.ic_plus) { stage?.host?.zoomStep(.8) }).addAction(Cards.act(carContext, R.drawable.ic_minus) { stage?.host?.zoomStep(-.8) }).build())
        if (on) {
            if (n?.next == null || Drive.busy) b.setNavigationInfo(RoutingInfo.Builder().setLoading(true).build()) else b.setNavigationInfo(Cards.routing(n, carContext.isDarkMode))
            if (n != null) b.setDestinationTravelEstimate(Cards.eta(n.left, n.seconds))
        } else if (!Drive.allowed()) b.setNavigationInfo(MessageInfo.Builder("Standort fehlt").setText("Bitte Rondo Drive einmal am Handy öffnen und den Standort erlauben.").build())
        return b.build()
    }
}

/** Ziel wählen: Zuhause, Favoriten, zuletzt, Freunde, Suche. */
class GoalScreen(c: CarContext) : Live(c, 20000) {
    override fun onGetTemplate(): Template {
        val max = limit(ConstraintManager.CONTENT_LIMIT_TYPE_LIST); val f = Drive.fix?.at; val l = ItemList.Builder()
        val all = listOfNotNull(Ha.home()?.let { it to R.drawable.ic_home }) + Store.places("fav").map { it to R.drawable.ic_star } + Store.places("last").map { it to R.drawable.ic_clock }
        for ((p, i) in all.distinctBy { it.first.name + it.first.sub }.take(max)) l.addItem(Row.Builder().setTitle(p.name.ifBlank { "Ziel" }).addText(listOf(if (f != null) Units.dist(Geo.dist(f, p.at), Drive.imperial) else "", p.sub).filter { it.isNotEmpty() }.joinToString(", ").ifEmpty { "Gespeichert" }).setImage(Cards.icon(carContext, i, CarColor.BLUE)).setOnClickListener { start(p) }.build())
        l.setNoItemsMessage("Noch keine Ziele. Tippe oben auf die Lupe.")
        return ListTemplate.Builder().setTitle("Wohin?").setHeaderAction(Action.BACK).setSingleList(l.build()).setActionStrip(ActionStrip.Builder().addAction(Cards.act(carContext, R.drawable.ic_search) { go(FindScreen(carContext)) }).build()).build()
    }
}

class FindScreen(c: CarContext) : Live(c, Long.MAX_VALUE) {
    private var hits: List<Place> = emptyList(); private var busy = false; private var asked = ""
    private fun ask(q: String) { val t = q.trim(); if (t.length < 3 || t == asked) return; asked = t; busy = true; invalidate()
        Drive.back { val r = try { Places.search(t, Drive.fix?.at) } catch (_: Exception) { emptyList() }; Drive.ui { if (asked == t) { hits = r; busy = false; invalidate() } } } }
    override fun onGetTemplate(): Template {
        val b = SearchTemplate.Builder(object : SearchTemplate.SearchCallback { override fun onSearchTextChanged(s: String) { if (s.trim().length > 4) ask(s) }; override fun onSearchSubmitted(s: String) { ask(s) } }).setHeaderAction(Action.BACK).setSearchHint("Ort, Straße oder Geschäft").setShowKeyboardByDefault(true)
        if (busy) return b.setLoading(true).build()
        val l = ItemList.Builder(); for (p in hits.take(limit(ConstraintManager.CONTENT_LIMIT_TYPE_LIST))) l.addItem(Row.Builder().setTitle(p.name).addText(p.sub.ifEmpty { "Auf der Karte" }).setOnClickListener { start(p) }.build())
        return b.setItemList(l.setNoItemsMessage(if (asked.isEmpty()) "Gib ein Ziel ein" else "Nichts gefunden").build()).build()
    }
}

/** Bis zu drei Routen mit Fahrzeit, Stau und – im Auto über die Karte daneben – Verlauf. */
class RouteScreen(c: CarContext) : Live(c) {
    private var shown = -1
    override fun changed() {
        if (Drive.guide != null || Drive.target == null) { screenManager.popToRoot(); return }
        if (Drive.note.isNotEmpty() && !Drive.busy && Drive.options.isEmpty()) { toast(Drive.note); Drive.said(); Drive.stop(); return }
        if (Drive.fresh != shown) { shown = Drive.fresh; super.changed() }
    }
    override fun onGetTemplate(): Template {
        val b = RoutePreviewNavigationTemplate.Builder().setTitle(Drive.target?.name?.ifBlank { "Route" } ?: "Route").setHeaderAction(Action.BACK)
        val o = Drive.options; if (o.isEmpty()) return b.setLoading(true).build()
        val l = ItemList.Builder()
        for ((i, r) in o.take(3).withIndex()) { val t = SpannableString("  "); t.setSpan(DurationSpan.create(r.seconds.toLong()), 0, 1, Spanned.SPAN_INCLUSIVE_INCLUSIVE)
            val d = SpannableString("  " + listOfNotNull(if (r.delay >= 60) "${Units.time(r.delay.toDouble())} Stau" else if (r.live) "freie Fahrt" else null, if (r.live) r.source + (r.rival?.let { (n, s) -> " ($n ${Units.time(s)})" } ?: "") else null, r.moves.filter { it.motorway }.flatMap { it.refs }.distinct().take(2).joinToString(", ").ifEmpty { if (i == 0) "Schnellste" else "Alternative" }).joinToString(", ").let { ", $it" }); d.setSpan(DistanceSpan.create(Cards.dist(r.length, Drive.imperial)), 0, 1, Spanned.SPAN_INCLUSIVE_INCLUSIVE)
            l.addItem(Row.Builder().setTitle(t).addText(d).build()) }
        l.setSelectedIndex(Drive.pick.coerceIn(0, minOf(o.size, 3) - 1)).setOnSelectedListener { Drive.choose(it) }
        return b.setItemList(l.build()).setNavigateAction(Cards.act("Starten") { Drive.begin(); screenManager.popToRoot() }).build()
    }
    init { lifecycle.addObserver(object : DefaultLifecycleObserver { override fun onDestroy(owner: LifecycleOwner) { if (Drive.guide == null && Drive.target != null) Drive.stop() } }) }
}

/** Zwischenstopp: erst die Art, dann die nächsten drei an der Strecke. */
class StopScreen(c: CarContext, private val food: Boolean = false, private val fuel: Boolean = false) : Live(c, 60000) {
    override fun onGetTemplate(): Template {
        val l = ItemList.Builder(); fun add(n: String, i: Int, f: () -> Unit) { l.addItem(GridItem.Builder().setTitle(n).setImage(Cards.icon(carContext, i, CarColor.BLUE), GridItem.IMAGE_TYPE_ICON).setOnClickListener { f() }.build()) }
        fun add(s: Stops.Sort) = add(s.name, s.icon) { go(HaltScreen(carContext, s)) }
        if (fuel) Stops.FUEL.forEach { add(it) } else if (food) (listOf(Stops.ANY) + Stops.FOOD).take(limit(ConstraintManager.CONTENT_LIMIT_TYPE_GRID)).forEach { add(it) }
        else { Stops.WC.forEach { add(it) }; add("Essen", R.drawable.ic_food) { go(StopScreen(carContext, true)) }; add(Stops.MARKET); add("Tanken", R.drawable.ic_fuel) { go(StopScreen(carContext, fuel = true)) }; add(Stops.MORE[1]) }
        return GridTemplate.Builder().setTitle(if (fuel) "Tanken an der Strecke" else if (food) "Essen an der Strecke" else "Zwischenstopp").setHeaderAction(Action.BACK).setSingleList(l.build()).build()
    }
}
class HaltScreen(c: CarContext, private val s: Stops.Sort) : Live(c, Long.MAX_VALUE) {
    private var hits: List<Halt>? = null; private var bad = false
    init { val r = Drive.route; val m = Drive.now?.m ?: 0.0; if (r == null) hits = emptyList() else Drive.back { val h = try { Stops.find(s, r, m) } catch (_: Exception) { bad = true; emptyList() }; Drive.ui { hits = h; invalidate() } } }
    override fun onGetTemplate(): Template {
        val b = ListTemplate.Builder().setTitle(s.name).setHeaderAction(Action.BACK); val h = hits ?: return b.setLoading(true).build(); val l = ItemList.Builder()
        for (x in h) l.addItem(Row.Builder().setTitle(x.place.name).addText(Stops.ahead(x)).addText(listOfNotNull(Stops.extra(x), x.open?.second ?: x.place.more["info"]).joinToString(", ")).setImage(Cards.icon(carContext, s.icon, CarColor.BLUE)).setOnClickListener { Drive.addStop(x.place); screenManager.popToRoot() }.build())
        return b.setSingleList(l.setNoItemsMessage(if (bad) "Die Suche hat gerade nicht geklappt" else "Auf der weiteren Strecke gibt es nichts Passendes").build()).build()
    }
}

class PeopleScreen(c: CarContext) : Live(c, 25000) {
    override fun onGetTemplate(): Template {
        val f = Drive.fix?.at; val l = ItemList.Builder()
        for (e in Ha.people().take(limit(ConstraintManager.CONTENT_LIMIT_TYPE_LIST))) { val at = e.at ?: continue
            l.addItem(Row.Builder().setTitle(e.name).addText(listOfNotNull(f?.let { Units.dist(Geo.dist(it, at), Drive.imperial) }, when (e.state) { "home" -> "zuhause"; "not_home" -> "unterwegs"; "unknown", "unavailable" -> null; else -> e.state }).joinToString(", ").ifEmpty { "Standort" }).setImage(Cards.icon(Art.pin(e.name.take(1).uppercase(), Art.tint(e.name)))).setOnClickListener { start(Place(e.name, "", at)) }.build()) }
        l.setNoItemsMessage(if (Ha.ready) Ha.error.ifEmpty { "Niemand teilt gerade seinen Standort" } else "Erst am Handy bei Home Assistant anmelden")
        return ListTemplate.Builder().setTitle("Freunde und Familie").setHeaderAction(Action.BACK).setSingleList(l.build()).build()
    }
}

class HouseScreen(c: CarContext) : Live(c, 5000) {
    private fun pic(e: Entity) = House.pic(e)
    private fun say(e: Entity) = House.say(e)
    private fun tap(e: Entity) { Drive.back { try { Ha.tap(e); Thread.sleep(700); Ha.refresh(); Drive.ui { invalidate() } } catch (x: Exception) { Drive.ui { toast(x.message ?: "Das hat nicht geklappt") } } } }
    override fun onGetTemplate(): Template {
        val b = GridTemplate.Builder().setTitle("Haus").setHeaderAction(Action.BACK); val l = ItemList.Builder()
        for (e in Store.list("tiles").mapNotNull { Ha.states[it] }.take(limit(ConstraintManager.CONTENT_LIMIT_TYPE_GRID)))
            l.addItem(GridItem.Builder().setTitle(e.name).setText(say(e)).setImage(Cards.icon(carContext, pic(e), if (e.on) CarColor.YELLOW else CarColor.DEFAULT), GridItem.IMAGE_TYPE_ICON).setOnClickListener { if (e.risky) go(AskScreen(carContext, "${e.name}: ${if (e.state in setOf("locked", "closed")) "öffnen" else "schließen"}?") { tap(e) }) else tap(e) }.build())
        l.setNoItemsMessage(if (Ha.ready) Ha.error.ifEmpty { "Wähle am Handy unter Einstellungen aus, was hier stehen soll" } else "Erst am Handy bei Home Assistant anmelden")
        return b.setSingleList(l.build()).build()
    }
}

/** Nachfrage, bevor sich eine Tür oder ein Tor bewegt. */
class AskScreen(c: CarContext, private val q: String, private val yes: () -> Unit) : Screen(c) {
    override fun onGetTemplate(): Template = MessageTemplate.Builder(q).setTitle("Bitte bestätigen").setHeaderAction(Action.BACK).addAction(Cards.act("Ja") { yes(); screenManager.pop() }).addAction(Cards.act("Nein") { screenManager.pop() }).build()
}

class ChargeScreen(c: CarContext) : Live(c, 5000) {
    private fun time(e: Entity?): String? { val s = e?.state ?: return null; val m = Regex("(\\d{4})-(\\d\\d)-(\\d\\d)[T ](\\d\\d):(\\d\\d)").find(s) ?: return null; if (m.groupValues[1].toInt() < 2000) return "wartet auf die Preise"
        val z = try { java.time.OffsetDateTime.parse(s.replace(' ', 'T')).atZoneSameInstant(java.time.ZoneId.systemDefault()).toLocalDateTime() } catch (_: Exception) { java.time.LocalDateTime.of(m.groupValues[1].toInt(), m.groupValues[2].toInt(), m.groupValues[3].toInt(), m.groupValues[4].toInt(), m.groupValues[5].toInt()) }
        val d = java.time.temporal.ChronoUnit.DAYS.between(java.time.LocalDate.now(), z.toLocalDate()).toInt(); return (when (d) { 0 -> "heute "; 1 -> "morgen "; -1 -> "gestern "; else -> "%02d.%02d. ".format(z.dayOfMonth, z.monthValue) }) + "%02d:%02d".format(z.hour, z.minute) }
    private fun press(r: String, t: String): Action? = Ha.role(r)?.let { e -> Cards.act(t) { Drive.back { try { Ha.tap(e); Drive.ui { toast("$t ausgelöst") }; Thread.sleep(1500); Ha.refresh(); Drive.ui { invalidate() } } catch (x: Exception) { Drive.ui { toast(x.message ?: "Das hat nicht geklappt") } } } } }
    override fun onGetTemplate(): Template {
        val p = Pane.Builder(); var n = 0
        fun row(t: String, s: String?, i: Int) { if (s != null) { p.addRow(Row.Builder().setTitle(t).addText(s).setImage(Cards.icon(carContext, i, CarColor.GREEN)).build()); n++ } }
        fun value(r: String) = Ha.role(r)?.takeIf { it.state !in setOf("unknown", "unavailable") }?.let { listOf(it.state.toDoubleOrNull()?.let { v -> if (v == Math.floor(v)) "${v.toInt()}" else "%.2f".format(java.util.Locale.GERMANY, v) } ?: it.state, it.attr.optString("unit_of_measurement")).filter { x -> x.isNotEmpty() }.joinToString(" ") }
        row("Akkustand", value("soc"), R.drawable.ic_car); row("Geplanter Start", time(Ha.role("start")), R.drawable.ic_clock); row("Geplantes Ende", time(Ha.role("end")), R.drawable.ic_flash); row("Strompreis jetzt", value("price"), R.drawable.ic_euro)
        if (n == 0) p.addRow(Row.Builder().setTitle(if (Ha.ready) Ha.error.ifEmpty { "Ladeplanung einrichten" } else "Nicht angemeldet").addText(if (Ha.ready) "Am Handy unter Einstellungen die Werte zuordnen" else "Erst am Handy bei Home Assistant anmelden").build())
        listOfNotNull(press("cheap", "Wenn günstig"), press("now", "Jetzt laden") ?: press("stop", "Beenden")).take(2).forEach { p.addAction(it) }
        return PaneTemplate.Builder(p.build()).setTitle("Laden").setHeaderAction(Action.BACK).build()
    }
}
