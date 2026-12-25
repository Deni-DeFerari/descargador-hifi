# Descargador HiFi 1.4 (24 dic 2026): protege la música y la sesión

Base: la 1.3. versionCode 5: se instala encima, sin perder las sesiones.

## Correcciones (`motor.py`)
Las cinco fallas venían de antes y se reprodujeron con `tools/prueba_motor.py`.
1. **Se borraba la descarga mejor.** Si la Biblioteca tenía el álbum en 16/44.1 y se bajaba en 24/96, quedaba el antiguo y se borraba el nuevo. Ahora no importa ni borra nada: avisa y decide Den.
2. **Un cierre a destiempo borraba el álbum.** Si Android cerraba la app mientras guardaba la ficha, quedaba ilegible y al reabrir se borraba la descarga. Ahora se escribe aparte y se reemplaza de una vez.
3. **Se importaba sin validar.** Si fallaba la consulta a TIDAL o Qobuz, el álbum se importaba igual. Ahora queda en «Para revisar», con la causa.
4. **Datos de la sesión a la vista.** Algunos errores mostraban la dirección completa, con el identificador de sesión, y podía quedar en la ficha. Ahora se quita.
5. **Restos al cancelar** durante la validación: ya no queda una ficha suelta.

## Ediciones solo Atmos de TIDAL
- Si llegan en FLAC, el aviso sale en ámbar, con la calidad real, y «Importar todo» las incluye. Si llegan en AAC, sigue en rojo.
- La app sigue sin descargar Atmos.

## Pantalla (`MainActivity.kt`)
- El encabezado ya no queda debajo de la barra de estado. El margen también considera la barra de navegación y el teclado.

## Probado
- `prueba_motor.py` (con la 1.3 fallaban sus cinco casos), `prueba_atmos.py` y `prueba_portadas.py`, sin red.
- La APK compila. Misma firma, permisos, librerías y paquetes que la 1.3, y su `motor.py` es el de `main`.

## No probado
- Nada en el teléfono: instalación, encabezado, aviso Atmos y descargas reales de TIDAL y Qobuz.
