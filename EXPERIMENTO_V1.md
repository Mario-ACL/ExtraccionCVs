# Experimento v1: texto vs PDF con Claude Haiku 5.5

**Pregunta:** ¿extrae mejor las secciones y la experiencia laboral Claude Haiku 5.5 si recibe el texto limpio del PDF o si recibe el PDF completo (texto e imagen de cada página)?

## Diseño

| | Brazo A: texto | Brazo B: PDF |
|---|---|---|
| Entrada | Texto extraído con pdfplumber y limpiado (sin íconos, caracteres invisibles ni glifos `(cid)`); sin separar columnas | El PDF original como bloque `document` |
| Modelo | `claude-haiku-5-5`, `effort: low` | Igual |
| Salida | JSON con esquema fijo (`extraccion/schema.py`) | Igual |
| Instrucciones | `extraccion/prompt.py` | Igual, salvo la frase de introducción |

**Muestra (46 CVs):**

- Los 22 CVs de Necodex, con IDs anónimos `nec_01` a `nec_22` (en orden alfabético de archivo).
- 24 CVs de Kaggle, uno por categoría, elegidos al azar con semilla 42 entre los que tienen al menos un puesto etiquetado y entre 1,500 y 12,000 caracteres.

**Qué se extrae:**

- Secciones: tipo (una de 9) y encabezado tal como aparece.
- Por cada puesto: puesto, empresa, ubicación, texto de las fechas, inicio y fin (AAAA-MM o AAAA), si es el puesto actual, y la descripción completa copiada literalmente.

## Cómo correrlo

Desde la carpeta `ExtraccionCVs` (con `uv run` o con `.venv\Scripts\python`). Desde la v2, los valores por defecto de los scripts son los de la v2; para la v1 hay que pedir `--brazo v1 --fuente todas` y `--brazos texto pdf`.

1. **Armar la muestra** (local, sin API):
   ```bash
   uv run python -m extraccion.sample
   ```
2. **Simulación** (local, sin API): arma las 92 solicitudes, estima el costo y guarda una vista previa en `salidas/vista_previa/`.
   ```bash
   uv run python -m extraccion.run --brazo v1 --fuente todas
   ```
3. **Piloto** (llama a la API): 3 CVs, ambos brazos.
   ```bash
   uv run python -m extraccion.run --brazo v1 --fuente todas --solo nec_02 nec_03 kag_hr_18297650 --ejecutar
   ```
4. **Corrida completa** (llama a la API):
   ```bash
   uv run python -m extraccion.run --brazo v1 --fuente todas --ejecutar
   ```
5. **Evaluación** (local, sin API); los resultados quedan en `salidas/evaluacion/texto_vs_pdf/`:
   ```bash
   uv run python -m extraccion.evaluate --brazos texto pdf
   ```

### Protecciones del gasto

- Sin `--ejecutar` el script nunca llama a la API.
- Con `--ejecutar` pide escribir `si` antes de empezar (o `--si` para omitirlo).
- Tope de costo con `--max-costo` (por defecto $2): se revisa contra el estimado antes de empezar y contra el gasto real durante la corrida.
- Cada respuesta se guarda en `salidas/respuestas/<brazo>/<cv_id>.json` y no se vuelve a pedir, salvo con `--forzar`.
- La clave se lee de `.env` (`ANTHROPIC_API_KEY=...`); el código nunca la imprime.

**Costo estimado de la corrida completa:** ~$0.13 USD (92 solicitudes). El portafolio de 24 páginas (`nec_16`) puede pasar de 100K tokens en el brazo PDF, donde Haiku cobra más, pero sigue siendo de centavos.

## Evaluación

| Qué | Cómo | Dónde |
|---|---|---|
| Kaggle | Contra la referencia del HTML: secciones con título (P/R/F1 y tipo correcto), puestos (P/R/F1), puesto exacto, inicio, fin, actual y similitud de la descripción. Empresa y ubicación no se evalúan (en Kaggle son marcadores genéricos). | `resumen.md`, `kaggle_detalle.csv` |
| Todos los CVs | Respuestas válidas, fechas con formato y orden correctos, puesto y líneas de la descripción que aparecen en el texto del PDF (anclaje). | `resumen.md` |
| Necodex | Revisión manual: ambos brazos lado a lado, una fila por puesto, con una columna que señala en qué difieren. Llenar las columnas "A correcto" y "B correcto" (sí / no / parcial). | `revision_necodex.xlsx` |
| Eficiencia | Tokens, costo y segundos por CV en cada brazo. | `resumen.md` |

Todo queda en `salidas/evaluacion/`.

## Archivos

| Archivo | Qué hace |
|---|---|
| `extraccion/config.py` | Rutas, modelo, precios, supuestos de estimación y topes |
| `extraccion/pdf_text.py` | Extracción y limpieza del texto del PDF |
| `extraccion/schema.py` | Esquema JSON pedido a Claude y su validación |
| `extraccion/prompt.py` | Instrucciones y armado de los mensajes de cada brazo |
| `extraccion/dates.py` | Normalización de fechas (para la referencia de Kaggle) |
| `extraccion/sample.py` | Arma la muestra, los textos limpios y las referencias de Kaggle |
| `extraccion/run.py` | Corre la extracción (simulación por defecto) |
| `extraccion/evaluate.py` | Métricas y hoja de revisión |

`salidas/`, `CVs/`, `CVs_Necodex/` y `.env` están en `.gitignore`: contienen datos de los CVs o la clave.
