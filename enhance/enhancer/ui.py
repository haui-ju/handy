"""Terminal presentation: live rich screen, plain log for pipes, and the dry-run plan table."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from rich.console import Console, Group
from rich.live import Live
from rich.progress_bar import ProgressBar
from rich.spinner import Spinner
from rich.table import Table
from rich.text import Text

if TYPE_CHECKING:
    from enhancer.runner import PlanItem

ACCENT, GOOD, WARN, BAD, SOFT = "cyan", "green", "yellow", "red", "grey70"
WIDTH = 100
RECENT_ROWS = 10
ICONS = {"done": ("✔", GOOD), "skipped": ("↷", WARN), "failed": ("✘", BAD),
         "cancelled": ("■", WARN)}
LABELS = {"done": "listo", "skipped": "saltado", "failed": "falló", "cancelled": "detenido"}


@dataclass(frozen=True)
class Summary:
    done: int
    skipped: int
    failed: int
    cancelled: bool
    elapsed: float
    log_path: Path | None


class UI(Protocol):
    """Minimal surface the runner talks to; tests use a no-op implementation."""

    def start_file(self, name: str) -> None: ...
    def report(self, name: str, label: str, fraction: float | None) -> None: ...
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


def summary_lines(summary: Summary) -> list[tuple[str, str, str]]:
    """(icon, label, value) rows shared by both screens."""
    title = "Detenido: avance guardado" if summary.cancelled else "Terminado"
    rows = [("", title, ""), ("✔", "hechos", str(summary.done)),
            ("↷", "saltados", str(summary.skipped)), ("✘", "fallidos", str(summary.failed)),
            ("⏱", "tiempo total", clock(summary.elapsed))]
    if summary.log_path:
        rows.append(("", "registro", str(summary.log_path)))
    if summary.failed:
        rows.append(("", "detalle de fallos", "failed.md (junto al registro)"))
    return rows


class PlainLog:
    """One simple text line per event; no control codes (used when stdout is not a terminal)."""

    def __init__(self, console: Console) -> None:
        self.console = console

    def _say(self, text: str) -> None:
        self.console.print(Text(text), highlight=False, soft_wrap=True)

    def start_file(self, name: str) -> None:
        self._say(f"inicio: {name}")

    def report(self, name: str, label: str, fraction: float | None) -> None:
        pass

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


class LiveScreen:
    """Live rich dashboard: PROGRESO, LISTOS, FALTAN, TIEMPO, bar, EN PROCESO and recent results."""

    def __init__(self, console: Console, total: int) -> None:
        self.console = console
        self.total = total
        self.counts = {"done": 0, "skipped": 0, "failed": 0}
        self.fraction = 0.0
        self.eta: float | None = None
        self.active: dict[str, tuple[str, float | None]] = {}
        self.recent: deque[tuple[str, str, str]] = deque(maxlen=RECENT_ROWS)
        self.message = "Ctrl+C guarda el avance; repite el comando para continuar."
        self._spinner = Spinner("dots", style=f"bold {ACCENT}")
        self._live = Live(get_renderable=self.render, console=console, refresh_per_second=8,
                          transient=False)

    def start_file(self, name: str) -> None:
        self._ensure_started()
        self.active[name] = ("preparando", None)

    def report(self, name: str, label: str, fraction: float | None) -> None:
        self.active[name] = (label, fraction)

    def progress(self, fraction: float, eta_seconds: float | None) -> None:
        self.fraction, self.eta = fraction, eta_seconds

    def finish_file(self, name: str, status: str, detail: str) -> None:
        self._ensure_started()
        self.active.pop(name, None)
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
                 Text("EN PROCESO", f"bold {SOFT}"), self._active_table(),
                 Text(), Text("COMPLETADOS", f"bold {SOFT}"), self._recent_table(),
                 Text(), Text(self.message, SOFT)]
        return Group(*parts)

    def _active_table(self) -> Table:
        table = Table.grid(expand=True, padding=(0, 1))
        table.add_column(width=2)
        table.add_column(ratio=1, no_wrap=True, overflow="ellipsis")
        table.add_column(justify="right", no_wrap=True)
        for name, (label, fraction) in self.active.items():
            tail = Text(label, SOFT)
            if fraction is not None:
                tail.append(f"  {fraction:>4.0%}", f"bold {ACCENT}")
            table.add_row(self._spinner, Text(name, "bold"), tail)
        return table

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
        console.print("No hay nada que procesar: la entrada no contiene fotos ni videos.")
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
