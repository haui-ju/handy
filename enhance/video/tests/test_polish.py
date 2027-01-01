"""Temporal polish (denoise before the AI, stable AI output) and the flicker metric."""
from __future__ import annotations

import dataclasses
import subprocess
import threading
from pathlib import Path

import numpy as np
import pytest

from enhance_shared import debug as dbg
from enhance_shared import tools
from enhance_shared.grading import Grade, Share
from enhance_shared.grading.schema import Detail, NoiseReduction
from enhance_shared.probe import probe
from enhancer import flicker, stream
from enhancer.options import Options
from enhancer.stages.base import StageContext
from tests.test_stream import FakeEngine

W, H, N = 96, 64, 30
BOX, STEP = 16, 2          # moving square: side and pixels per frame


def box_left(index: int) -> int:
    return 4 + STEP * index


def clip(path: Path) -> np.ndarray:
    """Static noisy gray (boil of a few levels) with a bright square moving over the top half."""
    rng = np.random.default_rng(1)
    data = np.empty((N, H, W), np.uint8)
    for i in range(N):
        data[i] = np.clip(np.rint(100 + rng.normal(0, 1.5, (H, W))), 0, 255)
        data[i, 8:8 + BOX, box_left(i):box_left(i) + BOX] = 220
    subprocess.run([tools.find("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt",
                    "gray", "-s", f"{W}x{H}", "-r", "25", "-i", "pipe:0", "-c:v", "libx264",
                    "-qp", "0", "-pix_fmt", "yuv420p", str(path)], input=data.tobytes(),
                   check=True)
    return data


def gray(path: Path) -> np.ndarray:
    out = subprocess.run([tools.find("ffmpeg"), "-v", "error", "-i", str(path), "-vf",
                          f"scale={W}:{H}:flags=area,format=gray", "-f", "rawvideo", "pipe:1"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(out, np.uint8).reshape(-1, H, W).astype(float)


def context(work: Path, **kwargs: object) -> StageContext:
    work.mkdir(parents=True, exist_ok=True)
    return StageContext(Options(mode="ai", encoder="cpu", crf=8), work, threading.Event(),
                        lambda event: None, **kwargs)


def render(src: Path, dst: Path, ctx: StageContext, mix: int = 80) -> None:
    info = probe(src)
    geo = stream.geometry(info.width, info.height, (W * 2, H * 2), mix, sharpen="none")
    stream.process(src, dst, info, ctx, FakeEngine(*geo.ai_in[::-1]), geo)


@pytest.fixture(scope="module")
def renders(tmp_path_factory):
    root = tmp_path_factory.mktemp("polish")
    src = root / "in.mp4"
    clip(src)
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(stream.DENOISE_ENV, "none")
        patch.setenv(stream.AI_STABLE_ENV, "none")
        render(src, root / "plain.mp4", context(root / "plain"))
    render(src, root / "polished.mp4", context(root / "polished"))
    return src, root / "plain.mp4", root / "polished.mp4"


def test_static_area_flickers_less(renders):
    _, plain, polished = renders
    def flick(path: Path) -> float:
        return float(np.abs(np.diff(gray(path)[:, 40:], axis=0)).mean())
    assert flick(polished) < 0.7 * flick(plain)


def test_moving_square_leaves_no_trail(renders):
    _, plain, polished = renders
    before, after = gray(plain), gray(polished)
    assert len(before) == len(after) == N
    for i in range(3, N - 3):
        left = box_left(i)
        behind = np.s_[10:22, left - 6:left - 1]        # just vacated
        inside = np.s_[10:22, left + 3:left + BOX - 3]
        assert abs(after[i][behind].mean() - before[i][behind].mean()) < 3
        assert after[i][behind].max() < 130
        assert abs(after[i][inside].mean() - before[i][inside].mean()) < 3


def test_graphs_carry_the_polish(tmp_path):
    geo = stream.geometry(64, 48, (128, 96), 80)
    pf = " ".join(map(str, stream.pf_command(tmp_path / "p.mp4", geo, "25/1",
                                             Options(mode="ai"), source_fd=5)))
    assert f"format=gbrp,{stream.ai_stabilizer()}[fa]" in pf
    assert pf.count("atadenoise") == 1                  # the source branch is not touched
    full = stream.geometry(64, 48, (128, 96), 100)
    pf = " ".join(map(str, stream.pf_command(tmp_path / "p.mp4", full, "25/1",
                                             Options(mode="ai"), source_fd=None)))
    assert stream.ai_stabilizer() in pf
    none = stream.geometry(64, 48, (128, 96), 0)
    pf = " ".join(map(str, stream.pf_command(tmp_path / "p.mp4", none, "25/1",
                                             Options(mode="ai"), source_fd=None)))
    assert "atadenoise" not in pf


def test_denoise_goes_before_the_filter_in_p1(video_progressive, tmp_path, monkeypatch):
    seen = []

    def fake(src, tmp, geo, engine, ctx, rate, seek, wanted, steps, *rest, **kwargs):
        seen.append(steps)
        raise RuntimeError("stop")

    monkeypatch.setattr(stream, "_attempt", fake)
    monkeypatch.setattr(stream, "graph_for", lambda ctx: stream.Graph("eq=gamma=1.1", (), False))
    with pytest.raises(RuntimeError):
        render(video_progressive, tmp_path / "o.mp4", context(tmp_path / "w"))
    steps = seen[0]
    assert steps.index(stream.pre_denoise(None, 80)) < steps.index("eq=gamma=1.1")


def _share(level: int, quality: str, pre: bool = True) -> Share:
    detail = Detail(reduccion_ruido=NoiseReduction(level, level, quality))
    return Share(dataclasses.replace(Grade(name="t"), detalle=detail), None, pre, True)


def test_denoise_is_skipped_when_it_would_not_help(monkeypatch):
    assert stream.pre_denoise(None, 80).startswith("atadenoise=")
    assert stream.pre_denoise(_share(12, "rapida"), 80)
    assert stream.pre_denoise(_share(0, "alta"), 80)
    assert stream.pre_denoise(_share(40, "rapida"), 80) == ""
    assert stream.pre_denoise(_share(15, "alta"), 80) == ""
    assert stream.pre_denoise(None, 0) == ""
    monkeypatch.setenv(stream.DENOISE_ENV, "hqdn3d=1:1:4:4")
    assert stream.pre_denoise(None, 80) == "hqdn3d=1:1:4:4"


@pytest.mark.parametrize("aligned", [True, False])
def test_debug_section_reports_less_flicker(renders, tmp_path, aligned):
    src, plain, polished = renders
    values = {}
    for name, dst in (("plain", plain), ("polished", polished)):
        debug = dbg.Debug()
        flicker.record(src, dst, (W, H), context(tmp_path / name, debug=debug), aligned)
        values[name] = debug.last("pulido", "parpadeo_salida")
        assert debug.last("pulido", "parpadeo_entrada") > 0.5
        assert "[pulido]\nparpadeo_entrada:" in debug.render()
    assert values["polished"] < values["plain"]


def test_debug_run_records_the_polish_settings(video_progressive, tmp_path):
    debug = dbg.Debug()
    render(video_progressive, tmp_path / "o.mp4", context(tmp_path / "w", debug=debug))
    assert debug.last("pulido", "ruido_previo").startswith("atadenoise=")
    assert debug.last("pulido", "estabilizar_ia").startswith("atadenoise=")


def test_metric_reads_frames_larger_than_a_pipe_buffer(tmp_path):
    video = tmp_path / "big.mp4"
    tools.run([tools.find("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i",
               "color=gray:size=640x480:rate=10:duration=1", "-pix_fmt", "yuv420p", video],
              cancel=threading.Event())
    before, after = flicker.measure(video, video, (640, 480), context(tmp_path / "w"), True)
    assert before == after == flicker.Flicker(0.0, 100.0)
    assert len(list(flicker._frames(video, (640, 480), context(tmp_path / "w")))) == 10


def test_failed_measurement_does_not_fail_the_file(tmp_path, monkeypatch):
    def boom(*args: object) -> None:
        raise OSError("sin ffmpeg")

    monkeypatch.setattr(flicker, "measure", boom)
    debug = dbg.Debug()
    flicker.record(tmp_path, tmp_path, (W, H), context(tmp_path / "w", debug=debug), True)
    assert "sin medir" in debug.last("pulido", "parpadeo")


def test_calidad_graph_keeps_the_texture(tmp_path):
    recipe = stream.RECIPES["calidad"]
    options = Options(mode="ai", model="calidad")
    geo = stream.geometry(64, 48, (128, 96), options.mix, recipe=recipe)
    pf = " ".join(map(str, stream.pf_command(tmp_path / "p.mp4", geo, "25/1", options,
                                             source_fd=5)))
    assert options.mix == 60 and "all_opacity=0.4000" in pf
    assert stream.pre_denoise(None, options.mix, recipe) == ""
    assert stream.ai_stabilizer(recipe) in pf
    assert recipe.ai_thresholds < stream.AI_STABLE_THRESHOLDS
    assert "[0:v]split[s][d]" in pf and "grainextract" in pf
    assert f"grainmerge:all_opacity={recipe.detail:.3f}" in pf
    rapido = stream.geometry(64, 48, (128, 96), 50)
    pf = " ".join(map(str, stream.pf_command(tmp_path / "p.mp4", rapido, "25/1",
                                             Options(mode="ai"), source_fd=5)))
    assert "grain" not in pf


def _fine_energy(path: Path) -> float:
    frames = gray(path)
    return float(np.abs(np.diff(frames[:, 40:], axis=2)).mean())


def test_detail_transfer_keeps_more_of_the_source_texture(renders, tmp_path, monkeypatch):
    src = renders[0]
    geo = stream.geometry(W, H, (W * 2, H * 2), 60, sharpen="none",
                          recipe=stream.RECIPES["calidad"])

    class Flat(FakeEngine):                             # a network that paints everything flat
        def infer_stream(self, frames):
            for out in super().infer_stream(frames):
                yield np.full_like(out, 100)

    values = []
    for amount in ("0", "0.8"):
        monkeypatch.setenv(stream.DETAIL_ENV, amount)
        dst = tmp_path / f"{amount}.mp4"
        stream.process(src, dst, probe(src), context(tmp_path / amount), Flat(*geo.ai_in[::-1]),
                       geo)
        values.append(_fine_energy(dst))
    assert values[1] > 1.3 * values[0]
