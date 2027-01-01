"""Streaming engine of `rapido` and `calidad`: decode -> AI -> encode without frames on disk.

Per segment (3 to 15 s, see `segment_length`) two ffmpeg processes and Python in the middle:

    P1 (CPU): decode, stabilize, filter  --rgb24, half size-->  [Python: AI engine]  --+
        |                                                                              v
        +--yuv420p10le, full size--> [Python: bounded queue] -------------------->  PF (GPU):
                                                         lanczos(source) blended with the AI
                                                         output, then hevc_vaapi -> part_N.mp4

With `--fps` each segment is first decoded and interpolated to PNG frames at source resolution
(`interpolation.py`), which P1 then reads at the target rate: the AI sees interpolated frames.
RIFE and the AI pipe take turns on the GPU; the next segment decodes meanwhile.

Finished parts are joined with `-c copy` and the original audio (`frames.concat`), so Ctrl+C
keeps every completed segment and memory stays bounded.

Robustness (a prototype once hung for two hours): one thread per pipe, bounded queues whose
`put`/`get` look at the abort event, stderr always drained, a watchdog that aborts on
cancellation, on a child exiting badly and on lack of progress, and every child in its own
process group so nothing survives an abort.
"""
from __future__ import annotations

import dataclasses
import fcntl
import json
import math
import os
import queue
import shutil
import threading
import time
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from enhance_shared import tools
from enhance_shared.grading import Graph, Share, build_share, ffmpeg_args, lut, mapping, share_scope
from enhance_shared.hang import DeviceHang
from enhance_shared.probe import MediaInfo
from enhancer import calibration, encode, frames, interpolation, stabilize
from enhancer.stages.base import FALLBACK_NOTE, Progress, StageContext

SEGMENT_SECONDS = 15.0            # longest segment
SEGMENT_MIN_SECONDS = 3.0
SEGMENT_TARGET_COUNT = 4          # short videos still keep `SEGMENT_WORKERS` busy
PLAN_FILE = "plan.json"           # frame spans the finished parts belong to
STALL_SECONDS = 120.0             # no frame written to the encoder for this long -> abort
STALL_ENV = "ENHANCE_STALL_SECONDS"
STALL_FLOOR = 90.0                # adaptive limit floor: above the engine's inference timeout
STALL_FACTOR = 50.0               # times the slowest recent frame interval
STALL_WARMUP = 10                 # frames measured before the limit adapts
STALL_WINDOW = 30                 # recent intervals kept
RETRY_NOTE = "tramo {index}: falló, se reintenta una vez ({reason})"
SEGMENT_WORKERS = 2               # segments in flight: CPU decode of one overlaps the AI of another
WORKERS_ENV = "ENHANCE_SEGMENT_WORKERS"
SCALER_ENV = "ENHANCE_SCALER"          # experiments: ffmpeg scale flags of the final resize
SHARPEN_ENV = "ENHANCE_SHARPEN"        # experiments: filter after the blend ("none" = off)
SHARPEN = "cas=0.35"                   # mild contrast-adaptive sharpen: no halos, ~free
POLL = 0.2
AI_QUEUE = 8
SOURCE_QUEUE_BYTES = 256 * 1024 * 1024
SOURCE_QUEUE_MIN, SOURCE_QUEUE_MAX = 24, 96
PIPE_BYTES = 4 * 1024 * 1024
BLEND_FORMAT = "gbrp"
# Temporal polish. `atadenoise` averages a pixel with its neighbours in time only while each
# differs less than A (and their summed differences less than B), as fractions of full range:
# moving pixels stay as they are, so nothing leaves a trail larger than those thresholds.
DENOISE_ENV = "ENHANCE_DENOISE"        # experiments: filter before the AI ("none" = off)
DENOISE_FRAMES = 5
DENOISE_LUMA = (0.012, 0.03)           # A, B: about 3 and 8 levels of 255; texture survives
DENOISE_CHROMA = (0.02, 0.05)
DENOISE_STRONG = 25                    # filter noise reduction (0..100) that makes ours useless
AI_STABLE_ENV = "ENHANCE_AI_STABLE"    # experiments: filter on the AI output ("none" = off)
AI_STABLE_FRAMES = 5
AI_STABLE_THRESHOLDS = (0.025, 0.08)   # A, B: about 6 and 20 levels of 255
# Detail transfer: the source's fine texture added back on top of the blend (drops, mist, skin,
# cloth): `source - gaussian(source)` at source size, soft-limited so edges get no halos.
DETAIL_ENV = "ENHANCE_DETAIL"          # experiments: amount 0..1 (0 = off)
DETAIL_SIGMA = 1.0                     # source pixels
DETAIL_LIMIT = 9                       # levels of 255
SEEK_MARGIN = 0.25
STEP_STREAM = "escalar con IA"
STEP_LOAD = "cargando modelo IA"
PARTS_DIR = "stream"
STDERR_KEEP = 40                  # lines of ffmpeg stderr kept for the error message
JOIN_SECONDS = 10.0
ABORT = object()


@dataclass(frozen=True)
class Recipe:
    """How much a streaming model polishes around the network."""

    pre_denoise: bool = True                                    # temporal denoise before the AI
    ai_thresholds: tuple[float, float] = AI_STABLE_THRESHOLDS   # stabilizer of the AI output
    detail: float = 0.0                                         # source texture added back
    # resampling of the stabilizer. Bilinear looks the same as bicubic when the AI sees a reduced
    # input and costs about a third; at full input it softens what the AI sees (lab measurements)
    stabilize_interpol: str = "bilinear"


# `calidad` is for real footage: denoising and a strong stabilizer turned water, mist and skin
# into smooth plastic.
RECIPES = {"rapido": Recipe(), "calidad": Recipe(False, (0.012, 0.035), 0.8, "bicubic")}


class StreamError(Exception):
    """The pipeline failed (Spanish message, includes the ffmpeg stderr tail)."""

    def __init__(self, message: str, *, encoder_failed: bool = False) -> None:
        super().__init__(message)
        self.encoder_failed = encoder_failed


class GpuHang(StreamError, DeviceHang):
    """The GPU stopped answering: nothing else can run on it from this process."""


class Engine(Protocol):
    """AI side of the pipe: uint8 frames [H, W, 3] in, uint8 frames [H', W', 3] out, in order."""

    shape: tuple[int, int]          # (height, width) of the input frames
    out_shape: tuple[int, int]      # (height, width) of the output frames

    def infer_stream(self, frames: Iterable[np.ndarray]) -> Iterator[np.ndarray]: ...

    # Optional: `generation` (int) and `recover(generation)` rebuild the device state after a
    # failed segment, only if nobody else did since `generation` (segments share the engine).


class IdentityEngine:
    """No AI (`--ia-mezcla 0`): frames pass through unchanged."""

    def __init__(self, height: int, width: int) -> None:
        self.shape = self.out_shape = (height, width)

    def infer_stream(self, frames: Iterable[np.ndarray]) -> Iterator[np.ndarray]:
        yield from frames


# --- Geometry and commands ----------------------------------------------------------------
@dataclass(frozen=True)
class Geometry:
    """Sizes (width, height) of every stage of the pipe for one video."""

    source: tuple[int, int]
    ai_in: tuple[int, int]
    ai_out: tuple[int, int]
    out: tuple[int, int]
    mix: int                        # AI weight, 0..100
    sharpen: str = "cas=0.35"       # filter after the blend
    recipe: Recipe = Recipe()

    @property
    def source_bytes(self) -> int:
        return self.source[0] * self.source[1] * 3        # yuv420p10le

    @property
    def ai_in_bytes(self) -> int:
        return self.ai_in[0] * self.ai_in[1] * 3          # rgb24

    @property
    def blends(self) -> bool:
        return 0 < self.mix < 100


def even(value: float, minimum: int = 16) -> int:
    return max(minimum, int(round(value / 2)) * 2)


def ai_input_size(width: int, height: int, percent: int = 50) -> tuple[int, int]:
    """`percent` % of the source (even) is what the network sees; it enlarges x4."""
    return even(width * percent / 100), even(height * percent / 100)


def geometry(width: int, height: int, out: tuple[int, int], mix: int,
             ai_scale: int = 4, ai_percent: int = 50,
             sharpen: str = SHARPEN, recipe: Recipe = Recipe()) -> Geometry:
    """Pipe sizes for a (displayed) source of width x height and a final size `out`."""
    if mix == 0:                    # no AI: the "AI" stream is the source itself
        return Geometry((width, height), (width, height), (width, height), out, mix)
    aw, ah = ai_input_size(width, height, ai_percent)
    return Geometry((width, height), (aw, ah), (aw * ai_scale, ah * ai_scale), out, mix,
                    sharpen, recipe)


def pipeline_chain(steps: list[str]) -> str:
    return ",".join(s for s in steps if s)


def _atadenoise(frames_used: int, first: tuple[float, float],
                rest: tuple[float, float]) -> str:
    planes = ":".join(f"{i}a={a}:{i}b={b}" for i, (a, b) in enumerate((first, rest, rest)))
    return f"atadenoise={planes}:s={frames_used}"


def pre_denoise(share: Share | None, mix: int, recipe: Recipe = Recipe()) -> str:
    """Light temporal denoise run before the AI; "" without AI, when the recipe has none or when
    the filter's own noise reduction is already strong (`alta`, or `DENOISE_STRONG` points)."""
    if mix == 0:
        return ""
    if share is not None and share.pre:
        detail = share.grade.detalle
        strength = mapping.noise_strength(detail)
        strong = strength >= DENOISE_STRONG or detail.reduccion_ruido.calidad == "alta"
        if strength and strong:
            return ""
    chosen = os.environ.get(DENOISE_ENV)
    if chosen is not None:
        return "" if chosen == "none" else chosen
    if not recipe.pre_denoise:
        return ""
    return _atadenoise(DENOISE_FRAMES, DENOISE_LUMA, DENOISE_CHROMA)


def ai_stabilizer(recipe: Recipe = Recipe()) -> str:
    """Motion-adaptive temporal average of the AI output (planar RGB), "" when turned off."""
    chosen = os.environ.get(AI_STABLE_ENV)
    if chosen is not None:
        return "" if chosen == "none" else chosen
    return _atadenoise(AI_STABLE_FRAMES, recipe.ai_thresholds, recipe.ai_thresholds)


def detail_amount(geo: Geometry) -> float:
    """Weight of the transferred texture; only where the source is at hand (the blend)."""
    if not geo.blends:
        return 0.0
    chosen = os.environ.get(DETAIL_ENV)
    return float(chosen) if chosen is not None else geo.recipe.detail


def detail_branch(resize: str) -> str:
    """[d] (the source) -> [hp]: its soft-limited fine detail around mid gray, at output size."""
    soft = f"128+{DETAIL_LIMIT}*tanh((val-128)/{DETAIL_LIMIT})"
    return (f"[d]format={BLEND_FORMAT},split[d0][d1];[d1]gblur=sigma={DETAIL_SIGMA}[lp];"
            f"[d0][lp]blend=all_mode=grainextract,lutrgb=r='{soft}':g='{soft}':b='{soft}',"
            f"{resize}[hp]")


def p1_command(src: Path, geo: Geometry, *, seek: float, frames: int, steps: list[str],
               hardware: list[str], source_fd: int | None,
               framerate: str | None = None) -> list[str | Path]:
    """ffmpeg that decodes and prepares the segment and writes the raw streams.

    `steps` is the per-frame chain (fps, stabilization, filter). The AI stream goes to stdout;
    the full-size source goes to `source_fd` when the output blends it. With `framerate`,
    `src` is a numbered PNG pattern (already prepared and interpolated frames).
    """
    head = pipeline_chain([*steps, "format=yuv420p10le"])
    if geo.mix == 0:
        graph = f"[0:v]{head},format=rgb24[sai]"
        maps = ["-map", "[sai]"]
    else:
        ai = f"scale={geo.ai_in[0]}:{geo.ai_in[1]}:flags=area,format=rgb24[sai]"
        if geo.mix == 100:
            graph = f"[0:v]{head},{ai}"
            maps = ["-map", "[sai]"]
        else:
            graph = f"[0:v]{head}[sg];[sg]split[sa][sb];[sa]{ai};[sb]null[ss]"
            maps = ["-map", "[sai]"]
    start = (["-ss", f"{seek:.6f}"] if framerate is None
             else ["-framerate", framerate, "-start_number", "1"])
    cmd: list[str | Path] = [tools.find("ffmpeg"), "-v", "error", "-nostdin", "-y", *hardware,
                             *start, "-i", src.resolve(), "-an", "-sn",
                             "-filter_complex", graph, *maps, "-frames:v", str(frames),
                             "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
    if geo.blends:
        assert source_fd is not None
        cmd += ["-map", "[ss]", "-frames:v", str(frames), "-f", "rawvideo",
                "-pix_fmt", "yuv420p10le", f"pipe:{source_fd}"]
    return cmd


def pf_command(part: Path, geo: Geometry, rate: str, options: Any, *,
               source_fd: int | None) -> list[str | Path]:
    """ffmpeg that blends the AI output with the lanczos source and encodes the segment."""
    opts = encode.effective(options)
    ow, oh = geo.out
    lanczos = f"scale={ow}:{oh}:flags={os.environ.get(SCALER_ENV, 'lanczos')}"
    raw = ["-f", "rawvideo", "-r", rate]
    aw, ah = geo.ai_out
    stable = ai_stabilizer(geo.recipe) if geo.mix > 0 else ""
    # applied after the resize: the output size is the smallest the AI branch ever has
    polish = pipeline_chain([f"format={BLEND_FORMAT}", stable]) if stable else ""
    if geo.blends:
        assert source_fd is not None
        sw, sh = geo.source
        inputs = [*raw, "-pix_fmt", "yuv420p10le", "-s", f"{sw}x{sh}", "-i", f"pipe:{source_fd}",
                  *raw, "-pix_fmt", "rgb24", "-s", f"{aw}x{ah}", "-i", "pipe:0"]
        ai = f"{lanczos}," if (aw, ah) != (ow, oh) else ""
        # blend: all_opacity is the weight of the FIRST input, the source [fs]
        amount = detail_amount(geo)
        head = "[0:v]split[s][d];[s]" if amount else "[0:v]"
        body = (f"{head}{lanczos},format={BLEND_FORMAT}[fs];"
                f"[1:v]{ai}{polish or f'format={BLEND_FORMAT}'}[fa];"
                f"[fs][fa]blend=all_mode=normal:all_opacity={1 - geo.mix / 100:.4f}")
        if amount:      # grainmerge adds (hp - mid gray), weighted by the opacity
            body = (f"{detail_branch(lanczos)};{body}"
                    f"[mix];[mix][hp]blend=all_mode=grainmerge:all_opacity={amount:.3f}")
    else:
        inputs = [*raw, "-pix_fmt", "rgb24", "-s", f"{aw}x{ah}", "-i", "pipe:0"]
        resize = lanczos if (aw, ah) != (ow, oh) else ""
        body = f"[0:v]{pipeline_chain([resize, polish]) or 'null'}"
    sharpen = os.environ.get(SHARPEN_ENV, geo.sharpen)
    if sharpen != "none" and geo.mix > 0:
        body = f"{body},{sharpen}"
    graph = f"{encode.video_filter(body, opts)}[fv]"
    return [tools.find("ffmpeg"), "-v", "error", "-nostdin", "-y", *encode.device_args(opts),
            *inputs, "-filter_complex", graph, "-map", "[fv]", "-an",
            *encode.video_args(opts), "-r", rate, "-metadata:s:v", "rotate=0", part.resolve()]


# --- Segment run --------------------------------------------------------------------------
@dataclass
class SegmentStats:
    frames: int = 0
    seconds: float = 0.0
    ai_starved: float = 0.0         # AI thread waiting for decoded frames (decode is the limit)
    ai_blocked: float = 0.0         # AI thread waiting to hand frames to the encoder
    infer_seconds: float = 0.0
    latencies_ms: list[float] = field(default_factory=list)    # only when timed (--debug)
    notes: list[str] = field(default_factory=list)
    originals: int = 0             # source frames, when `--fps` interpolated them
    interpolate_seconds: float = 0.0
    gpu_wait: float = 0.0           # waiting for the other segment's AI to leave the GPU


def _tune_pipe(fd: int) -> None:
    try:
        fcntl.fcntl(fd, 1031, PIPE_BYTES)       # F_SETPIPE_SZ; a smaller pipe still works
    except OSError:
        pass


def _read_exact(handle: Any, view: memoryview) -> int:
    got = 0
    while got < len(view):
        count = handle.readinto(view[got:])
        if not count:
            break
        got += count
    return got


def _write_all(handle: Any, data: Any) -> None:
    view = memoryview(data).cast("B")
    while len(view):
        written = handle.write(view)
        if not written:
            raise BrokenPipeError
        view = view[written:]


def _put(q: queue.Queue, item: Any, abort: threading.Event) -> bool:
    while not abort.is_set():
        try:
            q.put(item, timeout=POLL)
            return True
        except queue.Full:
            continue
    return False


def _get(q: queue.Queue, abort: threading.Event) -> Any:
    while not abort.is_set():
        try:
            return q.get(timeout=POLL)
        except queue.Empty:
            continue
    return ABORT


def stall_seconds() -> float:
    try:
        return float(os.environ.get(STALL_ENV, STALL_SECONDS))
    except ValueError:
        return STALL_SECONDS


def stall_limit(cap: float, intervals: Iterable[float]) -> float:
    """Seconds without a written frame before the watchdog aborts.

    Until `STALL_WARMUP` intervals are measured it is `cap` (first frames wait for the model and
    the decoder). Afterwards it follows the measured pace: `STALL_FACTOR` times the slowest
    recent interval, never below `STALL_FLOOR` and never above `cap`.
    """
    seen = list(intervals)
    if len(seen) < STALL_WARMUP:
        return cap
    return min(cap, max(min(STALL_FLOOR, cap), STALL_FACTOR * max(seen)))


class _Segment:
    """One P1 + PF run with its threads; `run()` returns the stats or raises."""

    def __init__(self, p1: list[str | Path], pf: list[str | Path], geo: Geometry, engine: Engine,
                 source_fds: tuple[int, int, int, int] | None, cancel: threading.Event,
                 on_frames: Callable[[int], None], stall: float, cwd: Path | None,
                 timed: bool = False, gpu: threading.Lock | None = None) -> None:
        self.gpu = gpu                    # one segment's AI at a time
        self.waiting_gpu = False          # not a stall: the other segment is making progress
        self.in_engine = False            # the AI thread is waiting for the engine
        self.hung = False
        self.p1_cmd, self.pf_cmd, self.geo, self.engine = p1, pf, geo, engine
        self.fds = source_fds             # (src_r, src_w, fin_r, fin_w) or None
        self.open_fds = set(source_fds or ())     # fds this object must still close
        self.cancel, self.on_frames, self.stall, self.cwd = cancel, on_frames, stall, cwd
        self.timed = timed                # record per-frame latency
        self.abort = threading.Event()
        self.errors: list[str] = []
        self.stats = SegmentStats()
        self.written = 0
        self.threads: list[threading.Thread] = []
        self.err_tail: dict[str, deque[str]] = {"P1": deque(maxlen=STDERR_KEEP),
                                                "PF": deque(maxlen=STDERR_KEEP)}
        self.procs: dict[str, Any] = {}
        self.culprit: str | None = None

    # -- helpers ------------------------------------------------------------------------
    def _thread(self, target: Callable[[], None], name: str) -> None:
        def guarded() -> None:
            try:
                target()
            except DeviceHang as exc:
                self.hung = True
                self._fail(f"{name}: {exc}")
            except Exception as exc:  # noqa: BLE001 - reported through the watchdog
                self._fail(f"{name}: {exc}")
        thread = threading.Thread(target=guarded, name=name, daemon=True)
        self.threads.append(thread)
        thread.start()

    def _fail(self, message: str) -> None:
        self.errors.append(message)
        self.abort.set()

    def _drain_stderr(self, key: str) -> None:
        stream = self.procs[key].stderr
        for raw in iter(stream.readline, b""):
            self.err_tail[key].append(raw.decode(errors="replace").rstrip())

    # -- workers ------------------------------------------------------------------------
    def _ai_reader(self, handle: Any, ai_in: queue.Queue) -> None:
        shape = (self.geo.ai_in[1], self.geo.ai_in[0], 3)
        while not self.abort.is_set():
            frame = np.empty(shape, np.uint8)
            got = _read_exact(handle, memoryview(frame).cast("B"))
            if got < frame.nbytes:
                if got:
                    raise StreamError("P1 cortó un cuadro a medias")
                break
            if not _put(ai_in, frame, self.abort):
                return
        _put(ai_in, None, self.abort)

    def _infer(self, ai_in: queue.Queue, ai_out: queue.Queue) -> None:
        """Take the GPU for the whole segment; decoding and encoding still overlap."""
        if self.gpu is None:
            self._relay_ai(ai_in, ai_out)
            return
        asked = time.monotonic()
        self.waiting_gpu = True
        while not self.gpu.acquire(timeout=POLL):
            if self.abort.is_set():
                return
        try:
            self.stats.gpu_wait = time.monotonic() - asked
            self.waiting_gpu = False
            self._relay_ai(ai_in, ai_out)
        finally:
            self.gpu.release()

    def _relay_ai(self, ai_in: queue.Queue, ai_out: queue.Queue) -> None:
        stats = self.stats
        started = time.monotonic()
        entered: deque[float] | None = deque() if self.timed else None

        def frames() -> Iterator[np.ndarray]:
            while True:
                waited = time.monotonic()
                self.in_engine = False
                item = _get(ai_in, self.abort)
                self.in_engine = True
                stats.ai_starved += time.monotonic() - waited
                if item is ABORT or item is None:
                    return
                if entered is not None:
                    entered.append(time.monotonic())
                yield item

        self.in_engine = True
        for out in self.engine.infer_stream(frames()):
            self.in_engine = False
            handed = time.monotonic()
            if entered:                       # outputs keep the input order
                stats.latencies_ms.append((handed - entered.popleft()) * 1000)
            ok = _put(ai_out, out, self.abort)
            stats.ai_blocked += time.monotonic() - handed
            if not ok:
                return
            self.in_engine = True
        self.in_engine = False
        stats.infer_seconds = time.monotonic() - started
        _put(ai_out, None, self.abort)

    def _ai_writer(self, handle: Any, ai_out: queue.Queue) -> None:
        try:
            while True:
                item = _get(ai_out, self.abort)
                if item is ABORT:
                    return
                if item is None:
                    break
                try:
                    _write_all(handle, item)
                except (BrokenPipeError, OSError):
                    return                        # PF died: the watchdog reports why
                self.written += 1
        finally:
            try:
                handle.close()
            except OSError:
                pass

    def _source_reader(self, handle: Any, relay: queue.Queue) -> None:
        size = self.geo.source_bytes
        while not self.abort.is_set():
            buffer = bytearray(size)
            got = _read_exact(handle, memoryview(buffer))
            if got < size:
                if got:
                    raise StreamError("P1 cortó un cuadro de la fuente a medias")
                break
            if not _put(relay, buffer, self.abort):
                return
        _put(relay, None, self.abort)

    def _source_writer(self, handle: Any, relay: queue.Queue) -> None:
        try:
            while True:
                item = _get(relay, self.abort)
                if item is ABORT:
                    return
                if item is None:
                    break
                try:
                    _write_all(handle, item)
                except (BrokenPipeError, OSError):
                    return
        finally:
            try:
                handle.close()
            except OSError:
                pass

    # -- run ----------------------------------------------------------------------------
    def run(self) -> SegmentStats:
        started = time.monotonic()
        try:
            self._start()
            self._watch()
        finally:
            self._cleanup()
        self.stats.seconds = time.monotonic() - started
        self.stats.frames = self.written
        return self.stats

    def _start(self) -> None:
        fds = self.fds
        extra1 = (fds[1],) if fds else ()
        extra2 = (fds[2],) if fds else ()
        self.procs["P1"] = tools.spawn(self.p1_cmd, stdout=-1, pass_fds=extra1, cwd=self.cwd)
        try:
            self.procs["PF"] = tools.spawn(self.pf_cmd, stdin=-1, pass_fds=extra2, cwd=self.cwd)
        finally:
            if fds:                                 # the children own these ends now
                self._close_fd(fds[1])
                self._close_fd(fds[2])
        p1, pf = self.procs["P1"], self.procs["PF"]
        _tune_pipe(p1.stdout.fileno())
        _tune_pipe(pf.stdin.fileno())
        ai_in: queue.Queue = queue.Queue(AI_QUEUE)
        ai_out: queue.Queue = queue.Queue(AI_QUEUE)
        self._thread(lambda: self._drain_stderr("P1"), "stderr-P1")
        self._thread(lambda: self._drain_stderr("PF"), "stderr-PF")
        self._thread(lambda: self._ai_reader(p1.stdout, ai_in), "lector-IA")
        self._thread(lambda: self._infer(ai_in, ai_out), "inferencia")
        self._thread(lambda: self._ai_writer(pf.stdin, ai_out), "escritor-IA")
        if fds:
            capacity = max(SOURCE_QUEUE_MIN, min(SOURCE_QUEUE_MAX,
                                                 SOURCE_QUEUE_BYTES // self.geo.source_bytes))
            relay: queue.Queue = queue.Queue(capacity)
            reader = os.fdopen(fds[0], "rb", buffering=0)
            writer = os.fdopen(fds[3], "wb", buffering=0)
            self.open_fds -= {fds[0], fds[3]}           # the file objects close them
            self._thread(lambda: self._source_reader(reader, relay), "lector-fuente")
            self._thread(lambda: self._source_writer(writer, relay), "escritor-fuente")

    def _watch(self) -> None:
        p1, pf = self.procs["P1"], self.procs["PF"]
        last, moved = -1, time.monotonic()
        intervals: deque[float] = deque(maxlen=STALL_WINDOW)
        while True:
            if self.cancel.is_set():
                self.abort.set()
                raise tools.Cancelled()
            if self.errors:
                self._raise("falló la tubería: " + "; ".join(self.errors))
            codes = {"P1": p1.poll(), "PF": pf.poll()}
            for name, code in codes.items():
                if code not in (None, 0):
                    self.culprit = name
                    self._raise(f"ffmpeg ({name}) terminó con el código {code}")
            if codes["PF"] == 0:
                break
            now = time.monotonic()
            if self.written != last:
                if last >= 0:                     # seconds per frame of this burst
                    intervals.append((now - moved) / (self.written - last))
                last, moved = self.written, now
                self.on_frames(self.written)
            elif self.waiting_gpu:
                moved = now
            else:
                limit = stall_limit(self.stall, intervals)
                if now - moved > limit:
                    self.hung = self.hung or self.in_engine      # stuck inside the engine
                    self._raise(f"sin avance durante {limit:.0f} s (tubería detenida)")
            time.sleep(POLL)
        deadline = time.monotonic() + JOIN_SECONDS
        for thread in self.threads:
            thread.join(max(0.0, deadline - time.monotonic()))
        code = p1.poll()
        if code is None:
            try:
                code = p1.wait(timeout=JOIN_SECONDS)
            except Exception:  # noqa: BLE001
                self.culprit = "P1"
                self._raise("ffmpeg (P1) no terminó tras el final del tramo")
        if code != 0:
            self.culprit = "P1"
            self._raise(f"ffmpeg (P1) terminó con el código {code}")
        if self.errors:
            self._raise("falló la tubería: " + "; ".join(self.errors))
        self.on_frames(self.written)

    def _raise(self, message: str) -> None:
        self.abort.set()
        for proc in self.procs.values():
            tools.terminate(proc, grace=2.0)
        for thread in self.threads:
            thread.join(2.0)
        details = []
        for name in ("P1", "PF"):
            tail = "\n".join(self.err_tail[name])
            if tail:
                details.append(f"--- stderr de ffmpeg {name} ---\n{tail}")
        if self.hung:
            raise GpuHang("\n".join([message, *details]))
        raise StreamError("\n".join([message, *details]),
                          encoder_failed=self.culprit == "PF" and not self.err_tail["P1"])

    def _cleanup(self) -> None:
        self.abort.set()
        for proc in self.procs.values():
            tools.terminate(proc, grace=2.0)
            for handle in (proc.stdout, proc.stdin, proc.stderr):
                try:
                    if handle:
                        handle.close()
                except OSError:
                    pass
        for thread in self.threads:
            thread.join(JOIN_SECONDS)
        for fd in list(self.open_fds):
            self._close_fd(fd)

    def _close_fd(self, fd: int) -> None:
        if fd in self.open_fds:
            self.open_fds.discard(fd)
            try:
                os.close(fd)
            except OSError:
                pass


def run_segment(p1: list[str | Path], pf: list[str | Path], geo: Geometry, engine: Engine,
                fds: tuple[int, int, int, int] | None, cancel: threading.Event,
                on_frames: Callable[[int], None], *, stall: float | None = None,
                cwd: Path | None = None, timed: bool = False,
                gpu: threading.Lock | None = None) -> SegmentStats:
    """Run one segment's two processes and the Python relay; raises StreamError/Cancelled."""
    return _Segment(p1, pf, geo, engine, fds, cancel, on_frames,
                    stall if stall is not None else stall_seconds(), cwd, timed, gpu).run()


def make_pipes() -> tuple[int, int, int, int]:
    """Pipes (src_r, src_w, fin_r, fin_w): P1 -> src_w, Python src_r -> fin_w, PF reads fin_r."""
    src_r, src_w = os.pipe()
    fin_r, fin_w = os.pipe()
    for fd in (src_r, src_w, fin_r, fin_w):
        _tune_pipe(fd)
    return src_r, src_w, fin_r, fin_w


# --- Whole video --------------------------------------------------------------------------
def graph_for(ctx: StageContext) -> Graph | None:
    """The part of the filter this stage applies (whole filter when nothing else absorbs it)."""
    share: Share | None = ctx.share
    if share is None:
        return None
    baked = None
    baking: list[object] = []                   # commands run: none means the LUT was cached

    def run(cmd: Any, *args: Any, **kwargs: Any) -> None:
        baking.append(cmd)
        ctx.run(cmd, *args, **kwargs)

    started = time.monotonic()
    try:
        baked = lut.prepare(share.grade, share.measured, share_scope(share), ctx.workdir, run,
                            protect=share.protect)
    except tools.Cancelled:
        raise
    except Exception:  # noqa: BLE001 - the live chain gives the same picture, only slower
        baked = None
    # The iGPU belongs to OpenVINO and the encoder: nlmeans_vulkan next to them hung it
    # (i915 GPU HANG), so the CPU filters do the denoise and the deband here.
    graph = build_share(share, vulkan=False, baked=baked, research=mapping.NLMEANS_RESEARCH_FAST)
    if ctx.debug.enabled:
        source = "no horneado" if baked is None else "horneado" if baking else "en caché"
        ctx.debug.event("filtro", "lut", f"{source} ({time.monotonic() - started:.2f} s)")
        ctx.debug.event("filtro", "cadena", graph.chain or "(vacía)")
    return graph if graph.chain else None


def part_path(workdir: Path, index: int) -> Path:
    return workdir / PARTS_DIR / f"part_{index}.mp4"


def is_done(part: Path) -> bool:
    return part.with_suffix(".done").exists() and part.exists()


class _Either:
    """Cancel event seen by the workers: the user cancelled or a sibling segment failed."""

    def __init__(self, cancel: threading.Event, failed: threading.Event) -> None:
        self._cancel, self._failed = cancel, failed

    def is_set(self) -> bool:
        return self._cancel.is_set() or self._failed.is_set()


def segment_length(duration: float) -> float:
    """Seconds per segment: at least 4 segments (when 3 s each fit), none over 15 s.

    Long videos keep 15 s; only when that would leave a tail under 3 s, or give fewer than 4
    segments, the video is split evenly. Depends on the duration alone, so a rerun plans the same.
    """
    if duration <= 0:
        return SEGMENT_SECONDS
    tail = duration % SEGMENT_SECONDS
    if (duration >= SEGMENT_TARGET_COUNT * SEGMENT_SECONDS
            and (tail < 1e-6 or tail >= SEGMENT_MIN_SECONDS)):
        return SEGMENT_SECONDS
    fit = min(SEGMENT_TARGET_COUNT, int(duration / SEGMENT_MIN_SECONDS))
    return duration / max(1, math.ceil(duration / SEGMENT_SECONDS - 1e-9), fit)


def keep_plan(folder: Path, spans: list[tuple[int, int]]) -> None:
    """Forget the finished parts when they were cut with another plan (or an unknown one)."""
    record, text = folder / PLAN_FILE, json.dumps(spans)
    if record.exists() and record.read_text() == text:
        return
    for marker in folder.glob("part_*.done"):
        marker.unlink()
    record.write_text(text)


def segment_workers() -> int:
    try:
        return max(1, int(os.environ.get(WORKERS_ENV, SEGMENT_WORKERS)))
    except ValueError:
        return SEGMENT_WORKERS


def process(src: Path, dst: Path, info: MediaInfo, ctx: StageContext,
            engine: Engine, geo: Geometry, *, segment_seconds: float | None = None,
            stabilizer: Any = None, stall: float | None = None,
            workers: int | None = None, target: int | None = None) -> int:
    """Run every pending segment and join them into `dst`; return the frames produced now.

    `workers` segments run at the same time (the CPU side of one segment decodes and filters
    while another one is in the AI and the encoder). `stabilizer` comes from
    `frames.prepare_stabilizer` (None: no stabilization). `target` is the `--fps` rate (above
    the source's): each segment is interpolated at source resolution before the AI.
    """
    fps = info.fps or 1.0
    src, dst = src.resolve(), dst.resolve()       # children may run in another cwd
    ctx = dataclasses.replace(ctx, workdir=ctx.workdir.resolve())
    chunks = frames.plan_chunks(info, segment_seconds or segment_length(info.duration or 0.0))
    parts = [part_path(ctx.workdir, c.index) for c in chunks]
    graph = graph_for(ctx)
    hardware = ffmpeg_args(graph)[0] if graph else []
    denoise = pre_denoise(ctx.share, geo.mix, geo.recipe)
    if ctx.debug.enabled:
        ctx.debug.event("pulido", "ruido_previo", denoise or "omitido")
        ctx.debug.event("pulido", "estabilizar_ia",
                        (ai_stabilizer(geo.recipe) if geo.mix else "") or "omitido")
        ctx.debug.event("pulido", "detalle_original", detail_amount(geo))
    (ctx.workdir / PARTS_DIR).mkdir(parents=True, exist_ok=True)
    keep_plan(ctx.workdir / PARTS_DIR, [frames.frame_span(c, fps) for c in chunks])
    finished = {c.index for c, p in zip(chunks, parts, strict=True) if is_done(p)}
    if finished:
        word = "tramo" if len(finished) == 1 else "tramos"
        ctx.report(Progress(STEP_STREAM, None, reused=tuple(sorted(i + 1 for i in finished)),
                            note=(f"{word} {frames.chunk_ranges([i + 1 for i in finished])} "
                                  f"{'reutilizado' if len(finished) == 1 else 'reutilizados'} "
                                  "de una corrida anterior")))
    out_fps = float(target or fps)
    counts = {c.index: frames.frame_span(c, out_fps)[1] for c in chunks}
    source = None
    if target:
        first, last_count = frames.frame_span(chunks[-1], fps)
        source = interpolation.Source(
            src, fps, target, first + last_count,
            tuple(s for s in (denoise, graph.chain if graph else "") if s),
            tuple(hardware), stabilizer)
    gpu_lock = threading.Lock()          # the AI of one segment (or RIFE) at a time
    gpu = None if isinstance(engine, IdentityEngine) else gpu_lock
    live = {c.index: 0 for c in chunks}
    failed = threading.Event()
    gate = _Either(ctx.cancel, failed)
    errors: list[BaseException] = []
    produced, interpolated, interpolate_seconds = 0, 0, 0.0

    def work(chunk: Any, part: Path) -> SegmentStats:
        if gate.is_set():
            raise tools.Cancelled()
        try:
            return run(chunk, part)
        except BaseException:
            failed.set()                # at once: a queued segment must not start on a hung GPU
            raise

    def run(chunk: Any, part: Path) -> SegmentStats:
        def on_frames(done: int) -> None:
            # with --fps, interpolating is the first half of a segment and the AI the second
            live[chunk.index] = (counts[chunk.index] + done) // 2 if source else done

        if source is None:
            return _segment(src, chunk, part, info, ctx, engine, geo, graph, hardware,
                            stabilizer, stall, gate, on_frames, denoise, gpu)

        def interpolating(fraction: float) -> None:
            live[chunk.index] = int(counts[chunk.index] * fraction) // 2

        return _interpolated_segment(source, chunk, part, ctx, engine, geo, stall, gate,
                                     gpu_lock, on_frames, interpolating)

    def report() -> None:
        done = sum(counts[i] if i in finished else min(live[i], counts[i]) for i in counts)
        current = next((c for c in chunks if c.index not in finished), chunks[-1])
        total = sum(counts.values())
        ctx.report(Progress(STEP_STREAM, done / max(1, total), chunk=(current.index + 1,
                                                                      len(chunks)),
                            chunk_span=(current.start, current.start + current.duration),
                            done=done, total=total))

    pending = [(c, p) for c, p in zip(chunks, parts, strict=True) if c.index not in finished]
    report()
    if ctx.debug.enabled:
        _record_plan(ctx, info, chunks, len(finished), len(pending),
                     workers or segment_workers(), engine, geo)
        if target:
            ctx.debug.event("fps", "interpolador", interpolation.method())
            ctx.debug.event("fps", "objetivo", target)
    pool_started = time.monotonic()
    with ThreadPoolExecutor(max_workers=workers or segment_workers()) as pool:
        futures = {pool.submit(work, c, p): c for c, p in pending}
        try:
            while futures:
                done, _ = wait(futures, timeout=0.5, return_when=FIRST_COMPLETED)
                for future in done:
                    chunk = futures.pop(future)
                    error = future.exception()
                    if error is not None:
                        errors.append(error)
                        failed.set()
                        continue
                    stats = future.result()
                    produced += stats.frames
                    if source:
                        interpolated += stats.frames
                        interpolate_seconds += stats.interpolate_seconds
                        _record_interpolation(ctx, chunk.index + 1, stats)
                    finished.add(chunk.index)
                    if ctx.debug.enabled:
                        _record_segment(ctx, chunk.index + 1, stats,
                                        not isinstance(engine, IdentityEngine))
                    note = _note(chunk.index + 1, len(chunks), stats)
                    if source:
                        note += (f" · interpolar ({stats.originals} -> {stats.frames}) "
                                 f"{stats.interpolate_seconds:.1f} s")
                    ctx.report(Progress(STEP_STREAM, None, note=note))
                report()
        finally:
            failed.set()                    # on any exit the rest of the workers stop
    if ctx.cancel.is_set():
        raise tools.Cancelled()
    if errors:
        real = [e for e in errors if not isinstance(e, tools.Cancelled)] or errors
        raise next((e for e in real if isinstance(e, DeviceHang)), real[0])
    if ctx.debug.enabled and pending:
        wall = time.monotonic() - pool_started
        ctx.debug.event("tramos", "pared_s", wall)
        ctx.debug.event("tramos", "cuadros_por_s", produced / wall if wall else 0.0)
    if interpolated:
        ctx.debug.event("fps", "cuadros_generados", interpolated)
        ctx.debug.event("fps", "tiempo_s", interpolate_seconds)
        if interpolation.method() == interpolation.RIFE:
            calibration.record(interpolation.CALIBRATION_STAGE, interpolation.RIFE, 1,
                               geo.source[0] * geo.source[1] / 1e6, interpolated,
                               interpolate_seconds)
    ctx.report(Progress(frames.STEP_CONCAT, 1.0))
    frames.concat(parts, src, info, dst, ctx)
    return produced


def _record_interpolation(ctx: StageContext, index: int, stats: SegmentStats) -> None:
    ctx.debug.event("fps", f"tramo {index}", f"{stats.originals} -> {stats.frames} cuadros, "
                    f"interpolar {stats.interpolate_seconds:.1f} s")
    ctx.debug.samples("fps", "interpolar_s", stats.interpolate_seconds)


@contextmanager
def _turn(lock: threading.Lock, cancel: Any) -> Iterator[None]:
    """Hold the GPU; gives up (Cancelled) while waiting if the run is being stopped."""
    while not lock.acquire(timeout=POLL):
        if cancel.is_set():
            raise tools.Cancelled()
    try:
        yield
    finally:
        lock.release()


def _interpolated_segment(source: interpolation.Source, chunk: Any, part: Path,
                          ctx: StageContext, engine: Engine, geo: Geometry,
                          stall: float | None, cancel: Any, gpu_lock: threading.Lock,
                          on_frames: Callable[[int], None],
                          interpolating: Callable[[float], None]) -> SegmentStats:
    """One segment with `--fps`: interpolate at source size, then the AI pipe over the PNGs."""
    rate = frames.rate(source.target)
    work = ctx.workdir / PARTS_DIR / f"fps_{chunk.index}"
    for stale in (part, part.with_suffix(".done")):
        stale.unlink(missing_ok=True)
    tmp = part.with_name(f"{part.stem}.part{part.suffix}")
    try:
        made = interpolation.segment(
            source, chunk, work, ctx, lambda: _turn(gpu_lock, cancel), cancel,
            stall if stall is not None else stall_seconds(), interpolating)
        rife = interpolation.method() == interpolation.RIFE
        turn = _turn(gpu_lock, cancel) if rife else nullcontext()
        # RIFE's turn already holds the GPU for this segment; otherwise only its AI takes it
        gpu = None if rife or isinstance(engine, IdentityEngine) else gpu_lock
        with turn:
            stats = _attempt(made.pattern, tmp, geo, engine, ctx, rate, 0.0, made.frames, [],
                             [], None, on_frames, stall, cancel, chunk.index + 1,
                             framerate=rate, gpu=gpu)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    tmp.replace(part)
    part.with_suffix(".done").touch()
    stats.originals, stats.interpolate_seconds = made.originals, made.seconds
    return stats


def _record_plan(ctx: StageContext, info: MediaInfo, chunks: list, reused: int, pending: int,
                 workers: int, engine: Engine, geo: Geometry) -> None:
    debug = ctx.debug
    longest = max((c.duration for c in chunks), default=0.0)
    debug.event("tramos", "plan", f"{len(chunks)} tramo(s) de hasta {longest:.1f} s para "
                f"{info.duration or 0.0:.1f} s de video (entre {SEGMENT_MIN_SECONDS:g} y "
                f"{SEGMENT_SECONDS:g} s; al menos {SEGMENT_TARGET_COUNT} si caben)")
    debug.event("tramos", "reutilizados", reused)
    debug.event("tramos", "trabajadores", workers)
    debug.event("tramos", "en_paralelo", min(workers, pending) if pending else None)
    if not isinstance(engine, IdentityEngine):
        debug.event("ia", "motor", type(engine).__name__)
        debug.event("ia", "tamaño", f"{geo.ai_in[0]}x{geo.ai_in[1]} -> "
                    f"{geo.ai_out[0]}x{geo.ai_out[1]}, mezcla {geo.mix} %")
        debug.event("ia", "entrada_pct", ctx.options.input_percent)


def _record_segment(ctx: StageContext, index: int, stats: SegmentStats, ai: bool) -> None:
    debug = ctx.debug
    debug.event("tramos", f"tramo {index}", f"{stats.frames} cuadros en {stats.seconds:.1f} s")
    if not ai:
        return
    active = max(0.0, stats.infer_seconds - stats.ai_starved - stats.ai_blocked)
    for key, value in (("hilo_s", stats.infer_seconds), ("activa_s", active),
                       ("espera_decodificar_s", stats.ai_starved),
                       ("espera_codificar_s", stats.ai_blocked),
                       ("espera_gpu_s", stats.gpu_wait)):
        debug.samples("ia", key, value)
    if stats.infer_seconds:
        debug.samples("ia", "cuadros_por_s", stats.frames / stats.infer_seconds)
    for latency in stats.latencies_ms:
        debug.samples("ia", "latencia_ms", latency)


def _segment(src: Path, chunk: Any, part: Path, info: MediaInfo, ctx: StageContext,
             engine: Engine, geo: Geometry, graph: Graph | None, hardware: list[str],
             stabilizer: Any, stall: float | None, cancel: Any,
             on_frames: Callable[[int], None], denoise: str = "",
             gpu: threading.Lock | None = None) -> SegmentStats:
    fps = info.fps or 1.0
    first, count = frames.frame_span(chunk, fps)
    rate = frames.rate(fps)
    steps, cwd, decode_first, wanted = [f"fps={rate}"], None, first, count
    if stabilizer:
        plan = stabilize.plan_chunk(first, count, stabilizer.total, stabilizer.strength)
        cwd = ctx.workdir / PARTS_DIR
        piece = stabilize.slice_trf(stabilizer.trf, cwd / f"c{first}.trf", plan,
                                    stabilizer.strength, stabilizer.total)
        chain = stabilize.chunk_filter(Path(piece.name), plan, stabilizer.strength,
                                       stabilizer.zoom)
        steps.append(chain.replace("interpol=bicubic",
                                   f"interpol={geo.recipe.stabilize_interpol}"))
        decode_first, wanted = plan.decode_first, plan.count
    if denoise:                                 # before the look: never smooths added grain
        steps.append(denoise)
    if graph:
        steps.append(graph.chain)
    seek = max(0.0, (decode_first - SEEK_MARGIN) / fps)
    for stale in (part, part.with_suffix(".done")):
        stale.unlink(missing_ok=True)
    tmp = part.with_name(f"{part.stem}.part{part.suffix}")
    stats = _attempt(src, tmp, geo, engine, ctx, rate, seek, wanted, steps, hardware, cwd,
                     on_frames, stall, cancel, chunk.index + 1, gpu=gpu)
    tmp.replace(part)
    part.with_suffix(".done").touch()
    if cwd:
        (cwd / f"c{first}.trf").unlink(missing_ok=True)
    return stats


def _attempt(src: Path, tmp: Path, geo: Geometry, engine: Engine, ctx: StageContext, rate: str,
             seek: float, wanted: int, steps: list[str], hardware: list[str], cwd: Path | None,
             report: Callable[[int], None], stall: float | None, cancel: Any,
             index: int = 0, framerate: str | None = None,
             gpu: threading.Lock | None = None) -> SegmentStats:
    """Run one segment. A broken hardware encoder is repeated on the CPU, and any other failure
    is retried once after the AI engine recovers (a GPU abort is usually a one-off). A hang
    is not retried here: only a fresh process gets out of it."""
    retried = fell_back = False
    while True:
        was_hw = encode.backend(ctx.options) == "hw"
        generation = getattr(engine, "generation", 0)
        fds = make_pipes() if geo.blends else None
        p1 = p1_command(src, geo, seek=seek, frames=wanted, steps=steps, hardware=hardware,
                        source_fd=fds[1] if fds else None, framerate=framerate)
        pf = pf_command(tmp, geo, rate, ctx.options, source_fd=fds[2] if fds else None)
        try:
            started = time.monotonic()
            stats = run_segment(p1, pf, geo, engine, fds, cancel, report, stall=stall,
                                cwd=cwd, timed=ctx.debug.enabled, gpu=gpu)
            ctx.trace.command([str(c) for c in p1], stats.seconds, 0, "")
            ctx.trace.command([str(c) for c in pf], time.monotonic() - started, 0, "")
            return stats
        except GpuHang as exc:
            ctx.trace.command([str(c) for c in pf], 0.0, 1, str(exc))
            raise
        except StreamError as exc:
            ctx.trace.command([str(c) for c in pf], 0.0, 1, str(exc))
            if exc.encoder_failed and was_hw and not fell_back:
                fell_back = True
                encode.mark_hw_failed()
                ctx.report(Progress(STEP_STREAM, None, note=FALLBACK_NOTE))
            elif not retried and not cancel.is_set():
                retried = True
                reason = str(exc).splitlines()[0][:120]
                ctx.debug.event("tramos", "reintento", f"tramo {index}: {reason}")
                ctx.report(Progress(STEP_STREAM, None,
                                    note=RETRY_NOTE.format(index=index, reason=reason)))
                recover = getattr(engine, "recover", None)
                if recover:
                    recover(generation)
            else:
                raise
        except tools.Cancelled:
            ctx.trace.command([str(c) for c in pf], 0.0, None, "cancelado")
            raise


def _note(index: int, total: int, stats: SegmentStats) -> str:
    rate = stats.frames / stats.seconds if stats.seconds else 0.0
    active = max(0.0, stats.infer_seconds - stats.ai_starved - stats.ai_blocked)
    return (f"tramo {index}/{total}: {stats.frames} cuadros en {stats.seconds:.1f} s "
            f"({rate:.1f} cuadros/s) · IA activa {active:.1f} s, "
            f"esperó decodificar {stats.ai_starved:.1f} s, "
            f"esperó codificar {stats.ai_blocked:.1f} s")


# --- OpenVINO engine factory ----------------------------------------------------------------
def open_engine(src: Path, info: MediaInfo, ctx: StageContext, geo: Geometry,
                model: str = "rapido") -> Engine:
    """Build (or reuse from cache) the network for this size and compile it for the GPU."""
    from enhancer import ai_openvino as ov
    width, height = geo.ai_in
    ctx.report(Progress(STEP_LOAD, None))
    ctx.workdir.mkdir(parents=True, exist_ok=True)
    raw = ctx.workdir / "calibration.raw"

    def calibrate() -> np.ndarray:
        ctx.report(Progress(STEP_LOAD, None, note="Preparando el modelo INT8 para este tamaño "
                            "(solo la primera vez; de 40 s a 2 min)"))
        ctx.run(ov.calibration_frames_command(src, raw, height, width, info.duration))
        try:
            return ov.load_calibration(raw, height, width)
        finally:
            raw.unlink(missing_ok=True)

    layout = ov.tile_layout(height, width, model)
    samples = calibrate if layout is None else lambda: ov.tile_samples(calibrate(), layout)
    xml, precision = ov.ensure_model(*ov.network_size(height, width, model), samples, model)
    if precision == "fp16":
        ctx.report(Progress(STEP_LOAD, None, note="Modelo en FP16 (más lento): falta NNCF o falló "
                            "la cuantización INT8"))
    if layout and ctx.debug.enabled:
        ctx.debug.event("ia", "mosaico", f"{layout.count} tiles de {layout.tile_width}x"
                        f"{layout.tile_height}")
    return ov.OpenVinoEngine(xml, height, width, layout=layout)
