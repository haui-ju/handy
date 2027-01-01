# Tasks

## 1. Herramienta de imagen

- [x] 1.1 CLI `image/enhance.py` (entrada archivo o carpeta de un nivel con la lista de formatos de `shared`; salida en `<salida>/enhanced/`; PNG por defecto y opción JPEG). Verifica: tests de descubrimiento (subcarpetas ignoradas, formatos no válidos ignorados).
- [x] 1.2 Ruta de calidad con el modelo ganador del laboratorio: factor según tamaño, tope de salida, RGB de 16 bits, tiles solapados, EXIF. Verifica: tests con imágenes sintéticas vertical, horizontal, 1:1, pequeña y grande (proporción exacta, sin costuras medibles).
- [x] 1.3 Filtros, recomendación y vistas previas desde `shared`; `--log`, `--debug`, `--dry-run`, continuar en carpetas, resumen final. Verifica: tests con modelo falso.
- [x] 1.4 Descarga de pesos en `install.sh image` con SHA-256 fijado y fila en `doctor`. Verifica: `./install.sh image` idempotente.
- [x] 1.5 README de `image/`. Verifica: `uv run pytest -q` y ruff en verde.
- [x] 1.6 Prueba final con las fotos de ejemplo (pendiente: prueba integrada).
