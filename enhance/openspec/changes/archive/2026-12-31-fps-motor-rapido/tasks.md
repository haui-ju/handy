# Tasks

## 1. Interpolación antes de la IA

- [x] 1.1 Comparar RIFE y `minterpolate` sobre 5 s de `end.mp4` a la resolución original: velocidad y calidad, revisando a ojo cuadros intermedios en movimientos rápidos. Verifica: tabla en el informe.
- [x] 1.2 Integrar la interpolación por tramo antes de la IA en `stream.py`, cuidando los cortes entre tramos (sin tirones), y quitar el desvío al camino clásico en `runner.py`. Verifica: tests con IA falsa (cuadros dobles, duración conservada).
- [x] 1.3 Estimación en `--dry-run` y nota en la ayuda. Verifica: test del plan.
- [x] 1.4 Medir `end.mp4` con y sin `--fps 60` a baja prioridad. Verifica: tiempos en el informe. (pendiente: prueba integrada)
