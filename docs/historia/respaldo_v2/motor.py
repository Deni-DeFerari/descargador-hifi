"""Motor de descargas para Android (Chaquopy).

En Chaquopy no hay un intérprete de Python ejecutable como subproceso, así que
tidaler y qobuz-cli se llaman dentro del mismo proceso. Cada descarga es un
"trabajo" que corre en su propio hilo (hasta 5 a la vez desde la app), se
guarda en DescargasHiFi/pendientes/<id> y, cuando Den lo decide tras analizarlo
en el Separador de Pistas, se importa a la Biblioteca y su carpeta se borra.
"""
import collections
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import traceback
import unicodedata
import warnings

# Avisos internos de aiohttp (sockets sin cerrar) que solo ensucian la salida
warnings.simplefilter("ignore", ResourceWarning)

RUTA_MUSICA = "/storage/emulated/0/Music/DescargasHiFi"
RUTA_PENDIENTES = RUTA_MUSICA + "/pendientes"
RUTA_BIBLIOTECA = "/storage/emulated/0/Download/Musica/Biblioteca"
MAX_SALIDA = 3000
EXT_AUDIO = {".flac", ".m4a", ".mp4", ".mp3", ".wav", ".aif", ".aiff", ".dsf", ".dff", ".wv", ".ape", ".ogg", ".opus"}
# Plantilla por defecto de qobuz-cli, dentro de la carpeta del trabajo (debe ser relativa)
PLANTILLA_QOBUZ = "{albumartist}/{album} ({year})/%{?is_multidisc,Disc {media_number}/|}{tracknumber}. {tracktitle}.{ext}"

# Salida limpia (sin códigos de color) para mostrarla en la app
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


# ---------------------------------------------------------------- Salida por hilo
# Con varias descargas a la vez, cada hilo debe capturar solo lo que imprime su
# propia descarga: sys.stdout/sys.stderr se reemplazan por un repartidor que
# escribe en el búfer del hilo actual (o en la salida original si no hay).

_LOCAL = threading.local()


class _SalidaPorHilo:
    def __init__(self, original):
        self._original = original

    def _destino(self):
        b = getattr(_LOCAL, "buffer", None)
        return b if b is not None else self._original

    def write(self, s):
        d = self._destino()
        return d.write(s) if d is not None else len(s)

    def flush(self):
        d = self._destino()
        if d is not None and hasattr(d, "flush"):
            d.flush()

    def isatty(self):
        return False

    @property
    def encoding(self):
        return "utf-8"

    def __getattr__(self, nombre):
        return getattr(self._original, nombre)


if not isinstance(sys.stdout, _SalidaPorHilo):
    sys.stdout = _SalidaPorHilo(sys.stdout)
    sys.stderr = _SalidaPorHilo(sys.stderr)


def _capturar(funcion):
    """Ejecuta funcion() capturando lo que imprime este hilo; devuelve (ok, texto)."""
    buffer = io.StringIO()
    anterior = getattr(_LOCAL, "buffer", None)
    _LOCAL.buffer = buffer
    ok = False
    try:
        ok = funcion() is not False
    except SystemExit as e:
        ok = e.code in (0, None)
    except BaseException as e:  # incluye click.Abort / typer.Exit
        buffer.write(f"\n{type(e).__name__}: {e}\n")
        buffer.write(traceback.format_exc(limit=3))
    finally:
        _LOCAL.buffer = anterior
    return ok, buffer.getvalue().strip()[-MAX_SALIDA:]


_BORDES = re.compile(r"[─-╿]")  # caracteres de cajas/paneles de rich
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


def _json(**datos):
    return json.dumps(datos, ensure_ascii=False)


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


def configurar_herramientas(ffmpeg_path):
    """Configura tidaler (calidad, FFmpeg y extracción de FLAC). La carpeta de
    destino se fija por trabajo, no aquí."""
    _entorno_ffmpeg(ffmpeg_path)

    def _config():
        from tidaler.config import Settings
        settings = Settings()
        for clave, valor in (
            ("path_binary_ffmpeg", ffmpeg_path),
            ("extract_flac", "True"),
            ("quality_audio", "HI_RES_LOSSLESS"),
        ):
            settings.set_option(clave, valor)
        settings.save()

    ok, texto = _capturar(_config)
    return "Herramientas configuradas con FFmpeg." if ok else _formatear(ok, texto)


# ---------------------------------------------------------------- Logins

_tidal_pendiente = None  # sesión TIDAL entre el paso 1 (enlace) y el 2 (URL "Oops")


def login_tidal(url_oops=""):
    """Login PKCE en dos pasos.

    1) Con el campo vacío: devuelve el enlace de login (o avisa si ya hay sesión).
    2) Con la URL de la página "Oops" pegada: completa el login y guarda el token.
    """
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
    ok, _ = _capturar(lambda: Tidal(Settings()).login_token())
    return ok


def login_qobuz(token):
    token = (token or "").strip()
    if not token:
        # qobuz-cli acepta un token vacío y lo guarda; después la descarga falla
        return "❌ Pega tu token de Qobuz en el campo de token antes de pulsar 'Login en QOBUZ'."
    from qobuz_cli.cli.app import app
    ok, texto = _capturar(lambda: app(args=["init", "--force", token], prog_name="qobuz-cli", standalone_mode=False))
    return _formatear(ok, texto)


# ---------------------------------------------------------------- Trabajos de descarga

_LOCK_CWD = threading.Lock()
_DISCO = re.compile(r"^(?:cd|disc|disco|disk)\s*\d+$", re.I)


def servicio_de(url):
    """'tidal', 'qobuz' o '' según la URL."""
    u = (url or "").lower()
    return "tidal" if "tidal.com" in u else "qobuz" if "qobuz.com" in u else ""


def _carpeta_trabajo(id_trabajo):
    return os.path.join(RUTA_PENDIENTES, id_trabajo)


def _ficha(id_trabajo):
    return os.path.join(RUTA_PENDIENTES, id_trabajo + ".json")


def _preparar_pendientes():
    os.makedirs(RUTA_PENDIENTES, exist_ok=True)
    nomedia = os.path.join(RUTA_PENDIENTES, ".nomedia")  # los reproductores no indexan lo pendiente
    if not os.path.exists(nomedia):
        open(nomedia, "w").close()


def _archivos_audio(carpeta):
    for raiz, dirs, archivos in os.walk(carpeta):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for a in archivos:
            if os.path.splitext(a)[1].lower() in EXT_AUDIO:
                yield os.path.join(raiz, a)


def _carpeta_album(archivos, raiz):
    """Carpeta que conviene abrir en Analizar: la del álbum (sobre sus CD1/Disc 1) o la común."""
    dirs = set()
    for a in archivos:
        d = os.path.dirname(a)
        dirs.add(os.path.dirname(d) if _DISCO.match(os.path.basename(d)) else d)
    return dirs.pop() if len(dirs) == 1 else os.path.commonpath(list(dirs) + [raiz])


def _descargar_tidal(url, carpeta):
    from types import SimpleNamespace

    from rich.progress import Progress
    from tidaler import cli
    from tidaler.config import HandlingApp, Settings, Tidal
    from tidaler.constants import CTX_TIDAL
    from tidaler.download import Download
    from tidaler.helper.wrapper import LoggerWrapped

    settings = Settings()
    tidal = Tidal(settings)
    if not tidal.login_token():
        raise RuntimeError("La sesión de TIDAL expiró. Vuelve a pulsar 'Login en TIDAL'.")
    handling = HandlingApp()
    progreso = Progress(auto_refresh=False)
    dl = Download(
        tidal_obj=tidal,
        skip_existing=settings.data.skip_existing,
        path_base=carpeta,  # cada trabajo con su propia carpeta: permite descargas simultáneas
        fn_logger=LoggerWrapped(progreso.print),
        progress=progreso,
        progress_overall=Progress(auto_refresh=False),
        event_abort=handling.event_abort,
        event_run=handling.event_run,
    )
    return cli._process_url(dl, SimpleNamespace(obj={CTX_TIDAL: tidal}), handling, url, 0, 0)


def _descargar_qobuz(id_trabajo, url):
    from qobuz_cli.cli.app import app

    # qobuz-cli no acepta rutas absolutas en -o: se usa una relativa a DescargasHiFi
    with _LOCK_CWD:
        if os.getcwd() != RUTA_MUSICA:
            os.chdir(RUTA_MUSICA)
    plantilla = f"pendientes/{id_trabajo}/{PLANTILLA_QOBUZ}"
    # --embed-art incrusta la portada (si no, solo queda un cover.jpg suelto); --og-cover la deja en su resolución original
    args = ["download", "-q", "3", "--embed-art", "--og-cover", "-o", plantilla, url]
    return app(args=args, prog_name="qobuz-cli", standalone_mode=False)


def descargar(id_trabajo, url):
    """Descarga url en pendientes/<id_trabajo>. Devuelve JSON con
    ok, mensaje, analizar (carpeta para el Separador), titulo y archivos."""
    url = (url or "").strip()
    servicio = servicio_de(url)
    if not servicio:
        return _json(ok=False, mensaje="La URL no es de TIDAL ni de Qobuz.")
    try:
        _preparar_pendientes()
    except OSError as e:
        return _json(ok=False, mensaje=f"No se puede escribir en {RUTA_MUSICA}: {e}. Revisa el permiso de acceso a archivos.")
    carpeta = _carpeta_trabajo(id_trabajo)
    os.makedirs(carpeta, exist_ok=True)

    if servicio == "tidal":
        if not _tidal_conectado():
            shutil.rmtree(carpeta, ignore_errors=True)
            return _json(ok=False, mensaje="No hay sesión en TIDAL. Primero pulsa 'Login en TIDAL'.")
        ok, texto = _capturar(lambda: _descargar_tidal(url, carpeta))
    else:
        ok, texto = _capturar(lambda: _descargar_qobuz(id_trabajo, url))

    texto = _limpiar(texto)
    archivos = sorted(_archivos_audio(carpeta))
    if not archivos:
        shutil.rmtree(carpeta, ignore_errors=True)  # nada que conservar: la carpeta queda limpia
        return _json(ok=False, mensaje=texto or "No se descargó ninguna canción.")

    analizar = _carpeta_album(archivos, carpeta)
    ficha = dict(id=id_trabajo, servicio=servicio, url=url, analizar=analizar,
                 titulo=os.path.basename(analizar) if analizar != carpeta else f"{len(archivos)} canciones",
                 archivos=len(archivos), avisos=bool(_ERROR.search(texto)) or not ok)
    with open(_ficha(id_trabajo), "w", encoding="utf-8") as f:
        json.dump(ficha, f, ensure_ascii=False)
    ficha.update(ok=True, mensaje=texto[-800:] if ficha["avisos"] else "")
    return _json(**ficha)


def listar_pendientes():
    """Trabajos descargados que esperan importarse (para recuperar la cola al abrir la app)."""
    if not os.path.isdir(RUTA_PENDIENTES):
        return "[]"
    lista = []
    for nombre in sorted(os.listdir(RUTA_PENDIENTES)):
        ruta = os.path.join(RUTA_PENDIENTES, nombre)
        if not os.path.isdir(ruta) or nombre.startswith("."):
            continue
        archivos = list(_archivos_audio(ruta))
        if not archivos:
            shutil.rmtree(ruta, ignore_errors=True)
            if os.path.exists(_ficha(nombre)):
                os.remove(_ficha(nombre))
            continue
        try:
            with open(_ficha(nombre), encoding="utf-8") as f:
                ficha = json.load(f)
        except (OSError, ValueError):  # descarga interrumpida antes de terminar
            analizar = _carpeta_album(archivos, ruta)
            ficha = dict(id=nombre, servicio="", url="", analizar=analizar, titulo=os.path.basename(analizar),
                         archivos=len(archivos), avisos=True)
        lista.append(ficha)
    return json.dumps(lista, ensure_ascii=False)


def descartar(id_trabajo):
    """Borra la descarga sin importarla."""
    shutil.rmtree(_carpeta_trabajo(id_trabajo), ignore_errors=True)
    if os.path.exists(_ficha(id_trabajo)):
        os.remove(_ficha(id_trabajo))
    return "Descarga descartada."


# ---------------------------------------------------------------- Importar a la Biblioteca
# Mismas reglas que "Ordenar en Artista / Año – Álbum" del Separador de Pistas:
# carpeta del artista (se reutiliza aunque esté escrita distinto), "Año - Álbum"
# con el año de la primera edición, los CD1/Disc 1 se conservan, solo se mueven
# la música y sus letras .lrc (nunca el CUE). Las etiquetas no se tocan.

_ES_VARIOS = re.compile(r"^(?:various(?: artists)?|varios(?: artistas)?|va)$", re.I)


def _etiquetas(ruta):
    try:
        from mutagen import File as MFile
        f = MFile(ruta, easy=True)
        tags = (f.tags if f is not None else None) or {}
        return {str(k).lower(): (v[0] if isinstance(v, list) and v else str(v)) for k, v in tags.items()}
    except Exception:
        return {}


def _mayoria(grupo, clave):
    c = collections.Counter(t.get(clave, "").strip() for _, t in grupo)
    c.pop("", None)
    return c.most_common(1)[0][0] if c else None


def _nombre_seguro(texto):
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", texto).strip().rstrip(". ")
    b = s.encode("utf-8")[:180]
    return b.decode("utf-8", "ignore") or "_"


def _flexible(texto):
    t = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in t if c.isalnum() and not unicodedata.combining(c)).lower()


def _hijo_flexible(carpeta, nombre):
    exacto = os.path.join(carpeta, nombre)
    if os.path.isdir(exacto):
        return exacto
    clave = _flexible(nombre)
    if clave and os.path.isdir(carpeta):
        for n in os.listdir(carpeta):
            if os.path.isdir(os.path.join(carpeta, n)) and _flexible(n) == clave:
                return os.path.join(carpeta, n)
    return None


def _tiene_otra_musica(carpeta, nombres):
    if not os.path.isdir(carpeta):
        return False
    return any(os.path.splitext(n)[1].lower() in EXT_AUDIO and n.lower() not in nombres
               for n in os.listdir(carpeta) if os.path.isfile(os.path.join(carpeta, n)))


def _quitar_disco(album):
    return re.sub(r"\s*[\(\[]\s*(?:cd|disc|disco|disk)\s*\d+\s*[\)\]]\s*$", "", album, flags=re.I).strip()


def _importar(carpeta, anio_original):
    archivos = sorted(_archivos_audio(carpeta))
    grupos = collections.OrderedDict()
    for a in archivos:
        t = _etiquetas(a)
        d = os.path.dirname(a)
        album_dir = os.path.dirname(d) if _DISCO.match(os.path.basename(d)) else d
        grupos.setdefault((album_dir, _quitar_disco(t.get("album", "")).lower()), []).append((a, t))  # CD1/CD2 = un álbum

    os.makedirs(RUTA_BIBLIOTECA, exist_ok=True)
    movidos, informe = [], []
    for (album_dir, _), g in grupos.items():
        aa = _mayoria(g, "albumartist") or _mayoria(g, "artist")
        if not aa:
            artista = "Artista desconocido"
        elif _ES_VARIOS.match(aa.strip()):
            artista = "Varios artistas"
        else:
            artista = re.sub(r"(?i)\s+(?:feat\.?|ft\.|featuring)\s+.*$", "", aa).strip()
        album = _quitar_disco(_mayoria(g, "album") or os.path.basename(album_dir)) or "Álbum desconocido"
        anio = None
        claves = ("originaldate", "originalyear", "date") if anio_original else ("date", "originaldate", "originalyear")
        for k in claves:
            m = re.search(r"(1[89]\d\d|20\d\d)", _mayoria(g, k) or "")
            if m:
                anio = m.group(1)
                break

        dir_artista = _nombre_seguro(artista)
        dir_album = _nombre_seguro(f"{anio} - {album}" if anio else album)
        nota = ""
        ruta_artista = _hijo_flexible(RUTA_BIBLIOTECA, dir_artista)
        if ruta_artista is None:
            ruta_artista = os.path.join(RUTA_BIBLIOTECA, dir_artista)
        elif os.path.basename(ruta_artista) != dir_artista:
            nota = f" (el artista ya existía como «{os.path.basename(ruta_artista)}»)"
        nombres = {os.path.basename(a).lower() for a, _ in g}
        ruta_album = _hijo_flexible(ruta_artista, dir_album)
        if ruta_album and _tiene_otra_musica(ruta_album, nombres):
            k = 2
            while _tiene_otra_musica(os.path.join(ruta_artista, f"{dir_album} ({k})"), nombres):
                k += 1
            nota += f" (ya había otro «{dir_album}»: se usa «{dir_album} ({k})»)"
            ruta_album = os.path.join(ruta_artista, f"{dir_album} ({k})")
        ruta_album = ruta_album or os.path.join(ruta_artista, dir_album)

        varias = len({os.path.dirname(a) for a, _ in g}) > 1
        n = existian = 0
        for a, _ in g:
            sub = os.path.basename(os.path.dirname(a))
            destino_dir = os.path.join(ruta_album, sub) if varias and _DISCO.match(sub) else ruta_album
            os.makedirs(destino_dir, exist_ok=True)
            lrc = os.path.splitext(a)[0] + ".lrc"
            for origen in [a] + ([lrc] if os.path.exists(lrc) else []):
                destino = os.path.join(destino_dir, os.path.basename(origen))
                if os.path.exists(destino):  # nunca se pisa lo que ya está en la Biblioteca
                    existian += origen == a
                    continue
                shutil.move(origen, destino)
                if origen == a:
                    movidos.append(destino)
                    n += 1
        rel = os.path.relpath(ruta_album, RUTA_BIBLIOTECA)
        informe.append(f"✓ {rel}: {n} canción(es)" + (f", {existian} ya estaban y se conservaron" if existian else "") + nota)
    return movidos, informe


def importar(id_trabajo, anio_original=True):
    """Mueve la descarga a la Biblioteca y borra su carpeta en pendientes.
    Devuelve JSON con ok, informe y movidos (rutas, para que Android las indexe)."""
    carpeta = _carpeta_trabajo(id_trabajo)
    if not os.path.isdir(carpeta):
        return _json(ok=False, informe="La descarga ya no está en DescargasHiFi.", movidos=[])
    try:
        movidos, informe = _importar(carpeta, bool(anio_original))
    except Exception as e:
        # no se borra nada: lo que falta sigue en pendientes y se puede reintentar
        return _json(ok=False, informe=f"No se pudo terminar de importar: {e}", movidos=[])
    descartar(id_trabajo)  # todo quedó en la Biblioteca: se borra la carpeta raíz de la descarga
    return _json(ok=True, informe="\n".join(informe), movidos=movidos)
