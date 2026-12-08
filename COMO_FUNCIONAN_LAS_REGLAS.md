# Cómo funcionan las reglas: extracción de experiencia sin LLM, con ejemplos

La ruta de reglas (`extraccion/reglas.py`) recibe un CV en PDF y devuelve sus secciones y sus puestos (cargo, empresa, ubicación, fechas y descripción) en el mismo JSON que las rutas con LLM. No usa ningún modelo: solo la **posición** y el **estilo** de cada palabra, **listas de palabras** y una **gramática de fechas**.

La idea central es una sola: **las fechas son el ancla.** Cada línea con un rango de fechas dentro de la sección de experiencia es un puesto. El cargo y la empresa se buscan en las líneas pegadas a esas fechas, y la descripción es lo que sigue hasta el siguiente puesto.

Todos los ejemplos de este documento son **inventados** o del **Resume Dataset de Kaggle** (público). Ninguno sale de los CVs reales de Necodex. Los resultados de cada ejemplo no están escritos a mano: salen de correr las funciones de `reglas.py` sobre esas entradas, con la versión que se indica.

**Contenido**
1. [El recorrido completo](#1-el-recorrido-completo)
2. [La entrada: del PDF a palabras y líneas](#2-la-entrada-del-pdf-a-palabras-y-líneas)
3. [Columnas](#3-columnas)
4. [Secciones](#4-secciones)
5. [Anclas: las fechas](#5-anclas-las-fechas)
6. [Las líneas del encabezado de cada puesto](#6-las-líneas-del-encabezado-de-cada-puesto)
7. [Cargo, empresa y lugar](#7-cargo-empresa-y-lugar)
8. [Fechas normalizadas y descripción](#8-fechas-normalizadas-y-descripción)
9. [Versiones y cómo se decide cada regla](#9-versiones-y-cómo-se-decide-cada-regla)
10. [Lo que las reglas no pueden hacer](#10-lo-que-las-reglas-no-pueden-hacer)
11. [Apéndice: todos los componentes y parámetros](#11-apéndice-todos-los-componentes-y-parámetros)

---

## 1. El recorrido completo

```
PDF
 │ 1. palabras con su posición, tamaño y negritas (pdfplumber)
 │ 2. columnas: si hay un canal vertical vacío, se lee columna por columna
 │ 3. líneas: palabras a la misma altura
 │ 4. secciones: una línea corta que coincide con el léxico de encabezados abre una sección
 │ 5. anclas: dentro de "experiencia", cada línea con fechas es un puesto
 │ 6. encabezado del puesto: las líneas cortas pegadas a las fechas
 │ 7. cargo, empresa y lugar: léxico de cargos, pistas de empresa y separadores
 │ 8. fechas normalizadas (AAAA-MM) y descripción (lo que sigue hasta el próximo puesto)
 ▼
JSON: {"secciones": [...], "experiencias": [{"puesto", "empresa", "ubicacion", "inicio", "fin", "actual", "descripcion"}]}
```

**Ejemplo A** (inventado). Así se ve la parte de experiencia del CV:

```
EXPERIENCIA LABORAL                                                  ← negritas, más grande
Analista de datos                                                    ← negritas
Grupo Delta S.A. de C.V. - Hermosillo, Sonora | Ene 2019 – Actualidad
    • Elaboré reportes semanales de ventas y márgenes por sucursal para la dirección comercial.
    • Automaticé la conciliación de inventarios entre el almacén central y las tiendas.
Practicante de sistemas
Universidad del Norte - Hermosillo, Sonora | Jun 2017 – Dic 2018
    • Soporte técnico a usuarios y mantenimiento de los equipos de cómputo del campus.
EDUCACIÓN
Ingeniería en Sistemas, Universidad del Norte | 2013 – 2018
```

Lo que hacen las reglas, paso a paso:

1. "EXPERIENCIA LABORAL" está en el léxico de encabezados: abre la sección de experiencia. "EDUCACIÓN" la cierra.
2. Dentro de experiencia hay dos líneas con fechas: son las anclas de dos puestos. La fecha de educación ("2013 – 2018") no cuenta, porque está fuera de experiencia.
3. Para cada ancla se juntan las líneas cortas de alrededor: "Analista de datos" (arriba) y "Grupo Delta S.A. de C.V. - Hermosillo, Sonora" (lo que está antes de las fechas).
4. "Analista" está en el léxico de cargos, así que esa línea es el cargo. "Grupo Delta S.A. de C.V." tiene pistas de empresa ("Grupo", "S.A.", "de C.V."). El " - " separa la empresa del lugar.
5. Las viñetas siguientes son la descripción, hasta el siguiente puesto.

Resultado (igual en las versiones 1, 2 y 3):

```json
{"puesto": "Analista de datos", "empresa": "Grupo Delta S.A. de C.V.", "ubicacion": "Hermosillo, Sonora",
 "inicio": "2019-01", "fin": "", "actual": true,
 "descripcion": "Elaboré reportes semanales de ventas y márgenes por sucursal para la dirección comercial.\nAutomaticé la conciliación de inventarios entre el almacén central y las tiendas."}
{"puesto": "Practicante de sistemas", "empresa": "Universidad del Norte", "ubicacion": "Hermosillo, Sonora",
 "inicio": "2017-06", "fin": "2018-12", "actual": false,
 "descripcion": "Soporte técnico a usuarios y mantenimiento de los equipos de cómputo del campus."}
```

Las secciones siguientes explican cada paso y las reglas que se agregaron cuando un diseño no encajaba.

---

## 2. La entrada: del PDF a palabras y líneas

La ruta de reglas recibe el **archivo PDF**. No recibe texto plano ni imágenes: lo primero que hace es pedirle a pdfplumber **cada palabra con su caja, su fuente y su tamaño**, y todas las reglas trabajan sobre esas cajas. Es una diferencia importante con las rutas de LLM, que reciben el PDF completo, imágenes de las páginas o el texto limpio de `pdf_text.py`.

### 2.1 Herramientas

| Herramienta | Versión | Para qué la usa la ruta de reglas |
|---|---|---|
| **pdfplumber** | 0.11.10 | Abre el PDF, extrae las palabras con su posición, fuente y tamaño (`page.extract_words`) y, en el triage, el texto y los metadatos de cada página (`page.extract_text`, `pdf.metadata`) |
| **pdfminer.six** | 20260107 | La usa pdfplumber por dentro: interpreta el contenido del PDF y entrega cada carácter con su posición, su fuente y su tamaño |
| **rapidfuzz** | 3.14.6 | Similitud de caracteres (`fuzz.ratio`) entre una línea y el léxico de encabezados (§4) |
| **`extraccion/dates.py`** (propia) | — | Gramática de fechas en español e inglés, con expresiones regulares (§5.1) |
| **Biblioteca estándar de Python** | 3.14 | `re` (expresiones regulares: fechas, separadores, lugares), `unicodedata` (quitar acentos para comparar), `statistics.median` (tamaño de letra de una línea y del cuerpo del CV) |

Lo que la ruta de reglas **no** usa:
- **OCR.** No hay Tesseract ni otro lector de imágenes, así que un escaneo no tiene palabras.
- **pypdfium2.** El triage lo importa, pero solo para convertir páginas en imágenes para las rutas de LLM.
- **El texto limpio de `pdf_text.py`.** Es el que reciben los LLM, ya normalizado; las reglas leen las palabras crudas de pdfplumber.
- **Ningún modelo** entrenado ni de lenguaje.

### 2.2 Paso 0: el triage decide si hay texto

`extraccion/triage.py` abre el PDF con pdfplumber, saca el texto de cada página y revisa los metadatos. Si el PDF fue generado por ocrmypdf o Tesseract, o tiene menos de 100 caracteres por página (`IMAGE_ROUTE_MAX_CHARS_PER_PAGE`), se clasifica como imagen (`"ruta": "imagenes"`). En ese caso la ruta de reglas devuelve secciones y puestos vacíos, porque no tiene OCR. Cualquier otro PDF, incluidos los portafolios, pasa completo.

### 2.3 Paso 1: palabras con posición (`reglas.read_pages`)

Por cada página se llama a:

```python
page.extract_words(extra_attrs=["fontname", "size"], keep_blank_chars=False, use_text_flow=False)
```

**Cómo arma pdfplumber las palabras:**
1. pdfminer.six interpreta el contenido del PDF y da cada carácter con su caja, su fuente y su tamaño. Un PDF no guarda palabras ni renglones, solo caracteres colocados en coordenadas.
2. pdfplumber ordena los caracteres por posición, de arriba abajo y de izquierda a derecha (`use_text_flow=False`), no en el orden en que están escritos dentro del archivo.
3. Junta caracteres en una palabra mientras estén a menos de 3 puntos en horizontal y en vertical (sus tolerancias por omisión, `x_tolerance` y `y_tolerance`).
4. Corta la palabra en cada espacio (`keep_blank_chars=False`) y cuando cambia la fuente o el tamaño (`extra_attrs`). Por eso una palabra nunca mezcla negritas con letra normal.
5. Expande las ligaduras tipográficas ("ﬁ" → "fi").

**Ejemplo real** (Kaggle, `ACCOUNTANT/29456173.pdf`): 2 páginas de 595 puntos de ancho (tamaño A4), con 652 y 34 palabras. Las de la sección de experiencia:

```json
{"text": "Experience", "x0": 33.3,  "x1": 73.8,  "top": 176.0, "fontname": "QRAAAA+TimesNewRomanRegular", "size": 11.4}
{"text": "Accountant", "x0": 33.3,  "x1": 75.2,  "top": 188.0, "fontname": "QRAAAA+TimesNewRomanRegular", "size": 11.4}
{"text": "Aug",        "x0": 77.1,  "x1": 93.0,  "top": 188.0, ...}
{"text": "2014",       "x0": 94.5,  "x1": 114.0, "top": 188.0, ...}
{"text": "to",         "x0": 116.1, "x1": 123.6, "top": 188.0, ...}
{"text": "Current",    "x0": 125.7, "x1": 153.8, "top": 188.0, ...}
{"text": "Company",    "x0": 33.3,  "x1": 69.6,  "top": 200.0, ...}
...
{"text": "Analyze",    "x0": 57.3,  "x1": 86.5,  "top": 221.6, ...}
```

- `x0` y `x1`: bordes izquierdo y derecho de la palabra, en puntos (1/72 de pulgada) desde la izquierda de la página.
- `top`: distancia desde la parte de arriba de la página.
- `fontname`: la palabra va en negritas si el nombre de la fuente contiene "Bold" o "Black".
- `size`: tamaño de letra.

Esa lista de palabras por página, con el ancho de la página (`{"ancho": 595.0, "palabras": [...]}`), **es la entrada de las reglas**. Leer con pdfplumber es casi todo el tiempo de la ruta. En la evaluación de los 2,484 CVs de Kaggle, las palabras se leen una sola vez y se guardan en `salidas/reglas_kaggle/`; después, aplicar las reglas a todos toma unos 24 segundos.

### 2.4 Paso 2: columnas y líneas (`reglas.lines_of_pages`)

1. Se busca un canal vertical para separar columnas (§3). Este CV no tiene.
2. Las palabras cuya altura (`top`) difiere en menos de 3 puntos (`LINE_TOLERANCE`) forman una línea, ordenadas de izquierda a derecha.

Cada línea guarda su texto, su altura, sus palabras (la primera dice dónde empieza), su tamaño (la mediana de sus palabras) y si va en negritas (más de la mitad de sus palabras):

```json
{"texto": "Experience",                     "top": 176.0, "x0": 33.3, "tamano": 11.4, "negritas": false}
{"texto": "Accountant Aug 2014 to Current", "top": 188.0, "x0": 33.3, "tamano": 11.4, "negritas": false}
{"texto": "Company Name ï¼​ City , State",   "top": 200.0, "x0": 33.3, "tamano": 11.4, "negritas": false}
{"texto": "Analyze federal, state and private Â documents, including restricted…",    "top": 221.6, "x0": 57.3, ...}
{"texto": "Create financial models and analysis for all Â accounts within our department.", "top": 233.6, "x0": 57.3, ...}
```

Ahí ya están las señales que usan las reglas de las secciones siguientes:

| Línea | Señal | Qué deciden las reglas |
|---|---|---|
| "Experience" | Corta y está en el léxico | Abre la sección de experiencia (§4) |
| "Accountant Aug 2014 to Current" | Tiene un rango de fechas; antes de las fechas hay una palabra de cargo | Es el ancla de un puesto (§5) y "Accountant" es el cargo (§7) |
| "Company Name ï¼ City , State" | Corta, sin sangría, 12 puntos debajo de las fechas | Es parte del encabezado (§6): se parte en empresa y lugar (§7) |
| "Analyze federal, …" | Empieza en x = 57.3, 24 puntos a la derecha de la línea de fechas, y después de un espacio mayor (21.6 puntos contra 12) | Por la sangría ya es descripción (§6) |

Con esas líneas, `reglas.extract_pages` arma el puesto:

```json
{"puesto": "Accountant", "empresa": "Company Name", "ubicacion": "City , State",
 "fechas_texto": "Aug 2014 to Current", "inicio": "2014-08", "fin": "", "actual": true,
 "descripcion": "Analyze federal, state and private Â documents, including restricted and non-restricted grant contracts.\n..."}
```

### 2.5 Defectos de codificación

Como las reglas leen las palabras crudas, les llegan los defectos de codificación del PDF:
- en este CV, el guion ancho "－" sale como `ï¼​`;
- el espacio no separable sale como `Â`.

Las reglas tratan `ï¼` a propósito como separador entre empresa y lugar. La `Â` llega tal cual a la descripción: no baja la puntuación (la descripción sigue más de 90 % igual a la referencia), pero se ve en la salida. La ruta de LLM no tiene este problema porque recibe el texto limpio de `pdf_text.py`.

### 2.6 El flujo en código

```python
from extraccion import reglas
from extraccion.triage import triage

plan = triage(ruta_pdf)                   # pdfplumber: texto y metadatos -> "pdf", "portafolio" o "imagenes"
if plan["ruta"] == "imagenes":
    salida = {"idioma": "es", "secciones": [], "experiencias": []}   # sin OCR, no hay nada que leer
else:
    paginas = reglas.read_pages(ruta_pdf) # pdfplumber: palabras con x0, x1, top, fuente y tamaño
    salida = reglas.extract_pages(paginas)  # columnas y líneas (lines_of_pages), secciones, anclas, puestos
```

---

## 3. Columnas

Leer un CV de dos columnas renglón por renglón mezcla la barra lateral con el cuerpo. La regla busca un **canal**: una franja vertical, entre el 20 % y el 70 % del ancho de la página, que cruzan menos del **3 %** de las líneas (`GUTTER_MAX_SHARE`) y que deja al menos 15 % de las palabras de cada lado. Si existe, la página se lee así: primero las líneas que cruzan el canal (por ejemplo, el nombre a todo lo ancho), luego la columna izquierda y luego la derecha.

```
Nombre Apellido (cruza el canal: va primero)
───────────────────────────────────────────────
CONTACTO            │  EXPERIENCIA LABORAL
correo@ejemplo.com  │  Analista de datos
HABILIDADES         │  Grupo Delta | 2019 – 2021
Python, SQL         │  • Reportes semanales...
          canal ────┘
```

Sin el detector, las variantes de dos columnas del banco de prueba bajan de 81.6 % a 6.1 % de puestos correctos.

**Versión 3:**
- `columnas_por_documento`: un CV tiene las mismas columnas en todas sus páginas. Si en la página 2 el canal no se detecta por sí solo (por ejemplo, porque la barra lateral tiene menos del 15 % de las palabras de la página), se prueba el de la página 1, y se usa si ahí también está libre.
- `barra_lateral`: una columna de menos de un tercio de la página es una barra lateral. Sus encabezados abren secciones **solo dentro de la barra**. Sin esta regla, el "IDIOMAS" de la barra en la página 2 (que se lee antes que el cuerpo) cerraba la sección de experiencia, que seguía en el cuerpo.

---

## 4. Secciones

Una línea es **encabezado de sección** si:
- tiene a lo más 5 palabras (`MAX_HEADER_WORDS`) y ningún año;
- sin acentos, mayúsculas ni signos, se parece al menos 88 % (`HEADER_MATCH`, similitud de caracteres) a alguna de las **136 frases** del léxico bilingüe, repartidas en 9 tipos (contacto, perfil, experiencia, educación, habilidades, idiomas, certificaciones, proyectos y otros);
- o destaca por su estilo (mayúsculas, negritas o al menos 15 % más grande que el cuerpo) y **empieza** con una frase del léxico (`encabezado_con_estilo`).

Todo lo que va antes del primer encabezado es la sección de contacto. **Los puestos solo se buscan dentro de las secciones de experiencia** (`solo_experiencia`): sin esta regla, las fechas de educación y de cursos se vuelven puestos falsos.

| Línea | Estilo | Versión 1 | Versión 2 | Versión 3 | Por qué |
|---|---|---|---|---|---|
| `EXPERIENCIA LABORAL` | negritas | experiencia | experiencia | experiencia | Frase exacta del léxico |
| `Experiencia Profesional:` | normal | experiencia | experiencia | experiencia | Los dos puntos no cuentan |
| `Work History` | normal | experiencia | experiencia | experiencia | El léxico es bilingüe |
| `Expreiencia laboral` | normal | experiencia | experiencia | experiencia | Similitud difusa: una errata no lo impide |
| `EXPERIENCIA LABORAL Y PROFESIONAL` | negritas | experiencia | experiencia | experiencia | Destaca y empieza con una frase del léxico |
| `Experiencia laboral y profesional` | normal | — | experiencia | experiencia | v2, `experiencia_por_nombre`: empieza con "experiencia" |
| `Teaching Experience` | normal | — | experiencia | experiencia | v2: termina con "experience" |
| `Habilidades técnicas` | normal | habilidades | habilidades | habilidades | Frase exacta del léxico |
| `project.` (último renglón de un párrafo) | normal | **proyectos (falso)** | — | — | v2, `encabezado_no_oracion`: termina en punto |
| `reduction.` | normal | **educacion (falso)** | — | — | La similitud difusa lo acercaba a "education" |
| `Accomplishments:` | normal | otros | otros | otros | Ver `subtitulos` abajo |

**Versión 2** (salen del análisis de errores en Kaggle):
- `encabezado_no_oracion`: un encabezado no termina en punto ni empieza con minúscula. En Kaggle, cuando un párrafo terminaba con una sola palabra en el último renglón ("project.", "reduction."), esa palabra se parecía a "Projects" o "Education" y cerraba la sección de experiencia. Esta regla sola ganó 117 puestos en desarrollo.
- `experiencia_por_nombre`: un encabezado que termina en "experience" (o empieza con "experiencia") es de experiencia: "Teaching Experience", "Experiencia docente".
- `subtitulos`: dentro de experiencia, un encabezado de otro tipo que termina en dos puntos ("Accomplishments:") y después del cual siguen más fechas de puestos es un subtítulo de la descripción, no una sección nueva.

---

## 5. Anclas: las fechas

### 5.1 La gramática de fechas

`dates.parse_range` lee el texto de fechas en español e inglés y dice qué papel tiene:

| Texto | Fechas | Papel | ¿Actual? |
|---|---|---|---|
| `ene. 2020 – actualidad` | 2020-01 | inicio | sí |
| `01/2020 - Present` | 2020-01 | inicio | sí |
| `Marzo 2018 a Diciembre 2019` | 2018-03, 2019-12 | rango | no |
| `2019 - 2021` | 2019, 2021 | rango | no |
| `jul – oct 1992` | 1992-07, 1992-10 | rango (el primer mes toma el año del segundo) | no |
| `2023 -` | 2023 | inicio (rango abierto) | sí |
| `- oct 2005` | 2005-10 | fin | no |
| `2021` | 2021 | única | no |
| `21 de diciembre de 2015 - 1 de febrero del 2016` | 2015-12, 2016-02 | rango | no |
| `desde los 18 años hasta la fecha` | — | no es fecha | |

### 5.2 Qué línea es ancla

Una línea es **ancla** (el inicio de un puesto) si:
- tiene un rango, un inicio o un fin de fechas, y a lo más **16 palabras** (`MAX_ANCHOR_WORDS`). Una línea más larga es casi siempre una oración de la descripción que menciona un año;
- o tiene una fecha sola y a lo más 6 palabras (`fecha_sola`: "Septiembre 2013" en su propia línea).

| Línea | Versión 1 | Versión 2 | Versión 3 |
|---|---|---|---|
| `Ene 2019 – Actualidad` | ancla | ancla | ancla |
| `Septiembre 2013` | ancla | ancla | ancla |
| `Analista de datos \| 2019 - 2021` | ancla | ancla | ancla |
| `Aumenté las ventas un 20 % en 2019.` | — | — | — (fecha sola en una línea de más de 6 palabras) |
| `• Logré una reducción de costos en 2019 y 2020` | **ancla (falsa)** | — | — |
| `Receptionist , 10/2004 to 08/2005 Company Name - City , State Received and screened…` (Kaggle) | — | **ancla** | ancla |
| `Sales Agent \| 05/19 – 03/21` | — | — | **ancla** |

**Versión 2:**
- `fecha_en_oracion`: si la palabra antes de la fecha es "en", "de", "in", "of", "for", "and", "durante"…, la fecha es parte de una oración. De 5,288 anclas buenas en Kaggle, solo una tenía una de esas palabras antes.
- `rango_partido`: un rango escrito en dos o tres líneas cortas se une en una: "October 2011" / "to" / "August 2015". Quitó 133 puestos inventados en Kaggle.
- `fecha_al_inicio`: una línea larga sí es ancla si el rango y el lugar del puesto están entre sus primeras palabras. Lo que sigue al lugar es el inicio de la descripción (el ejemplo de Kaggle de la tabla).

**Versión 3** (formatos de los CVs reales; van en `reglas.py` y no en `dates.py`, porque esa la comparten la limpieza de los LLM y la referencia de Kaggle):
- `anio_corto`: "05/19 – 03/21" se lee como 05/2019 – 03/2021, solo dentro de un rango (para no tocar teléfonos ni fracciones).
- `dia_del_mes`: en "21 de diciembre de 2015" el día es parte de la fecha. Antes, el "21" quedaba fuera de las fechas y terminaba como empresa.
- `fechas_entre_parentesis`: en "Grupo Delta (Ene 2019 – Actualidad)" los paréntesis son de las fechas. Antes quedaban "Grupo Delta (" y un ")" suelto como piezas del encabezado.
- `rango_en_tabla`: ver el ejemplo D.

**Ejemplo D** (inventado): una tabla con una columna de fechas, donde el rango queda partido en dos filas.

```
                     Experiencia Laboral
          2019-05 -        Supervisor de obra
          2021-03          Constructora Sol, Hermosillo
                           • Supervisión de cuadrillas.
                           • Control de avance semanal.
          2016-01 -        Residente de obra
          2019-04          Grupo Delta, Guaymas
                           • Estimaciones y bitácora.
```

Las reglas ven celdas: dos grupos de palabras en el mismo renglón separados por un hueco de más de 20 puntos (`CELL_GAP`). Si la primera celda de un renglón es el inicio de un rango ("2019-05 -"), la de abajo, a la misma altura horizontal, es otra fecha ("2021-03") y juntas forman un rango, se unen. El resto de cada renglón se queda donde estaba.

| | Versión 2 | Versión 3 |
|---|---|---|
| Puestos | 4 (cada fecha suelta es un puesto) | 2 |
| Primer puesto | cargo "Supervisor de obra", 2019-05 a 2019-05, sin descripción | cargo "Supervisor de obra", empresa "Constructora Sol", lugar "Hermosillo", 2019-05 a 2021-03, con su descripción |
| Segundo puesto | cargo "Constructora Sol, Hermosillo", 2021-03 a 2021-03 | cargo "Residente de obra", empresa "Grupo Delta", lugar "Guaymas", 2016-01 a 2019-04 |

---

## 6. Las líneas del encabezado de cada puesto

Para cada ancla se juntan las **piezas candidatas** a cargo, empresa y lugar:

```
  línea de arriba         ← si es una línea de encabezado y la línea de fechas no trae ya un cargo
  [antes] FECHAS [después] ← el texto de la misma línea, sin las fechas
  hasta 2 líneas de abajo ← mientras sean líneas de encabezado
```

Una **línea de encabezado** es corta: a lo más 10 palabras (16 si trae un separador como " - " o " | "). Además no tiene viñeta, ni fechas, ni sangría (no empieza más de 8 puntos a la derecha de la línea de fechas, `INDENT`), y no es una oración de 6 o más palabras que termina en punto.

En Kaggle, **buscar el cargo en la línea de arriba de las fechas** es el componente que más aporta: sin él se pierden 16.6 puntos. La sangría aporta 5.6.

**Versión 3:**

- `dos_lineas_arriba`: el encabezado puede ocupar **dos** líneas arriba de las fechas si están más juntas entre sí que con lo de arriba (proximidad: lo que va junto se escribe junto). En la descripción todos los renglones van a la misma distancia, así que un renglón de descripción no pasa.

  **Ejemplo C** (inventado; espacio vertical entre líneas a la izquierda):

  ```
          EXPERIENCE
  27 pt   Data Analyst                          ← más espacio arriba: aquí empieza el bloque
  17 pt   TIENDA SOL
  14 pt   05/2019 - 03/2021 Remote in Mexico    ← ancla
  13 pt   • Built the billing module in Python.
  ```

  | | Versiones 1 y 2 | Versión 3 |
  |---|---|---|
  | Cargo | "TIENDA SOL" | "Data Analyst" |
  | Empresa | "Remote in Mexico" | "TIENDA SOL" |
  | Descripción del primer puesto | incluye "Backend Developer", el cargo del puesto siguiente | solo sus viñetas |

- `parrafo_continua`: una línea de 5 o más palabras, sin pista de empresa ni "Ciudad, Estado", cuya siguiente empieza con minúscula es el inicio de un párrafo: ya es descripción.

  **Ejemplo E** (inventado):

  ```
  Despacho Arquitectónico Sol                       (negritas)
  2019 - 2021 Diseñadora de interiores              (negritas, ancla)
  Diseño de espacios comerciales, selección
  de materiales y trato con clientes y
  proveedores durante la obra.
  ```

  Las versiones 1 y 2 tomaban los dos primeros renglones del párrafo como líneas del encabezado (son cortos y sin viñeta), y la descripción quedaba en "proveedores durante la obra.". La versión 3 ve que "de materiales…" sigue en minúscula y deja el párrafo completo en la descripción.

- `celda_derecha`: una celda corta (hasta tres palabras, sin dígitos ni palabras de cargo) alineada a la derecha al final de una línea del encabezado es el lugar o la modalidad, no parte del cargo: `Lead Backend Engineer          Remote`.
- `parentesis_no_cuenta`: lo que va entre paréntesis no cuenta para el límite de 10 palabras: `Software Engineer & Technical Lead (Backend, APIs & Cloud)`.
- `vineta_privada`: Word exporta las viñetas de la fuente Symbol como un carácter de uso privado (``), no como "•". Ahora también son viñetas, así que esas líneas ya no se toman como candidatas a empresa.

---

## 7. Cargo, empresa y lugar

### 7.1 Partir las piezas

Antes de elegir, algunas líneas se parten:

| Línea | Regla | Piezas |
|---|---|---|
| `Gerente de Ventas Grupo Delta - Hermosillo` | `pistas_empresa`: se corta antes de la palabra con que empieza una empresa ("Grupo", "Universidad", "Company Name"…) si lo de antes parece un cargo | "Gerente de Ventas" · "Grupo Delta - Hermosillo" |
| `Company Name \| City , State RV Technician` (Kaggle) | v2, `empresa_lugar_cargo`: la línea empieza con la empresa y trae "Ciudad, Estado"; lo del otro lado es el cargo | "Company Name - City , State" · "RV Technician" |

### 7.2 Elegir el cargo y la empresa

Cada pieza recibe un **puntaje de cargo**: cuántas palabras del léxico de cargos tiene, **menos 2** si tiene una pista de empresa.
- El léxico de cargos tiene 105 palabras escritas a mano en español e inglés ("analista", "gerente", "manager", "engineer"…).
- Las pistas de empresa son palabras y sufijos como "S.A.", "de C.V.", "Inc.", "LLC", "Grupo", "Universidad" y "Company Name".

| Pieza | Puntaje (v1) | Puntaje (v3) |
|---|---|---|
| `Analista de datos` | 1 | 1 |
| `Grupo Delta S.A. de C.V.` | −2 | −2 |
| `Gerente de Ventas Grupo Delta` | −1 (un cargo, pero con pista de empresa) | −1 |
| `Encargado de almacén` | 0 | 1 ("encargado" está en la lista de oficios en español) |
| `Customer Service Executive` | 0 | 1 ("executive", aprendida de Kaggle) |
| `Control de calidad` | 0 | 0 |

Con eso:
- **Cargo:** la pieza con el puntaje más alto. Si empatan, la primera, de arriba hacia abajo.
- **Empresa:** de las demás piezas, la primera con pista de empresa o, si ninguna tiene, la primera.
- **Lugar:** se separa de la empresa con un separador.

| Empresa | Versión 1 | Versión 3 |
|---|---|---|
| `Grupo Delta - Hermosillo, Sonora` | Grupo Delta · Hermosillo, Sonora | igual |
| `Grupo Delta \| Hermosillo` | Grupo Delta · Hermosillo | igual |
| `Grupo Delta-Hermosillo, Son.` | todo como empresa | Grupo Delta · Hermosillo, Son. (`guion_lugar`: guion pegado seguido de "Ciudad, Estado") |
| `Constructora Sol, Hermosillo` | todo como empresa | Constructora Sol · Hermosillo (`coma_lugar`: de una a tres palabras con mayúscula después de la última coma) |
| `Consultores Unidos, S.C.` | todo como empresa | igual: "S.C." no es un lugar |
| `Coca-Cola, Inc.` | todo como empresa | igual: "Inc." es pista de empresa |

### 7.3 La misma plantilla en todo el CV (versión 3)

`misma_plantilla`: en un CV todos los puestos se escriben igual. Si en al menos dos puestos el léxico encontró el cargo en el mismo lugar (por ejemplo, la línea de abajo de las fechas), en los puestos donde ninguna pieza tiene una palabra de cargo se toma la pieza de ese lugar.

**Ejemplo B** (inventado):

```
Experiencia
Constructora Sol, Hermosillo                    Mar 2021 – Actualidad
Residente de obra
    • Supervisión de cuadrillas, avance de obra y reportes semanales para la gerencia.
Aceros del Norte, Hermosillo                    Ene 2018 – Feb 2021
Control de calidad
    • Inspección de materiales en recepción y liberación de lotes para producción.
Materiales del Pacífico, Guaymas                Jun 2015 – Dic 2017
Gerente de sucursal
    • Ventas, cobranza y atención a clientes de mostrador y de obra en la región.
```

- En el primer y el tercer puesto el léxico encuentra "residente" y "gerente" en la línea de abajo de las fechas: esa es la plantilla del CV.
- En el segundo, ninguna pieza tiene una palabra de cargo ("Aceros del Norte, Hermosillo" y "Control de calidad" valen 0). Las versiones 1 y 2 toman la primera, que es la empresa.

| Segundo puesto | Versiones 1 y 2 | Versión 3 |
|---|---|---|
| Cargo | "Aceros del Norte, Hermosillo" | "Control de calidad" (`misma_plantilla`) |
| Empresa | "Control de calidad" | "Aceros del Norte" |
| Lugar | — | "Hermosillo" (`coma_lugar`) |

**Otras reglas de la versión 3 para el cargo:**
- `lexico_cargos_ampliado`: 13 palabras aprendidas de los 5,807 cargos de Kaggle desarrollo y 115 oficios en español.
  - Las aprendidas son las que aparecen en al menos 15 cargos y en más cargos que descripciones: "counselor", "advisor", "executive", "tutor"…. `extraccion/reglas_lexico.py` las recalcula desde los datos.
  - Los oficios en español ("encargado", "capturista", "almacenista", "residente"…) se escribieron a mano, sin ver los cargos de los CVs reales.
- `lado_del_cargo`: en "A - B" sin otra pieza, si solo B tiene palabras de cargo y B no tiene pista de empresa, B es el cargo: "EMPRESA - Software Engineer".

---

## 8. Fechas normalizadas y descripción

- **Fechas:** con la gramática de §5.1, un rango da inicio y fin. Un inicio solo da el inicio y, si dice "actualidad", "present" o nada después del guion, "actual". Las fechas se escriben como AAAA-MM o AAAA.
- **Descripción:** todas las líneas desde el final del encabezado hasta el inicio del siguiente puesto (o el final de la sección), sin las viñetas.
- **Limpieza común:** igual que a las rutas con LLM, a los puestos se les aplica `schema.clean_jobs`. Mueve a la descripción los complementos del cargo y de la empresa: un paréntesis final ("Analista (proyecto ERP)"), lo que sigue a un guion en el cargo ("Desarrollador – Equipo de pagos") o "vía"/"al servicio de" en la empresa.

---

## 9. Versiones y cómo se decide cada regla

Cada regla es un **componente con nombre** en `reglas.COMPONENTES` que se puede encender o apagar, con un comentario y un ejemplo en el código. Una versión es un conjunto de componentes encendidos, y cada versión se guarda como un brazo (`--version reglas`, `reglas_v2`, `reglas_v3`), así que las anteriores siguen reproduciéndose exactamente.

| Versión | Qué agrega | De dónde salió | Kaggle, prueba (1,237 CVs) | CVs reales no vistos (11) |
|---|---|---|---|---|
| 1 (`reglas`) | Los 10 componentes base | Los 20 CVs del banco de Kaggle | 81.1 % | 6.7 % |
| 2 (`reglas_v2`) | 7 correcciones | Análisis de errores en 1,223 CVs de Kaggle | 85.1 % | 6.5 % |
| 3 (`reglas_v3`) | 16 reglas | La estructura de 11 CVs reales, sin leer su texto | 85.5 % | 18.8 % |

Las cifras son puestos completamente correctos. En Kaggle se mide contra el HTML (exactitud real); en los CVs reales es acuerdo con la clave de Opus, contado sobre los puestos emparejados. En esos mismos 11 CVs reales, el LLM local llega a 85.0 % y la API a 91.9 %.

**Cómo entra una regla:**
1. Sale de un error concreto, visto en Kaggle o en la forma de las líneas de la mitad de diseño de los CVs reales.
2. Se mide **sola** (versión anterior más la regla), **acumulada** y, en la versión 3, **quitándola** de la versión completa, porque varias reglas solo sirven juntas. Se listan los puestos que gana y los que pierde (`extraccion/reglas_mejoras.py`).
3. Se queda si gana más de lo que pierde. Si pierde, se revisan sus pérdidas y se ajusta o se quita. Por ejemplo, la primera versión de `parrafo_continua` perdía 10 puestos en Kaggle ("Company Name City , State Teller" también va seguido de una línea en minúscula). Pedir 5 o más palabras y ninguna pista de empresa ni lugar la dejó en 3 ganados y 0 perdidos.

El detalle de cada regla, con sus números y las que se quitaron, está en `EXPERIMENTO_REGLAS.md` (§4 para la versión 2 y §5 para la versión 3).

---

## 10. Lo que las reglas no pueden hacer

- **Puestos sin fechas.** Las fechas son el ancla: un puesto sin fechas no existe para las reglas. En Kaggle, 139 de los 270 puestos que la versión 2 no encuentra no tienen fechas.
- **Escaneos y fotos.** Sin OCR no hay palabras. En la mitad de control de los CVs reales, 9 de 63 puestos están en escaneos.
- **Diseños que no se han visto.** Cada regla de la versión 3 resuelve un diseño (cargo abajo de las fechas, tablas, barras laterales). En los CVs con que se diseñó, los puestos completamente correctos pasan de 1 a 23 de 63; en los que no se vieron, de 2 a 6. Un LLM no necesita haber visto el diseño antes.
- **Cargo y empresa en una sola frase**, como "DIBUJANTE DE CONSTRUCTORA SOL": el "de" no distingue "Gerente de Ventas" (un cargo) de "Dibujante de Constructora Sol" (cargo y empresa).
- **Encabezados falsos por estilo:** un cargo grande o en mayúsculas que empieza con una palabra del léxico de encabezados se toma como sección. Con una letra más grande que el cuerpo, "Software Engineer" se lee como una sección de habilidades, porque "software" está en ese léxico.
- **Columnas falsas en CVs muy cortos.** Si casi todas las líneas son cortas y las fechas van alineadas a la derecha, la franja vacía entre el texto y las fechas parece un canal, y las fechas se leen como otra columna. En CVs con párrafos a todo lo ancho no pasa, porque los párrafos cruzan la franja. Apareció al preparar los ejemplos de este documento.

---

## 11. Apéndice: todos los componentes y parámetros

### Componentes

| Componente | Versión | Qué hace |
|---|---|---|
| `solo_experiencia` | 1 | Busca puestos solo dentro de las secciones de experiencia |
| `columnas` | 1 | Detecta un canal vertical y lee columna por columna |
| `encabezado_difuso` | 1 | Acepta encabezados con similitud de al menos 88 % (no solo la frase exacta) |
| `encabezado_con_estilo` | 1 | Una línea que destaca y empieza con una frase del léxico es encabezado |
| `fecha_sola` | 1 | Una fecha sola en una línea de hasta 6 palabras también es ancla |
| `linea_arriba` | 1 | El cargo puede ir en la línea de arriba de las fechas |
| `lexico_cargos` | 1 | Léxico de cargos para elegir el cargo |
| `pistas_empresa` | 1 | Palabras y sufijos de empresa |
| `separador_lugar` | 1 | "Empresa - Lugar" y "Empresa \| Lugar" |
| `sangria` | 1 | Una línea con sangría respecto a las fechas es descripción |
| `encabezado_no_oracion` | 2 | Un encabezado no termina en punto ni empieza con minúscula |
| `experiencia_por_nombre` | 2 | "… Experience" o "Experiencia …" es de experiencia |
| `subtitulos` | 2 | "Accomplishments:" dentro de un puesto es subtítulo, no sección |
| `rango_partido` | 2 | Un rango en dos o tres líneas cortas se une |
| `fecha_en_oracion` | 2 | Una fecha después de "en", "of", "for", "and"… no es ancla |
| `fecha_al_inicio` | 2 | Una línea larga con el rango y el lugar al inicio es ancla |
| `empresa_lugar_cargo` | 2 | "Empresa \| Ciudad, Estado Cargo" se separa en tres |
| `dos_lineas_arriba` | 3 | El encabezado puede ocupar dos líneas arriba de las fechas |
| `misma_plantilla` | 3 | El cargo va en el mismo lugar en todos los puestos de un CV |
| `lexico_cargos_ampliado` | 3 | Palabras de cargo aprendidas de Kaggle y oficios en español |
| `anio_corto` | 3 | "05/19 – 03/21" |
| `dia_del_mes` | 3 | "21 de diciembre de 2015": el día va con la fecha |
| `guion_lugar` | 3 | "Grupo Delta-Hermosillo, Son." |
| `columnas_por_documento` | 3 | El canal de una página se prueba en las demás |
| `rango_en_tabla` | 3 | Un rango partido en dos filas de una columna de fechas se une |
| `barra_lateral` | 3 | Los encabezados de una barra lateral no cierran secciones del cuerpo |
| `parrafo_continua` | 3 | Una línea larga seguida de minúscula es inicio de párrafo |
| `vineta_privada` | 3 | Las viñetas de Word (uso privado) son viñetas |
| `coma_lugar` | 3 | "Constructora Sol, Hermosillo" |
| `parentesis_no_cuenta` | 3 | Lo que va entre paréntesis no alarga la línea |
| `fechas_entre_parentesis` | 3 | "(2019 – 2021)": los paréntesis son de las fechas |
| `lado_del_cargo` | 3 | "EMPRESA - Software Engineer": el lado con cargo es el cargo |
| `celda_derecha` | 3 | Una celda corta a la derecha es el lugar |

### Parámetros

| Parámetro | Valor | Qué controla |
|---|---|---|
| `LINE_TOLERANCE` | 3 pt | Diferencia de altura máxima para que dos palabras estén en la misma línea |
| `GUTTER_MAX_SHARE` | 3 % | Líneas que pueden cruzar el canal entre columnas |
| `HEADER_MATCH` | 88 | Similitud mínima con el léxico de encabezados |
| `MAX_HEADER_WORDS` | 5 | Palabras máximas de un encabezado de sección |
| `MAX_ANCHOR_WORDS` | 16 | Palabras máximas de una línea de fechas (salvo `fecha_al_inicio`) |
| `INDENT` | 8 pt | Sangría a partir de la cual una línea es descripción |
| `DATE_LEAD_WORDS` | 10 | `fecha_al_inicio`: palabras máximas antes del rango |
| `CELL_GAP` | 20 pt | Hueco horizontal que separa dos celdas de una tabla |
| `GAP_TOLERANCE` | 1 pt | Diferencia de espacio vertical que cuenta como igual |
| `PARAGRAPH_MIN_WORDS` | 5 | `parrafo_continua`: palabras mínimas de un renglón de párrafo |

En el barrido de parámetros en Kaggle, ningún valor distinto mejora más de un punto (`EXPERIMENTO_REGLAS.md` §3). Para avanzar hay que cambiar reglas, no ajustar números.

### Para correrlo

```bash
uv run python -m extraccion.reglas --version reglas_v3 --solo kag_accountant_29456173   # un CV del banco
uv run python -m extraccion.reglas --version reglas_v3                                   # el banco y los CVs reales
```

Las respuestas quedan en `salidas/respuestas/reglas_v3/`, con el mismo formato que las de los LLM.
