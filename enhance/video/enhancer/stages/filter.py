"""Filter stage: applies the selected YAML grade (color, light, look, finish) with ffmpeg."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from enhance_shared import tools, vulkan
from enhance_shared.grading import (
    Grade,
    Graph,
    Measured,
    build_graph,
    ffmpeg_args,
    for_still,
    lut,
    measure,
    needs_measure,
    protect,
)
from enhance_shared.probe import MediaInfo
from enhancer import encode
from enhancer.options import Options
from enhancer.stages.base import Progress, StageContext

STEP_MEASURE = "midiendo color"
STEP_APPLY = "aplicando filtro"
SECONDS = "s"
MEASURE_SHARE = 0.05         # fraction of the stage bar used by the one-time measurement

REFERENCE_PIXELS = 1920 * 1080
BASE_COST = 2.5              # encode seconds per video second at 1080p (10-bit HEVC, CRF 18)
IMAGE_COST = 1.0
ABSORBED_COST = 0.3         # extra per video second when the grade rides an existing encode
EXTRA_COSTS = {"denoise_fast": 0.3, "denoise_high": 6.0, "clarity": 0.8, "lut": 0.6,
               "deband": 0.4, "measure": 2.0}


def absorbed_weight(info: MediaInfo, options: Options) -> float:
    """Estimated seconds the filter adds when a stage applies it inside its own encode."""
    grade = options.filter_grade
    if grade is None or info.kind != "video":
        return 0.0
    pixels = info.width * info.height
    return (info.duration or 0.0) * pixels / REFERENCE_PIXELS * (ABSORBED_COST + _extra_cost(grade))


def _extra_cost(grade: Grade) -> float:
    detail, costs = grade.detalle, EXTRA_COSTS
    noise = detail.reduccion_ruido
    total = costs["measure"] if needs_measure(grade) else 0.0
    if noise.luminancia or noise.color:
        total += costs["denoise_high"] if noise.calidad == "alta" else costs["denoise_fast"]
    total += costs["clarity"] if grade.basico.claridad or grade.basico.textura else 0.0
    total += costs["lut"] if grade.lut.archivo else 0.0
    total += costs["deband"] if detail.quitar_bandas else 0.0
    return total


class FilterStage:
    """Single ffmpeg pass that applies the grade (video: HEVC 10-bit; photo: PNG). Stateless."""

    name = "filter"

    def skip_reason(self, info: MediaInfo, options: Options) -> str | None:
        return None if options.has_filter else "sin filtro"

    def output_suffix(self, info: MediaInfo) -> str:
        return ".mp4" if info.kind == "video" else ".png"

    def weight(self, info: MediaInfo, options: Options) -> float:
        """Estimated seconds: grows with duration, resolution and the expensive controls."""
        grade = options.filter_grade
        extra = _extra_cost(grade) if grade is not None else 0.0
        if info.kind == "image":
            return IMAGE_COST + extra * 0.1
        pixels = info.width * info.height
        return (info.duration or 0.0) * pixels / REFERENCE_PIXELS * (BASE_COST + extra)

    def run(self, src: Path, dst: Path, info: MediaInfo, ctx: StageContext) -> None:
        grade = ctx.options.filter_grade
        assert grade is not None
        try:
            if info.kind == "image":
                _apply_photo(src, dst, info, grade, ctx)
            else:
                _apply_video(src, dst, info, grade, ctx)
        except BaseException:
            dst.unlink(missing_ok=True)
            raise


def measures(grade: Grade, options: Options) -> bool:
    """Whether the original is measured: automatic color, or the clipping check."""
    return needs_measure(grade) or options.protect


def measure_original(src: Path, info: MediaInfo, grade: Grade,
                     ctx: StageContext) -> Measured | None:
    """Measure the automatic corrections once (None when the grade needs none)."""
    if not needs_measure(grade):
        return None
    return measure(src, info, ctx)


def _prepared(src: Path, info: MediaInfo, grade: Grade,
              ctx: StageContext) -> tuple[Grade, Measured | None]:
    """Grade to render and measured values; the runner already measured the ORIGINAL file and
    protected the grade (`ctx.share`)."""
    if ctx.share is not None:
        return ctx.share.grade, ctx.share.measured
    if not measures(grade, ctx.options):
        return grade, None
    ctx.report(Progress(STEP_MEASURE, 0.0))
    measured = measure(src, info, ctx)
    result = protect(grade, measured, enabled=ctx.options.protect, run=ctx.run, debug=ctx.debug)
    ctx.report(Progress(STEP_MEASURE, MEASURE_SHARE))
    return result.grade, measured


def _command(src: Path, graph: Graph, inputs_after: list[str | Path],
             tail: list[str | Path], options: Options | None = None) -> list[str | Path]:
    """ffmpeg command; with `options` (a video encode) it adds the hardware encoder pieces."""
    hardware, inputs = ffmpeg_args(graph)
    chain = graph.chain
    device: list[str] = []
    if options is not None:
        opts = encode.effective(options, hardware)
        device = encode.device_args(opts)
        chain = encode.video_filter(chain, opts)
        tail = [*encode.video_args(opts), *tail]
    vf = ["-vf", chain] if chain else []
    return [tools.find("ffmpeg"), "-hide_banner", "-nostdin", "-y", *hardware, *device,
            "-i", src.resolve(), *inputs, *inputs_after, *vf, *tail]


def _apply_video(src: Path, dst: Path, info: MediaInfo, grade: Grade,
                 ctx: StageContext) -> None:
    grade, measured = _prepared(src, info, grade, ctx)
    start = MEASURE_SHARE if measured is not None else 0.0
    ctx.workdir.mkdir(parents=True, exist_ok=True)
    baked = lut.prepare(grade, measured, "all", ctx.workdir, ctx.run,
                        protect=ctx.options.protect)
    graph = build_graph(grade, measured, vulkan=vulkan.available(), baked=baked,
                        protect=ctx.options.protect)
    tail: list[str | Path] = [*encode.audio_args(info),
                              "-progress", "pipe:1", "-nostats", dst.resolve()]
    ctx.report(Progress(STEP_APPLY, start, unit=SECONDS, done=0.0, total=info.duration or 0.0))
    ctx.run_encode(lambda options: _command(src, graph, encode.mux_args(src.resolve()), tail,
                                            options),
                   on_line=_seconds_progress(ctx, info, start), cwd=ctx.workdir)


def _apply_photo(src: Path, dst: Path, info: MediaInfo, grade: Grade,
                 ctx: StageContext) -> None:
    grade, measured = _prepared(src, info, grade, ctx)
    graph = build_graph(for_still(grade), measured, vulkan=vulkan.available(),
                        protect=ctx.options.protect)
    ctx.workdir.mkdir(parents=True, exist_ok=True)
    ctx.report(Progress(STEP_APPLY, MEASURE_SHARE if measured is not None else 0.0))
    cmd = _command(src, graph, [], ["-frames:v", "1", "-pix_fmt", "rgb24", dst.resolve()])
    ctx.run(cmd, cwd=ctx.workdir)
    ctx.report(Progress(STEP_APPLY, 1.0))


def _seconds_progress(ctx: StageContext, info: MediaInfo, start: float) -> Callable[[str], None]:
    """ffmpeg `-progress` callback emitting events in video seconds."""
    duration = info.duration or 0.0
    share = 1.0 - start

    def report(fraction: float) -> None:
        ctx.report(Progress(STEP_APPLY, start + fraction * share, unit=SECONDS,
                            done=fraction * duration, total=duration))

    return tools.ffmpeg_progress(duration, report)
