# Tasks

## 1. Contrato de avance y traza

- [x] 1.1 Definir en `enhancer/stages/base.py` el evento `Progress`, el nuevo `Report = Callable[[Progress], None]`, el protocolo `Trace` con `NullTrace`, y agregar a `StageContext` el campo `trace` y el método `run(cmd, on_line=None, cwd=None)`, que delega en `tools.run` y registra el comando en `trace`. Verifica: `tests/test_stage_context.py` (un comando que termina bien queda registrado con su duración y código 0; uno que falla, con el código y la cola de stderr; la cancelación se propaga).
- [x] 1.2 Agregar `log: bool = False` a `Options` (fuera del fingerprint) y `--log` al CLI. Verifica: tests de opciones (el fingerprint es igual con y sin `log`) y de CLI (`--log` se parsea y aparece en `--help`).
- [x] 1.3 Actualizar `docs/arquitectura.md` (contratos `Report`/`Progress`, `StageContext.trace`/`run`, y la regla de que etapas y `frames.py` ejecutan procesos con `ctx.run`). Verifica: la sección de contratos coincide con `base.py`.

## 2. Etapas emiten eventos detallados

- [x] 2.1 Migrar `frames.py` a `ctx.run` y a eventos `Progress` con `chunk`, `chunk_span` y `done`/`total` en "extraer cuadros", "armar tramo" y "unir tramos y audio". Verifica: los tests de frames existentes pasan, y un test nuevo recolecta los eventos de un video sintético de 25 s (3 tramos) y comprueba la numeración de tramos, sus rangos y el total de cuadros.
- [x] 2.2 Migrar `stages/upscale.py`: "escalar con IA" con `done`/`total` desde el conteo de PNG, `note` para el factor reducido y `ctx.run` en todas las llamadas. Verifica: test con binario falso que recolecta eventos (`done` crece hasta `total` en cada tramo) y el test real de GPU sigue pasando.
- [x] 2.3 Migrar `stages/interpolate.py` igual que upscale ("interpolar cuadros"). Verifica: tests existentes más un test de eventos con transformación falsa.
- [x] 2.4 Migrar `stages/clean.py`: `unit="s"`, con `done` en segundos procesados y `total` en la duración, en "analizando movimiento" y "limpiando". Verifica: test que recolecta eventos de un video sintético (`done` llega aproximadamente a la duración y `unit == "s"`).

## 3. Pantalla detallada

- [x] 3.1 Implementar en `ui.py` el cálculo de velocidad con ventana móvil y el tiempo restante del paso, con "calculando…" sin datos suficientes. Verifica: tests unitarios con horas simuladas (velocidad correcta, "calculando…" al inicio, y la ventana olvida lo viejo).
- [x] 3.2 Implementar el panel detallado de `LiveScreen` (resolución antes y después, modo/modelo/dispositivo, tramo y rango, pasos con ✓ y actual, avance global en tramos y cuadros) y adaptar `PlainLog` a una línea por cambio de paso o tramo. Verifica: tests que renderizan a un `Console` en memoria para modo ai, clean y foto y comprueban los textos del spec; un test de `PlainLog` confirma que no hay líneas por cuadro.
- [x] 3.3 Conectar el runner: pasa a la pantalla los datos del archivo (resoluciones y modo) y le envía los eventos `Progress`. Verifica: los tests del runner con `FakeStage` (actualizada al nuevo `Report`) pasan, y una corrida manual con `--mode ai` sobre un recorte de 3 s muestra el panel.

## 4. Registro detallado

- [x] 4.1 Crear `enhancer/runlog.py` con `RunLog` (implementa `Trace`, consume `Progress`, cierra pasos con duración, unidades y velocidad, y escribe con flush), la tabla de pasos por tipo y el resumen final. Verifica: `tests/test_runlog.py` con eventos y comandos simulados y horas simuladas (líneas de paso correctas, reparto por tipo que suma 100 %, cola de stderr en un fallo).
- [x] 4.2 Escribir el encabezado con entorno (versiones de enhance, Python, ffmpeg y binarios, y GPU, reutilizando funciones de `doctor.py` y calculadas una vez por corrida), argv, opciones y `MediaInfo`. Verifica: test con herramientas simuladas que comprueba las claves del encabezado.
- [x] 4.3 Integrar en el runner: `RunLog` por archivo si `options.log`; append con "── reanudación ──" al reanudar; motivo del fallo; pico de disco medido al cambiar de tramo; estimado contra real; antes y después (resolución, tamaño y bitrate). Verifica: tests del runner (con `--log` el `.log` queda junto al resultado y sin él no; tras cancelar y reanudar el log tiene las dos secciones; en un fallo el log termina con el motivo).
- [x] 4.4 Prueba real: `uv run enhance.py <recorte de 10 s del video de muestra> /tmp/claude-1000/enh-log --mode ai --log` y otra con `--preset medium --stabilize --log`. Verifica: leer ambos logs y confirmar que el resumen muestra qué paso domina el tiempo.

## 5. Documentación e integración

- [x] 5.1 Documentar en `README.md` el panel detallado y la opción `--log`, con un fragmento de ejemplo real del log y cómo leer el resumen para decidir optimizaciones. Verifica: los comandos documentados corren tal cual.
- [x] 5.2 Integración: `uv run ruff check .` y `uv run pytest -q` sin fallos, y `grep -rn "tools.run" enhancer/stages enhancer/frames.py` vacío (todo pasa por `ctx.run`). Verifica: los tres comandos.
