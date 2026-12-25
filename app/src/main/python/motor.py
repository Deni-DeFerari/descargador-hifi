"""Motor de descargas para Android (Chaquopy).

Usa 3 módulos distintos para intentar Dolby Atmos y 1 para FLAC Hi-Res de fallback.
"""
import collections
import contextlib
import importlib
import io
import json
import os
import pkgutil
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import unicodedata
import warnings

warnings.simplefilter("ignore", ResourceWarning)

RUTA_MUSICA = "/storage/emulated/0/Music/DescargasHiFi"
RUTA_PENDIENTES = RUTA_MUSICA + "/pendientes"
RUTA_BIBLIOTECA = "/storage/emulated/0/Download/Musica/Biblioteca"
MAX_SALIDA = 3000
EXT_AUDIO = {".flac", ".m4a", ".mp4", ".mp3", ".wav", ".aif", ".aiff", ".dsf", ".dff", ".wv", ".ape", ".ogg", ".opus",
             ".ec3", ".eac3", ".ac4"}
PLANTILLA_QOBUZ = "{albumartist}/{album} ({year})/%{?is_multidisc,Disc {media_number}/|}{tracknumber}. {tracktitle}.{ext}"

os.environ.setdefault("NO_COLOR", "1")
os.environ.setdefault("TERM", "dumb")
if not os.environ.get("HOME"):
    os.environ["HOME"] = os.path.dirname(os.path.abspath(__file__))

RUTA_TOKEN_TIDAL = os.path.join(os.environ["HOME"], ".config", "tidaler", "token_motor.json")
TV_CLIENT_ID = "4N3n6Q1x95LL5K7p"
_RUTA_FFMPEG = ""


def _asegurar_aes():
    import sys, types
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
        return (int.from_bytes(prefix, "big") << nbits) | initial_value

    crypto, cipher, aes, util, counter = (types.ModuleType(n) for n in (
        "Crypto", "Crypto.Cipher", "Crypto.Cipher.AES", "Crypto.Util", "Crypto.Util.Counter"))
    aes.new, aes.MODE_CBC, aes.MODE_CTR, aes.block_size = _Cifrador, MODE_CBC, MODE_CTR, 16
    counter.new = _new_counter
    cipher.AES, util.Counter, crypto.Cipher, crypto.Util = aes, counter, cipher, util
    for m in (crypto, cipher, aes, util, counter):
        sys.modules[m.__name__] = m


_asegurar_aes()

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
    buffer = io.StringIO()
    anterior = getattr(_LOCAL, "buffer", None)
    _LOCAL.buffer = buffer
    ok = False
    try:
        ok = funcion() is not False
    except SystemExit as e:
        ok = e.code in (0, None)
    except BaseException as e:
        buffer.write(f"\n{type(e).__name__}: {e}\n")
        buffer.write(traceback.format_exc(limit=3))
    finally:
        _LOCAL.buffer = anterior
    return ok, buffer.getvalue().strip()[-MAX_SALIDA:]


_BORDES = re.compile(r"[─-╿]")
_ERROR = re.compile(r"^\s*(Error\b|✗)", re.M)
_RUIDO = re.compile(r"Task was destroyed|Task exception was never retrieved|<Task |_staggered\.py|cb=\[|"
                    r"/data/data/|ResourceWarning|tracemalloc|Unclosed (client session|connector)|"
                    r"client_session:|connector:|connections:|^\s*(Traceback|File \"|\^+$)")


def _sin_claves(texto):
    return re.sub(r"(https?://[^\s?'\"]+)\?[^\s'\"]+", r"\1", str(texto))


def _limpiar(texto):
    lineas = [" ".join(_BORDES.sub(" ", l).split()) for l in _sin_claves(texto).splitlines()]
    lineas = [l for l in lineas if not _RUIDO.search(l)]
    errores = [l for l in lineas if _ERROR.search(l) or "Error" in l or "error" in l]
    if errores:
        lineas = errores + [""] + [l for l in lineas if l not in errores]
    salida = []
    for l in lineas:
        if l or (salida and salida[-1]):
            salida.append(l)
    return "\n".join(salida).strip()


def _formatear(ok, texto):
    texto = _limpiar(texto)
    ok = ok and not _ERROR.search(texto)
    return ("✅ Completado" if ok else "❌ Error") + (f":\n{texto}" if texto else "")


def _json(**datos):
    return json.dumps(datos, ensure_ascii=False)


def _entorno_ffmpeg(ruta_ffmpeg):
    global _RUTA_FFMPEG
    if not ruta_ffmpeg:
        return
    _RUTA_FFMPEG = ruta_ffmpeg
    carpeta = os.path.dirname(ruta_ffmpeg)
    actual_ld = os.environ.get("LD_LIBRARY_PATH", "")
    if carpeta not in actual_ld.split(":"):
        os.environ["LD_LIBRARY_PATH"] = carpeta + (":" + actual_ld if actual_ld else "")
    actual_path = os.environ.get("PATH", "")
    if carpeta not in actual_path.split(":"):
        os.environ["PATH"] = carpeta + (":" + actual_path if actual_path else "")
    os.environ["FFMPEG_BINARY"] = ruta_ffmpeg
    os.environ["IMAGEIO_FFMPEG_EXE"] = ruta_ffmpeg


def probar_ffmpeg(ruta_ffmpeg):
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
    _entorno_ffmpeg(ffmpeg_path)

    def _config():
        from tidaler.config import Settings
        settings = Settings()
        for clave, valor in (
            ("path_binary_ffmpeg", ffmpeg_path),
            ("extract_flac", "True"),
            ("quality_audio", "HI_RES_LOSSLESS"),
            ("download_dolby_atmos", "True"),
        ):
            settings.set_option(clave, valor)
        settings.save()

    ok, texto = _capturar(_config)
    return "Herramientas configuradas con FFmpeg." if ok else _formatear(ok, texto)


# ---------------------------------------------------------------- Logins TIDAL (Device Flow + TV)

_tidal_pendiente = None


def _guardar_token_tidal(session):
    os.makedirs(os.path.dirname(RUTA_TOKEN_TIDAL), exist_ok=True)
    datos = {
        "flujo": "device",
        "token_type": getattr(session, "token_type", None) or "Bearer",
        "access_token": getattr(session, "access_token", None),
        "refresh_token": getattr(session, "refresh_token", None),
        "expiry_time": getattr(session, "expiry_time", None),
    }
    temporal = RUTA_TOKEN_TIDAL + ".tmp"
    with open(temporal, "w", encoding="utf-8") as f:
        json.dump(datos, f)
    os.replace(temporal, RUTA_TOKEN_TIDAL)


def _leer_token_tidal():
    try:
        with open(RUTA_TOKEN_TIDAL, encoding="utf-8") as f:
            d = json.load(f)
        if d.get("access_token") and d.get("flujo") == "device":
            return d
    except (OSError, ValueError):
        pass
    return None


def _cargar_sesion_tidal(tidal):
    tidal.is_pkce = False
    d = _leer_token_tidal()
    if not d or not d.get("access_token"):
        tidal.token_from_storage = False
        return False, "No hay sesión de TIDAL con Device Flow. Pulsa 'Login en TIDAL' con el campo vacío."
    tidal.token_from_storage = True
    try:
        ok = tidal.session.load_oauth_session(
            d.get("token_type") or "Bearer",
            d.get("access_token"),
            d.get("refresh_token"),
            d.get("expiry_time"),
            is_pkce=False,
        )
    except Exception as e:
        codigo = getattr(getattr(e, "response", None), "status_code", None)
        if codigo in (400, 401, 403):
            return False, f"TIDAL rechazó la sesión guardada ({codigo}: expiró o se cerró). Vuelve a hacer login en Ajustes."
        return False, (f"No se pudo conectar con TIDAL ({type(e).__name__}). Revisa la conexión: "
                       "la sesión guardada se conserva.")
    if not ok:
        return False, "TIDAL rechazó la sesión guardada (expiró o se cerró). Vuelve a hacer login en Ajustes."
    if getattr(tidal.session, "access_token", None) and tidal.session.access_token != d.get("access_token"):
        with contextlib.suppress(Exception):
            _guardar_token_tidal(tidal.session)
    return True, ""


def _credenciales_device(tidal):
    cid = TV_CLIENT_ID
    sec = ""
    try:
        from tidaler import constants as C
        tv = getattr(C, "TV_CLIENT_ID", None)
        if tv:
            cid = tv
        sec = (getattr(C, "TV_CLIENT_SECRET", None)
               or getattr(C, "ATMOS_CLIENT_SECRET", None)
               or "")
    except Exception:
        pass
    return cid, sec


def login_tidal(url_oops=""):
    entrada = (url_oops or "").strip()

    def _paso():
        global _tidal_pendiente
        import requests
        from tidaler.config import Settings, Tidal

        if _tidal_pendiente and (_tidal_pendiente.get("esperando") or entrada):
            p = _tidal_pendiente
            datos = {
                "client_id": p["client_id"],
                "device_code": p["device_code"],
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "scope": "r_usr w_usr w_sub",
            }
            if p.get("client_secret"):
                datos["client_secret"] = p["client_secret"]
            r = requests.post("https://auth.tidal.com/v1/oauth2/token", data=datos, timeout=30)
            d = r.json() if r.content else {}
            if d.get("access_token"):
                tidal = p["tidal"]
                tidal.is_pkce = False
                ok = tidal.session.load_oauth_session(
                    d.get("token_type") or "Bearer",
                    d["access_token"],
                    d.get("refresh_token"),
                    time.time() + int(d.get("expires_in", 3600)),
                    is_pkce=False,
                )
                if not ok:
                    raise RuntimeError("TIDAL no aceptó el token de dispositivo.")
                with contextlib.suppress(Exception):
                    if hasattr(tidal, "login_finalize"):
                        tidal.login_finalize()
                with contextlib.suppress(Exception):
                    if hasattr(tidal, "token_persist"):
                        tidal.token_persist()
                _guardar_token_tidal(tidal.session)
                _tidal_pendiente = None
                return "Login en TIDAL correcto (Device Flow, TV). Token guardado."
            error = d.get("error") or d.get("error_description") or ""
            if error in ("authorization_pending", "slow_down") or "pending" in str(error).lower():
                return ("⏳ Aún no autorizaste en TIDAL. Abre el enlace, completa el paso y vuelve a pulsar "
                        "'Login en TIDAL'.")
            raise RuntimeError(f"TIDAL no entregó el token: {error or d}")

        tidal = Tidal(Settings())
        if _cargar_sesion_tidal(tidal)[0]:
            _tidal_pendiente = None
            return "Ya tienes una sesión válida en TIDAL (Device Flow)."
        cid, sec = _credenciales_device(tidal)
        datos = {"client_id": cid, "scope": "r_usr w_usr w_sub"}
        r = requests.post("https://auth.tidal.com/v1/oauth2/device_authorization", data=datos, timeout=30)
        d = r.json() if r.content else {}
        if not d.get("deviceCode"):
            raise RuntimeError(f"TIDAL no inició el login por dispositivo: {d}")
        _tidal_pendiente = {
            "esperando": True,
            "tidal": tidal,
            "device_code": d["deviceCode"],
            "client_id": cid,
            "client_secret": sec,
        }
        url = d.get("verificationUriComplete") or d.get("verificationUri") or "https://link.tidal.com"
        codigo = d.get("userCode") or ""
        return (
            "1. Abre este enlace en el navegador e inicia sesión en TIDAL:\n\n"
            f"{url}\n\n"
            + (f"2. Si te pide un código, es: {codigo}\n\n" if codigo else "")
            + "3. Cuando TIDAL confirme el inicio de sesión, vuelve aquí y pulsa otra vez 'Login en TIDAL'."
        )

    mensaje = {}
    ok, texto = _capturar(lambda: mensaje.setdefault("m", _paso()))
    return mensaje["m"] if ok and "m" in mensaje else _formatear(ok, texto)


def _tidal_conectado():
    from tidaler.config import Settings, Tidal
    r = {}
    _capturar(lambda: r.setdefault("r", _cargar_sesion_tidal(Tidal(Settings()))))
    return r.get("r", (False, "No se pudo revisar la sesión de TIDAL."))


# ---------------------------------------------------------------- Qobuz

_QOBUZ_LISTO = False
_LOCK_QOBUZ = threading.Lock()


def _preparar_qobuz():
    global _QOBUZ_LISTO
    with _LOCK_QOBUZ:
        if _QOBUZ_LISTO:
            return
        import aiohttp
        import qobuz_cli.media.downloader as d
        propio = threading.local()

        async def get_connection_pool(max_workers=8):
            s = getattr(propio, "pool", None)
            if s is not None and not s.closed:
                return s
            conector = aiohttp.TCPConnector(limit=max_workers * 2, limit_per_host=max_workers, ttl_dns_cache=600,
                                            keepalive_timeout=30, enable_cleanup_closed=True, force_close=False)
            s = aiohttp.ClientSession(connector=conector,
                                      timeout=aiohttp.ClientTimeout(total=None, sock_connect=15, sock_read=90),
                                      headers={"Accept-Encoding": "gzip, deflate, br"})
            propio.pool = s
            return s

        async def close_connection_pool():
            s = getattr(propio, "pool", None)
            if s is not None and not s.closed:
                await s.close()
            propio.pool = None

        class _CandadoEntreHilos:
            def __init__(self):
                self._candado = threading.Lock()

            async def __aenter__(self):
                self._candado.acquire()

            async def __aexit__(self, *_):
                self._candado.release()

        d.get_connection_pool = get_connection_pool
        d.close_connection_pool = close_connection_pool
        d.Downloader._chunk_lock = _CandadoEntreHilos()
        _QOBUZ_LISTO = True


def login_qobuz(token):
    token = (token or "").strip()
    if not token:
        return "❌ Pega tu token de Qobuz en el campo de token antes de pulsar 'Login en QOBUZ'."
    _preparar_qobuz()
    from qobuz_cli.cli.app import app
    ok, texto = _capturar(lambda: app(args=["init", "--force", token], prog_name="qobuz-cli", standalone_mode=False))
    return _formatear(ok, texto)


# ---------------------------------------------------------------- Trabajos

_LOCK_CWD = threading.Lock()
_DISCO = re.compile(r"^(?:cd|disc|disco|disk)\s*\d+$", re.I)
_URL = re.compile(r"https?://[^\s\"'<>]*(?:tidal\.com|qobuz\.com)[^\s\"'<>]*", re.I)
_ESTADO = {}
_LOCK_ESTADO = threading.Lock()


def servicio_de(url):
    u = (url or "").lower()
    return "tidal" if "tidal.com" in u else "qobuz" if "qobuz.com" in u else ""


def normalizar_url(texto):
    m = _URL.search(texto or "")
    if not m:
        return ""
    url = m.group(0).rstrip(".,;:!?)]}»")
    url = url.split("#", 1)[0].split("?", 1)[0]
    if url.endswith("/u"):
        url = url[:-2]
    return url.rstrip("/")


def _carpeta_trabajo(id_trabajo):
    return os.path.join(RUTA_PENDIENTES, id_trabajo)


def _ficha(id_trabajo):
    return os.path.join(RUTA_PENDIENTES, id_trabajo + ".json")


def _guardar_ficha(id_trabajo, ficha):
    temporal = _ficha(id_trabajo) + ".tmp"
    with open(temporal, "w", encoding="utf-8") as f:
        json.dump(ficha, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporal, _ficha(id_trabajo))


def _preparar_pendientes():
    os.makedirs(RUTA_PENDIENTES, exist_ok=True)
    nomedia = os.path.join(RUTA_PENDIENTES, ".nomedia")
    if not os.path.exists(nomedia):
        open(nomedia, "w").close()


def _archivos_audio(carpeta):
    for raiz, dirs, archivos in os.walk(carpeta):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for a in archivos:
            if os.path.splitext(a)[1].lower() in EXT_AUDIO:
                yield os.path.join(raiz, a)


def _carpeta_album(archivos, raiz):
    dirs = set()
    for a in archivos:
        d = os.path.dirname(a)
        dirs.add(os.path.dirname(d) if _DISCO.match(os.path.basename(d)) else d)
    return dirs.pop() if len(dirs) == 1 else os.path.commonpath(list(dirs) + [raiz])


def _fase(id_trabajo, **cambios):
    with _LOCK_ESTADO:
        _ESTADO.setdefault(id_trabajo, {}).update(cambios)


def _cancelado(id_trabajo):
    return _ESTADO.get(id_trabajo, {}).get("cancelado", False)


def progreso(id_trabajo):
    e = dict(_ESTADO.get(id_trabajo, {}))
    carpeta = _carpeta_trabajo(id_trabajo)
    archivos = list(_archivos_audio(carpeta)) if os.path.isdir(carpeta) else []
    mb = sum(os.path.getsize(a) for a in archivos if os.path.exists(a)) / 1048576
    total = e.get("total") or 0
    hechos = len(archivos)
    pct = min(99, int(hechos * 100 / total)) if total else -1
    if e.get("fase") in ("Validando calidad", "Listo"):
        pct = 100
    return _json(fase=e.get("fase", ""), hechos=hechos, total=total, porcentaje=pct, mb=round(mb, 1))


def cancelar(id_trabajo):
    _fase(id_trabajo, cancelado=True, fase="Cancelado")
    ev = _ESTADO.get(id_trabajo, {}).get("abortar")
    if ev is not None:
        ev.set()
    descartar(id_trabajo)
    return "Descarga cancelada."


# ---------------------------------------------------------------- Origen

def _hz(valor):
    try:
        v = float(valor)
    except (TypeError, ValueError):
        return 0
    return int(round(v * 1000)) if v < 1000 else int(v)


def _formato(bits, hz):
    if not bits or not hz:
        return "?"
    k = hz / 1000
    return f"{bits}/{k:g}"


def _origen_qobuz(url):
    import asyncio
    _preparar_qobuz()
    from qobuz_cli.api.client import QobuzAPIClient
    from qobuz_cli.cli.app import CONFIG_FILE
    from qobuz_cli.storage.config_manager import ConfigManager
    from qobuz_cli.utils.path import parse_qobuz_url

    tipo_id = parse_qobuz_url(url)
    if not tipo_id or tipo_id[0] not in ("album", "track"):
        return None
    tipo, mid = tipo_id

    async def _consultar():
        config = ConfigManager(CONFIG_FILE).load_config({})
        cliente = QobuzAPIClient(config.app_id, config.secrets, 2)
        try:
            usuario = await cliente.authenticator.authenticate_with_token(config.token)
            if tipo == "album":
                meta = await cliente.fetch_album_metadata(mid)
                pistas = (meta.get("tracks") or {}).get("items") or []
            else:
                pistas = [await cliente.fetch_track_metadata(mid)]
            entrega = await cliente.fetch_track_url(str(pistas[0]["id"]), 27) if pistas else {}
            imagen = (meta if tipo == "album" else (pistas[0].get("album") or {}) if pistas else {}).get("image") or {}
            return usuario, pistas, entrega, imagen.get("large") or imagen.get("small") or ""
        finally:
            await cliente.close()

    usuario, pistas, entrega, portada = asyncio.run(_consultar())
    parametros = (usuario.get("credential") or {}).get("parameters") or {}
    return dict(
        total=len(pistas),
        pistas=[dict(disco=int(p.get("media_number") or 1), pista=int(p.get("track_number") or 0),
                     titulo=p.get("title") or "", bits=int(p.get("maximum_bit_depth") or 0),
                     hz=_hz(p.get("maximum_sampling_rate"))) for p in pistas],
        hires_cuenta=parametros.get("hires_streaming"),
        entrega=_formato(int(entrega.get("bit_depth") or 0), _hz(entrega.get("sampling_rate"))),
        restricciones=[r.get("code") for r in entrega.get("restrictions") or [] if r.get("code")],
        portada=portada,
    )


def _sesion_tidal():
    from tidaler.config import Settings, Tidal
    import tidalapi

    settings = Settings()
    for clave, valor in (
        ("download_dolby_atmos", "True"),
        ("extract_flac", "True"),
        ("quality_audio", "HI_RES_LOSSLESS"),
    ):
        with contextlib.suppress(Exception):
            settings.set_option(clave, valor)
    with contextlib.suppress(Exception):
        settings.save()

    tidal = Tidal(settings)
    tidal.is_pkce = False
    ok, motivo = _cargar_sesion_tidal(tidal)
    if not ok:
        raise RuntimeError(motivo)

    tidal.session.audio_quality = tidalapi.Quality.hi_res_lossless
    with contextlib.suppress(Exception):
        tidal.settings.data.quality_audio = tidalapi.Quality.hi_res_lossless
    for clave, valor in (
        ("download_dolby_atmos", "True"),
        ("extract_flac", "True"),
        ("quality_audio", "HI_RES_LOSSLESS"),
    ):
        with contextlib.suppress(Exception):
            tidal.settings.set_option(clave, valor)
    with contextlib.suppress(Exception):
        tidal.settings.save()
    return tidal


def _pistas_tidal(url):
    from tidaler.constants import MediaType
    from tidaler.helper.tidal import get_tidal_media_id, get_tidal_media_type

    tipo = get_tidal_media_type(url)
    mid = get_tidal_media_id(url)
    tidal = _sesion_tidal()
    s = tidal.session
    sesion = dict(pkce=bool(getattr(tidal, "is_pkce", False)), calidad=str(s.audio_quality))
    if tipo == MediaType.ALBUM:
        return s.album(mid).tracks(), sesion
    if tipo == MediaType.TRACK:
        return [s.track(mid)], sesion
    return None, sesion


def _solo_atmos(pista):
    modos = [str(m) for m in getattr(pista, "audio_modes", None) or []]
    return "DOLBY_ATMOS" in modos and "STEREO" not in modos


def _tiene_atmos(pista):
    modos = [str(m) for m in getattr(pista, "audio_modes", None) or []]
    return "DOLBY_ATMOS" in modos


AVISO_ATMOS = ("La app pidió Dolby Atmos (download_dolby_atmos activo), pero TIDAL no lo entregó a tu cuenta "
               "o la sesión; se descargó en estéreo sin pérdida o falló Atmos con 4005. Revisa tu suscripción "
               "de TIDAL HiFi Plus/Atmos o usa el enlace de la edición estéreo.")


def _origen_tidal(url, con_calidad):
    pistas, sesion = _pistas_tidal(url)
    if pistas is None:
        return None
    datos = []
    entrega = collections.Counter()
    fallo = ""
    for t in pistas[:80]:
        d = dict(disco=int(getattr(t, "volume_num", 1) or 1), pista=int(getattr(t, "track_num", 0) or 0),
                 titulo=getattr(t, "name", "") or "", bits=0, hz=0,
                 atmos=_solo_atmos(t), tiene_atmos=_tiene_atmos(t))
        if con_calidad:
            try:
                st = t.get_stream()
                d.update(bits=int(st.bit_depth or 0), hz=int(st.sample_rate or 0))
                entrega[f"{st.audio_quality}"] += 1
            except Exception as e:
                fallo = fallo or _causa(e)
        datos.append(d)
    return dict(total=len(pistas), pistas=datos, sesion=sesion, fallo=fallo,
                entrega=", ".join(str(k) for k in entrega) if entrega else "")


def _origen(servicio, url, con_calidad=True):
    try:
        return _origen_qobuz(url) if servicio == "qobuz" else _origen_tidal(url, con_calidad)
    except Exception as e:
        return dict(error=_sin_claves(e))


# ---------------------------------------------------------------- Validación

def _medir(ruta):
    try:
        from mutagen import File as MFile
        f = MFile(ruta)
        info = f.info if f is not None else None
        return int(getattr(info, "bits_per_sample", 0) or 0), int(getattr(info, "sample_rate", 0) or 0)
    except Exception:
        return 0, 0


def _codec_estereo(ruta):
    try:
        from mutagen import File as MFile
        f = MFile(ruta)
        if type(f).__name__ == "FLAC":
            return "FLAC"
        codec = str(getattr(getattr(f, "info", None), "codec", "") or "").lower()
        if any(p in codec for p in ("ec-3", "eac3", "ec3", "ac-4", "ac4")):
            return ""
        return "AAC" if codec.startswith("mp4a") else codec.upper() if codec in ("flac", "alac") else ""
    except Exception:
        return ""


def _es_atmos(ruta):
    ext = os.path.splitext(ruta)[1].lower()
    if ext in (".ec3", ".eac3", ".ac4"):
        return True
    try:
        from mutagen import File as MFile
        f = MFile(ruta)
        codec = str(getattr(getattr(f, "info", None), "codec", "") or "").lower()
        return any(p in codec for p in ("ec-3", "eac3", "ec3", "ac-4", "ac4"))
    except Exception:
        return False


def _num(valor):
    m = re.match(r"\s*(\d+)", str(valor or ""))
    return int(m.group(1)) if m else 0


def _validar(servicio, url, archivos, origen=None):
    atmos = {(p["disco"], p["pista"]) for p in (origen or {}).get("pistas", []) if p.get("atmos")}
    if origen is None or (servicio == "tidal" and not any(p.get("bits") for p in origen.get("pistas", []))):
        origen = _origen(servicio, url, con_calidad=True)
    atmos |= {(p["disco"], p["pista"]) for p in (origen or {}).get("pistas", []) if p.get("atmos")}
    medidas = []
    for a in archivos:
        t = _etiquetas(a)
        bits, hz = _medir(a)
        medidas.append(dict(nombre=os.path.basename(a), disco=_num(t.get("discnumber")) or 1,
                            pista=_num(t.get("tracknumber")), titulo=t.get("title", ""), bits=bits, hz=hz))
    formatos = collections.Counter(
        "Dolby Atmos" if _es_atmos(a) else _formato(m["bits"], m["hz"])
        for m, a in zip(medidas, archivos)
    )
    obtenido = ", ".join(f"{n}× {f}" if len(formatos) > 1 else f for f, n in formatos.most_common())

    estereo = [(m["nombre"], c) for m, a in zip(medidas, archivos)
               if (m["disco"], m["pista"]) in atmos and not _es_atmos(a) and (c := _codec_estereo(a))]
    if estereo:
        aac = sum(c == "AAC" for _, c in estereo)
        detalle = "\n".join(f"{n}: {c} estéreo (origen Dolby Atmos)" for n, c in estereo[:30])
        if aac:
            return dict(estado="menor", detalle=detalle,
                        resumen=f"✖ {aac} de {len(medidas)} pista(s) llegaron en AAC, con pérdida. {AVISO_ATMOS}")
        if len(medidas) >= (origen or {}).get("total", 0):
            return dict(estado="sin_comparar", detalle=detalle,
                        resumen=f"⚠ {AVISO_ATMOS} Llegó sin pérdida ({obtenido}). Impórtala si te sirve.")

    if not origen or origen.get("error") or not origen.get("pistas"):
        if origen is not None:
            return dict(estado="sin_comparar", detalle="",
                        resumen=f"⚠ Descargado en {obtenido}, sin validar: {origen.get('error') or 'el servicio no entregó la lista de pistas'}."
                                " Pulsa Validar para reintentar.")
        return dict(estado="sin_datos", detalle="",
                    resumen=f"Descargado en {obtenido}. Este tipo de enlace (playlist, artista o mix) no se puede comparar con el origen.")

    por_num = {(p["disco"], p["pista"]): p for p in origen["pistas"]}
    por_titulo = {_flexible(p["titulo"]): p for p in origen["pistas"]}
    menores, iguales, sin_ref = [], 0, 0
    for m, a in zip(medidas, archivos):
        p = por_num.get((m["disco"], m["pista"])) or por_titulo.get(_flexible(m["titulo"]))
        if _es_atmos(a):
            iguales += 1
            continue
        if not p or not p.get("bits"):
            sin_ref += 1
            continue
        if m["bits"] < p["bits"] or m["hz"] < p["hz"]:
            menores.append(f"{m['nombre']}: {_formato(m['bits'], m['hz'])} (origen {_formato(p['bits'], p['hz'])})")
        else:
            iguales += 1

    maximo = max(((p["bits"], p["hz"]) for p in origen["pistas"] if p.get("bits")), default=(0, 0))
    faltan = max(0, origen.get("total", 0) - len(medidas))
    extra = f" Faltan {faltan} pista(s) de {origen['total']}." if faltan else ""
    if menores:
        causa = ""
        if servicio == "qobuz":
            if origen.get("hires_cuenta") is False:
                causa = " Causa: tu cuenta de Qobuz no tiene Hi-Res habilitado (hires_streaming = no)."
            elif origen.get("restricciones"):
                causa = f" Qobuz entrega {origen.get('entrega')} a tu cuenta; restricciones: {', '.join(origen['restricciones'])}."
            else:
                causa = f" Qobuz entrega {origen.get('entrega')} a tu cuenta para este álbum."
        elif servicio == "tidal":
            ses = origen.get("sesion") or {}
            causa = (f" TIDAL informa {origen.get('entrega') or '?'} para estas pistas;"
                     f" sesión pedida: {ses.get('calidad', '?')}, login PKCE: {'sí' if ses.get('pkce') else 'no (Device TV)'}."
                     " Si el origen dice 24 bits y llegó 16/44.1, la descarga no aplicó la calidad máxima: reintenta desde cero.")
        return dict(estado="menor",
                    resumen=f"✖ {len(menores)} de {len(medidas)} pista(s) por debajo del origen "
                            f"({obtenido} frente a {_formato(*maximo)}).{causa}{extra}",
                    detalle="\n".join(menores[:30]))
    if faltan:
        resto = "coinciden con el origen" if iguales else "no se pudieron comparar con el origen"
        return dict(estado="menor", detalle="",
                    resumen=f"✖ Faltan {faltan} de {origen['total']} pista(s); las {len(medidas)} descargadas"
                            f" {resto} ({obtenido or '—'}). Reintenta desde cero.")
    if not iguales:
        nombre = "Qobuz" if servicio == "qobuz" else "TIDAL"
        if any(p.get("bits") for p in origen["pistas"]):
            motivo = f"las pistas descargadas no calzan con la lista de {nombre}"
        else:
            motivo = f"{nombre} no informó la calidad de ninguna" + (f" ({origen['fallo']})" if origen.get("fallo") else "")
        return dict(estado="sin_comparar", detalle="",
                    resumen=f"⚠ No se pudo comparar ninguna de las {len(medidas)} pista(s): {motivo}. Descargado en {obtenido}."
                            " Pulsa Validar para reintentar.")
    estado = "igual"
    resumen = (f"✔ {iguales} pista(s) idénticas a la calidad de origen ({obtenido})."
               + (f" {sin_ref} sin referencia." if sin_ref else ""))
    return dict(estado=estado, resumen=resumen, detalle="")


# ---------------------------------------------------------------- Descarga

def _causa(e):
    resp = getattr(e, "response", None)
    if resp is None:
        resp = getattr(getattr(e, "__cause__", None), "response", None)
    if resp is not None:
        try:
            d = resp.json()
        except Exception:
            d = {}
        d = d if isinstance(d, dict) else {}
        codigo = f"{resp.status_code}" + (f"/{d['subStatus']}" if d.get("subStatus") else "")
        return f"TIDAL respondió {codigo}" + (f": {d['userMessage']}" if d.get("userMessage") else "")
    return f"{type(e).__name__}: {str(e).split(' for url')[0][:160]}"


class _RegistroTidal:
    def __init__(self):
        self._candado = threading.Lock()
        self.lineas = []

    def _anotar(self, texto):
        with self._candado:
            if texto not in self.lineas:
                self.lineas.append(texto)

    def debug(self, valor):
        pass

    def info(self, valor):
        if not str(valor).startswith(("Downloaded item", "Finished list")):
            self._anotar(str(valor))

    def error(self, valor):
        self._anotar(f"✗ {valor}")

    warning = critical = error

    def exception(self, valor):
        e = sys.exc_info()[1]
        self._anotar(f"✗ {valor}" + (f" {_causa(e)}" if e is not None else ""))


def _resolver_cli(candidatos):
    """Localiza el objeto CLI (Typer/Click) entre posibles rutas de módulo y nombres de atributo."""
    for mod_nombre, attrs in candidatos:
        try:
            mod = importlib.import_module(mod_nombre)
        except Exception:
            continue
        for attr in attrs:
            obj = getattr(mod, attr, None)
            if callable(obj):
                return obj
    return None


def _parchear_dataclass_wizard():
    """Inyecta Pattern en dataclass_wizard si falta (tidal-wave lo importa pero dataclass-wizard 1.0 lo quitó)."""
    try:
        import dataclass_wizard
    except Exception:
        return
    if not hasattr(dataclass_wizard, "Pattern"):
        with contextlib.suppress(Exception):
            dataclass_wizard.Pattern = re.Pattern
    with contextlib.suppress(Exception):
        for _, nombre, _ in pkgutil.iter_modules(dataclass_wizard.__path__):
            try:
                mod = importlib.import_module(f"dataclass_wizard.{nombre}")
                if mod is not None and not hasattr(mod, "Pattern"):
                    mod.Pattern = getattr(dataclass_wizard, "Pattern", re.Pattern)
            except Exception:
                pass


def _sincronizar_tokens_externos():
    """Inyecta el token Device Flow guardado en token_motor.json hacia ~/.tiddl y tidal-wave."""
    d = _leer_token_tidal()
    if not d or not d.get("access_token"):
        return

    home = os.environ["HOME"]
    expira = int(d.get("expiry_time") or (time.time() + 3600))

    dir_tiddl = os.path.join(home, ".tiddl")
    os.makedirs(dir_tiddl, exist_ok=True)
    with open(os.path.join(dir_tiddl, "auth.json"), "w", encoding="utf-8") as f:
        json.dump({
            "token": d["access_token"],
            "refresh_token": d.get("refresh_token") or "",
            "expires": expira,
            "client_id": TV_CLIENT_ID,
        }, f)

    dir_tw = os.path.join(home, ".config", "tidal-wave")
    os.makedirs(dir_tw, exist_ok=True)
    with open(os.path.join(dir_tw, "session.json"), "w", encoding="utf-8") as f:
        json.dump({
            "token_type": d.get("token_type") or "Bearer",
            "access_token": d["access_token"],
            "refresh_token": d.get("refresh_token") or "",
            "expiry_time": expira,
        }, f)


def _archivos_validos(archivos, exigir_atmos):
    if not archivos:
        return False
    if not exigir_atmos:
        return True
    return any(_es_atmos(a) for a in archivos)


def _descargar_tidal(id_trabajo, url, carpeta, abortar, origen=None):
    from types import SimpleNamespace
    from rich.progress import Progress
    from tidaler import cli
    from tidaler.config import HandlingApp, Settings
    from tidaler.constants import CTX_TIDAL
    from tidaler.download import Download

    if _RUTA_FFMPEG:
        _entorno_ffmpeg(_RUTA_FFMPEG)
    _parchear_dataclass_wizard()
    _sincronizar_tokens_externos()

    exigir_atmos = bool(origen and any(p.get("atmos") or p.get("tiene_atmos") for p in origen.get("pistas", [])))

    def _intento_tiddl_atmos():
        """Intento 1: tiddl ejecutado in-process forzando Dolby Atmos."""
        try:
            tiddl_app = _resolver_cli([
                ("tiddl.cli", ("cli", "app")),
                ("tiddl.cli.cli", ("cli", "app")),
                ("tiddl.cli.app", ("app", "cli")),
                ("tiddl.__main__", ("app", "cli")),
                ("tiddl.main", ("app", "cli")),
            ])
            if tiddl_app is None:
                return False, "tiddl atmos: módulo CLI no encontrado (se buscó cli/app)", [], True

            for flag_ruta in ("-p", "-o"):
                shutil.rmtree(carpeta, ignore_errors=True)
                os.makedirs(carpeta, exist_ok=True)
                try:
                    tiddl_app(
                        args=["download", "-q", "max", "-da", "only", flag_ruta, str(carpeta), url],
                        prog_name="tiddl",
                        standalone_mode=False,
                    )
                    break
                except SystemExit as e:
                    if e.code in (0, None):
                        break
                    if flag_ruta == "-p":
                        continue
                    return False, f"tiddl atmos salió con código {e.code}", [], True
                except Exception as e:
                    if flag_ruta == "-p" and ("no such option" in str(e).lower() or "unrecognized" in str(e).lower()):
                        continue
                    raise

            archivos = list(_archivos_audio(carpeta))
            if not _archivos_validos(archivos, exigir_atmos):
                return False, "tiddl atmos: sin archivos Atmos válidos", archivos, True
            return True, "", archivos, False
        except Exception as e:
            return False, f"tiddl atmos: {e}", [], True

    def _intento_tidal_wave_atmos():
        """Intento 2: tidal-wave ejecutado in-process forzando Dolby Atmos."""
        try:
            _parchear_dataclass_wizard()
            tw_app = _resolver_cli([
                ("tidal_wave.main", ("app", "cli")),
                ("tidal_wave.cli", ("app", "cli")),
                ("tidal_wave.__main__", ("app", "cli")),
                ("tidal_wave", ("app", "cli")),
            ])
            if tw_app is None:
                return False, "tidal-wave atmos: módulo CLI no encontrado o falló al importar", [], True

            try:
                tw_app(
                    args=["--audio-format", "atmos", "--output-dir", str(carpeta), "--log-level", "ERROR", url],
                    prog_name="tidal-wave",
                    standalone_mode=False,
                )
            except SystemExit as e:
                if e.code not in (0, None):
                    return False, f"tidal-wave atmos salió con código {e.code}", [], True

            archivos = list(_archivos_audio(carpeta))
            if not _archivos_validos(archivos, exigir_atmos):
                return False, "tidal-wave atmos: sin archivos Atmos válidos", archivos, True
            return True, "", archivos, False
        except Exception as e:
            return False, f"tidal-wave atmos: {e}", [], True

    def _intento_tidal_dl_ng_atmos():
        """Intento 3: tidal-dl-ng con switch_to_atmos_session."""
        try:
            tidal = _sesion_tidal()
            with contextlib.suppress(Exception):
                if hasattr(tidal, "switch_to_atmos_session"):
                    tidal.switch_to_atmos_session()
            settings = Settings()
            settings.set_option("download_dolby_atmos", "True")
            settings.save()
            handling = HandlingApp()
            registro = _RegistroTidal()
            dl = Download(
                tidal_obj=tidal,
                skip_existing=False,
                path_base=carpeta,
                fn_logger=registro,
                progress=Progress(auto_refresh=False),
                progress_overall=Progress(auto_refresh=False),
                event_abort=abortar,
                event_run=handling.event_run,
            )
            cli._process_url(dl, SimpleNamespace(obj={CTX_TIDAL: tidal}), handling, url, 0, 0)
            texto = "\n".join(registro.lineas)
            archivos = list(_archivos_audio(carpeta))
            fallo_4005 = "4005" in texto or "Asset is not ready" in texto
            if fallo_4005 or not _archivos_validos(archivos, exigir_atmos):
                return False, texto or "tidal-dl-ng atmos: sin archivos Atmos válidos", archivos, True
            return True, texto, archivos, False
        except Exception as e:
            return False, f"tidal-dl-ng atmos: {e}", [], True

    def _intento_flac_full():
        """Intento 4: FLAC máxima calidad (sin Atmos)."""
        try:
            tidal = _sesion_tidal()
            settings = Settings()
            settings.set_option("download_dolby_atmos", "False")
            settings.set_option("quality_audio", "HI_RES_LOSSLESS")
            settings.save()
            handling = HandlingApp()
            registro = _RegistroTidal()
            dl = Download(
                tidal_obj=tidal,
                skip_existing=False,
                path_base=carpeta,
                fn_logger=registro,
                progress=Progress(auto_refresh=False),
                progress_overall=Progress(auto_refresh=False),
                event_abort=abortar,
                event_run=handling.event_run,
            )
            cli._process_url(dl, SimpleNamespace(obj={CTX_TIDAL: tidal}), handling, url, 0, 0)
            texto = "\n".join(registro.lineas)
            archivos = list(_archivos_audio(carpeta))
            if not archivos:
                return False, texto or "FLAC fallback: sin archivos", [], True
            return True, texto, archivos, False
        except Exception as e:
            return False, f"FLAC fallback: {e}", [], True

    # --- Secuencia de intentos ---
    intentos = [
        ("tiddl (Atmos)", _intento_tiddl_atmos, exigir_atmos),
        ("tidal-wave (Atmos)", _intento_tidal_wave_atmos, exigir_atmos),
        ("tidal-dl-ng (Atmos)", _intento_tidal_dl_ng_atmos, exigir_atmos),
        ("FLAC Hi-Res", _intento_flac_full, False),
    ]

    errores_intentos = []
    for nombre, funcion, exigir in intentos:
        if _cancelado(id_trabajo):
            return False
        shutil.rmtree(carpeta, ignore_errors=True)
        os.makedirs(carpeta, exist_ok=True)
        ok, texto, archivos, fallo = funcion()
        if ok and archivos and not fallo:
            if texto:
                print(f"[{nombre}] {texto}")
            return ok
        if texto:
            errores_intentos.append(f"[{nombre}] {texto}")

    if errores_intentos:
        print("\n".join(errores_intentos))
    return False


def _descargar_qobuz(id_trabajo, url):
    _preparar_qobuz()
    from qobuz_cli.cli.app import app
    with _LOCK_CWD:
        if os.getcwd() != RUTA_MUSICA:
            os.chdir(RUTA_MUSICA)
    plantilla = f"pendientes/{id_trabajo}/{PLANTILLA_QOBUZ}"
    args = ["download", "-q", "4", "--no-archive", "--embed-art", "--og-cover", "-o", plantilla, url]
    return app(args=args, prog_name="qobuz-cli", standalone_mode=False)


def descargar(id_trabajo, url):
    url = normalizar_url(url)
    servicio = servicio_de(url)
    if not servicio:
        return _json(ok=False, mensaje="No encontré un enlace de TIDAL o Qobuz en el texto.")
    try:
        _preparar_pendientes()
    except OSError as e:
        return _json(ok=False, mensaje=f"No se puede escribir en {RUTA_MUSICA}: {e}. Revisa el permiso de acceso a archivos.")
    carpeta = _carpeta_trabajo(id_trabajo)
    shutil.rmtree(carpeta, ignore_errors=True)
    os.makedirs(carpeta, exist_ok=True)
    abortar = threading.Event()
    _fase(id_trabajo, fase="Consultando el origen", total=0, cancelado=False, abortar=abortar)

    if servicio == "tidal":
        conectado, motivo = _tidal_conectado()
        if not conectado:
            shutil.rmtree(carpeta, ignore_errors=True)
            return _json(ok=False, mensaje=motivo)

    origen = _origen(servicio, url, con_calidad=False)
    _fase(id_trabajo, fase="Descargando", total=(origen or {}).get("total", 0))
    if _cancelado(id_trabajo):
        return _json(ok=False, cancelado=True, mensaje="Cancelada.")

    if servicio == "tidal":
        ok, texto = _capturar(lambda: _descargar_tidal(id_trabajo, url, carpeta, abortar, origen))
    else:
        ok, texto = _capturar(lambda: _descargar_qobuz(id_trabajo, url))
    texto = _limpiar(texto)

    if _cancelado(id_trabajo):
        descartar(id_trabajo)
        return _json(ok=False, cancelado=True, mensaje="Cancelada.")
    archivos = sorted(_archivos_audio(carpeta))
    if not archivos:
        shutil.rmtree(carpeta, ignore_errors=True)
        _fase(id_trabajo, fase="Error")
        mensaje = texto or "No se descargó ninguna canción."
        if any(p.get("atmos") or p.get("tiene_atmos") for p in (origen or {}).get("pistas") or []):
            mensaje = f"{AVISO_ATMOS}\n\n{mensaje}"
        return _json(ok=False, mensaje=mensaje)

    _fase(id_trabajo, fase="Revisando portadas")
    incrustadas, sin_portada = _asegurar_portadas(carpeta, (origen or {}).get("portada") or "")

    _fase(id_trabajo, fase="Validando calidad")
    validacion = _validar(servicio, url, archivos, origen)
    if incrustadas:
        validacion["detalle"] = (validacion.get("detalle") or "") + f"\nPortada incrustada en {incrustadas} canción(es)."
    if sin_portada:
        validacion["resumen"] = (validacion.get("resumen") or "") + f" · {sin_portada} canción(es) sin portada"
    if _cancelado(id_trabajo):
        descartar(id_trabajo)
        return _json(ok=False, cancelado=True, mensaje="Cancelada.")
    analizar = _carpeta_album(archivos, carpeta)
    ficha = dict(id=id_trabajo, servicio=servicio, url=url, analizar=analizar,
                 titulo=os.path.basename(analizar) if analizar != carpeta else f"{len(archivos)} canciones",
                 archivos=len(archivos), validacion=validacion["estado"], resumen=validacion["resumen"],
                 detalle=validacion["detalle"])
    _guardar_ficha(id_trabajo, ficha)
    _fase(id_trabajo, fase="Listo")
    avisos = texto[-600:] if (_ERROR.search(texto) or not ok) else ""
    return _json(ok=True, avisos=avisos, **ficha)


def validar(id_trabajo):
    try:
        with open(_ficha(id_trabajo), encoding="utf-8") as f:
            ficha = json.load(f)
    except (OSError, ValueError):
        return _json(estado="sin_datos", resumen="No hay datos de origen de esta descarga.", detalle="")
    archivos = sorted(_archivos_audio(_carpeta_trabajo(id_trabajo)))
    v = _validar(ficha.get("servicio", ""), ficha.get("url", ""), archivos)
    ficha.update(validacion=v["estado"], resumen=v["resumen"], detalle=v["detalle"])
    _guardar_ficha(id_trabajo, ficha)
    return _json(**v)


def listar_pendientes(activos=""):
    if not os.path.isdir(RUTA_PENDIENTES):
        return "[]"
    no_tocar = set(filter(None, (activos or "").split(",")))
    lista = []
    for nombre in sorted(os.listdir(RUTA_PENDIENTES)):
        ruta = os.path.join(RUTA_PENDIENTES, nombre)
        if not os.path.isdir(ruta) or nombre.startswith(".") or nombre in no_tocar:
            continue
        archivos = list(_archivos_audio(ruta))
        if not archivos or not os.path.exists(_ficha(nombre)):
            descartar(nombre)
            continue
        try:
            with open(_ficha(nombre), encoding="utf-8") as f:
                lista.append(json.load(f))
        except (OSError, ValueError):
            descartar(nombre)
    return json.dumps(lista, ensure_ascii=False)


def descartar(id_trabajo):
    shutil.rmtree(_carpeta_trabajo(id_trabajo), ignore_errors=True)
    if os.path.exists(_ficha(id_trabajo)):
        os.remove(_ficha(id_trabajo))
    return "Descarga descartada."


def vaciar(activos=""):
    for i in filter(None, (activos or "").split(",")):
        cancelar(i)
    n = 0
    if os.path.isdir(RUTA_PENDIENTES):
        for nombre in os.listdir(RUTA_PENDIENTES):
            ruta = os.path.join(RUTA_PENDIENTES, nombre)
            if os.path.isdir(ruta):
                shutil.rmtree(ruta, ignore_errors=True)
                n += 1
            elif nombre.endswith((".json", ".json.tmp")):
                os.remove(ruta)
    return str(n)


# ---------------------------------------------------------------- Portadas / Importar

_ES_VARIOS = re.compile(r"^(?:various(?: artists)?|varios(?: artistas)?|va)$", re.I)
NOMBRES_PORTADA = ("cover.jpg", "folder.jpg", "front.jpg", "cover.jpeg", "cover.png", "folder.png", "front.png")
MAX_PORTADA = 16_000_000


def _tiene_portada(ruta):
    try:
        from mutagen import File as MFile
        f = MFile(ruta)
        if f is None:
            return True
        if hasattr(f, "pictures"):
            return bool(f.pictures)
        tags = f.tags or {}
        if "covr" in tags:
            return True
        return any(str(k).startswith("APIC") for k in tags.keys())
    except Exception:
        return True


def _imagen_de_carpeta(carpeta):
    for base in (carpeta, os.path.dirname(carpeta)):
        if not os.path.isdir(base):
            continue
        nombres = {n.lower(): n for n in os.listdir(base)}
        for n in NOMBRES_PORTADA:
            if n in nombres and os.path.getsize(os.path.join(base, nombres[n])) > 0:
                return os.path.join(base, nombres[n])
        if not _DISCO.match(os.path.basename(carpeta)):
            break
    return None


def _bajar_imagen(url):
    try:
        import requests
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        return r.content
    except ImportError:
        import urllib.request
        with urllib.request.urlopen(url, timeout=30) as r:
            return r.read()


def _mime(datos):
    return "image/png" if datos[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"


def _incrustar(ruta, datos):
    ext = os.path.splitext(ruta)[1].lower()
    mime = _mime(datos)
    if ext == ".flac":
        from mutagen.flac import FLAC, Picture
        a = FLAC(ruta)
        p = Picture()
        p.type, p.mime, p.data = 3, mime, datos
        a.clear_pictures()
        a.add_picture(p)
        a.save()
    elif ext in (".m4a", ".mp4"):
        from mutagen.mp4 import MP4, MP4Cover
        a = MP4(ruta)
        a["covr"] = [MP4Cover(datos, MP4Cover.FORMAT_PNG if mime == "image/png" else MP4Cover.FORMAT_JPEG)]
        a.save()
    elif ext == ".mp3":
        from mutagen.id3 import ID3, APIC, ID3NoHeaderError
        try:
            a = ID3(ruta)
        except ID3NoHeaderError:
            a = ID3()
        a.delall("APIC")
        a.add(APIC(encoding=3, mime=mime, type=3, desc="", data=datos))
        a.save(ruta, v2_version=3)
    else:
        return False
    return True


def _asegurar_portadas(carpeta, url_portada=""):
    por_carpeta = collections.OrderedDict()
    for a in sorted(_archivos_audio(carpeta)):
        por_carpeta.setdefault(os.path.dirname(a), []).append(a)
    incrustadas = faltan = 0
    bajada = None
    for d, archivos in por_carpeta.items():
        sin = [a for a in archivos if not _tiene_portada(a)]
        if not sin:
            continue
        img = _imagen_de_carpeta(d)
        datos = None
        if img is not None:
            with open(img, "rb") as f:
                datos = f.read()
        elif url_portada:
            if bajada is None:
                bajada = b""
                for u in ([url_portada.replace("_600.", "_org."), url_portada] if "_600." in url_portada else [url_portada]):
                    try:
                        b = _bajar_imagen(u)
                    except Exception:
                        continue
                    if b and len(b) <= MAX_PORTADA:
                        bajada = b
                        break
            datos = bajada or None
            if datos:
                album_dir = os.path.dirname(d) if _DISCO.match(os.path.basename(d)) else d
                try:
                    with open(os.path.join(album_dir, "cover.jpg" if _mime(datos) == "image/jpeg" else "cover.png"), "wb") as f:
                        f.write(datos)
                except OSError:
                    pass
        if not datos or len(datos) > MAX_PORTADA:
            faltan += len(sin)
            continue
        for a in sin:
            try:
                if _incrustar(a, datos):
                    incrustadas += 1
                else:
                    faltan += 1
            except Exception:
                faltan += 1
    return incrustadas, faltan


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


class _MejorQueBiblioteca(Exception):
    pass


def _importar(carpeta, anio_original):
    archivos = sorted(_archivos_audio(carpeta))
    grupos = collections.OrderedDict()
    for a in archivos:
        t = _etiquetas(a)
        d = os.path.dirname(a)
        album_dir = os.path.dirname(d) if _DISCO.match(os.path.basename(d)) else d
        grupos.setdefault((album_dir, _quitar_disco(t.get("album", "")).lower()), []).append((a, t))

    os.makedirs(RUTA_BIBLIOTECA, exist_ok=True)
    movidos, informe, carpetas = [], [], []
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

        def _destino(a):
            sub = os.path.basename(os.path.dirname(a))
            return os.path.join(ruta_album, sub) if varias and _DISCO.match(sub) else ruta_album

        peores = []
        for a, _ in g:
            actual = os.path.join(_destino(a), os.path.basename(a))
            if os.path.exists(actual):
                if _es_atmos(a) != _es_atmos(actual):
                    peores.append("la Biblioteca tiene estéreo y esta es Dolby Atmos" if _es_atmos(a)
                                  else "la Biblioteca ya tiene Dolby Atmos y esta es estéreo")
                    continue
                if not _es_atmos(a):
                    (b0, h0), (b1, h1) = _medir(actual), _medir(a)
                    if b0 and b1 and b1 >= b0 and h1 >= h0 and (b1, h1) != (b0, h0):
                        peores.append(f"{_formato(b0, h0)} y esta es {_formato(b1, h1)}")
        if peores:
            raise _MejorQueBiblioteca(f"No se importó: en la Biblioteca ya hay {len(peores)} canción(es) de este álbum con calidad "
                                      f"distinta o inferior ({peores[0]}). Para reemplazarlas, borra las antiguas de "
                                      f"«{os.path.relpath(ruta_album, RUTA_BIBLIOTECA)}» y pulsa Importar.")

        n = existian = 0
        for a, _ in g:
            destino_dir = _destino(a)
            os.makedirs(destino_dir, exist_ok=True)
            lrc = os.path.splitext(a)[0] + ".lrc"
            for origen in [a] + ([lrc] if os.path.exists(lrc) else []):
                destino = os.path.join(destino_dir, os.path.basename(origen))
                if os.path.exists(destino):
                    existian += origen == a
                    continue
                shutil.move(origen, destino)
                if origen == a:
                    movidos.append(destino)
                    n += 1
        img = _imagen_de_carpeta(os.path.dirname(g[0][0]))
        if img is not None and n:
            destino = os.path.join(ruta_album, os.path.basename(img).lower())
            if not os.path.exists(destino) and _imagen_de_carpeta(ruta_album) is None:
                try:
                    shutil.move(img, destino)
                except OSError:
                    pass
        carpetas.append(ruta_album)
        rel = os.path.relpath(ruta_album, RUTA_BIBLIOTECA)
        informe.append(f"✓ {rel}: {n} canción(es)" + (f", {existian} ya estaban y se conservaron" if existian else "") + nota)
    return movidos, informe, carpetas


def importar(id_trabajo, anio_original=True):
    carpeta = _carpeta_trabajo(id_trabajo)
    if not os.path.isdir(carpeta):
        return _json(ok=False, informe="La descarga ya no está en DescargasHiFi.", movidos=[], carpetas=[])
    try:
        movidos, informe, carpetas = _importar(carpeta, bool(anio_original))
    except _MejorQueBiblioteca as e:
        return _json(ok=False, informe=str(e), movidos=[], carpetas=[])
    except Exception as e:
        return _json(ok=False, informe=f"No se pudo terminar de importar: {e}", movidos=[], carpetas=[])
    descartar(id_trabajo)
    return _json(ok=True, informe="\n".join(informe), movidos=movidos, carpetas=carpetas)
