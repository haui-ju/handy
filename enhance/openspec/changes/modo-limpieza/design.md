# Design

## Context

Módulo dueño: `enhancer/stages/clean.py` (y sus tests). Implementa el `Stage` de `docs/arquitectura.md`; usa sin cambios `tools.run`, `tools.ffmpeg_progress`, `tools.find`, `encode.video_args/audio_args/mux_args` y `MediaInfo`. No se redefine ningún contrato. El runner ya escribe `dst` como `.part` y lo renombra, y borra el workdir al terminar, así que la etapa solo escribe en `dst` y en `ctx.workdir`. Requisitos en `specs/limpieza-de-video/spec.md`.

## Goals / Non-Goals

**Goals:**
- Constructor de la cadena de filtros como función pura (testeable sin ffmpeg), separado de la ejecución.
- Una sola invocación de ffmpeg por pasada, con todo en un filtergraph.
- Continuar la estabilización a medio archivo.

**Non-Goals:**
- Corrección de color, HDR, escalado, autodetección de preset, encode por hardware, imágenes.
- Verificar vidstab en `doctor` (lo hace `instalacion-y-diagnostico`); aquí solo se detecta el fallo y se orienta al usuario.

## Decisions

1. **Orden de filtros: desentrelazar, denoise, nitidez, (estabilizar).** Desentrelazar primero evita que el denoise mezcle campos; denoise antes de nitidez evita amplificar ruido. Con estabilización la pasada 2 es `vidstabtransform` al inicio de la cadena de limpieza y `unsharp` al final, como pide la arquitectura. Se mantiene la forma `[bwdif] -> denoise -> cas`, y `vidstabtransform` va antes del denoise (el transform interpola y puede reintroducir suavidad que `cas` y `unsharp` recuperan).
2. **Desentrelazado `bwdif=mode=send_frame`** solo si `info.interlaced`: conserva el fps (un cuadro por cuadro) y es de buena calidad. Alternativa: `yadif` (más rápido, algo peor) o `send_field` (duplica fps, contradice "conserva fps").
3. **Denoise por preset: `hqdn3d` (light) vs `nlmeans` (medium/strong).** `hqdn3d` es muy rápido y suficiente para ruido leve. `nlmeans` preserva mejor bordes, pero es mucho más lento. `atadenoise` se descartó: temporal simple, deja fantasmas con movimiento. Valores iniciales: light `hqdn3d=1.5:1.5:6:6` + `cas=0.3`; medium `nlmeans=s=2.0:p=7:r=9` + `cas=0.5`; strong `nlmeans=s=3.5:p=7:r=15` + `cas=0.7`. Son puntos de partida, no contrato: se ajustan en una tarea comparando muestras reales (inspección visual y `ssim` de ffmpeg contra el original como señal de que no se destruye contenido).
4. **Nitidez con `cas` (Contrast Adaptive Sharpening) en vez de `unsharp`.** `cas` limita el halo y apenas realza ruido residual. `unsharp` solo se usa tras estabilizar, donde el remuestreo suaviza de forma uniforme.
5. **Una pasada con filtergraph único (`-vf`)** en lugar de encadenar archivos intermedios: evita encodes intermedios con pérdida y disco extra. Con estabilización son dos pasadas porque `vidstab` lo exige: pasada 1 `vidstabdetect=shakiness=5:result=<workdir>/transforms.trf` con salida nula (`-f null -`); pasada 2 `vidstabtransform=input=...:smoothing=15:zoom=0:optzoom=1` más la cadena y el encode.
6. **Estabilización opt-in.** Recorta/amplía el encuadre (`optzoom`), duplica el tiempo y puede dañar tomas de trípode o paneos. Por defecto apagada.
7. **Reanudación por existencia del `.trf`.** Si el archivo está en el workdir se omite la pasada 1. Riesgo: un `.trf` parcial por cancelación a mitad de la pasada 1. Mitigación: vidstab escribe a un nombre temporal (`transforms.trf.part`) y se renombra al terminar la pasada; solo el nombre final cuenta.
8. **Rotación:** ffmpeg aplica autorotate por defecto al decodificar y limpia el side data; no se añade `transpose` ni se pasa `-noautorotate`. Con `-map_metadata 0` el tag de rotación no debe reaparecer: se verifica con un fixture rotado (`-metadata:s:v rotate`) y se ajusta con `-metadata:s:v:0 rotate=0` si hace falta.
9. **Progreso:** `tools.ffmpeg_progress(duration, cb)` con `-progress pipe:1`; la etapa mapea la fracción: sin estabilizar 0–1; con estabilizar pasada 1 `f*0.4` ("analizando movimiento") y pasada 2 `0.4+f*0.6` ("limpiando").
10. **Error de vidstab:** antes de la pasada 1 se consulta `ffmpeg -filters` vía `tools.run` (on_line) buscando `vidstabdetect`; si falta, se lanza un error en español que sugiere `python3 enhance.py doctor`. Se comprueba antes de procesar para no dejar `dst`.
11. **`weight()`:** `duration × (w×h / 1920×1080) × factor_preset × (2 si stabilize)`, con factores iniciales light 0.5, medium 3, strong 6 (segundos de CPU por segundo de video a 1080p). Constantes nombradas en un solo lugar y ajustables tras medir.
12. **Estructura:** `build_filters(info, options, *, trf=None, pass_=...)` pura; `CleanStage` con `skip_reason/output_suffix/weight/run` delgados que arman comandos y llaman `tools.run`.

## Risks / Trade-offs

- [`nlmeans` es lento en 4K largos] → `weight()` lo refleja para que `--dry-run` avise; `light` es la salida rápida; se documenta en el README que `strong` en 4K puede tardar muchas veces la duración del video; el progreso y la reanudación (Ctrl+C) lo hacen tolerable.
- [Valores de filtro mal calibrados (efecto plástico o ruido residual)] → tarea explícita de ajuste con muestras reales y `ssim`; los valores viven en una tabla fácil de cambiar.
- [Doble rotación con metadatos] → test de integración con fixture rotado.
- [`.trf` obsoleto si cambian las opciones] → el fingerprint del runner descarta el workdir; el `.trf` solo depende del origen.
- [ffmpeg sin vidstab] → detección previa con mensaje accionable (decisión 10).
