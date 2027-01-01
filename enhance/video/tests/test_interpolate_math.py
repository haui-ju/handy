import pytest

from enhance_shared.probe import MediaInfo
from enhancer import frames
from enhancer.options import Options
from enhancer.stages import interpolate as itp


def info(*, kind="video", fps=30.0, duration=10.0, width=1920, height=1080) -> MediaInfo:
    return MediaInfo(kind=kind, width=width, height=height,
                     duration=duration if kind == "video" else None,
                     fps=fps if kind == "video" else None, frame_count=None, interlaced=False,
                     has_audio=False, audio_codec=None, rotation=0)


def test_skip_reason_video_image_and_same_rate():
    stage = itp.InterpolateStage()
    assert stage.skip_reason(info(), Options(fps=60)) is None
    assert stage.skip_reason(info(kind="image"), Options(fps=60)) == "solo se interpola video"
    assert "60" in stage.skip_reason(info(fps=60.0), Options(fps=60))
    assert stage.skip_reason(info(fps=30.0), Options(fps=24)) is not None
    assert stage.skip_reason(info(fps=29.97), Options(fps=30)) is not None
    assert stage.skip_reason(info(fps=24.0), Options(fps=48)) is None


def test_target_clamped_and_validated():
    assert itp.effective_target(240) == 120
    assert itp.effective_target(60) == 60
    with pytest.raises(ValueError, match="--fps"):
        itp.effective_target(0)


def test_output_suffix_and_name():
    stage = itp.InterpolateStage()
    assert stage.name == "interpolate" and stage.output_suffix(info()) == ".mp4"


@pytest.mark.parametrize("fps,target,expected", [(30, 60, 2.0), (25, 60, 2.4), (24, 48, 2.0)])
def test_rife_count_follows_ratio(fps, target, expected):
    assert itp.rife_count(100, fps, target) == round(100 * expected)


@pytest.mark.parametrize("fps,target,duration", [
    (30.0, 60, 40.0), (25.0, 60, 25.0), (24.0, 48, 35.0), (30000 / 1001, 60, 40.0)])
def test_chunk_output_counts_sum_without_drift(fps, target, duration):
    chunks = frames.plan_chunks(info(fps=fps, duration=duration))
    total = sum(itp.output_count(c, target) for c in chunks)
    assert abs(total - round(duration * target)) <= 1


def test_lookahead_makes_ratio_exact_when_possible():
    n = 250                                   # 10 s at 25 fps
    extra = itp.lookahead_count(n, 250, 25.0, 60)
    inputs, count = itp.target_counts(n, extra, 25.0, 60)
    assert count == pytest.approx(inputs * 60 / 25.0)
    assert itp.lookahead_count(n, 0, 25.0, 60) == 0


def test_target_counts_cover_the_kept_outputs():
    chunk = frames.plan_chunks(info(fps=29.97, duration=25.0))[0]
    n = frames.frame_span(chunk, 29.97)[1]
    extra = itp.lookahead_count(n, n, 29.97, 60)
    _, count = itp.target_counts(n, extra, 29.97, 60)
    assert count >= itp.output_count(chunk, 60)


def test_weight_grows_with_resolution_and_duration():
    stage, opts = itp.InterpolateStage(), Options(fps=60)
    base = stage.weight(info(duration=10, width=640, height=360), opts)
    assert stage.weight(info(duration=20, width=640, height=360), opts) > base
    assert stage.weight(info(duration=10, width=1280, height=720), opts) > base
