"""Las reglas en los 22 CVs reales de Necodex, con una mitad de diseño y una de control.

La versión 3 de las reglas se diseñó viendo errores de los CVs reales, así que se aparta una mitad para medir sin
sesgo: la mitad de diseño (11 CVs) se puede analizar; la de control (11) solo se mide, al final. La partición es fija
(semilla 42 sobre los cv_id ordenados).

El análisis no lee el texto de los CVs: solo conteos, posiciones y la forma de las líneas (shape: cada palabra cambiada
por su clase, salvo un vocabulario común de encabezados, cargos, meses y palabras funcionales).

La comparación es la de extraccion.score: los puestos se emparejan con la clave (Claude Opus 5.5) por cargo, empresa,
fecha de inicio y descripción, y un puesto es completamente correcto si cargo, empresa, inicio, fin y actual coinciden
y la descripción es al menos 90 % igual. Es acuerdo con la clave, no exactitud: la clave no está revisada a mano.

Con --comparar, puntúa con extraccion.score las respuestas guardadas de las versiones de las reglas y de las rutas con
LLM (local y API) en cada mitad, para compararlas en los mismos CVs. Escribe salidas/evaluacion/reglas_reales/
comparacion.md y comparacion.json (solo cifras agregadas). Con --solo-texto, sin los CVs escaneados (los que el triage
manda como imagen), en comparacion_texto.md y comparacion_texto.json. Antes hay que guardar cada versión de las reglas como brazo
(uv run python -m extraccion.reglas --version reglas_v3).

Uso: uv run python -m extraccion.reglas_reales [--version reglas_v3] [--comparar [--solo-texto]]
"""
import argparse
import json
import random
import re
import sys
from functools import lru_cache

from extraccion import config, reglas, score
from extraccion.evaluate import JOB_MATCH_THRESHOLD, greedy_match, job_similarity
from extraccion.run import select_entries
from extraccion.triage import triage

SPLIT_SEED = 42
OUT = config.EVAL_DIR / "reglas_reales"
COMPARED_ARMS = [("reglas", "Reglas v1"), ("reglas_v2", "Reglas v2"), ("reglas_v3", "Reglas v3"),
                 ("local", "LLM local (Qwen3.5-9B)"), ("v33", "API (Haiku 5.5, v3.3)")]
COMPARED_METRICS = [("experiencias_r", "Puestos encontrados"), ("experiencias_p", "Puestos: precisión"),
                    ("exp_puesto", "Cargo correcto"), ("exp_empresa", "Empresa correcta"), ("exp_inicio", "Inicio correcto"),
                    ("exp_lineas_recuperadas", "Líneas de la descripción recuperadas"),
                    ("exp_todo_correcto", "Completamente correcta"), ("cobertura", "Cobertura del texto del PDF")]
EMPTY = {"idioma": "es", "secciones": [], "experiencias": []}


@lru_cache(maxsize=1)
def split() -> tuple[list[str], list[str]]:
    """(mitad de diseño, mitad de control) de los cv_id de Necodex."""
    cvs = sorted(e["cv_id"] for e in select_entries(argparse.Namespace(fuente="necodex", solo=None, limite=None)))
    shuffled = cvs[:]
    random.Random(SPLIT_SEED).shuffle(shuffled)
    half = len(shuffled) // 2
    return sorted(shuffled[:half]), sorted(shuffled[half:])


@lru_cache(maxsize=1)
def pages() -> dict[str, list | None]:
    """Las palabras de cada CV real (None si no tiene capa de texto: escaneos, que las reglas no leen)."""
    out = {}
    for entry in select_entries(argparse.Namespace(fuente="necodex", solo=None, limite=None)):
        path = config.ROOT / entry["ruta"]
        out[entry["cv_id"]] = None if triage(path)["ruta"] == "imagenes" else reglas.read_pages(path)
    return out


@lru_cache(maxsize=1)
def key() -> dict[str, list[dict]]:
    """Los puestos de la clave, con la misma limpieza que score.py."""
    return {cv: score.extraction_of(record)["experiencias"] for cv, record in score.load_reference().items()}


def run(overrides: dict | None = None, version: str = "reglas") -> dict[str, dict]:
    """La salida de una versión de las reglas (más cambios) en los 22 CVs reales."""
    reglas.use_version(version)
    reglas.COMPONENTES.update(overrides or {})
    try:
        return {cv: reglas.extract_pages(p) if p else EMPTY for cv, p in pages().items()}
    finally:
        reglas.use_version("reglas")


def job_results(outputs: dict[str, dict], cvs: list[str]) -> list[dict]:
    """Una fila por puesto de la clave: si se encontró y qué campos coinciden. Sin texto de los CVs."""
    rows = []
    for cv in cvs:
        ref = key()[cv]
        pred = score.extraction_of({"salida": outputs[cv]})["experiencias"]
        pairs = greedy_match(pred, ref, lambda a, b: job_similarity(a, b, with_company=True), JOB_MATCH_THRESHOLD)
        partner = {j: i for i, j, _ in pairs}
        has_section = any(s["tipo"] == "experiencia" for s in outputs[cv]["secciones"])
        for j, r in enumerate(ref):
            row = {"cv": cv, "n": j + 1, "encontrado": j in partner, "puesto": False, "empresa": False, "fechas": False,
                   "descripcion": False}
            if j in partner:
                p = pred[partner[j]]
                row.update(puesto=score.same(p["puesto"], r["puesto"]), empresa=score.same(p["empresa"], r["empresa"]),
                           fechas=all(p[f] == r[f] for f in ("inicio", "fin", "actual")),
                           descripcion=score.similarity(p["descripcion"], r["descripcion"]) >= score.FULL_DESCRIPTION_OK)
            row["correcto"] = row["encontrado"] and all(row[f] for f in ("puesto", "empresa", "fechas", "descripcion"))
            row["primer_error"] = ("sin_texto" if pages()[cv] is None else "sin_seccion" if not has_section
                                   else "no_encontrado" if not row["encontrado"]
                                   else next((f for f in ("puesto", "empresa", "fechas", "descripcion") if not row[f]),
                                             "correcto"))
            rows.append(row)
    return rows


FIELDS = ("encontrado", "puesto", "empresa", "fechas", "descripcion", "correcto")


def summarize(rows: list[dict], outputs: dict[str, dict], cvs: list[str]) -> dict:
    """Conteos sobre los puestos de la clave, y los puestos extraídos que no están en la clave."""
    out = {"puestos_clave": len(rows), **{f: sum(r[f] for r in rows) for f in FIELDS}}
    out["extraidos"] = sum(len(outputs[cv]["experiencias"]) for cv in cvs)
    out["de_mas"] = out["extraidos"] - out["encontrado"]
    return out


COMMON_WORDS = set("""ene enero feb febrero mar marzo abr abril may mayo jun junio jul julio ago agosto sep sept septiembre
oct octubre nov noviembre dic diciembre jan january february march april june july august september october november
december actual actualidad presente present current hoy fecha a al hasta to from desde del de la el y e o en para por con
los las un una of the and in at for with company name s c v r l sa cv inc llc ltd corp""".split())


def shape(text: str) -> str:
    """La forma de una línea sin su contenido: "Analista de datos | Grupo Delta 2019 - 2021" -> "analista de a | grupo Aa 9999 - 9999".

    Quedan las palabras del léxico de encabezados y de cargos, meses, palabras funcionales y signos; las demás se cambian
    por su clase (Aa, AA, a) y los dígitos por 9. Las repeticiones se juntan ("Aa×3").
    """
    common = COMMON_WORDS | reglas.TITLE_WORDS | reglas.SPANISH | reglas.ENGLISH
    common |= {w for phrases in reglas.HEADERS.values() for phrase in phrases for w in phrase.split()}
    out = []
    for token in re.findall(r"\w+|[^\w\s]", text):
        if "@" in token:
            out.append("@")
        elif token.isdigit():
            out.append("9" * len(token))
        elif reglas.plain(token) in common:
            out.append(token)
        elif re.match(r"\w", token):
            out.append("AA" if token.isupper() and len(token) > 1 else "Aa" if token[:1].isupper() else "a")
        else:
            out.append(token)
    return re.sub(r"\b(Aa|AA|a)( \1\b)+", lambda m: f"{m.group(1)}×{len(m.group(0).split())}", " ".join(out))


def compare(text_only: bool = False) -> dict:
    """Las métricas de extraccion.score de cada brazo de COMPARED_ARMS en cada mitad (y en los 22 CVs).

    text_only: sin los CVs escaneados (sin capa de texto), que las reglas no pueden leer.
    """
    entries = {e["cv_id"]: e for e in select_entries(argparse.Namespace(fuente="necodex", solo=None, limite=None))}
    design, check = split()
    if text_only:
        design, check = [cv for cv in design if pages()[cv]], [cv for cv in check if pages()[cv]]
    out = {"cvs": {"diseno": len(design), "control": len(check), "todos": len(design) + len(check)}}
    for name, cvs in (("diseno", design), ("control", check), ("todos", design + check)):
        reference = score.load_reference(only=cvs)
        out[name] = {arm: score.score_arm(arm, reference, entries)[0] for arm, _ in COMPARED_ARMS}
    return out


def write_comparison(result: dict, text_only: bool = False) -> list[str]:
    def pct(value):
        return "—" if value is None else f"{value * 100:.1f} %"
    n = result["cvs"]
    titles = {"diseno": f"Mitad de diseño ({n['diseno']} CVs: se vio su estructura al escribir la versión 3)",
              "control": f"Mitad de control ({n['control']} CVs: no se vio; la cifra justa para comparar)",
              "todos": f"Los {n['todos']} CVs"}
    lines = ["# CVs reales: reglas contra LLM, por mitad" + (" (solo PDFs con texto)" if text_only else ""), "",
             "Acuerdo con la clave de respuestas (Claude Opus 5.5), con las métricas de `extraccion.score`. Los campos de "
             "cada puesto (cargo, empresa, inicio, completamente correcta) se cuentan sobre los puestos emparejados con la "
             "clave. Solo cifras agregadas."]
    for name, title in titles.items():
        lines += ["", f"## {title}", "", "| Métrica | " + " | ".join(label for _, label in COMPARED_ARMS) + " |",
                  "|---|" + "---|" * len(COMPARED_ARMS)]
        for key, label in COMPARED_METRICS:
            lines.append(f"| {label} | " + " | ".join(pct(result[name][arm].get(key)) for arm, _ in COMPARED_ARMS) + " |")
    if text_only:
        lines[2:2] = ["Sin los CVs escaneados: las reglas no tienen OCR y les sacan 0.", ""]
    OUT.mkdir(parents=True, exist_ok=True)
    name = "comparacion_texto" if text_only else "comparacion"
    (OUT / f"{name}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    keep = {half: {arm: {key: values.get(key) for key, _ in COMPARED_METRICS} for arm, values in arms.items()}
            for half, arms in result.items() if half != "cvs"}
    keep["cvs"] = n
    (OUT / f"{name}.json").write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
    return lines


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", default="reglas", choices=list(reglas.VERSIONES))
    parser.add_argument("--comparar", action="store_true", help="reglas contra LLM en cada mitad, desde las respuestas guardadas")
    parser.add_argument("--solo-texto", action="store_true", help="con --comparar: sin los CVs escaneados")
    args = parser.parse_args()
    if args.comparar:
        print("\n".join(write_comparison(compare(args.solo_texto), args.solo_texto)))
        print(f"\nArchivos en {OUT.relative_to(config.ROOT)}")
        return
    design, check = split()
    outputs = run(version=args.version)
    for name, cvs in (("diseño", design), ("control", check)):
        s = summarize(job_results(outputs, cvs), outputs, cvs)
        print(f"{args.version}, mitad de {name} ({len(cvs)} CVs, {s['puestos_clave']} puestos en la clave): "
              + ", ".join(f"{f} {s[f]}" for f in FIELDS) + f", de más {s['de_mas']}")


if __name__ == "__main__":
    main()
