# A4 – Arquitectura de pipeline end-to-end (streaming, sin PNG)

Máquina: Arrow Lake, iGPU Vulkan/VAAPI, 14 núcleos. Clip: TEST.mp4 (592x1280, 30 fps, 1684 fr, 56 s).
Otros agentes usaron la GPU a la vez: los tiempos son el mejor de 2, aun así con ruido (±30 %).
Datos crudos: `results.tsv`; scripts: `bench.py`, `pipes.sh`.

## 1. Línea base (proyecto actual, `--preset light --filtro invierno --estabilizar suave`)
6 m 47 s (estimado 2m11). `limpiar` 6m20 (93 %), analizar 26 s. Todo CPU 16-bit + PNG + x265.

## 2. Hallazgos medidos (56 s completos salvo indicación)
| Etapa | Tiempo | Notas |
|---|---|---|
| decode solo | ~2 s | irrelevante |
| vidstabdetect (shakiness 5, acc 15) | 5-15 s | 1 vez por video |
| vidstabtransform bicubic optzoom | 24 s (68 s con carga) | monohilo, 70 fps |
| vidstabtransform bilinear | 8.5 s | 3x más rápido |
| hqdn3d | ~2 s | barato |
| cadena `invierno` en CPU 16-bit (puntual) | ~32 s (5.7 s/300 fr) | exposure/temp/curves/eq/vibrance/huesat/colorbalance |
| **misma parte puntual como HALD CLUT + `haldclut=tetrahedral`** | **~5 s (0.9 s/300 fr)** | 6x más rápido, ver 3 |
| unsharp + cas (CPU) | ~14 s | |
| libplacebo ewa_lanczossharp 592x1280→1080x2336 (Vulkan) | ~30 s (5.8 s/300 fr) | bicubic: 1.9 s/300 fr |
| hevc_vaapi main10 1080x2336 | ~5 s (~300 fps) | x265 veryfast: 14 s/300 fr |
| Zero-copy Vulkan→VAAPI (`hwmap`) | NO funciona | "DRM format not supported by VAAPI" (nv12/p010/yuv420p10) |

Hay que hacer `hwdownload,format=p010le,hwupload=derive_device=vaapi` tras libplacebo; el coste es pequeño (el resultado "plain" ya incluye esto).

### Pipeline completo en UN solo grafo ffmpeg (sin PNG, sin intermedios), 56 s de video
decode → hqdn3d → [vidstabtransform] → gbrp16 → haldclut → yuv420p → hwupload → libplacebo(upscaler) → hwdownload → hwupload(vaapi) → hevc_vaapi 10-bit → audio copy
| Variante | Total |
|---|---|
| solo upscale+encode (plain) | 32 s |
| + filtro (hqdn3d + LUT) | 42 s |
| + filtro + stab bilinear | 51 s |
| + filtro + stab bicubic | 68 s |
| + filtro + stab bicubic, **dividido en 2 procesos con pipe** (CPU | GPU) | **36-38 s** |
| vidstabdetect previo | +5 s |
La suma de etapas CPU es serial dentro de un grafo ffmpeg; separar "CPU: decode+stab+LUT" de "GPU: upscale+encode" con un pipe rawvideo yuv420p10le solapa ambas (1.9x). Total con todo ≈ 40-45 s para 56 s de video: unas 10x menos que la línea base de 6m47 (que ni siquiera escala a 1080p).

### Overhead del pipe (cat en medio, 56 s)
| Frame | extra vs sin pipe |
|---|---|
| 592x1280 yuv420p10le 30 fps | +1.1 s (~1500 fps) |
| 592x1280 rgb24 30 fps | +1.2 s |
| 1080x2336 rgb24 30 fps (1684 fr, 12.6 GB) | +3.5 s (~480 fps) |
| 1080x2336 rgb24 60 fps (3368 fr, 25 GB) | +7.4 s |
Conclusión: el pipe es despreciable frente a cualquier IA (<10 fps). Un proceso IA que lea/escriba raw por stdin/stdout NO es el cuello de botella. (`rife-ncnn-vulkan` y `realesrgan-ncnn-vulkan` solo aceptan directorios, no pipes: eso obliga a PNG/tmpfs o a un wrapper propio.)

## 3. Cadena de color = LUT (clave)
La parte puntual del filtro (exposure, colortemperature, colorbalance, curves, eq, vibrance, huesaturation) se hornea una vez:
`ffmpeg -f lavfi -i haldclutsrc=level=8 -frames:v 1 -vf "format=gbrp16le,<cadena puntual>,format=rgb48le" grade_hald.png`
y luego `[v][hald]haldclut=interp=tetrahedral`. Lo espacial/temporal (deflicker, hqdn3d, unsharp, cas, deband, grano) se queda como filtros. Nota: `colorlevels`/WB auto medidos son puntuales también y entran al LUT (el LUT se calcula tras `measure`). Verificación visual del LUT vs cadena original pendiente (no comparé PSNR; la idea es exacta salvo cuantización a 17^3/level 8 → usar level 10 si hay banding).

## 4. RIFE: dónde colocarlo (10 s = 300 fr → 600)
| Config | Tiempo |
|---|---|
| rife-v4.6, 592x1280, -j 2:2:2 | 85 s (mejor), 121 s |
| rife-v4.6, 592x1280, -j 4:4:4 | 91 s |
| rife-v4.6, 592x1280, -j 1:1:2 | 121 s |
| rife-v4.6, 1080x2336, -j 2:2:2 | 306 s, 317 s |
| Orden A: RIFE@592 (85 s) + upscale shader+enc a 60 fps (11.6 s) | ~97 s |
| Orden B: upscale → RIFE@1080 | ~320 s |
**Interpolar ANTES de escalar (orden A) es 3.3x más barato** (RIFE escala ~con píxeles: 3.6x). Pero RIFE a ~3.5 fr nuevos/s hace que 56 s → 60 fps cueste ~8-10 min: **por sí solo rompe el presupuesto de 5 min**. Alternativas medidas: `minterpolate mci` 76 s/10 s (CPU, peor calidad, también lento), `framerate` 0.2 s (mezcla, barato, con ghosting). RIFE carga CPU ~150 % → probablemente PNG I/O + GPU compartida; revisar si RIFE se puede ejecutar con PNG en /dev/shm y un wrapper que lea 2 frames y escriba raw. Recomendación: 60 fps solo opcional (o limitar a tramos), o evaluar otro modelo rápido (rife-v4.6 con -u desactivado; modelos "lite"/ncnn de IFRNet) a otro agente.

## 5. Arquitectura propuesta
```
 src ──► [P0 analisis, 1 vez]  vidstabdetect (5-15 s) + measure (WB/niveles) + hornear hald.png
          │
          ▼
 ┌──────── P1 (CPU, N hilos) ─────────────┐  pipe rawvideo   ┌────────── P2 (GPU) ────────────┐
 │ decode → hqdn3d → vidstabtransform →   │  yuv420p10le     │ [IA opcional: RIFE a 592 / ESRGAN│
 │ gbrp16 → haldclut → (unsharp/cas)      │ ───────────────► │  vía wrapper stdin/stdout]       │
 └────────────────────────────────────────┘                  │ hwupload → libplacebo(shader) →  │
                                                             │ hwdownload → hwupload(vaapi) →   │
                                                             │ hevc_vaapi 10-bit  + audio copy  │
                                                             └──────────────────────────────────┘
```
- Sin PNG, sin encodes intermedios, sin concat (un único mux final). Reanudación: opcional por segmentos de 60 s si se quiere (mantener `chunks.py` pero con salida de segmento HEVC en vez de PNG→x265→PNG).
- `custom_shader_path=<glsl>` se pasa a libplacebo (ranura enchufable del upscaler). Si el ganador es una IA ncnn (solo directorios), P2 usa tmpfs (/dev/shm): ffmpeg escribe PNG/bmp por lotes, ncnn procesa, ffmpeg lee: aún sin disco.
- Estabilización: bilinear si hace falta velocidad (8.5 s vs 24 s), o 4 procesos por segmentos con margen (4x14 s paralelos: 9.8 s en total).
- Si se corre en un solo grafo (sin IA): 42-68 s; con el split P1|P2: 36-38 s.

## 6. Mapeo al código (futuros cambios OpenSpec)
1. `enhancer/grading/`: nueva `build_lut(grade, measured) -> hald.png` (aplica `build_pre`+parte puntual a `haldclutsrc`) y `build_graph(..., lut=True)` que emite `haldclut` en lugar de la cadena puntual; separar `spatial` vs `pointwise` en `mapping.py`.
2. `enhancer/stabilize.py`: `transform_filter(..., interpol=)` configurable; mantener `analyze` (ya cacheado); posible paralelización por segmentos.
3. Nuevo `enhancer/stream.py` (pipeline): arma los 2 comandos ffmpeg (P1|P2), `-init_hw_device vaapi=va:/dev/dri/renderD128 -init_hw_device vulkan=vk@va -filter_hw_device vk`, libplacebo + `custom_shader_path`, `hevc_vaapi`; detección de capacidades en `doctor.py` (libplacebo, vaapi, hald).
4. `enhancer/chunks.py`/`pipeline`: el modo "limpio/shader" deja de usar chunks de PNG; el modo `ai` conserva chunks pero con RIFE antes de escalar.
5. `enhancer/upscale.py`/`interpolate`: orden RIFE → escala (no al revés), config `-j` calibrada (`calibration.py`).
6. `encode`: perfil `hevc_vaapi` (10-bit, `-b:v`/`-global_quality`), fallback x265.
