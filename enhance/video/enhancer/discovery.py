"""Finds the videos of the input and maps each one to its output path."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from enhance_shared.formats import VIDEO_FORMATS
from enhance_shared.media import Kind, list_files
from enhance_shared.probe import MediaInfo
from enhancer.stages.base import Stage

OUTPUT_DIRNAME = "enhanced"


@dataclass(frozen=True)
class Job:
    src: Path
    rel: str                       # file name; the journal key
    dst: Path                      # final output path under <output>/enhanced/
    kind: Kind


def discover(input_path: Path, output_root: Path, chain: list[Stage]) -> list[Job]:
    """The video given, or the first-level videos of a folder, with their output paths."""
    found = list_files(input_path, VIDEO_FORMATS, output_root)
    clashes = Counter(p.stem.lower() for p in found)
    enhanced = output_root.resolve() / OUTPUT_DIRNAME
    return [_job(p, enhanced, chain, clashes[p.stem.lower()] > 1) for p in found]


def _job(src: Path, enhanced: Path, chain: list[Stage], clash: bool) -> Job:
    name = src.name if clash else src.stem
    dst = enhanced / f"{name}{_output_suffix('video', chain)}"
    return Job(src=src, rel=src.name, dst=dst, kind="video")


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
