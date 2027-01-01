#!/usr/bin/env python3
"""Entry point of enhance: delegates everything to enhancer.cli."""
import sys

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
    from enhancer.cli import main

    sys.exit(main())
