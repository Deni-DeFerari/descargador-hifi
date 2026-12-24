# Descargador HiFi 1.0 (2 dic 2026)

Primera versión en el repositorio. Reúne lo que pidió Den el 30 nov y el 2 dic de 2026.

## Qué trae
- Descarga de TIDAL (`tidaler`) y Qobuz (`qobuz-cli`) dentro de la app, con Python 3.12 (Chaquopy) y un FFmpeg propio.
- Cola de hasta 5 descargas a la vez, que sigue con la app cerrada (`DescargaService`).
- Pega sola la URL del portapapeles y la limpia.
- Avance con porcentaje; cancelar o descargar desde cero.
- Valida cada pista contra la calidad que ofrece el servicio (bits y frecuencia).
- Importa a la Biblioteca (`Artista / Año - Álbum`) apenas valida, o abre la descarga en Separador de Pistas.
- Importar todo y vaciar la carpeta DescargasHiFi.

## Probado
- En el teléfono de Den, durante el desarrollo (sin registro escrito).

## Problema conocido
- Las descargas de Qobuz no traían portada. Se corrigió en la 1.1.
