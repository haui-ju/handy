## Fase 1: módulo independiente

- [x] 1.1 `enhancer/stabilize.py`: fuerzas (`suave`, `normal`, `fuerte`, `tripode`) y alias `--stabilize`, con `resolve()` y error en español. Verificación: `pytest tests/test_stabilize.py`.
- [x] 1.2 Análisis único: `detect_command`/`analyze` con `fileformat=ascii`, numeración por `fps`, caché y renombrado atómico `.part`. Verificación: pytest con un runner falso y con ffmpeg real.
- [x] 1.3 Alineación por tramo: `plan_chunk`, `slice_trf`, `chunk_filter` con margen, zoom fijo y `trim`. Verificación: pytest de los bordes (primer y último tramo, renumerado) y experimento real.
- [x] 1.4 Zoom y estadísticas: `probe_zoom` (analiza `Final zoom`, con caché) y `motion_stats`. Verificación: pytest del parseo y de un video sintético tembloroso vs quieto.
- [x] 1.5 Experimento de continuidad con video sintético de 25 s y con el video real, por fuerza. Verificación: números en `design.md` (D2).

## Fase 2: integración

- [x] 2.1 `cli.py`/`options.py`: `--estabilizar [suave|normal|fuerte|tripode]`, alias `--stabilize`, validación y avisos de opción ignorada; `Options.stabilize` pasa a ser `str | None` con migración. Verificación: pytest del CLI.
- [x] 2.2 `stages/clean.py`: usar `stabilize.analyze` y `transform_filter` con la fuerza; costo y etiquetas sin cambio. Verificación: pytest de `clean` y de `limpieza-de-video`.
- [x] 2.3 `frames.py`: `extract` acepta el estabilizador, decodifica con margen y aplica `chunk_filter` antes de `pre`. Verificación: pytest con video sintético, continuidad en los bordes.
- [x] 2.4 `stages/upscale.py` y `stages/interpolate.py`: analizar una vez antes de los tramos (etiqueta "analizando movimiento") y comprobar libvidstab con el mensaje del doctor. Verificación: pytest y una corrida real corta.
- [x] 2.5 `runlog.py`/`ui.py`: registrar y mostrar movimiento corregido y zoom aplicado en el registro y el resumen. Verificación: pytest del registro.
- [x] 2.6 Documentar en README y `docs/arquitectura.md`; `openspec validate estabilizacion --strict`. Verificación: lectura y validación.
