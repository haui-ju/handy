"""Filter previews (3 frames x every filter) and the interactive choice of a filter."""
from __future__ import annotations

import tempfile
import threading
from collections.abc import Callable, Mapping
from pathlib import Path

from rich.console import Console

from enhancer import preview_html, tools, vulkan
from enhancer.discovery import Job, discover
from enhancer.grading import (
    NORMAL,
    Grade,
    build_graph,
    ffmpeg_args,
    for_still,
    measure_frames,
)
from enhancer.probe import ProbeError, probe
from enhancer.stages.filter import needs_measure

PREVIEW_DIRNAME = "filtros"
POSITIONS = (0.25, 0.5, 0.75)
MAX_SIDE = 1280
JPEG_QUALITY = "2"
SCALE = f"scale=w='if(gt(iw,ih),min({MAX_SIDE},iw),-2)':h='if(gt(iw,ih),-2,min({MAX_SIDE},ih))'"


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


def _extract(source: Path, position: float | None, out: Path, cancel: threading.Event) -> None:
    seek: list[str] = []
    if position is not None:
        try:
            duration = probe(source).duration or 0.0
        except ProbeError as exc:
            raise PreviewError(str(exc)) from exc
        seek = ["-ss", f"{duration * position:.3f}"]
    tools.run([tools.find("ffmpeg"), "-v", "error", "-y", *seek, "-i", source,
               "-frames:v", "1", "-vf", SCALE, out], cancel=cancel)


def generate(input_path: Path, output_root: Path, filters: Mapping[str, Grade], *,
             console: Console | None = None, cancel: threading.Event | None = None) -> Path:
    """Write `filtros/<name>/{1,2,3}.jpg` for every filter; returns the previews folder."""
    console = console or Console()
    cancel = cancel or threading.Event()
    target = preview_dir(input_path, output_root)
    with tempfile.TemporaryDirectory(prefix="enhance-preview-") as tmp:
        frames = []
        for index, (source, position) in enumerate(_sources(input_path, output_root), 1):
            frame = Path(tmp) / f"{index}.png"
            _extract(source, position, frame, cancel)
            frames.append(frame)
        measured = measure_frames(frames) if any(
            needs_measure(g) for g in filters.values()) else None
        has_gpu = vulkan.available()
        console.print(f"Generando vistas previas de {len(filters)} filtros en {target} ...")
        for name, grade in filters.items():
            folder = target / name
            folder.mkdir(parents=True, exist_ok=True)
            graph = build_graph(for_still(grade), measured, vulkan=has_gpu)
            hardware, extra = ffmpeg_args(graph)
            chain = ["-vf", graph.chain] if graph.chain else []
            for index, frame in enumerate(frames, 1):
                cmd = [tools.find("ffmpeg"), "-v", "error", "-y", *hardware, "-i", frame,
                       *extra, *chain, "-pix_fmt", "yuvj420p", "-q:v", JPEG_QUALITY,
                       folder / f"{index}.jpg"]
                tools.run(cmd, cancel=cancel)
    images = [f"{index}.jpg" for index in range(1, len(frames) + 1)]
    page = preview_html.write_index(target, filters, images)
    console.print(f"Compáralos en el navegador: [link={page.as_uri()}]{page.as_uri()}[/link]")
    return target


def choose(filters: Mapping[str, Grade], folder: Path, console: Console,
           ask: Callable[[str], str] = input) -> str:
    """Numbered list; a number or a name picks a filter, Enter picks `normal`, else re-ask."""
    names = list(filters)
    console.print("\n[bold]Filtros disponibles[/bold]")
    for number, name in enumerate(names, 1):
        console.print(f"  {number:>2}. {name:<16} {filters[name].description}",
                      highlight=False, markup=False)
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
