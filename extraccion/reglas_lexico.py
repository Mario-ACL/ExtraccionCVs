"""Las palabras de cargo aprendidas de Kaggle (reglas.TITLE_WORDS_KAGGLE), recalculadas desde las etiquetas.

En los 5,807 puestos de la partición de desarrollo cuenta, para cada palabra, en cuántos cargos y en cuántas
descripciones aparece. Una palabra es de cargo si aparece en al menos MIN_TITLES cargos, en más cargos que
descripciones, tiene al menos tres letras, no es un número y no es pista de empresa ("freelance"). Las que ya estaban
en el léxico escrito a mano (reglas.TITLE_WORDS) no se repiten.

Imprime la tabla y avisa si la lista de reglas.py ya no coincide con la que sale de los datos.
Uso: uv run python -m extraccion.reglas_lexico
"""
import gzip
import json
import sys
from collections import Counter

from extraccion import reglas
from extraccion.reglas_kaggle import cache_path, kaggle_cvs, prepare_cache

MIN_TITLES = 15


def counts() -> tuple[Counter, Counter, int]:
    """(cargos por palabra, descripciones por palabra, puestos) en la partición de desarrollo."""
    titles, descriptions, jobs = Counter(), Counter(), 0
    for cv in kaggle_cvs():
        if cv["particion"] != "desarrollo":
            continue
        with gzip.open(cache_path(cv["id"]), "rt", encoding="utf-8") as fh:
            reference = json.load(fh)["referencia"]
        for job in reference["experiencias"]:
            jobs += 1
            titles.update(set(reglas.plain(job["puesto"]).split()))
            descriptions.update(set(reglas.plain(job["descripcion"]).split()))
    return titles, descriptions, jobs


def learned(titles: Counter, descriptions: Counter) -> list[tuple[str, int, int]]:
    """[(palabra, cargos, descripciones)] de las palabras de cargo nuevas, de la más a la menos propia de los cargos."""
    rows = [(word, n, descriptions[word]) for word, n in titles.items()
            if n >= MIN_TITLES and n > descriptions[word] and len(word) >= 3 and not word.isdigit()
            and word not in reglas.TITLE_WORDS and not reglas.COMPANY_HINTS.search(word)]
    return sorted(rows, key=lambda row: row[1] / (row[1] + row[2]), reverse=True)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    cvs = kaggle_cvs()
    prepare_cache(cvs, 4)
    titles, descriptions, jobs = counts()
    rows = learned(titles, descriptions)
    print(f"{jobs:,} puestos de desarrollo. Palabras de cargo nuevas (en al menos {MIN_TITLES} cargos y en más cargos que "
          "descripciones):\n")
    print("| Palabra | Cargos | Descripciones | Proporción en cargos |\n|---|---|---|---|")
    for word, n, d in rows:
        print(f"| {word} | {n} | {d} | {n / (n + d):.2f} |")
    found = {word for word, _, _ in rows}
    if found != reglas.TITLE_WORDS_KAGGLE:
        print(f"\nAviso: reglas.TITLE_WORDS_KAGGLE no coincide. Sobran {sorted(reglas.TITLE_WORDS_KAGGLE - found)}, "
              f"faltan {sorted(found - reglas.TITLE_WORDS_KAGGLE)}")
    else:
        print(f"\nreglas.TITLE_WORDS_KAGGLE coincide ({len(found)} palabras).")


if __name__ == "__main__":
    main()
