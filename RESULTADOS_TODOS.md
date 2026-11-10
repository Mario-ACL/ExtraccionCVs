# Todos los experimentos: configuración, costo y exactitud

**Fecha:** 27 de octubre de 2026. Todo se volvió a puntuar ese día con el mismo código:
- la misma limpieza en código (`clean_extraction`) para todos los brazos;
- la misma clave para Necodex;
- el mismo HTML para Kaggle.

Tablas generadas desde `salidas/respuestas/`. Detalle en `salidas/evaluacion/todos_contra_referencia/`, `todos_contra_referencia_v3/` y `kaggle_prueba/`.

## Cómo leer la exactitud

- **Necodex (22 CVs): acuerdo con una clave de Claude Opus 5.5**, no exactitud real, porque nadie ha revisado la clave a mano.
  - Se reporta contra dos claves: la vigente (prompt v3.2) y la primera (prompt v3). Así se ve cuánto depende el resultado de las convenciones de la clave.
  - "Completamente correcta": puesto, empresa, inicio, fin y actual correctos, y la descripción al menos 90 % igual.
- **Kaggle: exactitud real contra el HTML** del que salieron los PDFs.
  - Cuenta los puestos con puesto, fechas y actual correctos y la descripción al menos 90 % igual.
  - Los brazos de la v1 solo se corrieron en los 20 originales en inglés; los demás, en los 60 archivos (5 formatos).
  - No evalúa la empresa (en Kaggle es un marcador genérico).
- **Cobertura:** proporción de las líneas del texto del PDF que aparecen en la extracción (19 PDFs digitales de Necodex). Es la única cifra de Necodex contra texto original.

## Tabla 1. Configuración, tokens, tiempo y costo

| Brazo | Experimento | Modelo | Esfuerzo | Prompt | Entrada y esquema | Tokens entrada / salida por CV | Segundos por CV | USD por CV | USD total |
|---|---|---|---|---|---|---|---|---|---|
| `texto` | v1 | Haiku 5.5 | bajo | v1 | Texto del PDF; secciones + experiencia | 3,544 / 2,608 | 9.5 | 0.0017 | 0.080 |
| `pdf` | v1 | Haiku 5.5 | bajo | v1 | PDF; secciones + experiencia | 8,391 / 2,314 | 9.0 | 0.0020 | 0.094 |
| `v2` | v2 | Haiku 5.5 | bajo | v2 | PDF con triage; secciones + experiencia | 6,783 / 2,564 | 9.6 | 0.0020 | 0.043 |
| `v2_rep2` | C (repetición) | Haiku 5.5 | bajo | v2 | Igual que v2 | 6,783 / 2,563 | 9.3 | 0.0020 | 0.043 |
| `v2_lote` | D (Batch API) | Haiku 5.5 | bajo | v2 | Igual que v2, por lote | 6,783 / 2,635 | lote (3.2 min en total) | 0.0010 | 0.022 |
| `v2_consenso` | C (voto de 3) | Haiku 5.5 | bajo | v2 | Mayoría de v2, v2_rep2 y v2_lote | — | — | — (sin costo propio) | — |
| `v2_punteros` | E (punteros) | Haiku 5.5 | bajo | v2 | v2 + descripciones como rangos de líneas | 8,733 / 2,192 | 8.9 | 0.0020 | 0.043 |
| `v2_amplio` | H (+ educación e idiomas) | Haiku 5.5 | bajo | v2 | v2 + educación e idiomas | 7,840 / 3,072 | 11.6 | 0.0023 | 0.051 |
| `v3` | v3 | Haiku 5.5 | bajo | v3 | PDF con triage; esquema completo (2 llamadas) | 24,540 / 5,973 | 21.7 | 0.0054 | 0.120 |
| `v3_medio` | v3 | Haiku 5.5 | medio | v3 | Igual que v3 | 24,540 / 8,750 | 32.1 | 0.0068 | 0.150 |
| `v3_revision` | v3 (2.ª pasada) | Haiku 5.5 | bajo | v3 | v3 + revisión del borrador | 28,436 / 3,705 | 12.4 | 0.0047 | 0.103 |
| `v31` | v3.1 | Haiku 5.5 | bajo | v3.1 | Esquema completo (2 llamadas) | 26,126 / 6,561 | 23.8 | 0.0059 | 0.555 |
| `v31_rep2` | v3.1 (repetición) | Haiku 5.5 | bajo | v3.1 | Igual que v31 | 26,126 / 6,386 | 22.8 | 0.0058 | 0.128 |
| `v31_medio` | v3.1 | Haiku 5.5 | medio | v3.1 | Igual que v31 | 26,126 / 8,500 | 31.1 | 0.0069 | 0.151 |
| `v31_alto` | v3.1 | Haiku 5.5 | alto | v3.1 | Igual que v31 | 26,126 / 12,109 | 44.2 | 0.0087 | 0.853 |
| `v32` | v3.2 | Haiku 5.5 | bajo | v3.2 | Esquema completo (2 llamadas) | 29,728 / 6,204 | 22.5 | 0.0061 | 0.574 |
| `v32_rep2` | v3.2 (repetición) | Haiku 5.5 | bajo | v3.2 | Igual que v32 | 29,728 / 6,132 | 21.9 | 0.0060 | 0.133 |
| `v32_alto` | v3.2 | Haiku 5.5 | alto | v3.2 | Igual que v32 | 29,728 / 12,587 | 45.7 | 0.0093 | 0.905 |
| **`v33`** | **v3.3 (producción)** | Haiku 5.5 | bajo | v3.3 | Esquema completo (2 llamadas) | 30,356 / 6,177 | 22.1 | 0.0061 | 0.584 |
| `v33_rep2` | v3.3 (repetición) | Haiku 5.5 | bajo | v3.3 | Igual que v33 | 30,356 / 5,709 | 20.5 | 0.0059 | 0.130 |
| `v33_alto` | v3.3 | Haiku 5.5 | alto | v3.3 | Igual que v33 | 30,356 / 12,441 | 45.5 | 0.0093 | 0.919 |
| `local` | Ruta local | Qwen3.5-9B Q6_K (en la PC) | sin razonamiento | v3.3 | Imágenes + texto; esquema completo (1 llamada) | 11,168 / 2,969 | 63.4 (88 en Kaggle) | 0 (luz) | 0 |
| `local_pensar` | Ruta local | Qwen3.5-9B Q6_K (en la PC) | con razonamiento | v3.3 | Igual que local; 8 de 12 CVs terminaron | 9,932 / 9,331 | 181.7 | 0 (luz) | 0 |
| `referencia_v3` | Clave 1 | Opus 5.5 | alto | v3 | Esquema completo (2 llamadas) | 24,540 / 5,631 | 43.5 | 0.2108 | 4.637 |
| `referencia_v31` | Clave 2 | Opus 5.5 | alto | v3.1 | Esquema completo (2 llamadas) | 26,126 / 5,937 | 45.4 | 0.2232 | 4.911 |
| `referencia` | Clave vigente | Opus 5.5 | alto | v3.2 | Esquema completo (2 llamadas) | 29,728 / 5,644 | 43.4 | 0.2318 | 5.099 |

- Los tokens y el tiempo son promedios en los CVs de Necodex.
- El "USD total" suma Necodex y Kaggle, donde se corrió.
- Los tokens de salida de Haiku y Opus incluyen el razonamiento interno.

## Tabla 2. Exactitud

| Brazo | Modelo y esfuerzo | Exp. completamente correctas (clave v3.2) | Ídem (clave v3) | Experiencias F1 | Empresa correcta | Cobertura del texto | Kaggle: puestos completamente correctos |
|---|---|---|---|---|---|---|---|
| `texto` | Haiku, bajo | 72.6 % | 78.4 % | 98.8 % | 90.3 % | 65.6 % | 90.7 % (20 originales) |
| `pdf` | Haiku, bajo | 82.3 % | 87.2 % | 98.4 % | 93.5 % | 66.0 % | 95.9 % (20 originales) |
| `v2` | Haiku, bajo | 83.9 % | 90.4 % | 98.4 % | 95.2 % | 66.2 % | — |
| `v2_rep2` | Haiku, bajo | 82.1 % | 91.1 % | 98.4 % | 94.3 % | 64.8 % | — |
| `v2_lote` | Haiku, bajo (lote) | 88.0 % | 91.3 % | 98.4 % | 96.8 % | 66.8 % | — |
| `v2_consenso` | Voto de 3 | 83.9 % | 90.4 % | 98.4 % | 95.2 % | 66.2 % | — |
| `v2_punteros` | Haiku, bajo | 80.6 % | 78.4 % | 98.0 % | 97.6 % | 67.7 % | — |
| `v2_amplio` | Haiku, bajo | 86.3 % | 89.6 % | 98.4 % | 96.0 % | 71.0 % | — |
| `v3` | Haiku, bajo | 84.6 % | 86.2 % | 98.4 % | 94.3 % | 96.1 % | — |
| `v3_medio` | Haiku, medio | 88.1 % | 90.6 % | 99.2 % | 97.6 % | 96.9 % | — |
| `v3_revision` | Haiku, bajo, 2 pasadas | 79.2 % | 83.3 % | 98.8 % | 88.0 % | 95.5 % | — |
| `v31` | Haiku, bajo | 81.0 % | 93.1 % | 97.3 % | 94.4 % | 97.1 % | 97.6 % (60) |
| `v31_rep2` | Haiku, bajo | 84.1 % | 90.0 % | 96.6 % | 98.4 % | 96.0 % | — |
| `v31_medio` | Haiku, medio | 84.9 % | 90.1 % | 95.8 % | 98.4 % | 96.2 % | — |
| `v31_alto` | Haiku, alto | 85.7 % | 90.8 % | 96.2 % | 98.4 % | 96.8 % | 98.3 % (60) |
| `v32` | Haiku, bajo | 91.2 % | 91.3 % | 98.0 % | 98.4 % | 97.1 % | 97.6 % (60) |
| `v32_rep2` | Haiku, bajo | 88.7 % | 88.8 % | 97.6 % | 98.4 % | 97.1 % | — |
| `v32_alto` | Haiku, alto | 91.3 % | 89.0 % | 99.2 % | 98.4 % | 96.8 % | 97.9 % (60) |
| **`v33`** | **Haiku, bajo** | **91.2 %** | **87.3 %** | **98.0 %** | **97.6 %** | **96.9 %** | **97.6 % (60)** |
| `v33_rep2` | Haiku, bajo | 89.6 % | 82.5 % | 98.4 % | 98.4 % | 95.7 % | — |
| `v33_alto` | Haiku, alto | 89.6 % | 86.5 % | 99.2 % | 98.4 % | 97.0 % | 97.9 % (60) |
| `local` | Qwen3.5-9B, sin razonamiento | 67.8 % | 71.3 % | 97.2 % | 76.9 % | 94.9 % | 92.4 % (60) |
| `local_pensar` | Qwen3.5-9B, con razonamiento | 55.3 % (8 CVs) | 66.0 % (8 CVs) | 95.9 % | 87.2 % | 91.6 % | 100 % (3 difíciles) |
| `referencia_v3` | Opus, alto | 84.9 % | 100 % (es la clave) | 98.1 % | 95.2 % | 97.1 % | — |
| `referencia_v31` | Opus, alto | 81.7 % | 84.6 % | 93.3 % | 98.4 % | 97.1 % | — |
| `referencia` | Opus, alto | 100 % (es la clave) | 84.9 % | — | — | 97.1 % | — |

`local_pensar` solo se puntúa en los 8 CVs que terminaron, que son de los más difíciles. En esos mismos 8, `local` da 55.6 %: el razonamiento no mejora.

## Lo que muestran las tablas

- **Ruido entre corridas idénticas:**
  - con la v2, las tres corridas dan 82.1 %, 83.9 % y 88.0 % (6 puntos de rango);
  - con la v3.x, las réplicas difieren entre 1.6 y 3.1 puntos.
  - Diferencias menores a ~6 puntos en Necodex no son concluyentes.
- **Ni Opus coincide consigo mismo entre versiones del prompt.** Las tres claves de Opus concuerdan entre sí solo en un 82–85 % de experiencias completamente correctas: es lo que cambian las convenciones. Por eso la mejora de la v3.1 a la v3.3 en Necodex depende de la clave (con la clave v3, la v3.3 queda abajo).
- **Lo que no depende de la clave:**
  - la cobertura (de 66 % con la v1 y la v2 a 96–97 % con el esquema completo);
  - el PDF frente al texto (82.3 % contra 72.6 % en Necodex; 95.9 % contra 90.7 % en Kaggle);
  - la ruta local frente a Haiku (67.8 % contra ~90 % en Necodex, 92.4 % contra 97.6 % en Kaggle);
  - en Kaggle, todas las versiones v3.x de Haiku quedan entre 97.6 % y 98.3 %.
- **Lo que no conviene:**
  - la segunda pasada de revisión (79.2 %);
  - los punteros (80.6 %, y 78.4 % con la clave v3);
  - el razonamiento del modelo local.
- **El esfuerzo alto** cuesta 50 % más y tarda el doble, sin una mejora consistente después de la v3.2.

## Otros gastos

| Concepto | USD |
|---|---|
| Todos los brazos de las tablas (Haiku y Opus) | 20.33 |
| Piloto v0 (antes de la v1) | 0.010 |
| Emparejamiento de empresas con Claude (experimento G) | 0.010 |
| Traducciones de Kaggle al español (Haiku) | 0.042 |
| Prueba del lote de dos partes (2 CVs) | 0.006 |
| Pruebas de compilación del esquema y prueba de conexión | < 0.01 |
| **Total de la API** | **≈ 20.40** |
| Ruta local (Qwen3.5-9B en la RTX 5060 Ti) | 0 de API; ~2.9 h de GPU en total (82 archivos sin razonamiento + 15 con razonamiento) |
