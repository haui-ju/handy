# enhance

Mejora la calidad de videos (y fotos, en el modo IA) **en tu máquina**, sin servicios en la
nube y sin GPU NVIDIA. Imita las herramientas de `../media/`: se pasa una entrada y una salida,
Ctrl+C guarda el avance y repetir el mismo comando continúa.

| Modo | Qué hace |
|---|---|
| `clean` (por defecto) | filtros de ffmpeg: quita ruido, da nitidez, desentrelaza, estabiliza (opcional) |
| `ai` | Real-ESRGAN: escala ×2/×3/×4 reconstruyendo detalle |
| `--fps N` | RIFE: interpola cuadros (30 → 60) con cualquier modo |

**Requisitos:** Python 3.11+, `ffmpeg`/`ffprobe` y `python-rich` (ver "Instalación").

## Uso

```bash
python3 enhance.py <entrada> <salida> [opciones]
python3 enhance.py <entrada> <salida> --dry-run   # solo muestra el plan y la estimación
python3 enhance.py doctor                         # revisa que todo esté listo
python3 enhance.py --help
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
python -m pytest -q     # usa videos sintéticos generados con ffmpeg
ruff check .
```

<!-- Las secciones de cada modo (limpieza, IA, interpolación) las agrega su propio change. -->

## Instalación

Todo lo necesario se instala con un solo comando, que se puede repetir sin problema:

```bash
./install.sh
```

Qué hace:

1. En Arch Linux instala con `pacman` lo que falte: `ffmpeg`, `python`, `python-rich`, `python-pytest`, `vulkan-intel`, `vulkan-icd-loader`, `vulkan-tools`, `unzip` y `curl`. Si ya está todo, no usa `sudo`. En otras distribuciones imprime la lista para que la instales a mano.
2. Descarga a `vendor/` los binarios de IA con versión fija (Real-ESRGAN `v0.2.5.0` y RIFE `20221029`), verifica su SHA-256 y borra los zips. De RIFE solo se conserva el modelo `rife-v4.6`.
3. Al final muestra el diagnóstico (`python3 enhance.py doctor`).

| Opción      | Qué hace                                                        |
| ----------- | --------------------------------------------------------------- |
| `--no-ai`   | No descarga nada a `vendor/` (solo dependencias de sistema)     |
| `--no-rife` | Omite RIFE (unos 430 MB); Real-ESRGAN sí se instala             |
| `--help`    | Muestra el uso                                                  |

`ruff` y `shellcheck` son opcionales (desarrollo): `sudo pacman -S --needed ruff shellcheck`.

**Requisitos:** Linux, Python 3.11 o superior y, para los modos de IA, una GPU con Vulkan (en un Intel integrado basta `vulkan-intel`).

### Diagnóstico

```bash
python3 enhance.py doctor
```

Imprime una tabla con ✓ (correcto), ✗ (falla) o ! (advertencia), el comando para arreglar cada fila y los modos disponibles (`clean`, `ai`, `fps`). Termina con código 0 si el modo `clean` puede correr. Si faltan los binarios de IA o la GPU, solo son advertencias: `clean` sigue funcionando.
