# Proposal

## Why

Al usar el mosaico, el usuario prefiere ver los 3 cuadros de entrada, sin espacios entre las imágenes, un poco más grandes, y una etiqueta más limpia y legible.

## What Changes

- Por defecto quedan marcados **los 3 cuadros**. Sigue valiendo que siempre debe quedar al menos uno marcado.
- Las imágenes van **sin espacios** entre sí y **un poco más grandes**: columnas más anchas (unas 6 por fila a 1600 px).
- Cada imagen conserva **su proporción natural**, sin recorte ni deformación. Todas las vistas previas de una corrida tienen el mismo tamaño, así que la cuadrícula encaja sin huecos.
- La etiqueta de cada imagen muestra **solo el número y el nombre del filtro** (por ejemplo `14 vivido`), sin el número de cuadro, con un fondo casi opaco para que se lea bien.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `filtros`: el mosaico de vistas previas muestra los 3 cuadros por defecto y cambia su presentación.

## Impact

- Solo `enhancer/preview_html.py`, sus tests y la frase del README.
