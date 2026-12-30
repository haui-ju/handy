# Proposal

## Why

Los 14 filtros actuales (en videos de celular de clases de baile bajo luz fluorescente) se ven bien pero son parecidos entre sí: casi todos son ajustes suaves y solo `pelicula-*` se acerca a un look de película. Falta un conjunto más fuerte y distintivo, de acabado profesional: un pop comercial limpio, un teal y naranja cinematográfico de verdad, un look editorial, uno con energía para baile, uno nocturno de neón, uno retro, uno muy luminoso y un blanco y negro dramático. La herramienta más potente disponible, los LUT de emulación de película de RawTherapee (Kodak Portra, Ektar, Kodachrome, CreativePack), casi no se usa.

## What Changes

- 10 filtros nuevos en `filtros/` (YAML comentado, todas las secciones): `comercial`, `teal-naranja`, `editorial`, `energia`, `documental`, `neon-noche`, `retro-70`, `luminoso`, `bn-dramatico` y `ektar-vivo`.
- 4 de ellos (`teal-naranja`, `documental`, `retro-70`, `ektar-vivo`) usan un LUT HaldCLUT con `intensidad` mezclada, y su descripción indica que necesitan `./install.sh --luts`.
- Si el pack de LUT no está instalado, esos 4 filtros se informan como errores de carga con mensaje claro y los demás filtros siguen funcionando (comportamiento ya existente del cargador, sin cambios al motor).
- Los tests de looks de color incluyen los nuevos (los de LUT se saltan sin el pack); se actualizan `filtros/README.md` y el README.

Fuera de alcance: cambios al motor (`enhancer/grading/`), a los tramos o al runner; editar o quitar los 14 filtros existentes; incluir los LUT en el repositorio.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `filtros`: catálogo ampliado con 10 filtros.

## Impact

- Archivos: `filtros/*.yaml`, `filtros/README.md`, `README.md` (lista de filtros), `tests/test_grading_filters.py`, `tests/test_grading_looks.py`.
- Depende de: `filtros` ya archivado. Corre en paralelo con `filtro-en-tramos` y `resumen-y-log` (no comparten archivos).
