"""Corre la extracción con Claude (llamadas en vivo) para cada CV y brazo.

Brazos: "texto" y "pdf" (v1), "v2" (PDF con triage), "v2_punteros" (experimento E), "v2_amplio"
(experimento H), "v3", "v3_medio", "v3_revision" y "referencia" (v3). Ver extraccion/arms.py.
Por defecto corre "v2" sobre los CVs de Necodex.

Por defecto NO llama a la API: solo arma las solicitudes, estima el costo y guarda una vista
previa en salidas/vista_previa/. Para llamar a la API hay que pasar --ejecutar, y el script
pide confirmación escribiendo "si" (o --si para omitirla).

Cada respuesta se guarda en salidas/respuestas/<etiqueta>/<cv_id>.json (la etiqueta es el nombre
del brazo, salvo que se pase --etiqueta) y no se vuelve a pedir salvo con --forzar.

Uso:
  uv run python -m extraccion.run                                  # simulación de la v2 (Necodex)
  uv run python -m extraccion.run --ejecutar                       # v2 de verdad
  uv run python -m extraccion.run --etiqueta v2_rep2 --ejecutar    # repetición de la v2 (experimento C)
  uv run python -m extraccion.run --brazo v2_punteros --ejecutar   # experimento E
  uv run python -m extraccion.run --brazo v1 --fuente todas        # v1 (texto y pdf), con Kaggle
  uv run python -m extraccion.run --brazo referencia --ejecutar     # clave de respuestas (Opus 5.5)
  uv run python -m extraccion.run --brazo v31 --fuente kaggle_prueba --ejecutar   # Kaggle: originales, español y escaneos
"""
import argparse
import copy
import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import anthropic
from dotenv import load_dotenv

from extraccion import config
from extraccion.arms import api_params, build_request, parse_output, request_parts, uses_triage
from extraccion.triage import triage, write_report

SCHEMA_OVERHEAD_TOKENS = 500
ARM_GROUPS = {"v1": ("texto", "pdf"), "todos": config.ARMS}
EST_OUTPUT_BY_ARM = {"v2_punteros": 1200, "v2_amplio": 3200, "v3": 6000, "v3_medio": 8000, "v3_revision": 6000,
                     "referencia": 15000}


def load_manifest() -> list[dict]:
    if not config.MANIFEST.exists():
        sys.exit("Falta salidas/manifiesto.json. Corre primero: uv run python -m extraccion.sample")
    return json.loads(config.MANIFEST.read_text(encoding="utf-8"))


def select_entries(args) -> list[dict]:
    entries = load_manifest()
    if args.fuente == "kaggle_prueba":
        entries = [e for e in entries if e.get("grupo") == "kaggle_prueba"]
    elif args.fuente != "todas":
        entries = [e for e in entries if e["fuente"] == args.fuente]
    if args.solo:
        unknown = set(args.solo) - {e["cv_id"] for e in entries}
        if unknown:
            sys.exit(f"cv_id desconocidos: {', '.join(sorted(unknown))}")
        entries = [e for e in entries if e["cv_id"] in args.solo]
    if args.limite is not None:
        entries = entries[: args.limite]
    return entries


def estimate_tokens(entry: dict, arm: str, request: dict) -> int:
    """Tokens de entrada estimados sin llamar a la API (suma de las partes, si las hay)."""
    if "partes" in request:
        return sum(estimate_tokens(entry, arm, part) for part in request["partes"])
    tokens = (len(request["system"]) + len(json.dumps(request["schema"]))) / config.EST_CHARS_PER_TOKEN + SCHEMA_OVERHEAD_TOKENS
    content = request["messages"][0]["content"]
    for block in [content] if isinstance(content, str) else content:
        if isinstance(block, str):
            tokens += len(block) / config.EST_CHARS_PER_TOKEN
        elif block["type"] == "text":
            tokens += len(block["text"]) / config.EST_CHARS_PER_TOKEN
        elif block["type"] == "image":
            tokens += config.EST_IMAGE_TOKENS_PER_PAGE
        elif block["type"] == "document":
            plan = triage(config.ROOT / entry["ruta"])
            portfolio = uses_triage(arm) and plan["ruta"] == "portafolio"
            pages = len(plan["paginas_enviadas"]) if portfolio else entry["paginas"]
            tokens += pages * config.EST_PDF_TOKENS_PER_PAGE
    return int(tokens)


def estimate_cost(entry: dict, arm: str, request: dict, batch: bool = False) -> float:
    output = EST_OUTPUT_BY_ARM.get(arm, config.EST_OUTPUT_TOKENS)
    cost = config.cost_usd(request["modelo"], estimate_tokens(entry, arm, request), output)
    return cost * config.BATCH_DISCOUNT if batch else cost


def response_path(label: str, cv_id: str):
    return config.RESP_DIR / label / f"{cv_id}.json"


def redact(params: dict) -> dict:
    """Copia de la solicitud sin el contenido del CV (para la vista previa)."""
    params = copy.deepcopy(params)
    params["system"] = "[ver system_prompt_<brazo>.txt]"
    params["output_config"]["format"]["schema"] = "[ver esquema_<brazo>[_<parte>].json]"
    for message in params["messages"]:
        if isinstance(message["content"], str):
            message["content"] = re.sub(r"<cv>.*</cv>", "<cv>[texto del CV]</cv>", message["content"], flags=re.S)
            continue
        for block in message["content"]:
            if block.get("source", {}).get("data"):
                block["source"]["data"] = f"[{block['source']['media_type']} en base64]"
            if block["type"] == "text":
                block["text"] = re.sub(r"<lineas>.*</lineas>", "<lineas>[texto del PDF con líneas numeradas]</lineas>", block["text"], flags=re.S)
                block["text"] = re.sub(r"<borrador>.*</borrador>", "<borrador>[respuesta de v3]</borrador>", block["text"], flags=re.S)
    return params


def write_preview(examples: dict[str, tuple[dict, dict]]) -> None:
    """Para cada brazo: system prompt, esquema y una solicitud de ejemplo sin el contenido del CV."""
    config.PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    preview = {}
    for arm, (entry, request) in examples.items():
        (config.PREVIEW_DIR / f"system_prompt_{arm}.txt").write_text(request["system"], encoding="utf-8")
        parts = request_parts(request)
        for part in parts:
            suffix = f"_{part['parte']}" if "parte" in part else ""
            (config.PREVIEW_DIR / f"esquema_{arm}{suffix}.json").write_text(json.dumps(part["schema"], ensure_ascii=False, indent=1), encoding="utf-8")
        preview[arm] = {"cv_id": entry["cv_id"], "modo": request["modo"], "params": [redact(api_params(part)) for part in parts]}
    (config.PREVIEW_DIR / "solicitud_ejemplo.json").write_text(json.dumps(preview, ensure_ascii=False, indent=1), encoding="utf-8")


def record_from_messages(entry: dict, arm: str, label: str, request: dict, messages: list, latency: float | None, batch: bool) -> dict:
    """Arma el registro que se guarda por CV a partir de las respuestas de la API (una por parte; en vivo o de un lote)."""
    input_tokens = sum(m.usage.input_tokens for m in messages)
    output_tokens = sum(m.usage.output_tokens for m in messages)
    cost = config.cost_usd(request["modelo"], input_tokens, output_tokens) * (config.BATCH_DISCOUNT if batch else 1)
    stop_reasons = [m.stop_reason for m in messages]
    record = {
        "cv_id": entry["cv_id"], "brazo": arm, "etiqueta": label, "modelo": request["modelo"], "esfuerzo": request["esfuerzo"],
        "via": "batch" if batch else "en_vivo", "modo": request["modo"],
        "latencia_s": latency, "stop_reason": ",".join(stop_reasons),
        "tokens_entrada": input_tokens, "tokens_salida": output_tokens, "costo_usd": round(cost, 6),
    }
    if uses_triage(arm):
        record["triage"] = triage(config.ROOT / entry["ruta"])
    if "refusal" in stop_reasons:
        record["error"] = "refusal"
        return record
    texts = [next((block.text for block in m.content if block.type == "text"), "") for m in messages]
    record["texto_respuesta"] = texts[0] if len(texts) == 1 else texts
    try:
        record.update(parse_output(texts, request))
    except ValueError as error:
        record["error"] = f"JSON inválido o incompleto ({record['stop_reason']}): {str(error)[:300]}"
    return record


def call_claude(client: anthropic.Anthropic, entry: dict, arm: str, label: str) -> dict:
    request = build_request(entry, arm)
    started = time.perf_counter()
    messages = []
    try:
        for part in request_parts(request):
            with client.messages.stream(**api_params(part)) as stream:
                messages.append(stream.get_final_message())
    except (anthropic.APIStatusError, anthropic.APIConnectionError) as error:
        detail = f"{error.status_code}: {error.message}" if isinstance(error, anthropic.APIStatusError) else str(error)
        return {"cv_id": entry["cv_id"], "brazo": arm, "etiqueta": label, "error": f"{type(error).__name__} {detail}",
                "latencia_s": round(time.perf_counter() - started, 2)}
    record = record_from_messages(entry, arm, label, request, messages, round(time.perf_counter() - started, 2), batch=False)
    record["request_id"] = ",".join(str(getattr(m, "_request_id", None)) for m in messages)
    return record


def add_common_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--brazo", choices=[*config.ARMS, *ARM_GROUPS], default=config.DEFAULT_ARM,
                        help="un brazo de config.ARMS; 'v1' = texto y pdf; 'todos' = todos")
    parser.add_argument("--etiqueta", help="Carpeta donde guardar las respuestas (por defecto, el nombre del brazo)")
    parser.add_argument("--fuente", default="necodex",
                        choices=["necodex", "kaggle", "kaggle_es", "kaggle_img", "kaggle_2col", "kaggle_foto", "kaggle_prueba",
                                 "todas"],
                        help="kaggle_prueba: los 20 CVs de Kaggle y sus variantes (extraccion.kaggle_variants)")
    parser.add_argument("--solo", nargs="+", metavar="CV_ID", help="Procesar solo estos cv_id")
    parser.add_argument("--limite", type=int, help="Procesar como máximo N CVs")
    parser.add_argument("--max-costo", type=float, default=config.DEFAULT_MAX_COST_USD, help="Tope en USD (estimado y real)")
    parser.add_argument("--forzar", action="store_true", help="Volver a pedir respuestas ya guardadas")
    parser.add_argument("--ejecutar", action="store_true", help="Llamar a la API de verdad")
    parser.add_argument("--si", action="store_true", help="No pedir confirmación antes de llamar a la API")


def plan_tasks(args, batch: bool = False):
    """Lista de (entrada, brazo, etiqueta, solicitud) por hacer y su costo estimado."""
    entries = select_entries(args)
    arms = ARM_GROUPS.get(args.brazo, (args.brazo,))
    if args.etiqueta and len(arms) > 1:
        sys.exit("--etiqueta solo se puede usar con un brazo.")
    tasks, examples, skipped = [], {}, 0
    for entry in entries:
        for arm in arms:
            label = args.etiqueta or arm
            if not args.forzar and response_path(label, entry["cv_id"]).exists():
                skipped += 1
                continue
            request = build_request(entry, arm)
            tasks.append((entry, arm, label, request))
            examples.setdefault(arm, (entry, request))
    if any(uses_triage(arm) for arm in arms):
        report = write_report(entries)
        routes = [triage(config.ROOT / e["ruta"])["ruta"] for e in entries]
        counts = {r: routes.count(r) for r in ("pdf", "imagenes", "portafolio")}
        print(f"Triage v2: {counts} -> {report.relative_to(config.ROOT)}")
    write_preview(examples)
    estimated = sum(estimate_cost(e, a, r, batch) for e, a, _, r in tasks)
    models = sorted({f"{r['modelo']} (esfuerzo {r['esfuerzo']})" for _, _, _, r in tasks}) or [config.MODEL]
    print(f"Modelo: {', '.join(models)} | brazos: {', '.join(arms)}"
          + (f" | etiqueta: {args.etiqueta}" if args.etiqueta else "") + (" | Batch API" if batch else ""))
    print(f"Solicitudes por hacer: {len(tasks)} ({skipped} ya guardadas)")
    print(f"Costo estimado: ${estimated:.3f} USD (tope: ${args.max_costo:.2f})")
    print(f"Vista previa de las solicitudes: {config.PREVIEW_DIR.relative_to(config.ROOT)}")
    return tasks, estimated


def confirm_or_exit(args, tasks, estimated) -> None:
    if not args.ejecutar:
        print("Simulación: no se llamó a la API. Usa --ejecutar para correr de verdad.")
        sys.exit(0)
    if not tasks:
        print("Nada que hacer.")
        sys.exit(0)
    if estimated > args.max_costo:
        sys.exit("El costo estimado supera el tope. Sube --max-costo o reduce la muestra.")
    load_dotenv(config.ROOT / ".env")
    if not args.si and input("Escribe 'si' para llamar a la API: ").strip().lower() != "si":
        sys.exit("Cancelado.")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_common_arguments(parser)
    parser.add_argument("--concurrencia", type=int, default=config.DEFAULT_CONCURRENCY)
    args = parser.parse_args()

    tasks, estimated = plan_tasks(args)
    confirm_or_exit(args, tasks, estimated)

    client = anthropic.Anthropic(max_retries=5)
    spent = 0.0
    lock = threading.Lock()
    stop = threading.Event()

    def worker(entry: dict, arm: str, label: str) -> dict | None:
        nonlocal spent
        if stop.is_set():
            return None
        record = call_claude(client, entry, arm, label)
        path = response_path(label, entry["cv_id"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
        with lock:
            spent += record.get("costo_usd", 0.0)
            if spent > args.max_costo:
                stop.set()
        return record

    done = 0
    with ThreadPoolExecutor(max_workers=args.concurrencia) as pool:
        futures = [pool.submit(worker, entry, arm, label) for entry, arm, label, _ in tasks]
        for future in as_completed(futures):
            record = future.result()
            if record is None:
                continue
            done += 1
            status = record.get("error") or f"{len(record['salida']['experiencias'])} experiencias"
            print(f"[{done}/{len(tasks)}] {record['etiqueta']:12s} {record['cv_id']}: {status} "
                  f"({record.get('latencia_s', 0)} s, ${record.get('costo_usd', 0):.4f})")

    print(f"Gasto real: ${spent:.4f} USD")
    if stop.is_set():
        print("Se alcanzó el tope de costo; algunas solicitudes no se enviaron.")


if __name__ == "__main__":
    main()
