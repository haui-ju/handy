## Decisiones
- Causa raíz: `nlmeans_vulkan` (ffmpeg P1) y la inferencia OpenVINO (python) y VAAPI (PF) usan la misma iGPU Meteor Lake. `journalctl -k` mostró `GPU HANG ... in python3` y `Fence expiration time out` durante las corridas con `sobrio`. Sin ese filtro no hay fallos.
- Vulkan fuera del motor rápido: `stream.graph_for` construye el grafo con `vulkan=False`, así `hardware` queda vacío (ni se inicia el dispositivo Vulkan). Ningún filtro de `filtros/` usa `quitar_bandas`; solo `sobrio` usa `calidad: alta`.
- El `nlmeans_vulkan` con `s=2.05` suaviza mucho más que el `nlmeans` de CPU con el mismo `s` (PSNR contra la fuente 31,9 dB frente a 47 dB; se ve borroso). Se conserva el `s` del esquema y se baja `r` de 7 a 5 en la ruta de CPU del motor rápido (mitad de costo, PSNR igual o mejor). Mediciones en `lab/r4-robusto/NOTAS.md`.
- Reintento: `_attempt` reintenta una vez cualquier `StreamError` no cancelado (además del respaldo existente del encoder por CPU). Antes llama a `engine.recover(generation)`, que recompila el modelo solo si nadie lo hizo ya (dos tramos comparten el motor).
- Vigilante adaptativo: `stall_limit(cap, intervals)` = `cap` hasta tener 10 muestras; luego `clamp(50 x intervalo máximo reciente, 30 s, cap)`. Función pura probada con tiempos falsos.
- `OpenVinoEngine._collect` usa `wait_for(60 s)` y lanza `OpenVinoError` si la GPU no responde, para que el reintento pueda recuperar.
- Se descartó reducir a 1 tramo en paralelo: sin filtros GPU en el motor, 2 tramos siguen siendo lo más rápido.
