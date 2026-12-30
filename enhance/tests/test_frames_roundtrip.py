import threading
from pathlib import Path

from enhancer import frames, probe
from enhancer.options import Options
from enhancer.stages.base import StageContext
from tests.conftest import needs_ffmpeg

pytestmark = needs_ffmpeg


def make_ctx(workdir: Path, reports: list | None = None, cancel=None) -> StageContext:
    sink = reports if reports is not None else []
    return StageContext(Options(mode="ai"), workdir, cancel or threading.Event(),
                        lambda label, fraction: sink.append((label, fraction)))


def copy_transform(in_dir: Path, out_dir: Path, chunk) -> None:
    for png in in_dir.glob("*.png"):
        (out_dir / png.name).write_bytes(png.read_bytes())


def test_extract_count(video_progressive, tmp_path):
    info = probe.probe(video_progressive)
    chunk = frames.plan_chunks(info)[0]
    ctx = make_ctx(tmp_path)
    count = frames.extract(video_progressive, chunk, tmp_path / "in", ctx, fps=info.fps)
    assert abs(count - 50) <= 1


def test_roundtrip_keeps_frames_audio_and_cleans(video_progressive, tmp_path):
    info = probe.probe(video_progressive)
    ctx = make_ctx(tmp_path / "work")
    dst = tmp_path / "out.mp4"
    frames.process_by_chunks(video_progressive, dst, info, ctx, copy_transform, info.fps)
    out = probe.probe(dst)
    assert abs(out.frame_count - info.frame_count) <= 1
    assert abs(out.duration - info.duration) < 0.1
    assert out.has_audio
    assert not list((tmp_path / "work").rglob("*.png"))
    assert not (tmp_path / "work" / "chunks" / "0").exists()


def test_rotated_video_comes_out_upright(video_rotated, tmp_path):
    info = probe.probe(video_rotated)
    dst = tmp_path / "out.mp4"
    frames.process_by_chunks(video_rotated, dst, info, make_ctx(tmp_path / "w"), copy_transform,
                             info.fps)
    out = probe.probe(dst)
    assert (out.width, out.height, out.rotation) == (120, 160, 0)


def test_doubled_fps_keeps_duration(video_progressive, tmp_path):
    info = probe.probe(video_progressive)

    def double(in_dir: Path, out_dir: Path, chunk) -> None:
        files = sorted(in_dir.glob("*.png"))
        for i, png in enumerate(files):
            for k in (0, 1):
                (out_dir / f"frame_{2 * i + k + 1:06d}.png").write_bytes(png.read_bytes())

    dst = tmp_path / "out.mp4"
    frames.process_by_chunks(video_progressive, dst, info, make_ctx(tmp_path / "w"), double,
                             info.fps * 2)
    assert abs(probe.probe(dst).duration - info.duration) < 0.1


def test_progress_is_monotonic(video_progressive, tmp_path):
    info = probe.probe(video_progressive)
    reports: list = []
    frames.process_by_chunks(video_progressive, tmp_path / "o.mp4", info,
                             make_ctx(tmp_path / "w", reports), copy_transform, info.fps)
    values = [f for _, f in reports if f is not None]
    assert values == sorted(values)
    assert {"extrayendo cuadros", "armando video"} <= {label for label, _ in reports}


