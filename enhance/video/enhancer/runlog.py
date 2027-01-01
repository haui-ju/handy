"""Detailed per-file log (`--log`): environment, step/command timeline and a final summary.

`RunLog` is both a `Trace` (receives every external command) and a consumer of `Progress`
events. It writes plain text, flushing each line so nothing is lost if the run is cut.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TextIO

from enhance_shared import grading, tools
from enhance_shared.probe import MediaInfo
from enhancer import doctor, encode, stabilize
from enhancer.options import Options
from enhancer.stages import interpolate, upscale
from enhancer.stages.base import Progress

RESUME_MARK = "── reanudación ──"
SUMMARY_MARK = "── resumen ──"
OTHER = "otros"
STEP_KINDS: dict[str, str] = {
    "extraer cuadros": "extraer",
    "orientar imagen": "extraer",
    "escalar con IA": "IA",
    "cargando modelo IA": "modelo",
    "interpolar cuadros": "IA",
    "armar tramo": "codificar",
    "unir tramos y audio": "unir",
    "analizando movimiento": "analizar",
    "limpiando": "limpiar",
    "midiendo color": "medir",
    "aplicando filtro": "filtro",
}
FRAME_KINDS = ("IA",)


@dataclass(frozen=True)
class MediaFacts:
    """Before/after facts of a file shown in the summary."""

    width: int
    height: int
    size_bytes: int
    bitrate: float | None = None      # bits per second


@dataclass(frozen=True)
class Outcome:
    """What the runner knows when a file ends."""

    status: str                       # "listo", "falló", "detenido"
    detail: str
    estimated: float                  # seconds estimated before starting
    peak_disk: int                    # bytes
    before: MediaFacts | None
    after: MediaFacts | None
    frames: int | None = None         # frames of the original
    duration: float | None = None     # video seconds
    stabilization: stabilize.MotionStats | None = None


@dataclass
class _Open:
    """The step currently running."""

    key: tuple
    progress: Progress
    started: float
    wall: str
    done: float = 0.0


def step_kind(step: str) -> str:
    return STEP_KINDS.get(step, OTHER)


def format_bytes(value: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value} B"


def format_bitrate(bits: float | None) -> str:
    return "?" if bits is None else f"{bits / 1e6:.2f} Mb/s"


def facts_text(facts: MediaFacts | None) -> str:
    if facts is None:
        return "-"
    return (f"{facts.width}x{facts.height} · {format_bytes(facts.size_bytes)} · "
            f"{format_bitrate(facts.bitrate)}")


class StepTimer:
    """Seconds per kind of step, measured from progress events (works without `--log`)."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._key: tuple | None = None
        self._kind = OTHER
        self._since = 0.0
        self.kinds: dict[str, float] = {}

    def progress(self, event: Progress) -> None:
        if event.note:
            return
        key = (event.chunk, event.step)
        if key == self._key:
            return
        self._close()
        self._key, self._kind, self._since = key, step_kind(event.step), self._clock()

    def _close(self) -> None:
        if self._key is not None:
            self.kinds[self._kind] = self.kinds.get(self._kind, 0.0) + self._clock() - self._since
            self._key = None

    def result(self, total: float) -> dict[str, float]:
        """Seconds per kind; whatever the steps do not cover is reported as `otros`."""
        self._close()
        kinds = dict(self.kinds)
        rest = total - sum(kinds.values())
        if rest > 0.05 * max(total, 1.0) or not kinds:
            kinds[OTHER] = kinds.get(OTHER, 0.0) + max(0.0, rest)
        return kinds


class RunLog:
    """Append-only text log of one file's processing."""

    def __init__(self, path: Path, *, clock: Callable[[], float] = time.monotonic,
                 wall: Callable[[], datetime] = datetime.now) -> None:
        self.path = path
        self._clock, self._wall = clock, wall
        self._file: TextIO | None = None
        self._open: _Open | None = None
        self._started = clock()
        self._kinds: dict[str, float] = {}
        self._frames: dict[str, float] = {}
        self._motion: stabilize.MotionStats | None = None

    # --- file handling -----------------------------------------------------
    def begin(self, header: Sequence[str], *, resumed: bool = False) -> None:
        """Open the log and write the header; a resumed run appends under a marker."""
        append = resumed and self.path.exists() and self.path.stat().st_size > 0
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._file = self.path.open("a" if append else "w", encoding="utf-8")
        self._started = self._clock()
        if append:
            self._line("")
        if resumed:
            # Always marked: the earlier run may not have had a log (no `--log`, or deleted).
            note = "" if append else " (la corrida anterior no dejó registro)"
            self._line(f"{RESUME_MARK} {self._wall():%Y-%m-%d %H:%M:%S}{note}")
        for line in header:
            self._line(line)
        self._line("")
        self._line("── línea de tiempo ──")

    def close(self) -> None:
        if self._file is not None:
            self._file.close()
            self._file = None

    def _line(self, text: str) -> None:
        if self._file is None:
            return
        self._file.write(text + "\n")
        self._file.flush()

    def _stamp(self) -> str:
        return f"[{self._now_text()}]"

    def _now_text(self) -> str:
        return f"{self._wall():%H:%M:%S}"

    # --- Trace -------------------------------------------------------------
    def command(self, cmd: Sequence[str], seconds: float, code: int | None, tail: str) -> None:
        outcome = "cancelado" if code is None else f"código {code}"
        self._line(f"{self._stamp()}   $ {' '.join(cmd)}  ({seconds:.1f} s, {outcome})")
        if code and tail:
            for line in tail.splitlines():
                self._line(f"             | {line}")

    # --- Progress ----------------------------------------------------------
    def progress(self, event: Progress) -> None:
        if event.motion is not None:
            self._motion = event.motion
            return
        if event.note:
            self._line(f"{self._stamp()} aviso: {event.note}")
            return
        key = (event.chunk, event.step)
        if self._open is None or self._open.key != key:
            self._end_step()
            self._open = _Open(key, event, self._clock(), self._now_text())
        if event.done is not None:
            self._open.done = event.done
        self._open.progress = event

    def _end_step(self) -> None:
        step = self._open
        if step is None:
            return
        self._open = None
        seconds = self._clock() - step.started
        event = step.progress
        kind = step_kind(event.step)
        self._kinds[kind] = self._kinds.get(kind, 0.0) + seconds
        units = step.done if step.done else (event.total or 0.0)
        if units and event.unit == "cuadros":
            self._frames[kind] = self._frames.get(kind, 0.0) + units
        self._line(f"{self._stamp()} {self._step_line(step, seconds, units)}")

    @staticmethod
    def _step_line(step: _Open, seconds: float, units: float) -> str:
        event = step.progress
        where = ""
        if event.chunk:
            where = f"tramo {event.chunk[0]}/{event.chunk[1]}"
            if event.chunk_span:
                where += f" ({_clock(event.chunk_span[0])}–{_clock(event.chunk_span[1])})"
            where += " · "
        text = f"{where}{event.step} · {seconds:.1f} s (inicio {step.wall})"
        if units:
            rate = units / seconds if seconds > 0 else 0.0
            text += f" · {units:.0f} {event.unit}"
            text += (f" · {rate:.2f} × tiempo real" if event.unit == "s"
                     else f" · {rate:.2f} cuadros/s")
        return text

    # --- end of the file ---------------------------------------------------
    def finish(self, outcome: Outcome) -> None:
        """Close the running step and write the summary (also for failures and cancellations)."""
        self._end_step()
        total = self._clock() - self._started
        self._line("")
        self._line(f"{SUMMARY_MARK}")
        self._line(f"resultado: {outcome.status}" + (f" · {outcome.detail}" if outcome.detail
                                                      else ""))
        self._line(f"tiempo total: {total:.1f} s ({_clock(total)})")
        for line in self._breakdown(total):
            self._line(line)
        for line in self._speeds(total, outcome):
            self._line(line)
        if outcome.estimated > 0:
            self._line(f"estimado: {outcome.estimated:.0f} s · real: {total:.0f} s "
                       f"(real/estimado {total / outcome.estimated:.2f})")
        motion = outcome.stabilization or self._motion
        if motion is not None:
            self._line(f"estabilización: {stabilize.describe(motion)}")
        self._line(f"pico de disco de trabajo: {format_bytes(outcome.peak_disk)}")
        self._line(f"antes:   {facts_text(outcome.before)}")
        self._line(f"después: {facts_text(outcome.after)}")
        self.close()

    def _breakdown(self, total: float) -> list[str]:
        kinds = dict(self._kinds)
        rest = max(0.0, total - sum(kinds.values()))
        if rest > 0 or not kinds:
            kinds[OTHER] = kinds.get(OTHER, 0.0) + rest
        whole = sum(kinds.values()) or 1.0
        lines = ["reparto del tiempo por paso:"]
        for kind, seconds in sorted(kinds.items(), key=lambda item: -item[1]):
            lines.append(f"  {kind:<10} {seconds:9.1f} s  {seconds / whole * 100:5.1f} %")
        return lines

    def _speeds(self, total: float, outcome: Outcome) -> list[str]:
        lines = []
        for kind in FRAME_KINDS:
            seconds, frames = self._kinds.get(kind, 0.0), self._frames.get(kind, 0.0)
            if seconds > 0 and frames:
                lines.append(f"velocidad efectiva ({kind}): {frames / seconds:.2f} cuadros/s")
        if total > 0 and outcome.frames:
            lines.append(f"velocidad global: {outcome.frames / total:.2f} cuadros/s del original")
        if total > 0 and outcome.duration:
            lines.append(f"velocidad global: {outcome.duration / total:.2f} × tiempo real")
        return lines


def _clock(seconds: float) -> str:
    whole = int(seconds)
    hours, rest = divmod(whole, 3600)
    return f"{hours}:{rest // 60:02d}:{rest % 60:02d}" if hours else f"{rest // 60}:{rest % 60:02d}"


# --- header -----------------------------------------------------------------
def environment_lines(stage_names: Sequence[str], options: Options) -> list[str]:
    """Versions and GPU, computed once per run (each probe is guarded: a failure is text)."""
    lines = [f"enhance: {_guard(_git_commit)}",
             f"python: {_guard(lambda: doctor.check_python().detail)}",
             f"ffmpeg: {_guard(doctor.ffmpeg_version)}"]
    if "upscale" in stage_names:
        if options.model in upscale.STREAM_MODELS:
            lines.append(f"motor {options.model}: OpenVINO · {_guard(_openvino_text)} · "
                         f"mezcla IA {options.mix} %, entrada {options.input_percent} %")
        else:
            binary = _guard(lambda: str(tools.find(upscale.BINARY)))
            model = upscale.MODELS[options.model].name
            lines.append(f"realesrgan: {binary} · modelo {model} x{options.scale}")
    if "interpolate" in stage_names:
        binary = _guard(lambda: str(tools.find(interpolate.BINARY)))
        lines.append(f"rife: {binary} · modelo {interpolate.MODEL}")
    if {"upscale", "interpolate"} & set(stage_names):
        lines.append(f"gpu: {_guard(doctor.gpu_names)}")
    return lines


def _openvino_text() -> str:
    from enhancer import ai_openvino
    reason = ai_openvino.unavailable()
    if reason:
        return f"no disponible ({reason})"
    import openvino
    return f"openvino {openvino.__version__} en {ai_openvino.device_name()}"


def _guard(probe: Callable[[], str]) -> str:
    try:
        return probe() or "desconocido"
    except Exception as exc:  # noqa: BLE001 - the log header must never break a run
        return f"no disponible ({str(exc).splitlines()[0] if str(exc) else type(exc).__name__})"


def _git_commit() -> str:
    lines: list[str] = []
    repo = Path(__file__).resolve().parent.parent
    tools.run([tools.find("git"), "-C", repo, "rev-parse", "--short", "HEAD"],
              cancel=threading.Event(), on_line=lines.append)
    return f"commit {lines[0]}" if lines else "sin commit"


def options_lines(options: Options) -> list[str]:
    """Effective options: only those that apply to the mode, plus the filter and its hash."""
    names = ["mode", "scale", "model"] if options.mode == "ai" else ["mode", "preset"]
    shown = {name: getattr(options, name) for name in names}
    if options.mode == "ai" and options.model in upscale.STREAM_MODELS:
        shown["ia_mix"], shown["ia_input"] = options.mix, options.input_percent
    shown["estabilizar"] = options.stabilize or "no"
    if options.stabilize:
        shown["zoom_max"] = options.stabilize_zoom_max
    if options.fps is not None:
        shown["fps"] = options.fps
    shown["crf"] = options.crf
    lines = ["opciones: " + " ".join(f"{k}={v}" for k, v in shown.items()),
             f"codificador: {encode.label(options)} (pedido: {options.encoder})"
             + (f" · qp={encode.hw_qp(options.crf)}" if encode.backend(options) == "hw" else "")]
    if options.filter_name is not None:
        text = f"filtro: {options.filter_name}"
        if options.has_filter and options.filter_grade is not None:
            text += f" (huella {grading.fingerprint(options.filter_grade)})"
        lines.append(text)
    return lines


def media_lines(info: MediaInfo, facts: MediaFacts) -> list[str]:
    fps = f"{info.fps:.3f}" if info.fps else "-"
    duration = f"{info.duration:.1f} s" if info.duration else "-"
    return [f"original: {info.kind} {info.width}x{info.height} · {fps} fps · {duration} · "
            f"audio {info.audio_codec or 'no'} · rotación {info.rotation}° · "
            f"entrelazado {'sí' if info.interlaced else 'no'}",
            f"          tamaño {format_bytes(facts.size_bytes)} · "
            f"bitrate {format_bitrate(facts.bitrate)}"]


def header_lines(argv: Sequence[str], options: Options, info: MediaInfo, facts: MediaFacts,
                 environment: Sequence[str], when: datetime,
                 notes: Sequence[str] = ()) -> list[str]:
    return [f"enhance log · {when:%Y-%m-%d %H:%M:%S}", f"comando: {' '.join(argv)}",
            *options_lines(options), *notes, *environment, *media_lines(info, facts)]
