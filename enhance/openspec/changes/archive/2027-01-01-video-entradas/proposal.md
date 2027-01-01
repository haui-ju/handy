# Proposal

## Why

Con la herramienta de imagen aparte, `video` debe ocuparse solo de videos. Además, el usuario quiere que una carpeta de entrada se lea solo en su primer nivel (hoy se recorre de forma recursiva) y que los formatos válidos estén en una lista única y visible.

## What Changes

- `video` procesa solo videos; si recibe una imagen, avisa que use `image/enhance.py`.
- De una carpeta de entrada se leen solo los videos del primer nivel, con los formatos de la lista única de `shared`; las subcarpetas se ignoran. **BREAKING** respecto del recorrido recursivo actual.
- Pruebas de duraciones variadas con videos sintéticos (unos pocos segundos, menos de un tramo, varios tramos) y de orientaciones (vertical, horizontal, 1:1).

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `descubrimiento-de-medios`: solo videos del primer nivel de la carpeta, con la lista única de formatos.

## Impact

- `video/enhancer/discovery.py`, CLI, tests y README.
