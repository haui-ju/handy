"""Frame interpolation stage: RIFE (ncnn-vulkan) raises the frame rate of videos.

How `rife-ncnn-vulkan -i <dir of M frames> -n <T>` spaces its output (measured on this
machine, task 3.2): output frame k (k = 0..T-1) is the interpolation at input time
`k * M / T`, in input-frame units, clamped to the last input frame. So the first output
is the first input, and with an integer ratio the originals reappear at exact positions;
when `k * M / T` runs past `M - 1` the last input frame is repeated (T = 2M gives
`... last, last`). Hence an output step of `fps / N` needs `T = round(M * N / fps)`.

Chunk boundaries: each chunk gets a few extra "lookahead" frames from the next chunk, so the
outputs near its end are true interpolations towards the next chunk instead of repeats of
the last frame. Only the first `m = frame_span(chunk, N)` outputs are kept; the next chunk
generates its own first frame, so nothing is duplicated or lost. The number of lookahead
frames (1..MAX_LOOKAHEAD) is the one whose `M * N / fps` is closest to an integer, which
keeps the rounding of `T` from shifting the output grid (< 0.1 output frame at the boundary).

Speed measured on the Arrow Lake iGPU (task 3.2): a 10 s, 576x1024, 30 -> 60 fps chunk
(600 output frames, 0.59 MP each) takes 37.5 s end to end (extract + RIFE + HEVC encode),
about 0.106 s per output megapixel-frame; COST_PER_MEGAPIXEL_FRAME rounds that to 0.11.
"""
from __future__ import annotations

import shutil
import threading
import time
from collections.abc import Callable
from pathlib import Path

from enhance_shared import tools
from enhance_shared.probe import MediaInfo
from enhancer import calibration, frames
from enhancer.options import Options
from enhancer.stages import upscale
from enhancer.stages.base import Progress, StageContext

BINARY = "rife-ncnn-vulkan"
MODELS_TOOL = "rife"
STAGE_KEY = "interpolate"    # key of the learned speeds in the calibration file
MODEL = "rife-v4.6"
MAX_FPS = 120
STEP_INTERPOLATE = "interpolar cuadros"
GPU_ID = "0"
THREADS = "1:2:2"           # load:proc:save threads
MAX_LOOKAHEAD = 8           # candidate extra frames taken from the next chunk
POLL_SECONDS = 1.0
COST_PER_MEGAPIXEL_FRAME = 0.11  # seconds per output megapixel-frame (measured, see docstring)
SAME_RATE_MARGIN = 0.5      # N <= fps + margin counts as "already that rate" (29.97 vs 30)

Rife = Callable[[Path, Path, int, StageContext], None]   # (in_dir, out_dir, T, ctx)


def effective_target(requested: int | float) -> int:
    """Clamp N to MAX_FPS; N < 1 is an error."""
    if requested < 1:
        raise ValueError("--fps debe ser un entero mayor o igual a 1.")
    return min(int(requested), MAX_FPS)


def skip_text(info: MediaInfo, requested: int | None) -> str | None:
    if info.kind != "video":
        return "solo se interpola video"
    if requested is None:
        return "no se pidió --fps"
    target = effective_target(requested)
    if target <= (info.fps or 0.0) + SAME_RATE_MARGIN:
        return f"ya tiene {target} fps o más"
    return None


def output_count(chunk: frames.Chunk, target: int) -> int:
    """Output frames of a chunk; cumulative rounding so the total never drifts."""
    return frames.frame_span(chunk, target)[1]


def rife_count(inputs: int, fps: float, target: int) -> int:
    """T for `-n`: output step of fps/target input frames over `inputs` frames."""
    return max(1, round(inputs * target / fps))


def lookahead_count(n_in: int, available: int, fps: float, target: int) -> int:
    """Lookahead frames (0..available) whose total makes `T` closest to an exact ratio."""
    if available <= 0:
        return 0
    best = min(range(1, min(MAX_LOOKAHEAD, available) + 1),
               key=lambda extra: _ratio_error(n_in + extra, fps, target))
    return best


def _ratio_error(inputs: int, fps: float, target: int) -> float:
    ideal = inputs * target / fps
    return abs(ideal - round(ideal)) / ideal


def target_counts(n_in: int, lookahead: int, fps: float, target: int) -> tuple[int, int]:
    """(inputs M given to RIFE, T for -n) for a chunk with `n_in` frames and `lookahead` extra."""
    inputs = n_in + lookahead
    return inputs, rife_count(inputs, fps, target)


def gpu_threads() -> str:
    """Thread layout: the benchmark's choice when there is one, the default otherwise."""
    return calibration.tool_config("rife", MODEL, calibration.GpuConfig(THREADS)).threads


def rife_cmd(in_dir: Path, out_dir: Path, count: int) -> list[str | Path]:
    model = tools.models_dir(MODELS_TOOL) / MODEL
    return [tools.find(BINARY), "-i", in_dir, "-o", out_dir, "-m", model,
            "-n", str(count), "-f", frames.FRAME_PATTERN, "-g", GPU_ID, "-j", gpu_threads()]


def run_rife(in_dir: Path, out_dir: Path, count: int, ctx: StageContext) -> None:
    """Run RIFE; a tool failure becomes a Spanish message with a hint first."""
    try:
        ctx.run(rife_cmd(in_dir, out_dir, count))
    except tools.ToolFailed as exc:
        raise tools.ToolFailed(
            "RIFE falló; ejecuta `python3 enhance.py doctor` (GPU Vulkan o memoria; "
            f"prueba con --scale menor si usas el modo ai).\n{exc}"
        ) from exc


def _watch(out_dir: Path, report: Callable[[int], None], stop: threading.Event) -> None:
    """Report the number of output PNGs every second (never going backwards)."""
    last = 0
    while not stop.wait(POLL_SECONDS):
        last = max(last, frames.count_frames(out_dir))
        report(last)


def _next_chunk(src_chunks: list[frames.Chunk], chunk: frames.Chunk) -> frames.Chunk | None:
    following = chunk.index + 1
    return src_chunks[following] if following < len(src_chunks) else None


def _add_lookahead(src: Path, nxt: frames.Chunk, wanted: int, in_dir: Path, first_number: int,
                   ctx: StageContext, fps: float,
                   stabilizer: frames.Stabilizer | None = None) -> int:
    """Copy the first `wanted` frames of the next chunk into `in_dir`; return how many."""
    pre = frames.share_graphs(ctx)[0]
    scratch = in_dir.parent / "lookahead"
    probe_chunk = frames.Chunk(nxt.index, nxt.start, wanted / fps)
    try:
        frames.extract(src, probe_chunk, scratch, ctx, fps=fps, pre=pre, stabilizer=stabilizer)
        picked = sorted(scratch.glob("*.png"))[:wanted]
        for offset, png in enumerate(picked):
            shutil.copyfile(png, in_dir / (frames.FRAME_PATTERN % (first_number + offset)))
        return len(picked)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def _trim(out_dir: Path, keep: int) -> None:
    """Delete outputs past the first `keep` (they belong to the lookahead / next chunk)."""
    for png in sorted(out_dir.glob("*.png"))[keep:]:
        png.unlink()


def make_transform(ctx: StageContext, src: Path, info: MediaInfo, target: int,
                   rife: Rife, produced: list[int] | None = None,
                   stabilizer: frames.Stabilizer | None = None) -> frames.Transform:
    fps = info.fps or 1.0
    chunks = frames.plan_chunks(info)

    def transform(in_dir: Path, out_dir: Path, chunk: frames.Chunk) -> None:
        n_in = frames.count_frames(in_dir)
        nxt = _next_chunk(chunks, chunk)
        available = frames.frame_span(nxt, fps)[1] if nxt else 0
        extra = lookahead_count(n_in, available, fps, target)
        if nxt and extra:
            extra = _add_lookahead(src, nxt, extra, in_dir, n_in + 1, ctx, fps, stabilizer)
        _, count = target_counts(n_in, extra, fps, target)
        keep = output_count(chunk, target)
        _run_watched(rife, in_dir, out_dir, count, ctx, frames.Where(chunk, len(chunks)))
        _trim(out_dir, keep)
        if produced is not None:
            produced.append(keep)

    return transform


def _run_watched(rife: Rife, in_dir: Path, out_dir: Path, count: int, ctx: StageContext,
                 where: frames.Where) -> None:
    def report(counted: int) -> None:
        fraction = min(1.0, counted / count) if count else 0.0
        ctx.report(where.event(STEP_INTERPOLATE,
                               (where.chunk.index + 0.9 * fraction) / where.total,
                               min(counted, count), count))

    report(0)
    stop = threading.Event()
    watcher = threading.Thread(target=_watch, args=(out_dir, report, stop), daemon=True)
    watcher.start()
    try:
        rife(in_dir, out_dir, count, ctx)
    finally:
        stop.set()
        watcher.join()
    report(count)


def _input_megapixels(info: MediaInfo, options: Options) -> float:
    """Megapixels RIFE will really see: the planned info is the original, before the AI scale."""
    megapixels = info.width * info.height / 1e6
    if options.mode == "ai":
        scale = upscale.effective_scale(info, options.scale) or options.scale
        megapixels *= scale ** 2
    return megapixels


class InterpolateStage:
    name = "interpolate"

    def skip_reason(self, info: MediaInfo, options: Options) -> str | None:
        return skip_text(info, options.fps)

    def output_suffix(self, info: MediaInfo) -> str:
        return ".mp4"

    def weight(self, info: MediaInfo, options: Options) -> float:
        target = effective_target(options.fps or 1)
        out_frames = (info.duration or 0.0) * target
        megapixels = info.width * info.height / 1e6
        measured = self._measured(info, options)
        if measured is not None:
            return out_frames * _input_megapixels(info, options) * measured
        return out_frames * megapixels * COST_PER_MEGAPIXEL_FRAME

    def is_calibrated(self, info: MediaInfo, options: Options) -> bool:
        return self._measured(info, options) is not None

    @staticmethod
    def _measured(info: MediaInfo, options: Options) -> float | None:
        return calibration.cost(STAGE_KEY, MODEL, 1, _input_megapixels(info, options))

    def run(self, src: Path, dst: Path, info: MediaInfo, ctx: StageContext) -> None:
        requested = ctx.options.fps
        if requested is None:
            raise ValueError("La etapa interpolate necesita --fps.")
        target = effective_target(requested)
        if target != requested:
            ctx.report(Progress(STEP_INTERPOLATE, None, note=f"--fps limitado a {MAX_FPS}"))
        check_installed()
        produced: list[int] = []
        stabilizer = frames.prepare_stabilizer(src, info, ctx)
        transform = make_transform(ctx, src, info, target, run_rife, produced, stabilizer)
        started = time.monotonic()
        frames.process_by_chunks(src, dst, info, ctx, transform, float(target),
                                 stabilizer=stabilizer)
        calibration.record(STAGE_KEY, MODEL, 1, info.width * info.height / 1e6,
                           sum(produced), time.monotonic() - started)


def check_installed() -> None:
    """Fail early with the Spanish ToolMissing message if RIFE or its model is absent."""
    tools.find(BINARY)
    if not (tools.models_dir(MODELS_TOOL) / MODEL).is_dir():
        raise tools.ToolMissing(
            f"Falta el modelo {MODEL} de RIFE. Ejecuta ../install.sh o `python3 enhance.py doctor`."
        )
