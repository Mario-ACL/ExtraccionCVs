# Experimento v3: toda la información del CV e ingeniería de prompts

**Fecha:** 24 de octubre de 2026 · **Muestra:** los 22 CVs de Necodex · **Modelo:** `claude-haiku-5-5`
**Base:** la v2 (`EXPERIMENTO_V2.md`) y los experimentos de `EXPERIMENTOS_API.md`. Misma entrada que la v2 (PDF con triage).

Dos objetivos:

1. Extraer **toda** la información del CV, no solo secciones y experiencia, en una forma que se pueda cargar a las tablas de Necodex.
2. Mejorar la calidad con **ingeniería de prompts**, medida contra una clave de respuestas, en todos los tipos de CV.

## Estado final: configuración de producción

| Pieza | Elección |
|---|---|
| Modelo | `claude-haiku-5-5`, esfuerzo **bajo** (brazo `v33`) |
| Entrada | PDF con triage de la v2 (imágenes para escaneos y fotos, solo páginas del currículum para portafolios) |
| Prompt | **v3.3** (`SYSTEM_PROMPT_V33` en `extraccion/prompt.py`) |
| Salida | Esquema completo en dos llamadas (trayectoria y perfil), con salida estructurada |
| Limpieza en código | `clean_extraction` en `extraccion/schema.py`: complementos fuera del puesto y la empresa, habilidades sin repetir y avisos para revisión |
| Vía | Batch API: unos $0.003 por CV, unos $13 para los 4,236 CVs con PDF de Necodex |

| Prueba | v2 (antes) | **v3.3, esfuerzo bajo (producción)** |
|---|---|---|
| 22 CVs reales de Necodex: experiencias completamente correctas, contra la clave de Opus v3.2, con la misma limpieza | 83.9 % | **91.2 % y 89.6 %** (dos corridas). Con otras claves la diferencia cambia o se invierte (sección 6): es acuerdo con la clave, no exactitud demostrada |
| 22 CVs reales de Necodex: cobertura del texto del PDF | 66 % | **96–97 %** (el techo de la clave es 97 %) |
| 60 archivos de Kaggle en 5 formatos: puestos completamente correctos, contra el HTML | — | **97.6 %** (de 95.9 % a 100 % según el formato) |
| Costo por CV en vivo (USD) | 0.0020 | 0.0061 |

La historia de cómo se llegó aquí está en las secciones 2 a 6; los resultados finales, en la sección 6.

---

## 1. Esquema completo (`extraccion/schema.py`, `OUTPUT_SCHEMA_FULL`)

| Parte del JSON | Tabla de Necodex | Notas |
|---|---|---|
| `datos_personales`: nombre, apellidos, fecha de nacimiento, género | `Profile` | El género solo si el CV lo declara; nunca se deduce del nombre ni de la foto |
| `contactos` (tipo + valor) | `ProfileContactInformation` | Los tipos corresponden a `CatalogContactType` (Email, Phone, Linkedin, Github, Portfolio…) |
| `resumen`, `anios_experiencia_texto`, `expectativa_salarial`, `salario_actual`, `disponibilidad_reubicacion` | `ProfileRecruitment` (`executive_summary`, `experience_years`, `expected_salary`, `current_salary`, `mobility`) | Se copian como texto; la conversión a número se hace al exportar |
| `experiencias` (+ `tipo`, `modalidad`, `descripcion_compartida`) | `ProfileExperience` | La empresa se liga a `CatalogCompany` (experimento G) |
| `educacion` (+ `estado`, `descripcion`) | `ProfileEducation` | Institución → `CatalogSchool`, nivel → `CatalogAcademicLevel` |
| `idiomas` (nivel MCER) | `ProfileLanguage` | `CatalogLanguageProficiency` usa A1–C2; "nativo" se tendrá que mapear (por ejemplo, a C2) |
| `habilidades` (nombre, categoría, nivel como aparece) | `ProfileSkill` | Las categorías siguen `CatalogSkillCategory` más habilidades blandas |
| `certificaciones`, `proyectos`, `logros`, `publicaciones`, `referencias`, `intereses`, `otros` | Sin tabla | Se conservan en el JSON; `otros` recoge lo que no tiene campo propio, para no perder nada |

**Privacidad (decidido con Mario):**

- De los números de identificación oficial (CURP, RFC, NSS, INE, pasaporte) solo se anota el tipo, nunca el número.
- De las referencias se guarda el nombre, la relación y la empresa, sin teléfono ni correo.
- En las 22 respuestas de cada brazo no apareció ningún número con forma de CURP, RFC o NSS.

**Dos llamadas por CV.** El esquema completo excede el tamaño de gramática que acepta la salida estructurada ("The compiled grammar is too large"), aunque cada parte por separado sí compila. Cada CV se pide en dos partes con el mismo system prompt:

- **trayectoria:** idioma, secciones, experiencia, educación, certificaciones y proyectos;
- **perfil:** el resto.

Por eso la entrada se paga dos veces. Aun así, con Haiku cada CV cuesta medio centavo de dólar.

## 2. Prompt v3 (`extraccion/prompt.py`, `SYSTEM_PROMPT_V3`)

Técnicas aplicadas respecto al prompt de la v2:

- **Contexto y propósito:** para qué se usa la salida (la base de Necodex y la comparación con vacantes) y por qué todo se copia literal.
- **Instrucciones separadas con etiquetas XML** (`<contexto>`, `<como_leer_el_cv>`, `<experiencia_laboral>`…).
- **Procedimiento de lectura del diseño:** identificar columnas, barras laterales e íconos antes de extraer, para no mezclar columnas (el problema de `nec_03`).
- **Reglas explícitas para los casos difíciles vistos en v1 y v2:** ascensos con un solo rango de fechas, descripciones compartidas (`nec_11`), trabajo independiente, títulos seguidos de funciones y rangos abiertos.
- **Un ejemplo ficticio** que muestra esas reglas con su JSON esperado.
- **Lista de revisión antes de responder.**

## 3. Clave de respuestas (brazo `referencia`)

Sin una referencia no se puede saber si un cambio de prompt mejora o empeora. Por eso se corrió Claude Opus 5.5 (esfuerzo alto) con el mismo esquema sobre los 22 CVs. No se compara contra Haiku como opción de modelo; solo sirve de clave de respuestas. Queda además como activo para evaluar después, sin créditos, las rutas locales y tradicionales.

| Clave | Prompt | Costo | Uso |
|---|---|---|---|
| `referencia_v3` | v3 | $4.64 | La primera clave. Al compararla con la v3 salieron las reglas de la v3.1, pero aplica algunas de forma dispareja: separó "Team Lead / QA / Representative" en `nec_09` y dejó junto "Front-End Developer / Web Designer" en `nec_12` |
| `referencia_v31` | v3.1 | $4.91 | La segunda clave: aplica las reglas de la v3.1. Es la de las tablas de la sección 4 |
| **`referencia`** | v3.2 | $5.10 | **La clave vigente** (sección 6). La v3.3 solo agrega reglas que esta clave ya seguía |

Limitaciones:

- No es un estándar de oro: Opus también se equivoca. Por ejemplo, en `nec_14` la primera clave tomó el nombre de un proyecto de investigación ("Heat Islands") como puesto.
- **Falta revisarla a mano:**
  - `salidas/evaluacion/contra_referencia/revision_referencia.xlsx` (la clave vigente, una hoja por lista, con columna "correcto");
  - `salidas/evaluacion/referencia_vs_v33/revision_necodex.xlsx` (la experiencia de la clave junto a la de producción, con las diferencias marcadas).
- Las reglas de la v3.1 a la v3.3 salieron de comparar errores contra las claves en estos mismos 22 CVs. La mejora puede estar algo inflada; hay que confirmarla con CVs nuevos. Los 60 archivos de Kaggle, con su propia referencia, son una primera confirmación independiente.
- La clave sigue las convenciones de su prompt, así que en los casos de criterio favorece a los brazos de la v3.x frente a la v2.

**Métricas** (`extraccion/score.py`):

- por cada lista, precisión, exhaustividad y F1 al emparejar con la referencia, y exactitud campo por campo de lo emparejado;
- "experiencia completamente correcta": puesto, empresa, inicio, fin y actual correctos, y descripción al menos 90 % igual;
- **cobertura:** proporción de las líneas del texto digital del PDF que aparecen en algún campo (los 3 escaneos no cuentan).

## 4. Resultados

### Brazos

| Brazo | Prompt | Esfuerzo | Qué prueba |
|---|---|---|---|
| `v2` | v2 | bajo | La línea base (solo secciones y experiencia) |
| `v2_amplio` | v2 + educación e idiomas | bajo | El experimento H |
| `v3` | v3 | bajo | El prompt rediseñado y el esquema completo |
| `v3_medio` | v3 | medio | Más razonamiento |
| `v3_revision` | v3 | bajo | Una segunda pasada que recibe el CV y la respuesta de `v3` y la corrige |
| `v31`, `v31_rep2` | v3.1 | bajo | Las reglas nuevas; la repetición mide el ruido entre corridas |
| `v31_medio`, `v31_alto` | v3.1 | medio, alto | Las reglas nuevas con más razonamiento |

**Prompt v3.1** (`V31_CHANGES` en `extraccion/prompt.py`): reglas para los errores que dejó la v3 frente a la primera clave.

- Los complementos del puesto o de la empresa ("Controller (22 locations nationwide)", "Grupo Solana (Toyota dealers…)") no son parte del nombre: van a la ubicación o a la primera línea de la descripción.
- Varios cargos en una misma línea ("Team Lead / QA / Customer Service") son entradas separadas.
- Varios periodos de un mismo puesto son entradas separadas.
- El trabajo independiente pegado al cargo ("Arquitecta Independiente") va en la empresa.
- Fecha única: en un puesto es inicio y fin; en un estudio, solo fin.
- Un programa de formación con nombre de cargo va en certificaciones.
- Tabla explícita de niveles educativos ("high school" es bachillerato, no secundaria), y nivel deducido por la institución cuando falta el título.

### Puntaje contra la clave v3.1 (`referencia_v31`; `salidas/evaluacion/contra_referencia_v31/`)

| Métrica | v2 | v3 | v3_medio | v3_revision | v31 | v31_rep2 | v31_medio | v31_alto |
|---|---|---|---|---|---|---|---|---|
| Experiencias encontradas (exhaustividad) | 86.1 % | 85.4 % | 88.2 % | 87.5 % | 91.7 % | 93.1 % | 93.1 % | **93.8 %** |
| Experiencias: precisión | 98.4 % | 99.2 % | 99.2 % | 99.2 % | 99.2 % | 99.3 % | 97.8 % | 99.3 % |
| Puesto correcto | 79.8 % | 70.7 % | 77.2 % | 70.6 % | 84.8 % | 85.8 % | 86.6 % | **89.6 %** |
| Empresa correcta | 83.9 % | 82.1 % | 95.3 % | 74.6 % | 92.4 % | **97.0 %** | 96.3 % | 96.3 % |
| Inicio / fin / actual correctos | 100 / 100 / 100 % | 100 / 98 / 100 % | 100 / 100 / 100 % | 99 / 98 / 100 % | 100 / 100 / 100 % | 100 / 100 / 100 % | 100 / 100 / 100 % | 100 / 100 / 100 % |
| Líneas de descripción recuperadas | 88.7 % | 87.1 % | 90.1 % | 84.0 % | 92.6 % | 93.9 % | 93.6 % | **96.5 %** |
| **Experiencia completamente correcta** | 71.0 % | 63.4 % | 73.2 % | 54.8 % | 79.5 % | 83.6 % | 84.3 % | **87.4 %** |
| Educación: nivel correcto | — | 86.1 % | 88.9 % | 86.1 % | **97.2 %** | **97.2 %** | 94.4 % | 94.4 % |
| Idiomas F1 / nivel MCER | — | 100 / 88 % | 100 / 92 % | 100 / 88 % | 100 / 88 % | 100 / 92 % | 100 / 92 % | 100 / 92 % |
| Datos personales correctos | — | 97.7 % | 98.2 % | 96.4 % | 97.3 % | 95.5 % | 96.8 % | 97.3 % |
| Contactos F1 | — | 95.1 % | 93.5 % | 92.7 % | 95.1 % | 97.6 % | **98.4 %** | **98.4 %** |
| Habilidades F1 | — | 97.2 % | 95.3 % | 95.4 % | 96.8 % | 94.8 % | 96.4 % | **97.8 %** |
| **Cobertura del texto del PDF** (techo de la clave: 97.1 %) | 66.2 % | 96.1 % | 96.9 % | 95.5 % | 97.1 % | 96.0 % | 96.2 % | 96.8 % |
| Números de identificación copiados | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Costo por CV (USD) | 0.0020 | 0.0054 | 0.0068 | 0.0047 | 0.0059 | 0.0058 | 0.0069 | 0.0087 |
| Latencia por CV (s) | 9.6 | 21.7 | 32.1 | 12.4 | 23.8 | 22.8 | 31.1 | 44.2 |

`v2_amplio` queda casi igual que `v2` en experiencia. La tabla completa, con certificaciones, proyectos y las demás listas, está en `salidas/evaluacion/contra_referencia_v31/resumen.md`. El puntaje contra la primera clave (`referencia_v3`) está en `salidas/evaluacion/contra_referencia_v3/`. Las cifras de esta sección son las del 24 de octubre, sin la limpieza en código; puntuadas de nuevo con la misma limpieza para todos los brazos, cambian (ver "La comparación depende de la clave" en la sección 6).

### Qué se concluye

1. **La extracción completa funciona.** La v3 captura el 96–97 % del texto del PDF, igual que la clave, contra el 66 % de la v2, que solo pedía secciones y experiencia. Ningún brazo copió números de identificación oficial.
2. **El rediseño general del prompt (v3), por sí solo, no mejoró la experiencia laboral:** quedó igual o un poco peor que la v2 (63 % contra 71 % de experiencias completamente correctas). Su aporte fue la cobertura. Lo que mejoró la experiencia fueron las **reglas específicas de la v3.1**, sacadas de comparar errores contra la clave: de 71 % a 80–84 % con el mismo esfuerzo bajo.
3. **Ruido entre corridas:** `v31` y `v31_rep2` son la misma solicitud y difieren 4 puntos (79.5 % y 83.6 %). Diferencias menores a eso no son concluyentes.
4. **Más esfuerzo ayuda poco con la v3.1.** El esfuerzo alto llega a 87.4 % de experiencias completamente correctas, con el mejor puesto (89.6 %) y las descripciones más completas (96.5 %), pero cuesta 50 % más que el bajo y tarda el doble. El esfuerzo medio queda dentro del ruido del bajo. Con el prompt v3, en cambio, el esfuerzo medio sí ayudaba mucho (de 63 % a 73 %): las reglas explícitas sustituyen parte del razonamiento.
5. **La segunda pasada de revisión empeora.** `v3_revision` baja a 55 %: al "corregir" el borrador cambia puestos y empresas que estaban bien. No conviene.
6. **Lo que sigue fallando:**
   - complementos que Haiku todavía deja en el puesto ("(Part-time / Contract)");
   - "Arquitecta Independiente" sin separar, pese a que es el ejemplo literal del prompt;
   - un bootcamp que sigue entrando como experiencia;
   - la categoría de las habilidades (~88–91 %).

### Recomendación en ese momento (superada por la sección 6)

- **Prompt v3.1, Haiku 5.5, por la Batch API.**
  - Con esfuerzo **alto** para la mejor calidad: unos $0.0087 por CV en vivo, $0.0044 por lote; los 4,236 CVs con PDF de Necodex costarían unos $18.
  - O con esfuerzo **bajo** si el costo importa más: $0.0059 por CV en vivo, unos $12.5 por lote para todo.
- Antes de cargar a la base, revisar a mano la clave de respuestas y confirmar la mejora con CVs nuevos.

## 5. Prueba con Kaggle: CVs sencillos, en español y escaneados

> Esta sección es la primera versión de la prueba. Después se agregaron dos formatos (dos columnas y fotos) y se corrigió el parser de la referencia; los resultados vigentes están en la sección 6.

**Objetivo:** confirmar con Haiku, el modelo de producción, que la v3.1 funciona bien en CVs sencillos y bien estructurados, y que no pierde calidad con CVs en español ni escaneados.

**Muestra** (`extraccion/kaggle_variants.py`): 20 de los 24 CVs de Kaggle de la v1. Se excluyó `kag_fitness_12092347`, cuya referencia está incompleta. La referencia de cada CV sale de su HTML de LiveCareer, no de Opus.

- **Originales (20):** el PDF de Kaggle, en inglés.
- **Español (10, `kag_es_*`):**
  - el HTML se tradujo con Claude Haiku conservando etiquetas y clases, y se convirtió a PDF con Microsoft Edge sin interfaz;
  - la referencia sale del HTML traducido con el mismo parser;
  - las 10 traducciones conservaron la estructura (secciones, puestos y fechas) al primer intento. Costo: $0.04.
- **Escaneos (10, `kag_img_*`):**
  - cada página del PDF original se convirtió en una imagen tipo escaneo (gris, 150 ppp, ligeramente girada, con ruido y compresión JPEG) y se armó un PDF sin capa de texto;
  - el triage los mandó correctamente por la ruta de imágenes;
  - la referencia es la del original.

**Resultados** (Haiku 5.5, prompt v3.1; `salidas/evaluacion/kaggle_prueba/resumen.md`):

| Métrica | v31 original (20) | v31 español (10) | v31 escaneo (10) | v31_alto original (20) | v31_alto español (10) | v31_alto escaneo (10) |
|---|---|---|---|---|---|---|
| Secciones: precisión / exhaustividad | 97.7 / 100 % | 100 / 100 % | 98.5 / 100 % | 97.7 / 99.2 % | 100 / 100 % | 98.5 / 100 % |
| Puestos: exhaustividad | 99.0 % | 97.7 % | 100 % | 99.0 % | 97.7 % | 100 % |
| Puestos: precisión (sin contar cargos separados) | 99.0 % | 97.7 % | 100 % | 98.0 % | 97.7 % | 100 % |
| Cargos combinados separados | 1 | 1 | 1 | 5 | 1 | 3 |
| Puesto / inicio / fin correctos | 100 / 100 / 100 % | 100 / 100 / 100 % | 100 / 100 / 100 % | 100 / 100 / 100 % | 100 / 100 / 100 % | 100 / 100 / 100 % |
| Similitud de descripción | 100 % | 99.4 % | 99.6 % | 99.5 % | 100 % | 99.0 % |
| Cobertura del texto | 98.2 % | 99.1 % | 97.4 % | 98.0 % | 99.4 % | 99.4 % |
| Costo por CV (USD) | 0.0062 | 0.0070 | 0.0075 | 0.0106 | 0.0112 | 0.0108 |
| Latencia por CV (s) | 25 | 27 | 32 | 57 | 57 | 56 |

**Conclusiones:**

- En CVs sencillos la v3.1 con Haiku es prácticamente perfecta en experiencia: puestos, fechas y descripciones al 99–100 %, y cubre el 97–99 % del texto.
- **El español y los escaneos no le quitan calidad.** En la comparación pareada (cada variante contra su propio original), las métricas quedan iguales o con diferencias de un puesto. El escaneo cuesta ~20 % más, porque las imágenes pesan más tokens que el texto.
- Los pocos errores que quedan son de la referencia de Kaggle, no de Haiku:
  - en `kag_teacher_36206485` el HTML repite "to to to Current" y la referencia marca como no vigente un puesto actual;
  - en `kag_business-development_32385553` la referencia tiene un puesto sin título.
- **El esfuerzo alto no ayuda en CVs sencillos y separa de más.** Divide títulos con coma que son un solo cargo: "Vice President, Director of Client Services, Digital" queda como dos puestos. Además cuesta 70 % más y tarda el doble. Si se usa esfuerzo alto, conviene precisar la regla de cargos combinados para que solo separe roles distintos unidos con "/" o "y".

**Para producción con Haiku:**

- Esfuerzo **bajo** es suficiente en CVs sencillos: unos $0.003 por CV por lote.
- En los CVs reales y desordenados de Necodex, el esfuerzo alto dio unos 4–6 puntos más de experiencias completamente correctas (87.4 % contra 79.5–83.6 %), cerca del ruido entre corridas.
- Con la diferencia de costo tan baja (~$0.002 por CV por lote), la decisión depende de cuánto pesan esos puntos frente a la latencia y la separación de más.

## 6. v3.2 y v3.3: robustez en todos los tipos de CV

**Objetivo:** el mejor extractor posible con Haiku en cualquier tipo de CV. Para eso se revisaron todos los errores que quedaban, se agregaron formatos más difíciles a la prueba y se corrigió lo que fallaba con reglas en el prompt o, cuando la regla es mecánica, con código.

### Formatos de prueba (Kaggle, 60 archivos con referencia exacta)

`extraccion/kaggle_variants.py` arma, a partir de los mismos 20 CVs, estas variantes. Cada una usa la referencia de su fuente.

| Formato | Archivos | Cómo se hace |
|---|---|---|
| Original (inglés) | 20 | El PDF de Kaggle |
| Español | 10 | El HTML traducido con Haiku y convertido a PDF con Edge |
| Escaneo | 10 | Páginas como imagen gris, girada, con ruido y JPEG, sin capa de texto |
| Dos columnas | 10 (5 en inglés y 5 en español) | El HTML con habilidades, educación y otras secciones cortas en una barra lateral |
| Foto de celular | 10 (5 en inglés y 5 en español) | Páginas con perspectiva, luz dispareja, tono cálido, desenfoque y baja resolución, sin capa de texto |

### Qué se corrigió

**En el prompt v3.2** (`V32_BLOCKS`):

- **Cargos combinados: una entrada por periodo.** La regla de la v3.1 (separar los cargos de una misma línea) era ambigua: ni Opus ni Haiku la aplicaban igual. En Necodex juntaban "Webmaster & Web Developer"; en Kaggle separaban "Vice President, Director of Client Services". Ahora, varios cargos con un solo periodo son una sola entrada copiada tal cual, y solo se separan los puestos con fechas propias.
- **Complementos** de la empresa (intermediarios y clientes: "via eTouch Systems", "al servicio de SCT Sonora", "(Teleperformance)", personas de contacto) y del cargo (jornada, marca), con ejemplos.
- **Modalidad fuera de la ubicación** ("Remote in Mexico" es ubicación "Mexico", modalidad remoto).
- **El medio tiempo no es práctica**, y los cursos que la persona impartió no son sus certificaciones.
- **Niveles de idioma** en inglés y escala de LinkedIn ("Proficient" es C2, como en `CatalogLanguageProficiency`); con niveles distintos por habilidad, se usa el más bajo.
- **Bachillerato técnico** (CBTIS, CONALEP…) es bachillerato; carreras terciarias como "Analista de Sistemas" son técnico.
- **Definiciones de las 13 categorías de habilidades**, con ejemplos (las librerías de Android son móvil, Sass es frontend, REST es backend…).

**En el prompt v3.3** (`V33_CHANGES`):

- proyectos y bootcamps dentro de la sección de experiencia;
- rangos sin fecha de inicio;
- estado de los estudios con fecha de fin pasada;
- ejemplo de niveles de idioma por habilidad.

**En código** (`clean_extraction` en `extraccion/schema.py`, aplicado al interpretar la respuesta y al puntuar, igual para la clave):

- Con esfuerzo bajo, Haiku no aplicaba de forma pareja la regla de complementos, aunque el prompt tuviera el ejemplo literal. Como la regla es mecánica, se aplica en código:
  - un paréntesis al final del puesto o de la empresa;
  - lo que sigue a un guion con espacios en el puesto;
  - "al servicio de…" o "via…" en la empresa.

  Lo quitado pasa a la primera línea de la descripción.
- Habilidades sin repetir.
- Si una entrada es actual, su fin queda vacío.
- **Avisos para revisión** (`avisos` en cada respuesta), sin corregir, porque puede venir así en el CV: inicio posterior al fin (en `nec_06` el CV dice "19 de diciembre de 2013 – 1 de febrero del 2013") y experiencias sin puesto ni empresa.

**En la referencia de Kaggle** (`kaggle_reference` en `extraccion/sample.py`):

- Algunos HTML repiten el conector ("Nov 2003 to to to Apr 2004") y el parser tomaba "to" como fecha final. Afectaba 9 puestos de 2 CVs.
- Cuando en el PDF solo se ve una fecha, ahora se aplica la regla de fecha única del prompt.

### Resultados en Necodex (22 CVs reales, contra la clave v3.2; `salidas/evaluacion/contra_referencia/`)

Todos los brazos se puntúan con la misma limpieza en código. Desde el 26 de octubre, eso incluye la experiencia de la v2 (antes la v2 se puntuaba sin limpieza y quedaba en 74.2 %).

| Métrica | v2 | v31 | v31_alto | v32 | v32_rep2 | v32_alto | **v33** | **v33_rep2** | v33_alto |
|---|---|---|---|---|---|---|---|---|---|
| Experiencias F1 | 98.4 % | 97.3 % | 96.2 % | 98.0 % | 97.6 % | 99.2 % | 98.0 % | 98.4 % | 99.2 % |
| Puesto correcto | 91.1 % | 88.9 % | 88.1 % | 95.2 % | 95.2 % | 97.6 % | 96.8 % | 92.8 % | 96.0 % |
| Empresa correcta | 95.2 % | 94.4 % | 98.4 % | 98.4 % | 98.4 % | 98.4 % | 97.6 % | 98.4 % | 98.4 % |
| Líneas de descripción recuperadas | 91.4 % | 92.0 % | 95.7 % | 95.2 % | 92.0 % | 97.3 % | 94.9 % | 95.7 % | 95.2 % |
| **Experiencia completamente correcta** | 83.9 % | 81.0 % | 85.7 % | 91.2 % | 88.7 % | 91.3 % | **91.2 %** | **89.6 %** | 89.6 % |
| Educación: nivel correcto | — | 91.7 % | 94.4 % | 100 % | 97.2 % | 97.2 % | 100 % | 100 % | 100 % |
| Idioma: nivel MCER correcto | — | 92 % | 96 % | 96 % | 96 % | 100 % | 92 % | 100 % | 100 % |
| Habilidad: categoría correcta | — | 84.7 % | 83.2 % | 93.2 % | 90.9 % | 95.6 % | 90.3 % | 92.6 % | 95.7 % |
| Contactos F1 | — | 95.2 % | 98.4 % | 96.0 % | 95.2 % | 97.6 % | 95.2 % | 96.0 % | 99.2 % |
| Cobertura del texto del PDF | 66.2 % | 97.1 % | 96.8 % | 97.1 % | 97.1 % | 96.8 % | 96.9 % | 95.7 % | 97.0 % |
| Costo por CV (USD) | 0.0020 | 0.0059 | 0.0087 | 0.0061 | 0.0060 | 0.0093 | 0.0061 | 0.0059 | 0.0093 |
| Latencia por CV (s) | 9.6 | 23.8 | 44.2 | 22.5 | 21.9 | 45.7 | 22.1 | 20.5 | 45.5 |

- **La limpieza en código vale casi lo mismo que el esfuerzo alto.** Sin ella, la v3.2 con esfuerzo bajo daba 85.6 % y 83.1 %; con ella da 91.2 % y 88.7 %, igual que con esfuerzo alto (91.3 %). Se reproduce con `extraccion.score --sin-limpieza`, que escribe `salidas/evaluacion/contra_referencia_sin_limpieza/`. La v33 ya trae la limpieza aplicada al interpretar la respuesta, así que en ese modo no cambia.
- **La v3.3 queda igual que la v3.2 en Necodex**, dentro del ruido entre corridas (~2–3 puntos). Sus reglas nuevas casi no cambian lo que hace Haiku con esfuerzo bajo: sigue la sección del CV. Si un proyecto de investigación (`nec_14`) o un bootcamp (`nec_07`) aparecen bajo "Experiencia", los deja como experiencia. Son casos de criterio y la lectura de Haiku es defendible.
- **De la v2 a la producción, contra esta clave y con la misma limpieza:** de 84 % a ~90 % de experiencias completamente correctas. El texto del CV capturado pasa de 66 % a 97 %.

**La comparación depende de la clave.** Puntuadas igual, con la misma limpieza y contra las tres claves de Opus (26 de octubre), cada versión del prompt queda arriba con la clave hecha con sus propias convenciones. Experiencias completamente correctas:

| Clave | v2 | v31 (2 corridas) | v32 (2 corridas) | v33 (2 corridas) |
|---|---|---|---|---|
| `referencia_v3` (prompt v3) | 90.4 % | 93.1 / 90.0 % | 91.3 / 88.8 % | 86.5 / 81.7 % |
| `referencia_v31` (prompt v3.1) | 79.8 % | 83.3 / 88.8 % | 83.2 / 81.5 % | 80.0 / 78.4 % |
| `referencia` (prompt v3.2) | 83.9 % | 81.0 / 84.1 % | 91.2 / 88.7 % | 91.2 / 89.6 % |

Por eso, en los campos de experiencia, la mejora de la v3.1 a la v3.3 es sobre todo de alineación con las convenciones de la clave, no de exactitud demostrada. Lo que no depende de la clave sí se sostiene:
- la cobertura del texto (de 66 % a 97 %);
- la robustez por formato en Kaggle, contra el HTML;
- que ya no se separan de más los cargos combinados.

Para saber cuál versión es realmente más exacta hay que revisar la clave a mano (ver `REVISION_RESULTADOS.md`).

### Resultados en Kaggle (60 archivos, contra el HTML; `salidas/evaluacion/kaggle_prueba/`)

Puestos de la referencia encontrados con puesto, inicio, fin y actual correctos y la descripción al menos 90 % igual:

| Formato (archivos) | pdf (v1) | v31 | v31_alto | v32 | v32_alto | **v33** | v33_alto |
|---|---|---|---|---|---|---|---|
| Original en inglés (20) | 95.9 % | 99.0 % | 97.9 % | 97.9 % | 97.9 % | **97.9 %** | 97.9 % |
| Español (10) | — | 95.5 % | 97.7 % | 97.7 % | 97.7 % | **97.7 %** | 97.7 % |
| Escaneo (10) | — | 98.1 % | 98.1 % | 98.1 % | 98.1 % | **96.2 %** | 96.2 % |
| Dos columnas (10) | — | 93.9 % | 98.0 % | 95.9 % | 95.9 % | **95.9 %** | 98.0 % |
| Foto de celular (10) | — | 100 % | 100 % | 97.9 % | 100 % | **100 %** | 100 % |
| **Todos (60)** | 95.9 % | 97.6 % | 98.3 % | 97.6 % | 97.9 % | **97.6 %** | 97.9 % |
| Cargos combinados separados de más | 0 | 6 | 18 | 0 | 0 | **0** | 0 |
| Precisión de puestos | 99.0 % | 97.0 % | 92.6 % | 99.0 % | 98.3 % | **99.0 %** | 97.0 % |

- **Ningún formato baja de 95 %.** Fotos, escaneos y traducciones dan prácticamente lo mismo que el original. El costo sube con las imágenes: $0.0065 por CV en el original contra $0.0081 en escaneo y $0.0090 en foto.
- **La regla de una entrada por periodo eliminó la separación de más** de la v3.1: 18 puestos separados de más con esfuerzo alto y 6 con bajo, ahora 0.
- **Lo que queda son artefactos de la referencia**, no errores de Haiku: un "puesto" sin título, empresa ni descripción que solo es una línea de fechas suelta, y descripciones al 89 % de similitud por diferencias de formato. Los dos formatos con imágenes pierden un puesto cada uno en algunos CVs.

### Decisión para producción

- **Prompt v3.3 + limpieza en código + Haiku 5.5 con esfuerzo bajo + Batch API.**
- El esfuerzo alto no mejora de forma consistente (Necodex 89.6–91.3 %, Kaggle 97.9 %), cuesta 50 % más y tarda el doble.
- La v3.3 queda en lugar de la v3.2 porque agrega reglas que la clave ya seguía, sin costo extra.
- **Costo estimado para los 4,236 CVs con PDF de Necodex:** unos $26 en vivo o unos $13 por lote. Los escaneos y fotos cuestan entre 25 % y 40 % más que un PDF digital.

**Límites conocidos:**

- proyectos y bootcamps bajo "Experiencia" se quedan como experiencia;
- "Fin de proyecto" como fecha final se toma como puesto vigente en algunas corridas;
- la categoría de las habilidades (~90–93 %) y la lista "otros" (granularidad) son las partes menos estables;
- la mejora se midió en los mismos 22 CVs que guiaron las reglas: hay que confirmarla con CVs nuevos de Necodex.

### Costo total del 24 de octubre

| Concepto | Costo |
|---|---|
| Claves de respuestas (Opus 5.5: prompts v3, v3.1 y v3.2) | $14.65 |
| Haiku en Necodex (v3, v3_medio, v3_revision, v31 ×2, v31_medio, v31_alto, v32 ×2, v32_alto, v33 ×2, v33_alto) | $1.91 |
| Haiku en Kaggle (v31, v31_alto, v32, v32_alto, v33, v33_alto en 60 archivos) | $3.39 |
| Traducciones, pruebas de compilación y del lote | ≈ $0.06 |
| **Total** | **≈ $20.00** |

## 7. Cómo reproducirlo

**Producción** (prompt v3.3 con Haiku y esfuerzo bajo):

```bash
uv run python -m extraccion.run --brazo v33 --ejecutar                             # en vivo
uv run python -m extraccion.batch --brazo v33 --ejecutar --esperar                 # por lotes (la mitad del precio)
```

**Experimentos:**

```bash
uv run python -m extraccion.run --brazo referencia --max-costo 10 --ejecutar      # clave vigente (Opus 5.5, prompt v3.2)
uv run python -m extraccion.run --brazo referencia_v31 --max-costo 10 --ejecutar  # segunda clave (prompt v3.1)
uv run python -m extraccion.run --brazo referencia_v3 --max-costo 10 --ejecutar   # primera clave (prompt v3)
uv run python -m extraccion.run --brazo v3 --ejecutar
uv run python -m extraccion.run --brazo v3_medio --ejecutar
uv run python -m extraccion.run --brazo v3_revision --ejecutar                     # requiere v3
uv run python -m extraccion.run --brazo v31 --ejecutar
uv run python -m extraccion.run --brazo v31 --etiqueta v31_rep2 --ejecutar
uv run python -m extraccion.run --brazo v31_medio --ejecutar
uv run python -m extraccion.run --brazo v31_alto --ejecutar
for arm in v32 v32_alto v33 v33_alto; do uv run python -m extraccion.run --brazo $arm --ejecutar; done
uv run python -m extraccion.run --brazo v33 --etiqueta v33_rep2 --ejecutar
uv run python -m extraccion.score                                                  # puntaje contra la clave vigente
uv run python -m extraccion.score --referencia referencia_v31                      # contra la segunda clave
uv run python -m extraccion.evaluate --brazos referencia v33                       # hoja de revisión lado a lado
uv run python -m extraccion.kaggle_variants --ejecutar                             # Kaggle: los 5 formatos
for arm in v31 v31_alto v32 v32_alto v33 v33_alto; do uv run python -m extraccion.run --brazo $arm --fuente kaggle_prueba --ejecutar; done
uv run python -m extraccion.kaggle_report                                          # reporte de la prueba con Kaggle
```

`extraccion.sample` reescribe el manifiesto desde cero: si se vuelve a correr, hay que correr de nuevo `extraccion.kaggle_variants`. Las traducciones ya hechas se reutilizan.

En la Batch API cada CV va en dos solicitudes del lote, `<cv_id>__0` y `<cv_id>__1`.
