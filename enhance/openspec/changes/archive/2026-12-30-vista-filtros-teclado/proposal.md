# Proposal

## Why

Para comparar filtros hoy hay que hacer clic imagen por imagen. Con el teclado, el usuario podría recorrer todas las imágenes de seguido (izquierda y derecha) o ver el mismo cuadro con el filtro anterior o siguiente (arriba y abajo), que es la comparación más útil.

## What Changes

- Navegación con flechas en `filtros/index.html`:
  - **→ / ←:** la imagen siguiente o anterior en orden de lectura (filtro A 1, 2, 3, después filtro B 1…). En el primer y el último extremo se queda quieta.
  - **↓ / ↑:** el mismo número de imagen en el filtro siguiente o anterior (filtro A imagen 2 ↓ filtro B imagen 2). En el primer y el último filtro se queda quieta.
  - Sin imagen abierta, cualquier flecha abre la imagen 1 del primer filtro.
- La miniatura activa queda visible en la lista (desplazamiento suave si estaba fuera de vista), y el visor muestra una ayuda de teclas.
- Se agrega un script pequeño incluido en la página, sin archivos externos. Sin JavaScript, la página sigue funcionando con clic (`:target`). **BREAKING** respecto del requisito anterior de "sin JavaScript": ahora JavaScript es opcional, como mejora.
- Cambiar de imagen con el teclado no llena el historial del navegador.

Fuera de alcance: atajos para elegir el filtro desde la página, zoom y modo pantalla completa.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `filtros`: la página de vistas previas admite navegación con el teclado.

## Impact

- Solo el HTML, el CSS y el script generados por `enhancer/preview_html.py`, sus tests y una línea del README.
