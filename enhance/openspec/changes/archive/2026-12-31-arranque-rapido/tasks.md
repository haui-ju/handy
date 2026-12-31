# Tasks

## 1. Arranque rápido

- [x] 1.1 Vistas previas en paralelo (pool de procesos según los núcleos, sin saturar la máquina) y a menor resolución. Verifica: tests de `preview` y tiempo con `end.mp4` antes y después.
- [x] 1.2 Lanzar en segundo plano el análisis de estabilización (y, si es posible, la carga del modelo) mientras el usuario elige; el runner reutiliza el resultado. Verifica: test con elección simulada y un log donde "analizar" ya no bloquea.
- [x] 1.3 Medir con `end.mp4` el tiempo hasta que arranca la IA, antes y después, a baja prioridad. Verifica: tiempos en el informe. — pendiente: prueba integrada
