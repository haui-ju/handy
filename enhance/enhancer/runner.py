"""Sequential batch runner: plans files, chains stages, writes outputs atomically."""
from __future__ import annotations

import os
import signal
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from rich.console import Console

from enhancer import tools, ui
from enhancer.discovery import OUTPUT_DIRNAME, Job, discover
from enhancer.options import Options
from enhancer.probe import MediaInfo, ProbeError, probe
from enhancer.stages import build_chain
from enhancer.stages.base import Report, Stage, StageContext
from enhancer.state import Journal
from enhancer.ui import UI, PlainLog, Summary

LOG_NAME = "enhance.log"
FAILED_NAME = "failed.md"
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
    return PlanItem(job, info, active, None, weight=sum(s.weight(info, options) for s in active))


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
) -> Summary:
    """Process everything under `input_path`. Raises ToolMissing/NotImplementedError early."""
    console = console or Console()
    chain = chain if chain is not None else build_chain(options)
    for name in REQUIRED_TOOLS:
        tools.find(name)
    items = plan_items(discover(input_path, output_root, chain), chain, options)
    if options.dry_run:
        ui.render_plan(console, [(i, estimate_size(i, options)) for i in items])
        return Summary(done=0, skipped=0, failed=0, cancelled=False, elapsed=0.0, log_path=None)
    if not items:
        console.print("No hay nada que procesar: la entrada no contiene fotos ni videos.")
        return Summary(0, 0, 0, False, 0.0, None)
    cancel = cancel or threading.Event()
    journal = Journal(output_root, options.fingerprint())
    if journal.warning:
        console.print(f"[yellow]{journal.warning}[/yellow]")
    screen = screen or (ui.LiveScreen(console, len(items)) if console.is_terminal
                        else PlainLog(console))
    with _sigint_cancels(cancel, screen):
        return _Batch(items, options, journal, screen, cancel, output_root).run()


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
                 screen: UI, cancel: threading.Event, output_root: Path) -> None:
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
        finally:
            self._write_failed_md()
            summary = Summary(**self.counts, cancelled=cancelled,
                              elapsed=time.monotonic() - self.started,
                              log_path=self.enhanced / LOG_NAME)
            self.screen.close(summary)
        return summary

    def _process(self, item: PlanItem) -> bool:
        """Handle one file; return False if the run was cancelled."""
        rel = item.job.rel
        if not item.runs:
            self._finish(item, "failed" if item.failed else "skipped", item.skip or "")
            return True
        if self.journal.status(rel) == "done" and item.job.dst.exists():
            self._finish(item, "skipped", "ya estaba hecho", log=False)
            return True
        self.screen.start_file(rel)
        started = time.monotonic()
        try:
            self._run_chain(item)
        except tools.Cancelled:
            self._discard_part(item.job.dst)
            self.screen.finish_file(rel, "cancelled", "")
            return False
        except Exception as exc:
            if isinstance(exc, tools.ToolMissing):
                raise
            self._discard_part(item.job.dst)
            self._finish(item, "failed", _first_line(exc))
            return True
        self.done_weight += item.weight
        self.eta.record(item.weight, time.monotonic() - started)
        self._finish(item, "done", "", seconds=time.monotonic() - started)
        return True

    def _run_chain(self, item: PlanItem) -> None:
        job, current, info = item.job, item.job.src, item.info
        assert info is not None
        last = len(item.stages) - 1
        for index, stage in enumerate(item.stages):
            target = (_part_path(job.dst) if index == last
                      else self._intermediate(job, index, stage, info))
            target.parent.mkdir(parents=True, exist_ok=True)
            ctx = StageContext(self.options, self.journal.workdir(job.rel, stage.name),
                               self.cancel, self._reporter(item))
            stage.run(current, target, info, ctx)
            current = target
            if index < last:
                info = probe(current)
        os.replace(current, job.dst)
        st = job.src.stat()
        os.utime(job.dst, ns=(st.st_atime_ns, st.st_mtime_ns))
        self.journal.mark(job.rel, "done")
        self.journal.clear_work(job.rel)

    def _intermediate(self, job: Job, index: int, stage: Stage, info: MediaInfo) -> Path:
        return self.journal.workdir(job.rel, "chain") / f"inter_{index}{stage.output_suffix(info)}"

    def _reporter(self, item: PlanItem) -> Report:
        def report(label: str, fraction: float | None) -> None:
            self.screen.report(item.job.rel, label, fraction)
            active = (fraction or 0.0) * item.weight
            progress = (self.done_weight + active) / self.total_weight
            pending = max(0.0, self.total_weight - self.done_weight - active)
            self.screen.progress(min(1.0, progress), self.eta.remaining(pending))
        return report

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
