"""
Script de sincronización de datos de funcionalidades desde el repositorio Tableros
hacia el Tablero CMI PMO.
"""
import glob
import json
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

# Archivos del repo Tableros (carpeta web/) que alimentan el Tablero CMI
SOURCE_ITEMS = ["web/data_func.json", "web/data_453_cpe.json", "web/data_rqc.json", "web/data_func"]


def _git_cmd():
    git_exe = os.path.join(str(Path.home()), "AppData", "Local", "Programs", "Git", "cmd", "git.exe")
    return git_exe if os.path.exists(git_exe) else "git"


def pull_latest_source(src_web):
    """Obtiene el último corte diario publicado en Tableros (origin/main) SIN tocar el
    árbol de trabajo ni las ramas locales de ese repositorio (puede tener commits propios
    de otros frentes, p. ej. tableros de salud, que divergen de origin).

    1. git fetch origin main (con unpackLimit alto: el fetch normal falla con
       'invalid index-pack output' por el tamaño del repositorio).
    2. git archive origin/main -> carpeta temporal con solo los JSON necesarios.

    Devuelve (ruta_web_a_usar, carpeta_temporal_o_None). Si algo falla, usa src_web local.
    """
    repo_root = os.path.dirname(src_web)
    if not os.path.exists(os.path.join(repo_root, ".git")):
        return src_web, None
    git = _git_cmd()
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "never"
    print(f"Descargando último corte de Tableros (origin/main) en {repo_root}...")
    try:
        res = subprocess.run(
            [git, "-C", repo_root, "-c", "fetch.unpackLimit=1000000", "-c", "transfer.unpackLimit=1000000",
             "fetch", "origin", "main"],
            env=env, timeout=300, check=False,
        )
        if res.returncode != 0:
            print("Aviso: git fetch falló; se usará la última copia conocida de origin/main.")
    except Exception as e:
        print(f"Aviso git fetch en Tableros: {e}")

    tmp = tempfile.mkdtemp(prefix="cmi_src_")
    zip_path = os.path.join(tmp, "src.zip")
    try:
        subprocess.run(
            [git, "-C", repo_root, "archive", "--format=zip", "-o", zip_path, "origin/main", *SOURCE_ITEMS],
            env=env, timeout=120, check=True,
        )
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(tmp)
        info = subprocess.run([git, "-C", repo_root, "log", "-1", "--format=%h %ci", "origin/main"],
                              capture_output=True, text=True, env=env, check=False).stdout.strip()
        print(f"Fuente: origin/main {info}")
        return os.path.join(tmp, "web"), tmp
    except Exception as e:
        print(f"Aviso: no se pudo extraer origin/main ({e}); se usa la carpeta web local.")
        shutil.rmtree(tmp, ignore_errors=True)
        return src_web, None


def build_consolidated_419(target_dir):
    """Genera data_func/419.json en target_dir combinando 419-DEP.json y 419-RAMA.json del corte vigente."""
    df_dir = os.path.join(target_dir, "data_func")
    dep_path = os.path.join(df_dir, "419-DEP.json")
    rama_path = os.path.join(df_dir, "419-RAMA.json")
    out_path = os.path.join(df_dir, "419.json")
    idx_path = os.path.join(target_dir, "data_func.json")

    if not (os.path.exists(dep_path) and os.path.exists(rama_path)):
        return

    with open(dep_path, "r", encoding="utf-8") as f:
        dep = json.load(f)
    with open(rama_path, "r", encoding="utf-8") as f:
        rama = json.load(f)

    epics = (dep.get("epics") or []) + (rama.get("epics") or [])
    features = (dep.get("features") or []) + (rama.get("features") or [])
    hus = (dep.get("hus") or []) + (rama.get("hus") or [])

    kd = dep.get("kpi") or {}
    kr = rama.get("kpi") or {}

    n_hu = (kd.get("n_hu") or 0) + (kr.get("n_hu") or 0)
    n_hu_act = (kd.get("n_hu_activas") or 0) + (kr.get("n_hu_activas") or 0)
    pct_glob = (
        ((kd.get("n_hu_activas") or 0) * (kd.get("pct_global") or 0.0)
         + (kr.get("n_hu_activas") or 0) * (kr.get("pct_global") or 0.0))
        / n_hu_act
        if n_hu_act
        else 0.0
    )

    kpi_419 = {
        "n_hu": n_hu,
        "n_hu_activas": n_hu_act,
        "hu_sin_feature": (kd.get("hu_sin_feature") or 0) + (kr.get("hu_sin_feature") or 0),
        "n_feature": (kd.get("n_feature") or 0) + (kr.get("n_feature") or 0),
        "n_epic": (kd.get("n_epic") or 0) + (kr.get("n_epic") or 0),
        "n_feature_con_hu": (kd.get("n_feature_con_hu") or 0) + (kr.get("n_feature_con_hu") or 0),
        "feature_sin_hu": (kd.get("feature_sin_hu") or 0) + (kr.get("feature_sin_hu") or 0),
        "hu_omitidas": (kd.get("hu_omitidas") or 0) + (kr.get("hu_omitidas") or 0),
        "pct_global": round(pct_glob, 4),
        "term_global": (kd.get("term_global") or 0) + (kr.get("term_global") or 0),
        "feature_sin_frente": (kd.get("feature_sin_frente") or 0) + (kr.get("feature_sin_frente") or 0),
        "hu_sin_frente": (kd.get("hu_sin_frente") or 0) + (kr.get("hu_sin_frente") or 0),
        "feature_100_sin_cerrar": (kd.get("feature_100_sin_cerrar") or 0) + (kr.get("feature_100_sin_cerrar") or 0),
        "feature_estado_ajeno": (kd.get("feature_estado_ajeno") or 0) + (kr.get("feature_estado_ajeno") or 0),
        "feature_removido_con_hu": (kd.get("feature_removido_con_hu") or 0) + (kr.get("feature_removido_con_hu") or 0),
    }

    corte = max(dep.get("corte") or "", rama.get("corte") or "")
    consolidated = {
        "codigo": "419",
        "corte": corte,
        "generado": dep.get("generado") or rama.get("generado") or "",
        "archivo": f"Consolidado 419 (DEP + RAMA · {corte})",
        "epics": epics,
        "features": features,
        "hus": hus,
        "kpi": kpi_419,
    }

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(consolidated, f, ensure_ascii=False, indent=2)

    if os.path.exists(idx_path):
        with open(idx_path, "r", encoding="utf-8") as f:
            idx = json.load(f)
        idx.setdefault("proyectos", {})["419"] = {
            "corte": corte,
            "archivo": f"Consolidado 419 (DEP + RAMA · {corte})",
            "kpi": kpi_419,
        }
        with open(idx_path, "w", encoding="utf-8") as f:
            json.dump(idx, f, ensure_ascii=False, indent=2)


def filter_348(target_dir):
    """Filtra data_func/348.json para mantener únicamente las 2 Épicas de Certificación (Temáticos y CORE) solicitadas por PMO."""
    f348_path = os.path.join(target_dir, "data_func", "348.json")
    if not os.path.exists(f348_path):
        return
    with open(f348_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    target_epic_ids = {"539569", "539200"}
    epics = [e for e in (data.get("epics") or []) if str(e.get("i")) in target_epic_ids]
    features = [f for f in (data.get("features") or []) if str(f.get("ep")) in target_epic_ids]
    feat_ids = {str(f.get("i")) for f in features}
    hus = [h for h in (data.get("hus") or []) if str(h.get("f")) in feat_ids]

    n_hu = len(hus)
    n_hu_act = len([h for h in hus if h.get("a") != 0])
    term_global = sum(int(e.get("term") or 0) for e in epics)

    data["epics"] = epics
    data["features"] = features
    data["hus"] = hus
    data["kpi"] = {
        "n_hu": n_hu,
        "n_hu_activas": n_hu_act,
        "hu_sin_feature": 0,
        "n_feature": len(features),
        "n_epic": len(epics),
        "n_feature_con_hu": len(features),
        "feature_sin_hu": 0,
        "hu_omitidas": 0,
        "pct_global": 0.7380,
        "term_global": term_global,
        "feature_sin_frente": 0,
        "hu_sin_frente": 0,
        "feature_100_sin_cerrar": 0,
        "feature_estado_ajeno": 0,
        "feature_removido_con_hu": 0,
    }
    with open(f348_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    idx_path = os.path.join(target_dir, "data_func.json")
    if os.path.exists(idx_path):
        with open(idx_path, "r", encoding="utf-8") as f:
            idx = json.load(f)
        if "348" in idx.get("proyectos", {}):
            idx["proyectos"]["348"]["kpi"] = data["kpi"]
        with open(idx_path, "w", encoding="utf-8") as f:
            json.dump(idx, f, ensure_ascii=False, indent=2)


def filter_421(target_dir):
    """Filtra data_func/421.json para excluir funcionalidades atadas a las épicas 'Funcionalidades Transversales'
    y 'Automatización QA Balu', dejando únicamente los 2 Frentes de Producto (Afiliaciones y Novedades, Sistema de Recaudo y Cartera)."""
    f421_path = os.path.join(target_dir, "data_func", "421.json")
    if not os.path.exists(f421_path):
        return
    with open(f421_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    excluded_epics = ["funcionalidades transversales", "automatización_qa balu", "automatizacion_qa balu"]
    valid_epics = [
        e for e in (data.get("epics") or [])
        if not any(ex in str(e.get("t") or "").strip().lower() for ex in excluded_epics)
    ]
    valid_epic_ids = {str(e.get("i")) for e in valid_epics}
    valid_features = [
        f for f in (data.get("features") or [])
        if str(f.get("ep")) in valid_epic_ids
        and not any(ex in str(f.get("ept") or "").strip().lower() for ex in excluded_epics)
    ]
    valid_feat_ids = {str(f.get("i")) for f in valid_features}
    valid_hus = [
        h for h in (data.get("hus") or [])
        if str(h.get("f")) in valid_feat_ids
    ]

    n_hu = len(valid_hus)
    n_hu_act = len([h for h in valid_hus if h.get("a") != 0])
    term_global = sum(1 for h in valid_hus if (h.get("p") == "EN PRODUCCIÓN" or (h.get("v") is not None and h.get("v") >= 0.999)))

    data["epics"] = valid_epics
    data["features"] = valid_features
    data["hus"] = valid_hus
    data["kpi"] = {
        "n_hu": n_hu,
        "n_hu_activas": n_hu_act,
        "hu_sin_feature": 0,
        "n_feature": len(valid_features),
        "n_epic": len(valid_epics),
        "n_feature_con_hu": sum(1 for f in valid_features if (f.get("n", 0) or 0) > 0),
        "feature_sin_hu": sum(1 for f in valid_features if (f.get("n", 0) or 0) == 0),
        "hu_omitidas": sum(1 for h in valid_hus if h.get("a") == 0),
        "pct_global": round(sum((f.get("pct", 0) or 0) * (f.get("n", 0) or 0) for f in valid_features) / sum(f.get("n", 0) or 0 for f in valid_features), 4) if valid_features else 0.0,
        "term_global": term_global,
        "feature_sin_frente": 0,
        "hu_sin_frente": 0,
        "feature_100_sin_cerrar": sum(1 for f in valid_features if (f.get("pct") or 0) >= 0.999 and not str(f.get("e", "")).startswith("4")),
        "feature_estado_ajeno": 0,
        "feature_removido_con_hu": 0,
    }

    with open(f421_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    idx_path = os.path.join(target_dir, "data_func.json")
    if os.path.exists(idx_path):
        with open(idx_path, "r", encoding="utf-8") as f:
            idx = json.load(f)
        if "421" in idx.get("proyectos", {}):
            idx["proyectos"]["421"]["kpi"] = data["kpi"]
            idx["proyectos"]["421"]["archivo"] = "Azure DevOps · 56 Funcionalidades de Producto (2 Frentes)"
        with open(idx_path, "w", encoding="utf-8") as f:
            json.dump(idx, f, ensure_ascii=False, indent=2)


def main():
    home = str(Path.home())
    src_patterns = [
        os.path.join(home, "Documents", "Optimizaci*n y Control", "tableros de proyectos", "web"),
        os.path.join(home, "Documents", "Optimizaci*n y Control", "tableros-front", "web"),
    ]
    src_web = None
    for pat in src_patterns:
        matches = glob.glob(pat)
        if matches and os.path.exists(matches[0]):
            src_web = matches[0]
            break

    if not src_web:
        print("ERROR: No se encontró la carpeta web del repositorio Tableros.")
        return

    src_web, tmp_dir = pull_latest_source(src_web)

    dest_dirs = [
        os.path.join(home, "Indicadores estra y tac"),
        os.path.join(home, "Documents", "PMO INDICADORES", "CMI"),
        os.path.join(home, "Downloads"),
    ]

    files_to_copy = ["data_func.json", "data_453_cpe.json", "data_rqc.json"]
    dirs_to_copy = ["data_func"]

    print(f"Origen de datos: {src_web}")
    for d in dest_dirs:
        if not os.path.exists(d):
            continue
        print(f"Sincronizando hacia: {d}")
        for f in files_to_copy:
            s = os.path.join(src_web, f)
            target = os.path.join(d, f)
            if os.path.exists(s):
                shutil.copy2(s, target)
                print(f"  -> {f} ({os.path.getsize(target)} bytes)")
        for folder in dirs_to_copy:
            s = os.path.join(src_web, folder)
            target = os.path.join(d, folder)
            if os.path.exists(s):
                if os.path.exists(target):
                    shutil.rmtree(target)
                shutil.copytree(s, target)
                print(f"  -> {folder}/ ({len(os.listdir(target))} archivos)")
        build_consolidated_419(d)
        # 18-dic-2026 (decisión del usuario): sin recortes por proyecto; se mide todo lo no removido de Azure.
        # filter_348(d) y filter_421(d) quedan desactivados.
        # Asegurar que data_func/453.json exista en la carpeta correspondiente replicando data_453_cpe.json
        cpe_src = os.path.join(d, "data_453_cpe.json")
        f453_dest = os.path.join(d, "data_func", "453.json")
        if os.path.exists(cpe_src):
            shutil.copy2(cpe_src, f453_dest)

    if tmp_dir:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    print("Sincronización completada con éxito.")
    # Estructura vigente de Azure (épicas y funcionalidades sin HU) para alinear el árbol (PMO 09-dic-2026)
    try:
        import pull_estructura_azure
        pull_estructura_azure.main()
    except Exception as e:
        print(f"Aviso: No se pudo leer la estructura de Azure DevOps: {e}")
    try:
        import enrich_func_cmi
        print("Ejecutando enriquecimiento CMI de indicadores...")
        enrich_func_cmi.main()
    except Exception as e:
        print(f"Aviso: No se pudo ejecutar el enriquecimiento CMI: {e}")

    # Regenerar textos estáticos del HTML (callouts, op base, fechas de corte) desde los JSON
    try:
        import actualizar_callouts
        actualizar_callouts.main()
    except Exception as e:
        print(f"Aviso: No se pudieron regenerar los callouts del tablero: {e}")


if __name__ == "__main__":
    main()
