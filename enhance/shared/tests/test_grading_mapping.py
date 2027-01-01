"""Control -> ffmpeg fragment translation (pure functions)."""
from __future__ import annotations

from enhance_shared.grading import mapping
from enhance_shared.grading.schema import (
    Basic,
    ColorAdjust,
    ColorGrade,
    ColorMix,
    Correction,
    Detail,
    Effects,
    NoiseReduction,
    Sharpen,
    Zone,
)


def test_zero_changes_nothing() -> None:
    basic = Basic()
    assert mapping.exposure(basic) == mapping.temperature(basic) == mapping.tint(basic) == ""
    assert mapping.basic_curve(basic) == mapping.eq(basic) == mapping.clarity(basic) == ""
    assert mapping.color_mix(ColorMix()) == [] and mapping.color_grade(ColorGrade()) == ""


def test_shadows_raise_the_quarter_point() -> None:
    points = dict(mapping.tone_points(Basic(sombras=40)))
    assert points[mapping.SHADOWS_X] > mapping.SHADOWS_X
    assert points[mapping.HIGHLIGHTS_X] == mapping.HIGHLIGHTS_X


def test_tone_points_are_monotonic() -> None:
    ys = [y for _, y in mapping.tone_points(Basic(sombras=-100, negros=100, blancos=-100))]
    assert ys == sorted(ys)


def test_temperature_negative_is_higher_kelvin() -> None:
    assert "temperature=6500" not in mapping.temperature(Basic(temperatura=-30))
    assert "temperature=7400" in mapping.temperature(Basic(temperatura=-30))
    assert "temperature=5600" in mapping.temperature(Basic(temperatura=30))


def test_purple_uses_blue_and_magenta() -> None:
    fragments = mapping.color_mix(ColorMix(morado=ColorAdjust(saturacion=30)))
    assert len(fragments) == 1 and "colors=b+m" in fragments[0]


def test_grade_hue_zero_raises_red() -> None:
    fragment = mapping.color_grade(ColorGrade(sombras=Zone(tono=0, saturacion=50)))
    values = dict(part.split("=") for part in fragment.removeprefix("colorbalance=").split(":"))
    assert float(values["rs"]) > 0 > float(values["gs"])


def test_sharpen_150_is_full_cas() -> None:
    assert mapping.sharpen(Detail(enfoque=Sharpen(cantidad=150))) == "cas=strength=1"


def test_clarity_uses_13x13_unsharp() -> None:
    assert mapping.clarity(Basic(claridad=50)).startswith("unsharp=13:13:")
    assert mapping.luma_detail(Basic(claridad=50)).startswith("format=yuv444p,")


def test_high_quality_denoise_gpu_and_cpu() -> None:
    detail = Detail(reduccion_ruido=NoiseReduction(luminancia=30, calidad="alta"))
    gpu, uses_gpu = mapping.denoise(detail, vulkan=True)
    assert uses_gpu
    assert gpu.index("hwupload") < gpu.index("nlmeans_vulkan") < gpu.index("hwdownload")
    cpu, uses_gpu = mapping.denoise(detail, vulkan=False)
    assert not uses_gpu and cpu.startswith("nlmeans=")
    fast, _ = mapping.denoise(Detail(reduccion_ruido=NoiseReduction(luminancia=30)), vulkan=True)
    assert fast.startswith("hqdn3d=")


def test_deband_gpu_and_cpu() -> None:
    gpu, uses_gpu = mapping.deband(Detail(quitar_bandas=50), vulkan=True)
    assert uses_gpu and "libplacebo" in gpu
    cpu, uses_gpu = mapping.deband(Detail(quitar_bandas=50), vulkan=False)
    assert not uses_gpu and cpu.startswith("deband=")


def test_effects_and_correction() -> None:
    assert "vignette=angle=" in mapping.vignette(Effects(vineta=-50))
    assert mapping.black_and_white(Effects(blanco_negro=True)).startswith("colorchannelmixer=")
    assert mapping.grain(Effects(granulado=10)) == "noise=c0s=4:c0f=t+u"
    assert mapping.deblock(Correction(quitar_bloques="suave")).startswith("deblock=")
    assert mapping.white_balance((1.0, 1.0, 1.0)) == ""
    assert mapping.levels(0.0, 1.0) == ""
    assert "colorlevels=" in mapping.levels(0.05, 0.9)


def test_path_quoting() -> None:
    assert mapping.quote("/a b/c,d:e.cube") == "'/a b/c,d:e.cube'"
