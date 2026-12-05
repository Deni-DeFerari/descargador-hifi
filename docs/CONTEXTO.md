# Descargador HiFi: contexto

## Qué es
App Android propia de Den para descargar álbumes de TIDAL y Qobuz en su calidad original y dejarlos en la Biblioteca que usan Cast Hi-Fi y Separador de Pistas (`Download/Musica/Biblioteca`, `Artista / Año - Álbum`). El detalle técnico está en `CLAUDE.md` y en el `README.md`.

## Historia
| Versión | Qué trajo |
|---|---|
| 1.0 (2 dic 2026) | Cola de 5, portapapeles, avance con %, cancelar o desde cero, validación contra el origen, importar directo o con el Separador, importar todo y vaciar. |
| 1.1 (5 dic 2026) | Portadas: se revisa e incrusta la que falte después de descargar; la imagen del álbum se importa con el audio. |

Respaldos de código anteriores: `docs/historia/` (solo consulta).

## Pendientes
- Probar la 1.1 en el teléfono: un álbum de Qobuz y uno de TIDAL con Wi-Fi; revisar que cada canción tenga portada en la Biblioteca y en Cast Hi-Fi.
- No hay pruebas automáticas de la app (Kotlin). La única prueba es `tools/prueba_portadas.py`, para `motor.py`.

## Decisiones de Den
- 05-12-2026: la portada que falta se incrusta en **resolución original** (la de Qobuz `_org`, hasta 16 MB), no la de 600 px. Se descartó reducirla.
