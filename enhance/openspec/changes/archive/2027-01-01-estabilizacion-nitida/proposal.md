## Why
En el motor de streaming, la estabilización remuestrea con `interpol=bilinear` en todos los modos (se midió en `rapido`, donde la IA ve el 60 % de la entrada y no se nota). En `calidad` la IA ve el 100 %, y bilinear suaviza antes de la IA. Medido en 4 s de `3.mp4`: densidad de bordes 2.660 (bilinear) contra 2.779 (bicubic), y 2.790 sin estabilizar. Bicubic cuesta ~1.4 s de CPU más por cada 4 s de video, un ~3 % del tiempo total de `calidad`.

## What Changes
- En el modo `calidad`, la estabilización por segmento usa `interpol=bicubic`; `rapido` sigue con `bilinear`.
- La ruta clásica (`interpolation.py`) no cambia.

## Impact
- `video/enhancer/stream.py` (selección de interpolación según modelo o receta) y sus tests.
