"""Command line of the photo tool: arguments, path checks, filters, retries and exit codes."""
from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from rich.console import Console

from enhance_shared import preview, tools
from enhance_shared.debug import Debug
from enhance_shared.formats import IMAGE_FORMATS
from enhance_shared.grading import DEFAULT_LUT_DIRS, FILTERS_DIR, FilterSet, load_filters
from enhance_shared.hang import restart_args
from enhance_shared.media import kind_of, list_files
from imager import doctor, engine, photo, pipeline, previews, runner
from imager.options import Options

EXIT_OK, EXIT_FAILURES, EXIT_USAGE, EXIT_MISSING, EXIT_CANCELLED = 0, 1, 2, 3, 130
ASK = "\0ask"                           # value of a bare `--filtro`
RESTART_ENV = "ENHANCE_IMAGE_RESTART"   # set when the process restarts after a GPU hang
ENTRY = Path(__file__).resolve().parent.parent / "enhance.py"

DESCRIPTION = """\
Mejora fotos en tu máquina con la máxima calidad, sin servicios en la nube.

  enhance.py <entrada> <salida> [opciones]    mejora una foto o una carpeta
  enhance.py doctor                           revisa que todo esté instalado

La entrada nunca se modifica. Los resultados quedan en <salida>/enhanced/.
Ctrl+C detiene; repite el mismo comando para continuar con las que faltan."""


class UsageError(ValueError):
    """Bad paths, options or filter (Spanish message)."""


class SpanishParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        if message.startswith("the following arguments are required"):
            message = "faltan la entrada (foto o carpeta) y la carpeta de salida."
        self.exit(EXIT_USAGE, f"Error: {message}\nUsa --help para ver las opciones.\n")

    def format_help(self) -> str:
        return super().format_help().replace("usage:", "uso:", 1)


def build_parser(filters: FilterSet) -> argparse.ArgumentParser:
    epilog = "\n".join(["filtros disponibles (../shared/filtros/):",
                        *(f"  {n:<16} {g.description}" for n, g in filters.filters.items()),
                        *(f"  (con error) {m}" for m in filters.errors.values())])
    parser = SpanishParser(prog="enhance.py", usage="enhance.py <entrada> <salida> [opciones]",
                           description=DESCRIPTION, epilog=epilog, add_help=False,
                           formatter_class=argparse.RawDescriptionHelpFormatter)
    parser._positionals.title = "argumentos"
    parser._optionals.title = "opciones"
    add = parser.add_argument
    add("-h", "--help", action="help", help="muestra esta ayuda y termina")
    add("input", metavar="entrada", type=Path,
        help="foto, o carpeta con fotos (solo su primer nivel)")
    add("output", metavar="salida", type=Path, help="carpeta donde se crea enhanced/")
    add("--filtro", nargs="?", const=ASK, metavar="NOMBRE",
        help="acabado de color; sin nombre genera vistas previas sobre tu foto y pregunta")
    add("--sin-proteccion", action="store_true",
        help="aplica el filtro tal cual, sin proteger luces ni sombras")
    add("--formato", choices=("png", "jpg"), default="png",
        help="png sin pérdida (por defecto) o jpg de alta calidad")
    add("--quitar-jpeg", action="store_true",
        help="limpia los bloques JPEG aunque no se detecten (fotos ya reescaladas)")
    add("--dry-run", action="store_true", help="muestra el plan y la estimación sin procesar")
    add("--log", action="store_true", help="escribe <nombre>.log junto a cada resultado")
    add("--debug", action="store_true",
        help="escribe además <nombre>.debug.log con el diagnóstico (activa --log)")
    return parser


def _check_paths(input_path: Path, output: Path) -> None:
    if not input_path.exists():
        raise UsageError(f"la entrada no existe: {input_path}")
    if input_path.is_file() and input_path.suffix.lower() not in IMAGE_FORMATS:
        if kind_of(input_path) == "video":
            raise UsageError(f"{input_path.name} es un video. Usa la herramienta de video: "
                             "uv run video/enhance.py <entrada> <salida>")
        raise UsageError(f"{input_path.name} no es una imagen de un formato admitido "
                         f"({', '.join(IMAGE_FORMATS)}).")
    if output.exists() and not output.is_dir():
        raise UsageError(f"la salida debe ser una carpeta, pero es un archivo: {output}")
    source, target = input_path.resolve(), output.resolve()
    if source.is_dir() and (target == source or target.is_relative_to(source)):
        raise UsageError("la salida no puede estar dentro de la entrada ni ser la misma carpeta.")
    if not list_files(input_path, IMAGE_FORMATS, output):
        raise UsageError("no hay fotos en la entrada (las subcarpetas se ignoran).")


def _options(parsed: argparse.Namespace, filters: FilterSet, console: Console,
             seed: Debug | None) -> Options:
    name, grade = parsed.filtro, None
    if name == ASK:
        if not sys.stdin.isatty():
            raise UsageError("--filtro sin nombre necesita una terminal interactiva; "
                             "indica el filtro con --filtro <nombre>.")
        name = previews.ask(parsed.input, parsed.output, filters, console,
                            protect=not parsed.sin_proteccion, debug=seed)
    if name is not None:
        grade = filters.filters.get(name)
        if grade is None:
            detail = filters.errors.get(f"{name}.yaml") or (
                "Filtros disponibles: " + ", ".join(filters.filters))
            raise UsageError(f"no existe el filtro '{name}' o es inválido. {detail}")
    return Options(filter_name=name, filter_grade=grade, format=parsed.formato,
                   force_deblock=parsed.quitar_jpeg, protect=not parsed.sin_proteccion,
                   dry_run=parsed.dry_run, log=parsed.log, debug=parsed.debug)


def _restart(args: list[str]) -> None:
    """Replace this process: the only safe way out of a hung GPU request."""
    os.environ[RESTART_ENV] = "1"
    sys.stdout.flush()
    os.execv(sys.executable, [sys.executable, str(ENTRY), *args])


def main(argv: Sequence[str] | None = None, *,
         networks: pipeline.Networks | None = None,
         restart: Callable[[list[str]], None] = _restart) -> int:
    """`networks` replaces the OpenVINO engine (tests)."""
    args = list(sys.argv[1:] if argv is None else argv)
    console = Console()
    if args[:1] == ["doctor"]:
        return doctor.main(console)
    filters = load_filters(FILTERS_DIR, DEFAULT_LUT_DIRS)
    parsed = build_parser(filters).parse_args(args)
    seed = Debug() if parsed.debug else None
    try:
        _check_paths(parsed.input, parsed.output)
        options = _options(parsed, filters, console, seed)
        if options.dry_run:
            runner.dry_run(parsed.input, parsed.output, options, console)
            return EXIT_OK
        if networks is None:
            reason = engine.unavailable()
            if reason:
                console.print(f"Error: {reason}", highlight=False, markup=False)
                return EXIT_MISSING
            networks = engine.Engine()
        summary = runner.run(parsed.input, parsed.output, options, networks, console,
                             resumed=RESTART_ENV in os.environ, seed=seed)
    except (UsageError, preview.PreviewError, photo.PhotoError) as exc:
        console.print(f"Error: {exc}", highlight=False, markup=False)
        return EXIT_USAGE
    except (KeyboardInterrupt, EOFError):
        console.print("\nCancelado. Repite el mismo comando para continuar.")
        return EXIT_CANCELLED
    except engine.GpuHang as exc:
        console.print(f"Aviso: {exc}. Reiniciando para reintentar...", highlight=False,
                      markup=False)
        restart(restart_args(args, options.filter_name))
        return EXIT_FAILURES
    except (tools.ToolMissing, tools.ToolFailed) as exc:
        console.print(f"Error: {exc}", highlight=False, markup=False)
        return EXIT_MISSING
    runner.print_summary(summary, parsed.output, console)
    if summary.cancelled:
        console.print("Detenido. Repite el mismo comando para continuar.")
        return EXIT_CANCELLED
    return EXIT_FAILURES if summary.failed else EXIT_OK
