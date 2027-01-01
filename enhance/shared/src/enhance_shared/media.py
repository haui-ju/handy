"""Finds the media files under an input path."""
from __future__ import annotations

from collections.abc import Container
from pathlib import Path
from typing import Literal

from enhance_shared.formats import IMAGE_FORMATS, VIDEO_FORMATS

Kind = Literal["video", "image"]


def kind_of(path: Path) -> Kind | None:
    """Classify by extension (case-insensitive); None if it is not media."""
    suffix = path.suffix.lower()
    if suffix in VIDEO_FORMATS:
        return "video"
    return "image" if suffix in IMAGE_FORMATS else None


def list_files(input_path: Path, formats: Container[str],
               output_root: Path | None = None) -> list[Path]:
    """Files with an extension in `formats` (case-insensitive), sorted: the input itself if it
    is a file, or the first level of a folder (no subfolders, hidden entries or anything
    inside `output_root`)."""
    input_path = input_path.resolve()
    if input_path.is_file():
        found = [input_path]
    else:
        excluded = output_root.resolve() if output_root else None
        found = [p for p in input_path.iterdir()
                 if p.is_file() and not p.name.startswith(".")
                 and not (excluded and p.resolve().is_relative_to(excluded))]
    return sorted(p for p in found if p.suffix.lower() in formats)


def list_media(input_path: Path, output_root: Path) -> list[tuple[Path, Kind]]:
    """`list_files` for videos and photos alike, as (path, kind)."""
    found = list_files(input_path, VIDEO_FORMATS.keys() | IMAGE_FORMATS.keys(), output_root)
    return [(p, kind) for p in found if (kind := kind_of(p))]
