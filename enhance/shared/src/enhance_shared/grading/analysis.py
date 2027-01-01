"""One-time measurement of white balance and levels, so the correction is constant (no flicker).

`measure` decodes a few tiny frames (96x96 raw RGB) and computes with numpy:
- grayworld gains per channel, ignoring near-black and near-white pixels, clamped to +-10 %;
- the 1st and 99th luminance percentiles, with some headroom around them and limited so the
  levels never stretch more than `MAX_BLACK` / `MIN_WHITE` allow.

Running ffmpeg: `measure` takes `run`, either a `StageContext` (uses `ctx.run`, so cancel and
`--log` apply) or any callable `run(cmd)` (for previews: `lambda cmd: tools.run(cmd,
cancel=event)`). `measure_frames` measures already extracted preview images (jpg/png) and runs
ffmpeg only to decode them.
"""
from __future__ import annotations

import tempfile
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np

from enhance_shared import tools
from enhance_shared.grading.schema import Grade
from enhance_shared.probe import MediaInfo

SIDE = 96                       # frames are scaled to SIDE x SIDE (only statistics matter)
SAMPLE_SIDE = 256               # clipping sample: nearest neighbour keeps the real extremes
GAIN_LIMIT = 0.10               # +-10 % per channel
GAIN_STRENGTH = 0.6             # apply 60 % of the grayworld correction (keeps the ambiance)
IGNORE_BELOW, IGNORE_ABOVE = 0.06, 0.94   # near-black / near-white pixels are not "gray"
MAX_BLACK, MIN_WHITE = 0.12, 0.88         # automatic levels never go beyond these
# The percentiles land this far from pure black / white: stretching them all the way to 0 / 1
# would turn every pixel around them into flat black or white.
BLACK_HEADROOM, WHITE_HEADROOM = 0.045, 0.025
LUMA = np.array([0.2126, 0.7152, 0.0722])


@dataclass(frozen=True)
class Measured:
    gains: tuple[float, float, float]   # multipliers for R, G, B
    black: float                        # input black point, 0..1
    white: float                        # input white point, 0..1
    # N x 3 uint8 pixels of the measured frames (nearest neighbour), used by `protection`
    sample: np.ndarray | None = field(default=None, compare=False, repr=False)


def _decode_cmd(source: Path, out: Path, sample: Path,
                seek: float | None) -> list[str | Path]:
    """Two outputs of one frame: the tiny one for statistics and the clipping sample."""
    seek_args = ["-ss", f"{seek:.3f}"] if seek is not None else []
    tail = ["-pix_fmt", "rgb24", "-f", "rawvideo"]
    return [tools.find("ffmpeg"), "-v", "error", "-y", *seek_args, "-i", source,
            "-frames:v", "1", "-vf", f"scale={SAMPLE_SIDE}:{SAMPLE_SIDE}:flags=neighbor",
            *tail, sample,
            "-frames:v", "1", "-vf", f"scale={SIDE}:{SIDE}", *tail, out]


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
    return Measured(gains=gains,  # type: ignore[arg-type]
                    black=min(max(black - BLACK_HEADROOM, 0.0), MAX_BLACK),
                    white=max(min(white + WHITE_HEADROOM, 1.0), MIN_WHITE))


def _with_sample(measured: Measured, samples: list[Path]) -> Measured:
    found = [np.fromfile(p, dtype=np.uint8).reshape(-1, 3) for p in samples if p.exists()]
    return replace(measured, sample=np.concatenate(found) if found else None)


def _sample_times(info: MediaInfo, samples: int) -> list[float | None]:
    if info.kind == "image" or not info.duration:
        return [None]
    return [info.duration * (i + 0.5) / samples for i in range(samples)]


def _runner(run: Callable[..., None] | Any) -> Callable[..., None]:
    return run.run if hasattr(run, "run") else run


def needs_measure(grade: Grade) -> bool:
    """Automatic white balance / levels need a one-time measurement of the file."""
    return grade.correccion.balance_blancos_auto or grade.correccion.niveles_auto


def _collect(run: Callable[..., None], sources: list[tuple[Path, float | None]]) -> Measured:
    with tempfile.TemporaryDirectory(prefix="enhance-measure-") as tmp:
        frames, samples = [], []
        for index, (source, seek) in enumerate(sources):
            out, sample = Path(tmp) / f"{index}.rgb", Path(tmp) / f"{index}.sample"
            run(_decode_cmd(source, out, sample, seek))
            frames.append(_read_pixels(out))
            samples.append(sample)
        return _with_sample(_statistics(frames), samples)


def measure(src: Path, info: MediaInfo, run: Callable[..., None] | Any, *,
            samples: int = 5) -> Measured:
    """Measure `samples` frames spread over the file (or the single image)."""
    return _collect(_runner(run), [(src, seek) for seek in _sample_times(info, samples)])


def measure_frames(paths: Sequence[Path]) -> Measured:
    """Measure extracted preview frames (images)."""
    cancel = threading.Event()
    return _collect(lambda cmd: tools.run(cmd, cancel=cancel),
                    [(path, None) for path in paths])
