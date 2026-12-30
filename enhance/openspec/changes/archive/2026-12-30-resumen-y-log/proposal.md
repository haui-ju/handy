# Proposal

## Why

Al terminar, la terminal solo muestra "hechos 1, tiempo total 12m" y la ruta de `enhance.log`. No dice dónde quedó el video, qué filtro y modo se usaron, cómo cambió la resolución ni en qué se fue el tiempo. El log detallado de una corrida real tampoco registra el filtro elegido, muestra opciones que no aplican (`preset` en modo ai) y empieza en el tramo 3 sin decir que los tramos 1 y 2 venían de una corrida anterior.

## What Changes

- Resumen final por archivo en la terminal:
  - modo, modelo y dispositivo;
  - filtro;
  - resolución antes y después;
  - tamaño y bitrate;
  - tiempo con su reparto por paso;
  - estimado contra real;
  - ruta del resultado y del `.log`.

  Con varios archivos, una tabla compacta y los totales.
- La duración total incluye la generación de las vistas previas. El tiempo de elección del usuario se muestra aparte.
- El encabezado del `.log` muestra las opciones efectivas, sin las que no aplican al modo, y el filtro con su huella.
- El log anota los tramos reutilizados de una corrida anterior, y una corrida que continúa trabajo previo se marca siempre como reanudación.
- Se investiga y corrige por qué la corrida real no marcó la reanudación (posible error al detectar el trabajo previo o al invalidar el avance cuando cambian las opciones).

Fuera de alcance: cambiar el panel en vivo.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `progreso-en-pantalla`: resumen final completo.
- `registro-detallado`: encabezado con el filtro, opciones efectivas y tramos reutilizados.

## Impact

- Código: `ui.py`, `runlog.py`, `runner.py`, `state.py`, `cli.py` y `frames.py` (informar los tramos reutilizados), y tests.
