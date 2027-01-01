# Herramienta de imagen

Mejora fotos con la máxima calidad posible en tu máquina (GPU Intel con OpenVINO), en cualquier orientación, tamaño y calidad de origen. La entrada nunca se modifica.

## Instalar

Desde `enhance/`: `./install.sh image` (repetible). Descarga a `vendor/image/weights/` unos 390 MB de pesos con SHA-256 fijado y, si faltan, los convierte a OpenVINO en `vendor/image/ir/` (usa torch de CPU en un entorno desechable de `uv`; la herramienta no lo necesita). Revisa con `uv run image/enhance.py doctor`.

## Uso

Desde `enhance/` (o `uv run enhance.py …` desde `enhance/image/`):

```bash
uv run image/enhance.py <entrada> <salida> [opciones]
uv run image/enhance.py foto.jpg salida
uv run image/enhance.py ~/Fotos salida --filtro invierno --log
uv run image/enhance.py foto.jpg salida --filtro          # vistas previas sobre tu foto y pregunta
```

- `<entrada>`: una foto o una carpeta. De una carpeta solo se leen las fotos del **primer nivel** (`.jpg`, `.jpeg`, `.png`, `.webp`, `.bmp`, `.tiff`, `.heic`, sin importar mayúsculas).
- `<salida>`: carpeta. Los resultados quedan en `<salida>/enhanced/<nombre>.png` (si dos fotos comparten nombre, `<nombre>.<ext>.png`).

| Opción | Qué hace |
|---|---|
| `--filtro [nombre]` | Los mismos filtros que el video (`../shared/filtros/`). Sin nombre genera vistas previas en `<salida>/filtros/`, marca los recomendados y pregunta (necesita terminal) |
| `--sin-proteccion` | Aplica el filtro tal cual, sin proteger luces ni sombras |
| `--formato png\|jpg` | PNG sin pérdida (por defecto) o JPEG de calidad 95 sin submuestreo de color |
| `--quitar-jpeg` | Limpia los bloques JPEG aunque no se detecten: úsala con fotos dañadas y luego reescaladas |
| `--dry-run` | Plan y estimación por foto, sin procesar ni escribir |
| `--log` | `<nombre>.log` junto al resultado |
| `--debug` | Además `<nombre>.debug.log` (activa `--log`) |

Códigos de salida: `0` bien, `1` hubo fotos fallidas, `2` argumentos inválidos, `3` falta algo, `130` Ctrl+C.

## Qué hace

1. Aplica la orientación EXIF.
2. Limpia los bloques JPEG (FBCNN) **en proporción al daño**. Mide la cuadrícula de 8 px y estima la calidad del JPEG por sus tablas de cuantización, y usa el peor de los dos datos:

   | Medida | Sin limpieza | Limpieza completa | En medio |
   |---|---|---|---|
   | puntaje de cuadrícula | hasta 1,33 | desde 1,40 | proporcional |
   | calidad JPEG estimada | 75 o más | 50 o menos | proporcional |

   `--quitar-jpeg` fuerza la limpieza completa. Una foto buena (p. ej. calidad 87 y cuadrícula 1,32) no se limpia: limpiarla borraba la textura.
3. Amplía con `RealESRGAN_x4plus` y `4xNomosWebPhoto_RealPLKSR` y promedia 50/50.
   Después devuelve el **detalle fino del original** (70 % de su alta frecuencia en luminancia, con tope suave para no crear halos; la mitad si hubo limpieza completa), para que piedra, madera, piel o tela no queden lisas ni "pintadas". No hay mezcla con la original entera ni enfoque.
4. Aplica el filtro, si lo pides, en RGB de 16 bits (sin pasar por YUV 4:2:0).

| Entrada | Salida |
|---|---|
| hasta 2,5 MP | x4, dos modelos |
| más de 2,5 MP | x2, solo x4plus |
| tope | lado largo 7680 px (factor menor; si ya lo supera, sin IA y se reduce al tope). Se informa |

Tiles de 256 px con 48 px de solapamiento y mezcla en rampa; cada tile se compara con su entrada y se repite si sale mal. Los cálculos son en float32; la salida es de 8 bits, o PNG de 16 si la entrada lo es (en ese caso no se copian EXIF ni perfil de color). La transparencia se compone sobre blanco.

**Tiempo** (portátil del laboratorio, sin otras cargas): 45–80 s para fotos de 1 MP; una de 5 MP, unos 3 min.

**Límites:** no recupera caras pequeñas ni corrige desenfoque; el texto diminuto de fotos muy pequeñas puede inventarse.

## Continuar y fallos de la GPU

Repetir el mismo comando salta las fotos ya hechas (estado en `<salida>/.enhance/imagen.json`); si cambian las opciones o la foto, se rehace. Si la GPU no responde en 90 s, el programa se reinicia solo y reintenta; tras 3 cuelgues la foto queda como fallida y sigue con las demás.

## Modelos y licencias

RealESRGAN_x4plus (BSD-3-Clause), 4xNomosWebPhoto_RealPLKSR de Philip Hofmann (CC BY 4.0) y FBCNN (Apache-2.0). Atribución en `vendor/image/ATRIBUCION.md`.

## Tests

Desde `enhance/image/`: `uv run pytest -q` y `uv run ruff check .`. Usan imágenes sintéticas y redes falsas; uno con los modelos reales (64 px) se salta sin modelos o GPU.
