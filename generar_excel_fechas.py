"""
Excel consolidado de fechas de compromiso de las Features (una hoja por proyecto + resumen + casuísticas).
Usa build_fechas_feature.build() (fotos diarias de la GitHub Action de Tableros + HU del último corte).

    python generar_excel_fechas.py            -> CMI/Fechas_Compromiso_Features_<AAAAMMDD>.xlsx
"""
import os
import sys
from datetime import date

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation  # noqa: F401  (reservado)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_fechas_feature as B  # noqa: E402

NOMBRES = {
    "005": "005 3T Capital", "019": "019", "020": "020", "348": "348", "355": "355 Core Positiva",
    "384": "384", "397": "397", "407": "407", "414": "414", "416": "416 Evolutivos Positiva",
    "419-DEP": "419 Depósitos Judiciales", "419-RAMA": "419 Rama Judicial", "420": "420", "421": "421 GAL (Azure 368)",
    "453": "453 Monitoreo CPE", "456": "456", "457": "457", "461": "461 OpenRendix-e",
}

CASOS = {
    "SIN_FECHAS": ("Sin fechas", "Abierta sin Start Date ni Target Date en Azure."),
    "SOLO_INICIO": ("Solo inicio", "Tiene fecha de inicio pero no fecha de compromiso de cierre."),
    "SOLO_COMPROMISO": ("Solo compromiso", "Tiene fecha de compromiso pero no fecha de inicio."),
    "FIN_ANTES_DE_INICIO": ("Compromiso antes del inicio", "El Target Date es anterior al Start Date (error de digitación)."),
    "VENCIDA_ABIERTA": ("Vencida abierta", "El compromiso ya pasó y no todas sus HU están al 100%."),
    "POSIBLE_FECHA_RELLENO": ("Posible fecha de relleno", "El mismo compromiso se repite en >= 60% de las Features del proyecto (min. 5): fecha genérica, no un hito real."),
    "CERRADA_AZURE_CON_HU_PENDIENTES": ("Cerrada en Azure con HU pendientes", "La Feature está en 3. Entregado / 3. Aprobado / 4. Cerrado en Azure pero tiene HU que no están al 100%."),
    "HU_TERMINADAS_FEATURE_ABIERTA": ("HU terminadas, Feature abierta en Azure", "Todas sus HU están al 100% pero la Feature sigue abierta en Azure (para el tablero cuenta como cerrada)."),
    "SIN_HU": ("Sin HU", "La Feature no tiene HU activas: no se puede medir su cierre."),
    "SIN_EPICA": ("Sin épica", "La Feature no cuelga de ninguna épica (Parent vacío) en Azure."),
    "INICIO_FUTURO_CON_AVANCE": ("Inicio futuro con avance", "La fecha de inicio es posterior al corte pero ya tiene HU con avance."),
    "REPROGRAMADA": ("Reprogramada", "Cambió su inicio o compromiso después de la línea base (09-dic-2026)."),
    "CERRADA_SIN_FECHAS": ("Cerrada sin fechas", "Cerrada por HU pero sin fecha de compromiso registrada (histórico)."),
    "COMPROMISO_MOVIDO_HISTORICO": ("Compromiso movido (histórico)", "Su fecha de compromiso se cambió al menos una vez en Azure desde que se asignó (historial de revisiones), antes o después de la línea base."),
    "REMOVIDA": ("Removida", "Estado X. Removido en Azure: no cuenta en la medición."),
    "FUERA_MEDICION_CMI": ("Fuera de la medición CMI", "La Feature existe en Azure pero el tablero CMI no la mide (épicas excluidas en 348/421, Features de otro modelo)."),
}
ORDEN_EST = {"vencida": 0, "por_vencer": 1, "en_plazo": 2, "sin_compromiso": 3, "cerrada": 4, "removida": 5}

F = "Arial"
H_FILL = PatternFill("solid", fgColor="1F3864")
H_FONT = Font(name=F, bold=True, color="FFFFFF", size=10)
BODY = Font(name=F, size=10)
BOLD = Font(name=F, size=10, bold=True)
TITLE = Font(name=F, size=14, bold=True, color="1F3864")
NOTE = Font(name=F, size=9, italic=True, color="595959")
INPUT = Font(name=F, size=10, color="0000FF", bold=True)
YELLOW = PatternFill("solid", fgColor="FFF2CC")
THIN = Border(bottom=Side(style="thin", color="D9D9D9"))
FMT_D = "dd-mmm-yy"
FMT_P = "0%"


def header(ws, row, cols, widths=None):
    for j, c in enumerate(cols, 1):
        cell = ws.cell(row=row, column=j, value=c)
        cell.font, cell.fill = H_FONT, H_FILL
        cell.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
    ws.row_dimensions[row].height = 32
    if widths:
        for j, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(j)].width = w


def main(salida=None):
    data, filas = B.build(fetch="--fetch" in sys.argv)
    corte = date.fromisoformat(data["foto_vigente"])
    salida = salida or os.path.join(B.CMI_DIR, f"Fechas_Compromiso_Features_{corte:%Y%m%d}.xlsx")
    wb = Workbook()

    # ── Resumen (se llena al final, con fórmulas sobre las hojas de proyecto) ──
    wr = wb.active
    wr.title = "Resumen"
    cods = sorted(filas)

    # ── Hojas por proyecto ──
    COLS = ["ID Feature", "Funcionalidad", "Estado Azure", "ID Épica (Parent)", "Épica / Estado interno CU",
            "Foco (453)", "Iteración", "Asignado", "Fecha inicio", "Fecha compromiso", "Entrega real",
            "Duración planeada (días)", "HU activas", "HU al 100%", "% Táctico HU", "Cerrada por HU",
            "Estado compromiso", "Días vencida (+) / faltantes", "Línea base compromiso", "Reprog. compromiso",
            "Reprog. inicio", "En medición CMI", "Casuísticas", "Modificada por (Azure)",
            "Compromiso original (Azure)", "Desviación vs original (días cal)", "Veces movido (histórico)"]
    WID = [11, 48, 22, 12, 28, 9, 22, 26, 11, 12, 11, 11, 8, 8, 9, 9, 15, 12, 12, 9, 9, 9, 48, 24, 13, 13, 11]
    CORTE = "Resumen!$C$4"
    rango = {}
    for cod in cods:
        ws = wb.create_sheet(cod)
        ws["A1"] = f"Proyecto {NOMBRES.get(cod, cod)} · fechas de compromiso de las funcionalidades"
        ws["A1"].font = TITLE
        foto = data["proyectos"][cod]["foto"]
        ws["A2"] = (f"Foto Azure {foto} · corte de cálculo en Resumen!C4 · línea base {data['linea_base']}"
                    + ("" if data["proyectos"][cod].get("lb_disponible") else " (pendiente: aún no hay foto desde esa fecha)")
                    + " · Estado compromiso y días se recalculan con la fecha de corte.")
        ws["A2"].font = NOTE
        header(ws, 4, COLS, WID)
        regs = sorted(filas[cod], key=lambda r: (ORDEN_EST.get(r["Estado compromiso"], 9),
                                                 r["Compromiso"] or date(2100, 1, 1), r["Titulo"]))
        r0 = 5
        for k, r in enumerate(regs):
            i = r0 + k
            vals = [int(r["ID"]) if r["ID"].isdigit() else r["ID"], r["Titulo"], r["Estado Azure"],
                    int(r["Parent"]) if r["Parent"].isdigit() else r["Parent"], r["Epica"], r["Foco"],
                    r["Iteracion"], r["Asignado"], r["Inicio"], r["Compromiso"], r["Entrega Real"]]
            for j, v in enumerate(vals, 1):
                ws.cell(row=i, column=j, value=v)
            ws.cell(row=i, column=12, value=f'=IF(AND(ISNUMBER(I{i}),ISNUMBER(J{i})),J{i}-I{i},"")')
            ws.cell(row=i, column=13, value=r["HU"])
            ws.cell(row=i, column=14, value=r["HU 100%"])
            ws.cell(row=i, column=15, value=r["Tactico"])
            ws.cell(row=i, column=16, value=f'=IF(AND(M{i}>0,N{i}=M{i}),"Sí","No")')
            ws.cell(row=i, column=17, value=(
                f'=IF(OR(LEFT(LOWER(C{i}),1)="x",LOWER(C{i})="removed"),"Removida",'
                f'IF(P{i}="Sí","Cerrada",IF(NOT(ISNUMBER(J{i})),"Sin compromiso",'
                f'IF(J{i}<{CORTE},"Vencida",IF(J{i}-{CORTE}<=7,"Por vencer","En plazo")))))'))
            ws.cell(row=i, column=18, value=(
                f'=IF(Q{i}="Vencida",{CORTE}-J{i},IF(OR(Q{i}="Por vencer",Q{i}="En plazo"),J{i}-{CORTE},""))'))
            ws.cell(row=i, column=19, value=r["LB Compromiso"])
            ws.cell(row=i, column=20, value=r["Reprog"])
            ws.cell(row=i, column=21, value=r["Reprog Inicio"])
            ws.cell(row=i, column=22, value="Sí" if r["En CMI"] else "No")
            ws.cell(row=i, column=23, value="; ".join(CASOS[c][0] for c in r["Casos"] if c in CASOS))
            ws.cell(row=i, column=24, value=r["Modificada por"])
            ws.cell(row=i, column=25, value=r["Original Compromiso"])
            ws.cell(row=i, column=26, value=f'=IF(AND(ISNUMBER(J{i}),ISNUMBER(Y{i})),J{i}-Y{i},"")')
            ws.cell(row=i, column=27, value=r["Movidas Compromiso"])
            for j in range(1, len(COLS) + 1):
                c = ws.cell(row=i, column=j)
                c.font, c.border = BODY, THIN
            for j in (9, 10, 11, 19, 25):
                ws.cell(row=i, column=j).number_format = FMT_D
            ws.cell(row=i, column=15).number_format = FMT_P
            ws.cell(row=i, column=2).alignment = Alignment(wrap_text=False)
        last = r0 + len(regs) - 1
        rango[cod] = (r0, max(last, r0))
        ws.freeze_panes = "C5"
        ws.auto_filter.ref = f"A4:{get_column_letter(len(COLS))}{max(last, 4)}"
        ws.cell(row=4, column=15).comment = Comment(
            "Promedio de las HU activas con la Escala PMO del tablero (100% prod., 75% UAT, 50% pre-UAT, 20% QA/dev, 0%). "
            "Valor calculado por build_fechas_feature.py con hu_escala_item del CMI al corte de HU vigente.", "PMO")
        ws.cell(row=4, column=16).comment = Comment(
            "Regla PMO 07-dic-2026: la Feature se cierra cuando TODAS sus HU activas están al 100% "
            "(terminada / entregada / en producción), no por el estado de la Feature en Azure.", "PMO")
        ws.cell(row=4, column=25).comment = Comment(
            "Primera Target Date que tuvo la Feature en Azure, según su historial de revisiones "
            "(reporting/workitemrevisions). Permite ver cuánto se ha movido el compromiso desde que se fijó.", "PMO")
        ws.cell(row=4, column=19).comment = Comment(
            "Primer compromiso registrado desde el 09-dic-2026. Si la Feature no tenía fecha ese día, "
            "la línea base es la primera que se le asigne después.", "PMO")

    # ── Sin fechas: funcionalidades abiertas sin relación completa de fechas ──
    wsf = wb.create_sheet("Sin fechas")
    wsf["A1"] = "Funcionalidades abiertas sin fecha de inicio y/o de compromiso"
    wsf["A1"].font = TITLE
    wsf["A2"] = "Abiertas = no removidas y no cerradas por HU. Ordenadas por proyecto y número de HU."
    wsf["A2"].font = NOTE
    cf = ["Proyecto", "ID Feature", "Funcionalidad", "Estado Azure", "Épica / Estado interno CU", "Asignado",
          "Fecha inicio", "Fecha compromiso", "Falta", "HU activas", "% Táctico HU", "En medición CMI"]
    header(wsf, 4, cf, [12, 11, 50, 22, 28, 26, 11, 12, 22, 9, 9, 9])
    i = 5
    for cod in cods:
        for r in sorted(filas[cod], key=lambda r: -r["HU"]):
            if r["Estado compromiso"] in ("removida", "cerrada"):
                continue
            if r["Inicio"] and r["Compromiso"]:
                continue
            falta = ("Inicio y compromiso" if not r["Inicio"] and not r["Compromiso"]
                     else "Compromiso" if not r["Compromiso"] else "Inicio")
            vals = [cod, int(r["ID"]) if r["ID"].isdigit() else r["ID"], r["Titulo"], r["Estado Azure"], r["Epica"],
                    r["Asignado"], r["Inicio"], r["Compromiso"], falta, r["HU"], r["Tactico"],
                    "Sí" if r["En CMI"] else "No"]
            for j, v in enumerate(vals, 1):
                c = wsf.cell(row=i, column=j, value=v)
                c.font, c.border = BODY, THIN
            wsf.cell(row=i, column=7).number_format = FMT_D
            wsf.cell(row=i, column=8).number_format = FMT_D
            wsf.cell(row=i, column=11).number_format = FMT_P
            i += 1
    wsf.freeze_panes = "D5"
    wsf.auto_filter.ref = f"A4:L{max(i - 1, 4)}"

    # ── Casuísticas (una fila por Feature y casuística) ──
    wc = wb.create_sheet("Casuísticas")
    wc["A1"] = "Casuísticas detectadas por funcionalidad"
    wc["A1"].font = TITLE
    wc["A2"] = "Una fila por funcionalidad y casuística. La descripción de cada casuística está en la hoja Leyenda."
    wc["A2"].font = NOTE
    cc = ["Proyecto", "ID Feature", "Funcionalidad", "Estado Azure", "Casuística", "Fecha inicio",
          "Fecha compromiso", "HU activas", "HU al 100%", "Asignado", "En medición CMI"]
    header(wc, 4, cc, [12, 11, 50, 22, 32, 11, 12, 9, 9, 26, 9])
    i = 5
    for caso in CASOS:
        for cod in cods:
            for r in filas[cod]:
                if caso not in r["Casos"]:
                    continue
                vals = [cod, int(r["ID"]) if r["ID"].isdigit() else r["ID"], r["Titulo"], r["Estado Azure"],
                        CASOS[caso][0], r["Inicio"], r["Compromiso"], r["HU"], r["HU 100%"], r["Asignado"],
                        "Sí" if r["En CMI"] else "No"]
                for j, v in enumerate(vals, 1):
                    c = wc.cell(row=i, column=j, value=v)
                    c.font, c.border = BODY, THIN
                wc.cell(row=i, column=6).number_format = FMT_D
                wc.cell(row=i, column=7).number_format = FMT_D
                i += 1
    last_c = max(i - 1, 5)
    wc.freeze_panes = "D5"
    wc.auto_filter.ref = f"A4:K{last_c}"

    # ── Reprogramaciones (bitácora desde la línea base) ──
    wp = wb.create_sheet("Reprogramaciones")
    wp["A1"] = "Reprogramaciones de fechas comprometidas (desde la línea base)"
    wp["A1"].font = TITLE
    wp["A2"] = ("Fuente: CAMBIOS_FECHAS_<cod>.csv de la GitHub Action (revisiones de Azure). No incluye la primera "
                "asignación de una fecha que estaba vacía.")
    wp["A2"].font = NOTE
    cp = ["Proyecto", "ID Feature", "Funcionalidad", "Campo", "Fecha anterior", "Fecha nueva", "Días corridos",
          "Fecha del cambio", "Autor", "Detectado en captura"]
    header(wp, 4, cp, [12, 11, 48, 12, 12, 12, 10, 18, 28, 14])
    i = 5
    for b in sorted(data["cambios"], key=lambda x: (x["cod"], x.get("Fecha_Cambio", ""))):
        ant, nue = B._d(b.get("Anterior")), B._d(b.get("Nuevo"))
        vals = [b["cod"], int(b["ID"]) if str(b["ID"]).isdigit() else b["ID"], b.get("Titulo"), b.get("Campo"),
                ant, nue, None, b.get("Fecha_Cambio"), b.get("Autor"), b.get("Detectado_En_Captura")]
        for j, v in enumerate(vals, 1):
            c = wp.cell(row=i, column=j, value=v)
            c.font, c.border = BODY, THIN
        wp.cell(row=i, column=7, value=f'=IF(AND(ISNUMBER(E{i}),ISNUMBER(F{i})),F{i}-E{i},"")').font = BODY
        wp.cell(row=i, column=5).number_format = FMT_D
        wp.cell(row=i, column=6).number_format = FMT_D
        i += 1
    if i == 5:
        wp["A5"] = (f"Sin reprogramaciones registradas desde la línea base ({data['linea_base']}) "
                    f"a la foto del {data['foto_vigente']}.")
        wp["A5"].font = NOTE
    wp.freeze_panes = "A5"

    # ── Historial Azure: todos los movimientos de fechas ya asignadas, desde que se creó cada Feature ──
    wh = wb.create_sheet("Historial Azure")
    wh["A1"] = "Historial de movimientos de fechas en Azure DevOps (desde la creación de cada funcionalidad)"
    wh["A1"].font = TITLE
    wh["A2"] = ("Fuente: revisiones de cada Feature en Azure (reporting/workitemrevisions). Solo cambios de una fecha que ya "
                "existía; la primera asignación no se lista.")
    wh["A2"].font = NOTE
    chh = ["Proyecto", "ID Feature", "Funcionalidad", "Campo", "Fecha anterior", "Fecha nueva", "Días corridos",
           "Fecha del cambio", "Autor", "¿Antes o después de la línea base?"]
    header(wh, 4, chh, [12, 11, 48, 12, 12, 12, 10, 14, 28, 16])
    i = 5
    for cod in cods:
        for r in filas[cod]:
            for x in r["Historial"]:
                vals = [cod, int(r["ID"]) if r["ID"].isdigit() else r["ID"], r["Titulo"], x[1], B._d(x[2]), B._d(x[3]),
                        None, B._d(x[0]), x[4], "Después" if x[0] >= data["linea_base"] else "Antes"]
                for j, v in enumerate(vals, 1):
                    c = wh.cell(row=i, column=j, value=v)
                    c.font, c.border = BODY, THIN
                wh.cell(row=i, column=7, value=f'=IF(AND(ISNUMBER(E{i}),ISNUMBER(F{i})),F{i}-E{i},"")').font = BODY
                for j in (5, 6, 8):
                    wh.cell(row=i, column=j).number_format = FMT_D
                i += 1
    wh.freeze_panes = "D5"
    wh.auto_filter.ref = f"A4:J{max(i - 1, 4)}"

    # ── Resumen ──
    wr["A1"] = "Fechas de compromiso de las funcionalidades · consolidado PMO"
    wr["A1"].font = TITLE
    wr["A2"] = (f"Fuente: Azure DevOps (Start Date / Target Date de cada Feature), foto {data['foto_vigente']} "
                f"de la GitHub Action de Tableros · línea base {data['linea_base']}"
                + ("" if data["lb_disponible"] else " (pendiente: aún no hay foto desde esa fecha)")
                + f" · generado {data['generado']}")
    wr["A2"].font = NOTE
    wr["A4"], wr["B4"] = "Fecha de corte del cálculo", None
    wr["A4"].font = BOLD
    wr["C4"] = corte
    wr["C4"].number_format = FMT_D
    wr["C4"].font, wr["C4"].fill = INPUT, YELLOW
    wr["D4"] = "← editable: Estado compromiso y días de cada hoja se recalculan con esta fecha (por defecto, la fecha de la foto)."
    wr["D4"].font = NOTE

    RC = ["Proyecto", "Nombre", "Features totales", "Removidas", "Vigentes", "Cerradas por HU", "Abiertas",
          "Abiertas con inicio y compromiso", "% abiertas con fechas", "Sin compromiso", "Vencidas", "Por vencer (≤7 d)",
          "En plazo", "Reprogramadas", "Posible fecha de relleno", "Sin HU (vigentes)", "Fuera medición CMI",
          "Compromiso movido (histórico)"]
    header(wr, 6, RC, [11, 26, 10, 10, 10, 11, 10, 13, 11, 11, 10, 10, 10, 13, 11, 11, 11, 13])
    i = 7
    for cod in cods:
        a, z = rango[cod]
        s = f"'{cod}'!"
        q, ccol, icol, jcol = f"{s}$Q${a}:$Q${z}", f"{s}$C${a}:$C${z}", f"{s}$I${a}:$I${z}", f"{s}$J${a}:$J${z}"
        f = {
            1: cod, 2: NOMBRES.get(cod, cod),
            3: f"=COUNTA({s}$A${a}:$A${z})",
            4: f'=COUNTIF({q},"Removida")',
            5: f"=C{i}-D{i}",
            6: f'=COUNTIF({q},"Cerrada")',
            7: f"=E{i}-F{i}",
            8: (f'=SUMPRODUCT(({q}<>"Removida")*({q}<>"Cerrada")*ISNUMBER({icol})*ISNUMBER({jcol}))'),
            9: f'=IF(G{i}=0,"",H{i}/G{i})',
            10: f'=COUNTIF({q},"Sin compromiso")',
            11: f'=COUNTIF({q},"Vencida")',
            12: f'=COUNTIF({q},"Por vencer")',
            13: f'=COUNTIF({q},"En plazo")',
            14: f'=SUMPRODUCT(({q}<>"Removida")*((({s}$T${a}:$T${z})+({s}$U${a}:$U${z}))>0))',
            15: f'=COUNTIFS({q},"<>Removida",{q},"<>Cerrada",{s}$W${a}:$W${z},"*relleno*")',
            16: f'=COUNTIFS({q},"<>Removida",{s}$M${a}:$M${z},0)',
            17: f'=COUNTIF({s}$V${a}:$V${z},"No")',
            18: f'=COUNTIFS({q},"<>Removida",{s}$AA${a}:$AA${z},">0")',
        }
        for j, v in f.items():
            c = wr.cell(row=i, column=j, value=v)
            c.font, c.border = BODY, THIN
        wr.cell(row=i, column=9).number_format = FMT_P
        i += 1
    tot = i
    wr.cell(row=tot, column=1, value="TOTAL").font = BOLD
    for j in range(3, 19):
        col = get_column_letter(j)
        v = f"=SUM({col}7:{col}{tot - 1})" if j != 9 else f'=IF(G{tot}=0,"",H{tot}/G{tot})'
        c = wr.cell(row=tot, column=j, value=v)
        c.font = BOLD
    wr.cell(row=tot, column=9).number_format = FMT_P
    for j in range(1, 19):
        wr.cell(row=tot, column=j).fill = PatternFill("solid", fgColor="D9E1F2")
    wr.freeze_panes = "C7"

    # matriz casuísticas x proyecto (COUNTIFS sobre la hoja Casuísticas)
    r0 = tot + 3
    wr.cell(row=r0 - 1, column=1, value="Casuísticas por proyecto (número de funcionalidades)").font = Font(name=F, size=12, bold=True, color="1F3864")
    header(wr, r0, ["Casuística", "Descripción"] + cods + ["Total"])
    wr.column_dimensions["A"].width = 30
    wr.column_dimensions["B"].width = 60
    for k, (code, (nom, desc)) in enumerate(CASOS.items()):
        i = r0 + 1 + k
        wr.cell(row=i, column=1, value=nom).font = BOLD
        c = wr.cell(row=i, column=2, value=desc)
        c.font, c.alignment = BODY, Alignment(wrap_text=True, vertical="top")
        for j, cod in enumerate(cods, 3):
            wr.cell(row=i, column=j,
                    value=f"=COUNTIFS('Casuísticas'!$A$5:$A${last_c},\"{cod}\",'Casuísticas'!$E$5:$E${last_c},$A{i})").font = BODY
        jt = 3 + len(cods)
        wr.cell(row=i, column=jt,
                value=f"=SUM({get_column_letter(3)}{i}:{get_column_letter(jt - 1)}{i})").font = BOLD
        for j in range(1, jt + 1):
            wr.cell(row=i, column=j).border = THIN

    # ── Leyenda ──
    wl = wb.create_sheet("Leyenda")
    wl["A1"] = "Leyenda y supuestos"
    wl["A1"].font = TITLE
    notas = [
        ("Fuente de fechas", "Azure DevOps · Microsoft.VSTS.Scheduling.StartDate (Fecha inicio) y TargetDate (Fecha compromiso) de cada Feature; "
         "Custom.FechadeEntregaReal donde existe. Capturadas a diario por la GitHub Action del repo Tableros (scripts/pull_azure_fechas_feature.py)."),
        ("Fecha en Azure", "Azure guarda la fecha a las 05:00 UTC (medianoche Colombia); se toma el día calendario de Colombia."),
        ("Línea base", f"Primera foto desde el {data['linea_base']} (decisión PMO 07-dic-2026). Si la Feature no tenía compromiso ese día, "
         "su línea base es la primera fecha que se le asigne después; llenar una fecha vacía no cuenta como reprogramación."),
        ("Cerrada por HU", "Regla PMO 07-dic-2026: la Feature se cierra cuando TODAS sus HU activas están al 100% de la Escala PMO del tablero "
         "(terminada / entregada al cliente / en producción). El estado de la Feature en Azure no define el cierre."),
        ("Estado compromiso", "Fórmula en cada hoja: Removida (X. Removido) → Cerrada (todas las HU al 100%) → Sin compromiso (sin Target Date) → "
         "Vencida (compromiso < fecha de corte) → Por vencer (faltan ≤ 7 días) → En plazo."),
        ("Fecha de corte", "Resumen!C4 (celda amarilla, editable). Por defecto es la fecha de la foto de Azure."),
        ("Abiertas", "Vigentes (no removidas) que aún no están cerradas por HU. Incluye Features sin HU."),
        ("Posible fecha de relleno", "Un mismo compromiso repetido en >= 60% de las Features con fecha del proyecto (mínimo 5). Ej.: 31-dic-2026 en 461 y 020."),
        ("En medición CMI", "Sí = la Feature (o caso de uso en 453) está en el árbol que mide el tablero CMI. 348 y 421 excluyen épicas por decisión PMO."),
        ("453", "Las Features del 453 son los casos de uso (CU); la columna Épica muestra el estado interno del CU y Foco el foco asignado en el CMI."),
        ("Valores fijos", "HU activas, HU al 100% y % Táctico se calculan en Python con la escala del CMI (hu_escala_item) sobre el último corte de HU de Tableros; "
         "las columnas de estado, días, duración y todo el Resumen son fórmulas."),
        ("Compromiso original", "Primera Target Date que tuvo la Feature según el historial de revisiones de Azure. La hoja Historial Azure lista cada movimiento: de cuánto a cuánto, quién y cuándo."),
        ("Casuísticas", "Se calculan con la foto de Azure; las que dependen de la fecha (Vencida abierta) usan la fecha de la foto."),
    ]
    for k, (a, b) in enumerate(notas, 3):
        wl.cell(row=k, column=1, value=a).font = BOLD
        c = wl.cell(row=k, column=2, value=b)
        c.font, c.alignment = BODY, Alignment(wrap_text=True, vertical="top")
    k = 3 + len(notas) + 1
    wl.cell(row=k, column=1, value="Casuística").font = H_FONT
    wl.cell(row=k, column=1).fill = H_FILL
    wl.cell(row=k, column=2, value="Qué significa").font = H_FONT
    wl.cell(row=k, column=2).fill = H_FILL
    for n, (nom, desc) in enumerate(CASOS.values(), k + 1):
        wl.cell(row=n, column=1, value=nom).font = BODY
        c = wl.cell(row=n, column=2, value=desc)
        c.font, c.alignment = BODY, Alignment(wrap_text=True, vertical="top")
    wl.column_dimensions["A"].width = 32
    wl.column_dimensions["B"].width = 120

    # orden de hojas: Resumen, Sin fechas, Casuísticas, Reprogramaciones, proyectos..., Leyenda
    orden = ["Resumen", "Sin fechas", "Casuísticas", "Reprogramaciones", "Historial Azure"] + cods + ["Leyenda"]
    wb._sheets = [wb[n] for n in orden]
    wb.save(salida)
    print(salida)
    return salida


if __name__ == "__main__":
    main()
