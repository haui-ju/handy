# Design

## Context

Ver proposal.md. Las dos investigaciones (orden de trabajo, correspondencia de cada control con ffmpeg, fidelidad, mediciones en esta GPU, looks profesionales, packs de LUT y fuentes) están en `docs/investigacion-filtros.md`. Es la referencia de este diseño y no se repite aquí. Cuando se implemente, `progreso-detallado` ya habrá cambiado `Report` a eventos `Progress` y agregado `ctx.run`.

## Goals / Non-Goals

**Goals:**
- Los controles y escalas de Lightroom en español, para que los presets y tutoriales del mundo real se puedan copiar.
- Un único traductor YAML → filtergraph, usado igual para las vistas previas y para el video: lo que se ve en la vista previa es lo que se obtiene.
- Validación estricta, con sugerencias de nombres parecidos.
- Corrección automática estable (sin parpadeo).

**Non-Goals:**
- Fidelidad exacta con Lightroom. Se busca el mismo sentido y una magnitud parecida, calibrada a ojo.
- Controles sin equivalente en ffmpeg: no se ofrecen controles que no hagan nada.

## Decisions

1. **YAML con `pyyaml` (`yaml.safe_load`) y medición con `numpy`.** Permite comentarios al lado de cada campo. Se agrega a `dependencies` con uv. Alternativa descartada: TOML, que viene en la biblioteca estándar, pero sus tablas anidadas son menos legibles para este caso y su soporte de comentarios en línea es igual. Elegido por legibilidad. `numpy` se agrega para medir medias y percentiles por canal sobre los cuadros de análisis; OpenCV y colour-science se descartaron porque no compensan la dependencia.
2. **Paquete `enhancer/grading/`:**
   - `schema.py`: dataclasses inmutables por sección (`Correction`, `Basic`, `Curve`, `ColorMix`, `ColorGrade`, `Lut`, `Detail`, `Effects`, y `Grade` que las agrupa). La validación es declarativa: una tabla de campos con tipo y rango. Las claves desconocidas reciben una sugerencia con `difflib.get_close_matches`. `load_filters(dir) -> FilterSet` devuelve los filtros válidos y los errores por archivo.
   - `mapping.py`: funciones puras, una por sección, que convierten los valores a fragmentos de filtergraph con las fórmulas de `docs/investigacion-filtros.md`. Todos los factores son constantes con nombre al principio del módulo, para la calibración.
   - `graph.py`: `build_graph(grade, measured) -> str` concatena en el orden de un colorista:
     1. deflicker, deblock;
     2. reducción de ruido: hqdn3d (`rapida`) o nlmeans_vulkan entre `hwupload` y `hwdownload` (`alta`; nlmeans en CPU si no hay Vulkan);
     3. balance de blancos medido (colorchannelmixer), niveles medidos (colorlevels), colorcorrect (tinte por zonas);
     4. exposure, temperatura y matiz, curves (básico y curva), eq (contraste y saturación), neblina;
     5. huesaturation por color;
     6. colorbalance (gradación);
     7. LUT con mezcla (split + lut3d + blend);
     8. textura (unsharp 5x5) y claridad (**unsharp 13x13**, el máximo que admite ffmpeg; 21x21 falla);
     9. cas;
     10. deband: libplacebo en la GPU (`deband=1`) si hay Vulkan, o `deband` en CPU;
     11. vignette;
     12. blanco y negro (colorchannelmixer);
     13. noise solo en luminancia (`c0s`, `allf=t+u`).

     Todo envuelto en `format=gbrp10le` … `format=yuv420p10le` para trabajar en 10 bits. Los tramos de GPU usan `format=yuv420p,hwupload … hwdownload` y el comando agrega `-init_hw_device vulkan=vk:0 -filter_hw_device vk` solo si el grafo los usa. Devuelve una cadena vacía si no hay nada que aplicar.
   - `analysis.py`: `measure(src, info, ctx) -> Measured` extrae 5 cuadros reducidos (96 px de ancho, RGB24 crudo) y calcula con numpy las medias por canal (ganancias grayworld con tope ±10 %, ignorando los píxeles casi negros y casi blancos) y los percentiles 1/99 de luminancia, para los niveles. `fingerprint(grade)` hashea el `Grade` normalizado, no el texto, así que los comentarios no afectan.
3. **Curvas compuestas.** Iluminaciones, sombras, blancos y negros (y la neblina, en parte) se combinan en un solo `curves=master` con 5 puntos (0, 0.1, 0.25, 0.75, 0.9, 1) para evitar varios pases. La curva de puntos del usuario se aplica después, como en Lightroom.
4. **Mezcla de colores con 6 rangos de ffmpeg.** naranja → `r+y` al 50 % y morado → `b+m` al 50 %, documentados como aproximados.
5. **Etapa `filter` (`enhancer/stages/filter.py`, `FilterStage`)**:
   - `skip_reason` devuelve "sin filtro" si es `normal` o el grafo queda vacío;
   - `run` mide si hace falta, arma el grafo y codifica con `encode` (video) o escribe un PNG (foto), siempre con `ctx.run`;
   - `weight` crece con la duración, la resolución y los controles caros (ruido, claridad, LUT, deband);
   - `build_chain` agrega `filter` entre clean/upscale e interpolate solo si hay un filtro distinto de `normal`.

   Es un encode extra a CRF 18 en 10 bits. Fusionarlo con clean es una optimización futura, medible con `--log`.
6. **`Options`**: `filter_name: str | None` y `filter_grade: Grade | None`. La huella incluye `grading.fingerprint` solo si el filtro es distinto de `normal`.
7. **CLI y vistas previas** (`enhancer/preview.py`):
   - `--filtro` con `nargs="?"` y `const=ASK`;
   - con `ASK`: exige TTY (si no, código 2); elige 3 cuadros (archivo: 25/50/75 %; carpeta: los primeros videos; foto suelta: la foto), los extrae una vez con la rotación aplicada, y por filtro aplica `build_graph` (con medición sobre esos mismos cuadros) y escribe `filtros/<nombre>/{1,2,3}.jpg` con `-q:v 2`;
   - la elección usa `input()` antes de crear la pantalla en vivo;
   - `filtros/` va junto al archivo de entrada, o en `<output>/filtros/` si la entrada es una carpeta.
8. **Los 14 filtros incluidos** usan los valores de la segunda investigación (catálogo de looks profesionales), más `sobrio` (look corporativo de keynote: temperatura −6, exposición −0.15, contraste +15, iluminaciones −25, sombras −10, negros −15, intensidad −10, saturación −15, curva fílmica `0/0.02 0.25/0.21 0.75/0.77 1/0.97`, desaturación de verde, amarillo, aguamarina y azul, sombras 210°/6 y luces 40°/4, balance y niveles automáticos, ruido en calidad alta, viñeta −8), respetando la regla de piel: naranja y rojo con saturación ≤ +10 y luminancia ≥ 0, y saturación de la gradación de sombras ≤ 20. Cada YAML lleva todas sus secciones comentadas con rango y efecto, para que sirvan de plantilla. `normal.yaml` solo tiene `nombre` y `descripcion`.
9. **LUTs**:
   - `.cube` se aplica con `lut3d=interp=tetrahedral` y HaldCLUT `.png` con `haldclut`, como segunda entrada del grafo;
   - la intensidad se logra con `split` + `blend=all_opacity`;
   - `install.sh --luts` descarga el pack de RawTherapee (CC BY-SA 4.0) a `vendor/luts/rawtherapee/` con checksum y `ATRIBUCION.md`, y `doctor` informa si está;
   - `lut.archivo` se busca primero como ruta absoluta, después relativa a `filtros/` y por último a `vendor/luts/`;
   - no se empaquetan LUTs en el repo.

## Risks / Trade-offs

- [Los factores de escala son estimaciones] → tarea de calibración con cartas de prueba: cada control en −100, −50, 50 y 100 sobre cuadros reales, revisados a ojo antes de cerrar.
- [El signo de la temperatura en `colortemperature` no está confirmado] → test que mide el promedio azul/rojo con `temperatura` −30 y +30.
- [La mezcla de LUT con split/blend duplica el trabajo de ese tramo del grafo] → solo se agrega si hay LUT.
- [El encode extra suma tiempo] → se mide con `--log`; la fusión con clean queda como optimización futura.
