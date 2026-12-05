#!/usr/bin/env python3
"""tools/compilar.py - Descargador HiFi: compila desde este repositorio, prueba, firma e instala en el teléfono.

Uso (en Windows, desde la carpeta del repositorio):
    python tools/compilar.py             compila, prueba e instala encima con adb install -r
    python tools/compilar.py --sin-adb   no instala

- Compila en una copia fuera de OneDrive y sin espacios (%LOCALAPPDATA%\\DescargadorHiFi\\compilar): el NDK y CMake fallan
  con espacios y OneDrive bloquea archivos.
- Usa el JDK y el Android SDK de C:\\CastHiFi\\Herramientas (o ANDROID_HOME / JAVA_HOME si existen).
- Sin llave de publicación: la APK sale firmada con la llave de depuración del PC (igual que hasta ahora).
- Deja la APK en salida/ (ignorada por git), el detalle en salida/compilar.log y el resumen en salida/resumen.txt.
"""
import glob, os, re, shutil, subprocess, sys
import xml.etree.ElementTree as ET
from pathlib import Path

# ---------- configuración de este proyecto ----------
APP = "Descargador HiFi"
CARPETA = "DescargadorHiFi"
TAREAS = [':app:assembleDebug']
APK_GLOB = "app/build/outputs/apk/debug/*.apk"
FIRMA = []          # archivos de firma/ que se copian a la raíz de la copia de compilación
# ------------------------------------------------------

REPO = Path(__file__).resolve().parents[1]
SALIDA = REPO / "salida"; SALIDA.mkdir(exist_ok=True)
LOG = SALIDA / "compilar.log"; RES = SALIDA / "resumen.txt"
HERR = Path(os.environ.get("HERRAMIENTAS_ANDROID", r"C:\CastHiFi\Herramientas"))   # JDK + SDK; en otro computador, donde estén
TRABAJO = Path(os.environ.get("LOCALAPPDATA", r"C:\Temp")) / CARPETA / "compilar"
PROY = TRABAJO / "repo"
log = open(LOG, "w", encoding="utf-8", errors="replace")
_lineas = []
def dice(*a):
    t = " ".join(str(x) for x in a); _lineas.append(t); print(t)
    RES.write_text("\n".join(_lineas) + "\n", encoding="utf-8")
def alto(m):
    dice("DETENIDO: " + m); log.close(); sys.exit(1)
def primero(*c):
    return next((Path(x) for x in c if x and Path(x).exists()), None)

# 1. Copia limpia del repositorio
ver = re.search(r'versionName\s*=?\s*["\']([^"\']+)', next((p.read_text(encoding="utf-8") for p in
      [REPO / "app" / "build.gradle.kts", REPO / "app" / "build.gradle"] if p.exists()), ""))
ver = ver.group(1) if ver else "x"
if PROY.exists():
    g = PROY / "gradlew.bat"
    if g.exists(): subprocess.run([str(g), "--stop"], cwd=PROY, capture_output=True)
    shutil.rmtree(PROY, ignore_errors=True)
shutil.copytree(REPO, PROY, ignore=shutil.ignore_patterns(".git", "build", ".gradle", ".kotlin", ".cxx", "salida", ".idea"))
dice(f"1 {APP} {ver}: copia en {PROY}")

# 2. SDK, firma y Java
SDK = primero(HERR / "android-sdk", os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"),
              Path(os.environ.get("LOCALAPPDATA", "")) / "Android" / "Sdk")
if not SDK: alto("no encuentro el Android SDK (C:\\CastHiFi\\Herramientas\\android-sdk)")
(PROY / "local.properties").write_text("sdk.dir=" + str(SDK).replace("\\", "\\\\") + "\n", encoding="utf-8")
for f in FIRMA:
    s = REPO / "firma" / f
    if not s.exists(): alto(f"falta firma/{f}")
    shutil.copy2(s, PROY / f)
env = dict(os.environ, ANDROID_HOME=str(SDK), ANDROID_SDK_ROOT=str(SDK))
if not env.get("JAVA_HOME") or not Path(env["JAVA_HOME"], "bin", "java.exe").exists():
    jdk = next((Path(p).parents[1] for p in glob.glob(str(HERR / "**" / "bin" / "java.exe"), recursive=True)), None)
    jdk = jdk or primero(r"C:\Program Files\Android\Android Studio\jbr", r"C:\Program Files\Android\Android Studio\jre")
    if jdk: env["JAVA_HOME"] = str(jdk)
    elif not shutil.which("java"): alto("no encuentro Java (JAVA_HOME ni C:\\CastHiFi\\Herramientas)")
dice("2 SDK:", SDK, "· firma:", ", ".join(FIRMA) or "(debug)")

# 3. Compilar y probar
dice("3 compilando y probando (unos minutos)...")
gw = PROY / ("gradlew.bat" if os.name == "nt" else "gradlew")
r = subprocess.run([str(gw), "--console=plain", "--no-daemon", *TAREAS], cwd=PROY, env=env,
                   stdout=log, stderr=subprocess.STDOUT)
log.flush()
tot = fal = 0
for x in glob.glob(str(PROY / "*" / "build" / "test-results" / "**" / "*.xml"), recursive=True):
    t = ET.parse(x).getroot(); tot += int(t.get("tests", 0)); fal += int(t.get("failures", 0)) + int(t.get("errors", 0))
    for c in t.iter("testcase"):
        for f in list(c.iter("failure")) + list(c.iter("error")):
            dice(f"   PRUEBA FALLIDA {c.get('classname')}.{c.get('name')}: {(f.get('message') or '')[:200]}")
for l in [l for l in LOG.read_text(encoding="utf-8", errors="replace").splitlines()
          if re.search(r"^e: |error:|FAILED|What went wrong", l)][:20]:
    dice("   " + l[:250])
if tot: dice(f"   pruebas: {tot - fal}/{tot} correctas")
for f in FIRMA: (PROY / f).unlink(missing_ok=True)
if r.returncode != 0: alto("la compilación falló; ver salida/compilar.log")

# 4. APK
apk = next(iter(glob.glob(str(PROY / APK_GLOB))), None)
if not apk: alto("no apareció la APK")
destino = SALIDA / f"{CARPETA}-{ver}.apk"
shutil.copy2(apk, destino)
dice(f"4 APK: salida/{destino.name} ({destino.stat().st_size / 1e6:.1f} MB)")

# 5. Instalar encima (nunca desinstalar: se perderían los datos de la app)
if "--sin-adb" in sys.argv: dice("5 instalación omitida"); log.close(); sys.exit(0)
adb = primero(SDK / "platform-tools" / "adb.exe", SDK / "platform-tools" / "adb", shutil.which("adb"))
if not adb: dice("5 no hay adb: instala la APK a mano"); log.close(); sys.exit(0)
dev = subprocess.run([str(adb), "devices"], capture_output=True, text=True).stdout
equipos = [l.split()[0] for l in dev.splitlines()[1:] if l.strip().endswith("device")]
if not equipos:
    dice("5 el teléfono no aparece en adb: activa Depuración inalámbrica (adb connect <IP>:<puerto>) y repite")
else:
    i = subprocess.run([str(adb), "-s", equipos[0], "install", "-r", str(destino)], capture_output=True, text=True)
    log.write(i.stdout + i.stderr)
    dice("5 instalación:", "OK (encima, conserva los datos)" if "Success" in i.stdout else (i.stdout + i.stderr).strip()[-300:])
log.close()
