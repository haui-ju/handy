# Tasks

## 1. Andamiaje, opciones y encode

- [x] 1.1 Crear `enhance.py`, `pyproject.toml` (pytest + ruff), `enhancer/__init__.py` y `tests/`; verificar con `python3 enhance.py --help` y `python -m pytest -q` (0 tests, sin errores).
- [x] 1.2 Implementar `enhancer/options.py` (`Options` inmutable, validación de rangos, `fingerprint` estable que ignora `dry_run` y opciones no aplicables al modo); verificar con `tests/test_options.py` (defaults, rangos, huella igual con dry-run distinto, huella distinta con crf distinto).
- [x] 1.3 Implementar `enhancer/encode.py` (`video_args`, `audio_args`, `mux_args`); verificar con `tests/test_encode.py` (libx265/crf/hvc1, copia de audio para aac y reencode a AAC 192k para pcm, metadatos mapeados).

## 2. Herramientas y lectura de medios

- [x] 2.1 Implementar `enhancer/tools.py`: `find`, `models_dir`, `ToolMissing`, `ToolFailed`, `Cancelled`; verificar con `tests/test_tools.py` (vendor antes que PATH usando una carpeta temporal, mensaje en español de instalación).
- [x] 2.2 Implementar `tools.run` con grupo de procesos, `on_line`, cola de stderr en `ToolFailed` y cancelación SIGTERM→SIGKILL a 5 s; verificar con tests de líneas, código != 0, cancelar `sleep` y proceso que ignora SIGTERM (sin huérfanos).
- [x] 2.3 Implementar `tools.ffmpeg_progress`; verificar con tests de 50 %, tope 1.0 y líneas ajenas ignoradas.
- [x] 2.4 Crear `tests/conftest.py` con fixtures de videos sintéticos (progresivo, entrelazado, sin audio, rotado) y un PNG generados con ffmpeg testsrc+sine; verificar con un test que comprueba que existen y no están vacíos (se salta si no hay ffmpeg).
- [x] 2.5 Implementar `enhancer/probe.py` (`MediaInfo`, `probe`, `ProbeError`, rotación por side data o tag, cuadros estimados, entrelazado); verificar con `tests/test_probe.py` sobre cada fixture y un archivo corrupto.

## 3. Descubrimiento y diario

- [x] 3.1 Implementar `enhancer/discovery.py` (recorrido recursivo, extensiones, ocultos, exclusión de salida, orden estable, `Job` con ruta espejo); verificar con `tests/test_discovery.py` sobre un árbol temporal (subcarpetas, mayúsculas, `.txt` ignorado, oculto ignorado, archivo suelto).
- [x] 3.2 Añadir al descubrimiento la resolución de colisiones de nombre y el sufijo de salida según la cadena; verificar con tests (`a.mov` + `a.mp4`, sufijo `.png` para fotos en modo ai, `.mp4` para video).
- [x] 3.3 Implementar `enhancer/state.py` (`Journal`: estado, `mark` atómico, `workdir`, invalidación por huella, diario corrupto); verificar con `tests/test_state.py` (persistencia entre instancias, huella distinta limpia estados y `work/`, escritura atómica sin `.tmp` residual, JSON corrupto).

## 4. Etapas base y runner

- [x] 4.1 Implementar `enhancer/stages/base.py` (`Stage`, `StageContext`, `Report`) y `stages/__init__.py` con `build_chain` perezoso y `NotImplementedError` en español; verificar con `tests/test_stages_registry.py` (orden de cadena para cada combinación de opciones, mensaje cuando falta el módulo, error interno de una etapa no se enmascara).
- [x] 4.2 Implementar el núcleo del runner (`enhancer/runner.py`): bucle secuencial, cadena con intermedios en workdir, `.part` + `os.replace`, copia de `mtime`, saltar hechos, omitir etapas cuyo `skip_reason` devuelve motivo y marcar "saltado" si ninguna aplica, limpieza de workdir; verificar con `tests/test_runner.py` y una etapa falsa que copia archivos (salida correcta, sin `.part`, mtime igual, segunda corrida no reprocesa, destino borrado se reprocesa, etapa falsa que salta fotos deja la foto como saltada con su motivo).
- [x] 4.3 Añadir aislamiento de fallos, `enhance.log`, `failed.md` y abort por `ToolMissing`; verificar con tests (etapa falsa que falla en el 2.º archivo: 1.º y 3.º hechos, `failed.md` con motivo; `ToolMissing` aborta sin marcar fallidos).
- [x] 4.4 Añadir cancelación (handler de SIGINT que activa el evento, archivo queda pendiente, `.part` no se convierte en final, código 130, "avance guardado") y limpieza de `.part` huérfanos; verificar con test que cancela a mitad con una etapa falsa y luego reanuda hasta completar.
- [x] 4.5 Añadir ETA ponderada por `Stage.weight` con factor real/estimado y el plan `--dry-run` (tabla archivo, resolución antes → después, tiempo estimado; sin escribir salidas); verificar con tests de la ETA (archivo largo pesa más, factor corrige) y de dry-run (tabla impresa, `<output>` sin resultados, código 0).

## 5. Pantalla y CLI

- [x] 5.1 Implementar `enhancer/ui.py` con `LiveScreen` (PROGRESO, LISTOS, FALTAN, TIEMPO, barra, EN PROCESO, recientes, resumen final), `PlainLog` para salida sin TTY y una interfaz mínima que el runner usa; verificar con tests que renderizan a un `Console` en memoria y comprueban los rótulos, y con un test de `PlainLog` sin códigos de control.
- [x] 5.2 Implementar `enhancer/cli.py` (argparse en español, validación de rutas, advertencias por opciones que no aplican, `doctor` delegado con mensaje claro si falta, códigos de salida 0/1/2/3/130); verificar con `tests/test_cli.py` (defaults, rangos, entrada inexistente, salida dentro de la entrada, advertencias, doctor ausente).
- [x] 5.3 Conectar `enhance.py` → `cli.main()` y probar de extremo a extremo con una etapa falsa registrada: `enhance.py in out` sobre un árbol con video y foto, repetir y verificar que no reprocesa; verificar con un test de integración y ejecutando el comando a mano sobre los fixtures.

## 6. Documentación y verificación final

- [x] 6.1 Escribir la sección general de `README.md` en español (qué es, requisitos, uso, tabla de opciones, estructura de salida, Ctrl+C/continuar, cómo correr los tests) dejando marcadores para las secciones de otros changes; verificar que cada comando documentado corre tal cual con `--help` y `--dry-run`.
- [x] 6.2 Integración final: ejecutar `ruff check .` (si está instalado) y `python -m pytest -q` desde `enhance/` sin fallos, y revisar que ningún módulo llame a `subprocess` fuera de `tools.py` con `grep -rn "subprocess" enhancer/`.
