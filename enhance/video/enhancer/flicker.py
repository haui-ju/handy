"""Flicker metric of `--debug`: how much the quiet areas change from one frame to the next.

The value is the mean absolute luma difference (levels of 255) between consecutive frames, over
the blocks that barely move. Both videos are read as gray at the source size. A block is quiet
when its mean difference is under `QUIET_LEVELS`: averaging over the block tells real motion
from pixel noise. When input and output are aligned frame by frame (no stabilization, no
`--fps`) the input picks the blocks for both, so the two numbers cover the same pixels.
"""
from __future__ import annotations

import io
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from enhance_shared import tools
from enhancer.stages.base import StageContext

BLOCK = 8                  # pixels per side
QUIET_LEVELS = 4.0


@dataclass(frozen=True)
class Flicker:
    level: float           # mean difference in the quiet blocks, 0..255
    quiet_pct: float       # share of blocks that counted


def _frames(path: Path, size: tuple[int, int], ctx: StageContext) -> Iterator[np.ndarray]:
    width, height = size
    proc = tools.spawn([tools.find("ffmpeg"), "-v", "quiet", "-nostdin", "-i", path.resolve(),
                        "-an", "-sn", "-vf", f"scale={width}:{height}:flags=area,format=gray",
                        "-fps_mode", "passthrough", "-f", "rawvideo", "pipe:1"], stdout=-1)
    try:
        pipe = io.BufferedReader(proc.stdout)      # unbuffered pipes return short reads
        while len(data := pipe.read(width * height)) == width * height:
            if ctx.cancel.is_set():
                raise tools.Cancelled()
            yield np.frombuffer(data, np.uint8).reshape(height, width)
    finally:
        tools.terminate(proc, grace=2.0)
        proc.stdout.close()
        if proc.stderr:
            proc.stderr.close()


def _blocks(frame: np.ndarray, previous: np.ndarray) -> np.ndarray:
    """Mean absolute difference of every BLOCK x BLOCK tile (partial edges are dropped)."""
    diff = np.abs(frame.astype(np.int16) - previous)
    rows, cols = diff.shape[0] // BLOCK, diff.shape[1] // BLOCK
    tiles = diff[:rows * BLOCK, :cols * BLOCK].reshape(rows, BLOCK, cols, BLOCK)
    return tiles.mean(axis=(1, 3), dtype=np.float32)


class _Total:
    def __init__(self) -> None:
        self.sum, self.quiet, self.blocks = 0.0, 0, 0

    def add(self, diff: np.ndarray, quiet: np.ndarray) -> None:
        self.sum += float(diff[quiet].sum())
        self.quiet += int(quiet.sum())
        self.blocks += quiet.size

    def result(self) -> Flicker | None:
        if not self.quiet:
            return None
        return Flicker(self.sum / self.quiet, 100 * self.quiet / self.blocks)


def _alone(path: Path, size: tuple[int, int], ctx: StageContext) -> Flicker | None:
    total, previous = _Total(), None
    for frame in _frames(path, size, ctx):
        if previous is not None:
            diff = _blocks(frame, previous)
            total.add(diff, diff < QUIET_LEVELS)
        previous = frame
    return total.result()


def measure(src: Path, dst: Path, size: tuple[int, int], ctx: StageContext,
            aligned: bool) -> tuple[Flicker | None, Flicker | None]:
    """(input, output) flicker; None when a video has no quiet block."""
    if not aligned:
        return _alone(src, size, ctx), _alone(dst, size, ctx)
    before, after, previous = _Total(), _Total(), None
    for pair in zip(_frames(src, size, ctx), _frames(dst, size, ctx), strict=False):
        if previous is not None:
            diff_in, diff_out = (_blocks(f, p) for f, p in zip(pair, previous, strict=True))
            quiet = diff_in < QUIET_LEVELS
            before.add(diff_in, quiet)
            after.add(diff_out, quiet)
        previous = pair
    return before.result(), after.result()


def record(src: Path, dst: Path, size: tuple[int, int], ctx: StageContext,
           aligned: bool) -> None:
    """Write both values to `[pulido]`; a failed measurement never fails the file."""
    try:
        before, after = measure(src, dst, size, ctx, aligned)
    except tools.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - diagnostics only
        ctx.debug.event("pulido", "parpadeo", f"sin medir ({exc})")
        return
    for key, value in (("entrada", before), ("salida", after)):
        if value is None:
            ctx.debug.event("pulido", f"parpadeo_{key}", "sin zonas quietas")
            continue
        ctx.debug.event("pulido", f"parpadeo_{key}", value.level)
        ctx.debug.event("pulido", f"zonas_quietas_{key}_pct", value.quiet_pct)
