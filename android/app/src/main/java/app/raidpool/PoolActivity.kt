package app.raidpool

import android.content.Intent
import android.os.Bundle

/** RAIDPool-Verwaltung als eigenes Fenster (Desktop-Modus oder Verknüpfung). */
class PoolActivity : BaseActivity() {
    private var web: RpWeb? = null
    override fun current() = web

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (!App.s.paired) { startActivity(Intent(this, MainActivity::class.java)); finish(); return }
        web = RpWeb(this, "pool").also { addWeb(it); it.load(); show(it) }
    }

    override fun onTab(k: String) {
        if (k == "pool") return
        startActivity(Intent(this, MainActivity::class.java).setAction(when (k) { "photos" -> "app.raidpool.PHOTOS"; "backup" -> BackupService.ACTION_OPEN; else -> Intent.ACTION_MAIN }))
        if (!desk) finish()
    }

    override fun backFallback() { finish() }
}
