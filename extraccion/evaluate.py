"""Evalúa y compara las respuestas guardadas de dos brazos (por defecto pdf vs v2), sin llamar a la API.

- Kaggle: compara contra la referencia del HTML (secciones con título, puestos, fechas y
  descripciones). La empresa y la ubicación no se evalúan: en Kaggle son marcadores genéricos.
- Todos los CVs: fechas válidas y anclaje (si puesto y descripción aparecen en el texto del PDF).
- Necodex: hoja de revisión con ambos brazos lado a lado, para marcar a mano.

Solo compara los CVs que tienen respuesta en ambos brazos.
Salidas en salidas/evaluacion/<A>_vs_<B>/: resumen.md, resumen.json, kaggle_detalle.csv y revision_necodex.xlsx.

Uso:
  uv run python -m extraccion.evaluate                       # pdf (v1) vs v2
  uv run python -m extraccion.evaluate --brazos texto pdf    # la comparación de la v1
"""
import argparse
import csv
import json
import re
import sys
from pathlib import Path
from statistics import mean

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from rapidfuzz import fuzz

from extraccion import config
from extraccion.pdf_text import normalize_for_match
from extraccion.schema import CVExtraction, date_problems

MIN_GROUNDED_LINE_CHARS = 15
GROUNDING_THRESHOLD = 90
JOB_MATCH_THRESHOLD = 50
SECTION_MATCH_THRESHOLD = 85
REVIEW_DESCRIPTION_CHARS = 1500
OPEN_RANGE = re.compile(r"[-–—]\s*$")


def job_similarity(a, b, with_company: bool = False) -> float:
    """Similitud 0-100 entre dos puestos (objetos Job o dicts de referencia).

    Combina título (y empresa si se pide), fecha de inicio y descripción, para no emparejar mal
    puestos con el mismo título en distintas fechas. Si falta el título, usa fechas y descripción.
    """
    def get(item, key):
        return item[key] if isinstance(item, dict) else getattr(item, key)

    def title(item):
        text = f"{get(item, 'puesto')} {get(item, 'empresa')}" if with_company else get(item, "puesto")
        return normalize_for_match(text)

    desc_a = normalize_for_match(get(a, "descripcion"))[:400]
    desc_b = normalize_for_match(get(b, "descripcion"))[:400]
    desc = fuzz.token_set_ratio(desc_a, desc_b) if desc_a and desc_b else 0
    start_a, start_b = get(a, "inicio"), get(b, "inicio")
    dates = 100 if start_a and start_a == start_b else 50 if start_a[:4] and start_a[:4] == start_b[:4] else 0
    title_a, title_b = title(a), title(b)
    if title_a and title_b:
        return 0.6 * fuzz.token_set_ratio(title_a, title_b) + 0.2 * dates + 0.2 * desc
    return 0.5 * dates + 0.5 * desc


def greedy_match(left: list, right: list, score, threshold: float) -> list[tuple[int, int, float]]:
    """Empareja elementos de dos listas por mayor similitud, sin repetir ninguno."""
    candidates = sorted(
        ((score(a, b), i, j) for i, a in enumerate(left) for j, b in enumerate(right)),
        reverse=True,
    )
    used_left, used_right, pairs = set(), set(), []
    for value, i, j in candidates:
        if value < threshold:
            break
        if i in used_left or j in used_right:
            continue
        used_left.add(i)
        used_right.add(j)
        pairs.append((i, j, value))
    return pairs


def grounded(fragment: str, source: str, source_words: set[str]) -> bool:
    """El fragmento aparece en el texto del PDF, seguido o (si las columnas vienen mezcladas) palabra por palabra."""
    target = normalize_for_match(fragment)
    if fuzz.partial_ratio(target, source) >= GROUNDING_THRESHOLD:
        return True
    words = target.split()
    return bool(words) and sum(word in source_words for word in words) / len(words) >= GROUNDING_THRESHOLD / 100


def description_lines(description: str) -> list[str]:
    return [line for line in description.split("\n") if len(line.strip()) >= MIN_GROUNDED_LINE_CHARS]


def load_responses(responses_dir: Path, arm: str) -> dict[str, dict]:
    folder = responses_dir / arm
    if not folder.exists():
        return {}
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))}


def automatic_checks(record: dict, source_text: str) -> dict:
    """Validez, fechas y anclaje al texto del PDF de una respuesta."""
    result = {"valida": False, "experiencias": 0, "fechas_ok": None, "puesto_anclado": None, "lineas_ancladas": None}
    if not record.get("salida"):
        return result
    extraction = CVExtraction.model_validate(record["salida"])
    jobs = extraction.experiencias
    source = normalize_for_match(source_text)
    words = set(source.split())
    lines = [line for job in jobs for line in description_lines(job.descripcion)]
    result.update(
        valida=True,
        experiencias=len(jobs),
        fechas_ok=mean(not date_problems(job) for job in jobs) if jobs else None,
        puesto_anclado=mean(grounded(job.puesto, source, words) for job in jobs if job.puesto) if any(j.puesto for j in jobs) else None,
        lineas_ancladas=mean(grounded(line, source, words) for line in lines) if lines else None,
    )
    return result


def kaggle_scores(record: dict, reference: dict) -> dict:
    """Secciones y puestos de una respuesta contra la referencia del HTML de Kaggle."""
    if not record.get("salida"):
        return {}
    extraction = CVExtraction.model_validate(record["salida"])

    ref_sections = [s for s in reference["secciones"] if s["encabezado"]]
    pred_sections = [s for s in extraction.secciones if s.encabezado]
    section_pairs = greedy_match(
        pred_sections, ref_sections,
        lambda p, r: fuzz.ratio(normalize_for_match(p.encabezado), normalize_for_match(r["encabezado"])),
        SECTION_MATCH_THRESHOLD,
    )

    ref_jobs = reference["experiencias"]
    pred_jobs = extraction.experiencias
    job_pairs = greedy_match(pred_jobs, ref_jobs, job_similarity, JOB_MATCH_THRESHOLD)
    matched = [(pred_jobs[i], ref_jobs[j]) for i, j, _ in job_pairs]

    def share(values: list[bool]):
        return mean(values) if values else None

    def desc_line_recall(pred: str, ref: str):
        lines = description_lines(ref)
        target = normalize_for_match(pred)
        return mean(fuzz.partial_ratio(normalize_for_match(line), target) >= GROUNDING_THRESHOLD for line in lines) if lines else None

    line_recalls = [r for r in (desc_line_recall(p.descripcion, ref["descripcion"]) for p, ref in matched) if r is not None]
    return {
        "secciones_ref": len(ref_sections),
        "secciones_pred": len(pred_sections),
        "secciones_emparejadas": len(section_pairs),
        "tipo_seccion_ok": share([pred_sections[i].tipo == ref_sections[j]["tipo"] for i, j, _ in section_pairs]),
        "puestos_ref": len(ref_jobs),
        "puestos_pred": len(pred_jobs),
        "puestos_emparejados": len(matched),
        "puesto_exacto": share([fuzz.token_set_ratio(normalize_for_match(p.puesto), normalize_for_match(r["puesto"])) >= 90
                                for p, r in matched if r["puesto"].strip()]),
        "inicio_ok": share([p.inicio == r["inicio"] for p, r in matched if r["inicio"]]),
        "fin_ok": share([p.fin == r["fin"] for p, r in matched if r["fin"]]),
        "actual_ok": share([p.actual == r["actual"] for p, r in matched]),
        "descripcion_similitud": share([fuzz.ratio(normalize_for_match(p.descripcion), normalize_for_match(r["descripcion"])) / 100 for p, r in matched]),
        "descripcion_lineas_recuperadas": share(line_recalls),
    }


def precision_recall(rows: list[dict], matched: str, predicted: str, reference: str) -> tuple:
    m = sum(r[matched] for r in rows)
    p = sum(r[predicted] for r in rows)
    t = sum(r[reference] for r in rows)
    precision = m / p if p else None
    recall = m / t if t else None
    if precision is None or recall is None:
        return precision, recall, None
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def avg(rows: list[dict], key: str):
    values = [r[key] for r in rows if r.get(key) is not None]
    return mean(values) if values else None


def fmt(value, pct: bool = True) -> str:
    if value is None:
        return "—"
    return f"{value:.1%}" if pct else f"{value:.4f}" if isinstance(value, float) else str(value)


def review_workbook(entries: list[dict], responses: dict[str, dict[str, dict]], arms: list[str], path: Path) -> None:
    """Hoja de revisión de los CVs de Necodex: dos brazos lado a lado (A y B, en el orden de `arms`)."""
    arm_a, arm_b = arms
    workbook = Workbook()
    jobs_sheet = workbook.active
    jobs_sheet.title = "experiencias"
    fields = ["puesto", "empresa", "ubicacion", "fechas_texto", "inicio", "fin", "actual", "descripcion"]
    header = (["cv_id", "ruta_triage", "fila", "emparejamiento"] + [f"{arm_a}_{f}" for f in fields] + [f"{arm_b}_{f}" for f in fields]
              + ["difiere", "avisos", f"{arm_a} correcto (sí/no/parcial)", f"{arm_b} correcto (sí/no/parcial)", "Notas"])
    jobs_sheet.append(header)

    sections_sheet = workbook.create_sheet("secciones")
    sections_sheet.append(["cv_id", "ruta_triage", f"{arm_a}_secciones", f"{arm_b}_secciones",
                           f"{arm_a} correcto (sí/no/parcial)", f"{arm_b} correcto (sí/no/parcial)", "Notas"])

    def jobs_of(record):
        return CVExtraction.model_validate(record["salida"]).experiencias if record and record.get("salida") else []

    def cells(job):
        if job is None:
            return [""] * len(fields)
        values = [getattr(job, f) for f in fields]
        values[-1] = values[-1][:REVIEW_DESCRIPTION_CHARS]
        return values

    def differs(a, b) -> str:
        if a is None or b is None:
            return "solo en un brazo"
        notes = []
        if fuzz.token_set_ratio(normalize_for_match(a.puesto), normalize_for_match(b.puesto)) < 90:
            notes.append("puesto")
        if fuzz.token_set_ratio(normalize_for_match(a.empresa), normalize_for_match(b.empresa)) < 90:
            notes.append("empresa")
        if (a.inicio, a.fin, a.actual) != (b.inicio, b.fin, b.actual):
            notes.append("fechas")
        if fuzz.ratio(normalize_for_match(a.descripcion), normalize_for_match(b.descripcion)) < 90:
            notes.append("descripción")
        return ", ".join(notes)

    def warnings(a, b) -> str:
        """Rangos de fechas abiertos ("2023 -"): se toman como puesto actual, pero pueden ser un error del CV."""
        flagged = [name for name, job in ((arm_a, a), (arm_b, b)) if job and OPEN_RANGE.search(job.fechas_texto)]
        return f"rango de fechas abierto ({'/'.join(flagged)}): revisar si es puesto actual" if flagged else ""

    for entry in entries:
        cv_id = entry["cv_id"]
        record_a = responses[arm_a].get(cv_id)
        record_b = responses[arm_b].get(cv_id)
        plan = next((r["triage"] for r in (record_a, record_b) if r and r.get("triage")), None)
        route = f"{plan['ruta']} ({plan['motivo']})" if plan else ""
        jobs_a, jobs_b = jobs_of(record_a), jobs_of(record_b)
        pairs = greedy_match(jobs_a, jobs_b, lambda a, b: job_similarity(a, b, with_company=True), JOB_MATCH_THRESHOLD)
        partner = {i: j for i, j, _ in pairs}
        rows = [(jobs_a[i], jobs_b[partner[i]] if i in partner else None) for i in range(len(jobs_a))]
        rows += [(None, jobs_b[j]) for j in range(len(jobs_b)) if j not in partner.values()]
        for n, (a, b) in enumerate(rows, 1):
            kind = "ambos" if a and b else f"solo {arm_a}" if a else f"solo {arm_b}"
            jobs_sheet.append([cv_id, route, n, kind] + cells(a) + cells(b) + [differs(a, b), warnings(a, b), "", "", ""])

        def section_list(record):
            if not record or not record.get("salida"):
                return record.get("error", "sin respuesta") if record else "sin respuesta"
            return "\n".join(f"{s['tipo']}: {s['encabezado'] or '(sin título)'}" for s in record["salida"]["secciones"])

        sections_sheet.append([cv_id, route, section_list(record_a), section_list(record_b), "", "", ""])

    for sheet in (jobs_sheet, sections_sheet):
        sheet.freeze_panes = "B2"
        for cell in sheet[1]:
            cell.font = Font(bold=True)
            cell.fill = PatternFill("solid", fgColor="DDE6F0")
        for column in sheet.columns:
            letter = column[0].column_letter
            title = str(column[0].value)
            sheet.column_dimensions[letter].width = 60 if "descripcion" in title or "secciones" in title else 22
            for cell in column:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
    workbook.save(path)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dir-respuestas", type=Path, default=config.RESP_DIR)
    parser.add_argument("--dir-salida", type=Path, help="Por defecto: salidas/evaluacion/<A>_vs_<B>")
    parser.add_argument("--brazos", nargs=2, default=list(config.DEFAULT_COMPARISON),
                        metavar=("A", "B"), help="Los dos brazos a comparar (por defecto: pdf v2)")
    args = parser.parse_args()
    arms = args.brazos
    args.dir_salida = args.dir_salida or config.EVAL_DIR / f"{arms[0]}_vs_{arms[1]}"

    entries = json.loads(config.MANIFEST.read_text(encoding="utf-8"))
    responses = {arm: load_responses(args.dir_respuestas, arm) for arm in arms}
    if not any(responses.values()):
        raise SystemExit(f"No hay respuestas en {args.dir_respuestas}. Corre primero extraccion.run --ejecutar")
    # Comparar solo los CVs que tienen respuesta en ambos brazos (si los dos tienen alguna).
    answered = [set(responses[arm]) for arm in arms if responses[arm]]
    common = set.intersection(*answered)
    entries = [e for e in entries if e["cv_id"] in common]
    args.dir_salida.mkdir(parents=True, exist_ok=True)

    summary, kaggle_rows = {}, []
    for arm in arms:
        per_cv = []
        for entry in entries:
            record = responses[arm].get(entry["cv_id"])
            if record is None:
                continue
            text = (config.TEXT_DIR / f"{entry['cv_id']}.txt").read_text(encoding="utf-8")
            row = {"cv_id": entry["cv_id"], "fuente": entry["fuente"], "error": record.get("error", ""),
                   "costo_usd": record.get("costo_usd", 0.0), "latencia_s": record.get("latencia_s"),
                   "tokens_entrada": record.get("tokens_entrada"), "tokens_salida": record.get("tokens_salida"),
                   **automatic_checks(record, text)}
            if entry["fuente"] == "kaggle":
                reference = json.loads((config.REF_DIR / f"{entry['cv_id']}.json").read_text(encoding="utf-8"))
                row.update(kaggle_scores(record, reference))
                kaggle_rows.append({"brazo": arm, **row})
            per_cv.append(row)

        kaggle = [r for r in per_cv if r["fuente"] == "kaggle" and r.get("puestos_ref") is not None]
        arm_summary = {
            "cvs": len(per_cv),
            "respuestas_validas": avg(per_cv, "valida"),
            "errores": [f"{r['cv_id']}: {r['error']}" for r in per_cv if r["error"]],
            "experiencias_promedio": avg(per_cv, "experiencias"),
            "fechas_validas": avg(per_cv, "fechas_ok"),
            "puesto_anclado_en_texto": avg(per_cv, "puesto_anclado"),
            "lineas_descripcion_ancladas": avg(per_cv, "lineas_ancladas"),
            "costo_total_usd": sum(r["costo_usd"] or 0 for r in per_cv),
            "costo_promedio_usd": avg(per_cv, "costo_usd"),
            "latencia_promedio_s": avg(per_cv, "latencia_s"),
            "tokens_entrada_promedio": avg(per_cv, "tokens_entrada"),
            "tokens_salida_promedio": avg(per_cv, "tokens_salida"),
        }
        if kaggle:
            arm_summary["kaggle_secciones_pr_f1"] = precision_recall(kaggle, "secciones_emparejadas", "secciones_pred", "secciones_ref")
            arm_summary["kaggle_puestos_pr_f1"] = precision_recall(kaggle, "puestos_emparejados", "puestos_pred", "puestos_ref")
            for key in ("tipo_seccion_ok", "puesto_exacto", "inicio_ok", "fin_ok", "actual_ok",
                        "descripcion_similitud", "descripcion_lineas_recuperadas"):
                arm_summary[f"kaggle_{key}"] = avg(kaggle, key)
        summary[arm] = arm_summary

    (args.dir_salida / "resumen.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")

    if kaggle_rows:
        with open(args.dir_salida / "kaggle_detalle.csv", "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(kaggle_rows[0].keys()))
            writer.writeheader()
            writer.writerows(kaggle_rows)

    necodex = [e for e in entries if e["fuente"] == "necodex"]
    review_workbook(necodex, responses, arms, args.dir_salida / "revision_necodex.xlsx")

    lines = [f"# Resumen: {arms[0]} vs {arms[1]}", "", f"| Métrica | {arms[0]} | {arms[1]} |", "|---|---|---|"]
    rows = [
        ("CVs con respuesta", "cvs", False), ("Respuestas válidas", "respuestas_validas", True),
        ("Experiencias por CV", "experiencias_promedio", False), ("Fechas válidas", "fechas_validas", True),
        ("Puesto anclado en el texto", "puesto_anclado_en_texto", True),
        ("Líneas de descripción ancladas", "lineas_descripcion_ancladas", True),
        ("Costo total (USD)", "costo_total_usd", False), ("Costo por CV (USD)", "costo_promedio_usd", False),
        ("Latencia por CV (s)", "latencia_promedio_s", False),
        ("Tokens de entrada por CV", "tokens_entrada_promedio", False), ("Tokens de salida por CV", "tokens_salida_promedio", False),
        ("Kaggle: tipo de sección correcto", "kaggle_tipo_seccion_ok", True),
        ("Kaggle: puesto exacto (emparejados)", "kaggle_puesto_exacto", True),
        ("Kaggle: inicio correcto", "kaggle_inicio_ok", True), ("Kaggle: fin correcto", "kaggle_fin_ok", True),
        ("Kaggle: actual correcto", "kaggle_actual_ok", True),
        ("Kaggle: similitud de descripción", "kaggle_descripcion_similitud", True),
        ("Kaggle: líneas de descripción recuperadas", "kaggle_descripcion_lineas_recuperadas", True),
    ]
    for label, key, pct in rows:
        values = [summary.get(arm, {}).get(key) for arm in arms]
        if key.startswith("kaggle_") and all(v is None for v in values):
            continue
        lines.append(f"| {label} | {fmt(values[0], pct)} | {fmt(values[1], pct)} |")
    for label, key in (("Kaggle: secciones P / R / F1", "kaggle_secciones_pr_f1"), ("Kaggle: puestos P / R / F1", "kaggle_puestos_pr_f1")):
        if not any(key in summary.get(arm, {}) for arm in arms):
            continue
        values = [" / ".join(fmt(v) for v in summary.get(arm, {}).get(key, (None, None, None))) for arm in arms]
        lines.append(f"| {label} | {values[0]} | {values[1]} |")
    for arm in arms:
        errors = summary.get(arm, {}).get("errores", [])
        if errors:
            lines += ["", f"Errores en el brazo {arm}:"] + [f"- {e}" for e in errors]
    (args.dir_salida / "resumen.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\nArchivos en {args.dir_salida}")


if __name__ == "__main__":
    main()
