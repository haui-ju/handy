# Camino B, vuelta 1: tubería en streaming (TEST.mp4 completo, 1684 cuadros)

`run.py`: vidstabdetect (1 pasada) -> ffmpeg P1 (decode, vidstabtransform, grade completo a resolución fuente, split) ->
(a) escala a 296x640 -> OpenVINO GPU INT8 x4 (pre/post-proceso u8 dentro del modelo) y (b) fuente yuv420p10le ->
ffmpeg final (lanczos de (b) mezclado con la IA con `blend` al peso w) -> hevc_vaapi main10 qp22 + audio copiado.
Sin PNG ni intermedios. La fuente (b) se reenvía por Python (cola de 48 cuadros): reenviar por fifo/pipe directo se
bloqueaba (el ffmpeg final sondea las entradas en orden).
Salidas en `lab/work/b/out/`, logs en `lab/work/b/*.log`, datos crudos en `results.jsonl`.

| Config | Total s | fps (etapa principal) | Notas de calidad |
|---|---|---|---|
| c1 sin IA, sin filtro, sin estab (lanczos + vaapi) | 29.9 | 56 | referencia: solo escalado |
| c2 IA INT8 w0.5, sin filtro, sin estab | 151.6 | 11.1 | limpia, nítida, natural; sin cara de máscara |
| c3 invierno + suave, IA w0.5 | 194.5 (21 s detect + 173) | 9.8 | frío, negros profundos; zoom 0,83 %. GPU compartida con otro agente |
| c4 invierno + normal | 174.8 + 21 detect = ~196 | 9.8 | zoom 1,3 %; mismo aspecto; mismo tiempo |
| c5 sobrio + suave (nlmeans CPU) | 239 + 21 = ~260 | 7.1 | desaturado, contrastado, limpio de ruido; límite en CPU (P1) |
| c6 FP16 media res, invierno + suave | 252 + 21 = ~273 | 6.7 | sin diferencia visible frente a INT8; mas lento |
| c7 invierno + suave, w0.7 | 120 + 21 = ~141 | 14.0 | GPU libre en ese momento; algo más de IA (más suave en caras) |
| c8 post en alta resolución (POST tras la mezcla) | >400 (abortado a 3,7 fps) | 3,7 | misma calidad, 2,5x más lento: el grade a 3 MP en CPU no sirve |
| c9 salida 1080x2336, invierno + suave | 131 + 21 = ~152 | 13.0 | 55 MB; algo menos nítida |
| d1 invierno + suave, vidstab bilinear | 107 + 21 = ~128 | 15.7 | igual que bicúbico a ojo |
| d2 repetición de d1 | 124 + 21 = ~145 | 13.6 | ruido por GPU/CPU compartidas |
| d3 sobrio + suave, bilinear | 208 + 21 = ~229 | 8.1 | límite: nlmeans en CPU |

(Los c4–c9 reutilizaron el análisis de movimiento en caché; se suman 21 s de vidstabdetect, medido en c3. `suave` y `normal` comparten el análisis.)
Verificado con ffprobe en todas: 1684 cuadros, hevc main10 yuv420p10le, audio aac, 1184x2560 (c9 1080x2336).
Mezcla: la hice en ffmpeg (`blend` en gbrp 8 bit tras lanczos). No probé la mezcla en numpy: el ffmpeg final no fue el límite (write_block ~16 s en total).

## Calidad (mirada a ojo)
Crops en `lab/work/b/cmp/`: `final_28.png`, `final_45.png` (lanczos | híbrido sin filtro | invierno+estab | sobrio+estab),
`face_28.png` (lanczos | Real-ESRGAN ncnn completo | híbrido | invierno), `c*_cara_*.png`, `c*_full_*.png`.
- Híbrido 50 %: mucho más natural que la IA completa (que da cara de máscara, bloques en gafas/boca); más nítido que lanczos, sin cera.
- Filtros: invierno frío con negros profundos; sobrio apagado y contrastado (algunos negros aplastados). Colores coherentes con el filtro.
- Estabilización: sin saltos visibles; zoom 0,8 % (suave), 1,3 % (normal). Sin bordes.
- Un poco de blandura en caras lejanas (INT8 + entrada a media resolución): límite del modelo.

## Qué limita ahora
1. Con invierno: la GPU (IA INT8 ~10–16 fps según contención; con la GPU libre llega a ~16) y el P1 de CPU (~14 fps con bicúbico).
2. Con sobrio: nlmeans en CPU (7–8 fps), P1 al 270 % de CPU.
3. vidstabdetect 21 s en serie antes de todo.
4. El grade POST a 3 MP en CPU (c8) es inviable: hacerlo todo a resolución fuente.

## Siguientes pasos
- (Mensaje del coordinador, A4) hornear la parte puntual del filtro en un HALD CLUT con `haldclut=interp=tetrahedral`
  (~6x menos CPU), dejando hqdn3d/unsharp/cas como filtros; vidstab `bilinear` ya medido aquí (menos CPU, igual a ojo).
  No hizo falta para invierno (ya < 300 s: ~130–200 s), pero sí ayudaría a sobrio (~230–260 s).
- Separar en 2 procesos (CPU | GPU) ya es lo que hace esta tubería (P1 CPU, IA y vaapi aparte); para sobrio, repartir P1 en 2 tramos de tiempo en paralelo.
- Solapar vidstabdetect con la decodificación o analizarlo a media resolución (escalando el .trf) para ahorrar ~15 s.
- Para más calidad: probar w0.4 o IA solo en regiones con detalle; re-cuantizar INT8 con calibración de este video.
