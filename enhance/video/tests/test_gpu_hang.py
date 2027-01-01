"""GPU robustness of the streaming engine, with fake engines: tiles, one AI at a time, restart
after a hang and an exit that never blocks."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from collections.abc import Iterable, Iterator
from pathlib import Path

import numpy as np
import pytest

from enhance_shared import hang
from enhance_shared.probe import probe
from enhancer import ai_openvino, cli, stream, tiles
from tests.test_stream import FakeEngine, make_ctx, setup


def x4(frame: np.ndarray) -> np.ndarray:
    return frame.repeat(4, axis=0).repeat(4, axis=1)


# --- Tiles --------------------------------------------------------------------------------
@pytest.mark.parametrize(("height", "width", "count"), [
    (360, 640, 1), (1280, 720, 2), (720, 1280, 2), (1080, 1920, 4)])
def test_layout_covers_the_frame_with_overlap(height, width, count):
    layout = tiles.layout(height, width)
    if count == 1:
        assert layout is None
        return
    assert layout.count == count
    for size, length, origins in ((height, layout.tile_height, layout.tops),
                                  (width, layout.tile_width, layout.lefts)):
        assert origins[0] == 0 and origins[-1] + length == size and length % 2 == 0
        assert len(origins) == 1 or length - origins[1] >= tiles.OVERLAP


@pytest.mark.parametrize(("height", "width"), [(1280, 720), (720, 1280), (1080, 1920)])
def test_stitching_adds_no_seam(height, width):
    layout = tiles.layout(height, width)
    ramp_y = np.linspace(0, 255, height)[:, None]
    ramp_x = np.linspace(0, 255, width)[None, :]
    frame = np.stack(np.broadcast_arrays((ramp_y + ramp_x) / 2, ramp_y, ramp_x), axis=2)
    for source in (frame.astype(np.uint8), np.full((height, width, 3), 255, np.uint8)):
        out = layout.stitch([x4(t) for t in layout.split(source)], 4)
        assert np.array_equal(out, x4(source))


def test_seam_between_disagreeing_tiles_is_a_smooth_fade():
    """Tiles that differ (as network outputs do near edges) must not leave a step."""
    layout = tiles.layout(1280, 720)
    shape = (layout.tile_height * 4, layout.tile_width * 4, 3)
    out = layout.stitch([np.full(shape, 100, np.uint8), np.full(shape, 110, np.uint8)], 4)
    column = out[:, 0, 0].astype(int)
    assert column[0] == 100 and column[-1] == 110
    assert np.diff(column).min() == 0 and np.diff(column).max() == 1


def test_engine_infers_by_tiles(monkeypatch):
    engine = ai_openvino.OpenVinoEngine.__new__(ai_openvino.OpenVinoEngine)
    engine.layout = tiles.layout(1280, 720)
    sizes = []

    def fake(pieces):
        for piece in pieces:
            sizes.append(piece.shape)
            yield x4(piece)

    monkeypatch.setattr(engine, "_infer", fake)
    frames_in = [np.full((1280, 720, 3), v, np.uint8) for v in (10, 20)]
    out = list(engine.infer_stream(frames_in))
    assert [o.shape for o in out] == [(5120, 2880, 3)] * 2
    assert out[1].min() == out[1].max() == 20
    assert sizes == [(engine.layout.tile_height, 720, 3)] * 4


def test_only_calidad_is_tiled():
    assert ai_openvino.tile_layout(1280, 720, "rapido") is None
    height, width = ai_openvino.network_size(1280, 720, "calidad")
    assert width == 720 and height < 700
    samples = ai_openvino.tile_samples(np.zeros((3, 1280, 720, 3), np.uint8),
                                       tiles.layout(1280, 720))
    assert samples.shape == (3, height, width, 3)


# --- One segment's AI at a time -----------------------------------------------------------
class CountingEngine(FakeEngine):
    def __init__(self, height: int, width: int) -> None:
        super().__init__(height, width, delay=0.01)
        self.running = self.peak = 0
        self._lock = threading.Lock()

    def infer_stream(self, frames_in: Iterable[np.ndarray]) -> Iterator[np.ndarray]:
        with self._lock:
            self.running += 1
            self.peak = max(self.peak, self.running)
        try:
            yield from super().infer_stream(frames_in)
        finally:
            with self._lock:
                self.running -= 1


def test_segments_never_share_the_gpu(video_progressive, tmp_path):
    info, geo = setup(video_progressive)
    engine = CountingEngine(*geo.ai_in[::-1])
    produced = stream.process(video_progressive, tmp_path / "o.mp4", info,
                              make_ctx(tmp_path, []), engine, geo, segment_seconds=0.5,
                              workers=2)
    assert produced == 50 and engine.peak == 1


def test_waiting_for_the_gpu_is_not_a_stall(video_progressive, tmp_path):
    info, geo = setup(video_progressive)
    engine = FakeEngine(*geo.ai_in[::-1], delay=0.06)       # 25 frames: 1.5 s per segment
    assert stream.process(video_progressive, tmp_path / "o.mp4", info, make_ctx(tmp_path, []),
                          engine, geo, segment_seconds=1.0, workers=2, stall=1.0) == 50


# --- Hang -----------------------------------------------------------------------------------
class HangingEngine(FakeEngine):
    """Works for `good` segments, then an inference never comes back."""

    def __init__(self, height: int, width: int, good: int = 0) -> None:
        super().__init__(height, width)
        self.good, self.started, self.recovered = good, 0, 0

    def recover(self, generation: int) -> None:
        self.recovered += 1

    def infer_stream(self, frames_in: Iterable[np.ndarray]) -> Iterator[np.ndarray]:
        self.started += 1
        if self.started > self.good:
            raise ai_openvino.OpenVinoHang("la GPU no respondió a una inferencia")
        yield from super().infer_stream(frames_in)


def test_a_hang_keeps_finished_segments_and_is_not_retried(video_progressive, tmp_path):
    info, geo = setup(video_progressive)
    ctx = make_ctx(tmp_path, [])
    engine = HangingEngine(*geo.ai_in[::-1], good=1)
    with pytest.raises(stream.GpuHang):
        stream.process(video_progressive, tmp_path / "a.mp4", info, ctx, engine, geo,
                       segment_seconds=0.5, workers=1)
    assert engine.recovered == 0 and engine.started == 2
    assert (ctx.workdir / "stream" / "part_0.done").exists()
    events: list = []
    good = FakeEngine(*geo.ai_in[::-1])
    stream.process(video_progressive, tmp_path / "b.mp4", info, make_ctx(tmp_path, events),
                   good, geo, segment_seconds=0.5)
    assert probe(tmp_path / "b.mp4").frame_count == 50 and good.calls < 50
    assert any(e.reused == (1,) for e in events)


def test_an_engine_that_never_returns_is_reported_as_a_hang(video_progressive, tmp_path):
    release = threading.Event()

    class Blocked(FakeEngine):
        def infer_stream(self, frames_in):
            next(iter(frames_in))
            release.wait(60)
            yield from ()

    info, geo = setup(video_progressive)
    stream.JOIN_SECONDS, before = 0.5, stream.JOIN_SECONDS
    try:
        with pytest.raises(stream.GpuHang, match="sin avance"):
            stream.process(video_progressive, tmp_path / "o.mp4", info, make_ctx(tmp_path, []),
                           Blocked(*geo.ai_in[::-1]), geo, stall=1.0)
    finally:
        stream.JOIN_SECONDS = before
        release.set()


@pytest.mark.parametrize("done", [0, 2])
def test_cli_restarts_twice_then_fails(video_progressive, tmp_path, monkeypatch, done):
    monkeypatch.setenv("ENHANCE_GPU_RESTARTS", str(done))
    monkeypatch.setattr(hang, "arm_watchdog", lambda *_: None)
    monkeypatch.setattr(ai_openvino, "unavailable", lambda *_: None)
    monkeypatch.setattr(stream, "open_engine",
                        lambda src, info, ctx, geo, model: HangingEngine(*geo.ai_in[::-1]))
    restarts: list[list[str]] = []
    output = tmp_path / "out"
    args = [str(video_progressive), str(output), "--mode", "ai"]
    code = cli.main(args, restart=restarts.append)
    assert code == cli.EXIT_FAILURES
    failed = output / "enhanced" / "failed.md"
    if done < 2:
        assert restarts == [args] and not failed.exists()
    else:
        assert not restarts and "se colgó 3 veces" in failed.read_text()


# --- The process always ends --------------------------------------------------------------
HUNG_PROCESS = """
import sys, threading, time, atexit
from concurrent.futures import ThreadPoolExecutor
from enhance_shared import hang
atexit.register(time.sleep, 600)                  # a destructor waiting for the GPU
ThreadPoolExecutor(1).submit(time.sleep, 600)     # a non-daemon thread stuck in it
print("resumen escrito", flush=True)
{end}
"""


@pytest.mark.parametrize(("end", "code"), [
    ("hang.leave(1)", 1),
    ("hang.arm_watchdog(1); time.sleep(600)", 1),
])
def test_the_process_always_ends(end, code):
    started = time.monotonic()
    result = subprocess.run([sys.executable, "-c", HUNG_PROCESS.format(end=end)],
                            capture_output=True, text=True, timeout=30, check=False)
    assert result.returncode == code and "resumen escrito" in result.stdout
    assert time.monotonic() - started < 20


def test_entry_point_leaves_without_waiting(tmp_path):
    entry = Path(cli.ENTRY)
    assert "leave(code or 0)" in entry.read_text()
    result = subprocess.run([sys.executable, str(entry), "--help"], capture_output=True,
                            text=True, timeout=30, check=False, env=os.environ)
    assert result.returncode == 0 and "enhance.py <entrada>" in result.stdout
