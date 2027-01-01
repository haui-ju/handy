"""`--fps` for the streaming engine: interpolate a segment at SOURCE resolution, before the AI.

The segment is decoded (stabilized and filtered) to PNG frames plus a few lookahead frames of
the next one, RIFE raises their rate, and the AI pipe then reads exactly the frames of this
segment at the target rate (`frames.frame_span(chunk, target)`), so segments join without
repeated or missing frames. The frame math is the one of `stages/interpolate.py`.

`ENHANCE_INTERPOLADOR=minterpolate` (internal) uses ffmpeg's motion interpolation instead:
about as slow and with broken hands on fast moves (lab measurements), so RIFE is the default.
"""
from __future__ import annotations

import dataclasses
import os
import shutil
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from enhance_shared import tools
from enhance_shared.probe import MediaInfo
from enhancer import frames, stabilize
from enhancer.options import Options
from enhancer.stages import interpolate
from enhancer.stages.base import StageContext

METHOD_ENV = "ENHANCE_INTERPOLADOR"
RIFE, MINTERPOLATE = "rife", "minterpolate"
CALIBRATION_STAGE = "interpolate-stream"    # apart from the classic stage: other resolution
COST_PER_MEGAPIXEL_FRAME = 0.17             # s per OUTPUT frame and source megapixel (measured)
MINTERPOLATE_FILTER = "minterpolate=fps={fps}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1"
# PNGs are read back with ffmpeg's default matrix (bt601): forcing it here keeps the source's
# YUV values through the round trip, whatever matrix the video declares.
TO_RGB = "scale=in_color_matrix=bt601,format=rgb24"


def target_fps(info: MediaInfo, options: Options) -> int | None:
    """The rate `--fps` asks for, or None when there is nothing to interpolate."""
    if interpolate.skip_text(info, options.fps) is not None:
        return None
    return interpolate.effective_target(options.fps or 1)


def method() -> str:
    return MINTERPOLATE if os.environ.get(METHOD_ENV) == MINTERPOLATE else RIFE


def check_installed() -> None:
    if method() == RIFE:
        interpolate.check_installed()


@dataclass(frozen=True)
class Source:
    """What the decoder needs to know about the video, shared by all segments."""

    src: Path
    fps: float
    target: int
    total: int                          # source frames of the whole video
    steps: tuple[str, ...]              # filter chain after `fps` and stabilization
    hardware: tuple[str, ...]
    stabilizer: Any = None


@dataclass(frozen=True)
class Result:
    pattern: Path                       # frame_%06d.png, numbered from 1
    frames: int                         # output frames of the segment
    originals: int                      # source frames of the segment
    seconds: float                      # decode + interpolation, without waiting for the GPU


def extract_command(source: Source, first: int, wanted: int, out: Path, workdir: Path,
                    extra_steps: tuple[str, ...] = ()) -> tuple[list[str | Path], Path | None]:
    """(ffmpeg that writes `wanted` frames from source frame `first` as PNGs, its cwd)."""
    steps = [f"fps={frames.rate(source.fps)}"]
    decode_first, decoded, cwd = first, wanted, None
    stabilizer = source.stabilizer
    if stabilizer:
        plan = stabilize.plan_chunk(first, wanted, stabilizer.total, stabilizer.strength)
        cwd = workdir
        piece = stabilize.slice_trf(stabilizer.trf, cwd / "motion.trf", plan,
                                    stabilizer.strength, stabilizer.total)
        steps.append(stabilize.chunk_filter(Path(piece.name), plan, stabilizer.strength,
                                            stabilizer.zoom).replace("interpol=bicubic",
                                                                     "interpol=bilinear"))
        decode_first, decoded = plan.decode_first, plan.count
    steps += [*source.steps, *extra_steps, TO_RGB]
    seek = max(0.0, (decode_first - frames.SEEK_MARGIN) / source.fps)
    cmd: list[str | Path] = [
        tools.find("ffmpeg"), "-v", "error", "-nostdin", "-y", *source.hardware,
        "-ss", f"{seek:.6f}", "-i", source.src, "-an", "-sn",
        "-vf", ",".join(s for s in steps if s), "-frames:v", str(decoded),
        "-compression_level", "1", "-start_number", "1", out / frames.FRAME_PATTERN]
    return cmd, cwd


def fill(folder: Path, keep: int) -> None:
    """Leave exactly `keep` frames: drop the lookahead ones, hold the last one if short."""
    found = sorted(folder.glob("*.png"))
    if not found:
        raise tools.ToolFailed("la interpolación no produjo cuadros")
    for extra in found[keep:]:
        extra.unlink()
    for number in range(len(found) + 1, keep + 1):
        shutil.copyfile(found[-1], folder / (frames.FRAME_PATTERN % number))


def segment(source: Source, chunk: frames.Chunk, workdir: Path, ctx: StageContext,
            gpu: Callable[[], Any], cancel: Any, stall: float,
            report: Callable[[float], None]) -> Result:
    """Build the target-rate frames of one segment in `workdir` (emptied first).

    `gpu()` is the context manager that keeps RIFE and the AI apart on the single iGPU.
    """
    shutil.rmtree(workdir, ignore_errors=True)
    in_dir, out_dir = workdir / "in", workdir / "out"
    in_dir.mkdir(parents=True)
    out_dir.mkdir()
    ctx = dataclasses.replace(ctx, cancel=cancel)
    first, count = frames.frame_span(chunk, source.fps)
    keep = interpolate.output_count(chunk, source.target)
    available = max(0, source.total - first - count)
    lookahead = interpolate.lookahead_count(count, available, source.fps, source.target)
    started = time.monotonic()
    if method() == MINTERPOLATE:
        # the filter drops the tail, so it gets the largest lookahead and the output is cut
        more = min(interpolate.MAX_LOOKAHEAD, available)
        cmd, cwd = extract_command(source, first, count + more, out_dir, workdir,
                                   (MINTERPOLATE_FILTER.format(fps=source.target),))
        ctx.run(cmd, cwd=cwd)
        fill(out_dir, keep)
        return Result(out_dir / frames.FRAME_PATTERN, keep, count, time.monotonic() - started)
    cmd, cwd = extract_command(source, first, count + lookahead, in_dir, workdir)
    ctx.run(cmd, cwd=cwd)
    decoded = frames.count_frames(in_dir)
    if not decoded:
        raise tools.ToolFailed("no se pudieron leer cuadros del tramo para interpolar")
    seconds = time.monotonic() - started
    total = interpolate.rife_count(decoded, source.fps, source.target)
    with gpu():
        started = time.monotonic()
        _run_rife(in_dir, out_dir, total, ctx, stall, report)
        seconds += time.monotonic() - started
    fill(out_dir, keep)
    shutil.rmtree(in_dir)
    return Result(out_dir / frames.FRAME_PATTERN, keep, count, seconds)


class _Expiring:
    """Cancel event of RIFE: the outer cancellation, or no new frame for too long."""

    def __init__(self, outer: Any) -> None:
        self.outer, self.stalled = outer, threading.Event()

    def is_set(self) -> bool:
        return self.outer.is_set() or self.stalled.is_set()


def _run_rife(in_dir: Path, out_dir: Path, count: int, ctx: StageContext, stall: float,
              report: Callable[[float], None]) -> None:
    """RIFE with progress and a watchdog; one retry (GPU aborts are usually one-offs)."""
    for attempt in (1, 2):
        cancel = _Expiring(ctx.cancel)
        stop = threading.Event()

        def watch(cancel: _Expiring = cancel, stop: threading.Event = stop) -> None:
            seen, moved = 0, time.monotonic()
            while not stop.wait(interpolate.POLL_SECONDS):
                now = frames.count_frames(out_dir)
                if now > seen:
                    seen, moved = now, time.monotonic()
                    report(min(1.0, now / count))
                elif time.monotonic() - moved > stall:
                    cancel.stalled.set()

        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        try:
            interpolate.run_rife(in_dir, out_dir, count,
                                 dataclasses.replace(ctx, cancel=cancel))
            return
        except tools.Cancelled:
            if ctx.cancel.is_set() or attempt == 2:
                if ctx.cancel.is_set():
                    raise
                raise tools.ToolFailed(f"RIFE sin avance durante {stall:.0f} s") from None
        except tools.ToolFailed:
            if attempt == 2:
                raise
        finally:
            stop.set()
            watcher.join()
        ctx.debug.event("fps", "reintento", out_dir.parent.name)
        for png in out_dir.glob("*.png"):
            png.unlink()
