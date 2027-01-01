# Proposal

## Why

`enhance/` va a contener dos herramientas, una para video y otra para imagen, con partes compartidas. Hoy todo el código de video vive en la raíz de `enhance/`. Hay que reordenarlo antes de construir la herramienta de imagen.

## What Changes

- El código actual pasa a `enhance/video/` (paquete `enhancer`, `enhance.py`, tests, `tools/html`). `enhance/` queda como carpeta contenedora con `video/`, `vendor/`, `openspec/`, `docs/`, `lab/`, `install.sh` y `README.md`. `shared/` e `image/` llegan en changes siguientes.
- `vendor/` pasa a tener subcarpetas: `vendor/video/` (binarios y modelos de video: realesrgan, rife, openvino), `vendor/image/` (modelos de foto) y `vendor/luts/` (películas, compartidas). Lo ya descargado se mueve; no se descarga nada de nuevo.
- Un solo `install.sh` en `enhance/` con objetivos: `./install.sh` (todo), `./install.sh video`, `./install.sh image`, más `--luts`.
- Proyecto de Python con uv en modo workspace (o equivalente) para que `video` e `image` compartan el entorno y las dependencias.
- Todas las rutas internas (vendor, filtros, calibración, tools/html) se resuelven desde la nueva ubicación.

Sin cambios de comportamiento: los mismos comandos funcionan desde `enhance/video/` (y un envoltorio delgado `enhance/video.py` o instrucciones en el README).

Fuera de alcance: extraer el código compartido (change `paquete-compartido`) y la herramienta de imagen.

## Capabilities

### New Capabilities

Ninguna (reorganización sin cambio de comportamiento; `skip_specs`).

### Modified Capabilities

Ninguna.

## Impact

- Movimiento de archivos con `git mv` (se conserva la historia), rutas en `tools.py`, `calibration.py`, `grading/schema.py`, `doctor.py`, `install.sh`, tests y README.
