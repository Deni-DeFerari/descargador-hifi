# Descargador HiFi: guía para Claude Code


## GitHub es la carpeta de trabajo (dos computadores, dos cuentas)
Den trabaja en **dos computadores** y con **dos cuentas de Claude**. **La única fuente de verdad es este repositorio en GitHub** (`Deni-DeFerari/descargador-hifi`, privado).
- Cada computador tiene su copia en `C:\Proyectos\descargador-hifi`, fuera de OneDrive. Trabaja siempre ahí.
- **No trabajes** en `C:\CastHiFi`, en `…\OneDrive…\Escritorio\AI proyectos\…` ni sobre zips de código. Son el archivo de cómo se trabajaba antes de GitHub, hasta el 05-12-2026: no los modifiques ni traigas código desde ahí sin preguntarle a Den.
- **Todo lo que el proyecto necesita va en el repositorio:** código, documentación, firma y herramientas. Nada puede depender de un archivo que exista en un solo computador. Las rutas propias de cada máquina, como el SDK, el JDK o adb, las detecta sola `tools/compilar.py`; nunca las escribas en el código ni en `gradle.properties`.
- **Los hooks sincronizan solos:**
  - al empezar la sesión hacen `git pull`;
  - al terminar cada respuesta hacen commit y push, y los commits automáticos dicen en qué computador se hicieron (ver la sección del traspaso).
  - Si el push falla, **avísale a Den**: el otro computador y la otra cuenta no verán el trabajo hasta que se suba.

## Computador nuevo (una sola vez)
1. Instala Git para Windows y Python 3. La identidad de git es `Deni-DeFerari` / `Deni-DeFerari@users.noreply.github.com`; si falta, `tools/traspaso.py` la configura en el repositorio.
2. Clona el repositorio: `git clone https://github.com/Deni-DeFerari/descargador-hifi.git C:\Proyectos\descargador-hifi`. La primera vez pide iniciar sesión en GitHub.
3. Instala el JDK 17 (`winget install EclipseAdoptium.Temurin.17.JDK`), el Android SDK y Python 3.12 (Chaquopy lo usa para instalar los paquetes al compilar). El NDK solo hace falta para recompilar FFmpeg. `tools/compilar.py` busca el SDK en `C:\CastHiFi\Herramientas`, `ANDROID_HOME` y `%LOCALAPPDATA%\Android\Sdk`, y el JDK también en `JAVA_HOME` y las carpetas habituales; descarta los que no sean del 17 al 24. En el PC Denchino ya no existe `C:\CastHiFi` (24-12-2026).
4. Empareja el teléfono con ese computador: Opciones de desarrollador › Depuración inalámbrica › Vincular con código, y después `adb pair <IP>:<puerto>` y `adb connect <IP>:<puerto>`.
5. Abre Claude Code en `C:\Proyectos\descargador-hifi`.

## Qué es y cómo está hecho
- **`app/src/main/python/motor.py`** es el motor. Corre dentro del proceso con Chaquopy, porque no hay un intérprete aparte.
  - Cada descarga es un «trabajo» en su propio hilo, que se guarda en `Music/DescargasHiFi/pendientes/<id>`.
  - Funciones principales:
    - `descargar`, `progreso`, `cancelar`;
    - `validar` (compara con el origen en TIDAL o Qobuz);
    - `importar`, `listar_pendientes`, `descartar`, `vaciar`;
    - `login_tidal` (PKCE: el usuario pega la URL de la página «Oops»), `login_qobuz` (token);
    - `_cargar_sesion_tidal` (1.2): relee el token cada vez y no lo borra si falla la red. No vuelvas a `Tidal.login_token()` de `tidaler`: es lo que fallaba;
    - `_asegurar_portadas` (1.1): incrusta la portada que falte, antes de validar;
    - `_solo_atmos` y `_RegistroTidal` (1.3): detectan las ediciones solo Atmos y llevan la causa de los errores de TIDAL a la tarjeta;
    - `_guardar_ficha`, `_sin_claves` y `_MejorQueBiblioteca` (1.4): la ficha se escribe completa o no se toca, los mensajes no muestran datos de la sesión y no se borra una descarga mejor que la de la Biblioteca.
- **`Cola.kt`** es la cola de trabajos: hasta 5 descargas a la vez, más un hilo en serie para configurar, importar y validar.
  - `importarDirecto`: importa a la Biblioteca apenas valida. Si está apagado, abre la descarga en el Separador de Pistas.
  - `importarTodo()` importa todo menos lo que llegó con menos calidad que el origen.
- **`DescargaService.kt`** es el servicio en primer plano, para que las descargas sigan con la app cerrada.
- **`MainActivity.kt`** es la interfaz.
- **FFmpeg:** `app/src/main/jniLibs/arm64-v8a/libffmpeg.so`, compilado con `herramientas/compilar_ffmpeg_android.py` (NDK 27, con TLS).
- **Dependencias de Python,** fijadas en `app/build.gradle.kts` (los comentarios explican por qué):
  - `tidaler==0.1.8` y `qobuz-cli==0.0.2`;
  - `pydantic==2.13.5`, con la rueda local `pydantic_core` para Android;
  - `pycryptodome` vacío: `motor.py` lo reemplaza con `pyaes`;
  - `msgpack` 1.2.4 en Python puro (rueda local), porque Chaquopy no compila su código en C.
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

Todo esto está hecho y probado en el teléfono con la 1.2 (08-12-2026), incluidas las portadas de Qobuz.

## Reglas
- **Nunca subas tokens** de TIDAL o Qobuz al repositorio. Viven en el teléfono, en `~/.config` de la app.
- **No desinstales la app ni borres sus datos,** porque se pierden los inicios de sesión. Instala encima con `adb install -r`.
- **Cada versión nueva:**
  - sube `versionCode` y `versionName` en `app/build.gradle.kts`;
  - corre `tools/prueba_motor.py`, `prueba_atmos.py` y `prueba_portadas.py`;
  - escribe `docs/notas/NOTAS-X.Y.md`;
  - actualiza la versión en `README.md` y agrega la fila en `docs/CONTEXTO.md`;
  - haz un commit «Descargador HiFi X.Y» con la etiqueta `vX.Y`;
  - crea el release `vX.Y` en GitHub, con las notas de la versión y la APK de `salida/`;
  - cuando Den la pruebe en el teléfono, pasa lo probado de «No probado» a «Probado» en las notas y en el release.
- **No descargues álbumes de prueba con datos móviles.**

## Compilar
- **En GitHub (desde el 25-12-2026, a pedido de Den):** `.github/workflows/compilar.yml` corre las pruebas y compila `main` al subir una versión nueva (`app/build.gradle.kts`) o a mano (Actions › Compilar APK › Run workflow). La APK queda como artefacto por 30 días, con la misma firma. No publica releases.
- **En el PC de Den:** `python tools/compilar.py`.
  - Corre `assembleDebug` y firma con `firma/debug.keystore`, la misma llave de la app ya instalada, así que funciona igual desde los dos computadores.
  - Si alguna vez adb rechaza la instalación por la firma, **no desinstales**: avísale a Den.
- Chaquopy necesita un Python 3.12 en el PC para instalar los paquetes.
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
