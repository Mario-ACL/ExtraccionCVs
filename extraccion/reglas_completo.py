"""Reglas para el CV completo, sin LLM: lo que la versión 3 de las reglas no extraía (todo menos la experiencia).

Parte de las secciones de extraccion.reglas (versión 3: mismas líneas, columnas, encabezados y puestos) y llena el esquema
completo de los LLM (schema.FullExtraction), con el mismo formato, para puntuarlo con extraccion.score igual que a ellos:

1. Secciones: el tipo de la versión 3, y las de tipo "otros" se separan por su encabezado en logros, publicaciones,
   voluntariado, referencias, intereses u otros (TIPOS_OTROS).
2. Contactos (en el bloque de contacto, las secciones de contacto y la barra lateral): correo, teléfono, WhatsApp,
   LinkedIn, GitHub, portafolio y sitios web, con expresiones regulares; si un enlace solo se ve como palabra
   ("LinkedIn"), esa palabra.
3. Datos personales: el nombre es la línea más grande del inicio del CV (sin datos de contacto, dígitos ni palabras de
   cargo); el título profesional, la línea corta junto al nombre (o la primera línea, si no hay nombre); la ubicación, la
   fecha de nacimiento, la edad, la nacionalidad, el género y la disponibilidad salen de sus etiquetas ("Edad: 29 años",
   "Sexo: Femenino"). De los identificadores oficiales (CURP, RFC, NSS, INE, pasaporte) solo se anota el tipo, y sus
   números se borran de toda la salida.
4. Resumen: las líneas de las secciones de perfil.
5. Educación: cada estudio empieza en una línea con un grado ("Licenciatura", "Bachelor", "MBA") o una institución
   ("Universidad", "College") que el estudio abierto ya tenía, o en una fecha suelta; el grado, la institución, el lugar
   y las fechas se separan por sus palabras y separadores. El nivel sale del grado (o de la institución). Los cursos y
   certificados que el CV pone en educación van a certificaciones, como pide el prompt de los LLM.
6. Certificaciones, logros, publicaciones e intereses: un elemento por renglón o viñeta de su sección.
7. Idiomas: los nombres de idiomas de la sección de idiomas (o de un renglón "Idiomas: ..."), con el texto del nivel que
   les sigue; el nivel MCER con la misma tabla del prompt de los LLM.
8. Habilidades: las piezas de las secciones de habilidades (celdas, viñetas, comas y punto y coma) y de los renglones
   "Tecnologías: ..." dentro de los puestos; la categoría, con un léxico de tecnologías y habilidades blandas.
9. Proyectos, referencias y otros: por renglones de su sección.

Cada idea es un componente que se puede apagar (COMPONENTES_CV). Los textos se copian literales, como pide el prompt.

Segunda ronda (desde "encabezados_en_columnas" en COMPONENTES_CV): reglas que salieron del diagnóstico de la mitad de
diseño de los CVs reales, mirando solo la forma de sus renglones (reglas_reales.shape) y conteos:
- secciones que la versión 3 no ve: dos encabezados en un renglón ("EDUCACIÓN   CURSOS"), un encabezado al inicio de un
  renglón con texto ("OBJETIVO   Obtener..."), y subtítulos con estilo dentro de otra sección ("Key Certifications");
- resumen sin encabezado (el primer párrafo del bloque inicial);
- contactos: enlaces partidos entre renglones, correos de fuera de contacto solo si no hay otro, palabras de enlace en
  trozos entre iconos;
- nombre: en dos renglones, con credenciales ("Ana Ruiz, MBA"), fuera del inicio o con minúsculas si es muy grande, y
  partido con una lista de nombres de pila; título con palabra de cargo si no está junto al nombre; ubicación en trozos;
- idiomas con nivel fuera de una sección de idiomas (si el CV no la tiene) y habilidades dentro de una de idiomas;
- habilidades: huecos anchos, títulos de grupo, listas entre paréntesis y etiquetas por viñeta;
- listas: viñetas a mitad de renglón (dos columnas), numeración, punto y coma, emisor con año ("CANACINTRA (2019) ...");
- bachillerato técnico (CBTIS, CETIS, CONALEP) como bachillerato.

Las respuestas se guardan como el brazo reglas_completo (salidas/respuestas/reglas_completo/): "salida" es la de la
versión 3 y "completo" el CV completo.

Uso: uv run python -m extraccion.reglas_completo [--fuente necodex|kaggle_prueba|todas] [--solo CV_ID ...]
"""
import argparse
import json
import re
import sys
import time
import unicodedata
from collections import Counter
from statistics import median

from extraccion import config, reglas
from extraccion.dates import _DATE_IN_RANGE, _PRESENT_IN_RANGE, normalize_date, parse_range
from extraccion.run import response_path, select_entries
from extraccion.schema import FullExtraction, language_name
from extraccion.score import OFFICIAL_ID
from extraccion.triage import triage

ARM = "reglas_completo"
BASE_VERSION = "reglas_v3"

COMPONENTES_CV = {
    "tipos_otros": "Las secciones \"otros\" se separan por su encabezado: logros, publicaciones, voluntariado, referencias, intereses",
    "contactos": "Correo, teléfono, WhatsApp y enlaces con expresiones regulares, en el bloque de contacto y la barra lateral",
    "contacto_palabra": "Un enlace que solo se ve como palabra (\"LinkedIn\", \"GitHub\") es un contacto con esa palabra",
    "nombre_mas_grande": "El nombre es la línea más grande del inicio del CV, sin dígitos, datos de contacto ni palabras de cargo",
    "titulo_junto_al_nombre": "El título profesional es la línea corta junto al nombre, o la primera línea si no hay nombre",
    "datos_por_etiqueta": "Edad, nacimiento, nacionalidad, género, disponibilidad y ubicación por su etiqueta (\"Edad: 29 años\")",
    "identificadores": "CURP, RFC, NSS, INE o pasaporte: se anota el tipo y el número se borra de toda la salida",
    "resumen_perfil": "El resumen son las líneas de las secciones de perfil",
    "educacion": "Un estudio empieza en un grado o una institución que el estudio abierto ya tenía, o en una fecha suelta",
    "grado_institucion": "En una línea, el grado va hasta \":\" (lo que sigue es la especialidad) y la institución empieza en "
                         "su palabra (\"Universidad\", \"College\")",
    "especialidad_repetida": "Una especialidad que el CV repite (en la misma línea o en la siguiente) marca dónde termina",
    "cursos_a_certificaciones":"Un curso, diplomado o certificado escrito en educación va en certificaciones",
    "certificaciones": "Un curso o certificación por renglón o viñeta de su sección; el emisor después de \" - \" o \"|\"",
    "idiomas": "Los nombres de idiomas de la sección de idiomas, con el texto del nivel que les sigue",
    "nivel_mcer": "El nivel MCER con la tabla del prompt (básico A2, intermedio B1, avanzado C1, fluido C2, nativo)",
    "habilidades": "Las piezas de las secciones de habilidades: celdas, viñetas, comas y punto y coma",
    "lista_con_comas": "Si la sección es una lista con comas, sus renglones se unen antes de partirla (una habilidad "
                       "puede cortarse entre dos renglones)",
    "tecnologias_en_puestos": "Los renglones \"Tecnologías: ...\" o \"Herramientas: ...\" dentro de un puesto también son habilidades",
    "categoria_habilidad": "La categoría de cada habilidad sale de un léxico de tecnologías y habilidades blandas",
    "listas_simples": "Logros, publicaciones, intereses y otros: un elemento por renglón o viñeta de su sección",
    "proyectos": "Un proyecto empieza en un renglón corto sin viñeta; lo que sigue es su descripción",
    "modalidad_tipo": "Modalidad (remoto, híbrido) y tipo del puesto (prácticas, independiente, voluntariado) por sus palabras",
    # Segunda ronda: componentes que salieron del diagnóstico de la mitad de diseño de los CVs reales, mirando solo la
    # forma de los renglones (reglas_reales.shape) y conteos, nunca su texto. Los ejemplos son inventados.
    "encabezados_en_columnas": "Un renglón con dos encabezados separados por un hueco (\"EDUCACIÓN      CURSOS\") abre dos "
                               "secciones, y cada renglón (o celda) va a la de su columna",
    "encabezado_en_renglon": "Un encabezado en mayúsculas al inicio de un renglón, seguido de un hueco y texto "
                             "(\"OBJETIVO    Obtener un puesto...\"), abre su sección con ese texto",
    "encabezado_ampliado": "Un renglón corto con estilo que termina en una palabra de sección (\"Key Certifications\", "
                           "\"Soft Skills\") o es un subtítulo de habilidades (\"Informática\") abre una sección dentro de otra",
    "resumen_sin_encabezado": "Sin sección de perfil, el primer párrafo de prosa del bloque inicial (dos renglones o más, "
                              "25 palabras o más) es el resumen",
    "enlace_partido": "Un enlace que se corta al final del renglón (\"linkedin.com/in/\") sigue en la primera palabra del "
                      "renglón siguiente",
    "correo_solo_en_contacto": "Los correos de fuera de las zonas de contacto (de empresas o referencias) solo cuentan si en "
                               "las zonas de contacto no hay ninguno",
    "contacto_palabra_en_trozos": "La palabra de un enlace (\"LinkedIn\") también se busca en los trozos de un renglón "
                                  "separados por iconos, \"|\" o \"•\"; en mayúsculas es un título, no un enlace",
    "nombre_en_dos_renglones": "Dos renglones seguidos del mismo tamaño con palabras de nombre (\"ANA SOFÍA\" / \"RUIZ "
                               "PEÑA\") son un solo nombre",
    "nombre_con_credenciales": "\"Ana Ruiz, MBA\": lo que va después de la coma (siglas o grados) no es parte del nombre",
    "nombre_fuera_del_inicio": "Si el inicio no tiene nombre (la barra lateral va primero), el nombre es la línea más grande "
                               "de los primeros 40 renglones, si es al menos 1.5 veces el cuerpo de letra",
    "nombre_muy_grande": "En una línea al menos 1.5 veces el cuerpo de letra, una palabra del nombre puede ir en minúsculas",
    "nombres_de_pila": "Con tres palabras, si la segunda es un nombre de pila común (\"Juan Carlos Pérez\") el apellido es "
                       "la última; si no (\"Ana Pérez López\"), las dos últimas, en cualquier idioma",
    "titulo_con_palabra_de_cargo": "Si junto al nombre no hay título, el primer renglón corto del inicio con una palabra de "
                                   "cargo (\"Arquitecto\", \"Data Analyst\")",
    "ubicacion_por_trozos": "La ubicación se busca solo en las secciones de contacto (no en la barra lateral), sin correos, "
                            "enlaces ni teléfonos, en los trozos entre iconos, \"|\", \"•\" o paréntesis: el \"Ciudad, "
                            "Estado\" o \"Ciudad, Estado, País\" con que termina un trozo; nunca del renglón del nombre o "
                            "del título",
    "idioma_con_nivel": "Si el CV no tiene sección de idiomas, un trozo corto de un renglón (hasta siete palabras) con un "
                        "idioma y su nivel (\"Inglés: Avanzado\", \"English - Fluent\", \"100% English\"), o una frase "
                        "corta que habla de idiomas (\"Hablo los idiomas inglés y francés\"), da esos idiomas",
    "idiomas_sin_idioma": "En una sección de idiomas, los renglones cortos (hasta ocho palabras, sin punto final) sin "
                          "idioma ni nivel son habilidades (\"Excel\", \"AutoCAD\")",
    "huecos_en_habilidades": "En habilidades, un hueco más ancho que 0.6 veces el cuerpo de letra separa dos habilidades "
                             "(\"Python    Java    SQL\")",
    "subtitulo_en_habilidades": "En habilidades, un renglón corto más grande que los de la lista y sin huecos anchos "
                                "(\"Programming & Data\") es el título de un grupo, no una habilidad",
    "parentesis_con_lista": "\"Bases de datos (MySQL, Oracle, MongoDB)\" son cuatro habilidades: lo de antes del paréntesis "
                            "y cada una de la lista",
    "etiqueta_por_vineta": "En una lista con comas, cada viñeta (o renglón después de un punto) va aparte y pierde su "
                           "etiqueta (\"• Cloud & DevOps: AWS, Azure\")",
    "vinetas_en_renglon": "Una viñeta a mitad de renglón (una lista en dos columnas) empieza otro elemento, y los renglones "
                          "que siguen van con el elemento de su columna",
    "numeracion": "\"1. Curso de Python\": la numeración al inicio de un elemento no es parte de él",
    "punto_y_coma_en_listas": "En certificaciones, el punto y coma separa elementos (\"Scrum Master; ITIL Foundation\")",
    "emisor_con_anio": "\"CANACINTRA (2019) Curso de soldadura\": lo de antes del año entre paréntesis es el emisor",
    "bachillerato_tecnico": "Un estudio en un CBTIS, CETIS, CONALEP, CECyT o preparatoria es bachillerato aunque el grado "
                            "diga \"Técnico en ...\" (el bachillerato técnico del prompt)",
}
CV_COMPONENTES = {name: True for name in COMPONENTES_CV}


def plain(text: str) -> str:
    return reglas.plain(text)


def strip_accents(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


# ---------------------------------------------------------------------------------------------------------------------
# 1. Secciones
# ---------------------------------------------------------------------------------------------------------------------
TIPOS_OTROS = {
    "logros": ["logros", "accomplishments", "achievements", "premios", "awards", "reconocimientos", "honors",
               "distinciones", "core accomplishments", "honors and awards", "premios y reconocimientos"],
    "publicaciones": ["publicaciones", "publications", "presentations", "presentaciones"],
    "voluntariado": ["voluntariado", "volunteer", "volunteer experience", "volunteer work"],
    "referencias": ["referencias", "references", "referencias personales", "referencias laborales"],
    "intereses": ["intereses", "interests", "hobbies", "pasatiempos", "activities", "actividades"],
}


def full_type(section: dict) -> str:
    """El tipo del esquema completo: el de la versión 3, y las "otros" separadas por su encabezado."""
    if section["tipo"] != "otros" or not CV_COMPONENTES["tipos_otros"]:
        return section["tipo"]
    text = plain(section["encabezado"]).strip()
    for kind, phrases in TIPOS_OTROS.items():
        if any(text == phrase or text.startswith(phrase + " ") for phrase in phrases):
            return kind
    return "otros"


# encabezado_ampliado: subtítulos que el léxico de la versión 3 no tiene, y palabras con que termina un encabezado.
EXTRA_HEADERS = {
    "habilidades": {"informatica", "computacion", "paqueteria", "ofimatica", "programas", "programas de computo",
                    "manejo de software", "herramientas digitales", "habilidades digitales", "habilidades blandas",
                    "habilidades duras", "soft skills", "hard skills", "computer skills", "technical proficiencies",
                    "lenguajes de programacion", "programming languages", "tools", "technologies", "tecnologias"},
}
SECTION_KEYWORDS = {"skills": "habilidades", "habilidades": "habilidades", "competencias": "habilidades",
                    "competencies": "habilidades", "idiomas": "idiomas", "languages": "idiomas",
                    "certificaciones": "certificaciones", "certifications": "certificaciones",
                    "certificados": "certificaciones", "cursos": "certificaciones", "courses": "certificaciones",
                    "proyectos": "proyectos", "projects": "proyectos"}


def header_kind(line: dict, body_size: float) -> str | None:
    """El tipo (del esquema completo) de un renglón que es encabezado para la versión 3."""
    kind = reglas.header_type(line, body_size)
    return full_type({"tipo": kind, "encabezado": line["texto"]}) if kind else None


def wide_gap(line: dict) -> float:
    return max(6.0, 0.6 * line["tamano"])


def inline_header(line: dict, body_size: float) -> tuple[str, str, dict] | None:
    """encabezado_en_renglon: "OBJETIVO    Obtener un puesto..." -> ("perfil", "OBJETIVO", renglón "Obtener un puesto...").
    Las primeras palabras (hasta cuatro) van en mayúsculas, son un encabezado del léxico y las sigue un hueco ancho."""
    words = line["palabras"]
    for k in range(min(4, len(words) - 1), 0, -1):
        text = " ".join(w["text"] for w in words[:k])
        if text != text.upper() or not re.search(r"[A-ZÁÉÍÓÚÑ]{3}", text):
            continue
        if words[k]["x0"] - words[k - 1]["x1"] < wide_gap(line):
            continue
        kind = header_kind(reglas.as_line(words[:k], line), body_size)
        if kind:
            return kind, text.strip(" :"), reglas.as_line(words[k:], line)
    return None


def extra_header(line: dict, body_size: float) -> str | None:
    """encabezado_ampliado: "Key Certifications" o "INFORMÁTICA" (corto, con estilo, sin dígitos ni punto final)."""
    raw = line["texto"].strip()
    if reglas.is_bullet(raw) or re.search(r"\d", raw) or raw.endswith((".", ",")):
        return None
    words = plain(raw).split()
    styled = line["negritas"] or line["tamano"] >= body_size * 1.1 or (raw.isupper() and len(raw) > 3)
    if not words or len(words) > 4 or not styled:
        return None
    text = " ".join(words)
    for kind, phrases in EXTRA_HEADERS.items():
        if text in phrases:
            return kind
    if len(words) >= 2 and words[-1] in SECTION_KEYWORDS:
        return SECTION_KEYWORDS[words[-1]]
    return None


def full_sections(pages: list[dict]) -> tuple[list[dict], list[dict], dict[int, list[dict]], list[dict]]:
    """(líneas, secciones con su tipo completo, líneas de cada sección, bloque inicial original).

    Parte de las secciones de la versión 3 (reglas.parse_sections) y les aplica encabezados_en_columnas,
    encabezado_en_renglon y encabezado_ampliado. La experiencia de la versión 3 no cambia: sale de reglas.extract_pages."""
    lines, sections, blocks = reglas.parse_sections(pages)
    if not lines:
        return [], [], {}, []
    body_size = median(line["tamano"] for line in lines)
    kinds = [reglas.header_type(line, body_size) for line in lines]
    if reglas.COMPONENTES["subtitulos"]:
        kinds = reglas.drop_subheadings(lines, kinds)
    heads = [None] + [line for line, kind in zip(lines, kinds) if kind]
    if len(heads) != len(sections):
        heads = [None] * len(sections)
    parts = [[{"tipo": full_type(s), "encabezado": s["encabezado"], "linea": h}, list(blocks[n])]
             for n, (s, h) in enumerate(zip(sections, heads))]
    width = max(page["ancho"] for page in pages)
    if CV_COMPONENTES["encabezados_en_columnas"]:
        parts = split_column_headers(parts, body_size)
    if CV_COMPONENTES["encabezado_en_renglon"]:
        parts = split_inline_headers(parts, body_size)
    if CV_COMPONENTES["encabezado_ampliado"]:
        parts = split_extra_headers(parts, body_size, width)
    return lines, [p[0] for p in parts], {n: p[1] for n, p in enumerate(parts)}, list(blocks[0])


def split_column_headers(parts: list[list], body_size: float) -> list[list]:
    """encabezados_en_columnas: "EDUCACIÓN      CURSOS" son dos secciones; cada celda de sus renglones va a la sección de
    la columna donde empieza (la última cuyo encabezado empieza a su izquierda)."""
    out = []
    for section, block in parts:
        head = section["linea"]
        cells = reglas.cells(head) if head else []
        kinds = [header_kind(reglas.as_line(cell, head), body_size) for cell in cells]
        if len(cells) < 2 or not all(kinds):
            out.append([section, block])
            continue
        starts = [cell[0]["x0"] for cell in cells]
        new = [[{"tipo": kind, "encabezado": " ".join(w["text"] for w in cell).strip(" :"),
                 "linea": reglas.as_line(cell, head)}, []] for cell, kind in zip(cells, kinds)]
        for line in block:
            groups = {}
            for cell in reglas.cells(line):
                column = max((i for i, x in enumerate(starts) if x <= cell[0]["x0"] + 10), default=0)
                groups.setdefault(column, []).extend(cell)
            for column, words in groups.items():
                new[column][1].append(reglas.as_line(words, line))
        out += new
    return out


def split_inline_headers(parts: list[list], body_size: float) -> list[list]:
    """encabezado_en_renglon: el encabezado abre su sección; los renglones que siguen (del mismo lado de la barra
    lateral) van a ella hasta el siguiente encabezado."""
    out = []
    for section, block in parts:
        first = [section, []]
        out.append(first)
        current = {False: first, True: first}
        for line in block:
            side = bool(line.get("barra"))
            found = inline_header(line, body_size) if section["tipo"] != "experiencia" else None
            if found:
                kind, text, rest = found
                current[side] = [{"tipo": kind, "encabezado": text, "linea": line}, [rest]]
                out.append(current[side])
            else:
                current[side][1].append(line)
    return out


def split_extra_headers(parts: list[list], body_size: float, width: float) -> list[list]:
    """encabezado_ampliado: el subtítulo abre una sección con los renglones que siguen del mismo lado de la barra lateral
    y de su columna (los que empiezan entre 20 puntos a su izquierda y un cuarto del ancho de la página a su derecha);
    los de otra columna siguen en la sección de antes."""
    out = []
    for section, block in parts:
        first = [section, []]
        out.append(first)
        if section["tipo"] == "experiencia":
            first[1] = block
            continue
        current = {}
        for line in block:
            key = bool(line.get("barra"))
            kind = extra_header(line, body_size)
            if kind:
                current[key] = [{"tipo": kind, "encabezado": line["texto"].strip(" :"), "linea": line}, []]
                out.append(current[key])
                continue
            part = current.get(key)
            # De la columna del subtítulo: empieza entre 20 puntos a su izquierda y un cuarto de página a su derecha.
            x, start = line["palabras"][0]["x0"], part[0]["linea"]["palabras"][0]["x0"] if part else 0
            (part if part and start - 20 <= x <= start + width / 4 else first)[1].append(line)
    return out


# ---------------------------------------------------------------------------------------------------------------------
# 2. Contactos
# ---------------------------------------------------------------------------------------------------------------------
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Con http o www, o un dominio en minúsculas (no "ASP.NET" ni "vb.net", que son habilidades).
URL = re.compile(r"(?:[Hh][Tt][Tt][Pp][Ss]?://|[Ww][Ww][Ww]\.)[^\s,;|]+|\b(?!(?:asp|vb|ado)\.net\b)(?:[\w-]+\.)+"
                 r"(?:com|mx|net|org|io|dev|me|app|co|ai|site|page)\b(?:/[^\s,;|]*)?")
PHONE = re.compile(r"(?<![\w/])(?:\+\s?\d{1,3}[\s.-]?)?(?:\(\s?\d{2,3}\s?\)[\s.-]?)?\d[\d\s.-]{6,16}\d(?![\w/])")
ID_LABEL = re.compile(r"\b(curp|rfc|nss|imss|seguro social|ine|ife|pasaporte|passport|clave de elector|cedula)\b")
URL_TYPES = [("linkedin", r"linkedin\."), ("github", r"github\.com"), ("behance", r"behance\."),
             ("stackoverflow", r"stackoverflow\."), ("red_social", r"(facebook|instagram|twitter|x\.com|tiktok)\."),
             ("portafolio", r"(github\.io|vercel\.app|netlify\.app|wixsite|portfolio|portafolio|dribbble)")]
CONTACT_WORDS = {"linkedin": "linkedin", "github": "github", "portafolio": "portafolio", "portfolio": "portafolio",
                 "behance": "behance", "stackoverflow": "stackoverflow", "stack overflow": "stackoverflow"}


def phone_numbers(text: str) -> list[str]:
    """Teléfonos de un renglón: 10 a 13 dígitos (8 si tienen etiqueta), que no sean un rango de fechas ni un identificador."""
    if ID_LABEL.search(plain(text)):
        return []
    labeled = bool(re.search(r"\b(tel|telefono|phone|cel|celular|movil|mobile|whatsapp|contacto)\b", plain(text)))
    out = []
    for match in PHONE.finditer(text):
        value = match.group().strip(" .-")
        digits = re.sub(r"\D", "", value)
        if not (10 <= len(digits) <= 13 or (labeled and 8 <= len(digits) <= 13)):
            continue
        if parse_range(value) is not None and len(digits) <= 8:
            continue  # "2019 - 2021"
        if re.fullmatch(r"\d{11}", value):
            continue  # once dígitos seguidos: así se escribe el NSS
        out.append(value)
    return out


def url_type(url: str, line: str) -> str:
    lowered = url.lower()
    for kind, pattern in URL_TYPES:
        if re.search(pattern, lowered):
            return kind
    if re.search(r"\b(portafolio|portfolio)\b", plain(line)):
        return "portafolio"
    return "sitio_web"


def contacts(lines: list[str]) -> list[dict]:
    """Los contactos de los renglones de las zonas de contacto, sin repetir."""
    out, seen = [], set()

    def add(kind: str, value: str):
        key = re.sub(r"[\s()+.-]", "", value.lower()).removeprefix("https://").removeprefix("http://").removeprefix("www")
        if key and key not in seen:
            seen.add(key)
            out.append({"tipo": kind, "valor": value})

    found_types = set()
    for line in lines:
        rest = line
        for match in EMAIL.finditer(line):
            add("email", match.group().strip(".,;"))
            found_types.add("email")
        rest = EMAIL.sub(" ", rest)
        for match in URL.finditer(rest):
            value = match.group().strip(".,;)")
            if re.fullmatch(r"[\d.]+", value):
                continue
            kind = url_type(value, line)
            add(kind, value)
            found_types.add(kind)
        rest = URL.sub(" ", rest)
        whatsapp = "whatsapp" in plain(line) or "wa.me" in line.lower()
        for value in phone_numbers(rest):
            add("whatsapp" if whatsapp else "telefono", value)
    if CV_COMPONENTES["contacto_palabra"]:
        for line in lines:
            pieces = [line]
            if CV_COMPONENTES["contacto_palabra_en_trozos"]:
                # "  LinkedIn    GitHub" o "LinkedIn | GitHub": cada trozo por separado; "PORTFOLIO" es un título.
                pieces = [p for p in ICON_SPLIT.split(line) if p.strip() and not p.strip().isupper()] or [line]
            for piece in pieces:
                kind = CONTACT_WORDS.get(plain(piece))
                if kind and kind not in found_types:
                    add(kind, piece.strip())
                    found_types.add(kind)
    return out


# Iconos (caracteres de uso privado de las fuentes de iconos) y separadores de un renglón de contacto.
ICON_SPLIT = re.compile(r"[-|•·]+|\s{2,}")


def join_broken_links(lines: list[dict]) -> list[dict]:
    """enlace_partido: "linkedin.com/in/" al final de un trozo y "ana-ruiz-123/" al inicio del renglón siguiente son un
    solo enlace. La continuación empieza con minúscula o dígito y no tiene espacios."""
    out = list(lines)
    for n in range(len(out) - 1):
        words, following = out[n]["palabras"], out[n + 1]["palabras"]
        for i, word in enumerate(words):
            if (re.search(r"(?i)(linkedin\.com/in|github\.com)/?$", word["text"]) and following
                    and re.fullmatch(r"[a-z0-9][\w%.-]*/?", following[0]["text"]) and len(following[0]["text"]) >= 3):
                joined = {**word, "text": word["text"].rstrip("/") + "/" + following[0]["text"]}
                out[n] = reglas.as_line(words[:i] + [joined] + words[i + 1:], out[n])
                out[n + 1] = reglas.as_line(following[1:], out[n + 1]) if len(following) > 1 else None
                break
        if out[n + 1] is None:
            out[n + 1] = {**lines[n + 1], "palabras": [], "texto": ""}
    return [line for line in out if line["palabras"]]


# ---------------------------------------------------------------------------------------------------------------------
# 3. Datos personales
# ---------------------------------------------------------------------------------------------------------------------
LABELS = {
    "fecha_nacimiento": r"fecha de nacimiento|f\.? de nac\.?|nacimiento|date of birth|birth ?date|dob|born",
    "edad": r"edad|age",
    "nacionalidad": r"nacionalidad|nationality",
    "genero": r"sexo|genero|gender",
    "ubicacion": r"direccion|domicilio|ubicacion|residencia|lugar de residencia|address|location|ciudad|city",
    "estado_civil": r"estado civil|marital status",
}
NAME_PARTICLES = {"de", "del", "la", "las", "los", "y", "van", "von", "da", "di"}


def has_contact_data(text: str) -> bool:
    return bool(EMAIL.search(text) or URL.search(text) or phone_numbers(text))


def labeled_value(text: str, label: str) -> str | None:
    """"Edad: 29 años" -> "29 años" si la línea empieza con la etiqueta (y dos puntos o guion)."""
    match = re.match(rf"\s*(?:{label})\s*[:\-–]\s*(?P<valor>.+)$", strip_accents(text))
    if not match:
        return None
    return text[match.start("valor"):].strip(" .;|")


def birth_date(text: str) -> str:
    """"12/03/1990", "12 de marzo de 1990", "1990-03-12" -> "1990-03-12" (o "1990-03" o "1990")."""
    lowered = strip_accents(text)
    match = re.search(r"\b(\d{1,2})[/.-](\d{1,2})[/.-]((?:19|20)\d{2})\b", lowered)
    if match:
        day, month, year = int(match.group(1)), int(match.group(2)), match.group(3)
        if month > 12 and day <= 12:
            day, month = month, day
        return f"{year}-{month:02d}-{day:02d}" if 1 <= month <= 12 and 1 <= day <= 31 else year
    match = re.search(r"\b((?:19|20)\d{2})-(\d{2})-(\d{2})\b", lowered)
    if match:
        return f"{match.group(1)}-{match.group(2)}-{match.group(3)}"
    match = re.search(r"\b(\d{1,2})\s*(?:de\s+)?([a-z]+)\.?\s*(?:de\s+|del\s+)?((?:19|20)\d{2})\b", lowered)
    if match:
        month = normalize_date(f"{match.group(2)} {match.group(3)}")[0]
        if len(month) == 7:
            return f"{month}-{int(match.group(1)):02d}"
    return normalize_date(lowered)[0]


# nombres_de_pila: nombres de pila comunes en español y en inglés (escritos a mano, sin acentos y en minúsculas).
GIVEN_NAMES = set("""jose juan luis carlos jesus antonio manuel francisco miguel angel alejandro david daniel jorge pedro
ricardo fernando roberto eduardo javier sergio rafael raul arturo alberto oscar enrique hector mario victor ramon pablo
andres diego adrian ivan gabriel cesar hugo gustavo alfredo martin ruben rodrigo emilio ernesto guillermo julio salvador
santiago sebastian mateo nicolas samuel leonardo emiliano joaquin tomas ignacio felipe gerardo armando marco marcos
alonso isaac abraham elias jaime ulises omar saul agustin benjamin bruno cristian christian kevin brandon erick erik
alan axel aaron edgar edson fabian gael ismael israel josue lorenzo moises octavio orlando patricio rene rogelio
maria ana guadalupe rosa laura patricia elena isabel carmen sofia valeria fernanda daniela andrea gabriela alejandra
paola mariana monica claudia veronica adriana lucia diana karla carolina leticia silvia teresa martha marta beatriz
norma alicia angelica sandra julia luisa margarita yolanda lorena brenda cecilia esther irene ximena regina renata
camila natalia paulina victoria alondra abril ariadna estefania jimena montserrat nayeli perla rocio susana tania
vanessa viviana wendy yesenia zaira cristina miriam araceli araceli liliana elizabeth jessica jennifer stephanie
john james robert michael william richard joseph thomas charles christopher matthew anthony mark donald steven paul
andrew joshua kenneth george timothy ronald edward jason jeffrey ryan jacob gary eric jonathan stephen larry justin
scott frank raymond gregory benjamin patrick jack dennis jerry tyler aaron henry adam nathan peter zachary kyle walter
ethan jeremy harold keith christian roger noah gerald carl terry sean austin arthur lawrence jesse dylan bryan joe
jordan billy bruce albert willie gabriel logan alan juan wayne roy ralph randy eugene vincent russell louis bobby
philip johnny mary jennifer linda elizabeth barbara susan jessica sarah karen nancy lisa betty margaret sandra ashley
kimberly emily donna michelle dorothy carol amanda melissa deborah stephanie rebecca sharon laura cynthia kathleen amy
shirley angela helen anna brenda pamela nicole emma samantha katherine christine debra rachel catherine carolyn janet
ruth maria heather diane virginia julie joyce victoria olivia kelly christina lauren joan evelyn judith megan cheryl
andrea hannah martha jacqueline frances gloria ann teresa kathryn sara janice jean alice madison doris abigail julia
judy grace denise amber marilyn beverly danielle theresa sophia marie diana brittany natalie isabella charlotte rose
alexis kayla lee""".split())


def split_name(name: str, language: str) -> tuple[str, str]:
    """Nombre de pila y apellidos: en español, los dos últimos apellidos (uno si son dos palabras); en inglés, el último.

    nombres_de_pila: con tres palabras, si la segunda es un nombre de pila común ("Juan Carlos Pérez", "John Michael
    Smith") el apellido es la última; si no ("Ana Pérez López"), las dos últimas, en cualquier idioma. Con cuatro o más,
    las dos últimas."""
    words = name.split()
    surnames = 1 if len(words) <= 2 or language == "en" else 2
    if CV_COMPONENTES["nombres_de_pila"] and len(words) >= 3:
        surnames = 2
        if len(words) == 3 and strip_accents(words[1]).strip(".") in GIVEN_NAMES:
            surnames = 1
    cut = len(words) - surnames
    while cut > 1 and words[cut - 1].lower() in NAME_PARTICLES:  # "María de la Luz ..." no; "... de la Cruz" sí
        cut -= 1
    return " ".join(words[:cut]), " ".join(words[cut:])


CREDENTIALS = re.compile(r",\s*(?:[A-Z][A-Za-z.]{1,7}|[A-Z]{2,}[a-z]?)(?:\s*[,/]?\s*(?:[A-Z][A-Za-z.]{1,7}|[A-Z]{2,}[a-z]?)){0,3}\s*$")


def name_text(text: str) -> str:
    """nombre_con_credenciales: "Ana Ruiz, MBA, PMP" -> "Ana Ruiz"."""
    text = text.strip()
    if CV_COMPONENTES["nombre_con_credenciales"]:
        text = CREDENTIALS.sub("", text).strip()
    return text


def is_name_text(text: str, min_words: int = 2, lowercase_ok: bool = False) -> bool:
    words = text.split()
    return (min_words <= len(words) <= 5 and not re.search(r"[\d@:/|,()]", text) and not has_contact_data(text)
            and not reglas.title_words(text) and not reglas.has_company_hint(text)
            and (lowercase_ok or all(w[:1].isupper() or w.lower() in NAME_PARTICLES for w in words))
            and sum(w[:1].isupper() for w in words) >= 1
            and all(re.fullmatch(r"[^\W\d_][^\W\d_'.-]*\.?", w) for w in words))


def is_name_line(line: dict) -> bool:
    return is_name_text(name_text(line["texto"]))


def name_candidates(top: list[dict], body_size: float) -> list[tuple[dict, str, list[dict]]]:
    """(renglón, texto del nombre, renglones que ocupa) de los candidatos a nombre del inicio del CV."""
    out = []
    for k, line in enumerate(top):
        big = line["tamano"] >= body_size * 1.15 or (line["negritas"] and k == 0)
        text = name_text(line["texto"])
        very_big = CV_COMPONENTES["nombre_muy_grande"] and line["tamano"] >= body_size * 1.5
        if big and is_name_text(text, lowercase_ok=very_big):
            out.append((line, text, [line]))
        if CV_COMPONENTES["nombre_en_dos_renglones"] and k + 1 < len(top) and big:
            # "ANA SOFÍA" / "RUIZ PEÑA": dos renglones seguidos, del mismo tamaño y lado, con palabras de nombre.
            other = top[k + 1]
            second = name_text(other["texto"])
            if (abs(other["tamano"] - line["tamano"]) < 0.6 and bool(other.get("barra")) == bool(line.get("barra"))
                    and 1 <= len(text.split()) <= 3 and 1 <= len(second.split()) <= 3
                    and is_name_text(text, 1, very_big) and is_name_text(second, 1, very_big)
                    and is_name_text(f"{text} {second}", 2, very_big)):
                out.append((line, f"{text} {second}", [line, other]))
    return out


def personal_data(lines: list[dict], top: list[dict], areas: list[str], body_size: float, language: str,
                  home: list[str] | None = None) -> dict:
    """lines: todas las líneas; top: las primeras del CV (y del bloque de contacto); areas: textos de las zonas de contacto;
    home: los de las secciones de contacto (ubicacion_por_trozos busca la ubicación solo ahí, no en la barra lateral)."""
    out = {"nombre": "", "apellidos": "", "titulo_profesional": "", "fecha_nacimiento": "", "edad": "", "nacionalidad": "",
           "ubicacion": "", "genero": "", "disponibilidad_reubicacion": "", "disponibilidad_viajar": "",
           "identificadores_oficiales": []}
    name_line, name_lines = None, []
    if CV_COMPONENTES["nombre_mas_grande"]:
        candidates = name_candidates(top, body_size)
        if not candidates and CV_COMPONENTES["nombre_fuera_del_inicio"]:
            # La barra lateral va primero: la línea más grande de los primeros 40 renglones, si destaca mucho.
            first = lines[:40]
            biggest = max(line["tamano"] for line in first)
            candidates = [c for c in name_candidates(first, body_size)
                          if c[0]["tamano"] >= body_size * 1.5 and c[0]["tamano"] >= biggest - 0.5]
            top = first if candidates else top
        if candidates:
            # El más grande; entre iguales, el que ocupa dos renglones (contiene al de uno).
            name_line, text, name_lines = max(candidates, key=lambda c: (c[0]["tamano"], len(c[2])))
            out["nombre"], out["apellidos"] = split_name(text, language)
    if CV_COMPONENTES["titulo_junto_al_nombre"]:
        def title_like(line: dict) -> bool:
            text = line["texto"].strip()
            return (0 < len(text.split()) <= 8 and not has_contact_data(text) and not re.search(r"\d", text)
                    and not text.endswith(".") and reglas.header_type(line, body_size) is None
                    and labeled_value(text, "|".join(LABELS.values())) is None)
        if name_line is not None:
            k = top.index(name_line)
            near = [top[m] for m in (k + len(name_lines), k - 1) if 0 <= m < len(top)]
            title = next((line for line in near if title_like(line) and line not in name_lines
                          and (reglas.title_words(line["texto"]) or line["tamano"] > body_size or line["negritas"]
                               or line["texto"].isupper())), None)
            if title is None and CV_COMPONENTES["titulo_con_palabra_de_cargo"]:
                title = next((line for line in top if line not in name_lines and title_like(line)
                              and len(line["texto"].split()) <= 6 and reglas.title_words(line["texto"])
                              and not is_name_line(line)), None)
        else:
            title = top[0] if top and title_like(top[0]) else None
        if title is not None:
            out["titulo_profesional"] = title["texto"].strip()
    if CV_COMPONENTES["ubicacion_por_trozos"]:
        # Los renglones del nombre y del título no son la ubicación.
        taken = {line["texto"].strip() for line in name_lines} | {out["titulo_profesional"]}
        areas = [text for text in areas if text.strip() not in taken]
    if CV_COMPONENTES["datos_por_etiqueta"]:
        for text in areas:
            folded = strip_accents(text)
            for field, label in LABELS.items():
                value = labeled_value(text, label)
                if value is None or field == "estado_civil":
                    continue
                if field == "fecha_nacimiento" and not out[field]:
                    out[field] = birth_date(value)
                elif field == "edad" and not out[field] and re.search(r"\d", value):
                    out[field] = value
                elif field == "genero" and not out[field]:
                    gender = strip_accents(value)
                    out[field] = ("femenino" if re.match(r"(fem|mujer|f\b)", gender) else
                                  "masculino" if re.match(r"(masc|hombre|male|m\b)", gender) else "")
                elif field in ("nacionalidad", "ubicacion") and not out[field]:
                    out[field] = value
            if not out["edad"]:
                match = re.search(r"\b(\d{2})\s*(anos|years old)\b", folded)
                if match and len(folded.split()) <= 6:
                    out["edad"] = text[match.start():match.end()]
            if re.search(r"disponibilidad (para|de) (viajar|viaje)|willing(ness)? to travel|available to travel", folded):
                out["disponibilidad_viajar"] = "no" if re.search(r"\b(sin|no)\s+disponibilidad|\bnot\b", folded) else "si"
            if re.search(r"(reubicar|reubicacion|cambio de residencia|cambiar de residencia|relocat)", folded):
                out["disponibilidad_reubicacion"] = "no" if re.search(r"\b(sin|no)\s+disponibilidad|\bnot\b", folded) else "si"
        if not out["ubicacion"]:
            places = areas
            if CV_COMPONENTES["ubicacion_por_trozos"] and home is not None:
                taken = {line["texto"].strip() for line in name_lines} | {out["titulo_profesional"]}
                places = [text for text in home if text.strip() not in taken]
            out["ubicacion"] = residence(places)
    if CV_COMPONENTES["identificadores"]:
        kinds = []
        for text in [line["texto"] for line in lines]:
            folded = strip_accents(text)
            for kind, pattern in (("CURP", r"\bcurp\b|[A-Z]{4}\d{6}[HM][A-Z]{5}[A-Z0-9]\d"),
                                  ("RFC", r"\brfc\b"), ("NSS", r"\b(nss|imss|seguro social)\b"),
                                  ("INE", r"\b(ine|ife|clave de elector)\b"), ("pasaporte", r"\b(pasaporte|passport)\b")):
                target = text if kind == "CURP" and not re.search(r"\bcurp\b", folded) else folded
                if re.search(pattern, target) and kind not in kinds and (":" in text or re.search(r"\d", text)):
                    kinds.append(kind)
        out["identificadores_oficiales"] = kinds
    return out


PLACE_AT_END = re.compile(r"(?:\b\d{5}\s*,\s*)?[A-ZÁÉÍÓÚÑ][\w.]*(?:\s[A-ZÁÉÍÓÚÑ][\w.]*){0,2}"
                          r"(?:\s*,\s*[A-ZÁÉÍÓÚÑ][\w.]*(?:\s[A-ZÁÉÍÓÚÑ][\w.]*){0,2}){1,2}\s*\.?$")


def residence(areas: list[str]) -> str:
    """La ubicación de residencia en las zonas de contacto: "Hermosillo, Sonora" (los dos últimos trozos con comas).

    ubicacion_por_trozos: se quitan del renglón el correo, los enlaces y los teléfonos, se parte en iconos, "|", "•" y
    paréntesis, y la ubicación es el "Ciudad, Estado" (o "Ciudad, Estado, País", con el código postal si va antes) con
    que termina un trozo: "☎ 662 123 4567  ⌂ Hermosillo, Sonora, México"."""
    if CV_COMPONENTES["ubicacion_por_trozos"]:
        for text in areas:
            cleaned = URL.sub(" | ", EMAIL.sub(" | ", text))
            for phone in phone_numbers(cleaned):
                cleaned = cleaned.replace(phone, " | ")
            for piece in re.split(r"[\ue000-\uf8ff|•·()~]+|\s{2,}", cleaned):
                match = PLACE_AT_END.search(piece.strip())
                if match and len(match.group().split()) <= 9:
                    return " ".join(match.group().replace(" ,", ",").split()).strip(" .")
        return ""
    ok = lambda p: p and len(p.split()) <= 3 and not re.search(r"\d", p) and p[:1].isupper()  # noqa: E731
    for text in areas:
        if has_contact_data(text) or len(text.split()) > 12:
            continue
        pieces = [p.strip(" .") for p in text.split(",")]
        if len(pieces) < 2:
            continue
        tail = pieces[-2:]
        if all(ok(p) for p in tail):
            return ", ".join(tail)
    return ""


# ---------------------------------------------------------------------------------------------------------------------
# Renglones de una sección como elementos (viñetas, renglones que continúan)
# ---------------------------------------------------------------------------------------------------------------------
NUMBERING = re.compile(r"^\(?\d{1,2}[.)]\s+(?=\D)")
MID_BULLET = re.compile(r"^[•●▪■◦‣-]")


def items_of(block: list[dict]) -> list[str]:
    """Un elemento por viñeta o renglón; un renglón que empieza con minúscula (o sin viñeta tras uno con viñeta y más
    largo) continúa el anterior.

    vinetas_en_renglon: si hay viñetas a mitad de renglón, la lista va en dos columnas: cada columna (cortada en la x de
    esas viñetas) se lee por separado."""
    if CV_COMPONENTES["vinetas_en_renglon"]:
        middle = [w["x0"] for line in block for w in line["palabras"][1:] if MID_BULLET.match(w["text"])]
        if len(middle) >= 2:
            cut = min(middle) - 5
            left = [reglas.as_line([w for w in line["palabras"] if w["x0"] < cut], line) for line in block]
            right = [reglas.as_line([w for w in line["palabras"] if w["x0"] >= cut], line) for line in block]
            return (column_items([line for line in left if line["palabras"]])
                    + column_items([line for line in right if line["palabras"]]))
    return column_items(block)


def column_items(block: list[dict]) -> list[str]:
    out, bulleted = [], False
    for line in block:
        raw = line["texto"].strip()
        is_bullet = reglas.is_bullet(raw)
        text = reglas.bullet_re().sub("", raw).strip()
        if CV_COMPONENTES["numeracion"]:
            numbered = bool(NUMBERING.match(text))
            text = NUMBERING.sub("", text)
            is_bullet = is_bullet or numbered
        if not text:
            continue
        continues = out and (text[:1].islower() or (bulleted and not is_bullet
                                                     and line["palabras"][0]["x0"] > previous_x + reglas.INDENT / 2))
        if continues:
            out[-1] += " " + text
        else:
            out.append(text)
            bulleted = is_bullet
            previous_x = line["palabras"][0]["x0"]
    return out


# ---------------------------------------------------------------------------------------------------------------------
# 5. Educación
# ---------------------------------------------------------------------------------------------------------------------
LEVELS = [  # (nivel, palabras del grado), del más alto al más bajo; sobre el texto sin acentos y en minúsculas
    ("doctorado", r"doctorado|doctorate|doctor of|doctor en|ph\.? ?d\.?|d\.? ?sc"),
    ("maestria", r"maestria|master'?s?|mba|m\.b\.a|m\.? ?s\.? ?c?|m\.? ?a|m\.? ?ed|m\.? ?eng|msc|mph|mpa|magister"),
    ("especialidad", r"especialidad|especializacion"),
    ("licenciatura", r"licenciatura|licenciad[oa]|lic|ingenieria|ingenier[oa]|ing|bachelor'?s?|bachelors|b\.? ?s\.? ?c?|"
                     r"b\.? ?a|b\.? ?b\.? ?a|b\.? ?ed|b\.? ?com|b\.? ?tech|b\.? ?e|bfa|b\.? ?f\.? ?a|b\.? ?p\.? ?s|"
                     r"undergraduate|arquitectura|contador publico|medico cirujano"),
    ("tecnico", r"tecnico superior|t\.?s\.?u|associate'?s?|associates|a\.? ?a\.? ?s|a\.? ?a|a\.? ?s|technical degree|"
                r"carrera tecnica|tecnico en|tecnico"),
    ("bachillerato", r"bachillerato|preparatoria|prepa|high school|g\.?e\.?d|cbtis|cetis|conalep|cecyt|cbta|cetmar|"
                     r"colegio de bachilleres|cobach|secondary school"),
    ("secundaria", r"secundaria|middle school|junior high"),
]
LEVEL_RE = [(level, re.compile(rf"(?<![\w'])(?:{words})(?![\w'])")) for level, words in LEVELS]
DEGREE_START = re.compile(rf"^(?:{'|'.join(words for _, words in LEVELS)}|diploma|degree|carrera|grado|titulo|"
                          r"certificate|certificado)(?![\w'])")
INSTITUTION = re.compile(r"\b(universidad|university|univ\.?|universitario|college|institute|instituto|institut|"
                         r"tecnologico|politecnico|polytechnic|school|escuela|academy|academia|colegio|facultad|"
                         r"centro universitario|centro de estudios|preparatoria|cbtis|cetis|conalep|cecyt|cbta|cobach|"
                         r"high school|unam|ipn|itesm|tec de monterrey|uabc|unison|udg|uanl|buap|uady)\b")
COURSE = re.compile(r"\b(curso|cursos|course|courses|diplomado|taller|workshop|bootcamp|certificate|"
                    r"certificates|certification|certifications|certificacion|certificado|seminar|seminario|"
                    r"training)\b")


def level_of(degree: str, institution: str = "") -> str:
    text = strip_accents(degree)
    place = strip_accents(institution)
    if (CV_COMPONENTES["bachillerato_tecnico"] and re.search(r"\b(cbtis|cetis|conalep|cecyt|cbta|cetmar|preparatoria|"
                                                             r"bachilleres|bachillerato)\b", place + " " + text)
            and not any(pattern.search(text) for level, pattern in LEVEL_RE[:3])):
        # "Técnico en Programación" del CBTIS: bachillerato técnico (la carrera técnica es la especialidad).
        return "bachillerato"
    for level, pattern in LEVEL_RE:
        if pattern.search(text):
            return level
    if re.search(r"preparatoria|bachilleres|high school|cbtis|cetis|conalep|cecyt|cobach", place):
        return "bachillerato"
    if re.search(r"secundaria|middle school", place):
        return "secundaria"
    if re.search(r"universidad|university|college|tecnologico|politecnico|instituto", place):
        return "licenciatura"
    return "otro"


def is_degree(text: str) -> bool:
    return bool(DEGREE_START.match(strip_accents(text).strip(" •-–:"))) or any(
        level in ("doctorado", "maestria", "especialidad", "licenciatura", "bachillerato", "secundaria")
        and pattern.search(strip_accents(text)) for level, pattern in LEVEL_RE[:4] + LEVEL_RE[5:])


def is_course(text: str) -> bool:
    folded = strip_accents(text)
    return bool(COURSE.search(folded)) and not any(pattern.search(folded) for _, pattern in LEVEL_RE)


def date_spans(text: str) -> list[tuple[int, int]]:
    lowered = text.lower()
    spans = [m.span() for m in _DATE_IN_RANGE.finditer(lowered)] + [m.span() for m in _PRESENT_IN_RANGE.finditer(lowered)]
    return sorted(spans)


def without_dates(text: str) -> tuple[str, str]:
    """(texto sin las fechas, texto de las fechas: de la primera a la última)."""
    spans = date_spans(text)
    if not spans:
        return text, ""
    start, end = spans[0][0], spans[-1][1]
    before = re.sub(r"\b(desde|de|del|from|since|graduated|graduado|egresado)\s*$", "", text[:start].rstrip(), flags=re.I)
    before, after = before.rstrip(" ,(–-"), text[end:].lstrip(" ,)–-")
    # Una coma donde estaban las fechas, para no pegar lo de antes con lo de después.
    return (f"{before} , {after}" if before and after else before or after).strip(), text[start:end].strip()


# Palabras de áreas de estudio: la institución no se extiende hacia atrás sobre ellas ("Strategic Communications | Elon
# University"), salvo la que va pegada a la palabra de institución ("California Culinary Academy").
FIELD_WORDS = set("""business management administration administracion communications communication comunicacion science
sciences ciencias arts artes engineering ingenieria education educacion accounting contabilidad finance finanzas marketing
mercadotecnia psychology psicologia nursing enfermeria technology tecnologia design diseno studies economics economia
biology biologia chemistry quimica mathematics matematicas criminal justice health salud information informatica computer
computacion computing systems sistemas human resources industrial mechanical mecanica electrical electrica civil sociology
sociologia history historia english political public social work international culinary medicine medicina law derecho
music musica journalism physics fisica general nutrition nutricion hospitality tourism turismo architecture arquitectura
graphic liberal fine applied theology religion agriculture agronomia environmental ambiental aviation kinesiology
philosophy filosofia anthropology geography statistics estadistica software electronics electronica data datos minor major
concentration emphasis affairs applications maths math government policy relations development sustainable
gerontology cosmetology counseling theater theatre dance film media studio""".split())
CONNECTORS = {"of", "de", "del", "la", "las", "los", "el", "y", "and", "at", "for", "in", "en", "the", "&"}
SEPARATOR_TOKENS = {"－", "|", "-", "–", "—", ",", ":", ";", "/"}


def split_institution(text: str) -> tuple[str, str, str, str]:
    """(antes de la institución, la institución, el lugar, lo que sigue) de un renglón de un estudio:
    "Bachelor of Arts : Finance University of Maryland - City , State GPA 3.5" ->
    ("Bachelor of Arts : Finance", "University of Maryland", "City , State", "GPA 3.5")."""
    text = text.replace("ï¼\u200b", " － ").replace("ï¼", " － ").replace("\u200b", "")
    text = re.sub(r"\s*([,:|－])\s*", r" \1 ", text)
    words = text.split()
    folded = [strip_accents(w).strip(".") for w in words]
    match = next((m for m in INSTITUTION.finditer(" ".join(folded))
                  if not (m.group() == "high school"
                          and re.match(r"\s*(diploma|graduate|equivalen|degree|ged)", " ".join(folded)[m.end():]))), None)
    if not match or not CV_COMPONENTES["grado_institucion"]:
        before, place, after = split_place(words)
        return before, "", place, after
    # Las palabras que ocupa la palabra de institución ("High School" son dos).
    offsets, position = [], 0
    for w in folded:
        offsets.append(position)
        position += len(w) + 1
    first = max(n for n, s in enumerate(offsets) if s <= match.start())
    last = max(n for n, s in enumerate(offsets) if s < match.end())
    keyword_first = last + 1 < len(words) and folded[last + 1] in CONNECTORS - {"&", "and", "y"}
    # Hacia atrás: palabras con mayúscula, hasta un signo, una palabra de grado o un área de estudio.
    start, taken = first, 0
    while start > 0 and taken < 3:
        word, key = words[start - 1], folded[start - 1]
        if word in SEPARATOR_TOKENS or word.endswith((",", ":")) or not (word[:1].isupper() or key in ("the",)):
            break
        if is_degree(word) or (key in FIELD_WORDS and (keyword_first or start != first)):
            break
        start, taken = start - 1, taken + 1
    # Hacia adelante: "University of North Florida", hasta un signo, un grado, un lugar o una minúscula que no conecta.
    end = last + 1
    while end < len(words):
        word, key = words[end], folded[end]
        if word in SEPARATOR_TOKENS or degree_at(words, end) or key in ("city",):
            break
        if (not word[:1].isupper() and key not in CONNECTORS) or re.search(r"\d", word) or end - last > 6:
            break
        if word.endswith((",", ":")):
            end += 1
            break
        end += 1
    while end > last + 1 and folded[end - 1] in CONNECTORS:
        end -= 1
    institution = " ".join(words[start:end]).strip(" ,:")
    before = " ".join(words[:start]).strip(" ,:－|-–—")
    _, place, after = split_place(words[end:])
    return before, institution, place, after


def degree_at(words: list[str], n: int) -> bool:
    """Un grado empieza en la palabra n ("High School Diploma", "Bachelor of Science"; no "High School" a secas)."""
    head = strip_accents(" ".join(words[n:n + 3]))
    if re.match(r"high school\b", head) and not re.match(r"high school (diploma|graduate|equivalen|degree)", head):
        return False
    return is_degree(words[n]) or bool(DEGREE_START.match(head))


def repeated_specialty(text: str, next_line: str = "") -> tuple[str, str, str] | None:
    """especialidad_repetida: "Bachelor of Arts : Elementary Education University of North Florida Elementary Education"
    -> ("Bachelor of Arts", "Elementary Education", "University of North Florida"). La especialidad va después de los dos
    puntos y se repite al final del renglón o al inicio del siguiente; lo de en medio es la institución (y el lugar)."""
    head, colon, tail = text.partition(":")
    if not colon or not is_degree(head.strip()):
        return None
    words = tail.split()
    for size in range(min(len(words) // 2, 6), 0, -1):
        if [w.lower() for w in words[:size]] == [w.lower() for w in words[-size:]]:
            return head.strip(" ,"), " ".join(words[:size]).strip(" ,"), " ".join(words[size:-size]).strip(" ,")
    following = next_line.split()
    for size in range(min(len(words) - 1, 6), 0, -1):
        if following[:size] and [w.lower().strip(",") for w in words[:size]] == [w.lower().strip(",") for w in following[:size]]:
            return head.strip(" ,"), " ".join(words[:size]).strip(" ,"), " ".join(words[size:]).strip(" ,")
    return None


def split_place(words: list[str]) -> tuple[str, str, str]:
    """(antes, lugar, después): el lugar va después de un separador ("－ City , State") o es "Ciudad , Estado"."""
    text = " ".join(words)
    match = re.search(r"(?:^|\s)(?:[－|–—-]\s+)?(?P<lugar>[A-ZÁÉÍÓÚÑ][\w.]*(?: [A-ZÁÉÍÓÚÑ][\w.]*){0,2} , "
                      r"[A-ZÁÉÍÓÚÑ][\w.]*(?: [A-ZÁÉÍÓÚÑ][\w.]*)?(?: , [A-ZÁÉÍÓÚÑ][\w.]*(?: [A-ZÁÉÍÓÚÑ][\w.]*)?)?)", text)
    if match and not INSTITUTION.search(strip_accents(match.group("lugar"))) and not FIELD_WORDS & set(
            strip_accents(match.group("lugar")).replace(",", " ").split()):
        return (text[:match.start()].strip(" ,:－|-–—"), " ".join(match.group("lugar").replace(" , ", ", ").split()),
                text[match.end():].strip(" ,:－|-–—"))
    match = re.match(r"^\s*[－|–—-]\s+(?P<lugar>[^－|–—]+)", text)
    if match and len(match.group("lugar").split()) <= 4:
        return "", match.group("lugar").strip(" ,"), text[match.end():].strip(" ,:－|-–—")
    return text.strip(" ,:－|-–—"), "", ""


def education_entries(block: list[dict]) -> list[list[dict]]:
    """Los renglones de cada estudio de una sección de educación."""
    entries = []
    state = None  # qué tiene el estudio abierto
    for line in block:
        text = reglas.bullet_re().sub("", line["texto"]).strip()
        if not text:
            continue
        rest, dates = without_dates(text)
        folded = strip_accents(rest)
        # Un curso abre un estudio solo si el renglón empieza como un título (con mayúscula, corto y sin palabras de
        # descripción): "Coursework in Business..." o "requisite coursework" son descripción del estudio de arriba.
        course = (is_course(rest) and rest[:1].isupper() and len(rest.split()) <= 12
                  and not DESCRIPTION_WORDS.search(folded))
        degree = is_degree(rest) or course
        institution = bool(INSTITUTION.search(folded))
        only_date = bool(dates) and not rest.strip(" ,.-–:")
        start = (state is None or (degree and state["grado"]) or (institution and not degree and state["institucion"])
                 or (only_date and state["fechas"] and (state["grado"] or state["institucion"])))
        if start:
            entries.append([line])
            state = {"grado": degree, "institucion": institution, "fechas": bool(dates)}
        else:
            entries[-1].append(line)
            state["grado"] |= degree
            state["institucion"] |= institution
            state["fechas"] |= bool(dates)
    return entries


DESCRIPTION_WORDS = re.compile(r"\b(gpa|promedio|average|tesis|thesis|honors|honours|dean|cum laude|magna|summa|"
                               r"materias|coursework|relevant|beca|scholarship|member|miembro|graduated|titulad[oa]|"
                               r"egresad[oa]|cedula)\b")


def education_item(entry: list[dict]) -> dict:
    """Los campos de un estudio a partir de sus renglones."""
    texts = [reglas.bullet_re().sub("", line["texto"]).strip() for line in entry]
    degree, specialty, institution, place, date_text, description = "", "", "", "", "", []
    for n, text in enumerate(texts):
        rest, dates = without_dates(text)
        date_text = date_text or dates
        rest = rest.strip(" ,.;")
        if not rest:
            continue
        repeated = (repeated_specialty(rest, texts[n + 1] if n + 1 < len(texts) else "")
                    if CV_COMPONENTES["especialidad_repetida"] and not degree else None)
        if repeated:
            degree, specialty, rest = repeated
        if CV_COMPONENTES["grado_institucion"]:
            before, inst, where, after = split_institution(rest)
        else:
            before, inst, where, after = rest, "", "", ""
        place = place or where
        if inst and not institution:
            institution = inst
        elif inst:
            before = " ".join(filter(None, [before, inst]))
        # "Mumbai University , Bachelors of Commerce : Accounting": el grado puede ir después de la institución.
        pieces = [before, after] if not (after and is_degree(after) and not is_degree(before)) else [after, before]
        for piece in filter(None, (p.strip(" ,:") for p in pieces)):
            folded = strip_accents(piece)
            if not degree and (is_degree(piece) or is_course(piece)
                               or (len(piece.split()) <= 8 and not DESCRIPTION_WORDS.search(folded) and n <= 1)):
                head, colon, tail = piece.partition(":")
                degree, specialty = (head.strip(" ,"), tail.strip(" ,")) if colon else (piece.strip(" ,"), "")
            else:
                description.append(piece)
    if CV_COMPONENTES["especialidad_repetida"] and institution:
        # "Communications Spanish Ithaca College" y abajo "Communications Spanish Cum Laude": las palabras de antes de la
        # institución que el CV repite en otro renglón son la especialidad.
        words = institution.split()
        later = [strip_accents(t) for t in texts[1:]]
        for m in range(len(words) - 1, 0, -1):
            head = strip_accents(" ".join(words[:m]))
            if any(t.startswith(head) for t in later) and not INSTITUTION.search(head):
                specialty = specialty or " ".join(words[:m])
                institution = " ".join(words[m:])
                break
    if specialty and institution:
        # "University of Tampa Psychology/ Government ...": la institución termina donde se repite la especialidad.
        position = institution.lower().rfind(specialty.lower())
        if position > 0 and not re.search(r"\b(of|de|del|in|en)\s*$", institution[:position], re.I):
            description.insert(0, institution[position + len(specialty):].strip())
            institution = institution[:position].strip(" ,")
    if specialty and CV_COMPONENTES["especialidad_repetida"]:
        # La especialidad repetida en su propio renglón ("Finance") no es descripción.
        folded_specialty = strip_accents(specialty)
        description = [d[len(specialty):].strip() if strip_accents(d).startswith(folded_specialty) else d for d in description]
    begin, finish, current = "", "", False
    parsed = parse_range(date_text) if date_text else None
    if parsed:
        if parsed["rol"] == "rango":
            begin, finish = parsed["fechas"][0], parsed["fechas"][-1]
        elif parsed["rol"] == "inicio":
            begin, current = parsed["fechas"][0], parsed["actual"]
        else:
            finish = parsed["fechas"][0]  # una sola fecha en un estudio es la de término
    folded = strip_accents(" ".join(texts))
    current = current or bool(re.search(r"\b(en curso|cursando|actualidad|presente|present|current|in progress)\b", folded))
    status = ("inconcluso" if re.search(r"\b(trunca|trunco|inconclus|sin terminar|incomplet)", folded)
              else "en_curso" if current else "concluido" if (finish or begin) else "")
    return {"institucion": institution, "titulo": degree, "nivel": level_of(degree, institution), "especialidad": specialty,
            "ubicacion": place, "fechas_texto": date_text, "inicio": begin, "fin": "" if current else finish,
            "actual": current, "estado": status, "descripcion": "\n".join(d for d in description if d)}


def education(block: list[dict]) -> tuple[list[dict], list[dict]]:
    """(estudios, cursos) de una sección de educación."""
    studies, courses = [], []
    for entry in education_entries(block):
        item = education_item(entry)
        if not (item["titulo"] or item["institucion"]):
            if studies and item["descripcion"]:
                studies[-1]["descripcion"] = "\n".join(filter(None, [studies[-1]["descripcion"], item["descripcion"]]))
            continue
        if CV_COMPONENTES["cursos_a_certificaciones"] and is_course(item["titulo"]):
            courses.append(course_item(item["titulo"], item["institucion"], item["fechas_texto"], kind_hint="",
                                       description=item["descripcion"]))
        else:
            studies.append(item)
    return studies, courses


# ---------------------------------------------------------------------------------------------------------------------
# 6. Certificaciones
# ---------------------------------------------------------------------------------------------------------------------
ISSUERS = re.compile(r"\b(coursera|udemy|platzi|edx|linkedin|google|microsoft|cisco|oracle|aws|amazon|ibm|comptia|pmi|"
                     r"scrum|axelos|itil|sap|adobe|autodesk|meta|hubspot|salesforce|red cross|cruz roja|american heart|"
                     r"universidad|university|instituto|institute|college|academy|academia|escuela|school|conocer|"
                     r"secretaria|camara|colegio|asociacion|association|council|consejo)\b")


def course_item(text: str, issuer: str = "", date_text: str = "", kind_hint: str = "", description: str = "") -> dict:
    match = re.match(r"^(?P<emisor>[^()]{2,60}?)\s*\(\s*(?P<anio>(?:19|20)\d{2})\s*\)\s*[-–:,]?\s*(?P<nombre>\S.*)$", text)
    if (CV_COMPONENTES["emisor_con_anio"] and match and not issuer and len(match.group("emisor").split()) <= 6
            and len(match.group("nombre").split()) >= 2):
        # "CANACINTRA (2019) Curso de soldadura": el emisor, el año y el nombre.
        text, issuer, date_text = match.group("nombre"), match.group("emisor"), date_text or match.group("anio")
    rest, dates = without_dates(text)
    date_text = date_text or dates
    if not issuer:
        parts = re.split(r"\s+[-–—|]\s+|\s*\|\s*", rest, maxsplit=1)
        if len(parts) == 2 and ISSUERS.search(strip_accents(parts[1])):
            rest, issuer = parts
        elif len(parts) == 2 and ISSUERS.search(strip_accents(parts[0])) and not ISSUERS.search(strip_accents(parts[1])):
            issuer, rest = parts
        else:
            match = re.search(r",\s*(?P<emisor>[^,]+)$", rest)
            if match and ISSUERS.search(strip_accents(match.group("emisor"))):
                rest, issuer = rest[:match.start()], match.group("emisor")
    folded = strip_accents(rest)
    kind = ("diplomado" if "diplomado" in folded else "taller" if re.search(r"\b(taller|workshop)\b", folded)
            else "certificacion" if re.search(r"certifica|certified|certificate|license|licencia", folded)
            else "curso" if re.search(r"\b(curso|course|bootcamp|training|capacitacion|seminar|seminario)\b", folded)
            else kind_hint or "otro")
    parsed = parse_range(date_text) if date_text else None
    date = parsed["fechas"][-1] if parsed and parsed["fechas"] else ""
    return {"tipo": kind, "nombre": rest.strip(" ,.-–:"), "emisor": issuer.strip(" ,.-–:"), "fechas_texto": date_text,
            "fecha": date, "descripcion": description}


def section_kind_hint(header: str) -> str:
    folded = plain(header)
    if re.search(r"\b(cursos|courses|capacitacion|training|formacion complementaria)\b", folded):
        return "curso"
    if re.search(r"\b(certific|licencias|licenses|certificados)", folded):
        return "certificacion"
    if "diplomado" in folded:
        return "diplomado"
    return ""


# ---------------------------------------------------------------------------------------------------------------------
# 7. Idiomas
# ---------------------------------------------------------------------------------------------------------------------
LANGUAGE_WORDS = {
    "ingles": "Inglés", "english": "Inglés", "espanol": "Español", "spanish": "Español", "castellano": "Español",
    "frances": "Francés", "french": "Francés", "aleman": "Alemán", "german": "Alemán", "portugues": "Portugués",
    "portuguese": "Portugués", "italiano": "Italiano", "italian": "Italiano", "chino": "Chino", "chinese": "Chino",
    "mandarin": "Chino", "japones": "Japonés", "japanese": "Japonés", "coreano": "Coreano", "korean": "Coreano",
    "ruso": "Ruso", "russian": "Ruso", "arabe": "Árabe", "arabic": "Árabe", "hindi": "Hindi", "urdu": "Urdu",
    "tagalog": "Tagalo", "vietnamese": "Vietnamita", "polish": "Polaco", "greek": "Griego", "hebrew": "Hebreo",
    "turkish": "Turco", "dutch": "Neerlandés", "catalan": "Catalán", "cantonese": "Cantonés", "farsi": "Persa",
    "persian": "Persa", "swedish": "Sueco", "creole": "Criollo", "bengali": "Bengalí", "punjabi": "Panyabí",
    "gujarati": "Guyaratí", "tamil": "Tamil", "telugu": "Telugu", "romanian": "Rumano", "ukrainian": "Ucraniano",
    "czech": "Checo", "hungarian": "Húngaro", "thai": "Tailandés", "nahuatl": "Náhuatl", "latin": "Latín",
    "asl": "Lengua de señas", "lsm": "Lengua de señas",
}
CEFR_WORDS = [  # (nivel, palabras), las frases largas primero
    ("B2", r"intermedio[ -]alto|upper[ -]intermediate|intermediate[ -]high|high[ -]intermediate"),
    ("nativo", r"nativo|nativa|native|lengua materna|materno|materna|mother tongue|first language"),
    ("C2", r"fluido|fluida|fluent|fluency|proficient|full professional|bilingue|bilingual|dominio total"),
    ("C1", r"avanzado|avanzada|advanced|professional working|profesional"),
    ("B1", r"intermedio|intermedia|intermediate|conversacional|conversational"),
    ("A2", r"basico|basica|basic|elemental|elementary|principiante|beginner"),
]
CEFR_ORDER = ["A1", "A2", "B1", "B2", "C1", "C2", "nativo"]


def cefr(level_text: str) -> str:
    """El nivel MCER de un texto de nivel, con la tabla del prompt; con varios niveles, el más bajo."""
    folded = strip_accents(level_text)
    explicit = re.findall(r"\b([abc][12])\b", folded)
    if explicit:
        return min((x.upper() for x in explicit), key=CEFR_ORDER.index)
    found = []
    for level, words in CEFR_WORDS:
        if re.search(rf"\b(?:{words})\b", folded):
            found.append(level)
            folded = re.sub(rf"\b(?:{words})\b", " ", folded)
    return min(found, key=CEFR_ORDER.index) if found else ""


def languages(texts: list[str]) -> list[dict]:
    """Los idiomas de unos renglones: el nombre del idioma y el texto de nivel que le sigue (hasta el siguiente idioma)."""
    joined = " | ".join(texts)
    folded = strip_accents(joined)
    hits = [(m.start(), m.end(), LANGUAGE_WORDS[m.group()]) for m in re.finditer(r"[a-z]+", folded)
            if m.group() in LANGUAGE_WORDS]
    out, seen = [], set()
    for n, (start, end, name) in enumerate(hits):
        if name in seen:
            continue
        seen.add(name)
        stop = hits[n + 1][0] if n + 1 < len(hits) else len(joined)
        level = joined[end:stop]
        level = re.split(r"\s\|\s(?=.*\|)|[.;]", level)[0] if "|" in level else re.split(r"[.;]", level)[0]
        level = " ".join(level.replace("|", " ").split()).strip(" :-–—,()/y&").strip()
        if level.lower() in ("and", "y", "e") or len(level.split()) > 8:
            level = ""
        if not level:  # "Fluent in English and Arabic": el nivel va antes
            first = n
            if CV_COMPONENTES["idioma_con_nivel"]:
                # El nivel de "Arabic" también va antes de "English": la cadena de idiomas unidos por "and", "y", "/",
                # "-" o comas empieza en el primero.
                while first > 0 and re.fullmatch(r"[\s,/&()\-–]*(?:and|y|e)?[\s,/&()\-–]*",
                                                 folded[hits[first - 1][1]:hits[first][0]]):
                    first -= 1
            lead = joined[:hits[first][0]].split("|")[-1]
            if cefr(lead):
                level = " ".join(lead.split()).strip(" :-–—,(")
                level = re.sub(r"\b(in|en|and|y)\s*$", "", level, flags=re.I).strip()
        out.append({"idioma": language_name(name), "nivel_texto": level,
                    "nivel_mcer": cefr(level) if CV_COMPONENTES["nivel_mcer"] else ""})
    return out


def has_language(text: str) -> bool:
    return any(word in LANGUAGE_WORDS for word in re.findall(r"[a-z]+", strip_accents(text)))


def leveled_languages(block: list[dict]) -> list[dict]:
    """idioma_con_nivel: los trozos cortos (hasta siete palabras, entre celdas, iconos, "|", "•" o ";") con un idioma y un
    nivel: "Inglés: Avanzado", "English - Fluent", "Francés 60%"."""
    out = []
    for line in block:
        for cell in reglas.cells(line):
            text = reglas.bullet_re().sub("", " ".join(w["text"] for w in cell))
            for piece in re.split(r"[|•·;-]", text):
                # El trozo entero, o sus partes entre comas y puntos, o entre guiones: "100% English/Spanish. With...",
                # "Inglés: Intermedio (lectura y escritura) - Certificación en curso".
                for candidate in [piece] + re.split(r"[.,]", piece) + re.split(r"\s[-–—]\s", piece):
                    size = len(candidate.split())
                    if not size or not has_language(candidate):
                        continue
                    leveled = size <= 7 and (cefr(candidate) or re.search(r"\d{1,3}\s?%", candidate))
                    # "Language Arts" o "English Language Learners" son materias, no idiomas que la persona habla.
                    named = size <= 12 and re.search(r"\b(idiomas?|hablo|domino|speaks?|spoken)\b",
                                                     strip_accents(candidate))
                    if leveled or named:
                        out += [item for item in languages([candidate.strip()])
                                if item["idioma"] not in {x["idioma"] for x in out}]
                        break
    return out


def unlabeled_summary(block: list[dict]) -> str:
    """resumen_sin_encabezado: el primer párrafo del bloque inicial (de cada lado de la barra lateral, en orden): dos
    renglones de prosa seguidos o más (seis palabras o más cada uno, sin datos de contacto ni viñetas), 25 palabras o más."""
    runs, current = [], {False: [], True: []}
    for line in block:
        side = bool(line.get("barra"))
        text = line["texto"].strip()
        prose = (len(text.split()) >= 6 and not has_contact_data(text) and not reglas.is_bullet(text)
                 and labeled_value(text, "|".join(LABELS.values())) is None)
        run = current[side]
        if prose and (not run or abs(line["tamano"] - run[-1]["tamano"]) < 0.6):
            run.append(line)
            continue
        if run:
            runs.append(run)
        current[side] = [line] if prose else []
    runs += [run for run in current.values() if run]
    for run in sorted(runs, key=lambda r: block.index(r[0])):
        if len(run) >= 2 and sum(len(line["texto"].split()) for line in run) >= 25:
            return "\n".join(line["texto"].strip() for line in run)
    return ""


# ---------------------------------------------------------------------------------------------------------------------
# 8. Habilidades
# ---------------------------------------------------------------------------------------------------------------------
SKILL_LEVEL = re.compile(r"\s*[(\-–:]\s*(?P<nivel>(?:b[aá]sico|intermedio|avanzado|experto|basic|intermediate|advanced|expert|"
                         r"nativo|native|\d{1,3}\s?%|\d+\s*(?:años|years?)|\d/\d)[^)]*)\)?\s*$", re.IGNORECASE)
TECH_LABEL = re.compile(r"^\s*(tecnolog[ií]as?|herramientas|technologies|tools|tech stack|stack|software|lenguajes|"
                        r"languages|frameworks|entorno)\s*(?:utilizad[ao]s|usad[ao]s|used)?\s*:\s*", re.IGNORECASE)
# Léxico de categorías, escrito a mano con las categorías del prompt; términos separados por comas (pueden tener
# espacios: "ciencia de datos" es un término). Sin acentos y en minúsculas.
SKILL_CATEGORIES = {
    "lenguaje_programacion": "python, java, javascript, typescript, c, c++, c#, csharp, php, ruby, go, golang, rust, "
                             "kotlin, swift, scala, r, matlab, sql, pl/sql, t-sql, tsql, plsql, html, html5, css, css3, "
                             "bash, shell, shell scripting, powershell, perl, dart, vba, cobol, fortran, visual basic, "
                             "vb.net, xml, json, yaml, lua, julia, groovy, assembly, ensamblador, abap, apex, solidity, "
                             "objective-c, elixir, haskell, clojure, f#, sas, latex, markdown",
    "framework_frontend": "react, react.js, reactjs, angular, angularjs, vue, vue.js, vuejs, svelte, next.js, nextjs, "
                          "nuxt, nuxt.js, bootstrap, tailwind, tailwindcss, tailwind css, sass, scss, less, jquery, redux, "
                          "material ui, material-ui, mui, ember, backbone, chakra ui, styled components, webpack, vite, "
                          "babel, gatsby, astro, remix, three.js, d3, d3.js, chart.js, responsive design, diseno "
                          "responsivo, diseno responsive, pwa, ajax, jsx, web components, blazor, razor, thymeleaf, "
                          "handlebars, primefaces, frontend, front-end, front end",
    "framework_backend": "django, django rest framework, drf, flask, fastapi, spring, spring boot, spring framework, "
                         ".net, .net core, asp.net, asp.net core, asp.net mvc, node, node.js, nodejs, express, "
                         "express.js, expressjs, nestjs, nest.js, laravel, symfony, codeigniter, rails, ruby on rails, "
                         "rest, restful, api rest, rest api, rest apis, restful apis, apis rest, graphql, "
                         "microservicios, microservices, arquitectura de microservicios, soap, grpc, hibernate, "
                         "entity framework, jpa, jwt, oauth, oauth2, websockets, mvc, orm, sequelize, prisma, typeorm, "
                         "mongoose, celery, rabbitmq, kafka, apache kafka, nginx, tomcat, serverless, "
                         "backend, back-end, back end, web services, servicios web, servicios rest, quarkus, "
                         "deno, socket.io, linq",
    "base_datos": "mysql, postgresql, postgres, mongodb, oracle, oracle database, sql server, microsoft sql server, "
                  "mssql, sqlite, redis, mariadb, cassandra, dynamodb, elasticsearch, firebird, db2, neo4j, "
                  "bases de datos, base de datos, databases, database, access, microsoft access, ms access, "
                  "bases de datos relacionales, bases de datos no relacionales, nosql, snowflake, bigquery, "
                  "redshift, supabase, cosmos db, couchdb, influxdb, teradata, informix, sybase, "
                  "modelado de datos, data modeling, data warehouse, data warehousing",
    "herramienta_software": "excel, microsoft excel, ms excel, excel avanzado, advanced excel, word, microsoft word, "
                            "powerpoint, outlook, office, microsoft office, ms office, office 365, microsoft 365, "
                            "paqueteria office, paqueteria de office, sap, sap erp, sap hana, autocad, revit, "
                            "solidworks, photoshop, illustrator, indesign, figma, jira, trello, postman, visual studio, "
                            "vs code, vscode, visual studio code, tableau, power bi, powerbi, sharepoint, quickbooks, "
                            "salesforce, hubspot, canva, premiere, premiere pro, after effects, sketchup, "
                            "ms project, microsoft project, visio, zoom, slack, notion, confluence, wordpress, erp, "
                            "crm, contpaq, contpaqi, aspel, aspel coi, aspel noi, aspel sae, nomipaq, sketch, blender, "
                            "unity, unreal, unreal engine, google workspace, google sheets, google docs, google drive, "
                            "gmail, teams, microsoft teams, onedrive, dropbox, asana, monday, clickup, miro, airtable, "
                            "zapier, looker, looker studio, google analytics, google ads, metabase, qlik, qlik sense, "
                            "alteryx, knime, netsuite, odoo, dynamics, dynamics 365, zendesk, freshdesk, acrobat, "
                            "adobe acrobat, lightroom, adobe xd, coreldraw, corel draw, civil 3d, autocad civil 3d, "
                            "3ds max, maya, cinema 4d, lumion, archicad, primavera, primavera p6, opus, neodata, arcgis, "
                            "qgis, minitab, labview, docker, kubernetes, jenkins, terraform, ansible, ci/cd, "
                            "github actions, gitlab ci, intellij, intellij idea, eclipse, netbeans, android studio, "
                            "xcode, pycharm, jupyter, jupyter notebook, anaconda, notepad++, putty, wireshark, "
                            "vmware, virtualbox, adobe creative suite, adobe creative cloud, suite adobe, mailchimp, "
                            "shopify, woocommerce, magento, moodle, kanban, scrum, agile, metodologias agiles, "
                            "power apps, power automate, ssis, ssrs, talend, pentaho, airflow, dbt, ofimatica, "
                            "google suite, g suite, keynote, final cut, final cut pro, davinci resolve, audition, "
                            "autodesk, inventor, catia, ansys, etabs, sap2000, staad pro, navisworks, bim, simulink",
    "nube": "aws, amazon web services, azure, microsoft azure, gcp, google cloud, google cloud platform, firebase, "
            "heroku, digitalocean, digital ocean, vercel, netlify, cloud, cloud computing, computo en la nube, "
            "lambda, aws lambda, s3, aws s3, ec2, aws ec2, cloudformation, cloudflare, oracle cloud, ibm cloud, "
            "azure devops, app engine, cloud run, ecs, eks, rds, aws rds, sns, sqs, cloudwatch",
    "control_versiones": "git, github, gitlab, bitbucket, svn, subversion, mercurial, git/github, "
                         "control de versiones, version control, tortoisesvn, sourcetree, github desktop",
    "sistema_operativo": "windows, windows server, linux, macos, mac os, ubuntu, unix, debian, centos, red hat, "
                         "redhat, fedora, ios, android, os x, sistemas operativos, operating systems, kali linux, "
                         "windows 10, windows 11",
    "movil": "android sdk, jetpack compose, retrofit, hilt, room, flutter, react native, swiftui, xamarin, ionic, "
             "kotlin multiplatform, desarrollo movil, mobile development, android development, ios development, "
             "dagger, dagger hilt, coroutines, kotlin coroutines, livedata, viewmodel, mvvm, uikit, cocoapods, "
             "expo, google play console, app store connect, android jetpack, jetpack",
    "ia": "machine learning, aprendizaje automatico, deep learning, aprendizaje profundo, inteligencia artificial, ia, "
          "ai, tensorflow, pytorch, keras, scikit-learn, scikit learn, sklearn, pandas, numpy, scipy, nlp, "
          "procesamiento de lenguaje natural, natural language processing, llm, llms, chatgpt, openai, "
          "data science, ciencia de datos, computer vision, vision por computadora, vision computacional, opencv, "
          "langchain, regression, regresion, regresion lineal, linear regression, logistic regression, "
          "regresion logistica, classification, clasificacion, clustering, forecasting, pronosticos, time series, "
          "series de tiempo, series temporales, feature engineering, statistical modeling, modelado estadistico, "
          "data mining, mineria de datos, big data, spark, apache spark, pyspark, hadoop, xgboost, lightgbm, "
          "random forest, neural networks, redes neuronales, transformers, hugging face, huggingface, "
          "generative ai, ia generativa, genai, prompt engineering, rag, embeddings, vector databases, "
          "data analysis, data analytics, analisis de datos, analitica de datos, data visualization, "
          "visualizacion de datos, matplotlib, seaborn, plotly, statsmodels, rstudio, r studio, spss, stata, "
          "estadistica, statistics, estadistica descriptiva, estadistica inferencial, probabilidad, "
          "predictive modeling, modelos predictivos, predictive analytics, a/b testing, mlops, etl, "
          "data engineering, ingenieria de datos, data wrangling, limpieza de datos, data cleaning, gemini, "
          "copilot, github copilot, midjourney, stable diffusion, ollama, bert, gpt, "
          "reinforcement learning, aprendizaje por refuerzo, sentiment analysis, analisis de sentimientos, "
          "recommender systems, sistemas de recomendacion, anomaly detection, deteccion de anomalias, "
          "power query, dax",
    "pruebas": "junit, selenium, cypress, jest, pytest, mocha, chai, testing, pruebas, qa, quality assurance, "
               "testng, tests, pruebas unitarias, unit testing, unit tests, tdd, bdd, cucumber, playwright, "
               "puppeteer, jmeter, pruebas de software, software testing, pruebas funcionales, "
               "functional testing, pruebas automatizadas, test automation, automated testing, mockito, "
               "karma, jasmine, vitest, testing library, react testing library, sonarqube, appium, espresso, "
               "xctest, pruebas de integracion, integration testing, regression testing, qa manual, qa automation",
}
SKILL_LOOKUP = {term.strip(): category for category, terms in SKILL_CATEGORIES.items()
                for term in terms.split(",") if term.strip()}
SOFT_SKILLS = re.compile(r"\b(liderazgo|leadership|trabajo en equipo|teamwork|team player|comunicacion|communication|"
                         r"servicio al cliente|customer service|atencion al cliente|resolucion de problemas|problem[- ]solving|"
                         r"adaptabilidad|adaptability|organizacion|organizational|organized|puntualidad|responsabilidad|"
                         r"proactiv|creativ|empatia|negociacion|negotiation|time management|administracion del tiempo|"
                         r"pensamiento critico|critical thinking|toma de decisiones|decision making|interpersonal|"
                         r"multitask|motivated|detail[- ]oriented|atencion al detalle|honest|honestidad|"
                         r"self[- ]starter|dedicated|flexible|colaboracion|collaboration|autodidacta|iniciativa|"
                         r"trabajo bajo presion|work(ing)? under pressure|resiliencia|resilience|escucha activa|"
                         r"active listening|pensamiento analitico|analytical|analitic[oa]|orientacion a resultados|"
                         r"results[- ]oriented|gestion del tiempo|manejo del tiempo|inteligencia emocional|"
                         r"emotional intelligence|mentoring|mentoria|coaching|public speaking|hablar en publico|"
                         r"oratoria|etica|compromiso|disciplina|paciencia|tolerancia|aprendizaje continuo|"
                         r"rapido aprendizaje|fast learner|quick learner|attention to detail|autonomia|"
                         r"trabajo autonomo|relaciones interpersonales|gestion de equipos|team management|"
                         r"conflict resolution|resolucion de conflictos|pensamiento estrategico|strategic thinking|"
                         r"empathy|patience|integrity|integridad|curiosidad|curiosity|asertividad|assertive|"
                         r"persuasion|motivacion|trabajo colaborativo|team building|soft skills)")


MULTI_TERMS = re.compile(r"(?<![\w.#+])(" + "|".join(re.escape(term) for term in sorted(
    (term for term in SKILL_LOOKUP if " " in term), key=len, reverse=True)) + r")(?![\w#+])")


def skill_category(name: str) -> str:
    """La categoría del primer término del léxico en el nombre (los de varias palabras primero, el más largo); si no hay,
    habilidad_blanda si tiene una palabra de habilidad personal, y si no, otra."""
    folded = strip_accents(name).strip()
    found = MULTI_TERMS.findall(folded)
    if found:
        return SKILL_LOOKUP[max(found, key=len)]
    for token in re.findall(r"[\w.#+/-]+", folded):
        token = token.strip(".")
        if token in SKILL_LOOKUP:
            return SKILL_LOOKUP[token]
    if SOFT_SKILLS.search(folded):
        return "habilidad_blanda"
    return "otra"


def split_outside_parentheses(text: str, separators: str = ",;") -> list[str]:
    out, depth, current = [], 0, []
    for ch in text:
        depth += ch in "(["
        depth -= ch in ")]" and depth > 0
        if ch in separators and depth == 0:
            out.append("".join(current))
            current = []
        else:
            current.append(ch)
    out.append("".join(current))
    return [piece.strip(" .•·-–") for piece in out if piece.strip(" .•·-–")]


def table_cells(block: list[dict]) -> list[list[list[dict]]]:
    """Las celdas de cada renglón de una tabla: además de los huecos grandes (reglas.cells), un renglón se corta donde
    empieza una columna, la x donde empiezan celdas en al menos dos renglones ("Course Development   Financial Analysis",
    aunque el hueco sea chico)."""
    starts = Counter(round(cell[0]["x0"] / 2) for line in block for cell in reglas.cells(line)[1:])
    columns = sorted(x * 2 for x, n in starts.items() if n >= 2)
    out = []
    for line in block:
        row = []
        for cell in reglas.cells(line):
            current = [cell[0]]
            for word in cell[1:]:
                if any(abs(word["x0"] - x) <= 2 for x in columns) and word["x0"] - current[-1]["x1"] > 3:
                    row.append(current)
                    current = [word]
                else:
                    current.append(word)
            row.append(current)
        out.append(row)
    return out


def skill_pieces(block: list[dict]) -> list[str]:
    """Las piezas de una sección de habilidades: celdas, viñetas, comas y punto y coma (fuera de paréntesis).

    Un renglón de una celda que empieza con minúscula continúa la celda de arriba en la misma columna ("Providing focus
    and direction" / "to subordinates")."""
    if CV_COMPONENTES["subtitulo_en_habilidades"] and block:
        # "Programming & Data" (más grande que los renglones de la lista, sin huecos anchos): el título de un grupo.
        sizes = sorted(line["tamano"] for line in block)
        middle = sizes[len(sizes) // 2]
        block = [line for line in block if not (line["tamano"] >= middle + 0.3 and len(line["texto"].split()) <= 6
                                                and all(len(gap_parts(cell)) == 1 for cell in reglas.cells(line)))]
    rows, bullets, by_column = [], [], {}
    for row in table_cells(block):
        for cell in row:
            for part in gap_parts(cell):
                raw = " ".join(w["text"] for w in part)
                text = reglas.bullet_re().sub("", raw).strip()
                if not text:
                    continue
                column = round(part[0]["x0"] / 4)
                if text[:1].islower() and not reglas.is_bullet(raw) and column in by_column and "," not in text:
                    rows[by_column[column]] += " " + text
                    continue
                by_column[column] = len(rows)
                rows.append(text)
                bullets.append(reglas.is_bullet(raw))
    commas = sum(text.count(",") + text.count(";") for text in rows)
    if CV_COMPONENTES["lista_con_comas"] and rows and commas >= len(rows):
        # Lista con comas que se corta entre renglones: se une y se parte por comas.
        if CV_COMPONENTES["etiqueta_por_vineta"]:
            # "• Cloud & DevOps: AWS, Azure." / "• Bases de datos: MySQL": cada viñeta (o lo que sigue a un punto final)
            # va aparte, sin su etiqueta.
            labeled = [strip_label(text) != text for text in rows]
            rows = [strip_label(text) for text in rows]
        joined = ""
        for n, text in enumerate(rows):
            apart = CV_COMPONENTES["etiqueta_por_vineta"] and n and (bullets[n] or labeled[n]
                                                                    or rows[n - 1].rstrip().endswith("."))
            joined += (" ; " if apart else " ") + text
        rows = [joined.strip()]
    pieces = []
    for text in rows:
        text = strip_label(text)
        for piece in re.split(r"\s+[•·|]\s+|\s{2,}", text):
            pieces += split_outside_parentheses(piece) if ("," in piece or ";" in piece) else [piece.strip(" .•·-–")]
    if CV_COMPONENTES["parentesis_con_lista"]:
        pieces = [p for piece in pieces for p in parenthesized_list(piece)]
    return [p for p in pieces if p and not re.fullmatch(r"[\W\d]+", p)]


def strip_label(text: str) -> str:
    """"Lenguajes: Python, Java" -> "Python, Java" (una etiqueta de hasta cuatro palabras antes de dos puntos)."""
    return re.sub(r"^[^:]{1,30}:\s*", lambda m: "" if len(m.group().split()) <= 4 else m.group(), text)


def gap_parts(cell: list[dict]) -> list[list[dict]]:
    """huecos_en_habilidades: "Python    Java    SQL" -> tres partes (huecos más anchos que 0.6 veces el cuerpo de letra)."""
    if not CV_COMPONENTES["huecos_en_habilidades"]:
        return [cell]
    out = [[cell[0]]]
    for word in cell[1:]:
        if word["x0"] - out[-1][-1]["x1"] > max(6.0, 0.6 * word.get("size", 10)):
            out.append([word])
        else:
            out[-1].append(word)
    return out


def parenthesized_list(piece: str) -> list[str]:
    """parentesis_con_lista: "Bases de datos (MySQL, Oracle, MongoDB)" -> ["Bases de datos", "MySQL", "Oracle", "MongoDB"]."""
    match = re.fullmatch(r"(?P<antes>[^()]+?)\s*\((?P<lista>[^()]*[,;][^()]*)\)\s*", piece)
    if not match:
        return [piece]
    return [match.group("antes").strip(" .,:-–")] + split_outside_parentheses(match.group("lista"))


def skill_items(pieces: list[str]) -> list[dict]:
    out, seen = [], set()
    for piece in pieces:
        name, level = piece, ""
        match = SKILL_LEVEL.search(piece)
        if match and match.start() > 0:
            name, level = piece[:match.start()].strip(" ,"), match.group("nivel").strip(" ()")
        key = re.sub(r"[^\w]+", " ", name.lower()).strip()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append({"nombre": name, "categoria": skill_category(name) if CV_COMPONENTES["categoria_habilidad"] else "otra",
                    "nivel_texto": level})
    return out


# ---------------------------------------------------------------------------------------------------------------------
# 9. Proyectos, referencias y listas simples
# ---------------------------------------------------------------------------------------------------------------------
def projects(block: list[dict]) -> list[dict]:
    out = []
    for line in block:
        raw = line["texto"].strip()
        text = reglas.bullet_re().sub("", raw).strip()
        if not text:
            continue
        rest, dates = without_dates(text)
        starts = (not reglas.is_bullet(raw) and len(rest.split()) <= 12 and not rest[:1].islower()
                  and not rest.endswith(".")) or not out
        if starts:
            parsed = parse_range(dates) if dates else None
            begin, finish = (reglas.dates_of(dates)[:2] if parsed else ("", ""))
            link = URL.search(rest)
            out.append({"nombre": URL.sub("", rest).strip(" ,|-–:") if link else rest.strip(" ,|-–:"), "rol": "",
                        "fechas_texto": dates, "inicio": begin, "fin": finish, "enlace": link.group() if link else "",
                        "descripcion": ""})
        else:
            link = URL.search(text)
            if link and not out[-1]["enlace"]:
                out[-1]["enlace"] = link.group()
            out[-1]["descripcion"] = "\n".join(filter(None, [out[-1]["descripcion"], text]))
    return [p for p in out if p["nombre"] or p["descripcion"]]


def references(block: list[dict]) -> list[dict]:
    """Personas de una sección de referencias: un renglón con un nombre propio, y en los siguientes su cargo o empresa.
    Sin teléfonos ni correos."""
    out = []
    for line in block:
        text = reglas.bullet_re().sub("", line["texto"]).strip()
        if not text or has_contact_data(text):
            continue
        if is_name_line(line):
            out.append({"nombre": text, "relacion": "", "empresa": ""})
        elif out:
            if reglas.has_company_hint(text) and not out[-1]["empresa"]:
                out[-1]["empresa"] = text
            elif not out[-1]["relacion"]:
                out[-1]["relacion"] = text
    return out


def year_of(text: str) -> str:
    _, dates = without_dates(text)
    parsed = parse_range(dates) if dates else None
    return parsed["fechas"][-1] if parsed and parsed["fechas"] else ""


# ---------------------------------------------------------------------------------------------------------------------
# Experiencia: modalidad y tipo
# ---------------------------------------------------------------------------------------------------------------------
MODES = [("remoto", r"\b(remote|remoto|home office|teletrabajo|work from home)\b"), ("hibrido", r"\b(hibrido|hybrid)\b"),
         ("presencial", r"\b(presencial|on[- ]?site)\b")]


def full_job(job: dict) -> dict:
    job = {**job, "modalidad": "", "tipo": "empleo", "descripcion_compartida": False}
    if not CV_COMPONENTES["modalidad_tipo"]:
        return job
    header = strip_accents(" ".join([job["puesto"], job["empresa"], job["ubicacion"]]))
    for mode, pattern in MODES:
        if re.search(pattern, header):
            job["modalidad"] = mode
            place = re.sub(rf"(?i){pattern}\s*(?:in|en)?", " ", strip_accents(job["ubicacion"]))
            if re.search(pattern, strip_accents(job["ubicacion"])):
                job["ubicacion"] = job["ubicacion"][len(job["ubicacion"]) - len(place.strip()):].strip(" ,-–") if place.strip() else ""
            break
    words = strip_accents(" ".join([job["puesto"], job["empresa"]]))
    if re.search(r"\b(practicante|practicas|intern|internship|becari[oa]|trainee|servicio social|residencia profesional|"
                 r"residente profesional|pasante)\b", words):
        job["tipo"] = "practicas"
    elif re.search(r"\b(freelance|freelancer|independiente|por mi cuenta|por cuenta propia|self[- ]employed|autoempleo)\b", words):
        job["tipo"] = "independiente"
    elif re.search(r"\b(voluntari[oa]|volunteer|voluntariado)\b", words):
        job["tipo"] = "voluntariado"
    return job


# ---------------------------------------------------------------------------------------------------------------------
# El CV completo
# ---------------------------------------------------------------------------------------------------------------------
EMPTY_PERSONAL = {"nombre": "", "apellidos": "", "titulo_profesional": "", "fecha_nacimiento": "", "edad": "",
                  "nacionalidad": "", "ubicacion": "", "genero": "", "disponibilidad_reubicacion": "",
                  "disponibilidad_viajar": "", "identificadores_oficiales": []}


def empty_full() -> dict:
    return {"idioma": "es", "secciones": [], "datos_personales": dict(EMPTY_PERSONAL), "contactos": [], "resumen": "",
            "anios_experiencia_texto": "", "expectativa_salarial": "", "salario_actual": "", "experiencias": [],
            "educacion": [], "certificaciones": [], "idiomas": [], "habilidades": [], "proyectos": [], "logros": [],
            "publicaciones": [], "referencias": [], "intereses": [], "otros": []}


def remove_official_ids(node):
    """Borra de todos los textos los números de identificación oficial (CURP, RFC, NSS)."""
    if isinstance(node, str):
        return " ".join(OFFICIAL_ID.sub("", node).split(" ")) if OFFICIAL_ID.search(node) else node
    if isinstance(node, dict):
        return {key: remove_official_ids(value) for key, value in node.items()}
    if isinstance(node, list):
        return [remove_official_ids(value) for value in node]
    return node


def extract_full(pages: list[dict]) -> tuple[dict, dict]:
    """(salida de la versión 3, CV completo) a partir de las palabras ya leídas (reglas.read_pages)."""
    reglas.use_version(BASE_VERSION)
    base = reglas.extract_pages(pages)
    lines, sections, blocks, first_block = full_sections(pages)
    full = empty_full()
    if not lines:
        return base, full
    body_size = median(line["tamano"] for line in lines)
    language = base["idioma"]
    full["idioma"] = language
    kinds = [section["tipo"] for section in sections]
    full["secciones"] = [{"tipo": s["tipo"], "encabezado": s["encabezado"]} for s in sections]

    # Zonas de contacto: el bloque inicial, las secciones de contacto, la barra lateral y los renglones con correo.
    zone = [line for n, kind in enumerate(kinds) if kind == "contacto" for line in blocks[n]]
    zone += [line for n, kind in enumerate(kinds) if kind not in ("referencias", "contacto")
             for line in blocks[n] if line.get("barra")]
    others = [line for n, kind in enumerate(kinds) if kind not in ("referencias", "contacto")
              for line in blocks[n] if not line.get("barra") and EMAIL.search(line["texto"])]
    if CV_COMPONENTES["correo_solo_en_contacto"] and any(EMAIL.search(line["texto"]) for line in zone):
        others = []  # el correo del candidato ya está; los de fuera son de empresas o referencias
    contact_lines = zone + others
    if CV_COMPONENTES["enlace_partido"]:
        contact_lines = join_broken_links(contact_lines)
    areas = [line["texto"].strip() for line in contact_lines]
    if CV_COMPONENTES["contactos"]:
        cell_texts = [" ".join(w["text"] for w in cell) for line in contact_lines for cell in reglas.cells(line)]
        full["contactos"] = contacts(areas + [t for t in cell_texts if t not in areas])
    top = [line for line in lines[:8] if line in first_block or line is lines[0]] or lines[:1]
    home = [line["texto"].strip() for n, kind in enumerate(kinds) if kind == "contacto" for line in blocks[n]]
    full["datos_personales"] = personal_data(lines, top, areas + [" ".join(w["text"] for w in cell)
                                                                  for line in contact_lines for cell in reglas.cells(line)],
                                             body_size, language, home)

    text_of = lambda block: [line["texto"].strip() for line in block]  # noqa: E731
    for n, kind in enumerate(kinds):
        block = blocks[n]
        if not block:
            continue
        header = sections[n]["encabezado"]
        if kind == "perfil" and CV_COMPONENTES["resumen_perfil"]:
            full["resumen"] = "\n".join(filter(None, [full["resumen"], "\n".join(text_of(block))]))
        elif kind == "educacion" and CV_COMPONENTES["educacion"]:
            studies, courses = education(block)
            full["educacion"] += studies
            full["certificaciones"] += courses
        elif kind == "certificaciones" and CV_COMPONENTES["certificaciones"]:
            hint = section_kind_hint(header)
            items = items_of(block)
            if CV_COMPONENTES["punto_y_coma_en_listas"]:
                items = [piece for item in items for piece in split_outside_parentheses(item, ";")]
            full["certificaciones"] += [course_item(item, kind_hint=hint) for item in items]
        elif kind == "idiomas" and CV_COMPONENTES["idiomas"]:
            full["idiomas"] += [item for item in languages(text_of(block))
                                if item["idioma"] not in {x["idioma"] for x in full["idiomas"]}]
            if CV_COMPONENTES["idiomas_sin_idioma"] and CV_COMPONENTES["habilidades"]:
                # "Excel" o "AutoCAD" bajo "Idiomas": sin idioma ni nivel, es una habilidad (un subtítulo corto con
                # estilo, como "COMPUTACIÓN", no).
                rest = [line for line in block if not has_language(line["texto"]) and not cefr(line["texto"])
                        and len(line["texto"].split()) <= 8 and not line["texto"].rstrip().endswith(".")
                        and not ((line["negritas"] or line["tamano"] >= body_size * 1.15)
                                 and len(line["texto"].split()) <= 3)]
                full["habilidades"] += skill_items(skill_pieces(rest)) if rest else []
        elif kind == "habilidades" and CV_COMPONENTES["habilidades"]:
            full["habilidades"] += skill_items(skill_pieces(block))
        elif kind == "proyectos" and CV_COMPONENTES["proyectos"]:
            full["proyectos"] += projects(block)
        elif kind == "referencias" and CV_COMPONENTES["listas_simples"]:
            full["referencias"] += references(block)
        elif kind == "logros" and CV_COMPONENTES["listas_simples"]:
            full["logros"] += [{"descripcion": item, "fecha": year_of(item)} for item in items_of(block)]
        elif kind == "publicaciones" and CV_COMPONENTES["listas_simples"]:
            full["publicaciones"] += [{"titulo": without_dates(item)[0].strip(" ,.-–"), "medio": "", "fecha": year_of(item),
                                       "enlace": (URL.search(item).group() if URL.search(item) else "")}
                                      for item in items_of(block)]
        elif kind == "intereses" and CV_COMPONENTES["listas_simples"]:
            full["intereses"] += [p for p in skill_pieces(block)]
        elif kind in ("otros", "voluntariado") and CV_COMPONENTES["listas_simples"]:
            full["otros"].append({"encabezado": header, "contenido": "\n".join(text_of(block))})
    # Renglones "Idiomas: Inglés avanzado" fuera de una sección de idiomas.
    if CV_COMPONENTES["idiomas"]:
        for n, kind in enumerate(kinds):
            if kind == "idiomas":
                continue
            for line in blocks[n]:
                value = labeled_value(line["texto"], r"idiomas?|languages?|lenguas?")
                if value:
                    full["idiomas"] += [item for item in languages([value])
                                        if item["idioma"] not in {x["idioma"] for x in full["idiomas"]}]
        if CV_COMPONENTES["idioma_con_nivel"] and "idiomas" not in kinds:
            for n in range(len(kinds)):
                full["idiomas"] += [item for item in leveled_languages(blocks[n])
                                    if item["idioma"] not in {x["idioma"] for x in full["idiomas"]}]
    if CV_COMPONENTES["resumen_sin_encabezado"] and not full["resumen"] and blocks.get(0):
        full["resumen"] = unlabeled_summary(blocks[0])
    if CV_COMPONENTES["tecnologias_en_puestos"]:
        pieces = []
        for n, kind in enumerate(kinds):
            if kind in ("experiencia", "proyectos"):
                for line in blocks[n]:
                    text = reglas.bullet_re().sub("", line["texto"]).strip()
                    if TECH_LABEL.match(text):
                        pieces += split_outside_parentheses(TECH_LABEL.sub("", text))
        known = {re.sub(r"[^\w]+", " ", s["nombre"].lower()).strip() for s in full["habilidades"]}
        full["habilidades"] += [s for s in skill_items(pieces)
                                if re.sub(r"[^\w]+", " ", s["nombre"].lower()).strip() not in known]

    profile_text = " ".join([full["resumen"], *areas])
    match = re.search(r"[^.;\n]*\b(\d+|mas de \d+|over \d+|more than \d+)\+?\s*(anos|years)\s+(de\s+|of\s+)?"
                      r"(experiencia|experience)[^.;\n]*", strip_accents(profile_text))
    if match:
        full["anios_experiencia_texto"] = profile_text[match.start():match.end()].strip()
    for field, label in (("expectativa_salarial", r"expectativa salarial|pretension salarial|sueldo deseado|"
                                                  r"salario deseado|expected salary|salary expectations?"),
                         ("salario_actual", r"salario actual|sueldo actual|current salary")):
        for text in areas + [line["texto"] for n, kind in enumerate(kinds) if kind == "otros" for line in blocks[n]]:
            value = labeled_value(text, label)
            if value:
                full[field] = value
                break

    full["experiencias"] = [full_job(job) for job in base["experiencias"]]
    full = remove_official_ids(full)
    FullExtraction.model_validate(full)
    return base, full


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fuente", default="todas", choices=["necodex", "kaggle_prueba", "todas"])
    parser.add_argument("--solo", nargs="+", metavar="CV_ID")
    args = parser.parse_args()
    sources = ["necodex", "kaggle_prueba"] if args.fuente == "todas" else [args.fuente]
    entries = [e for source in sources
               for e in select_entries(argparse.Namespace(fuente=source, solo=None, limite=None))
               if not args.solo or e["cv_id"] in args.solo]
    totals = {"archivos": 0, "sin_texto": 0, "segundos": 0.0}
    for entry in entries:
        path = config.ROOT / entry["ruta"]
        plan = triage(path)
        started = time.perf_counter()
        no_text = plan["ruta"] == "imagenes"
        if no_text:
            salida, completo = {"idioma": "es", "secciones": [], "experiencias": []}, empty_full()
        else:
            salida, completo = extract_full(reglas.read_pages(path))
        seconds = round(time.perf_counter() - started, 3)
        record = {"cv_id": entry["cv_id"], "brazo": ARM, "etiqueta": ARM, "modelo": "reglas (sin LLM)", "esfuerzo": "—",
                  "via": "local", "modo": "estandar", "latencia_s": seconds, "costo_usd": 0.0, "triage": plan,
                  "sin_texto": no_text, "salida": salida, "completo": completo}
        out = response_path(ARM, entry["cv_id"])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
        totals["archivos"] += 1
        totals["sin_texto"] += no_text
        totals["segundos"] += seconds
    print(f"Reglas del CV completo: {totals['archivos']} archivos ({totals['sin_texto']} sin capa de texto, salen vacíos) | "
          f"{totals['segundos']:.1f} s en total")


if __name__ == "__main__":
    main()
