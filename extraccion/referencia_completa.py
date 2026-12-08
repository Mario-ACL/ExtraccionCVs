"""Referencia del CV completo en Kaggle: lo que el HTML de LiveCareer marca además de las secciones y los puestos.

extraccion.sample.kaggle_reference saca del HTML las secciones y los puestos; aquí se saca, del mismo HTML, lo que se
usa para medir las reglas del CV completo (extraccion.reglas_completo):

- titulo_profesional: el campo del nombre (sección NAME). Kaggle está anonimizado: en lugar del nombre trae el cargo
  ("HR ADMINISTRATOR"), así que en Kaggle se mide el título profesional y no el nombre.
- resumen: el texto de la sección SUMM (Summary, Professional Summary, Profile…).
- educacion: cada párrafo de EDUC, con sus campos marcados: degree (título), programline (especialidad),
  companyname_educ (institución), jobcity/jobstate (ubicación), jobdates (fechas) y field (descripción). Con una sola
  fecha, es la de término (fin), como en el prompt de los LLM. Un párrafo de EDUC cuyo título es un curso o un
  certificado ("Certificate in Accounting", "CPR Training") va en certificaciones y no en educación (is_course), con
  la misma convención del prompt: "Los cursos, diplomados, talleres y certificaciones van en certificaciones".
- habilidades: las piezas de SKLL y HILT (Skills, Highlights): cada elemento de lista, renglón o celda, y dentro de
  ellos lo separado por comas o punto y coma (fuera de paréntesis).
- idiomas: los idiomas que nombra la sección LANG, con su nombre en español. Es la única referencia que sale de un
  léxico (LANGUAGES, más amplio que el de las reglas) y no de una marca del HTML: LANG es texto libre ("English
  (fluent) Arabic (fluent)"). Solo cuenta LANG: un "Fluent in Spanish" en Skills no está en la referencia, aunque el
  prompt de los LLM pide "cada idioma que el CV mencione" (por eso idioma_con_nivel baja la precisión en Kaggle).
- certificaciones: los renglones o elementos de lista de CERT.

No hay contactos ni datos personales: Kaggle los quitó. Esos campos solo se miden en los CVs reales, contra la clave de
Opus (extraccion.score).
"""
import re
import unicodedata

from bs4 import BeautifulSoup

from extraccion.dates import normalize_date

BLOCK_TAGS = ["li", "p", "div", "td", "tr", "ul", "ol", "table"]
SKILL_CODES = ("SKLL", "HILT", "SKIL")
# Nombres de idiomas (en inglés y en español, sin acentos) al nombre en español.
LANGUAGES = {
    "english": "Inglés", "ingles": "Inglés", "spanish": "Español", "espanol": "Español", "castellano": "Español",
    "french": "Francés", "frances": "Francés", "german": "Alemán", "aleman": "Alemán", "portuguese": "Portugués",
    "portugues": "Portugués", "italian": "Italiano", "italiano": "Italiano", "chinese": "Chino", "chino": "Chino",
    "mandarin": "Chino", "cantonese": "Cantonés", "canton": "Cantonés", "cantones": "Cantonés", "japanese": "Japonés",
    "japones": "Japonés", "korean": "Coreano", "coreano": "Coreano", "russian": "Ruso", "ruso": "Ruso",
    "arabic": "Árabe", "arabe": "Árabe", "dutch": "Neerlandés", "neerlandes": "Neerlandés", "holandes": "Neerlandés",
    "catalan": "Catalán", "hindi": "Hindi", "urdu": "Urdu", "bengali": "Bengalí", "punjabi": "Panyabí",
    "tagalog": "Tagalo", "filipino": "Filipino", "vietnamese": "Vietnamita", "vietnamita": "Vietnamita",
    "polish": "Polaco", "polaco": "Polaco", "greek": "Griego", "griego": "Griego", "hebrew": "Hebreo",
    "hebreo": "Hebreo", "turkish": "Turco", "turco": "Turco", "swedish": "Sueco", "sueco": "Sueco",
    "norwegian": "Noruego", "noruego": "Noruego", "danish": "Danés", "danes": "Danés", "finnish": "Finés",
    "romanian": "Rumano", "rumano": "Rumano", "ukrainian": "Ucraniano", "ucraniano": "Ucraniano",
    "persian": "Persa", "farsi": "Persa", "persa": "Persa", "thai": "Tailandés", "tailandes": "Tailandés",
    "swahili": "Suajili", "creole": "Criollo", "haitian": "Criollo haitiano", "sign": "Lengua de señas",
    "asl": "Lengua de señas", "latin": "Latín", "gujarati": "Guyaratí", "tamil": "Tamil",
    "telugu": "Telugu", "malayalam": "Malayalam", "marathi": "Maratí", "nepali": "Nepalí", "somali": "Somalí",
    "amharic": "Amárico", "czech": "Checo", "checo": "Checo", "hungarian": "Húngaro", "serbian": "Serbio",
    "croatian": "Croata", "bosnian": "Bosnio", "albanian": "Albanés", "armenian": "Armenio", "indonesian": "Indonesio",
    "malay": "Malayo", "nahuatl": "Náhuatl", "maya": "Maya", "zapoteco": "Zapoteco", "mixteco": "Mixteco",
}


COURSE = re.compile(r"\b(course|courses|coursework|curso|cursos|diplomado|taller|workshop|bootcamp|certificate|"
                    r"certification|certificacion|certificado|seminar|seminario|training)\b")
DEGREE = re.compile(r"\b(bachelor|bachelors|master|masters|associate|associates|degree|doctor|doctorate|phd|ph d|mba|"
                    r"high school|ged|diploma|licenciatura|maestria|doctorado|ingenieria|bachillerato|preparatoria|"
                    r"b s|b a|m s|m a|bs|ba|ms|ma|bsc|msc|b sc|m sc|aas|a a|a s)\b")


def is_course(title: str) -> bool:
    """Un curso o certificado (y no un grado): tiene una palabra de curso y ninguna de grado."""
    folded = re.sub(r"[^\w\s]", " ", plain(title))
    return bool(COURSE.search(folded)) and not DEGREE.search(folded)


def plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def block_text(node) -> str:
    """El texto de un nodo con un salto de línea después de cada bloque (elemento de lista, párrafo, celda) y en cada <br>."""
    node = BeautifulSoup(str(node), "html.parser")
    for br in node.find_all("br"):
        br.replace_with("\n")
    for tag in node.find_all(BLOCK_TAGS):
        tag.insert_after("\n")
    text = node.get_text("").replace("\u200b", "").replace("\xa0", " ")
    lines = [" ".join(line.split()) for line in re.split(r"[\n\t]", text)]
    return "\n".join(line for line in lines if line)


def split_outside_parentheses(text: str, separators: str = ",;") -> list[str]:
    """Parte en los separadores que no van entre paréntesis: "Office (Word, Excel), SAP" -> ["Office (Word, Excel)", "SAP"]."""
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
    return [piece.strip(" .•·-") for piece in out if piece.strip(" .•·-")]


def languages_in(text: str) -> list[str]:
    """Los idiomas que nombra un texto, en orden y sin repetir, con su nombre en español."""
    out = []
    for word in re.findall(r"[a-zñ]+", plain(text)):
        name = LANGUAGES.get(word)
        if name and name not in out:
            out.append(name)
    return out


def section_body(section):
    """La sección sin su título."""
    section = BeautifulSoup(str(section), "html.parser")
    for heading in section.select("div.heading"):
        heading.decompose()
    return section


def education(section) -> list[dict]:
    items = []
    for paragraph in section.select("div.paragraph"):
        def text_of(selector):
            return " ".join(" ".join(el.get_text(" ").split()) for el in paragraph.select(selector)).strip(" ,")
        dates = [el.get_text(" ", strip=True) for el in paragraph.select("span.jobdates") if el.get_text(strip=True)]
        values = [normalize_date(text) for text in dates]
        visible = [value for value, _ in values if value]
        current = any(is_current for _, is_current in values)
        start, end = "", ""
        if len(visible) == 1:
            end = "" if current else visible[0]
            start = visible[0] if current else ""
        elif len(visible) >= 2:
            start, end = visible[0], visible[-1]
        item = {"titulo": text_of("span.degree"), "especialidad": text_of("span.programline"),
                "institucion": text_of("span.companyname"),
                "ubicacion": ", ".join(t for t in (text_of("span.jobcity"), text_of("span.jobstate")) if t),
                "fechas_texto": " to ".join(dates), "inicio": start, "fin": end, "actual": current,
                "descripcion": " ".join(el.get_text(" ", strip=True) for el in paragraph.select("span.field")).strip()}
        if item["titulo"] or item["institucion"] or item["especialidad"]:
            items.append(item)
    return items


def kaggle_full_reference(html: str) -> dict:
    """Título profesional, resumen, educación, habilidades, idiomas y certificaciones que marca el HTML de un CV de Kaggle."""
    soup = BeautifulSoup(html, "html.parser")
    out = {"titulo_profesional": "", "resumen": "", "educacion": [], "habilidades": [], "idiomas": [],
           "certificaciones": [], "codigos": []}
    for section in soup.select("div.section"):
        match = re.match(r"SECTION_([A-Z]+)", section.get("id", ""))
        code = match.group(1) if match else ""
        if not code:
            continue
        out["codigos"].append(code)
        body = section_body(section)
        if code == "NAME":
            name = section.select_one("div.name")
            lines = block_text(name).split("\n") if name else []
            out["titulo_profesional"] = out["titulo_profesional"] or (lines[0] if lines else "")
        elif code == "SUMM":
            out["resumen"] = "\n".join(filter(None, [out["resumen"], block_text(body)]))
        elif code == "EDUC":
            for item in education(section):
                # Convención del prompt de los LLM: los cursos y certificados que el CV pone en educación van en
                # certificaciones ("ABA Approved Paralegal Program Certification").
                if is_course(item["titulo"]):
                    out["certificaciones"].append(item["titulo"])
                else:
                    out["educacion"].append(item)
        elif code in SKILL_CODES:
            for line in block_text(body).split("\n"):
                out["habilidades"] += split_outside_parentheses(line)
        elif code == "LANG":
            out["idiomas"] += [name for name in languages_in(block_text(body)) if name not in out["idiomas"]]
        elif code == "CERT":
            out["certificaciones"] += [line.strip(" .•·-") for line in block_text(body).split("\n") if line.strip(" .•·-")]
    return out
