"""Graph order and real ffmpeg runs of every included filter."""
from __future__ import annotations

import dataclasses
import subprocess
from pathlib import Path

import pytest

from enhance_shared.grading import (
    DEFAULT_LUT_DIRS,
    FILTERS_DIR,
    Grade,
    Measured,
    build_graph,
    ffmpeg_args,
    for_still,
    load_filters,
)
from enhance_shared.grading.schema import Basic, Correction, Detail, Effects, Lut, NoiseReduction
from tests.conftest import needs_ffmpeg

INCLUDED = load_filters(FILTERS_DIR, DEFAULT_LUT_DIRS).filters
MEASURED = Measured(gains=(0.95, 1.0, 1.05), black=0.03, white=0.9)


def _vulkan_available() -> bool:
    cmd = ["ffmpeg", "-v", "error", "-init_hw_device", "vulkan=vk:0", "-f", "lavfi", "-i",
           "color=c=gray:s=64x64:d=0.1", "-frames:v", "1", "-f", "null", "-"]
    return subprocess.run(cmd, capture_output=True).returncode == 0


def test_empty_when_nothing_applies() -> None:
    graph = build_graph(Grade(name="x"), MEASURED, vulkan=True)
    assert graph.chain == "" and not graph.needs_vulkan and ffmpeg_args(graph) == ([], [])


def test_order_of_stages() -> None:
    grade = Grade(
        name="x",
        correccion=Correction(antiparpadeo=True, balance_blancos_auto=True, niveles_auto=True),
        basico=Basic(exposicion=0.3, contraste=10, claridad=10),
        detalle=Detail(reduccion_ruido=NoiseReduction(luminancia=10)),
        efectos=Effects(vineta=-10, granulado=5))
    chain = build_graph(grade, MEASURED, vulkan=False).chain
    order = ["deflicker", "hqdn3d", "format=gbrp16le", "colorchannelmixer", "colorlevels",
             "exposure", "curves=", "unsharp", "vignette", "format=yuv420p10le", "noise="]
    positions = [chain.index(token) for token in order]
    assert positions == sorted(positions)


def test_measured_none_skips_auto() -> None:
    grade = Grade(name="x", correccion=Correction(balance_blancos_auto=True, niveles_auto=True))
    assert build_graph(grade, None, vulkan=False).chain == ""


def test_vulkan_flags() -> None:
    grade = Grade(name="x", detalle=Detail(
        reduccion_ruido=NoiseReduction(luminancia=20, calidad="alta")))
    gpu = build_graph(grade, None, vulkan=True)
    assert gpu.needs_vulkan and ffmpeg_args(gpu)[0][:2] == ["-init_hw_device", "vulkan=vk:0"]
    assert not build_graph(grade, None, vulkan=False).needs_vulkan


def test_for_still_drops_deflicker() -> None:
    grade = Grade(name="x", correccion=Correction(antiparpadeo=True))
    assert build_graph(for_still(grade), None, vulkan=False).chain == ""


@pytest.fixture(scope="module")
def still(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("still") / "s.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=160x120",
                    "-frames:v", "1", path], check=True)
    return path


def _run(grade: Grade, source: Path, out: Path, *, vulkan: bool) -> None:
    graph = build_graph(for_still(grade), MEASURED, vulkan=vulkan)
    hw, extra = ffmpeg_args(graph)
    vf = graph.chain or "null"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *hw, "-i", str(source), *extra, "-vf", vf,
                    "-frames:v", "1", str(out)], check=True)
    assert out.stat().st_size > 0


@needs_ffmpeg
@pytest.mark.parametrize("name", sorted(INCLUDED))
def test_every_included_filter_runs(name: str, still: Path, tmp_path: Path) -> None:
    grade = INCLUDED[name]
    if grade.lut.archivo and (grade.lut.path is None or not grade.lut.path.is_file()):
        pytest.skip("falta el paquete de LUTs (vendor/luts)")
    _run(grade, still, tmp_path / "o.png", vulkan=False)


@needs_ffmpeg
def test_gpu_graph_runs(still: Path, tmp_path: Path) -> None:
    if not _vulkan_available():
        pytest.skip("sin GPU Vulkan")
    grade = Grade(name="x", detalle=Detail(
        reduccion_ruido=NoiseReduction(luminancia=30, calidad="alta"), quitar_bandas=40))
    _run(grade, still, tmp_path / "o.png", vulkan=True)


@needs_ffmpeg
def test_luts_run_and_blend(still: Path, tmp_path: Path) -> None:
    cube = tmp_path / "invert space.cube"
    lines = ["LUT_3D_SIZE 2"] + [
        f"{1 - r} {1 - g} {1 - b}" for b in (0, 1) for g in (0, 1) for r in (0, 1)]
    cube.write_text("\n".join(lines))
    hald = tmp_path / "hald.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "haldclutsrc=4",
                    "-frames:v", "1", hald], check=True)
    for lut_file in (cube, hald):
        for intensity in (100, 50):
            grade = Grade(name="x", lut=Lut(archivo=str(lut_file), intensidad=intensity,
                                            path=lut_file))
            _run(grade, still, tmp_path / "o.png", vulkan=False)


@needs_ffmpeg
def test_half_intensity_is_halfway(still: Path, tmp_path: Path) -> None:
    cube = tmp_path / "invert.cube"
    cube.write_text("\n".join(["LUT_3D_SIZE 2"] + [
        f"{1 - r} {1 - g} {1 - b}" for b in (0, 1) for g in (0, 1) for r in (0, 1)]))
    means = {}
    for intensity in (0.001, 50, 100):
        grade = Grade(name="x", lut=Lut(archivo=str(cube), intensidad=intensity, path=cube))
        out = tmp_path / f"o{intensity}.png"
        _run(grade, still, out, vulkan=False)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(out), "-vf", "scale=1:1",
                              "-pix_fmt", "gray", "-f", "rawvideo", "-"],
                             capture_output=True, check=True).stdout
        means[intensity] = raw[0]
    assert abs(means[50] - (means[0.001] + means[100]) / 2) < 12


def test_grade_is_frozen() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        Grade(name="x").name = "y"  # type: ignore[misc]


def _full_grade() -> Grade:
    return Grade(
        name="x",
        correccion=Correction(antiparpadeo=True, quitar_bloques="suave",
                              balance_blancos_auto=True, niveles_auto=True),
        basico=Basic(exposicion=0.3, contraste=10, claridad=10),
        detalle=Detail(reduccion_ruido=NoiseReduction(luminancia=10)),
        efectos=Effects(vineta=-10, granulado=5))


def test_pre_and_post_split_the_work_without_repeating() -> None:
    from enhance_shared.grading import build_post, build_pre
    grade = _full_grade()
    pre = build_pre(grade, MEASURED, vulkan=False).chain
    post = build_post(grade, MEASURED, vulkan=False).chain
    for token in ("deflicker", "hqdn3d", "colorchannelmixer", "colorlevels"):
        assert token in pre and token not in post
    for token in ("exposure", "curves=", "unsharp", "vignette", "noise="):
        assert token in post and token not in pre
    assert pre.endswith("format=rgb24") and post.startswith("format=gbrp16le")
    assert post.endswith("noise=" + post.split("noise=")[1])


def test_pre_is_empty_without_corrections_and_post_without_look() -> None:
    from enhance_shared.grading import build_post, build_pre
    assert build_pre(Grade(name="x", basico=Basic(exposicion=0.3)), MEASURED,
                     vulkan=False).chain == ""
    only_fix = Grade(name="x", correccion=Correction(balance_blancos_auto=True))
    assert build_post(only_fix, MEASURED, vulkan=False, protect=False).chain == ""
    assert build_pre(only_fix, MEASURED, vulkan=False).chain != ""


def test_share_whole_is_build_graph() -> None:
    from enhance_shared.grading import Share, build_share
    grade = _full_grade()
    whole = build_share(Share(grade, MEASURED, True, True), vulkan=False)
    assert whole == build_graph(grade, MEASURED, vulkan=False)


def test_pre_and_post_vulkan_flags_follow_their_own_filters() -> None:
    from enhance_shared.grading import build_post, build_pre
    grade = Grade(name="x", detalle=Detail(
        reduccion_ruido=NoiseReduction(luminancia=20, calidad="alta")))
    assert build_pre(grade, None, vulkan=True).needs_vulkan
    assert not build_post(grade, None, vulkan=True).needs_vulkan
