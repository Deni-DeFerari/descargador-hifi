# En curso

Última actualización: 24-12-2026. Versión en `main`: **1.3** (versionCode 4). En el teléfono de Den sigue la **1.2**.

## En curso: probar la 1.3 en el teléfono
- **Hecho:** compilada el 24-12-2026 en la sesión web de Claude, que le envió la APK a Den en el chat. SHA-256: `78f8e7aa3696062dba7acf9ca4ba165f7e57e0e35b55ce1ea8343c11870e0d95`. Tiene la misma firma que la 1.2: se instala encima.
- **Le toca a Den:** instalarla sin desinstalar la 1.2 y descargar, con Wi-Fi, https://tidal.com/album/532465744. Debería quedar en «Para revisar» con el aviso de edición Atmos, sin importarse sola. Si no aparece el aviso, anotar qué dice la tarjeta: la causa (edición solo Atmos) se dedujo del código y no está confirmada con la cuenta real.
- **Después:** pasar lo probado a «Probado» en `docs/notas/NOTAS-1.3.md` y en el release.

## Pendientes
- Adjuntar `DescargadorHiFi-1.3.apk` (la del chat) al release v1.3, ya publicado. La 1.1 y la 1.2 ya tienen su APK (huellas comprobadas); de la 1.0 no hay.
- Para compilar en el PC Denchino falta el JDK 17 (`winget install EclipseAdoptium.Temurin.17.JDK`): estaba en `C:\CastHiFi`, que ya no existe. `compilar.py` ahora revisa la versión de Java.
- La sesión web de Claude no puede crear releases ni subir etiquetas (error 403): se hacen en el navegador, donde no puede elegir archivos del PC. Sí puede compilar, con el Android SDK (Den aceptó la licencia el 24-12-2026).
