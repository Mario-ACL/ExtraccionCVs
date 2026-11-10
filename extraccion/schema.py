"""Esquema de salida: el JSON que se pide a Claude y su validación en Python."""
import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, ConfigDict

from extraccion.dates import parse_range

SECTION_TYPES = [
    "contacto",
    "perfil",
    "experiencia",
    "educacion",
    "habilidades",
    "idiomas",
    "certificaciones",
    "proyectos",
    "otros",
]

JOB_FIELDS = ["puesto", "empresa", "ubicacion", "fechas_texto", "inicio", "fin", "descripcion"]

# Esquema JSON enviado en output_config.format. La salida estructurada no admite `pattern`,
# así que el formato de las fechas se revisa después, en `date_problems`.
OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "idioma": {"type": "string", "enum": ["es", "en", "mixto"]},
        "secciones": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "tipo": {"type": "string", "enum": SECTION_TYPES},
                    "encabezado": {"type": "string"},
                },
                "required": ["tipo", "encabezado"],
                "additionalProperties": False,
            },
        },
        "experiencias": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    **{field: {"type": "string"} for field in JOB_FIELDS},
                    "actual": {"type": "boolean"},
                },
                "required": [*JOB_FIELDS, "actual"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["idioma", "secciones", "experiencias"],
    "additionalProperties": False,
}


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tipo: Literal[
        "contacto", "perfil", "experiencia", "educacion", "habilidades",
        "idiomas", "certificaciones", "proyectos", "otros",
    ]
    encabezado: str


class Job(BaseModel):
    model_config = ConfigDict(extra="forbid")
    puesto: str
    empresa: str
    ubicacion: str
    fechas_texto: str
    inicio: str
    fin: str
    actual: bool
    descripcion: str


class CVExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    idioma: Literal["es", "en", "mixto"]
    secciones: list[Section]
    experiencias: list[Job]


# ---------------------------------------------------------------------------
# Experimento E: descripciones como rangos de líneas del texto numerado
# ---------------------------------------------------------------------------
POINTER_JOB_FIELDS = ["puesto", "empresa", "ubicacion", "fechas_texto", "inicio", "fin", "descripcion_extra"]
OUTPUT_SCHEMA_POINTERS = {
    **OUTPUT_SCHEMA,
    "properties": {
        **OUTPUT_SCHEMA["properties"],
        "experiencias": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    **{field: {"type": "string"} for field in POINTER_JOB_FIELDS},
                    "actual": {"type": "boolean"},
                    "descripcion_lineas": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {"desde": {"type": "integer"}, "hasta": {"type": "integer"}},
                            "required": ["desde", "hasta"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": [*POINTER_JOB_FIELDS, "actual", "descripcion_lineas"],
                "additionalProperties": False,
            },
        },
    },
}


class LineRange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    desde: int
    hasta: int


class PointerJob(BaseModel):
    model_config = ConfigDict(extra="forbid")
    puesto: str
    empresa: str
    ubicacion: str
    fechas_texto: str
    inicio: str
    fin: str
    actual: bool
    descripcion_lineas: list[LineRange]
    descripcion_extra: str


class PointerExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    idioma: Literal["es", "en", "mixto"]
    secciones: list[Section]
    experiencias: list[PointerJob]


BULLET = re.compile(r"^[\s•●▪■◦‣·∙○◆►\-*]+")


def rebuild_from_pointers(extraction: PointerExtraction, lines: list[str]) -> tuple[CVExtraction, int]:
    """Convierte los rangos de líneas en descripciones literales. Devuelve la extracción y cuántos rangos eran inválidos."""
    invalid = 0
    jobs = []
    for job in extraction.experiencias:
        parts = []
        for span in job.descripcion_lineas:
            if not 1 <= span.desde <= span.hasta <= len(lines):
                invalid += 1
                continue
            parts += [BULLET.sub("", line).strip() for line in lines[span.desde - 1: span.hasta]]
        if job.descripcion_extra.strip():
            parts.append(job.descripcion_extra.strip())
        data = job.model_dump(exclude={"descripcion_lineas", "descripcion_extra"})
        jobs.append(Job(**data, descripcion="\n".join(p for p in parts if p)))
    return CVExtraction(idioma=extraction.idioma, secciones=extraction.secciones, experiencias=jobs), invalid


# ---------------------------------------------------------------------------
# Experimento H: educación e idiomas además de secciones y experiencia
# ---------------------------------------------------------------------------
EDUCATION_LEVELS = ["secundaria", "bachillerato", "tecnico", "licenciatura", "especialidad", "maestria", "doctorado", "otro"]
CEFR_LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2", "nativo", ""]
EDUCATION_FIELDS = ["institucion", "titulo", "especialidad", "inicio", "fin"]
OUTPUT_SCHEMA_WIDE = {
    **OUTPUT_SCHEMA,
    "properties": {
        **OUTPUT_SCHEMA["properties"],
        "educacion": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    **{field: {"type": "string"} for field in EDUCATION_FIELDS},
                    "nivel": {"type": "string", "enum": EDUCATION_LEVELS},
                    "actual": {"type": "boolean"},
                },
                "required": [*EDUCATION_FIELDS, "nivel", "actual"],
                "additionalProperties": False,
            },
        },
        "idiomas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "idioma": {"type": "string"},
                    "nivel_texto": {"type": "string"},
                    "nivel_mcer": {"type": "string", "enum": CEFR_LEVELS},
                },
                "required": ["idioma", "nivel_texto", "nivel_mcer"],
                "additionalProperties": False,
            },
        },
    },
    "required": [*OUTPUT_SCHEMA["required"], "educacion", "idiomas"],
}


class Education(BaseModel):
    model_config = ConfigDict(extra="forbid")
    institucion: str
    titulo: str
    nivel: Literal["secundaria", "bachillerato", "tecnico", "licenciatura", "especialidad", "maestria", "doctorado", "otro"]
    especialidad: str
    inicio: str
    fin: str
    actual: bool


class Language(BaseModel):
    model_config = ConfigDict(extra="forbid")
    idioma: str
    nivel_texto: str
    nivel_mcer: Literal["A1", "A2", "B1", "B2", "C1", "C2", "nativo", ""]


class WideExtraction(CVExtraction):
    educacion: list[Education]
    idiomas: list[Language]


# ---------------------------------------------------------------------------
# v3: toda la información del CV, alineada con las tablas de Necodex
# (Profile, ProfileContactInformation, ProfileExperience, ProfileEducation, ProfileLanguage,
# ProfileSkill y ProfileRecruitment); lo que no tiene tabla queda en sus propias listas.
# ---------------------------------------------------------------------------
SECTION_TYPES_FULL = [*SECTION_TYPES[:-1], "logros", "publicaciones", "voluntariado", "referencias", "intereses", "otros"]
CONTACT_TYPES = ["email", "telefono", "whatsapp", "linkedin", "github", "portafolio", "behance", "stackoverflow",
                 "sitio_web", "red_social", "otro"]
OFFICIAL_ID_TYPES = ["CURP", "RFC", "NSS", "INE", "pasaporte", "otro"]
JOB_TYPES = ["empleo", "practicas", "independiente", "voluntariado", "otro"]
WORK_MODES = ["presencial", "remoto", "hibrido", ""]
EDUCATION_STATUS = ["concluido", "en_curso", "inconcluso", ""]
COURSE_TYPES = ["certificacion", "curso", "diplomado", "taller", "otro"]
SKILL_CATEGORIES = ["lenguaje_programacion", "framework_frontend", "framework_backend", "base_datos", "herramienta_software",
                    "nube", "control_versiones", "sistema_operativo", "movil", "ia", "pruebas", "habilidad_blanda", "otra"]
YES_NO = ["si", "no", ""]


def _object(properties: dict) -> dict:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def _strings(*names: str) -> dict:
    return {name: {"type": "string"} for name in names}


def _enum(values: list[str]) -> dict:
    return {"type": "string", "enum": values}


def _list(item: dict) -> dict:
    return {"type": "array", "items": item}


OUTPUT_SCHEMA_FULL = _object({
    "idioma": _enum(["es", "en", "mixto"]),
    "secciones": _list(_object({"tipo": _enum(SECTION_TYPES_FULL), "encabezado": {"type": "string"}})),
    "datos_personales": _object({
        **_strings("nombre", "apellidos", "titulo_profesional", "fecha_nacimiento", "edad", "nacionalidad", "ubicacion"),
        "genero": _enum(["masculino", "femenino", "otro", ""]),
        "disponibilidad_reubicacion": _enum(YES_NO),
        "disponibilidad_viajar": _enum(YES_NO),
        "identificadores_oficiales": _list(_enum(OFFICIAL_ID_TYPES)),
    }),
    "contactos": _list(_object({"tipo": _enum(CONTACT_TYPES), "valor": {"type": "string"}})),
    **_strings("resumen", "anios_experiencia_texto", "expectativa_salarial", "salario_actual"),
    "experiencias": _list(_object({
        **_strings("puesto", "empresa", "ubicacion"),
        "modalidad": _enum(WORK_MODES),
        "tipo": _enum(JOB_TYPES),
        **_strings("fechas_texto", "inicio", "fin"),
        "actual": {"type": "boolean"},
        "descripcion": {"type": "string"},
        "descripcion_compartida": {"type": "boolean"},
    })),
    "educacion": _list(_object({
        **_strings("institucion", "titulo"),
        "nivel": _enum(EDUCATION_LEVELS),
        **_strings("especialidad", "ubicacion", "fechas_texto", "inicio", "fin"),
        "actual": {"type": "boolean"},
        "estado": _enum(EDUCATION_STATUS),
        "descripcion": {"type": "string"},
    })),
    "certificaciones": _list(_object({"tipo": _enum(COURSE_TYPES), **_strings("nombre", "emisor", "fechas_texto", "fecha", "descripcion")})),
    "idiomas": OUTPUT_SCHEMA_WIDE["properties"]["idiomas"],
    "habilidades": _list(_object({"nombre": {"type": "string"}, "categoria": _enum(SKILL_CATEGORIES), "nivel_texto": {"type": "string"}})),
    "proyectos": _list(_object(_strings("nombre", "rol", "fechas_texto", "inicio", "fin", "enlace", "descripcion"))),
    "logros": _list(_object(_strings("descripcion", "fecha"))),
    "publicaciones": _list(_object(_strings("titulo", "medio", "fecha", "enlace"))),
    "referencias": _list(_object(_strings("nombre", "relacion", "empresa"))),
    "intereses": _list({"type": "string"}),
    "otros": _list(_object(_strings("encabezado", "contenido"))),
})


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FullSection(Strict):
    tipo: Literal[tuple(SECTION_TYPES_FULL)]
    encabezado: str


class PersonalData(Strict):
    nombre: str
    apellidos: str
    titulo_profesional: str
    fecha_nacimiento: str
    edad: str
    nacionalidad: str
    ubicacion: str
    genero: Literal["masculino", "femenino", "otro", ""]
    disponibilidad_reubicacion: Literal["si", "no", ""]
    disponibilidad_viajar: Literal["si", "no", ""]
    identificadores_oficiales: list[Literal[tuple(OFFICIAL_ID_TYPES)]]


class Contact(Strict):
    tipo: Literal[tuple(CONTACT_TYPES)]
    valor: str


class FullJob(Job):
    modalidad: Literal[tuple(WORK_MODES)]
    tipo: Literal[tuple(JOB_TYPES)]
    descripcion_compartida: bool


class FullEducation(Education):
    ubicacion: str
    fechas_texto: str
    estado: Literal[tuple(EDUCATION_STATUS)]
    descripcion: str


class Course(Strict):
    tipo: Literal[tuple(COURSE_TYPES)]
    nombre: str
    emisor: str
    fechas_texto: str
    fecha: str
    descripcion: str


class Skill(Strict):
    nombre: str
    categoria: Literal[tuple(SKILL_CATEGORIES)]
    nivel_texto: str


class Project(Strict):
    nombre: str
    rol: str
    fechas_texto: str
    inicio: str
    fin: str
    enlace: str
    descripcion: str


class Achievement(Strict):
    descripcion: str
    fecha: str


class Publication(Strict):
    titulo: str
    medio: str
    fecha: str
    enlace: str


class Reference(Strict):
    nombre: str
    relacion: str
    empresa: str


class Other(Strict):
    encabezado: str
    contenido: str


class FullExtraction(Strict):
    idioma: Literal["es", "en", "mixto"]
    secciones: list[FullSection]
    datos_personales: PersonalData
    contactos: list[Contact]
    resumen: str
    anios_experiencia_texto: str
    expectativa_salarial: str
    salario_actual: str
    experiencias: list[FullJob]
    educacion: list[FullEducation]
    certificaciones: list[Course]
    idiomas: list[Language]
    habilidades: list[Skill]
    proyectos: list[Project]
    logros: list[Achievement]
    publicaciones: list[Publication]
    referencias: list[Reference]
    intereses: list[str]
    otros: list[Other]


assert set(OUTPUT_SCHEMA_FULL["properties"]) == set(FullExtraction.model_fields)

# El esquema completo excede el tamaño de gramática que admite la salida estructurada, así que la v3
# pide cada CV en dos partes con el mismo prompt: la trayectoria y el perfil.
FULL_PARTS = {
    "trayectoria": ["idioma", "secciones", "experiencias", "educacion", "certificaciones", "proyectos"],
    "perfil": ["datos_personales", "contactos", "resumen", "anios_experiencia_texto", "expectativa_salarial", "salario_actual",
               "idiomas", "habilidades", "logros", "publicaciones", "referencias", "intereses", "otros"],
}
assert sorted(sum(FULL_PARTS.values(), [])) == sorted(OUTPUT_SCHEMA_FULL["properties"])


def part_schema(part: str) -> dict:
    return _object({key: OUTPUT_SCHEMA_FULL["properties"][key] for key in FULL_PARTS[part]})


# Complementos que el prompt pide sacar del puesto y de la empresa, y que Haiku con esfuerzo bajo no siempre
# saca: un paréntesis al final (de 3 o más caracteres, para no tocar "Desarrollador(a)"), en el puesto lo que
# sigue a un guion con espacios ("Frontend Developer – UI Engineering") y en la empresa un intermediario o
# cliente ("… al servicio de SCT Sonora", "… via eTouch Systems").
TRAILING_PARENTHESIS = re.compile(r"^(?P<name>.*\S)\s*(?P<extra>\([^()]{3,}\))\s*$")
TITLE_DASH = re.compile(r"^(?P<name>.*?\S)\s+[-–—]\s+(?P<extra>\S.*)$")
COMPANY_INTERMEDIARY = re.compile(r"^(?P<name>.*?\S)\s+(?P<extra>(?:(?i:al servicio de)|via|vía)\s+\S.*)$")


def split_complements(text: str, patterns: tuple) -> tuple[str, list[str]]:
    """El nombre sin sus complementos y los complementos quitados, en el orden en que aparecían."""
    extras = []
    changed = True
    while changed:
        changed = False
        for pattern in patterns:
            match = pattern.match(text)
            if match:
                text, changed = match.group("name").rstrip(" ,;"), True
                extras.insert(0, match.group("extra").strip())
    return text, extras


def clean_jobs(jobs: list[dict]) -> list[dict]:
    """Copia de las experiencias con los complementos del puesto y de la empresa (ver arriba) al inicio de la descripción."""
    cleaned = []
    for job in jobs:
        job = dict(job)
        title, title_extras = split_complements(job["puesto"], (TRAILING_PARENTHESIS, TITLE_DASH))
        company, company_extras = split_complements(job["empresa"], (TRAILING_PARENTHESIS, COMPANY_INTERMEDIARY))
        moved = [extra for extra in title_extras + company_extras if extra not in job["descripcion"]]
        job["puesto"], job["empresa"] = title, company
        if moved:
            job["descripcion"] = "\n".join([*moved, job["descripcion"]]).strip("\n")
        cleaned.append(job)
    return cleaned


def _more_precise(model: str, parsed: str) -> str:
    """La fecha del modelo, salvo que falte, sea menos precisa ("2013" contra "2013-12") o contradiga la del texto."""
    if not parsed or model == parsed or (model and model.startswith(parsed)):
        return model
    return parsed


def refine_dates(item: dict, single_date_is_end: bool) -> None:
    """Corrige inicio, fin y actual con las fechas de fechas_texto, que el modelo copia literal (ver parse_range).

    Solo completa o precisa lo que el modelo dejó vacío, menos preciso o en contradicción con el texto. Si el texto
    trae más de dos fechas (por ejemplo, varios periodos de un mismo puesto), no toca nada.
    """
    parsed = parse_range(item.get("fechas_texto", ""))
    if parsed is None or len(parsed["fechas"]) > 2:
        return
    dates, role = parsed["fechas"], parsed["rol"]
    has_current = "actual" in item
    if role == "rango":
        item["inicio"] = _more_precise(item["inicio"], dates[0])
        item["fin"] = _more_precise(item["fin"], dates[1])
        if has_current:
            item["actual"] = False
    elif role == "inicio":
        item["inicio"] = _more_precise(item["inicio"], dates[0])
        if parsed["actual"] and has_current:
            item["actual"], item["fin"] = True, ""
    elif role == "fin":
        item["fin"] = _more_precise(item["fin"], dates[0])
        if item["inicio"] == item["fin"]:
            item["inicio"] = ""
    elif single_date_is_end:  # fecha única en un estudio o curso: es la de término
        item["fin"] = _more_precise(item["fin"], dates[0])
        if item["inicio"] == item["fin"]:
            item["inicio"] = ""
    elif not item.get("actual"):  # fecha única en un puesto: es inicio y también fin
        item["inicio"] = _more_precise(item["inicio"], dates[0])
        item["fin"] = _more_precise(item["fin"], dates[0])


# Nombres de idiomas en inglés o sin acentos, al nombre en español que pide el prompt.
LANGUAGE_NAMES = {
    "english": "Inglés", "ingles": "Inglés", "spanish": "Español", "espanol": "Español", "castellano": "Español",
    "french": "Francés", "frances": "Francés", "german": "Alemán", "aleman": "Alemán", "portuguese": "Portugués",
    "portugues": "Portugués", "italian": "Italiano", "italiano": "Italiano", "chinese": "Chino", "chino": "Chino",
    "mandarin": "Chino mandarín", "japanese": "Japonés", "japones": "Japonés", "korean": "Coreano", "coreano": "Coreano",
    "russian": "Ruso", "ruso": "Ruso", "arabic": "Árabe", "arabe": "Árabe", "dutch": "Neerlandés", "catalan": "Catalán",
}


def language_name(name: str) -> str:
    key = "".join(ch for ch in unicodedata.normalize("NFKD", name.strip().lower()) if not unicodedata.combining(ch))
    return LANGUAGE_NAMES.get(key, name)


def clean_extraction(full: dict) -> tuple[dict, list[str]]:
    """Limpieza determinista de una extracción completa, más avisos para revisión humana.

    - Saca los complementos del puesto y de la empresa (clean_jobs) y los pone al inicio de la descripción.
    - Completa y precisa las fechas con las de fechas_texto (refine_dates).
    - Pone el nombre de los idiomas en español.
    - Quita las habilidades repetidas (mismo nombre normalizado).
    - Si una entrada es actual, su fin queda vacío.
    - Avisa (sin corregir, porque puede venir así en el CV) cuando el inicio es posterior al fin y cuando una
      experiencia no tiene puesto ni empresa.
    """
    full = {**full, "experiencias": clean_jobs(full["experiencias"])}
    for list_name, single_date_is_end in (("experiencias", False), ("educacion", True), ("proyectos", False)):
        full[list_name] = [dict(item) for item in full[list_name]]
        for item in full[list_name]:
            refine_dates(item, single_date_is_end)
    full["idiomas"] = [{**item, "idioma": language_name(item["idioma"])} for item in full["idiomas"]]

    def key(text: str) -> str:
        return re.sub(r"[^\w]+", " ", text.lower()).strip()

    seen, skills = set(), []
    for skill in full["habilidades"]:
        if key(skill["nombre"]) not in seen:
            seen.add(key(skill["nombre"]))
            skills.append(skill)
    full = {**full, "habilidades": skills}
    warnings = []
    for list_name in ("experiencias", "educacion", "proyectos"):
        for n, item in enumerate(full[list_name], 1):
            if item.get("actual") and item["fin"]:
                item["fin"] = ""
            start, end = item["inicio"], item["fin"]
            if start and end and start[:min(len(start), len(end))] > end[:min(len(start), len(end))]:
                warnings.append(f"{list_name} {n}: el inicio ({start}) es posterior al fin ({end})")
    for n, job in enumerate(full["experiencias"], 1):
        if not job["puesto"].strip() and not job["empresa"].strip():
            warnings.append(f"experiencias {n}: sin puesto ni empresa")
    return full, warnings


def project_to_v2(full: dict) -> dict:
    """La parte de una extracción completa con la forma de la v2 (secciones y experiencia), para las comparaciones."""
    return {
        "idioma": full["idioma"],
        "secciones": [{"tipo": s["tipo"] if s["tipo"] in SECTION_TYPES else "otros", "encabezado": s["encabezado"]}
                      for s in full["secciones"]],
        "experiencias": [{field: job[field] for field in Job.model_fields} for job in full["experiencias"]],
    }


DATE_FORMAT = re.compile(r"^(\d{4}(-(0[1-9]|1[0-2]))?)?$")


def date_problems(job: Job) -> list[str]:
    """Problemas de formato o coherencia en las fechas de una experiencia."""
    problems = []
    for name in ("inicio", "fin"):
        if not DATE_FORMAT.match(getattr(job, name)):
            problems.append(f"{name} no es AAAA-MM ni AAAA")
    if job.actual and job.fin:
        problems.append("actual=true pero fin no está vacío")
    if job.inicio and job.fin and DATE_FORMAT.match(job.inicio) and DATE_FORMAT.match(job.fin):
        # Comparar con la precisión común: "2019-09" contra "2019" se compara por año.
        precision = min(len(job.inicio), len(job.fin))
        if job.inicio[:precision] > job.fin[:precision]:
            problems.append("inicio posterior a fin")
    return problems
