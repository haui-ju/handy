# Tasks

## 1. Grafo en dos fases

- [x] 1.1 Agregar a `enhancer/grading/graph.py` las funciones `build_pre(grade, measured, *, vulkan)` (corrección técnica y ruido) y `build_post(grade, measured, *, vulkan)` (el resto, en el orden actual). `build_graph` debe seguir devolviendo la cadena completa equivalente (pre + post). Verifica: tests de que pre y post cubren todo sin duplicar y de que `build_graph` sigue pasando sus tests.

## 2. Filtro dentro de los tramos

- [x] 2.1 Hacer que `frames.extract` acepte un filtro previo (pre) y que `frames.assemble` combine el `video_filter` existente con el post. Las etapas por tramos (upscale, interpolate) reciben pre y post desde el contexto. Medir sobre el original una sola vez por archivo. Verifica: test con un video sintético y una transformación falsa (el pre se aplica antes y el post después).
- [x] 2.2 Ajustar `build_chain` y el runner: el filtro se absorbe en la etapa por tramos final o en clean, y `FilterStage` solo queda para los casos sin etapa que lo absorba. Verifica: tests del registro (ai con filtro no incluye `filter`; clean con filtro y sin fps lo fusiona; fotos siguen usando el grafo completo).
- [x] 2.3 Prueba real: recorte de 10 s del video de muestra con `--mode ai --filtro pelicula-fria --log`, comparado con la versión anterior (`git stash` no: generar la referencia con el commit actual antes de cambiar, por ejemplo con `git worktree` en `/tmp`). Verifica: el log sin pasada extra, el tiempo y la diferencia media de color (< 3 %) anotados en el informe.

## 3. Documentación

- [x] 3.1 Actualizar `docs/arquitectura.md` (filtro en dos fases) y la sección `--filtro` del README (cuánto cuesta ahora). Integración: `uv run pytest -q` y `uv run ruff check .`.
