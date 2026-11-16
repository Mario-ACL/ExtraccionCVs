"""Ruta 3, técnicas tradicionales: extracción de secciones y experiencia solo con reglas, sin LLM.

Es la línea base clásica de PLN para comparar contra la ruta local (Qwen3.5-9B) y la de API (Claude Haiku 5.5).
Procesa la capa de texto del PDF, así que no lee escaneos ni fotos (no tiene OCR): esos archivos salen vacíos
y cuentan como errores.

Pasos:
1. Texto con posición: palabras de pdfplumber con tamaño de letra y negritas, agrupadas en líneas.
2. Columnas: si una franja vertical queda libre de palabras en casi todas las líneas, la página se lee columna
   por columna, para no mezclar una barra lateral con el cuerpo.
3. Secciones: una línea corta es encabezado si coincide con el léxico bilingüe de encabezados (exacta o con
   similitud difusa >= HEADER_MATCH) o si lo empieza; el bloque inicial es el de contacto.
4. Experiencia: dentro de las secciones de experiencia, cada línea con un rango de fechas es el ancla de un
   puesto (gramática de fechas de dates.parse_range). El puesto, la empresa y la ubicación salen de la misma
   línea sin las fechas y de las líneas vecinas, con un léxico de cargos, sufijos de empresas y separadores
   ("Empresa - Ciudad, Estado"). La descripción son las líneas siguientes hasta el próximo puesto o sección.

Cada idea del método es un componente que se puede apagar (COMPONENTES), para medir cuánto aporta
(extraccion.reglas_ablacion). Las palabras se pueden leer una vez (read_pages) y reusar (extract_pages): leerlas con
pdfplumber es casi todo el tiempo de la ruta.

Las respuestas se guardan en salidas/respuestas/reglas/ con el formato de los demás brazos (solo secciones y
experiencia), así que se puntúan con extraccion.score y extraccion.kaggle_report. La evaluación en los 2,484 CVs
de Kaggle está en extraccion.reglas_kaggle.

Uso: uv run python -m extraccion.reglas [--fuente necodex|kaggle_prueba|todas] [--solo CV_ID ...]
"""
import argparse
import json
import re
import sys
import time
import unicodedata
from statistics import median

import pdfplumber
from rapidfuzz import fuzz

from extraccion import config
from extraccion.dates import _DATE_IN_RANGE, _PRESENT_IN_RANGE, parse_range
from extraccion.run import response_path, select_entries
from extraccion.triage import triage

ARM = "reglas"
LINE_TOLERANCE = 3       # puntos: palabras con una diferencia de altura menor van en la misma línea
GUTTER_MAX_SHARE = 0.03  # una franja es canal entre columnas si la cruzan menos de este % de las líneas
HEADER_MATCH = 88
MAX_HEADER_WORDS = 5
MAX_ANCHOR_WORDS = 16
BULLET = re.compile(r"^[\s•●▪■◦‣·∙○◆►✓✔\-*]+")
WORD_KEYS = ("text", "x0", "x1", "top", "fontname", "size")

# Componentes del método. Todos van encendidos en la ruta; la ablación los apaga uno por uno.
COMPONENTES = {
    "solo_experiencia": True,       # los puestos se buscan solo en las secciones de experiencia; apagado, en todo el CV
    "columnas": True,               # detector de columnas (split_columns); apagado, la página se lee en una sola columna
    "encabezado_difuso": True,      # encabezados con similitud >= HEADER_MATCH; apagado, solo la frase exacta del léxico
    "encabezado_con_estilo": True,  # línea destacada que empieza con un encabezado ("EXPERIENCIA LABORAL Y PROFESIONAL")
    "fecha_sola": True,             # una fecha sola en una línea corta también es ancla, no solo un rango
    "linea_arriba": True,           # el cargo puede ir en la línea de arriba de las fechas
    "lexico_cargos": True,          # léxico de cargos para elegir el puesto entre las líneas candidatas
    "pistas_empresa": True,         # palabras y sufijos de empresa (Grupo, S.A., Inc., Company Name)
    "separador_lugar": True,        # "Empresa - Ciudad, Estado": separa la ubicación de la empresa
    "sangria": True,                # una línea más sangrada que la de fechas es descripción, no encabezado del puesto
}

# Léxico bilingüe de encabezados de sección, por tipo (normalizado: minúsculas y sin acentos).
HEADERS = {
    "contacto": ["contacto", "contact", "informacion personal", "personal information", "datos personales",
                 "informacion de contacto", "contact information", "datos de contacto"],
    "perfil": ["perfil", "perfil profesional", "resumen", "resumen profesional", "summary", "professional summary",
               "profile", "professional profile", "objetivo", "objetivo profesional", "objective", "career objective",
               "acerca de mi", "sobre mi", "about me", "career overview", "executive profile", "overview",
               "executive summary", "summary of qualifications", "resumen de calificaciones"],
    "experiencia": ["experiencia", "experiencia laboral", "experiencia profesional", "trayectoria",
                    "trayectoria profesional", "trayectoria laboral", "historial laboral", "experience",
                    "work experience", "professional experience", "employment history", "work history",
                    "employment", "career history", "relevant experience", "experiencia relevante",
                    "historial profesional", "empleos", "military experience", "experiencia militar"],
    "educacion": ["educacion", "education", "formacion", "formacion academica", "estudios", "academic background",
                  "education and training", "educacion y formacion", "academic history", "escolaridad",
                  "preparacion academica", "estudios realizados"],
    "habilidades": ["habilidades", "competencias", "skills", "technical skills", "highlights", "qualifications",
                    "core qualifications", "aptitudes", "conocimientos", "herramientas", "tecnologias", "expertise",
                    "core competencies", "strengths", "aspectos destacados", "core strengths", "skill highlights",
                    "habilidades tecnicas", "competencias clave", "areas of expertise", "fortalezas",
                    "conocimientos tecnicos", "software", "tech stack", "stack tecnologico"],
    "idiomas": ["idiomas", "languages", "lenguas", "language", "idioma"],
    "certificaciones": ["certificaciones", "certifications", "certificados", "cursos", "courses", "licencias",
                        "licenses", "diplomados", "capacitacion", "training", "certificaciones y cursos",
                        "licenses and certifications", "cursos y certificaciones", "formacion complementaria"],
    "proyectos": ["proyectos", "projects", "proyectos destacados", "key projects", "personal projects"],
    "otros": ["logros", "accomplishments", "achievements", "premios", "awards", "afiliaciones", "affiliations",
              "professional affiliations", "afiliaciones profesionales", "intereses", "interests", "hobbies",
              "referencias", "references", "voluntariado", "volunteer", "volunteer experience",
              "informacion adicional", "additional information", "publicaciones", "publications",
              "reconocimientos", "presentations", "honors", "activities", "actividades"],
}
HEADER_INDEX = [(phrase, kind) for kind, phrases in HEADERS.items() for phrase in phrases]

# Pistas para decidir qué línea vecina de un rango de fechas es el puesto y cuál la empresa.
TITLE_WORDS = {
    "manager", "gerente", "analista", "analyst", "ingeniero", "ingeniera", "engineer", "developer", "desarrollador",
    "desarrolladora", "assistant", "asistente", "auxiliar", "coordinator", "coordinador", "coordinadora",
    "director", "directora", "supervisor", "supervisora", "specialist", "especialista", "consultant", "consultor",
    "consultora", "tecnico", "tecnica", "technician", "ejecutivo", "ejecutiva", "representante", "representative",
    "practicante", "intern", "becario", "teacher", "profesor", "profesora", "maestro", "maestra", "jefe", "jefa",
    "lead", "lider", "head", "officer", "agent", "agente", "asesor", "asesora", "administrador", "administradora",
    "administrator", "accountant", "contador", "contadora", "auditor", "designer", "disenador", "disenadora",
    "architect", "arquitecto", "arquitecta", "clerk", "cashier", "cajero", "cajera", "vendedor", "vendedora",
    "operator", "operador", "operadora", "chef", "cook", "cocinero", "nurse", "enfermera", "enfermero", "president",
    "presidente", "vice", "socio", "founder", "fundador", "owner", "programador", "programmer", "residente",
    "dibujante", "estimator", "recruiter", "reclutador", "trainer", "instructor", "associate", "senior", "junior",
    "staff", "secretary", "secretaria", "receptionist", "recepcionista", "worker", "volunteer", "voluntario",
}
COMPANY_HINTS = re.compile(
    r"\b(s\.?\s?a\.?|de c\.?\s?v\.?|s\.? de r\.?\s?l\.?|inc\.?|llc|ltd\.?|corp\.?|corporation|company|compania|"
    r"group|grupo|universidad|university|hospital|instituto|institute|college|bank|banco|services|servicios|"
    r"solutions|soluciones|consulting|consultores|technologies|tecnologias|industries|industrias|"
    r"ayuntamiento|gobierno|secretaria de|freelance|independiente|company name)\b"
)
# Palabras con que empieza el nombre de una empresa (para cortar "Cargo Empresa"); los sufijos (S.A., Inc.) no sirven.
COMPANY_START = re.compile(r"\b(company name|grupo|universidad|university|hospital|instituto|institute|banco|bank|"
                           r"ayuntamiento|gobierno|secretaria de|freelance|independiente)\b")


def plain(text: str) -> str:
    """Minúsculas, sin acentos ni signos."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


def read_pages(pdf_path) -> list[dict]:
    """Palabras de cada página con su posición y estilo: [{"ancho": puntos, "palabras": [{text, x0, x1, top, ...}]}]."""
    with pdfplumber.open(pdf_path) as pdf:
        return [{"ancho": float(page.width),
                 "palabras": [{key: word[key] for key in WORD_KEYS} for word in
                              page.extract_words(extra_attrs=["fontname", "size"], keep_blank_chars=False, use_text_flow=False)]}
                for page in pdf.pages]


def page_lines(words: list[dict], width: float) -> list[dict]:
    """Líneas de una página en orden de lectura, con columnas separadas si hay un canal vertical."""
    if not words:
        return []
    columns = split_columns(words, width) if COMPONENTES["columnas"] else [words]
    lines = []
    for column in columns:
        lines += group_lines(column)
    return lines


def split_columns(words: list[dict], width: float) -> list[list[dict]]:
    """Divide las palabras en dos columnas si una franja vertical casi no la cruza ninguna línea."""
    rows = group_lines(words)
    if len(rows) < 10:
        return [words]
    best_x, best_count = None, None
    for x in range(int(width * 0.2), int(width * 0.7), 2):
        count = sum(any(w["x0"] < x < w["x1"] for w in row["palabras"]) for row in rows)
        left = sum(1 for w in words if w["x1"] <= x)
        right = sum(1 for w in words if w["x0"] >= x)
        if left < 0.15 * len(words) or right < 0.15 * len(words):
            continue
        if best_count is None or count < best_count:
            best_x, best_count = x, count
    if best_x is None or best_count > GUTTER_MAX_SHARE * len(rows):
        return [words]
    # Las líneas que cruzan el canal (por ejemplo, un nombre a todo lo ancho) van primero.
    crossing = [w for row in rows if any(w2["x0"] < best_x < w2["x1"] for w2 in row["palabras"]) for w in row["palabras"]]
    crossing_ids = {id(w) for w in crossing}
    left = [w for w in words if id(w) not in crossing_ids and w["x1"] <= best_x]
    right = [w for w in words if id(w) not in crossing_ids and w["x0"] >= best_x]
    return [part for part in (crossing, left, right) if part]


def group_lines(words: list[dict]) -> list[dict]:
    lines = []
    for word in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        if lines and abs(word["top"] - lines[-1]["top"]) <= LINE_TOLERANCE:
            lines[-1]["palabras"].append(word)
        else:
            lines.append({"top": word["top"], "palabras": [word]})
    out = []
    for line in lines:
        ws = sorted(line["palabras"], key=lambda w: w["x0"])
        text = " ".join(w["text"] for w in ws)
        out.append({"texto": text, "top": line["top"], "palabras": ws,
                    "tamano": median(w["size"] for w in ws),
                    "negritas": sum("bold" in w["fontname"].lower() or "black" in w["fontname"].lower() for w in ws) / len(ws) > 0.5})
    return out


def document_lines(pdf_path) -> list[dict]:
    return lines_of_pages(read_pages(pdf_path))


def lines_of_pages(pages: list[dict]) -> list[dict]:
    lines = [line for page in pages for line in page_lines(page["palabras"], page["ancho"])]
    return [line for line in lines if line["texto"].strip()]


def header_type(line: dict, body_size: float) -> str | None:
    """Tipo de sección si la línea es un encabezado; None si no."""
    text = plain(line["texto"]).strip(" :")
    words = text.split()
    if not words or len(words) > MAX_HEADER_WORDS or re.search(r"\d{4}", text):
        return None
    best = max(HEADER_INDEX, key=lambda item: fuzz.ratio(text, item[0]))
    if fuzz.ratio(text, best[0]) >= (HEADER_MATCH if COMPONENTES["encabezado_difuso"] else 100):
        return best[1]
    # "EXPERIENCIA LABORAL Y PROFESIONAL": empieza con un encabezado y la línea destaca (mayúsculas, negritas o tamaño).
    raw = line["texto"].strip()
    styled = raw.isupper() or line["negritas"] or line["tamano"] > body_size * 1.15
    if styled and COMPONENTES["encabezado_con_estilo"]:
        for phrase, kind in HEADER_INDEX:
            if text.startswith(phrase + " ") or text == phrase:
                return kind
    return None


SEPARATORS = " |,–—-－:;."


def split_dates(text: str) -> tuple[str, str, str]:
    """(texto antes de las fechas, texto de las fechas, texto después) de una línea ancla.

    Las fechas van desde la primera fecha o palabra de vigencia ("actualidad", "present") hasta la última, así
    que "abr 2016 a may 2016 Company Name - City" deja la empresa en el texto de después.
    """
    lowered = text.lower()
    spans = [m.span() for m in _DATE_IN_RANGE.finditer(lowered)] + [m.span() for m in _PRESENT_IN_RANGE.finditer(lowered)]
    if not spans:
        return text.strip(), "", ""
    start, end = min(s for s, _ in spans), max(e for _, e in spans)
    before = re.sub(r"\b(desde|de|del|from|since)\s*$", "", text[:start].rstrip(), flags=re.IGNORECASE)
    return before.strip(SEPARATORS), text[start:end].strip(), text[end:].strip(SEPARATORS)


def is_anchor(line: dict) -> bool:
    text = line["texto"]
    words = text.split()
    if len(words) > MAX_ANCHOR_WORDS:
        return False
    parsed = parse_range(text)
    if parsed is None:
        return False
    if parsed["rol"] in ("rango", "inicio", "fin"):
        return True
    return COMPONENTES["fecha_sola"] and len(words) <= 6  # una fecha sola en una línea corta ("2021", "Septiembre 2013")


def has_company_hint(text: str) -> bool:
    return COMPONENTES["pistas_empresa"] and bool(COMPANY_HINTS.search(plain(text)))


def title_score(text: str) -> float:
    words = set(plain(text).split())
    lexicon = TITLE_WORDS if COMPONENTES["lexico_cargos"] else set()
    return len(words & lexicon) - (2 if has_company_hint(text) else 0)


def company_and_place(text: str) -> tuple[str, str]:
    """"Empresa - Ciudad , Estado" o "Empresa | Ciudad": separa la ubicación de la empresa."""
    text = text.replace("​", "").replace("ï¼", "－")
    if not COMPONENTES["separador_lugar"]:
        return text.strip(" ,"), ""
    parts = re.split(r"\s+[-–—|－]\s+|\s*[|－]\s*", text, maxsplit=1)
    if len(parts) == 2:
        return parts[0].strip(" ,"), parts[1].strip(" ,")
    return text.strip(" ,"), ""


def split_title_company(text: str) -> list[str]:
    """"Gerente de Ventas Grupo Delta - Hermosillo" -> ["Gerente de Ventas", "Grupo Delta - Hermosillo"].

    Corta antes de la primera pista de empresa ("Company Name", "Grupo", "S.A.", "Inc."…) cuando lo de antes
    parece un cargo; si no, deja la línea entera.
    """
    match = COMPANY_START.search(text.lower()) if COMPONENTES["pistas_empresa"] else None
    if not match or match.start() == 0:
        return [text]
    head = text[: match.start()].strip(SEPARATORS)
    if title_score(head) <= 0:
        return [text]
    return [head, text[match.start():].strip(SEPARATORS)]


def dates_of(text: str) -> tuple[str, str, bool]:
    parsed = parse_range(text)
    if parsed is None:
        return "", "", False
    dates = parsed["fechas"]
    if parsed["rol"] == "rango":
        return dates[0], dates[-1], False
    if parsed["rol"] == "inicio":
        return dates[0], "", parsed["actual"]
    if parsed["rol"] == "fin":
        return "", dates[0], False
    return dates[0], dates[0], False


def is_bullet(text: str) -> bool:
    return bool(BULLET.match(text)) and bool(BULLET.sub("", text).strip())


INDENT = 8  # puntos: una línea más sangrada que la de fechas es descripción (viñeta dibujada, sin carácter)


def is_header_line(line: dict, anchor: dict) -> bool:
    """Una línea que puede ser parte del encabezado de un puesto: corta, sin viñeta, sin fechas y sin sangría."""
    text = line["texto"].strip()
    words = text.split()
    # Hasta 10 palabras, o 16 si la línea trae el separador entre empresa y lugar ("Cargo Empresa - Ciudad, Estado").
    limit = 16 if re.search(r"\s[-–—|－]\s|ï¼", text) else 10
    if not text or is_bullet(text) or len(words) > limit or parse_range(text) is not None:
        return False
    if COMPONENTES["sangria"] and line["palabras"][0]["x0"] > anchor["palabras"][0]["x0"] + INDENT:
        return False
    return not (text.endswith(".") and len(words) >= 6)  # una oración completa es descripción


def extract_jobs(lines: list[dict]) -> list[dict]:
    """Puestos de una sección de experiencia, anclados en las líneas con fechas."""
    anchors = [i for i, line in enumerate(lines) if is_anchor(line)]
    heads = []  # (primera línea del encabezado, línea ancla, primera línea de la descripción)
    for n, i in enumerate(anchors):
        floor = heads[-1][2] if heads else 0
        ceiling = anchors[n + 1] if n + 1 < len(anchors) else len(lines)
        before, _, after = split_dates(lines[i]["texto"])
        start = i
        # El cargo arriba de la línea de fechas ("Analista de datos" / "Grupo Delta | 2019 - 2021").
        if (COMPONENTES["linea_arriba"] and i - 1 >= floor and is_header_line(lines[i - 1], lines[i])
                and title_score(before) <= 0):
            start = i - 1
        end = i + 1
        while end < min(ceiling, i + 3) and is_header_line(lines[end], lines[i]):
            end += 1
        heads.append((start, i, end))
    jobs = []
    for n, (start, i, end) in enumerate(heads):
        before, date_text, after = split_dates(lines[i]["texto"])
        candidates = [lines[k]["texto"] for k in range(start, i)] + [c for c in (before, after) if c] + \
                     [lines[k]["texto"] for k in range(i + 1, end)]
        candidates = [part for candidate in candidates for part in split_title_company(candidate)]
        title, company, place = "", "", ""
        if candidates:
            title = max(candidates, key=title_score)
            others = [c for c in candidates if c is not title]
            if others:
                company, place = company_and_place(max(others, key=has_company_hint))
            elif " - " in title or " | " in title:  # "Cargo - Empresa" en una sola línea
                title, company = company_and_place(title)
        next_start = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        description = "\n".join(BULLET.sub("", lines[k]["texto"]).strip() for k in range(end, next_start))
        begin, finish, current = dates_of(date_text)
        jobs.append({"puesto": title.strip(" ,|-–—"), "empresa": company, "ubicacion": place, "fechas_texto": date_text,
                     "inicio": begin, "fin": "" if current else finish, "actual": current,
                     "descripcion": description.strip()})
    return jobs


SPANISH = {"de", "la", "el", "en", "y", "los", "las", "del", "con", "para", "por", "una", "un", "experiencia"}
ENGLISH = {"the", "and", "of", "in", "to", "for", "with", "on", "a", "an", "experience", "skills"}


def language_of(lines: list[dict]) -> str:
    words = plain(" ".join(line["texto"] for line in lines)).split()
    es, en = sum(w in SPANISH for w in words), sum(w in ENGLISH for w in words)
    if es and en and min(es, en) / max(es, en) > 0.4:
        return "mixto"
    return "es" if es >= en else "en"


def extract(pdf_path) -> dict:
    return extract_pages(read_pages(pdf_path))


def extract_pages(pages: list[dict]) -> dict:
    """La extracción a partir de las palabras ya leídas (read_pages)."""
    lines = lines_of_pages(pages)
    if not lines:
        return {"idioma": "es", "secciones": [], "experiencias": []}
    body_size = median(line["tamano"] for line in lines)
    sections, blocks = [{"tipo": "contacto", "encabezado": ""}], {0: []}
    for line in lines:
        kind = header_type(line, body_size)
        if kind:
            sections.append({"tipo": kind, "encabezado": line["texto"].strip(" :")})
            blocks[len(sections) - 1] = []
        else:
            blocks[len(sections) - 1].append(line)
    if not COMPONENTES["solo_experiencia"]:
        jobs = extract_jobs([line for index in range(len(sections)) for line in blocks[index]])
        return {"idioma": language_of(lines), "secciones": sections, "experiencias": jobs}
    jobs = []
    for index, section in enumerate(sections):
        if section["tipo"] == "experiencia":
            jobs += extract_jobs(blocks[index])
    return {"idioma": language_of(lines), "secciones": sections, "experiencias": jobs}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fuente", default="todas",
                        choices=["necodex", "kaggle", "kaggle_es", "kaggle_img", "kaggle_2col", "kaggle_foto", "kaggle_prueba",
                                 "todas"])
    parser.add_argument("--solo", nargs="+", metavar="CV_ID")
    parser.add_argument("--limite", type=int)
    args = parser.parse_args()
    if args.fuente == "todas":
        entries = [e for e in select_entries(argparse.Namespace(fuente="necodex", solo=args.solo, limite=None))]
        entries += [e for e in select_entries(argparse.Namespace(fuente="kaggle_prueba", solo=args.solo, limite=None))]
    else:
        entries = select_entries(args)
    totals = {"archivos": 0, "sin_texto": 0, "puestos": 0, "segundos": 0.0}
    for entry in entries[: args.limite] if args.limite else entries:
        path = config.ROOT / entry["ruta"]
        plan = triage(path)
        started = time.perf_counter()
        no_text = plan["ruta"] == "imagenes"
        salida = {"idioma": "es", "secciones": [], "experiencias": []} if no_text else extract(path)
        seconds = round(time.perf_counter() - started, 3)
        record = {"cv_id": entry["cv_id"], "brazo": ARM, "etiqueta": ARM, "modelo": "reglas (sin LLM)", "esfuerzo": "—",
                  "via": "local", "modo": "estandar", "latencia_s": seconds, "costo_usd": 0.0, "triage": plan,
                  "sin_texto": no_text, "salida": salida}
        out = response_path(ARM, entry["cv_id"])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
        totals["archivos"] += 1
        totals["sin_texto"] += no_text
        totals["puestos"] += len(salida["experiencias"])
        totals["segundos"] += seconds
    print(f"Reglas: {totals['archivos']} archivos ({totals['sin_texto']} sin capa de texto, salen vacíos) | "
          f"{totals['puestos']} puestos | {totals['segundos']:.1f} s en total")


if __name__ == "__main__":
    main()
