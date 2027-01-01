"""Integration tests of the clean stage with real ffmpeg on tiny synthetic videos."""
from __future__ import annotations

import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from enhance_shared import tools
from enhance_shared.probe import MediaInfo, probe
from enhancer.options import Options
from enhancer.stages.base import StageContext
from enhancer.stages.clean import TRF_NAME, CleanStage, StabilizeUnavailable
from tests.conftest import needs_ffmpeg

pytestmark = needs_ffmpeg


def has_vidstab() -> bool:
    if shutil.which("ffmpeg") is None:
        return False
    out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True)
    return "vidstabdetect" in out.stdout

needs_vidstab = pytest.mark.skipif(not has_vidstab(), reason="ffmpeg sin libvidstab")


class Recorder:
    def __init__(self) -> None:
        self.calls: list[tuple[str, float | None]] = []
        self.events: list = []

    def __call__(self, event) -> None:
        self.events.append(event)
        self.calls.append((event.step, event.fraction))


def make_ctx(tmp_path: Path, **opts) -> tuple[StageContext, Recorder]:
    rec = Recorder()
    ctx = StageContext(Options(preset="light", **opts), tmp_path / "work", threading.Event(), rec)
    return ctx, rec


def clean(src: Path, tmp_path: Path, **opts) -> tuple[Path, MediaInfo, Recorder, MediaInfo]:
    ctx, rec = make_ctx(tmp_path, **opts)
    info = probe(src)
    dst = tmp_path / "out.mp4"
    CleanStage().run(src, dst, info, ctx)
    return dst, info, rec, probe(dst)


def test_progressive_with_audio(video_progressive, tmp_path):
    before = video_progressive.read_bytes()
    dst, info, rec, out = clean(video_progressive, tmp_path)
    assert dst.is_file()
    assert (out.width, out.height) == (info.width, info.height)
    assert out.fps == pytest.approx(info.fps, abs=0.01)
    assert out.duration == pytest.approx(info.duration, abs=1 / info.fps + 0.05)
    assert out.has_audio and out.audio_codec == "aac"
    assert video_progressive.read_bytes() == before
    assert {label for label, _ in rec.calls} == {"limpiando"}
    assert rec.calls[-1][1] is not None and rec.calls[-1][1] > 0.9


def test_interlaced_becomes_progressive(video_interlaced, tmp_path):
    assert probe(video_interlaced).interlaced
    _, info, _, out = clean(video_interlaced, tmp_path)
    assert not out.interlaced
    assert out.frame_count == info.frame_count


def test_rotated_displays_once(video_rotated, tmp_path):
    info = probe(video_rotated)
    assert info.rotation != 0
    _, _, _, out = clean(video_rotated, tmp_path)
    # autorotate bakes the rotation in: stored size is swapped, no rotation metadata remains.
    assert out.rotation == 0
    assert (out.width, out.height) == (info.height, info.width)


def test_cancel_leaves_no_output(media_dir, tmp_path):
    slow = media_dir / "slow.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "testsrc2=s=1280x720:r=25:d=60", "-c:v", "libx264", "-preset", "ultrafast",
                    slow], check=True)
    cancel = threading.Event()
    ctx = StageContext(Options(preset="strong"), tmp_path / "work", cancel,
                       lambda event: cancel.set())
    dst = tmp_path / "out.mp4"
    with pytest.raises(tools.Cancelled):
        CleanStage().run(slow, dst, probe(slow), ctx)
    assert not dst.exists()


@needs_vidstab
def test_stabilize_runs_both_passes(video_progressive, tmp_path):
    dst, info, rec, out = clean(video_progressive, tmp_path, stabilize=True)
    assert (out.width, out.height) == (info.width, info.height)
    assert (tmp_path / "work" / TRF_NAME).is_file()
    labels = [label for label, _ in rec.calls]
    assert labels[0] == "analizando movimiento" and labels[-1] == "limpiando"
    analyze = [f for label, f in rec.calls if label == "analizando movimiento"]
    clean_fr = [f for label, f in rec.calls if label == "limpiando"]
    assert max(analyze) <= 0.4 and min(clean_fr) >= 0.4 and max(clean_fr) <= 1.0


@needs_vidstab
def test_stabilize_resumes_from_trf(video_progressive, tmp_path):
    clean(video_progressive, tmp_path, stabilize=True)
    trf = tmp_path / "work" / TRF_NAME
    marker = trf.read_bytes()
    (tmp_path / "out.mp4").unlink()
    _, _, rec, out = clean(video_progressive, tmp_path, stabilize=True)
    assert out.width > 0
    assert trf.read_bytes() == marker
    assert "analizando movimiento" not in {label for label, _ in rec.calls}


def test_missing_vidstab_reports_doctor_and_no_output(video_progressive, tmp_path, monkeypatch):
    def fake_run(cmd, *, cancel, on_line=None, cwd=None):
        for line in (" TS cas  V->V  Contrast Adaptive Sharpen.", " TS bwdif V->V x"):
            on_line(line)

    monkeypatch.setattr(tools, "run", fake_run)
    ctx, _ = make_ctx(tmp_path, stabilize=True)
    dst = tmp_path / "out.mp4"
    with pytest.raises(StabilizeUnavailable, match="doctor"):
        CleanStage().run(video_progressive, dst, probe_stub(), ctx)
    assert not dst.exists() and not (tmp_path / "work").exists()


def probe_stub() -> MediaInfo:
    return MediaInfo(kind="video", width=160, height=120, duration=2.0, fps=25.0,
                     frame_count=50, interlaced=False, has_audio=False, audio_codec=None,
                     rotation=0)


def test_events_are_in_video_seconds(video_progressive, tmp_path):
    _, info, rec, _ = clean(video_progressive, tmp_path)
    last = rec.events[-1]
    assert last.unit == "s" and last.chunk is None
    assert last.total == pytest.approx(info.duration)
    assert last.done == pytest.approx(info.duration, abs=0.2)
