"""Reporte de la prueba con Kaggle en varios formatos (ver kaggle_variants.py).

Compara cada respuesta contra la referencia del HTML (secciones con título y puestos, con las mismas métricas
que extraccion.evaluate) y mide la cobertura del texto. La métrica principal es "puestos completamente
correctos": la proporción de los puestos de la referencia que se encontraron con puesto, inicio, fin y actual
correctos y la descripción al menos 90 % igual. Tres vistas:

1. Principal: esa métrica por formato y brazo.
2. Por brazo: todas las métricas por formato (original, español, escaneo, dos columnas y foto).
3. Pareada: cada variante contra su propia fuente (el original o su traducción), para aislar el efecto del formato.

La v3.1 separa los cargos combinados ("Contador/Auditor" son dos puestos), mientras que la referencia de Kaggle
los deja juntos. Esos puestos extra se cuentan aparte ("cargos separados") y no como errores en la precisión ajustada.

Salidas en salidas/evaluacion/kaggle_prueba/: resumen.md y por_cv.csv.
Uso: uv run python -m extraccion.kaggle_report [--brazos pdf v32 v33 v33_alto] [--pareadas v33 v33_alto]
"""
import argparse
import csv
import json
import sys
from statistics import mean

from rapidfuzz import fuzz

from extraccion import config
from extraccion.evaluate import JOB_MATCH_THRESHOLD, greedy_match, job_similarity, kaggle_scores, load_responses
from extraccion.pdf_text import normalize_for_match
from extraccion.schema import CVExtraction, project_to_v2
from extraccion.score import coverage, extraction_of, MIN_COVERAGE_LINE_CHARS

VARIANTS = {"kaggle": "original (inglés)", "kaggle_es": "español", "kaggle_img": "escaneo",
            "kaggle_2col": "dos columnas", "kaggle_foto": "foto de celular"}
FIELDS = ["tipo_seccion_ok", "puesto_exacto", "inicio_ok", "fin_ok", "actual_ok", "descripcion_similitud",
          "descripcion_lineas_recuperadas", "cobertura"]


def job_checks(pred, ref: dict) -> dict:
    """Las pruebas de un puesto emparejado: cargo, inicio, fin, actual y similitud de la descripción (0 a 1)."""
    return {
        "puesto_ok": not ref["puesto"].strip()
        or fuzz.token_set_ratio(normalize_for_match(pred.puesto), normalize_for_match(ref["puesto"])) >= 90,
        "inicio_ok": pred.inicio == ref["inicio"], "fin_ok": pred.fin == ref["fin"], "actual_ok": pred.actual == ref["actual"],
        "descripcion": fuzz.ratio(normalize_for_match(pred.descripcion), normalize_for_match(ref["descripcion"])) / 100,
    }


def fully_correct(checks: dict) -> bool:
    """Puesto completamente correcto: cargo, fechas y actual correctos y la descripción al menos 90 % igual."""
    return (checks["puesto_ok"] and checks["inicio_ok"] and checks["fin_ok"] and checks["actual_ok"]
            and checks["descripcion"] >= 0.9)


def strict_jobs(record: dict, reference: dict) -> int:
    """Puestos de la referencia encontrados con puesto, fechas y actual correctos y la descripción >= 90 % igual."""
    jobs = CVExtraction.model_validate(record["salida"]).experiencias
    pairs = greedy_match(jobs, reference["experiencias"], job_similarity, JOB_MATCH_THRESHOLD)
    return sum(fully_correct(job_checks(jobs[i], reference["experiencias"][j])) for i, j, _ in pairs)


def split_titles(record: dict, reference: dict) -> int:
    """Puestos predichos sin pareja que son una parte de un cargo combinado de la referencia (mismas fechas)."""
    jobs = CVExtraction.model_validate(record["salida"]).experiencias
    pairs = greedy_match(jobs, reference["experiencias"], job_similarity, JOB_MATCH_THRESHOLD)
    matched = {i for i, _, _ in pairs}
    count = 0
    for i, job in enumerate(jobs):
        words = set(normalize_for_match(job.puesto).split())
        if i not in matched and words and any(
                job.inicio == ref["inicio"] and job.fin == ref["fin"] and words <= set(normalize_for_match(ref["puesto"]).split())
                for ref in reference["experiencias"]):
            count += 1
    return count


def score_record(entry: dict, record: dict) -> dict:
    reference = json.loads((config.REF_DIR / f"{entry['cv_id']}.json").read_text(encoding="utf-8"))
    row = {"cv_id": entry["cv_id"], "variante": entry["fuente"], "base": entry.get("base", entry["cv_id"]),
           "error": record.get("error", ""), "costo_usd": record.get("costo_usd", 0.0), "latencia_s": record.get("latencia_s")}
    if not record.get("salida"):
        return row
    # La misma limpieza que el pipeline para todos los brazos (las corridas anteriores a clean_extraction no la tienen).
    full = extraction_of(record)
    record = {**record, "salida": project_to_v2(full) if record.get("completo")
              else {**record["salida"], "experiencias": full["experiencias"]}}
    row.update(kaggle_scores(record, reference))
    row["cargos_separados"] = split_titles(record, reference)
    row["puestos_correctos"] = strict_jobs(record, reference)
    text = (config.TEXT_DIR / f"{entry['cv_id']}.txt").read_text(encoding="utf-8")
    lines = [line.strip() for line in text.split("\n") if len(normalize_for_match(line)) >= MIN_COVERAGE_LINE_CHARS]
    covered = coverage(lines, extraction_of(record))
    row["cobertura"] = mean(covered) if covered else None
    return row


def aggregate(rows: list[dict]) -> dict:
    valid = [r for r in rows if r.get("puestos_ref") is not None]

    def total(key):
        return sum(r[key] for r in valid)

    def ratio(a, b):
        return a / b if b else None

    out = {"cvs": len(rows), "errores": sum(bool(r["error"]) for r in rows)}
    out["secciones_p"] = ratio(total("secciones_emparejadas"), total("secciones_pred"))
    out["secciones_r"] = ratio(total("secciones_emparejadas"), total("secciones_ref"))
    out["puestos_p"] = ratio(total("puestos_emparejados"), total("puestos_pred"))
    out["puestos_p_ajustada"] = ratio(total("puestos_emparejados"), total("puestos_pred") - total("cargos_separados"))
    out["puestos_r"] = ratio(total("puestos_emparejados"), total("puestos_ref"))
    out["puestos_correctos"] = ratio(total("puestos_correctos"), total("puestos_ref"))
    out["cargos_separados"] = total("cargos_separados")
    for field in FIELDS:
        values = [r[field] for r in valid if r.get(field) is not None]
        out[field] = mean(values) if values else None
    out["costo_por_cv"] = mean(r["costo_usd"] for r in rows) if rows else None
    latencies = [r["latencia_s"] for r in rows if r.get("latencia_s")]
    out["latencia_por_cv"] = mean(latencies) if latencies else None
    return out


ROWS = [
    ("CVs (con error)", None), ("**Puestos completamente correctos**", "puestos_correctos"),
    ("Secciones con título: precisión", "secciones_p"), ("Secciones con título: exhaustividad", "secciones_r"),
    ("Tipo de sección correcto", "tipo_seccion_ok"), ("Puestos: precisión", "puestos_p"),
    ("Puestos: precisión sin contar cargos separados", "puestos_p_ajustada"), ("Puestos: exhaustividad", "puestos_r"),
    ("Cargos combinados separados", "cargos_separados"), ("Puesto correcto (emparejados)", "puesto_exacto"),
    ("Inicio correcto", "inicio_ok"), ("Fin correcto", "fin_ok"), ("Actual correcto", "actual_ok"),
    ("Similitud de descripción", "descripcion_similitud"), ("Líneas de descripción recuperadas", "descripcion_lineas_recuperadas"),
    ("Cobertura del texto del CV", "cobertura"), ("Costo por CV (USD)", "costo_por_cv"), ("Latencia por CV (s)", "latencia_por_cv"),
]


def cell(summary: dict | None, key: str | None) -> str:
    if summary is None:
        return "—"
    if key is None:
        return f"{summary['cvs']} ({summary['errores']})"
    value = summary.get(key)
    if value is None:
        return "—"
    if key == "cargos_separados":
        return str(value)
    if key == "costo_por_cv":
        return f"{value:.4f}"
    if key == "latencia_por_cv":
        return f"{value:.1f}"
    return f"{value:.1%}"


def table(title: str, columns: list[tuple[str, dict | None]]) -> list[str]:
    lines = [f"### {title}", "", "| Métrica | " + " | ".join(name for name, _ in columns) + " |", "|---|" + "---|" * len(columns)]
    for label, key in ROWS:
        lines.append(f"| {label} | " + " | ".join(cell(summary, key) for _, summary in columns) + " |")
    return lines + [""]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--brazos", nargs="+", default=["pdf", "v31", "v31_alto", "v32", "v32_alto", "v33", "v33_alto"])
    parser.add_argument("--pareadas", nargs="+", default=["v33", "v33_alto"], help="Brazos para las tablas pareadas")
    args = parser.parse_args()

    entries = [e for e in json.loads(config.MANIFEST.read_text(encoding="utf-8")) if e.get("grupo") == "kaggle_prueba"]
    if not entries:
        sys.exit("No hay grupo kaggle_prueba en el manifiesto. Corre primero: uv run python -m extraccion.kaggle_variants --ejecutar")
    out_dir = config.EVAL_DIR / "kaggle_prueba"
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    for arm in dict.fromkeys(args.brazos + args.pareadas):
        responses = load_responses(config.RESP_DIR, arm)
        for entry in entries:
            if entry["cv_id"] in responses:
                rows.append({"brazo": arm, **score_record(entry, responses[entry["cv_id"]])})

    def summary(arm, keep):
        selected = [r for r in rows if r["brazo"] == arm and keep(r)]
        return aggregate(selected) if selected else None

    lines = ["# Prueba con Kaggle en varios formatos", "",
             "Referencia: el HTML de LiveCareer (traducido con el mismo parser en las versiones en español). "
             "La empresa y la ubicación no se evalúan porque en Kaggle son marcadores genéricos.", "",
             "### Puestos completamente correctos, por formato", "",
             "| Formato (archivos) | " + " | ".join(args.brazos) + " |", "|---|" + "---|" * len(args.brazos)]
    for variant, label in VARIANTS.items():
        files = sum(e["fuente"] == variant for e in entries)
        lines.append(f"| {label} ({files}) | " + " | ".join(
            cell(summary(arm, lambda r, v=variant: r["variante"] == v), "puestos_correctos") for arm in args.brazos) + " |")
    lines.append("| **todos** | " + " | ".join(cell(summary(arm, lambda r: True), "puestos_correctos") for arm in args.brazos) + " |")
    lines.append("")
    for arm in args.brazos:
        lines += table(f"{arm}: por formato", [(label, summary(arm, lambda r, v=variant: r["variante"] == v))
                                               for variant, label in VARIANTS.items()])
    for variant, label in list(VARIANTS.items())[1:]:
        bases = {e["base"] for e in entries if e["fuente"] == variant}
        columns = []
        for arm in args.pareadas:
            columns.append((f"{arm} fuente", summary(arm, lambda r, b=bases: r["cv_id"] in b)))
            columns.append((f"{arm} {label}", summary(arm, lambda r, v=variant: r["variante"] == v)))
        lines += table(f"Pareada: {label} contra sus mismos CVs fuente", columns)

    (out_dir / "resumen.md").write_text("\n".join(lines), encoding="utf-8")
    with open(out_dir / "por_cv.csv", "w", newline="", encoding="utf-8-sig") as fh:
        fields = sorted({key for row in rows for key in row}, key=lambda k: (k not in ("brazo", "cv_id", "variante", "base"), k))
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print("\n".join(lines))
    print(f"Archivos en {out_dir.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()
