"""Gráficas del reporte de avances (AVANCES.md), a partir de las evaluaciones guardadas. No llama a ningún modelo.

Lee salidas/evaluacion/ (kaggle_prueba, tres_rutas, todos_contra_referencia y todos_contra_referencia_v3) y las
respuestas de salidas/respuestas/, y escribe PNGs en docs/graficas/. Solo contienen cifras agregadas.

Uso: uv run python -m extraccion.graficas
"""
import csv
import glob
import json
import sys
from collections import defaultdict
from statistics import median

import matplotlib
import matplotlib.pyplot as plt

from extraccion import config

OUT = config.ROOT / "docs" / "graficas"
EVAL = config.EVAL_DIR
# Paleta categórica de referencia (primeros tres lugares, validados en todos los pares, modo claro).
ROUTES = [("reglas", "Reglas (sin LLM)", "#1baf7a"), ("local", "Qwen3.5-9B local", "#eb6834"),
          ("v33", "Claude Haiku 5.5 (v3.3)", "#2a78d6")]
SURFACE, INK, INK_2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"


def style(ax, title: str, ylabel: str = "") -> None:
    ax.set_facecolor(SURFACE)
    ax.figure.set_facecolor(SURFACE)
    ax.set_title(title, loc="left", color=INK, fontsize=12, pad=12)
    ax.set_ylabel(ylabel, color=INK_2)
    ax.tick_params(colors=INK_2, length=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def grouped_bars(ax, groups: list[str], series: list[tuple[str, str, list[float]]], label_group: int | None = None) -> None:
    width = 0.8 / len(series)
    for n, (label, color, values) in enumerate(series):
        xs = [g + (n - (len(series) - 1) / 2) * width for g in range(len(groups))]
        bars = ax.bar(xs, values, width=width * 0.92, color=color, label=label, edgecolor=SURFACE, linewidth=2)
        if label_group is not None:
            bar = bars[label_group]
            ax.annotate(f"{values[label_group]:.0%}", (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                        xytext=(0, 3), textcoords="offset points", ha="center", fontsize=8, color=INK)
    ax.set_xticks(range(len(groups)), groups)
    ax.set_ylim(0, 1.08)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=len(series), labelcolor=INK_2)


def kaggle_by_format() -> None:
    totals = defaultdict(lambda: [0, 0])
    for row in csv.DictReader(open(EVAL / "kaggle_prueba" / "por_cv.csv", encoding="utf-8-sig")):
        if row.get("puestos_ref") in (None, ""):
            continue
        for key in ((row["brazo"], row["variante"]), (row["brazo"], "todos")):
            totals[key][0] += int(row["puestos_correctos"])
            totals[key][1] += int(row["puestos_ref"])
    formats = [("kaggle", "Original\n(inglés)"), ("kaggle_es", "Español"), ("kaggle_2col", "Dos\ncolumnas"),
               ("kaggle_img", "Escaneo"), ("kaggle_foto", "Foto de\ncelular"), ("todos", "Todos\n(60)")]
    series = [(label, color, [totals[(arm, f)][0] / totals[(arm, f)][1] if totals[(arm, f)][1] else 0 for f, _ in formats])
              for arm, label, color in ROUTES]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    grouped_bars(ax, [label for _, label in formats], series, label_group=len(formats) - 1)
    style(ax, "Kaggle: puestos completamente correctos, por formato (contra el HTML)")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.text(0.012, 0.015, "Las reglas no tienen OCR: en escaneos y fotos no extraen nada (0 %).", fontsize=8, color=INK_2)
    fig.savefig(OUT / "kaggle_por_formato.png", dpi=160)
    plt.close(fig)


def necodex_three_routes() -> None:
    summary = json.load(open(EVAL / "tres_rutas" / "resumen.json", encoding="utf-8"))
    metrics = [("experiencias_r", "Puestos\nencontrados"), ("exp_puesto", "Puesto"), ("exp_empresa", "Empresa"),
               ("exp_inicio", "Inicio"), ("exp_lineas_recuperadas", "Líneas de la\ndescripción"),
               ("exp_todo_correcto", "Completamente\ncorrecto")]
    series = [(label, color, [summary[arm].get(m) or 0 for m, _ in metrics]) for arm, label, color in ROUTES]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    grouped_bars(ax, [label for _, label in metrics], series, label_group=len(metrics) - 1)
    style(ax, "Necodex (22 CVs reales): acuerdo con la clave de Opus, por campo de experiencia")
    fig.tight_layout()
    fig.savefig(OUT / "necodex_tres_rutas.png", dpi=160)
    plt.close(fig)


def haiku_versions() -> None:
    key32 = json.load(open(EVAL / "todos_contra_referencia" / "resumen.json", encoding="utf-8"))
    key3 = json.load(open(EVAL / "todos_contra_referencia_v3" / "resumen.json", encoding="utf-8"))
    arms = [("texto", "v1\ntexto"), ("pdf", "v1\nPDF"), ("v2", "v2"), ("v3", "v3"), ("v31", "v3.1"), ("v32", "v3.2"),
            ("v33", "v3.3")]
    xs = range(len(arms))
    fig, ax = plt.subplots(figsize=(9, 4.4))
    lines = [("Acuerdo con la clave v3.2", [key32[a]["exp_todo_correcto"] for a, _ in arms], "-", "#2a78d6"),
             ("Acuerdo con la clave v3", [key3[a]["exp_todo_correcto"] for a, _ in arms], "--", "#2a78d6"),
             ("Cobertura del texto del PDF", [key32[a]["cobertura"] for a, _ in arms], ":", INK_2)]
    for label, values, dash, color in lines:
        ax.plot(xs, values, dash, color=color, linewidth=2, marker="o", markersize=6, label=label,
                markeredgecolor=SURFACE, markeredgewidth=2)
        ax.annotate(label, (len(arms) - 1, values[-1]), xytext=(8, 0), textcoords="offset points", va="center",
                    fontsize=8, color=INK_2)
    ax.set_xticks(list(xs), [label for _, label in arms])
    ax.set_ylim(0.5, 1.02)
    ax.set_xlim(-0.3, len(arms) + 1.8)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    style(ax, "Haiku 5.5 de la v1 a la v3.3, en Necodex: acuerdo con cada clave y cobertura")
    ax.legend(frameon=False, loc="lower right", labelcolor=INK_2, fontsize=8, handlelength=4)
    fig.tight_layout()
    fig.savefig(OUT / "haiku_versiones.png", dpi=160)
    plt.close(fig)


def seconds_per_cv() -> None:
    def median_seconds(arm: str) -> float:
        values = [json.load(open(p, encoding="utf-8")).get("latencia_s") for p in glob.glob(str(config.RESP_DIR / arm / "*.json"))]
        values = [v for v in values if v]
        return median(values) if values else 0

    items = [("reglas", "Reglas", "#1baf7a"), ("local", "Qwen3.5-9B local", "#eb6834"),
             ("v33", "Haiku v3.3 (esfuerzo bajo)", "#2a78d6"), ("v33_alto", "Haiku v3.3 (esfuerzo alto)", "#2a78d6"),
             ("referencia", "Opus 5.5 (clave)", "#8a8984")]
    values = [median_seconds(arm) for arm, _, _ in items]
    fig, ax = plt.subplots(figsize=(9, 3.6))
    bars = ax.barh(range(len(items)), values, color=[c for _, _, c in items], height=0.6, edgecolor=SURFACE, linewidth=2)
    ax.set_yticks(range(len(items)), [label for _, label, _ in items])
    ax.invert_yaxis()
    ax.set_xscale("log")
    for bar, value in zip(bars, values):
        ax.annotate(f"{value:.1f} s" if value >= 1 else f"{value:.2f} s", (bar.get_width(), bar.get_y() + bar.get_height() / 2),
                    xytext=(4, 0), textcoords="offset points", va="center", fontsize=8, color=INK)
    style(ax, "Segundos por CV (mediana; escala logarítmica)")
    ax.yaxis.grid(False)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    fig.tight_layout()
    fig.savefig(OUT / "segundos_por_cv.png", dpi=160)
    plt.close(fig)


RULES_GREEN, NEUTRAL = "#1baf7a", "#8a8984"
RULES_EVAL = EVAL / "reglas_kaggle"
PARAMETER_LABELS = {
    "LINE_TOLERANCE": "Tolerancia de línea (pt)", "GUTTER_MAX_SHARE": "Líneas que cruzan el canal",
    "HEADER_MATCH": "Similitud de encabezado", "MAX_HEADER_WORDS": "Palabras de un encabezado",
    "MAX_ANCHOR_WORDS": "Palabras de la línea de fechas", "INDENT": "Sangría (pt)",
}


def figure_title(fig, text: str) -> None:
    """Título alineado a la izquierda de la figura (con etiquetas largas en el eje, el del eje se sale)."""
    fig.suptitle(text, x=0.012, ha="left", color=INK, fontsize=12)


def rules_errors() -> None:
    """Primer error de cada puesto de la referencia, en la partición de desarrollo."""
    from extraccion.reglas_kaggle import ERRORS
    counts = json.load(open(RULES_EVAL / "resumen.json", encoding="utf-8"))["errores_desarrollo"]
    total = sum(counts.values())
    items = [(label, counts.get(key, 0)) for key, label in ERRORS.items() if key != "correcto"]
    fig, ax = plt.subplots(figsize=(9, 3.6))
    bars = ax.barh(range(len(items)), [n / total for _, n in items], color=RULES_GREEN, height=0.6, edgecolor=SURFACE, linewidth=2)
    ax.set_yticks(range(len(items)), [label for label, _ in items])
    ax.invert_yaxis()
    for bar, (_, n) in zip(bars, items):
        ax.annotate(f"{n / total:.1%} ({n:,})", (bar.get_width(), bar.get_y() + bar.get_height() / 2), xytext=(4, 0),
                    textcoords="offset points", va="center", fontsize=8, color=INK)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    ax.set_xlim(0, max(n for _, n in items) / total * 1.25)
    style(ax, "")
    figure_title(fig, f"Reglas en Kaggle (desarrollo, {total:,} puestos): primer error de cada puesto")
    ax.yaxis.grid(False)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.text(0.012, 0.015, f"El {counts.get('correcto', 0) / total:.1%} restante quedó completamente correcto.", fontsize=8, color=INK_2)
    fig.savefig(OUT / "reglas_errores.png", dpi=160)
    plt.close(fig)


def rules_ablation() -> None:
    """Cambio en puestos completamente correctos al apagar cada componente de las reglas."""
    rows = json.load(open(RULES_EVAL / "ablacion.json", encoding="utf-8"))["filas"]
    items = sorted((r for r in rows if r["tipo"] in ("componente", "componentes")), key=lambda r: r["delta_puntos"])
    fig, ax = plt.subplots(figsize=(9, 4.8))
    colors = [NEUTRAL if r["tipo"] == "componentes" else RULES_GREEN for r in items]
    bars = ax.barh(range(len(items)), [r["delta_puntos"] for r in items], color=colors, height=0.6, edgecolor=SURFACE, linewidth=2)
    ax.set_yticks(range(len(items)), [("Todos apagados: " if r["tipo"] == "componentes" else "Sin ") + r["etiqueta"][0].lower()
                                      + r["etiqueta"][1:] for r in items])
    ax.invert_yaxis()
    for bar, r in zip(bars, items):
        value = r["delta_puntos"]
        ax.annotate(f"{value:+.1f}", (value, bar.get_y() + bar.get_height() / 2), xytext=(-4 if value < 0 else 4, 0),
                    textcoords="offset points", va="center", ha="right" if value < 0 else "left", fontsize=8, color=INK)
    ax.axvline(0, color=INK_2, linewidth=0.8)
    ax.set_xlim(min(r["delta_puntos"] for r in items) - 4, max(r["delta_puntos"] for r in items) + 3)
    ax.set_xlabel("Cambio en puestos completamente correctos (puntos)", color=INK_2)
    base = next(r for r in rows if r["tipo"] == "base")["puestos_correctos"]
    style(ax, "")
    figure_title(fig, f"Reglas en Kaggle (desarrollo): qué pasa al apagar cada componente (base: {base:.1%})")
    ax.yaxis.grid(False)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.text(0.012, 0.015, "Kaggle no tiene CVs a dos columnas: en las variantes de dos columnas del banco de prueba, "
             "sin el detector de columnas se pasa de 81.6 % a 6.1 %.", fontsize=8, color=INK_2)
    fig.savefig(OUT / "reglas_ablacion.png", dpi=160)
    plt.close(fig)


def rules_parameters() -> None:
    """Barrido de cada parámetro de las reglas, con los demás como vienen (partición de desarrollo)."""
    data = json.load(open(RULES_EVAL / "ablacion.json", encoding="utf-8"))
    base = next(r for r in data["filas"] if r["tipo"] == "base")
    fig, axes = plt.subplots(2, 3, figsize=(10, 5.6), sharey=True)
    for ax, (parameter, values) in zip(axes.flat, data["barridos"].items()):
        current = data["actuales"][parameter]
        scores = [base["puestos_correctos"] if value == current else
                  next(r for r in data["filas"] if r["etiqueta"] == parameter and r["valor"] == value)["puestos_correctos"]
                  for value in values]
        xs = range(len(values))
        ax.plot(xs, scores, color=RULES_GREEN, linewidth=2, marker="o", markersize=7, markeredgecolor=SURFACE, markeredgewidth=2)
        n = values.index(current)
        ax.plot([n], [scores[n]], marker="o", markersize=11, color=INK, markeredgecolor=SURFACE, markeredgewidth=2, zorder=3)
        ax.annotate(f"actual: {scores[n]:.1%}", (n, scores[n]), xytext=(0, 11), textcoords="offset points", ha="center",
                    fontsize=8, color=INK_2)
        ax.set_xticks(list(xs), [f"{v:g}" for v in values])
        ax.set_ylim(0, 1.05)
        ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
        style(ax, PARAMETER_LABELS[parameter])
        ax.title.set_fontsize(9.5)
    figure_title(fig, "Reglas en Kaggle (desarrollo): puestos completamente correctos al variar cada parámetro")
    fig.tight_layout()
    fig.savefig(OUT / "reglas_parametros.png", dpi=160)
    plt.close(fig)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    matplotlib.use("Agg")  # sin ventana: solo escribe los PNG (al importar el módulo, p. ej. desde el cuaderno, no se toca)
    OUT.mkdir(parents=True, exist_ok=True)
    kaggle_by_format()
    necodex_three_routes()
    haiku_versions()
    seconds_per_cv()
    if (RULES_EVAL / "ablacion.json").exists():
        rules_errors()
        rules_ablation()
        rules_parameters()
    else:
        print("Sin las gráficas de las reglas: corre antes extraccion.reglas_kaggle y extraccion.reglas_ablacion")
    print(f"Gráficas en {OUT.relative_to(config.ROOT)}: " + ", ".join(p.name for p in sorted(OUT.glob("*.png"))))


if __name__ == "__main__":
    main()
