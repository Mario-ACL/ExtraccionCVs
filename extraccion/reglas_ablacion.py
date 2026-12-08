"""Ablación de la ruta de reglas: cuánto aporta cada componente y qué tan sensibles son sus parámetros.

Corre las reglas en la partición de desarrollo de Kaggle (ver extraccion.reglas_kaggle) con:

1. cada componente de reglas.COMPONENTES apagado, uno a la vez, y el método mínimo: todos apagados menos la búsqueda
   dentro de la sección de experiencia (encabezados exactos del léxico, fechas como anclas y el texto de la línea
   de fechas como cargo);
2. un barrido de cada parámetro (PARAMETERS de reglas_kaggle), con los demás como vienen.

Solo usa la partición de desarrollo, para que la de prueba siga limpia si después se cambian las reglas con base en
estos resultados.

Salidas en salidas/evaluacion/reglas_kaggle/: ablacion.md, ablacion.csv y ablacion.json.
Uso: uv run python -m extraccion.reglas_ablacion [--procesos N]
"""
import argparse
import json
import sys
import time

from extraccion import config
from extraccion.reglas_kaggle import (DEFAULT_PROCESSES, DEFAULTS, OUT, kaggle_cvs, pct, prepare_cache, run_variants,
                                      summarize, write_csv)

COMPONENT_LABELS = {
    "solo_experiencia": "Buscar puestos solo en la sección de experiencia",
    "columnas": "Detector de columnas",
    "encabezado_difuso": "Encabezados con similitud difusa",
    "encabezado_con_estilo": "Encabezados largos que destacan por su estilo",
    "fecha_sola": "Fecha sola como ancla",
    "linea_arriba": "Cargo en la línea de arriba de las fechas",
    "lexico_cargos": "Léxico de cargos",
    "pistas_empresa": "Pistas de empresa",
    "separador_lugar": "Separador entre empresa y lugar",
    "sangria": "Sangría para separar la descripción",
}
MINIMAL = "Método mínimo (léxico exacto y fechas)"
SWEEPS = {
    "LINE_TOLERANCE": [0.5, 1, 2, 3, 5, 8],
    "GUTTER_MAX_SHARE": [0.0, 0.01, 0.03, 0.06, 0.12],
    "HEADER_MATCH": [70, 80, 88, 95, 100],
    "MAX_HEADER_WORDS": [2, 3, 5, 7, 10],
    "MAX_ANCHOR_WORDS": [6, 10, 16, 24, 40],
    "INDENT": [0, 2, 4, 8, 16, 32],
}
METRICS = [("puestos_correctos", "Completamente correctos"), ("puestos_p", "Puestos: precisión"),
           ("puestos_r", "Puestos: exhaustividad"), ("secciones_f1", "Secciones: F1"),
           ("puesto_exacto", "Cargo correcto"), ("descripcion_similitud", "Similitud de descripción")]


def variants() -> dict[str, dict]:
    out = {"base": {}}
    out.update({f"sin_{name}": {name: False} for name in COMPONENT_LABELS})
    out["minimo"] = {name: False for name in COMPONENT_LABELS if name != "solo_experiencia"}
    for name, values in SWEEPS.items():
        out.update({f"{name}={value}": {name: value} for value in values if value != DEFAULTS[name]})
    return out


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--procesos", type=int, default=DEFAULT_PROCESSES)
    args = parser.parse_args()
    cvs = kaggle_cvs()
    prepare_cache(cvs, args.procesos)
    dev = [cv for cv in cvs if cv["particion"] == "desarrollo"]
    plan = variants()
    started = time.perf_counter()
    results = run_variants(dev, plan, args.procesos)
    print(f"{len(plan)} variantes en {len(dev):,} CVs de desarrollo, {time.perf_counter() - started:.0f} s")
    summaries = {name: summarize(rows) for name, (rows, _) in results.items()}
    base = summaries["base"]

    def delta(s):
        return (s["puestos_correctos"] - base["puestos_correctos"]) * 100

    table = []
    for name, overrides in plan.items():
        s = summaries[name]
        if name == "base":
            kind, label, value = "base", "Reglas completas", ""
        elif name == "minimo":
            kind, label, value = "componentes", MINIMAL, ""
        elif name.startswith("sin_"):
            kind, label, value = "componente", COMPONENT_LABELS[name[4:]], ""
        else:
            (parameter, value), = overrides.items()
            kind, label = "parametro", parameter
        table.append({"variante": name, "tipo": kind, "etiqueta": label, "valor": value,
                      "delta_puntos": round(delta(s), 2), **{key: s[key] for key, _ in METRICS}})

    header = "| " + " | ".join(label for _, label in METRICS) + " |"
    lines = ["# Ablación de la ruta de reglas", "",
             f"Partición de desarrollo de Kaggle: {base['cvs']:,} CVs y {base['puestos_en_referencia']:,} puestos. "
             "Δ es el cambio en puestos completamente correctos, en puntos, contra las reglas completas.", "",
             "## Un componente apagado a la vez", "",
             "| Variante | Δ " + header, "|---|---|" + "---|" * len(METRICS)]
    rows = [r for r in table if r["tipo"] in ("base", "componente", "componentes")]
    rows = rows[:1] + sorted(rows[1:], key=lambda r: r["delta_puntos"])
    for r in rows:
        lines.append(f"| {r['etiqueta']} | {r['delta_puntos']:+.1f} | " + " | ".join(pct(r[key]) for key, _ in METRICS) + " |")
    lines += ["", "## Barrido de parámetros", "", "| Parámetro | Valor | Δ " + header, "|---|---|---|" + "---|" * len(METRICS)]
    for parameter, values in SWEEPS.items():
        for value in values:
            r = next((r for r in table if r["etiqueta"] == parameter and r["valor"] == value), None)
            if r is None:  # el valor de las reglas
                r = {**table[0], "delta_puntos": 0.0}
                shown = f"**{value}** (actual)"
            else:
                shown = str(value)
            lines.append(f"| {parameter} | {shown} | {r['delta_puntos']:+.1f} | " + " | ".join(pct(r[key]) for key, _ in METRICS) + " |")

    OUT.mkdir(parents=True, exist_ok=True)
    write_csv(OUT / "ablacion.csv", table)
    (OUT / "ablacion.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / "ablacion.json").write_text(json.dumps({"filas": table, "barridos": SWEEPS, "actuales": {k: DEFAULTS[k] for k in SWEEPS}},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(lines))
    print(f"\nArchivos en {OUT.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()
