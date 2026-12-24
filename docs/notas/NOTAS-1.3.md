# Descargador HiFi 1.3 (24 dic 2026): ediciones Dolby Atmos y validación sin datos

Base: la 1.2. versionCode 4: se instala encima, sin perder las sesiones.

## El problema
Den reportó que los álbumes Dolby Atmos de TIDAL llegan en FLAC de baja calidad, no en Atmos (ejemplo: https://tidal.com/album/532465744).

## Causa
- La app pide estéreo sin pérdida y nunca Atmos. Una edición solo Atmos llega entonces en estéreo. No es de baja calidad: el álbum de ejemplo llegó en FLAC de 24/48, sin pérdida.
- El origen se consulta de la misma forma, así que la validación podía decir «idéntica a la calidad de origen» e importarla sola.

Se vio en el código y se confirmó en el teléfono, con la cuenta real (24-12-2026).

## Qué cambia (`motor.py`)
- Si una pista existe solo en Atmos y llega en estéreo (FLAC o AAC), la descarga queda en «Para revisar» y no se importa sola. El aviso recomienda la edición estéreo del álbum.
- Si TIDAL rechaza una pista, la tarjeta muestra el código y el mensaje de TIDAL, sin la URL (lleva el identificador de la sesión). Antes solo decía «Finished list…».

## Validación sin datos (`motor.py` y `Cola.kt`)
- **Antes:** si TIDAL o Qobuz no informaban la calidad de ninguna pista, la app decía «✔ 0 pista(s) idénticas… N sin referencia» y la importaba sola.
- **Ahora:** dice «⚠ No se pudo comparar ninguna…», con la causa, y la deja en «Para revisar». Ahí se puede validar de nuevo o importar a mano. «Importar todo» sí la incluye.

## Qué no cambia
- Si se comparó al menos una pista y coincide, se importa como siempre, y el resumen dice cuántas quedaron sin referencia.
- **La app sigue sin descargar Atmos.**

## Probado
- En el teléfono de Den (24-12-2026): instalada, y el álbum de ejemplo quedó en «Para revisar» con el aviso (20 de 20 pistas en FLAC estéreo de 24/48).
- `python tools/prueba_atmos.py` y `python tools/prueba_portadas.py`, sin red.
- La APK compila (24-12-2026, en la sesión web de Claude). Misma firma, permisos y librerías nativas que la 1.2, y su `motor.py` es el de `main`.

## No probado
- Una descarga sin calidad informada, en el teléfono.

## Problema conocido
- El encabezado queda debajo de la barra de estado del teléfono.
