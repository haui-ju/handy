## 1. Implementación
- [x] 1.1 `options.py`/`cli.py`/`runlog.py`: `ia_input` y `--ia-entrada`. Verifica: `tests/test_options.py`.
- [x] 1.2 `stream.py`: geometría con porcentaje y `cas`. Verifica: `tests/test_stream.py`.
- [x] 1.3 `stages/upscale.py`: estimación según la entrada. Verifica: pytest.
- [x] 1.4 README y `docs/arquitectura.md`.

## 2. Verificación
- [x] 2.1 TEST.mp4 con los valores por defecto, `sobrio` y `normal`: tiempos en `lab/r3-calidad/`.
- [x] 2.2 `uv run pytest -q` y `uv run ruff check enhancer tests enhance.py`.
