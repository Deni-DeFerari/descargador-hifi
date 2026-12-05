#!/usr/bin/env python3
"""Prueba en el PC (Linux o Windows, con ffmpeg y mutagen) de las portadas del Descargador (1.1).

Uso:  python tools/prueba_portadas.py
No toca el teléfono ni descarga nada: la «bajada» de la portada se simula."""
import os, shutil, subprocess, sys, tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "app", "src", "main", "python"))
import motor  # noqa: E402
from mutagen.flac import FLAC  # noqa: E402

JPEG = bytes.fromhex("ffd8ffe000104a46494600010100000100010000ffd9")   # una imagen mínima


def flac(ruta, album="Álbum de prueba", artista="Artista", n=1):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                    "-c:a", "flac", ruta], check=True)
    a = FLAC(ruta)
    a["album"], a["albumartist"], a["artist"], a["date"], a["tracknumber"] = album, artista, artista, "1999", str(n)
    a.save()


def main():
    raiz = tempfile.mkdtemp(prefix="portadas_")
    try:
        # 1. Como Qobuz con dos discos y sin cover.jpg: la portada se baja una vez y se incrusta en todo
        trabajo = os.path.join(raiz, "pendientes", "t1")
        album = os.path.join(trabajo, "Artista", "Álbum de prueba (1999)")
        for d in (1, 2):
            for k in (1, 2):
                flac(os.path.join(album, f"Disc {d}", f"{k:02d}. Pista.flac"), n=k)
        pedidas = []
        motor._bajar_imagen = lambda u: (pedidas.append(u), JPEG)[1]
        inc, faltan = motor._asegurar_portadas(trabajo, "https://static.qobuz.com/images/covers/x_600.jpg")
        assert (inc, faltan) == (4, 0), (inc, faltan)
        assert pedidas == ["https://static.qobuz.com/images/covers/x_org.jpg"], pedidas
        assert os.path.isfile(os.path.join(album, "cover.jpg"))
        for d in (1, 2):
            assert FLAC(os.path.join(album, f"Disc {d}", "01. Pista.flac")).pictures[0].data == JPEG
        # una segunda pasada no cambia nada
        assert motor._asegurar_portadas(trabajo, "x") == (0, 0)

        # 2. Con cover.jpg en la carpeta (como deja tidaler o qobuz-cli cuando sí la bajó) y sin enlace
        t2 = os.path.join(raiz, "pendientes", "t2")
        al2 = os.path.join(t2, "Otro", "Disco")
        flac(os.path.join(al2, "01. A.flac"), album="Disco", artista="Otro")
        with open(os.path.join(al2, "cover.jpg"), "wb") as f:
            f.write(JPEG)
        assert motor._asegurar_portadas(t2, "") == (1, 0)

        # 3. Sin imagen ni enlace: se avisa, no se inventa nada
        t3 = os.path.join(raiz, "pendientes", "t3")
        flac(os.path.join(t3, "X", "Y", "01. B.flac"), album="Y", artista="X")
        assert motor._asegurar_portadas(t3, "") == (0, 1)

        # 4. Importar lleva la imagen junto al audio
        motor.RUTA_BIBLIOTECA = os.path.join(raiz, "Biblioteca")
        movidos, informe, carpetas = motor._importar(trabajo, True)
        assert len(movidos) == 4, movidos
        assert os.path.isfile(os.path.join(carpetas[0], "cover.jpg")), os.listdir(carpetas[0])
        print("OK: portadas incrustadas (Qobuz sin cover.jpg, carpeta con cover.jpg), aviso sin portada e importación con la imagen")
    finally:
        shutil.rmtree(raiz, ignore_errors=True)


if __name__ == "__main__":
    main()
