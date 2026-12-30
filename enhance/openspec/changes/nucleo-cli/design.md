# Design

## Context

Proyecto nuevo (greenfield). La arquitectura, los contratos (`Options`, `MediaInfo`, `tools`, `Stage`/`StageContext`, `Journal`, `encode`, registro de etapas) y la estructura de salida están en `docs/arquitectura.md`; este change los implementa **tal cual**, sin redefinir ninguno. Motivación en `proposal.md`; comportamiento observable en `specs/`.

Módulos de los que este change es dueño: `enhance.py`, `pyproject.toml`, `README.md` (sección general), `enhancer/{__init__,cli,options,discovery,probe,tools,state,runner,ui,encode}.py`, `enhancer/stages/{__init__,base}.py`, `tests/conftest.py` y los tests de esos módulos. No se tocan `doctor.py`, `install.sh`, `frames.py` ni `stages/{clean,upscale,interpolate}.py`.

Convenciones heredadas de `media/` (se imitan, sin importar de allí): entrada recursiva con espejo de subcarpetas, Ctrl+C que guarda y repetir que continúa, log por archivo y pantalla `rich`.

## Goals / Non-Goals

**Goals:**
- Núcleo completamente probable sin GPU ni binarios de `vendor/`, usando una etapa falsa que copia archivos.
- Código en capas pequeñas: `cli` → `runner` → (`discovery`, `probe`, `state`, `stages`, `ui`), con `tools` como única puerta a procesos externos.
- Solo biblioteca estándar más `rich`; funciones cortas, dataclasses inmutables, sin estado global.

**Non-Goals:**
- Etapas reales, instalación, diagnóstico, paralelismo entre archivos, encode por hardware, GUI.
- Cambiar contratos de `docs/arquitectura.md`.

## Decisions

### D1. Procesamiento secuencial de archivos
Un archivo a la vez; el paralelismo vive dentro de cada herramienta (hilos de ffmpeg, Vulkan).
- Alternativa: pool de N archivos. Rechazada: la GPU integrada es una sola, Real-ESRGAN/RIFE ya la saturan, y varios archivos multiplican disco temporal y complican Ctrl+C y la ETA.

### D2. Diario en JSON, no sqlite
`journal.json` con `{fingerprint, files: {rel: {status, detail}}}`, reescrito completo con escritura atómica (`tmp` en la misma carpeta + `os.replace`) en cada `mark`.
- Alternativa: sqlite. Rechazada: dependencia y formato opaco para un orden de miles de archivos como máximo; el JSON es legible y editable a mano. Costo de reescribir el archivo: despreciable frente a segundos por archivo.
- Un JSON ilegible se trata como vacío con aviso (nunca se borra la salida).

### D3. Huella (`fingerprint`) de opciones
`Options.fingerprint()` es el SHA-256 truncado de un JSON ordenado con todos los campos salvo `dry_run`. Al abrir el `Journal` con otra huella se guardan los estados vacíos y se borra `work/`. Los archivos de salida previos no se borran; se sobrescriben al reprocesar (vía `.part`).
- Se normalizan los campos que no aplican al modo (p. ej. `scale`/`model` en `clean`) para no invalidar el avance por opciones ignoradas.

### D4. `.part` + renombrado atómico
La última etapa escribe en `<nombre>.part.<ext>` dentro de la carpeta de destino (mismo sistema de archivos), luego `os.replace` y copia de `mtime` con `os.utime`. Las etapas intermedias escriben en el `workdir` del archivo (`inter_<n>.<ext>`).
- Alternativa: escribir directo y borrar al fallar. Rechazada: un corte de luz dejaría un archivo truncado con nombre válido que el siguiente arranque creería hecho.
- Al iniciar se limpian los `.part` huérfanos de archivos pendientes.

### D5. Cadena de etapas y reanudación
`build_chain(options)` devuelve las etapas; el runner usa `stage.workdir = journal.workdir(rel, stage.name)`. Una etapa puede continuar a medio archivo con lo que dejó en su workdir; el runner borra los workdirs solo cuando el archivo termina bien. Entre etapas, el `info` (MediaInfo) se vuelve a sondear solo si la etapa cambia resolución o fps: el runner calcula la "resolución después" llamando a `probe` sobre el intermedio.
- Saltos por etapa (contrato `Stage.skip_reason(info, options)` de `docs/arquitectura.md`): el runner pregunta a cada etapa de la cadena; las que devuelven un motivo se omiten para ese archivo y el archivo pasa tal cual a la siguiente. Si ninguna etapa aplica, el archivo queda "saltado" con el motivo de la primera (p. ej. la etapa `clean` devuelve "las fotos solo se mejoran con --mode ai" para imágenes). El runner no tiene textos de motivo propios de cada etapa.

### D6. Registro perezoso de etapas
`stages/__init__.py` mapea nombre → `"enhancer.stages.<nombre>"` e importa con `importlib` al construir la cadena; `ModuleNotFoundError` del propio módulo de la etapa se convierte en `NotImplementedError("La etapa 'clean' aún no está implementada ...")`. Se distingue de un `ModuleNotFoundError` interno de la etapa (dependencia faltante) comparando `exc.name`, que se deja propagar.
- Alternativa: importar todo al inicio. Rechazada: rompería el núcleo hasta que existan las tres etapas y obligaría a stubs en el repo.
- El runner llama a `build_chain` antes de abrir la pantalla, para fallar rápido (spec "Etapa no implementada").

### D7. `tools.run`: grupo de procesos y cancelación
`subprocess.Popen(..., start_new_session=True, stdout=PIPE, stderr=STDOUT, text=True)`; un hilo lector entrega líneas a `on_line` y conserva las últimas 20 para `ToolFailed`; el hilo principal espera con `wait(timeout=0.2)` consultando `cancel`. Al activarse: `os.killpg(SIGTERM)`, espera 5 s, `SIGKILL`; lanza `Cancelled`. `ffmpeg_progress` interpreta `out_time_us=` (y `out_time_ms=`, que ffmpeg expresa también en microsegundos) y acota a 1.0.
- stderr se mezcla con stdout (`STDOUT`) para un solo flujo de líneas; ffmpeg se invoca con `-progress pipe:1 -nostats`.
- Alternativa: `asyncio`. Rechazada: complejidad sin beneficio con un proceso activo a la vez.

### D8. Ctrl+C: evento, no excepción
El runner instala un handler de `SIGINT` que activa el `threading.Event` de cancelación y marca "deteniendo…"; la etapa en curso lanza `Cancelled`, el runner deja el archivo pendiente, guarda el diario y sale con 130. Un segundo Ctrl+C restaura el handler por defecto (corta de inmediato; el `.part` no tiene nombre final, así que es seguro).
- Alternativa: capturar `KeyboardInterrupt`. Rechazada: puede interrumpir a mitad de una escritura de diario o de un `os.replace`.

### D9. ETA ponderada
Cada archivo pesa `sum(stage.weight(info))` (segundos aproximados). Tras cada archivo se calcula un factor `real/estimado` acumulado y la ETA restante = `peso pendiente × factor` (factor inicial 1.0). El progreso global suma peso hecho más fracción del peso del archivo activo.
- Alternativa: contar archivos. Rechazada: un video de 2 h y uno de 5 s no pesan lo mismo.

### D10. Mapeo de salida y colisiones
`enhanced/<rel padre>/<stem><suffix>` con el sufijo de la última etapa de la cadena. Si dos entradas mapean al mismo destino, ambas usan `<nombre completo original><suffix>` (`a.mov.mp4`, `a.mp4.mp4`) para que el resultado no dependa del orden.
- Alternativa: numerar (`a_2.mp4`). Rechazada: no es estable al agregar archivos.

### D11. Ruta del plan y `--dry-run`
Discovery produce `Job(src, rel, dst, skip_reason | None)` en una sola pasada; `dry-run` reutiliza el mismo camino (probe + `weight` + resolución estimada) y solo imprime. La resolución "después" de la tabla la aporta un método opcional de la etapa solo si existe (`output_size`); si no, se estima en el runner con el factor de escala de `Options` (ai) o igual a la original (clean). No se amplía el contrato `Stage`: es un cálculo del runner sobre `Options` y `MediaInfo`.

### D12. UI desacoplada del runner
El runner emite eventos a un objeto con interfaz mínima (`start_file`, `report`, `finish_file`, `close`). `ui.py` ofrece `LiveScreen` (rich `Live`) y `PlainLog` (líneas simples cuando no hay TTY); los tests usan un `NullUI`. Así el runner se prueba sin terminal.

### D13. Errores y códigos de salida
`cli.main()` devuelve el código: 0 éxito, 1 hubo fallos, 2 argumentos inválidos (argparse), 3 herramienta o etapa faltante, 130 cancelado. Los errores de usuario se imprimen en español sin traceback.

### D14. `pyproject.toml`
Solo configuración de `pytest` (`testpaths`, marcadores) y `ruff` (línea 100, reglas E,F,I,B,UP); sin `[project]` porque no se empaqueta.

### D15. Fixtures sintéticos
`tests/conftest.py` genera con `ffmpeg lavfi` (testsrc + sine, 2 s, 160x120) videos progresivo, entrelazado (`-flags +ilme+ildct -field_order tt`... verificable con probe), sin audio y rotado (`-metadata:s:v rotate=90` / display matrix), más un PNG. Se generan una vez por sesión (`tmp_path_factory`); si no hay ffmpeg, se saltan con `skipif`.

## Risks / Trade-offs

- [Reescribir el diario completo en cada `mark`] → aceptable por volumen; si crece, agrupar marcas sin cambiar el formato.
- [Distintas versiones de ffprobe reportan rotación de forma diferente (`tags.rotate` vs side data)] → `probe` lee ambas y los tests cubren el fixture rotado.
- [El entrelazado sintético puede no ser detectado igual por todas las versiones de ffmpeg] → el test construye el fixture y verifica con `probe`; si la versión local no lo marca, se salta con motivo en vez de fallar.
- [Ctrl+C durante `os.replace`/escritura del diario] → el handler solo activa el evento; las escrituras críticas son atómicas.
- [Estimaciones de `weight` de etapas aún inexistentes son inciertas] → el factor `real/estimado` corrige tras el primer archivo.
- [Contrato `Stage` sin método para tamaño de salida] → D11 evita ampliarlo; si `modo-ia` lo necesita, será decisión explícita de ese change.
- [Hilo lector y `on_line` tardío tras cancelar] → `run` hace `join` del lector antes de lanzar `Cancelled`.
