# Resultados: las reglas (versiones 1, 2 y 3) contra los LLM

**Corte:** 24 de noviembre de 2026 · Todas las cifras salen de las respuestas ya guardadas en `salidas/`; para este documento no se llamó a ninguna API.

**Alcance: solo PDFs con texto.** Los escaneos y las fotos quedan fuera: las reglas no tienen OCR y les sacan 0. En Kaggle se usan los 40 PDFs con texto del banco de prueba (sin sus 20 escaneos y fotos), y de los CVs reales, los 19 con texto (sin los 3 escaneados).

**Rutas que se comparan:**

| Ruta | Brazo | Qué es |
|---|---|---|
| Reglas v1 | `reglas` | PLN tradicional, sin LLM: posición y estilo del texto, léxicos y gramática de fechas (`COMO_FUNCIONAN_LAS_REGLAS.md`) |
| Reglas v2 | `reglas_v2` | La v1 más 7 correcciones salidas del análisis de errores en Kaggle |
| Reglas v3 | `reglas_v3` | La v2 más 16 reglas salidas de la estructura de 11 CVs reales |
| LLM local | `local` | Qwen3.5-9B en la GPU de la PC (llama.cpp); nada sale de la PC |
| API | `v33` | Claude Haiku 5.5 con el prompt v3.3 |

**Este documento compara solo la experiencia laboral.** Las reglas para el resto del CV (datos personales, contactos, resumen, educación, idiomas, habilidades, certificaciones y proyectos), con su comparación contra los LLM, están en `REGLAS_CV_COMPLETO.md`.

## Resumen

![Reglas por versión contra los LLM, por formato](docs/graficas/reglas_vs_llm_formatos.png)

| | Reglas v1 | Reglas v2 | Reglas v3 | LLM local | API |
|---|---|---|---|---|---|
| Kaggle, 40 PDFs del banco | 80.0 % | 85.3 % | 85.8 % | 93.7 % | **97.4 %** |
| Kaggle, 1,237 CVs de prueba (solo se midieron las reglas) | 81.1 % | 85.1 % | **85.5 %** | — | — |
| 19 CVs reales con texto | 4.3 % | 3.9 % | 34.1 % | 69.6 % | **90.5 %** |
| 8 CVs reales de control (no vistos al escribir la v3) | 6.7 % | 6.5 % | 18.8 % | **92.2 %** | 90.6 % |
| Segundos por archivo (mediana) | **0.3** | **0.4** | **0.4** | 76 | 26 |
| Costo por CV | **$0** | **$0** | **$0** | **$0** (GPU local) | $0.006–0.008 (la mitad por lote) |
| ¿Los datos salen de la PC? | No | No | No | No | Sí (requiere autorización) |

- **Kaggle:** puestos completamente correctos contra el HTML (exactitud real).
- **CVs reales:** experiencias completamente correctas, contadas sobre los puestos emparejados con la clave de Claude Opus 5.5. Es acuerdo con la clave, no exactitud.

**Conclusiones:**
- **En la plantilla uniforme de Kaggle, las reglas quedan a 8–12 puntos de los LLM.** La versión 3 llega a 85.8 %, contra 93.7 % del LLM local y 97.4 % de la API. En los 1,237 CVs de prueba de Kaggle, que nadie vio al escribir las reglas, se sostienen (85.5 %).
- **En CVs reales, las reglas no alcanzan a los LLM.** En los 8 CVs con texto que no se vieron al escribir la versión 3, las reglas dejan completamente correcto el 18.8 % de los puestos, contra 92.2 % del LLM local y 90.6 % de la API. Además, las reglas solo encuentran el 59 % de los puestos, contra 94–98 % de los LLM. Cada CV real trae su propio diseño, y una regla escrita para un diseño no sirve para otro.
- **Cada versión de las reglas mejoró donde se diseñó:**
  - la v2 (análisis de errores en Kaggle) subió Kaggle de 81.1 % a 85.1 % y no cambió los CVs reales;
  - la v3 (CVs reales) los triplicó en los no vistos (de 6.5 % a 18.8 %) y no empeoró Kaggle.
- **Las reglas son de 65 a 250 veces más rápidas, gratuitas y locales.** Su lugar natural es una cascada: resolver lo mecánico (secciones, fechas) y pasar al LLM lo demás.

## Qué cambia entre versiones, de un vistazo

### Qué reglas tiene cada versión

✓ = la versión tiene la regla. Cada versión conserva las reglas de la anterior.

| Paso | Regla | v1 | v2 | v3 |
|---|---|:-:|:-:|:-:|
| **Leer la página** | Separar dos columnas por el canal vacío entre ellas | ✓ | ✓ | ✓ |
| | Usar las mismas columnas en todas las páginas | | | ✓ |
| | Una barra lateral angosta no cierra las secciones del cuerpo | | | ✓ |
| | Las viñetas de Word (símbolo de uso privado) son viñetas | | | ✓ |
| **Secciones** | Léxico bilingüe de encabezados, también con erratas | ✓ | ✓ | ✓ |
| | Buscar puestos solo dentro de "Experiencia" | ✓ | ✓ | ✓ |
| | Un encabezado no termina en punto ("…project.") | | ✓ | ✓ |
| | "Teaching Experience" o "Experiencia docente" es experiencia | | ✓ | ✓ |
| | "Accomplishments:" dentro de un puesto es subtítulo, no sección | | ✓ | ✓ |
| **Fechas (el ancla de cada puesto)** | Una línea con fechas es un puesto | ✓ | ✓ | ✓ |
| | Un rango en varias líneas ("October 2011" / "to" / "August 2015") se une | | ✓ | ✓ |
| | Un año dentro de una oración ("in 2018 and 2019") no es puesto | | ✓ | ✓ |
| | Una línea larga con fechas y lugar al inicio también es puesto | | ✓ | ✓ |
| | "05/19 – 03/21", "21 de diciembre de 2015" y "(2019 – 2021)" | | | ✓ |
| | Un rango partido en dos filas de una tabla se une | | | ✓ |
| **Dónde están cargo y empresa** | El cargo puede ir en la línea de arriba de las fechas | ✓ | ✓ | ✓ |
| | Una línea con sangría ya es descripción | ✓ | ✓ | ✓ |
| | Cargo y empresa pueden ir en dos líneas arriba de las fechas | | | ✓ |
| | En un CV, el cargo va en el mismo lugar en todos los puestos | | | ✓ |
| | Un párrafo que sigue en minúscula ya es descripción | | | ✓ |
| **Cuál es cargo y cuál empresa** | Léxico de cargos y pistas de empresa ("S.A.", "Inc.", "Grupo") | ✓ | ✓ | ✓ |
| | "Empresa \| Ciudad, Estado Cargo" se separa en tres | | ✓ | ✓ |
| | Más palabras de cargo: aprendidas de Kaggle y oficios en español | | | ✓ |
| | "EMPRESA - Software Engineer": el lado con palabra de cargo es el cargo | | | ✓ |
| **Lugar** | "Empresa - Ciudad" y "Empresa \| Ciudad" | ✓ | ✓ | ✓ |
| | "Empresa-Ciudad, Estado" (guion sin espacios) y "Empresa, Ciudad" | | | ✓ |
| | Una palabra alineada a la derecha ("Remote") es el lugar, no parte del cargo | | | ✓ |
| **Cuántas** | Reglas que se pueden encender o apagar | 10 | 17 | 33 |

### El mismo caso en cada versión

Ejemplos inventados (los de la v2, con el formato de Kaggle). El resultado de cada versión sale de correr el código; ✗ es un error y ✓ un acierto.

| Caso | v1 | v2 | v3 |
|---|---|---|---|
| Un párrafo termina con la palabra "project." sola en su renglón; después viene otro puesto | ✗ Encuentra 1 de 2 puestos: "project." abre una sección de proyectos | ✓ 2 de 2 | ✓ 2 de 2 |
| En la descripción: "Increased sales in 2018 and 2019" | ✗ 3 puestos, uno falso con cargo "Increased sales in" | ✓ 2 puestos | ✓ 2 puestos |
| Fechas en tres líneas: "October 2011" / "to" / "August 2015" | ✗ 2 puestos rotos, uno con cargo "to" | ✓ 1 puesto: "Risk Specialist", 2011-10 a 2015-08 | ✓ igual |
| "Company Name \| City , State RV Technician" | ✗ Cargo "Company Name" | ✓ Cargo "RV Technician", empresa "Company Name" | ✓ igual |
| "Aceros del Norte, Hermosillo  Ene 2018 – Feb 2021" y abajo "Control de calidad"; los otros puestos del CV llevan el cargo abajo | ✗ Cargo "Aceros del Norte, Hermosillo" | ✗ igual | ✓ Cargo "Control de calidad", empresa "Aceros del Norte", lugar "Hermosillo" |
| "Constructora Sol, Hermosillo" | ✗ Empresa "Constructora Sol, Hermosillo", sin lugar | ✗ igual | ✓ Empresa "Constructora Sol", lugar "Hermosillo" |
| "Data Analyst" / "TIENDA SOL" / "05/2019 - 03/2021 Remote in Mexico" | ✗ Cargo "TIENDA SOL", empresa "Remote in Mexico" | ✗ igual | ✓ Cargo "Data Analyst", empresa "TIENDA SOL" |
| Tabla: "2019-05 -  Supervisor de obra" / "2021-03  Constructora Sol, Hermosillo" | ✗ 4 puestos con fechas sueltas y sin empresa | ✗ igual | ✓ 2 puestos con su rango, empresa y lugar |
| "2019 - 2021 Diseñadora de interiores" y abajo un párrafo de tres renglones cortos | ✗ Descripción: solo el último renglón | ✗ igual | ✓ El párrafo completo |

En resumen:
- **la v2** arregla errores de la plantilla de Kaggle: encabezados falsos, años sueltos, rangos partidos y la línea "Empresa | Lugar Cargo";
- **la v3** agrega diseños de CVs reales: cargo arriba o abajo de las fechas, la misma plantilla en todo el CV, tablas, barras laterales y lugares después de una coma o un guion.

El funcionamiento de cada regla está en `COMO_FUNCIONAN_LAS_REGLAS.md`, y sus números (qué gana y qué pierde cada una) en `EXPERIMENTO_REGLAS.md` §4 y §5.

## 1. Kaggle: el banco de prueba (40 PDFs con texto)

20 CVs de Kaggle en inglés, más 10 traducidos al español y 10 reacomodados a dos columnas, cada archivo con su referencia exacta.

**Puestos completamente correctos:**

| Formato (archivos, puestos) | Reglas v1 | Reglas v2 | Reglas v3 | LLM local | API |
|---|---|---|---|---|---|
| Original en inglés (20, 97) | 84.5 % | 89.7 % | 89.7 % | 95.9 % | 97.9 % |
| Español (10, 44) | 68.2 % | 79.5 % | 79.5 % | 90.9 % | 97.7 % |
| Dos columnas (10, 49) | 81.6 % | 81.6 % | 83.7 % | 91.8 % | 95.9 % |
| **Los 40 (190)** | **80.0 %** | **85.3 %** | **85.8 %** | **93.7 %** | **97.4 %** |

**Otras métricas, en los 40:**

| Métrica | Reglas v1 | Reglas v2 | Reglas v3 | LLM local | API |
|---|---|---|---|---|---|
| Puestos: precisión (de los extraídos, cuántos están en la referencia) | 93.5 % | 93.3 % | 93.3 % | 97.9 % | 98.9 % |
| Puestos: exhaustividad (de la referencia, cuántos se encontraron) | 91.6 % | 95.3 % | 95.3 % | 98.9 % | 98.9 % |
| Secciones con título: F1 | 95.7 % | 95.9 % | 95.9 % | 96.7 % | 97.3 % |
| Similitud de la descripción (promedio por CV) | 89.9 % | 92.0 % | 92.7 % | 98.0 % | 98.9 % |

- **Las secciones son casi un empate** (95.9 % contra 96.7 % y 97.3 %). Encontrar los encabezados es la parte más mecánica, y ahí las reglas bastan.
- **La diferencia está en armar cada puesto:** la descripción completa y el cargo exacto.
- **En español las reglas pierden más que los LLM:** 79.5 % contra 89.7 % en inglés, mientras la API se queda igual (97.7 % y 97.9 %).
- **La versión 3 solo cambió las dos columnas** (de 81.6 % a 83.7 %), por sus reglas de diseño de página. El resto del banco ya estaba resuelto por la v2.
- Un puesto vale 2 puntos en los formatos de 10 archivos: diferencias de menos de ~4 puntos entre rutas no son concluyentes ahí.

## 2. Kaggle completo: 2,484 CVs (solo las reglas)

Las reglas se midieron en todo el Resume Dataset, partido en desarrollo (1,223 CVs, donde se analizaron los errores) y prueba (1,237, que solo se mide). Los LLM no se corrieron en los 2,484: con la API serían unos $19 en vivo (la mitad por lote) y con el LLM local unas 52 horas de GPU. En los 20 originales del banco, que son de la misma plantilla, el LLM local logra 95.9 % y la API 97.9 %.

| Métrica | Reglas v1 | Reglas v2 | Reglas v3 |
|---|---|---|---|
| Desarrollo: completamente correctos | 80.6 % | 86.1 % | 86.4 % |
| **Prueba: completamente correctos** | **81.1 %** | **85.1 %** | **85.5 %** |
| Desarrollo: con cargo estricto | 70.2 % | 81.1 % | 82.1 % |
| **Prueba: con cargo estricto** | **69.7 %** | **79.3 %** | **80.5 %** |
| Prueba: puestos, precisión / exhaustividad | 91.2 / 91.7 % | 94.7 / 95.5 % | 94.9 / 95.7 % |
| Prueba: secciones con título, F1 | 96.7 % | 97.0 % | 97.0 % |
| Prueba: CVs con todos sus puestos correctos | 61.5 % | 66.2 % | 67.3 % |
| Prueba: CVs sin ningún puesto correcto | 8.7 % | 6.7 % | 6.7 % |

- **Cargo estricto:** el cargo completo, sin palabras de más. La prueba normal compara conjuntos de palabras y acepta, por ejemplo, "Company Name City , State Operations Manager" como "Operations Manager". Con la prueba estricta, la v1 baja 11.4 puntos en prueba; en la v2 la diferencia se reduce a 5.8, sobre todo por la regla "Empresa | Ciudad, Estado Cargo". Las cifras de los LLM usan la prueba normal.
- **La partición de prueba ya se usó dos veces** (v2 y v3). Una cuarta versión ya no tendría una cifra de prueba del todo independiente.

## 3. CVs reales de Necodex con texto (19)

![CVs reales con texto, por mitad](docs/graficas/reglas_reales_mitades_texto.png)

**Los 19 CVs** (acuerdo con la clave de Opus; los campos de cada puesto, sobre los puestos emparejados):

| Métrica | Reglas v1 | Reglas v2 | Reglas v3 | LLM local | API |
|---|---|---|---|---|---|
| Puestos encontrados | 59.0 % | 65.0 % | 72.6 % | 95.7 % | 99.1 % |
| Puestos: precisión | 82.1 % | 82.6 % | 88.5 % | 98.2 % | 96.7 % |
| Cargo correcto | 31.9 % | 35.5 % | 67.1 % | 92.0 % | 96.6 % |
| Empresa correcta | 23.2 % | 23.7 % | 44.7 % | 75.0 % | 97.4 % |
| Inicio correcto | 94.2 % | 94.7 % | 95.3 % | 100 % | 100 % |
| Líneas de la descripción recuperadas | 77.2 % | 74.5 % | 87.6 % | 94.1 % | 94.7 % |
| **Completamente correcta** | **4.3 %** | **3.9 %** | **34.1 %** | **69.6 %** | **90.5 %** |
| Cobertura del texto del PDF | 52.4 % | 56.8 % | 58.9 % | 94.9 % | 96.9 % |

La versión 3 se escribió viendo la estructura de 11 de estos CVs (la mitad de diseño), sin leer su texto. Por eso la cifra justa es la de los otros 8 (la mitad de control, sin sus 3 escaneos):

| Métrica | Mitad | Reglas v1 | Reglas v2 | Reglas v3 | LLM local | API |
|---|---|---|---|---|---|---|
| Puestos encontrados | Diseño (11 CVs) | 61.9 % | 71.4 % | 84.1 % | 96.8 % | 100 % |
| | **Control (8 CVs)** | 55.6 % | 57.4 % | **59.3 %** | 94.4 % | 98.1 % |
| Cargo correcto | Diseño | 25.6 % | 31.1 % | 75.5 % | 88.5 % | 95.2 % |
| | **Control** | 40.0 % | 41.9 % | **53.1 %** | 96.1 % | 98.1 % |
| Empresa correcta | Diseño | 30.8 % | 31.1 % | 54.7 % | 54.1 % | 95.2 % |
| | **Control** | 13.3 % | 12.9 % | **28.1 %** | 100 % | 100 % |
| Completamente correcta | Diseño | 2.6 % | 2.2 % | 43.4 % | 50.8 % | 90.5 % |
| | **Control** | 6.7 % | 6.5 % | **18.8 %** | 92.2 % | 90.6 % |

- **En la mitad de diseño, la v3 casi alcanza al LLM local** (43.4 % contra 50.8 %) y lo iguala en la empresa (54.7 % contra 54.1 %). Es lo que logran unas reglas escritas para esos diseños.
- **En la de control, la v3 triplica a la v2 pero queda a más de 70 puntos de los LLM.** Contando sobre los 54 puestos de la clave en esa mitad:
  - las reglas dejan 6 completamente correctos (la v2, 2);
  - no encuentran 22: 9 porque no reconocen el encabezado de su sección y 13 por otras causas;
  - en 15 se equivocan en el cargo y en 9 en la empresa.
- **Las fechas son lo que mejor resuelven las reglas:** el inicio sale bien en 94–96 % de los puestos que encuentran.
- **Con 8 CVs, el orden entre los dos LLM no es concluyente.** El LLM local queda arriba en control (92.2 % contra 90.6 %) y abajo en diseño (50.8 % contra 90.5 %): unos pocos CVs difíciles mueven mucho la cifra.
- **Con los 3 escaneos incluidos** (`AVANCES.md` y `EXPERIMENTO_REGLAS.md` §5), la mitad de control queda en 18.8 % para la v3, 85.0 % para el LLM local y 91.9 % para la API.

## 4. Tiempo y costo

| | Reglas (v1–v3) | LLM local | API |
|---|---|---|---|
| Segundos por archivo (mediana) | 0.3–0.4 | 76 | 26 |
| Costo por CV | $0 | $0 (la GPU de la PC) | $0.006 en CVs reales, $0.008 en el banco; la mitad por lote |
| Los 4,236 PDFs del acervo | ~30 min en un proceso | ~75–100 h de GPU | ~$13 por lote (~$26 en vivo) |
| Dónde corre | CPU, en la PC | GPU de la PC (RTX 5060 Ti, 16 GB) | Servidores de Anthropic |

Las reglas tardan casi todo su tiempo en leer el PDF con pdfplumber; aplicar las reglas a los 2,484 CVs de Kaggle ya leídos toma unos 24 segundos.

## 5. Qué ganó cada versión de las reglas

| Versión | Kaggle prueba (1,237 CVs) | Banco (40 PDFs) | CVs reales de control (8) |
|---|---|---|---|
| v1 | 81.1 % | 80.0 % | 6.7 % |
| v2 | 85.1 % (**+4.0**) | 85.3 % (**+5.3**) | 6.5 % (−0.2) |
| v3 | 85.5 % (+0.4) | 85.8 % (+0.5) | 18.8 % (**+12.3**) |

Cada versión mejoró los datos con que se diseñó y casi no movió los otros: la v2 se hizo con errores de Kaggle y la v3 con diseños de CVs reales.

## 6. Salvedades

- **La clave de los CVs reales no está revisada a mano.** Las cifras de los CVs reales son acuerdo con Claude Opus 5.5, no exactitud.
- **Los LLM también se ajustaron con estos mismos CVs reales.** Las reglas de los prompts v3.1–v3.3 se escribieron viendo errores en los 22, así que para la API ninguna mitad es del todo "no vista". La mitad de control solo es justa para la v3 de las reglas.
- **La mitad de control ya se usó una vez** (con la v3) y la partición de prueba de Kaggle dos veces (v2 y v3). Medir otra versión sin sesgo pide CVs nuevos.
- **Muestras chicas:** 8 CVs reales de control (54 puestos) y 10 archivos por formato en el banco, donde un puesto vale ~2 puntos.
- **La prueba del cargo acepta palabras de más** en todas las rutas. Solo para las reglas en Kaggle se reporta también el cargo estricto.
- **Kaggle es una sola plantilla** (LiveCareer), y su variante en español se tradujo con Haiku, así que esa referencia tampoco es del todo independiente de Claude.
- **Sin escaneos ni fotos.** En el acervo real sí los hay (3 de los 22 CVs de la muestra). Para ellos, las reglas necesitarían OCR; los LLM los leen desde la imagen.

## Cómo reproducir

Todo se calcula desde las respuestas guardadas, sin llamar a ninguna API:

```bash
uv run python -m extraccion.kaggle_report --brazos pdf v31 v31_alto v32 v32_alto v33 v33_alto local reglas reglas_v2 reglas_v3 --pareadas v33 reglas
uv run python -m extraccion.reglas_kaggle --version reglas_v3          # Kaggle completo (también reglas y reglas_v2)
uv run python -m extraccion.reglas_reales --comparar --solo-texto      # CVs reales con texto: reglas contra LLM, por mitad
uv run python -m extraccion.graficas                                   # figuras
```

Salidas:
- banco: `salidas/evaluacion/kaggle_prueba/`;
- Kaggle completo: `salidas/evaluacion/reglas_kaggle/`;
- CVs reales: `salidas/evaluacion/reglas_reales/comparacion_texto.md`.
