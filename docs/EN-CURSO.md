# En curso

Última actualización: 25-12-2026. Versión en `main`: **1.4** (versionCode 5). En el teléfono de Den, lo último confirmado es la **1.3**.

## En curso: probar la 1.4 en el teléfono
- **Hecho:** compilada en la sesión web de Claude, que le envió la APK a Den en el chat. SHA-256: `774756d5d611deee2015722f0173121ae12112b117dda5ddbe69d1691ffea607`. Notas en `docs/notas/NOTAS-1.4.md`.
- **Le toca a Den:** instalarla encima de la 1.3 y revisar que el encabezado se vea completo, que un álbum normal se descargue e importe solo, y que https://tidal.com/album/532465744 quede en «Para revisar» con el aviso en ámbar.
- **Falta en GitHub:** la etiqueta y el release v1.4, con la APK. Créalos en el navegador sobre el commit «Descargador HiFi 1.4» (la sesión web no puede por la API, error 403, y el navegador del PC no estaba disponible).
- **Después:** pasar lo probado a «Probado» en las notas y en el release.

## En curso: 1.4-atmos en `main` (versionCode 6)
- **Hecho (25-12-2026):** la compilación en GitHub fallaba porque `tidal-wave` pide `msgpack`, que solo se publica con código en C. Se agregó `app/libs/msgpack-1.2.4-py3-none-any.whl`, generado del código oficial de PyPI con `MSGPACK_PUREPYTHON=1 pip wheel` (Python puro), y se instala antes de `tidal-wave`.
- **Probado:** las pruebas propias de msgpack con ese wheel (157 pasan). **No probado:** la app en el teléfono.
- **Falta:** con las versiones que instala el build, `tidal_wave.main` no importa en el PC (`dataclass_wizard` 1.0.0 no tiene `Pattern`) y `motor.py` busca `app` en `tiddl.cli`, que en tiddl 2.8.0 se llama `cli`. Los dos intentos fallan y `motor.py` sigue con el siguiente.

## Pendientes
- GitHub compila `main` desde el 25-12-2026 (`.github/workflows/compilar.yml`).
- La rama `dolby-atmos` la pidió Den el 24-12-2026 como copia de `main`, para sus propios experimentos. El 25-12-2026 recibió la 1.4 (PR #1). No se integra a `main` sin preguntarle.
- Para compilar en el PC Denchino falta el JDK 17 (`winget install EclipseAdoptium.Temurin.17.JDK`): estaba en `C:\CastHiFi`, que ya no existe.
