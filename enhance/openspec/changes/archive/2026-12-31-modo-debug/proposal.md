# Proposal

## Why

`--log` muestra tiempos por paso, pero no alcanza para saber **qué mejorar**: por qué la IA fue lenta (¿esperó a la CPU, a la GPU, al codificador?), cómo se repartieron los tramos, qué decidió la estabilización o en qué se basó la recomendación de filtro. El usuario quiere un registro de diagnóstico, separado por componente, para ubicar rápido qué arreglar o potenciar en velocidad y calidad.

## What Changes

- Nueva bandera `--debug`: escribe `<nombre>.debug.log` junto al resultado (implica `--log`).
- El archivo tiene una **sección por componente**, siempre con el mismo formato:
  - `[entorno]`: versiones, GPU, carga de la máquina al empezar y al terminar.
  - `[tramos]`: plan de tramos (cuántos, duración, por qué) y tiempos de cada uno.
  - `[ia]`: latencia por cuadro (mínimo, mediana, p95, máximo), cuadros/s, y tiempo esperando decodificación y codificación.
  - `[filtro]`: horneado del LUT (tiempo, caché) y cadena aplicada.
  - `[estabilizacion]`: intensidad pedida y usada, zoom, movimiento y bajadas automáticas.
  - `[recomendacion]`: métricas del video y puntaje de cada filtro.
  - `[arranque]`: vistas previas (tiempo, paralelismo) y trabajo adelantado.
  - `[fps]`: interpolador, cuadros generados y costo.
  - `[codificador]`: codificador usado, vueltas a CPU y velocidad.
- Al final, una sección **`[sugerencias]`** con conclusiones automáticas basadas en los números (por ejemplo, "la IA ocupó el 93 %: probar `--ia-entrada 50`", "la decodificación hizo esperar a la IA: el límite es la CPU", "el zoom de estabilización fue 19 %: usar `suave`").
- Un mecanismo común (`debug.event(componente, clave, valor)`) que los demás changes usan para registrar su información; sin `--debug` no cuesta nada.

Fuera de alcance: gráficos y telemetría externa.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `registro-detallado`: registro de diagnóstico por componente con `--debug`.

## Impact

- Un módulo nuevo `enhancer/debug.py`, más `options.py`, `cli.py`, `runlog.py`, `runner.py`, `stream.py` (IA, tramos y codificador) y los tests.
- Los changes `tope-zoom-estabilizacion`, `arranque-rapido` y `fps-motor-rapido` registran sus eventos con este mecanismo; `tramos-adaptativos` y `recomendar-filtro` se conectan dentro de este change.
