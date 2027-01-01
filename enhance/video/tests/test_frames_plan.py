from dataclasses import replace

import pytest

from enhance_shared.probe import MediaInfo
from enhancer.frames import Chunk, frame_span, plan_chunks, rate


def info(duration: float, fps: float = 30.0) -> MediaInfo:
    return MediaInfo("video", 640, 360, duration, fps, round(duration * fps), False, False, None, 0)


@pytest.mark.parametrize("duration,expected", [(30, [10, 10, 10]), (25, [10, 10, 5]), (4, [4])])
def test_plan_durations(duration, expected):
    assert [c.duration for c in plan_chunks(info(duration))] == expected


def test_plan_has_no_gaps_or_overlaps():
    chunks = plan_chunks(info(37.3))
    for a, b in zip(chunks, chunks[1:], strict=False):
        assert a.start + a.duration == pytest.approx(b.start)
    assert sum(c.duration for c in chunks) == pytest.approx(37.3)
    assert [c.index for c in chunks] == [0, 1, 2, 3]


def test_frame_spans_share_boundaries():
    fps = 29.97
    chunks = plan_chunks(replace(info(40), fps=fps))
    spans = [frame_span(c, fps) for c in chunks]
    for (f1, n1), (f2, _) in zip(spans, spans[1:], strict=False):
        assert f1 + n1 == f2


def test_rate_is_rational():
    assert rate(30000 / 1001) == "30000/1001"
    assert rate(25.0) == "25/1"
    assert Chunk(0, 0.0, 1.0).index == 0
