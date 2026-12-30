## Context

`upscale.py` e `interpolate.py` tienen `GPU_ID`, `THREADS="1:2:2"` y `TILE="0"` fijos, y las
constantes de costo (`ModelSpec.cost`, `COST_PER_MEGAPIXEL_FRAME`) se midieron con la máquina
ocupada. El `EtaEstimator` del runner ya corrige por la relación real/estimado, pero solo
después de terminar un archivo, por lo que con un solo video el ETA inicial es malo.

## Goals / Non-Goals

**Goals:** medir y elegir tile e hilos en esta GPU; estimar con velocidades medidas;
fallback exacto a lo actual si no hay calibración.
**Non-Goals:** ver "Impact" en la propuesta.

## Decisions

1. **Archivo `~/.config/enhance/calibracion.json`** (respeta `XDG_CONFIG_HOME`; la variable
   `ENHANCE_CALIBRATION` lo sustituye, usada por los tests). Alternativa: `vendor/calibracion.json`
   (ya ignorado por git) pero `install.sh` puede reconstruir `vendor/` y se perdería; además la
   calibración es del equipo, no del repo. Un JSON corrupto o de otra versión se ignora (equivale
   a no tener calibración).
2. **Benchmark en dos fases, no producto cartesiano.** Fase 1: tiles con los hilos por defecto;
   fase 2: distribuciones de hilos con el mejor tile. Son ~8 corridas en lugar de ~20 (a ~1 fps,
   el producto completo tardaría >10 min). `--completo` hace el producto cartesiano. Alternativa
   descartada: búsqueda aleatoria, no reproducible.
3. **Ruido.** La configuración por defecto gana si la mejor no la supera por más de 10 %: evita
   cambiar por ruido de medición. Una configuración que falla (p. ej. falta de memoria) se anota
   como fallida y se descarta.
4. **Qué se guarda de la configuración.** Hilos y tile para Real-ESRGAN, hilos para RIFE. El tile
   se midió con el modelo `fast`; con otro modelo (más pesado en memoria) solo se aplican los hilos
   y el tile queda en el valor por defecto.
5. **Aprendizaje en las etapas, no en el runner.** Cada etapa mide el tiempo de su ejecución
   completa (extraer + IA + armar) dividido entre los cuadros que procesó en esa corrida, y lo
   guarda en la clave `(etapa, modelo, escala efectiva, megapíxeles)`. Así incluye la sobrecarga
   real y no hace falta tocar el runner. Se guarda con media móvil exponencial (0.5) y solo si
   la etapa terminó y procesó al menos 10 cuadros (corridas cortas o reanudadas dominadas por el
   arranque no ensucian el dato). Alternativa: registrar en `_Batch._process`; descartada porque
   mezcla etapas y toca `runner.py`.
6. **Búsqueda.** Los megapíxeles se redondean a 2 decimales como cubeta. Si no hay cubeta exacta
   se usa la más cercana (en razón) dentro de un factor 3; si no, las constantes actuales.
   `weight()` devuelve segundos reales estimados, así que `EtaEstimator` no cambia (su factor
   quedará cerca de 1).
7. **Plan.** `calibration.plan_note()` devuelve el texto "calibrada" o "por defecto"; el runner la
   imprime tras la tabla del dry-run (gancho de una línea). `ui.py` no se toca.
8. **El benchmark no siembra el ETA.** Mide solo el binario (sin ffmpeg), así que sus fps no son
   comparables con el costo de etapa completa; el ETA aprende de la primera corrida real.

## Risks / Trade-offs

- La GPU puede estar ocupada durante el benchmark: se avisa y se repite con `--frames` mayor o
  más tarde; el umbral de 10 % y la confirmación (ganadora y por defecto se miden otra vez y se promedian) reducen el riesgo de elegir mal. Medido: con la GPU compartida, una configuración que parecía +25 % resultó 15 % más lenta en una corrida real.
- El benchmark guarda la configuración aunque cambie el hardware: `doctor` muestra la fecha y el
  dispositivo medido; borrar el archivo o repetir `benchmark` la renueva.
