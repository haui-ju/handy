# Proposal

## Why

`enhance` depende de ffmpeg, de binarios de IA (Real-ESRGAN, RIFE) y de una GPU Intel visible por Vulkan. Hoy nada instala ni verifica eso: el usuario tendría que bajar zips a mano y adivinar por qué un modo falla. Hace falta un instalador repetible y un diagnóstico que diga, antes de procesar, qué modos pueden correr. Es de la ola 1 porque `modo-ia` e `interpolacion-fps` dependen del layout de `vendor/`.

## What Changes

- `install.sh`: instala dependencias de sistema (pacman en Arch; en otras distros solo imprime qué instalar), descarga a `vendor/` los zips fijados de Real-ESRGAN y RIFE, verifica SHA-256, extrae binarios y modelos, borra los zips. Idempotente; banderas `--no-ai`, `--no-rife`, `--help`.
- Layout de `vendor/` (`bin/`, `models/realesrgan/`, `models/rife/`) y `.gitignore` de `enhance/`.
- `enhancer/doctor.py`: subcomando `python3 enhance.py doctor` con una tabla en español, el comando de arreglo para cada fallo y los modos disponibles.
- Sección "Instalación" en `README.md`.
- Tests de `doctor` (con `tools` simulado) y de `install.sh` (sintaxis y `--help`).

## Capabilities

### New Capabilities
- `instalacion`: preparar la máquina y `vendor/` de forma repetible y verificada.
- `diagnostico`: revisar dependencias y GPU, y decir qué modos (clean / ai / fps) están disponibles.

### Modified Capabilities

(ninguna)

## Impact

- Archivos nuevos: `install.sh`, `.gitignore`, `enhancer/doctor.py`, `tests/test_doctor.py`, tests de `install.sh`, sección de `README.md`.
- Dependencias de sistema: ffmpeg, python-rich, python-pytest, vulkan-intel, vulkan-icd-loader, vulkan-tools, unzip, curl. Descarga de unos 47 MB (Real-ESRGAN) y 430 MB (RIFE) desde GitHub.
- Depende solo de los contratos de `docs/arquitectura.md`. `doctor` usa `enhancer.tools` (`find`, `models_dir`, `run`), que crea `nucleo-cli`; los tests lo simulan. Corre en paralelo con `nucleo-cli`. `cli.py` (de `nucleo-cli`) invoca `doctor.main`.
- Fuera de alcance: paquetes AUR, NVIDIA/CUDA, Docker, venv de Python, actualización automática de binarios, Windows y macOS.
