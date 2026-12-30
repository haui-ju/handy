# Design

## Context

Ver proposal.md. Hoy `StageContext.report` es `Callable[[str, float | None], None]`. `frames.py` y las tres etapas lo llaman con un texto y una fracción global de la etapa. Las etapas de IA ya cuentan los PNG de salida en un hilo para calcular esa fracción, así que el dato "cuadro X de Y" existe pero se pierde. Todos los procesos externos pasan por `tools.run(cmd, cancel=, on_line=)`.

## Goals / Non-Goals

**Goals:**
- Un evento de avance estructurado y único para pantalla y log, sin que las etapas sepan cuál de los dos lo consume.
- Registrar todos los comandos externos sin repetir código en cada llamada.
- Que el log sirva para decidir optimizaciones: ver qué paso domina el tiempo y si la estimación acierta.

**Non-Goals:**
- Medir el uso de GPU o CPU en porcentaje.
- Calcular métricas de calidad.

## Decisions

1. **Evento `Progress` en `stages/base.py`** (reemplaza la firma de `Report`):
   ```python
   @dataclass(frozen=True)
   class Progress:
       step: str                          # paso en español: "extraer cuadros", "escalar con IA"
       fraction: float | None             # avance de la ETAPA completa, 0..1 (como hoy)
       chunk: tuple[int, int] | None = None   # (número desde 1, total de tramos)
       chunk_span: tuple[float, float] | None = None  # (inicio, fin) en segundos del video
       done: int | None = None            # unidades hechas en este paso
       total: int | None = None
       unit: str = "cuadros"              # "cuadros" o "s" (segundos de video, modo clean)
       note: str | None = None            # avisos puntuales ("factor reducido a x2")
   Report = Callable[[Progress], None]
   ```
   La velocidad no viaja en el evento: la calculan sus consumidores (pantalla y log) a partir de `done` y la hora en que llega cada evento. Así las etapas no miden tiempo. Alternativa descartada: mantener `(str, float)` y codificar el detalle en el texto, porque el log no podría agregarlo y la pantalla no podría darle formato.

2. **Ejecución con traza en el contexto.** `StageContext` gana `trace: Trace` y un método `run(cmd, on_line=None, cwd=None)` que llama a `tools.run` con `ctx.cancel` y registra en `trace` el comando, su duración, su código de salida y la cola de stderr si falla. Las etapas y `frames.py` pasan a usar `ctx.run(...)`. `tools.run` no cambia. Sin `--log`, `trace` es un `NullTrace` que no hace nada. Alternativa descartada: un contextvar global en `tools`, porque oculta el flujo y la regla del proyecto es no tener estado global.

3. **`enhancer/runlog.py`**: `RunLog(path)` implementa `Trace` y además consume eventos `Progress`. Detecta el cambio de paso o de tramo para cerrar el anterior con su duración, sus unidades y su velocidad. Escribe texto plano con `flush` en cada línea, para que no se pierda nada ante un corte. Al final escribe el resumen: reparto del tiempo por tipo de paso, estimado contra real, pico de disco y antes/después. Cada paso se asigna a un tipo con una tabla pequeña (extraer, IA, codificar, unir, analizar, limpiar), definida en `runlog.py`.

4. **El runner orquesta.** Por archivo crea `RunLog` si `options.log` está activo, o `NullTrace` si no; escribe el encabezado (entorno con funciones reutilizadas de `doctor.py` para las versiones y la GPU, `MediaInfo`, opciones y argv); une la pantalla y el log en un solo `Report`; y al final escribe el resumen o el motivo del fallo. Si reanuda, abre el log en modo append con la marca "── reanudación ──". El `.log` se escribe directamente con su nombre final, porque no forma parte del resultado atómico.

5. **Pico de disco**: el runner mide el tamaño del workdir del archivo cada vez que cambia de tramo, sin un hilo extra, y guarda el máximo.

6. **Pantalla**: `LiveScreen` guarda por archivo activo el último `Progress`, el historial de pasos del tramo actual y una ventana móvil de unos 10 s con pares `(hora, done)` para la velocidad. Renderiza el panel del spec. `PlainLog` imprime una línea solo cuando cambia `(chunk, step)`. El panel reemplaza la fila simple de "EN PROCESO" cuando hay un único archivo activo, que es siempre el caso porque el procesamiento es secuencial.

7. **Etapas**:
   - `frames.process_by_chunks` emite `chunk`, `chunk_span` y `done`/`total` en "extraer cuadros", "armar tramo" y "unir tramos y audio".
   - `upscale` e `interpolate` emiten "escalar con IA" e "interpolar cuadros" con el conteo de PNG como `done`.
   - `clean` emite `unit="s"` con los segundos de `out_time` sobre la duración.
   - Los avisos usan `note`.

8. **Opción `log`**: `Options.log: bool = False`, fuera del fingerprint (igual que `dry_run`). CLI `--log`.

## Risks / Trade-offs

- [Cambiar `Report` toca todas las etapas a la vez] → un solo change secuencial con tests por etapa que verifican los eventos emitidos usando un `Report` que los recolecta.
- [El log crece mucho en videos largos] → una línea por paso y tramo, y una por comando: unas 10 líneas por tramo de 10 s, lo que en un video de 1 h da unas 3600 líneas. Es aceptable.
- [Leer versiones de los binarios cuesta tiempo] → se hace una vez por corrida, no por archivo, y solo con `--log`.
