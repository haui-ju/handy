# Proposal

## Why

En la corrida de `end.mp4` (15,7 s), antes de que empiece la IA pasan unos 32 s: 24 s generando las vistas previas de los 24 filtros, uno detrás de otro, y 8 s analizando el movimiento para la estabilización. En un clip corto eso es cerca del 15–20 % del total.

## What Changes

- Las vistas previas se renderizan **en paralelo** (varios ffmpeg a la vez, según los núcleos) y a una resolución algo menor, suficiente para elegir.
- El análisis de movimiento de la estabilización y la carga del modelo de IA corren **mientras el usuario elige** el filtro en las vistas previas, o en paralelo con la medición de color.

Fuera de alcance: cambiar la calidad de las vistas previas de forma visible o el algoritmo de estabilización.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `motor-rapido`: el análisis de estabilización y la carga del modelo se adelantan y corren en paralelo.

## Impact

- `enhancer/preview.py`, `cli.py` y `runner.py` (trabajo previo en segundo plano), `stabilize.py` (usarlo desde un hilo) y los tests.
