# Tasks

## 1. frames.py: tramos y cuadros

- [ ] 1.1 Crear `enhancer/frames.py` con `Chunk`, la constante `CHUNK_SECONDS = 10.0` y `plan_chunks`. Verifica: `pytest tests/test_frames_plan.py` (30 s → 3, 25 s → último de 5 s, 4 s → 1 tramo, sin huecos ni solapes).
- [ ] 1.2 Implementar `extract` (PNG numerados a fps constante, rotación aplicada, sin audio, vía `tools.run`). Verifica: extraer un tramo de un video sintético y comprobar que devuelve el número de PNG esperado (±1).
- [ ] 1.3 Implementar `assemble` (fragmento sin audio con `encode.video_args`, escritura atómica `.part`, sin marca de rotación). Verifica: `ffprobe` del fragmento da el fps y cuadros esperados.
- [ ] 1.4 Implementar `concat` (demuxer concat `-c copy` + audio/metadatos con `encode.audio_args`/`mux_args`). Verifica: el resultado de 3 fragmentos tiene la duración total y el audio original.

## 2. frames.py: process_by_chunks y reanudación

- [ ] 2.1 Implementar `process_by_chunks` con la estructura de workdir de design (decisión 9): extrae, transforma, ensambla, borra PNG, escribe `.done`. Verifica: tras cada tramo no quedan carpetas `in/out`.
- [ ] 2.2 Saltar tramos con `.done` y limpiar un tramo a medias antes de reiniciarlo; revisar `ctx.cancel` entre pasos. Verifica: test de reanudación con transformación falsa (ver 4.3).
- [ ] 2.3 Reportar etapas en español ("extrayendo cuadros", "armando video") y fracción por tramo mediante `ctx.report`. Verifica: test captura los reportes y ve avance monótono.

## 3. upscale.py: etapa de IA

- [ ] 3.1 Crear tabla `ModelSpec` (fast/quality, escalas nativas, factor de costo) y la función pura `effective_scale` con el límite de 3840 px y el salto > 1920 px, considerando rotación. Verifica: `pytest tests/test_upscale_guard.py`.
- [ ] 3.2 Implementar `skip_reason(info, options)`, `output_suffix` y `weight`. Verifica: tests unitarios (más cuadros → más costo, quality > fast, imágenes aceptadas, > 1920 px rechazado con motivo).
- [ ] 3.3 Implementar la transformación de Real-ESRGAN: comando con `tools.find`/`models_dir`, constantes `GPU_ID`, `THREADS`, `TILE`, y el hilo de progreso que cuenta PNG de salida. Verifica: test unitario del armado del comando y del cálculo de fracción con directorio simulado.
- [ ] 3.4 Implementar `run` para video: guarda, aviso de factor reducido, `process_by_chunks` con la transformación, reducción lanczos en `quality` ×2/×3. Verifica: test con transformación falsa que la salida mide la resolución esperada.
- [ ] 3.5 Implementar `run` para imagen: aplicar EXIF a PNG temporal, una llamada a Real-ESRGAN, salida PNG, reducción lanczos si corresponde. Verifica: imagen sintética 80x60 con EXIF rotado produce PNG con dimensiones y orientación correctas (con transformación falsa).
- [ ] 3.6 Traducir `ToolFailed` a mensaje en español con la sugerencia de `doctor`; dejar subir `ToolMissing` y `Cancelled`. Verifica: tests que simulan cada excepción y comprueban el mensaje o la propagación.

## 4. Pruebas

- [ ] 4.1 Fixture sintético (ffmpeg testsrc + sine, 2–3 s) en `tests/` o `conftest` local si `nucleo-cli` aún no lo provee. Verifica: el fixture se genera en una corrida de pytest.
- [ ] 4.2 Test de ida y vuelta extract/assemble/concat: duración y cuadros ±1 y audio presente. Verifica: `pytest tests/test_frames_roundtrip.py`.
- [ ] 4.3 Test de reanudación con transformación falsa (copia/escala PNG con ffmpeg) y cancelación simulada en el tramo 2: el tramo 1 no se rehace, el 2 sí, resultado equivalente. Verifica: `pytest tests/test_frames_resume.py`.
- [ ] 4.4 Test de integración real (`skipif` si falta el binario en `vendor/` o el dispositivo Vulkan): clip de 2 s 160x120 → 320x240. Verifica: `pytest tests/test_upscale_integration.py` pasa con GPU o se salta limpiamente.
- [ ] 4.5 Correr `ruff check .` (si está) y `python -m pytest -q` desde `enhance/`. Verifica: sin errores.

## 5. Calibración y documentación

- [ ] 5.1 Cronometrar una muestra de 5 s en esta máquina (iGPU Arrow Lake) con `fast` ×2 y `quality` ×4, y ajustar los factores de `weight()`. Verifica: la estimación de `--dry-run` queda dentro de ±30 % del tiempo medido.
- [ ] 5.2 Agregar la sección "Modo ai" al README: uso, modelos, límite de resolución, pico de disco por tramo, tiempos medidos (esperado 0.5–3 fps), ajuste de `-j`/tile y errores comunes. Verifica: la sección existe y los comandos de ejemplo corren con `--dry-run`.
