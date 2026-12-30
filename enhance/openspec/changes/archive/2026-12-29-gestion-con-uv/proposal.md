# Proposal

## Why

Hoy las dependencias de Python (`rich`, `pytest`, `ruff`) se instalan con pacman como paquetes del sistema. Sus versiones no quedan fijadas, cambian con cada actualización de Arch y obligan a usar `sudo` solo para librerías de Python. Con uv, el proyecto declara sus dependencias en `pyproject.toml`, las fija en `uv.lock` y las instala en un entorno propio (`.venv/`) en segundos y sin `sudo`.

uv no acelera la ejecución: el intérprete sigue siendo CPython y el trabajo pesado lo hacen ffmpeg, Real-ESRGAN y RIFE. El beneficio es la reproducibilidad y una instalación más simple.

## What Changes

- `pyproject.toml` declara el proyecto (sin empaquetar): Python ≥ 3.11, dependencia `rich` y un grupo `dev` con `pytest` y `ruff`. Se versiona `uv.lock`.
- `install.sh` instala por pacman solo lo que es del sistema (ffmpeg, Vulkan, unzip, curl y el propio `uv`) y luego ejecuta `uv sync` para el entorno de Python.
- La forma documentada de usar la herramienta pasa a ser `uv run enhance.py ...` y `uv run pytest`.
- `python3 enhance.py` sin `rich` disponible deja de fallar con un traceback: muestra un mensaje en español que indica usar `uv run`.
- `doctor` revisa que `uv` exista y sus sugerencias para Python apuntan a `uv sync` en vez de pacman.
- `.venv/` queda ignorado por git.

Fuera de alcance: empaquetar o publicar `enhance` (wheel, `uv tool install`), soportar pip o venv manuales, y cambiar la versión de Python más allá de exigir 3.11 o superior.

Depende de los changes ya archivados `instalacion-y-diagnostico` y `nucleo-cli`. Puede implementarse en paralelo con `interpolacion-fps`, porque no comparten archivos.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `instalacion`: las dependencias de Python pasan de pacman a un entorno de uv fijado por `uv.lock`, y el diagnóstico final se ejecuta con `uv run`.
- `diagnostico`: el comando documentado es `uv run enhance.py doctor`; se revisa la presencia de `uv` y las sugerencias para Python usan `uv sync`.
- `linea-de-comandos`: arrancar sin las dependencias de Python muestra un mensaje claro en lugar de un traceback.

## Impact

- Archivos: `pyproject.toml`, `uv.lock` (nuevo), `install.sh`, `.gitignore`, `enhance.py`, `enhancer/doctor.py`, `README.md`, `tests/test_install_sh.py`, `tests/test_doctor.py` y un test nuevo del arranque.
- Dependencias: `uv` pasa a ser requisito (paquete `uv` de los repos oficiales de Arch). `python-rich` y `python-pytest` dejan de instalarse por pacman, aunque si ya están no molestan.
