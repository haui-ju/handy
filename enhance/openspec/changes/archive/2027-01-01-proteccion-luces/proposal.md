# Proposal

## Why

Algunos filtros incluidos suben tanto la luz, el contraste o el color que partes de la imagen quedan blanco puro o negro puro. Se pierde detalle y la foto o el video deja de verse natural. Un filtro nunca debería empeorar la imagen que recibe.

## What Changes

- **Protección de luces y sombras** siempre activa en los filtros, para fotos y videos:
  - una curva suave de "hombro" en las luces y de "pie" en las sombras, aplicada dentro del LUT horneado (sin costo de tiempo), que acerca los extremos sin cortarlos de golpe;
  - una medición del recorte: qué porcentaje de píxeles queda cerca de blanco puro y de negro puro con el filtro, comparado con el original. Si el filtro recorta más de lo permitido, se reducen automáticamente sus ajustes de exposición, blancos, negros y contraste hasta respetar el límite.
- Los **24 filtros incluidos** se revisan y reajustan para que, sobre los videos y fotos de ejemplo, no recorten notablemente más que el original.
- Las vistas previas y la recomendación avisan si un filtro recorta mucho en esa imagen, y `--debug` lo registra en la sección `[filtro]`.
- Se puede desactivar con `--sin-proteccion` para quien quiera el look extremo a propósito.

Fuera de alcance: recuperar detalle en zonas que ya venían quemadas en el original (solo se suaviza la transición) y el modo de poca luz.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `filtros`: protección de luces y sombras, y límite de recorte.

## Impact

- `shared/grading` (grafo puntual y LUT, medición de recorte), `filtros/*.yaml` (reajustes), vistas previas y recomendación, `--debug`, tests. Depende de `paquete-compartido` (el código de filtros pasa a `shared/`).
