"""`enhance.py benchmark`: measure Real-ESRGAN and RIFE on this GPU and keep the best settings.

Real-ESRGAN is timed across tile sizes (`-t`) and thread layouts (`-j load:proc:save`) on a
few dozen real frames. The search has two phases (tiles with the default threads, then layouts
with the best tile) so it takes minutes, not a quarter of an hour; `full` tries every pair.
The default settings win unless something beats them by more than `NOISE_MARGIN`.
"""
from __future__ import annotations

import shutil
import statistics
import tempfile
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from rich.console import Console
from rich.table import Table

from enhance_shared import tools
from enhancer import calibration, doctor, frames
from enhancer.calibration import GpuConfig
from enhancer.stages import interpolate, upscale

DEFAULT_FRAMES = 30
WARMUP_FRAMES = 3
NOISE_MARGIN = 0.10                 # a candidate must beat the default by more than 10 %
TILES = ("0", "128", "256", "512")
LAYOUTS = ("1:2:2", "2:2:2", "1:1:1", "2:4:2", "1:4:2")
SYNTHETIC = "testsrc2=size=576x1024:rate=30"
MAX_LONG_SIDE = 1920                # the AI stage skips anything above this
RIFE_REPEATS = 3
MODEL = "fast"
SCALE = 2

Measure = Callable[[GpuConfig], float | None]       # fps of one configuration; None = failed


@dataclass(frozen=True)
class Trial:
    config: GpuConfig
    fps: float | None


def candidates(default: GpuConfig, tiles: Sequence[str], layouts: Sequence[str],
               full: bool) -> list[GpuConfig]:
    """All pairs (`full`) or the tile sweep followed by nothing (phase 2 is adaptive)."""
    if full:
        return [GpuConfig(layout, tile) for tile in tiles for layout in layouts]
    return [GpuConfig(default.threads, tile) for tile in tiles]


def search(measure: Measure, default: GpuConfig, tiles: Sequence[str], layouts: Sequence[str],
           full: bool, on_trial: Callable[[Trial], None] = lambda trial: None) -> list[Trial]:
    """Run the phases and return every trial in the order measured."""
    trials: list[Trial] = []

    def run(config: GpuConfig) -> None:
        if any(t.config == config for t in trials):
            return
        trial = Trial(config, measure(config))
        trials.append(trial)
        on_trial(trial)

    for config in candidates(default, tiles, layouts, full):
        run(config)
    if not full:
        tile = _best(trials, default).config.tile
        for layout in layouts:
            run(GpuConfig(layout, tile))
    return trials


def _best(trials: Sequence[Trial], default: GpuConfig) -> Trial:
    working = [t for t in trials if t.fps]
    if not working:
        return Trial(default, None)
    return max(working, key=lambda t: t.fps or 0.0)


def choose(trials: Sequence[Trial], default: GpuConfig) -> Trial:
    """The fastest working trial; the default unless it is beaten by more than the margin."""
    best = _best(trials, default)
    base = next((t for t in trials if t.config == default and t.fps), None)
    if base is not None and (best.fps or 0.0) <= (base.fps or 0.0) * (1 + NOISE_MARGIN):
        return base
    return best


def confirm(measure: Measure, trials: list[Trial], default: GpuConfig) -> list[Trial]:
    """Re-time the winner and the default (alternating) and average, so a lucky run on a
    busy GPU cannot crown a configuration; returns the trials with those two refreshed."""
    winner = choose(trials, default)
    if winner.config == default:
        return trials
    again = {config: measure(config) for config in (default, winner.config)}
    refreshed = []
    for trial in trials:
        extra = again.get(trial.config)
        if trial.config in again and trial.fps and extra:
            trial = Trial(trial.config, (trial.fps + extra) / 2)
        refreshed.append(trial)
    return refreshed


def gain(chosen: Trial, trials: Sequence[Trial], default: GpuConfig) -> float | None:
    """Speed-up of the chosen trial over the default one (1.0 = same), None if no baseline."""
    base = next((t for t in trials if t.config == default and t.fps), None)
    if base is None or not chosen.fps:
        return None
    return chosen.fps / (base.fps or 1.0)


# --- Real measurements ------------------------------------------------------
def _extract(video: Path | None, count: int, out_dir: Path, cancel: threading.Event) -> None:
    """`count` frames from the middle of `video` (or a synthetic clip), at most 1920 px long."""
    ffmpeg = tools.find("ffmpeg")
    out_dir.mkdir(parents=True, exist_ok=True)
    cap = (f"scale='if(gt(iw,ih),min(iw,{MAX_LONG_SIDE}),-2)':'if(gt(iw,ih),-2,"
           f"min(ih,{MAX_LONG_SIDE}))'")
    if video is None:
        source = ["-f", "lavfi", "-i", SYNTHETIC]
    else:
        info_start = _middle(video, cancel)
        source = ["-ss", f"{info_start:.3f}", "-i", video]
    tools.run([ffmpeg, "-v", "error", "-nostdin", "-y", *source, "-an", "-vf", cap,
               "-frames:v", str(count), "-start_number", "1", out_dir / frames.FRAME_PATTERN],
              cancel=cancel)
    if frames.count_frames(out_dir) < count:
        raise tools.ToolFailed("El video es demasiado corto para medir; usa otro o más largo.")


def _middle(video: Path, cancel: threading.Event) -> float:
    from enhance_shared.probe import probe
    info = probe(video)
    return max(0.0, (info.duration or 0.0) / 2 - 1.0)


def _timed(cmd: list[str | Path], out_dir: Path, cancel: threading.Event) -> float | None:
    """Seconds the command took, or None if the tool failed (e.g. out of GPU memory)."""
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)
    started = time.monotonic()
    try:
        tools.run(cmd, cancel=cancel)
    except tools.ToolFailed:
        return None
    return time.monotonic() - started


def _esrgan_measure(in_dir: Path, work: Path, count: int, cancel: threading.Event) -> Measure:
    spec = upscale.MODELS[MODEL]

    def measure(config: GpuConfig) -> float | None:
        out = work / "esrgan"
        cmd = [tools.find(upscale.BINARY), "-i", in_dir, "-o", out, "-n", spec.name,
               "-s", str(SCALE), "-f", "png", "-g", upscale.GPU_ID, "-j", config.threads,
               "-t", config.tile, "-m", tools.models_dir(upscale.MODELS_TOOL)]
        seconds = _timed(cmd, out, cancel)
        if seconds is None or frames.count_frames(out) < count:
            return None
        return count / seconds

    return measure


def _rife_measure(in_dir: Path, work: Path, count: int, cancel: threading.Event) -> Measure:
    def measure(config: GpuConfig) -> float | None:
        out = work / "rife"
        base = interpolate.rife_cmd(in_dir, out, count * 2)
        cmd = [*base[:-1], config.threads]          # last item is the -j value
        speeds: list[float] = []
        for _ in range(RIFE_REPEATS):           # RIFE runs are short and noisy: take the median
            seconds = _timed(cmd, out, cancel)
            produced = frames.count_frames(out)
            if seconds is None or not produced:
                return None
            speeds.append(produced / seconds)
        return statistics.median(speeds)

    return measure


def _warm_up(in_dir: Path, work: Path, cancel: threading.Event) -> None:
    """Throw-away run so shader compilation does not penalise the first configuration."""
    warm = work / "warm"
    shutil.copytree(in_dir, warm, ignore=_keep_first(WARMUP_FRAMES))
    try:
        _esrgan_measure(warm, work, WARMUP_FRAMES, cancel)(GpuConfig(upscale.THREADS))
    finally:
        shutil.rmtree(warm, ignore_errors=True)


def _keep_first(count: int) -> Callable[[str, list[str]], list[str]]:
    def ignore(_: str, names: list[str]) -> list[str]:
        return sorted(names)[count:]
    return ignore


# --- Output -----------------------------------------------------------------
def _table(title: str, trials: Sequence[Trial], chosen: Trial, with_tile: bool) -> Table:
    table = Table(title=title, title_justify="left")
    table.add_column("Hilos (-j)")
    if with_tile:
        table.add_column("Tile (-t)", justify="right")
    table.add_column("fps", justify="right")
    table.add_column("")
    for trial in trials:
        speed = f"{trial.fps:.2f}" if trial.fps else "falló"
        mark = "← elegida" if trial is chosen or trial.config == chosen.config else ""
        cells = [trial.config.threads, *([trial.config.tile] if with_tile else []), speed, mark]
        table.add_row(*cells, style="bold green" if mark else None)
    return table


def _tune(label: str, measure: Measure, default: GpuConfig, layouts: Sequence[str],
          tiles: Sequence[str], full: bool, console: Console) -> tuple[list[Trial], Trial] | None:
    console.print(f"\n[bold]{label}[/bold]")

    def show(trial: Trial) -> None:
        text = f"{trial.fps:.2f} fps" if trial.fps else "falló"
        tile = f" -t {trial.config.tile}" if len(tiles) > 1 else ""
        console.print(f"  -j {trial.config.threads}{tile}: {text}")

    trials = search(measure, default, tiles, layouts, full, show)
    if not any(t.fps for t in trials):
        console.print(f"[yellow]{label}: ninguna configuración funcionó; no se guarda.[/yellow]")
        return None
    console.print("  confirmando la ganadora contra la de por defecto...")
    trials = confirm(measure, trials, default)
    return trials, choose(trials, default)


def main(video: Path | None, console: Console, *, count: int = DEFAULT_FRAMES,
         full: bool = False) -> int:
    """Run the benchmark, print the tables and store the result; 0 when saved."""
    tools.find("ffmpeg")
    tools.find(upscale.BINARY)
    tools.models_dir(upscale.MODELS_TOOL)
    rife_ready = _rife_installed()
    cancel = threading.Event()
    gpu = doctor.gpu_names()
    console.print(f"Midiendo en: {gpu}. Cierra otros programas que usen la GPU para medir "
                  "mejor.")
    results: dict[str, calibration.Data] = {}
    with tempfile.TemporaryDirectory(prefix="enhance-bench-") as tmp:
        work = Path(tmp)
        source = work / "in"
        console.print(f"Preparando {count} cuadros de "
                      f"{video if video else 'un clip sintético'}...")
        _extract(video, count, source, cancel)
        console.print("Calentando la GPU...")
        _warm_up(source, work, cancel)
        default = GpuConfig(upscale.THREADS, upscale.TILE)
        tuned = _tune("Real-ESRGAN", _esrgan_measure(source, work, count, cancel), default,
                      LAYOUTS, TILES, full, console)
        if tuned:
            trials, chosen = tuned
            console.print(_table("Real-ESRGAN (fps de cuadros de entrada)", trials, chosen, True))
            results["realesrgan"] = {"threads": chosen.config.threads, "tile": chosen.config.tile,
                                     "model": upscale.MODELS[MODEL].name, "fps": chosen.fps}
            _say_gain("Real-ESRGAN", chosen, trials, default, console)
        if rife_ready:
            rdefault = GpuConfig(interpolate.THREADS)
            rtuned = _tune("RIFE", _rife_measure(source, work, count, cancel), rdefault,
                           LAYOUTS, ("0",), False, console)
            if rtuned:
                rtrials, rchosen = rtuned
                console.print(_table("RIFE (fps de cuadros generados)", rtrials, rchosen, False))
                results["rife"] = {"threads": rchosen.config.threads, "fps": rchosen.fps}
                _say_gain("RIFE", rchosen, rtrials, rdefault, console)
    if not results:
        return 1
    calibration.save_benchmark(results, gpu)
    console.print(f"Calibración guardada en {calibration.path()}")
    return 0


def _say_gain(label: str, chosen: Trial, trials: Sequence[Trial], default: GpuConfig,
              console: Console) -> None:
    ratio = gain(chosen, trials, default)
    if chosen.config == default:
        console.print(f"{label}: la configuración por defecto ya es la mejor (o está dentro "
                      "del ruido).", markup=False)
    elif ratio:
        tile = f" -t {chosen.config.tile}" if label == "Real-ESRGAN" else ""
        console.print(f"{label}: -j {chosen.config.threads}{tile} es "
                      f"{(ratio - 1) * 100:.0f} % más rápida que la de por defecto.",
                      markup=False)


def _rife_installed() -> bool:
    try:
        tools.find(interpolate.BINARY)
        return (tools.models_dir(interpolate.MODELS_TOOL) / interpolate.MODEL).is_dir()
    except tools.ToolMissing:
        return False
