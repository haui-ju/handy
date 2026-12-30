## Why

Real-ESRGAN corre con valores fijos (`-j 1:2:2 -t 0`) que nadie midió en esta GPU: el log real
de `video_2026-12-29_21-19-00` dio ~1.15 fps sobre un 576x1024 → x2. Además la estimación de
tiempo usa constantes calibradas con la máquina ocupada: estimó 1972 s y la corrida real tardó
744 s (relación 0.38). Hace falta medir la GPU de verdad, usar la mejor configuración y que
las estimaciones aprendan de cada corrida.

## What Changes

- Nuevo subcomando `enhance.py benchmark [video]`: mide Real-ESRGAN (y RIFE si está instalado)
  con distintos tamaños de tile (`-t`) y distribuciones de hilos (`-j`) sobre cuadros reales,
  muestra los fps por configuración en una tabla y guarda la mejor en un archivo de calibración.
- Las etapas `upscale` e `interpolate` leen esa configuración si existe; si no, usan los
  valores actuales.
- Después de cada etapa real se guarda la velocidad medida por (etapa, modelo, escala,
  megapíxeles); `weight()` y el ETA la usan la próxima vez, con las constantes actuales como
  respaldo.
- El plan de `--dry-run` indica si la estimación está calibrada o es la de por defecto.
- `doctor` muestra si hay calibración y su fecha.

## Capabilities

### New Capabilities
- `ajuste-de-gpu`: benchmark, archivo de calibración, configuración elegida y aprendizaje de velocidades.

### Modified Capabilities
- `escalado-con-ia`: lee tile e hilos de la calibración; la estimación de costo usa la velocidad medida.
- `interpolacion-de-cuadros`: lee los hilos de la calibración; la estimación usa la velocidad medida.
- `procesamiento-por-lotes`: el plan de `--dry-run` indica si la estimación está calibrada.
- `diagnostico`: una fila informa la calibración y su fecha.
- `linea-de-comandos`: subcomando `benchmark`.

## Impact

- Módulos propios: `enhancer/calibration.py`, `enhancer/benchmark.py`, `enhancer/stages/upscale.py`
  y `interpolate.py` (solo lectura de configuración, registro de velocidad y `weight()`),
  `enhancer/doctor.py`.
- Ganchos mínimos en módulos de otros changes: `cli.py` (subcomando `benchmark`) y `runner.py`
  (una línea en el dry-run para la nota de calibración). `tests/conftest.py` aísla el archivo de calibración.
- Fuera de alcance: cambiar los modelos o el algoritmo de ESRGAN/RIFE, elegir GPU entre varias,
  ajustar ffmpeg/x265, calibrar el modo `clean`, y cambiar `EtaEstimator` (sigue corrigiendo por la
  relación real/estimado de la corrida).
- Independiente de `resumen-y-log` y del editor; puede correr en paralelo.
