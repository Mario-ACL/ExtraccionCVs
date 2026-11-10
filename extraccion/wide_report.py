"""Experimento H: reporte de educación e idiomas extraídos (brazo v2_amplio).

No hay referencia automática para estos campos, así que el reporte resume lo extraído y arma una
hoja de revisión manual. La comparación de la experiencia laboral contra v2 se hace con
`extraccion.evaluate --brazos v2 v2_amplio`.

Salidas en salidas/evaluacion/v2_amplio_educacion_idiomas/: resumen.md y revision_educacion_idiomas.xlsx.

Uso: uv run python -m extraccion.wide_report [--etiqueta v2_amplio]
"""
import argparse
import sys
from collections import Counter

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from extraccion import config
from extraccion.evaluate import load_responses
from extraccion.schema import DATE_FORMAT

EDU_FIELDS = ["institucion", "titulo", "nivel", "especialidad", "inicio", "fin", "actual"]
LANG_FIELDS = ["idioma", "nivel_texto", "nivel_mcer"]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--etiqueta", default="v2_amplio")
    args = parser.parse_args()

    records = load_responses(config.RESP_DIR, args.etiqueta)
    if not records:
        sys.exit(f"Sin respuestas en salidas/respuestas/{args.etiqueta}")
    out_dir = config.EVAL_DIR / f"{args.etiqueta}_educacion_idiomas"
    out_dir.mkdir(parents=True, exist_ok=True)

    workbook = Workbook()
    edu_sheet = workbook.active
    edu_sheet.title = "educacion"
    edu_sheet.append(["cv_id", "n", *EDU_FIELDS, "fechas_validas", "correcto (sí/no/parcial)", "Notas"])
    lang_sheet = workbook.create_sheet("idiomas")
    lang_sheet.append(["cv_id", "n", *LANG_FIELDS, "correcto (sí/no/parcial)", "Notas"])

    levels, cefr, with_edu, with_lang, bad_dates, edu_total, lang_total = Counter(), Counter(), 0, 0, 0, 0, 0
    for cv_id, record in sorted(records.items()):
        education = record.get("educacion") or []
        languages = record.get("idiomas") or []
        with_edu += bool(education)
        with_lang += bool(languages)
        for n, item in enumerate(education, 1):
            edu_total += 1
            levels[item["nivel"]] += 1
            dates_ok = all(DATE_FORMAT.match(item[k]) for k in ("inicio", "fin")) and not (item["actual"] and item["fin"])
            bad_dates += not dates_ok
            edu_sheet.append([cv_id, n, *[item[f] for f in EDU_FIELDS], "sí" if dates_ok else "no", "", ""])
        for n, item in enumerate(languages, 1):
            lang_total += 1
            cefr[item["nivel_mcer"] or "(sin nivel)"] += 1
            lang_sheet.append([cv_id, n, *[item[f] for f in LANG_FIELDS], "", ""])

    for sheet in (edu_sheet, lang_sheet):
        sheet.freeze_panes = "C2"
        for cell in sheet[1]:
            cell.font = Font(bold=True)
            cell.fill = PatternFill("solid", fgColor="DDE6F0")
        for column in sheet.columns:
            sheet.column_dimensions[column[0].column_letter].width = 34 if column[0].value in ("institucion", "titulo", "especialidad") else 16
            for cell in column:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
    workbook.save(out_dir / "revision_educacion_idiomas.xlsx")

    lines = [
        f"# Educación e idiomas ({args.etiqueta})", "",
        f"CVs: {len(records)} | con educación: {with_edu} | con idiomas: {with_lang}",
        f"Estudios extraídos: {edu_total} | con fechas inválidas: {bad_dates}",
        f"Idiomas extraídos: {lang_total}", "",
        "Nivel educativo: " + ", ".join(f"{k} {v}" for k, v in levels.most_common()),
        "Nivel MCER: " + ", ".join(f"{k} {v}" for k, v in cefr.most_common()), "",
        "Revisión manual: revision_educacion_idiomas.xlsx",
    ]
    (out_dir / "resumen.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
