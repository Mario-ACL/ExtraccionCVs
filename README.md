# ExtraccionCVs

**Presentación del proyecto:** [¿Hace falta un LLM para leer un CV?](https://mario-acl.github.io/ExtraccionCVs/) (GitHub Pages; el código está en [docs/index.html](docs/index.html)).

Proyecto de la clase de Procesamiento de Lenguaje Natural: extraer y estructurar la información de CVs en PDF (secciones, experiencia laboral, educación, idiomas, habilidades…) y comparar tres rutas de solución:

| Ruta | Cómo funciona | Kaggle (40 PDFs digitales) | Segundos por CV |
|---|---|---|---|
| Reglas | Posición y estilo del texto, detector de columnas, léxico bilingüe de encabezados, gramática de fechas | 80.0 % (versión 3: 85.8 %) | 0.3 |
| LLM local | Qwen3.5-9B con visión en llama.cpp, en la GPU de la PC | 93.7 % | 76 |
| LLM por API | Claude Haiku 5.5 con salida estructurada | 97.4 % | 26 |

El reporte de avances, con todas las cifras, las salvedades y los próximos pasos, está en **[AVANCES.md](AVANCES.md)**.

**Demostración:** [demo_extraccion_cvs.ipynb](demo_extraccion_cvs.ipynb) recorre los datos y su exploración, cada ruta y sus resultados. No llama a ninguna API ni necesita la GPU: las reglas corren en vivo y las rutas con LLM usan sus respuestas guardadas. Se abre en VS Code (o Jupyter) con el kernel del `.venv` del proyecto, después de `uv sync`.

## Estructura

| Carpeta o archivo | Contenido |
|---|---|
| `extraccion/` | El pipeline: muestra, triage, prompts, esquema, las tres rutas, la evaluación y las gráficas |
| `docs/graficas/` | Figuras del reporte (solo cifras agregadas) |
| `AVANCES.md` | Reporte de avances |
| `demo_extraccion_cvs.ipynb` | Cuaderno de demostración (sus funciones de apoyo están en `extraccion/demo.py`) |
| `propuesta_proyecto.md`, `rutas_de_solucion.md` | Propuesta e investigación de rutas |
| `REGLAS_CV_COMPLETO.md` | Reglas para todo el CV (no solo la experiencia), contra el HTML de Kaggle y contra los LLM |
| `DECISIONES_REGLAS.md` | El orden en que se aplican las reglas, con un ejemplo de qué regla decide cada campo |
| `EXPERIMENTO_CRF.md` | Reglas aprendidas: un CRF entrenado con etiquetas sacadas del HTML de Kaggle, contra las reglas escritas a mano, y entrenado otra vez con diseños generados desde el mismo HTML |
| `EXPERIMENTO_*.md` (las reglas en `EXPERIMENTO_REGLAS.md`), `RESULTADOS_TODOS.md`, `PARAMETROS_Y_ESTADISTICAS.md`, `REVISION_RESULTADOS.md` | Detalle de cada experimento |
| `CVs/`, `CVs_Necodex/`, `salidas/` | Datos y resultados; excluidos de git porque contienen información de los CVs |

## Uso

```bash
uv sync
uv run python -m extraccion.reglas                                     # ruta de reglas
uv run python -m extraccion.local_llm --servidor                       # ruta local: servidor (dejarlo abierto)
uv run python -m extraccion.local_llm --brazo local --fuente kaggle_prueba
uv run python -m extraccion.kaggle_report --brazos v33 local reglas    # exactitud contra el HTML de Kaggle
uv run python -m extraccion.score --brazos v33 local reglas            # acuerdo con la clave de Opus
uv run python -m extraccion.reglas_kaggle                              # reglas en los 2,484 CVs de Kaggle
uv run python -m extraccion.reglas_ablacion                            # ablación de las reglas
uv run python -m extraccion.reglas_mejoras                             # correcciones de la versión 2, una por una
uv run python -m extraccion.reglas_mejoras --version reglas_v3         # correcciones de la versión 3 (Kaggle y CVs reales)
uv run python -m extraccion.reglas_reales --comparar                   # reglas contra LLM en cada mitad de los CVs reales
uv run python -m extraccion.reglas_completo                            # reglas del CV completo (brazo reglas_completo)
uv run python -m extraccion.reglas_completo_eval                       # CV completo: Kaggle, banco y CVs reales
uv run python -m extraccion.crf_eval --validacion                      # reglas aprendidas (CRF): validación cruzada en Kaggle
uv run python -m extraccion.crf_disenos --generar                      # CRF: diseños generados desde el HTML de Kaggle
uv run python -m extraccion.crf_eval --disenos                         # CRF: validación con diseños y plantillas apartadas
uv run python -m extraccion.graficas                                   # figuras de AVANCES.md
```

La ruta de API (`extraccion/run.py`, `extraccion/batch.py`) necesita una clave de Anthropic en `.env`; sus respuestas ya están guardadas en `salidas/respuestas/`.
