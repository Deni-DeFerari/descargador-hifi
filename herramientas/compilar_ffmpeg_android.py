#!/usr/bin/env python3
"""Compila FFmpeg (con libsoxr) para Android ARM64 y lo deja como libffmpeg.so.

Ejecutar en Linux o WSL (Ubuntu), NO en Python de Windows:
    sudo apt install -y build-essential cmake unzip curl python3
    python3 /mnt/c/DescargadorHiFi/herramientas/compilar_ffmpeg_android.py

Opciones:
    --sin-soxr     no incluye libsoxr
    --api N        nivel de API Android mínimo (por defecto 29 = Android 10)
    --trabajo DIR  carpeta de compilación (por defecto ~/ffmpeg-android)

Corrige el error "executable's TLS segment is underaligned": se enlaza una
variable de hilo alineada a 64 bytes, que es lo que exige Bionic en ARM64, y al
final se verifica con llvm-readelf antes de copiar el binario.
"""
import argparse
import datetime
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

NDK_VERSION = "r27c"
FFMPEG_VERSION = "7.1.1"
URL_NDK = f"https://dl.google.com/android/repository/android-ndk-{NDK_VERSION}-linux.zip"
URL_FFMPEG = f"https://ffmpeg.org/releases/ffmpeg-{FFMPEG_VERSION}.tar.xz"
URL_SOXR = "https://github.com/chirlu/soxr/archive/refs/heads/master.tar.gz"

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
DESTINO = RAIZ_PROYECTO / "app/src/main/jniLibs/arm64-v8a/libffmpeg.so"
CARPETA_RESPALDO = RAIZ_PROYECTO / "respaldo_ffmpeg"  # fuera de jniLibs: no entra al APK


def paso(texto):
    print(f"\n=== {texto} ===", flush=True)


def ejecutar(cmd, cwd=None, env=None):
    print("$", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], cwd=cwd, env=env, check=True)


def descargar(url, destino: Path):
    if destino.exists():
        print(f"Ya descargado: {destino.name}")
        return
    print(f"Descargando {url}")
    tmp = destino.with_suffix(destino.suffix + ".part")
    with urllib.request.urlopen(url) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        hecho = 0
        while bloque := r.read(1 << 20):
            f.write(bloque)
            hecho += len(bloque)
            if total:
                print(f"\r  {hecho * 100 // total:3d}%  ({hecho >> 20} / {total >> 20} MB)", end="", flush=True)
    print()
    tmp.rename(destino)


def extraer_tar(archivo: Path, destino: Path) -> Path:
    with tarfile.open(archivo) as t:
        raiz = t.getnames()[0].split("/")[0]
        if not (destino / raiz).exists():
            print(f"Extrayendo {archivo.name}")
            t.extractall(destino, filter="data") if sys.version_info >= (3, 12) else t.extractall(destino)
    return destino / raiz


def verificar_requisitos():
    if sys.platform != "linux":
        sys.exit("❌ Ejecuta este script en Linux o WSL (Ubuntu), no en Python de Windows.")
    faltan = [h for h in ("make", "cmake", "unzip", "cc") if not shutil.which(h)]
    if faltan:
        sys.exit(f"❌ Faltan herramientas: {', '.join(faltan)}\n"
                 "   Instala con: sudo apt install -y build-essential cmake unzip")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sin-soxr", action="store_true")
    ap.add_argument("--api", type=int, default=29)
    ap.add_argument("--trabajo", type=Path, default=Path.home() / "ffmpeg-android")
    args = ap.parse_args()

    verificar_requisitos()
    trabajo = args.trabajo.expanduser()
    descargas, prefijo = trabajo / "descargas", trabajo / "prefijo"
    for d in (descargas, prefijo):
        d.mkdir(parents=True, exist_ok=True)
    nucleos = str(os.cpu_count() or 2)

    # ---------------------------------------------------------------- NDK
    paso(f"NDK {NDK_VERSION}")
    ndk = trabajo / f"android-ndk-{NDK_VERSION}"
    if not ndk.exists():
        zip_ndk = descargas / f"android-ndk-{NDK_VERSION}-linux.zip"
        descargar(URL_NDK, zip_ndk)
        # unzip conserva permisos y enlaces simbólicos (zipfile de Python no)
        ejecutar(["unzip", "-q", zip_ndk, "-d", trabajo])
    tc = ndk / "toolchains/llvm/prebuilt/linux-x86_64/bin"
    cc = tc / f"aarch64-linux-android{args.api}-clang"
    cxx = tc / f"aarch64-linux-android{args.api}-clang++"
    if not cc.exists():
        sys.exit(f"❌ No existe el compilador {cc}")

    # ---------------------------------------------------------------- Corrección TLS
    paso("Objeto de alineación TLS (64 bytes)")
    tls_c, tls_o = trabajo / "tls_align.c", trabajo / "tls_align.o"
    tls_c.write_text(
        "/* Bionic ARM64 exige que el segmento TLS esté alineado a 64 bytes. */\n"
        "__attribute__((used, aligned(64))) __thread char ffmpeg_android_tls_align;\n"
    )
    ejecutar([cc, "-O2", "-fno-emulated-tls", "-c", tls_c, "-o", tls_o])

    # ---------------------------------------------------------------- soxr
    if not args.sin_soxr:
        paso("libsoxr")
        fuente_soxr = extraer_tar_descargado(URL_SOXR, descargas / "soxr-master.tar.gz", trabajo)
        build_soxr = trabajo / "build-soxr"
        if build_soxr.exists():
            shutil.rmtree(build_soxr)
        ejecutar([
            "cmake", "-S", fuente_soxr, "-B", build_soxr,
            f"-DCMAKE_TOOLCHAIN_FILE={ndk}/build/cmake/android.toolchain.cmake",
            "-DANDROID_ABI=arm64-v8a", f"-DANDROID_PLATFORM=android-{args.api}",
            "-DCMAKE_BUILD_TYPE=Release", f"-DCMAKE_INSTALL_PREFIX={prefijo}",
            "-DBUILD_SHARED_LIBS=OFF", "-DBUILD_TESTS=OFF", "-DBUILD_EXAMPLES=OFF",
            "-DWITH_OPENMP=OFF", "-DWITH_LSR_BINDINGS=OFF",
            "-DCMAKE_POLICY_VERSION_MINIMUM=3.5",
        ])
        ejecutar(["cmake", "--build", build_soxr, "-j", nucleos])
        ejecutar(["cmake", "--install", build_soxr])

    # ---------------------------------------------------------------- FFmpeg
    paso(f"FFmpeg {FFMPEG_VERSION}")
    fuente_ff = extraer_tar_descargado(URL_FFMPEG, descargas / f"ffmpeg-{FFMPEG_VERSION}.tar.xz", trabajo)
    ldflags = [
        "-static", f"-L{prefijo}/lib", str(tls_o),
        "-Wl,-z,max-page-size=16384",  # compatible con teléfonos de páginas de 16 KB
    ]
    configurar = [
        "./configure",
        f"--prefix={prefijo}",
        "--target-os=android", "--arch=aarch64", "--cpu=armv8-a", "--enable-cross-compile",
        f"--cc={cc}", f"--cxx={cxx}",
        f"--ar={tc}/llvm-ar", f"--nm={tc}/llvm-nm", f"--ranlib={tc}/llvm-ranlib", f"--strip={tc}/llvm-strip",
        "--pkg-config=false",
        "--enable-static", "--disable-shared",
        "--disable-autodetect", "--disable-debug", "--disable-doc",
        "--disable-ffplay", "--enable-ffmpeg", "--enable-ffprobe",
        f"--extra-cflags=-O2 -I{prefijo}/include",
        f"--extra-ldflags={' '.join(ldflags)}",
        "--extra-libs=-lm",
    ]
    if not args.sin_soxr:
        configurar.append("--enable-libsoxr")
    ejecutar(["make", "distclean"], cwd=fuente_ff) if (fuente_ff / "ffbuild/config.mak").exists() else None
    try:
        ejecutar(configurar, cwd=fuente_ff)
    except subprocess.CalledProcessError:
        log = fuente_ff / "ffbuild/config.log"
        if log.exists():
            print("\n--- Últimas líneas de ffbuild/config.log ---")
            print("\n".join(log.read_text(errors="replace").splitlines()[-40:]))
        raise
    ejecutar(["make", "-j", nucleos], cwd=fuente_ff)

    # ---------------------------------------------------------------- Verificación
    paso("Verificación del binario")
    binario = fuente_ff / "ffmpeg"
    ejecutar([tc / "llvm-strip", binario])
    cabeceras = subprocess.run([tc / "llvm-readelf", "-lW", binario], capture_output=True, text=True, check=True).stdout
    tls = [l.split() for l in cabeceras.splitlines() if l.strip().startswith("TLS")]
    if tls:
        alineacion = int(tls[0][-1], 16)
        print(f"Segmento TLS alineado a {alineacion} bytes")
        if alineacion < 64:
            sys.exit("❌ El segmento TLS sigue mal alineado; no se copia el binario.")
    else:
        print("El binario no tiene segmento TLS (también es válido).")
    tipo = subprocess.run([tc / "llvm-readelf", "-hW", binario], capture_output=True, text=True).stdout
    if "AArch64" not in tipo:
        sys.exit("❌ El binario no es ARM64.")

    # ---------------------------------------------------------------- Copia
    paso("Instalación en el proyecto")
    if DESTINO.exists():
        CARPETA_RESPALDO.mkdir(exist_ok=True)
        marca = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        respaldo = CARPETA_RESPALDO / f"libffmpeg.so.{marca}"
        shutil.copy2(DESTINO, respaldo)
        print(f"Respaldo del anterior: {respaldo}")
    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(binario, DESTINO)
    print(f"✅ Listo: {DESTINO} ({DESTINO.stat().st_size >> 20} MB)")
    print("Ahora recompila el APK con: .\\gradlew.bat assembleDebug")


def extraer_tar_descargado(url, archivo: Path, destino: Path) -> Path:
    descargar(url, archivo)
    return extraer_tar(archivo, destino)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit(f"\n❌ Falló el comando (código {e.returncode}). Copia las líneas de error de arriba.")
