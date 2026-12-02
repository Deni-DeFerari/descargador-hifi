package cl.den.descargadorhifi

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.provider.Settings
import android.view.Gravity
import android.widget.*
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.util.concurrent.Executors

class MainActivity : Activity() {
    private lateinit var estado: TextView
    private lateinit var inputUrl: EditText
    private lateinit var inputToken: EditText
    private lateinit var resultado: TextView
    private val executor = Executors.newSingleThreadExecutor()

    private val ffmpegPath by lazy { applicationInfo.nativeLibraryDir + "/libffmpeg.so" }
    
    private val motor by lazy {
        if (!Python.isStarted()) Python.start(AndroidPlatform(this))
        Python.getInstance().getModule("motor")
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        pedirPermisos()

        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(40, 50, 40, 40)
        }

        val titulo = TextView(this).apply {
            text = "DESCARGADOR HiFi"
            textSize = 24f
            gravity = Gravity.CENTER
            setPadding(0, 0, 0, 30)
        }

        // BOTÓN DE PRUEBA DE FFMPEG
        val btnProbarFfmpeg = Button(this).apply {
            text = "🔍 Probar FFmpeg (Versión)"
            setOnClickListener { 
                ejecutarTarea { motor.callAttr("probar_ffmpeg", ffmpegPath).toString() }
            }
        }

        inputUrl = EditText(this).apply { hint = "Pega aquí la URL (Tidal o Qobuz)" }
        inputToken = EditText(this).apply { hint = "Pega el Token (Qobuz) o URL Oops (Tidal)" }

        val btnLoginTidal = Button(this).apply {
            text = "1. Login en TIDAL"
            setOnClickListener { ejecutarTarea { motor.callAttr("login_tidal", inputToken.text.toString()).toString() } }
        }
        
        val btnLoginQobuz = Button(this).apply {
            text = "1. Login en QOBUZ"
            setOnClickListener { ejecutarTarea { motor.callAttr("login_qobuz", inputToken.text.toString()).toString() } }
        }

        val btnDescargarTidal = Button(this).apply {
            text = "⬇️ Descargar de TIDAL"
            setOnClickListener { 
                ejecutarTarea { 
                    motor.callAttr("configurar_herramientas", ffmpegPath).toString()
                    motor.callAttr("descargar_tidal", inputUrl.text.toString()).toString() 
                }
            }
        }

        val btnDescargarQobuz = Button(this).apply {
            text = "⬇️ Descargar de QOBUZ"
            setOnClickListener { 
                ejecutarTarea { 
                    motor.callAttr("configurar_herramientas", ffmpegPath).toString()
                    motor.callAttr("descargar_qobuz", inputUrl.text.toString()).toString() 
                }
            }
        }

        resultado = TextView(this).apply {
            text = "Estado: Listo para trabajar."
            textSize = 13f
            setPadding(0, 30, 0, 0)
            setTextIsSelectable(true)
        }
        estado = resultado

        layout.addView(titulo)
        layout.addView(btnProbarFfmpeg) // Añadimos el botón aquí arriba
        layout.addView(inputUrl)
        layout.addView(inputToken)
        layout.addView(btnLoginTidal)
        layout.addView(btnLoginQobuz)
        layout.addView(btnDescargarTidal)
        layout.addView(btnDescargarQobuz)
        layout.addView(resultado)

        setContentView(ScrollView(this).apply { addView(layout) })
    }

    private fun ejecutarTarea(tarea: () -> String) {
        estado.text = "Procesando... (esto puede tardar varios minutos)"
        executor.execute {
            val texto = try { tarea() } catch (e: Exception) { "Error: ${e.message}" }
            runOnUiThread { estado.text = texto }
        }
    }

    private fun pedirPermisos() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            if (!Environment.isExternalStorageManager()) {
                val intent = Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION)
                intent.data = Uri.parse("package:$packageName")
                startActivity(intent)
            }
        }
    }

    override fun onDestroy() {
        executor.shutdown()
        super.onDestroy()
    }
}
