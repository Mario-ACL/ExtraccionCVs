# Experimento: la ruta de reglas en todo Kaggle, con análisis de errores y ablación

**Fecha:** 15 de noviembre de 2026 · **Muestra:** los 2,484 CVs del Resume Dataset de Kaggle (24 categorías), contra el HTML de cada uno
**Privacidad:** solo CVs públicos de Kaggle; no se usó ningún LLM ni la API.

## Conclusión

- **Las reglas se sostienen fuera de la muestra.** En los 2,460 CVs que no se vieron al escribirlas, el 81 % de los puestos queda completamente correcto (80.6 % en desarrollo y 81.1 % en prueba). En los 20 CVs del banco con que se afinaron era 84.5 %. La diferencia cabe en el margen de error de 97 puestos (±7 puntos con 95 % de confianza, y más porque los puestos de un mismo CV no son independientes); la cifra confiable es la de 2,460 CVs.
  - Esto vale para la plantilla de Kaggle (LiveCareer). En CVs reales, con diseños variados, las mismas reglas logran 4 % (AVANCES §5).
- **Lo que más aporta es la posición, no los léxicos:**
  - buscar el cargo en la línea de arriba de las fechas: 16.6 puntos;
  - buscar puestos solo dentro de la sección de experiencia: 9.3 puntos;
  - usar la sangría para separar la descripción: 5.6 puntos.

  El léxico de cargos, la fecha sola como ancla y las pistas de empresa aportan 1 punto o menos cada uno. Con todo apagado (el método mínimo: léxico exacto de encabezados y fechas como anclas) se logra 56.4 %, así que las reglas de posición y estilo suman 24 puntos.
- **Que un componente aporte depende de los datos.** El detector de columnas no aporta nada en Kaggle, que no tiene CVs a dos columnas, pero sin él las variantes de dos columnas del banco caen de 81.6 % a 6.1 %. Los encabezados con similitud difusa restan 0.8 puntos en Kaggle, porque convierten fragmentos de oración en encabezados falsos.
- **Una ablación también pone a prueba la métrica.** Quitar el separador entre empresa y lugar "mejora" 0.4 puntos sin mejorar la extracción: el cargo queda como "Company Name | City , State Operations Manager", y la comparación por conjuntos de palabras lo acepta porque contiene todas las palabras del cargo de la referencia.
- **Los parámetros son estables:** la tolerancia de línea, el canal entre columnas, las palabras de un encabezado y la sangría dan lo mismo en un rango amplio. El límite de 16 palabras para la línea de fechas está justo en el punto donde deja de mejorar.
- **El análisis de errores señala cinco correcciones concretas** (al final). El problema que no se puede corregir con estas reglas son los 152 puestos sin fechas, porque las fechas son el ancla del método.
- **Parte del error es de la referencia:** en 126 de los 155 puestos con "fechas incorrectas", el HTML no marca las fechas que sí aparecen en el PDF. Hasta 2.1 puntos de la cifra de desarrollo son ruido de la referencia.

## Diseño

**Datos:**
- 2,484 CVs: un PDF y el HTML del que se generó cada uno. 2,468 tienen al menos un puesto etiquetado.
- Referencia: el HTML, con el mismo parser del banco de prueba (`extraccion.sample.kaggle_reference`).
- Las métricas y la limpieza son las de `extraccion.kaggle_report`. La principal es "puestos completamente correctos": cargo, inicio, fin y actual correctos, y la descripción al menos 90 % igual.

**Particiones** (`extraccion/reglas_kaggle.py`, semilla 42, mitad y mitad dentro de cada categoría):

| Partición | CVs | Uso |
|---|---|---|
| Vistos | 24 | Los de la muestra: los 20 del banco de prueba, con los que se afinaron las reglas, y 4 de los primeros experimentos |
| Desarrollo | 1,223 | Análisis de errores, ablación y cualquier cambio futuro a las reglas |
| Prueba | 1,237 | Solo se mide. Así se tiene una cifra que no está afinada a sus propios errores |

**Cómo corre:**
- La primera vez lee las palabras de cada PDF con pdfplumber, que es casi todo el tiempo de la ruta: 126 s para los 2,484 CVs con 14 procesos. Las guarda con la referencia en `salidas/reglas_kaggle/`.
- Después, aplicar las reglas y puntuar los 2,484 CVs toma 24 s, y cada variante de la ablación en desarrollo unos 8 s.
- `reglas.py` no cambió de comportamiento: sus 82 respuestas guardadas son idénticas. Solo se separó la lectura de las palabras (`read_pages`) de las reglas (`extract_pages`) y cada componente se puede apagar (`COMPONENTES`).

## 1. ¿Se sostiene fuera de la muestra?

| Métrica | Banco de prueba (20) | Vistos (24) | Desarrollo | Prueba |
|---|---|---|---|---|
| CVs (con puestos etiquetados) | 20 (20) | 24 (24) | 1,223 (1,219) | 1,237 (1,235) |
| Puestos en la referencia | 97 | 110 | 5,807 | 5,823 |
| **Puestos completamente correctos** | 84.5 % | 81.8 % | **80.6 %** | **81.1 %** |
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

## 2. ¿Dónde fallan?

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
- Subir el límite de 16 palabras no ayuda (§3): entran más puestos, pero también oraciones de la descripción que tienen un año. La corrección es partir la línea donde hay un hueco horizontal grande.

### Puestos encontrados con un error (607)

- **Cargo incorrecto (175):** en 79 se eligió la línea "Company Name" como cargo y en 47 el cargo quedó vacío. El cargo estaba en otra línea que no entró como candidata.
- **Fechas incorrectas (155):** en 133 la referencia no tiene fechas, pero las reglas encontraron una en el PDF. En 126 de ellos los años están en el bloque del puesto en el HTML, solo que sin la marca de fechas, así que **el error es de la referencia**. De esos 133, 123 estarían completamente correctos si no fuera por las fechas: hasta 2.1 puntos.
- **Descripción menos de 90 % igual (277):** 115 son más largas que la referencia (absorben líneas de otro puesto o de otra sección) y 162 más cortas (las corta un ancla falsa, o su primera línea quedó en la línea de fechas).

### Puestos de más (452 en desarrollo, bajan la precisión)

| Causa | Puestos |
|---|---|
| Un pedazo de un puesto real: el cargo es "to", está vacío o es la línea de la empresa (un puesto partido en dos anclas) | 207 |
| Un año dentro de una oración de la descripción ("Achieved 100% of goal for all 2012 and 2013") | 104 |
| CVs sin puestos etiquetados en la referencia | 15 |
| Otras | 126 |

## 3. Ablación: cuánto aporta cada componente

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

## 4. Siguientes pasos para la ruta de reglas

Correcciones que sugiere el análisis, por puestos afectados en desarrollo. Cada una se mide en desarrollo y, al final, todas juntas una sola vez en prueba.

1. **Encabezados falsos (102 puestos):** no aceptar como encabezado una línea que termina en punto o empieza con minúscula, y pedir estilo (negritas, mayúsculas o tamaño) cuando la coincidencia es solo difusa.
2. **Líneas mezcladas (104 puestos y parte de las descripciones cortas):** partir una línea donde hay un hueco horizontal grande entre palabras. Es análisis de diseño de página clásico.
3. **Años dentro de oraciones (104 puestos de más y descripciones cortadas):** una línea es ancla solo si la fecha está al inicio o al final, o si la línea no es una oración.
4. **Cargo = "Company Name" o vacío (126 puestos):** no elegir como cargo una línea con pistas de empresa, y buscar el cargo una línea más arriba.
5. **Subtítulos dentro de experiencia (parte de 91 puestos, más los 34 encabezados de la regla de estilo):** "Accomplishments:", "Activities Performed:" o "Skills Used:" no cierran la sección si después siguen líneas con fechas; un encabezado que termina en "experience" o "experiencia" es de experiencia.

Además, la métrica del cargo debería castigar las palabras de más (por ejemplo, exigir también similitud de caracteres), para que una corrección no "mejore" por un artefacto como el del separador.

Los 152 puestos sin fechas no se pueden recuperar con un método anclado en fechas. Para ellos haría falta otro enfoque: un **clasificador de líneas aprendido**. Se entrenaría con las etiquetas que da el HTML de Kaggle sin trabajo manual (cargo, fechas, empresa, descripción y encabezado de cada línea del PDF) y con rasgos de diseño: tamaño, negritas, sangría, si tiene fecha, si tiene palabras de cargo. Comparar reglas escritas a mano con reglas aprendidas es el siguiente experimento natural.

## Cómo reproducir

```bash
uv run python -m extraccion.reglas_kaggle     # todo Kaggle: ~2 min la primera vez, 30 s después
uv run python -m extraccion.reglas_ablacion   # ablación y barrido en desarrollo: ~5 min
uv run python -m extraccion.graficas          # figuras
```

Salidas en `salidas/evaluacion/reglas_kaggle/`: `resumen.md`, `por_cv.csv`, `por_puesto.csv` (el primer error de cada puesto) y `ablacion.md`.
