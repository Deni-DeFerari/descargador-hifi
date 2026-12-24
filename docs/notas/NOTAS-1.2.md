# Descargador HiFi 1.2 (8 dic 2026): TIDAL vuelve a funcionar

Base: la 1.1. versionCode 3: se instala encima, sin perder las sesiones.

## El problema
Hacías login en TIDAL desde Ajustes y decía que todo estaba bien, pero al descargar aparecía «No hay sesión en TIDAL. Haz login en Ajustes». Qobuz funcionaba bien.

## Causa (en `tidaler`, no en tu cuenta)
1. **La sesión de TIDAL se crea una sola vez por proceso** (singleton), y en ese momento decide si hay un token guardado. Si al abrir la app todavía no lo había, un login posterior **nunca se veía** hasta cerrar la app por completo.
2. **Si validar el token fallaba por la red** (un corte breve de Wi-Fi o de conexión), `tidaler` **borraba el token guardado**. Por eso dejó de funcionar «de la nada»: después de ese corte ya no había token, y el login nuevo no se veía por el punto 1.

## Corrección (`motor.py`, `_cargar_sesion_tidal`)
- El token se **relee del archivo cada vez**: un login se nota al instante, sin cerrar la app.
- **Un error de red ya no borra el token.** Solo avisa: «No se pudo conectar con TIDAL… la sesión guardada se conserva».
- Si TIDAL rechaza el token, lo dice claro: «TIDAL rechazó la sesión guardada (401…). Vuelve a hacer login en Ajustes».
- Si TIDAL renueva el token al validarlo, el token nuevo se guarda.

## Probado
En Python 3.12, con tidaler 0.1.8 y tidalapi 0.8.11:
- sin token;
- login en el mismo proceso después de abrir sin token: ahora conecta (antes no);
- token rechazado (401): mensaje claro y el archivo se conserva;
- corte de red: el token no se borra.

En el teléfono de Den, con su cuenta real (08-12-2026):
- TIDAL encontró la sesión guardada y descargó bien;
- validación de calidad, importar directo, avance con porcentaje, cancelar, desde cero, vaciar e importar todo;
- portadas de Qobuz y TIDAL.

## Problema conocido
- Las ediciones Dolby Atmos de TIDAL se descargan en estéreo de menor calidad, no en Atmos (lo reportó Den el 24-12-2026).
