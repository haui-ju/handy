# Proposal

## Why

El modo por defecto de `enhance` (`--mode clean`) debe mejorar un video rápido y sin GPU: quitar entrelazado, ruido y suavidad, y opcionalmente temblor de cámara. Es la opción que más se usará y la más barata, y es la base contra la que se compara el modo IA. Ver `docs/arquitectura.md`.

## What Changes

- Nueva etapa `clean` (`enhancer/stages/clean.py`) que mejora un video con filtros de ffmpeg en una sola pasada por CPU.
- Cadena de filtros derivada de `MediaInfo` y `Options`: desentrelazado solo si el origen es entrelazado, reducción de ruido, nitidez y, si se pide, estabilización.
- Tres intensidades (`--preset light|medium|strong`) y estabilización opcional (`--stabilize`, dos pasadas con continuación).
- Conserva resolución, fps, rotación, metadatos y audio; reporta progreso en español y respeta la cancelación.
- Sección "Modo clean" en el README.

Fuera de alcance: corrección de color y niveles automáticos, HDR, escalado, detección automática del preset por archivo, encode por hardware, imágenes.

## Capabilities

### New Capabilities
- `limpieza-de-video`: comportamiento observable del modo `clean`: qué mejora aplica a un video, cómo se controla (preset, estabilización), qué conserva, progreso, cancelación y errores.

### Modified Capabilities
<!-- Ninguna: no existen specs previas. -->

## Impact

- Código: solo `enhancer/stages/clean.py` y sus tests; sección nueva en `README.md`.
- Depende de `nucleo-cli` (Stage, StageContext, `tools`, `encode`, `probe`, fixtures de `tests/conftest.py`). No modifica sus contratos.
- Corre en paralelo con `modo-ia` (sin módulos compartidos).
- Requiere ffmpeg con `libvidstab` solo para `--stabilize`; su verificación en `doctor` pertenece a `instalacion-y-diagnostico`.
