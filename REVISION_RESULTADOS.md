# Revisión de resultados y conclusión

**Fecha:** 26 de octubre de 2026 (revisión con varios agentes; cifras del arnés verificadas y vueltas a puntuar sin API el mismo día) · **Alcance:** los experimentos con la API (v1, v2, C–H, v3–v3.3), el código de `extraccion/` y las rutas que no se han probado
**Base del plan:** la propuesta centrada en la tesis, que fue la mejor calificada en la revisión de propuestas. Se le agregaron ideas de las propuestas de clase, Necodex y riesgo.

**Fuentes abreviadas:**

| Abreviatura | Archivo |
|---|---|
| V1, V2, V3 | `EXPERIMENTO_V1.md`, `EXPERIMENTO_V2.md`, `EXPERIMENTO_V3.md` |
| API | `EXPERIMENTOS_API.md` |
| RUTAS | `rutas_de_solucion.md` |
| PROP | `propuesta_proyecto.md` |
| CR | `salidas/evaluacion/contra_referencia/resumen.md` |
| KAG | `salidas/evaluacion/kaggle_prueba/resumen.md` |
| RESCAN | `scripts_by_necodex/rescan-experience-descriptions.ts` |
| TESIS | `NecodexCVs/CLAUDE.md` |
| DUMP | `NecodexCVs/anonymized_dump.sql` |

El número después de `:` es la línea.

---

## 1. Conclusión

**Ruta recomendada.** Mantener como extractor de producción a Haiku 5.5 con el prompt v3.3, la limpieza en código y la Batch API, con dos condiciones: queda congelado y se usa solo si pasa una prueba previa.

**Por qué.** Es la única ruta que se ha medido y es barata: entre $13 y $20 por lote para los 4,236 PDFs. Concuerda en ~90 % con la clave de Opus en Necodex y en 97.6 % con el HTML en Kaggle.

**Por qué con condiciones.** Esas cifras son de desarrollo. La clave nadie la ha revisado, salió del mismo prompt y se midió en los mismos CVs con que se ajustaron las reglas. En un tercio de Kaggle la referencia salió de traducciones hechas por Haiku. No prueban que sea el mejor extractor ni que funcione en todos los tipos de CV.

**La mejora en experiencia depende de la clave.** Puntuadas igual, cada versión del prompt queda arriba con la clave hecha con sus propias convenciones. Contra la clave v3, la v2 (90.4 %) supera a la v3.3 (86.5 / 81.7 %); contra la v3.2, la v3.3 (91.2 / 89.6 %) supera a la v2 (83.9 %). Lo demostrado sin depender de la clave es el alcance (cobertura de 66 % a 97 %), la robustez por formato en Kaggle y el fin de la separación de más. Por eso revisar la clave a mano es el paso que más incertidumbre quita.

**Lo que frena el proyecto ya no es el modelo.** Faltan cuatro cosas:

- el mapeo PDF→`id_profile`;
- confirmar por escrito el alcance de la autorización que ya existe para enviar CVs a Claude (RUTAS:29): CVs sin anonimizar, Batch sin retención cero (RUTAS:94), el corpus completo y las corridas repetidas. Además, los créditos;
- saber si se pueden procesar CVs de Necodex en una PC personal. Sin esa respuesta tampoco avanza con datos reales el respaldo local;
- una evaluación honesta.

**Curso de acción:**

1. **Hoy, sin API y solo con Kaggle y el código (fase A1):**
   - proteger lo ya pagado;
   - corregir el arnés de evaluación;
   - apartar conjuntos de prueba;
   - construir y medir en Kaggle la cascada local (reglas + LLM local). Es lo que pide la clase y sirve de respaldo si no llegan créditos.
2. **Pedir a Necodex**, como urgente, permiso para procesar en la PC personal. También el mapeo, que corra su propio script de truncadas, el alcance de la autorización y los créditos.
3. **Con ese permiso (fase A2):** revisar la clave a mano y probar el front-end y la anonimización con CVs de Necodex.
4. **Piloto de menos de $5** con los CVs que más pesan en la tesis: los 16 contratados u ofertados que solo tienen PDF, los postulantes sin texto y un conjunto apartado etiquetado a mano.
5. **Corrida completa** solo si el piloto pasa la compuerta de decisión.

Si Necodex niega los créditos y también el procesamiento en la PC personal, se le entrega el pipeline local como CLI para que lo corra en su infraestructura.

La extracción se deja de optimizar cuando ya no cambia el NDCG de la tesis.

---

## 2. Qué demostraron los experimentos con la API

| Resultado | Cifra | Fuente | Salvedad |
|---|---|---|---|
| Acuerdo con la clave en Necodex: experiencia completamente correcta (v33) | 91.2 % y 89.6 % (114/125 y 112/125). Sobre las 126 experiencias de la clave: 90.5 % y 88.9 % | CR:21; `score.py`:130–142 | Mide acuerdo, no exactitud. La clave de Opus no está revisada (0 filas), sale del prompt v3.2 y usa los mismos 22 CVs con que se ajustaron las reglas. IC aproximado de 85–95 %, más ancho por el agrupamiento: `nec_11` aporta 19 de las 126 |
| Cuánto cambia según la clave | Experiencia completamente correcta, puntuada el 26/10 con el código actual y la misma limpieza para todos: v2 90.4 / 79.8 / 83.9 %; v31 93.1–90.0 / 83.3–88.8 / 81.0–84.1 %; v33 86.5–81.7 / 80.0–78.4 / 91.2–89.6 % (claves v3 / v3.1 / v3.2) | `contra_referencia_v3/`, `contra_referencia_v31/` y `contra_referencia/`, `resumen.md`:21 | **Resuelto: cada versión del prompt gana con la clave hecha con sus propias convenciones.** La misma salida de v33 cambia hasta 11 puntos según la clave. En los campos de experiencia, la mejora de v3.1 a v3.3 es sobre todo de alineación con la clave, no de exactitud demostrada |
| Mejora frente a la v2 (misma clave y misma limpieza) | Contra la clave v3.2: 83.9 % → 91.2 / 89.6 %. Contra la clave v3: 90.4 % → 86.5 / 81.7 % (la v2 queda arriba) | `contra_referencia/resumen.md`:21; `contra_referencia_v3/resumen.md`:21 | La v2 se puntuaba sin limpieza (74.2 %); ya se corrigió en `score.py`. Sin una clave revisada a mano no se puede afirmar que la v3.x sea más exacta que la v2 en experiencia. Lo que sí la supera es el alcance: cobertura de 66 % a 97 % |
| Kaggle, 60 archivos en 5 formatos (v33) | 284/291 = 97.6 % (de 95.9 % a 100 % por formato); precisión de puestos 99.0 % | KAG:9–14; V3:288–297 | Se compara contra el HTML, no contra Opus. En 20 de los 60 archivos (`kag_es`, `kag_es2col` y `kag_esfoto`), la referencia sale del HTML traducido por Haiku, así que tampoco es independiente de Claude (KAG:3; V3:172–173). No evalúa empresa ni ubicación. Son 20 CVs base de una sola plantilla, con variantes sintéticas; un puesto vale ~2 puntos por formato. Está en parte dentro de la muestra: la regla de la v3.2 y el parser de la referencia se ajustaron viendo Kaggle. La v1 ya daba 95.9 % en los originales (efecto techo) |
| Regla de una entrada por periodo | Cargos separados de más: 6 (v31) y 18 (v31_alto) → 0 | V3:296 | Se midió en el mismo conjunto que motivó la regla |
| Cobertura del texto del PDF | v33 96.9 % (v33_rep2 95.7 %) contra 66.2 % de la v2; techo de la clave 97.1 % | CR:41 | Solo cuenta 19 PDFs digitales. No mide el orden ni si la línea quedó en el campo correcto. Parte de la mejora es alcance: `v2_amplio` ya da 71.0 % (`contra_referencia_v31/resumen.md`:41) |
| v3.3 frente a v3.2 | Necodex: 91.2 / 89.6 % contra 91.2 / 88.7 %. Kaggle: 284/291 en las dos | CR:21; KAG:14 | No se distinguen |
| Esfuerzo alto | Experiencia completamente correcta: 89.6–91.3 % contra 88.7–91.2 % con esfuerzo bajo. $0.0093 contra $0.0061 por CV; 45.5 s contra 22.1 s | CR:21, 43, 45 | No mejora la métrica principal. Solo mejora la categoría de habilidad, y solo con los prompts v3.2 y v3.3: 95.6 / 95.7 % contra 90.3–93.2 % (CR:34), con una corrida por brazo. Con la v3.1 no mejora (84.7 % contra 83.2 %, CR:34). Agrega líneas de descripción que la clave no tiene (CR:20: 94.0–94.1 % contra 97.2–98.9 %) |
| Ruido entre corridas idénticas | 1.6 (v33), 2.5 (v32) y 4.1 (v31) puntos | CR:21; `contra_referencia_v31/resumen.md`:21 | Sale de solo tres pares. Entre rutas, una diferencia de menos de ~6–8 puntos no es concluyente |
| Perfil (v33 / v33_rep2 contra la clave) | Nivel educativo 100 %; MCER 92 / 100 %; contactos F1 95.2 / 96.0 %; categoría de habilidad 90.3 / 92.6 %; certificaciones F1 88.7 / 90.6 %; proyectos 80.0 / 85.7 %; logros 50.0 / 66.7 %; intereses 50.0 / 57.1 %; "otros" 64.5 / 53.3 % | CR:23, 27, 30, 34–40 | Solo se compara contra Opus; Kaggle no evalúa el perfil. Otros, proyectos, logros e intereses salen bajos o inestables |
| Costo y tokens (v33 en vivo) | $0.0061 por CV (de $0.0035 a $0.0117); 30,356 tokens de entrada y 6,177 de salida por CV. Para los 4,236 PDFs: ~$26 en vivo y ~$13 por lote | CR:43–44; `referencia_vs_v33/resumen.md`:14–15; V3:308 | Es tokens × precios de `config.py`, no la factura. No se sabe si la mezcla de los 22 CVs (3 por imágenes) representa al corpus (IC de 3–35 %). Rango realista: $13–20 por lote |
| Escaneos y fotos (comparación pareada) | +17 % en escaneo ($0.0069 → $0.0081); +22 % en foto ($0.0074 → $0.0090) | KAG:220, 266 | V3:308 dice 25–40 %, pero compara grupos distintos de CVs |
| Privacidad | 0 coincidencias con CURP, RFC o NSS en todos los brazos | CR:42; `score.py`:45 | La regex no cubre INE ni pasaporte. Nada revisa teléfonos o correos en `otros` o `contactos` |

**Resultados de v1, v2 y C–H que siguen vigentes:**

- **Triage:** 18 CVs van por pdf, 3 por imágenes (`nec_01`, `nec_09`, `nec_21`) y 1 por portafolio (`nec_16`). La entrada promedio baja 19 % (8,391 → 6,783 tokens, V2:39), pero toda la baja viene de `nec_16` (44,383 → 5,130, V2:46). Sin él, la entrada de los otros 21 CVs sube ~3 %. La evidencia de calidad es cualitativa: 3 CVs (`pdf_vs_v2/resumen.md`; V2:45–47).
- **Batch API:**
  - con la v2 dio 22 de 22 en 3.2 minutos, con la misma estabilidad que en vivo (API:41–44);
  - "la mitad del precio" sale por construcción del cálculo;
  - la v33 nunca se corrió por lote: solo se probaron 2 CVs con `v31_alto` (`prueba_lote_v31`).
- **No votar entre corridas:** en la v2, la empresa sale idéntica en las 3 corridas en el 97.6 % de los puestos, pero solo es correcta en el 81.5 % (`consistencia/resumen.md`; CR:13). Los errores son sistemáticos y se repiten en cada corrida.
- **Punteros con Haiku:** son neutros en costo y fallan en `nec_03` (dos columnas) y `nec_11` (descripciones compartidas) (API:50–63).
- **Segunda pasada de revisión:** empeora, de 63.4 % a 54.8 % (V3:129).
- **Texto contra PDF (v1):**
  - en Kaggle empatan en F1 de puestos: 94.0 % contra 93.5 % (`texto_vs_pdf/resumen.md`:24);
  - el costo ($0.0017 contra $0.0020 por CV) y la entrada (3,769 contra 7,774 tokens por CV) se calcularon sobre los 46 CVs, 22 de Necodex y 24 de Kaggle (`texto_vs_pdf/resumen.md`:5, 12, 14);
  - fue solo en Kaggle de una columna y con el prompt v1;
  - en Necodex no se puntuó (0 de 127 filas revisadas).
- **Empresas (G, sobre la v2):** 47 % quedaron ligadas al catálogo, 37 % como nuevas y 16 % como ambiguas (API:11, 69–75). Esa es la distribución de las decisiones, no su exactitud. Solo 4 de las 20 ambiguas coinciden claramente con varias entradas duplicadas.

**Afirmaciones de documentos anteriores que hay que corregir:**

| Dice | Corrección |
|---|---|
| "Todos los brazos se puntúan con la misma limpieza" (V3:263) | Era falso para la v2 y para v31/v32 en Kaggle. **Corregido el 26/10:** `score.py` y `kaggle_report.py` ya limpian todos los brazos, y `EXPERIMENTO_V3.md` lo dice |
| Sin limpieza, la v3.2 daba 85.6 % y 83.1 % (V3:280) | **Verificado el 26/10:** se reproduce con `score.py --sin-limpieza` (`contra_referencia_sin_limpieza/`). La v33 ya trae la limpieza al interpretar la respuesta, así que en ese modo no cambia |
| Kaggle es "primera confirmación independiente" (V3:86) | Es un conjunto de desarrollo, y en 20 de los 60 archivos la referencia salió de traducciones de Haiku |
| "Lo que queda son artefactos de la referencia" (V3:301) | 6 de los 7 fallos de v33 vienen de 2 CVs base. En el original de chef, v31 y v32 aciertan, así que hay error variable de Haiku. `kag_img_26160200` omite un puesto |
| La primera clave "lleva a las mismas conclusiones" (V3:140) | **Falso, y corregido el 26/10 en `EXPERIMENTO_V3.md`:** con la clave v3, la v2 (90.4 %) y la v31 (93.1 / 90.0 %) quedan por encima de la v33 (86.5 / 81.7 %) |
| El esfuerzo alto da "unos 4–6 puntos más" (V3:206) | Son 3.8–7.9 puntos |
| `nec_14` es un "límite conocido" (V3:281) | Con la v3.1 salía con 2 entradas, igual que la clave. Con la v3.2 y la v3.3 sale con 4. Es una posible regresión |

**Gasto:** ≈$20.00 el 24 de octubre (V3:325) y ≈$20.4 en total. De eso, $14.65 fueron las tres claves; la vigente costó $5.10 (V3:76–78, 321).

---

## 3. Qué no demostraron todavía

**Calidad:**

- La exactitud real. Las 10 hojas de revisión de `salidas/evaluacion/` tienen 0 filas llenas, incluidas las de las tres claves, `referencia_vs_v33` y `referencia_vs_v31_alto`.
- La generalización a CVs nuevos. No hay conjunto apartado en Necodex, y Kaggle es de desarrollo.
- El desempeño en los diseños difíciles reales: 4 CVs de dos columnas, 3 escaneos y 1 portafolio. `score.py` no los separa.
- El perfil solo se comparó contra Opus.
- La precisión del emparejamiento de empresas.

**Lo que pide la propuesta:**

- La comparación contra la base (`ProfileExperience`): falta el mapeo. Además, la base la generó otro extractor (resumeToJSON, RESCAN:4–5), así que sirve como segunda referencia, no como verdad.
- Las descripciones truncadas completadas y el aporte a la tesis.
- El orden de lectura, las secciones por línea, la anonimización, el idioma por bloque y la fracción que resuelven las reglas. La salida actual solo guarda el tipo y el encabezado de cada sección (`schema.py`:265) y usa 14 tipos, no 9 (`schema.py`:234).

**Producción:**

- La Batch API con la v33 a escala: unas 8,472 solicitudes, emparejar las partes `__0` y `__1`, el límite de 256 MB por lote y la recolección antes de 29 días.
- El costo real del corpus, que depende de la mezcla de escaneos y de CVs largos.
- No todos los CVs son PDF. `ProfileFile` tiene 4,237 vínculos de CV: 4,236 PDF y 1 JPEG (DUMP:22601, 57059). `sample.py`:93 y el triage (`triage.py`:27–31) solo leen PDF.
- El alcance del esquema de producción. El v3 completo cuesta 3 veces lo que costaba la v2 ($0.0061 contra $0.0020 por CV, CR:43) y mete más datos personales en las salidas. La tesis solo necesita experiencia, educación e idiomas.
- La carga a las tablas: fechas `AAAA` o `AAAA-MM` a tipo `date`, `id_company NOT NULL`, `position_name ≤255` y los catálogos.

**La comparación entre rutas:** que Haiku sea el mejor. Ni la ruta tradicional ni el LLM local se han corrido. En `extraccion/` no hay código de Qwen ni de llama-server ni reglas de segmentación, y `salidas/respuestas/` no tiene carpetas de esas rutas.

---

## 4. Cumplimiento de los objetivos de la propuesta

| Objetivo (PROP:45–50) | Criterio (PROP:124–130) | Estado | Qué falta |
|---|---|---|---|
| 1. Extraer en orden de lectura, con OCR solo donde falte | Revisión manual de ~20 CVs | **No cumplido.** Haiku lee el PDF o las imágenes. No hay texto local ordenado (`pdf_text.py`:16–19 usa `extract_text`) ni OCR local (`triage.py`:37–40). La cobertura no mide el orden | Front-end local con posición y columnas; OCR medido con CER y WER; métrica sensible al orden; revisión manual de ~20 CVs |
| 2. Limpiar y anonimizar, con idioma por bloque | Datos personales sin detectar | **No cumplido.** `clean_text` es parcial y el idioma es uno por CV (`schema.py`:26). No hay anonimización, y quedan datos personales en `salidas/textos`, `respuestas`, `revision_*.xlsx` y `lineas_no_cubiertas.csv`. Solo se sabe que hay 0 coincidencias de CURP, RFC y NSS | Regex + NER con marcadores; dos salidas (ficha identificada y corpus anonimizado); idioma por bloque; revisión manual |
| 3. Segmentar en 9 secciones | Líneas en la sección correcta; reglas solas contra reglas + LLM | **Parcial.** Haiku da tipo y encabezado: en Kaggle, el tipo correcto va de 91.2 % a 96.8 % (KAG:139). No hay texto por sección ni brazo de reglas, así que el criterio no se puede medir con la salida actual | Secciones por línea con reglas + LLM local; referencia por línea alineando con el HTML; pasar de 14 tipos a 9 |
| 4. Estructurar cada experiencia en JSON | Experiencias de la base en los PDFs; truncadas completadas | **JSON por CV cumplido (v33).** Se midió solo contra Opus y Kaggle. Los dos criterios siguen sin medirse | Mapeo; apartado con etiqueta humana; auditar el script de truncadas de Necodex |
| 5. Almacenar y exportar | Sin criterio | **No cumplido.** Solo hay JSON, sin SQLite ni Parquet. El esquema real ya está en DUMP:2090–2104 | Staging SQLite validado contra las restricciones; Parquet `experiencia` |
| 6. Medir calidad y costo | Eficiencia; aporte a la tesis (8.9 % de perfiles con experiencia útil; 41 de 57 contratados u ofertados con texto) | **Parcial.** Hay costo y latencia de v33 ($0.0061 y 22.1 s, CR:43, 45). La "fracción resuelta con reglas" no aplica a la ruta API. El aporte a la tesis no se midió | Arnés corregido; piloto; corrida; reporte de la fase 5 |

**Entregables transversales (PROP:138–148):**

| Entregable | Estado |
|---|---|
| Fase 0 | Cumplida: Kaggle descargado y 22 CVs de Necodex |
| `uv` | Parcial: hay `pyproject.toml` y `uv.lock`, pero `pypdfium2` y Pillow no están declarados |
| JSON por CV | Existe, pero no lleva la versión del pipeline (no hay git ni hash) |
| Cuaderno de demostración | No existe |
| README | No existe |
| Reproducibilidad de la ruta API | Necesita créditos. Solo la puntuación se puede repetir sin conexión |

**Peticiones de Necodex del 13/10 (`Notas/apuntes.md`:5–13):**

| Petición | Estado |
|---|---|
| Unir los datos a sus tablas (línea 5) | Pendiente: falta el mapeo y el staging |
| Compartir una muestra de CVs (línea 9) | Cumplida: 22 CVs |
| "Comparte APT para ///" (línea 10) | Ilegible. Como sigue a "Tenemos créditos de anthropic" (línea 6), lo más probable es que diga API (la clave o los créditos), y eso ya se atendió. Preguntarlo como hipótesis |
| Revisar la lógica del prompt y la estructura actual (línea 11) | Parcial: el esquema v3 está mapeado a 7 tablas, pero no se tiene resumeToJSON |
| Estructuras alternas (línea 12) | Hecho: `v2_amplio`, esquema completo y punteros |
| Prueba con el conjunto completo (línea 13) | Pendiente: requiere créditos |

**Tesis (PROP:19–20; TESIS:23–29):**

- 3,841 perfiles tienen PDF pero ninguna experiencia útil, y 16 contratados u ofertados solo tienen PDF (PROP:19–20). TESIS:24 usa otra definición y da otra cifra: 4,071 sin experiencia escrita, ~94 % con PDF. No se ha extraído ninguno fuera de la muestra.
- Las notas de reclutadores (`Activity`) ya suben la cobertura de texto a 1,554 perfiles (34.8 %, TESIS:25) sin tocar los PDFs.
- Las cifras de la propuesta no cuadran:
  - 396 perfiles (PROP:16) contra 458 (PROP:82, 87, 126);
  - 148 truncadas (~500 caracteres, PROP:18; TESIS:23) contra 477 con la regla del script de Necodex (largo 255 o terminación en "...", RESCAN:96–127). Las 477 están en 206 perfiles, de 1,776 experiencias (DUMP:55275). RESCAN:4–5 explica la diferencia: resumeToJSON cortó primero a 255 caracteres y después a ~500 o ~252 más "...". Solo 6 miden exactamente 255; las otras 471 terminan en "...", y algunas pueden ser puntos suspensivos legítimos. Por eso 477 es una cota superior;
  - 57 personas contra 58 postulaciones (51 contratados y 7 ofertas, TESIS:27).

---

## 5. Comparación de rutas a la luz de los resultados

| Ruta | Estado | Qué muestran los datos | Costo del corpus | Tiempo | Privacidad y autorización | Papel recomendado |
|---|---|---|---|---|---|---|
| **2a. Haiku v3.3, PDF + `clean_extraction` + Batch** | Probada en 22 + 60 archivos | ~90 % de acuerdo con la clave; 97.6 % en Kaggle | ≈$13–20 por lote | 1–3 días de reloj | Los CVs salen de la PC; Batch no tiene retención cero (RUTAS:94); requiere créditos y confirmar el alcance de la autorización | Extractor del corpus, si pasa el piloto |
| 2b. Haiku en modo texto | Solo con la v1 | Empate en Kaggle de una columna | Ahorro ≈$2 (estimación propia: ~23–30 % de la entrada) | Igual | Permite anonimizar antes de enviar | Plan C si Necodex no autoriza el PDF sin anonimizar. Necesita el front-end |
| 2c. Parsers comerciales y Document AI | No probada | Zhu et al.: 0.75–0.77 en entidades, contra 0.95–0.96 de Claude-4 (RUTAS:535) | ~$70–670, de 5 a 50 veces más (RUTAS:320–327) | — | Otro proveedor que autorizar; el DPA de Textkernel lo descarta | Fuera |
| 1. LLM local (Qwen3.5-9B en la RTX 5060 Ti) | No probada | Literatura: Qwen3-14B 0.912 contra Claude-4 0.959, en inglés y chino (RUTAS:205, 222) | $0 de API, ~$1 de luz | 23–29 h con el alcance original; ~40–60 h con el esquema completo (estimado, un CV a la vez) | No sale de la PC; falta el permiso para procesar en una PC personal | LLM solo para lo ambiguo (clase) y respaldo si no hay créditos |
| 3. Técnicas tradicionales (reglas) | No probada | Ya hay piezas en el repositorio: `dates.py`, triage, `clean_text`, `companies.py`. En Haiku las fechas casi no fallan (CR:15–17). Lo que RUTAS dice de esta ruta y de la comparación se redactó sin verificación cruzada (RUTAS:11, 434) | $0 | <0.5 s por CV (estimado sin verificación cruzada, RUTAS:434, 515–522) | Local y determinista | Columna vertebral de la clase; front-end, validadores y línea base |
| 4. Otras técnicas | En parte, con la API | Punteros: no convienen. Voto: inútil. Segunda pasada: empeora | — | — | — | Solo el desacuerdo entre corridas como alarma y validadores deterministas |
| VLM local | No probada | — | $0 | 30–40 h (estimado, RUTAS:156) | Local | Solo como ablación, si el OCR local no llega al umbral |

**Lectura:**

- **Ninguna ruta puede ganarle a Haiku de forma medible con 22 CVs y esta clave.** La clave castiga las convenciones distintas a las suyas. El valor de las rutas locales está en otra parte:
  - corren sin créditos y sin autorizar a otro proveedor;
  - dan privacidad y determinismo;
  - son lo que la propuesta define como entregable (PROP:95–109);
  - Necodex puede correrlas en su infraestructura si no autoriza la PC personal.
- **Las rutas locales tienen dos riesgos.**
  - El front-end no existe. Haiku resolvía las columnas y el OCR viendo la página, y la capa OCR mala contaminó a `nec_21` incluso en modo PDF (V2:45).
  - Un modelo de 9B probablemente siga peor las reglas largas.
- **Los supuestos de RUTAS quedaron cortos.** Para el modo PDF, que es el de producción, RUTAS suponía ~4,000 tokens por página, unos 42M de entrada (~9.9k por CV) y ~$3.40 por lote (RUTAS:19, 26). La v3.3 midió ~30.4k de entrada, unas 3 veces más, por las dos llamadas, el system prompt y el esquema. El costo fue ~$13 por lote. Los 2,500 tokens y los $1.80 eran del modo texto (RUTAS:18, 26).
  - Los 1,200 tokens de salida supuestos sí correspondían al alcance original: el JSON de la v2 mide ~3,353 caracteres, unos 960 tokens (medición propia sobre `texto_respuesta` en `salidas/respuestas/v2`). Los ~6.2k de la v3.3 se explican por el esquema más amplio y el razonamiento. El JSON visible ronda los 7,818 caracteres (≈2.2–3.1k tokens).
  - El system prompt más el esquema son ≈9–11k tokens fijos por llamada, ~60–70 % de la entrada (estimación). Por eso la caché del prompt ayudaría, aunque en Batch no está garantizado que acierte.

### Lo que pidió Necodex el 21/10 (`Notas/apuntes.md`:18–22)

| Pedido | Qué es | Qué dicen los datos | Qué hacer |
|---|---|---|---|
| **Jev** | Desconocido. Solo aparece en `apuntes.md`:20 | Nada | Preguntarlo. Si es otro proveedor de API, hace falta una autorización nueva |
| **OCR y sus costos** | Comparar OCR local, en la nube o con Haiku leyendo imágenes, para la parte escaneada del corpus | Local: Tesseract/ocrmypdf, RapidOCR o PaddleOCR a $0; GLM-OCR ≈18–67 min para 1,300–2,000 páginas (medido a 72 DPI, RUTAS:188). Nube: ~$0.5–2; Mistral ~$20–40 (RUTAS:320–321). Haiku con imágenes: +17–22 % por CV, ≈$0.4–1 extra por lote con la mezcla de la muestra (estimación propia). La capa OCR que ya traen los escaneos es mala (V2:45) | Medir a $0 el CER y el WER en las 15 fuentes únicas de `kag_img_*` y `kag_foto_*`, cuyos `.txt` son idénticos a los del original. Correr el triage local del corpus para saber cuántos son escaneos |
| **Mark it down** | Probablemente MarkItDown (Microsoft, MIT). Podría ser Marker, cuya licencia tiene umbrales de ingresos (RUTAS:99) | No se ha probado. pymupdf4llm, otro extractor a Markdown, mezcló columnas. pdfminer con `line_margin=1.5` sí las separó, en un solo CV sintético (RUTAS:89) | Medirlo a $0 como línea base del front-end, con una métrica sensible al orden en `kag_2col`, `kag_es2col` y los 4 CVs de dos columnas. No usar la cobertura para esto |

---

## 6. Curso de acción recomendado

| # | Paso | Esfuerzo | Costo | Depende de |
|---|---|---|---|---|
| **A1** | **Ya: sin API, solo con Kaggle y el código** | | | |
| 0 | Proteger lo pagado y congelar la v3.3 | 2–3 h | $0 | — |
| 1 | Enviar el paquete de preguntas a Necodex y al director (sección 7), con la pregunta 4 como urgente | 2 h, más la espera | $0 | — |
| 2 | Corregir el arnés y volver a puntuar todo lo pagado (la limpieza para todos los brazos, el modo sin limpieza y las 3 claves ya se hicieron el 26/10) | 1–1.5 días | $0 | 0 |
| 4 | Apartar 100–150 CVs de Kaggle | 0.5 día | $0 | 0 |
| 5 | Banco del front-end local en Kaggle (OCR, orden de lectura, MarkItDown) | 2.5–3.5 días | $0; descargas con permiso | 0 |
| 6 | Cascada local de la clase (reglas y LLM local solo en lo ambiguo), desarrollada y medida en Kaggle | 6–8 días | $0; GGUF de 5.7–9.5 GB con permiso | 2, 5 |
| 7 | Anonimización, dos salidas e idioma por bloque (código probado en Kaggle) | 1.5–2.5 días | $0 | 5 |
| 8 | Ejecutor robusto, staging SQLite y Parquet | 4–6 días | $0 | 2 |
| **A2** | **Con CVs de Necodex en la PC (si la respuesta a la pregunta 4 es sí)** | | | |
| 3 | Revisar la clave a mano, con guía de anotación | 2 días (+0.5 para el perfil) | $0 | 2; pregunta 4 |
| 5b | Revisar el orden de lectura de ~20 CVs de Necodex, entre ellos los 4 de dos columnas y los 3 escaneos | 0.5 día | $0 | 5; pregunta 4 |
| 7b | Correr la anonimización en los 22 y medir a mano los datos personales residuales | 0.5 día | $0 | 7; pregunta 4 |
| **B** | **Con las respuestas de Necodex** | | | |
| 9 | Truncadas: auditar el `--dry-run` del script de Necodex | 0.5–1 día | $0 para el autor; ~$1–2 de créditos de Necodex (estimado) | 1 |
| 10 | Apartado de Necodex etiquetado a mano | 2–3 días | $0 | 1 (preguntas 4 y 6), 3 |
| 11 | Piloto por Batch | 1 día de corrida + 1–2 de revisión | ≈$0.5–1; tope de $5 | 1, 8, 10 |
| 12 | Compuerta de decisión | 0.5 día | $0 | 2–11 |
| **C** | **Producción y cierre** | | | |
| 13 | Triage local de los 4,237 archivos de CV y corrida completa por tramos | 2–4 días de reloj | ≈$13–20 por lote + ≈$3–5 de reintentos | 12 |
| 14 | Revisión guiada por avisos y entrega a Necodex | 3–5 días | $0 | 8, 13 |
| 15 | Validación con el NDCG@10 de la tesis | 1–2 días | $0 | 10–11 y los baselines de la tesis |
| 16 | Cierre: anexo de enmienda, cuaderno, README y reporte de la fase 5 | 2–3 días | $0 | 6, 7, 12 |

**Total:** unos 33–48 días de trabajo (31–44 sin los días de reloj del paso 13), más la espera de Necodex. La fase A1 avanza mientras tanto.

**Corte mínimo para la clase** (unas 3 semanas):

- pasos 0, 2 y 4;
- el paso 3, solo experiencias y secciones (si la respuesta a la pregunta 4 es sí);
- el paso 5, con pdfplumber plano y MarkItDown;
- el paso 6, sin el modo de CV completo;
- el paso 7, con regex y NER básico;
- del paso 16, el cuaderno y el anexo.

Si no hay permiso para usar la PC personal, el corte se hace solo con Kaggle.

### Detalle

**0. Proteger y congelar.**

- Respaldar en una carpeta cifrada lo que de verdad se pagó: `salidas/respuestas/` (con las tres claves, que costaron $14.65, V3:321), `salidas/lotes/*.json` y `salidas/manifiesto.json`. Respaldar también `revision_referencia.xlsx` y los `resumen.*`, porque `score.py` los regenera vacíos (`score.py`:365–374).
- Fijar ya el mapeo `nec_XX` → hash del PDF. Los IDs salen del orden alfabético de los archivos (`sample.py`:3, 93), y `sample.py` reescribe el manifiesto (V3:359).
- Iniciar git solo para el código.
- Mover las salidas con datos personales a una carpeta cifrada fuera de AppData.
- No escribir reglas nuevas a partir de `nec_01`–`nec_22`.

**2. Arnés.**

- ~~Aplicar `clean_extraction` a todos los brazos, sobre `salida` cuando no hay `completo`. Reportar con limpieza y sin ella.~~ Hecho el 26/10 (`score.py --sin-limpieza`).
- Agregar una métrica sobre las experiencias de la clave, para que cuente las omisiones.
- Contar como cero los CVs fallidos y mostrar cuántos se puntuaron, en `score.py` y en `kaggle_report.py`.
- Intervalos con bootstrap pareado por CV.
- ~~Volver a puntuar contra las 3 claves con el código actual y reportar el rango.~~ Hecho el 26/10: el rango entre claves llega a ~11 puntos para la misma salida (ver la sección 2).
- Desglosar por diseño, y en Kaggle separar la referencia original de la traducida.
- Separar las métricas de la tesis (F1 de experiencias, líneas de descripción recuperadas, similitud, fechas) de las de Necodex (puesto y empresa, perfil).
- Puntuar Kaggle con `extraction_of`.
- Que `evaluate.py` acepte etiquetas libres (hoy no las acepta, `evaluate.py`:275).
- Ampliar la regex de fugas a INE, pasaporte y teléfonos o correos dentro de `otros` y `contactos`.
- Medir si los campos en que difieren v33 y v33_rep2 son los que fallan contra la clave.

**3. Clave revisada (fase A2).**

- Escribir una guía de anotación a partir de las reglas v3.2 y v3.3.
- Revisar las 126 experiencias, en este orden de prioridad:
  - los casos donde los brazos discrepan;
  - los que toca `clean_extraction`;
  - `nec_07` y `nec_14`;
  - los 4 CVs de dos columnas y los 3 escaneos.
- Revisar a ciegas una submuestra, para no quedarse con lo que dijo Opus.
- Registrar la tasa de correcciones a Opus.

**4. Apartado de Kaggle.**

- Hay 2,484 PDFs y ya se usaron 24: uno por categoría en la v1 (`sample.py`:4), de los cuales la v3 usa 20 (V3:168). Hay que excluir los 24.
- Elegir con semilla fija, estratificando por las 24 categorías. Documentar si se aplica el mismo filtro de `sample.py`: al menos un puesto etiquetado y una longitud normal (`sample.py`:4–5).
- Usar un manifiesto aparte: `sample.py` reescribe el manifiesto y borra `kaggle_prueba` (V3:359).
- No tocarlo hasta el final.
- Confirmar la licencia del Resume Dataset (Bhawal, 2021) antes de publicar la evaluación o el apartado.

**5. Front-end local.**

- Construcción:
  - pdfplumber o pypdfium2 con posición, tamaño de fuente y negritas (licencias permisivas, sin PyMuPDF);
  - divisor de columnas por canal vertical, o pdfminer con `line_margin=1.5`;
  - descartar la capa OCR mala y hacer OCR local solo en la ruta de imágenes.
- Mediciones en Kaggle:
  - CER y WER en las 15 fuentes;
  - orden de lectura en los 10 de dos columnas (`kag_2col` y `kag_es2col`).
- **5b, con CVs de Necodex (fase A2):** revisión manual del orden de lectura de ~20 CVs, incluidos los 4 de dos columnas y los 3 escaneos. Es el criterio del objetivo 1.

**6. Cascada local.**

- **Reglas, con tope de 3–4 días:**
  - léxico bilingüe de encabezados, rapidfuzz, rasgos de diseño y densidad de fechas;
  - cada línea se asigna a una de las 9 secciones y se guarda su texto;
  - las experiencias se anclan en los rangos de fechas (extender `dates.py`).
- **LLM local:**
  - Qwen3.5-9B Q4_K_M en llama-server, con gramática JSON;
  - solo para los fragmentos ambiguos, con un prompt corto;
  - contexto de 8–16k o más (el contexto por defecto de Ollama, 4,096, truncaría el CV, RUTAS:142).
- **Mediciones:**
  - líneas en la sección correcta, alineando con el HTML de Kaggle;
  - reglas solas contra reglas + LLM;
  - fracción resuelta por reglas;
  - segundos por CV.

**7. Anonimización.**

- Regex para correo, teléfono, URL, CURP, RFC, NSS, INE y pasaporte, más NER para nombres de persona y direcciones, con marcadores. Los nombres de empresa se conservan.
- Dos salidas:
  - **A, ficha identificada para Necodex:** solo el tipo de identificación y referencias sin contacto; local y fuera de git. Contradice la regla de anonimizar "antes de guardar cualquier texto derivado" (PROP:58), así que va al anexo;
  - **B, corpus anonimizado** para la tesis y la clase.
- Medir los datos personales residuales a mano en los 22 CVs (7b) y, antes de publicar, en una muestra nueva (el apartado del paso 10).
- Licencia: `es_core_news_*` es GPL-3.0 (RUTAS:491). Sirve para la clase, no para integrar en Necodex.

**8. Producción y carga.**

- Ejecutor:
  - IDs estables por hash del archivo;
  - errores en otra carpeta, con reintento por parte;
  - `try/except` por CV;
  - lotes de menos de 256 MB, con un manifiesto por lote que no se sobrescriba;
  - manejo de `max_tokens`;
  - validación de fechas y de `position_name ≤255`;
  - hash del prompt, del esquema y del código en cada JSON;
  - opción de `cache_control`;
  - entrada de imágenes además de PDF (para el CV en JPEG).
- Staging SQLite espejo del dump:
  - validado contra las restricciones reales: `id_company NOT NULL`, fechas `date` con una columna de precisión, `updatedAt NOT NULL`;
  - cada registro como listo, revisión o rechazado;
  - se entrega SQL o CSV y nunca se escribe en producción.
- Estrenarlo con las salidas v33 ya pagadas.

**9. Truncadas.**

- Necodex corre `rescan-experience-descriptions.ts --dry-run` sobre 206 perfiles, con 477 descripciones de largo 255 o terminadas en "..." (DUMP:55275; regla en RESCAN:96–127). Es una cota superior: 471 terminan en "..." y algunas pueden ser legítimas.
- Auditar unas 30 marcadas como "similar" y todas las "review".
- Lo corre Necodex, así que los PDFs no pasan por la PC.
- El script lee el texto con pdf-parse y salta los CVs que no son PDF o no tienen texto (estados `not_pdf` y `no_text`, RESCAN:255–260). Las truncadas de escaneos y del JPEG no se recuperan así. Se cubren en la corrida del paso 13: se compara la descripción de Haiku con el prefijo guardado, con la misma prueba de continuación.

**10. Apartado de Necodex.**

- 25–40 CVs nuevos, estratificados por diseño e idioma.
- Etiquetados a mano y sin Opus: puesto, empresa, fechas y descripción literal.
- Incluir a los 16 contratados u ofertados que solo tienen PDF, si están disponibles.
- Cuando haya mapeo, usar la base como segunda referencia: fechas y empresa, y para la descripción, contención con cobertura de al menos 0.7.

**11. Piloto.**

- Configuración: v33 con esfuerzo bajo, por Batch, con el esquema que se decida (pregunta 14).
- CVs:
  - los 16 contratados u ofertados que solo tienen PDF;
  - los postulantes sin experiencia escrita (122 de 447, TESIS:24; falta verificar cuántos tienen PDF);
  - el apartado del paso 10.
- Dos lotes: uno con `cache_control` y otro sin él.
- Qué medir:
  - el emparejamiento de las partes;
  - las fallas;
  - el costo real por CV;
  - la calidad por formato;
  - los registros "listo" en staging;
  - las fugas.

**13. Corrida completa.**

- Antes, correr el triage local de los 4,237 archivos de CV (4,236 PDF y 1 JPEG, DUMP:22601, 57059): rutas, páginas, archivos dañados, duplicados por hash y tamaño de cada solicitud. El JPEG va por la ruta de imágenes.
- Primero un tramo de ~500 CVs, después el resto.
- Tope de costo por tramo y recolección antes de los 29 días.
- Si los PDFs no pueden salir, entregar el ejecutor como CLI para que Necodex lo corra con su clave.

**14. Revisión y entrega.**

- Cola de revisión, en este orden:
  1. los 16 contratados u ofertados;
  2. los registros con avisos (fechas inválidas, `max_tokens`, puesto vacío o largo, empresa ambigua, desacuerdo entre corridas);
  3. escaneos y portafolios;
  4. un 2 % aleatorio.
- Empresas:
  - proponer la deduplicación de `CatalogCompany` para que Necodex la apruebe;
  - volver a emparejar sobre v33;
  - ligar en automático solo con similitud de 95 o más contra una sola entrada.

**16. Cierre.**

- Anexo de enmienda de 1–2 páginas:
  - qué criterios de la sección 4 se sustituyen o se difieren;
  - el paso de 14 a 9 tipos de sección;
  - el LLM local de 9B en lugar del de 7–8 mil millones de parámetros (PROP:102);
  - las dos salidas, con la ficha A identificada como excepción a PROP:58;
  - las cifras corregidas (396; 477 como cota superior, con su regla y su universo; 3,841 contra 4,071; 57 personas contra 58 postulaciones);
  - la ruta API como brazo autorizado por Necodex.
- Cuaderno de demostración con un CV de Kaggle.
- ~~Corregir V3:263.~~ Hecho el 26/10.

### Compuerta y criterios de decisión

| Decisión | Se toma si… | Si no… |
|---|---|---|
| Declarar una diferencia entre brazos o rutas | El IC bootstrap pareado por CV excluye el 0 y supera el rango entre claves | Es empate. En Necodex, menos de 6–8 puntos |
| Rehacer las cifras con la clave revisada | Opus necesitó corrección en más del 5–10 % de las 126 experiencias | La clave sirve de juez, siempre junto con métricas que no dependen de convenciones |
| Arrancar el piloto | Hay autorización por escrito con su alcance (CVs sin anonimizar, Batch sin retención cero) y créditos de al menos ~$5 | Sigue la fase A |
| Corrida completa con Haiku v3.3 | En el apartado (umbrales propuestos): límite inferior del IC bootstrap pareado por CV ≥85 % en experiencias completamente correctas; como estimaciones puntuales, F1 de experiencias ≥95 %, líneas de descripción ≥93 % y fechas ≥97 %; ningún formato más de 8 puntos abajo; ≥99 % de CVs completos tras reintento; ≤$0.005 por CV por lote; 0 fugas | Si el IC cruza el 85 %: corregir en `clean_extraction` (sin API) o ampliar el apartado, y repetir un piloto reducido. Si el límite superior queda bajo 75 %, o si un formato colapsa: revisar el prompt o el triage de ese formato |
| Papel de la ruta local frente a Haiku (en el apartado) | No inferioridad: el límite inferior del IC de la diferencia pareada (local − Haiku) es ≥ −5 puntos, con fechas ≥97 % y el corpus en 3 días de GPU o menos. Entonces sustituye o complementa a Haiku | Si el límite superior es menor que −10 puntos: solo clase y validador. Si el IC queda entre los dos: cascada o solo clase, y se reporta como indeterminado |
| Adoptar el front-end local | CER ≤3–5 % y menos de ~5 s por página; orden ≥95 % en los 10 de dos columnas de Kaggle; sin mezclar columnas en al menos 3 de los 4 CVs reales de dos columnas | Se documenta como limitación y esos CVs van al LLM |
| Entregar reglas + LLM en lugar de reglas solas | La mejora queda fuera del intervalo | Se entregan las reglas solas, con el LLM opcional |
| Escribir las truncadas "similar" | La auditoría da ≥90 % de continuaciones literales | Solo se escriben las "verified" |
| Publicar o compartir el corpus anonimizado | Necodex lo autoriza por escrito (pregunta 13) y hay 0 fugas de identificación oficial, correo y teléfono en la revisión manual de los 22 y de una muestra nueva (apartado del paso 10) | No se publica |
| Usar esfuerzo alto | Solo en CVs con avisos, y si el piloto muestra ≥5 puntos en campos que se cargan | Esfuerzo bajo |
| Usar caché de prompt | Baja la entrada ≥20 % sin cambio de calidad | Sin caché |
| Fecha límite (por ejemplo, la semana 14 de la tesis, TESIS:45) | Para esa fecha no hay créditos ni autorización, pero sí permiso para la PC personal | La ruta local con esquema reducido pasa a ser el extractor del corpus de la tesis |
| Entregar el pipeline local como CLI | Necodex niega los créditos y también el procesamiento en la PC personal (preguntas 4 y 5). En ese caso no aplica la fecha límite | Se sigue la regla de la fecha límite |
| Dejar de optimizar la extracción | La diferencia de NDCG@10 entre descripciones automáticas y corregidas cae dentro del IC | Seguir corrigiendo las clases de error que mueven el ranking |

### Qué no hacer

- Ajustar el prompt (una v3.4) sobre los mismos 22 CVs, o comparar niveles de modelo.
- Generar claves nuevas de Opus: cuestan $0.23 por CV (CR:43).
- Votar entre corridas, usar punteros con Haiku o hacer una segunda pasada de revisión.
- Usar esfuerzo alto en todo el corpus.
- Contratar parsers comerciales o Document AI.
- Reimplementar el completado de truncadas: el script de Necodex ya existe.
- Ligar empresas con Claude antes de deduplicar `CatalogCompany`.
- Escribir directo en la base de producción de Necodex.
- Usar PyMuPDF (AGPL) si Necodex va a integrar el código.
- Presentar el 91.2 % como exactitud o el 97.6 % de Kaggle como prueba de robustez.
- Publicar el corpus anonimizado o el apartado de Kaggle sin la autorización de Necodex y sin confirmar la licencia.
- Hacer la corrida completa antes del piloto.

---

## 7. Decisiones pendientes

### Con Necodex (un solo paquete, el día 1)

| # | Pregunta | Por qué | Bloquea |
|---|---|---|---|
| 1 | Mapeo PDF→`id_profile` (`ProfileFile` con `is_resume=true` unido a `File.aws_key`), o los PDFs renombrados por `id_profile`. Incluir el de los 22 CVs | En el dump, `ProfileFile` tiene 4,237 vínculos de CV (DUMP:57059): 4,236 PDF y 1 JPEG. Los 4,351 `file_name` y `aws_key` de `File` están anonimizados y tienen `active='f'` (DUMP:22601). Solo Necodex puede generar el mapeo | Comparación contra la base, truncadas, carga y aporte a la tesis |
| 2 | Correr `rescan-experience-descriptions.ts --dry-run` sobre los 206 perfiles y compartir el reporte | Resuelve las truncadas sin que los PDFs salgan de su infraestructura. No cubre escaneos ni el JPEG (RESCAN:255–260) | Paso 9 |
| 3 | Confirmar por escrito el alcance de la autorización que ya existe (RUTAS:29): CVs sin anonimizar, Batch API sin retención cero, piloto y corpus, corridas repetidas | El proyecto no envía datos a un LLM externo sin autorización; la retención cero no aplica a Batch (RUTAS:94) | Pasos 11 y 13 |
| 4 | **Urgente.** Si se puede procesar en la PC personal, con qué cifrado y con qué borrado | La fase A2, el etiquetado del apartado y las rutas local y tradicional con datos reales dependen de esto | Pasos 3, 5b, 7b y 10 |
| 5 | Saldo y vencimiento reales de los créditos (≈$5 para el piloto y ≈$30–40 en total con reintentos y margen) | Se creía que vencían el 24/10, pero la clave seguía funcionando el 26/10 (una prueba de 15 tokens). El saldo se ve en Claude Console → Settings → Billing. El usuario decidió no usar más la API por ahora | Pasos 11 y 13 |
| 6 | Una muestra nueva de 25–40 PDFs que no se hayan visto, que incluya a los 16 contratados u ofertados que solo tienen PDF. También la lista de los 57 y la de los postulantes sin texto | Es el único apartado con CVs reales | Pasos 10 y 11 |
| 7 | Reglas de carga: fechas `AAAA` y `AAAA-MM`; qué `id_company` usar para empresas nuevas; quién deduplica `CatalogCompany`; "nativo"→C2; formato de entrega (SQL o CSV) | Las restricciones `NOT NULL` y de tipos del esquema (DUMP:2090–2104) | Pasos 8 y 14 |
| 8 | Quién corre la producción: la PC del estudiante o su infraestructura con su clave. Si no hay créditos ni PC personal, si correrían el pipeline local como CLI | Privacidad y operación | Paso 13 y el plan sin créditos |
| 9 | Si integrarán el código | Licencias: AGPL, GPL y umbrales de ingresos | Paso 7 y la elección del front-end |
| 10 | Acceso a los 4,237 archivos de CV solo para correr el triage local | Saber la mezcla real de formatos y el costo | Paso 13 |
| 11 | Confirmar cómo se capturó `ProfileExperience`. RESCAN:4–5 ya dice que resumeToJSON la generó y la truncó entre 2024-06 y 2026-10 (primero a 255 caracteres y después a ~500 o ~252 más "..."). Falta saber si aplicó otras transformaciones | Saber qué tan buena es la base como referencia | Pasos 10 y 15 |
| 12 | Qué es "Jev", si "Mark it down" es MarkItDown o Marker y a qué se refieren con "OCR y sus costos". Confirmar que "Comparte APT" quiere decir API (hipótesis: la clave o los créditos) | Peticiones del 13/10 y del 21/10 | Sección 5 |
| 13 | Si se puede usar, compartir o publicar el corpus anonimizado (clase, tesis, repositorio) | La revisión de fugas en los 22 no basta para publicar: son el conjunto de desarrollo | Paso 7 (salida B) y la publicación |
| 14 | Qué campos necesitan cargar: el esquema v3 completo o uno reducido (experiencia, educación e idiomas) | El v3 cuesta 3 veces lo de la v2 ($0.0061 contra $0.0020 por CV, CR:43) y mete más datos personales en las salidas. La tesis solo necesita experiencia, educación e idiomas | Pasos 11 y 13 y el esquema de la ruta local |

### Con el usuario y el director

| # | Decisión | Opciones |
|---|---|---|
| 1 | Fecha de entrega de la clase | Plan completo (~33–48 días) o corte mínimo (~3 semanas) |
| 2 | Qué se entrega para la clase | Solo documentar la ruta API, o la cascada de reglas + LLM local de la propuesta (recomendado: la cascada, con la API como brazo de comparación) |
| 3 | MVP de la tesis | Solo la base y las notas de reclutadores (`Activity`), que ya suben la cobertura de texto a 1,554 perfiles (34.8 %, TESIS:25), con los PDFs como extensión en la semana 14 o después (TESIS:45, 49). O con los PDFs desde el piloto. Las notas bajan la urgencia de la corrida de PDFs |
| 4 | Alcance del esquema (producción y ruta local) | Reducido: experiencia, educación e idiomas; menos costo y menos datos personales; ~23–29 h de GPU en la ruta local. O completo: el v3, que cuesta 3 veces lo de la v2 por CV y en la ruta local tarda ~40–60 h (estimado). Depende también de la pregunta 14 |
| 5 | Fecha límite de la compuerta | Fecha a partir de la cual la ruta local pasa a ser el extractor del corpus si no hay créditos |
| 6 | Descargas | Tesseract/ocrmypdf, RapidOCR, MarkItDown, llama.cpp y GGUF de 5.7–9.5 GB. Una por una, con permiso, instaladas fuera de AppData |
| 7 | Revisión de la clave | Quién la hace y cuándo (unos 2 días). Es el paso que más incertidumbre quita |
| 8 | Cifras de la propuesta | Pasar a 396 perfiles; 477 truncadas como cota superior, con su regla y su universo, en lugar de 148; 3,841 (PROP:19) contra 4,071 sin experiencia escrita (TESIS:24), que usan definiciones distintas; 57 personas contra 58 postulaciones; 41 contra 42 con texto. Confirmar en el notebook que las generó |
| 9 | Licencia de Kaggle | Confirmar la del Resume Dataset (Bhawal, 2021) antes de publicar la evaluación y el apartado |
| 10 | Si Necodex niega los créditos y el procesamiento en la PC personal | Entregar el pipeline local como CLI para que Necodex lo corra en su infraestructura (recomendado), o cerrar la clase solo con Kaggle |