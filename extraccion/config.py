"""Rutas, modelo, precios y límites del experimento."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Datos de entrada (excluidos de git)
NECODEX_DIR = ROOT / "CVs_Necodex"
KAGGLE_CSV = ROOT / "CVs" / "Resume" / "Resume.csv"
KAGGLE_PDF_DIR = ROOT / "CVs" / "data" / "data"

# Salidas (excluidas de git: contienen información de los CVs)
OUT_DIR = ROOT / "salidas"
MANIFEST = OUT_DIR / "manifiesto.json"
TEXT_DIR = OUT_DIR / "textos"
REF_DIR = OUT_DIR / "referencias_kaggle"
RESP_DIR = OUT_DIR / "respuestas"
EVAL_DIR = OUT_DIR / "evaluacion"
PREVIEW_DIR = OUT_DIR / "vista_previa"

# Modelo y llamada (las llamadas en vivo usan streaming, así que el tope de salida puede ser alto)
MODEL = "claude-haiku-5-5"
EFFORT = "low"
MAX_TOKENS = 64000

# Brazos. v1: "texto" (texto limpio) y "pdf" (PDF completo).
# v2: PDF con triage (imágenes para escaneos, solo páginas del currículum para portafolios).
# v2_punteros (experimento E) y v2_amplio (experimento H).
# v3: todo el CV con el prompt rediseñado; v3_medio (esfuerzo medio) y v3_revision (segunda pasada).
# v31: la v3 con las reglas agregadas tras compararla con la referencia (y sus variantes _medio, _alto y _revision).
# v32 y v32_alto: la v3.1 con las reglas agregadas tras revisar sus errores en Necodex y en Kaggle.
# v33 y v33_alto: la v3.2 con las últimas reglas (proyectos y cursos en la sección de experiencia, rangos sin inicio,
# estado de los estudios, niveles de idioma por habilidad). Es el prompt de producción.
# referencia: el prompt v3.2 y el esquema completo con Claude Opus 5.5, como clave de respuestas
# (referencia_v3 y referencia_v31: las claves anteriores, con los prompts v3 y v3.1).
# Ver extraccion/arms.py.
ARMS = ("texto", "pdf", "v2", "v2_punteros", "v2_amplio", "v3", "v3_medio", "v3_revision", "v31", "v31_medio",
        "v31_revision", "v31_alto", "v32", "v32_alto", "v33", "v33_alto", "referencia", "referencia_v3",
        "referencia_v31")
DEFAULT_ARM = "v2"
DEFAULT_COMPARISON = ("pdf", "v2")
ARM_MODEL = {"referencia": "claude-opus-5-5", "referencia_v3": "claude-opus-5-5", "referencia_v31": "claude-opus-5-5"}
ARM_EFFORT = {"v3_medio": "medium", "v31_medio": "medium", "v31_alto": "high", "v32_alto": "high", "v33_alto": "high",
              "referencia": "high",
              "referencia_v3": "high", "referencia_v31": "high"}
REFERENCE_ARM = "referencia"

# Ruta local (extraccion/local_llm.py): Qwen3.5-9B en llama-server, en la PC. Fuera de AppData a propósito
# (Claude Desktop corre en un sandbox que redirige AppData).
LOCAL_DIR = Path.home() / "llm"
LLAMA_SERVER = LOCAL_DIR / "llama.cpp" / "llama-server.exe"
LOCAL_MODEL = LOCAL_DIR / "models" / "Qwen3.5-9B-Q6_K.gguf"
LOCAL_MMPROJ = LOCAL_DIR / "models" / "mmproj-F16.gguf"
LOCAL_MODEL_NAME = "qwen3.5-9b-q6_k"
LOCAL_SERVER_URL = "http://127.0.0.1:8080"
LOCAL_CONTEXT = 32768
LOCAL_MAX_TOKENS = 16000
LOCAL_IMAGE_LONG_EDGE_PX = 1600
LOCAL_ARMS = {"local": False, "local_pensar": True}   # brazo: ¿con razonamiento?
# Muestreo: el recomendado por Qwen sin razonamiento usa temperatura 0.7 y presence_penalty 1.5, pero castigar
# repeticiones estorba al copiar texto literal; para extraer se baja la temperatura y se quita la penalización.
LOCAL_SAMPLING = {False: {"temperature": 0.3, "top_p": 0.9, "top_k": 20, "min_p": 0.0, "presence_penalty": 0.0},
                  True: {"temperature": 0.6, "top_p": 0.95, "top_k": 20, "min_p": 0.0, "presence_penalty": 0.0}}

# Batch API (experimento D): 50 % del precio normal
BATCH_DISCOUNT = 0.5
BATCH_DIR = OUT_DIR / "lotes"
BATCH_POLL_SECONDS = 30

# Catálogo de empresas de Necodex (experimento G). Ya está en caché en salidas/empresas/catalogo.json; el respaldo
# de la base solo hace falta para regenerarlo, y no forma parte de este proyecto (ruta opcional por variable de entorno).
NECODEX_DUMP = Path(os.environ["NECODEX_DUMP"]) if os.environ.get("NECODEX_DUMP") else None
COMPANY_DIR = OUT_DIR / "empresas"
COMPANY_AUTO_MATCH = 95      # similitud igual o mayor: misma empresa sin preguntar
COMPANY_MIN_CANDIDATE = 70   # similitud menor: empresa nueva sin preguntar; en medio decide Claude

# Triage de la v2
IMAGE_ROUTE_MAX_CHARS_PER_PAGE = 100   # menos texto que esto por página: se trata como imagen
IMAGE_ROUTE_MAX_PAGES = 20
PORTFOLIO_MIN_PAGES = 6
PORTFOLIO_MIN_UNDATED_SHARE = 0.75     # proporción de páginas sin ningún año
IMAGE_LONG_EDGE_PX = 2000
JPEG_QUALITY = 85

# USD por millón de tokens (documentación de Anthropic, octubre de 2026).
# En Haiku 5.5 el precio sube cuando el prompt pasa de 100K tokens.
PRICES = {
    "claude-haiku-5-5": {
        "input": 0.10,
        "output": 0.50,
        "long_threshold": 100_000,
        "long_input": 0.50,
        "long_output": 2.50,
    },
    "claude-opus-5-5": {
        "input": 4.00,
        "output": 20.00,
        "long_threshold": float("inf"),
        "long_input": 4.00,
        "long_output": 20.00,
    },
}

# Supuestos para estimar el costo sin llamar a la API
EST_CHARS_PER_TOKEN = 3.5
EST_PDF_TOKENS_PER_PAGE = 4000
EST_IMAGE_TOKENS_PER_PAGE = 3700
EST_OUTPUT_TOKENS = 2600

DEFAULT_MAX_COST_USD = 2.0
DEFAULT_CONCURRENCY = 4

# Muestra de Kaggle: un CV por categoría
KAGGLE_SEED = 42
KAGGLE_MIN_CHARS = 1500
KAGGLE_MAX_CHARS = 12000


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    price = PRICES[model]
    if input_tokens > price["long_threshold"]:
        return (input_tokens * price["long_input"] + output_tokens * price["long_output"]) / 1_000_000
    return (input_tokens * price["input"] + output_tokens * price["output"]) / 1_000_000
