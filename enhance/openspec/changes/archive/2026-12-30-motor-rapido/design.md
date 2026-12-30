## Context

Medidas en `lab/INFORME.md`: la IA completa cuesta ~34 min; la red a media resolución (296x640 → x4 = 1184x2560) en INT8 corre a 9,3 fps en la iGPU y su salida, mezclada al 50 % con un lanczos del original, es más limpia que el original y no tiene aspecto de cera. La tubería real (decodificar, IA, hevc_vaapi) cumple ≤ 300 s con filtro y estabilización. Una corrida del prototipo se colgó 2 h (interbloqueo de tuberías): el diseño debe ser robusto.

## Goals / Non-Goals

**Goals:** TEST.mp4 con `--mode ai --filtro invierno --estabilizar suave` en ≤ 300 s; calidad igual a la del prototipo; reanudar por tramos; nunca colgarse; cancelar mata los hijos.
**Non-Goals:** 60 fps, imágenes, x3/x4, nuevos modelos.

## Decisions

- **Dos procesos ffmpeg y Python en medio.** P1 (CPU): decodifica, estabiliza (`stabilize.plan_chunk/slice_trf/chunk_filter`, como `frames.py`), aplica el filtro completo (pre+post a resolución de la fuente, igual que el prototipo medido) y escribe dos flujos crudos: la entrada de la IA (rgb24, media resolución, por stdout) y la fuente (yuv420p10le, por una tubería extra). PF (GPU): lee la fuente y la salida de la IA, hace `lanczos(fuente)` mezclado con la IA (`blend all_opacity=mezcla`), y codifica con hevc_vaapi (o x265 si no hay hardware). *Alternativa descartada*: mezclar en numpy (el blend de ffmpeg usa varios hilos y es más rápido).
- **Python es el único que une los flujos** (la fuente pasa por una cola acotada porque la IA va retrasada ~20 cuadros respecto a la fuente; conectar las tuberías directo daría interbloqueo cuando se llenan). Capacidad de la cola de fuente (48) mayor que los cuadros en vuelo de la IA; si aun así no hay avance, el perro guardián aborta.
- **Robustez**: un hilo por tubería (lector de la IA, lector de la fuente, escritor de la fuente, escritor de la IA, drenadores de stderr), colas acotadas con `get/put` con tiempo de espera que miran el evento de aborto; cualquier excepción en un hilo activa el aborto y mata a los procesos; el perro guardián vigila (a) cancelación, (b) salida anormal de un proceso, (c) falta de avance en N s (por defecto 120 s). Los procesos corren en su propio grupo de procesos (`start_new_session`), se matan con SIGTERM y luego SIGKILL; el stderr de ffmpeg se acumula y sube en el mensaje de error.
- **Tramos de 15 s**: cada tramo es un par P1+PF que escribe `parts/part_N.mp4` + marcador `.done`; luego `frames.concat` (`-c copy` + audio). Reanudar salta los tramos hechos. Memoria acotada. El costo es el arranque de dos procesos por tramo (~1 s).
- **Entrada de la IA = mitad de la fuente** (par, mín. 16), salida de la red x4 y de la pieza final x2 de la fuente; si el lado largo final supera 3840 o `--scale` ≠ 2, se usa `fast` con aviso. Imágenes: `fast`.
- **Modelo**: los pesos oficiales se leen con un `Unpickler` propio sobre el zip del `.pth` (sin torch). El grafo (conv 3x3 + PReLU, pixel shuffle y suma con el vecino más cercano) se construye con `openvino.opset13`. INT8 con NNCF calibrado con 14 cuadros del propio video, guardado en `vendor/models/openvino/` por tamaño. Sin NNCF se usa FP16 (más lento, aprox. 30 %).
- **Dependencias**: grupo opcional `openvino` (`openvino`, `nncf`) incluido en `default-groups`, de modo que `uv run` y `uv sync` lo traen; `install.sh` lo sincroniza y descarga el `.pth` con SHA-256.
- **Filtro**: se usa `grading.build_share` y `lut.prepare` (API pública) con las funciones de `Share` que asigna `assign_filter`; si el filtro se reparte con una etapa posterior (`--fps`), la etapa `upscale` aplica solo su parte.
- **Huella**: `Options` gana `ia_mix`; la huella incluye `model` y `ia_mix` (solo con `rapido`).
- **Calibración**: clave `upscale|rapido|x2`, megapíxeles de la fuente; se registra al terminar.

## Risks / Trade-offs

- La iGPU se comparte con el codificador y la IA: otras cargas de GPU alargan el tiempo (el informe vio 120–250 s).
- INT8 se calibra por video (la primera vez con un tamaño nuevo tarda; se guarda en caché).
- Si la IA se retrasa más de la capacidad de la cola, el perro guardián aborta con un error claro en lugar de colgarse.
