# En curso

Última actualización: 24-12-2026. Versión: **1.3** (versionCode 4), etiqueta y release v1.3 con su APK. Instalada en el teléfono de Den el 24-12-2026.

## Nada en curso. Pendientes
- **Propuesta para la 1.4, falta que Den la apruebe:**
  - bajar el encabezado: queda debajo de la barra de estado (`MainActivity.kt` usa un margen fijo; hay que sumar el alto de las barras del sistema);
  - suavizar el aviso Atmos: hoy sale en rojo y manda a buscar la edición estéreo, aunque lo que llega puede ser FLAC de 24/48 sin pérdida.
- Sin probar en el teléfono: una descarga sin calidad informada (1.3).
- El comentario de `_validar` en `motor.py` habla de una mezcla «reducida»; no es así (llegó en 24/48). Corregirlo en la próxima versión.
- Para compilar en el PC Denchino falta el JDK 17 (`winget install EclipseAdoptium.Temurin.17.JDK`): estaba en `C:\CastHiFi`, que ya no existe.
- La sesión web de Claude no puede crear releases ni subir etiquetas (error 403): se hacen en el navegador, donde no puede elegir archivos del PC. Sí puede compilar, con el Android SDK (Den aceptó la licencia el 24-12-2026).
