# Experimento 21: reglas aprendidas con un CRF

Corte al 7 de diciembre de 2026 · Experimento 21 de `AVANCES.md`

**Pregunta:** las reglas de la experiencia (`extraccion/reglas.py`) son umbrales y léxicos escritos a mano. ¿Qué pasa si esas decisiones se **aprenden** de ejemplos, con un modelo clásico de PLN, en lugar de escribirlas? Era el paso 3 de `EXPERIMENTO_REGLAS.md` §6 y la sugerencia del asesor: comparar reglas escritas a mano con reglas aprendidas.

Todo se hizo sin llamar a ninguna API. El código está en `extraccion/crf.py` (modelo), `extraccion/crf_eval.py` (evaluación) y `extraccion/crf_disenos.py` (diseños generados, segunda parte, §10).

---

## Resumen de la segunda parte: entrenar con diseños generados

La primera parte (abajo) terminó en que el CRF aprendió la plantilla de Kaggle y fuera de ella se cae. En la segunda (§10), el mismo HTML de Kaggle desarrollo se convirtió a PDF con otros diseños, sin perder las etiquetas, y se volvió a entrenar:

| | Reglas v3 | CRF solo originales | CRF con diseño aleatorio | LLM local | API (Haiku v3.3) |
|---|---|---|---|---|---|
| Desarrollo, validación cruzada: originales de Kaggle | 86.4 % | **91.8 %** | 88.7 % | — | — |
| Desarrollo, validación cruzada: plantillas apartadas (que ningún CRF vio) | **55.6 %** | 41.6 % | 55.2 % | — | — |
| Kaggle prueba (1,237 CVs, quinto uso) | 85.5 % | **91.8 %** | 88.2 % | — | — |
| Banco: dos columnas (10) | 83.7 % | 6.1 % | **93.9 %** | 91.8 % | 95.9 % |
| Banco: originales (20) | 89.7 % | 94.8 % | 96.9 % | 95.9 % | 97.9 % |
| Banco: traducidos al español (10) | 79.5 % | 81.8 % | 79.5 % | 90.9 % | 97.7 % |
| CVs reales, mitad de control (11, cuarto uso; acuerdo con la clave) | 18.8 % | 0.0 % | 4.0 % | 85.0 % | 91.9 % |

- **Seis plantillas fijas no bastan:** el CRF aprende esas seis y no generaliza a otra (43.4 % en las apartadas, casi lo mismo que sin diseños). **Un diseño aleatorio por documento sí generaliza:** 55.2 % en las apartadas, empatado con las reglas.
- **En el banco de dos columnas pasa de 6.1 % a 93.9 %**, por encima de las reglas (83.7 %) y del LLM local (91.8 %), en una plantilla de dos columnas que no está entre las generadas.
- **Cuesta 3 a 4 puntos en la plantilla de Kaggle** (88.2 % contra 91.8 % en prueba), y sigue arriba de las reglas.
- **En los CVs reales casi no mejora** (4.0 % de puestos completamente correctos en control, contra 18.8 % de las reglas): encuentra más puestos y acierta más cargos y empresas, pero los diseños reales siguen fuera de lo que se generó.

## Resumen de la primera parte

| | Reglas v3 (a mano) | CRF (aprendido) | LLM local | API (Haiku v3.3) |
|---|---|---|---|---|
| Kaggle desarrollo, validación cruzada (1,223 CVs) | 86.4 % | **91.8 %** | — | — |
| Kaggle prueba (1,237 CVs, cuarto uso) | 85.5 % | **91.8 %** | — | — |
| Banco: originales (20) | 89.7 % | 94.8 % | 95.9 % | 97.9 % |
| Banco: traducidos al español (10) | 79.5 % | 81.8 % | 90.9 % | 97.7 % |
| Banco: dos columnas (10) | 83.7 % | **6.1 %** | 91.8 % | 95.9 % |
| CVs reales, mitad de control (11, tercer uso; acuerdo con la clave) | 18.8 % | **0.0 %** | 85.0 % | 91.9 % |
| Segundos por CV (mediana, con la lectura del PDF) | 0.43 | 0.54 | 76 | 26 |

Puestos (experiencias) completamente correctos: cargo, inicio, fin y "actual" correctos, y la descripción al menos 90 % igual (en los CVs reales también la empresa).

**Conclusiones:**

- **En la plantilla con la que se entrenó, el CRF gana a las reglas escritas a mano:** 91.8 % contra 85.5 % en los 1,237 CVs de prueba, que no vio, y la misma cifra que en la validación cruzada de desarrollo. Con cargo estricto, 88.9 % contra 80.5 %. Las etiquetas salieron solas del HTML (98.4 % de las palabras alineadas), sin anotar nada a mano.
- **Lee español sin haber visto español:** en los 10 CVs traducidos del banco saca 81.8 % contra 79.5 % de las reglas. Sus rasgos no dependen del idioma (diseño de la página y léxicos bilingües).
- **Fuera de la plantilla de Kaggle se cae:** 6.1 % en dos columnas y 0 % en los CVs reales, donde encuentra solo un tercio de los puestos. Aprendió las marcas de una sola plantilla: entre sus rasgos con más peso están el separador mal decodificado "ï¼​" entre la empresa y la ciudad y la coma suelta de "City , State" (§6).
- **La lección es la misma de la versión 3, pero al revés.** Las reglas a mano se sobreajustan a los CVs que se vieron al escribirlas; las aprendidas, a la única plantilla con que se entrenaron. Un modelo aprendido necesita ejemplos tan variados como los CVs donde se va a usar. Con Kaggle (una sola plantilla) no los hay; de ahí los siguientes pasos (§8): aumentar el entrenamiento con diseños generados desde el mismo HTML y medir en un conjunto externo con diseños variados (ResumeBench).

## 1. Cómo funciona

### 1.1 Etiquetas sin trabajo manual

Los PDFs de Kaggle salieron de un HTML que marca cada campo: `span.jobtitle`, `span.companyname`, `span.joblocation`, `span.jobdates`, `span.jobline` y `div.sectiontitle`. Las palabras del PDF, en el orden de lectura de las reglas (líneas y columnas de la versión 3), se alinean con las del HTML (`difflib` sobre palabras normalizadas), y cada una toma la etiqueta de su pareja:

| Etiqueta | Qué es | Palabras en desarrollo |
|---|---|---|
| PUESTO, EMPRESA, LUGAR, FECHAS | Los campos del encabezado de un puesto | 1.3 %, 1.8 %, 2.3 %, 2.1 % |
| PUESTO_INI, EMPRESA_INI, FECHAS_INI, LUGAR_INI | La primera palabra de cada puesto (el campo que va primero): marca dónde empieza | 8,379 puestos |
| DESC | Descripción | 61.1 % |
| SECCION | Encabezado de sección | 1.0 % |
| O | Lo demás | 29.5 % |

El inicio de cada puesto sale de los párrafos del HTML (un `div.paragraph` por puesto). Las palabras sin pareja (signos, basura de codificación) toman la etiqueta de sus vecinas si coinciden; un conector o una coma entre dos palabras de un mismo campo, en la misma línea, es de ese campo ("Jan 2015 **to** Current").

Se alinea el 98.4 % de las palabras con letras, en desarrollo y en prueba (`salidas/evaluacion/crf/etiquetas.md`).

### 1.2 Rasgos que no dependen del idioma

Solo hay etiquetas en inglés, y el modelo debe leer CVs en español. Por eso los rasgos no son las palabras, sino:

| Grupo | Rasgos |
|---|---|
| Palabra | Forma ("Xx", "d/d", "XX"), largo, mayúsculas, dígitos, signo; si está dentro de una fecha (gramática de fechas de `dates.py`, en los dos idiomas), si es mes, palabra de vigencia ("current", "actualidad") o conector; si está en el léxico bilingüe de cargos de las reglas o es una pista de empresa ("Grupo", "S.A.", "Inc."); si es parte de un "Ciudad, Estado" |
| Posición | Lugar en la línea (primera, segunda, última), antes, dentro o después de las fechas de la línea, si hay un hueco grande antes (celda de una tabla), tercio de la página |
| Línea | Tamaño de letra relativo al cuerpo, negritas, número de palabras, viñeta, punto final, mayúsculas, si es solo fechas o un rango, si es un encabezado del léxico, si tiene cargo, empresa o lugar, barra lateral |
| Vecindad | Sangría respecto al margen de la sección y a la línea anterior y siguiente; espacio arriba y abajo respecto al normal; si la línea anterior o siguiente tiene fechas o viñeta; si la siguiente empieza con minúscula; los rasgos de las dos palabras de cada lado |

Las pistas de empresa no incluyen "company" ni "name": Kaggle siempre escribe "Company Name", y el modelo aprendería el marcador. La palabra misma solo entra en la variante `seccion_palabras`, para comparar.

### 1.3 El modelo y los puestos

Un **CRF lineal** (campos aleatorios condicionales, `python-crfsuite`, L-BFGS con regularización L1 y L2) etiqueta la secuencia de palabras: la etiqueta de cada palabra depende de sus rasgos y de la etiqueta anterior. Es el modelo clásico para etiquetar secuencias (entidades nombradas, partes de la oración) antes de las redes neuronales. El modelo final pesa 55 KB y etiqueta un CV en milisegundos; casi todo el tiempo es leer el PDF.

Los puestos se arman de las etiquetas: un puesto empieza en una etiqueta de inicio (`*_INI`); por si el CRF no la pone, también cuando aparece un campo del encabezado después de una descripción o cuando vuelven a aparecer fechas. Si un puesto tiene dos tramos de cargo, el cargo es el que tiene más palabras del léxico de cargos y el otro pasa a empresa. Las fechas se normalizan con la misma gramática que las reglas, y la salida se puntúa con el mismo código y la misma limpieza que todas las rutas.

**Alcance:** en la variante principal (`seccion`), el CRF etiqueta solo las secciones de experiencia que detectan las reglas v3: reemplaza la extracción de los puestos, no la detección de secciones. La variante `documento` etiqueta todo el CV.

### 1.4 Cómo se usaron los datos

| Conjunto | Uso |
|---|---|
| Kaggle desarrollo (1,223) | Todas las decisiones, con validación cruzada de 5 particiones: cada CV lo etiqueta un modelo que no lo vio. El modelo final se entrena con los 1,223 |
| Kaggle prueba (1,237) | Se midió una vez, al final. Cuarto uso de la partición (antes: versiones 2 y 3 de la experiencia y el CV completo de las reglas) |
| Banco de prueba (40 PDFs con texto) | Se midió una vez, al final. El CRF no lo vio |
| CVs reales | Se midieron una vez, al final. El CRF no vio ninguno; la mitad de control tuvo aquí su tercer uso (antes: experiencia de la versión 3 y CV completo de las reglas) |

La variante principal se fijó antes de medir prueba, el banco y los CVs reales, por el requisito de leer inglés y español: sin la palabra misma, que solo puede aprender vocabulario en inglés.

## 2. Validación cruzada en Kaggle desarrollo

Las tres variantes, con los parámetros finales (c1 = 2.0, c2 = 0.2), contra las reglas v3 en los mismos 1,223 CVs:

| Métrica | Reglas v3 | CRF `seccion` (principal) | CRF `seccion_palabras` | CRF `documento` |
|---|---|---|---|---|
| **Puestos completamente correctos** | 86.4 % | **91.8 %** | 92.9 % | 88.7 % |
| Completamente correctos, con cargo estricto | 82.1 % | 89.2 % | 91.2 % | 85.8 % |
| Puestos: precisión | 94.4 % | 95.2 % | 95.2 % | 74.0 % |
| Puestos: exhaustividad | 95.2 % | 98.3 % | 98.5 % | 98.6 % |
| Cargo correcto (emparejados) | 98.0 % | 97.8 % | 99.1 % | 95.7 % |
| Inicio correcto | 99.6 % | 99.9 % | 99.8 % | 99.8 % |
| Similitud de descripción | 96.4 % | 98.3 % | 98.3 % | 96.0 % |
| CVs con todos sus puestos correctos | 70.9 % | 81.5 % | 84.4 % | 69.9 % |
| F1 por palabra: puesto / empresa / fechas | — | 97.3 / 98.0 / 99.7 % | 98.2 / 99.5 / 99.7 % | 95.5 / 90.6 / 98.4 % |
| F1 por palabra: inicio de puesto | — | 98.2 % | 98.6 % | 90.5 % |

Detalle en `salidas/evaluacion/crf/validacion.md`; las corridas anteriores (sin inicio de puesto y con otras regularizaciones), en los demás `validacion_*.md` de esa carpeta.

### 2.1 Decisiones que se tomaron aquí

| Decisión | Medida en desarrollo | Se quedó |
|---|---|---|
| Aprender el inicio de cada puesto (etiquetas `*_INI`) en lugar de decidirlo con una regla sobre las etiquetas | Completamente correctos de 90.5 % a 91.5 %; CVs con todos sus puestos correctos de 76.6 % a 80.6 % (c1 = 0.1) | Sí |
| Alcance: solo las secciones de experiencia de las reglas, o todo el documento | `documento` encuentra "puestos" en educación y otras secciones: precisión de puestos 73.6 % contra 95.0 % (c1 = 0.1) | `seccion` |
| Regularización (c1, con c2 = c1 / 10) | 0.02: 91.5 %; 0.1: 91.5 %; 0.5: 91.9 %; 1.0: 91.8 %; 2.0: 91.8 %. Empate (menos de medio punto); entre empates, la más regularizada, que debería generalizar mejor | c1 = 2.0 |
| La palabra misma como rasgo | +1.1 a +1.8 puntos en Kaggle, pero solo aprende palabras en inglés y los marcadores de Kaggle | No, por el requisito de leer español (se fijó antes de medir) |

### 2.2 Dónde gana el CRF

Primer error de cada puesto de la referencia en desarrollo (modelos de la validación cruzada, c1 = 0.1):

| Primer error | Reglas v3 | CRF |
|---|---|---|
| El CV no tiene sección de experiencia | 13 | 13 |
| La sección no tiene ningún puesto | 47 | 0 |
| El puesto no se encontró | 217 | 90 |
| Cargo incorrecto | 98 | 92 |
| Fechas incorrectas | 169 | 156 |
| Descripción menos de 90 % igual | 244 | 142 |
| **Completamente correcto** | **5,019** | **5,314** |

El CRF gana sobre todo en encontrar los puestos (90 sin encontrar contra 264) y en cortar bien la descripción (142 contra 244). Los 13 CVs sin sección son los mismos: el CRF usa las secciones de las reglas. Los puestos de más son casi los mismos (302 contra 326), sobre todo entradas con fechas y sin cargo de secciones que no son experiencia.

## 3. Kaggle prueba (1,237 CVs, cuarto uso)

| Métrica | Reglas v3 | CRF |
|---|---|---|
| **Puestos completamente correctos** | 85.5 % | **91.8 %** |
| Completamente correctos, con cargo estricto | 80.5 % | 88.9 % |
| Puestos: precisión | 94.9 % | 94.5 % |
| Puestos: exhaustividad | 95.7 % | 98.8 % |
| Cargo correcto (emparejados) | 97.7 % | 98.0 % |
| Similitud de descripción | 96.3 % | 98.6 % |
| CVs con todos sus puestos correctos | 67.3 % | 79.3 % |
| F1 por palabra: puesto / empresa / lugar / fechas / descripción | — | 97.8 / 97.4 / 99.3 / 99.7 / 99.6 % |
| F1 por palabra: inicio de puesto | — | 98.4 % |

Prueba queda igual que desarrollo (91.8 % en los dos): el CRF no se sobreajustó a desarrollo.

## 4. Banco de prueba: formatos y español

Contra el HTML de cada CV (exactitud). Los PDFs en español salen de su HTML traducido; el CRF solo vio CVs en inglés.

| Formato | Reglas v3 | CRF | LLM local | API (Haiku v3.3) |
|---|---|---|---|---|
| Originales (20) | 89.7 % | **94.8 %** | 95.9 % | 97.9 % |
| Español (10) | 79.5 % | **81.8 %** | 90.9 % | 97.7 % |
| Dos columnas (10) | 83.7 % | **6.1 %** | 91.8 % | 95.9 % |

- **Español:** el CRF encuentra más puestos (exhaustividad 97.7 % contra 93.2 %) y con fechas más correctas (inicio 96.7 % contra 90.0 %). Su punto débil es la descripción (similitud 92.0 %, igual que las reglas).
- **Dos columnas:** las fechas siguen bien (inicio 100 %), pero el cargo baja a 66.2 % y la descripción casi desaparece (similitud 14.5 %): el CRF etiqueta la descripción como O. En estos PDFs la experiencia está en la columna derecha, con renglones más cortos; es una combinación de rasgos que nunca vio, aunque no se aisló cuál de ellos la cambia.

Detalle en `salidas/evaluacion/crf/brazo_seccion.md`.

## 5. CVs reales (acuerdo con la clave de Opus)

| Métrica | Reglas v3 | CRF | LLM local | API (Haiku v3.3) |
|---|---|---|---|---|
| **Mitad de diseño (11; el CRF no la vio, las reglas v3 sí)** | | | | |
| Puestos encontrados | 84.1 % | 30.2 % | 96.8 % | 100.0 % |
| Completamente correcta | 43.4 % | 0.0 % | 50.8 % | 90.5 % |
| **Mitad de control (11; tercer uso)** | | | | |
| Puestos encontrados | 50.8 % | 33.3 % | 95.2 % | 98.4 % |
| Cargo correcto (emparejados) | 53.1 % | 23.8 % | 88.3 % | 98.4 % |
| Empresa correcta (emparejados) | 28.1 % | 0.0 % | 100.0 % | 100.0 % |
| Inicio correcto (emparejados) | 93.8 % | 90.5 % | 100.0 % | 100.0 % |
| Completamente correcta | 18.8 % | 0.0 % | 85.0 % | 91.9 % |
| **Los 19 con texto** | | | | |
| Puestos encontrados | 72.6 % | 34.2 % | 95.7 % | 99.1 % |
| Completamente correcta | 34.1 % | 0.0 % | 69.6 % | 90.5 % |

Para el CRF, las dos mitades son igual de nuevas (no vio ninguna), y quedan igual: encuentra un tercio de los puestos y ninguno completamente correcto. Las fechas que encuentra sí están bien (inicio 90.5 %); lo que no sabe es dónde están el cargo y la empresa en diseños que no son el de Kaggle, y la empresa nunca la vio escrita (en Kaggle siempre es "Company Name").

## 6. Por qué se cae fuera de Kaggle

Los rasgos con más peso del modelo final (pesos de `python-crfsuite`, de mayor a menor en valor absoluto):

| Peso | Rasgo | Etiqueta | Lectura |
|---|---|---|---|
| +6.4 | la palabra es una coma suelta | LUGAR | "City **,** State": en Kaggle la coma del lugar va separada por espacios |
| +6.1 | dentro de las fechas de la línea | FECHAS | General |
| +5.2 | forma del separador "ï¼​" | O | El separador mal decodificado de Kaggle entre la empresa y la ciudad |
| +4.6 | la palabra siguiente es "ï¼​" | EMPRESA | Lo que va antes de ese separador es la empresa |
| −4.0 / +3.6 | primera palabra de la línea | PUESTO / PUESTO_INI | Un cargo al inicio de la línea abre el puesto: en Kaggle el cargo es lo primero del encabezado |
| +3.8 | palabra del léxico de cargos | PUESTO | General y bilingüe |
| +3.8 | la línea es solo fechas | FECHAS_INI | General |

Dos de las pistas principales son artefactos de una plantilla: un carácter mal decodificado y la forma en que LiveCareer escribe el lugar. En un CV real no aparecen, y el modelo se queda sin ellas. Además nunca vio una empresa con nombre, una descripción en una columna angosta ni el cargo debajo de la empresa.

Es el mismo problema de fondo que el de las reglas: generalizar a diseños que no se vieron. Las reglas v3 lo resolvieron en parte viendo la forma de la mitad de diseño (43.4 % ahí contra 18.8 % en control); el CRF no tuvo ningún ejemplo fuera de Kaggle.

## 7. Salvedades

- **Kaggle es una sola plantilla.** El 91.8 % en prueba mide qué tan bien aprende la plantilla, no qué tan bien generaliza.
- **El banco en español también es la plantilla de Kaggle** (traducida con Haiku): mide el idioma, no el diseño.
- **Los CVs reales son acuerdo con una clave de Opus, sin revisión humana.** Con 0 % de completamente correctas, la conclusión no depende de la clave.
- **Kaggle prueba ya tiene cuatro usos y la mitad de control tres.** Una versión nueva del CRF medida en ellos tendría que reportarse así; para medir sin sesgo hacen falta datos nuevos.
- **La alineación no es perfecta:** 1.6 % de las palabras con letras no tienen pareja en el HTML, y algunos CVs alinean menos de 95 % (56 en desarrollo).

## 8. Siguientes pasos (de la primera parte)

1. **Diseños generados desde el mismo HTML** (hecho: §10). Los CVs de Kaggle desarrollo se pueden convertir a PDF con otras plantillas (dos columnas, barra lateral, fechas a la derecha, cargo debajo de la empresa, empresas con nombre en lugar de "Company Name", el separador y la coma normales) sin perder las etiquetas, porque salen del mismo HTML. Entrenar el CRF con esa variedad ataca justo lo que falló.
2. **Quitar los artefactos de la plantilla de los rasgos** (el separador mal decodificado) y normalizar la coma del lugar antes de calcular rasgos.
3. **Una prueba externa con diseños variados:** ResumeBench (Careerflow, Hugging Face, CC-BY-4.0) tiene CVs en PDF con verdad en JSON (puesto, empresa, años y descripción), con varias columnas, barras laterales, plantillas de Canva y LaTeX y escaneos. Solo 20 son públicos (los 300, por solicitud) y están en inglés. Mediría reglas, CRF y LLM con exactitud real fuera de Kaggle, sin gastar más los CVs reales.
4. **Combinar:** las fechas del CRF son confiables también en CVs reales (inicio 90.5 % en control); el CRF podría ser un componente dentro de las reglas en lugar de reemplazarlas.

## 9. Cómo reproducir

```bash
uv run python -m extraccion.crf_eval --etiquetas            # alinea los 2,484 PDFs con su HTML (~40 s)
uv run python -m extraccion.crf_eval --validacion           # validación cruzada de las tres variantes (~15 min)
uv run python -m extraccion.crf_eval --validacion seccion --c1 0.5 --c2 0.05   # otra regularización (~4 min)
uv run python -m extraccion.crf_eval --final seccion        # modelo final con todo desarrollo (~5 min)
uv run python -m extraccion.crf_eval --prueba seccion       # Kaggle prueba
uv run python -m extraccion.crf_eval --brazo seccion        # brazo crf: banco y CVs reales
```

Los modelos y las etiquetas quedan en `salidas/crf/`; los reportes (solo cifras agregadas), en `salidas/evaluacion/crf/`. Si cambia la alineación o las líneas de las reglas, hay que borrar `salidas/crf/etiquetas.json.gz`.

---

## 10. Segunda parte: entrenar con diseños generados desde el HTML

Corte al 7 de diciembre de 2026. Código en `extraccion/crf_disenos.py` (generar) y `extraccion/crf_eval.py` (`--disenos`, `--con-disenos`).

### 10.1 Cómo se generan

Cada campo de un puesto sigue en su `span` del HTML (`jobtitle`, `companyname`, `jobcity`, `jobstate`, `jobdates`, `jobline`), así que el HTML se puede rearmar con otro diseño y convertir a PDF (Edge sin interfaz) sin perder la referencia ni las etiquetas: las dos se vuelven a sacar del HTML rearmado, con el mismo código que para los originales. Solo se usó Kaggle **desarrollo**.

En cada documento se sortean la letra (nueve familias), el tamaño, el interlineado, los márgenes, el papel, el estilo de los títulos de sección, viñetas o párrafo en la descripción, el separador ("|", "·", "—", ",", "/"), el formato de las fechas en inglés o en español ("Jan 2015", "January 2015", "01/2015", "ene 2015", "Ene. 2015", "enero 2015") con su palabra de vigencia ("Present", "Actualidad"...) y su conector. "Company Name" se cambia por un nombre de empresa inventado (en inglés o en español: "Bluestone Logistics", "Grupo Altamira", "Navarro Seguros S.A. de C.V.") y "City , State" por una ciudad ("Monterrey, NL", "Austin, TX") el 85 % de las veces; el resto conserva el marcador. En los documentos "en español" (40 %) también se traducen los títulos de sección comunes. Las descripciones siguen en inglés: traducirlas pediría un LLM.

Dos maneras de variar el encabezado de cada puesto:

| | Qué es | Documentos |
|---|---|---|
| Plantillas fijas | Seis plantillas: `fechas_derecha` (cargo en negritas, fechas a la derecha, empresa y lugar debajo), `empresa_primero` (empresa y lugar a la derecha; debajo cargo en cursivas y fechas), `linea_unica` (todo en un renglón), `lateral_izq` (barra lateral izquierda; empresa, cargo debajo, fechas y lugar en gris), `lateral_der` (barra lateral derecha) y `fechas_izquierda` (fechas y lugar en una columna angosta a la izquierda). Dos al azar por CV | 2,446 |
| Diseño aleatorio | En cada documento se sortean el orden de los campos (empieza el cargo o la empresa), en qué renglón va cada uno, cuál va a la derecha, negritas, cursivas, mayúsculas, viñetas y si hay barra lateral (solo a la izquierda). Uno por CV | 1,223 |

El diseño aleatorio cubre las plantillas fijas vistas, pero **no** las dos apartadas (`lateral_der` y `fechas_izquierda`: nunca hay barra a la derecha ni fechas en su propia columna). La plantilla de dos columnas del banco de prueba (`kaggle_variants`) no se usó en ninguno: el banco sigue siendo un diseño que el CRF no vio.

### 10.2 Etiquetas

En los diseños, el PDF a veces se lee en otro orden que el HTML: una barra lateral se lee después de la columna principal, y un cargo largo baja al renglón de abajo mientras las fechas se quedan a su derecha. La primera alineación dejaba esos bloques sin pareja y luego les ponía la etiqueta de sus vecinas (toda la barra lateral como descripción) u O. Se agregó una segunda pasada que alinea entre sí las palabras sin pareja (`crf.align_moved`). En los diseños, el 99.5 % al 99.9 % de las palabras con letras queda alineado según la plantilla (`salidas/evaluacion/crf/disenos.md`). En los originales de Kaggle la segunda pasada cambia 13 etiquetas de 2 millones.

Al armar los puestos, un cargo (o una empresa) que sigue al principio del renglón de abajo, con las fechas en medio, se une al mismo tramo (`crf.jobs_from_labels`). Este cambio se aplica a todas las columnas CRF de esta parte, también a la de solo originales.

### 10.3 Validación cruzada en desarrollo

Las mismas 5 particiones que la primera parte. En cada una se entrenan tres modelos con los CVs de las otras cuatro: solo originales, originales más sus plantillas fijas vistas, y originales más su diseño aleatorio. Los tres y las reglas v3 etiquetan los CVs de la partición y sus diseños. Puestos completamente correctos:

| Grupo | Puestos | Reglas v3 | CRF solo originales | CRF plantillas fijas | CRF diseño aleatorio |
|---|---|---|---|---|---|
| Originales de Kaggle | 5,807 | 86.4 % | **91.8 %** | 88.7 % | 88.7 % |
| Plantillas fijas vistas | 7,542 | 77.2 % | 59.9 % | **89.8 %** | 84.8 % |
| Diseños aleatorios | 5,723 | 68.6 % | 33.1 % | 65.4 % | **81.1 %** |
| · con fechas y títulos en español | 2,290 | 66.3 % | 31.5 % | 64.1 % | **78.4 %** |
| **Plantillas apartadas** | 3,904 | **55.6 %** | 41.6 % | 43.4 % | 55.2 % |
| · `lateral_der` | 1,916 | 38.6 % | 30.9 % | **44.2 %** | 41.3 % |
| · `fechas_izquierda` | 1,988 | **71.9 %** | 51.9 % | 42.6 % | 68.6 % |

En las plantillas apartadas, el F1 por palabra del modelo con diseño aleatorio es de 90.2 % en el cargo, 91.6 % en la empresa y 95.2 % en el lugar, contra 78.9 %, 65.5 % y 71.8 % con plantillas fijas y 68.4 %, 14.1 % y 19.0 % con solo originales. Detalle en `salidas/evaluacion/crf/validacion_disenos.md`; la corrida con solo las plantillas fijas, en `validacion_disenos_fijas.md`.

**Lectura:**

- **Las plantillas fijas enseñan esas plantillas.** Con ellas el CRF gana 30 puntos en esos diseños, pero en uno nuevo queda casi igual que sin diseños (43.4 % contra 41.6 %). En `fechas_izquierda` incluso empeora: las reglas juntan en un renglón la columna de las fechas y la del cargo ("Oct 2016 - Current Engineering Lab Technician"), un orden que ninguna plantilla fija tenía, y el modelo etiqueta el cargo como empresa.
- **El diseño aleatorio sí generaliza:** en las plantillas apartadas sube a 55.2 %, empatado con las reglas (55.6 %), con cargos, empresas y lugares mucho mejor etiquetados. Es lo que se espera de aleatorizar el dominio: el modelo no puede apoyarse en un solo acomodo.
- **El costo es la plantilla de Kaggle:** de 91.8 % a 88.7 % en los originales, sobre todo en el cargo (97.8 % a 95.1 %).
- **Español:** en los diseños aleatorios con fechas y títulos en español, 78.4 % contra 66.3 % de las reglas.

**Decisión** (solo con desarrollo, antes de medir prueba, el banco y los CVs reales): el modelo final se entrena con los 1,223 CVs de desarrollo y su diseño aleatorio (`modelo_seccion_disenos`, brazo `crf_disenos`), porque es el que mejor generaliza a diseños nuevos. No se le agregaron las plantillas fijas: esa mezcla no se validó.

### 10.4 Kaggle prueba (quinto uso)

| Métrica | Reglas v3 | CRF solo originales | CRF con diseño aleatorio |
|---|---|---|---|
| **Puestos completamente correctos** | 85.5 % | **91.8 %** | 88.2 % |
| Completamente correctos, con cargo estricto | 80.5 % | 88.8 % | 83.7 % |
| Puestos: exhaustividad | 95.7 % | 98.8 % | 98.6 % |
| Cargo correcto (emparejados) | 97.7 % | 98.0 % | 94.6 % |
| Similitud de descripción | 96.3 % | 98.6 % | 97.9 % |
| CVs con todos sus puestos correctos | 67.3 % | 79.3 % | 69.8 % |

Igual que en desarrollo: unos 3.5 puntos menos que el modelo de solo originales en la plantilla de Kaggle, y arriba de las reglas. El de solo originales se volvió a medir junto, sin decidir nada con él.

### 10.5 Banco de prueba

| Formato | Reglas v3 | CRF solo originales | CRF con diseño aleatorio | LLM local | API (Haiku v3.3) |
|---|---|---|---|---|---|
| Originales (20) | 89.7 % | 94.8 % | **96.9 %** | 95.9 % | 97.9 % |
| Español (10) | 79.5 % | **81.8 %** | 79.5 % | 90.9 % | 97.7 % |
| Dos columnas (10) | 83.7 % | 6.1 % | **93.9 %** | 91.8 % | 95.9 % |

- **Dos columnas: de 6.1 % a 93.9 %.** El cargo pasa de 66.2 % a 97.5 % y la descripción de 14.5 % a 95.5 % de similitud. La plantilla de dos columnas del banco no se generó tal cual: tiene su propio CSS (un ancho y un color de barra que no están entre los sorteados) y conserva el encabezado de Kaggle ("Company Name － City , State") dentro de una columna angosta. El diseño aleatorio tiene barras a la izquierda, pero no esa combinación.
- **Español:** 79.5 % contra 81.8 % del modelo de solo originales; son 10 CVs y unos 44 puestos, así que la diferencia es un puesto. Las fechas mejoran (inicio 100 % contra 96.7 %) y el cargo baja (85.0 % contra 93.3 %).

Detalle en `salidas/evaluacion/crf/brazo_seccion_disenos.md`.

### 10.6 CVs reales (acuerdo con la clave de Opus)

| Métrica | Reglas v3 | CRF solo originales | CRF con diseño aleatorio | LLM local | API (Haiku v3.3) |
|---|---|---|---|---|---|
| **Mitad de diseño (11; ningún CRF la vio, las reglas v3 sí)** | | | | | |
| Puestos encontrados | 84.1 % | 30.2 % | 47.6 % | 96.8 % | 100.0 % |
| Completamente correcta | 43.4 % | 0.0 % | 10.0 % | 50.8 % | 90.5 % |
| **Mitad de control (11; cuarto uso)** | | | | | |
| Puestos encontrados | 50.8 % | 33.3 % | 39.7 % | 95.2 % | 98.4 % |
| Cargo correcto (emparejados) | 53.1 % | 23.8 % | 48.0 % | 88.3 % | 98.4 % |
| Empresa correcta (emparejados) | 28.1 % | 0.0 % | 24.0 % | 100.0 % | 100.0 % |
| Inicio correcto (emparejados) | 93.8 % | 90.5 % | 80.0 % | 100.0 % | 100.0 % |
| Completamente correcta | 18.8 % | 0.0 % | 4.0 % | 85.0 % | 91.9 % |
| **Los 19 con texto** | | | | | |
| Puestos encontrados | 72.6 % | 34.2 % | 47.0 % | 95.7 % | 99.1 % |
| Completamente correcta | 34.1 % | 0.0 % | 7.3 % | 69.6 % | 90.5 % |

Mejora en todo lo que dependía del diseño de Kaggle (cargo de 23.8 % a 48.0 %, empresa de 0 % a 24.0 % en control), pero sigue encontrando menos de la mitad de los puestos y casi ninguno completamente correcto. Las fechas empeoran (inicio de 90.5 % a 80.0 %). Los CVs reales tienen diseños y textos que los diseños generados no cubren: descripciones en español y sin viñetas, encabezados con otras palabras, tablas, puestos sin fechas. Además el CRF depende de las secciones de las reglas: lo que las reglas no reconocen como experiencia, el CRF no lo ve.

### 10.7 Salvedades

- **Los diseños generados son del mismo contenido que Kaggle:** mismos CVs en inglés, mismas descripciones, mismas secciones. Varían el diseño, no el texto. Las plantillas apartadas miden diseños nuevos con contenido conocido.
- **Las plantillas apartadas son solo dos**, y el diseño aleatorio se diseñó sabiendo cuáles eran (para excluirlas). Una tercera plantilla, pensada después, podría quedar dentro o fuera de lo que cubre el sorteo.
- **Kaggle prueba ya tiene cinco usos y la mitad de control cuatro.** Esta versión se reporta así.
- **El banco tiene 10 CVs por formato:** un puesto mueve unos 2 puntos.

### 10.8 Siguientes pasos

1. **Ver en la mitad de diseño qué tienen los CVs reales que el sorteo no cubre** (con conteos, posiciones y `reglas_reales.shape`, sin imprimir su texto) y agregarlo al diseño aleatorio: descripciones sin viñetas en una columna angosta, tablas, encabezados sin fechas. Se decide con desarrollo y la mitad de diseño, sin tocar control.
2. **Combinar con las reglas:** en la plantilla de Kaggle, el CRF de solo originales; en un diseño desconocido, el aleatorio o las reglas. Un selector por documento (por ejemplo, la confianza del CRF, que `python-crfsuite` da por secuencia) se puede validar en desarrollo con los mismos grupos de esta sección.
3. **ResumeBench** sigue siendo la prueba externa que falta (CVs en PDF con diseños variados y verdad en JSON).

### 10.9 Cómo reproducir

```bash
uv run python -m extraccion.crf_disenos --muestra 12        # 12 documentos para revisar los PDFs
uv run python -m extraccion.crf_disenos --generar           # 3,669 diseños: HTML, PDF, palabras, referencia y etiquetas (~10 min)
uv run python -m extraccion.crf_eval --disenos              # validación cruzada con plantillas apartadas (~35 min)
uv run python -m extraccion.crf_eval --final seccion --con-disenos    # modelo final con diseño aleatorio (~8 min)
uv run python -m extraccion.crf_eval --prueba seccion --con-disenos   # Kaggle prueba (quinto uso)
uv run python -m extraccion.crf_eval --brazo seccion --con-disenos    # brazos crf y crf_disenos: banco y CVs reales
```

Los diseños quedan en `salidas/crf/disenos/` (`html/`, `pdf/`, `cache/` y `etiquetas.json.gz`). La validación no vuelve a entrenar un modelo que ya existe: para volver a entrenarlo, hay que borrar su `salidas/crf/modelo_disenos_*.crfsuite`.
