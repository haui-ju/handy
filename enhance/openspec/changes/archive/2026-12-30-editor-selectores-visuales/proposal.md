# Proposal

## Why

Elegir un filtro, un LUT o una opción de ruido con listas de texto obliga a probar uno por uno. El usuario novato decide mejor con la vista: ver cómo queda el cuadro actual con cada opción y elegir con los ojos.

## What Changes

- Selector de filtros (barra superior): cuadrícula de miniaturas del cuadro actual, una por filtro (incluidos los del usuario), agrupadas por familia en el orden de la lista, con nombre, filtro actual resaltado, buscador y teclado.
- Selector de LUTs: cuadrícula agrupada por marca o carpeta, con buscador, carga perezosa al desplazar (lotes de 48 como máximo), opción "Sin LUT" y LUT actual resaltado. Cada miniatura usa los valores actuales con ese LUT a la intensidad actual (100% si es 0).
- `quitar_bloques` y calidad del ruido: miniaturas pequeñas lado a lado; al pasar el cursor se amplía un recorte del centro, porque las diferencias son sutiles.
- `familia` sigue siendo un combobox.
- `POST /api/thumbs`: cada variante admite `values`, que reemplaza a los valores base antes de aplicar `set`. Así la miniatura de un filtro usa todos sus valores.
- Las miniaturas se piden solo si están visibles, se guardan en caché del cliente por clave y se refrescan al cambiar de cuadro o de los valores relevantes.

Fuera de alcance: cambiar el motor de render, nuevos filtros y el selector de familia.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `editor-de-filtros`: selectores visuales con miniaturas y variantes de valores completos en `/api/thumbs`.

## Impact

- `tools/html/{index.html,styles.css,app.js}`, `enhancer/editor/server.py`, `tools/html/README.md` y pruebas del editor.
