"""Filter previews (3 frames x every filter) and the interactive choice of a filter."""
from __future__ import annotations

import os
import tempfile
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from contextlib import nullcontext
from pathlib import Path

from rich.console import Console

from enhancer import preview_html, tools, vulkan
from enhancer.debug import NullDebug
from enhancer.discovery import Job, discover
from enhancer.grading import (
    NORMAL,
    Grade,
    build_graph,
    ffmpeg_args,
    for_still,
    measure_frames,
    recommend,
)
from enhancer.probe import ProbeError, probe
from enhancer.stages.filter import needs_measure

PREVIEW_DIRNAME = "filtros"
POSITIONS = (0.25, 0.5, 0.75)
MAX_SIDE = 1280          # frames measured for color and recommendations
PAGE_SIDE = 960          # previews are rendered smaller: enough to choose, much faster
MAX_WORKERS = 4
JPEG_QUALITY = "2"


def _scale(side: int) -> str:
    return f"scale=w='if(gt(iw,ih),min({side},iw),-2)':h='if(gt(iw,ih),-2,min({side},ih))'"


def workers() -> int:
    """Preview renders in flight: half the cores, at most `MAX_WORKERS`."""
    return max(1, min(MAX_WORKERS, (os.cpu_count() or 2) // 2))


def _render(commands: Sequence[tuple[list, bool]], cancel: threading.Event) -> None:
    """Run the `(command, uses the GPU)` renders in parallel at low priority.

    GPU filters go one at a time (the integrated GPU has hung with concurrent compute). The
    first failure, or `cancel`, kills the rest.
    """
    stop, gpu = threading.Event(), threading.Lock()

    def one(cmd: list, uses_gpu: bool) -> None:
        with gpu if uses_gpu else nullcontext():
            if not stop.is_set():
                tools.run(cmd, cancel=stop, low_priority=True)

    with ThreadPoolExecutor(max_workers=workers()) as pool:
        pending = {pool.submit(one, cmd, uses_gpu) for cmd, uses_gpu in commands}
        try:
            while pending:
                done, pending = wait(pending, timeout=0.2, return_when=FIRST_EXCEPTION)
                for future in done:
                    future.result()
                if cancel.is_set():
                    raise tools.Cancelled()
        except BaseException:
            stop.set()
            for future in pending:
                future.cancel()
            raise


class PreviewError(Exception):
    """Previews could not be generated (Spanish message)."""


def preview_dir(input_path: Path, output_root: Path) -> Path:
    """Next to the input file, or `<output>/filtros/` when the input is a folder."""
    if input_path.is_file():
        return input_path.resolve().parent / PREVIEW_DIRNAME
    return output_root.resolve() / PREVIEW_DIRNAME


def _sources(input_path: Path, output_root: Path) -> list[tuple[Path, float | None]]:
    """Three (file, position 0..1) pairs: one video at 25/50/75 %, or one frame of each of
    the first three videos, or the photos themselves when there are no videos."""
    jobs: list[Job] = discover(input_path, output_root, [])
    videos = [job.src for job in jobs if job.kind == "video"]
    if len(videos) >= len(POSITIONS):
        return [(path, 0.5) for path in videos[:len(POSITIONS)]]
    if videos:
        return [(videos[0], position) for position in POSITIONS]
    photos = [job.src for job in jobs]
    if not photos:
        raise PreviewError("no hay fotos ni videos para generar las vistas previas.")
    return [(photos[i % len(photos)], None) for i in range(len(POSITIONS))]


def _shrink(frame: Path, cancel: threading.Event) -> Path:
    """Smaller copy of an extracted frame, for rendering."""
    small = frame.with_name(f"small-{frame.name}")
    tools.run([tools.find("ffmpeg"), "-v", "error", "-y", "-i", frame, "-vf", _scale(PAGE_SIDE),
               small], cancel=cancel)
    return small


def _extract(source: Path, position: float | None, out: Path, cancel: threading.Event) -> None:
    seek: list[str] = []
    if position is not None:
        try:
            duration = probe(source).duration or 0.0
        except ProbeError as exc:
            raise PreviewError(str(exc)) from exc
        seek = ["-ss", f"{duration * position:.3f}"]
    tools.run([tools.find("ffmpeg"), "-v", "error", "-y", *seek, "-i", source,
               "-frames:v", "1", "-vf", _scale(MAX_SIDE), out], cancel=cancel)


def generate(input_path: Path, output_root: Path, filters: Mapping[str, Grade], *,
             console: Console | None = None, cancel: threading.Event | None = None,
             recommended: dict[str, str] | None = None,
             debug: NullDebug | None = None) -> Path:
    """Write `filtros/<name>/{1,2,3}.jpg` for every filter; returns the previews folder.

    `recommended`, if given, is filled with the suggested filters and their reasons."""
    console = console or Console()
    cancel = cancel or threading.Event()
    target = preview_dir(input_path, output_root)
    debug = debug or NullDebug()
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="enhance-preview-") as tmp:
        frames = []
        for index, (source, position) in enumerate(_sources(input_path, output_root), 1):
            frame = Path(tmp) / f"{index}.png"
            _extract(source, position, frame, cancel)
            frames.append(frame)
        measured = measure_frames(frames) if any(
            needs_measure(g) for g in filters.values()) else None
        suggested = recommend.recommend(recommend.analyze(frames, cancel), filters,
                                        debug)
        if recommended is not None:
            recommended.update(suggested)
        has_gpu = vulkan.available()
        console.print(f"Generando vistas previas de {len(filters)} filtros en {target} ...")
        small = [_shrink(frame, cancel) for frame in frames]
        commands: list[tuple[list, bool]] = []
        for name, grade in filters.items():
            folder = target / name
            folder.mkdir(parents=True, exist_ok=True)
            graph = build_graph(for_still(grade), measured, vulkan=has_gpu)
            hardware, extra = ffmpeg_args(graph)
            chain = ["-vf", graph.chain] if graph.chain else []
            for index, frame in enumerate(small, 1):
                cmd = [tools.find("ffmpeg"), "-v", "error", "-y", *hardware, "-i", frame,
                       *extra, *chain, "-pix_fmt", "yuvj420p", "-q:v", JPEG_QUALITY,
                       folder / f"{index}.jpg"]
                commands.append((cmd, bool(hardware)))
        _render(commands, cancel)
    images = [f"{index}.jpg" for index in range(1, len(frames) + 1)]
    page = preview_html.write_index(target, filters, images, suggested)
    debug.event("arranque", "vistas_s", time.monotonic() - started)
    debug.event("arranque", "vistas_en_paralelo", workers())
    console.print(f"Compáralos en el navegador: [link={page.as_uri()}]{page.as_uri()}[/link]")
    return target


def choose(filters: Mapping[str, Grade], folder: Path, console: Console,
           ask: Callable[[str], str] = input,
           recommended: Mapping[str, str] | None = None) -> str:
    """Numbered list; a number or a name picks a filter, Enter picks `normal`, else re-ask."""
    names = list(filters)
    console.print("\n[bold]Filtros disponibles[/bold]")
    for number, name in enumerate(names, 1):
        console.print(f"  {number:>2}. {name:<16} {filters[name].description}",
                      highlight=False, markup=False)
        if recommended and name in recommended:
            console.print(f"      ★ recomendado — {recommended[name]}",
                          style="bold yellow", highlight=False, markup=False)
    console.print(f"\nMira las vistas previas en: {folder}")
    while True:
        answer = ask("Elige un número o un nombre (Enter = normal): ").strip()
        if not answer:
            return NORMAL
        if answer in filters:
            return answer
        if answer.isdigit() and 1 <= int(answer) <= len(names):
            return names[int(answer) - 1]
        console.print(f"[yellow]'{answer}' no es un filtro válido.[/yellow] "
                      f"Escribe un número del 1 al {len(names)} o un nombre de la lista.")
