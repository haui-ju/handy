"""Work done in the background while the user chooses a filter: motion analysis and model warm-up.

Both are independent of the filter, so they can start as soon as the previews exist. The
analysis is written to a temporary folder (the journal may drop the work folders once the
options are known) and copied into the stage's work folder when the runner gets there, which
then finds it cached: the result is the same as doing everything in sequence.
"""
from __future__ import annotations

import shutil
import tempfile
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from enhance_shared import tools
from enhance_shared.debug import NullDebug
from enhance_shared.probe import MediaInfo
from enhancer import stabilize
from enhancer.options import Options
from enhancer.stages.base import Progress, StageContext

POLL = 0.2


@dataclass(frozen=True)
class Target:
    """The first video of the run and what can be prepared for it."""

    src: Path
    info: MediaInfo
    analyze: bool                  # its first stage stabilizes
    fps: str | None                # frame rate that stage pins in the analysis
    model: tuple[int, int] | None  # (height, width) of the AI input, for the warm-up


class Prefetch:
    """One background thread; `deliver` hands its analysis to the runner."""

    def __init__(self, target: Target, options: Options) -> None:
        self.target, self.options = target, options
        self.error: str | None = None
        self._cancel = threading.Event()
        self._analyzed = threading.Event()
        self._warmed = threading.Event()
        self._fraction = 0.0
        self._started = self._finished = 0.0
        self._chosen: float | None = None
        self._recorded = False
        self._folder = Path(tempfile.mkdtemp(prefix="enhance-prefetch-"))
        self._thread = threading.Thread(target=self._work, name="prefetch", daemon=True)

    def start(self) -> Prefetch:
        self._started = time.monotonic()
        self._thread.start()
        return self

    def chosen(self) -> None:
        """The user picked the filter: background work up to here was free."""
        self._chosen = time.monotonic()

    def close(self) -> None:
        """Stop whatever is still running and delete the temporary folder."""
        self._cancel.set()
        if self._thread.is_alive():
            self._thread.join()
        shutil.rmtree(self._folder, ignore_errors=True)

    # --- background thread -----------------------------------------------------
    def _work(self) -> None:
        try:
            if self.target.model is not None:
                _warm_up(*self.target.model, self.options.model)
        except Exception:  # noqa: BLE001 - only a head start; the real load reports errors
            pass
        finally:
            self._warmed.set()
        try:
            if self.target.analyze:
                self._analyze()
        except tools.Cancelled:
            self.error = "cancelado"
        except Exception as exc:  # noqa: BLE001 - surfaced by `deliver`
            self.error = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
        finally:
            self._finished = time.monotonic()
            self._analyzed.set()

    def _run(self, cmd: Sequence[str | Path], on_line: Callable[[str], None] | None = None,
             cwd: Path | None = None) -> None:
        tools.run(cmd, cancel=self._cancel, on_line=on_line, cwd=cwd, low_priority=True)

    def _analyze(self) -> None:
        def progress(fraction: float) -> None:
            self._fraction = fraction

        stabilize.require(self._run)
        stabilize.select(self.target.src, self._folder, self.options.stabilize,
                         self.options.stabilize_zoom_max, self._run, fps=self.target.fps,
                         on_line=tools.ffmpeg_progress(self.target.info.duration or 0.0,
                                                       progress))

    # --- runner side -----------------------------------------------------------
    def deliver(self, src: Path, ctx: StageContext, *, fps: str | None, step: str) -> None:
        """Wait for the analysis of `src` (showing its progress) and copy it into the work
        folder. Does nothing when it does not apply; a failure is told and the stage repeats
        the analysis itself."""
        target = self.target
        if not target.analyze or src.resolve() != target.src or fps != target.fps:
            return
        if stabilize.is_analyzed(ctx.workdir, stabilize.resolve(ctx.options.stabilize)):
            self._cancel.set()         # a resumed run already has it
            return
        duration = target.info.duration or 0.0
        waiting = time.monotonic()
        while not self._analyzed.wait(POLL):
            if ctx.cancel.is_set():
                self._cancel.set()
                raise tools.Cancelled()
            ctx.report(Progress(step, 0.0, unit="s", done=self._fraction * duration,
                                total=duration))
        self._record(ctx.debug, time.monotonic() - waiting)
        if self.error:
            ctx.report(Progress(step, None, note="El análisis de movimiento adelantado falló "
                                f"({self.error}); se repite ahora."))
            return
        ctx.workdir.mkdir(parents=True, exist_ok=True)
        for made in self._folder.iterdir():
            if made.suffix in (".trf", stabilize.ZOOM_SUFFIX):
                shutil.copyfile(made, ctx.workdir / made.name)
        ctx.report(Progress(step, None, note="Análisis de movimiento hecho en segundo plano "
                            f"({self._finished - self._started:.1f} s)."))

    def wait_model(self, ctx: StageContext) -> None:
        """Let the warm-up finish before the engine compiles the same network."""
        waiting = time.monotonic()
        while not self._warmed.wait(POLL):
            if ctx.cancel.is_set():
                raise tools.Cancelled()
        if not self.target.analyze:             # otherwise `deliver` records the work
            self._analyzed.wait()
            self._record(ctx.debug, time.monotonic() - waiting)

    def _record(self, debug: NullDebug, waited: float) -> None:
        if self._recorded:
            return
        self._recorded = True
        chosen = self._chosen if self._chosen is not None else self._finished
        overlap = max(0.0, min(self._finished, chosen) - self._started)
        debug.event("arranque", "segundo_plano_s", self._finished - self._started)
        debug.event("arranque", "solapado_con_eleccion_s", overlap)
        debug.event("arranque", "espera_del_runner_s", waited)


def _warm_up(height: int, width: int, network: str = "rapido") -> None:
    """Compile an already built network once, filling OpenVINO's GPU cache. Never builds or
    quantizes a missing one (slow, and it cannot be cancelled)."""
    from enhancer import ai_openvino

    if ai_openvino.unavailable(network):
        return
    model = ai_openvino.model_paths(*ai_openvino.network_size(height, width, network), network)[1]
    if model.is_file():
        ai_openvino.OpenVinoEngine(model, height, width,
                                   layout=ai_openvino.tile_layout(height, width, network))


def plan(input_path: Path, output_root: Path, options: Options) -> Target | None:
    """What could be prepared for the first video of this run (None: nothing)."""
    from enhancer import runner, stream  # lazy: the runner imports this module
    from enhancer.frames import rate
    from enhancer.stages import ABSORBERS, build_chain, upscale

    chain = build_chain(options)
    for job in runner.discover(input_path, output_root, chain):
        if job.kind != "video":
            continue
        item = runner.plan_items([job], chain, options)[0]
        if not item.runs or item.info is None or job.dst.exists():
            continue
        first, info = item.stages[0].name, item.info
        analyze = bool(options.stabilize) and first in ABSORBERS
        model = None
        if (first == "upscale" and options.mix > 0
                and upscale.engine_for(info, options)[0] in upscale.STREAM_MODELS):
            shown = upscale.displayed(info)
            width, height = stream.ai_input_size(shown.width, shown.height, options.input_percent)
            model = (height, width)
        if not analyze and model is None:
            return None
        fps = None if first == "clean" else rate(info.fps or 1.0)
        return Target(job.src.resolve(), info, analyze, fps, model)
    return None


def start(input_path: Path, output_root: Path, options: Options) -> Prefetch | None:
    """Start the background work, or None when there is nothing to prepare."""
    if options.dry_run:
        return None
    try:
        target = plan(input_path, output_root, options)
    except Exception:  # noqa: BLE001 - optional head start; the run reports real problems
        return None
    return None if target is None else Prefetch(target, options).start()
