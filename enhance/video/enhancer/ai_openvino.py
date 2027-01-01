"""OpenVINO engine of the streaming models (Real-ESRGAN SRVGGNetCompact networks) on the GPU:
`rapido` uses animevideov3 and `calidad` uses realesr-general-x4v3 (real-world footage).

The official `.pth` weights are read without torch (the file is a zip with a pickle), the
network is built as an OpenVINO graph for the exact input size, quantized to INT8 with NNCF
(calibrated on frames of the video itself) and cached under `vendor/video/models/openvino/`.

Everything that needs `openvino`/`nncf` is imported lazily: without them `unavailable()`
says why and the caller falls back to ncnn.
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import pickle
import threading
import zipfile
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from enhance_shared.hang import DeviceHang
from enhance_shared.tools import VENDOR
from enhancer import tiles

MODEL_NAME = "realesr-animevideov3"
WEIGHTS_FILE = f"{MODEL_NAME}.pth"
WEIGHTS_URL = ("https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/"
               f"{WEIGHTS_FILE}")
WEIGHTS_SHA256 = "b8a8376811077954d82ca3fcf476f1ac3da3e8a68a4f4d71363008000a18b75d"
MODEL_DIR = VENDOR / "video" / "models" / "openvino"
_GENERAL_URL = "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/"


@dataclass(frozen=True)
class Weights:
    file: str
    sha256: str
    share: float = 1.0      # weight in the interpolation of several checkpoints

    @property
    def url(self) -> str:
        return _GENERAL_URL + self.file


@dataclass(frozen=True)
class Network:
    stem: str               # prefix of the built IR files
    weights: tuple[Weights, ...]


# `calidad` mixes the general network with its "without denoise" twin half and half (the
# official denoise-strength interpolation): it cleans blocks and keeps more real texture.
NETWORKS = {
    "rapido": Network("anime", (Weights(WEIGHTS_FILE, WEIGHTS_SHA256),)),
    "calidad": Network("general-dn50", (
        Weights("realesr-general-x4v3.pth",
                "8dc7edb9ac80ccdc30c3a5dca6616509367f05fbc184ad95b731f05bece96292", 0.5),
        Weights("realesr-general-wdn-x4v3.pth",
                "1641f8c4464b9f097c9fdda5589273713f67cf59f3d909e0bd688f0cee269dca", 0.5))),
}
UPSCALE = 4                 # the network enlarges x4 (the stream stage combines it with x2)
DEVICE = "GPU"
REQUESTS = 4                # asynchronous inference requests in flight
INFER_TIMEOUT_MS = 60_000   # one frame never takes this long: the GPU hung
CALIBRATION_FRAMES = 14
CALIBRATION_ENV = "ENHANCE_CALIBRATION_FRAMES"   # experiments: more frames, other cache file
PRECISION_ENV = "ENHANCE_PRECISION"              # experiments: "fp16" skips INT8
MIN_SIDE = 16

_cache: dict[str, str | None] = {}
_abandoned: list[Any] = []   # requests of a hung GPU: destroying one would wait for it


class OpenVinoError(Exception):
    """The OpenVINO engine cannot be used or failed (Spanish message)."""


class OpenVinoHang(OpenVinoError, DeviceHang):
    """An inference did not come back."""


def tile_layout(height: int, width: int, model: str) -> tiles.Layout | None:
    """`calidad` splits large frames; the other models are light enough to take them whole."""
    return tiles.layout(height, width) if model == "calidad" else None


def network_size(height: int, width: int, model: str) -> tuple[int, int]:
    """(height, width) the network is built for: one tile, or the whole input."""
    layout = tile_layout(height, width, model)
    return (height, width) if layout is None else (layout.tile_height, layout.tile_width)


def tile_samples(frames: np.ndarray, layout: tiles.Layout) -> np.ndarray:
    """Calibration frames of tile size: a different tile position of each whole frame."""
    return np.stack([layout.split(frame)[i % layout.count] for i, frame in enumerate(frames)])


# --- Availability -------------------------------------------------------------------------
def weights_path() -> Path:
    return MODEL_DIR / WEIGHTS_FILE


def has_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def unavailable(model: str = "rapido") -> str | None:
    """Spanish reason why `model` cannot run on this machine, or None when it can (cached)."""
    if model not in _cache:
        _cache[model] = _probe(model)
    return _cache[model]


def reset_cache() -> None:
    _cache.clear()


def missing_weights(model: str) -> list[str]:
    if model == "rapido":
        return [] if weights_path().is_file() else [WEIGHTS_FILE]
    return [w.file for w in NETWORKS[model].weights if not (MODEL_DIR / w.file).is_file()]


def _probe(model: str) -> str | None:
    if not has_module("openvino"):
        return "falta OpenVINO (instálalo con ../install.sh o `uv sync --group openvino`)"
    missing = missing_weights(model)
    if missing:
        return f"faltan los pesos {', '.join(missing)} en {MODEL_DIR} (ejecuta ../install.sh)"
    try:
        import openvino as ov
        devices = ov.Core().available_devices
    except Exception as exc:  # noqa: BLE001 - any driver problem means "not usable"
        return f"OpenVINO no pudo iniciar ({exc})"
    if DEVICE not in devices:
        return ("OpenVINO no ve la GPU de Intel (instala intel-compute-runtime y "
                "level-zero-loader)")
    return None


def device_name() -> str:
    import openvino as ov
    return str(ov.Core().get_property(DEVICE, "FULL_DEVICE_NAME"))


# --- Weights without torch ----------------------------------------------------------------
_STORAGES = {"FloatStorage": np.float32, "HalfStorage": np.float16, "DoubleStorage": np.float64,
             "LongStorage": np.int64, "IntStorage": np.int32}


class _Storage:
    def __init__(self, dtype: Any) -> None:
        self.dtype = dtype


def _rebuild_tensor(storage: np.ndarray, offset: int, size: tuple, stride: tuple,
                    *_ignored: object) -> np.ndarray:
    item = storage.itemsize
    view = np.lib.stride_tricks.as_strided(
        storage[offset:], shape=tuple(size), strides=tuple(s * item for s in stride))
    return np.array(view)


class _Unpickler(pickle.Unpickler):
    """Allows only what a plain `state_dict` checkpoint needs; anything else is refused."""

    def __init__(self, handle: Any, archive: zipfile.ZipFile, prefix: str) -> None:
        super().__init__(handle)
        self._archive, self._prefix = archive, prefix

    def find_class(self, module: str, name: str) -> Any:
        if module == "collections" and name == "OrderedDict":
            from collections import OrderedDict
            return OrderedDict
        if module == "torch._utils" and name == "_rebuild_tensor_v2":
            return _rebuild_tensor
        if module == "torch" and name in _STORAGES:
            return _Storage(_STORAGES[name])
        raise pickle.UnpicklingError(f"objeto no permitido en el modelo: {module}.{name}")

    def persistent_load(self, pid: tuple) -> np.ndarray:
        kind, storage, key, _location, _count = pid
        assert kind == "storage"
        raw = self._archive.read(f"{self._prefix}/data/{key}")
        return np.frombuffer(raw, dtype=storage.dtype)


def load_pth(path: Path) -> dict[str, np.ndarray]:
    """Parameters of a PyTorch checkpoint (zip format) as float32 arrays, no torch needed."""
    with zipfile.ZipFile(path) as archive:
        pkl = next((n for n in archive.namelist() if n.endswith("/data.pkl")), None)
        if pkl is None:
            raise OpenVinoError(f"{path.name} no es un checkpoint de PyTorch válido")
        prefix = pkl.rsplit("/", 1)[0]
        with archive.open(pkl) as handle:
            state = _Unpickler(handle, archive, prefix).load()
    state = state.get("params_ema") or state.get("params") or state
    return {key: np.asarray(value, dtype=np.float32) for key, value in state.items()}


def load_weights(model: str) -> dict[str, np.ndarray]:
    """Parameters of the network of `model` (interpolated when it has several checkpoints)."""
    if model == "rapido":
        return load_pth(weights_path())
    parts = [(w.share, load_pth(MODEL_DIR / w.file)) for w in NETWORKS[model].weights]
    return {key: sum(share * state[key] for share, state in parts).astype(np.float32)
            for key in parts[0][1]}


# --- Graph, quantization, compilation -----------------------------------------------------
def build_model(weights: dict[str, np.ndarray], height: int, width: int,
                name: str = MODEL_NAME) -> Any:
    """SRVGGNetCompact x4 as an OpenVINO model: input [1,3,H,W] in 0..1, output [1,3,4H,4W]."""
    import openvino as ov
    from openvino import opset13 as op

    last = max(int(key.split(".")[1]) for key in weights if key.startswith("body."))
    x = op.parameter([1, 3, height, width], np.float32, "input")
    out = x
    for i in range(0, last + 1, 2):
        out = op.convolution(out, weights[f"body.{i}.weight"], [1, 1], [1, 1], [1, 1], [1, 1])
        out = op.add(out, weights[f"body.{i}.bias"].reshape(1, -1, 1, 1))
        if i < last:
            out = op.prelu(out, weights[f"body.{i + 1}.weight"].reshape(1, -1, 1, 1))
    up = UPSCALE
    out = op.reshape(out, np.array([1, 3, up, up, height, width], np.int64), False)
    out = op.transpose(out, np.array([0, 1, 4, 2, 5, 3], np.int64))        # pixel shuffle
    out = op.reshape(out, np.array([1, 3, height * up, width * up], np.int64), False)
    near = op.reshape(x, np.array([1, 3, height, 1, width, 1], np.int64), False)
    near = op.broadcast(near, np.array([1, 3, height, up, width, up], np.int64))
    near = op.reshape(near, np.array([1, 3, height * up, width * up], np.int64), False)
    return ov.Model([op.add(out, near)], [x], name)


def calibration_frames() -> int:
    try:
        return max(1, int(os.environ.get(CALIBRATION_ENV, CALIBRATION_FRAMES)))
    except ValueError:
        return CALIBRATION_FRAMES


def model_paths(height: int, width: int, model: str = "rapido") -> tuple[Path, Path]:
    stem = f"{NETWORKS[model].stem}-x{UPSCALE}-{height}x{width}"
    if calibration_frames() != CALIBRATION_FRAMES:
        stem += f"-c{calibration_frames()}"
    return MODEL_DIR / f"{stem}-fp16.xml", MODEL_DIR / f"{stem}-int8.xml"


def ensure_model(height: int, width: int,
                 calibration: Callable[[], np.ndarray] | None = None,
                 model: str = "rapido") -> tuple[Path, str]:
    """(xml path, "int8" | "fp16") of the network for this input size, building what is missing.

    `calibration()` returns uint8 frames [N, H, W, 3] used to quantize; without it, without
    NNCF or if quantizing fails, the FP16 model is used.
    """
    import openvino as ov
    fp16, int8 = model_paths(height, width, model)
    if os.environ.get(PRECISION_ENV) == "fp16" and fp16.is_file():
        return fp16, "fp16"
    if int8.is_file():
        return int8, "int8"
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    if not fp16.is_file():
        network = build_model(load_weights(model), height, width, NETWORKS[model].stem)
        _save(ov, network, fp16, compress=True)
    if calibration is None or not has_module("nncf"):
        return fp16, "fp16"
    try:
        _save(ov, _quantize(ov, fp16, calibration()), int8, compress=False)
    except Exception:  # noqa: BLE001 - quantization is an optimization, never a blocker
        return fp16, "fp16"
    return int8, "int8"


def _quantize(ov: Any, source: Path, frames: np.ndarray) -> Any:
    import contextlib
    import io

    import nncf
    data = [f.transpose(2, 0, 1)[None].astype(np.float32) / 255.0 for f in frames]
    model = ov.Core().read_model(str(source))
    quiet = io.StringIO()               # NNCF draws progress bars that would mangle the screen
    with contextlib.redirect_stdout(quiet), contextlib.redirect_stderr(quiet):
        return nncf.quantize(model, nncf.Dataset(data), subset_size=len(data),
                             preset=nncf.QuantizationPreset.MIXED)


def _save(ov: Any, model: Any, target: Path, *, compress: bool) -> None:
    """Atomic save: write next to the target and rename both files."""
    tmp = target.with_name(target.stem + ".tmp.xml")
    ov.save_model(model, str(tmp), compress_to_fp16=compress)
    tmp.with_suffix(".bin").replace(target.with_suffix(".bin"))
    tmp.replace(target)


def _with_u8_io(ov: Any, model: Any) -> Any:
    """Wrap the network so it takes NHWC uint8 and returns NHWC uint8 (no numpy conversion)."""
    ppp = ov.preprocess.PrePostProcessor(model)
    ppp.input().tensor().set_element_type(ov.Type.u8).set_layout(ov.Layout("NHWC"))
    ppp.input().model().set_layout(ov.Layout("NCHW"))
    ppp.input().preprocess().convert_element_type(ov.Type.f32).scale(255.0)
    ppp.output().model().set_layout(ov.Layout("NCHW"))

    def to_u8(node: Any) -> Any:
        opset = ov.opset13
        clamped = opset.clamp(node, 0.0, 1.0)
        scaled = opset.multiply(clamped, opset.constant(np.array(255.0, np.float32)))
        return opset.add(scaled, opset.constant(np.array(0.5, np.float32))).output(0)

    ppp.output().postprocess().custom(to_u8)
    ppp.output().postprocess().convert_element_type(ov.Type.u8)
    ppp.output().postprocess().convert_layout(ov.Layout("NHWC"))
    return ppp.build()


class OpenVinoEngine:
    """Asynchronous inference of the network for one input size.

    `infer_stream` takes uint8 frames [H, W, 3] and yields uint8 frames [4H, 4W, 3] in order,
    keeping `REQUESTS` inferences in flight so the GPU never waits for Python. With `layout`,
    `xml` is the network of one tile and each frame takes `layout.count` inferences.
    """

    def __init__(self, xml: Path, height: int, width: int, *, requests: int = REQUESTS,
                 layout: tiles.Layout | None = None) -> None:
        self.layout = layout
        self.shape = (height, width)
        self.out_shape = (height * UPSCALE, width * UPSCALE)
        self._xml, self.depth = xml, requests
        self._lock = threading.Lock()
        self.generation = 0
        self._compiled = self._compile()

    def _compile(self) -> Any:
        import openvino as ov
        core = ov.Core()
        MODEL_DIR.joinpath("cache").mkdir(parents=True, exist_ok=True)
        core.set_property({"CACHE_DIR": str(MODEL_DIR / "cache")})
        model = _with_u8_io(ov, core.read_model(str(self._xml)))
        return core.compile_model(model, DEVICE, {"PERFORMANCE_HINT": "THROUGHPUT",
                                                  "INFERENCE_PRECISION_HINT": "f16"})

    def recover(self, generation: int) -> None:
        """Compile the network again after a device error. Segments share the engine, so it only
        happens if nobody did it since `generation` (the value read before the failed run)."""
        with self._lock:
            if generation == self.generation:
                self._compiled = self._compile()
                self.generation += 1

    def infer_stream(self, frames: Iterable[np.ndarray]) -> Iterator[np.ndarray]:
        layout = self.layout
        if layout is None:
            yield from self._infer(frames)
            return
        done: list[np.ndarray] = []
        for out in self._infer(tile for frame in frames for tile in layout.split(frame)):
            done.append(out)
            if len(done) == layout.count:
                yield layout.stitch(done, UPSCALE)
                done = []

    def _infer(self, frames: Iterable[np.ndarray]) -> Iterator[np.ndarray]:
        pending: deque[Any] = deque()
        compiled = self._compiled
        requests = [compiled.create_infer_request() for _ in range(self.depth)]
        for index, frame in enumerate(frames):         # own requests: streams can run together
            if len(pending) >= self.depth:
                yield self._collect(pending.popleft(), requests)
            request = requests[index % self.depth]
            request.start_async({0: frame.reshape(1, *frame.shape)}, share_inputs=False)
            pending.append(request)
        while pending:
            yield self._collect(pending.popleft(), requests)

    @staticmethod
    def _collect(request: Any, owned: list[Any]) -> np.ndarray:
        if not request.wait_for(INFER_TIMEOUT_MS):
            _abandoned.append(owned)
            raise OpenVinoHang("la GPU no respondió a una inferencia (¿se colgó?)")
        return np.array(request.get_output_tensor(0).data[0], copy=True)


def calibration_frames_command(src: Path, out: Path, height: int, width: int,
                               duration: float | None) -> list[str | Path]:
    """ffmpeg command writing `CALIBRATION_FRAMES` evenly spaced raw rgb24 frames of `src`."""
    from enhance_shared import tools
    count = calibration_frames()
    rate = count / max(duration or 1.0, 1.0)
    return [tools.find("ffmpeg"), "-v", "error", "-nostdin", "-y", "-i", src.resolve(),
            "-vf", f"fps={rate:.6f},scale={width}:{height}:flags=area", "-an",
            "-frames:v", str(count), "-f", "rawvideo", "-pix_fmt", "rgb24", out]


def load_calibration(raw: Path, height: int, width: int) -> np.ndarray:
    data = np.fromfile(raw, dtype=np.uint8)
    size = height * width * 3
    count = len(data) // size
    if count < 1:
        raise OpenVinoError("no se pudieron extraer cuadros para calibrar el modelo INT8")
    return data[: count * size].reshape(count, height, width, 3)


def main(argv: list[str] | None = None) -> int:
    """`python -m enhancer.ai_openvino check|prepare`: used by install.sh and by hand."""
    import sys
    args = sys.argv[1:] if argv is None else argv
    reason = unavailable()
    if args[:1] == ["verify"]:
        files = [(MODEL_DIR / w.file, w.sha256)
                 for network in NETWORKS.values() for w in network.weights]
        ok = all(path.is_file() and sha256(path) == digest for path, digest in files)
        print("pesos: " + ("ok" if ok else "faltan o están dañados"))
        return 0 if ok else 1
    if reason:
        print(f"Motor rápido no disponible: {reason}")
        return 1
    xml, precision = ensure_model(360, 640)         # small FP16 build proves the whole chain
    OpenVinoEngine(xml, 360, 640)
    print(f"Motor rápido listo ({precision}) en {device_name()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
