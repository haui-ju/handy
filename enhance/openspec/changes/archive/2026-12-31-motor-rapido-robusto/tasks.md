## 1. Reproducción
- [x] 1.1 Reproducir `sobrio` en TEST.mp4 y capturar dmesg (`GPU HANG`, `Fence expiration`). Verifica: `lab/r4-robusto/NOTAS.md`.

## 2. Implementación
- [x] 2.1 `mapping.py`/`graph.py`: `research` opcional para el `nlmeans` de CPU. Verifica: `tests/test_grading_mapping.py`.
- [x] 2.2 `stream.graph_for`: grafo sin Vulkan, `r=5`. Verifica: `tests/test_stream.py`.
- [x] 2.3 `ai_openvino.py`: `recover()` con generación y tope en `_collect`. Verifica: `tests/test_ai_openvino.py`.
- [x] 2.4 `stream.py`: reintento de tramo con recuperación del motor. Verifica: `tests/test_stream.py`.
- [x] 2.5 `stream.py`: vigilante adaptativo (`stall_limit`). Verifica: `tests/test_stream.py`.
- [x] 2.6 `docs/arquitectura.md` y descripción de `calidad` en `schema.py`.

## 3. Verificación
- [x] 3.1 `sobrio` completo en TEST.mp4 ≤ 300 s, sin fallos.
- [x] 3.2 Los 24 filtros (corte de 5 s) en el motor rápido sin abortos; tiempos en `lab/r4-robusto/NOTAS.md`.
- [x] 3.3 `uv run pytest -q` y `uv run ruff check enhancer tests enhance.py`.
