"""Chunked frame processing: extract PNGs, transform them, re-encode, concat with audio.

Video is processed in chunks of `CHUNK_SECONDS` so only one chunk of PNG frames is on
disk at a time, and a finished chunk is never repeated after an interruption.

Workdir layout (inside `ctx.workdir`):
    chunks/<index>/in|out        PNG frames of the chunk being processed (deleted when done)
    parts/part_<index>.mp4       encoded chunk without audio
    parts/part_<index>.done      empty marker written after the part is in place
"""
from __future__ import annotations

import math
import shutil
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from enhancer import encode, tools
from enhancer.probe import MediaInfo
from enhancer.stages.base import StageContext

CHUNK_SECONDS = 10.0
FRAME_PATTERN = "frame_%06d.png"
SEEK_MARGIN = 0.25          # fraction of a frame subtracted from -ss so the first frame is kept

Transform = Callable[[Path, Path, "Chunk"], None]


@dataclass(frozen=True)
class Chunk:
    index: int
    start: float
    duration: float


def plan_chunks(info: MediaInfo, seconds: float = CHUNK_SECONDS) -> list[Chunk]:
    """Consecutive chunks covering the whole duration without gaps or overlaps."""
    total = info.duration or 0.0
    count = max(1, math.ceil(total / seconds - 1e-9))
    return [Chunk(i, i * seconds, min(seconds, total - i * seconds)) for i in range(count)]


def frame_span(chunk: Chunk, fps: float) -> tuple[int, int]:
    """(first frame, frame count) of a chunk; boundaries are shared so nothing drifts."""
    first = round(chunk.start * fps)
    end = round((chunk.start + chunk.duration) * fps)
    return first, max(1, end - first)


def rate(fps: float) -> str:
    """Exact-ish rational text for ffmpeg (29.97 -> 30000/1001)."""
    frac = Fraction(fps).limit_denominator(1001)
    return f"{frac.numerator}/{frac.denominator}"


def extract(src: Path, chunk: Chunk, out_dir: Path, ctx: StageContext, *, fps: float) -> int:
    """Write the chunk's frames as frame_000001.png... at constant `fps`; return how many.

    Frames come out upright (ffmpeg autorotate) and without audio.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    first, count = frame_span(chunk, fps)
    seek = max(0.0, (first - SEEK_MARGIN) / fps)
    cmd = [tools.find("ffmpeg"), "-v", "error", "-nostdin", "-y", "-ss", f"{seek:.6f}",
           "-i", src, "-an", "-sn", "-vf", f"fps={rate(fps)}", "-fps_mode", "cfr",
           "-frames:v", str(count), "-start_number", "1", out_dir / FRAME_PATTERN]
    tools.run(cmd, cancel=ctx.cancel)
    return count_frames(out_dir)


def count_frames(directory: Path) -> int:
    return sum(1 for _ in directory.glob("*.png"))


def assemble(frames_dir: Path, fps: float, dst: Path, ctx: StageContext,
             video_filter: str | None = None) -> None:
    """Encode `frame_%06d.png` into a video chunk without audio (atomic via .part)."""
    even = "crop=trunc(iw/2)*2:trunc(ih/2)*2"
    chain = f"{video_filter},{even}" if video_filter else even
    tmp = dst.with_name(f"{dst.stem}.part{dst.suffix}")
    cmd = [tools.find("ffmpeg"), "-v", "error", "-nostdin", "-y", "-framerate", rate(fps),
           "-i", frames_dir / FRAME_PATTERN, "-vf", chain, "-an",
           *encode.video_args(ctx.options), "-r", rate(fps), "-metadata:s:v", "rotate=0", tmp]
    tools.run(cmd, cancel=ctx.cancel)
    tmp.replace(dst)


def concat(parts: Sequence[Path], audio_source: Path, info: MediaInfo, dst: Path,
           ctx: StageContext) -> None:
    """Join parts with stream copy and add the original audio and metadata."""
    listing = dst.with_name(f"{dst.stem}.concat.txt")
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in parts))
    try:
        cmd = [tools.find("ffmpeg"), "-v", "error", "-nostdin", "-y",
               "-f", "concat", "-safe", "0", "-i", listing,
               *encode.mux_args(audio_source), "-c:v", "copy", *encode.audio_args(info), dst]
        tools.run(cmd, cancel=ctx.cancel)
    finally:
        listing.unlink(missing_ok=True)


def process_by_chunks(src: Path, dst: Path, info: MediaInfo, ctx: StageContext,
                      transform: Transform, out_fps: float,
                      video_filter: str | None = None) -> None:
    """For each pending chunk: extract -> transform(in_dir, out_dir, chunk) -> assemble.

    `transform` must leave frames named `frame_%06d.png` in `out_dir`. `out_fps` is the
    rate of those frames. `video_filter` is an optional ffmpeg filter applied at assemble
    time (e.g. a lanczos downscale). Finished chunks leave a marker and are skipped on rerun.
    """
    fps = info.fps or 1.0
    chunks = plan_chunks(info)
    parts = [_part_path(ctx.workdir, c) for c in chunks]
    for chunk, part in zip(chunks, parts, strict=True):
        if _is_done(part):
            continue
        _run_chunk(src, chunk, part, len(chunks), ctx, transform, fps, out_fps, video_filter)
    _check_cancel(ctx)
    ctx.report("uniendo tramos", 1.0)
    concat(parts, src, info, dst, ctx)


def _run_chunk(src: Path, chunk: Chunk, part: Path, total: int, ctx: StageContext,
               transform: Transform, fps: float, out_fps: float,
               video_filter: str | None) -> None:
    work = ctx.workdir / "chunks" / str(chunk.index)
    in_dir, out_dir = work / "in", work / "out"
    _reset(work, part)
    in_dir.mkdir(parents=True)
    out_dir.mkdir()
    ctx.report("extrayendo cuadros", chunk.index / total)
    extract(src, chunk, in_dir, ctx, fps=fps)
    _check_cancel(ctx)
    transform(in_dir, out_dir, chunk)
    _check_cancel(ctx)
    ctx.report("armando video", (chunk.index + 0.9) / total)
    assemble(out_dir, out_fps, part, ctx, video_filter)
    shutil.rmtree(work)
    _done_marker(part).touch()
    ctx.report("armando video", (chunk.index + 1) / total)


def _part_path(workdir: Path, chunk: Chunk) -> Path:
    return workdir / "parts" / f"part_{chunk.index}.mp4"


def _done_marker(part: Path) -> Path:
    return part.with_suffix(".done")


def _is_done(part: Path) -> bool:
    return _done_marker(part).exists() and part.exists()


def _reset(work: Path, part: Path) -> None:
    """Discard leftovers of an interrupted chunk."""
    shutil.rmtree(work, ignore_errors=True)
    part.parent.mkdir(parents=True, exist_ok=True)
    for stale in (part, _done_marker(part), part.with_name(f"{part.stem}.part{part.suffix}")):
        stale.unlink(missing_ok=True)


def _check_cancel(ctx: StageContext) -> None:
    if ctx.cancel.is_set():
        raise tools.Cancelled()
