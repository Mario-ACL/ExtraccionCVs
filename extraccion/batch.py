"""Experimento D: la misma extracción por la Batch API (50 % del precio, resultados asíncronos).

Las solicitudes son idénticas a las de run.py (las arma extraccion/arms.py). Por defecto envía la v2
de los CVs de Necodex con la etiqueta "<brazo>_lote".

Uso:
  uv run python -m extraccion.batch                         # simulación: arma el lote y estima el costo
  uv run python -m extraccion.batch --ejecutar --esperar    # envía el lote, espera y guarda los resultados
  uv run python -m extraccion.batch --recoger v2_lote       # recoge los resultados de un lote ya enviado
"""
import argparse
import json
import sys
import time
from datetime import datetime, timezone

import anthropic
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from anthropic.types.messages.batch_create_params import Request
from dotenv import load_dotenv

from extraccion import config
from extraccion.arms import api_params, build_request, request_parts
from extraccion.run import add_common_arguments, confirm_or_exit, load_manifest, plan_tasks, record_from_messages, response_path

PART_SEPARATOR = "__"  # custom_id de una parte de la v3: "<cv_id>__<n>"


def batch_info_path(label: str):
    return config.BATCH_DIR / f"{label}.json"


def submit(client: anthropic.Anthropic, tasks: list, label: str) -> dict:
    requests = []
    for entry, _, _, request in tasks:
        parts = request_parts(request)
        for n, part in enumerate(parts):
            custom_id = f"{entry['cv_id']}{PART_SEPARATOR}{n}" if len(parts) > 1 else entry["cv_id"]
            requests.append(Request(custom_id=custom_id, params=MessageCreateParamsNonStreaming(**api_params(part))))
    batch = client.messages.batches.create(requests=requests)
    info = {"etiqueta": label, "brazo": tasks[0][1], "lote_id": batch.id, "cv_ids": [t[0]["cv_id"] for t in tasks],
            "creado": batch.created_at.isoformat(), "estado": batch.processing_status}
    config.BATCH_DIR.mkdir(parents=True, exist_ok=True)
    batch_info_path(label).write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Lote enviado: {batch.id} ({len(requests)} solicitudes) -> {batch_info_path(label).relative_to(config.ROOT)}")
    return info


def wait(client: anthropic.Anthropic, info: dict):
    while True:
        batch = client.messages.batches.retrieve(info["lote_id"])
        counts = batch.request_counts
        print(f"{datetime.now(timezone.utc):%H:%M:%S} estado={batch.processing_status} en_proceso={counts.processing} "
              f"exitosas={counts.succeeded} con_error={counts.errored}", flush=True)
        if batch.processing_status == "ended":
            return batch
        time.sleep(config.BATCH_POLL_SECONDS)


def collect(client: anthropic.Anthropic, info: dict) -> None:
    batch = client.messages.batches.retrieve(info["lote_id"])
    if batch.processing_status != "ended":
        sys.exit(f"El lote {batch.id} todavía no termina (estado: {batch.processing_status}).")
    entries = {e["cv_id"]: e for e in load_manifest()}
    label, arm = info["etiqueta"], info["brazo"]
    spent, outcomes, by_cv = 0.0, {}, {}
    for result in client.messages.batches.results(info["lote_id"]):
        cv_id, _, n = result.custom_id.partition(PART_SEPARATOR)
        by_cv.setdefault(cv_id, {})[int(n or 0)] = result.result
        outcomes[result.result.type] = outcomes.get(result.result.type, 0) + 1
    for cv_id, parts in by_cv.items():
        entry = entries[cv_id]
        failed = [p.type for p in parts.values() if p.type != "succeeded"]
        if not failed:
            messages = [parts[n].message for n in sorted(parts)]
            record = record_from_messages(entry, arm, label, build_request(entry, arm), messages, None, batch=True)
        else:
            record = {"cv_id": entry["cv_id"], "brazo": arm, "etiqueta": label, "via": "batch",
                      "error": f"lote: {', '.join(failed)}"}
        record["lote_id"] = info["lote_id"]
        path = response_path(label, entry["cv_id"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
        spent += record.get("costo_usd", 0.0)

    minutes = (batch.ended_at - batch.created_at).total_seconds() / 60
    info.update(estado="ended", terminado=batch.ended_at.isoformat(), minutos=round(minutes, 1),
                resultados=outcomes, costo_usd=round(spent, 6))
    batch_info_path(label).write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Resultados: {outcomes} | tiempo del lote: {minutes:.1f} min | costo: ${spent:.4f} USD (precio de lote)")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_common_arguments(parser)
    parser.add_argument("--esperar", action="store_true", help="Esperar a que termine el lote y recoger los resultados")
    parser.add_argument("--recoger", metavar="ETIQUETA", help="Recoger los resultados de un lote ya enviado")
    args = parser.parse_args()

    if args.recoger:
        load_dotenv(config.ROOT / ".env")
        client = anthropic.Anthropic(max_retries=5)
        info = json.loads(batch_info_path(args.recoger).read_text(encoding="utf-8"))
        collect(client, info)
        return

    if args.brazo not in config.ARMS:
        sys.exit("Un lote lleva un solo brazo.")
    args.etiqueta = args.etiqueta or f"{args.brazo}_lote"
    tasks, estimated = plan_tasks(args, batch=True)
    confirm_or_exit(args, tasks, estimated)

    client = anthropic.Anthropic(max_retries=5)
    info = submit(client, tasks, args.etiqueta)
    if args.esperar:
        wait(client, info)
        collect(client, info)
    else:
        print(f"Para recoger los resultados después: uv run python -m extraccion.batch --recoger {args.etiqueta}")


if __name__ == "__main__":
    main()
