"""Discovery and dry-run planning over synthetic videos of varied lengths and orientations."""
from __future__ import annotations

import os

import pytest
from rich.console import Console

from enhancer import runner
from enhancer.frames import plan_chunks
from enhancer.options import Options
from tests.conftest import _ffmpeg, needs_ffmpeg
from tests.fakes import FakeStage, NullUI

pytestmark = needs_ffmpeg

# name -> (width, height, seconds, chunks of CHUNK_SECONDS)
CLIPS = {
    "corto_horizontal.mp4": (160, 90, 2, 1),
    "medio_vertical.MP4": (90, 160, 8, 1),
    "largo_cuadrado.mov": (96, 96, 35, 4),
}


@pytest.fixture(scope="module")
def clips(tmp_path_factory: pytest.TempPathFactory):
    folder = tmp_path_factory.mktemp("clips")
    for name, (width, height, seconds, _) in CLIPS.items():
        _ffmpeg("-f", "lavfi", "-i", f"testsrc=s={width}x{height}:r=5:d={seconds}",
                "-c:v", "libx264", "-preset", "ultrafast", folder / name)
    return folder


def test_plan_follows_duration_and_orientation(clips, tmp_path):
    chain = [FakeStage()]
    items = runner.plan_items(runner.discover(clips, tmp_path / "out", chain), chain, Options())
    assert {i.job.rel for i in items} == set(CLIPS)
    for item in items:
        width, height, seconds, chunks = CLIPS[item.job.rel]
        assert item.runs and item.info is not None
        assert (item.info.width, item.info.height) == (width, height)
        assert item.info.duration == pytest.approx(seconds, abs=0.3)
        assert item.weight == pytest.approx(seconds, abs=0.3)
        assert len(plan_chunks(item.info)) == chunks


def test_dry_run_lists_every_clip_and_writes_nothing(clips, tmp_path):
    console = Console(record=True, width=120, file=open(os.devnull, "w"))
    runner.run_batch(clips, tmp_path / "out", Options(dry_run=True), chain=[FakeStage()],
                     screen=NullUI(), console=console)
    text = console.export_text()
    for name, (width, height, *_) in CLIPS.items():
        assert name in text and f"{width}x{height}" in text
    assert not (tmp_path / "out").exists()
