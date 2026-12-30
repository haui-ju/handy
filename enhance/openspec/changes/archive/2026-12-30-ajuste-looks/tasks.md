# Tasks

## 1. Reajuste

- [x] 1.1 Activar `niveles_auto` en los looks de color y reajustar `claro-aireado`, `mate-pastel`, `pelicula-calida`, `hora-dorada` y `cine` (y revisar `natural` y `sobrio`). Iterar con hojas de comparación (los 14 filtros sobre 3 cuadros del video de muestra, más un acercamiento a la piel) en `/tmp/claude-1000/enh-looks/`, revisadas a ojo con la herramienta Read. Respetar la regla de piel y mantener el carácter de `invierno`, `vivido`, `moody` y los blanco y negro. Verifica: las hojas antes y después en el informe, con una línea por look explicando qué cambió.
- [x] 1.2 Tests de los nuevos requisitos (percentil 2 de luminancia y separación de `cine`, medidos con ffmpeg y numpy sobre cuadros sintéticos o del fixture) y de la regla de piel. Integración: `uv run pytest -q` y `uv run ruff check .`.
