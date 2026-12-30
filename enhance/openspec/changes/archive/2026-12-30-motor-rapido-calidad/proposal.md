## Why
El motor rápido tardaba ~2 min en TEST.mp4 (meta ≤ 5 min), así que sobran ~3 min para gastar en calidad: el detalle ganado era modesto y las caras lejanas salían blandas.

## What Changes
- `--ia-entrada 50-100` (por defecto 60): porcentaje de la resolución de entrada que ve la IA (antes fijo en 50).
- Realce final suave `cas=0.35` tras la mezcla (sin costo medible, sin halos).
- La estimación de tiempo escala con la entrada de la IA.
- Perillas internas para experimentos (variables de entorno `ENHANCE_SCALER`, `ENHANCE_SHARPEN`, `ENHANCE_CALIBRATION_FRAMES`, `ENHANCE_PRECISION`).

Fuera de alcance: otros modelos, 60 fps, FP16 por defecto. Depende de `motor-rapido` (archivado); no corre en paralelo con otros changes que toquen `stream.py`.
