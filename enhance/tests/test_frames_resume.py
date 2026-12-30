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
