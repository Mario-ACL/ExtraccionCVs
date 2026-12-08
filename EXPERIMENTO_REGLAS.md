# Experimento: la ruta de reglas (análisis de errores, ablación y versiones 2 y 3)

**Fecha:** 15 y 23 de noviembre de 2026 · **Muestra:** los 2,484 CVs del Resume Dataset de Kaggle (24 categorías), contra el HTML de cada uno; para la versión 3, también los 22 CVs reales de Necodex
**Privacidad:** de los CVs reales solo se vieron conteos y la *forma* de las líneas, con cada palabra cambiada por su clase (§5.2); ningún texto de un CV real aparece aquí. No se usó ningún LLM ni la API.

## Conclusión

- **La versión 3 lleva las reglas a los CVs reales, pero la mitad de esa mejora es ajuste a los CVs vistos** (§5). Son 16 reglas más, salidas de la estructura de 11 CVs reales (la mitad de diseño). En esa mitad, los puestos completamente correctos pasan de 1 a 23 de 63. En la otra mitad, que no se vio, pasan de 2 a 6 de 63 (con las métricas de `score`: de 6.5 % a 18.8 %, contra 85.0 % del LLM local y 91.9 % de la API). En Kaggle no pierde: 85.5 % en prueba (versión 2: 85.1 %).
- **Cada CV real trae su propia plantilla.** En 11 CVs hay unas cinco formas de acomodar cargo, empresa y fechas, y la más común ("Empresa  fechas" y el cargo abajo) no existía en Kaggle. Por eso las reglas escritas viendo unos CVs ayudan poco en otros: generalizan solo si el siguiente CV usa un diseño ya visto.
- **La versión 2 de las reglas sube de 81.1 % a 85.1 % en la partición de prueba**, medida una sola vez al final. Son siete correcciones de una o dos líneas cada una, y cada una sale de un error concreto del análisis. Con el cargo estricto, que no acepta palabras de más, la subida es de 69.7 % a 79.3 %. En desarrollo, donde se diseñaron, van de 80.6 % a 86.1 % (§4).
- **La prueba normal del cargo es generosa:** compara conjuntos de palabras y acepta palabras de más. Con un cargo estricto, la versión 1 baja de 80.6 % a 70.2 % en desarrollo. Una de las correcciones (separar "Empresa | Lugar Cargo") sube 1.1 puntos con la prueba normal y 6.8 con la estricta.
- **Las reglas se sostienen fuera de la muestra.** En los 2,460 CVs que no se vieron al escribirlas, la versión 1 deja completamente correcto el 81 % de los puestos (80.6 % en desarrollo y 81.1 % en prueba). En los 20 CVs del banco con que se afinaron era 84.5 %. La diferencia cabe en el margen de error de 97 puestos (±7 puntos con 95 % de confianza, y más porque los puestos de un mismo CV no son independientes); la cifra confiable es la de 2,460 CVs.
  - Esto vale para la plantilla de Kaggle (LiveCareer). En CVs reales, con diseños variados, las versiones 1 y 2 logran 4 % (AVANCES §5); la versión 3, 18.8 % en los CVs reales que no se vieron (§5).
- **Lo que más aporta es la posición, no los léxicos:**
  - buscar el cargo en la línea de arriba de las fechas: 16.6 puntos;
  - buscar puestos solo dentro de la sección de experiencia: 9.3 puntos;
  - usar la sangría para separar la descripción: 5.6 puntos.

  El léxico de cargos, la fecha sola como ancla y las pistas de empresa aportan 1 punto o menos cada uno. Con todo apagado (el método mínimo: léxico exacto de encabezados y fechas como anclas) se logra 56.4 %, así que las reglas de posición y estilo suman 24 puntos.
- **Que un componente aporte depende de los datos.** El detector de columnas no aporta nada en Kaggle, que no tiene CVs a dos columnas, pero sin él las variantes de dos columnas del banco caen de 81.6 % a 6.1 %. Los encabezados con similitud difusa restan 0.8 puntos en Kaggle, porque convierten fragmentos de oración en encabezados falsos.
- **Una ablación también pone a prueba la métrica.** Quitar el separador entre empresa y lugar "mejora" 0.4 puntos sin mejorar la extracción: el cargo queda como "Company Name | City , State Operations Manager", y la comparación por conjuntos de palabras lo acepta porque contiene todas las palabras del cargo de la referencia.
- **Los parámetros son estables:** la tolerancia de línea, el canal entre columnas, las palabras de un encabezado y la sangría dan lo mismo en un rango amplio. El límite de 16 palabras para la línea de fechas está justo en el punto donde deja de mejorar.
- **El análisis de errores llevó directo a las correcciones, pero la mitad del plan cambió al ver los ejemplos** (§4.3). Lo que no se puede corregir con estas reglas son los puestos sin fechas, porque las fechas son el ancla del método.
- **Parte del error es de la referencia:** en 126 de los 155 puestos con "fechas incorrectas", el HTML no marca las fechas que sí aparecen en el PDF. Hasta 2.1 puntos de la cifra de desarrollo son ruido de la referencia.

## Diseño

**Datos:**
- 2,484 CVs: un PDF y el HTML del que se generó cada uno. 2,468 tienen al menos un puesto etiquetado.
- Referencia: el HTML, con el mismo parser del banco de prueba (`extraccion.sample.kaggle_reference`).
- Las métricas y la limpieza son las de `extraccion.kaggle_report`. La principal es "puestos completamente correctos": cargo, inicio, fin y actual correctos, y la descripción al menos 90 % igual.
- Se agregó una variante con **cargo estricto**: el cargo con similitud de caracteres de al menos 90 % (`fuzz.ratio`), en vez de la comparación de conjuntos de palabras. Así se ve cuándo un cargo "correcto" trae palabras de más.

**Particiones** (`extraccion/reglas_kaggle.py`, semilla 42, mitad y mitad dentro de cada categoría):

| Partición | CVs | Uso |
|---|---|---|
| Vistos | 24 | Los de la muestra: los 20 del banco de prueba, con los que se afinaron las reglas, y 4 de los primeros experimentos |
| Desarrollo | 1,223 | Análisis de errores, ablación y diseño de la versión 2 |
| Prueba | 1,237 | Solo se mide: la versión 1 antes del análisis y la versión 2 una vez, al final. Ninguna decisión se tomó viéndola |

**Cómo corre:**
- La primera vez lee las palabras de cada PDF con pdfplumber, que es casi todo el tiempo de la ruta: 126 s para los 2,484 CVs con 14 procesos. Las guarda con la referencia en `salidas/reglas_kaggle/`.
- Después, aplicar las reglas y puntuar los 2,484 CVs toma unos 24 s, y cada variante en desarrollo unos 8 s.
- La versión 1 de `reglas.py` no cambió de comportamiento: sus 82 respuestas guardadas son idénticas. Se separó la lectura de las palabras (`read_pages`) de las reglas (`extract_pages`), cada componente se puede apagar (`COMPONENTES`) y las correcciones de la versión 2 son componentes más (`MEJORAS`), apagados en la versión 1.

## 1. ¿Se sostiene fuera de la muestra? (versión 1)

| Métrica | Banco de prueba (20) | Vistos (24) | Desarrollo | Prueba |
|---|---|---|---|---|
| CVs (con puestos etiquetados) | 20 (20) | 24 (24) | 1,223 (1,219) | 1,237 (1,235) |
| Puestos en la referencia | 97 | 110 | 5,807 | 5,823 |
| **Puestos completamente correctos** | 84.5 % | 81.8 % | **80.6 %** | **81.1 %** |
| Completamente correctos, con cargo estricto | 79.4 % | 77.3 % | 70.2 % | 69.7 % |
| Puestos: precisión / exhaustividad | 98.9 / 91.8 % | 94.3 / 90.0 % | 92.1 / 91.1 % | 91.2 / 91.7 % |
| Secciones con título: F1 | 96.8 % | 97.0 % | 96.4 % | 96.7 % |
| Cargo correcto (emparejados) | 100 % | 97.2 % | 96.4 % | 96.7 % |
| Inicio / fin correctos | 100 / 100 % | 100 / 100 % | 99.7 / 99.4 % | 99.6 / 99.4 % |
| Similitud de descripción | 93.7 % | 94.0 % | 95.5 % | 95.8 % |
| CVs con todos sus puestos correctos | 55.0 % | 54.2 % | 63.7 % | 61.5 % |
| CVs sin ningún puesto correcto | 5.0 % | 4.2 % | 9.3 % | 8.7 % |

- El banco reproduce la cifra de `kaggle_report` (84.5 % en los 20 originales), así que la evaluación es la misma.
- Desarrollo y prueba quedan a medio punto uno de otro: con ~5,800 puestos cada una, la cifra ya es estable.
- Fuera del banco aparecen errores que el banco casi no tenía: puestos de más (la precisión baja de 98.9 % a 92 %), cargos incorrectos (de 100 % a 96 %) y fechas que la referencia no marca (§2).
- Con el cargo estricto, la distancia entre el banco y los CVs no vistos es mayor (79.4 % contra ~70 %): fuera del banco, más cargos traen palabras de más.
- Los CVs son casi todo o nada: el 62 % sale perfecto y el 9 % sin ningún puesto correcto.

**Por categoría (desarrollo):** de 92.7 % (FINANCE) a 66.7 % (BPO, solo 10 CVs). Las más bajas, con más de 50 CVs, son tecnología, consultoría, artes, relaciones públicas y desarrollo de negocio (72–74 %).

| Categoría | CVs | Puestos | Completamente correctos | Puestos: exhaustividad |
|---|---|---|---|---|
| FINANCE | 58 | 259 | 92.7 % | 99.2 % |
| ADVOCATE | 58 | 311 | 89.7 % | 93.6 % |
| APPAREL | 48 | 273 | 86.4 % | 94.9 % |
| ACCOUNTANT | 58 | 257 | 86.0 % | 93.4 % |
| BANKING | 57 | 262 | 84.7 % | 92.7 % |
| HEALTHCARE | 57 | 305 | 84.6 % | 94.8 % |
| FITNESS | 58 | 276 | 83.3 % | 94.6 % |
| DIGITAL-MEDIA | 47 | 250 | 83.2 % | 91.2 % |
| TEACHER | 50 | 220 | 83.2 % | 94.1 % |
| ENGINEERING | 58 | 262 | 82.8 % | 91.6 % |
| CONSTRUCTION | 55 | 260 | 82.3 % | 91.9 % |
| CHEF | 58 | 280 | 81.1 % | 95.0 % |
| HR | 54 | 237 | 80.6 % | 92.0 % |
| AVIATION | 58 | 211 | 79.6 % | 90.5 % |
| DESIGNER | 53 | 284 | 78.5 % | 88.0 % |
| AGRICULTURE | 31 | 147 | 76.2 % | 86.4 % |
| SALES | 57 | 272 | 75.0 % | 90.8 % |
| BUSINESS-DEVELOPMENT | 59 | 279 | 74.2 % | 86.7 % |
| PUBLIC-RELATIONS | 55 | 266 | 74.1 % | 87.2 % |
| INFORMATION-TECHNOLOGY | 59 | 244 | 73.0 % | 83.6 % |
| CONSULTANT | 57 | 250 | 72.4 % | 86.8 % |
| ARTS | 51 | 238 | 71.8 % | 84.9 % |
| AUTOMOBILE | 17 | 110 | 70.9 % | 80.0 % |
| BPO | 10 | 54 | 66.7 % | 92.6 % |

## 2. ¿Dónde fallan? (versión 1)

Cada puesto de la referencia se clasifica por su **primer error**, en este orden: el CV no tiene sección de experiencia, la sección no tiene puestos, el puesto no se encontró, el cargo, las fechas o la descripción.

![Primer error de cada puesto](docs/graficas/reglas_errores.png)

### Puestos no encontrados (519, el 8.9 %)

| Causa | Puestos | Ejemplo (Kaggle) |
|---|---|---|
| El puesto no tiene fecha de inicio | 152 | El HTML no tiene fechas o solo "to Current": sin fechas no hay ancla |
| La línea de fechas mezcla el encabezado y la descripción (más de 16 palabras) | 104 | `Customer Service Sales Associate 01/1996 to 01/1999 Company Name City , State Fielded an average of 150 customer…` |
| Un encabezado falso cerró la sección de experiencia | 102 | Una palabra suelta al final de una oración ("project.", "activities.", "reduction.", "contract.") se parece a "Projects", "Activities", "Education" o "Contact" |
| Un encabezado real que no es de experiencia | 91 | Subtítulos dentro de la descripción de un puesto ("Accomplishments:", "Activities Performed:") que cierran la sección, o puestos listados bajo "Training" o "Education" |
| Fecha sola en una línea de más de 6 palabras | 32 | `Branch Manager , 01/2004 Company Name - City , State` |
| Se encontró el ancla, pero el puesto se armó mal y no empareja | 34 | El cargo quedó en otro puesto y la descripción incompleta |
| Otras | 4 | |

- Los CVs que no tienen ninguna sección de experiencia detectada (10 en desarrollo) usan encabezados que no están en el léxico: "Teaching Experience", "Production Experience", "Graphic Design Experience"….
- Subir el límite de 16 palabras no ayuda (§3): entran más puestos, pero también oraciones de la descripción que tienen un año. La corrección está en §4 (`fecha_al_inicio`).

### Puestos encontrados con un error (607)

- **Cargo incorrecto (175):** en 79 se eligió la línea "Company Name" como cargo y en 47 el cargo quedó vacío.
- **Fechas incorrectas (155):** en 133 la referencia no tiene fechas, pero las reglas encontraron una en el PDF. En 126 de ellos los años están en el bloque del puesto en el HTML, solo que sin la marca de fechas, así que **el error es de la referencia**. De esos 133, 123 estarían completamente correctos si no fuera por las fechas: hasta 2.1 puntos.
- **Descripción menos de 90 % igual (277):** 115 son más largas que la referencia (absorben líneas de otro puesto o de otra sección) y 162 más cortas (las corta un ancla falsa, o su primera línea quedó en la línea de fechas).

### Puestos de más (452 en desarrollo, bajan la precisión)

| Causa | Puestos |
|---|---|
| Un pedazo de un puesto real: el cargo es "to", está vacío o es la línea de la empresa (un puesto partido en dos anclas) | 207 |
| Un año dentro de una oración de la descripción ("Achieved 100% of goal for all 2012 and 2013") | 104 |
| CVs sin puestos etiquetados en la referencia | 15 |
| Otras | 126 |

## 3. Ablación: cuánto aporta cada componente (versión 1)

`extraccion/reglas_ablacion.py` apaga cada componente de `reglas.COMPONENTES`, uno a la vez, en la partición de desarrollo.

![Ablación](docs/graficas/reglas_ablacion.png)

| Variante | Δ (puntos) | Completamente correctos | Puestos: precisión | Puestos: exhaustividad | Secciones: F1 | Cargo correcto |
|---|---|---|---|---|---|---|
| Reglas completas | — | 80.6 % | 92.1 % | 91.1 % | 96.4 % | 96.4 % |
| Todos apagados (léxico exacto y fechas) | −24.2 | 56.4 % | 94.1 % | 87.4 % | 97.0 % | 68.6 % |
| Sin cargo en la línea de arriba de las fechas | −16.6 | 64.0 % | 91.7 % | 90.7 % | 96.4 % | 75.9 % |
| Sin buscar puestos solo en la sección de experiencia | −9.3 | 71.3 % | 75.5 % | 94.4 % | 96.4 % | 95.7 % |
| Sin sangría para separar la descripción | −5.6 | 75.0 % | 91.6 % | 90.6 % | 96.4 % | 92.7 % |
| Sin léxico de cargos | −1.0 | 79.6 % | 91.7 % | 90.7 % | 96.4 % | 95.2 % |
| Sin fecha sola como ancla | −0.9 | 79.7 % | 95.5 % | 87.8 % | 96.4 % | 96.4 % |
| Sin pistas de empresa | −0.7 | 79.9 % | 92.1 % | 91.0 % | 96.4 % | 95.8 % |
| Sin detector de columnas | 0.0 | 80.6 % | 92.1 % | 91.1 % | 96.4 % | 96.4 % |
| Sin encabezados largos que destacan por su estilo | +0.3 | 80.9 % | 92.1 % | 91.3 % | 96.6 % | 96.4 % |
| Sin separador entre empresa y lugar | +0.4 | 81.0 % | 92.1 % | 91.0 % | 96.4 % | 97.0 % |
| Sin encabezados con similitud difusa | +0.8 | 81.4 % | 92.1 % | 91.7 % | 96.7 % | 96.4 % |

- **El cargo arriba de las fechas** es el patrón de la plantilla de Kaggle. Sin esa regla, el cargo sale de la línea de fechas y el cargo correcto cae de 96 % a 76 %.
- **Buscar solo en experiencia** es una regla de precisión: sin ella se encuentran más puestos (exhaustividad de 94.4 %, porque hay puestos bajo otros encabezados), pero las fechas de educación y cursos se vuelven puestos falsos (precisión de 75.5 %).
- **La fecha sola como ancla** cambia precisión por exhaustividad: sin ella, la precisión sube a 95.5 % y la exhaustividad baja a 87.8 %.
- **Las reglas que restan en Kaggle:**
  - la similitud difusa de encabezados genera los encabezados falsos de §2;
  - la regla de encabezados largos con estilo convierte en encabezado 34 líneas que no lo son: cargos en mayúsculas que empiezan con una palabra del léxico ("SOFTWARE ENGINEER", "TRAINING MANAGER") y subtítulos como "Activities Performed:". Apagarla gana 15 puestos y no pierde ninguno;
  - el separador de lugar no resta de verdad: su +0.4 es un artefacto de la métrica del cargo (ver la conclusión).

  Las dos primeras están pensadas para CVs reales en español, con encabezados como "EXPERIENCIA LABORAL Y PROFESIONAL". En las variantes en español del banco, quitar la similitud difusa no cambia nada (68.2 % con y sin ella).
- **Detector de columnas:** 0 en Kaggle, pero sin él las variantes de dos columnas del banco caen de 81.6 % a 6.1 %. Una ablación mide el aporte en *esos* datos, no en general.

### Barrido de parámetros

![Parámetros](docs/graficas/reglas_parametros.png)

| Parámetro | Valor actual | Qué pasa al moverlo |
|---|---|---|
| `LINE_TOLERANCE` (pt) | 3 | Nada entre 0.5 y 8 |
| `GUTTER_MAX_SHARE` | 0.03 | Nada hasta 0.06; −0.7 en 0.12 |
| `HEADER_MATCH` | 88 | 70: −7.9; 80: −2.4; 95 y 100: +0.7 y +0.8 (exigir más similitud es mejor en Kaggle) |
| `MAX_HEADER_WORDS` | 5 | Igual de 3 a 10; −1.7 con 2 |
| `MAX_ANCHOR_WORDS` | 16 | 6: −57.1; 10: −33.4; 24 y 40: igual, con más exhaustividad (92.8 %) y menos precisión (89.5 %) |
| `INDENT` (pt) | 8 | Igual de 0 a 16; −5.6 con 32 |

Ningún valor mejora más de un punto. Para avanzar hay que cambiar reglas, no ajustar números.

## 4. Versión 2: siete correcciones explicables

### 4.1 Cómo se hizo

- Cada corrección es una regla de una o dos líneas en `reglas.py`, con un nombre en `MEJORAS`, un comentario y un ejemplo real de Kaggle. Se enciende o se apaga como los demás componentes, así que la versión 1 sigue disponible (`--version reglas`) junto a la 2 (`--version reglas_v2`).
- `extraccion/reglas_mejoras.py` mide cada corrección **sola** (versión 1 más esa regla) y **acumulada** (más las anteriores), y lista los puestos que gana y los que pierde contra la versión 1, con ejemplos. Una regla se quedó solo si ganaba claramente más de lo que perdía. Si perdía, se revisaron sus pérdidas y se ajustó o se quitó.
- Todo se decidió en desarrollo. La partición de prueba se midió una vez, con la versión 2 terminada.

### 4.2 Las correcciones

![Correcciones](docs/graficas/reglas_mejoras.png)

Desarrollo (5,807 puestos). Δ en puntos de puestos completamente correctos, sola y con el cargo estricto; "puestos de más" es el cambio en puestos inventados.

| Corrección | Regla | Ejemplo (Kaggle) | Δ | Δ estricto | Gana / pierde | Puestos de más |
|---|---|---|---|---|---|---|
| `encabezado_no_oracion` | Un encabezado no termina en punto ni empieza con minúscula | "…for the new project." ya no abre una sección de proyectos | +2.0 | +1.8 | 117 / 2 | +14 |
| `experiencia_por_nombre` | Un encabezado que termina en "experience" (o empieza con "experiencia") es de experiencia | "Teaching Experience" | +0.5 | +0.4 | 33 / 2 | +6 |
| `subtitulos` | Dentro de experiencia, un encabezado con dos puntos seguido de más fechas de puestos es un subtítulo | "Accomplishments:" dentro de un puesto | +0.2 | +0.2 | 10 / 0 | +2 |
| `rango_partido` | Un rango escrito en dos o tres líneas cortas se une en una | "October 2011" / "to" / "August 2015" | 0.0 | 0.0 | 0 / 0 | −133 |
| `fecha_en_oracion` | Una fecha después de una preposición o conjunción ("in", "of", "for", "and"…) no es ancla | "…engagement scores in 2012 and 2013" | +0.3 | +0.3 | 19 / 0 | −30 |
| `fecha_al_inicio` | Una línea larga es ancla si el rango y el lugar del puesto están al inicio; lo que sigue al lugar es descripción | "Receptionist , 10/2004 to 08/2005 Company Name - City , State Received and screened…" | +1.4 | +1.1 | 91 / 12 | +27 |
| `empresa_lugar_cargo` | Una línea que empieza con la empresa y trae "Ciudad, Estado" se separa en empresa, lugar y cargo | "Company Name \| City , State RV Technician" → cargo "RV Technician" | +1.1 | +6.8 | 62 / 0 | −6 |
| **Todas (versión 2)** | | | **+5.5** | **+10.9** | | |

- Las correcciones casi no interfieren: la suma de los Δ de cada una sola (+5.5) es igual al Δ de todas juntas.
- **`rango_partido` no gana puestos correctos, pero quita 133 puestos inventados** (los "to" sueltos). No gana porque en esos CVs la referencia no tiene fechas (§2): el puesto queda bien armado, pero con fechas que la referencia no marca.
- **`empresa_lugar_cargo` casi no se ve con la prueba normal del cargo (+1.1) y es la mayor con la estricta (+6.8):** antes el cargo salía como "Company Name City , State Operations Manager", y la prueba normal lo aceptaba.
- Las pocas pérdidas que quedan son casi todas de descripción: como la sección ya no se cierra por un encabezado falso, la descripción de algún puesto absorbe líneas de más.

### 4.3 Lo que cambió del plan al ver los ejemplos

| Plan (después del análisis de §2) | Lo que mostraron los ejemplos | Regla final |
|---|---|---|
| Líneas mezcladas: partir la línea en un hueco horizontal grande | No hay hueco: el encabezado del puesto y la descripción van en el mismo párrafo | `fecha_al_inicio`: el rango al inicio de la línea |
| Encabezados falsos: además, pedir estilo cuando la coincidencia es difusa | En Kaggle los encabezados tienen la misma letra que el cuerpo; pedir estilo equivale a apagar la similitud difusa | Solo `encabezado_no_oracion` |
| Cargos en mayúsculas tomados como encabezado ("SOFTWARE ENGINEER") | La regla cambió 12 encabezados en desarrollo, pero ningún puesto | Se quitó: una regla sin efecto medible solo agrega complejidad |
| Años en oraciones: la fecha debe estar al inicio o al final de la línea | La señal es la palabra de antes ("in", "of", "for"): de 5,288 anclas buenas, solo una tiene una de esas palabras antes. Los cargos "to" eran rangos partidos | `fecha_en_oracion` y `rango_partido` |
| `fecha_en_oracion` también con "dentro de un paréntesis abierto" | Perdía 4 puestos con cargos como "Manager in Training (MIT) (Retail…" | Solo la palabra de antes: 19 / 0 |
| `fecha_al_inicio` con solo el rango al inicio | 101 / 55 y 135 puestos inventados: oraciones largas que empiezan con un rango | Pedir también el lugar del puesto: 91 / 12 y +27 |
| Cargo "Company Name": no elegir la línea de la empresa | La causa era el formato "Empresa \| Lugar Cargo" en una sola línea | `empresa_lugar_cargo` |
| `empresa_lugar_cargo` con el primer "X, Y" de la línea | Tomaba "Stylist, Visual" como lugar en "Stylist, Visual Artist and Sales Company Name…" | La línea debe empezar con la empresa: de 62 / 17 a 62 / 0 |

### 4.4 Resultados

**Kaggle, 2,460 CVs no vistos:**

| | Versión 1 | Versión 2 |
|---|---|---|
| Desarrollo: completamente correctos | 80.6 % | 86.1 % |
| Desarrollo: con cargo estricto | 70.2 % | 81.1 % |
| **Prueba: completamente correctos** | **81.1 %** | **85.1 %** |
| **Prueba: con cargo estricto** | **69.7 %** | **79.3 %** |
| Prueba: puestos, precisión / exhaustividad | 91.2 / 91.7 % | 94.7 / 95.5 % |
| Prueba: secciones con título, F1 | 96.7 % | 97.0 % |
| Prueba: CVs con todos sus puestos correctos | 61.5 % | 66.2 % |

La subida en prueba (+4.0) es más de un punto menor que en desarrollo (+5.5), lo esperable cuando las reglas se diseñan viendo una partición.

**Banco de prueba** (`kaggle_report`, brazos `reglas` y `reglas_v2`):

| Formato | Versión 1 | Versión 2 |
|---|---|---|
| Original (inglés, 20) | 84.5 % | 89.7 % |
| Español (10) | 68.2 % | 79.5 % |
| Dos columnas (10) | 81.6 % | 81.6 % |
| Los 40 PDFs con texto | 80.0 % | 85.3 % |
| Los 60 archivos (escaneos y fotos siguen en 0 %, sin OCR) | 52.2 % | 55.7 % |

**22 CVs reales** (acuerdo con la clave de Opus, solo cifras agregadas): puestos encontrados de 54.8 % a 60.3 %, cargo de 31.9 % a 35.5 %, F1 de secciones de 69.2 % a 70.5 % y cobertura del texto de 52.4 % a 56.8 %. Las experiencias completamente correctas quedan igual de bajas (4.3 % → 3.9 %, un puesto menos) porque la empresa sigue mal en los diseños reales (23.7 %). La versión 2 no empeora en CVs reales, pero tampoco resuelve su problema principal.

**Lo que queda en desarrollo:**

| Primer error | Versión 1 | Versión 2 |
|---|---|---|
| El CV no tiene sección de experiencia detectada | 51 | 13 |
| La sección de experiencia no tiene ningún puesto | 91 | 47 |
| El puesto no se encontró | 377 | 223 |
| Cargo incorrecto | 175 | 117 |
| Fechas incorrectas (casi todas, fechas que la referencia no marca) | 155 | 168 |
| Descripción menos de 90 % igual | 277 | 237 |
| **Completamente correcto** | **4,681** | **5,002** |

De los 270 puestos que la versión 2 todavía no encuentra, 139 no tienen fechas en el HTML: con un método anclado en fechas no se pueden recuperar.

## 5. Versión 3: reglas para los CVs reales

### 5.1 Por qué

La versión 2 subió Kaggle a 85 %, pero en los CVs reales se quedó en 4 % de experiencias completamente correctas. Kaggle no podía guiar esa mejora:
- es una sola plantilla, y los CVs reales tienen diseños muy distintos;
- su empresa siempre es "Company Name", así que no mide el campo que más falla en los CVs reales (23.7 % correcta).

### 5.2 Cómo se hizo sin leer los CVs reales

- **Dos mitades** (`extraccion/reglas_reales.py`, semilla 42): 11 CVs de diseño, que se analizaron, y 11 de control, que se midieron una sola vez con la versión 3 terminada. Ninguna regla se escribió o ajustó viendo la mitad de control.
- **Sin leer su texto.** Los CVs reales tienen datos personales, así que el análisis solo imprime:
  1. el primer error de cada puesto de la clave (cargo, empresa, fechas, descripción, no encontrado);
  2. dónde están el cargo y la empresa de la clave respecto a la línea de fechas: una o dos líneas arriba, en la misma línea antes o después de las fechas, o abajo;
  3. la **forma** de las líneas: cada palabra se cambia por su clase (`Aa`, `AA`, `a`, `9`), salvo un vocabulario común de encabezados, cargos, meses y palabras funcionales. Así se ve el diseño sin ver el contenido: `Aa×3 , LLC` / `Aa×2 Agent | 99 / 9999 – 99 / 9999`.
- **Lo que mostró:** cada CV usa su propia plantilla y todos sus puestos la siguen. En 11 CVs hay unas cinco; la más común (13 puestos) es "Empresa  fechas" con el cargo en la línea de abajo, que las versiones 1 y 2 no contemplaban. Además: tablas con una columna de fechas, barras laterales, viñetas de Word que no se reconocían como viñetas y fechas como "21 de diciembre de 2015".
- **Mismo protocolo que la versión 2.** Cada regla es un componente con nombre (`reglas.MEJORAS_V3`), comentario y ejemplo, y se mide en Kaggle desarrollo y en la mitad de diseño (`extraccion/reglas_mejoras.py --version reglas_v3`) de tres formas:
  - sola: versión 2 más la regla;
  - acumulada: más las de arriba;
  - su aporte dentro de la versión 3: la versión 3 contra la versión 3 sin esa regla. Varias reglas solo sirven juntas: separar el lugar después de una coma no cambia nada si antes no se encontró la línea de la empresa.

  Una regla se quedó si ganaba en los CVs reales y no perdía más de lo que ganaba en Kaggle.
- **`dates.py` no se tocó:** la comparten la limpieza de los LLM y la referencia de Kaggle. Los formatos nuevos de fecha van en `reglas.py`.
- **El léxico de cargos ampliado tiene dos partes:**
  - 13 palabras aprendidas de los 5,807 cargos de Kaggle desarrollo: las que aparecen en al menos 15 cargos y en más cargos que descripciones ("counselor", "advisor", "executive"…; `extraccion/reglas_lexico.py` las recalcula);
  - una lista de oficios en español escrita a mano, sin ver los cargos de los CVs reales, que en el análisis salían como `Aa`.

### 5.3 Las reglas

Ejemplos inventados con el formato que se observó. "Aporte en la v3": puestos de la mitad de diseño (63) que dejan de estar completamente correctos, y cargos que dejan de estar bien, al quitar la regla de la versión 3. Kaggle: Δ en desarrollo de la regla sola (prueba normal / cargo estricto).

| Regla (`MEJORAS_V3`) | Qué dice | Ejemplo | Aporte en la v3: correctos / cargos | Kaggle sola |
|---|---|---|---|---|
| **Dónde está el encabezado del puesto** | | | | |
| `dos_lineas_arriba` | El encabezado puede ocupar dos líneas arriba de las fechas, si están más juntas entre sí que con lo de arriba | "Software Engineer" / "EMPRESA" / "05/2019 - 03/2021" | +5 / +9 | 0 / 0 |
| `misma_plantilla` | En un CV el cargo va en el mismo lugar en todos los puestos: donde el léxico lo encontró en al menos dos | Si "Gerente" y "Residente" están abajo de las fechas, en el tercer puesto también se toma la línea de abajo | 0 / +2 | +0.3 / +0.3 (16 ganados, 0 perdidos) |
| `parrafo_continua` | Una línea de 5 o más palabras, sin pista de empresa ni "Ciudad, Estado", cuya siguiente empieza con minúscula, es el inicio de un párrafo: descripción | "Diseño de espacios, selección de materiales con" / "clientes y proveedores…" | +3 / 0 | +0.1 / +0.1 (3 / 0) |
| `celda_derecha` | Una celda corta alineada a la derecha al final de una línea del encabezado es el lugar, no parte del cargo | "Lead Backend Engineer          Remote" | +3 / +4 | 0 / 0 |
| **Qué es cargo y qué es empresa** | | | | |
| `lexico_cargos_ampliado` | Palabras de cargo aprendidas de Kaggle y oficios en español | "Encargado de almacén", "Customer Service Executive" | 0 / 0 (sola: +3 / +4) | 0 / +0.8 |
| `lado_del_cargo` | En "A - B" sin otra pieza, si solo B tiene palabras de cargo y no tiene pista de empresa, B es el cargo | "EMPRESA - Software Engineer" | +1 / +1 | 0 / 0 |
| `guion_lugar` | Un guion pegado seguido de "Ciudad, Estado" al final separa la empresa del lugar | "Grupo Delta-Hermosillo, Son." | +3 / 0 | 0 / 0 |
| `coma_lugar` | En la empresa, lo que sigue a la última coma es el lugar si son de una a tres palabras con mayúscula inicial (y no "S.C." ni "Inc.") | "Constructora Sol, Hermosillo" | +8 / 0 | 0 / 0 |
| **Fechas** | | | | |
| `anio_corto` | Un rango con año de dos dígitos también es ancla | "Sales Agent \| 05/19 – 03/21" | 0 / +1 | 0 / 0 |
| `dia_del_mes` | El día antes del mes es parte de la fecha (antes el "21" quedaba como empresa) | "21 de diciembre de 2015 - 1 de febrero del 2016" | 0 / 0 (+1 puesto encontrado) | 0 / 0 |
| `fechas_entre_parentesis` | Los paréntesis alrededor de las fechas son parte de las fechas | "EMPRESA - Software Engineer (2019 - 2021)" ya no deja un ")" como pieza | +1 / +1 | 0 / 0 |
| `rango_en_tabla` | Un rango partido en dos filas de una columna de fechas se une, y el resto de cada fila queda en su lugar | "2019-05 -   Supervisor de obra" / "2021-03   Constructora Sol, Hermosillo" | +8 / 0 | 0 / 0 |
| **Diseño de la página** | | | | |
| `columnas_por_documento` | Un CV tiene las mismas columnas en todas sus páginas: el canal de una página se prueba en las demás | Una barra lateral con pocas palabras en la página 2 | +5 / +5 | 0 / 0 |
| `barra_lateral` | Una columna de menos de un tercio de la página es barra lateral: sus encabezados no cierran las secciones del cuerpo | El "Idiomas" de la barra ya no corta la experiencia, que sigue en el cuerpo | +6 / +5 | 0 / 0 |
| `vineta_privada` | Un símbolo de uso privado al inicio de la línea es una viñeta | Viñetas de Word con la fuente Symbol (`\uf0b7`) | +5 / +1 | 0 / 0 |
| `parentesis_no_cuenta` | Las palabras entre paréntesis no cuentan para el largo máximo de una línea del encabezado | "Software Engineer & Technical Lead (Backend, APIs & Cloud)" | +1 / +1 | 0 / 0 |

- La mayoría no cambia nada en Kaggle, porque su plantilla no tiene esos diseños. La excepción al criterio es `anio_corto`: en Kaggle pierde un puesto y no gana ninguno, y en los CVs reales gana uno. Se dejó porque "05/19" es un formato común en CVs de EE. UU.
- Las más grandes son las de diseño de página y tablas (`rango_en_tabla`, `barra_lateral`, `columnas_por_documento`), y casi todo su aporte viene de un solo CV. Con 11 CVs, una regla puede valer 8 puestos por un solo diseño: el aporte mide cuánto ayudó en estos CVs, no cuántos CVs tienen ese diseño.

### 5.4 Lo que se probó y se quitó

| Regla probada | Lo que pasó | Decisión |
|---|---|---|
| La línea de arriba es del puesto solo si está más cerca de las fechas que de la línea anterior (proximidad) | Ningún cargo nuevo en los CVs reales; en Kaggle −0.3 (5 ganados, 24 perdidos): con la separación uniforme de su plantilla, rechazaba cargos buenos | Se quitó. La proximidad sí se usa para la segunda línea de arriba (`dos_lineas_arriba`), donde se pide estar más cerca por más de un punto |
| El texto con viñeta antes de las fechas es descripción | Sin efecto en ningún lado: en el único CV con ese diseño, la línea del encabezado tampoco se podía usar | Se quitó |
| Un punto después de una abreviatura (Son., Inc.) no termina una oración | Sin cargos nuevos; en Kaggle perdía 2 | Se quitó |
| "A - B": el lado con más palabras de cargo es el cargo | En Kaggle −0.5 (28 perdidos): comparaba con la penalización de empresa, y "City , State" le ganaba a "Healthcare Advocate Company Name" | Se reescribió: solo si B tiene palabras de cargo, A ninguna y B no tiene pista de empresa (`lado_del_cargo`): 0 perdidos |
| Si la línea de fechas va en negritas, una línea de abajo sin negritas es descripción | En un CV la línea sin negritas era la descripción y en otro la empresa: +2 en uno, −4 en el otro | Se cambió por `parrafo_continua`, que usa una señal más general |
| `parrafo_continua` sin condiciones | En Kaggle 5 ganados y 10 perdidos: "Company Name City , State Teller" también va seguido de una línea en minúscula | Pedir 5 o más palabras, sin pista de empresa ni lugar: 3 ganados y 0 perdidos |

### 5.5 Resultados

![CVs reales por mitad](docs/graficas/reglas_reales_mitades.png)

**CVs reales** (acuerdo con la clave de Opus; métricas de `score`, sobre los puestos emparejados; `salidas/evaluacion/reglas_reales/comparacion.md`):

| | Reglas v2 | Reglas v3 | LLM local | API (Haiku v3.3) |
|---|---|---|---|---|
| Diseño: puestos encontrados | 71.4 % | 84.1 % | 96.8 % | 100 % |
| Diseño: cargo correcto | 31.1 % | 75.5 % | 88.5 % | 95.2 % |
| Diseño: empresa correcta | 31.1 % | 54.7 % | 54.1 % | 95.2 % |
| Diseño: completamente correcta | 2.2 % | 43.4 % | 50.8 % | 90.5 % |
| **Control: puestos encontrados** | 49.2 % | 50.8 % | 95.2 % | 98.4 % |
| **Control: cargo correcto** | 41.9 % | 53.1 % | 88.3 % | 98.4 % |
| **Control: empresa correcta** | 12.9 % | 28.1 % | 100 % | 100 % |
| **Control: completamente correcta** | 6.5 % | **18.8 %** | 85.0 % | 91.9 % |
| Los 22: completamente correcta | 3.9 % | 34.1 % | 67.8 % | 91.2 % |

Contando sobre todos los puestos de la clave (63 por mitad), los completamente correctos pasan de 1 a 23 en diseño y de 2 a 6 en control.

**Kaggle** (en desarrollo se revisaron las pérdidas de cada regla y se aprendió el léxico; prueba solo se midió):

| | Versión 2 | Versión 3 |
|---|---|---|
| Desarrollo: completamente correctos (cargo estricto) | 86.1 % (81.1 %) | 86.4 % (82.1 %) |
| Prueba: completamente correctos (cargo estricto) | 85.1 % (79.3 %) | 85.5 % (80.5 %) |
| Prueba: puestos, precisión / exhaustividad | 94.7 / 95.5 % | 94.9 / 95.7 % |
| Banco: los 40 PDFs con texto | 85.3 % | 85.8 % |
| Banco: dos columnas (10) | 81.6 % | 83.7 % |
| Banco: los 60 archivos | 55.7 % | 56.0 % |

Es la segunda vez que se mide la partición de prueba (la primera fue la versión 2).

**Tiempo:** 0.4 s por CV (versión 2: 0.3 s), sin costo.

### 5.6 Qué se aprende

- **La mitad de diseño sube mucho más que la de control (de 1 a 23 puestos contra de 2 a 6).** Es el sobreajuste esperado de unas reglas escritas viendo esos CVs: cada regla de diseño de página resuelve un diseño, y el siguiente CV puede traer otro.
- **En la mitad de control, 18 de los 63 puestos no se pueden alcanzar con estas reglas:** 9 están en tres escaneos (sin OCR) y 9 en secciones que no se reconocen. Primer error en control con la versión 3: 13 no encontrados, 15 de cargo, 9 de empresa, 1 de fechas y 1 de descripción; 6 correctos.
- **En los CVs vistos, las reglas llegan al LLM local en la empresa** (54.7 % contra 54.1 %) y se le acercan en experiencias completamente correctas (43.4 % contra 50.8 %). En los no vistos, los LLM siguen 66 a 73 puntos arriba. La diferencia entre las dos mitades es justo lo que un LLM no necesita: haber visto el diseño antes.
- **Las reglas para CVs reales no rompieron Kaggle,** y algunas lo mejoran un poco (`misma_plantilla`, el léxico aprendido).

## 6. Siguientes pasos

1. **Más CVs reales etiquetados**, para saber cuántos diseños distintos hay. Con 22 CVs no se puede estimar cuántas reglas harían falta para cubrir el acervo; con 100 se vería si los diseños se repiten.
2. **OCR local** (Tesseract o RapidOCR): 3 de los 11 CVs de control son escaneos, y las reglas les sacan 0.
3. **Clasificador de líneas aprendido** (hecho: experimento 21, `EXPERIMENTO_CRF.md`, como un CRF que etiqueta cada palabra). Etiquetar cada línea del PDF con lo que marca el HTML de Kaggle (cargo, fechas, empresa, descripción, encabezado), sin trabajo manual, y entrenar un modelo con rasgos de diseño: tamaño, negritas, sangría, si tiene fecha, si tiene palabras de cargo. Compararlo con las reglas escritas a mano en la mitad de control; ver si encuentra los puestos sin fechas.
4. **Léxico de encabezados:** en desarrollo no se detectan "Core Accomplishments" (53 CVs), "Activities and Honors" (31), "Career Focus" (15), "Computer Skills" (13)….
5. **Salvedades:**
   - la partición de prueba de Kaggle ya se usó dos veces (versiones 2 y 3);
   - la mitad de control de los CVs reales ya se usó una vez (versión 3), y la clave de Opus no está revisada a mano. Para medir otra versión sin sesgo hacen falta CVs reales nuevos.

## Cómo reproducir

```bash
uv run python -m extraccion.reglas_kaggle                        # versión 1 en todo Kaggle: ~2 min la primera vez, 30 s después
uv run python -m extraccion.reglas_ablacion                      # ablación y barrido en desarrollo: ~5 min
uv run python -m extraccion.reglas_mejoras                       # cada corrección de la versión 2, en desarrollo: ~2 min
uv run python -m extraccion.reglas_kaggle --version reglas_v2    # versión 2 en todo Kaggle (incluye la partición de prueba)
uv run python -m extraccion.reglas --version reglas_v2           # versión 2 en el banco de prueba y en los CVs reales
uv run python -m extraccion.reglas_mejoras --version reglas_v3   # cada corrección de la versión 3: Kaggle desarrollo y mitad de diseño (~7 min)
uv run python -m extraccion.reglas_lexico                        # recalcula las palabras de cargo aprendidas de Kaggle
uv run python -m extraccion.reglas --version reglas_v3           # versión 3 en el banco y en los CVs reales (guarda el brazo)
uv run python -m extraccion.reglas_reales --version reglas_v3    # conteos por mitad de los CVs reales
uv run python -m extraccion.reglas_reales --comparar             # reglas contra LLM en cada mitad (desde las respuestas guardadas)
uv run python -m extraccion.reglas_kaggle --version reglas_v3    # versión 3 en todo Kaggle
uv run python -m extraccion.graficas                             # figuras
```

Salidas en `salidas/evaluacion/reglas_kaggle/`: `resumen.md`, `por_cv.csv`, `por_puesto.csv` (el primer error de cada puesto), `ablacion.md`, `mejoras.md` y `mejoras_v3.md`; las de las versiones 2 y 3, en `reglas_kaggle/reglas_v2/` y `reglas_kaggle/reglas_v3/`. La comparación con los LLM en los CVs reales, en `salidas/evaluacion/reglas_reales/`.
