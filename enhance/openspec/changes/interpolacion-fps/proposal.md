## Why

Los videos a 24-30 fps se ven entrecortados en movimientos rápidos. La opción `--fps N` de `enhance` debe poder subir la tasa de cuadros (p. ej. 30 → 60) generando cuadros intermedios con IA, localmente y por GPU Vulkan, sobre cualquier modo (`clean` o `ai`).

## What Changes

- Nueva etapa `interpolate`, que `build_chain` agrega al final de la cadena cuando `--fps` está definido (ver `docs/arquitectura.md`, "Registro de etapas").
- Usa `rife-ncnn-vulkan` con el modelo fijo `rife-v4.6`, procesando por tramos con `frames.process_by_chunks` (de `modo-ia`).
- Admite razones no enteras (25 → 60) porque RIFE v4.x acepta un número arbitrario de cuadros de salida.
- Reglas: si N ≤ fps de origen la etapa se salta con aviso; N se limita a 120; N < 1 es un error claro.
- Manejo de frontera entre tramos (cuadro vecino) para evitar tirones y deriva en el conteo de cuadros.
- Audio y metadatos intactos; duración sin cambios.
- Sección "Más cuadros por segundo" en el README.

## Capabilities

### New Capabilities

- `interpolacion-de-cuadros`: aumento de la tasa de cuadros de un video con `--fps`, reglas de omisión y límite, continuidad entre tramos, preservación de audio/duración y avance a medio archivo.

### Modified Capabilities

Ninguna.

## Impact

- Código: solo `enhancer/stages/interpolate.py`, sus tests y la sección del README. No toca `frames.py`, `encode.py`, `tools.py` ni `options.py` (contratos de otros changes).
- Dependencias de runtime: binario `rife-ncnn-vulkan` y `vendor/models/rife/rife-v4.6` (los instala `instalacion-y-diagnostico`).
- Depende de: `modo-ia` (`frames.py`) y `nucleo-cli`. Puede correr en paralelo con otros changes de la ola 3 (no hay ninguno hoy).

## Fuera de alcance

Cámara lenta, detección de cortes de escena, otros modelos RIFE, reducción de fps, imágenes (pasan sin cambio por esta etapa).
