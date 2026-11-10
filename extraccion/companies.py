"""Experimento G: emparejar las empresas extraídas con el catálogo de Necodex (CatalogCompany).

Para cada puesto extraído:
1. Si no hay empresa, se usa la entrada "Unknown" del catálogo.
2. Se busca la empresa por similitud difusa contra el nombre y las variantes del catálogo.
3. Igual tras normalizar, o similitud >= COMPANY_AUTO_MATCH con longitudes comparables: es esa empresa.
   Similitud menor que COMPANY_MIN_CANDIDATE: empresa nueva.
4. En medio (incluidas las siglas cortas y los nombres cortos que coinciden dentro de uno largo, como
   "SSG" en "SSG Jeans"), Claude Haiku elige entre los 5 candidatos más parecidos, dice que es nueva o
   la marca como ambigua para revisión (solo con --ejecutar; si no, el caso queda "pendiente").
   Un mismo nombre de empresa recibe una sola decisión.

Salida: salidas/empresas/emparejamiento_<etiqueta>.csv y un resumen.

Uso: uv run python -m extraccion.companies [--etiqueta v2] [--ejecutar]
"""
import argparse
import csv
import json
import re
import sys
from collections import Counter

import anthropic
from dotenv import load_dotenv
from rapidfuzz import fuzz, process

from extraccion import config
from extraccion.evaluate import load_responses
from extraccion.pdf_text import normalize_for_match

NULL, END = "\\N", "\\."
TIEBREAK_SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["misma", "nueva", "ambigua"]},
        "id_company": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
        "razon": {"type": "string"},
    },
    "required": ["decision", "id_company", "razon"],
    "additionalProperties": False,
}
TIEBREAK_LABELS = {"misma": "claude_catalogo", "nueva": "claude_nueva", "ambigua": "claude_ambigua"}
TIEBREAK_SYSTEM = (
    "Decides si la empresa mencionada en un CV es la misma que alguna empresa del catálogo de una agencia de "
    "reclutamiento. Considera abreviaturas, siglas, razones sociales (S.A. de C.V., Inc.), errores de escritura y "
    "nombres comerciales. Responde decision \"misma\" con su id_company si un candidato es claramente la misma "
    "empresa; \"nueva\" con id_company null si ninguno lo es; o \"ambigua\" con id_company null si podría ser más de "
    "un candidato y no se puede saber cuál. En razon, explica en una frase corta."
)


def load_catalog() -> list[dict]:
    """CatalogCompany del respaldo anonimizado de Necodex (en caché en salidas/empresas/catalogo.json)."""
    cache = config.COMPANY_DIR / "catalogo.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    if config.NECODEX_DUMP is None:
        sys.exit("Falta salidas/empresas/catalogo.json. Para regenerarlo, define NECODEX_DUMP con la ruta del respaldo de la base.")
    rows, inside, columns = [], False, []
    with open(config.NECODEX_DUMP, encoding="utf-8") as fh:
        for line in fh:
            line = line.rstrip("\r\n")
            if not inside:
                match = re.match(r'COPY public\."CatalogCompany" \((.*)\) FROM stdin;', line)
                if match:
                    inside, columns = True, [c.strip().strip('"') for c in match.group(1).split(",")]
            elif line == END:
                break
            else:
                values = dict(zip(columns, line.split("\t")))
                rows.append({"id_company": int(values["id_company"]), "value": values["value"],
                             "variants": None if values["variants"] == NULL else values["variants"]})
    config.COMPANY_DIR.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return rows


def name_index(catalog: list[dict]) -> tuple[list[str], list[int]]:
    """Nombres normalizados buscables (nombre, variantes y la parte de la variante antes de " - ")."""
    names, ids = [], []
    for company in catalog:
        candidates = {company["value"]}
        for variant in (company["variants"] or "").split(","):
            variant = variant.strip()
            if variant:
                candidates |= {variant, variant.split(" - ")[0].strip()}
        for candidate in candidates:
            normalized = normalize_for_match(candidate)
            if normalized:
                names.append(normalized)
                ids.append(company["id_company"])
    return names, ids


def top_candidates(empresa: str, names: list[str], ids: list[int], limit: int = 5) -> list[tuple[int, float, str]]:
    """Las empresas del catálogo más parecidas: (id_company, similitud, nombre con que coincidió)."""
    best: dict[int, tuple[float, str]] = {}
    for name, score, index in process.extract(normalize_for_match(empresa), names, scorer=fuzz.WRatio, limit=limit * 4):
        company_id = ids[index]
        if score > best.get(company_id, (0.0, ""))[0]:
            best[company_id] = (score, name)
    ranked = sorted(best.items(), key=lambda item: -item[1][0])[:limit]
    return [(cid, score, name) for cid, (score, name) in ranked]


def is_direct_match(empresa: str, score: float, matched_name: str) -> bool:
    """Coincidencia segura: igual tras normalizar, o muy parecida y de longitud comparable.

    WRatio da 100 cuando un nombre corto está dentro de uno largo ("SSG" en "SSG Jeans"), así que esos
    casos no se aceptan solos y pasan a Claude.
    """
    extracted = normalize_for_match(empresa)
    if len(extracted.replace(" ", "")) <= 4:
        return False  # siglas cortas ("SSG", "CFE") son ambiguas aunque coincidan exacto con una variante
    if extracted == matched_name:
        return True
    lengths = sorted((len(extracted), len(matched_name)))
    return score >= config.COMPANY_AUTO_MATCH and lengths[0] / max(1, lengths[1]) >= 0.6


def tiebreak(client: anthropic.Anthropic, job: dict, candidates: list[dict]) -> tuple[str, int | None, str, float]:
    payload = {"empresa_en_el_cv": job["empresa"], "puesto": job["puesto"], "ubicacion": job["ubicacion"],
               "candidatos": candidates}
    message = client.messages.create(
        model=config.MODEL,
        max_tokens=2000,
        system=TIEBREAK_SYSTEM,
        messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": TIEBREAK_SCHEMA}},
    )
    cost = config.cost_usd(config.MODEL, message.usage.input_tokens, message.usage.output_tokens)
    answer = json.loads(next(b.text for b in message.content if b.type == "text"))
    valid_ids = {c["id_company"] for c in candidates}
    chosen = answer["id_company"] if answer["decision"] == "misma" and answer["id_company"] in valid_ids else None
    decision = "misma" if chosen else ("ambigua" if answer["decision"] == "ambigua" else "nueva")
    return decision, chosen, answer["razon"], cost


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--etiqueta", default="v2", help="Respuestas a emparejar")
    parser.add_argument("--ejecutar", action="store_true", help="Llamar a Claude para los casos dudosos")
    args = parser.parse_args()

    catalog = load_catalog()
    by_id = {c["id_company"]: c for c in catalog}
    unknown_id = next(c["id_company"] for c in catalog if c["value"].strip().lower() == "unknown")
    names, ids = name_index(catalog)
    responses = load_responses(config.RESP_DIR, args.etiqueta)
    if not responses:
        sys.exit(f"Sin respuestas en salidas/respuestas/{args.etiqueta}")

    client = None
    if args.ejecutar:
        load_dotenv(config.ROOT / ".env")
        client = anthropic.Anthropic(max_retries=5)

    rows, spent, decided = [], 0.0, {}
    for cv_id, record in sorted(responses.items()):
        for n, job in enumerate((record.get("salida") or {}).get("experiencias", []), 1):
            row = {"cv_id": cv_id, "n": n, "puesto": job["puesto"], "empresa_extraida": job["empresa"]}
            row["entradas_parecidas"] = 0
            if not job["empresa"].strip():
                row.update(decision="sin_empresa", id_company=unknown_id, similitud="", razon="")
            else:
                candidates = top_candidates(job["empresa"], names, ids)
                best_id, best_score, best_name = candidates[0] if candidates else (None, 0.0, "")
                strong = [c for c in candidates if c[1] >= config.COMPANY_AUTO_MATCH]
                row["entradas_parecidas"] = len(strong)  # varias = la empresa está duplicada en el catálogo
                if is_direct_match(job["empresa"], best_score, best_name) and len(strong) <= 1:
                    row.update(decision="catalogo_directo", id_company=best_id, similitud=round(best_score), razon="")
                elif best_score < config.COMPANY_MIN_CANDIDATE:
                    row.update(decision="nueva", id_company="", similitud=round(best_score), razon="")
                elif client is None:
                    row.update(decision="pendiente", id_company="", similitud=round(best_score), razon="")
                else:
                    key = normalize_for_match(job["empresa"])
                    if key not in decided:  # el mismo nombre recibe una sola decisión
                        options = [{"id_company": cid, "nombre": by_id[cid]["value"], "variantes": by_id[cid]["variants"] or ""}
                                   for cid, _, _ in candidates]
                        verdict, chosen, reason, cost = tiebreak(client, job, options)
                        spent += cost
                        decided[key] = (TIEBREAK_LABELS[verdict], chosen, reason)
                    decision, chosen, reason = decided[key]
                    row.update(decision=decision, id_company=chosen or "", similitud=round(best_score), razon=reason)
            row["nombre_catalogo"] = by_id[row["id_company"]]["value"] if row["id_company"] != "" else ""
            rows.append(row)

    config.COMPANY_DIR.mkdir(parents=True, exist_ok=True)
    out = config.COMPANY_DIR / f"emparejamiento_{args.etiqueta}.csv"
    with open(out, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=["cv_id", "n", "puesto", "empresa_extraida", "decision", "id_company",
                                                "nombre_catalogo", "similitud", "entradas_parecidas", "razon"])
        writer.writeheader()
        writer.writerows(rows)

    counts = Counter(r["decision"] for r in rows)
    print(f"Catálogo: {len(catalog)} empresas ({len(names)} nombres buscables) | puestos: {len(rows)}")
    for decision, count in counts.most_common():
        print(f"  {decision}: {count} ({count / len(rows):.0%})")
    duplicated = sum(1 for r in rows if r.get("entradas_parecidas", 0) >= 2)
    print(f"Puestos cuya empresa coincide fuerte con 2 o más entradas del catálogo (duplicados): {duplicated}")
    print(f"Costo de Claude: ${spent:.4f} USD | detalle: {out.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()
