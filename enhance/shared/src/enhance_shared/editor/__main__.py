"""Own command of the filter editor: `enhance-editor [imagen-o-video]`."""
from __future__ import annotations

import sys
from pathlib import Path

from rich.console import Console

from enhance_shared.editor.server import serve

USAGE = "uso: enhance-editor [imagen-o-video]"
EXIT_USAGE = 2


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    console = Console()
    if args in (["-h"], ["--help"]):
        console.print(USAGE, markup=False, highlight=False)
        return 0
    path = Path(args[0]) if args else None
    if len(args) > 1 or (path is not None and not path.is_file()):
        console.print(f"Error: {USAGE}", markup=False, highlight=False)
        return EXIT_USAGE
    return serve(path, console=console)


if __name__ == "__main__":
    sys.exit(main())
