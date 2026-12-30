## Why

El modo `ai` actual (Real-ESRGAN `realesr-animevideov3` por ncnn a resolución completa, PNG en disco) tarda ~34 min en TEST.mp4 (592x1280, 56 s, 1684 cuadros). El laboratorio (`lab/INFORME.md`, camino B) demostró una tubería en streaming con OpenVINO en la iGPU, con la red a media resolución y mezclada con un escalado lanczos del original, que procesa TEST.mp4 con filtro `invierno` y estabilización `suave` en 175–240 s, con calidad alta (sin caras de cera). El objetivo es llevarla al proyecto real y volverla el motor por defecto del modo `ai`.

## What Changes

- Nuevo modelo `--model rapido` (por defecto en `--mode ai`): motor de streaming con OpenVINO. `fast` (ncnn a resolución completa) y `quality` (x4plus) siguen disponibles. Si OpenVINO o la GPU no están disponibles, `rapido` cae a `fast` con un aviso claro.
- Nueva opción `--ia-mezcla 0-100` (peso de la IA frente al escalado lanczos del original; por defecto 50).
- Nuevo `enhancer/stream.py`: orquesta decodificación (ffmpeg CPU: estabilización + filtro), IA y codificación (ffmpeg hevc_vaapi) en tramos de 15 s con tuberías robustas (hilos lectores/escritores por tubería, colas acotadas, perro guardián por falta de avance, cierre correcto, cancelación que mata a todos los procesos hijos). Cada tramo queda como parte codificada; se unen con `-c copy` y el audio original, así Ctrl+C conserva el avance.
- Nuevo `enhancer/ai_openvino.py`: lee los pesos oficiales `.pth` sin torch, construye el grafo de OpenVINO, cuantiza a INT8 con NNCF (calibrado con cuadros del propio video), compila para la GPU y ofrece inferencia asíncrona.
- Aprovisionamiento: `install.sh` descarga el `.pth` oficial (SHA-256 fijado) y sincroniza el grupo `openvino`; `doctor` gana la fila "Motor rápido (OpenVINO)".
- Etapa `upscale`: elige el motor, estima el tiempo, aprende velocidades y la huella (fingerprint) incluye modelo y mezcla.
- Fuera de alcance: 60 fps con este motor (RIFE sigue aparte), imágenes (usan `fast`), escalas x3/x4 con `rapido` (usan `fast`), cambiar `grading/`, `frames.py`, `clean.py`, `filter.py`.

## Capabilities

### New Capabilities
- `motor-rapido`: motor de streaming OpenVINO para el modo ai, con tramos reanudables, mezcla configurable y respaldo a ncnn.

### Modified Capabilities
- `ia`: el modelo por defecto pasa a `rapido`.

## Impact

Módulos nuevos: `enhancer/stream.py`, `enhancer/ai_openvino.py`. Modificados: `options.py`, `cli.py`, `tools.py`, `stages/upscale.py`, `runner.py`, `runlog.py`, `doctor.py`, `install.sh`, `pyproject.toml`. Usa la API pública de `grading` (`build_share`, `lut.prepare`, `share_scope`) y `stabilize`; coordina con `filtro-lut` (no lo edita). Depende de `codificacion-hardware`, `estabilizacion` y `filtros` (archivados).
