"""
Estructura vigente de Azure DevOps (Epics y Features con su Parent y estado) para alinear el árbol del CMI.

El árbol Frente -> Funcionalidad -> HU que publica Tableros se arma subiendo desde las HU exportadas, así que
una Épica o Feature SIN HU nunca aparece (p. ej. 355: 416_Gestión Proyecto, 416_Arandas). Este script lee
la estructura directo de la API (WIQL + workitemsbatch) y la deja en estructura_azure.json; enrich_func_cmi.py
la usa para completar el árbol (decisión PMO 09-dic-2026: la información debe quedar alineada a Azure).

Credenciales: ~/.azdo.env (AZDO_BASE, AZDO_PAT y, para 005, AZDO_PAT_3TCAPITALCO).
Mapa de proyectos: datos/config/azure_proyectos.csv del repo Tableros (origin/main).
Si la API falla, se conserva el último estructura_azure.json.
"""
import base64
import csv
import io
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

F_INI, F_FIN = "Microsoft.VSTS.Scheduling.StartDate", "Microsoft.VSTS.Scheduling.TargetDate"


def _dia(iso):
    """ISO de Azure -> AAAA-MM-DD en día de Colombia (T00:00:00Z se toma tal cual; otra hora, UTC-5)."""
    if not iso:
        return ""
    s = str(iso)
    try:
        d = datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return s[:10]
    if (d.hour, d.minute, d.second) == (0, 0, 0):
        return d.strftime("%Y-%m-%d")
    return (d - timedelta(hours=5)).strftime("%Y-%m-%d")


def _historial(base, pat, p):
    """Historial de Start/Target Date de TODAS las Features del proyecto (reporting/workitemrevisions,
    pocas llamadas por lotes). Devuelve {id: [[fecha_cambio, campo, anterior, nuevo, autor], ...]}."""
    campos = f"System.Id,System.Rev,System.ChangedDate,System.ChangedBy,{F_INI},{F_FIN}"
    url = f"{base}/{p}/_apis/wit/reporting/workitemrevisions?fields={campos}&types=Feature&api-version=7.1"
    revs, tok = [], None
    while True:
        j = _req(url + (f"&continuationToken={urllib.parse.quote(tok)}" if tok else ""), pat)
        revs += j.get("values", [])
        if j.get("isLastBatch") or not j.get("continuationToken"):
            break
        tok = j["continuationToken"]
    revs.sort(key=lambda r: (r["id"], r.get("rev", 0)))
    out, prev = {}, {}
    for r in revs:
        f = r.get("fields") or {}
        fid = str(r["id"])
        ant = prev.get(fid, {"Inicio": "", "Compromiso": ""})
        act = {"Inicio": _dia(f.get(F_INI)), "Compromiso": _dia(f.get(F_FIN))}
        for campo in ("Inicio", "Compromiso"):
            if act[campo] != ant[campo]:
                quien = str(f.get("System.ChangedBy") or "").split("<")[0].strip()
                out.setdefault(fid, []).append([_dia(f.get("System.ChangedDate")) if f.get("System.ChangedDate") else "",
                                                campo, ant[campo], act[campo], quien])
        prev[fid] = act
    return out

CMI_DIR = os.path.dirname(os.path.abspath(__file__))
SALIDA = os.path.join(CMI_DIR, "estructura_azure.json")
HISTORIAL = os.path.join(CMI_DIR, "historial_fechas.json")
CAMPOS = ["System.Id", "System.Title", "System.State", "System.WorkItemType", "System.Parent", "System.AssignedTo"]
# Tipos que el CMI cuenta como HU (decisión PMO 09-dic-2026: incorporar las HU vigentes que no trae el export)
TIPOS_HU = ("User Story", "Product Backlog Item", "Historia Técnica", "Entregable Documental")


def _env():
    env = {}
    ruta = os.path.expanduser("~/.azdo.env")
    if os.path.exists(ruta):
        for line in open(ruta, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.replace("export ", "").strip()] = v.strip().strip('"').strip("'")
    return env


def _req(url, pat, body=None):
    h = {"Authorization": "Basic " + base64.b64encode((":" + pat).encode()).decode(),
         "Content-Type": "application/json"}
    r = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                               headers=h, method="POST" if body is not None else "GET")
    with urllib.request.urlopen(r, timeout=120) as f:
        return json.load(f)


def _proyectos():
    sys.path.insert(0, CMI_DIR)
    from build_fechas_feature import repo_tableros, _git
    repo = repo_tableros()
    txt = subprocess.run([_git(), "-C", repo, "show", "origin/main:datos/config/azure_proyectos.csv"],
                         capture_output=True).stdout.decode("utf-8-sig")
    return [r for r in csv.DictReader(io.StringIO(txt), delimiter=";")
            if (r.get("Activo") or "").strip().lower() in ("si", "sí")]


def main():
    env = _env()
    previo = {}
    if os.path.exists(SALIDA):
        previo = json.load(open(SALIDA, encoding="utf-8")).get("proyectos", {})
    out, hist = {}, {}
    hist_previo = json.load(open(HISTORIAL, encoding="utf-8")).get("proyectos", {}) if os.path.exists(HISTORIAL) else {}
    for r in _proyectos():
        cod, proj = r["Codigo"].strip(), r["Proyecto_Azure"].strip()
        base = (r.get("Organizacion_Base") or "").strip().rstrip("/") or env.get("AZDO_BASE", "").rstrip("/")
        pat = env.get((r.get("Secreto_PAT") or "").strip() or "AZDO_PAT")
        try:
            p = urllib.parse.quote(proj, safe="")
            wiql = (f"SELECT [System.Id] FROM WorkItems WHERE [System.TeamProject] = '{proj.replace(chr(39), chr(39) * 2)}' "
                    "AND [System.WorkItemType] IN ('Epic','Feature')")
            ids = [w["id"] for w in _req(f"{base}/{p}/_apis/wit/wiql?api-version=7.1", pat, {"query": wiql})["workItems"]]
            items = []
            for i in range(0, len(ids), 200):
                items += [w["fields"] for w in _req(f"{base}/_apis/wit/workitemsbatch?api-version=7.1", pat,
                                                    {"ids": ids[i:i + 200], "fields": CAMPOS, "errorPolicy": "omit"})["value"]]
            tipos = ",".join("'" + t + "'" for t in TIPOS_HU)
            wiql = (f"SELECT [System.Id] FROM WorkItems WHERE [System.TeamProject] = '{proj.replace(chr(39), chr(39) * 2)}' "
                    f"AND [System.WorkItemType] IN ({tipos}) AND [System.Parent] <> ''")
            try:
                ids = [w["id"] for w in _req(f"{base}/{p}/_apis/wit/wiql?api-version=7.1", pat, {"query": wiql})["workItems"]]
            except Exception:   # algunos procesos no aceptan el filtro por Parent vacío
                ids = [w["id"] for w in _req(f"{base}/{p}/_apis/wit/wiql?api-version=7.1", pat,
                                             {"query": wiql.split(" AND [System.Parent]")[0]})["workItems"]]
            for i in range(0, len(ids), 200):
                items += [w["fields"] for w in _req(f"{base}/_apis/wit/workitemsbatch?api-version=7.1", pat,
                                                    {"ids": ids[i:i + 200], "fields": CAMPOS, "errorPolicy": "omit"})["value"]]

            def _quien(v):
                return (v.get("displayName") if isinstance(v, dict) else str(v or "").split("<")[0].strip()) or ""
            out[cod] = [{"i": str(x["System.Id"]), "t": x.get("System.Title", ""), "e": x.get("System.State", ""),
                         "w": x["System.WorkItemType"], "p": str(x.get("System.Parent") or ""),
                         **({"r": _quien(x.get("System.AssignedTo"))} if x["System.WorkItemType"] in TIPOS_HU else {})}
                        for x in items]
        except Exception as e:
            print(f"  [{cod}] Aviso: no se pudo leer la estructura de Azure ({type(e).__name__}); se usa la anterior")
            if cod in previo:
                out[cod] = previo[cod]
        try:
            hist[cod] = _historial(base, pat, urllib.parse.quote(proj, safe=""))
        except Exception as e:
            print(f"  [{cod}] Aviso: no se pudo leer el historial de fechas ({type(e).__name__}); se usa el anterior")
            if cod in hist_previo:
                hist[cod] = hist_previo[cod]
    json.dump({"generado": datetime.now().strftime("%Y-%m-%d %H:%M"), "proyectos": out},
              open(SALIDA, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump({"generado": datetime.now().strftime("%Y-%m-%d %H:%M"), "proyectos": hist},
              open(HISTORIAL, "w", encoding="utf-8"), ensure_ascii=False)
    n_mov = sum(1 for c in hist.values() for ch in c.values()
                if any(x[1] == "Compromiso" and x[2] for x in ch))
    print(f"Historial de fechas: {sum(len(c) for c in hist.values())} Features con fechas · {n_mov} con compromiso movido alguna vez")
    print(f"Estructura Azure: {len(out)} proyectos · "
          + " · ".join(f"{c} {sum(1 for x in v if x['w'] == 'Epic')}E/{sum(1 for x in v if x['w'] == 'Feature')}F/"
                       f"{sum(1 for x in v if x['w'] in TIPOS_HU)}HU"
                       for c, v in sorted(out.items())))


if __name__ == "__main__":
    main()
