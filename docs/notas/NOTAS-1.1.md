# Descargador HiFi 1.1 (5 dic 2026)

## Portadas (pedido del 30 nov: «las descargas de Qobuz no traían portada»)
Causas encontradas al leer `qobuz-cli` 0.0.2:
- Solo incrusta la portada si alcanzó a bajar `cover.jpg`. Si esa descarga falla, lo anota a nivel de depuración (no se ve) y sigue sin portada.
- Al importar se movía solo el audio (y la letra). El `cover.jpg` se borraba junto con la carpeta pendiente.

Arreglo (`motor.py`):
- Después de descargar (TIDAL y Qobuz), se revisa cada canción. A la que no trae imagen se le incrusta la portada (FLAC, M4A y MP3):
  - la de la carpeta (`cover.jpg`, `folder.jpg`, `front.jpg`…), también si la canción está en «Disc N»;
  - si no hay, la del álbum en Qobuz (primero en resolución original; si pasa de 16 MB, la de 600 px), que además queda como `cover.jpg`.
- Si una canción queda sin portada, el resumen lo dice: «N canción(es) sin portada».
- Al importar, la imagen del álbum se mueve junto al audio (si en la Biblioteca no había una).
- Nueva fase en la barra: «Revisando portadas».

## Probado
- `python tools/prueba_portadas.py` (en Linux, con ffmpeg y mutagen): Qobuz de dos discos sin `cover.jpg` (se baja una vez, en resolución original, y se incrusta en las 4 pistas), carpeta con `cover.jpg`, aviso cuando no hay imagen, e importación con la imagen.

- Compilada en el PC e instalada encima en el teléfono el 05-12-2026.
- En el teléfono, las portadas de Qobuz y TIDAL llegan bien (lo confirmó Den el 08-12-2026).

## Problema conocido
- TIDAL podía decir «No hay sesión en TIDAL» después de un login correcto. Se corrigió en la 1.2.
