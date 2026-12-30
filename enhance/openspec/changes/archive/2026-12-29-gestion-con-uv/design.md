# Design

## Context

Ver proposal.md (Why). Hoy `pyproject.toml` solo tiene configuración de pytest y ruff, y `install.sh` instala `python`, `python-rich` y `python-pytest` con pacman. El proyecto no se empaqueta: se ejecuta como script desde `enhance/`.

## Goals / Non-Goals

**Goals:**
- Dependencias de Python declaradas en un solo lugar y fijadas con `uv.lock`.
- Instalación de Python sin `sudo`, rápida y repetible.
- Un mensaje claro si alguien ejecuta `python3 enhance.py` fuera del entorno.

**Non-Goals:**
- Publicar el paquete o instalarlo como herramienta global.
- Mantener una ruta alternativa con pip o venv manual.

## Decisions

1. **Proyecto sin empaquetar (`[tool.uv] package = false`).** uv gestiona el entorno y las dependencias, pero no construye un wheel. Alternativa descartada: un `[build-system]` con un script de entrada `enhance`. Agregaría empaquetado sin necesidad para una herramienta que se ejecuta desde su carpeta.
2. **Dependencias:** `rich>=13` en `dependencies`, y `pytest>=8` y `ruff` en `[dependency-groups] dev`. `uv sync` instala el grupo dev por defecto, así los tests corren con `uv run pytest`. `requires-python = ">=3.11"`: uv usa un Python que cumpla, sea del sistema o uno que descarga.
3. **`uv.lock` versionado.** Es la garantía de reproducibilidad. Alternativa descartada: no versionarlo, porque cada máquina resolvería versiones distintas.
4. **uv desde pacman.** El paquete `uv` está en los repos oficiales de Arch. Alternativa descartada: el script `curl | sh` de Astral, que ejecuta código remoto sin verificar. Fuera de Arch, el instalador indica cómo instalarlo y termina.
5. **Guardia de arranque en `enhance.py`.** Antes de importar `enhancer.cli`, intenta `import rich`. Si falla, imprime el mensaje en español y sale con 3 (el mismo código que "herramienta faltante" en `linea-de-comandos`). Solo se usa la biblioteca estándar en esa guardia.
6. **`doctor`:** agrega un chequeo de `uv` como advertencia y no como falla, porque el usuario podría estar ejecutando dentro de un entorno ya armado. Las sugerencias de `rich` y de Python cambian a `uv sync`.
7. **`install.sh`:** quita `python`, `python-rich` y `python-pytest` de la lista de pacman y agrega `uv`. Después de pacman ejecuta `uv sync --frozen`, que usa el lock sin modificarlo, y al final `uv run enhance.py doctor`. `ENHANCE_SKIP_PACMAN=1` sigue funcionando para los tests. Agrega `ENHANCE_SKIP_UV=1` para que los tests de `install.sh` no creen entornos.

## Risks / Trade-offs

- [El usuario sigue escribiendo `python3 enhance.py` por costumbre] → la guardia de arranque explica qué hacer. Además, si `python-rich` ya está en el sistema, el comando viejo sigue funcionando.
- [uv descarga un Python propio si el del sistema no cumple] → se acepta, porque queda en la caché de uv y no toca el sistema.
- [`uv sync --frozen` falla si `pyproject.toml` y `uv.lock` no coinciden] → un test verifica `uv lock --check` y el mensaje de error del instalador sugiere `uv lock`.

## Implementation notes

- Un `uv` ya presente en el `PATH` (por ejemplo `~/.local/bin/uv`, instalado sin pacman) cuenta como satisfecho: `install.sh` solo lista `uv` entre los paquetes pacman faltantes si no hay ningún `uv` en el `PATH`.
