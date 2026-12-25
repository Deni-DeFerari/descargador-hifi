#!/usr/bin/env python3
"""Prueba en el PC (con ffmpeg y mutagen), sin red ni cuenta, de lo que protege la música y la sesión en motor.py.

Uso:  python tools/prueba_motor.py"""
import json, os, shutil, subprocess, sys, tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.environ.get("MOTOR") or os.path.join(AQUI, "..", "app", "src", "main", "python"))
import motor  # noqa: E402
from mutagen.flac import FLAC  # noqa: E402

URL = "https://tidal.com/album/1"


def flac(ruta, bits, hz, n=1):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"sine=duration=0.3:sample_rate={hz}", "-ac", "2",
                    "-sample_fmt", "s16" if bits == 16 else "s32", "-c:a", "flac", ruta], check=True)
    a = FLAC(ruta)
    a.update(tracknumber=str(n), title=f"P{n}", album="Disco", artist="Artista", albumartist="Artista", date="2020")
    a.save()
    return ruta


def eac3(ruta, n=1):
    """Crea un E-AC-3 (Dolby Atmos). Si el ffmpeg del PC no lo mete en MP4, cae a .eac3 crudo."""
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    base = ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=duration=0.3:sample_rate=48000",
            "-ac", "2", "-c:a", "eac3", "-b:a", "256k"]
    try:
        subprocess.run(base + [ruta], check=True)
    except subprocess.CalledProcessError:
        ruta = os.path.splitext(ruta)[0] + ".eac3"
        subprocess.run(base + ["-f", "eac3", ruta], check=True)
        return ruta
    from mutagen.mp4 import MP4
    a = MP4(ruta)
    a["trkn"] = [(n, 0)]
    a["\xa9nam"] = [f"P{n}"]
    a["\xa9alb"] = ["Disco"]
    a["\xa9ART"] = ["Artista"]
    a["aART"] = ["Artista"]
    a["\xa9day"] = ["2020"]
    a.save()
    return ruta


def preparar(raiz):
    motor.RUTA_MUSICA = os.path.join(raiz, "DescargasHiFi")
    motor.RUTA_PENDIENTES = os.path.join(motor.RUTA_MUSICA, "pendientes")
    motor.RUTA_BIBLIOTECA = os.path.join(raiz, "Biblioteca")
    motor._preparar_pendientes()


def pendiente(i, bits, hz):
    a = flac(os.path.join(motor._carpeta_trabajo(i), "Artista", "Disco", "01. P1.flac"), bits, hz)
    with open(motor._ficha(i), "w", encoding="utf-8") as f:
        json.dump(dict(id=i, url=URL, servicio="tidal"), f)
    return a


def sin_validar(raiz):
    a = pendiente("a", 24, 96000)
    v = motor._validar("tidal", URL, [a], dict(error="sin red", pistas=[dict(disco=1, pista=1, titulo="P1", bits=24, hz=96000)]))
    assert v["estado"] == "sin_comparar", v
    assert motor._validar("qobuz", URL, [a], None)["estado"] in ("sin_datos", "sin_comparar")


def mejor_que_la_biblioteca(raiz):
    viejo = flac(os.path.join(motor.RUTA_BIBLIOTECA, "Artista", "2020 - Disco", "01. P1.flac"), 16, 44100)
    nuevo = pendiente("b", 24, 96000)
    r = json.loads(motor.importar("b"))
    assert os.path.exists(nuevo), f"se borró la descarga 24/96 y quedó la 16/44.1: {r['informe']}"
    assert not r["ok"] and "24/96" in r["informe"] and motor._medir(viejo) == (16, 44100), r
    pendiente("c", 16, 44100)                          # misma calidad: se conserva la de la Biblioteca, como siempre
    assert json.loads(motor.importar("c"))["ok"] and not os.path.exists(motor._carpeta_trabajo("c"))
    os.remove(viejo)
    assert json.loads(motor.importar("b"))["ok"] and motor._medir(viejo) == (24, 96000)


def sin_datos_de_sesion(raiz):
    def falla(*a, **k): raise RuntimeError("401 Client Error for url: https://api.tidal.com/v1/albums/1?sessionId=SECRETO&countryCode=CL")
    real, motor._origen_tidal = motor._origen_tidal, falla
    try: e = motor._origen("tidal", URL)["error"]
    finally: motor._origen_tidal = real
    assert "SECRETO" not in e and "401" in e, e
    assert "SECRETO" not in motor._limpiar("RuntimeError: 401 for url: https://x.com/a?user_auth_token=SECRETO")


def corte_al_guardar(raiz):
    a = pendiente("d", 16, 44100)
    real = motor.json.dump
    def corta(o, f, **k): f.write('{"id": "d", '); f.flush(); raise KeyboardInterrupt      # Android mata la app a mitad
    motor.json.dump = corta
    motor._origen = lambda *x, **k: dict(total=1, pistas=[dict(disco=1, pista=1, titulo="P1", bits=16, hz=44100)])
    try: motor.validar("d")
    except KeyboardInterrupt: pass
    finally: motor.json.dump = real
    motor.listar_pendientes()                          # lo que hace la app al volver a abrirse
    assert os.path.exists(a), "al reabrir la app se borró el álbum descargado"


def cancelar_al_validar(raiz):
    motor._tidal_conectado = lambda: (True, "")
    motor._origen = lambda *x, **k: dict(total=1, pistas=[dict(disco=1, pista=1, titulo="P1", bits=16, hz=44100)])
    motor._descargar_tidal = lambda u, c, ab: flac(os.path.join(c, "Artista", "Disco", "01. P1.flac"), 16, 44100) and True
    real = motor._validar
    def valida(*x): r = real(*x); motor.cancelar("e"); return r
    motor._validar = valida
    try: r = json.loads(motor.descargar("e", URL))
    finally: motor._validar = real
    assert not r["ok"] and not os.path.exists(motor._ficha("e")), "quedó la ficha de una descarga cancelada"


def atmos_activo(raiz):
    origen = dict(total=1, pistas=[dict(disco=1, pista=1, titulo="P1", bits=24, hz=96000, atmos=True)])
    a = eac3(os.path.join(motor._carpeta_trabajo("f"), "Artista", "Disco", "01. P1.m4a"))
    assert motor._es_atmos(a), "no se detectó E-AC-3/AC-4 como Atmos"
    assert motor._validar("tidal", URL, [a], origen)["estado"] == "igual"
    b = flac(os.path.join(motor._carpeta_trabajo("g"), "Artista", "Disco", "01. P1.flac"), 24, 96000)
    v = motor._validar("tidal", URL, [b], origen)
    assert v["estado"] == "sin_comparar", v


def main():
    fallas = 0
    for f in (sin_validar, mejor_que_la_biblioteca, sin_datos_de_sesion, corte_al_guardar, cancelar_al_validar, atmos_activo):
        raiz, origen = tempfile.mkdtemp(prefix="motor_"), motor._origen
        try:
            preparar(raiz); f(raiz); print("OK   ", f.__name__)
        except AssertionError as e:
            fallas += 1; print("FALLA", f.__name__, "->", str(e)[:200])
        finally:
            motor._origen = origen; shutil.rmtree(raiz, ignore_errors=True)
    sys.exit(1 if fallas else 0)


if __name__ == "__main__":
    main()
