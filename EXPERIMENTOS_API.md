# Experimentos con la API sobre la v2 (C, D, E, G y H)

**Fecha:** 23 de octubre de 2026 · **Muestra:** los 22 CVs de Necodex · **Modelo:** `claude-haiku-5-5`, esfuerzo `low`
**Base:** la v2 (`EXPERIMENTO_V2.md`). Todas las solicitudes se arman en `extraccion/arms.py`, así que una misma solicitud es idéntica en vivo o por lote.

| Exp. | Pregunta | Resultado corto | Costo |
|---|---|---|---|
| C | ¿Qué tan estable es Haiku entre corridas idénticas? ¿Sirve votar? | Muy estable: 97–98 % de los campos idénticos en las 3 corridas; solo 2 campos sin mayoría | $0.043 (una corrida extra) |
| D | ¿Funciona la Batch API y cuánto tarda? | 22/22 en 3.2 min, a la mitad del precio | $0.022 |
| E | ¿Ahorra pedir la descripción como rangos de líneas? | No con Haiku: −15 % de salida pero +29 % de entrada; costo igual | $0.043 |
| G | ¿Se pueden ligar las empresas al catálogo de Necodex? | 47 % ligadas, 37 % nuevas, 16 % ambiguas (sobre todo por duplicados del catálogo) | $0.010 |
| H | ¿Cuesta mucho agregar educación e idiomas? | +18 % de costo, sin afectar la experiencia laboral | $0.051 |

Gasto total de estos experimentos: **≈ $0.19 USD**.

---

## C. Consistencia entre corridas y voto por mayoría

**Qué se hizo:** tres corridas de la misma solicitud v2: `v2` (en vivo), `v2_rep2` (en vivo) y `v2_lote` (Batch API). Los puestos de cada CV se alinean contra la primera corrida y se compara campo por campo (`extraccion/consistency.py`).

| Campo | Las 3 iguales | 2 de 3 | Sin mayoría |
|---|---|---|---|
| puesto | 97.6 % | 1.6 % | 0.8 % |
| empresa | 97.6 % | 2.4 % | 0 % |
| ubicación | 96.8 % | 3.2 % | 0 % |
| inicio | 98.4 % | 1.6 % | 0 % |
| fin | 98.4 % | 0.8 % | 0.8 % |
| actual | 97.6 % | 2.4 % | 0 % |
| descripción | 92.9 % | 7.1 % | 0 % |

- 19 de 22 CVs tienen el mismo número de puestos en las tres corridas; 124 puestos aparecen en las tres.
- Solo 2 campos quedan sin mayoría, los dos en `nec_14` (un trabajo de investigación que una corrida tituló por la tarea y otra por el proyecto).
- **Conclusión:** votar casi no cambia el resultado, porque las corridas ya coinciden. Lo útil es usar el desacuerdo como alarma: los pocos campos que cambian entre corridas son los dudosos. Pero triplicar el costo para detectar el 2 % de los campos no conviene en la corrida completa; sirve como prueba de calidad sobre una muestra.
- La salida por mayoría queda en `salidas/respuestas/v2_consenso/` y el detalle en `salidas/evaluacion/consistencia/`.

## D. Batch API

**Qué se hizo:** la misma v2 enviada como un lote (`extraccion/batch.py`).

- 22 de 22 solicitudes exitosas; **el lote tardó 3.2 minutos**.
- Costo: **$0.022**, exactamente la mitad que en vivo ($0.043).
- Los resultados son tan estables como en vivo (es una de las tres corridas del experimento C).
- **Conclusión:** para la corrida completa de 4,236 CVs, la Batch API es la vía: unos $4 en lugar de $8, sin código de concurrencia ni límites por minuto.

## E. Descripciones como rangos de líneas (punteros)

**Qué se hizo:** en los 19 PDFs digitales se agregó el texto con líneas numeradas y se pidió la descripción como rangos de líneas; Python reconstruye el texto literal. Los 3 escaneos siguieron como en v2 (brazo `v2_punteros`).

| | v2 | v2_punteros |
|---|---|---|
| Tokens de salida (19 CVs) | 51,406 | 43,522 (−15 %) |
| Tokens de entrada por CV | 6,783 | 8,733 (+29 %) |
| Costo por CV | $0.0020 | $0.0020 |
| Rangos inválidos | — | 0 |
| Descripciones ≥ 90 % iguales a v2 | — | 100 de 117 |

- El ahorro de salida se compensa con la entrada extra: en Haiku la salida cuesta 5 veces la entrada, y la mayor parte de la salida es razonamiento interno, no descripciones.
- Las diferencias se concentran en CVs difíciles:
  - en el CV de dos columnas (`nec_03`), los rangos arrastran líneas de la otra columna;
  - en `nec_11` (17 puestos), tres puestos comparten un mismo bloque de descripción: la v2 lo repite en los tres y los punteros se lo dan a uno solo.
- 6 puestos usaron `descripcion_extra` (texto que solo está en imágenes).
- **Conclusión:** no conviene adoptarlo. Es neutro en costo, garantiza texto literal, pero agrega fallas nuevas en diseños de columnas y complica el pipeline.

## G. Empresas contra el catálogo de Necodex (`CatalogCompany`)

**Qué se hizo:** cada empresa extraída por la v2 se busca por similitud contra el nombre y las variantes de las 1,298 empresas del catálogo (`extraccion/companies.py`). Las coincidencias seguras se aceptan solas; las dudosas las decide Claude entre los 5 candidatos más parecidos, con tres respuestas posibles: misma, nueva o ambigua.

| Decisión | Puestos | % |
|---|---|---|
| Ligada al catálogo por regla | 43 | 34 % |
| Ligada al catálogo por Claude | 16 | 13 % |
| Empresa nueva (Claude o similitud baja) | 46 | 37 % |
| Ambigua, para revisión | 20 | 16 % |
| Sin empresa (se usa "Unknown") | 1 | 1 % |

Reglas que hizo falta agregar al ver los resultados:

- Un nombre corto dentro de uno largo da similitud 100 ("SSG" contra "SSG Jeans"), así que solo se acepta solo si los nombres tienen longitud parecida.
- Las siglas de 4 letras o menos ("SSG", "SEC", "RDI") siempre van a Claude.
- Si la empresa coincide fuerte con dos o más entradas del catálogo, también va a Claude.
- Un mismo nombre de empresa recibe una sola decisión.

**Hallazgo principal: el catálogo está duplicado.** Por ejemplo, Support Services Group aparece como unas 18 entradas distintas ("Support Services Group", "SUPPORT SERVICE GROUP (SSG)", "SSG Contact Center", "SSG México"…), y "SSG Jeans" tiene "SSG" como variante. Casi todos los casos ambiguos vienen de ahí (Teleperformance, Tiempo Development, Vangtel, SSG) o del trabajo por cuenta propia ("Por mi propia cuenta", "Cuenta propia").

**Conclusión:** antes de cargar datos a la base conviene deduplicar `CatalogCompany` (agrupar las entradas de una misma empresa y elegir una canónica) y mapear el trabajo por cuenta propia a la entrada existente "Independiente" o "Freelance". El detalle está en `salidas/empresas/emparejamiento_v2.csv`.

## H. Educación e idiomas

**Qué se hizo:** la v2 con el esquema ampliado: educación (institución, título, nivel, especialidad, fechas) e idiomas (idioma, nivel como aparece y nivel MCER) (brazo `v2_amplio`).

- **Costo:** $0.0023 por CV contra $0.0020 (+18 %); 2 segundos más por CV.
- **La experiencia laboral no se afecta:** 121 de 125 puestos salen iguales a la v2 (96.8 %), dentro del ruido normal entre corridas (~95 %).
- **Educación:** en 21 de 22 CVs, 35 estudios, ninguno con fechas inválidas. Niveles: licenciatura 18, maestría 5, otro 4, bachillerato 3, técnico 3, secundaria 1, doctorado 1.
- **Idiomas:** en 17 de 22 CVs, 26 idiomas. Niveles MCER: C1 7, C2 7, nativo 4, B2 1, B1 1, A2 1 y 5 sin nivel.
- **Para la base de Necodex:** `ProfileLanguage` usa la escala A1–C2 sin "nativo", así que en la exportación habrá que decidir (por ejemplo, nativo → C2). Los niveles educativos tendrán que mapearse a `CatalogAcademicLevel`, que también está desordenado.
- **Revisión manual:** `salidas/evaluacion/v2_amplio_educacion_idiomas/revision_educacion_idiomas.xlsx`.

---

## Qué adoptar

1. **Batch API** para la corrida completa (D).
2. **Esquema ampliado** con educación e idiomas (H): poco costo extra y no daña la experiencia.
3. **Emparejamiento de empresas** (G), pero después de deduplicar el catálogo.
4. **No adoptar** los punteros (E) ni el voto por mayoría en la corrida completa (C); el desacuerdo entre corridas queda como herramienta de control de calidad sobre muestras.

## Cómo reproducirlo

```bash
uv run python -m extraccion.run --etiqueta v2_rep2 --ejecutar       # C: otra corrida en vivo
uv run python -m extraccion.batch --ejecutar --esperar              # D: corrida por lote (etiqueta v2_lote)
uv run python -m extraccion.consistency                             # C: análisis de las 3 corridas
uv run python -m extraccion.run --brazo v2_punteros --ejecutar      # E
uv run python -m extraccion.evaluate --brazos v2 v2_punteros        # E: comparación
uv run python -m extraccion.companies --ejecutar                    # G
uv run python -m extraccion.run --brazo v2_amplio --ejecutar        # H
uv run python -m extraccion.evaluate --brazos v2 v2_amplio          # H: experiencia laboral contra v2
uv run python -m extraccion.wide_report                             # H: educación e idiomas
```
