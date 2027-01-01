# Arquitectura de enhance

Documento de referencia para todos los changes de OpenSpec. Define la estructura, los
contratos entre módulos y qué change es dueño de cada pieza, para que varios changes
se implementen en paralelo sin pisarse.

## Objetivo de la versión 1

Mejorar la calidad de videos **en la máquina local**, sin
servicios en la nube y sin GPU NVIDIA:

| Modo | Herramienta | Qué hace | Costo |
|---|---|---|---|
| `clean` (por defecto) | filtros de ffmpeg | desentrelaza, quita ruido, da nitidez | rápido, CPU |
| `ai` | Real-ESRGAN (ncnn-vulkan) | escala ×2/×3/×4 reconstruyendo detalle | lento, GPU Intel por Vulkan |
| `--fps N` (con cualquier modo) | RIFE (ncnn-vulkan) | interpola cuadros (30 → 60) | medio, GPU por Vulkan |

## Uso

```bash
./install.sh                                   # en enhance/: dependencias + binarios en vendor/
cd video                                       # el resto, desde enhance/video/
python3 enhance.py doctor                      # revisa que todo esté listo
python3 enhance.py <input> <output> [opciones]
```

- `<input>`: un video o una carpeta; de la carpeta solo se leen los videos del primer nivel
  (`formats.VIDEO_FORMATS`). Una imagen como entrada sale con código 2. Nunca se modifica.
- `<output>`: siempre una carpeta. Dentro se crea `enhanced/` (sin subcarpetas).
- Ctrl+C guarda el avance; repetir el mismo comando continúa.

Opciones de la v1:

| Opción | Valores | Por defecto |
|---|---|---|
| `--mode` | `clean`, `ai` | `clean` |
| `--preset` | `light`, `medium`, `strong` (intensidad del modo clean) | `medium` |
| `--estabilizar` | `suave`, `normal`, `fuerte`, `tripode`; sin valor = `normal` (cualquier modo; `--stabilize` es su alias). `tripode` recorta mucho si hay paneos | apagado |
| `--scale` | `2`, `3`, `4` (modo ai) | `2` |
| `--model` | `rapido` (streaming OpenVINO, `enhancer/stream.py` y `ai_openvino.py`; tramos de 3 a 15 s según la duración (al menos 4 si dura 12 s o más, `segment_length`); un tramo que falla se reintenta una vez tras recompilar el modelo, y el vigilante de avance se adapta al ritmo medido, 30 a 120 s), `calidad` (el mismo streaming con `realesr-general-x4v3` mezclada al 50 % con `wdn`, `ai_openvino.NETWORKS`; entrada 100 %, mezcla 60, pulido suave y detalle del original, `stream.RECIPES`), `fast` (realesr-animevideov3 ncnn), `quality` (realesrgan-x4plus; las fotos de `rapido`/`calidad` usan esta con mezcla 85 y `cas`, `upscale.photo_blend_command`) | `rapido` |
| `--ia-mezcla` | 0–100 (peso de la IA; en `blend` de ffmpeg `all_opacity` pesa la primera entrada, la fuente, por eso se pasa `1 - mezcla`) | `50` rapido, `60` calidad, `85` fotos |
| `--ia-entrada` | 50–100 (% de la resolución de entrada que ve la IA; más = más detalle y más lento) | `60` rapido, `100` calidad |
| `--fps` | entero, p. ej. `60` | sin cambio |
| `--crf` | 0–51 (calidad del encode final, menor es mejor) | `18` |
| `--dry-run` | bandera: muestra el plan y la estimación sin procesar | apagado |

## Estructura

`enhance/` es un contenedor: cada herramienta vive en su carpeta y comparten `vendor/`, el
instalador y el entorno de Python (workspace de uv con raíz en `enhance/`; un `.venv` y un
`uv.lock`). `shared/` es el paquete `enhance-shared` (se importa como
`enhance_shared`), instalado en modo editable; `image/` es el paquete `enhance-image` (se importa
como `imager`).

```
enhance/
├── install.sh              # único: ./install.sh [video] [image] [--luts]
├── pyproject.toml          # raíz del workspace de uv (members)
├── uv.lock
├── README.md               # guía de uso en español
├── docs/arquitectura.md    # este documento
├── openspec/, lab/
├── vendor/                 # ignorado por git; lo llena install.sh
│   ├── video/              # bin/ y models/{realesrgan,rife,openvino}
│   ├── image/              # weights/ (.pth) e ir/ (OpenVINO) de la herramienta de foto
│   └── luts/               # películas (rawtherapee/), compartidas
├── shared/                 # común a las herramientas
│   ├── pyproject.toml      # paquete enhance-shared (comando enhance-editor)
│   ├── src/enhance_shared/
│   │   ├── tools.py            # localiza binarios y ejecuta procesos (cancelables)
│   │   ├── probe.py            # ffprobe → MediaInfo
│   │   ├── formats.py          # VIDEO_FORMATS e IMAGE_FORMATS: la única lista válida
│   │   ├── media.py            # kind_of(path), list_files(entrada, formatos) y list_media, un solo nivel
│   │   ├── debug.py            # colector de --debug
│   │   ├── vulkan.py           # ¿ffmpeg puede abrir la GPU?
│   │   ├── preview.py          # vistas previas y elección de filtro
│   │   ├── preview_html.py     # página de las vistas previas
│   │   ├── grading/            # filtros (ver "Filtros")
│   │   ├── editor/             # servidor y render del editor visual
│   │   └── testing.py          # medios sintéticos para los tests de todos los paquetes
│   ├── filtros/            # filtros YAML
│   ├── tools/html/         # interfaz del editor
│   └── tests/
├── image/                  # herramienta de foto; `uv run image/enhance.py` (ver "Herramienta de imagen")
└── video/                  # herramienta de video; desde aquí `uv run enhance.py`
    ├── enhance.py          # punto de entrada: solo llama a enhancer.cli.main()
    ├── pyproject.toml      # paquete enhance-video: dependencias, pytest y ruff
    ├── enhancer/
    │   ├── __init__.py
    │   ├── cli.py              # argparse → Options; subcomandos; arranca runner
    │   ├── options.py          # dataclass Options (inmutable) + validación
    │   ├── discovery.py        # arma Jobs con su ruta de salida (usa enhance_shared.media)
    │   ├── state.py            # diario de avance para continuar tras Ctrl+C
    │   ├── runner.py           # recorre Jobs, arma la cadena de etapas, maneja errores
    │   ├── ui.py               # pantalla rich (progreso, activos, listos)
    │   ├── doctor.py           # chequeo de dependencias y GPU Vulkan
    │   ├── calibration.py      # ajuste de GPU y velocidades aprendidas (calibracion.json)
    │   ├── benchmark.py        # subcomando `benchmark`: mide tile/hilos y guarda la mejor config
    │   ├── encode.py           # argumentos comunes de encode final y mux de audio
    │   ├── frames.py           # extraer/reensamblar cuadros por tramos (chunks)
    │   ├── stabilize.py        # estabilización (libvidstab): fuerzas, análisis único, alineación por tramo
    │   └── stages/
    │       ├── __init__.py     # build_chain(options) -> list[Stage]
    │       ├── base.py         # Protocol Stage + tipos compartidos
    │       ├── clean.py        # etapa ffmpeg
    │       ├── upscale.py      # etapa Real-ESRGAN (video e imagen)
    │       └── interpolate.py  # etapa RIFE
    └── tests/
```

Dependencias: `video` (y `image`) importan de `enhance_shared`; `shared` nunca importa de una
herramienta.

## Herramienta de imagen (`image/`, change `imagen`)

```
image/
├── enhance.py          # punto de entrada → imager.cli.main()
├── build_ir.py         # .pth → OpenVINO; solo lo ejecuta install.sh, con torch desechable
├── imager/
│   ├── cli.py          # argumentos, rutas, filtro, reinicio tras cuelgue de GPU
│   ├── runner.py       # descubre fotos, procesa una a una, --log/--debug/--dry-run, resumen
│   ├── journal.py      # <salida>/.enhance/imagen.json (continuar)
│   ├── photo.py        # leer/escribir: EXIF, HEIC, 8/16 bits
│   ├── plan.py         # factor, modelos y tope según el tamaño
│   ├── detect.py       # cuadrícula de bloques y calidad JPEG → fuerza de la limpieza
│   ├── tiles.py        # tiles solapados y validación de cada uno
│   ├── engine.py       # OpenVINO en la GPU, tiempo límite de 90 s
│   ├── pipeline.py     # FBCNN (según el daño) → promedio x4plus + RealPLKSR → detalle
│   ├── detail.py       # devuelve la textura fina del original
│   ├── look.py         # filtro compartido, en RGB de 16 bits
│   ├── previews.py     # --filtro sin nombre (usa enhance_shared.preview)
│   ├── models.py, resample.py, options.py, doctor.py
└── tests/
```

La receta viene de `lab/imagen/RESULTADOS.md`. `look.py` usa `grading.build_graph(..., vulkan=False)`
y cambia el `format=yuv420p10le` final por `gbrp16le`, porque el grafo compartido está pensado para
video.

## Dueños por change

Rutas de módulos relativas a `enhance/video/`, como estaban al implementarse; `tools.py`,
`probe.py`, `debug.py` y `grading/` viven hoy en `shared/src/enhance_shared/`.

| Change | Módulos que crea | Depende de | Ola |
|---|---|---|---|
| `instalacion-y-diagnostico` | `install.sh`, `vendor/` (layout), `enhancer/doctor.py`, `.gitignore` | contratos de este documento | 1 |
| `nucleo-cli` | `enhance.py`, `pyproject.toml`, `cli.py`, `options.py`, `discovery.py`, `probe.py`, `tools.py`, `state.py`, `runner.py`, `ui.py`, `encode.py`, `stages/base.py`, `stages/__init__.py`, `tests/conftest.py` | contratos de este documento | 1 |
| `modo-limpieza` | `stages/clean.py` | `nucleo-cli` | 2 |
| `modo-ia` | `frames.py`, `stages/upscale.py` | `nucleo-cli`, `instalacion-y-diagnostico` | 2 |
| `interpolacion-fps` | `stages/interpolate.py` | `modo-ia` (usa `frames.py`) | 3 |
| `gestion-con-uv` | `pyproject.toml` (`[project]`), `uv.lock`, guardia de arranque en `enhance.py`; ajusta `install.sh`, `doctor.py` y README | `instalacion-y-diagnostico`, `nucleo-cli` | 3 |

Las dos changes de una misma ola se implementan en paralelo. `README.md` lo crea
`nucleo-cli` con la sección general; cada change agrega su propia sección.
`stages/__init__.py` lo crea `nucleo-cli` con un registro que tolera etapas aún no
implementadas (ver "Registro de etapas").

## Contratos

Son la interfaz entre changes. Se implementan tal cual; cambiar uno es una decisión
explícita en el design del change que lo posee.

### `options.py`

```python
@dataclass(frozen=True)
class Options:
    mode: Literal["clean", "ai"] = "clean"
    preset: Literal["light", "medium", "strong"] = "medium"
    stabilize: str | None = None   # fuerza: suave, normal, fuerte, tripode (None: sin estabilizar)
    scale: Literal[2, 3, 4] = 2
    model: Literal["fast", "quality"] = "fast"
    fps: int | None = None
    crf: int = 18
    dry_run: bool = False

    def fingerprint(self) -> str: ...   # hash estable de lo que afecta al resultado (no dry_run)
```

### `probe.py`

```python
@dataclass(frozen=True)
class MediaInfo:
    kind: Literal["video", "image"]
    width: int
    height: int
    duration: float | None        # segundos; None en imágenes
    fps: float | None             # avg_frame_rate; None en imágenes
    frame_count: int | None       # estimado si el contenedor no lo trae
    interlaced: bool              # field_order distinto de progressive/unknown
    has_audio: bool
    audio_codec: str | None
    rotation: int                 # 0/90/180/270 desde side data

def probe(path: Path) -> MediaInfo   # lanza ProbeError si ffprobe no puede leerlo
```

### `tools.py`

```python
VENDOR = Path(__file__).resolve().parents[3] / "vendor"   # enhance/vendor

class ToolMissing(Exception): ...     # mensaje en español con cómo instalarlo
class ToolFailed(Exception): ...      # incluye comando, código de salida y la cola de stderr
class Cancelled(Exception): ...

def find(name: str) -> Path
    # Busca primero en vendor/video/bin/<name> y luego en PATH. Lanza ToolMissing.

def models_dir(tool: str) -> Path
    # vendor/video/models/<tool>/ ; lanza ToolMissing si no existe.

def run(cmd: Sequence[str | Path], *, cancel: threading.Event,
        on_line: Callable[[str], None] | None = None, cwd: Path | None = None) -> None
    # Ejecuta sin shell, en su propio grupo de procesos. Llama on_line con cada línea de
    # stderr/stdout. Si cancel se activa, termina el proceso (SIGTERM, luego SIGKILL a los
    # 5 s) y lanza Cancelled. Si sale con código != 0 lanza ToolFailed.

def ffmpeg_progress(total_seconds: float, report: Callable[[float], None]) -> Callable[[str], None]
    # Devuelve un on_line que interpreta `-progress pipe:1` (out_time_us) y reporta 0..1.
```

### `stages/base.py`

```python
@dataclass(frozen=True)
class Progress:
    step: str                          # paso en español: "extraer cuadros", "escalar con IA"
    fraction: float | None             # avance de la ETAPA completa, 0..1
    chunk: tuple[int, int] | None = None            # (número desde 1, total de tramos)
    chunk_span: tuple[float, float] | None = None   # (inicio, fin) en segundos del video
    done: float | None = None          # unidades hechas en este paso
    total: float | None = None
    unit: str = "cuadros"              # "cuadros" o "s" (segundos de video, modo clean)
    note: str | None = None            # avisos puntuales ("factor reducido a x2")

Report = Callable[[Progress], None]    # la velocidad no viaja: la calculan pantalla y log

class Trace(Protocol):                 # recibe cada comando externo; NullTrace no hace nada
    def command(self, cmd: Sequence[str], seconds: float, code: int | None, tail: str) -> None: ...

@dataclass(frozen=True)
class StageContext:
    options: Options
    workdir: Path                 # carpeta propia y persistente de esta etapa para este archivo
    cancel: threading.Event
    report: Report
    trace: Trace = NullTrace()    # RunLog con --log
    def run(self, cmd, on_line=None, cwd=None) -> None: ...
        # delega en tools.run con ctx.cancel y registra comando, duración, código y cola de stderr

class Stage(Protocol):
    name: str                                          # "clean", "upscale", "interpolate"
    def skip_reason(self, info: MediaInfo, options: Options) -> str | None: ...
        # None = la etapa procesa este archivo; un texto en español = se salta con ese motivo
        # (p. ej. "las fotos solo se mejoran con --mode ai", "ya es de alta resolución",
        # "ya tiene 60 fps o más"). Reemplaza a un accepts() booleano para que el runner
        # pueda mostrar y registrar por qué no se procesó.
    def output_suffix(self, info: MediaInfo) -> str: ... # ".mp4" para video, ".png" para imagen
    def weight(self, info: MediaInfo, options: Options) -> float: ...  # costo estimado (segundos aprox.)
    def run(self, src: Path, dst: Path, info: MediaInfo, ctx: StageContext) -> None: ...
```

Reglas de una etapa:

- Las etapas y `frames.py` ejecutan procesos con `ctx.run(...)`, nunca con `tools.run` directo, para
  que el log (`--log`) vea todos los comandos.

- Si una etapa se salta pero otras de la cadena sí aplican, el runner pasa el archivo tal cual
  a la siguiente etapa. Si ninguna aplica, el archivo queda como "saltado" con el motivo de la
  primera etapa (no es un fallo).
- Lee `src`, escribe `dst` completo. Nunca toca `src`.
- Puede reutilizar lo que dejó en `ctx.workdir` en una corrida anterior (continuar a
  medio archivo); el runner borra el workdir cuando el archivo termina bien.
- Revisa `ctx.cancel` entre pasos largos y deja que `Cancelled` suba.
- Conserva el audio original (copia si el contenedor lo admite; si no, AAC 192k) y los
  metadatos (`-map_metadata 0`). Eso lo resuelve `encode.py`.

### `stages/__init__.py`: registro de etapas

```python
def build_chain(options: Options) -> list[Stage]
```

Orden de la cadena: `clean` si `mode == "clean"`, `upscale` si `mode == "ai"`, y luego
`interpolate` si `fps` está definido. (Escalar antes de interpolar: RIFE es mucho más
barato que Real-ESRGAN, así que conviene que Real-ESRGAN procese menos cuadros.)

Excepción, motor `rapido` (streaming): no hay etapa `interpolate`. `stream.py` interpola cada
tramo a la resolución original **antes** de la IA (`interpolation.py`): decodifica a PNG
(con anticipación del tramo siguiente), RIFE, y la tubería lee esos cuadros a `N` fps. RIFE y
la IA se turnan en la GPU. `ENHANCE_INTERPOLADOR=minterpolate` (interno) usa ffmpeg.

Las etapas se importan de forma perezosa por nombre. Si un módulo aún no existe, se lanza
`NotImplementedError` con un mensaje claro en español, para que `nucleo-cli` funcione y se
pruebe antes que las etapas.

### `encode.py`

```python
def video_args(options: Options) -> list[str]
    # libx265, -crf options.crf, -preset medium, -pix_fmt yuv420p10le, -tag:v hvc1
def audio_args(info: MediaInfo) -> list[str]
    # -c:a copy si audio_codec ∈ {aac, mp3, ac3, eac3, opus, alac}; si no, -c:a aac -b:a 192k
def mux_args(audio_source: Path) -> list[str]
    # mapea el video nuevo + el audio y los metadatos del original
```

### `frames.py` (dueño: `modo-ia`)

Procesa el video por **tramos** de N segundos (por defecto 10) para acotar el disco y
poder continuar a medio archivo:

```python
@dataclass(frozen=True)
class Chunk:
    index: int
    start: float
    duration: float

def plan_chunks(info: MediaInfo, seconds: float = 10.0) -> list[Chunk]
def extract(src: Path, chunk: Chunk, out_dir: Path, ctx: StageContext) -> int   # PNG numerados; devuelve cuántos
def assemble(frames_dir: Path, fps: float, dst: Path, ctx: StageContext) -> None # tramo de video sin audio
def concat(parts: Sequence[Path], audio_source: Path, info: MediaInfo, dst: Path, ctx: StageContext) -> None
def process_by_chunks(src, dst, info, ctx, transform: Callable[[Path, Path, Chunk], None], out_fps: float) -> None
    # Para cada tramo pendiente: extrae → transform(in_dir, out_dir, chunk) → ensambla → borra PNG.
    # Un tramo terminado deja un marcador en workdir y no se repite.
```

`interpolacion-fps` reutiliza `process_by_chunks` con otro `transform`.

Firmas reales tras `modo-ia`:

- `extract(src, chunk, out_dir, ctx, *, fps)`: los cortes caen en números de cuadro exactos
  (`frame_span(chunk, fps)`), así que los tramos no acumulan desfase.
- `process_by_chunks(src, dst, info, ctx, transform, out_fps, video_filter=None)`: extrae cada
  tramo a `fps` constante como `frame_%06d.png` en `in_dir`. `transform(in_dir, out_dir, chunk)`
  debe dejar en `out_dir` (ya creado) cuadros `frame_%06d.png` numerados desde 1, a `out_fps`.
  Para duplicar fps se pasa `out_fps = 2 * info.fps` y se escriben el doble de cuadros.
- `video_filter` se aplica al ensamblar (p. ej. la reducción lanczos del modelo `quality`).
- `assemble` recorta a dimensiones pares (yuv420p10le). Índices de tramo desde 0.
  `CHUNK_SECONDS = 10`. `count_frames(dir)` sirve para medir avance.
- Estabilización (`estabilizacion`): `prepare_stabilizer(src, info, ctx)` analiza el movimiento
  UNA vez sobre el original (`stabilize.analyze` → `motion.trf` ASCII en el workdir de la etapa,
  reutilizado al reanudar) y calcula el zoom global (`probe_zoom`). `process_by_chunks(...,
  stabilizer=...)` y `extract(..., stabilizer=...)` decodifican cada tramo con margen
  (`smoothing + 2` cuadros a cada lado), le pasan solo su porción del `.trf` renumerada, aplican
  `vidstabtransform` con el zoom global y recortan el margen con `trim`, todo ANTES del filtro
  `pre`. Solo la primera etapa de la cadena estabiliza (`StageContext.skip_stabilize` en las
  demás); `clean` usa el mismo análisis y una sola pasada. El resultado (`MotionStats`) viaja en
  `Progress.motion` hacia el registro y el resumen final.
- El transform solo recibe `(in_dir, out_dir, chunk)`: si necesita el archivo original (p. ej. un
  cuadro extra del tramo siguiente), lo captura en un closure desde `run()`.

### `state.py`

```python
class Journal:
    def __init__(self, root: Path, fingerprint: str): ...   # <output>/.enhance/journal.json
    def status(self, rel: str) -> Literal["pending", "done", "failed"]: ...
    def mark(self, rel: str, status: str, detail: str = "") -> None: ...  # escribe de forma atómica
    def workdir(self, rel: str, stage: str) -> Path: ...    # <output>/.enhance/work/<hash(rel)>/<stage>/
```

Si `fingerprint` cambia (otras opciones), los archivos ya hechos se vuelven a procesar y el
trabajo intermedio se descarta.

### Salida

```
<output>/enhanced/
├── <nombre>.mp4
├── enhance.log          # una línea por archivo: estado, duración, resolución antes → después
└── failed.md            # solo si hubo fallos: archivo y motivo
<output>/.enhance/       # estado oculto; borrar al terminar si se quiere
```

- El archivo final se escribe primero como `<nombre>.part.<ext>` y se renombra al terminar (atómico).
- Se copia el `mtime` del original al resultado.
- Si el destino ya existe y el diario dice `done` con el mismo fingerprint, se salta.

### Convenciones fijadas al implementar `nucleo-cli`

- **Etapas sin estado:** todo lo que depende de las opciones lo reciben como argumento
  (`skip_reason`, `weight`) o por `ctx.options` (`run`); no guardan opciones en la instancia.
- **Clase de cada etapa:** `enhancer/stages/<name>.py` define `<Name>Stage` (`CleanStage`,
  `UpscaleStage`, `InterpolateStage`) con constructor sin argumentos; `build_chain` la importa
  de forma perezosa. Las opciones llegan por `ctx.options` y por el argumento de `skip_reason`.
- **`mux_args(audio_source)`** devuelve `-i <original> -map 0:v:0 -map 1:a:0? -map_metadata 1
  -movflags +faststart`: el video nuevo es la entrada 0 y estos argumentos van después de él.
- **`MediaInfo.rotation`** son los grados en sentido horario para verlo derecho
  (`-display_rotation -90` → 90). `width`/`height` son los guardados, sin intercambiar: quien
  necesite el tamaño visible lo intercambia para 90/270.
- **Errores en una etapa:** `Cancelled` deja el archivo pendiente; `ToolMissing` aborta la
  corrida (código 3); cualquier otra excepción marca solo ese archivo como fallido con la primera
  línea del mensaje, así que los mensajes deben ser una línea clara en español.
- **Cadena de varias etapas:** el runner vuelve a leer con `probe` cada archivo intermedio, así
  que la etapa siguiente recibe el `MediaInfo` real.
- **`Job`** es `Job(src, rel, dst, kind)`; los motivos de salto los calcula el runner tras el
  `probe`, preguntando a cada etapa con `skip_reason`.

## Diagnóstico (`--debug`, change `modo-debug`)

`enhance_shared/debug.py` escribe `<nombre>.debug.log` junto al resultado (`--debug` implica `--log` y no
entra en la huella). Cada change agrega sus datos al colector que ya recibe, `StageContext.debug`
(un `NullDebug` sin costo cuando la bandera está apagada):

```python
ctx.debug.event("arranque", "vistas", "24 en paralelo")   # un dato (se guardan todos)
ctx.debug.samples("fps", "cuadro_ms", 12.5)               # distribución: mín/mediana/p95/máx
with ctx.debug.timer("arranque", "vistas_s"):             # segundos del bloque, como muestra
    ...
if ctx.debug.enabled:                                      # protege lo que cueste calcular
    ...
```

Componentes (secciones en este orden): `entorno`, `tramos`, `ia`, `filtro`, `estabilizacion`,
`recomendacion`, `arranque`, `fps`, `codificador`; sin datos dicen "no se usó". El sufijo `_s`,
`_ms` o `_pct` de la clave indica la unidad. Las reglas de `[sugerencias]` viven en
`debug.suggestions` y leen solo lo registrado.

### Trabajo adelantado (`prefetch.py`)

Mientras el usuario elige el filtro, un hilo analiza el movimiento del primer video (en una
carpeta temporal) y compila la red de IA ya construida. `StageContext.prefetch` lo entrega a la
etapa: `deliver` espera, copia el `.trf` y el zoom a su carpeta de trabajo y el camino normal los
encuentra en caché; `wait_model` evita compilar dos veces a la vez.

## Filtros (grading)

Paquete `enhance_shared/grading/` (change `filtros`). Filtros YAML en `enhance/shared/filtros/`, controles de
Lightroom en español, traducidos a un único filtergraph de ffmpeg usado igual para vistas previas y
video.

- `schema.py`: dataclasses inmutables por sección y `Grade`; `load_filters(directory, lut_dirs=())
  -> FilterSet` (`.filters` ordenado: `normal` primero y luego alfabético; `.errors`: archivo ->
  mensaje en español); `fingerprint(grade)` (hash de los valores normalizados; los comentarios y la
  descripción no cuentan); `is_identity(grade)`; constantes `FILTERS_DIR`, `DEFAULT_LUT_DIRS`
  (`vendor/luts/`), `NORMAL`.
- `mapping.py`: funciones puras por sección y todas las escalas como constantes con nombre.
- `graph.py`: `Graph(chain, extra_inputs, needs_vulkan)`; `build_graph(grade, measured, *, vulkan)
  -> Graph`; `ffmpeg_args(graph) -> (args globales/hw antes de las entradas, args de entradas extra)`;
  `for_still(grade)` (quita `antiparpadeo` para una imagen suelta, donde deflicker la deja negra).
  Comando típico: `[ffmpeg, *hw, "-i", src, *extra, "-vf", graph.chain, ...codificación...]`.
  `chain` es "" si no hay nada que aplicar; `extra_inputs` hoy siempre está vacío (el HaldCLUT se
  lee dentro de la cadena con `movie=`). Con `vulkan=False`, la calidad `alta` usa `nlmeans` y las
  bandas usan `deband` en CPU (`research=` fija la ventana del `nlmeans`; el motor rápido siempre
  usa `vulkan=False` y `r=5`: la iGPU es de OpenVINO y `nlmeans_vulkan` la colgaba). Sin `measured`, se omiten balance y niveles automáticos.
- `analysis.py`: `Measured(gains, black, white)`; `measure(src, info, run, *, samples=5)` donde `run`
  es un `StageContext` (usa `ctx.run`) o cualquier `callable(cmd)` (vistas previas:
  `lambda cmd: tools.run(cmd, cancel=event)`); `measure_frames(paths)` mide imágenes ya extraídas.
  Ganancias grayworld con tope de ±10 % y al 60 %; niveles por percentiles 1/99 con tope.

Orden de la cadena: antiparpadeo, quitar bloques, ruido (en el formato de origen); luego el bloque de
color en `gbrp16le` (balance y niveles medidos, tinte por zonas, exposición, temperatura, matiz,
curva, neblina, contraste/saturación, intensidad, curva del usuario, HSL, gradación, LUT, textura y
claridad, `cas`, bandas, viñeta, blanco y negro); vuelta a `yuv420p10le`; granulado solo en luma.

Hallazgos de ffmpeg 9.1 que condicionan el diseño: `colorlevels` está roto en `gbrp10le` y
`gbrp12le` (por eso se trabaja en 16 bits); `unsharp` desborda con núcleos grandes en formatos de
10 bits (la claridad y la textura corren en `yuv444p` de 8 bits, solo luma, con 13x13 como máximo);
`deflicker` deja negro un cuadro suelto; en `vignette` un ángulo mayor oscurece más.

### Protección de luces y sombras (change `proteccion-luces`)

`grading/protection.py`: `protect(grade, measured, *, enabled, run, debug) -> Protection` (`.grade` a
renderizar, recortes, `.reduced`, `.warning`). Toda herramienta lo llama una vez por archivo y pasa
`protect=enabled` a `build_graph` / `lut.prepare` / `Share`, que añaden la curva de hombro y pie
(`mapping.PROTECTION_CURVE`) al final del bloque puntual. `Measured.sample` son los píxeles
(256x256 por cuadro, vecino más próximo) sobre los que se mide; el límite es `WHITE_MARGIN` (1,5 puntos
de casi blanco > 0,98) o `BLACK_MARGIN` (3 puntos de casi negro < 0,02) sobre el original. `--sin-proteccion` lo apaga.

### El filtro en dos fases (change `filtro-en-tramos`)

`build_graph` se divide en `build_pre(grade, measured, *, vulkan)` (corrección técnica:
antiparpadeo, quitar bloques, ruido, balance y niveles medidos, tinte por zonas; sale en `rgb24`
porque son cuadros PNG) y `build_post(...)` (el look: todo lo demás, en `gbrp16le` y de vuelta a
`yuv420p10le`). `Share(grade, measured, pre, post)` dice qué parte absorbe una etapa y
`build_share(share, *, vulkan)` devuelve su grafo (pre + post juntos es exactamente
`build_graph`, que siguen usando las fotos y las vistas previas).

El filtro no es una pasada aparte cuando hay una etapa que ya codifica el video. El runner decide
por archivo (`stages.assign_filter`) y deja un `Share` en `StageContext.share`:

- el `pre` lo recibe la primera etapa que lo puede absorber (clean, upscale o interpolate): las
  etapas por tramos lo aplican en `frames.extract` (antes de la IA; también a los cuadros de
  anticipación de RIFE) y clean lo funde en su pasada;
- el `post` lo recibe la última (`frames.assemble`, tras la reducción lanczos y antes del recorte
  a medidas pares, en la misma codificación del tramo; o clean si nada le sigue);
- `FilterStage` solo queda para las fotos y para los videos sin etapa que lo absorba;
- la medición automática se hace una vez, sobre el **original**, en el runner.

El video se codifica una sola vez por tramo. El antiparpadeo trabaja dentro de cada tramo de 10 s.

## Decisiones transversales

- **Binarios precompilados en `vendor/`, no AUR.** La carpeta queda autocontenida y con
  versiones fijas. `install.sh` descarga los zip oficiales de GitHub, verifica su SHA-256
  y extrae solo lo necesario:
  - Real-ESRGAN: `xinntao/Real-ESRGAN` release `v0.2.5.0`,
    `realesrgan-ncnn-vulkan-20220424-ubuntu.zip` (unos 47 MB, incluye modelos).
  - RIFE: `nihui/rife-ncnn-vulkan` release `20221029`,
    `rife-ncnn-vulkan-20221029-ubuntu.zip` (unos 430 MB; se extrae solo `rife-v4.6`).
- **Dependencias de Python: solo `rich`** (y `pytest`/`ruff` para desarrollo), gestionadas con uv
  y fijadas en `uv.lock` (change `gestion-con-uv`). Sin PyTorch.
- **Encode final con libx265 por CPU.** El encode por hardware (VAAPI) queda fuera de la v1.
- **Límite de resolución:** el modo `ai` no produce nada mayor que 3840 px de lado
  largo. Si `scale` lo excede, se reduce el factor y se avisa; si el original ya pasa
  de 1920 px, se salta con el motivo "ya es de alta resolución".
- **Texto al usuario en español; código en inglés.**
