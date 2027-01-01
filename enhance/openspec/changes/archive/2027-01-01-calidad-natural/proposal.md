# Proposal

## Why

Las pruebas del usuario con sus propios archivos muestran que estamos limpiando de más.

- **`cat.jpg`:** queda "pintada". La piedra pierde su textura y quedan planos lisos con grietas dibujadas. La foto dio 1,32 de "bloques", apenas sobre el umbral de 1,3, y se aplicó FBCNN con la limpieza más fuerte (q20), aunque el JPEG era de calidad alta.
- **`3.mp4`** (fuente nocturna, en modo `calidad`): el chorro de agua pierde las gotas y la bruma y queda como conos lisos. Se suman la reducción de ruido temporal previa, la IA al 80 % y la estabilización de la salida.

## What Changes

- **Fotos:**
  - FBCNN se calibra según la calidad real del JPEG, estimada con sus tablas de cuantización, en lugar de usar q20 fijo.
  - El umbral de detección se revisa para que las fotos apenas comprimidas no se limpien.
  - Al final se aplica una **transferencia de detalle**: se devuelve parte de la alta frecuencia del original, escalada con un buen método, para conservar la textura real sin devolver los bloques.
- **Video, modo `calidad`:**
  - Sin reducción de ruido previa por defecto.
  - Estabilización de la salida más suave.
  - Mezcla de IA alrededor del 60 %.
  - La misma transferencia de detalle.
- Calibración con los archivos del usuario: `cat.jpg`, `junta.jpg`, `3.mp4`, `black.mp4` y `ejemplo-video-3.mp4`. Se juzga a ojo con zoom, priorizando la textura natural por encima de la "nitidez" medida.

Fuera de alcance: cambiar los modelos de IA y los filtros de color.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `mejora-de-imagen`: limpieza proporcional a la compresión real y transferencia de detalle.
- `motor-rapido`: modo `calidad` sin sobre-suavizado y con transferencia de detalle.

## Impact

- `image/imager/` (detección, FBCNN, detalle), `video/enhancer/stream.py` (pulido y mezcla en `calidad`), `shared/` si la transferencia de detalle es común, tests y README.
