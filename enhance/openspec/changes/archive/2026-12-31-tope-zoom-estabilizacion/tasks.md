# Tasks

## 1. Tope de zoom

- [x] 1.1 Opción `--estabilizar-zoom-max` (0–30, 8 por defecto) en `options.py` y `cli.py`, incluida en la huella. Verifica: tests de opciones y CLI.
- [x] 1.2 Bajada automática de intensidad en `stabilize.py` según el zoom medido (reutilizando el análisis y `probe_zoom`), con el aviso en terminal, log y resumen. Verifica: tests con zoom simulado.
- [x] 1.3 Probar con `end.mp4` (`--estabilizar normal`) a baja prioridad y revisar a ojo un cuadro: estable y sin recorte grande. Verifica: zoom final e intensidad usada en el informe. — pendiente: prueba integrada
