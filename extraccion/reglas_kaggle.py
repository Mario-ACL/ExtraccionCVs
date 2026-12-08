"""Ruta de reglas en los 2,484 CVs de Kaggle: exactitud fuera de la muestra, por categoría y análisis de errores.

Las reglas de extraccion/reglas.py se escribieron viendo los CVs del banco de prueba, así que su 84.5 % en los 20
originales puede ser optimista. Aquí corren en todo el dataset de Kaggle contra la referencia del HTML de cada CV
(extraccion.sample.kaggle_reference), con las métricas de extraccion.kaggle_report. Los CVs se dividen en:

- vistos (24): los de la muestra; con 20 de ellos (el banco de prueba) se afinaron las reglas;
- desarrollo (1,223) y prueba (1,237): los otros 2,460, a la mitad dentro de cada categoría con semilla fija. El de
  desarrollo es para el análisis de errores, la ablación y los cambios a las reglas; el de prueba solo se mide, para
  tener una cifra que no esté afinada a sus propios errores.

Cada puesto de la referencia se clasifica por su primer error: el CV no tiene sección de experiencia detectada, la
sección no tiene ningún puesto, el puesto no se encontró, o se encontró con el cargo, las fechas o la descripción mal.

La primera corrida lee las palabras de cada PDF con pdfplumber (lo lento: ~0.5 s por CV, en paralelo) y arma la
referencia del HTML; las guarda en salidas/reglas_kaggle/ y las corridas siguientes solo aplican las reglas.

Salidas en salidas/evaluacion/reglas_kaggle/ (versión 1) o salidas/evaluacion/reglas_kaggle/reglas_v2/: resumen.md,
resumen.json, por_cv.csv y por_puesto.csv.
Uso: uv run python -m extraccion.reglas_kaggle [--version reglas|reglas_v2] [--procesos N]
"""
import argparse
import csv
import gzip
import json
import os
import random
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from statistics import mean

from rapidfuzz import fuzz

from extraccion import config, reglas
from extraccion.dates import parse_range
from extraccion.evaluate import JOB_MATCH_THRESHOLD, SECTION_MATCH_THRESHOLD, greedy_match, job_similarity, kaggle_scores
from extraccion.kaggle_report import aggregate, fully_correct, job_checks, split_titles
from extraccion.pdf_text import normalize_for_match
from extraccion.sample import kaggle_reference
from extraccion.schema import CVExtraction, clean_jobs

CACHE_DIR = config.OUT_DIR / "reglas_kaggle"
OUT = config.EVAL_DIR / "reglas_kaggle"
DEFAULT_PROCESSES = max(1, (os.cpu_count() or 2) - 2)
# Primer error de cada puesto de la referencia, en el orden en que se revisa.
ERRORS = {
    "sin_seccion": "El CV no tiene sección de experiencia detectada",
    "sin_puestos": "La sección de experiencia no tiene ningún puesto",
    "no_encontrado": "El puesto no se encontró (hay otros puestos)",
    "cargo": "Encontrado, cargo incorrecto",
    "fechas": "Encontrado, fechas incorrectas",
    "descripcion": "Encontrado, descripción menos de 90 % igual",
    "correcto": "Completamente correcto",
}
MONTHS = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?(?=\W|$)", re.IGNORECASE)


def kaggle_cvs() -> list[dict]:
    """Los CVs de Kaggle con su categoría, su PDF y su partición (vistos, desarrollo o prueba)."""
    csv.field_size_limit(10**9)
    with open(config.KAGGLE_CSV, encoding="utf-8") as fh:
        rows = [{"id": r["ID"], "categoria": r["Category"]} for r in csv.DictReader(fh)]
    manifest = json.loads(config.MANIFEST.read_text(encoding="utf-8"))
    seen = {e["cv_id"].rsplit("_", 1)[1] for e in manifest if e["fuente"].startswith("kaggle")}
    bank = {e["cv_id"].rsplit("_", 1)[1] for e in manifest if e["fuente"] == "kaggle" and e.get("grupo") == "kaggle_prueba"}
    rng = random.Random(config.KAGGLE_SEED)
    by_category = defaultdict(list)
    for row in rows:
        by_category[row["categoria"]].append(row)
    for category in sorted(by_category):
        unseen = sorted((r for r in by_category[category] if r["id"] not in seen), key=lambda r: int(r["id"]))
        rng.shuffle(unseen)
        for n, row in enumerate(unseen):
            row["particion"] = "desarrollo" if n < len(unseen) // 2 else "prueba"
    for row in rows:
        row.setdefault("particion", "vistos")
        row["banco"] = row["id"] in bank
        row["ruta"] = str(config.KAGGLE_PDF_DIR / row["categoria"] / f"{row['id']}.pdf")
    return rows


def cache_path(cv_id: str):
    return CACHE_DIR / f"{cv_id}.json.gz"


def prepare(task: tuple[str, str, str]) -> str:
    """Guarda las palabras del PDF y la referencia del HTML de un CV. Devuelve el error de lectura, si lo hubo."""
    cv_id, pdf_path, html = task
    error = ""
    try:
        pages = reglas.read_pages(pdf_path)
    except Exception as exc:  # un PDF dañado cuenta como CV sin texto, no detiene la corrida
        pages, error = [], f"{type(exc).__name__}: {exc}"
    data = {"paginas": pages, "referencia": kaggle_reference(html), "error": error}
    temporary = cache_path(cv_id).with_suffix(".tmp")
    with gzip.open(temporary, "wt", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    temporary.replace(cache_path(cv_id))
    return error


# Constantes de las reglas que se pueden variar (barrido de parámetros en extraccion.reglas_ablacion).
PARAMETERS = ("LINE_TOLERANCE", "GUTTER_MAX_SHARE", "HEADER_MATCH", "MAX_HEADER_WORDS", "MAX_ANCHOR_WORDS", "INDENT")
DEFAULTS = {**reglas.COMPONENTES, **{name: getattr(reglas, name) for name in PARAMETERS}}


def configure(overrides: dict) -> None:
    """Deja las reglas como vienen y aplica una variante: componentes apagados o constantes con otro valor."""
    unknown = set(overrides) - set(DEFAULTS)
    if unknown:
        raise ValueError(f"reglas no tiene estos componentes ni constantes: {sorted(unknown)}")
    for key, value in {**DEFAULTS, **overrides}.items():
        if key in reglas.COMPONENTES:
            reglas.COMPONENTES[key] = value
        else:
            setattr(reglas, key, value)


def evaluate(task: tuple[dict, dict]) -> tuple[dict, list[dict]]:
    cv, overrides = task
    configure(overrides)
    with gzip.open(cache_path(cv["id"]), "rt", encoding="utf-8") as fh:
        data = json.load(fh)
    return score(cv, reglas.extract_pages(data["paginas"]), data["referencia"], data["error"])


def date_shape(text: str) -> str:
    """"Aug 2014 to Current" -> "Mes 9999 to Current": la forma de un texto de fechas, para agruparlos."""
    return re.sub(r"\d", "9", MONTHS.sub("Mes", text)).strip()


def score(cv: dict, output: dict, reference: dict, error: str = "") -> tuple[dict, list[dict]]:
    """Las métricas de kaggle_report para un CV y el primer error de cada puesto de su referencia."""
    record = {"salida": {**output, "experiencias": clean_jobs(output["experiencias"])}}  # la limpieza de todos los brazos
    row = {key: cv[key] for key in ("id", "categoria", "particion", "banco")}
    row.update(error=error, costo_usd=0.0, **kaggle_scores(record, reference))
    row["cargos_separados"] = split_titles(record, reference)

    has_section = any(s["tipo"] == "experiencia" for s in output["secciones"])
    jobs = CVExtraction.model_validate(record["salida"]).experiencias
    ref_jobs = reference["experiencias"]
    partner = {j: i for i, j, _ in greedy_match(jobs, ref_jobs, job_similarity, JOB_MATCH_THRESHOLD)}
    job_rows = []
    for j, ref in enumerate(ref_jobs):
        item = {"id": cv["id"], "categoria": cv["categoria"], "particion": cv["particion"], "n": j + 1,
                "puesto_ref": ref["puesto"], "fechas_ref": ref["fechas_texto"],
                "forma_fechas": date_shape(ref["fechas_texto"]),
                "fechas_reconocidas": parse_range(ref["fechas_texto"]) is not None}
        if j in partner:
            pred = jobs[partner[j]]
            checks = job_checks(pred, ref)
            item.update(checks, puesto_pred=pred.puesto, fechas_pred=pred.fechas_texto)
            # Cargo estricto: el cargo completo, sin palabras de más (la prueba normal compara conjuntos de palabras y
            # acepta "Company Name | City , State Operations Manager" para "Operations Manager").
            item["puesto_estricto"] = not ref["puesto"].strip() or fuzz.ratio(
                normalize_for_match(pred.puesto), normalize_for_match(ref["puesto"])) >= 90
            dates_ok = checks["inicio_ok"] and checks["fin_ok"] and checks["actual_ok"]
            item["error"] = ("correcto" if fully_correct(checks) else "cargo" if not checks["puesto_ok"]
                             else "fechas" if not dates_ok else "descripcion")
        else:
            item["error"] = "sin_seccion" if not has_section else "sin_puestos" if not jobs else "no_encontrado"
        job_rows.append(item)
    row["puestos_correctos"] = sum(item["error"] == "correcto" for item in job_rows)
    row["puestos_correctos_estricto"] = sum(item["error"] == "correcto" and item["puesto_estricto"] for item in job_rows)

    detected = [normalize_for_match(s["encabezado"]) for s in output["secciones"] if s["encabezado"]]
    missing = [s["encabezado"] for s in reference["secciones"] if s["encabezado"] and not any(
        fuzz.ratio(normalize_for_match(s["encabezado"]), d) >= SECTION_MATCH_THRESHOLD for d in detected)]
    row["seccion_experiencia"] = has_section
    row["encabezado_experiencia_ref"] = next((s["encabezado"] for s in reference["secciones"] if s["codigo"] == "EXPR"), "")
    row["encabezados_no_detectados"] = " | ".join(missing)
    return row, job_rows


def run_variants(cvs: list[dict], variants: dict[str, dict],
                 processes: int = DEFAULT_PROCESSES) -> dict[str, tuple[list[dict], list[dict]]]:
    """Corre cada variante de las reglas en los CVs y los puntúa, en paralelo y desde las palabras guardadas.

    variants: {nombre: cambios a las reglas}, por ejemplo {"base": {}, "sin_columnas": {"columnas": False}}.
    Devuelve {nombre: (filas por CV, filas por puesto)}.
    """
    tasks = [(cv, overrides) for overrides in variants.values() for cv in cvs]
    with ProcessPoolExecutor(processes) as pool:
        results = list(pool.map(evaluate, tasks, chunksize=16))
    out = {}
    for n, name in enumerate(variants):
        chunk = results[n * len(cvs):(n + 1) * len(cvs)]
        out[name] = ([row for row, _ in chunk], [job for _, jobs in chunk for job in jobs])
    return out


def run(cvs: list[dict], version: str = "reglas", processes: int = DEFAULT_PROCESSES) -> tuple[list[dict], list[dict]]:
    """Una versión de las reglas (reglas.VERSIONES): "reglas" (la 1) o "reglas_v2" (con las correcciones)."""
    return run_variants(cvs, {version: reglas.VERSIONES[version]}, processes)[version]


def summarize(rows: list[dict]) -> dict:
    out = aggregate(rows)
    for name in ("secciones", "puestos"):
        p, r = out[f"{name}_p"], out[f"{name}_r"]
        out[f"{name}_f1"] = 2 * p * r / (p + r) if p and r else None
    labeled = [r for r in rows if r["puestos_ref"]]
    reference_jobs = sum(r["puestos_ref"] for r in labeled)
    out["puestos_correctos_estricto"] = sum(r["puestos_correctos_estricto"] for r in labeled) / reference_jobs if reference_jobs else None
    out["cvs_con_puestos"] = len(labeled)
    out["puestos_en_referencia"] = sum(r["puestos_ref"] for r in labeled)
    out["cvs_todo_correcto"] = mean(r["puestos_correctos"] == r["puestos_ref"] for r in labeled) if labeled else None
    out["cvs_nada_correcto"] = mean(r["puestos_correctos"] == 0 for r in labeled) if labeled else None
    return out


def pct(value) -> str:
    return "—" if value is None else f"{value:.1%}"


SUMMARY_ROWS = [
    ("CVs (con puestos etiquetados)", None), ("Puestos en la referencia", "puestos_en_referencia"),
    ("**Puestos completamente correctos**", "puestos_correctos"),
    ("Completamente correctos, con cargo estricto", "puestos_correctos_estricto"),
    ("Puestos: precisión", "puestos_p"), ("Puestos: exhaustividad", "puestos_r"), ("Puestos: F1", "puestos_f1"),
    ("Secciones con título: precisión", "secciones_p"), ("Secciones con título: exhaustividad", "secciones_r"),
    ("Secciones con título: F1", "secciones_f1"), ("Cargo correcto (emparejados)", "puesto_exacto"),
    ("Inicio correcto", "inicio_ok"), ("Fin correcto", "fin_ok"), ("Actual correcto", "actual_ok"),
    ("Similitud de descripción", "descripcion_similitud"), ("Líneas de descripción recuperadas", "descripcion_lineas_recuperadas"),
    ("CVs con todos sus puestos correctos", "cvs_todo_correcto"), ("CVs sin ningún puesto correcto", "cvs_nada_correcto"),
]


def summary_table(columns: list[tuple[str, dict]]) -> list[str]:
    lines = ["| Métrica | " + " | ".join(name for name, _ in columns) + " |", "|---|" + "---|" * len(columns)]
    for label, key in SUMMARY_ROWS:
        if key is None:
            cells = [f"{s['cvs']:,} ({s['cvs_con_puestos']:,})" for _, s in columns]
        elif key == "puestos_en_referencia":
            cells = [f"{s[key]:,}" for _, s in columns]
        else:
            cells = [pct(s[key]) for _, s in columns]
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    return lines


def report(rows: list[dict], job_rows: list[dict]) -> tuple[list[str], dict]:
    def where(keep):
        return [r for r in rows if keep(r)]

    groups = {"banco": where(lambda r: r["banco"]), "vistos": where(lambda r: r["particion"] == "vistos"),
              "desarrollo": where(lambda r: r["particion"] == "desarrollo"), "prueba": where(lambda r: r["particion"] == "prueba")}
    summaries = {name: summarize(selected) for name, selected in groups.items()}
    lines = ["# Ruta de reglas en todo Kaggle", "",
             "Referencia: el HTML de LiveCareer de cada CV. Mismas métricas y limpieza que `extraccion.kaggle_report`. "
             "Las reglas se afinaron con el banco de prueba; desarrollo y prueba son CVs que no se habían visto.", "",
             "## Por partición", ""]
    lines += summary_table([("Banco de prueba (20)", summaries["banco"]), ("Vistos (24)", summaries["vistos"]),
                            ("Desarrollo", summaries["desarrollo"]), ("Prueba", summaries["prueba"])])
    read_errors = [r for r in rows if r["error"]]
    if read_errors:
        lines += ["", f"PDFs que no se pudieron leer: {len(read_errors)} ({', '.join(r['id'] for r in read_errors[:10])})"]

    dev = groups["desarrollo"]
    dev_jobs = [j for j in job_rows if j["particion"] == "desarrollo"]
    lines += ["", "## Por categoría (desarrollo)", "",
              "| Categoría | CVs | Puestos | Completamente correctos | Puestos: exhaustividad | Secciones: F1 |", "|---|---|---|---|---|---|"]
    by_category = defaultdict(list)
    for row in dev:
        by_category[row["categoria"]].append(row)
    category_summaries = {category: summarize(selected) for category, selected in by_category.items()}
    for category, s in sorted(category_summaries.items(), key=lambda item: -(item[1]["puestos_correctos"] or 0)):
        lines.append(f"| {category} | {s['cvs']} | {s['puestos_en_referencia']} | {pct(s['puestos_correctos'])} | "
                     f"{pct(s['puestos_r'])} | {pct(s['secciones_f1'])} |")

    counts = Counter(j["error"] for j in dev_jobs)
    lines += ["", "## Primer error de cada puesto (desarrollo)", "", "| Primer error | Puestos | Porcentaje |", "|---|---|---|"]
    lines += [f"| {label} | {counts[key]:,} | {pct(counts[key] / len(dev_jobs))} |" for key, label in ERRORS.items()]
    date_errors = [j for j in dev_jobs if j["error"] == "fechas"]
    if date_errors:
        lines += ["", "Entre los puestos con fechas incorrectas: " + ", ".join(
            f"{field} mal en {sum(not j[f'{field}_ok'] for j in date_errors):,}" for field in ("inicio", "fin", "actual")) + "."]

    no_section = [r for r in dev if r["puestos_ref"] and not r["seccion_experiencia"]]
    headers = Counter(r["encabezado_experiencia_ref"] or "(sin encabezado)" for r in no_section)
    lost = Counter()
    for r in no_section:
        lost[r["encabezado_experiencia_ref"] or "(sin encabezado)"] += r["puestos_ref"]
    lines += ["", f"## CVs sin sección de experiencia detectada (desarrollo): {len(no_section)}", "",
              "Encabezado de experiencia que trae el HTML:", "", "| Encabezado | CVs | Puestos perdidos |", "|---|---|---|"]
    lines += [f"| {header} | {n} | {lost[header]} |" for header, n in headers.most_common(15)]

    missed_headers = Counter(h for r in dev for h in r["encabezados_no_detectados"].split(" | ") if h)
    lines += ["", "## Encabezados de la referencia que no se detectaron (desarrollo)", "", "| Encabezado | CVs |", "|---|---|"]
    lines += [f"| {header} | {n} |" for header, n in missed_headers.most_common(20)]

    missed = [j for j in dev_jobs if j["error"] in ("sin_puestos", "no_encontrado")]
    shapes = Counter((j["forma_fechas"], j["fechas_reconocidas"]) for j in missed)
    lines += ["", f"## Fechas de los puestos no encontrados (desarrollo, {len(missed):,} puestos)", "",
              "| Forma de las fechas en el HTML | Puestos | ¿La gramática de fechas la reconoce? |", "|---|---|---|"]
    lines += [f"| `{shape or '(vacío)'}` | {n} | {'sí' if known else 'no'} |" for (shape, known), n in shapes.most_common(15)]
    return lines, {"particiones": summaries, "categorias_desarrollo": category_summaries,
                   "errores_desarrollo": dict(counts)}


def write_csv(path, rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        fields = list(dict.fromkeys(key for row in rows for key in row))
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def prepare_cache(cvs: list[dict], processes: int) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    missing = {cv["id"]: cv for cv in cvs if not cache_path(cv["id"]).exists()}
    if not missing:
        return
    csv.field_size_limit(10**9)
    with open(config.KAGGLE_CSV, encoding="utf-8") as fh:
        html = {r["ID"]: r["Resume_html"] for r in csv.DictReader(fh) if r["ID"] in missing}
    started = time.perf_counter()
    with ProcessPoolExecutor(processes) as pool:
        errors = list(pool.map(prepare, [(cv_id, cv["ruta"], html[cv_id]) for cv_id, cv in missing.items()], chunksize=8))
    print(f"Palabras y referencias de {len(missing):,} CVs en {time.perf_counter() - started:.0f} s "
          f"({sum(bool(e) for e in errors)} PDFs no se pudieron leer)")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", default="reglas", choices=list(reglas.VERSIONES))
    parser.add_argument("--procesos", type=int, default=DEFAULT_PROCESSES)
    args = parser.parse_args()
    cvs = kaggle_cvs()
    prepare_cache(cvs, args.procesos)
    started = time.perf_counter()
    rows, job_rows = run(cvs, args.version, args.procesos)
    print(f"Reglas ({args.version}) y puntuación de {len(rows):,} CVs en {time.perf_counter() - started:.0f} s")
    out = OUT if args.version == "reglas" else OUT / args.version
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "por_cv.csv", rows)
    write_csv(out / "por_puesto.csv", job_rows)
    lines, summary = report(rows, job_rows)
    if args.version != "reglas":
        lines[0] += f" ({args.version})"
    (out / "resumen.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "resumen.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(lines))
    print(f"\nArchivos en {out.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()
