"""Reglas aprendidas: un CRF lineal que etiqueta cada palabra de la experiencia laboral (experimento 21).

Las reglas escritas a mano (extraccion/reglas.py) deciden con umbrales y léxicos dónde está el cargo, la empresa, el lugar
y las fechas de cada puesto. Aquí esas decisiones se aprenden de ejemplos:

1. Etiquetas sin trabajo manual. Los PDFs de Kaggle salieron de un HTML que marca cada campo (span.jobtitle,
   span.companyname, span.joblocation, span.jobdates, span.jobline, div.sectiontitle). Las palabras del PDF (en el orden
   de lectura de las reglas) se alinean con las del HTML (difflib), y cada palabra toma la etiqueta de su pareja: PUESTO,
   EMPRESA, LUGAR, FECHAS, DESC (descripción), SECCION (encabezado) u O (lo demás). La primera palabra de cada puesto
   (un div.paragraph del HTML) lleva su campo con el sufijo _INI ("PUESTO_INI"), para que el CRF aprenda dónde empieza.
   Una segunda pasada alinea los bloques que el PDF lee en otro orden que el HTML (align_moved): una barra lateral o
   el final de un cargo largo que baja al renglón de abajo. Así también se etiquetan los diseños generados de
   extraccion/crf_disenos.py.
2. Rasgos que no dependen del idioma. Solo hay etiquetas en inglés, y el modelo debe leer CVs en español. Por eso los
   rasgos son de diseño (tamaño, negritas, sangría, viñeta, espacio arriba, posición en la línea, huecos) y de léxicos
   bilingües ya existentes (gramática de fechas de dates.py, léxico de cargos y de encabezados de reglas.py, pistas de
   empresa). La palabra misma solo entra con words=True (variante seccion_palabras), como comparación.
   Kaggle siempre dice "Company Name" y "City , State": las pistas de empresa no incluyen "company" ni "name", para que el
   modelo no aprenda el marcador de Kaggle.
3. Un CRF lineal (python-crfsuite) etiqueta la secuencia de palabras: cada etiqueta depende de los rasgos de la palabra y
   de la etiqueta anterior.
4. Los puestos se arman de las etiquetas: un puesto empieza en una etiqueta _INI, o (por si falta) cuando aparece un
   campo del encabezado después de una descripción o vuelven a aparecer fechas (jobs_from_labels). Las fechas se
   normalizan con la misma gramática que las reglas (reglas.dates_of).

Dos alcances (ALCANCES):
- seccion: el CRF etiqueta solo las líneas de las secciones de experiencia que detectan las reglas (versión 3), así que
  reemplaza solo la extracción de los puestos;
- documento: etiqueta todas las líneas del CV, así que también decide qué es experiencia (sin el léxico de encabezados
  como regla, solo como rasgo).

La evaluación está en extraccion/crf_eval.py.
"""
import difflib
import re
import unicodedata
from collections import Counter
from statistics import median

from bs4 import BeautifulSoup, Comment

from extraccion import reglas
from extraccion.dates import _DATE_IN_RANGE, _PRESENT_IN_RANGE, MONTHS, PRESENT, parse_range

BASE_VERSION = "reglas_v3"  # las líneas, columnas y secciones salen de las reglas de la versión 3
HEADER_FIELDS = ("PUESTO", "EMPRESA", "LUGAR", "FECHAS")
START = "_INI"  # la primera palabra de un puesto lleva su campo con este sufijo ("PUESTO_INI"): marca dónde empieza
LABELS = (*HEADER_FIELDS, *(f + START for f in HEADER_FIELDS), "DESC", "SECCION", "O")
CODES = {"PUESTO": "P", "EMPRESA": "E", "LUGAR": "L", "FECHAS": "F", "DESC": "D", "SECCION": "S", "O": "O",
         "PUESTO_INI": "p", "EMPRESA_INI": "e", "LUGAR_INI": "l", "FECHAS_INI": "f"}
FROM_CODE = {code: label for label, code in CODES.items()}


def field(label: str) -> str:
    """"PUESTO_INI" -> "PUESTO"."""
    return label.removesuffix(START)
ALCANCES = ("seccion", "documento")
# Clase del HTML de LiveCareer -> etiqueta (la primera clase que tenga el elemento o uno de sus padres).
HTML_CLASSES = {"jobtitle": "PUESTO", "companyname": "EMPRESA", "joblocation": "LUGAR", "jobcity": "LUGAR",
                "jobstate": "LUGAR", "jobdates": "FECHAS", "jobline": "DESC", "sectiontitle": "SECCION"}

# Pistas de empresa en los dos idiomas, sin "company" ni "name" (el marcador de Kaggle).
COMPANY_WORDS = {"sa", "cv", "rl", "inc", "llc", "ltd", "corp", "corporation", "compania", "group", "grupo", "universidad",
                 "university", "hospital", "instituto", "institute", "college", "bank", "banco", "services", "servicios",
                 "solutions", "soluciones", "consulting", "consultores", "technologies", "tecnologias", "industries",
                 "industrias", "ayuntamiento", "gobierno", "secretaria", "freelance", "independiente", "constructora",
                 "comercializadora", "agencia", "agency", "school", "escuela", "colegio", "clinic", "clinica", "store",
                 "tienda", "restaurant", "restaurante", "hotel", "studio", "estudio", "labs", "systems", "sistemas"}
TITLE_LEXICON = reglas.TITLE_WORDS | reglas.TITLE_WORDS_KAGGLE | reglas.TITLE_WORDS_ES
CONNECTORS = {"to", "a", "al", "hasta", "until", "through", "-", "–", "—"}
PRESENT_WORDS = {w for phrase in PRESENT for w in phrase.split()} | {"actualmente", "currently"}
CELL_GAP = reglas.CELL_GAP


def norm(token: str) -> str:
    """Una palabra para alinear: minúsculas, sin acentos y solo letras y dígitos ("Benefits.Â" -> "benefits")."""
    token = token.replace("Â", "").replace(" ", " ")
    token = unicodedata.normalize("NFKD", token.lower())
    return re.sub(r"[^a-z0-9]", "", "".join(ch for ch in token if not unicodedata.combining(ch)))


# ---------------------------------------------------------------------------------------------------------------------
# 1. Líneas y etiquetas
# ---------------------------------------------------------------------------------------------------------------------

def document(pages: list[dict]) -> dict:
    """Las líneas del CV (reglas, versión 3), sus secciones y qué líneas son de experiencia.

    Devuelve {"lineas": [...], "secciones": [...], "experiencia": [[índices de línea], ...] (uno por sección)}.
    """
    reglas.use_version(BASE_VERSION)
    lines, sections, blocks = reglas.parse_sections(pages)
    index = {id(line): n for n, line in enumerate(lines)}
    experience = [[index[id(line)] for line in blocks[k]] for k, section in enumerate(sections)
                  if section["tipo"] == "experiencia" and blocks.get(k)]
    return {"lineas": lines, "secciones": sections, "experiencia": experience}


def tokens_of(lines: list[dict]) -> list[tuple[int, int]]:
    """(línea, palabra) de cada palabra del documento, en orden de lectura."""
    return [(n, k) for n, line in enumerate(lines) for k in range(len(line["palabras"]))]


def html_tokens(html: str) -> list[tuple[str, str, int]]:
    """(palabra, etiqueta, párrafo) de cada palabra visible del HTML de Kaggle, en orden.

    El párrafo (div.paragraph) es un puesto en las secciones de experiencia: sirve para marcar dónde empieza cada uno.
    """
    soup = BeautifulSoup(html, "html.parser")
    paragraphs = {id(div): n for n, div in enumerate(soup.select("div.paragraph"))}
    out = []
    for node in soup.find_all(string=True):
        if isinstance(node, Comment) or node.parent.name in ("script", "style", "head", "title"):
            continue
        label, paragraph = "O", -1
        for parent in node.parents:
            classes = parent.get("class") if hasattr(parent, "get") else None
            hit = next((HTML_CLASSES[c] for c in classes or [] if c in HTML_CLASSES), None)
            if hit and label == "O":
                label = hit
            if id(parent) in paragraphs:
                paragraph = paragraphs[id(parent)]
                break
        out += [(word, label, paragraph) for word in str(node).split()]
    return out


def align_labels(lines: list[dict], html: str) -> tuple[list[str], dict]:
    """La etiqueta de cada palabra del PDF, alineando con el HTML. Devuelve (etiquetas, estadísticas de la alineación).

    Las palabras iguales (normalizadas) toman la etiqueta de su pareja; en un tramo reemplazado del mismo largo, palabra
    por palabra; si todo el tramo del HTML tiene una sola etiqueta, esa. Las demás (signos, basura de codificación) toman
    la etiqueta de sus vecinas si las dos tienen la misma, y si no, O.
    """
    reference = [(norm(word), label, paragraph) for word, label, paragraph in html_tokens(html)]
    reference = [item for item in reference if item[0]]
    pdf = [norm(w["text"]) for line in lines for w in line["palabras"]]
    keep = [n for n, word in enumerate(pdf) if word]
    labels: list[str | None] = [None] * len(pdf)
    paragraph_of: dict[int, int] = {}
    matcher = difflib.SequenceMatcher(None, [w for w, _, _ in reference], [pdf[n] for n in keep], autojunk=False)
    matched = 0
    used = set()  # palabras del HTML que ya tienen pareja
    for op, a0, a1, b0, b1 in matcher.get_opcodes():
        if op == "equal" or (op == "replace" and a1 - a0 == b1 - b0):
            for a, b in zip(range(a0, a1), range(b0, b1)):
                labels[keep[b]] = reference[a][1]
                paragraph_of[keep[b]] = reference[a][2]
            used.update(range(a0, a1))
            matched += (b1 - b0) * (op == "equal")
        elif op == "replace":
            span = {reference[a][1] for a in range(a0, a1)}
            if len(span) == 1:
                only = next(iter(span))
                for b in range(b0, b1):
                    labels[keep[b]] = only
                used.update(range(a0, a1))
    matched += align_moved(reference, pdf, keep, labels, paragraph_of, used)
    filled = fill(labels)
    # "Jan 2015 to Current": en algunas plantillas el conector va fuera de los span de fechas (y la coma, fuera de los
    # del lugar). Una palabra O entre dos palabras de un mismo campo del encabezado, en la misma línea, es de ese campo.
    t = 0
    for line in lines:
        k = len(line["palabras"])
        for u in range(t + 1, t + k - 1):
            if filled[u] == "O" and filled[u - 1] == filled[u + 1] and filled[u - 1] in HEADER_FIELDS:
                filled[u] = filled[u - 1]
        t += k
    # Inicio de cada puesto: la primera palabra de un campo del encabezado de un párrafo (puesto) del HTML distinto del
    # de la palabra de encabezado anterior.
    last = None
    for n, label in enumerate(filled):
        if label in HEADER_FIELDS and n in paragraph_of:
            if paragraph_of[n] != last:
                filled[n] = label + START
            last = paragraph_of[n]
    stats = {"palabras": len(pdf), "con_letras": len(keep), "alineadas": matched,
             "puestos": sum(label.endswith(START) for label in filled)}
    return filled, stats


def align_moved(reference: list[tuple], pdf: list[str], keep: list[int], labels: list, paragraph_of: dict,
                used: set) -> int:
    """Segunda pasada: alinea entre sí las palabras que quedaron sin pareja. Devuelve cuántas alineó.

    La primera pasada sigue el orden del HTML. Cuando el PDF se lee en otro orden, un bloque entero queda sin pareja: una
    barra lateral que se lee después de la columna principal, o el final de un cargo largo que baja al renglón de abajo
    mientras las fechas se quedan a su derecha ("Emergency Team Supervisor" después de "July 2002 to Current"). Sin esta
    pasada, fill les pondría la etiqueta de sus vecinas (DESC a toda la barra lateral) u O.
    Se aceptan tramos iguales de dos palabras o más, o de una si esa palabra sale una sola vez en cada lado. Se repite
    (hasta MOVED_PASSES veces) porque los tramos de una pasada no se cruzan: un cargo que quedó antes de la barra lateral
    en el HTML y después en el PDF se alinea en la siguiente.
    """
    total = 0
    for _ in range(MOVED_PASSES):
        found = align_moved_pass(reference, pdf, keep, labels, paragraph_of, used)
        total += found
        if not found:
            break
    return total


MOVED_PASSES = 4


def align_moved_pass(reference: list[tuple], pdf: list[str], keep: list[int], labels: list, paragraph_of: dict,
                     used: set) -> int:
    left_ref = [a for a in range(len(reference)) if a not in used]
    left_pdf = [b for b in range(len(keep)) if labels[keep[b]] is None]
    ref_words = [reference[a][0] for a in left_ref]
    pdf_words = [pdf[keep[b]] for b in left_pdf]
    ref_count, pdf_count = Counter(ref_words), Counter(pdf_words)
    matcher = difflib.SequenceMatcher(None, ref_words, pdf_words, autojunk=False)
    matched = 0
    for block in matcher.get_matching_blocks():
        if block.size >= 2 or (block.size == 1 and ref_count[ref_words[block.a]] == 1 == pdf_count[pdf_words[block.b]]):
            for i in range(block.size):
                a, b = left_ref[block.a + i], keep[left_pdf[block.b + i]]
                labels[b] = reference[a][1]
                paragraph_of[b] = reference[a][2]
                used.add(a)
            matched += block.size
    return matched


def fill(labels: list[str | None]) -> list[str]:
    """Las palabras sin etiqueta toman la de sus vecinas si coinciden; si no, O."""
    out = list(labels)
    known = [n for n, label in enumerate(labels) if label is not None]
    for n, label in enumerate(labels):
        if label is not None:
            continue
        before = max((k for k in known if k < n), default=None)
        after = min((k for k in known if k > n), default=None)
        out[n] = labels[before] if before is not None and after is not None and labels[before] == labels[after] else "O"
    return out


# ---------------------------------------------------------------------------------------------------------------------
# 2. Rasgos
# ---------------------------------------------------------------------------------------------------------------------

def bucket(value: float, edges: tuple, names: tuple) -> str:
    for edge, name in zip(edges, names):
        if value < edge:
            return name
    return names[-1]


def shape(token: str) -> str:
    """"Manager" -> "Xx", "09/2016" -> "d/d", "CEO" -> "X": la forma de la palabra con las repeticiones juntas."""
    chars = ["X" if c.isupper() else "x" if c.islower() else "d" if c.isdigit() else c for c in token]
    return re.sub(r"(.)\1+", r"\1", "".join(chars))[:6]


def spans(pattern: re.Pattern, text: str) -> list[tuple[int, int]]:
    return [m.span() for m in pattern.finditer(text)]


def word_offsets(line: dict) -> list[tuple[int, int]]:
    """Dónde empieza y termina cada palabra dentro de line["texto"] (las palabras van unidas con un espacio)."""
    out, start = [], 0
    for word in line["palabras"]:
        out.append((start, start + len(word["text"])))
        start += len(word["text"]) + 1
    return out


def line_info(line: dict, body: float) -> dict:
    """Lo que se calcula una vez por línea: sus rasgos y dónde están sus fechas y su lugar."""
    text = line["texto"]
    lowered = text.lower()
    dates = spans(_DATE_IN_RANGE, lowered) + spans(_PRESENT_IN_RANGE, lowered)
    places = spans(reglas.PLACE, text)
    parsed = parse_range(text)
    words = text.split()
    stripped = reglas.BULLET_PRIVATE.sub("", text).strip()
    feats = [
        "tam=" + bucket(line["tamano"] / body if body else 1, (0.92, 1.08, 1.3), ("chico", "igual", "grande", "muy_grande")),
        "neg=" + str(bool(line["negritas"])),
        "npal=" + bucket(len(words), (2, 4, 7, 11, 17), ("1", "2-3", "4-6", "7-10", "11-16", "17+")),
        "fecha=" + (parsed["rol"] if parsed else "no"),
        "enc=" + (reglas.header_type(line, body) or "no"),
    ]
    if reglas.BULLET_PRIVATE.match(text) and stripped:
        feats.append("vineta")
    if text.rstrip().endswith("."):
        feats.append("punto_final")
    if stripped.isupper() and re.search(r"[A-Z]", stripped):
        feats.append("mayusculas")
    if parsed and reglas.only_dates(text):
        feats.append("solo_fechas")
    if reglas.title_words(text):
        feats.append("cargo_en_linea")
    if any(reglas.plain(w) in COMPANY_WORDS for w in words):
        feats.append("empresa_en_linea")
    if places:
        feats.append("lugar_en_linea")
    if line.get("barra"):
        feats.append("barra")
    return {"rasgos": feats, "fechas": dates, "lugares": places, "x0": line["palabras"][0]["x0"], "top": line["top"],
            "inicio_minuscula": stripped[:1].islower(), "fecha": parsed["rol"] if parsed else "no",
            "vineta": "vineta" in feats}


def token_features(word: dict, k: int, line: dict, info: dict, offsets: list[tuple[int, int]], width: float,
                   words: bool) -> list[str]:
    text = word["text"]
    plain = reglas.plain(text)
    start, end = offsets[k]
    feats = ["forma=" + shape(text), "largo=" + bucket(len(text), (2, 4, 8), ("1", "2-3", "4-7", "8+")),
             "pos=" + (str(k) if k < 3 else "3+"), "x=" + bucket(word["x0"] / width if width else 0, (0.33, 0.66), ("izq", "centro", "der"))]
    if k == len(line["palabras"]) - 1:
        feats.append("ultima")
    if text.isupper() and len(text) > 1:
        feats.append("mayus")
    elif text[:1].isupper():
        feats.append("capital")
    if any(c.isdigit() for c in text):
        feats.append("digito")
    if not re.search(r"\w", text):
        feats.append("signo")
    in_date = any(s < end and start < e for s, e in info["fechas"])
    if in_date:
        feats.append("en_fecha")
    if info["fechas"]:
        first, last = min(s for s, _ in info["fechas"]), max(e for _, e in info["fechas"])
        feats.append("rel_fecha=" + ("en" if in_date or first <= start < last else "antes" if end <= first else "despues"))
    else:
        feats.append("rel_fecha=sin")
    if plain in MONTHS:
        feats.append("mes")
    if plain in PRESENT_WORDS:
        feats.append("vigente")
    if plain in CONNECTORS or text in CONNECTORS:
        feats.append("conector")
    if plain in TITLE_LEXICON:
        feats.append("lex_cargo")
    if plain in COMPANY_WORDS:
        feats.append("lex_empresa")
    if any(s < end and start < e for s, e in info["lugares"]):
        feats.append("en_lugar")
    if k > 0 and word["x0"] - line["palabras"][k - 1]["x1"] > CELL_GAP:
        feats.append("hueco_antes")
    if words:
        feats += ["w=" + plain, "suf=" + plain[-3:]]
    return feats


CONTEXT = ("forma=", "en_fecha", "lex_cargo", "capital", "mayus", "conector", "en_lugar", "signo", "lex_empresa")


def sequence_features(lines: list[dict], indices: list[int], body: float, gap: float, width: float,
                      words: bool = False) -> list[list[str]]:
    """Los rasgos de cada palabra de las líneas indices (una secuencia del CRF)."""
    infos = {n: line_info(lines[n], body) for n in indices}
    margin = min(infos[n]["x0"] for n in indices)
    per_token, line_of = [], []
    for pos, n in enumerate(indices):
        line, info = lines[n], infos[n]
        prev = infos[indices[pos - 1]] if pos > 0 else None
        nxt = infos[indices[pos + 1]] if pos + 1 < len(indices) else None
        indent = info["x0"] - margin
        line_feats = [f"L:{f}" for f in info["rasgos"]]
        line_feats.append("L:sang=" + bucket(indent, (3, 15, 40), ("0", "1", "2", "3")))
        for name, other in (("ant", prev), ("sig", nxt)):
            if other is None:
                line_feats.append(f"L:{name}=ninguna")
                continue
            diff = info["x0"] - other["x0"]
            line_feats.append(f"L:sang_{name}=" + ("mas" if diff > 3 else "menos" if diff < -3 else "igual"))
            space = (info["top"] - other["top"]) if name == "ant" else (other["top"] - info["top"])
            line_feats.append(f"L:esp_{name}=" + ("salto" if space <= 0 else
                                                  bucket(space / gap, (1.25, 1.8), ("normal", "medio", "grande"))))
            line_feats.append(f"L:{name}_fecha={other['fecha']}")
            if other["vineta"]:
                line_feats.append(f"L:{name}_vineta")
        if nxt is not None and nxt["inicio_minuscula"]:
            line_feats.append("L:sig_minuscula")
        offsets = word_offsets(line)
        for k, word in enumerate(line["palabras"]):
            per_token.append(token_features(word, k, line, info, offsets, width, words) + line_feats)
            line_of.append(n)
    out = []
    for t, feats in enumerate(per_token):
        item = list(feats)
        for offset, name in ((-1, "p1"), (1, "s1"), (-2, "p2"), (2, "s2")):
            u = t + offset
            if not 0 <= u < len(per_token):
                item.append(f"{name}:fuera")
                continue
            if line_of[u] != line_of[t]:
                item.append(f"{name}:otra_linea")
            item += [f"{name}:{f}" for f in per_token[u] if f.startswith(CONTEXT) and not f.startswith("L:")]
        out.append(item)
    return out


def doc_stats(lines: list[dict]) -> tuple[float, float, float]:
    """(cuerpo de letra, espacio normal entre renglones, ancho de la página) del CV."""
    body = median(line["tamano"] for line in lines)
    gaps = [b["top"] - a["top"] for a, b in zip(lines, lines[1:]) if 0 < b["top"] - a["top"] < 60]
    width = max(w["x1"] for line in lines for w in line["palabras"])
    return body, (median(gaps) if gaps else 12.0), width


def sequences(doc: dict, alcance: str) -> list[list[int]]:
    """Las secuencias del CRF (índices de línea): una por sección de experiencia, o el documento completo."""
    if alcance == "seccion":
        return doc["experiencia"]
    return [list(range(len(doc["lineas"])))] if doc["lineas"] else []


def featurize(doc: dict, alcance: str, words: bool = False) -> list[tuple[list[int], list[list[str]]]]:
    """[(líneas de la secuencia, rasgos de cada palabra)] de un documento."""
    if not doc["lineas"]:
        return []
    body, gap, width = doc_stats(doc["lineas"])
    return [(indices, sequence_features(doc["lineas"], indices, body, gap, width, words))
            for indices in sequences(doc, alcance)]


def sequence_labels(doc: dict, labels: list[str], indices: list[int]) -> list[str]:
    """Las etiquetas (del documento completo) de las palabras de una secuencia."""
    starts, total = [], 0
    for line in doc["lineas"]:
        starts.append(total)
        total += len(line["palabras"])
    return [labels[starts[n] + k] for n in indices for k in range(len(doc["lineas"][n]["palabras"]))]


# ---------------------------------------------------------------------------------------------------------------------
# 3. De etiquetas a puestos
# ---------------------------------------------------------------------------------------------------------------------

def jobs_from_labels(lines: list[dict], indices: list[int], tags: list[str]) -> list[dict]:
    """Los puestos de una secuencia etiquetada.

    Un puesto empieza en una etiqueta de inicio (PUESTO_INI, FECHAS_INI...), que el CRF aprende de los párrafos del HTML.
    Por si el CRF no la pone, también empieza uno cuando aparece un campo del encabezado después de la descripción del
    puesto anterior, o cuando vuelven a aparecer fechas en otro tramo. Si un puesto tiene dos tramos de cargo, el cargo es
    el que tiene más palabras del léxico de cargos y el otro pasa a empresa si no hay empresa.
    """
    def new_job():
        return {"tramos": [], "desc": []}

    jobs, current, previous = [], None, None
    last_line: dict[int, int] = {}  # id del tramo -> última línea donde tuvo una palabra
    t = 0
    for n in indices:
        for k, word in enumerate(lines[n]["palabras"]):
            tag = tags[t]
            t += 1
            name = field(tag)
            if name in HEADER_FIELDS:
                new_run = name != previous
                has_dates = current is not None and any(f == "FECHAS" for f, _ in current["tramos"])
                if (current is None or tag.endswith(START) or current["desc"]
                        or (new_run and name == "FECHAS" and has_dates)):
                    current = new_job()
                    jobs.append(current)
                    new_run = True
                if new_run and k == 0 and name in ("PUESTO", "EMPRESA"):
                    # Un cargo (o una empresa) largo que sigue al principio del renglón de abajo, con las fechas en
                    # medio ("Behavioral Healthcare Help Line  July 2002 to Current" / "Emergency Team Supervisor"):
                    # es el mismo tramo.
                    same = [run for run in current["tramos"] if run[0] == name]
                    if same and last_line.get(id(same[-1])) == n - 1:
                        current["tramos"].remove(same[-1])
                        current["tramos"].append(same[-1])
                        new_run = False
                if new_run:
                    current["tramos"].append((name, []))
                current["tramos"][-1][1].append(word["text"])
                last_line[id(current["tramos"][-1])] = n
            elif name == "DESC":
                if current is None:
                    current = new_job()
                    jobs.append(current)
                current["desc"].append((n, word["text"]))
            previous = name
    out = []
    for job in jobs:
        runs = {f: [" ".join(ws).strip(" ,|-–—") for name, ws in job["tramos"] if name == f] for f in HEADER_FIELDS}
        if not runs["PUESTO"] and not runs["FECHAS"]:
            continue
        title = max(runs["PUESTO"], key=reglas.title_score) if runs["PUESTO"] else ""
        leftover = [text for text in runs["PUESTO"] if text is not title]
        company = runs["EMPRESA"][0] if runs["EMPRESA"] else (leftover[0] if leftover else "")
        date_text = runs["FECHAS"][0] if runs["FECHAS"] else ""
        begin, finish, current_job = reglas.dates_of(date_text)
        desc_lines: dict[int, list[str]] = {}
        for n, text in job["desc"]:
            desc_lines.setdefault(n, []).append(text)
        description = "\n".join(reglas.BULLET_PRIVATE.sub("", " ".join(ws)).strip() for ws in desc_lines.values())
        out.append({"puesto": title, "empresa": company, "ubicacion": runs["LUGAR"][0] if runs["LUGAR"] else "",
                    "fechas_texto": date_text, "inicio": begin, "fin": "" if current_job else finish,
                    "actual": current_job, "descripcion": description.strip()})
    return out


def tag_document(tagger, doc: dict, alcance: str, words: bool = False) -> tuple[dict, list[tuple[list[int], list[str]]]]:
    """(salida en el formato de los demás brazos, [(líneas de la secuencia, etiquetas predichas)]).

    Las secciones son las de las reglas; los puestos, los del CRF.
    """
    if not doc["lineas"]:
        return {"idioma": "es", "secciones": [], "experiencias": []}, []
    jobs, tagged = [], []
    for indices, xseq in featurize(doc, alcance, words):
        tags = tagger.tag(xseq)
        tagged.append((indices, tags))
        jobs += jobs_from_labels(doc["lineas"], indices, tags)
    sections = doc["secciones"]
    if alcance == "documento" and jobs and not any(s["tipo"] == "experiencia" for s in sections):
        sections = sections + [{"tipo": "experiencia", "encabezado": ""}]
    return {"idioma": reglas.language_of(doc["lineas"]), "secciones": sections, "experiencias": jobs}, tagged


def extract_with(tagger, doc: dict, alcance: str, words: bool = False) -> dict:
    """La salida en el formato de los demás brazos (secciones de las reglas y puestos del CRF)."""
    return tag_document(tagger, doc, alcance, words)[0]


def label_counts(labels: list[str]) -> Counter:
    return Counter(labels)


def encode(labels: list[str]) -> str:
    return "".join(CODES[label] for label in labels)


def decode(codes: str) -> list[str]:
    return [FROM_CODE[code] for code in codes]
