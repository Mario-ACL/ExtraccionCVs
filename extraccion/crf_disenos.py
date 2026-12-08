"""Diseños generados para entrenar el CRF fuera de la plantilla de Kaggle (experimento 21, segunda parte).

El CRF de extraccion/crf.py se entrenó con los PDFs de Kaggle, que salen casi todos del mismo diseño: cargo y fechas en
un renglón, "Company Name － City , State" en el siguiente, una columna. Aprendió ese diseño (sus pesos más grandes son
el separador "－" y la coma suelta) y en dos columnas o en CVs reales se cae.

Aquí el mismo HTML de Kaggle (solo desarrollo) se rearma en otras plantillas y se convierte a PDF con Edge sin interfaz.
Como cada campo sigue en su span (jobtitle, companyname, jobcity, jobstate, jobdates, jobline), la referencia y las
etiquetas por palabra siguen siendo exactas: se sacan del HTML rearmado con kaggle_reference y crf.align_labels.

Plantillas (PLANTILLAS): la forma del encabezado de cada puesto y el acomodo de la página.
- fechas_derecha: cargo en negritas y fechas a la derecha; empresa y lugar debajo.
- empresa_primero: empresa en negritas y lugar a la derecha; cargo en cursivas y fechas a la derecha debajo.
- linea_unica: cargo, empresa, lugar y fechas en un renglón, con un separador.
- lateral_izq: barra lateral a la izquierda; empresa, cargo debajo y luego fechas y lugar en gris.
- lateral_der: barra lateral a la derecha; encabezado como empresa_primero.
- fechas_izquierda: las fechas y el lugar en una columna angosta a la izquierda; cargo, empresa y descripción a la
  derecha.

Además, en cada documento se sortean: letra, tamaño, márgenes, estilo de los títulos de sección, viñetas o párrafo en la
descripción, separador, formato de fechas (inglés o español: "Jan 2015", "01/2015", "ene. 2015", "enero 2015"...),
palabra de vigente ("Present", "Actualidad"...), nombres de empresa en lugar de "Company Name" y ciudades en lugar de
"City , State" (85 % de las veces; el resto conserva el marcador), y en los documentos "en español", los títulos de
sección comunes traducidos. Las descripciones siguen en inglés (traducirlas pediría un LLM).

Cada CV de desarrollo recibe dos plantillas fijas al azar (semilla fija) y además un diseño aleatorio (ALEATORIA): en
cada documento se sortean el orden de los campos del encabezado, en qué renglón va cada uno, cuál va a la derecha, sus
estilos, las viñetas y si hay barra lateral (solo a la izquierda). El diseño aleatorio cubre las plantillas vistas pero
no las dos apartadas. En la validación, las plantillas fijas enseñaron sus diseños y no otros (en las apartadas, 43.4 %
de puestos completamente correctos contra 41.6 % sin diseños), y el diseño aleatorio sí generalizó (55.2 %): el modelo
final usa los originales y el diseño aleatorio.

El banco de prueba (kaggle_variants) tiene su propia plantilla de dos columnas, que no se usa aquí: el banco sigue siendo
un diseño que el CRF no vio.

Uso: uv run python -m extraccion.crf_disenos --generar        (HTML, PDF, palabras, referencia y etiquetas; reanudable)
     uv run python -m extraccion.crf_disenos --muestra N      (solo N documentos, para revisar los PDFs)
La evaluación está en extraccion/crf_eval.py (--disenos).
"""
import argparse
import csv
import gzip
import json
import os
import random
import re
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from bs4 import BeautifulSoup

from extraccion import config, crf, reglas, reglas_kaggle
from extraccion.dates import normalize_date
from extraccion.kaggle_variants import EDGE
from extraccion.sample import kaggle_reference

DESIGN_DIR = config.OUT_DIR / "crf" / "disenos"
LABELS_PATH = DESIGN_DIR / "etiquetas.json.gz"
PLANTILLAS = ("fechas_derecha", "empresa_primero", "linea_unica", "lateral_izq", "lateral_der", "fechas_izquierda")
# Plantillas que la validación aparta: el modelo aumentado no las ve y se mide con ellas cómo le va en un diseño nuevo
# (una barra lateral del otro lado y un encabezado con las fechas en su propia columna).
APARTADAS = ("lateral_der", "fechas_izquierda")
PER_CV = 2  # plantillas por CV de desarrollo
SEED = 2112
SIDEBAR_CODES = ("SKLL", "HILT", "EDUC", "LANG", "CERT", "INTR", "AFIL", "CNTC", "ADDI", "ACCM", "SKIL")
# Diseño aleatorio (además de las plantillas fijas, un documento por CV de desarrollo): en cada documento se sortean el
# orden de los campos del encabezado, en qué renglón va cada uno, cuál va a la derecha, sus estilos, las viñetas y si
# hay barra lateral (solo a la izquierda). Cubre las plantillas vistas pero no las apartadas.
ALEATORIA = "aleatorio"
HEADER_OF = {"fechas_derecha": "fechas_derecha", "empresa_primero": "empresa_primero", "linea_unica": "linea_unica",
             "lateral_izq": "cargo_debajo", "lateral_der": "empresa_primero", "fechas_izquierda": "fechas_izquierda",
             ALEATORIA: ALEATORIA}
SIDEBAR_OF = {"lateral_izq": "izq", "lateral_der": "der"}

FONTS = ("Arial, sans-serif", "Georgia, serif", "Calibri, sans-serif", "Verdana, sans-serif", "Cambria, serif",
         "'Segoe UI', sans-serif", "Garamond, serif", "Tahoma, sans-serif", "'Times New Roman', serif")
SEPARATORS = (" | ", " · ", " — ", ", ", " / ")
SECTION_STYLES = (
    ".sectiontitle { font-weight: bold; text-transform: uppercase; border-bottom: 1px solid #555; margin: 10px 0 4px; }",
    ".sectiontitle { font-weight: bold; color: #1f4e79; font-size: 1.15em; margin: 12px 0 4px; }",
    ".sectiontitle { font-variant: small-caps; font-weight: bold; letter-spacing: 1px; margin: 10px 0 3px; }",
    ".sectiontitle { font-weight: bold; background: #e9e9e9; padding: 2px 4px; margin: 10px 0 4px; }",
)
SURNAMES = ("Hernández", "García", "Miller", "Johnson", "Ortega", "Navarro", "Smith", "Ramírez", "Castillo", "Brooks",
            "Valdez", "Peterson", "Morales", "Fischer", "Delgado", "Turner", "Lozano", "Bennett", "Cárdenas", "Walsh")
NOUNS_EN = ("Logistics", "Health", "Foods", "Energy", "Partners", "Capital", "Media", "Analytics", "Manufacturing",
            "Retail", "Engineering", "Marketing", "Software", "Pharma", "Construction", "Insurance", "Motors", "Dental")
NOUNS_ES = ("Logística", "Salud", "Alimentos", "Energía", "Asociados", "Capital", "Medios", "Analítica", "Manufacturas",
            "Comercial", "Ingeniería", "Mercadotecnia", "Software", "Farmacéutica", "Construcciones", "Seguros",
            "Automotriz", "Dental")
BRANDS = ("Andina", "Pacífico", "Northwind", "Bluestone", "Sierra Madre", "Lakeside", "Riverbend", "Monte Alto",
          "Summit", "Del Valle", "Golden Gate", "Bajío", "Ironwood", "Altamira", "Redwood", "Cumbres", "Harbor", "Nova")
SUFFIXES_EN = ("Inc.", "LLC", "Corp.", "Ltd.", "Group", "Co.")
SUFFIXES_ES = ("S.A. de C.V.", "S.C.", "S.A.", "S. de R.L.", "Grupo")
PLACES_EN = (("Austin", "TX"), ("Chicago", "IL"), ("Denver", "CO"), ("Seattle", "WA"), ("Atlanta", "GA"),
             ("Phoenix", "AZ"), ("Boston", "MA"), ("Toronto", "ON"), ("San Diego", "CA"), ("Miami", "FL"))
PLACES_ES = (("Monterrey", "NL"), ("Guadalajara", "Jalisco"), ("Puebla", "Pue."), ("Querétaro", "Qro."),
             ("Mérida", "Yucatán"), ("León", "Gto."), ("Madrid", "España"), ("Bogotá", "Colombia"),
             ("Santiago", "Chile"), ("Ciudad de México", "CDMX"))
MONTHS_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
MONTHS_EN_LONG = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                  "November", "December")
MONTHS_ES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
MONTHS_ES_LONG = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
                  "noviembre", "diciembre")
DATE_STYLES = {"en": ("original", "mes", "mes_largo", "numero"), "es": ("mes_es", "mes_es_punto", "mes_es_largo", "numero")}
PRESENT_WORDS = {"en": ("Current", "Present"), "es": ("Actualidad", "Actual", "Presente")}
CONNECTORS = {"en": (" to ", " - ", " – "), "es": (" - ", " – ", " a ")}
SECTION_ES = {"experience": "Experiencia", "work experience": "Experiencia laboral",
              "professional experience": "Experiencia profesional", "work history": "Historial laboral",
              "employment history": "Historial laboral", "relevant experience": "Experiencia relevante",
              "education": "Educación", "education and training": "Educación y formación", "skills": "Habilidades",
              "summary": "Resumen", "professional summary": "Resumen profesional", "qualifications": "Calificaciones",
              "highlights": "Aspectos destacados", "accomplishments": "Logros", "certifications": "Certificaciones",
              "languages": "Idiomas", "interests": "Intereses", "additional information": "Información adicional",
              "executive profile": "Perfil", "career overview": "Perfil profesional", "skill highlights": "Habilidades"}


def doc_id(cv_id: str, plantilla: str) -> str:
    return f"{cv_id}__{plantilla}"


def cache_path(doc: str):
    return DESIGN_DIR / "cache" / f"{doc}.json.gz"


def plan(cvs: list[dict]) -> list[tuple[str, str]]:
    """(CV, plantilla) de cada documento a generar: PER_CV plantillas distintas por CV de desarrollo."""
    rng = random.Random(SEED)
    dev = sorted((cv["id"] for cv in cvs if cv["particion"] == "desarrollo"), key=int)
    fixed = [(cv_id, plantilla) for cv_id in dev for plantilla in rng.sample(PLANTILLAS, PER_CV)]
    return fixed + [(cv_id, ALEATORIA) for cv_id in dev]


# ---------------------------------------------------------------------------------------------------------------------
# Rearmar el HTML
# ---------------------------------------------------------------------------------------------------------------------

def company_name(rng: random.Random, lang: str) -> str:
    nouns, suffixes = (NOUNS_ES, SUFFIXES_ES) if lang == "es" else (NOUNS_EN, SUFFIXES_EN)
    pattern = rng.randrange(5)
    if pattern == 0:
        return f"{rng.choice(BRANDS)} {rng.choice(nouns)}"
    if pattern == 1:
        return f"{rng.choice(SURNAMES)} & {rng.choice(SURNAMES)}"
    if pattern == 2:
        suffix = rng.choice(suffixes)
        return f"Grupo {rng.choice(BRANDS)}" if suffix == "Grupo" else f"{rng.choice(SURNAMES)} {rng.choice(nouns)} {suffix}"
    if pattern == 3:
        letters = "".join(rng.choice("ABCDEFGHJKLMNPRSTV") for _ in range(rng.choice((2, 3, 4))))
        return f"{letters} {rng.choice(nouns)}"
    return f"{rng.choice(BRANDS)} {rng.choice(suffixes).replace('Grupo', 'Group' if lang == 'en' else 'S.A.')}"


def format_date(text: str, style: str, present: str) -> str:
    """La misma fecha en otro formato; si el formato nuevo no se lee igual que el original, el original."""
    value, current = normalize_date(text)
    if current:
        return present
    if style == "original" or not re.fullmatch(r"\d{4}-\d{2}", value):
        return text.strip()
    year, month = int(value[:4]), int(value[5:])
    new = {"mes": f"{MONTHS_EN[month - 1]} {year}", "mes_largo": f"{MONTHS_EN_LONG[month - 1]} {year}",
           "numero": f"{month:02d}/{year}", "mes_es": f"{MONTHS_ES[month - 1]} {year}",
           "mes_es_punto": f"{MONTHS_ES[month - 1].capitalize()}. {year}",
           "mes_es_largo": f"{MONTHS_ES_LONG[month - 1]} {year}"}[style]
    return new if normalize_date(new) == (value, False) else text.strip()


def job_fields(paragraph) -> dict | None:
    """Los campos de un puesto del HTML de Kaggle (None si el párrafo no es un puesto)."""
    title = paragraph.select_one("span.jobtitle")
    company = paragraph.select_one("span.companyname")
    if title is None and company is None:
        return None
    dates = [el.get_text(" ", strip=True) for el in paragraph.select("span.jobdates")]
    city = paragraph.select_one("span.jobcity")
    state = paragraph.select_one("span.jobstate")
    description = paragraph.select_one("span.jobline")
    return {"titulo": title.get_text(" ", strip=True) if title else "",
            "empresa": company.get_text(" ", strip=True) if company else "",
            "ciudad": city.get_text(" ", strip=True) if city else "",
            "estado": state.get_text(" ", strip=True) if state else "",
            "fechas": [d for d in dates if normalize_date(d) != ("", False)],
            "descripcion": description}


def span(cls: str, text: str) -> str:
    return f'<span class="{cls}">{text}</span>' if text else ""


def description_html(description, as_paragraph: bool) -> str:
    if description is None:
        return ""
    if as_paragraph:
        items = [li.get_text(" ", strip=True) for li in description.find_all("li")]
        text = " ".join(items) if items else description.get_text(" ", strip=True)
        return f'<span class="jobline"><p>{text}</p></span>'
    inner = description.decode_contents()
    return f'<span class="jobline">{inner}</span>'


def job_html(fields: dict, style: dict, rng: random.Random) -> str:
    """El div.paragraph de un puesto en la plantilla del documento."""
    lang, sep = style["idioma"], style["separador"]
    company = fields["empresa"]
    if company and company.lower() == "company name" and rng.random() < 0.85:
        company = company_name(rng, lang)
    city, state = fields["ciudad"], fields["estado"]
    if city.lower() == "city" and rng.random() < 0.85:
        city, state = rng.choice(PLACES_ES if lang == "es" else PLACES_EN)
    T = span("jobtitle", fields["titulo"])
    C = span("companyname", company)
    L = span("joblocation jobcity", city) + (", " if city and state else "") + span("joblocation jobstate", state)
    dates = [format_date(d, style["fechas"], style["vigente"]) for d in fields["fechas"]]
    D = style["conector"].join(span("jobdates", d) for d in dates)
    desc = description_html(fields["descripcion"], style["parrafo"])
    header = style["encabezado"]

    def joined(*parts):
        return sep.join(p for p in parts if p)

    if header == "fechas_derecha":
        top = f'<div class="fila"><b>{T}</b><span class="der">{D}</span></div><div>{joined(C, L)}</div>'
    elif header == "empresa_primero":
        top = f'<div class="fila"><b>{C}</b><span class="der">{L}</span></div><div class="fila"><i>{T}</i><span class="der">{D}</span></div>'
    elif header == "linea_unica":
        top = f'<div><b>{T}</b>{sep if T else ""}{joined(C, L, D)}</div>'
    elif header == "cargo_debajo":
        top = f'<div><b>{C}</b></div><div>{T}</div><div class="tenue">{joined(D, L)}</div>'
    elif header == "fechas_izquierda":
        return (f'<div class="paragraph"><div class="rejilla"><div class="izq">{D}<br>{L}</div>'
                f'<div class="cuerpo"><b>{T}</b><div>{C}</div>{desc}</div></div></div>')
    else:  # aleatorio
        top = random_header_html({"T": T, "C": C, "L": L, "D": D}, style["aleatorio"], sep)
    return f'<div class="paragraph">{top}{desc}</div>'


def random_header(rng: random.Random) -> dict:
    """El encabezado de los puestos de un documento "aleatorio": orden de los campos, renglones y estilos.

    Se empieza con el cargo o la empresa; los otros tres campos (en orden al azar) van en el mismo renglón tras un
    separador, a la derecha del renglón (uno por renglón) o en un renglón nuevo. Nunca en una columna aparte a la
    izquierda: ese acomodo es el de la plantilla apartada fechas_izquierda.
    """
    first = rng.choice("TC")
    others = ["C" if first == "T" else "T", "L", "D"]
    rng.shuffle(others)
    lines, rights = [[first]], [None]
    for element in others:
        r = rng.random()
        if r < 0.35:
            lines[-1].append(element)
        elif r < 0.65 and rights[-1] is None:
            rights[-1] = element
        else:
            lines.append([element])
            rights.append(None)
    return {"lineas": lines, "derecha": rights, "negrita": rng.choice(("T", "C", first)),
            "cursiva_cargo": rng.random() < 0.3, "mayusculas_empresa": rng.random() < 0.2,
            "fechas_tenues": rng.random() < 0.3, "cargo_grande": rng.random() < 0.2}


def random_header_html(parts: dict[str, str], spec: dict, sep: str) -> str:
    def decorate(element: str) -> str:
        html = parts[element]
        if not html:
            return ""
        if element == spec["negrita"]:
            html = f"<b>{html}</b>"
        if element == "T" and spec["cursiva_cargo"]:
            html = f"<i>{html}</i>"
        if element == "T" and spec["cargo_grande"]:
            html = f'<span style="font-size: 1.15em">{html}</span>'
        if element == "C" and spec["mayusculas_empresa"]:
            html = f'<span style="text-transform: uppercase">{html}</span>'
        if element == "D" and spec["fechas_tenues"]:
            html = f'<span class="tenue">{html}</span>'
        return html

    rows = []
    for line, right in zip(spec["lineas"], spec["derecha"]):
        left = sep.join(h for h in (decorate(e) for e in line) if h)
        right_html = decorate(right) if right else ""
        if right_html:
            rows.append(f'<div class="fila"><span>{left}</span><span class="der">{right_html}</span></div>')
        elif left:
            rows.append(f"<div>{left}</div>")
    return "".join(rows)


def page_style(style: dict) -> str:
    css = (f"@page {{ size: {style['papel']}; margin: {style['margen']}cm; }}"
           f" body {{ font-family: {style['letra']}; font-size: {style['tamano']}pt; line-height: {style['interlineado']}; }}"
           " .paragraph { margin: 0 0 8px; } .fila { display: flex; justify-content: space-between; gap: 14px; }"
           " .der { text-align: right; white-space: nowrap; } .tenue { color: #666; font-size: 0.92em; }"
           " .rejilla { display: flex; gap: 12px; } .izq { flex: 0 0 22%; font-size: 0.92em; color: #333; }"
           " .cuerpo { flex: 1; } .jobline { display: block; } .jobline ul { margin: 2px 0 0; padding-left: 18px; }"
           " .jobline p { margin: 2px 0 0; } " + style["titulos"])
    if style.get("vinetas"):
        css += f" .jobline ul {{ list-style-type: {style['vinetas']}; }}"
    if style["lateral"]:
        width = style["ancho_lateral"]
        css += (" .columnas { display: flex; gap: 16px; align-items: flex-start; }"
                f" .lateral {{ flex: 0 0 {width}%; background: {style['fondo_lateral']}; padding: 8px; font-size: 0.9em; }}"
                " .principal { flex: 1; } .lateral table, .lateral td { display: block; width: auto; }")
    return f"<style>{css}</style>"


def doc_style(rng: random.Random, plantilla: str) -> dict:
    lang = "es" if rng.random() < 0.4 else "en"
    style = {"idioma": lang, "encabezado": HEADER_OF[plantilla], "lateral": SIDEBAR_OF.get(plantilla),
            "separador": rng.choice(SEPARATORS), "fechas": rng.choice(DATE_STYLES[lang]),
            "vigente": rng.choice(PRESENT_WORDS[lang]), "conector": rng.choice(CONNECTORS[lang]),
            "parrafo": rng.random() < 0.25, "letra": rng.choice(FONTS), "tamano": rng.choice((9.5, 10, 10.5, 11, 11.5)),
            "interlineado": rng.choice((1.15, 1.25, 1.35)), "margen": rng.choice((1.0, 1.4, 1.8, 2.2)),
            "papel": rng.choice(("A4", "Letter")), "titulos": rng.choice(SECTION_STYLES),
            "ancho_lateral": rng.choice((26, 30, 34)), "fondo_lateral": rng.choice(("#eef2f6", "#f3efe8", "#ffffff", "#e9f3ec"))}
    if plantilla == ALEATORIA:  # sorteos extra después de los de siempre: las plantillas fijas no cambian
        style["aleatorio"] = random_header(rng)
        style["lateral"] = "izq" if rng.random() < 0.35 else None  # nunca a la derecha (plantilla apartada lateral_der)
        style["vinetas"] = rng.choice(("disc", "square", "circle", "'– '"))
    return style


def redesign(html: str, cv_id: str, plantilla: str) -> tuple[str, dict]:
    """El HTML del CV en la plantilla (página completa) y el estilo sorteado."""
    rng = random.Random(f"{cv_id}-{plantilla}")
    style = doc_style(rng, plantilla)
    soup = BeautifulSoup(html, "html.parser")
    for paragraph in soup.select("div.paragraph"):
        # Solo los puestos: párrafos con cargo o de una sección de experiencia. Educación también usa companyname
        # (la escuela) y jobcity, pero no se rearma: solo cambian sus marcadores.
        section = paragraph.find_parent("div", class_="section")
        is_job = paragraph.select_one("span.jobtitle") or (section and section.get("id", "").startswith("SECTION_EXPR"))
        fields = job_fields(paragraph) if is_job else None
        if fields is not None:
            paragraph.replace_with(BeautifulSoup(job_html(fields, style, rng), "html.parser"))
            continue
        place = rng.choice(PLACES_ES if style["idioma"] == "es" else PLACES_EN)
        replace = rng.random() < 0.85
        for el in paragraph.select("span.companyname, span.jobcity, span.jobstate"):
            text = el.get_text(" ", strip=True).lower()
            if replace and text in ("company name", "city", "state"):
                el.string = {"company name": company_name(rng, style["idioma"]), "city": place[0], "state": place[1]}[text]
    if style["idioma"] == "es":
        for title in soup.select("div.sectiontitle"):
            spanish = SECTION_ES.get(title.get_text(" ", strip=True).lower())
            if spanish:
                title.string = spanish
    document = soup.select_one("#document") or soup
    # Las secciones de primer nivel (en algunos HTML no son hijas directas de #document).
    sections = [s for s in document.find_all("div", class_="section") if not s.find_parent("div", class_="section")]
    if style["lateral"] and sections:
        header, sidebar, main = [], [], []
        for section in sections:
            code = re.match(r"SECTION_([A-Z]+)", section.get("id", ""))
            code = code.group(1) if code else ""
            (header if code == "NAME" else sidebar if code in SIDEBAR_CODES else main).append(section.extract())
        columns = soup.new_tag("div", attrs={"class": "columnas"})
        order = (("lateral", sidebar), ("principal", main))
        for name, items in (order if style["lateral"] == "izq" else order[::-1]):
            column = soup.new_tag("div", attrs={"class": name})
            for item in items:
                column.append(item)
            columns.append(column)
        document.insert(0, columns)
        for item in reversed(header):
            document.insert(0, item)
    body = str(soup)
    page = f'<!doctype html><html><head><meta charset="utf-8">{page_style(style)}</head><body>{body}</body></html>'
    return page, style


# ---------------------------------------------------------------------------------------------------------------------
# Generar: HTML -> PDF -> palabras, referencia y etiquetas
# ---------------------------------------------------------------------------------------------------------------------

def html_to_pdf(html_path, pdf_path) -> None:
    profile = DESIGN_DIR / "edge_perfiles" / str(os.getpid())  # un perfil por proceso: varias instancias a la vez
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={profile}",
                    f"--print-to-pdf={pdf_path}", html_path.resolve().as_uri()], check=True, timeout=180,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def build(task: tuple[str, str, str]) -> tuple[str, dict]:
    """Genera un documento (si no está ya) y devuelve (id, estadísticas de la alineación)."""
    cv_id, plantilla, html = task
    doc = doc_id(cv_id, plantilla)
    path = cache_path(doc)
    if path.exists():
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            data = json.load(fh)
        return doc, {"etiquetas": data["etiquetas"], **data["alineacion"], "idioma": data["estilo"]["idioma"]}
    page, style = redesign(html, cv_id, plantilla)
    html_path = DESIGN_DIR / "html" / f"{doc}.html"
    pdf_path = DESIGN_DIR / "pdf" / f"{doc}.pdf"
    html_path.write_text(page, encoding="utf-8")
    error = ""
    try:
        html_to_pdf(html_path, pdf_path)
        pages = reglas.read_pages(pdf_path)
    except Exception as exc:  # un PDF que no salió cuenta como CV sin texto
        pages, error = [], f"{type(exc).__name__}: {exc}"
    lines = crf.document(pages)["lineas"] if pages else []
    labels, stats = crf.align_labels(lines, page) if lines else ([], {"palabras": 0, "con_letras": 0, "alineadas": 0, "puestos": 0})
    data = {"paginas": pages, "referencia": kaggle_reference(page), "error": error, "plantilla": plantilla,
            "base": cv_id, "estilo": style, "etiquetas": crf.encode(labels), "alineacion": stats}
    temporary = path.with_suffix(".tmp")
    with gzip.open(temporary, "wt", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    temporary.replace(path)
    return doc, {"etiquetas": data["etiquetas"], **stats, "idioma": style["idioma"]}


def generate(cvs: list[dict], limit: int | None = None, processes: int = 6) -> dict:
    """Genera los documentos del plan y guarda sus etiquetas en LABELS_PATH. Devuelve {doc: {etiquetas, ...}}."""
    for folder in ("html", "pdf", "cache", "edge_perfiles"):
        (DESIGN_DIR / folder).mkdir(parents=True, exist_ok=True)
    csv.field_size_limit(10**9)
    with open(config.KAGGLE_CSV, encoding="utf-8") as fh:
        html = {r["ID"]: r["Resume_html"] for r in csv.DictReader(fh)}
    todo = plan(cvs)[:limit]
    started = time.perf_counter()
    out = {}
    with ProcessPoolExecutor(processes) as pool:
        for n, (doc, stats) in enumerate(pool.map(build, [(cv_id, t, html[cv_id]) for cv_id, t in todo], chunksize=4), 1):
            out[doc] = stats
            if n % 200 == 0:
                print(f"{n:,}/{len(todo):,} documentos ({time.perf_counter() - started:.0f} s)", flush=True)
    if limit is None:
        with gzip.open(LABELS_PATH, "wt", encoding="utf-8") as fh:
            json.dump(out, fh)
    print(f"{len(out):,} documentos en {time.perf_counter() - started:.0f} s")
    return out


def load_labels() -> dict:
    with gzip.open(LABELS_PATH, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def template_of(doc: str) -> str:
    return doc.split("__", 1)[1]


def report(labels: dict) -> list[str]:
    lines = ["# CRF: diseños generados desde el HTML de Kaggle desarrollo", "",
             f"{len(labels):,} documentos ({PER_CV} plantillas por CV). Apartadas en la validación: {', '.join(APARTADAS)}.", "",
             "| Plantilla | Documentos | Palabras | Alineadas (de las que tienen letras) | Con menos de 95 % alineado | Puestos (inicios) |",
             "|---|---|---|---|---|---|"]
    for plantilla in (*PLANTILLAS, ALEATORIA):
        rows = [v for d, v in labels.items() if template_of(d) == plantilla]
        letters = sum(r["con_letras"] for r in rows)
        aligned = sum(r["alineadas"] for r in rows)
        low = sum(not r["con_letras"] or r["alineadas"] / r["con_letras"] < 0.95 for r in rows)
        lines.append(f"| {plantilla} | {len(rows):,} | {sum(r['palabras'] for r in rows):,} | "
                     f"{aligned / letters:.1%} | {low} | {sum(r['puestos'] for r in rows):,} |")
    counts = Counter(code for v in labels.values() for code in v["etiquetas"])
    total = sum(counts.values())
    lines += ["", "| Etiqueta | Palabras | % |", "|---|---|---|"]
    lines += [f"| {crf.FROM_CODE[c]} | {n:,} | {n / total:.1%} |" for c, n in counts.most_common()]
    return lines


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--generar", action="store_true")
    parser.add_argument("--muestra", type=int, metavar="N")
    parser.add_argument("--procesos", type=int, default=6)
    args = parser.parse_args()
    cvs = reglas_kaggle.kaggle_cvs()
    if args.muestra:
        labels = generate(cvs, args.muestra, args.procesos)
        print("\n".join(report(labels)))
    if args.generar:
        labels = generate(cvs, None, args.procesos)
        lines = report(labels)
        out = config.EVAL_DIR / "crf" / "disenos.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))


if __name__ == "__main__":
    main()
