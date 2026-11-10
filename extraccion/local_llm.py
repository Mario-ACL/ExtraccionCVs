"""Ruta local: la extracción de la v3.3 con un LLM que corre en la PC (Qwen3.5-9B en llama-server).

Es el punto de comparación contra la ruta de API (brazo v33, Claude Haiku 5.5). Usa el mismo prompt (v3.3), el
mismo esquema completo, el mismo triage y la misma limpieza en código, y guarda las respuestas en
salidas/respuestas/<brazo>/ con el mismo formato, así que se puntúan con extraccion.score y extraccion.kaggle_report.
Ningún dato sale de la PC.

Diferencias con la ruta de API, por lo que acepta el servidor local:
- En lugar del PDF, cada página va como imagen JPEG (lado largo de LOCAL_IMAGE_LONG_EDGE_PX) y, en los PDF
  digitales, además el texto de la capa del PDF. Es lo mismo que Claude recibe de un PDF: imagen y texto de cada
  página. Los escaneos y las fotos van solo como imágenes, como en la v2.
- Una sola llamada con el esquema completo: el servidor local no tiene el límite de tamaño de gramática de la API.
- El esquema también va en el system prompt, porque llama-server solo lo usa para restringir la salida y el modelo
  no lo ve.

Brazos: local (sin razonamiento) y local_pensar (con razonamiento).

Uso:
  uv run python -m extraccion.local_llm --servidor                          # inicia llama-server (dejarlo abierto)
  uv run python -m extraccion.local_llm --brazo local                       # los 22 CVs de Necodex
  uv run python -m extraccion.local_llm --brazo local --fuente kaggle_prueba
  uv run python -m extraccion.local_llm --brazo local_pensar --solo nec_01 nec_03
"""
import argparse
import base64
import io
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pypdfium2 as pdfium

from extraccion import config
from extraccion.arms import parse_output
from extraccion.pdf_text import clean_text, page_texts
from extraccion.prompt import IMAGES_INTRO, PORTFOLIO_INTRO, SYSTEM_PROMPT_V33
from extraccion.run import response_path, select_entries
from extraccion.schema import OUTPUT_SCHEMA_FULL
from extraccion.triage import triage

LOCAL_PDF_INTRO = (
    "Estas son las páginas de un CV en PDF, como imágenes. Debajo está el texto que trae el PDF, en el orden en que "
    "se extrae; en los diseños de varias columnas puede venir mezclado. Usa las imágenes para entender el diseño y el "
    "texto para copiar literalmente."
)
SYSTEM_PROMPT_LOCAL = (
    f"{SYSTEM_PROMPT_V33}\n\n<esquema>\nResponde solo con un objeto JSON que siga este esquema JSON:\n"
    f"{json.dumps(OUTPUT_SCHEMA_FULL, ensure_ascii=False, separators=(',', ':'))}\n</esquema>"
)


def page_jpegs(pdf_path, pages: list[int]) -> list[str]:
    """Páginas como JPEG en base64, con el lado largo de LOCAL_IMAGE_LONG_EDGE_PX."""
    document = pdfium.PdfDocument(pdf_path)
    images = []
    for index in pages:
        page = document[index]
        image = page.render(scale=config.LOCAL_IMAGE_LONG_EDGE_PX / max(page.get_size())).to_pil().convert("RGB")
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=config.JPEG_QUALITY)
        images.append(base64.standard_b64encode(buffer.getvalue()).decode("ascii"))
    return images


def build_local_request(entry: dict, arm: str) -> dict:
    path = config.ROOT / entry["ruta"]
    plan = triage(path)
    pages = plan["paginas_enviadas"]
    content = [{"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image}"}} for image in page_jpegs(path, pages)]
    if plan["ruta"] == "imagenes":
        intro = IMAGES_INTRO  # la capa OCR de un escaneo no es confiable: solo imágenes
    else:
        texts = page_texts(path)
        text = clean_text("\n\n".join(texts[i] for i in pages))
        intro = f"{PORTFOLIO_INTRO if plan['ruta'] == 'portafolio' else LOCAL_PDF_INTRO}\n\n<texto_del_pdf>\n{text}\n</texto_del_pdf>"
    content.append({"type": "text", "text": intro})
    return {"modo": "completo", "triage": plan, "pensar": config.LOCAL_ARMS[arm],
            "messages": [{"role": "system", "content": SYSTEM_PROMPT_LOCAL}, {"role": "user", "content": content}]}


def post_json(url: str, body: dict, timeout: float) -> dict:
    request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def call_local(entry: dict, arm: str, label: str) -> dict:
    request = build_local_request(entry, arm)
    body = {
        "messages": request["messages"],
        "max_tokens": config.LOCAL_MAX_TOKENS,
        **config.LOCAL_SAMPLING[request["pensar"]],
        "response_format": {"type": "json_schema", "json_schema": {"name": "cv", "schema": OUTPUT_SCHEMA_FULL, "strict": True}},
        "chat_template_kwargs": {"enable_thinking": request["pensar"]},
    }
    record = {"cv_id": entry["cv_id"], "brazo": arm, "etiqueta": label, "modelo": config.LOCAL_MODEL_NAME,
              "esfuerzo": "con razonamiento" if request["pensar"] else "sin razonamiento", "via": "local",
              "modo": "completo", "triage": request["triage"], "costo_usd": 0.0}
    started = time.perf_counter()
    try:
        data = post_json(f"{config.LOCAL_SERVER_URL}/v1/chat/completions", body, timeout=3600)
    except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
        record.update(error=f"{type(error).__name__}: {str(error)[:300]}", latencia_s=round(time.perf_counter() - started, 2))
        return record
    choice = data["choices"][0]
    usage, timings = data.get("usage", {}), data.get("timings", {})
    record.update(
        latencia_s=round(time.perf_counter() - started, 2), stop_reason=choice.get("finish_reason"),
        tokens_entrada=usage.get("prompt_tokens"), tokens_salida=usage.get("completion_tokens"),
        tokens_por_segundo={"entrada": round(timings.get("prompt_per_second", 0), 1),
                            "salida": round(timings.get("predicted_per_second", 0), 1)},
        texto_respuesta=choice["message"].get("content") or "",
    )
    if choice["message"].get("reasoning_content"):
        record["razonamiento_caracteres"] = len(choice["message"]["reasoning_content"])
    try:
        record.update(parse_output([record["texto_respuesta"]], request))
    except ValueError as error:
        record["error"] = f"JSON inválido o incompleto ({record['stop_reason']}): {str(error)[:300]}"
    return record


def server_command() -> list[str]:
    return [str(config.LLAMA_SERVER), "-m", str(config.LOCAL_MODEL), "--mmproj", str(config.LOCAL_MMPROJ),
            "-c", str(config.LOCAL_CONTEXT), "-ngl", "99", "-fa", "on", "-np", "1", "--reasoning-format", "deepseek",
            "--host", "127.0.0.1", "--port", config.LOCAL_SERVER_URL.rsplit(":", 1)[1]]


def server_ready() -> bool:
    try:
        with urllib.request.urlopen(f"{config.LOCAL_SERVER_URL}/health", timeout=5) as response:
            return response.status == 200
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        return False


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--servidor", action="store_true", help="Iniciar llama-server con el modelo local y dejarlo abierto")
    parser.add_argument("--brazo", choices=list(config.LOCAL_ARMS), default="local")
    parser.add_argument("--etiqueta", help="Carpeta donde guardar las respuestas (por defecto, el nombre del brazo)")
    parser.add_argument("--fuente", default="necodex",
                        choices=["necodex", "kaggle", "kaggle_es", "kaggle_img", "kaggle_2col", "kaggle_foto", "kaggle_prueba",
                                 "todas"])
    parser.add_argument("--solo", nargs="+", metavar="CV_ID", help="Procesar solo estos cv_id")
    parser.add_argument("--limite", type=int, help="Procesar como máximo N CVs")
    parser.add_argument("--forzar", action="store_true", help="Volver a procesar respuestas ya guardadas")
    args = parser.parse_args()

    if args.servidor:
        print(" ".join(server_command()), flush=True)
        subprocess.run(server_command(), check=False)
        return

    label = args.etiqueta or args.brazo
    entries = [e for e in select_entries(args) if args.forzar or not response_path(label, e["cv_id"]).exists()]
    if not server_ready():
        sys.exit(f"No responde llama-server en {config.LOCAL_SERVER_URL}. Inícialo con: uv run python -m extraccion.local_llm --servidor")
    print(f"Modelo local: {config.LOCAL_MODEL_NAME} ({'con' if config.LOCAL_ARMS[args.brazo] else 'sin'} razonamiento) | "
          f"brazo: {args.brazo} | etiqueta: {label} | CVs por hacer: {len(entries)}", flush=True)
    total_seconds = 0.0
    for n, entry in enumerate(entries, 1):
        record = call_local(entry, args.brazo, label)
        path = response_path(label, entry["cv_id"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
        total_seconds += record.get("latencia_s") or 0
        status = record.get("error") or f"{len(record['salida']['experiencias'])} experiencias"
        speed = record.get("tokens_por_segundo", {})
        print(f"[{n}/{len(entries)}] {entry['cv_id']}: {status} ({record.get('latencia_s')} s, {record.get('tokens_entrada')} → "
              f"{record.get('tokens_salida')} tokens, {speed.get('salida', '—')} tok/s)", flush=True)
    print(f"Tiempo total: {total_seconds / 60:.1f} min")


if __name__ == "__main__":
    main()
