"""OpenVINO inference on the Intel GPU: one compiled network per model, loaded on first use."""
from __future__ import annotations

import importlib.util
from typing import Any

import numpy as np

from enhance_shared.hang import DeviceHang
from imager import models
from imager.tiles import Infer

DEVICE = "GPU"
INFER_TIMEOUT_MS = 90_000       # a lost GPU request (i915 fence timeout) never returns


class GpuHang(DeviceHang):
    """An inference did not come back: the process must be restarted (Spanish message)."""


def unavailable() -> str | None:
    """Spanish reason why the networks cannot run, or None when they can."""
    if importlib.util.find_spec("openvino") is None:
        return "falta OpenVINO (ejecuta ../install.sh image)"
    missing = [m.ir for m in models.ALL if not m.installed()]
    if missing:
        return (f"faltan los modelos {', '.join(missing)} en {models.IR_DIR} "
                "(ejecuta ../install.sh image)")
    try:
        import openvino as ov
        devices = ov.Core().available_devices
    except Exception as exc:  # noqa: BLE001 - any driver problem means "not usable"
        return f"OpenVINO no pudo iniciar ({exc})"
    if DEVICE not in devices:
        return ("OpenVINO no ve la GPU de Intel (instala intel-compute-runtime y "
                "level-zero-loader)")
    return None


class Engine:
    def __init__(self) -> None:
        self._compiled: dict[str, Any] = {}

    def _compile(self, model: models.Model) -> Any:
        import openvino as ov
        cache = models.IR_DIR / "cache"
        cache.mkdir(parents=True, exist_ok=True)
        return ov.Core().compile_model(str(model.xml), DEVICE, {
            "CACHE_DIR": str(cache), "INFERENCE_PRECISION_HINT": "f16",
            "PERFORMANCE_HINT": "LATENCY"})

    def network(self, model: models.Model) -> Infer:
        """A function running `model` on one H x W x 3 tile."""
        if model.key not in self._compiled:
            self._compiled[model.key] = self._compile(model)
        request = self._compiled[model.key].create_infer_request()

        def infer(tile: np.ndarray) -> np.ndarray:
            request.start_async({0: tile.transpose(2, 0, 1)[None]})
            if not request.wait_for(INFER_TIMEOUT_MS):
                raise GpuHang("la GPU no respondió a una inferencia (se colgó)")
            return np.array(request.get_output_tensor(0).data[0], np.float32).transpose(1, 2, 0)

        return infer
