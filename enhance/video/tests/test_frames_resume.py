import threading

import pytest

from enhance_shared import probe, tools
from enhancer import frames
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


def test_extract_with_stabilizer_aligns_decode_slice_and_trim(tmp_path):
    """Command-level check with a fake runner: -ss from the lead-in, trf slice, trim, -frames."""
    from enhancer import stabilize
    from enhancer.frames import Chunk, Stabilizer, extract

    strength = stabilize.resolve("fuerte")
    trf = tmp_path / "motion.trf"
    trf.write_text("VID.STAB 1\n" + "".join(
        f"Frame {i} (List 1 [(LM 1 1 10 10 16 0.5 0.1)])\n" for i in range(1, 801)))
    calls = []

    class Ctx:
        def run(self, cmd, on_line=None, cwd=None):
            calls.append((list(map(str, cmd)), cwd))

    work = tmp_path / "chunks" / "1"
    extract(tmp_path / "v.mp4", Chunk(1, 10.0, 10.0), work / "in", Ctx(), fps=25.0,
            stabilizer=Stabilizer(trf, strength, 6.5, 800))
    cmd, cwd = calls[0]
    lead = stabilize.margin(strength)
    assert cwd == work.resolve()
    assert cmd[cmd.index("-ss") + 1] == f"{(250 - lead - 0.25) / 25:.6f}"
    vf = cmd[cmd.index("-vf") + 1]
    assert vf.startswith("fps=25/1,vidstabtransform=input=c250.trf") and "zoom=6.500000" in vf
    assert f"trim=start_frame={lead}" in vf
    assert cmd[cmd.index("-frames:v") + 1] == "250"
    assert (work / "c250.trf").is_file()
