"""Point-wise color baked into a HaldCLUT: classification, accuracy, cache and fallback."""
from __future__ import annotations

import subprocess
import threading
from pathlib import Path

import numpy as np

from enhance_shared import tools
from enhance_shared.grading import Grade, Measured, build_graph, lut, point_ops
from enhance_shared.grading.graph import lut_step
from enhance_shared.grading.schema import (
    Basic,
    ColorGrade,
    Correction,
    Detail,
    Effects,
    Sharpen,
    Zone,
)
from tests.conftest import needs_ffmpeg

MEASURED = Measured(gains=(1.05, 1.0, 0.95), black=0.04, white=0.92)
GRADE = Grade(
    name="x", correccion=Correction(balance_blancos_auto=True, niveles_auto=True),
    basico=Basic(exposicion=0.5, contraste=15, saturacion=10, intensidad=30, temperatura=-20,
                 sombras=15),
    gradacion_color=ColorGrade(sombras=Zone(tono=220, saturacion=20)),
)


def test_only_point_wise_operations_are_baked() -> None:
    grade = Grade(name="y", basico=Basic(exposicion=10, textura=20, claridad=10),
                  detalle=Detail(enfoque=Sharpen(cantidad=50)),
                  efectos=Effects(vineta=-30, blanco_negro=True, granulado=10))
    ops = " ".join(point_ops(grade, None, "all"))
    assert "exposure" in ops
    for spatial in ("unsharp", "cas", "vignette", "noise", "colorchannelmixer"):
        assert spatial not in ops


def test_scopes_split_fixes_from_the_look() -> None:
    pre, post = point_ops(GRADE, MEASURED, "pre"), point_ops(GRADE, MEASURED, "post")
    assert any("colorlevels" in op for op in pre) and not any("exposure" in op for op in pre)
    assert any("exposure" in op for op in post)
    assert point_ops(GRADE, MEASURED, "all") == [*pre, *post]


def test_baked_graph_replaces_the_color_block_and_keeps_order(tmp_path: Path) -> None:
    grade = Grade(name="z", basico=Basic(exposicion=10, contraste=10, claridad=20),
                  efectos=Effects(vineta=-20, blanco_negro=True))
    chain = build_graph(grade, None, vulkan=False, baked=tmp_path / "a.png").chain
    assert "haldclut=interp=tetrahedral" in chain and "exposure" not in chain
    order = [chain.index(part) for part in ("haldclut", "unsharp", "vignette", "colorchannelmixer")]
    assert order == sorted(order)
    live = build_graph(grade, None, vulkan=False).chain
    assert "haldclut" not in live and "exposure" in live


def test_cache_key_changes_with_grade_and_measured_values() -> None:
    def key(grade: Grade, measured: Measured) -> str:
        return lut.cache_key(lut.bake_chain(point_ops(grade, measured, "all")), lut.LEVEL)

    other = Measured(gains=(1.06, 1.0, 0.95), black=0.04, white=0.92)
    stronger = Grade(name="x", correccion=GRADE.correccion,
                     basico=Basic(exposicion=0.7, contraste=15, saturacion=10, intensidad=30,
                                  temperatura=-20, sombras=15),
                     gradacion_color=GRADE.gradacion_color)
    assert key(GRADE, MEASURED) == key(GRADE, MEASURED)
    assert len({key(GRADE, MEASURED), key(GRADE, other), key(stronger, MEASURED)}) == 3


def test_prepare_reuses_the_cache_and_skips_single_operations(tmp_path: Path) -> None:
    calls: list[list] = []

    def run(cmd) -> None:
        calls.append(list(cmd))
        Path(cmd[-1]).write_bytes(b"png")

    first = lut.prepare(GRADE, MEASURED, "all", tmp_path, run)
    again = lut.prepare(GRADE, MEASURED, "all", tmp_path, run)
    assert first is not None and first == again and first.exists() and len(calls) == 1
    single = Grade(name="s", basico=Basic(exposicion=10))
    assert lut.prepare(single, None, "all", tmp_path, run, protect=False) is None
    assert len(calls) == 1


def test_failed_bake_falls_back_to_the_live_chain(tmp_path: Path) -> None:
    def run(cmd) -> None:
        Path(cmd[-1]).write_bytes(b"half")
        raise tools.ToolFailed("ffmpeg falló (código 1)")

    assert lut.prepare(GRADE, MEASURED, "all", tmp_path, run) is None
    assert not list((tmp_path / lut.CACHE_DIR).glob("*.png"))


def _rgb48(cmd_tail: list[str | Path]) -> np.ndarray:
    out = subprocess.run(["ffmpeg", "-v", "error", *map(str, cmd_tail), "-f", "rawvideo",
                          "-pix_fmt", "rgb48le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype="<u2").astype(np.float64) / 65535


@needs_ffmpeg
def test_baked_lut_matches_the_live_chain_on_a_synthetic_frame(tmp_path: Path) -> None:
    def run(cmd) -> None:
        tools.run(cmd, cancel=threading.Event())

    baked = lut.prepare(GRADE, MEASURED, "all", tmp_path, run)
    assert baked is not None
    source = ["-f", "lavfi", "-i", "testsrc2=s=320x240:d=0.1", "-frames:v", "1"]
    live_chain = ",".join(["format=gbrp16le", *point_ops(GRADE, MEASURED, "all"),
                           "format=rgb48le"])
    live = _rgb48([*source, "-vf", live_chain])
    baked_out = _rgb48([*source, "-vf", f"format=gbrp16le,{lut_step(baked)},format=rgb48le"])
    mse = float(((live - baked_out) ** 2).mean())
    assert 10 * np.log10(1 / max(mse, 1e-12)) >= 40
