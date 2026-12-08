# Reglas para el CV completo (sin LLM)

Corte al 6 de diciembre de 2026 · Experimento 20 de `AVANCES.md`

**Pregunta:** las reglas (versión 3) solo extraían secciones y experiencia. ¿Hasta dónde llegan si extraen **todo el CV**, con el mismo esquema que los LLM: datos personales, contactos, resumen, educación, certificaciones, idiomas, habilidades, proyectos y las demás listas?

Todo se hizo sin llamar a ninguna API: las respuestas de los LLM son las guardadas (API: Claude Haiku 5.5 con el prompt v3.3; local: Qwen3.5-9B) y la clave de los CVs reales es la de Claude Opus 5.5 que ya existía.

---

## Resumen

| | Reglas (sin LLM) | LLM local (Qwen3.5-9B) | API (Haiku 5.5, v3.3) |
|---|---|---|---|
| **Kaggle, partición de prueba (1,237 CVs), contra el HTML** | | | |
| Título profesional correcto | 96.4 % | — | — |
| Resumen: similitud | 97.8 % | — | — |
| Educación F1 | 85.6 % | — | — |
| Habilidades F1 | 90.0 % | — | — |
| Idiomas F1 (solo la sección de idiomas cuenta, ver §3) | 84.5 % | — | — |
| Certificaciones F1 | 60.4 % | — | — |
| **CVs reales con texto, mitad de control (8 CVs no vistos), acuerdo con la clave de Opus** | | | |
| Datos personales correctos (los 10 campos) | 85.0 % | 96.2 % | 97.5 % |
| Contactos F1 | 97.8 % | 100.0 % | 100.0 % |
| Resumen: similitud | 77.7 % | 100.0 % | 100.0 % |
| Educación F1 | 58.8 % | 91.7 % | 100.0 % |
| Idiomas F1 | 100.0 % | 100.0 % | 100.0 % |
| Habilidades F1 | 77.7 % | 92.1 % | 94.3 % |
| Certificaciones F1 | 35.3 % | 66.7 % | 75.0 % |
| Segundos por CV | **~0.45** | 76 | 26 |
| Costo por CV | **$0** | **$0** | $0.006 |

**Conclusiones:**

- **En la plantilla de Kaggle las reglas extraen casi todo el CV:** título, resumen, habilidades y educación entre 86 % y 98 %, y se sostienen en los 1,237 CVs de prueba, que no se vieron (diferencias de menos de un punto contra desarrollo). Lo más difícil son las certificaciones (60 %): los cursos escritos dentro de educación y el corte de los renglones.
- **En CVs reales, las reglas se acercan a los LLM en lo que tiene forma fija:** contactos (98 % en control), idiomas (100 %), nombre (88 %) e identificadores oficiales (ninguno copiado). Se quedan lejos en lo que depende del diseño: educación (59 %), certificaciones (35 %), ubicación (50 %) y título profesional (63 %).
- **La segunda ronda de reglas, escrita viendo solo la forma de 11 CVs reales, ayudó mucho en esos 11** (habilidades de 52 % a 84 %, certificaciones de 54 % a 94 %, nombre de 36 % a 91 %), **pero menos en los otros 8**: en certificaciones, 94 % en diseño contra 35 % en control. Es la misma lección de la versión 3: cada CV real trae su propio diseño.
- **Las cifras dependen de la convención de la referencia.** Contra el HTML de Kaggle, las reglas (que copian sus secciones) ganan a los LLM en varios campos del banco; contra la clave de Opus, los LLM (que siguen el mismo prompt que la clave) ganan en todos. Ninguna de las dos referencias está revisada a mano.

## 1. Qué se midió y cómo

### 1.1 El esquema

Las reglas llenan el mismo esquema que los LLM (`schema.FullExtraction`, el del prompt v3.3) y pasan por la misma limpieza en código (`score.clean_extraction`). Así se puntúan con las mismas funciones que los LLM. La experiencia y las secciones son las de la versión 3 de las reglas, sin cambios; lo nuevo es todo lo demás.

### 1.2 Las referencias

| Datos | Referencia | Qué mide |
|---|---|---|
| Kaggle (2,484 CVs de LiveCareer, en inglés) | El HTML de cada CV (`extraccion/referencia_completa.py`): título profesional (el campo del nombre, porque Kaggle está anonimizado), resumen, educación (con sus campos marcados), habilidades, idiomas y certificaciones | Exactitud contra el HTML, en las particiones vistos (24), desarrollo (1,223) y prueba (1,237) |
| Banco de prueba (40 PDFs con texto: 20 originales, 10 en español, 10 en dos columnas) | La misma referencia del HTML (la de los PDFs en español sale de su HTML traducido) | Reglas contra los LLM con una referencia independiente de los prompts |
| 22 CVs reales (Necodex) | La clave de Claude Opus 5.5 (prompt v3.2), **sin revisión humana** | Acuerdo con la clave, no exactitud; en dos mitades fijas (`reglas_reales.split`, semilla 42) |

En Kaggle no hay datos personales ni contactos (están quitados), así que esos campos solo se miden en los CVs reales.

**Convenciones de la referencia de Kaggle** (en `referencia_completa.py`):
- Un estudio de EDUC cuyo título es un curso o un certificado ("Certificate in Accounting") va en certificaciones, como pide el prompt de los LLM.
- Los idiomas salen solo de la sección LANG. Un "Fluent in Spanish" en Skills no está en la referencia, aunque el prompt pide "cada idioma que el CV mencione" (§3.1).
- Las habilidades son las piezas de SKLL y HILT, separadas por renglón, elemento de lista, coma o punto y coma (fuera de paréntesis).

### 1.3 Cómo se usaron los datos

Para no sobreajustar, cada conjunto tuvo un papel fijo:

| Conjunto | Uso |
|---|---|
| Kaggle, desarrollo | Escribir y ajustar la primera ronda de reglas (componentes `tipos_otros` a `modalidad_tipo`), con ejemplos reales de Kaggle, que es público |
| Mitad de diseño (11 CVs reales) | Segunda ronda (`encabezados_en_columnas` a `bachillerato_tecnico`). Se analizó **sin leer su texto**: solo posiciones, tamaños, conteos y `reglas_reales.shape`, que cambia cada palabra por su clase ("Analista de datos" → "analista de a") |
| Kaggle, prueba | Se midió una vez, al final. Es su tercer uso: ya se había medido con las versiones 2 y 3 de la experiencia, pero es el primero para los campos nuevos |
| Mitad de control (11 CVs reales) | Se midió una vez, al final, sin analizarla. Es su segundo uso: ya se había medido la experiencia de la versión 3, pero es el primero para los campos nuevos |

## 2. Cómo funcionan las reglas

El código está en `extraccion/reglas_completo.py`. El orden exacto en que se aplica cada regla, con un CV inventado de ejemplo y qué regla decidió cada campo, está en `DECISIONES_REGLAS.md` §2. Las reglas parten de las palabras del PDF con su posición y estilo (las mismas de las reglas de la experiencia) y siguen estos pasos:

1. **Secciones.** Las de la versión 3 (líneas, columnas, barra lateral y encabezados del léxico bilingüe), más tres arreglos para diseños que la versión 3 no ve (§2.2).
2. **Zonas de contacto.** El bloque inicial (antes del primer encabezado), las secciones de contacto y la barra lateral.
3. **Cada campo sale de su sección,** con expresiones regulares, léxicos y la posición de las palabras: contactos y datos personales de las zonas de contacto, el resumen del perfil, los estudios de educación, etc.
4. **Limpieza:** los números de identificación oficial (CURP, RFC, NSS) se borran de toda la salida, y se valida el esquema.

Cada idea es un **componente con nombre** que se puede apagar (`reglas_completo.COMPONENTES_CV`), con un comentario y un ejemplo en el código.

### 2.1 Primera ronda: escrita con Kaggle (desarrollo)

| Campo | Componente | Qué hace (ejemplo) |
|---|---|---|
| Secciones | `tipos_otros` | Las secciones "otros" se separan por su encabezado: "Accomplishments" es logros, "References" es referencias, "Hobbies" es intereses |
| Contactos | `contactos` | Correo, teléfono (10 a 13 dígitos, u 8 con etiqueta), WhatsApp, LinkedIn, GitHub, portafolio y sitios web con expresiones regulares. "ASP.NET" no es un sitio; "2019 - 2021" no es un teléfono; 11 dígitos seguidos son un NSS, no un teléfono |
| | `contacto_palabra` | Un enlace que solo se ve como palabra ("LinkedIn") es un contacto con esa palabra |
| Datos personales | `nombre_mas_grande` | El nombre es la línea más grande del inicio, sin dígitos, datos de contacto ni palabras de cargo |
| | `titulo_junto_al_nombre` | El título profesional es la línea corta junto al nombre ("HR ADMINISTRATOR"), o la primera línea si no hay nombre |
| | `datos_por_etiqueta` | "Edad: 29 años", "Sexo: Femenino", "Fecha de nacimiento: 12/03/1990" → 1990-03-12, "Disponibilidad para viajar" |
| | `identificadores` | "CURP: ..." → se anota el tipo (CURP); el número se borra de toda la salida |
| Resumen | `resumen_perfil` | Las líneas de las secciones de perfil ("Summary", "Objetivo") |
| Educación | `educacion` | Un estudio empieza en un grado ("Bachelor of Science") o una institución ("University") que el estudio abierto ya tenía, o en una fecha suelta |
| | `grado_institucion` | "Bachelor of Arts : Finance University of Maryland - City , State" → grado, especialidad, institución y lugar |
| | `especialidad_repetida` | "Bachelor of Arts : Elementary Education University of North Florida Elementary Education": la especialidad repetida marca dónde termina la institución |
| | `cursos_a_certificaciones` | "Certificate in Accounting" escrito en educación va a certificaciones |
| Certificaciones | `certificaciones` | Un elemento por renglón o viñeta; el emisor después de " - " o "\|" ("Scrum Master - Scrum Alliance") |
| Idiomas | `idiomas` | Los nombres de idiomas de la sección de idiomas con el texto de su nivel ("English (fluent) Arabic (fluent)") |
| | `nivel_mcer` | La tabla del prompt: básico A2, intermedio B1, intermedio alto B2, avanzado C1, fluido o bilingüe C2, nativo; con varios, el más bajo |
| Habilidades | `habilidades` | Las piezas de la sección: celdas de la tabla, viñetas, comas y punto y coma (fuera de paréntesis) |
| | `lista_con_comas` | Si la sección es una lista con comas, sus renglones se unen antes de partirla (una habilidad puede cortarse entre renglones) |
| | `tecnologias_en_puestos` | "Tecnologías: Python, Django, AWS" dentro de un puesto también son habilidades (como pide el prompt) |
| | `categoria_habilidad` | La categoría con un léxico escrito a mano con las categorías del prompt ("React" → framework_frontend, "Trabajo en equipo" → habilidad_blanda) |
| Otras listas | `listas_simples` | Logros, publicaciones, intereses y otros: un elemento por renglón o viñeta |
| | `proyectos` | Un proyecto empieza en un renglón corto sin viñeta; lo que sigue es su descripción |
| Experiencia | `modalidad_tipo` | Modalidad (remoto, híbrido) y tipo del puesto (prácticas, independiente, voluntariado) por sus palabras |

En desarrollo, lo que más costó fue la institución en educación. La primera versión la buscaba desde su palabra clave hacia adelante, y fallaba cuando la palabra va al final ("DePaul University"): la institución salía bien en 25.8 % de los estudios. Con la extensión acotada hacia atrás y hacia adelante, las palabras de áreas de estudio y la especialidad repetida, sube a 71.4 %.

### 2.2 Segunda ronda: diagnóstico de la mitad de diseño

Con la primera ronda, la mitad de diseño quedaba así: nombre 36 %, resumen 64 %, habilidades 52 %, certificaciones 54 %, idiomas 47 %. El diagnóstico se hizo por campo y por CV, con conteos de dónde estaban los elementos de la clave que faltaban ("faltan por sección: {'contacto': 10}") y la forma de esos renglones. Cada causa se volvió un componente (los ejemplos son inventados):

| Causa encontrada (forma) | Componente | Qué hace |
|---|---|---|
| Dos encabezados en el mismo renglón, uno por columna | `encabezados_en_columnas` | "EDUCACIÓN &nbsp;&nbsp;&nbsp;&nbsp; CURSOS" abre dos secciones; cada celda de los renglones que siguen va a la de su columna |
| Encabezado al inicio de un renglón con texto (diseño con títulos a la izquierda) | `encabezado_en_renglon` | "OBJETIVO &nbsp;&nbsp; Obtener un puesto..." abre la sección de perfil con ese texto |
| Subtítulos con estilo dentro de otra sección | `encabezado_ampliado` | "Key Certifications" dentro de educación, o "INFORMÁTICA" dentro de idiomas, abren su sección (solo con los renglones de su columna) |
| Resumen sin encabezado | `resumen_sin_encabezado` | Sin sección de perfil, el primer párrafo de prosa del bloque inicial (dos renglones o más, 25 palabras o más) |
| Enlace de LinkedIn cortado entre dos renglones | `enlace_partido` | "linkedin.com/in/" + "ana-ruiz-123/" del renglón siguiente |
| Correos de empresas o referencias contados como del candidato | `correo_solo_en_contacto` | Los correos de fuera de las zonas de contacto solo cuentan si ahí no hay ninguno |
| Palabras de enlace entre iconos | `contacto_palabra_en_trozos` | "&#xF0E1; LinkedIn &nbsp; &#xF09B; GitHub": cada trozo por separado; "PORTFOLIO" en mayúsculas es un título, no un enlace |
| Nombre en dos renglones del mismo tamaño | `nombre_en_dos_renglones` | "ANA SOFÍA" / "RUIZ PEÑA" son un solo nombre |
| Nombre con credenciales | `nombre_con_credenciales` | "Ana Ruiz, MBA" → "Ana Ruiz" |
| Barra lateral antes del nombre | `nombre_fuera_del_inicio` | Si el inicio no tiene nombre, la línea más grande de los primeros 40 renglones (al menos 1.5 veces el cuerpo de letra) |
| Una palabra del nombre en minúsculas | `nombre_muy_grande` | En una línea al menos 1.5 veces el cuerpo de letra se aceptan minúsculas |
| Nombre y apellidos mal partidos | `nombres_de_pila` | Con tres palabras: "Juan Carlos Pérez" (la segunda es un nombre de pila común) → apellido "Pérez"; "Ana Pérez López" → apellidos "Pérez López", en cualquier idioma |
| Título profesional lejos del nombre | `titulo_con_palabra_de_cargo` | El primer renglón corto del inicio con una palabra de cargo ("ARCHITECT") |
| Ubicación entre iconos, con tres partes o con código postal | `ubicacion_por_trozos` | "☎ 662 123 4567 &nbsp; ⌂ Hermosillo, Sonora, México" → "Hermosillo, Sonora, México"; solo en las secciones de contacto (no en la barra lateral, donde "Python, Java, SQL" parecería una ubicación) y nunca del renglón del nombre |
| Idiomas fuera de una sección de idiomas | `idioma_con_nivel` | Si el CV no tiene sección de idiomas: "Inglés: Avanzado", "100% English/Spanish", "Hablo los idiomas inglés y francés". "Language Arts" es una materia, no un idioma |
| Habilidades bajo el encabezado de idiomas | `idiomas_sin_idioma` | En la sección de idiomas, los renglones cortos sin idioma ni nivel ("Excel", "AutoCAD") son habilidades |
| Habilidades separadas solo por espacio | `huecos_en_habilidades` | "Python &nbsp;&nbsp;&nbsp; Java &nbsp;&nbsp;&nbsp; SQL": un hueco de más de 0.6 veces el cuerpo de letra (18 puntos contra 2.5 de un espacio) separa dos habilidades |
| Títulos de grupo contados como habilidades | `subtitulo_en_habilidades` | "Programming & Data", más grande que la lista y sin huecos anchos, es el título de un grupo |
| Listas entre paréntesis | `parentesis_con_lista` | "Bases de datos (MySQL, Oracle, MongoDB)" → cuatro habilidades, como pide el prompt ("una por entrada") |
| Etiquetas en medio de una lista con comas | `etiqueta_por_vineta` | "• Cloud & DevOps: AWS, Azure." / "• Bases de datos: MySQL": cada viñeta va aparte y pierde su etiqueta |
| Listas en dos columnas con viñetas a mitad de renglón | `vinetas_en_renglon` | Cada columna (cortada en la x de esas viñetas) se lee por separado |
| Elementos numerados | `numeracion` | "1. Curso de Python" → "Curso de Python" |
| Varias certificaciones en un renglón | `punto_y_coma_en_listas` | "Scrum Master; ITIL Foundation" son dos |
| Emisor y año antes del nombre | `emisor_con_anio` | "CANACINTRA (2019) Curso de soldadura" → emisor CANACINTRA, fecha 2019 |
| Bachillerato técnico | `bachillerato_tecnico` | "Técnico en Programación" en un CBTIS, CETIS o CONALEP es bachillerato, como dice el prompt |

Además se corrigió un error del léxico de categorías: los términos de varias palabras ("ciencia de datos", "react native") se partían en palabras sueltas, así que "de" contaba como inteligencia artificial y "React" como móvil. Con el léxico corregido y ampliado (términos generales de datos, herramientas y habilidades blandas, escritos a mano), la categoría correcta en la mitad de diseño sube de 52 % a 74 %.

Lo que no se pudo resolver con reglas en la mitad de diseño:
- un nombre que no está en la capa de texto (es una imagen);
- habilidades escritas como oraciones ("Me gusta trabajar en equipo..."), que la clave resume;
- tecnologías mencionadas en la prosa de los puestos que la clave sí tomó, aunque el prompt dice que no;
- diseños de tres columnas con encabezados mezclados.

## 3. Kaggle: los 2,484 CVs contra el HTML

| Métrica | Vistos (24) | Desarrollo (1,223) | Prueba (1,237) |
|---|---|---|---|
| Título profesional correcto | 95.8 % | 95.2 % | 96.4 % |
| Resumen: similitud | 97.5 % | 98.2 % | 97.8 % |
| Educación: precisión | 90.9 % | 88.3 % | 87.7 % |
| Educación: exhaustividad | 83.3 % | 84.0 % | 83.6 % |
| Educación F1 | 87.0 % | 86.1 % | 85.6 % |
| Educación: título correcto | 82.5 % | 78.9 % | 78.1 % |
| Educación: institución correcta | 57.5 % | 71.4 % | 67.9 % |
| Educación: fecha de término correcta | 75.0 % | 87.8 % | 87.3 % |
| Habilidades: precisión | 93.3 % | 94.1 % | 94.8 % |
| Habilidades: exhaustividad | 92.6 % | 85.1 % | 85.6 % |
| Habilidades F1 | 93.0 % | 89.4 % | 90.0 % |
| Idiomas: precisión | 100.0 % | 79.6 % | 75.7 % |
| Idiomas: exhaustividad | 100.0 % | 96.8 % | 95.6 % |
| Idiomas F1 | 100.0 % | 87.4 % | 84.5 % |
| Certificaciones: precisión | 80.0 % | 55.5 % | 53.7 % |
| Certificaciones: exhaustividad | 61.5 % | 71.5 % | 68.9 % |
| Certificaciones F1 | 69.6 % | 62.5 % | 60.4 % |

Tiempo: 51 s para los 2,484 CVs, desde las palabras ya leídas (en paralelo). La referencia tiene idiomas en 116 CVs de cada partición y certificaciones en 321 (desarrollo) y 313 (prueba); lo que las reglas encuentran en los demás CVs cuenta como de más.

**Prueba queda cerca de desarrollo en todo:** a menos de un punto en la mayoría de las métricas, y a lo más 3.5 puntos abajo (institución en educación; idiomas −2.9 de F1 y certificaciones −2.1). Las reglas no se sobreajustaron a desarrollo.

### 3.1 Por qué baja la precisión de idiomas

Sin el componente `idioma_con_nivel`, la precisión de idiomas en desarrollo es 97.6 %; con él, 79.6 %. El componente agrega 62 idiomas que no están en la referencia. Se revisó a mano una muestra de 21 (Kaggle es público): **casi todos son idiomas que la persona dice hablar**, escritos fuera de una sección de idiomas ("Fluent in French and English" en Skills, "Bilingual (English/Spanish)", "I am fluent in Spanish"). En algunos, el texto del nivel queda mal ("and Bilingual").

El prompt de los LLM pide "cada idioma que el CV mencione", pero la referencia del HTML solo toma la sección LANG. La caída es sobre todo de la convención de la referencia. El componente se quedó porque en la mitad de diseño sube el F1 de idiomas de 70 % a 92 %.

Al revisar la muestra se corrigieron dos cosas:
- "English Language Arts" o "English Language Learners" son materias, no idiomas: la palabra "language" ya no cuenta como mención de un idioma;
- en "Fluent in French and English", el nivel del segundo idioma era "Fluent in French"; ahora el nivel se busca antes del primer idioma de la cadena.

### 3.2 Por qué las certificaciones se quedan en 60 %

En desarrollo, de las 471 certificaciones de más, 278 salen de la propia sección de certificaciones. La razón principal es que el HTML corta los elementos distinto que el PDF:
- renglones que continúan el elemento de arriba ("Resources Association");
- listas de habilidades bajo un encabezado de certificaciones ("JavaScript, REXX and...").

De las 234 que faltan, 110 están en educación: son cursos que la referencia manda a certificaciones y que las reglas dejan como estudio o juntan con el estudio de arriba ("Teacher Certification", "Certification in Baking and Pastry").

La referencia también tiene fragmentos ("Clearinghouse for the", "08/2015"), así que el techo de esta métrica es menor que 100 %.

## 4. Banco de prueba: reglas contra LLM, contra el HTML

Los 40 PDFs con texto del banco (los mismos con que se compararon las rutas en la experiencia), contra la referencia del HTML:

| Métrica | Reglas | LLM local (Qwen3.5-9B) | API (Haiku 5.5, v3.3) |
|---|---|---|---|
| Título profesional correcto | 85.0 % | 72.5 % | 75.0 % |
| Resumen: similitud | 85.1 % | 92.1 % | 92.5 % |
| Educación F1 | 77.2 % | 74.3 % | 84.6 % |
| Educación: título correcto | 71.4 % | 45.6 % | 60.3 % |
| Educación: institución correcta | 39.3 % | 82.4 % | 85.7 % |
| Educación: fecha de término correcta | 69.6 % | 75.0 % | 82.5 % |
| Habilidades F1 | 81.7 % | 75.0 % | 66.4 % |
| Idiomas F1 | 100.0 % | 64.3 % | 56.2 % |
| Certificaciones F1 | 69.5 % | 49.3 % | 37.5 % |

Por formato (detalle en `salidas/evaluacion/reglas_completo/banco.md`):
- **Originales (20):** las reglas ganan en habilidades (92.9 % contra 71.9 % de la API) e idiomas, y pierden en institución (57.6 % contra 88.9 %).
- **En español (10):** las reglas encuentran la mitad de los estudios (exhaustividad 52.9 %), porque las palabras de grado e institución traducidas no siempre están en sus léxicos.
- **Dos columnas (10):** todas las rutas bajan. Las reglas casi nunca separan la institución (7.1 %), porque el grado y la institución quedan en celdas distintas.

**Esta tabla favorece a las reglas por construcción:** copian las secciones del HTML tal como están, mientras que los LLM siguen las convenciones del prompt, que son otras. Los LLM:
- separan "Bases de datos (MySQL, Oracle)" en dos habilidades;
- agregan los idiomas que el CV menciona fuera de su sección (por eso su precisión de idiomas es 43–53 %);
- resumen o reordenan títulos ("B.S. in Finance" contra "Bachelor of Science : Finance").

Lo que sí dice la tabla es que las reglas **no pierden información** respecto al HTML en la plantilla de Kaggle. Para comparar con la convención de los LLM está la sección 5.

## 5. CVs reales: acuerdo con la clave de Opus

Solo los CVs con capa de texto (las reglas no tienen OCR: 3 de los 22 son escaneos, todos en la mitad de control).

![CV completo en CVs reales: reglas contra LLM por campo, en cada mitad](docs/graficas/reglas_cv_completo.png)

En la mitad de diseño las reglas quedan cerca de los LLM en casi todo; en la de control, que no se vio, solo en idiomas y contactos. La distancia crece hacia abajo: lo que depende del diseño de cada CV (educación, certificaciones y experiencia) es donde las reglas no generalizan.

### 5.1 Mitad de diseño (11 CVs): antes y después de la segunda ronda

| Métrica | Reglas, primera ronda | Reglas, segunda ronda | LLM local | API (v3.3) |
|---|---|---|---|---|
| Nombre correcto | 36.4 % | 90.9 % | 90.9 % | 100.0 % |
| Apellidos correctos | 36.4 % | 90.9 % | 90.9 % | 90.9 % |
| Título profesional correcto | 36.4 % | 72.7 % | 90.9 % | 81.8 % |
| Ubicación correcta | 36.4 % | 72.7 % | 81.8 % | 100.0 % |
| Datos personales correctos (los 10 campos) | 72.7 % | 90.9 % | 95.5 % | 97.3 % |
| Contactos F1 | 77.1 % | 90.3 % | 98.5 % | 92.5 % |
| Resumen: similitud | 63.6 % | 93.6 % | 100.0 % | 100.0 % |
| Educación F1 | 82.6 % | 82.6 % | 95.8 % | 97.9 % |
| Educación: nivel correcto | 73.7 % | 73.7 % | 87.0 % | 100.0 % |
| Idiomas F1 | 47.1 % | 91.7 % | 92.9 % | 96.3 % |
| Habilidades F1 | 52.0 % | 83.7 % | 90.1 % | 95.9 % |
| Habilidad: categoría correcta | 77.5 % * | 74.0 % | 86.0 % | 90.1 % |
| Certificaciones F1 | 53.8 % | 94.1 % | 93.8 % | 94.1 % |
| Proyectos F1 | 26.7 % | 40.0 % | 66.7 % | 66.7 % |
| Números de identificación copiados | 0 | 0 | 0 | 0 |

\* Con el léxico de categorías ya corregido, que no es un componente; con el léxico anterior era 52 %. La categoría se mide solo en las habilidades emparejadas, y la primera ronda empareja menos y más fáciles.

### 5.2 Mitad de control (8 CVs con texto, no vistos)

| Métrica | Reglas | LLM local | API (v3.3) |
|---|---|---|---|
| Nombre correcto | 87.5 % | 100.0 % | 100.0 % |
| Apellidos correctos | 75.0 % | 100.0 % | 100.0 % |
| Título profesional correcto | 62.5 % | 87.5 % | 87.5 % |
| Ubicación correcta | 50.0 % | 87.5 % | 87.5 % |
| Datos personales correctos (los 10 campos) | 85.0 % | 96.2 % | 97.5 % |
| Identificadores oficiales correctos | 100.0 % | 87.5 % | 100.0 % |
| Contactos F1 | 97.8 % | 100.0 % | 100.0 % |
| Resumen: similitud | 77.7 % | 100.0 % | 100.0 % |
| Educación F1 | 58.8 % | 91.7 % | 100.0 % |
| Educación: nivel correcto | 100.0 % | 100.0 % | 100.0 % |
| Idiomas F1 | 100.0 % | 100.0 % | 100.0 % |
| Idioma: nivel MCER correcto | 100.0 % | 87.5 % | 87.5 % |
| Habilidades F1 | 77.7 % | 92.1 % | 94.3 % |
| Habilidad: categoría correcta | 61.0 % | 68.0 % | 89.7 % |
| Certificaciones F1 | 35.3 % | 66.7 % | 75.0 % |
| Proyectos F1 | 50.0 % | 100.0 % | 88.9 % |
| Cobertura del texto del PDF | 89.9 % | 96.6 % | 97.8 % |
| Números de identificación copiados | 0 | 0 | 0 |

Con 8 CVs, un estudio o una certificación valen varios puntos: las diferencias de menos de ~10 puntos no son concluyentes.

### 5.3 Los 19 CVs con texto, y los 22 con los escaneos

| Métrica | Reglas (19) | LLM local (19) | API (19) | Reglas (22) | LLM local (22) | API (22) |
|---|---|---|---|---|---|---|
| Datos personales correctos (los 10 campos) | 88.4 % | 95.8 % | 97.4 % | 85.0 % | 96.4 % | 97.3 % |
| Nombre correcto | 89.5 % | 94.7 % | 100.0 % | 77.3 % | 95.5 % | 100.0 % |
| Contactos F1 | 93.5 % | 99.1 % | 95.5 % | 87.7 % | 98.4 % | 95.2 % |
| Resumen: similitud | 86.9 % | 100.0 % | 100.0 % | 75.0 % | 100.0 % | 100.0 % |
| Educación F1 | 76.2 % | 94.4 % | 98.6 % | 73.8 % | 94.7 % | 98.6 % |
| Idiomas F1 | 95.0 % | 95.5 % | 97.7 % | 86.4 % | 96.2 % | 98.0 % |
| Habilidades F1 | 81.2 % | 90.9 % | 95.2 % | 76.9 % | 91.5 % | 95.4 % |
| Certificaciones F1 | 64.7 % | 85.1 % | 88.0 % | 63.3 % | 86.0 % | 88.7 % |
| Proyectos F1 | 44.4 % | 85.7 % | 80.0 % | 44.4 % | 85.7 % | 80.0 % |

### 5.4 Lo que dicen las dos mitades

| Campo | Diseño | Control | Lectura |
|---|---|---|---|
| Contactos F1 | 90.3 % | 97.8 % | Generaliza: correos, teléfonos y enlaces tienen forma fija |
| Idiomas F1 | 91.7 % | 100.0 % | Generaliza (pocos idiomas por CV) |
| Nombre | 90.9 % | 87.5 % | Generaliza |
| Habilidades F1 | 83.7 % | 77.7 % | Baja poco |
| Resumen | 93.6 % | 77.7 % | Baja: en control hay resúmenes que las reglas no ubican |
| Ubicación | 72.7 % | 50.0 % | Baja: cada diseño escribe la ubicación distinto |
| Educación F1 | 82.6 % | 58.8 % | Baja mucho: la educación de la segunda ronda casi no cambió, así que es la de Kaggle frente a diseños nuevos |
| Certificaciones F1 | 94.1 % | 35.3 % | Sobreajuste: las reglas de certificaciones de la segunda ronda resolvieron los formatos de diseño, no los de control |

Es el mismo patrón que la experiencia en la versión 3 (43.4 % de puestos completamente correctos en diseño contra 18.8 % en control): **lo que tiene forma fija generaliza; lo que depende del diseño, no.**

## 6. Qué aporta cada componente de la segunda ronda

Cada componente apagado, uno por uno, en la mitad de diseño y en desarrollo de Kaggle (`uv run python -m extraccion.reglas_completo_eval --ablacion`; detalle en `salidas/evaluacion/reglas_completo/ablacion.md`):

La tabla da, para cada componente apagado, las métricas que cambian al menos medio punto (con todos encendidos → sin el componente). La mitad de diseño es acuerdo con la clave de Opus en 11 CVs; Kaggle es exactitud contra el HTML en 1,223 CVs. Ni la mitad de control ni la partición de prueba se usan aquí.

| Componente | Mitad de diseño | Kaggle (desarrollo) |
|---|---|---|
| `encabezados_en_columnas` | Certificaciones F1 94.1 → 88.9 % | sin cambios |
| `encabezado_en_renglon` | Resumen: similitud 93.6 → 92.8 %; Habilidades F1 83.7 → 86.2 % | sin cambios |
| `encabezado_ampliado` | Contactos F1 90.3 → 88.9 %; Certificaciones F1 94.1 → 80.6 %; Proyectos F1 40.0 → 26.7 % | Certificaciones: precisión 55.5 → 54.3 %; Certificaciones F1 62.5 → 61.8 % |
| `resumen_sin_encabezado` | Resumen: similitud 93.6 → 72.7 % | Resumen: similitud 98.2 → 95.9 % |
| `enlace_partido` | Contactos F1 90.3 → 87.1 % | sin cambios |
| `correo_solo_en_contacto` | Contactos F1 90.3 → 81.2 % | sin cambios |
| `contacto_palabra_en_trozos` | sin cambios | sin cambios |
| `nombre_en_dos_renglones` | Nombre correcto 90.9 → 72.7 %; Apellidos correctos 90.9 → 72.7 %; Título profesional correcto 72.7 → 54.5 %; Datos personales correctos (los 10 campos) 90.9 → 85.5 % | sin cambios |
| `nombre_con_credenciales` | Nombre correcto 90.9 → 81.8 %; Apellidos correctos 90.9 → 81.8 %; Título profesional correcto 72.7 → 63.6 %; Ubicación correcta 72.7 → 63.6 %; Datos personales correctos (los 10 campos) 90.9 → 87.3 % | sin cambios |
| `nombre_fuera_del_inicio` | sin cambios | sin cambios |
| `nombre_muy_grande` | Nombre correcto 90.9 → 81.8 %; Apellidos correctos 90.9 → 81.8 %; Datos personales correctos (los 10 campos) 90.9 → 89.1 % | sin cambios |
| `nombres_de_pila` | Nombre correcto 90.9 → 63.6 %; Apellidos correctos 90.9 → 63.6 %; Datos personales correctos (los 10 campos) 90.9 → 85.5 % | sin cambios |
| `titulo_con_palabra_de_cargo` | sin cambios | sin cambios |
| `ubicacion_por_trozos` | Ubicación correcta 72.7 → 36.4 %; Datos personales correctos (los 10 campos) 90.9 → 87.3 % | sin cambios |
| `idioma_con_nivel` | Idiomas F1 91.7 → 70.0 %; Idioma: nivel MCER correcto 81.8 → 85.7 % | Idiomas: precisión 79.6 → 97.6 %; Idiomas F1 87.4 → 97.2 % |
| `idiomas_sin_idioma` | Habilidades F1 83.7 → 84.2 % | sin cambios |
| `huecos_en_habilidades` | Habilidades F1 83.7 → 66.4 % | sin cambios |
| `subtitulo_en_habilidades` | Habilidades F1 83.7 → 82.2 % | sin cambios |
| `parentesis_con_lista` | Habilidades F1 83.7 → 80.2 %; Habilidad: categoría correcta 74.0 → 76.2 % | Habilidades: precisión 94.1 → 94.6 % |
| `etiqueta_por_vineta` | Habilidades F1 83.7 → 78.0 % | Habilidades: exhaustividad 85.1 → 84.6 % |
| `vinetas_en_renglon` | Certificaciones F1 94.1 → 80.6 % | sin cambios |
| `numeracion` | Certificaciones F1 94.1 → 92.8 % | sin cambios |
| `punto_y_coma_en_listas` | Certificaciones F1 94.1 → 87.5 % | Certificaciones: precisión 55.5 → 56.1 % |
| `emisor_con_anio` | sin cambios | sin cambios |
| `bachillerato_tecnico` | sin cambios | sin cambios |
| **Los 25 a la vez** | Idiomas F1 91.7 → 47.1 %; Idioma: nivel MCER correcto 81.8 → 75.0 %; Nombre correcto 90.9 → 36.4 %; Apellidos correctos 90.9 → 36.4 %; Título profesional correcto 72.7 → 36.4 %; Ubicación correcta 72.7 → 36.4 %; Datos personales correctos (los 10 campos) 90.9 → 72.7 %; Contactos F1 90.3 → 77.1 %; Resumen: similitud 93.6 → 63.6 %; Habilidades F1 83.7 → 52.0 %; Habilidad: categoría correcta 74.0 → 77.5 %; Certificaciones F1 94.1 → 53.8 %; Proyectos F1 40.0 → 26.7 % | Resumen: similitud 98.2 → 96.0 %; Habilidades: precisión 94.1 → 94.7 %; Habilidades: exhaustividad 85.1 → 84.6 %; Idiomas: precisión 79.6 → 97.6 %; Idiomas F1 87.4 → 97.2 % |

**Lo que más aporta en los CVs reales:**
- `ubicacion_por_trozos`: la ubicación pasa de 36.4 % a 72.7 %.
- `nombres_de_pila`: nombre y apellidos pasan de 63.6 % a 90.9 %.
- `resumen_sin_encabezado`: la similitud del resumen pasa de 72.7 % a 93.6 %.
- `huecos_en_habilidades`: habilidades F1 pasa de 66.4 % a 83.7 %.
- `idioma_con_nivel`: idiomas F1 pasa de 70.0 % a 91.7 %.
- `encabezado_ampliado` y `vinetas_en_renglon`: certificaciones F1 pasa de 80.6 % a 94.1 % con cada uno.

La mayoría de los componentes arregla uno o dos CVs. En 11 CVs, un CV vale 9 puntos en las métricas por CV.

**En Kaggle casi ninguno cambia algo:** sus CVs vienen de la misma plantilla, de una columna y con encabezados claros. Hay tres excepciones:
- `resumen_sin_encabezado` sube el resumen 2.3 puntos.
- `encabezado_ampliado` sube las certificaciones 0.7 puntos.
- `idioma_con_nivel` baja la precisión de idiomas de 97.6 % a 79.6 %. Es la diferencia de convención de §3.1: la referencia solo tiene los idiomas de la sección de idiomas. `parentesis_con_lista` y `punto_y_coma_en_listas` bajan la precisión medio punto por la misma razón: la referencia deja la lista entre paréntesis como una sola habilidad y no corta en ";".

Juntos, los 25 componentes no cambian educación ni certificaciones en Kaggle desarrollo, y el resumen sube de 96.0 % a 98.2 %.

**Siete componentes no se ganan su lugar en estos datos.** La regla del proyecto dice que un componente se queda solo si gana más de lo que pierde. La tabla da las métricas; para ver si un componente se activa, se contó en cuántos CVs cambia la salida al apagarlo (solo conteos):

| Componente | CVs de diseño con otra salida (de 11) | CVs de Kaggle desarrollo con otra salida (de 1,223) | Efecto en las métricas |
|---|---|---|---|
| `contacto_palabra_en_trozos` | 0 | 0 | Ninguno: no se activa |
| `nombre_fuera_del_inicio` | 0 | 0 | Ninguno: no se activa |
| `bachillerato_tecnico` | 0 | 0 | Ninguno: no se activa |
| `titulo_con_palabra_de_cargo` | 2 | 0 | Menos de medio punto |
| `emisor_con_anio` | 1 | 1 | Menos de medio punto |
| `idiomas_sin_idioma` | 2 | 9 | Habilidades F1 de diseño 0.5 puntos abajo |
| `encabezado_en_renglon` | 1 | 1 | Mezclado: resumen +0.8, habilidades F1 −2.5 |

Los tres primeros se escribieron para casos de la mitad de diseño, pero otro componente de la misma ronda resolvió después esos casos o los dejó fuera de su alcance. No se revisó cuál.

Los siete siguen encendidos. La mitad de control se midió con todos encendidos, y apagarlos ahora cambiaría una configuración que ya se reportó. Si cambian, hay que medirla de nuevo. Quedan como candidatos a quitar en la siguiente versión.

La ablación se corrió después de medir la mitad de control. No volvió a usarla, pero el orden correcto habría sido el inverso: decidir qué componentes se quedan antes de medir control.

## 7. Tiempo y costo

| | Reglas | LLM local | API (Haiku 5.5) |
|---|---|---|---|
| Segundos por CV con texto | ~0.45 (leer el PDF, la experiencia y el resto del CV) | 76 | 26 |
| Kaggle completo (2,484 CVs) | 51 s, desde las palabras ya leídas | — | — |
| Costo por CV | $0 | $0 (GPU local) | $0.006 ($0.003 por lote) |
| ¿Los datos salen de la PC? | No | No | Sí |

## 8. Salvedades

- **La clave de los CVs reales no está revisada a mano.** Es acuerdo con Opus, que siguió casi el mismo prompt que la API (v3.2 contra v3.3), así que favorece a los LLM. La referencia del HTML de Kaggle favorece a las reglas (§4).
- **Muestras pequeñas:** 11 CVs en diseño y 8 con texto en control. Un elemento vale varios puntos.
- **La mitad de diseño ya no es independiente:** la segunda ronda se escribió con ella. La cifra sin sesgo es la de control, medida una vez.
- **Siete componentes de la segunda ronda no se ganan su lugar** (§6): tres no se activan en diseño ni en Kaggle desarrollo, y dos restan un poco. Siguen encendidos porque así se midió control.
- **Kaggle prueba ya se había usado** para la experiencia de las versiones 2 y 3; para los campos nuevos es su primer uso.
- **Las reglas no leen escaneos ni fotos.** Con los 3 escaneos, todos los campos bajan (§5.3).
- **Algunas convenciones del prompt no se pueden imitar con reglas** sin entender el texto: habilidades resumidas de oraciones, títulos reordenados, el nivel cuando el CV lo da en barras o estrellas.

## 9. Cómo reproducir

```bash
uv run python -m extraccion.reglas_completo                   # el brazo reglas_completo: los 82 archivos (~30 s)
uv run python -m extraccion.reglas_completo_eval              # Kaggle (2,484), banco y CVs reales (~2 min)
uv run python -m extraccion.reglas_completo_eval --ablacion   # cada componente de la segunda ronda (~20 min)
```

Los resultados quedan en `salidas/evaluacion/reglas_completo/` (`kaggle`, `banco`, `reales`, `reales_texto` y `ablacion`, en `.md` y `.json`, solo cifras agregadas). La referencia de Kaggle se guarda en `salidas/reglas_kaggle/referencias_completas.json.gz`; si cambia `referencia_completa.py`, hay que borrarla para que se rehaga.
