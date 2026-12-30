# Proposal

## Why

El log de una corrida real (video de 40 s, modo ai con filtro) muestra que el filtro se aplica en una pasada aparte, que decodifica y vuelve a codificar todo el video a 1152x2048. Esa pasada tardó 156 s, el 21 % del total, y además el video se codifica dos veces, con la pérdida de calidad de cada generación. Por otro lado, la corrección técnica (balance de blancos, antiparpadeo, quitar bloques, ruido) se aplica después de la IA: Real-ESRGAN recibe el ruido y los bloques de WhatsApp y los agranda.

## What Changes

- El filtro se divide en dos partes:
  - **corrección técnica** (sección `correccion` y la reducción de ruido de `detalle`), que se aplica **al extraer los cuadros**, antes de la IA;
  - **look** (básico, curva, mezcla, gradación, LUT, enfoque, quitar bandas, efectos), que se aplica **al armar cada tramo**, en la misma codificación.
- En modo ai, y en modo clean cuando hay `--fps`, desaparece la pasada aparte del filtro. Si el último paso de la cadena trabaja por tramos, el look va en su armado. Si no (modo clean sin `--fps`), el filtro completo se fusiona en la única pasada de clean.
- La medición automática de color (balance y niveles) se hace sobre el **original**, no sobre el intermedio escalado.
- El video se codifica una sola vez por tramo; desaparece la segunda generación.

Fuera de alcance: procesamiento en paralelo de CPU y GPU (change `tuberia-paralela`) y cambios en los valores de los filtros (change `ajuste-looks`).

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `filtros`: el filtro se aplica en dos fases (antes y después de la mejora) sin una pasada de codificación extra.

## Impact

- Código:
  - `enhancer/grading/graph.py`: `build_graph` se divide en `build_pre(grade, measured)` y `build_post(grade, measured)`, y se mantiene `build_graph` (completo) para fotos y vistas previas;
  - `frames.py` (filtro en la extracción y en el armado);
  - `stages/upscale.py`, `stages/interpolate.py`, `stages/clean.py` y `stages/filter.py` (que queda solo para los casos sin etapa que lo absorba);
  - `stages/__init__.py`, `runner.py` y tests.
- Las vistas previas no cambian: siguen usando el grafo completo sobre los cuadros originales.
