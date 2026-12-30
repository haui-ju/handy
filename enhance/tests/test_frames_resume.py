import threading

import pytest

from enhancer import frames, probe, tools
from tests.conftest import needs_ffmpeg
from tests.test_frames_roundtrip import copy_transform, make_ctx

pytestmark = needs_ffmpeg


def test_resume_skips_done_chunks(video_progressive, tmp_path, monkeypatch):
    monkeypatch.setattr(frames, "CHUNK_SECONDS", 0.8)
    real_plan = frames.plan_chunks
    monkeypatch.setattr(frames, "plan_chunks", lambda info, seconds=0.8: real_plan(info, 0.8))
    info = probe.probe(video_progressive)
    work, dst = tmp_path / "w", tmp_path / "o.mp4"
    seen: list[int] = []
    cancel = threading.Event()

    def flaky(in_dir, out_dir, chunk):
        seen.append(chunk.index)
        if chunk.index == 1 and not cancel.is_set() and len(seen) == 2:
            (out_dir / "frame_000001.png").write_bytes(b"partial")
            cancel.set()
            raise tools.Cancelled()
        copy_transform(in_dir, out_dir, chunk)

    with pytest.raises(tools.Cancelled):
        frames.process_by_chunks(video_progressive, dst, info, make_ctx(work, cancel=cancel),
                                 flaky, info.fps)
    assert seen == [0, 1]
    seen.clear()
    frames.process_by_chunks(video_progressive, dst, info, make_ctx(work), flaky, info.fps)
    assert seen == [1, 2]
    out = probe.probe(dst)
    assert abs(out.frame_count - info.frame_count) <= 1 and out.has_audio


def test_reused_chunks_are_reported(video_progressive, tmp_path, monkeypatch):
    monkeypatch.setattr(frames, "CHUNK_SECONDS", 0.8)
    real_plan = frames.plan_chunks
    monkeypatch.setattr(frames, "plan_chunks", lambda info, seconds=0.8: real_plan(info, 0.8))
    info = probe.probe(video_progressive)
    work, dst = tmp_path / "w", tmp_path / "o.mp4"
    cancel = threading.Event()

    def stop_at_third(in_dir, out_dir, chunk):
        if chunk.index == 2:
            cancel.set()
            raise tools.Cancelled()
        copy_transform(in_dir, out_dir, chunk)

    first: list = []
    with pytest.raises(tools.Cancelled):
        frames.process_by_chunks(video_progressive, dst, info,
                                 make_ctx(work, first, cancel), stop_at_third, info.fps)
    assert not [e for e in first if e.reused]
    second: list = []
    frames.process_by_chunks(video_progressive, dst, info, make_ctx(work, second),
                             copy_transform, info.fps)
    notes = [e for e in second if e.reused]
    assert len(notes) == 1 and notes[0].reused == (1, 2)
    assert "tramos 1–2 reutilizados" in notes[0].note


def test_chunk_ranges_are_compact():
    assert frames.chunk_ranges((1, 2, 3, 5)) == "1–3, 5"
    assert frames.chunk_ranges((4,)) == "4"
