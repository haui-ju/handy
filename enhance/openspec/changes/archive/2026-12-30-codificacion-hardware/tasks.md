# Tasks

## 1. Núcleo

- [x] 1.1 `Options.encoder` (`auto|hw|cpu`) con validación y huella con el codificador efectivo. Verifica: `tests/test_options.py`.
- [x] 1.2 `encode.py`: `backend`, `effective`, `device_args`, `video_filter`, `video_args` para ambos codificadores, correspondencia crf→qp, disponibilidad en caché con ejecutor inyectable. Verifica: `tests/test_encode.py`.
- [x] 1.3 `StageContext.run_encode` con respaldo a CPU y nota. Verifica: `tests/test_stage_context.py` con ejecutor falso.

## 2. Integración

- [x] 2.1 Usar el codificador en `frames.assemble`, `clean._clean_pass` y `filter._apply_video`. Verifica: pytest de las etapas.
- [x] 2.2 `--codificador` en `cli.py` (error de uso con `hw` sin hardware), fila en `doctor`, línea en cabecera del log y codificador en el resumen. Verifica: `tests/test_cli.py`, `tests/test_doctor.py`, `tests/test_runlog.py`.
- [x] 2.3 README: fila de parámetros y una línea en "Calidad y codificación".

## 3. Verificación

- [x] 3.1 Test real de encode por hardware (se salta sin `/dev/dri/renderD128` o sin `hevc_vaapi`).
- [x] 3.2 Corrida real sobre `TEST.mp4` con `--codificador cpu` y con `auto`: tiempos, VMAF/SSIM y tamaños. `uv run pytest -q` y `uv run ruff check .` sin fallos.
