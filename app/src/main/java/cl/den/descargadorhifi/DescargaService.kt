package cl.den.descargadorhifi

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.os.PowerManager

/**
 * Servicio en primer plano mientras haya descargas activas. Sin él, Android congela la app
 * en cuanto se abre el Separador de Pistas y las demás descargas se detienen.
 */
class DescargaService : Service() {

    companion object {
        private const val CANAL = "descargas"
        private const val ID = 1
        @Volatile private var corriendo = false

        fun iniciar(ctx: Context) {
            if (corriendo) return
            try { ctx.startForegroundService(Intent(ctx, DescargaService::class.java)) } catch (_: Exception) {}
        }
    }

    private var wakeLock: PowerManager.WakeLock? = null
    private val oyente: () -> Unit = {
        if (Cola.activos() == 0) {
            stopForeground(STOP_FOREGROUND_REMOVE)
            stopSelf()
        } else {
            getSystemService(NotificationManager::class.java).notify(ID, notificacion())
        }
    }

    override fun onCreate() {
        super.onCreate()
        corriendo = true
        getSystemService(NotificationManager::class.java)
            .createNotificationChannel(NotificationChannel(CANAL, "Descargas", NotificationManager.IMPORTANCE_LOW))
        if (Build.VERSION.SDK_INT >= 29) startForeground(ID, notificacion(), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        else startForeground(ID, notificacion())
        wakeLock = (getSystemService(Context.POWER_SERVICE) as PowerManager)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "DescargadorHiFi:descargas")
            .apply { acquire(6 * 60 * 60 * 1000L) }
        Cola.oyentes.add(oyente)
        oyente()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int = START_NOT_STICKY

    override fun onDestroy() {
        Cola.oyentes.remove(oyente)
        wakeLock?.let { if (it.isHeld) it.release() }
        corriendo = false
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun notificacion(): Notification {
        val bajando = Cola.trabajos.count { it.estado == Cola.Estado.DESCARGANDO }
        val enCola = Cola.trabajos.count { it.estado == Cola.Estado.EN_COLA }
        val abrir = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        return Notification.Builder(this, CANAL)
            .setSmallIcon(android.R.drawable.stat_sys_download)
            .setContentTitle("Descargador HiFi")
            .setContentText("Descargando $bajando" + if (enCola > 0) " · $enCola en cola" else "")
            .setContentIntent(abrir)
            .setOngoing(true)
            .build()
    }
}
