# En curso

Última actualización: 24-12-2026. Versión: **1.2** (versionCode 3), etiqueta y release v1.2. Es la instalada en el teléfono de Den desde el 08-12-2026.

## En curso: álbumes Dolby Atmos de TIDAL (rama `fix/tidal-atmos`)
- **Problema (Den, 24-12-2026):** llegan en FLAC de baja calidad, no en Atmos. Ejemplo: https://tidal.com/album/532465744
- **Causa probable:** la app pide estéreo y nunca Atmos, y una edición solo Atmos se entrega en una mezcla estéreo reducida. Se vio en el código; falta confirmarlo con la cuenta real.
- **Hecho en la rama:** detecta las pistas solo Atmos que llegan en estéreo (FLAC o AAC), las deja en «Para revisar» y recomienda la edición estéreo. Además, los errores de TIDAL muestran su causa. No descarga Atmos.
- **Probado:** `tools/prueba_atmos.py` y `tools/prueba_portadas.py`, sin red. **No probado:** compilar la APK, el teléfono ni TIDAL real.
- **Falta:** que Den decida si sale como 1.3; después, integrar la rama, subir la versión, compilar y probar con ese álbum.

## Hecho el 24-12-2026
- README, CONTEXTO, CLAUDE.md y notas al día con la 1.2.
- Releases v1.0, v1.1 y v1.2 publicados con sus notas.

## Pendiente
- Adjuntar las APK a los releases v1.1 y v1.2: `salida/DescargadorHiFi-1.1.apk` y `-1.2.apk` del PC. Se comprobó que versión, firma y `motor.py` coinciden con su etiqueta. De la 1.0 no hay APK en `salida/`.
- La sesión web de Claude no puede crear releases por la API (error 403): se hicieron en el navegador.
