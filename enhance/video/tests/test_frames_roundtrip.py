import threading
from pathlib import Path

from enhance_shared import probe
from enhancer import frames
from enhancer.options import Options
from enhancer.stages.base import StageContext
from tests.conftest import needs_ffmpeg

pytestmark = needs_ffmpeg


def make_ctx(workdir: Path, reports: list | None = None, cancel=None) -> StageContext:
    sink = reports if reports is not None else []
    return StageContext(Options(mode="ai"), workdir, cancel or threading.Event(),
                        sink.append)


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
    values = [e.fraction for e in reports if e.fraction is not None]
    assert values == sorted(values)
    assert {"extraer cuadros", "armar tramo", "unir tramos y audio"} <= {e.step for e in reports}




def test_events_number_chunks_spans_and_frames(tmp_path_factory):
    from tests.conftest import _ffmpeg
    src = tmp_path_factory.mktemp("long") / "long.mp4"
    _ffmpeg("-f", "lavfi", "-i", "testsrc=s=64x48:r=25:d=25", "-c:v", "libx264", src)
    info = probe.probe(src)
    events: list = []
    frames.process_by_chunks(src, tmp_path_factory.mktemp("o") / "o.mp4", info,
                             make_ctx(tmp_path_factory.mktemp("w"), events), copy_transform,
                             info.fps)
    chunked = [e for e in events if e.chunk]
    assert sorted({e.chunk for e in chunked}) == [(1, 3), (2, 3), (3, 3)]
    spans = {e.chunk: e.chunk_span for e in chunked}
    assert spans == {(1, 3): (0.0, 10.0), (2, 3): (10.0, 20.0), (3, 3): (20.0, 25.0)}
    extracted = {e.chunk: e.total for e in chunked if e.step == "extraer cuadros"}
    assert sum(extracted.values()) == 625
    for e in chunked:
        assert e.done is not None and e.done <= e.total
    assert events[-1].step == "unir tramos y audio"


def test_stabilized_chunks_keep_frames_and_report_motion(video_progressive, tmp_path):
    import dataclasses

    from tests.test_stabilize import HAS_VIDSTAB
    if not HAS_VIDSTAB:
        import pytest
        pytest.skip("ffmpeg sin libvidstab")
    info = dataclasses.replace(probe.probe(video_progressive))
    reports: list = []
    ctx = StageContext(Options(mode="ai", stabilize="normal"), tmp_path / "work",
                       threading.Event(), reports.append)
    stabilizer = frames.prepare_stabilizer(video_progressive, info, ctx)
    assert stabilizer is not None and (tmp_path / "work" / "motion.trf").is_file()
    assert any(r.motion is not None for r in reports)
    dst = tmp_path / "out.mp4"
    frames.process_by_chunks(video_progressive, dst, info, ctx, copy_transform, info.fps,
                             stabilizer=stabilizer)
    out = probe.probe(dst)
    assert abs(out.frame_count - info.frame_count) <= 1 and (out.width, out.height) == (160, 120)
    skipped = dataclasses.replace(ctx, skip_stabilize=True)
    assert frames.prepare_stabilizer(video_progressive, info, skipped) is None
