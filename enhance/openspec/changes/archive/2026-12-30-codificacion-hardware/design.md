## Context

Todos los encodes finales pasan por `encode.video_args(options)` (tramos en `frames.assemble`,
paso único en `clean`, `filter`). El concat final copia flujo. Medición en `lab/a3-encode/`.
No se redefine ningún contrato de `docs/arquitectura.md` salvo añadir `codificador` a `Options`
(decisión explícita aquí: `Options.encoder: Literal["auto","hw","cpu"] = "auto"`).

## Goals / Non-Goals

**Goals:** encode ~20x más rápido sin pérdida visible; respaldo seguro a CPU.
**Non-Goals:** ver "Fuera de alcance" en la propuesta.

## Decisions

- **Dueño**: `enhancer/encode.py` (resolución, argumentos, disponibilidad). `options.py` solo
  guarda el valor pedido y lo valida.
- **API pura**: `backend(options, hardware=())` devuelve `"hw"` o `"cpu"`; `device_args`,
  `video_filter(chain, options)` y `video_args(options)` dependen solo de ese resultado.
  Los llamadores piden `effective(options, hardware)` (un `Options` con `encoder` concreto)
  y usan ese objeto para las tres funciones.
- **Calidad**: `qp = min(51, crf + 4)`. Monótona; crf 18 → qp 22 (VMAF equivalente medido).
  Perfil `main10`, `-rc_mode CQP`, `-compression_level 1`, etiqueta `hvc1`, entrada `p010le`.
- **Dispositivo**: `-vaapi_device /dev/dri/renderD128` antes de la entrada y
  `format=p010le,hwupload` al final de `-vf` (se crea `-vf` aunque la cadena esté vacía).
- **Conflicto con Vulkan**: la cadena de filtros con Vulkan ya fija `-filter_hw_device vk`, que
  haría que `hwupload` use el dispositivo equivocado. En ese caso `backend` devuelve `"cpu"`
  para ese comando (decisión por comando, no global).
- **Disponibilidad**: encode de prueba de 0,2 s a 256x256 con `hevc_vaapi`, vía `tools.run`,
  guardado en una caché de módulo (`reset_cache()` para tests; el ejecutor se inyecta).
  `--codificador hw` sin disponibilidad es un error de uso; `auto` cae a CPU en silencio.
- **Respaldo**: `StageContext.run_encode(build, ...)` ejecuta `build(options)`; si falla con
  `ToolFailed` y el codificador era hardware, marca la caché como no disponible, informa una nota
  y repite con `encoder="cpu"`. `Cancelled` se propaga sin respaldo.
- **Huella**: incluye el codificador efectivo de la corrida (`hw`/`cpu`), así `auto`→hw invalida
  resultados de CPU (aceptado). Importa `encode` de forma perezosa para evitar un ciclo.
- **Log y resumen**: línea `codificador: ...` en la cabecera y el codificador en la fila "Modo".

## Risks / Trade-offs

- GPU compartida con Real-ESRGAN/RIFE: se mide en la verificación y se repite si hay ruido.
- Un fallo del hardware a mitad de corrida repite solo el comando que falló.
- Dimensiones impares: los tramos ya recortan a par; el paso único lo hace el propio encoder.
