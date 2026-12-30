# Proposal

## Why

Los videos grabados a pulso tiemblan. Hoy `--stabilize` solo existe en el modo `clean`, con una única fuerza fija (dos pasadas de vidstab), y no se puede usar con el modo `ai` ni con `fps`. Estabilizar antes de la IA además mejora el resultado: el escalador y el interpolador trabajan sobre cuadros alineados, sin movimiento que se confunda con detalle.

## What Changes

- Nueva opción `--estabilizar [suave|normal|fuerte|tripode]` disponible en TODOS los modos (`clean`, `ai`, `fps`); sin valor equivale a `normal`. `--stabilize` se mantiene como alias de `--estabilizar normal`.
  - `suave`: quita el temblor de mano y deja pasar los paneos naturales (suavizado corto).
  - `normal`: el comportamiento actual.
  - `fuerte`: cámara muy suave, como sobre un estabilizador (suavizado largo).
  - `tripode`: la cámara queda fija respecto a un cuadro de referencia (modo trípode de vidstab).
- En `ai` y `fps` el movimiento se analiza UNA vez sobre el video original completo, el archivo `.trf` (formato ASCII) se guarda en la carpeta de trabajo del journal (la repetición del comando lo reutiliza) y la corrección se aplica al extraer cada tramo, antes de la IA. Para que no haya saltos en los bordes de los tramos, cada tramo se decodifica con cuadros de margen, recibe solo su porción renumerada del `.trf` y usa el mismo zoom calculado una vez para todo el video.
- Zoom automático mínimo para que no queden bordes negros (`optzoom`), calculado una vez para todo el video; el porcentaje aplicado queda disponible para mostrarlo.
- Estadística de la corrección (píxeles de movimiento corregidos, promedio y máximo, y zoom aplicado) para el registro y el resumen.
- En `clean` se mantiene el comportamiento de una pasada de análisis y una de limpieza, ahora con las cuatro fuerzas.

Fases: la Fase 1 crea el módulo independiente `enhancer/stabilize.py` con pruebas y el experimento de continuidad en los bordes; la Fase 2 integra en CLI, opciones, etapas, `frames.py`, registro y resumen.

Fuera de alcance: estabilización de fotos, estabilización de rotación o perspectiva más allá de lo que hace vidstab, modo de zoom dinámico, estabilización por GPU, cambiar la detección (`shakiness`, `accuracy`) desde la línea de comandos, y el editor de filtros.

## Capabilities

### New Capabilities

- `estabilizacion-de-video`: fuerzas, análisis único con caché, aplicación por tramos sin saltos, zoom mínimo y estadísticas.

### Modified Capabilities

- `limpieza-de-video`: la estabilización del modo `clean` usa la fuerza elegida y el análisis cacheado de la nueva capacidad.
- `linea-de-comandos`: opción `--estabilizar` y alias `--stabilize` (Fase 2).

## Impact

- Fase 1: módulo nuevo `enhancer/stabilize.py` y `tests/test_stabilize.py`; no toca ningún módulo existente.
- Fase 2: `cli.py`, `options.py`, `frames.py`, `stages/{clean,upscale,interpolate}.py`, `runlog.py`, `ui.py`, `doctor.py` (ya revisa libvidstab) y documentación.
- Depende de `procesamiento-por-tramos` (`frames.extract`, `frame_span`) y de `reanudacion-de-avance`. Puede correr en paralelo con cambios del editor; en la Fase 2 debe coordinarse con los cambios que editen `frames.py`, `runner.py` y `ui.py`.
