"""Command line: argument parsing, path validation, `doctor` subcommand and exit codes."""
from __future__ import annotations

import argparse
import dataclasses
import importlib
import os
import sys
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from rich.console import Console

from enhance_shared import hang, preview, tools
from enhance_shared.debug import Debug, NullDebug
from enhance_shared.formats import VIDEO_FORMATS
from enhance_shared.grading import DEFAULT_LUT_DIRS, FILTERS_DIR, FilterSet, Grade, load_filters
from enhance_shared.media import kind_of, list_files
from enhancer import encode, prefetch, stabilize
from enhancer.options import Options, OptionsError
from enhancer.runner import RESTARTS_ENV, gpu_restarts, run_batch

EXIT_OK, EXIT_FAILURES, EXIT_USAGE, EXIT_MISSING, EXIT_CANCELLED = 0, 1, 2, 3, 130
ENTRY = Path(__file__).resolve().parent.parent / "enhance.py"
ASK = "\0ask"      # value of a bare `--filtro`: generate previews and ask

DESCRIPTION = """\
Mejora la calidad de videos en tu máquina, sin servicios en la nube.

  enhance.py <entrada> <salida> [opciones]    mejora un video o una carpeta
  enhance.py doctor                           revisa que todo esté instalado
  enhance.py editor [imagen-o-video]          abre el editor visual de filtros
  enhance.py benchmark [video]                mide tu GPU y guarda la mejor configuración

La entrada nunca se modifica. Los resultados quedan en <salida>/enhanced/.
Ctrl+C guarda el avance; repite el mismo comando para continuar."""


class SpanishParser(argparse.ArgumentParser):
    """ArgumentParser whose usage errors are printed in Spanish with exit code 2."""

    def error(self, message: str) -> None:  # type: ignore[override]
        if message.startswith("the following arguments are required"):
            message = "faltan la carpeta o archivo de entrada y la carpeta de salida."
        self.exit(EXIT_USAGE, f"Error: {message}\nUsa --help para ver las opciones.\n")

    def format_help(self) -> str:
        return super().format_help().replace("usage:", "uso:", 1)


def _filters_epilog(filters: FilterSet) -> str:
    lines = ["filtros disponibles (carpeta ../shared/filtros/, puedes crear los tuyos):"]
    lines += [f"  {name:<16} {grade.description}" for name, grade in filters.filters.items()]
    lines += [f"  (con error) {message}" for message in filters.errors.values()]
    return "\n".join(lines)


def build_parser(filters: FilterSet | None = None) -> argparse.ArgumentParser:
    filters = filters or _load_filters()
    parser = SpanishParser(prog="enhance.py", usage="enhance.py <entrada> <salida> [opciones]",
                           description=DESCRIPTION, epilog=_filters_epilog(filters),
                           add_help=False,
                           formatter_class=argparse.RawDescriptionHelpFormatter)
    parser._positionals.title = "argumentos"
    parser._optionals.title = "opciones"
    parser.add_argument("-h", "--help", action="help", help="muestra esta ayuda y termina")
    parser.add_argument("input", metavar="entrada", type=Path,
                        help="video, o carpeta con videos (solo su primer nivel; "
                        "las subcarpetas se ignoran)")
    parser.add_argument("output", metavar="salida", type=Path,
                        help="carpeta donde se crea enhanced/")
    parser.add_argument("--mode", default="clean", help="clean (por defecto, filtros de ffmpeg) "
                        "o ai (Real-ESRGAN, escala con IA)")
    parser.add_argument("--preset", help="intensidad del modo clean: light, medium (por defecto) "
                        "o strong")
    parser.add_argument("--estabilizar", nargs="?", const=stabilize.DEFAULT_STRENGTH,
                        metavar="FUERZA",
                        help="quita la tembladera del video en cualquier modo: suave, normal "
                        "(por defecto si no pones valor), fuerte o tripode. tripode fija la "
                        "cámara como en un trípode: recorta mucho si hay paneos. Ponlo "
                        "después de <entrada> <salida>")
    parser.add_argument("--stabilize", action="store_true", default=None,
                        help="alias de --estabilizar normal")
    parser.add_argument("--estabilizar-zoom-max", type=_integer, metavar="0-30",
                        help="zoom máximo de la estabilización en %% (por defecto 8): si la "
                        "intensidad pedida necesita más, se usa una más suave; 30 = sin límite")
    parser.add_argument("--scale", type=_integer, help="factor de escala del modo ai: 2 (por "
                        "defecto), 3 o 4")
    parser.add_argument("--model", help="modelo del modo ai: rapido (por defecto: IA en "
                        "streaming con OpenVINO, mucho más veloz), calidad (igual en "
                        "streaming, con un modelo para video real: bastante mejor y más lento), "
                        "fast (Real-ESRGAN ncnn a resolución completa) o quality")
    parser.add_argument("--ia-mezcla", type=_integer, metavar="0-100",
                        help="rapido y calidad: cuánto pesa la IA frente al escalado normal "
                        "(por defecto 50 en rapido y 60 en calidad; menos = más "
                        "natural, más = más detalle)")
    parser.add_argument("--ia-entrada", type=_integer, metavar="50-100",
                        help="rapido y calidad: %% de la resolución de entrada que ve la IA "
                        "(por defecto 60 en rapido y 100 en "
                        "calidad; más = más detalle y más lento)")
    parser.add_argument("--fps", type=_integer, help="opcional y costoso: "
                        "interpola cuadros hasta N fps, p. ej. 60 (movimiento más fluido; suma "
                        "varios minutos, míralo con --dry-run)")
    parser.add_argument("--crf", type=_integer, default=18,
                        help="calidad del encode final, 0-51, menor es mejor (por defecto 18)")
    parser.add_argument("--codificador", default="auto", metavar="MODO",
                        help="encode final: auto (por defecto: hardware si funciona, si no CPU), "
                        "hw (GPU, hevc_vaapi) o cpu (libx265). En hardware --crf se traduce "
                        "a qp = crf + 4")
    parser.add_argument("--dry-run", action="store_true",
                        help="muestra el plan y la estimación sin procesar nada")
    parser.add_argument("--log", action="store_true",
                        help="escribe junto a cada resultado un <nombre>.log con tiempos, "
                        "comandos y un resumen para analizar la velocidad")
    parser.add_argument("--debug", action="store_true",
                        help="escribe junto a cada resultado un <nombre>.debug.log con el "
                        "diagnóstico por componente y sugerencias (activa --log)")
    parser.add_argument("--filtro", nargs="?", const=ASK, metavar="NOMBRE",
                        help="aplica un acabado profesional: luz, color y definición "
                        "(ver la lista abajo). Sin nombre, genera vistas previas de todos "
                        "y te deja elegir; normal = sin cambios")
    parser.add_argument("--sin-proteccion", action="store_true",
                        help="aplica el filtro tal cual, sin proteger luces ni sombras (look "
                        "extremo a propósito)")
    return parser


def _load_filters() -> FilterSet:
    return load_filters(FILTERS_DIR, DEFAULT_LUT_DIRS)


def _restart(args: list[str]) -> None:
    """Start over in a fresh process: the only safe way out of a hung GPU request."""
    os.environ[RESTARTS_ENV] = str(gpu_restarts() + 1)
    hang.restart_process(ENTRY, args)


def main(argv: Sequence[str] | None = None, *,
         restart: Callable[[list[str]], None] = _restart) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    console = Console()
    if args[:1] == ["doctor"]:
        return _doctor(console)
    if args[:1] == ["editor"]:
        return _editor(args[1:], console)
    if args[:1] == ["benchmark"]:
        return _benchmark(args[1:], console)
    filters = _load_filters()
    parsed = build_parser(filters).parse_args(args)
    try:
        options = _options_from(parsed, console)
        _check_encoder(options)
        _check_paths(parsed.input, parsed.output)
        options = _with_filter(parsed, options, filters, console)
    except (OptionsError, PathError, FilterError, preview.PreviewError) as exc:
        console.print(f"[red]Error:[/red] {exc}")
        return EXIT_USAGE
    except (KeyboardInterrupt, EOFError):
        console.print("\nCancelado.")
        return EXIT_CANCELLED
    except (tools.ToolMissing, tools.ToolFailed) as exc:
        console.print(f"[red]Error:[/red] {exc}")
        return EXIT_MISSING
    try:
        return _run(parsed, options, console)
    except hang.DeviceHang as exc:
        hang.arm_watchdog()                  # if even the restart gets stuck, the process ends
        console.print(f"Aviso: {str(exc).splitlines()[0]}. Reiniciando para continuar desde "
                      "el último tramo terminado...", highlight=False, markup=False)
        restart(hang.restart_args(args, options.filter_name))
        return EXIT_FAILURES


class FilterError(ValueError):
    """Invalid or missing filter selection (Spanish message)."""


class PathError(ValueError):
    """Invalid input/output path (Spanish message)."""


def _integer(text: str) -> int:
    try:
        return int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{text}' no es un número entero.") from None


def _options_from(parsed: argparse.Namespace, console: Console) -> Options:
    _warn_ignored(parsed, console)
    given = {"preset": parsed.preset, "scale": parsed.scale, "model": parsed.model,
             "ia_mix": parsed.ia_mezcla, "ia_input": parsed.ia_entrada,
             "stabilize_zoom_max": parsed.estabilizar_zoom_max}
    extra = {key: value for key, value in given.items() if value is not None}
    return Options(mode=parsed.mode, stabilize=_strength(parsed), fps=parsed.fps,
                   crf=parsed.crf, encoder=parsed.codificador, dry_run=parsed.dry_run,
                   log=parsed.log, debug=parsed.debug, protect=not parsed.sin_proteccion,
                   **extra)


def _check_encoder(options: Options) -> None:
    if options.encoder == "hw" and not encode.hw_available():
        raise OptionsError("--codificador hw necesita VAAPI (hevc_vaapi) y "
                           f"{encode.VAAPI_DEVICE}; usa auto o cpu. Revisa: enhance.py doctor")


def _strength(parsed: argparse.Namespace) -> str | None:
    """Strength name from --estabilizar / --stabilize (validated; unknown names fail early)."""
    name = parsed.estabilizar or (stabilize.DEFAULT_STRENGTH if parsed.stabilize else None)
    if name is not None:
        try:
            stabilize.resolve(name)
        except stabilize.StabilizeError as exc:
            raise OptionsError(str(exc)) from exc
    return name


def _with_filter(parsed: argparse.Namespace, options: Options, filters: FilterSet,
                 console: Console) -> Options:
    """Resolve `--filtro` (a name, or the interactive choice) before the live screen starts."""
    if parsed.filtro is None:
        return options
    if parsed.filtro == ASK:
        name = _ask_filter(parsed, options, filters, console)
    else:
        name = parsed.filtro
    return dataclasses.replace(options, filter_name=name, filter_grade=_grade(name, filters))


def _grade(name: str, filters: FilterSet) -> Grade:
    if name in filters.filters:
        return filters.filters[name]
    if f"{name}.yaml" in filters.errors:
        raise FilterError(f"el filtro '{name}' es inválido.\n  {filters.errors[f'{name}.yaml']}")
    raise FilterError(f"no existe el filtro '{name}'. Filtros disponibles: "
                      f"{', '.join(filters.filters)}.")


def _ask_filter(parsed: argparse.Namespace, options: Options, filters: FilterSet,
                console: Console) -> str:
    if not sys.stdin.isatty():
        raise FilterError("--filtro sin nombre necesita una terminal interactiva; "
                          "indica el filtro con --filtro <nombre>.")
    if not list_files(parsed.input, VIDEO_FORMATS, parsed.output):
        raise FilterError("no hay videos en la entrada para las vistas previas "
                          "(las subcarpetas se ignoran).")
    for message in filters.errors.values():
        console.print(f"[yellow]Aviso:[/yellow] filtro con error, no disponible: {message}")
    cancel = threading.Event()
    started = time.monotonic()
    recommended: dict[str, str] = {}
    warnings: dict[str, str] = {}
    parsed.debug_seed = Debug() if parsed.debug else None
    folder = preview.generate(parsed.input, parsed.output, filters.filters, console=console,
                              cancel=cancel, recommended=recommended,
                              warnings=warnings, protection=options.protect,
                              debug=parsed.debug_seed or NullDebug())
    generated = time.monotonic()
    parsed.prefetch = prefetch.start(parsed.input, parsed.output, options)
    try:
        name = preview.choose(filters.filters, folder, console, recommended=recommended,
                              warnings=warnings)
    except BaseException:
        if parsed.prefetch is not None:
            parsed.prefetch.close()
        raise
    if parsed.prefetch is not None:
        parsed.prefetch.chosen()
    parsed.preview_seconds = generated - started          # counted in the total time
    parsed.choose_seconds = time.monotonic() - generated  # shown apart in the summary
    return name


def _warn_ignored(parsed: argparse.Namespace, console: Console) -> None:
    if parsed.mode == "clean":
        ignored = [f for f, v in (("--scale", parsed.scale), ("--model", parsed.model),
                                  ("--ia-mezcla", parsed.ia_mezcla),
                                  ("--ia-entrada", parsed.ia_entrada)) if v is not None]
        mode = "ai"
    else:
        ignored = [f for f, v in (("--preset", parsed.preset),) if v]
        mode = "clean"
    if ignored:
        console.print(f"[yellow]Aviso:[/yellow] {', '.join(ignored)} solo aplica con "
                      f"--mode {mode}; se ignora.")


def _check_paths(input_path: Path, output_path: Path) -> None:
    if not input_path.exists():
        raise PathError(f"la entrada no existe: {input_path}")
    if input_path.is_file() and kind_of(input_path) == "image":
        raise PathError(f"{input_path.name} es una imagen y esta herramienta solo procesa "
                        "videos. Usa la de imagen: uv run image/enhance.py <entrada> <salida>")
    if output_path.exists() and not output_path.is_dir():
        raise PathError(f"la salida debe ser una carpeta, pero es un archivo: {output_path}")
    source, target = input_path.resolve(), output_path.resolve()
    if source.is_dir() and (target == source or target.is_relative_to(source)):
        raise PathError("la salida no puede estar dentro de la entrada ni ser la misma carpeta.")


def _run(parsed: argparse.Namespace, options: Options, console: Console) -> int:
    ahead = getattr(parsed, "prefetch", None)
    try:
        summary = run_batch(parsed.input, parsed.output, options, console=console,
                            preview_seconds=getattr(parsed, "preview_seconds", 0.0),
                            choose_seconds=getattr(parsed, "choose_seconds", 0.0),
                            debug_seed=getattr(parsed, "debug_seed", None),
                            prefetch=ahead)
    except (tools.ToolMissing, NotImplementedError) as exc:
        console.print(f"[red]Error:[/red] {exc}")
        return EXIT_MISSING
    finally:
        if ahead is not None:
            ahead.close()
    if summary.cancelled:
        return EXIT_CANCELLED
    return EXIT_FAILURES if summary.failed else EXIT_OK


def _doctor(console: Console) -> int:
    try:
        module = importlib.import_module("enhancer.doctor")
    except ModuleNotFoundError as exc:
        if exc.name != "enhancer.doctor":
            raise
        console.print("[red]El diagnóstico aún no está instalado[/red] (falta enhancer/doctor.py).")
        return EXIT_MISSING
    return int(module.main())


def _editor(args: list[str], console: Console) -> int:
    """`editor [ruta]`: serve the visual filter editor and open the browser."""
    if len(args) > 1:
        console.print("[red]Error:[/red] uso: enhance.py editor [imagen-o-video]")
        return EXIT_USAGE
    path = Path(args[0]) if args else None
    if path is not None and not path.is_file():
        console.print(f"[red]Error:[/red] no existe el archivo: {path}")
        return EXIT_USAGE
    from enhance_shared.editor.server import serve
    return serve(path, console=console)


def _benchmark(args: list[str], console: Console) -> int:
    """`benchmark [video] [--frames N] [--completo]`: tune the GPU settings for this machine."""
    parser = SpanishParser(prog="enhance.py benchmark", add_help=False,
                           usage="enhance.py benchmark [video] [--frames N] [--completo]")
    parser.add_argument("video", nargs="?", type=Path)
    parser.add_argument("--frames", type=_integer, default=30)
    parser.add_argument("--completo", action="store_true")
    parsed = parser.parse_args(args)
    if parsed.video is not None and not parsed.video.is_file():
        console.print(f"[red]Error:[/red] no existe el archivo: {parsed.video}")
        return EXIT_USAGE
    from enhancer import benchmark
    try:
        return benchmark.main(parsed.video, console, count=parsed.frames,
                              full=parsed.completo)
    except tools.ToolMissing as exc:
        console.print(f"[red]Error:[/red] {exc}")
        return EXIT_MISSING
    except KeyboardInterrupt:
        console.print("\nCancelado.")
        return EXIT_CANCELLED
