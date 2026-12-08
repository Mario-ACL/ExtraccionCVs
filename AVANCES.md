# Avances del proyecto: de CV en PDF a datos estructurados con PLN

**Proyecto de la clase de Procesamiento de Lenguaje Natural** · Corte al 7 de diciembre de 2026
**Pregunta:** ¿qué tan bien se puede extraer, de forma automática y barata, la información de un CV en PDF (secciones, experiencia laboral, educación, idiomas, habilidades…) en CVs reales y variados?

---

## 1. Resumen

Se construyó un pipeline completo y un banco de pruebas, y se compararon **tres rutas de solución**:
1. **Reglas** (PLN tradicional, sin LLM);
2. **un LLM local** (Qwen3.5-9B en la GPU de la PC);
3. **un LLM por API** (Claude Haiku 5.5).

| | Reglas (sin LLM) | LLM local (Qwen3.5-9B) | LLM por API (Haiku 5.5, v3.3) |
|---|---|---|---|
| Kaggle, 40 PDFs digitales: puestos completamente correctos (exactitud real) | 80.0 % (v3: 85.8 %) | 93.7 % | **97.4 %** |
| Kaggle, los 60 archivos (incluye escaneos y fotos) | 52.2 % (v3: 56.0 %; sin OCR) | 92.4 % | **97.6 %** |
| 22 CVs reales: experiencias completamente correctas (acuerdo con la clave) | 4.3 % (v3: 34.1 %; 18.8 % en los 11 no vistos) | 67.8 % | **91.2 / 89.6 %** |
| 22 CVs reales: texto del CV capturado | 52.4 % (v3: 58.9 %) | 94.9 % | **96.9 %** |
| Segundos por CV (mediana) | **0.3** (v3: 0.4) | 76 | 26 |
| Costo por CV | **$0** | **$0** (GPU local) | $0.006 ($0.003 por lote) |
| ¿Los datos salen de la PC? | No | No | Sí (requiere autorización) |

![Kaggle por formato](docs/graficas/kaggle_por_formato.png)

**Conclusiones:**
- **El LLM por API es el más exacto en todos los formatos**, incluidos escaneos, fotos de celular, dos columnas y CVs en español. Es barato: unos $13 por lote para 4,236 CVs.
- **El LLM local de 9B queda cerca en CVs limpios** (93.7 % contra 97.4 %), pero se aleja en CVs reales (68 % contra ~90 %). Falla en separar puesto y empresa y en los diseños gráficos.
- **Las reglas son instantáneas y gratuitas.** Funcionan en la plantilla uniforme de Kaggle (80 %) y se sostienen en los 2,460 CVs de Kaggle que no se vieron al escribirlas (81 %, experimento 17). Con siete correcciones salidas del análisis de errores, la versión 2 llega a 85.1 % en la partición de prueba (experimento 18). En CVs reales, las versiones 1 y 2 se quedan en 4 %. La versión 3 (experimento 19), con 16 reglas salidas de la estructura de 11 CVs reales, sube a 18.8 % en los otros 11, que no se vieron: el triple, pero lejos de los LLM (85–92 %) en esos mismos CVs. No leen imágenes.
- **Las reglas también extraen el CV completo** (experimento 20): datos personales, contactos, resumen, educación, idiomas, habilidades, certificaciones y las demás listas, con el mismo esquema que los LLM.
  - En los 1,237 CVs de prueba de Kaggle: título 96 %, resumen 98 %, habilidades 90 %, educación 86 % y certificaciones 60 % (F1, contra el HTML).
  - En los 8 CVs reales con texto de la mitad de control, que no se vieron, se acercan a los LLM en lo que tiene forma fija: contactos 98 %, idiomas 100 %, nombre 88 %. Se quedan lejos en lo que depende del diseño: educación 59 % y certificaciones 35 %, contra 92–100 % y 67–75 % de los LLM.
- **Reglas aprendidas** (experimento 21): un CRF lineal que etiqueta cada palabra de la experiencia, entrenado con etiquetas sacadas solas del HTML de Kaggle y con rasgos que no dependen del idioma.
  - En la plantilla de Kaggle gana a las reglas escritas a mano: 91.8 % contra 85.5 % en los 1,237 CVs de prueba, y 81.8 % contra 79.5 % en los CVs traducidos al español, sin haber visto español.
  - Fuera de esa plantilla se cae: 6.1 % en dos columnas y 0 % en los CVs reales. Aprendió las marcas de la única plantilla que vio. Un modelo aprendido necesita ejemplos tan variados como los CVs donde se usa.
  - Entrenado además con un diseño aleatorio de cada CV de desarrollo, generado desde el mismo HTML (experimento 22), sube en dos columnas de 6.1 % a 93.9 % (reglas 83.7 %, LLM local 91.8 %) y baja en la plantilla de Kaggle de 91.8 % a 88.2 %. En los CVs reales apenas mejora (4 % completamente correctas en control, contra 18.8 % de las reglas).
- **Las cifras de los CVs reales son acuerdo con una clave hecha con Claude Opus 5.5, no exactitud real.** La clave no está revisada a mano. La exactitud real se midió en Kaggle, contra el HTML.

## 2. Qué se construyó

| Componente | Archivo | Qué hace |
|---|---|---|
| Muestra y referencias | `extraccion/sample.py` | Arma la muestra (22 CVs reales y 24 de Kaggle) y saca la referencia de Kaggle del HTML (secciones, puestos y fechas) |
| Texto del PDF | `extraccion/pdf_text.py` | Extrae y limpia el texto (Unicode, caracteres privados, `(cid:N)`, espacios) |
| Triage | `extraccion/triage.py` | Clasifica cada PDF: digital, escaneo o foto (va como imagen) o portafolio (solo las páginas del currículum) |
| Esquema | `extraccion/schema.py` | JSON de toda la información del CV (19 campos: datos personales, contactos, experiencia, educación, idiomas, habilidades, certificaciones, proyectos…) validado con Pydantic |
| Prompts | `extraccion/prompt.py` | Seis versiones (v1 a v3.3), de 2.5 a 19 mil caracteres, con contexto, etiquetas XML, reglas para casos difíciles, un ejemplo y una lista de revisión |
| Limpieza determinista | `extraccion/schema.py` (`clean_extraction`), `extraccion/dates.py` | Gramática de fechas en español e inglés; saca los complementos del puesto y la empresa; nombres de idiomas en español; avisos para revisión |
| Ruta de API | `extraccion/run.py`, `extraccion/batch.py`, `extraccion/arms.py` | Claude Haiku 5.5 con salida estructurada, en vivo o por lote |
| Ruta local | `extraccion/local_llm.py` | Qwen3.5-9B (con visión) en llama.cpp, en la RTX 5060 Ti; nada sale de la PC |
| Ruta de reglas | `extraccion/reglas.py` | Posición y estilo del texto, detector de columnas, léxico bilingüe de encabezados, rangos de fechas y patrones de línea. Versión 1 (`reglas`), versión 2 con siete correcciones (`reglas_v2`) y versión 3 con 16 más para CVs reales (`reglas_v3`) |
| Variantes de prueba | `extraccion/kaggle_variants.py` | 60 archivos en 5 formatos: original, traducido al español, escaneo, dos columnas y foto de celular, cada uno con su referencia exacta |
| Evaluación | `extraccion/score.py`, `extraccion/kaggle_report.py`, `extraccion/evaluate.py` | Emparejamiento difuso de puestos, exactitud por campo, "completamente correcta", cobertura del texto y fugas de identificadores |
| Evaluación de las reglas | `extraccion/reglas_kaggle.py`, `extraccion/reglas_ablacion.py`, `extraccion/reglas_mejoras.py`, `extraccion/reglas_reales.py`, `extraccion/reglas_lexico.py` | Las reglas en los 2,484 CVs de Kaggle (particiones de desarrollo y prueba), el primer error de cada puesto, la ablación de cada componente, el barrido de parámetros, cada corrección de las versiones 2 y 3 medida sola, los CVs reales en dos mitades (diseño y control) y el léxico de cargos aprendido de Kaggle |
| Reglas aprendidas | `extraccion/crf.py`, `extraccion/crf_eval.py`, `extraccion/crf_disenos.py` | Etiqueta cada palabra del PDF de Kaggle con el campo que marca su HTML (cargo, empresa, lugar, fechas, descripción, inicio de puesto), entrena un CRF lineal con rasgos de diseño y léxicos bilingües, y arma los puestos de sus etiquetas. `crf_disenos` rearma el HTML de desarrollo en otros diseños (plantillas fijas y un diseño aleatorio por CV) y los convierte a PDF sin perder las etiquetas |
| Gráficas | `extraccion/graficas.py` | Las figuras de este documento |
| Demostración | `demo_extraccion_cvs.ipynb`, `extraccion/demo.py` | Cuaderno que recorre los datos, la exploración, las tres rutas y los resultados, sin llamar a ninguna API |

## 3. Datos y cómo se mide

| Conjunto | Tamaño | Referencia | Qué mide |
|---|---|---|---|
| CVs reales (muestra entregada por Necodex) | 22: 18 digitales, 3 escaneos y 1 portafolio de diseño. Para la ruta de reglas, 11 de diseño y 11 de control | Una clave de respuestas hecha con Claude Opus 5.5 | **Acuerdo** con la clave, no exactitud real |
| Resume Dataset (Kaggle) | 20 CVs base → 60 archivos en 5 formatos | El HTML del que se generaron los PDFs | **Exactitud real** (puesto, fechas y descripción; la empresa es un marcador genérico) |
| Resume Dataset (Kaggle), completo | 2,484 CVs: 24 vistos, 1,223 de desarrollo y 1,237 de prueba | El HTML | Exactitud real de la ruta de reglas fuera de la muestra (experimento 17) |

- **Experiencia completamente correcta:** puesto, empresa, inicio, fin y "actual" correctos, y la descripción al menos 90 % igual a la de la referencia. Los puestos se emparejan con similitud difusa.
- **Cobertura:** proporción de las líneas del PDF que aparecen en algún campo de la extracción.
- **Privacidad:** en los resultados solo hay cifras agregadas y los CVs se nombran `nec_01`–`nec_22`. Los números de identificación oficial (CURP, RFC, NSS) nunca se copian: solo se anota el tipo, y ninguna ruta copió alguno.

## 4. Experimentos

| # | Experimento | Pregunta | Resultado | Decisión |
|---|---|---|---|---|
| 1 | v1: texto contra PDF | ¿Conviene mandar el texto extraído o el PDF al modelo? | El PDF gana: 82.3 % contra 72.6 % en CVs reales y 95.9 % contra 90.7 % en Kaggle, a casi el mismo costo | Mandar el PDF |
| 2 | v2: triage | ¿Qué hacer con los escaneos y los portafolios? | Mandar imágenes corrige los errores de la capa OCR ("Herrosilo" → "Hermosillo") y recortar el portafolio baja su entrada de 44K a 5K tokens | Triage por tipo de PDF |
| 3 | Consistencia (C) | ¿Qué tan estable es el modelo entre corridas idénticas? | 97–98 % de los campos iguales en 3 corridas, pero "completamente correcta" varía hasta 6 puntos (82.1 %–88.0 %) | Diferencias de menos de ~6 puntos no son concluyentes |
| 4 | Batch API (D) | ¿Sirve el procesamiento por lotes? | 22 de 22 en 3.2 minutos, a la mitad del precio | Lotes para volumen |
| 5 | Punteros (E) | ¿Ahorra pedir la descripción como rangos de líneas? | No: es neutro en costo y falla en dos columnas | Descartado |
| 6 | Empresas (G) | ¿Se pueden ligar las empresas a un catálogo? | 47 % ligadas, 37 % nuevas y 16 % ambiguas, por un catálogo duplicado | Deduplicar el catálogo antes |
| 7 | Educación e idiomas (H) | ¿Cuesta agregar más campos? | +18 % de costo, sin dañar la experiencia | Ampliar el esquema |
| 8 | v3: todo el CV | ¿Se puede extraer todo el CV? | La cobertura sube de 66 % a 96 %. Hubo que partir el esquema en 2 llamadas por el límite de gramática de la API | Esquema completo |
| 9 | v3.1–v3.3: ingeniería de prompts | ¿Mejoran las reglas explícitas para los casos difíciles? | En Kaggle todas quedan entre 97.6 % y 98.3 %. En CVs reales cada versión gana con la clave hecha con sus propias convenciones (§6) | v3.3 + limpieza en código |
| 10 | Limpieza en código | ¿Lo mecánico conviene resolverlo en código? | Equivale al esfuerzo alto: la v3.2 pasa de 85.6 % a 91.2 % | Adoptada para todas las rutas |
| 11 | Esfuerzo de razonamiento (bajo / medio / alto) | ¿Más razonamiento mejora? | No de forma consistente después de la v3.2, y cuesta 50 % más y tarda el doble | Esfuerzo bajo |
| 12 | Segunda pasada de revisión | ¿Revisar el borrador lo mejora? | Empeora: 79.2 % contra 84.6 % | Descartada |
| 13 | Formatos difíciles (Kaggle) | ¿Funciona en español, escaneos, dos columnas y fotos? | Con la API: 95.9 %–100 % por formato | Robusto |
| 14 | Ruta local | ¿Qué tan cerca queda un modelo de 9B en la PC? | 92.4 % en Kaggle y 67.8 % en CVs reales; 3 veces más lento que la API | Respaldo y comparación |
| 15 | Razonamiento local | ¿El modo "thinking" ayuda al modelo local? | No: igual exactitud, 3 veces más lento y un tercio de las corridas se queda sin tokens | Descartado |
| 16 | Ruta de reglas | ¿Qué tanto logra el PLN tradicional sin LLM? | 80.0 % en Kaggle digital y 4.3 % en CVs reales, en 0.3 s por CV | Línea base |
| 17 | Reglas en todo Kaggle y ablación | ¿El 80 % se sostiene en CVs no vistos? ¿Qué aporta cada regla? | 80.6 % (desarrollo) y 81.1 % (prueba) en 2,460 CVs no vistos. Lo que más aporta es la posición: el cargo arriba de las fechas (16.6 puntos), buscar solo en experiencia (9.3) y la sangría (5.6). Las principales causas de error son corregibles: encabezados falsos, líneas mezcladas y años dentro de oraciones | Ver `EXPERIMENTO_REGLAS.md` |
| 18 | Reglas, versión 2 | ¿Las correcciones del análisis de errores mejoran en CVs no vistos? | Siete reglas de una o dos líneas, cada una medida sola en desarrollo. En la partición de prueba, medida una vez: de 81.1 % a 85.1 % (con cargo estricto, de 69.7 % a 79.3 %). En el banco, de 80.0 % a 85.3 %; en CVs reales encuentra más puestos (54.8 % → 60.3 %) pero sigue en ~4 % completamente correctas | Versión 2 de las reglas (`reglas_v2`) |
| 19 | Reglas, versión 3 (CVs reales) | ¿Se pueden escribir reglas para los diseños reales sin leer los CVs y sin sobreajustar? | 16 reglas salidas de 11 CVs reales (mitad de diseño), analizados solo por la forma de sus líneas. Completamente correctas: de 2.2 % a 43.4 % en diseño y de 6.5 % a 18.8 % en la mitad de control, que no se vio (LLM local 85.0 %, API 91.9 %). Kaggle no empeora: 85.5 % en prueba | Versión 3 (`reglas_v3`). Ver `EXPERIMENTO_REGLAS.md` §5 |
| 20 | Reglas para el CV completo | ¿Hasta dónde llegan las reglas si extraen todo el CV, no solo la experiencia? | 47 componentes: 22 escritos con Kaggle (desarrollo) y 25 salidos de la forma de la mitad de diseño. Kaggle, prueba: título 96.4 %, resumen 97.8 %, habilidades 90.0 %, educación 85.6 %, idiomas 84.5 % y certificaciones 60.4 %. Mitad de control (8 CVs con texto): datos personales 85.0 %, contactos 97.8 %, idiomas 100 %, habilidades 77.7 %, educación 58.8 % y certificaciones 35.3 % (LLM: 92–100 % salvo certificaciones, 67–75 %) | Brazo `reglas_completo`. Ver `REGLAS_CV_COMPLETO.md` |
| 21 | Reglas aprendidas (CRF) | ¿Un modelo que aprende las decisiones de las reglas, en lugar de escribirlas, generaliza mejor? | Etiquetas de cada palabra sacadas del HTML de Kaggle (98.4 % alineadas), CRF lineal con rasgos de diseño y léxicos bilingües, sin la palabra misma. Kaggle prueba (cuarto uso): 91.8 % contra 85.5 % de las reglas v3. Banco: originales 94.8 % (reglas 89.7 %), español 81.8 % (79.5 %), dos columnas 6.1 % (83.7 %). CVs reales: 0 % completamente correctas en las dos mitades (control: tercer uso); encuentra un tercio de los puestos | Funciona en la plantilla que vio y no fuera de ella: hacen falta diseños variados para entrenar. Ver `EXPERIMENTO_CRF.md` |
| 22 | CRF con diseños generados | ¿Entrenar con otros diseños, generados desde el mismo HTML de Kaggle desarrollo, hace que el CRF generalice? | Seis plantillas fijas: en dos plantillas apartadas, 43.4 % (sin diseños, 41.6 %; reglas v3, 55.6 %): aprende las plantillas, no el diseño. Un diseño aleatorio por documento (orden de los campos, renglones, alineación, estilos, barra lateral, fechas y títulos en inglés o español): 55.2 % en las apartadas, y 88.7 % contra 91.8 % en los originales. Medido una vez con el diseño aleatorio: Kaggle prueba (quinto uso) 88.2 %; banco de dos columnas 93.9 % (antes 6.1 %; reglas 83.7 %); CVs reales, control (cuarto uso), 4.0 % completamente correctas (antes 0 %; reglas 18.8 %) | Brazo `crf_disenos` (diseño aleatorio). Generaliza a diseños nuevos con contenido de Kaggle, no todavía a los CVs reales. Ver `EXPERIMENTO_CRF.md` §10 |

## 5. Comparación de las tres rutas en CVs reales

![Necodex, tres rutas](docs/graficas/necodex_tres_rutas.png)

| Campo (acuerdo con la clave) | Reglas | Reglas v3 | LLM local | API (Haiku v3.3) |
|---|---|---|---|---|
| Puestos encontrados | 54.8 % | 67.5 % | 96.0 % | 99.2 % |
| Puesto correcto | 31.9 % | 67.1 % | 88.4 % | 96.8 % |
| Empresa correcta | 23.2 % | 44.7 % | 76.9 % | 97.6 % |
| Inicio correcto | 94.2 % | 95.3 % | 100 % | 100 % |
| Líneas de la descripción recuperadas | 77.2 % | 87.6 % | 93.6 % | 94.9 % |
| **Completamente correcta** | 4.3 % | 34.1 % | 67.8 % | 91.2 % |

La versión 3 de las reglas se escribió viendo la estructura de la mitad de estos CVs. En los 11 que no se vieron (mitad de control), sus experiencias completamente correctas son 18.8 %, contra 85.0 % del LLM local y 91.9 % de la API en esos mismos CVs (`EXPERIMENTO_REGLAS.md` §5.5).

![CVs reales por mitad](docs/graficas/reglas_reales_mitades.png)

**El resto del CV (experimento 20, `REGLAS_CV_COMPLETO.md`).** En los 19 CVs reales con texto, contra la misma clave:

| Campo (acuerdo con la clave, 19 CVs con texto) | Reglas | LLM local | API (Haiku v3.3) |
|---|---|---|---|
| Datos personales correctos (los 10 campos) | 88.4 % | 95.8 % | 97.4 % |
| Contactos F1 | 93.5 % | 99.1 % | 95.5 % |
| Resumen: similitud | 86.9 % | 100 % | 100 % |
| Educación F1 | 76.2 % | 94.4 % | 98.6 % |
| Idiomas F1 | 95.0 % | 95.5 % | 97.7 % |
| Habilidades F1 | 81.2 % | 90.9 % | 95.2 % |
| Certificaciones F1 | 64.7 % | 85.1 % | 88.0 % |

La mitad de estos CVs se usó para escribir parte de las reglas; en la otra mitad (8 con texto) las reglas bajan, sobre todo en educación (58.8 %) y certificaciones (35.3 %).

![CV completo en CVs reales: reglas contra LLM por campo, en cada mitad](docs/graficas/reglas_cv_completo.png)

**Errores típicos de cada ruta:**

- **Reglas:**
  - en CVs reales, cada diseño acomoda distinto el puesto, la empresa y las fechas, y las reglas confunden uno con otro. La versión 3 resuelve los diseños que vio (cargo debajo de las fechas, tablas, barras laterales), pero cada CV nuevo puede traer otro;
  - en la mitad de control, 18 de 63 puestos están fuera de su alcance: 9 en escaneos y 9 en secciones que no reconoce;
  - no detectan los puestos cuyas fechas tienen un formato no previsto;
  - no leen escaneos ni fotos.
- **LLM local:**
  - deja la ciudad pegada a la empresa ("ResultsCX-Hermosillo, Son.");
  - pone a la persona de contacto en lugar de la organización;
  - invierte puesto y empresa en los diseños gráficos;
  - en las fotos pierde fechas.
- **API:**
  - pocos casos de criterio: un bootcamp o un proyecto de investigación listados bajo "Experiencia" se quedan como experiencia;
  - "Fin de proyecto" se toma como puesto vigente.

## 6. Lo que se aprendió de la ingeniería de prompts

![Haiku por versión](docs/graficas/haiku_versiones.png)

- **Lo robusto:** pasar de pedir solo la experiencia a pedir todo el CV subió la cobertura del texto de 66 % a 97 %. En Kaggle, con su referencia independiente, todas las versiones del prompt rinden 97.6 %–98.3 % en todos los formatos.
- **Lo que depende de la clave:**
  - En CVs reales, el orden de las versiones del prompt cambia según la clave contra la que se miden. Con la clave v3.2, la v3.3 da 91 % contra 84 % de la v2; con la clave v3 se invierte (87 % contra 90 %).
  - Ni Opus coincide consigo mismo entre versiones del prompt: sus tres claves concuerdan solo 82–85 % entre sí.
  - Conclusión: buena parte de lo que se "ganó" en los campos de experiencia es alineación con convenciones (por ejemplo, si "Team Lead / QA" es uno o dos puestos), no exactitud demostrada.
- **Lo que no sirvió:** votar entre corridas, pedir la descripción como rangos de líneas, la segunda pasada y el esfuerzo alto.
- **Lo que sí sirvió:** resolver en código lo que es mecánico (fechas, complementos del nombre, nombres de idiomas). Vale lo mismo que el esfuerzo alto, sin costo, y aplica igual a cualquier ruta.

## 7. Costos y tiempos

![Segundos por CV](docs/graficas/segundos_por_cv.png)

| | Reglas | LLM local | Haiku v3.3 | Opus 5.5 (solo clave) |
|---|---|---|---|---|
| Tokens por CV (entrada / salida) | — | 11,200 / 3,000 | 30,400 / 6,200 | 29,700 / 5,600 |
| Costo por CV | $0 | $0 | $0.0061 ($0.003 por lote) | $0.23 |
| 4,236 CVs | Minutos | ~75–100 h de GPU | ~$13 por lote | ~$980 (no se usaría) |

**Gasto total de API del proyecto:** ≈ $20.40, de ellos $14.65 en las tres claves de Opus. La ruta local y las reglas no gastaron nada.

## 8. Avance contra los objetivos de la propuesta

| Objetivo (propuesta, sección 2.2) | Estado | Evidencia o pendiente |
|---|---|---|
| 1. Extraer el texto en orden de lectura, incluidas dos columnas, con OCR solo donde falte | **Parcial** | Detector de columnas en la ruta de reglas (81.6 % en dos columnas). El triage manda los escaneos como imagen a los LLM. Falta el OCR local y la revisión manual del orden de lectura |
| 2. Limpiar y anonimizar | **Parcial** | Limpieza de texto y detección de identificadores oficiales (ninguno se copia). Falta la anonimización de nombres, correos y teléfonos |
| 3. Segmentar en secciones | **Cumplido** | Las tres rutas: F1 de secciones de 69 % (reglas), 96 % (local) y 98 % (API) |
| 4. Estructurar la experiencia en JSON | **Cumplido** | Esquema validado, en las tres rutas, y además toda la información del CV (en la ruta de reglas desde el experimento 20) |
| 5. Almacenar y exportar | **Pendiente** | Hay JSON por CV; falta la base local (SQLite) |
| 6. Medir calidad y costo | **Cumplido, con salvedad** | Exactitud real en Kaggle; acuerdo con una clave de Opus en CVs reales; costo y tiempo por CV en todas las rutas |

## 9. Limitaciones

- **La clave de los CVs reales no está revisada a mano.** Las cifras de Necodex son acuerdo con Opus, no exactitud.
- **Muestras pequeñas:** 22 CVs reales y 10 archivos por formato en Kaggle (un puesto vale ~2 puntos por formato).
- **Sobreajuste:**
  - las reglas de los prompts v3.1–v3.3 y de la ruta de reglas se escribieron viendo errores en estos mismos CVs;
  - para la ruta de reglas ya hay un conjunto apartado: 81.1 % en 1,237 CVs de prueba de Kaggle, contra 84.5 % en los 20 originales del banco; 85.1 % con la versión 2 y 85.5 % con la 3 (`EXPERIMENTO_REGLAS.md`). Para los LLM falta;
  - la versión 3 de las reglas se diseñó con 11 CVs reales; la cifra sin sesgo es la de los otros 11 (18.8 %), que ya se usó una vez. Otra versión necesitaría CVs reales nuevos;
  - el CRF (experimento 21) se midió en Kaggle prueba (su cuarto uso) y en la mitad de control (su tercer uso), y el CRF con diseño aleatorio (experimento 22) en las dos otra vez (quinto y cuarto uso); otra versión medida ahí tendría que reportarse así;
  - las reglas del CV completo (experimento 20) se escribieron con la misma mitad de diseño, y la de control se midió una vez, al final (su segundo uso). Las certificaciones muestran el sobreajuste: 94.1 % en diseño contra 35.3 % en control. Además, 7 de los 25 componentes de esa ronda no ganan nada ni en diseño ni en Kaggle desarrollo (§6 de `REGLAS_CV_COMPLETO.md`): siguen encendidos porque control se midió con ellos.
- **La prueba del cargo acepta palabras de más** (compara conjuntos de palabras). Con un cargo estricto, las reglas bajan unos 10 puntos en Kaggle (versión 1: 69.7 % en prueba). Las cifras de los LLM usan la misma prueba generosa.
- **Kaggle es una sola plantilla.** Sus variantes en español se tradujeron con Haiku, así que su referencia tampoco es del todo independiente de Claude.

## 10. Próximos pasos

1. **Ruta de reglas (sugerencia del asesor):** las versiones 2 y 3, las reglas del CV completo, las reglas aprendidas con un CRF y su entrenamiento con diseños generados ya están hechos (experimentos 18 a 22). Siguen:
   - ver en la mitad de diseño qué tienen los CVs reales que el diseño aleatorio no cubre, y agregarlo al sorteo; o combinar el CRF con las reglas, eligiendo por documento (`EXPERIMENTO_CRF.md` §10.8);
   - una prueba externa con diseños variados y verdad en JSON: ResumeBench (Careerflow, en Hugging Face, CC-BY-4.0; 20 CVs públicos, en inglés), para medir reglas, CRF y LLM fuera de Kaggle sin gastar más los CVs reales;
   - más CVs reales etiquetados, para saber cuántos diseños distintos hay y medir sin sesgo;
   - OCR local, para los escaneos.
2. **Revisar la clave a mano.** Es el paso que más incertidumbre quita (~2 días); las hojas de revisión ya están listas.
3. **Conjunto de prueba apartado** para los LLM y, si es posible, CVs reales nuevos etiquetados a mano. Para las reglas ya está hecho en Kaggle.
4. **OCR local** (Tesseract o RapidOCR) para que las reglas y el LLM local lean escaneos y fotos, midiendo los errores de caracteres y palabras (CER/WER) contra el texto exacto de Kaggle.
5. **Cascada:** reglas para lo mecánico, el LLM local para todo lo demás y la API solo para los CVs con avisos o diseños gráficos. Combina el costo cero con la exactitud de la API.
6. **Mejorar la ruta local:**
   - varios CVs en paralelo en la GPU (~2 veces más rápido);
   - un modelo más grande que quepa en 16 GB.
7. **Anonimización** con expresiones regulares y reconocimiento de entidades (NER), evaluada a mano.
8. **Base local (SQLite).** El cuaderno de demostración ya está hecho: `demo_extraccion_cvs.ipynb`.

## 11. Cómo reproducir

Todo se puntúa sin llamar a ninguna API, con las respuestas guardadas en `salidas/` (excluida de git porque contiene datos de los CVs).

```bash
uv sync
uv run python -m extraccion.reglas                                   # ruta de reglas (segundos)
uv run python -m extraccion.local_llm --servidor                     # ruta local: servidor (dejarlo abierto)
uv run python -m extraccion.local_llm --brazo local --fuente todas   # ruta local: los 82 archivos (~2 h)
uv run python -m extraccion.score --brazos v2 v33 local reglas --dir-salida tres_rutas
uv run python -m extraccion.kaggle_report --brazos v33 local reglas --pareadas v33 reglas
uv run python -m extraccion.reglas_kaggle                            # reglas en los 2,484 CVs de Kaggle (~2 min)
uv run python -m extraccion.reglas_ablacion                          # ablación y barrido de parámetros (~5 min)
uv run python -m extraccion.reglas_mejoras                           # cada corrección de la versión 2, en desarrollo (~2 min)
uv run python -m extraccion.reglas_kaggle --version reglas_v2        # versión 2 en todo Kaggle
uv run python -m extraccion.reglas --version reglas_v2               # versión 2 en el banco y en los CVs reales
uv run python -m extraccion.reglas_mejoras --version reglas_v3       # cada corrección de la versión 3 (~7 min)
uv run python -m extraccion.reglas --version reglas_v3               # versión 3 en el banco y en los CVs reales
uv run python -m extraccion.reglas_reales --comparar                 # reglas contra LLM en cada mitad de los CVs reales
uv run python -m extraccion.reglas_kaggle --version reglas_v3        # versión 3 en todo Kaggle
uv run python -m extraccion.reglas_ejemplos                          # EJEMPLOS_REGLAS.md: cada regla en un CV de Kaggle
uv run python -m extraccion.reglas_completo                          # reglas del CV completo en el banco y los CVs reales
uv run python -m extraccion.reglas_completo_eval                     # CV completo: Kaggle (2,484), banco y CVs reales (~2 min)
uv run python -m extraccion.reglas_completo_eval --ablacion          # cada componente de la segunda ronda (~20 min)
uv run python -m extraccion.crf_eval --etiquetas                     # CRF: etiquetas de Kaggle desde el HTML (~40 s)
uv run python -m extraccion.crf_eval --validacion                    # CRF: validación cruzada en desarrollo (~15 min)
uv run python -m extraccion.crf_eval --final seccion                 # CRF: modelo final (~5 min)
uv run python -m extraccion.crf_eval --prueba seccion                # CRF en Kaggle prueba
uv run python -m extraccion.crf_eval --brazo seccion                 # CRF: banco y CVs reales
uv run python -m extraccion.crf_disenos --generar                    # CRF: diseños generados desde el HTML (~10 min)
uv run python -m extraccion.crf_eval --disenos                       # CRF: validación con plantillas apartadas (~35 min)
uv run python -m extraccion.crf_eval --final seccion --con-disenos   # CRF con diseño aleatorio: modelo final (~8 min)
uv run python -m extraccion.crf_eval --prueba seccion --con-disenos  # ... en Kaggle prueba
uv run python -m extraccion.crf_eval --brazo seccion --con-disenos   # ... banco y CVs reales (brazo crf_disenos)
uv run python -m extraccion.graficas
```

## Documentos de detalle

| Documento | Contenido |
|---|---|
| `propuesta_proyecto.md` | Propuesta original de la clase |
| `rutas_de_solucion.md` | Investigación de las cuatro rutas de solución |
| `EXPERIMENTO_V1.md`, `EXPERIMENTO_V2.md`, `EXPERIMENTOS_API.md` | Primeros experimentos con la API |
| `EXPERIMENTO_V3.md` | Extracción completa, ingeniería de prompts y formatos de Kaggle |
| `EXPERIMENTO_LOCAL.md` | Ruta local contra la API |
| `RESULTADOS_REGLAS_VS_LLM.md` | Las versiones 1, 2 y 3 de las reglas contra el LLM local y la API, solo en PDFs con texto: qué cambia entre versiones, Kaggle por formato, Kaggle completo, CVs reales por mitad, tiempo y costo |
| `EJEMPLOS_REGLAS.md` | Cada regla en un CV real de Kaggle: el fragmento exacto del PDF donde se necesita y donde falla, con lo que extraen las reglas sin y con ella |
| `REGLAS_CV_COMPLETO.md` | Reglas para todo el CV (experimento 20): cada componente con su ejemplo, Kaggle por partición, banco contra los LLM, CVs reales por mitad y ablación |
| `DECISIONES_REGLAS.md` | El orden en que se aplican las reglas (experiencia y resto del CV), un CV inventado con la regla que decidió cada campo, y qué tan explicables son |
| `EXPERIMENTO_CRF.md` | Reglas aprendidas (experimentos 21 y 22): etiquetas desde el HTML, rasgos, CRF, validación cruzada, Kaggle prueba, banco, CVs reales, por qué se cae fuera de Kaggle y el entrenamiento con diseños generados |
| `COMO_FUNCIONAN_LAS_REGLAS.md` | Cómo funciona la ruta de reglas, paso a paso, con ejemplos que se corrieron con el código |
| `EXPERIMENTO_REGLAS.md` | Ruta de reglas: generalización en todo Kaggle, análisis de errores, ablación, versión 2 y versión 3 para CVs reales |
| `RESULTADOS_TODOS.md` | Tabla de todos los experimentos |
| `PARAMETROS_Y_ESTADISTICAS.md` | Parámetros y estadísticas de cada etapa |
| `REVISION_RESULTADOS.md` | Revisión crítica de los resultados |
