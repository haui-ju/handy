# Tasks

## 1. Mecanismo y bandera

- [x] 1.1 Crear `enhancer/debug.py` (colector por archivo, sin costo si está apagado, escritura de secciones y sugerencias) y la bandera `--debug` en `options.py` y `cli.py` (implica `--log`; fuera de la huella). Verifica: tests del colector y de la CLI.
- [x] 1.2 Registrar eventos en `[entorno]`, `[ia]` (latencias, esperas), `[tramos]`, `[filtro]` y `[codificador]` desde `stream.py`, `runner.py` y `runlog.py`; conectar `[recomendacion]` desde `grading/recommend.py`. Verifica: test con IA falsa que comprueba las secciones.
- [x] 1.3 Reglas de `[sugerencias]` (cuello de botella de IA o CPU, zoom alto, tramos sin paralelismo, vuelta a CPU del codificador, estimación muy desviada). Verifica: tests con números simulados.
- [x] 1.4 Documentar `--debug` en el README y en `docs/arquitectura.md` (cómo agregar eventos desde un change). Verifica: `uv run pytest -q` y ruff.
