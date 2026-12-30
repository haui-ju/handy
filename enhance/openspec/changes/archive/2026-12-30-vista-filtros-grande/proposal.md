# Proposal

## Why

En la página de vistas previas las imágenes se ven pequeñas y, para verlas en grande, hay que abrir cada una en otra pestaña. Comparar filtros así es lento. El usuario quiere ver la lista de filtros y, al lado, la imagen elegida en grande, con un estilo oscuro tipo Next.js.

## What Changes

- **BREAKING** (solo visual): la página pasa a dos columnas.
  - **Izquierda:** la lista de filtros, una tarjeta por fila, con número, nombre, descripción y sus 3 imágenes en una fila.
  - **Derecha:** un panel fijo que muestra en grande la imagen en la que se hizo clic, con el número y el nombre del filtro. Mientras no se elige ninguna, muestra una indicación.
- Al hacer clic en una imagen, se abre en el panel derecho sin salir de la página ni desplazar la lista. Se resuelve solo con CSS (`:target`), sin JavaScript.
- El estilo pasa del azul marino a un tema negro tipo Next.js/Vercel: fondo `#000`, bordes finos grises, texto blanco, grises para lo secundario, tipografía de sistema con detalles en monoespaciada y estados hover sutiles.
- En pantallas angostas (menos de 1000 px), el panel pasa debajo de la lista.

Fuera de alcance: elegir el filtro desde la página, navegación con teclado entre imágenes y JavaScript.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `filtros`: la página de vistas previas tiene dos columnas, con un visor grande y el tema negro.

## Impact

- Solo el HTML y el CSS generados por `enhancer/preview_html.py` y sus tests.
