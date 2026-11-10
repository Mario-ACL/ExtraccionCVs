"""Arma la muestra del experimento sin llamar a la API.

- Los 22 CVs de Necodex (IDs anónimos nec_01 ... nec_22, en orden alfabético de archivo).
- Un CV de Kaggle por categoría (24), elegido al azar con semilla fija entre los que tienen al
  menos un puesto etiquetado y una longitud normal.
- Para cada CV: texto limpio en salidas/textos/ y estadísticas en salidas/manifiesto.json.
- Para Kaggle: la respuesta de referencia (secciones y puestos) sacada del HTML original.

Uso: uv run python -m extraccion.sample
"""
import csv
import json
import random
import re
import sys
from collections import defaultdict

from bs4 import BeautifulSoup

from extraccion import config
from extraccion.dates import normalize_date
from extraccion.pdf_text import clean_text, extract_text

SECTION_RULES = [
    ("experiencia", ("experience", "work history", "employment")),
    ("educacion", ("education",)),
    ("habilidades", ("skill", "highlight", "qualification", "competenc", "expertise")),
    ("idiomas", ("language",)),
    ("certificaciones", ("certif", "licens")),
    ("proyectos", ("project",)),
    ("perfil", ("summary", "profile", "overview", "objective", "about")),
    ("contacto", ("personal information", "contact")),
]


def section_type(title: str) -> str:
    lowered = title.lower()
    for kind, keys in SECTION_RULES:
        if any(key in lowered for key in keys):
            return kind
    return "otros"


def kaggle_reference(html: str) -> dict:
    """Secciones y puestos tal como los marca el HTML de LiveCareer."""
    soup = BeautifulSoup(html, "html.parser")
    sections = []
    for section in soup.select("div.section"):
        title_el = section.select_one("div.sectiontitle")
        title = title_el.get_text(" ", strip=True) if title_el else ""
        code = re.match(r"SECTION_([A-Z]+)", section.get("id", ""))
        sections.append({
            "encabezado": title,
            "codigo": code.group(1) if code else "",
            "tipo": section_type(title) if title else "",
        })

    jobs = []
    for title_el in soup.select("span.jobtitle"):
        block = title_el.find_parent("div", class_="paragraph") or title_el.parent
        dates = [el.get_text(" ", strip=True) for el in block.select("span.jobdates")]
        start, _ = normalize_date(dates[0]) if dates else ("", False)
        # Algunos HTML repiten el conector ("Nov 2003 to to to Apr 2004"): la fecha final es el último valor
        # que sí es una fecha o "Current", no el segundo elemento.
        end, current = "", False
        for text in dates[1:]:
            value = normalize_date(text)
            if value != ("", False):
                end, current = value
        # Si en el PDF solo se ve una fecha (el otro extremo del rango está vacío en el HTML), se aplica la regla
        # del prompt para fechas únicas: es inicio y también fin.
        visible = [normalize_date(text)[0] for text in dates if normalize_date(text) != ("", False)]
        if len(visible) == 1 and visible[0] and not current:
            start = end = visible[0]
        company = block.select_one("span.companyname")
        city = block.select_one("span.jobcity")
        state = block.select_one("span.jobstate")
        description = block.select_one("span.jobline")
        jobs.append({
            "puesto": title_el.get_text(" ", strip=True),
            "empresa": company.get_text(" ", strip=True) if company else "",
            "ubicacion": ", ".join(el.get_text(" ", strip=True) for el in (city, state) if el),
            "fechas_texto": " to ".join(dates),
            "inicio": start,
            "fin": end,
            "actual": current,
            "descripcion": description.get_text("\n", strip=True) if description else "",
        })
    return {"secciones": sections, "experiencias": jobs}


def necodex_entries() -> list[dict]:
    files = sorted(p for p in config.NECODEX_DIR.glob("*.pdf") if not p.name.startswith("._"))
    return [
        {"cv_id": f"nec_{i:02d}", "fuente": "necodex", "ruta": str(p.relative_to(config.ROOT)), "categoria": ""}
        for i, p in enumerate(files, 1)
    ]


def kaggle_entries() -> tuple[list[dict], dict]:
    csv.field_size_limit(10**9)
    with open(config.KAGGLE_CSV, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    eligible = defaultdict(list)
    for row in rows:
        pdf = config.KAGGLE_PDF_DIR / row["Category"] / f"{row['ID']}.pdf"
        has_job = 'class="jobtitle"' in row["Resume_html"]
        size_ok = config.KAGGLE_MIN_CHARS <= len(row["Resume_str"]) <= config.KAGGLE_MAX_CHARS
        if has_job and size_ok and pdf.exists():
            eligible[row["Category"]].append(row)

    rng = random.Random(config.KAGGLE_SEED)
    entries, references = [], {}
    for category in sorted(eligible):
        row = rng.choice(sorted(eligible[category], key=lambda r: int(r["ID"])))
        cv_id = f"kag_{category.lower()}_{row['ID']}"
        pdf = config.KAGGLE_PDF_DIR / category / f"{row['ID']}.pdf"
        entries.append({"cv_id": cv_id, "fuente": "kaggle", "ruta": str(pdf.relative_to(config.ROOT)), "categoria": category})
        references[cv_id] = kaggle_reference(row["Resume_html"])
    return entries, references


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    for folder in (config.OUT_DIR, config.TEXT_DIR, config.REF_DIR):
        folder.mkdir(parents=True, exist_ok=True)

    kaggle, references = kaggle_entries()
    entries = necodex_entries() + kaggle

    for entry in entries:
        raw, stats = extract_text(config.ROOT / entry["ruta"])
        text = clean_text(raw)
        (config.TEXT_DIR / f"{entry['cv_id']}.txt").write_text(text, encoding="utf-8")
        entry.update(stats, caracteres_limpios=len(text), tamano_kb=round((config.ROOT / entry["ruta"]).stat().st_size / 1024))

    for cv_id, reference in references.items():
        (config.REF_DIR / f"{cv_id}.json").write_text(json.dumps(reference, ensure_ascii=False, indent=1), encoding="utf-8")

    config.MANIFEST.write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")

    by_source = defaultdict(list)
    for entry in entries:
        by_source[entry["fuente"]].append(entry)
    for source, items in by_source.items():
        pages = sum(e["paginas"] for e in items)
        print(f"{source}: {len(items)} CVs, {pages} páginas, "
              f"{sum(e['capa_ocr'] for e in items)} con capa OCR, "
              f"{sum(e['caracteres_limpios'] < 200 * e['paginas'] for e in items)} con poco texto")
    jobs = sum(len(r["experiencias"]) for r in references.values())
    print(f"Referencias de Kaggle: {len(references)} CVs, {jobs} puestos etiquetados")
    print(f"Manifiesto: {config.MANIFEST.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()
