# Proposal

## Why

Las vistas previas son 42 JPG repartidos en 14 carpetas. Compararlas abriendo carpeta por carpeta es lento. Una página que las muestre todas juntas, con el número y la descripción de cada filtro, permite elegir de un vistazo.

## What Changes

- Al generar las vistas previas se escribe además `filtros/index.html`: una página estática (HTML y CSS, sin JavaScript ni dependencias) con fondo azul marino y una tarjeta por filtro. Cada tarjeta muestra el número (el mismo de la lista de la terminal), el nombre, la descripción y sus 3 imágenes. Al hacer clic en una imagen se abre en tamaño completo.
- La terminal muestra la ruta de la página como enlace `file://` para abrirla directamente.

Fuera de alcance: servidor web, elegir el filtro desde la página (la elección sigue en la terminal) y comparación deslizante antes/después.

Depende del change archivado `filtros`.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `filtros`: las vistas previas incluyen una página HTML para compararlas.

## Impact

- Código: un módulo nuevo `enhancer/preview_html.py` (generación pura del HTML), `enhancer/preview.py` (lo escribe y muestra la ruta) y tests.
