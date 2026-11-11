"""Funciones de apoyo del cuaderno de demostración (demo_extraccion_cvs.ipynb). No llaman a ninguna API.

Privacidad: solo muestran texto e imágenes de CVs de Kaggle (públicos y anonimizados). De los CVs reales de
Necodex solo devuelven cifras agregadas, sin nombres de archivo, texto ni imágenes.
"""
import io
import json
import re
import textwrap
import typing
from collections import Counter
from statistics import mean, median

import matplotlib.pyplot as plt
import pandas as pd
import pdfplumber
import pypdfium2 as pdfium
from matplotlib.ticker import PercentFormatter
from rapidfuzz import fuzz

from extraccion import config, prompt
from extraccion.dates import parse_range
from extraccion.evaluate import JOB_MATCH_THRESHOLD, greedy_match, job_similarity, load_responses
from extraccion.graficas import GRID, INK, INK_2, SURFACE, grouped_bars, style
from extraccion.kaggle_report import VARIANTS, aggregate, score_record
from extraccion.pdf_text import normalize_for_match
from extraccion.reglas import split_columns
from extraccion.schema import FullExtraction
from extraccion.score import extraction_of, load_reference, score_arm
from extraccion.triage import triage

ARM_LABELS = {"reglas": "Reglas", "local": "Qwen3.5-9B local", "v33": "Haiku 5.5 (v3.3)", "pdf": "Haiku 5.5 (v1)",
              "v2": "Haiku 5.5 (v2)", "v3": "Haiku 5.5 (v3)", "v31": "Haiku 5.5 (v3.1)", "v32": "Haiku 5.5 (v3.2)",
              "v33_rep2": "Haiku 5.5 (v3.3, réplica)", "v33_alto": "Haiku 5.5 (v3.3, esfuerzo alto)",
              "referencia": "Opus 5.5 (clave)"}
KEY_LABELS = {"referencia_v3": "Clave de Opus con el prompt v3", "referencia_v31": "Clave de Opus con el prompt v3.1",
              "referencia": "Clave de Opus con el prompt v3.2"}
# Los mismos colores que las gráficas de AVANCES.md (extraccion/graficas.py).
ARM_COLORS = {"reglas": "#1baf7a", "local": "#eb6834", "v33": "#2a78d6"}
DIGITAL = ("kaggle", "kaggle_es", "kaggle_2col")
FORMAT_NOTES = {
    "kaggle": "El PDF del dataset, tal cual",
    "kaggle_es": "El HTML traducido al español (con Haiku) y convertido a PDF",
    "kaggle_2col": "El HTML reacomodado en dos columnas, con barra lateral",
    "kaggle_img": "Cada página como escaneo: gris, 150 ppp, girada, con ruido; sin capa de texto",
    "kaggle_foto": "Cada página como foto de celular: perspectiva, luz dispareja, desenfoque; sin capa de texto",
}
CODE_NAMES = {"NAME": "Nombre", "SUMM": "Resumen", "HILT": "Aspectos destacados", "EXPR": "Experiencia",
              "EDUC": "Educación", "SKLL": "Habilidades", "ACCM": "Logros", "AFIL": "Afiliaciones",
              "CERT": "Certificaciones", "INTR": "Intereses", "ADDI": "Información adicional", "LANG": "Idiomas",
              "CUST": "Sección personalizada", "PRIN": "Información personal", "WRKH": "Historial laboral",
              "PRES": "Presentaciones", "PUBL": "Publicaciones", "COMS": "Servicio comunitario", "MILI": "Experiencia militar",
              "AWAR": "Premios", "ALNK": "Enlaces", "CLNT": "Clientes", "EXCA": "Actividades extracurriculares",
              "PORT": "Portafolio", "OBJC": "Objetivo"}
DATE_CONNECTOR = re.compile(r"^(to|a|al|-|–|—)?$", re.IGNORECASE)
MONTH_NAMES = re.compile(r"\b(ene|enero|feb|febrero|mar|marzo|abr|abril|may|mayo|jun|junio|jul|julio|ago|agosto|sep|sept|"
                         r"septiembre|oct|octubre|nov|noviembre|dic|diciembre|jan|january|february|march|apr|april|june|"
                         r"july|aug|august|september|october|november|dec|december)\b", re.IGNORECASE)
DAY_MONTH = re.compile(r"\b\d{1,2}\s+(de\s+)?" + MONTH_NAMES.pattern[2:-2] + r"\b", re.IGNORECASE)


def pct(value) -> str:
    return "—" if value is None or value != value else f"{value:.1%}".replace("%", " %")


def as_percent(table: pd.DataFrame) -> pd.DataFrame:
    return table.map(pct)


def manifest() -> dict[str, dict]:
    return {e["cv_id"]: e for e in json.loads(config.MANIFEST.read_text(encoding="utf-8"))}


def kaggle_only(cv_id: str) -> dict:
    entry = manifest()[cv_id]
    if entry["fuente"] == "necodex":
        raise ValueError("Los CVs reales no se muestran: solo cifras agregadas.")
    return entry


def check_data() -> pd.DataFrame:
    """Qué datos y resultados hay en esta PC (el cuaderno los necesita; están fuera de git)."""
    entries = manifest()
    rows = [
        ("Kaggle: Resume.csv", "sí" if config.KAGGLE_CSV.exists() else "NO", "2,484 CVs con su texto y su HTML"),
        ("Kaggle: banco de pruebas", sum(e.get("grupo") == "kaggle_prueba" for e in entries.values()),
         "20 originales + 40 variantes"),
        ("CVs reales (Necodex)", sum(e["fuente"] == "necodex" for e in entries.values()), "solo se muestran cifras agregadas"),
    ]
    for arm in ("reglas", "local", "v33", "referencia"):
        rows.append((f"Respuestas guardadas: {ARM_LABELS[arm]}", len(list((config.RESP_DIR / arm).glob("*.json"))), ""))
    return pd.DataFrame(rows, columns=["Dato", "Disponible", "Nota"]).set_index("Dato")


# --- Esquema y prompts ----------------------------------------------------------------------------------------------

def _describe(annotation) -> str:
    origin, args = typing.get_origin(annotation), typing.get_args(annotation)
    if origin is list:
        inner = args[0]
        return f"lista de objetos: {', '.join(inner.model_fields)}" if hasattr(inner, "model_fields") else "lista de textos"
    if origin is typing.Literal:
        return "uno de: " + ", ".join(args)
    if hasattr(annotation, "model_fields"):
        return f"objeto: {', '.join(annotation.model_fields)}"
    return "texto" if annotation is str else getattr(annotation, "__name__", str(annotation))


def schema_table() -> pd.DataFrame:
    """Los campos de primer nivel del esquema completo y lo que contiene cada uno."""
    return pd.DataFrame([(name, _describe(field.annotation)) for name, field in FullExtraction.model_fields.items()],
                        columns=["Campo", "Contenido"]).set_index("Campo")


def prompt_table() -> pd.DataFrame:
    """Tamaño y estructura de cada versión del prompt."""
    versions = [("v1 y v2", prompt.SYSTEM_PROMPT, "Solo secciones y experiencia"),
                ("v3", prompt.SYSTEM_PROMPT_V3, "Todo el CV, rediseñado con bloques XML, un ejemplo y una lista de revisión"),
                ("v3.1", prompt.SYSTEM_PROMPT_V31, "Reglas tras comparar la v3 con la primera clave"),
                ("v3.2", prompt.SYSTEM_PROMPT_V32, "Reglas tras revisar errores en CVs reales y en Kaggle"),
                ("v3.3", prompt.SYSTEM_PROMPT_V33, "Las últimas reglas; la de producción")]
    return pd.DataFrame([(name, f"{len(text):,}", len(set(re.findall(r"<([a-z_]+)>", text))), note) for name, text, note in versions],
                        columns=["Versión", "Caracteres", "Bloques XML", "Qué cambió"]).set_index("Versión")


def prompt_blocks(text: str = prompt.SYSTEM_PROMPT_V33) -> pd.DataFrame:
    """Los bloques XML de un prompt, en orden, con su tamaño y su primera línea."""
    rows = []
    for match in re.finditer(r"<([a-z_]+)>\n(.*?)\n</\1>", text, re.DOTALL):
        body = match.group(2).strip()
        first = body.split("\n")[0]
        rows.append((match.group(1), f"{len(body):,}", first[:90] + ("…" if len(first) > 90 else "")))
    return pd.DataFrame(rows, columns=["Bloque", "Caracteres", "Empieza con"]).set_index("Bloque")


# --- Exploración de datos -------------------------------------------------------------------------------------------

def kaggle_dataset() -> pd.DataFrame:
    """El Resume Dataset completo, con columnas derivadas del HTML (secciones, puestos y fechas)."""
    df = pd.read_csv(config.KAGGLE_CSV)
    df["caracteres"] = df["Resume_str"].str.len()
    df["secciones"] = df["Resume_html"].map(lambda html: [CODE_NAMES.get(c, c) for c in re.findall(r'id="SECTION_([A-Z]+)\d*', html)])
    df["puestos"] = df["Resume_html"].str.count('class="jobtitle"')
    df["fechas"] = df["Resume_html"].map(job_dates)
    return df


def job_dates(html: str) -> list[str]:
    """El texto de fechas de cada puesto en un HTML de Kaggle ("Aug 2014 to Current").

    Algunos HTML marcan también el conector como fecha (<span class="jobdates"> to </span>): se descarta.
    """
    jobs = []
    for block in re.split(r'class="jobtitle"', html)[1:]:
        spans = [re.sub(r"<[^>]+>", "", s).strip() for s in re.findall(r'class="jobdates"[^>]*>(.*?)</span>', block[:1500])]
        spans = [s for s in spans if not DATE_CONNECTOR.match(s)]
        if spans:
            jobs.append(" to ".join(spans[:2]) if len(spans) > 1 else spans[0])
    return jobs


def date_family(text: str) -> str:
    """Familia de formato de un texto de fechas: tipo de rango y nivel de detalle."""
    parsed = parse_range(text)
    if parsed is None:
        return "sin fecha reconocible"
    kind = {"rango": "rango", "fin": "solo fin", "unica": "fecha única"}.get(parsed["rol"])
    if parsed["rol"] == "inicio":
        kind = "hasta la actualidad" if parsed["actual"] else "rango abierto"
    if DAY_MONTH.search(text):
        detail = "día, mes y año"
    elif MONTH_NAMES.search(text):
        detail = "mes con nombre"
    elif re.search(r"\b\d{1,2}\s*[/.-]\s*(19|20)\d{2}\b|\b(19|20)\d{2}\s*[/.-]\s*\d{1,2}\b", text):
        detail = "mes en número"
    else:
        detail = "solo año"
    return f"{kind} · {detail}"


def test_bench() -> pd.DataFrame:
    """El banco de pruebas de Kaggle: archivos, páginas y triage por formato."""
    entries = [e for e in manifest().values() if e.get("grupo") == "kaggle_prueba"]
    rows = []
    for fmt, label in VARIANTS.items():
        group = [e for e in entries if e["fuente"] == fmt]
        routes = Counter(triage(config.ROOT / e["ruta"])["ruta"] for e in group)
        rows.append({"Formato": label, "Archivos": len(group), "Páginas (prom.)": round(mean(e["paginas"] for e in group), 1),
                     # Los escaneos y las fotos no tienen capa de texto: 0 caracteres.
                     "Caracteres de texto por página (prom.)": f"{mean(e.get('caracteres_por_pagina', 0) for e in group):,.0f}",
                     "Ruta del triage": ", ".join(f"{k} ({v})" for k, v in routes.items()), "Cómo se hizo": FORMAT_NOTES[fmt]})
    return pd.DataFrame(rows).set_index("Formato")


def necodex_overview() -> pd.DataFrame:
    """Estadísticas por CV real, sin nombres de archivo ni contenido."""
    rows = []
    for cv_id, e in sorted(manifest().items()):
        if e["fuente"] != "necodex":
            continue
        plan = triage(config.ROOT / e["ruta"])
        rows.append({"cv_id": cv_id, "páginas": e["paginas"], "ruta del triage": plan["ruta"],
                     "caracteres por página": e["caracteres_por_pagina"], "capa OCR": e["capa_ocr"],
                     "glifos ilegibles": e["glifos_uso_privado"] + e["glifos_cid"], "tamaño (KB)": e["tamano_kb"]})
    return pd.DataFrame(rows).set_index("cv_id")


def reference_stats(arm: str = "referencia") -> dict:
    """Conteos agregados de la clave de los CVs reales: idioma, secciones, puestos y formatos de fecha."""
    reference = load_reference(arm)
    stats = {"idioma": Counter(), "secciones": Counter(), "puestos por CV": [], "estudios por CV": [],
             "habilidades por CV": [], "formato de fechas": Counter()}
    for record in reference.values():
        full = record["completo"]
        stats["idioma"][full["idioma"]] += 1
        stats["secciones"].update(s["tipo"] for s in full["secciones"])
        stats["puestos por CV"].append(len(full["experiencias"]))
        stats["estudios por CV"].append(len(full["educacion"]))
        stats["habilidades por CV"].append(len(full["habilidades"]))
        stats["formato de fechas"].update(date_family(job["fechas_texto"]) for job in full["experiencias"])
    return stats


def bar_counts(counts, title: str, top: int = 25, color: str = "#2a78d6", as_share: bool = False):
    """Barras horizontales de conteos (o de proporciones), de mayor a menor."""
    items = sorted(dict(counts).items(), key=lambda kv: kv[1], reverse=True)[:top]
    fig, ax = plt.subplots(figsize=(8, 0.3 * len(items) + 1.1))
    ax.barh([k for k, _ in items], [v for _, v in items], color=color, height=0.65)
    ax.invert_yaxis()
    for i, (_, value) in enumerate(items):
        ax.annotate(f"{value:.0%}" if as_share else f"{value:,}", (value, i), xytext=(3, 0), textcoords="offset points",
                    va="center", fontsize=8, color=INK)
    style(ax, title)
    ax.yaxis.grid(False)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    if as_share:
        ax.xaxis.set_major_formatter(PercentFormatter(1.0))
    fig.tight_layout()
    plt.close(fig)
    return fig


def histogram(values, title: str, xlabel: str, bins=20, color: str = "#2a78d6"):
    values = list(values)
    fig, ax = plt.subplots(figsize=(8, 3.2))
    ax.hist(values, bins=bins, color=color, edgecolor=SURFACE, linewidth=1.5)
    middle = median(values)
    ax.axvline(middle, color=INK, linewidth=1.2, linestyle="--")
    ax.annotate(f"mediana: {middle:,.0f}", (middle, ax.get_ylim()[1] * 0.92), xytext=(5, 0), textcoords="offset points",
                fontsize=8, color=INK, bbox={"boxstyle": "round,pad=0.25", "fc": SURFACE, "ec": "none", "alpha": 0.9})
    ax.set_xlabel(xlabel, color=INK_2)
    style(ax, title)
    fig.tight_layout()
    plt.close(fig)
    return fig


# --- Páginas y columnas ---------------------------------------------------------------------------------------------

def as_jpeg(fig, quality: int = 80):
    """La figura como JPEG para el cuaderno: las imágenes de páginas pesan 3 o 4 veces más en PNG."""
    from IPython.display import Image

    buffer = io.BytesIO()
    fig.savefig(buffer, format="jpeg", dpi=110, bbox_inches="tight", pil_kwargs={"quality": quality})
    return Image(data=buffer.getvalue(), format="jpeg")


def render_page(cv_id: str, page: int = 0, long_edge: int = 900):
    entry = kaggle_only(cv_id)
    document = pdfium.PdfDocument(config.ROOT / entry["ruta"])
    pdf_page = document[page]
    return pdf_page.render(scale=long_edge / max(pdf_page.get_size())).to_pil()


def show_pages(items: list[tuple[str, str]], page: int = 0, crop: float = 0.55):
    """La parte de arriba de la primera página de varios archivos de Kaggle, lado a lado."""
    fig, axes = plt.subplots(1, len(items), figsize=(4.2 * len(items), 5.5 * crop + 0.7), squeeze=False)
    for ax, (title, cv_id) in zip(axes[0], items):
        image = render_page(cv_id, page)
        width, height = image.size
        ax.imshow(image.crop((0, 0, width, int(height * crop))))
        ax.set_title(f"{title}\n{cv_id}", fontsize=9, color=INK)
        ax.axis("off")
    fig.set_facecolor(SURFACE)
    fig.tight_layout()
    plt.close(fig)
    return as_jpeg(fig)


def plot_columns(cv_id: str, page: int = 0):
    """Las palabras de la página, coloreadas por la columna que detecta la ruta de reglas (reglas.split_columns)."""
    entry = kaggle_only(cv_id)
    with pdfplumber.open(config.ROOT / entry["ruta"]) as pdf:
        pdf_page = pdf.pages[page]
        words = pdf_page.extract_words(extra_attrs=["fontname", "size"])
        parts = split_columns(words, pdf_page.width)
        page_width = pdf_page.width
    # split_columns devuelve [palabras] (una columna), [izquierda, derecha] o [cruzan el canal, izquierda, derecha].
    names = {1: ["Una sola columna"], 2: ["Columna izquierda", "Columna derecha"],
             3: ["Líneas que cruzan el canal (se leen primero)", "Columna izquierda", "Columna derecha"]}[len(parts)]
    colors = {1: ["#2a78d6"], 2: ["#1baf7a", "#2a78d6"], 3: ["#8a8984", "#1baf7a", "#2a78d6"]}[len(parts)]
    image = render_page(cv_id, page, long_edge=1100)
    scale = image.size[0] / page_width
    fig, ax = plt.subplots(figsize=(7, 9))
    ax.imshow(image)
    for part, color, name in zip(parts, colors, names):
        for n, w in enumerate(part):
            ax.add_patch(plt.Rectangle((w["x0"] * scale, w["top"] * scale), (w["x1"] - w["x0"]) * scale,
                                       (w["bottom"] - w["top"]) * scale, alpha=0.3, color=color, linewidth=0,
                                       label=f"{name} ({len(part)} palabras)" if n == 0 else None))
    if len(parts) > 1:
        left, right = parts[-2], parts[-1]
        gutter = (max(w["x1"] for w in left) + min(w["x0"] for w in right)) / 2 * scale
        ax.axvline(gutter, color=INK, linestyle="--", linewidth=1)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.01), ncol=1, frameon=False, fontsize=8)
    ax.set_title(f"Columnas detectadas por la ruta de reglas: {cv_id}, página {page + 1}", color=INK, fontsize=10)
    ax.axis("off")
    fig.set_facecolor(SURFACE)
    fig.tight_layout()
    plt.close(fig)
    return as_jpeg(fig)


# --- Resultados -----------------------------------------------------------------------------------------------------

def fmt_dates(job: dict) -> str:
    end = "actualidad" if job["actual"] else (job["fin"] or "?")
    return f"{job['inicio'] or '?'} → {end}"


def reference_jobs(cv_id: str) -> pd.DataFrame:
    """Los puestos de la referencia de un CV de Kaggle (sacada del HTML)."""
    kaggle_only(cv_id)
    jobs = json.loads((config.REF_DIR / f"{cv_id}.json").read_text(encoding="utf-8"))["experiencias"]
    return pd.DataFrame([{"Puesto": j["puesto"], "Empresa": j["empresa"], "Fechas (texto)": j["fechas_texto"],
                          "Inicio": j["inicio"], "Fin": j["fin"], "Actual": j["actual"],
                          "Descripción": f"{len(j['descripcion'].splitlines())} líneas, {len(j['descripcion']):,} caracteres"}
                         for j in jobs])


def jobs_table(cv_id: str, arms: list[str]) -> pd.DataFrame:
    """Cada puesto de la referencia (HTML de Kaggle) contra lo que extrajo cada ruta, con la métrica estricta."""
    kaggle_only(cv_id)
    reference = json.loads((config.REF_DIR / f"{cv_id}.json").read_text(encoding="utf-8"))["experiencias"]
    rows = []
    for arm in arms:
        path = config.RESP_DIR / arm / f"{cv_id}.json"
        if not path.exists():
            continue
        record = json.loads(path.read_text(encoding="utf-8"))
        pred = extraction_of(record)["experiencias"] if record.get("salida") else []
        partner = {j: i for i, j, _ in greedy_match(pred, reference, job_similarity, JOB_MATCH_THRESHOLD)}
        for j, ref in enumerate(reference):
            job = pred[partner[j]] if j in partner else None
            similarity = fuzz.ratio(normalize_for_match(job["descripcion"]), normalize_for_match(ref["descripcion"])) / 100 if job else None
            title_ok = bool(job) and (not ref["puesto"].strip() or fuzz.token_set_ratio(
                normalize_for_match(job["puesto"]), normalize_for_match(ref["puesto"])) >= 90)
            dates_ok = bool(job) and (job["inicio"], job["fin"], job["actual"]) == (ref["inicio"], ref["fin"], ref["actual"])
            rows.append({"Puesto (referencia)": ref["puesto"] or "(sin puesto)", "Fechas (referencia)": fmt_dates(ref),
                         "Ruta": ARM_LABELS.get(arm, arm), "Puesto extraído": job["puesto"] if job else "— no lo encontró",
                         "Fechas extraídas": fmt_dates(job) if job else "—", "Descripción igual": pct(similarity),
                         "¿Correcto?": "✓" if title_ok and dates_ok and (similarity or 0) >= 0.9 else "✗"})
    return pd.DataFrame(rows).set_index(["Puesto (referencia)", "Fechas (referencia)", "Ruta"])


def kaggle_results(arms: list[str]) -> tuple[pd.DataFrame, list[dict]]:
    """Puestos completamente correctos por formato y ruta (contra el HTML), y las filas por archivo."""
    entries = [e for e in manifest().values() if e.get("grupo") == "kaggle_prueba"]
    rows = []
    for arm in arms:
        responses = load_responses(config.RESP_DIR, arm)
        rows += [{"brazo": arm, **score_record(e, responses[e["cv_id"]])} for e in entries if e["cv_id"] in responses]
    groups = [(label, (fmt,)) for fmt, label in VARIANTS.items()] + [("digitales (40)", DIGITAL), ("todos (60)", tuple(VARIANTS))]
    table = {}
    for arm in arms:
        column = {}
        for label, formats in groups:
            selected = [r for r in rows if r["brazo"] == arm and r["variante"] in formats]
            expected = sum(e["fuente"] in formats for e in entries)
            column[label] = aggregate(selected)["puestos_correctos"] if selected and len(selected) == expected else None
        table[ARM_LABELS.get(arm, arm)] = column
    return pd.DataFrame(table), rows


NECODEX_METRICS = [("secciones_f1", "Secciones (F1)"), ("experiencias_r", "Puestos encontrados (recall)"),
                   ("experiencias_f1", "Puestos (F1)"), ("exp_puesto", "Puesto correcto"), ("exp_empresa", "Empresa correcta"),
                   ("exp_inicio", "Inicio correcto"), ("exp_fin", "Fin correcto"),
                   ("exp_lineas_recuperadas", "Líneas de la descripción recuperadas"),
                   ("exp_todo_correcto", "Experiencia completamente correcta"), ("cobertura", "Texto del CV capturado")]


def necodex_results(arms: list[str], key: str = "referencia", with_coverage: bool = True) -> pd.DataFrame:
    """Acuerdo con la clave de Opus en los 22 CVs reales, por campo (solo cifras agregadas)."""
    reference, entries = load_reference(key), manifest()
    table = {}
    for arm in arms:
        summary = score_arm(arm, reference, entries, with_coverage=with_coverage)[0]
        table[ARM_LABELS.get(arm, arm)] = {label: summary.get(metric) for metric, label in NECODEX_METRICS}
    return pd.DataFrame(table)


def key_dependence(arms: list[str], keys: list[str]) -> pd.DataFrame:
    """Experiencias completamente correctas de cada brazo (versión del prompt o clave) según la clave contra la que se mide."""
    entries = manifest()
    table = {}
    for key in keys:
        reference = load_reference(key)
        table[KEY_LABELS.get(key, key)] = {KEY_LABELS.get(arm, ARM_LABELS.get(arm, arm)):
                                           score_arm(arm, reference, entries, with_coverage=False)[0]["exp_todo_correcto"]
                                           for arm in arms}
    return pd.DataFrame(table)


def _hours(hours: float) -> str:
    return f"{hours * 60:.0f} min" if hours < 1 else f"{hours:,.0f} h"


def cost_table(arms: list[str], corpus: int = 4236) -> pd.DataFrame:
    """Tokens y costo por CV (en los 22 CVs reales), segundos por CV (mediana de todas las respuestas guardadas)
    y la proyección al corpus de Necodex."""
    rows = {}
    for arm in arms:
        records = [json.loads(p.read_text(encoding="utf-8")) for p in (config.RESP_DIR / arm).glob("*.json")]
        records = [r for r in records if r.get("salida")]
        real = [r for r in records if r["cv_id"].startswith("nec_")]
        seconds = median(r["latencia_s"] for r in records if r.get("latencia_s"))
        cost = mean(r.get("costo_usd", 0) for r in real)
        tokens_in = [r["tokens_entrada"] for r in real if r.get("tokens_entrada")]
        tokens_out = [r["tokens_salida"] for r in real if r.get("tokens_salida")]
        rows[ARM_LABELS.get(arm, arm)] = {
            "Respuestas guardadas": len(records),
            "Tokens de entrada por CV": f"{mean(tokens_in):,.0f}" if tokens_in else "—",
            "Tokens de salida por CV": f"{mean(tokens_out):,.0f}" if tokens_out else "—",
            "Segundos por CV (mediana)": f"{seconds:.1f}",
            "USD por CV (en vivo)": f"{cost:.4f}",
            f"{corpus:,} CVs: tiempo, un CV a la vez": _hours(corpus * seconds / 3600),
            f"{corpus:,} CVs: USD en vivo / por lote": f"{corpus * cost:,.0f} / {corpus * cost / 2:,.0f}",
        }
    return pd.DataFrame(rows)


def results_chart(table: pd.DataFrame, arms: list[str], title: str, label_row: int | None = None, note: str = ""):
    """Barras agrupadas de una tabla de proporciones (filas: grupos o métricas; columnas: rutas)."""
    series = [(ARM_LABELS.get(arm, arm), ARM_COLORS.get(arm, "#8a8984"),
               [0 if v is None or v != v else v for v in table[ARM_LABELS.get(arm, arm)]]) for arm in arms]
    fig, ax = plt.subplots(figsize=(10, 4.8))
    groups = [textwrap.fill(str(label), 14) for label in table.index]
    grouped_bars(ax, groups, series, label_group=label_row)
    # La leyenda va debajo de las etiquetas del eje: más abajo cuantas más líneas tengan.
    label_lines = max(group.count("\n") + 1 for group in groups)
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.12 - 0.055 * (label_lines - 2)), ncol=len(series),
              labelcolor=INK_2)
    style(ax, title)
    if note:
        fig.tight_layout(rect=(0, 0.05, 1, 1))
        fig.text(0.012, 0.015, note, fontsize=8, color=INK_2)
    else:
        fig.tight_layout()
    plt.close(fig)
    return fig
