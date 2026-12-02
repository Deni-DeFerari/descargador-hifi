package cl.den.descargadorhifi

import android.app.Activity
import android.os.Bundle
import android.content.Intent
import android.net.Uri
import android.view.Gravity
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView

class MainActivity : Activity() {

    private lateinit var estado: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setPadding(40, 40, 40, 40)
        }

        val titulo = TextView(this).apply {
            text = "DESCARGADOR HiFi"
            textSize = 26f
            gravity = Gravity.CENTER
        }

        estado = TextView(this).apply {
            text = "Proyecto inicializado correctamente"
            textSize = 16f
            gravity = Gravity.CENTER
            setPadding(0, 35, 0, 35)
        }

        val boton = Button(this).apply {
            text = "SELECCIONAR ARCHIVO DE AUDIO"
            setOnClickListener {
                seleccionarAudio()
            }
        }

        layout.addView(titulo)
        layout.addView(estado)
        layout.addView(boton)

        setContentView(layout)
    }

    private fun seleccionarAudio() {
        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "audio/*"
        }
        startActivityForResult(intent, 1001)
    }

    @Deprecated("Se conserva compatibilidad con el selector de documentos")
    override fun onActivityResult(
        requestCode: Int,
        resultCode: Int,
        data: Intent?
    ) {
        super.onActivityResult(requestCode, resultCode, data)

        if (requestCode == 1001 && resultCode == RESULT_OK) {
            val uri: Uri? = data?.data
            if (uri != null) {
                estado.text = "Archivo seleccionado:\n$uri"
            }
        }
    }
}
