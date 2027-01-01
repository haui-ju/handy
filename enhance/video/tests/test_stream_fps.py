"""`--fps` on the streaming engine: RIFE faked (no GPU), AI faked, tiny synthetic video."""
from __future__ import annotations

import shutil
from collections.abc import Iterable, Iterator
from pathlib import Path

import numpy as np
import pytest

from enhance_shared import tools
from enhance_shared.debug import Debug
from enhance_shared.probe import probe
from enhancer import calibration, frames, interpolation, runner, stream
from enhancer.options import Options
from enhancer.stages import build_chain, interpolate
from enhancer.stages.base import StageContext
from enhancer.stages.upscale import UpscaleStage

from .test_stream import FakeEngine, make_ctx, setup


class FakeRife:
    """RIFE's output grid with repeated frames: output k is input `k * M // T`."""

    def __init__(self, events: list[str]) -> None:
        self.events, self.calls = events, []

    def __call__(self, in_dir: Path, out_dir: Path, count: int, ctx: StageContext) -> None:
        inputs = sorted(in_dir.glob("*.png"))
        self.calls.append((len(inputs), count))
        self.events.append("rife")
        for k in range(count):
            picked = inputs[min(len(inputs) - 1, k * len(inputs) // count)]
            shutil.copyfile(picked, out_dir / (frames.FRAME_PATTERN % (k + 1)))


class OrderedEngine(FakeEngine):
    def __init__(self, height: int, width: int, events: list[str]) -> None:
        super().__init__(height, width)
        self.events = events

    def infer_stream(self, frames_in: Iterable[np.ndarray]) -> Iterator[np.ndarray]:
        self.events.append("ia")
        yield from super().infer_stream(frames_in)


@pytest.fixture
def rife(monkeypatch) -> FakeRife:
    fake = FakeRife([])
    monkeypatch.delenv(interpolation.METHOD_ENV, raising=False)
    monkeypatch.setattr(interpolate, "run_rife", fake)
    return fake


def run(video: Path, tmp_path: Path, **kwargs):
    info, geo = setup(video)
    events: list = []
    engine = OrderedEngine(*geo.ai_in[::-1], events=[])
    ctx = make_ctx(tmp_path, events)
    dst = tmp_path / "out.mp4"
    produced = stream.process(video, dst, info, ctx, engine, geo, **kwargs)
    return info, dst, produced, engine, ctx


def test_doubles_frames_keeping_duration_and_audio(video_progressive, tmp_path, rife):
    info, dst, produced, engine, ctx = run(video_progressive, tmp_path, target=50)
    out = probe(dst)
    assert produced == out.frame_count == engine.calls == 100      # 2 s at 50 fps
    assert out.fps == pytest.approx(50)
    assert out.duration == pytest.approx(info.duration, abs=0.1)
    assert out.has_audio
    assert not list((ctx.workdir / "stream").glob("fps_*"))        # frames removed


def test_interpolates_before_the_ai(video_progressive, tmp_path, rife):
    events: list[str] = rife.events
    info, geo = setup(video_progressive)
    stream.process(video_progressive, tmp_path / "o.mp4", info, make_ctx(tmp_path, []),
                   OrderedEngine(*geo.ai_in[::-1], events=events), geo, target=50)
    assert events == ["rife", "ia"]


def test_segments_join_with_lookahead_and_exact_counts(video_progressive, tmp_path, rife):
    _, dst, produced, _, _ = run(video_progressive, tmp_path, target=60,
                                 segment_seconds=0.7, workers=1)
    assert produced == probe(dst).frame_count == 120                # 2 s at 60 fps
    # 25 fps source cut at frames 18 and 35: every segment but the last sees ahead
    sizes = sorted(inputs for inputs, _ in rife.calls)
    spans = [frames.frame_span(c, 25.0)[1] for c in
             frames.plan_chunks(probe(video_progressive), 0.7)]
    assert sum(sizes) > sum(spans)
    for inputs, count in rife.calls:
        assert count == interpolate.rife_count(inputs, 25.0, 60)


def test_short_output_holds_the_last_frame(tmp_path):
    for number in (1, 2):
        (tmp_path / (frames.FRAME_PATTERN % number)).write_bytes(b"x")
    interpolation.fill(tmp_path, 4)
    assert frames.count_frames(tmp_path) == 4
    interpolation.fill(tmp_path, 1)
    assert frames.count_frames(tmp_path) == 1


def test_minterpolate_option(video_progressive, tmp_path, monkeypatch):
    monkeypatch.setenv(interpolation.METHOD_ENV, "minterpolate")
    _, dst, produced, _, _ = run(video_progressive, tmp_path, target=50, segment_seconds=1.0)
    assert produced == probe(dst).frame_count == 100


def test_rife_failure_is_retried_once(video_progressive, tmp_path, monkeypatch, rife):
    failures = [tools.ToolFailed("GPU")]

    def flaky(*args):
        if failures:
            raise failures.pop()
        rife(*args)

    monkeypatch.setattr(interpolate, "run_rife", flaky)
    _, _, produced, _, _ = run(video_progressive, tmp_path, target=50)
    assert produced == 100 and not failures


def test_debug_records_the_interpolation(video_progressive, tmp_path, rife):
    info, geo = setup(video_progressive)
    debug = Debug()
    ctx = StageContext(Options(mode="ai", fps=50), tmp_path / "w", make_ctx(tmp_path, []).cancel,
                       lambda _: None, debug=debug)
    stream.process(video_progressive, tmp_path / "o.mp4", info, ctx,
                   FakeEngine(*geo.ai_in[::-1]), geo, target=50)
    assert debug.last("fps", "cuadros_generados") == 100
    assert debug.last("fps", "interpolador") == "rife"
    assert debug.values("fps", "tiempo_s")


def test_plan_drops_the_classic_stage_and_counts_the_cost(video_progressive, tmp_path,
                                                          monkeypatch):
    from enhancer import ai_openvino
    monkeypatch.setattr(ai_openvino, "unavailable", lambda *_: None)
    monkeypatch.setenv(calibration.ENV_PATH, str(tmp_path / "cal.json"))
    info = probe(video_progressive)
    stage, plain, fps = UpscaleStage(), Options(mode="ai"), Options(mode="ai", fps=50)
    extra = stage.weight(info, fps) - stage.weight(info, plain)
    # twice the frames through the AI, plus interpolation
    assert extra == pytest.approx(stage.weight(info, plain)
                                  + stage.interpolation_weight(info, fps), rel=0.05)
    assert stage.interpolation_weight(info, fps) > 0
    assert stage.interpolation_weight(info, plain) == 0

    out = tmp_path / "salida"
    items = runner.plan_items(runner.discover(video_progressive, out, build_chain(fps)),
                              build_chain(fps), fps)
    assert [s.name for s in items[0].stages] == ["upscale"]
    assert "50 fps" in runner.describe(items[0], fps).mode
    assert stream.STEP_STREAM in runner.describe(items[0], fps).steps


def test_dry_run_mentions_the_extra_time(video_progressive, tmp_path, monkeypatch, capsys):
    from rich.console import Console

    from enhancer import ai_openvino
    monkeypatch.setattr(ai_openvino, "unavailable", lambda *_: None)
    monkeypatch.setenv(calibration.ENV_PATH, str(tmp_path / "cal.json"))
    options = Options(mode="ai", fps=50, dry_run=True)
    runner.run_batch(video_progressive, tmp_path / "s", options, console=Console(width=200))
    assert "--fps 50 es opcional y costoso: suma unos" in capsys.readouterr().out
