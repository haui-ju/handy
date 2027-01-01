"""One-time measurement of white balance and levels."""
from __future__ import annotations

import subprocess
import threading
from pathlib import Path

import pytest

from enhance_shared import tools
from enhance_shared.grading import measure, measure_frames
from enhance_shared.probe import probe
from tests.conftest import needs_ffmpeg


def _video(path: Path, c0: str, c1: str) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"gradients=s=160x120:d=2:r=25:c0={c0}:c1={c1}:x0=0:y0=0:x1=160:y1=0"
                    ":nb_colors=2:speed=0", "-c:v", "libx264", str(path)], check=True)
    return path


def _run(cmd) -> None:
    tools.run(cmd, cancel=threading.Event())


@pytest.fixture(scope="module")
def green(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _video(tmp_path_factory.mktemp("a") / "green.mp4", "0x405040", "0xc0d0c0")


@pytest.fixture(scope="module")
def neutral(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _video(tmp_path_factory.mktemp("b") / "neutral.mp4", "0x404040", "0xc0c0c0")


@needs_ffmpeg
def test_green_cast_reduces_green_within_limit(green: Path) -> None:
    measured = measure(green, probe(green), _run)
    red, grn, blue = measured.gains
    assert grn < 1 < red and grn < 1 < blue or grn < min(red, blue)
    assert all(0.9 <= g <= 1.1 for g in measured.gains)


@needs_ffmpeg
def test_neutral_gains_are_near_one(neutral: Path) -> None:
    gains = measure(neutral, probe(neutral), _run).gains
    assert all(abs(g - 1) < 0.03 for g in gains)


@needs_ffmpeg
def test_levels_are_limited(neutral: Path) -> None:
    measured = measure(neutral, probe(neutral), _run)
    assert 0 <= measured.black <= 0.12 and 0.88 <= measured.white <= 1


@needs_ffmpeg
def test_accepts_stage_context_like_object(green: Path) -> None:
    class Ctx:
        def run(self, cmd) -> None:
            _run(cmd)

    assert measure(green, probe(green), Ctx(), samples=2).gains[1] < 1


@needs_ffmpeg
def test_measure_frames(green: Path, tmp_path: Path) -> None:
    frame = tmp_path / "f.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(green), "-frames:v", "1",
                    str(frame)], check=True)
    assert measure_frames([frame]).gains[1] < 1
