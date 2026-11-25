# Cadena de decisiones de las reglas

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

## Resultado

Con el CV inventado B de `COMO_FUNCIONAN_LAS_REGLAS.md` (§7.3), la versión 3 da:

```
('Residente de obra',   'Constructora Sol',        'Hermosillo', 2021-03 a actual)
('Control de calidad',  'Aceros del Norte',        'Hermosillo', 2018-01 a 2021-02)
('Gerente de sucursal', 'Materiales del Pacífico', 'Guaymas',    2015-06 a 2017-12)
```
