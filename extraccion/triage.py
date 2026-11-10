"""Triage de la v2: decide qué se le envía a Claude según el tipo de PDF.

Rutas:
- "imagenes": escaneos y fotos (PDF con capa OCR de ocrmypdf/Tesseract, o casi sin texto).
  Se envían solo imágenes de las páginas, para que Claude lea los píxeles y no copie los
  errores de la capa OCR.
- "portafolio": muchas páginas y casi todas sin fechas (CVs de diseño con proyectos en imágenes).
  Se envía un PDF con solo las páginas del currículum (las que tienen fechas).
- "pdf": todo lo demás. Se envía el PDF completo.
"""
import io
import json
import re
from functools import lru_cache
from pathlib import Path

import pdfplumber
import pypdfium2 as pdfium

from extraccion import config

YEAR = re.compile(r"\b(19|20)\d{2}\b")
OCR_PRODUCERS = ("ocrmypdf", "tesseract")


@lru_cache(maxsize=None)
def triage(pdf_path: Path) -> dict:
    """Ruta, páginas a enviar y motivo para un PDF (índices de página desde 0)."""
    with pdfplumber.open(pdf_path) as pdf:
        meta = pdf.metadata or {}
        texts = [page.extract_text() or "" for page in pdf.pages]
    producer = " ".join(str(meta.get(key, "")) for key in ("Creator", "Producer")).lower()
    pages = len(texts)
    chars_per_page = sum(len(t) for t in texts) / max(1, pages)
    dated = [i for i, text in enumerate(texts) if YEAR.search(text)]

    if any(name in producer for name in OCR_PRODUCERS) or chars_per_page < config.IMAGE_ROUTE_MAX_CHARS_PER_PAGE:
        reason = "capa OCR de ocrmypdf/Tesseract" if any(n in producer for n in OCR_PRODUCERS) else "casi sin texto"
        return {"ruta": "imagenes", "paginas_enviadas": list(range(min(pages, config.IMAGE_ROUTE_MAX_PAGES))),
                "paginas_totales": pages, "tiene_portafolio": False, "motivo": reason}

    undated_share = 1 - len(dated) / max(1, pages)
    if pages >= config.PORTFOLIO_MIN_PAGES and undated_share >= config.PORTFOLIO_MIN_UNDATED_SHARE:
        selected = dated or [max(range(pages), key=lambda i: len(texts[i]))]
        return {"ruta": "portafolio", "paginas_enviadas": selected, "paginas_totales": pages, "tiene_portafolio": True,
                "motivo": f"{pages} páginas, {undated_share:.0%} sin fechas"}

    return {"ruta": "pdf", "paginas_enviadas": list(range(pages)), "paginas_totales": pages, "tiene_portafolio": False,
            "motivo": "PDF digital"}


def page_images(pdf_path: Path, pages: list[int]) -> list[bytes]:
    """Páginas renderizadas como JPEG con el lado largo de IMAGE_LONG_EDGE_PX píxeles."""
    document = pdfium.PdfDocument(pdf_path)
    images = []
    for index in pages:
        page = document[index]
        scale = config.IMAGE_LONG_EDGE_PX / max(page.get_size())
        image = page.render(scale=scale).to_pil().convert("RGB")
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=config.JPEG_QUALITY)
        images.append(buffer.getvalue())
    return images


def subset_pdf(pdf_path: Path, pages: list[int]) -> bytes:
    """Un PDF nuevo con solo las páginas indicadas (conserva la capa de texto)."""
    source = pdfium.PdfDocument(pdf_path)
    subset = pdfium.PdfDocument.new()
    subset.import_pages(source, pages)
    buffer = io.BytesIO()
    subset.save(buffer)
    return buffer.getvalue()


def write_report(entries: list[dict]) -> Path:
    """Guarda la ruta elegida para cada CV en salidas/triage.json."""
    report = {e["cv_id"]: triage(config.ROOT / e["ruta"]) for e in entries}
    path = config.OUT_DIR / "triage.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return path
