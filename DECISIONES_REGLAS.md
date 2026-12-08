# Cadena de decisiones de las reglas

Dos cadenas:
- **§1** es la experiencia laboral, versiones 1 a 3 (`extraccion/reglas.py`).
- **§2** es el resto del CV (`extraccion/reglas_completo.py`). Parte de los pasos 1 y 2 de la primera y toma su experiencia tal cual.

Cada nombre en `código` es un componente que se puede apagar: `reglas.COMPONENTES` en §1 y `reglas_completo.COMPONENTES_CV` en §2.

## 1. La experiencia (versiones 1 a 3)

| # | Pregunta | Qué reglas deciden (en ese orden) |
|---|---|---|
| 1 | ¿Qué líneas hay y en qué orden? | Agrupar palabras por altura; `columnas`, `columnas_por_documento`, `barra_lateral` |
| 2 | ¿Esta línea es un encabezado, y de qué sección? | Primero el veto `encabezado_no_oracion`; luego a lo más 5 palabras y sin año; léxico exacto o difuso (`encabezado_difuso`); estilo (`encabezado_con_estilo`); "…Experience" (`experiencia_por_nombre`). Al final, `subtitulos` puede deshacer un encabezado |
| 3 | ¿En qué parte del CV busco puestos? | `solo_experiencia` (y `barra_lateral` para no cortar el cuerpo) |
| 4 | ¿Esta línea inicia un puesto? | Primero se preparan las líneas: `rango_partido`, `anio_corto`, `rango_en_tabla`. Luego: si es larga, solo con `fecha_al_inicio`; debe tener fechas que lea la gramática; el veto `fecha_en_oracion`; y `fecha_sola` para fechas sueltas |
| 5 | ¿Qué líneas forman el encabezado de cada puesto? | Hacia arriba: `linea_arriba`, `dos_lineas_arriba`. Hacia abajo, hasta 2 líneas mientras sean cortas, sin viñeta y sin sangría (`sangria`, `vineta_privada`, `parentesis_no_cuenta`); se detiene con `parrafo_continua`. Un puesto nunca toma líneas de otro |
| 6 | ¿En qué piezas se parte cada línea? | `empresa_lugar_cargo`, el corte "Cargo Empresa" (`pistas_empresa`), `celda_derecha`; las fechas se quitan del texto (`fechas_entre_parentesis`, `dia_del_mes`) |
| 7 | ¿Cuál pieza es el cargo? | **El único puntaje**: palabras del léxico de cargos (`lexico_cargos`, `lexico_cargos_ampliado`) menos 2 si tiene pista de empresa. Gana la pieza con más puntos; si empatan, la primera de arriba hacia abajo. Si ninguna tiene puntos, decide `misma_plantilla` |
| 8 | ¿Cuál es la empresa y cuál el lugar? | La primera de las otras piezas con pista de empresa, o si no, la primera. El lugar se separa con " - " o " \| " (`separador_lugar`), luego `guion_lugar` y luego `coma_lugar`; si no hay, se usa la celda derecha. Con una sola pieza "A - B", decide `lado_del_cargo` |
| 9 | ¿Fechas y descripción? | La gramática de fechas da inicio, fin y "actual". La descripción son las líneas desde el fin del encabezado hasta el siguiente puesto, sin viñetas |
| 10 | Limpieza común (igual que para los LLM) | `clean_jobs`: los complementos del cargo y de la empresa pasan a la descripción |

### Resultado

Con el CV inventado B de `COMO_FUNCIONAN_LAS_REGLAS.md` (§7.3), la versión 3 da:

```
('Residente de obra',   'Constructora Sol',        'Hermosillo', 2021-03 a actual)
('Control de calidad',  'Aceros del Norte',        'Hermosillo', 2018-01 a 2021-02)
('Gerente de sucursal', 'Materiales del Pacífico', 'Guaymas',    2015-06 a 2017-12)
```

## 2. El resto del CV (`reglas_completo`)

Las líneas, las columnas y los encabezados del léxico son los de §1, pasos 1 y 2. En cada paso, la primera regla que encuentra algo decide; solo el nombre se elige por tamaño (el más grande), igual que el cargo en §1 se elige por puntaje.

| # | Pregunta | Qué reglas deciden (en ese orden) |
|---|---|---|
| 1 | ¿Qué secciones hay? | Las de §1. Luego `tipos_otros` separa las "otros" por su encabezado: logros, publicaciones, voluntariado, referencias, intereses. Luego tres reglas abren secciones que §1 no ve. `encabezados_en_columnas`: un renglón con dos encabezados ("EDUCACIÓN   CURSOS") abre dos secciones, y cada celda de abajo va a la de su columna. `encabezado_en_renglon`: "OBJETIVO   Obtener…" abre la sección con ese texto. `encabezado_ampliado`: un renglón corto con estilo que termina en palabra de sección ("Key Certifications") abre una sección dentro de otra, con los renglones de su columna. Las dos últimas no se aplican dentro de experiencia |
| 2 | ¿Dónde están los datos de contacto? | La zona de contacto es el bloque inicial, las secciones de contacto y los renglones de la barra lateral. Los renglones con correo de otras secciones cuentan solo si la zona no tiene correo (`correo_solo_en_contacto`). `enlace_partido` une "linkedin.com/in/" con la primera palabra del renglón siguiente |
| 3 | ¿Qué contactos hay? | `contactos`, en este orden: correo; enlaces, cuyo tipo sale del dominio (LinkedIn, GitHub, Behance…, portafolio o sitio web); y teléfonos de 10 a 13 dígitos, o de 8 si llevan etiqueta. Un rango de fechas, 11 dígitos seguidos (así se escribe el NSS) o un renglón con "CURP" o "RFC" no son teléfono. Después, `contacto_palabra` (con `contacto_palabra_en_trozos`): la palabra "LinkedIn" sola, si no hubo enlace de ese tipo |
| 4 | ¿Cuál es el nombre? | Los candidatos salen de los primeros 8 renglones. Antes de probarlos, `nombre_con_credenciales` quita ", MBA". `nombre_mas_grande` pide un renglón al menos 1.15 veces el cuerpo de letra, que parezca nombre: de 2 a 5 palabras con mayúscula, sin dígitos, "@", ":" ni datos de contacto, y sin palabras de cargo ni de empresa. `nombre_muy_grande` admite minúsculas si mide 1.5 veces el cuerpo o más. `nombre_en_dos_renglones` agrega las parejas de renglones seguidos del mismo tamaño. Gana el más grande; si empatan, el de dos renglones. Si no hay ninguno, `nombre_fuera_del_inicio` lo busca en los primeros 40 renglones |
| 5 | ¿Qué es nombre de pila y qué apellidos? | `nombres_de_pila`: con 3 palabras, si la segunda está en la lista de nombres de pila ("Juan Carlos Pérez"), el apellido es la última; si no, las dos últimas. Con 4 o más, las dos últimas. Las partículas ("de la") van con el apellido |
| 6 | ¿Título profesional? | `titulo_junto_al_nombre`: el renglón de abajo o de arriba del nombre, de hasta 8 palabras y sin dígitos ni datos de contacto, que tenga palabra de cargo, más tamaño, negritas o mayúsculas. Si no hay, `titulo_con_palabra_de_cargo` toma el primer renglón corto del inicio con palabra de cargo |
| 7 | ¿Ubicación y otros datos personales? | `ubicacion_por_trozos` primero descarta los renglones del nombre y del título. `datos_por_etiqueta` lee "Edad:", "Nacionalidad:", "Sexo:", "Dirección:", "Fecha de nacimiento:", "29 años" y la disponibilidad para viajar o reubicarse. Sin ubicación con etiqueta, `ubicacion_por_trozos` la busca solo en las secciones de contacto: quita correos, enlaces y teléfonos, parte en iconos, "\|", "•" y paréntesis, y toma el primer trozo que termina en "Ciudad, Estado" o "Ciudad, Estado, País". `identificadores` anota CURP, RFC, NSS, INE o pasaporte, sin el número |
| 8 | ¿Resumen? | `resumen_perfil`: los renglones de las secciones de perfil, también las abiertas en el paso 1 ("OBJETIVO"). Si no hay, `resumen_sin_encabezado` toma el primer párrafo de prosa del bloque inicial: 2 renglones o más, de 6 palabras o más cada uno y del mismo tamaño, con 25 palabras o más en total |
| 9 | ¿Dónde empieza cada estudio? | `educacion`: un renglón abre un estudio nuevo si trae un grado y el estudio abierto ya tiene uno; si trae una institución, no trae grado, y el abierto ya tiene institución; o si es una fecha sola y el abierto ya tiene fechas |
| 10 | ¿Grado, institución, lugar y fechas de cada estudio? | Primero se quitan las fechas, con la misma gramática de §1. `especialidad_repetida`: "Bachelor of Arts : Finance … Finance". `grado_institucion`: la institución empieza en su palabra (Universidad, College, Instituto, CBTIS…). Se extiende hasta 3 palabras con mayúscula hacia atrás y hasta 6 hacia adelante ("University of North Florida"), y se detiene en un signo, un grado, un área de estudio, un dígito o una minúscula. El grado llega hasta ":" (lo que sigue es la especialidad); el lugar es "Ciudad, Estado" después de un separador. El nivel sale de las palabras del grado, de mayor a menor, y si no, de la institución (`bachillerato_tecnico`). `cursos_a_certificaciones`: un estudio que es curso pasa a certificaciones |
| 11 | ¿Elementos de una lista (certificaciones, logros, publicaciones)? | `vinetas_en_renglon`: si hay viñetas a mitad de renglón, la lista va en dos columnas y cada una se lee aparte. Después, un elemento por viñeta o renglón; `numeracion` quita "1."; un renglón en minúscula continúa el anterior. En certificaciones: `punto_y_coma_en_listas` parte en ";"; `emisor_con_anio` lee "Platzi (2022) Curso…"; si no, el emisor va después de " - " o "\|", o en una ", X" final con palabra de emisor (Coursera, Universidad…). El tipo (diplomado, taller, certificación, curso) sale de sus palabras o del encabezado |
| 12 | ¿Idiomas? | `idiomas`, en la sección de idiomas: el nombre del idioma y el texto del nivel hasta el siguiente idioma. Si el nivel va antes ("Fluent in English and French"), se sigue la cadena hacia atrás. `nivel_mcer`: A1–C2 escrito, o la tabla del prompt (básico A2 … nativo); con varios, el más bajo. Fuera de la sección, también un renglón "Idiomas: …". Si el CV no tiene sección de idiomas, `idioma_con_nivel` toma trozos cortos con idioma y nivel ("English - Fluent"). Dentro de la sección, `idiomas_sin_idioma` manda a habilidades los renglones cortos sin idioma ("Excel") |
| 13 | ¿Qué piezas son habilidades? | `subtitulo_en_habilidades` quita los títulos de grupo (más grandes que la lista). Luego las celdas de la tabla, y `huecos_en_habilidades` parte en los huecos anchos; un renglón en minúscula continúa la celda de arriba. Si hay tantas comas como renglones, `lista_con_comas` une los renglones antes de partir (`etiqueta_por_vineta`: cada viñeta va aparte y sin su etiqueta). Se quita la etiqueta ("Lenguajes:") y se parte en "•", "\|", comas y ";" fuera de paréntesis. `parentesis_con_lista` separa "Bases de datos (MySQL, Oracle)". `tecnologias_en_puestos` suma los renglones "Tecnologías: …" de los puestos |
| 14 | ¿Categoría de cada habilidad? | `categoria_habilidad`: el término de varias palabras más largo del léxico (660 términos en 11 categorías); si no hay, la primera palabra que esté en el léxico; si no, habilidad blanda si tiene palabra de habilidad personal; si no, "otra" |
| 15 | ¿Proyectos, referencias y lo demás? | `proyectos`: un proyecto empieza en un renglón corto sin viñeta, que no empieza en minúscula ni termina en punto; lo que sigue es su descripción. `listas_simples`: referencias (un renglón con nombre propio y, abajo, su cargo o empresa), logros, publicaciones, intereses y "otros" con su encabezado |
| 16 | ¿Experiencia? | La de §1, sin cambios. `modalidad_tipo` agrega la modalidad (remoto, híbrido) y el tipo (prácticas, independiente, voluntariado) por sus palabras |
| 17 | Al final | Los años de experiencia ("6 años de experiencia") y la expectativa salarial por su etiqueta. Se borran de toda la salida los números de CURP, RFC y NSS. Después, la misma validación y limpieza que para los LLM (`schema.FullExtraction`, `clean_extraction`) |

### Resultado

Con un CV inventado (C), escrito en HTML para que active varias reglas de la segunda ronda y convertido a PDF con Edge:

```
ANA SOFÍA                                          ← letra 2.4 veces el cuerpo, negritas
RUIZ PEÑA, MBA                                     ← igual
Ingeniera en Sistemas                              ← 1.4 veces el cuerpo
662 123 4567  •  ana.ruiz@correo.mx  •  Hermosillo, Sonora
LinkedIn: linkedin.com/in/
ana-ruiz-dev
Ingeniera en sistemas con seis años de experiencia en desarrollo web y análisis de datos para empresas de manufactura y
comercio. Me interesa liderar proyectos de automatización y mejorar los procesos de la empresa con datos confiables.

EXPERIENCIA
Grupo Industrial del Norte, Hermosillo                                          Mar 2021 – Actualidad
Desarrolladora web
    • Desarrollo de sistemas internos de inventario y reportes para la gerencia de planta.
    Tecnologías: Python, Django, PostgreSQL
Comercializadora del Pacífico, Guaymas                                          Ene 2019 – Feb 2021
Analista de datos
    • Tableros de ventas semanales y limpieza de la base de clientes de la región.

EDUCACIÓN                                     CURSOS
Ingeniería en Sistemas Computacionales        Scrum Master; ITIL Foundation
Instituto Tecnológico de Hermosillo           Platzi (2022) Curso de Power BI
2014 – 2019                                   1. Curso de Python para datos
Técnico en Programación
CBTIS 132, Hermosillo
2011 – 2014

HABILIDADES
Programación y datos                               ← más grande que la lista
Python        SQL        Power BI        Excel
Bases de datos (MySQL, PostgreSQL, MongoDB)
Personales                                         ← más grande que la lista
Trabajo en equipo, liderazgo, comunicación

IDIOMAS
Inglés: Avanzado (B2)
Francés: Básico
```

Salida de las reglas. En la tercera columna están las reglas que deciden cada campo: con cualquiera de ellas apagada, el campo sale distinto.

| Campo | Resultado | Lo decidieron |
|---|---|---|
| Secciones | contacto (sin encabezado), experiencia, educación, certificaciones ("CURSOS"), habilidades, idiomas | `encabezados_en_columnas`: sin ella, "EDUCACIÓN CURSOS" es una sola sección y cada renglón mezcla un estudio con un curso ("Ingeniería en Sistemas Computacionales Scrum Master; ITIL Foundation") |
| Nombre | "ANA SOFÍA" · "RUIZ PEÑA" | `nombre_mas_grande`, `nombre_en_dos_renglones`, `nombre_con_credenciales` (sin ella, el nombre es solo "ANA SOFÍA", partido en nombre "ANA" y apellidos "SOFÍA", y el título es "RUIZ PEÑA, MBA") |
| Título | "Ingeniera en Sistemas" | `titulo_junto_al_nombre` |
| Ubicación | "Hermosillo, Sonora" | `ubicacion_por_trozos` (dentro de `datos_por_etiqueta`) |
| Contactos | ana.ruiz@correo.mx · 662 123 4567 · linkedin.com/in/ana-ruiz-dev | `contactos`, `enlace_partido` |
| Resumen | El párrafo sin encabezado | `resumen_sin_encabezado` |
| Experiencia | Desarrolladora web · Grupo Industrial del Norte · Hermosillo · 2021-03 a actual; Analista de datos · Comercializadora del Pacífico · Guaymas · 2019-01 a 2021-02 | §1 (versión 3) |
| Educación | Ingeniería en Sistemas Computacionales · Instituto Tecnológico de Hermosillo · licenciatura · 2014–2019 ✓; **"Técnico en Programación" (técnico, sin institución) y "CBTIS" (bachillerato, sin grado, 2011–2014) quedan como dos estudios** ✗ | `educacion`, `grado_institucion`, `encabezados_en_columnas` |
| Certificaciones | Scrum Master · ITIL Foundation · Curso de Power BI (Platzi, 2022) · Curso de Python para datos | `certificaciones`, `punto_y_coma_en_listas`, `emisor_con_anio`, `numeracion` |
| Idiomas | Inglés, "Avanzado (B2" ✗, B2 · Francés, "Básico", A2 | `idiomas`, `nivel_mcer` |
| Habilidades | Python, SQL, Power BI, Excel, Bases de datos, MySQL, PostgreSQL, MongoDB, Trabajo en equipo, liderazgo, comunicación y Django, que viene del renglón "Tecnologías" del puesto. Las categorías son correctas | `habilidades`, `subtitulo_en_habilidades` (quita "Programación y datos" y "Personales"), `parentesis_con_lista`, `tecnologias_en_puestos`, `categoria_habilidad` |

En este CV deciden 23 de los 47 componentes. Los dos errores también se pueden rastrear hasta la regla que los causa:

- **El CBTIS.**
  - "cbtis" está en la lista de palabras de grado de bachillerato y también en la de instituciones, así que el renglón "CBTIS 132, Hermosillo" cuenta como grado.
  - El estudio abierto ya tenía uno ("Técnico en Programación"), así que el paso 9 abre otro estudio.
  - Grado e institución nunca quedan juntos, y `bachillerato_tecnico` no llega a aplicarse. Esto explica, al menos en este diseño, por qué la ablación de `REGLAS_CV_COMPLETO.md` §6 no la ve activarse.
  - Además, la institución se corta en el dígito ("132") y "Hermosillo" no se toma como lugar: después de la coma no hay estado.
- **"Avanzado (B2".** La limpieza del texto del nivel quita los signos de los extremos, y con ellos el paréntesis de cierre. El nivel MCER (B2) sale bien.

No se corrigieron. La mitad de control y la partición de prueba de Kaggle se midieron con estas reglas así, y corregirlas pide medir de nuevo en desarrollo y en la mitad de diseño.

## 3. Qué tan explicables son

**Lo que las hace explicables:**
- **Cada decisión tiene nombre.** Son 33 componentes en la experiencia y 47 en el resto del CV, cada uno con una descripción de una línea, un comentario y un ejemplo en el código.
- **Cada regla se puede apagar.** Así se mide qué aporta (ablación) y qué decidió en un CV concreto, como en la tabla de arriba.
- **Son deterministas:** el mismo PDF da siempre la misma salida.
- **Casi no hay puntajes:** las reglas se prueban en orden y la primera que encuentra algo decide. Las excepciones son el nombre (el renglón más grande) y el cargo (el puntaje de §1, paso 7).
- **Usan lo que una persona ve en el CV:** tamaño de letra, posición, huecos, viñetas y palabras.
- **Un error se rastrea a la regla que lo causa,** como los dos de arriba, y se corrige en esa regla.

Un LLM no da nada de esto: no se puede saber qué parte de él decidió un campo.

**Lo que cuesta explicar:**
- **Son muchas:** 80 componentes entre las dos cadenas, más los léxicos escritos a mano. Solo el resto del CV usa 660 términos de habilidades, 343 nombres de pila, 131 palabras de áreas de estudio y 53 nombres de idiomas. Cada entrada se entiende sola, pero el conjunto no se puede revisar de un vistazo.
- **Los umbrales son elegidos a mano:** 1.15 y 1.5 veces el cuerpo de letra, 25 palabras, 7 palabras, 40 renglones, un cuarto de página. Cada uno se puede justificar con un ejemplo, pero en el CV completo no se barrieron, como sí se hizo en la versión 1 (`EXPERIMENTO_REGLAS.md`).
- **Las reglas interactúan.** Una regla anterior puede impedir que otra se aplique, como el CBTIS con `bachillerato_tecnico`. La ablación de uno en uno no ve esas dependencias.
- **Educación es la parte más difícil de seguir.** Separar grado, institución, especialidad y lugar en un mismo renglón toma unas 120 líneas de código con varias condiciones juntas (`split_institution`, `education_item`). Contactos, idiomas, secciones y datos personales se explican en una o dos frases cada uno; habilidades, en un párrafo.
