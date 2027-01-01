# Proposal

## Why

Los filtros (YAML, horneado en LUT, películas), la recomendación de filtro, las vistas previas y el editor visual sirven igual para fotos y videos. Hoy viven dentro del código de video.

## What Changes

- Nuevo paquete `enhance/shared/` con: `grading` (esquema, mapeo, grafo, LUT, análisis, recomendación), las vistas previas y su página HTML, el editor visual (servidor y `tools/html`), la carpeta `filtros/` (YAML) y utilidades comunes (ejecución de procesos, sondeo con ffprobe, debug, lista de formatos válidos).
- `video` importa todo eso desde `shared`, sin duplicar.
- El editor se lanza desde ambas herramientas o con su propio comando.

Sin cambios de comportamiento para el usuario.

Fuera de alcance: la herramienta de imagen (change `imagen`).

## Capabilities

### New Capabilities

Ninguna (`skip_specs`).

### Modified Capabilities

Ninguna.

## Impact

- `git mv` de módulos de `video/enhancer/` a `shared/`, imports actualizados, tests movidos o duplicados según corresponda, `docs/arquitectura.md`.
