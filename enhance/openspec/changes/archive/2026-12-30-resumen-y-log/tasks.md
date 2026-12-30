# Tasks

## 1. Investigar la reanudación

- [x] 1.1 Reproducir el caso real: el log de `/home/fer/Downloads/enhanced/video_2026-12-29_21-19-00.log` (solo lectura) empieza en el tramo 3 sin la marca de reanudación. Determinar si es la detección de trabajo previo, la invalidación por huella al cambiar opciones (una corrida sin filtro y luego otra con filtro) o la sobrescritura del log. Corregirlo con un test que reproduzca la secuencia. Verifica: el test falla antes de la corrección y pasa después, y el informe explica la causa.

## 2. Log

- [x] 2.1 Encabezado con las opciones efectivas por modo y el filtro con su huella; anotación de tramos reutilizados (`frames.process_by_chunks` los informa al contexto o al log). Verifica: tests de `runlog` y del runner.

## 3. Resumen final

- [x] 3.1 Resumen por archivo y tabla con totales en `ui.py` (también en `PlainLog` sin colores), alimentados por datos que ya existen (el `RunLog` o un resumen que el runner arma aunque no haya `--log`). Incluir el tiempo de las vistas previas y el de elección aparte. Verifica: tests que renderizan a un `Console` en memoria para uno y varios archivos, y una corrida real sobre un recorte de 5 s con captura del texto final en el informe.

## 4. Integración

- [x] 4.1 `uv run pytest -q` y `uv run ruff check .` sin fallos; README actualizado con un ejemplo del resumen final.
