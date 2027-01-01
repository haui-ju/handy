"""AI upscale stage: Real-ESRGAN (ncnn-vulkan) for videos and images."""
from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from enhance_shared import tools
from enhance_shared.probe import MediaInfo
from enhancer import calibration, frames
from enhancer.options import Options
from enhancer.stages.base import Progress, StageContext

BINARY = "realesrgan-ncnn-vulkan"
MODELS_TOOL = "realesrgan"
STAGE_KEY = "upscale"        # key of the learned speeds in the calibration file
STEP_SCALE = "escalar con IA"
STEP_ORIENT = "orientar imagen"
GPU_ID = "0"
THREADS = "1:2:2"           # load:proc:save threads; lower if the iGPU runs out of memory
TILE = "0"                  # 0 = auto; try 256 or 128 if Vulkan fails with memory errors
MAX_SIDE = 3840
SKIP_ABOVE = 1920
POLL_SECONDS = 1.0
STREAM_MODELS = ("rapido", "calidad")  # OpenVINO streaming engine, videos only
PHOTO_MODEL = "quality"      # photos of the streaming models: the best network, speed is no issue
PHOTO_MIX = 85               # weight of that network against the lanczos source (--ia-mezcla)
PHOTO_SHARPEN = "cas=0.35"
SHARPEN_BY_MODEL = {"rapido": "cas=0.35", "calidad": "cas=0.25"}
REDUCTION_SURCHARGE = 1.3   # quality x2/x3 renders x4 and then downsizes


@dataclass(frozen=True)
class ModelSpec:
    name: str
    native_scales: tuple[int, ...]
    cost: float             # seconds per input megapixel-frame at ref_scale (calibrated)
    ref_scale: int          # native factor at which `cost` was measured


MODELS: dict[str, ModelSpec] = {
    "rapido": ModelSpec("rapido", (2,), 0.10, 2),
    "calidad": ModelSpec("calidad", (2,), 0.65, 2),
    "fast": ModelSpec("realesr-animevideov3", (2, 3, 4), 2.7, 2),
    "quality": ModelSpec("realesrgan-x4plus", (4,), 22.5, 4),
}


def engine_for(info: MediaInfo, options: Options) -> tuple[str, str | None]:
    """(model that will really run, Spanish note when it is not the requested one).

    `rapido` and `calidad` stream through OpenVINO: they need the library, the weights and the
    GPU, only scale x2 and only handle videos. Their photos use the best network (`quality`,
    ncnn); other videos they cannot handle use `fast` (ncnn).
    """
    model = options.model
    if model not in STREAM_MODELS:
        return model, None
    if info.kind != "video":
        return PHOTO_MODEL, None
    if options.scale != 2:
        return "fast", f"--model {model} solo escala x2: se usa fast (ncnn)"
    side = max(output_size(info, 2))
    if side > MAX_SIDE:
        return "fast", f"el resultado pasaría de {MAX_SIDE} px: se usa fast (ncnn)"
    if options.mix == 0:
        return model, None                     # no AI at all: nothing to load
    from enhancer import ai_openvino
    reason = ai_openvino.unavailable(model)
    if reason:
        label = "rápido" if model == "rapido" else "de calidad"
        return "fast", f"Motor {label} no disponible ({reason}). Se usa fast (ncnn)"
    return model, None


def displayed(info: MediaInfo) -> MediaInfo:
    """Dimensions as displayed: sides swapped for 90/270 rotation."""
    if info.rotation in (90, 270):
        return replace(info, width=info.height, height=info.width)
    return info


def long_side(info: MediaInfo) -> int:
    return max(info.width, info.height)


def effective_scale(info: MediaInfo, scale: int) -> int | None:
    """Largest factor <= scale keeping the long side within MAX_SIDE; None if not upscalable."""
    side = long_side(info)
    if side > SKIP_ABOVE:
        return None
    for factor in range(scale, 1, -1):
        if side * factor <= MAX_SIDE:
            return factor
    return None


def native_scale(spec: ModelSpec, scale: int) -> int:
    """Factor passed to the binary: the requested one if native, else the largest native."""
    return scale if scale in spec.native_scales else max(spec.native_scales)


def output_size(info: MediaInfo, scale: int) -> tuple[int, int]:
    """Final (width, height) as displayed, rounded down to even."""
    shown = displayed(info)
    return (shown.width * scale) // 2 * 2, (shown.height * scale) // 2 * 2


def gpu_config(spec: ModelSpec) -> calibration.GpuConfig:
    """Threads and tile: the benchmark's choice when there is one, the defaults otherwise."""
    return calibration.tool_config("realesrgan", spec.name, calibration.GpuConfig(THREADS, TILE))


def realesrgan_cmd(src: Path, dst: Path, spec: ModelSpec, scale: int) -> list[str | Path]:
    config = gpu_config(spec)
    return [tools.find(BINARY), "-i", src, "-o", dst, "-n", spec.name, "-s", str(scale),
            "-f", "png", "-g", GPU_ID, "-j", config.threads, "-t", config.tile,
            "-m", tools.models_dir(MODELS_TOOL)]


def downscale_filter(info: MediaInfo, spec: ModelSpec, scale: int) -> str | None:
    """Lanczos reduction needed when the model's native factor exceeds the requested one."""
    if native_scale(spec, scale) == scale:
        return None
    width, height = output_size(info, scale)
    return f"scale={width}:{height}:flags=lanczos"


def progress_fraction(counted: int, total: int) -> float:
    return min(1.0, counted / total) if total else 0.0


def _watch(out_dir: Path, report: Callable[[int], None], stop: threading.Event) -> None:
    """Report the number of output PNGs every second (never going backwards)."""
    last = 0
    while not stop.wait(POLL_SECONDS):
        last = max(last, frames.count_frames(out_dir))
        report(last)


def _run_binary(cmd: list[str | Path], ctx: StageContext) -> None:
    """Run Real-ESRGAN; a tool failure becomes a one-line Spanish message first."""
    try:
        ctx.run(cmd)
    except tools.ToolFailed as exc:
        raise tools.ToolFailed(
            "Real-ESRGAN falló; ejecuta `python3 enhance.py doctor` (GPU Vulkan o memoria; "
            f"puedes bajar TILE en stages/upscale.py).\n{exc}"
        ) from exc


def _ai_megapixels(info: MediaInfo, options: Options, model: str) -> float:
    """Pixels that cost time: `rapido` runs the network on `ia_input` % of each side."""
    megapixels = info.width * info.height / 1e6
    if model == "rapido":
        megapixels *= (options.input_percent / 50) ** 2
    elif model == "calidad":
        megapixels *= (options.input_percent / 100) ** 2
    return megapixels


class UpscaleStage:
    name = "upscale"

    def skip_reason(self, info: MediaInfo, options: Options) -> str | None:
        if long_side(info) > SKIP_ABOVE:
            return "ya es de alta resolución"
        return None

    def output_suffix(self, info: MediaInfo) -> str:
        return ".mp4" if info.kind == "video" else ".png"

    def weight(self, info: MediaInfo, options: Options) -> float:
        interpolating = self._stream_fps(info, options)
        if interpolating:       # the AI also processes the new frames
            frame_count = round((info.duration or 0.0) * interpolating) or 1
            return (self._ai_weight(replace(info, frame_count=frame_count), options)
                    + self.interpolation_weight(info, options))
        return self._ai_weight(info, options)

    @staticmethod
    def _stream_fps(info: MediaInfo, options: Options) -> int | None:
        """`--fps` rate the streaming engine will interpolate to (None: it will not)."""
        if options.fps is None or info.kind != "video":
            return None
        from enhancer import interpolation
        if engine_for(info, options)[0] not in STREAM_MODELS:
            return None
        return interpolation.target_fps(info, options)

    def interpolation_weight(self, info: MediaInfo, options: Options) -> float:
        """Seconds `--fps` spends interpolating at source size (0 when it does not)."""
        target = self._stream_fps(info, options)
        if not target:
            return 0.0
        from enhancer import interpolation
        megapixels = info.width * info.height / 1e6
        cost = self._interpolation_cost(megapixels)
        return ((info.duration or 0.0) * target * megapixels
                * (cost or interpolation.COST_PER_MEGAPIXEL_FRAME))

    @staticmethod
    def _interpolation_cost(megapixels: float) -> float | None:
        from enhancer import interpolation
        return calibration.cost(interpolation.CALIBRATION_STAGE, interpolation.RIFE, 1,
                                megapixels)

    def _ai_weight(self, info: MediaInfo, options: Options) -> float:
        spec = MODELS[engine_for(info, options)[0]]
        scale = effective_scale(info, options.scale) or options.scale
        megapixels = _ai_megapixels(info, options, spec.name)
        measured = self._measured(info, options)
        if measured is not None:
            return (info.frame_count or 1) * megapixels * measured
        surcharge = REDUCTION_SURCHARGE if native_scale(spec, scale) != scale else 1.0
        pixels = (native_scale(spec, scale) / spec.ref_scale) ** 2
        return (info.frame_count or 1) * megapixels * spec.cost * pixels * surcharge

    def is_calibrated(self, info: MediaInfo, options: Options) -> bool:
        if (self._stream_fps(info, options)
                and self._interpolation_cost(info.width * info.height / 1e6) is None):
            return False
        return self._measured(info, options) is not None

    @staticmethod
    def _measured(info: MediaInfo, options: Options) -> float | None:
        if info.kind != "video":
            return None
        spec = MODELS[engine_for(info, options)[0]]
        scale = effective_scale(info, options.scale) or options.scale
        return calibration.cost(STAGE_KEY, spec.name, scale,
                                _ai_megapixels(info, options, spec.name))

    def run(self, src: Path, dst: Path, info: MediaInfo, ctx: StageContext) -> None:
        scale = effective_scale(info, ctx.options.scale)
        if scale is None:
            raise ValueError("Ya es de alta resolución; no se puede escalar con IA.")
        if scale != ctx.options.scale:
            ctx.report(Progress(STEP_SCALE, None,
                                note=f"factor reducido a x{scale} (límite {MAX_SIDE} px)"))
        model, note = engine_for(info, ctx.options)
        if note:
            ctx.report(Progress(STEP_SCALE, None, note=note))
        spec = MODELS[model]
        if model in STREAM_MODELS:
            self._run_stream(src, dst, info, ctx, model)
        elif info.kind == "image":
            self._run_image(src, dst, info, ctx, spec, scale)
        else:
            self._run_video(src, dst, info, ctx, spec, scale)

    def _run_stream(self, src: Path, dst: Path, info: MediaInfo, ctx: StageContext,
                    model: str) -> None:
        """Streaming engine: decode, AI and encode in segments without PNG frames."""
        from enhancer import flicker, interpolation, stream
        shown = displayed(info)
        geo = stream.geometry(shown.width, shown.height, output_size(info, 2),
                              ctx.options.mix, ai_percent=ctx.options.input_percent,
                              sharpen=SHARPEN_BY_MODEL[model],
                              recipe=stream.RECIPES[model])
        target = interpolation.target_fps(info, ctx.options)
        if target:
            interpolation.check_installed()
            if target != ctx.options.fps:
                ctx.report(Progress(STEP_SCALE, None, note=f"--fps limitado a {target}"))
        stabilizer = frames.prepare_stabilizer(src, info, ctx)
        if ctx.prefetch is not None:
            ctx.prefetch.wait_model(ctx)
        engine = (stream.IdentityEngine(*geo.ai_in[::-1]) if geo.mix == 0
                  else stream.open_engine(src, info, ctx, geo, model))
        started = time.monotonic()
        produced = stream.process(src, dst, info, ctx, engine, geo, stabilizer=stabilizer,
                                  target=target)
        if not target:      # the wall time includes RIFE: it would spoil the AI's speed
            calibration.record(STAGE_KEY, MODELS[model].name, 2,
                               _ai_megapixels(info, ctx.options, model), produced,
                               time.monotonic() - started)
        if ctx.debug.enabled:   # after the timing: measuring must not slow the estimates
            flicker.record(src, dst, (shown.width, shown.height), ctx,
                           aligned=not target and stabilizer is None)

    def _run_video(self, src: Path, dst: Path, info: MediaInfo, ctx: StageContext,
                   spec: ModelSpec, scale: int) -> None:
        done: list[int] = []
        transform = _make_transform(ctx, spec, scale, len(frames.plan_chunks(info)), done)
        stabilizer = frames.prepare_stabilizer(src, info, ctx)
        started = time.monotonic()
        frames.process_by_chunks(src, dst, info, ctx, transform, info.fps or 1.0,
                                 video_filter=downscale_filter(info, spec, scale),
                                 stabilizer=stabilizer)
        calibration.record(STAGE_KEY, spec.name, scale, info.width * info.height / 1e6,
                           sum(done), time.monotonic() - started)

    def _run_image(self, src: Path, dst: Path, info: MediaInfo, ctx: StageContext,
                   spec: ModelSpec, scale: int) -> None:
        ctx.workdir.mkdir(parents=True, exist_ok=True)
        upright, raw = ctx.workdir / "upright.png", ctx.workdir / "scaled.png"
        ffmpeg = tools.find("ffmpeg")
        ctx.report(Progress(STEP_ORIENT, None))
        ctx.run([ffmpeg, "-v", "error", "-nostdin", "-y", "-i", src, "-frames:v", "1", upright])
        ctx.report(Progress(STEP_SCALE, None))
        _run_binary(realesrgan_cmd(upright, raw, spec, native_scale(spec, scale)), ctx)
        if ctx.options.model in STREAM_MODELS:
            ctx.run(photo_blend_command(upright, raw, dst, info, ctx.options, scale))
            return
        reduction = downscale_filter(info, spec, scale)
        if reduction is None:
            raw.replace(dst)
            return
        ctx.run([ffmpeg, "-v", "error", "-nostdin", "-y", "-i", raw, "-vf", reduction,
                 "-frames:v", "1", dst])


def photo_blend_command(source: Path, scaled: Path, dst: Path, info: MediaInfo,
                        options: Options, scale: int) -> list[str | Path]:
    """Photos of `rapido`/`calidad`: the AI result at the final size, blended with a lanczos
    resize of the source (keeps some real texture) and mildly sharpened."""
    width, height = output_size(info, scale)
    mix = PHOTO_MIX if options.ia_mix is None else options.ia_mix
    resize = f"scale={width}:{height}:flags=lanczos,format=gbrp"
    graph = (f"[0:v]{resize}[s];[1:v]{resize}[a];"
             f"[s][a]blend=all_mode=normal:all_opacity={1 - mix / 100:.4f}")
    if mix:
        graph += f",{PHOTO_SHARPEN}"
    return [tools.find("ffmpeg"), "-v", "error", "-nostdin", "-y", "-i", source, "-i", scaled,
            "-filter_complex", graph, "-frames:v", "1", dst]


def _make_transform(ctx: StageContext, spec: ModelSpec, scale: int, total_chunks: int,
                    done: list[int] | None = None) -> frames.Transform:
    def transform(in_dir: Path, out_dir: Path, chunk: frames.Chunk) -> None:
        total = frames.count_frames(in_dir)

        where = frames.Where(chunk, total_chunks)

        def report(counted: int) -> None:
            fraction = progress_fraction(counted, total)
            ctx.report(where.event(STEP_SCALE, (chunk.index + 0.9 * fraction) / total_chunks,
                                   min(counted, total), total))

        report(0)
        stop = threading.Event()
        watcher = threading.Thread(target=_watch, args=(out_dir, report, stop), daemon=True)
        watcher.start()
        try:
            _run_binary(realesrgan_cmd(in_dir, out_dir, spec, native_scale(spec, scale)), ctx)
        finally:
            stop.set()
            watcher.join()
        report(total)
        if done is not None:
            done.append(total)

    return transform
