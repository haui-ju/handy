# Proposal

## Why

Con 24 filtros, elegir cuesta. El programa ya mide el color de cada video antes de procesar (balance de blancos y niveles); con esos mismos cuadros puede detectar si el video está oscuro, apagado, con tinte cálido o plano, y sugerir los filtros que mejor lo corrigen.

## What Changes

- Con `--filtro` sin valor, se analizan los cuadros de las vistas previas (luminosidad, saturación, tinte, contraste y ruido) y se marcan **3 filtros recomendados** con el motivo (por ejemplo, "video oscuro y apagado").
- En la lista de la terminal y en el mosaico HTML, los recomendados aparecen destacados. La elección sigue siendo del usuario; Enter sigue eligiendo `normal`.
- Las reglas son simples y documentadas, y no usan la GPU.

Fuera de alcance: elegir el filtro automáticamente y aprender de las elecciones del usuario.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `filtros`: las vistas previas recomiendan filtros según el video.

## Impact

- Un módulo nuevo `enhancer/grading/recommend.py`, más `preview.py`, `preview_html.py`, la elección en la terminal y los tests.
