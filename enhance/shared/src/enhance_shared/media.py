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
    """The media file itself, or every one under the folder (hidden entries and anything inside
    `output_root` are left out), sorted by path, as (path, kind)."""
    input_path = input_path.resolve()
    if input_path.is_file():
        found = [input_path]
    else:
        excluded = output_root.resolve()
        found = [p for p in input_path.rglob("*")
                 if p.is_file() and not p.resolve().is_relative_to(excluded)
                 and not any(x.startswith(".") for x in p.relative_to(input_path).parts)]
    return [(p, kind) for p in sorted(found) if (kind := kind_of(p))]
