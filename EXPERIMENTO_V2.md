# Experimento v2: PDF con triage

**Qué cambia respecto a la v1** (ver `EXPERIMENTO_V1.md`):

- Solo se usa el modo PDF, que en la v1 ganó en los CVs difíciles y cuesta casi lo mismo que el modo texto.
- Un **triage** local decide qué se le envía a Claude según el tipo de PDF (`extraccion/triage.py`).
- Los CVs de Kaggle quedan fuera por defecto: son demasiado limpios para aportar en esta etapa. Se usarán al final como prueba de que el pipeline resuelve bien los casos fáciles.

Las instrucciones (`extraccion/prompt.py`) y el esquema de salida (`extraccion/schema.py`) son los mismos de la v1. Solo cambia la frase de introducción según la ruta.

## Triage

| Ruta | Cuándo | Qué se envía | En la muestra |
|---|---|---|---|
| `imagenes` | El PDF trae una capa OCR de ocrmypdf/Tesseract, o tiene menos de 100 caracteres por página | Cada página como imagen JPEG (lado largo de 2000 px), sin la capa de texto. Así Claude lee los píxeles y no copia los errores del OCR | `nec_01`, `nec_09`, `nec_21` |
| `portafolio` | 6 páginas o más, y al menos el 75 % sin ningún año | Un PDF con solo las páginas que tienen fechas (el currículum). El resto es portafolio de proyectos en imágenes | `nec_16` (se envía la página 1 de 24) |
| `pdf` | Todo lo demás | El PDF completo, igual que en la v1 | Los otros 18 |

La ruta elegida y su motivo quedan en `salidas/triage.json` y en cada respuesta (`"triage"`). Los CVs con portafolio quedan marcados con `tiene_portafolio: true`.

## Cómo correrlo

```bash
uv run python -m extraccion.run                 # simulación, sin API
uv run python -m extraccion.run --ejecutar      # llama a la API (pide escribir "si")
uv run python -m extraccion.evaluate            # compara pdf (v1) contra v2
```

Los resultados quedan en `salidas/evaluacion/pdf_vs_v2/`.

## Resultados (22 CVs de Necodex, 23-oct-2026)

| Métrica | v1 (PDF completo) | v2 (con triage) |
|---|---|---|
| Respuestas válidas | 100 % | 100 % |
| Experiencias por CV | 5.73 | 5.73 |
| Fechas válidas | 99.4 % | 99.4 % |
| Puesto anclado en el texto | 98.9 % | 99.7 % |
| Tokens de entrada por CV | 8,391 | 6,783 |
| Costo por CV | $0.0020 | $0.0020 |
| Costo total | $0.044 | $0.043 |

**Lo que mejoró en los CVs con ruta nueva:**

- **Foto de WhatsApp (`nec_21`):** las cuatro ubicaciones salen como "Hermosillo". En la v1, dos venían como "Herrosilo" y "Hormosilo", copiadas de la capa OCR.
- **Portafolio (`nec_16`):** de 44,383 a 5,130 tokens de entrada, a la mitad de costo. La v1 había puesto descripciones de empresas como puestos ("Interior design studio", "Business incubator company"); la v2 extrae los puestos ("Designer", "Architect").
- **Escaneo (`nec_09`):** la v1 mezclaba la empresa dentro del puesto ("SSG — Team Lead / Quality Assurance"); la v2 los separa.

**Variación entre corridas:** los 18 CVs que siguen en la ruta `pdf` reciben exactamente la misma solicitud que en la v1. De sus 111 puestos, 106 (95.5 %) salieron idénticos en todos los campos. Diferencias de alrededor del 5 % entre dos corridas son, entonces, ruido del modelo y no una mejora o un empeoramiento.

**Por revisar a mano:** `salidas/evaluacion/pdf_vs_v2/revision_necodex.xlsx` (columna `ruta_triage` para ubicar los 4 CVs con ruta nueva).
