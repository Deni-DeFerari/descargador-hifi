#!/usr/bin/env python3
"""Prueba en el PC (Linux o Windows, con ffmpeg y mutagen) de la validación de calidad: álbumes Dolby Atmos de TIDAL y
pistas sin calidad informada.

Uso:  python tools/prueba_atmos.py
Sin red y sin cuenta: el origen de TIDAL se simula."""
import os, shutil, subprocess, sys, tempfile
from types import SimpleNamespace

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "app", "src", "main", "python"))
import motor  # noqa: E402
from mutagen.flac import FLAC  # noqa: E402
from mutagen.mp4 import MP4  # noqa: E402


def audio(ruta, codec, n, hz=44100, canales=2):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=440:duration=1:sample_rate={hz}",
                    "-ac", str(canales), "-c:a", codec, *(["-f", "mp4"] if codec != "flac" else []), ruta], check=True)
    if codec == "flac":
        a = FLAC(ruta); a["tracknumber"], a["title"] = str(n), f"Pista {n}"
    else:
        a = MP4(ruta); a["trkn"], a["\xa9nam"] = [(n, 2)], f"Pista {n}"
    a.save()
    return ruta


def origen(atmos, bits=16, hz=44100, n=2):
    return dict(total=n, pistas=[dict(disco=1, pista=i + 1, titulo=f"Pista {i + 1}", bits=bits, hz=hz, atmos=atmos) for i in range(n)])


def main():
    raiz = tempfile.mkdtemp(prefix="atmos_")
    try:
        r = lambda n: os.path.join(raiz, n)  # noqa: E731
        aac = [audio(r(f"a{n}.m4a"), "aac", n) for n in (1, 2)]
        eac3 = [audio(r(f"e{n}.m4a"), "eac3", n, 48000, 6) for n in (1, 2)]
        flac = [audio(r(f"f{n}.flac"), "flac", n) for n in (1, 2)]

        # 1. Edición Atmos que llega en AAC: antes decía «idénticas a la calidad de origen» y se importaba sola
        v = motor._validar("tidal", "u", aac, origen(True))
        assert v["estado"] == "menor" and "2 de 2" in v["resumen"] and "Atmos" in v["resumen"], v
        # 1b. también si la segunda consulta del origen falla
        motor._origen = lambda *a, **k: dict(error="sin red")
        assert motor._validar("tidal", "u", aac, origen(True, bits=0))["estado"] == "menor"
        # 1c. y en FLAC, que es el caso de Den (24-12-2026)
        v = motor._validar("tidal", "u", flac, origen(True))
        assert v["estado"] == "sin_comparar" and "16/44.1" in v["resumen"] and "✖" not in v["resumen"], v
        # 1d. si además faltan pistas, eso es lo que importa
        v = motor._validar("tidal", "u", flac[:1], origen(True))
        assert v["estado"] == "menor" and "Faltan 1 de 2" in v["resumen"], v
        # 1e. un álbum que existe en estéreo Y en Atmos se valida como cualquier otro
        mixta = lambda n: SimpleNamespace(volume_num=1, track_num=n, name=f"Pista {n}", audio_modes=["STEREO", "DOLBY_ATMOS"],  # noqa: E731
                                          get_stream=lambda: SimpleNamespace(bit_depth=16, sample_rate=44100, audio_quality="LOSSLESS"))
        motor._pistas_tidal = lambda url: ([mixta(1), mixta(2)], {})
        v = motor._validar("tidal", "u", flac, motor._origen_tidal("u", True))
        assert v["estado"] == "igual", v
        # 2. Lo que no cambia: estéreo de una pista que no es Atmos y audio Atmos real
        assert motor._validar("tidal", "u", aac, origen(False))["estado"] == "igual"
        assert motor._validar("tidal", "u", eac3, origen(True, 16, 48000))["estado"] == "igual"
        assert motor._validar("tidal", "u", flac, origen(False))["estado"] == "igual"

        # 2b. Si el servicio no informa la calidad de ninguna pista, no se da por idéntica
        t = lambda: SimpleNamespace(volume_num=1, track_num=1, name="Pista 1", audio_modes=["STEREO"], get_stream=falla)  # noqa: E731
        def falla():
            e = RuntimeError("429 for url: https://api.tidal.com/?sessionId=SECRETO")
            e.response = SimpleNamespace(status_code=429, json=lambda: {})
            raise e
        motor._pistas_tidal = lambda url: ([t()], {})
        real = motor._origen_tidal("u", True)
        assert real["fallo"] == "TIDAL respondió 429", real
        motor._origen = lambda *a, **k: real
        v = motor._validar("tidal", "u", flac[:1], origen(False, bits=0, n=1))
        assert v["estado"] == "sin_comparar" and "429" in v["resumen"] and "✔" not in v["resumen"] and "SECRETO" not in v["resumen"], v
        v = motor._validar("qobuz", "u", flac, origen(False, bits=0))
        assert v["estado"] == "sin_comparar" and "Qobuz no informó" in v["resumen"], v
        ajeno = origen(False); [p.update(pista=p["pista"] + 50, titulo="Otra") for p in ajeno["pistas"]]
        assert "no calzan" in motor._validar("qobuz", "u", flac, ajeno)["resumen"]
        v = motor._validar("qobuz", "u", flac[:1], origen(False, bits=0))     # además falta una pista
        assert v["estado"] == "menor" and "no se pudieron comparar" in v["resumen"], v
        # con una pista comparada sigue siendo «igual» y dice cuántas quedaron sin referencia
        parcial = origen(False); parcial["pistas"][1]["bits"] = 0
        v = motor._validar("qobuz", "u", flac, parcial)
        assert v["estado"] == "igual" and "1 sin referencia" in v["resumen"], v

        # 3. Solo cuenta como Atmos la pista que no tiene estéreo
        for modos, esperado in ((["DOLBY_ATMOS"], True), (["STEREO"], False), (["STEREO", "DOLBY_ATMOS"], False), (None, False)):
            assert motor._solo_atmos(SimpleNamespace(audio_modes=modos)) is esperado, modos

        # 4. Los errores de las pistas llegan con su causa y sin la URL
        reg = motor._RegistroTidal()
        try:
            e = RuntimeError("401 Client Error for url: https://api.tidal.com/?sessionId=SECRETO")
            e.response = SimpleNamespace(status_code=401, json=lambda: dict(subStatus=4005, userMessage="Asset is not ready"))
            raise e
        except RuntimeError:
            reg.exception("Skipping 'X'.")
        assert reg.lineas == ["✗ Skipping 'X'. TIDAL respondió 401/4005: Asset is not ready"], reg.lineas
        print("OK: solo Atmos que llega en estéreo queda para revisar (AAC como menor, FLAC como aviso), los álbumes mixtos se validan normal, el Atmos real y el estéreo no cambian, sin calidad informada no se da por idéntica, y los errores llegan con su causa")
    finally:
        shutil.rmtree(raiz, ignore_errors=True)


if __name__ == "__main__":
    main()
