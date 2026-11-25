"""Ejemplos reales de cada regla en CVs de Kaggle: dónde se necesita y dónde falla. Escribe EJEMPLOS_REGLAS.md.

Para cada regla compara las reglas sin ella y con ella en la partición de desarrollo de Kaggle (1,223 CVs públicos):
- versión 1: los componentes que más aportan, apagados contra encendidos;
- versión 2: la versión 1 contra la versión 1 más la regla;
- versión 3: la versión 2 contra la versión 2 más la regla.

De los puestos de la referencia que la regla arregla (sin ella no están completamente correctos y con ella sí) elige uno, y
de los que empeora, otro. Muestra las líneas del PDF tal como las lee pdfplumber alrededor del puesto, lo que extraen las
reglas sin y con la regla, y lo que marca el HTML de referencia. Entre los candidatos (al azar, semilla fija) elige el de
fragmento más corto, para que se lea fácil.

Solo usa CVs de Kaggle; los CVs reales de Necodex no se muestran. Las reglas de la versión 3 que no cambian nada en Kaggle
se señalan y remiten a su ejemplo inventado en COMO_FUNCIONAN_LAS_REGLAS.md.

Uso: uv run python -m extraccion.reglas_ejemplos [--procesos N]
"""
import argparse
import gzip
import json
import random
import re
import sys
from statistics import median

from rapidfuzz import fuzz

from extraccion import config, reglas
from extraccion.dates import parse_range
from extraccion.evaluate import JOB_MATCH_THRESHOLD, greedy_match, job_similarity
from extraccion.pdf_text import normalize_for_match
from extraccion.reglas_kaggle import DEFAULT_PROCESSES, cache_path, configure, kaggle_cvs, prepare_cache, run_variants
from extraccion.schema import clean_jobs

OUT = config.ROOT / "EJEMPLOS_REGLAS.md"
CANDIDATES = 25      # candidatos por regla entre los que se elige el fragmento más corto
LINE_CHARS = 110     # largo máximo de una línea en el fragmento
V2 = reglas.VERSIONES["reglas_v2"]

# Componentes de la versión 1 que más aportan en la ablación (EXPERIMENTO_REGLAS.md §3).
V1_RULES = {
    "linea_arriba": "El cargo puede ir en la línea de arriba de las fechas",
    "solo_experiencia": "Los puestos se buscan solo dentro de la sección de experiencia",
    "sangria": "Una línea con más sangría que la de fechas es descripción, no encabezado del puesto",
}
# Dónde está el ejemplo inventado de las reglas de la versión 3 que no cambian nada en Kaggle.
GUIDE = {
    "dos_lineas_arriba": "§6, ejemplo C", "anio_corto": "§5.2", "dia_del_mes": "§5.2", "guion_lugar": "§7.2",
    "columnas_por_documento": "§3", "rango_en_tabla": "§5.2, ejemplo D", "barra_lateral": "§3", "vineta_privada": "§6",
    "coma_lugar": "§7.2 y ejemplo B", "fechas_entre_parentesis": "§5.2", "lado_del_cargo": "§7.3",
    "celda_derecha": "§6", "parentesis_no_cuenta": "§6", "parrafo_continua": "§6, ejemplo E",
}
# Datos de contacto: los fragmentos que los traen no se usan como ejemplo, y si queda alguno se oculta.
CONTACT = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+|https?://\S+|www\.\S+|\(?\b\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}\b"
                     r"|\b\d{7,}\b")


def mask(text: str) -> str:
    return CONTACT.sub("[dato de contacto]", text)


ERRORS = {"correcto": "completamente correcto", "no_encontrado": "no se encontró el puesto",
          "sin_seccion": "no se detectó la sección de experiencia", "sin_puestos": "la sección de experiencia quedó sin puestos",
          "cargo": "cargo incorrecto", "fechas": "fechas incorrectas", "descripcion": "descripción menos de 90 % igual"}


def rules() -> list[dict]:
    """Cada regla con la variante sin ella y con ella."""
    out = [{"nombre": n, "version": 1, "texto": t, "sin": f"v1-{n}", "con": "v1"} for n, t in V1_RULES.items()]
    out += [{"nombre": n, "version": 2, "texto": t, "sin": "v1", "con": f"v1+{n}"} for n, t in reglas.MEJORAS.items()]
    out += [{"nombre": n, "version": 3, "texto": t, "sin": "v2", "con": f"v2+{n}"} for n, t in reglas.MEJORAS_V3.items()]
    return out


def variants() -> dict[str, dict]:
    plan = {"v1": {}, "v2": dict(V2)}
    plan.update({f"v1-{n}": {n: False} for n in V1_RULES})
    plan.update({f"v1+{n}": {n: True} for n in reglas.MEJORAS})
    plan.update({f"v2+{n}": {**V2, n: True} for n in reglas.MEJORAS_V3})
    return plan


def load(cv_id: str) -> dict:
    with gzip.open(cache_path(cv_id), "rt", encoding="utf-8") as fh:
        return json.load(fh)


def lines_and_kinds(pages: list[dict], overrides: dict) -> tuple[list[dict], list[str | None]]:
    """Las líneas del CV y el tipo de encabezado de cada una (None si no es encabezado), como en extract_pages."""
    configure(overrides)
    lines = reglas.lines_of_pages(pages)
    if not lines:
        return [], []
    body = median(line["tamano"] for line in lines)
    kinds = [reglas.header_type(line, body) for line in lines]
    if reglas.COMPONENTES["subtitulos"]:
        kinds = reglas.drop_subheadings(lines, kinds)
    return lines, kinds


def matched_job(pages: list[dict], overrides: dict, ref_jobs: list[dict], n: int) -> dict | None:
    """El puesto extraído que se empareja con el puesto n de la referencia (como en reglas_kaggle.score)."""
    configure(overrides)
    jobs = clean_jobs(reglas.extract_pages(pages)["experiencias"])
    partner = {j: i for i, j, _ in greedy_match(jobs, ref_jobs, job_similarity, JOB_MATCH_THRESHOLD)}
    return jobs[partner[n - 1]] if n - 1 in partner else None


def anchor_index(lines: list[dict], job: dict) -> int | None:
    """La línea con las fechas del puesto de la referencia (o, si no, la de su cargo)."""
    title = normalize_for_match(job["puesto"])
    near_title = lambda k: title and any(fuzz.partial_ratio(title, normalize_for_match(lines[m]["texto"])) >= 90
                                         for m in range(max(0, k - 2), min(len(lines), k + 3)))
    dated = [k for k, line in enumerate(lines) if job["inicio"] and (p := parse_range(line["texto"]))
             and job["inicio"] in p["fechas"]]
    if dated:
        return next((k for k in dated if near_title(k)), dated[0])
    year = job["inicio"][:4]
    dated = [k for k, line in enumerate(lines) if year and year in line["texto"] and near_title(k)]
    if dated:
        return dated[0]
    titled = [k for k, line in enumerate(lines) if title and fuzz.partial_ratio(title, normalize_for_match(line["texto"])) >= 90]
    return titled[0] if titled else None


def fragment(data: dict, rule: dict, plan: dict, n: int) -> dict | None:
    """Las líneas alrededor del puesto, con la línea de fechas (►) y las que cambian de tipo con la regla (✱)."""
    pages, ref = data["paginas"], data["referencia"]["experiencias"]
    lines, kinds = lines_and_kinds(pages, plan[rule["con"]])
    lines_without, kinds_without = lines_and_kinds(pages, plan[rule["sin"]])
    anchor = anchor_index(lines, ref[n - 1])
    if anchor is None:
        return None
    changed, notes = [], {}
    if [l["texto"] for l in lines] == [l["texto"] for l in lines_without]:
        anchors, anchors_without = anchor_flags(lines, plan[rule["con"]]), anchor_flags(lines, plan[rule["sin"]])
        for k in range(len(lines)):
            if kinds[k] != kinds_without[k]:
                notes[k] = (f"es encabezado de **{kinds_without[k] or 'ninguna sección'}** sin la regla y de "
                            f"**{kinds[k] or 'ninguna sección'}** con ella")
            elif anchors[k] != anchors_without[k]:
                notes[k] = ("es el inicio de un puesto (ancla) con la regla y no sin ella" if anchors[k]
                            else "es el inicio de un puesto (ancla) sin la regla y no con ella")
        changed = sorted(notes)
    marks = {anchor: "►"}
    windows = [(max(0, anchor - 3), min(len(lines), anchor + 4))]
    shown = sorted(changed, key=lambda k: abs(k - anchor))[:2]
    for k in shown:
        if k != anchor:
            marks[k] = "✱"
            windows.append((max(0, k - 2), min(len(lines), k + 3)))
    windows.sort()
    merged = [list(windows[0])]
    for start, end in windows[1:]:
        if start <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    text = []
    for w, (start, end) in enumerate(merged):
        if w:
            text.append("   …")
        for k in range(start, end):
            raw = mask(lines[k]["texto"])
            raw = raw if len(raw) <= LINE_CHARS else raw[:LINE_CHARS - 1] + "…"
            text.append(f"{marks.get(k, ' ')}  {raw}")
    raw_text = " ".join(lines[k]["texto"] for start, end in merged for k in range(start, end))
    notes_shown = [(("► " if k == anchor else "✱ ") + f'("{mask(lines[k]["texto"])[:60]}")', notes[k]) for k in shown]
    return {"lineas": text, "largo": sum(len(t) for t in text), "notas": notes_shown,
            "contacto": bool(CONTACT.search(raw_text))}


def anchor_flags(lines: list[dict], overrides: dict) -> list[bool]:
    """Si cada línea sería el inicio de un puesto (ancla) con esa configuración de las reglas."""
    configure(overrides)
    out = []
    for line in lines:
        if reglas.COMPONENTES["anio_corto"]:
            line = reglas.expand_short_years(line)
        out.append(reglas.is_anchor(line))
    return out


def describe(job: dict | None) -> list[str]:
    """[puesto, empresa, ubicación, fechas, descripción] de un puesto extraído, para la tabla."""
    if job is None:
        return ["—", "—", "—", "—", "—"]
    dates = f"{job['inicio'] or '?'} a {'actual' if job.get('actual') else job['fin'] or '?'}"
    desc = mask(" ".join(job["descripcion"].split()))
    desc = desc if len(desc) <= 60 else desc[:59] + "…"
    return [mask(job["puesto"]) or "(vacío)", mask(job.get("empresa", "")) or "(vacía)", job.get("ubicacion", "") or "(vacía)",
            dates, desc or "(vacía)"]


def cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def example(rule: dict, plan: dict, item: tuple[dict, dict], cvs: dict, title: str) -> list[str]:
    before, after = item
    cv = cvs[before["id"]]
    data = load(before["id"])
    ref = data["referencia"]["experiencias"][before["n"] - 1]
    frag = fragment(data, rule, plan, before["n"])
    without = matched_job(data["paginas"], plan[rule["sin"]], data["referencia"]["experiencias"], before["n"])
    with_rule = matched_job(data["paginas"], plan[rule["con"]], data["referencia"]["experiencias"], before["n"])
    ref_job = {"puesto": ref["puesto"], "empresa": "", "ubicacion": "", "inicio": ref["inicio"], "fin": ref["fin"],
               "actual": ref.get("actual"), "descripcion": ref["descripcion"]}
    mark = lambda error: "✓" if error == "correcto" else "✗"
    path = f"CVs/data/data/{cv['categoria']}/{cv['id']}.pdf"
    lines = [f"**{title}:** CV `{cv['id']}` ({cv['categoria']}), `{path}`. Puesto {before['n']} de la referencia: "
             f"\"{ref['puesto'] or '(sin cargo)'}\" ({ref['fechas_texto'] or 'sin fechas'}).", ""]
    if frag:
        lines += ["```text"] + frag["lineas"] + ["```", ""]
        for label, note in frag["notas"]:
            lines += [f"La línea {cell(label)} {note}.", ""]
    lines += ["| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |", "|---|---|---|---|---|---|---|",
              "| Referencia (HTML) | " + " | ".join(cell(v) for v in describe(ref_job)[:1]) + " | | | "
              + cell(describe(ref_job)[3]) + " | " + cell(describe(ref_job)[4]) + " | |",
              "| Sin la regla | " + " | ".join(cell(v) for v in describe(without)) + f" | {mark(before['error'])} "
              f"{ERRORS[before['error']]} |",
              "| Con la regla | " + " | ".join(cell(v) for v in describe(with_rule)) + f" | {mark(after['error'])} "
              f"{ERRORS[after['error']]} |", ""]
    return lines


def pick(items: list[tuple[dict, dict]], rule: dict, plan: dict) -> tuple[dict, dict] | None:
    """Entre unos candidatos al azar, el de fragmento más corto (y con cargo y fechas en la referencia)."""
    usable = [it for it in items if it[0]["puesto_ref"].strip() and it[0]["fechas_ref"].strip()] or items
    random.Random(config.KAGGLE_SEED).shuffle(usable)
    best, best_len = None, None
    for item in usable[:CANDIDATES]:
        data = load(item[0]["id"])
        frag = fragment(data, rule, plan, item[0]["n"])
        ref = data["referencia"]["experiencias"][item[0]["n"] - 1]
        if not frag or frag["contacto"] or CONTACT.search(ref["descripcion"][:200]):
            continue  # sin datos de contacto en el fragmento ni en la descripción que se muestra
        if best_len is None or frag["largo"] < best_len:
            best, best_len = item, frag["largo"]
    return best


def fake_jobs_example(rule: dict, plan: dict, results: dict, cvs: dict) -> list[str]:
    """Para una regla que no cambia puestos correctos: un CV donde quita (o agrega) puestos que no están en la referencia."""
    before_rows = {r["id"]: r for r in results[rule["sin"]][0]}
    changes = []
    for row in results[rule["con"]][0]:
        old = before_rows[row["id"]]
        extra_before = old["puestos_pred"] - old["puestos_emparejados"]
        extra_after = row["puestos_pred"] - row["puestos_emparejados"]
        if extra_before != extra_after:
            changes.append((row["id"], extra_before, extra_after))
    if not changes:
        return []
    removed = sum(b - a for _, b, a in changes)
    random.Random(config.KAGGLE_SEED).shuffle(changes)
    best = None
    for cv_id, extra_before, extra_after in changes[:CANDIDATES]:
        data = load(cv_id)
        configure(plan[rule["sin"]])
        jobs = clean_jobs(reglas.extract_pages(data["paginas"])["experiencias"])
        ref = data["referencia"]["experiencias"]
        matched = {i for i, _, _ in greedy_match(jobs, ref, job_similarity, JOB_MATCH_THRESHOLD)}
        fakes = [job for i, job in enumerate(jobs) if i not in matched]
        if not fakes:
            continue
        lines, _ = lines_and_kinds(data["paginas"], plan[rule["sin"]])
        date = fakes[0]["fechas_texto"]
        k = next((k for k, line in enumerate(lines) if date and date in line["texto"]), None)
        if k is None:
            continue
        window = [mask(lines[m]["texto"]) for m in range(max(0, k - 2), min(len(lines), k + 4))]
        if any(CONTACT.search(lines[m]["texto"]) for m in range(max(0, k - 2), min(len(lines), k + 4))):
            continue
        size = sum(len(t) for t in window)
        if best is None or size < best[0]:
            best = (size, cv_id, fakes, k, lines, extra_before, extra_after)
    if best is None:
        return []
    _, cv_id, fakes, k, lines, extra_before, extra_after = best
    cv = cvs[cv_id]
    text = []
    for m in range(max(0, k - 2), min(len(lines), k + 4)):
        raw = mask(lines[m]["texto"])
        text.append(f"{'✱' if m == k else ' '}  {raw if len(raw) <= LINE_CHARS else raw[:LINE_CHARS - 1] + '…'}")
    fake = fakes[0]
    return [f"La regla no cambia puestos correctos, pero en {len(changes)} CVs cambia los puestos que no están en la referencia "
            f"(en total, {removed} puestos inventados menos).", "",
            f"**Dónde se necesita:** CV `{cv_id}` ({cv['categoria']}), `CVs/data/data/{cv['categoria']}/{cv_id}.pdf`.", "",
            "```text"] + text + ["```", "",
            f"Sin la regla, la línea ✱ abre un puesto que no existe: cargo \"{cell(mask(fake['puesto'])) or '(vacío)'}\", "
            f"fechas \"{cell(fake['fechas_texto'])}\". El CV queda con {extra_before} puesto(s) de más; con la regla, con "
            f"{extra_after}.", ""]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--procesos", type=int, default=DEFAULT_PROCESSES)
    args = parser.parse_args()
    all_cvs = kaggle_cvs()
    prepare_cache(all_cvs, args.procesos)
    dev = [cv for cv in all_cvs if cv["particion"] == "desarrollo"]
    cvs = {cv["id"]: cv for cv in dev}
    plan = variants()
    results = run_variants(dev, plan, args.procesos)
    real = {}
    real_path = config.EVAL_DIR / "reglas_kaggle" / "mejoras_v3.json"
    if real_path.exists():
        real = {r["mejora"]: r for r in json.loads(real_path.read_text(encoding="utf-8"))["filas"]}

    doc = ["# Ejemplos de las reglas en CVs de Kaggle", "",
           "Para cada regla, un CV donde se necesita y, si la regla empeora algún puesto, un CV donde falla. Cada ejemplo "
           "muestra:", "",
           "- el **fragmento exacto del PDF**, con las líneas tal como las lee pdfplumber (con sus defectos de "
           "codificación, como `ï¼` o `Â`); la línea con las fechas del puesto va marcada con ► y la línea que la regla "
           "cambia de tipo, con ✱;",
           "- lo que marca el **HTML de referencia** para ese puesto, y lo que extraen las reglas **sin la regla** y **con "
           "ella**.", "",
           "Algunos CVs de Kaggle traen correos, teléfonos o nombres de contactos. Los fragmentos que los tienen no se usan "
           "como ejemplo, y si quedara alguno se cambia por `[dato de contacto]`.", "",
           "Todo sale de la partición de desarrollo de Kaggle (1,223 CVs públicos), la misma donde se midió cada regla. "
           "Los CVs reales de Necodex no aparecen aquí. Kaggle anonimiza las empresas y los lugares (\"Company Name\", "
           "\"City , State\"), así que la empresa y el lugar no se comparan con la referencia.", "",
           "Cómo se compara cada regla:",
           "- **Versión 1:** sus tres componentes que más aportan, apagados contra encendidos.",
           "- **Versión 2:** la versión 1 contra la versión 1 más la regla.",
           "- **Versión 3:** la versión 2 contra la versión 2 más la regla.", "",
           "Qué hace cada regla y cómo funciona: `COMO_FUNCIONAN_LAS_REGLAS.md`. Sus números completos: "
           "`EXPERIMENTO_REGLAS.md` §3 a §5. Este documento se genera con `uv run python -m extraccion.reglas_ejemplos`.", ""]
    titles = {1: "## Versión 1: los componentes que más aportan", 2: "## Versión 2: correcciones del análisis de errores en Kaggle",
              3: "## Versión 3: reglas para diseños de CVs reales"}
    current = None
    for rule in rules():
        if rule["version"] != current:
            current = rule["version"]
            doc += [titles[current], ""]
        base_jobs = {(j["id"], j["n"]): j for j in results[rule["sin"]][1]}
        pairs = [(base_jobs[(j["id"], j["n"])], j) for j in results[rule["con"]][1]]
        gained = [(b, a) for b, a in pairs if b["error"] != "correcto" and a["error"] == "correcto"]
        lost = [(b, a) for b, a in pairs if b["error"] == "correcto" and a["error"] != "correcto"]
        doc += [f"### `{rule['nombre']}`: {rule['texto']}", ""]
        counts = f"En Kaggle desarrollo, la regla arregla {len(gained)} puestos y empeora {len(lost)}."
        if rule["nombre"] in real:
            counts += (f" En los CVs reales (mitad de diseño, solo conteos), quitarla de la versión 3 pierde "
                       f"{real[rule['nombre']]['reales_aporte']} puestos completamente correctos.")
        doc += [counts, ""]
        if not gained and not lost:
            fake = fake_jobs_example(rule, plan, results, cvs)
            if fake:
                doc += fake
            else:
                doc += [f"En Kaggle no cambia ningún puesto: su plantilla no tiene este diseño. La regla salió de los CVs "
                        f"reales, que no se pueden mostrar; hay un ejemplo inventado en `COMO_FUNCIONAN_LAS_REGLAS.md` "
                        f"({GUIDE.get(rule['nombre'], '§6')}).", ""]
            continue
        need = pick(gained, rule, plan)
        if need:
            doc += example(rule, plan, need, cvs, "Dónde se necesita")
        fail = pick(lost, rule, plan)
        if fail:
            before, after = fail
            doc += example(rule, plan, (before, after), cvs, "Dónde falla la regla")
        print(f"{rule['nombre']}: arregla {len(gained)}, empeora {len(lost)}")
    OUT.write_text("\n".join(doc) + "\n", encoding="utf-8")
    print(f"Escrito {OUT.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()
