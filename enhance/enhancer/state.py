"""Progress journal so an interrupted run can continue where it stopped."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Literal

Status = Literal["pending", "done", "failed"]
STATE_DIRNAME = ".enhance"


class Journal:
    """Per-file status stored in <output>/.enhance/journal.json (atomic writes)."""

    def __init__(self, root: Path, fingerprint: str) -> None:
        self.dir = root / STATE_DIRNAME
        self.path = self.dir / "journal.json"
        self.fingerprint = fingerprint
        self.warning: str | None = None
        self.invalidated = False      # True when earlier work was dropped (options changed)
        self._files: dict[str, dict[str, str]] = {}
        self._load()

    def status(self, rel: str) -> Status:
        return self._files.get(rel, {}).get("status", "pending")  # type: ignore[return-value]

    def detail(self, rel: str) -> str:
        return self._files.get(rel, {}).get("detail", "")

    def mark(self, rel: str, status: str, detail: str = "") -> None:
        self._files[rel] = {"status": status, "detail": detail}
        self._save()

    def workdir(self, rel: str, stage: str) -> Path:
        """Persistent folder of one stage for one file; created on demand."""
        path = self._file_work(rel) / stage
        path.mkdir(parents=True, exist_ok=True)
        return path

    def has_work(self, rel: str) -> bool:
        """True when an earlier run left work for this file (it was interrupted or failed)."""
        return self._file_work(rel).is_dir()

    def work_size(self, rel: str) -> int:
        """Bytes currently used by the work folders of one file."""
        root = self._file_work(rel)
        total = 0
        for path in root.rglob("*"):
            try:
                total += path.stat().st_size if path.is_file() else 0
            except OSError:
                pass       # a frame deleted while walking
        return total

    def clear_work(self, rel: str) -> None:
        """Remove every stage folder of one file (called when it finishes well)."""
        shutil.rmtree(self._file_work(rel), ignore_errors=True)

    def _file_work(self, rel: str) -> Path:
        return self.dir / "work" / hashlib.sha1(rel.encode()).hexdigest()[:16]

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text())
            stored, files = data["fingerprint"], dict(data["files"])
        except (OSError, ValueError, KeyError, TypeError):
            self.warning = "El diario de avance está dañado: se empieza con uno vacío."
            return
        if stored == self.fingerprint:
            self._files = files
        else:
            self.invalidated = (self.dir / "work").is_dir()
            shutil.rmtree(self.dir / "work", ignore_errors=True)
            self._save()

    def _save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({"fingerprint": self.fingerprint, "files": self._files},
                                  indent=1, ensure_ascii=False))
        os.replace(tmp, self.path)
