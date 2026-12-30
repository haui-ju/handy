"""Finds media files under the input and maps each one to its mirrored output path."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from enhancer.probe import MediaInfo
from enhancer.stages.base import Stage

Kind = Literal["video", "image"]
VIDEO_EXTENSIONS = frozenset({
    ".mp4", ".mov", ".m4v", ".mkv", ".avi", ".mts", ".m2ts", ".3gp", ".webm", ".mpg", ".mpeg",
    ".wmv",
})
IMAGE_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".heic"})
OUTPUT_DIRNAME = "enhanced"


@dataclass(frozen=True)
class Job:
    src: Path
    rel: str                       # posix path relative to the input root; the journal key
    dst: Path                      # final output path under <output>/enhanced/
    kind: Kind


def kind_of(path: Path) -> Kind | None:
    """Classify by extension (case-insensitive); None if it is not media."""
    suffix = path.suffix.lower()
    if suffix in VIDEO_EXTENSIONS:
        return "video"
    return "image" if suffix in IMAGE_EXTENSIONS else None


def discover(input_path: Path, output_root: Path, chain: list[Stage]) -> list[Job]:
    """List the media under `input_path` in a stable order with their output paths."""
    input_path = input_path.resolve()
    base = input_path.parent if input_path.is_file() else input_path
    found = sorted((p, kind) for p in _walk(input_path, output_root.resolve())
                   if (kind := kind_of(p)))
    entries = [(p, p.relative_to(base), kind) for p, kind in found]
    clashes = Counter(_target_key(rel) for _, rel, _ in entries)
    enhanced = output_root.resolve() / OUTPUT_DIRNAME
    return [_job(p, rel, kind, enhanced, chain, clashes[_target_key(rel)] > 1)
            for p, rel, kind in entries]


def _walk(input_path: Path, output_root: Path) -> list[Path]:
    if input_path.is_file():
        return [input_path]
    files: list[Path] = []
    for path in input_path.rglob("*"):
        if any(part.startswith(".") for part in path.relative_to(input_path).parts):
            continue
        if path.is_file() and not path.resolve().is_relative_to(output_root):
            files.append(path)
    return files


def _target_key(rel: Path) -> tuple[Path, str]:
    return rel.parent, rel.stem.lower()


def _job(src: Path, rel: Path, kind: Kind, enhanced: Path, chain: list[Stage],
         clash: bool) -> Job:
    name = rel.name if clash else rel.stem
    dst = enhanced / rel.parent / f"{name}{_output_suffix(kind, chain)}"
    return Job(src=src, rel=rel.as_posix(), dst=dst, kind=kind)


def _output_suffix(kind: Kind, chain: list[Stage]) -> str:
    """Suffix the last stage produces for this kind of media."""
    if not chain:
        return ".mp4" if kind == "video" else ".png"
    return chain[-1].output_suffix(_placeholder_info(kind))


def _placeholder_info(kind: Kind) -> MediaInfo:
    """Minimal MediaInfo used only to ask a stage for its output suffix."""
    video = kind == "video"
    return MediaInfo(kind=kind, width=1, height=1,
                     duration=1.0 if video else None, fps=25.0 if video else None,
                     frame_count=25 if video else None, interlaced=False, has_audio=False,
                     audio_codec=None, rotation=0)
