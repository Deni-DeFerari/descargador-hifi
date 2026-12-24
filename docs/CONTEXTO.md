# Descargador HiFi: contexto

## Qué es
App Android propia de Den para descargar álbumes de TIDAL y Qobuz en su calidad original y dejarlos en la Biblioteca que usan Cast Hi-Fi y Separador de Pistas (`Download/Musica/Biblioteca`, `Artista / Año - Álbum`). El uso está en el `README.md` y el detalle técnico, en `CLAUDE.md`.

## Historia
| Versión | Qué trajo |
|---|---|
| 1.0 (2 dic 2026) | Cola de 5, portapapeles, avance con %, cancelar o desde cero, validación contra el origen, importar directo o con el Separador, importar todo y vaciar. |
| 1.1 (5 dic 2026) | Portadas: se revisa e incrusta la que falte después de descargar; la imagen del álbum se importa con el audio. |
| 1.2 (8 dic 2026) | TIDAL: el login se nota al instante, sin cerrar la app, y un corte de red ya no borra la sesión guardada. |

Las notas completas están en `docs/notas/`. Respaldos de código anteriores: `docs/historia/` (solo consulta).

## Estado
La 1.2 está instalada en el teléfono de Den. El 08-12-2026 quedaron probados ahí: descarga de TIDAL, portadas de TIDAL y Qobuz, validación de calidad, importar directo, avance con porcentaje, cancelar, desde cero, vaciar e importar todo. Pendiente: el aviso de las ediciones Atmos (ver `docs/EN-CURSO.md`).

## Límites conocidos
- **Qobuz no se puede cortar a la mitad.** Al cancelar, el cupo se libera de inmediato, pero la descarga termina por detrás y se descarta. TIDAL se detiene en la pista siguiente.
- **No descarga Dolby Atmos.** La app pide estéreo sin pérdida. Una edición solo Atmos de TIDAL llega en estéreo de menor calidad, y la 1.2 la da por «idéntica al origen» porque consulta el origen de la misma forma. El soporte Atmos de `tidaler` (`download_dolby_atmos`) está apagado: cambia la sesión a las credenciales de otro cliente y usa `login_token()`, que puede borrar el token.
- **La calidad solo se compara en álbumes y canciones.** Con playlists, artistas o mixes, o si falla la consulta al servicio, la app dice que no se pudo comparar y, con «Importar directo» activado, importa igual.
- **En TIDAL se comparan hasta 80 pistas por enlace;** el resto queda sin referencia.
- **Si falta la portada y no hay imagen en la carpeta, solo se puede bajar en Qobuz.** En TIDAL, la app avisa «canción(es) sin portada».
- **No hay pruebas automáticas de la app (Kotlin).** La única prueba es `tools/prueba_portadas.py`, para `motor.py`.

## Decisiones de Den
- 02-12-2026: cada descarga pasa directo a la Biblioteca si su calidad coincide con la del origen; revisarla antes en el Separador queda como opción en Ajustes.
- 05-12-2026: la portada que falta se incrusta en **resolución original** (la de Qobuz `_org`, hasta 16 MB), no la de 600 px. Se descartó reducirla.
