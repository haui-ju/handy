# Proposal

## Why

Con `--mode ai --fps 60`, el motor rápido escala y después RIFE interpola por el camino clásico, sobre los cuadros ya escalados (1184x2560): `--dry-run` estima unos 59 min para TEST.mp4. Interpolar a la resolución original antes de la IA es unas 3,3 veces más barato (medido en `lab/a4-pipeline`), aunque igual suma varios minutos porque RIFE genera unos 3,5 cuadros/s en esta GPU. El usuario prioriza la velocidad: los 60 fps son opcionales y nunca por defecto.

## What Changes

- Con `--fps N` y el motor rápido, la interpolación se hace en cada tramo a la resolución original, antes de la IA, y la IA procesa los cuadros ya interpolados.
- Se comparan RIFE y `minterpolate` en velocidad y calidad (movimientos rápidos de brazos, manos y caras) y se usa el mejor equilibrio.
- `--dry-run` y la ayuda muestran cuánto tiempo extra suma `--fps`.

Fuera de alcance: hacerlo predeterminado y la detección de cortes de escena.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `motor-rapido`: admite `--fps` interpolando antes de la IA.

## Impact

- `enhancer/stream.py`, `runner.py` (estimación y que no se use el camino clásico) y los tests. Costo estimado: 60–120 min de agente; es el más lento de probar.
- Depende de `tramos-adaptativos`, que también toca `stream.py`.
