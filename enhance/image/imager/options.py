"""Immutable options of a run."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from enhance_shared.grading import Grade, fingerprint

RECIPE = 2                      # bump when the recipe changes, so finished photos are redone


@dataclass(frozen=True)
class Options:
    filter_name: str | None = None
    filter_grade: Grade | None = None
    format: str = "png"                 # "png" or "jpg"
    force_deblock: bool = False
    protect: bool = True
    dry_run: bool = False
    log: bool = False
    debug: bool = False

    def fingerprint(self) -> str:
        """Stable hash of what changes the result (not dry_run, log nor debug)."""
        look = fingerprint(self.filter_grade) if self.filter_grade else None
        data = [RECIPE, self.format, self.force_deblock, self.protect, look]
        return hashlib.sha1(json.dumps(data).encode()).hexdigest()[:16]
