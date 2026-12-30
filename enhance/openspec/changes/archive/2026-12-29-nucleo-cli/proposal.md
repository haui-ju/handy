# Proposal

## Why

`enhance` necesita un núcleo común antes de poder mejorar nada: una línea de comandos, el descubrimiento de archivos, la lectura de metadatos, la ejecución cancelable de procesos externos, un diario de avance para continuar tras Ctrl+C y un runner que encadene etapas. Sin este núcleo, los changes `modo-limpieza`, `modo-ia` e `interpolacion-fps` no tienen dónde enchufarse ni forma de probarse. Este change corre en paralelo con `instalacion-y-diagnostico`, porque ambos solo dependen de los contratos de `docs/arquitectura.md`.

## What Changes

- Nuevo punto de entrada `python3 enhance.py <input> <output> [opciones]` y subcomando `doctor` (delegado a `enhancer.doctor`, que es de otro change).
- Descubrimiento recursivo de videos e imágenes, con la ruta de salida espejo bajo `<output>/enhanced/`.
- Lectura de metadatos con ffprobe (resolución, fps, entrelazado, audio, rotación).
- Ejecución de procesos externos cancelable, con progreso de ffmpeg.
- Diario de avance (`<output>/.enhance/journal.json`) con invalidación por huella de opciones y carpeta de trabajo por (archivo, etapa).
- Runner secuencial: cadena de etapas, archivos `.part` con renombrado atómico, copia de `mtime`, `enhance.log`, `failed.md`, Ctrl+C limpio, aislamiento de fallos y `--dry-run`.
- Pantalla `rich` equivalente a la de `media/ui.py` (PROGRESO, LISTOS, FALTAN, TIEMPO, barra, EN PROCESO, recientes).
- Contrato de etapas (`stages/base.py`) y registro perezoso (`stages/__init__.py`) que lanza `NotImplementedError` en español para etapas aún inexistentes.
- Argumentos de encode comunes (`encode.py`), `pyproject.toml` (pytest + ruff), fixtures de tests con videos sintéticos y la sección general del `README.md`.

## Capabilities

### New Capabilities
- `linea-de-comandos`: argumentos, valores por defecto, validación con errores en español, subcomando `doctor` y códigos de salida.
- `descubrimiento-de-medios`: qué archivos se consideran, qué se ignora, cuáles se saltan con motivo y cómo se mapea la ruta de salida.
- `sondeo-de-medios`: metadatos observables de un video o imagen y el error cuando no se puede leer.
- `ejecucion-de-procesos`: localización de binarios, ejecución cancelable, errores de herramienta y lectura del progreso de ffmpeg.
- `reanudacion-de-avance`: diario persistente, invalidación al cambiar opciones y trabajo intermedio por archivo y etapa.
- `procesamiento-por-lotes`: orden y aislamiento del procesamiento, salidas atómicas, registros, cancelación, estimación y `--dry-run`.
- `progreso-en-pantalla`: pantalla en vivo con progreso global, archivos en proceso y resultados recientes.

### Modified Capabilities

(ninguna: proyecto nuevo)

## Impact

- Código nuevo en `enhance/`: `enhance.py`, `pyproject.toml`, `README.md`, `enhancer/{__init__,cli,options,discovery,probe,tools,state,runner,ui,encode}.py`, `enhancer/stages/{__init__,base}.py`, `tests/`.
- Dependencias: Python 3.11+, `rich`, `pytest`; ffmpeg/ffprobe del sistema.
- **Fuera de alcance:** las etapas reales (`clean`, `upscale`, `interpolate`), `install.sh`, `doctor.py`, `frames.py`, procesamiento de varios archivos en paralelo, encode por hardware y GUI.
- Dependencias entre changes: ninguna previa. Paralelo con `instalacion-y-diagnostico`. Bloquea a `modo-limpieza` y `modo-ia` (ola 2), y por transitividad a `interpolacion-fps`.
