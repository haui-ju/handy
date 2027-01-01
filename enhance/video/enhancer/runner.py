"""Sequential batch runner: plans files, chains stages, writes outputs atomically."""
from __future__ import annotations

import dataclasses
import os
import signal
import sys
import threading
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from rich.console import Console

from enhance_shared import hang, tools
from enhance_shared.debug import Debug, NullDebug
from enhance_shared.grading import Grade, Measured, Share, measure, protect
from enhance_shared.probe import MediaInfo, ProbeError, probe
from enhancer import (
    calibration,
    doctor,
    encode,
    frames,
    interpolation,
    runlog,
    stabilize,
    stream,
    ui,
)
from enhancer.discovery import OUTPUT_DIRNAME, Job, discover
from enhancer.options import Options
from enhancer.prefetch import Prefetch
from enhancer.runlog import MediaFacts, Outcome, RunLog
from enhancer.stages import ABSORBERS, assign_filter, build_chain, clean, interpolate, upscale
from enhancer.stages import filter as filter_stage
from enhancer.stages.base import (
    FALLBACK_NOTE,
    NullTrace,
    Progress,
    Report,
    Stage,
    StageContext,
    Trace,
)
from enhancer.state import Journal
from enhancer.ui import UI, FileMeta, FileReport, PlainLog, Summary

LOG_NAME = "enhance.log"
FAILED_NAME = "failed.md"
RESTARTS_ENV = "ENHANCE_GPU_RESTARTS"    # restarts already done after a GPU hang
MAX_RESTARTS = 2


def gpu_restarts() -> int:
    try:
        return int(os.environ.get(RESTARTS_ENV, "0"))
    except ValueError:
        return MAX_RESTARTS
REQUIRED_TOOLS = ("ffmpeg", "ffprobe")


@dataclass(frozen=True)
class PlanItem:
    """A discovered file with everything the runner decided about it before processing."""

    job: Job
    info: MediaInfo | None
    stages: tuple[Stage, ...]      # stages that will run (empty when skipped)
    skip: str | None               # Spanish reason when nothing will run
    failed: bool = False           # True when skip holds a read error on a video
    weight: float = 0.0
    roles: dict[str, tuple[bool, bool]] = field(default_factory=dict)   # stage -> (pre, post)

    @property
    def absorbed(self) -> bool:
        """True when the filter rides inside other stages (no `filter` stage in `stages`)."""
        return bool(self.roles) and filter_stage.FilterStage.name not in self.roles

    @property
    def runs(self) -> bool:
        return not self.skip and self.info is not None


class EtaEstimator:
    """Remaining time from stage weights, corrected by the real/estimated ratio so far."""

    def __init__(self) -> None:
        self._real = 0.0
        self._estimated = 0.0

    @property
    def factor(self) -> float:
        return self._real / self._estimated if self._estimated > 0 else 1.0

    def record(self, weight: float, seconds: float) -> None:
        self._estimated += weight
        self._real += seconds

    def remaining(self, pending_weight: float) -> float:
        return pending_weight * self.factor


def plan_items(jobs: list[Job], chain: list[Stage], options: Options) -> list[PlanItem]:
    """Probe every job and decide which stages apply to it."""
    return [_plan_one(job, chain, options) for job in jobs]


def _plan_one(job: Job, chain: list[Stage], options: Options) -> PlanItem:
    try:
        info = probe(job.src)
    except ProbeError as exc:
        return PlanItem(job, None, (), str(exc), failed=job.kind == "video")
    reasons = [(s, s.skip_reason(info, options)) for s in chain]
    active = tuple(s for s, reason in reasons if reason is None)
    if not active:
        return PlanItem(job, info, (), reasons[0][1] or "sin etapas aplicables")
    if _stream_fps(info, {s.name for s in active}, options):    # the engine interpolates
        active = tuple(s for s in active if s.name != "interpolate")
    stages, roles = assign_filter(list(active), info)
    weight = sum(s.weight(info, options) for s in stages)
    if _stabilizes_outside_clean(stages, info, options):
        weight += stabilize.analysis_weight(info.duration, info.width, info.height)
    if roles and filter_stage.FilterStage.name not in roles:
        weight += filter_stage.absorbed_weight(info, options)
    return PlanItem(job, info, tuple(stages), None, weight=weight, roles=roles)


def _stabilizing_stage(stages: Sequence[Stage], info: MediaInfo, options: Options) -> Stage | None:
    """The stage that stabilizes the original video: the first one, if it can (videos only)."""
    if not options.stabilize or info.kind != "video" or not stages:
        return None
    return stages[0] if stages[0].name in ABSORBERS else None


def _stabilizes_outside_clean(stages: Sequence[Stage], info: MediaInfo,
                              options: Options) -> bool:
    stage = _stabilizing_stage(stages, info, options)
    return stage is not None and stage.name != "clean"      # clean already counts it in its cost


def describe(item: PlanItem, options: Options) -> FileMeta:
    """What the detailed panel shows about a file before it starts."""
    assert item.info is not None
    names = {s.name for s in item.stages}
    shown = upscale.displayed(item.info)
    after = (upscale.output_size(item.info, upscale.effective_scale(item.info, options.scale)
                                 or options.scale) if "upscale" in names
             else (shown.width, shown.height))
    return FileMeta(before=f"{shown.width}x{shown.height}", after=f"{after[0]}x{after[1]}",
                    mode=_mode_text(names, options, item.absorbed, item.info),
                    device=_device_text(item.info, names, options),
                    frames=item.info.frame_count, steps=_expected_steps(item, names, options))


def _rapido(info: MediaInfo | None, names: set[str], options: Options) -> bool:
    """True when the upscale stage of this file will run on the streaming engine."""
    return (info is not None and "upscale" in names
            and upscale.engine_for(info, options)[0] in upscale.STREAM_MODELS)


def _stream_fps(info: MediaInfo | None, names: set[str], options: Options) -> int | None:
    """`--fps` rate interpolated inside the streaming engine (None: no, or classic stage)."""
    if not _rapido(info, names, options):
        return None
    assert info is not None
    return interpolation.target_fps(info, options)


def _device_text(info: MediaInfo | None, names: set[str], options: Options) -> str:
    if _rapido(info, names, options):
        return "GPU (OpenVINO)"
    return "GPU (Vulkan)" if names & {"upscale", "interpolate"} else "CPU"


def _mode_text(names: set[str], options: Options, absorbed: bool = False,
               info: MediaInfo | None = None) -> str:
    parts = []
    stab = f" + estabilizar {options.stabilize}" if options.stabilize else ""
    if _rapido(info, names, options):
        parts.append(f"ai · {options.model} x2 · mezcla {options.mix} %" + stab)
        target = _stream_fps(info, names, options)
        if target:
            parts.append(f"{target} fps · {interpolate.MODEL}")
    elif "upscale" in names:
        model = upscale.engine_for(info, options)[0] if info is not None else options.model
        parts.append(f"ai · {upscale.MODELS[model].name} x{options.scale}" + stab)
    if "clean" in names:
        parts.append(f"clean · {options.preset}" + stab)
    if "filter" in names or absorbed:
        parts.append(f"filtro · {options.filter_name}")
    if "interpolate" in names:
        parts.append(f"{options.fps} fps · {interpolate.MODEL}")
    parts.append(encode.label(options))
    return " · ".join(parts)


def _expected_steps(item: PlanItem, names: set[str], options: Options) -> tuple[str, ...]:
    assert item.info is not None
    applying = _filter_steps(options) if "filter" in names else []
    measuring = _measure_steps(options) if item.absorbed else []
    if item.info.kind == "image":
        scaling = [upscale.STEP_ORIENT, upscale.STEP_SCALE] if "upscale" in names else []
        return tuple(scaling + applying)
    steps: list[str] = list(measuring)
    if "clean" in names:
        steps += [clean.LABEL_ANALYZE] if options.stabilize else []
        steps.append(clean.LABEL_CLEAN)
        steps += applying
    elif _stabilizing_stage(item.stages, item.info, options):
        steps.append(frames.STEP_ANALYZE)
    if _rapido(item.info, names, options):
        return tuple(steps + [stream.STEP_STREAM, frames.STEP_CONCAT] + applying)
    chunked = [frames.STEP_EXTRACT]
    chunked += [upscale.STEP_SCALE] if "upscale" in names else []
    chunked += [interpolate.STEP_INTERPOLATE] if "interpolate" in names else []
    if names & {"upscale", "interpolate"}:
        steps += [*chunked, frames.STEP_ASSEMBLE, frames.STEP_CONCAT]
        steps += applying if "clean" not in names else []
    return tuple(steps)


def _filter_steps(options: Options) -> list[str]:
    grade = options.filter_grade
    measuring = grade is not None and filter_stage.measures(grade, options)
    return ([filter_stage.STEP_MEASURE] if measuring else []) + [filter_stage.STEP_APPLY]


def _measure_steps(options: Options) -> list[str]:
    grade = options.filter_grade
    measuring = grade is not None and filter_stage.measures(grade, options)
    return [filter_stage.STEP_MEASURE] if measuring else []


def estimate_size(item: PlanItem, options: Options) -> tuple[int, int] | None:
    """Expected output resolution (D11): scaled by `--scale` only if an upscale stage runs."""
    if item.info is None or not item.runs:
        return None
    factor = options.scale if any(s.name == "upscale" for s in item.stages) else 1
    return item.info.width * factor, item.info.height * factor


def run_batch(
    input_path: Path,
    output_root: Path,
    options: Options,
    *,
    chain: list[Stage] | None = None,
    screen: UI | None = None,
    console: Console | None = None,
    cancel: threading.Event | None = None,
    argv: Sequence[str] | None = None,
    preview_seconds: float = 0.0,
    choose_seconds: float = 0.0,
    debug_seed: Debug | None = None,
    prefetch: Prefetch | None = None,
) -> Summary:
    """Process everything under `input_path`. Raises ToolMissing/NotImplementedError early."""
    console = console or Console()
    chain = chain if chain is not None else build_chain(options)
    for name in REQUIRED_TOOLS:
        tools.find(name)
    items = plan_items(discover(input_path, output_root, chain), chain, options)
    if options.dry_run:
        ui.render_plan(console, [(i, estimate_size(i, options)) for i in items])
        _print_calibration_note(console, items, options)
        return Summary(done=0, skipped=0, failed=0, cancelled=False, elapsed=0.0, log_path=None)
    if not items:
        console.print("No hay nada que procesar: no hay videos en la entrada "
                      "(las subcarpetas se ignoran).")
        return Summary(0, 0, 0, False, 0.0, None)
    cancel = cancel or threading.Event()
    journal = Journal(output_root, options.fingerprint())
    if journal.warning:
        console.print(f"[yellow]{journal.warning}[/yellow]")
    screen = screen or (ui.LiveScreen(console, len(items)) if console.is_terminal
                        else PlainLog(console))
    with _sigint_cancels(cancel, screen):
        return _Batch(items, options, journal, screen, cancel, output_root,
                      list(sys.argv if argv is None else argv),
                      (preview_seconds, choose_seconds), debug_seed, prefetch).run()


def _print_calibration_note(console: Console, items: list[PlanItem], options: Options) -> None:
    """Dry-run hook: say whether the AI stages' estimate is measured or the default."""
    flags = [stage.is_calibrated(item.info, options) for item in items if item.runs and item.info
             for stage in item.stages if hasattr(stage, "is_calibrated")]
    note = calibration.plan_note(flags)
    if note:
        console.print(note, markup=False)
    _print_fps_note(console, items, options)


def _print_fps_note(console: Console, items: list[PlanItem], options: Options) -> None:
    """Dry-run: how much of the estimate `--fps` adds on the streaming engine."""
    if options.fps is None:
        return
    extra = 0.0
    for item in items:
        if not item.runs or item.info is None:
            continue
        for stage in item.stages:
            if stage.name == "upscale" and _stream_fps(item.info, {"upscale"}, options):
                extra += stage.weight(item.info, options) - stage.weight(
                    item.info, dataclasses.replace(options, fps=None))
    if extra > 0:
        took = f"{extra:.0f} s" if extra < 90 else f"{extra / 60:.0f} min"
        console.print(f"--fps {options.fps} es opcional y costoso: suma unos {took} "
                      "al total estimado (interpolar y pasar más cuadros por la IA).",
                      markup=False)


@contextmanager
def _sigint_cancels(cancel: threading.Event, screen: UI) -> Iterator[None]:
    """First Ctrl+C sets the cancel event; the second one falls back to the default handler."""
    if threading.current_thread() is not threading.main_thread():
        yield
        return

    def handler(signum: int, frame: object) -> None:
        cancel.set()
        screen.notice("Deteniendo... (Ctrl+C otra vez para cortar de inmediato)")
        signal.signal(signal.SIGINT, signal.default_int_handler)

    previous = signal.signal(signal.SIGINT, handler)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, previous)


class _Batch:
    """One run over a planned list of files."""

    def __init__(self, items: list[PlanItem], options: Options, journal: Journal,
                 screen: UI, cancel: threading.Event, output_root: Path,
                 argv: list[str] | None = None,
                 prep: tuple[float, float] = (0.0, 0.0),
                 debug_seed: Debug | None = None,
                 prefetch: Prefetch | None = None) -> None:
        self.argv = argv or []
        self.prep = prep                      # (preview seconds, user choosing seconds)
        self.reports: list[FileReport] = []
        self.timer = runlog.StepTimer()
        self.reused: tuple[int, ...] = ()
        self.motion: stabilize.MotionStats | None = None
        self.resumed = False
        self.stopped = False                  # the GPU is unusable: process no more files
        self.environment: list[str] | None = None      # computed once, only with --log
        self.debug_seed = debug_seed
        self.prefetch = prefetch
        self.debug: NullDebug = NullDebug()            # one collector per file with --debug
        self.file_started = 0.0
        self.peak_disk = 0
        self._disk_key: tuple | None = None
        self.items, self.options, self.journal = items, options, journal
        self.screen, self.cancel = screen, cancel
        self.enhanced = output_root / OUTPUT_DIRNAME
        self.eta = EtaEstimator()
        self.total_weight = sum(i.weight for i in items) or 1.0
        self.done_weight = 0.0
        self.counts = {"done": 0, "skipped": 0, "failed": 0}
        self.failures: list[tuple[str, str]] = []
        self.started = time.monotonic()

    def run(self) -> Summary:
        self.enhanced.mkdir(parents=True, exist_ok=True)
        self._remove_orphan_parts()
        cancelled = False
        try:
            for item in self.items:
                if self.cancel.is_set():
                    cancelled = True
                    break
                if not self._process(item):
                    cancelled = True
                    break
                if self.stopped:
                    break
        finally:
            self._write_failed_md()
            summary = Summary(**self.counts, cancelled=cancelled,
                              elapsed=time.monotonic() - self.started + self.prep[0],
                              log_path=self.enhanced / LOG_NAME, files=tuple(self.reports),
                              preview_seconds=self.prep[0], choose_seconds=self.prep[1])
            self.screen.close(summary)
        return summary

    def _process(self, item: PlanItem) -> bool:
        """Handle one file; return False if the run was cancelled."""
        rel = item.job.rel
        if not item.runs:
            status = "failed" if item.failed else "skipped"
            self._skip_report(item, status, item.skip or "")
            self._finish(item, status, item.skip or "")
            return True
        if self.journal.status(rel) == "done" and item.job.dst.exists():
            self._skip_report(item, "skipped", "ya estaba hecho")
            self._finish(item, "skipped", "ya estaba hecho", log=False)
            return True
        self.timer, self.reused, self.motion = runlog.StepTimer(), (), None
        log = self._open_log(item)
        self._open_debug(item)
        meta = describe(item, self.options)
        self.screen.start_file(rel, meta)
        started = self.file_started = time.monotonic()
        try:
            self._run_chain(item, log)
        except tools.Cancelled:
            self._discard_part(item.job.dst)
            self._close_log(item, log, "detenido", "Ctrl+C: el avance quedó guardado")
            self._report(item, meta, "cancelled", "", started)
            self.screen.finish_file(rel, "cancelled", "")
            return False
        except hang.DeviceHang as exc:
            return self._hung(item, meta, log, started, exc)
        except Exception as exc:
            self._discard_part(item.job.dst)
            self._close_log(item, log, "falló", _first_line(exc))
            if isinstance(exc, tools.ToolMissing):
                raise
            self._report(item, meta, "failed", _first_line(exc), started)
            self._finish(item, "failed", _first_line(exc))
            return True
        self.done_weight += item.weight
        self.eta.record(item.weight, time.monotonic() - started)
        self._close_log(item, log, "listo", "")
        self._report(item, meta, "done", "", started)
        self._finish(item, "done", "", seconds=time.monotonic() - started)
        return True

    def _hung(self, item: PlanItem, meta: FileMeta, log: RunLog | None, started: float,
              exc: Exception) -> bool:
        """The GPU stopped answering: ask for a fresh process (the finished segments are kept)
        or, after `MAX_RESTARTS`, fail the file and stop: this process cannot use the GPU."""
        self._discard_part(item.job.dst)
        done = gpu_restarts()
        if done < MAX_RESTARTS and not self.cancel.is_set():
            self._close_log(item, log, "reinicio", _first_line(exc))
            raise exc
        detail = f"la GPU se colgó {done + 1} veces ({_first_line(exc)})"
        self._close_log(item, log, "falló", detail)
        self._report(item, meta, "failed", detail, started)
        self._finish(item, "failed", detail)
        self.stopped = True
        return True

    def _report(self, item: PlanItem, meta: FileMeta, status: str, detail: str,
                started: float) -> None:
        """Keep what the final summary says about this file."""
        seconds = time.monotonic() - started
        before = _facts(item.job.src, item.info) if item.info else None
        after = _facts_of_result(item.job.dst) if status == "done" else None
        dst = item.job.dst
        self.reports.append(FileReport(
            item.job.rel, status, detail, mode=meta.mode, device=meta.device,
            filter=self._filter_text(), before=meta.before,
            after=meta.after if status == "done" else "",
            size_before=before.size_bytes if before else None,
            size_after=after.size_bytes if after else None,
            bitrate_before=before.bitrate if before else None,
            bitrate_after=after.bitrate if after else None,
            seconds=seconds, steps=self.timer.result(seconds), estimated=item.weight,
            reused=frames.chunk_ranges(self.reused) if self.reused else "",
            stabilization=self._stabilization_text(status),
            result_path=dst if status == "done" else None,
            log_path=dst.with_suffix(".log") if self.options.log else None))

    def _stabilization_text(self, status: str) -> str:
        if status != "done" or self.motion is None or not self.options.stabilize:
            return ""
        used = self.motion.used or self.options.stabilize
        return f"{used} · {stabilize.describe(self.motion)}"

    def _skip_report(self, item: PlanItem, status: str, detail: str) -> None:
        before = f"{item.info.width}x{item.info.height}" if item.info else ""
        self.reports.append(FileReport(item.job.rel, status, detail, before=before))

    def _filter_text(self) -> str:
        name = self.options.filter_name
        return "" if name is None or not self.options.has_filter else name

    def _open_log(self, item: PlanItem) -> RunLog | None:
        """Start the `--log` file next to the result (appending when the run is resumed)."""
        self.peak_disk, self._disk_key = 0, None
        self.resumed = self.journal.has_work(item.job.rel)
        if not self.options.log or item.info is None:
            return None
        if self.environment is None:
            names = [s.name for s in item.stages]
            if _stream_fps(item.info, set(names), self.options):
                names.append("interpolate")     # RIFE runs inside the engine
            self.environment = runlog.environment_lines(names, self.options)
        log = RunLog(item.job.dst.with_suffix(".log"))
        facts = _facts(item.job.src, item.info)
        notes = (["avance anterior descartado: las opciones cambiaron"]
                 if self.journal.invalidated and not self.resumed else [])
        log.begin(runlog.header_lines(self.argv, self.options, item.info, facts,
                                      self.environment, datetime.now(), notes),
                  resumed=self.resumed)
        return log

    def _open_debug(self, item: PlanItem) -> None:
        """Start the `--debug` collector with what is known before processing."""
        self.debug = NullDebug()
        if not self.options.debug or item.info is None:
            return
        debug = self.debug = Debug(self.debug_seed)
        debug.event("entorno", "nucleos", os.cpu_count() or 1)
        if gpu_restarts():
            debug.event("entorno", "reinicios_por_gpu", gpu_restarts())
        debug.event("entorno", "carga_inicial", os.getloadavg()[0])
        for line in self.environment or []:
            key, _, value = line.partition(": ")
            debug.event("entorno", key, value)
        if not any(line.startswith("gpu: ") for line in self.environment or []):
            debug.event("entorno", "gpu", runlog._guard(doctor.gpu_names))
        if self.options.has_filter:
            debug.event("filtro", "nombre", self.options.filter_name)
        if any(s.name == "interpolate" for s in item.stages):    # the engine logs its own
            debug.event("fps", "interpolador", interpolate.MODEL)
            debug.event("fps", "objetivo", self.options.fps)

    def _close_debug(self, item: PlanItem, status: str) -> None:
        debug = self.debug
        if not isinstance(debug, Debug) or item.info is None:
            return
        seconds = time.monotonic() - self.file_started
        debug.event("entorno", "carga_final", os.getloadavg()[0])
        debug.event("entorno", "resultado", status)
        # A resumed run does less work than estimated: not comparable.
        if status == "listo" and not (self.resumed or self.reused):
            debug.event("entorno", "estimado_s", item.weight)
        debug.event("entorno", "real_s", seconds)
        debug.event("codificador", "usado", encode.label(self.options))
        if status == "listo" and item.info.frame_count and seconds > 0:
            debug.event("codificador", "cuadros_del_original_por_s",
                        item.info.frame_count / seconds)
        try:
            debug.write(item.job.dst.with_suffix(".debug.log"))
        except OSError as exc:
            self.screen.notice(f"No se pudo escribir el diagnóstico: {exc}")

    def _close_log(self, item: PlanItem, log: RunLog | None, status: str, detail: str) -> None:
        self._close_debug(item, status)
        if log is None or item.info is None:
            return
        after = _facts_of_result(item.job.dst) if status == "listo" else None
        log.finish(Outcome(status, detail, item.weight, self.peak_disk,
                           _facts(item.job.src, item.info), after,
                           frames=item.info.frame_count, duration=item.info.duration,
                           stabilization=self.motion))

    def _run_chain(self, item: PlanItem, log: RunLog | None = None) -> None:
        job, current, info = item.job, item.job.src, item.info
        assert info is not None
        last = len(item.stages) - 1
        grade, measured = (self._measure_once(item, log) if item.roles
                           else (self.options.filter_grade, None))
        for index, stage in enumerate(item.stages):
            target = (_part_path(job.dst) if index == last
                      else self._intermediate(job, index, stage, info))
            target.parent.mkdir(parents=True, exist_ok=True)
            trace: Trace = log if log is not None else NullTrace()
            ctx = StageContext(self.options, self.journal.workdir(job.rel, stage.name),
                               self.cancel, self._reporter(item, log), trace,
                               self._share(item, stage, grade, measured),
                               skip_stabilize=index > 0 or stage.name not in ABSORBERS,
                               debug=self.debug, prefetch=self.prefetch)
            stage.run(current, target, info, ctx)
            current = target
            if index < last:
                info = probe(current)
        os.replace(current, job.dst)
        st = job.src.stat()
        os.utime(job.dst, ns=(st.st_atime_ns, st.st_mtime_ns))
        self.journal.mark(job.rel, "done")
        self.journal.clear_work(job.rel)

    def _measure_once(self, item: PlanItem,
                      log: RunLog | None) -> tuple[Grade, Measured | None]:
        """Measure the ORIGINAL file once, for every stage: the automatic color and the
        clipping check, which may return the filter with its light controls reduced."""
        grade = self.options.filter_grade
        assert grade is not None and item.info is not None
        if not filter_stage.measures(grade, self.options):
            return grade, None
        report = self._reporter(item, log)
        report(Progress(filter_stage.STEP_MEASURE, 0.0))
        trace: Trace = log if log is not None else NullTrace()
        ctx = StageContext(self.options, self.journal.workdir(item.job.rel, "chain"),
                           self.cancel, report, trace, debug=self.debug)
        measured = measure(item.job.src, item.info, ctx)
        result = protect(grade, measured, enabled=self.options.protect, run=ctx.run,
                         debug=self.debug)
        report(Progress(filter_stage.STEP_MEASURE, 0.0))
        return result.grade, measured

    def _share(self, item: PlanItem, stage: Stage, grade: Grade | None,
               measured: Measured | None) -> Share | None:
        roles = item.roles.get(stage.name)
        if roles is None or grade is None:
            return None
        return Share(grade, measured, *roles, protect=self.options.protect)

    def _intermediate(self, job: Job, index: int, stage: Stage, info: MediaInfo) -> Path:
        return self.journal.workdir(job.rel, "chain") / f"inter_{index}{stage.output_suffix(info)}"

    def _reporter(self, item: PlanItem, log: RunLog | None = None) -> Report:
        def report(event: Progress) -> None:
            if event.motion is not None:        # result data: not a step, no progress
                self.motion = event.motion
                self.debug.event("estabilizacion", "pedida", self.options.stabilize)
                self.debug.event("estabilizacion", "usada",
                                 event.motion.used or self.options.stabilize)
                self.debug.event("estabilizacion", "tope_zoom_pct", event.motion.zoom_max)
                for name, zoom in event.motion.tried:
                    self.debug.event("estabilizacion", "zoom_probado",
                                     f"{name}: {zoom:.1f} %")
                self.debug.event("estabilizacion", "zoom_pct", event.motion.zoom_percent)
                self.debug.event("estabilizacion", "movimiento",
                                 stabilize.describe(event.motion))
                if log is not None:
                    log.progress(event)
                return
            self.timer.progress(event)
            if event.note == FALLBACK_NOTE:
                self.debug.event("codificador", "vuelta_a_cpu", event.note)
            if event.reused:
                self.reused = event.reused
            self.screen.report(item.job.rel, event)
            if log is not None:
                log.progress(event)
            if event.note:
                return
            self._sample_disk(item, event)
            active = (event.fraction or 0.0) * item.weight
            progress = (self.done_weight + active) / self.total_weight
            pending = max(0.0, self.total_weight - self.done_weight - active)
            self.screen.progress(min(1.0, progress), self.eta.remaining(pending))
        return report

    def _sample_disk(self, item: PlanItem, event: Progress) -> None:
        """Measure the work folder whenever the step or chunk changes (no extra thread)."""
        key = (event.chunk, event.step)
        if key != self._disk_key:
            self._disk_key = key
            self.peak_disk = max(self.peak_disk, self.journal.work_size(item.job.rel))

    def _finish(self, item: PlanItem, status: str, detail: str, *, seconds: float = 0.0,
                log: bool = True) -> None:
        rel = item.job.rel
        if status == "failed":
            self.journal.mark(rel, "failed", detail)
            self.failures.append((rel, detail))
        self.counts["done" if status == "done" else status] += 1
        self.screen.finish_file(rel, status, detail)
        if log:
            self._log_line(item, status, detail, seconds)

    def _log_line(self, item: PlanItem, status: str, detail: str, seconds: float) -> None:
        after = _size_text(item.job.dst) if status == "done" else "-"
        before = f"{item.info.width}x{item.info.height}" if item.info else "?"
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        extra = f"  {detail}" if detail else ""
        line = f"{stamp}  {status:<8} {seconds:7.1f}s  {before} -> {after}  {item.job.rel}{extra}\n"
        with (self.enhanced / LOG_NAME).open("a", encoding="utf-8") as handle:
            handle.write(line)

    def _write_failed_md(self) -> None:
        path = self.enhanced / FAILED_NAME
        if not self.failures:
            path.unlink(missing_ok=True)
            return
        rows = "\n".join(f"- `{rel}`: {reason}" for rel, reason in self.failures)
        path.write_text(f"# Archivos que fallaron\n\n{rows}\n", encoding="utf-8")

    def _remove_orphan_parts(self) -> None:
        for item in self.items:
            if self.journal.status(item.job.rel) != "done":
                _part_path(item.job.dst).unlink(missing_ok=True)

    @staticmethod
    def _discard_part(dst: Path) -> None:
        _part_path(dst).unlink(missing_ok=True)


def _facts(path: Path, info: MediaInfo) -> MediaFacts:
    size = path.stat().st_size
    bitrate = size * 8 / info.duration if info.duration else None
    return MediaFacts(info.width, info.height, size, bitrate)


def _facts_of_result(path: Path) -> MediaFacts | None:
    try:
        return _facts(path, probe(path))
    except (ProbeError, OSError):
        return None


def _part_path(dst: Path) -> Path:
    return dst.with_name(f"{dst.stem}.part{dst.suffix}")


def _size_text(path: Path) -> str:
    try:
        info = probe(path)
    except ProbeError:
        return "?"
    return f"{info.width}x{info.height}"


def _first_line(exc: Exception) -> str:
    lines = str(exc).strip().splitlines()
    return lines[0] if lines else type(exc).__name__
