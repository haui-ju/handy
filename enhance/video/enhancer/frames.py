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

from enhance_shared import tools, vulkan
from enhance_shared.grading import Graph, Share, build_share, ffmpeg_args, lut, share_scope
from enhance_shared.probe import MediaInfo
from enhancer import encode, stabilize
from enhancer.options import Options
from enhancer.stages.base import Progress, StageContext, report_stabilization

CHUNK_SECONDS = 10.0
FRAME_PATTERN = "frame_%06d.png"
SEEK_MARGIN = 0.25          # fraction of a frame subtracted from -ss so the first frame is kept

STEP_EXTRACT = "extraer cuadros"
STEP_ASSEMBLE = "armar tramo"
STEP_CONCAT = "unir tramos y audio"
STEP_ANALYZE = "analizando movimiento"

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


def share_graphs(ctx: StageContext) -> tuple[Graph | None, Graph | None]:
    """(pre, post) graphs of the filter part this stage absorbs; None where there is no work.

    `pre` runs when frames are extracted (before the AI), `post` when a chunk is assembled.
    """
    share: Share | None = ctx.share
    if share is None:
        return None, None
    grade, measured = share.grade, share.measured
    first = Share(grade, measured, True, False, share.protect)
    last = Share(grade, measured, False, True, share.protect)
    pre = _share_graph(ctx, first) if share.pre else None
    post = _share_graph(ctx, last) if share.post else None
    return (pre if pre and pre.chain else None), (post if post and post.chain else None)


def _share_graph(ctx: StageContext, part: Share) -> Graph:
    """Graph of one half of the filter, with its point-wise color baked into a LUT if possible."""
    baked = lut.prepare(part.grade, part.measured, share_scope(part), ctx.workdir, ctx.run,
                        protect=part.protect)
    return build_share(part, vulkan=vulkan.available(), baked=baked)


@dataclass(frozen=True)
class Stabilizer:
    """Motion analysis of the whole video, shared by every chunk (see stabilize.py)."""

    trf: Path
    strength: stabilize.Strength
    zoom: float                 # percent, computed once for the whole video
    total: int                  # frames of the whole video at the working fps


def extract(src: Path, chunk: Chunk, out_dir: Path, ctx: StageContext, *, fps: float,
            pre: Graph | None = None, stabilizer: Stabilizer | None = None) -> int:
    """Write the chunk's frames as frame_000001.png... at constant `fps`; return how many.

    Frames come out upright (ffmpeg autorotate) and without audio. `stabilizer` aligns the
    motion correction with the chunk (margin frames, trf slice, global zoom) and runs before
    `pre`, the technical correction (denoise, deblock...) applied to every frame on the way out.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    first, count = frame_span(chunk, fps)
    decode_first, wanted, steps = first, count, [f"fps={rate(fps)}"]
    cwd = None
    if stabilizer:
        plan = stabilize.plan_chunk(first, count, stabilizer.total, stabilizer.strength)
        cwd = out_dir.resolve().parent          # the slice lives next to the chunk, by name
        piece = stabilize.slice_trf(stabilizer.trf, cwd / f"c{first}.trf", plan,
                                    stabilizer.strength, stabilizer.total)
        steps.append(stabilize.chunk_filter(Path(piece.name), plan, stabilizer.strength,
                                            stabilizer.zoom))
        decode_first, wanted = plan.decode_first, plan.count
    if pre:
        steps.append(pre.chain)
    seek = max(0.0, (decode_first - SEEK_MARGIN) / fps)
    hardware = ffmpeg_args(pre)[0] if pre else []
    cmd = [tools.find("ffmpeg"), "-v", "error", "-nostdin", "-y", *hardware, "-ss", f"{seek:.6f}",
           "-i", src.resolve() if cwd else src, "-an", "-sn", "-vf", ",".join(steps),
           "-fps_mode", "cfr", "-frames:v", str(wanted), "-start_number", "1",
           (out_dir / FRAME_PATTERN).resolve() if cwd else out_dir / FRAME_PATTERN]
    ctx.run(cmd, cwd=cwd)
    return count_frames(out_dir)


def prepare_stabilizer(src: Path, info: MediaInfo, ctx: StageContext) -> Stabilizer | None:
    """Analyse the motion once before the chunks (None when this stage must not stabilize)."""
    if not ctx.options.stabilize or ctx.skip_stabilize or info.kind != "video":
        return None
    strength = stabilize.resolve(ctx.options.stabilize)
    stabilize.require(ctx.run)
    fps = info.fps or 1.0
    duration = info.duration or 0.0
    if ctx.prefetch is not None:
        ctx.prefetch.deliver(src, ctx, fps=rate(fps), step=STEP_ANALYZE)
    if not stabilize.is_analyzed(ctx.workdir, strength):
        ctx.report(Progress(STEP_ANALYZE, 0.0, unit="s", done=0.0, total=duration))

    def report(fraction: float) -> None:
        ctx.report(Progress(STEP_ANALYZE, 0.0, unit="s", done=fraction * duration, total=duration))

    chosen = stabilize.select(src, ctx.workdir, ctx.options.stabilize,
                              ctx.options.stabilize_zoom_max, ctx.run, fps=rate(fps),
                              on_line=tools.ffmpeg_progress(duration, report))
    report_stabilization(ctx, chosen)
    last = plan_chunks(info)[-1]
    return Stabilizer(chosen.trf, chosen.strength, chosen.zoom,
                      round((last.start + last.duration) * fps))


def count_frames(directory: Path) -> int:
    return sum(1 for _ in directory.glob("*.png"))


def assemble(frames_dir: Path, fps: float, dst: Path, ctx: StageContext,
             video_filter: str | None = None, post: Graph | None = None) -> None:
    """Encode `frame_%06d.png` into a video chunk without audio (atomic via .part).

    `video_filter` (e.g. a lanczos downscale) runs first, then `post` (the look), in the same
    encode; the even-size crop goes last.
    """
    even = "crop=trunc(iw/2)*2:trunc(ih/2)*2"
    chain = ",".join(part for part in (video_filter, post.chain if post else "", even) if part)
    hardware = ffmpeg_args(post)[0] if post else []
    tmp = dst.with_name(f"{dst.stem}.part{dst.suffix}")

    def build(options: Options) -> list[str | Path]:
        opts = encode.effective(options, hardware)
        return [tools.find("ffmpeg"), "-v", "error", "-nostdin", "-y", *hardware,
                *encode.device_args(opts), "-framerate", rate(fps),
                "-i", frames_dir / FRAME_PATTERN, "-vf", encode.video_filter(chain, opts), "-an",
                *encode.video_args(opts), "-r", rate(fps), "-metadata:s:v", "rotate=0", tmp]

    ctx.run_encode(build)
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
        ctx.run(cmd)
    finally:
        listing.unlink(missing_ok=True)


def process_by_chunks(src: Path, dst: Path, info: MediaInfo, ctx: StageContext,
                      transform: Transform, out_fps: float,
                      video_filter: str | None = None,
                      stabilizer: Stabilizer | None = None) -> None:
    """For each pending chunk: extract -> transform(in_dir, out_dir, chunk) -> assemble.

    `transform` must leave frames named `frame_%06d.png` in `out_dir`. `out_fps` is the
    rate of those frames. `video_filter` is an optional ffmpeg filter applied at assemble
    time (e.g. a lanczos downscale). When `ctx.share` is set, its pre part is applied while
    extracting and its post part while assembling. Finished chunks leave a marker and are
    skipped on rerun.
    """
    fps = info.fps or 1.0
    chunks = plan_chunks(info)
    parts = [_part_path(ctx.workdir, c) for c in chunks]
    graphs = share_graphs(ctx)
    _report_reused(chunks, parts, ctx)
    for chunk, part in zip(chunks, parts, strict=True):
        if _is_done(part):
            continue
        _run_chunk(src, chunk, part, len(chunks), ctx, transform, (fps, out_fps),
                   video_filter, graphs, stabilizer)
    _check_cancel(ctx)
    ctx.report(Progress(STEP_CONCAT, 1.0))
    concat(parts, src, info, dst, ctx)


def chunk_ranges(numbers: Sequence[int]) -> str:
    """Compact chunk list: (1, 2, 3, 5) -> "1–3, 5"."""
    groups: list[list[int]] = []
    for number in sorted(numbers):
        if groups and number == groups[-1][-1] + 1:
            groups[-1].append(number)
        else:
            groups.append([number])
    return ", ".join(str(g[0]) if len(g) == 1 else f"{g[0]}–{g[-1]}" for g in groups)


def _report_reused(chunks: Sequence[Chunk], parts: Sequence[Path], ctx: StageContext) -> None:
    """Tell the screen and the log which chunks come from an earlier run."""
    reused = tuple(c.index + 1 for c, part in zip(chunks, parts, strict=True) if _is_done(part))
    if not reused:
        return
    word = "tramo" if len(reused) == 1 else "tramos"
    ending = "reutilizado" if len(reused) == 1 else "reutilizados"
    ctx.report(Progress(STEP_EXTRACT, None, note=f"{word} {chunk_ranges(reused)} {ending} "
                        "de una corrida anterior", reused=reused))


def _run_chunk(src: Path, chunk: Chunk, part: Path, total: int, ctx: StageContext,
               transform: Transform, rates: tuple[float, float], video_filter: str | None,
               graphs: tuple[Graph | None, Graph | None],
               stabilizer: Stabilizer | None = None) -> None:
    fps, out_fps = rates
    pre, post = graphs
    work = ctx.workdir / "chunks" / str(chunk.index)
    in_dir, out_dir = work / "in", work / "out"
    _reset(work, part)
    in_dir.mkdir(parents=True)
    out_dir.mkdir()
    where = Where(chunk, total)
    expected = frame_span(chunk, fps)[1]
    ctx.report(where.event(STEP_EXTRACT, chunk.index / total, 0, expected))
    extracted = extract(src, chunk, in_dir, ctx, fps=fps, pre=pre, stabilizer=stabilizer)
    ctx.report(where.event(STEP_EXTRACT, (chunk.index + 0.05) / total, extracted, extracted))
    _check_cancel(ctx)
    transform(in_dir, out_dir, chunk)
    _check_cancel(ctx)
    produced = count_frames(out_dir)
    ctx.report(where.event(STEP_ASSEMBLE, (chunk.index + 0.9) / total, 0, produced))
    assemble(out_dir, out_fps, part, ctx, video_filter, post)
    shutil.rmtree(work)
    _done_marker(part).touch()
    ctx.report(where.event(STEP_ASSEMBLE, (chunk.index + 1) / total, produced, produced))


@dataclass(frozen=True)
class Where:
    """Position of a chunk in the video, to build its progress events."""

    chunk: Chunk
    total: int

    def event(self, step: str, fraction: float, done: int, total: int) -> Progress:
        span = (self.chunk.start, self.chunk.start + self.chunk.duration)
        return Progress(step, fraction, chunk=(self.chunk.index + 1, self.total),
                        chunk_span=span, done=done, total=total)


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
