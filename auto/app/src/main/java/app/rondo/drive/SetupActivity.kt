package app.rondo.drive

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.text.InputType
import android.view.View
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast

/** Einrichtung am Handy; im Auto wird nur noch bedient. */
class SetupActivity : Activity() {
    private lateinit var box: LinearLayout; private var url = ""
    override fun onCreate(b: Bundle?) { super.onCreate(b); box = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(px(20), px(16), px(20), px(40)) }
        setContentView(ScrollView(this).apply { fitsSystemWindows = true; setBackgroundColor(0xFF0B0D10.toInt()); addView(box) }); draw(); if (Ha.ready) Drive.back { Ha.refresh(); Drive.ui { draw() } } }

    private fun text(t: String, s: Float = 15f, c: Int = 0xFFA3ABB5.toInt(), top: Int = 6) = TextView(this).apply { text = t; textSize = s; setTextColor(c); setPadding(0, px(top), 0, px(4)) }
    private fun head(t: String) = box.addView(text(t, 21f, Color.WHITE, 26))
    private fun put(v: View) = box.addView(v, LinearLayout.LayoutParams(-1, -2).apply { topMargin = px(8) })
    private fun toast(s: String) = Toast.makeText(this, s, Toast.LENGTH_LONG).show()
    private fun field(h: String, v: String, secret: Boolean = false) = EditText(this).apply { hint = h; setText(v); setTextColor(Color.WHITE); setHintTextColor(0xFF6D7682.toInt()); background = shape(0xFF1B1F25.toInt(), px(16).toFloat()); setPadding(px(16), px(12), px(16), px(12)); setSingleLine(); inputType = if (secret) InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD else InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI }

    private fun draw() {
        box.removeAllViews()
        head("Aussehen")
        pick("Design", linkedMapOf("auto" to "Automatisch", "hell" to "Hell", "dunkel" to "Dunkel", "oled" to "Schwarz"), Store.design) { Store.design = it }
        pick("Kartenstil", MapHost.STYLES, Store.style) { Store.style = it }
        put(CheckBox(this).apply { text = "Verkehrslage auf der Karte"; setTextColor(Color.WHITE); textSize = 16f; isChecked = Store.traffic; setOnCheckedChangeListener { _, on -> Store.traffic = on } })
        head("Home Assistant")
        if (Ha.ready) { box.addView(text("Angemeldet bei ${Store.haUrl.substringAfter("://")}" + if (Ha.error.isNotEmpty()) "\n${Ha.error}" else "")); put(button("Abmelden") { Ha.logout(); draw() })
            put(button("Kacheln für „Haus“ wählen (${Store.list("tiles").size})") { many("Kacheln für „Haus“", Ha.states.values.filter { it.domain in Ha.USABLE }, "tiles") })
            put(button("Standorte ausblenden (${Store.list("hide").size})") { many("Diese Standorte ausblenden", Ha.states.values.filter { it.at != null && it.domain in setOf("person", "device_tracker") }, "hide") })
            head("Ladeplanung"); for ((r, n) in Ha.ROLES) put(button("$n: ${Ha.role(r)?.name ?: "nicht gewählt"}") { one(r, n) })
        } else { val f = field("https://homeassistant.example.com", Store.haUrl); put(f); put(button("Anmelden", 0xFF2F6FE0.toInt()) { if (f.text.isBlank()) toast("Bitte die Adresse eintragen") else { url = f.text.toString(); @Suppress("DEPRECATION") startActivityForResult(Intent(this, LoginActivity::class.java).putExtra("url", url), 7) } }) }

        head("Verkehr und Routen"); box.addView(text(if (Store.tomtom.isEmpty()) "Ohne TomTom-Schlüssel gibt es Routen ohne Verkehrslage." else "TomTom ist eingetragen."))
        val k = field("TomTom-Schlüssel", Store.tomtom, true); put(k)
        put(button("Speichern und prüfen") { val v = k.text.toString().trim(); if (v.isEmpty()) { Store.tomtom = ""; draw() } else Drive.back { Store.tomtom = v; val r = try { Routing.find(P(13.3777, 52.5163), P(13.2846, 52.5075), null, v, 0).first().source } catch (e: Exception) { "" }; Drive.ui { toast(if (r == "TomTom") "TomTom liefert Routen" else "TomTom nimmt den Schlüssel nicht an. Es bleibt bei Routen ohne Verkehrslage."); draw() } } })
        put(CheckBox(this).apply { text = "Sprachansagen"; setTextColor(Color.WHITE); textSize = 16f; isChecked = Store.voice; setOnCheckedChangeListener { _, on -> Store.voice = on } })

        head("Blitzerwarnung während der Fahrt"); box.addView(text("Wechselt an der Grenze von selbst. Nur fest eingebaute Blitzer aus OpenStreetMap, mobile sind nicht dabei. In allen anderen Ländern ist die Warnung aus."))
        for ((c, r) in CamRules.ALL) { val m = CamRules.mode(c, Store.camOwn)
            put(CheckBox(this).apply { text = "${r.name}\n${r.why}"; textSize = 15f; setTextColor(Color.WHITE); isChecked = m != CamRules.Mode.OFF; isEnabled = r.free; alpha = if (r.free) 1f else .55f
                setOnClickListener { val on = isChecked; if (on && r.mode == CamRules.Mode.OFF) { isChecked = false; AlertDialog.Builder(this@SetupActivity).setTitle("${r.name}: ${r.why}").setMessage("Wenn du die Warnung trotzdem einschaltest, trägst du das Risiko selbst.").setPositiveButton("Einschalten") { _, _ -> Store.setCam(c, true); draw() }.setNegativeButton("Aus lassen", null).show() } else { Store.setCam(c, on.takeIf { it != (r.mode != CamRules.Mode.OFF) }); draw() } } }) }
        put(button("Nach Updates suchen") { Updater.check(this, true) })
        box.addView(text("Rondo Drive ${BuildConfig.VERSION_NAME}\nKarte: OpenFreeMap, © OpenMapTiles, Daten © OpenStreetMap-Mitwirkende. Suche: Photon. Verkehr: © TomTom. Prüfe Anzeigen und Schilder immer selbst.", 12f, top = 30))
    }
    private fun pick(t: String, m: Map<String, String>, now: String, f: (String) -> Unit) { val k = m.keys.toList(); put(button("$t: ${m[now] ?: m.values.first()}") { AlertDialog.Builder(this).setTitle(t).setSingleChoiceItems(m.values.toTypedArray(), k.indexOf(now)) { d, i -> d.dismiss(); f(k[i]); draw() }.show() }) }
    private fun many(t: String, all: List<Entity>, key: String) {
        val l = all.sortedWith(compareBy({ it.id !in Store.list(key) }, { it.name.lowercase() })); val on = Store.list(key).toMutableList()
        if (l.isEmpty()) { toast(Ha.error.ifEmpty { "Es ist noch nichts geladen" }); return }
        AlertDialog.Builder(this).setTitle(t).setMultiChoiceItems(l.map { "${it.name}\n${it.id}" }.toTypedArray(), BooleanArray(l.size) { l[it].id in on }) { _, i, v -> if (v) on += l[i].id else on -= l[i].id }.setPositiveButton("Fertig") { _, _ -> Store.setList(key, on.distinct()); draw() }.show()
    }
    private fun one(r: String, n: String) {
        val d = if (r in setOf("now", "cheap", "stop")) setOf("script", "button", "input_button", "scene") else setOf("sensor", "input_datetime", "number", "input_number"); val l = Ha.states.values.filter { it.domain in d }.sortedBy { it.name.lowercase() }
        AlertDialog.Builder(this).setTitle(n).setItems((listOf("Nichts") + l.map { "${it.name}\n${it.id}" }).toTypedArray()) { _, i -> Store.set("charge.$r", if (i == 0) "" else l[i - 1].id); draw() }.show()
    }
    @Deprecated("alt") override fun onActivityResult(q: Int, r: Int, i: Intent?) { @Suppress("DEPRECATION") super.onActivityResult(q, r, i); val c = i?.getStringExtra("code"); if (q == 7 && r == RESULT_OK && c != null) Drive.back { try { Ha.login(url, c); Drive.ui { toast("Angemeldet"); draw() } } catch (e: Exception) { Drive.ui { toast(e.message ?: "Anmeldung fehlgeschlagen") } } } }
}
