package cl.den.descargadorhifi

import android.content.Context
import android.media.MediaScannerConnection
import android.os.Handler
import android.os.Looper
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.CopyOnWriteArraySet
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors

/**
 * Cola de descargas: hasta [MAX] a la vez. Vive mientras viva el proceso (no la pantalla),
 * así las descargas siguen aunque se abra el Separador de Pistas.
 */
object Cola {
    const val MAX = 5

    enum class Estado(val texto: String) {
        EN_COLA("En cola"),
        DESCARGANDO("Descargando…"),
        LISTO("Listo para analizar"),
        EN_ANALISIS("Abierto en el Separador: cuando termines, importa o descarta"),
        IMPORTANDO("Importando a la Biblioteca…"),
        IMPORTADO("En la Biblioteca"),
        ERROR("Error")
    }

    class Trabajo(val id: String, val url: String) {
        @Volatile var estado = Estado.EN_COLA
        @Volatile var detalle = ""
        @Volatile var analizar = ""
        @Volatile var titulo = url
        @Volatile var servicio = if (url.contains("qobuz", true)) "Qobuz" else if (url.isEmpty()) "" else "TIDAL"
        /** Se abre solo en el Separador al terminar (no así las recuperadas de una sesión anterior). */
        @Volatile var abrirSolo = true
    }

    val trabajos = CopyOnWriteArrayList<Trabajo>()
    val oyentes = CopyOnWriteArraySet<() -> Unit>()

    private val descargas = Executors.newFixedThreadPool(MAX)
    private val serie = Executors.newSingleThreadExecutor()   // configurar, importar, descartar: de a uno
    private val principal = Handler(Looper.getMainLooper())
    private val configurado = CountDownLatch(1)
    private var contador = 0
    private lateinit var app: Context
    lateinit var motor: PyObject
        private set

    @Synchronized
    fun iniciar(ctx: Context) {
        if (::app.isInitialized) return
        app = ctx.applicationContext
        if (!Python.isStarted()) Python.start(AndroidPlatform(app))
        motor = Python.getInstance().getModule("motor")
        val ffmpeg = app.applicationInfo.nativeLibraryDir + "/libffmpeg.so"
        serie.execute {
            try { motor.callAttr("configurar_herramientas", ffmpeg) } catch (_: Throwable) {}
            configurado.countDown()
        }
        // Una sola vez por proceso: recupera lo descargado que quedó sin importar
        serie.execute { cargarPendientes() }
    }

    fun activos() = trabajos.count { it.estado == Estado.EN_COLA || it.estado == Estado.DESCARGANDO }

    fun avisar() = principal.post { for (o in oyentes) o() }

    /** Agrega una URL; devuelve null si ya está en la cola. */
    fun agregar(url: String): Trabajo? {
        if (trabajos.any { it.url == url && it.estado != Estado.IMPORTADO && it.estado != Estado.ERROR }) return null
        val id = SimpleDateFormat("yyyyMMdd-HHmmss", Locale.ROOT).format(Date()) + "-" + (++contador)
        val t = Trabajo(id, url)
        trabajos.add(t)
        DescargaService.iniciar(app)
        avisar()
        descargas.execute { descargar(t) }
        return t
    }

    private fun descargar(t: Trabajo) {
        configurado.await()
        t.estado = Estado.DESCARGANDO
        avisar()
        try {
            val r = JSONObject(motor.callAttr("descargar", t.id, t.url).toString())
            if (r.optBoolean("ok")) {
                t.analizar = r.optString("analizar")
                t.titulo = r.optString("titulo", t.titulo)
                t.detalle = if (r.optBoolean("avisos")) "Descargado con avisos:\n" + r.optString("mensaje")
                            else "${r.optInt("archivos")} canción(es) descargada(s)"
                t.estado = Estado.LISTO
            } else {
                t.detalle = r.optString("mensaje")
                t.estado = Estado.ERROR
            }
        } catch (e: Throwable) {
            t.detalle = e.message ?: e.toString()
            t.estado = Estado.ERROR
        }
        avisar()
    }

    fun marcar(t: Trabajo, e: Estado) {
        t.estado = e
        avisar()
    }

    fun importar(t: Trabajo) {
        val antes = t.estado
        t.estado = Estado.IMPORTANDO
        avisar()
        serie.execute {
            try {
                val r = JSONObject(motor.callAttr("importar", t.id).toString())
                t.detalle = r.optString("informe")
                if (r.optBoolean("ok")) {
                    t.estado = Estado.IMPORTADO
                    val m = r.optJSONArray("movidos") ?: JSONArray()
                    val rutas = Array(m.length()) { m.getString(it) }
                    // que los reproductores (UAPP, etc.) vean de inmediato lo importado
                    if (rutas.isNotEmpty()) MediaScannerConnection.scanFile(app, rutas, null, null)
                } else {
                    t.estado = antes
                }
            } catch (e: Throwable) {
                t.detalle = "No se pudo importar: " + (e.message ?: e.toString())
                t.estado = antes
            }
            t.abrirSolo = false
            avisar()
        }
    }

    fun descartar(t: Trabajo) {
        serie.execute {
            try { motor.callAttr("descartar", t.id) } catch (_: Throwable) {}
            trabajos.remove(t)
            avisar()
        }
    }

    fun quitar(t: Trabajo) {
        trabajos.remove(t)
        avisar()
    }

    fun reintentar(t: Trabajo) {
        trabajos.remove(t)
        agregar(t.url)
    }

    private fun cargarPendientes() {
        try {
            val arr = JSONArray(motor.callAttr("listar_pendientes").toString())
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                val id = o.getString("id")
                if (trabajos.any { it.id == id }) continue
                trabajos.add(0, Trabajo(id, o.optString("url")).apply {
                    estado = Estado.LISTO
                    analizar = o.optString("analizar")
                    titulo = o.optString("titulo", id)
                    detalle = "Descargado en una sesión anterior"
                    abrirSolo = false
                })
            }
            if (arr.length() > 0) avisar()
        } catch (_: Throwable) {
            // sin permiso de archivos todavía: se verá al volver a abrir la app
        }
    }
}
