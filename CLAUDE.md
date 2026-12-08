# ExtraccionCVs (proyecto de la clase de PLN)

Extracción y estructuración de CVs en PDF con tres rutas: reglas (`extraccion/reglas.py`), LLM local (`extraccion/local_llm.py`) y LLM por API (Claude Haiku 5.5, respuestas ya guardadas). El reporte principal es `AVANCES.md`. La demostración es `demo_extraccion_cvs.ipynb` (funciones en `extraccion/demo.py`): solo muestra CVs de Kaggle y cifras agregadas de los reales, y se guarda ejecutado, con sus salidas.

## Alcance

- Desde el 10 de noviembre de 2026 es **solo un proyecto de la clase**. Está separado de la tesis (`C:\Projects\Maestria\TrabajoTerminal`): no mezclar código, datos ni resultados entre los dos.
- Antes vivía en `C:\Projects\Maestria\ExploracionYExposicion\ExtraccionCVs`. Algunos documentos anteriores (`EXPERIMENTO_*.md`, `REVISION_RESULTADOS.md`) todavía mencionan la base de Necodex y la tesis: son historia, no el alcance actual.

## Reglas

- **No llamar a la API de Anthropic**, ni siquiera una prueba de conexión, salvo que el usuario lo pida explícitamente. Se evalúa sin conexión con las respuestas de `salidas/respuestas/`.
- **No abrir `.env`** (tiene la clave de API).
- **`CVs_Necodex/` son CVs reales sin anonimizar** y `salidas/` contiene sus datos. No mostrar datos personales en respuestas ni documentos: referirse a los CVs como `nec_01`–`nec_22` y reportar solo cifras agregadas. Para ejemplos, usar CVs de Kaggle.
- `scripts_by_necodex/` y `Notas/` son material interno de Necodex: no van en git.
- Descargas (modelos, binarios, OCR): pedir permiso con el archivo, la fuente y el tamaño.

## Entorno

- `uv` con Python 3.14, en `.venv`: `uv sync`, y `uv run python -m extraccion.<módulo>`.
- En esta PC, uv, Python y git están solo para este proyecto, en `.herramientas\` (fuera de git): en cada terminal, `. .\.herramientas\activar.ps1`. No se instalan para todo el sistema.
- La ruta local usa llama.cpp y Qwen3.5-9B (Q6_K y su proyector de visión) en `C:\Users\MasterHDXD\llm\`, fuera de AppData a propósito (el sandbox de Claude Desktop redirige AppData). RTX 5060 Ti de 16 GB. Servidor: `uv run python -m extraccion.local_llm --servidor`. Detenerlo al terminar.

## Evaluación

- **Kaggle** (`extraccion/kaggle_report.py`): exactitud real contra el HTML, en 60 archivos de 5 formatos (`extraccion/kaggle_variants.py`).
- **Reglas en todo Kaggle** (`extraccion/reglas_kaggle.py`, `extraccion/reglas_ablacion.py`): particiones vistos (24), desarrollo (1,223) y prueba (1,237). Los cambios a las reglas se deciden solo con desarrollo; prueba solo se mide, al final (ya se usó cinco veces: las versiones 2 y 3 de la experiencia, el CV completo de `reglas_completo`, el CRF y el CRF con diseño aleatorio; reportar así cualquier medición posterior). Cada componente de `reglas.COMPONENTES` se puede apagar.
- **Versiones de las reglas:** `reglas` (versión 1), `reglas_v2` (más `reglas.MEJORAS`) y `reglas_v3` (más `reglas.MEJORAS_V3`, para CVs reales), cada corrección medida con `extraccion/reglas_mejoras.py --version`. Cada versión es un brazo. Toda corrección nueva va como componente con nombre, comentario y ejemplo, y se queda solo si gana más de lo que pierde en desarrollo.
- **CVs reales en la ruta de reglas:** mitad de diseño y de control fijas (`extraccion/reglas_reales.py`, semilla 42). Solo se analiza la de diseño, y sin imprimir su texto: conteos, posiciones y `reglas_reales.shape` (cada palabra cambiada por su clase). La de control ya se midió cuatro veces: la experiencia de la versión 3, el CV completo de `reglas_completo` (6 de diciembre de 2026), el CRF y el CRF con diseño aleatorio (los dos el 7 de diciembre de 2026); reportar así cualquier medición posterior.
- **Reglas del CV completo** (`extraccion/reglas_completo.py`, brazo `reglas_completo`; su "salida" es la de `reglas_v3`): componentes en `COMPONENTES_CV` (primera ronda con Kaggle desarrollo, segunda desde `encabezados_en_columnas` con la mitad de diseño). Referencia de Kaggle en `extraccion/referencia_completa.py` (cache en `salidas/reglas_kaggle/referencias_completas.json.gz`: borrarla si cambia). Evaluación en `extraccion/reglas_completo_eval.py` (`--kaggle`, `--banco`, `--reales`, `--ablacion`). Detalle en `REGLAS_CV_COMPLETO.md`.
- **Reglas aprendidas** (`extraccion/crf.py`, `extraccion/crf_eval.py`, brazo `crf`; experimento 21, `EXPERIMENTO_CRF.md`): CRF lineal (python-crfsuite) que etiqueta cada palabra de la experiencia; etiquetas sacadas del HTML de Kaggle (cache en `salidas/crf/etiquetas.json.gz`: borrarla si cambian la alineación o las líneas de las reglas). Debe leer inglés y español: sus rasgos son de diseño y de léxicos bilingües, sin la palabra misma (la variante `seccion_palabras` es solo comparación). Se decide con validación cruzada en Kaggle desarrollo; variante `seccion`, c1 = 2.0.
- **Diseños generados para el CRF** (`extraccion/crf_disenos.py`, brazo `crf_disenos`; experimento 22, `EXPERIMENTO_CRF.md` §10): el HTML de Kaggle **desarrollo** rearmado en seis plantillas fijas y un diseño aleatorio por CV, convertido a PDF con Edge (`salidas/crf/disenos/`). Las plantillas `lateral_der` y `fechas_izquierda` son las apartadas de la validación: el diseño aleatorio no debe cubrirlas. El modelo final (`modelo_seccion_disenos`) usa originales y diseño aleatorio. La plantilla de dos columnas del banco no se usa para entrenar.
- `extraccion/dates.py` lo comparten la limpieza de los LLM y la referencia de Kaggle: los formatos de fecha que solo necesitan las reglas van en `reglas.py`.
- La prueba del cargo compara conjuntos de palabras y acepta palabras de más: reportar también el cargo estricto (`puestos_correctos_estricto` en `reglas_kaggle`).
- **CVs reales** (`extraccion/score.py`): acuerdo con una clave de Claude Opus 5.5 (`salidas/respuestas/referencia/`, prompt v3.2), **sin revisión humana**. No presentarlo como exactitud. La clasificación cambia según la clave (`referencia_v3`, `referencia_v31`).
- Todos los brazos se puntúan con la misma limpieza en código (`clean_extraction`).
- El ruido entre corridas idénticas llega a ~6 puntos en "completamente correcta".
