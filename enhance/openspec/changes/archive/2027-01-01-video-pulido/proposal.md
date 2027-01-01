# Proposal

## Why

En videos comprimidos queda "hervor" de compresión y, con `--model calidad`, el parpadeo en zonas quietas duplica el del original (1,70 frente a 0,86 sobre 255 en `ejemplo-video.mp4`).

## What Changes

- Reducción de ruido temporal ligera antes de la IA (que use varios cuadros seguidos, por ejemplo `hqdn3d` con componente temporal o `atadenoise`), calibrada para no borrar detalle.
- Estabilización temporal de la salida de la IA en zonas quietas (por ejemplo mezcla temporal ponderada por movimiento) para bajar el parpadeo sin dejar estelas.
- Ambos ajustables y medidos con la métrica de parpadeo y con `--debug`.

Fuera de alcance: cambiar el modelo de IA.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `motor-rapido`: reducción de ruido temporal antes de la IA y menos parpadeo en la salida.

## Impact

- `video/enhancer/stream.py`, el motor OpenVINO (tiles), `shared` (`hang.py`) y el grafo del primer ffmpeg, tests y README.
