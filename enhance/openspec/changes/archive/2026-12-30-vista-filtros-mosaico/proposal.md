# Proposal

## Why

En la página de vistas previas cada filtro ocupa una tarjeta con sus 3 imágenes, así que para comparar los 14 hay que desplazarse mucho. Una hoja de comparación (todas las imágenes del mismo cuadro una al lado de la otra, con el nombre del filtro encima) se lee de un vistazo, como mostró el usuario.

## What Changes

- **BREAKING** (solo visual): la página pasa a un **mosaico**. Cada imagen es una celda con el nombre del filtro (y el número de cuadro si hay más de uno visible) superpuesto arriba a la izquierda. Las celdas van seguidas en orden de filtro y ocupan todo el ancho (unas 7 por fila en pantallas anchas, menos en angostas).
- **Header pequeño** tipo Next.js, fijo arriba, con el título y **3 checkboxes estilizados**: "Cuadro 1", "Cuadro 2" y "Cuadro 3". Solo se muestran las imágenes de los cuadros marcados. **Por defecto solo está marcado el 1.** Siempre debe quedar al menos uno marcado: el último no se puede desmarcar.
- **El visor aparece solo al hacer clic** en una imagen. Es una columna derecha con un header pequeño que muestra "N · filtro · cuadro K" y un **botón de cerrar**. Esc también lo cierra. Con el visor abierto, el mosaico ocupa la columna izquierda.
- **Las flechas recorren solo las imágenes visibles:** ← → en orden de lectura, ↑ ↓ el mismo cuadro en el filtro anterior o siguiente. Sin visor abierto, una flecha lo abre en la primera imagen visible.
- Sin JavaScript, la página muestra el mosaico con los 3 cuadros y el clic abre la imagen en una pestaña nueva.

Fuera de alcance: elegir el filtro desde la página y reordenar los filtros.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `filtros`: la página de vistas previas pasa a mosaico, con selección de cuadros y visor que se puede cerrar.

## Impact

- Solo `enhancer/preview_html.py`, sus tests y la frase del README.
