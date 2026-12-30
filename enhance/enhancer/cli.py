"""Command line: argument parsing, path validation, `doctor` subcommand and exit codes."""
from __future__ import annotations

import argparse
import importlib
import sys
from collections.abc import Sequence
from pathlib import Path

from rich.console import Console

from enhancer import tools
from enhancer.options import Options, OptionsError
from enhancer.runner import run_batch

EXIT_OK, EXIT_FAILURES, EXIT_USAGE, EXIT_MISSING, EXIT_CANCELLED = 0, 1, 2, 3, 130

DESCRIPTION = """\
Mejora la calidad de videos y fotos en tu máquina, sin servicios en la nube.

  enhance.py <entrada> <salida> [opciones]    mejora un archivo o una carpeta
  enhance.py doctor                           revisa que todo esté instalado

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


def build_parser() -> argparse.ArgumentParser:
    parser = SpanishParser(prog="enhance.py", usage="enhance.py <entrada> <salida> [opciones]",
                           description=DESCRIPTION, add_help=False,
                           formatter_class=argparse.RawDescriptionHelpFormatter)
    parser._positionals.title = "argumentos"
    parser._optionals.title = "opciones"
    parser.add_argument("-h", "--help", action="help", help="muestra esta ayuda y termina")
    parser.add_argument("input", metavar="entrada", type=Path,
                        help="archivo o carpeta (recursiva) a mejorar")
    parser.add_argument("output", metavar="salida", type=Path,
                        help="carpeta donde se crea enhanced/")
    parser.add_argument("--mode", default="clean", help="clean (por defecto, filtros de ffmpeg) "
                        "o ai (Real-ESRGAN, escala con IA)")
    parser.add_argument("--preset", help="intensidad del modo clean: light, medium (por defecto) "
                        "o strong")
    parser.add_argument("--stabilize", action="store_true", default=None,
                        help="estabiliza el video (modo clean)")
    parser.add_argument("--scale", type=_integer, help="factor de escala del modo ai: 2 (por "
                        "defecto), 3 o 4")
    parser.add_argument("--model", help="modelo del modo ai: fast (por defecto) o quality")
    parser.add_argument("--fps", type=_integer, help="interpola cuadros hasta N fps, p. ej. 60")
    parser.add_argument("--crf", type=_integer, default=18,
                        help="calidad del encode final, 0-51, menor es mejor (por defecto 18)")
    parser.add_argument("--dry-run", action="store_true",
                        help="muestra el plan y la estimación sin procesar nada")
    parser.add_argument("--log", action="store_true",
                        help="escribe junto a cada resultado un <nombre>.log con tiempos, "
                        "comandos y un resumen para analizar la velocidad")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    console = Console()
    if args[:1] == ["doctor"]:
        return _doctor(console)
    parsed = build_parser().parse_args(args)
    try:
        options = _options_from(parsed, console)
        _check_paths(parsed.input, parsed.output)
    except (OptionsError, PathError) as exc:
        console.print(f"[red]Error:[/red] {exc}")
        return EXIT_USAGE
    return _run(parsed, options, console)


class PathError(ValueError):
    """Invalid input/output path (Spanish message)."""


def _integer(text: str) -> int:
    try:
        return int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{text}' no es un número entero.") from None


def _options_from(parsed: argparse.Namespace, console: Console) -> Options:
    _warn_ignored(parsed, console)
    given = {"preset": parsed.preset, "scale": parsed.scale, "model": parsed.model}
    extra = {key: value for key, value in given.items() if value is not None}
    return Options(mode=parsed.mode, stabilize=bool(parsed.stabilize), fps=parsed.fps,
                   crf=parsed.crf, dry_run=parsed.dry_run, log=parsed.log, **extra)


def _warn_ignored(parsed: argparse.Namespace, console: Console) -> None:
    if parsed.mode == "clean":
        ignored = [f for f, v in (("--scale", parsed.scale), ("--model", parsed.model)) if v]
        mode = "ai"
    else:
        ignored = [f for f, v in (("--preset", parsed.preset), ("--stabilize", parsed.stabilize))
                   if v]
        mode = "clean"
    if ignored:
        console.print(f"[yellow]Aviso:[/yellow] {', '.join(ignored)} solo aplica con "
                      f"--mode {mode}; se ignora.")


def _check_paths(input_path: Path, output_path: Path) -> None:
    if not input_path.exists():
        raise PathError(f"la entrada no existe: {input_path}")
    if output_path.exists() and not output_path.is_dir():
        raise PathError(f"la salida debe ser una carpeta, pero es un archivo: {output_path}")
    source, target = input_path.resolve(), output_path.resolve()
    if source.is_dir() and (target == source or target.is_relative_to(source)):
        raise PathError("la salida no puede estar dentro de la entrada ni ser la misma carpeta.")


def _run(parsed: argparse.Namespace, options: Options, console: Console) -> int:
    try:
        summary = run_batch(parsed.input, parsed.output, options, console=console)
    except (tools.ToolMissing, NotImplementedError) as exc:
        console.print(f"[red]Error:[/red] {exc}")
        return EXIT_MISSING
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
