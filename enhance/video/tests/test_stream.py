"""Streaming engine with a fake AI (nearest x4, no GPU) over a tiny synthetic video."""
from __future__ import annotations

import dataclasses
import subprocess
import threading
import time
from collections.abc import Iterable, Iterator
from pathlib import Path

import numpy as np
import pytest

from enhance_shared import tools
from enhance_shared.probe import MediaInfo, probe
from enhancer import frames, stream
from enhancer.options import Options
from enhancer.stages.base import Progress, StageContext
from enhancer.stages.upscale import engine_for


class FakeEngine:
    """Nearest-neighbour x4: what the network does, without a GPU."""

    def __init__(self, height: int, width: int, delay: float = 0.0) -> None:
        self.shape, self.out_shape, self.delay = (height, width), (height * 4, width * 4), delay
        self.calls = 0

    def infer_stream(self, frames_in: Iterable[np.ndarray]) -> Iterator[np.ndarray]:
        for frame in frames_in:
            self.calls += 1
            if self.delay:
                time.sleep(self.delay)
            yield frame.repeat(4, axis=0).repeat(4, axis=1)


class StuckEngine(FakeEngine):
    def infer_stream(self, frames_in: Iterable[np.ndarray]) -> Iterator[np.ndarray]:
        time.sleep(3)
        yield from super().infer_stream(frames_in)


def make_ctx(tmp_path: Path, events: list[Progress], cancel: threading.Event | None = None,
             **options: object) -> StageContext:
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    return StageContext(Options(mode="ai", **options), work, cancel or threading.Event(),
                        events.append)


def setup(video: Path, mix: int = 50):
    info = probe(video)
    geo = stream.geometry(info.width, info.height, (info.width * 2, info.height * 2), mix)
    return info, geo


def children_alive(marker: str) -> bool:
    return subprocess.run(["pgrep", "-f", marker], capture_output=True).returncode == 0


def test_streaming_blend_produces_x2_video_with_audio(video_progressive, tmp_path):
    info, geo = setup(video_progressive)
    ctx = make_ctx(tmp_path, [])
    dst = tmp_path / "out.mp4"
    produced = stream.process(video_progressive, dst, info, ctx,
                              FakeEngine(*geo.ai_in[::-1]), geo)
    out = probe(dst)
    assert (out.width, out.height) == (320, 240)
    assert produced == out.frame_count == 50
    assert out.has_audio


@pytest.mark.parametrize("mix", [0, 100])
def test_extreme_mixes(video_progressive, tmp_path, mix):
    info, geo = setup(video_progressive, mix)
    engine = stream.IdentityEngine(*geo.ai_in[::-1]) if mix == 0 else FakeEngine(*geo.ai_in[::-1])
    dst = tmp_path / "out.mp4"
    stream.process(video_progressive, dst, info, make_ctx(tmp_path, []), engine, geo)
    assert (probe(dst).width, probe(dst).height) == (320, 240)


def test_segments_resume_without_repeating_finished_ones(video_progressive, tmp_path):
    info, geo = setup(video_progressive)
    events: list[Progress] = []
    ctx = make_ctx(tmp_path, events)
    engine = FakeEngine(*geo.ai_in[::-1])
    stream.process(video_progressive, tmp_path / "a.mp4", info, ctx, engine, geo,
                   segment_seconds=1.0)
    first_calls = engine.calls
    (ctx.workdir / "stream" / "part_1.done").unlink()
    stream.process(video_progressive, tmp_path / "b.mp4", info, ctx, engine, geo,
                   segment_seconds=1.0)
    assert 0 < engine.calls - first_calls < first_calls          # only segment 2 again
    assert any(e.reused == (1,) for e in events)
    assert probe(tmp_path / "b.mp4").frame_count == 50


def test_cancel_kills_every_child(video_progressive, tmp_path):
    info, geo = setup(video_progressive)
    cancel = threading.Event()
    ctx = make_ctx(tmp_path, [], cancel)
    threading.Timer(1.0, cancel.set).start()
    with pytest.raises(tools.Cancelled):
        stream.process(video_progressive, tmp_path / "o.mp4", info, ctx,
                       FakeEngine(*geo.ai_in[::-1], delay=0.5), geo)
    time.sleep(0.3)
    assert not children_alive(str(tmp_path / "work" / "stream"))


def test_watchdog_aborts_when_nothing_moves(video_progressive, tmp_path):
    info, geo = setup(video_progressive)
    with pytest.raises(stream.StreamError, match="sin avance"):
        stream.process(video_progressive, tmp_path / "o.mp4", info, make_ctx(tmp_path, []),
                       StuckEngine(*geo.ai_in[::-1]), geo, stall=1.0)
    time.sleep(0.3)
    assert not children_alive(str(tmp_path / "work" / "stream"))


def test_failing_child_reports_stderr_and_stops_the_other(video_progressive, tmp_path):
    info, geo = setup(video_progressive, 100)
    ctx = make_ctx(tmp_path, [])
    p1 = stream.p1_command(video_progressive, geo, seek=0, frames=50,
                           steps=["nosuchfilter=1"], hardware=[], source_fd=None)
    pf = stream.pf_command(tmp_path / "x.mp4", geo, "25/1", ctx.options, source_fd=None)
    with pytest.raises(stream.StreamError) as caught:
        stream.run_segment(p1, pf, geo, FakeEngine(60, 80), None, threading.Event(), lambda n: None)
    assert "stderr" in str(caught.value) and "nosuchfilter" in str(caught.value)


def test_engine_for_falls_back_to_ncnn_with_a_note(video_progressive, monkeypatch):
    from enhancer import ai_openvino
    info = probe(video_progressive)
    monkeypatch.setattr(ai_openvino, "unavailable", lambda *_: "falta OpenVINO")
    model, note = engine_for(info, Options(mode="ai"))
    assert model == "fast" and "falta OpenVINO" in note
    assert engine_for(info, Options(mode="ai", ia_mix=0))[0] == "rapido"
    assert engine_for(info, Options(mode="ai", model="quality")) == ("quality", None)
    monkeypatch.setattr(ai_openvino, "unavailable", lambda *_: None)
    assert engine_for(info, Options(mode="ai")) == ("rapido", None)
    assert engine_for(info, Options(mode="ai", scale=4))[0] == "fast"


def test_geometry_halves_the_input():
    geo = stream.geometry(592, 1280, (1184, 2560), 50)
    assert geo.ai_in == (296, 640) and geo.ai_out == (1184, 2560) and geo.blends


def test_geometry_ai_percent():
    geo = stream.geometry(592, 1280, (1184, 2560), 50, ai_percent=60)
    assert geo.ai_in == (356, 768) and geo.ai_out == (1424, 3072)


def test_plan_chunks_used_by_stream_match_frames(video_progressive):
    assert len(frames.plan_chunks(probe(video_progressive), 1.0)) == 2


def test_relative_paths_work_when_a_child_uses_another_cwd(video_progressive, tmp_path,
                                                          monkeypatch):
    monkeypatch.chdir(tmp_path)
    info, geo = setup(video_progressive)
    work = Path("rel/work")
    work.mkdir(parents=True)
    ctx = StageContext(Options(mode="ai"), work, threading.Event(), lambda e: None)
    trf = tmp_path / "m.trf"
    trf.write_text("VID.STAB 1\n" + "".join(
        f"Frame {i} (List 0 [])\n" for i in range(1, 51)))
    stab = frames.Stabilizer(trf, _strength(), 0.0, 50)
    stream.process(video_progressive, Path("rel/out.mp4"), info, ctx,
                   FakeEngine(*geo.ai_in[::-1]), geo, stabilizer=stab)
    assert probe(tmp_path / "rel/out.mp4").frame_count == 50


def _strength():
    from enhancer import stabilize
    return stabilize.resolve("suave")


@pytest.mark.parametrize(("model", "interpol"),
                         [("rapido", "bilinear"), ("calidad", "bicubic")])
def test_segment_stabilization_resamples_by_model(video_progressive, tmp_path, monkeypatch,
                                                  model, interpol):
    info = probe(video_progressive)
    geo = stream.geometry(info.width, info.height, (info.width * 2, info.height * 2), 50,
                          recipe=stream.RECIPES[model])
    ctx = make_ctx(tmp_path, [], model=model)
    (ctx.workdir / stream.PARTS_DIR).mkdir()
    trf = tmp_path / "m.trf"
    trf.write_text("VID.STAB 1\n" + "".join(
        f"Frame {i} (List 0 [])\n" for i in range(1, 51)))
    seen: list[str] = []

    def attempt(src, tmp, geo, engine, ctx, rate, seek, wanted, steps, *args, **kwargs):
        seen.extend(steps)
        tmp.touch()
        return stream.SegmentStats()

    monkeypatch.setattr(stream, "_attempt", attempt)
    stream._segment(video_progressive, frames.plan_chunks(info, 1.0)[0], tmp_path / "part.mp4",
                    info, ctx, FakeEngine(*geo.ai_in[::-1]), geo, None, [],
                    frames.Stabilizer(trf, _strength(), 0.0, 50), None, ctx.cancel,
                    lambda n: None)
    [transform] = [s for s in seen if s.startswith("vidstabtransform=")]
    assert f":interpol={interpol}" in transform


# --- segment plan (tramos-adaptativos) -----------------------------------------------------------
@pytest.mark.parametrize(("duration", "count"),
                         [(2, 1), (5, 1), (7, 2), (12, 4), (15.7, 4), (56, 4), (61, 5),
                          (600, 40), (610, 41)])
def test_segment_plan(duration, count):
    info = dataclasses.replace(_info(), duration=duration)
    chunks = frames.plan_chunks(info, stream.segment_length(duration))
    assert len(chunks) == count
    assert sum(c.duration for c in chunks) == pytest.approx(duration)
    shortest = min(duration, stream.SEGMENT_MIN_SECONDS)
    assert all(shortest - 1e-6 <= c.duration <= 15 + 1e-6 for c in chunks)


def test_long_videos_keep_15_second_segments():
    assert stream.segment_length(600) == stream.segment_length(3600) == 15.0


def _info() -> MediaInfo:
    return MediaInfo("video", 64, 48, 12.0, 10.0, 120, False, False, None, 0)


def test_cancel_then_resume_reuses_finished_segments(tmp_path):
    video = tmp_path / "long.mp4"
    tools.run([tools.find("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i",
               "testsrc=size=64x48:rate=10:duration=12", "-pix_fmt", "yuv420p", video],
              cancel=threading.Event())
    info, geo = setup(video)
    cancel = threading.Event()
    ctx = make_ctx(tmp_path, [], cancel)

    def stop_after_first(event: Progress) -> None:
        if (event.note or "").startswith("tramo 1/4:"):
            cancel.set()

    ctx = dataclasses.replace(ctx, report=stop_after_first)
    with pytest.raises(tools.Cancelled):
        stream.process(video, tmp_path / "a.mp4", info, ctx,
                       FakeEngine(*geo.ai_in[::-1], delay=0.02), geo, workers=1)
    events: list[Progress] = []
    again = make_ctx(tmp_path, events)
    produced = stream.process(video, tmp_path / "b.mp4", info, again,
                              FakeEngine(*geo.ai_in[::-1]), geo)
    assert any(e.reused and 1 in e.reused for e in events)
    assert 0 < produced <= 90
    assert probe(tmp_path / "b.mp4").frame_count == 120


def test_parts_of_another_plan_are_not_reused(video_progressive, tmp_path):
    info, geo = setup(video_progressive)
    events: list[Progress] = []
    ctx = make_ctx(tmp_path, events)
    engine = FakeEngine(*geo.ai_in[::-1])
    stream.process(video_progressive, tmp_path / "a.mp4", info, ctx, engine, geo,
                   segment_seconds=1.0)
    produced = stream.process(video_progressive, tmp_path / "b.mp4", info, ctx, engine, geo)
    assert produced == 50 and not any(e.reused for e in events)


# --- robustness (motor-rapido-robusto) ---------------------------------------------------------
class FlakyEngine(FakeEngine):
    """Raises (like a GPU abort) on the first run; `recover` is recorded."""

    def __init__(self, *args: int, failures: int = 1) -> None:
        super().__init__(*args)
        self.failures, self.generation, self.recovered = failures, 0, []

    def recover(self, generation: int) -> None:
        self.recovered.append(generation)
        self.generation += 1

    def infer_stream(self, frames_in: Iterable[np.ndarray]) -> Iterator[np.ndarray]:
        if self.failures > 0:
            self.failures -= 1
            raise RuntimeError("Abort (compute runtime)")
        yield from super().infer_stream(frames_in)


def test_failed_segment_is_retried_once_after_recovering(video_progressive, tmp_path):
    info, geo = setup(video_progressive)
    events: list[Progress] = []
    engine = FlakyEngine(*geo.ai_in[::-1])
    dst = tmp_path / "out.mp4"
    produced = stream.process(video_progressive, dst, info, make_ctx(tmp_path, events),
                              engine, geo)
    assert produced == probe(dst).frame_count == 50
    assert engine.recovered == [0]
    assert any("reintenta" in (e.note or "") for e in events)


def test_second_failure_fails_the_file(video_progressive, tmp_path):
    info, geo = setup(video_progressive)
    engine = FlakyEngine(*geo.ai_in[::-1], failures=2)
    with pytest.raises(stream.StreamError, match="Abort"):
        stream.process(video_progressive, tmp_path / "o.mp4", info, make_ctx(tmp_path, []),
                       engine, geo, workers=1)
    assert engine.recovered == [0]            # recovered once, not in a loop


def test_cancel_is_not_retried(video_progressive, tmp_path):
    info, geo = setup(video_progressive)
    cancel = threading.Event()
    cancel.set()
    engine = FlakyEngine(*geo.ai_in[::-1])
    with pytest.raises(tools.Cancelled):
        stream.process(video_progressive, tmp_path / "o.mp4", info,
                       make_ctx(tmp_path, [], cancel), engine, geo)
    assert engine.recovered == []


def test_stall_limit_waits_for_the_warmup():
    assert stream.stall_limit(120.0, [0.3] * (stream.STALL_WARMUP - 1)) == 120.0


def test_stall_limit_follows_a_fast_pace():
    assert stream.stall_limit(120.0, [0.3] * 20) == stream.STALL_FLOOR      # 50 x 0.3 < floor


def test_stall_limit_follows_a_slow_pace_up_to_the_cap():
    assert stream.stall_limit(120.0, [1.0] * 10 + [2.0]) == 100.0
    assert stream.stall_limit(120.0, [4.0] * 20) == 120.0


def test_stall_limit_never_exceeds_a_small_cap():
    assert stream.stall_limit(1.0, [0.01] * 20) == 1.0


def test_rapido_replaces_vulkan_filters_with_cpu_ones(tmp_path, monkeypatch):
    from enhance_shared.grading import Grade, Share
    from enhance_shared.grading.schema import Detail, NoiseReduction
    detail = Detail(reduccion_ruido=NoiseReduction(luminancia=15, color=15, calidad="alta"),
                    quitar_bandas=40)
    grade = dataclasses.replace(Grade(name="t"), detalle=detail)
    monkeypatch.setattr("enhance_shared.vulkan.available", lambda: True)
    monkeypatch.setattr(stream.lut, "prepare", lambda *a, **k: None)
    base = make_ctx(tmp_path, [])
    ctx = dataclasses.replace(base, share=Share(grade, None, True, True))
    graph = stream.graph_for(ctx)
    assert graph is not None and not graph.needs_vulkan
    assert "nlmeans=" in graph.chain and ":r=5" in graph.chain
    assert "vulkan" not in graph.chain and "libplacebo" not in graph.chain
    assert "deband=" in graph.chain


# --- modo calidad y fotos ----------------------------------------------------------------------
def test_calidad_streams_with_its_own_defaults(video_progressive, monkeypatch):
    from enhancer import ai_openvino
    asked = []
    monkeypatch.setattr(ai_openvino, "unavailable", lambda model: asked.append(model))
    options = Options(mode="ai", model="calidad")
    assert engine_for(probe(video_progressive), options) == ("calidad", None)
    assert asked == ["calidad"]
    assert (options.input_percent, options.mix) == (100, 60)
    assert Options(mode="ai", model="calidad", ia_mix=40).mix == 40
    assert options.fingerprint() != Options(mode="ai").fingerprint()


def test_photos_of_the_streaming_models_use_the_best_network(video_progressive):
    from dataclasses import replace
    photo = replace(probe(video_progressive), kind="image")
    for model in ("rapido", "calidad"):
        assert engine_for(photo, Options(mode="ai", model=model)) == ("quality", None)
    assert engine_for(photo, Options(mode="ai", model="fast")) == ("fast", None)


def test_ai_weight_is_not_inverted(tmp_path):
    """ffmpeg's all_opacity weighs the first input (the source): the AI gets the rest."""
    geo = stream.geometry(64, 48, (128, 96), 80)
    cmd = stream.pf_command(tmp_path / "p.mp4", geo, "30", Options(mode="ai", encoder="cpu"),
                            source_fd=5)
    assert "all_opacity=0.2000" in " ".join(str(c) for c in cmd)


def test_photo_blend_weighs_the_ai(video_progressive, tmp_path):
    from enhancer.stages import upscale
    info = probe(video_progressive)
    cmd = upscale.photo_blend_command(tmp_path / "a.png", tmp_path / "b.png", tmp_path / "c.png",
                                      info, Options(mode="ai"), 2)
    assert "all_opacity=0.1500" in " ".join(str(c) for c in cmd)
