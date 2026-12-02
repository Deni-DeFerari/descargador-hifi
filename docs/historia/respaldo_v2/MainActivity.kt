package cl.den.descargadorhifi

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.graphics.Typeface
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.provider.Settings
import android.text.TextUtils
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import cl.den.descargadorhifi.Cola.Estado
import java.util.concurrent.Executors

class MainActivity : Activity() {
    private lateinit var inputUrl: EditText
    private lateinit var inputToken: EditText
    private lateinit var resultado: TextView
    private lateinit var tituloCola: TextView
    private lateinit var listaCola: LinearLayout
    private val tareas = Executors.newSingleThreadExecutor()   // logins y prueba de FFmpeg
    private var visible = false
    private val ffmpegPath by lazy { applicationInfo.nativeLibraryDir + "/libffmpeg.so" }
    private val prefs by lazy { getSharedPreferences("descargador", MODE_PRIVATE) }
    private val urlRegex = Regex("""https?://\S*(?:tidal\.com|qobuz\.com)\S*""", RegexOption.IGNORE_CASE)

    private val oyente: () -> Unit = {
        dibujarCola()
        abrirSiguiente()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Cola.iniciar(this)
        pedirPermisos()

        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(40, 50, 40, 40)
        }
        val titulo = TextView(this).apply {
            text = "Descargador HiFi"
            textSize = 24f
            gravity = Gravity.CENTER
            setPadding(0, 0, 0, 30)
        }
        val btnProbarFfmpeg = Button(this).apply {
            text = "🔍 Probar FFmpeg"
            setOnClickListener { ejecutar { Cola.motor.callAttr("probar_ffmpeg", ffmpegPath).toString() } }
        }
        inputUrl = EditText(this).apply {
            hint = "URL de TIDAL o Qobuz (se pega sola al copiarla)"
            setSingleLine(true)
        }
        val btnDescargar = Button(this).apply {
            text = "⬇️ Descargar (hasta ${Cola.MAX} a la vez)"
            setOnClickListener { encolar() }
        }
        inputToken = EditText(this).apply {
            hint = "Token (Qobuz) o URL Oops (TIDAL)"
            setSingleLine(true)
        }
        val filaLogin = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        filaLogin.addView(Button(this).apply {
            text = "Login TIDAL"
            setOnClickListener {
                val tok = inputToken.text.toString()
                ejecutar { Cola.motor.callAttr("login_tidal", tok).toString() }
            }
        }, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        filaLogin.addView(Button(this).apply {
            text = "Login Qobuz"
            setOnClickListener {
                val tok = inputToken.text.toString()
                ejecutar { Cola.motor.callAttr("login_qobuz", tok).toString() }
            }
        }, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        resultado = TextView(this).apply {
            text = "Estado: listo."
            textSize = 13f
            setPadding(0, 20, 0, 10)
            setTextIsSelectable(true)
        }
        tituloCola = TextView(this).apply {
            textSize = 16f
            setTypeface(null, Typeface.BOLD)
            setPadding(0, 30, 0, 10)
        }
        listaCola = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }

        layout.addView(titulo)
        layout.addView(inputUrl)
        layout.addView(btnDescargar)
        layout.addView(tituloCola)
        layout.addView(listaCola)
        layout.addView(TextView(this).apply {
            text = "Cuentas y herramientas"
            textSize = 16f
            setTypeface(null, Typeface.BOLD)
            setPadding(0, 40, 0, 10)
        })
        layout.addView(inputToken)
        layout.addView(filaLogin)
        layout.addView(btnProbarFfmpeg)
        layout.addView(resultado)

        setContentView(ScrollView(this).apply { addView(layout) })
        dibujarCola()
    }

    override fun onResume() {
        super.onResume()
        visible = true
        Cola.oyentes.add(oyente)
        dibujarCola()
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

    // ------------------------------------------------------------ URL y portapapeles

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        // Android solo deja leer el portapapeles con la app en primer plano y con foco
        if (hasFocus) pegarDelPortapapeles()
    }

    private fun pegarDelPortapapeles() {
        val cm = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        val clip = (try { cm.primaryClip } catch (_: Exception) { null }) ?: return
        if (clip.itemCount == 0) return
        val texto = clip.getItemAt(0).coerceToText(this)?.toString() ?: return
        val url = extraerUrl(texto) ?: return
        if (url == prefs.getString("ultimoPegado", null)) return   // no repegar el mismo enlace
        prefs.edit().putString("ultimoPegado", url).apply()
        if (Cola.trabajos.any { it.url == url }) return
        inputUrl.setText(url)
        inputUrl.setSelection(url.length)
        toast("Enlace pegado desde el portapapeles")
    }

    private fun extraerUrl(texto: String): String? =
        urlRegex.find(texto)?.value?.trimEnd('.', ',', ')', ']', '"', '\'')

    private fun encolar() {
        val url = extraerUrl(inputUrl.text.toString())
        if (url == null) {
            toast("Pega una URL de TIDAL o Qobuz")
            return
        }
        inputUrl.setText("")   // limpio para el siguiente enlace
        if (Cola.agregar(url) == null) toast("Ese enlace ya está en la cola") else toast("Agregado a la cola")
    }

    // ------------------------------------------------------------ Cola

    private fun dibujarCola() {
        val lista = Cola.trabajos.toList()
        val bajando = lista.count { it.estado == Estado.DESCARGANDO }
        val esperan = lista.count { it.estado == Estado.EN_COLA }
        tituloCola.text = if (lista.isEmpty()) "Cola vacía"
                          else "Cola · $bajando descargando" + if (esperan > 0) " · $esperan en espera" else ""
        listaCola.removeAllViews()
        for (t in lista.asReversed()) listaCola.addView(tarjeta(t))   // lo más reciente arriba
    }

    private fun tarjeta(t: Cola.Trabajo): View {
        val caja = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(28, 20, 28, 16)
            setBackgroundColor(0xFFEFEFEF.toInt())
            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
                .apply { bottomMargin = 16 }
        }
        caja.addView(TextView(this).apply {
            text = (if (t.servicio.isNotEmpty()) t.servicio + " · " else "") + t.titulo
            textSize = 15f
            setTypeface(null, Typeface.BOLD)
            maxLines = 2
            ellipsize = TextUtils.TruncateAt.END
        })
        caja.addView(TextView(this).apply {
            text = t.estado.texto
            textSize = 13f
            setTextColor(when (t.estado) {
                Estado.ERROR -> 0xFFC62828.toInt()
                Estado.IMPORTADO -> 0xFF2E7D32.toInt()
                Estado.LISTO, Estado.EN_ANALISIS -> 0xFF1565C0.toInt()
                else -> 0xFF616161.toInt()
            })
        })
        if (t.detalle.isNotBlank()) caja.addView(TextView(this).apply {
            text = t.detalle
            textSize = 12f
            maxLines = 4
            ellipsize = TextUtils.TruncateAt.END
            // un toque muestra el texto completo
            setOnClickListener { maxLines = if (maxLines == 4) Int.MAX_VALUE else 4 }
        })
        val fila = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        fun boton(texto: String, accion: () -> Unit) = fila.addView(Button(this).apply {
            text = texto
            textSize = 12f
            isAllCaps = false
            setOnClickListener { accion() }
        }, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        when (t.estado) {
            Estado.LISTO -> {
                boton("Analizar") { abrirEnSeparador(t) }
                boton("Importar") { Cola.importar(t) }
                boton("Descartar") { confirmarDescartar(t) }
            }
            Estado.EN_ANALISIS -> {
                boton("Importar a Biblioteca") { Cola.importar(t) }
                boton("Abrir otra vez") { abrirEnSeparador(t) }
                boton("Descartar") { confirmarDescartar(t) }
            }
            Estado.IMPORTADO -> boton("Quitar de la lista") { Cola.quitar(t) }
            Estado.ERROR -> {
                boton("Reintentar") { Cola.reintentar(t) }
                boton("Quitar") { Cola.quitar(t) }
            }
            else -> {}
        }
        if (fila.childCount > 0) caja.addView(fila)
        return caja
    }

    /** Abre sola la siguiente descarga lista, de a una: solo si no hay otra abierta en el Separador. */
    private fun abrirSiguiente() {
        if (!visible || Cola.trabajos.any { it.estado == Estado.EN_ANALISIS }) return
        val t = Cola.trabajos.firstOrNull { it.estado == Estado.LISTO && it.abrirSolo } ?: return
        abrirEnSeparador(t)
    }

    private fun abrirEnSeparador(t: Cola.Trabajo) {
        t.abrirSolo = false
        val i = Intent("cl.den.pistas.ABRIR_CARPETA")
            .setPackage("cl.den.pistas")
            .putExtra("path", t.analizar)
            .putExtra("mode", "analizar")
            .putExtra("title", t.titulo)
        try {
            startActivity(i)
            Cola.marcar(t, Estado.EN_ANALISIS)
        } catch (_: ActivityNotFoundException) {
            toast("No encontré el Separador de Pistas (4.8 o superior)")
            Cola.marcar(t, Estado.LISTO)
        }
    }

    private fun confirmarDescartar(t: Cola.Trabajo) {
        AlertDialog.Builder(this)
            .setTitle("¿Descartar esta descarga?")
            .setMessage("«${t.titulo}» se borra de DescargasHiFi de forma permanente y no se importa a la Biblioteca.")
            .setPositiveButton("Descartar") { _, _ -> Cola.descartar(t) }
            .setNegativeButton("Cancelar", null)
            .show()
    }

    // ------------------------------------------------------------ Varios

    private fun ejecutar(tarea: () -> String) {
        resultado.text = "Procesando…"
        tareas.execute {
            val texto = try { tarea() } catch (e: Exception) { "Error: ${e.message}" }
            runOnUiThread { resultado.text = texto }
        }
    }

    private fun toast(texto: String) = Toast.makeText(this, texto, Toast.LENGTH_SHORT).show()

    private fun pedirPermisos() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R && !Environment.isExternalStorageManager()) {
            val intent = Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION)
            intent.data = Uri.parse("package:$packageName")
            startActivity(intent)
        }
        // la notificación del servicio de descargas
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
        }
    }
}
