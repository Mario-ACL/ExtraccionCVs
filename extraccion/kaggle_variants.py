"""Prueba con CVs de Kaggle en varios formatos: originales, en español, escaneos, dos columnas y fotos.

Toma 20 de los 24 CVs de Kaggle de la muestra (sin kag_fitness_12092347, cuya referencia está incompleta),
los reparte en dos grupos de 10 (A y B) y arma estas variantes:

- kag_es_<id> (grupo A): el HTML original traducido al español con Claude Haiku, conservando etiquetas y
  clases, y convertido a PDF con Microsoft Edge sin interfaz. Su referencia sale del HTML traducido con el
  mismo parser que la original (los tipos de sección se toman de la original, que están en el mismo orden).
  La traducción se guarda y no se repite.
- kag_img_<id> (grupo B): cada página del PDF original como la imagen de un escaneo (gris, 150 ppp,
  ligeramente girada, con ruido y compresión JPEG), en un PDF sin capa de texto.
- kag_2col_<id> y kag_es2col_<id> (5 de B en inglés y 5 de A en español): el HTML en un diseño de dos
  columnas, con habilidades, educación, idiomas y otras secciones cortas en una barra lateral.
- kag_foto_<id> y kag_esfoto_<id> (los otros 5 de B en inglés y 5 de A en español): cada página como una
  foto de celular (perspectiva, iluminación dispareja, tono cálido, desenfoque, ruido y baja resolución),
  en un PDF sin capa de texto.

Cada variante usa la referencia de su fuente (original o traducción). Las entradas se agregan al manifiesto
con fuente kaggle_es, kaggle_img, kaggle_2col o kaggle_foto y el grupo "kaggle_prueba" (que también marca a
los 20 originales), para correrlas con `extraccion.run --fuente kaggle_prueba`. Los PDFs quedan en
salidas/kaggle_variantes/.

Sin --ejecutar no traduce: arma las variantes que no necesitan traducción y estima el costo de la que falte.

Uso: uv run python -m extraccion.kaggle_variants [--ejecutar]
"""
import argparse
import csv
import io
import json
import random
import re
import subprocess
import sys

import anthropic
import pypdfium2 as pdfium
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from PIL import Image, ImageChops, ImageFilter

from extraccion import config
from extraccion.pdf_text import clean_text, extract_text
from extraccion.sample import kaggle_reference

EXCLUDED = {"kag_fitness_12092347"}   # referencia incompleta (ver EXPERIMENTO_V1.md)
SAMPLE_SIZE = 20
VARIANT_DIR = config.OUT_DIR / "kaggle_variantes"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
SCAN_DPI = 150
PHOTO_DPI = 120
PAGE_STYLE = "<style>@page { size: A4; margin: 1.6cm; } body { font-family: 'Times New Roman', serif; font-size: 10.5pt; }</style>"
TWO_COLUMN_STYLE = (
    "<style>@page { size: A4; margin: 1.2cm; } body { font-family: Arial, sans-serif; font-size: 9.5pt; }"
    " .columnas { display: flex; gap: 16px; align-items: flex-start; }"
    " .lateral { flex: 0 0 31%; background: #e8eef4; padding: 8px; font-size: 8.5pt; }"
    " .principal { flex: 1; } .sectiontitle { font-weight: bold; text-transform: uppercase; margin-top: 8px; }"
    " .lateral table, .lateral td { display: block; width: auto; }</style>"
)
# Secciones de LiveCareer que van en la barra lateral del diseño de dos columnas (por el código de su id).
SIDEBAR_CODES = ("SKLL", "HILT", "EDUC", "LANG", "CERT", "INTR", "AFIL", "CNTC", "ADDI", "ACCM", "SKIL")
TRANSLATE_SYSTEM = (
    "Traduces currículums en HTML del inglés al español de México. Devuelve el mismo HTML con todo el texto visible "
    "traducido y nada más (sin explicaciones ni bloques de código).\n"
    "- Conserva exactamente todas las etiquetas, atributos, clases e identificadores, en el mismo orden.\n"
    "- Traduce títulos de sección, cargos, descripciones, habilidades y títulos académicos de forma natural, como los "
    "escribiría una persona en su CV.\n"
    "- No traduzcas nombres propios: empresas, instituciones, ciudades, estados, marcas, productos ni tecnologías. "
    "Deja igual los marcadores genéricos como \"Company Name\", \"City\" y \"State\".\n"
    "- En las fechas, traduce los meses con su abreviatura en español (\"Aug 2014\" → \"ago 2014\") y \"Current\" o "
    "\"Present\" → \"Actualidad\"."
)


def kaggle_html() -> dict[str, str]:
    csv.field_size_limit(10**9)
    with open(config.KAGGLE_CSV, encoding="utf-8") as fh:
        return {row["ID"]: row["Resume_html"] for row in csv.DictReader(fh)}


def choose(entries: list[dict]) -> tuple[list[dict], list[dict]]:
    """Los 20 originales de la prueba, repartidos en dos grupos de 10 (español e imagen)."""
    candidates = sorted((e for e in entries if e["fuente"] == "kaggle" and e["cv_id"] not in EXCLUDED), key=lambda e: e["cv_id"])
    chosen = sorted(random.Random(config.KAGGLE_SEED).sample(candidates, SAMPLE_SIZE), key=lambda e: e["cv_id"])
    return chosen[0::2], chosen[1::2]


def kaggle_id(entry: dict) -> str:
    return entry["cv_id"].rsplit("_", 1)[1]


def html_page(body: str, style: str = PAGE_STYLE) -> str:
    return f'<!doctype html><html lang="es"><head><meta charset="utf-8">{style}</head><body>{body}</body></html>'


def two_column(body: str) -> str:
    """El mismo HTML con las secciones cortas en una barra lateral y el nombre arriba, a todo lo ancho."""
    soup = BeautifulSoup(body, "html.parser")
    document = soup.select_one("#document") or soup
    sections = document.find_all("div", class_="section", recursive=False)
    header, sidebar, main = [], [], []
    for section in sections:
        code = re.match(r"SECTION_([A-Z]+)", section.get("id", ""))
        code = code.group(1) if code else ""
        (header if code == "NAME" else sidebar if code in SIDEBAR_CODES else main).append(section.extract())
    columns = soup.new_tag("div", attrs={"class": "columnas"})
    for name, items in (("lateral", sidebar), ("principal", main)):
        column = soup.new_tag("div", attrs={"class": name})
        for item in items:
            column.append(item)
        columns.append(column)
    document.clear()
    for item in header:
        document.append(item)
    document.append(columns)
    return str(soup)


def html_to_pdf(html_path, pdf_path) -> None:
    profile = VARIANT_DIR / "edge_perfil"
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={profile}",
                    f"--print-to-pdf={pdf_path}", html_path.resolve().as_uri()], check=True, timeout=120)


def translate(client: anthropic.Anthropic, html: str) -> tuple[str, float]:
    with client.messages.stream(
        model=config.MODEL, max_tokens=config.MAX_TOKENS, system=TRANSLATE_SYSTEM,
        messages=[{"role": "user", "content": html}], output_config={"effort": "low"},
    ) as stream:
        message = stream.get_final_message()
    if message.stop_reason != "end_turn":
        raise RuntimeError(f"traducción incompleta ({message.stop_reason})")
    text = next(block.text for block in message.content if block.type == "text").strip()
    text = re.sub(r"^```(?:html)?\s*|\s*```$", "", text)
    return text, config.cost_usd(config.MODEL, message.usage.input_tokens, message.usage.output_tokens)


def same_structure(original: dict, translated: dict) -> bool:
    return (len(original["secciones"]) == len(translated["secciones"])
            and len(original["experiencias"]) == len(translated["experiencias"])
            and all(a["inicio"] == b["inicio"] and a["fin"] == b["fin"] and a["actual"] == b["actual"]
                    for a, b in zip(original["experiencias"], translated["experiencias"])))


def scan_like(pdf_path, out_path, seed: int) -> int:
    """PDF de imágenes que simula un escaneo del PDF original. Devuelve el número de páginas."""
    rng = random.Random(seed)
    pages = []
    for page in pdfium.PdfDocument(pdf_path):
        image = page.render(scale=SCAN_DPI / 72).to_pil().convert("L")
        image = image.rotate(rng.uniform(-1.2, 1.2), resample=Image.BICUBIC, fillcolor=245)
        image = image.filter(ImageFilter.GaussianBlur(0.5))
        image = Image.blend(image, Image.effect_noise(image.size, 40), 0.06)
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=55)
        pages.append(Image.open(buffer))
    pages[0].save(out_path, "PDF", resolution=SCAN_DPI, save_all=True, append_images=pages[1:])
    return len(pages)


def photo_like(pdf_path, out_path, seed: int) -> int:
    """PDF de imágenes que simula fotos de celular del PDF: perspectiva, luz dispareja, tono cálido y baja resolución."""
    rng = random.Random(seed)
    pages = []
    for page in pdfium.PdfDocument(pdf_path):
        image = page.render(scale=PHOTO_DPI / 72).to_pil().convert("RGB")
        width, height = image.size

        def jitter(size):
            return size * rng.uniform(-0.05, 0.05)

        # Esquinas de origen (sup. izq., inf. izq., inf. der., sup. der.) desplazadas: la hoja queda en perspectiva
        # y donde la esquina cae fuera de la página se ve la mesa.
        quad = (jitter(width), jitter(height), jitter(width), height + jitter(height),
                width + jitter(width), height + jitter(height), width + jitter(width), jitter(height))
        image = image.transform((width, height), Image.Transform.QUAD, quad, Image.Resampling.BICUBIC, fillcolor=(96, 84, 72))
        light = Image.linear_gradient("L").rotate(rng.uniform(0, 360), fillcolor=128).resize((width, height))
        light = light.point(lambda v: int(150 + v * 105 / 255))
        image = ImageChops.multiply(image, Image.merge("RGB", (light, light, light)))
        image = ImageChops.multiply(image, Image.new("RGB", image.size, (255, 242, 222)))
        image = image.filter(ImageFilter.GaussianBlur(0.8))
        image = Image.blend(image, Image.merge("RGB", [Image.effect_noise(image.size, 50)] * 3), 0.05)
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=50)
        pages.append(Image.open(buffer))
    pages[0].save(out_path, "PDF", resolution=PHOTO_DPI, save_all=True, append_images=pages[1:])
    return len(pages)


def copy_reference_and_text(cv_id: str, source_id: str, text_from=None) -> None:
    """La referencia de la variante es la de su fuente; el texto, el de su propio PDF o (si no tiene capa) el de la fuente."""
    (config.REF_DIR / f"{cv_id}.json").write_bytes((config.REF_DIR / f"{source_id}.json").read_bytes())
    if text_from is None:
        (config.TEXT_DIR / f"{cv_id}.txt").write_bytes((config.TEXT_DIR / f"{source_id}.txt").read_bytes())
    else:
        raw, _ = extract_text(text_from)
        (config.TEXT_DIR / f"{cv_id}.txt").write_text(clean_text(raw), encoding="utf-8")


def spanish_body(client, cv_id: str, html: str, reference: dict) -> tuple[str | None, float]:
    """El HTML traducido: el guardado si ya existe; si no, lo traduce (hasta dos intentos)."""
    saved = VARIANT_DIR / "html_es" / f"{cv_id}.html"
    if saved.exists():
        return BeautifulSoup(saved.read_text(encoding="utf-8"), "html.parser").body.decode_contents(), 0.0
    if client is None:
        return None, 0.0
    spent = 0.0
    for attempt in (1, 2):
        translated, cost = translate(client, html)
        spent += cost
        if same_structure(reference, kaggle_reference(translated)):
            return translated, spent
        print(f"{cv_id}: la traducción cambió la estructura (intento {attempt})")
    return None, spent


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ejecutar", action="store_true", help="Traducir con Claude los CVs que falten")
    args = parser.parse_args()

    entries = json.loads(config.MANIFEST.read_text(encoding="utf-8"))
    group_a, group_b = choose(entries)
    for folder in (VARIANT_DIR / "html_es", VARIANT_DIR / "html_2col", VARIANT_DIR / "pdf"):
        folder.mkdir(parents=True, exist_ok=True)
    existing = {e["cv_id"] for e in entries}
    new_entries, spent = [], 0.0

    def add(cv_id: str, source: str, pdf_path, original: dict, base: str, pages: int | None = None, language: str = "en"):
        stats = {"paginas": pages} if pages is not None else extract_text(pdf_path)[1]
        new_entries.append({"cv_id": cv_id, "fuente": source, "ruta": str(pdf_path.relative_to(config.ROOT)),
                            "categoria": original["categoria"], "original": original["cv_id"], "base": base,
                            "idioma_variante": language, **stats})
        print(f"{cv_id}: {source}, {new_entries[-1]['paginas']} páginas")

    html_by_id = kaggle_html()
    client = None
    if args.ejecutar:
        load_dotenv(config.ROOT / ".env")
        client = anthropic.Anthropic(max_retries=5)

    # Grupo A: traducción al español; de ahí, dos columnas (5) y fotos (5).
    for n, original in enumerate(group_a):
        kid = kaggle_id(original)
        cv_id = f"kag_es_{kid}"
        reference = json.loads((config.REF_DIR / f"{original['cv_id']}.json").read_text(encoding="utf-8"))
        body, cost = spanish_body(client, cv_id, html_by_id[kid], reference)
        spent += cost
        if body is None:
            print(f"{cv_id}: falta la traducción (usa --ejecutar)" if client is None else f"{cv_id}: se omite")
            continue
        spanish_reference = kaggle_reference(body)
        for section, source in zip(spanish_reference["secciones"], reference["secciones"]):
            section["tipo"] = source["tipo"]
        html_path = VARIANT_DIR / "html_es" / f"{cv_id}.html"
        html_path.write_text(html_page(body), encoding="utf-8")
        pdf_path = VARIANT_DIR / "pdf" / f"{cv_id}.pdf"
        html_to_pdf(html_path, pdf_path)
        (config.REF_DIR / f"{cv_id}.json").write_text(json.dumps(spanish_reference, ensure_ascii=False, indent=1), encoding="utf-8")
        raw, _ = extract_text(pdf_path)
        (config.TEXT_DIR / f"{cv_id}.txt").write_text(clean_text(raw), encoding="utf-8")
        add(cv_id, "kaggle_es", pdf_path, original, original["cv_id"], language="es")

        if n < len(group_a) // 2:
            variant_id = f"kag_es2col_{kid}"
            variant_html = VARIANT_DIR / "html_2col" / f"{variant_id}.html"
            variant_html.write_text(html_page(two_column(body), TWO_COLUMN_STYLE), encoding="utf-8")
            variant_pdf = VARIANT_DIR / "pdf" / f"{variant_id}.pdf"
            html_to_pdf(variant_html, variant_pdf)
            copy_reference_and_text(variant_id, cv_id, text_from=variant_pdf)
            add(variant_id, "kaggle_2col", variant_pdf, original, cv_id, language="es")
        else:
            variant_id = f"kag_esfoto_{kid}"
            variant_pdf = VARIANT_DIR / "pdf" / f"{variant_id}.pdf"
            pages = photo_like(pdf_path, variant_pdf, seed=int(kid))
            copy_reference_and_text(variant_id, cv_id)
            add(variant_id, "kaggle_foto", variant_pdf, original, cv_id, pages=pages, language="es")

    # Grupo B: escaneo; de ahí, dos columnas (5) y fotos (5), en inglés.
    for n, original in enumerate(group_b):
        kid = kaggle_id(original)
        source_pdf = config.ROOT / original["ruta"]
        cv_id = f"kag_img_{kid}"
        out = VARIANT_DIR / "pdf" / f"{cv_id}.pdf"
        pages = scan_like(source_pdf, out, seed=int(kid))
        copy_reference_and_text(cv_id, original["cv_id"])
        add(cv_id, "kaggle_img", out, original, original["cv_id"], pages=pages)

        if n < len(group_b) // 2:
            variant_id = f"kag_2col_{kid}"
            variant_html = VARIANT_DIR / "html_2col" / f"{variant_id}.html"
            variant_html.write_text(html_page(two_column(html_by_id[kid]), TWO_COLUMN_STYLE), encoding="utf-8")
            variant_pdf = VARIANT_DIR / "pdf" / f"{variant_id}.pdf"
            html_to_pdf(variant_html, variant_pdf)
            copy_reference_and_text(variant_id, original["cv_id"], text_from=variant_pdf)
            add(variant_id, "kaggle_2col", variant_pdf, original, original["cv_id"])
        else:
            variant_id = f"kag_foto_{kid}"
            variant_pdf = VARIANT_DIR / "pdf" / f"{variant_id}.pdf"
            pages = photo_like(source_pdf, variant_pdf, seed=int(kid))
            copy_reference_and_text(variant_id, original["cv_id"])
            add(variant_id, "kaggle_foto", variant_pdf, original, original["cv_id"], pages=pages)

    originals = {e["cv_id"] for e in group_a + group_b}
    for entry in entries:
        if entry["cv_id"] in originals:
            entry["grupo"] = "kaggle_prueba"
    for entry in new_entries:
        entry["grupo"] = "kaggle_prueba"
    entries = [e for e in entries if e["cv_id"] not in {n["cv_id"] for n in new_entries}] + new_entries
    config.MANIFEST.write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")
    added = len([n for n in new_entries if n["cv_id"] not in existing])
    print(f"Manifiesto: {len(originals)} originales y {len(new_entries)} variantes en el grupo kaggle_prueba "
          f"({added} nuevas) | traducción: ${spent:.4f} USD")


if __name__ == "__main__":
    main()
