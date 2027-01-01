import shutil
import threading
from pathlib import Path

import pytest

from enhance_shared import probe, tools
from enhancer import frames
from enhancer.options import Options
from enhancer.stages import interpolate as itp
from enhancer.stages.base import StageContext
from tests.conftest import _ffmpeg, needs_ffmpeg


def fake_rife(in_dir: Path, out_dir: Path, count: int, ctx: StageContext) -> None:
    """Mimic RIFE's spacing: output k is input frame floor(k * M / T), clamped."""
    files = sorted(in_dir.glob("*.png"))
    for k in range(count):
        source = files[min(int(k * len(files) / count), len(files) - 1)]
        shutil.copyfile(source, out_dir / (frames.FRAME_PATTERN % (k + 1)))


@pytest.fixture
def long_video(tmp_path_factory) -> Path:
    """25 s (3 chunks), 160x120, 25 fps, with audio."""
    out = tmp_path_factory.mktemp("long") / "long.mp4"
    _ffmpeg("-f", "lavfi", "-i", "testsrc=s=160x120:r=25:d=25", "-f", "lavfi",
            "-i", "sine=frequency=440:d=25", "-c:v", "libx264", "-c:a", "aac", "-shortest", out)
    return out


def ctx_for(tmp_path, fps=60, reports=None) -> StageContext:
    sink = reports if reports is not None else []
    return StageContext(Options(fps=fps), tmp_path / "w", threading.Event(),
                        sink.append)


def frame_count(path: Path) -> int:
    import json
    import subprocess
    raw = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v",
                          "-show_entries", "stream=nb_read_frames,r_frame_rate", "-of", "json",
                          path], capture_output=True, text=True, check=True).stdout
    return int(json.loads(raw)["streams"][0]["nb_read_frames"])


@needs_ffmpeg
def test_three_chunks_with_fake_rife(monkeypatch, long_video, tmp_path):
    monkeypatch.setattr(itp, "run_rife", fake_rife)
    monkeypatch.setattr(itp, "check_installed", lambda: None)
    info = probe.probe(long_video)
    dst = tmp_path / "o.mp4"
    reports: list = []
    itp.InterpolateStage().run(long_video, dst, info, ctx_for(tmp_path, reports=reports))
    out = probe.probe(dst)
    assert out.has_audio and out.fps == pytest.approx(60, abs=0.01)
    assert abs(frame_count(dst) - round(info.duration * 60)) <= 3
    assert abs(out.duration - info.duration) <= 1 / 60 + 0.02
    assert any(e.step == "interpolar cuadros" for e in reports)


@needs_ffmpeg
def test_lookahead_frame_is_first_of_next_chunk(video_progressive, tmp_path):
    info = probe.probe(video_progressive)
    chunk = frames.Chunk(0, 0.0, 1.0)
    nxt = frames.Chunk(1, 1.0, 1.0)
    ctx = ctx_for(tmp_path)
    in_dir, ref = tmp_path / "in", tmp_path / "ref"
    in_dir.mkdir()
    frames.extract(video_progressive, chunk, in_dir, ctx, fps=info.fps)
    count = itp._add_lookahead(video_progressive, nxt, 2, in_dir, 26, ctx, info.fps)
    frames.extract(video_progressive, nxt, ref, ctx, fps=info.fps)
    assert count == 2 and not (tmp_path / "lookahead").exists()
    for number, first in ((26, 1), (27, 2)):
        assert (in_dir / f"frame_{number:06d}.png").read_bytes() == \
            (ref / f"frame_{first:06d}.png").read_bytes()


@needs_ffmpeg
def test_last_chunk_gets_no_lookahead(monkeypatch, video_progressive, tmp_path):
    seen: list[int] = []

    def spy(in_dir, out_dir, count, ctx):
        seen.append(frames.count_frames(in_dir))
        fake_rife(in_dir, out_dir, count, ctx)

    monkeypatch.setattr(itp, "run_rife", spy)
    monkeypatch.setattr(itp, "check_installed", lambda: None)
    info = probe.probe(video_progressive)           # 2 s: a single chunk
    itp.InterpolateStage().run(video_progressive, tmp_path / "o.mp4", info, ctx_for(tmp_path))
    assert seen == [50]
    assert abs(frame_count(tmp_path / "o.mp4") - 120) <= 1


@needs_ffmpeg
def test_cap_reports_notice(monkeypatch, video_progressive, tmp_path):
    monkeypatch.setattr(itp, "run_rife", fake_rife)
    monkeypatch.setattr(itp, "check_installed", lambda: None)
    reports: list = []
    info = probe.probe(video_progressive)
    itp.InterpolateStage().run(video_progressive, tmp_path / "o.mp4", info,
                               ctx_for(tmp_path, fps=240, reports=reports))
    assert any(e.note and "120" in e.note for e in reports)
    assert probe.probe(tmp_path / "o.mp4").fps == pytest.approx(120, abs=0.01)


def test_missing_binary_message(monkeypatch, tmp_path):
    def missing(name):
        raise tools.ToolMissing("No se encontró 'rife-ncnn-vulkan'. Ejecuta ../install.sh")

    monkeypatch.setattr(itp.tools, "find", missing)
    with pytest.raises(tools.ToolMissing, match="install.sh"):
        itp.check_installed()


def test_missing_model_message(monkeypatch, tmp_path):
    monkeypatch.setattr(itp.tools, "find", lambda n: Path(n))
    monkeypatch.setattr(itp.tools, "models_dir", lambda n: tmp_path)
    with pytest.raises(tools.ToolMissing, match="rife-v4.6"):
        itp.check_installed()


def test_rife_failure_gets_hint(monkeypatch, tmp_path):
    def boom(cmd, *, cancel, **kw):
        raise tools.ToolFailed("vulkan died")

    monkeypatch.setattr(itp.tools, "run", boom)
    monkeypatch.setattr(itp.tools, "find", lambda n: Path(n))
    monkeypatch.setattr(itp.tools, "models_dir", lambda n: tmp_path)
    with pytest.raises(tools.ToolFailed, match="doctor"):
        itp.run_rife(tmp_path, tmp_path, 4, ctx_for(tmp_path))


@needs_ffmpeg
def test_events_report_output_frames_per_chunk(monkeypatch, video_progressive, tmp_path):
    monkeypatch.setattr(itp, "run_rife", fake_rife)
    monkeypatch.setattr(itp, "check_installed", lambda: None)
    events: list = []
    info = probe.probe(video_progressive)
    itp.InterpolateStage().run(video_progressive, tmp_path / "o.mp4", info,
                               ctx_for(tmp_path, reports=events))
    steps = [e for e in events if e.step == "interpolar cuadros"]
    assert steps and steps[-1].done == steps[-1].total == 120
    assert all(e.chunk == (1, 1) for e in steps)
