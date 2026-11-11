"""Puntúa cada brazo contra la clave de respuestas (brazo "referencia": Claude Opus 5.5 con el prompt de la v3).

Para cada lista del CV (secciones, experiencias, educación, idiomas, contactos, habilidades, certificaciones,
proyectos y las demás) empareja lo extraído con la referencia y calcula precisión, exhaustividad y F1, más
la exactitud campo por campo de lo emparejado. Además mide:

- cobertura: qué parte de las líneas del texto del PDF aparece en algún campo de la extracción
  (solo en los PDF con texto digital; los escaneos no tienen una capa de texto confiable);
- fugas: números de identificación oficial (CURP, RFC, NSS) copiados en la salida, que no deben aparecer.

La v2 solo tiene secciones y experiencia, y la v2_amplio además educación e idiomas; las demás métricas
quedan vacías para ellas. La referencia sigue las convenciones del prompt de la v3, así que en los casos
de criterio (por ejemplo, el tipo de una sección nueva) favorece un poco a los brazos de la v3.

No imprime datos personales: solo métricas agregadas y cv_id.
Salidas en salidas/evaluacion/contra_<referencia>/: resumen.md, resumen.json, por_cv.csv, lineas_no_cubiertas.csv
y revision_referencia.xlsx (la clave de respuestas para revisarla a mano).

Uso: uv run python -m extraccion.score [--brazos v2 v3 v3_medio v31 v31_medio]
"""
import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from statistics import mean

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from rapidfuzz import fuzz

from extraccion import config
from extraccion.evaluate import JOB_MATCH_THRESHOLD, greedy_match, job_similarity, load_responses
from extraccion.pdf_text import clean_text, normalize_for_match, page_texts
from extraccion.schema import clean_extraction, clean_jobs

DEFAULT_ARMS = ["v2", "v3", "v31", "v31_alto", "v32", "v32_rep2", "v32_alto", "v33", "v33_rep2", "v33_alto"]
SAME_FIELD = 90         # similitud mínima para que un campo de texto corto cuente como correcto
ITEM_MATCH = 80         # similitud mínima para emparejar elementos de una lista por su nombre
COVERAGE_MATCH = 90
COVERAGE_MIN_WORDS = 0.75
MIN_COVERAGE_LINE_CHARS = 8
FULL_DESCRIPTION_OK = 0.9
OFFICIAL_ID = re.compile(r"\b([A-Z]{4}\d{6}[HM][A-Z]{5}[A-Z0-9]\d|[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}|\d{11})\b")

# Listas simples: (clave, función que da el texto con que se emparejan)
SIMPLE_LISTS = {
    "certificaciones": lambda x: x["nombre"],
    "proyectos": lambda x: x["nombre"] or x["descripcion"][:120],
    "logros": lambda x: x["descripcion"],
    "publicaciones": lambda x: x["titulo"],
    "referencias": lambda x: x["nombre"],
    "intereses": lambda x: x,
    "otros": lambda x: f"{x['encabezado']} {x['contenido'][:200]}",
}
PERSONAL_FIELDS = ["nombre", "apellidos", "titulo_profesional", "fecha_nacimiento", "edad", "nacionalidad", "ubicacion",
                   "genero", "disponibilidad_reubicacion", "disponibilidad_viajar"]
TEXT_FIELDS = ["resumen", "anios_experiencia_texto", "expectativa_salarial", "salario_actual"]


def norm(text) -> str:
    return normalize_for_match(text or "")


def same(a: str, b: str) -> bool:
    """Igualdad tolerante para campos cortos: vacíos iguales, o similitud >= SAME_FIELD (sin aceptar subcadenas)."""
    a, b = norm(a), norm(b)
    if not a or not b:
        return a == b
    return fuzz.ratio(a, b) >= SAME_FIELD


def similarity(a: str, b: str) -> float:
    a, b = norm(a), norm(b)
    if not a and not b:
        return 1.0
    return fuzz.ratio(a, b) / 100


def name_score(key):
    def score(a, b):
        ka, kb = norm(key(a)), norm(key(b))
        return fuzz.token_set_ratio(ka, kb) if ka and kb else 0
    return score


def extraction_of(record: dict, clean: bool = True) -> dict:
    """Lo que tiene una respuesta, en la forma del esquema completo (con las listas que el brazo no pide en None).

    Con clean, aplica la misma limpieza que el pipeline a todos los brazos: la completa a los de la v3 y la de
    complementos a la experiencia de los que no tienen esquema completo (v2), para compararlos en igualdad.
    """
    if record.get("completo"):
        return clean_extraction(record["completo"])[0] if clean else record["completo"]
    out = {key: None for key in ("datos_personales", "contactos", "educacion", "idiomas", "habilidades", *TEXT_FIELDS, *SIMPLE_LISTS)}
    out.update(record.get("salida") or {})
    if clean and out.get("experiencias"):
        out["experiencias"] = clean_jobs(out["experiencias"])
    for key in ("educacion", "idiomas"):
        if key in record:
            out[key] = record[key]
    return out


class Tally:
    """Contadores de una métrica: pares (aciertos, total) y triples (emparejados, predichos, referencia)."""

    def __init__(self):
        self.ratio = defaultdict(lambda: [0, 0])
        self.prf = defaultdict(lambda: [0, 0, 0])
        self.values = defaultdict(list)

    def hit(self, name: str, ok: bool):
        self.ratio[name][0] += bool(ok)
        self.ratio[name][1] += 1

    def counts(self, name: str, matched: int, predicted: int, reference: int):
        for i, value in enumerate((matched, predicted, reference)):
            self.prf[name][i] += value

    def summary(self) -> dict:
        out = {}
        for name, (ok, total) in self.ratio.items():
            out[name] = ok / total if total else None
        for name, (m, p, r) in self.prf.items():
            precision = m / p if p else None
            recall = m / r if r else None
            f1 = 2 * precision * recall / (precision + recall) if precision and recall else (0.0 if p and r else None)
            out[f"{name}_p"], out[f"{name}_r"], out[f"{name}_f1"] = precision, recall, f1
        for name, values in self.values.items():
            out[name] = mean(values) if values else None
        return out


def score_jobs(tally: Tally, pred: list[dict], ref: list[dict]) -> None:
    pairs = greedy_match(pred, ref, lambda a, b: job_similarity(a, b, with_company=True), JOB_MATCH_THRESHOLD)
    tally.counts("experiencias", len(pairs), len(pred), len(ref))
    for i, j, _ in pairs:
        p, r = pred[i], ref[j]
        checks = {f: same(p[f], r[f]) for f in ("puesto", "empresa", "ubicacion")}
        checks.update({f: p[f] == r[f] for f in ("inicio", "fin", "actual")})
        for field, ok in checks.items():
            tally.hit(f"exp_{field}", ok)
        description = similarity(p["descripcion"], r["descripcion"])
        tally.values["exp_descripcion_similitud"].append(description)
        tally.hit("exp_todo_correcto", all(checks[f] for f in ("puesto", "empresa", "inicio", "fin", "actual"))
                  and description >= FULL_DESCRIPTION_OK)
        pred_text, ref_text = norm(p["descripcion"]), norm(r["descripcion"])
        for line in (l for l in r["descripcion"].split("\n") if len(l.strip()) >= 15):
            tally.hit("exp_lineas_recuperadas", fuzz.partial_ratio(norm(line), pred_text) >= COVERAGE_MATCH if pred_text else False)
        for line in (l for l in p["descripcion"].split("\n") if len(l.strip()) >= 15):
            tally.hit("exp_lineas_correctas", fuzz.partial_ratio(norm(line), ref_text) >= COVERAGE_MATCH if ref_text else False)


def score_sections(tally: Tally, pred: list[dict], ref: list[dict]) -> None:
    titled_pred = [s for s in pred if s["encabezado"].strip()]
    titled_ref = [s for s in ref if s["encabezado"].strip()]
    pairs = greedy_match(titled_pred, titled_ref, lambda a, b: fuzz.ratio(norm(a["encabezado"]), norm(b["encabezado"])), 85)
    tally.counts("secciones", len(pairs), len(titled_pred), len(titled_ref))
    for i, j, _ in pairs:
        tally.hit("seccion_tipo", titled_pred[i]["tipo"] == titled_ref[j]["tipo"])


def score_education(tally: Tally, pred: list[dict], ref: list[dict]) -> None:
    pairs = greedy_match(pred, ref, name_score(lambda x: f"{x['institucion']} {x['titulo']}"), 70)
    tally.counts("educacion", len(pairs), len(pred), len(ref))
    for i, j, _ in pairs:
        p, r = pred[i], ref[j]
        for field in ("institucion", "titulo"):
            tally.hit(f"edu_{field}", same(p[field], r[field]))
        for field in ("nivel", "inicio", "fin"):
            tally.hit(f"edu_{field}", p[field] == r[field])


def score_languages(tally: Tally, pred: list[dict], ref: list[dict]) -> None:
    pairs = greedy_match(pred, ref, lambda a, b: 100 if norm(a["idioma"]) == norm(b["idioma"]) else 0, 100)
    tally.counts("idiomas", len(pairs), len(pred), len(ref))
    for i, j, _ in pairs:
        tally.hit("idioma_mcer", pred[i]["nivel_mcer"] == ref[j]["nivel_mcer"])


def score_full(tally: Tally, pred: dict, ref: dict) -> None:
    """Las partes que solo pide la v3."""
    for field in PERSONAL_FIELDS:
        tally.hit(f"dato_{field}", same(pred["datos_personales"][field], ref["datos_personales"][field]))
    tally.hit("dato_identificadores", sorted(pred["datos_personales"]["identificadores_oficiales"])
              == sorted(ref["datos_personales"]["identificadores_oficiales"]))
    contact = lambda c: re.sub(r"[\s()+.-]", "", c["valor"].lower()).removeprefix("https://").removeprefix("www")
    pairs = greedy_match(pred["contactos"], ref["contactos"], lambda a, b: fuzz.ratio(contact(a), contact(b)), 90)
    tally.counts("contactos", len(pairs), len(pred["contactos"]), len(ref["contactos"]))
    for i, j, _ in pairs:
        tally.hit("contacto_tipo", pred["contactos"][i]["tipo"] == ref["contactos"][j]["tipo"])
    for field in TEXT_FIELDS:
        tally.hit(f"texto_{field}_presente", bool(pred[field].strip()) == bool(ref[field].strip()))
    tally.values["resumen_similitud"].append(similarity(pred["resumen"], ref["resumen"]))
    pairs = greedy_match(pred["habilidades"], ref["habilidades"], lambda a, b: fuzz.ratio(norm(a["nombre"]), norm(b["nombre"])), 90)
    tally.counts("habilidades", len(pairs), len(pred["habilidades"]), len(ref["habilidades"]))
    for i, j, _ in pairs:
        tally.hit("habilidad_categoria", pred["habilidades"][i]["categoria"] == ref["habilidades"][j]["categoria"])
    for key, text in SIMPLE_LISTS.items():
        pairs = greedy_match(pred[key], ref[key], name_score(text), ITEM_MATCH)
        tally.counts(key, len(pairs), len(pred[key]), len(ref[key]))


def strings_in(node) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        return [s for value in node.values() for s in strings_in(value)]
    if isinstance(node, list):
        return [s for value in node for s in strings_in(value)]
    return []


def source_lines(entry: dict, record: dict) -> list[str] | None:
    """Líneas del texto digital de las páginas enviadas, o None si el CV se mandó como imágenes."""
    plan = record.get("triage") or {}
    if plan.get("ruta") == "imagenes":
        return None
    texts = page_texts(config.ROOT / entry["ruta"])
    pages = plan.get("paginas_enviadas") or range(len(texts))
    text = clean_text("\n".join(texts[i] for i in pages))
    return [line.strip() for line in text.split("\n") if len(norm(line)) >= MIN_COVERAGE_LINE_CHARS]


def coverage(lines: list[str], extraction: dict) -> list[bool]:
    """Una línea está cubierta si aparece seguida en la extracción o si la mayoría de sus palabras aparecen en ella.

    Lo segundo cubre las líneas que mezclan varios campos ("Empresa — Puesto", "Lenguajes: Kotlin, Java"),
    que la extracción separa y reordena.
    """
    blob = norm(" | ".join(strings_in(extraction)))
    vocabulary = set(blob.split())

    def covered(line: str) -> bool:
        target = norm(line)
        if fuzz.partial_ratio(target, blob) >= COVERAGE_MATCH:
            return True
        words = [w for w in target.split() if len(w) >= 3]
        return bool(words) and sum(w in vocabulary for w in words) / len(words) >= COVERAGE_MIN_WORDS

    return [covered(line) for line in lines]


def review_workbook(reference: dict[str, dict], path) -> None:
    """La clave de respuestas en hojas por lista, con columnas para marcarla a mano."""
    workbook = Workbook()
    workbook.remove(workbook.active)
    sheets = {
        "experiencias": ["puesto", "empresa", "ubicacion", "tipo", "modalidad", "fechas_texto", "inicio", "fin", "actual",
                         "descripcion_compartida", "descripcion"],
        "educacion": ["institucion", "titulo", "nivel", "especialidad", "ubicacion", "fechas_texto", "inicio", "fin", "actual",
                      "estado", "descripcion"],
        "certificaciones": ["tipo", "nombre", "emisor", "fechas_texto", "fecha", "descripcion"],
        "idiomas": ["idioma", "nivel_texto", "nivel_mcer"],
        "habilidades": ["nombre", "categoria", "nivel_texto"],
        "proyectos": ["nombre", "rol", "fechas_texto", "inicio", "fin", "enlace", "descripcion"],
        "contactos": ["tipo", "valor"],
        "otros": ["encabezado", "contenido"],
    }
    for name, fields in sheets.items():
        sheet = workbook.create_sheet(name)
        sheet.append(["cv_id", "n", *fields, "correcto (sí/no/parcial)", "Notas"])
        for cv_id, full in sorted(reference.items()):
            for n, item in enumerate(full[name], 1):
                sheet.append([cv_id, n, *[str(item[f]) for f in fields], "", ""])
    sheet = workbook.create_sheet("perfil")
    fields = [*PERSONAL_FIELDS, "identificadores_oficiales", *TEXT_FIELDS, "secciones", "logros", "publicaciones",
              "referencias", "intereses"]
    sheet.append(["cv_id", *fields, "correcto (sí/no/parcial)", "Notas"])
    for cv_id, full in sorted(reference.items()):
        personal = full["datos_personales"]
        sheet.append([cv_id, *[str(personal[f]) for f in PERSONAL_FIELDS], ", ".join(personal["identificadores_oficiales"]),
                      *[full[f] for f in TEXT_FIELDS],
                      "\n".join(f"{s['tipo']}: {s['encabezado'] or '(sin título)'}" for s in full["secciones"]),
                      "\n".join(x["descripcion"] for x in full["logros"]), "\n".join(x["titulo"] for x in full["publicaciones"]),
                      "\n".join(f"{x['nombre']} ({x['relacion']}, {x['empresa']})" for x in full["referencias"]),
                      "\n".join(full["intereses"]), "", ""])
    for sheet in workbook.worksheets:
        sheet.freeze_panes = "C2"
        for cell in sheet[1]:
            cell.font = Font(bold=True)
            cell.fill = PatternFill("solid", fgColor="DDE6F0")
        for column in sheet.columns:
            title = str(column[0].value)
            sheet.column_dimensions[column[0].column_letter].width = 60 if title in ("descripcion", "contenido", "resumen", "secciones") else 20
            for cell in column:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
    workbook.save(path)


ROWS = [
    ("Secciones (con título) F1", "secciones_f1"), ("Tipo de sección correcto", "seccion_tipo"),
    ("Experiencias: precisión", "experiencias_p"), ("Experiencias: exhaustividad", "experiencias_r"),
    ("Experiencias: F1", "experiencias_f1"), ("Puesto correcto", "exp_puesto"), ("Empresa correcta", "exp_empresa"),
    ("Ubicación correcta", "exp_ubicacion"), ("Inicio correcto", "exp_inicio"), ("Fin correcto", "exp_fin"),
    ("Actual correcto", "exp_actual"), ("Similitud de descripción", "exp_descripcion_similitud"),
    ("Líneas de descripción recuperadas", "exp_lineas_recuperadas"), ("Líneas de descripción correctas", "exp_lineas_correctas"),
    ("Experiencia completamente correcta", "exp_todo_correcto"),
    ("Educación F1", "educacion_f1"), ("Educación: nivel correcto", "edu_nivel"), ("Educación: inicio correcto", "edu_inicio"),
    ("Educación: fin correcto", "edu_fin"), ("Idiomas F1", "idiomas_f1"), ("Idioma: nivel MCER correcto", "idioma_mcer"),
    ("Datos personales correctos", "datos_personales"), ("Identificadores oficiales correctos", "dato_identificadores"),
    ("Contactos F1", "contactos_f1"), ("Contacto: tipo correcto", "contacto_tipo"),
    ("Resumen: similitud", "resumen_similitud"), ("Habilidades F1", "habilidades_f1"),
    ("Habilidad: categoría correcta", "habilidad_categoria"), ("Certificaciones F1", "certificaciones_f1"),
    ("Proyectos F1", "proyectos_f1"), ("Logros F1", "logros_f1"), ("Publicaciones F1", "publicaciones_f1"),
    ("Referencias F1", "referencias_f1"), ("Intereses F1", "intereses_f1"), ("Otros F1", "otros_f1"),
    ("Cobertura del texto del PDF", "cobertura"), ("Números de identificación copiados", "fugas_identificadores"),
    ("Costo por CV (USD)", "costo_por_cv"), ("Tokens de salida por CV", "tokens_salida_por_cv"),
    ("Latencia por CV (s)", "latencia_por_cv"),
]
COUNT_KEYS = {"fugas_identificadores", "costo_por_cv", "tokens_salida_por_cv", "latencia_por_cv"}


def score_arm(arm: str, reference: dict[str, dict], entries: dict[str, dict], clean: bool = True,
              with_coverage: bool = True) -> tuple[dict, list[dict], list[dict]]:
    """Puntúa un brazo contra la referencia: (resumen de métricas, filas por CV, líneas del PDF no cubiertas)."""
    responses = load_responses(config.RESP_DIR, arm)
    tally = Tally()
    per_cv, uncovered = [], []
    leaks, costs, outputs, latencies, scored = 0, [], [], [], 0
    for cv_id, ref_record in sorted(reference.items()):
        record = responses.get(cv_id)
        if not record or not record.get("salida"):
            continue
        scored += 1
        ref, pred = extraction_of(ref_record, clean), extraction_of(record, clean)
        score_sections(tally, record["salida"]["secciones"], ref_record["salida"]["secciones"])
        score_jobs(tally, pred["experiencias"], ref["experiencias"])
        if pred["educacion"] is not None:
            score_education(tally, pred["educacion"], ref["educacion"])
            score_languages(tally, pred["idiomas"], ref["idiomas"])
        if pred["datos_personales"] is not None:
            score_full(tally, pred, ref)
        lines = source_lines(entries[cv_id], ref_record) if with_coverage else None
        if lines:
            covered = coverage(lines, pred)
            for line, ok in zip(lines, covered):
                tally.hit("cobertura", ok)
                if not ok:
                    uncovered.append({"brazo": arm, "cv_id": cv_id, "linea": line})
        leaks += len(OFFICIAL_ID.findall(" ".join(strings_in(record.get("completo") or record.get("salida")))))
        costs.append(record.get("costo_usd", 0))
        outputs.append(record.get("tokens_salida", 0))
        if record.get("latencia_s"):
            latencies.append(record["latencia_s"])
        per_cv.append({"brazo": arm, "cv_id": cv_id, "experiencias_pred": len(pred["experiencias"]),
                       "experiencias_ref": len(ref["experiencias"]),
                       "costo_usd": record.get("costo_usd"), "error": record.get("error", "")})
    result = tally.summary()
    personal = [v for k, v in result.items() if k.startswith("dato_") and k != "dato_identificadores" and v is not None]
    result.update(cvs=scored, datos_personales=mean(personal) if personal else None, fugas_identificadores=leaks,
                  costo_por_cv=mean(costs) if costs else None, tokens_salida_por_cv=mean(outputs) if outputs else None,
                  latencia_por_cv=mean(latencies) if latencies else None)
    return result, per_cv, uncovered


def load_reference(arm: str = config.REFERENCE_ARM, only: list[str] | None = None) -> dict[str, dict]:
    """Las respuestas completas de una clave de referencia, opcionalmente solo de algunos CVs."""
    return {cv: r for cv, r in load_responses(config.RESP_DIR, arm).items() if r.get("completo") and (not only or cv in only)}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--brazos", nargs="+", default=DEFAULT_ARMS)
    parser.add_argument("--referencia", default=config.REFERENCE_ARM)
    parser.add_argument("--sin-limpieza", action="store_true",
                        help="Puntuar las respuestas y la clave tal como las devolvió el modelo, sin clean_extraction")
    parser.add_argument("--solo", nargs="+", metavar="CV_ID",
                        help="Puntuar solo estos CVs, para comparar brazos en el mismo subconjunto")
    parser.add_argument("--dir-salida", help="Carpeta dentro de salidas/evaluacion (por defecto, contra_<referencia>)")
    args = parser.parse_args()
    clean = not args.sin_limpieza

    entries = {e["cv_id"]: e for e in json.loads(config.MANIFEST.read_text(encoding="utf-8"))}
    reference = load_reference(args.referencia, args.solo)
    if not reference:
        sys.exit(f"Sin respuestas válidas en salidas/respuestas/{args.referencia}")
    out_dir = config.EVAL_DIR / (args.dir_salida or f"contra_{args.referencia}" + ("" if clean else "_sin_limpieza"))
    out_dir.mkdir(parents=True, exist_ok=True)

    arms = [*args.brazos, args.referencia]  # la referencia contra sí misma da el techo de cobertura
    summary, per_cv, uncovered = {}, [], []
    for arm in arms:
        summary[arm], rows, missing = score_arm(arm, reference, entries, clean)
        per_cv += rows
        uncovered += missing

    (out_dir / "resumen.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(out_dir / "por_cv.csv", "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(per_cv[0].keys()))
        writer.writeheader()
        writer.writerows(per_cv)
    with open(out_dir / "lineas_no_cubiertas.csv", "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=["brazo", "cv_id", "linea"])
        writer.writeheader()
        writer.writerows(uncovered)
    review_workbook({cv: r["completo"] for cv, r in reference.items()}, out_dir / "revision_referencia.xlsx")

    def cell(arm, key):
        value = summary[arm].get(key)
        if value is None:
            return "—"
        if key == "fugas_identificadores":
            return str(value)
        if key == "costo_por_cv":
            return f"{value:.4f}"
        if key in ("tokens_salida_por_cv", "latencia_por_cv"):
            return f"{value:,.0f}" if key == "tokens_salida_por_cv" else f"{value:.1f}"
        return f"{value:.1%}"

    prompt = {"referencia_v3": "v3", "referencia_v31": "v3.1"}.get(args.referencia, "v3.2")
    lines = [f"# Puntaje contra la referencia ({args.referencia}: Claude Opus 5.5, prompt {prompt}, esfuerzo alto)", "",
             f"CVs con referencia: {len(reference)}. La columna {args.referencia} es la referencia contra sí misma "
             "(100 % por definición), salvo la cobertura, que muestra el techo alcanzable.", "",
             "| Métrica | " + " | ".join(arms) + " |", "|---|" + "---|" * len(arms)]
    for label, key in ROWS:
        if all(summary[arm].get(key) is None for arm in arms):
            continue
        lines.append(f"| {label} | " + " | ".join(cell(arm, key) for arm in arms) + " |")
    (out_dir / "resumen.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\nArchivos en {out_dir.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()
