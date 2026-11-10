"""Definición de cada brazo: qué se le envía a Claude y cómo se interpreta la respuesta.

Lo usan tanto las llamadas en vivo (run.py) como la Batch API (batch.py), para que una misma
solicitud sea idéntica por cualquiera de las dos vías.

Brazos:
- texto, pdf: v1.
- v2: PDF con triage (imágenes para escaneos, solo páginas del currículum para portafolios).
- v2_punteros (experimento E): como v2, pero en los PDF digitales se agrega el texto con líneas
  numeradas y la descripción se pide como rangos de líneas. Los escaneos siguen igual que en v2.
- v2_amplio (experimento H): como v2, pero además pide educación e idiomas.
- v3: la misma entrada que v2, con el prompt rediseñado y el esquema completo (toda la información del CV).
- v3_medio: v3 con esfuerzo medio en lugar de bajo.
- v3_revision: segunda pasada; recibe el CV y la respuesta de v3 y devuelve la extracción corregida.
- v31, v31_medio, v31_alto y v31_revision: lo mismo con el prompt v3.1 (reglas agregadas tras comparar la v3 con la
  primera referencia).
- v32 y v32_alto: el prompt v3.2 (reglas agregadas tras revisar los errores de la v3.1 en Necodex y en Kaggle).
- v33 y v33_alto: el prompt v3.3, el de producción (las últimas reglas sobre la v3.2).
- referencia: el prompt v3.2 con Claude Opus 5.5 y esfuerzo alto, como clave de respuestas para puntuar los demás
  brazos (la v3.3 solo agrega reglas que la clave ya seguía).
- referencia_v3 y referencia_v31: las claves anteriores, con los prompts v3 y v3.1.
"""
import json
from functools import lru_cache
from pathlib import Path

from extraccion import config
from extraccion.pdf_text import clean_text, page_texts
from extraccion.prompt import (PART_INSTRUCTIONS, PORTFOLIO_INTRO, SYSTEM_PROMPT, SYSTEM_PROMPT_POINTERS, SYSTEM_PROMPT_V3,
                               SYSTEM_PROMPT_V31, SYSTEM_PROMPT_V32, SYSTEM_PROMPT_V33, SYSTEM_PROMPT_WIDE, image_messages, pdf_bytes_messages, pdf_messages,
                               text_messages, with_draft, with_numbered_lines, with_text)
from extraccion.schema import (FULL_PARTS, OUTPUT_SCHEMA, OUTPUT_SCHEMA_POINTERS, OUTPUT_SCHEMA_WIDE, CVExtraction,
                               FullExtraction, clean_extraction, PointerExtraction, WideExtraction, part_schema, project_to_v2,
                               rebuild_from_pointers)
from extraccion.triage import page_images, subset_pdf, triage

FULL_ARMS = ("v3", "v3_medio", "v3_revision", "v31", "v31_medio", "v31_alto", "v31_revision", "v32", "v32_alto",
             "v33", "v33_alto", "referencia", "referencia_v3", "referencia_v31")
V3_PROMPT_ARMS = ("v3", "v3_medio", "v3_revision", "referencia_v3")
V31_PROMPT_ARMS = ("v31", "v31_medio", "v31_alto", "v31_revision", "referencia_v31")
V32_PROMPT_ARMS = ("v32", "v32_alto", "referencia")


def full_prompt(arm: str) -> str:
    if arm in V3_PROMPT_ARMS:
        return SYSTEM_PROMPT_V3
    if arm in V31_PROMPT_ARMS:
        return SYSTEM_PROMPT_V31
    return SYSTEM_PROMPT_V32 if arm in V32_PROMPT_ARMS else SYSTEM_PROMPT_V33


def uses_triage(arm: str) -> bool:
    return arm not in ("texto", "pdf")


@lru_cache(maxsize=None)
def numbered_lines(pdf_path: Path, pages: tuple[int, ...]) -> list[str]:
    """Líneas no vacías del texto limpio de las páginas indicadas (las que se numeran para los punteros)."""
    texts = page_texts(pdf_path)
    text = clean_text("\n\n".join(texts[i] for i in pages))
    return [line for line in text.split("\n") if line.strip()]


def v2_messages(path: Path) -> list[dict]:
    plan = triage(path)
    if plan["ruta"] == "imagenes":
        return image_messages(page_images(path, plan["paginas_enviadas"]))
    if plan["ruta"] == "portafolio":
        return pdf_bytes_messages(subset_pdf(path, plan["paginas_enviadas"]), PORTFOLIO_INTRO)
    return pdf_messages(path)


def build_request(entry: dict, arm: str) -> dict:
    """system, messages, esquema, modelo y esfuerzo para un CV y brazo, más el modo con que se interpreta la respuesta.

    En los brazos de la v3 la solicitud lleva "partes": una solicitud por parte del esquema (FULL_PARTS),
    cada una con los mismos campos que una solicitud normal.
    """
    settings = {"modelo": config.ARM_MODEL.get(arm, config.MODEL), "esfuerzo": config.ARM_EFFORT.get(arm, config.EFFORT)}
    if arm in FULL_ARMS:
        return {"system": full_prompt(arm), "modo": "completo", **settings, "partes": _full_parts(entry, arm, settings)}
    return {**_content(entry, arm), **settings}


def _full_parts(entry: dict, arm: str, settings: dict) -> list[dict]:
    path = config.ROOT / entry["ruta"]
    draft = None
    if arm.endswith("_revision"):
        draft_arm = arm.removesuffix("_revision")
        draft_path = config.RESP_DIR / draft_arm / f"{entry['cv_id']}.json"
        draft = json.loads(draft_path.read_text(encoding="utf-8")).get("completo") if draft_path.exists() else None
        if draft is None:
            raise FileNotFoundError(f"{arm} necesita la respuesta de {draft_arm} para {entry['cv_id']}")
    parts = []
    for part, keys in FULL_PARTS.items():
        messages = with_text(v2_messages(path), PART_INSTRUCTIONS[part])
        if draft is not None:
            messages = with_draft(messages, {key: draft[key] for key in keys})
        parts.append({"parte": part, "system": full_prompt(arm), "schema": part_schema(part), "messages": messages, **settings})
    return parts


def _content(entry: dict, arm: str) -> dict:
    path = config.ROOT / entry["ruta"]
    if arm == "texto":
        text = (config.TEXT_DIR / f"{entry['cv_id']}.txt").read_text(encoding="utf-8")
        return {"system": SYSTEM_PROMPT, "schema": OUTPUT_SCHEMA, "messages": text_messages(text), "modo": "estandar"}
    if arm == "pdf":
        return {"system": SYSTEM_PROMPT, "schema": OUTPUT_SCHEMA, "messages": pdf_messages(path), "modo": "estandar"}
    if arm == "v2":
        return {"system": SYSTEM_PROMPT, "schema": OUTPUT_SCHEMA, "messages": v2_messages(path), "modo": "estandar"}
    if arm == "v2_amplio":
        return {"system": SYSTEM_PROMPT_WIDE, "schema": OUTPUT_SCHEMA_WIDE, "messages": v2_messages(path), "modo": "amplio"}
    if arm == "v2_punteros":
        plan = triage(path)
        if plan["ruta"] == "imagenes":
            # La capa OCR no es confiable para copiar líneas: se pide la descripción como en v2.
            return {"system": SYSTEM_PROMPT, "schema": OUTPUT_SCHEMA, "messages": v2_messages(path), "modo": "estandar"}
        lines = numbered_lines(path, tuple(plan["paginas_enviadas"]))
        return {"system": SYSTEM_PROMPT_POINTERS, "schema": OUTPUT_SCHEMA_POINTERS,
                "messages": with_numbered_lines(v2_messages(path), lines), "modo": "punteros", "lineas": lines}
    raise ValueError(f"Brazo desconocido: {arm}")


def api_params(request: dict) -> dict:
    """Parámetros de messages.create (o de una solicitud de la Batch API)."""
    return {
        "model": request["modelo"],
        "max_tokens": config.MAX_TOKENS,
        "system": request["system"],
        "messages": request["messages"],
        "output_config": {"effort": request["esfuerzo"], "format": {"type": "json_schema", "schema": request["schema"]}},
    }


def request_parts(request: dict) -> list[dict]:
    """Las solicitudes que hay que enviar a la API: las partes de la v3, o la solicitud misma."""
    return request.get("partes", [request])


def parse_output(texts: list[str], request: dict) -> dict:
    """Valida el JSON de la respuesta (una por parte) y lo deja en el formato común (`salida`), más los extras del brazo."""
    if request["modo"] == "completo":
        merged = {}
        for text in texts:
            merged.update(json.loads(text))
        full, warnings = clean_extraction(FullExtraction.model_validate(merged).model_dump())
        return {"salida": project_to_v2(full), "completo": full, "avisos": warnings}
    text = texts[0]
    if request["modo"] == "punteros":
        raw = PointerExtraction.model_validate_json(text)
        extraction, invalid = rebuild_from_pointers(raw, request["lineas"])
        return {"salida": extraction.model_dump(), "salida_punteros": raw.model_dump(),
                "rangos_invalidos": invalid, "lineas_numeradas": len(request["lineas"])}
    if request["modo"] == "amplio":
        wide = WideExtraction.model_validate_json(text).model_dump()
        return {"salida": {k: wide[k] for k in ("idioma", "secciones", "experiencias")},
                "educacion": wide["educacion"], "idiomas": wide["idiomas"]}
    return {"salida": CVExtraction.model_validate_json(text).model_dump()}
