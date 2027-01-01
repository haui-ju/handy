# Tasks

## 1. Protección

- [x] 1.1 Curva de hombro y pie al final del bloque puntual (dentro del LUT horneado) y medición de recorte (casi blanco, casi negro) con numpy sobre los cuadros ya medidos. Verifica: tests con cuadros sintéticos (un filtro que quema queda dentro del límite; un filtro neutro no cambia).
- [x] 1.2 Reducción automática de exposición, blancos, negros y contraste cuando se supera el límite, y opción `--sin-proteccion`. Verifica: tests de la reducción y de la opción.
- [x] 1.3 Revisar y reajustar los 24 filtros incluidos con los ejemplos reales (solo cuadros y vistas previas, a baja prioridad): ninguno recorta notablemente más que el original. Verifica: tabla de recorte por filtro antes y después, y una hoja de comparación revisada a ojo.
- [x] 1.4 Aviso en vistas previas y recomendación, y sección `[filtro]` de `--debug`. Verifica: tests.
