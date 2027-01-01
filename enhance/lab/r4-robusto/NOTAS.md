# r4-robusto (change motor-rapido-robusto)

Sin instalaciones nuevas.

## Causa raíz
- Solo `sobrio` usa `calidad: alta` (`nlmeans_vulkan`); ningún filtro de `filtros/` usa `quitar_bandas` (libplacebo). Los otros 23 nunca tocan Vulkan.
- `journalctl -k` (corridas previas con sobrio): `i915 ... GPU HANG: ecode 12:10:85def5fa, in python3` (10:08:48, "context reset due to GPU hang") y `Fence expiration time out i915-0000:00:02.0:python3` (09:42, 10:12). El proceso colgado es el python con OpenVINO: `nlmeans_vulkan` (ffmpeg P1), OpenVINO y VAAPI comparten la iGPU Meteor Lake.
- Mi reproducción (`lab/work/r4/repro1.out`, load average ~7 con apps del usuario): no abortó esta vez (intermitente) pero tardó 4m22 con 3,3 cuadros/s por tramo (136 s por tramo frente a ~50 s sin el filtro): la iGPU compartida frena la IA.

## Calidad de `nlmeans_vulkan` vs `nlmeans` CPU (5 s, TEST.mp4, s=2.05 p=3)
PSNR contra la fuente: vulkan r=7 31,9 dB (muy borroso, ver `lab/work/r4/strip.png`); CPU r=7 47,4 dB; CPU r=5 48,6 dB; hqdn3d 47,1 dB. El `s` del esquema significa cosas distintas: el de Vulkan suaviza mucho más. Se conserva el `s` y se usa `r=5`.
Costo CPU (5 s, 150 cuadros, 14 hilos, máquina ocupada): r=7 9,9 s; r=5 4,9 s; hqdn3d 0,4 s.

## Resultados
- `sobrio` completo, estabilizar suave: antes 262 s (4m22, load ~7); ahora 197 s (3m17, load 2,5-4,7). Sin `GPU HANG` ni `Fence` en el kernel después. (Hecho también con la meta ≤ 300 s.)
- 24 filtros, corte de 5 s (`lab/work/r4/filters.txt`): todos rc=0, ningún comando con vulkan/libplacebo, 15,3 a 17,6 s cada uno (incluye arranque de Python, medición y carga del modelo); sobrio 17,1 s.
