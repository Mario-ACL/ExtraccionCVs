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

Versiones (VERSIONES): "reglas" es la versión 1; "reglas_v2" le suma siete correcciones (MEJORAS), cada una salida de un
error del análisis en Kaggle y medida sola en extraccion.reglas_mejoras (EXPERIMENTO_REGLAS.md, §4). Cada versión
guarda sus respuestas como un brazo: salidas/respuestas/reglas/ y salidas/respuestas/reglas_v2/.

Las respuestas tienen el formato de los demás brazos (solo secciones y experiencia), así que se puntúan con
extraccion.score y extraccion.kaggle_report. La evaluación en los 2,484 CVs
de Kaggle está en extraccion.reglas_kaggle.

Uso: uv run python -m extraccion.reglas [--version reglas|reglas_v2] [--fuente necodex|kaggle_prueba|todas] [--solo CV_ID ...]
"""
import argparse
import json
import re
import sys
import time
import unicodedata
from collections import Counter
from statistics import median

import pdfplumber
from rapidfuzz import fuzz

from extraccion import config
from extraccion.dates import _DATE_IN_RANGE, _PRESENT_IN_RANGE, MONTHS, parse_range
from extraccion.run import response_path, select_entries
from extraccion.triage import triage

LINE_TOLERANCE = 3       # puntos: palabras con una diferencia de altura menor van en la misma línea
GUTTER_MAX_SHARE = 0.03  # una franja es canal entre columnas si la cruzan menos de este % de las líneas
HEADER_MATCH = 88
MAX_HEADER_WORDS = 5
MAX_ANCHOR_WORDS = 16
BULLET = re.compile(r"^[\s•●▪■◦‣·∙○◆►✓✔\-*]+")
BULLET_PRIVATE = re.compile(r"^[\s•●▪■◦‣·∙○◆►✓✔\-*\ue000-\uf8ff]+")  # vineta_privada: más los de uso privado


def bullet_re() -> re.Pattern:
    return BULLET_PRIVATE if COMPONENTES["vineta_privada"] else BULLET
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

# Correcciones de la versión 2, una por causa de error del análisis en Kaggle (EXPERIMENTO_REGLAS.md, §4). Apagadas, las
# reglas son la versión 1; la versión 2 las enciende todas (VERSIONES). Cada una es un componente más, así que también
# se puede medir sola o apagar.
MEJORAS = {
    # Encabezados falsos: "project." o "reduction." al final de un párrafo se parecen a "Projects" o "Education".
    "encabezado_no_oracion": "Un encabezado no termina en punto ni empieza con minúscula",
    # "Teaching Experience", "Production Experience", "Experiencia docente".
    "experiencia_por_nombre": "Un encabezado que termina (o, en español, empieza) con experiencia es de experiencia",
    # "Accomplishments:" o "Activities Performed:" dentro de un puesto, con más puestos después.
    "subtitulos": "Un encabezado con dos puntos dentro de experiencia, seguido de más fechas de puestos, es un subtítulo",
    # "October 2011" / "to" / "August 2015" en tres líneas.
    "rango_partido": "Un rango de fechas escrito en dos o tres líneas cortas se une en una sola",
    # "...engagement scores in 2012 and 2013", "Helped to launch both Body Pump in 2002".
    "fecha_en_oracion": "Una fecha después de una preposición o conjunción es parte de una oración",
    # "Receptionist , 10/2004 to 08/2005 Company Name - City , State Received and screened a high volume...".
    "fecha_al_inicio": "Una línea larga con el rango y el lugar del puesto al inicio es ancla; lo que sigue al lugar es descripción",
    # "Company Name | City , State RV Technician" o "Company Name City , State Accountant".
    "empresa_lugar_cargo": "Una línea \"Empresa | Ciudad, Estado Cargo\" se separa en empresa, lugar y cargo",
}
# Correcciones de la versión 3: salen del análisis de los CVs reales (solo de su mitad de diseño, y sin leer su texto:
# solo la forma de las líneas, con cada palabra cambiada por su clase) y de las etiquetas de Kaggle
# (EXPERIMENTO_REGLAS.md, §6). Se miden en los CVs reales y en Kaggle con extraccion.reglas_mejoras --version reglas_v3.
# Se probaron ocho y se quedaron cuatro; las otras cuatro (proximidad de la línea de arriba, viñeta antes de las fechas,
# punto de abreviatura y lado del cargo en "A - B") no ganaron nada en los CVs reales o perdían en Kaggle (§6.3).
MEJORAS_V3 = {
    # "Software Engineer" / "EMPRESA" / "05/2019 - 03/2021 Remote in Mexico": cargo, empresa y fechas en tres líneas.
    "dos_lineas_arriba": "El encabezado puede ocupar dos líneas arriba de las fechas si están más juntas entre sí que con lo de arriba",
    # En un CV todos los puestos se escriben con la misma plantilla ("Empresa  fechas" / "Cargo").
    "misma_plantilla": "En un CV, el cargo va en el mismo lugar en todos los puestos: donde el léxico lo encontró en al menos dos",
    # TITLE_WORDS_KAGGLE y TITLE_WORDS_ES.
    "lexico_cargos_ampliado": "Léxico de cargos ampliado: palabras aprendidas de los cargos de Kaggle y oficios en español",
    # "Sales Agent | 05/19 – 03/21".
    "anio_corto": "Un rango de fechas con año de dos dígitos (\"05/19 - 03/21\") también es ancla",
    # "21 DE DICIEMBRE DE 2015 - 1 DE FEBRERO DEL 2016": el "21" quedaba fuera de las fechas y pasaba por empresa.
    "dia_del_mes": "El día antes del mes (\"21 de diciembre de 2015\") es parte de la fecha",
    # "Grupo Delta-Hermosillo, Son.": guion sin espacios antes del lugar.
    "guion_lugar": "Un guion pegado seguido de \"Ciudad, Estado\" al final separa la empresa del lugar",
    # Barra lateral en todas las páginas, pero en la segunda tiene pocas palabras y el detector no la separaba: su
    # encabezado "Idiomas" cortaba la sección de experiencia.
    "columnas_por_documento": "Un CV tiene las mismas columnas en todas sus páginas: el canal de una página se prueba en las demás",
    # Tabla: "2019-05 -   Supervisor de obra" / "2021-03     Constructora Sol, Hermosillo": el rango partido en dos
    # filas de la columna de fechas, con el cargo y la empresa en la columna de al lado.
    "rango_en_tabla": "Un rango partido en dos filas de una columna de fechas se une, y el resto de cada fila queda en su lugar",
    # Barra lateral angosta con sus propios encabezados ("Contacto", "Habilidades", "Idiomas"): en cada página se lee antes
    # que el cuerpo, y su "Idiomas" de la página 2 cerraba la experiencia, que sigue en el cuerpo.
    "barra_lateral": "Una columna angosta (menos de un tercio de la página) es barra lateral: sus encabezados no cierran las secciones del cuerpo",
    # "2019 - 2021 Diseñadora de interiores" y debajo la descripción en renglones cortos ("Diseño de espacios, selección de
    # materiales con" / "clientes y proveedores..."): el primer renglón parecía otra línea del encabezado.
    "parrafo_continua": "Una línea cuya siguiente empieza con minúscula es el inicio de un párrafo: descripción, no encabezado",
    # Viñetas de Word con la fuente Symbol: pdfplumber las da como caracteres de uso privado ("\uf0b7"), no como "•".
    "vineta_privada": "Un símbolo de uso privado al inicio de la línea (viñeta de Word) es una viñeta",
    # "Constructora Sol, Hermosillo": la ciudad después de una coma.
    "coma_lugar": "En la empresa, lo que sigue a la última coma es el lugar si son de una a tres palabras con mayúscula inicial",
    # "Software Engineer & Technical Lead (Backend, APIs & Cloud) Remote": el paréntesis alarga la línea del cargo.
    "parentesis_no_cuenta": "Las palabras entre paréntesis no cuentan para el largo máximo de una línea del encabezado",
    # "EMPRESA - Software Engineer (2019 - 2021)": el ")" después de las fechas quedaba como pieza del encabezado.
    "fechas_entre_parentesis": "Los paréntesis alrededor de las fechas son parte de las fechas",
    # "EMPRESA - Software Engineer": versión estricta de la regla que se descartó (§6.3), que comparaba con la penalización de
    # empresa y volteaba "Advocate Company Name - City , State".
    "lado_del_cargo": "En \"A - B\" sin otra pieza, si solo B tiene palabras de cargo y no tiene pista de empresa, B es el cargo",
    # "Lead Backend Engineer                                  Remote": el lugar o la modalidad alineados a la derecha.
    "celda_derecha": "Una celda corta alineada a la derecha al final de una línea del encabezado es el lugar, no parte del cargo",
}
COMPONENTES.update({name: False for name in MEJORAS})
COMPONENTES.update({name: False for name in MEJORAS_V3})
VERSIONES = {"reglas": {}, "reglas_v2": {name: True for name in MEJORAS},
             "reglas_v3": {name: True for name in (*MEJORAS, *MEJORAS_V3)}}
GAP_TOLERANCE = 1.0  # puntos: dos espacios verticales que difieren menos que esto cuentan como iguales
PARAGRAPH_MIN_WORDS = 5  # parrafo_continua: un cargo o una empresa son cortos; un renglón de párrafo, no
DATE_LEAD_WORDS = 10  # fecha_al_inicio: palabras máximas antes del rango en una línea larga
SENTENCE_WORDS = {"in", "of", "for", "by", "and", "&", "during", "en", "para", "por", "durante"}
RANGE_CONNECTOR = r"(to|a|al|hasta|until|through|-|–|—)"
MONTH_START = re.compile(rf"(?:{'|'.join(sorted(MONTHS, key=len, reverse=True))})\b")  # dia_del_mes
# "City , State", "Hermosillo, Sonora", "Monterrey, NL": una palabra con mayúscula, coma y otra palabra con mayúscula.
PLACE = re.compile(r"(?<!\S)[A-ZÁÉÍÓÚÑ][^\s,|]* ?, ?[A-ZÁÉÍÓÚÑ][^\s,|]*")


def use_version(name: str) -> None:
    """Deja las reglas en una versión: "reglas" (sin las correcciones), "reglas_v2" o "reglas_v3"."""
    COMPONENTES.update({key: False for key in (*MEJORAS, *MEJORAS_V3)})
    COMPONENTES.update(VERSIONES[name])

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
# lexico_cargos_ampliado. Aprendidas de los 5,807 puestos de desarrollo de Kaggle (extraccion.reglas_lexico): palabras que
# aparecen en al menos 15 cargos y en más cargos que descripciones, y que no son pistas de empresa ("freelance").
TITLE_WORDS_KAGGLE = {
    "counselor", "banker", "rep", "iii", "generalist", "tutor", "substitute", "advocate", "sous", "inspector", "advisor",
    "buyer", "executive",
}
# Oficios en español (con su femenino) y algunos en inglés que faltaban, escritos a mano sin ver los cargos de los CVs
# reales. Sin acentos, como los deja plain().
TITLE_WORDS_ES = {
    "encargado", "encargada", "responsable", "ayudante", "promotor", "promotora", "capturista", "almacenista", "chofer",
    "conductor", "operario", "operaria", "mesero", "mesera", "barista", "gestor", "gestora", "investigador",
    "investigadora", "docente", "catedratico", "capacitador", "capacitadora", "instructora", "desarrolladora",
    "programadora", "arquitecta", "superintendente", "inspectora", "subgerente", "subdirector", "subdirectora",
    "jefa", "becaria", "pasante", "contratista", "abogado", "abogada", "medico", "medica", "doctor", "doctora",
    "psicologo", "psicologa", "quimico", "quimica", "comprador", "compradora", "planeador", "planeadora", "vendedora",
    "cajera", "ejecutiva", "vicepresidente", "fundadora", "cofundador", "cofundadora", "propietario", "propietaria",
    "administradora", "contadora", "auditora", "traductor", "traductora", "redactor", "redactora", "editor", "editora",
    "periodista", "fotografo", "fotografa", "ilustrador", "ilustradora", "mercadologo", "mercadologa", "publicista",
    "reclutadora", "tutora", "orientador", "orientadora", "entrenador", "entrenadora", "vigilante", "cocinera",
    "repartidor", "estilista", "paramedico", "farmaceutico", "dentista", "veterinario", "veterinaria", "nutriologo",
    "nutriologa", "terapeuta", "fisioterapeuta", "laboratorista", "topografo", "sobrestante", "electricista", "soldador",
    "mecanico", "freelancer", "trainee", "scientist", "researcher", "writer", "therapist", "pharmacist", "attorney",
    "lawyer", "paralegal", "mechanic", "electrician", "planner", "tester",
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


def page_lines(words: list[dict], width: float, gutter: float | None = None) -> list[dict]:
    """Líneas de una página en orden de lectura, con columnas separadas si hay un canal vertical.

    gutter: el canal de otra página del mismo CV (columnas_por_documento), que se usa si esta página no tiene uno propio
    y el de la otra también está libre aquí.
    """
    if not words:
        return []
    if not COMPONENTES["columnas"]:
        return group_lines(words)
    rows = group_lines(words)
    x = column_gutter(words, width, rows, gutter)
    if x is None:
        return rows
    lines = []
    for side, part in zip(("ancho", "izquierda", "derecha"), split_at(words, rows, x)):
        # barra_lateral: las líneas de una columna de menos de un tercio de la página se marcan como barra.
        sidebar = COMPONENTES["barra_lateral"] and ((side == "izquierda" and x < width / 3)
                                                    or (side == "derecha" and x > width * 2 / 3))
        lines += [{**line, "barra": True} if sidebar else line for line in group_lines(part)]
    return lines


def column_gutter(words: list[dict], width: float, rows: list[dict], gutter: float | None = None) -> float | None:
    """El canal de la página o, si no tiene uno propio, el de otra página del CV si también está libre aquí."""
    x = find_gutter(words, width, rows)
    if x is None and gutter is not None and gutter_holds(words, gutter):
        x = gutter
    return x


def find_gutter(words: list[dict], width: float, rows: list[dict] | None = None) -> float | None:
    """La x del canal entre dos columnas, o None: una franja vertical que casi no cruza ninguna línea, con al menos
    15 % de las palabras de cada lado."""
    rows = rows if rows is not None else group_lines(words)
    if len(rows) < 10:
        return None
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
        return None
    return best_x


def gutter_holds(words: list[dict], x: float) -> bool:
    """columnas_por_documento: el canal x de otra página también está libre en esta (sin pedir 15 % de cada lado)."""
    rows = group_lines(words)
    crossing = sum(any(w["x0"] < x < w["x1"] for w in row["palabras"]) for row in rows)
    return (any(w["x1"] <= x for w in words) and any(w["x0"] >= x for w in words)
            and crossing <= GUTTER_MAX_SHARE * len(rows))


def split_columns(words: list[dict], width: float, gutter: float | None = None) -> list[list[dict]]:
    """Divide las palabras en dos columnas si una franja vertical casi no la cruza ninguna línea."""
    rows = group_lines(words)
    x = column_gutter(words, width, rows, gutter)
    return [words] if x is None else [part for part in split_at(words, rows, x) if part]


def split_at(words: list[dict], rows: list[dict], best_x: float) -> list[list[dict]]:
    """Las palabras que cruzan el canal best_x, las de su izquierda y las de su derecha (pueden quedar vacías)."""
    # Las líneas que cruzan el canal (por ejemplo, un nombre a todo lo ancho) van primero.
    crossing = [w for row in rows if any(w2["x0"] < best_x < w2["x1"] for w2 in row["palabras"]) for w in row["palabras"]]
    crossing_ids = {id(w) for w in crossing}
    left = [w for w in words if id(w) not in crossing_ids and w["x1"] <= best_x]
    right = [w for w in words if id(w) not in crossing_ids and w["x0"] >= best_x]
    return [crossing, left, right]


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
    if COMPONENTES["columnas_por_documento"] and COMPONENTES["columnas"]:
        # El canal de la primera página que tenga uno se prueba en las demás.
        gutter = next((x for page in pages if page["palabras"]
                       for x in [find_gutter(page["palabras"], page["ancho"])] if x is not None), None)
        lines = [line for page in pages for line in page_lines(page["palabras"], page["ancho"], gutter)]
    else:
        lines = [line for page in pages for line in page_lines(page["palabras"], page["ancho"])]
    return [line for line in lines if line["texto"].strip()]


def header_type(line: dict, body_size: float) -> str | None:
    """Tipo de sección si la línea es un encabezado; None si no."""
    raw = line["texto"].strip()
    if COMPONENTES["encabezado_no_oracion"] and (raw.endswith(".") or raw[:1].islower()):
        return None  # el final de una oración ("...for the new project."), no un encabezado
    text = plain(raw).strip(" :")
    words = text.split()
    if not words or len(words) > MAX_HEADER_WORDS or re.search(r"\d{4}", text):
        return None
    best = max(HEADER_INDEX, key=lambda item: fuzz.ratio(text, item[0]))
    if fuzz.ratio(text, best[0]) >= (HEADER_MATCH if COMPONENTES["encabezado_difuso"] else 100):
        return best[1]
    # "EXPERIENCIA LABORAL Y PROFESIONAL": empieza con un encabezado y la línea destaca (mayúsculas, negritas o tamaño).
    styled = raw.isupper() or line["negritas"] or line["tamano"] > body_size * 1.15
    if styled and COMPONENTES["encabezado_con_estilo"]:
        for phrase, kind in HEADER_INDEX:
            if text.startswith(phrase + " ") or text == phrase:
                return kind
    # "Teaching Experience", "Experiencia docente": el nombre dice que es experiencia ("Volunteer Experience" ya está en
    # el léxico como otros, así que ese no llega aquí).
    if (COMPONENTES["experiencia_por_nombre"] and raw[:1].isupper()
            and (words[-1] in ("experience", "experiencia") or words[0] == "experiencia")):
        return "experiencia"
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
    if COMPONENTES["dia_del_mes"] and MONTH_START.match(lowered, start):
        day = re.search(r"\b(?:0?[1-9]|[12]\d|3[01])\s*(?:de\s+)?$", lowered[:start])
        if day:  # "21 de diciembre de 2015": el día va con la fecha
            start = day.start()
    before = re.sub(r"\b(desde|de|del|from|since)\s*$", "", text[:start].rstrip(), flags=re.IGNORECASE)
    after = text[end:]
    if COMPONENTES["fechas_entre_parentesis"] and re.search(r"\(\s*$", before) and re.match(r"\s*\)", after):
        before, after = re.sub(r"\(\s*$", "", before), re.sub(r"^\s*\)", "", after)  # "(2019 - 2021)"
    return before.strip(SEPARATORS), text[start:end].strip(), after.strip(SEPARATORS)


def date_in_sentence(text: str) -> bool:
    """"...engagement scores in 2012 and 2013": la palabra antes de la fecha la hace parte de una oración."""
    before = split_dates(text)[0]
    return bool(before.split()) and before.split()[-1].lower() in SENTENCE_WORDS


def is_anchor(line: dict) -> bool:
    text = line["texto"]
    words = text.split()
    if len(words) > MAX_ANCHOR_WORDS and not COMPONENTES["fecha_al_inicio"]:
        return False
    parsed = parse_range(text)
    if parsed is None:
        return False
    if COMPONENTES["fecha_en_oracion"] and date_in_sentence(text):
        return False
    if len(words) > MAX_ANCHOR_WORDS:
        # Encabezado y descripción en el mismo párrafo: "Receptionist , 10/2004 to 08/2005 Company Name - City , State
        # Received and screened...". Solo un rango (no una fecha suelta), entre las primeras palabras de la línea, y con el
        # lugar del puesto antes de las fechas o poco después; sin el lugar, es una oración de la descripción con un año.
        before, _, after = split_dates(text)
        return (parsed["rol"] in ("rango", "inicio") and not is_bullet(text) and len(before.split()) <= DATE_LEAD_WORDS
                and bool(PLACE.search(before) or split_header_tail(after)[0]))
    if parsed["rol"] in ("rango", "inicio", "fin"):
        return True
    return COMPONENTES["fecha_sola"] and len(words) <= 6  # una fecha sola en una línea corta ("2021", "Septiembre 2013")


def has_company_hint(text: str) -> bool:
    return COMPONENTES["pistas_empresa"] and bool(COMPANY_HINTS.search(plain(text)))


def title_words(text: str) -> int:
    """Cuántas palabras del léxico de cargos tiene el texto (sin la penalización de empresa de title_score)."""
    return title_score(text) + (2 if has_company_hint(text) else 0)


def title_score(text: str) -> float:
    words = set(plain(text).split())
    lexicon = TITLE_WORDS if COMPONENTES["lexico_cargos"] else set()
    if lexicon and COMPONENTES["lexico_cargos_ampliado"]:
        lexicon = lexicon | TITLE_WORDS_KAGGLE | TITLE_WORDS_ES
    return len(words & lexicon) - (2 if has_company_hint(text) else 0)


def company_and_place(text: str, comma: bool = False) -> tuple[str, str]:
    """"Empresa - Ciudad , Estado" o "Empresa | Ciudad": separa la ubicación de la empresa.

    comma (coma_lugar, solo para la empresa, no para "Cargo, Empresa"): "Constructora Sol, Hermosillo" -> lugar después de
    la última coma, si son de una a tres palabras con mayúscula inicial y minúsculas, sin pista de empresa ("S.C.", "Inc.").
    """
    text = text.replace("​", "").replace("ï¼", "－")
    if not COMPONENTES["separador_lugar"]:
        return text.strip(" ,"), ""
    parts = re.split(r"\s+[-–—|－]\s+|\s*[|－]\s*", text, maxsplit=1)
    if len(parts) == 2:
        return parts[0].strip(" ,"), parts[1].strip(" ,")
    place = HYPHEN_PLACE.search(text) if COMPONENTES["guion_lugar"] else None
    if place and not has_company_hint(place.group("lugar")):  # "Grupo Delta-Hermosillo, Son." (no "Coca-Cola, Inc.")
        return text[:place.start()].strip(" ,"), place.group("lugar").strip(" ,")
    place = COMMA_PLACE.search(text) if comma else None
    if place and text[:place.start()].strip(" ,") and not has_company_hint(place.group("lugar")):
        return text[:place.start()].strip(" ,"), place.group("lugar").strip(" ,.")
    return text.strip(" ,"), ""


# coma_lugar: ", Hermosillo", ", Ciudad Obregón", ", Remote." al final.
COMMA_PLACE = re.compile(r",\s*(?P<lugar>[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?: (?:de |del )?[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+){0,2}\.?)\s*$")


# guion_lugar: un guion pegado a la palabra de antes y, hasta el final, "Ciudad, Estado" (hasta tres palabras con mayúscula,
# coma y otra con mayúscula).
HYPHEN_PLACE = re.compile(r"(?<=[\w.])[-–—](?P<lugar>[A-ZÁÉÍÓÚÑ][^\s,|\-–—]*(?: [A-ZÁÉÍÓÚÑ][^\s,|\-–—]*){0,2} ?, ?"
                          r"[A-ZÁÉÍÓÚÑ][^\s,|]*)\s*$")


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


def split_company_place_title(text: str) -> list[str]:
    """"Company Name | City , State RV Technician" -> ["Company Name - City , State", "RV Technician"].

    Solo si la línea empieza con una empresa (COMPANY_START: "Company Name", "Grupo", "Universidad"…) y después trae un
    lugar ("Ciudad, Estado"). Quitando el lugar, lo que queda del otro lado de la empresa es el cargo: después del
    separador ("Empresa | Lugar Cargo", "Empresa - Cargo Lugar") o, sin separador, después del lugar ("Empresa Lugar
    Cargo"). Si no, deja la línea entera.
    """
    clean = text.replace("​", "").replace("ï¼", "－")
    start = COMPANY_START.match(clean.lower()) if COMPONENTES["pistas_empresa"] else None
    place = PLACE.search(clean, start.end()) if start else None
    if not place:
        return [text]
    edges = SEPARATORS + "/"
    left, right = clean[:place.start()].strip(edges), clean[place.end():].strip(edges)
    parts = re.split(r"\s+[-–—|－]\s+|\s*[|－]\s*|\s+//\s+", f"{left} | {right}" if left and right else left or right,
                     maxsplit=1)
    if len(parts) != 2 or not all(part.strip(edges) for part in parts):
        return [text]
    company, title = (part.strip(edges) for part in parts)
    if not has_company_hint(company) or has_company_hint(title):
        return [text]
    return [f"{company} - {place.group()}", title]


def split_header_tail(after: str) -> tuple[str, str]:
    """Lo que sigue a las fechas en una línea larga: (fin del encabezado del puesto, inicio de la descripción).

    "Company Name - City , State Received and screened..." -> ("Company Name - City , State", "Received and screened...").
    El encabezado termina en el lugar ("Ciudad, Estado") si aparece entre las primeras palabras; si no, todo es descripción.
    """
    place = PLACE.search(after)
    if place and len(after[:place.start()].split()) < DATE_LEAD_WORDS:
        return after[:place.end()].strip(SEPARATORS), after[place.end():].strip(SEPARATORS)
    return "", after


def join_split_ranges(lines: list[dict]) -> list[dict]:
    """"October 2011" / "to" / "August 2015" en tres líneas cortas -> "October 2011 to August 2015" en una.

    Se une solo si la línea es una fecha suelta, las siguientes (una o dos) son cortas, entre ellas hay un conector
    ("to", "a", "-", "hasta") y el resultado es un rango completo o termina en "actualidad" / "present".
    """
    out, k = [], 0
    while k < len(lines):
        line = lines[k]
        parsed = parse_range(line["texto"])
        if parsed and parsed["rol"] in ("unica", "inicio") and len(line["texto"].split()) <= 6:
            for extra in (2, 1):
                following = lines[k + 1:k + 1 + extra]
                if len(following) < extra or any(len(other["texto"].split()) > 3 for other in following):
                    continue
                connected = (re.search(rf"\s{RANGE_CONNECTOR}$", line["texto"], re.IGNORECASE)
                             or re.match(rf"^{RANGE_CONNECTOR}(\s|$)", following[0]["texto"], re.IGNORECASE))
                joined = " ".join([line["texto"]] + [other["texto"] for other in following])
                result = parse_range(joined)
                if connected and result and (result["rol"] == "rango" or _PRESENT_IN_RANGE.search(joined.lower())):
                    line = {**line, "texto": joined, "palabras": line["palabras"] + [w for o in following for w in o["palabras"]]}
                    k += extra
                    break
        out.append(line)
        k += 1
    return out


CELL_GAP = 20  # puntos: un hueco horizontal mayor entre dos palabras de un renglón separa celdas de una tabla


def cells(line: dict) -> list[list[dict]]:
    """Las celdas de un renglón: grupos de palabras separados por huecos de más de CELL_GAP."""
    out = [[line["palabras"][0]]]
    for word in line["palabras"][1:]:
        if word["x0"] - out[-1][-1]["x1"] > CELL_GAP:
            out.append([word])
        else:
            out[-1].append(word)
    return out


def only_dates(text: str) -> bool:
    """El texto es solo fechas: "2019 - 05 -", "Ene 2020 –", "2021-03", "Actualidad"."""
    lowered = plain(text)
    if parse_range(text) is None and not _PRESENT_IN_RANGE.search(lowered):
        return False
    rest = _PRESENT_IN_RANGE.sub(" ", _DATE_IN_RANGE.sub(" ", lowered))
    return not re.sub(rf"\b{RANGE_CONNECTOR}\b|\d", " ", rest).split()


def as_line(words: list[dict], like: dict) -> dict:
    return {**like, "palabras": words, "texto": " ".join(w["text"] for w in words)}


def join_table_ranges(lines: list[dict]) -> list[dict]:
    """rango_en_tabla: "2019-05 -   Supervisor de obra" / "2021-03   Constructora Sol, Hermosillo" ->
    "2019-05 - 2021-03 Supervisor de obra" / "Constructora Sol, Hermosillo".

    Si la primera celda de un renglón es una fecha suelta o el inicio de un rango, y la primera celda del renglón de
    abajo, a la misma x, es otra fecha y juntas forman un rango, las fechas se juntan en el primer renglón. El resto de
    cada renglón se queda donde estaba, y la línea unida empieza (para la sangría) en su texto, no en las fechas.
    """
    out, k = [], 0
    while k < len(lines):
        line = lines[k]
        if k + 1 < len(lines):
            first, second = cells(line), cells(lines[k + 1])
            a, b = " ".join(w["text"] for w in first[0]), " ".join(w["text"] for w in second[0])
            parsed_a = parse_range(a)
            joined = parse_range(f"{a} {b}")
            if (len(first) > 1 and only_dates(a) and only_dates(b) and parsed_a and parsed_a["rol"] in ("inicio", "unica")
                    and abs(first[0][0]["x0"] - second[0][0]["x0"]) <= INDENT and joined and joined["rol"] == "rango"):
                rest = [w for cell in first[1:] for w in cell]
                merged = as_line(rest + first[0] + second[0], line)
                out.append({**merged, "texto": f"{a} {b} " + " ".join(w["text"] for w in rest)})
                below = [w for cell in second[1:] for w in cell]
                if below:
                    out.append(as_line(below, lines[k + 1]))
                k += 2
                continue
        out.append(line)
        k += 1
    return out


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
    return bool(bullet_re().match(text)) and bool(bullet_re().sub("", text).strip())


INDENT = 8  # puntos: una línea más sangrada que la de fechas es descripción (viñeta dibujada, sin carácter)


def is_header_line(line: dict, anchor: dict) -> bool:
    """Una línea que puede ser parte del encabezado de un puesto: corta, sin viñeta, sin fechas y sin sangría."""
    text = line["texto"].strip()
    words = text.split()
    # Hasta 10 palabras, o 16 si la línea trae el separador entre empresa y lugar ("Cargo Empresa - Ciudad, Estado").
    limit = 16 if re.search(r"\s[-–—|－]\s|ï¼", text) else 10
    if COMPONENTES["parentesis_no_cuenta"]:
        words = re.sub(r"\([^()]*\)", " ", text).split()
    if not text or is_bullet(text) or len(words) > limit or parse_range(text) is not None:
        return False
    if COMPONENTES["sangria"] and line["palabras"][0]["x0"] > anchor["palabras"][0]["x0"] + INDENT:
        return False
    return not (text.endswith(".") and len(words) >= 6)  # una oración completa es descripción


def starts_block(lines: list[dict], k: int) -> bool:
    """dos_lineas_arriba: la línea k está más cerca de la siguiente que de la anterior, por más de GAP_TOLERANCE.

    Proximidad: lo que va junto se escribe junto. En la descripción todos los renglones van a la misma distancia, así que
    un renglón de descripción no pasa. Sin línea anterior, o si la anterior está en otra página o columna, k empieza un
    bloque.
    """
    below = lines[k + 1]["top"] - lines[k]["top"]
    above = lines[k]["top"] - lines[k - 1]["top"] if k >= 1 else 0
    if below <= 0:
        return False
    return above <= 0 or below < above - GAP_TOLERANCE


SHORT_DATE = r"(?<![\d/])(?:0?[1-9]|1[0-2])\s*/\s*\d{2}(?![\d/])"
SHORT_RANGE = re.compile(rf"{SHORT_DATE}\s*{RANGE_CONNECTOR}\s*(?:{SHORT_DATE}|{_PRESENT_IN_RANGE.pattern})", re.IGNORECASE)


def expand_short_years(line: dict) -> dict:
    """anio_corto: "05/19 – 03/21" -> "05/2019 – 03/2021", solo dentro de un rango (no en teléfonos ni fracciones).

    Los años de dos dígitos hasta el actual son 20xx; los demás, 19xx.
    """
    if not SHORT_RANGE.search(line["texto"]):
        return line
    current = time.localtime().tm_year % 100

    def full(match):
        month, year = re.split(r"\s*/\s*", match.group())
        return f"{month}/{'20' if int(year) <= current else '19'}{year}"
    return {**line, "texto": re.sub(SHORT_DATE, full, line["texto"])}


def extract_jobs(lines: list[dict]) -> list[dict]:
    """Puestos de una sección de experiencia, anclados en las líneas con fechas."""
    if COMPONENTES["rango_partido"]:
        lines = join_split_ranges(lines)
    if COMPONENTES["anio_corto"]:
        lines = [expand_short_years(line) for line in lines]
    if COMPONENTES["rango_en_tabla"]:
        lines = join_table_ranges(lines)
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
        # dos_lineas_arriba: "Cargo" / "Empresa" / fechas, con más espacio arriba del cargo que entre las tres líneas.
        if (COMPONENTES["dos_lineas_arriba"] and start == i - 1 and i - 2 >= floor
                and is_header_line(lines[i - 2], lines[i]) and starts_block(lines, i - 2)):
            start = i - 2
        end = i + 1
        while (end < min(ceiling, i + 3) and is_header_line(lines[end], lines[i])
               and not (COMPONENTES["parrafo_continua"] and end + 1 < len(lines)
                        and len(lines[end]["texto"].split()) >= PARAGRAPH_MIN_WORDS
                        and not has_company_hint(lines[end]["texto"]) and not PLACE.search(lines[end]["texto"])
                        and bullet_re().sub("", lines[end + 1]["texto"])[:1].islower())):
            end += 1
        heads.append((start, i, end))
    slotted, leads, places = [], [], []
    for start, i, end in heads:
        before, _, after = split_dates(lines[i]["texto"])
        lead = ""  # inicio de la descripción en la misma línea de las fechas
        if len(lines[i]["texto"].split()) > MAX_ANCHOR_WORDS:  # anclas largas (fecha_al_inicio)
            after, lead = split_header_tail(after)
        above = [(f"arriba{i - k}", lines[k]) for k in range(start, i)]
        below = [(f"abajo{k - i}", lines[k]) for k in range(i + 1, end)]
        right = []  # celda_derecha: lugares alineados a la derecha en las líneas del encabezado
        texts = {}
        for slot, line in above + below:
            texts[slot], cell = right_cell(line) if COMPONENTES["celda_derecha"] else (line["texto"], "")
            right += [cell] if cell else []
        slotted.append(header_candidates([(slot, texts[slot]) for slot, _ in above]
                                         + [(slot, text) for slot, text in (("antes", before), ("despues", after)) if text]
                                         + [(slot, texts[slot]) for slot, _ in below]))
        leads.append(lead)
        places.append(right[0] if right else "")
    title_slot = template_slot(slotted) if COMPONENTES["misma_plantilla"] else None
    jobs = []
    for n, (start, i, end) in enumerate(heads):
        _, date_text, _ = split_dates(lines[i]["texto"])
        lead = leads[n]
        title, company, place = choose_title_company(slotted[n], title_slot)
        place = place or places[n]
        next_start = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        description = "\n".join([lead] * bool(lead) + [bullet_re().sub("", lines[k]["texto"]).strip() for k in range(end, next_start)])
        begin, finish, current = dates_of(date_text)
        jobs.append({"puesto": title.strip(" ,|-–—"), "empresa": company, "ubicacion": place, "fechas_texto": date_text,
                     "inicio": begin, "fin": "" if current else finish, "actual": current,
                     "descripcion": description.strip()})
    return jobs


def right_cell(line: dict) -> tuple[str, str]:
    """celda_derecha: "Lead Backend Engineer          Remote" -> ("Lead Backend Engineer", "Remote").

    La última celda (después de un hueco de más de CELL_GAP) se separa si es corta (hasta tres palabras), sin dígitos y
    sin palabras de cargo. Si no, la línea queda entera.
    """
    parts = cells(line)
    last = " ".join(w["text"] for w in parts[-1])
    if len(parts) < 2 or len(last.split()) > 3 or re.search(r"\d", last) or title_words(last):
        return line["texto"], ""
    return " ".join(w["text"] for part in parts[:-1] for w in part), last


def header_candidates(pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Las piezas del encabezado de un puesto con su lugar: [("arriba1", "Analista de datos"), ("antes", "Grupo Delta")].

    Cada línea se parte en sus piezas ("Cargo Empresa" -> dos); las piezas de una misma línea se numeran ("antes.0",
    "antes.1"). El lugar es lo que compara misma_plantilla entre los puestos de un CV.
    """
    out = []
    for slot, text in pairs:
        parts = [text]
        if COMPONENTES["empresa_lugar_cargo"]:
            parts = [piece for part in parts for piece in split_company_place_title(part)]
        parts = [piece for part in parts for piece in split_title_company(part)]
        out += [(f"{slot}.{m}" if len(parts) > 1 else slot, part) for m, part in enumerate(parts)]
    return out


def best_title(candidates: list[tuple[str, str]]) -> tuple[str, str]:
    """La pieza con más palabras de cargo (la primera, si empatan)."""
    return max(candidates, key=lambda candidate: title_score(candidate[1]))


def template_slot(slotted: list[list[tuple[str, str]]]) -> str | None:
    """misma_plantilla: el lugar donde el léxico encontró el cargo en más puestos de la sección, si son al menos dos.

    "Grupo Delta  2019 – 2021" / "Gerente de ventas" en dos puestos y "Constructora Sol  2015 – 2019" / "Residente de
    obra" en otro: el léxico encuentra "gerente" y "residente" abajo de las fechas (abajo1), así que en un puesto cuyo
    cargo no tiene ninguna palabra del léxico también se toma la línea de abajo.
    """
    votes = Counter(best_title(candidates)[0] for candidates in slotted
                    if candidates and title_score(best_title(candidates)[1]) > 0)
    if not votes:
        return None
    slot, count = votes.most_common(1)[0]
    return slot if count >= 2 else None


def choose_title_company(candidates: list[tuple[str, str]], title_slot: str | None = None) -> tuple[str, str, str]:
    """(cargo, empresa, ubicación) entre las piezas del encabezado de un puesto.

    El cargo es la pieza con más palabras del léxico de cargos (las pistas de empresa restan). Si ninguna tiene y el CV
    tiene una plantilla (template_slot), la pieza de ese lugar. La empresa es la primera de las demás con pista de empresa,
    o la primera de las demás.
    """
    if not candidates:
        return "", "", ""
    title, company, place = best_title(candidates)[1], "", ""
    if title_slot and title_score(title) <= 0:
        title = next((text for slot, text in candidates if slot == title_slot), title)
    others = [text for _, text in candidates if text is not title]
    if others:
        company, place = company_and_place(max(others, key=has_company_hint), comma=COMPONENTES["coma_lugar"])
    elif " - " in title or " | " in title:  # "Cargo - Empresa" en una sola línea
        title, company = company_and_place(title)
        # lado_del_cargo: "EMPRESA - Software Engineer": solo el lado derecho tiene palabras de cargo.
        if (COMPONENTES["lado_del_cargo"] and title_words(company) and not title_words(title)
                and not has_company_hint(company)):
            title, company = company, title
    return title, company, place


SPANISH ={"de", "la", "el", "en", "y", "los", "las", "del", "con", "para", "por", "una", "un", "experiencia"}
ENGLISH = {"the", "and", "of", "in", "to", "for", "with", "on", "a", "an", "experience", "skills"}


def language_of(lines: list[dict]) -> str:
    words = plain(" ".join(line["texto"] for line in lines)).split()
    es, en = sum(w in SPANISH for w in words), sum(w in ENGLISH for w in words)
    if es and en and min(es, en) / max(es, en) > 0.4:
        return "mixto"
    return "es" if es >= en else "en"


def drop_subheadings(lines: list[dict], kinds: list[str | None]) -> list[str | None]:
    """"Accomplishments:" dentro de un puesto no abre una sección nueva.

    Dentro de experiencia, un encabezado de otro tipo que termina en dos puntos es un subtítulo del puesto si antes del
    siguiente encabezado todavía hay líneas con fechas de puestos. Queda como una línea más de la descripción.
    """
    out, current = list(kinds), "contacto"
    for i, kind in enumerate(kinds):
        if not kind:
            continue
        if current == "experiencia" and kind != "experiencia" and lines[i]["texto"].rstrip().endswith(":"):
            following = next((k for k in range(i + 1, len(kinds)) if kinds[k]), len(kinds))
            if any(is_anchor(lines[k]) for k in range(i + 1, following)):
                out[i] = None
                continue
        current = kind
    return out


def extract(pdf_path) -> dict:
    return extract_pages(read_pages(pdf_path))


def parse_sections(pages: list[dict]) -> tuple[list[dict], list[dict], dict[int, list[dict]]]:
    """(líneas del CV, secciones, líneas de cada sección): las secciones en orden de lectura, la primera es el bloque de
    contacto (sin encabezado), y blocks[n] son las líneas de la sección n sin su encabezado."""
    lines = lines_of_pages(pages)
    if not lines:
        return [], [], {}
    body_size = median(line["tamano"] for line in lines)
    kinds = [header_type(line, body_size) for line in lines]
    if COMPONENTES["subtitulos"]:
        kinds = drop_subheadings(lines, kinds)
    sections, blocks = [{"tipo": "contacto", "encabezado": ""}], {0: []}
    current = {False: 0, True: 0}  # sección abierta en el cuerpo y en la barra lateral (barra_lateral)
    for line, kind in zip(lines, kinds):
        side = bool(line.get("barra"))
        if kind:
            sections.append({"tipo": kind, "encabezado": line["texto"].strip(" :")})
            blocks[len(sections) - 1] = []
            current[side] = len(sections) - 1  # un encabezado de la barra no cierra la sección del cuerpo, ni al revés
        else:
            blocks[current[side]].append(line)
    return lines, sections, blocks


def extract_pages(pages: list[dict]) -> dict:
    """La extracción a partir de las palabras ya leídas (read_pages)."""
    lines, sections, blocks = parse_sections(pages)
    if not lines:
        return {"idioma": "es", "secciones": [], "experiencias": []}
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
    parser.add_argument("--version", default="reglas", choices=list(VERSIONES),
                        help="reglas (versión 1) o reglas_v2 (con las correcciones); cada una es un brazo")
    args = parser.parse_args()
    use_version(args.version)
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
        record = {"cv_id": entry["cv_id"], "brazo": args.version, "etiqueta": args.version, "modelo": "reglas (sin LLM)", "esfuerzo": "—",
                  "via": "local", "modo": "estandar", "latencia_s": seconds, "costo_usd": 0.0, "triage": plan,
                  "sin_texto": no_text, "salida": salida}
        out = response_path(args.version, entry["cv_id"])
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
