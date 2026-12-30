"""Arguments shared by every stage for the final encode and the audio/metadata mux."""
from __future__ import annotations

from pathlib import Path

from enhancer.options import Options
from enhancer.probe import MediaInfo

COPYABLE_AUDIO = frozenset({"aac", "mp3", "ac3", "eac3", "opus", "alac"})


def video_args(options: Options) -> list[str]:
    """HEVC 10-bit software encode at the requested quality."""
    return ["-c:v", "libx265", "-crf", str(options.crf), "-preset", "medium",
            "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1"]


def audio_args(info: MediaInfo) -> list[str]:
    """Copy compatible audio, otherwise re-encode to AAC 192k; nothing if there is no audio."""
    if not info.has_audio:
        return ["-an"]
    if info.audio_codec in COPYABLE_AUDIO:
        return ["-c:a", "copy"]
    return ["-c:a", "aac", "-b:a", "192k"]


def mux_args(audio_source: Path) -> list[str]:
    """Args that add the original as input 1 and map new video + its audio and metadata.

    The caller passes the new video as the first `-i` and then appends these.
    """
    return ["-i", str(audio_source), "-map", "0:v:0", "-map", "1:a:0?",
            "-map_metadata", "1", "-movflags", "+faststart"]
