"""`--filtro` without a name: previews on the photos themselves and the interactive choice."""
from __future__ import annotations

import tempfile
from collections.abc import Callable
from pathlib import Path

from PIL import Image
from rich.console import Console

from enhance_shared import preview
from enhance_shared.debug import Debug, NullDebug
from enhance_shared.formats import IMAGE_FORMATS
from enhance_shared.grading import FilterSet
from enhance_shared.media import list_files
from imager import photo

SAMPLES = 3


def _upright_copies(sources: list[Path], folder: Path) -> None:
    """Small upright PNGs: the shared previews use ffmpeg, which may ignore EXIF or HEIC."""
    for number, source in enumerate(sources, 1):
        image = Image.fromarray(photo.to_uint(photo.load(source).rgb, 8))
        image.thumbnail((preview.MAX_SIDE, preview.MAX_SIDE))
        image.save(folder / f"{number}.png")


def ask(input_path: Path, output: Path, filters: FilterSet, console: Console, *,
        protect: bool, debug: Debug | None = None,
        answer: Callable[[str], str] = input) -> str:
    """Write `<output>/filtros/`, show the recommendation and return the chosen filter name."""
    sources = list_files(input_path, IMAGE_FORMATS, output)[:SAMPLES]
    recommended: dict[str, str] = {}
    warnings: dict[str, str] = {}
    with tempfile.TemporaryDirectory(prefix="enhance-photos-") as tmp:
        _upright_copies(sources, Path(tmp))
        folder = preview.generate(Path(tmp), output, filters.filters, console=console,
                                  recommended=recommended, warnings=warnings,
                                  protection=protect, debug=debug or NullDebug())
    return preview.choose(filters.filters, folder, console, ask=answer,
                          recommended=recommended, warnings=warnings)
