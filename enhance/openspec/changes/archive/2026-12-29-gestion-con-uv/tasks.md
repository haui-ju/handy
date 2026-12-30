# Tasks

## 1. Proyecto uv

- [x] 1.1 Agregar a `pyproject.toml` la sección `[project]` (nombre `enhance`, `requires-python = ">=3.11"`, `dependencies = ["rich>=13"]`), `[dependency-groups] dev = ["pytest>=8", "ruff"]` y `[tool.uv] package = false`, conservando la config de pytest y ruff; generar `uv.lock` con `uv lock`. Verifica: `uv lock --check` sale con 0 y `uv run pytest -q` pasa completo.
- [x] 1.2 Agregar `.venv/` a `enhance/.gitignore`. Verifica: después de `uv sync`, `git status` no muestra `.venv/`.

## 2. Arranque

- [x] 2.1 Agregar en `enhance.py` la guardia de arranque: si `import rich` falla, imprime en español que se use `uv run enhance.py ...` (o `./install.sh` si no hay entorno) y sale con 3, sin traceback. Verifica: un test en `tests/test_entrypoint.py` ejecuta `enhance.py` con `python3 -I -S`, sin site-packages, y comprueba el mensaje, el código 3 y la ausencia de "Traceback"; otro test verifica que `uv run enhance.py --help` sale con 0.

## 3. Instalador

- [x] 3.1 Cambiar en `install.sh` la lista de pacman (quitar `python`, `python-rich` y `python-pytest`; agregar `uv`) y agregar el paso `uv sync --frozen` con `ENHANCE_SKIP_UV=1` para saltarlo; el cierre pasa a `uv run enhance.py doctor`. Verifica: `shellcheck install.sh` y `bash -n install.sh` limpios, `tests/test_install_sh.py` actualizado (la ayuda menciona uv, `ENHANCE_SKIP_UV=1` no crea `.venv/`) y una ejecución real de `./install.sh` en esta máquina que no pide sudo y termina mostrando el diagnóstico.
- [x] 3.2 Si `uv sync --frozen` falla por un lock desactualizado, mostrar en español que se ejecute `uv lock`. Verifica: un test con un `uv` falso que sale con error comprueba el mensaje.

## 4. Diagnóstico

- [x] 4.1 Agregar a `enhancer/doctor.py` el chequeo de `uv` (! si falta, con `sudo pacman -S --needed uv`) y cambiar las sugerencias de `rich` y Python a `uv sync`. Verifica: `tests/test_doctor.py` cubre uv presente y ausente y la nueva sugerencia de `rich`; `uv run enhance.py doctor` muestra la fila de uv con ✓.

## 5. Documentación e integración

- [x] 5.1 Actualizar `README.md` para que la instalación, el uso y los tests usen `uv run` (`uv run enhance.py ...`, `uv run pytest`) y explicar en una línea que uv solo gestiona dependencias y no acelera el procesamiento. Verifica: cada comando del README corre tal cual con `--help` o `--dry-run`.
- [x] 5.2 Integración: `uv run ruff check .` y `uv run pytest -q` sin fallos desde `enhance/`. Verifica: ambos salen con 0.
