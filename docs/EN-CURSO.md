# En curso

Última actualización: 24-12-2026. Versión en `main`: **1.3** (versionCode 4). En el teléfono de Den sigue la **1.2**.

## En curso: compilar y probar la 1.3 (ediciones Dolby Atmos y validación sin datos)
- **Hecho:** código integrado en `main`; notas en `docs/notas/NOTAS-1.3.md`. Pasan `tools/prueba_atmos.py` y `tools/prueba_portadas.py`, sin red.
- **También en la 1.3:** si no se pudo comparar ninguna pista, ya no dice «✔ 0 idénticas» ni se importa sola (`_validar` y `Cola.kt`). El cambio de `Cola.kt` no se ha compilado.
- **Le toca a Den:** en `C:\Proyectos\descargador-hifi`, `git pull` y `python tools/compilar.py` (compila e instala encima). Decidió compilarla en su PC.
- **Primer intento (24-12-2026, PC Denchino):** falló porque compilaba con Java 8; no fue el código. El JDK 17 estaba en `C:\CastHiFi`, que ya no existe. Hay que instalarlo (`winget install EclipseAdoptium.Temurin.17.JDK`); `compilar.py` ahora revisa la versión de Java.
- **Falta probar en el teléfono,** con Wi-Fi: https://tidal.com/album/532465744. Debería quedar en «Para revisar» con el aviso de edición Atmos, sin importarse sola. Si no aparece el aviso, anotar qué dice la tarjeta: la causa (edición solo Atmos) se dedujo del código y no está confirmada con la cuenta real.
- **Falta en GitHub:** la etiqueta y el release v1.3, cuando la APK compile. La sesión web no pudo subir la etiqueta: créala junto con el release, sobre el commit de `main` con que se compiló la APK.

## Pendientes
- Adjuntar las APK de `salida/` a los releases v1.1 y v1.2 (se comprobó que corresponden a su etiqueta). De la 1.0 no hay APK.
- La sesión web de Claude no puede crear releases por la API (error 403): se hacen en el navegador, donde no puede elegir archivos del PC.
