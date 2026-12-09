# -*- coding: utf-8 -*-
"""Regenera los textos estáticos del Tablero (PROJ_CALLOUT_META, op base de ALL,
PROJ_DATES_META y cabecera) a partir de data_func.json / data_453_cpe.json.

Uso:  python actualizar_callouts.py   (se ejecuta solo al final de sync_funcionalidades.py)
Respeta las reglas especiales: 419 (Local 466), 456 (6 hitos), 397 (57 épicas),
453 (CUs) no cambia su etiqueta (416 y POS se miden por funcionalidades desde el 09-dic-2026), solo sus cifras vivas cuando aplica.
"""
import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HTML = ROOT / "Tablero_CMI_PMO.html"
MES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]


def fmt_pct(x):
    return f"{x * 100:.1f}".replace(".", ",") + "%"


def fmt_date(iso):
    y, m, d = (int(v) for v in iso[:10].split("-"))
    return f"{d:02d}-{MES[m - 1]}-{y}"


def set_field(line, field, value):
    return re.sub(rf'({field}: ")[^"]*(")', lambda m: m.group(1) + value + m.group(2), line, count=1)


SIN_PRODUCCION = {"461"}  # proyectos cuyo estado terminal no es producción (ver homologación V2)


def main():
    html = HTML.read_text(encoding="utf-8")
    P = json.loads((ROOT / "data_func.json").read_text(encoding="utf-8"))["proyectos"]
    cpe = json.loads((ROOT / "data_453_cpe.json").read_text(encoding="utf-8")).get("cmi") or {}

    block_m = re.search(r"const PROJ_CALLOUT_META = \{\n(.*?)\n\};", html, re.S)
    lines = block_m.group(1).split("\n")
    out = []
    for ln in lines:
        km = re.match(r'\s*"([0-9A-Z]+)":', ln)
        k = km.group(1) if km else None
        c = (P.get(k) or {}).get("cmi") if k else None
        if k in ("397", "456") or not c:
            out.append(ln)
            continue
        if k == "419":
            ft, fe = c.get("feat_total"), c.get("feat_ent")
            ln = set_field(ln, "sub", f"{ft} Funcionalidades en Azure")
            ln = set_field(ln, "ent", f"{fe} en prod.")
            ln = set_field(ln, "pct", f"{fmt_pct(fe / ft)} cerrado")
        elif k == "POS":
            # POS se mide por funcionalidades (decisión PMO 09-dic-2026): 355 + 416 con HU
            n355, n416 = P["355"]["cmi"]["n"], P["416"]["cmi"]["n"]
            ln = set_field(ln, "tag", f"Azure · {c['n']} Func.")
            ln = set_field(ln, "sub", f"{c['n']} Funcionalidades ({n355} del 355 + {n416} del 416)")
            ln = set_field(ln, "ent", f"{c['d']} en prod.")
            ln = set_field(ln, "pct", f"{fmt_pct(c['estrategico'])} cerrado")
        else:
            n, d = c["n"], c["d"]
            ln = set_field(ln, "tag", f"Azure · {n} Func.")
            ln = re.sub(r'(sub: ")\d+( Funcionalidades)', lambda m: f"{m.group(1)}{n}{m.group(2)}", ln, count=1)
            # 461 es interno y no llega a producción: su estado final es "7.2 Aprobación por cliente a QA"
            ln = set_field(ln, "ent", f"{d} terminadas" if k in SIN_PRODUCCION else f"{d} en prod.")
            ln = set_field(ln, "pct", f"{fmt_pct(c['estrategico'])} cerrado")
        out.append(ln)
    # 453 (Casos de Uso) desde data_453_cpe.json
    for i, ln in enumerate(out):
        if ln.lstrip().startswith('"453"') and cpe:
            ln = set_field(ln, "tag", f"Azure · {cpe['n']} CUs")
            ln = re.sub(r'(sub: ")\d+( Casos de Uso)', lambda m: f"{m.group(1)}{cpe['n']}{m.group(2)}", ln, count=1)
            ln = set_field(ln, "ent", f"{cpe['d']} CUs al 100%")
            ln = set_field(ln, "pct", f"{fmt_pct(cpe['estrategico'])} cerrado · {fmt_pct(cpe['tactico'])} táctico")
            out[i] = ln
    html = html[: block_m.start(1)] + "\n".join(out) + html[block_m.end(1):]

    # Texto de alcance de 421
    if "421" in P:
        html = re.sub(r"Medición oficial sobre \d+ Funcionalidades de Producto",
                      f"Medición oficial sobre {P['421']['cmi']['n']} Funcionalidades de Producto", html)
        c421 = P['421']['cmi']
        html = re.sub(r'"421":\{src:"[^"]*",av:\[true,"[^"]*"\],ent:\[true,"[^"]*"\]\}',
                      lambda m: ('"421":{src:"Azure DevOps · %d Funcionalidades de Producto (2 frentes)",'
                                 'av:[true,"Promedio CMI de las %d funcionalidades de producto (las que aún no tienen HU cuentan con 0%%)."],'
                                 'ent:[true,"%d de %d funcionalidades de producto al 100%% formal en producción."]}'
                                 % (c421['n'], c421['n'], c421['d'], c421['n'])), html, count=1)

    # Respaldo estático del op en ALL (se usa si no carga data_func.json)
    for k, pr in P.items():
        c = pr.get("cmi")
        if not c or k in ("419", "456", "397"):
            continue
        pat = re.compile(rf'(id:"{re.escape(k)}",[^\n]*?op:\{{)av:[0-9.]+,ent:[0-9./]+,n:\d+,d:\d+')
        html = pat.sub(lambda m: f"{m.group(1)}av:{c['tactico']:.4f},ent:{c['d']}/{c['n']},n:{c['n']},d:{c['d']}", html, count=1)
        html = re.sub(rf'(id:"{re.escape(k)}",[^\n]*?featTotal:)\d+,featEnt:\d+',
                      lambda m: f"{m.group(1)}{c.get('feat_total', c['n'])},featEnt:{c.get('feat_ent', c['d'])}", html, count=1)

    # Fecha operativa estática (cabecera y PROJ_DATES_META)
    corte = max(pr.get("corte") or "" for pr in P.values())
    fd, ymd = fmt_date(corte), corte[:10].replace("-", "")
    html = re.sub(r'(<b id="hdr-corte-op">)[^<]*(</b>)', lambda m: m.group(1) + fd + m.group(2), html)
    dm = re.search(r"const PROJ_DATES_META = \{\n(.*?)\n\};", html, re.S)
    blk = re.sub(r'(opDate: ")\d{2}-[A-Za-z]{3}-\d{4}', lambda m: m.group(1) + fd, dm.group(1))
    blk = re.sub(r"_2026\d{4}\.csv", f"_{ymd}.csv", blk)
    blk = re.sub(r"(Azure V2 \(|· |Corte )\d{2}-[A-Za-z]{3}-2026(\))", lambda m: m.group(1) + fd + m.group(2), blk)
    html = html[: dm.start(1)] + blk + html[dm.end(1):]

    HTML.write_text(html, encoding="utf-8")
    print(f"Tablero actualizado a corte operativo {fd} (generado {date.today()})")


if __name__ == "__main__":
    main()
