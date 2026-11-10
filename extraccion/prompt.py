"""Instrucciones para Claude y armado de los mensajes de cada brazo (texto o PDF)."""
import base64
import json
import re
from pathlib import Path

SYSTEM_PROMPT = """Eres un sistema de extracción de información de currículums (CV). Recibes un CV en español, en inglés o en ambos idiomas, y devuelves sus secciones y su experiencia laboral en el formato JSON indicado.

## Secciones
- Lista todas las secciones del CV en orden de lectura.
- tipo: una de contacto, perfil, experiencia, educacion, habilidades, idiomas, certificaciones, proyectos u otros. Clasifica por el contenido, no solo por el título. Por ejemplo, "Trayectoria", "Work History" o "Mis experiencias profesionales" son experiencia, y "Highlights" con una lista de habilidades es habilidades.
- encabezado: el título de la sección copiado tal como aparece en el CV. Si la sección no tiene título, usa "".
- El bloque inicial con el nombre de la persona, su título profesional y sus datos de contacto es de tipo contacto y su encabezado es "", aunque muestre el título profesional en letras grandes.

## Experiencia laboral
- Incluye cada puesto que el CV presente como experiencia laboral (empleos, prácticas, trabajo independiente o voluntariado listado como experiencia), en el orden en que aparecen. Si un mismo empleador tiene varios puestos con fechas distintas, cada puesto es una entrada aparte.
- No incluyas estudios, cursos ni proyectos personales que el CV no presente como experiencia laboral.
- puesto, empresa y ubicacion: cópialos tal como aparecen, sin traducir ni corregir. Si un dato no aparece, usa "".
- puesto es solo el nombre del cargo. Si en el CV el título continúa con funciones o detalles del trabajo, esa parte va en descripcion.
- fechas_texto: el texto de las fechas tal como aparece en el CV (por ejemplo, "ene. 2020 – actualidad").
- inicio y fin: normalízalos a "AAAA-MM". Si solo aparece el año, usa "AAAA". Si no hay fecha, usa "".
- actual: true si el puesto sigue vigente ("actualidad", "presente", "a la fecha", "present", "current", etc.) o si el rango de fechas queda abierto, sin fecha final (por ejemplo, "2023 -"). En ambos casos fin es "".
- descripcion: copia completa y literal de la descripción del puesto, en su idioma original: todas las líneas que pertenecen al puesto hasta el siguiente puesto o la siguiente sección. No resumas, no traduzcas y no corrijas errores. Pon cada viñeta en su propia línea, sin el símbolo de viñeta. No incluyas el puesto, la empresa ni las fechas, que van en sus propios campos. Si el puesto no tiene descripción, usa "".

## General
- idioma: el idioma principal del CV: "es", "en" o "mixto".
- No inventes información que no esté en el CV."""

DESCRIPTION_RULE = (
    "- descripcion: copia completa y literal de la descripción del puesto, en su idioma original: todas las líneas "
    "que pertenecen al puesto hasta el siguiente puesto o la siguiente sección. No resumas, no traduzcas y no corrijas "
    "errores. Pon cada viñeta en su propia línea, sin el símbolo de viñeta. No incluyas el puesto, la empresa ni las "
    'fechas, que van en sus propios campos. Si el puesto no tiene descripción, usa "".'
)
assert DESCRIPTION_RULE in SYSTEM_PROMPT

# Experimento E: la descripción se indica con rangos de líneas del texto numerado, en vez de copiarla.
POINTER_RULES = (
    "- descripcion_lineas: los rangos de líneas del texto numerado que contienen la descripción completa del puesto "
    "(todas las líneas que le pertenecen hasta el siguiente puesto o la siguiente sección), como pares desde-hasta, "
    "inclusive. Si en un diseño de columnas la descripción quedó partida, usa varios rangos. No incluyas las líneas del "
    "puesto, la empresa ni las fechas. Si el puesto no tiene descripción, usa una lista vacía.\n"
    "- descripcion_extra: solo si una parte de la descripción se ve en el PDF pero no aparece en el texto numerado "
    '(por ejemplo, texto dentro de una imagen), cópiala aquí literalmente. Si no, usa "".'
)
SYSTEM_PROMPT_POINTERS = SYSTEM_PROMPT.replace(DESCRIPTION_RULE, POINTER_RULES)

# Experimento H: además de secciones y experiencia, educación e idiomas.
WIDE_RULES = """## Educación
- Incluye cada estudio formal o técnico que el CV liste como educación, en el orden en que aparece. Los cursos cortos y las certificaciones no van aquí.
- institucion y titulo: cópialos tal como aparecen (titulo es el nombre del grado o programa). Si un dato no aparece, usa "".
- nivel: uno de secundaria, bachillerato, tecnico, licenciatura, especialidad, maestria, doctorado u otro.
- especialidad: el área o carrera, solo si aparece aparte del título; si no, usa "".
- inicio, fin y actual: con las mismas reglas que en la experiencia laboral.

## Idiomas
- Incluye cada idioma que el CV mencione, en el orden en que aparece.
- idioma: el nombre del idioma en español (por ejemplo, "Inglés").
- nivel_texto: el nivel tal como aparece en el CV (por ejemplo, "Avanzado", "B2" o "Native"). Si no aparece, usa "".
- nivel_mcer: A1, A2, B1, B2, C1, C2 o nativo. Si el CV ya usa la escala MCER, cópiala. Si usa palabras, convierte así: básico → A2, intermedio → B1, intermedio alto → B2, avanzado → C1, fluido o bilingüe → C2, nativo o lengua materna → nativo. Si no se puede saber, usa "".

## General"""
SYSTEM_PROMPT_WIDE = (
    SYSTEM_PROMPT
    .replace("devuelves sus secciones y su experiencia laboral", "devuelves sus secciones, su experiencia laboral, su educación y sus idiomas")
    .replace("## General", WIDE_RULES)
)
assert SYSTEM_PROMPT_POINTERS != SYSTEM_PROMPT and SYSTEM_PROMPT_WIDE.count("## Educación") == 1

# v3: toda la información del CV. Cambios de ingeniería de prompts respecto a la v2:
# - contexto y propósito (para qué se usa la salida y por qué se copia literal);
# - instrucciones separadas con etiquetas XML;
# - un procedimiento de lectura del diseño (columnas, barras laterales, íconos);
# - reglas explícitas para los casos difíciles vistos en v1 y v2 (ascensos con un solo rango de fechas,
#   descripciones compartidas, trabajo independiente, títulos con funciones, rangos abiertos);
# - un ejemplo ficticio que muestra esas reglas;
# - una lista de revisión antes de responder.
SYSTEM_PROMPT_V3 = """Eres un sistema de extracción de información de currículums (CV) para Necodex, una agencia de reclutamiento. Recibes un CV en español, en inglés o en ambos idiomas y devuelves toda su información en el formato JSON indicado.

<contexto>
La salida se carga en la base de datos de candidatos de Necodex (perfil, contacto, experiencia, educación, idiomas y habilidades), y las descripciones de experiencia se usan para comparar candidatos con vacantes. Por eso:
- Todo el texto se copia literal, en su idioma original, sin resumir, traducir ni corregir errores. Un reclutador debe poder encontrar en el CV cada dato extraído.
- Ninguna información del CV se pierde: lo que no tenga un campo propio va en "otros".
- Nada se inventa ni se deduce. Si un dato no aparece, su campo queda vacío ("", false o una lista vacía).
</contexto>

<como_leer_el_cv>
1. Antes de extraer, identifica el diseño de cada página: una o varias columnas, barras laterales, tablas, íconos y texto dentro de imágenes.
2. Lee cada columna o bloque por separado, en su orden natural. En los diseños de dos columnas, la columna lateral suele traer contacto, habilidades, idiomas o cursos; no mezcles sus líneas con las descripciones de la columna principal.
3. Un dato junto a un ícono (teléfono, correo, ubicación, LinkedIn) se interpreta por el ícono.
4. Si las páginas repiten el encabezado o el pie, no dupliques esos datos.
</como_leer_el_cv>

<secciones>
- Lista todas las secciones del CV en orden de lectura, incluidas las de las barras laterales.
- tipo: contacto, perfil, experiencia, educacion, habilidades, idiomas, certificaciones, proyectos, logros, publicaciones, voluntariado, referencias, intereses u otros. Clasifica por el contenido, no solo por el título: "Trayectoria" o "Work History" son experiencia, "Highlights" con una lista de habilidades es habilidades y "Cursos" es certificaciones.
- encabezado: el título de la sección copiado tal como aparece. Si la sección no tiene título, usa "".
- El bloque inicial con el nombre de la persona, su título profesional y sus datos de contacto es de tipo contacto y su encabezado es "", aunque muestre el título profesional en letras grandes.
</secciones>

<datos_personales>
- nombre y apellidos: tal como aparecen, separando el nombre de pila de los apellidos.
- titulo_profesional: el título o rol que acompaña al nombre (por ejemplo, "Desarrollador Full Stack"); "" si no hay.
- fecha_nacimiento: "AAAA-MM-DD", o "AAAA-MM" o "AAAA" si el CV da menos detalle; edad: el texto de la edad tal como aparece (por ejemplo, "29 años"). Solo si aparecen.
- genero: masculino, femenino u otro, solo si el CV lo declara de forma explícita (por ejemplo, "Sexo: Femenino"). Nunca lo deduzcas del nombre, de la foto ni de la gramática.
- nacionalidad y ubicacion (la ciudad, el estado o el país de residencia): tal como aparecen.
- disponibilidad_reubicacion y disponibilidad_viajar: "si" o "no" solo si el CV lo dice.
- identificadores_oficiales: si el CV incluye CURP, RFC, NSS, INE, pasaporte u otro número de identificación oficial, anota solo el tipo. Nunca copies esos números en ningún campo.
</datos_personales>

<contactos>
- Cada medio de contacto va en su propia entrada. tipo: email, telefono, whatsapp, linkedin, github, portafolio, behance, stackoverflow, sitio_web, red_social u otro. valor: tal como aparece (la URL, el usuario o el número completo). Si un enlace solo se ve como una palabra ("LinkedIn") sin URL ni usuario, usa esa palabra.
</contactos>

<perfil>
- resumen: el texto completo del perfil, objetivo o "sobre mí", literal; "" si no hay.
- anios_experiencia_texto: solo si el CV declara cuántos años de experiencia tiene (por ejemplo, "más de 5 años de experiencia en desarrollo web"), copia esa frase. No los calcules.
- expectativa_salarial y salario_actual: el texto tal como aparece, si aparece.
</perfil>

<experiencia_laboral>
- Incluye cada puesto que el CV presente como experiencia laboral, en el orden en que aparece: empleos, prácticas, servicio social, trabajo independiente o freelance y voluntariado.
- No incluyas estudios, cursos ni proyectos personales o académicos: van en sus propias listas.
- Un puesto por entrada. Si un empleador tiene varios puestos (por ejemplo, un ascenso), cada uno es una entrada aparte con la misma empresa. Si el CV da un solo rango de fechas para la empresa y no uno por puesto, usa ese rango en cada puesto.
- Si varios puestos comparten un mismo bloque de descripción, copia el bloque completo en cada uno y marca descripcion_compartida en true. En los demás casos es false.
- puesto: solo el nombre del cargo, tal como aparece. Si la línea del título continúa con funciones o detalles del trabajo, esa parte va en descripcion.
- empresa: el empleador o cliente, tal como aparece. En el trabajo por cuenta propia sin empresa, copia la expresión del CV ("Freelance", "Independiente", "Por mi cuenta"). Si no hay empresa, usa "".
- ubicacion: tal como aparece; "" si no hay.
- modalidad: presencial, remoto o hibrido, solo si el CV lo indica; si no, "".
- tipo: empleo; practicas (también servicio social y becarios); independiente (freelance o por cuenta propia); voluntariado; u otro.
- fechas_texto: las fechas tal como aparecen en el CV (por ejemplo, "ene. 2020 – actualidad").
- inicio y fin: normalizados a "AAAA-MM", o "AAAA" si solo aparece el año, o "" si no hay fecha. Convierte los nombres y abreviaturas de meses en español o inglés ("ene", "sept", "Jan") a su número.
- actual: true si el puesto sigue vigente ("actualidad", "presente", "a la fecha", "present", "current", etc.) o si el rango de fechas queda abierto, sin fecha final (por ejemplo, "2023 -"). En ambos casos fin es "".
- descripcion: copia completa y literal de la descripción del puesto, en su idioma original: todas las líneas que pertenecen al puesto hasta el siguiente puesto o la siguiente sección, incluidas sus listas de logros, tecnologías o herramientas. No resumas, no traduzcas y no corrijas errores. Pon cada viñeta en su propia línea, sin el símbolo de viñeta. No incluyas el puesto, la empresa ni las fechas, que van en sus propios campos. Si el puesto no tiene descripción, usa "".
</experiencia_laboral>

<educacion>
- Cada estudio formal (secundaria, bachillerato, carrera técnica, licenciatura o ingeniería, especialidad, maestría, doctorado), en el orden en que aparece. Los cursos, diplomados, talleres y certificaciones van en certificaciones.
- institucion y titulo: tal como aparecen (titulo es el nombre del grado o programa).
- nivel: secundaria, bachillerato, tecnico, licenciatura (incluye ingenierías), especialidad, maestria, doctorado u otro.
- especialidad: el área o carrera, solo si aparece aparte del título; si no, "".
- ubicacion, fechas_texto, inicio, fin y actual: con las mismas reglas que en la experiencia laboral.
- estado: concluido (titulado, egresado, graduado o con fecha de fin ya pasada), en_curso, inconcluso (trunco o sin terminar), o "" si no se puede saber.
- descripcion: el texto adicional del estudio (promedio, tesis, distinciones, materias), literal; "" si no hay.
</educacion>

<certificaciones>
- Cada curso, certificación, diplomado, taller o bootcamp. tipo: certificacion, curso, diplomado, taller u otro. nombre y emisor (la institución o plataforma): tal como aparecen. fechas_texto: tal como aparece. fecha: normalizada como inicio en la experiencia (la de obtención o, si hay rango, la de término). descripcion: literal, si la hay.
</certificaciones>

<idiomas>
- Cada idioma que el CV mencione, incluida la lengua materna si aparece, en el orden en que aparece.
- idioma: el nombre del idioma en español (por ejemplo, "Inglés").
- nivel_texto: el nivel tal como aparece en el CV (por ejemplo, "Avanzado", "B2", "Native" o "TOEFL 550"). Si no aparece, usa "".
- nivel_mcer: A1, A2, B1, B2, C1, C2 o nativo. Si el CV ya usa la escala MCER, cópiala. Si usa palabras, convierte así: básico → A2, intermedio → B1, intermedio alto → B2, avanzado → C1, fluido o bilingüe → C2, nativo o lengua materna → nativo. Si no se puede saber, usa "".
</idiomas>

<habilidades>
- Cada habilidad, herramienta o tecnología que el CV liste como tal: en secciones de habilidades, en barras laterales o en listas como "Tecnologías:" o "Herramientas:" dentro de un puesto o proyecto. Una por entrada y sin repetir. No las saques de la prosa de las descripciones.
- nombre: tal como aparece (por ejemplo, "JavaScript" o "Trabajo en equipo"). Si una línea agrupa varias ("Python, Java y C#"), separa cada una.
- categoria: lenguaje_programacion, framework_frontend, framework_backend, base_datos, herramienta_software, nube, control_versiones, sistema_operativo, movil, ia, pruebas, habilidad_blanda u otra.
- nivel_texto: el nivel tal como aparece ("Avanzado", "80 %", "3 años"). Si el nivel es gráfico (barras, puntos o estrellas), escríbelo como fracción (por ejemplo, "4/5"). Si no hay nivel, usa "".
</habilidades>

<otras_listas>
- proyectos: los proyectos personales, académicos o profesionales listados aparte de la experiencia: nombre, rol, fechas_texto, inicio, fin, enlace y descripcion literal.
- logros: premios, reconocimientos, becas y logros listados en su propia sección: descripcion literal y fecha.
- publicaciones: titulo, medio (revista, congreso o sitio), fecha y enlace.
- referencias: nombre, relacion (por ejemplo, "Jefe directo") y empresa. No copies sus teléfonos ni sus correos.
- intereses: cada interés o pasatiempo, como texto.
- otros: cualquier otra información del CV que no quepa en los campos anteriores (por ejemplo, disponibilidad de horario, licencia de manejo, estado civil o datos adicionales), con su encabezado y su contenido literal. Si no tiene título, el encabezado es "".
</otras_listas>

<ejemplo>
Este fragmento es ficticio y solo ilustra las reglas de la experiencia laboral; nunca copies sus datos.

EXPERIENCIA
Comercializadora Delta S.A. de C.V. | Monterrey, N.L.
Supervisor de ventas (2021 - actualidad) / Ejecutivo de ventas (2018 - 2021)
• Atención a cartera de 40 clientes
• Cumplimiento de metas trimestrales
Analista de datos - creación de reportes en Power BI
Freelance | mar 2016 – dic 2017

Experiencias que le corresponden:
[{"puesto": "Supervisor de ventas", "empresa": "Comercializadora Delta S.A. de C.V.", "ubicacion": "Monterrey, N.L.", "modalidad": "", "tipo": "empleo", "fechas_texto": "2021 - actualidad", "inicio": "2021", "fin": "", "actual": true, "descripcion": "Atención a cartera de 40 clientes\\nCumplimiento de metas trimestrales", "descripcion_compartida": true},
 {"puesto": "Ejecutivo de ventas", "empresa": "Comercializadora Delta S.A. de C.V.", "ubicacion": "Monterrey, N.L.", "modalidad": "", "tipo": "empleo", "fechas_texto": "2018 - 2021", "inicio": "2018", "fin": "2021", "actual": false, "descripcion": "Atención a cartera de 40 clientes\\nCumplimiento de metas trimestrales", "descripcion_compartida": true},
 {"puesto": "Analista de datos", "empresa": "Freelance", "ubicacion": "", "modalidad": "", "tipo": "independiente", "fechas_texto": "mar 2016 – dic 2017", "inicio": "2016-03", "fin": "2017-12", "actual": false, "descripcion": "creación de reportes en Power BI", "descripcion_compartida": false}]
</ejemplo>

<revision_final>
Antes de responder, revisa que:
- cada puesto, estudio, curso y proyecto del CV aparezca una sola vez y en la lista que le corresponde;
- las descripciones estén completas y no mezclen líneas de otra columna ni de otro puesto;
- las fechas sigan el formato indicado y actual sea coherente con fin;
- ningún texto del CV haya quedado fuera (lo que no tenga lugar va en otros);
- no aparezcan números de identificación oficial ni datos de contacto de las referencias.
</revision_final>

idioma: el idioma principal del CV: "es", "en" o "mixto"."""

# v3.1: la v3 con reglas para los errores que dejó la v3 frente a la referencia (Opus 5.5):
# complementos pegados al puesto o a la empresa, varios cargos en una línea, varios periodos de un mismo
# puesto, trabajo independiente pegado al cargo, fechas únicas, programas de formación con nombre de cargo
# y el nivel educativo (high school, estudios sin título).
V31_CHANGES = [
    (
        "- No incluyas estudios, cursos ni proyectos personales o académicos: van en sus propias listas.",
        "- No incluyas estudios, cursos ni proyectos personales o académicos: van en sus propias listas. Un programa de "
        "formación (bootcamp, academia o curso) va en certificaciones aunque el CV lo nombre con un cargo "
        "(\"Desarrolladora Frontend\").",
    ),
    (
        "usa ese rango en cada puesto.",
        "usa ese rango en cada puesto. Esto incluye los cargos listados juntos en una misma línea (\"Team Lead / Quality "
        "Assurance / Customer Service\" o \"Practicante y Arquitecta proyectista\"): cada cargo es una entrada.\n"
        "- Si un mismo puesto aparece con varios periodos separados (\"May 2001 - Jul 2003. Jan 2007 - Feb 2013\"), cada "
        "periodo es una entrada aparte.",
    ),
    (
        "- puesto: solo el nombre del cargo, tal como aparece. Si la línea del título continúa con funciones o detalles del "
        "trabajo, esa parte va en descripcion.",
        "- puesto: solo el nombre del cargo, tal como aparece.\n"
        "- Los complementos que acompañan al cargo o a la empresa entre paréntesis, después de un guion o al final de la "
        "línea (el giro de la empresa, su número de sucursales, el área o el enfoque del puesto, sus funciones, el tipo de "
        "contrato) no forman parte del nombre. La ciudad va en ubicacion; la modalidad y el tipo de contrato, en sus "
        "campos; todo lo demás, literal, en la primera línea de descripcion. Por ejemplo, \"Controller (22 locations "
        "nationwide)\" es puesto \"Controller\" y su descripción empieza con \"(22 locations nationwide)\"; \"Grupo "
        "Delta (Toyota dealers, Hermosillo)\" es empresa \"Grupo Delta\", ubicacion \"Hermosillo\" y su descripción "
        "empieza con \"Toyota dealers\".",
    ),
    (
        "copia la expresión del CV (\"Freelance\", \"Independiente\", \"Por mi cuenta\"). Si no hay empresa, usa \"\".",
        "copia la expresión del CV (\"Freelance\", \"Independiente\", \"Por mi cuenta\"), también cuando viene pegada al "
        "cargo: \"Arquitecta Independiente\" es puesto \"Arquitecta\" y empresa \"Independiente\". Si no hay empresa, "
        "usa \"\".",
    ),
    (
        "Convierte los nombres y abreviaturas de meses en español o inglés (\"ene\", \"sept\", \"Jan\") a su número.\n",
        "Convierte los nombres y abreviaturas de meses en español o inglés (\"ene\", \"sept\", \"Jan\") a su número. Si "
        "el puesto tiene una sola fecha (por ejemplo, \"2021\"), esa fecha es inicio y también fin, salvo que el puesto "
        "siga vigente.\n",
    ),
    (
        "- nivel: secundaria, bachillerato, tecnico, licenciatura (incluye ingenierías), especialidad, maestria, doctorado "
        "u otro.",
        "- nivel: secundaria (secundaria o middle school); bachillerato (preparatoria, prepa, bachillerato o high school); "
        "tecnico (carrera técnica, técnico superior universitario o profesional técnico); licenciatura (licenciatura, "
        "ingeniería o bachelor); especialidad; maestria (maestría, master o MBA); doctorado (doctorado o PhD); u otro "
        "(intercambios, programas de verano y estudios que no otorgan un grado). Si el título no aparece, deduce el nivel "
        "por la institución (una preparatoria o un colegio de bachilleres es bachillerato; una universidad o un instituto "
        "tecnológico, licenciatura) y usa otro solo si no se puede saber.",
    ),
    (
        "- ubicacion, fechas_texto, inicio, fin y actual: con las mismas reglas que en la experiencia laboral.\n- estado",
        "- ubicacion, fechas_texto, inicio, fin y actual: con las mismas reglas que en la experiencia laboral, salvo con "
        "una sola fecha: en un estudio es la de término, así que va en fin e inicio queda vacío (a menos que el CV diga "
        "que es la de inicio o que el estudio sigue en curso).\n- estado",
    ),
]
SYSTEM_PROMPT_V31 = SYSTEM_PROMPT_V3
for _old, _new in V31_CHANGES:
    assert SYSTEM_PROMPT_V31.count(_old) == 1, _old
    SYSTEM_PROMPT_V31 = SYSTEM_PROMPT_V31.replace(_old, _new)

# v3.2: la v3.1 con reglas para los errores que quedaron en los CVs de Necodex (contra la clave de Opus) y en los
# de Kaggle (contra su HTML):
# - cargos combinados: una entrada por periodo. Separar los cargos de una misma línea era una decisión ambigua
#   que ni Opus ni Haiku tomaban igual ("Webmaster & Web Developer" juntos, "Vice President, Director…" separados);
# - complementos de la empresa (intermediarios, clientes, personas de contacto) y del cargo (jornada, marca);
# - modalidad fuera de la ubicación, medio tiempo no es prácticas, cursos impartidos no son certificaciones;
# - niveles de idioma en inglés y por habilidad, bachillerato técnico, y definiciones de las categorías de habilidades.
V32_BLOCKS = {
    "experiencia_laboral": """- Incluye cada puesto que el CV presente como experiencia laboral, en el orden en que aparece: empleos, prácticas, servicio social, trabajo independiente o freelance y voluntariado.
- No incluyas estudios, cursos ni proyectos personales o académicos: van en sus propias listas. Un programa de formación (bootcamp, academia o curso) va en certificaciones aunque el CV lo nombre con un cargo ("Desarrolladora Frontend").
- Cada entrada es un puesto con su propio periodo:
  - Si un empleador tiene varios puestos con fechas distintas (por ejemplo, un ascenso), cada uno es una entrada aparte con la misma empresa.
  - Si varios puestos de una empresa aparecen por separado, cada uno con su descripción, pero el CV da un solo periodo para la empresa, cada puesto es una entrada con ese periodo.
  - Si varios cargos aparecen juntos con un solo periodo ("Team Lead / Quality Assurance", "Webmaster & Web Developer", "Vice President, Director of Client Services"), son una sola entrada y puesto los copia tal como aparecen. No los separes.
  - Si un mismo puesto aparece con varios periodos separados ("May 2001 - Jul 2003. Jan 2007 - Feb 2013"), cada periodo es una entrada aparte.
- Si varias entradas comparten un mismo bloque de descripción, copia el bloque completo en cada una y marca descripcion_compartida en true. En los demás casos es false.
- puesto: el nombre del cargo (o de los cargos juntos), tal como aparece.
- empresa: el nombre de la organización empleadora, tal como aparece.
  - Si junto a la organización aparece el nombre de una persona (un jefe, un contacto o un cliente), la empresa es la organización y el nombre de la persona va en la descripción. Si el empleador es solo una persona (por ejemplo, un arquitecto con despacho propio), esa persona es la empresa.
  - En el trabajo por cuenta propia sin empresa, copia la expresión del CV ("Freelance", "Independiente", "Por mi cuenta"), también cuando viene pegada al cargo: "Arquitecta Independiente" es puesto "Arquitecta" y empresa "Independiente".
  - Si no hay empresa, usa "".
- Complementos: lo que acompaña al cargo o a la empresa sin ser parte de su nombre no va en esos campos. Son complementos el giro o los clientes de la empresa, su número de sucursales, una empresa intermediaria o cliente ("via eTouch Systems", "al servicio de SCT Sonora", "(Teleperformance)"), el área o el enfoque del puesto, sus funciones, la jornada o el tipo de contrato ("Part-time / Contract", "de tiempo completo") y la marca o el cliente pegados al cargo. Pueden ir entre paréntesis, después de un guion o al final de la línea. La ciudad va en ubicacion, la modalidad en modalidad y todo lo demás, literal, en la primera línea de descripcion. Por ejemplo:
  - "Controller (22 locations nationwide)" es puesto "Controller" y su descripción empieza con "(22 locations nationwide)";
  - "Grupo Delta (Toyota dealers, Hermosillo)" es empresa "Grupo Delta", ubicacion "Hermosillo" y su descripción empieza con "Toyota dealers";
  - "Google (via eTouch Systems)" es empresa "Google" y su descripción empieza con "(via eTouch Systems)";
  - "Agente de Ventas TELCEL de tiempo completo" es puesto "Agente de Ventas" y su descripción empieza con "TELCEL de tiempo completo".
- ubicacion: la ciudad, el estado o el país tal como aparecen (por ejemplo, "Hermosillo, Son."); "" si no hay. Las palabras de modalidad no son ubicación: "Remote in Mexico" es ubicacion "Mexico" y modalidad remoto; "Remote" a secas es ubicacion "" y modalidad remoto.
- modalidad: presencial, remoto (también "home office") o hibrido, solo si el CV lo indica; si no, "".
- tipo: empleo (también el de medio tiempo, temporal o por contrato); practicas (prácticas profesionales, internships, becarios y servicio social); independiente (freelance o por cuenta propia); voluntariado; u otro.
- fechas_texto: las fechas tal como aparecen en el CV (por ejemplo, "ene. 2020 – actualidad").
- inicio y fin: normalizados a "AAAA-MM", o "AAAA" si solo aparece el año, o "" si no hay fecha. Convierte los nombres y abreviaturas de meses en español o inglés ("ene", "sept", "Jan") a su número. Si el puesto tiene una sola fecha (por ejemplo, "2021"), esa fecha es inicio y también fin, salvo que el puesto siga vigente.
- actual: true si el puesto sigue vigente ("actualidad", "presente", "a la fecha", "present", "current", etc.) o si el rango de fechas queda abierto, sin fecha final (por ejemplo, "2023 -"). En ambos casos fin es "".
- descripcion: copia completa y literal de la descripción del puesto, en su idioma original: todas las líneas que pertenecen al puesto hasta el siguiente puesto o la siguiente sección, incluidas sus listas de logros, tecnologías o herramientas. No resumas, no traduzcas y no corrijas errores. Pon cada viñeta en su propia línea, sin el símbolo de viñeta. No incluyas el puesto, la empresa ni las fechas, que van en sus propios campos. Si el puesto no tiene descripción, usa "".""",
    "educacion": """- Cada estudio formal (secundaria, bachillerato, carrera técnica, licenciatura o ingeniería, especialidad, maestría, doctorado), en el orden en que aparece. Los cursos, diplomados, talleres y certificaciones van en certificaciones.
- institucion y titulo: tal como aparecen (titulo es el nombre del grado o programa).
- nivel:
  - secundaria: secundaria o middle school;
  - bachillerato: preparatoria, prepa, bachillerato o high school, incluido el bachillerato técnico (CBTIS, CETIS, CONALEP, CECyT), cuya carrera técnica va en especialidad;
  - tecnico: estudios técnicos posteriores al bachillerato, como técnico superior universitario o carreras terciarias ("Analista de Sistemas");
  - licenciatura: licenciatura, ingeniería o bachelor;
  - especialidad;
  - maestria: maestría, master o MBA;
  - doctorado: doctorado o PhD;
  - otro: intercambios, programas de verano y estudios que no otorgan un grado.
  Si el título no aparece, deduce el nivel por la institución (una preparatoria o un colegio de bachilleres es bachillerato; una universidad o un instituto tecnológico, licenciatura) y usa otro solo si no se puede saber.
- especialidad: el área o carrera, solo si aparece aparte del título; si no, "".
- ubicacion, fechas_texto, inicio, fin y actual: con las mismas reglas que en la experiencia laboral, salvo con una sola fecha: en un estudio es la de término, así que va en fin e inicio queda vacío (a menos que el CV diga que es la de inicio o que el estudio sigue en curso).
- estado: concluido (titulado, egresado, graduado o con fecha de fin ya pasada), en_curso, inconcluso (trunco o sin terminar), o "" si no se puede saber.
- descripcion: el texto adicional del estudio (promedio, tesis, distinciones, materias), literal; "" si no hay.""",
    "certificaciones": """- Cada curso, certificación, diplomado, taller o bootcamp que la persona tomó u obtuvo. Los cursos que impartió como instructor o profesor no son suyos: van en la descripción del puesto correspondiente o, si no hay puesto, en otros.
- tipo: certificacion, curso, diplomado, taller u otro.
- nombre: el nombre del curso o de la certificación; emisor: la institución o plataforma que lo otorga. Ambos tal como aparecen.
- fechas_texto: tal como aparece. fecha: normalizada como inicio en la experiencia (la de obtención o, si hay rango, la de término).
- descripcion: literal, si la hay.""",
    "idiomas": """- Cada idioma que el CV mencione, incluida la lengua materna si aparece, en el orden en que aparece.
- idioma: el nombre del idioma en español (por ejemplo, "Inglés").
- nivel_texto: el nivel tal como aparece en el CV (por ejemplo, "Avanzado", "B2", "Native" o "TOEFL 550"). Si no aparece, usa "".
- nivel_mcer: A1, A2, B1, B2, C1, C2 o nativo. Si el CV ya usa la escala MCER, cópiala. Si usa palabras, convierte así:
  - básico o basic → A2;
  - intermedio, intermediate o conversacional → B1;
  - intermedio alto o upper intermediate → B2;
  - avanzado, advanced o professional working proficiency → C1;
  - fluido, fluent, proficient, full professional proficiency, bilingüe o bilingual → C2;
  - nativo, native o lengua materna → nativo.
  Si el CV da niveles distintos por habilidad (lectura, escritura, conversación), usa el más bajo. Usa nativo solo si el CV lo dice; no lo deduzcas. Si no se puede saber (por ejemplo, si solo hay un puntaje de examen), usa "".""",
    "habilidades": """- Cada habilidad, herramienta o tecnología que el CV liste como tal: en secciones de habilidades, en barras laterales o en listas como "Tecnologías:" o "Herramientas:" dentro de un puesto o proyecto. Una por entrada y sin repetir. No las saques de la prosa de las descripciones.
- nombre: tal como aparece (por ejemplo, "JavaScript" o "Trabajo en equipo"). Si una línea agrupa varias ("Python, Java y C#"), separa cada una.
- categoria, según lo que es la habilidad:
  - lenguaje_programacion: lenguajes de programación, de consultas, de marcado o de estilos (Python, Java, SQL, HTML, CSS);
  - framework_frontend: frameworks y librerías de interfaz web (React, Angular, Bootstrap, Sass);
  - framework_backend: frameworks de servidor y arquitecturas de servicios (Django, Spring, .NET, Node.js, REST, GraphQL, microservicios);
  - base_datos: motores y servicios de bases de datos (MySQL, PostgreSQL, MongoDB);
  - herramienta_software: programas y herramientas de uso general o de un oficio (Excel, SAP, AutoCAD, Jira, Figma, Postman);
  - nube: plataformas y servicios en la nube (AWS, Azure, Google Cloud, Firebase);
  - control_versiones: Git, GitHub, GitLab, SVN;
  - sistema_operativo: Windows, Linux, macOS;
  - movil: desarrollo móvil y sus librerías (Android SDK, Jetpack Compose, Retrofit, Hilt, Swift, Flutter);
  - ia: inteligencia artificial, aprendizaje automático, ciencia de datos y herramientas de IA (TensorFlow, LLMs, ChatGPT);
  - pruebas: pruebas y calidad de software y sus herramientas (JUnit, Selenium, Cypress);
  - habilidad_blanda: habilidades personales e interpersonales (liderazgo, trabajo en equipo, comunicación, servicio al cliente);
  - otra: conocimientos de un área o un oficio que no son software (contabilidad, ventas, primeros auxilios).
  Una librería o herramienta de una plataforma va en la categoría de esa plataforma (las librerías de Android son movil).
- nivel_texto: el nivel tal como aparece ("Avanzado", "80 %", "3 años"). Si el nivel es gráfico (barras, puntos o estrellas), escríbelo como fracción (por ejemplo, "4/5"). Si no hay nivel, usa "".""",
    "ejemplo": """Este fragmento es ficticio y solo ilustra las reglas de la experiencia laboral; nunca copies sus datos.

EXPERIENCIA
Comercializadora Delta S.A. de C.V. | Monterrey, N.L.
Supervisor de ventas (2021 - actualidad) / Ejecutivo de ventas (2018 - 2021)
• Atención a cartera de 40 clientes
• Cumplimiento de metas trimestrales
Hotel Sol | jun 2014 – feb 2016
Asistente administrativo / Recepcionista (medio tiempo)
Analista de datos - creación de reportes en Power BI
Freelance | mar 2012 – dic 2013

Experiencias que le corresponden:
[{"puesto": "Supervisor de ventas", "empresa": "Comercializadora Delta S.A. de C.V.", "ubicacion": "Monterrey, N.L.", "modalidad": "", "tipo": "empleo", "fechas_texto": "2021 - actualidad", "inicio": "2021", "fin": "", "actual": true, "descripcion": "Atención a cartera de 40 clientes\\nCumplimiento de metas trimestrales", "descripcion_compartida": true},
 {"puesto": "Ejecutivo de ventas", "empresa": "Comercializadora Delta S.A. de C.V.", "ubicacion": "Monterrey, N.L.", "modalidad": "", "tipo": "empleo", "fechas_texto": "2018 - 2021", "inicio": "2018", "fin": "2021", "actual": false, "descripcion": "Atención a cartera de 40 clientes\\nCumplimiento de metas trimestrales", "descripcion_compartida": true},
 {"puesto": "Asistente administrativo / Recepcionista", "empresa": "Hotel Sol", "ubicacion": "", "modalidad": "", "tipo": "empleo", "fechas_texto": "jun 2014 – feb 2016", "inicio": "2014-06", "fin": "2016-02", "actual": false, "descripcion": "(medio tiempo)", "descripcion_compartida": false},
 {"puesto": "Analista de datos", "empresa": "Freelance", "ubicacion": "", "modalidad": "", "tipo": "independiente", "fechas_texto": "mar 2012 – dic 2013", "inicio": "2012-03", "fin": "2013-12", "actual": false, "descripcion": "creación de reportes en Power BI", "descripcion_compartida": false}]""",
    "revision_final": """Antes de responder, revisa que:
- cada puesto, estudio, curso y proyecto del CV aparezca una sola vez y en la lista que le corresponde;
- ningún curso, bootcamp o programa de formación haya quedado como experiencia;
- cada experiencia tenga su propio periodo, sin separar los cargos que el CV da juntos con un solo periodo;
- puesto y empresa no lleven complementos (jornada, contrato, clientes, intermediarios, sucursales, ciudad, nombres de personas, "Independiente" o "Freelance");
- las descripciones estén completas y no mezclen líneas de otra columna ni de otro puesto;
- las fechas sigan el formato indicado y actual sea coherente con fin;
- ningún texto del CV haya quedado fuera (lo que no tenga lugar va en otros);
- no aparezcan números de identificación oficial ni datos de contacto de las referencias.""",
}


def _replace_block(prompt: str, tag: str, body: str) -> str:
    pattern = re.compile(rf"<{tag}>\n.*?\n</{tag}>", re.S)
    assert len(pattern.findall(prompt)) == 1, tag
    return pattern.sub(lambda _: f"<{tag}>\n{body}\n</{tag}>", prompt)


SYSTEM_PROMPT_V32 = SYSTEM_PROMPT_V31
for _tag, _body in V32_BLOCKS.items():
    SYSTEM_PROMPT_V32 = _replace_block(SYSTEM_PROMPT_V32, _tag, _body)

# v3.3: la v3.2 con las reglas para lo que Haiku todavía confundía (proyectos y cursos dentro de la sección de
# experiencia, rangos sin fecha de inicio, estado de los estudios y niveles de idioma por habilidad). Los
# complementos del puesto y de la empresa también se limpian en código (clean_extraction en schema.py).
V33_CHANGES = [
    (
        "- No incluyas estudios, cursos ni proyectos personales o académicos: van en sus propias listas. Un programa de "
        "formación (bootcamp, academia o curso) va en certificaciones aunque el CV lo nombre con un cargo "
        "(\"Desarrolladora Frontend\").",
        "- No incluyas estudios, cursos ni proyectos personales o académicos: van en sus propias listas, aunque el CV los "
        "ponga en la sección de experiencia. Un programa de formación (bootcamp, academia o curso) va en certificaciones "
        "aunque el CV lo nombre con un cargo (\"Desarrolladora Frontend\"). Una entrada que solo nombra un proyecto o una "
        "investigación, sin un cargo (por ejemplo, \"Heat Islands – University of Sonora\"), va en proyectos; si indica "
        "un cargo (asistente de investigación, becario), es experiencia.",
    ),
    (
        "  - \"Agente de Ventas TELCEL de tiempo completo\" es puesto \"Agente de Ventas\" y su descripción empieza con "
        "\"TELCEL de tiempo completo\".",
        "  - \"Agente de Ventas TELCEL de tiempo completo\" es puesto \"Agente de Ventas\" y su descripción empieza con "
        "\"TELCEL de tiempo completo\";\n"
        "  - \"Part time Professor\" es puesto \"Professor\" y su descripción empieza con \"Part time\";\n"
        "  - \"Frontend Developer – UI Engineering\" es puesto \"Frontend Developer\" y su descripción empieza con "
        "\"UI Engineering\".",
    ),
    (
        "esa fecha es inicio y también fin, salvo que el puesto siga vigente.",
        "esa fecha es inicio y también fin, salvo que el puesto siga vigente. Si al rango le falta la fecha de inicio "
        "(\"- oct 2005\" o \"to Oct 2005\"), inicio queda vacío y fin es esa fecha.",
    ),
    (
        "- estado: concluido (titulado, egresado, graduado o con fecha de fin ya pasada), en_curso, inconcluso (trunco o "
        "sin terminar), o \"\" si no se puede saber.",
        "- estado: concluido si el CV dice titulado, egresado o graduado, o si la fecha de fin ya pasó y el CV no dice "
        "que quedó sin terminar; en_curso si sigue estudiando; inconcluso si dice trunco o sin terminar; \"\" solo si no "
        "hay fechas ni otra pista.",
    ),
    (
        "Si el CV da niveles distintos por habilidad (lectura, escritura, conversación), usa el más bajo.",
        "Si el CV da niveles distintos por habilidad (lectura, escritura, conversación), usa el más bajo (por ejemplo, "
        "\"intermedio en lectura y escritura, básico en conversación\" → A2).",
    ),
]
SYSTEM_PROMPT_V33 = SYSTEM_PROMPT_V32
for _old, _new in V33_CHANGES:
    assert SYSTEM_PROMPT_V33.count(_old) == 1, _old
    SYSTEM_PROMPT_V33 = SYSTEM_PROMPT_V33.replace(_old, _new)

# Cada CV se pide en dos partes (ver FULL_PARTS en schema.py); esta instrucción va en el mensaje del usuario
# para que el system prompt sea idéntico en ambas.
PART_INSTRUCTIONS = {
    "trayectoria": (
        "En esta respuesta devuelve solo el idioma, las secciones, la experiencia laboral, la educación, las "
        "certificaciones y los proyectos. Los datos personales, los contactos, el perfil, los idiomas, las habilidades "
        "y las demás listas se extraen en otra respuesta con las mismas reglas."
    ),
    "perfil": (
        "En esta respuesta devuelve solo los datos personales, los contactos, el perfil, los idiomas, las habilidades, "
        "los logros, las publicaciones, las referencias, los intereses y otros. La lista de secciones, la experiencia "
        "laboral, la educación, las certificaciones y los proyectos se extraen en otra respuesta con las mismas reglas: "
        "no los repitas en otros."
    ),
}


def with_text(messages: list[dict], text: str) -> list[dict]:
    """Agrega un bloque de texto al final del mensaje del usuario."""
    return [{"role": "user", "content": [*messages[0]["content"], {"type": "text", "text": text}]}]


# v3_revision: segunda pasada que corrige el borrador de la v3 contra el mismo CV.
REVIEW_INTRO = (
    "Debajo está un borrador de la extracción de este CV, hecho por otro sistema con las mismas reglas. "
    "Revísalo contra el CV: corrige los errores, agrega lo que falte y quita lo que no esté en el CV. "
    "Devuelve la extracción completa ya corregida."
)


def with_draft(messages: list[dict], draft: dict) -> list[dict]:
    """Agrega el borrador de la extracción al final del mensaje del usuario (después del CV y su introducción)."""
    return with_text(messages, f"{REVIEW_INTRO}\n\n<borrador>\n{json.dumps(draft, ensure_ascii=False)}\n</borrador>")


TEXT_INTRO = (
    "Este es el texto extraído automáticamente de un CV en PDF. En los diseños de varias columnas "
    "el orden del texto puede venir mezclado."
)
PDF_INTRO = "Este es el CV en PDF."
IMAGES_INTRO = (
    "Estas son las páginas de un CV escaneado o fotografiado, como imágenes. Lee el texto "
    "directamente de las imágenes."
)
PORTFOLIO_INTRO = (
    "Estas son las páginas del currículum dentro de un CV de diseño. El resto del documento es un "
    "portafolio de proyectos en imágenes y no se incluye."
)


def _b64(data: bytes) -> str:
    return base64.standard_b64encode(data).decode("ascii")


def text_messages(cv_text: str) -> list[dict]:
    return [{"role": "user", "content": f"{TEXT_INTRO}\n\n<cv>\n{cv_text}\n</cv>"}]


def pdf_bytes_messages(pdf_bytes: bytes, intro: str = PDF_INTRO) -> list[dict]:
    return [{
        "role": "user",
        "content": [
            {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": _b64(pdf_bytes)}},
            {"type": "text", "text": intro},
        ],
    }]


def pdf_messages(pdf_path: Path) -> list[dict]:
    return pdf_bytes_messages(pdf_path.read_bytes())


def image_messages(images: list[bytes]) -> list[dict]:
    blocks = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": _b64(image)}} for image in images]
    return [{"role": "user", "content": [*blocks, {"type": "text", "text": IMAGES_INTRO}]}]


POINTERS_INTRO = (
    "Debajo está el texto del mismo PDF con las líneas numeradas. Úsalo para indicar las descripciones por número de línea."
)


def numbered_text(lines: list[str]) -> str:
    return "\n".join(f"{i:04d}| {line}" for i, line in enumerate(lines, 1))


def with_numbered_lines(messages: list[dict], lines: list[str]) -> list[dict]:
    """Agrega el texto numerado al final del mensaje del usuario (después del PDF y su introducción)."""
    content = list(messages[0]["content"])
    content.append({"type": "text", "text": f"{POINTERS_INTRO}\n\n<lineas>\n{numbered_text(lines)}\n</lineas>"})
    return [{"role": "user", "content": content}]
