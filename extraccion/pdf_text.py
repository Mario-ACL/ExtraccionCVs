"""Extracción y limpieza del texto de un PDF (brazo de texto y verificación de anclaje)."""
import re
import unicodedata
from pathlib import Path

import pdfplumber

ZERO_WIDTH = re.compile("[­​‌‍⁠﻿]")
PRIVATE_USE = re.compile("[-\U000f0000-\U000ffffd\U00100000-\U0010fffd]")
CID = re.compile(r"\(cid:\d+\)")
SPACES = re.compile(r"[ \t ]+")
BLANK_LINES = re.compile(r"\n{3,}")
OCR_PRODUCERS = ("ocrmypdf", "tesseract")


def extract_text(pdf_path: Path) -> tuple[str, dict]:
    """Devuelve el texto crudo (páginas separadas por una línea en blanco) y estadísticas del PDF."""
    with pdfplumber.open(pdf_path) as pdf:
        pages = [page.extract_text() or "" for page in pdf.pages]
        meta = pdf.metadata or {}
    raw = "\n\n".join(pages)
    producer = " ".join(str(meta.get(key, "")) for key in ("Creator", "Producer")).lower()
    stats = {
        "paginas": len(pages),
        "caracteres_crudos": len(raw),
        "caracteres_por_pagina": round(len(raw) / max(1, len(pages))),
        "glifos_uso_privado": len(PRIVATE_USE.findall(raw)),
        "glifos_cid": len(CID.findall(raw)),
        "ancho_cero": len(ZERO_WIDTH.findall(raw)),
        "capa_ocr": any(name in producer for name in OCR_PRODUCERS),
    }
    return raw, stats


def page_texts(pdf_path: Path) -> list[str]:
    """Texto crudo de cada página, en el mismo orden que el PDF."""
    with pdfplumber.open(pdf_path) as pdf:
        return [page.extract_text() or "" for page in pdf.pages]


def clean_text(raw: str) -> str:
    """Normaliza Unicode y quita íconos, caracteres invisibles y glifos sin mapear."""
    text = unicodedata.normalize("NFKC", raw)
    text = PRIVATE_USE.sub(" ", text)
    text = ZERO_WIDTH.sub("", text)
    text = CID.sub(" ", text)
    lines = [SPACES.sub(" ", line).strip() for line in text.split("\n")]
    return BLANK_LINES.sub("\n\n", "\n".join(lines)).strip()


def normalize_for_match(text: str) -> str:
    """Forma comparable de un texto: minúsculas, sin acentos ni puntuación."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^\w]+", " ", text).strip()
