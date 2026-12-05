#!/usr/bin/env python3
"""tools/traspaso.py - traspaso automático entre cuentas y sesiones de Claude Code (lo llaman los hooks de .claude/settings.json).

    inicio   (SessionStart) trae lo último de GitHub y muestra a Claude dónde quedó el trabajo: docs/EN-CURSO.md,
             cambios sin guardar y últimos commits. Lo que imprime entra al contexto de la sesión.
    guardar  (Stop y SessionEnd) si hay cambios, hace un commit «en curso (automático)» y lo sube a GitHub.

Nunca bloquea a Claude: ante cualquier problema (sin red, conflicto) avisa y sale con 0.
"""
import datetime, platform, subprocess, sys
from pathlib import Path

try: sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # la consola de Windows usa cp1252
except Exception: pass

REPO = Path(__file__).resolve().parents[1]
EN_CURSO = REPO / "docs" / "EN-CURSO.md"

def git(*a, t=60):
    try:
        r = subprocess.run(["git", *a], cwd=REPO, capture_output=True, text=True, timeout=t,
                           encoding="utf-8", errors="replace")
        return r.returncode, (r.stdout + r.stderr).strip()
    except Exception as e:
        return 1, str(e)

def ocupado():
    g = REPO / ".git"
    return any((g / n).exists() for n in ("rebase-merge", "rebase-apply", "MERGE_HEAD", "CHERRY_PICK_HEAD"))

def inicio():
    print("## Traspaso automático (tools/traspaso.py)")
    if ocupado():
        print("⚠ Hay un rebase o merge a medias en el repositorio: resuélvelo antes de seguir.")
    else:
        c, s = git("pull", "--rebase", "--autostash", t=90)
        ult = s.splitlines()[-1] if s else ""
        print("git pull:", (ult or "al día") if c == 0 else f"no se pudo ({ult or 'sin red'}); se trabaja con la copia local")
    _, st = git("status", "--short")
    if st: print("Cambios sin commit (quedaron de la sesión anterior):\n" + st)
    _, lg = git("log", "-6", "--format=%h %ad %s", "--date=format:%d-%m %H:%M")
    print("Últimos commits:\n" + lg)
    if EN_CURSO.exists():
        print("\n### docs/EN-CURSO.md\n" + EN_CURSO.read_text(encoding="utf-8", errors="replace").strip())
    print(f"\nComputador: {platform.node()}. GitHub es la carpeta de trabajo: los commits automáticos dicen en qué computador se hicieron.")
    print("Antes de tocar nada, retoma desde aquí. Mantén docs/EN-CURSO.md al día al final de cada respuesta.")

def guardar():
    if ocupado(): return
    if git("config", "user.email")[1] == "":   # computador nuevo sin identidad de git
        git("config", "user.name", "Deni-DeFerari"); git("config", "user.email", "Deni-DeFerari@users.noreply.github.com")
    _, st = git("status", "--porcelain")
    if st:
        n = len(st.splitlines())
        ahora = datetime.datetime.now().strftime("%d-%m-%Y %H:%M")
        git("add", "-A")
        c, s = git("commit", "-q", "-m", f"en curso (automático): {n} archivo(s) · {ahora} · {platform.node()}")
        if c != 0: print("traspaso: no se pudo hacer el commit:", s[-200:]); return
    c, s = git("status", "-sb")
    if "ahead" in s or st:
        c, s = git("push", "-q", "-u", "origin", "HEAD", t=120)
        if c != 0:   # quizá otra cuenta subió algo: se integra y se reintenta una vez
            git("pull", "--rebase", "--autostash", t=90)
            if not ocupado(): c, s = git("push", "-q", "-u", "origin", "HEAD", t=120)
        if c != 0: print("traspaso: commit guardado en local; no se pudo subir a GitHub:", s.splitlines()[-1] if s else "sin red")

if __name__ == "__main__":
    try:
        {"inicio": inicio, "guardar": guardar}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: None)()
    except Exception as e:
        print("traspaso:", e)
    sys.exit(0)
