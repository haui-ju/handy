## Decisiones
- Mediciones en TEST.mp4 (invierno + suave), ver `lab/r3-calidad/` y `lab/work/r3/results.txt`: entrada 50 % ~110-117 s, 60 % ~165-175 s, 67 % ~195 s, 75 % ~240 s (sin contar la cuantización INT8 de la primera vez). Se elige 60 %: más nitidez (Laplaciano +13 % en cara) dentro del presupuesto de ~200 s.
- Mezcla: subir el peso de la IA a 60-70 % bajó la nitidez (la IA es más lisa que lanczos): se mantiene 50.
- `cas=0.35` sube la nitidez otro ~13 % sin costo ni halos visibles; `unsharp` descartado por halos.
- FP16 no se ve mejor y tarda ~300 s: se mantiene INT8. Calibrar con 60 cuadros en vez de 14 dio algo más de nitidez pero cuesta ~2 min la primera vez: queda como opción experimental.
- Módulos: `stream.py`, `ai_openvino.py`, `options.py`, `cli.py`, `stages/upscale.py`, `runlog.py`. Sin cambios de contrato salvo la opción nueva en `docs/arquitectura.md`.
