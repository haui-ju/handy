# Proposal

## Why

Las fotos necesitan una herramienta propia orientada a la máxima calidad (hasta unos 5 minutos por imagen es aceptable), que funcione con cualquier orientación, tamaño y calidad de origen, y que use los mismos filtros que el video.

## What Changes

- Nueva herramienta `enhance/image/` (`uv run image/enhance.py <entrada> <salida> [opciones]`).
  - Entrada: una imagen o una carpeta. De una carpeta se leen solo las imágenes del primer nivel (las subcarpetas se ignoran) y solo con los formatos de la lista única de `shared`.
  - Salida: siempre una carpeta; el resultado queda en `<salida>/enhanced/` con el mismo nombre y formato sin pérdida (PNG por defecto; opción JPEG de alta calidad).
- Ruta de calidad máxima: el modelo ganador del laboratorio, salida x4 nativa (o el factor que corresponda al tamaño de entrada, con tope de tamaño de salida), RGB de 16 bits de punta a punta, tiles grandes con solapamiento, sin conversiones de video, orientación EXIF aplicada.
- Filtros y recomendación desde `shared` (con vistas previas sobre la propia imagen), `--log`, `--debug`, `--dry-run`, continuar tras Ctrl+C en carpetas, resumen final.

Fuera de alcance: video, lotes en paralelo en la GPU, restauración de caras (se evalúa en el laboratorio).

## Capabilities

### New Capabilities

- `mejora-de-imagen`: herramienta de imagen de calidad máxima con entrada de archivo o carpeta de un nivel.

### Modified Capabilities

Ninguna.

## Impact

- Código nuevo en `enhance/image/`, pesos en `vendor/image/`, `install.sh image`, tests con imágenes sintéticas de varias orientaciones y tamaños, README.
