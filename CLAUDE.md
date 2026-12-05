# Descargador HiFi: guía para Claude Code

## Qué es y cómo está hecho
- **`app/src/main/python/motor.py`** es el motor. Corre dentro del proceso con Chaquopy, porque no hay un intérprete aparte.
  - Cada descarga es un «trabajo» en su propio hilo, que se guarda en `Music/DescargasHiFi/pendientes/<id>`.
  - Funciones principales:
    - `descargar`, `progreso`, `cancelar`;
    - `validar` (compara con el origen en TIDAL o Qobuz);
    - `importar`, `listar_pendientes`, `descartar`, `vaciar`;
    - `login_tidal` (PKCE: el usuario pega la URL de la página «Oops»), `login_qobuz` (token).
- **`Cola.kt`** es la cola de trabajos: hasta 5 descargas a la vez, más un hilo en serie para configurar, importar y validar.
  - `importarDirecto`: importa a la Biblioteca apenas valida. Si está apagado, abre la descarga en el Separador de Pistas.
  - `importarTodo()` importa todo menos lo que llegó con menos calidad que el origen.
- **`DescargaService.kt`** es el servicio en primer plano, para que las descargas sigan con la app cerrada.
- **`MainActivity.kt`** es la interfaz.
- **FFmpeg:** `app/src/main/jniLibs/arm64-v8a/libffmpeg.so`, compilado con `herramientas/compilar_ffmpeg_android.py` (NDK 27, con TLS).
- **Dependencias de Python,** fijadas en `app/build.gradle.kts` (los comentarios explican por qué):
  - `tidaler==0.1.8` y `qobuz-cli==0.0.2`;
  - `pydantic==2.13.5`, con la rueda local `pydantic_core` para Android;
  - `pycryptodome` vacío: `motor.py` lo reemplaza con `pyaes`.
- **Rutas:**
  - descargas: `/storage/emulated/0/Music/DescargasHiFi`;
  - biblioteca: `/storage/emulated/0/Download/Musica/Biblioteca` (`Artista / "Año - Álbum"`).

## Lo que pidió Den
- **30 nov 2026:**
  - cola de hasta 5 descargas simultáneas;
  - pegar sola la URL del portapapeles y limpiarla;
  - mantener limpia la carpeta DescargasHiFi;
  - las descargas de Qobuz no traían portada.
- **2 dic 2026:**
  - que cada descarga pase de inmediato a la Biblioteca, con exactamente la misma calidad del origen validada contra Qobuz o TIDAL;
  - barra de avance con porcentaje;
  - cancelar o reiniciar desde cero;
  - vaciar todo e importar todo junto;
  - una interfaz ordenada y con ícono.

El código actual ya trae casi todo esto, pero **no se ha probado** si las portadas de Qobuz llegan bien.

## Reglas
- **Nunca subas tokens** de TIDAL o Qobuz al repositorio. Viven en el teléfono, en `~/.config` de la app.
- **No desinstales la app ni borres sus datos,** porque se pierden los inicios de sesión. Instala encima con `adb install -r`.
- **Cada versión nueva:**
  - sube `versionCode` y `versionName` en `app/build.gradle.kts`;
  - escribe `docs/notas/NOTAS-X.Y.md`;
  - haz un commit «Descargador HiFi X.Y» con la etiqueta `vX.Y`.
- **No descargues álbumes de prueba con datos móviles.**

## Compilar
- **En el PC de Den:** `python tools/compilar.py`.
  - Corre `assembleDebug`. La app no tiene llave de publicación: sale firmada con la llave de depuración del PC, como hasta ahora.
  - Para instalar encima hay que compilar en el mismo PC. Si la firma cambia, adb rechaza la instalación, y **no hay que desinstalar**: avísale a Den.
- `gradle.properties` fija `org.gradle.java.home=C:/CastHiFi/Herramientas/jdk-17.0.12`. Chaquopy necesita un Python 3.12 en el PC para instalar los paquetes.
- `docs/historia/` tiene respaldos de código de versiones anteriores (v1, v2, el 27-11-2026 y el motor). Son solo de consulta.

## Traspaso entre cuentas y sesiones (automático)
Den trabaja con dos cuentas de Claude y se cambia de una a otra cuando una se queda sin uso. Para que ninguna pierda el hilo, `.claude/settings.json` llama solo a `tools/traspaso.py`:
- **Al empezar una sesión:** hace `git pull` y te muestra `docs/EN-CURSO.md`, los cambios que quedaron sin commit y los últimos commits. **Retoma desde ahí** antes de tocar nada.
- **Al terminar cada respuesta y al cerrar la sesión:** si hay cambios, hace un commit «en curso (automático)» y lo sube a GitHub.

**Lo único que te toca hacer a ti es mantener `docs/EN-CURSO.md` al día al final de cada respuesta,** mientras haya trabajo a medias:
- qué se está haciendo y para qué versión;
- qué ya está hecho;
- qué falta;
- qué se probó y qué no;
- qué le toca hacer a Den.

Escríbelo para que otra cuenta, sin ver esta conversación, pueda seguir. Cuando cierres una versión con su commit «App X.Y.Z», deja ese archivo en «Nada en curso» y anota ahí los pendientes que siguen.

## Cómo trabajar con Den
- Escribe en español neutro, con «tú» y sin voseo. Sé breve.
- Pregúntale solo cuando tenga que hacer algo él en el teléfono o en los audífonos, o cuando una decisión no se pueda deshacer.
- Economiza al máximo: pocos pasos, sin reintentos repetidos. Antes de procesar archivos grandes, prueba con un fragmento.
- Den trabaja este proyecto también en otras sesiones. Antes de empezar una versión nueva, confirma qué versión tiene instalada en el teléfono y haz `git pull`.
