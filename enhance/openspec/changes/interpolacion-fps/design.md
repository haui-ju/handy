## Context

Ver `proposal.md` (Why) y `docs/arquitectura.md`. Esta etapa es la última de `build_chain`. Reutiliza sin cambios los contratos de `frames.process_by_chunks(src, dst, info, ctx, transform, out_fps)` (dueño `modo-ia`), `tools.find/models_dir/run` y `encode.py`. Este change solo es dueño de `enhancer/stages/interpolate.py`. Hardware: GPU Intel integrada por Vulkan, sin CUDA.

## Goals / Non-Goals

**Goals:** interpolar a N fps con RIFE v4.6 por tramos, sin tirones ni deriva de conteo en fronteras, con audio sincronizado y avance reanudable.

**Non-Goals:** lo listado como fuera de alcance en la proposal; cambiar `frames.py` o `options.py`.

## Decisions

### D1. RIFE (ncnn-vulkan) en lugar de `minterpolate` de ffmpeg
RIFE v4.6 da mucho mejor calidad en movimiento y oclusiones; `minterpolate` es CPU, gratis y sin instalar nada, pero produce artefactos (halos, deformaciones) y es lento en alta resolución. Se elige RIFE, ya fijado en la arquitectura (solo `rife-v4.6`). Alternativa descartada como respaldo: `minterpolate` si falta Vulkan; añadiría un segundo camino de calidad dispar, se deja para una versión futura.

### D2. Interpolar después de escalar
Orden fijado en `build_chain`. RIFE cuesta mucho menos que Real-ESRGAN por cuadro, pero interpolar antes duplicaría los cuadros que Real-ESRGAN debe escalar. Trade-off: RIFE corre sobre cuadros más grandes (más VRAM/tiempo por cuadro); se refleja en `weight()` con megapíxeles de la entrada de la etapa.

### D3. Cuadro de solapamiento (lookahead) por tramo
`process_by_chunks` entrega a `transform` solo los cuadros del tramo, y el último cuadro de un tramo no tiene vecino siguiente: interpolar sin él produce un congelamiento al final del tramo. Decisión: el `transform` de esta etapa extrae con `tools.run` (ffmpeg) 1 cuadro extra, el primero del tramo siguiente (no existe en el último tramo), lo agrega como cuadro `n+1` de la entrada, ejecuta RIFE sobre n+1 cuadros pidiendo T cuadros y descarta de la salida los cuadros que corresponden al lookahead, quedándose con los primeros `m = round(duración_tramo × N)` cuadros. Así el cuadro 0 del tramo siguiente es el que genera su propio tramo y no se duplica. El conteo por tramo es una función pura (`target_counts(n_in, fps, N, has_lookahead) -> (T, m)`) probada sin GPU. El valor exacto de T según cómo `rife-ncnn-vulkan` reparte el tiempo en `-n` se confirma empíricamente en la tarea de calibración (medir marcas de tiempo de salida) antes de fijar la fórmula; el criterio de aceptación es espaciado uniforme 1/N y ±1 cuadro por tramo.
Alternativas: (a) cambiar `frames.extract` para solapar: toca un contrato de `modo-ia`, descartado; (b) interpolar el video completo sin tramos: no reanudable y usa mucho disco; (c) sin solapamiento: tirón visible cada 10 s.

### D4. Conteo de salida por redondeo acumulado
Para evitar deriva, el número de cuadros de salida de cada tramo se calcula con límites acumulados (`round(fin × N) - round(inicio × N)`) en lugar de redondear cada tramo por separado; así la suma da `round(duración × N)` con error ≤ 1 en total. La salida se ensambla con `out_fps = N`.

### D5. Validación
La validación de N < 1 vive en `options.py` (`nucleo-cli`); nota entre changes: debe rechazar `--fps < 1` con mensaje en español. La etapa se defiende además lanzando un `ValueError` claro con N fuera de rango. El tope de 120 lo resuelve la etapa con aviso vía `ctx.report`/log. La omisión usa el contrato `Stage.skip_reason(info, options)`: devuelve "solo se interpola video" para imágenes, "ya tiene N fps o más" cuando N ≤ fps del original, y `None` en otro caso; el runner pasa el archivo tal cual a la siguiente etapa o lo marca como saltado (ver `docs/arquitectura.md`).

### D6. Ejecución de RIFE
`tools.find("rife-ncnn-vulkan")` y `tools.models_dir("rife") / "rife-v4.6"`; comando `rife-ncnn-vulkan -i <in> -o <out> -m <modelo> -n <T>`, siempre vía `tools.run`. El avance se reporta por tramo (fracción = tramos hechos / total) con etiqueta "interpolando cuadros". `weight()` = cuadros de salida × megapíxeles × factor medido en la calibración.

## Risks / Trade-offs

- [Fantasmas en cortes de escena] → v1 lo acepta y lo documenta; detección de cortes queda para después.
- [Reparto temporal de `-n` distinto al supuesto] → tarea de calibración mide y la fórmula se fija con test de espaciado.
- [Disco: PNG de entrada y salida de un tramo de 10 s a 4K] → los tramos acotan el uso; process_by_chunks borra PNG al terminar cada tramo.
- [VRAM insuficiente en la iGPU con cuadros grandes] → error de RIFE se propaga como ToolFailed con la cola de stderr; sugerir en el mensaje bajar resolución con `--scale` menor.
- [Lookahead impreciso por búsqueda de ffmpeg] → extraerlo con el mismo filtro/cuenta de cuadros que `frames.extract` y cubrirlo con el test de la transformación falsa.

## Open Questions

- Factor de `weight()` real en esta máquina: se fija en la tarea de calibración.
