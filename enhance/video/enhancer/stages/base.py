"""Stage contract shared by every processing step of the chain."""
from __future__ import annotations

import dataclasses
import re
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from enhance_shared import tools
from enhance_shared.debug import NullDebug
from enhance_shared.grading import Share
from enhance_shared.probe import MediaInfo
from enhancer import encode, stabilize
from enhancer.options import Options
from enhancer.stabilize import MotionStats

if TYPE_CHECKING:
    from enhancer.prefetch import Prefetch

FALLBACK_NOTE = "El codificador por hardware falló: se repite con CPU (libx265)."
_EXIT_CODE = re.compile(r"\(código (-?\d+)\)")


@dataclass(frozen=True)
class Progress:
    """One structured progress event; consumers (screen, log) compute speed from `done`."""

    step: str                                       # Spanish step name: "extraer cuadros", ...
    fraction: float | None                          # progress of the WHOLE stage, 0..1
    chunk: tuple[int, int] | None = None            # (number from 1, total chunks)
    chunk_span: tuple[float, float] | None = None   # (start, end) seconds of the chunk
    done: float | None = None                       # units done in this step
    total: float | None = None
    unit: str = "cuadros"                           # "cuadros" or "s" (video seconds, clean)
    note: str | None = None                         # one-off notices ("factor reducido a x2")
    reused: tuple[int, ...] = ()                    # chunks (from 1) kept from an earlier run
    motion: MotionStats | None = None               # stabilization result (carries no progress)


Report = Callable[[Progress], None]


class Trace(Protocol):
    """Receives every external command a stage runs."""

    def command(self, cmd: Sequence[str], seconds: float, code: int | None, tail: str) -> None:
        """`code` is None when the command was cancelled; `tail` is stderr tail on failure."""
        ...


class NullTrace:
    """Trace that records nothing (used without --log)."""

    def command(self, cmd: Sequence[str], seconds: float, code: int | None, tail: str) -> None:
        pass


@dataclass(frozen=True)
class StageContext:
    options: Options
    workdir: Path                 # persistent folder owned by this stage for this file
    cancel: threading.Event
    report: Report
    trace: Trace = field(default_factory=NullTrace)
    share: Share | None = None    # part of the filter this stage applies (None: no filter work)
    skip_stabilize: bool = False  # an earlier stage already stabilized the original video
    debug: NullDebug = field(default_factory=NullDebug)   # collector with --debug
    prefetch: Prefetch | None = None   # work done while the user chose the filter

    def run(self, cmd: Sequence[str | Path], on_line: Callable[[str], None] | None = None,
            cwd: Path | None = None) -> None:
        """Run a command with `cancel`, recording it in `trace` (the only door to tools)."""
        args = [str(c) for c in cmd]
        started = time.monotonic()
        code: int | None = 0
        tail = ""
        try:
            tools.run(cmd, cancel=self.cancel, on_line=on_line, cwd=cwd)
        except tools.Cancelled:
            code, tail = None, "cancelado"
            raise
        except tools.ToolFailed as exc:
            code, tail = _failure_details(str(exc))
            raise
        finally:
            self.trace.command(args, time.monotonic() - started, code, tail)

    def run_encode(self, build: Callable[[Options], Sequence[str | Path]],
                   on_line: Callable[[str], None] | None = None,
                   cwd: Path | None = None) -> None:
        """Run an encoding command built by `build(options)`; if the hardware encoder fails,
        say so and repeat it on the CPU (the rest of the run stays on the CPU too)."""
        try:
            self.run(build(self.options), on_line=on_line, cwd=cwd)
        except tools.ToolFailed:
            if encode.backend(self.options) != "hw":
                raise
            encode.mark_hw_failed()
            self.report(Progress("codificación", None, note=FALLBACK_NOTE))
            cpu = dataclasses.replace(self.options, encoder="cpu")
            self.run(build(cpu), on_line=on_line, cwd=cwd)


def report_stabilization(ctx: StageContext, selection: stabilize.Selection) -> None:
    """Send the result of the stabilization analysis, plus the notice of the zoom cap."""
    stats = selection.stats()
    ctx.report(Progress(stabilize.STEP_RESULT, None, motion=stats))
    warning = stabilize.cap_warning(stats)
    if warning:
        ctx.report(Progress(stabilize.STEP_RESULT, None, note=warning))


def _failure_details(message: str) -> tuple[int, str]:
    head, _, tail = message.partition("\n")
    match = _EXIT_CODE.search(head)
    return (int(match.group(1)) if match else 1), tail or head


class Stage(Protocol):
    name: str

    def skip_reason(self, info: MediaInfo, options: Options) -> str | None:
        """None: the stage processes this file; a Spanish text: it is skipped for that reason."""
        ...

    def output_suffix(self, info: MediaInfo) -> str: ...

    def weight(self, info: MediaInfo, options: Options) -> float:
        """Estimated relative cost (roughly seconds) of processing this file with these options."""
        ...

    def run(self, src: Path, dst: Path, info: MediaInfo, ctx: StageContext) -> None: ...
