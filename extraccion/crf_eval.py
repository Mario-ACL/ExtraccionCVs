"""Evaluación del CRF de extraccion/crf.py contra las reglas escritas a mano (experimento 21).

Pasos (cada uno con su opción):

--etiquetas   Alinea cada PDF de Kaggle con su HTML y guarda la etiqueta de cada palabra en
              salidas/crf/etiquetas.json.gz, con la proporción de palabras alineadas.
--validacion  Validación cruzada de 5 particiones dentro de Kaggle desarrollo (1,223 CVs): cada variante del CRF se
              entrena con 4/5 y etiqueta el 1/5 restante; las reglas v3 corren en los mismos CVs. Así se eligen la
              variante y los parámetros sin tocar prueba ni los CVs reales.
--final V     Entrena la variante V con todo desarrollo y guarda el modelo en salidas/crf/modelo_V.crfsuite.
--prueba V    El modelo final en Kaggle prueba (1,237 CVs), contra las reglas v3. Es el cuarto uso de prueba.
--brazo V     Guarda las respuestas del modelo final como brazo crf (salidas/respuestas/crf/) en el banco de prueba y los
              CVs reales, y las puntúa: el banco contra el HTML (originales, español y dos columnas) y los CVs reales
              contra la clave de Opus, por mitad. La mitad de control se mide aquí: es su tercer uso.

Segunda parte, con diseños generados desde el HTML de desarrollo (extraccion/crf_disenos.py):
--disenos     Validación cruzada en las mismas particiones: CRF solo con originales contra CRF aumentado (originales y
              diseños en las plantillas no apartadas), en originales, plantillas vistas y plantillas apartadas.
--con-disenos Con --final, entrena el modelo aumentado con todo desarrollo y sus diseños (modelo_V_disenos); con
              --prueba y --brazo, lo mide junto al de solo originales (quinto uso de prueba, cuarto de la mitad de
              control; brazo crf_disenos).

Salidas (solo cifras agregadas) en salidas/evaluacion/crf/.
Uso: uv run python -m extraccion.crf_eval --etiquetas | --validacion | --final V | --prueba V | --brazo V
     uv run python -m extraccion.crf_eval --disenos | --final V --con-disenos | --prueba V --con-disenos | --brazo V --con-disenos
"""
import argparse
import csv
import gzip
import json
import random
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

import pycrfsuite

from extraccion import config, crf, crf_disenos, reglas, reglas_kaggle, reglas_reales, score
from extraccion.kaggle_report import aggregate, score_record
from extraccion.run import response_path, select_entries
from extraccion.triage import triage

CRF_DIR = config.OUT_DIR / "crf"
LABELS_PATH = CRF_DIR / "etiquetas.json.gz"
OUT = config.EVAL_DIR / "crf"
PROCESSES = reglas_kaggle.DEFAULT_PROCESSES
FOLDS = 5
FOLD_SEED = 21
ARM = "crf"
# Variantes: (alcance, con la palabra misma como rasgo).
VARIANTS = {
    "seccion": ("seccion", False),
    "seccion_palabras": ("seccion", True),
    "documento": ("documento", False),
}
# Regularización elegida en la validación cruzada de desarrollo (variante seccion): c1 de 0.02 a 2.0 quedó entre 91.5 % y
# 91.9 % de puestos completamente correctos, un empate (menos de medio punto); entre empates, la más regularizada, que
# debería generalizar mejor a diseños y a un idioma que no están en el entrenamiento.
PARAMS = {"c1": 2.0, "c2": 0.2, "max_iterations": 200, "feature.possible_transitions": True}
TOKEN_LABELS = ("PUESTO", "EMPRESA", "LUGAR", "FECHAS", "DESC", "INICIO")  # INICIO: la primera palabra de cada puesto


def load_cache(cv_id: str) -> dict:
    """Las palabras y la referencia de un CV de Kaggle, o de un diseño generado ("<id>__<plantilla>", crf_disenos)."""
    path = crf_disenos.cache_path(cv_id) if "__" in cv_id else reglas_kaggle.cache_path(cv_id)
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------------------------------------------------------------
# Etiquetas
# ---------------------------------------------------------------------------------------------------------------------

def label_task(task: tuple[str, str]) -> tuple[str, str, dict]:
    cv_id, html = task
    doc = crf.document(load_cache(cv_id)["paginas"])
    labels, stats = crf.align_labels(doc["lineas"], html)
    return cv_id, crf.encode(labels), stats


def build_labels(cvs: list[dict]) -> dict:
    if LABELS_PATH.exists():
        with gzip.open(LABELS_PATH, "rt", encoding="utf-8") as fh:
            return json.load(fh)
    csv.field_size_limit(10**9)
    with open(config.KAGGLE_CSV, encoding="utf-8") as fh:
        html = {r["ID"]: r["Resume_html"] for r in csv.DictReader(fh)}
    started = time.perf_counter()
    with ProcessPoolExecutor(PROCESSES) as pool:
        results = list(pool.map(label_task, [(cv["id"], html[cv["id"]]) for cv in cvs], chunksize=8))
    data = {cv_id: {"etiquetas": codes, **stats} for cv_id, codes, stats in results}
    CRF_DIR.mkdir(parents=True, exist_ok=True)
    with gzip.open(LABELS_PATH, "wt", encoding="utf-8") as fh:
        json.dump(data, fh)
    print(f"Etiquetas de {len(data):,} CVs en {time.perf_counter() - started:.0f} s")
    return data


def labels_report(cvs: list[dict], labels: dict) -> list[str]:
    lines = ["# CRF: etiquetas de Kaggle alineadas con el HTML", "",
             "Cada palabra del PDF toma la etiqueta de su pareja en el HTML (difflib sobre palabras normalizadas).", "",
             "| Partición | CVs | Palabras | Alineadas (de las que tienen letras) | CVs con menos de 95 % alineado |",
             "|---|---|---|---|---|"]
    for part in ("vistos", "desarrollo", "prueba"):
        rows = [labels[cv["id"]] for cv in cvs if cv["particion"] == part]
        words = sum(r["palabras"] for r in rows)
        letters = sum(r["con_letras"] for r in rows)
        aligned = sum(r["alineadas"] for r in rows)
        low = sum(r["con_letras"] and r["alineadas"] / r["con_letras"] < 0.95 for r in rows)
        lines.append(f"| {part} | {len(rows):,} | {words:,} | {aligned / letters:.1%} | {low} |")
    counts = Counter(code for cv in cvs if cv["particion"] == "desarrollo" for code in labels[cv["id"]]["etiquetas"])
    total = sum(counts.values())
    lines += ["", "Etiquetas en desarrollo (todas las palabras del documento):", "", "| Etiqueta | Palabras | % |", "|---|---|---|"]
    lines += [f"| {crf.FROM_CODE[c]} | {n:,} | {n / total:.1%} |" for c, n in counts.most_common()]
    return lines


# ---------------------------------------------------------------------------------------------------------------------
# Entrenamiento y predicción
# ---------------------------------------------------------------------------------------------------------------------

def train_task(task: tuple) -> dict:
    """Entrena un CRF con los CVs ids y lo guarda en model_path."""
    ids, labels, alcance, words, params, model_path = task
    started = time.perf_counter()
    trainer = pycrfsuite.Trainer(verbose=False)
    sequences = tokens = mismatched = 0
    for cv_id in ids:
        doc = crf.document(load_cache(cv_id)["paginas"])
        codes = labels[cv_id]
        if sum(len(line["palabras"]) for line in doc["lineas"]) != len(codes):
            mismatched += 1
            continue
        doc_labels = crf.decode(codes)
        for indices, xseq in crf.featurize(doc, alcance, words):
            y = crf.sequence_labels(doc, doc_labels, indices)
            if alcance == "seccion":
                y = ["O" if label == "SECCION" else label for label in y]
            trainer.append(xseq, y)
            sequences += 1
            tokens += len(y)
    trainer.set_params(params)
    trainer.train(str(model_path))
    return {"secuencias": sequences, "palabras": tokens, "cvs_descartados": mismatched,
            "segundos": round(time.perf_counter() - started, 1)}


def predict_task(task: tuple) -> list[tuple[dict, list[dict], Counter]]:
    """Etiqueta y puntúa un grupo de CVs de Kaggle con un modelo."""
    cvs, labels, alcance, words, model_path = task
    tagger = pycrfsuite.Tagger()
    tagger.open(str(model_path))
    out = []
    for cv in cvs:
        data = load_cache(cv["id"])
        doc = crf.document(data["paginas"])
        output, tagged = crf.tag_document(tagger, doc, alcance, words)
        row, job_rows = reglas_kaggle.score(cv, output, data["referencia"], data["error"])
        counts = Counter()
        codes = labels.get(cv["id"])
        if codes and len(codes) == sum(len(line["palabras"]) for line in doc["lineas"]):
            gold = crf.decode(codes)
            for indices, tags in tagged:
                for g, p in zip(crf.sequence_labels(doc, gold, indices), tags):
                    gs, ps = g.endswith(crf.START), p.endswith(crf.START)  # inicio de puesto
                    if gs or ps:
                        counts[("INICIO", "tp" if gs and ps else "fn" if gs else "fp")] += 1
                    # F1 por campo: el inicio de puesto cuenta como su campo ("PUESTO_INI" es PUESTO).
                    g, p = crf.field(g), crf.field(p)
                    g = "O" if g == "SECCION" and alcance == "seccion" else g
                    if g == p:
                        counts[(g, "tp")] += 1
                    else:
                        counts[(p, "fp")] += 1
                        counts[(g, "fn")] += 1
        out.append((row, job_rows, counts))
    return out


def chunks(items: list, size: int) -> list[list]:
    return [items[n:n + size] for n in range(0, len(items), size)]


def predict(cvs: list[dict], labels: dict, alcance: str, words: bool, model_path, pool) -> tuple[list[dict], Counter]:
    tasks = [(chunk, {cv["id"]: labels.get(cv["id"], {}).get("etiquetas") for cv in chunk}, alcance, words, model_path)
             for chunk in chunks(cvs, 40)]
    rows, counts = [], Counter()
    for result in pool.map(predict_task, tasks):
        for row, _, c in result:
            rows.append(row)
            counts.update(c)
    return rows, counts


def token_scores(counts: Counter) -> dict:
    out = {}
    for label in TOKEN_LABELS:
        tp, fp, fn = counts[(label, "tp")], counts[(label, "fp")], counts[(label, "fn")]
        p = tp / (tp + fp) if tp + fp else None
        r = tp / (tp + fn) if tp + fn else None
        out[label] = 2 * p * r / (p + r) if p and r else None
    return out


def folds(cvs: list[dict]) -> list[list[dict]]:
    ordered = sorted(cvs, key=lambda cv: int(cv["id"]))
    random.Random(FOLD_SEED).shuffle(ordered)
    return [ordered[k::FOLDS] for k in range(FOLDS)]


def model_path(name: str):
    CRF_DIR.mkdir(parents=True, exist_ok=True)
    return CRF_DIR / f"modelo_{name}.crfsuite"


# ---------------------------------------------------------------------------------------------------------------------
# Reportes
# ---------------------------------------------------------------------------------------------------------------------

def pct(value) -> str:
    return "—" if value is None else f"{value:.1%}"


JOB_ROWS = [("**Puestos completamente correctos**", "puestos_correctos"),
            ("Completamente correctos, con cargo estricto", "puestos_correctos_estricto"),
            ("Puestos: precisión", "puestos_p"), ("Puestos: exhaustividad", "puestos_r"),
            ("Cargo correcto (emparejados)", "puesto_exacto"), ("Inicio correcto", "inicio_ok"), ("Fin correcto", "fin_ok"),
            ("Actual correcto", "actual_ok"), ("Similitud de descripción", "descripcion_similitud"),
            ("CVs con todos sus puestos correctos", "cvs_todo_correcto")]


def comparison_table(columns: list[tuple[str, dict, dict | None]]) -> list[str]:
    lines = ["| Métrica | " + " | ".join(name for name, _, _ in columns) + " |", "|---|" + "---|" * len(columns)]
    for label, key in JOB_ROWS:
        lines.append(f"| {label} | " + " | ".join(pct(summary.get(key)) for _, summary, _ in columns) + " |")
    for label in TOKEN_LABELS:
        lines.append(f"| F1 por palabra: {label} | " + " | ".join(
            pct(tokens.get(label)) if tokens else "—" for _, _, tokens in columns) + " |")
    return lines


def write(name: str, lines: list[str], data: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("\n".join(lines))
    print(f"\nArchivos en {(OUT / name).relative_to(config.ROOT)}.md y .json")


# ---------------------------------------------------------------------------------------------------------------------
# Pasos
# ---------------------------------------------------------------------------------------------------------------------

def validation(cvs: list[dict], labels: dict, variants: list[str], params: dict, tag: str = "validacion") -> dict:
    dev = [cv for cv in cvs if cv["particion"] == "desarrollo"]
    parts = folds(dev)
    results = {}
    with ProcessPoolExecutor(PROCESSES) as pool:
        rules_rows = reglas_kaggle.run(dev, "reglas_v3", PROCESSES)[0]
        results["reglas_v3"] = {"resumen": reglas_kaggle.summarize(rules_rows), "palabras": None}
        for name in variants:
            alcance, words = VARIANTS[name]
            started = time.perf_counter()
            tasks = []
            for k in range(FOLDS):
                train_ids = [cv["id"] for j, part in enumerate(parts) if j != k for cv in part]
                tasks.append((train_ids, {i: labels[i]["etiquetas"] for i in train_ids}, alcance, words, params,
                              model_path(f"{tag}_{name}_{k}")))
            training = list(pool.map(train_task, tasks))
            rows, counts = [], Counter()
            for k in range(FOLDS):
                r, c = predict(parts[k], labels, alcance, words, model_path(f"{tag}_{name}_{k}"), pool)
                rows += r
                counts.update(c)
            results[name] = {"resumen": reglas_kaggle.summarize(rows), "palabras": token_scores(counts),
                             "entrenamiento": training, "segundos": round(time.perf_counter() - started)}
            print(f"{name}: {pct(results[name]['resumen']['puestos_correctos'])} completamente correctos "
                  f"({results[name]['segundos']} s)")
    return results


TRAIN_PROCESSES = 5  # entrenamientos a la vez (cada uno guarda sus secuencias en memoria)


def rules_task(cv: dict) -> dict:
    """Las reglas v3 en un CV de Kaggle o un diseño generado, puntuadas como en reglas_kaggle."""
    reglas_kaggle.configure(reglas.VERSIONES["reglas_v3"])
    data = load_cache(cv["id"])
    return reglas_kaggle.score(cv, reglas.extract_pages(data["paginas"]), data["referencia"], data["error"])[0]


def design_groups(dev: list[dict], design: dict) -> dict[str, list[dict]]:
    """{cv_id: [entradas de sus diseños generados]}, con el formato de los CVs de reglas_kaggle."""
    info = {cv["id"]: cv for cv in dev}
    out = defaultdict(list)
    for doc in sorted(design):
        base = doc.split("__", 1)[0]
        if base in info:
            out[base].append({**info[base], "id": doc, "plantilla": crf_disenos.template_of(doc),
                              "idioma": design[doc].get("idioma", "en")})
    return out


def design_validation(cvs: list[dict], labels: dict, params: dict) -> tuple[list[str], dict]:
    """Validación cruzada con diseños generados (las mismas 5 particiones de desarrollo).

    En cada partición se entrenan tres modelos con los CVs de las otras cuatro: solo originales (como el CRF de la
    primera parte), aumentado (originales más sus diseños en las plantillas fijas no apartadas) y aleatorio
    (originales más su diseño aleatorio). Los tres, y las reglas v3, etiquetan los CVs de la partición: originales,
    diseños en plantillas vistas, diseños aleatorios y diseños en plantillas apartadas.
    Un modelo que ya existe no se vuelve a entrenar (para volver a entrenarlo, bórralo de salidas/crf/).
    """
    design = crf_disenos.load_labels()
    dev = [cv for cv in cvs if cv["particion"] == "desarrollo"]
    parts = folds(dev)
    docs = design_groups(dev, design)
    every = {**labels, **design}
    seen = [t for t in crf_disenos.PLANTILLAS if t not in crf_disenos.APARTADAS]
    alcance, words = VARIANTS["seccion"]
    models = ("originales", "aumentado", "aleatorio")
    tasks = []
    for k in range(FOLDS):
        train = [cv["id"] for j, part in enumerate(parts) if j != k for cv in part]
        sets = {"originales": train,
                "aumentado": train + [d["id"] for cv_id in train for d in docs[cv_id] if d["plantilla"] in seen],
                "aleatorio": train + [d["id"] for cv_id in train for d in docs[cv_id] if d["plantilla"] == crf_disenos.ALEATORIA]}
        for name, ids in sets.items():
            if not model_path(f"disenos_{name}_{k}").exists():
                tasks.append((ids, {i: every[i]["etiquetas"] for i in ids}, alcance, words, params,
                              model_path(f"disenos_{name}_{k}")))
    started = time.perf_counter()
    with ProcessPoolExecutor(TRAIN_PROCESSES) as pool:
        training = list(pool.map(train_task, tasks))
    print(f"Entrenamiento ({len(tasks)} modelos): {time.perf_counter() - started:.0f} s", flush=True)

    rows = {name: defaultdict(list) for name in ("reglas_v3", *models)}  # modelo -> grupo -> filas
    counts = {name: defaultdict(Counter) for name in models}

    def group_of(entry: dict) -> list[str]:
        if "plantilla" not in entry:
            return ["originales"]
        if entry["plantilla"] == crf_disenos.ALEATORIA:
            return ["aleatorias", f"aleatorias_{entry['idioma']}"]
        kind = "apartadas" if entry["plantilla"] in crf_disenos.APARTADAS else "vistas"
        return [kind, entry["plantilla"], f"{kind}_{entry['idioma']}"]

    with ProcessPoolExecutor(PROCESSES) as pool:
        for k in range(FOLDS):
            entries = parts[k] + [d for cv in parts[k] for d in docs[cv["id"]]]
            groups = [group_of(entry) for entry in entries]
            for entry_groups, row in zip(groups, pool.map(rules_task, entries, chunksize=8)):
                for group in entry_groups:
                    rows["reglas_v3"][group].append(row)
            for name in models:
                path = model_path(f"disenos_{name}_{k}")
                tasks = [(chunk, {e["id"]: every.get(e["id"], {}).get("etiquetas") for e in chunk}, alcance, words, path)
                         for chunk in chunks(entries, 40)]
                results = [item for result in pool.map(predict_task, tasks) for item in result]
                for entry_groups, (row, _, c) in zip(groups, results):
                    for group in entry_groups:
                        rows[name][group].append(row)
                        counts[name][group].update(c)
        print(f"Predicción: {time.perf_counter() - started:.0f} s", flush=True)

    summary = {name: {group: reglas_kaggle.summarize(r) for group, r in groups.items()} for name, groups in rows.items()}
    tokens = {name: {group: token_scores(c) for group, c in groups.items()} for name, groups in counts.items()}
    columns = [("reglas_v3", "Reglas v3"), ("originales", "CRF solo originales"), ("aumentado", "CRF plantillas fijas"),
               ("aleatorio", "CRF diseño aleatorio")]
    order = [("originales", "Originales de Kaggle")]
    order += [("vistas", "**Diseños en plantillas fijas vistas**")] + [(t, f"· {t}") for t in seen]
    order += [("vistas_en", "· fechas y títulos en inglés"), ("vistas_es", "· fechas y títulos en español")]
    order += [("aleatorias", "**Diseños aleatorios**"), ("aleatorias_en", "· fechas y títulos en inglés"),
              ("aleatorias_es", "· fechas y títulos en español")]
    order += [("apartadas", "**Diseños en plantillas apartadas**")] + [(t, f"· {t}") for t in crf_disenos.APARTADAS]
    order += [("apartadas_en", "· fechas y títulos en inglés"), ("apartadas_es", "· fechas y títulos en español")]
    lines = [f"# CRF con diseños generados: validación cruzada en Kaggle desarrollo (c1={params['c1']}, c2={params['c2']})", "",
             f"Las mismas {FOLDS} particiones de desarrollo que la primera parte. *Plantillas fijas* se entrena con los "
             f"originales y sus diseños en las plantillas vistas ({', '.join(seen)}); *diseño aleatorio*, con los "
             "originales y un diseño aleatorio de cada CV. Las plantillas apartadas "
             f"({', '.join(crf_disenos.APARTADAS)}) son diseños que ningún modelo vio. Cada CV y sus diseños los etiqueta un "
             "modelo que no los vio.", "",
             "## Puestos completamente correctos", "",
             "| Grupo | Puestos | " + " | ".join(label for _, label in columns) + " |", "|---|---|" + "---|" * len(columns)]
    for group, title in order:
        if group not in summary["reglas_v3"]:
            continue
        n = summary["reglas_v3"][group]["puestos_en_referencia"]
        lines.append(f"| {title} | {n:,} | " + " | ".join(pct(summary[name][group]["puestos_correctos"])
                                                        for name, _ in columns) + " |")
    for group, title in (("originales", "Originales"), ("vistas", "Plantillas fijas vistas"),
                         ("aleatorias", "Diseños aleatorios"), ("apartadas", "Plantillas apartadas")):
        lines += ["", f"## {title}", ""]
        lines += comparison_table([(label, summary[name][group], tokens.get(name, {}).get(group)) for name, label in columns])
    return lines, {"parametros": params, "resumen": summary, "palabras": tokens, "entrenamiento": training}


def final_with_designs(cvs: list[dict], labels: dict, params: dict, variant: str) -> None:
    """El modelo final aumentado: todo desarrollo más el diseño aleatorio de cada CV.

    Es la receta que ganó en la validación (en plantillas apartadas, 55.2 % contra 43.4 % de las plantillas fijas). Las
    plantillas fijas no se agregan: esa mezcla no se validó.
    """
    design = crf_disenos.load_labels()
    alcance, words = VARIANTS[variant]
    dev_ids = [cv["id"] for cv in cvs if cv["particion"] == "desarrollo"]
    ids = dev_ids + sorted(d for d in design if d.split("__", 1)[0] in set(dev_ids)
                           and crf_disenos.template_of(d) == crf_disenos.ALEATORIA)
    every = {**labels, **design}
    stats = train_task((ids, {i: every[i]["etiquetas"] for i in ids}, alcance, words, params,
                        model_path(f"{variant}_disenos")))
    print(f"Modelo {variant}_disenos entrenado con desarrollo y sus diseños: {stats}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--etiquetas", action="store_true")
    parser.add_argument("--validacion", nargs="*", metavar="VARIANTE", help="variantes (todas si no se dan)")
    parser.add_argument("--c1", type=float, default=PARAMS["c1"])
    parser.add_argument("--c2", type=float, default=PARAMS["c2"])
    parser.add_argument("--final", choices=list(VARIANTS))
    parser.add_argument("--prueba", choices=list(VARIANTS))
    parser.add_argument("--brazo", choices=list(VARIANTS))
    parser.add_argument("--disenos", action="store_true", help="validación cruzada con diseños generados (crf_disenos)")
    parser.add_argument("--con-disenos", action="store_true",
                        help="--final, --prueba y --brazo con el modelo aumentado con diseños (brazo crf_disenos)")
    args = parser.parse_args()
    cvs = reglas_kaggle.kaggle_cvs()
    labels = build_labels(cvs)
    params = {**PARAMS, "c1": args.c1, "c2": args.c2}

    if args.etiquetas:
        write("etiquetas", labels_report(cvs, labels), {})
    if args.validacion is not None:
        variants = args.validacion or list(VARIANTS)
        tag = "validacion" if (args.c1, args.c2) == (PARAMS["c1"], PARAMS["c2"]) else f"validacion_c1_{args.c1}_c2_{args.c2}"
        results = validation(cvs, labels, variants, params, tag)
        columns = [("Reglas v3", results["reglas_v3"]["resumen"], None)]
        columns += [(f"CRF {name}", results[name]["resumen"], results[name]["palabras"]) for name in variants]
        lines = [f"# CRF contra reglas v3: validación cruzada en Kaggle desarrollo (c1={args.c1}, c2={args.c2})", "",
                 f"{FOLDS} particiones de los 1,223 CVs de desarrollo: cada CV lo etiqueta un modelo que no lo vio. "
                 "Las reglas v3 corren en los mismos CVs. Mismas métricas que `reglas_kaggle`.", ""]
        lines += comparison_table(columns)
        write(tag, lines, {"parametros": params, **results})
    if args.disenos:
        lines, data = design_validation(cvs, labels, params)
        write("validacion_disenos", lines, data)
    if args.final and args.con_disenos:
        final_with_designs(cvs, labels, params, args.final)
    elif args.final:
        alcance, words = VARIANTS[args.final]
        dev_ids = [cv["id"] for cv in cvs if cv["particion"] == "desarrollo"]
        stats = train_task((dev_ids, {i: labels[i]["etiquetas"] for i in dev_ids}, alcance, words, params,
                            model_path(args.final)))
        print(f"Modelo {args.final} entrenado con desarrollo: {stats}")
    if args.prueba:
        test_report(cvs, labels, args.prueba, args.con_disenos)
    if args.brazo:
        arm_report(args.brazo, args.con_disenos)


def test_report(cvs: list[dict], labels: dict, variant: str, with_designs: bool) -> None:
    alcance, words = VARIANTS[variant]
    test = [cv for cv in cvs if cv["particion"] == "prueba"]
    columns = [("Reglas v3", reglas_kaggle.summarize(reglas_kaggle.run(test, "reglas_v3", PROCESSES)[0]), None)]
    names = [variant, f"{variant}_disenos"] if with_designs else [variant]
    with ProcessPoolExecutor(PROCESSES) as pool:
        for name in names:
            rows, counts = predict(test, labels, alcance, words, model_path(name), pool)
            title = "CRF aumentado con diseños" if name.endswith("_disenos") else f"CRF {variant}"
            columns.append((title, reglas_kaggle.summarize(rows), token_scores(counts)))
    use = ("Quinto uso de la partición de prueba (los anteriores: versiones 2 y 3 de la experiencia, el CV completo de "
           "las reglas y el CRF de la primera parte). El CRF solo con originales se vuelve a medir junto, sin decidir "
           "nada con él." if with_designs else
           "Cuarto uso de la partición de prueba (los anteriores: versiones 2 y 3 de la experiencia y el CV completo de "
           "las reglas).")
    lines = [f"# CRF ({variant}{' y aumentado con diseños' if with_designs else ''}) contra reglas v3 en Kaggle prueba", "",
             f"Modelos entrenados con todo desarrollo. {use}", ""]
    lines += comparison_table(columns)
    write(f"prueba_{variant}{'_disenos' if with_designs else ''}", lines,
          {title: {"resumen": summary, "palabras": tokens} for title, summary, tokens in columns})


# ---------------------------------------------------------------------------------------------------------------------
# Brazo crf: banco de prueba y CVs reales
# ---------------------------------------------------------------------------------------------------------------------

def save_arm(variant: str, arm: str = ARM, name: str | None = None) -> None:
    """Guarda las respuestas del modelo name (por omisión, el de la variante) como el brazo arm."""
    alcance, words = VARIANTS[variant]
    name = name or variant
    tagger = pycrfsuite.Tagger()
    tagger.open(str(model_path(name)))
    # Los mismos archivos que las demás rutas: los 22 CVs reales y los 60 del banco de prueba (grupo kaggle_prueba).
    entries = [e for fuente in ("necodex", "kaggle_prueba")
               for e in select_entries(argparse.Namespace(fuente=fuente, solo=None, limite=None))]
    for entry in entries:
        path = config.ROOT / entry["ruta"]
        plan = triage(path)
        started = time.perf_counter()
        no_text = plan["ruta"] == "imagenes"
        output = ({"idioma": "es", "secciones": [], "experiencias": []} if no_text
                  else crf.extract_with(tagger, crf.document(reglas.read_pages(path)), alcance, words))
        record = {"cv_id": entry["cv_id"], "brazo": arm, "etiqueta": f"{arm} ({name})", "modelo": "CRF lineal (sin LLM)",
                  "esfuerzo": "—", "via": "local", "modo": "estandar", "latencia_s": round(time.perf_counter() - started, 3),
                  "costo_usd": 0.0, "triage": plan, "sin_texto": no_text, "salida": output}
        out = response_path(arm, entry["cv_id"])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Brazo {arm} ({name}): {len(entries)} archivos en {response_path(arm, 'x').parent.relative_to(config.ROOT)}")


DESIGN_ARM = "crf_disenos"
BANK_GROUPS = [("kaggle", "Originales (20)"), ("kaggle_es", "Español (10)"), ("kaggle_2col", "Dos columnas (10)")]
BANK_ARMS = [("reglas_v3", "Reglas v3"), (ARM, "CRF"), ("local", "LLM local"), ("v33", "API (Haiku v3.3)")]
REAL_ARMS = [("reglas_v3", "Reglas v3"), (ARM, "CRF"), ("local", "LLM local (Qwen3.5-9B)"), ("v33", "API (Haiku 5.5, v3.3)")]


def with_design_arm(arms: list[tuple[str, str]]) -> list[tuple[str, str]]:
    out = []
    for arm, label in arms:
        out.append((arm, "CRF solo originales" if arm == ARM else label))
        if arm == ARM:
            out.append((DESIGN_ARM, "CRF aumentado"))
    return out


def bank_summary(arm: str, fuente: str) -> dict:
    entries = [e for e in select_entries(argparse.Namespace(fuente="kaggle_prueba", solo=None, limite=None))
               if e["fuente"] == fuente]
    rows = []
    for entry in entries:
        record = json.loads(response_path(arm, entry["cv_id"]).read_text(encoding="utf-8"))
        rows.append(score_record(entry, record))
    return aggregate(rows)


def arm_report(variant: str, with_designs: bool = False) -> None:
    save_arm(variant)
    bank_arms, real_arms = BANK_ARMS, REAL_ARMS
    control_use = "tercer uso"
    if with_designs:
        save_arm(variant, DESIGN_ARM, f"{variant}_disenos")
        bank_arms, real_arms = with_design_arm(BANK_ARMS), with_design_arm(REAL_ARMS)
        control_use = "cuarto uso; el CRF solo con originales se vuelve a medir junto"
    lines = [f"# Brazo CRF ({variant}{', solo originales y aumentado con diseños' if with_designs else ''}): "
             "banco de prueba y CVs reales", "",
             "## Banco de prueba, contra el HTML (exactitud)", "",
             "Puestos completamente correctos por formato. Los PDFs en español salen de su HTML traducido; el CRF se "
             "entrenó solo con CVs en inglés (el aumentado, también con diseños con fechas y títulos en español). La "
             "plantilla de dos columnas del banco no está entre las de los diseños generados.", "",
             "| Formato | " + " | ".join(label for _, label in bank_arms) + " |", "|---|" + "---|" * len(bank_arms)]
    bank = {}
    for fuente, title in BANK_GROUPS:
        bank[fuente] = {arm: bank_summary(arm, fuente) for arm, _ in bank_arms}
        lines.append(f"| {title} | " + " | ".join(pct(bank[fuente][arm]["puestos_correctos"]) for arm, _ in bank_arms) + " |")
    for fuente, title in BANK_GROUPS:
        lines += ["", f"### {title}", "", "| Métrica | " + " | ".join(label for _, label in bank_arms) + " |",
                  "|---|" + "---|" * len(bank_arms)]
        for label, key in (("Puestos: precisión", "puestos_p"), ("Puestos: exhaustividad", "puestos_r"),
                           ("Cargo correcto (emparejados)", "puesto_exacto"), ("Inicio correcto", "inicio_ok"),
                           ("Fin correcto", "fin_ok"), ("Similitud de descripción", "descripcion_similitud")):
            lines.append(f"| {label} | " + " | ".join(pct(bank[fuente][arm].get(key)) for arm, _ in bank_arms) + " |")

    entries = {e["cv_id"]: e for e in select_entries(argparse.Namespace(fuente="necodex", solo=None, limite=None))}
    design, check = reglas_reales.split()
    text = {cv for cv, pages in reglas_reales.pages().items() if pages}
    halves = {"diseno": design, "control": check,
              "control_texto": [cv for cv in check if cv in text], "todos_texto": [cv for cv in design + check if cv in text]}
    titles = {"diseno": f"Mitad de diseño ({len(design)} CVs; el CRF no la vio, pero las reglas v3 sí)",
              "control": f"Mitad de control ({len(check)} CVs; {control_use})",
              "control_texto": f"Mitad de control, solo PDFs con texto ({len(halves['control_texto'])} CVs)",
              "todos_texto": f"Los {len(halves['todos_texto'])} CVs con texto"}
    real = {}
    lines += ["", "## CVs reales, contra la clave de Opus (acuerdo, no exactitud)"]
    for name, cvs in halves.items():
        reference = score.load_reference(only=cvs)
        real[name] = {arm: score.score_arm(arm, reference, entries)[0] for arm, _ in real_arms}
        lines += ["", f"### {titles[name]}", "", "| Métrica | " + " | ".join(label for _, label in real_arms) + " |",
                  "|---|" + "---|" * len(real_arms)]
        for key, label in reglas_reales.COMPARED_METRICS:
            lines.append(f"| {label} | " + " | ".join(pct(real[name][arm].get(key)) for arm, _ in real_arms) + " |")
    keep = {half: {arm: {key: values.get(key) for key, _ in reglas_reales.COMPARED_METRICS} for arm, values in arms.items()}
            for half, arms in real.items()}
    write(f"brazo_{variant}{'_disenos' if with_designs else ''}", lines, {"banco": bank, "reales": keep})


if __name__ == "__main__":
    main()
