import re
"""
Enriquece data_func.json, cada data_func/*.json y data_453_cpe.json con el cálculo oficial del
Indicador Táctico y Estratégico de la PMO bajo la Escala CMI por entregable.

Gobernanza de Entregables:
  - Los ENTREGABLES principales de los proyectos se miden formalmente sobre las ÉPICAS (Epics / Frentes)
    en Azure DevOps (004, 348, 355, 384, 397, 416, 419, 421, 457).
  - En el proyecto 453 (Monitoreo CPE), se mide frente a CASOS DE USO (CU) según Estado Interno estados_453.
  - En el proyecto 456 (Aeronáutica Civil), se mide frente a los 6 HITOS CONTRACTUALES en 3 fases.
  - Simultáneamente, se calcula el desglose técnico de FUNCIONALIDADES (Features en Azure) con
    feat_total, feat_ent y porcentaje de cierre para visualización en el contenedor Callout.
"""
import csv
import datetime
import glob
import json
import os
import shutil
from pathlib import Path

EI_453_MAP = {
    "00. en levantamiento/entendimiento": (0.025, "REQUERIMIENTOS"),
    "02. cu registrado en herramienta": (0.075, "REQUERIMIENTOS"),
    "02. rq-artefacto registrado en herramienta": (0.075, "REQUERIMIENTOS"),
    "03. cu en refinamiento": (0.06, "REQUERIMIENTOS"),
    "05. en elaboración escenarios": (0.125, "REQUERIMIENTOS"),
    "06. escenarios registrados en herramienta": (0.15, "REQUERIMIENTOS"),
    "08. escenarios en revisión cliente": (0.175, "REQUERIMIENTOS"),
    "08. pdte aprobación cliente": (0.175, "REQUERIMIENTOS"),
    "09. aprobado por cliente": (0.20, "REQUERIMIENTOS"),
    "10. transversal": (None, "TRANSVERSAL"),
    "13. aprobado por cliente": (0.20, "REQUERIMIENTOS"),
    "15. en desarrollo": (0.50, "DESARROLLO"),
    "16. ajustes": (0.40, "DESARROLLO"),
    "16. ajustes desarrollo": (0.40, "DESARROLLO"),
    "17. ejecución pruebas qa": (0.80, "QA"),
    "17. ejecución pruebas": (0.80, "QA"),
    "18. despliegue qa a uat": (0.90, "UAT"),
    "19. entregado": (1.0, "Terminado o Producción"),
}


# ---------------------------------------------------------------------------------------------
# Homologación de estados Azure por proyecto
# Fuente: "Archivos de referencia/Homologación estados Azure proyectos V2.xlsx" (una hoja por proyecto).
# El snapshot de Tableros trae en cada HU un % ('v') y una fase ('p') con una escala GENÉRICA común a
# todos los proyectos. Cuando un proyecto tiene homologación propia, aquí se reemplazan 'v' y 'p' según
# su hoja, y se recalculan los % de funcionalidades, épicas y KPI antes del cálculo CMI.
# Llave = prefijo numérico del estado Azure ("6.1 Esperando..." -> "6.1"); valor = (escala, fase).
# ---------------------------------------------------------------------------------------------
HOMOLOGACION_ESTADOS = {
    # 461 · OpenRendix-e (CNE, antes Cuentas Claras): proyecto interno, NO llega a producción. El estado terminal es
    # "7.2 Aprobación por cliente a QA" (100%, Terminado). Los estados 8.x, 9 y 10 no se utilizan.
    '461': {
        '0':   (0.04, 'REQUERIMIENTOS'),   # 0. Pendiente levantamiento
        '1':   (0.08, 'REQUERIMIENTOS'),   # 1. Levantamiento
        '2':   (0.12, 'REQUERIMIENTOS'),   # 2. Elaboración de la HU
        '3':   (0.16, 'REQUERIMIENTOS'),   # 3. Aprobación HU
        '4':   (0.14, 'REQUERIMIENTOS'),   # 4. Refinamiento HU (devolución)
        '5':   (0.20, 'REQUERIMIENTOS'),   # 5. Backlog general
        '6':   (0.35, 'DESARROLLO'),       # 6. En Desarrollo
        '6.1': (0.50, 'DESARROLLO'),       # 6.1 Esperando despliegue DEV-QA
        '6.2': (0.43, 'DESARROLLO'),       # 6.2 Ajustes DEV (devolución)
        '6.3': (0.50, 'DESARROLLO'),       # Azure "6.3 En Espera Despliegue a QA" ≡ 6.1 (no está en la hoja)
        '6.4': (0.65, 'QA'),               # Azure "6.4 Desplegado QA" ≡ 7. Backlog QA (no está en la hoja)
        '7':   (0.65, 'QA'),               # 7. Backlog QA
        '7.1': (0.80, 'QA'),               # 7.1 Pruebas QA
        '7.2': (1.00, 'EN PRODUCCIÓN'),    # 7.2 Aprobación por cliente a QA = Terminado (estado final)
    },
}


# Pesos propios en la Escala CMI (100/75/50/20/0) por proyecto, SOLO para el Indicador Táctico.
# Se aplican antes de la regla general de hu_escala_item. Llave = prefijo del estado Azure.
# 461 · OpenRendix-e (decisión PMO 04-dic-2026): al no llegar a producción, 7.1 Pruebas QA pesa 75%
# y 6.4 Desplegado QA pesa 50%. Desde "6. En Desarrollo" (6, 6.1, 6.2, 6.3) cuenta 20%.
# Los demás estados siguen la regla general.
ESCALA_CMI_PROYECTO = {
    '461': {'7.1': 0.75, '6.4': 0.50, '6': 0.20, '6.1': 0.20, '6.2': 0.20, '6.3': 0.20},
    # 384 (decisión del usuario 17-dic-2026): el 16-dic el equipo renombró "2. En Curso" a "2. En Desarrollo" en Azure.
    # Sin homologación en Tableros esas HU caían a 0%; valen 20% como antes. "2.1 En Pruebas QA" (20%) y
    # "3. Aprobación Por Clientes UAT" (75%) ya se califican bien con la regla general.
    '384': {'2': 0.20},
}


def _prefijo_estado(estado):
    import re
    m = re.match(r'\s*(\d+(?:\.\d+)?)', str(estado or ''))  # "7. Backlog" -> "7", "7.1 Pruebas" -> "7.1"
    return m.group(1) if m else None


def aplicar_homologacion(data, cod):
    """Reescribe 'v'/'p' de las HU según la homologación del proyecto y recalcula agregados.
    Los estados sin homologación (p. ej. '2.1 Bloqueado por Cliente') se dejan intactos."""
    mapa = HOMOLOGACION_ESTADOS.get(cod)
    if not mapa:
        return
    hus = data.get('hus') or []
    sin_mapa = {}
    for h in hus:
        if h.get('a') == 0:
            continue
        pref = _prefijo_estado(h.get('e'))
        if pref in mapa:
            h['v'], h['p'] = mapa[pref]
        else:
            sin_mapa[h.get('e')] = sin_mapa.get(h.get('e'), 0) + 1
    if sin_mapa:
        print(f"  [{cod}] Estados sin homologación (se conservan): {sin_mapa}")

    def _agg(items):
        act = [h for h in items if h.get('a') != 0]
        vs = [h['v'] for h in act if h.get('v') is not None]
        return len(act), len(vs), (round(sum(vs) / len(vs), 4) if vs else 0.0), sum(1 for v in vs if v >= 0.999)

    for f in data.get('features') or []:
        n, n_pct, pct, term = _agg([h for h in hus if h.get('f') == f.get('i')])
        f.update({'n': n, 'n_pct': n_pct, 'pct': pct, 'term': term})
    for e in data.get('epics') or []:
        n, _, pct, term = _agg([h for h in hus if h.get('ep') == e.get('i')])
        e.update({'n': n, 'pct': pct, 'term': term})

    kpi = data.get('kpi')
    if isinstance(kpi, dict):
        feats = data.get('features') or []
        tot_n = sum(f.get('n', 0) or 0 for f in feats)
        kpi['pct_global'] = round(sum((f.get('pct') or 0) * (f.get('n') or 0) for f in feats) / tot_n, 4) if tot_n else 0.0
        kpi['term_global'] = sum(1 for h in hus if h.get('a') != 0 and h.get('v') is not None and h['v'] >= 0.999)
        kpi['feature_100_sin_cerrar'] = sum(
            1 for f in feats if (f.get('pct') or 0) >= 0.999 and not str(f.get('e', '')).startswith('4'))
    data['homologacion'] = 'Homologación estados Azure proyectos V2.xlsx · hoja ' + cod


def es_removido(estado):
    """Estado de Azure 'X. Removido' / 'x. Removido' / 'Removed' (decisión PMO 09-dic-2026: fuera de visual y métricas)."""
    st = str(estado or '').strip().lower()
    return st.startswith('x') or st.startswith('removed') or st.startswith('removido')


def quitar_removidas(data, cod):
    """Quita del detalle las Features en estado removido con sus HU, y las HU removidas de Features
    vigentes (la Feature se conserva); recalcula
    los agregados de las épicas y los KPI del árbol. Devuelve (n_features_quitadas, n_hu_quitadas)."""
    feats = data.get('features') or []
    fuera = {str(f.get('i')) for f in feats if es_removido(f.get('e'))}
    epics_rm = {str(e.get('i')) for e in (data.get('epics') or []) if es_removido(e.get('e'))}
    hus0 = data.get('hus') or []
    # HU removidas: salen siempre, pero su funcionalidad se mantiene si sigue vigente (PMO 09-dic-2026)
    hu_rm = sum(1 for h in hus0 if es_removido(h.get('e')))
    if not fuera and not epics_rm and not hu_rm:
        return 0, 0
    hus0 = [h for h in hus0 if not es_removido(h.get('e'))]
    fuera |= {str(f.get('i')) for f in feats if str(f.get('ep')) in epics_rm}
    ep_antes = {str(f.get('ep')) for f in feats}
    data['features'] = [f for f in feats if str(f.get('i')) not in fuera]
    hus = [h for h in hus0 if str(h.get('f') or '') not in fuera and str(h.get('ep') or '') not in epics_rm]
    data['hus'] = hus
    ep_despues = {str(f.get('ep')) for f in data['features']}
    vacias = (ep_antes - ep_despues) | epics_rm   # épicas que solo tenían funcionalidades removidas
    data['epics'] = [e for e in (data.get('epics') or []) if str(e.get('i')) not in vacias]

    def _agg(items):
        act = [h for h in items if h.get('a') != 0]
        vs = [h['v'] for h in act if h.get('v') is not None]
        return len(act), (round(sum(vs) / len(vs), 4) if vs else 0.0), sum(1 for v in vs if v >= 0.999)

    por_ep = {}
    for h in hus:
        por_ep.setdefault(str(h.get('ep') or ''), []).append(h)
    for e in data['epics']:
        n, pct, term = _agg(por_ep.get(str(e.get('i')), []))
        e.update({'n': n, 'pct': pct, 'term': term})

    kpi = data.get('kpi')
    if isinstance(kpi, dict):
        fs = data['features']
        tot_n = sum(f.get('n', 0) or 0 for f in fs)
        kpi.update({
            'n_hu': len(hus),
            'n_hu_activas': sum(1 for h in hus if h.get('a') != 0),
            'hu_omitidas': sum(1 for h in hus if h.get('a') == 0),
            'n_feature': len(fs),
            'n_epic': len([e for e in data['epics'] if e.get('i') != '_sin_frente']),
            'n_feature_con_hu': sum(1 for f in fs if (f.get('n') or 0) > 0),
            'feature_sin_hu': sum(1 for f in fs if not (f.get('n') or 0)),
            'pct_global': round(sum((f.get('pct') or 0) * (f.get('n') or 0) for f in fs) / tot_n, 4) if tot_n else 0.0,
            'term_global': sum(1 for h in hus if h.get('a') != 0 and h.get('v') is not None and h['v'] >= 0.999),
            'feature_100_sin_cerrar': sum(1 for f in fs if (f.get('pct') or 0) >= 0.999 and not str(f.get('e', '')).startswith('4')),
            'feature_removido_con_hu': 0,
            'feature_removidas_excluidas': len(fuera),
        })
    return len(fuera), hu_rm + len(hus0) - len(hus)


# Proyectos cuyo alcance en el CMI lo recortó la PMO (solo se completan Features dentro de sus épicas medidas)
ALCANCE_RECORTADO = {'348', '421'}


def alinear_estructura(data, cod, estructura):
    """Completa el árbol con las Épicas y Features VIGENTES de Azure que no traen HU (el export de Tableros
    arma el árbol desde las HU y las omite) y corrige el frente de cada Feature según su Parent en Azure.
    Las Features agregadas llegan con n=0: se ven en el árbol pero no mueven táctico ni estratégico.
    Devuelve (épicas_agregadas, features_agregadas, frentes_corregidos)."""
    cods = ['419-DEP', '419-RAMA'] if cod == '419' else [cod]
    az = [x for c in cods for x in (estructura.get(c) or [])]
    if not az:
        return 0, 0, 0
    epics_az = {x['i']: x for x in az if x['w'] == 'Epic' and not es_removido(x['e'])}
    feats_az = [x for x in az if x['w'] == 'Feature' and not es_removido(x['e'])]
    epics = data.setdefault('epics', [])
    feats = data.setdefault('features', [])
    ce = {str(e.get('i')): e for e in epics}
    cf = {str(f.get('i')): f for f in feats}
    recortado = cod in ALCANCE_RECORTADO
    n_ep = n_f = n_par = 0

    def frente(fid_parent):
        return fid_parent if fid_parent in epics_az else '_sin_frente'

    # frentes corregidos (Feature que en Azure cuelga de otra épica vigente)
    for f in feats:
        a = next((x for x in feats_az if x['i'] == str(f.get('i'))), None)
        if a and a['p'] in epics_az and a['p'] != str(f.get('ep')) and (not recortado or a['p'] in ce):
            if a['p'] not in ce:
                e = epics_az[a['p']]
                ce[a['p']] = {'i': e['i'], 't': e['t'], 'e': e['e'], 'n': 0, 'pct': None, 'term': 0, 'az': 1}
                epics.append(ce[a['p']]); n_ep += 1
            f['ep'], f['ept'] = a['p'], ce[a['p']].get('t')
            for h in data.get('hus') or []:
                if str(h.get('f')) == str(f.get('i')):
                    h['ep'] = a['p']
            n_par += 1

    for a in feats_az:
        if a['i'] in cf:
            continue
        ep = frente(a['p'])
        if recortado and ep not in ce:
            continue
        if ep not in ce:
            if ep == '_sin_frente':
                ce[ep] = {'i': '_sin_frente', 't': '(sin frente)', 'n': 0, 'pct': None, 'term': 0}
            else:
                e = epics_az[ep]
                ce[ep] = {'i': e['i'], 't': e['t'], 'e': e['e'], 'n': 0, 'pct': None, 'term': 0, 'az': 1}
                n_ep += 1
            epics.append(ce[ep])
        f = {'i': a['i'], 't': a['t'], 'e': a['e'], 'ep': ep, 'ept': ce[ep].get('t'),
             'n': 0, 'term': 0, 'pct': None, 'n_pct': 0, 'az': 1}
        feats.append(f); cf[a['i']] = f; n_f += 1

    if not recortado:
        for i, e in epics_az.items():   # épicas vigentes sin ninguna Feature
            if i not in ce:
                ce[i] = {'i': e['i'], 't': e['t'], 'e': e['e'], 'n': 0, 'pct': None, 'term': 0, 'az': 1}
                epics.append(ce[i]); n_ep += 1

    kpi = data.get('kpi')
    if isinstance(kpi, dict) and (n_ep or n_f):
        kpi['n_feature'] = len(feats)
        kpi['n_epic'] = len([e for e in epics if e.get('i') != '_sin_frente'])
        kpi['feature_sin_hu'] = sum(1 for f in feats if not (f.get('n') or 0))
        kpi['feature_sin_frente'] = sum(1 for f in feats if f.get('ep') == '_sin_frente')
    return n_ep, n_f, n_par


TIPOS_HU_AZURE = ("User Story", "Product Backlog Item", "Historia Técnica", "Entregable Documental")


# HU bloqueadas que conservan el avance previo al bloqueo (decisión del usuario 17-dic-2026, para no penalizar el avance).
# Se aplica a 355 y 416 (POS). En el 461 "2.1 Bloqueado" sigue en 0% por decisión PMO del 04-dic-2026.
CONSERVA_AVANCE_BLOQUEO = {'355', '416'}


def _es_bloqueado(estado):
    return 'bloque' in str(estado or '').lower()


def conservar_avance_bloqueadas(data, cod):
    """A cada HU en estado de bloqueo le asigna (e_cmi, p_cmi, v_cmi) = el último estado no bloqueado que tuvo antes de
    entrar al bloqueo, según datos/eventos/<cod>/transiciones.csv del repo Tableros (origin/main). La HU se sigue viendo
    como "Bloqueado"; solo su calificación CMI usa el estado previo. Sin historial, se queda en 0%."""
    if cod not in CONSERVA_AVANCE_BLOQUEO:
        return 0
    bl = [h for h in (data.get('hus') or []) if _es_bloqueado(h.get('e'))]
    if not bl:
        return 0
    import subprocess, io as _io
    sys_path = os.path.dirname(os.path.abspath(__file__))
    import sys as _sys
    if sys_path not in _sys.path:
        _sys.path.insert(0, sys_path)
    from build_fechas_feature import repo_tableros, _git
    repo = repo_tableros()
    if not repo:
        return 0
    def _show(ruta):
        r = subprocess.run([_git(), '-C', repo, 'show', f'origin/main:{ruta}'], capture_output=True)
        return r.stdout.decode('utf-8-sig') if r.returncode == 0 else ''
    dim = {}
    for r in csv.DictReader(_io.StringIO(_show('datos/config/dim_etapa.csv'))):
        try:
            v = float(r['Pct_Avance']) / 100
        except Exception:
            v = None
        dim[(r.get('Estado_Azure') or '').strip()] = ((r.get('Proceso') or '').strip(), v)
    for h in data.get('hus') or []:   # homologación del propio proyecto, si el estado no está en dim_etapa
        dim.setdefault(str(h.get('e') or '').strip(), (h.get('p'), h.get('v')))
    ids = {str(h.get('i')) for h in bl}
    ev = {}
    for r in csv.reader(_io.StringIO(_show(f'datos/eventos/{cod}/transiciones.csv')), delimiter=';'):
        if len(r) >= 5 and r[0] in ids:
            ev.setdefault(r[0], []).append(r)
    n = 0
    for h in bl:
        prev = None
        for r in sorted(ev.get(str(h.get('i')), []), key=lambda r: (r[1], r[2])):
            if _es_bloqueado(r[4]) and r[3].strip() and not _es_bloqueado(r[3]):
                prev = r[3].strip()          # último ingreso al bloqueo desde un estado no bloqueado
        if prev:
            p, v = dim.get(prev, (None, None))
            h['e_cmi'], h['p_cmi'], h['v_cmi'] = prev, p, v
            n += 1
    print(f"  [{cod}] HU bloqueadas: {len(bl)} · {n} conservan el avance previo al bloqueo")
    return n


# Funcionalidades que llegan a un subproyecto solo porque alguna de sus HU (del otro proyecto Azure) cuelga de ellas.
# 355 → 416 (decisión del usuario 17-dic-2026): 345796 416_AP_Emisión aparecía en 355 y en 416 y el POS la contaba dos
# veces (65 en vez de 64). Se quitan del 355 y sus HU pasan a la misma funcionalidad en el 416.
DUEÑO_FEATURE = {'355': '416'}


def separar_features_ajenas(data, cod, estructura):
    """Quita de `data` las Features que en Azure pertenecen al proyecto dueño (DUEÑO_FEATURE) y devuelve sus HU."""
    dueño = DUEÑO_FEATURE.get(cod)
    if not dueño:
        return []
    az = estructura.get(dueño) or []
    ajenas = {x['i'] for x in az if x.get('w') == 'Feature'}
    epics_ajenas = {x['i'] for x in az if x.get('w') == 'Epic'}
    feats = data.get('features') or []
    quitar = {str(f.get('i')) for f in feats if str(f.get('i')) in ajenas}
    if not quitar:
        return []
    data['features'] = [f for f in feats if str(f.get('i')) not in quitar]
    movidas = [h for h in (data.get('hus') or []) if str(h.get('f')) in quitar]
    data['hus'] = [h for h in (data.get('hus') or []) if str(h.get('f')) not in quitar]
    con_f = {str(f.get('ep')) for f in data['features']}
    data['epics'] = [e for e in (data.get('epics') or []) if not (str(e.get('i')) in epics_ajenas and str(e.get('i')) not in con_f)]
    kpi = data.get('kpi')
    if isinstance(kpi, dict):
        kpi['n_feature'] = len(data['features'])
        kpi['n_hu'] = len(data['hus']); kpi['n_hu_activas'] = sum(1 for h in data['hus'] if h.get('a') != 0)
        kpi['n_feature_con_hu'] = sum(1 for f in data['features'] if (f.get('n') or 0) > 0)
        kpi['feature_sin_hu'] = sum(1 for f in data['features'] if not (f.get('n') or 0))
        kpi['n_epic'] = len([e for e in data['epics'] if e.get('i') != '_sin_frente'])
    print(f"  [{cod}] Funcionalidades del {dueño} quitadas (duplicadas en POS): {sorted(quitar)}; {len(movidas)} HU pasan al {dueño}")
    return movidas


def recibir_hus_ajenas(data, hus):
    """Agrega al proyecto dueño las HU que colgaban de sus Features desde el otro subproyecto."""
    feats = {str(f.get('i')): f for f in data.get('features') or []}
    ya = {str(h.get('i')) for h in data.get('hus') or []}
    n = 0
    for h in hus:
        f = feats.get(str(h.get('f')))
        if not f or str(h.get('i')) in ya:
            continue
        h = dict(h); h['ep'] = f.get('ep'); data.setdefault('hus', []).append(h); n += 1
        act = [x for x in data['hus'] if str(x.get('f')) == str(f.get('i')) and x.get('a') != 0]
        vs = [x['v'] for x in act if x.get('v') is not None]
        f['n'], f['n_pct'] = len(act), len(vs)
        f['pct'] = round(sum(vs) / len(vs), 4) if vs else None
        f['term'] = sum(1 for v in vs if v >= 0.999)
    if n and isinstance(data.get('kpi'), dict):
        data['kpi']['n_hu'] = len(data['hus']); data['kpi']['n_hu_activas'] = sum(1 for x in data['hus'] if x.get('a') != 0)
    return n


def incorporar_hus_azure(data, cod, estructura):
    """Agrega las HU VIGENTES de Azure (leídas por API) que no trae el export de Tableros y que cuelgan
    directamente de una funcionalidad del árbol (decisión PMO 09-dic-2026). Etapa/avance/activa se toman de
    las HU del mismo proyecto con el mismo estado (misma homologación del export). Recalcula solo las
    funcionalidades y épicas tocadas. Devuelve (n_hu_agregadas, n_funcionalidades_tocadas)."""
    cods = ['419-DEP', '419-RAMA'] if cod == '419' else [cod]
    az = [x for c in cods for x in (estructura.get(c) or []) if x.get('w') in TIPOS_HU_AZURE]
    if not az:
        return 0, 0
    hus = data.setdefault('hus', [])
    ya = {str(h.get('i')) for h in hus}
    feats = {str(f.get('i')): f for f in data.get('features') or []}
    por_estado = {}
    for h in hus:
        por_estado.setdefault(str(h.get('e') or '').strip().lower(), h)
    nuevas, tocadas = 0, set()
    # a) HU del export que HOY están removidas en Azure: salen del árbol y de las métricas
    # b) HU del export que HOY cuelgan de otra funcionalidad del árbol en Azure: se mueven a esa funcionalidad
    az_i = {x['i']: x for x in az}
    quitar, n_mov = set(), 0
    for h in hus:
        x = az_i.get(str(h.get('i')))
        if not x:
            continue
        if es_removido(x['e']):
            quitar.add(str(h.get('i'))); tocadas.add(str(h.get('f') or ''))
        elif x['p'] in feats and x['p'] != str(h.get('f') or ''):
            tocadas.update({str(h.get('f') or ''), x['p']})
            h['f'], h['ep'] = x['p'], feats[x['p']].get('ep')
            n_mov += 1
    if quitar:
        hus[:] = [h for h in hus if str(h.get('i')) not in quitar]
    tocadas.discard('')
    tocadas &= set(feats)
    if quitar or n_mov:
        print(f"  [{cod}] HU alineadas a Azure: {len(quitar)} removidas hoy en Azure, {n_mov} movidas de funcionalidad")
    for x in az:
        if x['i'] in ya or es_removido(x['e']) or x['p'] not in feats:
            continue
        f = feats[x['p']]
        ref = por_estado.get(str(x['e']).strip().lower()) or {}
        hus.append({'i': x['i'], 't': x['t'], 'e': x['e'], 'p': ref.get('p', ''), 'a': ref.get('a', 1),
                    'v': ref.get('v'), 'f': x['p'], 'ep': f.get('ep'), 'r': x.get('r', ''), 'az': 1})
        ya.add(x['i']); nuevas += 1; tocadas.add(x['p'])
    if not nuevas and not tocadas:
        return 0, 0

    def _agg(items):
        act = [h for h in items if h.get('a') != 0]
        vs = [h['v'] for h in act if h.get('v') is not None]
        return len(act), len(vs), (round(sum(vs) / len(vs), 4) if vs else None), sum(1 for v in vs if v >= 0.999)

    por_f, por_ep = {}, {}
    for h in hus:
        por_f.setdefault(str(h.get('f') or ''), []).append(h)
        por_ep.setdefault(str(h.get('ep') or ''), []).append(h)
    eps = set()
    for fid in tocadas:
        f = feats[fid]
        n, n_pct, pct, term = _agg(por_f.get(fid, []))
        f.update({'n': n, 'n_pct': n_pct, 'pct': pct if pct is not None else f.get('pct'), 'term': term})
        f.pop('az', None) if n else None
        eps.add(str(f.get('ep')))
    for e in data.get('epics') or []:
        if str(e.get('i')) in eps:
            n, _, pct, term = _agg(por_ep.get(str(e.get('i')), []))
            e.update({'n': n, 'pct': pct, 'term': term})
    kpi = data.get('kpi')
    if isinstance(kpi, dict):
        fs = list(feats.values())
        tot_n = sum(f.get('n', 0) or 0 for f in fs)
        kpi.update({
            'n_hu': len(hus), 'n_hu_activas': sum(1 for h in hus if h.get('a') != 0),
            'n_feature_con_hu': sum(1 for f in fs if (f.get('n') or 0) > 0),
            'feature_sin_hu': sum(1 for f in fs if not (f.get('n') or 0)),
            'pct_global': round(sum((f.get('pct') or 0) * (f.get('n') or 0) for f in fs) / tot_n, 4) if tot_n else 0.0,
            'term_global': sum(1 for h in hus if h.get('a') != 0 and h.get('v') is not None and h['v'] >= 0.999),
            'hu_desde_api_azure': sum(1 for h in hus if h.get('az')),
        })
    return nuevas, len(tocadas)


def hu_escala_item(h):
    if not h or h.get('a') == 0:
        return None
    if h.get('e_cmi'):   # HU bloqueada: se califica con el estado que tenía antes del bloqueo (ver conservar_avance_bloqueadas)
        h = {**h, 'e': h['e_cmi'], 'p': h.get('p_cmi'), 'v': h.get('v_cmi')}
    sg = str(h.get('p') or '').upper().strip()
    st = str(h.get('e') or '').lower().strip()
    v = h.get('v')

    if st.startswith('x') or st == 'removido' or sg in ['EXCLUIR', 'OMITIR']:
        return None

    # 1. 100% - Terminado / En Producción
    if (sg == "EN PRODUCCIÓN" or 
        st.startswith("4. cerrado") or 
        st.startswith("10. en producción") or 
        st.startswith("10. en produccion") or
        st.startswith("12 - en producción") or
        st.startswith("12 - en produccion") or
        st.startswith("20. aprobado") or
        (v is not None and v >= 0.999)):
        return 1.0

    # 2. 75% - UAT del Cliente (En Pruebas / Aprobación UAT)
    if (st.startswith("8.1") or 
        st.startswith("8.2") or 
        st.startswith("9. esperando") or 
        "uat" in st or 
        sg == "CLIENTE" or 
        "UAT" in sg or 
        "DESPLEGAR" in sg):
        return 0.75

    # 3. 50% - Pre-UAT / QA Concluido / Esperando QA-UAT / 3. Entregado
    if (st.startswith("8. esperando despliegue qa-uat") or 
        st.startswith("7.2") or 
        st.startswith("3. entregado") or 
        (v is not None and v > 0.80)):  # REGLAS 2.1: 50% = "En curso > 80%" (estricto, igual que escala_pmo)
        return 0.50

    # 4. 20% - QA (Backlog QA y Pruebas QA en curso)
    if (st.startswith("7.") or 
        st.startswith("7 ") or 
        st.startswith("6. backlog qa") or 
        st.startswith("3. aseguramiento") or 
        sg == "QA" or 
        "qa" in st or 
        (v is not None and v >= 0.50)):
        return 0.20

    # 5. 0% - Requerimientos y Desarrollo (No superan el 50%)
    return 0.0

def escala_pmo(pct, estado=''):
    if pct is None:
        return 0.0
    if pct >= 0.999:
        return 1.0
    est = str(estado or '').lower()
    if 'uat' in est:
        return 0.75
    if pct > 0.80:
        return 0.50
    if pct >= 0.50:
        return 0.20
    return 0.0


# Visibles en el árbol Épica → Funcionalidad → HU pero FUERA de los indicadores (táctico, estratégico y peso del cronograma).
# 384: "VERSIONAMIENTOS (Controles de cambio)" (594679) estuvo fuera del 14 al 16-dic-2026; desde el 16-dic-2026
#   (decisión del usuario) vuelve a contar. En Azure ahora se llama "CONTROLES DE CAMBIO (MEJORAS)", épica GESTIÓN GLPI.
#   La épica "PLAN DE TRABAJO" (594699) también cuenta: son actividades de cronograma (aclaración del usuario 14-dic-2026).
# Hoy no hay ninguna funcionalidad fuera de indicadores en el 384 (el mecanismo se conserva).
FUERA_INDICADORES = {}


def fuera_indicadores(f, cod):
    x = FUERA_INDICADORES.get(str(cod))
    return bool(x) and (str(f.get('ep') or '') in x['epics'] or str(f.get('i') or '') in x['features'])


# Proyectos donde las cerradas/entregadas sin HU SÍ cuentan en el universo, con 0% y alerta visible.
# 384 (decisión del usuario 16-dic-2026): las 9 Entregadas/Cerradas en Azure sin HU entran con 0% (753 funcionalidades);
#   sin HU no hay evidencia de avance. Si el equipo carga sus HU, se miden con la regla general.
# 421 (decisión del usuario 16-dic-2026): igual, sus 3 cerradas sin HU entran con 0% (132 funcionalidades).
CERR_SIN_HU_CUENTAN = {'384', '421'}


def cerrada_sin_hu(f):
    """Feature cerrada/entregada en Azure que nunca tuvo HU: no es gestión pendiente ni hay evidencia de entrega.
    Decisión PMO 09-dic-2026: no entra al denominador (se reporta como hallazgo)."""
    if (f.get('n') or 0) > 0:
        return False
    e = str(f.get('e') or '').strip().lower()
    return e[:2] in ('3.', '4.') or any(x in e for x in ('cerrad', 'entregad', 'closed', 'done', 'resolved'))


def calc_cmi_project(epics, features, cod, hus=None):
    valid_epics = [
        e for e in (epics or [])
        if e.get('i') != '_sin_frente'
        and e.get('t') != '(sin frente)'
        and 'seguimiento_transversal_linktic' not in str(e.get('t') or '').lower()
        and str(e.get('i') or '') != '327682'
    ]
    # Denominador (decisión PMO 09-dic-2026): TODAS las funcionalidades vigentes del proyecto, tengan o no HU.
    # Las que aún no tienen HU (gestión no iniciada) entran con 0%, igual que los CU sin HU del 453.
    # Excepción: cerradas/entregadas en Azure sin HU no entran (cerrada_sin_hu).
    feats = [
        f for f in (features or [])
        if not es_removido(f.get('e')) and (not cerrada_sin_hu(f) or str(cod) in CERR_SIN_HU_CUENTAN)
        and 'seguimiento_transversal_linktic' not in str(f.get('ept') or '').lower()
        and str(f.get('ep') or '') != '327682'
        and not fuera_indicadores(f, cod)
    ]
    feat_tot = len(feats)
    feat_ent = sum(1 for f in feats if (f.get('pct') or 0) >= 0.999)

    # 1. 397: desde el 09-dic-2026 (decisión PMO) se mide en vivo con la regla general por funcionalidades.
    #    Antes: valores fijos del Excel (97,06% / 91,18% sobre 34 frentes, rotulados como 57 épicas).

    # 2. 348: alcance recortado a las 2 épicas de certificación
    if cod == '348':
        target_epics = ['539569', '539200']
        valid_epics = [e for e in (epics or []) if str(e.get('i') or '') in target_epics]
        feats = [
            f for f in (features or [])
            if str(f.get('ep') or '') in target_epics and not es_removido(f.get('e')) and not cerrada_sin_hu(f)
        ]
        feat_tot = len(feats)
        feat_ent = sum(1 for f in feats if (f.get('pct') or 0) >= 0.999)

    # 419: desde el 09-dic-2026 (decisión PMO) se mide en vivo con la regla general sobre DEP + RAMA.
    #    Antes: táctico fijo 11,96% (hoja CMI) y estratégico = en producción / 466 contractuales.

    # 3. 421: BALÚ - Filtrar frentes de producto (Afiliaciones y Recaudo; excluir Transversales y Automatización QA)
    if cod == '421':
        excluded_epics = ['funcionalidades transversales', 'automatización_qa balu', 'automatizacion_qa balu']
        feats = [
            f for f in feats
            if not any(ex in str(f.get('ept') or '').strip().lower() for ex in excluded_epics)
        ]
        feat_tot = len(feats)

    # 4. 416: desde el 09-dic-2026 (decisión PMO) se mide por FUNCIONALIDADES con la regla general, en vivo
    #    desde las HU. Antes: 2 "ramos" (épicas) con táctico fijo 29% y estratégico 0%.

    # 5. 456: desde el 09-dic-2026 (decisión PMO) se mide en vivo con la regla general por funcionalidades.
    #    Antes: valores fijos de la hoja CMI (24,00% / 1 de 6 entregables). Los hitos contractuales siguen en el indicador de éxito.

    # 6. Regla General PMO:
    #    - Distribución en Escala PMO (buckets): se mide sobre las HISTORIAS DE USUARIO (HU) activas.
    #    - % Táctico por Funcionalidad: promedio aritmético de las HU activas que la componen.
    #    - Indicador Táctico del Proyecto: promedio aritmético del % Táctico de las funcionalidades.
    #    - Indicador Estratégico: funcionalidades al 100% (en producción / táctico >= 0.999) / total funcionalidades.
    hu_by_feat = {}
    for h in (hus or []):
        fid = h.get('f')
        if fid:
            hu_by_feat.setdefault(fid, []).append(h)

    hu_buckets = {'100': 0, '75': 0, '50': 0, '20': 0, '0': 0}
    feat_buckets = {'100': 0, '75': 0, '50': 0, '20': 0, '0': 0}
    total_hus_eval = 0
    scores = []

    for f in feats:
        f_hus = hu_by_feat.get(f.get('i'), [])
        hu_scores = []
        esc_proy = ESCALA_CMI_PROYECTO.get(cod, {})
        for h in f_hus:
            sc = hu_escala_item(h)
            if sc is not None and esc_proy:
                sc = esc_proy.get(_prefijo_estado(h.get('e')), sc)
            if sc is not None:
                total_hus_eval += 1
                hu_scores.append(sc)
                if sc == 1.0:
                    hu_buckets['100'] += 1
                elif sc == 0.75:
                    hu_buckets['75'] += 1
                elif sc == 0.50:
                    hu_buckets['50'] += 1
                elif sc == 0.20:
                    hu_buckets['20'] += 1
                else:
                    hu_buckets['0'] += 1

        if hu_scores:
            avg_f = sum(hu_scores) / len(hu_scores)
        elif str(cod) in CERR_SIN_HU_CUENTAN and cerrada_sin_hu(f):
            avg_f = 0.0   # cerrada en Azure sin HU: cuenta con 0% (alerta), no se toma el estado como entrega
        else:
            avg_f = escala_pmo(f.get('pct', 0.0), f.get('e', ''))

        scores.append(avg_f)
        f['tac'] = round(avg_f, 4)   # % táctico CMI de la funcionalidad (lo usa la sección de desviación por fases)

        if avg_f >= 0.999:
            feat_buckets['100'] += 1
        elif avg_f >= 0.75:
            feat_buckets['75'] += 1
        elif avg_f >= 0.50:
            feat_buckets['50'] += 1
        elif avg_f >= 0.20:
            feat_buckets['20'] += 1
        else:
            feat_buckets['0'] += 1

    n = len(feats)
    d = sum(1 for s in scores if s >= 0.999)
    av = sum(scores) / n if n else 0.0
    ent = d / n if n else 0.0

    # Conteos de alcance para la sección de funcionalidades (mismos filtros del cálculo)
    def _base(f):
        if es_removido(f.get('e')) or 'seguimiento_transversal_linktic' in str(f.get('ept') or '').lower()                 or str(f.get('ep') or '') == '327682':
            return False
        if cod == '348' and str(f.get('ep') or '') not in ('539569', '539200'):
            return False
        if cod == '421' and any(x in str(f.get('ept') or '').strip().lower()
                                for x in ('funcionalidades transversales', 'automatización_qa balu', 'automatizacion_qa balu')):
            return False
        return True
    n_sin_hu = sum(1 for f in feats if not (f.get('n') or 0))
    cerr_all = [f for f in (features or []) if _base(f) and cerrada_sin_hu(f) and not fuera_indicadores(f, cod)]
    cerr_cuentan = [f for f in cerr_all if str(cod) in CERR_SIN_HU_CUENTAN]
    n_cerr_sin_hu = len(cerr_all) - len(cerr_cuentan)
    n_fuera_ind = sum(1 for f in (features or []) if _base(f) and fuera_indicadores(f, cod))

    return {
        'tactico': round(av, 4),
        'estrategico': round(ent, 4),
        'n': n,
        'd': d,
        'u': 'funcionalidades',
        'isEpics': False,
        'feat_total': feat_tot,
        'feat_ent': d,
        'hu_total': total_hus_eval,
        'buckets': hu_buckets,
        'hu_buckets': hu_buckets,
        'feat_buckets': feat_buckets,
        'n_con_hu': n - n_sin_hu,
        'n_sin_hu': n_sin_hu,
        'n_cerr_sin_hu': n_cerr_sin_hu,
        'n_cerr_sin_hu_cuentan': len(cerr_cuentan),
        'cerr_sin_hu_cuentan': [{'i': str(f.get('i')), 't': f.get('t'), 'e': f.get('e'), 'ept': f.get('ept')} for f in cerr_cuentan],
        'n_fuera_ind': n_fuera_ind,
        'n_vigentes': n + n_cerr_sin_hu + n_fuera_ind,
    }

def write_consolidated_pos(data_func_dir, d355, d416, cmi_pos):
    """Genera data_func/POS.json: un solo árbol Épica → Funcionalidad → HU con 355 y 416.

    Los indicadores (cmi) son los del consolidado POS (355 por funcionalidades + 416 por ramos);
    el árbol solo une el detalle para mostrarlo en una sola visual, como el consolidado 419.
    """
    k1 = d355.get('kpi') or {}
    k2 = d416.get('kpi') or {}
    suma = lambda key: (k1.get(key) or 0) + (k2.get(key) or 0)
    n_act = suma('n_hu_activas')
    pct_glob = (
        ((k1.get('n_hu_activas') or 0) * (k1.get('pct_global') or 0.0)
         + (k2.get('n_hu_activas') or 0) * (k2.get('pct_global') or 0.0)) / n_act
        if n_act else 0.0
    )
    kpi = {key: suma(key) for key in (
        'n_hu', 'n_hu_activas', 'hu_sin_feature', 'n_feature', 'n_epic', 'n_feature_con_hu',
        'feature_sin_hu', 'hu_omitidas', 'term_global', 'feature_sin_frente', 'hu_sin_frente',
        'feature_100_sin_cerrar', 'feature_estado_ajeno', 'feature_removido_con_hu')}
    kpi['pct_global'] = round(pct_glob, 4)
    corte = max(d355.get('corte') or '', d416.get('corte') or '')
    pos = {
        'codigo': 'POS',
        'corte': corte,
        'generado': d355.get('generado') or d416.get('generado') or '',
        'archivo': f'Consolidado Positiva Core (355 + 416 · {corte})',
        'epics': (d355.get('epics') or []) + (d416.get('epics') or []),
        'features': (d355.get('features') or []) + (d416.get('features') or []),
        'hus': (d355.get('hus') or []) + (d416.get('hus') or []),
        'kpi': kpi,
        'cmi': cmi_pos,
    }
    with open(os.path.join(data_func_dir, 'POS.json'), 'w', encoding='utf-8') as f:
        json.dump(pos, f, ensure_ascii=False, indent=2)
    print(f"[POS árbol] {kpi['n_epic']} épicas · {kpi['n_feature']} funcionalidades · {kpi['n_hu']} HU (355 + 416)")
    return kpi


def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    data_func_dir = os.path.join(base_dir, 'data_func')
    index_file = os.path.join(base_dir, 'data_func.json')
    cpe_file = os.path.join(base_dir, 'data_453_cpe.json')

    if not os.path.exists(index_file):
        print("No se encontró data_func.json en", base_dir)
        return

    with open(index_file, 'r', encoding='utf-8-sig') as f:
        index_data = json.load(f)

    cmi_por_cod = {}
    kpi_pos_arbol = None
    estructura_az = {}
    p_est = os.path.join(base_dir, 'estructura_azure.json')
    if os.path.exists(p_est):
        with open(p_est, 'r', encoding='utf-8') as f:
            estructura_az = json.load(f).get('proyectos', {})

    # 0. Cargar data_rqc.json si existe para Proyecto 421 (Balú)
    rqc_file = os.path.join(base_dir, 'data_rqc.json')
    rqc_421_block = None
    if os.path.exists(rqc_file):
        try:
            with open(rqc_file, 'r', encoding='utf-8') as rf:
                rqc_raw = json.load(rf)
            rqc_421_block = {
                'corte': rqc_raw.get('corte'),
                'total': rqc_raw.get('total', 913),
                'removidos': rqc_raw.get('removidos', 283),
                'activos': rqc_raw.get('activos', 630),
                'cumplidos': rqc_raw.get('cumplidos', 305),
                'cumplimiento': rqc_raw.get('cumplimiento', 0.4841),
                'resumen': rqc_raw.get('resumen', {}),
                'por_componente': rqc_raw.get('por_componente', {}),
            }
            print(f"[RQC 421] Cumplimiento: {rqc_421_block['cumplimiento']*100:.2f}% ({rqc_421_block['cumplidos']}/{rqc_421_block['activos']} activos, {rqc_421_block['removidos']} removidos)")
        except Exception as e:
            print(f"Aviso lectura data_rqc.json: {e}")

    # 1. Procesar cada archivo individual de detalle de funcionalidades
    json_files = glob.glob(os.path.join(data_func_dir, '*.json'))
    det_por_cod = {}  # detalle ya enriquecido de 355 y 416, para armar el árbol unificado POS
    hus_para_dueño = {}  # HU de Features ajenas (p. ej. 355 → 416) que se entregan al proyecto dueño
    for path in sorted(json_files):
        with open(path, 'r', encoding='utf-8-sig') as f:
            data = json.load(f)
        cod = data.get('codigo') or os.path.splitext(os.path.basename(path))[0]
        if cod in ('453', 'POS'):  # POS.json es derivado: se regenera abajo desde 355 + 416
            continue

        # Funcionalidades removidas en Azure: fuera de la visual y de las métricas (PMO 09-dic-2026)
        n_rm, n_hu_rm = quitar_removidas(data, cod)
        if n_rm or n_hu_rm:
            print(f"  [{cod}] Removidas excluidas: {n_rm} funcionalidades y {n_hu_rm} HU")
        # Estructura vigente de Azure: épicas y funcionalidades sin HU, frente según Parent (PMO 09-dic-2026)
        n_ep_az, n_f_az, n_par_az = alinear_estructura(data, cod, estructura_az)
        if n_ep_az or n_f_az or n_par_az:
            print(f"  [{cod}] Alineado a Azure: +{n_ep_az} épicas, +{n_f_az} funcionalidades sin HU, {n_par_az} frentes corregidos")
        n_hu_az, n_f_hu_az = incorporar_hus_azure(data, cod, estructura_az)
        if n_hu_az:
            print(f"  [{cod}] HU incorporadas desde la API de Azure: {n_hu_az} en {n_f_hu_az} funcionalidades")
        conservar_avance_bloqueadas(data, cod)
        if cod in DUEÑO_FEATURE:
            hus_para_dueño.setdefault(DUEÑO_FEATURE[cod], []).extend(separar_features_ajenas(data, cod, estructura_az))
        if hus_para_dueño.get(cod):
            n_rec = recibir_hus_ajenas(data, hus_para_dueño[cod])
            print(f"  [{cod}] HU recibidas de otro subproyecto: {n_rec}")
        if cod in index_data.get('proyectos', {}) and data.get('kpi'):
            index_data['proyectos'][cod]['kpi'] = data['kpi']

        if cod == '421':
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

        aplicar_homologacion(data, cod)
        if cod in HOMOLOGACION_ESTADOS and cod in index_data.get('proyectos', {}) and data.get('kpi'):
            index_data['proyectos'][cod]['kpi'] = data['kpi']
        cmi = calc_cmi_project(data.get('epics', []), data.get('features', []), cod, data.get('hus', []))
        data['cmi'] = cmi
        if cod == '421' and rqc_421_block:
            data['rqc'] = rqc_421_block
        cmi_por_cod[cod] = cmi
        if cod in ('355', '416'):
            det_por_cod[cod] = data

        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        print(f"[{cod:8s}] Táctico: {cmi['tactico']*100:6.2f}% | Estratégico: {cmi['estrategico']*100:6.2f}% ({cmi['d']}/{cmi['n']} {cmi['u']}) | Feat: {cmi['feat_ent']}/{cmi['feat_total']}")

    # 2. CMI consolidado POS (355 + 416) POR FUNCIONALIDADES (decisión PMO 09-dic-2026): regla general sobre
    #    todas las funcionalidades con HU de ambos subproyectos, en vivo desde las HU (sin ramos fijos del 416).
    if '355' in cmi_por_cod and '416' in cmi_por_cod and '355' in det_por_cod and '416' in det_por_cod:
        d355, d416 = det_por_cod['355'], det_por_cod['416']
        cmi_por_cod['POS'] = calc_cmi_project((d355.get('epics') or []) + (d416.get('epics') or []),
                                              (d355.get('features') or []) + (d416.get('features') or []),
                                              'POS', (d355.get('hus') or []) + (d416.get('hus') or []))
        c_pos = cmi_por_cod['POS']
        print(f"[POS cons] Táctico: {c_pos['tactico']*100:6.2f}% | Estratégico: {c_pos['estrategico']*100:6.2f}% ({c_pos['d']}/{c_pos['n']} funcionalidades)")

        # 2.1 Árbol unificado Épica → Funcionalidad → HU para POS (355 + 416), igual que el consolidado 419
        if '355' in det_por_cod and '416' in det_por_cod:
            kpi_pos_arbol = write_consolidated_pos(data_func_dir, det_por_cod['355'], det_por_cod['416'], cmi_por_cod['POS'])

    # 3. Guardar en data_func.json
    corte_pos = index_data.get('proyectos', {}).get('355', {}).get('corte', '2026-10-26')
    for cod, cmi in cmi_por_cod.items():
        if cod in index_data.get('proyectos', {}):
            index_data['proyectos'][cod]['cmi'] = cmi
        elif cod == 'POS':
            index_data['proyectos']['POS'] = {
                'corte': corte_pos,
                'archivo': 'Consolidado Positiva Core (355 + 416)',
                'cmi': cmi
            }

    if kpi_pos_arbol and 'POS' in index_data.get('proyectos', {}):
        index_data['proyectos']['POS']['kpi'] = kpi_pos_arbol

    if rqc_421_block and '421' in index_data.get('proyectos', {}):
        index_data['proyectos']['421']['rqc'] = rqc_421_block

    # Actualizar KPI de 421 en el índice con el alcance de producto certificado (56 func en 2 frentes)
    if '421' in index_data.get('proyectos', {}):
        f421_p = os.path.join(data_func_dir, '421.json')
        if os.path.exists(f421_p):
            with open(f421_p, 'r', encoding='utf-8') as rf:
                d421 = json.load(rf)
            if 'kpi' in d421:
                index_data['proyectos']['421']['kpi'] = d421['kpi']
                index_data['proyectos']['421']['archivo'] = f"Azure DevOps · {(d421.get('cmi') or {}).get('n', len(d421.get('features') or []))} Funcionalidades de Producto (2 Frentes)"

    with open(index_file, 'w', encoding='utf-8') as f:
        json.dump(index_data, f, ensure_ascii=False, indent=2)

    # 4. Procesar y enriquecer 453 (Monitoreo CPE) con Casos de Uso y Fechas
    if os.path.exists(cpe_file):
        with open(cpe_file, 'r', encoding='utf-8-sig') as f:
            cpe_data = json.load(f)

        # Aplicar homologación completa de estados_453 a cada Caso de Uso
        # Casos de uso removidos en Azure: fuera de la visual y de las métricas (PMO 09-dic-2026)
        cu_rm = {str(c.get('i')) for c in cpe_data.get('cus', []) if es_removido(c.get('e'))}
        if cu_rm:
            cpe_data['cus'] = [c for c in cpe_data['cus'] if str(c.get('i')) not in cu_rm]
            cpe_data['hus'] = [h for h in cpe_data.get('hus', []) if str(h.get('cu') or '') not in cu_rm]
            for grupo in ('focos', 'iteraciones'):
                for g in cpe_data.get(grupo) or []:
                    if isinstance(g.get('cus'), list):
                        g['cus'] = [x for x in g['cus'] if str(x) not in cu_rm]
            print(f"  [453] Casos de uso removidos excluidos: {sorted(cu_rm)}")
        n_hu_rm453 = sum(1 for h in cpe_data.get('hus', []) if es_removido(h.get('e')))
        if n_hu_rm453:
            cpe_data['hus'] = [h for h in cpe_data['hus'] if not es_removido(h.get('e'))]
            print(f"  [453] HU removidas excluidas: {n_hu_rm453} (sus casos de uso se conservan)")
        # HU del 453 alineadas a Azure (como incorporar_hus_azure en los demás proyectos): fuera las removidas
        # hoy en Azure, movidas las que cambiaron de CU y agregadas las vigentes que no trae el export.
        az_hu453 = {x['i']: x for x in (estructura_az.get('453') or []) if x.get('w') in TIPOS_HU_AZURE}
        if az_hu453:
            cus_i = {str(c.get('i')): c for c in cpe_data.get('cus', [])}
            hus453 = cpe_data.setdefault('hus', [])
            ya453 = {str(h.get('i')) for h in hus453}
            tocados, rm453, mv453, nv453 = set(), 0, 0, 0
            keep = []
            for h in hus453:
                x = az_hu453.get(str(h.get('i')))
                if x and es_removido(x['e']):
                    rm453 += 1; tocados.add(str(h.get('cu') or '')); continue
                if x and x['p'] in cus_i and x['p'] != str(h.get('cu') or ''):
                    tocados.update({str(h.get('cu') or ''), x['p']}); h['cu'] = x['p']; mv453 += 1
                keep.append(h)
            hus453[:] = keep
            por_estado453 = {}
            for h in hus453:
                por_estado453.setdefault(str(h.get('e') or '').strip().lower(), h)
            for i, x in az_hu453.items():
                if i in ya453 or es_removido(x['e']) or x['p'] not in cus_i:
                    continue
                ref = por_estado453.get(str(x['e']).strip().lower()) or {}
                cu_p = cus_i[x['p']]
                hus453.append({'i': i, 't': x['t'], 'e': x['e'], 'p': ref.get('p', ''), 'a': ref.get('a', 1),
                               'v': ref.get('v'), 'f': (cu_p.get('fs') or [''])[0], 'cu': x['p'],
                               'it': cu_p.get('it'), 'itn': cu_p.get('itn'), 'r': x.get('r', ''), 'az': 1})
                tocados.add(x['p']); nv453 += 1
            for cid in tocados:
                cu = cus_i.get(cid)
                if not cu:
                    continue
                act = [h for h in hus453 if str(h.get('cu')) == cid and h.get('a') != 0]
                vs = [h['v'] for h in act if h.get('v') is not None]
                cu.update({'n': len(act), 'n_pct': len(vs), 'term': sum(1 for v in vs if v >= 0.999),
                           'pct': round(sum(vs) / len(vs), 4) if vs else None,
                           'pct_hu': round(sum(vs) / len(vs), 4) if vs else None})
            if rm453 or mv453 or nv453:
                print(f"  [453] HU alineadas a Azure: {nv453} agregadas, {rm453} removidas hoy, {mv453} movidas de CU")

        cus_list = cpe_data.get('cus', [])
        for cu in cus_list:
            ei_raw = (cu.get('ei') or '').strip().lower()
            if ei_raw in EI_453_MAP:
                cu['pct_cu'], cu['proc_cu'] = EI_453_MAP[ei_raw]

        # Recalcular pct_cu y term_cu por iteración
        for it in cpe_data.get('iteraciones', []):
            ik = it.get('k')
            cus_it = [c for c in cus_list if c.get('it') == ik]
            vs_cu = [c['pct_cu'] for c in cus_it if c.get('pct_cu') is not None]
            it['n_cu'] = len(cus_it)
            it['n_cu_pct'] = len(vs_cu)
            it['pct_cu'] = round(sum(vs_cu) / len(vs_cu), 4) if vs_cu else None
            it['term_cu'] = sum(1 for c in cus_it if c.get('ei') == '19. Entregado' or c.get('pct_cu') == 1.0)

        focos_fechas = {
            'A': {'inicio': '2026-02-25', 'fecha': '2026-10-24', 'fecha_plan': '2026-07-30', 'peso': '40%', 'nota': 'Hito reprogramado al 24/10/2026 (base: 30/07/2026)'},
            'B': {'inicio': '2026-07-01', 'fecha': '2026-12-25', 'fecha_plan': '2026-10-15', 'peso': '30%', 'nota': 'Hito reprogramado al 25/12/2026 (base: 15/10/2026)'},
            'C': {'inicio': '2026-09-16', 'fecha': '2026-10-30', 'fecha_plan': '2026-11-27', 'peso': '15%', 'nota': 'Hito reprogramado al 30/10/2026 (base: 27/11/2026)'},
            'D': {'inicio': '2026-10-30', 'fecha': '2026-12-30', 'fecha_plan': '2026-12-30', 'peso': '15%', 'nota': 'Hito al 30/12/2026'}
        }

        # Foco por épica de Azure (FOCO A..D): el export diario de Features no trae `Parent`, así que la
        # pertenencia de cada CU a la épica de su foco se fija en foco_453_epica.csv (ID_CU;Foco;Fuente).
        # Prevalece sobre el foco heredado de las HU o asignado por defecto (A) en build_453_cpe.py.
        mapa_epica = {}
        f_epica = os.path.join(base_dir, 'foco_453_epica.csv')
        if os.path.exists(f_epica):
            with open(f_epica, 'r', encoding='utf-8-sig') as fe:
                for r in csv.DictReader(fe, delimiter=';'):
                    cid, fk_r = (r.get('ID_CU') or '').strip(), (r.get('Foco') or '').strip().upper()
                    if cid and fk_r:
                        mapa_epica[cid] = fk_r
        # Base: la épica padre de cada CU en Azure (estructura_azure.json · "FOCO X: ..."). El CSV queda
        # solo para excepciones confirmadas por la PMO y prevalece sobre Azure.
        ep_foco = {}
        az453 = estructura_az.get('453') or []
        for x in az453:
            if x.get('w') == 'Epic':
                m_f = re.match(r'\s*FOCO\s*([A-D])', str(x.get('t') or ''), re.I)
                if m_f:
                    ep_foco[str(x.get('i'))] = m_f.group(1).upper()
        n_por_azure = 0
        for x in az453:
            if (x.get('w') == 'Feature' and str(x.get('p')) in ep_foco and str(x.get('i')) not in mapa_epica
                    and not es_removido(x.get('e'))):
                mapa_epica[str(x.get('i'))] = ep_foco[str(x.get('p'))]
                n_por_azure += 1
        if ep_foco:
            print(f"[453 focos] Foco por épica de Azure: {n_por_azure} CU · excepciones CSV: {len(mapa_epica) - n_por_azure}")
        movidos = []
        for cu in cus_list:
            fk_r = mapa_epica.get(str(cu.get('i')))
            if fk_r and (cu.get('fs') != [fk_r] or cu.get('fp') != fk_r):
                if cu.get('fs') != [fk_r]:
                    movidos.append(f"{cu.get('i')} {'/'.join(cu.get('fs') or [])}->{fk_r}")
                cu['fs'] = [fk_r]
                cu['fp'] = fk_r
        if mapa_epica:
            for h in cpe_data.get('hus', []):
                fk_r = mapa_epica.get(str(h.get('cu')))
                if fk_r:
                    h['f'] = fk_r
        no_encontrados = sorted(set(mapa_epica) - {str(c.get('i')) for c in cus_list})
        if movidos or no_encontrados:
            print(f"[453 focos] Reasignados por épica: {', '.join(movidos) or 'ninguno'}"
                  + (f" | IDs no encontrados en Azure: {', '.join(no_encontrados)}" if no_encontrados else ""))

        # Foco A: se mide SOLO con los CU de las 7 iteraciones (Iteration Path "Iteration/Iteración N",
        # sin Sprints). Los CU que hoy están en un Sprint pero tuvieron una iteración en Azure antes del
        # cambio a sprints (09-oct) se recuperan con iteracion_origen_453.csv. El resto (nunca tuvo
        # iteración, o estado "10. Transversal") queda en la subsección "Transversales" del Foco A:
        # se muestra en la visual pero no suma al avance del foco. `trv` = focos donde el CU es transversal.
        it_origen = {}
        f_orig = os.path.join(base_dir, 'iteracion_origen_453.csv')
        if os.path.exists(f_orig):
            with open(f_orig, 'r', encoding='utf-8-sig') as fo:
                for r in csv.DictReader(fo, delimiter=';'):
                    cid, itk = (r.get('ID_CU') or '').strip(), (r.get('Iteracion') or '').strip()
                    if cid and itk:
                        it_origen[cid] = itk
        it_nombre = {it.get('k'): it.get('n') for it in cpe_data.get('iteraciones', [])}
        n_trv_a = 0
        for cu in cus_list:
            cu.pop('trv', None)
            cu.pop('it_origen', None)
            cu.pop('it_origen_n', None)
            if not ('A' in (cu.get('fs') or []) or cu.get('fp') == 'A'):
                continue
            cid = str(cu.get('i'))
            en_iteracion = str(cu.get('it') or '').startswith('it-')
            if cid in it_origen and not en_iteracion:
                cu['it_origen'] = it_origen[cid]
                cu['it_origen_n'] = it_nombre.get(it_origen[cid], it_origen[cid])
                en_iteracion = True
            if not en_iteracion or (cu.get('ei') or '').startswith('10.'):
                cu['trv'] = ['A']
                n_trv_a += 1
        print(f"[453 Foco A] Transversales (no suman al avance del foco): {n_trv_a} · recuperados por iteración de origen: {sum(1 for c in cus_list if c.get('it_origen'))}")

        nombres_foco = {'D': 'Planes e indicadores'}
        hoy_iso = datetime.date.today().isoformat()
        for foc in cpe_data.get('focos', []):
            fk = foc.get('k')
            if fk in nombres_foco and not foc.get('n'):
                foc['n'] = nombres_foco[fk]
            if fk in focos_fechas:
                foc['hito'] = focos_fechas[fk]
                # D arrancó el 30-oct: deja de estar "sin iniciar" desde su fecha de inicio
                foc['sem'] = 'en_curso' if (fk in ['A', 'B', 'C'] or hoy_iso >= focos_fechas[fk]['inicio']) else 'sin_iniciar'
            cus_todos_foco = [c for c in cus_list if fk in (c.get('fs') or []) or c.get('fp') == fk]
            cus_foco = [c for c in cus_todos_foco if fk not in (c.get('trv') or [])]
            foc['n_cu_trv'] = len(cus_todos_foco) - len(cus_foco)
            vs_cu = [c['pct_cu'] for c in cus_foco if c.get('pct_cu') is not None]
            foc['n_cu'] = len(cus_foco)
            foc['n_cu_medibles'] = len(vs_cu)
            foc['pct_cu'] = round(sum(vs_cu) / len(vs_cu), 4) if vs_cu else None
            foc['term_cu'] = sum(1 for c in cus_foco if c.get('ei') == '19. Entregado' or c.get('pct_cu') == 1.0)

        # Asignar fecha de iteración en cada caso de uso para renderizado directo
        it_fechas = {}
        for it in cpe_data.get('iteraciones', []):
            if it.get('hito') and it['hito'].get('fecha'):
                it_fechas[it['k']] = {
                    'release': it['hito'].get('release'),
                    'fecha': it['hito'].get('fecha')
                }

        for cu in cus_list:
            it_k = cu.get('it')
            if it_k in it_fechas:
                cu['release'] = it_fechas[it_k]['release']
                cu['fecha_entrega'] = it_fechas[it_k]['fecha']

        # Medición oficial PMO para 453 sobre la totalidad de los CASOS DE USO (76 CUs)
        focos_list = cpe_data.get('focos', [])
        total_exito_cu = 0.0
        for f in focos_list:
            fk = f.get('k')
            peso_str = (f.get('hito') or {}).get('peso', '0%')
            peso_num = float(peso_str.replace('%', '')) / 100.0 if '%' in peso_str else float(f.get('peso') or 0.0)
            f['peso_num'] = peso_num
            pct_cu_val = f.get('pct_cu')
            aporte_cu = round(peso_num * pct_cu_val, 4) if (pct_cu_val is not None) else 0.0
            f['aporte_cu'] = aporte_cu
            total_exito_cu += aporte_cu

        cu_scores = []
        b_cus = {'100': 0, '75': 0, '50': 0, '20': 0, '0': 0}
        d_cus = 0
        # Decisión del usuario 14-dic-2026: el táctico y el estratégico del 453 se miden sobre los CU de los focos
        # (los mismos de la tabla de cronograma por focos). Los transversales del Foco A (sin iteración o etapa
        # "10. Transversal") siguen visibles en el árbol y en fechas, pero NO entran al denominador.
        cus_cmi = [c for c in cus_list if 'A' not in (c.get('trv') or [])]
        n_cus_trv = len(cus_list) - len(cus_cmi)
        n_cus = len(cus_cmi)
        for cu in cus_cmi:
            pct_val = cu.get('pct_cu')
            if pct_val is not None:
                sc = escala_pmo(pct_val, cu.get('ei', ''))
            else:
                sc = 0.0
            cu_scores.append(sc)
            if sc == 1.0:
                b_cus['100'] += 1
                d_cus += 1
            elif sc == 0.75:
                b_cus['75'] += 1
            elif sc == 0.50:
                b_cus['50'] += 1
            elif sc == 0.20:
                b_cus['20'] += 1
            else:
                b_cus['0'] += 1

        av_cus = round(sum(cu_scores) / n_cus, 4) if n_cus else 0.0
        ent_cus = round(d_cus / n_cus, 4) if n_cus else 0.0

        cpe_data['cmi'] = {
            'tactico': av_cus,
            'estrategico': ent_cus,
            'exito': round(total_exito_cu, 4),
            'n': n_cus,
            'd': d_cus,
            'u': 'casos de uso',
            'isFocos': False,
            'isCus': True,
            'feat_total': n_cus,
            'feat_ent': d_cus,
            'buckets': b_cus,
            'n_vigentes': len(cus_list),
            'n_fuera_ind': n_cus_trv
        }

        # Mantener métricas complementarias de Casos de Uso en KPI
        medibles = [c for c in cus_list if c.get('pct_cu') is not None]
        n_cu = len(medibles)
        d_cu = sum(1 for c in medibles if c.get('ei') == '19. Entregado' or c.get('pct_cu') >= 0.999)
        av_cu = round(sum(c['pct_cu'] for c in medibles) / n_cu, 4) if n_cu else 0.0

        k = cpe_data.setdefault('kpi', {})
        k['n_cu'] = len(cus_list)
        k['n_cu_medibles'] = n_cu
        k['cu_entregados'] = d_cu
        k['pct_cu_global'] = av_cu

        with open(cpe_file, 'w', encoding='utf-8') as f:
            json.dump(cpe_data, f, ensure_ascii=False, indent=2)



        # Guardar también como data_func/453.json para que esté presente en la carpeta correspondiente de proyectos

        f453_in_data_func = os.path.join(data_func_dir, '453.json')

        with open(f453_in_data_func, 'w', encoding='utf-8') as f:

            json.dump(cpe_data, f, ensure_ascii=False, indent=2)

        index_data.setdefault('proyectos', {})['453'] = {
            'corte': cpe_data.get('corte', '2026-11-06'),
            'archivo': '453 CPE (Focos y Casos de Uso)',
            'cmi': cpe_data['cmi']
        }
        with open(index_file, 'w', encoding='utf-8') as f:
            json.dump(index_data, f, ensure_ascii=False, indent=2)

        print(f"[453 (CUs)]   Táctico: {cpe_data['cmi']['tactico']*100:6.2f}% | Estratégico: {cpe_data['cmi']['estrategico']*100:6.2f}% ({d_cus}/{n_cus} CUs entregados)")

    # 5. Sincronizar espejos
    home = str(Path.home())
    mirror_dirs = [
        os.path.join(home, 'Indicadores estra y tac'),
        os.path.join(home, 'Documents', 'PMO INDICADORES', 'CMI'),
        os.path.join(home, 'Downloads')
    ]
    for md in mirror_dirs:
        if not os.path.exists(md) or os.path.normcase(os.path.abspath(md)) == os.path.normcase(base_dir):
            continue
        shutil.copy2(index_file, os.path.join(md, 'data_func.json'))
        if os.path.exists(cpe_file):
            shutil.copy2(cpe_file, os.path.join(md, 'data_453_cpe.json'))
        target_fnc = os.path.join(md, 'data_func')
        if os.path.exists(target_fnc):
            shutil.rmtree(target_fnc)
        shutil.copytree(data_func_dir, target_fnc)
        print(f"Sincronizado a espejo: {md}")

    print("Enriquecimiento CMI completado con éxito.")


if __name__ == '__main__':
    main()
