"""What is already done in an output folder, to continue after Ctrl+C or a GPU hang."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class Journal:
    """`<output>/.enhance/imagen.json`, written atomically after every change."""

    def __init__(self, output: Path, fingerprint: str) -> None:
        self.path = output / ".enhance" / "imagen.json"
        self.fingerprint = fingerprint
        try:
            self._files: dict[str, dict[str, Any]] = json.loads(
                self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self._files = {}

    def _stamp(self, src: Path) -> list[Any]:
        stat = src.stat()
        return [self.fingerprint, stat.st_size, stat.st_mtime_ns]

    def done(self, src: Path, dst: Path) -> bool:
        entry = self._files.get(src.name, {})
        return (entry.get("status") == "done" and entry.get("stamp") == self._stamp(src)
                and dst.exists())

    def hangs(self, src: Path) -> int:
        return int(self._files.get(src.name, {}).get("hangs", 0))

    def mark(self, src: Path, status: str, *, hangs: int | None = None) -> None:
        count = self.hangs(src) if hangs is None else hangs
        self._files[src.name] = {"status": status, "stamp": self._stamp(src), "hangs": count}
        self._write()

    def reset_hangs(self) -> None:
        for entry in self._files.values():
            entry["hangs"] = 0
        if self._files:
            self._write()

    def _write(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        partial = self.path.with_suffix(".tmp")
        partial.write_text(json.dumps(self._files, indent=1), encoding="utf-8")
        partial.replace(self.path)
