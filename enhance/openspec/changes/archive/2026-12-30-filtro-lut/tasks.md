# Tasks

## 1. Núcleo

- [x] 1.1 `graph.py`: separar `point_block` (fixes/look puntual) de lo espacial y aceptar `baked` en `build_graph/build_pre/build_post/build_share`. Verifica: `tests/test_grading_graph.py`.
- [x] 1.2 `lut.py`: `bake`, `prepare`, clave de caché, caída a la cadena viva. Verifica: `tests/test_grading_lut.py`.

## 2. Integración

- [x] 2.1 Usar el LUT en `frames.share_graphs`, `clean._full_chain` y `filter._apply_video` (video). Verifica: pytest de las etapas.
- [x] 2.2 README: una línea sobre el LUT horneado.

## 3. Verificación

- [x] 3.1 Elegir nivel del LUT midiendo PSNR y tiempo. Verifica: tabla en el informe.
- [x] 3.2 PSNR de todos los filtros incluidos (vivo vs horneado en 3 cuadros de TEST.mp4). Verifica: >= 40 dB.
- [x] 3.3 Tiempos antes/después con `--preset light --filtro invierno --log`.
- [x] 3.4 `uv run pytest -q`, `uv run ruff check enhancer tests enhance.py` y `openspec validate filtro-lut --strict`.
