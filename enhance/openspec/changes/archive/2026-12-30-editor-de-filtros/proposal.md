# Proposal

## Why

Ajustar un filtro hoy significa editar el YAML, generar las vistas previas y mirar el resultado, una y otra vez. El usuario quiere crear y ajustar filtros mirando la imagen mientras mueve los controles: editar uno existente, crear uno nuevo a partir de otro (fork) o empezar desde cero.

## What Changes

- Nuevo subcomando `uv run enhance.py editor [imagen-o-video]`. Levanta un servidor local (solo en 127.0.0.1, biblioteca estándar) y abre el navegador con el editor.
- La interfaz vive en `enhance/tools/html/` (HTML, CSS y JS, sin frameworks ni recursos externos). Usa un tema oscuro tipo Next.js: limpio, profesional y fácil de usar.
  - Carga una imagen o un video (arrastrando o eligiéndolo). Con un video, un control elige el cuadro.
  - Vista previa grande con comparación antes/después (divisor deslizable) y opción de ver solo el original o solo el resultado.
  - Panel de controles con las 8 secciones del YAML como acordeón: sliders con su valor numérico editable, combobox para opciones (`quitar_bloques`, `calidad` y los LUTs instalados), interruptores para los booleanos, pestañas por color en la mezcla de colores, y tono con saturación para la gradación de color. Cada control muestra su rango y su ayuda (los mismos textos del YAML) y se puede volver a 0 con doble clic.
  - Barra superior con un combobox para elegir el filtro y los botones **Nuevo**, **Duplicar (fork)**, **Guardar**, **Guardar como** y **Deshacer cambios**. Muestra el YAML resultante en un panel.
- **La vista previa se renderiza en el servidor con el mismo motor del video** (`grading.build_graph` + ffmpeg), sobre una versión reducida de la imagen y con los cambios agrupados. Lo que se ve es exactamente lo que se obtiene.
- Guardar valida con el mismo esquema y escribe el YAML **con los comentarios de rango y efecto** de cada campo, generados desde los metadatos del esquema, que pasa a ser la única fuente de esos textos. El nombre del archivo se valida; sobrescribir pide confirmación.

Fuera de alcance: edición de video en vivo, varias imágenes a la vez, acceso desde otra máquina y deshacer paso a paso (solo "deshacer cambios" hasta lo guardado).

Puede implementarse en paralelo con `filtro-en-tramos`, `resumen-y-log` y `ajuste-looks`: solo usa la API pública de `grading`, y agrega metadatos al esquema sin cambiar su comportamiento.

## Capabilities

### New Capabilities

- `editor-de-filtros`: editor visual local de filtros con vista previa exacta y guardado de YAML comentado.

### Modified Capabilities

Ninguna en el comportamiento de los filtros. La CLI gana el subcomando `editor` dentro de esta capacidad.

## Impact

- Código nuevo:
  - `enhancer/editor/` (`server.py` con la API HTTP y `render.py` con la vista previa);
  - `enhancer/grading/yaml_writer.py` (YAML comentado desde los metadatos);
  - `enhance/tools/html/` (`index.html`, `styles.css`, `app.js`).
- Cambios en `enhancer/grading/schema.py` (metadatos de etiqueta, ayuda y unidad por campo, sin cambiar la validación), en `cli.py` (subcomando) y en los tests.
