# Tasks

## 1. Reorganización

- [x] 1.1 Mover con `git mv` el código actual a `enhance/video/` y ajustar el proyecto de uv (workspace con raíz en `enhance/`). Verifica: `uv run pytest -q` desde `enhance/video/` en verde.
- [x] 1.2 Reordenar `vendor/` en `video/`, `image/` y `luts/` (mover, no descargar) y actualizar todas las rutas que lo usan. Verifica: `uv run enhance.py doctor` muestra todo en verde.
- [x] 1.3 `install.sh` único con objetivos `video`, `image` y todo, más `--luts`. Verifica: `bash -n`, `shellcheck` y `./install.sh --help`.
- [x] 1.4 Comprobación rápida sin GPU: `uv run enhance.py /home/fer/Downloads/end.mp4 /tmp/x --mode ai --filtro natural --dry-run`. Verifica: el plan se imprime sin errores.
- [x] 1.5 README y `docs/arquitectura.md` con la nueva estructura. Verifica: los comandos documentados corren.
