## 1. Cálculo puro de cuadros

- [x] 1.1 Crear `enhancer/stages/interpolate.py` con la clase de la etapa (`name="interpolate"`, `skip_reason` (imagen y N ≤ fps → motivo; video con N > fps → None), `output_suffix` `.mp4`) y constantes (tope 120, modelo `rife-v4.6`). Verificación: `python -c "import enhancer.stages.interpolate"` y test de `skip_reason` con MediaInfo de video, imagen y video ya a 60 fps.
- [x] 1.2 Implementar funciones puras: objetivo efectivo (tope 120, omisión si N ≤ fps, error si N < 1), conteo de salida por tramo con límites acumulados y `target_counts` con/sin lookahead. Verificación: tests parametrizados (30→60, 25→60, 24→48, 10 s ×4 tramos suma exacta ±1).
- [x] 1.3 Implementar `weight()` con cuadros × megapíxeles × factor provisional. Verificación: test de que crece con resolución y duración.
- [x] 1.4 Tests del grupo 1 en `tests/test_interpolate_math.py`. Verificación: `python -m pytest -q tests/test_interpolate_math.py`.

## 2. Transformación por tramo y frontera

- [x] 2.1 Implementar la extracción del cuadro lookahead del tramo siguiente con `tools.run` + ffmpeg (ninguno en el último tramo). Verificación: test con video sintético, el cuadro extraído es el primero del tramo siguiente.
- [x] 2.2 Implementar el `transform` (lookahead + RIFE `-n T` + descarte de cuadros sobrantes) con el ejecutor inyectable para poder sustituirlo por uno falso. Verificación: test con transformación falsa (duplica cuadros con ffmpeg) donde cada tramo produce m cuadros.
- [x] 2.3 Implementar `run()` con `frames.process_by_chunks(..., out_fps=N)`, omisión con copia y aviso, errores en español si falta binario/modelo, y reporte "interpolando cuadros". Verificación: test de omisión (N ≤ fps) y de mensaje de error con ToolMissing simulado.
- [x] 2.4 Tests del grupo 2 en `tests/test_interpolate_stage.py`: con transformación falsa, video de 25 s sintético (3 tramos) con audio, cuadros totales ≈ duración × N (±1 por tramo), duración conservada ±1 cuadro, audio presente. Verificación: `python -m pytest -q tests/test_interpolate_stage.py`, sin GPU.

## 3. Integración real y calibración

- [x] 3.1 Test de integración real marcado con `skipif` (binario de vendor o Vulkan ausentes): 2 s, 30 fps, 160×120 → 60 fps, 120 ± 2 cuadros. Verificación: `python -m pytest -q tests/test_interpolate_rife.py` pasa en esta máquina.
- [x] 3.2 Calibración: medir con RIFE real el espaciado temporal de salida en `-n` (fija la fórmula T de D3) y segundos por cuadro×MP en la iGPU Intel; fijar el factor de `weight()`. Verificación: comentario con la medición en el módulo y test de espaciado uniforme actualizado.
- [x] 3.3 Prueba manual de continuidad: video de ≥ 25 s con movimiento uniforme, revisar que no hay tirones en las fronteras (comparar marcas de tiempo con ffprobe). Verificación: marcas de tiempo con paso 1/N en todo el archivo.

## 4. Documentación

- [x] 4.1 Agregar al README la sección "Más cuadros por segundo": uso de `--fps`, ejemplos (30→60, 25→60), reglas (omisión si N ≤ origen, tope 120, solo video), orden en la cadena, tiempo aproximado medido y limitación de fantasmas en cortes de escena. Verificación: la sección existe y `enhance.py --help` coincide con lo descrito.
- [x] 4.2 Correr `ruff check .` y `python -m pytest -q` completos desde `enhance/`. Verificación: ambos sin errores (los tests de GPU pueden aparecer como skipped).
