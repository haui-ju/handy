"""Finds the photos, processes them one at a time and prints the final summary."""
from __future__ import annotations

import os
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from rich.console import Console
from rich.table import Table

from enhance_shared import tools
from enhance_shared.debug import Debug, NullDebug
from enhance_shared.formats import IMAGE_FORMATS
from enhance_shared.media import list_files
from imager import detect, look, photo, pipeline, plan
from imager.engine import GpuHang
from imager.journal import Journal
from imager.options import Options

OUTPUT_DIRNAME = "enhanced"
MAX_HANGS = 3


@dataclass(frozen=True)
class Job:
    src: Path
    dst: Path


@dataclass(frozen=True)
class Result:
    name: str
    status: str                 # "listo", "ya estaba", "falló"
    detail: str = ""
    before: str = ""
    after: str = ""
    seconds: float = 0.0
    models: str = ""


@dataclass
class Summary:
    results: list[Result] = field(default_factory=list)
    cancelled: bool = False

    @property
    def failed(self) -> bool:
        return any(r.status == "falló" for r in self.results)


def discover(input_path: Path, output: Path, suffix: str) -> list[Job]:
    """The photo given, or the first-level photos of a folder, with their output paths."""
    found = list_files(input_path, IMAGE_FORMATS, output)
    clashes = Counter(p.stem.lower() for p in found)
    folder = output.resolve() / OUTPUT_DIRNAME
    return [Job(p, folder / f"{p.name if clashes[p.stem.lower()] > 1 else p.stem}.{suffix}")
            for p in found]


def _size(width: int, height: int) -> str:
    return f"{width}×{height}"


class _Report:
    """Messages of one photo: the screen and, with `--log`, `<name>.log`."""

    def __init__(self, console: Console, dst: Path, log: bool) -> None:
        self.console = console
        self.path = dst.with_name(dst.stem + ".log") if log else None
        self.started = time.monotonic()
        if self.path:
            self.path.write_text("", encoding="utf-8")

    def write(self, message: str) -> None:
        if self.path:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(f"[{time.monotonic() - self.started:8.2f} s] {message}\n")

    def say(self, message: str) -> None:
        self.console.print(f"  {message}", highlight=False, markup=False)
        self.write(message)


def _deblock(source: photo.Photo, options: Options) -> tuple[float, str]:
    """(FBCNN share, Spanish description of what was measured)."""
    score = detect.blockiness(source.rgb)
    quality = source.jpeg_quality
    header = "" if quality is None else f" · JPEG ~{quality}"
    weight = 1.0 if options.force_deblock else detect.deblock_weight(score, quality)
    return weight, f"bloques {score:.2f}{header}"


def _process(job: Job, options: Options, networks: pipeline.Networks, report: _Report,
             debug: NullDebug) -> Result:
    with debug.timer("arranque", "leer_s"):
        source = photo.load(job.src)
    height, width = source.rgb.shape[:2]
    todo = plan.make(width, height)
    deblock, measured = _deblock(source, options)
    path = pipeline.used(todo, deblock)
    report.say(f"{_size(width, height)} → {_size(todo.out_width, todo.out_height)} · "
               f"{measured} · {path}")
    if todo.note:
        report.say(f"aviso: {todo.note}")
    for key, value in (("entrada", _size(width, height)), ("bits", source.bits),
                       ("salida", _size(todo.out_width, todo.out_height))):
        debug.event("entorno", key, value)
    debug.event("ia", "medido", measured)
    debug.event("ia", "limpieza_jpeg", deblock)
    debug.event("ia", "modelos", path)
    rgb = pipeline.enhance(source.rgb, todo, networks, deblock=deblock, say=report.say,
                           debug=debug)
    if options.filter_grade is not None:
        rgb = _filtered(rgb, source.rgb, options, report, debug)
    _write(job, photo.Photo(rgb, source.bits if options.format == "png" else 8, source.icc,
                            source.exif))
    return Result(job.src.name, "listo", "", _size(width, height),
                  _size(todo.out_width, todo.out_height), models=path)


def _filtered(rgb, original, options: Options, report: _Report, debug: NullDebug):
    assert options.filter_grade is not None
    with debug.timer("filtro", "filtro_s"):
        chain, warning = look.chain_for(options.filter_grade, original,
                                        protect=options.protect, debug=debug)
        debug.event("filtro", "nombre", options.filter_name)
        debug.event("filtro", "cadena", chain or "(sin cambios)")
        report.say(f"aplicando filtro {options.filter_name}")
        if warning:
            report.say(f"aviso: el filtro {warning} en esta foto")
        return look.apply(rgb, chain, report.write)


def _write(job: Job, result: photo.Photo) -> None:
    """Atomic: write `<name>.part.<ext>`, rename, and copy the original's modification time."""
    partial = job.dst.with_name(f"{job.dst.stem}.part{job.dst.suffix}")
    try:
        photo.save(partial, result)
        partial.replace(job.dst)
    finally:
        partial.unlink(missing_ok=True)
    stat = job.src.stat()
    os.utime(job.dst, ns=(stat.st_atime_ns, stat.st_mtime_ns))


def _one(job: Job, options: Options, networks: pipeline.Networks, journal: Journal,
         console: Console, seed: Debug | None) -> Result:
    report = _Report(console, job.dst, options.log or options.debug)
    debug = Debug(seed) if options.debug else NullDebug()
    started = time.monotonic()
    try:
        result = _process(job, options, networks, report, debug)
        journal.mark(job.src, "done")
    except GpuHang:
        journal.mark(job.src, "failed", hangs=journal.hangs(job.src) + 1)
        report.write("la GPU se colgó")
        raise
    except (tools.ToolMissing, KeyboardInterrupt):
        raise
    except Exception as exc:  # noqa: BLE001 - one bad photo never stops the folder
        journal.mark(job.src, "failed")
        result = Result(job.src.name, "falló", str(exc).strip().splitlines()[0]
                        if str(exc).strip() else type(exc).__name__)
        report.say(f"error: {result.detail}")
    seconds = time.monotonic() - started
    report.write(f"{result.status} en {seconds:.1f} s · {result.before} → {result.after}")
    if isinstance(debug, Debug):
        debug.event("entorno", "real_s", seconds)
        debug.write(job.dst.with_name(job.dst.stem + ".debug.log"))
    return Result(**{**vars(result), "seconds": seconds})


def run(input_path: Path, output: Path, options: Options, networks: pipeline.Networks,
        console: Console, *, resumed: bool = False, seed: Debug | None = None) -> Summary:
    """Process every photo. `resumed`: this is the restart after a GPU hang."""
    jobs = discover(input_path, output, options.format)
    journal = Journal(output, options.fingerprint())
    if not resumed:
        journal.reset_hangs()
    summary = Summary()
    if jobs:
        jobs[0].dst.parent.mkdir(parents=True, exist_ok=True)
    for number, job in enumerate(jobs, 1):
        console.print(f"[{number}/{len(jobs)}] {job.src.name}", highlight=False, markup=False)
        if journal.done(job.src, job.dst):
            summary.results.append(Result(job.src.name, "ya estaba"))
        elif journal.hangs(job.src) >= MAX_HANGS:
            summary.results.append(Result(job.src.name, "falló",
                                          f"la GPU se colgó {MAX_HANGS} veces"))
        else:
            try:
                summary.results.append(_one(job, options, networks, journal, console, seed))
            except KeyboardInterrupt:
                summary.cancelled = True
                break
    return summary


def print_summary(summary: Summary, output: Path, console: Console) -> None:
    table = Table(title="Resumen")
    for column in ("foto", "estado", "antes", "después", "tiempo", "modelos"):
        table.add_column(column)
    for r in summary.results:
        table.add_row(r.name, f"{r.status}: {r.detail}" if r.detail else r.status, r.before,
                      r.after, f"{r.seconds:.0f} s" if r.seconds else "", r.models)
    console.print(table)
    console.print(f"Resultados en: {output.resolve() / OUTPUT_DIRNAME}", highlight=False,
                  markup=False)


def dry_run(input_path: Path, output: Path, options: Options, console: Console) -> None:
    """The plan and an estimate for every photo; nothing is written."""
    total = 0.0
    for job in discover(input_path, output, options.format):
        try:
            source = photo.load(job.src)
        except photo.PhotoError as exc:
            console.print(f"{job.src.name}: {exc}", highlight=False, markup=False)
            continue
        height, width = source.rgb.shape[:2]
        todo = plan.make(width, height)
        deblock, measured = _deblock(source, options)
        seconds = plan.estimate_seconds(todo, deblock)
        total += seconds
        console.print(
            f"{job.src.name}: {_size(width, height)} → "
            f"{_size(todo.out_width, todo.out_height)} · {measured} · "
            f"{pipeline.used(todo, deblock)} · {plan.tile_count(todo)} tiles · "
            f"~{seconds:.0f} s → {job.dst}", highlight=False, markup=False, soft_wrap=True)
        if todo.note:
            console.print(f"  aviso: {todo.note}", highlight=False, markup=False)
    console.print(f"Estimación total: ~{total:.0f} s (sin procesar nada)")
