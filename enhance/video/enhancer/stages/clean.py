"""Clean stage: deinterlace, denoise, sharpen and (optionally) stabilize with ffmpeg filters."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from enhance_shared import tools, vulkan
from enhance_shared.grading import build_share, ffmpeg_args, lut, share_scope
from enhance_shared.probe import MediaInfo
from enhancer import encode, stabilize
from enhancer.options import Options
from enhancer.stages.base import Progress, StageContext, report_stabilization

DEINTERLACE = "bwdif=mode=send_frame"
SHARPEN_AFTER_STABILIZE = "unsharp=5:5:0.5:5:5:0.0"
TRF_NAME = stabilize.TRF_NAME
StabilizeUnavailable = stabilize.StabilizeUnavailable

ANALYZE_SHARE = 0.4          # fraction of the progress bar used by the analysis pass
LABEL_ANALYZE = "analizando movimiento"
LABEL_CLEAN = "limpiando"
SECONDS = "s"

REFERENCE_PIXELS = 1920 * 1080
STABILIZE_COST_FACTOR = 1.5


@dataclass(frozen=True)
class Preset:
    """Filters and cost of one cleaning intensity (cost: CPU seconds per video second at 1080p)."""

    denoise: str
    sharpen: str
    cost: float


PRESETS: dict[str, Preset] = {
    "light": Preset("hqdn3d=1.5:1.5:6:6", "cas=0.3", cost=2.0),
    "medium": Preset("nlmeans=s=2.0:p=7:r=9", "cas=0.5", cost=9.5),
    "strong": Preset("nlmeans=s=3.5:p=7:r=15", "cas=0.7", cost=26.0),
}


def build_filters(info: MediaInfo, options: Options, *, trf: str | None = None,
                  strength: str | None = None) -> str:
    """Filter chain of the cleaning pass: [bwdif] [vidstabtransform] denoise sharpen [unsharp].

    `trf` is the motion analysis file; given together with options.stabilize it enables the
    stabilization transform. `strength` overrides options.stabilize (zoom cap).
    """
    preset = PRESETS[options.preset]
    stabilizing = bool(options.stabilize) and trf is not None
    parts = [
        DEINTERLACE if info.interlaced else None,
        (stabilize.transform_filter(trf, stabilize.resolve(strength or options.stabilize))
         if stabilizing and trf is not None else None),
        preset.denoise,
        preset.sharpen,
        SHARPEN_AFTER_STABILIZE if stabilizing else None,
    ]
    return ",".join(p for p in parts if p)


class CleanStage:
    """Single-pass ffmpeg clean-up (optionally with a vidstab analysis pass). Stateless."""

    name = "clean"

    def skip_reason(self, info: MediaInfo, options: Options) -> str | None:
        if info.kind != "video":
            return "las fotos solo se mejoran con --mode ai"
        return None

    def output_suffix(self, info: MediaInfo) -> str:
        return ".mp4"

    def weight(self, info: MediaInfo, options: Options) -> float:
        """Estimated CPU seconds: grows with duration, resolution, preset and stabilization."""
        pixels = info.width * info.height
        cost = (info.duration or 0.0) * pixels / REFERENCE_PIXELS * PRESETS[options.preset].cost
        return cost * (STABILIZE_COST_FACTOR if options.stabilize else 1.0)

    def run(self, src: Path, dst: Path, info: MediaInfo, ctx: StageContext) -> None:
        trf = strength = None
        try:
            if ctx.options.stabilize and not ctx.skip_stabilize:
                trf, strength = _analyze(src, info, ctx)
            _clean_pass(src, dst, info, ctx, trf, strength)
        except BaseException:
            dst.unlink(missing_ok=True)
            raise


def _analyze(src: Path, info: MediaInfo, ctx: StageContext) -> tuple[str, str]:
    """Pass 1: motion analysis into workdir (skipped if cached); returns the .trf name and
    the strength the zoom cap allows."""
    strength = stabilize.resolve(ctx.options.stabilize)
    stabilize.require(ctx.run)
    if ctx.prefetch is not None:
        ctx.prefetch.deliver(src, ctx, fps=None, step=LABEL_ANALYZE)
    if not stabilize.is_analyzed(ctx.workdir, strength):
        ctx.report(Progress(LABEL_ANALYZE, 0.0, unit=SECONDS, done=0.0,
                            total=info.duration or 0.0))
    on_line = _seconds_progress(ctx, info, LABEL_ANALYZE, 0.0, ANALYZE_SHARE)
    chosen = stabilize.select(src, ctx.workdir, ctx.options.stabilize,
                              ctx.options.stabilize_zoom_max, ctx.run, on_line=on_line)
    report_stabilization(ctx, chosen)
    return chosen.trf.name, chosen.used


def _clean_pass(src: Path, dst: Path, info: MediaInfo, ctx: StageContext,
                trf: str | None, strength: str | None) -> None:
    """Single-pass denoise/sharpen encode; with `trf` it also applies the stabilization."""
    start = ANALYZE_SHARE if trf else 0.0
    ctx.workdir.mkdir(parents=True, exist_ok=True)
    chain, hardware = _full_chain(info, ctx, trf, strength)

    def build(options: Options) -> list[str | Path]:
        opts = encode.effective(options, hardware)
        return [tools.find("ffmpeg"), "-hide_banner", "-nostdin", "-y", *hardware,
                *encode.device_args(opts), "-i", src.resolve(), *encode.mux_args(src.resolve()),
                "-vf", encode.video_filter(chain, opts),
                *encode.video_args(opts), *encode.audio_args(info),
                "-progress", "pipe:1", "-nostats", dst.resolve()]

    on_line = _seconds_progress(ctx, info, LABEL_CLEAN, start, 1.0 - start)
    ctx.report(Progress(LABEL_CLEAN, start, unit=SECONDS, done=0.0, total=info.duration or 0.0))
    ctx.run_encode(build, on_line=on_line, cwd=ctx.workdir)


def _full_chain(info: MediaInfo, ctx: StageContext, trf: str | None,
                strength: str | None) -> tuple[str, list[str]]:
    """The cleaning filters followed by the part of the user's filter this stage absorbs
    (all of it when nothing comes after clean), and the hardware args that part needs."""
    chain = build_filters(info, ctx.options, trf=trf, strength=strength)
    if ctx.share is None:
        return chain, []
    share = ctx.share
    baked = lut.prepare(share.grade, share.measured, share_scope(share), ctx.workdir, ctx.run,
                        protect=share.protect)
    graph = build_share(share, vulkan=vulkan.available(), baked=baked)
    joined = ",".join(part for part in (chain, graph.chain) if part)
    return joined, ffmpeg_args(graph)[0]


def _seconds_progress(ctx: StageContext, info: MediaInfo, step: str, start: float,
                      share: float) -> Callable[[str], None]:
    """ffmpeg `-progress` callback emitting events in video seconds (`unit="s"`)."""
    duration = info.duration or 0.0

    def report(fraction: float) -> None:
        ctx.report(Progress(step, start + fraction * share, unit=SECONDS,
                            done=fraction * duration, total=duration))

    return tools.ffmpeg_progress(duration, report)
