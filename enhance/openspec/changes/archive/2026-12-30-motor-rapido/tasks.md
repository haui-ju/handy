## 1. Núcleo

- [x] 1.1 `options.py`: modelo `rapido` (por defecto), `ia_mix` y huella. Verifica: `tests/test_options.py`.
- [x] 1.2 `cli.py`: `--ia-mezcla`, ayuda de `--model`. Verifica: `tests/test_cli.py`.
- [x] 1.3 `tools.py`: `spawn` y `terminate` de grupos de procesos. Verifica: `tests/test_tools.py`.
- [x] 1.4 `ai_openvino.py`: lector de `.pth` sin torch, grafo, INT8, motor asíncrono, disponibilidad. Verifica: `tests/test_ai_openvino.py`.
- [x] 1.5 `stream.py`: tubería robusta, tramos, reanudación, cancelación, vigilante, concat. Verifica: `tests/test_stream.py` (IA falsa).

## 2. Integración

- [x] 2.1 `stages/upscale.py`: elegir motor, respaldo a ncnn, peso, calibración. Verifica: `tests/test_upscale_rapido.py`.
- [x] 2.2 `runner.py`/`runlog.py`: modo, pasos y tiempos. Verifica: pytest del runner.
- [x] 2.3 `doctor.py`, `install.sh`, `pyproject.toml`: fila "Motor rápido (OpenVINO)", descarga del `.pth`, grupo `openvino`. Verifica: `tests/test_doctor.py`, `tests/test_install_sh.py`.
- [x] 2.4 README y `docs/arquitectura.md`: filas de opciones y párrafo "Motor rápido".

## 3. Verificación

- [x] 3.1 TEST.mp4 con `--mode ai --filtro invierno --estabilizar suave --log` en ≤ 300 s; ffprobe 1184x2560, 1684 cuadros, audio, hevc 10 bits.
- [x] 3.2 Comparación visual contra `lab/work/b/out/c3_inv_suave.mp4`; corrida sin filtro ni estabilización.
- [x] 3.3 `uv run pytest -q`, `uv run ruff check enhancer tests enhance.py`, `openspec validate motor-rapido --strict`.
