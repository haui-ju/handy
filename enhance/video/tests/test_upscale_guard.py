from dataclasses import replace

import pytest

from enhance_shared.probe import MediaInfo
from enhancer.options import Options
from enhancer.stages.upscale import UpscaleStage, effective_scale, output_size


def media(w=640, h=360, frames=100, rotation=0, kind="video") -> MediaInfo:
    video = kind == "video"
    return MediaInfo(kind, w, h, frames / 25 if video else None, 25.0 if video else None,
                     frames if video else None, False, False, None, rotation)


@pytest.mark.parametrize("w,h,scale,expected", [
    (1600, 900, 4, 2), (1600, 900, 2, 2), (640, 360, 4, 4), (960, 540, 4, 4),
    (1000, 500, 4, 3), (1920, 1080, 4, 2), (2560, 1440, 2, None),
])
def test_effective_scale(w, h, scale, expected):
    assert effective_scale(media(w, h), scale) == expected


def test_rotation_swaps_output_size():
    assert output_size(media(160, 120, rotation=90), 2) == (240, 320)


def test_skip_reason_high_res():
    stage = UpscaleStage()
    assert stage.skip_reason(media(2560, 1440), Options(mode="ai")) == "ya es de alta resolución"
    assert stage.skip_reason(media(1920, 1080), Options(mode="ai")) is None
    assert stage.skip_reason(media(kind="image"), Options(mode="ai")) is None


def test_suffix():
    stage = UpscaleStage()
    assert stage.output_suffix(media()) == ".mp4"
    assert stage.output_suffix(media(kind="image")) == ".png"


def test_weight_scales_with_frames_and_model():
    stage = UpscaleStage()
    fast, quality = Options(mode="ai"), Options(mode="ai", model="quality")
    base = stage.weight(media(frames=100), fast)
    assert stage.weight(media(frames=200), fast) == pytest.approx(2 * base)
    assert stage.weight(media(frames=100), quality) > base
    assert stage.weight(media(frames=100), quality) > stage.weight(
        replace(media(frames=100), width=320), quality)
