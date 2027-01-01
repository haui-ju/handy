"""Finds media files under the input and maps each one to its mirrored output path."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from enhance_shared.media import Kind, list_media
from enhance_shared.probe import MediaInfo
from enhancer.stages.base import Stage

OUTPUT_DIRNAME = "enhanced"


@dataclass(frozen=True)
class Job:
    src: Path
    rel: str                       # posix path relative to the input root; the journal key
    dst: Path                      # final output path under <output>/enhanced/
    kind: Kind


def discover(input_path: Path, output_root: Path, chain: list[Stage]) -> list[Job]:
    """List the media under `input_path` in a stable order with their output paths."""
    base = input_path.resolve()
    base = base.parent if base.is_file() else base
    found = list_media(input_path, output_root)
    entries = [(p, p.relative_to(base), kind) for p, kind in found]
    clashes = Counter(_target_key(rel) for _, rel, _ in entries)
    enhanced = output_root.resolve() / OUTPUT_DIRNAME
    return [_job(p, rel, kind, enhanced, chain, clashes[_target_key(rel)] > 1)
            for p, rel, kind in entries]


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
