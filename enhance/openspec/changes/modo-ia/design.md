# Design

## Context

Ver `proposal.md` (Why). Los contratos de `docs/arquitectura.md` (Stage, StageContext, `tools.find/models_dir/run`, `encode.video_args/audio_args/mux_args`, `MediaInfo`, `frames.py`) se implementan tal cual; este change **no redefine ninguno**. Módulos propios: `enhancer/frames.py` y `enhancer/stages/upscale.py` (más sus tests y la sección "Modo ai" del README). El hardware es una iGPU Intel Arrow Lake por Vulkan: se espera entre 0.5 y 3 cuadros por segundo, así que el diseño prioriza reanudación y disco acotado sobre velocidad.

## Goals / Non-Goals

**Goals:**
- `frames.py` genérico (la transformación es un parámetro) para que `interpolacion-fps` lo reutilice sin cambios.
- `upscale.py` fino: guarda de resolución, mapeo de modelos, comando de Real-ESRGAN y progreso.
- Todo el flujo de tramos probable sin GPU, con una transformación falsa.

**Non-Goals:**
- Paralelizar tramos, multi-GPU, afinar el rendimiento más allá de exponer `-j` y tile como constantes.
- Cambiar el contrato `Stage` para transportar el motivo de salto (ver decisión 7).

## Decisions

1. **Real-ESRGAN ncnn-vulkan, no PyTorch/CUDA.** Es el binario fijado en la arquitectura; funciona en iGPU Intel por Vulkan sin CUDA ni venv. Alternativas: PyTorch con ROCm/XPU (instalación pesada, soporte incierto en Arrow Lake) y CPU puro (órdenes de magnitud más lento).

2. **Tramos con PNG en disco, no tuberías de cuadros crudos.** El binario trabaja sobre directorios (`-i dir -o dir`), no acepta stdin; una tubería exigiría un wrapper propio. Los directorios dan además reanudación y progreso trivial (contar archivos). Alternativa: rawvideo por pipe, que ahorra disco pero pierde ambas cosas y rompe la reutilización por RIFE.

3. **PNG como intermedio, no JPG.** JPG añade pérdida antes del encode final y artefactos que el modelo amplifica. Costo: disco. Se acota con tramos de `CHUNK_SECONDS = 10` (constante de módulo). Pico esperado: un tramo de 10 s a 30 fps son 300 cuadros de entrada (~1–2 MB c/u en 1080p) y 300 de salida (4K PNG ~10–15 MB c/u), es decir unos 3–5 GB simultáneos; con tramos de 5 s la mitad. Se documenta en el README.

4. **`fast` = `realesr-animevideov3` por defecto; `quality` = `realesrgan-x4plus`.** animevideov3 es el más rápido y soporta -s 2/3/4 de forma nativa; sirve bien en video real aunque su nombre sugiera anime. x4plus es más fiel en fotos pero solo ×4: para ×2/×3 se escala ×4 y se reduce con `scale=...:flags=lanczos` de ffmpeg (1 paso extra de lectura/escritura y ~4× los píxeles procesados frente a ×2). El mapeo vive en una tabla de modelos (`ModelSpec`: nombre, escalas nativas, factor de costo) para añadir modelos sin tocar la lógica.

5. **Guarda de resolución como función pura.** `effective_scale(info, scale)` devuelve el mayor factor ≤ pedido tal que lado largo × factor ≤ 3840 (o `None` si el lado largo original > 1920, y también si ni ×2 cabe). Se aplica en `skip_reason()` y en `run()`; el aviso usa `ctx.report`. Nota: el lado largo se calcula tras aplicar la rotación (ancho/alto intercambiados con 90/270).

6. **Progreso: contar archivos en el directorio de salida, no parsear stderr.** Un hilo sondea cada ~1 s `len(glob("*.png"))` mientras `tools.run` bloquea, y reporta `(cuadros_previos + contados) / total`. Razón: el "xx.xx%" de Real-ESRGAN es por archivo (un solo valor por cuadro, salida inconsistente entre versiones) y no refleja el avance global; contar archivos es robusto y sirve igual para RIFE. El hilo termina con un `Event` en `finally`. Alternativa descartada: parsear stderr (frágil, `on_line` queda para capturar la cola de errores).

7. **Motivo del salto vía contrato `Stage.skip_reason`.** `docs/arquitectura.md` define `skip_reason(info, options) -> str | None` en el protocolo `Stage`. Esta etapa devuelve "ya es de alta resolución" para originales > 1920 px de lado largo, y `None` en otro caso; el runner lo muestra y lo registra.

8. **Extracción a FPS constante.** `ffmpeg -ss start -t dur -i src -vf (rotación implícita de ffmpeg, autorotate) -fps_mode cfr -r <fps promedio> -start_number 1 frame_%06d.png`. Se usa el avg fps de `MediaInfo` y `-an`. El autorotate de ffmpeg deja los cuadros verticales; el ensamblado usa `-metadata:s:v rotate=0` y `-noautorotate` no es necesario porque los PNG no llevan marca. Los tramos usan `-ss` antes de `-i` (rápido) con re-encode implícito a PNG, por lo que son exactos al cuadro.

9. **Marcadores y reanudación.** Estructura en `ctx.workdir`: `chunks/<index>/in`, `chunks/<index>/out`, `parts/part_<index>.mp4` y `parts/part_<index>.done` (vacío). El `.done` se escribe después de renombrar atómicamente el fragmento (`.part.mp4` → `.mp4`). Al empezar un tramo sin marcador se borran sus carpetas `in/out` y cualquier fragmento parcial. Concat con el demuxer `concat` y `-c copy`, luego mux del audio con `encode.mux_args`/`audio_args`.

10. **Ensamblado por tramo.** Cada fragmento se codifica con `encode.video_args(options)` a `out_fps` (libx265 CRF, 10 bits) sin audio. Un re-encode por tramo (y no uno final sobre PNG acumulados) es el precio de acotar el disco; al ser todos con los mismos parámetros, el concat `-c copy` es válido. Los GOP se cierran en cada frontera.

11. **Comando de Real-ESRGAN.** `realesrgan-ncnn-vulkan -i in -o out -n <modelo> -s <escala nativa> -f png -g 0 -j 1:2:2 -t 0 -m <models_dir>`. `GPU_ID`, `THREADS="1:2:2"` y `TILE=0` (auto) son constantes de módulo documentadas como ajustables; si la iGPU se queda sin memoria se baja el tile (p. ej. 128 o 256). Imágenes: una sola llamada sobre el archivo, salida PNG; la orientación EXIF se aplica antes con ffmpeg a un PNG temporal en workdir (el binario ignora EXIF). Se copia el `mtime` en el runner, no aquí.

12. **`weight()`.** `frames × megapíxeles_de_entrada × factor_modelo / K` en segundos aproximados, con `factor_modelo` tomado de `ModelSpec` y `×(1 + 0.3)` de recargo cuando `quality` reduce desde ×4. Los factores iniciales son estimaciones y se calibran en una tarea cronometrando una muestra de 5 s en esta máquina; se registran en el README.

13. **Errores.** `ToolFailed` de realesrgan se captura en `run()` y se relanza con mensaje en español y la sugerencia `python3 enhance.py doctor` (conservando el original como causa); el runner lo registra como fallo del archivo. `ToolMissing` no se captura: sube y aborta. `Cancelled` también sube; el estado de los tramos ya hechos queda intacto.

## Risks / Trade-offs

- **Disco (varios GB por tramo)** → tramos de 10 s (constante) y limpieza al terminar cada uno; el README documenta el pico y cómo reducir `CHUNK_SECONDS`.
- **Velocidad muy baja en iGPU (0.5–3 fps)** → `--dry-run` con estimación calibrada, reanudación por tramo, modelo `fast` por defecto; el README es honesto sobre los tiempos.
- **Memoria de la iGPU insuficiente (fallo o cuelgue de Vulkan)** → tile configurable (`-t`), `-j 1:2:2` por defecto y mensaje con la sugerencia de `doctor`.
- **Reencode por tramo reduce algo de calidad** → CRF 18 por defecto en 10 bits; pérdida pequeña frente al beneficio del modelo.
- **Fronteras de tramo con ±1 cuadro** → cuadros contados por duración y cfr; los tests aceptan ±1 cuadro.
- **Pérdida de cuadros al reanudar un tramo a medias** → se reinicia el tramo completo, nunca se mezclan PNG parciales.
- **`quality` con ×2/×3 es mucho más lento** → se avisa en el plan/estimación y el README.

## Open Questions

- Valores definitivos de los factores de `weight()`: salen de la calibración (tarea 5.x), no cambian el diseño.
