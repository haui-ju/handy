# Proposal

## Why

Mientras procesa, la pantalla solo dice "escalando con IA 2 %". En un video de 30 minutos el usuario no sabe en qué tramo va, qué cuadro está mejorando, a qué velocidad avanza ni qué paso viene. Tampoco queda un registro para analizar después dónde se va el tiempo y qué ajustar para que sea más rápido o tenga mejor calidad.

## What Changes

- El avance que reportan las etapas pasa de `(texto, fracción)` a un evento estructurado: paso, tramo actual y total, unidades hechas y totales (cuadros o segundos de video) y velocidad. **BREAKING** para el contrato interno `Report`; se actualizan todas las etapas y `frames.py`.
- La pantalla muestra, para el archivo en proceso, un panel detallado con:
  - resolución antes y después, y el modelo o preset con su dispositivo (GPU o CPU);
  - el tramo actual con su rango de tiempo;
  - la lista de pasos del tramo, con los terminados marcados y el actual con cuadro X de Y, velocidad y tiempo restante del paso;
  - el avance global en tramos y cuadros.
- Nueva opción `--log`. Escribe junto a cada resultado un archivo `<nombre>.log`, legible por una persona, con:
  - entorno: versiones de enhance, Python, ffmpeg y binarios, y la GPU;
  - las opciones usadas y los datos del original;
  - la línea de tiempo de cada paso y tramo, con su duración y velocidad;
  - cada comando externo con su duración y código de salida;
  - el pico de disco de trabajo;
  - un resumen final: reparto del tiempo por paso, tiempo estimado contra real, y tamaño y bitrate antes y después.
- Las corridas reanudadas agregan una sección nueva al mismo log en vez de sobrescribirlo.

Fuera de alcance: métricas de calidad costosas (SSIM o VMAF sobre el video completo), uso de GPU en porcentaje (no hay una forma estable en la iGPU Intel sin herramientas extra), sugerencias automáticas de optimización y un modo de salida JSON.

Depende de todos los changes archivados de la v1. No corre en paralelo con otros changes, porque toca el contrato `Report` que usan todas las etapas.

## Capabilities

### New Capabilities

- `registro-detallado`: archivo `.log` opcional por resultado, con tiempos, comandos, entorno y resumen para analizar velocidad y calidad.

### Modified Capabilities

- `progreso-en-pantalla`: el archivo en proceso muestra tramo, pasos, cuadro actual, velocidad y tiempo restante del paso.
- `linea-de-comandos`: nueva opción `--log`.

## Impact

- Código: `enhancer/stages/base.py` (evento `Progress`, `Report` y la ejecución con traza en `StageContext`), `runner.py`, `ui.py`, `options.py`, `cli.py`, `frames.py`, `stages/clean.py`, `stages/upscale.py`, `stages/interpolate.py`, un módulo nuevo `enhancer/runlog.py`, tests y README.
- `Options` gana `log: bool`, que no entra en el fingerprint.
