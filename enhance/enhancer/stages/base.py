"""Stage contract shared by every processing step of the chain."""
from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from enhancer.options import Options
from enhancer.probe import MediaInfo

Report = Callable[[str, float | None], None]    # (stage label in Spanish, fraction 0..1 or None)


@dataclass(frozen=True)
class StageContext:
    options: Options
    workdir: Path                 # persistent folder owned by this stage for this file
    cancel: threading.Event
    report: Report


class Stage(Protocol):
    name: str

    def skip_reason(self, info: MediaInfo, options: Options) -> str | None:
        """None: the stage processes this file; a Spanish text: it is skipped for that reason."""
        ...

    def output_suffix(self, info: MediaInfo) -> str: ...

    def weight(self, info: MediaInfo, options: Options) -> float:
        """Estimated relative cost (roughly seconds) of processing this file with these options."""
        ...

    def run(self, src: Path, dst: Path, info: MediaInfo, ctx: StageContext) -> None: ...
