# Tasks

## 1. Constructor de filtros

- [x] 1.1 Crear `enhancer/stages/clean.py` con la tabla de presets (valores iniciales de design) y la función pura que arma la cadena de filtros según `MediaInfo`, `Options` y modo de pasada; verificar con `python -c "import enhancer.stages.clean"`.
- [x] 1.2 Tests unitarios en `tests/test_clean_filters.py` para cada preset, entrelazado/progresivo y con/sin estabilización (orden de filtros, `bwdif` solo si entrelazado, ausencia de `vidstab` sin la opción); verificar con `python -m pytest tests/test_clean_filters.py -q`.

## 2. Etapa sin estabilización

- [x] 2.1 Implementar `CleanStage` (`name`, `skip_reason`, `output_suffix`, `weight`) con constantes de factores nombradas; verificar con tests unitarios de `skip_reason` (video → None; imagen → "las fotos solo se mejoran con --mode ai") y orden de `weight` (light < strong < strong+stabilize).
- [x] 2.2 Implementar `run` de una pasada con `encode.video_args/audio_args/mux_args`, `tools.run` y `tools.ffmpeg_progress`, reportando "limpiando"; verificar con una corrida manual sobre un fixture sintético.
- [x] 2.3 Tests de integración (skipif sin ffmpeg) con fixtures de `tests/conftest.py` en `tests/test_clean_stage.py`: salida existe, misma resolución y fps, duración igual, audio conservado, entrelazado sale progresivo, fixture rotado sale una sola vez rotado; verificar con `python -m pytest tests/test_clean_stage.py -q`.
- [x] 2.4 Test de cancelación: activar `ctx.cancel` durante la corrida y comprobar que sube `Cancelled` y no queda salida completa; verificar con pytest.

## 3. Estabilización

- [x] 3.1 Implementar la pasada 1 (`vidstabdetect` a `transforms.trf` vía `.part` y renombre) y la pasada 2 (`vidstabtransform` + limpieza + `unsharp`), con progreso 0–0.4 "analizando movimiento" y 0.4–1 "limpiando"; verificar con una corrida manual con `--stabilize`.
- [x] 3.2 Reanudación: omitir la pasada 1 si existe `transforms.trf`; verificar con test que pre-crea el `.trf` y comprueba que solo corre la pasada 2.
- [x] 3.3 Detección de `vidstab` ausente con error en español que sugiere el doctor, antes de escribir `dst`; verificar con test que simula la salida de `ffmpeg -filters` sin `vidstabdetect`.
- [x] 3.4 Tests de integración de estabilización (skipif sin vidstab): produce salida con la misma resolución y reanuda desde `.trf`; verificar con pytest y comprobar el reporte de progreso con una función `report` falsa.

## 4. Ajuste y documentación

- [x] 4.1 Ajustar los valores de presets y factores de `weight` comparando `light/medium/strong` sobre muestras reales (inspección visual y `ffmpeg ... ssim` contra el original), registrando tiempos medidos; verificar dejando los valores finales en la tabla y los tiempos anotados en el README.
- [x] 4.2 Agregar al `README.md` la sección "Modo clean" (presets, `--stabilize`, tiempos esperados, advertencia sobre `strong` en 4K); verificar que los comandos del README se ejecutan tal cual.
- [x] 4.3 Ejecutar `ruff check .` (si está instalado) y `python -m pytest -q` completos desde `enhance/`; verificar que pasan sin fallos.
