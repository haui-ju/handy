# Tasks

## 1. Plan de tramos

- [x] 1.1 Calcular la duración del tramo en `stream.py` según la duración del video (al menos 4 tramos, de 3 a 15 s). Verifica: tests del planificador con 5, 15,7, 56 y 600 s.
- [x] 1.2 Confirmar que la reanudación reutiliza los tramos con el plan nuevo. Verifica: test con IA falsa que cancela y reanuda.
- [x] 1.3 Medir `end.mp4` (15,7 s) antes y después con `--mode ai --filtro comercial --estabilizar suave --log` a baja prioridad (`nice -n 19 ionice -c3`). Verifica: tiempos y velocidad de la IA en el informe. (pendiente: prueba integrada)
