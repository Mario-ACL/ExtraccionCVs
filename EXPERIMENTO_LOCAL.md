# Experimento: ruta local (Qwen3.5-9B) contra la ruta de API (Claude Haiku 5.5, v3.3)

**Fecha:** 26 y 27 de octubre de 2026 · **Muestra:** los 22 CVs de Necodex (contra la clave de Opus v3.2) y los 60 archivos de Kaggle en 5 formatos (contra su HTML)
**Privacidad:** ningún dato salió de la PC y no se usó la API de Anthropic. Las respuestas de Haiku son las ya guardadas de `EXPERIMENTO_V3.md`.

## Conclusión

- **Haiku v3.3 es claramente mejor que el modelo local de 9B en esta tarea.**
  - En Necodex, el modelo local tiene 22–24 puntos menos de experiencias completamente correctas (67.8 % contra 91.2 / 89.6 % con la clave v3.2), y 11–16 puntos menos con la clave v3.
  - En Kaggle tiene 5 puntos menos (92.4 % contra 97.6 %).
  - La diferencia es mayor que el ruido entre corridas (~2–4 puntos) y que lo que cambia el resultado según la clave, así que esta conclusión sí se sostiene.
- **El modelo local se acerca en lo mecánico:** encuentra los puestos (F1 de 97 %), copia las descripciones casi igual (97.5 % de similitud) y captura el 95 % del texto. Con la limpieza en código, acierta las fechas al 99–100 %.
- **Falla en lo que requiere criterio:**
  - separar el puesto de la empresa;
  - quitar la ciudad del nombre de la empresa;
  - preferir la organización sobre las personas de contacto;
  - los diseños gráficos y las fotos.
- **El razonamiento (modo "thinking") no ayuda.** Da lo mismo en experiencias completamente correctas (55.3 % contra 55.6 % en los mismos 8 CVs), es 3 veces más lento y un tercio de las corridas se quedó sin tokens.
- **Papel de la ruta local:**
  - respaldo si no hay API o autorización, con revisión humana de puesto y empresa;
  - punto de comparación para la clase;
  - candidata a una cascada.

  No sirve como extractor de producción.

## Configuración

| Pieza | Elección |
|---|---|
| Modelo | Qwen3.5-9B (Apache-2.0) en GGUF Q6_K, 7.46 GB, de `huggingface.co/unsloth/Qwen3.5-9B-GGUF`. SHA-256 verificado contra Hugging Face |
| Visión | Proyector `mmproj-F16.gguf` (918 MB): el modelo lee las páginas como imágenes |
| Servidor | llama.cpp b11912 con CUDA 13.4, en la RTX 5060 Ti de 16 GB (~8.7 GB de VRAM con contexto de 32K y 1 slot) |
| Instalación | `C:\Users\MasterHDXD\llm\` (fuera de AppData; rutas en `config.py`, `LOCAL_*`) |
| Prompt | El mismo v3.3 de Haiku, con el esquema JSON agregado al system prompt (llama-server lo usa para restringir la salida, pero el modelo no lo ve) |
| Esquema | El completo, en **una sola llamada** (el servidor local no tiene el límite de gramática de la API) y con salida restringida al esquema |
| Entrada | Lo mismo que Claude recibe de un PDF: cada página como imagen JPEG (lado largo de 1600 px) más el texto de la capa del PDF. Escaneos y fotos, solo imágenes. Mismo triage que la v2 |
| Muestreo | Temperatura 0.3 sin razonamiento y 0.6 con razonamiento, top_p 0.9 / 0.95, top_k 20, **sin presence penalty** (castigar repeticiones estorba al copiar literal) |
| Limpieza | La misma `clean_extraction` que Haiku |
| Código | `extraccion/local_llm.py` (brazos `local` y `local_pensar`) |

### Cambio en la limpieza compartida

Al revisar los errores del modelo local aparecieron dos patrones mecánicos, que se corrigen en código para todos los brazos (`extraccion/schema.py` y `extraccion/dates.py`):

- **Fechas leídas de `fechas_texto`** (`parse_range`, `refine_dates`):
  - El modelo copia literal el texto de las fechas, pero normaliza mal: dejaba vacío el inicio de casi todos los estudios y reducía "19 de diciembre de 2013" a "2013".
  - Ahora el código completa o precisa inicio, fin y actual con lo que dice el texto: rangos, "actualidad", rangos abiertos, fecha única y "jul – oct 1992".
  - No toca los textos con más de dos fechas.
- **Nombres de idiomas en español:** el modelo escribía "English" y "Spanish".

| Efecto (Necodex, clave v3.2) | Antes | Después |
|---|---|---|
| Local: educación, inicio correcto | 38.9 % | 100 % |
| Local: idiomas F1 | 57.7 % | 96.2 % |
| Local: experiencia completamente correcta | 65.3 % | 67.8 % |
| Haiku v33: experiencia completamente correcta | 91.2 / 89.6 % | 91.2 / 89.6 % (sin cambio) |

## Resultados en Necodex (22 CVs, contra la clave v3.2, misma limpieza)

| Métrica | v2 | v33 | v33_rep2 | v33_alto | **local** |
|---|---|---|---|---|---|
| Experiencias F1 | 98.4 % | 98.0 % | 98.4 % | 99.2 % | 97.2 % |
| Puesto correcto | 91.1 % | 96.8 % | 92.8 % | 96.0 % | 88.4 % |
| Empresa correcta | 95.2 % | 97.6 % | 98.4 % | 98.4 % | **76.9 %** |
| Ubicación correcta | 89.5 % | 96.8 % | 96.0 % | 97.6 % | 74.4 % |
| Inicio / fin correctos | 100 / 100 % | 100 / 100 % | 100 / 100 % | 100 / 100 % | 100 / 99.2 % |
| Similitud de descripción | 97.5 % | 98.0 % | 98.0 % | 96.8 % | 97.5 % |
| Líneas de descripción recuperadas | 91.4 % | 94.9 % | 95.7 % | 95.2 % | 93.6 % |
| **Experiencia completamente correcta** | 83.9 % | 91.2 % | 89.6 % | 89.6 % | **67.8 %** |
| Ídem, contra la clave v3 | 90.4 % | 87.3 % | 82.5 % | 86.5 % | 71.3 % |
| Educación: nivel correcto | — | 100 % | 100 % | 100 % | 91.7 % |
| Idiomas F1 / nivel MCER | — | 98 / 92 % | 100 / 100 % | 98 / 100 % | 96.2 / 88.0 % |
| Datos personales correctos | — | 97.3 % | 96.8 % | 97.7 % | 96.4 % |
| Contactos F1 | — | 95.2 % | 96.0 % | 99.2 % | 98.4 % |
| Habilidades F1 / categoría correcta | — | 95.4 / 90.3 % | 94.0 / 92.6 % | 95.6 / 95.7 % | 91.5 / 76.5 % |
| Cobertura del texto del PDF | 66.2 % | 96.9 % | 95.7 % | 97.0 % | 94.9 % |
| Números de identificación copiados | 0 | 0 | 0 | 0 | 0 |
| Segundos por CV | 9.6 | 22.1 | 20.5 | 45.5 | 63.4 |
| Costo por CV (USD) | 0.0020 | 0.0061 | 0.0059 | 0.0093 | 0 (luz) |

## Resultados en Kaggle (60 archivos, contra el HTML)

Puestos de la referencia encontrados con puesto, inicio, fin y actual correctos y la descripción al menos 90 % igual:

| Formato (archivos) | pdf (v1) | v33 | v33_alto | **local** |
|---|---|---|---|---|
| Original en inglés (20) | 95.9 % | 97.9 % | 97.9 % | 95.9 % |
| Español (10) | — | 97.7 % | 97.7 % | 90.9 % |
| Escaneo (10) | — | 96.2 % | 96.2 % | 92.5 % |
| Dos columnas (10) | — | 95.9 % | 98.0 % | 91.8 % |
| Foto de celular (10) | — | 100 % | 100 % | 87.5 % |
| **Todos (60)** | 95.9 % | 97.6 % | 97.9 % | **92.4 %** |
| Segundos por CV | 9.7 | 29 | 57 | 88 |

- En CVs limpios en inglés, el modelo local iguala a la v1 de Haiku (95.9 %).
- En las fotos pierde fechas (inicio 93 %, fin 90 %) y fidelidad de las descripciones (93.7 %). Leer una foto de baja resolución es lo más difícil para un modelo de visión de 9B.
- En español agrega algunos puestos de más (precisión de 93.5 %).

## Con razonamiento (brazo `local_pensar`, subconjunto)

Se corrió en 12 CVs de Necodex, que cubren escaneos, dos columnas, el portafolio, el CV largo y los de diseño, y en 3 archivos difíciles de Kaggle: `kag_es2col_20504094`, `kag_foto_13215696` y `kag_esfoto_10724818`.

- **4 de los 12 CVs de Necodex fallaron** (`nec_14`, `nec_17`, `nec_19` y `nec_22`): el razonamiento gastó los 16,000 tokens de salida (~5 min por CV) antes de escribir el JSON. Con un contexto de 32K no hay espacio para dar más.
- **En los 8 que terminaron** (comparación pareada; `salidas/evaluacion/local_pensar_subconjunto/`):

| Métrica | v33 | local | local_pensar |
|---|---|---|---|
| Experiencia completamente correcta | 83.7 % | 55.6 % | 55.3 % |
| Empresa correcta | 98.0 % | 80.0 % | 87.2 % |
| Similitud de descripción | 95.1 % | 93.5 % | 86.5 % |
| Líneas de descripción recuperadas | 84.6 % | 80.2 % | 72.8 % |
| Habilidad: categoría correcta | 88.2 % | 76.7 % | 68.4 % |
| Segundos por CV | 28 | 59 | 182 |

- En los 3 archivos de Kaggle, los tres brazos aciertan todos los puestos.
- **Conclusión:** razonar mejora un poco la empresa pero empeora las descripciones, triplica el tiempo y falla un tercio de las veces. No conviene.

## Errores típicos del modelo local (sin razonamiento)

| Error | Dónde | ¿Se puede corregir en código? |
|---|---|---|
| La ciudad pegada a la empresa ("ResultsCX-Hermosillo, Son.", "ICA CU, Hermosillo") | `nec_17` y `nec_22`, ~17 puestos | Posible con un catálogo de estados y ciudades de México, pero sería una regla hecha con los mismos 22 CVs |
| Personas de contacto en lugar de la organización (el nombre de un ingeniero en lugar de la constructora) | `nec_06` | No |
| Puesto y empresa invertidos ("Reactic" como puesto) | `nec_16` (diseño) y `nec_09` (escaneo) | No |
| Complementos sin puntuación que no quita ("Agente de Ventas TELCEL de tiempo completo") | `nec_21` | No (Haiku con esfuerzo bajo tampoco) |
| "Arquitecta Independiente" sin separar | `nec_03` | No (Haiku con esfuerzo bajo tampoco) |
| Categoría de las habilidades | Varios | No |

## Tiempo y costo

| | Haiku v33 | Local sin razonamiento |
|---|---|---|
| Segundos por CV | ~22 en vivo | 63 (Necodex) y 88 (Kaggle) |
| Tokens por CV | ~30,400 de entrada y ~6,200 de salida (dos llamadas) | ~11,200 de entrada y 3,000–3,900 de salida (una llamada), a ~50 tokens/s |
| Corpus de 4,236 CVs | ~$13 por lote, unas horas | ~75–100 h de GPU (3–4 días seguidos), $0 de API, ~20–25 kWh de luz (estimado con ~250 W del equipo) |

## Próximos pasos posibles, sin API

- Una regla de catálogo de lugares de México para quitar la ciudad de la empresa. Es general para los CVs de Necodex, pero hay que validarla con CVs nuevos.
- Una segunda pasada local corta, solo para separar puesto, empresa y ubicación con el texto del encabezado de cada puesto.
- Una cascada: el modelo local para todo, y Haiku solo para los CVs con avisos o diseños gráficos.
- Repetir la comparación cuando la clave esté revisada a mano.

## Cómo reproducirlo

Iniciar el servidor (dejarlo abierto):

```bash
uv run python -m extraccion.local_llm --servidor
```

En otra terminal:

```bash
uv run python -m extraccion.local_llm --brazo local                                   # 22 CVs de Necodex
uv run python -m extraccion.local_llm --brazo local --fuente kaggle_prueba            # 60 archivos de Kaggle
uv run python -m extraccion.local_llm --brazo local_pensar --solo nec_01 nec_03        # con razonamiento
uv run python -m extraccion.score --brazos v2 v33 v33_rep2 v33_alto local              # contra la clave de Opus
uv run python -m extraccion.score --brazos v33 local local_pensar --solo nec_01 nec_03 nec_06 nec_07 nec_09 nec_11 nec_16 nec_21 --dir-salida local_pensar_subconjunto
uv run python -m extraccion.kaggle_report --brazos pdf v33 v33_alto local --pareadas v33 local
```

El corredor salta las respuestas ya guardadas, así que se puede detener y retomar.
