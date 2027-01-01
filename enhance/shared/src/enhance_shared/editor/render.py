"""The editor's working frame and its server-side preview, rendered by the real engine."""
from __future__ import annotations

import hashlib
import itertools
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

from enhance_shared import tools, vulkan
from enhance_shared.grading import (
    Grade,
    Measured,
    build_graph,
    ffmpeg_args,
    for_still,
    measure_frames,
    protect,
)
from enhance_shared.probe import MediaInfo, probe

PREVIEW_HEIGHT = 1080
CLIP_SECONDS = 5.0
CLIP_HEIGHT = 540
CLIP_CACHE = 8
THUMB_SIZE = 140
THUMB_MIN, THUMB_MAX = 48, 320
THUMB_CACHE = 400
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
    fps: float | None = None


def clip_window(t: float, duration: float, length: float = CLIP_SECONDS) -> tuple[float, float]:
    """(start, length) of the preview clip: `length` seconds from `t`, shifted back to end at
    the end of the video when fewer remain (`start = max(0, duration - length)`)."""
    if duration <= length:
        return 0.0, round(duration, 3)
    start = max(0.0, min(t, duration - length))
    return round(start, 3), length


@dataclass(frozen=True)
class Clip:
    path: Path
    start: float
    duration: float
    cached: bool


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
        self._generation = 0
        self._thumbs: OrderedDict[str, bytes] = OrderedDict()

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
            self._generation += 1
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
        info = FrameInfo(media.kind, source.name, duration, at, version, media.fps)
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
        grade = protect(grade, measured).grade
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

    def thumb(self, grade: Grade, size: int = THUMB_SIZE) -> tuple[bytes, bool]:
        """Small JPEG (`size` px tall) of the current frame through `grade`; (bytes, cached).

        Same engine as `render`, on the CPU path so many thumbnails stay light. Cached by
        (frame, grade, size): a new frame makes every key different."""
        size = max(THUMB_MIN, min(int(size), THUMB_MAX))
        with self._lock:
            frame, measured = self._frame, self._measured
        if frame is None:
            raise ValueError("primero carga una imagen o un video.")
        key = hashlib.sha1(f"{frame.name}|{size}|{grade!r}|{measured!r}".encode()).hexdigest()
        with self._lock:
            hit = self._thumbs.get(key)
            if hit is not None:
                self._thumbs.move_to_end(key)
                return hit, True
        grade = protect(grade, measured).grade
        graph = build_graph(for_still(grade), measured, vulkan=False)
        _, extra = ffmpeg_args(graph)
        chain = ",".join([f"scale=-2:{size}:flags=area", *([graph.chain] if graph.chain else [])])
        out = self.root / f"thumb-{next(self._counter)}.jpg"
        cmd = [tools.find("ffmpeg"), "-v", "error", "-y", "-i", frame, *extra, "-vf", chain,
               "-frames:v", "1", "-pix_fmt", "yuvj420p", "-q:v", "4", out]
        try:
            tools.run(cmd, cancel=threading.Event())
            data = out.read_bytes()
        finally:
            out.unlink(missing_ok=True)
        with self._lock:
            self._thumbs[key] = data
            while len(self._thumbs) > THUMB_CACHE:
                self._thumbs.popitem(last=False)
        return data, False

    def clip(self, grade: Grade | None, t: float, cancel: threading.Event) -> Clip:
        """A short preview clip from `t` (the same engine as the final output), cached.

        `grade=None` gives the original, only downscaled. Audio is dropped."""
        with self._lock:
            source, media, measured = self._source, self._info, self._measured
            generation = self._generation
        if source is None or media is None or media.kind != "video" or not media.duration:
            raise ValueError("los clips solo existen para videos.")
        start, length = clip_window(t, media.duration)
        recipe = "original" if grade is None else f"{grade!r}|{measured!r}"
        digest = hashlib.sha1(f"{generation}|{source}|{start:.3f}|{recipe}".encode()).hexdigest()
        folder = self.root / "clips"
        folder.mkdir(exist_ok=True)
        out = folder / f"{digest[:20]}.mp4"
        if out.exists():
            out.touch()
            return Clip(out, start, length, True)
        scale = f"scale=-2:'min({CLIP_HEIGHT},ih)':flags=bicubic"
        hardware: list[str] = []
        chain = [scale]
        if grade is not None:
            graph = build_graph(protect(grade, measured).grade, measured,
                                vulkan=vulkan.available())
            hardware, _ = ffmpeg_args(graph)
            if graph.chain:
                chain.append(graph.chain)
        chain.append("format=yuv420p")
        temporary = out.with_name(out.stem + ".part.mp4")
        cmd = [tools.find("ffmpeg"), "-v", "error", "-y", *hardware, "-ss", f"{start:.3f}",
               "-i", source, "-t", f"{length:.3f}", "-an", "-vf", ",".join(chain),
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-movflags", "+faststart",
               temporary]
        try:
            tools.run(cmd, cancel=cancel)
        except tools.Cancelled as exc:
            temporary.unlink(missing_ok=True)
            raise RenderCancelled from exc
        temporary.replace(out)
        for old in sorted(folder.glob("*.mp4"), key=lambda f: f.stat().st_mtime)[:-CLIP_CACHE]:
            old.unlink(missing_ok=True)
        return Clip(out, start, length, False)
