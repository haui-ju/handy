# Optimización de velocidad: informe

Objetivo: mejorar `/home/fer/Downloads/TEST.mp4` (592x1280, 30 fps, 56 s, 1684 cuadros) en 5 minutos o menos, con alta calidad, con filtro y con estabilización. 60 fps si cabe y si aporta.

Presupuesto: hasta 10 caminos y hasta 20 vueltas por camino.

## Caminos

| # | Camino | Estado | Mejor tiempo (TEST.mp4) | Calidad |
|---|---|---|---|---|
| A1 | Shaders de GPU (FSRCNNX, RAVU, ArtCNN) con libplacebo | ✅ medido: respaldo | escalado de 30 a 65 s | casi igual a lanczos: no quita bloques ni agrega detalle |
| A2 | OpenVINO en la iGPU (Real-ESRGAN) | ✅ **camino principal** | **157 s** (media resolución, INT8, con decodificación y hevc_vaapi) | más limpio que bicúbico y menos plástico que la IA completa; algo más suave que ncnn |
| A3 | Codificación por hardware (VAAPI/QSV) | ✅ elegido | encode 30 fps: ~12–35 s (antes ~290 s con x265) | hevc_vaapi CQP qp22: VMAF 97.03 vs 97.13 de x265 medium crf18 |
| A4 | Cadena fusionada en una sola pasada | ✅ medido | sin IA: 36–38 s (2 procesos) frente a 6m47s del proyecto actual | igual (falta comparar el LUT horneado contra la cadena en vivo) |
| A5 | Híbridos de IA y valor de los 60 fps | ✅ medido | IA al 50 % + mezcla: ~8 min (GPU libre); IA completa ~34 min | mezcla 50 % IA + lanczos: la mejor (sin caras de máscara) |

## Vueltas

(Se completa en cada vuelta: qué se cambió, comando, tiempo total, reparto del log y decisión.)

### Fase A (2026-12-30, de madrugada)

Se lanzaron 5 agentes en paralelo para medir cada camino con TEST.mp4 sin tocar el código del proyecto (carpetas `lab/a1-*` a `lab/a5-*`). Comparten la GPU, así que cada medición se repite y se toma la más rápida.

**A3 (codificación):** `hevc_vaapi -profile:v main10 -rc_mode CQP -qp 22 -compression_level 1` iguala a x265 medium crf18 (VMAF 97,0 frente a 97,1; un 18 % más chico) a unos 140 fps frente a 6 fps. Con frames por tubería (yuv420p10le) va a unos 47 fps, suficiente. QSV y AV1 dieron menos calidad por tamaño. Detalles en `lab/a3-encode/`.

**A5 (híbridos y 60 fps):**
- La IA completa da caras de "máscara" (revisado a ojo en `lab/a5-hibridos/cmp_blend_face.png`). **Mezclar 50 % IA con un escalado lanczos** se ve mejor que la IA sola.
- IA sobre una entrada al 50 % y luego escalada a 1080: unas 3 veces más barata, más limpia y menos plástica, aunque algo más suave.
- IA cada 2 o 3 cuadros: parpadeo, descartado. Quitar ruido antes de la IA empeora la cara: descartado.
- **60 fps: no vale la pena en este clip.** La diferencia media entre cuadros es 2,5/255 (poco movimiento) y cuesta unos 9 min a la resolución original y unos 28 min a 1080. Queda como opción, aplicada antes de escalar.
- Ninguna variante con ncnn llega sola a 5 min: hace falta un motor más rápido (A1 shaders / A2 OpenVINO).

**A1 (shaders):** funcionan con `libplacebo:custom_shader_path` y son rápidos (RAVU-lite de 30 a 65 fps), pero en video real se ven casi como lanczos (PSNR de 46 a 49 dB contra lanczos). ArtCNN es el más limpio, pero va a 1–2 fps: inútil. Sirven como escalado base o de respaldo. El cuello de botella con filtro son los filtros de CPU (`invierno` de 13 a 30 fps; `sobrio`, con nlmeans, de 4 a 6 fps).

**A2 (OpenVINO):** la red SRVGGNetCompact (realesr-animevideov3) se construyó como grafo de OpenVINO desde los pesos oficiales.
- Resolución completa ×2: FP16 de 1,4 a 1,8 fps; INT8 de 2,0 a 2,4 fps (12 a 14 min). Insuficiente.
- **Entrada a media resolución (296x640) con el modelo ×4 (salida 1184x2560):** FP16 a 5 fps e INT8 a 9,3 fps.
- La **tubería real** (decodificar, OpenVINO en la GPU y hevc_vaapi, con audio) procesó TEST.mp4 completo en **157 s**.
- La NPU va a 0,4 fps: no sirve. Se instalaron `intel-npu-driver` e `intel-npu-compiler`.

## Decisión tras la fase A

Camino principal **B = A2 + A5 + A3 + A4**: OpenVINO a media resolución (INT8 o FP16) + mezcla con un escalado del original (contra el aspecto plástico) + filtro antes y después + estabilización + hevc_vaapi, en una sola tubería de streaming sin PNG. 60 fps queda fuera del objetivo (A5: no aporta en este clip).

### Vuelta 0: codificación por hardware integrada al proyecto (commit 71c22fd)

`--codificador auto|hw|cpu`. TEST.mp4 con `--preset light --filtro invierno`: CPU 1m36s, hardware 1m07s; VMAF de hardware contra CPU 96,9; un 18 % más chico. En modo clean el límite son los filtros de CPU, no el codificador.

**A4 (cadena fusionada):** el proyecto actual en modo clean light + `invierno` + `--estabilizar suave` tarda **6m47s** en TEST.mp4 (93 % en "limpiar"). Costos por etapa en el clip:
- Estabilización: bicúbica 24 s, bilineal 8,5 s.
- Filtro de color puntual en CPU a 16 bits: unos 32 s. **Horneado en un HALD CLUT con `haldclut=tetrahedral`: unos 5 s.**
- libplacebo ewa_lanczossharp: unos 30 s. hevc_vaapi: unos 5 s.
- Con 2 procesos y una tubería (CPU: decodificar, estabilizar y LUT | GPU: escalar y codificar): **36–38 s en total sin IA**.
- RIFE: a 592x1280, 300 cuadros pasan a 600 en 85–121 s; interpolar antes de escalar es 3,3 veces más barato. Aun así, 60 fps cuesta de 8 a 10 min para el clip.
- Diseño propuesto en `lab/a4-pipeline/DISENO.md`.

### Vuelta 1 (en curso)
- Camino B (prototipo en lab): tubería OpenVINO completa con filtro y estabilización.
- Proyecto: change `filtro-lut` (filtro puntual horneado en LUT), útil para todos los modos.

### Vuelta 1, camino B: resultados (prototipo `lab/b-pipeline/run.py`, TEST.mp4 completo, salida 1184x2560 HEVC 10 bits, 1684 cuadros, con audio)

| Corrida | Filtro | Estabilización | Modelo | Mezcla de IA | Total |
|---|---|---|---|---|---|
| c1 | — | — | sin IA | — | 30 s |
| c2 | — | — | INT8 | 0,5 | 152 s |
| c3 | invierno | suave | INT8 | 0,5 | **194 s** |
| c4 | invierno | normal | INT8 | 0,5 | **175 s** |
| c5 | sobrio | suave | INT8 | 0,5 | **239 s** |
| c6 | invierno | suave | FP16 | 0,5 | 252 s |
| c7 | invierno | suave | INT8 | 0,7 | 120 s (GPU más libre) |

**Objetivo de ≤ 5 min cumplido en el prototipo**, con filtro y estabilización. Calidad revisada a ojo (`lab/work/orq/cmp.png`: original escalado, c3, c7): más limpio y nítido que el original, sin caras de cera.

Incidente: la corrida c8 y un `pytest` de otro agente se colgaron unas 2 horas (bloqueo de la tubería en c8). Se mataron a las 08:20 y los agentes siguieron.

**Cierre de la vuelta 1 (informe del agente):** con `vidstab interpol=bilinear` la mejor configuración (invierno + suave + INT8 a media resolución + mezcla 0,5 + hevc_vaapi) tarda **128–145 s** (21 s de análisis de estabilización + unos 110 s del proceso principal). Lecciones:
- Aplicar todo el filtro a la resolución original, antes de dividir. Filtrar después de la mezcla, a 3 MP, va a 3,7 fps: inviable.
- La mezcla se hace en ffmpeg (`blend`).
- Una fifo para la rama de la fuente se bloqueó; se reenvía desde Python con una cola de 48 cuadros.
- FP16 es 1,5 veces más lento que INT8 y no se ve mejor.
- Con `sobrio`, el límite es nlmeans en CPU (7–8 fps).
Recortes de comparación en `lab/work/b/cmp/`.

### Vuelta 2 (en curso): change `motor-rapido` en el proyecto

### Vuelta 1b: change `filtro-lut` en el proyecto (commit d797025)
- La parte puntual del filtro se hornea en un HALD CLUT de 16 bits (generado con numpy; `haldclutsrc` es de 8 bits). Frente a la cadena en vivo: PSNR de 42 a 49 dB en los 23 filtros.
- TEST.mp4 en modo clean con `invierno`: 2m15s → 1m13s, con la máquina cargada por otros agentes.
- Se corrigió un error de ffmpeg: `haldclut` intercambia rojo y azul en formatos `gbrp*`. Afectaba a los filtros con película; ahora el LUT se aplica en `rgb48le`.

### Vuelta 2: verificación con el comando real del proyecto (orquestador)
- `uv run enhance.py /home/fer/Downloads/TEST.mp4 <salida> --mode ai --filtro invierno --estabilizar suave --log`
- **Con salida por ruta absoluta: 168 s (2:48)** ✅, con otro agente usando la máquina. La IA ocupa el 95 % del tiempo. Salida: 1184x2560, 1684 cuadros, HEVC Main10 y audio.
- **Con salida por ruta relativa: falla en 11 s** ❌ (`ffmpeg (PF)` no encuentra `part_0.part.mp4`, porque el proceso hijo corre en otra carpeta). Se devolvió al agente para corregirlo, con un test de regresión.
- Calidad (`lab/work/orq/cmp45.png`): sin bloques de compresión y con el tono del filtro, sin bordes de estabilización. Ganancia de detalle moderada por la IA a media resolución.
- Siguiente (vuelta 3): usar el margen de tiempo (unos 130 s) para subir la calidad: IA con entrada al 60–70 % de resolución, nitidez final en la GPU, mezcla de 0,6.

### Vuelta 2: cierre (commit 53482ca)
- Corregido el error de rutas relativas, con test de regresión.
- **Verificación del orquestador, máquina libre, salida por ruta relativa: 114 s (1:54)** ✅. IA 105,6 s (92,6 %), análisis de estabilización 7 s. Suite completa en verde.
- Proyección con este motor: 10 min de video en unos 20–30 min; 30 min de video en unos 1–1,5 h.

### Vuelta 3 (en curso): change `motor-rapido-calidad`
Usar el margen de unos 180 s para subir la calidad: resolución de entrada de la IA (0,5–0,75), peso de la mezcla, nitidez final barata, calibración INT8 frente a FP16. Objetivo: quedarse en unos 200 s o menos con la máquina libre.

### Vuelta 3: más calidad dentro del tiempo (commit 706f7fe)

| Variante | s (máquina cargada) | Nitidez cara/ropa/fondo | Parpadeo |
|---|---|---|---|
| sin IA (lanczos) | 44 | 59/74/59 | 1,093 |
| entrada 50 (anterior) | 108–117 | 66/82/74 | 1,087 |
| entrada 60 | 165–175 | 75/91/83 | 1,067 |
| entrada 67 | 195 | 82/101/90 | 1,063 |
| entrada 75 | 241 | 88/112/99 | 1,058 |
| 60 + mezcla 60/70 | 198 | 68/83 · 63/77 | — (más suave, descartado) |
| **60 + cas 0,35 (elegido)** | 177 | **85/103/94** | 1,080 |
| 60 en FP16 | 300 | 78/92/82 | descartado |

- Verificación del orquestador con los nuevos valores por defecto: **209 s (3:29)**, con carga de 7 a 9 por las aplicaciones del usuario (Teams y un servidor de desarrollo).
- Problema detectado: con `--filtro sobrio` (nlmeans_vulkan en la misma iGPU que OpenVINO) hubo un "Abort" del compute runtime y un bloqueo atrapado por el vigilante. La reanudación lo salvó. → **Vuelta 4: robustez.**

Videos para comparar (de peor a mejor nitidez): `lab/work/r3/{mix0,m70,e50b,m60,e60,fp16,cas,def,cal60,e75}/enhanced/TEST.mp4`.

### Vuelta 4: robustez (commit de cierre)
- Causa: `nlmeans_vulkan` (filtro sobrio) y OpenVINO en la misma iGPU → `i915 GPU HANG`. Ahora el motor rápido filtra en CPU, reintenta un tramo tras recompilar el modelo y usa un vigilante adaptativo.
- Los 24 filtros probados con recortes de 5 s: todos terminan bien (15 a 18 s cada uno).
- `sobrio` en TEST.mp4: 197 s con la máquina tranquila. Verificación del orquestador: 341 s a la prioridad más baja mientras el usuario corría otro proceso pesado; sin cuelgues de GPU; 1684 cuadros, 1184x2560, con audio.

## Resultado final
TEST.mp4 (56 s) con IA + filtro + estabilización: **unos 2 a 3,5 min** según la carga de la máquina (antes: unos 35 min solo de IA). Objetivo de ≤ 5 min cumplido.

## Línea base con modo max (2026-12-31, tras reiniciar)
TEST.mp4 con IA + invierno + estabilización suave, prioridad normal y sin otros procesos: **193 s (3:12)**. IA a 9,1 cuadros/s (2 tramos de 4,5). Ojo: el cargador figuraba desconectado (AC online 0).
