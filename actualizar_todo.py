# -*- coding: utf-8 -*-
"""
Script de Actualización Integral del Tablero CMI PMO.

Alinea en una sola ejecución:
1. Actualización operativa y financiera desde los libros Excel locales (ACTUALIZAR.py).
2. Sincronización de Épicas, Funcionalidades y HUs desde Azure DevOps (sync_funcionalidades.py).
3. Enriquecimiento oficial CMI de las funcionalidades (enrich_func_cmi.py).
4. Sincronización automática de todas las rutas espejo del HTML.
5. Publicación opcional en GitHub Pages (git push).

Uso:
    python actualizar_todo.py
    python actualizar_todo.py --dry-run
    python actualizar_todo.py --push
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
GIT_CMD_DIR = HOME / "AppData" / "Local" / "Programs" / "Git" / "cmd"
if GIT_CMD_DIR.is_dir() and str(GIT_CMD_DIR) not in os.environ.get("PATH", ""):
    os.environ["PATH"] = str(GIT_CMD_DIR) + os.pathsep + os.environ.get("PATH", "")

ROOT_REPO = HOME / "Indicadores estra y tac"
DOCS_CMI = HOME / "Documents" / "PMO INDICADORES" / "CMI"
DOWNLOADS = HOME / "Downloads"

SCRIPT_ACTUALIZAR_PY = DOCS_CMI / "ACTUALIZAR.py"
SCRIPT_SYNC_FUNC = DOCS_CMI / "sync_funcionalidades.py"
HTML_SOURCE = DOCS_CMI / "Tablero_CMI_PMO.html"
HTML_MASTER_CMI = DOCS_CMI / "Tablero_CMI_PMO.html"

MIRROR_FILES = [
    ROOT_REPO / "index.html",
    ROOT_REPO / "Tablero_CMI_PMO.html",
    DOCS_CMI / "Tablero_CMI_PMO.html",
    DOWNLOADS / "Tablero_CMI_PMO.html",
]


def print_banner(msg: str):
    print("\n" + "=" * 65)
    print(f"  {msg}")
    print("=" * 65)


def run_cmi_update(dry_run: bool = False) -> bool:
    print_banner("1. Actualización de Indicadores CMI y Financieros desde Excel")
    if not SCRIPT_ACTUALIZAR_PY.is_file():
        print(f"ERROR: No se encontró {SCRIPT_ACTUALIZAR_PY}")
        return False

    cmd = [sys.executable, str(SCRIPT_ACTUALIZAR_PY)]
    if dry_run:
        cmd.append("--dry-run")

    env = dict(os.environ, CMI_ORQUESTADO="1")
    res = subprocess.run(cmd, cwd=str(DOCS_CMI), env=env)
    return res.returncode == 0


def run_azure_sync(dry_run: bool = False) -> bool:
    print_banner("2. Sincronización de Épicas y Funcionalidades desde Azure DevOps")
    if dry_run:
        print("[Dry-run] Se omitió la copia de archivos de Azure DevOps.")
        return True

    sync_script = SCRIPT_SYNC_FUNC if SCRIPT_SYNC_FUNC.is_file() else (ROOT_REPO / "sync_funcionalidades.py")
    if not sync_script.is_file():
        print(f"ERROR: No se encontró {sync_script}")
        return False

    res = subprocess.run([sys.executable, str(sync_script)], cwd=str(sync_script.parent))
    return res.returncode == 0


def sync_mirrors(dry_run: bool = False) -> bool:
    print_banner("3. Sincronización de Archivos Espejo")
    if dry_run:
        print("[Dry-run] No se copiaron archivos espejo.")
        return True

    src = HTML_MASTER_CMI if HTML_MASTER_CMI.is_file() else (ROOT_REPO / "index.html")
    if not src.is_file():
        print("ERROR: No se encontró el archivo HTML de origen.")
        return False

    print(f"Origen del tablero: {src}")
    for dest in MIRROR_FILES:
        try:
            if os.path.normcase(os.path.abspath(str(dest))) != os.path.normcase(os.path.abspath(str(src))):
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)
                print(f"  -> Sincronizado: {dest}")
            else:
                print(f"  -> (Es el archivo base): {dest}")
        except Exception as e:
            print(f"  Aviso al copiar a {dest}: {e}")

    # Sincronizar también scripts de sincronización/enriquecimiento al repositorio GitHub Pages
    # Sincronizar scripts de automatización al repositorio GitHub Pages
    for sc in ("sync_funcionalidades.py", "enrich_func_cmi.py", "actualizar_callouts.py", "generate_three_views.py", "actualizar_todo.py", "ACTUALIZAR_TODO.bat", "verify_cmi_architecture.py", "GEMINI.md", "REGLAS_DE_NEGOCIO_CMI.md", "DIRECTORIO_CLAVES_PMO.md", "foco_453_epica.csv", "iteracion_origen_453.csv", "build_fechas_feature.py", "pull_estructura_azure.py", "generar_excel_fechas.py", "auditoria_tablero_vs_azure.py"):
        s_file = DOCS_CMI / sc
        d_file = ROOT_REPO / sc
        if s_file.is_file() and ROOT_REPO.is_dir():
            try:
                shutil.copy2(s_file, d_file)
            except Exception:
                pass

    # Fechas de compromiso de las Features (fotos diarias de la GitHub Action de Tableros) -> data_fechas.json
    script_fch = DOCS_CMI / "build_fechas_feature.py"
    if script_fch.is_file():
        try:
            print("\n  -> Fechas de compromiso de las funcionalidades (línea base 09-dic)...")
            subprocess.run([sys.executable, str(script_fch)], cwd=str(DOCS_CMI), check=True)
        except Exception as e:
            print(f"  Aviso al generar data_fechas.json: {e}")

    # Generar y sincronizar las 3 visuales PMO (Vista Libre, Master PMO, Vista por Clave)
    script_three = DOCS_CMI / "generate_three_views.py"
    if script_three.is_file():
        try:
            print("\n  -> Generando y alineando las 3 visuales (Libre, Master PMO, Vista por Clave)...")
            subprocess.run([sys.executable, str(script_three)], cwd=str(DOCS_CMI), check=True)
        except Exception as e:
            print(f"  Aviso al generar las 3 visuales: {e}")

    return True


def run_architecture_audit() -> bool:
    print_banner("Auditoría de Arquitectura, Integridad y Reglas de Negocio CMI")
    verify_script = DOCS_CMI / "verify_cmi_architecture.py"
    if not verify_script.is_file():
        print(f"Aviso: No se encontró {verify_script}")
        return True
    res = subprocess.run([sys.executable, str(verify_script)], cwd=str(DOCS_CMI))
    return res.returncode == 0


def build_commit_message() -> str:
    """Mensaje de commit con la fecha de corte operativo y los indicadores vigentes."""
    try:
        import json
        P = json.loads((DOCS_CMI / "data_func.json").read_text(encoding="utf-8"))["proyectos"]
        corte = max((pr.get("corte") or "") for pr in P.values())[:10]
        lines = [f"feat(cmi): actualizar indicadores operativos a corte {corte}", ""]
        for k in sorted(P):
            c = P[k].get("cmi") or {}
            if c.get("n"):
                lines.append(f"- {k}: tactico {c['tactico']*100:.2f}% | estrategico {c['estrategico']*100:.2f}% ({c['d']}/{c['n']})")
        return "\n".join(lines)
    except Exception:
        return "feat(cmi): actualizacion operativa del tablero CMI PMO"


def git_publish() -> bool:
    print_banner("4. Publicación en Producción (GitHub Pages)")
    try:
        subprocess.run(["git", "add", "."], cwd=str(ROOT_REPO), check=True)
        commit_res = subprocess.run(
            ["git", "commit", "-m", build_commit_message()],
            cwd=str(ROOT_REPO)
        )
        if commit_res.returncode == 0:
            print("Commit realizado con éxito. Enviando a GitHub Pages...")
        else:
            print("No se detectaron cambios pendientes para commit.")

        subprocess.run(["git", "push", "origin", "main"], cwd=str(ROOT_REPO), check=True)
        print("¡Publicación en GitHub Pages completada exitosamente!")
        print("URL en vivo: https://ivanpastor-debug.github.io/Tablero-CMI-PMO/")
        return True
    except subprocess.CalledProcessError as e:
        print(f"Error durante git push: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description="Actualización integral del Tablero CMI PMO.")
    parser.add_argument("--dry-run", action="store_true", help="Valida los cálculos sin modificar archivos.")
    parser.add_argument("--push", action="store_true", help="Publica automáticamente en GitHub Pages.")
    parser.add_argument("--skip-cmi", action="store_true", help="Omite la actualización desde el Excel PMO.")
    parser.add_argument("--skip-azure", action="store_true", help="Omite la sincronización de Azure DevOps.")
    args = parser.parse_args()

    ok = True
    if not args.skip_cmi:
        ok = run_cmi_update(dry_run=args.dry_run) and ok

    if not args.skip_azure:
        ok = run_azure_sync(dry_run=args.dry_run) and ok

    ok = sync_mirrors(dry_run=args.dry_run) and ok

    audit_ok = run_architecture_audit()
    ok = audit_ok and ok

    if not audit_ok and not args.dry_run:
        print("\n[ALERTA CRÍTICA] La auditoría de arquitectura falló. Se cancela la publicación para evitar desajustes.")
        return

    if args.push and not args.dry_run:
        ok = git_publish() and ok

    print_banner("Resumen del Proceso")
    if ok:
        print("¡Proceso completado exitosamente y todo el tablero quedó alineado!")
    else:
        print("El proceso finalizó con advertencias o errores. Revisa el registro arriba.")


if __name__ == "__main__":
    main()
