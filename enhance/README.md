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
| `--log` | bandera, escribe `<nombre>.log` junto a cada resultado | apagado |
| `--filtro [NOMBRE]` | filtro de color de `filtros/`; sin nombre genera vistas previas y pregunta | sin filtro |

Las opciones que no corresponden al modo elegido se ignoran con un aviso.

Códigos de salida: `0` todo bien, `1` hubo archivos fallidos, `2` argumentos inválidos,
`3` falta una herramienta o una etapa, `130` cancelado con Ctrl+C.

## Filtros de color (`--filtro`)

Dan un acabado profesional (corrección, luz, color, look, detalle) con archivos YAML comentados
que usan los controles de Lightroom en español. Hay 24 en `filtros/`: `normal`, `natural`,
`sobrio`, `claro-aireado`, `invierno`, `moody`, `pelicula-calida`, `pelicula-fria`, `cine`,
`vivido`, `mate-pastel`, `hora-dorada`, `bn-contraste`, `bn-clasico`,
`comercial`, `teal-naranja`, `editorial`, `energia`, `documental`, `neon-noche`, `retro-70`, `luminoso`,
`bn-dramatico` y `ektar-vivo`. Cuatro de los nuevos (`teal-naranja`, `documental`, `retro-70` y
`ektar-vivo`) usan un LUT de película y necesitan `./install.sh --luts`; sin ese paquete se avisa
cuáles no se pudieron cargar y los demás funcionan igual.

```bash
uv run enhance.py video.mp4 salida --filtro invierno      # aplica ese filtro directo
uv run enhance.py video.mp4 salida --filtro               # vistas previas + elegir
uv run enhance.py carpeta salida --preset light --filtro sobrio
```

Sin nombre, `--filtro` toma 3 cuadros del video (25 %, 50 % y 75 %) y crea
`filtros/<nombre>/1.jpg, 2.jpg, 3.jpg` para cada filtro: junto al video si la entrada es un
archivo, o en `<salida>/filtros/` si es una carpeta (la entrada no se toca). Luego muestra la lista
numerada: escribe el número o el nombre; Enter elige `normal` (sin cambios); una respuesta inválida
vuelve a preguntar. Abre `filtros/index.html` en el navegador para comparar todos los filtros
a la vez como un mosaico sin huecos (por defecto con los 3 cuadros; desmarca los que no quieras en el header, siempre queda uno): haz clic en una imagen para verla en grande a la derecha (✕ o Esc la cierran), o usa las flechas (← → cambian de imagen, ↑ ↓ de filtro en el mismo cuadro) (los números coinciden con la lista de la terminal). Necesita una terminal interactiva (si no, indica `--filtro <nombre>`). Con un
nombre no se crean vistas previas ni se pregunta nada. Se aplica después de la limpieza o el
escalado y antes de la interpolación, a videos y fotos (también en modo clean), sin cambiar
resolución, fps, duración ni audio. `--help` lista los filtros.

Para crear o ajustar uno, copia un YAML de `filtros/`, cambia el valor y úsalo por su nombre (el
campo `nombre:` debe ser igual al del archivo). Cada control, rango y efecto está en
[filtros/README.md](filtros/README.md). Editar un valor reprocesa lo hecho con ese filtro; editar
solo comentarios no.

Costo de tiempo: el filtro ya no es una pasada extra. Con `--mode ai` (o `--fps`) la corrección
técnica (ruido, bloques, balance) se aplica al extraer los cuadros, antes de la IA, y el look al armar
cada tramo, dentro de la misma codificación; con `clean` sin `--fps` se funde en la pasada de limpieza.
Solo las fotos y los videos sin ninguna otra etapa usan una pasada propia. El color se mide una vez,
sobre el original. Referencia de la versión anterior (video vertical 576x1024, 10 s, modo clean light,
con `--log`), cuando el filtro era un encode extra a 10 bits: con `invierno` (ruido rápido) tardó 10,6 s de filtro + 0,9 s de medir
el color (0,94 × tiempo real) sobre 5,7 s de limpieza; con `sobrio` (reducción de ruido de calidad
alta en la GPU) 26,6 s de filtro (0,38 × tiempo real). Las vistas previas de los 14 filtros tardan
unos 8 s. Mira el reparto exacto con `--log`.

## Editor de filtros

```bash
uv run enhance.py editor [imagen-o-video]
```

Abre en el navegador (solo en 127.0.0.1) un editor visual para crear y ajustar filtros mirando la
imagen. Carga una foto o un video (arrastrando o eligiéndolo; con un video, un control elige el
cuadro). La vista previa se renderiza en el servidor con el mismo motor que procesa los videos, sobre
una versión reducida (~1080 px de alto), así que lo que ves es lo que obtienes; el divisor compara
antes y después (teclas 1, 2 y 3: comparar, original, resultado).

- Panel lateral con las 8 secciones del YAML: sliders con número editable, combobox (`quitar_bloques`,
  `calidad` y los LUTs de `vendor/luts/` y `filtros/`), interruptores, mezcla de colores por color y
  gradación con tono y saturación. Pasa el cursor por un control para ver su rango y su ayuda; doble
  clic lo devuelve a neutro.
- Barra superior: elegir un filtro, **Nuevo** (todo en neutro), **Duplicar** (fork con otro nombre),
  **Guardar** (Ctrl+S), **Guardar como** y **Deshacer cambios** (vuelve a lo guardado).
- Zoom (solo en el navegador): botones **+**, **−** y **Ajustar**, Ctrl+rueda o las teclas `+`, `-`,
  `0`, de 100% a 800%; con zoom, arrastra para mover la imagen. El divisor y ambos lados siguen
  alineados.
- Reproducción (solo videos): **▶** (Espacio) genera y reproduce un clip de 5 segundos desde el cursor,
  con el mismo motor que la salida final, a ~540 px y sin audio; original y filtrado van sincronizados
  bajo el divisor. Si no quedan 5 s, la ventana se corre para terminar en el final y el cursor salta al
  nuevo inicio. Cambiar un control deja el clip desactualizado: vuelve la imagen fija y se regenera al
  pulsar ▶ otra vez. **⏮/⏭** (o ← y → con la vista previa enfocada) pasan de a un cuadro.
- Curva: gráfico con pestañas Maestra / R / G / B. Clic agrega un punto, arrastrar lo mueve (los
  extremos solo suben y bajan), doble clic lo quita, flechas lo ajustan (Shift = más rápido); la curva
  se dibuja con la misma interpolación pchip de ffmpeg y detrás se ve el histograma del cuadro. Los
  ejemplos (Fílmica suave, Contraste en S...) son miniaturas del cuadro actual con la curva aplicada;
  el texto `x/y` sigue ahí, pequeño y editable.
- Guardar valida con el mismo esquema, escribe `filtros/<nombre>.yaml` con los comentarios de rango y
  efecto de cada campo y pide confirmación antes de sobrescribir. El panel "YAML resultante" muestra
  el archivo que se escribiría. Ctrl+C en la terminal cierra el servidor.

## Qué se genera

```
<salida>/enhanced/
├── <mismas subcarpetas>/<nombre>.mp4 | .png
├── <nombre>.log    # solo con --log: tiempos, comandos y resumen de cada archivo
├── enhance.log     # una línea por archivo: estado, duración, resolución antes -> después
└── failed.md       # solo si hubo fallos: archivo y motivo
<salida>/.enhance/  # estado oculto para continuar; se puede borrar al terminar
```

Cada resultado se escribe como `<nombre>.part.<ext>` y se renombra al terminar, así que nunca
queda un archivo incompleto con el nombre final. El resultado conserva la fecha del original.

## Progreso detallado y `--log`

Mientras procesa en una terminal, el archivo en curso muestra un panel con la resolución antes y
después, el modo (modelo o preset) y el dispositivo (GPU o CPU), el tramo actual con su rango
de tiempo, los pasos del tramo (los terminados con ✔ y el actual con `cuadro X / Y`, velocidad y
tiempo restante del paso) y el avance global en tramos y cuadros. La velocidad sale de los
últimos ~10 s; al empezar un paso dice `calculando…`. En el modo clean la velocidad se muestra
como múltiplo del tiempo real (`1,8× tiempo real`). Si la salida no es una terminal se escribe
una línea por cambio de paso o de tramo, nunca una por cuadro.

Con `--log` cada resultado trae al lado un `<nombre>.log` de texto: encabezado (comando, opciones,
versiones, GPU y datos del original), la línea de tiempo de pasos y comandos (con duración y
código de salida; si uno falla, la cola de su stderr) y un resumen final. Si cortas con Ctrl+C
y repites el comando, el log agrega una sección `── reanudación ──` en vez de borrarse. Agregar
`--log` a una corrida ya terminada no reprocesa nada. El encabezado muestra solo las opciones que
aplican al modo, el filtro con su huella, y la sección de reanudación anota los tramos que se
reutilizaron (`tramos 1–2 reutilizados`); si cambias opciones, el avance anterior se descarta y el
log lo dice.

### Resumen final

Al terminar, la terminal muestra por archivo el modo, el filtro, la resolución y el tamaño antes
y después, el tiempo con su reparto por paso (contra el estimado) y dónde quedaron el video y su
`.log`. Con varias entradas muestra una tabla y los totales. Con `--filtro` sin nombre, el total
incluye generar las vistas previas y el tiempo que tardaste en elegir sale aparte.

```
  Terminado
  ✔ hechos  1
  ⏱ tiempo total  12m30s
     vistas previas  30 s
   elección del filtro (aparte)  1m35s

  ✔ video.mp4
  Modo       ai · realesr-animevideov3 x2 · GPU (Vulkan)
  Filtro     pelicula-fria
  Resolución 576x1024 → 1152x2048
  Tamaño     8.6 MB → 39.1 MB · bitrate 1.70 → 7.90 Mb/s
  Tiempo     12m00s (estimado 13m20s · real/estimado 0.90)
    IA           10m00s   810 %
    codificar     1m30s   12 %
  Tramos     1–2 reutilizados de una corrida anterior
  Resultado  /d/enhanced/video.mp4
  Registro   /d/enhanced/video.log
```

```bash
uv run enhance.py video.mp4 salida --mode ai --log
```

Ejemplo real (un recorte de 10 s, 576x1024, `--mode ai`, recortado en el ancho):

```
── línea de tiempo ──
[23:39:52]   $ /usr/bin/ffmpeg -v error -nostdin -y -ss 0.000000 -i /tmp/claude-1000/enh-log/in/cut10.mp4 -an -sn -vf fps=299/10 -fps_mode cfr -frames…
[23:39:52] tramo 1/1 (0:00–0:10) · extraer cuadros · 3.4 s (inicio 23:39:49) · 299 cuadros · 88.76 cuadros/s
[23:45:04]   $ /home/fer/Docs/@fer/handy/enhance/vendor/bin/realesrgan-ncnn-vulkan -i /tmp/claude-1000/enh-log/ai/.enhance/work/45a0f70f822125b9/upsca…
[23:45:04] tramo 1/1 (0:00–0:10) · escalar con IA · 312.4 s (inicio 23:39:52) · 299 cuadros · 0.96 cuadros/s
[23:45:31]   $ /usr/bin/ffmpeg -v error -nostdin -y -framerate 299/10 -i /tmp/claude-1000/enh-log/ai/.enhance/work/45a0f70f822125b9/upscale/chunks/0/o…
[23:45:31] tramo 1/1 (0:00–0:10) · armar tramo · 26.5 s (inicio 23:45:04) · 299 cuadros · 11.26 cuadros/s
[23:45:31]   $ /usr/bin/ffmpeg -v error -nostdin -y -f concat -safe 0 -i /tmp/claude-1000/enh-log/ai/enhanced/cut10.part.concat.txt -i /tmp/claude-100…
[23:45:31] unir tramos y audio · 0.2 s (inicio 23:45:31)

── resumen ──
resultado: listo
tiempo total: 342.5 s (5:42)
reparto del tiempo por paso:
  IA             312.4 s   91.2 %
  codificar       26.5 s    7.8 %
  extraer          3.4 s    1.0 %
  unir             0.2 s    0.1 %
  otros            0.0 s    0.0 %
velocidad efectiva (IA): 0.96 cuadros/s
velocidad global: 0.87 cuadros/s del original
velocidad global: 0.03 × tiempo real
estimado: 476 s · real: 342 s (real/estimado 0.72)
pico de disco de trabajo: 1.2 GB
antes:   576x1024 · 2.0 MB · 1.66 Mb/s
después: 1152x2048 · 7.3 MB · 6.11 Mb/s
```

Cómo leer el resumen para decidir qué mejorar:

- **Reparto del tiempo por paso**: ataca primero el que tenga más porcentaje. Si domina `IA`,
  el cuello de botella es la GPU (prueba `--model fast`, menos `--scale` o menos resolución);
  si domina `codificar` o `limpiar`, es CPU (un `--crf` más alto o un preset más liviano);
  `extraer` y `unir` altos apuntan al disco.
- **Estimado contra real**: un cociente lejos de 1 indica que los factores de costo de
  `--dry-run` están desajustados para tu equipo.
- **Velocidad efectiva**: cuadros por segundo del paso de IA; compárala entre corridas al
  cambiar opciones.
- **Pico de disco**: espacio de trabajo que necesita un tramo; en videos largos no crece.
- **Antes y después**: tamaño y bitrate del resultado frente al original.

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
| `--luts`    | Descarga además los LUT de película de RawTherapee (HaldCLUT, unos 400 MB, CC BY-SA 4.0) a `vendor/luts/rawtherapee/`, con SHA-256 y `ATRIBUCION.md`; sin esta opción no se baja ninguno. `doctor` informa si están |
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

## Ajuste de la GPU

`enhance.py benchmark` mide Real-ESRGAN (y RIFE, si está instalado) en tu GPU con 30 cuadros
reales y guarda la configuración más rápida. Tarda unos 5 minutos; conviene no usar la GPU en
paralelo.

```
uv run enhance.py benchmark                       # con un clip sintético 576x1024
uv run enhance.py benchmark video.mp4             # con cuadros de tu video (recomendado)
uv run enhance.py benchmark video.mp4 --frames 60 # más cuadros, medición más estable
uv run enhance.py benchmark video.mp4 --completo  # todas las combinaciones tile x hilos
```

- Prueba tamaños de tile (`-t`: 0 automático, 128, 256, 512) y distribuciones de hilos
  (`-j carga:proceso:guardado`: 1:2:2, 2:2:2, 1:1:1, 2:4:2, 1:4:2) y muestra los fps de cada una.
- La configuración por defecto (`-j 1:2:2 -t 0`) se conserva salvo que otra la supere por más de
  10 %, para no cambiar por ruido de medición.
- Lo guardado se usa solo: `--mode ai` y `--fps` leen la configuración al ejecutarse. El tile
  se aplica solo al modelo con el que se midió (`fast`); `quality` usa solo los hilos.
- **Estimaciones que aprenden:** al terminar cada etapa de IA, se guarda cuántos segundos tardó
  por megapíxel-cuadro (por modelo, escala y tamaño). La siguiente vez, `--dry-run` y la barra
  de tiempo usan esa velocidad medida; sin datos usan las constantes de la sección "Modo ai". El
  plan de `--dry-run` dice si la estimación está calibrada o es la de por defecto.
- Dónde: `~/.config/enhance/calibracion.json` (fuera del repo; respeta `XDG_CONFIG_HOME`, y la
  variable `ENHANCE_CALIBRATION` cambia la ruta). Borrarlo equivale a no tener calibración.
  `uv run enhance.py doctor` muestra si existe y su fecha.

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
