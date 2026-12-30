## Why

En `invierno` la parte puntual del color (exposición, temperatura, curvas, eq, vibrance, HSL, balance de color) cuesta ~32 s sobre los 56 s de TEST.mp4 en CPU de 16 bit. Es una función que depende solo del color de cada píxel, así que se puede hornear una vez en un HaldCLUT y aplicarla con `haldclut=interp=tetrahedral` (~5 s medidos en `lab/a4-pipeline`): 6 veces más rápido, con el mismo orden profesional.

## What Changes

- El grafo de `enhancer/grading` separa las operaciones PUNTUALES (balance de blancos y niveles medidos, tinte por zonas, exposición, temperatura, tinte, curvas, neblina, eq, vibrance, curva del usuario, mezcla HSL, gradación, LUT del usuario) de las ESPACIALES/TEMPORALES (deflicker, deblock, denoise, textura/claridad, cas, deband, viñeta, grano) y de blanco y negro, que se queda vivo al final para conservar el orden.
- Nuevo módulo `enhancer/grading/lut.py`: hornea el bloque puntual sobre un HaldCLUT identidad (`haldclutsrc`, 16 bit), lo guarda en el directorio de trabajo con una clave que depende de la cadena puntual (grado + valores medidos + archivo LUT) y lo aplica con `haldclut=interp=tetrahedral`.
- `build_graph`/`build_pre`/`build_post`/`build_share` aceptan el LUT horneado; las etapas de limpieza, filtro y los tramos lo usan al procesar video. Si el horneado falla, se usa la cadena viva (mismo resultado, más lento).
- Fuera de alcance: vistas previas y editor (siguen con la cadena viva, procesan un solo cuadro), cambios en los YAML de filtros, y las ranuras de grano/viñeta.

## Capabilities

### Modified Capabilities
- `filtros`: el grafo de video aplica la parte puntual mediante un LUT horneado, con el mismo orden y un resultado visualmente idéntico.

## Impact

Módulos: `enhancer/grading/{graph,lut,__init__}.py`, `enhancer/frames.py`, `enhancer/stages/{clean,filter}.py`. Depende de `filtros` y `codificacion-hardware` (ya archivados); puede correr en paralelo con cualquier trabajo bajo `lab/`.
