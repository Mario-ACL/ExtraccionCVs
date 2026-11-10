"""Experimento C: consistencia entre corridas idénticas y voto por mayoría.

Compara N corridas de la misma solicitud (por defecto v2, v2_rep2 y v2_lote), alinea los puestos de
cada CV contra la primera corrida y mide, campo por campo, si las corridas coinciden. Con eso:

- reporta qué tan seguido coinciden las tres (unánime), dos de tres (mayoría) o ninguna;
- arma una salida de consenso por mayoría en salidas/respuestas/<salida>/ (por defecto v2_consenso),
  que se puede evaluar como cualquier otro brazo;
- lista los campos sin mayoría, que son los candidatos a revisión o a un modelo más fuerte.

Uso: uv run python -m extraccion.consistency [--etiquetas v2 v2_rep2 v2_lote] [--salida v2_consenso]
"""
import argparse
import csv
import json
import sys
from collections import Counter
from statistics import mean

from rapidfuzz import fuzz

from extraccion import config
from extraccion.evaluate import JOB_MATCH_THRESHOLD, greedy_match, job_similarity, load_responses
from extraccion.pdf_text import normalize_for_match
from extraccion.schema import CVExtraction

FIELDS = ["puesto", "empresa", "ubicacion", "inicio", "fin", "actual", "descripcion"]


def same(field: str, a, b) -> bool:
    if field in ("actual", "inicio", "fin"):
        return a == b
    a, b = normalize_for_match(a), normalize_for_match(b)
    if not a or not b:
        return a == b  # dos vacíos coinciden; vacío contra texto, no
    if field == "descripcion":
        return fuzz.ratio(a, b) >= 90
    return fuzz.token_set_ratio(a, b) >= 90


def vote(field: str, values: list):
    """Valor de consenso y nivel de acuerdo ("unanime", "mayoria" o "sin_mayoria")."""
    support = [sum(same(field, v, w) for w in values) for v in values]
    best = max(range(len(values)), key=lambda i: (support[i], -i))
    if support[best] == len(values):
        return values[best], "unanime"
    if support[best] > len(values) / 2:
        return values[best], "mayoria"
    return values[0], "sin_mayoria"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--etiquetas", nargs="+", default=["v2", "v2_rep2", "v2_lote"])
    parser.add_argument("--salida", default="v2_consenso")
    args = parser.parse_args()

    runs = {label: load_responses(config.RESP_DIR, label) for label in args.etiquetas}
    missing = [label for label, records in runs.items() if not records]
    if missing:
        sys.exit(f"Sin respuestas para: {', '.join(missing)}")
    cv_ids = sorted(set.intersection(*(set(r) for r in runs.values())))

    levels = {field: Counter() for field in FIELDS}
    job_presence = Counter()
    same_job_count = 0
    unresolved = []
    out_dir = config.RESP_DIR / args.salida
    out_dir.mkdir(parents=True, exist_ok=True)

    for cv_id in cv_ids:
        records = [runs[label][cv_id] for label in args.etiquetas]
        if any(not r.get("salida") for r in records):
            continue
        extractions = [CVExtraction.model_validate(r["salida"]) for r in records]
        same_job_count += len({len(e.experiencias) for e in extractions}) == 1
        anchor = extractions[0].experiencias
        aligned = [[job] for job in anchor]
        for other in extractions[1:]:
            pairs = greedy_match(anchor, other.experiencias, lambda a, b: job_similarity(a, b, with_company=True), JOB_MATCH_THRESHOLD)
            partner = {i: j for i, j, _ in pairs}
            for i in range(len(anchor)):
                if i in partner:
                    aligned[i].append(other.experiencias[partner[i]])
            job_presence["solo_en_otra_corrida"] += len(other.experiencias) - len(pairs)

        consensus_jobs = []
        for n, versions in enumerate(aligned, 1):
            job_presence[f"en_{len(versions)}_de_{len(extractions)}"] += 1
            if len(versions) <= len(extractions) / 2:
                continue  # el puesto no aparece en la mayoría de las corridas
            data = {}
            for field in FIELDS:
                value, level = vote(field, [getattr(v, field) for v in versions])
                if len(versions) < len(extractions) and level == "unanime":
                    level = "mayoria"  # coinciden las corridas donde aparece, pero falta en alguna
                data[field] = value
                levels[field][level] += 1
                if level == "sin_mayoria":
                    unresolved.append({"cv_id": cv_id, "puesto_n": n, "campo": field,
                                       **{label: "" for label in args.etiquetas},
                                       **{label: str(getattr(v, field))[:200] for label, v in zip(args.etiquetas, versions)}})
            consensus_jobs.append({**data, "fechas_texto": versions[0].fechas_texto})
        consensus = {"cv_id": cv_id, "brazo": args.salida, "etiqueta": args.salida, "fuentes": args.etiquetas,
                     "triage": records[0].get("triage"),
                     "salida": {"idioma": extractions[0].idioma, "secciones": [s.model_dump() for s in extractions[0].secciones],
                                "experiencias": consensus_jobs}}
        (out_dir / f"{cv_id}.json").write_text(json.dumps(consensus, ensure_ascii=False, indent=1), encoding="utf-8")

    report_dir = config.EVAL_DIR / "consistencia"
    report_dir.mkdir(parents=True, exist_ok=True)
    if unresolved:
        with open(report_dir / "campos_sin_mayoria.csv", "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(unresolved[0].keys()))
            writer.writeheader()
            writer.writerows(unresolved)

    lines = [f"# Consistencia entre corridas: {', '.join(args.etiquetas)}", "",
             f"CVs comparados: {len(cv_ids)} | mismo número de puestos en todas las corridas: {same_job_count}",
             f"Presencia de puestos (alineados contra {args.etiquetas[0]}): {dict(job_presence)}", "",
             "| Campo | Unánime | Mayoría | Sin mayoría |", "|---|---|---|---|"]
    for field in FIELDS:
        total = sum(levels[field].values()) or 1
        lines.append(f"| {field} | {levels[field]['unanime'] / total:.1%} | {levels[field]['mayoria'] / total:.1%} "
                     f"| {levels[field]['sin_mayoria'] / total:.1%} |")
    lines += ["", "| Corrida | Vía | Costo total (USD) | Costo por CV | Latencia por CV (s) |", "|---|---|---|---|---|"]
    for label in args.etiquetas:
        records = [runs[label][c] for c in cv_ids]
        latencies = [r["latencia_s"] for r in records if r.get("latencia_s")]
        lines.append(f"| {label} | {records[0].get('via', 'en_vivo')} | {sum(r.get('costo_usd', 0) for r in records):.4f} "
                     f"| {mean(r.get('costo_usd', 0) for r in records):.4f} | {mean(latencies) if latencies else '—'} |")
    lines += ["", f"Campos sin mayoría: {len(unresolved)} (detalle en campos_sin_mayoria.csv)",
              f"Salida de consenso: salidas/respuestas/{args.salida}/"]
    (report_dir / "resumen.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
