# Proposal

## Why

Los resultados ganan resolución y fluidez, pero conservan el aspecto del original, a menudo plano, con tinte de luces de interior o recomprimido por WhatsApp. El usuario quiere un acabado profesional y no es colorista. Por eso la herramienta debe seguir el flujo de trabajo y los controles estándar de la industria (Lightroom en español, con el orden de trabajo de un colorista). Además quiere poder ajustar los valores a su gusto y elegir el filtro viendo el resultado antes de procesar.

## What Changes

- Nueva opción `--filtro [NOMBRE]`:
  - `--filtro <nombre>` aplica ese filtro directamente. `normal` no aplica nada.
  - `--filtro` sin valor genera vistas previas (3 cuadros del video por filtro en una carpeta `filtros/`) y espera la elección. Enter equivale a `normal`.
  - Sin `--filtro`, el comportamiento no cambia.
- Los filtros son archivos **YAML con comentarios** en `enhance/filtros/`. Cada campo lleva al lado su rango y qué hace. Las secciones siguen el orden de un colorista:
  1. `correccion`: balance de blancos automático, niveles automáticos, antiparpadeo, quitar bloques, tinte en sombras y en luces.
  2. `basico`: los controles del panel Básico de Lightroom, de -100 a 100 (exposición en EV).
  3. `curva`: curva de tonos por puntos (maestra y RGB).
  4. `mezcla_colores`: HSL por 8 colores.
  5. `gradacion_color`: tono y saturación para sombras, medios e iluminaciones.
  6. `lut`: un `.cube` con intensidad.
  7. `detalle`: reducción de ruido, enfoque y quitar bandas.
  8. `efectos`: viñeta, granulado y blanco y negro.
- Los controles que ffmpeg no reproduce fielmente (textura, neblina) se marcan como `[aproximado]`. Los que no existen (fusión, punto medio de la viñeta, tamaño del grano, máscara de enfoque) no se ofrecen.
- La corrección automática (balance de blancos y niveles) se **mide una vez por archivo** y se aplica fija, como hace un colorista, para que no parpadee.
- Se incluyen 14 filtros basados en recetas profesionales publicadas: `normal`, `natural`, `sobrio` (look corporativo de keynote: neutro-frío sin teñir de azul, más oscuro y desaturado, negros profundos, curva fílmica; pedido por el usuario), `claro-aireado`, `invierno` (pedido por el usuario y pulido), `moody`, `pelicula-calida` (estilo Portra), `pelicula-fria` (estilo Fuji), `cine` (teal y naranja sin teñir la cara), `vivido`, `mate-pastel`, `hora-dorada`, `bn-contraste` y `bn-clasico`. Todos protegen la piel: naranja y rojo moderados.
- La reducción de ruido tiene dos calidades: `rapida` (hqdn3d, en CPU) y `alta` (nlmeans en la GPU con Vulkan, o en CPU si no hay GPU). Quitar bandas usa libplacebo en la GPU si está disponible.
- La sección `lut` acepta `.cube` y HaldCLUT `.png`. `install.sh --luts` descarga de forma opcional la colección de emulación de película de RawTherapee (más de 300 películas Kodak, Fuji, Ilford…, 402 MB, CC BY-SA 4.0, con atribución) y la verifica por checksum.
- Nueva etapa `filter` en la cadena, después de clean o upscale y antes de interpolate. También se aplica a fotos.
- Editar un YAML cambia la huella de opciones, así que lo ya procesado con ese filtro se vuelve a procesar.
- Nuevas dependencias: `pyyaml` (lectura de los YAML) y `numpy` (medición del balance de blancos y los niveles), gestionadas con uv.

Fuera de alcance: audio (un change futuro, con la receta ya investigada en `docs/investigacion-filtros.md`), incluir packs de LUT en el repo (se enlazan en el README), retoque por zonas o máscaras, protección de piel, dehaze real, perfiles de lente, HDR, y filtros que cambien a lo largo del video.

Depende de todos los changes archivados y de `progreso-detallado` (contrato `Progress` y `ctx.run`). Se implementa después de él.

## Capabilities

### New Capabilities

- `filtros`: definición en YAML de filtros con controles estándar, validación, corrección técnica automática, aplicación al resultado, vistas previas y elección interactiva.

### Modified Capabilities

- `linea-de-comandos`: nueva opción `--filtro` con valor opcional.
- `instalacion`: nueva opción `--luts` para descargar packs de LUT con licencia libre.

## Impact

- Código nuevo:
  - el paquete `enhancer/grading/`: `schema.py` (carga y validación de YAML), `mapping.py` (controles → filtros de ffmpeg), `graph.py` (orden y armado), `analysis.py` (medición de balance de blancos y niveles);
  - `enhancer/stages/filter.py`;
  - `enhancer/preview.py`.
- Cambios en `options.py`, `cli.py`, `stages/__init__.py`, `runner.py`, `install.sh`, `doctor.py`, `pyproject.toml` y `uv.lock`.
- Datos: `enhance/filtros/*.yaml` (14 archivos) y `enhance/filtros/README.md`.
- Referencia: `docs/investigacion-filtros.md`.
