# Paquetes y archivos instalados durante la optimización nocturna

Todo lo que se instale con sudo, pip, uv o una descarga queda anotado aquí: fecha, comando exacto y para qué es.

| Fecha | Comando o archivo | Para qué |
|---|---|---|
| 2026-12-30 | (instalado por el usuario) `sudo pacman -S --needed intel-compute-runtime level-zero-loader vpl-gpu-rt` | OpenCL/Level Zero para OpenVINO en la GPU, y Intel VPL |
| 2026-12-30 | lab/a1-shaders/glsl/*.glsl|*.hook (FSRCNNX, RAVU, ArtCNN, Anime4K; ver FUENTES.md) | A1: shaders GLSL para libplacebo |

## a3-encode
Nada instalado (libvmaf y vmaf ya estaban). Archivos grandes en lab/work/a3/ (r30.yuv, r60.yuv ~6.8GB) borrables.

## A2 OpenVINO (agente a2)
- pacman (extra): intel-npu-driver 1.39.1, intel-npu-compiler 2026.44 (MIT/Apache) -> NPU visible en OpenVINO (/dev/accel0).
- venv lab/a2-openvino/.venv (uv): openvino 2026.5.1 (Apache-2.0), nncf (Apache-2.0), numpy, onnx, pillow, torch 2.16 CPU (BSD; solo para leer .pth).
- Pesos oficiales Real-ESRGAN v0.2.5.0 (BSD-3, https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/): realesr-animevideov3.pth sha256 b8a8376811077954d82ca3fcf476f1ac3da3e8a68a4f4d71363008000a18b75d ; realesr-general-x4v3.pth sha256 8dc7edb9ac80ccdc30c3a5dca6616509367f05fbc184ad95b731f05bece96292 (en lab/a2-openvino/models/)

## B-pipeline (loop 1)
- `pyyaml` instalado en `lab/a2-openvino/.venv` (uv pip) para importar `enhancer.grading` desde `lab/b-pipeline/run.py`.

## Change motor-rapido (proyecto)
- `pyproject.toml`: grupo `openvino` (`openvino>=2026.1`, `nncf>=3.0`) en `default-groups`; `uv lock` + `uv sync` instalaron openvino 2026.5.1, nncf 3.5.0, scipy, scikit-learn, networkx, pandas-free deps y bajaron numpy de 2.6.0 a 2.4.6 (nncf lo exige). Sin sudo ni pacman.
- `vendor/models/openvino/realesr-animevideov3.pth` (copiado de lab; sha256 b8a83768...) y los IR generados (`anime-x4-*-int8.xml/.bin`, `cache/`): archivos regenerables, ignorados por git.

## Modo calidad (2026-12-31, worktree handy-calidad, rama lab/calidad)
Sin sudo ni pacman.
- venv `handy-calidad/enhance/lab/work/calidad/.venv` (uv, Python 3.12): torch 2.8.0+cpu, torchvision, spandrel 0.4.2, openvino, numpy, pillow (solo para probar modelos).
- `handy-calidad/enhance/.venv` (uv run, Python 3.13).
- `vendor/models/openvino/realesr-general-x4v3.pth` y `realesr-general-wdn-x4v3.pth` (Real-ESRGAN v0.2.5.0, BSD-3; sha256 8dc7edb9… y 1641f8c4…) y los IR `general-dn50-x4-*` (regenerables).
- Solo pruebas, en lab/work/calidad/models/ (borrables): 4xNomosWebPhoto_{RealPLKSR,esrgan,atd}, 4xNomos2_{realplksr_dysample,hq_dat2}, 4xNature_realplksr_dysample (Phhofm/models, CC BY 4.0), RealESRGAN_x4plus.pth (BSD-3).
