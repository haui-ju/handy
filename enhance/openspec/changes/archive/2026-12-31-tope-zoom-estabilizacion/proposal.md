# Proposal

## Why

Con `end.mp4`, que tiene paneos fuertes (movimiento máximo de 142 px), `--estabilizar normal` aplicó un 19,3 % de zoom para tapar los bordes, y recortó casi una quinta parte del encuadre sin avisar.

## What Changes

- Tope de zoom: si la intensidad elegida necesita más del 8 % de zoom, se baja automáticamente a una intensidad más suave (trípode → fuerte → normal → suave) hasta respetar el tope, y se avisa en la terminal y en el log.
- Nueva opción `--estabilizar-zoom-max <0–30>` (8 por defecto; 30 equivale a no limitar).
- Si ni `suave` respeta el tope, se usa `suave` y se avisa del zoom real.

Fuera de alcance: rellenar los bordes en lugar de hacer zoom.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `estabilizacion-de-video`: tope de zoom con bajada automática de intensidad.

## Impact

- `enhancer/stabilize.py`, `options.py`, `cli.py`, el log y el resumen, y los tests. Costo estimado: 25–40 min de agente.
