# Descargador HiFi

App Android propia (Kotlin + [Chaquopy](https://chaquo.com/chaquopy/), con Python 3.12) para descargar álbumes de **TIDAL** y **Qobuz** en su calidad original y dejarlos ordenados en la Biblioteca.

| | |
|---|---|
| Versión actual | **1.4** (versionCode 5), del 24 de diciembre de 2026 |
| Paquete | `cl.den.descargadorhifi` |
| Android | 8.0 o superior (minSdk 26, targetSdk 35), solo arm64-v8a |
| Versiones | [Releases](https://github.com/Deni-DeFerari/descargador-hifi/releases) |
| APK | `salida/`, en el PC donde se compiló |

## Qué hace
- **Recibe enlaces de tres formas:** compartiendo desde TIDAL o Qobuz, pegando solo el portapapeles al abrir la app, o a mano. Acepta varios enlaces a la vez y les quita lo que sobra.
- **Descarga hasta 5 álbumes a la vez,** aunque se cierre la app. Muestra pistas, porcentaje y MB, y permite cancelar o empezar desde cero.
- **Pide siempre la calidad máxima** (hasta 24 bits/192 kHz) y compara cada pista con la que ofrece el servicio. Avisa si llegó con menos calidad o si faltan pistas.
- **Revisa las portadas:** incrusta la que falte, en resolución original (hasta 16 MB), y lleva la imagen del álbum a la Biblioteca.
- **Importa a la Biblioteca** (`Artista / Año - Álbum`) sin cambiar las etiquetas ni pisar lo que ya existe, y borra la carpeta de la descarga.
- **Permite actuar sobre todo junto:** importar todo, validar y vaciar. Vaciar no toca la Biblioteca.

Lo que llega con menos calidad que el origen, incompleto o sin poder compararse (por ejemplo, si falla la consulta al servicio), no se importa solo: queda en «Para revisar». Tampoco se importa si la Biblioteca ya tiene el mismo álbum en menor calidad: la app avisa y no borra ninguno de los dos.

**No descarga Dolby Atmos.** Si el enlace es de una edición solo Atmos de TIDAL, llega en estéreo y queda en «Para revisar», para que decidas si importarla o buscar la edición estéreo.

## Primer uso
1. Instala la APK y acepta el permiso de acceso a todos los archivos.
2. En **Ajustes › Cuentas**, inicia sesión:
   - **TIDAL:** pulsa «Login TIDAL» con el campo vacío y abre el enlace. Al terminar llegas a una página «Oops»: copia su URL completa, pégala en el campo y pulsa «Login TIDAL» otra vez.
   - **Qobuz:** pega tu token y pulsa «Login Qobuz».
3. Comparte un álbum desde TIDAL o Qobuz, o copia su enlace y abre la app.

**Para actualizar, instala siempre encima.** Si desinstalas la app o borras sus datos, se pierden los inicios de sesión.

### Importar directo o revisar antes
En Ajustes, «Importar directo a la Biblioteca» viene activado. Si lo apagas, cada descarga se abre en Analizar de [Separador de Pistas](https://github.com/Deni-DeFerari/separador-pistas) (4.8 o superior) y tú decides.

## Dónde queda la música
| | |
|---|---|
| Descargas sin importar | `Music/DescargasHiFi/pendientes` |
| Biblioteca | `Download/Musica/Biblioteca` |

## Compilar
En el PC con Windows, desde la carpeta del repositorio:

```
python tools/compilar.py             compila e instala encima con adb
python tools/compilar.py --sin-adb   solo compila
```

La APK queda en `salida/`. Necesita JDK 17, Android SDK y Python 3.12; el detalle está en [`CLAUDE.md`](CLAUDE.md).

## Documentación
- [`docs/CONTEXTO.md`](docs/CONTEXTO.md): historia de versiones, límites conocidos y decisiones.
- [`docs/notas/`](docs/notas): notas de cada versión.
- [`docs/EN-CURSO.md`](docs/EN-CURSO.md): en qué está el proyecto ahora.
- [`CLAUDE.md`](CLAUDE.md): guía técnica y reglas de trabajo.
