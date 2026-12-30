# Design

## Decisiones

- **Un solo componente de popover con cuadrícula** (`createGridPicker`) para filtros y LUTs: buscador, navegación con flechas en 2D, Enter elige, Esc cierra y devuelve el foco. Los combobox de texto se conservan para `familia`.
- **Miniaturas por `fetchThumbs`**, ya existente. Para filtros se usa `values` por variante (extensión mínima del servidor); para LUTs y opciones se usa `set` sobre los valores actuales.
- **Carga perezosa**: un `IntersectionObserver` junta las celdas visibles sin miniatura y pide un lote (máximo 48) tras un breve retraso; las celdas fuera de vista no se piden. El cliente guarda `dataURI` en un `Map` con clave `cuadro|tamaño|valores|variante`, y el cuadro cambia la clave (`state.frameKey`).
- **Opciones sutiles**: miniatura 96 px; al pasar el cursor se muestra una ampliación del centro (miniatura de 320 px recortada con CSS, 2x) en una tarjeta flotante.
- **Cache del servidor** ya existe por (cuadro, valores, tamaño); no hace falta cambiarla.

## Riesgos

- 24+ filtros y ~300 LUTs: se pide solo lo visible y en lotes, con 4 hilos en el servidor.
- Los valores de un filtro pueden referir un LUT relativo: `to_grade` ya lo resuelve.
