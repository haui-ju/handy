#!/usr/bin/env python3
"""Entry point of enhance: delegates everything to enhancer.cli."""
import sys
import traceback

MISSING_DEPS_EXIT = 3


def _guard_dependencies() -> None:
    """Exit with a friendly message if the Python dependencies are not available.

    Uses only the standard library and launches no process.
    """
    try:
        import rich  # noqa: F401

        import enhance_shared  # noqa: F401
    except ImportError:
        args = " ".join(sys.argv[1:]) or "..."
        sys.stderr.write(
            f"Faltan las dependencias de Python. Ejecuta: uv run enhance.py {args}\n"
            "(si aún no existe el entorno, ejecuta primero ../install.sh)\n"
        )
        sys.exit(MISSING_DEPS_EXIT)


if __name__ == "__main__":
    _guard_dependencies()
    from enhance_shared.hang import leave
    from enhancer.cli import main

    try:
        code = main()
    except SystemExit as exc:               # argparse: --help and usage errors
        code = exc.code if isinstance(exc.code, int) else 1
    except BaseException:  # noqa: BLE001 - report it and still end the process
        traceback.print_exc()
        code = 1
    leave(code or 0)
