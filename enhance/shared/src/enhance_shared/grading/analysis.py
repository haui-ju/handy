"""One-time measurement of white balance and levels, so the correction is constant (no flicker).

`measure` decodes a few tiny frames (96x96 raw RGB) and computes with numpy:
- grayworld gains per channel, ignoring near-black and near-white pixels, clamped to +-10 %;
- the 1st and 99th luminance percentiles, limited so the levels never stretch more than
  `MAX_BLACK` / `MIN_WHITE` allow.

Running ffmpeg: `measure` takes `run`, either a `StageContext` (uses `ctx.run`, so cancel and
`--log` apply) or any callable `run(cmd)` (for previews: `lambda cmd: tools.run(cmd,
cancel=event)`). `measure_frames` measures already extracted preview images (jpg/png) and runs
ffmpeg only to decode them.
"""
from __future__ import annotations

import tempfile
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from enhance_shared import tools
from enhance_shared.grading.schema import Grade
from enhance_shared.probe import MediaInfo

SIDE = 96                       # frames are scaled to SIDE x SIDE (only statistics matter)
GAIN_LIMIT = 0.10               # +-10 % per channel
GAIN_STRENGTH = 0.6             # apply 60 % of the grayworld correction (keeps the ambiance)
IGNORE_BELOW, IGNORE_ABOVE = 0.06, 0.94   # near-black / near-white pixels are not "gray"
MAX_BLACK, MIN_WHITE = 0.12, 0.88         # automatic levels never go beyond these
LUMA = np.array([0.2126, 0.7152, 0.0722])


@dataclass(frozen=True)
class Measured:
    gains: tuple[float, float, float]   # multipliers for R, G, B
    black: float                        # input black point, 0..1
    white: float                        # input white point, 0..1


def _decode_cmd(source: Path, out: Path, seek: float | None) -> list[str | Path]:
    seek_args = ["-ss", f"{seek:.3f}"] if seek is not None else []
    return [tools.find("ffmpeg"), "-v", "error", "-y", *seek_args, "-i", source,
            "-frames:v", "1", "-vf", f"scale={SIDE}:{SIDE}", "-pix_fmt", "rgb24",
            "-f", "rawvideo", out]


def _read_pixels(path: Path) -> np.ndarray:
    return np.fromfile(path, dtype=np.uint8).reshape(-1, 3).astype(np.float64) / 255.0


def _statistics(frames: list[np.ndarray]) -> Measured:
    pixels = np.concatenate(frames)
    luma = pixels @ LUMA
    black, white = (float(v) for v in np.percentile(luma, (1, 99)))
    neutral = pixels[(luma > IGNORE_BELOW) & (luma < IGNORE_ABOVE)]
    means = neutral.mean(axis=0) if len(neutral) else pixels.mean(axis=0)
    gains = tuple(float(np.clip(1 + (means.mean() / max(m, 1e-6) - 1) * GAIN_STRENGTH,
                                1 - GAIN_LIMIT, 1 + GAIN_LIMIT)) for m in means)
    return Measured(gains=gains, black=min(black, MAX_BLACK),  # type: ignore[arg-type]
                    white=max(white, MIN_WHITE))


def _sample_times(info: MediaInfo, samples: int) -> list[float | None]:
    if info.kind == "image" or not info.duration:
        return [None]
    return [info.duration * (i + 0.5) / samples for i in range(samples)]


def _runner(run: Callable[..., None] | Any) -> Callable[..., None]:
    return run.run if hasattr(run, "run") else run


def needs_measure(grade: Grade) -> bool:
    """Automatic white balance / levels need a one-time measurement of the file."""
    return grade.correccion.balance_blancos_auto or grade.correccion.niveles_auto


def measure(src: Path, info: MediaInfo, run: Callable[..., None] | Any, *,
            samples: int = 5) -> Measured:
    """Measure `samples` frames spread over the file (or the single image)."""
    execute = _runner(run)
    with tempfile.TemporaryDirectory(prefix="enhance-measure-") as tmp:
        frames = []
        for index, seek in enumerate(_sample_times(info, samples)):
            out = Path(tmp) / f"{index}.rgb"
            execute(_decode_cmd(src, out, seek))
            frames.append(_read_pixels(out))
    return _statistics(frames)


def measure_frames(paths: Sequence[Path]) -> Measured:
    """Measure extracted preview frames (images)."""
    cancel = threading.Event()
    with tempfile.TemporaryDirectory(prefix="enhance-measure-") as tmp:
        frames = []
        for index, path in enumerate(paths):
            out = Path(tmp) / f"{index}.rgb"
            tools.run(_decode_cmd(path, out, None), cancel=cancel)
            frames.append(_read_pixels(out))
    return _statistics(frames)
