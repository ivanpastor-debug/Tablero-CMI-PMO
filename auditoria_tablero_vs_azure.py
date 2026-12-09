"""
Auditoría exhaustiva: lo que muestra el Tablero CMI vs lo que hay HOY en Azure DevOps.

Compara, proyecto por proyecto, Épicas, Funcionalidades (Features / CU) e HU:
  - existencia (falta en el tablero / sobra en el tablero / removido en Azure)
  - padre (épica de la feature, feature de la HU, foco del CU en 453)
  - estado (estado del tablero vs estado actual en Azure)
  - fecha de compromiso de la feature (data_fechas.json vs Target Date actual en Azure)
y revisa la consistencia de los consolidados (419 = DEP + RAMA, POS = 355 + 416).

Fuentes: estructura_azure.json (correr antes pull_estructura_azure.py), data_func/*.json, data_453_cpe.json,
data_fechas.json y la API de Azure (Start/Target Date de las Features).
Salida: Auditoria_Tablero_vs_Azure_<AAAAMMDD>.xlsx en CMI/ (Resumen con fórmulas, Detalle, Hallazgos).
Uso: python auditoria_tablero_vs_azure.py
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.parse

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

CMI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, CMI)
import pull_estructura_azure as P  # noqa: E402

ALCANCE_RECORTADO = {"348", "421"}          # alcance PMO acotado a propósito (enrich_func_cmi.py)
TIPOS_HU = set(P.TIPOS_HU)
HOY = dt.date.today()


def es_removido(e):
    return str(e or "").strip().lower().startswith(("x", "removed", "removid"))


def norm(t):
    return re.sub(r"\s+", " ", str(t or "")).strip()


def fecha_az(v):
    if not v:
        return ""
    v = str(v)
    if v.endswith("T00:00:00Z"):
        return v[:10]
    try:
        d = dt.datetime.fromisoformat(v.replace("Z", "+00:00")) - dt.timedelta(hours=5)
        return d.date().isoformat()
    except ValueError:
        return v[:10]


def fechas_azure(cods_ids):
    """Target/Start Date actuales de las Features, por proyecto."""
    env = P._env()
    out = {}
    cfg = {r["Codigo"].strip(): r for r in P._proyectos()}
    for cod, ids in cods_ids.items():
        r = cfg.get(cod)
        if not r or not ids:
            continue
        base = (r.get("Organizacion_Base") or "").strip().rstrip("/") or env.get("AZDO_BASE", "").rstrip("/")
        pat = env.get((r.get("Secreto_PAT") or "").strip() or "AZDO_PAT")
        ids = sorted(ids, key=int)
        try:
            for i in range(0, len(ids), 200):
                res = P._req(f"{base}/_apis/wit/workitemsbatch?api-version=7.1", pat,
                             {"ids": [int(x) for x in ids[i:i + 200]], "errorPolicy": "omit",
                              "fields": ["System.Id", "Microsoft.VSTS.Scheduling.TargetDate",
                                         "Microsoft.VSTS.Scheduling.StartDate"]})["value"]
                for w in res:
                    if not w:
                        continue
                    f = w["fields"]
                    out[str(f["System.Id"])] = (fecha_az(f.get("Microsoft.VSTS.Scheduling.StartDate")),
                                                fecha_az(f.get("Microsoft.VSTS.Scheduling.TargetDate")))
        except Exception as e:  # noqa: BLE001
            print(f"  [{cod}] Aviso: no se pudieron leer las fechas ({type(e).__name__})")
    return out


def consulta_ids(cod, ids):
    """Tipo, estado, padre y proyecto actuales de IDs que no están en la estructura (para clasificar 'sobrantes')."""
    env = P._env()
    r = {x["Codigo"].strip(): x for x in P._proyectos()}.get(cod)
    if not r or not ids:
        return {}
    base = (r.get("Organizacion_Base") or "").strip().rstrip("/") or env.get("AZDO_BASE", "").rstrip("/")
    pat = env.get((r.get("Secreto_PAT") or "").strip() or "AZDO_PAT")
    out = {}
    ids = [int(i) for i in ids if str(i).isdigit()]
    try:
        for i in range(0, len(ids), 200):
            for w in P._req(f"{base}/_apis/wit/workitemsbatch?api-version=7.1", pat,
                            {"ids": ids[i:i + 200], "errorPolicy": "omit",
                             "fields": ["System.Id", "System.WorkItemType", "System.State", "System.Parent",
                                        "System.TeamProject"]})["value"]:
                if w:
                    f = w["fields"]
                    out[str(f["System.Id"])] = (f["System.WorkItemType"], f["System.State"],
                                                str(f.get("System.Parent") or ""), f["System.TeamProject"])
    except Exception as e:  # noqa: BLE001
        print(f"  [{cod}] Aviso: no se pudieron consultar IDs ({type(e).__name__})")
    return out


def main():
    est = json.load(open(os.path.join(CMI, "estructura_azure.json"), encoding="utf-8"))
    AZ = est["proyectos"]
    fechas = json.load(open(os.path.join(CMI, "data_fechas.json"), encoding="utf-8"))["f"]
    cpe = json.load(open(os.path.join(CMI, "data_453_cpe.json"), encoding="utf-8"))
    det, res = [], []

    def add(cod, nivel, tipo, i, t, tab, az, esperado, nota):
        det.append([cod, nivel, tipo, int(i) if str(i).isdigit() else str(i), norm(t)[:120], tab, az,
                    "Sí" if esperado else "No", nota])

    # ── Tablero por proyecto (formato común) ──
    tab = {}
    for cod in sorted(AZ):
        if cod == "453":
            cus = cpe["cus"]
            tab[cod] = {
                "corte": cpe.get("corte"),
                "E": {},
                "F": {c["i"]: {"t": c["t"], "e": c.get("e"), "p": (c.get("fs") or [""])[0]} for c in cus},
                "H": {h["i"]: {"t": h["t"], "e": h.get("e"), "p": h.get("cu")} for h in cpe["hus"]},
            }
            continue
        p = os.path.join(CMI, "data_func", f"{cod}.json")
        if not os.path.exists(p):
            continue
        d = json.load(open(p, encoding="utf-8"))
        tab[cod] = {
            "corte": d.get("corte"),
            "E": {e["i"]: {"t": e["t"]} for e in d["epics"] if not str(e["i"]).startswith("_")},
            "F": {f["i"]: {"t": f["t"], "e": f.get("e"), "p": f.get("ep")} for f in d["features"]},
            "H": {h["i"]: {"t": h["t"], "e": h.get("e"), "p": h.get("f")} for h in d["hus"]},
        }

    # Fechas actuales de Azure para todas las Features vigentes
    ids_f = {cod: [x["i"] for x in AZ[cod] if x["w"] == "Feature" and not es_removido(x["e"])] for cod in AZ}
    print("Leyendo Start/Target Date actuales de Azure…")
    faz = fechas_azure(ids_f)

    for cod in sorted(AZ):
        if cod not in tab:
            continue
        T = tab[cod]
        A = {x["i"]: x for x in AZ[cod]}
        aE = {i: x for i, x in A.items() if x["w"] == "Epic"}
        aF = {i: x for i, x in A.items() if x["w"] == "Feature"}
        aH = {i: x for i, x in A.items() if x["w"] in TIPOS_HU}
        recort = cod in ALCANCE_RECORTADO
        foco = {}
        if cod == "453":
            for i, x in aE.items():
                m = re.match(r"\s*FOCO\s*([A-D])", x["t"], re.I)
                if m:
                    foco[i] = m.group(1).upper()
        n0 = len(det)

        # ÉPICAS
        if cod != "453":
            for i, x in aE.items():
                if es_removido(x["e"]):
                    if i in T["E"]:
                        add(cod, "Épica", "Removida en Azure y visible en el tablero", i, x["t"], "Visible", x["e"], False,
                            "Debe salir del tablero (regla de removidas).")
                    continue
                if i not in T["E"]:
                    vivas = [f for f in aF.values() if f["p"] == i and not es_removido(f["e"])]
                    add(cod, "Épica", "Falta en el tablero", i, x["t"], "—", x["e"], recort,
                        "Alcance PMO recortado." if recort else f"{len(vivas)} features vigentes.")
            for i, e in T["E"].items():
                if i not in aE:
                    add(cod, "Épica", "Sobra en el tablero (no existe en Azure)", i, e["t"], "Visible", "—", False,
                        "No está en la estructura de Azure del proyecto.")

        # FEATURES / CU
        for i, x in aF.items():
            if es_removido(x["e"]):
                if i in T["F"]:
                    add(cod, "Funcionalidad", "Removida en Azure y visible en el tablero", i, x["t"], T["F"][i]["e"],
                        x["e"], False, "Debe salir del tablero con sus HU.")
                continue
            padre_az = aE.get(x["p"])
            if padre_az and es_removido(padre_az["e"]):
                continue
            if i not in T["F"]:
                add(cod, "Funcionalidad", "Falta en el tablero", i, x["t"], "—", x["e"], recort,
                    "Alcance PMO recortado." if recort else ("Sin épica padre en Azure." if not padre_az else
                                                              f"Épica {x['p']}."))
                continue
            tf = T["F"][i]
            if cod == "453":
                fz = foco.get(x["p"], "")
                if fz and tf["p"] != fz:
                    add(cod, "Funcionalidad", "Padre distinto (foco)", i, x["t"], f"Foco {tf['p']}", f"Foco {fz}", False,
                        "El foco del CU debe salir de su épica en Azure.")
            elif padre_az and tf["p"] != x["p"]:
                add(cod, "Funcionalidad", "Padre distinto (épica)", i, x["t"], tf["p"], x["p"], False,
                    "La épica del tablero no coincide con Azure.")
            if norm(tf["e"]) and norm(tf["e"]) != norm(x["e"]):
                add(cod, "Funcionalidad", "Estado distinto", i, x["t"], tf["e"], x["e"], True,
                    f"Export del corte {T['corte']}; Azure ya cambió. Se corrige con la corrida diaria.")
            # fechas de compromiso
            r = fechas.get(i)
            fa = faz.get(i)
            if r is not None and fa is not None:
                if (r.get("comp") or "") != (fa[1] or ""):
                    add(cod, "Funcionalidad", "Compromiso distinto", i, x["t"], r.get("comp") or "(vacío)",
                        fa[1] or "(vacío)", True, "Foto de fechas anterior al cambio en Azure; se toma en la próxima foto.")
        for i, f in T["F"].items():
            if i not in aF:
                add(cod, "Funcionalidad", "Sobra en el tablero (no existe en Azure)", i, f["t"], f["e"], "—", False,
                    "No está en la estructura de Azure del proyecto.")

        # HU
        for i, x in aH.items():
            if es_removido(x["e"]):
                if i in T["H"]:
                    add(cod, "HU", "Removida en Azure y visible en el tablero", i, x["t"], T["H"][i]["e"], x["e"], False,
                        "Debe excluirse de métricas.")
                continue
            pf = aF.get(x["p"])
            if not pf or es_removido(pf["e"]):
                continue           # HU sin Feature vigente: no entra al árbol por regla
            pe = aE.get(pf["p"])
            if pe and es_removido(pe["e"]):
                continue
            if i not in T["H"]:
                if x["p"] in T["F"]:
                    add(cod, "HU", "Falta en el tablero", i, x["t"], "—", x["e"], recort,
                        "Alcance PMO recortado." if recort else f"Su feature {x['p']} sí está en el tablero.")
                continue
            th = T["H"][i]
            if th["p"] != x["p"]:
                add(cod, "HU", "Padre distinto (feature)", i, x["t"], th["p"], x["p"], False,
                    "La HU cuelga de otra feature en Azure.")
            if norm(th["e"]) and norm(th["e"]) != norm(x["e"]):
                add(cod, "HU", "Estado distinto", i, x["t"], th["e"], x["e"], True,
                    f"Export del corte {T['corte']}; Azure ya cambió. Se corrige con la corrida diaria.")
        sob = [i for i in T["H"] if i not in aH]
        info = consulta_ids(cod, sob)
        for i in sob:
            h = T["H"][i]
            x = info.get(i)
            if not x:
                add(cod, "HU", "Sobra en el tablero (no existe en Azure)", i, h["t"], h["e"], "—", False,
                    "El ID no existe (o no es accesible) en Azure.")
            elif es_removido(x[1]):
                add(cod, "HU", "Removida en Azure y visible en el tablero", i, h["t"], h["e"], x[1], False,
                    "Debe excluirse de métricas.")
            elif not x[2] and not h["p"]:
                add(cod, "HU", "HU sin funcionalidad (igual en Azure)", i, h["t"], "Sin funcionalidad", f"{x[0]} sin padre",
                    True, "No tiene padre en Azure; el tablero la muestra aparte y NO suma al táctico/estratégico.")
            else:
                add(cod, "HU", "Padre distinto (feature)", i, h["t"], h["p"] or "Sin funcionalidad", x[2] or "sin padre",
                    False, f"{x[0]} · {x[1]} · padre en Azure {x[2] or '—'}.")

        vE = [x for x in aE.values() if not es_removido(x["e"])]
        vF = [x for x in aF.values() if not es_removido(x["e"])]
        def _f_vig(fid):
            if fid in aH:            # HU hija de otra HU: el export la suma a la Feature de su HU padre
                fid = aH[fid]["p"]
            f = aF.get(fid)
            if not f or es_removido(f["e"]):
                return False
            e = aE.get(f["p"])
            return not (e and es_removido(e["e"]))
        vH = [x for x in aH.values() if not es_removido(x["e"]) and _f_vig(x["p"])]
        tH = [h for h in T["H"].values() if h["p"]]
        res.append([cod, T["corte"], len(vE), len(T["E"]) if cod != "453" else len(foco), len(vF), len(T["F"]),
                    len(vH), len(tH), recort])
        print(f"  {cod:9} hallazgos: {len(det) - n0}")

    # ── Consistencia de consolidados ──
    cons = []
    for tot, partes in (("419", ["419-DEP", "419-RAMA"]), ("POS", ["355", "416"])):
        p = os.path.join(CMI, "data_func", f"{tot}.json")
        if not os.path.exists(p):
            continue
        d = json.load(open(p, encoding="utf-8"))
        ps = [json.load(open(os.path.join(CMI, "data_func", f"{c}.json"), encoding="utf-8")) for c in partes]
        for k, nom in (("features", "Funcionalidades"), ("hus", "HU")):
            a = {x["i"] for x in d[k]}
            b = set().union(*[{x["i"] for x in q[k]} for q in ps])
            cons.append([tot, " + ".join(partes), nom, len(a), len(b), len(a - b), len(b - a)])

    # ── Excel ──
    wb = Workbook()
    F = "Arial"
    H = Font(name=F, bold=True, color="FFFFFF", size=10)
    HF = PatternFill("solid", fgColor="1E3A8A")
    B = Font(name=F, size=10)
    BB = Font(name=F, size=10, bold=True)
    TH = Border(*(Side(style="thin", color="CBD5E1"),) * 4)

    def header(ws, row, cols, widths):
        for j, (c, w) in enumerate(zip(cols, widths), 1):
            x = ws.cell(row=row, column=j, value=c)
            x.font, x.fill, x.border = H, HF, TH
            x.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
            ws.column_dimensions[get_column_letter(j)].width = w
        ws.row_dimensions[row].height = 42

    wr = wb.active
    wr.title = "Resumen"
    wd = wb.create_sheet("Detalle")
    wc = wb.create_sheet("Consolidados")

    cd = ["Proyecto", "Nivel", "Hallazgo", "ID", "Título", "Tablero", "Azure (hoy)", "¿Esperado?", "Explicación"]
    header(wd, 1, cd, [10, 13, 34, 10, 55, 24, 24, 10, 60])
    for r, fila in enumerate(det, 2):
        for j, v in enumerate(fila, 1):
            c = wd.cell(row=r, column=j, value=v)
            c.font, c.border = B, TH
    wd.freeze_panes = "A2"
    wd.auto_filter.ref = f"A1:I{max(len(det) + 1, 2)}"
    n = max(len(det) + 1, 2)

    wr["A1"] = "Auditoría Tablero CMI vs Azure DevOps"
    wr["A1"].font = Font(name=F, bold=True, size=14)
    wr["A2"] = (f"Generado {dt.datetime.now():%Y-%m-%d %H:%M}. Azure leído por API en este momento; tablero = datos "
                "publicados. 'Esperado' = diferencia explicada por regla (alcance recortado) o por el desfase del corte "
                "diario (estados / fechas que cambiaron en Azure después del export).")
    wr["A2"].font = Font(name=F, size=9, italic=True)
    rc = ["Proyecto", "Corte export", "Épicas Azure", "Épicas tablero", "Features Azure", "Features tablero",
          "HU Azure (bajo Feature vigente)", "HU tablero (con funcionalidad)", "Faltan en tablero", "Sobran en tablero", "Removidas visibles", "Padre distinto",
          "Estado distinto", "Compromiso distinto", "HU sin funcionalidad (igual en Azure)", "Hallazgos NO esperados"]
    header(wr, 4, rc, [10, 11, 9, 9, 10, 10, 9, 9, 10, 10, 10, 10, 10, 11, 12, 12])
    D = "Detalle!$A$2:$A$" + str(n)
    C = "Detalle!$C$2:$C$" + str(n)
    for k, r in enumerate(res, 5):
        for j, v in enumerate(r[:8], 1):
            wr.cell(row=k, column=j, value=v)
        a = f"$A{k}"
        wr.cell(row=k, column=9, value=f'=COUNTIFS({D},{a},{C},"Falta*")')
        wr.cell(row=k, column=10, value=f'=COUNTIFS({D},{a},{C},"Sobra*")')
        wr.cell(row=k, column=11, value=f'=COUNTIFS({D},{a},{C},"Removida*")')
        wr.cell(row=k, column=12, value=f'=COUNTIFS({D},{a},{C},"Padre*")')
        wr.cell(row=k, column=13, value=f'=COUNTIFS({D},{a},{C},"Estado*")')
        wr.cell(row=k, column=14, value=f'=COUNTIFS({D},{a},{C},"Compromiso*")')
        wr.cell(row=k, column=15, value=f'=COUNTIFS({D},{a},{C},"HU sin funcionalidad*")')
        wr.cell(row=k, column=16, value=f'=COUNTIFS({D},{a},Detalle!$H$2:$H${n},"No")')
        for j in range(1, 17):
            c = wr.cell(row=k, column=j)
            c.font, c.border = B, TH
            if j > 2:
                c.alignment = Alignment(horizontal="center")
        if r[8]:
            wr.cell(row=k, column=2).value = f"{r[1]} (alcance PMO)"
    t = 5 + len(res)
    wr.cell(row=t, column=1, value="TOTAL")
    for j in range(3, 17):
        col = get_column_letter(j)
        wr.cell(row=t, column=j, value=f"=SUM({col}5:{col}{t - 1})")
    for j in range(1, 17):
        c = wr.cell(row=t, column=j)
        c.font, c.border = BB, TH
        c.fill = PatternFill("solid", fgColor="E2E8F0")
        if j > 2:
            c.alignment = Alignment(horizontal="center")
    wr.cell(row=t + 2, column=1, value="004 no tiene conexión API con Azure (solo export) y no se puede cruzar. "
                                         "453: 'Épicas' = épicas FOCO A–D de Azure vs focos del tablero.").font = Font(name=F, size=9, italic=True)
    wr.freeze_panes = "B5"

    header(wc, 1, ["Consolidado", "Partes", "Nivel", "En consolidado", "En las partes", "Solo en consolidado",
                   "Solo en partes"], [12, 18, 16, 14, 14, 14, 14])
    for r, fila in enumerate(cons, 2):
        for j, v in enumerate(fila, 1):
            c = wc.cell(row=r, column=j, value=v)
            c.font, c.border = B, TH

    out = os.path.join(CMI, f"Auditoria_Tablero_vs_Azure_{HOY:%Y%m%d}.xlsx")
    wb.save(out)
    json.dump({"det": det, "res": res, "cons": cons}, open(os.path.join(CMI, "auditoria_azure.json"), "w",
                                                             encoding="utf-8"), ensure_ascii=False)
    print(out)


if __name__ == "__main__":
    main()
