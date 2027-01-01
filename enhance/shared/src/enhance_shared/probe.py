"""ffprobe wrapper: turns a media file into an immutable MediaInfo."""
from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from enhance_shared import tools

PROGRESSIVE_ORDERS = frozenset({"progressive", "unknown", ""})


class ProbeError(Exception):
    """ffprobe could not read the file (Spanish message with the file name)."""


@dataclass(frozen=True)
class MediaInfo:
    kind: Literal["video", "image"]
    width: int
    height: int
    duration: float | None        # seconds; None for images
    fps: float | None             # avg_frame_rate; None for images
    frame_count: int | None       # estimated when the container does not provide it
    interlaced: bool
    has_audio: bool
    audio_codec: str | None
    rotation: int                 # 0/90/180/270, clockwise degrees needed to display upright


def probe(path: Path) -> MediaInfo:
    """Read metadata with ffprobe; raise ProbeError if the file is unreadable."""
    data = _run_ffprobe(path)
    streams = data.get("streams", [])
    video = next((s for s in streams if _is_video(s)), None)
    if video is None:
        raise ProbeError(f"No se pudo leer '{path.name}': no contiene video ni imagen.")
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    width, height = int(video.get("width", 0)), int(video.get("height", 0))
    if width <= 0 or height <= 0:
        raise ProbeError(f"No se pudo leer '{path.name}': dimensiones inválidas.")
    common = {
        "width": width, "height": height, "rotation": _rotation(video),
        "has_audio": audio is not None, "audio_codec": audio.get("codec_name") if audio else None,
    }
    if _is_image(data.get("format", {})):
        return MediaInfo(kind="image", duration=None, fps=None, frame_count=None,
                         interlaced=False, **common)
    return _video_info(data.get("format", {}), video, common)


def _video_info(fmt: dict[str, Any], video: dict[str, Any], common: dict[str, Any]) -> MediaInfo:
    duration = _float(video.get("duration")) or _float(fmt.get("duration"))
    fps = _fraction(video.get("avg_frame_rate")) or _fraction(video.get("r_frame_rate"))
    frames = _int(video.get("nb_frames"))
    if frames is None and duration and fps:
        frames = round(duration * fps)
    interlaced = video.get("field_order", "unknown") not in PROGRESSIVE_ORDERS
    return MediaInfo(kind="video", duration=duration, fps=fps, frame_count=frames,
                     interlaced=interlaced, **common)


def _run_ffprobe(path: Path) -> dict[str, Any]:
    lines: list[str] = []
    cmd = [tools.find("ffprobe"), "-v", "error", "-print_format", "json",
           "-show_format", "-show_streams", path]
    try:
        tools.run(cmd, cancel=threading.Event(), on_line=lines.append)
        return json.loads("\n".join(lines))
    except tools.ToolFailed as exc:
        raise ProbeError(f"No se pudo leer '{path.name}': {_last_line(exc)}") from exc
    except json.JSONDecodeError as exc:
        raise ProbeError(f"No se pudo leer '{path.name}': respuesta inválida de ffprobe.") from exc


def _last_line(exc: Exception) -> str:
    return str(exc).strip().splitlines()[-1] if str(exc).strip() else "error desconocido"


def _is_video(stream: dict[str, Any]) -> bool:
    return (stream.get("codec_type") == "video"
            and not stream.get("disposition", {}).get("attached_pic"))


def _is_image(fmt: dict[str, Any]) -> bool:
    name = fmt.get("format_name", "")
    return name in ("image2", "image2pipe") or name.endswith("_pipe")


def _rotation(video: dict[str, Any]) -> int:
    for side in video.get("side_data_list", []):
        if "rotation" in side:
            return int(-float(side["rotation"])) % 360
    tag = video.get("tags", {}).get("rotate")
    return int(float(tag)) % 360 if tag is not None else 0


def _float(value: Any) -> float | None:
    try:
        return float(value) if value not in (None, "N/A") else None
    except ValueError:
        return None


def _int(value: Any) -> int | None:
    number = _float(value)
    return int(number) if number else None


def _fraction(value: str | None) -> float | None:
    try:
        num, den = (value or "").split("/")
        return float(num) / float(den) if float(den) else None
    except ValueError:
        return None
