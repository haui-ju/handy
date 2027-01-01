# Tasks

## 1. Fotos

- [x] 1.1 Estimar la calidad del JPEG por sus tablas de cuantización y calibrar FBCNN (calidad o peso) y el umbral. Verifica: tests con JPEG sintéticos de calidades 95, 80, 60 y 40.
- [x] 1.2 Transferencia de detalle (alta frecuencia del original, escalada, mezclada con un peso calibrado y sin devolver bloques). Verifica: tests (una imagen con textura conserva más energía de alta frecuencia; una imagen con bloques no los recupera).
- [x] 1.3 Calibrar con `cat.jpg` y `junta.jpg` (lado a lado con zoom, revisado con Read). Verifica: resultados en `/home/fer/Downloads/enhance-resultados/calidad-natural/fotos/` y una hoja de comparación antes y después.

## 2. Video

- [x] 2.1 Modo `calidad`: sin reducción de ruido previa por defecto, estabilización de la salida más suave, mezcla de IA alrededor del 60 % y transferencia de detalle. Verifica: tests del grafo.
- [x] 2.2 Calibrar con `3.mp4`, `ejemplo-video-3.mp4` y `black.mp4` (cuadros lado a lado con zoom y parpadeo medido), con corridas vigiladas y con límite de tiempo. Verifica: resultados en `/home/fer/Downloads/enhance-resultados/calidad-natural/videos/` y una hoja de comparación.

## 3. Integración

- [x] 3.1 README y suites de `image`, `video` y `shared` en verde. Verifica: `pytest` y `ruff`.
