"""Applies a shared filter to a photo, staying in RGB (never through yuv420p10le)."""
from __future__ import annotations

import tempfile
import threading
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np
from PIL import Image

from enhance_shared import grading, tools
from enhance_shared.debug import NullDebug
from imager.photo import to_uint

Trace = Callable[[str], None]


def rgb_chain(chain: str) -> str:
    """The shared graph is written for video and ends in 4:2:0 YUV; a photo stays in 16-bit RGB.
    Grain still needs a luma plane, without chroma subsampling."""
    chain = chain.replace(f"format={grading.graph.OUTPUT_FORMAT}",
                          f"format={grading.graph.WORKING_FORMAT}")
    return chain.replace("noise=", "format=yuv444p,noise=")


def _run(cmd: Sequence[str | Path]) -> None:
    tools.run(cmd, cancel=threading.Event())


def _measure(source: np.ndarray) -> grading.Measured:
    """White balance, levels and clipping sample of the original photo."""
    with tempfile.TemporaryDirectory(prefix="enhance-measure-") as tmp:
        path = Path(tmp) / "source.png"
        Image.fromarray(to_uint(source, 8)).save(path, compress_level=1)
        return grading.measure_frames([path])


def chain_for(grade: grading.Grade, source: np.ndarray, *, protect: bool,
              debug: NullDebug) -> tuple[str, str]:
    """(RGB filtergraph, Spanish warning) of `grade` for this photo."""
    measured = _measure(source) if protect or grading.needs_measure(grade) else None
    protection = grading.protect(grade, measured, enabled=protect, run=_run, debug=debug)
    graph = grading.build_graph(grading.for_still(protection.grade), measured, vulkan=False,
                                protect=protect)
    return rgb_chain(graph.chain), protection.warning


def apply(rgb: np.ndarray, chain: str, trace: Trace = lambda line: None) -> np.ndarray:
    """Run `chain` over `rgb` with ffmpeg, 16-bit RGB in and out."""
    if not chain:
        return rgb
    height, width = rgb.shape[:2]
    with tempfile.TemporaryDirectory(prefix="enhance-look-") as tmp:
        source, out = Path(tmp) / "in.raw", Path(tmp) / "out.raw"
        to_uint(rgb, 16).astype("<u2").tofile(source)
        cmd = [tools.find("ffmpeg"), "-v", "error", "-nostdin", "-y", "-f", "rawvideo",
               "-pixel_format", "rgb48le", "-video_size", f"{width}x{height}", "-i", source,
               "-frames:v", "1", "-vf", chain, "-f", "rawvideo", "-pix_fmt", "rgb48le", out]
        trace(" ".join(map(str, cmd)))
        _run(cmd)
        result = np.fromfile(out, dtype="<u2")
    return result.reshape(height, width, 3).astype(np.float32) / 65535.0
