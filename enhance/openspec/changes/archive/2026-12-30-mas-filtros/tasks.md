# Tasks

## 1. Diseño de los looks

- [x] 1.1 Revisar el mosaico actual (`~/Downloads/filtros/`), generar los 10 YAML con `yaml_writer.dump` y afinar valores a mano con comentarios de rango. Verifica: `load_filters(FILTERS_DIR, DEFAULT_LUT_DIRS).errors == {}` y 24 filtros.

## 2. Calibración visual

- [x] 2.1 Renderizar viejos y nuevos con el motor real sobre 3 cuadros de un video de celular, armar hojas de contacto etiquetadas en `/tmp/claude-1000/enh-mas/` (todos en el cuadro 3 y un primer plano de piel) e iterar hasta que cada look sea distinto, fuerte y con piel natural. Verifica: las hojas se revisan a ojo.

## 3. Pruebas

- [x] 3.1 Ampliar `tests/test_grading_filters.py` y `tests/test_grading_looks.py` para cubrir los 24 filtros (los de LUT se saltan sin el pack) y una prueba de que sin el pack solo fallan los 4 de LUT. Verifica: `uv run pytest -q tests/test_grading_filters.py tests/test_grading_looks.py` y `uv run ruff check tests/`.

## 4. Documentación y vistas previas

- [x] 4.1 Actualizar `filtros/README.md` (lista de filtros y nota de LUT) y la lista de filtros del `README.md`. Verifica: lectura de los textos.
- [x] 4.2 Regenerar las vistas previas del usuario con los 24 filtros. Verifica: `~/Downloads/filtros/index.html` y carpetas de los 10 nuevos existen.
