"""
Fechas de compromiso de las Features (Start Date / Target Date de Azure DevOps) -> Tablero CMI.

Fuente: repo Tableros (origin/main), capturado a diario por la GitHub Action
  datos/snapshots/<cod>/FechasFeature/FECHAS_FEATURE_<cod>_<AAAAMMDD>.csv   (foto del día)
  datos/snapshots/<cod>/FechasFeature/CAMBIOS_FECHAS_<cod>.csv              (bitácora de cambios)
y, para saber si una Feature está cerrada, las HU del último corte (web/data_func/<cod>.json y
web/data_453_cpe.json) evaluadas con la misma escala PMO del tablero (hu_escala_item).

Reglas (decisión PMO 07-dic-2026):
  - Línea base = primera foto desde el 09-dic-2026. Si una Feature no tenía compromiso ese día, su
    línea base es la primera fecha que se le asigne después (vacío -> fecha NO es reprogramación).
  - Feature CERRADA = todas sus HU activas en 100% (terminada / entregada / en producción), no el
    estado de la Feature en Azure.
  - Reprogramación = cambio del Compromiso (o del Inicio) después de la línea base.

Salida: data_fechas.json (lo lee el tablero) y build() devuelve la misma estructura para el Excel.
"""
import csv
import io
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

LINEA_BASE = "20261209"
UMBRAL_RELLENO = 0.60      # un mismo compromiso en >= 60% de las Features del proyecto ...
MIN_RELLENO = 5            # ... y en al menos 5 de ellas -> posible fecha de relleno
POR_VENCER_DIAS = 7
# Alertas de fechas de compromiso (decisión PMO 10-dic-2026, bitácora 103-105)
UMBRAL_ALTO, UMBRAL_CRITICO = 7, 15     # días calendario: aviso < 7 · alto 7-15 · crítico > 15
REPROG_CRITICO = 2                      # 2 o más reprogramaciones = crítico sin importar los días
CIERRES_FILE = "cierres_features.json"  # primera fecha en que el CMI vio cada Feature cerrada (todas sus HU al 100%)
HIST_ALERTAS_FILE = "alertas_historial.json"  # resumen diario por proyecto (alimenta el consolidado semanal)

HOME = str(Path.home())
CMI_DIR = os.path.dirname(os.path.abspath(__file__))

ESTADOS_CERRADOS_AZURE = ("3. entregado", "3. aprobado", "4. cerrado", "closed", "done", "resolved")

# Proyecto CMI -> códigos de captura Azure que lo componen
GRUPOS_CMI = {"419": ["419-DEP", "419-RAMA"], "POS": ["355", "416"]}


def _git():
    exe = os.path.join(HOME, "AppData", "Local", "Programs", "Git", "cmd", "git.exe")
    return exe if os.path.exists(exe) else "git"


def repo_tableros():
    import glob
    for pat in [os.path.join(HOME, "Documents", "Optimizaci*n y Control", "tableros de proyectos")]:
        m = glob.glob(pat)
        if m:
            return m[0]
    return None


def _show(repo, path):
    r = subprocess.run([_git(), "-C", repo, "show", f"origin/main:{path}"], capture_output=True)
    if r.returncode != 0:
        return None
    return r.stdout.decode("utf-8-sig", errors="replace")


def _csv(txt):
    return list(csv.DictReader(io.StringIO(txt), delimiter=";")) if txt else []


def _d(s):
    s = (s or "").strip()[:10]
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except ValueError:
        return None


def _ymd(s):
    return re.sub(r"\D", "", s or "")[:8]


def _iso(ymd):
    return f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:]}"


def build(repo=None, cmi_dir=CMI_DIR, fetch=False):
    repo = repo or repo_tableros()
    if fetch:
        subprocess.run([_git(), "-C", repo, "-c", "fetch.unpackLimit=1000000", "fetch", "-q", "origin", "main"],
                       check=False, timeout=300)
    sys.path.insert(0, CMI_DIR)
    from enrich_func_cmi import hu_escala_item

    ls = subprocess.run([_git(), "-C", repo, "ls-tree", "-r", "--name-only", "origin/main", "datos/snapshots/"],
                        capture_output=True).stdout.decode("utf-8", errors="replace").splitlines()
    fotos = defaultdict(list)       # cod -> [(ymd, path)]
    bitacoras = {}
    for p in ls:
        m = re.search(r"datos/snapshots/([^/]+)/FechasFeature/FECHAS_FEATURE_[^/]+_(\d{8})\.csv$", p)
        if m:
            fotos[m.group(1)].append((m.group(2), p))
        m = re.search(r"datos/snapshots/([^/]+)/FechasFeature/CAMBIOS_FECHAS_[^/]+\.csv$", p)
        if m:
            bitacoras[m.group(1)] = p
    for c in fotos:
        fotos[c].sort()

    # HU del último corte (sin filtros CMI) para cerrar la Feature por HU
    hus_por_feat, epic_tit, cu_info = defaultdict(list), {}, {}
    for cod in fotos:
        if cod == "453":
            j = json.loads(_show(repo, "web/data_453_cpe.json") or "{}")
            for h in j.get("hus") or []:
                if h.get("cu"):
                    hus_por_feat[str(h["cu"])].append(h)
            for cu in j.get("cus") or []:
                cu_info[str(cu["i"])] = cu
            continue
        j = json.loads(_show(repo, f"web/data_func/{cod}.json") or "{}")
        for e in j.get("epics") or []:
            epic_tit[str(e.get("i"))] = e.get("t") or ""
        for h in j.get("hus") or []:
            if h.get("f"):
                hus_por_feat[str(h["f"])].append(h)

    # Features que el CMI mide hoy (tras los filtros de 348 / 421 y el modelo de focos de 453)
    en_cmi = set()
    for fn in os.listdir(os.path.join(cmi_dir, "data_func")):
        if not fn.endswith(".json") or fn in ("453.json",):
            continue
        try:
            jj = json.load(open(os.path.join(cmi_dir, "data_func", fn), encoding="utf-8"))
        except Exception:
            continue
        en_cmi.update(str(f.get("i")) for f in jj.get("features") or [])
    try:
        cpe = json.load(open(os.path.join(cmi_dir, "data_453_cpe.json"), encoding="utf-8"))
        en_cmi.update(str(c.get("i")) for c in cpe.get("cus") or [])
        foco_cu = {str(c["i"]): ",".join(c.get("fs") or []) for c in cpe.get("cus") or []}
    except Exception:
        foco_cu = {}

    # Historial completo de Start/Target Date desde Azure (pull_estructura_azure.py · revisiones de la Feature)
    historial = {}
    p_hist = os.path.join(cmi_dir, "historial_fechas.json")
    if os.path.exists(p_hist):
        for c_h, feats_h in json.load(open(p_hist, encoding="utf-8")).get("proyectos", {}).items():
            historial.update(feats_h)

    salida = {"generado": datetime.now().strftime("%Y-%m-%d %H:%M"), "linea_base": _iso(LINEA_BASE),
              "reglas": {"relleno": f">= {int(UMBRAL_RELLENO*100)}% de las Features con el mismo compromiso (min {MIN_RELLENO})",
                         "por_vencer_dias": POR_VENCER_DIAS},
              "proyectos": {}, "f": {}, "cambios": []}
    filas_excel = defaultdict(list)
    titulos = {}

    for cod, lista in sorted(fotos.items()):
        vig_ymd, vig_path = lista[-1]
        hoy = _d(_iso(vig_ymd))
        actual = _csv(_show(repo, vig_path))
        posteriores = [(y, p) for y, p in lista if y >= LINEA_BASE]
        lb_disp = bool(posteriores)
        # historial de cada Feature desde la línea base
        hist = defaultdict(list)    # id -> [(ymd, ini, comp)]
        for y, p in posteriores:
            filas = actual if p == vig_path else _csv(_show(repo, p))
            for r in filas:
                hist[r["ID"]].append((y, r["Inicio"], r["Compromiso"]))

        comp_vig = [r["Compromiso"] for r in actual
                    if r["Compromiso"] and not r["Estado"].lower().startswith(("x", "removed"))]
        relleno = set()
        if comp_vig:
            val, n = Counter(comp_vig).most_common(1)[0]
            if n >= MIN_RELLENO and n / len(comp_vig) >= UMBRAL_RELLENO:
                relleno.add(val)

        for r in actual:
            fid = r["ID"]
            est_az = r["Estado"].strip()
            removida = est_az.lower().startswith(("x", "removed"))
            ini, comp, real = r["Inicio"], r["Compromiso"], r["Entrega Real"]
            hs = hus_por_feat.get(fid, [])
            esc = [hu_escala_item(h) for h in hs]
            esc = [e for e in esc if e is not None]
            n_hu, n_term = len(esc), sum(1 for e in esc if e >= 0.999)
            tact = round(sum(esc) / n_hu, 4) if n_hu else None
            cerrada = n_hu > 0 and n_term == n_hu
            avance = any(e > 0 for e in esc)

            # línea base y reprogramaciones
            lb_ini = lb_comp = None
            rp_comp = rp_ini = 0
            prev_i = prev_c = None
            for y, i_, c_ in hist.get(fid, []):
                if lb_comp is None and c_:
                    lb_comp = c_
                if lb_ini is None and i_:
                    lb_ini = i_
                if prev_c and c_ != prev_c:
                    rp_comp += 1
                if prev_i and i_ != prev_i:
                    rp_ini += 1
                prev_c, prev_i = c_, i_   # borrar una fecha cuenta; volver a llenarla desde vacío no
            gap = (_d(comp) - _d(lb_comp)).days if (comp and lb_comp and _d(comp) and _d(lb_comp)) else None
            # eventos de reprogramación del compromiso (foto a foto) y fecha en que se fijó su línea base
            evs, prev_c2, lb_y = [], None, None
            for y, i_, c_ in hist.get(fid, []):
                if lb_y is None and c_:
                    lb_y = y
                if prev_c2 and c_ != prev_c2:
                    dlt = (_d(c_) - _d(prev_c2)).days if (_d(c_) and _d(prev_c2)) else None
                    evs.append([_iso(y), prev_c2, c_ or "", dlt])
                prev_c2 = c_
            primera_foto = posteriores[0][0] if posteriores else None
            titulos[fid] = r["Titulo"]

            dc = _d(comp)
            if removida:
                estado, dias = "removida", None
            elif cerrada:
                estado, dias = "cerrada", None
            elif not comp:
                estado, dias = "sin_compromiso", None
            elif dc < hoy:
                estado, dias = "vencida", (hoy - dc).days
            elif (dc - hoy).days <= POR_VENCER_DIAS:
                estado, dias = "por_vencer", (dc - hoy).days
            else:
                estado, dias = "en_plazo", (dc - hoy).days

            casos = []
            if removida:
                casos.append("REMOVIDA")
            else:
                if not ini and not comp:
                    casos.append("SIN_FECHAS")
                elif ini and not comp:
                    casos.append("SOLO_INICIO")
                elif comp and not ini:
                    casos.append("SOLO_COMPROMISO")
                if ini and comp and _d(ini) and dc and dc < _d(ini):
                    casos.append("FIN_ANTES_DE_INICIO")
                if estado == "vencida":
                    casos.append("VENCIDA_ABIERTA")
                if comp and comp in relleno:
                    casos.append("POSIBLE_FECHA_RELLENO")
                if n_hu == 0:
                    casos.append("SIN_HU")
                az_cerr = est_az.lower().startswith(ESTADOS_CERRADOS_AZURE)
                if az_cerr and n_hu and not cerrada:
                    casos.append("CERRADA_AZURE_CON_HU_PENDIENTES")
                if cerrada and not az_cerr:
                    casos.append("HU_TERMINADAS_FEATURE_ABIERTA")
                if ini and _d(ini) and _d(ini) > hoy and avance:
                    casos.append("INICIO_FUTURO_CON_AVANCE")
                if not r["Parent"].strip():
                    casos.append("SIN_EPICA")
                if rp_comp or rp_ini:
                    casos.append("REPROGRAMADA")
                if any(x[1] == "Compromiso" for x in movs):
                    casos.append("COMPROMISO_MOVIDO_HISTORICO")
                if cerrada and not comp:
                    casos.append("CERRADA_SIN_FECHAS")
            if fid not in en_cmi:
                casos.append("FUERA_MEDICION_CMI")

            # compromiso ORIGINAL (primera fecha que tuvo en Azure) y movimientos de fechas ya asignadas
            hh = historial.get(fid, [])
            o_comp = next((x[3] for x in hh if x[1] == "Compromiso" and x[3]), None) or comp or None
            o_ini = next((x[3] for x in hh if x[1] == "Inicio" and x[3]), None) or ini or None
            movs = [x for x in hh if x[2]]          # cambio de una fecha que ya existía (incluye borrarla)
            gap_o = (_d(comp) - _d(o_comp)).days if (comp and o_comp and _d(comp) and _d(o_comp)) else None
            reg = {"c": cod, "ini": ini, "comp": comp, "real": real, "lb_ini": lb_ini, "lb_comp": lb_comp,
                   "o_ini": o_ini, "o_comp": o_comp, "gap_o": gap_o,
                   "mov": sum(1 for x in movs if x[1] == "Compromiso"), "movi": sum(1 for x in movs if x[1] == "Inicio"),
                   "h": movs[-12:],
                   "gap": gap, "rp": rp_comp, "rpi": rp_ini, "est": estado, "dias": dias,
                   "hu": n_hu, "hut": n_term, "tact": tact, "casos": casos,
                   "ev": evs, "lb_post": bool(lb_y and primera_foto and lb_y > primera_foto), "foto": _iso(vig_ymd)}
            salida["f"][fid] = reg
            parent = r["Parent"].strip()
            filas_excel[cod].append({
                "ID": fid, "Titulo": r["Titulo"], "Estado Azure": est_az, "Parent": parent,
                "Epica": (cu_info.get(fid, {}).get("ei") if cod == "453" else epic_tit.get(parent, "")) or "",
                "Foco": foco_cu.get(fid, "") if cod == "453" else "",
                "Iteracion": r["Iteration Path"].split("\\")[-1] if r["Iteration Path"] else "",
                "Asignado": re.sub(r"\s*<.*?>", "", r["Asignado"]), "Inicio": _d(ini), "Compromiso": dc,
                "Entrega Real": _d(real), "LB Compromiso": _d(lb_comp), "Reprog": rp_comp, "Reprog Inicio": rp_ini,
                "Original Compromiso": _d(o_comp), "Original Inicio": _d(o_ini),
                "Movidas Compromiso": sum(1 for x in movs if x[1] == "Compromiso"), "Historial": movs,
                "HU": n_hu, "HU 100%": n_term, "Tactico": tact, "Estado compromiso": estado,
                "En CMI": fid in en_cmi, "Casos": casos, "Modificada por": re.sub(r"\s*<.*?>", "", r["Modificada por"]),
            })

        # bitácora (solo cambios desde la línea base, sin contar la primera asignación vacío -> fecha)
        for b in _csv(_show(repo, bitacoras[cod])) if cod in bitacoras else []:
            if _ymd(b.get("Detectado_En_Captura")) >= LINEA_BASE and (b.get("Anterior") or "").strip():
                salida["cambios"].append({"cod": cod, **b})

        salida["proyectos"][cod] = {"foto": _iso(vig_ymd), "lb_disponible": lb_disp,
                                    "relleno": sorted(relleno)}

    # resúmenes por proyecto CMI (solo Features en medición CMI)
    def resumen(cods):
        regs = [(fid, r) for fid, r in salida["f"].items() if r["c"] in cods and fid in en_cmi]
        vig = [r for _, r in regs if r["est"] != "removida"]
        abiertas = [r for r in vig if r["est"] != "cerrada"]
        c = Counter(r["est"] for r in vig)
        return {"n": len(vig), "cerradas": c["cerrada"], "abiertas": len(abiertas),
                "con_fechas": sum(1 for r in abiertas if r["ini"] and r["comp"]),
                "sin_comp": c["sin_compromiso"], "vencidas": c["vencida"], "por_vencer": c["por_vencer"],
                "en_plazo": c["en_plazo"], "reprog": sum(1 for r in vig if r["rp"] or r["rpi"]),
                "movidas": sum(1 for r in vig if r.get("mov")),
                "relleno": sum(1 for r in abiertas if "POSIBLE_FECHA_RELLENO" in r["casos"]),
                "foto": max((salida["proyectos"][x]["foto"] for x in cods if x in salida["proyectos"]), default=""),
                "lb_disponible": all(salida["proyectos"].get(x, {}).get("lb_disponible") for x in cods)}

    res = {}
    for cod in salida["proyectos"]:
        res[cod] = resumen([cod])
    for g, cods in GRUPOS_CMI.items():
        res[g] = resumen(cods)
    for cod, r in res.items():
        salida["proyectos"].setdefault(cod, {}).update(r)
    alertas(salida, en_cmi, titulos, cmi_dir)
    salida["foto_vigente"] = max((p["foto"] for p in salida["proyectos"].values() if p.get("foto")), default="")
    salida["lb_disponible"] = any(p.get("lb_disponible") for p in salida["proyectos"].values())
    return salida, filas_excel


def nivel_alerta(gap, rp):
    """Nivel por corrimiento frente a la línea base (bitácora 104)."""
    if rp and rp >= REPROG_CRITICO:
        return "critico"
    if gap is None or gap <= 0:
        return None
    if gap > UMBRAL_CRITICO:
        return "critico"
    if gap >= UMBRAL_ALTO:
        return "alto"
    return "aviso"


def _lunes(iso):
    d = _d(iso)
    return date.fromordinal(d.toordinal() - d.weekday()).isoformat() if d else None


def alertas(salida, en_cmi, titulos, cmi_dir):
    """GAP, niveles, eventos del día y consolidado semanal por proyecto (decisión PMO 10-dic-2026, bitácora 103-105).

    GAP (días calendario contra la línea base = primera fecha de compromiso registrada desde el 09-dic):
      - cerrada después del registro inicial: fecha en que el CMI la vio cerrada - línea base;
      - abierta con compromiso: max(compromiso actual, fecha de la foto) - línea base.
    Las cerradas antes del registro inicial (10-dic) no tienen GAP.
    """
    p_cierres = os.path.join(cmi_dir, CIERRES_FILE)
    sembrar = not os.path.exists(p_cierres)
    cierres = {} if sembrar else json.load(open(p_cierres, encoding="utf-8"))
    for fid, r in salida["f"].items():
        if r["est"] == "cerrada":
            cierres.setdefault(fid, "previa" if sembrar else r["foto"])
        elif fid in cierres and r["est"] != "removida":
            del cierres[fid]                       # se reabrió: si vuelve a cerrar toma la nueva fecha
    json.dump(cierres, open(p_cierres, "w", encoding="utf-8"), ensure_ascii=False, indent=0)

    for fid, r in salida["f"].items():
        lb, g, cierre = _d(r["lb_comp"]), None, None
        if r["est"] == "removida" or not lb:
            pass
        elif r["est"] == "cerrada":
            cierre = cierres.get(fid)
            if cierre and cierre != "previa":
                g = (_d(cierre) - lb).days
        elif r["comp"] and _d(r["comp"]):
            g = (max(_d(r["comp"]), _d(r["foto"])) - lb).days
        r["gapf"] = g
        r["cierre"] = cierre
        r["niv"] = nivel_alerta(g, r["rp"]) if r["est"] not in ("cerrada", "removida") else None

    def item(fid, r):
        return {"i": fid, "t": titulos.get(fid, ""), "c": r["c"], "niv": r["niv"], "gap": r["gapf"],
                "lb": r["lb_comp"], "comp": r["comp"], "rp": r["rp"], "est": r["est"], "dias": r["dias"],
                "lbp": r.get("lb_post", False)}

    out = {}
    grupos = {c: [c] for c in salida["proyectos"]}
    grupos.update(GRUPOS_CMI)
    for cod, cods in grupos.items():
        regs = [(fid, r) for fid, r in salida["f"].items() if r["c"] in cods and fid in en_cmi and r["est"] != "removida"]
        if not regs:
            continue
        foto = max(r["foto"] for _, r in regs)
        con_gap = [(fid, r) for fid, r in regs if r["gapf"] is not None]
        niv = Counter(r["niv"] for _, r in regs if r["niv"])
        peor = max(con_gap, key=lambda x: x[1]["gapf"]) if con_gap else None
        ev_hoy = [{"i": fid, "t": titulos.get(fid, ""), "c": r["c"], "de": e[1], "a": e[2], "d": e[3], "niv": r["niv"]}
                  for fid, r in regs for e in r["ev"] if e[0] == foto]
        alert = sorted((item(fid, r) for fid, r in regs if r["niv"]),
                       key=lambda x: ({"critico": 0, "alto": 1, "aviso": 2}[x["niv"]], -(x["gap"] or 0)))
        semanas = defaultdict(int)
        for _, r in regs:
            for e in r["ev"]:
                semanas[_lunes(e[0])] += 1
        out[cod] = {"foto": foto, "critico": niv["critico"], "alto": niv["alto"], "aviso": niv["aviso"],
                    "con_gap": len(con_gap),
                    "gap_prom": round(sum(r["gapf"] for _, r in con_gap) / len(con_gap), 1) if con_gap else None,
                    "gap_peor": peor[1]["gapf"] if peor else None,
                    "peor": item(*peor) if peor else None,
                    "lb_post": sum(1 for _, r in regs if r.get("lb_post")),
                    "ev_hoy": ev_hoy, "reprog_hoy": len(ev_hoy),
                    "vencen_hoy": sum(1 for _, r in regs if r["est"] == "vencida" and r["dias"] == 1),
                    "ev_semana": dict(semanas), "items": alert}

    # historial diario (una entrada por fecha de foto; se sobrescribe si se corre varias veces el mismo día)
    p_hist = os.path.join(cmi_dir, HIST_ALERTAS_FILE)
    hist = json.load(open(p_hist, encoding="utf-8")) if os.path.exists(p_hist) else {}
    foto_g = max((a["foto"] for a in out.values()), default=None)
    if foto_g:
        hist[foto_g] = {c: {k: a[k] for k in ("critico", "alto", "aviso", "gap_prom", "gap_peor", "reprog_hoy", "con_gap")}
                        for c, a in out.items()}
        json.dump(hist, open(p_hist, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # consolidado semanal: última foto de cada semana (lunes) + reprogramaciones detectadas en la semana
    for cod, a in out.items():
        sem = {}
        for f_ in sorted(hist):
            if cod in hist[f_]:
                sem[_lunes(f_)] = dict(hist[f_][cod], foto=f_)
        a["semanal"] = [dict(v, semana=k, reprog=a["ev_semana"].get(k, 0)) for k, v in sorted(sem.items(), reverse=True)][:12]
        del a["ev_semana"]
    salida["alertas"] = out
    salida["reglas"]["alertas"] = {"alto_desde": UMBRAL_ALTO, "critico_mas_de": UMBRAL_CRITICO,
                                   "reprog_critico": REPROG_CRITICO}


def main():
    data, _ = build(fetch="--fetch" in sys.argv)
    # el tablero solo necesita las Features que mide el CMI (el Excel trae todas)
    data["f"] = {k: v for k, v in data["f"].items() if "FUERA_MEDICION_CMI" not in v["casos"]}
    destinos = [CMI_DIR, os.path.join(HOME, "Indicadores estra y tac"), os.path.join(HOME, "Downloads")]
    for d in destinos:
        if os.path.isdir(d):
            with open(os.path.join(d, "data_fechas.json"), "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    p = data["proyectos"]
    print(f"Fechas de compromiso: foto {data['foto_vigente']} · línea base {data['linea_base']} "
          f"({'disponible' if data['lb_disponible'] else 'PENDIENTE: aún no hay foto desde esa fecha'}) · "
          f"{len(data['f'])} Features en el CMI · {len(data['cambios'])} reprogramaciones registradas")
    for cod in sorted(p):
        r = p[cod]
        if "n" in r:
            print(f"  {cod:9} {r['n']:4} feat · abiertas {r['abiertas']:4} · con fechas {r['con_fechas']:4} · "
                  f"sin comp {r['sin_comp']:4} · vencidas {r['vencidas']:3} · reprog {r['reprog']:3}")


if __name__ == "__main__":
    main()
