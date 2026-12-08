# Ejemplos de las reglas en CVs de Kaggle

Para cada regla, un CV donde se necesita y, si la regla empeora algún puesto, un CV donde falla. Cada ejemplo muestra:

- el **fragmento exacto del PDF**, con las líneas tal como las lee pdfplumber (con sus defectos de codificación, como `ï¼` o `Â`); la línea con las fechas del puesto va marcada con ► y la línea que la regla cambia de tipo, con ✱;
- lo que marca el **HTML de referencia** para ese puesto, y lo que extraen las reglas **sin la regla** y **con ella**.

En las reglas que deciden con la posición o el estilo de las líneas, el fragmento trae a la izquierda los datos de pdfplumber que usa la regla (solo esos), y una nota dice qué umbral aplica:

| Columna | Qué es |
|---|---|
| `x0` | Dónde empieza la línea: la `x` de su primera palabra, en puntos desde el borde izquierdo de la página |
| `pal.` | Cuántas palabras tiene la línea |
| `tam.` | Tamaño de letra de la línea (la mediana de sus palabras), en puntos |
| `negr.` | Si la línea va en negritas (más de la mitad de sus palabras en una fuente "Bold" o "Black") |
| `sección` | A qué sección pertenece la línea según las reglas; * marca la línea que es el encabezado |

Las reglas que solo miran el texto (por ejemplo, la palabra antes de una fecha) no llevan columnas.

Algunos CVs de Kaggle traen correos, teléfonos o nombres de contactos. Los fragmentos que los tienen no se usan como ejemplo, y si quedara alguno se cambia por `[dato de contacto]`.

Todo sale de la partición de desarrollo de Kaggle (1,223 CVs públicos), la misma donde se midió cada regla. Los CVs reales de Necodex no aparecen aquí. Kaggle anonimiza las empresas y los lugares ("Company Name", "City , State"), así que la empresa y el lugar no se comparan con la referencia.

Cómo se compara cada regla:
- **Versión 1:** sus tres componentes que más aportan, apagados contra encendidos.
- **Versión 2:** la versión 1 contra la versión 1 más la regla.
- **Versión 3:** la versión 2 contra la versión 2 más la regla.

Qué hace cada regla y cómo funciona: `COMO_FUNCIONAN_LAS_REGLAS.md`. Sus números completos: `EXPERIMENTO_REGLAS.md` §3 a §5. Este documento se genera con `uv run python -m extraccion.reglas_ejemplos`.

## Versión 1: los componentes que más aportan

### `linea_arriba`: El cargo puede ir en la línea de arriba de las fechas

En Kaggle desarrollo, la regla arregla 994 puestos y empeora 28.

**Dónde se necesita:** CV `34131484` (SALES), `CVs/data/data/SALES/34131484.pdf`. Puesto 2 de la referencia: "Sales Representative" (July 2016 to September 2016).

```text
    x0 pal. │
  33.3    1 │    â€‹
  33.3    1 │    â€‹
  33.3    2 │    Sales Representative
  33.3   11 │ ►  July 2016 to September 2016 Company Name ï¼​ City , State
  57.3    4 │    Established new customer accounts.
  57.3    7 │    Updated database with customer and sales information.
  57.3    5 │    Generated high volume of referrals.
```

Qué mira la regla: la línea de arriba de las fechas entra al puesto si tiene a lo más 10 palabras (16 si trae un separador como " - "), no tiene viñeta ni fechas, y no empieza más de 8 puntos a la derecha (`x0`) de la línea de fechas.

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | Sales Representative | | | 2016-07 a 2016-09 | Established new customer accounts. Updated database with cu… | |
| Sin la regla | Company Name ï¼​ City , State | (vacía) | (vacía) | 2016-07 a 2016-09 | Established new customer accounts. Updated database with cu… | ✗ cargo incorrecto |
| Con la regla | Sales Representative | Company Name | City , State | 2016-07 a 2016-09 | Established new customer accounts. Updated database with cu… | ✓ completamente correcto |

**Dónde falla la regla:** CV `18714571` (HEALTHCARE), `CVs/data/data/HEALTHCARE/18714571.pdf`. Puesto 2 de la referencia: "CNA in Skilled Healthcare" (04/2013 to 12/2013).

```text
    x0 pal. │
  33.3    5 │    Monitored patients with acute conditions.
  33.3    1 │    â€‹
  33.3    1 │    â€‹
  33.3    3 │ ►  04/2013 to 12/2013
  33.3   10 │    CNA in Skilled Healthcare Company Name ï¼​ City , State
  33.3   10 │    Assisted patients with multiple chronic diagnoses, including COPD and asthma.
  33.3    7 │    Supported patients with customized patient teaching tools.
```

Qué mira la regla: la línea de arriba de las fechas entra al puesto si tiene a lo más 10 palabras (16 si trae un separador como " - "), no tiene viñeta ni fechas, y no empieza más de 8 puntos a la derecha (`x0`) de la línea de fechas.

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | CNA in Skilled Healthcare | | | 2013-04 a 2013-12 | Assisted patients with multiple chronic diagnoses, includin… | |
| Sin la regla | CNA in Skilled Healthcare Company Name ï¼​ City , State | (vacía) | (vacía) | 2013-04 a 2013-12 | Assisted patients with multiple chronic diagnoses, includin… | ✓ completamente correcto |
| Con la regla | — | — | — | — | — | ✗ no se encontró el puesto |

### `solo_experiencia`: Los puestos se buscan solo dentro de la sección de experiencia

En Kaggle desarrollo, la regla arregla 719 puestos y empeora 177.

**Dónde se necesita:** CV `24592627` (AUTOMOBILE), `CVs/data/data/AUTOMOBILE/24592627.pdf`. Puesto 8 de la referencia: "Deputy Sheriff" (January 1972 to January 1973).

```text
sección          │
experiencia      │    Normal Police duties.
experiencia      │    Worked Patrol, Special Investigations Unit, Traffic Division on a motorcycle.
experiencia      │    Deputy Sheriff
experiencia      │ ►  January 1972 to January 1973 Company Name ï¼​ City , State
experiencia      │    In the Sheriff's Academy, Biscailuz Center Jail and Main County Jail.
educacion*       │ ✱  Education
educacion        │    Associate Degree : Criminology , 1972 Long Beach Comm. College ï¼​ City , State
educacion        │    Criminology
```

La línea ✱ ("Education") es el encabezado de **educacion**: con la regla, la sección de experiencia termina aquí; sin ella, la descripción del último puesto sigue con las líneas de abajo.

Qué mira la regla: con la regla, los puestos y sus descripciones solo toman líneas de las secciones de experiencia; la columna dice a qué sección pertenece cada línea con la regla (* = la línea es el encabezado).

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | Deputy Sheriff | | | 1972-01 a 1973-01 | In the Sheriff's Academy, Biscailuz Center Jail and Main Co… | |
| Sin la regla | Deputy Sheriff | Company Name | City , State | 1972-01 a 1973-01 | In the Sheriff's Academy, Biscailuz Center Jail and Main Co… | ✗ descripción menos de 90 % igual |
| Con la regla | Deputy Sheriff | Company Name | City , State | 1972-01 a 1973-01 | In the Sheriff's Academy, Biscailuz Center Jail and Main Co… | ✓ completamente correcto |

**Dónde falla la regla:** CV `17111768` (INFORMATION-TECHNOLOGY), `CVs/data/data/INFORMATION-TECHNOLOGY/17111768.pdf`. Puesto 2 de la referencia: "Computer Technician Specialist" (August 2009 to January 2010).

```text
sección          │
contacto         │    Planning, Programming, Budgeting and Execution course
contacto         │    Teambuilding
contacto         │    This Is Transforming DISA
contacto         │ ►  August 2009 to January 2010
contacto         │    Company Name City , State Computer Technician Specialist
contacto         │    Managed, provisioned, configured, built and staged operational computer systems for Navy/Marine Corps Intrane…
contacto         │    March 2008 to August 2009
```

Qué mira la regla: con la regla, los puestos y sus descripciones solo toman líneas de las secciones de experiencia; la columna dice a qué sección pertenece cada línea con la regla (* = la línea es el encabezado).

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | Computer Technician Specialist | | | 2009-08 a 2010-01 | Managed, provisioned, configured, built and staged operatio… | |
| Sin la regla | Company Name City , State Computer Technician Specialist | (vacía) | (vacía) | 2009-08 a 2010-01 | Managed, provisioned, configured, built and staged operatio… | ✓ completamente correcto |
| Con la regla | — | — | — | — | — | ✗ no se detectó la sección de experiencia |

### `sangria`: Una línea con más sangría que la de fechas es descripción, no encabezado del puesto

En Kaggle desarrollo, la regla arregla 327 puestos y empeora 1.

**Dónde se necesita:** CV `10898339` (SALES), `CVs/data/data/SALES/10898339.pdf`. Puesto 1 de la referencia: "Sales Associate" (August 2013 to December 2013).

```text
    x0 │
  59.1 │    Good at following instructions Strong work ethic
  33.3 │    Experience
  33.3 │    Sales Associate
  33.3 │ ►  August 2013 to December 2013 Company Name ï¼​ City , State
  33.3 │    Responsibilities:
  57.3 │    â€¨Make the customer happyâ€¨
  57.3 │    Great customer servicesâ€¨
```

Qué mira la regla: una línea que empieza más de 8 puntos a la derecha (`x0`) de la línea de fechas ya es descripción, no parte del encabezado del puesto.

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | Sales Associate | | | 2013-08 a 2013-12 | Responsibilities: Make the customer happy Great customer se… | |
| Sin la regla | Sales Associate | Company Name | City , State | 2013-08 a 2013-12 | Great customer servicesâ€¨ Perform assigned/unassigned task… | ✗ descripción menos de 90 % igual |
| Con la regla | Sales Associate | Company Name | City , State | 2013-08 a 2013-12 | â€¨Make the customer happyâ€¨ Great customer servicesâ€¨ Pe… | ✓ completamente correcto |

**Dónde falla la regla:** CV `19786924` (TEACHER), `CVs/data/data/TEACHER/19786924.pdf`. Puesto 1 de la referencia: "Lead Teacher" (10/1992 to Current).

```text
    x0 │
  35.1 │    Knowledge of excel/word/power pointÂ
  35.1 │    Work within a budget Snack/Meal Planning
  33.3 │    Work History
  33.3 │ ►  Lead Teacher Company Name - City , State 10/1992 - Current
  57.3 │    Adopted technological advancements that engaged and empowered children.
  57.3 │    Motivated teaching staff to continually improve strategies and maximize student learning.
  57.3 │    Planned and prepared activities for preschool students.
```

Qué mira la regla: una línea que empieza más de 8 puntos a la derecha (`x0`) de la línea de fechas ya es descripción, no parte del encabezado del puesto.

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | Lead Teacher | | | 1992-10 a actual | Adopted technological advancements that engaged and empower… | |
| Sin la regla | Lead Teacher | Company Name | City , State | 1992-10 a actual | Adopted technological advancements that engaged and empower… | ✓ completamente correcto |
| Con la regla | Lead Teacher | Company Name | City , State | 1992-10 a actual | Adopted technological advancements that engaged and empower… | ✗ descripción menos de 90 % igual |

## Versión 2: correcciones del análisis de errores en Kaggle

### `encabezado_no_oracion`: Un encabezado no termina en punto ni empieza con minúscula

En Kaggle desarrollo, la regla arregla 117 puestos y empeora 2.

**Dónde se necesita:** CV `29897742` (AGRICULTURE), `CVs/data/data/AGRICULTURE/29897742.pdf`. Puesto 2 de la referencia: "Agriculture/Credit Recovery Teacher" (08/2000 to Current).

```text
 tam. negr. pal. │
 11.4    no    6 │    Company Name â€“ City , State
 11.4    no   25 │    I implement and started the Adult Ed Program for the district, Continue to work the students to help them ach…
 11.4    no    1 │ ✱  diplomas
 11.4    no    7 │ ►  Agriculture/Credit Recovery Teacher , 08/2000 to Current
 11.4    no    6 │    Company Name â€“ City , State
 11.4    no   18 │    Planned and conducted activities for a balanced program of instruction, demonstration, and work time that pro…
 11.4    no    6 │    opportunities to observe, question, and investigate.
```

La línea ✱ ("diplomas") es encabezado de **certificaciones** sin la regla y de **ninguna sección** con ella.

Qué mira la regla: un encabezado de sección tiene a lo más 5 palabras; si no coincide con el léxico, también cuenta cuando destaca (negritas, mayúsculas o al menos 15 % más grande que el cuerpo del CV, que aquí mide 11.4 pt) y empieza con una frase del léxico.

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | Agriculture/Credit Recovery Teacher | | | 2000-08 a actual | Planned and conducted activities for a balanced program of … | |
| Sin la regla | — | — | — | — | — | ✗ no se encontró el puesto |
| Con la regla | Agriculture/Credit Recovery Teacher | Company Name â€“ City , State | (vacía) | 2000-08 a actual | Planned and conducted activities for a balanced program of … | ✓ completamente correcto |

**Dónde falla la regla:** CV `12254068` (CHEF), `CVs/data/data/CHEF/12254068.pdf`. Puesto 6 de la referencia: "Advanced Sales Director" (January 1994 to January 2000).

```text
 tam. negr. pal. │
 11.4    no   15 │    Fashion and promote special events targeting specific markets including senior citizens and middle income fam…
 11.4    no   10 │    Develop and grow business establishing synergistic relationships with like-minded professionals.
 11.4    no    3 │    Advanced Sales Director
 11.4    no   11 │ ►  January 1994 to January 2000 Company Name ï¼​ City , State
 11.4    no   19 │    Independently coordinate customer service training program for Health First, Inc.; developed system to schedu…
 11.4    no   15 │    extensive multi-disciplinary seven week training course; developed special events including customer service …
 11.4    no    1 │    meetings.
                 │   …
 11.4    no    3 │    others as needed.
 11.4    no   20 │    Respond to and address customer complaints and assist the patients, their families and staff to ultimately en…
 11.4    no    1 │ ✱  experience.
 11.4    no   17 │    Provided Customer Service Training programs to Health First Directors and Managers outside the hospital (Home…
 11.4    no   14 │    Business Office, Health First Health Plans) as a consultant after I left the organization.
```

La línea ✱ ("experience.") es encabezado de **experiencia** sin la regla y de **ninguna sección** con ella.

Qué mira la regla: un encabezado de sección tiene a lo más 5 palabras; si no coincide con el léxico, también cuenta cuando destaca (negritas, mayúsculas o al menos 15 % más grande que el cuerpo del CV, que aquí mide 11.4 pt) y empieza con una frase del léxico.

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | Advanced Sales Director | | | 1994-01 a 2000-01 | Independently coordinate customer service training program … | |
| Sin la regla | Advanced Sales Director | Company Name | City , State | 1994-01 a 2000-01 | Independently coordinate customer service training program … | ✓ completamente correcto |
| Con la regla | Advanced Sales Director | Company Name | City , State | 1994-01 a 2000-01 | Independently coordinate customer service training program … | ✗ descripción menos de 90 % igual |

### `experiencia_por_nombre`: Un encabezado que termina (o, en español, empieza) con experiencia es de experiencia

En Kaggle desarrollo, la regla arregla 33 puestos y empeora 2.

**Dónde se necesita:** CV `29147100` (DESIGNER), `CVs/data/data/DESIGNER/29147100.pdf`. Puesto 1 de la referencia: "Multimedia Designer and Graphic Designer" (Sep 2015 to May 2016).

```text
 tam. negr. pal. │
 11.4    no    1 │    Accomplishments
 11.4    no    6 │    2014 Civic Engagement Cover Design Winner
 11.4    no    3 │ ✱  Graphic Design Experience
 11.4    no   10 │ ►  Multimedia Designer and Graphic Designer Sep 2015 to May 2016
 11.4    no    6 │    Company Name ï¼​ City , State
 11.4    no   22 │    Â Worked on branding and logo design for the office as well as inside designing of templates for the office's…
 11.4    no   15 │    Consulted with clients on poster designs for their conferences and presentations to their leadership Boards.
```

La línea ✱ ("Graphic Design Experience") es encabezado de **ninguna sección** sin la regla y de **experiencia** con ella.

Qué mira la regla: un encabezado de sección tiene a lo más 5 palabras; si no coincide con el léxico, también cuenta cuando destaca (negritas, mayúsculas o al menos 15 % más grande que el cuerpo del CV, que aquí mide 11.4 pt) y empieza con una frase del léxico.

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | Multimedia Designer and Graphic Designer | | | 2015-09 a 2016-05 | Worked on branding and logo design for the office as well a… | |
| Sin la regla | — | — | — | — | — | ✗ no se detectó la sección de experiencia |
| Con la regla | Multimedia Designer and Graphic Designer | Company Name | City , State | 2015-09 a 2016-05 | Â Worked on branding and logo design for the office as well… | ✓ completamente correcto |

**Dónde falla la regla:** CV `14055971` (BUSINESS-DEVELOPMENT), `CVs/data/data/BUSINESS-DEVELOPMENT/14055971.pdf`. Puesto 2 de la referencia: "Administrative Clerk" (September 2012 to November 2014).

```text
 tam. negr. pal. │
 11.4    no    8 │    Answered customer questions regarding products, prices and availability.
 11.4    no   12 │    Researched economic processing factors to determine the best process and sales strategies.
 11.4    no    2 │    Administrative Clerk
 11.4    no   11 │ ►  September 2012 to November 2014 Company Name ï¼​ City , State
 11.4    no    5 │ ✱  Seven years of office experience.
 11.4    no    9 │    Ensured that team member responsibilities were defined and understood.
 11.4    no    6 │    Established and maintained effective communication system.
```

La línea ✱ ("Seven years of office experience.") es encabezado de **ninguna sección** sin la regla y de **experiencia** con ella.

Qué mira la regla: un encabezado de sección tiene a lo más 5 palabras; si no coincide con el léxico, también cuenta cuando destaca (negritas, mayúsculas o al menos 15 % más grande que el cuerpo del CV, que aquí mide 11.4 pt) y empieza con una frase del léxico.

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | Administrative Clerk | | | 2012-09 a 2014-11 | Seven years of office experience. Ensured that team member … | |
| Sin la regla | Administrative Clerk | Company Name | City , State | 2012-09 a 2014-11 | Seven years of office experience. Ensured that team member … | ✓ completamente correcto |
| Con la regla | Administrative Clerk | Company Name | City , State | 2012-09 a 2014-11 | (vacía) | ✗ descripción menos de 90 % igual |

### `subtitulos`: Un encabezado con dos puntos dentro de experiencia, seguido de más fechas de puestos, es un subtítulo

En Kaggle desarrollo, la regla arregla 10 puestos y empeora 0.

**Dónde se necesita:** CV `74126637` (ADVOCATE), `CVs/data/data/ADVOCATE/74126637.pdf`. Puesto 3 de la referencia: "Sales Assosiate" (01/2013 to 12/2013).

```text
 tam. negr. pal. │
 11.4    no   13 │    Utilize the State equipment such as assign laptop, printers, fax machines, and more.
 11.4    no    3 │    Conduct home studies
 11.4    no    1 │ ✱  Accomplishments:
 11.4    no    7 │    Basic Skills Development for CPS Conservatorship certificate
 11.4    no    6 │    Best Title IV-E intern of 2014
                 │   …
 11.4    no   19 │    Complemented multiple of times on my investigation, empathy, and ability to form and sustain positive relatio…
 11.4    no   21 │    Trusted with important projects such as transporting teenagers and toddlers to other states and solve issues …
 11.4    no    1 │    worker.
 11.4    no    3 │ ►  01/2013 to 12/2013
 11.4    no    8 │    Sales Assosiate Company Name ï¼​ City , State
 11.4    no    1 │    Salesperson
 11.4    no    2 │    Customer Service
```

La línea ✱ ("Accomplishments:") es encabezado de **otros** sin la regla y de **ninguna sección** con ella.

Qué mira la regla: un encabezado de sección tiene a lo más 5 palabras; si no coincide con el léxico, también cuenta cuando destaca (negritas, mayúsculas o al menos 15 % más grande que el cuerpo del CV, que aquí mide 11.4 pt) y empieza con una frase del léxico.

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | Sales Assosiate | | | 2013-01 a 2013-12 | Salesperson Customer Service Manage fitting rooms Work any … | |
| Sin la regla | — | — | — | — | — | ✗ no se encontró el puesto |
| Con la regla | Sales Assosiate Company Name ï¼​ City , State | (vacía) | (vacía) | 2013-01 a 2013-12 | Salesperson Customer Service Manage fitting rooms Work any … | ✓ completamente correcto |

### `rango_partido`: Un rango de fechas escrito en dos o tres líneas cortas se une en una sola

En Kaggle desarrollo, la regla arregla 0 puestos y empeora 0.

La regla no cambia puestos correctos, pero en 30 CVs cambia los puestos que no están en la referencia (en total, 133 puestos inventados menos).

**Dónde se necesita:** CV `12338274` (ACCOUNTANT), `CVs/data/data/ACCOUNTANT/12338274.pdf`.

```text
pal. │
   1 │    transactions.
   1 │    Experience
   2 │ ✱  October 2011
   1 │    to
   2 │    August 2015
   6 │    Company Name City , State Accountant
```

Sin la regla, la línea ✱ abre un puesto que no existe: cargo "to", fechas "October 2011". El CV queda con 4 puesto(s) de más; con la regla, con 0.

Qué mira la regla: se une una fecha suelta en una línea de hasta 6 palabras con las 1 o 2 líneas siguientes, de hasta 3 palabras cada una.

### `fecha_en_oracion`: Una fecha después de una preposición o conjunción es parte de una oración

En Kaggle desarrollo, la regla arregla 19 puestos y empeora 0.

**Dónde se necesita:** CV `27974588` (FITNESS), `CVs/data/data/FITNESS/27974588.pdf`. Puesto 5 de la referencia: "Yoga & Group Fitness Instructor" (Jun 1998 to May 2012).

```text
   Group Fitness Instructor Sep 1998 to May 2000
   Company Name - City , State
   Introduced & Taught Body Pump to all ladies gym
►  Yoga & Group Fitness Instructor Jun 1998 to May 2012
   Company Name - City , State
   Taught at 6 different Locations for Golds gym over a 14 year period
✱  Helped to launch both Body Pump in 2002 & Body Attack in 2006
   Taught Yoga Saturday am in Porters Neck location & Yoga Sunday am at Racine
   Group Fitness Instructor Jun 1998 to Apr 2000
```

La línea ✱ ("Helped to launch both Body Pump in 2002 & Body Attack in 200") es el inicio de un puesto (ancla) sin la regla y no con ella.

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | Yoga & Group Fitness Instructor | | | 1998-06 a 2012-05 | Taught at 6 different Locations for Golds gym over a 14 yea… | |
| Sin la regla | Yoga & Group Fitness Instructor | Company Name | City , State | 1998-06 a 2012-05 | Taught at 6 different Locations for Golds gym over a 14 yea… | ✗ descripción menos de 90 % igual |
| Con la regla | Yoga & Group Fitness Instructor | Company Name | City , State | 1998-06 a 2012-05 | Taught at 6 different Locations for Golds gym over a 14 yea… | ✓ completamente correcto |

### `fecha_al_inicio`: Una línea larga con el rango y el lugar del puesto al inicio es ancla; lo que sigue al lugar es descripción

En Kaggle desarrollo, la regla arregla 91 puestos y empeora 12.

**Dónde se necesita:** CV `16248476` (CHEF), `CVs/data/data/CHEF/16248476.pdf`. Puesto 3 de la referencia: "Chef de Partie" (04/2014 to 05/2015).

```text
pal. │
  10 │    Company Name City , State Sous Chef 05/2015 to 01/2016
  11 │    Provided courteous and informative customer service in an open kitchen format.
  18 │    Expertly estimated staffing needs and adjusted hourly schedules in accordance with demand patterns, budget an…
  21 │ ►  Company Name City , State Chef de Partie 04/2014 to 05/2015 Expertly estimated staffing needs and adjusted ho…
   8 │    with demand patterns, budget and local labor laws.
  10 │    Company Name City , State Lead Cook 07/2013 to 04/2014
  13 │    Followed proper food handling methods and maintained correct temperature of all food products.
```

La línea ► ("Company Name City , State Chef de Partie 04/2014 to 05/2015 ") es el inicio de un puesto (ancla) con la regla y no sin ella.

Qué mira la regla: sin la regla, una línea de más de 16 palabras nunca es el inicio de un puesto; con ella sí, si el rango y el lugar del puesto están entre sus primeras palabras.

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | Chef de Partie | | | 2014-04 a 2015-05 | Expertly estimated staffing needs and adjusted hourly sched… | |
| Sin la regla | — | — | — | — | — | ✗ no se encontró el puesto |
| Con la regla | Company Name City , State Chef de Partie | (vacía) | (vacía) | 2014-04 a 2015-05 | Expertly estimated staffing needs and adjusted hourly sched… | ✓ completamente correcto |

**Dónde falla la regla:** CV `43311839` (CONSULTANT), `CVs/data/data/CONSULTANT/43311839.pdf`. Puesto 2 de la referencia: "IT Consultant" (January 2010 to April 2013).

```text
pal. │
  21 │    Recently moved to Application Support Team which is responsible in dealing all kinds of Production issues fro…
  19 │    organization and performing Root cause Analysis & fixing the bugs as per priority Environment: NET3.5, VS.NET…
  18 │ ✱  ASP.NET, MVC, TFS, SQL Server 2008/2012, IIS6, Restful services, JavaScript, Windows 7, Angular JS, Fiddler, …
   1 │    Interceptor.
   2 │    IT Consultant
  11 │ ►  January 2010 to April 2013 Company Name ï¼​ City , State
   5 │    Project: COMET Description: Landauer Inc.
  17 │    is the world leader in personnel radiation monitoring with a third generation proprietary state-of-the-art te…
   2 │    luminescence (OSL).
```

La línea ✱ ("ASP.NET, MVC, TFS, SQL Server 2008/2012, IIS6, Restful servi") es el inicio de un puesto (ancla) con la regla y no sin ella.

Qué mira la regla: sin la regla, una línea de más de 16 palabras nunca es el inicio de un puesto; con ella sí, si el rango y el lugar del puesto están entre sus primeras palabras.

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | IT Consultant | | | 2010-01 a 2013-04 | Project: COMET Description: Landauer Inc. is the world lead… | |
| Sin la regla | IT Consultant | Company Name | City , State | 2010-01 a 2013-04 | Project: COMET Description: Landauer Inc. is the world lead… | ✓ completamente correcto |
| Con la regla | IT Consultant | ASP.NET, MVC, TFS, SQL Server | (vacía) | 2008 a 2012 | services, JavaScript, Windows 7, Angular JS, Fiddler, dot P… | ✗ fechas incorrectas |

### `empresa_lugar_cargo`: Una línea "Empresa | Ciudad, Estado Cargo" se separa en empresa, lugar y cargo

En Kaggle desarrollo, la regla arregla 62 puestos y empeora 0.

**Dónde se necesita:** CV `29494962` (FINANCE), `CVs/data/data/FINANCE/29494962.pdf`. Puesto 3 de la referencia: "Secretary - Communications & Marketing Division" (02/2007 to 08/2014).

```text
   develop and send out 'Marketing Weekly' via email in an effort to keep division informed on comings and goings
   press releases
   social media
►  02/2007 - 08/2014
   Company Name ï¼​ City , State Secretary - Communications & Marketing Division
   manage work flow of office
   work with city council and executives on various events including city council meetings
```

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | Secretary - Communications & Marketing Division | | | 2007-02 a 2014-08 | manage work flow of office work with city council and execu… | |
| Sin la regla | Company Name | City , State Secretary - Communications & Marketing Division | (vacía) | 2007-02 a 2014-08 | manage work flow of office work with city council and execu… | ✗ cargo incorrecto |
| Con la regla | Secretary | Company Name | City , State | 2007-02 a 2014-08 | Communications & Marketing Division manage work flow of off… | ✓ completamente correcto |

## Versión 3: reglas para diseños de CVs reales

### `dos_lineas_arriba`: El encabezado puede ocupar dos líneas arriba de las fechas si están más juntas entre sí que con lo de arriba

En Kaggle desarrollo, la regla arregla 0 puestos y empeora 0. En los CVs reales (mitad de diseño, solo conteos), quitarla de la versión 3 pierde 5 puestos completamente correctos.

En Kaggle no cambia ningún puesto: su plantilla no tiene este diseño. La regla salió de los CVs reales, que no se pueden mostrar; hay un ejemplo inventado en `COMO_FUNCIONAN_LAS_REGLAS.md` (§6, ejemplo C).

### `misma_plantilla`: En un CV, el cargo va en el mismo lugar en todos los puestos: donde el léxico lo encontró en al menos dos

En Kaggle desarrollo, la regla arregla 16 puestos y empeora 0. En los CVs reales (mitad de diseño, solo conteos), quitarla de la versión 3 pierde 0 puestos completamente correctos.

**Dónde se necesita:** CV `19446337` (ACCOUNTANT), `CVs/data/data/ACCOUNTANT/19446337.pdf`. Puesto 2 de la referencia: "Corp. Accountant" (May 2012 to July 2013).

```text
   Work History
   Company Name August 2013 to Current Senior Accountant
   City , State
►  Company Name May 2012 to July 2013 Corp. Accountant
   City , State
   Company Name August 2011 to May 2012 Graduate Assistant of Economic Department
   City , State
```

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | Corp. Accountant | | | 2012-05 a 2013-07 | (vacía) | |
| Sin la regla | — | — | — | — | — | ✗ no se encontró el puesto |
| Con la regla | Corp. Accountant | Company Name | (vacía) | 2012-05 a 2013-07 | (vacía) | ✓ completamente correcto |

### `lexico_cargos_ampliado`: Léxico de cargos ampliado: palabras aprendidas de los cargos de Kaggle y oficios en español

En Kaggle desarrollo, la regla arregla 4 puestos y empeora 4. En los CVs reales (mitad de diseño, solo conteos), quitarla de la versión 3 pierde 0 puestos completamente correctos.

**Dónde se necesita:** CV `11635137` (PUBLIC-RELATIONS), `CVs/data/data/PUBLIC-RELATIONS/11635137.pdf`. Puesto 1 de la referencia: "Marketing & Communications Executive" (01/1995 to 04/2016).

```text
   Introduced aggressive marketing and public relations campaigns to launch several film distribution companies
   Professional Experience
   City
►  01/1995 to 04/2016
   Marketing & Communications Executive Company Name ï¼​ City , State
   Highly successful firm that has provided public relations and corporate communications services to more than …
   clients.
```

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | Marketing & Communications Executive | | | 1995-01 a 2016-04 | Highly successful firm that has provided public relations a… | |
| Sin la regla | — | — | — | — | — | ✗ no se encontró el puesto |
| Con la regla | Marketing & Communications Executive | Company Name | City , State | 1995-01 a 2016-04 | Highly successful firm that has provided public relations a… | ✓ completamente correcto |

**Dónde falla la regla:** CV `12254068` (CHEF), `CVs/data/data/CHEF/12254068.pdf`. Puesto 1 de la referencia: "Health Care Administrator" (April 2015 to May 2017).

```text
   decorating classes for both adults and children. Love to camp, Kayak and travel.
   Experience
   Health Care Administrator
►  April 2015 to May 2017 Company Name ï¼​ City , State
   Executive Director
   April 2013 to April 2015 Company Name ï¼​ City , State
   Community Relations Director
```

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | Health Care Administrator | | | 2015-04 a 2017-05 | (vacía) | |
| Sin la regla | Health Care Administrator | Company Name | City , State | 2015-04 a 2017-05 | (vacía) | ✓ completamente correcto |
| Con la regla | — | — | — | — | — | ✗ no se encontró el puesto |

### `anio_corto`: Un rango de fechas con año de dos dígitos ("05/19 - 03/21") también es ancla

En Kaggle desarrollo, la regla arregla 0 puestos y empeora 1. En los CVs reales (mitad de diseño, solo conteos), quitarla de la versión 3 pierde 0 puestos completamente correctos.

**Dónde falla la regla:** CV `21134923` (AGRICULTURE), `CVs/data/data/AGRICULTURE/21134923.pdf`. Puesto 1 de la referencia: "Fellow: Creating Livelihoods via Agriculture Project, Volunteering for International Professionals" (01/2015 to 05/2015).

```text
   *Excellent skills in communication and team work
   Work experience in India, Laos, Malaysia, and the US with projects in Mexico and Panama
   Experience
►  01/2015 to 05/2015
   Fellow: Creating Livelihoods via Agriculture Project, Volunteering for International Professionals Company Na…
   Senior member of multicultural, international team at local non-profit organization working with single mothe…
   increase livelihood options for beneficiaries using profits from an agriculture-based enterprise Drafted proj…
   impact areas, purpose, outputs, work plan and sustainability plan Conducted a needs assessment to benefit wom…
   Kulim, Kedah Established benchmarks and goals for the project; worked with team to ensure delivery dates were…
   progress and produced and submitted reports and presentations accordingly for the Ministry of Finance and exe…
✱  Development Volunteer, FruitFriends, Vang Vieng Laos 02/14 - 04/14 Defined, prioritized, and documented Fruit…
   long-term goals and objectives; developed monitoring and evaluation plans, including results metrics Develope…
   framework to aid in the presentation of the organization's financial standing to potential donors Worked with…
```

La línea ✱ ("Development Volunteer, FruitFriends, Vang Vieng Laos 02/14 -") es el inicio de un puesto (ancla) con la regla y no sin ella.

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | Fellow: Creating Livelihoods via Agriculture Project, Volunteering for International Professionals | | | 2015-01 a 2015-05 | Senior member of multicultural, international team at local… | |
| Sin la regla | Fellow: Creating Livelihoods via Agriculture Project, Volunteering for International Professionals Company Name ï¼​ City , State | (vacía) | (vacía) | 2015-01 a 2015-05 | Senior member of multicultural, international team at local… | ✓ completamente correcto |
| Con la regla | Fellow: Creating Livelihoods via Agriculture Project, Volunteering for International Professionals Company Name ï¼​ City , State | (vacía) | (vacía) | 2015-01 a 2015-05 | Senior member of multicultural, international team at local… | ✗ descripción menos de 90 % igual |

### `dia_del_mes`: El día antes del mes ("21 de diciembre de 2015") es parte de la fecha

En Kaggle desarrollo, la regla arregla 0 puestos y empeora 0. En los CVs reales (mitad de diseño, solo conteos), quitarla de la versión 3 pierde 0 puestos completamente correctos.

En Kaggle no cambia ningún puesto: su plantilla no tiene este diseño. La regla salió de los CVs reales, que no se pueden mostrar; hay un ejemplo inventado en `COMO_FUNCIONAN_LAS_REGLAS.md` (§5.2).

### `guion_lugar`: Un guion pegado seguido de "Ciudad, Estado" al final separa la empresa del lugar

En Kaggle desarrollo, la regla arregla 0 puestos y empeora 0. En los CVs reales (mitad de diseño, solo conteos), quitarla de la versión 3 pierde 3 puestos completamente correctos.

En Kaggle no cambia ningún puesto: su plantilla no tiene este diseño. La regla salió de los CVs reales, que no se pueden mostrar; hay un ejemplo inventado en `COMO_FUNCIONAN_LAS_REGLAS.md` (§7.2).

### `columnas_por_documento`: Un CV tiene las mismas columnas en todas sus páginas: el canal de una página se prueba en las demás

En Kaggle desarrollo, la regla arregla 0 puestos y empeora 0. En los CVs reales (mitad de diseño, solo conteos), quitarla de la versión 3 pierde 5 puestos completamente correctos.

En Kaggle no cambia ningún puesto: su plantilla no tiene este diseño. La regla salió de los CVs reales, que no se pueden mostrar; hay un ejemplo inventado en `COMO_FUNCIONAN_LAS_REGLAS.md` (§3).

### `rango_en_tabla`: Un rango partido en dos filas de una columna de fechas se une, y el resto de cada fila queda en su lugar

En Kaggle desarrollo, la regla arregla 0 puestos y empeora 0. En los CVs reales (mitad de diseño, solo conteos), quitarla de la versión 3 pierde 8 puestos completamente correctos.

En Kaggle no cambia ningún puesto: su plantilla no tiene este diseño. La regla salió de los CVs reales, que no se pueden mostrar; hay un ejemplo inventado en `COMO_FUNCIONAN_LAS_REGLAS.md` (§5.2, ejemplo D).

### `barra_lateral`: Una columna angosta (menos de un tercio de la página) es barra lateral: sus encabezados no cierran las secciones del cuerpo

En Kaggle desarrollo, la regla arregla 0 puestos y empeora 0. En los CVs reales (mitad de diseño, solo conteos), quitarla de la versión 3 pierde 6 puestos completamente correctos.

En Kaggle no cambia ningún puesto: su plantilla no tiene este diseño. La regla salió de los CVs reales, que no se pueden mostrar; hay un ejemplo inventado en `COMO_FUNCIONAN_LAS_REGLAS.md` (§3).

### `parrafo_continua`: Una línea cuya siguiente empieza con minúscula es el inicio de un párrafo: descripción, no encabezado

En Kaggle desarrollo, la regla arregla 3 puestos y empeora 0. En los CVs reales (mitad de diseño, solo conteos), quitarla de la versión 3 pierde 3 puestos completamente correctos.

**Dónde se necesita:** CV `25588694` (TEACHER), `CVs/data/data/TEACHER/25588694.pdf`. Puesto 3 de la referencia: "Director of Harris Whalen recreation camp" (06/2002 to to to 08/2004).

```text
pal. │
   4 │    Interacted with parents daily
   4 │    Evaluated and trained staff
   9 │    Supervised and organized field trips to various Rochester locations
  14 │ ►  Director of Harris Whalen recreation camp 06/2002 to 08/2004 Company Name City , State
   9 │    Directed a summer recreation camp with 2 assistant directors
   4 │    and 3 staff members.
   7 │    Supervised 60 children ages 5-14 from 9-4pm.
```

Qué mira la regla: una línea de 5 o más palabras, sin pista de empresa ni "Ciudad, Estado", cuya siguiente empieza con minúscula, es el inicio de un párrafo: descripción.

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | Director of Harris Whalen recreation camp | | | 2002-06 a 2004-08 | Directed a summer recreation camp with 2 assistant director… | |
| Sin la regla | Director of Harris Whalen recreation camp | Company Name City , State | (vacía) | 2002-06 a 2004-08 | Supervised 60 children ages 5-14 from 9-4pm. Planned theme … | ✗ descripción menos de 90 % igual |
| Con la regla | Director of Harris Whalen recreation camp | Company Name City , State | (vacía) | 2002-06 a 2004-08 | Directed a summer recreation camp with 2 assistant director… | ✓ completamente correcto |

### `vineta_privada`: Un símbolo de uso privado al inicio de la línea (viñeta de Word) es una viñeta

En Kaggle desarrollo, la regla arregla 0 puestos y empeora 0. En los CVs reales (mitad de diseño, solo conteos), quitarla de la versión 3 pierde 5 puestos completamente correctos.

En Kaggle no cambia ningún puesto: su plantilla no tiene este diseño. La regla salió de los CVs reales, que no se pueden mostrar; hay un ejemplo inventado en `COMO_FUNCIONAN_LAS_REGLAS.md` (§6).

### `coma_lugar`: En la empresa, lo que sigue a la última coma es el lugar si son de una a tres palabras con mayúscula inicial

En Kaggle desarrollo, la regla arregla 0 puestos y empeora 0. En los CVs reales (mitad de diseño, solo conteos), quitarla de la versión 3 pierde 8 puestos completamente correctos.

En Kaggle no cambia ningún puesto: su plantilla no tiene este diseño. La regla salió de los CVs reales, que no se pueden mostrar; hay un ejemplo inventado en `COMO_FUNCIONAN_LAS_REGLAS.md` (§7.2 y ejemplo B).

### `parentesis_no_cuenta`: Las palabras entre paréntesis no cuentan para el largo máximo de una línea del encabezado

En Kaggle desarrollo, la regla arregla 1 puestos y empeora 1. En los CVs reales (mitad de diseño, solo conteos), quitarla de la versión 3 pierde 1 puestos completamente correctos.

**Dónde se necesita:** CV `17111768` (INFORMATION-TECHNOLOGY), `CVs/data/data/INFORMATION-TECHNOLOGY/17111768.pdf`. Puesto 3 de la referencia: "IT Specialist STEP (Student Technology Education Program)" (March 2008 to August 2009).

```text
pal. │
   5 │    August 2009 to January 2010
   8 │    Company Name City , State Computer Technician Specialist
  14 │    Managed, provisioned, configured, built and staged operational computer systems for Navy/Marine Corps Intrane…
   5 │ ►  March 2008 to August 2009
  12 │    Company Name City , State IT Specialist STEP (Student Technology Education Program)
  10 │    Reported to Lead Supervisor of DISA Naval service desk support
  11 │    Independently managed and filed data tape entry into appropriate storage drives
```

Qué mira la regla: una línea del encabezado del puesto puede tener hasta 10 palabras; con la regla, las que van entre paréntesis no cuentan.

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | IT Specialist STEP (Student Technology Education Program) | | | 2008-03 a 2009-08 | Reported to Lead Supervisor of DISA Naval service desk supp… | |
| Sin la regla | (vacío) | (vacía) | (vacía) | 2008-03 a 2009-08 | Company Name City , State IT Specialist STEP (Student Techn… | ✗ cargo incorrecto |
| Con la regla | IT Specialist STEP | Company Name | City , State | 2008-03 a 2009-08 | (Student Technology Education Program) Reported to Lead Sup… | ✓ completamente correcto |

**Dónde falla la regla:** CV `19503224` (PUBLIC-RELATIONS), `CVs/data/data/PUBLIC-RELATIONS/19503224.pdf`. Puesto 3 de la referencia: "Adjunct Instructor" (08/2006 to 05/2007).

```text
pal. │
  17 │    Major gifts fundraiser and responsible for the multi-million dollar comprehensive campaign; Coordinate fundra…
   8 │    University Vice Presidents, Board Members, and Prospective Donors
  15 │    Significantly increased overall fundraising success while cultivating the largest gift in the university's hi…
  10 │ ►  Company Name City , State Adjunct Instructor 08/2006 to 05/2007
  17 │    Courses taught: Principles of Management (Undergraduate Level; 220 students per class); International Busines…
  13 │    Company Name City , State Instructor, Assistant Basketball Coach, Webmaster 08/2004 to 05/2006
  15 │    Courses taught â€“ Economics; Personal Finance; Advanced Computer; Web Design; Business Law for College Credit
```

Qué mira la regla: una línea del encabezado del puesto puede tener hasta 10 palabras; con la regla, las que van entre paréntesis no cuentan.

| | Cargo | Empresa | Lugar | Fechas | Descripción | Resultado |
|---|---|---|---|---|---|---|
| Referencia (HTML) | Adjunct Instructor | | | 2006-08 a 2007-05 | Courses taught: Principles of Management (Undergraduate Lev… | |
| Sin la regla | Adjunct Instructor | Company Name | City , State | 2006-08 a 2007-05 | Courses taught: Principles of Management (Undergraduate Lev… | ✓ completamente correcto |
| Con la regla | Adjunct Instructor | Company Name | City , State | 2006-08 a 2007-05 | (vacía) | ✗ descripción menos de 90 % igual |

### `fechas_entre_parentesis`: Los paréntesis alrededor de las fechas son parte de las fechas

En Kaggle desarrollo, la regla arregla 0 puestos y empeora 0. En los CVs reales (mitad de diseño, solo conteos), quitarla de la versión 3 pierde 1 puestos completamente correctos.

En Kaggle no cambia ningún puesto: su plantilla no tiene este diseño. La regla salió de los CVs reales, que no se pueden mostrar; hay un ejemplo inventado en `COMO_FUNCIONAN_LAS_REGLAS.md` (§5.2).

### `lado_del_cargo`: En "A - B" sin otra pieza, si solo B tiene palabras de cargo y no tiene pista de empresa, B es el cargo

En Kaggle desarrollo, la regla arregla 0 puestos y empeora 0. En los CVs reales (mitad de diseño, solo conteos), quitarla de la versión 3 pierde 1 puestos completamente correctos.

En Kaggle no cambia ningún puesto: su plantilla no tiene este diseño. La regla salió de los CVs reales, que no se pueden mostrar; hay un ejemplo inventado en `COMO_FUNCIONAN_LAS_REGLAS.md` (§7.3).

### `celda_derecha`: Una celda corta alineada a la derecha al final de una línea del encabezado es el lugar, no parte del cargo

En Kaggle desarrollo, la regla arregla 0 puestos y empeora 0. En los CVs reales (mitad de diseño, solo conteos), quitarla de la versión 3 pierde 3 puestos completamente correctos.

En Kaggle no cambia ningún puesto: su plantilla no tiene este diseño. La regla salió de los CVs reales, que no se pueden mostrar; hay un ejemplo inventado en `COMO_FUNCIONAN_LAS_REGLAS.md` (§6).

