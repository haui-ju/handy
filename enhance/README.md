# enhance

Mejora videos en tu máquina: sin nube y sin GPU NVIDIA. Ctrl+C guarda el avance; repetir el mismo comando continúa.

## Estructura

```
enhance/
├── video/      herramienta de video (enhance.py, enhancer/, tests/)
├── image/      herramienta de foto (enhance.py, imager/, tests/)
├── shared/     paquete común: filtros/ (YAML), editor (tools/html/), vistas previas y utilidades
├── vendor/     video/ (binarios y modelos), image/ (modelos de foto), luts/ (compartidos)
├── install.sh  instalador único
├── docs/, openspec/, lab/
└── pyproject.toml, uv.lock   workspace de uv (un solo .venv)
```

**Los comandos `uv run ...` se ejecutan desde `enhance/video/`** (`cd enhance/video`); `install.sh`, desde `enhance/`. No uses `uv sync` a secas en `enhance/`: desinstala OpenVINO del entorno; usa `./install.sh`.

## Fotos

```bash
./install.sh image                                          # una vez, desde enhance/
uv run image/enhance.py <entrada> <salida> [--filtro X]     # resultado en <salida>/enhanced/<nombre>.png
```

Máxima calidad (x4 hasta 2,5 MP, x2 por encima, lado largo hasta 7680 px; 1 a 3 min por foto), con los mismos filtros que el video. Opciones y detalles en [image/README.md](image/README.md). El resto de esta guía trata del video.

## Uso

```bash
uv run enhance.py <entrada> <salida> [--parametro <valor>] [--bandera]
```

- `<entrada>`: un video o una carpeta (ver "Entradas"). Nunca se modifica.
- `<salida>`: carpeta. Los resultados quedan en `<salida>/enhanced/`.

### Entradas de video

- Un video suelto, o los videos del **primer nivel** de una carpeta: las subcarpetas, las fotos y los demás archivos se ignoran.
- Formatos (sin importar mayúsculas): `.mp4`, `.mov`, `.m4v`, `.mkv`, `.avi`, `.mts`, `.m2ts`, `.3gp`, `.webm`, `.mpg`, `.mpeg`, `.wmv` (lista única en `shared/src/enhance_shared/formats.py`).
- Una imagen como entrada termina con código `2`: usa la herramienta de imagen, `uv run image/enhance.py …` (desde `enhance/`).

Códigos de salida: `0` bien, `1` hubo archivos fallidos, `2` argumentos inválidos, `3` falta una herramienta, `130` Ctrl+C.

## Parámetros

| Parámetro | Valores | Por defecto | Qué hace |
|---|---|---|---|
| `--mode <m>` | `clean`, `ai` | `clean` | `clean`: filtros de ffmpeg en CPU (ruido, nitidez, desentrelazado). `ai`: Real-ESRGAN escala con IA en la GPU |
| `--preset <p>` | `light`, `medium`, `strong` | `medium` | Intensidad de `clean`. `strong` es lento (en 4K, ~30x la duración) y puede verse "plástico" |
| `--stabilize` | bandera | apagado | Estabiliza (solo `clean`, vidstab de 2 pasadas). Recorta un poco el encuadre. Será alias de `--estabilizar normal` |
| `--estabilizar [<f>]` | `suave`, `normal`, `fuerte`, `tripode`; sin valor = `normal` | apagado | Estabiliza en todos los modos. `suave` deja pasar paneos, `fuerte` da cámara de estabilizador, `tripode` fija el encuadre (recorta mucho si hay paneos). Ponlo después de `<entrada> <salida>` |
| `--estabilizar-zoom-max <n>` | 0–30 | `8` | Zoom máximo (%) de la estabilización: si la intensidad pedida recorta más, baja sola a una más suave (`tripode` → `fuerte` → `normal` → `suave`) y lo avisa. Si ni `suave` cumple, usa `suave`. `30` = sin límite |
| `--scale <n>` | `2`, `3`, `4` | `2` | Factor de escala (modo `ai`). Tope: 3840 px de lado largo (se reduce el factor y se avisa) |
| `--model <m>` | `rapido`, `calidad`, `fast`, `quality` | `rapido` | `rapido` = IA en streaming con OpenVINO (ver "Motor rápido"; solo x2; si falta OpenVINO usa `fast` y avisa). `calidad` = el mismo motor con una red para video real (ver "Modo calidad"): bastante más nítido, unas 3–5x más lento. `fast` = `realesr-animevideov3` por ncnn a resolución completa. `quality` = `realesrgan-x4plus` (~10x más lento) |
| `--ia-entrada <n>` | 50–100 | `60` (`rapido`), `100` (`calidad`) | `rapido` y `calidad`: porcentaje de la resolución de entrada que ve la IA. Más = más detalle y más lento |
| `--ia-mezcla <n>` | 0–100 | `50` (`rapido`), `60` (`calidad`) | Cuánto pesa la IA frente al escalado normal. Menos = más natural, más = más detalle (y más aspecto de pintura) |
| `--fps <n>` | entero (máx. 120) | sin cambio | Opcional y costoso: interpola cuadros con RIFE, con cualquier modo (`rapido` interpola cada tramo a la resolución original, antes de la IA; `--dry-run` dice cuánto suma). Se omite si ya tiene `n` fps o más |
| `--filtro [<nombre>]` | un filtro de `shared/filtros/` | sin filtro | Look de color. Sin valor: crea vistas previas y te deja elegir. `normal` = sin cambios |
| `--sin-proteccion` | — | protegido | Aplica el filtro tal cual. Sin esta opción, cada filtro suaviza la llegada a blanco y negro puros y, si quema o aplasta más que el original (más de 1,5 puntos de blanco o 3 de negro), baja solo su exposición, blancos, negros y contraste; las vistas previas marcan ⚠ los que aun así recortan |
| `--crf <n>` | 0–51 | `18` | Calidad del encode final (menor es mejor y pesa más) |
| `--codificador <m>` | `auto`, `hw`, `cpu` | `auto` | Encode final: `hw` = GPU Intel (`hevc_vaapi`, ~20x más rápido), `cpu` = `libx265`; `auto` usa hardware si funciona y si no CPU |
| `--log` | bandera | apagado | Escribe `<nombre>.log` junto a cada resultado: tiempos, comandos y resumen |
| `--debug` | bandera | apagado | Escribe `<nombre>.debug.log` con el diagnóstico por componente y sugerencias (activa `--log`) |
| `--dry-run` | bandera | apagado | Muestra el plan y la estimación sin procesar nada |

Si algo va lento, repite con `--debug`: junto al resultado queda `<nombre>.debug.log` con una sección
por componente (entorno, tramos, ia, filtro, ...) y, al final, `[sugerencias]` con qué cambiar según
los números (cuello de botella, zoom de estabilización, codificador, estimación). No cambia el
resultado ni rehace archivos ya terminados.

Las opciones que no aplican al modo elegido se ignoran con un aviso.

Filtros (en el orden de la lista; el orden es por familia y de más suave a más fuerte):

| Familia | Filtros |
|---|---|
| original / natural | `normal`, `natural`, `documental`* |
| luminosa | `luminoso`, `claro-aireado`, `comercial` |
| fría | `invierno`, `pelicula-fria`, `editorial` |
| neutra | `sobrio`, `moody` |
| intensa | `vivido`, `energia`, `ektar-vivo`* |
| cálida | `pelicula-calida`, `hora-dorada`, `retro-70`* |
| cine | `cine`, `teal-naranja`* |
| suave / estilizada | `mate-pastel`, `neon-noche` |
| blanco y negro | `bn-clasico`, `bn-contraste`, `bn-dramatico` |

`*` usa un LUT de película: necesita `./install.sh --luts` (sin él se avisa y los demás funcionan). Tus filtros propios son YAML en `shared/filtros/` (formato en [shared/filtros/README.md](shared/filtros/README.md)).

Subcomandos:

| Comando | Qué hace |
|---|---|
| `doctor` | Revisa herramientas, GPU Vulkan, LUTs y calibración |
| `editor [ruta]` | Editor visual de filtros en el navegador (ruta opcional: foto o video) |
| `benchmark [video] [--frames N] [--completo]` | Mide tu GPU y guarda la mejor configuración (`--frames`: cuadros a medir, 30 por defecto; `--completo`: todas las combinaciones tile x hilos) |

## Ejemplo recomendado

Mejor resultado: IA, 60 fps, filtro elegido a ojo y registro.

```bash
uv run enhance.py /home/fer/Downloads/video.mp4 /home/fer/Downloads --mode ai --fps 60 --filtro --log
```

Variantes:

```bash
uv run enhance.py video.mp4 salida --preset light                     # rápido, solo limpieza
uv run enhance.py video.mp4 salida --mode ai --fps 60 --dry-run       # solo el plan y la estimación
uv run enhance.py ~/Videos salida --mode ai                           # los videos de la carpeta
uv run enhance.py video.mp4 salida --mode ai --filtro pelicula-fria   # filtro directo, sin preguntar
```

Con `--filtro` sin valor se necesita una terminal interactiva: escribe el número o el nombre; Enter elige `normal`. Las vistas previas (3 cuadros por filtro, al 25, 50 y 75 %) quedan en `filtros/<nombre>/` (se generan varias a la vez, a baja prioridad, y mientras eliges ya se va analizando el movimiento de la estabilización) junto al video (o en `<salida>/filtros/` si la entrada es carpeta); abre `filtros/index.html` para compararlas en mosaico. Se marcan con ★ 3 filtros recomendados, con el motivo, según la luz, el color, el contraste y el ruido de esos cuadros (es solo una sugerencia: Enter sigue siendo `normal`).

## Instalar y levantar

Desde `enhance/`:

```bash
./install.sh                 # dependencias, entorno .venv y binarios de IA en vendor/ (repetible)
./install.sh video           # solo la herramienta de video (`image`: solo la de imagen)
./install.sh --luts          # además los LUT de película (~400 MB, CC BY-SA 4.0)
./install.sh --no-ai         # sin binarios de IA
./install.sh --no-rife       # sin RIFE (~430 MB); Real-ESRGAN sí
cd video && uv run enhance.py doctor   # revisa que todo esté listo (✓ / ✗ / !)
```

Requisitos: Linux, `uv`, ffmpeg y, para `ai`/`--fps`, una GPU con Vulkan (en Intel integrada basta `vulkan-intel`). En Arch, `install.sh` instala con `pacman` lo que falte. Las versiones de IA están fijadas y se verifican con SHA-256.

Editor de filtros (deja la terminal abierta; Ctrl+C lo cierra; cada arranque usa un puerto nuevo, así que las pestañas viejas dan "Failed to fetch"):

```bash
cd /home/fer/Docs/@fer/handy/enhance/video && uv run enhance.py editor /home/fer/Downloads/video_2026-12-29_21-19-00.mp4
```

Benchmark (~5 min, sin usar la GPU en paralelo):

```bash
uv run enhance.py benchmark video.mp4
```

Tests (desde `enhance/video/`):

```bash
uv run pytest -q        # videos sintéticos generados con ffmpeg
uv run ruff check .
```

Interrumpir y continuar: Ctrl+C guarda el avance y un segundo Ctrl+C corta de inmediato. Repite el mismo comando: lo hecho se salta. Si cambias opciones que afectan el resultado (p. ej. `--crf`) se reprocesa.

Qué se genera:

```
<salida>/enhanced/
├── <nombre>.mp4
├── <nombre>.log     # solo con --log; si reanudas, agrega "── reanudación ──"
├── enhance.log      # una línea por archivo: estado, duración, resolución antes -> después
└── failed.md        # solo si hubo fallos: archivo y motivo
<salida>/filtros/    # solo con --filtro sin valor y entrada carpeta: vistas previas + index.html
<salida>/.enhance/   # estado para continuar; se puede borrar al terminar
```

Resumen final (ejemplo):

```
  ✔ video.mp4
  Modo       ai · realesr-animevideov3 x2 · GPU (Vulkan)
  Filtro     pelicula-fria
  Resolución 576x1024 → 1152x2048
  Tamaño     8.6 MB → 39.1 MB · bitrate 1.70 → 7.90 Mb/s
  Tiempo     12m00s (estimado 13m20s · real/estimado 0.90)
    IA           10m00s   810 %
    codificar     1m30s   12 %
  Resultado  /d/enhanced/video.mp4
```

Cómo leerlo: ataca el paso con más porcentaje (si domina `IA`, el límite es la GPU: menos `--scale` o `--model fast`; si domina `codificar`, la CPU: `--crf` más alto). Un `real/estimado` lejos de 1 indica que la estimación no está calibrada en tu equipo (ver `benchmark`).

---

## Cómo funciona

### Pipeline de un video (modo `ai`, con `--filtro` y `--fps`)

```
 video.mp4
    │
    ▼
 probe (ffprobe: resolución, fps, duración, audio, rotación)
    │
    ▼
 medir color (5 cuadros repartidos; una sola vez, sobre el original)
    │      → balance de blancos y niveles automáticos
    ▼
 ┌─ por tramos de 10 s ─────────────────────────────────────────────┐
 │  extraer cuadros PNG ──► Real-ESRGAN ──► armar tramo (HEVC)       │
 │  + corrección técnica     escala x2/x3/x4   + look del filtro      │
 │    del filtro (balance,   y reconstruye     (curvas, color, LUT,   │
 │    niveles, ruido,        detalle           grano)                 │
 │    bloques)                                                        │
 │  → borra los PNG del tramo                                         │
 └───────────────────────────────────────────────────────────────────┘
    │
    ▼
 (RIFE: interpola los cuadros del tramo si hay --fps)
    │
    ▼
 unir tramos + audio original ──► <nombre>.part.mp4 ──► <nombre>.mp4
```

Modo `clean` (una sola pasada de ffmpeg, sin tramos ni GPU):

```
 probe → [medir color] → ffmpeg: desentrelazar? → ruido → nitidez
                          (+ filtro fundido en la misma cadena) → HEVC + audio → resultado
```

Con `--fps` en `clean`, la limpieza va primero y RIFE después. Con el motor `rapido` es al revés: cada tramo se interpola a la resolución original y la IA procesa los cuadros ya interpolados.

### Por qué tramos de 10 s

Extraer todos los cuadros de un video largo llenaría el disco: 40 s a 30 fps son 1200 PNG de entrada y otros tantos de salida. Con tramos solo hay un tramo de PNG a la vez (pico de ~1 GB para 576x1024 x2). Además cada tramo terminado queda guardado:

```
 video de 40 s  →  5 tramos de 10 s ... (el tamaño es CHUNK_SECONDS en enhancer/frames.py)
 [1][2][3] ✗ Ctrl+C      repites el comando → retoma en el [3] (el tramo a medias se rehace entero)
```

### Motor rápido (`--model rapido`, por defecto en `ai`)

Un video de 56 s (592x1280, 1684 cuadros) con `--filtro invierno --estabilizar suave` tarda unos 2,5 a 4 min, en vez de ~34 min con `fast`. Cómo: no escribe PNG. Un ffmpeg de CPU decodifica, estabiliza y aplica el filtro; Python pasa a la GPU (OpenVINO, INT8) el 60 % de la resolución (`--ia-entrada`), la red `realesr-animevideov3` la agranda x4 y un segundo ffmpeg la mezcla (50 % por defecto, `--ia-mezcla`) con el original escalado x2 con lanczos (así no queda aspecto de cera) aplica un realce suave (`cas`) y codifica con la GPU. Trabaja en tramos de 15 s (dos a la vez) que se unen al final: Ctrl+C conserva los terminados. Un perro guardián aborta con un error claro si una tubería se detiene. La primera vez con un tamaño nuevo construye y cuantiza la red (~40 s, queda en `vendor/models/openvino/`). `./install.sh` instala OpenVINO, NNCF y los pesos oficiales.

Para que haya menos "hervor" de compresión y parpadeo, antes de la IA se aplica una reducción de ruido temporal suave (`atadenoise`; se omite si el filtro ya limpia fuerte: `alta` o 25 puntos o más) y a la salida de la IA un promedio temporal que solo actúa en los píxeles que casi no cambian, así que lo que se mueve no deja estela. Con `--debug`, la sección `[pulido]` da el parpadeo en zonas quietas de la entrada y de la salida (niveles sobre 255; comparable entre corridas del mismo video y filtro). Para comparar sin el pulido: `ENHANCE_DENOISE=none ENHANCE_AI_STABLE=none`. Esto es para `rapido`; `calidad` usa otro pulido (ver abajo).

### Modo calidad (`--model calidad`)

Para video real de calidad media o buena. Es el motor rápido con otra red: `realesr-general-x4v3` (entrenada con imágenes reales, mezclada al 50 % con su variante sin reducción de ruido para conservar textura), viendo el 100 % de la resolución y pesando un 60 % en la mezcla. Para no dejar el agua, la bruma o la piel como plástico, no aplica reducción de ruido previa, estabiliza la salida de la IA con umbrales la mitad de fuertes y devuelve el detalle fino del original (80 % de `original − original desenfocado`, con tope suave; `ENHANCE_DETAIL=0` lo apaga). En la iGPU Arrow Lake va a ~1,7 cuadros/s a 720x1280 (10 s de video: 3 a 4 min; 30 s: unos 9 min), más unos 3 min la primera vez de cada tamaño para preparar el modelo INT8. Es el que conviene si la espera no importa; `rapido` sigue siendo el de diario.

### El modelo de IA (Real-ESRGAN)

Super-resolución: una red neuronal recibe cada cuadro y devuelve uno de mayor resolución **inventando detalle plausible** (bordes, textura), no solo estirando píxeles como haría un reescalado normal.

- **Modelo `fast` = `realesr-animevideov3`.** Elegido porque es rápido y suaviza los bloques de compresión típicos de WhatsApp. Se probó contra `realesr-general-x4v3`, que realzaba esos bloques como si fueran detalle. `quality` (`realesrgan-x4plus`) solo existe a x4: para x2/x3 escala x4 y reduce con ffmpeg (lanczos), de ahí que sea ~10x más lento.
- **Ejecución:** `realesrgan-ncnn-vulkan` corre sobre Vulkan en la GPU integrada Intel (no hay CUDA). Hilos y tile se ajustan con `benchmark`.
- **Escala:** x2/x3/x4; el lado largo nunca pasa de 3840 px. Un original de más de 1920 px de lado largo se salta ("ya es de alta resolución").
- **Velocidad medida** (Arrow Lake iGPU, 576x1024): `fast` x2 ~1,15 fps (el benchmark midió 1,13). Un video de 40 s a 30 fps tarda del orden de 17 a 30 min. El benchmark confirmó que la configuración por defecto (`-j 1:2:2 -t 0`) ya era la óptima.

### RIFE: más cuadros por segundo

Interpolación: dados dos cuadros consecutivos, la red dibuja el cuadro que iría en medio.

```
 30 fps:  A     B     C          60 fps:  A  a|b  B  b|c  C
              ↓ RIFE inventa el intermedio (a|b entre A y B)
```

- Modelo `rife-v4.6` por Vulkan. Con razón no entera (25 → 60) también funciona.
- **Sin tirones en la unión de tramos:** cada tramo toma unos cuadros del siguiente (hasta 8, los que dejan la cuenta de salida más cercana a un entero) y descarta lo que sobra.
- **Límite conocido:** en un corte de escena brusco pueden aparecer fantasmas de uno o pocos cuadros; no detecta cortes.
- Costo medido: ~0,11 s por megapíxel de salida y cuadro.

### Filtros

Un filtro es un YAML con los controles de Lightroom en español (Básico, curva, mezcla de colores, gradación, LUT, detalle, efectos) que se traduce a una cadena de filtros de ffmpeg. El orden es el de un colorista:

```
 corrección (parpadeo, bloques, ruido, balance/niveles auto)
   → básico (exposición, temperatura, contraste...) → curva → mezcla de colores
   → gradación → LUT → detalle (nitidez, bandas) → efectos (viñeta, B/N, grano)
```

En video, todo el color puntual (balance, niveles, básico, curva, mezcla, gradación, LUT) se hornea una vez en un HaldCLUT que se guarda en la carpeta de trabajo y se aplica con `haldclut` (unas 6 veces más rápido, visualmente idéntico); si el horneado falla se usa la cadena normal.

Se parte en dos fases:

```
 PRE  (antes de la IA, al extraer)      POST (después de la IA, al armar el tramo)
 parpadeo, bloques, ruido, balance,     básico, curva, mezcla, gradación, LUT,
 niveles                                nitidez, viñeta, B/N, grano
```

Por qué: la IA debe recibir una imagen limpia y bien balanceada (no confunde ruido con detalle), y el look va después porque la IA no lo "deshace"; además se funde en la misma codificación del tramo, así que el video se codifica una sola vez. Balance de blancos y niveles se miden una vez por archivo (5 cuadros).

- **LUT de película:** `documental`, `ektar-vivo`, `retro-70` y `teal-naranja` usan un HaldCLUT de RawTherapee (`--luts`). Se mezclan con `intensidad` < 100 para no pasarse (50 queda a medio camino entre el original y el LUT).
- **Regla de piel:** los filtros de color no suben la saturación de naranja/rojo por encima de +10, no bajan su luminancia ni usan saturación de gradación en sombras mayor a 20 (un test lo verifica).
- **Orden de la lista:** `familia` y `orden` (0–99, de suave a fuerte) ordenan terminal, vistas previas, editor y `--help`; `normal` va primero y `bn` al final.
- Editar un valor reprocesa lo hecho con ese filtro; editar comentarios, no (huella de los valores normalizados).

### Calidad y codificación

Encode final HEVC por hardware (`hevc_vaapi`, `qp = crf + 4`, así `--crf 18` → `qp 22`, misma calidad medida con ~18 % menos tamaño) cuando está disponible (`doctor` lo dice; `--codificador cpu` lo evita y si el hardware falla se repite solo en CPU). Respaldo y modo `cpu`: `libx265`, `-crf 18`, `-preset medium`, 10 bits (`yuv420p10le`), etiqueta `hvc1`. El audio se copia sin recodificar; se conservan metadatos, rotación y fecha del original. Cada resultado se escribe como `<nombre>.part.<ext>` y se renombra al terminar: nunca queda un archivo a medias con el nombre final.

### Estabilización (en desarrollo, `--estabilizar`)

Tiembla la cámara → se estima el movimiento y se compensa con vidstab. En `ai`/`--fps`, que trabajan por tramos, el truco es no crear saltos entre ellos:

```
 1. analizar el video ORIGINAL completo una vez  → .trf (se reutiliza al repetir el comando)
 2. por tramo: decodificar con cuadros de margen, usar solo su porción del .trf renumerada
 3. zoom mínimo calculado una vez para todo el video (sin bordes negros)
 4. recortar el margen
```

Evidencia (video sintético de 25 s): diferencia media contra una sola pasada 0,0005 sobre 255 con margen; sin margen y con zoom por tramo, 18 con saltos visibles en cada borde. La estabilización va antes del filtro PRE y de la IA, que reciben cuadros ya alineados. Estado: el módulo `enhancer/stabilize.py` existe; falta conectarlo a la CLI y las etapas (`openspec/changes/estabilizacion/`).

### Estimaciones y calibración

`--dry-run` y la barra de tiempo estiman con pesos por etapa (segundos por megapíxel-cuadro; p. ej. `fast` x2: 2,7 s a 0,59 MP de referencia; el costo crece con (factor/2)²). Al terminar cada etapa de IA se guarda la velocidad real (por modelo, escala y tamaño) y la próxima estimación la usa; el plan dice si está calibrada. `benchmark` guarda además la mejor configuración de hilos y tile.

Archivo: `~/.config/enhance/calibracion.json` (respeta `XDG_CONFIG_HOME`; `ENHANCE_CALIBRATION` cambia la ruta). Borrarlo equivale a no tener calibración; `doctor` muestra su fecha.

### Editor de filtros

`enhance.py editor` (o el comando propio `uv run enhance-editor [imagen-o-video]`) levanta un servidor local (solo 127.0.0.1) y una página. La vista previa la renderiza el servidor con **el mismo motor** que procesa los videos, sobre una versión de ~1080 px: lo que ves es lo que obtienes (WYSIWYG). Incluye curvas gráficas, selectores con miniaturas (`POST /api/thumbs`), zoom y divisor antes/después.

Reproducción de 5 s: tú eliges dónde empieza, no dónde termina. Si no quedan 5 s, la ventana se corre hacia atrás para terminar en el final y el cursor salta al nuevo inicio:

```
 video de 11 s, cursor en 10 s:  quedan 1 s  →  se reproduce 6 → 11 (5 s) y el cursor pasa a 6
```

El clip usa ~540 px y no lleva audio. Cambiar un control lo deja desactualizado; se regenera con ▶. Guardar valida con el mismo esquema y escribe `shared/filtros/<nombre>.yaml` con comentarios de rango. Detalle en [shared/tools/html/README.md](shared/tools/html/README.md).

### Mapa del código

`video/` es la herramienta de video:

```
enhance.py                  punto de entrada → enhancer.cli.main()
enhancer/
├── cli.py, options.py      argumentos → Options (inmutable, con huella)
├── discovery.py            arma los trabajos y sus rutas de salida
├── runner.py, state.py     recorre archivos y arma la cadena; diario para continuar
├── stages/
│   ├── clean.py            limpieza ffmpeg (una pasada)
│   ├── upscale.py          Real-ESRGAN (video e imagen)
│   ├── interpolate.py      RIFE
│   └── filter.py           filtro de color cuando no hay otra etapa
├── frames.py               extraer y armar cuadros por tramos (CHUNK_SECONDS)
├── encode.py               encode HEVC final y mux de audio
├── stabilize.py            estabilización (libvidstab)
├── calibration.py, benchmark.py   velocidades aprendidas y ajuste de GPU
├── runlog.py, ui.py        --log y pantalla/resumen con rich
└── doctor.py               diagnóstico
```

`shared/` es el paquete `enhance_shared`, común a las herramientas:

```
src/enhance_shared/
├── grading/                filtros: schema.py (YAML), mapping.py, graph.py (pre/post), analysis.py (medir color)
├── editor/                 servidor y render del editor visual
├── preview.py, preview_html.py   vistas previas de filtros
├── tools.py                ejecución de procesos y binarios de vendor/
├── probe.py                ffprobe → MediaInfo
├── formats.py, media.py    formatos de entrada válidos y búsqueda de archivos
└── debug.py, vulkan.py     diagnóstico --debug y detección de GPU
filtros/                    filtros YAML incluidos
tools/html/                 interfaz del editor
```

`install.sh` (dependencias, `.venv` y `vendor/`) está en `enhance/`; `vendor/video/` tiene binarios y modelos y `vendor/luts/` los LUT de película.

## Más documentación

- [shared/filtros/README.md](shared/filtros/README.md): formato y controles de los filtros.
- [shared/tools/html/README.md](shared/tools/html/README.md): editor de filtros.
- [docs/arquitectura.md](docs/arquitectura.md): contratos entre módulos.
- [docs/investigacion-filtros.md](docs/investigacion-filtros.md): investigación detrás de los filtros.
