"""Evaluación de las reglas del CV completo (extraccion.reglas_completo) contra el HTML de Kaggle y la clave de los reales.

Tres mediciones, solo con respuestas guardadas y sin llamar a ninguna API:

1. --kaggle: las reglas en los 2,484 CVs de Kaggle, por partición (vistos, desarrollo y prueba, como en
   extraccion.reglas_kaggle), contra la referencia completa del HTML (extraccion.referencia_completa): título
   profesional, resumen, educación, habilidades, idiomas y certificaciones. Las reglas nuevas se escribieron viendo solo
   desarrollo; prueba se mide al final. Usa las palabras ya guardadas en salidas/reglas_kaggle/.
2. --banco: reglas contra los LLM (API v3.3 y local) en los 40 PDFs con texto del banco de prueba (20 originales,
   10 en español y 10 en dos columnas), con la misma referencia (la de los PDFs en español sale de su HTML traducido).
   Usa las respuestas guardadas: antes hay que guardar las de las reglas (uv run python -m extraccion.reglas_completo).
3. --reales: los 22 CVs reales, contra la clave de Opus (extraccion.score, sin revisión humana: es acuerdo, no
   exactitud), en la mitad de diseño y la de control de extraccion.reglas_reales, con y sin los escaneos.

Cómo se cuenta (Kaggle y banco):
- título profesional: correcto si se parece al de la referencia (similitud >= 90), en los CVs que lo tienen;
- resumen: similitud de texto (0 a 100 %) en los CVs que tienen resumen;
- educación, habilidades, idiomas y certificaciones: precisión, exhaustividad y F1 de los elementos, emparejados por
  nombre (educación: institución y título; habilidades: similitud >= 90; idiomas: el mismo idioma; certificaciones:
  similitud de palabras >= 80). En los estudios emparejados, el título es correcto si coincide solo o junto con la
  especialidad ("Bachelor of Science" + "Finance"), y la fecha de término si es la misma.

4. --ablacion (aparte, unos 20 minutos): cada componente de la segunda ronda apagado, uno por uno, en desarrollo de
   Kaggle y en la mitad de diseño (nunca en prueba ni en la mitad de control).

Salidas en salidas/evaluacion/reglas_completo/: kaggle.md/.json, banco.md/.json, reales.md/.json, reales_texto.md/.json y
ablacion.md/.json (solo cifras agregadas).

Uso: uv run python -m extraccion.reglas_completo_eval [--kaggle] [--banco] [--reales] [--ablacion] [--procesos N]
"""
import argparse
import csv
import gzip
import json
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from rapidfuzz import fuzz

from extraccion import config, reglas_completo, reglas_reales, score
from extraccion.evaluate import greedy_match, load_responses
from extraccion.referencia_completa import kaggle_full_reference
from extraccion.reglas_kaggle import CACHE_DIR, DEFAULT_PROCESSES, cache_path, kaggle_cvs, prepare_cache
from extraccion.run import select_entries
from extraccion.schema import language_name

OUT = config.EVAL_DIR / "reglas_completo"
REFS = CACHE_DIR / "referencias_completas.json.gz"
VARIANT_DIR = config.OUT_DIR / "kaggle_variantes"
BENCH_ARMS = [("reglas_completo", "Reglas"), ("local", "LLM local (Qwen3.5-9B)"), ("v33", "API (Haiku 5.5, v3.3)")]
TEXT_SOURCES = ("kaggle", "kaggle_es", "kaggle_2col")

KAGGLE_ROWS = [
    ("Título profesional correcto", "titulo_profesional"), ("Resumen: similitud", "resumen_similitud"),
    ("Educación: precisión", "educacion_p"), ("Educación: exhaustividad", "educacion_r"), ("Educación F1", "educacion_f1"),
    ("Educación: título correcto", "edu_titulo"), ("Educación: institución correcta", "edu_institucion"),
    ("Educación: fecha de término correcta", "edu_fin"),
    ("Habilidades: precisión", "habilidades_p"), ("Habilidades: exhaustividad", "habilidades_r"),
    ("Habilidades F1", "habilidades_f1"),
    ("Idiomas: precisión", "idiomas_p"), ("Idiomas: exhaustividad", "idiomas_r"), ("Idiomas F1", "idiomas_f1"),
    ("Certificaciones: precisión", "certificaciones_p"), ("Certificaciones: exhaustividad", "certificaciones_r"),
    ("Certificaciones F1", "certificaciones_f1"),
]
REAL_ROWS = [
    ("Experiencias F1", "experiencias_f1"), ("Experiencia completamente correcta", "exp_todo_correcto"),
    ("Educación F1", "educacion_f1"), ("Educación: nivel correcto", "edu_nivel"), ("Educación: inicio correcto", "edu_inicio"),
    ("Educación: fin correcto", "edu_fin"), ("Idiomas F1", "idiomas_f1"), ("Idioma: nivel MCER correcto", "idioma_mcer"),
    ("Nombre correcto", "dato_nombre"), ("Apellidos correctos", "dato_apellidos"),
    ("Título profesional correcto", "dato_titulo_profesional"), ("Ubicación correcta", "dato_ubicacion"),
    ("Datos personales correctos (los 10 campos)", "datos_personales"),
    ("Identificadores oficiales correctos", "dato_identificadores"), ("Contactos F1", "contactos_f1"),
    ("Contacto: tipo correcto", "contacto_tipo"), ("Resumen: similitud", "resumen_similitud"),
    ("Habilidades F1", "habilidades_f1"), ("Habilidad: categoría correcta", "habilidad_categoria"),
    ("Certificaciones F1", "certificaciones_f1"), ("Proyectos F1", "proyectos_f1"), ("Logros F1", "logros_f1"),
    ("Referencias F1", "referencias_f1"), ("Intereses F1", "intereses_f1"), ("Otros F1", "otros_f1"),
    ("Cobertura del texto del PDF", "cobertura"), ("Números de identificación copiados", "fugas_identificadores"),
]


# ---------------------------------------------------------------------------------------------------------------------
# Puntuación contra la referencia completa de Kaggle
# ---------------------------------------------------------------------------------------------------------------------
def score_kaggle_full(tally: score.Tally, pred: dict, ref: dict) -> None:
    """Suma a tally los aciertos de una extracción completa (forma del esquema) contra la referencia del HTML."""
    if ref["titulo_profesional"].strip():
        tally.hit("titulo_profesional", score.same(pred["datos_personales"]["titulo_profesional"], ref["titulo_profesional"]))
    if ref["resumen"].strip():
        tally.values["resumen_similitud"].append(score.similarity(pred["resumen"], ref["resumen"]))

    def study(x):
        return f"{x['institucion']} {x['titulo']} {x['especialidad']}"
    pairs = greedy_match(pred["educacion"], ref["educacion"], score.name_score(study), 70)
    tally.counts("educacion", len(pairs), len(pred["educacion"]), len(ref["educacion"]))
    for i, j, _ in pairs:
        p, r = pred["educacion"][i], ref["educacion"][j]
        tally.hit("edu_titulo", score.same(p["titulo"], r["titulo"])
                  or score.same(f"{p['titulo']} {p['especialidad']}", f"{r['titulo']} {r['especialidad']}"))
        tally.hit("edu_institucion", score.same(p["institucion"], r["institucion"]))
        tally.hit("edu_fin", p["fin"] == r["fin"])

    skills = [s["nombre"] for s in pred["habilidades"]]
    pairs = greedy_match(skills, ref["habilidades"], lambda a, b: fuzz.ratio(score.norm(a), score.norm(b)), 90)
    tally.counts("habilidades", len(pairs), len(skills), len(ref["habilidades"]))

    names = list(dict.fromkeys(language_name(x["idioma"]) for x in pred["idiomas"]))
    pairs = greedy_match(names, ref["idiomas"], lambda a, b: 100 if score.norm(a) == score.norm(b) else 0, 100)
    tally.counts("idiomas", len(pairs), len(names), len(ref["idiomas"]))

    courses = [c["nombre"] for c in pred["certificaciones"]]
    pairs = greedy_match(courses, ref["certificaciones"],
                         lambda a, b: fuzz.token_set_ratio(score.norm(a), score.norm(b)) if score.norm(a) and score.norm(b) else 0, 80)
    tally.counts("certificaciones", len(pairs), len(courses), len(ref["certificaciones"]))


def tally_data(tally: score.Tally) -> dict:
    return {"ratio": dict(tally.ratio), "prf": dict(tally.prf), "values": dict(tally.values)}


def merge(parts: list[dict]) -> score.Tally:
    tally = score.Tally()
    for part in parts:
        for name, (ok, total) in part["ratio"].items():
            tally.ratio[name][0] += ok
            tally.ratio[name][1] += total
        for name, counts in part["prf"].items():
            tally.counts(name, *counts)
        for name, values in part["values"].items():
            tally.values[name] += values
    return tally


# ---------------------------------------------------------------------------------------------------------------------
# 1. Todo Kaggle
# ---------------------------------------------------------------------------------------------------------------------
def full_references(cvs: list[dict]) -> dict[str, dict]:
    """La referencia completa de cada CV de Kaggle (del HTML), guardada después de la primera vez."""
    if REFS.exists():
        with gzip.open(REFS, "rt", encoding="utf-8") as fh:
            refs = json.load(fh)
        if all(cv["id"] in refs for cv in cvs):
            return refs
    csv.field_size_limit(10**9)
    with open(config.KAGGLE_CSV, encoding="utf-8") as fh:
        refs = {row["ID"]: kaggle_full_reference(row["Resume_html"]) for row in csv.DictReader(fh)}
    with gzip.open(REFS, "wt", encoding="utf-8") as fh:
        json.dump(refs, fh, ensure_ascii=False)
    return refs


def evaluate_cv(task: tuple[str, dict, dict]) -> dict:
    cv_id, reference, overrides = task
    reglas_completo.CV_COMPONENTES.update({name: True for name in reglas_completo.COMPONENTES_CV})
    reglas_completo.CV_COMPONENTES.update(overrides)
    with gzip.open(cache_path(cv_id), "rt", encoding="utf-8") as fh:
        pages = json.load(fh)["paginas"]
    _, full = reglas_completo.extract_full(pages) if pages else (None, reglas_completo.empty_full())
    full = score.clean_extraction(full)[0]
    tally = score.Tally()
    score_kaggle_full(tally, full, reference)
    return tally_data(tally)


def run_kaggle(cvs: list[dict], refs: dict, overrides: dict | None = None, processes: int = DEFAULT_PROCESSES) -> list[dict]:
    tasks = [(cv["id"], refs[cv["id"]], overrides or {}) for cv in cvs]
    with ProcessPoolExecutor(processes) as pool:
        return list(pool.map(evaluate_cv, tasks, chunksize=16))


def pct(value) -> str:
    return "—" if value is None else f"{value * 100:.1f} %"


def table(columns: list[tuple[str, dict]], rows: list[tuple[str, str]]) -> list[str]:
    lines = ["| Métrica | " + " | ".join(name for name, _ in columns) + " |", "|---|" + "---|" * len(columns)]
    for label, key in rows:
        if all(summary.get(key) is None for _, summary in columns):
            continue
        cells = [str(s[key]) if key == "fugas_identificadores" and s.get(key) is not None else pct(s.get(key))
                 for _, s in columns]
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    return lines


def kaggle_report(processes: int) -> list[str]:
    cvs = kaggle_cvs()
    prepare_cache(cvs, processes)
    refs = full_references(cvs)
    started = time.perf_counter()
    parts = run_kaggle(cvs, refs, processes=processes)
    seconds = time.perf_counter() - started
    groups = {"vistos": "Vistos (24)", "desarrollo": "Desarrollo", "prueba": "Prueba"}
    summaries = {name: merge([p for cv, p in zip(cvs, parts) if cv["particion"] == name]).summary() for name in groups}
    counts = {name: {key: sum(bool(refs[cv["id"]][key]) for cv in cvs if cv["particion"] == name)
                     for key in ("titulo_profesional", "resumen", "educacion", "habilidades", "idiomas", "certificaciones")}
              for name in groups}
    lines = ["# Reglas del CV completo en todo Kaggle", "",
             "Referencia: el HTML de LiveCareer de cada CV (`extraccion.referencia_completa`). Las reglas nuevas se "
             "escribieron viendo solo la partición de desarrollo; la de prueba se midió una vez, al final.", "",
             f"Tiempo: {seconds:.0f} s para {len(cvs):,} CVs (desde las palabras ya leídas).", ""]
    lines += table([(label, summaries[name]) for name, label in groups.items()], KAGGLE_ROWS)
    lines += ["", "CVs con cada campo en la referencia:", "",
              "| Campo | " + " | ".join(groups.values()) + " |", "|---|" + "---|" * len(groups)]
    for key in ("titulo_profesional", "resumen", "educacion", "habilidades", "idiomas", "certificaciones"):
        lines.append(f"| {key} | " + " | ".join(f"{counts[name][key]:,}" for name in groups) + " |")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "kaggle.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / "kaggle.json").write_text(json.dumps({"particiones": summaries, "cvs_con_campo": counts}, ensure_ascii=False,
                                                indent=1), encoding="utf-8")
    return lines


# ---------------------------------------------------------------------------------------------------------------------
# 2. Banco de prueba: reglas contra LLM
# ---------------------------------------------------------------------------------------------------------------------
def bench_references() -> dict[str, dict]:
    """La referencia completa de los 40 PDFs con texto del banco: la del HTML original, traducido o en dos columnas."""
    csv.field_size_limit(10**9)
    with open(config.KAGGLE_CSV, encoding="utf-8") as fh:
        html = {row["ID"]: row["Resume_html"] for row in csv.DictReader(fh)}
    out = {}
    for entry in select_entries(argparse.Namespace(fuente="kaggle_prueba", solo=None, limite=None)):
        if entry["fuente"] not in TEXT_SOURCES:
            continue
        cv_id = entry["cv_id"]
        source = Path(VARIANT_DIR / "html_es" / f"{cv_id}.html") if entry["fuente"] == "kaggle_es" else None
        out[cv_id] = kaggle_full_reference(source.read_text(encoding="utf-8") if source else html[cv_id.rsplit("_", 1)[1]])
    return out


def bench_report() -> list[str]:
    refs = bench_references()
    sources = {e["cv_id"]: e["fuente"] for e in select_entries(argparse.Namespace(fuente="kaggle_prueba", solo=None, limite=None))}
    summaries, missing = {}, {}
    for group, label in (("todos", f"Los {len(refs)} PDFs con texto"), ("kaggle", "Originales (20)"),
                         ("kaggle_es", "En español (10)"), ("kaggle_2col", "Dos columnas (10)")):
        ids = [cv for cv in refs if group == "todos" or sources[cv] == group]
        summaries[group] = {}
        for arm, _ in BENCH_ARMS:
            responses = load_responses(config.RESP_DIR, arm)
            tally = score.Tally()
            for cv in ids:
                record = responses.get(cv)
                if not record or not record.get("completo"):
                    missing.setdefault(arm, set()).add(cv)
                    continue
                score_kaggle_full(tally, score.extraction_of(record), refs[cv])
            summaries[group][arm] = tally.summary()
    lines = ["# CV completo en el banco de prueba: reglas contra LLM", "",
             "Los PDFs con capa de texto del banco (sin escaneos ni fotos), contra la referencia del HTML de cada uno "
             "(`extraccion.referencia_completa`; la de los PDFs en español sale de su HTML traducido). Las respuestas de "
             "los LLM son las guardadas (API: Claude Haiku 5.5 con el prompt v3.3; local: Qwen3.5-9B), con la misma "
             "limpieza en código que las reglas (`clean_extraction`)."]
    for group, title in (("todos", f"Los {len(refs)} PDFs con texto"), ("kaggle", "Originales (20)"),
                         ("kaggle_es", "En español (10)"), ("kaggle_2col", "Dos columnas (10)")):
        lines += ["", f"## {title}", ""]
        lines += table([(label, summaries[group][arm]) for arm, label in BENCH_ARMS], KAGGLE_ROWS)
    if missing:
        lines += ["", "Sin respuesta guardada: " + "; ".join(f"{arm}: {len(ids)}" for arm, ids in missing.items())]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "banco.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / "banco.json").write_text(json.dumps(summaries, ensure_ascii=False, indent=1), encoding="utf-8")
    return lines


# ---------------------------------------------------------------------------------------------------------------------
# 3. CVs reales: mitades de diseño y control
# ---------------------------------------------------------------------------------------------------------------------
def real_report(text_only: bool = False, halves: tuple[str, ...] = ("diseno", "control", "todos")) -> list[str]:
    entries = {e["cv_id"]: e for e in select_entries(argparse.Namespace(fuente="necodex", solo=None, limite=None))}
    design, check = reglas_reales.split()
    if text_only:
        has_text = {cv for cv, record in load_responses(config.RESP_DIR, "reglas_completo").items()
                    if cv.startswith("nec") and not record.get("sin_texto")}
        design, check = [cv for cv in design if cv in has_text], [cv for cv in check if cv in has_text]
    groups = {"diseno": design, "control": check, "todos": design + check}
    titles = {"diseno": f"Mitad de diseño ({len(design)} CVs)", "control": f"Mitad de control ({len(check)} CVs)",
              "todos": f"Los {len(design) + len(check)} CVs"}
    summaries = {}
    for name in halves:
        reference = score.load_reference(only=groups[name])
        summaries[name] = {arm: score.score_arm(arm, reference, entries)[0] for arm, _ in BENCH_ARMS}
    lines = ["# CV completo en los CVs reales: reglas contra LLM" + (" (solo PDFs con texto)" if text_only else ""), "",
             "Acuerdo con la clave de Claude Opus 5.5 (prompt v3.2, sin revisión humana), con las métricas de "
             "`extraccion.score`. Solo cifras agregadas. Las reglas del CV completo se escribieron con Kaggle (desarrollo) "
             "y se revisaron con la mitad de diseño, sin leer el texto de sus CVs."]
    if text_only:
        lines += ["", "Sin los CVs escaneados: las reglas no tienen OCR."]
    for name in halves:
        lines += ["", f"## {titles[name]}", ""]
        lines += table([(label, summaries[name][arm]) for arm, label in BENCH_ARMS], REAL_ROWS)
    OUT.mkdir(parents=True, exist_ok=True)
    stem = "reales_texto" if text_only else "reales"
    (OUT / f"{stem}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    keep = {name: {arm: {key: values.get(key) for _, key in REAL_ROWS} for arm, values in arms.items()}
            for name, arms in summaries.items()}
    (OUT / f"{stem}.json").write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
    return lines


# Los componentes de la segunda ronda (los que salieron del diagnóstico de la mitad de diseño).
SECOND_ROUND = list(reglas_completo.COMPONENTES_CV)[list(reglas_completo.COMPONENTES_CV).index("encabezados_en_columnas"):]
ABLATION_ARM = "_reglas_completo_ablacion"


def design_summary(overrides: dict, pages: dict, entries: dict) -> dict:
    """Las métricas de extraccion.score en la mitad de diseño (sus CVs con texto) con los componentes dados. Las respuestas
    se escriben en un brazo temporal que se borra al terminar."""
    design, _ = reglas_reales.split()
    cvs = [cv for cv in design if pages[cv] is not None]
    reglas_completo.CV_COMPONENTES.update({name: True for name in reglas_completo.COMPONENTES_CV})
    reglas_completo.CV_COMPONENTES.update(overrides)
    folder = config.RESP_DIR / ABLATION_ARM
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for cv in cvs:
            salida, completo = reglas_completo.extract_full(pages[cv])
            (folder / f"{cv}.json").write_text(json.dumps({"cv_id": cv, "brazo": ABLATION_ARM, "salida": salida,
                                                           "completo": completo, "costo_usd": 0.0}, ensure_ascii=False),
                                               encoding="utf-8")
        return score.score_arm(ABLATION_ARM, score.load_reference(only=cvs), entries, with_coverage=False)[0]
    finally:
        shutil.rmtree(folder, ignore_errors=True)
        reglas_completo.CV_COMPONENTES.update({name: True for name in reglas_completo.COMPONENTES_CV})


def changes(base: dict, other: dict, rows: list[tuple[str, str]]) -> str:
    """"Habilidades F1 83.7 → 52.0 %; ..." con las métricas que cambian al menos medio punto."""
    out = []
    for label, key in rows:
        a, b = base.get(key), other.get(key)
        if key != "fugas_identificadores" and a is not None and b is not None and abs(a - b) >= 0.005:
            out.append(f"{label} {a * 100:.1f} → {b * 100:.1f} %")
    return "; ".join(out) or "sin cambios"


def ablation_report(processes: int) -> list[str]:
    """--ablacion: cada componente de la segunda ronda apagado (uno por uno), en desarrollo de Kaggle y en la mitad de
    diseño, contra todos encendidos. Solo particiones de desarrollo: ni prueba ni la mitad de control."""
    cvs = [cv for cv in kaggle_cvs() if cv["particion"] == "desarrollo"]
    refs = full_references(kaggle_cvs())
    pages = reglas_reales.pages()
    entries = {e["cv_id"]: e for e in select_entries(argparse.Namespace(fuente="necodex", solo=None, limite=None))}
    base_kaggle = merge(run_kaggle(cvs, refs, processes=processes)).summary()
    base_design = design_summary({}, pages, entries)
    results = {}
    for name in SECOND_ROUND:
        results[name] = {"kaggle": merge(run_kaggle(cvs, refs, {name: False}, processes)).summary(),
                         "diseno": design_summary({name: False}, pages, entries)}
    off_all = {name: False for name in SECOND_ROUND}
    results["(todos los de la segunda ronda)"] = {"kaggle": merge(run_kaggle(cvs, refs, off_all, processes)).summary(),
                                                  "diseno": design_summary(off_all, pages, entries)}
    lines = ["# Ablación de los componentes de la segunda ronda", "",
             "Cada componente apagado (uno por uno) contra todos encendidos: las métricas que cambian al menos medio punto "
             "(con todos → sin el componente). Mitad de diseño: sus 11 CVs, contra la clave de Opus (acuerdo, no "
             "exactitud). Kaggle: la partición de desarrollo (1,223 CVs), contra el HTML. Ni la partición de prueba ni la "
             "mitad de control se usan aquí.", "",
             "| Componente | Mitad de diseño | Kaggle (desarrollo) |", "|---|---|---|"]
    for name, res in results.items():
        lines.append(f"| `{name}` | {changes(base_design, res['diseno'], REAL_ROWS)} | "
                     f"{changes(base_kaggle, res['kaggle'], KAGGLE_ROWS)} |")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "ablacion.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    keep = {"base": {"kaggle": base_kaggle, "diseno": {key: base_design.get(key) for _, key in REAL_ROWS}},
            "apagado": {name: {"kaggle": res["kaggle"], "diseno": {key: res["diseno"].get(key) for _, key in REAL_ROWS}}
                        for name, res in results.items()}}
    (OUT / "ablacion.json").write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
    return lines


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--kaggle", action="store_true")
    parser.add_argument("--banco", action="store_true")
    parser.add_argument("--reales", action="store_true")
    parser.add_argument("--ablacion", action="store_true", help="cada componente de la segunda ronda apagado (unos 20 min)")
    parser.add_argument("--procesos", type=int, default=DEFAULT_PROCESSES)
    args = parser.parse_args()
    if args.ablacion:
        print("\n".join(ablation_report(args.procesos)), "\n")
        if not (args.kaggle or args.banco or args.reales):
            return
    if not (args.kaggle or args.banco or args.reales):
        args.kaggle = args.banco = args.reales = True
    if args.kaggle:
        print("\n".join(kaggle_report(args.procesos)), "\n")
    if args.banco:
        print("\n".join(bench_report()), "\n")
    if args.reales:
        print("\n".join(real_report()), "\n")
        print("\n".join(real_report(text_only=True)), "\n")
    print(f"Archivos en {OUT.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()
