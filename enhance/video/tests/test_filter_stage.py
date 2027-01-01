"""FilterStage with real ffmpeg on tiny synthetic media."""
from __future__ import annotations

import subprocess
import threading
from pathlib import Path

import numpy as np
import pytest

from enhance_shared import vulkan
from enhance_shared.grading import DEFAULT_LUT_DIRS, FILTERS_DIR, load_filters
from enhance_shared.probe import probe
from enhancer.options import Options
from enhancer.stages.base import StageContext
from enhancer.stages.filter import STEP_APPLY, STEP_MEASURE, FilterStage
from tests.conftest import needs_ffmpeg

pytestmark = needs_ffmpeg
FILTERS = load_filters(FILTERS_DIR, DEFAULT_LUT_DIRS).filters


@pytest.fixture(autouse=True)
def cpu_only(monkeypatch):
    monkeypatch.setattr(vulkan, "available", lambda: False)


def options(name: str, **kwargs) -> Options:
    return Options(filter_name=name, filter_grade=FILTERS[name], **kwargs)


def run_stage(src: Path, tmp_path: Path, opts: Options, suffix: str):
    events: list = []
    ctx = StageContext(opts, tmp_path / "work", threading.Event(), events.append)
    dst = tmp_path / f"out{suffix}"
    FilterStage().run(src, dst, probe(src), ctx)
    return dst, events


def mean_rgb(path: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-frames:v", "1", "-vf",
                          "scale=64:48", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, 3).mean(axis=0)


def edge_energy(path: Path) -> float:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-frames:v", "1", "-f",
                          "rawvideo", "-pix_fmt", "gray"] + ["-"],
                         capture_output=True, check=True).stdout
    info = probe(path)
    gray = np.frombuffer(raw, np.uint8).reshape(info.height, info.width).astype(float)
    return float(np.abs(np.diff(gray, axis=1)).mean())


def test_video_keeps_resolution_fps_duration_and_audio(video_progressive, tmp_path):
    dst, events = run_stage(video_progressive, tmp_path, options("invierno"), ".mp4")
    before, after = probe(video_progressive), probe(dst)
    assert (after.width, after.height) == (before.width, before.height)
    assert after.fps == pytest.approx(before.fps, abs=0.01)
    assert after.duration == pytest.approx(before.duration, abs=0.1)
    assert after.has_audio
    steps = [e.step for e in events]
    assert STEP_MEASURE in steps and STEP_APPLY in steps
    assert all(0.0 <= e.fraction <= 1.0 for e in events)


@pytest.fixture
def ramp(tmp_path) -> Path:
    """Neutral gray ramp, 2 s: a clean subject to measure brightness and tint."""
    out = tmp_path / "ramp.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "nullsrc=s=160x120:r=25:d=2,format=yuv420p,"
                    "geq=lum='20+X*180/W':cb=128:cr=128", "-c:v", "libx264", out], check=True)
    return out


def test_invierno_is_brighter_and_cooler(ramp, tmp_path):
    dst, _ = run_stage(ramp, tmp_path, options("invierno"), ".mp4")
    before, after = mean_rgb(ramp), mean_rgb(dst)
    assert after.mean() > before.mean()
    assert after[0] / after[2] < before[0] / before[2]


def test_realce_raises_edge_energy(video_progressive, tmp_path):
    from enhance_shared.grading import Grade
    from enhance_shared.grading.schema import Detail, Sharpen
    sharp = Grade(name="realce", detalle=Detail(enfoque=Sharpen(cantidad=150)))
    opts = Options(filter_name="realce", filter_grade=sharp)
    dst, _ = run_stage(video_progressive, tmp_path, opts, ".mp4")
    assert edge_energy(dst) > edge_energy(video_progressive)


def test_photo_is_written_as_png(image_png, tmp_path):
    dst, _ = run_stage(image_png, tmp_path, options("cine"), ".png")
    info = probe(dst)
    assert info.kind == "image" and (info.width, info.height) == (64, 48)
    assert dst.read_bytes()[:4] == b"\x89PNG"


def test_normal_is_skipped():
    from enhance_shared.grading import Grade
    info = probe_placeholder()
    normal = Options(filter_name="normal", filter_grade=Grade(name="normal"))
    assert FilterStage().skip_reason(info, normal) == "sin filtro"
    assert FilterStage().skip_reason(info, Options()) == "sin filtro"
    assert FilterStage().skip_reason(info, options("invierno")) is None


def probe_placeholder():
    from enhance_shared.probe import MediaInfo
    return MediaInfo("video", 1920, 1080, 10.0, 30.0, 300, False, True, "aac", 0)


def test_weight_grows_with_duration_and_expensive_controls():
    from dataclasses import replace

    from enhance_shared.grading import Grade
    from enhance_shared.grading.schema import Detail, NoiseReduction
    info = probe_placeholder()
    stage = FilterStage()
    longer = replace(info, duration=20.0)
    assert stage.weight(longer, options("natural")) == pytest.approx(
        2 * stage.weight(info, options("natural")))
    heavy = Grade(name="h", detalle=Detail(reduccion_ruido=NoiseReduction(
        luminancia=30, calidad="alta")))
    assert stage.weight(info, Options(filter_name="h", filter_grade=heavy)) > \
        stage.weight(info, options("natural"))
