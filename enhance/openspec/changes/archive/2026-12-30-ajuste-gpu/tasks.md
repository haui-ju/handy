## 1. Calibración

- [x] 1.1 `enhancer/calibration.py`: ruta (env/XDG), carga tolerante, guardado atómico, `tool_config`, `record`/`cost` con cubetas y media móvil, `plan_note`. Verifica: `tests/test_calibration.py` (sin GPU).
- [x] 1.2 `conftest.py` aísla el archivo de calibración en cada test. Verifica: la suite no lee el archivo real.

## 2. Etapas

- [x] 2.1 `upscale.py`: comando con hilos/tile calibrados, `weight()` calibrado, `is_calibrated`, registro de velocidad al terminar. Verifica: tests de `realesrgan_cmd`, `weight` y registro.
- [x] 2.2 `interpolate.py`: ídem con hilos y costo. Verifica: tests de `rife_cmd` y `weight`.

## 3. Benchmark

- [x] 3.1 `enhancer/benchmark.py`: cuadros reales o sintéticos, fases tile/hilos, `--completo`, elección con umbral de 3 %, tabla. Verifica: tests de la elección y de la generación de configuraciones; corrida real.
- [x] 3.2 Subcomando `benchmark` en `cli.py`. Verifica: test de CLI (video inexistente, uso).

## 4. Integración

- [x] 4.1 Nota de calibración en el dry-run (gancho mínimo en `runner.py`). Verifica: test del dry-run con y sin calibración.
- [x] 4.2 Fila de calibración en `doctor.py`. Verifica: `tests/test_doctor.py`.
- [x] 4.3 README "Ajuste de la GPU" y `docs/arquitectura.md` (módulos nuevos). Verifica: lectura.

## 5. Verificación real

- [x] 5.1 Correr el benchmark con `/home/fer/Downloads/video_2026-12-29_21-19-00.mp4` y registrar tabla y configuración elegida.
- [x] 5.2 Una corrida ai de 5 s usa la nueva configuración (visible en `--log`) y es más rápida que con los valores por defecto.
- [x] 5.3 `uv run pytest -q`, `uv run ruff check .` y `openspec validate ajuste-gpu --strict`.
