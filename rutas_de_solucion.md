# Rutas de solución: extracción y estructuración de CVs en PDF

**Proyecto:** ExtraccionCVs (proyecto de clase, insumo del trabajo terminal) · **Fecha:** 19 de octubre de 2026

**Cómo se armó este documento.** Se hizo una investigación con varios agentes:

- 8 investigadores con búsqueda web, dos ángulos por ruta.
- 8 verificadores que intentaron refutar precios, licencias, tamaños de modelos y cuentas.
- Un agente por ruta que redactó el plan aplicando esas correcciones.

Cinco agentes no corrieron porque se agotó el límite de uso de la sesión: la verificación de los dos ángulos tradicionales, el plan de la ruta tradicional, la comparación entre rutas y la revisión final. Por eso la ruta 3, la comparación y el plan de experimentación se redactaron a partir de la investigación disponible, **sin verificación cruzada**.

Ningún agente abrió los CVs reales. Trabajaron con el perfil anonimizado de la muestra de 22 CVs, con los PDFs públicos de Kaggle y con CVs sintéticos.

**Supuestos estándar para comparar rutas:**

- 4,236 CVs y 8,900 páginas (2.1 por CV).
- **Modo texto:** 2,500 tokens de entrada por CV (1,000 del CV y 1,500 de instrucciones y esquema) y 1,200 de salida. En total son 10.6M de entrada y 5.1M de salida.
- **Modo PDF/imagen:** ~4,000 tokens por página en Claude, unos 42M de entrada en total.
- **Precios de Claude** (documentación de Anthropic, octubre de 2026), por millón de tokens de entrada / salida: Haiku 5.5 $0.10 / $0.50, Sonnet 5.5 $2 / $10 y Opus 5.5 $4 / $20. La Batch API cuesta la mitad.

---

## Resumen

- **El costo ya no decide.** Con Claude Haiku 5.5 y la Batch API, todo el corpus cuesta ~$1.80 en modo texto y ~$3.40 en modo PDF. Deciden la privacidad (qué datos salen de la PC y con qué autorización), la calidad en los CVs difíciles (dos columnas, escaneos) y el valor para la clase y la tesis.
- **El paso común a todas las rutas es un front-end local.** Clasifica cada PDF, extrae el texto con posición y estilo, lo limpia, separa columnas y numera las líneas. Toma minutos, cuesta $0 y ahí se resuelven la mayoría de los problemas observados en la muestra.
- **Ruta 1, LLMs locales.** Es viable en la RTX 5060 Ti con Qwen3.5-9B (Apache-2.0) en llama-server, y ningún CV sale de la PC. A cambio, el corpus tarda 1–2 noches de GPU y el modelo rinde unos puntos menos que un modelo frontera.
- **Ruta 2, APIs.** Claude Haiku 5.5 es la opción más simple y barata, y la única que Necodex ya autorizó. Los parsers comerciales ($200–424) y las plataformas de Document AI ($70–670) cuestan decenas o cientos de veces más, y habría que autorizar a otro proveedor.
- **Ruta 3, técnicas tradicionales.** Es muy rápida (<0.5 s por CV en CPU), determinista y explicable. La evidencia muestra menor exactitud en puesto, empresa y descripciones, y exige más trabajo de reglas.
- **Ruta 4, otras técnicas.** No ahorran dinero, pero aportan tres cosas:
  - evaluar sin etiquetar a mano, alineando con la base de Necodex;
  - dar una confianza a cada CV, con una cascada por acuerdo entre extractores;
  - copiar las descripciones literalmente, con punteros a líneas.

---

## Comparación de rutas

| | Ruta 1: LLM local | Ruta 2: API (Claude) | Ruta 3: Tradicional | Ruta 4: Otras (cascada + evaluación) |
|---|---|---|---|---|
| Costo para 4,236 CVs | $0 en API (~$1 de luz) | $1.80–3.40 (Haiku, Batch); ~$13 con Sonnet como referencia | $0 | ~$23–44 (dos vistas + Sonnet + juez) |
| Tiempo total | 1–2 noches de GPU (11–29 h) + ~2 h de parsing | 1–3 h de reloj (Batch) | Minutos; 3–5 h si se usa GLiNER2 en CPU | 1–3 días de reloj (3 rondas de Batch) |
| Esfuerzo de implementación | Bajo–medio (2–4 días) | Bajo (2–4 días) | Medio (1–2 semanas de reglas y ajustes) | Medio (1–2 semanas) |
| Calidad en CVs de una columna | Alta (ref.: Qwen3-14B, F1 0.912) | Muy alta (ref.: Claude-4, 0.90–0.96 según el pipeline) | Buena en secciones y fechas; débil en puesto, empresa y descripciones | Muy alta, con confianza por CV |
| Dos columnas | Depende del front-end | Alta, con respaldo en modo PDF | Depende del divisor de columnas | Alta (vista PDF + escalamiento) |
| Escaneos / fotos | Media (re-OCR local) | Alta en modo PDF | Baja (sin negritas; errores de OCR) | Alta (Sonnet PDF o revisión manual) |
| Datos fuera de la PC | No | Sí, a Anthropic (retención ≤ 30 días) | No | Sí, a Anthropic |
| Reproducibilidad | Alta (pesos fijos, temperatura 0) | Media (Haiku 5.5 tiene la temperatura fija; hay que medir la varianza) | Total (determinista) | Media |
| Ajuste a un proyecto de clase simple | Bueno | Muy bueno | Bueno como línea base; costoso como ruta principal | Tomar solo algunas piezas |

Las cifras de calidad vienen de Zhu et al. (2025), sobre CVs reales en inglés y chino. No existe un benchmark de extracción de CVs en español, así que hay que medirla.

---

## Plan recomendado y experimento para decidir

Para un proyecto de clase simple, se propone un experimento pequeño con un front-end común y cuatro brazos.

1. **Front-end común (local, $0).** Es la parte de ingeniería de documentos y PLN de la clase, y la reutilizan todos los brazos:
   - triage por metadatos y capa de texto;
   - extracción con posición y estilo;
   - limpieza de PUA, caracteres de ancho cero, `(cid)`, texto espejado y palabras partidas;
   - divisor de columnas por canal vertical;
   - líneas numeradas.
2. **Brazos del experimento.** Se corren sobre los 22 CVs, unos 200 CVs de Kaggle y los 458 perfiles con registros en la base.
   - **A. Tradicional ($0):** léxico bilingüe + rapidfuzz + prototipos de embeddings para las secciones, una gramática de fechas, y patrones de línea + GLiNER2 para puesto y empresa.
   - **B. LLM local ($0):** Qwen3.5-9B en llama-server, con esquema JSON y punteros a líneas.
   - **C. Claude Haiku 5.5 (~$2–4 para todo el corpus):** modo texto vía Batch, con respaldo en modo PDF para los CVs que marque el triage.
   - **D. Referencia opcional (~$7):** Claude Sonnet 5.5 en modo PDF sobre la muestra y los 458 perfiles.
3. **Métricas**, todas reportadas por idioma y por tipo de layout:
   - **Contra la base:** emparejar trabajos con el algoritmo húngaro y similitud difusa. Medir P/R/F1 por campo, fechas exactas y con ±1 mes, y similitud de las descripciones.
   - **Contra el HTML de Kaggle:** F1 de secciones, número de trabajos, puestos y fechas.
   - **Revisión manual de los 22:** orden de lectura, secciones y datos personales.
   - **Eficiencia:** segundos por CV, dólares por CV y % de JSON válido.
4. **Criterio de decisión.** Quedarse con el brazo más simple y barato que esté a pocos puntos de F1 del mejor. Si ninguno basta por sí solo, armar una cascada: el brazo barato primero, y Claude solo para los CVs con baja confianza o que fallen la validación.
5. **Presupuesto.** Menos de $15 de API para todos los brazos, más 1–2 noches de GPU para el brazo B.

**Qué dejar fuera:**

- Modelos de layout entrenados (LayoutLMv3, LayoutXLM, Donut): tienen licencias no comerciales y necesitan cientos de etiquetas.
- Destilación a un modelo pequeño: queda como extensión de tesis.
- Juez LLM y CVs sintéticos: solo si sobra tiempo.
- Parsers comerciales: a lo sumo, una prueba gratuita de Affinda como línea base, y solo con Kaggle.

**Diferencias entre las rutas que conviene conocer:**

- **PyMuPDF** es el extractor más rápido (6 ms por CV, medido) y el que mejor detecta el texto espejado, pero es AGPL. Sirve para la clase; si Necodex integra el código, hay que usar pypdfium2 o pdfplumber.
- **Columnas.** En un CV sintético con barra lateral, todos los extractores probados mezclaron las columnas, incluidos PyMuPDF, pdfplumber y pymupdf4llm. Lo resolvieron dos cosas: un divisor por canal vertical de ~40 líneas, o pdfminer con `LAParams(line_margin=1.5)`. Docling, que la ruta 1 propone para el orden de lectura, no entró en esa prueba.
- **Costo de la ruta 4.** Sus $23–44, frente a ~$13 de la ruta 2, se explican porque incluye dos vistas de cada CV, escalamiento a Sonnet y un juez Opus, no por precios distintos.

## Puntos por confirmar con Necodex

- **Autorización.** Confirmar que los créditos de Anthropic cubren enviar CVs sin anonimizar. Anthropic borra entradas y salidas en ≤ 30 días; la retención cero (ZDR) requiere un acuerdo aparte y no aplica a la Batch API.
- **Procesamiento local.** Confirmar si los CVs pueden procesarse en una PC personal, y con qué condiciones (cifrado del disco, borrado al terminar).
- **Licencias, si Necodex integra el código:**
  - PyMuPDF: AGPL.
  - MinerU: condiciones adicionales.
  - Marker y Chandra: umbrales de ingresos.
  - HunyuanOCR: excluye la UE, el Reino Unido y Corea del Sur, y prohíbe decisiones automatizadas de contratación.
- **Origen de los registros de la base.** Saber si se capturaron a mano o con otro extractor, porque eso define qué tan buena es la referencia.

---

## Ruta 1. LLMs locales

### 1. Qué es esta ruta

Todo corre en la PC del estudiante (RTX 5060 Ti 16 GB, Windows 11). Primero, un paso determinista convierte cada PDF en texto limpio, en orden de lectura y con las líneas numeradas. Después, un LLM de pesos abiertos servido en la misma PC devuelve un JSON restringido por un esquema. Por último, Python valida ese JSON y lo mapea a ProfileExperience, ProfileEducation y ProfileLanguage. Ningún CV sale de la máquina, así que no hace falta autorizar APIs externas. La ventaja es la privacidad, no el ahorro.

### 2. Proceso propuesto, paso a paso

1. **Instalación (½ a 1 día).**
   - Descargar el zip oficial de llama.cpp para Windows con CUDA 13.4 (más el zip `cudart`) y descomprimirlo fuera de AppData, por ejemplo en `C:\tools\llama.cpp`. Hay que fijar el número de build: b11741 es una pre-release.
   - Modelo **Qwen3.5-9B** en GGUF de unsloth: Q4_K_M (5.68 GB) para desarrollar y Q8_0 (9.53 GB) para la corrida final.
   - Servidor: `llama-server -m Qwen3.5-9B-Q8_0.gguf -ngl 99 -fa on -c 32768 --jinja`, con `--chat-template-kwargs` = `{"enable_thinking":false}`. El modo thinking viene activado por defecto, así que hay que apagarlo. `-np` es automático y el batching continuo ya está activo.
   - Python 3.14 se conecta por HTTP (`openai` o `httpx`). llama-cpp-python no sirve aquí: solo publica wheels CUDA para Python 3.10–3.12.
2. **Triage (CPU, minutos).** Con pdfplumber o pypdfium2, revisar cada página: número de caracteres, % de `(cid:`, PUA y U+FFFD, si el productor es ocrmypdf, si la página es solo imagen, si el texto está espejado y si el CV tiene más de 6 páginas. El resultado decide la ruta: digital, OCR o revisión manual (por ejemplo, el portafolio de 24 páginas).
3. **Orden de lectura.**
   - PDFs digitales: **Docling** (MIT; en PyPI ya declara Python 3.14) con el pipeline estándar y `do_ocr=False`. Su modelo de layout ordena las columnas sin tocar el texto. Exportar a Markdown.
   - Escaneos: usar primero la capa de texto que ya dejó ocrmypdf. Si esa capa es mala, volver a hacer OCR sobre la imagen con **GLM-OCR** (vía Ollama, MIT) u **OvisOCR2** (GGUF, Apache-2.0); los dos corren nativos en Windows. PaddleOCR-VL-1.6 queda solo para cuando ambos fallen, porque exige Docker/WSL2 con vLLM.
4. **Limpieza (Python).**
   - ftfy y normalización NFKC.
   - Borrar los caracteres PUA (U+E000–F8FF), los espacios de ancho cero (U+200B–200D, U+2060, U+FEFF), el guion suave U+00AD y los `(cid:N)`.
   - Borrar las letras sueltas que dejan los íconos antes de los encabezados.
   - Unir palabras partidas ("SUPERI NTENDENTE") solo si la palabra unida está en un diccionario es/en.
   - Quitar encabezados y pies de página repetidos.
   - Numerar las líneas (`017| …`).
5. **Extracción con el LLM.**
   - Prompt bilingüe corto con estas reglas: extraer solo lo que aparece en el CV; copiar puesto y empresa literalmente; dar la fecha cruda y luego `YYYY-MM` (si solo hay año, `YYYY-01` con una bandera de precisión); `actual=true` para "actualidad/presente/a la fecha/current"; nivel de idioma convertido a CEFR o `null`.
   - La **descripción no se copia: el modelo devuelve rangos de líneas** (punteros, Zhu et al. 2025).
   - Esquema Pydantic convertido a JSON Schema plano, por los límites de la gramática de llama.cpp: patrones anclados `^…$` y sin `$ref` anidados. Se envía en `response_format: json_schema`, con `max_tokens` ≈ 1,500.
   - Temperatura 0 para que sea reproducible. Esto se aparta de lo que recomienda Qwen (0.7, top_p 0.8, top_k 20, presence_penalty 1.5), así que conviene probar ambas y vigilar bucles de repetición.
6. **Post-proceso.**
   - Reconstruir `descripcion` literal a partir de los rangos de líneas.
   - Validar fechas con dateparser más regex: inicio ≤ fin, y si `actual` es verdadero entonces fin = null.
   - Comprobar con rapidfuzz que puesto y empresa aparecen en las líneas citadas; esto frena las alucinaciones.
   - Si falla la validación, un reintento enviando el mensaje de error.
   - Un JSON por CV, mapeado a las tres tablas.
7. **Verificación cruzada.** Pasar un modelo de otra familia (Gemma 4 12B, o gpt-oss-20b en Ollama) sobre 100–200 CVs al azar y sobre los que el paso 6 marcó como dudosos.

**Alternativa más simple para el paso 1:** usar Ollama en lugar de llama-server (el esquema va en el parámetro `format`). Con menos de 24 GB de VRAM su contexto por defecto es 4,096 tokens, así que hay que subirlo a 8,192 o más. Si no, un CV del percentil 90 (≈1,600 de CV + 1,500 de instrucciones + 1,200 de salida ≈ 4,300 tokens) se trunca sin avisar.

### 3. Opciones dentro de la ruta

| Opción | Qué resuelve | Costo (4,236 CVs) | Tiempo | Licencia / privacidad | Esfuerzo |
|---|---|---|---|---|---|
| Docling `do_ocr=False` + pdfplumber/pypdfium2 + limpieza | Orden de lectura, PUA, cid | $0 | ≈2 h en CPU (1.2 pág/s, medido por Docling en otra PC); ≈40–60 min en GPU (est.) | MIT / Apache / BSD. Evitar PyMuPDF (AGPL) | Baja |
| GLM-OCR (Ollama) u OvisOCR2 (GGUF) | Re-OCR de escaneos y fotos sin Docker | $0 | ≈18–67 min para 1,300–2,000 págs. (est.) | MIT / Apache-2.0. Español no documentado | Baja |
| PaddleOCR-VL-1.6 (Docker/WSL2 + vLLM) | El más robusto en fotos | $0 | 2–5 h para todas las páginas (est.) | Apache-2.0 | Media |
| **Qwen3.5-9B + llama-server + esquema + punteros** (recomendada) | Extracción a JSON | $0 en API | ≈11–17 h (est.) | Apache-2.0 | Baja |
| gpt-oss-20b (Ollama, `think=low`) | Segundo modelo; el más rápido medido en esta tarjeta (92 t/s) | $0 | ≈11–13 h con punteros; ≈19 h con salida completa | Apache-2.0. La combinación gramática + formato harmony sigue siendo frágil | Baja |
| Gemma 4 12B / Ministral 3 14B | Una segunda familia de modelos; Ministral declara español | $0 | 29–36 h con salida completa (est.) | Apache-2.0 | Baja |
| Qwen3-14B | Línea base con F1 publicado (0.912) | $0 | ≈36 h con salida completa (velocidad medida) | Apache-2.0 | Baja |
| NuExtract3 4B (GGUF oficial) / Qwen3.5-4B | Modelos pequeños: uno especializado en extracción, otro rápido | $0 | ≈ la mitad que un 9B (est.) | Apache-2.0. Que su modo plantilla funcione en llama.cpp está por confirmar | Baja–media |
| VLM de imagen a JSON (Qwen3.5-9B con visión) | Todo en un solo paso | $0 | 30–40 h (est.) | Apache-2.0 | Baja (solo como ablación) |
| Gemma 4 26B-A4B IQ4_XS / Qwen3.6-27B IQ3 | Desempatar cuando dos modelos no coinciden | $0 | ≈2.5 h para ~600 CVs (est.) | Apache-2.0 | Media |
| vLLM en WSL2 | Procesar en lotes grandes | $0 | Por medir | Apache-2.0. El issue de sm_120 se cerró en mayo de 2026; si ya funciona está por confirmar | Alta |

- **Opción extra sin código nuevo:** decodificación especulativa (`--spec-type` n-gram o MTP en llama-server; tag `qwen3.5:9b-mtp-q4_K_M` en Ollama). La ganancia en esta tarjeta está por medir.
- **Descartadas:**
  - MinerU: su licencia añade condiciones y la versión 2.5 obtuvo 61.35 en español en el benchmark MORE.
  - Marker/Chandra: los pesos solo son gratis por debajo de $5M / $2M de ingresos o financiación; Marker saca 60.10 en fotos.
  - HunyuanOCR: la licencia excluye UE, Reino Unido y Corea del Sur, y su política de uso prohíbe decisiones automatizadas de alto impacto, como contratar.
  - TeleOCR: es 1.º en OmniDocBench v1.6 (96.91), pero está etiquetado solo para chino e inglés.
- **Extensión opcional de tesis (esfuerzo alto):** destilar un Qwen3.5-0.8B/2B con etiquetas plata. Como referencia, Zhu et al. usaron 59.5k muestras sacadas de 15.5k CVs.

### 4. Cómo maneja los problemas observados

- **Dos columnas:** Docling ordena por layout, pero no hay resultados publicados para diseños Canva o con barra lateral; hay que medirlo en los 4 CVs de la muestra. Los punteros admiten varios rangos por empleo si el texto queda intercalado. Si falla, se vuelve a hacer OCR sobre la imagen.
- **Escaneos y OCR:** se usa la capa ocrmypdf más la limpieza. Los campos normalizados (fechas, CEFR) aguantan bien los errores, pero las descripciones copian las erratas tal cual. Si la calidad no alcanza, se pasa a GLM-OCR, OvisOCR2 o PaddleOCR-VL. En Real5 (escaneos y fotos reales), PaddleOCR-VL-1.6 obtiene 93.19 y GLM-OCR 90.32. El "~72 en fotos" del barrido preliminar no aplica a las versiones 1.5/1.6. Ojo: Real5 lo publicó el equipo de PaddleOCR.
- **Íconos, cid y espacios de ancho cero:** se eliminan con regex en la limpieza. Las páginas con más de ~5% de cid/PUA se mandan a OCR por imagen.
- **Encabezados variados:** el LLM identifica las secciones por su contenido, sin léxico fijo. Un léxico bilingüe difuso (rapidfuzz) se usa solo como pista y como control.
- **Fechas:** el LLM copia la cadena original y la normaliza; Python la vuelve a normalizar con dateparser (es/en) y regex para mm/yyyy, rangos de años y las variantes de "actualidad".
- **Bilingüe:** Qwen3.5 declara 201 idiomas y Ministral 3 incluye el español. El prompt va en español con sinónimos en inglés, y las métricas se reportan por idioma. No existe un benchmark de extracción de CVs en español, así que hay que medirlo.

### 5. Costo y tiempo para 4,236 CVs

Supuestos estándar: 2,500 tokens de entrada y 1,200 de salida por CV. Lo que domina el tiempo es la generación; el prefill toma ≈1 s por CV.

| Configuración | Generación | s/CV | Horas |
|---|---|---|---|
| Qwen3.5-9B, salida completa | 50–65 t/s (est.) | 1,200/65+1 ≈ 19.5 a 1,200/50+1 ≈ 25 | 23–29 h |
| Qwen3.5-9B, punteros (500–700 tokens de salida, est.) | igual | ≈9–15 | ≈11–17 h |
| gpt-oss-20b, salida completa + 250 tokens de razonamiento (supuesto) | 92.1 t/s (medido) | 1,450/92.1+0.7 ≈ 16.4 | ≈19 h |
| Qwen3-14B, salida completa | 41.1 t/s (medido) | 2,500/1,743 + 1,200/41.1 ≈ 30.6 | ≈36 h |

- **Parsing:** Docling ≈2 h en CPU (8,900 págs. / 1.2 pág/s). El re-OCR de 1,300–2,000 páginas suma ≈18–67 min (estimado a partir de velocidades medidas a 72 DPI).
- **Slots paralelos (`-np`):** podrían acortar la extracción; la ganancia está por confirmar.
- **API:** $0.
- **Electricidad:** con 0.3 kW y $0.15/kWh (supuestos; ajustar a la tarifa local), 11–29 h son 3.3–8.7 kWh, o sea ≈$0.5–1.3.
- **Referencia Claude Haiku 5.5** con los mismos tokens: 10.6M × $0.10 + 5.1M × $0.50 = $3.61 ($1.81 con Batch). Con punteros sería ≈$1.86 ($0.93), y en modo PDF $6.75 ($3.38). Ninguna cifra incluye tokens de thinking.
- **Total:** 1–2 noches de GPU, $0 en API y ≈$1 de luz.

### 6. Ventajas, desventajas y riesgos

**Ventajas:**
- Privacidad total, sin necesidad de autorización para APIs externas.
- Licencias permisivas (Apache-2.0 y MIT).
- Con los pesos fijados, la tesis es reproducible.
- El costo marginal es prácticamente cero.

**Desventajas:**
- No ahorra dinero frente a Haiku con Batch ($1.81).
- Probablemente rinde algo menos. En Zhu et al. (100 CVs reales en inglés/chino), Qwen3-14B obtuvo F1 0.912 y Qwen3-4B 0.869, contra 0.959 de Claude-4. Que Qwen3.5-9B supere a Qwen3-14B en extracción está por confirmar.
- Horas de GPU en vez de minutos, y más piezas que mantener.

**Riesgos:**
- Las velocidades de Qwen3.5, Gemma 4 y los parsers en esta tarjeta son estimaciones.
- Salida estructurada: el thinking de Qwen3.5 viene activo por defecto; la gramática de llama.cpp tiene límites; y gpt-oss con gramática sobre el formato harmony no está resuelto del todo (discusión #15341).
- La cuantización Q4 puede estropear copias exactas: comparar contra Q8_0.
- Si la numeración de líneas cambia entre el prompt y el post-proceso, los punteros quedan desfasados.
- Los benchmarks de parsers tienen conflicto de interés: Real5 es del equipo de PaddleOCR y MORE de Tencent.
- Gobernanza: los CVs no anonimizados quedan en una PC personal. Hay que acordar con Necodex el cifrado y el borrado.

### 7. Experimento mínimo

1. **Los 22 CVs de la muestra:**
   - pdfplumber crudo contra Docling en los 4 CVs de dos columnas y los 5 con tablas de layout: ¿siguen apareciendo encabezados fusionados?
   - Capa ocrmypdf contra GLM-OCR/OvisOCR2 en los 3 escaneos: errores en fechas y nombres.
   - Qwen3.5-9B en Q4 contra Q8, con punteros contra salida completa, y temperatura 0 contra la recomendada por Qwen.
   - gpt-oss-20b, Gemma 4 12B, Qwen3-14B y NuExtract3 como comparación. En un benchmark interno de NuMind (no público), NuExtract3 saca 0.651 contra 0.479 de Qwen3.5-9B.
2. **Kaggle (~200 CVs, inglés, una sola plantilla):** usar los tags HTML de secciones y empleos como referencia correcta para secciones, número de empleos, títulos y fechas. Es una cota superior fácil.
3. **Los 458 perfiles de Necodex:**
   - Emparejar empleos por título y empresa (token_set_ratio ≥ 85).
   - Fechas: coincidencia exacta y con ±1 mes; también el campo `actual`.
   - Descripciones: solapamiento de caracteres. Antes, verificar si el reclutador las reescribió.
   - Reportar P/R/F1 por campo, por idioma y por tipo de layout.
4. **Eficiencia:**
   - % de JSON válido y % que pasa la validación.
   - s/CV y tokens por CV, tomados del campo `timings` de llama-server.
   - VRAM pico.
   - kWh, a partir de `nvidia-smi --query-gpu=power.draw`.
   - `llama-batched-bench -npp 2500 -ntg 600,1200 -npl 1,2,4` para medir los slots paralelos, con y sin decodificación especulativa.
5. **Revisión manual** de unos 20 CVs.

### 8. Fuentes

- https://huggingface.co/Qwen/Qwen3.5-9B
- https://huggingface.co/unsloth/Qwen3.5-9B-GGUF
- https://github.com/ggml-org/llama.cpp/releases
- https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md
- https://github.com/ggml-org/llama.cpp/blob/master/grammars/README.md
- https://github.com/ggml-org/llama.cpp/discussions/15341
- https://pypi.org/project/llama-cpp-python/
- https://docs.ollama.com/capabilities/structured-outputs
- https://docs.ollama.com/context-length
- https://docs.ollama.com/capabilities/thinking
- https://ollama.com/library/qwen3.5/tags
- https://huggingface.co/openai/gpt-oss-20b
- https://huggingface.co/google/gemma-4-12B-it
- https://huggingface.co/mistralai/Ministral-3-14B-Instruct-2512
- https://huggingface.co/Qwen/Qwen3-14B
- https://huggingface.co/numind/NuExtract3
- https://huggingface.co/numind/NuExtract3-GGUF
- https://www.hardware-corner.net/gpu-llm-benchmarks/rtx-5060-ti-16gb/
- https://willitrunai.com/can-run/hf-lmstudio-community--qwen3-5-9b-gguf-on-rtx-5060-ti-16gb
- https://arxiv.org/html/2510.09722v1
- https://docling-project.github.io/docling/usage/gpu/
- https://pypi.org/project/docling/
- https://github.com/opendatalab/OmniDocBench
- https://arxiv.org/html/2603.04205
- https://arxiv.org/html/2607.02956
- https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.6
- https://www.paddleocr.ai/latest/en/version3.x/pipeline_usage/PaddleOCR-VL.html
- https://huggingface.co/zai-org/GLM-OCR
- https://huggingface.co/ATH-MaaS/OvisOCR2
- https://huggingface.co/tencent/HunyuanOCR/blob/main/LICENSE
- https://github.com/opendatalab/MinerU/blob/master/LICENSE.md
- https://github.com/datalab-to/marker
- https://pypi.org/project/pdfplumber/
- https://pypi.org/project/pypdfium2/
- https://pypi.org/project/ftfy/
- https://pypi.org/project/dateparser/
- https://github.com/pymupdf/pymupdf
- https://github.com/vllm-project/vllm/issues/35432

---

## Ruta 2. APIs de LLMs y servicios de pago

### 1. Qué es esta ruta

Cada CV se envía a un servicio externo de pago que devuelve el JSON estructurado. Hay dos tipos de servicio: un LLM general vía API con un esquema JSON (Claude, OpenAI, Gemini, Mistral) o un servicio especializado (parser de CVs o plataforma de Document AI). No hace falta GPU, entrenamiento ni anotación manual. Al estudiante le tocan la limpieza previa, el esquema, el prompt y la validación. La restricción que manda es la privacidad, no el precio: hoy solo Anthropic (Claude) está autorizado por Necodex, con créditos desde el 24-oct-2026.

### 2. Proceso propuesto paso a paso

1. **Extracción y limpieza local (sin API).** Se saca el texto por página con el extractor de la ruta local y se limpia:
   - normalizar con Unicode NFKC;
   - quitar los caracteres de ancho cero (U+200B–U+200D, U+FEFF), los del Área de Uso Privado (U+E000–U+F8FF, íconos) y las marcas `(cid:N)`;
   - colapsar espacios.

   No conviene reparar las palabras partidas ("SUPERI NTENDENTE"), porque el LLM las tolera.
2. **Enrutador simple.** Las señales son caracteres por página, proporción PUA/(cid), dos columnas detectadas por posiciones x, origen OCR (productor ocrmypdf) y número de páginas. Los CVs limpios (~75–85 %) van a modo texto y el resto a modo PDF. De los portafolios largos se envían solo las primeras ~6 páginas.
3. **Extracción principal.** Se usa `claude-haiku-5-5` con la **Message Batches API** (50 % de descuento) y `output_config.format`. El esquema refleja ProfileExperience / ProfileEducation / ProfileLanguage y añade un objeto `secciones` con las 9 secciones. Reglas del esquema y de la llamada:
   - fechas con `pattern` `^\d{4}-(0[1-9]|1[0-2])$` o cadena vacía;
   - `actual` booleano;
   - CEFR como enum A1–C2 más "desconocido";
   - `additionalProperties: false`;
   - campos obligatorios con "" en lugar de muchos opcionales (el límite es 24 opcionales y 16 uniones);
   - thinking desactivado (Haiku 5.5 lo permite con effort ≤ high) o effort `low`;
   - instrucciones y esquema al inicio, con `cache_control`;
   - `max_tokens` de 4,000–8,000, revisando `stop_reason`;
   - guardar `usage` por CV.
4. **Validación con Pydantic.** Se comprueba que fin ≥ inicio, que `actual` implique fin vacío y que haya experiencia si existe la sección. Los CVs que fallan se reenvían en **modo PDF** (bloque `document`), con el mismo modelo y el mismo esquema.
5. **Escalamiento.** Lo que siga fallando pasa a `claude-sonnet-5-5` con effort `low`. En Sonnet 5.5, `thinking: disabled` devuelve error 400.
6. **Post-proceso.** Se mapea al formato de las tablas de Necodex. Una tabla propia traduce los niveles que no son CEFR ("nativo", "fluent", "avanzado"). Sale un JSON por CV.

### 3. Opciones dentro de la ruta

| Opción | Qué resuelve | Costo 4,236 CVs | Tiempo | Licencia / privacidad | Esfuerzo |
|---|---|---|---|---|---|
| **Claude Haiku 5.5, texto + Batch** | Extracción completa | $3.60; **$1.80 con Batch** | Lote típico < 1 h (máx. 24 h) | Ya autorizado. Los resultados de Batch se guardan 29 días y Batch no admite ZDR | Baja |
| Haiku 5.5, modo PDF (respaldo) | Dos columnas, escaneos, íconos | Todo en PDF: $6.74 ($3.37). Híbrido 80/20: $4.23 (**$2.11**) | Igual | Igual. El PDF inline síncrono sí admite ZDR | Baja |
| Claude Sonnet 5.5 | Referencia y escalamiento | Corpus completo: $72 texto / $135 PDF (mitad con Batch). 458 perfiles: $3.9–7.3 con Batch | Igual | Igual | Baja |
| Claude Opus 5.5 | Solo arbitraje | $144 ($72 con Batch) | Igual | Igual | No recomendada |
| OpenAI GPT-6 Luna / gpt-5-nano | Comparador | $3.60 / $2.56 (Batch: $1.80 / $1.28) | Batch hasta 24 h | Requiere autorización. Batch no admite ZDR | Media |
| Gemini 3.1 Flash-Lite | Comparador con PDF barato | $10.27 texto / $11.52 PDF ($5.14 / $5.76 con Batch) | Batch: objetivo 24 h | Autorización. Nunca usar el nivel gratuito, que usa los datos | Media |
| Groq gpt-oss-20b / Ministral 3 14B alojado | Probar el modelo local antes de instalarlo | $2.32 ($1.16) / ~$3.13 | Minutos | Autorización | Media |
| Mistral OCR 4.1 + Small 4 | OCR con orden de lectura + extracción | ~$40 (~$20 con Batch) | n/d | Alojado en la UE. Autorización | Media |
| OCR en la nube solo para escaneos (Google Enterprise OCR, Azure Read, Textract) | Mejor texto para ~15 % de las páginas | ~$0.5–2 | Minutos | Autorización | Media |
| Affinda NextGen (parser de CVs) | Línea base comercial | $423.60 ($323.60 con 1,000 gratis en 14 días) | Por confirmar | Según el proveedor, no almacena ni entrena. No da CEFR | Baja |
| Textkernel Tx | Línea base barata | ~$200 (paquete de 5,000 créditos) | n/d | Su DPA lo hace responsable independiente de los datos para entrenar IA, sin opt-out: **no usar con CVs reales** | Baja |
| Document AI (Azure CU, Google Custom Extractor $267, AWS BDA $356, LlamaExtract $89–668, Reducto $178) | Esquema propio | ~$70–670 | n/d | Autorización, y por debajo corre otro LLM | Media |
| DeepSeek | — | $4.64 | — | Datos en China y entrenamiento como finalidad declarada: **descartar** | — |

RChilli (desde $75 por 500 créditos) y Eden AI (~$200–450) no aportan nada frente a Affinda. Gemini 2.5 Flash-Lite se retira en Vertex el 20-oct-2026, así que no hay que planificar sobre él.

### 4. Cómo maneja los problemas observados

- **Dos columnas.** En modo texto, los encabezados que se mezclan pueden emparejar mal puestos y fechas. Esos CVs se enrutan a modo PDF, donde Claude ve la imagen de cada página. Según arXiv 2510.09722, ~20 % de los CVs son multicolumna, y una entrada que respeta el layout subió la exactitud de Claude-4 de 0.896 a 0.948.
- **Escaneos/OCR.** El texto de Tesseract sirve si las fechas son legibles. Si la validación falla, el modo PDF vuelve a leer la imagen. La foto de WhatsApp puede seguir fallando y quedar para revisión manual.
- **Íconos, (cid) y caracteres de ancho cero.** Se eliminan en la limpieza. En modo PDF los íconos se ven como imagen y no como letras sueltas.
- **Encabezados variados.** El LLM clasifica las secciones por su sentido, así que no necesita léxico y tolera typos y encabezados conversacionales.
- **Fechas.** El `pattern` del esquema obliga a YYYY-MM. Las variantes de "actualidad/present" se traducen a `actual=true` y fin vacío. Hay que decidir y documentar la regla para los CVs que solo dan el año.
- **Bilingüe.** Funciona sin cambios. Se pide copiar puesto y empresa tal como aparecen, sin traducirlos.
- **Portafolio de 24 páginas.** Se limitan las páginas: un prompt de más de 100K tokens factura todo a $0.50/$2.50.

### 5. Costo y tiempo estimados (supuestos estándar)

- **Modo texto:** 4,236 × 2,500 = 10.59M tokens de entrada y 4,236 × 1,200 = 5.08M de salida.
  - Haiku: 10.59 × $0.10 + 5.08 × $0.50 = **$3.60**, o **$1.80** con Batch.
- **Modo PDF:** 4,236 × 1,500 + 8,900 × 4,000 = 41.95M tokens de entrada, lo que da **$6.74** ($3.37 con Batch).
  - Las imágenes de alta resolución llegan a ~4,784 tokens por página, así que el peor caso ronda $10 ($5 con Batch).
- **Configuración recomendada:**
  - Haiku híbrido con Batch: $2.11.
  - Sonnet de referencia en 458 perfiles (PDF, Batch): $7.29.
  - Escalar ~5 % de los CVs a Sonnet: $3.37.
  - Total **≈ $13**.
- **Sensibilidad al thinking:** +1,000 tokens por CV suman $2.12 en Haiku y $42 en Sonnet.
- **Caché:** el ahorro es de apenas ~$0.3–0.6, porque la salida pesa ~70 % del costo.
- **Tiempo:** preproceso local más 2–3 lotes de típicamente < 1 h cada uno, o sea **1–3 h de reloj**, con un máximo de 24 h por lote. En modo síncrono, el límite de 400K tokens de salida por minuto del tier Start obliga a ≥ 13 min. Las organizaciones nuevas pueden empezar en un tier inferior.

### 6. Ventajas, desventajas y riesgos

**Ventajas**
- Costo trivial (~$0.0005 por CV).
- Sin GPU ni entrenamiento.
- Salida con el esquema exacto de Necodex.
- Tolera la heterogeneidad de los CVs.
- Las salidas pueden servir como etiquetas "silver" para afinar un modelo local. En arXiv 2510.09722, un Qwen3-0.6B afinado logró 0.961.

**Desventajas**
- Los datos personales salen hacia un tercero. Anthropic borra entradas y salidas en ≤ 30 días, pero el contenido marcado por violaciones puede guardarse hasta 2 años.
- Haiku 5.5 solo acepta temperatura 1, así que no es determinista y hay que reportar la varianza.
- Hay dependencia de las versiones del modelo.

**Riesgos**
- Fechas o empresas alucinadas.
- Descripciones truncadas.
- En descripciones largas, Claude-4 sin layout logró solo 0.582 (arXiv 2510.09722).
- Las comparaciones de tokens entre proveedores son nominales: el tokenizador de Haiku 5.5 produce ~30 % más tokens que el de Haiku 4.5. Hay que medir.
- Por confirmar: tokens por página PDF de GPT-6 Luna, precio de Fireworks y velocidad de Haiku 5.5.

### 7. Experimento mínimo

1. Medir con `count_tokens` los tokens reales por página en los 22 CVs, en modo texto y en modo PDF.
2. Correr los 22 CVs con Haiku en texto, Haiku en PDF y Sonnet en PDF. Hacer 3 repeticiones de Haiku para medir la varianza, y revisar a mano unos ~20.
3. Correr 200 CVs de Kaggle (públicos, en inglés) y compararlos con las etiquetas HTML de secciones y trabajos.
4. Correr los 458 perfiles con Haiku híbrido y Sonnet, con Batch, y emparejarlos con la base de datos. Un puesto cuenta como acierto si título y empresa coinciden por similitud difusa.
5. **Qué medir:**
   - P/R/F1 por trabajo;
   - fechas exactas y con margen de ±1 mes, y el campo `actual`;
   - similitud de las descripciones (ROUGE-L);
   - acierto del nivel educativo y del CEFR;
   - % de JSON válido, % enrutado a PDF y % escalado;
   - tokens y USD por CV;
   - latencia p50/p90 (síncrona) y tiempo de reloj de cada lote;
   - acuerdo entre Haiku y Sonnet.

   Sonnet no es verdad de referencia.
6. Opcional: Affinda (prueba gratuita, solo con Kaggle) como línea base comercial. GPT-6 Luna o Gemini 3.1 Flash-Lite sobre los 458 perfiles, solo con autorización (~$0.2–0.6).

Costo total del experimento: < $15.

### 8. Fuentes

- https://platform.claude.com/docs/en/about-claude/pricing
- https://platform.claude.com/docs/en/build-with-claude/batch-processing
- https://platform.claude.com/docs/en/build-with-claude/structured-outputs
- https://platform.claude.com/docs/en/build-with-claude/pdf-support
- https://platform.claude.com/docs/en/build-with-claude/vision
- https://platform.claude.com/docs/en/build-with-claude/prompt-caching
- https://platform.claude.com/docs/en/api/rate-limits
- https://platform.claude.com/docs/en/manage-claude/api-and-data-retention
- https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data
- https://arxiv.org/html/2510.09722
- https://developers.openai.com/api/docs/pricing
- https://developers.openai.com/api/docs/guides/pdf-files
- https://ai.google.dev/gemini-api/docs/pricing
- https://ai.google.dev/gemini-api/docs/document-processing
- https://docs.cloud.google.com/vertex-ai/generative-ai/docs/learn/model-versions
- https://docs.mistral.ai/inference/pricing
- https://mistral.ai/news/ocr-4/
- https://api-docs.deepseek.com/quick_start/pricing
- https://cdn.deepseek.com/policies/en-US/deepseek-privacy-policy.html
- https://console.groq.com/docs/batch
- https://www.affinda.com/resume-parser/pricing
- https://resume-parser.affinda.com/docs/response-schema
- https://www.textkernel.com/pricing
- https://textkernel.com/terms-agreements/data-processing-agreement
- https://www.rchilli.com/pricing
- https://cloud.google.com/document-ai/pricing
- https://aws.amazon.com/bedrock/pricing/
- https://developers.llamaindex.ai/llamaparse/general/pricing/
- https://reducto.ai/pricing
- https://github.com/opendatalab/OmniDocBench


---

## Ruta 3. Técnicas tradicionales

> Esta sección no tiene verificación cruzada: su verificador no corrió. Las velocidades se midieron localmente en esta PC, sobre PDFs públicos de Kaggle y CVs sintéticos.

### 1. Qué es esta ruta

Extrae y estructura sin un LLM generativo: usa la geometría del PDF, reglas y modelos pequeños de PLN (coincidencia difusa, embeddings, NER zero-shot). Todo corre en CPU en la PC, es determinista y cada campo se puede explicar. Su ventaja es la privacidad, la velocidad y el valor didáctico. Su desventaja es una menor exactitud en puestos, empresas y descripciones, y más trabajo de ajuste de reglas.

### 2. Proceso propuesto paso a paso

0. **Triage** (pypdf o pikepdf, milisegundos por archivo).
   - Se revisa: Producer/Creator/XMP, si el PDF está etiquetado, caracteres por página, área cubierta por imágenes, capa de texto invisible (ocrmypdf) y glifos PUA.
   - Rutas posibles:
     - DIGITAL;
     - OCR_LAYER;
     - IMAGE_ONLY;
     - PLANTILLA: un generador de portal con muchos CVs merece un parser propio;
     - OUTLIER: más de 6 páginas, Illustrator/InDesign, o muchas imágenes sin fechas. Se marca o se manda a otra ruta.
   - Correrlo primero sobre los 4,236 archivos da el histograma de generadores.
1. **Extracción con posición y estilo.**
   - PyMuPDF `get_text('dict')` da fuente, tamaño, negritas, color y dirección de cada línea, en 6 ms por CV (medido).
   - Alternativas con licencia permisiva: pypdfium2 (15 ms por CV, con menos información de fuentes) o pdfplumber (0.6–1.4 s por CV).
2. **Limpieza.**
   - Quitar los caracteres PUA (íconos) y marcar que esa línea tenía un ícono.
   - Quitar los caracteres de ancho cero y los guiones suaves; aplicar NFKC y ftfy.
   - Si los `(cid:N)` o U+FFFD pasan de ~2 % de la página, re-extraer con pypdfium2; si sigue mal, hacer OCR de esa página.
   - Corregir las líneas espejadas. Se detectan por dirección x < 0 o por el determinante negativo de la matriz de texto. En la prueba, pdfplumber devolvió "ECNEIREPXE" y PyMuPDF lo detectó.
   - Unir letras espaciadas solo si la palabra unida existe en un diccionario es/en, y quitar los guiones de corte de línea.
3. **Orden de lectura.**
   - Partir la página en bandas horizontales usando las líneas de ancho completo.
   - En cada banda, buscar un canal vertical vacío: al menos ~12 pt de ancho, cruzado por una línea como máximo y que cubra ≥ ~40 % de la altura del texto. Leer primero una columna y luego la otra.
   - Mantener juntas las filas cuando una columna estrecha de fechas acompaña a la otra.
4. **Encabezados y secciones (en cascada).**
   - **Candidatos:** ≤ 5 palabras y ≤ 45 caracteres, sin dígitos ni correos; en mayúsculas, negritas o con tamaño mayor que el cuerpo; con espacio arriba.
   - **(a) Léxico bilingüe** de 300–500 variantes. Se construye minando los candidatos de los 4,236 CVs y etiquetando una sola vez los más frecuentes (1–2 h).
   - **(b) rapidfuzz** WRatio ≥ ~88, también sobre la versión sin espacios. Atrapa "PROFESIONAL EXPERIENCE" y las palabras partidas.
   - **(c) Prototipos con embeddings:** similitud coseno con ejemplos de cada sección (paraphrase-multilingual-MiniLM-L12-v2), con un umbral para abstenerse.
   - **(d) Propagar el estilo:** toda línea con el mismo estilo que un encabezado confirmado también es encabezado.
   - **(e) Último recurso:** si aún no aparece Experiencia, se toma la región con más rangos de fechas.
   - En los CVs con OCR no hay negritas, así que solo cuentan las mayúsculas, la altura y los espacios.
5. **Entradas y campos de experiencia.**
   - **Anclas:** las líneas con un rango de fechas.
   - **Fechas:** una gramática regex es/en cubre meses y abreviaturas, "de", mm/aaaa, aaaa/mm, años solos, los separadores ("-", "–", "a", "al", "hasta", "to") y las variantes de "actualidad/present". Sale YYYY-MM con su precisión; si dice "actualidad", `actual=true` y fin vacío. dateparser queda de respaldo.
   - **Puesto, empresa y ubicación:** patrones de línea ("Puesto @ Empresa", "Puesto | Empresa | Ciudad", línea en negritas antes de la fecha), con GLiNER2 zero-shot de respaldo.
   - **Descripción:** las líneas hasta la siguiente ancla.
6. **Idioma:** lingua (es/en), 2.5 ms por CV.
7. **Validación y salida.** Mismo esquema JSON y mismas validaciones que las otras rutas. Cada campo guarda la regla que lo produjo y su confianza.

### 3. Opciones dentro de la ruta

| Opción | Qué resuelve | Velocidad (medida en esta PC) | Licencia | Esfuerzo |
|---|---|---|---|---|
| PyMuPDF `dict` | Texto con fuente, tamaño, negritas y dirección | 6 ms/CV | AGPL-3.0 o comercial | Bajo |
| pypdfium2 / pdfplumber | Alternativas con licencia permisiva | 15 ms / 0.6–1.4 s por CV | Apache/BSD / MIT | Bajo |
| Divisor de columnas por canal vertical, o pdfminer `LAParams(line_margin=1.5)` | Columnas mezcladas | < 1 ms por página | Código propio / MIT | Medio |
| Léxico bilingüe + rapidfuzz | Encabezados con typos y variantes | 3.8 ms/CV | MIT | Bajo |
| Prototipos con embeddings (MiniLM multilingüe) | Encabezados no vistos | 1.8 ms por encabezado | Apache-2.0 | Bajo |
| Gramática de fechas + dateparser | Fechas a YYYY-MM y `actual` | 2.6 ms/CV (dateparser: 53 ms) | BSD-3 | Bajo |
| GLiNER2 / GLiNER2.5-multi | Puesto, empresa, ubicación, escuela, título | 2.5–4.4 s/CV en CPU (GPU sin medir) | Apache-2.0 | Bajo |
| spaCy (Matcher, EntityRuler) + NER es/en | Patrones por reglas | 172 ms/CV | spaCy MIT; es_core_news_md GPL-3.0 | Bajo |
| Clasificador de líneas (regresión logística o CRF) | Secciones aprendidas con etiquetas automáticas | ms por CV | BSD / MIT | Medio |
| Supervisión distante con la base de Necodex | Etiquetas sin anotar a mano | ms por CV | Local | Medio |
| lingua | Idioma por bloque | 2.5 ms/CV | Apache-2.0 | Bajo |
| OCR selectivo (RapidOCR/PaddleOCR, o Tesseract 5.5 vía ocrmypdf) | Páginas con OCR malo | 1–3 s por página (estimado) | Apache-2.0 / MPL-2.0 | Medio |

**Descartadas:**

- **Parsers de CVs open source:** adaptarlos cuesta más que construir uno.
  - pyresparser no se publica desde 2019 y es GPL-3.0.
  - OpenResume es AGPL-3.0 y solo maneja una columna y CVs en inglés.
- **Modelos jerárquicos supervisados** (Retyk et al., 2023): logran ~94 F1 por línea en español, pero piden ~850 CVs anotados por idioma.
- **skweak:** ya no se mantiene.
- **El NER de spaCy en español** etiquetó puestos como organizaciones en una prueba sintética, así que solo sirve de apoyo.

### 4. Cómo maneja los problemas observados

- **Dos columnas.** Se resuelven con el divisor por canal vertical. Hay que medir, en los 4 CVs de dos columnas, el % de líneas con dos encabezados pegados.
- **Escaneos y OCR.** Sin negritas, el detector de encabezados usa mayúsculas, altura y espacios. Una compuerta de calidad (≥ ~80 % de las palabras en un diccionario es/en) manda a re-OCR las páginas que fallen.
- **Íconos, `(cid)`, ancho cero y texto espejado.** Se corrigen con limpieza determinista.
- **Encabezados variados.** Se usa la cascada léxico → fuzzy → embeddings → estilo propagado → densidad de fechas. En una prueba con 28 encabezados sintéticos difíciles, el léxico acertó 17, se abstuvo en 10 y falló 1. Con los embeddings de respaldo llegó a ~24 de 28 (86 %).
- **Fechas.** La gramática normalizó los 10 formatos de prueba, por ejemplo "Ene 2019 - Actualidad", "Septiembre de 2020 a la fecha" y "05/2015 - 02/2017".
- **Bilingüe.** El léxico y la gramática cubren ambos idiomas, y lingua detecta el idioma por bloque.

### 5. Costo y tiempo para 4,236 CVs

- **API:** $0.
- **Extracción:** de 6 ms (PyMuPDF) a ~1 s (pdfplumber) por CV, o sea de 25 s a ~1.5 h para el corpus.
- **Reglas, fechas, idioma y embeddings:** < 0.5 s por CV, unos 35 min en total.
- **GLiNER2 en CPU:** 2.5–4.4 s por CV, o sea 3–5 h. En GPU tardaría menos, pero no se midió.
- **OCR selectivo:** 1–3 s por cada página que falle la compuerta.
- **Total:** menos de un día en CPU.

### 6. Ventajas, desventajas y riesgos

**Ventajas**
- Nada sale de la PC.
- Es determinista y auditable: cada campo dice qué regla lo produjo.
- Es muy rápido.
- Enseña PLN clásico y sirve como línea base en la comparación.

**Desventajas**
- La evidencia de exactitud es menor:
  - un CRF lineal con rasgos manuales logra 65–68 de F1 por token;
  - en Zhu et al. (2025), sobre CVs en chino, un parser comercial sin LLM obtuvo F1 de 0.75–0.77 en entidades y 0.26–0.50 en descripciones, contra 0.95–0.96 de Claude-4.
- GLiNER2 zero-shot logra 0.590 de F1 en CrossNER (cerca de GPT-4o, 0.599), pero no hay mediciones en CVs en español.
- Exige mucho ajuste manual: cada formato nuevo de encabezado o de fecha es una regla más.

**Riesgos**
- Sobreajustar las reglas a los 22 CVs.
- Reglas frágiles ante diseños nuevos.
- Que el léxico minado incluya puestos como si fueran encabezados.

### 7. Experimento mínimo

1. Correr el triage sobre los 22 CVs: ¿detecta los 4 de dos columnas, los 3 escaneos, los 6 con PUA y el portafolio?
2. Medir el recall de encabezados en los 22 (línea base: 15 de 22 con el léxico exacto) y la tasa de líneas con dos encabezados pegados, antes y después del divisor de columnas.
3. Con ~200 CVs de Kaggle, medir el F1 de secciones y la exactitud de puestos y fechas contra las etiquetas HTML.
4. Con los 458 perfiles de la base, medir el % de trabajos encontrados y P/R/F1 de puesto, empresa y fechas, emparejando con el algoritmo húngaro + rapidfuzz.
5. Registrar los milisegundos de cada etapa para la comparación de eficiencia.

### 8. Fuentes

- https://library.imaging.org/ei/articles/28/17/art00013
- https://aclanthology.org/P05-1062.pdf
- https://arxiv.org/pdf/2309.07015
- https://arxiv.org/html/2510.09722v1
- https://arxiv.org/html/2507.18546
- https://github.com/fastino-ai/GLiNER2
- https://huggingface.co/fastino/gliner2.5-multi-v1
- https://pypi.org/project/RapidFuzz/
- https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
- https://pypi.org/project/dateparser/
- https://spacy.io/usage/rule-based-matching
- https://huggingface.co/spacy/es_core_news_md
- https://pypi.org/project/sklearn-crfsuite/
- https://github.com/snorkel-team/snorkel
- https://github.com/NorskRegnesentral/skweak
- https://pypi.org/project/lingua-language-detector/
- https://github.com/OmkarPathak/pyresparser
- https://github.com/xitanggg/open-resume
- https://www.open-resume.com/resume-parser
- https://pypi.org/project/PyMuPDF/
- https://pymupdf.readthedocs.io/en/latest/recipes-text.html
- https://pypi.org/project/pdfplumber/
- https://pypi.org/project/pypdfium2/
- https://github.com/datalab-to/pdftext
- https://arxiv.org/abs/2504.10258

---

## Ruta 4. Otras técnicas poco comunes pero probadas

### 1) Qué es esta ruta

Mantiene un LLM con salida estructurada como extractor y lo complementa con técnicas probadas en otros dominios: punteros a líneas, validadores, cascada por acuerdo, supervisión distante desde la base de Necodex, LLM-como-juez y muestreo para la revisión manual. Con Haiku 5.5 el corpus cuesta unos $2, así que estas técnicas no ahorran dinero. Sirven para **evaluar sin un gold set, dar una confianza a cada CV y mandar los casos difíciles a un modelo más fuerte**.

### 2) Proceso propuesto paso a paso

0. **Antes del 24-oct, sin CVs reales.** Con Claude Code y datos de Kaggle o sintéticos, generar código determinista. Es la idea de Evaporate, reimplementada. Incluye un normalizador de fechas es/en a YYYY-MM con `actual`, un detector bilingüe de encabezados (léxico + rapidfuzz), regex de contacto y un mapeador CEFR. Las etiquetas HTML de Kaggle sirven de gold gratuito para probarlo.
1. **Triage local** con pypdf y pdfminer.six. Señales: Producer/Creator, caracteres por página, glifos PUA, `(cid:`, ancho cero, la fuente `GlyphLessFont` (indica OCR de Tesseract) y la distribución x de las cajas (columnas). Cada CV queda clasificado como 1 columna, multicolumna, OCR o diseño.
2. **Limpieza y segmentación.** Usar las líneas de pdfminer con su posición. Quitar PUA y ancho cero, marcar `(cid)` y unir palabras partidas solo si la unión está en el léxico. Numerar las líneas y, en multicolumna, agregar coordenadas `x|y` (al estilo de LMDX).
3. **Vista A: Haiku 5.5, texto, Batch, `output_config.format`.** El esquema pide:
   - secciones como rangos de líneas;
   - por cada trabajo: puesto, empresa y ubicación literales, `fecha_texto`, inicio/fin en YYYY-MM o "", `actual` y `descripcion_lineas` (rangos);
   - educación;
   - idiomas con un enum CEFR.

   Usar campos requeridos con "" en vez de nulos. No poner nada personal en enums o regex, porque el esquema se cachea 24 h. Citations es incompatible con la salida estructurada (error 400), así que los punteros van como enteros.
4. **Vista B: Haiku 5.5 en modo PDF nativo** (ve la imagen de la página). Haiku 5.5 admite PDF y salida estructurada.
5. **Validación.**
   - Los punteros están en rango.
   - Puesto y empresa aparecen (con fuzzy) en las líneas citadas.
   - `fecha_texto` se re-parsea con dateparser.
   - Inicio ≤ fin, ninguna fecha futura, `actual` implica fin vacío.
   - A y B coinciden campo por campo (asignación húngara + rapidfuzz).
   - La descripción se reconstruye desde las líneas fuente.
6. **Escalamiento.** Si falla una validación o A y B no coinciden, el CV pasa a Sonnet 5.5 en modo PDF (Batch). El grado de acuerdo se guarda como confianza.
7. **Evaluación.**
   - Set "plata": alinear los 1,776 trabajos de la base con sus PDFs (rapidfuzz + dateparser + `linear_sum_assignment`) y medir P/R/F1 por campo.
   - Juez Opus 5.5 sobre unos 300 CVs estratificados.
   - Revisión manual de unos 20 CVs, elegidos por ser típicos de cada clúster o por mostrar el mayor desacuerdo.

### 3) Opciones dentro de la ruta

| Opción | Qué resuelve | Costo 4,236 CVs | Tiempo | Licencia/privacidad | Esfuerzo |
|---|---|---|---|---|---|
| Triage por metadatos | Detecta escaneos, columnas e íconos | $0 | Minutos | BSD-3/MIT, local | Bajo |
| Punteros + evidencia | Descripciones literales, menos alucinación | $1.80 (≈$1.15 con punteros, estimado) | ≤24 h | API Claude | Bajo |
| Validadores deterministas | JSON listo para unir, fechas válidas | $0 | ms | dateparser BSD-3 | Bajo |
| Cascada Haiku texto vs PDF → Sonnet | Confianza por CV | $5.2 + $6.8–24.4 | ≤24 h/ronda | API Claude | Bajo |
| Supervisión distante (base de Necodex) | Evaluación sin etiquetar; aprende encabezados | $0 | 1–2 días de desarrollo | Local | Medio |
| Código sintetizado (fechas, CEFR, encabezados) | Determinista, auditable | ≈$4 una vez | ms | Propio (el repo de Evaporate no tiene licencia) | Bajo |
| Juez Opus 5.5 | P/R en cientos de CVs | $6.6–10.5 (300 CVs) | ≤24 h | API Claude | Bajo |
| Muestreo típico + desacuerdo (Label Studio CE/Streamlit) | Aprovecha las ~20 revisiones | $0; 3–5 h humanas (estimado) | — | Apache-2.0, local | Bajo |
| CVs sintéticos (RenderCV, Reactive Resume, re-OCR) | Gold exacto de casos difíciles | ≈$0.6 | <1 h | MIT | Medio |
| DSPy contra el set plata | Mejor prompt sin entrenar | Pocos $ (estimado) | Horas | MIT | Medio |
| Local: NuExtract3 (Apache-2.0), NuExtract-2.0-2B/8B (MIT), GLiNER2 | Vista privada antes del 24-oct | $0 | Por medir | Local; español por confirmar | Medio |
| Destilar a Qwen3-0.6B/1.7B (tesis) | Modelo offline | $4–17 en etiquetas | Horas de GPU (estimado) | Apache-2.0; revisar términos de Anthropic | Alto |

**Descartadas:**
- LayoutLMv3 y LayoutXLM: licencia no comercial.
- Nougat: CC-BY-NC.
- Modelos sin OCR (Donut, Pix2Struct): necesitan cientos de pares etiquetados.
- Segmentadores YOLO: licencia AGPL y unas 500 anotaciones.
- LiLT: en el benchmark de CVs de ERU obtiene 82.03, por debajo de LayoutXLM (83.62).
- Parsers por plantilla: hay más de 14 generadores en solo 22 CVs.
- skweak: ya no se mantiene.

### 4) Cómo maneja los problemas observados

- **Dos columnas:** el triage las detecta. Las cajas de pdfminer las separan si el canal entre columnas es ancho (por confirmar). Las coordenadas y los rangos múltiples cubren el texto no contiguo, y la vista PDF ve la página. Un encabezado ya pegado en una línea no se separa con punteros: aparece como desacuerdo y se escala.
- **Escaneos/OCR:** se marcan por `GlyphLessFont` o por el CreatorTool de ocrmypdf. Como no traen negritas, se usa fuzzy. Las descripciones copiadas conservan los errores de OCR. La foto de WhatsApp y el portafolio van a Sonnet PDF o a revisión manual.
- **Íconos:** se eliminan PUA y `(cid)`, y el detector de encabezados tolera 1–2 letras sueltas antes del título.
- **Encabezados variados:** el LLM no depende del léxico. La línea anterior al primer trabajo alineado con la base es el encabezado real, y el léxico crece con esos casos.
- **Fechas:** `fecha_texto` + normalizador + dateparser + validadores.
- **Bilingüe:** Claude y dateparser cubren es/en. Hay que medir la alineación por idioma, porque los títulos traducidos en la base causan falsos desacuerdos.

### 5) Costo y tiempo estimados

Supuestos estándar:
- Texto: 10.59M tokens de entrada y 5.08M de salida.
- PDF: unos 10,000 tokens de entrada por CV (42.4M en total).
- Precios Batch por millón de tokens: Haiku $0.05/$0.25, Sonnet $1/$5, Opus $2/$10.

| Paso | Cuenta | Costo |
|---|---|---|
| A: Haiku texto | 10.59×0.05 + 5.08×0.25 | $1.80 |
| B: Haiku PDF | 42.4×0.05 + 5.08×0.25 | $3.39 |
| Sonnet PDF, 10–36% (424–1,525 CVs) | ×$0.016 | $6.8–24.4 |
| Juez Opus, 300 CVs | ×$0.022 (texto) a ×$0.035 (PDF) | $6.6–10.5 |
| Código (Opus, sin Batch) | 50 × (5k×$4 + 3k×$20)/1M | ≈$4 |
| **Total** | | **≈$23–44** |

- El 36% es la fracción de CVs con alerta de layout en la muestra (8 de 22).
- Si el pensamiento adaptativo agrega unos 1,000 tokens de salida por llamada, suma $0.00025/CV en Haiku y $0.005/CV en Sonnet: entre $4 y $10 en total.
- Sin Batch, el costo se duplica.
- El caché de prompt ahorra menos de $1, y un prefijo de 1,500 tokens podría no alcanzar el mínimo cacheable.
- **Tiempo:** 3 rondas de Batch de hasta 24 h cada una, o sea 1–3 días de reloj. El trabajo local toma minutos. El desarrollo, 1–2 semanas (estimado).

### 6) Ventajas, desventajas y riesgos

**Ventajas:** es barata, da métricas sin gold manual y una confianza por CV, las descripciones salen literales y deja una curva costo-calidad para la tesis.

**Desventajas:** tiene más piezas que un simple texto→Claude, hay umbrales que ajustar y dos vistas del mismo modelo pueden cometer el mismo error.

**Riesgos:**
- La base pudo llenarse con otro parser o con títulos normalizados, lo que sesga el set plata.
- Un trabajo que no está en la base no debe contarse como falso positivo.
- El juez es indulgente con los campos faltantes y prefiere las salidas de su propia familia de modelos; hay que anclarlo a la revisión humana.
- Umbrales sobreajustados a 22 CVs y metadatos ausentes.
- Hay que confirmar que la autorización de Necodex cubre enviar CVs sin anonimizar y entrenar con salidas de Claude.

### 7) Experimento mínimo

**Antes del 24-oct:**
1. Probar los módulos deterministas contra el HTML de Kaggle: F1 de secciones y exactitud de fechas en los sintéticos.
2. Correr el triage en los 22 CVs: ¿detecta los 4 de dos columnas, los 3 escaneos, los 6 con PUA y el portafolio?
3. Comparar las cajas de pdfminer con la lectura de arriba abajo: % de encabezados mezclados.

**Después del 24-oct:**

4. Correr los 22 CVs con Haiku texto, Haiku con punteros, Haiku PDF y Sonnet PDF. Medir tokens reales (incluido el pensamiento), $/CV, s/CV, % de JSON válido, % de fallas de validación y % de evidencia no encontrada.
5. Contra la base: % de trabajos alineados por idioma y P/R/F1 por campo, separado por tipo de triage.
6. ¿El acuerdo A-B predice que el campo es correcto? Medir también el % de CVs escalados.
7. Medir el acuerdo del juez con la revisión humana (~20 CVs) y con la base.

### 8) Fuentes

- https://platform.claude.com/docs/en/about-claude/pricing
- https://platform.claude.com/docs/en/build-with-claude/pdf-support
- https://platform.claude.com/docs/en/build-with-claude/structured-outputs
- https://platform.claude.com/docs/en/build-with-claude/citations
- https://arxiv.org/html/2510.09722v1
- https://arxiv.org/html/2309.10952v2
- https://arxiv.org/abs/2304.09433 (publicación en PVLDB vol. 17: por confirmar)
- https://github.com/HazyResearch/evaporate
- https://aclanthology.org/P09-1113.pdf
- https://arxiv.org/abs/1708.07403
- https://arxiv.org/abs/2305.05176
- https://arxiv.org/abs/2509.21837
- https://arxiv.org/abs/2306.05685
- https://arxiv.org/abs/2503.05061
- https://arxiv.org/abs/2202.02794
- https://arxiv.org/abs/2401.03038
- https://arxiv.org/abs/2404.13067
- https://github.com/stanfordnlp/dspy
- https://huggingface.co/numind/NuExtract3
- https://github.com/fastino-ai/GLiNER2
- https://github.com/rendercv/rendercv
- https://labelstud.io/guide/label_studio_compare
- https://github.com/NorskRegnesentral/skweak
- https://huggingface.co/microsoft/layoutlmv3-base
- https://pypi.org/project/pdfminer.six/
- https://pypi.org/project/dateparser/
- https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.linear_sum_assignment.html
- https://raw.githubusercontent.com/tesseract-ocr/tesseract/main/src/api/pdfrenderer.cpp

