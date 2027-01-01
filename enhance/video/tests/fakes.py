"""Test doubles: a fake stage that copies files and a silent UI."""
from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path

from enhance_shared.probe import MediaInfo
from enhance_shared.tools import Cancelled
from enhancer.options import Options
from enhancer.stages.base import Progress, StageContext
from enhancer.ui import Summary


class FakeStage:
    """Copies src to dst; can skip images, fail or cancel on chosen file names."""

    def __init__(self, name: str = "fake", *, skip_images: bool = False,
                 fail_on: tuple[str, ...] = (), cancel_on: tuple[str, ...] = (),
                 skip_narrow: bool = False,
                 weight: Callable[[MediaInfo], float] | None = None) -> None:
        self.name = name
        self.skip_images = skip_images
        self.skip_narrow = skip_narrow
        self.fail_on = fail_on
        self.cancel_on = cancel_on
        self._weight = weight or (lambda info: info.duration or 1.0)
        self.processed: list[str] = []
        self.sources: list[Path] = []

    def skip_reason(self, info: MediaInfo, options: Options) -> str | None:
        if self.skip_images and info.kind == "image":
            return "las fotos solo se mejoran con --mode ai"
        if self.skip_narrow and info.width < 100:
            return "demasiado angosto"
        return None

    def output_suffix(self, info: MediaInfo) -> str:
        return ".mp4" if info.kind == "video" else ".png"

    def weight(self, info: MediaInfo, options: Options) -> float:
        return self._weight(info)

    def run(self, src: Path, dst: Path, info: MediaInfo, ctx: StageContext) -> None:
        self.sources.append(src)
        ctx.report(Progress("copiando", 0.5))
        if src.name in self.fail_on:
            raise RuntimeError(f"fallo simulado en {src.name}")
        if src.name in self.cancel_on:
            dst.write_bytes(b"partial")
            ctx.cancel.set()
            raise Cancelled()
        shutil.copyfile(src, dst)
        self.processed.append(src.name)
        ctx.report(Progress("copiando", 1.0))


class NullUI:
    """Records events instead of drawing them."""

    def __init__(self) -> None:
        self.events: list[tuple] = []
        self.summary: Summary | None = None

    def start_file(self, name: str, meta=None) -> None:
        self.events.append(("start", name))
        self.metas: dict = getattr(self, "metas", {})
        self.metas[name] = meta

    def report(self, name: str, progress: Progress) -> None:
        self.events.append(("report", name, progress.step, progress.fraction))
        self.progress_events = getattr(self, "progress_events", [])
        self.progress_events.append(progress)

    def progress(self, fraction: float, eta_seconds: float | None) -> None:
        self.events.append(("progress", fraction, eta_seconds))

    def finish_file(self, name: str, status: str, detail: str) -> None:
        self.events.append(("finish", name, status, detail))

    def notice(self, text: str) -> None:
        self.events.append(("notice", text))

    def close(self, summary: Summary) -> None:
        self.summary = summary
