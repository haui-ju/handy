# Proposal

## Why

Para fotos el tiempo casi no importa (se aceptan hasta 5 minutos por imagen), así que se puede usar el modelo de mayor calidad. El ganador actual (`x4plus`, con salida x2 y mezcla) deja líneas horizontales visibles con zoom en `ejemplo-foto.jpg`. El usuario pide un resultado sobresaliente.

## What Changes

Solo laboratorio, sin tocar el código del proyecto (en `lab/work/imagen/`):
- Diagnosticar el origen de las líneas horizontales (formato de color de video, reducción x4→x2, costuras entre tiles) y confirmar que la ruta nueva no las produce.
- Comparar modelos de foto de alta calidad con licencia que permita redistribuir: `x4plus`, DAT2 (Nomos2 HQ), HAT, ATD (una variante que funcione), RealPLKSR, y otros fuertes de OpenModelDB, en salida x4 nativa, en RGB de 16 bits, con tiles grandes y solapamiento.
- Probar variantes de imagen: vertical, horizontal y 1:1; pequeñas (por ejemplo 480 px), medianas (720–1280) y grandes (3000–4000 px); buena y mala calidad (usar `ejemplo-foto.jpg` y recortes o reescalados de ella, y cuadros de los videos de ejemplo).
- Juzgar con zoom al 200–400 %: texto, bordes, texturas, caras, ausencia de líneas, halos o aspecto pintado. Medir el tiempo por imagen.
- Resultado: el modelo ganador y sus ajustes (tile, solapamiento, mezcla o no, realce, escala según el tamaño de entrada, tope de tamaño de salida), en `lab/imagen/RESULTADOS.md`.

## Capabilities

### New Capabilities

Ninguna (`skip_specs`; es un laboratorio).

### Modified Capabilities

Ninguna.

## Impact

- Solo `lab/`, y los pesos elegidos quedan listos para `vendor/image/`.
