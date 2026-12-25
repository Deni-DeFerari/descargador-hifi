package cl.den.descargadorhifi

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.provider.Settings
import android.text.InputType
import android.text.TextUtils
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowInsets
import android.widget.Button
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.Switch
import android.widget.TextView
import android.widget.Toast
import cl.den.descargadorhifi.Cola.Estado
import java.util.concurrent.Executors

class MainActivity : Activity() {

    // Paleta oscura hi-fi (misma línea que Cast Hi-Fi y el Separador de Pistas)
    private val FONDO = 0xFF0F0F10.toInt()
    private val SUPERFICIE = 0xFF1A1A1D.toInt()
    private val SUPERFICIE2 = 0xFF26262A.toInt()
    private val TEXTO = 0xFFF2F2F2.toInt()
    private val TENUE = 0xFF9A9AA2.toInt()
    private val ORO = 0xFFC9A86A.toInt()
    private val VERDE = 0xFF7BC88A.toInt()
    private val ROJO = 0xFFE57373.toInt()
    private val AMBAR = 0xFFE0B050.toInt()

    private lateinit var inputUrl: EditText
    private lateinit var resumenCola: TextView
    private lateinit var secEnCurso: LinearLayout
    private lateinit var secRevisar: LinearLayout
    private lateinit var secBiblioteca: LinearLayout
    private lateinit var titEnCurso: TextView
    private lateinit var titRevisar: TextView
    private lateinit var titBiblioteca: TextView
    private val tareas = Executors.newSingleThreadExecutor()   // logins y prueba de FFmpeg
    private var visible = false
    private val ffmpegPath by lazy { applicationInfo.nativeLibraryDir + "/libffmpeg.so" }
    private val prefs by lazy { getSharedPreferences("descargador", MODE_PRIVATE) }

    /** Tarjetas ya dibujadas: se reutilizan para que la barra avance sin parpadeos. */
    private class Tarjeta(val vista: View, val firma: String, val barra: ProgressBar?, val avance: TextView?)
    private val tarjetas = HashMap<String, Tarjeta>()

    private val oyente: () -> Unit = {
        dibujar()
        abrirSiguiente()
    }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    private fun fondo(color: Int, radio: Int = 14, borde: Int = 0) = GradientDrawable().apply {
        setColor(color)
        cornerRadius = dp(radio).toFloat()
        if (borde != 0) setStroke(dp(1), borde)
    }

    // ------------------------------------------------------------ Pantalla

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Cola.iniciar(this)
        window.statusBarColor = FONDO
        window.navigationBarColor = FONDO
        pedirPermisos()

        val raiz = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(18), dp(14), dp(18), dp(28))
        }

        // Encabezado: ícono, nombre y ajustes
        val cabecera = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        cabecera.addView(ImageView(this).apply {
            setImageResource(R.drawable.ic_launcher_foreground)
            background = fondo(0xFF1C1712.toInt(), 12)
        }, LinearLayout.LayoutParams(dp(44), dp(44)))
        cabecera.addView(LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12), 0, 0, 0)
            addView(texto("Descargador HiFi", 21f, TEXTO, true))
            addView(texto("TIDAL · Qobuz · calidad de origen", 12f, TENUE))
        }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        cabecera.addView(boton("⚙", SUPERFICIE2) { ajustes() }, LinearLayout.LayoutParams(dp(48), dp(48)))
        raiz.addView(cabecera)

        // Agregar enlace
        val tarjetaAgregar = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = fondo(SUPERFICIE, 16)
            setPadding(dp(14), dp(12), dp(14), dp(14))
        }
        inputUrl = EditText(this).apply {
            hint = "Copia enlaces de TIDAL o Qobuz: se pegan solos aquí (puedes juntar varios)"
            setHintTextColor(TENUE)
            setTextColor(TEXTO)
            textSize = 14f
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_VARIATION_URI
            minLines = 1
            maxLines = 6
            background = fondo(SUPERFICIE2, 10)
            setPadding(dp(12), dp(10), dp(12), dp(10))
        }
        tarjetaAgregar.addView(inputUrl)
        val filaAgregar = fila()
        filaAgregar.addView(boton("📋  Pegar", SUPERFICIE2) { pegar(true) }, peso(1f, derecha = 8))
        filaAgregar.addView(boton("⬇  Descargar", ORO, oscuro = true) { encolar() }, peso(1.4f))
        tarjetaAgregar.addView(filaAgregar, margenArriba(10))
        raiz.addView(tarjetaAgregar, margenArriba(18))

        // Acciones generales
        val acciones = fila()
        acciones.addView(boton("📚  Importar todo", SUPERFICIE2, chico = true) { importarTodo() }, peso(1.25f, derecha = 6))
        acciones.addView(boton("✔  Validar", SUPERFICIE2, chico = true) { validarTodo() }, peso(1f, derecha = 6))
        acciones.addView(boton("🗑  Vaciar", SUPERFICIE2, chico = true) { confirmarVaciar() }, peso(1f))
        raiz.addView(acciones, margenArriba(12))

        resumenCola = texto("", 12f, TENUE)
        raiz.addView(resumenCola, margenArriba(10))

        // Secciones
        titEnCurso = titulo(); secEnCurso = columna()
        titRevisar = titulo(); secRevisar = columna()
        titBiblioteca = titulo(); secBiblioteca = columna()
        for ((t, s) in listOf(titEnCurso to secEnCurso, titRevisar to secRevisar, titBiblioteca to secBiblioteca)) {
            raiz.addView(t, margenArriba(20))
            raiz.addView(s, margenArriba(8))
        }

        setContentView(ScrollView(this).apply {
            setBackgroundColor(FONDO)
            isFillViewport = true
            addView(raiz)
            // 1.4: desde Android 15 la app se dibuja también detrás de las barras del sistema (targetSdk 35): sin este margen,
            // el encabezado quedaba bajo la barra de estado. Antes de Android 15 estos valores llegan en 0. Incluye el teclado.
            setOnApplyWindowInsetsListener { v, i ->
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                    val m = i.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout() or WindowInsets.Type.ime())
                    v.setPadding(m.left, m.top, m.right, m.bottom)
                } else {
                    @Suppress("DEPRECATION")
                    v.setPadding(i.systemWindowInsetLeft, i.systemWindowInsetTop, i.systemWindowInsetRight, i.systemWindowInsetBottom)
                }
                i
            }
        })
        recibirCompartido(intent)
        dibujar()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        recibirCompartido(intent)
    }

    override fun onResume() {
        super.onResume()
        visible = true
        Cola.oyentes.add(oyente)
        dibujar()
        abrirSiguiente()
    }

    override fun onPause() {
        visible = false
        Cola.oyentes.remove(oyente)
        super.onPause()
    }

    override fun onDestroy() {
        tareas.shutdown()
        super.onDestroy()
    }

    // ------------------------------------------------------------ Enlaces

    /** "Compartir → Descargador HiFi" desde TIDAL o Qobuz: se descarga al tiro. */
    private fun recibirCompartido(i: Intent?) {
        if (i?.action != Intent.ACTION_SEND) return
        val texto = i.getStringExtra(Intent.EXTRA_TEXT) ?: return
        setIntent(Intent())
        agregarTodos(texto)
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        // Android solo deja leer el portapapeles con la app en primer plano y con foco
        if (hasFocus) pegar(false)
    }

    private fun pegar(manual: Boolean) {
        val cm = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        val clip = (try { cm.primaryClip } catch (_: Exception) { null })
        val texto = clip?.takeIf { it.itemCount > 0 }?.getItemAt(0)?.coerceToText(this)?.toString()
        val urls = texto?.let { Cola.normalizarUrls(it) }.orEmpty()
        if (urls.isEmpty()) {
            if (manual) toast("No hay un enlace de TIDAL o Qobuz en el portapapeles")
            return
        }
        val firma = urls.joinToString(" ")
        if (!manual && firma == prefs.getString("ultimoPegado", null)) return   // no repegar lo mismo
        prefs.edit().putString("ultimoPegado", firma).apply()
        // Se suman a lo que ya está en el campo: así se juntan varios enlaces y se descargan de una vez
        val enCampo = Cola.normalizarUrls(inputUrl.text.toString())
        val nuevos = urls.filter { u -> u !in enCampo && Cola.trabajos.none { it.url == u && it.estado != Estado.IMPORTADO } }
        if (nuevos.isEmpty()) {
            if (manual) toast("Ese enlace ya está en el campo o en la lista")
            return
        }
        val todos = (enCampo + nuevos).joinToString("\n")
        inputUrl.setText(todos)
        inputUrl.setSelection(todos.length)
        toast(if (enCampo.isEmpty() && nuevos.size == 1) "Enlace pegado (ya sin el texto que sobraba)"
              else "${enCampo.size + nuevos.size} enlaces listos: pulsa Descargar")
    }

    private fun encolar() {
        val texto = inputUrl.text.toString()
        if (Cola.normalizarUrls(texto).isEmpty()) {
            toast("No encontré un enlace de TIDAL o Qobuz")
            return
        }
        inputUrl.setText("")   // limpio para los siguientes enlaces
        agregarTodos(texto)
    }

    /** Agrega a la cola todos los enlaces del texto (uno o varios). */
    private fun agregarTodos(texto: String) {
        val urls = Cola.normalizarUrls(texto)
        if (urls.isEmpty()) { toast("No encontré un enlace de TIDAL o Qobuz"); return }
        val agregados = urls.count { Cola.agregar(it) != null }
        val repetidos = urls.size - agregados
        toast(when {
            agregados == 0 -> "Ya se está descargando"
            urls.size == 1 -> "Agregado a la cola"
            else -> "$agregados agregados a la cola" + if (repetidos > 0) " ($repetidos ya estaban)" else ""
        })
    }

    // ------------------------------------------------------------ Lista

    private fun dibujar() {
        val lista = Cola.trabajos.toList().asReversed()   // lo más reciente arriba
        val enCurso = lista.filter { it.estado == Estado.EN_COLA || it.estado == Estado.DESCARGANDO }
        val revisar = lista.filter { it.estado == Estado.LISTO || it.estado == Estado.EN_ANALISIS ||
                                     it.estado == Estado.IMPORTANDO || it.estado == Estado.ERROR }
        val biblio = lista.filter { it.estado == Estado.IMPORTADO }

        val bajando = enCurso.count { it.estado == Estado.DESCARGANDO }
        resumenCola.text = if (lista.isEmpty()) "Sin descargas. Comparte un álbum desde TIDAL o Qobuz, o pega su enlace."
            else "$bajando de ${Cola.MAX} descargando · ${enCurso.size - bajando} en espera · " +
                 (if (Cola.importarDirecto) "se importan solas al validar" else "se abren en el Separador")

        titEnCurso.text = "EN CURSO · ${enCurso.size}"
        titRevisar.text = "PARA REVISAR · ${revisar.size}"
        titBiblioteca.text = "EN LA BIBLIOTECA · ${biblio.size}"
        titEnCurso.visibility = if (enCurso.isEmpty()) View.GONE else View.VISIBLE
        titRevisar.visibility = if (revisar.isEmpty()) View.GONE else View.VISIBLE
        titBiblioteca.visibility = if (biblio.isEmpty()) View.GONE else View.VISIBLE

        val vivos = HashSet<String>()
        for ((sec, grupo) in listOf(secEnCurso to enCurso, secRevisar to revisar, secBiblioteca to biblio)) {
            sec.removeAllViews()
            for (t in grupo) {
                vivos.add(t.id)
                val firma = "${t.estado}|${t.validacion}|${t.resumen}|${t.detalle}|${t.titulo}|${t.atascado}"
                var tj = tarjetas[t.id]
                if (tj == null || tj.firma != firma) {
                    tj = tarjeta(t, firma)
                    tarjetas[t.id] = tj
                }
                actualizarAvance(t, tj)
                (tj.vista.parent as? ViewGroup)?.removeView(tj.vista)
                sec.addView(tj.vista, margenArriba(0, abajo = 10))
            }
        }
        tarjetas.keys.retainAll(vivos)
    }

    private fun actualizarAvance(t: Cola.Trabajo, tj: Tarjeta) {
        val barra = tj.barra ?: return
        val avance = tj.avance ?: return
        val mb = "%.0f MB".format(t.mb)
        val fase = t.fase.ifEmpty { "Descargando" }
        if (t.estado == Estado.EN_COLA) {
            barra.isIndeterminate = false
            barra.progress = 0
            avance.text = "En espera de un cupo libre"
        } else if (t.porcentaje < 0) {
            barra.isIndeterminate = true
            avance.text = "$fase · ${t.hechos} pista(s) · $mb"
        } else {
            barra.isIndeterminate = false
            barra.progress = t.porcentaje
            val pistas = if (t.total > 0) "${t.hechos}/${t.total} pistas" else "${t.hechos} pistas"
            avance.text = "$fase · $pistas · ${t.porcentaje} % · $mb"
        }
        if (t.atascado) {
            avance.setTextColor(AMBAR)
            avance.text = avance.text.toString() + "\nSin avance hace más de 5 min: cancélala o reiníciala desde cero."
        } else {
            avance.setTextColor(TENUE)
        }
    }

    private fun tarjeta(t: Cola.Trabajo, firma: String): Tarjeta {
        val caja = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = fondo(SUPERFICIE, 14)
            setPadding(dp(14), dp(12), dp(14), dp(12))
        }
        // Título con el servicio
        val cab = fila().apply { gravity = Gravity.CENTER_VERTICAL }
        if (t.servicio.isNotEmpty()) cab.addView(TextView(this).apply {
            text = t.servicio.uppercase()
            textSize = 10f
            setTypeface(null, Typeface.BOLD)
            setTextColor(if (t.servicio == "Qobuz") 0xFF8FB8FF.toInt() else 0xFF7FE0D0.toInt())
            background = fondo(SUPERFICIE2, 6)
            setPadding(dp(6), dp(2), dp(6), dp(2))
        }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { rightMargin = dp(8) })
        cab.addView(texto(if (t.titulo == t.url) "Consultando el álbum…" else t.titulo, 15f, TEXTO, true).apply {
            maxLines = 2
            ellipsize = TextUtils.TruncateAt.END
        }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        caja.addView(cab)

        var barra: ProgressBar? = null
        var avance: TextView? = null
        val botones = fila()
        fun accion(etiqueta: String, color: Int = SUPERFICIE2, f: () -> Unit) {
            if (botones.childCount > 0) (botones.getChildAt(botones.childCount - 1).layoutParams as LinearLayout.LayoutParams).rightMargin = dp(6)
            botones.addView(boton(etiqueta, color, chico = true) { f() }, peso(1f))
        }

        when (t.estado) {
            Estado.EN_COLA, Estado.DESCARGANDO -> {
                barra = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
                    max = 100
                    progressTintList = ColorStateList.valueOf(ORO)
                    progressBackgroundTintList = ColorStateList.valueOf(SUPERFICIE2)
                    indeterminateTintList = ColorStateList.valueOf(ORO)
                }
                caja.addView(barra, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(8)).apply { topMargin = dp(10) })
                avance = texto("", 12f, TENUE)
                caja.addView(avance, margenArriba(6))
                accion("✕  Cancelar") { Cola.cancelar(t) }
                accion("↻  Desde cero") { Cola.desdeCero(t) }
            }
            Estado.LISTO, Estado.EN_ANALISIS, Estado.IMPORTANDO -> {
                caja.addView(insignia(t), margenArriba(8))
                if (t.detalleCalidad.isNotBlank()) caja.addView(desplegable(t.detalleCalidad), margenArriba(4))
                if (t.estado == Estado.IMPORTANDO) caja.addView(texto("Importando a la Biblioteca…", 12f, ORO), margenArriba(6))
                if (t.estado == Estado.EN_ANALISIS) caja.addView(texto("Abierta en el Separador: cuando termines, impórtala o descártala.", 12f, TENUE), margenArriba(6))
                if (t.detalle.isNotBlank()) caja.addView(desplegable(t.detalle), margenArriba(4))
                if (t.estado != Estado.IMPORTANDO) {
                    accion("📚  Importar", if (t.validacion == "menor") SUPERFICIE2 else 0xFF3A3222.toInt()) { importarUna(t) }
                    accion("🔍  Analizar") { abrirEnSeparador(t, t.analizar) }
                    accion("↻  De cero") { Cola.desdeCero(t) }
                    accion("🗑") { confirmarDescartar(t) }
                }
            }
            Estado.ERROR -> {
                caja.addView(texto("✖  No se pudo descargar", 13f, ROJO, true), margenArriba(8))
                if (t.detalle.isNotBlank()) caja.addView(desplegable(t.detalle), margenArriba(4))
                accion("↻  Desde cero") { Cola.desdeCero(t) }
                accion("✕  Quitar") { Cola.quitar(t) }
            }
            Estado.IMPORTADO -> {
                if (t.resumen.isNotBlank()) caja.addView(insignia(t), margenArriba(8))
                caja.addView(texto(t.detalle, 12f, VERDE), margenArriba(4))
                if (t.biblioteca.isNotEmpty()) accion("🔍  Abrir en el Separador") { abrirEnSeparador(t, t.biblioteca) }
                accion("✕  Quitar de la lista") { Cola.quitar(t) }
            }
        }
        if (botones.childCount > 0) caja.addView(botones, margenArriba(10))
        return Tarjeta(caja, firma, barra, avance)
    }

    /** Resultado de la validación de calidad, con su color. */
    private fun insignia(t: Cola.Trabajo): TextView {
        val color: Int
        val borde: Int
        when (t.validacion) {
            "igual" -> { color = VERDE; borde = 0xFF2C4A33.toInt() }
            "menor" -> { color = ROJO; borde = 0xFF5A2A2A.toInt() }
            else -> { color = AMBAR; borde = 0xFF4D4226.toInt() }
        }
        return texto(t.resumen.ifBlank { "Calidad sin validar" }, 12.5f, color).apply {
            background = fondo(0x00000000, 8, borde)
            setPadding(dp(10), dp(6), dp(10), dp(6))
        }
    }

    /** Texto que muestra 3 líneas y se expande con un toque. */
    private fun desplegable(s: String) = texto(s, 12f, TENUE).apply {
        maxLines = 3
        ellipsize = TextUtils.TruncateAt.END
        setOnClickListener { maxLines = if (maxLines == 3) Int.MAX_VALUE else 3 }
    }

    // ------------------------------------------------------------ Acciones

    private fun importarUna(t: Cola.Trabajo) {
        if (t.validacion != "menor") { Cola.importar(t); return }
        AlertDialog.Builder(this)
            .setTitle("Calidad menor que el origen")
            .setMessage(t.resumen + "\n\n¿Importarla igual a la Biblioteca? También puedes descargarla desde cero.")
            .setPositiveButton("Importar igual") { _, _ -> Cola.importar(t) }
            .setNeutralButton("Desde cero") { _, _ -> Cola.desdeCero(t) }
            .setNegativeButton("Cancelar", null)
            .show()
    }

    private fun importarTodo() {
        if (Cola.pendientes().isEmpty()) { toast("No hay descargas pendientes de importar"); return }
        val omitidas = Cola.importarTodo()
        toast(if (omitidas > 0) "Importando… $omitidas quedaron fuera por tener menos calidad que el origen" else "Importando todo a la Biblioteca…")
    }

    private fun validarTodo() {
        if (Cola.pendientes().isEmpty()) { toast("No hay descargas pendientes que validar"); return }
        Cola.validarTodo()
        toast("Comparando la calidad con TIDAL y Qobuz…")
    }

    private fun confirmarVaciar() {
        AlertDialog.Builder(this)
            .setTitle("¿Vaciar todo?")
            .setMessage("Se cancelan las descargas en curso, se borra de DescargasHiFi todo lo que no se ha importado y se limpia la lista.\n\nLo que ya está en la Biblioteca no se toca.")
            .setPositiveButton("Vaciar") { _, _ -> Cola.vaciarTodo(); tarjetas.clear(); dibujar() }
            .setNegativeButton("Cancelar", null)
            .show()
    }

    private fun confirmarDescartar(t: Cola.Trabajo) {
        AlertDialog.Builder(this)
            .setTitle("¿Descartar esta descarga?")
            .setMessage("«${t.titulo}» se borra de DescargasHiFi de forma permanente y no se importa a la Biblioteca.")
            .setPositiveButton("Descartar") { _, _ -> Cola.descartar(t) }
            .setNegativeButton("Cancelar", null)
            .show()
    }

    /** Con "importar directo" desactivado: abre sola la siguiente descarga en el Separador, de a una. */
    private fun abrirSiguiente() {
        if (!visible || Cola.trabajos.any { it.estado == Estado.EN_ANALISIS }) return
        val t = Cola.trabajos.firstOrNull { it.estado == Estado.LISTO && it.abrirSolo } ?: return
        abrirEnSeparador(t, t.analizar)
    }

    private fun abrirEnSeparador(t: Cola.Trabajo, carpeta: String) {
        t.abrirSolo = false
        val i = Intent("cl.den.pistas.ABRIR_CARPETA")
            .setPackage("cl.den.pistas")
            .putExtra("path", carpeta)
            .putExtra("mode", "analizar")
            .putExtra("title", t.titulo)
        try {
            startActivity(i)
            if (t.estado == Estado.LISTO) Cola.marcar(t, Estado.EN_ANALISIS)
        } catch (_: ActivityNotFoundException) {
            toast("No encontré el Separador de Pistas (4.8 o superior)")
        }
    }

    // ------------------------------------------------------------ Ajustes

    private fun ajustes() {
        val caja = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(12), dp(20), dp(4))
        }
        val directo = Switch(this).apply {
            text = "Importar directo a la Biblioteca cuando la calidad coincide con el origen"
            setTextColor(TEXTO)
            isChecked = Cola.importarDirecto
            setOnCheckedChangeListener { _, v -> Cola.importarDirecto = v; dibujar() }
        }
        caja.addView(directo)
        caja.addView(texto("Si lo desactivas, cada descarga se abre en Analizar del Separador y tú decides.", 12f, TENUE), margenArriba(4))

        caja.addView(texto("Cuentas", 15f, TEXTO, true), margenArriba(18))
        val token = EditText(this).apply {
            hint = "Token de Qobuz o URL «Oops» de TIDAL"
            setHintTextColor(TENUE)
            setTextColor(TEXTO)
            setSingleLine(true)
        }
        caja.addView(token, margenArriba(6))
        val resultado = texto("TIDAL: pulsa «Login TIDAL» con el campo vacío para obtener el enlace.", 12f, TENUE)
        resultado.setTextIsSelectable(true)
        val filaLogin = fila()
        filaLogin.addView(boton("Login TIDAL", SUPERFICIE2, chico = true) {
            val v = token.text.toString()
            ejecutar(resultado) { Cola.motor.callAttr("login_tidal", v).toString() }
        }, peso(1f, derecha = 6))
        filaLogin.addView(boton("Login Qobuz", SUPERFICIE2, chico = true) {
            val v = token.text.toString()
            ejecutar(resultado) { Cola.motor.callAttr("login_qobuz", v).toString() }
        }, peso(1f))
        caja.addView(filaLogin, margenArriba(8))
        caja.addView(boton("🔍  Probar FFmpeg", SUPERFICIE2, chico = true) {
            ejecutar(resultado) { Cola.motor.callAttr("probar_ffmpeg", ffmpegPath).toString() }
        }, margenArriba(8))
        caja.addView(resultado, margenArriba(10))

        AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle("Ajustes")
            .setView(ScrollView(this).apply { addView(caja) })
            .setPositiveButton("Cerrar", null)
            .show()
    }

    private fun ejecutar(destino: TextView, tarea: () -> String) {
        destino.text = "Procesando…"
        destino.setTextColor(TENUE)
        tareas.execute {
            val r = try { tarea() } catch (e: Exception) { "Error: ${e.message}" }
            runOnUiThread {
                destino.text = r
                destino.setTextColor(if (r.startsWith("❌") || r.startsWith("Error")) ROJO else TEXTO)
            }
        }
    }

    // ------------------------------------------------------------ Piezas de interfaz

    private fun texto(s: String, tam: Float, color: Int, negrita: Boolean = false) = TextView(this).apply {
        text = s
        textSize = tam
        setTextColor(color)
        if (negrita) setTypeface(null, Typeface.BOLD)
    }

    private fun titulo() = texto("", 12f, TENUE, true).apply { letterSpacing = 0.08f }

    private fun columna() = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }

    private fun fila() = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }

    private fun boton(etiqueta: String, color: Int, oscuro: Boolean = false, chico: Boolean = false, f: () -> Unit) =
        Button(this).apply {
            text = etiqueta
            isAllCaps = false
            textSize = if (chico) 12.5f else 14f
            setTextColor(if (oscuro) 0xFF1A1408.toInt() else TEXTO)
            if (oscuro) setTypeface(null, Typeface.BOLD)
            background = fondo(color, 12)
            stateListAnimator = null
            minHeight = dp(if (chico) 38 else 46)
            minimumHeight = dp(if (chico) 38 else 46)
            setPadding(dp(8), 0, dp(8), 0)
            setOnClickListener { f() }
        }

    private fun peso(p: Float, derecha: Int = 0) =
        LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, p).apply { rightMargin = dp(derecha) }

    private fun margenArriba(arriba: Int, abajo: Int = 0) =
        LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
            .apply { topMargin = dp(arriba); bottomMargin = dp(abajo) }

    private fun toast(s: String) = Toast.makeText(this, s, Toast.LENGTH_SHORT).show()

    private fun pedirPermisos() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R && !Environment.isExternalStorageManager()) {
            startActivity(Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, Uri.parse("package:$packageName")))
        }
        // la notificación del servicio de descargas
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
        }
    }
}
