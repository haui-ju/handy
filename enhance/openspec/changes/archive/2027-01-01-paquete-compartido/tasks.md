# Tasks

## 1. Paquete compartido

- [x] 1.1 Crear `enhance/shared/` y mover `grading/`, `filtros/`, vistas previas, editor (`editor/` y `tools/html/`), `tools.py`, `probe.py` y `debug.py`, dejando en `video/` solo lo propio del video. Verifica: `uv run pytest -q` en verde en ambos paquetes.
- [x] 1.2 Lista única de formatos válidos en `shared` (por ejemplo `FORMATOS_VIDEO` y `FORMATOS_IMAGEN`, con extensiones y un comentario por formato). Verifica: test que la lista cargue y no tenga duplicados.
- [x] 1.3 `docs/arquitectura.md` con el mapa de paquetes. Verifica: `uv run ruff check` en verde.
