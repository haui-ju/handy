# enhance

Mejora la calidad de videos (y fotos, en el modo IA) **en tu máquina**, sin servicios en la
nube y sin GPU NVIDIA. Imita las herramientas de `../media/`: se pasa una entrada y una salida,
Ctrl+C guarda el avance y repetir el mismo comando continúa.

| Modo | Qué hace |
|---|---|
| `clean` (por defecto) | filtros de ffmpeg: quita ruido, da nitidez, desentrelaza, estabiliza (opcional) |
| `ai` | Real-ESRGAN: escala ×2/×3/×4 reconstruyendo detalle |
| `--fps N` | RIFE: interpola cuadros (30 → 60) con cualquier modo |

**Requisitos:** Python 3.11+, `ffmpeg`/`ffprobe` y [uv](https://docs.astral.sh/uv/), que instala `rich` en un entorno propio (ver "Instalación"). uv solo gestiona dependencias: no acelera el procesamiento, que lo hacen ffmpeg, Real-ESRGAN y RIFE.

## Uso

```bash
uv run enhance.py <entrada> <salida> [opciones]
uv run enhance.py <entrada> <salida> --dry-run   # solo muestra el plan y la estimación
uv run enhance.py doctor                         # revisa que todo esté listo
uv run enhance.py --help
```

- `<entrada>`: un archivo o una carpeta (recursiva). Nunca se modifica.
- `<salida>`: siempre una carpeta, fuera de la entrada.

| Opción | Valores | Por defecto |
|---|---|---|
| `--mode` | `clean`, `ai` | `clean` |
| `--preset` | `light`, `medium`, `strong` (modo clean) | `medium` |
| `--stabilize` | bandera (modo clean) | apagado |
| `--scale` | `2`, `3`, `4` (modo ai) | `2` |
| `--model` | `fast`, `quality` (modo ai) | `fast` |
| `--fps` | entero, p. ej. `60` | sin cambio |
| `--crf` | 0–51, calidad del encode final (menor es mejor) | `18` |
| `--dry-run` | bandera | apagado |

Las opciones que no corresponden al modo elegido se ignoran con un aviso.

Códigos de salida: `0` todo bien, `1` hubo archivos fallidos, `2` argumentos inválidos,
`3` falta una herramienta o una etapa, `130` cancelado con Ctrl+C.

## Qué se genera

```
<salida>/enhanced/
├── <mismas subcarpetas>/<nombre>.mp4 | .png
├── enhance.log     # una línea por archivo: estado, duración, resolución antes -> después
└── failed.md       # solo si hubo fallos: archivo y motivo
<salida>/.enhance/  # estado oculto para continuar; se puede borrar al terminar
```

Cada resultado se escribe como `<nombre>.part.<ext>` y se renombra al terminar, así que nunca
queda un archivo incompleto con el nombre final. El resultado conserva la fecha del original.

## Interrumpir y continuar

Ctrl+C detiene el proceso en curso y guarda el avance (el archivo a medias queda pendiente).
Repite el mismo comando: los archivos hechos se saltan y el procesamiento sigue. Si cambias
opciones que afectan el resultado (por ejemplo `--crf`), los archivos se vuelven a procesar.
Un segundo Ctrl+C corta de inmediato.

## Tests

```bash
uv run pytest -q        # usa videos sintéticos generados con ffmpeg
uv run ruff check .
```

<!-- Las secciones de cada modo (limpieza, IA, interpolación) las agrega su propio change. -->

## Instalación

Todo lo necesario se instala con un solo comando, que se puede repetir sin problema:

```bash
./install.sh
```

Qué hace:

1. En Arch Linux instala con `pacman` lo que falte: `ffmpeg`, `vulkan-intel`, `vulkan-icd-loader`, `vulkan-tools`, `unzip`, `curl` y `uv` (si `uv` ya está en el `PATH`, por ejemplo en `~/.local/bin`, no se pide el paquete). Si ya está todo, no usa `sudo`. Ninguna librería de Python se instala con pacman. En otras distribuciones imprime la lista para que la instales a mano.
2. Crea el entorno de Python en `.venv/` con `uv sync --frozen` (versiones fijadas en `uv.lock`, sin `sudo`). `ENHANCE_SKIP_UV=1` omite este paso; si `uv.lock` quedó desactualizado, ejecuta `uv lock`.
3. Descarga a `vendor/` los binarios de IA con versión fija (Real-ESRGAN `v0.2.5.0` y RIFE `20221029`), verifica su SHA-256 y borra los zips. De RIFE solo se conserva el modelo `rife-v4.6`.
4. Al final muestra el diagnóstico (`uv run enhance.py doctor`).

| Opción      | Qué hace                                                        |
| ----------- | --------------------------------------------------------------- |
| `--no-ai`   | No descarga nada a `vendor/` (solo sistema y entorno de Python) |
| `--no-rife` | Omite RIFE (unos 430 MB); Real-ESRGAN sí se instala             |
| `--help`    | Muestra el uso                                                  |

`ruff` y `shellcheck` son opcionales (desarrollo): `sudo pacman -S --needed ruff shellcheck`.

**Requisitos:** Linux, `uv` (descarga un Python 3.11+ si el del sistema no alcanza) y, para los modos de IA, una GPU con Vulkan (en un Intel integrado basta `vulkan-intel`).

### Diagnóstico

```bash
uv run enhance.py doctor
```

Imprime una tabla con ✓ (correcto), ✗ (falla) o ! (advertencia), el comando para arreglar cada fila y los modos disponibles (`clean`, `ai`, `fps`). Termina con código 0 si el modo `clean` puede correr. Si faltan los binarios de IA o la GPU, solo son advertencias: `clean` sigue funcionando.

## Modo clean

El modo por defecto mejora un video solo con filtros de ffmpeg en CPU, sin GPU y sin
cambiar resolución ni fps: desentrelaza (solo si el origen es entrelazado), quita ruido,
da nitidez y, si se pide, estabiliza. Conserva el audio, los metadatos y la rotación.
Las fotos no se procesan en este modo (usa `--mode ai`).

```bash
uv run enhance.py ~/Videos ~/salida                      # preset medium
uv run enhance.py ~/Videos ~/salida --preset light       # rápido, ruido leve
uv run enhance.py ~/Videos ~/salida --preset strong      # el más agresivo y lento
uv run enhance.py ~/Videos ~/salida --stabilize          # además estabiliza la cámara
```

| Preset | Ruido | Nitidez | Para qué |
|---|---|---|---|
| `light` | `hqdn3d` | `cas` 0.3 | video casi limpio, la opción rápida |
| `medium` | `nlmeans` suave | `cas` 0.5 | uso general (por defecto) |
| `strong` | `nlmeans` fuerte | `cas` 0.7 | video muy ruidoso; riesgo de aspecto "plástico" |

`--stabilize` hace dos pasadas (analiza el movimiento y luego corrige); recorta un poco el
encuadre y no conviene en tomas de trípode o paneos. Requiere ffmpeg con `libvidstab`
(`uv run enhance.py doctor` lo revisa). Si se interrumpe, el análisis guardado se reutiliza.

### Tiempos medidos

Video de prueba de 576x1024, 30 fps, 40 s, en este laptop (14 núcleos), encode final
HEVC 10 bits con `--crf 18`:

| Configuración | Tiempo | Veces la duración | SSIM vs. original |
|---|---|---|---|
| `light` | 24 s | 0.6x | 0.989 |
| `medium` | 108 s | 2.7x | 0.989 |
| `strong` | 300 s | 7.5x | 0.983 |
| `medium --stabilize` | 147 s | 3.7x | 0.77 (el encuadre se mueve a propósito) |

Calibración de `weight()` (segundos de CPU por segundo de video a 1920x1080): light 2.0,
medium 9.5, strong 26; `--stabilize` multiplica por 1.5 (la pasada de análisis es barata
frente al encode). El costo crece con los píxeles: **`strong` en 4K puede tardar unas 30 veces
la duración del video**; para videos largos usa `light` o `medium`. Ctrl+C guarda el avance.

## Modo ai

Escala videos y fotos con Real-ESRGAN (ncnn-vulkan) en la GPU integrada, sin nube.

```bash
uv run enhance.py <entrada> <salida> --mode ai                        # x2, modelo fast
uv run enhance.py <entrada> <salida> --mode ai --scale 4 --model quality
uv run enhance.py <entrada> <salida> --mode ai --dry-run              # solo el plan y la estimación
```

- **Modelos:** `fast` = `realesr-animevideov3` (x2/x3/x4 nativos); `quality` = `realesrgan-x4plus`
  (solo x4 nativo: para x2/x3 escala x4 y reduce con ffmpeg lanczos, **mucho más lento**).
- **Límite de resolución:** el resultado nunca pasa de 3840 px de lado largo (se reduce el factor
  y se avisa); los originales de más de 1920 px de lado largo se saltan ("ya es de alta resolución").
- **Fotos:** salen como PNG sin pérdida, con la orientación EXIF aplicada.
- **Videos:** se procesan en tramos de 10 s (`CHUNK_SECONDS` en `enhancer/frames.py`). Cada tramo
  extrae PNG, los escala, los codifica (HEVC) y borra los PNG; Ctrl+C y repetir el comando
  continúa desde el último tramo terminado (el tramo a medias se rehace entero). El audio original
  se conserva.
- **Disco:** el pico es un tramo de PNG: unos 300 cuadros de entrada y 300 de salida (para el video
  de muestra 576x1024 x2 ≈ 1 GB; en 1080p x2 varios GB). Si falta disco, baja `CHUNK_SECONDS`.

### Tiempos medidos (Intel Arrow Lake iGPU, Vulkan, `-j 1:2:2`, tile auto)

Muestra de 576x1024 (0.59 MP), 30 fps:

| Modo | Velocidad | Costo por megapíxel-cuadro (`weight`) |
|---|---|---|
| `fast` x2 | 0.62 cuadros/s (5 s = 149 cuadros en 240 s) | 2.7 s a x2; crece con (factor/2)² |
| `quality` x2 (x4 + reducción) | 0.06 cuadros/s (30 cuadros en 516 s) | 22.5 s a x4, recargo x1.3 si se reduce |

Es decir, un video de 40 s a 30 fps con `fast` x2 tarda unos 32 minutos, y con `quality` unas
5 horas: usa `quality` solo para fotos o clips cortos. `--dry-run` usa estos factores.

### Ajustes y errores comunes

- Constantes en `enhancer/stages/upscale.py`: `THREADS` (`-j`, por defecto `1:2:2`), `TILE`
  (`-t`, 0 = automático; prueba 256 o 128 si Vulkan se queda sin memoria), `GPU_ID`.
- "Real-ESRGAN falló": ejecuta `uv run enhance.py doctor` (¿hay GPU Vulkan? ¿están los modelos?).
- La estimación de `--dry-run` del tamaño final no conoce el tope de 3840 px.

## Más cuadros por segundo

`--fps N` sube la tasa de cuadros generando cuadros intermedios con IA (RIFE, modelo
`rife-v4.6`, por GPU Vulkan). Funciona con cualquier modo y siempre va al final de la cadena
(primero `clean` o `ai`, después la interpolación):

```
uv run enhance.py video.mp4 salida --fps 60                        # 30 -> 60 fps
uv run enhance.py video25.mp4 salida --fps 60                      # 25 -> 60 fps (razón no entera)
uv run enhance.py video.mp4 salida --mode ai --scale 2 --fps 60    # escalar e interpolar
```

Reglas:

- Si N es menor o igual a la tasa del video (con margen de medio cuadro: 29.97 cuenta como 30),
  la etapa se omite con un aviso y el archivo no se marca como fallido.
- N se limita a 120 (se avisa); `--fps` menor que 1 es un error.
- Solo se interpolan videos; las fotos pasan sin cambio por esta etapa.
- El audio, los metadatos y la duración se conservan (diferencia máxima de un cuadro de salida).
- Como el resto del video, se procesa por tramos de 10 s: Ctrl+C guarda el avance y repetir el
  comando continúa. Cada tramo usa cuadros del tramo siguiente para que no haya tirones en la unión.

Tiempo aproximado (Intel Arrow Lake iGPU): unos 0.11 s por megapíxel de salida y cuadro, es decir
un video de 40 s, 576x1024, de 30 a 60 fps tarda unos 2.5 minutos de interpolación (y un video
vertical 1080p unas 3.5 veces más). Combinado con `--mode ai` el costo lo domina Real-ESRGAN, y RIFE
corre sobre cuadros más grandes.

Limitación conocida: en cortes de escena abruptos pueden aparecer fantasmas de uno o pocos
cuadros; la versión actual no detecta los cortes.
