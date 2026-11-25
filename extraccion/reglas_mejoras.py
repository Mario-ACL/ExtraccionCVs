"""Las correcciones de una versión de las reglas, medidas una por una contra la versión anterior.

- versión 2 (reglas.MEJORAS, sobre la versión 1): salen del análisis de errores en Kaggle;
- versión 3 (reglas.MEJORAS_V3, sobre la versión 2): salen del análisis de los CVs reales (mitad de diseño) y de las
  etiquetas de Kaggle.

Para cada corrección:
- sola: la versión anterior más esa corrección;
- acumulada: la versión anterior más esa corrección y las de arriba (la última es la versión nueva);
- en los CVs reales, además, su aporte dentro de la versión nueva: la versión nueva completa contra la versión nueva
  sin esa corrección (varias reglas solo sirven juntas: la coma del lugar no cambia nada si la empresa no se encontró);
- qué puestos de la referencia gana y cuáles pierde, con ejemplos de Kaggle (los CVs reales solo se cuentan).

Se mide en dos lugares:
- Kaggle, partición de desarrollo (1,223 CVs): "puestos completamente correctos", también con el cargo estricto (el
  cargo completo, sin palabras de más), porque la prueba normal del cargo acepta palabras de más;
- CVs reales, mitad de diseño (extraccion.reglas_reales): puestos de la clave con el cargo correcto y completamente
  correctos. La mitad de control y la partición de prueba de Kaggle solo se miden al final.

Salidas en salidas/evaluacion/reglas_kaggle/: mejoras.md y mejoras.json (versión 2), mejoras_v3.md y mejoras_v3.json.
Uso: uv run python -m extraccion.reglas_mejoras [--version reglas_v2|reglas_v3] [--procesos N]
"""
import argparse
import json
import random
import sys
import time

from extraccion import config, reglas, reglas_reales
from extraccion.reglas_kaggle import DEFAULT_PROCESSES, OUT, kaggle_cvs, pct, prepare_cache, run_variants, summarize

METRICS = [("puestos_correctos", "Completamente correctos"), ("puestos_correctos_estricto", "Con cargo estricto"),
           ("puestos_p", "Puestos: precisión"), ("puestos_r", "Puestos: exhaustividad"), ("secciones_f1", "Secciones: F1"),
           ("descripcion_similitud", "Similitud de descripción")]
EXAMPLES = 2
# versión: (versión anterior, correcciones, sufijo de los archivos)
PLAN = {"reglas_v2": ("reglas", reglas.MEJORAS, ""), "reglas_v3": ("reglas_v2", reglas.MEJORAS_V3, "_v3")}
LABELS = {"reglas": "Versión 1", "reglas_v2": "Versión 2", "reglas_v3": "Versión 3"}


def variants(version: str) -> dict[str, dict]:
    previous, fixes, _ = PLAN[version]
    base = reglas.VERSIONES[previous]
    names = list(fixes)
    out = {"base": dict(base)}
    out.update({f"sola:{name}": {**base, name: True} for name in names})
    out.update({f"acumulada:{name}": {**base, **{n: True for n in names[:k + 1]}} for k, name in enumerate(names)})
    return out


def job_changes(base_jobs: list[dict], jobs: list[dict]) -> tuple[list, list]:
    """Puestos de la referencia que pasan a completamente correctos (ganados) y los que dejan de serlo (perdidos)."""
    before = {(j["id"], j["n"]): j for j in base_jobs}
    gained, lost = [], []
    for job in jobs:
        old = before[(job["id"], job["n"])]
        if old["error"] != "correcto" and job["error"] == "correcto":
            gained.append((old, job))
        elif old["error"] == "correcto" and job["error"] != "correcto":
            lost.append((old, job))
    return gained, lost


def describe(old: dict, new: dict) -> str:
    def state(job):
        title = job.get("puesto_pred")
        return f"{job['error']}" + (f', cargo "{title}"' if title is not None and job["error"] != "correcto" else "")
    return (f'`{old["id"]}` "{old["puesto_ref"]}" ({old["fechas_ref"] or "sin fechas"}): '
            f"{state(old)} → {state(new)}")


def extra_jobs(rows: list[dict]) -> int:
    return sum(r["puestos_pred"] - r["puestos_emparejados"] for r in rows)


def real_cvs(plan: dict[str, dict]) -> dict[str, tuple[dict, list[dict]]]:
    """Cada variante en la mitad de diseño de los CVs reales: (conteos, filas por puesto de la clave)."""
    design, _ = reglas_reales.split()
    out = {}
    for name, overrides in plan.items():
        outputs = reglas_reales.run(overrides)
        rows = reglas_reales.job_results(outputs, design)
        out[name] = (reglas_reales.summarize(rows, outputs, design), rows)
    return out


def real_changes(base_rows: list[dict], rows: list[dict], field: str) -> tuple[int, int]:
    return (sum(r[field] and not b[field] for r, b in zip(rows, base_rows)),
            sum(b[field] and not r[field] for r, b in zip(rows, base_rows)))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", default="reglas_v2", choices=list(PLAN))
    parser.add_argument("--procesos", type=int, default=DEFAULT_PROCESSES)
    args = parser.parse_args()
    previous, fixes, suffix = PLAN[args.version]
    old_label, new_label = LABELS[previous], LABELS[args.version]
    cvs = kaggle_cvs()
    prepare_cache(cvs, args.procesos)
    dev = [cv for cv in cvs if cv["particion"] == "desarrollo"]
    plan = variants(args.version)
    started = time.perf_counter()
    results = run_variants(dev, plan, args.procesos)
    new_version = reglas.VERSIONES[args.version]
    real = real_cvs({**plan, "nueva": dict(new_version),
                     **{f"sin:{name}": {**new_version, name: False} for name in fixes}})
    print(f"{len(plan)} variantes en {len(dev):,} CVs de desarrollo y en los CVs reales, {time.perf_counter() - started:.0f} s")
    summaries = {name: summarize(rows) for name, (rows, _) in results.items()}
    base_rows, base_jobs = results["base"]
    base = summaries["base"]
    real_base, real_base_rows = real["base"]
    rng = random.Random(config.KAGGLE_SEED)

    header = "| " + " | ".join(label for _, label in METRICS) + " |"
    table, details = [], []
    lines = [f"# Correcciones de la {new_label.lower()} de las reglas", "",
             f"Cada corrección se mide contra la {old_label.lower()}, sola y acumulada (la última acumulada es la "
             f"{new_label.lower()}).", "",
             f"- **Kaggle, partición de desarrollo:** {base['cvs']:,} CVs y {base['puestos_en_referencia']:,} puestos. Δ es "
             "el cambio en puestos completamente correctos, en puntos; Δ estricto, lo mismo con el cargo estricto. "
             "Ganados y perdidos son puestos de la referencia que pasan a completamente correctos o dejan de serlo.",
             f"- **CVs reales, mitad de diseño:** {len(reglas_reales.split()[0])} CVs y {real_base['puestos_clave']} puestos "
             f"en la clave. Cargo: puestos de la clave con el cargo correcto (ganados / perdidos). Correctos: puestos "
             f"completamente correctos (la {old_label.lower()} tiene {real_base['correcto']}). Es acuerdo con la clave de "
             "Opus, no exactitud.", "",
             f"- **Aporte en la {new_label.lower()}:** puestos completamente correctos de los CVs reales que se pierden al "
             f"quitar la corrección de la {new_label.lower()}.", "",
             "| Corrección | Kaggle sola: Δ | Δ estricto | Ganados | Perdidos | Puestos de más | Kaggle acumulada: Δ "
             "| Δ estricto | Reales sola: cargo | Correctos | Reales acumulada: cargo | Correctos | Reales: aporte |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, label in fixes.items():
        alone, cumulative = summaries[f"sola:{name}"], summaries[f"acumulada:{name}"]
        rows, jobs = results[f"sola:{name}"]
        gained, lost = job_changes(base_jobs, jobs)
        real_alone, real_alone_rows = real[f"sola:{name}"]
        real_cumulative, _ = real[f"acumulada:{name}"]
        title_gained, title_lost = real_changes(real_base_rows, real_alone_rows, "puesto")
        record = {
            "mejora": name, "descripcion": label,
            "sola_delta": (alone["puestos_correctos"] - base["puestos_correctos"]) * 100,
            "sola_delta_estricto": (alone["puestos_correctos_estricto"] - base["puestos_correctos_estricto"]) * 100,
            "ganados": len(gained), "perdidos": len(lost), "puestos_de_mas": extra_jobs(rows) - extra_jobs(base_rows),
            "acumulada_delta": (cumulative["puestos_correctos"] - base["puestos_correctos"]) * 100,
            "acumulada_delta_estricto": (cumulative["puestos_correctos_estricto"] - base["puestos_correctos_estricto"]) * 100,
            "reales_cargo_ganados": title_gained, "reales_cargo_perdidos": title_lost,
            "reales_correctos_delta": real_alone["correcto"] - real_base["correcto"],
            "reales_acumulada_cargo_delta": real_cumulative["puesto"] - real_base["puesto"],
            "reales_acumulada_correctos_delta": real_cumulative["correcto"] - real_base["correcto"],
            "reales_aporte": real["nueva"][0]["correcto"] - real[f"sin:{name}"][0]["correcto"],
            "reales_aporte_cargo": real["nueva"][0]["puesto"] - real[f"sin:{name}"][0]["puesto"],
        }
        table.append(record)
        lines.append(f"| {label} (`{name}`) | {record['sola_delta']:+.1f} | {record['sola_delta_estricto']:+.1f} | "
                     f"{len(gained)} | {len(lost)} | {record['puestos_de_mas']:+d} | {record['acumulada_delta']:+.1f} | "
                     f"{record['acumulada_delta_estricto']:+.1f} | +{title_gained} / −{title_lost} | "
                     f"{record['reales_correctos_delta']:+d} | {record['reales_acumulada_cargo_delta']:+d} | "
                     f"{record['reales_acumulada_correctos_delta']:+d} | {record['reales_aporte']:+d} |")
        details += ["", f"### `{name}`: {label}", "", f"En Kaggle gana {len(gained)} puestos y pierde {len(lost)}."]
        for kind, items in (("Gana", gained), ("Pierde", lost)):
            for old, new in rng.sample(items, min(EXAMPLES, len(items))):
                details.append(f"- {kind}: {describe(old, new)}")

    last = f"acumulada:{list(fixes)[-1]}"
    final, real_final = summaries[last], real[last][0]
    lines += ["", f"## {old_label} contra {new_label.lower()} (todas las correcciones)", "", "### Kaggle, desarrollo", "",
              "| Versión " + header, "|---|" + "---|" * len(METRICS)]
    for label, s in ((old_label, base), (new_label, final)):
        lines.append(f"| {label} | " + " | ".join(pct(s[key]) for key, _ in METRICS) + " |")
    lines += ["", "### CVs reales, mitad de diseño (puestos de la clave)", "",
              "| Versión | Encontrados | Cargo | Empresa | Fechas | Descripción | Completamente correctos | Puestos de más |",
              "|---|---|---|---|---|---|---|---|"]
    for label, s in ((old_label, real_base), (new_label, real_final)):
        lines.append(f"| {label} | " + " | ".join(f"{s[f]} de {s['puestos_clave']}" for f in reglas_reales.FIELDS)
                     + f" | {s['de_mas']} |")
    lines += ["", "## Qué hace cada corrección en Kaggle (ejemplos al azar)"] + details

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"mejoras{suffix}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    payload = {"filas": table, "anterior": base, "nueva": final, "reales_anterior": real_base, "reales_nueva": real_final,
               "version": args.version, "version_anterior": previous}
    if args.version == "reglas_v2":  # nombres que usa graficas.py desde la versión 2
        payload.update(v1=base, v2=final)
    (OUT / f"mejoras{suffix}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(lines))
    print(f"\nArchivos en {OUT.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()
