# Proposal

## Why

El motor rápido trabaja en tramos de 15 s, dos a la vez. En un video corto casi todo cae en un solo tramo y no hay paralelismo. Con `end.mp4` (15,7 s, 466 cuadros), el tramo 1 tuvo 446 cuadros y la IA fue a 3,6 cuadros/s, frente a unos 16 cuadros/s con TEST.mp4 (56 s), que se repartía en 4 tramos.

## What Changes

- La duración del tramo se elige según la duración del video: al menos unos 4 tramos, de 3 a 15 s cada uno, para que siempre haya dos trabajando en paralelo.
- La reanudación tras Ctrl+C sigue funcionando: los tramos terminados se reutilizan si el plan de tramos no cambió.

Fuera de alcance: cambiar el número de tramos en paralelo, la IA, el filtro o la estabilización.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `motor-rapido`: la longitud de los tramos se adapta a la duración del video.

## Impact

- `enhancer/stream.py` (plan de tramos) y sus tests. Costo estimado: 20–35 min de agente.
