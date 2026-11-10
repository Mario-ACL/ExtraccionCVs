"""Normalización de fechas de CV a AAAA-MM o AAAA (para las referencias de Kaggle y la limpieza en código)."""
import re
import unicodedata

MONTHS = {
    "ene": 1, "enero": 1, "jan": 1, "january": 1,
    "feb": 2, "febrero": 2, "february": 2,
    "mar": 3, "marzo": 3, "march": 3,
    "abr": 4, "abril": 4, "apr": 4, "april": 4,
    "may": 5, "mayo": 5,
    "jun": 6, "junio": 6, "june": 6,
    "jul": 7, "julio": 7, "july": 7,
    "ago": 8, "agosto": 8, "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "septiembre": 9, "setiembre": 9, "september": 9,
    "oct": 10, "octubre": 10, "october": 10,
    "nov": 11, "noviembre": 11, "november": 11,
    "dic": 12, "diciembre": 12, "dec": 12, "december": 12,
}
PRESENT = {"present", "presente", "current", "currently", "actualidad", "actual", "now", "today", "hoy", "a la fecha"}


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch)).strip(" .,")


def normalize_date(text: str) -> tuple[str, bool]:
    """Convierte una fecha suelta a ("AAAA-MM" | "AAAA" | "", es_actual)."""
    plain = _plain(text)
    if not plain:
        return "", False
    if plain in PRESENT:
        return "", True
    match = re.search(r"\b(0?[1-9]|1[0-2])\s*[/.-]\s*((?:19|20)\d{2})\b", plain)
    if match:
        return f"{match.group(2)}-{int(match.group(1)):02d}", False
    match = re.search(r"\b((?:19|20)\d{2})\s*[/.-]\s*(0?[1-9]|1[0-2])\b", plain)
    if match:
        return f"{match.group(1)}-{int(match.group(2)):02d}", False
    match = re.search(r"([a-z]+)\.?\s*(?:de\s+)?((?:19|20)\d{2})", plain)
    if match and match.group(1) in MONTHS:
        return f"{match.group(2)}-{MONTHS[match.group(1)]:02d}", False
    match = re.search(r"\b((?:19|20)\d{2})\b", plain)
    if match:
        return match.group(1), False
    return "", False


# Una fecha dentro de un texto de rango: mes con nombre y año ("dic. 2013", "diciembre de 2013", "febrero del 2013"),
# mes/año ("09/2021"), año-mes ("2019-09") o solo el año.
_MONTH_NAMES = "|".join(sorted(MONTHS, key=len, reverse=True))
_DATE_IN_RANGE = re.compile(
    rf"\b(?P<mon>{_MONTH_NAMES})\.?\s*(?:del?\s+)?(?P<y1>(?:19|20)\d{{2}})\b"
    r"|\b(?P<m2>0?[1-9]|1[0-2])\s*[/.]\s*(?P<y2>(?:19|20)\d{2})\b"
    r"|\b(?P<y3>(?:19|20)\d{2})\s*[/.-]\s*(?P<m3>0[1-9]|1[0-2])\b(?!\s*(?:de|del)\b)"
    r"|\b(?P<y4>(?:19|20)\d{2})\b"
)
_PRESENT_IN_RANGE = re.compile(r"\b(actualidad|actualmente|presente|present|current|currently|a la fecha|hoy|now|today)\b")
_SEPARATOR = r"(?:-|–|—|\bto\b|\bal?\b|\bhasta\b)"


_MONTH_PAIR = re.compile(rf"^(?P<mon1>{_MONTH_NAMES})\.?\s*{_SEPARATOR}\s*(?P<mon2>{_MONTH_NAMES})\.?\s*(?:del?\s+)?(?P<y>(?:19|20)\d{{2}})\b")


def parse_range(text: str) -> dict | None:
    """Lee un texto de fechas copiado del CV ("ene. 2020 – actualidad", "19 de diciembre de 2013-1 de febrero del 2013").

    Devuelve None si no hay fechas, o {"fechas": [...], "rol": ..., "actual": bool}, donde rol es:
    - "rango": dos o más fechas;
    - "inicio": una fecha seguida de un separador ("2023 -", "ene. 2015 - fin de proyecto", "ene 2020 – actualidad");
      actual es true si después dice "actualidad" o no dice nada (rango abierto);
    - "fin": una fecha precedida de un separador ("- oct 2005");
    - "unica": una fecha sola ("2021", "07/2016").
    """
    plain = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(ch for ch in plain if not unicodedata.combining(ch)).strip(" .,;")
    pair = _MONTH_PAIR.match(plain)  # "jul – oct 1992": el primer mes toma el año del segundo
    if pair:
        year = pair.group("y")
        return {"fechas": [f"{year}-{MONTHS[pair.group('mon1')]:02d}", f"{year}-{MONTHS[pair.group('mon2')]:02d}"],
                "rol": "rango", "actual": False}
    matches = list(_DATE_IN_RANGE.finditer(plain))
    found = []
    for match in matches:
        if match.group("mon"):
            found.append(f"{match.group('y1')}-{MONTHS[match.group('mon')]:02d}")
        elif match.group("m2"):
            found.append(f"{match.group('y2')}-{int(match.group('m2')):02d}")
        elif match.group("y3"):
            found.append(f"{match.group('y3')}-{match.group('m3')}")
        else:
            found.append(match.group("y4"))
    if not found:
        return None
    present = bool(_PRESENT_IN_RANGE.search(plain))
    if len(found) >= 2:
        return {"fechas": found, "rol": "rango", "actual": False}
    before, after = plain[:matches[0].start()].strip(), plain[matches[0].end():].strip()
    separator_after = re.match(rf"^{_SEPARATOR}\s*(?P<resto>.*)$", after)
    if separator_after:
        rest = separator_after.group("resto").strip(" .,;")
        return {"fechas": found, "rol": "inicio", "actual": present or not rest}
    if present:
        return {"fechas": found, "rol": "inicio", "actual": True}
    if re.search(rf"{_SEPARATOR}$", before):
        return {"fechas": found, "rol": "fin", "actual": False}
    return {"fechas": found, "rol": "unica", "actual": False}
