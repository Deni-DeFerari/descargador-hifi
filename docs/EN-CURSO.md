# En curso

Última actualización: 26-12-2026. Versión en `main`: **1.4** (versionCode 9). En el teléfono de Den, lo último confirmado es la **1.3**.

## `main` volvió a la 1.4 estable (26-12-2026, a pedido de Den)
- Es el código de la rama `estable-1.4` (053476c). Solo cambia `versionCode` a 9, para que se instale encima de las 1.4-atmos (6 a 8).
- Los cambios de Atmos del 25-12 (tiddl, tidal-wave, msgpack) salieron de `main`; siguen en el historial, hasta el commit 8964152.
- En las 1.4-atmos el login de TIDAL era otro: puede que haya que volver a iniciar sesión en TIDAL. No desinstales la app.

## En curso: probar la 1.4 en el teléfono
- **Hecho:** compilada en la sesión web de Claude, que le envió la APK a Den en el chat. SHA-256: `774756d5d611deee2015722f0173121ae12112b117dda5ddbe69d1691ffea607`. Notas en `docs/notas/NOTAS-1.4.md`.
- **Le toca a Den:** instalarla encima de la 1.3 y revisar que el encabezado se vea completo, que un álbum normal se descargue e importe solo, y que https://tidal.com/album/532465744 quede en «Para revisar» con el aviso en ámbar.
- **Falta en GitHub:** la etiqueta y el release v1.4, con la APK. Créalos en el navegador sobre el commit «Descargador HiFi 1.4» (la sesión web no puede por la API, error 403, y el navegador del PC no estaba disponible).
- **Después:** pasar lo probado a «Probado» en las notas y en el release.

## Pendientes
- La rama `dolby-atmos` la pidió Den el 24-12-2026 como copia de `main` en la 1.3, para sus propios experimentos. No tiene la 1.4. No se integra a `main` sin preguntarle.
- Para compilar en el PC Denchino falta el JDK 17 (`winget install EclipseAdoptium.Temurin.17.JDK`): estaba en `C:\CastHiFi`, que ya no existe.
