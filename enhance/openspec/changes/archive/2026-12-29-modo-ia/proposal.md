# Proposal

## Why

El modo `--mode ai` es la razón de ser de `enhance`: reconstruir detalle real en videos y fotos viejos o de baja resolución, en la GPU Intel local por Vulkan y sin servicios en la nube. Sin este change el modo existe solo como opción de CLI sin etapa que lo ejecute. Además, el procesamiento por tramos (`frames.py`) es la base que `interpolacion-fps` reutiliza.

## What Changes

- Nueva etapa `upscale` que escala videos e imágenes con `realesrgan-ncnn-vulkan` (binario y modelos de `vendor/`).
- Mapeo de modelos: `fast` → `realesr-animevideov3` (nativo ×2/×3/×4); `quality` → `realesrgan-x4plus` (solo ×4 nativo; para ×2/×3 se escala ×4 y se reduce con ffmpeg lanczos, con costo de tiempo explícito).
- Guarda de resolución: máximo 3840 px de lado largo (se reduce el factor con aviso) y se salta el archivo si el original ya pasa de 1920 px.
- Nuevo `frames.py`: procesamiento de video por tramos (10 s por defecto) con extracción de cuadros PNG, ensamblado, concatenación final con el audio original y reanudación por tramo.
- Progreso por cuadros terminados, etiquetas en español y `weight()` calibrable en esta máquina.
- Sección "Modo ai" en el README, con tiempos medidos y parámetros ajustables (`-j`, tile).
- Imágenes: salida PNG sin pérdida con la orientación EXIF aplicada.

## Capabilities

### New Capabilities
- `escalado-con-ia`: comportamiento observable del modo `ai`: modelos, factores, guarda de resolución, imágenes y video, progreso y errores.
- `procesamiento-por-tramos`: procesamiento de video en tramos acotados en disco, con reanudación a medio archivo y ensamblado final con audio; contrato reutilizable por otras etapas.

### Modified Capabilities

(ninguna)

## Impact

- Código nuevo: `enhancer/frames.py`, `enhancer/stages/upscale.py`, sus tests y la sección "Modo ai" del README.
- Usa contratos de `docs/arquitectura.md` (Stage, StageContext, `tools`, `encode`, `MediaInfo`) sin cambiarlos.
- Dependencias externas: `realesrgan-ncnn-vulkan` v0.2.5.0 (lo instala `instalacion-y-diagnostico`), ffmpeg/ffprobe.
- Disco: pico de varios GB de PNG por tramo en el workdir.
- Depende de: `nucleo-cli` e `instalacion-y-diagnostico`. Corre en paralelo con `modo-limpieza`. `interpolacion-fps` depende de este change.

## Fuera de alcance

- Restauración de rostros (GFPGAN), Real-CUGAN, RIFE (change `interpolacion-fps`).
- CUDA/PyTorch, multi-GPU, encode por hardware.
- Salida JPEG para imágenes.
