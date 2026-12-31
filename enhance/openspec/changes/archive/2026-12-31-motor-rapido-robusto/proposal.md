## Why
Con `--filtro sobrio` (reducción de ruido `calidad: alta` = `nlmeans_vulkan`) el motor rápido falló dos veces: un "Abort" del runtime de cómputo de Intel y luego el vigilante de 120 s. En el kernel quedó `i915: GPU HANG ... in python3` y `Fence expiration time out`: el filtro Vulkan del ffmpeg de CPU y OpenVINO comparten la misma iGPU y se pisan. Además cada tramo tardaba ~136 s (3,3 cuadros/s) frente a ~50 s sin el filtro, y un fallo puntual tiraba todo el archivo.

## What Changes
- En el motor rápido ningún filtro usa Vulkan: `nlmeans_vulkan` y `libplacebo deband` pasan a sus equivalentes de CPU (`nlmeans` con ventana de búsqueda `r=5`, `deband`); la iGPU queda para OpenVINO y VAAPI.
- Un tramo que falla (inferencia, ffmpeg, vigilante) se reintenta una vez automáticamente; antes del reintento el motor OpenVINO recompila el modelo en la GPU.
- La espera de cada cuadro de inferencia tiene tope (la GPU colgada ya no bloquea para siempre).
- El vigilante de avance es adaptativo: tras unos cuadros usa un múltiplo del intervalo medido (mínimo 30 s, máximo los 120 s fijos o `ENHANCE_STALL_SECONDS`).
- Meta: `sobrio` completo sobre TEST.mp4 en ≤ 300 s en una máquina razonablemente quieta.

Fuera de alcance: cambiar los demás motores (`--mode` clásico sigue usando Vulkan si existe), nuevos modelos. No corre en paralelo con otros changes que toquen `stream.py`.
