"""The editor's working frame and its server-side preview, rendered by the real engine."""
from __future__ import annotations

import itertools
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from enhancer import tools, vulkan
from enhancer.grading import (
    Grade,
    Measured,
    build_graph,
    ffmpeg_args,
    for_still,
    measure_frames,
)
from enhancer.probe import MediaInfo, probe

PREVIEW_HEIGHT = 1080
JPEG_QUALITY = "3"
DEFAULT_POSITION = 0.5
SCALE = f"scale=-2:'min({PREVIEW_HEIGHT},ih)'"


class RenderCancelled(Exception):
    """A newer render replaced this one."""


@dataclass(frozen=True)
class FrameInfo:
    kind: str
    name: str
    duration: float | None
    t: float
    version: int


class Workspace:
    """One loaded image or video and its current downscaled frame (thread-safe)."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._lock = threading.Lock()
        self._counter = itertools.count(1)
        self._source: Path | None = None
        self._info: MediaInfo | None = None
        self._frame: Path | None = None
        self._measured: Measured | None = None
        self._frame_info: FrameInfo | None = None

    @property
    def info(self) -> FrameInfo | None:
        return self._frame_info

    @property
    def frame(self) -> Path | None:
        return self._frame

    def load(self, source: Path, t: float | None = None) -> FrameInfo:
        """Make `source` the current file and extract one frame (default: the middle)."""
        media = probe(source)
        with self._lock:
            self._source, self._info = source, media
        return self.seek(t)

    def seek(self, t: float | None = None) -> FrameInfo:
        """Extract the frame at `t` seconds (videos) and measure it for the auto corrections."""
        source, media = self._source, self._info
        if source is None or media is None:
            raise ValueError("no hay una imagen o un video cargado.")
        duration = media.duration if media.kind == "video" else None
        at = self._clamp(t, duration)
        version = next(self._counter)
        out = self.root / f"frame-{version}.png"
        seek = ["-ss", f"{at:.3f}"] if duration else []
        tools.run([tools.find("ffmpeg"), "-v", "error", "-y", *seek, "-i", source,
                   "-frames:v", "1", "-vf", SCALE, out], cancel=threading.Event())
        measured = measure_frames([out])
        info = FrameInfo(media.kind, source.name, duration, at, version)
        with self._lock:
            old, self._frame, self._measured, self._frame_info = self._frame, out, measured, info
        if old is not None:
            old.unlink(missing_ok=True)
        return info

    @staticmethod
    def _clamp(t: float | None, duration: float | None) -> float:
        if not duration:
            return 0.0
        wanted = duration * DEFAULT_POSITION if t is None else t
        return max(0.0, min(wanted, max(duration - 0.1, 0.0)))

    def render(self, grade: Grade, cancel: threading.Event) -> tuple[bytes, float]:
        """Render the current frame through the grade; returns (JPEG bytes, seconds)."""
        with self._lock:
            frame, measured = self._frame, self._measured
        if frame is None:
            raise ValueError("primero carga una imagen o un video.")
        start = time.monotonic()
        graph = build_graph(for_still(grade), measured, vulkan=vulkan.available())
        hardware, extra = ffmpeg_args(graph)
        chain = ["-vf", graph.chain] if graph.chain else []
        out = self.root / f"render-{next(self._counter)}.jpg"
        cmd = [tools.find("ffmpeg"), "-v", "error", "-y", *hardware, "-i", frame, *extra, *chain,
               "-pix_fmt", "yuvj420p", "-q:v", JPEG_QUALITY, out]
        try:
            tools.run(cmd, cancel=cancel)
        except tools.Cancelled as exc:
            raise RenderCancelled from exc
        try:
            return out.read_bytes(), time.monotonic() - start
        finally:
            out.unlink(missing_ok=True)
