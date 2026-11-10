# Propuesta de Proyecto: De CV en PDF a experiencia estructurada — extracción y segmentación con procesamiento de lenguaje natural

**Estudiante:** Mario Alejandro Castro Lerma · **Fecha:** octubre 2026
**Usuario de los datos:** Necodex (reclutamiento para clientes de EE. UU. y México)
**Relación con el trabajo terminal:** este proyecto produce el corpus estructurado que necesita el trabajo terminal *Matching de experiencia general en CVs*: el texto de cada CV separado por secciones y la experiencia laboral completa, entrada por entrada. La categorización de las experiencias se hará en el trabajo terminal, sobre este corpus.

---

## 1. Motivación y Planteamiento del Problema

El trabajo terminal busca ordenar a los aspirantes de Necodex según qué tan parecida es su experiencia a lo que pide una vacante. Para eso necesita las descripciones de lo que cada persona hizo en sus empleos anteriores, y en la base de datos actual casi no existen:

| Hecho (medido sobre el respaldo anonimizado de la base) | Valor |
|---|---:|
| Perfiles en el acervo | 4,467 |
| Perfiles con descripciones de experiencia útiles | 396 (8.9%) |
| Descripciones útiles / longitud típica | 1,495 / 169 caracteres |
| Descripciones cortadas en ~500 caracteres por el sistema de captura | 148 |
| Perfiles con CV en PDF **y sin ninguna experiencia útil en la base** | 3,841 |
| Personas contratadas u ofertadas / de ellas, sin experiencia escrita pero con CV | 57 / 16 |

Casi todo el acervo (4,047 perfiles) llegó en una importación masiva en septiembre de 2025 en la que solo se guardó la ruta donde se almacena el CV en PDF. Convertir esos PDFs en texto estructurado multiplicaría el número de candidatos que el trabajo terminal puede evaluar.

Desde el punto de vista de PLN:

- **Diseño libre.** Hay CVs de una y de dos columnas, con tablas, íconos o escaneados. Leer los caracteres en el orden en que están guardados mezcla columnas.
- **Secciones con nombres distintos.** "Experiencia profesional", "Trayectoria", "Work History"… o ningún título.
- **Estructura implícita.** Nada marca dónde termina un empleo y empieza el siguiente; hay que inferirlo de fechas y formato.
- **Bilingüismo.** El acervo mezcla español e inglés, a veces dentro del mismo CV. De las descripciones útiles en la base, 1,019 están en inglés y 443 en español.
- **Fechas y entidades sin formato estándar**, como "ene. 2020 – actualidad" o "01/2020 - Present".
- **Datos personales.** A diferencia de la base, los PDFs no están anonimizados.

**Planteamiento del problema.** ¿Cómo convertir, de forma eficiente y robusta, CVs en PDF heterogéneos y bilingües en registros estructurados de experiencia laboral (puesto, empresa, periodo, ubicación y descripción completa) y otros datos (idiomas, universidades, etc), separados por sección en el documento original?

---

## 2. Propósito y Alcance del Proyecto

### 2.1 Propósito General

Construir un *pipeline* de PLN que reciba CVs en PDF y entregue, para cada uno, su texto separado por secciones y su experiencia laboral estructurada en JSON, guardados en una base local consultable y listos para el trabajo terminal.

### 2.2 Objetivos Concretos

1. **Extraer** el texto de cada PDF en orden de lectura, incluidos los CVs de dos columnas, y aplicar OCR solo a los que no tengan capa de texto.
2. **Limpiar y anonimizar** el texto: normalizarlo, identificar el idioma de cada bloque y eliminar los datos personales.
3. **Segmentar** cada CV en secciones (Contacto, Perfil, Experiencia, Educación, Habilidades, Idiomas, Certificaciones, Proyectos, Otros)
4. **Estructurar** cada experiencia laboral en un esquema JSON (sección 3.2): puesto, empresa, fechas, ubicación y descripción completa.
5. **Almacenar** el resultado en una base local y exportarlo con el formato de la base del trabajo terminal.
6. **Medir** la calidad contra los datos que ya existen en la base y el costo de procesamiento por CV.

### 2.3 Alcance y Delimitación

**Incluye:**

- CVs en PDF, en español e inglés (digitales y, mediante OCR, escaneados).
- Extracción de texto, segmentación en secciones y estructuración de la experiencia laboral.
- Anonimización de datos personales antes de guardar cualquier texto derivado.
- Base local consultable y exportación para el trabajo terminal.


**Excluye:**

- **Categorizar las experiencias** (industria, función, tipo de proyecto): se hace en el trabajo terminal.
- Entrenar modelos propios que requerirían un conjunto grande anotado a mano.
- El *matching* candidato–vacante y cualquier decisión de contratación.

**Supuestos:**

- **Volumen de PDFs.** Depende de lo que entregue Necodex: hasta 4,236 PDFs. Ya han prometio una muestra util de estos PDFs pero la cantidad es desconocida.
- **Desarrollo antes de recibir los PDFs.** Se usa un corpus público de CVs extraido de Kaggle y estos provienen de una pagina con anotaciones en HTML.

---

## 3. Descripción y Armado del Corpus

### 3.1 Fuentes del Corpus

| Fuente | Contenido | Uso |
|---|---|---|
| **CVs en PDF de Necodex** | Hasta 4,236 CVs originales, sin anonimizar | Corpus principal |
| **Experiencias registradas en la base** (`ProfileExperience`) | 1,495 descripciones útiles de 458 perfiles | Referencia para evaluar la extraccion actual (Si nos entregan los CVs de las descripciones ya capturadas)|
| **Resume Dataset** (Bhawal, 2021) | 2,484 CVs de ejemplo en inglés, en PDF, todos con la misma plantilla. Cada PDF se generó desde el HTML del sitio original, y ese HTML marca las secciones, el puesto y las fechas | Desarrollo y depuración antes de recibir los PDFs reales; el HTML sirve como respuesta automática para medir secciones, puestos y fechas |

**Datos de referencia para evaluar.** No se construye un conjunto anotado formal. La evaluación usa tres referencias que ya existen o son baratas:

1. **Los registros de la base**, para los 458 perfiles: se compara cada experiencia extraída del PDF con su registro por empresa, puesto y fechas.
2. **El HTML del corpus público**, para medir secciones y campos de forma automática durante el desarrollo.
3. **Una revisión manual ligera** de algunos CVs de Necodex, elegidos para incluir CVs de dos columnas, escaneados y en con mezcla de idiomas.

### 3.2 Tratamiento y Preprocesamiento del Texto

El *pipeline* tiene seis pasos. Cada uno guarda su salida para poder revisarla y reprocesar solo lo que cambie.

1. **Extracción.** Se revisa si tiene capa de texto. Se extrae el texto junto con su posición, tamaño de fuente y negritas. El orden de lectura se reconstruye previniendo si es por columnas. Los PDFs sin capa de texto pasan por OCR.
2. **Limpieza.** Normalización Unicode, reparación de palabras cortadas al final de línea, unificación de viñetas y eliminación de encabezados y números de página repetidos.
3. **Anonimización.** Expresiones regulares para correos, teléfonos, URLs, CURP y RFC, más reconocimiento de entidades nombradas para nombres de personas y direcciones. Los datos se reemplazan por marcadores (`[NOMBRE]`, `[CORREO]`…). Los nombres de empresas se conservan porque el trabajo terminal los necesita.
4. **Secciones.** Cada línea se asigna a una sección con reglas que combinan:
   - un léxico bilingüe de encabezados;
   - rasgos de diseño (tamaño de fuente, negritas, mayúsculas), que en la literatura mejoran claramente la extracción de CVs en PDF 

   Las zonas que las reglas no logran clasificar se envían a un LLM local pequeño (7–8 mil millones de parámetros, cuantizado), que cabe en la GPU.
5. **Estructuración de experiencias.**  En cada entrada:
   - las fechas se extraen con expresiones regulares bilingües ("ene. 2020 – actualidad" → 2020-01 / actual)
   - el puesto y la empresa, con reglas o, si no alcanzan, con un LLM
   - la descripción del trabajo.
   - se repite hasta llegar a otra seccion del CV

**Eficiencia.** Cada paso usa primero lo más barato: OCR solo si hace falta, y reglas antes que el LLM. Así el LLM solo procesa los fragmentos ambiguos, no CVs completos, y se reporta qué fracción resuelve cada método.

### 3.3 Indexación y Almacenamiento Local

- **PDFs originales:** carpeta local excluida del control de versiones
- **JSON por CV:** la salida del esquema anterior, versionada por la versión del *pipeline* que la generó.
- **Base SQLite** (un solo archivo) con tablas estructuradas como actualmente lo tiene Necodex (Falto adjuntar)
- **Exportación:** la tabla `experiencia` se exporta a Parquet con las mismas columnas que `ProfileExperience`. Así en el trabajo terminal se puede unir con la base y si es posible completar las descripciones truncadas actuales.

---

## 4. Criterios de Evaluación

| Qué se evalúa | Cómo se mide | Referencia |
|---|---|---|
| Extracción de texto | Proporción de CVs con texto legible y en el orden de lectura correcto | Revisión manual de ~20 CVs |
| Secciones | Proporción de líneas en la sección correcta; reglas solas frente a reglas + LLM | HTML del corpus público y revisión manual |
| Experiencias | Proporción de las experiencias registradas en la base que se encuentran en los PDFs; coincidencia de puesto, empresa y fechas | Registros de la base (458 perfiles) |
| Descripciones | Cuántas de las 148 descripciones truncadas se completan y cuántos caracteres se ganan | Registros de la base |
| Anonimización | Datos personales que quedan sin detectar | Revisión manual |
| Eficiencia | Segundos por CV, fracción resuelta solo con reglas y llamadas al LLM | Todos los PDFs procesados |
| Aporte al trabajo terminal | Perfiles con experiencia útil (hoy 8.9%) y contratados u ofertados con texto (hoy 41 de 57), aumentar la cantidad de perfiles con descripciones de experiencias | Base completa |

---

## 5. Entregables Esperados

| Fase | Entregable |
|---|---|
| 0. Preparación | Corpus público descargado; muestra de PDFs acordada con Necodex |
| 1. Extracción | Texto de cada PDF en orden de lectura, con OCR para los escaneados |
| 2. Limpieza y anonimización | Texto limpio, con idioma por bloque y sin datos personales |
| 3. Secciones | Cada CV dividido en secciones (reglas + LLM local) |
| 4. Experiencias | Un JSON por CV con sus experiencias estructuradas |
| 5. Evaluación | Reporte breve con las métricas del proceso, errores típicos y tiempos |

Además:

- el código en Python, ejecutable de principio a fin y reproducible con un ambiente bloqueado (`uv`);
- un cuaderno de demostración que recibe un PDF y muestra sus secciones y experiencias;

---

## 6. Referencias

Bhawal, S. (2021). *Resume Dataset* [conjunto de datos]. Kaggle. https://www.kaggle.com/datasets/snehaanbhawal/resume-dataset

Chen, J., Gao, L. y Tang, Z. (2016). Information Extraction from Resume Documents in PDF Format. *IS&T International Symposium on Electronic Imaging: Document Recognition and Retrieval XXIII*. doi:10.2352/ISSN.2470-1173.2016.17.DRR-064

Honnibal, M., Montani, I., Van Landeghem, S. y Boyd, A. (2020). *spaCy: Industrial-strength Natural Language Processing in Python*. Zenodo. doi:10.5281/zenodo.1212303

Joulin, A., Grave, E., Bojanowski, P. y Mikolov, T. (2017). Bag of Tricks for Efficient Text Classification. *Proceedings of EACL 2017*, 427–431.

Lison, P., Pilán, I., Sánchez, D., Batet, M. y Øvrelid, L. (2021). Anonymisation Models for Text Data: State of the Art, Challenges and Future Directions. *Proceedings of ACL-IJCNLP 2021*, 4188–4203. doi:10.18653/v1/2021.acl-long.323

Robertson, S. y Zaragoza, H. (2009). The Probabilistic Relevance Framework: BM25 and Beyond. *Foundations and Trends in Information Retrieval*, 3(4), 333–389.

Smith, R. (2007). An Overview of the Tesseract OCR Engine. *Proceedings of ICDAR 2007*, 629–633.

Willard, B. T. y Louf, R. (2023). *Efficient Guided Generation for Large Language Models*. arXiv:2307.09702.

Yu, K., Guan, G. y Zhou, M. (2005). Resume Information Extraction with Cascaded Hybrid Model. *Proceedings of ACL 2005*, 499–506. doi:10.3115/1219840.1219902

Zhu, F., Yu, J., Chen, Z. et al. (2025). *Layout-Aware Parsing Meets Efficient LLMs: A Unified, Scalable Framework for Resume Information Extraction and Evaluation*. arXiv:2510.09722.

---

*Las cifras se calcularon directamente sobre el respaldo anonimizado de la base de Necodex (`NecodexCVs/anonymized_dump.sql`).*
