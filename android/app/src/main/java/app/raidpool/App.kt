package app.raidpool

import android.app.Application
import android.content.Context
import android.os.Build
import kotlin.properties.ReadWriteProperty
import kotlin.reflect.KProperty

class App : Application() {
    override fun onCreate() {
        super.onCreate()
        ctx = this
        BackupService.channel(this)
        BackupService.watch(this)
    }

    companion object {
        lateinit var ctx: App
        val s: Settings by lazy { Settings(ctx) }
    }
}

/** Einstellungen der App (nur für diese App lesbar). */
class Settings(c: Context) {
    private val p = c.getSharedPreferences("raidpool", Context.MODE_PRIVATE)

    private fun str(key: String) = object : ReadWriteProperty<Any?, String> {
        override fun getValue(thisRef: Any?, property: KProperty<*>) = p.getString(key, "") ?: ""
        override fun setValue(thisRef: Any?, property: KProperty<*>, value: String) { p.edit().putString(key, value).apply() }
    }

    var localUrl by str("localUrl")      // im Heimnetz, z. B. http://192.168.1.5:5010
    var publicUrl by str("publicUrl")    // eigene RAIDPool-Adresse für unterwegs (optional)
    var server by str("server")          // Name des Servers
    var token by str("token")            // Geräteschlüssel nach dem Koppeln
    var haUrl by str("haUrl")            // Home Assistant für unterwegs
    var haClientId by str("haClientId")
    var haRefresh by str("haRefresh")
    var haSlug by str("haSlug")
    var haIngress by str("haIngress")
    var skipVersion by str("skipVersion")
    var lastUpdateCheck: Long
        get() = p.getLong("lastUpdateCheck", 0)
        set(v) { p.edit().putLong("lastUpdateCheck", v).apply() }

    val paired get() = token.isNotEmpty()

    fun unpair() {
        p.edit().remove("token").remove("localUrl").remove("publicUrl").remove("server").remove("haRefresh").remove("haIngress").remove("haSlug").apply()
    }

    companion object {
        fun deviceName(): String {
            val m = Build.MODEL ?: "Android"
            val maker = (Build.MANUFACTURER ?: "").replaceFirstChar { it.uppercase() }
            return if (m.startsWith(maker, true)) m else "$maker $m".trim()
        }
    }
}
