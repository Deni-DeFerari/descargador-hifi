# Descargador HiFi

App Android propia (Kotlin + [Chaquopy](https://chaquo.com/chaquopy/), con Python 3.12) para descargar álbumes de **TIDAL** y **Qobuz** en su calidad original.

- Descarga con `tidaler` y `qobuz-cli` dentro de la app, con un FFmpeg propio compilado con el NDK (`herramientas/compilar_ffmpeg_android.py`).
- Tiene una cola de hasta 5 descargas simultáneas, que sigue aunque se cierre la app. Muestra el avance en porcentaje y permite cancelar, reiniciar o vaciar.
- Pega sola la URL del portapapeles y la limpia.
- Valida que lo descargado tenga **la misma calidad que el origen** en TIDAL o Qobuz.
- Después importa a la biblioteca, en `Download/Musica/Biblioteca`, o abre la descarga en [Separador de Pistas](https://github.com/Deni-DeFerari/separador-pistas) para decidir allí. También se puede importar todo junto.

| | |
|---|---|
| Paquete | `cl.den.descargadorhifi` |
| Versión | 1.1 (versionCode 2) |
| minSdk / targetSdk | 26 / 35 · solo arm64-v8a |

## Compilar
`python tools/compilar.py` en el PC con Windows: corre `assembleDebug` con el JDK 17 de `C:\CastHiFi\Herramientas`. Más detalle en [`CLAUDE.md`](CLAUDE.md).
