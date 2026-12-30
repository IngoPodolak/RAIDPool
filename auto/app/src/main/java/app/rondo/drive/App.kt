package app.rondo.drive

import android.app.Application
import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import org.maplibre.android.MapLibre

class App : Application() {
    override fun onCreate() {
        super.onCreate(); Store.init(this); Drive.init(this)
        try { MapLibre.getInstance(this) } catch (_: Throwable) { }    // in Tests ohne Grafikteil
    }
}

/** Einstellungen, nur auf diesem Gerät. */
object Store {
    private lateinit var p: android.content.SharedPreferences
    fun init(c: Context) { p = c.getSharedPreferences("drive", Context.MODE_PRIVATE) }
    fun get(k: String, d: String = "") = p.getString(k, d) ?: d
    fun set(k: String, v: String) = p.edit().putString(k, v).apply()
    var haUrl get() = get("ha.url"); set(v) = set("ha.url", v)
    var haToken get() = get("ha.refresh"); set(v) = set("ha.refresh", v)
    var tomtom get() = get("tomtom"); set(v) { set("tomtom", v); Routing.forget() }
    var voice get() = get("voice", "1") == "1"; set(v) = set("voice", if (v) "1" else "0")

    fun list(k: String): List<String> = try { JSONArray(get(k, "[]")).strs() } catch (_: Exception) { emptyList() }
    fun setList(k: String, v: List<String>) = set(k, JSONArray(v).toString())
    val camOwn: Map<String, Boolean> get() = try { val j = JSONObject(get("cams", "{}")); j.keys().asSequence().associateWith { j.getBoolean(it) } } catch (_: Exception) { emptyMap() }
    fun setCam(code: String, on: Boolean?) { val j = JSONObject(get("cams", "{}")); if (on == null) j.remove(code) else j.put(code, on); set("cams", j.toString()) }

    /** Favoriten und letzte Ziele. */
    fun places(k: String): List<Place> = try { JSONArray(get(k, "[]")).objs().map { Place(it.optString("n"), it.optString("s"), P(it.getDouble("x"), it.getDouble("y"))) } } catch (_: Exception) { emptyList() }
    fun setPlaces(k: String, v: List<Place>) = set(k, JSONArray(v.map { JSONObject().put("n", it.name).put("s", it.sub).put("x", it.at.lon).put("y", it.at.lat) }).toString())
    fun visited(x: Place) = setPlaces("last", (listOf(x) + places("last").filter { Geo.dist(it.at, x.at) > 40 }).take(12))
}
