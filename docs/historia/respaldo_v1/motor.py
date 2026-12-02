"""Motor de descargas para Android (Chaquopy).

En Chaquopy no hay un intérprete de Python ejecutable como subproceso, así que
tidaler y qobuz-cli se llaman dentro del mismo proceso y su salida se captura.
"""
import contextlib
import io
import os
import re
import subprocess
import traceback
import warnings

# Avisos internos de aiohttp (sockets sin cerrar) que solo ensucian la salida
warnings.simplefilter("ignore", ResourceWarning)

RUTA_MUSICA = "/storage/emulated/0/Music/DescargasHiFi"
MAX_SALIDA = 3000

# Salida limpia (sin códigos de color) para mostrarla en el TextView
os.environ.setdefault("NO_COLOR", "1")
os.environ.setdefault("TERM", "dumb")
# tidaler y qobuz-cli guardan su configuración en ~/.config
if not os.environ.get("HOME"):
    os.environ["HOME"] = os.path.dirname(os.path.abspath(__file__))

def _asegurar_aes():
    """tidaler importa AES de pycryptodome. En Android, pip compila pycryptodome
    para Windows (.pyd) y no carga; en ese caso se usa un reemplazo con pyaes
    (Python puro, ya instalado por tidalapi). Solo cubre lo que usa tidaler."""
    import sys
    import types

    try:
        from Crypto.Cipher import AES  # noqa: F401
        from Crypto.Util import Counter  # noqa: F401
        return
    except (ImportError, OSError):
        for nombre in [m for m in sys.modules if m == "Crypto" or m.startswith("Crypto.")]:
            del sys.modules[nombre]

    import pyaes

    MODE_CBC, MODE_CTR = 2, 6

    class _Cifrador:
        def __init__(self, key, mode, iv=None, counter=None):
            if mode == MODE_CBC:
                self._modo = pyaes.AESModeOfOperationCBC(key, iv=iv)
                self._bloques = True
            elif mode == MODE_CTR:
                self._modo = pyaes.AESModeOfOperationCTR(key, counter=pyaes.Counter(initial_value=counter))
                self._bloques = False
            else:
                raise NotImplementedError(f"Modo AES {mode} no soportado")

        def decrypt(self, datos):
            if not self._bloques:
                return self._modo.decrypt(datos)
            return b"".join(self._modo.decrypt(datos[i:i + 16]) for i in range(0, len(datos), 16))

    def _new_counter(nbits, prefix=b"", suffix=b"", initial_value=0, **_):
        # Valor inicial del contador de 128 bits: prefijo + contador de nbits
        return (int.from_bytes(prefix, "big") << nbits) | initial_value

    crypto, cipher, aes, util, counter = (types.ModuleType(n) for n in (
        "Crypto", "Crypto.Cipher", "Crypto.Cipher.AES", "Crypto.Util", "Crypto.Util.Counter"))
    aes.new, aes.MODE_CBC, aes.MODE_CTR, aes.block_size = _Cifrador, MODE_CBC, MODE_CTR, 16
    counter.new = _new_counter
    cipher.AES, util.Counter, crypto.Cipher, crypto.Util = aes, counter, cipher, util
    for m in (crypto, cipher, aes, util, counter):
        sys.modules[m.__name__] = m


_asegurar_aes()

# Sesión TIDAL pendiente entre el paso 1 (pedir URL) y el paso 2 (pegar URL "Oops")
_tidal_pendiente = None


def _capturar(funcion):
    """Ejecuta funcion() capturando stdout/stderr y devuelve (ok, texto)."""
    buffer = io.StringIO()
    ok = False
    try:
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            resultado = funcion()
        ok = resultado is not False
    except SystemExit as e:
        ok = e.code in (0, None)
    except BaseException as e:  # incluye click.Abort / typer.Exit
        buffer.write(f"\n{type(e).__name__}: {e}\n")
        buffer.write(traceback.format_exc(limit=3))
    return ok, buffer.getvalue().strip()[-MAX_SALIDA:]


_BORDES = re.compile(r"[\u2500-\u257f]")  # caracteres de cajas/paneles de rich
_ERROR = re.compile(r"^\s*(Error\b|✗)", re.M)


def _limpiar(texto):
    """Quita los paneles dibujados por rich y las líneas vacías repetidas."""
    lineas = [" ".join(_BORDES.sub(" ", l).split()) for l in texto.splitlines()]
    salida = []
    for l in lineas:
        if l or (salida and salida[-1]):
            salida.append(l)
    return "\n".join(salida).strip()


def _formatear(ok, texto):
    texto = _limpiar(texto)
    ok = ok and not _ERROR.search(texto)  # qobuz-cli informa errores sin fallar
    return ("✅ Completado" if ok else "❌ Error") + (f":\n{texto}" if texto else "")


def _ejecutar_cli(app, prog, args):
    """Invoca una app Typer/Click en el mismo proceso."""
    os.makedirs(RUTA_MUSICA, exist_ok=True)
    return _capturar(lambda: app(args=list(args), prog_name=prog, standalone_mode=False))


# ---------------------------------------------------------------- FFmpeg

def _entorno_ffmpeg(ruta_ffmpeg):
    """libffmpeg.so depende de libc++_shared.so, que va en la misma carpeta de
    librerías nativas. Un ejecutable lanzado como proceso no busca ahí por sí
    solo, así que se agrega a LD_LIBRARY_PATH (lo heredan tidaler y python-ffmpeg)."""
    carpeta = os.path.dirname(ruta_ffmpeg)
    actual = os.environ.get("LD_LIBRARY_PATH", "")
    if carpeta not in actual.split(":"):
        os.environ["LD_LIBRARY_PATH"] = carpeta + (":" + actual if actual else "")


def probar_ffmpeg(ruta_ffmpeg):
    """Prueba el binario FFmpeg y devuelve su versión."""
    if not os.path.isfile(ruta_ffmpeg):
        return "❌ Error: No se encontró libffmpeg.so en la ruta especificada."
    _entorno_ffmpeg(ruta_ffmpeg)
    if not os.path.isfile(os.path.join(os.path.dirname(ruta_ffmpeg), "libc++_shared.so")):
        return "❌ Falta libc++_shared.so junto a libffmpeg.so (jniLibs/arm64-v8a)."
    try:
        r = subprocess.run([ruta_ffmpeg, "-version"], capture_output=True, text=True, timeout=10)
        if r.returncode == 0:
            return f"✅ ¡FFmpeg está operativo!\n\n{r.stdout.splitlines()[0]}"
        return f"❌ Falló la ejecución de FFmpeg:\n{r.stderr}"
    except Exception as e:
        return f"❌ Error al ejecutar FFmpeg (¿Arquitectura incorrecta?):\n{e}"


# ---------------------------------------------------------------- Configuración

def configurar_herramientas(ffmpeg_path):
    """Configura tidaler (qobuz-cli 0.0.2 no usa FFmpeg ni tiene opciones que fijar aquí)."""
    _entorno_ffmpeg(ffmpeg_path)

    def _config():
        from tidaler.config import Settings
        settings = Settings()
        for clave, valor in (
            ("path_binary_ffmpeg", ffmpeg_path),
            ("extract_flac", "True"),
            ("download_base_path", RUTA_MUSICA),
            ("quality_audio", "HI_RES_LOSSLESS"),
        ):
            settings.set_option(clave, valor)
        settings.save()

    ok, texto = _capturar(_config)
    return "Herramientas configuradas con FFmpeg." if ok else _formatear(ok, texto)


# ---------------------------------------------------------------- TIDAL

def login_tidal(url_oops=""):
    """Login PKCE en dos pasos.

    1) Con el campo vacío: devuelve el enlace de login (o avisa si ya hay sesión).
    2) Con la URL de la página "Oops" pegada: completa el login y guarda el token.
    """
    global _tidal_pendiente
    url_oops = (url_oops or "").strip()

    def _paso():
        global _tidal_pendiente
        from tidaler.config import Settings, Tidal

        if "code=" not in url_oops:
            tidal = Tidal(Settings())
            if tidal.login_token():
                _tidal_pendiente = None
                return "Ya tienes una sesión válida en TIDAL."
            _tidal_pendiente = tidal
            return (
                "1. Abre este enlace e inicia sesión en TIDAL:\n\n"
                f"{tidal.session.pkce_login_url()}\n\n"
                "2. Te llevará a una página 'Oops'. Copia la URL completa de esa página, "
                "pégala en el campo de token y vuelve a pulsar 'Login en TIDAL'."
            )

        if _tidal_pendiente is None:
            raise RuntimeError("Primero pulsa 'Login en TIDAL' con el campo vacío para obtener el enlace.")
        tidal = _tidal_pendiente
        token = tidal.session.pkce_get_auth_token(url_oops)
        tidal.session.process_auth_token(token, is_pkce_token=True)
        if not tidal.login_finalize():
            raise RuntimeError("TIDAL no aceptó el login. Repite el paso 1.")
        _tidal_pendiente = None
        return "Login en TIDAL correcto. Token guardado."

    mensaje = {}
    ok, texto = _capturar(lambda: mensaje.setdefault("m", _paso()))
    return mensaje["m"] if ok and "m" in mensaje else _formatear(ok, texto)


def _tidal_conectado():
    from tidaler.config import Settings, Tidal
    with contextlib.redirect_stdout(io.StringIO()):
        return Tidal(Settings()).login_token()


def descargar_tidal(url):
    # Sin sesión, tidaler pediría el login por consola y se quedaría esperando
    if not _tidal_conectado():
        return "❌ No hay sesión en TIDAL. Primero pulsa 'Login en TIDAL'."
    from tidaler.cli import app
    return _formatear(*_ejecutar_cli(app, "tidaler", ["dl", url.strip()]))


# ---------------------------------------------------------------- QOBUZ

def login_qobuz(token):
    token = (token or "").strip()
    if not token:
        # qobuz-cli acepta un token vacío y lo guarda; después la descarga falla
        return "❌ Pega tu token de Qobuz en el campo de token antes de pulsar 'Login en QOBUZ'."
    from qobuz_cli.cli.app import app
    return _formatear(*_ejecutar_cli(app, "qobuz-cli", ["init", "--force", token]))


def descargar_qobuz(url):
    # qobuz-cli no acepta rutas absolutas en -o: descarga relativa al directorio actual
    from qobuz_cli.cli.app import app
    os.makedirs(RUTA_MUSICA, exist_ok=True)
    os.chdir(RUTA_MUSICA)
    return _formatear(*_ejecutar_cli(app, "qobuz-cli", ["download", "-q", "3", url.strip()]))
