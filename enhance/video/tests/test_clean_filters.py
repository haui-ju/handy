"""Pure tests of the clean stage: filter chain, skip reason and cost estimate."""
from __future__ import annotations

import pytest

from enhance_shared.probe import MediaInfo
from enhancer.options import Options
from enhancer.stages import build_chain
from enhancer.stages.clean import PRESETS, CleanStage, build_filters


def make_info(**overrides) -> MediaInfo:
    base = dict(kind="video", width=1920, height=1080, duration=10.0, fps=30.0,
                frame_count=300, interlaced=False, has_audio=True, audio_codec="aac", rotation=0)
    return MediaInfo(**{**base, **overrides})


@pytest.mark.parametrize("preset", ["light", "medium", "strong"])
def test_preset_filters_in_order(preset):
    chain = build_filters(make_info(), Options(preset=preset)).split(",")
    assert chain == [PRESETS[preset].denoise, PRESETS[preset].sharpen]


def test_light_uses_hqdn3d_and_others_nlmeans():
    assert build_filters(make_info(), Options(preset="light")).startswith("hqdn3d")
    assert build_filters(make_info(), Options(preset="strong")).startswith("nlmeans")


def test_deinterlace_only_when_interlaced_and_first():
    assert "bwdif" not in build_filters(make_info(), Options())
    chain = build_filters(make_info(interlaced=True), Options())
    assert chain.startswith("bwdif=mode=send_frame,")


def test_no_vidstab_without_option_even_with_trf():
    assert "vidstab" not in build_filters(make_info(), Options(), trf="t.trf")


def test_no_vidstab_without_trf():
    assert "vidstab" not in build_filters(make_info(), Options(stabilize=True))


def test_stabilize_order():
    chain = build_filters(make_info(interlaced=True), Options(stabilize=True), trf="t.trf")
    names = [f.split("=")[0] for f in chain.split(",")]
    assert names == ["bwdif", "vidstabtransform", "nlmeans", "cas", "unsharp"]


@pytest.mark.parametrize("strength, expected", [
    ("suave", "smoothing=6"), ("normal", "smoothing=15"), ("fuerte", "smoothing=45"),
    ("tripode", "tripod=1"),
])
def test_transform_follows_the_strength(strength, expected):
    chain = build_filters(make_info(), Options(stabilize=strength), trf="t.trf")
    transform = next(f for f in chain.split(",") if f.startswith("vidstabtransform"))
    assert expected in transform and "interpol=bicubic" in transform
    assert "input=t.trf" in transform


def test_skip_reason():
    stage = CleanStage()
    assert stage.skip_reason(make_info(), Options()) is None
    reason = stage.skip_reason(make_info(kind="image", duration=None, fps=None), Options())
    assert reason == "las fotos solo se mejoran con --mode ai"


def test_output_suffix_and_name():
    assert CleanStage().output_suffix(make_info()) == ".mp4"
    assert CleanStage.name == "clean"


def test_weight_order():
    info = make_info()
    light = CleanStage().weight(info, Options(preset="light"))
    strong = CleanStage().weight(info, Options(preset="strong"))
    stabilized = CleanStage().weight(info, Options(preset="strong", stabilize=True))
    assert 0 < light < strong < stabilized
    assert stabilized == pytest.approx(strong * 1.5)


def test_weight_grows_with_duration_and_resolution():
    stage = CleanStage()
    base = stage.weight(make_info(), Options())
    assert stage.weight(make_info(duration=20.0), Options()) == pytest.approx(base * 2)
    assert stage.weight(make_info(width=3840, height=2160), Options()) == pytest.approx(base * 4)


def test_registry_builds_clean_stage():
    assert isinstance(build_chain(Options())[0], CleanStage)
