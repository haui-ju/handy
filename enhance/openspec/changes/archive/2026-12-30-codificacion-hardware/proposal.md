## Why

El encode final con libx265 (`-preset medium -crf 18`, 10-bit) es el cuello de botella del
modo `clean` y del ensamblado por tramos: unos 6 fps en este laptop. El experimento
`lab/a3-encode/` midió que `hevc_vaapi` en la GPU Intel (Arrow Lake, iHD) con
`-rc_mode CQP -qp 22 -compression_level 1` da la misma calidad (VMAF 97,03 contra 97,13)
con ~18 % menos tamaño a ~140 fps. QSV y AV1 salieron peor por tamaño.

## What Changes

- Opción nueva `--codificador auto|hw|cpu` (por defecto `auto`): hardware (`hevc_vaapi`) si
  está disponible y funciona; si no, libx265 como hasta ahora.
- `--crf` sigue siendo la perilla de calidad: en hardware se traduce a `qp = crf + 4`
  (crf 18 → qp 22), monótona y acotada a 51.
- `enhancer/encode.py` entrega los argumentos de ambos codificadores, incluido el
  dispositivo VAAPI y el `format=p010le,hwupload` al final de la cadena de filtros.
- Comprobación de disponibilidad una vez por corrida (encode de prueba mínimo, en caché) y
  fila nueva "Codificación por hardware" en `doctor`.
- Si un encode por hardware falla, se repite con CPU y se deja una nota; el resto de la
  corrida sigue en CPU.
- El log (cabecera) y el resumen final muestran el codificador usado.
- La huella (`fingerprint`) incluye el codificador efectivo.

## Capabilities

### New Capabilities
- `codificacion-hardware`: elección del codificador de video final (hardware o CPU),
  correspondencia de calidad, disponibilidad y respaldo automático.

### Modified Capabilities

Ninguna a nivel de spec; `encode.py`, `options.py`, `cli.py`, `doctor.py`, `runlog.py`,
`frames.py` y las etapas se ajustan para consumir el codificador (ver design).

## Impact

- Código: `enhancer/encode.py`, `options.py`, `cli.py`, `doctor.py`, `runlog.py`,
  `runner.py`, `frames.py`, `stages/clean.py`, `stages/filter.py`, `stages/base.py`.
- Resultados anteriores hechos con CPU se invalidan al pasar `auto` a hardware (huella nueva).
- Depende de: nada pendiente; las etapas actuales ya existen. Puede correr en paralelo con
  cambios que no toquen `encode.py`.

## Fuera de alcance

- Codificadores QSV (`hevc_qsv`) y AV1 (medidos peores por tamaño).
- El video de las vistas previas y del editor (libx264) y la copia de flujos en el concat final.
- Cambiar el audio o los metadatos.
- Hardware de otros fabricantes (NVENC, AMF): solo VAAPI.
