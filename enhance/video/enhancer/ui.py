"""Terminal presentation: live rich screen, plain log for pipes, and the dry-run plan table."""
from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from rich.console import Console, Group
from rich.live import Live
from rich.progress_bar import ProgressBar
from rich.spinner import Spinner
from rich.table import Table
from rich.text import Text

from enhancer.frames import STEP_CONCAT
from enhancer.runlog import format_bytes
from enhancer.stages.base import Progress

if TYPE_CHECKING:
    from enhancer.runner import PlanItem

ACCENT, GOOD, WARN, BAD, SOFT = "cyan", "green", "yellow", "red", "grey70"
WIDTH = 100
RECENT_ROWS = 10
SPEED_WINDOW = 10.0          # seconds of recent progress used to compute the speed
MIN_SPEED_SPAN = 1.0         # seconds of data needed before showing a speed
CALCULATING = "calculando…"
ICONS = {"done": ("✔", GOOD), "skipped": ("↷", WARN), "failed": ("✘", BAD),
         "cancelled": ("■", WARN)}
LABELS = {"done": "listo", "skipped": "saltado", "failed": "falló", "cancelled": "detenido"}


@dataclass(frozen=True)
class FileReport:
    """Everything the final summary says about one file."""

    name: str
    status: str                                   # "done", "skipped", "failed", "cancelled"
    detail: str = ""
    mode: str = ""                                # "ai · realesr-animevideov3 x2"
    device: str = ""
    filter: str = ""
    before: str = ""                              # "480x864"
    after: str = ""
    size_before: int | None = None                # bytes
    size_after: int | None = None
    bitrate_before: float | None = None           # bits per second
    bitrate_after: float | None = None
    seconds: float = 0.0
    steps: dict[str, float] = field(default_factory=dict)    # kind of step -> seconds
    estimated: float = 0.0
    reused: str = ""                              # "1–2" chunks kept from an earlier run
    stabilization: str = ""                       # "normal · zoom 6,2 %, movimiento ..."
    result_path: Path | None = None
    log_path: Path | None = None


@dataclass(frozen=True)
class Summary:
    done: int
    skipped: int
    failed: int
    cancelled: bool
    elapsed: float                    # whole run, previews included, choosing time excluded
    log_path: Path | None
    files: tuple[FileReport, ...] = ()
    preview_seconds: float = 0.0      # generating the filter previews (inside `elapsed`)
    choose_seconds: float = 0.0       # time the user spent choosing (not in `elapsed`)


@dataclass(frozen=True)
class FileMeta:
    """What the detailed panel shows about the file in process."""

    before: str = ""                       # "640x360"
    after: str = ""                        # "1280x720"
    mode: str = ""                         # "ai · realesr-animevideov3 x2"
    device: str = ""                       # "GPU (Vulkan)" or "CPU"
    frames: int | None = None              # frames of the original (videos)
    steps: tuple[str, ...] = field(default_factory=tuple)   # expected steps of a chunk


class UI(Protocol):
    """Minimal surface the runner talks to; tests use a no-op implementation."""

    def start_file(self, name: str, meta: FileMeta | None = None) -> None: ...
    def report(self, name: str, progress: Progress) -> None: ...
    def progress(self, fraction: float, eta_seconds: float | None) -> None: ...
    def finish_file(self, name: str, status: str, detail: str) -> None: ...
    def notice(self, text: str) -> None: ...
    def close(self, summary: Summary) -> None: ...


def clock(seconds: float | None) -> str:
    """Compact duration: 45s, 12m, 1h05."""
    if seconds is None:
        return "-"
    if seconds < 60:
        return f"{max(0, round(seconds))}s"
    minutes = max(1, round(seconds / 60))
    return f"{minutes // 60}h{minutes % 60:02d}" if minutes >= 60 else f"{minutes}m"


class SpeedMeter:
    """Units per second over a moving window of (arrival time, done) samples."""

    def __init__(self, window: float = SPEED_WINDOW) -> None:
        self.window = window
        self._samples: deque[tuple[float, float]] = deque()

    def add(self, done: float, now: float) -> None:
        self._samples.append((now, done))
        while len(self._samples) > 1 and self._samples[0][0] < now - self.window:
            self._samples.popleft()

    def rate(self) -> float | None:
        """None until the window holds enough time and some progress."""
        if len(self._samples) < 2:
            return None
        (t0, d0), (t1, d1) = self._samples[0], self._samples[-1]
        if t1 - t0 < MIN_SPEED_SPAN or d1 <= d0:
            return None
        return (d1 - d0) / (t1 - t0)

    def remaining(self, done: float, total: float) -> float | None:
        rate = self.rate()
        return max(0.0, total - done) / rate if rate else None


def decimal(value: float) -> str:
    """One decimal with a Spanish comma: 1,8."""
    return f"{value:.1f}".replace(".", ",")


def speed_text(rate: float | None, unit: str) -> str:
    if rate is None:
        return CALCULATING
    if unit == "s":
        return f"{decimal(rate)}× tiempo real"
    return f"{decimal(rate)} cuadros/s"


def span_clock(seconds: float) -> str:
    """Position inside a video: 0:10, 1:05:00."""
    whole = int(seconds)
    hours, rest = divmod(whole, 3600)
    return f"{hours}:{rest // 60:02d}:{rest % 60:02d}" if hours else f"{rest // 60}:{rest % 60:02d}"


def remaining_text(seconds: float | None) -> str:
    return CALCULATING if seconds is None else clock(seconds)


def precise(seconds: float) -> str:
    """Exact duration for the final summary: 45 s, 2m08s, 1h05m12s."""
    whole = max(0, round(seconds))
    hours, rest = divmod(whole, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}h{minutes:02d}m{secs:02d}s"
    return f"{minutes}m{secs:02d}s" if minutes else f"{secs} s"


def _size(value: int | None) -> str:
    return "?" if value is None else format_bytes(value)


def _mbps(bits: float | None) -> str:
    return "?" if bits is None else f"{bits / 1e6:.2f}"


def file_lines(report: FileReport) -> list[tuple[str, str]]:
    """(label, value) rows of one file in the final summary."""
    rows = [("", f"{ICONS.get(report.status, ('•', SOFT))[0]} {report.name}"
                 + (f" ({report.detail})" if report.detail else ""))]
    if report.status != "done":
        return rows
    mode = f"{report.mode} · {report.device}" if report.device else report.mode
    rows += [("Modo", mode or "-"), ("Filtro", report.filter or "ninguno"),
             ("Resolución", f"{report.before} → {report.after}"),
             ("Tamaño", f"{_size(report.size_before)} → {_size(report.size_after)}"
                        f" · bitrate {_mbps(report.bitrate_before)} → "
                        f"{_mbps(report.bitrate_after)} Mb/s")]
    time_text = precise(report.seconds)
    if report.estimated > 0:
        time_text += (f" (estimado {precise(report.estimated)} · real/estimado "
                      f"{report.seconds / report.estimated:.2f})")
    rows.append(("Tiempo", time_text))
    whole = sum(report.steps.values()) or 1.0
    for kind, seconds in sorted(report.steps.items(), key=lambda item: -item[1]):
        rows.append(("", f"  {kind:<10} {precise(seconds):>8}  {seconds / whole * 100:3.0f} %"))
    if report.stabilization:
        rows.append(("Estabilización", report.stabilization))
    if report.reused:
        rows.append(("Tramos", f"{report.reused} reutilizados de una corrida anterior"))
    if report.result_path:
        rows.append(("Resultado", str(report.result_path)))
    if report.log_path:
        rows.append(("Registro", str(report.log_path)))
    return rows


def table_lines(files: tuple[FileReport, ...]) -> list[str]:
    """Compact table for several files: state, file, resolution and time."""
    width = min(40, max(len(f.name) for f in files))
    lines = [f"{'estado':<8} {'archivo':<{width}}  {'resolución':<22} tiempo"]
    for report in files:
        name = report.name if len(report.name) <= width else "…" + report.name[-(width - 1):]
        resolution = (f"{report.before} → {report.after}" if report.status == "done"
                      else report.before)
        seconds = precise(report.seconds) if report.status == "done" else "-"
        lines.append(f"{LABELS.get(report.status, report.status):<8} {name:<{width}}  "
                     f"{resolution:<22} {seconds}")
    return lines


def report_rows(summary: Summary) -> list[tuple[str, str]]:
    """The detailed part of the final summary (one file: its block; several: table + totals)."""
    files = tuple(f for f in summary.files if f.status != "skipped" or len(summary.files) > 1)
    if len(files) == 1:
        return file_lines(files[0])
    rows: list[tuple[str, str]] = [("", line) for line in table_lines(files)] if files else []
    shown = [f for f in files if f.status == "done"]
    if shown:
        before = sum(f.size_before or 0 for f in shown)
        after = sum(f.size_after or 0 for f in shown)
        rows.append(("Tamaño", f"{format_bytes(before)} → {format_bytes(after)}"))
        rows.append(("Tiempo", f"{precise(sum(f.seconds for f in shown))} procesando"))
    return rows


def summary_lines(summary: Summary) -> list[tuple[str, str, str]]:
    """(icon, label, value) rows shared by both screens."""
    title = "Detenido: avance guardado" if summary.cancelled else "Terminado"
    rows = [("", title, ""), ("✔", "hechos", str(summary.done)),
            ("↷", "saltados", str(summary.skipped)), ("✘", "fallidos", str(summary.failed)),
            ("⏱", "tiempo total", precise(summary.elapsed))]
    if summary.preview_seconds:
        rows.append(("", "  vistas previas", precise(summary.preview_seconds)))
    if summary.choose_seconds:
        rows.append(("", "elección del filtro (aparte)", precise(summary.choose_seconds)))
    if summary.log_path:
        rows.append(("", "registro", str(summary.log_path)))
    if summary.failed:
        rows.append(("", "detalle de fallos", "failed.md (junto al registro)"))
    return rows


class PlainLog:
    """One simple text line per event; no control codes (used when stdout is not a terminal)."""

    def __init__(self, console: Console) -> None:
        self.console = console
        self._last: tuple | None = None       # (chunk, step) of the last printed line

    def _say(self, text: str) -> None:
        self.console.print(Text(text), highlight=False, soft_wrap=True)

    def start_file(self, name: str, meta: FileMeta | None = None) -> None:
        self._last = None
        self._say(f"inicio: {name}")

    def report(self, name: str, progress: Progress) -> None:
        """One line per change of (chunk, step), never one per frame."""
        if progress.note:
            self._say(progress.note)
            return
        key = (progress.chunk, progress.step)
        if key == self._last:
            return
        self._last = key
        self._say(self._step_line(progress))

    @staticmethod
    def _step_line(progress: Progress) -> str:
        prefix = f"tramo {progress.chunk[0]}/{progress.chunk[1]} · " if progress.chunk else ""
        suffix = f" · {progress.total:.0f} {progress.unit}" if progress.total else ""
        return f"{prefix}{progress.step}{suffix}"

    def progress(self, fraction: float, eta_seconds: float | None) -> None:
        pass

    def finish_file(self, name: str, status: str, detail: str) -> None:
        suffix = f" ({detail})" if detail else ""
        self._say(f"{LABELS.get(status, status)}: {name}{suffix}")

    def notice(self, text: str) -> None:
        self._say(text)

    def close(self, summary: Summary) -> None:
        for _icon, label, value in summary_lines(summary):
            self._say(f"{label}: {value}" if value else label)
        for label, value in report_rows(summary):
            self._say(f"{label}: {value}" if label else value)


@dataclass
class _Step:
    """One step of the current chunk as the panel shows it."""

    name: str
    done: float | None = None
    total: float | None = None
    unit: str = "cuadros"
    finished: bool = False


class FileView:
    """Everything the detailed panel knows about the file in process."""

    def __init__(self, meta: FileMeta, clock: Callable[[], float]) -> None:
        self.meta = meta
        self.clock = clock
        self.last: Progress | None = None
        self.steps: dict[str, _Step] = {s: _Step(s) for s in meta.steps}
        self.meter = SpeedMeter()
        self.current: str | None = None

    def update(self, progress: Progress) -> None:
        if progress.note:
            return
        progress = self._with_chunk(progress)
        if self._starts_new_cycle(progress):
            self.steps = {s: _Step(s) for s in self.meta.steps}
            self.current = None
        if progress.step != self.current:
            self._enter(progress.step)
        step = self.steps.setdefault(progress.step, _Step(progress.step))
        step.done, step.total, step.unit = progress.done, progress.total, progress.unit
        if progress.done is not None:
            self.meter.add(progress.done, self.clock())
        self.last = progress

    def _with_chunk(self, progress: Progress) -> Progress:
        """The closing step (join) belongs to the last chunk shown."""
        if progress.chunk is None and self.last is not None and self.last.chunk is not None:
            return replace(progress, chunk=self.last.chunk, chunk_span=self.last.chunk_span)
        return progress

    def _starts_new_cycle(self, progress: Progress) -> bool:
        if progress.chunk and self.last and progress.chunk != self.last.chunk \
                and self.last.chunk is not None:
            return True
        known = self.steps.get(progress.step)
        return bool(known and known.finished and progress.step != self.current
                    and progress.chunk is not None)

    def _enter(self, name: str) -> None:
        if self.current in self.steps:
            self.steps[self.current].finished = True
        self.current = name
        self.meter = SpeedMeter()
        if name in self.steps:
            self.steps[name].finished = False


class LiveScreen:
    """Live rich dashboard: PROGRESO, LISTOS, FALTAN, TIEMPO, bar, EN PROCESO and recent results."""

    def __init__(self, console: Console, total: int,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.console = console
        self.total = total
        self.clock = clock
        self.counts = {"done": 0, "skipped": 0, "failed": 0}
        self.fraction = 0.0
        self.eta: float | None = None
        self.active: dict[str, tuple[str, float | None]] = {}
        self.views: dict[str, FileView] = {}
        self.recent: deque[tuple[str, str, str]] = deque(maxlen=RECENT_ROWS)
        self.message = "Ctrl+C guarda el avance; repite el comando para continuar."
        self._spinner = Spinner("dots", style=f"bold {ACCENT}")
        self._live = Live(get_renderable=self.render, console=console, refresh_per_second=8,
                          transient=False)

    def start_file(self, name: str, meta: FileMeta | None = None) -> None:
        self._ensure_started()
        self.active[name] = ("preparando", None)
        self.views[name] = FileView(meta or FileMeta(), self.clock)

    def report(self, name: str, progress: Progress) -> None:
        self.active[name] = (progress.step, progress.fraction)
        if progress.note:
            self.message = progress.note
        if name in self.views:
            self.views[name].update(progress)

    def progress(self, fraction: float, eta_seconds: float | None) -> None:
        self.fraction, self.eta = fraction, eta_seconds

    def finish_file(self, name: str, status: str, detail: str) -> None:
        self._ensure_started()
        self.active.pop(name, None)
        self.views.pop(name, None)
        if status in self.counts:
            self.counts[status] += 1
        self.recent.appendleft((status, name, detail))
        if status in ("done", "skipped", "failed"):
            finished = sum(self.counts.values())
            self.fraction = max(self.fraction, finished / self.total if self.total else 1.0)

    def notice(self, text: str) -> None:
        self.message = text

    def close(self, summary: Summary) -> None:
        self._live.stop()
        self.console.print()
        for icon, label, value in summary_lines(summary):
            self.console.print(Text(f"  {icon} {label}  {value}".rstrip(), style=f"bold {ACCENT}"))
        rows = report_rows(summary)
        if rows:
            self.console.print()
        for label, value in rows:
            line = Text("  ")
            line.append(f"{label:<11}" if label else "", style=f"bold {SOFT}")
            line.append(value)
            self.console.print(line, highlight=False, soft_wrap=True)
        self.console.print()

    def _ensure_started(self) -> None:
        if not self._live.is_started:
            self._live.start()

    def render(self) -> Group:
        width = max(40, min(self.console.width, WIDTH)) - 4
        finished = sum(self.counts.values())
        stats = Table.grid(expand=True, padding=(0, 1))
        for _ in range(4):
            stats.add_column(no_wrap=True)
        stats.add_row(
            Text(f"{int(self.fraction * 100)}%", f"bold {ACCENT}"),
            Text(str(self.counts["done"]), f"bold {GOOD}"),
            Text(str(max(0, self.total - finished)), "bold white"),
            Text(clock(self.eta), f"bold {WARN}"))
        captions = ("PROGRESO", "LISTOS", "FALTAN", "TIEMPO")
        stats.add_row(*(Text(t, f"bold {SOFT}") for t in captions))
        bar = ProgressBar(total=1, completed=self.fraction, width=width, complete_style=ACCENT,
                          finished_style=GOOD)
        parts = [Text("enhance", f"bold {ACCENT}"), Text(), stats, Text(), bar, Text(),
                 Text("EN PROCESO", f"bold {SOFT}"), *self._active_parts(),
                 Text(), Text("COMPLETADOS", f"bold {SOFT}"), self._recent_table(),
                 Text(), Text(self.message, SOFT)]
        return Group(*parts)

    def _active_parts(self) -> list[Table | Text]:
        parts: list[Table | Text] = []
        for name, (label, fraction) in self.active.items():
            view = self.views.get(name)
            if view is not None and view.last is not None and view.last.step:
                parts.append(self._detail_panel(name, view, fraction))
            else:
                parts.append(self._simple_row(name, label, fraction))
        return parts

    def _simple_row(self, name: str, label: str, fraction: float | None) -> Table:
        table = Table.grid(expand=True, padding=(0, 1))
        table.add_column(width=2)
        table.add_column(ratio=1, no_wrap=True, overflow="ellipsis")
        table.add_column(justify="right", no_wrap=True)
        tail = Text(label, SOFT)
        if fraction is not None:
            tail.append(f"  {fraction:>4.0%}", f"bold {ACCENT}")
        table.add_row(self._spinner, Text(name, "bold"), tail)
        return table

    def _detail_panel(self, name: str, view: FileView, fraction: float | None) -> Table:
        grid = Table.grid(expand=True, padding=(0, 1))
        grid.add_column(width=2)
        grid.add_column(ratio=1, no_wrap=True, overflow="ellipsis")
        grid.add_column(justify="right", no_wrap=True)
        pct = f"{fraction:>4.0%}" if fraction is not None else ""
        grid.add_row(self._spinner, Text(name, "bold"), Text(pct, f"bold {ACCENT}"))
        meta = view.meta
        if meta.before:
            grid.add_row("", Text(f"Resolución  {meta.before} → {meta.after}"), "")
        if meta.mode:
            grid.add_row("", Text(f"Modo        {meta.mode} · {meta.device}"), "")
        last = view.last
        assert last is not None
        if last.chunk:
            grid.add_row("", Text(self._chunk_title(last), f"bold {ACCENT}"), "")
        for step in view.steps.values():
            icon, text = self._step_row(step, view)
            grid.add_row(icon, text, "")
        if last.chunk:
            grid.add_row("", Text(self._global_line(view), SOFT), "")
        return grid

    @staticmethod
    def _chunk_title(last: Progress) -> str:
        assert last.chunk is not None
        title = f"Tramo {last.chunk[0]} de {last.chunk[1]}"
        if last.chunk_span:
            title += f" ({span_clock(last.chunk_span[0])} – {span_clock(last.chunk_span[1])})"
        return title

    def _step_row(self, step: _Step, view: FileView) -> tuple[Text | Spinner, Text]:
        if step.finished:
            extra = f"  {step.total:.0f} {step.unit}" if step.total else ""
            return Text("✔", f"bold {GOOD}"), Text(f"{step.name}{extra}", SOFT)
        if step.name != view.current:
            return Text("·", SOFT), Text(step.name, SOFT)
        return self._spinner, Text(self._current_text(step, view), "bold")

    @staticmethod
    def _current_text(step: _Step, view: FileView) -> str:
        if step.done is None or not step.total:
            return step.name
        rate = view.meter.rate()
        left = view.meter.remaining(step.done, step.total)
        if step.unit == "s":
            progress = f"{step.done:.0f} s / {step.total:.0f} s"
        else:
            progress = f"cuadro {step.done:.0f} / {step.total:.0f}"
        return (f"{step.name}  {progress} · {speed_text(rate, step.unit)}"
                f" · quedan {remaining_text(left)}")

    @staticmethod
    def _global_line(view: FileView) -> str:
        last = view.last
        assert last is not None and last.chunk is not None
        number, count = last.chunk
        finished = count if last.step == STEP_CONCAT else number - 1
        text = f"Global  tramos {finished} de {count} hechos"
        if view.meta.frames and last.fraction is not None:
            seen = min(view.meta.frames, round(view.meta.frames * last.fraction))
            text += f" · cuadros {seen} / {view.meta.frames}"
        return text

    def _recent_table(self) -> Table | Text:
        if not self.recent:
            return Text("todavía ninguno", SOFT)
        table = Table.grid(expand=True, padding=(0, 1))
        table.add_column(width=2)
        table.add_column(ratio=1, no_wrap=True, overflow="ellipsis")
        table.add_column(justify="right", no_wrap=True, overflow="ellipsis", max_width=40)
        for status, name, detail in self.recent:
            icon, color = ICONS.get(status, ("•", SOFT))
            table.add_row(Text(icon, f"bold {color}"), Text(name),
                          Text(detail or LABELS.get(status, status), color))
        return table


def render_plan(console: Console, rows: list[tuple[PlanItem, tuple[int, int] | None]]) -> None:
    """Dry-run table: file, resolution before -> after, estimated time or skip reason."""
    if not rows:
        console.print("No hay nada que procesar: no hay videos en la entrada "
                      "(las subcarpetas se ignoran).")
        return
    table = Table(title="Plan (--dry-run: no se escribe nada)", title_justify="left")
    table.add_column("Archivo", overflow="fold")
    table.add_column("Resolución", no_wrap=True)
    table.add_column("Tiempo estimado", justify="right", no_wrap=True)
    total = 0.0
    for item, size in rows:
        before = f"{item.info.width}x{item.info.height}" if item.info else "?"
        if item.runs and size:
            total += item.weight
            table.add_row(item.job.rel, f"{before} → {size[0]}x{size[1]}", clock(item.weight))
        else:
            table.add_row(item.job.rel, before, Text(f"saltado: {item.skip}", style=WARN))
    console.print(table)
    console.print(f"Tiempo total estimado: {clock(total)}")
