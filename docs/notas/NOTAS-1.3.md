# Descargador HiFi 1.3 (24 dic 2026): ediciones Dolby Atmos de TIDAL

Base: la 1.2. versionCode 4: se instala encima, sin perder las sesiones.

## El problema
Den reportó que los álbumes Dolby Atmos de TIDAL llegan en FLAC de baja calidad, no en Atmos (ejemplo: https://tidal.com/album/532465744).

## Causa probable
- La app pide estéreo sin pérdida y nunca Atmos. Una edición solo Atmos llega entonces en una mezcla estéreo reducida.
- El origen se consulta de la misma forma, así que la validación podía decir «idéntica a la calidad de origen» e importarla sola.

Se vio en el código, con respuestas de TIDAL simuladas; falta confirmarlo con la cuenta real.

## Qué cambia (`motor.py`)
- Si una pista existe solo en Atmos y llega en estéreo (FLAC o AAC), la descarga queda en «Para revisar» y no se importa sola. El aviso recomienda la edición estéreo del álbum.
- Si TIDAL rechaza una pista, la tarjeta muestra el código y el mensaje de TIDAL, sin la URL (lleva el identificador de la sesión). Antes solo decía «Finished list…».

## Qué no cambia
- **La app sigue sin descargar Atmos.**

## Probado
- `python tools/prueba_atmos.py` y `python tools/prueba_portadas.py`, sin red.

## No probado
- En el teléfono, con un álbum Atmos real de TIDAL.
