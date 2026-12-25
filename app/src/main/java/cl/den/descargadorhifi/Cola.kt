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
import java.util.concurrent.Semaphore
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Cola de descargas: hasta [MAX] a la vez. Vive mientras viva el proceso (no la pantalla),
 * así las descargas siguen aunque se cierre la app o se abra el Separador de Pistas.
 */
object Cola {
    const val MAX = 5
    private const val ATASCO_MS = 5 * 60 * 1000L

    enum class Estado { EN_COLA, DESCARGANDO, LISTO, EN_ANALISIS, IMPORTANDO, IMPORTADO, ERROR }

    class Trabajo(val id: String, val url: String) {
        @Volatile var estado = Estado.EN_COLA
        @Volatile var titulo = url
        @Volatile var servicio = if (url.contains("qobuz", true)) "Qobuz" else if (url.isEmpty()) "" else "TIDAL"
        @Volatile var detalle = ""          // mensaje de error o informe de importación
        @Volatile var analizar = ""         // carpeta en DescargasHiFi
        @Volatile var biblioteca = ""       // carpeta del álbum ya importado
        @Volatile var validacion = ""       // igual · menor · sin_datos · sin_comparar
        @Volatile var resumen = ""          // resumen de la validación de calidad
        @Volatile var detalleCalidad = ""
        @Volatile var fase = ""
        @Volatile var porcentaje = -1
        @Volatile var hechos = 0
        @Volatile var total = 0
        @Volatile var mb = 0.0
        @Volatile var ultimoAvance = System.currentTimeMillis()
        @Volatile var abrirSolo = false     // abrir en el Separador al terminar
        val cancelado = AtomicBoolean(false)
        val liberado = AtomicBoolean(false)
        val atascado get() = estado == Estado.DESCARGANDO && System.currentTimeMillis() - ultimoAvance > ATASCO_MS
    }

    val trabajos = CopyOnWriteArrayList<Trabajo>()
    val oyentes = CopyOnWriteArraySet<() -> Unit>()

    private val hilos = Executors.newCachedThreadPool()
    private val permisos = Semaphore(MAX)
    private val serie = Executors.newSingleThreadExecutor()          // configurar, importar, validar: de a uno
    private val reloj = Executors.newSingleThreadScheduledExecutor() // barra de avance
    private val principal = Handler(Looper.getMainLooper())
    private val configurado = CountDownLatch(1)
    private var contador = 0
    private lateinit var app: Context
    lateinit var motor: PyObject
        private set

    /** Importar directo a la Biblioteca al validar (si no, se abre en el Separador para decidir). */
    var importarDirecto: Boolean
        get() = app.getSharedPreferences("descargador", Context.MODE_PRIVATE).getBoolean("importarDirecto", true)
        set(v) = app.getSharedPreferences("descargador", Context.MODE_PRIVATE).edit().putBoolean("importarDirecto", v).apply()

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
        serie.execute { cargarPendientes() }   // una vez por proceso: lo que quedó sin importar
        reloj.scheduleWithFixedDelay({ sondear() }, 1500, 1500, TimeUnit.MILLISECONDS)
    }

    fun enCurso() = trabajos.filter { it.estado == Estado.EN_COLA || it.estado == Estado.DESCARGANDO }
    fun activos() = enCurso().size
    fun pendientes() = trabajos.filter { it.estado == Estado.LISTO || it.estado == Estado.EN_ANALISIS }

    fun avisar() = principal.post { for (o in oyentes) o() }

    private val reUrl = Regex("""https?://[^\s"'<>]*(?:tidal\.com|qobuz\.com)[^\s"'<>]*""", RegexOption.IGNORE_CASE)

    private fun limpiar(bruto: String): String {
        var u = bruto.trimEnd('.', ',', ';', ':', '!', '?', ')', ']', '}', '»')
        u = u.substringBefore('#').substringBefore('?')
        if (u.endsWith("/u")) u = u.dropLast(2)
        return u.trimEnd('/')
    }

    /** Saca el primer enlace de un texto compartido y quita lo que sobra (?…, #…, /u final). */
    fun normalizarUrl(texto: String): String? = reUrl.find(texto)?.value?.let { limpiar(it) }

    /** Todos los enlaces de TIDAL o Qobuz del texto, limpios y sin repetir. */
    fun normalizarUrls(texto: String): List<String> = reUrl.findAll(texto).map { limpiar(it.value) }.distinct().toList()

    /** Agrega un enlace (o texto con un enlace); devuelve null si no hay enlace o ya está en curso. */
    fun agregar(texto: String): Trabajo? {
        val url = normalizarUrl(texto) ?: return null
        if (trabajos.any { it.url == url && it.estado != Estado.IMPORTADO && it.estado != Estado.ERROR }) return null
        val id = SimpleDateFormat("yyyyMMdd-HHmmss", Locale.ROOT).format(Date()) + "-" + (++contador)
        val t = Trabajo(id, url)
        trabajos.add(t)
        DescargaService.iniciar(app)
        avisar()
        hilos.execute { descargar(t) }
        return t
    }

    private fun liberar(t: Trabajo) {
        if (t.liberado.compareAndSet(false, true)) permisos.release()
    }

    private fun descargar(t: Trabajo) {
        permisos.acquireUninterruptibly()
        try {
            if (t.cancelado.get()) return
            configurado.await()
            t.estado = Estado.DESCARGANDO
            t.fase = "Preparando"
            t.ultimoAvance = System.currentTimeMillis()
            avisar()
            val r = try {
                JSONObject(motor.callAttr("descargar", t.id, t.url).toString())
            } catch (e: Throwable) {
                JSONObject().put("ok", false).put("mensaje", e.message ?: e.toString())
            }
            if (t.cancelado.get()) return
            if (r.optBoolean("ok")) {
                t.analizar = r.optString("analizar")
                t.titulo = r.optString("titulo", t.titulo)
                t.validacion = r.optString("validacion")
                t.resumen = r.optString("resumen")
                t.detalleCalidad = r.optString("detalle")
                t.detalle = r.optString("avisos")
                t.porcentaje = 100
                t.estado = Estado.LISTO
                when {
                    t.validacion == "menor" -> {}                 // queda en «Para revisar»
                    !importarDirecto -> t.abrirSolo = true
                    t.validacion == "sin_comparar" -> {}          // no se pudo comparar, o es una edición solo Atmos: decide Den
                    else -> importar(t)
                }
            } else {
                t.detalle = r.optString("mensaje")
                t.estado = Estado.ERROR
            }
        } finally {
            liberar(t)
            avisar()
        }
    }

    /** Barra de avance: consulta cada 1,5 s cuántas pistas lleva cada descarga. */
    private fun sondear() {
        var cambio = false
        for (t in trabajos) {
            if (t.estado != Estado.DESCARGANDO) continue
            try {
                val r = JSONObject(motor.callAttr("progreso", t.id).toString())
                val hechos = r.optInt("hechos")
                val mb = r.optDouble("mb", 0.0)
                if (hechos != t.hechos || mb != t.mb) t.ultimoAvance = System.currentTimeMillis()
                val fase = r.optString("fase").ifEmpty { t.fase }
                val pct = r.optInt("porcentaje", -1)
                if (hechos != t.hechos || mb != t.mb || pct != t.porcentaje || fase != t.fase || t.atascado) cambio = true
                t.hechos = hechos; t.mb = mb; t.total = r.optInt("total"); t.porcentaje = pct; t.fase = fase
            } catch (_: Throwable) {}
        }
        if (cambio) avisar()
    }

    fun marcar(t: Trabajo, e: Estado) {
        t.estado = e
        avisar()
    }

    fun importar(t: Trabajo) {
        val antes = if (t.estado == Estado.IMPORTANDO) Estado.LISTO else t.estado
        t.estado = Estado.IMPORTANDO
        avisar()
        serie.execute {
            try {
                val r = JSONObject(motor.callAttr("importar", t.id).toString())
                t.detalle = r.optString("informe")
                if (r.optBoolean("ok")) {
                    t.estado = Estado.IMPORTADO
                    t.biblioteca = r.optJSONArray("carpetas")?.optString(0) ?: ""
                    val m = r.optJSONArray("movidos") ?: JSONArray()
                    val rutas = Array(m.length()) { m.getString(it) }
                    // que los reproductores (UAPP, Cast Hi-Fi…) vean de inmediato lo importado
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

    /** Importa todas las pendientes salvo las que vinieron con menos calidad que el origen. Devuelve cuántas omitió. */
    fun importarTodo(): Int {
        val lista = pendientes()
        for (t in lista) if (t.validacion != "menor") importar(t)
        return lista.count { it.validacion == "menor" }
    }

    fun validar(t: Trabajo) {
        t.resumen = "Validando calidad…"
        avisar()
        serie.execute {
            try {
                val r = JSONObject(motor.callAttr("validar", t.id).toString())
                t.validacion = r.optString("estado")
                t.resumen = r.optString("resumen")
                t.detalleCalidad = r.optString("detalle")
            } catch (e: Throwable) {
                t.resumen = "No se pudo validar: " + (e.message ?: e.toString())
            }
            avisar()
        }
    }

    fun validarTodo() = pendientes().forEach { validar(it) }

    fun cancelar(t: Trabajo) {
        t.cancelado.set(true)
        trabajos.remove(t)
        liberar(t)   // libera su cupo de inmediato aunque Qobuz tarde en soltar la conexión
        avisar()
        serie.execute { try { motor.callAttr("cancelar", t.id) } catch (_: Throwable) {} }
    }

    fun descartar(t: Trabajo) {
        trabajos.remove(t)
        avisar()
        serie.execute { try { motor.callAttr("descartar", t.id) } catch (_: Throwable) {} }
    }

    /** Borra lo descargado y vuelve a descargar el mismo enlace desde cero. */
    fun desdeCero(t: Trabajo) {
        if (t.estado == Estado.EN_COLA || t.estado == Estado.DESCARGANDO) cancelar(t) else descartar(t)
        serie.execute { principal.post { agregar(t.url) } }
    }

    fun quitar(t: Trabajo) {
        trabajos.remove(t)
        avisar()
    }

    /** Cancela todo, borra todo lo pendiente de DescargasHiFi y vacía la lista. No toca la Biblioteca. */
    fun vaciarTodo() {
        val activos = enCurso()
        for (t in activos) { t.cancelado.set(true); liberar(t) }
        val ids = activos.joinToString(",") { it.id }
        trabajos.clear()
        avisar()
        serie.execute { try { motor.callAttr("vaciar", ids) } catch (_: Throwable) {} }
    }

    private fun cargarPendientes() {
        try {
            val arr = JSONArray(motor.callAttr("listar_pendientes", enCurso().joinToString(",") { it.id }).toString())
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                val id = o.getString("id")
                if (trabajos.any { it.id == id }) continue
                trabajos.add(0, Trabajo(id, o.optString("url")).apply {
                    estado = Estado.LISTO
                    analizar = o.optString("analizar")
                    titulo = o.optString("titulo", id)
                    validacion = o.optString("validacion")
                    resumen = o.optString("resumen")
                    detalleCalidad = o.optString("detalle")
                    porcentaje = 100
                })
            }
            if (arr.length() > 0) avisar()
        } catch (_: Throwable) {
            // sin permiso de archivos todavía: se verá al volver a abrir la app
        }
    }
}
