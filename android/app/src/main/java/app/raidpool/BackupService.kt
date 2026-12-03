package app.raidpool

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.net.ConnectivityManager
import android.net.Network
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper

/** Hält die Kartensicherung am Laufen, auch wenn die App im Hintergrund ist (Hinweis in der Statusleiste). */
class BackupService : Service() {
    private val h = Handler(Looper.getMainLooper())
    private val tick = object : Runnable { override fun run() { update(); h.postDelayed(this, 1500) } }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val n = note()
        if (Build.VERSION.SDK_INT >= 29) startForeground(ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC) else startForeground(ID, n)
        h.removeCallbacks(tick); h.post(tick)
        return START_NOT_STICKY
    }

    override fun onDestroy() { h.removeCallbacks(tick); super.onDestroy() }

    private fun note(): Notification {
        val j = CardBackup.job?.takeIf { it.optString("state") == "läuft" }
        val u = CardBackup.upJob?.takeIf { it.optString("state") == "läuft" }
        val (title, done, total) = when {
            j != null -> Triple("Karte wird gesichert", j.optInt("done"), j.optInt("total"))
            u != null -> Triple("Sicherung wird zum Server übertragen", u.optInt("done"), u.optInt("total"))
            else -> Triple("Kartensicherung", 0, 0)
        }
        val pi = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java).setAction(ACTION_OPEN), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val b = if (Build.VERSION.SDK_INT >= 26) Notification.Builder(this, CH) else @Suppress("DEPRECATION") Notification.Builder(this)
        return b.setSmallIcon(android.R.drawable.stat_sys_upload).setContentTitle(title)
            .setContentText(if (total > 0) "$done von $total Dateien" else "wird vorbereitet …")
            .setProgress(total, done, total == 0).setOngoing(true).setOnlyAlertOnce(true).setContentIntent(pi).build()
    }

    private fun update() {
        val busy = CardBackup.job?.optString("state") == "läuft" || CardBackup.upJob?.optString("state") == "läuft"
        if (!busy) { stopForeground(STOP_FOREGROUND_REMOVE); stopSelf(); return }
        (getSystemService(NOTIFICATION_SERVICE) as NotificationManager).notify(ID, note())
    }

    companion object {
        const val ID = 7
        const val CH = "backup"
        const val ACTION_OPEN = "app.raidpool.BACKUP"

        fun channel(c: Context) {
            if (Build.VERSION.SDK_INT >= 26) (c.getSystemService(NOTIFICATION_SERVICE) as NotificationManager)
                .createNotificationChannel(NotificationChannel(CH, "Kartensicherung", NotificationManager.IMPORTANCE_LOW))
        }

        fun start(c: Context) {
            channel(c)
            try { if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(Intent(c, BackupService::class.java)) else c.startService(Intent(c, BackupService::class.java)) } catch (e: Exception) { }
        }

        fun maybeStop(c: Context) { /* der Dienst beendet sich selbst, sobald nichts mehr läuft */ }

        /** Karten einstecken und Netzwechsel beobachten (solange die App läuft). */
        fun watch(c: Context) {
            val f = IntentFilter(Intent.ACTION_MEDIA_MOUNTED).apply { addDataScheme("file") }
            val r = object : BroadcastReceiver() { override fun onReceive(ctx: Context, i: Intent) { Handler(Looper.getMainLooper()).postDelayed({ Thread { CardBackup.checkMounted() }.start() }, 1500) } }
            if (Build.VERSION.SDK_INT >= 33) c.registerReceiver(r, f, Context.RECEIVER_EXPORTED) else c.registerReceiver(r, f)
            try {
                (c.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager).registerDefaultNetworkCallback(object : ConnectivityManager.NetworkCallback() {
                    override fun onAvailable(network: Network) { Server.invalidate(); Thread { CardBackup.kick() }.start() }
                })
            } catch (e: Exception) { }
        }
    }
}
