# Parámetros y estadísticas del proceso

**Fecha:** 27 de octubre de 2026 · Valores tomados de `extraccion/config.py`, del código y de las respuestas guardadas en `salidas/respuestas/`.

---

## 1. Datos

| Conjunto | Tamaño | Detalle |
|---|---|---|
| CVs de Necodex | 22 PDFs (`nec_01`–`nec_22`) | Triage: 18 PDF digitales, 3 imágenes (`nec_01`, `nec_09`, `nec_21`) y 1 portafolio (`nec_16`) |
| Kaggle (Resume Dataset) | 20 CVs base, 60 archivos | 20 originales en inglés, 10 en español, 10 escaneos, 10 de dos columnas y 10 fotos de celular |
| Claves de respuestas | 3 (Opus 5.5) | `referencia` (prompt v3.2, la vigente), `referencia_v31` y `referencia_v3` |
| Clave de Kaggle | El HTML de LiveCareer | Secciones con título y puestos (puesto, fechas y descripción) |

## 2. Triage (`extraccion/triage.py`)

| Parámetro | Valor | Uso |
|---|---|---|
| Ruta "imagenes" | Productor ocrmypdf/Tesseract, o menos de 100 caracteres por página | Escaneos y fotos: se envían solo imágenes |
| Máximo de páginas como imagen | 20 | |
| Ruta "portafolio" | 6 o más páginas y al menos 75 % sin años | Solo se envían las páginas con fechas |
| Imágenes para Claude | JPEG, lado largo de 2000 px, calidad 85 | |
| Imágenes para el modelo local | JPEG, lado largo de 1600 px, calidad 85 | |

## 3. Ruta de API (producción: brazo `v33`)

### Modelo y llamada

| Parámetro | Valor |
|---|---|
| Modelo | `claude-haiku-5-5` |
| Esfuerzo (`output_config.effort`) | `low` (los brazos `_alto` usan `high`) |
| Razonamiento | Adaptativo, el predeterminado de Haiku 5.5; el esfuerzo lo controla |
| Temperatura | Fija en Haiku 5.5 (no se puede cambiar) |
| `max_tokens` | 64,000, con streaming |
| Salida | Estructurada (`output_config.format`, `json_schema`) |
| Llamadas por CV | 2 ("trayectoria" con 6 campos y "perfil" con 13): el esquema completo excede el tamaño de gramática de la API |
| Entrada | PDF en base64 (Claude recibe texto e imagen de cada página), imágenes para escaneos, y PDF parcial para portafolios |
| Reintentos | 5 (`max_retries` del cliente) |
| Concurrencia en vivo | 4–6 |
| Batch API | 50 % del precio; cada CV va en dos solicitudes (`<cv_id>__0` y `<cv_id>__1`) |
| Precio (Haiku 5.5) | $0.10 / $0.50 por millón de tokens de entrada / salida (hasta 100K de prompt) y $0.50 / $2.50 por encima |

### Prompt y esquema

| Pieza | Tamaño | Contenido |
|---|---|---|
| System prompt v3.3 | 18,707 caracteres | Contexto, lectura del diseño, reglas por sección, un ejemplo ficticio y una lista de revisión, en etiquetas XML |
| Esquema completo | 6,424 caracteres (partes de 3,013 y 3,490) | 19 campos de primer nivel; 14 tipos de sección, 11 tipos de contacto y 13 categorías de habilidad |
| Instrucción por parte | En el mensaje del usuario | El system prompt es idéntico en las dos llamadas |

### Estadísticas medidas (por CV)

| Brazo | CVs | Tokens de entrada (rango) | Tokens de salida (rango) | Segundos (mediana) | Costo en vivo (USD) |
|---|---|---|---|---|---|
| `v2` (Necodex) | 22 | 6,783 (4,030–13,039) | 2,564 (926–7,812) | 9.6 (7.5) | 0.0020 |
| `v33` (Necodex) | 22 | 30,356 (24,850–42,868) | 6,177 (1,999–17,044) | 22.1 (15.9) | 0.0061 |
| `v33_rep2` (Necodex) | 22 | 30,356 | 5,709 (1,961–14,078) | 20.5 (19.5) | 0.0059 |
| `v33_alto` (Necodex) | 22 | 30,356 | 12,441 (5,099–29,336) | 45.5 (38.3) | 0.0093 |
| `v33` (Kaggle) | 60 | 33,994 (25,706–49,754) | 8,173 (3,050–14,136) | 28.7 (28.9) | 0.0075 |
| `v33_alto` (Kaggle) | 60 | 33,994 | 17,033 (10,145–27,947) | 61.7 (59.9) | 0.0119 |

- Los tokens de salida incluyen el razonamiento interno. El JSON visible ronda los 2,000–3,000 tokens.
- **Para los 4,236 CVs con PDF de Necodex:** unos $26 en vivo o unos $13 por lote con `v33`.

## 4. Claves de respuestas (Claude Opus 5.5)

| Parámetro | Valor |
|---|---|
| Modelo y esfuerzo | `claude-opus-5-5`, `high` |
| Prompt y esquema | Los mismos que la ruta de API, en dos partes (la clave vigente usa la v3.2) |
| Tokens por CV | 29,728 de entrada y 5,644 de salida |
| Tiempo y costo por CV | 43.4 s y $0.23 ($4 / $20 por millón de tokens) |
| Costo de las tres claves | $14.65 |
| Revisión humana | Pendiente: ninguna clave se ha revisado a mano |

## 5. Ruta local (brazos `local` y `local_pensar`)

### Modelo y servidor

| Parámetro | Valor |
|---|---|
| Modelo | Qwen3.5-9B (~9 mil millones de parámetros, Apache-2.0), multimodal (con codificador de visión) |
| Archivo | `Qwen3.5-9B-Q6_K.gguf` (7.46 GB, cuantización de 6 bits) de unsloth, más `mmproj-F16.gguf` (918 MB), con SHA-256 verificado |
| Contexto nativo y usado | 262,144 nativo; 32,768 usado |
| Servidor | llama.cpp b11912 con CUDA 13.4: `-ngl 99` (todas las capas en la GPU), `-fa on` (flash attention), `-np 1` (un slot), `--reasoning-format deepseek` |
| GPU | RTX 5060 Ti de 16 GB; el servidor usa ~8.7 GB |
| Llamadas por CV | 1, con el esquema completo y salida restringida por gramática (sin el límite de la API) |
| Prompt | v3.3 + esquema JSON compacto: 24,667 caracteres |
| Entrada | Imágenes de página (lado largo de 1600 px) + texto de la capa del PDF; escaneos solo imágenes |
| `max_tokens` | 16,000 |

### Muestreo

| Modo | temperature | top_p | top_k | min_p | presence_penalty |
|---|---|---|---|---|---|
| Sin razonamiento (`local`) | 0.3 | 0.9 | 20 | 0 | 0 |
| Con razonamiento (`local_pensar`) | 0.6 | 0.95 | 20 | 0 | 0 |

Qwen recomienda presence_penalty 1.5; se quitó porque castigar repeticiones estorba al copiar texto literal. La temperatura se bajó para extraer.

### Estadísticas medidas (por CV)

| Brazo | Archivos | Tokens de entrada (rango) | Tokens de salida (rango) | Segundos (mediana) | Velocidad (tokens/s, entrada / salida) | Fallas |
|---|---|---|---|---|---|---|
| `local` (Necodex) | 22 | 11,168 (8,037–16,301) | 2,969 (1,495–5,509) | 63.4 (58.5) | 1,098 / 50.7 | 0 |
| `local` (Kaggle) | 60 | 11,334 (8,137–16,244) | 3,871 (1,913–7,998) | 87.9 (80.5) | 1,135 / 48.7 | 0 |
| `local_pensar` (Necodex) | 12 (8 completos) | 9,932 | 9,331 (4,810–14,514) | 181.7 (168.8) | 1,180 / 52.4 | 4 (se acabaron los 16,000 tokens) |

- **Para los 4,236 CVs:** ~75–100 h de GPU sin razonamiento, $0 de API y ~20–25 kWh de luz (estimado con ~250 W del equipo).

## 6. Limpieza en código (`clean_extraction`, igual para todos los brazos)

| Regla | Parámetros |
|---|---|
| Complementos del puesto | Un paréntesis final de 3 o más caracteres; lo que sigue a un guion con espacios (`-`, `–`, `—`) |
| Complementos de la empresa | Un paréntesis final de 3 o más caracteres; "al servicio de…" (sin importar mayúsculas), "via…" / "vía…" (en minúsculas) |
| Destino de lo quitado | La primera línea de la descripción, si no estaba ya |
| Fechas (`refine_dates`) | Leídas de `fechas_texto` con `parse_range`: rango, inicio con "actualidad" o abierto, solo fin, o fecha única. En un puesto, la fecha única es inicio y fin; en un estudio, solo fin. Solo completa o precisa; no toca textos con más de 2 fechas |
| Idiomas | El nombre en español (28 variantes en inglés o sin acento) |
| Habilidades | Sin repetir el nombre normalizado |
| Actual | Si es actual, el fin queda vacío |
| Avisos (sin corregir) | Inicio posterior al fin; experiencia sin puesto ni empresa |

## 7. Evaluación (`extraccion/score.py`, `extraccion/kaggle_report.py`)

| Qué | Cómo y con qué umbral |
|---|---|
| Normalización de texto | Minúsculas, sin acentos ni signos (`normalize_for_match`) |
| Emparejar experiencias | Emparejamiento voraz por `job_similarity`: 0.6 × token_set del puesto (+ empresa), 0.2 × fecha de inicio (100 si es igual, 50 si coincide el año) y 0.2 × token_set de los primeros 400 caracteres de la descripción. Umbral: 50 |
| Puesto, empresa y ubicación correctos | `fuzz.ratio` ≥ 90 (no acepta subcadenas) |
| Fechas y actual | Iguales exactamente |
| Experiencia completamente correcta | Puesto, empresa, inicio, fin y actual correctos, y descripción con similitud ≥ 0.9 |
| Líneas de descripción recuperadas / correctas | Líneas de 15 o más caracteres; `partial_ratio` ≥ 90 |
| Secciones | Encabezados emparejados con ratio ≥ 85 |
| Educación | Emparejada por institución + título con token_set ≥ 70 |
| Idiomas | Mismo nombre normalizado |
| Habilidades | ratio ≥ 90 |
| Otras listas | token_set ≥ 80 por su nombre o texto |
| Contactos | ratio ≥ 90 del valor sin espacios ni signos |
| Cobertura | Una línea del PDF (8 o más caracteres) cuenta como cubierta si `partial_ratio` ≥ 90 contra toda la extracción, o si el 75 % de sus palabras (de 3 o más letras) aparecen en ella. Solo en PDFs digitales |
| Fugas | Regex de CURP, RFC y NSS en toda la salida |
| Kaggle: puesto correcto | token_set ≥ 90 |
| Kaggle: cargos separados | Puestos de más con las mismas fechas, cuyo título es parte del cargo combinado de la referencia |
| Ruido entre corridas idénticas | 1.6 (v33), 2.5 (v32) y 4.1 (v31) puntos de experiencia completamente correcta |

## 8. Variantes de prueba de Kaggle (`extraccion/kaggle_variants.py`)

| Variante | Parámetros |
|---|---|
| Español | HTML traducido con Claude Haiku 5.5 (esfuerzo `low`), con validación de estructura (mismas secciones, puestos y fechas) y hasta 2 intentos. Convertido a PDF con Edge sin interfaz, en A4 con márgenes de 1.6 cm, Times New Roman 10.5 pt |
| Escaneo | 150 ppp, gris, giro aleatorio de ±1.2°, desenfoque de 0.5, ruido (sigma 40) mezclado al 6 % y JPEG de calidad 55 |
| Dos columnas | Barra lateral del 31 % con habilidades, educación, idiomas y certificaciones; Arial 9.5 pt |
| Foto de celular | 120 ppp, esquinas desplazadas ±5 % (perspectiva), luz en gradiente de 150 a 255, tono cálido (255, 242, 222), desenfoque de 0.8, ruido (sigma 50) al 5 % y JPEG de calidad 50 |
| Semillas | La muestra usa la semilla 42; cada imagen usa como semilla el ID del CV |

## 9. Emparejamiento de empresas (`extraccion/companies.py`)

| Parámetro | Valor |
|---|---|
| Similitud | `WRatio` de rapidfuzz contra el nombre y las variantes de `CatalogCompany` (1,298 empresas) |
| Coincidencia automática | ≥ 95, con longitudes comparables (proporción ≥ 0.6) y solo 1 candidato fuerte. Las siglas de 4 letras o menos nunca son automáticas |
| Empresa nueva | < 70 |
| Entre 70 y 95 | Desempate con Claude Haiku entre los 5 candidatos más parecidos (misma / nueva / ambigua) |

## 10. Resultados principales (para tenerlos a la mano)

| Métrica | v2 (Haiku) | v33 (Haiku, producción) | local (Qwen3.5-9B) |
|---|---|---|---|
| Necodex: experiencias completamente correctas (clave v3.2) | 83.9 % | 91.2 / 89.6 % | 67.8 % |
| Necodex: ídem (clave v3) | 90.4 % | 87.3 / 82.5 % | 71.3 % |
| Necodex: cobertura del texto | 66.2 % | 96.9 / 95.7 % | 94.9 % |
| Kaggle: puestos completamente correctos (60 archivos) | — | 97.6 % | 92.4 % |
| Segundos por CV | 9.6 | 22–29 | 63–88 |
| Costo por CV | $0.0020 | $0.0061–0.0075 en vivo (la mitad por lote) | $0 de API |

Los detalles están en `EXPERIMENTO_V3.md`, `EXPERIMENTO_LOCAL.md` y `REVISION_RESULTADOS.md`.
